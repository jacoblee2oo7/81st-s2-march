"""Unit & Integration Tests for Phase 3 Blue 81st MBCT ORBAT, RCP Correlation & Asymmetric Bypass."""

from __future__ import annotations

import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.render_orbat_svg import render_orbat_svg
from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.unified_sittemp_solver import solve_unified_sittemp
from ipb_compiler.layer5_wargame import export_wargame_geojson, render_wargame_plate, run_wargame_analysis


class TestWargameRcpPhase3(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = IPBFoundationDB()
        cls.terr = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.db.close()

    def test_blue_orbat_parity_and_friendly_svg_symbols(self) -> None:
        roll = {r["vehicle_id"]: (r["qty_current"], r["qty_authorized"]) for r in self.db.get_orbat_equipment_rollup("BDE_81_MBCT")}
        self.assertEqual(roll["M1301_ISV"], (210, 210))
        self.assertEqual(roll["MBCT_DISMOUNT_INF"], (120, 120))
        self.assertEqual(roll["ATGM_JAVELIN"], (48, 48))
        self.assertEqual(roll["HOW_M777A2"], (18, 18))
        self.assertEqual(roll["MTR_M120"], (12, 12))
        self.assertEqual(roll["BLUE_UAS_GHOSTX"], (24, 24))
        self.assertEqual(roll["ATGM_TOW"], (6, 6))

        svg = render_orbat_svg(self.db, "BDE_81_MBCT", max_depth=2)
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertIn("FRIENDLY ORBAT LINE &amp; BLOCK", svg)
        self.assertIn("1-204 IN (ISV)", svg)
        self.assertIn("2-146 FA BN", svg)

    def test_wargame_central_ifv_and_towed_mtzd_counterfire_flip(self) -> None:
        sit_21 = solve_unified_sittemp(
            self.db, self.terr, "BTG_21_MECH_APC", "BTG_AREA_DEFENSE",
            ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"],
            "AA_BLUE_OPT1_CENTRAL", "T_W_21APC", anchor_kt_id="K1", adaptation_phase="ADAPTED_MBCT",
        )
        rep_bn = run_wargame_analysis(self.db, self.terr, sit_21, blue_unit_id="BN_1_204_IN")
        rep_bde = run_wargame_analysis(self.db, self.terr, sit_21, blue_unit_id="BDE_81_MBCT")
        self.assertTrue(rep_bn.all_hard_gates_passed, msg=[g for g in rep_bn.qa_gates if not g.passed])
        self.assertTrue(rep_bde.all_hard_gates_passed, msg=[g for g in rep_bde.qa_gates if not g.passed])
        # Whole BDE must have strictly higher RCP ratio than single BN
        self.assertGreater(rep_bde.rcp.overall_force_ratio, rep_bn.rcp.overall_force_ratio)
        # Counterfire vs SP 2S19M1 (90s dwell) shows Red mobility edge despite Blue range advantage
        self.assertEqual(rep_bde.rcp.counterfire.verdict, "BLUE_RANGE_EDGE_RED_MOBILITY_EDGE")

        # Compare vs 12th MTZD Towed 2A65 (210s dwell): Counterfire flips to Blue overmatch!
        sit_12 = solve_unified_sittemp(
            self.db, self.terr, "BTG_12_MTZD", "BTG_AREA_DEFENSE",
            ["AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_OPT1_CENTRAL"],
            "AA_BLUE_OPT1_NORTH_GRANITE", "T_W_12MTZD", anchor_kt_id="K6", adaptation_phase="ADAPTED_MBCT",
        )
        rep_12 = run_wargame_analysis(self.db, self.terr, sit_12, blue_unit_id="BDE_81_MBCT")
        self.assertTrue(rep_12.all_hard_gates_passed, msg=[g for g in rep_12.qa_gates if not g.passed])
        self.assertEqual(rep_12.rcp.counterfire.verdict, "BLUE_DECISIVE_OVERMATCH_VS_TOWED")
        self.assertGreater(rep_12.rcp.counterfire.dwell_delta_s, 0.0)

        with tempfile.TemporaryDirectory() as tmp:
            gj = export_wargame_geojson(rep_bde, Path(tmp) / "wg.geojson")
            png = render_wargame_plate(rep_bde, sit_21, self.terr, Path(tmp) / "wg.png")
            self.assertGreater(gj.stat().st_size, 1500)
            self.assertGreater(png.stat().st_size, 50000)


if __name__ == "__main__":
    unittest.main()
