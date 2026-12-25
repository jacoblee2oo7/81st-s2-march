"""Fort Irwin TerrainQueryPort Adapter with cached 10m->50m slope percentiles, TPI, roads, playas, and fast raycast LOS."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.transform import Affine
from rasterio.windows import from_bounds
from scipy.ndimage import distance_transform_edt, gaussian_filter, label, percentile_filter

from ipb_compiler.contracts import KeyTerrainFeature

DEFAULT_TERRAIN_DATA = Path(__import__("os").environ.get("FORT_IRWIN_GIS_DIR", "data/fort_irwin_gis"))
DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache"

SECTOR_PRESETS: dict[str, tuple[float, float, float, float]] = {
    "S2_whale_gap": (536000.0, 3893000.0, 554000.0, 3905000.0),
    "S1_central_razish": (536000.0, 3902000.0, 554000.0, 3914000.0),
    "S10_counter_recon": (530000.0, 3901000.0, 548000.0, 3913000.0),
    "S3_granite_pass": (538000.0, 3912000.0, 556000.0, 3924000.0),
    "CAMPAIGN_CORE": (522000.0, 3890000.0, 560000.0, 3926000.0),
    "THEATER_60x50": (505000.0, 3885000.0, 565000.0, 3935000.0),
}

R_EFF_OPTICAL = (4.0 / 3.0) * 6371000.0
R_EFF_RF = 1.5 * 6371000.0


class FortIrwinTerrainAdapter:
    """Implements TerrainQueryPort over Fort Irwin GeoTIFF DEMs and GeoJSON layers."""

    def __init__(
        self,
        sector_id: str = "S2_whale_gap",
        bounds: tuple[float, float, float, float] | None = None,
        terrain_data_dir: Path = DEFAULT_TERRAIN_DATA,
        cache_dir: Path = DEFAULT_CACHE_DIR,
        cell_size_m: float = 50.0,
        rebuild_cache: bool = False,
    ) -> None:
        self._sector_id = sector_id
        self._bounds = bounds if bounds is not None else SECTOR_PRESETS[sector_id]
        self._data_dir = Path(terrain_data_dir)
        self._cache_dir = Path(cache_dir)
        self._cell_size_m = float(cell_size_m)

        xmin, ymin, xmax, ymax = self._bounds
        self._nx = int(round((xmax - xmin) / self._cell_size_m))
        self._ny = int(round((ymax - ymin) / self._cell_size_m))
        self._grid_x = (xmin + 0.5 * self._cell_size_m + np.arange(self._nx) * self._cell_size_m).astype(np.float64)
        self._grid_y = (ymax - 0.5 * self._cell_size_m - np.arange(self._ny) * self._cell_size_m).astype(np.float64)

        self._cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = self._cache_dir / f"{sector_id}_{int(self._cell_size_m)}m_v1.npz"
        if cache_file.exists() and not rebuild_cache:
            z = np.load(cache_file)
            self._elev = z["elev"]
            self._slope_mean = z["slope_mean"]
            self._slope_p90 = z["slope_p90"]
            self._tpi = z["tpi"]
            self._road_dist = z["road_dist"]
            self._msr_dist = z["msr_dist"]
            self._playa = z["playa"].astype(bool)
        else:
            self._build_and_save_cache(cache_file)

        self._key_terrain = self._load_key_terrain()
        self._msr_lines = self._load_msr_polylines()
        self._valley_relief: np.ndarray | None = None
        self._road_conn_cache: dict[tuple[float, str], np.ndarray] = {}
        self._tactical_grid: Any = None
        self._los_engine: Any = None
        # Warm process-cached 10m Master DEM once on terrain boot so live recompiles incur 0ms disk I/O
        try:
            from ipb_compiler.tactics_engine.micro_iv import get_master_10m_dem
            get_master_10m_dem()
        except Exception:
            pass

    def _build_and_save_cache(self, cache_file: Path) -> None:
        xmin, ymin, xmax, ymax = self._bounds
        dem_path = self._data_dir / "NTC_Expanded_Master_DEM_50k.tif"
        with rasterio.open(dem_path) as src:
            win = from_bounds(xmin, ymin, xmax, ymax, transform=src.transform)
            dem_10 = src.read(1, window=win).astype(np.float64)
            dx = abs(float(src.transform.a))
            dy = abs(float(src.transform.e))

        gy, gx = np.gradient(dem_10, dy, dx)
        slp_10 = np.degrees(np.arctan(np.hypot(gx, gy)))

        # Aggregate exact factor from 10m -> cell_size_m (5x5 for 50m)
        fy = dem_10.shape[0] // self._ny
        fx = dem_10.shape[1] // self._nx
        dem_crop = dem_10[: self._ny * fy, : self._nx * fx].reshape(self._ny, fy, self._nx, fx)
        slp_crop = slp_10[: self._ny * fy, : self._nx * fx].reshape(self._ny, fy, self._nx, fx)

        self._elev = dem_crop.mean(axis=(1, 3)).astype(np.float32)
        self._slope_mean = slp_crop.mean(axis=(1, 3)).astype(np.float32)
        self._slope_p90 = np.percentile(slp_crop, 90, axis=(1, 3)).astype(np.float32)
        self._tpi = (self._elev - gaussian_filter(self._elev, sigma=500.0 / self._cell_size_m)).astype(np.float32)

        # Padded transform (2000m margin) so boundary roads just outside sector still count accurately
        pad_m = 2000.0
        pad_px = int(round(pad_m / self._cell_size_m))
        p_nx = self._nx + 2 * pad_px
        p_ny = self._ny + 2 * pad_px
        p_transform = Affine(self._cell_size_m, 0.0, xmin - pad_m, 0.0, -self._cell_size_m, ymax + pad_m)
        bx0, by0, bx1, by1 = xmin - pad_m, ymin - pad_m, xmax + pad_m, ymax + pad_m

        def _collect_geoms(filename: str) -> list[dict[str, Any]]:
            p = self._data_dir / filename
            if not p.exists():
                return []
            fc = json.loads(p.read_text())
            out = []
            for feat in fc.get("features", []):
                g = feat.get("geometry")
                if not g:
                    continue
                coords = g.get("coordinates") or []
                gtype = g.get("type")
                if gtype == "LineString":
                    pts = coords
                elif gtype == "MultiLineString":
                    pts = [pt for seg in coords for pt in seg]
                elif gtype == "Polygon":
                    pts = coords[0] if coords else []
                elif gtype == "MultiPolygon":
                    pts = coords[0][0] if coords and coords[0] else []
                else:
                    pts = []
                if any(bx0 <= pt[0] <= bx1 and by0 <= pt[1] <= by1 for pt in pts):
                    out.append(g)
            return out

        msr_geoms = _collect_geoms("NTC_MSRs_Routes.geojson")
        osm_geoms = _collect_geoms("NTC_OSM_Highways_UTM11N.geojson")
        all_road_geoms = msr_geoms + osm_geoms
        playa_geoms = _collect_geoms("regional_playas_utm11n.geojson")

        def _edt_dist(geoms: list[dict[str, Any]]) -> np.ndarray:
            if not geoms:
                return np.full((self._ny, self._nx), 9999.0, dtype=np.float32)
            mask = rasterize(
                [(g, 1) for g in geoms],
                out_shape=(p_ny, p_nx),
                transform=p_transform,
                fill=0,
                all_touched=True,
                dtype=np.uint8,
            )
            if mask.sum() == 0:
                return np.full((self._ny, self._nx), 9999.0, dtype=np.float32)
            dist_full = distance_transform_edt(mask == 0) * self._cell_size_m
            return dist_full[pad_px:-pad_px, pad_px:-pad_px].astype(np.float32)

        self._msr_dist = _edt_dist(msr_geoms)
        self._road_dist = _edt_dist(all_road_geoms)

        if playa_geoms:
            sec_transform = Affine(self._cell_size_m, 0.0, xmin, 0.0, -self._cell_size_m, ymax)
            self._playa = rasterize(
                [(g, 1) for g in playa_geoms],
                out_shape=(self._ny, self._nx),
                transform=sec_transform,
                fill=0,
                all_touched=True,
                dtype=np.uint8,
            ).astype(bool)
        else:
            self._playa = np.zeros((self._ny, self._nx), dtype=bool)

        np.savez_compressed(
            cache_file,
            elev=self._elev,
            slope_mean=self._slope_mean,
            slope_p90=self._slope_p90,
            tpi=self._tpi,
            road_dist=self._road_dist,
            msr_dist=self._msr_dist,
            playa=self._playa.astype(np.uint8),
        )

    def _load_key_terrain(self) -> tuple[KeyTerrainFeature, ...]:
        xmin, ymin, xmax, ymax = self._bounds
        p = self._data_dir / "NTC_Numbered_Key_Terrain_K1_K16.geojson"
        if not p.exists():
            return ()
        fc = json.loads(p.read_text())
        out: list[KeyTerrainFeature] = []
        for f in fc.get("features", []):
            props = f.get("properties", {})
            x, y = f["geometry"]["coordinates"][:2]
            if (xmin - 2500.0) <= x <= (xmax + 2500.0) and (ymin - 2500.0) <= y <= (ymax + 2500.0):
                out.append(
                    KeyTerrainFeature(
                        designator=str(props.get("Designator", "")),
                        name=str(props.get("Name", "")),
                        x=float(x),
                        y=float(y),
                        elev_m=float(props.get("Lidar_Elev_m") or 0.0),
                        decisive=bool(props.get("Decisive_Terrain")),
                    )
                )
        return tuple(out)

    def _load_msr_polylines(self) -> list[tuple[str, str, list[tuple[float, float]]]]:
        xmin, ymin, xmax, ymax = self._bounds
        p = self._data_dir / "NTC_MSRs_Routes.geojson"
        if not p.exists():
            return []
        fc = json.loads(p.read_text())
        lines: list[tuple[str, str, list[tuple[float, float]]]] = []
        for f in fc.get("features", []):
            props = f.get("properties", {})
            des = str(props.get("Designator") or props.get("Name") or "MSR")
            surf = str(props.get("Surface") or "graded")
            pts = [(float(c[0]), float(c[1])) for c in f["geometry"]["coordinates"] if (xmin - 1500) <= c[0] <= (xmax + 1500) and (ymin - 1500) <= c[1] <= (ymax + 1500)]
            if len(pts) >= 2:
                lines.append((des, surf, pts))
        return lines

    @property
    def sector_id(self) -> str:
        return self._sector_id

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        return self._bounds

    @property
    def cell_size_m(self) -> float:
        return self._cell_size_m

    @property
    def grid_x(self) -> np.ndarray:
        return self._grid_x

    @property
    def grid_y(self) -> np.ndarray:
        return self._grid_y

    def elev_grid(self) -> np.ndarray:
        return self._elev

    def slope_grid(self, mode: str = "p90") -> np.ndarray:
        return self._slope_p90 if mode == "p90" else self._slope_mean

    def tpi_grid(self) -> np.ndarray:
        return self._tpi

    def road_dist_grid(self) -> np.ndarray:
        return self._road_dist

    def msr_dist_grid(self) -> np.ndarray:
        return self._msr_dist

    def playa_mask(self) -> np.ndarray:
        return self._playa

    def valley_relief_grid(self) -> np.ndarray:
        """Height (m) above local 4 km valley floor baseline (15th-percentile elevation)."""
        if self._valley_relief is None:
            e4 = self._elev[::4, ::4]
            f4 = percentile_filter(e4, percentile=15, size=21)
            floor = np.repeat(np.repeat(f4, 4, axis=0), 4, axis=1)[: self._ny, : self._nx]
            self._valley_relief = (self._elev - floor).astype(np.float32)
        return self._valley_relief

    def road_connected_mask(self, max_slope_deg: float = 12.0, mode: str = "p90") -> np.ndarray:
        """Boolean mask of cells connected to the graded road network without crossing >max_slope_deg."""
        key = (round(float(max_slope_deg), 1), str(mode))
        cached = self._road_conn_cache.get(key)
        if cached is not None:
            return cached
        slp = self._slope_p90 if mode == "p90" else self._slope_mean
        passable = slp <= float(max_slope_deg)
        lbl, _ = label(passable)
        road_cells = (self._road_dist <= 150.0) & (self._slope_mean <= 10.0) & passable
        rd_lbls = lbl[road_cells]
        if len(rd_lbls) > 0:
            vals, cnts = np.unique(rd_lbls[rd_lbls > 0], return_counts=True)
            valid = [int(v) for v, c in zip(vals, cnts) if c >= 6]
            if not valid:
                valid = [int(v) for v in vals]
        else:
            valid = []
        mask = np.isin(lbl, valid) if valid else np.zeros((self._ny, self._nx), dtype=bool)
        self._road_conn_cache[key] = mask
        return mask

    def key_terrain_points(self) -> tuple[KeyTerrainFeature, ...]:
        return self._key_terrain

    def msr_lines(self) -> list[tuple[str, str, list[tuple[float, float]]]]:
        return self._msr_lines

    def xy_to_rc(self, x: np.ndarray | float, y: np.ndarray | float) -> tuple[np.ndarray, np.ndarray]:
        xmin, _, _, ymax = self._bounds
        c = np.clip(np.round((np.asarray(x) - (xmin + 0.5 * self._cell_size_m)) / self._cell_size_m).astype(int), 0, self._nx - 1)
        r = np.clip(np.round(((ymax - 0.5 * self._cell_size_m) - np.asarray(y)) / self._cell_size_m).astype(int), 0, self._ny - 1)
        return r, c

    def sample_at(self, x: float, y: float) -> dict[str, float]:
        r, c = self.xy_to_rc(x, y)
        ri, ci = int(r), int(c)
        return {
            "elev_m": float(self._elev[ri, ci]),
            "slope_mean_deg": float(self._slope_mean[ri, ci]),
            "slope_p90_deg": float(self._slope_p90[ri, ci]),
            "tpi_m": float(self._tpi[ri, ci]),
            "road_dist_m": float(self._road_dist[ri, ci]),
            "msr_dist_m": float(self._msr_dist[ri, ci]),
            "is_playa": float(self._playa[ri, ci]),
            "valley_relief_m": float(self.valley_relief_grid()[ri, ci]),
        }

    def los_mask(
        self,
        observers_xy: Any,
        targets_xy: Any,
        obs_h: float = 2.5,
        tgt_h: float = 2.5,
        rf_clearance_m: float = 0.0,
    ) -> np.ndarray:
        """Vectorized LOS raycast returning bool array shape (len(obs), len(tgt))."""
        obs = np.atleast_2d(np.asarray(observers_xy, dtype=np.float64))
        tgts = np.atleast_2d(np.asarray(targets_xy, dtype=np.float64))
        n_obs, n_tgt = len(obs), len(tgts)
        if n_obs == 0 or n_tgt == 0:
            return np.zeros((n_obs, n_tgt), dtype=bool)

        xmin, _, _, ymax = self._bounds
        cs = self._cell_size_m
        r_eff = R_EFF_RF if rf_clearance_m > 0.0 else R_EFF_OPTICAL

        orow, ocol = self.xy_to_rc(obs[:, 0], obs[:, 1])
        trow, tcol = self.xy_to_rc(tgts[:, 0], tgts[:, 1])
        z_obs = self._elev[orow, ocol].astype(np.float64) + obs_h
        z_tgt = self._elev[trow, tcol].astype(np.float64) + tgt_h

        ts = np.linspace(0.03, 0.97, 36, dtype=np.float64)
        out = np.zeros((n_obs, n_tgt), dtype=bool)
        # Process observers in batches so (B, T, 36) stays compact
        batch = max(1, min(n_obs, 40000 // max(1, n_tgt)))
        for s in range(0, n_obs, batch):
            e = min(n_obs, s + batch)
            ox = obs[s:e, 0][:, None, None]
            oy = obs[s:e, 1][:, None, None]
            tx = tgts[:, 0][None, :, None]
            ty = tgts[:, 1][None, :, None]
            dx = tx - ox
            dy = ty - oy
            dist_tot = np.hypot(dx[:, :, 0], dy[:, :, 0])[:, :, None]

            px = ox + ts[None, None, :] * dx
            py = oy + ts[None, None, :] * dy
            cols = np.clip(np.round((px - (xmin + 0.5 * cs)) / cs).astype(int), 0, self._nx - 1)
            rows = np.clip(np.round(((ymax - 0.5 * cs) - py) / cs).astype(int), 0, self._ny - 1)
            z_ter = self._elev[rows, cols].astype(np.float64)

            zo = z_obs[s:e][:, None, None]
            zt = z_tgt[None, :, None]
            d1 = ts[None, None, :] * dist_tot
            d2 = (1.0 - ts[None, None, :]) * dist_tot
            curv = (d1 * d2) / (2.0 * r_eff)
            z_ray = zo + ts[None, None, :] * (zt - zo) - curv - rf_clearance_m

            blocked = np.any(z_ter > z_ray, axis=2)
            out[s:e, :] = ~blocked
        return out

    def compute_masked_range_polygon(
        self,
        x: float,
        y: float,
        max_range_m: float,
        obs_h_m: float = 2.5,
        tgt_h_m: float = 2.0,
        n_rays: int = 72,
        step_m: float = 250.0,
        is_rf: bool = False,
    ) -> list[tuple[float, float]]:
        """Cast radial rays over DEM with Earth curvature to return contiguous visible range polygon."""
        xmin, ymin, xmax, ymax = self._bounds
        cs = self._cell_size_m
        r_eff = R_EFF_RF if is_rf else R_EFF_OPTICAL
        rf_clear = 8.0 if is_rf else 0.0

        orow, ocol = self.xy_to_rc(x, y)
        z0 = float(self._elev[int(orow), int(ocol)]) + obs_h_m

        n_steps = max(4, int(math.ceil(max_range_m / step_m)))
        dists = np.linspace(step_m, max_range_m, n_steps, dtype=np.float64)
        angles = np.linspace(0.0, 2.0 * math.pi, n_rays, endpoint=False, dtype=np.float64)

        cos_a = np.cos(angles)[:, None]
        sin_a = np.sin(angles)[:, None]
        px = x + cos_a * dists[None, :]
        py = y + sin_a * dists[None, :]

        in_bounds = (px >= xmin) & (px <= xmax) & (py >= ymin) & (py <= ymax)
        cols = np.clip(np.round((px - (xmin + 0.5 * cs)) / cs).astype(int), 0, self._nx - 1)
        rows = np.clip(np.round(((ymax - 0.5 * cs) - py) / cs).astype(int), 0, self._ny - 1)
        z_ter = self._elev[rows, cols].astype(np.float64)

        # Elevation angle from observer to terrain top vs target top at each step
        curv = (dists[None, :] ** 2) / (2.0 * r_eff)
        ter_ang = (z_ter - curv - z0) / dists[None, :]
        max_ang_before = np.maximum.accumulate(
            np.concatenate([np.full((n_rays, 1), -1e9), ter_ang[:, :-1]], axis=1),
            axis=1,
        )
        tgt_ang = (z_ter + tgt_h_m - curv - rf_clear - z0) / dists[None, :]
        visible = (tgt_ang >= max_ang_before) & in_bounds

        poly: list[tuple[float, float]] = []
        for i in range(n_rays):
            vis_row = visible[i]
            # Furthest visible range before hard permanent ridge horizon
            # Allow brief micro-dip <= 2 steps, stop at permanent ridge block
            max_idx = 0
            blocked_streak = 0
            for j in range(n_steps):
                if vis_row[j]:
                    max_idx = j + 1
                    blocked_streak = 0
                else:
                    blocked_streak += 1
                    if not in_bounds[i, j] or blocked_streak >= 3:
                        break
            r_m = float(dists[max_idx - 1]) if max_idx > 0 else float(step_m * 0.6)
            vx = float(max(xmin + 10.0, min(xmax - 10.0, x + math.cos(float(angles[i])) * r_m)))
            vy = float(max(ymin + 10.0, min(ymax - 10.0, y + math.sin(float(angles[i])) * r_m)))
            poly.append((round(vx, 1), round(vy, 1)))
        if poly:
            poly.append(poly[0])
        return poly

    def masked_coverage_fraction_along_polyline(
        self,
        obs_xy: tuple[float, float],
        pts_xy: Any,
        max_range_m: float,
        obs_h_m: float = 2.5,
        tgt_h_m: float = 2.0,
    ) -> float:
        """Fraction of polyline sample vertices inside max_range_m with clear DEM LOS."""
        arr = np.atleast_2d(np.asarray(pts_xy, dtype=np.float64))
        if len(arr) == 0:
            return 0.0
        dists = np.hypot(arr[:, 0] - obs_xy[0], arr[:, 1] - obs_xy[1])
        in_rng = dists <= max_range_m
        if not np.any(in_rng):
            return 0.0
        los = self.los_mask([obs_xy], arr[in_rng], obs_h=obs_h_m, tgt_h=tgt_h_m)[0]
        return float(np.sum(los)) / float(len(arr))

    def tactical_grid(self) -> Any:
        """Return lazy-cached AB2 TacticalTerrainGrid (4-class mobility, slope veto, cover/concealment)."""
        if self._tactical_grid is None:
            from ipb_compiler.tactics_engine.mobility_grid import TacticalTerrainGrid

            self._tactical_grid = TacticalTerrainGrid(self)
        return self._tactical_grid

    def los_engine(self) -> Any:
        """Return lazy-cached AB2 BresenhamLOSEngine (symmetric raymarch & altitude sweep)."""
        if self._los_engine is None:
            from ipb_compiler.tactics_engine.los_engine import BresenhamLOSEngine

            self._los_engine = BresenhamLOSEngine(self)
        return self._los_engine

    def symmetric_los_pct(
        self,
        obs_xy: tuple[float, float],
        tgt_xy: tuple[float, float],
        obs_h: float = 2.5,
        tgt_h: float = 2.0,
        max_range_m: float = 4000.0,
        is_rf: bool = False,
    ) -> float:
        """Compute symmetric 0.5*(A->B + B->A) Bresenham LOS clarity in [0, 100]."""
        return float(
            self.los_engine().symmetric_los_pct(
                obs_xy,
                tgt_xy,
                obs_h=obs_h,
                tgt_h=tgt_h,
                max_range_m=max_range_m,
                is_rf=is_rf,
            )
        )

    def min_clearing_altitude_m(
        self,
        obs_xy: tuple[float, float],
        tgt_xy: tuple[float, float],
        tgt_h: float = 2.0,
        min_alt_m: float = 8.0,
        max_alt_m: float = 50.0,
        max_range_m: float = 8000.0,
        is_rf: bool = False,
    ) -> float | None:
        """Sweep 8..50 m altitude up to 8000 m returning minimum clearing height."""
        return self.los_engine().min_clearing_altitude_m(
            obs_xy,
            tgt_xy,
            tgt_h=tgt_h,
            min_alt_m=min_alt_m,
            max_alt_m=max_alt_m,
            max_range_m=max_range_m,
            is_rf=is_rf,
        )
