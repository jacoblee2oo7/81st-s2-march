"""Phase 4 Campaign Storyboard, 96-Hr Slant/RCP/Exposure Chart, and Multi-Phase GeoJSON Exporter."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource
import numpy as np

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.tactical_cartography import (
    clean_aa_display_polyline,
    compute_auto_shifted_viewport,
    draw_milstd_unit_symbol,
    draw_scalebar_and_north_arrow,
    place_non_overlapping_callouts,
)
from ipb_compiler.layer4b_eventtemp.eventtemp_solver import utm11n_to_mgrs
from ipb_compiler.layer6_campaign.campaign_engine import (
    CampaignExecutionReport,
    CampaignPhaseResult,
    build_multi_echelon_campaign_schedule,
)

_PHASE_DISPLAY_LABELS: dict[str, str] = {
    "P0_D0_SEC_ZONE": "D+0 Whale",
    "P1_D1_MAIN_DEFENSE": "D+1 Central",
    "P2_D2_TANK_CATK": "D+2 24th Tank",
    "P3_D3_MTZD_RELIEF": "D+3 Granite",
}


_PHASE_SHORT_TITLES: dict[int, str] = {
    0: "Whale Security Zone",
    1: "Central Razish Main Def",
    2: "24th Tank Counter-Fight",
    3: "Granite Pass vs 12th MTZD",
}


def _compact_bn_strip(pr: CampaignPhaseResult) -> str:
    """Format crisp 2-line Red-First / Role-Generic S2 seam & capability summary below each storyboard panel."""
    if not pr.bn_daily_slices:
        return ""
    by_row = {s.red_system_row: s for s in pr.bn_daily_slices}

    def _short_cap(cap: str) -> str:
        return (
            cap.replace("1x ISV BN (", "ISV ")
            .replace(")", "")
            .replace("Fixing / CAR-Pin", "Fix/Pin")
            .replace("Fixing / Crossfire", "Fix/Xfire")
            .replace("Crossfire Ambush", "Xfire")
            .replace("Flank Channel", "Channel")
            .replace("Flank Screen", "Screen")
            .replace("MBCT Recon Sqdn", "Recon Sqdn")
            .replace("DS FA BN (Counter-EW / SEAD)", "DS FA")
            .replace("DS FA BN (Counterfire / SEAD)", "DS FA")
        )

    line1_parts: list[str] = []
    for rid in ("RED_PRIMARY_WALL", "RED_ADJACENT_FLANK", "RED_DEPTH_AND_CAR"):
        sl = by_row.get(rid)
        if not sl:
            continue
        asp = (
            sl.red_aspect_label.replace(" & Obstacles", "")
            .replace(" & Tank CAR", " & CAR")
            .replace("Central Wall", "Center")
            .replace("Depth APC Reserve", "Depth APC")
            .replace(" Wave", "")
        )
        line1_parts.append(f"{asp}: {_short_cap(sl.blue_capability_label)} ({sl.rcp_ratio_end:.1f}:1)")

    line2_parts: list[str] = []
    prim = by_row.get("RED_PRIMARY_WALL")
    if prim and prim.combined_mass_rcp_end is not None:
        base_note = prim.s2_generic_effort_note.split(" (")[0].replace("2x ISV BN ", "2x ISV ")
        line2_parts.append(f"{base_note} ({prim.combined_mass_rcp_end:.1f}:1)")
    for rid, lbl in (("RED_RECON_SCREEN", "Recon"), ("RED_EW_FIRES_AD", "EW/FA/AD")):
        sl = by_row.get(rid)
        if sl:
            line2_parts.append(f"{lbl}: {_short_cap(sl.blue_capability_label)} ({sl.rcp_ratio_end:.1f}:1)")

    line1 = " | ".join(line1_parts)
    line2 = " | ".join(line2_parts)
    return f"{line1}\n{line2}" if line2 else line1


def render_campaign_storyboard(
    phase_results: Sequence[CampaignPhaseResult],
    terrain: FortIrwinTerrainAdapter,
    db: IPBFoundationDB,
    out_path: str | Path,
) -> Path:
    """Render 2x2 multi-phase NTC storyboard with auto-shifted viewports & zero-overlap callouts."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    fig, axes = plt.subplots(2, 2, figsize=(16.0, 9.6), dpi=150)
    fig.patch.set_facecolor("#ffffff")
    axes_flat = list(axes.flat)

    bounds = terrain.bounds
    xmin, ymin, xmax, ymax = bounds
    extent = [xmin, xmax, ymin, ymax]
    el = terrain.elev_grid()
    ls = LightSource(azdeg=315, altdeg=38)
    hs = ls.hillshade(el, vert_exag=2.0, dx=terrain.cell_size_m, dy=terrain.cell_size_m)
    roads = terrain.msr_lines()

    for idx, ax in enumerate(axes_flat):
        if idx >= len(phase_results):
            ax.axis("off")
            continue
        pr = phase_results[idx]
        st = pr.sittemp
        wg = pr.wargame
        dml = wg.isv_exposure.optimal_dml_xy

        # Phase-specific auto-shifted viewport capturing 100% of enemy units + DML + EA cleanly
        vp = compute_auto_shifted_viewport(
            [(u.x, u.y) for u in st.units],
            [dml, st.ea_center_xy],
            bounds,
            target_aspect=1.45,
            min_span_m=18000.0,
            pad_frac=0.18,
        )
        vx0, vy0, vx1, vy1 = vp
        span_x, span_y = vx1 - vx0, vy1 - vy0

        ax.imshow(hs, extent=extent, origin="upper", cmap="gray", vmin=0.15, vmax=0.95, alpha=0.58, zorder=1)
        ax.imshow(el, extent=extent, origin="upper", cmap="terrain", alpha=0.22, zorder=2)
        ax.contour(terrain.grid_x, terrain.grid_y, el, levels=np.arange(400.0, 1800.0, 50.0), colors="#475569", linewidths=0.40, alpha=0.20, zorder=2.5)

        for _, _, rpts in roads:
            rx, ry = zip(*rpts)
            ax.plot(rx, ry, color="#78350f", lw=0.65, alpha=0.45, zorder=4)

        # Red masked DF fans for live units
        for u in st.units:
            if len(u.df_fan_xy) >= 4:
                px, py = zip(*u.df_fan_xy)
                ax.fill(px, py, color="#ef4444", alpha=0.14, zorder=6)
                ax.plot(px, py, color="#dc2626", lw=0.55, alpha=0.45, zorder=6)

        # Blue frontal Main Effort AA (cleaned against hairpins) & Wargame Bypass route
        me_aa = next((a for a in st.reconstructed_aas if a.aa_id == st.main_effort_aa_id), st.reconstructed_aas[0])
        clean_me = clean_aa_display_polyline(me_aa.waypoints_xy, vp, buf_m=1500.0)
        me_vec = (-1.0, 0.0)
        if len(clean_me) >= 2:
            bx, by = zip(*clean_me)
            ax.plot(bx, by, color="#475569", lw=1.6, ls="--", alpha=0.85, zorder=9, label="Frontal AA")
            dx_a, dy_a = clean_me[-1][0] - clean_me[-2][0], clean_me[-1][1] - clean_me[-2][1]
            na = math.hypot(dx_a, dy_a) or 1.0
            me_vec = (dx_a / na, dy_a / na)
        threat_angle_deg = math.degrees(math.atan2(-me_vec[1], -me_vec[0]))

        if wg.bypass_audit.bypass_path_xy:
            bpx, bpy = zip(*wg.bypass_audit.bypass_path_xy)
            ax.plot(bpx, bpy, color="#1d4ed8", lw=2.3, zorder=11, label="ISV Bypass Route")

        # Phase lines (FEBA & Handover)
        for g in st.graphics:
            if g.kind == "PL_FEBA" and len(g.pts_xy) >= 2:
                gx, gy = zip(*g.pts_xy)
                ax.plot(gx, gy, color="#991b1b", lw=1.7, ls="-.", zorder=10)
            elif g.kind == "PL_HANDOVER" and len(g.pts_xy) >= 2:
                gx, gy = zip(*g.pts_xy)
                ax.plot(gx, gy, color="#7e22ce", lw=1.3, ls=":", zorder=10)

        # MIL-STD-2525D Unit symbols + reserved footprints
        reserved_boxes: list[tuple[float, float, float, float]] = [
            (vx0, vy0, vx0 + 0.255 * span_x, vy0 + 0.115 * span_y),
            (vx0, vy1 - 0.135 * span_y, vx0 + 0.105 * span_x, vy1),
        ]
        for u in st.units:
            col_u = "#b91c1c"
            draw_milstd_unit_symbol(
                ax,
                u.x,
                u.y,
                u.branch_type,
                u.echelon_id,
                u.doctrinal_slot,
                col_u,
                u.status,
                u.bda_pct,
                span_x * 0.92,
                threat_angle_deg=threat_angle_deg,
            )
            reserved_boxes.append((u.x - 0.025 * span_x, u.y - 0.025 * span_y, u.x + 0.025 * span_x, u.y + 0.032 * span_y))

        ax.plot(dml[0], dml[1], marker="*", ms=12.0, color="#eab308", markeredgecolor="#0f172a", markeredgewidth=0.9, zorder=17)
        reserved_boxes.append((dml[0] - 0.026 * span_x, dml[1] - 0.026 * span_y, dml[0] + 0.026 * span_x, dml[1] + 0.026 * span_y))

        draw_scalebar_and_north_arrow(ax, vp, ax_width_in=7.2)

        # Zero-overlap single-line labels for key / confirmed / destroyed units
        callout_specs: list[dict[str, Any]] = []
        for u in sorted(st.units, key=lambda x: (0 if x.status == "confirmed" else (1 if x.bda_pct <= 15.0 else 2), -x.hvt_score)):
            show_lbl = (u.status == "confirmed") or (u.bda_pct <= 15.0) or (u.doctrinal_slot in ("MDF_1ST_ECH", "GUARD", "CAR", "DS_ARTY"))
            if not show_lbl:
                continue
            tag = u.short_label.replace(" [Att]", "")
            if u.status == "confirmed":
                tag = f"{tag} [PIN]"
                fc, ec, tc, col_l = "#fef9c3", "#ca8a04", "#713f12", "#ca8a04"
            elif u.bda_pct <= 15.0:
                tag = f"{tag} [DEST {u.bda_pct:.0f}%]"
                fc, ec, tc, col_l = "#f1f5f9", "#475569", "#334155", "#475569"
            else:
                fc, ec, tc, col_l = "#ffffff", "#fca5a5", "#7f1d1d", "#b91c1c"
            # Account for narrower 2x2 subplot width/height so callout solver enforces true pixel footprint & frame margins
            padded_w = tag + (" " * int(round(len(tag) * 0.90 + 5)))
            callout_specs.append({
                "unit_id": u.unit_id,
                "x": u.x,
                "y": u.y,
                "display_text": tag,
                "line1": padded_w,
                "line2": ".",
                "fc": fc,
                "ec": ec,
                "tc": tc,
                "col": col_l,
            })

        placed_callouts, _ = place_non_overlapping_callouts(callout_specs, reserved_boxes, vp, font_pt=6.2)
        for o in placed_callouts:
            ax.annotate(
                o["display_text"],
                xy=(o["x"], o["y"]),
                xytext=(o["cx"], o["cy"]),
                fontsize=6.2,
                fontweight="bold",
                color=o["tc"],
                ha="center",
                va="center",
                arrowprops=dict(arrowstyle="-", color=o["col"], lw=0.8),
                bbox=dict(boxstyle="round,pad=0.14", fc=o["fc"], ec=o["ec"], lw=0.95, alpha=0.94),
                zorder=18,
            )

        trig_dps = [d.dp_id.split("_")[0] for d in pr.decision_points if d.triggered]
        dp_str = ",".join(trig_dps) if trig_dps else "NONE"
        short_title = _PHASE_SHORT_TITLES.get(pr.phase_idx, pr.phase_label)
        day_pref = f"{pr.day_code}: " if pr.day_code else ""
        adapt_short = "Adapted" if pr.adaptation_phase == "ADAPTED_MBCT" else "Day-1"
        ew_txt = ""
        if pr.ew_status is not None:
            ew_txt = f" | EW T{pr.ew_status.ew_tier} ({'Locked' if pr.ew_status.excalibur_gps_locked else 'Open'})"
        ax.set_title(
            f"{day_pref}{short_title} | H+{pr.hour_h:.0f}h | {pr.prep_state.title()}/{adapt_short}{ew_txt}\n"
            f"MBCT {pr.blue_slant_pct:.0f}% vs OPFOR {pr.red_slant_pct:.0f}% | BDE RCP {wg.rcp.overall_force_ratio:.2f}:1 | "
            f"DF {wg.isv_exposure.frontal_df_exposure_pct:.0f}%->{wg.bypass_audit.bypass_df_exposure_pct:.0f}% | DPs: {dp_str}",
            fontsize=7.9,
            fontweight="bold",
            color="#0f172a",
            pad=5,
        )
        bn_strip = _compact_bn_strip(pr)
        if bn_strip:
            ax.set_xlabel(bn_strip, fontsize=6.7, fontweight="bold", color="#1e293b", labelpad=3, linespacing=1.25)
        ax.set_xlim(vx0, vx1)
        ax.set_ylim(vy0, vy1)
        ax.set_aspect("equal", adjustable="box")
        grid_m = 2000.0 if span_x <= 26000.0 else 5000.0
        xticks = np.arange(math.ceil(vx0 / grid_m) * grid_m, vx1 + 1, grid_m)
        yticks = np.arange(math.ceil(vy0 / grid_m) * grid_m, vy1 + 1, grid_m)
        ax.set_xticks(xticks)
        ax.set_yticks(yticks)
        ax.set_xticklabels([f"{int(x/1000):03d}" for x in xticks], fontsize=7.2)
        ax.set_yticklabels([f"{int(y/1000):04d}" for y in yticks], fontsize=7.2)
        ax.grid(color="#334155", alpha=0.22, lw=0.5, zorder=3)

    # Shared Legend & Suptitle
    handles = [
        matplotlib.lines.Line2D([0], [0], color="#475569", lw=1.8, ls="--", label="Frontal AA"),
        matplotlib.lines.Line2D([0], [0], color="#1d4ed8", lw=2.4, label="ISV Bypass Seam"),
        matplotlib.lines.Line2D([0], [0], marker="D", color="w", markerfacecolor="#ffffff", markeredgecolor="#b91c1c", markeredgewidth=1.6, ms=7, label="Templated OPFOR"),
        matplotlib.lines.Line2D([0], [0], marker="D", color="w", markerfacecolor="#fef08a", markeredgecolor="#ca8a04", markeredgewidth=2.0, ms=8, label="Confirmed Sighting [PIN]"),
        matplotlib.lines.Line2D([0], [0], marker="X", color="w", markerfacecolor="#475569", markeredgecolor="#475569", ms=8, label="Destroyed Unit <=15%"),
        matplotlib.lines.Line2D([0], [0], marker="*", color="w", markerfacecolor="#eab308", markeredgecolor="#0f172a", ms=11, label="Optimal ISV DML (0% DF)"),
        mpatches.Patch(facecolor="#ef4444", edgecolor="#dc2626", alpha=0.30, label="Active Masked DF Fans"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=7, fontsize=8.0, frameon=True, facecolor="#f8fafc", edgecolor="#cbd5e1")
    bde_hdr = "81st MBCT (ISV)" if phase_results[0].blue_unit_id == "BDE_81_MBCT" else phase_results[0].blue_unit_id
    fig.suptitle(
        f"96-HR NTC MULTI-ECHELON CAMPAIGN STORYBOARD // {bde_hdr} vs 2nd MECH & 1st MTZD DIV",
        fontsize=11.8,
        fontweight="bold",
        y=0.985,
    )
    plt.tight_layout(rect=[0.01, 0.045, 0.99, 0.955], h_pad=1.8, w_pad=1.6)
    fig.savefig(out, dpi=150, facecolor="#ffffff")
    plt.close(fig)
    return out


def render_campaign_analytics_chart(
    timeline_points: Sequence[dict[str, Any]],
    out_path: str | Path,
    multi_echelon_schedule: dict[str, Any] | None = None,
) -> Path:
    """Render 96-Hr Combat Slant %, BN BDA Carryover, RCP Ratio & Frontal vs Bypass DF Exposure analytics chart."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    hours = [float(p["hour_h"]) for p in timeline_points]
    blue_sl = [float(p["blue_slant_pct"]) for p in timeline_points]
    red_sl = [float(p["red_slant_pct"]) for p in timeline_points]
    rcp = [float(p["rcp_ratio"]) for p in timeline_points]
    f_df = [float(p["frontal_df_pct"]) for p in timeline_points]
    b_df = [float(p["bypass_df_pct"]) for p in timeline_points]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13.5, 8.2), dpi=150, sharex=True)
    fig.patch.set_facecolor("#ffffff")

    # Top panel: Brigade & Nested BN Combat Slant % + Thresholds
    ax1.plot(hours, blue_sl, marker="o", ms=5.5, color="#1d4ed8", lw=2.5, label="81st MBCT (BDE) Slant %", zorder=5)
    ax1.plot(hours, red_sl, marker="D", ms=5.5, color="#b91c1c", lw=2.3, label="Active OPFOR BTG Slant %", zorder=5)

    # Overlay role-generic MBCT Maneuver BN BDA carryover curves when multi-echelon schedule is provided
    if multi_echelon_schedule and multi_echelon_schedule.get("days"):
        days_list = multi_echelon_schedule["days"]
        bn_styles = [
            ("BN_1_204_IN", "ISV BN (Lead / Bypass)", "#0284c7", "--"),
            ("BN_1_161_IN", "ISV BN (Fixing / Flank)", "#0f766e", "-."),
            ("BN_3_161_IN", "ISV BN (Saddle / CAR-Block)", "#6366f1", ":"),
        ]
        for uid, lbl, col, ls in bn_styles:
            bx: list[float] = []
            by: list[float] = []
            for d_idx, day in enumerate(days_list):
                sl = next((s for s in day.get("bn_daily_slices", []) if s["blue_unit_id"] == uid), None)
                if not sl:
                    continue
                t_start = float(day["phase_idx"]) * 24.0
                t_end = float(day["compiled_hour_h"])
                if d_idx == 0:
                    bx.append(t_start)
                    by.append(float(sl["blue_start_slant_pct"]))
                else:
                    bx.append(t_start)
                    by.append(float(sl["blue_start_slant_pct"]))
                bx.append(t_end)
                by.append(float(sl["blue_end_slant_pct"]))
            if bx:
                ax1.plot(bx, by, color=col, lw=1.35, ls=ls, alpha=0.88, label=f"{lbl} Carryover", zorder=4)

    ax1.axhline(70.0, color="#0284c7", ls=":", lw=1.1, label="Blue Consolidation Warn (70%)")
    ax1.axhline(48.0, color="#d97706", ls="--", lw=1.2, label="OPFOR Hasty Prep (<48%)")
    ax1.axhline(35.0, color="#7f1d1d", ls="-.", lw=1.2, label="OPFOR Culmination (<35%)")

    # Mark phase boundary annotations in plain Infantry English + EW status
    ew_by_phase: dict[str, str] = {}
    if multi_echelon_schedule and multi_echelon_schedule.get("days"):
        for day in multi_echelon_schedule["days"]:
            e0 = day.get("ew_status_start", {}).get("ew_tier", 0)
            e1 = day.get("ew_status_end", {}).get("ew_tier", 0)
            ew_by_phase[str(day["phase_code"])] = f"EW T{e0}->T{e1}" if e0 != e1 else f"EW T{e1}"

    seen_p = set()
    for i, p in enumerate(timeline_points):
        pc = str(p["phase_code"])
        if pc not in seen_p:
            seen_p.add(pc)
            ax1.axvline(hours[i], color="#64748b", ls=":", lw=0.9, alpha=0.6)
            disp = _PHASE_DISPLAY_LABELS.get(pc, pc.replace("_", " "))
            ew_tag = f" ({ew_by_phase[pc]})" if pc in ew_by_phase else ""
            ax1.text(
                hours[i] + 0.8,
                104.5,
                f"{disp}{ew_tag}",
                fontsize=7.3,
                fontweight="bold",
                color="#0f172a",
                rotation=0,
            )

    ax1.set_ylim(0.0, 114.0)
    ax1.set_ylabel("Combat Slant (%)", fontsize=9.5, fontweight="bold")
    ax1.set_title("96-Hr NTC Multi-Echelon Campaign: Brigade & BN BDA Carryover, EW Transitions & Thresholds", fontsize=10.4, fontweight="bold", pad=8)
    ax1.grid(color="#cbd5e1", alpha=0.55, lw=0.6)
    ax1.legend(loc="lower left", ncol=3, fontsize=7.4, framealpha=0.94)

    # Bottom panel: Frontal vs Bypass DF Exposure (%) and RCP Force Ratio on twin axis
    ax2.plot(hours, f_df, marker="s", ms=5.0, color="#dc2626", lw=2.1, label="Frontal AA DF Exposure (%)")
    ax2.plot(hours, b_df, marker="^", ms=5.5, color="#15803d", lw=2.3, label="Asymmetric Bypass DF Exposure (%)")
    ax2.fill_between(hours, b_df, f_df, color="#dcfce7", alpha=0.45, label="ISV Exposure Reduction")
    ax2.set_ylim(-4.0, 105.0)
    ax2.set_xlabel("Campaign Time (H + Hours)", fontsize=9.5, fontweight="bold")
    ax2.set_ylabel("Direct-Fire Exposure (%)", fontsize=9.5, fontweight="bold")
    ax2.grid(color="#cbd5e1", alpha=0.55, lw=0.6)

    ax2r = ax2.twinx()
    ax2r.plot(hours, rcp, marker="*", ms=8.5, color="#7e22ce", lw=1.9, ls="--", label="Brigade vs BTG RCP Ratio")
    ax2r.set_ylim(0.0, max(3.8, max(rcp) * 1.35))
    ax2r.set_ylabel("RCP Ratio (Blue : Red)", fontsize=9.5, fontweight="bold", color="#7e22ce")
    ax2r.tick_params(axis="y", labelcolor="#7e22ce")

    l1, lb1 = ax2.get_legend_handles_labels()
    l2, lb2 = ax2r.get_legend_handles_labels()
    ax2.legend(l1 + l2, lb1 + lb2, loc="upper right", ncol=2, fontsize=7.8, framealpha=0.95)
    ax2.set_title("Brigade-on-BTG RCP Correlation vs ISV Direct-Fire Vulnerability Reduction Across Campaign", fontsize=10.2, fontweight="bold", pad=6)

    plt.tight_layout()
    fig.savefig(out, dpi=150, facecolor="#ffffff")
    plt.close(fig)
    return out


def export_campaign_bundle(
    report: CampaignExecutionReport,
    out_dir: str | Path,
) -> dict[str, Path]:
    """Export JSON CampaignExecutionReport, dedicated Multi-Echelon Schedule JSON, and multi-phase GeoJSON."""
    base = Path(out_dir)
    base.mkdir(parents=True, exist_ok=True)
    json_path = base / f"{report.scenario_id}.json"
    me_json_path = base / f"{report.scenario_id}_multi_echelon.json"
    geojson_path = base / f"{report.scenario_id}.geojson"

    payload = report.to_dict()
    schedule = payload.get("multi_echelon_campaign_schedule")
    if not schedule:
        schedule = build_multi_echelon_campaign_schedule(
            report.phase_results, scenario_id=report.scenario_id, campaign_id=report.campaign_id
        )
        payload["multi_echelon_campaign_schedule"] = schedule

    json_path.write_text(json.dumps(payload, indent=2))
    me_json_path.write_text(json.dumps(schedule, indent=2))

    features: list[dict[str, Any]] = []
    for pr in report.phase_results:
        for u in pr.sittemp.units:
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [u.x, u.y]},
                    "properties": {
                        "feature_kind": "OPFOR_UNIT",
                        "phase_idx": pr.phase_idx,
                        "phase_code": pr.phase_code,
                        "hour_h": pr.hour_h,
                        "unit_id": u.unit_id,
                        "short_label": u.short_label,
                        "doctrinal_slot": u.doctrinal_slot,
                        "bda_pct": u.bda_pct,
                        "status": u.status,
                        "mgrs": utm11n_to_mgrs(u.x, u.y, digits=8),
                        "hvt_score": u.hvt_score,
                    },
                }
            )
        if pr.wargame.bypass_audit.bypass_path_xy:
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "LineString", "coordinates": [list(c) for c in pr.wargame.bypass_audit.bypass_path_xy]},
                    "properties": {
                        "feature_kind": "ISV_BYPASS_ROUTE",
                        "phase_idx": pr.phase_idx,
                        "phase_code": pr.phase_code,
                        "day_code": pr.day_code,
                        "hour_h": pr.hour_h,
                        "bypass_df_pct": pr.wargame.bypass_audit.bypass_df_exposure_pct,
                        "verdict": pr.wargame.bypass_audit.verdict,
                    },
                }
            )

    geojson_path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "crs": {"type": "name", "properties": {"name": "EPSG:26911"}},
                "features": features,
            },
            indent=2,
        )
    )
    return {"json": json_path, "multi_echelon_json": me_json_path, "geojson": geojson_path}
