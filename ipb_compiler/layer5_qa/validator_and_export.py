"""Layer 5 Automated Hard QA Validator, Red-Team Bypass Audit, GeoJSON & Visual Plate Exporters."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Sequence

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_cache")
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource
from matplotlib.patches import Circle, FancyArrowPatch, Patch
from matplotlib.lines import Line2D
import numpy as np

from ipb_compiler.contracts import (
    AvenueOfApproach,
    ContactForm,
    MobilityCorridor,
    QAGateResult,
    QAReport,
    RoleTrait,
    SolvedSITTEMP,
    TerrainQueryPort,
)
from ipb_compiler.layer2_corridors.mc_aa_engine import classify_trafficability
from ipb_compiler.layer3_blue.blue_scheme import sample_aa_point_and_tangent
from ipb_compiler.layer4_solver.sittemp_solver import _nearest_aa_point_and_tangent, _role_slope_limit


def validate_sittemp(solved: SolvedSITTEMP, terrain: TerrainQueryPort) -> QAReport:
    """Execute all 7 HARD deterministic QA gates plus BLUE_BYPASS_REDTEAM advisory audit."""
    xmin, ymin, xmax, ymax = solved.bounds
    bde = solved.ruleset.bde
    gates: list[QAGateResult] = []

    # 1. INSET_400M
    bad_inset = []
    min_inset = float("inf")
    for u in solved.units:
        d_edge = min(u.x - xmin, xmax - u.x, u.y - ymin, ymax - u.y)
        min_inset = min(min_inset, d_edge)
        if d_edge < 400.0:
            bad_inset.append(f"{u.role_id}({d_edge:.0f}m)")
    gates.append(
        QAGateResult(
            gate_id="INSET_400M",
            passed=len(bad_inset) == 0,
            severity="HARD",
            metric=f"min_edge={min_inset:.0f}m",
            detail="All units >=400m inside bounds" if not bad_inset else f"Edge violation: {bad_inset}",
        )
    )

    # 2. ANTI_STACK_550M
    min_pair = float("inf")
    stack_pairs = []
    us = list(solved.units)
    for i in range(len(us)):
        for j in range(i + 1, len(us)):
            d = math.hypot(us[i].x - us[j].x, us[i].y - us[j].y)
            min_pair = min(min_pair, d)
            if d < 550.0:
                stack_pairs.append(f"{us[i].role_id}-{us[j].role_id}({d:.0f}m)")
    gates.append(
        QAGateResult(
            gate_id="ANTI_STACK_550M",
            passed=len(stack_pairs) == 0,
            severity="HARD",
            metric=f"min_pair={min_pair:.0f}m",
            detail="Zero unit stacking (<550m)" if not stack_pairs else f"Stacked: {stack_pairs}",
        )
    )

    # 3. SLOPE_TRAFFICABILITY
    bad_slp = []
    max_slp = 0.0
    role_map = {r.id: r for r in solved.ruleset.doctemp.roles}
    for u in solved.units:
        lim = _role_slope_limit(role_map[u.role_id], solved.ruleset)
        max_slp = max(max_slp, u.slope_p90_deg)
        if u.slope_p90_deg > lim + 0.25 and u.slope_mean_deg > lim:
            bad_slp.append(f"{u.role_id}(p90={u.slope_p90_deg:.1f}>{lim:.1f})")
    gates.append(
        QAGateResult(
            gate_id="SLOPE_TRAFFICABILITY",
            passed=len(bad_slp) == 0,
            severity="HARD",
            metric=f"max_slp90={max_slp:.1f}deg",
            detail="All units within BDE/role slope envelope" if not bad_slp else f"Slope violation: {bad_slp}",
        )
    )

    # 4. ROAD_TETHER
    bad_road = []
    max_rd = 0.0
    if bde.max_road_tether_m is not None:
        for u in solved.units:
            if RoleTrait.ROAD_TETHERED in u.traits:
                max_rd = max(max_rd, u.road_dist_m)
                if u.road_dist_m > bde.max_road_tether_m + 50.0:
                    bad_road.append(f"{u.role_id}({u.road_dist_m:.0f}>{bde.max_road_tether_m:.0f})")
    gates.append(
        QAGateResult(
            gate_id="ROAD_TETHER",
            passed=len(bad_road) == 0,
            severity="HARD",
            metric=f"max_road_tethered={max_rd:.0f}m",
            detail="All road-tethered units within limit" if not bad_road else f"Road tether exceeded: {bad_road}",
        )
    )

    # 5. HANDOVER_LOCK
    bad_ho = []
    for u in solved.units:
        if RoleTrait.HANDOVER_LOCKED in u.traits and u.x < solved.pl_handover_x:
            bad_ho.append(f"{u.role_id}(x={u.x:.0f}<PL={solved.pl_handover_x:.0f})")
    gates.append(
        QAGateResult(
            gate_id="HANDOVER_LOCK",
            passed=len(bad_ho) == 0,
            severity="HARD",
            metric=f"PL_HO={solved.pl_handover_x:.0f}",
            detail="All handover-locked ATR units remain east of PL Handover" if not bad_ho else f"Forward ATR violation: {bad_ho}",
        )
    )

    # 6. C2_EW_MASKING
    bad_mask = []
    max_flot_los = 0.0
    for u in solved.units:
        if RoleTrait.MASKED_C2_EW in u.traits:
            max_flot_los = max(max_flot_los, u.blue_flot_los_pct)
            if u.blue_flot_los_pct > 5.0:
                bad_mask.append(f"{u.role_id}({u.blue_flot_los_pct:.0f}% LOS)")
    gates.append(
        QAGateResult(
            gate_id="C2_EW_MASKING",
            passed=len(bad_mask) == 0,
            severity="HARD",
            metric=f"max_flot_los={max_flot_los:.1f}%",
            detail="EW/TOC/Mortar/Arty masked against Blue FLOT" if not bad_mask else f"Exposed C2/EW/Fires: {bad_mask}",
        )
    )

    # 7. COUNTER_AA_ARROWS
    bad_arrows = []
    min_neg_dot = 0.0
    for g in solved.graphics:
        if g.kind == "MISSION_TASK" and len(g.pts_xy) >= 2:
            p0, p1 = g.pts_xy[0], g.pts_xy[-1]
            adx, ady = p1[0] - p0[0], p1[1] - p0[1]
            anrm = math.hypot(adx, ady) or 1.0
            ax, ay = adx / anrm, ady / anrm
            _, aa_vec, aa = _nearest_aa_point_and_tangent(p0[0], p0[1], solved.blue_scheme.aas)
            dot = ax * aa_vec[0] + ay * aa_vec[1]
            min_neg_dot = min(min_neg_dot, dot)
            if dot >= -0.3:
                bad_arrows.append(f"{g.label}(dot={dot:+.2f} vs {aa.id})")
    gates.append(
        QAGateResult(
            gate_id="COUNTER_AA_ARROWS",
            passed=len(bad_arrows) == 0,
            severity="HARD",
            metric=f"worst_dot={min_neg_dot:+.2f}",
            detail="All mission task arrows point strictly counter to Blue AAs" if not bad_arrows else f"Backwards arrows: {bad_arrows}",
        )
    )

    # 8. BLUE_BYPASS_REDTEAM (Advisory Check quantifying ISV bypass opportunities!)
    unengaged: list[str] = []
    for aa in solved.blue_scheme.aas:
        events = [e for e in solved.contact_chain if e.aa_id == aa.id and e.contact_form in (ContactForm.DIRECT, ContactForm.VISUAL_RECON)]
        if not events:
            unengaged.append(f"{aa.id}({aa.name})")
    gates.append(
        QAGateResult(
            gate_id="BLUE_BYPASS_REDTEAM",
            passed=len(unengaged) == 0,
            severity="ADVISORY",
            metric=f"unengaged={len(unengaged)}/{len(solved.blue_scheme.aas)} AAs",
            detail=(
                "Every Blue AA enters Red Recon or Direct Fire contact"
                if not unengaged
                else f"BYPASS GAP DETECTED for MBCT/ISV: {unengaged} (check Day-1 blind spot vs Adapted Vote)"
            ),
        )
    )

    all_hard = all(g.passed for g in gates if g.severity == "HARD")
    summary = (
        f"HARD QA: {'PASS' if all_hard else 'FAIL'} ({sum(1 for g in gates if g.severity=='HARD' and g.passed)}/7) | "
        f"Red-Team Bypass AAs: {len(unengaged)}"
    )
    return QAReport(
        run_id=solved.run_id,
        all_hard_gates_passed=all_hard,
        gates=tuple(gates),
        unengaged_blue_aas=tuple(unengaged),
        summary=summary,
    )


def monte_carlo_bypass_audit(
    solved: SolvedSITTEMP,
    terrain: TerrainQueryPort,
    n_trials: int = 25,
    jitter_sigma_m: float = 450.0,
    seed: int = 42,
) -> dict[str, float]:
    """Perturb Blue AA paths radially by N(0, jitter_sigma_m) to test interception robustness."""
    rng = np.random.default_rng(seed)
    bde = solved.ruleset.bde
    df_units = [u for u in solved.units if ContactForm.DIRECT in u.contact_forms or ContactForm.VISUAL_RECON in u.contact_forms]
    if not df_units:
        return {"n_trials": n_trials, "mean_df_intercept_pct": 0.0}

    xmin, ymin, xmax, ymax = solved.bounds
    hits = 0
    total = 0
    for _ in range(n_trials):
        for aa in solved.blue_scheme.aas:
            total += 1
            engaged = False
            dx_j = rng.normal(0.0, jitter_sigma_m)
            dy_j = rng.normal(0.0, jitter_sigma_m)
            for km in np.linspace(1.0, max(1.5, aa.length_km - 1.0), 10):
                pt, _ = sample_aa_point_and_tangent(aa.waypoints_xy, float(km))
                px = max(xmin + 200.0, min(xmax - 200.0, pt[0] + dx_j))
                py = max(ymin + 200.0, min(ymax - 200.0, pt[1] + dy_j))
                for u in df_units:
                    rng_lim = bde.df_range_m if ContactForm.DIRECT in u.contact_forms else bde.recon_range_m
                    if math.hypot(px - u.x, py - u.y) <= rng_lim:
                        if terrain.los_mask([[u.x, u.y]], [[px, py]], obs_h=2.5, tgt_h=2.2)[0, 0]:
                            engaged = True
                            break
                if engaged:
                    break
            if engaged:
                hits += 1
    return {
        "n_trials": float(n_trials),
        "jitter_sigma_m": float(jitter_sigma_m),
        "mean_df_or_recon_intercept_pct": round(100.0 * hits / max(1, total), 1),
    }


def export_geojson(solved: SolvedSITTEMP, qa_report: QAReport, out_path: str | Path) -> Path:
    """Export solved units, Blue AAs, Red AAs, EA, and derived graphics as GeoJSON."""
    features = []
    for aa in solved.blue_scheme.aas:
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [list(p) for p in aa.waypoints_xy]},
                "properties": {
                    "layer": "BLUE_AA",
                    "id": aa.id,
                    "name": aa.name,
                    "rank": aa.rank,
                    "length_km": aa.length_km,
                    "slope_p90_deg": aa.slope_p90_deg,
                },
            }
        )
    for aa in solved.red_aas:
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [list(p) for p in aa.waypoints_xy]},
                "properties": {
                    "layer": "RED_AA",
                    "id": aa.id,
                    "name": aa.name,
                    "force": aa.force_id.value,
                    "length_km": aa.length_km,
                },
            }
        )
    for u in solved.units:
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [u.x, u.y]},
                "properties": {
                    "layer": "RED_UNIT",
                    "role_id": u.role_id,
                    "label": u.label,
                    "system": u.system,
                    "status": u.status,
                    "elev_m": u.elev_m,
                    "slope_p90_deg": u.slope_p90_deg,
                    "road_dist_m": u.road_dist_m,
                    "blue_flot_los_pct": u.blue_flot_los_pct,
                    "hpd90_radius_m": u.hpd90_radius_m,
                },
            }
        )
    for g in solved.graphics:
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [list(p) for p in g.pts_xy]},
                "properties": {"layer": f"GRAPHIC_{g.kind}", "label": g.label, **g.meta},
            }
        )

    fc = {
        "type": "FeatureCollection",
        "name": solved.run_id,
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::26911"}},
        "metadata": {
            "doctemp_id": solved.ruleset.doctemp.id,
            "bde": solved.ruleset.bde.id.value,
            "adaptation_phase": solved.ruleset.adaptation_phase.value,
            "feba_x": solved.feba_x,
            "pl_handover_x": solved.pl_handover_x,
            "qa_passed": qa_report.all_hard_gates_passed,
            "compile_ms": solved.compile_ms,
        },
        "features": features,
    }
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(fc, indent=2))
    return p


def _draw_hillshade_backdrop(ax, terrain: TerrainQueryPort) -> None:
    xmin, ymin, xmax, ymax = terrain.bounds
    elev = terrain.elev_grid()
    ls = LightSource(azdeg=315, altdeg=38)
    hs = ls.hillshade(elev, vert_exag=2.0, dx=terrain.cell_size_m, dy=terrain.cell_size_m)
    ax.imshow(hs, cmap="gray", extent=[xmin, xmax, ymin, ymax], origin="upper", alpha=0.58, zorder=1)
    # Subtle elevation tint
    ax.imshow(elev, cmap="terrain", extent=[xmin, xmax, ymin, ymax], origin="upper", alpha=0.22, zorder=2)

    # MSR routes
    for des, _, pts in terrain.msr_lines():
        arr = np.asarray(pts)
        ax.plot(arr[:, 0], arr[:, 1], color="#78350f", lw=1.6, ls="-", alpha=0.75, zorder=3)

    # Key Terrain triangles
    for kt in terrain.key_terrain_points():
        if xmin <= kt.x <= xmax and ymin <= kt.y <= ymax:
            ax.plot(kt.x, kt.y, marker="^", ms=6.5, color="#0f172a", zorder=8)
            ax.text(
                kt.x + 180,
                kt.y + 150,
                f"{kt.designator} {kt.name.split()[0]} ({kt.elev_m:.0f}m)",
                fontsize=7.2,
                fontweight="bold",
                color="#0f172a",
                bbox=dict(boxstyle="round,pad=0.15", fc="#ffffff", ec="#cbd5e1", alpha=0.85),
                zorder=9,
            )

    # Clean km grid
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    xticks = np.arange(xmin, xmax + 1, 2000.0)
    yticks = np.arange(ymin, ymax + 1, 2000.0)
    ax.set_xticks(xticks)
    ax.set_yticks(yticks)
    ax.set_xticklabels([f"{int(x/1000)%100:02d}" for x in xticks], fontsize=8)
    ax.set_yticklabels([f"{int(y/1000)%100:02d}" for y in yticks], fontsize=8)
    ax.grid(color="#334155", alpha=0.28, lw=0.6, zorder=3)
    ax.set_xlabel("UTM 11N Easting (km grid)", fontsize=8.5, fontweight="bold")
    ax.set_ylabel("UTM 11N Northing (km grid)", fontsize=8.5, fontweight="bold")


def render_mc_aa_plate(
    terrain: TerrainQueryPort,
    blue_profile,
    red_profile,
    blue_mcs: Sequence[MobilityCorridor],
    blue_aas: Sequence[AvenueOfApproach],
    red_aas: Sequence[AvenueOfApproach],
    out_png: str | Path,
) -> Path:
    """Render L1-L2 Dual Trafficability (ISV Dismount vs Red BTG) + Mobility Corridors + Ranked AAs."""
    xmin, ymin, xmax, ymax = terrain.bounds
    traff_blue, _ = classify_trafficability(terrain, blue_profile, allow_dismount=True)
    traff_red, _ = classify_trafficability(terrain, red_profile, allow_dismount=False)

    fig, axes = plt.subplots(1, 2, figsize=(16.5, 6.6), dpi=150)
    fig.patch.set_facecolor("#ffffff")

    panels = [
        (axes[0], traff_blue, blue_aas, "#1d4ed8", f"BLUE {blue_profile.label}\nVeh <={blue_profile.max_slope_deg:.0f}deg | Dismt <={blue_profile.dismount_slope_deg:.0f}deg"),
        (axes[1], traff_red, red_aas, "#b91c1c", f"RED {red_profile.label}\nMax Slope <={red_profile.max_slope_deg:.0f}deg | Road Tether={red_profile.max_road_tether_m or 'None'}m"),
    ]

    for ax, traff, aas, col, title in panels:
        _draw_hillshade_backdrop(ax, terrain)
        # Overlay SLOW_GO (amber) and NO_GO (red) mask lightly
        rgba = np.zeros((*traff.shape, 4), dtype=np.float32)
        rgba[traff == 1] = [0.96, 0.62, 0.04, 0.24]
        rgba[traff == 0] = [0.78, 0.14, 0.14, 0.30]
        ax.imshow(rgba, extent=[xmin, xmax, ymin, ymax], origin="upper", zorder=4)

        for idx, aa in enumerate(aas):
            arr = np.asarray(aa.waypoints_xy)
            lw = 3.2 if idx == 1 else 2.3
            ax.plot(arr[:, 0], arr[:, 1], color="#ffffff", lw=lw + 1.8, zorder=10, alpha=0.88)
            ax.plot(arr[:, 0], arr[:, 1], color=col, lw=lw, ls="-" if aa.rank == 1 else "--", zorder=11)
            mid = arr[len(arr) // 2]
            ax.text(
                mid[0],
                mid[1] + 220,
                f"{aa.id} [R{aa.rank}] {aa.length_km:.1f}km p90={aa.slope_p90_deg:.1f}°",
                fontsize=7.6,
                fontweight="bold",
                color=col,
                ha="center",
                bbox=dict(boxstyle="round,pad=0.18", fc="#ffffff", ec=col, lw=1.0),
                zorder=12,
            )
            for cx, cy in aa.chokepoints_xy:
                ax.plot(cx, cy, marker="X", ms=9, color="#f59e0b", markeredgecolor="#0f172a", zorder=13)

        if ax is axes[0]:
            # Show top 5 detected Blue chokepoints
            chokes = [m for m in blue_mcs if m.corridor_class == "CHOKEPOINT"][:5]
            for ch in chokes:
                ax.plot(ch.centroid_xy[0], ch.centroid_xy[1], marker="o", ms=5.5, color="#f59e0b", markeredgecolor="#0f172a", zorder=12)

        ax.set_title(title, fontsize=10.5, fontweight="bold", color="#0f172a", pad=8)

    fig.suptitle(
        f"L1-L2 ASYMMETRIC MOBILITY CORRIDORS & RANKED AVENUES OF APPROACH ({terrain.sector_id.upper()})",
        fontsize=12.5,
        fontweight="bold",
        color="#0f172a",
        y=0.98,
    )
    legend_handles = [
        Patch(fc="#d97706", alpha=0.35, label="Slow-Go Terrain"),
        Patch(fc="#b91c1c", alpha=0.40, label="No-Go Cliff / Ridge"),
        Line2D([0], [0], color="#1d4ed8", lw=2.6, label="Blue ISV AAs (N Turn & K4)"),
        Line2D([0], [0], color="#b91c1c", lw=2.6, label="Red BTG AAs"),
        Line2D([0], [0], marker="X", color="w", markerfacecolor="#f59e0b", markeredgecolor="#0f172a", ms=8, label="AA Chokepoint"),
    ]
    fig.legend(handles=legend_handles, loc="lower center", ncol=5, fontsize=8.5, frameon=True)
    plt.tight_layout(rect=[0.0, 0.08, 1.0, 0.94])
    p = Path(out_png)
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p, dpi=150)
    plt.close(fig)
    return p


def render_sittemp_plate(
    solved: SolvedSITTEMP,
    qa_report: QAReport,
    terrain: TerrainQueryPort,
    out_png: str | Path,
) -> Path:
    """Render high-contrast printer-ready diagnostic SITTEMP plate with HPD rings and QA/Vote footer."""
    xmin, ymin, xmax, ymax = solved.bounds
    fig, ax = plt.subplots(figsize=(13.5, 8.2), dpi=150)
    fig.patch.set_facecolor("#ffffff")
    _draw_hillshade_backdrop(ax, terrain)

    # FEBA & PL Handover
    ax.axvline(solved.feba_x, color="#b91c1c", lw=2.0, ls="--", zorder=5)
    ax.text(
        solved.feba_x + 120,
        ymax - 350,
        "PL FEBA",
        fontsize=8.2,
        fontweight="bold",
        color="#ffffff",
        bbox=dict(boxstyle="round,pad=0.18", fc="#b91c1c", ec="none"),
        zorder=15,
    )
    if solved.ruleset.doctemp.subtype in ("SECURITY_ZONE", "MANEUVER_DEFENSE"):
        ax.axvline(solved.pl_handover_x, color="#7c3aed", lw=2.0, ls="-.", zorder=5)
        ax.text(
            solved.pl_handover_x + 120,
            ymax - 350,
            "PL HANDOVER (ATR LOCK)",
            fontsize=8.2,
            fontweight="bold",
            color="#ffffff",
            bbox=dict(boxstyle="round,pad=0.18", fc="#7c3aed", ec="none"),
            zorder=15,
        )

    # EA Circle
    ea = Circle(solved.ea_center_xy, solved.ea_radius_m, fc="#f59e0b", ec="#b45309", lw=1.8, ls="--", alpha=0.20, zorder=4)
    ax.add_patch(ea)
    ax.text(
        solved.ea_center_xy[0],
        solved.ea_center_xy[1] + solved.ea_radius_m + 180,
        "COMPILED EA",
        fontsize=8.2,
        fontweight="bold",
        color="#92400e",
        ha="center",
        bbox=dict(boxstyle="round,pad=0.15", fc="#fffbeb", ec="#d97706"),
        zorder=10,
    )

    # Blue AAs + Blue Units
    for aa in solved.blue_scheme.aas:
        arr = np.asarray(aa.waypoints_xy)
        ax.plot(arr[:, 0], arr[:, 1], color="#ffffff", lw=4.0, alpha=0.85, zorder=6)
        ax.plot(arr[:, 0], arr[:, 1], color="#1d4ed8", lw=2.4, zorder=7)
        mid = arr[len(arr) // 3]
        ax.text(
            mid[0],
            mid[1] + 220,
            aa.name.split(":")[0],
            fontsize=7.4,
            fontweight="bold",
            color="#1e40af",
            ha="center",
            bbox=dict(boxstyle="round,pad=0.14", fc="#eff6ff", ec="#3b82f6", lw=0.8),
            zorder=12,
        )

    for bu in solved.blue_scheme.units:
        ax.plot(bu.ld_xy[0], bu.ld_xy[1], marker="s", ms=8.5, color="#2563eb", markeredgecolor="#ffffff", markeredgewidth=1.4, zorder=14)
        ax.text(
            bu.ld_xy[0] + 180,
            bu.ld_xy[1] - 260,
            bu.label,
            fontsize=7.0,
            fontweight="bold",
            color="#1e3a8a",
            bbox=dict(boxstyle="round,pad=0.12", fc="#eff6ff", ec="#93c5fd", lw=0.7),
            zorder=14,
        )

    # Derived Graphics: Obstacle, ENY Seam, Bounds, Mission Arrows
    for g in solved.graphics:
        arr = np.asarray(g.pts_xy)
        if g.kind == "OBSTACLE":
            ax.plot(arr[:, 0], arr[:, 1], color="#15803d", lw=3.0, ls="-", zorder=11)
            bg = g.meta.get("bait_gap_xy")
            if bg:
                ax.plot(bg[0], bg[1], marker="o", ms=7, color="#ffffff", markeredgecolor="#15803d", markeredgewidth=2.0, zorder=12)
        elif g.kind == "ENY_SEAM":
            ax.plot(arr[:, 0], arr[:, 1], color="#991b1b", lw=1.8, ls=(0, (6, 3, 1.5, 3)), zorder=11)
            ax.text(arr[1, 0], arr[1, 1] + 150, g.label, fontsize=7.0, fontweight="bold", color="#7f1d1d", ha="center", zorder=12)
        elif g.kind == "BOUND":
            ax.plot(arr[:, 0], arr[:, 1], color="#9a3412", lw=1.4, ls=":", zorder=10)
        elif g.kind == "MISSION_TASK":
            p0, p1 = g.pts_xy[0], g.pts_xy[-1]
            arr_patch = FancyArrowPatch(
                p0, p1, arrowstyle="-|>,head_length=8,head_width=5", lw=2.3, color="#dc2626", zorder=15
            )
            ax.add_patch(arr_patch)
            mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
            ax.text(
                mx,
                my - 230,
                g.label,
                fontsize=7.0,
                fontweight="bold",
                color="#991b1b",
                ha="center",
                bbox=dict(boxstyle="round,pad=0.12", fc="#fef2f2", ec="#fca5a5", lw=0.8),
                zorder=15,
            )

    # Red Units + Bayesian HPD 90% Circles with smart non-overlapping label placement
    grp_cols = {"dtg": "#d97706", "dfs": "#dc2626", "mdf": "#991b1b", "atr": "#7f1d1d", "car": "#b91c1c", "eng": "#15803d", "mortar": "#c2410c", "fires": "#9a3412", "ada": "#0369a1", "ew": "#7c3aed", "toc": "#0f172a"}
    placed_boxes: list[tuple[float, float, float, float]] = [
        (solved.ea_center_xy[0] - 900, solved.ea_center_xy[1] + solved.ea_radius_m - 100, solved.ea_center_xy[0] + 900, solved.ea_center_xy[1] + solved.ea_radius_m + 550)
    ]
    # Add Key Terrain label boxes so unit labels dodge them too
    for kt in terrain.key_terrain_points():
        if xmin <= kt.x <= xmax and ymin <= kt.y <= ymax:
            placed_boxes.append((kt.x, kt.y - 100, kt.x + 1900, kt.y + 450))

    offsets = [
        (320, 420, "left"),
        (-320, 420, "right"),
        (320, -480, "left"),
        (-320, -480, "right"),
        (380, 920, "left"),
        (-380, 920, "right"),
        (380, -960, "left"),
        (-380, -960, "right"),
        (1650, 0, "left"),
        (-1650, 0, "right"),
    ]
    box_w, box_h = 3450.0, 740.0

    for u in solved.units:
        c = grp_cols.get(u.functional_group, "#b91c1c")
        if u.hpd90_radius_m > 0:
            ring = Circle((u.x, u.y), min(900.0, u.hpd90_radius_m), fc="none", ec=c, lw=1.0, ls="--", alpha=0.55, zorder=12)
            ax.add_patch(ring)
        marker = "P" if u.status == "confirmed" else "D"
        ax.plot(u.x, u.y, marker=marker, ms=9.5, color=c, markeredgecolor="#ffffff", markeredgewidth=1.4, zorder=16)

        best_cand = offsets[0]
        best_overlap = float("inf")
        for dx_o, dy_o, ha in offsets:
            lx = u.x + dx_o
            ly = u.y + dy_o
            x0b = lx if ha == "left" else lx - box_w
            x1b = x0b + box_w
            y0b, y1b = ly - 0.5 * box_h, ly + 0.5 * box_h
            # Penalize going outside map bounds or intersecting existing boxes
            oob = (25.0 if x0b < xmin + 120 or x1b > xmax - 120 or y0b < ymin + 180 or y1b > ymax - 420 else 0.0)
            ov = oob
            for bx0, by0, bx1, by1 in placed_boxes:
                ix = max(0.0, min(x1b, bx1) - max(x0b, bx0))
                iy = max(0.0, min(y1b, by1) - max(y0b, by0))
                ov += (ix * iy) / 1e6
            if ov < best_overlap:
                best_overlap = ov
                best_cand = (dx_o, dy_o, ha)

        dx_o, dy_o, ha = best_cand
        lx = max(xmin + 260, min(xmax - 260, u.x + dx_o))
        ly = max(ymin + 360, min(ymax - 540, u.y + dy_o))
        x0b = lx if ha == "left" else lx - box_w
        placed_boxes.append((x0b, ly - 0.5 * box_h, x0b + box_w, ly + 0.5 * box_h))

        ax.plot([u.x, lx], [u.y, ly], color=c, lw=0.85, alpha=0.75, zorder=15)
        ax.text(
            lx,
            ly,
            f"{u.label}\n{u.system} ({u.slope_p90_deg:.0f}°|los:{u.blue_flot_los_pct:.0f}%)",
            fontsize=6.5,
            fontweight="bold",
            color="#0f172a",
            ha=ha,
            va="center",
            bbox=dict(boxstyle="round,pad=0.16", fc="#ffffff", ec=c, lw=1.0, alpha=0.93),
            zorder=17,
        )

    dt = solved.ruleset.doctemp
    rs = solved.ruleset
    ax.set_title(
        f"COMPILED L4 SITTEMP // {dt.id} ({rs.bde.id.value}) | Phase: {rs.adaptation_phase.value} | "
        f"Compile: {solved.compile_ms:.0f} ms | {qa_report.summary}",
        fontsize=10.5,
        fontweight="bold",
        color="#0f172a",
        pad=9,
    )
    footer = (
        f"Sector: {solved.sector_id} | FEBA={solved.feba_x:.0f} | PL_HO={solved.pl_handover_x:.0f} | "
        f"L0 Divergences: {len(rs.call_divergences)} | Unengaged Blue AAs: {list(qa_report.unengaged_blue_aas)}"
    )
    fig.text(0.5, 0.015, footer, ha="center", fontsize=8.5, fontweight="bold", color="#334155")
    plt.tight_layout(rect=[0.0, 0.04, 1.0, 0.96])

    p = Path(out_png)
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p, dpi=150)
    plt.close(fig)
    return p
