"""Comprehensive tests verifying all 4 stages of the Relational IPB Foundation Database."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.build_all import build_foundation_database
from ipb_compiler.foundation_db.repository import IPBFoundationDB


class TestIPBFoundationDatabase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.summary = build_foundation_database()
        cls.db = IPBFoundationDB()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.db.close()

    def test_foreign_key_integrity_and_table_counts(self) -> None:
        audit = self.db.integrity_audit()
        self.assertTrue(audit["ok"])
        self.assertEqual(audit["fk_errors"], [])
        c = audit["table_counts"]
        self.assertEqual(c["doctemp_templates"], 8)
        self.assertGreaterEqual(c["doctemp_spacing_rules"], 30)
        self.assertEqual(c["vehicles"], 40)
        self.assertEqual(c["force_profiles"], 6)
        self.assertGreaterEqual(c["mobility_corridors"], 30)
        self.assertGreaterEqual(c["mc_vehicle_trafficability"], 200)
        self.assertEqual(c["avenues_of_approach"], 8)
        self.assertGreaterEqual(c["call_lessons"], 16)
        self.assertGreaterEqual(c["mbct_isv_deltas"], 18)

    def test_db1_exact_ghost_ntc_doctemp_spacing(self) -> None:
        standoffs = {r["doctemp_id"]: r for r in self.db.get_recon_standoffs()}
        ad = self.db.get_doctemp_spacing("BTG_AREA_DEFENSE")
        self.assertEqual(ad["template"]["bn_to_obstacle_min_km"], 1.5)
        self.assertEqual(ad["template"]["feba_to_btg_recon_min_km"], 5.0)
        self.assertEqual(ad["template"]["btg_recon_to_dtg_recon_min_km"], 10.0)
        self.assertGreaterEqual(ad["template"]["total_depth_min_km"], 25.0)

        # Verify internal recon formations match Ghost p177 & p178
        self.assertEqual(standoffs["BTG_RECON_COMPANY"]["total_depth_km"], "6.0-6.5")
        self.assertEqual(standoffs["DTG_RECON_DETACHMENT"]["total_depth_km"], "4.0-4.5")

    def test_db2_odin_weg_real_parsing_and_mbct_isv(self) -> None:
        bmp = self.db.get_vehicle("BMP_3M")
        self.assertEqual(bmp["data_provenance"], "ODIN_WEG+NTC_CURATED")
        self.assertGreater(bmp["combat_weight_t"], 15.0)
        self.assertGreater(bmp["max_road_speed_kmh"], 60.0)
        self.assertIsNone(bmp["road_tether_m"])

        apc = self.db.get_vehicle("BTR_80A")
        self.assertEqual(apc["road_tether_m"], 1200.0)

        isv = self.db.get_vehicle("M1301_ISV")
        self.assertEqual(isv["mobility_class"], "WHEELED_UNARMORED_ISV")
        self.assertEqual(isv["armor_class"], "NONE_OPEN_ROLLCAGE")
        self.assertGreater(isv["max_offroad_speed_kmh"], 50.0)

    def test_db3_theater_corridors_and_isv_asymmetry(self) -> None:
        mcs = self.db.get_mobility_corridors()
        self.assertGreaterEqual(len(mcs), 30)
        asym = self.db.get_isv_asymmetric_corridors()
        # Mathematically discovered corridors where ISV/dismount succeeds while BTR-80A/T-90M is NO_GO or 1.6x slower
        self.assertGreaterEqual(len(asym), 4)
        nturn = next(m for m in mcs if m["mc_id"] == "MC_BASIN_EAST_TIEFORT_NTURN")
        self.assertLess(nturn["slope_p90_deg"], 8.0)

    def test_db4_avenues_call_and_enemy_vote_deltas(self) -> None:
        prof = self.db.get_avenue_full_profile("AA_BLUE_MBCT_VOD_NTURN")
        aa = prof["avenue"]
        self.assertGreater(aa["total_length_km"], 20.0)
        self.assertLess(aa["isv_transit_min"], 120.0)
        self.assertGreaterEqual(aa["apc_transit_min"], 999.0)
        self.assertGreaterEqual(len(prof["corridor_sequence"]), 5)
        self.assertGreaterEqual(len(prof["mbct_deltas"]), 3)

        # Verify repaired armor/mechanized pass corridors have realistic lengths & <240m APC transit times
        for aa_id in (
            "AA_BLUE_OPT1_CENTRAL",
            "AA_BLUE_OPT1_NORTH_GRANITE",
            "AA_BLUE_OPT2_WHALE_HOOK",
            "AA_RED_CENTRAL_SPOILING",
            "AA_RED_NORTH_GRANITE_REINF",
            "AA_RED_SOUTH_WHALE_CATK",
        ):
            row = self.db.get_avenue_full_profile(aa_id)["avenue"]
            self.assertLess(row["total_length_km"], 80.0, msg=f"{aa_id} length inflated")
            self.assertLess(row["apc_transit_min"], 240.0, msg=f"{aa_id} false NO_GO transit")

        # Verify Day 1 Unadapted vs Adapted ("Enemy Gets a Vote") weight diverges cleanly
        matrix = self.db.get_call_vs_mbct_matrix()
        divergent = [r for r in matrix if r["weight_day1"] is not None and abs(r["weight_day1"] - r["weight_adapted"]) >= 0.3]
        self.assertGreaterEqual(len(divergent), 10)


if __name__ == "__main__":
    unittest.main()
