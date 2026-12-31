"""AB2 + CMx2 v4.0 Spotting/Thermal Model, Concealed Flank Recon OPs, Terrain-Shaped EA & 50m Zero-LOS TRPs."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Sequence

import numpy as np
from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.ops import polylabel, unary_union

from ipb_compiler.tactics_engine.ab2_extracted_constants import AB2_BINARY_CONSTANTS
from ipb_compiler.tactics_engine.bp_solver import BPSelectionConfig, LexicographicBPSolver
from ipb_compiler.tactics_engine.los_engine import BresenhamLOSEngine
from ipb_compiler.tactics_engine.micro_iv import evaluate_defender_los_to_points_10m
from ipb_compiler.tactics_engine.mobility_grid import MobilityClass, TacticalTerrainGrid

try:
    from ipb_compiler.tactics_engine.cmbs_physics import (
        CMBS_OPTICS_TIERS,
        evaluate_thermal_spotting,
        get_optics_tier,
        get_thermal_max_range_m,
    )
except ImportError:  # pragma: no cover - clean standalone fallback
    CMBS_OPTICS_TIERS = ()
    evaluate_thermal_spotting = None  # type: ignore[assignment]
    get_optics_tier = None  # type: ignore[assignment]
    get_thermal_max_range_m = None  # type: ignore[assignment]

if TYPE_CHECKING:
    from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter


CMX2_TRP_RADIUS_M: int = 50
CMX2_OPTICS_TIER_RANGES_M: tuple[float, ...] = (
    tuple(float(spec.max_range_m) for spec in CMBS_OPTICS_TIERS)
    if CMBS_OPTICS_TIERS
    else (375.0, 600.0, 900.0, 1200.0, 1500.0, 2500.0, 3000.0, 4000.0, 6000.0, 8000.0)
)
_FALLBACK_PLATFORM_RANGE_M: dict[str, float] = {
    "MBCT_DISMOUNT_INF": 1200.0,
    "M1301_ISV": 1200.0,
    "BTR_80A": 1500.0,
    "BMP_2": 1500.0,
    "T_72B3": 2500.0,
    "T_90M": 3000.0,
    "ATGM_JAVELIN": 4000.0,
    "ATGM_TOW": 4000.0,
    "SCOUT_MFRC": 6000.0,
    "BLUE_UAS_GHOSTX": 8000.0,
}

_POLY_DIST_CACHE: dict[tuple[Any, ...], tuple[np.ndarray, np.ndarray]] = {}
_LAST_TRP_META: dict[tuple[str, float, float], dict[str, Any]] = {}


def cmx2_spotting_range_m(
    observer_platform: str = "ATGM_JAVELIN",
    *,
    smoke_type: str = "NONE",
    is_night: bool = False,
) -> float:
    """Return CMx2 v4.0 10-tier optics/thermal spotting range (375-8,000 m) for an observer platform."""
    if get_thermal_max_range_m is not None:
        return float(get_thermal_max_range_m(observer_platform, smoke_type=smoke_type, is_night=is_night))
    base = _FALLBACK_PLATFORM_RANGE_M.get(str(observer_platform).upper(), 4000.0)
    s_key = str(smoke_type).upper()
    if s_key == "MULTISPECTRAL_IR_AEROSOL":
        return round(base * 0.12, 1)
    if s_key == "STANDARD_HC_OPTICAL":
        return round(base * (0.85 if base >= 1500.0 else 0.08), 1)
    return round(base, 1)


def lookup_trp_metadata(label: str, x: float, y: float) -> dict[str, Any] | None:
    """Retrieve cached 50m blind-pocket TRP metadata for GeoJSON export."""
    key = (str(label), round(float(x), 1), round(float(y), 1))
    meta = _LAST_TRP_META.get(key)
    return dict(meta) if meta is not None else None


def _dist_to_polyline(x: np.ndarray, y: np.ndarray, pts_xy: Sequence[tuple[float, float]]) -> tuple[np.ndarray, np.ndarray]:
    """Return (min_dist_m, signed_cross_n) from vectorized (x, y) to polyline segments."""
    cache_key: tuple[Any, ...] | None = None
    if x.ndim == 2 and x.size >= 4096 and len(pts_xy) >= 2:
        cache_key = (
            x.shape,
            round(float(x[0, 0]), 1),
            round(float(y[0, 0]), 1),
            round(float(x[-1, -1]), 1),
            round(float(y[-1, -1]), 1),
            tuple((round(float(p[0]), 1), round(float(p[1]), 1)) for p in pts_xy),
        )
        cached = _POLY_DIST_CACHE.get(cache_key)
        if cached is not None:
            return cached

    best_d2 = np.full_like(x, 1e18, dtype=np.float64)
    best_cross = np.zeros_like(x, dtype=np.float64)
    for (ax, ay), (bx, by) in zip(pts_xy[:-1], pts_xy[1:]):
        vx, vy = float(bx) - float(ax), float(by) - float(ay)
        L2 = vx * vx + vy * vy
        if L2 < 1e-6:
            continue
        t = np.clip(((x - float(ax)) * vx + (y - float(ay)) * vy) / L2, 0.0, 1.0)
        px = float(ax) + t * vx
        py = float(ay) + t * vy
        d2 = (x - px) ** 2 + (y - py) ** 2
        upd = d2 < best_d2
        if np.any(upd):
            best_d2 = np.where(upd, d2, best_d2)
            L = math.sqrt(L2)
            cross = ((x - float(ax)) * vy - (y - float(ay)) * vx) / L
            best_cross = np.where(upd, cross, best_cross)
    res = (np.sqrt(best_d2), best_cross)
    if cache_key is not None:
        if len(_POLY_DIST_CACHE) > 32:
            _POLY_DIST_CACHE.clear()
        _POLY_DIST_CACHE[cache_key] = res
    return res


def recon_exposure_score(
    obs_xy: tuple[float, float],
    blue_flot_arr: np.ndarray,
    terrain: FortIrwinTerrainAdapter,
    t_grid: TacticalTerrainGrid,
    los_eng: BresenhamLOSEngine,
    is_stationary: bool = True,
    is_hull_down: bool = True,
    observer_platform: str = "ATGM_JAVELIN",
    smoke_type: str = "NONE",
    is_night: bool = False,
) -> float:
    """Estimate [0..1] detection risk combining AB2 defilade with CMx2 10-tier optics/thermal ranges."""
    if len(blue_flot_arr) == 0:
        return 0.0
    ox, oy = float(obs_xy[0]), float(obs_xy[1])
    dists = np.hypot(blue_flot_arr[:, 0] - ox, blue_flot_arr[:, 1] - oy)
    min_d = float(np.min(dists))
    if min_d <= float(AB2_BINARY_CONSTANTS["proximity_reveal_hard_m"]):
        return 1.0

    eff_max_range_m = cmx2_spotting_range_m(
        observer_platform, smoke_type=smoke_type, is_night=is_night,
    )
    if eff_max_range_m <= 0.0:
        return 0.0

    los_row = los_eng.symmetric_los_batch(
        [[ox, oy]],
        blue_flot_arr,
        obs_h=1.8 if is_hull_down else 2.4,
        tgt_h=2.0,
        max_range_m=eff_max_range_m,
    )[0]

    vis_mask = (los_row > 0.0) & (dists <= eff_max_range_m)
    if not np.any(vis_mask):
        return 0.0

    max_los = float(np.max(los_row[vis_mask]))
    min_vis_d = float(np.min(dists[vis_mask]))

    iy, ix = terrain.xy_to_rc(ox, oy)
    cov = float(t_grid.cover_grid[int(iy), int(ix)])
    conc = float(t_grid.concealment_grid[int(iy), int(ix)])
    stance_mult = 0.65 if is_stationary else 1.0
    defilade_mult = (1.0 - 0.38 * cov) if is_hull_down else 1.0

    if evaluate_thermal_spotting is not None:
        spot_res = evaluate_thermal_spotting(
            observer_platform,
            min_vis_d,
            smoke_type=smoke_type,
            target_concealment=conc,
            is_night=is_night,
        )
        if not spot_res.can_detect:
            return 0.0
        raw_risk = (max_los / 100.0) * float(spot_res.spot_prob) * stance_mult * defilade_mult
    else:
        conceal_mult = max(0.25, 1.0 - 0.55 * conc)
        rng_atten = max(0.30, 1.0 - 0.55 * (min_vis_d / eff_max_range_m))
        raw_risk = (max_los / 100.0) * rng_atten * stance_mult * defilade_mult * conceal_mult

    if min_vis_d <= float(AB2_BINARY_CONSTANTS["proximity_reveal_los_m"]):
        raw_risk = max(raw_risk, 0.85)
    return float(max(0.0, min(1.0, raw_risk)))


def place_concealed_recon_ops(
    anchor_xy: tuple[float, float],
    axis_pts: Sequence[tuple[float, float]],
    blue_flot_arr: np.ndarray,
    ea_xy: tuple[float, float],
    terrain: FortIrwinTerrainAdapter,
    t_grid: TacticalTerrainGrid,
    los_eng: BresenhamLOSEngine,
    n_ops: int = 2,
    observer_platform: str = "ATGM_JAVELIN",
    smoke_type: str = "NONE",
    is_night: bool = False,
) -> dict[str, Any]:
    """Place 2-3 concealed flank Observation Posts off flat pan / AA centerline + Screen Line."""
    bounds = terrain.bounds
    xmin, ymin, xmax, ymax = bounds
    gx, gy = terrain.grid_x, terrain.grid_y
    xx, yy = np.meshgrid(gx, gy)
    tpi_g = terrain.tpi_grid()
    slp_p90 = terrain.slope_grid("p90")
    cov_g = t_grid.cover_grid
    con_g = t_grid.concealment_grid

    ax, ay = float(anchor_xy[0]), float(anchor_xy[1])
    d_anchor = np.hypot(xx - ax, yy - ay)
    d_aa, cross_aa = _dist_to_polyline(xx, yy, axis_pts)

    flot_spot_range_m = cmx2_spotting_range_m(
        observer_platform, smoke_type=smoke_type, is_night=is_night,
    )
    opt_tier = int(get_optics_tier(observer_platform).tier) if get_optics_tier is not None else 7

    # Targets along incoming corridor forward of anchor for flank observation check
    corr_targets = [
        (0.55 * ax + 0.45 * ea_xy[0], 0.55 * ay + 0.45 * ea_xy[1]),
        (0.35 * ax + 0.65 * ea_xy[0], 0.35 * ay + 0.65 * ea_xy[1]),
        tuple(ea_xy),
    ]
    if len(blue_flot_arr) > 0:
        f_mid = blue_flot_arr[len(blue_flot_arr) // 2]
        corr_targets.append((0.5 * (float(f_mid[0]) + ax), 0.5 * (float(f_mid[1]) + ay)))
    corr_arr = np.asarray(corr_targets, dtype=np.float64)

    mask = (
        (d_anchor <= 3100.0)
        & (xx >= xmin + 420.0) & (xx <= xmax - 420.0)
        & (yy >= ymin + 420.0) & (yy <= ymax - 420.0)
        & (slp_p90 <= 16.5)
    )
    if np.any(mask & (d_aa >= 650.0) & (tpi_g >= 2.0)):
        mask &= (d_aa >= 650.0) & (tpi_g >= 2.0)

    idx = np.argwhere(mask)
    if len(idx) == 0:
        return {
            "ops": [{
                "label": "OP 1",
                "x": round(ax, 1),
                "y": round(ay, 1),
                "tpi_m": 0.0,
                "exposure": 0.5,
                "optics_tier": opt_tier,
                "spotting_range_m": round(flot_spot_range_m, 1),
            }],
            "screen_line": [(round(ax, 1), round(ay, 1)), (round(ea_xy[0], 1), round(ea_xy[1], 1))],
        }

    # Subsample deterministically to top 72 topographic candidates for speed
    c_tpi = tpi_g[idx[:, 0], idx[:, 1]]
    c_cov = cov_g[idx[:, 0], idx[:, 1]]
    c_con = con_g[idx[:, 0], idx[:, 1]]
    c_daa = d_aa[idx[:, 0], idx[:, 1]]
    c_cross = cross_aa[idx[:, 0], idx[:, 1]]
    c_danc = d_anchor[idx[:, 0], idx[:, 1]]

    pre = (
        np.where((c_tpi >= 3.0) & (c_tpi <= 24.0), 1.4, np.where(c_tpi >= 1.5, 0.5, -1.2))
        + np.where(c_daa >= 750.0, 1.3, -1.6)
        + 0.9 * c_cov
        + 0.85 * c_con
        - 0.35 * (c_danc / 1000.0)
    )
    top_k = np.argsort(pre)[::-1][:72]
    idx = idx[top_k]
    c_xy = np.column_stack([gx[idx[:, 1]], gy[idx[:, 0]]])
    c_tpi = c_tpi[top_k]
    c_cov = c_cov[top_k]
    c_con = c_con[top_k]
    c_daa = c_daa[top_k]
    c_cross = c_cross[top_k]
    c_danc = c_danc[top_k]

    corr_los = los_eng.symmetric_los_batch(c_xy, corr_arr, obs_h=2.0, tgt_h=2.0, max_range_m=4200.0)
    corr_los_pct = np.mean(corr_los, axis=1)

    flot_los_pct = (
        np.mean(
            los_eng.symmetric_los_batch(
                c_xy, blue_flot_arr, obs_h=1.8, tgt_h=2.0, max_range_m=max(flot_spot_range_m, 1.0),
            ),
            axis=1,
        )
        if len(blue_flot_arr) > 0
        else np.zeros(len(c_xy), dtype=np.float64)
    )

    scores = (
        1.6 * (corr_los_pct / 100.0)
        - 0.75 * (flot_los_pct / 100.0)
        + np.where(c_tpi >= 3.0, 1.3, np.where(c_tpi >= 1.5, 0.4, -1.4))
        + np.where(c_daa >= 750.0, 1.2, -1.5)
        + 0.85 * c_cov
        + 0.85 * c_con
        - 0.25 * (c_danc / 1000.0)
    )
    # Require corridor observation if available
    if np.any(corr_los_pct > 5.0):
        scores = np.where(corr_los_pct <= 5.0, scores - 50.0, scores)

    order = np.argsort(scores)[::-1]
    chosen_ops: list[dict[str, Any]] = []
    min_sep_m = 1150.0

    # First OP: highest-scoring concealed ridge flank
    k0 = int(order[0])
    chosen_ops.append({
        "label": "OP 1",
        "x": round(float(c_xy[k0, 0]), 1),
        "y": round(float(c_xy[k0, 1]), 1),
        "tpi_m": round(float(c_tpi[k0]), 1),
        "exposure": round(
            recon_exposure_score(
                (c_xy[k0, 0], c_xy[k0, 1]), blue_flot_arr, terrain, t_grid, los_eng,
                observer_platform=observer_platform, smoke_type=smoke_type, is_night=is_night,
            ),
            2,
        ),
        "optics_tier": opt_tier,
        "spotting_range_m": round(flot_spot_range_m, 1),
        "_side": 1 if c_cross[k0] >= 0 else -1,
    })

    # Second / Third OP: prefer opposite flank of corridor at >= 1150m separation
    labels = ["OP 2", "CSOP"]
    for li in range(max(0, n_ops - 1)):
        best_next = None
        want_side = -chosen_ops[0]["_side"] if li == 0 else chosen_ops[0]["_side"]
        for cand_side in (want_side, None):
            for kk in order:
                kx, ky = float(c_xy[int(kk), 0]), float(c_xy[int(kk), 1])
                side_k = 1 if c_cross[int(kk)] >= 0 else -1
                if cand_side is not None and side_k != cand_side:
                    continue
                if all(math.hypot(kx - op["x"], ky - op["y"]) >= min_sep_m for op in chosen_ops):
                    best_next = int(kk)
                    break
            if best_next is not None:
                break
        if best_next is not None:
            chosen_ops.append({
                "label": labels[li],
                "x": round(float(c_xy[best_next, 0]), 1),
                "y": round(float(c_xy[best_next, 1]), 1),
                "tpi_m": round(float(c_tpi[best_next]), 1),
                "exposure": round(
                    recon_exposure_score(
                        (c_xy[best_next, 0], c_xy[best_next, 1]), blue_flot_arr, terrain, t_grid, los_eng,
                        observer_platform=observer_platform, smoke_type=smoke_type, is_night=is_night,
                    ),
                    2,
                ),
                "optics_tier": opt_tier,
                "spotting_range_m": round(flot_spot_range_m, 1),
                "_side": 1 if c_cross[best_next] >= 0 else -1,
            })

    # Build clean Screen Line tracing OP 1 -> corridor mid-point -> OP 2
    for op in chosen_ops:
        op.pop("_side", None)
    if len(chosen_ops) >= 2:
        op0, op1 = chosen_ops[0], chosen_ops[1]
        mid_x, mid_y = 0.5 * (op0["x"] + op1["x"]), 0.5 * (op0["y"] + op1["y"])
        screen_line = [(op0["x"], op0["y"]), (round(mid_x, 1), round(mid_y, 1)), (op1["x"], op1["y"])]
    else:
        op0 = chosen_ops[0]
        # Perpendicular 1.6 km screen trace through OP 1 relative to EA vector
        dx_e, dy_e = float(ea_xy[0]) - op0["x"], float(ea_xy[1]) - op0["y"]
        ln = math.hypot(dx_e, dy_e) or 1.0
        nx_s, ny_s = -dy_e / ln * 900.0, dx_e / ln * 900.0
        screen_line = [
            (round(op0["x"] - nx_s, 1), round(op0["y"] - ny_s, 1)),
            (op0["x"], op0["y"]),
            (round(op0["x"] + nx_s, 1), round(op0["y"] + ny_s, 1)),
        ]

    return {"ops": chosen_ops, "screen_line": screen_line}


def compute_terrain_shaped_ea(
    ea_xy: tuple[float, float],
    ea_radius_m: float,
    axis_pts: Sequence[tuple[float, float]],
    forward_shooter_xy: Sequence[tuple[float, float]],
    defender_bp_hulls: Sequence[Sequence[tuple[float, float]]],
    terrain: FortIrwinTerrainAdapter,
    los_eng: BresenhamLOSEngine,
) -> tuple[list[tuple[float, float]], tuple[float, float]]:
    """Shape the Engagement Area to GO corridor terrain strictly >=450m forward of defending BPs."""
    xmin, ymin, xmax, ymax = terrain.bounds
    gx, gy = terrain.grid_x, terrain.grid_y
    cs = float(terrain.cell_size_m)
    xx, yy = np.meshgrid(gx, gy)
    slp_p90 = terrain.slope_grid("p90")
    relief_g = terrain.valley_relief_grid()

    # Build strict >=450m exclusion zone around every forward defending subunit BP + 420m around BN centroids
    def_polys: list[Polygon] = []
    for ring in defender_bp_hulls:
        if len(ring) >= 3:
            try:
                p = Polygon([(float(c[0]), float(c[1])) for c in ring]).buffer(0)
                if not p.is_empty and p.area > 10.0:
                    def_polys.append(p.buffer(450.0))
            except Exception:
                pass
    for sx, sy in forward_shooter_xy:
        def_polys.append(Point(float(sx), float(sy)).buffer(420.0))
    defender_clear_zone = unary_union(def_polys) if def_polys else None

    ex, ey = float(ea_xy[0]), float(ea_xy[1])
    search_r = max(2300.0, 1.55 * float(ea_radius_m))
    d_ea = np.hypot(xx - ex, yy - ey)
    d_aa, _ = _dist_to_polyline(xx, yy, axis_pts)

    elig = (
        (d_ea <= search_r)
        & (d_aa <= 1350.0)
        & (slp_p90 <= 12.5)
        & (relief_g <= 48.0)
        & (xx >= xmin + 260.0) & (xx <= xmax - 260.0)
        & (yy >= ymin + 260.0) & (yy <= ymax - 260.0)
    )

    idx = np.argwhere(elig)
    if len(idx) >= 6:
        pts_cand = np.column_stack([gx[idx[:, 1]], gy[idx[:, 0]]])
        # Filter points outside defender_clear_zone
        if defender_clear_zone is not None and not defender_clear_zone.is_empty:
            keep = [
                k for k in range(len(pts_cand))
                if not defender_clear_zone.contains(Point(float(pts_cand[k, 0]), float(pts_cand[k, 1])))
            ]
            if len(keep) >= 6:
                idx = idx[keep]
                pts_cand = pts_cand[keep]

        # Score by LOS count from forward shooters & proximity to EA core
        if len(forward_shooter_xy) > 0 and len(pts_cand) > 0:
            sh_arr = np.asarray(forward_shooter_xy, dtype=np.float64)
            los_mat = los_eng.symmetric_los_batch(pts_cand, sh_arr, obs_h=2.0, tgt_h=2.5, max_range_m=5200.0)
            n_cov = np.sum(los_mat > 0.0, axis=1)
        else:
            n_cov = np.ones(len(pts_cand), dtype=int)

        d_c = np.hypot(pts_cand[:, 0] - ex, pts_cand[:, 1] - ey)
        elig_sel = (d_c <= max(1450.0, float(ea_radius_m) * 1.15)) & (n_cov >= 1)
        if np.sum(elig_sel) < 6:
            elig_sel = d_c <= max(1650.0, float(ea_radius_m) * 1.25)

        chosen_pts = pts_cand[elig_sel]
        if len(chosen_pts) >= 4:
            half_w = max(75.0, 0.72 * cs)
            cell_boxes = [
                Polygon([
                    (float(px) - half_w, float(py) - half_w),
                    (float(px) + half_w, float(py) - half_w),
                    (float(px) + half_w, float(py) + half_w),
                    (float(px) - half_w, float(py) + half_w),
                ])
                for px, py in chosen_pts
            ]
            poly = unary_union(cell_boxes).buffer(140.0).buffer(-95.0).simplify(75.0)
            if isinstance(poly, MultiPolygon):
                poly = max(poly.geoms, key=lambda g: g.area)
            if defender_clear_zone is not None and not defender_clear_zone.is_empty:
                clipped = poly.difference(defender_clear_zone)
                if not clipped.is_empty:
                    if isinstance(clipped, MultiPolygon):
                        clipped = max(clipped.geoms, key=lambda g: g.area)
                    poly = clipped
            if not poly.is_empty and poly.area >= 350000.0:
                if poly.area > 5800000.0:
                    aa_i = int(np.argmin([math.hypot(p[0] - ex, p[1] - ey) for p in axis_pts]))
                    q0 = axis_pts[max(0, aa_i - 1)]
                    q1 = axis_pts[min(len(axis_pts) - 1, aa_i + 1)]
                    c_ang = math.atan2(q1[1] - q0[1], q1[0] - q0[0])
                    rx_cap, ry_cap = float(ea_radius_m) * 1.15, float(ea_radius_m) * 0.78
                    cap_ell = Polygon([
                        (
                            ex + rx_cap * math.cos(a) * math.cos(c_ang) - ry_cap * math.sin(a) * math.sin(c_ang),
                            ey + rx_cap * math.cos(a) * math.sin(c_ang) + ry_cap * math.sin(a) * math.cos(c_ang),
                        )
                        for a in np.linspace(0.0, 2.0 * math.pi, 32, endpoint=False)
                    ]).buffer(0)
                    poly = poly.intersection(cap_ell)
                    if isinstance(poly, MultiPolygon):
                        poly = max(poly.geoms, key=lambda g: g.area)
                ring_out = [(round(float(c[0]), 1), round(float(c[1]), 1)) for c in poly.exterior.coords]
                try:
                    cen = polylabel(poly, tolerance=30.0)
                except Exception:
                    cen = poly.representative_point()
                return ring_out, (round(float(cen.x), 1), round(float(cen.y), 1))

    # Fallback: elongated terrain-clipped corridor polygon cleared from defending BPs
    aa_idx = int(np.argmin([math.hypot(p[0] - ex, p[1] - ey) for p in axis_pts]))
    p0 = axis_pts[max(0, aa_idx - 1)]
    p1 = axis_pts[min(len(axis_pts) - 1, aa_idx + 1)]
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    rx = float(ea_radius_m) * 1.10
    ry = float(ea_radius_m) * 0.72
    ell_pts = [
        (
            ex + rx * math.cos(a) * math.cos(ang) - ry * math.sin(a) * math.sin(ang),
            ey + rx * math.cos(a) * math.sin(ang) + ry * math.sin(a) * math.cos(ang),
        )
        for a in np.linspace(0.0, 2.0 * math.pi, 28, endpoint=False)
    ]
    poly_fb = Polygon(ell_pts)
    if defender_clear_zone is not None and not defender_clear_zone.is_empty:
        diff = poly_fb.difference(defender_clear_zone)
        if not diff.is_empty:
            if isinstance(diff, MultiPolygon):
                diff = max(diff.geoms, key=lambda g: g.area)
            if diff.area >= 250000.0:
                poly_fb = diff
    ring_fb = [(round(float(c[0]), 1), round(float(c[1]), 1)) for c in poly_fb.exterior.coords]
    cen_fb = poly_fb.representative_point()
    return ring_fb, (round(float(cen_fb.x), 1), round(float(cen_fb.y), 1))


def _place_blind_deadspace_trps(
    placed_units: Sequence[Any],
    ea_center_xy: tuple[float, float],
    axis_pts: Sequence[tuple[float, float]],
    terrain: FortIrwinTerrainAdapter,
    ux: float,
    uy: float,
    subunits: Sequence[Any] | None = None,
) -> list[dict[str, Any]]:
    """Anchor 3 pre-registered 50 m zero-LOS TRPs on blind micro-IV deadspace pockets along the approach."""
    xmin, ymin, xmax, ymax = terrain.bounds
    ex, ey = float(ea_center_xy[0]), float(ea_center_xy[1])
    gx_g, gy_g = terrain.grid_x, terrain.grid_y
    xx_g, yy_g = np.meshgrid(gx_g, gy_g)
    slp_p90 = terrain.slope_grid("p90")
    tpi_g = terrain.tpi_grid()
    relief_g = terrain.valley_relief_grid()
    d_aa_g, _ = _dist_to_polyline(xx_g, yy_g, axis_pts) if len(axis_pts) >= 2 else (np.zeros_like(xx_g), np.zeros_like(xx_g))

    # Forward direct-fire observers (2.55 m turrets) whose blind micro-IV pockets these TRPs seal
    df_slots = {"MDF_1ST_ECH", "GUARD", "MBZ_ATR", "ATR_OVERWATCH", "FIXING_TK", "MDF_DEPTH", "MBZ_DEF_BN"}
    df_branches = {"MECH_APC", "MECH_IFV", "MOTORIZED", "ARMOR", "ATGM"}
    defender_pts: list[tuple[float, float]] = []
    if subunits:
        for su in subunits:
            if getattr(su, "branch_type", "") in df_branches and getattr(su, "doctrinal_slot", "") in df_slots:
                defender_pts.append((float(su.cx), float(su.cy)))
    if not defender_pts:
        for pu in placed_units:
            if getattr(pu, "doctrinal_slot", "") in df_slots and float(getattr(pu, "bda_pct", 100.0)) > 15.0:
                defender_pts.append((float(pu.x), float(pu.y)))
    def_arr = np.asarray(defender_pts, dtype=np.float64) if defender_pts else np.empty((0, 2), dtype=np.float64)

    # Clear of friendly defending subunit positions so OPFOR TRPs never drop on OPFOR BPs
    # Use slope_p90 <= 14.5 (not valley_relief) so high pass saddles (e.g. Granite Pass) remain eligible
    clear_def_mask = (
        (xx_g >= xmin + 260.0) & (xx_g <= xmax - 260.0)
        & (yy_g >= ymin + 260.0) & (yy_g <= ymax - 260.0)
        & (slp_p90 <= 14.5)
        & (np.hypot(xx_g - ex, yy_g - ey) >= 210.0)
    )
    if subunits:
        for su in subunits:
            clear_def_mask &= (np.hypot(xx_g - float(su.cx), yy_g - float(su.cy)) >= 320.0)
    else:
        for pu in placed_units:
            clear_def_mask &= (np.hypot(xx_g - float(pu.x), yy_g - float(pu.y)) >= 450.0)

    # Three doctrinal TRP zones along the approach into & across the EA:
    #   TRP 101: upstream approach entry blind draw
    #   TRP 102: mid-EA flank approach wadi/deadspace
    #   TRP 103: EA choke / outlet / alternate approach fold
    raw_trp_zones = [
        ("TRP 101", ex - ux * 950.0 - uy * 180.0, ey - uy * 950.0 + ux * 180.0),
        ("TRP 102", ex - ux * 200.0 + uy * 380.0, ey - uy * 200.0 - ux * 380.0),
        ("TRP 103", ex + ux * 580.0 - uy * 320.0, ey + uy * 580.0 + ux * 320.0),
    ]

    placed_trps: list[dict[str, Any]] = []
    min_trp_sep_m = 480.0

    for tid, ax_n, ay_n in raw_trp_zones:
        ax_c = max(xmin + 260.0, min(xmax - 260.0, float(ax_n)))
        ay_c = max(ymin + 260.0, min(ymax - 260.0, float(ay_n)))

        chosen_trp: dict[str, Any] | None = None
        for search_r, max_daa, max_k in ((850.0, 1450.0, 64), (1750.0, 1750.0, 96), (4200.0, 1900.0, 140)):
            d_anc = np.hypot(xx_g - ax_c, yy_g - ay_c)
            z_mask = clear_def_mask & (d_anc <= search_r) & (d_aa_g <= max_daa)
            for prev in placed_trps:
                z_mask &= (np.hypot(xx_g - float(prev["x"]), yy_g - float(prev["y"])) >= min_trp_sep_m)
            idx = np.argwhere(z_mask)
            if len(idx) == 0:
                continue

            c_xy = np.column_stack([gx_g[idx[:, 1]], gy_g[idx[:, 0]]])
            c_tpi = tpi_g[idx[:, 0], idx[:, 1]]
            c_daa = d_aa_g[idx[:, 0], idx[:, 1]]
            c_danc = d_anc[idx[:, 0], idx[:, 1]]

            # Pre-trim keeping BOTH deepest concave draws/washes AND upstream approach folds
            if len(c_xy) > max_k:
                half_k = max_k // 2
                # Upstream progress along approach (-ux, -uy) helps find blind entry draws when EA bowl is flat
                up_proj = -((c_xy[:, 0] - ex) * ux + (c_xy[:, 1] - ey) * uy)
                draw_sc = 0.28 * np.clip(-c_tpi, -8.0, 22.0) + 0.0005 * np.clip(up_proj, -1000.0, 3500.0) - 0.0005 * c_daa
                prox_sc = -0.0012 * c_danc - 0.0010 * c_daa + 0.10 * np.clip(-c_tpi, -6.0, 14.0)
                idx_a = np.argsort(draw_sc)[::-1][:half_k]
                idx_b = np.argsort(prox_sc)[::-1][:max_k]
                keep_u = list(dict.fromkeys(list(idx_a) + list(idx_b)))[:max_k]
                top_i = np.asarray(keep_u, dtype=np.int32)
                c_xy = c_xy[top_i]
                c_tpi = c_tpi[top_i]
                c_daa = c_daa[top_i]
                c_danc = c_danc[top_i]

            # Add 35m sub-cell micro-probes around the 6 deepest draws to resolve sub-100m micro-IV washes
            n_seed = min(6, len(c_xy))
            seed_order = np.argsort(c_tpi)[:n_seed]
            extra_xy: list[tuple[float, float]] = []
            extra_tpi: list[float] = []
            extra_daa: list[float] = []
            extra_danc: list[float] = []
            for si in seed_order:
                sx, sy = float(c_xy[si, 0]), float(c_xy[si, 1])
                for ox_m, oy_m in ((-35.0, 0.0), (35.0, 0.0), (0.0, -35.0), (0.0, 35.0)):
                    px = max(xmin + 260.0, min(xmax - 260.0, sx + ox_m))
                    py = max(ymin + 260.0, min(ymax - 260.0, sy + oy_m))
                    if any(math.hypot(px - float(p["x"]), py - float(p["y"])) < min_trp_sep_m for p in placed_trps):
                        continue
                    extra_xy.append((px, py))
                    extra_tpi.append(float(c_tpi[si]))
                    extra_daa.append(float(c_daa[si]))
                    extra_danc.append(math.hypot(px - ax_c, py - ay_c))

            if extra_xy:
                all_xy = np.vstack([c_xy, np.asarray(extra_xy, dtype=np.float64)])
                all_tpi = np.concatenate([c_tpi, np.asarray(extra_tpi, dtype=np.float64)])
                all_daa = np.concatenate([c_daa, np.asarray(extra_daa, dtype=np.float64)])
                all_danc = np.concatenate([c_danc, np.asarray(extra_danc, dtype=np.float64)])
            else:
                all_xy, all_tpi, all_daa, all_danc = c_xy, c_tpi, c_daa, c_danc

            def_los = (
                evaluate_defender_los_to_points_10m(def_arr, all_xy, obs_h=2.55, tgt_h=2.0, max_range_m=5200.0)
                if len(def_arr) > 0
                else np.zeros(len(all_xy), dtype=np.float32)
            )

            # Lexicographic preference: true zero-LOS blind pocket (==0%) > near-blind (<=10%) > min LOS,
            # then closest concave micro-draw along the incoming approach to the nominal TRP zone
            blind_tier = np.where(def_los <= 0.1, 2, np.where(def_los <= 10.0, 1, 0))
            cand_score = (
                100.0 * blind_tier
                - 1.8 * def_los
                + 0.25 * np.clip(-all_tpi, -8.0, 16.0)
                - 0.0028 * all_daa
                - 0.0032 * all_danc
            )
            order_k = np.argsort(cand_score)[::-1]

            # Verify 50 m radius blind-pocket coverage across top 5 candidates in one micro-batch
            top_check = order_k[: min(5, len(order_k))]
            best_k = int(top_check[0])
            best_ring_los = float(def_los[best_k])
            if len(def_arr) > 0 and len(top_check) > 0:
                ring_offsets = np.array([[-40.0, 0.0], [40.0, 0.0], [0.0, -40.0], [0.0, 40.0]], dtype=np.float64)
                ring_pts = (all_xy[top_check][:, None, :] + ring_offsets[None, :, :]).reshape(-1, 2)
                ring_los_mat = evaluate_defender_los_to_points_10m(
                    def_arr, ring_pts, obs_h=2.55, tgt_h=2.0, max_range_m=5200.0,
                ).reshape(len(top_check), 4)
                ring_means = np.mean(ring_los_mat, axis=1)
                best_joint = -1e9
                for ti, k_idx in enumerate(top_check):
                    j_sc = float(cand_score[k_idx]) - 0.85 * float(ring_means[ti])
                    if j_sc > best_joint:
                        best_joint = j_sc
                        best_k = int(k_idx)
                        best_ring_los = float(ring_means[ti])

            best_def_los = float(def_los[best_k])
            is_blind = (best_def_los <= 10.0)
            cand_entry = {
                "label": tid,
                "x": round(float(all_xy[best_k, 0]), 1),
                "y": round(float(all_xy[best_k, 1]), 1),
                "trp_radius_m": CMX2_TRP_RADIUS_M,
                "zero_los_blind_pocket": bool(is_blind),
                "defender_los_pct": round(best_def_los, 1),
                "pocket_50m_los_pct": round(best_ring_los, 1),
                "tpi_m": round(float(all_tpi[best_k]), 1),
                "pocket_kind": "BLIND_MICRO_IV_DEADSPACE" if is_blind else "LOW_LOS_APPROACH_CHOKE",
            }
            if chosen_trp is None or best_def_los < float(chosen_trp["defender_los_pct"]):
                chosen_trp = cand_entry
            if is_blind:
                break

        if chosen_trp is None:
            fallback_los = (
                float(
                    evaluate_defender_los_to_points_10m(
                        def_arr, np.array([[ax_c, ay_c]], dtype=np.float64),
                        obs_h=2.55, tgt_h=2.0, max_range_m=5200.0,
                    )[0]
                )
                if len(def_arr) > 0
                else 0.0
            )
            st_fb = terrain.sample_at(ax_c, ay_c)
            is_blind_fb = (fallback_los <= 10.0)
            chosen_trp = {
                "label": tid,
                "x": round(ax_c, 1),
                "y": round(ay_c, 1),
                "trp_radius_m": CMX2_TRP_RADIUS_M,
                "zero_los_blind_pocket": bool(is_blind_fb),
                "defender_los_pct": round(fallback_los, 1),
                "pocket_50m_los_pct": round(fallback_los, 1),
                "tpi_m": round(float(st_fb["tpi_m"]), 1),
                "pocket_kind": "BLIND_MICRO_IV_DEADSPACE" if is_blind_fb else "LOW_LOS_APPROACH_CHOKE",
            }

        placed_trps.append(chosen_trp)
        if len(_LAST_TRP_META) > 256:
            _LAST_TRP_META.clear()
        _LAST_TRP_META[(chosen_trp["label"], chosen_trp["x"], chosen_trp["y"])] = {
            "trp_radius_m": chosen_trp["trp_radius_m"],
            "zero_los_blind_pocket": chosen_trp["zero_los_blind_pocket"],
            "defender_los_pct": chosen_trp["defender_los_pct"],
            "pocket_50m_los_pct": chosen_trp["pocket_50m_los_pct"],
            "tpi_m": chosen_trp["tpi_m"],
            "pocket_kind": chosen_trp["pocket_kind"],
        }

    return placed_trps


def compute_subsequent_bp_and_trps(
    placed_units: Sequence[Any],
    ea_ring_xy: Sequence[tuple[float, float]],
    ea_center_xy: tuple[float, float],
    axis_pts: Sequence[tuple[float, float]],
    terrain: FortIrwinTerrainAdapter,
    t_grid: TacticalTerrainGrid,
    los_eng: BresenhamLOSEngine,
    subunits: Sequence[Any] | None = None,
) -> dict[str, Any]:
    """Compute prepared (P) Subsequent Battle Positions, Retrograde Bounds & 3 pre-registered 50m zero-LOS TRPs."""
    xmin, ymin, xmax, ymax = terrain.bounds
    bp_solver = LexicographicBPSolver(terrain, t_grid, los_eng)
    ex, ey = float(ea_center_xy[0]), float(ea_center_xy[1])

    if len(axis_pts) >= 2:
        pts_arr = np.asarray(axis_pts, dtype=np.float64)
        idx_ea = int(np.argmin(np.hypot(pts_arr[:, 0] - ex, pts_arr[:, 1] - ey)))
        p_prev = pts_arr[max(0, idx_ea - 1)]
        p_next = pts_arr[min(len(pts_arr) - 1, idx_ea + 1)]
        dx_a, dy_a = float(p_next[0] - p_prev[0]), float(p_next[1] - p_prev[1])
        na = math.hypot(dx_a, dy_a) or 1.0
        ux, uy = dx_a / na, dy_a / na
    else:
        ux, uy = 1.0, 0.0

    # Place 3 pre-registered 50 m zero-LOS TRPs anchored on blind micro-IV deadspace pockets along the approach
    trps = _place_blind_deadspace_trps(
        placed_units=placed_units,
        ea_center_xy=ea_center_xy,
        axis_pts=axis_pts,
        terrain=terrain,
        ux=ux,
        uy=uy,
        subunits=subunits,
    )

    # Place 1-2 prepared Subsequent BPs (P) behind forward DEFEND / GUARD units, clear of placed units and subunits
    sub_bps: list[dict[str, Any]] = []
    retro_bounds: list[dict[str, Any]] = []
    gx_g, gy_g = terrain.grid_x, terrain.grid_y
    xx_g, yy_g = np.meshgrid(gx_g, gy_g)
    excl_mask = np.ones_like(xx_g, dtype=bool)
    for pu in placed_units:
        excl_mask &= (np.hypot(xx_g - float(pu.x), yy_g - float(pu.y)) >= 1200.0)
    if subunits:
        sub_mask_780 = excl_mask.copy()
        for su in subunits:
            sub_mask_780 &= (np.hypot(xx_g - float(su.cx), yy_g - float(su.cy)) >= 780.0)
        if np.any(sub_mask_780):
            excl_mask = sub_mask_780
        else:
            sub_mask_550 = excl_mask.copy()
            for su in subunits:
                sub_mask_550 &= (np.hypot(xx_g - float(su.cx), yy_g - float(su.cy)) >= 550.0)
            if np.any(sub_mask_550):
                excl_mask = sub_mask_550

    fwd_bns = [u for u in placed_units if u.doctrinal_slot in ("GUARD", "MDF_1ST_ECH", "FIXING_TK") and u.bda_pct > 15.0]
    # Use open EA center + corridor flank samples for subsequent BP overwatch (since TRPs sit in blind pockets)
    ea_tgts = np.asarray(
        [
            [ex, ey],
            [ex - ux * 500.0, ey - uy * 500.0],
            [ex + ux * 500.0, ey + uy * 500.0],
            [ex - uy * 350.0, ey + ux * 350.0],
            [ex + uy * 350.0, ey - ux * 350.0],
        ],
        dtype=np.float64,
    )
    for idx_b, u in enumerate(fwd_bns[:2], start=1):
        # Fallback opposite threat bearing (+180 deg from vector u->ea) by ~1.9 km
        dx_u, dy_u = ex - float(u.x), ey - float(u.y)
        du = math.hypot(dx_u, dy_u) or 1.0
        fb_x = max(xmin + 420.0, min(xmax - 420.0, float(u.x) - (dx_u / du) * 1850.0))
        fb_y = max(ymin + 420.0, min(ymax - 420.0, float(u.y) - (dy_u / du) * 1850.0))
        cfg = BPSelectionConfig(
            search_radius_m=950.0,
            overwatch_double_radius=True,
            min_los_tier_pct=15.0,
            require_road_connected=True,
            max_range_m=5200.0,
            top_pre_k=48,
        )
        res = bp_solver.select_best_bp(
            (fb_x, fb_y), ea_tgts, MobilityClass.WHEELED, config=cfg,
            extra_valid_mask=excl_mask if np.any(excl_mask) else None,
            threat_xy=ea_center_xy,
        )
        bx, by = (res.x, res.y) if res is not None else (round(fb_x, 1), round(fb_y, 1))
        excl_mask &= (np.hypot(xx_g - float(bx), yy_g - float(by)) >= 900.0)
        ori_deg = round((90.0 - math.degrees(math.atan2(ey - by, ex - bx))) % 360.0, 1)
        # Compact oval ring around prepared BP center
        ring = [
            (round(bx + 420.0 * math.cos(a), 1), round(by + 300.0 * math.sin(a), 1))
            for a in np.linspace(0.0, 2.0 * math.pi, 13, endpoint=True)
        ]
        lbl = f"(P) BP {idx_b}A"
        sub_bps.append({
            "label": lbl,
            "x": bx,
            "y": by,
            "orientation_deg": ori_deg,
            "pts_xy": ring,
        })
        retro_bounds.append({
            "label": f"BOUND {idx_b}A",
            "pts_xy": [(round(float(u.x), 1), round(float(u.y), 1)), (bx, by)],
        })

    return {"trps": trps, "subsequent_bps": sub_bps, "retro_bounds": retro_bounds}
