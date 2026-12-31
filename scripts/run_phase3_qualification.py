"""Progressive Phase 3 Wargame Qualification Runner (W1 Small -> W2-W3 Medium -> W4-W5 Scaled)."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.unified_sittemp_solver import solve_unified_sittemp
from ipb_compiler.layer5_wargame import export_wargame_geojson, render_wargame_plate, run_wargame_analysis

CASES: list[dict] = [
    {
        "tier": "SMALL",
        "wg_id": "W1_1_204_BN_VS_21APC_WHALE",
        "blue_unit_id": "BDE_81_MBCT",
        "red_unit_id": "BTG_21_MECH_APC",
        "doctemp_id": "BTG_AREA_DEFENSE",
        "blue_aas": ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"],
        "me_aa": "AA_BLUE_OPT2_WHALE_HOOK",
        "anchor": "K4",
        "adapt": "ADAPTED_MBCT",
        "bn_shaping_slice_spec": {
            "slice_label": "WHALE_SECURITY_ZONE_GUARD_BN_SLICE",
            "blue_unit_id": "BN_1_204_IN",
            "red_unit_ids": ["BN_211_APC", "CO_1_214_TK", "CO_21_REC"],
            "red_designation_override": "211th APC BN + 1/214 Tank Co (DS) + 21st Recon Co (Whale Security Zone Guard)",
            "tactical_summary": (
                "1-204 IN (ISV) fixes and envelops the Whale Security Zone Guard (211th APC BN reinforced by "
                "1/214 Tank Co and 21st Recon Co) along the southern Whale flank while 1-161 IN, 3-161 IN, "
                "MFRC, and 2-146 FA shape the rest of 21st APC BTG."
            ),
        },
    },
    {
        "tier": "MEDIUM",
        "wg_id": "W2_81MBCT_VS_21APC_CENTRAL_DAY1",
        "blue_unit_id": "BDE_81_MBCT",
        "red_unit_id": "BTG_21_MECH_APC",
        "doctemp_id": "BTG_AREA_DEFENSE",
        "blue_aas": ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"],
        "me_aa": "AA_BLUE_OPT1_CENTRAL",
        "anchor": "K1",
        "adapt": "UNADAPTED_DAY1",
    },
    {
        "tier": "MEDIUM",
        "wg_id": "W3_81MBCT_VS_21APC_CENTRAL_ADAPTED",
        "blue_unit_id": "BDE_81_MBCT",
        "red_unit_id": "BTG_21_MECH_APC",
        "doctemp_id": "BTG_AREA_DEFENSE",
        "blue_aas": ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"],
        "me_aa": "AA_BLUE_OPT1_CENTRAL",
        "anchor": "K1",
        "adapt": "ADAPTED_MBCT",
    },
    {
        "tier": "SCALED",
        "wg_id": "W4_81MBCT_VS_111IFV_CENTRAL",
        "blue_unit_id": "BDE_81_MBCT",
        "red_unit_id": "BTG_111_MECH_IFV",
        "doctemp_id": "BTG_AREA_DEFENSE",
        "blue_aas": ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_MBCT_VOD_NTURN"],
        "me_aa": "AA_BLUE_OPT1_CENTRAL",
        "anchor": "K1",
        "adapt": "ADAPTED_MBCT",
    },
    {
        "tier": "SCALED",
        "wg_id": "W5_81MBCT_VS_12MTZD_GRANITE",
        "blue_unit_id": "BDE_81_MBCT",
        "red_unit_id": "BTG_12_MTZD",
        "doctemp_id": "BTG_AREA_DEFENSE",
        "blue_aas": ["AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_OPT1_CENTRAL"],
        "me_aa": "AA_BLUE_OPT1_NORTH_GRANITE",
        "anchor": "K6",
        "adapt": "ADAPTED_MBCT",
    },
]


def run_phase3(tiers: set[str] | None = None) -> list[dict]:
    out_dir = ROOT / "out" / "wargame_reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    pilot_dir = Path("out/qa_artifacts/ipb_pilot")
    pilot_dir.mkdir(parents=True, exist_ok=True)

    terr = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)
    results: list[dict] = []

    with IPBFoundationDB() as db:
        for cs in CASES:
            if tiers and cs["tier"] not in tiers:
                continue
            sit = solve_unified_sittemp(
                db,
                terr,
                cs["red_unit_id"],
                cs["doctemp_id"],
                cs["blue_aas"],
                cs["me_aa"],
                cs["wg_id"],
                anchor_kt_id=cs["anchor"],
                adaptation_phase=cs["adapt"],
            )
            rep = run_wargame_analysis(
                db,
                terr,
                sit,
                blue_unit_id=cs["blue_unit_id"],
                wargame_id=cs["wg_id"],
                bn_shaping_slice_spec=cs.get("bn_shaping_slice_spec"),
            )
            gj = export_wargame_geojson(rep, out_dir / f"{cs['wg_id']}.geojson")
            png = render_wargame_plate(rep, sit, terr, out_dir / f"{cs['wg_id']}.png")
            (out_dir / f"{cs['wg_id']}.json").write_text(json.dumps(rep.to_dict(), indent=2))

            if cs["wg_id"] in (
                "W1_1_204_BN_VS_21APC_WHALE",
                "W2_81MBCT_VS_21APC_CENTRAL_DAY1",
                "W3_81MBCT_VS_21APC_CENTRAL_ADAPTED",
                "W4_81MBCT_VS_111IFV_CENTRAL",
                "W5_81MBCT_VS_12MTZD_GRANITE",
            ):
                shutil.copy2(png, pilot_dir / f"wargame_{cs['wg_id']}.png")

            failed = [g.gate_id for g in rep.qa_gates if not g.passed]
            bn_sl = rep.bn_shaping_slice
            ta = rep.tempo_intercept_audit or {}
            rec = {
                "tier": cs["tier"],
                "wg_id": cs["wg_id"],
                "blue_unit_id": rep.rcp.blue_unit_id,
                "red_unit_id": rep.rcp.red_unit_id,
                "all_hard_gates_passed": rep.all_hard_gates_passed,
                "failed_gates": failed,
                "force_ratio": rep.rcp.overall_force_ratio,
                "bn_shaping_ratio": bn_sl.force_ratio if bn_sl else None,
                "bn_shaping_organic_ratio": bn_sl.organic_bn_only_ratio if bn_sl else None,
                "counterfire_verdict": rep.rcp.counterfire.verdict,
                "frontal_df_pct": rep.isv_exposure.frontal_df_exposure_pct,
                "bypass_df_pct": rep.bypass_audit.bypass_df_exposure_pct,
                "bypass_verdict": rep.bypass_audit.verdict,
                "bypass_flank_direction": rep.bypass_audit.bypass_flank_direction,
                "corridor_aligned": rep.bypass_audit.corridor_aligned,
                "detour_ratio": rep.bypass_audit.detour_ratio,
                "objective_keyhole_label": rep.bypass_audit.objective_keyhole_label,
                "objective_keyhole_mgrs": rep.bypass_audit.objective_keyhole_mgrs,
                "intercept_verdict": rep.bypass_audit.intercept_verdict,
                "tempo_margin_min": rep.bypass_audit.tempo_margin_min,
                "nearest_red_responder_label": ta.get("nearest_red_responder_label"),
                "dml_mgrs": rep.isv_exposure.optimal_dml_mgrs,
                "uses_asym_ridge": rep.bypass_audit.uses_asymmetric_ridge,
                "cmbs_ew_excalibur_unlocked": bool(
                    rep.cmbs_audit and rep.cmbs_audit["ew_c2_delta"]["excalibur_unlocked_by_ew_kill"]
                ),
                "solve_ms": rep.solve_ms,
            }
            results.append(rec)
            print(
                f"[{cs['tier']:6s}] {cs['wg_id']:36s} | pass={rep.all_hard_gates_passed} failed={failed} | "
                f"RCP={rep.rcp.overall_force_ratio}:1 (BN={rec['bn_shaping_ratio']}:1) | "
                f"FrontDF={rep.isv_exposure.frontal_df_exposure_pct:.0f}% -> "
                f"BypDF={rep.bypass_audit.bypass_df_exposure_pct:.1f}% ({rep.bypass_audit.bypass_length_km:.1f}km, "
                f"det={rep.bypass_audit.detour_ratio:.2f}x, {rep.bypass_audit.intercept_verdict}) | "
                f"{rep.bypass_audit.objective_keyhole_label} | {rep.solve_ms:.0f}ms"
            )
    (out_dir / "phase3_qualification_report.json").write_text(json.dumps(results, indent=2))
    return results


if __name__ == "__main__":
    arg_tiers = {a.upper() for a in sys.argv[1:]} if len(sys.argv) > 1 else None
    run_phase3(arg_tiers)
