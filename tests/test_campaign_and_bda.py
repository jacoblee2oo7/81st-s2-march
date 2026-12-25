"""Unit & Integration Tests for Phase 4 Stateful 96-Hr NTC Campaign, Live BDA & Sighting Pins."""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import DEFAULT_DB_PATH, IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4b_eventtemp.eventtemp_solver import mgrs_to_utm11n, utm11n_to_mgrs
from ipb_compiler.layer6_campaign import (
    CampaignEngine,
    CampaignStateStore,
    evaluate_campaign_qa_gates,
    export_campaign_bundle,
    render_campaign_analytics_chart,
    render_campaign_storyboard,
)
from scripts.run_phase4_qualification import _run_c3


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


class TestCampaignAndBdaPhase4(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = IPBFoundationDB()
        cls.terr = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.db.close()

    def test_mgrs_nu_nv_roundtrip_and_quadrant_nai_match(self) -> None:
        # Both NU (< 3,900,000) and NV (>= 3,900,000) round-trip cleanly
        for ux, uy, sq in [(544000.0, 3896000.0, "NU"), (543200.0, 3907500.0, "NV")]:
            m8 = utm11n_to_mgrs(ux, uy, digits=8)
            self.assertIn(sq, m8)
            rx, ry = mgrs_to_utm11n(m8)
            self.assertLessEqual(math.hypot(rx - ux, ry - uy), 10.0)
            m6 = utm11n_to_mgrs(ux, uy, digits=6)
            rx6, ry6 = mgrs_to_utm11n(m6)
            self.assertLessEqual(math.hypot(rx6 - ux, ry6 - uy), 75.0)

        # Pin at quadrant NAI center auto-matches nai_code
        nais = self.db.get_quadrant_nais(bounds=(524000, 3892000, 558000, 3924000))
        target_nai = nais[len(nais) // 2]
        with tempfile.TemporaryDirectory() as tmp:
            with CampaignStateStore(Path(tmp) / "state.sqlite") as store:
                store.create_campaign("T_MGRS", "MGRS NAI Match")
                s = store.pin_sighting(
                    self.db,
                    "T_MGRS",
                    hour_h=6.0,
                    unit_id="CO_21_REC",
                    x=float(target_nai["cx"]),
                    y=float(target_nai["cy"]),
                )
                self.assertEqual(s["nai_code"], target_nai["nai_code"])

    def test_recursive_bda_conservation_and_fan_collapse(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with CampaignStateStore(Path(tmp) / "state.sqlite") as store:
                store.create_campaign("T_BDA", "BDA Conservation", enemy_adaptation_phase="ADAPTED_MBCT")
                store.update_campaign_state("T_BDA", current_phase_idx=1, current_hour_h=24.0, blue_aa_ids=["AA_BLUE_OPT1_CENTRAL"], main_effort_aa_id="AA_BLUE_OPT1_CENTRAL")
                engine = CampaignEngine(self.db, self.terr, store)
                base = engine.compile_current_phase("T_BDA", save_snapshot=True)
                u_before = next(u for u in base.sittemp.units if u.unit_id == "BN_211_APC")
                self.assertGreater(len(u_before.df_fan_xy), 4)

                # Destroy BN_211_APC (>90%) + attrit Blue BDE_81_MBCT at BN level
                store.log_bda(self.db, "T_BDA", hour_h=26.0, unit_id="BN_1_204_IN", vehicle_id="M1301_ISV", destroyed_qty=10)
                after, diff = engine.apply_bda_and_recompile(
                    "T_BDA", hour_h=27.0, unit_id="BN_211_APC", attrition_pct=92.0, prev_result=base
                )
                u_after = next(u for u in after.sittemp.units if u.unit_id == "BN_211_APC")
                self.assertLessEqual(u_after.bda_pct, 15.0)
                self.assertEqual(u_after.df_fan_xy, [])
                self.assertIn("BN_211_APC", diff.df_fans_removed)
                self.assertLess(after.blue_slant_pct, 100.0)
                self.assertLess(after.red_slant_pct, base.red_slant_pct)
                self.assertNotEqual(after.wargame.rcp.overall_force_ratio, base.wargame.rcp.overall_force_ratio)
                self.assertTrue(after.sittemp.all_hard_gates_passed)
                self.assertTrue(after.wargame.all_hard_gates_passed)

    def test_live_sighting_pin_reanchor_and_qa_gates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with CampaignStateStore(Path(tmp) / "state.sqlite") as store:
                store.create_campaign(
                    "T_PIN",
                    "Pin FEBA Reanchor",
                    blue_aa_ids=["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE"],
                    main_effort_aa_id="AA_BLUE_OPT1_CENTRAL",
                    enemy_adaptation_phase="ADAPTED_MBCT",
                )
                store.update_campaign_state("T_PIN", current_phase_idx=1, current_hour_h=24.0)
                engine = CampaignEngine(self.db, self.terr, store)
                base = engine.compile_current_phase("T_PIN", save_snapshot=True)

                # Intentionally pin BN_211_APC at an off-road location shifted along the Central corridor
                px, py = 543500.0, 3907200.0
                pinned_res, diff = engine.apply_sighting_and_recompile(
                    "T_PIN", hour_h=29.0, unit_id="BN_211_APC", mgrs=utm11n_to_mgrs(px, py, digits=8), prev_result=base
                )
                u211 = next(u for u in pinned_res.sittemp.units if u.unit_id == "BN_211_APC")
                self.assertEqual(u211.status, "confirmed")
                self.assertLessEqual(math.hypot(u211.x - px, u211.y - py), 10.0)
                self.assertIsNotNone(diff.pinned_unit_shift_m)
                self.assertGreater(diff.pinned_unit_shift_m or 0.0, 100.0)
                self.assertTrue(pinned_res.sittemp.all_hard_gates_passed, msg=f"Gates: {pinned_res.sittemp.qa_gates}")
                self.assertTrue(pinned_res.wargame.all_hard_gates_passed)

                gates = evaluate_campaign_qa_gates(self.db, store, "T_PIN", [pinned_res], [diff])
                self.assertTrue(all(g.passed for g in gates if g.severity == "HARD"), msg=f"Failed gates: {[g for g in gates if not g.passed]}")

    def test_full_96hr_campaign_dp_transitions_cli_and_immutability(self) -> None:
        sha_before = _sha256(DEFAULT_DB_PATH)
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            rep = _run_c3(self.db, self.terr, tdir)
            self.assertTrue(rep.all_hard_gates_passed, msg=f"Failed C3 gates: {[g for g in rep.qa_gates if not g.passed]}")
            self.assertEqual(len(rep.phase_results), 4)
            self.assertEqual([p.phase_code for p in rep.phase_results], [
                "P0_D0_SEC_ZONE", "P1_D1_MAIN_DEFENSE", "P2_D2_TANK_CATK", "P3_D3_MTZD_RELIEF"
            ])
            # P1 auto-switched to ADAPTED_MBCT and HASTY prep below 48% slant
            self.assertEqual(rep.phase_results[1].adaptation_phase, "ADAPTED_MBCT")
            self.assertEqual(rep.phase_results[1].prep_state, "HASTY")
            # P3 verifies counterfire dwell dominance vs 2A65 towed
            self.assertEqual(rep.phase_results[3].wargame.rcp.counterfire.verdict, "BLUE_DECISIVE_OVERMATCH_VS_TOWED")

            sb = render_campaign_storyboard(rep.phase_results, self.terr, self.db, tdir / "sb.png")
            ch = render_campaign_analytics_chart(rep.timeline_points, tdir / "ch.png")
            bundle = export_campaign_bundle(rep, tdir)
            self.assertGreater(sb.stat().st_size, 100000)
            self.assertGreater(ch.stat().st_size, 40000)
            self.assertGreater(bundle["geojson"].stat().st_size, 2000)

            # Subprocess CLI smoke test against separate temp state DB
            cli_db = tdir / "cli_state.sqlite"
            cli = str(ROOT / "scripts" / "ipb_campaign_cli.py")
            for cmd in [
                [sys.executable, cli, "--state-db", str(cli_db), "init", "--campaign-id", "CLI_T", "--name", "CLI Test"],
                [sys.executable, cli, "--state-db", str(cli_db), "log-bda", "--campaign-id", "CLI_T", "--hour", "10", "--unit", "BN_211_APC", "--destroyed", "12"],
                [sys.executable, cli, "--state-db", str(cli_db), "pin-sighting", "--campaign-id", "CLI_T", "--hour", "12", "--unit", "CO_21_REC", "--mgrs", "11S NU 3520 9820"],
                [sys.executable, cli, "--state-db", str(cli_db), "advance", "--campaign-id", "CLI_T", "--hour", "24"],
            ]:
                r = subprocess.run(cmd, check=True, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0)

            st_res = subprocess.run(
                [sys.executable, cli, "--state-db", str(cli_db), "status", "--campaign-id", "CLI_T", "--json"],
                check=True, capture_output=True, text=True,
            )
            payload = json.loads(st_res.stdout)
            self.assertEqual(payload["campaign"]["current_phase_idx"], 1)
            self.assertEqual(payload["campaign"]["enemy_adaptation_phase"], "ADAPTED_MBCT")
            self.assertLess(payload["btg21_slant_pct"], 100.0)

        self.assertEqual(sha_before, _sha256(DEFAULT_DB_PATH))


if __name__ == "__main__":
    unittest.main()
