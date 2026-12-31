#!/usr/bin/env python3
"""Foundational 6-Layer Digital IPB Compiler Pilot Runner (S2 Whale Gap + 5 Pure L0 DOCTEMP SVGs)."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.contracts import AdaptationPhase, ForceProfileId, PrepState
from ipb_compiler.layer0_doctrine import DoctrineRegistry, compose_ruleset, render_doctemp_svg
from ipb_compiler.layer1_terrain import FortIrwinTerrainAdapter
from ipb_compiler.layer2_corridors import consolidate_avenues_of_approach, extract_mobility_corridors
from ipb_compiler.layer3_blue import build_blue_scheme
from ipb_compiler.layer4_solver import solve_sittemp
from ipb_compiler.layer5_qa import (
    export_geojson,
    monte_carlo_bypass_audit,
    render_mc_aa_plate,
    render_sittemp_plate,
    validate_sittemp,
)


def main() -> int:
    out_dir = ROOT / "out"
    doctemp_dir = out_dir / "doctemps_svg"
    out_dir.mkdir(parents=True, exist_ok=True)
    doctemp_dir.mkdir(parents=True, exist_ok=True)

    registry = DoctrineRegistry()

    # 1. Layer 0: Render Pure Vector DOCTEMP SVGs (zero terrain/PDF constraints)
    l0_showcase = [
        ("SEC_ZONE_COUNTER_RECON", ForceProfileId.MECH_APC, AdaptationPhase.ADAPTED_MBCT),
        ("BTG_AREA_DEFENSE", ForceProfileId.MECH_IFV, AdaptationPhase.ADAPTED_MBCT),
        ("BTG_MANEUVER_DEFENSE", ForceProfileId.MECH_IFV, AdaptationPhase.ADAPTED_MBCT),
        ("BTG_INTEGRATED_ATTACK", ForceProfileId.TANK, AdaptationPhase.ADAPTED_MBCT),
        ("BTG_DISPERSED_ATTACK", ForceProfileId.MTZD, AdaptationPhase.ADAPTED_MBCT),
    ]
    svg_paths = []
    for dt_id, bde_id, phase in l0_showcase:
        rs = compose_ruleset(registry, dt_id, bde_id, prep_state=PrepState.DELIBERATE, combat_eff_pct=100, adaptation_phase=phase)
        sp = doctemp_dir / f"{dt_id}_{bde_id.value}.svg"
        render_doctemp_svg(rs, sp)
        svg_paths.append(str(sp))

    # 2. Layer 1: Fort Irwin S2 Terrain Adapter (cached 50m)
    terrain = FortIrwinTerrainAdapter("S2_whale_gap")

    # 3. Layer 2: Dual-Graph Mobility Corridors & Ranked Avenues of Approach
    blue_profile = registry.get_bde(ForceProfileId.BLUE_MBCT_ISV)
    apc_profile = registry.get_bde(ForceProfileId.MECH_APC)

    blue_mcs = extract_mobility_corridors(terrain, blue_profile, allow_dismount=True)
    red_mcs = extract_mobility_corridors(terrain, apc_profile, allow_dismount=False)

    s2_corridor_gates = [
        ("AA 1 NORTH: VOD->N. TURN (NAI 312/JW)", (536600.0, 3900900.0), (550400.0, 3904400.0)),
        ("AA 2 MAIN: LANGFORD->K4->N. HOOK", (536600.0, 3895200.0), (552400.0, 3904400.0)),
        ("AA 3 SOUTH: NELSON->BITTER SPRINGS", (536600.0, 3894200.0), (553200.0, 3897600.0)),
    ]
    blue_aas = consolidate_avenues_of_approach(terrain, blue_profile, s2_corridor_gates, repulsion_m=2200.0, allow_dismount=True)
    red_apc_aas = consolidate_avenues_of_approach(terrain, apc_profile, s2_corridor_gates, repulsion_m=2200.0, allow_dismount=False)

    mc_png = render_mc_aa_plate(terrain, blue_profile, apc_profile, blue_mcs, blue_aas, red_apc_aas, out_dir / "s2_mc_aa_analysis.png")

    # 4. Layer 3: Blue ISV Scheme of Maneuver Overlay (Main Effort = AA_2 through K4/Basin)
    blue_scheme = build_blue_scheme(blue_aas, blue_profile, main_effort_aa_id="AA_2", ld_km=0.8)

    # 5. Layer 4 & 5: Run Pilot Experiments (Unadapted Day 1 vs Adapted Enemy Vote vs Area Defense + Live Pin)
    runs_summary = []
    all_passed = True

    experiments = [
        ("SEC_ZONE_COUNTER_RECON", ForceProfileId.MECH_APC, AdaptationPhase.UNADAPTED_DAY1, "s2_sec_zone_MECH_APC_DAY1"),
        ("SEC_ZONE_COUNTER_RECON", ForceProfileId.MECH_APC, AdaptationPhase.ADAPTED_MBCT, "s2_sec_zone_MECH_APC"),
        ("BTG_AREA_DEFENSE", ForceProfileId.MECH_IFV, AdaptationPhase.ADAPTED_MBCT, "s2_area_def_MECH_IFV"),
    ]

    for dt_id, bde_id, phase, stem in experiments:
        rs = compose_ruleset(registry, dt_id, bde_id, prep_state=PrepState.DELIBERATE, combat_eff_pct=100, adaptation_phase=phase)
        red_prof = registry.get_bde(bde_id)
        red_aas = red_apc_aas if bde_id == ForceProfileId.MECH_APC else consolidate_avenues_of_approach(
            terrain, red_prof, s2_corridor_gates, repulsion_m=2200.0, allow_dismount=False
        )
        solved = solve_sittemp(rs, terrain, blue_scheme, red_aas, run_id=stem)
        qa = validate_sittemp(solved, terrain)
        mc = monte_carlo_bypass_audit(solved, terrain, n_trials=25, jitter_sigma_m=450.0, seed=42)
        png_p = render_sittemp_plate(solved, qa, terrain, out_dir / f"{stem}.png")
        geojson_p = export_geojson(solved, qa, out_dir / f"{stem}.geojson")

        all_passed = all_passed and qa.all_hard_gates_passed
        runs_summary.append(
            {
                "run_id": stem,
                "doctemp_id": dt_id,
                "bde": bde_id.value,
                "adaptation_phase": phase.value,
                "compile_ms": solved.compile_ms,
                "feba_x": solved.feba_x,
                "pl_handover_x": solved.pl_handover_x,
                "ea_center_xy": list(solved.ea_center_xy),
                "all_hard_gates_passed": qa.all_hard_gates_passed,
                "gates": [asdict(g) for g in qa.gates],
                "unengaged_blue_aas": list(qa.unengaged_blue_aas),
                "monte_carlo": mc,
                "units": [
                    {
                        "role_id": u.role_id,
                        "label": u.label,
                        "x": u.x,
                        "y": u.y,
                        "slope_p90_deg": u.slope_p90_deg,
                        "road_dist_m": u.road_dist_m,
                        "blue_flot_los_pct": u.blue_flot_los_pct,
                        "ea_los_pct": u.ea_los_pct,
                        "hpd90_radius_m": u.hpd90_radius_m,
                        "status": u.status,
                    }
                    for u in solved.units
                ],
                "contact_chain_count": len(solved.contact_chain),
                "png": str(png_p),
                "geojson": str(geojson_p),
            }
        )

    # Live Anchor Pin Re-Compilation Verification (Pin u3_guard on Sec Zone Adapted)
    rs_pin = compose_ruleset(registry, "SEC_ZONE_COUNTER_RECON", ForceProfileId.MECH_APC, adaptation_phase=AdaptationPhase.ADAPTED_MBCT)
    pinned_xy = (543200.0, 3895000.0)
    solved_pin = solve_sittemp(rs_pin, terrain, blue_scheme, red_apc_aas, pinned_anchors={"u3_guard": pinned_xy}, run_id="s2_sec_zone_pinned_test")
    qa_pin = validate_sittemp(solved_pin, terrain)
    all_passed = all_passed and qa_pin.all_hard_gates_passed

    report = {
        "sector_id": terrain.sector_id,
        "bounds": list(terrain.bounds),
        "doctemp_svgs": svg_paths,
        "mc_aa_plate": str(mc_png),
        "blue_mc_count": len(blue_mcs),
        "red_apc_mc_count": len(red_mcs),
        "blue_aas": [
            {
                "id": a.id,
                "name": a.name,
                "rank": a.rank,
                "length_km": a.length_km,
                "slope_p90_deg": a.slope_p90_deg,
                "min_width_m": a.min_width_m,
                "start_xy": list(a.waypoints_xy[0]),
                "end_xy": list(a.waypoints_xy[-1]),
            }
            for a in blue_aas
        ],
        "runs": runs_summary,
        "live_pin_recompilation": {
            "pinned_role": "u3_guard",
            "pinned_xy": list(pinned_xy),
            "compile_ms": solved_pin.compile_ms,
            "all_hard_gates_passed": qa_pin.all_hard_gates_passed,
            "summary": qa_pin.summary,
        },
        "overall_pass": all_passed,
    }
    report_path = out_dir / "pilot_report.json"
    report_path.write_text(json.dumps(report, indent=2))

    print(f"DOCTEMP SVGs generated: {len(svg_paths)}")
    print(f"MC/AA diagnostic plate: {mc_png}")
    for r in runs_summary:
        print(
            f"[{r['run_id']}] compile={r['compile_ms']}ms | HARD_PASS={r['all_hard_gates_passed']} | "
            f"MC_intercept={r['monte_carlo']['mean_df_or_recon_intercept_pct']}% | "
            f"unengaged={r['unengaged_blue_aas']}"
        )
    print(f"[live_pin_recompilation] HARD_PASS={qa_pin.all_hard_gates_passed} | {qa_pin.summary}")
    print(f"Saved pilot report: {report_path}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
