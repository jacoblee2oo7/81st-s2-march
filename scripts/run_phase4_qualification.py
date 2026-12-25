#!/usr/bin/env python3
"""Phase 4 Progressive Qualification: C1 (Small) -> C2 (Medium) -> C3 (Full 96-Hr NTC Campaign Arc)."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import DEFAULT_DB_PATH, IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4b_eventtemp.eventtemp_solver import utm11n_to_mgrs
from ipb_compiler.layer6_campaign import (
    CampaignEngine,
    CampaignExecutionReport,
    CampaignPhaseResult,
    CampaignStateStore,
    RecompileDiff,
    evaluate_campaign_qa_gates,
    export_campaign_bundle,
    render_campaign_analytics_chart,
    render_campaign_storyboard,
)
from ipb_compiler.layer6_campaign.campaign_engine import build_multi_echelon_campaign_schedule


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _run_c1(db: IPBFoundationDB, terrain: FortIrwinTerrainAdapter, out_dir: Path) -> CampaignExecutionReport:
    cid = "C1_LIVE_PIN_AND_BDA_DELTA"
    store_path = out_dir / f"{cid}.sqlite"
    if store_path.exists():
        store_path.unlink()

    with CampaignStateStore(store_path) as store:
        store.create_campaign(
            cid,
            "Small Scope: Live MGRS Sighting Pin & BDA Fan Collapse",
            blue_aa_ids=["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE"],
            main_effort_aa_id="AA_BLUE_OPT1_CENTRAL",
            enemy_adaptation_phase="ADAPTED_MBCT",
            overwrite=True,
        )
        store.update_campaign_state(cid, current_phase_idx=1, current_hour_h=24.0)
        engine = CampaignEngine(db, terrain, store)

        p1_base = engine.compile_current_phase(cid, save_snapshot=True)
        diffs: list[RecompileDiff] = []

        # Live MGRS Sighting Pin on BN_211_APC shifting 1st echelon FEBA forward/north inside Central corridor
        mgrs_pin = utm11n_to_mgrs(544100.0, 3907400.0, digits=8)
        p1_pin, d_pin = engine.apply_sighting_and_recompile(
            cid, hour_h=28.0, unit_id="BN_211_APC", mgrs=mgrs_pin, source="MFRC_GHOSTX", prev_result=p1_base
        )
        diffs.append(d_pin)

        # Live BDA neutralizing BN_211_APC (>88% attrition) -> fan removal & RCP shift
        p1_bda, d_bda = engine.apply_bda_and_recompile(
            cid,
            hour_h=30.0,
            unit_id="BN_211_APC",
            attrition_pct=90.0,
            source="M777A2_FIRES",
            notes="211 APC BP-1 suppressed/destroyed prior to breach",
            prev_result=p1_pin,
        )
        diffs.append(d_bda)

        phase_results = [p1_bda]
        snaps = store.list_phase_snapshots(cid)
        gates = evaluate_campaign_qa_gates(db, store, cid, phase_results, diffs)
        tot_ms = round(p1_base.compile_ms + p1_pin.compile_ms + p1_bda.compile_ms, 1)
        sched = build_multi_echelon_campaign_schedule(phase_results, scenario_id=cid, campaign_id=cid)
        return CampaignExecutionReport(
            scenario_id=cid,
            campaign_id=cid,
            phase_results=phase_results,
            diffs=diffs,
            timeline_points=snaps,
            qa_gates=gates,
            all_hard_gates_passed=all(g.passed for g in gates if g.severity == "HARD"),
            total_ms=tot_ms,
            multi_echelon_campaign_schedule=sched,
        )


def _run_c2(db: IPBFoundationDB, terrain: FortIrwinTerrainAdapter, out_dir: Path) -> CampaignExecutionReport:
    cid = "C2_48HR_SEC_ZONE_TO_MAIN_DEF_ADAPTATION"
    store_path = out_dir / f"{cid}.sqlite"
    if store_path.exists():
        store_path.unlink()

    with CampaignStateStore(store_path) as store:
        store.create_campaign(cid, "Medium Scope: 48-Hr SecZone Day-1 -> Main Def Adapted MBCT", overwrite=True)
        engine = CampaignEngine(db, terrain, store)

        p0_init = engine.compile_current_phase(cid, save_snapshot=True)
        diffs: list[RecompileDiff] = []

        # H+12h: Guard contact + Blue ISV attrition
        p0_pin, d1 = engine.apply_sighting_and_recompile(
            cid, hour_h=12.0, unit_id="BN_211_APC", x=543800.0, y=3895600.0, source="MFRC_SCOUT", prev_result=p0_init
        )
        diffs.append(d1)
        store.log_bda(db, cid, hour_h=14.0, unit_id="BN_1_204_IN", vehicle_id="M1301_ISV", destroyed_qty=5, source="OPFOR_ATGM")
        p0_end, d2 = engine.apply_bda_and_recompile(
            cid, hour_h=16.0, unit_id="BN_211_APC", vehicle_id="BTR_80A", destroyed_qty=14, source="1_204_JAVELIN", prev_result=p0_pin
        )
        diffs.append(d2)

        # H+24h: Advance to P1 Main Defense -> auto ADAPTED_MBCT
        p1_base = engine.advance_phase(cid, new_hour_h=24.0)
        # H+33-38h: Counter-EW + deep HVT fires + 21st APC attrition forcing HASTY prep (<48%)
        store.log_bda(db, cid, hour_h=33.0, unit_id="DET_21_EW", attrition_pct=90.0, source="2_146_COUNTER_EW")
        store.log_bda(db, cid, hour_h=34.0, unit_id="BN_21_FA", attrition_pct=90.0, source="2_146_COUNTERFIRE")
        store.log_bda(db, cid, hour_h=36.0, unit_id="BN_212_APC", attrition_pct=88.0, source="1_161_FLANK_JAV")
        p1_end, d3 = engine.apply_bda_and_recompile(
            cid, hour_h=38.0, unit_id="BN_213_APC", attrition_pct=70.0, source="81_MBCT_ASSAULT", prev_result=p1_base
        )
        diffs.append(d3)

        phase_results = [p0_end, p1_end]
        snaps = store.list_phase_snapshots(cid)
        gates = evaluate_campaign_qa_gates(db, store, cid, phase_results, diffs)
        tot_ms = round(sum(r.compile_ms for r in [p0_init, p0_pin, p0_end, p1_base, p1_end]), 1)
        sched = build_multi_echelon_campaign_schedule(phase_results, scenario_id=cid, campaign_id=cid)
        return CampaignExecutionReport(
            scenario_id=cid,
            campaign_id=cid,
            phase_results=phase_results,
            diffs=diffs,
            timeline_points=snaps,
            qa_gates=gates,
            all_hard_gates_passed=all(g.passed for g in gates if g.severity == "HARD"),
            total_ms=tot_ms,
            multi_echelon_campaign_schedule=sched,
        )


def _run_c3(db: IPBFoundationDB, terrain: FortIrwinTerrainAdapter, out_dir: Path) -> CampaignExecutionReport:
    cid = "C3_FULL_96HR_NTC_CAMPAIGN_ARC"
    store_path = out_dir / f"{cid}.sqlite"
    if store_path.exists():
        store_path.unlink()

    with CampaignStateStore(store_path) as store:
        store.create_campaign(cid, "Scaled 96-Hr NTC Campaign: P0 SecZone -> P1 MainDef -> P2 24TK CATK -> P3 12MTZD Granite", overwrite=True)
        engine = CampaignEngine(db, terrain, store)
        diffs: list[RecompileDiff] = []

        # Phase 0 (D+0): Security Zone & Counter-Recon (0-24h) — 21st EW/UAS Tier 2 active
        p0_init = engine.compile_current_phase(cid, save_snapshot=True)
        p0_pin, dp0 = engine.apply_sighting_and_recompile(
            cid, hour_h=10.0, unit_id="BN_211_APC", x=543800.0, y=3895600.0, source="MFRC_GHOSTX", prev_result=p0_init
        )
        diffs.append(dp0)
        store.log_bda(db, cid, hour_h=14.0, unit_id="BN_1_204_IN", vehicle_id="M1301_ISV", destroyed_qty=6, source="BTG_SEC_ZONE")
        store.log_bda(db, cid, hour_h=16.0, unit_id="CO_81_MFRC", vehicle_id="M1301_ISV", destroyed_qty=2, source="OPFOR_RECON_SCREEN")
        store.log_bda(db, cid, hour_h=16.5, unit_id="CO_21_REC", attrition_pct=30.0, source="1_82_CAV_COUNTER_RECON")
        p0_end, db0 = engine.apply_bda_and_recompile(
            cid, hour_h=18.0, unit_id="BN_211_APC", vehicle_id="BTR_80A", destroyed_qty=8, source="1_204_WHALE_JAVELIN", prev_result=p0_pin
        )
        diffs.append(db0)

        # Phase 1 (D+1): 21st APC Main Defense & Day-2 Adaptation (24-48h) -> ADAPTED_MBCT + EW Tier 2->0
        p1_init = engine.advance_phase(cid, new_hour_h=24.0)
        store.log_bda(db, cid, hour_h=29.0, unit_id="DET_21_EW", attrition_pct=90.0, source="2_146_COUNTER_EW")
        store.log_bda(db, cid, hour_h=30.0, unit_id="BN_21_FA", attrition_pct=90.0, source="2_146_COUNTERFIRE")
        store.log_bda(db, cid, hour_h=31.0, unit_id="BN_21_AD", attrition_pct=45.0, source="2_146_SEAD")
        store.log_bda(db, cid, hour_h=33.0, unit_id="BN_212_APC", attrition_pct=88.0, source="3_161_ME_SADDLE_JAV")
        store.log_bda(db, cid, hour_h=35.0, unit_id="BN_211_APC", attrition_pct=85.0, source="1_161_SE1_NORTH_BREACH")
        store.log_bda(db, cid, hour_h=36.0, unit_id="BN_1_161_IN", vehicle_id="M1301_ISV", destroyed_qty=18, source="BTG_OBS_FIRES")
        store.log_bda(db, cid, hour_h=37.0, unit_id="BN_214_TK", attrition_pct=35.0, source="1_204_SE2_CAR_AMBUSH")
        p1_end, db1 = engine.apply_bda_and_recompile(
            cid, hour_h=38.0, unit_id="BN_213_APC", attrition_pct=80.0, source="1_204_SE2_DEPTH_BLOCK", prev_result=p1_init
        )
        diffs.append(db1)

        # Phase 2 (D+2): 24th Tank BTG Spoiling Attack Counter-Fight (48-72h) — BN Javelin ambushes + EW Tier 2->0
        p2_init = engine.advance_phase(cid, new_hour_h=48.0)
        p2_pin, dp2 = engine.apply_sighting_and_recompile(
            cid, hour_h=54.0, unit_id="BN_241_TK", x=546200.0, y=3908800.0, source="MFRC_GHOSTX", prev_result=p2_init
        )
        diffs.append(dp2)
        store.log_bda(db, cid, hour_h=57.0, unit_id="CO_24_EN_EW", attrition_pct=85.0, source="2_146_COUNTER_EW")
        store.log_bda(db, cid, hour_h=58.0, unit_id="BN_24_FA", attrition_pct=88.0, source="2_146_M777A2")
        store.log_bda(db, cid, hour_h=60.0, unit_id="BN_241_TK", attrition_pct=70.0, source="1_204_JAVELIN_DML")
        store.log_bda(db, cid, hour_h=61.0, unit_id="BN_243_TK", attrition_pct=65.0, source="3_161_SOUTH_SPUR_JAV")
        store.log_bda(db, cid, hour_h=61.5, unit_id="BN_24_MECH", attrition_pct=35.0, source="1_82_CAV_SCREEN_FIRES")
        store.log_bda(db, cid, hour_h=62.0, unit_id="BN_3_161_IN", vehicle_id="M1301_ISV", destroyed_qty=20, source="24_TK_SPOIL")
        p2_end, db2 = engine.apply_bda_and_recompile(
            cid, hour_h=64.0, unit_id="BN_242_TK", attrition_pct=70.0, source="1_161_NORTH_JAV", prev_result=p2_pin
        )
        diffs.append(db2)

        # Phase 3 (D+3): 12th MTZD Relief in Place at Granite Pass (72-96h) — EW Tier 0 Clear + Counterfire Overmatch
        p3_init = engine.advance_phase(cid, new_hour_h=72.0)
        p3_pin, dp3 = engine.apply_sighting_and_recompile(
            cid, hour_h=80.0, unit_id="BN_121_MTZD", x=546000.0, y=3919800.0, source="MFRC_RIDGE_INFIL", prev_result=p3_init
        )
        diffs.append(dp3)
        store.log_bda(db, cid, hour_h=82.0, unit_id="BN_121_MTZD", attrition_pct=45.0, source="1_204_ME_GRANITE_BYPASS")
        store.log_bda(db, cid, hour_h=83.0, unit_id="BN_122_MTZD", attrition_pct=35.0, source="1_161_SE1_WEST_GRANITE")
        store.log_bda(db, cid, hour_h=84.0, unit_id="BN_1_204_IN", vehicle_id="M1301_ISV", destroyed_qty=8, source="GRANITE_MORTAR")
        store.log_bda(db, cid, hour_h=85.0, unit_id="BN_124_TK", attrition_pct=30.0, source="3_161_SE2_CAR_AMBUSH")
        p3_end, db3 = engine.apply_bda_and_recompile(
            cid, hour_h=86.0, unit_id="BN_125_FA", attrition_pct=90.0, source="2_146_SE4_COUNTERFIRE_DOMINANCE", prev_result=p3_pin
        )
        diffs.append(db3)

        phase_results = [p0_end, p1_end, p2_end, p3_end]
        snaps = store.list_phase_snapshots(cid)
        gates = evaluate_campaign_qa_gates(db, store, cid, phase_results, diffs)
        all_compiled = [p0_init, p0_pin, p0_end, p1_init, p1_end, p2_init, p2_pin, p2_end, p3_init, p3_pin, p3_end]
        tot_ms = round(sum(r.compile_ms for r in all_compiled), 1)
        sched = build_multi_echelon_campaign_schedule(phase_results, scenario_id=cid, campaign_id=cid)
        return CampaignExecutionReport(
            scenario_id=cid,
            campaign_id=cid,
            phase_results=phase_results,
            diffs=diffs,
            timeline_points=snaps,
            qa_gates=gates,
            all_hard_gates_passed=all(g.passed for g in gates if g.severity == "HARD"),
            total_ms=tot_ms,
            multi_echelon_campaign_schedule=sched,
        )


def main() -> int:
    out_dir = ROOT / "out" / "campaign_reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    pilot_dir = Path("out/qa_artifacts/ipb_pilot")
    pilot_dir.mkdir(parents=True, exist_ok=True)

    sha_before = _sha256(DEFAULT_DB_PATH)
    terrain = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)

    reports: list[CampaignExecutionReport] = []
    with IPBFoundationDB() as db:
        for tier, fn in [("SMALL ", _run_c1), ("MEDIUM", _run_c2), ("SCALED", _run_c3)]:
            rep = fn(db, terrain, out_dir)
            reports.append(rep)
            bundle = export_campaign_bundle(rep, out_dir)
            failed = [g.gate_id for g in rep.qa_gates if not g.passed]
            last_pr = rep.phase_results[-1]
            sched = rep.multi_echelon_campaign_schedule
            print(
                f"[{tier}] {rep.scenario_id:38s} | pass={rep.all_hard_gates_passed} ({sum(g.passed for g in rep.qa_gates)}/{len(rep.qa_gates)}) failed={failed} | "
                f"Days={sched.get('day_codes')} | Blue={last_pr.blue_slant_pct:.1f}% Red={last_pr.red_slant_pct:.1f}% | "
                f"RCP={last_pr.wargame.rcp.overall_force_ratio:.2f}:1 | {rep.total_ms:.0f}ms"
            )
            if rep.scenario_id == "C3_FULL_96HR_NTC_CAMPAIGN_ARC":
                sb = render_campaign_storyboard(rep.phase_results, terrain, db, out_dir / "campaign_C3_96hr_storyboard.png")
                ch = render_campaign_analytics_chart(
                    rep.timeline_points,
                    out_dir / "campaign_C3_96hr_analytics.png",
                    multi_echelon_schedule=sched,
                )
                shutil.copy2(sb, pilot_dir / sb.name)
                shutil.copy2(ch, pilot_dir / ch.name)
                _ = bundle

    sha_after = _sha256(DEFAULT_DB_PATH)
    if sha_before != sha_after:
        raise RuntimeError(f"Foundation DB mutated! before={sha_before} after={sha_after}")

    summary = {
        "foundation_db_sha256_verified": sha_after,
        "scenarios": [
            {
                "scenario_id": r.scenario_id,
                "all_hard_gates_passed": r.all_hard_gates_passed,
                "qa_gates": [{"gate_id": g.gate_id, "passed": g.passed, "metric": g.metric} for g in r.qa_gates],
                "diffs": [d.summary for d in r.diffs],
                "final_blue_slant_pct": r.phase_results[-1].blue_slant_pct,
                "final_red_slant_pct": r.phase_results[-1].red_slant_pct,
                "multi_echelon_summary": {
                    "day_codes": r.multi_echelon_campaign_schedule.get("day_codes", []),
                    "total_days": r.multi_echelon_campaign_schedule.get("total_days", 0),
                    "echelon_parity_verified": r.multi_echelon_campaign_schedule.get("echelon_parity_verified", False),
                    "bda_carryover_monotonic": r.multi_echelon_campaign_schedule.get("bda_carryover_monotonic", False),
                    "unity_of_effort_verified": r.multi_echelon_campaign_schedule.get("unity_of_effort_verified", False),
                    "disjoint_red_partition_verified": r.multi_echelon_campaign_schedule.get("disjoint_red_partition_verified", False),
                    "multi_echelon_json": f"out/campaign_reports/{r.scenario_id}_multi_echelon.json",
                },
            }
            for r in reports
        ],
    }
    (out_dir / "phase4_qualification_report.json").write_text(json.dumps(summary, indent=2))
    print(f"Foundation DB SHA-256 unchanged: {sha_after[:16]}...")
    return 0 if all(r.all_hard_gates_passed for r in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
