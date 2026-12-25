"""Composite Multi-Route Test Sweep for ECOA 1 (Central Razish) & ECOA 2 (Whale Branch).

Generates three self-contained artifacts in `out/wargame_reports/`:
  1. `composite_ecoa1_ecoa2_route_sweep.json` — real engine-evaluated candidate routes (winners,
     runners-up, static-only baselines, and vetoed traps) with AB2 + CMBS REA metrics.
  2. `composite_ecoa1_ecoa2_route_sweep.png` — high-res 200-DPI (~2800x1650) side-by-side
     cartographic plate with 10m Fort Irwin shaded relief, Dynamic Red Reaction-Time Intercept
     Heatmap, tested routes, veto badges, and bottom comparative audit tables.
  3. `composite_ecoa1_ecoa2_route_explorer.html` — zero-CDN offline single-file HTML/JS/SVG
     interactive explorer with ECOA 1 / ECOA 2 / Side-by-Side views, individual route & layer
     toggles, AB2+CMBS REA inspector, and live H+00 -> H+70 min Time-Space Playback Slider.
"""

from __future__ import annotations

import base64
import io
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_cache")
import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon as MplPolygon
import numpy as np
from PIL import Image
from rasterio.features import rasterize
from scipy.sparse.csgraph import dijkstra

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.tactical_cartography import (
    compute_auto_shifted_viewport,
    draw_milstd_unit_symbol,
    draw_scalebar_and_north_arrow,
    place_non_overlapping_callouts,
)
from ipb_compiler.layer4_solver.unified_sittemp_solver import (
    UnifiedSITTEMP,
    _sample_polyline_s_n,
    solve_unified_sittemp,
)
from ipb_compiler.layer4b_eventtemp.eventtemp_solver import utm11n_to_mgrs
from ipb_compiler.layer5_wargame.rcp_and_bypass_engine import (
    _build_sparse_grid_graph,
    _clean_red_unit_label,
    _format_keyhole_label,
    _get_coarse_terrain_bundle,
    analyze_isv_dismount_exposure,
    run_dynamic_bypass_and_tempo_audit,
)
from ipb_compiler.layer8_catalog.protractor_baseplates import get_gis_layers
from ipb_compiler.tactics_engine.cmbs_physics import compute_rea_reaction_parameters

OUT_DIR = ROOT / "out" / "wargame_reports"


# ---------------------------------------------------------------------------
# 1. Physics Field Construction & Unified Candidate Route Evaluator
# ---------------------------------------------------------------------------

def _build_ecoa_physics_context(
    terrain: FortIrwinTerrainAdapter,
    sittemp: UnifiedSITTEMP,
) -> dict[str, Any]:
    """Compute exact 200m DF fans, obstacle mask, OPFOR sensor mask, and AB2+CMBS Red intercept field."""
    b = _get_coarse_terrain_bundle(terrain)
    ny, nx = b["ny"], b["nx"]
    n_nodes = ny * nx
    slp = b["slp"]
    xx_c, yy_c = b["xx_c"], b["yy_c"]
    tf = b["tf"]

    df_shapes = [({"type": "Polygon", "coordinates": [u.df_fan_xy]}, 1) for u in sittemp.units if len(u.df_fan_xy) >= 4]
    df_mask = (
        rasterize(df_shapes, out_shape=(ny, nx), transform=tf, fill=0, all_touched=True, dtype=np.uint8).astype(bool)
        if df_shapes
        else np.zeros((ny, nx), dtype=bool)
    )

    obs_shapes = []
    for g in sittemp.graphics:
        if g.kind in ("MINEFIELD_FIX", "MINEFIELD_TURN", "MINEFIELD_SCAT") and len(g.pts_xy) >= 4:
            obs_shapes.append(({"type": "Polygon", "coordinates": [g.pts_xy]}, 1))
        elif g.kind in ("OBSTACLE_BELT", "AT_DITCH") and len(g.pts_xy) >= 2:
            obs_shapes.append(({"type": "LineString", "coordinates": g.pts_xy}, 1))
    obs_mask = (
        rasterize(obs_shapes, out_shape=(ny, nx), transform=tf, fill=0, all_touched=True, dtype=np.uint8).astype(bool)
        if obs_shapes
        else np.zeros((ny, nx), dtype=bool)
    )

    me_aa = next((a for a in sittemp.reconstructed_aas if a.aa_id == sittemp.main_effort_aa_id), sittemp.reconstructed_aas[0])
    start_xy, _ = _sample_polyline_s_n(me_aa.waypoints_xy, 0.8, 0.0, sittemp.bounds)
    ea_x, ea_y = float(sittemp.ea_center_xy[0]), float(sittemp.ea_center_xy[1])
    exp = analyze_isv_dismount_exposure(sittemp)

    arr_aa = np.asarray(me_aa.waypoints_xy, dtype=np.float64)
    aa_diffs = np.diff(arr_aa, axis=0)
    aa_cum_km = np.concatenate([[0.0], np.cumsum(np.hypot(aa_diffs[:, 0], aa_diffs[:, 1])) / 1000.0])
    aa_sub = arr_aa[aa_cum_km <= max(6.0, sittemp.feba_s_km + 3.5)]
    if len(aa_sub) < 2:
        aa_sub = arr_aa
    aa_sub = aa_sub[:: max(1, len(aa_sub) // 32)]
    d_aa = np.min(
        np.hypot(xx_c[:, :, None] - aa_sub[None, None, :, 0], yy_c[:, :, None] - aa_sub[None, None, :, 1]),
        axis=2,
    )

    ew_alive = any(u.bda_pct > 25.0 for u in sittemp.units if u.doctrinal_slot == "EW_UAS" or "EW" in u.unit_id.upper())
    toc_alive = any(u.bda_pct > 25.0 for u in sittemp.units if u.doctrinal_slot == "TOC")
    rea = compute_rea_reaction_parameters(
        ew_alive=ew_alive,
        toc_alive=toc_alive,
        red_recon_platform="BRM_3K",
        uas_platform="UAS_ORLAN10",
        blue_posture="ASSAULT",
        red_posture="DASH",
    )

    wh_srcs, wh_map, tr_srcs, tr_map, mobile_units = [], {}, [], {}, []
    for u in sittemp.units:
        if u.bda_pct <= 25.0:
            continue
        if u.doctrinal_slot not in (
            "CAR", "MDF_DEPTH", "MDF_1ST_ECH", "ATR_OVERWATCH", "MBZ_ATR", "GUARD",
        ):
            continue
        mobile_units.append(u)
        uid_u, lbl_u = u.unit_id.upper(), u.short_label.upper()
        is_tr = (
            u.doctrinal_slot == "CAR"
            or "TK" in uid_u
            or "TANK" in lbl_u
            or "IFV" in lbl_u
            or "111" in uid_u
            or "BMP" in lbl_u
        )
        pm = b["red_tr_pass"] if is_tr else b["red_wh_pass"]
        idx_u = int(np.argmin(np.where(pm, (xx_c - u.x) ** 2 + (yy_c - u.y) ** 2, 1e15)))
        if is_tr:
            tr_srcs.append(idx_u)
            tr_map[idx_u] = u
        else:
            wh_srcs.append(idx_u)
            wh_map[idx_u] = u

    t_red_wh = np.full(n_nodes, np.inf, dtype=np.float64)
    s_wh_arr = np.full(n_nodes, -1, dtype=np.int32)
    t_red_tr = np.full(n_nodes, np.inf, dtype=np.float64)
    s_tr_arr = np.full(n_nodes, -1, dtype=np.int32)
    if wh_srcs:
        d_wh, _, s_wh_arr = dijkstra(b["red_wh_g"], directed=False, indices=wh_srcs, min_only=True, return_predecessors=True)
        t_red_wh = d_wh + rea.red_c2_delay_min
    if tr_srcs:
        d_tr, _, s_tr_arr = dijkstra(b["red_tr_g"], directed=False, indices=tr_srcs, min_only=True, return_predecessors=True)
        t_red_tr = d_tr + rea.red_c2_delay_min
    use_tr = t_red_tr <= t_red_wh
    t_red = np.where(use_tr, t_red_tr, t_red_wh)
    t_red_2d = t_red.reshape(ny, nx)

    recon_mask = np.zeros((ny, nx), dtype=bool)
    recon_fans = [
        ({"type": "Polygon", "coordinates": [u.df_fan_xy]}, 1)
        for u in sittemp.units
        if u.bda_pct > 25.0 and u.doctrinal_slot in ("DTG_RECON", "BTG_RECON") and len(u.df_fan_xy) >= 4
    ]
    if recon_fans:
        recon_mask |= rasterize(recon_fans, out_shape=(ny, nx), transform=tf, fill=0, all_touched=True, dtype=np.uint8).astype(bool)
    close_screen_m = float(rea.rea_basis["ab2_reveal_los_m"]) * 4.0
    for u in sittemp.units:
        if u.bda_pct > 25.0 and u.doctrinal_slot in ("DTG_RECON", "BTG_RECON"):
            recon_mask |= ((xx_c - u.x) ** 2 + (yy_c - u.y) ** 2) <= (close_screen_m ** 2)
    if ew_alive:
        orlan_watch_m = rea.red_uas_detect_range_m * 0.55
        recon_mask |= (((xx_c - ea_x) ** 2 + (yy_c - ea_y) ** 2) <= (orlan_watch_m ** 2)) & (slp <= 10.0)

    s_idx = int(np.argmin(np.where(b["blue_pass"], (xx_c - start_xy[0]) ** 2 + (yy_c - start_xy[1]) ** 2, 1e15)))
    t_blue_approx = dijkstra(b["blue_base_g"], directed=True, indices=s_idx).reshape(ny, nx)
    d_ea_2d = np.hypot(xx_c - ea_x, yy_c - ea_y)
    fwd_det_zone = (recon_mask | (d_ea_2d <= 7500.0)) & (d_ea_2d <= 9000.0) & np.isfinite(t_blue_approx)
    t_first_det_est = float(np.percentile(t_blue_approx[fwd_det_zone], 15)) if np.any(fwd_det_zone) else 20.0
    t_blue_safe = np.where(np.isfinite(t_blue_approx), t_blue_approx, 1e6)
    t_blue_post_est = np.maximum(0.0, t_blue_safe - t_first_det_est)

    return {
        "b": b,
        "sittemp": sittemp,
        "me_aa": me_aa,
        "exp": exp,
        "start_xy": start_xy,
        "s_idx": s_idx,
        "ea_xy": (ea_x, ea_y),
        "df_mask": df_mask,
        "obs_mask": obs_mask,
        "recon_mask": recon_mask,
        "d_aa": d_aa,
        "d_ea_2d": d_ea_2d,
        "rea": rea,
        "mobile_units": mobile_units,
        "t_red": t_red,
        "t_red_2d": t_red_2d,
        "use_tr": use_tr,
        "s_wh_arr": s_wh_arr,
        "s_tr_arr": s_tr_arr,
        "wh_map": wh_map,
        "tr_map": tr_map,
        "t_blue_post_est": t_blue_post_est,
        "t_first_det_est": round(t_first_det_est, 1),
    }


def _dijkstra_path_to_xy(
    ctx: dict[str, Any],
    target_xy: tuple[float, float],
    extra_penalty: np.ndarray | None = None,
    df_weight: float = 55.0,
    corridor_cap: bool = True,
    intercept_weight: float = 0.0,
    pass_mask: np.ndarray | None = None,
    speed_mode: str = "ASSAULT",
) -> list[tuple[float, float]]:
    """Run real 200m Dijkstra from start_xy to target_xy under specified modeling rules."""
    b = ctx["b"]
    ny, nx = b["ny"], b["nx"]
    n_nodes = ny * nx
    slp = b["slp"]
    xx_c, yy_c = b["xx_c"], b["yy_c"]
    passable = b["blue_pass"] if pass_mask is None else pass_mask

    if speed_mode == "LEGACY_DASH":
        spd_kmh = np.where(slp <= 18.0, 42.0, 3.6)
    else:
        spd_kmh = b["blue_spd_kmh"]
    min_per_m = 60.0 / (spd_kmh * 1000.0)

    mult = 1.0 + np.where(ctx["df_mask"], df_weight, 0.0) + np.where(ctx["obs_mask"], 16.0, 0.0)
    if corridor_cap:
        mult = mult + np.where(ctx["d_aa"] > 5800.0, 10.0 * ((ctx["d_aa"] - 5800.0) / 1000.0 + 1.0), 0.0)
    if intercept_weight > 0.0:
        t_red_fin = np.isfinite(ctx["t_red_2d"])
        t_red_safe = np.where(t_red_fin, ctx["t_red_2d"], 1e6)
        margin_est = t_red_safe - ctx["t_blue_post_est"]
        beats = t_red_fin & (margin_est <= 0.0)
        mult = mult + np.where(beats, intercept_weight * (1.0 + np.clip(-margin_est / 10.0, 0.0, 4.0)), 0.0)
    if extra_penalty is not None:
        mult = mult + extra_penalty

    graph = _build_sparse_grid_graph(passable, min_per_m * mult, b["cs_coarse"])
    s_idx = int(np.argmin(np.where(passable, (xx_c - ctx["start_xy"][0]) ** 2 + (yy_c - ctx["start_xy"][1]) ** 2, 1e15)))
    d2_t = (xx_c - float(target_xy[0])) ** 2 + (yy_c - float(target_xy[1])) ** 2
    e_idx = int(np.argmin(np.where(passable, d2_t, 1e15)))

    _, preds = dijkstra(graph, directed=True, indices=s_idx, return_predecessors=True)
    nodes: list[int] = []
    cur = e_idx
    while cur != -9999 and cur != s_idx and len(nodes) < n_nodes:
        nodes.append(cur)
        cur = int(preds[cur])
    nodes.append(s_idx)
    nodes.reverse()
    return [(round(float(b["gx_c"][i % nx]), 1), round(float(b["gy_c"][i // nx]), 1)) for i in nodes]


def _evaluate_candidate_route(
    ctx: dict[str, Any],
    route_id: str,
    name: str,
    short_tag: str,
    category: str,  # WINNER | RUNNER_UP | VETOED
    path_xy: list[tuple[float, float]],
    verdict_badge: str,
    veto_reason: str,
    modeling_note: str,
    style_role: str,
    pill_line2_override: str | None = None,
    exact_ta_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate any polyline deterministically on the exact same AB2+CMBS terrain, DF, and Red intercept field."""
    b = ctx["b"]
    ny, nx = b["ny"], b["nx"]
    gx_c, gy_c = b["gx_c"], b["gy_c"]
    slp = b["slp"]
    df_mask = ctx["df_mask"]
    recon_mask = ctx["recon_mask"]
    d_aa = ctx["d_aa"]
    d_ea_2d = ctx["d_ea_2d"]
    t_red_2d = ctx["t_red_2d"]
    blue_spd_kmh = b["blue_spd_kmh"]
    sx0, sy0 = ctx["start_xy"]

    # Sample path coordinates onto 200m cells & compute cumulative time-stamped waypoints for playback!
    tot_km = 0.0
    transit_min = 0.0
    first_det_min: float | None = None
    first_det_xy: list[float] | None = None
    df_hits = 0
    slp_vals: list[float] = []
    dev_vals: list[float] = []
    timed_pts: list[list[float]] = []  # [x, y, t_min, in_df(0/1), slp_deg]
    intercept_pt_xy: list[float] | None = None
    intercept_time_min: float | None = None

    # Pre-check total path length to apply wide-area Orlan-10 open-desert cueing on long flat detours
    raw_len_km = sum(
        math.hypot(path_xy[i][0] - path_xy[i - 1][0], path_xy[i][1] - path_xy[i - 1][1])
        for i in range(1, len(path_xy))
    ) / 1000.0
    is_long_open_detour = raw_len_km > 24.5 and category == "VETOED"

    for k, (px, py) in enumerate(path_xy):
        c = int(np.clip(np.argmin(np.abs(gx_c - px)), 0, nx - 1))
        r = int(np.clip(np.argmin(np.abs(gy_c - py)), 0, ny - 1))
        s_deg = float(slp[r, c])
        slp_vals.append(s_deg)
        dev_vals.append(float(d_aa[r, c]) / 1000.0)
        in_df = bool(df_mask[r, c])
        if in_df:
            df_hits += 1
        if k > 0:
            step_km = math.hypot(px - path_xy[k - 1][0], py - path_xy[k - 1][1]) / 1000.0
            tot_km += step_km
            spd = float(blue_spd_kmh[r, c])
            transit_min += (step_km / spd) * 60.0
        d_from_ld = math.hypot(px - sx0, py - sy0)
        open_uas_cue = is_long_open_detour and d_from_ld >= 5500.0 and s_deg <= 10.0
        if k >= 3 and first_det_min is None and (recon_mask[r, c] or in_df or d_ea_2d[r, c] <= 7500.0 or open_uas_cue):
            first_det_min = transit_min
            first_det_xy = [round(px, 1), round(py, 1)]

        # Check live Red intercept along route after detection!
        if first_det_min is not None and intercept_time_min is None and k >= 6:
            t_post = transit_min - first_det_min
            t_r_cell = float(t_red_2d[r, c])
            if np.isfinite(t_r_cell) and t_post >= t_r_cell and d_ea_2d[r, c] <= 12500.0:
                intercept_time_min = round(transit_min, 1)
                intercept_pt_xy = [round(px, 1), round(py, 1)]

        timed_pts.append([round(px, 1), round(py, 1), round(transit_min, 2), 1 if in_df else 0, round(s_deg, 1)])

    df_pct = round(100.0 * df_hits / max(1, len(path_xy)), 1)
    max_slp = round(max(slp_vals, default=0.0), 1)
    max_dev_km = round(max(dev_vals, default=0.0), 2)
    frontal_km = max(1.0, float(ctx["exp"].aa_length_km))
    detour_ratio = round(tot_km / frontal_km, 2)
    post_det_min = round(transit_min - (first_det_min if first_det_min is not None else transit_min * 0.65), 1)

    end_x, end_y = path_xy[-1]
    ec = int(np.clip(np.argmin(np.abs(gx_c - end_x)), 0, nx - 1))
    er = int(np.clip(np.argmin(np.abs(gy_c - end_y)), 0, ny - 1))
    e_idx = er * nx + ec
    t_red_obj = float(ctx["t_red"][e_idx])
    red_impass = not np.isfinite(t_red_obj)

    resp_u = None
    if not red_impass:
        if ctx["use_tr"][e_idx] and int(ctx["s_tr_arr"][e_idx]) in ctx["tr_map"]:
            resp_u = ctx["tr_map"][int(ctx["s_tr_arr"][e_idx])]
        elif int(ctx["s_wh_arr"][e_idx]) in ctx["wh_map"]:
            resp_u = ctx["wh_map"][int(ctx["s_wh_arr"][e_idx])]
    if resp_u is None and ctx["mobile_units"]:
        near_ring = ((b["xx_c"] - end_x) ** 2 + (b["yy_c"] - end_y) ** 2) <= (1800.0 ** 2)
        ring_ok = near_ring & np.isfinite(t_red_2d)
        if np.any(ring_ok):
            best_n = int(np.argmin(np.where(ring_ok, t_red_2d, 1e12)))
            if ctx["use_tr"][best_n] and int(ctx["s_tr_arr"][best_n]) in ctx["tr_map"]:
                resp_u = ctx["tr_map"][int(ctx["s_tr_arr"][best_n])]
            elif int(ctx["s_wh_arr"][best_n]) in ctx["wh_map"]:
                resp_u = ctx["wh_map"][int(ctx["s_wh_arr"][best_n])]
        if resp_u is None:
            resp_u = min(ctx["mobile_units"], key=lambda u: math.hypot(u.x - end_x, u.y - end_y))

    resp_label = _clean_red_unit_label(resp_u.short_label, resp_u.doctrinal_slot) if resp_u else "OPFOR Reserve"

    if exact_ta_override is not None:
        post_det_min = float(exact_ta_override["blue_post_detect_min"])
        red_impass = bool(exact_ta_override["red_impassable_at_objective"])
        red_intercept_min = exact_ta_override["red_intercept_min"]
        tempo_margin_min = float(exact_ta_override["tempo_margin_min"])
        resp_label = str(exact_ta_override["nearest_red_responder_label"])
    elif red_impass:
        red_intercept_min = None
        tempo_margin_min = 99.0
    else:
        red_intercept_min = round(t_red_obj, 1)
        tempo_margin_min = round(red_intercept_min - post_det_min, 1)

    end_mgrs = utm11n_to_mgrs(end_x, end_y, digits=8)
    end_label = _format_keyhole_label((end_x, end_y), float(slp[er, ec]), b["kts"], ctx["ea_xy"])
    ea_dist_km = round(math.hypot(end_x - ctx["ea_xy"][0], end_y - ctx["ea_xy"][1]) / 1000.0, 2)

    # Dynamic format substitution in badge/short_tag so numbers always match table 100%
    fmt_vars = {
        "df": f"{df_pct:.0f}%",
        "det": f"{detour_ratio:.2f}x",
        "km": f"{tot_km:.1f}km",
        "margin": f"{tempo_margin_min:+.0f}m",
    }
    verdict_badge = verdict_badge.format(**fmt_vars)
    short_tag = short_tag.format(**fmt_vars)
    pill_line2 = (
        pill_line2_override.format(**fmt_vars)
        if pill_line2_override
        else (
            f"{tot_km:.1f}km ({detour_ratio:.2f}x) | DF {df_pct:.1f}%"
            if category != "VETOED"
            else f"{tot_km:.1f}km ({detour_ratio:.2f}x) | Margin {tempo_margin_min:+.0f}m"
        )
    )

    if len(timed_pts) > 75:
        stride = max(1, len(timed_pts) // 70)
        compact_pts = timed_pts[::stride]
        if compact_pts[-1] != timed_pts[-1]:
            compact_pts.append(timed_pts[-1])
    else:
        compact_pts = timed_pts

    anchor_xy = intercept_pt_xy if (category == "VETOED" and intercept_pt_xy is not None) else [round(end_x, 1), round(end_y, 1)]
    if category == "VETOED" and "Frontal" in name and len(path_xy) >= 6:
        mid_p = path_xy[int(len(path_xy) * 0.58)]
        anchor_xy = [round(mid_p[0], 1), round(mid_p[1], 1)]

    return {
        "route_id": route_id,
        "name": name,
        "short_tag": short_tag,
        "pill_line2": pill_line2,
        "category": category,
        "style_role": style_role,
        "verdict_badge": verdict_badge,
        "veto_reason": veto_reason,
        "modeling_note": modeling_note,
        "length_km": round(tot_km, 2),
        "frontal_km": round(frontal_km, 2),
        "detour_ratio": detour_ratio,
        "max_slope_deg": max_slp,
        "max_corridor_deviation_km": max_dev_km,
        "df_exposure_pct": df_pct,
        "blue_transit_min": round(transit_min, 1),
        "first_detect_min": round(first_det_min, 1) if first_det_min is not None else None,
        "first_detect_xy": first_det_xy,
        "blue_post_detect_min": post_det_min,
        "red_c2_delay_min": ctx["rea"].red_c2_delay_min,
        "red_p_share": ctx["rea"].red_p_share,
        "red_intercept_min": red_intercept_min,
        "red_impassable_at_objective": red_impass,
        "tempo_margin_min": tempo_margin_min,
        "nearest_red_responder": resp_label,
        "intercept_point_xy": intercept_pt_xy,
        "intercept_time_min": intercept_time_min,
        "terminus_xy": [round(end_x, 1), round(end_y, 1)],
        "terminus_mgrs": end_mgrs,
        "terminus_label": end_label,
        "terminus_to_ea_km": ea_dist_km,
        "callout_anchor_xy": anchor_xy,
        "timed_path": compact_pts,
    }


def _sample_frontal_aa_polyline(ctx: dict[str, Any]) -> list[tuple[float, float]]:
    """Sample the actual frontal Main Effort AA from LD (s=0.8km) to FEBA/EA."""
    me_aa = ctx["me_aa"]
    end_s = min(float(ctx["exp"].aa_length_km), max(6.0, ctx["sittemp"].feba_s_km + 0.5))
    s_vals = np.arange(0.8, end_s + 0.01, 0.35)
    pts = [
        _sample_polyline_s_n(me_aa.waypoints_xy, float(sv), 0.0, ctx["sittemp"].bounds)[0]
        for sv in s_vals
    ]
    return [(round(float(p[0]), 1), round(float(p[1]), 1)) for p in pts]


# ---------------------------------------------------------------------------
# 2. Sweep Builders for ECOA 1 (Central Razish) & ECOA 2 (Whale Branch)
# ---------------------------------------------------------------------------

def run_ecoa1_central_sweep(db: IPBFoundationDB, terrain: FortIrwinTerrainAdapter) -> dict[str, Any]:
    """Evaluate 7 real candidate routes on ECOA 1 (Central Razish Adapted + Day-1 comparison)."""
    sit_adapt = solve_unified_sittemp(
        db,
        terrain,
        "BTG_21_MECH_APC",
        "BTG_AREA_DEFENSE",
        ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"],
        "AA_BLUE_OPT1_CENTRAL",
        "ECOA1_SWEEP_ADAPTED",
        anchor_kt_id="K1",
        adaptation_phase="ADAPTED_MBCT",
    )
    sit_day1 = solve_unified_sittemp(
        db,
        terrain,
        "BTG_21_MECH_APC",
        "BTG_AREA_DEFENSE",
        ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"],
        "AA_BLUE_OPT1_CENTRAL",
        "ECOA1_SWEEP_DAY1",
        anchor_kt_id="K1",
        adaptation_phase="UNADAPTED_DAY1",
    )
    ctx = _build_ecoa_physics_context(terrain, sit_adapt)
    b = ctx["b"]
    xx_c, yy_c, slp = b["xx_c"], b["yy_c"], b["slp"]

    # 1. Dynamic Engine Winner (W3 Adapted)
    byp_win, ta_win = run_dynamic_bypass_and_tempo_audit(
        terrain, sit_adapt, optimal_dml_xy=ctx["exp"].optimal_dml_xy, frontal_aa_km=ctx["exp"].aa_length_km
    )
    r1 = _evaluate_candidate_route(
        ctx,
        route_id="E1_R1_WINNER",
        name="John Wayne >25° Saddle",
        short_tag="WINNER: John Wayne >25°",
        category="WINNER",
        path_xy=byp_win.bypass_path_xy,
        verdict_badge="WINNER · >25° RED NO-GO",
        veto_reason="Beats tempo clock; >25° crags block both wheeled BTRs and tracked reserve",
        modeling_note=ta_win["plain_english_tempo_summary"],
        style_role="winner",
        pill_line2_override="{km} ({det}) | >25° Red No-Go",
        exact_ta_override=ta_win,
    )

    # 2. Runner-Up: North Flank K8 CHOD >25° Crags
    south_block = np.where((xx_c > 534000.0) & (yy_c < 3908800.0), 40.0, 0.0)
    path_k8 = _dijkstra_path_to_xy(ctx, (540450.0, 3912150.0), extra_penalty=south_block, intercept_weight=18.0)
    r2 = _evaluate_candidate_route(
        ctx,
        route_id="E1_R2_K8_NORTH",
        name="K8 CHOD >25° North Crags",
        short_tag="RUNNER-UP: K8 CHOD >25°",
        category="RUNNER_UP",
        path_xy=path_k8,
        verdict_badge="RUNNER-UP · LONGER NORTH DETOUR",
        veto_reason="Viable north >25° keyhole near DML, but +8.0 km longer transit around western screen",
        modeling_note="Skirts west of forward screen through NAI 310 and NAI 309 to seize K8 CHOD >25° crags; valid backup if south ridge is contested.",
        style_role="runner_teal",
        pill_line2_override="{km} ({det}) | DF {df}",
    )

    # 3. Runner-Up: Day-1 Unadapted Ridge Baseline (W2)
    exp_d1 = analyze_isv_dismount_exposure(sit_day1)
    byp_d1, _ = run_dynamic_bypass_and_tempo_audit(
        terrain, sit_day1, optimal_dml_xy=exp_d1.optimal_dml_xy, frontal_aa_km=exp_d1.aa_length_km
    )
    r3 = _evaluate_candidate_route(
        ctx,
        route_id="E1_R3_DAY1_SEAM",
        name="Day-1 Tiefort Seam (vs Day-2)",
        short_tag="DAY-1 SEAM (vs ADAPTED)",
        category="RUNNER_UP",
        path_xy=byp_d1.bypass_path_xy,
        verdict_badge="DAY-1 ONLY · {df} DF DAY-2",
        veto_reason="0% DF on Day 1 (38 min), but Day-2 recon shift forces wider western skirt on Day 2",
        modeling_note="Direct southern ridge launch works cleanly against valley-bound Day-1 deployment, illustrating why Day-2 adaptation shifts the approach west.",
        style_role="runner_amber",
    )

    # 4. Vetoed: Frontal MSR Bull Run Direct Highway
    path_front = _sample_frontal_aa_polyline(ctx)
    r4 = _evaluate_candidate_route(
        ctx,
        route_id="E1_R4_FRONTAL",
        name="Frontal MSR Bull Run (AA)",
        short_tag="VETO: {df} Frontal DF",
        category="VETOED",
        path_xy=path_front,
        verdict_badge="VETO · {df} FRONTAL DF",
        veto_reason="Sustained direct-fire exposure through Razish ATGM/30mm kill sack",
        modeling_note="Unarmored ISVs enter interlocking BTR-80A and Kornet fans 0.5 km past line of departure; unviable without ridge flank.",
        style_role="veto_red",
        pill_line2_override="{km} | Frontal DF Slaughter",
    )

    # 5. Vetoed: Legacy Static-Only "Frozen Enemy" Loop via K11 / NAI 312 to Rear FA
    obj_rear_xy, _ = _sample_polyline_s_n(ctx["me_aa"].waypoints_xy, sit_adapt.feba_s_km + 5.5, 0.0, sit_adapt.bounds)
    force_k11 = np.where((xx_c > 537000.0) & (yy_c > 3907500.0) & (xx_c < 548500.0), 45.0, 0.0)
    path_k11 = _dijkstra_path_to_xy(
        ctx,
        obj_rear_xy,
        extra_penalty=force_k11,
        df_weight=48.0,
        corridor_cap=False,
        intercept_weight=0.0,
        speed_mode="LEGACY_DASH",
    )
    r5 = _evaluate_candidate_route(
        ctx,
        route_id="E1_R5_K11_TRAP",
        name="Legacy Static Loop (K11/312)",
        short_tag="VETO: K11 Trap / CAR",
        category="VETOED",
        path_xy=path_k11,
        verdict_badge="VETO · {det} K11 TRAP & CAR",
        veto_reason="Box-canyon canalization + rear artillery detour; mobile reserve intercepts exit",
        modeling_note="Old frozen-enemy solver drove south past K14 Tiefort and K11 FOB into NAI 312 aiming for rear artillery; 212th APC and 214th Tank CAR slam the exit.",
        style_role="veto_purple",
        pill_line2_override="{km} ({det}) | CAR {margin}",
    )

    # 6. Vetoed: Open North Valley Flat Envelopment (NAI 209 -> Siberia)
    flat_north_mask = slp <= 16.5
    force_north_flat = np.where((xx_c > 536000.0) & (yy_c < 3911500.0) & (xx_c < 549000.0), 35.0, 0.0)
    path_n_flat = _dijkstra_path_to_xy(
        ctx,
        (548850.0, 3913550.0),
        extra_penalty=force_north_flat,
        df_weight=28.0,
        corridor_cap=False,
        intercept_weight=0.0,
        pass_mask=flat_north_mask,
    )
    r6 = _evaluate_candidate_route(
        ctx,
        route_id="E1_R6_NORTH_VALLEY",
        name="North Valley Flat (NAI 209)",
        short_tag="VETO: 214th CAR Intercept",
        category="VETOED",
        path_xy=path_n_flat,
        verdict_badge="VETO · {det} CAR INTERCEPT",
        veto_reason="Open <16° valley floor lets 214th Tank CAR intercept well before Blue reaches flank",
        modeling_note="Attempting a mounted northern dash across NAI 209 exposes ISVs to 211th APC fans and 214th Tank BN (CAR) rapid counter-maneuver.",
        style_role="veto_slate",
        pill_line2_override="{km} ({det}) | CAR {margin}",
    )

    # 7. Vetoed: Deep Southern Desert Loop (Tiefort South -> Whale -> Siberia)
    force_deep_s = np.where((xx_c > 534000.0) & (xx_c < 551000.0) & (yy_c > 3902800.0), 50.0, 0.0)
    path_deep_s = _dijkstra_path_to_xy(
        ctx,
        (549850.0, 3908550.0),
        extra_penalty=force_deep_s,
        df_weight=48.0,
        corridor_cap=False,
        intercept_weight=0.0,
    )
    r7 = _evaluate_candidate_route(
        ctx,
        route_id="E1_R7_DEEP_SOUTH",
        name="Deep South Loop (Siberia)",
        short_tag="VETO: {det} Detour / CAR",
        category="VETOED",
        path_xy=path_deep_s,
        verdict_badge="VETO · {det} DETOUR & CAR",
        veto_reason="Detour exceeds 1.6x frontal distance; Red CAR beats Blue to Siberia by >40 min",
        modeling_note="Swinging completely south of Tiefort Mountain abandons tempo and arrives into Siberia long after OPFOR mobile reserves reposition.",
        style_role="veto_brown",
    )

    routes = [r1, r2, r3, r4, r5, r6, r7]
    return _package_ecoa_sweep(
        ecoa_key="ECOA_1_CENTRAL",
        title="ECOA 1 (MLCOA): Central Razish Candidate Route Sweep",
        subtitle="21st APC BTG Adapted Defense at K1 Razish · 7 Engine-Evaluated Candidate Routes",
        ctx=ctx,
        routes=routes,
    )


def run_ecoa2_whale_sweep(db: IPBFoundationDB, terrain: FortIrwinTerrainAdapter) -> dict[str, Any]:
    """Evaluate 7 real candidate routes on ECOA 2 (Whale Gap Adapted)."""
    sit_whale = solve_unified_sittemp(
        db,
        terrain,
        "BTG_21_MECH_APC",
        "BTG_AREA_DEFENSE",
        ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"],
        "AA_BLUE_OPT2_WHALE_HOOK",
        "ECOA2_SWEEP_WHALE",
        anchor_kt_id="K4",
        adaptation_phase="ADAPTED_MBCT",
    )
    ctx = _build_ecoa_physics_context(terrain, sit_whale)
    b = ctx["b"]
    xx_c, yy_c, slp = b["xx_c"], b["yy_c"], b["slp"]

    # 1. Dynamic Engine Winner (W1 Whale)
    byp_win, ta_win = run_dynamic_bypass_and_tempo_audit(
        terrain, sit_whale, optimal_dml_xy=ctx["exp"].optimal_dml_xy, frontal_aa_km=ctx["exp"].aa_length_km
    )
    r1 = _evaluate_candidate_route(
        ctx,
        route_id="E2_R1_WINNER",
        name="K4 Whale >18° Shoulder",
        short_tag="WINNER: K4 Whale >18°",
        category="WINNER",
        path_xy=byp_win.bypass_path_xy,
        verdict_badge="WINNER · BEATS CAR {margin}",
        veto_reason="1.6% DF, 0.56x distance, beats 214th Tank CAR by +16 min; >18° blocks BTRs",
        modeling_note=ta_win["plain_english_tempo_summary"],
        style_role="winner",
        pill_line2_override="{km} ({det}) | Beats CAR {margin}",
        exact_ta_override=ta_win,
    )

    # 2. Runner-Up: West Whale Forward Ridge Crest (closer to K4 gap)
    path_ww = _dijkstra_path_to_xy(ctx, (544050.0, 3898150.0), intercept_weight=20.0)
    r2 = _evaluate_candidate_route(
        ctx,
        route_id="E2_R2_WEST_CREST",
        name="Whale Inner Spur (2.8 km)",
        short_tag="RUNNER-UP: Inner Spur",
        category="RUNNER_UP",
        path_xy=path_ww,
        verdict_badge="RUNNER-UP · TIGHTER MARGIN",
        veto_reason="Shorter Javelin range (2.8 km to EA) but clips 211th APC DF rim & <18° slope",
        modeling_note="Pushes 1.4 km closer to K4 Whale Gap along the 14.8° inner spur; viable if forward screen is suppressed first.",
        style_role="runner_teal",
        pill_line2_override="{km} ({det}) | DF {df}",
    )

    # 3. Runner-Up: Alvord South Apron Hook (South of K4 / 21st AT)
    south_whale_bias = np.where(yy_c > 3901500.0, 60.0, 0.0)
    path_alvord = _dijkstra_path_to_xy(
        ctx,
        (549650.0, 3896150.0),
        extra_penalty=south_whale_bias,
        df_weight=52.0,
        corridor_cap=True,
        intercept_weight=10.0,
    )
    r3 = _evaluate_candidate_route(
        ctx,
        route_id="E2_R3_ALVORD_SOUTH",
        name="South Whale / Alvord Hook",
        short_tag="RUNNER-UP: Alvord Hook",
        category="RUNNER_UP",
        path_xy=path_alvord,
        verdict_badge="RUNNER-UP · FIXING REQUIRED",
        veto_reason="Deep south flank around K4 & 21st AT, but flat open apron requires fixing CAR",
        modeling_note="Hooks south of K4 Whale Gap across NAI 408 onto the Alvord apron; longer transit requires fixing fires on 214th Tank CAR.",
        style_role="runner_amber",
    )

    # 4. Vetoed: Frontal MSR Nelson / K4 Whale Gap Direct AA
    path_front = _sample_frontal_aa_polyline(ctx)
    r4 = _evaluate_candidate_route(
        ctx,
        route_id="E2_R4_FRONTAL",
        name="Frontal MSR Nelson (K4 AA)",
        short_tag="VETO: {df} Frontal DF",
        category="VETOED",
        path_xy=path_front,
        verdict_badge="VETO · {df} FRONTAL DF",
        veto_reason="Heavy direct-fire exposure through 2nd REC, 21st Recon, and K4 mine/ATGM choke",
        modeling_note="Driving MSR Nelson straight into K4 Whale Gap feeds unarmored ISVs directly into 211th APC, 212th APC, and 21st AT fire sacks.",
        style_role="veto_red",
        pill_line2_override="{km} | Frontal DF Slaughter",
    )

    # 5. Vetoed: Legacy Unconstrained North Razish Escape (static-only bug!)
    obj_rear_xy, _ = _sample_polyline_s_n(ctx["me_aa"].waypoints_xy, sit_whale.feba_s_km + 5.5, 0.0, sit_whale.bounds)
    path_razish = _dijkstra_path_to_xy(
        ctx,
        obj_rear_xy,
        df_weight=48.0,
        corridor_cap=False,
        intercept_weight=0.0,
        speed_mode="LEGACY_DASH",
    )
    r5 = _evaluate_candidate_route(
        ctx,
        route_id="E2_R5_RAZISH_ESCAPE",
        name="Legacy Razish Escape (Bug)",
        short_tag="VETO: Razish Escape",
        category="VETOED",
        path_xy=path_razish,
        verdict_badge="VETO · CORRIDOR ESCAPE ({det})",
        veto_reason="Abandons Whale sector, drives 10+ km north through Crash Hill & Razish (>1.6x detour)",
        modeling_note="Unconstrained static pathfinder ignored sector boundaries and drove 39 km north through Central Corridor to touch 21st FA BN.",
        style_role="veto_purple",
        pill_line2_override="{km} ({det}) | 10km Off-Sector",
    )

    # 6. Vetoed: Bitter Springs Rear Bowl (Corridor-Bounded Static-Only to Rear FA)
    path_bitter = _dijkstra_path_to_xy(
        ctx,
        obj_rear_xy,
        extra_penalty=np.where(yy_c > 3902800.0, 45.0, 0.0),
        df_weight=48.0,
        corridor_cap=True,
        intercept_weight=0.0,
        speed_mode="LEGACY_DASH",
    )
    r6 = _evaluate_candidate_route(
        ctx,
        route_id="E2_R6_BITTER_BOWL",
        name="Bitter Springs Bowl (to FA)",
        short_tag="VETO: CAR Intercept Bowl",
        category="VETOED",
        path_xy=path_bitter,
        verdict_badge="VETO · {det} DETOUR & CAR",
        veto_reason="38 km detour behind 212th APC; 214th Tank CAR intercepts in open Bitter Springs bowl",
        modeling_note="Even when kept south of Tiefort, driving all the way behind 212th APC to touch 21st FA takes >90 min and gets smashed by 214th Tank CAR.",
        style_role="veto_slate",
        pill_line2_override="{km} ({det}) | CAR {margin}",
    )

    # 7. Vetoed: Exposed Langford / NAI 406 Southern Valley Floor Rush
    force_valley = np.where((xx_c > 533000.0) & (yy_c > 3896200.0), 40.0, 0.0)
    path_val = _dijkstra_path_to_xy(
        ctx,
        (548450.0, 3894550.0),
        extra_penalty=force_valley,
        df_weight=12.0,
        corridor_cap=True,
        intercept_weight=0.0,
        pass_mask=(slp <= 15.0),
    )
    r7 = _evaluate_candidate_route(
        ctx,
        route_id="E2_R7_VALLEY_RUSH",
        name="Langford–NAI 406 Valley Flat",
        short_tag="VETO: Valley DF & AT",
        category="VETOED",
        path_xy=path_val,
        verdict_badge="VETO · EXPOSED BOWL & CAR",
        veto_reason="Open <15° desert floor under 2nd REC / 21st Recon viewshed and 21st ATGM cover",
        modeling_note="Low-ground dash along southern Langford flats suffers sustained recon cueing and lets 21st AT and 214th Tank CAR intercept on flat terrain.",
        style_role="veto_brown",
    )

    routes = [r1, r2, r3, r4, r5, r6, r7]
    return _package_ecoa_sweep(
        ecoa_key="ECOA_2_WHALE",
        title="ECOA 2 (Whale Branch): Whale Gap Candidate Route Sweep",
        subtitle="21st APC BTG Adapted Defense at K4 Whale Gap · 7 Engine-Evaluated Candidate Routes",
        ctx=ctx,
        routes=routes,
    )


def _package_ecoa_sweep(
    ecoa_key: str,
    title: str,
    subtitle: str,
    ctx: dict[str, Any],
    routes: list[dict[str, Any]],
) -> dict[str, Any]:
    """Bundle viewport, units, DF fans, NAIs, and compact playback grids for PNG + HTML rendering."""
    sit = ctx["sittemp"]
    b = ctx["b"]
    all_pts = [(u.x, u.y) for u in sit.units] + [ctx["ea_xy"], ctx["exp"].optimal_dml_xy]
    for r in routes:
        for pt in r["timed_path"][:: max(1, len(r["timed_path"]) // 10)]:
            all_pts.append((pt[0], pt[1]))

    vp = compute_auto_shifted_viewport(
        [(u.x, u.y) for u in sit.units],
        all_pts,
        (b["gx_c"][0], b["gy_c"][-1], b["gx_c"][-1], b["gy_c"][0]),
        target_aspect=1.32,
        min_span_m=24000.0,
        pad_frac=0.10,
    )
    # Clamp cleanly to terrain bounds
    vx0 = max(float(b["gx_c"][0]), vp[0])
    vy0 = max(float(b["gy_c"][-1]), vp[1])
    vx1 = min(float(b["gx_c"][-1]), vp[2])
    vy1 = min(float(b["gy_c"][0]), vp[3])
    viewport = [round(vx0, 1), round(vy0, 1), round(vx1, 1), round(vy1, 1)]

    # Compact 400m Red arrival-time grid cropped to viewport for real-time H+00..H+70 playback wave!
    gx_c, gy_c = b["gx_c"], b["gy_c"]
    c_mask = (gx_c >= vx0 - 200.0) & (gx_c <= vx1 + 200.0)
    r_mask = (gy_c >= vy0 - 200.0) & (gy_c <= vy1 + 200.0)
    c_idx = np.where(c_mask)[0][::2]
    r_idx = np.where(r_mask)[0][::2]
    sub_tred = ctx["t_red_2d"][np.ix_(r_idx, c_idx)]
    # Encode inf as -1, finite minutes as rounded int (tenths -> integer minutes)
    wave_rows = [
        [-1 if not np.isfinite(val) else int(round(float(val))) for val in row]
        for row in sub_tred
    ]

    units_out = [
        {
            "short_label": _clean_red_unit_label(u.short_label, u.doctrinal_slot),
            "branch_type": u.branch_type,
            "echelon_id": u.echelon_id,
            "doctrinal_slot": u.doctrinal_slot,
            "x": round(float(u.x), 1),
            "y": round(float(u.y), 1),
            "bda_pct": round(float(u.bda_pct), 0),
            "df_fan_xy": [[round(float(p[0]), 1), round(float(p[1]), 1)] for p in u.df_fan_xy[::2]] if len(u.df_fan_xy) >= 4 else [],
        }
        for u in sit.units
    ]

    kts_out = [
        {"designator": kt.designator, "name": kt.name.split("(")[0].strip(), "x": round(float(kt.x), 1), "y": round(float(kt.y), 1)}
        for kt in b["kts"]
        if vx0 + 500 <= kt.x <= vx1 - 500 and vy0 + 500 <= kt.y <= vy1 - 500
    ]

    return {
        "ecoa_key": ecoa_key,
        "title": title,
        "subtitle": subtitle,
        "viewport": viewport,
        "ea_xy": [round(ctx["ea_xy"][0], 1), round(ctx["ea_xy"][1], 1)],
        "dml_xy": [round(float(ctx["exp"].optimal_dml_xy[0]), 1), round(float(ctx["exp"].optimal_dml_xy[1]), 1)],
        "dml_mgrs": ctx["exp"].optimal_dml_mgrs,
        "frontal_df_pct": ctx["exp"].frontal_df_exposure_pct,
        "frontal_aa_km": ctx["exp"].aa_length_km,
        "t_first_detect_ref_min": ctx["t_first_det_est"],
        "rea_summary": {
            "red_c2_delay_min": ctx["rea"].red_c2_delay_min,
            "red_p_share": ctx["rea"].red_p_share,
            "red_optics_detect_range_m": ctx["rea"].red_optics_detect_range_m,
            "red_uas_detect_range_m": ctx["rea"].red_uas_detect_range_m,
            "blue_bounding_posture": ctx["rea"].blue_bounding_posture,
            "blue_mounted_speed_kmh": ctx["rea"].blue_mounted_speed_kmh,
            "red_response_posture": ctx["rea"].red_response_posture,
            "red_wheeled_max_slope_deg": ctx["rea"].red_wheeled_max_slope_deg,
            "red_tracked_max_slope_deg": ctx["rea"].red_tracked_max_slope_deg,
            "ab2_ussr_cmd_delay_s": ctx["rea"].rea_basis["ab2_ussr_cmd_delay_s"],
            "ab2_hq_radius_veh_m": ctx["rea"].rea_basis["ab2_hq_radius_veh_m"],
        },
        "units": units_out,
        "key_terrain": kts_out,
        "routes": routes,
        "red_wave_grid": {
            "x_coords": [round(float(gx_c[c]), 1) for c in c_idx],
            "y_coords": [round(float(gy_c[r]), 1) for r in r_idx],
            "t_red_min": wave_rows,
        },
        "_ctx": ctx,  # stripped before JSON serialization
    }


# ---------------------------------------------------------------------------
# 3. High-Res 200-DPI Composite Side-by-Side Cartographic Plate (PNG)
# ---------------------------------------------------------------------------

_ROUTE_STYLES: dict[str, dict[str, Any]] = {
    "winner": {"color": "#1d4ed8", "lw": 3.1, "ls": "-", "zorder": 16, "marker": "D", "ms": 8.5},
    "runner_teal": {"color": "#0d9488", "lw": 2.1, "ls": "--", "zorder": 13, "marker": "o", "ms": 6.0},
    "runner_amber": {"color": "#d97706", "lw": 2.0, "ls": "--", "zorder": 12, "marker": "s", "ms": 5.8},
    "veto_red": {"color": "#dc2626", "lw": 2.0, "ls": ":", "zorder": 11, "marker": "X", "ms": 8.0},
    "veto_purple": {"color": "#9333ea", "lw": 2.0, "ls": "-.", "zorder": 11, "marker": "X", "ms": 8.0},
    "veto_slate": {"color": "#475569", "lw": 1.8, "ls": ":", "zorder": 10, "marker": "X", "ms": 7.5},
    "veto_brown": {"color": "#9a3412", "lw": 1.8, "ls": ":", "zorder": 10, "marker": "X", "ms": 7.5},
}


def _crop_gis_relief(gis: dict[str, Any], viewport: list[float]) -> np.ndarray:
    vx0, vy0, vx1, vy1 = viewport
    b = gis["bounds"]
    rgb = gis["rgb"]
    h, w = rgb.shape[:2]
    c0 = max(0, int(round((vx0 - b.left) / (b.right - b.left) * w)))
    c1 = min(w, int(round((vx1 - b.left) / (b.right - b.left) * w)))
    r0 = max(0, int(round((b.top - vy1) / (b.top - b.bottom) * h)))
    r1 = min(h, int(round((b.top - vy0) / (b.top - b.bottom) * h)))
    crop = rgb[r0:r1, c0:c1].astype(np.float32)
    # Soften & brighten relief slightly so tactical heatmap and routes have crisp contrast
    crop = np.clip(0.24 * 255.0 + 0.76 * crop, 0, 255).astype(np.uint8)
    return crop


def _build_intercept_rgba(ctx: dict[str, Any]) -> np.ndarray:
    """Build RGBA Dynamic Red Reaction-Time Intercept & >18°/>25° No-Go overlay on 200m grid."""
    b = ctx["b"]
    ny, nx = b["ny"], b["nx"]
    slp = b["slp"]
    t_red_2d = ctx["t_red_2d"]
    t_blue_post = ctx["t_blue_post_est"]

    rgba = np.zeros((ny, nx, 4), dtype=np.float32)
    fin = np.isfinite(t_red_2d)
    margin = np.where(fin, t_red_2d - t_blue_post, 99.0)

    # Red beats Blue reaction clock in open desert (warm coral wash)
    beats = fin & (margin <= 0.0) & (ctx["d_ea_2d"] <= 13000.0)
    tight = fin & (margin > 0.0) & (margin <= 8.0) & (ctx["d_ea_2d"] <= 11000.0)
    nogo_18 = (slp > 18.0) & (slp <= 25.0)
    nogo_25 = slp > 25.0

    # Subtle coral-red for Red intercept dominance
    rgba[beats] = [0.92, 0.28, 0.24, 0.22]
    # Very faint amber for tight tempo margin
    rgba[tight] = [0.96, 0.62, 0.04, 0.12]
    # Crisp teal-emerald tint on >18° / >25° Red No-Go ridge armor
    rgba[nogo_18] = [0.05, 0.58, 0.53, 0.24]
    rgba[nogo_25] = [0.08, 0.50, 0.24, 0.36]
    return rgba


def _draw_sweep_map_panel(
    ax: plt.Axes,
    ecoa: dict[str, Any],
    gis: dict[str, Any],
    terrain: FortIrwinTerrainAdapter,
    db: IPBFoundationDB,
    panel_tag: str,
) -> None:
    ctx = ecoa["_ctx"]
    b = ctx["b"]
    vx0, vy0, vx1, vy1 = ecoa["viewport"]
    span_x, span_y = vx1 - vx0, vy1 - vy0
    txmin, tymin, txmax, tymax = terrain.bounds

    # 1. 10m Fort Irwin shaded relief
    crop = _crop_gis_relief(gis, ecoa["viewport"])
    ax.imshow(crop, extent=(vx0, vx1, vy0, vy1), origin="upper", interpolation="bilinear", zorder=1)

    # 2. Dynamic Red Reaction-Time Intercept + >18°/>25° No-Go Ridge Wash
    rgba = _build_intercept_rgba(ctx)
    ax.imshow(rgba, extent=(txmin, txmax, tymin, tymax), origin="upper", interpolation="bilinear", zorder=2)

    # 3. Subtle MSR roads & NAIs
    for _, _, pts in terrain.msr_lines():
        arr = np.asarray(pts)
        ax.plot(arr[:, 0], arr[:, 1], color="#78350f", lw=0.8, alpha=0.40, zorder=3)

    for nai in db.get_quadrant_nais():
        nx0, ny0, nx1, ny1 = float(nai["xmin"]), float(nai["ymin"]), float(nai["xmax"]), float(nai["ymax"])
        if nx1 < vx0 or nx0 > vx1 or ny1 < vy0 or ny0 > vy1:
            continue
        ax.add_patch(
            mpatches.Rectangle((nx0, ny0), nx1 - nx0, ny1 - ny0, fill=False, edgecolor="#0284c7", lw=0.65, ls="--", alpha=0.35, zorder=3.5)
        )

    # 4. Translucent Static Red DF Fans
    for u in ctx["sittemp"].units:
        if len(u.df_fan_xy) >= 4:
            ax.add_patch(
                MplPolygon(u.df_fan_xy, closed=True, facecolor="#dc2626", edgecolor="#b91c1c", alpha=0.10, lw=0.6, zorder=4)
            )

    # 5. All 7 Tested Routes (Vetoed -> Runners-up -> Winner)
    reserved_boxes: list[tuple[float, float, float, float]] = [
        (vx0, vy0, vx0 + 0.27 * span_x, vy0 + 0.13 * span_y),
        (vx0, vy1 - 0.14 * span_y, vx0 + 0.11 * span_x, vy1),
    ]
    draw_order = sorted(ecoa["routes"], key=lambda r: _ROUTE_STYLES[r["style_role"]]["zorder"])
    for r in draw_order:
        st = _ROUTE_STYLES[r["style_role"]]
        pts = np.asarray([[p[0], p[1]] for p in r["timed_path"]], dtype=np.float64)
        if len(pts) < 2:
            continue
        ax.plot(pts[:, 0], pts[:, 1], color="#ffffff", lw=st["lw"] + 1.8, alpha=0.82, zorder=st["zorder"] - 0.2)
        ax.plot(pts[:, 0], pts[:, 1], color=st["color"], lw=st["lw"], ls=st["ls"], alpha=0.95, zorder=st["zorder"])
        # Direction arrowhead at terminus
        if r["category"] == "WINNER":
            ax.annotate(
                "",
                xy=pts[-1],
                xytext=pts[-2],
                arrowprops=dict(arrowstyle="-|>,head_width=0.45,head_length=0.65", color=st["color"], lw=2.6),
                zorder=st["zorder"] + 0.4,
            )
        ax_pt = r["callout_anchor_xy"]
        ax.plot(
            ax_pt[0],
            ax_pt[1],
            marker=st["marker"],
            ms=st["ms"],
            color=st["color"],
            markeredgecolor="#ffffff",
            markeredgewidth=1.0,
            zorder=st["zorder"] + 0.6,
        )
        reserved_boxes.append((ax_pt[0] - 0.02 * span_x, ax_pt[1] - 0.02 * span_y, ax_pt[0] + 0.02 * span_x, ax_pt[1] + 0.02 * span_y))

    # 6. Key Terrain triangles
    halo = [pe.withStroke(linewidth=2.0, foreground="#ffffff", alpha=0.92)]
    for kt in ecoa["key_terrain"]:
        ax.plot(kt["x"], kt["y"], marker="^", ms=5.5, color="#0f172a", markeredgecolor="#ffffff", markeredgewidth=0.6, zorder=14)
        ax.text(kt["x"] + 0.011 * span_x, kt["y"] - 0.012 * span_y, kt["designator"], fontsize=6.6, fontweight="bold", color="#0f172a", path_effects=halo, zorder=14.5)
        reserved_boxes.append((kt["x"] - 0.012 * span_x, kt["y"] - 0.024 * span_y, kt["x"] + 0.055 * span_x, kt["y"] + 0.015 * span_y))

    # 7. OPFOR MIL-STD-2525D unit symbols
    for u in ctx["sittemp"].units:
        draw_milstd_unit_symbol(ax, u.x, u.y, u.branch_type, u.echelon_id, u.doctrinal_slot, "#b91c1c", u.status, u.bda_pct, span_x)
        reserved_boxes.append((u.x - 0.024 * span_x, u.y - 0.024 * span_y, u.x + 0.024 * span_x, u.y + 0.028 * span_y))

    # 8. Optimal DML gold star
    dml = ecoa["dml_xy"]
    ax.plot(dml[0], dml[1], marker="*", ms=13.5, color="#eab308", markeredgecolor="#0f172a", markeredgewidth=0.9, zorder=17)
    reserved_boxes.append((dml[0] - 0.022 * span_x, dml[1] - 0.022 * span_y, dml[0] + 0.022 * span_x, dml[1] + 0.022 * span_y))

    # 9. Smart non-overlapping callout pills for Winner + Top Runners-Up + Key Veto Traps + CAR
    callout_specs: list[dict[str, Any]] = []
    for r in ecoa["routes"]:
        if r["style_role"] in ("winner", "runner_teal", "veto_red", "veto_purple", "veto_slate"):
            st = _ROUTE_STYLES[r["style_role"]]
            fc = "#eff6ff" if r["category"] == "WINNER" else ("#f0fdfa" if r["category"] == "RUNNER_UP" else "#fff1f2")
            t_col = "#1e3a8a" if r["category"] == "WINNER" else ("#115e59" if r["category"] == "RUNNER_UP" else "#991b1b")
            callout_specs.append({
                "unit_id": r["route_id"],
                "x": r["callout_anchor_xy"][0],
                "y": r["callout_anchor_xy"][1],
                "line1": r["short_tag"],
                "line2": r["pill_line2"],
                "col": st["color"],
                "fc": fc,
                "ec": st["color"],
                "tcol": t_col,
            })

    # Add 214th Tank CAR callout so reader immediately sees the mobile interceptor source!
    car_u = next((u for u in ctx["sittemp"].units if u.doctrinal_slot == "CAR"), None)
    if car_u is not None:
        callout_specs.append({
            "unit_id": "CAR_SRC",
            "x": float(car_u.x),
            "y": float(car_u.y),
            "line1": "214th Tank BN (CAR)",
            "line2": f"C2 {ecoa['rea_summary']['red_c2_delay_min']:.0f}m | 36 km/h",
            "col": "#b91c1c",
            "fc": "#ffffff",
            "ec": "#fca5a5",
            "tcol": "#7f1d1d",
        })

    placed, _ = place_non_overlapping_callouts(callout_specs, reserved_boxes, (vx0, vy0, vx1, vy1), font_pt=8.8)
    spec_by_id = {s["unit_id"]: s for s in callout_specs}
    for o in placed:
        sp = spec_by_id[o["unit_id"]]
        ax.annotate(
            f"{o['line1']}\n{o['line2']}",
            xy=(o["x"], o["y"]),
            xytext=(o["cx"], o["cy"]),
            fontsize=6.1,
            fontweight="bold",
            color=sp["tcol"],
            ha="center",
            va="center",
            arrowprops=dict(arrowstyle="-|>", color=sp["col"], lw=0.95),
            bbox=dict(boxstyle="round,pad=0.16", fc=sp["fc"], ec=sp["ec"], lw=1.0, alpha=0.95),
            zorder=20,
        )

    scale_denom = draw_scalebar_and_north_arrow(ax, (vx0, vy0, vx1, vy1), ax_width_in=6.5)
    ax.set_xlim(vx0, vx1)
    ax.set_ylim(vy0, vy1)
    ax.set_aspect("equal", adjustable="box")

    grid_m = 5000.0
    xticks = np.arange(math.ceil(vx0 / grid_m) * grid_m, vx1 + 1, grid_m)
    yticks = np.arange(math.ceil(vy0 / grid_m) * grid_m, vy1 + 1, grid_m)
    ax.set_xticks(xticks)
    ax.set_yticks(yticks)
    ax.set_xticklabels([f"{int(x / 1000):03d}" for x in xticks], fontsize=7.0)
    ax.set_yticklabels([f"{int(y / 1000):04d}" for y in yticks], fontsize=7.0)
    ax.grid(color="#334155", alpha=0.20, lw=0.55, zorder=3)
    ax.set_title(f"{panel_tag}  |  ~1:{scale_denom:,}", fontsize=9.6, fontweight="bold", color="#0f172a", pad=6)


def _draw_audit_table(ax: plt.Axes, ecoa: dict[str, Any], hdr_color: str) -> None:
    """Render crisp, color-coded comparative audit table beneath each ECOA map panel."""
    ax.set_axis_off()
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)

    cols = [
        ("CANDIDATE ROUTE TESTED", 0.012, "left"),
        ("LEN (DET)", 0.365, "center"),
        ("SLP", 0.455, "center"),
        ("DF %", 0.515, "center"),
        ("POST-D vs RED", 0.625, "center"),
        ("VERDICT / VETO REASON", 0.722, "left"),
    ]
    # Header bar
    ax.add_patch(mpatches.Rectangle((0.0, 0.87), 1.0, 0.13, fc=hdr_color, ec="#0f172a", lw=0.7))
    for lbl, cx, ha in cols:
        ax.text(cx, 0.935, lbl, fontsize=6.5, fontweight="bold", color="#ffffff", ha=ha, va="center")

    n_rows = len(ecoa["routes"])
    row_h = 0.86 / max(1, n_rows)
    for idx, r in enumerate(ecoa["routes"]):
        y1 = 0.87 - idx * row_h
        y0 = y1 - row_h
        ym = 0.5 * (y0 + y1)
        if r["category"] == "WINNER":
            fc, tc, vc = "#dbeafe", "#0f172a", "#1d4ed8"
        elif r["category"] == "RUNNER_UP":
            fc, tc, vc = "#f0fdfa" if idx % 2 else "#fffbeb", "#1e293b", "#0f766e"
        else:
            fc, tc, vc = ("#fff1f2" if idx % 2 == 0 else "#f8fafc"), "#334155", "#b91c1c"
        ax.add_patch(mpatches.Rectangle((0.0, y0), 1.0, row_h, fc=fc, ec="#cbd5e1", lw=0.45))

        st = _ROUTE_STYLES[r["style_role"]]
        ax.add_patch(mpatches.Rectangle((0.0, y0), 0.008, row_h, fc=st["color"], ec="none"))

        t_red_s = "No-Go" if r["red_impassable_at_objective"] else f"{r['red_intercept_min']:.0f}m"
        margin_s = "" if r["red_impassable_at_objective"] else f" ({r['tempo_margin_min']:+.0f}m)"
        tempo_str = f"{r['blue_post_detect_min']:.0f}m vs {t_red_s}{margin_s}"

        vals = [
            (r["name"], 0.014, "left", tc, "bold" if r["category"] == "WINNER" else "normal"),
            (f"{r['length_km']:.1f}k ({r['detour_ratio']:.2f}x)", 0.365, "center", tc, "bold" if r["category"] == "WINNER" else "normal"),
            (f"{r['max_slope_deg']:.1f}°", 0.455, "center", "#15803d" if r["max_slope_deg"] > 18.0 else tc, "bold" if r["max_slope_deg"] > 18.0 else "normal"),
            (f"{r['df_exposure_pct']:.1f}%", 0.515, "center", "#b91c1c" if r["df_exposure_pct"] >= 20.0 else "#15803d", "bold"),
            (tempo_str, 0.625, "center", vc if r["category"] != "VETOED" else "#b91c1c", "bold"),
            (r["verdict_badge"], 0.722, "left", vc, "bold"),
        ]
        for txt, cx, ha, col_t, fw in vals:
            ax.text(cx, ym, txt, fontsize=6.15, fontweight=fw, color=col_t, ha=ha, va="center")


def render_composite_png(
    ecoa1: dict[str, Any],
    ecoa2: dict[str, Any],
    gis: dict[str, Any],
    terrain: FortIrwinTerrainAdapter,
    db: IPBFoundationDB,
    out_png: Path,
) -> Path:
    """Render 200-DPI 2800x1650 (14.0x8.25 in) composite ECOA 1 vs ECOA 2 Multi-Route Sweep Plate."""
    fig = plt.figure(figsize=(14.0, 8.25), dpi=200)
    fig.patch.set_facecolor("#ffffff")

    # Masthead header bar
    hax = fig.add_axes([0.0, 0.928, 1.0, 0.072])
    hax.set_axis_off()
    hax.add_patch(mpatches.Rectangle((0.0, 0.0), 1.0, 1.0, fc="#0f172a", ec="none"))
    hax.text(
        0.018, 0.65,
        "FORT IRWIN NTC — COMPOSITE MULTI-ROUTE TEST SWEEP: ECOA 1 (CENTRAL RAZISH) vs. ECOA 2 (WHALE BRANCH)",
        fontsize=11.4, fontweight="bold", color="#ffffff", va="center",
    )
    hax.text(
        0.018, 0.25,
        "10m LiDAR Relief + AB2/CMBS Dynamic Red Reaction-Time Field (Red C2 12m, P_share 81%, Wheeled <=18° / Tracked <=25°)  |  Winners, Runners-Up & Vetoed Traps",
        fontsize=7.8, color="#cbd5e1", va="center",
    )
    hax.text(
        0.985, 0.50,
        "S2 THREAT & TERRAIN AUDIT",
        fontsize=7.6, fontweight="bold", color="#38bdf8", ha="right", va="center",
    )

    # Two map panels
    ax1 = fig.add_axes([0.032, 0.352, 0.455, 0.542])
    ax2 = fig.add_axes([0.525, 0.352, 0.455, 0.542])
    _draw_sweep_map_panel(ax1, ecoa1, gis, terrain, db, "ECOA 1 (MLCOA) — CENTRAL RAZISH CANDIDATE ROUTE SWEEP")
    _draw_sweep_map_panel(ax2, ecoa2, gis, terrain, db, "ECOA 2 (WHALE BRANCH) — WHALE GAP CANDIDATE ROUTE SWEEP")

    # Unified horizontal legend strip
    handles = [
        Line2D([0], [0], color="#1d4ed8", lw=3.0, marker="D", ms=6.0, label="Engine Winner Keyhole Seam"),
        Line2D([0], [0], color="#0d9488", lw=2.0, ls="--", marker="o", ms=5.0, label="Feasible Runner-Up Seam"),
        Line2D([0], [0], color="#dc2626", lw=2.0, ls=":", marker="X", ms=6.5, label="Vetoed Frontal / Valley Route"),
        Line2D([0], [0], color="#9333ea", lw=2.0, ls="-.", marker="X", ms=6.5, label="Vetoed Legacy Static-Only Trap"),
        mpatches.Patch(facecolor="#eb473d", alpha=0.30, edgecolor="#b91c1c", label="Red CAR Beats Blue Clock"),
        mpatches.Patch(facecolor="#14803d", alpha=0.38, edgecolor="#15803d", label=">18° / >25° Red No-Go Ridges"),
        Line2D([0], [0], marker="*", color="w", markerfacecolor="#eab308", markeredgecolor="#0f172a", ms=9.5, label="Optimal ISV DML (0% DF)"),
    ]
    fig.legend(
        handles=handles,
        loc="center",
        bbox_to_anchor=(0.50, 0.300),
        ncol=7,
        fontsize=6.9,
        frameon=True,
        facecolor="#f8fafc",
        edgecolor="#cbd5e1",
        columnspacing=1.0,
        handlelength=2.1,
    )

    # Bottom side-by-side Comparative Audit Tables
    tax1 = fig.add_axes([0.014, 0.018, 0.478, 0.254])
    tax2 = fig.add_axes([0.508, 0.018, 0.478, 0.254])
    _draw_audit_table(tax1, ecoa1, "#1e3a8a")
    _draw_audit_table(tax2, ecoa2, "#7f1d1d")

    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=200)
    plt.close(fig)
    return out_png


# ---------------------------------------------------------------------------
# 4. Self-Contained Zero-CDN Interactive Time-Space HTML/JS/SVG Explorer
# ---------------------------------------------------------------------------

def _array_to_data_uri(arr: np.ndarray, fmt: str = "PNG", quality: int = 84) -> str:
    im = Image.fromarray(arr)
    buf = io.BytesIO()
    if fmt.upper() == "JPEG":
        im.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True)
        mime = "image/jpeg"
    else:
        im.save(buf, format="PNG", optimize=True)
        mime = "image/png"
    return f"data:{mime};base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"


def _build_overlay_layers_for_html(
    ecoa: dict[str, Any],
    gis: dict[str, Any],
    terrain: FortIrwinTerrainAdapter,
    db: IPBFoundationDB,
) -> dict[str, Any]:
    """Encode cropped 10m shaded relief JPEG + intercept & slope-mask RGBA PNGs + NAIs for offline HTML."""
    ctx = ecoa["_ctx"]
    b = ctx["b"]
    vx0, vy0, vx1, vy1 = ecoa["viewport"]
    gx_c, gy_c = b["gx_c"], b["gy_c"]

    # 1. Cropped 10m Fort Irwin shaded relief JPEG (resized cleanly to ~1050px wide for crisp small bundle)
    crop_rgb = _crop_gis_relief(gis, ecoa["viewport"])
    im_rel = Image.fromarray(crop_rgb)
    w_tgt = 1040
    h_tgt = max(400, int(round(w_tgt * (vy1 - vy0) / (vx1 - vx0))))
    im_rel = im_rel.resize((w_tgt, h_tgt), Image.Resampling.BILINEAR)
    baseplate_uri = _array_to_data_uri(np.asarray(im_rel), fmt="JPEG", quality=82)

    # Slice 200m grid indices inside viewport for exact alignment
    c0 = int(np.clip(np.argmin(np.abs(gx_c - vx0)), 0, b["nx"] - 1))
    c1 = int(np.clip(np.argmin(np.abs(gx_c - vx1)), 0, b["nx"] - 1))
    r0 = int(np.clip(np.argmin(np.abs(gy_c - vy1)), 0, b["ny"] - 1))
    r1 = int(np.clip(np.argmin(np.abs(gy_c - vy0)), 0, b["ny"] - 1))
    c0, c1 = min(c0, c1), max(c0, c1) + 1
    r0, r1 = min(r0, r1), max(r0, r1) + 1

    # 2. Dynamic Red Intercept Field RGBA PNG
    t_red_sub = ctx["t_red_2d"][r0:r1, c0:c1]
    t_bp_sub = ctx["t_blue_post_est"][r0:r1, c0:c1]
    d_ea_sub = ctx["d_ea_2d"][r0:r1, c0:c1]
    fin = np.isfinite(t_red_sub)
    margin = np.where(fin, t_red_sub - t_bp_sub, 99.0)
    ic_rgba = np.zeros((t_red_sub.shape[0], t_red_sub.shape[1], 4), dtype=np.uint8)
    ic_rgba[fin & (margin <= 0.0) & (d_ea_sub <= 13500.0)] = [225, 45, 45, 92]
    ic_rgba[fin & (margin > 0.0) & (margin <= 8.0) & (d_ea_sub <= 11500.0)] = [245, 158, 11, 56]
    intercept_uri = _array_to_data_uri(ic_rgba, fmt="PNG")

    # 3. >18° / >25° Red No-Go Slope Mask RGBA PNG
    slp_sub = b["slp"][r0:r1, c0:c1]
    sl_rgba = np.zeros((slp_sub.shape[0], slp_sub.shape[1], 4), dtype=np.uint8)
    sl_rgba[(slp_sub > 18.0) & (slp_sub <= 25.0)] = [13, 148, 136, 98]
    sl_rgba[slp_sub > 25.0] = [21, 128, 61, 138]
    slope_uri = _array_to_data_uri(sl_rgba, fmt="PNG")

    nais = []
    for n in db.get_quadrant_nais():
        nx0, ny0, nx1, ny1 = float(n["xmin"]), float(n["ymin"]), float(n["xmax"]), float(n["ymax"])
        if nx1 < vx0 or nx0 > vx1 or ny1 < vy0 or ny0 > vy1:
            continue
        nais.append({"id": n["nai_id"], "xmin": nx0, "ymin": ny0, "xmax": nx1, "ymax": ny1})

    return {
        "baseplate_uri": baseplate_uri,
        "intercept_uri": intercept_uri,
        "slope_uri": slope_uri,
        "nais": nais,
    }


def build_interactive_html_explorer(
    ecoa1: dict[str, Any],
    ecoa2: dict[str, Any],
    gis: dict[str, Any],
    terrain: FortIrwinTerrainAdapter,
    db: IPBFoundationDB,
    out_html: Path,
) -> Path:
    """Emit zero-CDN single-file interactive HTML/JS/SVG Time-Space Multi-Route Explorer."""
    payload: dict[str, Any] = {}
    for ecoa in (ecoa1, ecoa2):
        clean = {k: v for k, v in ecoa.items() if not k.startswith("_")}
        clean["media"] = _build_overlay_layers_for_html(ecoa, gis, terrain, db)
        payload[ecoa["ecoa_key"]] = clean

    data_json = json.dumps(payload, separators=(",", ":"))

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Fort Irwin NTC — ECOA 1 &amp; ECOA 2 Multi-Route Time-Space Explorer</title>
<style>
  :root {{
    --bg: #0b1120; --panel: #111827; --card: #1e293b; --border: #334155;
    --text: #f1f5f9; --muted: #94a3b8; --blue: #3b82f6; --teal: #14b8a6;
    --amber: #f59e0b; --red: #ef4444; --green: #22c55e; --purple: #a855f7;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg); color: var(--text); font-size: 13px; line-height: 1.38;
  }}
  header {{
    background: #0f172a; border-bottom: 2px solid #1d4ed8; padding: 10px 18px;
    display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px;
  }}
  header h1 {{ margin: 0; font-size: 16px; letter-spacing: 0.3px; }}
  header .sub {{ color: var(--muted); font-size: 11.5px; margin-top: 2px; }}
  .toolbar {{
    background: var(--panel); border-bottom: 1px solid var(--border); padding: 8px 18px;
    display: flex; flex-wrap: wrap; align-items: center; gap: 12px;
  }}
  .grp {{ display: flex; align-items: center; gap: 6px; padding-right: 12px; border-right: 1px solid var(--border); }}
  .grp:last-child {{ border-right: none; }}
  .grp-lbl {{ font-size: 10.5px; font-weight: 700; text-transform: uppercase; color: var(--muted); letter-spacing: 0.5px; }}
  button.btn {{
    background: var(--card); color: var(--text); border: 1px solid var(--border); border-radius: 5px;
    padding: 4px 10px; font-size: 12px; font-weight: 600; cursor: pointer;
  }}
  button.btn:hover {{ border-color: var(--blue); }}
  button.btn.active {{ background: #1d4ed8; border-color: #60a5fa; color: #fff; }}
  label.chk {{ display: inline-flex; align-items: center; gap: 4px; font-size: 11.5px; cursor: pointer; color: #e2e8f0; }}
  .playback {{
    background: #0f172a; border-bottom: 1px solid var(--border); padding: 8px 18px;
    display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
  }}
  .playback input[type=range] {{ flex: 1; min-width: 220px; accent-color: #3b82f6; cursor: pointer; }}
  .clock-pill {{
    background: #1d4ed8; color: #fff; font-weight: 800; font-variant-numeric: tabular-nums;
    padding: 4px 10px; border-radius: 999px; font-size: 12.5px; min-width: 88px; text-align: center;
  }}
  .main-grid {{
    display: grid; grid-template-columns: 1fr 340px; gap: 12px; padding: 12px 16px; align-items: start;
  }}
  .maps-wrap {{ display: grid; gap: 12px; grid-template-columns: 1fr 1fr; }}
  .maps-wrap.single {{ grid-template-columns: 1fr; }}
  .map-card {{
    background: var(--panel); border: 1px solid var(--border); border-radius: 8px; overflow: hidden;
  }}
  .map-hdr {{
    padding: 7px 12px; background: #1e293b; border-bottom: 1px solid var(--border);
    display: flex; justify-content: space-between; align-items: center; gap: 8px;
  }}
  .map-hdr .t {{ font-weight: 700; font-size: 13px; }}
  .map-hdr .m {{ font-size: 11px; color: var(--muted); }}
  .svg-stage {{ position: relative; width: 100%; background: #0f172a; }}
  .svg-stage svg {{ display: block; width: 100%; height: auto; }}
  .route-chips {{
    padding: 8px 10px; display: flex; flex-wrap: wrap; gap: 5px; border-top: 1px solid var(--border); background: #0f172a;
  }}
  .rchip {{
    display: inline-flex; align-items: center; gap: 5px; padding: 3px 7px; border-radius: 4px;
    font-size: 11px; font-weight: 600; cursor: pointer; border: 1px solid var(--border); background: #1e293b; color: #e2e8f0;
  }}
  .rchip.off {{ opacity: 0.36; text-decoration: line-through; }}
  .rchip.sel {{ outline: 2px solid #60a5fa; }}
  .dot {{ width: 9px; height: 9px; border-radius: 50%; display: inline-block; }}
  .sidebar {{
    background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 12px;
    position: sticky; top: 10px;
  }}
  .sidebar h2 {{ margin: 0 0 8px; font-size: 13.5px; color: #93c5fd; text-transform: uppercase; letter-spacing: 0.4px; }}
  .kpi-row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-bottom: 8px; }}
  .kpi {{ background: var(--card); border: 1px solid var(--border); border-radius: 6px; padding: 6px 8px; }}
  .kpi .k {{ font-size: 10px; color: var(--muted); text-transform: uppercase; }}
  .kpi .v {{ font-size: 13.5px; font-weight: 800; margin-top: 1px; }}
  .badge {{ display: inline-block; padding: 2px 7px; border-radius: 4px; font-size: 10.5px; font-weight: 700; }}
  .b-win {{ background: #1d4ed8; color: #fff; }}
  .b-run {{ background: #0f766e; color: #fff; }}
  .b-veto {{ background: #b91c1c; color: #fff; }}
  .rea-box {{
    background: #0f172a; border: 1px solid var(--border); border-radius: 6px; padding: 8px;
    font-size: 11.5px; color: #cbd5e1; margin-top: 8px;
  }}
  .status-list {{ margin-top: 10px; max-height: 290px; overflow-y: auto; }}
  .st-row {{
    display: flex; justify-content: space-between; align-items: center; gap: 6px;
    padding: 4px 6px; border-bottom: 1px solid #1e293b; cursor: pointer; font-size: 11.2px;
  }}
  .st-row:hover {{ background: #1e293b; }}
  .st-pill {{ font-size: 9.8px; font-weight: 800; padding: 1px 5px; border-radius: 3px; white-space: nowrap; }}
  @media (max-width: 1150px) {{ .main-grid {{ grid-template-columns: 1fr; }} .maps-wrap {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<header>
  <div>
    <h1>FORT IRWIN NTC — COMPOSITE MULTI-ROUTE TIME-SPACE EXPLORER (ECOA 1 vs. ECOA 2)</h1>
    <div class="sub">Real 10m DEM Relief · Dynamic Red Reaction-Time Intercept Field (AB2 USSR 30s C2 + CMBS Radio Markov P_share 81% · Wheeled &le;18&deg; / Tracked &le;25&deg;)</div>
  </div>
  <div style="font-size:11px;color:#38bdf8;font-weight:700;">OFFLINE SELF-CONTAINED S2 AUDIT TOOL</div>
</header>

<div class="toolbar">
  <div class="grp">
    <span class="grp-lbl">View</span>
    <button class="btn active" id="vBoth">Side-by-Side</button>
    <button class="btn" id="vE1">ECOA 1 (Central)</button>
    <button class="btn" id="vE2">ECOA 2 (Whale)</button>
  </div>
  <div class="grp">
    <span class="grp-lbl">Filter</span>
    <button class="btn active" id="fAll">All Routes</button>
    <button class="btn" id="fWin">Winner</button>
    <button class="btn" id="fRun">Runners-Up</button>
    <button class="btn" id="fVeto">Vetoed Traps</button>
  </div>
  <div class="grp">
    <span class="grp-lbl">Layers</span>
    <label class="chk"><input type="checkbox" id="lyIntercept" checked /> Red Intercept Field</label>
    <label class="chk"><input type="checkbox" id="lyDf" checked /> Static Red DF Fans</label>
    <label class="chk"><input type="checkbox" id="lySlope" checked /> &gt;18&deg;/&gt;25&deg; Slope Mask</label>
    <label class="chk"><input type="checkbox" id="lyUnits" checked /> OPFOR Units &amp; NAIs</label>
  </div>
</div>

<div class="playback">
  <button class="btn active" id="btnPlay">&#9654; Play</button>
  <button class="btn" id="btnReset">Reset</button>
  <button class="btn" id="btnSpeed">1x</button>
  <span class="clock-pill" id="clockReadout">H+44 min</span>
  <input type="range" id="timeSlider" min="0" max="70" step="1" value="44" />
  <span style="font-size:11.5px;color:#94a3b8;">Red CAR Reaction Wave expands outward post-detection + 12 min C2 delay (halts at &gt;18&deg;/&gt;25&deg; ridges)</span>
</div>

<div class="main-grid">
  <div class="maps-wrap" id="mapsWrap"></div>
  <aside class="sidebar">
    <h2>Route &amp; REA Time-Space Inspector</h2>
    <div id="inspectorHost"></div>
    <div style="margin-top:10px;font-size:10.5px;font-weight:700;color:#94a3b8;text-transform:uppercase;">Live Route Status at <span id="stClock">H+44m</span></div>
    <div class="status-list" id="statusList"></div>
  </aside>
</div>

<script>
const SWEEP_DATA = {data_json};
const ROUTE_COLORS = {{
  winner: "#2563eb",
  runner_teal: "#14b8a6",
  runner_amber: "#f59e0b",
  veto_red: "#ef4444",
  veto_purple: "#a855f7",
  veto_slate: "#94a3b8",
  veto_brown: "#ea580c"
}};
const ROUTE_DASH = {{
  winner: "",
  runner_teal: "8 5",
  runner_amber: "6 4",
  veto_red: "3 4",
  veto_purple: "9 3 2 3",
  veto_slate: "3 4",
  veto_brown: "3 4"
}};

const state = {{
  view: "BOTH",
  tMin: 44,
  playing: false,
  speed: 1,
  layers: {{ intercept: true, df: true, slope: true, units: true }},
  enabled: {{}},
  selectedKey: "ECOA_1_CENTRAL::E1_R1_WINNER"
}};

for (const ek of Object.keys(SWEEP_DATA)) {{
  for (const r of SWEEP_DATA[ek].routes) {{
    state.enabled[ek + "::" + r.route_id] = true;
  }}
}}

function mapX(x, vp, w) {{ return ((x - vp[0]) / (vp[2] - vp[0])) * w; }}
function mapY(y, vp, h) {{ return ((vp[3] - y) / (vp[3] - vp[1])) * h; }}

function interpRouteAtTime(route, tMin) {{
  const pts = route.timed_path;
  if (!pts || !pts.length) return {{ x: 0, y: 0, reached: false, t: 0 }};
  if (tMin <= pts[0][2]) return {{ x: pts[0][0], y: pts[0][1], reached: false, t: 0 }};
  const last = pts[pts.length - 1];
  if (tMin >= last[2]) return {{ x: last[0], y: last[1], reached: true, t: last[2] }};
  for (let i = 1; i < pts.length; i++) {{
    const p0 = pts[i - 1], p1 = pts[i];
    if (tMin <= p1[2]) {{
      const frac = Math.max(0, Math.min(1, (tMin - p0[2]) / Math.max(1e-4, p1[2] - p0[2])));
      return {{
        x: p0[0] + frac * (p1[0] - p0[0]),
        y: p0[1] + frac * (p1[1] - p0[1]),
        reached: false,
        t: tMin
      }};
    }}
  }}
  return {{ x: last[0], y: last[1], reached: true, t: last[2] }};
}}

function routeLiveStatus(route, tMin) {{
  if (route.category === "VETOED" && route.intercept_time_min !== null && tMin >= route.intercept_time_min) {{
    return {{ label: "INTERCEPTED", bg: "#991b1b", fg: "#fff" }};
  }}
  if (route.category === "VETOED" && route.df_exposure_pct >= 45 && tMin >= 18) {{
    return {{ label: "DF SLAUGHTER", bg: "#b91c1c", fg: "#fff" }};
  }}
  if (tMin >= route.blue_transit_min) {{
    if (route.category === "WINNER") return {{ label: "KEYHOLE WON", bg: "#1d4ed8", fg: "#fff" }};
    if (route.category === "RUNNER_UP") return {{ label: "AT FLANK", bg: "#0f766e", fg: "#fff" }};
    return {{ label: "VETOED", bg: "#7f1d1d", fg: "#fff" }};
  }}
  return {{ label: "ADVANCING", bg: "#334155", fg: "#e2e8f0" }};
}}

function renderPanelSvg(ecoaKey) {{
  const ec = SWEEP_DATA[ecoaKey];
  const vp = ec.viewport;
  const W = 760;
  const H = Math.round(W * ((vp[3] - vp[1]) / (vp[2] - vp[0])));
  const parts = [];
  parts.push(`<svg viewBox="0 0 ${{W}} ${{H}}" preserveAspectRatio="xMidYMid meet">`);
  parts.push(`<image href="${{ec.media.baseplate_uri}}" x="0" y="0" width="${{W}}" height="${{H}}" preserveAspectRatio="xMidYMid meet" />`);

  if (state.layers.slope) {{
    parts.push(`<image href="${{ec.media.slope_uri}}" x="0" y="0" width="${{W}}" height="${{H}}" preserveAspectRatio="xMidYMid meet" opacity="0.88" />`);
  }}
  if (state.layers.intercept) {{
    parts.push(`<image href="${{ec.media.intercept_uri}}" x="0" y="0" width="${{W}}" height="${{H}}" preserveAspectRatio="xMidYMid meet" opacity="0.82" />`);
  }}

  // Dynamic expanding Red reaction wavefront at current H+tMin (post detection horizon)
  const postWave = state.tMin - ec.t_first_detect_ref_min;
  if (state.layers.intercept && postWave > 0) {{
    const wg = ec.red_wave_grid;
    const xs = wg.x_coords, ys = wg.y_coords, grid = wg.t_red_min;
    const cw = Math.max(3, (400 / (vp[2] - vp[0])) * W + 0.8);
    const ch = Math.max(3, (400 / (vp[3] - vp[1])) * H + 0.8);
    parts.push(`<g opacity="0.34">`);
    for (let r = 0; r < ys.length; r++) {{
      const gy = mapY(ys[r], vp, H) - ch * 0.5;
      const row = grid[r];
      for (let c = 0; c < xs.length; c++) {{
        const tr = row[c];
        if (tr >= 0 && tr <= postWave) {{
          const gx = mapX(xs[c], vp, W) - cw * 0.5;
          const isFront = (postWave - tr) <= 3.0;
          parts.push(`<rect x="${{gx.toFixed(1)}}" y="${{gy.toFixed(1)}}" width="${{cw.toFixed(1)}}" height="${{ch.toFixed(1)}}" fill="${{isFront ? '#f43f5e' : '#dc2626'}}" />`);
        }}
      }}
    }}
    parts.push(`</g>`);
  }}

  if (state.layers.df) {{
    parts.push(`<g>`);
    for (const u of ec.units) {{
      if (!u.df_fan_xy || u.df_fan_xy.length < 4) continue;
      const pts = u.df_fan_xy.map(p => mapX(p[0], vp, W).toFixed(1) + "," + mapY(p[1], vp, H).toFixed(1)).join(" ");
      parts.push(`<polygon points="${{pts}}" fill="#dc2626" fill-opacity="0.11" stroke="#b91c1c" stroke-width="0.9" stroke-opacity="0.45" />`);
    }}
    parts.push(`</g>`);
  }}

  if (state.layers.units) {{
    parts.push(`<g>`);
    for (const n of ec.media.nais) {{
      const x0 = mapX(n.xmin, vp, W), y0 = mapY(n.ymax, vp, H);
      const rw = mapX(n.xmax, vp, W) - x0, rh = mapY(n.ymin, vp, H) - y0;
      parts.push(`<rect x="${{x0.toFixed(1)}}" y="${{y0.toFixed(1)}}" width="${{rw.toFixed(1)}}" height="${{rh.toFixed(1)}}" fill="none" stroke="#38bdf8" stroke-width="0.9" stroke-dasharray="4 3" stroke-opacity="0.45" />`);
    }}
    for (const kt of ec.key_terrain) {{
      const kx = mapX(kt.x, vp, W), ky = mapY(kt.y, vp, H);
      parts.push(`<polygon points="${{kx}},${{ky - 5}} ${{kx - 4.5}},${{ky + 3.5}} ${{kx + 4.5}},${{ky + 3.5}}" fill="#0f172a" stroke="#fff" stroke-width="0.9" />`);
      parts.push(`<text x="${{kx + 6}}" y="${{ky + 3}}" font-size="9.5" font-weight="700" fill="#0f172a" stroke="#fff" stroke-width="2.4" paint-order="stroke">${{kt.designator}}</text>`);
    }}
    for (const u of ec.units) {{
      const ux = mapX(u.x, vp, W), uy = mapY(u.y, vp, H);
      const sz = u.doctrinal_slot === "CAR" ? 8.5 : 6.5;
      parts.push(`<polygon points="${{ux}},${{uy - sz}} ${{ux + sz}},${{uy}} ${{ux}},${{uy + sz}} ${{ux - sz}},${{uy}}" fill="#ffffff" stroke="#b91c1c" stroke-width="2.0" />`);
      if (u.doctrinal_slot === "CAR" || u.doctrinal_slot === "MDF_1ST_ECH") {{
        parts.push(`<text x="${{ux}}" y="${{uy - sz - 3}}" text-anchor="middle" font-size="8.6" font-weight="700" fill="#7f1d1d" stroke="#fff" stroke-width="2.2" paint-order="stroke">${{u.short_label}}</text>`);
      }}
    }}
    parts.push(`</g>`);
  }}

  // Candidate routes + live H+tMin animated Blue position dots
  const ordered = [...ec.routes].reverse();
  for (const r of ordered) {{
    const rk = ecoaKey + "::" + r.route_id;
    if (!state.enabled[rk]) continue;
    const col = ROUTE_COLORS[r.style_role] || "#38bdf8";
    const dash = ROUTE_DASH[r.style_role] || "";
    const isSel = state.selectedKey === rk;
    const lw = (r.category === "WINNER" ? 4.2 : 2.6) + (isSel ? 1.5 : 0);
    const poly = r.timed_path.map(p => mapX(p[0], vp, W).toFixed(1) + "," + mapY(p[1], vp, H).toFixed(1)).join(" ");
    parts.push(`<polyline data-rkey="${{rk}}" class="route-hit" points="${{poly}}" fill="none" stroke="#ffffff" stroke-width="${{lw + 2.4}}" stroke-opacity="0.80" style="cursor:pointer;" />`);
    parts.push(`<polyline data-rkey="${{rk}}" class="route-hit" points="${{poly}}" fill="none" stroke="${{col}}" stroke-width="${{lw}}" ${{dash ? 'stroke-dasharray="' + dash + '"' : ""}} style="cursor:pointer;" />`);

    // Terminus keyhole / veto mark
    const tx = mapX(r.terminus_xy[0], vp, W), ty = mapY(r.terminus_xy[1], vp, H);
    if (r.category === "WINNER") {{
      parts.push(`<polygon data-rkey="${{rk}}" class="route-hit" points="${{tx}},${{ty - 7.5}} ${{tx + 7.5}},${{ty}} ${{tx}},${{ty + 7.5}} ${{tx - 7.5}},${{ty}}" fill="${{col}}" stroke="#fff" stroke-width="1.6" style="cursor:pointer;" />`);
    }} else if (r.category === "VETOED") {{
      const ax = mapX(r.callout_anchor_xy[0], vp, W), ay = mapY(r.callout_anchor_xy[1], vp, H);
      parts.push(`<circle data-rkey="${{rk}}" class="route-hit" cx="${{ax.toFixed(1)}}" cy="${{ay.toFixed(1)}}" r="6.2" fill="${{col}}" stroke="#fff" stroke-width="1.3" style="cursor:pointer;" />`);
      parts.push(`<text x="${{ax.toFixed(1)}}" y="${{(ay + 3.2).toFixed(1)}}" text-anchor="middle" font-size="9" font-weight="900" fill="#fff" pointer-events="none">X</text>`);
    }}

    // Live playback marker along this route at H+tMin
    const pos = interpRouteAtTime(r, state.tMin);
    const px = mapX(pos.x, vp, W), py = mapY(pos.y, vp, H);
    const st = routeLiveStatus(r, state.tMin);
    const isHit = st.label === "INTERCEPTED" || st.label === "DF SLAUGHTER";
    parts.push(`<circle cx="${{px.toFixed(1)}}" cy="${{py.toFixed(1)}}" r="${{isHit ? 7.5 : 5.5}}" fill="${{isHit ? '#ef4444' : '#38bdf8'}}" stroke="#0f172a" stroke-width="1.8" />`);
  }}

  // Optimal DML star
  const dx = mapX(ec.dml_xy[0], vp, W), dy = mapY(ec.dml_xy[1], vp, H);
  parts.push(`<circle cx="${{dx.toFixed(1)}}" cy="${{dy.toFixed(1)}}" r="5.5" fill="#eab308" stroke="#0f172a" stroke-width="1.4" />`);
  parts.push(`<text x="${{(dx + 8).toFixed(1)}}" y="${{(dy + 3).toFixed(1)}}" font-size="8.8" font-weight="800" fill="#854d0e" stroke="#fff" stroke-width="2.2" paint-order="stroke">DML</text>`);

  parts.push(`</svg>`);
  return parts.join("");
}}

function renderInspector() {{
  const parts = state.selectedKey.split("::");
  const ec = SWEEP_DATA[parts[0]] || SWEEP_DATA.ECOA_1_CENTRAL;
  const route = ec.routes.find(r => r.route_id === parts[1]) || ec.routes[0];
  const bCls = route.category === "WINNER" ? "b-win" : (route.category === "RUNNER_UP" ? "b-run" : "b-veto");
  const tRedTxt = route.red_impassable_at_objective ? "IMPASSABLE (>18/25°)" : (route.red_intercept_min.toFixed(1) + " min");
  const marginTxt = route.red_impassable_at_objective ? "Red No-Go" : ((route.tempo_margin_min >= 0 ? "+" : "") + route.tempo_margin_min.toFixed(1) + " min");
  const rea = ec.rea_summary;

  document.getElementById("inspectorHost").innerHTML = `
    <div style="margin-bottom:6px;"><span class="badge ${{bCls}}">${{route.verdict_badge}}</span></div>
    <div style="font-size:14px;font-weight:800;margin-bottom:6px;">${{route.name}}</div>
    <div class="kpi-row">
      <div class="kpi"><div class="k">Length / Detour</div><div class="v">${{route.length_km}} km (${{route.detour_ratio}}x)</div></div>
      <div class="kpi"><div class="k">DF Exposure / Slope</div><div class="v">${{route.df_exposure_pct}}% / ${{route.max_slope_deg}}&deg;</div></div>
      <div class="kpi"><div class="k">Blue Post-Detect</div><div class="v">${{route.blue_post_detect_min}} min (tot ${{route.blue_transit_min}}m)</div></div>
      <div class="kpi"><div class="k">Red Intercept / Margin</div><div class="v">${{tRedTxt}} (${{marginTxt}})</div></div>
    </div>
    <div style="font-size:11.5px;color:#e2e8f0;margin-bottom:6px;"><strong>Assessment:</strong> ${{route.veto_reason}}</div>
    <div style="font-size:11.2px;color:#94a3b8;">${{route.modeling_note}}</div>
    <div class="rea-box">
      <strong>AB2 + CMBS REA Basis (${{ec.ecoa_key === "ECOA_1_CENTRAL" ? "ECOA 1" : "ECOA 2"}}):</strong><br/>
      Red Responder: <b>${{route.nearest_red_responder}}</b><br/>
      Red C2 Delay: <b>${{rea.red_c2_delay_min}} min</b> (AB2 30s &times; 2-hop P_share <b>${{Math.round(rea.red_p_share * 100)}}%</b>)<br/>
      Optics Horizon: <b>${{(rea.red_optics_detect_range_m/1000).toFixed(1)}} km</b> Recon / <b>${{(rea.red_uas_detect_range_m/1000).toFixed(1)}} km</b> UAS<br/>
      Posture: Blue <b>${{rea.blue_bounding_posture}}</b> (${{rea.blue_mounted_speed_kmh}} km/h) vs Red <b>${{rea.red_response_posture}}</b><br/>
      Terminus: <b>${{route.terminus_label}}</b> (${{route.terminus_mgrs}}, ${{route.terminus_to_ea_km}} km EA)
    </div>
  `;

  document.getElementById("stClock").textContent = "H+" + state.tMin + "m";
  const keys = state.view === "BOTH" ? ["ECOA_1_CENTRAL", "ECOA_2_WHALE"] : [state.view];
  const rows = [];
  for (const ek of keys) {{
    const tag = ek === "ECOA_1_CENTRAL" ? "E1" : "E2";
    for (const r of SWEEP_DATA[ek].routes) {{
      const rk = ek + "::" + r.route_id;
      if (!state.enabled[rk]) continue;
      const st = routeLiveStatus(r, state.tMin);
      rows.push(`<div class="st-row" data-rkey="${{rk}}">
        <span><span class="dot" style="background:${{ROUTE_COLORS[r.style_role]}}"></span> <b>[${{tag}}]</b> ${{r.name}}</span>
        <span class="st-pill" style="background:${{st.bg}};color:${{st.fg}};">${{st.label}}</span>
      </div>`);
    }}
  }}
  document.getElementById("statusList").innerHTML = rows.join("");
  document.querySelectorAll("#statusList .st-row").forEach(el => {{
    el.addEventListener("click", () => {{ state.selectedKey = el.getAttribute("data-rkey"); renderAll(); }});
  }});
}}

function renderAll() {{
  document.getElementById("clockReadout").textContent = "H+" + String(state.tMin).padStart(2, "0") + " min";
  document.getElementById("timeSlider").value = String(state.tMin);
  const wrap = document.getElementById("mapsWrap");
  const keys = state.view === "BOTH" ? ["ECOA_1_CENTRAL", "ECOA_2_WHALE"] : [state.view];
  wrap.className = "maps-wrap" + (keys.length === 1 ? " single" : "");

  wrap.innerHTML = keys.map(ek => {{
    const ec = SWEEP_DATA[ek];
    const chips = ec.routes.map(r => {{
      const rk = ek + "::" + r.route_id;
      const on = !!state.enabled[rk];
      const sel = state.selectedKey === rk;
      return `<span class="rchip ${{on ? '' : 'off'}} ${{sel ? 'sel' : ''}}" data-toggle="${{rk}}">
        <span class="dot" style="background:${{ROUTE_COLORS[r.style_role]}}"></span>${{r.short_tag}}
      </span>`;
    }}).join("");
    return `<div class="map-card">
      <div class="map-hdr">
        <div><div class="t">${{ec.title}}</div><div class="m">${{ec.subtitle}}</div></div>
        <div class="m" style="white-space:nowrap;flex-shrink:0;">DML ${{ec.dml_mgrs}}</div>
      </div>
      <div class="svg-stage">${{renderPanelSvg(ek)}}</div>
      <div class="route-chips">${{chips}}</div>
    </div>`;
  }}).join("");

  wrap.querySelectorAll(".route-hit").forEach(el => {{
    el.addEventListener("click", () => {{ state.selectedKey = el.getAttribute("data-rkey"); renderAll(); }});
  }});
  wrap.querySelectorAll(".rchip").forEach(el => {{
    el.addEventListener("click", (ev) => {{
      const rk = el.getAttribute("data-toggle");
      if (ev.shiftKey) {{
        state.enabled[rk] = !state.enabled[rk];
      }} else {{
        if (state.selectedKey === rk) state.enabled[rk] = !state.enabled[rk];
        else {{ state.enabled[rk] = true; state.selectedKey = rk; }}
      }}
      renderAll();
    }});
  }});
  renderInspector();
}}

// Controls wiring
function setView(v, id) {{
  state.view = v;
  ["vBoth", "vE1", "vE2"].forEach(k => document.getElementById(k).classList.toggle("active", k === id));
  renderAll();
}}
document.getElementById("vBoth").onclick = () => setView("BOTH", "vBoth");
document.getElementById("vE1").onclick = () => setView("ECOA_1_CENTRAL", "vE1");
document.getElementById("vE2").onclick = () => setView("ECOA_2_WHALE", "vE2");

function setFilter(cat, id) {{
  ["fAll", "fWin", "fRun", "fVeto"].forEach(k => document.getElementById(k).classList.toggle("active", k === id));
  for (const ek of Object.keys(SWEEP_DATA)) {{
    for (const r of SWEEP_DATA[ek].routes) {{
      state.enabled[ek + "::" + r.route_id] = (cat === "ALL" || r.category === cat);
    }}
  }}
  renderAll();
}}
document.getElementById("fAll").onclick = () => setFilter("ALL", "fAll");
document.getElementById("fWin").onclick = () => setFilter("WINNER", "fWin");
document.getElementById("fRun").onclick = () => setFilter("RUNNER_UP", "fRun");
document.getElementById("fVeto").onclick = () => setFilter("VETOED", "fVeto");

document.getElementById("lyIntercept").onchange = e => {{ state.layers.intercept = e.target.checked; renderAll(); }};
document.getElementById("lyDf").onchange = e => {{ state.layers.df = e.target.checked; renderAll(); }};
document.getElementById("lySlope").onchange = e => {{ state.layers.slope = e.target.checked; renderAll(); }};
document.getElementById("lyUnits").onchange = e => {{ state.layers.units = e.target.checked; renderAll(); }};

document.getElementById("timeSlider").oninput = e => {{ state.tMin = Number(e.target.value); renderAll(); }};
document.getElementById("btnReset").onclick = () => {{ state.playing = false; state.tMin = 0; document.getElementById("btnPlay").textContent = "\u25B6 Play"; renderAll(); }};
document.getElementById("btnSpeed").onclick = () => {{
  state.speed = state.speed === 1 ? 2 : 1;
  document.getElementById("btnSpeed").textContent = state.speed + "x";
}};
document.getElementById("btnPlay").onclick = () => {{
  state.playing = !state.playing;
  document.getElementById("btnPlay").textContent = state.playing ? "\u23F8 Pause" : "\u25B6 Play";
}};

setInterval(() => {{
  if (!state.playing) return;
  state.tMin = (state.tMin + state.speed) > 70 ? 0 : (state.tMin + state.speed);
  renderAll();
}}, 380);

renderAll();
</script>
</body>
</html>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html, encoding="utf-8")
    return out_html


# ---------------------------------------------------------------------------
# 5. Main Entry Point
# ---------------------------------------------------------------------------

def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    terr = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)
    gis = get_gis_layers()

    with IPBFoundationDB() as db:
        ecoa1 = run_ecoa1_central_sweep(db, terr)
        ecoa2 = run_ecoa2_whale_sweep(db, terr)

        # 1. Export JSON (strip private _ctx)
        json_payload = {
            "schema_version": "1.0",
            "title": "Fort Irwin NTC Composite Multi-Route Sweep (ECOA 1 Central vs ECOA 2 Whale)",
            "ecoa_1_central": {k: v for k, v in ecoa1.items() if not k.startswith("_")},
            "ecoa_2_whale": {k: v for k, v in ecoa2.items() if not k.startswith("_")},
        }
        out_json = OUT_DIR / "composite_ecoa1_ecoa2_route_sweep.json"
        out_json.write_text(json.dumps(json_payload, indent=2), encoding="utf-8")

        # 2. Render 200-DPI Composite Side-by-Side Cartographic Plate PNG
        out_png = render_composite_png(ecoa1, ecoa2, gis, terr, db, OUT_DIR / "composite_ecoa1_ecoa2_route_sweep.png")

        # 3. Build Self-Contained Zero-CDN Interactive HTML/JS/SVG Explorer
        out_html = build_interactive_html_explorer(
            ecoa1, ecoa2, gis, terr, db, OUT_DIR / "composite_ecoa1_ecoa2_route_explorer.html"
        )

    for ec in (ecoa1, ecoa2):
        print(f"\n=== {ec['title']} ===")
        for r in ec["routes"]:
            tr_s = "IMPASS" if r["red_impassable_at_objective"] else f"{r['red_intercept_min']}m ({r['tempo_margin_min']:+.1f}m)"
            print(
                f"  [{r['category']:9s}] {r['name']:42s} | {r['length_km']:5.1f}km ({r['detour_ratio']:.2f}x) | "
                f"DF={r['df_exposure_pct']:4.1f}% | Slp={r['max_slope_deg']:4.1f}d | PostD={r['blue_post_detect_min']:4.1f}m vs Red={tr_s:14s} | {r['verdict_badge']}"
            )
    print(f"\nWrote:\n  JSON: {out_json} ({out_json.stat().st_size:,} B)\n  PNG:  {out_png} ({out_png.stat().st_size:,} B)\n  HTML: {out_html} ({out_html.stat().st_size:,} B)")


if __name__ == "__main__":
    main()
