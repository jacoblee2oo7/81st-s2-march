"""Step-5 Blue-vs-Red Wargame & Asymmetric Bypass Topographic Plate & GeoJSON Exporter."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_cache")
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Polygon as MplPolygon
import numpy as np

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.tactical_cartography import (
    clean_aa_display_polyline,
    compute_auto_shifted_viewport,
    draw_milstd_unit_symbol,
    draw_quadrant_nais,
    draw_scalebar_and_north_arrow,
    place_non_overlapping_callouts,
)
from ipb_compiler.layer4_solver.unified_sittemp_solver import UnifiedSITTEMP
from ipb_compiler.layer5_wargame.rcp_and_bypass_engine import WargameReport


def export_wargame_geojson(rep: WargameReport, out_path: str | Path) -> Path:
    byp = rep.bypass_audit
    exp = rep.isv_exposure
    features: list[dict[str, Any]] = [
        {
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": byp.bypass_path_xy},
            "properties": {
                "feature_class": "BLUE_ISV_ASYMMETRIC_BYPASS",
                "length_km": byp.bypass_length_km,
                "transit_min": byp.bypass_transit_min,
                "df_exposure_pct": byp.bypass_df_exposure_pct,
                "max_slope_deg": byp.max_slope_traversed_deg,
                "uses_asymmetric_ridge": byp.uses_asymmetric_ridge,
                "bypass_flank_direction": byp.bypass_flank_direction,
                "max_corridor_deviation_km": byp.max_corridor_deviation_km,
                "corridor_aligned": byp.corridor_aligned,
                "detour_ratio": byp.detour_ratio,
                "objective_keyhole_mgrs": byp.objective_keyhole_mgrs,
                "objective_keyhole_label": byp.objective_keyhole_label,
                "intercept_verdict": byp.intercept_verdict,
                "tempo_margin_min": byp.tempo_margin_min,
                "red_impassable_at_objective": byp.red_impassable_at_objective,
                "verdict": byp.verdict,
            },
        },
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": list(byp.objective_xy)},
            "properties": {
                "feature_class": "FLANK_KEYHOLE_OBJECTIVE",
                "mgrs": byp.objective_keyhole_mgrs,
                "label": byp.objective_keyhole_label,
                "intercept_verdict": byp.intercept_verdict,
                "tempo_margin_min": byp.tempo_margin_min,
                "red_impassable_at_objective": byp.red_impassable_at_objective,
                "detour_ratio": byp.detour_ratio,
            },
        },
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": list(exp.optimal_dml_xy)},
            "properties": {
                "feature_class": "OPTIMAL_ISV_DML",
                "mgrs": exp.optimal_dml_mgrs,
                "dml_to_ea_km": exp.dml_to_ea_km,
                "df_fan_hits": exp.dml_df_fan_count,
            },
        },
    ]
    if exp.first_df_exposure_xy:
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": list(exp.first_df_exposure_xy)},
                "properties": {"feature_class": "FIRST_DF_EXPOSURE_PT", "s_km": exp.first_df_exposure_s_km},
            }
        )
    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "name": rep.wargame_id,
                "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::26911"}},
                "properties": {
                    "force_ratio": rep.rcp.overall_force_ratio,
                    "assessment": rep.rcp.doctrinal_assessment,
                    "verdict": byp.verdict,
                    "bypass_flank_direction": byp.bypass_flank_direction,
                    "corridor_aligned": byp.corridor_aligned,
                    "detour_ratio": byp.detour_ratio,
                    "intercept_verdict": byp.intercept_verdict,
                    "tempo_margin_min": byp.tempo_margin_min,
                    "objective_keyhole_label": byp.objective_keyhole_label,
                    "bn_shaping_slice_ratio": rep.bn_shaping_slice.force_ratio if rep.bn_shaping_slice else None,
                    "all_hard_gates_passed": rep.all_hard_gates_passed,
                },
                "features": features,
            },
            indent=2,
        )
    )
    return out_p


def render_wargame_plate(
    rep: WargameReport,
    sittemp: UnifiedSITTEMP,
    terrain: FortIrwinTerrainAdapter,
    out_png: str | Path,
) -> Path:
    """Render white-card 15.5x10.5 in 150 DPI Wargame, RCP & Asymmetric Bypass Plate."""
    txmin, tymin, txmax, tymax = terrain.bounds
    elev = terrain.elev_grid()
    ls = LightSource(azdeg=315, altdeg=38)
    hs = ls.hillshade(elev, vert_exag=2.0, dx=terrain.cell_size_m, dy=terrain.cell_size_m)

    fig = plt.figure(figsize=(15.5, 10.5), dpi=150)
    fig.patch.set_facecolor("#ffffff")
    ax = fig.add_axes([0.045, 0.08, 0.675, 0.83])
    sax = fig.add_axes([0.735, 0.08, 0.250, 0.83])
    sax.set_axis_off()

    byp = rep.bypass_audit
    focus_pts: list[tuple[float, float]] = [sittemp.ea_center_xy, rep.isv_exposure.optimal_dml_xy, byp.objective_xy]
    if rep.isv_exposure.first_df_exposure_xy:
        focus_pts.append(rep.isv_exposure.first_df_exposure_xy)
    viewport = compute_auto_shifted_viewport(
        [(u.x, u.y) for u in sittemp.units],
        focus_pts,
        terrain.bounds,
        target_aspect=1.20,
        min_span_m=17500.0,
        pad_frac=0.25,
    )
    vx0, vy0, vx1, vy1 = viewport
    span_x, span_y = vx1 - vx0, vy1 - vy0

    ax.imshow(hs, cmap="gray", extent=[txmin, txmax, tymin, tymax], origin="upper", alpha=0.56, zorder=1)
    ax.imshow(elev, cmap="terrain", extent=[txmin, txmax, tymin, tymax], origin="upper", alpha=0.20, zorder=2)
    ax.contour(terrain.grid_x, terrain.grid_y, elev, levels=np.arange(400.0, 1800.0, 50.0), colors="#475569", linewidths=0.45, alpha=0.22, zorder=2.5)

    for _, _, pts in terrain.msr_lines():
        arr = np.asarray(pts)
        ax.plot(arr[:, 0], arr[:, 1], color="#78350f", lw=0.95, alpha=0.45, zorder=3)

    # Red ADA + Masked DF fans
    for u in sittemp.units:
        if u.ada_fan_xy:
            ax.add_patch(MplPolygon(u.ada_fan_xy, closed=True, facecolor="#0369a1", edgecolor="#0369a1", alpha=0.06, lw=1.0, ls="--", zorder=4))
        if u.df_fan_xy:
            ax.add_patch(MplPolygon(u.df_fan_xy, closed=True, facecolor="#dc2626", edgecolor="#b91c1c", alpha=0.14, lw=0.8, zorder=5))

    # Red Obstacle & Phase Lines
    reserved_boxes: list[tuple[float, float, float, float]] = [
        (vx0, vy0, vx0 + 0.255 * span_x, vy0 + 0.115 * span_y),
        (vx0, vy1 - 0.135 * span_y, vx0 + 0.105 * span_x, vy1),
    ]
    for g in sittemp.graphics:
        pts = np.asarray(g.pts_xy)
        if g.kind == "PL_FEBA":
            ax.plot(pts[:, 0], pts[:, 1], color="#b91c1c", lw=2.0, ls="--", zorder=7)
        elif g.kind == "PL_HANDOVER":
            ax.plot(pts[:, 0], pts[:, 1], color="#7c3aed", lw=1.8, ls="-.", zorder=7)
        elif g.kind in ("OBSTACLE_BELT", "AT_DITCH"):
            ax.plot(pts[:, 0], pts[:, 1], color="#15803d", lw=2.5, ls="-" if g.kind == "AT_DITCH" else ":", zorder=8)
        elif g.kind in ("MINEFIELD_FIX", "MINEFIELD_TURN", "MINEFIELD_SCAT"):
            is_sc = g.kind == "MINEFIELD_SCAT"
            ax.add_patch(
                MplPolygon(
                    g.pts_xy, closed=True, facecolor="#16a34a", edgecolor="#15803d",
                    lw=1.2, ls="--" if is_sc else "-", alpha=0.14 if is_sc else 0.22, zorder=8,
                )
            )
        elif g.kind == "EA":
            ax.add_patch(MplPolygon(g.pts_xy, closed=True, facecolor="#f59e0b", edgecolor="#b45309", lw=1.5, ls="--", alpha=0.15, zorder=6))

    # Frontal Main Effort Blue AA (cleaned against hairpin reversals)
    me_aa = next((a for a in sittemp.reconstructed_aas if a.aa_id == rep.isv_exposure.aa_id), sittemp.reconstructed_aas[0])
    clean_me = clean_aa_display_polyline(me_aa.waypoints_xy, viewport, buf_m=1500.0)
    rendered_aa_polylines = [[[round(p[0], 1), round(p[1], 1)] for p in clean_me]] if len(clean_me) >= 2 else []
    me_vec = (-1.0, 0.0)
    if len(clean_me) >= 2:
        arr_me = np.asarray(clean_me)
        ax.plot(arr_me[:, 0], arr_me[:, 1], color="#475569", lw=2.0, ls="--", alpha=0.88, zorder=9)
        ax.annotate("", xy=arr_me[-1], xytext=arr_me[-2], arrowprops=dict(arrowstyle="-|>,head_width=0.4,head_length=0.65", color="#475569", lw=2.0), zorder=9)
        dx_a, dy_a = arr_me[-1][0] - arr_me[-2][0], arr_me[-1][1] - arr_me[-2][1]
        na = math.hypot(dx_a, dy_a) or 1.0
        me_vec = (dx_a / na, dy_a / na)
    threat_angle_deg = math.degrees(math.atan2(-me_vec[1], -me_vec[0]))

    # Red-Team Dijkstra Asymmetric Bypass Route (Mounted ISV blue vs >18 deg Dismount emerald)
    byp = rep.bypass_audit
    arr_bp = np.asarray(byp.bypass_path_xy)
    if len(arr_bp) >= 2:
        ax.plot(arr_bp[:, 0], arr_bp[:, 1], color="#ffffff", lw=4.2, alpha=0.85, zorder=10)
        ax.plot(arr_bp[:, 0], arr_bp[:, 1], color="#1d4ed8", lw=2.6, alpha=0.95, zorder=11)
        ax.annotate("", xy=arr_bp[-1], xytext=arr_bp[-2], arrowprops=dict(arrowstyle="-|>,head_width=0.5,head_length=0.7", color="#1d4ed8", lw=2.6), zorder=12)

    if len(byp.dismount_segments_xy) >= 2:
        arr_dm = np.asarray(byp.dismount_segments_xy)
        ax.scatter(arr_dm[:, 0], arr_dm[:, 1], s=18, color="#15803d", marker="o", alpha=0.9, zorder=12)

    # Key Terrain inside viewport
    for kt in terrain.key_terrain_points():
        if vx0 + 0.02 * span_x <= kt.x <= vx1 - 0.04 * span_x and vy0 + 0.02 * span_y <= kt.y <= vy1 - 0.02 * span_y:
            ax.plot(kt.x, kt.y, marker="^", ms=6.0, color="#0f172a", markeredgecolor="#ffffff", markeredgewidth=0.7, zorder=13)
            ax.text(kt.x + 0.011 * span_x, kt.y - 0.012 * span_y, f"{kt.designator}", fontsize=6.6, fontweight="bold", color="#0f172a", zorder=13)
            reserved_boxes.append((kt.x - 0.01 * span_x, kt.y - 0.025 * span_y, kt.x + 0.065 * span_x, kt.y + 0.012 * span_y))

    # Draw MIL-STD-2525D Unit symbols + BP goose-eggs & reserve footprints
    bp_arc_count = 0
    for u in sittemp.units:
        has_bp = draw_milstd_unit_symbol(
            ax, u.x, u.y, u.branch_type, u.echelon_id, u.doctrinal_slot, "#b91c1c", u.status, u.bda_pct, span_x, threat_angle_deg=threat_angle_deg
        )
        if has_bp:
            bp_arc_count += 1
        reserved_boxes.append((u.x - 0.024 * span_x, u.y - 0.024 * span_y, u.x + 0.024 * span_x, u.y + 0.032 * span_y))

    # Plot DML Star, Flank Keyhole Objective & 1st DF Contact X
    dml = rep.isv_exposure.optimal_dml_xy
    ax.plot(dml[0], dml[1], marker="*", ms=15.0, color="#eab308", markeredgecolor="#0f172a", markeredgewidth=1.1, zorder=17)
    reserved_boxes.append((dml[0] - 0.025 * span_x, dml[1] - 0.025 * span_y, dml[0] + 0.025 * span_x, dml[1] + 0.025 * span_y))

    kh = byp.objective_xy
    ax.plot(kh[0], kh[1], marker="D", ms=9.5, color="#1d4ed8", markeredgecolor="#ffffff", markeredgewidth=1.1, zorder=17)
    reserved_boxes.append((kh[0] - 0.022 * span_x, kh[1] - 0.022 * span_y, kh[0] + 0.022 * span_x, kh[1] + 0.022 * span_y))

    fexp = rep.isv_exposure.first_df_exposure_xy
    if fexp:
        ax.plot(fexp[0], fexp[1], marker="X", ms=10.5, color="#dc2626", markeredgecolor="#ffffff", markeredgewidth=0.9, zorder=17)
        reserved_boxes.append((fexp[0] - 0.022 * span_x, fexp[1] - 0.022 * span_y, fexp[0] + 0.022 * span_x, fexp[1] + 0.022 * span_y))

    with IPBFoundationDB() as db:
        plotted_nais, nai_res_boxes = draw_quadrant_nais(ax, db, viewport, forbidden_boxes=reserved_boxes)
    nai_pill_overlap_count = sum(
        1
        for nb in nai_res_boxes
        if any(max(0.0, min(nb[2], rb[2]) - max(nb[0], rb[0])) * max(0.0, min(nb[3], rb[3]) - max(nb[1], rb[1])) > 0.0 for rb in reserved_boxes)
    )
    reserved_boxes.extend(nai_res_boxes)

    scale_denom = draw_scalebar_and_north_arrow(ax, viewport, ax_width_in=10.4625)

    # Unified Zero-Overlap Callout Placement (DML + 1ST DF + Key OPFOR Units)
    callout_specs: list[dict[str, Any]] = [
        {
            "unit_id": "OPTIMAL_DML",
            "x": dml[0],
            "y": dml[1],
            "line1": "OPTIMAL ISV DML (0% DF)",
            "line2": f"{rep.isv_exposure.optimal_dml_mgrs} | {rep.isv_exposure.dml_to_ea_km:.1f}km EA",
            "col": "#b45309",
            "fc": "#fefce8",
            "ec": "#ca8a04",
        },
        {
            "unit_id": "FLANK_KEYHOLE",
            "x": kh[0],
            "y": kh[1],
            "line1": f"KEYHOLE: {byp.objective_keyhole_label}",
            "line2": (
                f"{byp.bypass_length_km:.1f}km ({byp.detour_ratio:.2f}x) | Red No-Go"
                if byp.red_impassable_at_objective
                else f"{byp.bypass_length_km:.1f}km ({byp.detour_ratio:.2f}x) | Margin {byp.tempo_margin_min:+.0f}m"
            ),
            "col": "#1d4ed8",
            "fc": "#eff6ff",
            "ec": "#1d4ed8",
        },
    ]
    if fexp:
        callout_specs.append({
            "unit_id": "FIRST_DF_CONTACT",
            "x": fexp[0],
            "y": fexp[1],
            "line1": "1ST DF CONTACT",
            "line2": f"s={rep.isv_exposure.first_df_exposure_s_km:.1f}km",
            "col": "#dc2626",
            "fc": "#fff1f2",
            "ec": "#dc2626",
        })
    for u in sorted(sittemp.units, key=lambda x: -x.hvt_score):
        if u.hvt_score >= 70.0 or u.doctrinal_slot in ("MDF_1ST_ECH", "GUARD", "CAR"):
            callout_specs.append({
                "unit_id": u.unit_id,
                "x": u.x,
                "y": u.y,
                "line1": u.short_label,
                "line2": f"{u.bda_pct:.0f}% | HVT {u.hvt_score:.0f}",
                "col": "#b91c1c",
                "fc": "#ffffff",
                "ec": "#fca5a5",
            })

    placed_callouts, label_metrics = place_non_overlapping_callouts(callout_specs, reserved_boxes, viewport, font_pt=7.4)
    for o in placed_callouts:
        is_special = o["unit_id"] in ("OPTIMAL_DML", "FIRST_DF_CONTACT", "FLANK_KEYHOLE")
        ax.annotate(
            f"{o['line1']}\n{o['line2']}",
            xy=(o["x"], o["y"]),
            xytext=(o["cx"], o["cy"]),
            fontsize=7.3 if is_special else 7.2,
            fontweight="bold",
            color=(
                "#0f172a"
                if o["unit_id"] == "OPTIMAL_DML"
                else ("#1e3a8a" if o["unit_id"] == "FLANK_KEYHOLE" else ("#991b1b" if o["unit_id"] == "FIRST_DF_CONTACT" else "#7f1d1d"))
            ),
            ha="center",
            va="center",
            arrowprops=dict(arrowstyle="-|>" if is_special else "-", color=o["col"], lw=1.1 if is_special else 0.8),
            bbox=dict(boxstyle="round,pad=0.16", fc=o["fc"], ec=o["ec"], lw=1.2 if is_special else 0.95, alpha=0.95),
            zorder=21 if is_special else 20,
        )

    ax.set_xlim(vx0, vx1)
    ax.set_ylim(vy0, vy1)
    ax.set_aspect("equal", adjustable="box")
    grid_m = 2000.0 if span_x <= 26500.0 else 5000.0
    xticks = np.arange(math.ceil(vx0 / grid_m) * grid_m, vx1 + 1, grid_m)
    yticks = np.arange(math.ceil(vy0 / grid_m) * grid_m, vy1 + 1, grid_m)
    ax.set_xticks(xticks)
    ax.set_yticks(yticks)
    ax.set_xticklabels([f"{int(x/1000):03d}" for x in xticks], fontsize=7.8)
    ax.set_yticklabels([f"{int(y/1000):04d}" for y in yticks], fontsize=7.8)
    ax.grid(color="#334155", alpha=0.22, lw=0.6, zorder=3)
    ax.set_xlabel(f"UTM 11N Easting (km, {int(grid_m/1000)} km Grid | ~1:{scale_denom:,})", fontsize=8.8, fontweight="bold")
    ax.set_ylabel(f"UTM 11N Northing (km, {int(grid_m/1000)} km Grid)", fontsize=8.8, fontweight="bold")

    # Right Sidebar Wargame Dashboard
    sax.add_patch(matplotlib.patches.FancyBboxPatch((0, 0), 1, 1, boxstyle="round,pad=0.015", fc="#f8fafc", ec="#cbd5e1", lw=1.3, transform=sax.transAxes))
    cy = 0.965
    g_col = "#15803d" if rep.all_hard_gates_passed else "#b91c1c"
    sax.text(0.04, cy, f"WARGAME QA: {'6/6 GATES PASS' if rep.all_hard_gates_passed else 'GATE FAIL'}", fontsize=9.8, fontweight="bold", color=g_col, transform=sax.transAxes)
    cy -= 0.030
    sax.text(0.04, cy, f"Verdict: {byp.verdict} | {rep.solve_ms:.0f} ms", fontsize=8.0, fontweight="bold", color="#1d4ed8", transform=sax.transAxes)
    cy -= 0.030

    gate_short = {
        "BLUE_ORBAT_PARITY": "ORBAT_PARITY",
        "RCP_FORCE_RATIO_FINITE": "RCP_RATIO",
        "DML_ZERO_DF_EXPOSURE": "DML_0%_DF",
        "BYPASS_PATH_VALID": "BYPASS_VALID",
        "BYPASS_EXPOSURE_MONOTONIC": "BYPASS_EXP",
        "COUNTERFIRE_DUEL_PHYSICS": "CF_DUEL_PHYS",
    }
    for g in rep.qa_gates:
        col_g = "#15803d" if g.passed else "#b91c1c"
        sax.text(0.04, cy, f"[{'PASS' if g.passed else 'FAIL'}] {gate_short.get(g.gate_id, g.gate_id)}: {g.metric[:24]}", fontsize=6.9, fontweight="bold", color=col_g, transform=sax.transAxes)
        cy -= 0.026

    cy -= 0.015
    rcp = rep.rcp
    sax.text(0.04, cy, f"RCP FORCE RATIO: {rcp.overall_force_ratio}:1 ({rcp.blue_total_wcp:.0f} vs {rcp.red_total_wcp:.0f})", fontsize=8.2, fontweight="bold", color="#0f172a", transform=sax.transAxes)
    cy -= 0.024
    sax.text(0.04, cy, f"{rcp.doctrinal_assessment}", fontsize=6.3, fontweight="bold", color="#b45309", transform=sax.transAxes)
    cy -= 0.028
    for p in rcp.pillars:
        pcol = "#15803d" if p.advantage == "BLUE_EDGE" else ("#b91c1c" if p.advantage == "OPFOR_EDGE" else "#475569")
        sax.text(0.04, cy, f"• {p.pillar[:13]:13s} {p.blue_wcp:5.0f}:{p.red_wcp:<5.0f} ({p.ratio:.2f}x)", fontsize=6.9, fontweight="bold", color=pcol, transform=sax.transAxes)
        cy -= 0.024

    cy -= 0.014
    cf = rcp.counterfire
    sax.text(0.04, cy, "COUNTERFIRE DUEL (DB 2)", fontsize=8.3, fontweight="bold", color="#991b1b", transform=sax.transAxes)
    cy -= 0.024
    sax.text(0.04, cy, f"Blue {cf.blue_system}: {cf.blue_range_km:.1f}km / {cf.blue_dwell_s:.0f}s dwell", fontsize=7.0, color="#1d4ed8", transform=sax.transAxes)
    cy -= 0.022
    sax.text(0.04, cy, f"Red  {cf.red_system}: {cf.red_range_km:.1f}km / {cf.red_dwell_s:.0f}s dwell", fontsize=7.0, color="#b91c1c", transform=sax.transAxes)
    cy -= 0.022
    sax.text(0.04, cy, f"-> {cf.verdict}", fontsize=6.4, fontweight="bold", color="#0f172a", transform=sax.transAxes)

    cy -= 0.030
    exp = rep.isv_exposure
    sax.text(0.04, cy, "ISV EXPOSURE & ASYMMETRIC BYPASS", fontsize=8.2, fontweight="bold", color="#0f172a", transform=sax.transAxes)
    cy -= 0.025
    sax.text(0.04, cy, f"Frontal DF Exposure: {exp.frontal_df_exposure_pct:.1f}% ({exp.risk_level})", fontsize=7.1, fontweight="bold", color="#b91c1c", transform=sax.transAxes)
    cy -= 0.023
    sax.text(0.04, cy, f"Bypass DF Exposure:  {byp.bypass_df_exposure_pct:.1f}% ({byp.verdict})", fontsize=7.1, fontweight="bold", color="#15803d", transform=sax.transAxes)
    cy -= 0.023
    sax.text(0.04, cy, f"Bypass: {byp.bypass_length_km:.1f}km ({byp.detour_ratio:.2f}x) | {byp.bypass_transit_min:.0f}m | Slp {byp.max_slope_traversed_deg:.1f}d", fontsize=6.8, color="#334155", transform=sax.transAxes)
    cy -= 0.021
    sax.text(0.04, cy, f"Keyhole: {byp.objective_keyhole_label}", fontsize=6.7, fontweight="bold", color="#1d4ed8", transform=sax.transAxes)
    if rep.tempo_intercept_audit:
        ta = rep.tempo_intercept_audit
        cy -= 0.021
        t_red_str = "IMPASS" if ta["red_impassable_at_objective"] else f"{ta['red_intercept_min']:.0f}m ({ta['tempo_margin_min']:+.0f}m)"
        resp_clean = str(ta["nearest_red_responder_label"]).replace(" (CAR)", " CAR")
        sax.text(
            0.04, cy,
            f"Tempo vs {resp_clean}: PostD {ta['blue_post_detect_min']:.0f}m vs {t_red_str}",
            fontsize=6.3, fontweight="bold",
            color="#15803d" if ta["intercept_verdict"] != "FIXING_REQUIRED_FOR_TEMPO" else "#b45309",
            transform=sax.transAxes,
        )

    if rep.bn_shaping_slice is not None:
        sl = rep.bn_shaping_slice
        cy -= 0.025
        sax.text(0.04, cy, "NESTED BN SHAPING SLICE", fontsize=7.8, fontweight="bold", color="#1d4ed8", transform=sax.transAxes)
        cy -= 0.020
        sax.text(0.04, cy, f"{sl.blue_unit_id} vs Guard/Lead TF: {sl.force_ratio:.2f}:1", fontsize=6.7, fontweight="bold", color="#0f172a", transform=sax.transAxes)
        cy -= 0.019
        sax.text(0.04, cy, f"WCP {sl.blue_total_wcp:.0f}:{sl.red_total_wcp:.0f} (Org {sl.organic_bn_only_red_unit_id}: {sl.organic_bn_only_ratio:.2f}:1)", fontsize=6.4, color="#334155", transform=sax.transAxes)

    if rep.cmbs_audit:
        ca = rep.cmbs_audit
        ew = ca["ew_c2_delta"]
        th = ca["thermal_standoff"]["summary"]
        aps = ca["lwr_aps_asymmetry"]
        bnd = ca["overwatch_bounding"]["blue_bypass_infiltration"]
        uav = ca["uav_shorad"]
        cy -= 0.025
        sax.text(0.04, cy, "CMBS v4.0 EW / THERMAL / APS / TEMPO", fontsize=7.6, fontweight="bold", color="#7c2d12", transform=sax.transAxes)
        cy -= 0.020
        sax.text(
            0.04, cy,
            f"EW T2->0: ATAK 0%->100% | FBCB2 40%->100% | Excal {'ON' if ew['excalibur_unlocked_by_ew_kill'] else 'OFF'}",
            fontsize=6.2, fontweight="bold", color="#0f172a", transform=sax.transAxes,
        )
        cy -= 0.019
        sax.text(
            0.04, cy,
            f"OPFOR >100m C2 P_share: {ew['opfor_dispersed_c2_intact']['p_share']*100:.0f}%->{ew['opfor_dispersed_c2_jammed']['p_share']*100:.0f}% (DF {ew['ew_active']['radio_df_detect_prob_per_tick']*100:.1f}%/tk)",
            fontsize=6.2, color="#334155", transform=sax.transAxes,
        )
        cy -= 0.019
        sax.text(
            0.04, cy,
            f"Thermal: Jav {th['blue_atgm_range_m']/1000:.1f}k / UAS {th['blue_uas_range_m']/1000:.1f}k vs Red {th['red_range_m']/1000:.1f}k (+{th['atgm_standoff_edge_m']/1000:.1f}k)",
            fontsize=6.2, color="#15803d", transform=sax.transAxes,
        )
        cy -= 0.019
        sax.text(
            0.04, cy,
            f"APS/LWR: Jav Top-Atk {aps['javelin_top_attack']['aps_bypass_prob']*100:.0f}% vs Flat {aps['flat_trajectory_at']['aps_bypass_prob']*100:.0f}% (Shtora 0%)",
            fontsize=6.2, color="#1d4ed8", transform=sax.transAxes,
        )
        cy -= 0.019
        sax.text(
            0.04, cy,
            f"Tempo Adv/Aslt/Dash: {bnd['ADVANCE']['transit_min']:.0f}/{bnd['ASSAULT']['transit_min']:.0f}/{bnd['DASH']['transit_min']:.0f}m (SimExp {bnd['ADVANCE']['simultaneous_exposed_force_pct']:.1f}%)",
            fontsize=6.2, color="#334155", transform=sax.transAxes,
        )
        cy -= 0.019
        pt_u = uav["blue_point_50m_active_shorad"]
        ar_u = uav["blue_area_350m_active_shorad"]
        sax.text(
            0.04, cy,
            f"UAS 50m/350m: {pt_u['raw_detect_prob']*100:.0f}%/{ar_u['raw_detect_prob']*100:.0f}% | SHORAD {pt_u['shorad_attrition_prob']*100:.0f}% ({'ABORT' if pt_u['mission_aborted'] else 'CLEAR'})",
            fontsize=6.2, fontweight="bold", color="#b91c1c" if pt_u["mission_aborted"] else "#15803d", transform=sax.transAxes,
        )

    fig.suptitle(
        f"PHASE 3 BLUE-VS-RED WARGAME // {rcp.blue_unit_id} vs {rcp.red_unit_id} ({rep.adaptation_phase} | {byp.bypass_flank_direction.replace('_', ' ')})",
        fontsize=11.3,
        fontweight="bold",
        color="#0f172a",
        y=0.965,
    )
    handles = [
        Line2D([0], [0], color="#475569", lw=1.9, ls="--", label="Frontal Blue Main AA"),
        Line2D([0], [0], color="#1d4ed8", lw=2.6, label="Red-Team Blue Bypass Route"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor="#15803d", ms=6.5, label=">18 deg Dismount Saddle Seg"),
        Line2D([0], [0], marker="*", color="w", markerfacecolor="#eab308", markeredgecolor="#0f172a", ms=11, label="Optimal ISV DML (0% DF)"),
        Line2D([0], [0], color="#dc2626", lw=2.2, label="Red Masked DF/ATGM Fans"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=5, fontsize=8.0, frameon=True, bbox_to_anchor=(0.38, 0.012))

    out_p = Path(out_png)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_p, dpi=150)
    plt.close(fig)

    meta = {
        "template_id": rep.wargame_id,
        "viewport": list(viewport),
        "fig_scale_denom": scale_denom,
        "grid_spacing_m": grid_m,
        "has_scalebar": True,
        "has_north_arrow": True,
        "has_milstd_symbols": True,
        "bp_arc_count": bp_arc_count,
        "has_operational_graphics": True,
        "plotted_nais": plotted_nais,
        "nai_pill_overlap_count": nai_pill_overlap_count,
        "rendered_aa_polylines": rendered_aa_polylines,
        "units": [{"unit_id": u.unit_id, "x": u.x, "y": u.y, "short_label": u.short_label, "doctrinal_slot": u.doctrinal_slot} for u in sittemp.units],
        **label_metrics,
    }
    Path(str(out_p) + ".meta.json").write_text(json.dumps(meta, indent=2))
    return out_p
