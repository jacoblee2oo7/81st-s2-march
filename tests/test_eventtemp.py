"""Unit & Integration Tests for Phase 2 DB4 Quadrant NAIs & Step-4b EventTempSolver."""

from __future__ import annotations

import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.unified_sittemp_solver import solve_unified_sittemp
from ipb_compiler.layer4b_eventtemp import (
    export_eventtemp_geojson,
    render_event_matrix_svg,
    render_eventtemp_plate,
    solve_eventtemp,
    utm11n_to_mgrs,
)


class TestEventTempPhase2(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = IPBFoundationDB()
        cls.terr = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.db.close()

    def test_db4_60_quadrant_nais_and_mgrs_conversion(self) -> None:
        nais = self.db.get_quadrant_nais()
        self.assertEqual(len(nais), 60)
        n401 = next(n for n in nais if n["nai_id"] == 401)
        self.assertEqual(n401["mgrs_ctr"], "NU 475 985")
        self.assertEqual(utm11n_to_mgrs(547500.0, 3898500.0, digits=6), "NU 475 985")
        self.assertEqual(utm11n_to_mgrs(542100.0, 3920400.0, digits=6), "NV 421 204")

    def test_eventtemp_e2_opt1_vs_opt2_all_6_gates_and_outputs(self) -> None:
        e1 = solve_unified_sittemp(
            self.db, self.terr, "BTG_21_MECH_APC", "BTG_AREA_DEFENSE",
            ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_MBCT_VOD_NTURN"],
            "AA_BLUE_OPT1_CENTRAL", "T_OPT1", anchor_kt_id="K1", adaptation_phase="ADAPTED_MBCT",
        )
        e2 = solve_unified_sittemp(
            self.db, self.terr, "BTG_21_MECH_APC", "BTG_AREA_DEFENSE",
            ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"],
            "AA_BLUE_OPT2_WHALE_HOOK", "T_OPT2", anchor_kt_id="K4", adaptation_phase="ADAPTED_MBCT",
        )
        ev = solve_eventtemp(
            self.db,
            e1,
            e2,
            "T_E2_OPT1_VS_OPT2",
            extra_tpl_axes=[("AA_BLUE_MBCT_VOD_NTURN", "M1301_ISV"), ("AA_BLUE_MBCT_VOD_NTURN", "BTR_80A")],
        )
        self.assertTrue(ev.all_hard_gates_passed, msg=f"Failed gates: {[g for g in ev.qa_gates if not g.passed]}")
        self.assertGreaterEqual(len(ev.active_nais), 6)
        self.assertGreaterEqual(len(ev.tais), 3)
        self.assertGreaterEqual(len(ev.hptl), 5)
        self.assertGreaterEqual(len(ev.dsm), 3)

        svg = render_event_matrix_svg(ev)
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertIn("HIGH-PAYOFF TARGET LIST", svg)

        with tempfile.TemporaryDirectory() as tmp:
            gj = export_eventtemp_geojson(ev, Path(tmp) / "ev.geojson")
            png = render_eventtemp_plate(ev, e1, e2, self.terr, Path(tmp) / "ev.png")
            self.assertGreater(gj.stat().st_size, 3000)
            self.assertGreater(png.stat().st_size, 50000)


if __name__ == "__main__":
    unittest.main()
