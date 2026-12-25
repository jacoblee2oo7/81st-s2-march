"""Progressive Phase 1 Qualification Runner (Small -> Medium -> Scaled) with QA Gate Audit."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.render_sittemp_plate import export_unified_geojson, render_unified_sittemp_plate
from ipb_compiler.layer4_solver.unified_sittemp_solver import solve_unified_sittemp

SCENARIOS: list[dict] = [
    # SMALL (S1)
    {
        "tier": "SMALL",
        "ecoa_id": "S1_ECOA2_WHALE_ADAPTED",
        "root_unit_id": "BTG_21_MECH_APC",
        "doctemp_id": "BTG_AREA_DEFENSE",
        "blue_aa_ids": ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN", "AA_BLUE_SOUTH_ALVORD_ENV"],
        "main_effort_aa_id": "AA_BLUE_OPT2_WHALE_HOOK",
        "anchor_kt_id": "K4",
        "adaptation_phase": "ADAPTED_MBCT",
    },
    # MEDIUM (M1-M3)
    {
        "tier": "MEDIUM",
        "ecoa_id": "M1_ECOA1_CENTRAL_DAY1",
        "root_unit_id": "BTG_21_MECH_APC",
        "doctemp_id": "BTG_AREA_DEFENSE",
        "blue_aa_ids": ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"],
        "main_effort_aa_id": "AA_BLUE_OPT1_CENTRAL",
        "anchor_kt_id": "K1",
        "adaptation_phase": "UNADAPTED_DAY1",
    },
    {
        "tier": "MEDIUM",
        "ecoa_id": "M2_ECOA1_CENTRAL_ADAPTED",
        "root_unit_id": "BTG_21_MECH_APC",
        "doctemp_id": "BTG_AREA_DEFENSE",
        "blue_aa_ids": ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"],
        "main_effort_aa_id": "AA_BLUE_OPT1_CENTRAL",
        "anchor_kt_id": "K1",
        "adaptation_phase": "ADAPTED_MBCT",
    },
    {
        "tier": "MEDIUM",
        "ecoa_id": "M3_ECOA2_SEC_ZONE_GUARD",
        "root_unit_id": "BTG_21_MECH_APC",
        "doctemp_id": "SEC_ZONE_COUNTER_RECON",
        "blue_aa_ids": ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"],
        "main_effort_aa_id": "AA_BLUE_OPT2_WHALE_HOOK",
        "anchor_kt_id": "K4",
        "adaptation_phase": "ADAPTED_MBCT",
    },
    # SCALED (L1-L3)
    {
        "tier": "SCALED",
        "ecoa_id": "L1_111_IFV_CENTRAL",
        "root_unit_id": "BTG_111_MECH_IFV",
        "doctemp_id": "BTG_AREA_DEFENSE",
        "blue_aa_ids": ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_MBCT_VOD_NTURN"],
        "main_effort_aa_id": "AA_BLUE_OPT1_CENTRAL",
        "anchor_kt_id": "K1",
        "adaptation_phase": "ADAPTED_MBCT",
    },
    {
        "tier": "SCALED",
        "ecoa_id": "L2_12_MTZD_GRANITE",
        "root_unit_id": "BTG_12_MTZD",
        "doctemp_id": "BTG_AREA_DEFENSE",
        "blue_aa_ids": ["AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_OPT1_CENTRAL"],
        "main_effort_aa_id": "AA_BLUE_OPT1_NORTH_GRANITE",
        "anchor_kt_id": "K6",
        "adaptation_phase": "ADAPTED_MBCT",
    },
    {
        "tier": "SCALED",
        "ecoa_id": "L3_24_TANK_SPOILING_ATK",
        "root_unit_id": "BTG_24_TANK",
        "doctemp_id": "BTG_INTEGRATED_ATTACK",
        "blue_aa_ids": ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT2_WHALE_HOOK"],
        "main_effort_aa_id": "AA_BLUE_OPT1_CENTRAL",
        "anchor_kt_id": "K1",
        "adaptation_phase": "ADAPTED_MBCT",
        "opfor_attack_aa_id": "AA_RED_CENTRAL_SPOILING",
    },
]


def run_tiers(tiers: set[str] | None = None) -> list[dict]:
    out_dir = ROOT / "out" / "unified_sittemps"
    out_dir.mkdir(parents=True, exist_ok=True)
    pilot_dir = Path("out/qa_artifacts/ipb_pilot")
    pilot_dir.mkdir(parents=True, exist_ok=True)

    terr = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)
    results: list[dict] = []

    with IPBFoundationDB() as db:
        for sc in SCENARIOS:
            if tiers and sc["tier"] not in tiers:
                continue
            sol = solve_unified_sittemp(
                db=db,
                terrain=terr,
                root_unit_id=sc["root_unit_id"],
                doctemp_id=sc["doctemp_id"],
                blue_aa_ids=sc["blue_aa_ids"],
                main_effort_aa_id=sc["main_effort_aa_id"],
                ecoa_id=sc["ecoa_id"],
                anchor_kt_id=sc["anchor_kt_id"],
                adaptation_phase=sc["adaptation_phase"],
                opfor_attack_aa_id=sc.get("opfor_attack_aa_id"),
            )
            gj = export_unified_geojson(sol, out_dir / f"{sc['ecoa_id']}.geojson")
            png = render_unified_sittemp_plate(sol, terr, db, out_dir / f"{sc['ecoa_id']}.png")
            if sc["ecoa_id"] in ("S1_ECOA2_WHALE_ADAPTED", "M2_ECOA1_CENTRAL_ADAPTED", "M3_ECOA2_SEC_ZONE_GUARD", "L2_12_MTZD_GRANITE", "L3_24_TANK_SPOILING_ATK"):
                shutil.copy2(png, pilot_dir / f"unified_{sc['ecoa_id']}.png")

            failed = [g.gate_id for g in sol.qa_gates if not g.passed]
            rec = {
                "tier": sc["tier"],
                "ecoa_id": sc["ecoa_id"],
                "units": len(sol.units),
                "all_hard_gates_passed": sol.all_hard_gates_passed,
                "failed_gates": failed,
                "gates": {g.gate_id: g.metric for g in sol.qa_gates},
                "mc_intercept_rate": sol.mc_intercept_rate,
                "uncovered_isv_cnt": len(sol.uncovered_isv_corridors),
                "solve_ms": sol.solve_ms,
                "png": str(png),
            }
            results.append(rec)
            print(
                f"[{sc['tier']:6s}] {sc['ecoa_id']:26s} | pass={sol.all_hard_gates_passed} failed={failed} | "
                f"MC={sol.mc_intercept_rate:.0f}% | ISV_uncov={len(sol.uncovered_isv_corridors)} | {sol.solve_ms:.0f}ms"
            )
    (out_dir / "phase1_qualification_report.json").write_text(json.dumps(results, indent=2))
    return results


if __name__ == "__main__":
    arg_tiers = {a.upper() for a in sys.argv[1:]} if len(sys.argv) > 1 else None
    run_tiers(arg_tiers)
