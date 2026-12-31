"""Unit & Integration Tests for Recursive DB 2b ORBAT & Step-3 ThreatTempSolver."""

from __future__ import annotations

import json
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.build_all import build_foundation_database
from ipb_compiler.foundation_db.render_orbat_svg import render_orbat_svg
from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer3_threattemp import render_threattemp_svg, solve_threattemp


class TestOrbatAndThreatTemp(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.summary = build_foundation_database()
        cls.db = IPBFoundationDB()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.db.close()

    def test_orbat_counts_and_zero_double_counting(self) -> None:
        audit = self.db.integrity_audit()
        self.assertTrue(audit["ok"])
        self.assertEqual(audit["fk_errors"], [])
        self.assertGreaterEqual(audit["table_counts"]["orbat_units"], 75)
        self.assertGreaterEqual(audit["table_counts"]["orbat_unit_equipment"], 65)

        # Critical invariant: ZERO rows in orbat_unit_equipment may belong to a non-leaf node
        non_leaf_eq = self.db.conn.execute(
            """SELECT DISTINCT eq.unit_id
               FROM orbat_unit_equipment eq
               WHERE EXISTS (SELECT 1 FROM orbat_units c WHERE c.parent_unit_id = eq.unit_id)"""
        ).fetchall()
        self.assertEqual(len(non_leaf_eq), 0)

    def test_recursive_rollup_math(self) -> None:
        r21 = {r["vehicle_id"]: r for r in self.db.get_orbat_equipment_rollup("BTG_21_MECH_APC")}
        # 211 (38) + 212 (42) + 213 (44) + 21 Rec (7) = 131 current / 167 auth BTR-80A
        self.assertEqual((r21["BTR_80A"]["qty_current"], r21["BTR_80A"]["qty_authorized"]), (131, 167))
        # 214 TK (9+8+8=25/31) + 2411 TK Att (8/10) = 33/41 T-90A
        self.assertEqual((r21["T_90A"]["qty_current"], r21["T_90A"]["qty_authorized"]), (33, 41))
        # 21 FA (4+4+4=12/18) + 251 FA Att (16/18) = 28/36 2S19M1
        self.assertEqual((r21["SPH_2S19M1"]["qty_current"], r21["SPH_2S19M1"]["qty_authorized"]), (28, 36))

        r111 = {r["vehicle_id"]: r for r in self.db.get_orbat_equipment_rollup("BTG_111_MECH_IFV")}
        self.assertEqual((r111["BMP_3M"]["qty_current"], r111["BMP_3M"]["qty_authorized"]), (30, 30))
        self.assertEqual((r111["T_90M"]["qty_current"], r111["T_90M"]["qty_authorized"]), (10, 10))
        self.assertEqual((r111["BRM_3K"]["qty_current"], r111["BRM_3K"]["qty_authorized"]), (6, 6))
        self.assertEqual((r111["SPH_2S19M1"]["qty_current"], r111["SPH_2S19M1"]["qty_authorized"]), (12, 12))

        rdiv2 = {r["vehicle_id"]: r for r in self.db.get_orbat_equipment_rollup("DIV_2_MECH")}
        self.assertGreater(rdiv2["BTR_80A"]["qty_authorized"], r21["BTR_80A"]["qty_authorized"])
        self.assertGreater(rdiv2["T_90A"]["qty_authorized"], r21["T_90A"]["qty_authorized"])

    def test_orbat_svg_renders_valid_xml_no_utm(self) -> None:
        for uid, md in [
            ("DIV_2_MECH", 1),
            ("BTG_21_MECH_APC", 2),
            ("BTG_111_MECH_IFV", 2),
            ("BTG_12_MTZD", 2),
            ("BTG_24_TANK", 2),
        ]:
            svg = render_orbat_svg(self.db, uid, max_depth=md)
            root = ET.fromstring(svg)
            self.assertTrue(root.tag.endswith("svg"))
            self.assertIsNone(re.search(r"\b3[89]\d{5}\b|\b5[345]\d{4}\b", svg))
        s21 = render_orbat_svg(self.db, "BTG_21_MECH_APC", max_depth=2)
        self.assertIn("211th APC BN", s21)
        self.assertIn("2411 TK Co", s21)
        self.assertIn("251 FA BN", s21)

    def test_threattemp_solver_and_svg_unclipped_no_utm(self) -> None:
        ad21 = solve_threattemp(self.db, "BTG_21_MECH_APC", "BTG_AREA_DEFENSE")
        payload_json = json.dumps(ad21.to_dict())
        self.assertIsNone(re.search(r"\b3[89]\d{5}\b|\b5[345]\d{4}\b", payload_json))

        dtg = next(e for e in ad21.elements if e.doctrinal_slot == "DTG_RECON")
        btg = next(e for e in ad21.elements if e.doctrinal_slot == "BTG_RECON")
        obs = next(e for e in ad21.elements if e.doctrinal_slot == "ENGR_OBSTACLE")
        lead = next(e for e in ad21.elements if e.doctrinal_slot == "MDF_1ST_ECH")

        self.assertAlmostEqual(dtg.x_km_from_feba, -17.0, places=2)
        self.assertAlmostEqual(btg.x_km_from_feba, -7.0, places=2)
        self.assertAlmostEqual(abs(btg.x_km_from_feba - dtg.x_km_from_feba), 10.0, places=2)
        self.assertTrue(-2.0 <= obs.x_km_from_feba <= -1.5)
        self.assertAlmostEqual(lead.x_km_from_feba, 0.0, places=2)

        for key in ("ACTION", "ENABLING", "RESERVE", "C2"):
            self.assertGreaterEqual(len(ad21.functional_breakout[key]), 1)
        self.assertEqual(len(ad21.wff_matrix), 6)
        self.assertGreaterEqual(len(ad21.hvt_list), 5)
        scores = [h.hvt_score for h in ad21.hvt_list]
        self.assertEqual(scores, sorted(scores, reverse=True))

        # Security Zone: ATR must stay strictly behind PL Handover
        sz21 = solve_threattemp(self.db, "BTG_21_MECH_APC", "SEC_ZONE_COUNTER_RECON")
        atr = next(e for e in sz21.elements if e.doctrinal_slot == "MBZ_ATR")
        self.assertIsNotNone(sz21.pl_handover_km)
        self.assertGreaterEqual(atr.x_km_from_feba, float(sz21.pl_handover_km))

        # Render all 4 ThreatTemp SVGs & verify valid XML + zero UTM
        for uid, dtid in [
            ("BTG_21_MECH_APC", "BTG_AREA_DEFENSE"),
            ("BTG_21_MECH_APC", "SEC_ZONE_COUNTER_RECON"),
            ("BTG_111_MECH_IFV", "BTG_AREA_DEFENSE"),
            ("BTG_24_TANK", "BTG_INTEGRATED_ATTACK"),
        ]:
            tt = solve_threattemp(self.db, uid, dtid)
            svg = render_threattemp_svg(tt)
            root = ET.fromstring(svg)
            self.assertTrue(root.tag.endswith("svg"))
            self.assertIsNone(re.search(r"\b3[89]\d{5}\b|\b5[345]\d{4}\b", svg))


if __name__ == "__main__":
    unittest.main()
