"""Unit & Integration Tests for Multi-Echelon Day-by-Day Campaign Engine (Brigade/BTG + Disjoint Coordinated BN Slices)."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import DEFAULT_DB_PATH, IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer6_campaign import (
    export_campaign_bundle,
    render_campaign_analytics_chart,
    render_campaign_storyboard,
)
from ipb_compiler.layer6_campaign.campaign_engine import (
    BLUE_COMBAT_BNS,
    OPFOR_WHOLE_BTG_IDS,
    RED_SYSTEM_ROWS,
)
from scripts.run_phase4_qualification import _run_c1, _run_c2, _run_c3

EXPECTED_DB_SHA256 = "8ff99cc32dc4fa87c9aa05f94bab34720b32d91f1b90501525b48a613975617a"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


class TestCampaignMultiEchelon(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = IPBFoundationDB()
        cls.terr = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tdir = Path(cls._tmp.name)
        cls.c1 = _run_c1(cls.db, cls.terr, cls.tdir)
        cls.c2 = _run_c2(cls.db, cls.terr, cls.tdir)
        cls.c3 = _run_c3(cls.db, cls.terr, cls.tdir)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.db.close()
        cls._tmp.cleanup()

    def test_c3_four_day_top_echelon_and_disjoint_bn_pairings(self) -> None:
        rep = self.c3
        self.assertTrue(
            rep.all_hard_gates_passed,
            msg=f"Failed C3 gates: {[g for g in rep.qa_gates if not g.passed]}",
        )
        sched = rep.multi_echelon_campaign_schedule
        self.assertEqual(sched["schema_version"], "1.2")
        self.assertEqual(sched["total_days"], 4)
        self.assertEqual(sched["day_codes"], ["D+0", "D+1", "D+2", "D+3"])
        self.assertTrue(sched["echelon_parity_verified"])
        self.assertTrue(sched["bda_carryover_monotonic"])
        self.assertTrue(sched["unity_of_effort_verified"])
        self.assertTrue(sched["disjoint_red_partition_verified"])
        self.assertTrue(sched["s2_role_generic_verified"])
        self.assertEqual(sched["red_system_rows"], [rid for rid, _ in RED_SYSTEM_ROWS])
        self.assertEqual(len(sched["red_system_matrix"]), 5)

        expected_btgs = ["BTG_21_MECH_APC", "BTG_21_MECH_APC", "BTG_24_TANK", "BTG_12_MTZD"]
        expected_pairings = {
            "D+0": {
                "BN_1_204_IN": ("ME", ["BN_211_APC", "CO_21_EN", "BN_21_AT"]),
                "CO_81_MFRC": ("SE1", ["BN_2_REC", "CO_21_REC"]),
                "BN_2_146_FA": ("SE2", ["DET_21_EW", "BN_21_FA", "BN_21_AD"]),
                "BN_1_161_IN": ("SE3", ["BN_212_APC", "BN_214_TK"]),
                "BN_3_161_IN": ("SE4", ["BN_213_APC"]),
            },
            "D+1": {
                "BN_3_161_IN": ("ME", ["BN_212_APC", "BN_21_AT"]),
                "BN_1_161_IN": ("SE1", ["BN_211_APC", "CO_21_EN"]),
                "BN_1_204_IN": ("SE2", ["BN_213_APC", "BN_214_TK"]),
                "CO_81_MFRC": ("SE3", ["BN_2_REC", "CO_21_REC"]),
                "BN_2_146_FA": ("SE4", ["DET_21_EW", "BN_21_FA", "BN_21_AD"]),
            },
            "D+2": {
                "BN_1_204_IN": ("ME", ["BN_241_TK"]),
                "BN_1_161_IN": ("SE1", ["BN_242_TK"]),
                "BN_3_161_IN": ("SE2", ["BN_243_TK"]),
                "CO_81_MFRC": ("SE3", ["BN_24_MECH", "CO_24_REC", "BN_2_REC"]),
                "BN_2_146_FA": ("SE4", ["BN_24_FA", "BN_24_AD", "CO_24_EN_EW"]),
            },
            "D+3": {
                "BN_1_204_IN": ("ME", ["BN_121_MTZD"]),
                "BN_1_161_IN": ("SE1", ["BN_122_MTZD"]),
                "BN_3_161_IN": ("SE2", ["BN_123_MTZD", "BN_124_TK"]),
                "CO_81_MFRC": ("SE3", ["BN_1_REC", "CO_12_REC"]),
                "BN_2_146_FA": ("SE4", ["BN_125_FA", "BN_12_AD"]),
            },
        }

        days = sched["days"]
        self.assertEqual([d["red_btg_unit_id"] for d in days], expected_btgs)

        for day in days:
            dc = day["day_code"]
            slices = day["bn_daily_slices"]
            self.assertEqual(len(slices), len(BLUE_COMBAT_BNS))
            by_bn = {s["blue_unit_id"]: s for s in slices}
            self.assertEqual(set(by_bn.keys()), set(expected_pairings[dc].keys()))
            for buid, (exp_effort, exp_red) in expected_pairings[dc].items():
                sl = by_bn[buid]
                self.assertEqual(sl["effort_code"], exp_effort, msg=f"{dc} {buid} effort mismatch")
                self.assertEqual(sl["is_main_effort"], exp_effort == "ME")
                self.assertEqual(sl["opfor_unit_ids"], exp_red, msg=f"{dc} {buid} pairing mismatch")
                self.assertTrue(sl["corridor_label"])
                self.assertTrue(sl["red_aspect_label"])
                self.assertTrue(sl["supports_blue_label"])
                self.assertTrue(sl["coordination_trigger"])
                self.assertTrue(sl["task_verb"])
                self.assertGreater(len(sl["task_and_purpose"]), 30)

    def test_unity_of_effort_100pct_disjoint_red_partition_and_cross_bn_sync(self) -> None:
        role_sync_tokens = (
            "Enveloping",
            "Fixing",
            "Ambush",
            "Bypass",
            "Recon",
            "CAR",
            "Decisive",
            "ISV BN",
            "Flank",
            "Reserve",
            "Excalibur",
            "Towed",
            "RAAM",
            "Drinkwater",
            "Exploit",
        )
        forbidden_bn_nums = ("1-204", "1-161", "3-161", "1-82", "2-146")
        for rep in (self.c1, self.c2, self.c3):
            sched = rep.multi_echelon_campaign_schedule
            self.assertTrue(sched["unity_of_effort_verified"])
            self.assertTrue(sched["disjoint_red_partition_verified"])
            self.assertTrue(sched["s2_role_generic_verified"])
            for pr, day in zip(rep.phase_results, sched["days"]):
                # (a) Strictly ONE ME per day + SE1..SE4
                efforts = [s["effort_code"] for s in day["bn_daily_slices"]]
                self.assertEqual(efforts.count("ME"), 1, msg=f"{day['day_code']} must have exactly 1 ME")
                self.assertEqual(set(efforts), {"ME", "SE1", "SE2", "SE3", "SE4"})
                self.assertEqual(sum(1 for s in day["bn_daily_slices"] if s["is_main_effort"]), 1)
                self.assertTrue(day["single_me_verified"])

                # (b) Zero duplicate OPFOR unit_ids across the 5 Blue BNs
                flat_assigned = [ou for s in day["bn_daily_slices"] for ou in s["opfor_unit_ids"]]
                self.assertEqual(
                    len(flat_assigned),
                    len(set(flat_assigned)),
                    msg=f"{day['day_code']} has duplicate Red assignments: {flat_assigned}",
                )
                self.assertEqual(day["red_duplicate_unit_ids"], [])

                # (c) 100.0% of active non-TOC OPFOR combat/enabler units on SITTEMP map covered
                active_map_red = sorted(
                    {
                        u.unit_id
                        for u in pr.sittemp.units
                        if u.doctrinal_slot != "TOC" and u.branch_type != "HQ_CMD"
                    }
                )
                self.assertEqual(day["red_active_unit_ids"], active_map_red)
                self.assertEqual(day["red_assigned_unit_ids"], active_map_red)
                self.assertEqual(day["red_orphan_unit_ids"], [])
                self.assertEqual(day["red_coverage_pct"], 100.0)
                self.assertTrue(day["disjoint_red_targets"])

                # (d) All 5 Red-First warfighting rows present & role-generic S2 purity (zero 1-204/1-161/3-161)
                red_rows = [s["red_system_row"] for s in day["bn_daily_slices"]]
                self.assertEqual(set(red_rows), {rid for rid, _ in RED_SYSTEM_ROWS})
                aspects = [s["red_aspect_label"] for s in day["bn_daily_slices"]]
                self.assertEqual(len(aspects), len(set(aspects)), msg=f"{day['day_code']} duplicate aspects: {aspects}")
                for d_txt in (
                    day["opfor_reserve_label"],
                    day["brigade_task_and_purpose"],
                    day["combined_decisive_effort_summary"],
                ):
                    for bad_bn in forbidden_bn_nums:
                        self.assertNotIn(bad_bn, d_txt, msg=f"Hardcoded BN {bad_bn} leaked into S2 day prose: {d_txt}")
                for sl in day["bn_daily_slices"]:
                    self.assertTrue(sl["blue_capability_label"])
                    self.assertTrue(sl["red_system_label"])
                    self.assertTrue(sl["s2_supports_label"])
                    self.assertTrue(sl["s2_generic_effort_note"])
                    if sl["effort_code"] != "ME":
                        self.assertTrue(
                            any(tok in sl["s2_supports_label"] for tok in role_sync_tokens),
                            msg=f"{day['day_code']} {sl['blue_capability_label']} bad s2_supports: {sl['s2_supports_label']}",
                        )
                    self.assertGreater(len(sl["coordination_trigger"]), 15)
                    for s2_txt in (
                        sl["blue_capability_label"],
                        sl["red_system_label"],
                        sl["supports_blue_label"],
                        sl["s2_supports_label"],
                        sl["combined_effort_note"],
                        sl["s2_generic_effort_note"],
                        sl["coordination_trigger"],
                        sl["task_and_purpose"],
                    ):
                        for bad_bn in forbidden_bn_nums:
                            self.assertNotIn(bad_bn, s2_txt, msg=f"Hardcoded BN {bad_bn} leaked into S2 field: {s2_txt}")

    def test_combined_maneuver_roles_and_decisive_point_mass_rcp(self) -> None:
        valid_roles = {
            "ME_ENVELOP",
            "FIX_FORCE",
            "CAR_BLOCK",
            "COUNTER_RECON",
            "FIRES_SEAD",
            "AMBUSH_CROSSFIRE",
            "FLANK_FIX",
        }
        expected_pairs = {
            "D+0": ("BN_1_204_IN", "CO_81_MFRC"),
            "D+1": ("BN_3_161_IN", "BN_1_161_IN"),
            "D+2": ("BN_1_204_IN", "BN_1_161_IN"),
            "D+3": ("BN_1_204_IN", "BN_1_161_IN"),
        }
        sched = self.c3.multi_echelon_campaign_schedule
        for day in sched["days"]:
            dc = day["day_code"]
            self.assertTrue(day["combined_decisive_effort_summary"])
            by_uid = {s["blue_unit_id"]: s for s in day["bn_daily_slices"]}

            # Check expected decisive-point 2-BN pair symmetry & exact combined mass RCP math
            a_id, b_id = expected_pairs[dc]
            self.assertEqual(by_uid[a_id]["combined_with_blue_ids"], [b_id])
            self.assertEqual(by_uid[b_id]["combined_with_blue_ids"], [a_id])

            exp_start = round(
                (by_uid[a_id]["blue_wcp_start"] + by_uid[b_id]["blue_wcp_start"])
                / max(1.0, by_uid[a_id]["red_wcp_start"] + by_uid[b_id]["red_wcp_start"]),
                2,
            )
            exp_end = round(
                (by_uid[a_id]["blue_wcp_end"] + by_uid[b_id]["blue_wcp_end"])
                / max(1.0, by_uid[a_id]["red_wcp_end"] + by_uid[b_id]["red_wcp_end"]),
                2,
            )
            self.assertAlmostEqual(by_uid[a_id]["combined_mass_rcp_start"], exp_start, places=2)
            self.assertAlmostEqual(by_uid[a_id]["combined_mass_rcp_end"], exp_end, places=2)
            self.assertEqual(by_uid[a_id]["combined_mass_rcp_start"], by_uid[b_id]["combined_mass_rcp_start"])
            self.assertEqual(by_uid[a_id]["combined_mass_rcp_end"], by_uid[b_id]["combined_mass_rcp_end"])

            # D+1/D+2/D+3 Fix+Envelop / Crossfire pairs achieve >1.35:1 combined local start overmatch
            if dc in ("D+1", "D+2", "D+3"):
                self.assertGreaterEqual(exp_start, 1.35)
                self.assertGreaterEqual(exp_end, 2.50)

            for sl in day["bn_daily_slices"]:
                self.assertIn(sl["maneuver_role"], valid_roles)
                self.assertTrue(sl["combined_effort_note"])
                if not sl["combined_with_blue_ids"]:
                    self.assertIsNone(sl["combined_mass_rcp_start"])
                    self.assertIsNone(sl["combined_mass_rcp_end"])

    def test_zero_lone_bn_vs_whole_btg_and_rcp_sanity(self) -> None:
        for rep in (self.c1, self.c2, self.c3):
            self.assertTrue(
                rep.all_hard_gates_passed,
                msg=f"{rep.scenario_id} failed: {[g for g in rep.qa_gates if not g.passed]}",
            )
            sched = rep.multi_echelon_campaign_schedule
            for day in sched["days"]:
                self.assertEqual(day["blue_unit_id"], "BDE_81_MBCT")
                self.assertGreaterEqual(day["brigade_rcp_start"], 0.75)
                self.assertGreater(day["blue_wcp_end"], 0.0)
                self.assertGreater(day["red_wcp_end"], 0.0)

                for sl in day["bn_daily_slices"]:
                    for ouid in sl["opfor_unit_ids"]:
                        self.assertNotIn(
                            ouid,
                            OPFOR_WHOLE_BTG_IDS,
                            msg=f"Illegal lone-BN-vs-whole-BTG mismatch: {sl['blue_unit_id']} vs {ouid}",
                        )
                    calc_start = round(sl["blue_wcp_start"] / max(1.0, sl["red_wcp_start"]), 2)
                    calc_end = round(sl["blue_wcp_end"] / max(1.0, sl["red_wcp_end"]), 2)
                    self.assertAlmostEqual(sl["rcp_ratio_start"], calc_start, places=2)
                    self.assertAlmostEqual(sl["rcp_ratio_end"], calc_end, places=2)

                    if sl["effort_code"] == "ME":
                        self.assertGreaterEqual(sl["rcp_ratio_start"], 1.0)
                        self.assertGreaterEqual(sl["rcp_ratio_end"], 1.0)
                    elif sl["blue_unit_id"] in ("BN_1_204_IN", "BN_1_161_IN", "BN_3_161_IN"):
                        self.assertGreaterEqual(sl["rcp_ratio_start"], 0.55)
                        self.assertGreaterEqual(sl["rcp_ratio_end"], 0.55)
                    else:
                        self.assertGreaterEqual(sl["rcp_ratio_start"], 0.30)

    def test_monotonic_bda_carryover_across_all_four_days(self) -> None:
        sched = self.c3.multi_echelon_campaign_schedule
        days = sched["days"]
        matrix = sched["bn_carryover_matrix"]

        for i in range(len(days)):
            self.assertLessEqual(days[i]["blue_end_slant_pct"], days[i]["blue_start_slant_pct"])
            self.assertLessEqual(days[i]["red_end_slant_pct"], days[i]["red_start_slant_pct"])
            if i + 1 < len(days):
                self.assertAlmostEqual(
                    days[i + 1]["blue_start_slant_pct"],
                    days[i]["blue_end_slant_pct"],
                    places=1,
                    msg=f"Brigade carryover break between {days[i]['day_code']} and {days[i + 1]['day_code']}",
                )

        # Shared 21st APC BTG carryover D+0 -> D+1
        self.assertAlmostEqual(days[1]["red_start_slant_pct"], days[0]["red_end_slant_pct"], places=1)
        self.assertLess(days[1]["red_end_slant_pct"], days[1]["red_start_slant_pct"])

        for buid, _, _ in BLUE_COMBAT_BNS:
            rows = matrix[buid]
            self.assertEqual(len(rows), 4)
            for i in range(4):
                self.assertLessEqual(rows[i]["blue_end_slant_pct"], rows[i]["blue_start_slant_pct"])
                if i + 1 < 4:
                    self.assertAlmostEqual(
                        rows[i + 1]["blue_start_slant_pct"],
                        rows[i]["blue_end_slant_pct"],
                        places=1,
                        msg=f"BN carryover break for {buid} at {rows[i]['day_code']} -> {rows[i + 1]['day_code']}",
                    )

        # Verify actual cumulative combat losses carried forward across multiple days
        self.assertLess(matrix["BN_1_204_IN"][0]["blue_end_slant_pct"], 100.0)
        self.assertLess(matrix["BN_1_204_IN"][3]["blue_end_slant_pct"], matrix["BN_1_204_IN"][0]["blue_end_slant_pct"])
        self.assertLess(matrix["BN_1_161_IN"][1]["blue_end_slant_pct"], 100.0)
        self.assertLess(matrix["BN_3_161_IN"][2]["blue_end_slant_pct"], 100.0)

        # Shared OPFOR recon & fires/EW/AD groups carry over exact D+0 end slant into D+1 start slant
        d0_by_bn = {s["blue_unit_id"]: s for s in days[0]["bn_daily_slices"]}
        d1_by_bn = {s["blue_unit_id"]: s for s in days[1]["bn_daily_slices"]}
        for buid in ("CO_81_MFRC", "BN_2_146_FA"):
            self.assertAlmostEqual(
                d1_by_bn[buid]["red_start_slant_pct"],
                d0_by_bn[buid]["red_end_slant_pct"],
                places=1,
                msg=f"OPFOR group carryover break for {buid} D+0 -> D+1",
            )

    def test_ew_tier_progression_and_precision_fires_lockout(self) -> None:
        days = self.c3.multi_echelon_campaign_schedule["days"]

        self.assertEqual(days[0]["ew_status_end"]["ew_tier"], 2)
        self.assertTrue(days[0]["ew_status_end"]["excalibur_gps_locked"])
        self.assertEqual(days[0]["ew_status_end"]["atak_handheld_pct"], 0.0)
        self.assertEqual(days[0]["ew_status_end"]["fbcb2_vehicle_pct"], 40.0)

        self.assertEqual(days[1]["ew_status_start"]["ew_tier"], 2)
        self.assertEqual(days[1]["ew_status_end"]["ew_tier"], 0)
        self.assertFalse(days[1]["ew_status_end"]["excalibur_gps_locked"])
        self.assertTrue(days[1]["ew_status_end"]["opfor_c2_degraded_beyond_100m"])

        self.assertEqual(days[2]["ew_status_start"]["ew_tier"], 2)
        self.assertEqual(days[2]["ew_status_end"]["ew_tier"], 0)
        self.assertFalse(days[2]["ew_status_end"]["excalibur_gps_locked"])

        self.assertEqual(days[3]["ew_status_start"]["ew_tier"], 0)
        self.assertEqual(days[3]["ew_status_end"]["ew_tier"], 0)
        self.assertFalse(days[3]["ew_status_end"]["excalibur_gps_locked"])

    def test_bundle_export_prose_hygiene_latency_and_db_immutability(self) -> None:
        for rep in (self.c1, self.c2, self.c3):
            lat_gate = next(g for g in rep.qa_gates if g.gate_id == "LIVE_RECOMPILE_LATENCY_AND_DIFF")
            self.assertTrue(lat_gate.passed, msg=f"{rep.scenario_id} latency gate failed: {lat_gate}")

        out_bundle = export_campaign_bundle(self.c3, self.tdir / "export_check")
        self.assertIn("multi_echelon_json", out_bundle)
        self.assertTrue(out_bundle["json"].exists())
        self.assertTrue(out_bundle["multi_echelon_json"].exists())

        full_payload = json.loads(out_bundle["json"].read_text())
        me_payload = json.loads(out_bundle["multi_echelon_json"].read_text())
        self.assertEqual(full_payload["multi_echelon_campaign_schedule"], me_payload)
        self.assertEqual(len(me_payload["days"]), 4)

        forbidden = ("W1_1_204", "DAT_00a9", "FUN_0076", "EW_TIER_", "AA_BLUE_", "BTG_21_")
        for day in me_payload["days"]:
            for txt in (
                day["day_title"],
                day["dominant_corridor_label"],
                day["brigade_task_and_purpose"],
                day["ew_status_end"]["summary"],
            ):
                for bad in forbidden:
                    self.assertNotIn(bad, txt, msg=f"Raw ID {bad} leaked into prose: {txt}")
            for sl in day["bn_daily_slices"]:
                for txt in (
                    sl["blue_label"],
                    sl["opfor_label"],
                    sl["corridor_label"],
                    sl["red_aspect_label"],
                    sl["supports_blue_label"],
                    sl["coordination_trigger"],
                    sl["task_and_purpose"],
                ):
                    for bad in forbidden:
                        self.assertNotIn(bad, txt, msg=f"Raw ID {bad} leaked into BN prose: {txt}")

        sb = render_campaign_storyboard(self.c3.phase_results, self.terr, self.db, self.tdir / "sb_me.png")
        ch = render_campaign_analytics_chart(
            self.c3.timeline_points,
            self.tdir / "ch_me.png",
            multi_echelon_schedule=me_payload,
        )
        self.assertGreater(sb.stat().st_size, 100000)
        self.assertGreater(ch.stat().st_size, 40000)

        self.assertEqual(_sha256(DEFAULT_DB_PATH), EXPECTED_DB_SHA256)


if __name__ == "__main__":
    unittest.main()
