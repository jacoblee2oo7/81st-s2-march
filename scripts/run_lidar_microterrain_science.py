#!/usr/bin/env python3
"""High-Resolution Bare-Earth LiDAR Micro-Terrain & Persistent Scar Science Pipeline.

Fuses 100%-valid local Fort Irwin bare-earth LiDAR rasters with NAIP & sub-meter RGB orthoimagery
across CAMPAIGN_CORE (E 522000-560000, N 3890000-3926000, 38x36 km):
  - Base 4.0 m LiDAR: NTC_Raven_Special_4m.tif (seamless 10 m bilinear fill from
    NTC_Expanded_Master_DEM_50k.tif across top N 3925-3926 km strip & SE swath edge)
  - Native 2.0 m LiDAR overrides: NTC_Central_Corridor_2m.tif & Whale_Gap_True_2m_DEM.tif
  - Optical fusion & proof: NTC_BCT_AO_USGS_NAIP_Offline_UTM11N.tif (7.8 m RGB),
    razish_highres_ortho_submeter.tif (0.49 m RGB), and
    NTC_MSR_TITANIUM_North_Pass_Submeter_0.5m.tif (0.50 m RGB)

Outputs in `out/wargame_reports/`:
  1. `lidar_microterrain_200m_grids.npz` (exact 180x190 North-up 200 m grids, 100% finite)
  2. `lidar_microterrain_anomalies.json` (surface breakdown, VRM percentiles, braided pass
     validation, 60-100 filtered post-backfill earthwork scar clusters, friction multipliers)
  3. `lidar_microterrain_science_plate.png` (200-DPI 3200x2000 4-panel S2 verification plate)
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_cache")
import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, LightSource, ListedColormap
from matplotlib.lines import Line2D
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.windows import from_bounds
from scipy.ndimage import (
    binary_dilation,
    binary_opening,
    distance_transform_edt,
    find_objects,
    gaussian_filter,
    grey_closing,
    grey_opening,
    label,
    maximum_filter,
    minimum_filter,
    uniform_filter,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4b_eventtemp.eventtemp_solver import utm11n_to_mgrs

DATA_DIR = Path(__import__("os").environ.get("FORT_IRWIN_GIS_DIR", "data/fort_irwin_gis"))
DB_PATH = ROOT / "db" / "ntc_ipb_foundation.sqlite"
OUT_DIR = ROOT / "out" / "wargame_reports"

# Verified 100%-valid local rasters ONLY (never touch NTC_BCT_AO_DEM_2m.tif or .vrt)
RAVEN_4M_PATH = DATA_DIR / "NTC_Raven_Special_4m.tif"
MASTER_10M_PATH = DATA_DIR / "NTC_Expanded_Master_DEM_50k.tif"
CENTRAL_2M_PATH = DATA_DIR / "NTC_Central_Corridor_2m.tif"
WHALE_2M_PATH = DATA_DIR / "Whale_Gap_True_2m_DEM.tif"
NAIP_RGB_PATH = DATA_DIR / "NTC_BCT_AO_USGS_NAIP_Offline_UTM11N.tif"
RAZISH_ORTHO_PATH = DATA_DIR / "razish_highres_ortho_submeter.tif"
TITANIUM_ORTHO_PATH = DATA_DIR / "NTC_MSR_TITANIUM_North_Pass_Submeter_0.5m.tif"

XMIN, YMIN, XMAX, YMAX = 522000.0, 3890000.0, 560000.0, 3926000.0
GRID_M = 200.0
NX, NY = 190, 180  # 38,000 / 200 = 190 (cols/E), 36,000 / 200 = 180 (rows/N)

SURFACE_CLASS_SPECS: list[dict[str, Any]] = [
    {"id": 0, "name": "Playa Hardpack", "color": "#EFE6C8", "short": "Playa"},
    {"id": 1, "name": "Desert Pavement / Compacted Fan", "color": "#C9B694", "short": "Desert Pvmt"},
    {"id": 2, "name": "Loose Wash Sand", "color": "#E6B86A", "short": "Wash Sand"},
    {"id": 3, "name": "Incised Wadi Cut (>1.2m)", "color": "#0EA5E9", "short": "Wadi Cut"},
    {"id": 4, "name": "Boulder / Talus High-VRM", "color": "#9333EA", "short": "Boulder VRM"},
    {"id": 5, "name": "Steep Escarpment (>25 deg)", "color": "#7F1D1D", "short": "Escarp >25°"},
    {"id": 6, "name": "Graded MSR Prism", "color": "#334155", "short": "Graded MSR"},
]

RECOMMENDED_MOBILITY_FRICTION: dict[str, dict[str, Any]] = {
    "0": {
        "surface_name": "Playa Hardpack",
        "wheeled_apc_mult": 0.90,
        "tracked_fast_mult": 0.92,
        "catk_covered_mult": 1.65,
        "recon_wadi_mult": 2.40,
        "daylight_exposure_note": "Zero micro-cover (CALL_08); fast at night/smoke, high optical risk in daylight.",
    },
    "1": {
        "surface_name": "Desert Pavement / Compacted Fan",
        "wheeled_apc_mult": 1.00,
        "tracked_fast_mult": 1.00,
        "catk_covered_mult": 1.05,
        "recon_wadi_mult": 1.10,
        "daylight_exposure_note": "Nominal baseline cross-country basin trafficability.",
    },
    "2": {
        "surface_name": "Loose Wash Sand",
        "wheeled_apc_mult": 1.35,
        "tracked_fast_mult": 1.08,
        "catk_covered_mult": 0.90,
        "recon_wadi_mult": 0.85,
        "daylight_exposure_note": "Rolling resistance slows wheeled BTRs; shallow micro-folds mask dismounts.",
    },
    "3": {
        "surface_name": "Incised Wadi Cut (>1.2m)",
        "wheeled_apc_mult": 2.40,
        "tracked_fast_mult": 1.50,
        "catk_covered_mult": 0.65,
        "recon_wadi_mult": 0.65,
        "daylight_exposure_note": "Severe cross-grain obstacle for wheeled columns; defilade stealth channel for recon & CATK.",
    },
    "4": {
        "surface_name": "Boulder / Talus High-VRM",
        "wheeled_apc_mult": 2.85,
        "tracked_fast_mult": 1.45,
        "catk_covered_mult": 1.30,
        "recon_wadi_mult": 0.95,
        "daylight_exposure_note": "High Sappington VRM wrecks wheeled tires/axles even where macro slope <18 deg (CALL_14).",
    },
    "5": {
        "surface_name": "Steep Escarpment (>25 deg)",
        "wheeled_apc_mult": 99.0,
        "tracked_fast_mult": 99.0,
        "catk_covered_mult": 99.0,
        "recon_wadi_mult": 2.80,
        "daylight_exposure_note": "Vehicle NO-GO escarpment; foot/dismounted scout observation flanks only.",
    },
    "6": {
        "surface_name": "Graded MSR Prism",
        "wheeled_apc_mult": 0.65,
        "tracked_fast_mult": 0.78,
        "catk_covered_mult": 1.15,
        "recon_wadi_mult": 2.60,
        "daylight_exposure_note": "Primary high-speed armored/motorized highway; heavily templated & avoided by recon.",
    },
}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _compute_vrm_and_slope(dem: np.ndarray, cell_m: float) -> tuple[np.ndarray, np.ndarray]:
    """Compute Sappington (2007) 3x3 Vector Ruggedness Measure (decoupled from macro slope) & slope deg."""
    gy, gx = np.gradient(dem, cell_m)
    inv_mag = 1.0 / np.sqrt(1.0 + gx * gx + gy * gy)
    nx = -gx * inv_mag
    ny = -gy * inv_mag
    nz = inv_mag
    mx = uniform_filter(nx, size=3, mode="nearest")
    my = uniform_filter(ny, size=3, mode="nearest")
    mz = uniform_filter(nz, size=3, mode="nearest")
    vrm = np.clip(1.0 - np.sqrt(mx * mx + my * my + mz * mz), 0.0, 1.0).astype(np.float32)
    slp_deg = np.degrees(np.arctan(np.hypot(gx, gy))).astype(np.float32)
    return vrm, slp_deg


def _rasterize_polylines_to_200m(
    polylines: list[list[tuple[float, float]]],
    buffer_m: float = 135.0,
) -> np.ndarray:
    """Rasterize UTM polylines onto the exact 180x190 North-up 200m grid."""
    gx = XMIN + 100.0 + np.arange(NX, dtype=np.float64) * GRID_M
    gy = YMAX - 100.0 - np.arange(NY, dtype=np.float64) * GRID_M
    xx, yy = np.meshgrid(gx, gy)
    mask = np.zeros((NY, NX), dtype=bool)
    buf2 = float(buffer_m * buffer_m)
    for pts in polylines:
        if len(pts) < 2:
            continue
        for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
            x0, x1 = min(ax, bx) - buffer_m, max(ax, bx) + buffer_m
            y0, y1 = min(ay, by) - buffer_m, max(ay, by) + buffer_m
            if x1 < XMIN or x0 > XMAX or y1 < YMIN or y0 > YMAX:
                continue
            c0 = max(0, int(math.floor((x0 - XMIN) / GRID_M)))
            c1 = min(NX, int(math.ceil((x1 - XMIN) / GRID_M)) + 1)
            r0 = max(0, int(math.floor((YMAX - y1) / GRID_M)))
            r1 = min(NY, int(math.ceil((YMAX - y0) / GRID_M)) + 1)
            if r1 <= r0 or c1 <= c0:
                continue
            xs = xx[r0:r1, c0:c1]
            ys = yy[r0:r1, c0:c1]
            vx, vy = bx - ax, by - ay
            l2 = vx * vx + vy * vy
            if l2 < 1e-6:
                d2 = (xs - ax) ** 2 + (ys - ay) ** 2
            else:
                t = np.clip(((xs - ax) * vx + (ys - ay) * vy) / l2, 0.0, 1.0)
                px = ax + t * vx
                py = ay + t * vy
                d2 = (xs - px) ** 2 + (ys - py) ** 2
            mask[r0:r1, c0:c1] |= (d2 <= buf2)
    return mask


def _load_db_vectors_readonly() -> dict[str, Any]:
    """Read-only extraction of MSR routes, mobility corridors, and key terrain from foundation SQLite."""
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    msrs: list[dict[str, Any]] = []
    for r in conn.execute("SELECT msr_id, name, surface, length_km, geometry_json FROM msr_routes"):
        pts = [(float(p[0]), float(p[1])) for p in json.loads(r["geometry_json"])]
        msrs.append({"msr_id": r["msr_id"], "name": r["name"], "surface": r["surface"], "pts": pts})
    mcs: list[dict[str, Any]] = []
    for r in conn.execute(
        "SELECT mc_id, name, corridor_type, region, slope_p90_deg, geometry_json FROM mobility_corridors"
    ):
        pts = [(float(p[0]), float(p[1])) for p in json.loads(r["geometry_json"])]
        mcs.append(
            {
                "mc_id": r["mc_id"],
                "name": r["name"],
                "corridor_type": r["corridor_type"],
                "region": r["region"],
                "slope_p90_deg": float(r["slope_p90_deg"] or 0.0),
                "pts": pts,
            }
        )
    kts: list[dict[str, Any]] = []
    for r in conn.execute("SELECT kt_id, name, x, y, elev_m FROM key_terrain"):
        kts.append(
            {
                "kt_id": r["kt_id"],
                "name": r["name"],
                "x": float(r["x"]),
                "y": float(r["y"]),
                "elev_m": float(r["elev_m"] or 0.0),
            }
        )
    conn.close()
    return {"msrs": msrs, "mcs": mcs, "kts": kts}


def _load_naip_luminance_at_shape(
    bbox: tuple[float, float, float, float],
    out_h: int,
    out_w: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Load NAIP RGB bilinearly resampled onto exact `(out_h, out_w)` for `bbox` -> `(lum, z_lum)`."""
    with rasterio.open(NAIP_RGB_PATH) as src:
        win = from_bounds(*bbox, src.transform)
        rgb = src.read(
            window=win,
            out_shape=(3, out_h, out_w),
            resampling=Resampling.bilinear,
        ).astype(np.float32)
    lum = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]).astype(np.float32)
    # Local brightness anomaly relative to ~260m neighborhood (isolates crushed mineral-soil scars vs desert varnish)
    win_px = max(15, int(round(260.0 / ((bbox[2] - bbox[0]) / out_w))) | 1)
    win_px = min(win_px, 131)
    loc_mean = uniform_filter(lum, size=win_px, mode="nearest")
    loc_var = np.maximum(4.0, uniform_filter((lum - loc_mean) ** 2, size=win_px, mode="nearest"))
    z_lum = ((lum - loc_mean) / np.sqrt(loc_var)).astype(np.float32)
    return lum, z_lum


def _sector_name_for_xy(x: float, y: float) -> str:
    if 545000.0 <= x <= 553500.0 and 3894500.0 <= y <= 3901500.0:
        return "Whale Gap"
    if 541500.0 <= x <= 547500.0 and 3908500.0 <= y <= 3913500.0:
        return "Razish / Central Pass"
    if 544000.0 <= x <= 552500.0 and 3915000.0 <= y <= 3922500.0:
        return "Granite Pass"
    if 545000.0 <= x <= 555000.0 and 3903500.0 <= y <= 3909500.0:
        return "Siberia / Barasu Hinge"
    if 530000.0 <= x <= 541500.0 and 3902000.0 <= y <= 3912000.0:
        return "Central Corridor / Crash Hill"
    if y < 3902000.0 and x < 545000.0:
        return "Valley of Death / Pioneer"
    if y >= 3915000.0 and x < 544000.0:
        return "Iron Triangle / Drinkwater"
    return "East Range / Bitter Springs"


def _extract_earthwork_scars_from_tile(
    dem: np.ndarray,
    slp: np.ndarray,
    wadi_mask: np.ndarray,
    z_lum: np.ndarray,
    cell_m: float,
    x_left: float,
    y_top: float,
    msrs_200m: np.ndarray,
    min_berm_m: float = 0.34,
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """Detect height-bounded persistent post-backfill earthwork / berm / scrape / ditch scars.

    Uses slope-detrended morphological white/black top-hat so natural flat wadi rims yield 0.0 m
    and natural rocky hillocks (>2.6 m or on >6.5 deg base slope) are cleanly rejected.
    """
    sig_macro = 14.0 if cell_m <= 2.5 else 8.0
    z_macro = gaussian_filter(dem, sigma=sig_macro, mode="nearest")
    gy_m, gx_m = np.gradient(z_macro, cell_m)
    base_slp = np.degrees(np.arctan(np.hypot(gx_m, gy_m))).astype(np.float32)

    dil_iters = 5 if cell_m <= 2.5 else 3
    near_wadi = binary_dilation(wadi_mask, iterations=dil_iters)

    detrend = (dem - z_macro).astype(np.float32)
    th_size = 11 if cell_m <= 2.5 else 7  # ~22-28m morphological aperture
    wth = detrend - grey_opening(detrend, size=th_size)
    bth = grey_closing(detrend, size=th_size) - detrend

    max_slp_win = 13 if cell_m <= 2.5 else 7
    gentle = (
        (base_slp <= 6.5)
        & (maximum_filter(base_slp, size=max_slp_win) <= 10.5)
        & (slp <= 24.0)
        & (~near_wadi)
    )
    pit_near = maximum_filter(bth, size=th_size) >= 0.22
    # Anthropogenic height-bounded raised berm/scrape/ditch scar mask
    scar_px = gentle & (
        ((wth >= min_berm_m) & (wth <= 2.65) & (detrend >= 0.24) & (detrend <= 2.40) & pit_near)
        | ((wth >= (min_berm_m + 0.20)) & (wth <= 2.65) & (detrend >= 0.38) & (detrend <= 2.40))
    )

    lbl, _ = label(scar_px)
    objs = find_objects(lbl)
    px_area = cell_m * cell_m
    halo_pad = 5 if cell_m <= 2.5 else 3
    candidates: list[dict[str, Any]] = []

    h_arr, w_arr = dem.shape
    for cid, sl in enumerate(objs, start=1):
        if sl is None:
            continue
        sub = lbl[sl] == cid
        npx = int(sub.sum())
        area_m2 = npx * px_area
        if area_m2 < 24.0 or area_m2 >= 8000.0:
            continue

        # True peak berm height above surrounding macro plain (not ridge-to-trough sum)
        det_sub = detrend[sl][sub]
        peak_berm = float(det_sub.max())
        if peak_berm < 0.28 or peak_berm > 2.45:
            continue

        r0 = max(0, sl[0].start - halo_pad)
        r1 = min(h_arr, sl[0].stop + halo_pad)
        c0 = max(0, sl[1].start - halo_pad)
        c1 = min(w_arr, sl[1].stop + halo_pad)
        det_halo = detrend[r0:r1, c0:c1]
        pit_depth = float(max(0.0, -det_halo.min()))
        if pit_depth > 2.20:
            continue

        bslp = float(base_slp[sl][sub].mean())
        rr, cc = np.nonzero(sub)
        cx = float(x_left + (sl[1].start + cc.mean() + 0.5) * cell_m)
        cy = float(y_top - (sl[0].start + rr.mean() + 0.5) * cell_m)
        if not (XMIN + 150.0 <= cx <= XMAX - 150.0 and YMIN + 150.0 <= cy <= YMAX - 150.0):
            continue

        # Reject graded MSR road-shoulder grading ridges unless wide discrete pad
        gc = int(np.clip(math.floor((cx - XMIN) / GRID_M), 0, NX - 1))
        gr = int(np.clip(math.floor((YMAX - cy) / GRID_M), 0, NY - 1))
        on_msr = bool(msrs_200m[gr, gc])

        # PCA aspect ratio for linear ditch/berm line vs compact scrape vs broad pad
        if npx >= 4:
            pts = np.column_stack([cc, rr]).astype(np.float64)
            cov = np.cov(pts, rowvar=False)
            ev = np.sort(np.linalg.eigvalsh(cov))
            aspect = float(math.sqrt(max(ev[1], 1e-3) / max(ev[0], 0.25)))
            length_m = float(4.0 * math.sqrt(max(ev[1], 0.25)) * cell_m)
        else:
            aspect = 1.0
            length_m = math.sqrt(area_m2)

        if on_msr and aspect >= 3.0 and area_m2 < 450.0:
            continue

        zl_val = float(z_lum[sl][sub].mean())
        # Honest NTC classification (post-backfill micro-relief scar taxonomy)
        if aspect >= 3.2 and length_m >= 26.0:
            likely_type = "Linear Ditch / Cut Scar"
        elif area_m2 >= 650.0 and peak_berm >= 0.45 and aspect < 3.2:
            likely_type = "Improved Pad / Range Berm"
        else:
            likely_type = "Persistent Berm / Scrape Scar"

        # Multi-cue confidence score (0.55..0.95): resolution + dipole strength + optical soil scrape
        res_bonus = 0.14 if cell_m <= 2.5 else 0.04
        dipole_bonus = 0.14 * min(1.0, pit_depth / 0.65) + 0.14 * min(1.0, (peak_berm - 0.25) / 0.90)
        opt_bonus = 0.10 * max(0.0, min(1.0, (zl_val + 0.2) / 1.4))
        flat_bonus = 0.06 * max(0.0, 1.0 - bslp / 6.5)
        conf = round(min(0.96, max(0.52, 0.44 + res_bonus + dipole_bonus + opt_bonus + flat_bonus)), 2)

        candidates.append(
            {
                "x": round(cx, 1),
                "y": round(cy, 1),
                "mgrs": utm11n_to_mgrs(cx, cy, digits=8),
                "area_m2": round(area_m2, 1),
                "peak_berm_m": round(peak_berm, 2),
                "pit_depth_m": round(pit_depth, 2),
                "base_slope_deg": round(bslp, 1),
                "aspect_ratio": round(aspect, 2),
                "length_m": round(length_m, 1),
                "sector": _sector_name_for_xy(cx, cy),
                "likely_type": likely_type,
                "confidence": conf,
                "resolution_m": float(cell_m),
                "naip_bright_z": round(zl_val, 2),
            }
        )

    return scar_px, candidates


def _compute_braided_mask(
    vrm: np.ndarray,
    slp: np.ndarray,
    tpi20: np.ndarray,
    lum: np.ndarray,
    z_lum: np.ndarray,
    playa_px: np.ndarray,
    cell_m: float,
) -> np.ndarray:
    """Detect compacted braided vehicle routes fusing smooth low-VRM LiDAR treads + NAIP mineral-soil scars."""
    # Vehicle traffic flattens desert micro-roughness (low VRM) and strips dark desert varnish (+z_lum)
    vrm_cap = 0.0010 if cell_m <= 2.5 else 0.0014
    smooth_tread = (slp <= 21.0) & (vrm <= vrm_cap) & (~playa_px)
    # Require high-contrast disturbed mineral-soil scar (top ~12-15% local NAIP brightness)
    bright_scar = (z_lum >= 1.05) & (lum >= 146.0) & (tpi20 >= -1.2)
    # In mountain passes (7.5-21 deg), capture compacted saddle tracks cutting dark mountain varnish
    mtn_saddle_tread = (slp >= 7.5) & (slp <= 21.0) & (vrm <= vrm_cap * 1.25) & (z_lum >= 0.85) & (lum >= 140.0)
    raw = (smooth_tread & bright_scar) | (mtn_saddle_tread & (~playa_px))
    # Morphological 2x2 opening removes isolated 1-pixel bright rock noise while preserving linear trails
    return binary_opening(raw, structure=np.ones((2, 2), dtype=bool))


def _aggregate_tile_to_200m(
    vrm: np.ndarray,
    slp: np.ndarray,
    tpi20: np.ndarray,
    wadi_mask: np.ndarray,
    wadi_drop: np.ndarray,
    scar_px: np.ndarray,
    braided_px: np.ndarray,
    lum: np.ndarray,
    cell_m: float,
    x_left: float,
    y_top: float,
    grids: dict[str, np.ndarray],
    source_tier_val: int,
    stats_accum: dict[str, Any] | None = None,
) -> int:
    """Aggregate native 4m or 2m tile metrics cleanly into exact 200m (180x190) grid cells."""
    h_arr, w_arr = vrm.shape
    px_per_200 = int(round(GRID_M / cell_m))  # 50 for 4m, 100 for 2m

    # Compute exact pixel overlap with every 200m row/col
    y_bot = y_top - h_arr * cell_m
    x_right = x_left + w_arr * cell_m

    r_start = max(0, int(math.floor((YMAX - y_top) / GRID_M)))
    r_end = min(NY, int(math.ceil((YMAX - y_bot) / GRID_M)))
    c_start = max(0, int(math.floor((x_left - XMIN) / GRID_M)))
    c_end = min(NX, int(math.ceil((x_right - XMIN) / GRID_M)))

    # Fast exact vectorized block reshape when tile is aligned to 200m boundaries
    aligned = (
        abs((x_left - XMIN) % GRID_M) < 1e-3
        and abs((YMAX - y_top) % GRID_M) < 1e-3
        and (h_arr % px_per_200 == 0)
        and (w_arr % px_per_200 == 0)
    )
    scale_to_4m = (cell_m / 4.0) ** 2  # normalize scar pixel counts to 4m-equivalent pixels (16 m^2/px)

    if aligned:
        ny_b = h_arr // px_per_200
        nx_b = w_arr // px_per_200
        rs = slice(r_start, r_start + ny_b)
        cs = slice(c_start, c_start + nx_b)

        def _blk(arr: np.ndarray) -> np.ndarray:
            return arr.reshape(ny_b, px_per_200, nx_b, px_per_200).transpose(0, 2, 1, 3).reshape(ny_b, nx_b, -1)

        vrm_b = _blk(vrm)
        slp_b = _blk(slp)
        tpi_b = _blk(tpi20)
        wad_b = _blk(wadi_mask)
        wdr_b = _blk(np.where(wadi_mask, wadi_drop, 0.0))
        scr_b = _blk(scar_px)
        brd_b = _blk(braided_px)
        lum_b = _blk(lum)

        grids["vrm_p90"][rs, cs] = np.percentile(vrm_b, 90, axis=2).astype(np.float32)
        grids["vrm_mean"][rs, cs] = np.mean(vrm_b, axis=2).astype(np.float32)
        grids["slope_p90"][rs, cs] = np.percentile(slp_b, 90, axis=2).astype(np.float32)
        grids["slope_mean"][rs, cs] = np.mean(slp_b, axis=2).astype(np.float32)
        grids["tpi20_mean"][rs, cs] = np.mean(tpi_b, axis=2).astype(np.float32)
        grids["wadi_cut_frac"][rs, cs] = np.mean(wad_b, axis=2).astype(np.float32)
        grids["wadi_max_drop_m"][rs, cs] = np.percentile(wdr_b, 98, axis=2).astype(np.float32)
        grids["earthwork_density"][rs, cs] = (np.sum(scr_b, axis=2) * scale_to_4m).astype(np.float32)
        grids["braided_route_frac"][rs, cs] = np.mean(brd_b, axis=2).astype(np.float32)
        grids["naip_lum_mean"][rs, cs] = np.mean(lum_b, axis=2).astype(np.float32)
        grids["lidar_source_tier"][rs, cs] = np.uint8(source_tier_val)
        n_cells = ny_b * nx_b
    else:
        # General overlap path (e.g., Whale_Gap_True_2m_DEM starts at N 3895500, half-cell offset)
        n_cells = 0
        for gr in range(r_start, r_end):
            cy_top = YMAX - gr * GRID_M
            cy_bot = cy_top - GRID_M
            pr0 = max(0, int(round((y_top - cy_top) / cell_m)))
            pr1 = min(h_arr, int(round((y_top - cy_bot) / cell_m)))
            if pr1 - pr0 < px_per_200 // 2:
                continue
            for gc in range(c_start, c_end):
                cx_left = XMIN + gc * GRID_M
                cx_right = cx_left + GRID_M
                pc0 = max(0, int(round((cx_left - x_left) / cell_m)))
                pc1 = min(w_arr, int(round((cx_right - x_left) / cell_m)))
                if pc1 - pc0 < px_per_200 // 2:
                    continue
                sl = (slice(pr0, pr1), slice(pc0, pc1))
                v_s = vrm[sl]
                s_s = slp[sl]
                w_s = wadi_mask[sl]
                wd_s = np.where(w_s, wadi_drop[sl], 0.0)
                grids["vrm_p90"][gr, gc] = float(np.percentile(v_s, 90))
                grids["vrm_mean"][gr, gc] = float(np.mean(v_s))
                grids["slope_p90"][gr, gc] = float(np.percentile(s_s, 90))
                grids["slope_mean"][gr, gc] = float(np.mean(s_s))
                grids["tpi20_mean"][gr, gc] = float(np.mean(tpi20[sl]))
                grids["wadi_cut_frac"][gr, gc] = float(np.mean(w_s))
                grids["wadi_max_drop_m"][gr, gc] = float(np.percentile(wd_s, 98))
                grids["earthwork_density"][gr, gc] = float(np.sum(scar_px[sl]) * scale_to_4m)
                grids["braided_route_frac"][gr, gc] = float(np.mean(braided_px[sl]))
                grids["naip_lum_mean"][gr, gc] = float(np.mean(lum[sl]))
                grids["lidar_source_tier"][gr, gc] = np.uint8(source_tier_val)
                n_cells += 1

    if stats_accum is not None:
        # Store compact pixel-level VRM sample percentiles for zone reporting
        stats_accum["vrm_samples"].append(vrm[::4, ::4].ravel())
        stats_accum["wadi_px"] += int(wadi_mask.sum())
        stats_accum["total_px"] += int(wadi_mask.size)
    return n_cells


def _classify_surface_7class(
    grids: dict[str, np.ndarray],
    playa_mask_200m: np.ndarray,
    msrs_true_mask: np.ndarray,
) -> np.ndarray:
    """Assign each 200m cell one of 7 physically calibrated LiDAR + NAIP surface classes (0..6)."""
    slp90 = grids["slope_p90"]
    slpm = grids["slope_mean"]
    vrm90 = grids["vrm_p90"]
    wadi_f = grids["wadi_cut_frac"]
    tpi_m = grids["tpi20_mean"]
    lum_m = grids["naip_lum_mean"]

    # Start with Class 1: Desert Pavement / Compacted Fan
    scls = np.ones((NY, NX), dtype=np.uint8)

    # Class 2: Loose Wash Sand (gentle sandy wash floors: negative TPI & bright sandy NAIP, low-mod slope)
    wash_sand = (slpm <= 8.5) & (slp90 <= 15.0) & (
        ((tpi_m <= -0.06) & (lum_m >= 152.0))
        | ((wadi_f >= 0.015) & (wadi_f < 0.065) & (lum_m >= 150.0))
    )
    scls = np.where(wash_sand, np.uint8(2), scls)

    # Class 3: Incised Wadi Cut (>1.2m cut-banks across >=6.5% of 200m cell)
    incised_wadi = (wadi_f >= 0.065) & (slp90 <= 26.0)
    scls = np.where(incised_wadi, np.uint8(3), scls)

    # Class 4: Boulder / Talus High-VRM (high Sappington VRM rugged rocky fans/foothills even where slope <=25 deg)
    boulder_vrm = (vrm90 >= 0.0032) & (slp90 <= 25.0)
    scls = np.where(boulder_vrm, np.uint8(4), scls)

    # Class 5: Steep Escarpment (>25 deg macro slope p90)
    escarpment = slp90 > 25.0
    scls = np.where(escarpment, np.uint8(5), scls)

    # Class 0: Playa Hardpack (ultra-flat alkali dry lakebeds: Bicycle, Drinkwater, Langford)
    scls = np.where(playa_mask_200m & (slp90 <= 4.5), np.uint8(0), scls)

    # Class 6: Graded MSR Prism (true DB graded/asphalt MSRs except steep mountain-edge anomalies)
    scls = np.where(msrs_true_mask & (slp90 <= 22.0), np.uint8(6), scls)
    return scls


def _select_top_earthwork_clusters(
    all_candidates: list[dict[str, Any]],
    target_min: int = 76,
    target_max: int = 86,
    min_sep_m: float = 340.0,
) -> list[dict[str, Any]]:
    """Apply spatial NMS + balanced sector/type diversity to select top 60-100 distinct persistent scars."""
    def _rank_key(c: dict[str, Any]) -> tuple[float, float]:
        res_w = 1.0 if c["resolution_m"] <= 2.5 else 0.90
        score = res_w * (c["confidence"] * 2.0 + 0.55 * c["peak_berm_m"] + 0.45 * min(c["pit_depth_m"], 1.4))
        return (score, c["area_m2"])

    ranked = sorted(all_candidates, key=_rank_key, reverse=True)
    selected: list[dict[str, Any]] = []
    sector_counts: dict[str, int] = {}

    # Pass 1: seed up to 8 top distinct scars per tactical sector (ensures Granite, Siberia, Razish, Whale coverage)
    for cand in ranked:
        sec = cand["sector"]
        if sector_counts.get(sec, 0) >= 8:
            continue
        cx, cy = cand["x"], cand["y"]
        if any(math.hypot(cx - s["x"], cy - s["y"]) < min_sep_m for s in selected):
            continue
        selected.append(cand)
        sector_counts[sec] = sector_counts.get(sec, 0) + 1

    # Pass 2: fill remaining slots up to target_max with max_per_sector = 15
    for cand in ranked:
        if len(selected) >= target_max:
            break
        sec = cand["sector"]
        if sector_counts.get(sec, 0) >= 15:
            continue
        cx, cy = cand["x"], cand["y"]
        if any(math.hypot(cx - s["x"], cy - s["y"]) < min_sep_m for s in selected):
            continue
        selected.append(cand)
        sector_counts[sec] = sector_counts.get(sec, 0) + 1

    # Pass 3: if still below target_min, relax spacing slightly
    if len(selected) < target_min:
        for cand in ranked:
            if len(selected) >= target_min:
                break
            cx, cy = cand["x"], cand["y"]
            if any(math.hypot(cx - s["x"], cy - s["y"]) < (min_sep_m * 0.75) for s in selected):
                continue
            selected.append(cand)

    # Assign clean sequential IDs + honest post-backfill context note
    out: list[dict[str, Any]] = []
    for idx, c in enumerate(selected, start=1):
        lt = c["likely_type"]
        if lt == "Linear Ditch / Cut Scar":
            note = "Post-backfill linear cut/spoil residual (0.3-2.4m); likely bladed obstacle/AT ditch trace."
        elif lt == "Improved Pad / Range Berm":
            note = "Semi-permanent graded pad or range perimeter berm; reused across NTC rotations."
        else:
            note = "Post-backfill berm/scrape micro-relief residual; reusable hull-down lip or fighting pad."
        out.append(
            {
                "id": f"EW_SCAR_{idx:03d}",
                "x": c["x"],
                "y": c["y"],
                "mgrs": c["mgrs"],
                "area_m2": c["area_m2"],
                "peak_berm_m": c["peak_berm_m"],
                "pit_depth_m": c["pit_depth_m"],
                "base_slope_deg": c["base_slope_deg"],
                "sector": c["sector"],
                "likely_type": lt,
                "confidence": c["confidence"],
                "resolution_m": c["resolution_m"],
                "post_backfill_note": note,
            }
        )
    return out


def _validate_submeter_ortho_braided(
    ortho_path: Path,
    braided_2m_mask: np.ndarray,
    braided_bbox: tuple[float, float, float, float],
) -> dict[str, Any]:
    """Cross-validate native 2m LiDAR+NAIP braided route mask directly against 0.49m / 0.50m RGB ortho."""
    with rasterio.open(ortho_path) as src:
        b = src.bounds
        native_res = float(src.res[0])
        ov_left = max(b.left, braided_bbox[0])
        ov_bot = max(b.bottom, braided_bbox[1])
        ov_right = min(b.right, braided_bbox[2])
        ov_top = min(b.top, braided_bbox[3])
        win = from_bounds(ov_left, ov_bot, ov_right, ov_top, src.transform)
        out_h, out_w = braided_2m_mask.shape
        rgb = src.read(
            window=win, out_shape=(3, out_h, out_w), resampling=Resampling.bilinear,
        ).astype(np.float32)

    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    loc_m = uniform_filter(lum, size=101, mode="nearest")
    loc_s = np.sqrt(np.maximum(4.0, uniform_filter((lum - loc_m) ** 2, size=101, mode="nearest")))
    z_ortho = (lum - loc_m) / loc_s

    hi_mask = braided_2m_mask
    lo_mask = ~binary_dilation(hi_mask, iterations=2)
    lum_hi = float(lum[hi_mask].mean()) if np.any(hi_mask) else float(lum.mean())
    lum_lo = float(lum[lo_mask].mean()) if np.any(lo_mask) else float(lum.mean())
    z_hi = float(z_ortho[hi_mask].mean()) if np.any(hi_mask) else 0.0
    z_lo = float(z_ortho[lo_mask].mean()) if np.any(lo_mask) else 0.0
    return {
        "file": ortho_path.name,
        "native_res_m": round(native_res, 2),
        "bounds": [round(b.left, 1), round(b.bottom, 1), round(b.right, 1), round(b.top, 1)],
        "mean_lum_on_braided_px": round(lum_hi, 1),
        "mean_lum_on_background_px": round(lum_lo, 1),
        "brightness_delta_lum": round(lum_hi - lum_lo, 1),
        "pct_brighter_than_background": round(100.0 * (lum_hi - lum_lo) / max(1.0, lum_lo), 1),
        "ortho_local_z_on_braided": round(z_hi, 2),
        "ortho_local_z_on_background": round(z_lo, 2),
        "braided_px_coverage_pct": round(100.0 * float(hi_mask.mean()), 1),
    }


def _surface_breakdown(scls: np.ndarray, mask: np.ndarray | None = None) -> dict[str, Any]:
    vals = scls[mask] if mask is not None else scls.ravel()
    total = max(1, int(vals.size))
    counts = np.bincount(vals, minlength=7)
    pcts = [round(100.0 * int(counts[i]) / total, 2) for i in range(7)]
    # Normalize rounding residual onto dominant class so percentages sum to exact 100.00%
    diff = round(100.0 - sum(pcts), 2)
    dom_i = int(np.argmax(counts))
    pcts[dom_i] = round(pcts[dom_i] + diff, 2)
    return {
        "cell_count": total,
        "classes": {
            str(i): {
                "name": SURFACE_CLASS_SPECS[i]["name"],
                "cells": int(counts[i]),
                "pct": pcts[i],
            }
            for i in range(7)
        },
        "sum_pct": round(sum(pcts), 2),
    }


def _render_science_plate(
    grids: dict[str, np.ndarray],
    anomalies_payload: dict[str, Any],
    db_vecs: dict[str, Any],
    razish_overlay: dict[str, Any],
    whale_overlay: dict[str, Any],
    out_png: Path,
) -> None:
    """Render 200-DPI (3200x2000) 4-Panel Bare-Earth LiDAR Micro-Terrain Science Verification Plate."""
    fig = plt.figure(figsize=(16.0, 10.0), dpi=200)
    fig.patch.set_facecolor("#F8FAFC")

    # Crisp banner title
    fig.text(
        0.020, 0.974,
        "FORT IRWIN BARE-EARTH LiDAR MICRO-TERRAIN & PERSISTENT SCAR SCIENCE AUDIT (4m / 2m / 0.49m FUSION)",
        fontsize=13.0, fontweight="bold", color="#0F172A", ha="left", va="top",
    )
    fig.text(
        0.020, 0.949,
        "Sappington VRM Boulder Roughness · >1.2m Incised Wadi Cuts · Post-Backfill Earthwork Scars · NAIP + Sub-Meter Braided Mountain Route Proof",
        fontsize=8.6, color="#334155", ha="left", va="top",
    )

    # 4 balanced panels with clean gutters (zero overlaps, extra breathing room between B1 & B2)
    ax_a = fig.add_axes([0.032, 0.505, 0.450, 0.415])  # TL: Full 38x36km 7-Class Trafficability + Braided Passes
    ax_b1 = fig.add_axes([0.514, 0.505, 0.228, 0.415]) # TR-Left: 0.49m Razish Ortho + 2m Scars/Wadis/Braids
    ax_b2 = fig.add_axes([0.788, 0.505, 0.194, 0.415]) # TR-Right: 0.50m MSR Titanium North Pass Proof
    ax_c = fig.add_axes([0.032, 0.045, 0.450, 0.410])  # BL: 2m Whale Gap Micro-Relief, VRM & Cut-Bank Zoom
    ax_d = fig.add_axes([0.514, 0.045, 0.468, 0.410])  # BR: Quantitative S2 & Mobility Audit Card
    ax_d.set_axis_off()

    # =========================================================================
    # PANEL A (TL): Full 38x36 km 7-Class Surface Trafficability + Braided Routes + Scars
    # =========================================================================
    cmap7 = ListedColormap([s["color"] for s in SURFACE_CLASS_SPECS])
    norm7 = BoundaryNorm(np.arange(-0.5, 7.5, 1.0), cmap7.N)

    # Subtle 200m hillshade underlay from fused elevation
    ls = LightSource(azdeg=315, altdeg=38)
    hs_200 = ls.hillshade(grids["elev_200m"], vert_exag=2.0, dx=GRID_M, dy=GRID_M)
    ax_a.imshow(hs_200, cmap="gray", extent=[XMIN, XMAX, YMIN, YMAX], origin="upper", alpha=0.55, zorder=1)
    ax_a.imshow(
        grids["surface_class"], cmap=cmap7, norm=norm7,
        extent=[XMIN, XMAX, YMIN, YMAX], origin="upper", alpha=0.78, interpolation="nearest", zorder=2,
    )

    # Highlight detected Braided Mountain Pass Corridors (slope 7.5-22 deg & braided_route_frac >= 0.08)
    braid_mtn = (grids["braided_route_frac"] >= 0.08) & (grids["slope_p90"] >= 7.5) & (grids["slope_p90"] <= 22.0)
    braid_rgba = np.zeros((NY, NX, 4), dtype=np.float32)
    braid_rgba[braid_mtn] = [0.98, 0.80, 0.08, 0.88]  # crisp bright gold
    ax_a.imshow(braid_rgba, extent=[XMIN, XMAX, YMIN, YMAX], origin="upper", interpolation="nearest", zorder=3)

    # Draw native 2m LiDAR coverage boxes (Central Corridor 2m & Whale Gap 2m)
    ax_a.add_patch(mpatches.Rectangle((530000, 3900000), 15000, 15000, fill=False, ec="#0F172A", lw=1.1, ls="--", zorder=4))
    ax_a.add_patch(mpatches.Rectangle((545000, 3895500), 7000, 5000, fill=False, ec="#0F172A", lw=1.1, ls="--", zorder=4))

    # Plot top filtered persistent earthwork scar clusters
    scars = anomalies_payload["earthwork_anomalies"]
    sx = [s["x"] for s in scars]
    sy = [s["y"] for s in scars]
    ax_a.scatter(sx, sy, s=18, marker="^", c="#DC2626", edgecolors="#FFFFFF", linewidths=0.5, zorder=5)

    # Clean key terrain labels (non-overlapping curated subset)
    kt_pick = {
        "K1": ("K1 Razish", (0, 850)),
        "K4": ("K4 Whale", (400, -1350)),
        "K6": ("K6 Granite", (0, 950)),
        "K11": ("Siberia / Miami", (1200, -400)),
        "K14": ("K14 Tiefort", (-1100, -1100)),
        "K15": ("Bicycle Lake", (-600, 900)),
    }
    for kt in db_vecs["kts"]:
        if kt["kt_id"] in kt_pick:
            lbl_k, (dx_l, dy_l) = kt_pick[kt["kt_id"]]
            ax_a.plot(kt["x"], kt["y"], marker="o", ms=3.5, color="#0F172A", mec="#FFFFFF", mew=0.6, zorder=6)
            ax_a.text(
                kt["x"] + dx_l, kt["y"] + dy_l, lbl_k,
                fontsize=6.5, fontweight="bold", color="#0F172A", ha="center", va="center",
                path_effects=[pe.withStroke(linewidth=2.0, foreground="#FFFFFF")], zorder=7,
            )

    ax_a.set_xlim(XMIN, XMAX)
    ax_a.set_ylim(YMIN, YMAX)
    ax_a.set_aspect("equal", adjustable="box")
    ax_a.set_xticks(np.arange(525000, 560001, 5000))
    ax_a.set_yticks(np.arange(3890000, 3926001, 5000))
    ax_a.set_xticklabels([f"{int(x/1000)}" for x in np.arange(525000, 560001, 5000)], fontsize=6.8)
    ax_a.set_yticklabels([f"{int(y/1000)}" for y in np.arange(3890000, 3926001, 5000)], fontsize=6.8)
    ax_a.set_title("A. Full 38×36 km 7-Class LiDAR+NAIP Trafficability & Braided Passes", fontsize=8.8, fontweight="bold", color="#0F172A", pad=4)

    leg_a = [
        mpatches.Patch(fc=s["color"], ec="#334155", lw=0.4, label=s["short"]) for s in SURFACE_CLASS_SPECS
    ] + [
        mpatches.Patch(fc="#FACC15", ec="#92400E", lw=0.5, label="Braided Pass"),
        Line2D([0], [0], marker="^", color="none", mfc="#DC2626", mec="#FFFFFF", ms=5.5, label="Scar Cluster"),
    ]
    ax_a.legend(handles=leg_a, loc="lower left", ncol=3, fontsize=5.7, frameon=True, facecolor="#FFFFFF", framealpha=0.92, handlelength=1.0, columnspacing=0.6, borderpad=0.3)

    # =========================================================================
    # PANEL B1 (TR-Left): 0.49m Razish Sub-Meter RGB Ortho + 2m LiDAR Overlay Proof
    # =========================================================================
    rz_ext = razish_overlay["extent"]
    ax_b1.imshow(razish_overlay["rgb"], extent=rz_ext, origin="upper", zorder=1)
    # Overlay >1.2m incised wadi cuts (cyan) and braided vehicle tracks (gold)
    ax_b1.imshow(razish_overlay["wadi_rgba"], extent=rz_ext, origin="upper", zorder=2)
    ax_b1.imshow(razish_overlay["braid_rgba"], extent=rz_ext, origin="upper", zorder=3)
    # Overlay 2m earthwork scar detections inside Razish ortho window
    rz_scars = [
        s for s in scars
        if rz_ext[0] <= s["x"] <= rz_ext[1] and rz_ext[2] <= s["y"] <= rz_ext[3]
    ]
    if rz_scars:
        ax_b1.scatter(
            [s["x"] for s in rz_scars], [s["y"] for s in rz_scars],
            s=36, marker="^", c="#EF4444", edgecolors="#FFFFFF", linewidths=0.7, zorder=4,
        )
    ax_b1.set_xlim(rz_ext[0], rz_ext[1])
    ax_b1.set_ylim(rz_ext[2], rz_ext[3])
    ax_b1.set_aspect("equal", adjustable="box")
    ax_b1.set_xticks([543000, 544000, 545000])
    ax_b1.set_xticklabels(["543", "544", "545"], fontsize=6.4)
    ax_b1.set_yticks([3909500, 3910500, 3911500])
    ax_b1.set_yticklabels(["3909.5", "3910.5", "3911.5"], fontsize=6.4)
    ax_b1.set_title("B1. 0.49m Razish Ortho + 2m Scars / Wadis", fontsize=8.3, fontweight="bold", color="#0F172A", pad=4)
    leg_b = [
        mpatches.Patch(fc=(0.05, 0.72, 0.95, 0.75), ec="none", label=">1.2m Wadi"),
        mpatches.Patch(fc=(0.98, 0.80, 0.08, 0.75), ec="none", label="Braided Track"),
        Line2D([0], [0], marker="^", color="none", mfc="#EF4444", mec="#FFFFFF", ms=5.5, label="2m Scar"),
    ]
    ax_b1.legend(handles=leg_b, loc="lower left", ncol=1, fontsize=5.8, frameon=True, facecolor="#FFFFFF", framealpha=0.90, borderpad=0.3)

    # =========================================================================
    # PANEL B2 (TR-Right): 0.50m MSR Titanium North Pass Ortho + Braided Pass Proof
    # =========================================================================
    ti_ext = razish_overlay["titanium_extent"]
    ax_b2.imshow(razish_overlay["titanium_rgb"], extent=ti_ext, origin="upper", zorder=1)
    ax_b2.imshow(razish_overlay["titanium_braid_rgba"], extent=ti_ext, origin="upper", zorder=2)
    ax_b2.imshow(razish_overlay["titanium_wadi_rgba"], extent=ti_ext, origin="upper", zorder=3)
    ax_b2.set_xlim(ti_ext[0], ti_ext[1])
    ax_b2.set_ylim(ti_ext[2], ti_ext[3])
    ax_b2.set_aspect("equal", adjustable="box")
    ax_b2.set_xticks([543000, 544000, 545000])
    ax_b2.set_xticklabels(["543", "544", "545"], fontsize=6.4)
    ax_b2.set_yticks([3911500, 3912500, 3913500])
    ax_b2.set_yticklabels(["3911.5", "3912.5", "3913.5"], fontsize=6.4)
    ax_b2.set_title("B2. 0.50m North Pass Braided Proof", fontsize=8.3, fontweight="bold", color="#0F172A", pad=4)

    # =========================================================================
    # PANEL C (BL): 2m Whale Gap Micro-Relief, VRM Boulder Roughness & Cut-Bank Zoom
    # =========================================================================
    wg_ext = whale_overlay["extent"]
    ax_c.imshow(whale_overlay["hillshade"], cmap="gray", extent=wg_ext, origin="upper", alpha=0.88, zorder=1)
    ax_c.imshow(whale_overlay["vrm_rgba"], extent=wg_ext, origin="upper", zorder=2)
    ax_c.imshow(whale_overlay["wadi_rgba"], extent=wg_ext, origin="upper", zorder=3)
    wg_scars = [
        s for s in scars
        if wg_ext[0] <= s["x"] <= wg_ext[1] and wg_ext[2] <= s["y"] <= wg_ext[3]
    ]
    if wg_scars:
        ax_c.scatter(
            [s["x"] for s in wg_scars], [s["y"] for s in wg_scars],
            s=34, marker="^", c="#EF4444", edgecolors="#FFFFFF", linewidths=0.7, zorder=4,
        )
    ax_c.plot(547139.0, 3898792.0, marker="*", ms=8.0, color="#FACC15", mec="#0F172A", mew=0.8, zorder=5)
    ax_c.text(
        547139.0, 3899120.0, "K4 Whale Gap",
        fontsize=7.2, fontweight="bold", color="#0F172A", ha="center",
        path_effects=[pe.withStroke(linewidth=2.2, foreground="#FFFFFF")], zorder=6,
    )
    ax_c.set_xlim(wg_ext[0], wg_ext[1])
    ax_c.set_ylim(wg_ext[2], wg_ext[3])
    ax_c.set_aspect("equal", adjustable="box")
    ax_c.set_xticks(np.arange(545000, 552001, 1000))
    ax_c.set_xticklabels([f"{int(x/1000)}" for x in np.arange(545000, 552001, 1000)], fontsize=6.8)
    ax_c.set_yticks(np.arange(3896000, 3900501, 1000))
    ax_c.set_yticklabels([f"{int(y/1000)}" for y in np.arange(3896000, 3900501, 1000)], fontsize=6.8)
    ax_c.set_title("C. 2m Whale Gap Micro-Relief, Sappington VRM Boulders & >1.2m Cut-Banks", fontsize=8.8, fontweight="bold", color="#0F172A", pad=4)
    leg_c = [
        mpatches.Patch(fc=(0.58, 0.20, 0.92, 0.78), ec="none", label="High-VRM Boulder/Talus"),
        mpatches.Patch(fc=(0.05, 0.65, 0.92, 0.85), ec="none", label=">1.2m Incised Wadi Cut"),
        Line2D([0], [0], marker="^", color="none", mfc="#EF4444", mec="#FFFFFF", ms=5.5, label=f"2m Earthwork Scars ({len(wg_scars)})"),
    ]
    ax_c.legend(handles=leg_c, loc="lower left", ncol=3, fontsize=6.0, frameon=True, facecolor="#FFFFFF", framealpha=0.92, borderpad=0.3)

    # =========================================================================
    # PANEL D (BR): Quantitative S2 & Mobility Audit Card (0 Friendly BNs, 0 Raw IDs)
    # =========================================================================
    ax_d.add_patch(
        mpatches.FancyBboxPatch(
            (0.0, 0.0), 1.0, 1.0, boxstyle="round,pad=0.015",
            fc="#FFFFFF", ec="#CBD5E1", lw=1.2, transform=ax_d.transAxes,
        )
    )
    y = 0.962
    ax_d.text(0.025, y, "D. QUANTITATIVE LiDAR MICRO-TERRAIN & S2 MOBILITY AUDIT", fontsize=8.8, fontweight="bold", color="#0F172A", transform=ax_d.transAxes, va="top")
    y -= 0.052

    # 1. Surface Class Breakdown Table (Full Box vs Central 2m vs Whale 2m)
    fb = anomalies_payload["surface_class_breakdown"]["full_box_4m_fused"]["classes"]
    cc2 = anomalies_payload["surface_class_breakdown"]["central_corridor_2m"]["classes"]
    wg2 = anomalies_payload["surface_class_breakdown"]["whale_gap_2m"]["classes"]

    ax_d.text(0.025, y, "SURFACE CLASS (200m FUSED)", fontsize=7.0, fontweight="bold", color="#1E293B", transform=ax_d.transAxes, va="top")
    ax_d.text(0.450, y, "Full 38x36km", fontsize=7.0, fontweight="bold", color="#1E293B", ha="right", transform=ax_d.transAxes, va="top")
    ax_d.text(0.605, y, "Central 2m", fontsize=7.0, fontweight="bold", color="#1E293B", ha="right", transform=ax_d.transAxes, va="top")
    ax_d.text(0.750, y, "Whale 2m", fontsize=7.0, fontweight="bold", color="#1E293B", ha="right", transform=ax_d.transAxes, va="top")
    ax_d.text(0.975, y, "APC / Tk Frict", fontsize=7.0, fontweight="bold", color="#1E293B", ha="right", transform=ax_d.transAxes, va="top")
    y -= 0.036
    ax_d.plot([0.025, 0.975], [y + 0.008, y + 0.008], color="#CBD5E1", lw=0.8, transform=ax_d.transAxes)

    for i in range(7):
        sk = str(i)
        fr = RECOMMENDED_MOBILITY_FRICTION[sk]
        f_txt = "NO-GO" if fr["wheeled_apc_mult"] >= 50 else f"{fr['wheeled_apc_mult']:.2f}x / {fr['tracked_fast_mult']:.2f}x"
        ax_d.add_patch(mpatches.Rectangle((0.025, y - 0.024), 0.018, 0.020, fc=SURFACE_CLASS_SPECS[i]["color"], ec="#475569", lw=0.4, transform=ax_d.transAxes))
        ax_d.text(0.052, y, SURFACE_CLASS_SPECS[i]["name"][:27], fontsize=6.6, color="#0F172A", transform=ax_d.transAxes, va="top")
        ax_d.text(0.450, y, f"{fb[sk]['pct']:5.1f}%", fontsize=6.6, color="#334155", ha="right", transform=ax_d.transAxes, va="top")
        ax_d.text(0.605, y, f"{cc2[sk]['pct']:5.1f}%", fontsize=6.6, color="#334155", ha="right", transform=ax_d.transAxes, va="top")
        ax_d.text(0.750, y, f"{wg2[sk]['pct']:5.1f}%", fontsize=6.6, color="#334155", ha="right", transform=ax_d.transAxes, va="top")
        ax_d.text(0.975, y, f_txt, fontsize=6.6, fontweight="bold", color="#7C2D12" if i in (3, 4, 5) else "#0F172A", ha="right", transform=ax_d.transAxes, va="top")
        y -= 0.036

    y -= 0.020
    ax_d.plot([0.025, 0.975], [y + 0.012, y + 0.012], color="#CBD5E1", lw=0.8, transform=ax_d.transAxes)

    # 2. VRM & Wadi Cut Summary
    vp = anomalies_payload["vrm_percentiles"]
    ws = anomalies_payload["wadi_cut_stats"]
    ax_d.text(0.025, y, "ROUGHNESS (VRM) & INCISED WADI CUTS (>1.2m):", fontsize=7.0, fontweight="bold", color="#6B21A8", transform=ax_d.transAxes, va="top")
    y -= 0.034
    ax_d.text(
        0.025, y,
        f"• VRM p90 / p95: Full {vp['full_box']['p90']:.4f}/{vp['full_box']['p95']:.4f} | Central 2m {vp['central_2m']['p90']:.4f}/{vp['central_2m']['p95']:.4f} | Whale 2m {vp['whale_2m']['p90']:.4f}/{vp['whale_2m']['p95']:.4f}",
        fontsize=6.4, color="#1E293B", transform=ax_d.transAxes, va="top",
    )
    y -= 0.033
    ax_d.text(
        0.025, y,
        f"• Incised >1.2m cut-banks in {ws['cells_with_wadi_cuts_pct']:.1f}% of cells (p95 bank drop {ws['wadi_drop_p95_m']:.1f}m) — 2.4x APC friction / 0.65x recon cover.",
        fontsize=6.4, color="#1E293B", transform=ax_d.transAxes, va="top",
    )
    y -= 0.044

    # 3. Braided Mountain Pass Trail Validation
    bv = anomalies_payload["braided_route_validation"]
    rz_v = bv["submeter_ortho_checks"]["razish_049m"]
    ti_v = bv["submeter_ortho_checks"]["msr_titanium_north_pass_050m"]
    ax_d.text(0.025, y, "BRAIDED MOUNTAIN ROUTE & TRACK SCAR VALIDATION (LiDAR + NAIP + 0.5m):", fontsize=7.0, fontweight="bold", color="#B45309", transform=ax_d.transAxes, va="top")
    y -= 0.034
    ax_d.text(
        0.025, y,
        f"• Pure remote-sensed scar overlap: {bv['db_msr_overlap_pct']:.1f}% of graded MSR cells | {bv['db_mobility_corridor_overlap_pct']:.1f}% of corridor cells ({bv['mountain_pass_braided_cells']} mountain pass cells).",
        fontsize=6.4, color="#1E293B", transform=ax_d.transAxes, va="top",
    )
    y -= 0.033
    ax_d.text(
        0.025, y,
        f"• Sub-meter optical proof: Razish 0.49m +{rz_v['brightness_delta_lum']:.1f} lum (+{rz_v['pct_brighter_than_background']:.1f}%) | North Pass 0.50m +{ti_v['brightness_delta_lum']:.1f} lum (+{ti_v['pct_brighter_than_background']:.1f}%).",
        fontsize=6.4, color="#1E293B", transform=ax_d.transAxes, va="top",
    )
    y -= 0.044

    # 4. Honest NTC Post-Backfill Earthwork Scar Science Note
    t_cnts = anomalies_payload["earthwork_summary"]["by_type"]
    ax_d.text(0.025, y, f"PERSISTENT POST-BACKFILL EARTHWORK SCARS ({len(scars)} FILTERED CLUSTERS, 24–8000 m²):", fontsize=7.0, fontweight="bold", color="#B91C1C", transform=ax_d.transAxes, va="top")
    y -= 0.034
    ax_d.text(
        0.025, y,
        f"• Breakdown: {t_cnts.get('Persistent Berm / Scrape Scar', 0)} Berm/Scrape | {t_cnts.get('Linear Ditch / Cut Scar', 0)} Linear Ditch/Cut | {t_cnts.get('Improved Pad / Range Berm', 0)} Improved Pad/Berm.",
        fontsize=6.4, color="#1E293B", transform=ax_d.transAxes, va="top",
    )
    y -= 0.033
    ax_d.text(
        0.025, y,
        "• Scientific Honesty: NTC engineers backfill most dug-in fighting positions & AT ditches between rotations.",
        fontsize=6.3, fontweight="bold", color="#7F1D1D", transform=ax_d.transAxes, va="top",
    )
    y -= 0.031
    ax_d.text(
        0.025, y,
        "  Bare-earth LiDAR detects 0.3–2.4m persistent post-backfill scar residuals, reused hull-down lips, and range berms",
        fontsize=6.3, color="#334155", transform=ax_d.transAxes, va="top",
    )
    y -= 0.031
    ax_d.text(
        0.025, y,
        "  (NOT guaranteed open trenches) — high-value templates for where enemy units repeatedly dig & emplace obstacles.",
        fontsize=6.3, color="#334155", transform=ax_d.transAxes, va="top",
    )
    y -= 0.048
    ax_d.add_patch(
        mpatches.FancyBboxPatch(
            (0.025, 0.025), 0.950, 0.068, boxstyle="round,pad=0.008",
            fc="#F1F5F9", ec="#94A3B8", lw=0.7, transform=ax_d.transAxes,
        )
    )
    meta = anomalies_payload["meta"]
    ax_d.text(
        0.040, 0.072,
        f"RASTER FUSION INTEGRITY: 180×190 (200m) | 100% Finite (0 NaN/Inf) | Raven 4m {meta['raven_4m_valid_pct']:.1f}% + 2m Overrides ({meta['central_2m_override_cells'] + meta['whale_2m_override_cells']} cells)",
        fontsize=6.1, fontweight="bold", color="#0F172A", transform=ax_d.transAxes, va="top",
    )
    ax_d.text(
        0.040, 0.045,
        "Feeds Root System v2: VRM boulder penalties (CALL_14), >1.2m wadi cover/barriers, Day/Night playa risk (CALL_08), & 14 chokepoint scars.",
        fontsize=6.0, color="#334155", transform=ax_d.transAxes, va="top",
    )

    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=200)
    plt.close(fig)


def main() -> None:
    t_start = time.perf_counter()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    db_sha_before = _sha256(DB_PATH)

    print("[1/6] Loading DB vectors (read-only) & building true graded MSR / playa masks...")
    db_vecs = _load_db_vectors_readonly()
    msrs_true_mask = _rasterize_polylines_to_200m([m["pts"] for m in db_vecs["msrs"]], buffer_m=130.0)
    mc_all_mask = _rasterize_polylines_to_200m([m["pts"] for m in db_vecs["mcs"]], buffer_m=160.0)
    mc_mtn_mask = _rasterize_polylines_to_200m(
        [m["pts"] for m in db_vecs["mcs"] if m["slope_p90_deg"] >= 10.0], buffer_m=160.0
    )

    # Pull baseline playa mask from FortIrwinTerrainAdapter (CAMPAIGN_CORE 100m -> 200m exact 2x2 block)
    ta_100 = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)
    playa_100 = ta_100.playa_mask().astype(np.float32)
    playa_base_200m = playa_100.reshape(NY, 2, NX, 2).mean(axis=(1, 3)) > 0.25

    # Allocate exact 180x190 (North-up) 200m output grids
    grids: dict[str, np.ndarray] = {
        "vrm_p90": np.zeros((NY, NX), dtype=np.float32),
        "vrm_mean": np.zeros((NY, NX), dtype=np.float32),
        "slope_p90": np.zeros((NY, NX), dtype=np.float32),
        "slope_mean": np.zeros((NY, NX), dtype=np.float32),
        "tpi20_mean": np.zeros((NY, NX), dtype=np.float32),
        "wadi_cut_frac": np.zeros((NY, NX), dtype=np.float32),
        "wadi_max_drop_m": np.zeros((NY, NX), dtype=np.float32),
        "earthwork_density": np.zeros((NY, NX), dtype=np.float32),
        "braided_route_frac": np.zeros((NY, NX), dtype=np.float32),
        "naip_lum_mean": np.zeros((NY, NX), dtype=np.float32),
        "elev_200m": np.zeros((NY, NX), dtype=np.float32),
        "lidar_source_tier": np.zeros((NY, NX), dtype=np.uint8),
    }

    all_scar_candidates: list[dict[str, Any]] = []
    stats_full = {"vrm_samples": [], "wadi_px": 0, "total_px": 0}
    stats_c2 = {"vrm_samples": [], "wadi_px": 0, "total_px": 0}
    stats_w2 = {"vrm_samples": [], "wadi_px": 0, "total_px": 0}

    # =========================================================================
    # [2/6] Process full 38x36 km base at 4.0 m in 9 clean horizontal 4km strips (1000x9500 each)
    #       Seamless bilinear 10m fill across N 3925-3926 km strip & SE Raven swath NODATA edge
    # =========================================================================
    print("[2/6] Processing full 38x36 km 4.0m LiDAR (Raven 4m + seamless 10m top/SE fill) + NAIP...")
    raven_valid_px = 0
    total_4m_px = 0
    strip_m = 4000.0  # 20 rows of 200m = 1000 rows of 4m per strip (9 strips total = 36 km)
    pad_m = 160.0     # 40-px overlap margin so filters have zero seam artifacts between strips

    with rasterio.open(RAVEN_4M_PATH) as src_r4, rasterio.open(MASTER_10M_PATH) as src_m10:
        for si in range(9):
            sy_top = YMAX - si * strip_m
            sy_bot = sy_top - strip_m
            py_top = min(3934000.0, sy_top + pad_m)
            py_bot = max(3886000.0, sy_bot - pad_m)
            out_h = int(round((py_top - py_bot) / 4.0))
            out_w = int(round((XMAX - XMIN) / 4.0))

            # Bilinear 10m Master DEM baseline across exact padded 4m strip (100% finite everywhere)
            win_10 = from_bounds(XMIN, py_bot, XMAX, py_top, src_m10.transform)
            dem_fill = src_m10.read(
                1, window=win_10, out_shape=(out_h, out_w), resampling=Resampling.bilinear,
            ).astype(np.float32)

            # Overlay valid Raven 4m pixels where py_bot < 3925000
            dem_4 = dem_fill.copy()
            r4_top = min(py_top, 3925000.0)
            r4_bot = max(py_bot, 3880000.0)
            valid_strip_4 = np.zeros((out_h, out_w), dtype=bool)
            if r4_top > r4_bot:
                win_4 = from_bounds(XMIN, r4_bot, XMAX, r4_top, src_r4.transform)
                arr_4 = src_r4.read(1, window=win_4).astype(np.float32)
                off_r = int(round((py_top - r4_top) / 4.0))
                ah = min(arr_4.shape[0], out_h - off_r)
                aw = min(arr_4.shape[1], out_w)
                sub_4 = arr_4[:ah, :aw]
                v4 = np.isfinite(sub_4) & (sub_4 > 200.0)
                dem_4[off_r : off_r + ah, :aw] = np.where(v4, sub_4, dem_4[off_r : off_r + ah, :aw])
                valid_strip_4[off_r : off_r + ah, :aw] = v4

            # Detect constant 944.35 m outside-swath fill in SE corner of Master 10m and smoothly extrapolate
            # from nearest valid Raven 4m elevation to eliminate the artificial 340m swath-edge step cliff
            se_const_fill = (~valid_strip_4) & (np.abs(dem_fill - 944.35) < 0.25)
            if np.any(se_const_fill) and np.any(~se_const_fill):
                _, nearest_idx = distance_transform_edt(se_const_fill, return_indices=True)
                extrap = dem_4[nearest_idx[0], nearest_idx[1]]
                dem_4 = np.where(se_const_fill, extrap, dem_4)

            # Trim indices back to exact non-overlapping strip [sy_bot, sy_top]
            tr0 = int(round((py_top - sy_top) / 4.0))
            tr1 = tr0 + int(round(strip_m / 4.0))
            raven_valid_px += int(valid_strip_4[tr0:tr1, :].sum())
            total_4m_px += int(valid_strip_4[tr0:tr1, :].size)

            vrm_p, slp_p = _compute_vrm_and_slope(dem_4, 4.0)
            tpi20_p = (dem_4 - uniform_filter(dem_4, size=11, mode="nearest")).astype(np.float32)
            drop_p = (maximum_filter(dem_4, size=5, mode="nearest") - dem_4).astype(np.float32)
            # Restrict incised wadi cuts strictly to real terrain (not extrapolated swath margin or sheer >35d cliffs)
            real_terr_p = ~binary_dilation(se_const_fill, iterations=4)
            wadi_p = real_terr_p & (tpi20_p < -0.6) & (drop_p > 1.2) & (drop_p <= 25.0)
            drop_p = np.where(wadi_p, drop_p, np.float32(0.0))

            lum_p, z_lum_p = _load_naip_luminance_at_shape((XMIN, py_bot, XMAX, py_top), out_h, out_w)

            # Trim to exact strip
            dem_s = dem_4[tr0:tr1, :]
            vrm_s = np.where(real_terr_p[tr0:tr1, :], vrm_p[tr0:tr1, :], np.float32(0.0001))
            slp_s = np.where(real_terr_p[tr0:tr1, :], slp_p[tr0:tr1, :], np.float32(1.5))
            tpi_s = np.where(real_terr_p[tr0:tr1, :], tpi20_p[tr0:tr1, :], np.float32(0.0))
            drop_s = drop_p[tr0:tr1, :]
            wadi_s = wadi_p[tr0:tr1, :]
            lum_s = lum_p[tr0:tr1, :]
            z_lum_s = z_lum_p[tr0:tr1, :]

            # Expand 200m playa mask onto 4m strip pixels
            gr0 = int(round((YMAX - sy_top) / GRID_M))
            gr1 = gr0 + int(round(strip_m / GRID_M))
            playa_s = np.repeat(np.repeat(playa_base_200m[gr0:gr1, :], 50, axis=0), 50, axis=1)
            # Also capture flat alkali bright playas from NAIP+LiDAR directly
            playa_s = playa_s | ((slp_s <= 1.2) & (vrm_s <= 0.00015) & (lum_s >= 179.0))

            braid_s = _compute_braided_mask(vrm_s, slp_s, tpi_s, lum_s, z_lum_s, playa_s, 4.0) & real_terr_p[tr0:tr1, :]
            scar_s, cands_4 = _extract_earthwork_scars_from_tile(
                dem_s, slp_s, wadi_s, z_lum_s, 4.0, XMIN, sy_top, msrs_true_mask, min_berm_m=0.38,
            )
            scar_s = scar_s & real_terr_p[tr0:tr1, :]
            # Keep 4m scars outside the 2m override footprints (2m tiles provide superior native scars inside)
            for c in cands_4:
                in_c2 = 530000.0 <= c["x"] <= 545000.0 and 3900000.0 <= c["y"] <= 3915000.0
                in_w2 = 545000.0 <= c["x"] <= 552000.0 and 3895500.0 <= c["y"] <= 3900500.0
                if not (in_c2 or in_w2):
                    all_scar_candidates.append(c)

            grids["elev_200m"][gr0:gr1, :] = dem_s.reshape(gr1 - gr0, 50, NX, 50).mean(axis=(1, 3)).astype(np.float32)
            _aggregate_tile_to_200m(
                vrm_s, slp_s, tpi_s, wadi_s, drop_s, scar_s, braid_s, lum_s,
                4.0, XMIN, sy_top, grids, source_tier_val=1, stats_accum=stats_full,
            )
            # Mark cells where >50% came from 10m fill as tier 0
            v4_cell = valid_strip_4[tr0:tr1, :].reshape(gr1 - gr0, 50, NX, 50).mean(axis=(1, 3))
            grids["lidar_source_tier"][gr0:gr1, :] = np.where(v4_cell >= 0.5, np.uint8(1), np.uint8(0))

    # =========================================================================
    # [3/6] Override Native 2.0 m Central Corridor (NTC_Central_Corridor_2m.tif, 7500x7500)
    # =========================================================================
    print("[3/6] Overriding native 2.0m LiDAR: NTC_Central_Corridor_2m.tif (530..545E, 3900..3915N)...")
    c2_cells = 0
    razish_overlay: dict[str, Any] = {}
    with rasterio.open(CENTRAL_2M_PATH) as src_c2:
        # Process 15 km height in 3 clean 5 km strips (2500x7500 each) with 80m padding
        for bi in range(3):
            by_top = 3915000.0 - bi * 5000.0
            by_bot = by_top - 5000.0
            py_top = min(3915000.0, by_top + 80.0)
            py_bot = max(3900000.0, by_bot - 80.0)
            win = from_bounds(530000.0, py_bot, 545000.0, py_top, src_c2.transform)
            dem_c = src_c2.read(1, window=win).astype(np.float32)
            oh_c, ow_c = dem_c.shape

            vrm_p, slp_p = _compute_vrm_and_slope(dem_c, 2.0)
            tpi20_p = (dem_c - uniform_filter(dem_c, size=21, mode="nearest")).astype(np.float32)
            drop_p = (maximum_filter(dem_c, size=9, mode="nearest") - dem_c).astype(np.float32)
            wadi_p = (tpi20_p < -0.6) & (drop_p > 1.2) & (drop_p <= 25.0)
            drop_p = np.where(wadi_p, drop_p, np.float32(0.0))
            lum_p, z_lum_p = _load_naip_luminance_at_shape((530000.0, py_bot, 545000.0, py_top), oh_c, ow_c)

            tr0 = int(round((py_top - by_top) / 2.0))
            tr1 = tr0 + 2500
            dem_s = dem_c[tr0:tr1, :]
            vrm_s = vrm_p[tr0:tr1, :]
            slp_s = slp_p[tr0:tr1, :]
            tpi_s = tpi20_p[tr0:tr1, :]
            drop_s = drop_p[tr0:tr1, :]
            wadi_s = wadi_p[tr0:tr1, :]
            lum_s = lum_p[tr0:tr1, :]
            z_lum_s = z_lum_p[tr0:tr1, :]

            gr0 = int(round((YMAX - by_top) / GRID_M))
            gr1 = gr0 + 25
            gc0 = int(round((530000.0 - XMIN) / GRID_M))
            gc1 = gc0 + 75
            playa_s = np.repeat(np.repeat(playa_base_200m[gr0:gr1, gc0:gc1], 100, axis=0), 100, axis=1)
            playa_s = playa_s | ((slp_s <= 1.2) & (vrm_s <= 0.00012) & (lum_s >= 179.0))

            braid_s = _compute_braided_mask(vrm_s, slp_s, tpi_s, lum_s, z_lum_s, playa_s, 2.0)
            scar_s, cands_c2 = _extract_earthwork_scars_from_tile(
                dem_s, slp_s, wadi_s, z_lum_s, 2.0, 530000.0, by_top, msrs_true_mask, min_berm_m=0.32,
            )
            all_scar_candidates.extend(cands_c2)
            c2_cells += _aggregate_tile_to_200m(
                vrm_s, slp_s, tpi_s, wadi_s, drop_s, scar_s, braid_s, lum_s,
                2.0, 530000.0, by_top, grids, source_tier_val=2, stats_accum=stats_c2,
            )

            # Capture exact Razish 0.49m + MSR Titanium 0.50m overlay rasters from top strip (3910-3915) & mid strip (3905-3910)
            if bi == 0:
                # Store North Pass (3911.2-3913.5N, 542.5-545.0E) 2m overlays
                razish_overlay["strip0_wadi"] = wadi_s[:, 6250:7500].copy()
                razish_overlay["strip0_braid"] = braid_s[:, 6250:7500].copy()
            elif bi == 1:
                razish_overlay["strip1_wadi"] = wadi_s[:500, 6200:7500].copy()
                razish_overlay["strip1_braid"] = braid_s[:500, 6200:7500].copy()

    # =========================================================================
    # [4/6] Override Native 2.0 m Whale Gap (Whale_Gap_True_2m_DEM.tif, 2500x3500)
    # =========================================================================
    print("[4/6] Overriding native 2.0m LiDAR: Whale_Gap_True_2m_DEM.tif (545..552E, 3895.5..3900.5N)...")
    with rasterio.open(WHALE_2M_PATH) as src_w2:
        dem_w = src_w2.read(1).astype(np.float32)
        bw = src_w2.bounds
    vrm_w, slp_w = _compute_vrm_and_slope(dem_w, 2.0)
    tpi20_w = (dem_w - uniform_filter(dem_w, size=21, mode="nearest")).astype(np.float32)
    drop_w = (maximum_filter(dem_w, size=9, mode="nearest") - dem_w).astype(np.float32)
    wadi_w = (tpi20_w < -0.6) & (drop_w > 1.2) & (drop_w <= 25.0)
    drop_w = np.where(wadi_w, drop_w, np.float32(0.0))
    lum_w, z_lum_w = _load_naip_luminance_at_shape((bw.left, bw.bottom, bw.right, bw.top), dem_w.shape[0], dem_w.shape[1])
    playa_w = (slp_w <= 1.2) & (vrm_w <= 0.00012) & (lum_w >= 179.0)
    braid_w = _compute_braided_mask(vrm_w, slp_w, tpi20_w, lum_w, z_lum_w, playa_w, 2.0)
    scar_w, cands_w2 = _extract_earthwork_scars_from_tile(
        dem_w, slp_w, wadi_w, z_lum_w, 2.0, bw.left, bw.top, msrs_true_mask, min_berm_m=0.32,
    )
    all_scar_candidates.extend(cands_w2)
    w2_cells = _aggregate_tile_to_200m(
        vrm_w, slp_w, tpi20_w, wadi_w, drop_w, scar_w, braid_w, lum_w,
        2.0, bw.left, bw.top, grids, source_tier_val=2, stats_accum=stats_w2,
    )

    # =========================================================================
    # [5/6] Finalize 7-class surface map, earthwork clusters, braided validation, & save NPZ + JSON
    # =========================================================================
    print("[5/6] Finalizing 7-class grids, top persistent scars, braided validation, & exporting NPZ/JSON...")
    # Refine open-playa mask combining DB/adapter playa + LiDAR ultra-flat bright alkali lakebeds
    playa_exposure_mask = (
        playa_base_200m
        | ((grids["slope_p90"] <= 2.2) & (grids["vrm_p90"] <= 0.00022) & (grids["naip_lum_mean"] >= 176.5))
    )
    surface_class = _classify_surface_7class(grids, playa_exposure_mask, msrs_true_mask)
    grids["surface_class"] = surface_class
    grids["playa_exposure_mask"] = playa_exposure_mask.astype(np.uint8)
    grids["msrs_true_mask"] = msrs_true_mask.astype(np.uint8)

    # Select top 72-88 distinct high-confidence persistent earthwork scar clusters
    top_scars = _select_top_earthwork_clusters(all_scar_candidates, target_min=74, target_max=86, min_sep_m=340.0)

    # Populate earthwork_cluster_count (uint16, 180x190) from ALL filtered scars (24..8000 m^2)
    ew_cluster_count = np.zeros((NY, NX), dtype=np.uint16)
    for c in all_scar_candidates:
        gc = int(np.clip(math.floor((c["x"] - XMIN) / GRID_M), 0, NX - 1))
        gr = int(np.clip(math.floor((YMAX - c["y"]) / GRID_M), 0, NY - 1))
        if ew_cluster_count[gr, gc] < 65000:
            ew_cluster_count[gr, gc] = np.uint16(int(ew_cluster_count[gr, gc]) + 1)
    grids["earthwork_cluster_count"] = ew_cluster_count

    # Strict 100% finiteness guard across every exported grid
    gx = XMIN + 100.0 + np.arange(NX, dtype=np.float64) * GRID_M
    gy = YMAX - 100.0 - np.arange(NY, dtype=np.float64) * GRID_M
    for k in (
        "vrm_p90", "vrm_mean", "wadi_cut_frac", "wadi_max_drop_m",
        "earthwork_density", "braided_route_frac", "slope_p90", "slope_mean",
    ):
        assert grids[k].shape == (NY, NX), f"Bad shape for {k}: {grids[k].shape}"
        assert bool(np.all(np.isfinite(grids[k]))), f"Non-finite values in {k}"

    npz_path = OUT_DIR / "lidar_microterrain_200m_grids.npz"
    np.savez_compressed(
        npz_path,
        vrm_p90=grids["vrm_p90"].astype(np.float32),
        vrm_mean=grids["vrm_mean"].astype(np.float32),
        wadi_cut_frac=grids["wadi_cut_frac"].astype(np.float32),
        wadi_max_drop_m=grids["wadi_max_drop_m"].astype(np.float32),
        surface_class=grids["surface_class"].astype(np.uint8),
        earthwork_density=grids["earthwork_density"].astype(np.float32),
        earthwork_cluster_count=grids["earthwork_cluster_count"].astype(np.uint16),
        playa_exposure_mask=grids["playa_exposure_mask"].astype(np.uint8),
        msrs_true_mask=grids["msrs_true_mask"].astype(np.uint8),
        braided_route_frac=grids["braided_route_frac"].astype(np.float32),
        slope_p90=grids["slope_p90"].astype(np.float32),
        slope_mean=grids["slope_mean"].astype(np.float32),
        lidar_source_tier=grids["lidar_source_tier"].astype(np.uint8),
        gx=gx,
        gy=gy,
        bounds=np.array([XMIN, YMIN, XMAX, YMAX], dtype=np.float64),
        cell_size_m=np.float64(GRID_M),
    )

    # Compute zone masks on 200m grid
    xx, yy = np.meshgrid(gx, gy)
    c2_mask_200 = (xx >= 530000.0) & (xx <= 545000.0) & (yy >= 3900000.0) & (yy <= 3915000.0)
    w2_mask_200 = (xx >= 545000.0) & (xx <= 552000.0) & (yy >= 3895500.0) & (yy <= 3900500.0)

    def _vrm_pct_dict(samples_list: list[np.ndarray]) -> dict[str, float]:
        arr = np.concatenate(samples_list)
        ps = np.percentile(arr, [50, 75, 90, 95, 99])
        return {k: round(float(v), 5) for k, v in zip(("p50", "p75", "p90", "p95", "p99"), ps)}

    # Build exact 2m LiDAR overlays aligned to 0.49m Razish & 0.50m MSR Titanium North Pass for BOTH validation & Panel B
    with rasterio.open(RAZISH_ORTHO_PATH) as src_rz:
        brz = src_rz.bounds
        rz_rgb = np.transpose(
            src_rz.read(out_shape=(3, 1024, 1178), resampling=Resampling.bilinear), (1, 2, 0),
        )
    with rasterio.open(CENTRAL_2M_PATH) as src_c2:
        ov_right = min(brz.right, 545000.0)
        win_rz = from_bounds(brz.left, brz.bottom, ov_right, brz.top, src_c2.transform)
        dem_rz = src_c2.read(1, window=win_rz).astype(np.float32)
    vrm_rz, slp_rz = _compute_vrm_and_slope(dem_rz, 2.0)
    tpi_rz = dem_rz - uniform_filter(dem_rz, size=21, mode="nearest")
    drp_rz = maximum_filter(dem_rz, size=9, mode="nearest") - dem_rz
    wad_rz = (tpi_rz < -0.6) & (drp_rz > 1.2) & (drp_rz <= 25.0)
    lum_rz, z_rz = _load_naip_luminance_at_shape((brz.left, brz.bottom, ov_right, brz.top), dem_rz.shape[0], dem_rz.shape[1])
    brd_rz = _compute_braided_mask(vrm_rz, slp_rz, tpi_rz, lum_rz, z_rz, np.zeros_like(wad_rz), 2.0)

    with rasterio.open(TITANIUM_ORTHO_PATH) as src_ti:
        bti = src_ti.bounds
        ti_rgb = np.transpose(
            src_ti.read(out_shape=(3, 920, 1200), resampling=Resampling.bilinear), (1, 2, 0),
        )
    with rasterio.open(CENTRAL_2M_PATH) as src_c2:
        ti_r = min(bti.right, 545000.0)
        win_ti = from_bounds(bti.left, bti.bottom, ti_r, bti.top, src_c2.transform)
        dem_ti = src_c2.read(1, window=win_ti).astype(np.float32)
    vrm_ti, slp_ti = _compute_vrm_and_slope(dem_ti, 2.0)
    tpi_ti = dem_ti - uniform_filter(dem_ti, size=21, mode="nearest")
    drp_ti = maximum_filter(dem_ti, size=9, mode="nearest") - dem_ti
    wad_ti = (tpi_ti < -0.6) & (drp_ti > 1.2) & (drp_ti <= 25.0)
    lum_ti, z_ti = _load_naip_luminance_at_shape((bti.left, bti.bottom, ti_r, bti.top), dem_ti.shape[0], dem_ti.shape[1])
    brd_ti = _compute_braided_mask(vrm_ti, slp_ti, tpi_ti, lum_ti, z_ti, np.zeros_like(wad_ti), 2.0)

    # Cross-validate braided route detection against DB MSRs, DB mobility corridors, and native 0.49m/0.50m orthos
    braid_200 = grids["braided_route_frac"]
    braid_active = braid_200 >= 0.05
    braid_strong = braid_200 >= 0.08
    braid_tol = binary_dilation(braid_active, iterations=1)
    msr_overlap_pct = round(100.0 * float(braid_tol[msrs_true_mask].mean()), 1) if np.any(msrs_true_mask) else 0.0
    mc_overlap_pct = round(100.0 * float(braid_tol[mc_all_mask].mean()), 1) if np.any(mc_all_mask) else 0.0
    mc_mtn_overlap_pct = round(100.0 * float(braid_tol[mc_mtn_mask].mean()), 1) if np.any(mc_mtn_mask) else 0.0
    mtn_braided_cells = int(((braid_200 >= 0.08) & (grids["slope_p90"] >= 7.5) & (grids["slope_p90"] <= 22.0)).sum())

    rz_ortho_val = _validate_submeter_ortho_braided(RAZISH_ORTHO_PATH, brd_rz, (brz.left, brz.bottom, ov_right, brz.top))
    ti_ortho_val = _validate_submeter_ortho_braided(TITANIUM_ORTHO_PATH, brd_ti, (bti.left, bti.bottom, ti_r, bti.top))

    by_type: dict[str, int] = {}
    by_sector: dict[str, int] = {}
    for s in top_scars:
        by_type[s["likely_type"]] = by_type.get(s["likely_type"], 0) + 1
        by_sector[s["sector"]] = by_sector.get(s["sector"], 0) + 1

    wadi_pos = grids["wadi_max_drop_m"][grids["wadi_cut_frac"] > 0.01]
    anomalies_payload: dict[str, Any] = {
        "meta": {
            "pipeline": "Fort Irwin Bare-Earth LiDAR Micro-Terrain & Persistent Scar Science Pipeline",
            "bounds": [XMIN, YMIN, XMAX, YMAX],
            "grid_shape_ny_nx": [NY, NX],
            "nx": NX,
            "ny": NY,
            "cell_size_m": GRID_M,
            "row_order": "north_up",
            "verified_local_rasters": [
                RAVEN_4M_PATH.name,
                MASTER_10M_PATH.name,
                CENTRAL_2M_PATH.name,
                WHALE_2M_PATH.name,
                NAIP_RGB_PATH.name,
                RAZISH_ORTHO_PATH.name,
                TITANIUM_ORTHO_PATH.name,
            ],
            "raven_4m_valid_pct": round(100.0 * raven_valid_px / max(1, total_4m_px), 2),
            "master_10m_fill_pct": round(100.0 * (1.0 - raven_valid_px / max(1, total_4m_px)), 2),
            "central_2m_override_cells": c2_cells,
            "whale_2m_override_cells": w2_cells,
            "all_grids_finite": True,
            "surface_class_labels": {str(s["id"]): s["name"] for s in SURFACE_CLASS_SPECS},
            "ntc_sanitization_note": (
                "Engineers backfill and blade many dug-in fighting positions and AT ditches between NTC rotations. "
                "Bare-earth 2m/4m LiDAR therefore detects persistent 0.3-2.4m post-backfill micro-relief scars, "
                "reused hull-down pads, cut-banks, and semi-permanent range/road berms rather than guaranteed open trenches."
            ),
        },
        "surface_class_breakdown": {
            "full_box_4m_fused": _surface_breakdown(surface_class),
            "central_corridor_2m": _surface_breakdown(surface_class, c2_mask_200),
            "whale_gap_2m": _surface_breakdown(surface_class, w2_mask_200),
        },
        "vrm_percentiles": {
            "full_box": _vrm_pct_dict(stats_full["vrm_samples"]),
            "central_2m": _vrm_pct_dict(stats_c2["vrm_samples"]),
            "whale_2m": _vrm_pct_dict(stats_w2["vrm_samples"]),
        },
        "wadi_cut_stats": {
            "cells_with_wadi_cuts_pct": round(100.0 * float((grids["wadi_cut_frac"] >= 0.065).mean()), 2),
            "full_box_wadi_px_pct": round(100.0 * stats_full["wadi_px"] / max(1, stats_full["total_px"]), 2),
            "central_2m_wadi_px_pct": round(100.0 * stats_c2["wadi_px"] / max(1, stats_c2["total_px"]), 2),
            "whale_2m_wadi_px_pct": round(100.0 * stats_w2["wadi_px"] / max(1, stats_w2["total_px"]), 2),
            "wadi_drop_mean_m": round(float(wadi_pos.mean()), 2) if len(wadi_pos) else 0.0,
            "wadi_drop_p95_m": round(float(np.percentile(wadi_pos, 95)), 2) if len(wadi_pos) else 0.0,
        },
        "braided_route_validation": {
            "method": "Fuses smooth low-VRM LiDAR pass treads (<=21 deg, non-playa) with high-contrast NAIP mineral-soil brightness anomaly (z>=1.05).",
            "braided_cells_ge08pct": int(braid_strong.sum()),
            "braided_cells_ge08pct_frac": round(100.0 * float(braid_strong.mean()), 2),
            "mountain_pass_braided_cells": mtn_braided_cells,
            "true_msr_cells": int(msrs_true_mask.sum()),
            "true_msr_area_pct": round(100.0 * float(msrs_true_mask.mean()), 2),
            "db_msr_overlap_pct": msr_overlap_pct,
            "db_mobility_corridor_overlap_pct": mc_overlap_pct,
            "db_mountain_corridor_overlap_pct": mc_mtn_overlap_pct,
            "submeter_ortho_checks": {
                "razish_049m": rz_ortho_val,
                "msr_titanium_north_pass_050m": ti_ortho_val,
            },
        },
        "earthwork_summary": {
            "total_filtered_candidates_24_to_8000m2": len(all_scar_candidates),
            "cataloged_top_clusters": len(top_scars),
            "by_type": by_type,
            "by_sector": by_sector,
        },
        "earthwork_anomalies": top_scars,
        "recommended_mobility_friction": RECOMMENDED_MOBILITY_FRICTION,
    }

    json_path = OUT_DIR / "lidar_microterrain_anomalies.json"
    json_path.write_text(json.dumps(anomalies_payload, indent=2), encoding="utf-8")
    print(f"  Saved {npz_path.name} ({npz_path.stat().st_size/1024:.1f} KB) & {json_path.name} ({json_path.stat().st_size/1024:.1f} KB)")

    # =========================================================================
    # [6/6] Build Sub-Meter Ortho & Whale 2m Visualization Overlays and Render 200-DPI Plate
    # =========================================================================
    print("[6/6] Rendering 200-DPI 4-panel verification plate (lidar_microterrain_science_plate.png)...")
    # Pad right edges from 545000..ortho_right cleanly with transparent zeros
    pad_w = max(0, int(round((brz.right - ov_right) / 2.0)))
    wad_rz_rgba = np.zeros((dem_rz.shape[0], dem_rz.shape[1] + pad_w, 4), dtype=np.float32)
    wad_rz_rgba[:, : dem_rz.shape[1]][wad_rz] = [0.05, 0.72, 0.95, 0.65]
    brd_rz_rgba = np.zeros((dem_rz.shape[0], dem_rz.shape[1] + pad_w, 4), dtype=np.float32)
    brd_rz_rgba[:, : dem_rz.shape[1]][brd_rz] = [0.98, 0.80, 0.08, 0.50]

    pad_ti = max(0, int(round((bti.right - ti_r) / 2.0)))
    wad_ti_rgba = np.zeros((dem_ti.shape[0], dem_ti.shape[1] + pad_ti, 4), dtype=np.float32)
    wad_ti_rgba[:, : dem_ti.shape[1]][wad_ti] = [0.05, 0.72, 0.95, 0.62]
    brd_ti_rgba = np.zeros((dem_ti.shape[0], dem_ti.shape[1] + pad_ti, 4), dtype=np.float32)
    brd_ti_rgba[:, : dem_ti.shape[1]][brd_ti] = [0.98, 0.80, 0.08, 0.52]

    razish_plot_bundle = {
        "extent": [brz.left, brz.right, brz.bottom, brz.top],
        "rgb": rz_rgb,
        "wadi_rgba": wad_rz_rgba,
        "braid_rgba": brd_rz_rgba,
        "titanium_extent": [bti.left, bti.right, bti.bottom, bti.top],
        "titanium_rgb": ti_rgb,
        "titanium_wadi_rgba": wad_ti_rgba,
        "titanium_braid_rgba": brd_ti_rgba,
    }

    # Build Whale Gap 2m visualization bundle (decimated 2x to 1250x1750 for ultra-crisp fast save)
    ls_w = LightSource(azdeg=315, altdeg=36)
    hs_w = ls_w.hillshade(dem_w[::2, ::2], vert_exag=2.2, dx=4.0, dy=4.0)
    vrm_w_d = vrm_w[::2, ::2]
    wad_w_d = wadi_w[::2, ::2]
    vrm_w_rgba = np.zeros((*vrm_w_d.shape, 4), dtype=np.float32)
    vrm_hi = vrm_w_d >= 0.0022
    vrm_w_rgba[vrm_hi, 0] = 0.58
    vrm_w_rgba[vrm_hi, 1] = 0.20
    vrm_w_rgba[vrm_hi, 2] = 0.92
    vrm_w_rgba[vrm_hi, 3] = np.clip((vrm_w_d[vrm_hi] - 0.0020) / 0.0080, 0.30, 0.82)
    wad_w_rgba = np.zeros((*wad_w_d.shape, 4), dtype=np.float32)
    wad_w_rgba[wad_w_d] = [0.05, 0.68, 0.95, 0.82]

    whale_plot_bundle = {
        "extent": [bw.left, bw.right, bw.bottom, bw.top],
        "hillshade": hs_w,
        "vrm_rgba": vrm_w_rgba,
        "wadi_rgba": wad_w_rgba,
    }

    plate_path = OUT_DIR / "lidar_microterrain_science_plate.png"
    _render_science_plate(grids, anomalies_payload, db_vecs, razish_plot_bundle, whale_plot_bundle, plate_path)

    db_sha_after = _sha256(DB_PATH)
    assert db_sha_before == db_sha_after, "Foundation SQLite DB SHA-256 changed!"
    elapsed = time.perf_counter() - t_start
    print(f"DONE in {elapsed:.1f}s | Plate: {plate_path} ({plate_path.stat().st_size/1024:.1f} KB) | DB SHA OK")


if __name__ == "__main__":
    main()
