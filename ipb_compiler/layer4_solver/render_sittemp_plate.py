"""Step-4 Unified SITTEMP Printer-Ready Topographic Plate & GeoJSON Exporter."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_cache")
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, FancyArrowPatch, Polygon as MplPolygon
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
from ipb_compiler.tactics_engine.spotting_and_setup import CMX2_TRP_RADIUS_M, lookup_trp_metadata

_FUNC_COLOR = {
    "ACTION": "#dc2626",
    "RESERVE": "#7c3aed",
    "ENABLING": "#0369a1",
    "C2": "#1e293b",
}


def export_unified_geojson(sittemp: UnifiedSITTEMP, out_path: str | Path) -> Path:
    features = []
    for u in sittemp.units:
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [u.x, u.y]},
                "properties": {
                    "feature_class": "ORBAT_UNIT",
                    "unit_id": u.unit_id,
                    "short_label": u.short_label,
                    "echelon": u.echelon_id,
                    "functional_role": u.functional_role,
                    "doctrinal_slot": u.doctrinal_slot,
                    "equipment": u.equipment_summary,
                    "bda_pct": u.bda_pct,
                    "hvt_score": u.hvt_score,
                    "status": u.status,
                    "slope_p90_deg": u.slope_p90_deg,
                    "blue_flot_los_pct": u.blue_flot_los_pct,
                },
            }
        )
        if u.df_fan_xy:
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": [u.df_fan_xy]},
                    "properties": {"feature_class": "MASKED_DF_FAN", "unit_id": u.unit_id},
                }
            )
        if u.ada_fan_xy:
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": [u.ada_fan_xy]},
                    "properties": {"feature_class": "MASKED_ADA_FAN", "unit_id": u.unit_id},
                }
            )
    for g in sittemp.graphics:
        props_g: dict[str, Any] = {"feature_class": g.kind, "label": g.label, **g.meta}
        if g.kind in ("OP_MARKER", "TRP") and len(g.pts_xy) >= 1:
            gtype = "Point"
            coords: Any = [float(g.pts_xy[0][0]), float(g.pts_xy[0][1])]
            if g.kind == "TRP":
                trp_meta = lookup_trp_metadata(g.label, coords[0], coords[1]) or {}
                props_g.setdefault("trp_radius_m", trp_meta.get("trp_radius_m", CMX2_TRP_RADIUS_M))
                props_g.setdefault("zero_los_blind_pocket", trp_meta.get("zero_los_blind_pocket", True))
                for extra_k in ("defender_los_pct", "pocket_50m_los_pct", "tpi_m", "pocket_kind"):
                    if extra_k in trp_meta and extra_k not in props_g:
                        props_g[extra_k] = trp_meta[extra_k]
        elif g.kind in ("EA", "SUBSEQUENT_BP", "MINEFIELD_FIX", "MINEFIELD_TURN", "MINEFIELD_SCAT"):
            gtype = "Polygon"
            coords = [g.pts_xy]
        else:
            gtype = "LineString"
            coords = g.pts_xy
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": gtype, "coordinates": coords},
                "properties": props_g,
            }
        )
    for fs in getattr(sittemp, "footprint_summaries", []):
        if fs.hull_xy:
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": [fs.hull_xy]},
                    "properties": {
                        "feature_class": "BN_FOOTPRINT",
                        "unit_id": fs.unit_id,
                        "echelon": fs.echelon_id,
                        "doctrinal_slot": fs.doctrinal_slot,
                        "frontage_km": fs.frontage_km,
                        "depth_km": fs.depth_km,
                        "deployed_vehicles": fs.deployed_vehicles,
                        "expected_vehicles": fs.expected_vehicles,
                    },
                }
            )
    for sub in getattr(sittemp, "subunits", []):
        if sub.hull_xy:
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": [sub.hull_xy]},
                    "properties": {
                        "feature_class": "SUBUNIT_BP",
                        "subunit_id": sub.subunit_id,
                        "parent_unit_id": sub.parent_unit_id,
                        "short_label": sub.short_label,
                        "echelon": sub.echelon_id,
                        "branch_type": sub.branch_type,
                        "doctrinal_slot": sub.doctrinal_slot,
                        "vehicle_count": sub.vehicle_count,
                        "equipment": sub.equipment_summary,
                        "frontage_m": sub.frontage_m,
                        "depth_m": sub.depth_m,
                        "elev_m": getattr(sub, "elev_m", 0.0),
                        "tpi_m": getattr(sub, "tpi_m", 0.0),
                        "slope_p90_deg": getattr(sub, "slope_p90_deg", 0.0),
                        "ea_los_pct": getattr(sub, "ea_los_pct", 0.0),
                        "valley_relief_m": getattr(sub, "valley_relief_m", 0.0),
                        "road_connected_pct": getattr(sub, "road_connected_pct", 100.0),
                        "cover_score": getattr(sub, "cover_score", 0.0),
                        "concealment_score": getattr(sub, "concealment_score", 0.0),
                        "fallback_az_deg": getattr(sub, "fallback_az_deg", 0.0),
                        "iv_tier": getattr(sub, "iv_tier", 0),
                        "iv_rear_los_pct": getattr(sub, "iv_rear_los_pct", 100.0),
                        "hull_down_class": getattr(sub, "hull_down_class", "BLIND_DEFILADE"),
                        "javelin_crest": bool(getattr(sub, "javelin_crest", False)),
                        "hide_dist_m": float(getattr(sub, "hide_dist_m", 0.0)),
                        "turret_los_pct": float(getattr(sub, "turret_los_pct", 0.0)),
                        "hull_los_pct": float(getattr(sub, "hull_los_pct", 0.0)),
                    },
                }
            )
    for dv in getattr(sittemp, "vehicles", []):
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [dv.x, dv.y]},
                "properties": {
                    "feature_class": "INDIVIDUAL_VEHICLE",
                    "vehicle_uid": dv.vehicle_uid,
                    "parent_unit_id": dv.parent_unit_id,
                    "subunit_id": dv.subunit_id,
                    "vehicle_id": dv.vehicle_id,
                    "short_name": dv.short_name,
                    "veh_class": dv.veh_class,
                    "az_deg": dv.az_deg,
                    "slope_deg": dv.slope_deg,
                    "cover_score": getattr(dv, "cover_score", 0.0),
                    "tile_key": getattr(dv, "tile_key", ""),
                },
            }
        )

    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "name": sittemp.run_id,
                "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::26911"}},
                "properties": {
                    "ecoa_id": sittemp.ecoa_id,
                    "doctemp_id": sittemp.doctemp_id,
                    "adaptation_phase": sittemp.adaptation_phase,
                    "all_hard_gates_passed": sittemp.all_hard_gates_passed,
                    "mc_intercept_rate": sittemp.mc_intercept_rate,
                },
                "features": features,
            },
            indent=2,
        )
    )
    return out_p


def render_unified_sittemp_plate(
    sittemp: UnifiedSITTEMP,
    terrain: FortIrwinTerrainAdapter,
    db: IPBFoundationDB,
    out_png: str | Path,
) -> Path:
    """Render white-card 15.5x10.5 in 150 DPI Unified Step-4 SITTEMP with auto-shifted viewport & MIL-STD symbology."""
    txmin, tymin, txmax, tymax = terrain.bounds
    elev = terrain.elev_grid()
    ls = LightSource(azdeg=315, altdeg=38)
    hs = ls.hillshade(elev, vert_exag=2.0, dx=terrain.cell_size_m, dy=terrain.cell_size_m)

    fig = plt.figure(figsize=(15.5, 10.5), dpi=150)
    fig.patch.set_facecolor("#ffffff")
    # Main map panel left (0.045..0.720 = 10.4625 in wide x 8.715 in tall, aspect=1.20)
    ax = fig.add_axes([0.045, 0.08, 0.675, 0.83])
    sax = fig.add_axes([0.735, 0.08, 0.250, 0.83])
    sax.set_axis_off()

    focus_pts: list[tuple[float, float]] = [sittemp.ea_center_xy]
    for g in sittemp.graphics:
        if g.kind in ("PL_FEBA", "PL_HANDOVER") and g.pts_xy:
            mid = g.pts_xy[len(g.pts_xy) // 2]
            focus_pts.append(mid)
    viewport = compute_auto_shifted_viewport(
        [(u.x, u.y) for u in sittemp.units],
        focus_pts,
        terrain.bounds,
        target_aspect=1.20,
        min_span_m=17500.0,
        pad_frac=0.26,
    )
    vx0, vy0, vx1, vy1 = viewport
    span_x, span_y = vx1 - vx0, vy1 - vy0

    # Full-extent terrain raster cropped cleanly at render time via set_xlim/ylim (zero distortion)
    ax.imshow(hs, cmap="gray", extent=[txmin, txmax, tymin, tymax], origin="upper", alpha=0.56, zorder=1)
    ax.imshow(elev, cmap="terrain", extent=[txmin, txmax, tymin, tymax], origin="upper", alpha=0.20, zorder=2)
    ax.contour(terrain.grid_x, terrain.grid_y, elev, levels=np.arange(400.0, 1800.0, 50.0), colors="#475569", linewidths=0.45, alpha=0.22, zorder=2.5)

    # Subtle MSR lines
    for _, _, pts in terrain.msr_lines():
        arr = np.asarray(pts)
        ax.plot(arr[:, 0], arr[:, 1], color="#78350f", lw=1.0, alpha=0.48, zorder=3)

    # Highlight DB 3 ISV-Asymmetric Corridors inside viewport
    for r in db.get_isv_asymmetric_corridors():
        row = db.conn.execute("SELECT geometry_json FROM mobility_corridors WHERE mc_id=?", (r["mc_id"],)).fetchone()
        if not row:
            continue
        pts = np.asarray(json.loads(row[0]))
        if np.any((pts[:, 0] >= vx0) & (pts[:, 0] <= vx1) & (pts[:, 1] >= vy0) & (pts[:, 1] <= vy1)):
            ax.plot(pts[:, 0], pts[:, 1], color="#d97706", lw=2.3, ls="-.", alpha=0.86, zorder=4)

    # Terrain-Masked ADA umbrella & DF kill fans
    for u in sittemp.units:
        if u.ada_fan_xy:
            ax.add_patch(MplPolygon(u.ada_fan_xy, closed=True, facecolor="#0369a1", edgecolor="#0369a1", alpha=0.06, lw=1.0, ls="--", zorder=5))
        if u.df_fan_xy:
            col = _FUNC_COLOR.get(u.functional_role, "#dc2626")
            ax.add_patch(MplPolygon(u.df_fan_xy, closed=True, facecolor=col, edgecolor=col, alpha=0.11, lw=0.75, zorder=6))

    # Reconstructed Avenues of Approach (cleaned against hairpin reversals inside viewport)
    rendered_aa_polylines: list[list[list[float]]] = []
    me_vec = (-1.0, 0.0)
    for aa in sittemp.reconstructed_aas:
        clean_pts = clean_aa_display_polyline(aa.waypoints_xy, viewport, buf_m=1500.0)
        if len(clean_pts) < 2:
            continue
        rendered_aa_polylines.append([[round(p[0], 1), round(p[1], 1)] for p in clean_pts])
        arr = np.asarray(clean_pts)
        is_red = aa.faction == "OPFOR"
        is_me = aa.aa_id == sittemp.main_effort_aa_id
        col = "#991b1b" if is_red else ("#1d4ed8" if is_me else "#0284c7")
        lw = 2.8 if (is_me or is_red) else 1.4
        al = 0.92 if (is_me or is_red) else 0.58
        ls_aa = "--" if is_red else "-"
        ax.plot(arr[:, 0], arr[:, 1], color="#ffffff", lw=lw + 1.3, alpha=0.68, zorder=7)
        ax.plot(arr[:, 0], arr[:, 1], color=col, lw=lw, ls=ls_aa, alpha=al, zorder=8)
        ax.annotate("", xy=arr[-1], xytext=arr[-2], arrowprops=dict(arrowstyle="-|>,head_width=0.45,head_length=0.7", color=col, lw=lw), zorder=9)
        if is_me:
            dx_a, dy_a = arr[-1][0] - arr[-2][0], arr[-1][1] - arr[-2][1]
            na = math.hypot(dx_a, dy_a) or 1.0
            me_vec = (dx_a / na, dy_a / na)

    threat_angle_deg = math.degrees(math.atan2(-me_vec[1], -me_vec[0]))

    # Operational Graphics (check unit diamonds + Scalebar/NorthArrow footprints before placing PL_FEBA / PL_HANDOVER pills)
    reserved_boxes: list[tuple[float, float, float, float]] = [
        (vx0, vy0, vx0 + 0.255 * span_x, vy0 + 0.115 * span_y),
        (vx0, vy1 - 0.135 * span_y, vx0 + 0.105 * span_x, vy1),
    ]
    unit_pre_boxes = [
        (u.x - 0.028 * span_x, u.y - 0.028 * span_y, u.x + 0.028 * span_x, u.y + 0.036 * span_y)
        for u in sittemp.units
    ]

    def _pick_line_pill_spot(pts_arr: np.ndarray, hw: float, hh: float, dy_pref: float) -> tuple[float, float]:
        best_xy = (float(pts_arr[-1, 0]), float(pts_arr[-1, 1]) + dy_pref)
        best_ov = float("inf")
        n_pts = len(pts_arr)
        fracts = (0.95, 0.80, 0.65, 0.50, 0.35, 0.20, 0.05)
        for fr in fracts:
            idx = min(n_pts - 1, max(0, int(round(fr * (n_pts - 1)))))
            for dy_s in (dy_pref, -dy_pref, 2.0 * dy_pref, -2.0 * dy_pref):
                cx = max(vx0 + hw + 0.02 * span_x, min(vx1 - hw - 0.02 * span_x, float(pts_arr[idx, 0])))
                cy = max(vy0 + hh + 0.025 * span_y, min(vy1 - hh - 0.025 * span_y, float(pts_arr[idx, 1]) + dy_s))
                cbox = (cx - hw, cy - hh, cx + hw, cy + hh)
                ov = 0.0
                for rb in reserved_boxes + unit_pre_boxes:
                    ix = max(0.0, min(cbox[2], rb[2]) - max(cbox[0], rb[0]))
                    iy = max(0.0, min(cbox[3], rb[3]) - max(cbox[1], rb[1]))
                    ov += ix * iy
                if ov < best_ov:
                    best_ov = ov
                    best_xy = (cx, cy)
                    if ov == 0.0:
                        return best_xy
        return best_xy

    for g in sittemp.graphics:
        pts = np.asarray(g.pts_xy)
        if g.kind == "PL_FEBA":
            ax.plot(pts[:, 0], pts[:, 1], color="#b91c1c", lw=2.3, ls="--", zorder=10)
            lx, ly = _pick_line_pill_spot(pts, 0.062 * span_x, 0.024 * span_y, 0.022 * span_y)
            ax.text(lx, ly, g.label, fontsize=7.6, fontweight="bold", color="#b91c1c", ha="center", va="center", bbox=dict(fc="#ffffff", ec="#b91c1c", pad=1.5), zorder=11)
            reserved_boxes.append((lx - 0.062 * span_x, ly - 0.024 * span_y, lx + 0.062 * span_x, ly + 0.024 * span_y))
        elif g.kind == "PL_HANDOVER":
            ax.plot(pts[:, 0], pts[:, 1], color="#0f766e", lw=2.1, ls="-.", zorder=10)
            lx, ly = _pick_line_pill_spot(pts[::-1], 0.072 * span_x, 0.024 * span_y, -0.022 * span_y)
            ax.text(lx, ly, g.label, fontsize=7.6, fontweight="bold", color="#0f766e", ha="center", va="center", bbox=dict(fc="#ffffff", ec="#0f766e", pad=1.5), zorder=11)
            reserved_boxes.append((lx - 0.072 * span_x, ly - 0.024 * span_y, lx + 0.072 * span_x, ly + 0.024 * span_y))
        elif g.kind in ("OBSTACLE_BELT", "AT_DITCH"):
            ax.plot(pts[:, 0], pts[:, 1], color="#15803d", lw=2.6, ls="-" if g.kind == "AT_DITCH" else ":", zorder=10)
        elif g.kind in ("MINEFIELD_FIX", "MINEFIELD_TURN", "MINEFIELD_SCAT"):
            is_sc = g.kind == "MINEFIELD_SCAT"
            ax.add_patch(
                MplPolygon(
                    g.pts_xy,
                    closed=True,
                    facecolor="#16a34a",
                    edgecolor="#15803d",
                    lw=1.4,
                    ls="--" if is_sc else "-",
                    alpha=0.14 if is_sc else 0.24,
                    zorder=10,
                )
            )
        elif g.kind == "OBSTACLE_EFFECT":
            ax.plot(pts[:, 0], pts[:, 1], color="#15803d", lw=1.8, zorder=10)
        elif g.kind == "EA":
            ax.add_patch(MplPolygon(g.pts_xy, closed=True, facecolor="#f59e0b", edgecolor="#b45309", lw=1.6, ls="--", alpha=0.14, zorder=9))
            cen_g = (g.meta or {}).get("center_xy")
            ea_lx, ea_ly = (float(cen_g[0]), float(cen_g[1])) if isinstance(cen_g, (list, tuple)) and len(cen_g) >= 2 else (sittemp.ea_center_xy[0], sittemp.ea_center_xy[1])
            ax.text(ea_lx, ea_ly, g.label or "EA", fontsize=9.0, fontweight="bold", color="#92400e", ha="center", va="center", zorder=11)
            reserved_boxes.append((ea_lx - 0.032 * span_x, ea_ly - 0.02 * span_y, ea_lx + 0.032 * span_x, ea_ly + 0.02 * span_y))
        elif g.kind == "MISSION_TASK":
            ax.annotate("", xy=pts[-1], xytext=pts[0], arrowprops=dict(arrowstyle="-|>,head_width=0.38,head_length=0.6", color="#b91c1c", lw=1.6), zorder=11)
        elif g.kind == "COUNTERATTACK_AXIS":
            cov_pts = (g.meta or {}).get("ab2_covered_waypoints_xy")
            if isinstance(cov_pts, list) and len(cov_pts) >= 2:
                cpts = np.asarray(cov_pts, dtype=float)
                ax.plot(cpts[:, 0], cpts[:, 1], color="#ffffff", lw=3.8, ls="--", alpha=0.85, zorder=10.8)
                ax.plot(cpts[:, 0], cpts[:, 1], color="#7c3aed", lw=2.1, ls="--", zorder=11)
                tail_pt = tuple(cpts[-2])
                for idx_seg in range(len(cpts) - 2, -1, -1):
                    if math.hypot(float(cpts[-1, 0] - cpts[idx_seg, 0]), float(cpts[-1, 1] - cpts[idx_seg, 1])) >= 50.0:
                        tail_pt = (float(cpts[idx_seg, 0]), float(cpts[idx_seg, 1]))
                        break
                ax.annotate("", xy=tuple(cpts[-1]), xytext=tail_pt, arrowprops=dict(arrowstyle="->,head_width=0.5,head_length=0.8", color="#7c3aed", lw=2.1), zorder=11.1)
                lane_xy = (g.meta or {}).get("obstacle_lane_xy")
                if isinstance(lane_xy, (list, tuple)) and len(lane_xy) >= 2:
                    ax.plot(float(lane_xy[0]), float(lane_xy[1]), marker="s", ms=6.0, color="#ffffff", markeredgecolor="#15803d", markeredgewidth=1.4, zorder=11.15)
                    ax.text(float(lane_xy[0]), float(lane_xy[1]) + 0.015 * span_y, "GAP", fontsize=6.4, fontweight="bold", color="#15803d", ha="center", va="bottom", zorder=11.2)
                exp_frac = (g.meta or {}).get("ab2_covered_exposed_frac")
                fast_frac = (g.meta or {}).get("ab2_fast_exposed_frac")
                if exp_frac is not None:
                    cov_pct = round(100.0 * float(exp_frac))
                    if fast_frac is not None and abs(float(fast_frac) - float(exp_frac)) >= 0.03:
                        pill_lbl = f"CATK COV ({cov_pct}% vs {round(100.0 * float(fast_frac))}% exp)"
                    else:
                        pill_lbl = f"CATK COV ({cov_pct}% exp)"
                    lx, ly = _pick_line_pill_spot(cpts, 0.095 * span_x, 0.022 * span_y, 0.024 * span_y)
                    ax.text(lx, ly, pill_lbl, fontsize=7.0, fontweight="bold", color="#6d28d9", ha="center", va="center", bbox=dict(fc="#ffffff", ec="#7c3aed", pad=1.4), zorder=11.2)
                    reserved_boxes.append((lx - 0.095 * span_x, ly - 0.022 * span_y, lx + 0.095 * span_x, ly + 0.022 * span_y))
            else:
                ax.annotate("", xy=pts[-1], xytext=pts[0], arrowprops=dict(arrowstyle="->,head_width=0.5,head_length=0.8", color="#7c3aed", lw=2.2, ls="--"), zorder=11)
        elif g.kind == "SEAM":
            ax.plot(pts[:, 0], pts[:, 1], color="#475569", lw=1.3, ls=":", zorder=9)

    # Key terrain markers inside viewport
    for kt in terrain.key_terrain_points():
        if vx0 + 0.02 * span_x <= kt.x <= vx1 - 0.04 * span_x and vy0 + 0.02 * span_y <= kt.y <= vy1 - 0.02 * span_y:
            ax.plot(kt.x, kt.y, marker="^", ms=6.2, color="#0f172a", markeredgecolor="#ffffff", markeredgewidth=0.8, zorder=12)
            ax.text(kt.x + 0.012 * span_x, kt.y - 0.012 * span_y, f"{kt.designator} {kt.name.split()[0]}", fontsize=6.6, fontweight="bold", color="#0f172a", zorder=12)
            reserved_boxes.append((kt.x - 0.01 * span_x, kt.y - 0.025 * span_y, kt.x + 0.085 * span_x, kt.y + 0.012 * span_y))

    # Sub-unit Battle Position footprints & Individual Vehicles
    unit_role_map = {u.unit_id: u.functional_role for u in sittemp.units}
    for sub in getattr(sittemp, "subunits", []):
        if len(sub.hull_xy) >= 3:
            col_s = _FUNC_COLOR.get(unit_role_map.get(sub.parent_unit_id, "ACTION"), "#b91c1c")
            ax.add_patch(
                MplPolygon(
                    sub.hull_xy,
                    closed=True,
                    facecolor=col_s,
                    edgecolor=col_s,
                    alpha=0.07,
                    lw=0.85,
                    ls="--",
                    zorder=10.5,
                )
            )
    veh_list = getattr(sittemp, "vehicles", [])
    if veh_list:
        vx_arr = [v.x for v in veh_list]
        vy_arr = [v.y for v in veh_list]
        vc_arr = [_FUNC_COLOR.get(unit_role_map.get(v.parent_unit_id, "ACTION"), "#991b1b") for v in veh_list]
        ax.scatter(vx_arr, vy_arr, s=9, c=vc_arr, edgecolors="#ffffff", linewidths=0.35, alpha=0.88, zorder=11.5)

    # MIL-STD-2525D Unit Symbols + BP Goose-Eggs
    bp_arc_count = 0
    for u in sittemp.units:
        col = _FUNC_COLOR.get(u.functional_role, "#b91c1c")
        if u.hpd90_radius_m > 0:
            ax.add_patch(Circle((u.x, u.y), u.hpd90_radius_m, fill=False, edgecolor=col, lw=0.9, ls=":", alpha=0.52, zorder=12))
        has_bp = draw_milstd_unit_symbol(
            ax, u.x, u.y, u.branch_type, u.echelon_id, u.doctrinal_slot, col, u.status, u.bda_pct, span_x, threat_angle_deg=threat_angle_deg
        )
        if has_bp:
            bp_arc_count += 1
        reserved_boxes.append((u.x - 0.024 * span_x, u.y - 0.024 * span_y, u.x + 0.024 * span_x, u.y + 0.032 * span_y))

    # Draw Quadrant NAI boxes & pills AFTER unit/EA/KT/line pills so NAI labels never collide with symbols
    plotted_nais, nai_res_boxes = draw_quadrant_nais(ax, db, viewport, forbidden_boxes=reserved_boxes)
    nai_pill_overlap_count = sum(
        1
        for nb in nai_res_boxes
        if any(max(0.0, min(nb[2], rb[2]) - max(nb[0], rb[0])) * max(0.0, min(nb[3], rb[3]) - max(nb[1], rb[1])) > 0.0 for rb in reserved_boxes)
    )
    reserved_boxes.extend(nai_res_boxes)

    # Scale Bar & North Arrow
    scale_denom = draw_scalebar_and_north_arrow(ax, viewport, ax_width_in=10.4625)

    # Zero-Overlap Callouts
    callout_specs = []
    for u in sorted(sittemp.units, key=lambda x: -x.hvt_score):
        col = _FUNC_COLOR.get(u.functional_role, "#b91c1c")
        pin_tag = " [CONF]" if u.status == "confirmed" else ""
        eq_short = u.equipment_summary.split(",")[0]
        callout_specs.append({
            "unit_id": u.unit_id,
            "x": u.x,
            "y": u.y,
            "line1": f"{u.short_label}{pin_tag}",
            "line2": f"{eq_short} | {u.bda_pct:.0f}%",
            "col": col,
            "fc": "#fef9c3" if u.status == "confirmed" else "#ffffff",
            "ec": "#ca8a04" if u.status == "confirmed" else col,
        })

    placed_callouts, label_metrics = place_non_overlapping_callouts(callout_specs, reserved_boxes, viewport, font_pt=7.4)
    for o in placed_callouts:
        ax.annotate(
            f"{o['line1']}\n{o['line2']}",
            xy=(o["x"], o["y"]),
            xytext=(o["cx"], o["cy"]),
            ha="center",
            va="center",
            fontsize=7.4,
            fontweight="bold",
            color="#0f172a",
            arrowprops=dict(arrowstyle="-", color=o["col"], lw=0.85, alpha=0.82),
            bbox=dict(boxstyle="round,pad=0.18", fc=o["fc"], ec=o["ec"], lw=1.05, alpha=0.94),
            zorder=21,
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

    # Right Sidebar Card (8 Hard Gates + ISV Audit + Top 6 HVTs)
    sax.add_patch(matplotlib.patches.FancyBboxPatch((0, 0), 1, 1, boxstyle="round,pad=0.015", fc="#f8fafc", ec="#cbd5e1", lw=1.3, transform=sax.transAxes))
    cy = 0.965
    status_col = "#15803d" if sittemp.all_hard_gates_passed else "#b91c1c"
    pass_cnt = sum(1 for g in sittemp.qa_gates if g.passed)
    status_lbl = f"{pass_cnt}/{len(sittemp.qa_gates)} HARD GATES PASS" if sittemp.all_hard_gates_passed else "GATE FAILURE"
    sax.text(0.04, cy, f"UNIFIED QA: {status_lbl}", fontsize=9.8, fontweight="bold", color=status_col, transform=sax.transAxes)
    cy -= 0.030
    sax.text(0.04, cy, f"MC Intercept (20x): {sittemp.mc_intercept_rate:.0f}% | Frame {span_x/1000:.1f}x{span_y/1000:.1f}km", fontsize=8.0, fontweight="bold", color="#0f172a", transform=sax.transAxes)
    cy -= 0.030
    for g in sittemp.qa_gates:
        gcol = "#15803d" if g.passed else "#b91c1c"
        mark = "PASS" if g.passed else "FAIL"
        sax.text(0.04, cy, f"[{mark}] {g.gate_id}: {g.metric}", fontsize=6.7, fontweight="bold", color=gcol, transform=sax.transAxes)
        cy -= 0.0225

    cy -= 0.018
    sax.text(0.04, cy, f"ISV-ASYMMETRIC AUDIT ({len(sittemp.uncovered_isv_corridors)} UNCOVERED)", fontsize=8.8, fontweight="bold", color="#b45309", transform=sax.transAxes)
    cy -= 0.028
    if not sittemp.uncovered_isv_corridors:
        sax.text(0.05, cy, "All local ISV saddles covered by >=25% DF LOS", fontsize=7.4, color="#15803d", transform=sax.transAxes)
        cy -= 0.028
    else:
        for uc in sittemp.uncovered_isv_corridors[:5]:
            nm = uc["name"][:31]
            sax.text(0.05, cy, f"• {nm} ({uc['max_red_cov']*100:.0f}%)", fontsize=7.3, color="#92400e", transform=sax.transAxes)
            cy -= 0.027

    cy -= 0.018
    sax.text(0.04, cy, "TOP 6 PLACED HVTs (ORBAT SLANT)", fontsize=8.8, fontweight="bold", color="#991b1b", transform=sax.transAxes)
    cy -= 0.030
    for idx, hvt in enumerate(sorted(sittemp.units, key=lambda x: -x.hvt_score)[:6], 1):
        sax.text(0.04, cy, f"{idx}. [{hvt.hvt_score:.0f}] {hvt.short_label} ({hvt.bda_pct:.0f}%)", fontsize=7.5, fontweight="bold", color="#0f172a", transform=sax.transAxes)
        cy -= 0.024
        sax.text(0.07, cy, f"{hvt.equipment_summary[:34]} | FLOT LOS {hvt.blue_flot_los_pct:.0f}%", fontsize=6.9, color="#475569", transform=sax.transAxes)
        cy -= 0.028

    cy -= 0.014
    sax.text(0.04, cy, "ACTIVE DB4 AVENUES (BLUE / OPFOR)", fontsize=8.5, fontweight="bold", color="#1d4ed8", transform=sax.transAxes)
    cy -= 0.028
    for aa in sittemp.reconstructed_aas[:4]:
        nm = aa.aa_id.replace("AA_", "")
        sax.text(0.05, cy, f"• {nm}: ISV {aa.isv_transit_min:.0f}m | APC {aa.apc_transit_min:.0f}m", fontsize=7.1, color="#334155", transform=sax.transAxes)
        cy -= 0.025

    fig.suptitle(
        f"STEP-4 UNIFIED SITTEMP // {sittemp.ecoa_id}: {sittemp.root_designation} ({sittemp.doctemp_id} | {sittemp.adaptation_phase} | Anchor {sittemp.anchor_kt_id})",
        fontsize=11.3,
        fontweight="bold",
        color="#0f172a",
        y=0.965,
    )
    handles = [
        Line2D([0], [0], color="#1d4ed8", lw=2.6, label="Main Effort Blue AA (DB4)"),
        Line2D([0], [0], color="#d97706", lw=2.2, ls="-.", label="ISV-Asymmetric Saddle (DB3)"),
        Line2D([0], [0], color="#b91c1c", lw=2.2, ls="--", label="PL FEBA / Crimson Masked DF Fans"),
        Line2D([0], [0], color="#7c3aed", lw=2.0, ls="-.", label="PL Handover / CATK Axis"),
        Line2D([0], [0], color="#0369a1", lw=1.6, ls="--", label="Masked ADA + BP Arcs"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=5, fontsize=8.0, frameon=True, bbox_to_anchor=(0.38, 0.012))

    out_p = Path(out_png)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_p, dpi=150)
    plt.close(fig)

    man_slots = {"MDF_1ST_ECH", "MDF_DEPTH", "GUARD", "MBZ_DEF_BN", "DISRUPTION", "CONTACT", "SHIELDING", "FIXING_TK", "ASSAULT_TK", "EXPLOIT_TK", "FIXING_FORCE"}
    sup_slots = {"DS_ARTY", "MRL", "TOC", "EW_UAS"}
    min_man_bn_m = float("inf")
    min_bz_sz_m = float("inf")
    for ia in range(len(sittemp.units)):
        for ib in range(ia + 1, len(sittemp.units)):
            ua, ub = sittemp.units[ia], sittemp.units[ib]
            d_ab = math.hypot(ua.x - ub.x, ua.y - ub.y)
            a_mbn = (ua.doctrinal_slot in man_slots) and (ua.echelon_id in ("MIBN_AGMR", "BN"))
            b_mbn = (ub.doctrinal_slot in man_slots) and (ub.echelon_id in ("MIBN_AGMR", "BN"))
            if a_mbn and b_mbn:
                min_man_bn_m = min(min_man_bn_m, d_ab)
            if (a_mbn and ub.doctrinal_slot in sup_slots) or (b_mbn and ua.doctrinal_slot in sup_slots):
                min_bz_sz_m = min(min_bz_sz_m, d_ab)
    fsums = getattr(sittemp, "footprint_summaries", [])
    bn_frontages_km = {
        s.unit_id: {"frontage_km": s.frontage_km, "depth_km": s.depth_km, "deployed": s.deployed_vehicles, "expected": s.expected_vehicles}
        for s in fsums
        if s.echelon_id in ("MIBN_AGMR", "BN", "DTG_RECON", "CO")
    }
    meta = {
        "template_id": sittemp.ecoa_id,
        "is_attack": sittemp.doctemp_id in ("BTG_INTEGRATED_ATTACK", "BTG_DISPERSED_ATTACK", "MIBN_RECON_ATTACK"),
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
        "bn_frontage_metrics": {
            "min_maneuver_bn_m": round(min_man_bn_m, 1) if min_man_bn_m < 1e8 else None,
            "min_bz_sz_m": round(min_bz_sz_m, 1) if min_bz_sz_m < 1e8 else None,
            "total_vehicles_deployed": sum(s.deployed_vehicles for s in fsums),
            "total_vehicles_expected": sum(s.expected_vehicles for s in fsums),
            "bn_frontages_km": bn_frontages_km,
            "qa_gates": {g.gate_id: {"passed": g.passed, "metric": g.metric, "detail": g.detail} for g in sittemp.qa_gates},
        },
        "units": [{"unit_id": u.unit_id, "x": u.x, "y": u.y, "short_label": u.short_label, "doctrinal_slot": u.doctrinal_slot} for u in sittemp.units],
        **label_metrics,
    }
    Path(str(out_p) + ".meta.json").write_text(json.dumps(meta, indent=2))
    return out_p
