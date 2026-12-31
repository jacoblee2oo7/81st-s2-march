"""Protractor-exact 1:50,000 (18x12 km) and 1:100,000 (36x24 km) Fort Irwin baseplate renderer."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as patches
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageEnhance
import rasterio

GIS_DATA_DIR = Path(__import__("os").environ.get("FORT_IRWIN_GIS_DIR", "data/fort_irwin_gis"))

RELIEF_TIF = GIS_DATA_DIR / "NTC_Expanded_Master_Dynamic_Relief_50k.tif"
DEM_TIF = GIS_DATA_DIR / "NTC_Expanded_Master_DEM_50k.tif"
CONTOURS_GJ = GIS_DATA_DIR / "NTC_Index_Contours_10m.geojson"
PASSES_GJ = GIS_DATA_DIR / "NTC_Raven_Special_Pass_Corridors.geojson"
KT_GJ = GIS_DATA_DIR / "NTC_Numbered_Key_Terrain_K1_K16.geojson"
NAMES_GJ = GIS_DATA_DIR / "NTC_Raven_Special_Named_Terrain_Features.geojson"
OSM_HIGHWAYS_GJ = GIS_DATA_DIR / "NTC_OSM_Highways_UTM11N.geojson"
MSRS_GJ = GIS_DATA_DIR / "NTC_MSRs_Routes.geojson"
TRAILS_GJ = GIS_DATA_DIR / "NTC_Tactical_Mountain_Trails_and_Outlets.geojson"
BUILDINGS_GJ = GIS_DATA_DIR / "NTC_Razish_Urban_Buildings.geojson"
OBSTACLES_GJ = GIS_DATA_DIR / "NTC_Razish_Engineered_Obstacle_Belt.geojson"

_GIS_CACHE: dict[str, Any] | None = None


def _clean_label(text: Any) -> str:
    if not text:
        return ""
    ascii_only = "".join(c for c in str(text) if 32 <= ord(c) < 127)
    return re.sub(r"\s+", " ", ascii_only).strip()


def _load_geojson(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def get_gis_layers() -> dict[str, Any]:
    """Load and cache master Fort Irwin 10m relief, DEM, and vector GIS layers once per process."""
    global _GIS_CACHE
    if _GIS_CACHE is not None:
        return _GIS_CACHE

    with rasterio.open(RELIEF_TIF) as src:
        r, g, b = src.read(1), src.read(2), src.read(3)
        rgb = np.dstack((r, g, b)).astype(np.float32)
        rgb = np.clip(0.18 * 255.0 + 0.82 * rgb, 0, 255).astype(np.uint8)
        bounds = src.bounds
    with rasterio.open(DEM_TIF) as dsrc:
        dem = dsrc.read(1).astype(np.float32)

    kt_data = _load_geojson(KT_GJ)
    kt_by_des: dict[str, tuple[float, float]] = {}
    for feat in kt_data.get("features", []):
        if feat.get("geometry", {}).get("type") == "Point":
            des = str((feat.get("properties") or {}).get("Designator", "")).strip()
            coords = feat["geometry"]["coordinates"]
            if des and len(coords) >= 2:
                kt_by_des[des] = (float(coords[0]), float(coords[1]))

    _GIS_CACHE = {
        "rgb": rgb,
        "dem": dem,
        "bounds": bounds,
        "contours": _load_geojson(CONTOURS_GJ),
        "passes": _load_geojson(PASSES_GJ),
        "kt": kt_data,
        "kt_by_des": kt_by_des,
        "names": _load_geojson(NAMES_GJ),
        "osm": _load_geojson(OSM_HIGHWAYS_GJ),
        "msrs": _load_geojson(MSRS_GJ),
        "trails": _load_geojson(TRAILS_GJ),
        "buildings": _load_geojson(BUILDINGS_GJ),
        "obstacles": _load_geojson(OBSTACLES_GJ),
    }
    return _GIS_CACHE


def _iter_lines(geom: dict[str, Any] | None):
    if not geom:
        return
    gtype = geom.get("type")
    coords = geom.get("coordinates", [])
    if gtype == "LineString":
        yield coords
    elif gtype == "MultiLineString":
        for part in coords:
            yield part
    elif gtype == "Polygon":
        for ring in coords:
            yield ring
    elif gtype == "MultiPolygon":
        for poly in coords:
            for ring in poly:
                yield ring


def _line_in_bbox(coords: Sequence[Sequence[float]], xmin: float, xmax: float, ymin: float, ymax: float, pad: float = 500.0) -> bool:
    xs = [c[0] for c in coords]
    ys = [c[1] for c in coords]
    return not (max(xs) < xmin - pad or min(xs) > xmax + pad or max(ys) < ymin - pad or min(ys) > ymax + pad)


def _densify_line(coords: Sequence[Sequence[float]], step_m: float = 220.0) -> list[tuple[float, float]]:
    if not coords:
        return []
    pts = [(float(coords[0][0]), float(coords[0][1]))]
    for i in range(1, len(coords)):
        x0, y0 = float(coords[i - 1][0]), float(coords[i - 1][1])
        x1, y1 = float(coords[i][0]), float(coords[i][1])
        dist = float(math.hypot(x1 - x0, y1 - y0))
        if dist > step_m:
            n = int(math.ceil(dist / step_m))
            for k in range(1, n):
                t = k / n
                pts.append((x0 + t * (x1 - x0), y0 + t * (y1 - y0)))
        pts.append((x1, y1))
    return pts


def _rects_overlap(r1: tuple[float, float, float, float], r2: tuple[float, float, float, float], pad: float = 0.0) -> bool:
    return not (r1[2] + pad <= r2[0] or r1[0] - pad >= r2[2] or r1[3] + pad <= r2[1] or r1[1] - pad >= r2[3])


def _make_text_rect(x: float, y: float, text: str, fontsize: float, scale_denom: int, ha: str = "center", va: str = "center") -> tuple[float, float, float, float]:
    scale_f = float(scale_denom) / 50000.0
    m_per_pt = 17.8 * scale_f
    w = max(450.0 * scale_f, len(text) * fontsize * 0.62 * m_per_pt)
    h = max(240.0 * scale_f, fontsize * 1.45 * m_per_pt)
    if ha == "center":
        x0, x1 = x - w * 0.5, x + w * 0.5
    elif ha == "left":
        x0, x1 = x, x + w
    else:
        x0, x1 = x - w, x
    if va == "center":
        y0, y1 = y - h * 0.5, y + h * 0.5
    elif va == "bottom":
        y0, y1 = y, y + h
    else:
        y0, y1 = y - h, y
    return (x0, y0, x1, y1)


def _rect_is_valid(
    rect: tuple[float, float, float, float],
    xmin: float,
    xmax: float,
    ymin: float,
    ymax: float,
    reserved_rects: Sequence[tuple[float, float, float, float]],
    pad: float = 120.0,
) -> bool:
    x0, y0, x1, y1 = rect
    edge = 140.0 * ((xmax - xmin) / 18000.0)
    if x0 < xmin + edge or x1 > xmax - edge or y0 < ymin + edge or y1 > ymax - edge:
        return False
    return not any(_rects_overlap(rect, rr, pad=pad) for rr in reserved_rects)


def _compute_viewshed_mask(
    crop_dem: np.ndarray,
    ops_xy: Sequence[tuple[float, float]],
    xmin: float,
    xmax: float,
    ymin: float,
    ymax: float,
    obs_h: float = 15.0,
    tgt_h: float = 2.0,
    snap_radius_m: float = 200.0,
) -> np.ndarray:
    """Compute terrain-masked dead space (1.0 = hidden from all OPs) on a 50m grid and upsample to 10m."""
    h10, w10 = crop_dem.shape
    h50, w50 = h10 // 5, w10 // 5
    dem50 = crop_dem[: h50 * 5, : w50 * 5].reshape(h50, 5, w50, 5).mean(axis=(1, 3))
    ys = np.arange(h50, dtype=np.float32)
    xs = np.arange(w50, dtype=np.float32)
    grid_x, grid_y = np.meshgrid(xs, ys)
    visible_any = np.zeros((h50, w50), dtype=bool)
    ts = np.linspace(0.015, 0.985, 150, dtype=np.float32)

    for ox_utm, oy_utm in ops_xy:
        oc = int(np.clip((ox_utm - xmin) / 50.0, 0, w50 - 1))
        orow = int(np.clip((ymax - oy_utm) / 50.0, 0, h50 - 1))
        rad = int(round(snap_radius_m / 50.0))
        if rad > 0:
            r_a, r_b = max(0, orow - rad), min(h50, orow + rad + 1)
            c_a, c_b = max(0, oc - rad), min(w50, oc + rad + 1)
            sub = dem50[r_a:r_b, c_a:c_b]
            dr, dc = np.unravel_index(np.argmax(sub), sub.shape)
            orow, oc = r_a + int(dr), c_a + int(dc)

        z_obs = float(dem50[orow, oc]) + obs_h
        dx = grid_x - oc
        dy = grid_y - orow
        dist_px = np.hypot(dx, dy)
        vis = np.ones((h50, w50), dtype=bool)

        for r0 in range(0, h50, 30):
            r1 = min(h50, r0 + 30)
            sub_dx = dx[r0:r1, :]
            sub_dy = dy[r0:r1, :]
            sub_d = dist_px[r0:r1, :]
            sub_ztgt = dem50[r0:r1, :] + tgt_h
            max_tan = np.full(sub_d.shape, -1e9, dtype=np.float32)
            for t in ts:
                sx = np.rint(oc + t * sub_dx).astype(np.int32)
                sy = np.rint(orow + t * sub_dy).astype(np.int32)
                z_mid = dem50[sy, sx]
                d_mid = t * sub_d * 50.0
                tan_mid = np.where(d_mid > 75.0, (z_mid - z_obs) / np.maximum(d_mid, 1.0), -1e9)
                max_tan = np.maximum(max_tan, tan_mid)
            tan_tgt = (sub_ztgt - z_obs) / np.maximum(sub_d * 50.0, 1.0)
            vis[r0:r1, :] = (sub_d <= 1.5) | (tan_tgt >= max_tan)
        visible_any |= vis

    dead50 = (~visible_any).astype(np.float32)
    dead_img = Image.fromarray((dead50 * 255.0).astype(np.uint8), mode="L")
    return np.asarray(dead_img.resize((w10, h10), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0


def compute_snapped_protractor_window(
    core_pts_xy: Sequence[tuple[float, float]],
    scale_denom: int,
    terrain_bounds: tuple[float, float, float, float] = (505000.0, 3885000.0, 565000.0, 3935000.0),
) -> dict[str, Any]:
    """Compute a protractor-exact 18x12 km (1:50k) or 36x24 km (1:100k) UTM window snapped to clean grid ticks."""
    if scale_denom not in (50000, 100000):
        raise ValueError(f"Unsupported protractor scale: {scale_denom}")

    width_m = 18000.0 if scale_denom == 50000 else 36000.0
    height_m = 12000.0 if scale_denom == 50000 else 24000.0
    snap_m = 1000.0 if scale_denom == 50000 else 2000.0
    tick_step_m = 2000 if scale_denom == 50000 else 4000

    b_xmin, b_ymin, b_xmax, b_ymax = terrain_bounds
    pts = list(core_pts_xy) or [(544000.0, 3910000.0)]
    xs = [float(p[0]) for p in pts]
    ys = [float(p[1]) for p in pts]
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))

    min_allowed_x = max(b_xmin + 5000.0, 515000.0)
    max_allowed_x = min(b_xmax - width_m - 1000.0, 564000.0 - width_m)
    min_allowed_y = max(b_ymin + 2000.0, 3887000.0)
    max_allowed_y = min(b_ymax - height_m - 1000.0, 3934000.0 - height_m)

    raw_xmin = round((cx - 0.5 * width_m) / snap_m) * snap_m
    raw_ymin = round((cy - 0.5 * height_m) / snap_m) * snap_m
    xmin = int(max(min_allowed_x, min(max_allowed_x, raw_xmin)))
    ymin = int(max(min_allowed_y, min(max_allowed_y, raw_ymin)))
    xmax = int(xmin + width_m)
    ymax = int(ymin + height_m)

    if ymin < 3900000 < ymax:
        gz = "11S NV / NU"
    elif ymax <= 3900000:
        gz = "11S NU"
    else:
        gz = "11S NV"

    return {
        "xmin": xmin,
        "xmax": xmax,
        "ymin": ymin,
        "ymax": ymax,
        "scale_denom": scale_denom,
        "width_m": int(width_m),
        "height_m": int(height_m),
        "grid_step_m": int(snap_m),
        "tick_step_m": int(tick_step_m),
        "grid_zone": gz,
    }


def render_protractor_baseplate(
    window: dict[str, Any],
    out_jpg: str | Path,
    viewshed_ops: Sequence[str] = (),
    force: bool = False,
) -> Path:
    """Render a 2835x1890 (360x240mm @ 200 DPI) topographic baseplate matched to `window`."""
    out_p = Path(out_jpg)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    meta_p = Path(str(out_p) + ".window.json")
    sig = {
        "xmin": window["xmin"],
        "xmax": window["xmax"],
        "ymin": window["ymin"],
        "ymax": window["ymax"],
        "scale_denom": window["scale_denom"],
        "viewshed_ops": list(viewshed_ops),
    }
    if not force and out_p.exists() and meta_p.exists():
        try:
            if json.loads(meta_p.read_text(encoding="utf-8")) == sig:
                return out_p
        except Exception:
            pass

    gis = get_gis_layers()
    rgb = gis["rgb"]
    dem = gis["dem"]
    full_bounds = gis["bounds"]
    kt_by_des = gis["kt_by_des"]

    xmin, xmax = int(window["xmin"]), int(window["xmax"])
    ymin, ymax = int(window["ymin"]), int(window["ymax"])
    scale_denom = int(window["scale_denom"])
    scale_f = float(scale_denom) / 50000.0

    px_per_m = rgb.shape[1] / (full_bounds.right - full_bounds.left)
    col0 = int(round((xmin - full_bounds.left) * px_per_m))
    col1 = int(round((xmax - full_bounds.left) * px_per_m))
    row0 = int(round((full_bounds.top - ymax) * px_per_m))
    row1 = int(round((full_bounds.top - ymin) * px_per_m))
    crop_rgb = rgb[row0:row1, col0:col1]
    crop_dem = dem[row0:row1, col0:col1]

    # 10m DEM Slope Trafficability overlay (amber 18-25 deg, rust >25 deg)
    dy, dx = np.gradient(crop_dem, 10.0)
    slope_deg = np.degrees(np.arctan(np.hypot(dx, dy)))
    slope_rgba = np.zeros((crop_dem.shape[0], crop_dem.shape[1], 4), dtype=np.uint8)
    mask_apc = (slope_deg >= 18.0) & (slope_deg < 25.0)
    mask_nogo = slope_deg >= 25.0
    rr, cc = np.indices(crop_dem.shape)
    hatch_stride = 7 if scale_denom == 50000 else 11
    hatch_amber = ((rr + cc) % hatch_stride) < 2
    hatch_rust = ((rr - cc) % (hatch_stride - 1)) < 2
    alpha_scale = 1.0 if scale_denom == 50000 else 0.72
    slope_rgba[mask_apc] = [180, 83, 9, int(24 * alpha_scale)]
    slope_rgba[mask_apc & hatch_amber] = [180, 83, 9, int(78 * alpha_scale)]
    slope_rgba[mask_nogo] = [127, 29, 29, int(34 * alpha_scale)]
    slope_rgba[mask_nogo & hatch_rust] = [127, 29, 29, int(96 * alpha_scale)]

    dead_rgba = None
    ops_xy = [kt_by_des[k] for k in viewshed_ops if k in kt_by_des]
    if ops_xy:
        dead_10m = _compute_viewshed_mask(crop_dem, ops_xy, float(xmin), float(xmax), float(ymin), float(ymax))
        dead_rgba = np.zeros((crop_dem.shape[0], crop_dem.shape[1], 4), dtype=np.uint8)
        dead_rgba[..., 0] = 14
        dead_rgba[..., 1] = 116
        dead_rgba[..., 2] = 144
        dead_rgba[..., 3] = np.clip(np.rint(dead_10m * 38.0), 0, 40).astype(np.uint8)

    fig = plt.figure(figsize=(14.1732, 9.4488), dpi=200, facecolor="white")
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal")
    ax.axis("off")

    ax.imshow(crop_rgb, extent=[xmin, xmax, ymin, ymax], origin="upper", zorder=1)
    if dead_rgba is not None:
        ax.imshow(dead_rgba, extent=[xmin, xmax, ymin, ymax], origin="upper", zorder=1.25)
    ax.imshow(slope_rgba, extent=[xmin, xmax, ymin, ymax], origin="upper", zorder=1.5)

    halo = [pe.withStroke(linewidth=2.4, foreground="#ffffff", alpha=0.92)]
    reserved_rects: list[tuple[float, float, float, float]] = [
        (float(xmin), float(ymin), float(xmin) + 6500.0 * scale_f, float(ymin) + 1350.0 * scale_f),
    ]

    # Index / 10m contours
    contour_label_candidates: list[tuple[float, float, str]] = []
    idx_only = scale_denom >= 100000
    for feat in gis["contours"]["features"]:
        props = feat.get("properties", {})
        elev = int(round(props.get("elev_m", 0)))
        is_idx = props.get("is_index", 0) == 1 or (elev % 50 == 0)
        if idx_only and not is_idx:
            continue
        for coords in _iter_lines(feat["geometry"]):
            if not coords or not _line_in_bbox(coords, xmin, xmax, ymin, ymax):
                continue
            xs = [c[0] for c in coords]
            ys = [c[1] for c in coords]
            ax.plot(
                xs,
                ys,
                color="#734f2c" if is_idx else "#a48258",
                linewidth=(0.78 if scale_denom == 50000 else 0.62) if is_idx else 0.34,
                alpha=(0.56 if scale_denom == 50000 else 0.44) if is_idx else 0.30,
                zorder=2,
            )
            if is_idx and elev > 0 and elev % 100 == 0 and len(coords) >= 18:
                mid = coords[len(coords) // 2]
                contour_label_candidates.append((float(mid[0]), float(mid[1]), f"{elev}m"))

    # Pass corridors
    for feat in gis["passes"]["features"]:
        for coords in _iter_lines(feat["geometry"]):
            if not coords or not _line_in_bbox(coords, xmin, xmax, ymin, ymax):
                continue
            xs = [c[0] for c in coords]
            ys = [c[1] for c in coords]
            ax.plot(xs, ys, color="#b45309", linewidth=1.4, linestyle="--", alpha=0.32, zorder=3)

    # Paved/Primary/Secondary OSM roads
    keep_hw = {"primary", "secondary", "tertiary", "tertiary_link", "unclassified", "residential"}
    for feat in gis["osm"]["features"]:
        hw = (feat.get("properties") or {}).get("highway", "track")
        if hw not in keep_hw:
            continue
        for coords in _iter_lines(feat.get("geometry")):
            if not coords or not _line_in_bbox(coords, xmin, xmax, ymin, ymax):
                continue
            xs = [c[0] for c in coords]
            ys = [c[1] for c in coords]
            ax.plot(xs, ys, color="#334155", linewidth=1.3 if scale_denom == 50000 else 0.95, solid_capstyle="round", alpha=0.78, zorder=3.2)
            ax.plot(xs, ys, color="#f8fafc", linewidth=0.65 if scale_denom == 50000 else 0.45, solid_capstyle="round", alpha=0.86, zorder=3.3)

    # Official MSRs / ASRs
    msr_lines: list[tuple[str, Sequence[Sequence[float]]]] = []
    for feat in gis["msrs"]["features"]:
        msr_name = _clean_label((feat.get("properties") or {}).get("Designator", "MSR"))
        for coords in _iter_lines(feat.get("geometry")):
            if not coords or not _line_in_bbox(coords, xmin, xmax, ymin, ymax):
                continue
            xs = [c[0] for c in coords]
            ys = [c[1] for c in coords]
            ax.plot(xs, ys, color="#0f172a", linewidth=2.4 if scale_denom == 50000 else 1.8, solid_capstyle="round", alpha=0.70, zorder=3.4)
            core_col = "#10b981" if "BULL RUN" in msr_name.upper() else "#f59e0b"
            ax.plot(xs, ys, color=core_col, linewidth=1.3 if scale_denom == 50000 else 0.95, solid_capstyle="round", alpha=0.88, zorder=3.5)
            if msr_name:
                msr_lines.append((msr_name, coords))

    # Mountain trails
    for feat in gis["trails"]["features"]:
        for coords in _iter_lines(feat["geometry"]):
            if not coords or not _line_in_bbox(coords, xmin, xmax, ymin, ymax):
                continue
            xs = [c[0] for c in coords]
            ys = [c[1] for c in coords]
            ax.plot(xs, ys, color="#0f172a", linewidth=1.5 if scale_denom == 50000 else 1.0, solid_capstyle="round", alpha=0.48, zorder=3.6)
            ax.plot(xs, ys, color="#eab308", linewidth=0.85 if scale_denom == 50000 else 0.60, linestyle=(0, (2.5, 1.5)), solid_capstyle="round", alpha=0.74, zorder=3.7)

    # Razish buildings & permanent obstacle berm
    for feat in gis["buildings"]["features"]:
        geom = feat.get("geometry") or {}
        if geom.get("type") == "Polygon":
            ring = geom.get("coordinates", [[]])[0]
            if ring and _line_in_bbox(ring, xmin, xmax, ymin, ymax):
                ax.add_patch(patches.Polygon(ring, closed=True, facecolor="#94a3b8", edgecolor="#0f172a", linewidth=0.45, alpha=0.88, zorder=3.8))
    for feat in gis["obstacles"]["features"]:
        for coords in _iter_lines(feat["geometry"]):
            if coords and _line_in_bbox(coords, xmin, xmax, ymin, ymax):
                xs = [c[0] for c in coords]
                ys = [c[1] for c in coords]
                ax.plot(xs, ys, color="#334155", linewidth=1.5, solid_capstyle="round", alpha=0.72, zorder=3.9)

    # Grid lines (1 km @ 1:50k, 2 km @ 1:100k)
    grid_step = int(window["grid_step_m"])
    for x in range(xmin, xmax + 1, grid_step):
        is_10k = (x % 10000 == 0)
        ax.axvline(x, color="#0f172a" if is_10k else "#334155", linewidth=1.25 if is_10k else 0.48, alpha=0.68 if is_10k else 0.34, zorder=4)
    for y in range(ymin, ymax + 1, grid_step):
        is_10k = (y % 10000 == 0)
        is_100k = (y == 3900000)
        ax.axhline(
            y,
            color="#0f172a" if (is_10k or is_100k) else "#334155",
            linewidth=2.0 if is_100k else (1.25 if is_10k else 0.48),
            alpha=0.85 if is_100k else (0.68 if is_10k else 0.34),
            zorder=4,
        )
        if is_100k:
            for bx in (xmin + 850.0 * scale_f, xmax - 850.0 * scale_f):
                r_nv = _make_text_rect(bx, y + 120.0 * scale_f, "11S NV ^", 6.8, scale_denom, "center", "bottom")
                if _rect_is_valid(r_nv, xmin, xmax, ymin, ymax, reserved_rects, pad=60.0 * scale_f):
                    ax.text(
                        bx,
                        y + 120.0 * scale_f,
                        "11S NV ^",
                        fontsize=6.8,
                        fontweight="bold",
                        color="#0f172a",
                        ha="center",
                        va="bottom",
                        bbox=dict(boxstyle="square,pad=0.14", facecolor="#fef3c7", edgecolor="#0f172a", linewidth=0.6, alpha=0.92),
                        zorder=6.5,
                    )
                    reserved_rects.append(r_nv)
                r_nu = _make_text_rect(bx, y - 120.0 * scale_f, "11S NU v", 6.8, scale_denom, "center", "top")
                if _rect_is_valid(r_nu, xmin, xmax, ymin, ymax, reserved_rects, pad=60.0 * scale_f):
                    ax.text(
                        bx,
                        y - 120.0 * scale_f,
                        "11S NU v",
                        fontsize=6.8,
                        fontweight="bold",
                        color="#0f172a",
                        ha="center",
                        va="top",
                        bbox=dict(boxstyle="square,pad=0.14", facecolor="#fef3c7", edgecolor="#0f172a", linewidth=0.6, alpha=0.92),
                        zorder=6.5,
                    )
                    reserved_rects.append(r_nu)

    # K1-K16 spot elevations
    placed_pts: list[tuple[float, float]] = []
    for feat in gis["kt"]["features"]:
        if feat["geometry"]["type"] != "Point":
            continue
        x, y = float(feat["geometry"]["coordinates"][0]), float(feat["geometry"]["coordinates"][1])
        if not (xmin + 300.0 * scale_f <= x <= xmax - 300.0 * scale_f and ymin + 300.0 * scale_f <= y <= ymax - 300.0 * scale_f):
            continue
        pt_rect = (x - 160.0 * scale_f, y - 160.0 * scale_f, x + 160.0 * scale_f, y + 160.0 * scale_f)
        if _rects_overlap(pt_rect, reserved_rects[0], pad=40.0 * scale_f):
            continue
        p = feat["properties"]
        des = p.get("Designator", "")
        raw_name = _clean_label(p.get("Name", ""))
        short_name = (
            raw_name.replace(" Peak (Elev: 1542m)", "")
            .replace(" Airfield & Playa", "")
            .replace(" (Bivouac Staging Area)", "")
            .replace(" Peak (Retrans)", "")
            .replace(" OP Peak", "")
            .replace(" Ridge System", "")
            .replace(" Chokepoint", "")
        )
        elev_m = p.get("Lidar_Elev_m")
        elev_str = f" ({int(round(elev_m))}m)" if isinstance(elev_m, (int, float)) else ""
        lbl = f"{des} {short_name}{elev_str}".strip() if scale_denom == 50000 else f"{des} {short_name.split()[0]}{elev_str}".strip()

        ax.scatter([x], [y], s=28, marker="^", color="#1e293b", edgecolor="#ffffff", linewidth=0.75, zorder=6)
        reserved_rects.append(pt_rect)
        placed_pts.append((x, y))

        off_c = 220.0 * scale_f
        off_y = 250.0 * scale_f
        candidates = [(0, -off_y, "center", "top"), (0, off_y, "center", "bottom"), (off_c, 0, "left", "center"), (-off_c, 0, "right", "center")]
        for dx_o, dy_o, ha, va in candidates:
            rect = _make_text_rect(x + dx_o, y + dy_o, lbl, 7.6, scale_denom, ha, va)
            if _rect_is_valid(rect, xmin, xmax, ymin, ymax, reserved_rects[:-1], pad=100.0 * scale_f):
                ax.text(x + dx_o, y + dy_o, lbl, fontsize=7.6, fontweight="bold", color="#0f172a", ha=ha, va=va, path_effects=halo, zorder=6)
                reserved_rects.append(rect)
                break

    # Deduplicated MSR/ASR Road Shields
    msr_placed: dict[str, list[tuple[float, float]]] = {}
    for msr_name, coords in msr_lines:
        dense = _densify_line(coords, step_m=220.0 * scale_f)
        in_pts = [
            (px, py)
            for px, py in dense
            if xmin + 1200.0 * scale_f <= px <= xmax - 1200.0 * scale_f and ymin + 700.0 * scale_f <= py <= ymax - 700.0 * scale_f
        ]
        if not in_pts:
            continue
        n_pts = len(in_pts)
        order = sorted(range(n_pts), key=lambda idx: abs(idx - n_pts // 2))
        prev_pts = msr_placed.setdefault(msr_name, [])
        shield_txt = f"[{msr_name}]"
        for idx in order:
            mx, my = in_pts[idx]
            if any(math.hypot(mx - ox, my - oy) < 5500.0 * scale_f for ox, oy in prev_pts):
                continue
            ly = my + 220.0 * scale_f
            rect = _make_text_rect(mx, ly, shield_txt, 6.4, scale_denom, "center", "bottom")
            if not _rect_is_valid(rect, xmin, xmax, ymin, ymax, reserved_rects, pad=220.0 * scale_f):
                continue
            ax.text(
                mx,
                ly,
                shield_txt,
                fontsize=6.4,
                fontweight="bold",
                color="#0f172a",
                ha="center",
                va="bottom",
                bbox=dict(boxstyle="square,pad=0.13", facecolor="#ffffff", edgecolor="#0f172a", linewidth=0.6, alpha=0.90),
                zorder=5.5,
            )
            reserved_rects.append(rect)
            prev_pts.append((mx, ly))
            placed_pts.append((mx, ly))

    # Named Terrain Features (1:50k and spacious 1:100k features)
    for feat in gis["names"]["features"]:
        if feat["geometry"]["type"] != "Point":
            continue
        x, y = float(feat["geometry"]["coordinates"][0]), float(feat["geometry"]["coordinates"][1])
        if not (xmin + 700.0 * scale_f <= x <= xmax - 700.0 * scale_f and ymin + 550.0 * scale_f <= y <= ymax - 550.0 * scale_f):
            continue
        name = _clean_label(feat["properties"].get("Name", "")).replace(" (Kill Zone)", "").replace(" (Threat OP)", "").replace(" (Whale Mtn)", "")
        if not name:
            continue
        if any(math.hypot(x - px, y - py) < 1150.0 * scale_f for px, py in placed_pts):
            continue
        rect = _make_text_rect(x, y, name, 7.0, scale_denom, "center", "center")
        if not _rect_is_valid(rect, xmin, xmax, ymin, ymax, reserved_rects, pad=160.0 * scale_f):
            continue
        ax.text(x, y, name, fontsize=7.0, fontweight="bold", style="italic", color="#334155", ha="center", va="center", path_effects=halo, zorder=5)
        reserved_rects.append(rect)
        placed_pts.append((x, y))

    # Sparse 100m index contour elevation numbers
    contour_lbl_pts: list[tuple[float, float]] = []
    for mx, my, clbl in contour_label_candidates:
        if not (xmin + 1000.0 * scale_f <= mx <= xmax - 1000.0 * scale_f and ymin + 700.0 * scale_f <= my <= ymax - 700.0 * scale_f):
            continue
        if any(math.hypot(mx - px, my - py) < 2100.0 * scale_f for px, py in contour_lbl_pts):
            continue
        rect = _make_text_rect(mx, my, clbl, 6.0, scale_denom, "center", "center")
        if not _rect_is_valid(rect, xmin, xmax, ymin, ymax, reserved_rects, pad=140.0 * scale_f):
            continue
        ax.text(mx, my, clbl, fontsize=6.0, fontweight="bold", color="#6b4423", ha="center", va="center", path_effects=halo, zorder=2.5)
        reserved_rects.append(rect)
        contour_lbl_pts.append((mx, my))

    tmp_png = out_p.with_suffix(".tmp.png")
    fig.savefig(tmp_png, dpi=200, facecolor="white")
    plt.close(fig)

    im = Image.open(tmp_png).convert("RGB")
    if im.size != (2835, 1890):
        im = im.resize((2835, 1890), Image.Resampling.LANCZOS)
    im = ImageEnhance.Contrast(im).enhance(1.06)
    im = ImageEnhance.Sharpness(im).enhance(1.10)
    im.save(out_p, "JPEG", quality=86, optimize=True)
    tmp_png.unlink(missing_ok=True)
    meta_p.write_text(json.dumps(sig, indent=2), encoding="utf-8")
    return out_p


LOCATOR_BOUNDS: tuple[float, float, float, float] = (518000.0, 565000.0, 3886000.0, 3928000.0)


def render_ntc_locator_baseplate(out_jpg: str | Path, force: bool = False) -> Path:
    """Render cached high-DPI Fort Irwin shaded-relief overview thumbnail for the map collar locator."""
    out_p = Path(out_jpg)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    meta_p = out_p.with_suffix(".meta.json")
    sig = {"renderer": "ntc_box_locator_v3", "bounds": list(LOCATOR_BOUNDS)}
    if (not force) and out_p.exists() and meta_p.exists():
        try:
            if json.loads(meta_p.read_text(encoding="utf-8")) == sig:
                return out_p
        except Exception:
            pass

    gis = get_gis_layers()
    xmin, xmax, ymin, ymax = LOCATOR_BOUNDS
    b = gis["bounds"]
    rgb = gis["rgb"]
    h, w = rgb.shape[:2]

    c0 = max(0, int(round((xmin - b.left) / (b.right - b.left) * w)))
    c1 = min(w, int(round((xmax - b.left) / (b.right - b.left) * w)))
    r0 = max(0, int(round((b.top - ymax) / (b.top - b.bottom) * h)))
    r1 = min(h, int(round((b.top - ymin) / (b.top - b.bottom) * h)))
    crop = rgb[r0:r1, c0:c1]

    aspect = (xmax - xmin) / (ymax - ymin)  # 47/42 = 1.119
    fig_w = 2.6
    fig_h = fig_w / aspect
    fig = plt.figure(figsize=(fig_w, fig_h), dpi=260)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_axis_off()

    ax.imshow(crop, extent=(xmin, xmax, ymin, ymax), origin="upper", interpolation="bilinear", zorder=0)

    # Subtle 10 km MGRS grid lines
    for gx in range(520000, 565000, 10000):
        ax.axvline(gx, color="#475569", linewidth=0.45, alpha=0.40, zorder=1)
    for gy in range(3890000, 3928000, 10000):
        if gy == 3900000:
            continue
        ax.axhline(gy, color="#475569", linewidth=0.45, alpha=0.40, zorder=1)

    # 11S NV / 11S NU 100 km grid square boundary (N = 3,900,000 m)
    ax.axhline(3900000.0, color="#0284c7", linewidth=1.1, linestyle="--", zorder=2.5)

    # Main MSR road network
    for feat in gis["msrs"].get("features", []):
        for line in _iter_lines(feat.get("geometry")):
            if len(line) < 2 or not _line_in_bbox(line, xmin, xmax, ymin, ymax, pad=2000.0):
                continue
            xs = [c[0] for c in line]
            ys = [c[1] for c in line]
            ax.plot(xs, ys, color="#b45309", linewidth=0.75, alpha=0.82, zorder=2.0)

    halo = [pe.withStroke(linewidth=2.0, foreground="#ffffff", alpha=0.92)]

    # 11S NV / NU labels anchored on left edge
    ax.text(xmin + 1000.0, 3900900.0, "11S NV", fontsize=6.2, fontweight="bold", color="#0369a1", ha="left", va="bottom", path_effects=halo, zorder=4)
    ax.text(xmin + 1000.0, 3899100.0, "11S NU", fontsize=6.2, fontweight="bold", color="#0369a1", ha="left", va="top", path_effects=halo, zorder=4)

    # 6 Major NTC Anchor Landmarks for immediate spatial orientation
    landmarks = (
        ("RUBA", 530936.0, 3900596.0, 900.0, -1950.0, "left", "s"),
        ("Denver", 531600.0, 3908121.0, -800.0, 1000.0, "right", "o"),
        ("Tiefort", 540348.0, 3904505.0, 0.0, -2100.0, "center", "^"),
        ("Whale", 547139.0, 3898792.0, 1100.0, -1600.0, "left", "^"),
        ("Razish", 544000.0, 3910100.0, 1100.0, 700.0, "left", "o"),
        ("Granite", 547202.0, 3918298.0, 1100.0, 900.0, "left", "^"),
    )
    for lbl, lx, ly, dx, dy, ha, mk in landmarks:
        ax.scatter([lx], [ly], s=11, marker=mk, facecolor="#0f172a", edgecolor="#ffffff", linewidth=0.5, zorder=3.5)
        ax.text(
            lx + dx, ly + dy, lbl,
            fontsize=6.4, fontweight="bold", color="#0f172a",
            ha=ha, va="center", path_effects=halo, zorder=4.5,
        )

    tmp_png = out_p.with_suffix(".tmp.png")
    fig.savefig(tmp_png, dpi=260, facecolor="white")
    plt.close(fig)

    im = Image.open(tmp_png).convert("RGB")
    im = ImageEnhance.Contrast(im).enhance(1.10)
    im = ImageEnhance.Sharpness(im).enhance(1.15)
    im.save(out_p, "JPEG", quality=90, optimize=True)
    tmp_png.unlink(missing_ok=True)
    meta_p.write_text(json.dumps(sig, indent=2), encoding="utf-8")
    return out_p
