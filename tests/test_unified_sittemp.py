"""Unit & Integration Qualification Tests for Phase 1 Unified Step-3 -> Step-4 SITTEMP Solver."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.render_sittemp_plate import export_unified_geojson, render_unified_sittemp_plate
from ipb_compiler.layer4_solver.unified_sittemp_solver import solve_unified_sittemp


class TestUnifiedSittempPhase1(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = IPBFoundationDB()
        cls.terr = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.db.close()

    def test_masked_range_polygons_closed_and_ridge_clipped(self) -> None:
        poly = self.terr.compute_masked_range_polygon(547139.0, 3898792.0, 5000.0, n_rays=60)
        self.assertGreaterEqual(len(poly), 60)
        self.assertEqual(poly[0], poly[-1])
        # Verify Whale terrain peaks clip several rays well short of open-sky 5000m
        import math
        dists = [math.hypot(px - 547139.0, py - 3898792.0) for px, py in poly[:-1]]
        self.assertLess(min(dists), 3500.0)

    def test_defense_day1_vs_adapted_and_all_hard_gates(self) -> None:
        day1 = solve_unified_sittemp(
            self.db,
            self.terr,
            root_unit_id="BTG_21_MECH_APC",
            doctemp_id="BTG_AREA_DEFENSE",
            blue_aa_ids=["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"],
            main_effort_aa_id="AA_BLUE_OPT1_CENTRAL",
            ecoa_id="TEST_CENTRAL_DAY1",
            anchor_kt_id="K1",
            adaptation_phase="UNADAPTED_DAY1",
        )
        adapted = solve_unified_sittemp(
            self.db,
            self.terr,
            root_unit_id="BTG_21_MECH_APC",
            doctemp_id="BTG_AREA_DEFENSE",
            blue_aa_ids=["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"],
            main_effort_aa_id="AA_BLUE_OPT1_CENTRAL",
            ecoa_id="TEST_CENTRAL_ADAPTED",
            anchor_kt_id="K1",
            adaptation_phase="ADAPTED_MBCT",
        )
        self.assertTrue(day1.all_hard_gates_passed, msg=f"Day1 failed: {[g for g in day1.qa_gates if not g.passed]}")
        self.assertTrue(adapted.all_hard_gates_passed, msg=f"Adapted failed: {[g for g in adapted.qa_gates if not g.passed]}")

        # Measurable spatial shift from Day 1 unadapted to Adapted MBCT
        d1_map = {u.unit_id: (u.x, u.y) for u in day1.units}
        ad_map = {u.unit_id: (u.x, u.y) for u in adapted.units}
        max_shift = max(abs(d1_map[k][0] - ad_map[k][0]) + abs(d1_map[k][1] - ad_map[k][1]) for k in d1_map)
        self.assertGreater(max_shift, 400.0)

    def test_security_zone_handover_lock_and_confirmed_pin(self) -> None:
        sol = solve_unified_sittemp(
            self.db,
            self.terr,
            root_unit_id="BTG_21_MECH_APC",
            doctemp_id="SEC_ZONE_COUNTER_RECON",
            blue_aa_ids=["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"],
            main_effort_aa_id="AA_BLUE_OPT2_WHALE_HOOK",
            ecoa_id="TEST_SZ_PIN",
            anchor_kt_id="K4",
            adaptation_phase="ADAPTED_MBCT",
            pinned_anchors={"BN_211_APC": (543800.0, 3895600.0)},
        )
        self.assertTrue(sol.all_hard_gates_passed, msg=f"SZ failed: {[g for g in sol.qa_gates if not g.passed]}")
        u211 = next(u for u in sol.units if u.unit_id == "BN_211_APC")
        self.assertEqual(u211.status, "confirmed")
        self.assertEqual((u211.x, u211.y), (543800.0, 3895600.0))

    def test_ifv_mtzd_and_tank_spoiling_attack_all_pass_and_export(self) -> None:
        cases = [
            ("BTG_111_MECH_IFV", "BTG_AREA_DEFENSE", ["AA_BLUE_OPT1_CENTRAL"], "AA_BLUE_OPT1_CENTRAL", "K1", None),
            ("BTG_12_MTZD", "BTG_AREA_DEFENSE", ["AA_BLUE_OPT1_NORTH_GRANITE"], "AA_BLUE_OPT1_NORTH_GRANITE", "K6", None),
            ("BTG_24_TANK", "BTG_INTEGRATED_ATTACK", ["AA_BLUE_OPT1_CENTRAL"], "AA_BLUE_OPT1_CENTRAL", "K1", "AA_RED_CENTRAL_SPOILING"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for uid, dtid, aas, me, kt, atk_aa in cases:
                sol = solve_unified_sittemp(
                    self.db,
                    self.terr,
                    root_unit_id=uid,
                    doctemp_id=dtid,
                    blue_aa_ids=aas,
                    main_effort_aa_id=me,
                    ecoa_id=f"T_{uid}",
                    anchor_kt_id=kt,
                    opfor_attack_aa_id=atk_aa,
                )
                self.assertTrue(sol.all_hard_gates_passed, msg=f"{uid} failed: {[g for g in sol.qa_gates if not g.passed]}")
                gj = export_unified_geojson(sol, Path(tmp) / f"{uid}.geojson")
                png = render_unified_sittemp_plate(sol, self.terr, self.db, Path(tmp) / f"{uid}.png")
                self.assertGreater(gj.stat().st_size, 2000)
                self.assertGreater(png.stat().st_size, 50000)

    def test_monotonic_aa_spines_and_bn_frontage_vehicle_conservation(self) -> None:
        import math
        from ipb_compiler.layer4_solver.unified_sittemp_solver import _stitch_aa_from_db

        # Verify stitched Blue AAs are monotonic (no 83km U-turn hairpins)
        whale_aa = _stitch_aa_from_db(self.db, "AA_BLUE_OPT2_WHALE_HOOK", self.terr.bounds)
        central_aa = _stitch_aa_from_db(self.db, "AA_BLUE_OPT1_CENTRAL", self.terr.bounds)
        for aa in (whale_aa, central_aa):
            pts = aa.waypoints_xy
            tot_km = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts[:-1], pts[1:])) / 1000.0
            self.assertLess(tot_km, 68.0)
            for a, b, c in zip(pts[:-2], pts[1:-1], pts[2:]):
                v1 = (b[0] - a[0], b[1] - a[1])
                v2 = (c[0] - b[0], c[1] - b[1])
                n1, n2 = math.hypot(*v1), math.hypot(*v2)
                if n1 > 100.0 and n2 > 100.0:
                    self.assertGreaterEqual((v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2), -0.30)

        # Verify BN frontage, BZ-to-SZ depth, subunit hulls, and 100% vehicle conservation on M2 & M3
        for ecoa_id, dt, aas, me, kt in [
            ("T_M2_FRONT", "BTG_AREA_DEFENSE", ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_MBCT_VOD_NTURN"], "AA_BLUE_OPT1_CENTRAL", "K1"),
            ("T_M3_FRONT", "SEC_ZONE_COUNTER_RECON", ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"], "AA_BLUE_OPT2_WHALE_HOOK", "K4"),
        ]:
            sol = solve_unified_sittemp(
                self.db, self.terr, "BTG_21_MECH_APC", dt, aas, me, ecoa_id, anchor_kt_id=kt, adaptation_phase="ADAPTED_MBCT"
            )
            self.assertTrue(sol.all_hard_gates_passed, msg=[g for g in sol.qa_gates if not g.passed])
            g_bn = next(g for g in sol.qa_gates if g.gate_id == "BN_FRONTAGE_SEPARATION")
            g_veh = next(g for g in sol.qa_gates if g.gate_id == "VEHICLE_FOOTPRINT_CONSERVATION")
            self.assertTrue(g_bn.passed)
            self.assertTrue(g_veh.passed)
            self.assertGreater(len(sol.vehicles), 200)
            self.assertEqual(sum(s.deployed_vehicles for s in sol.footprint_summaries), sum(s.expected_vehicles for s in sol.footprint_summaries))
            for s in sol.footprint_summaries:
                if s.echelon_id in ("MIBN_AGMR", "BN") and s.doctrinal_slot in ("MDF_1ST_ECH", "MDF_DEPTH", "GUARD", "MBZ_DEF_BN") and s.deployed_vehicles >= 20:
                    self.assertGreaterEqual(s.frontage_km, 2.2)

    def test_tactical_terrain_defilade_atgm_range_and_valley_eas(self) -> None:
        import math

        cases = [
            ("BTG_21_MECH_APC", "BTG_AREA_DEFENSE", ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_MBCT_VOD_NTURN"], "AA_BLUE_OPT1_CENTRAL", "T_TERR_M2", "K1"),
            ("BTG_21_MECH_APC", "SEC_ZONE_COUNTER_RECON", ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"], "AA_BLUE_OPT2_WHALE_HOOK", "T_TERR_M3", "K4"),
            ("BTG_111_MECH_IFV", "BTG_AREA_DEFENSE", ["AA_BLUE_OPT1_CENTRAL"], "AA_BLUE_OPT1_CENTRAL", "T_TERR_L1", "K1"),
            ("BTG_12_MTZD", "BTG_AREA_DEFENSE", ["AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_OPT1_CENTRAL"], "AA_BLUE_OPT1_NORTH_GRANITE", "T_TERR_L2", "K6"),
        ]
        for uid, dt, aas, me, ecoa_id, kt in cases:
            sol = solve_unified_sittemp(
                self.db, self.terr, uid, dt, aas, me, ecoa_id, anchor_kt_id=kt, adaptation_phase="ADAPTED_MBCT"
            )
            self.assertTrue(sol.all_hard_gates_passed, msg=f"{ecoa_id} failed: {[g for g in sol.qa_gates if not g.passed]}")
            g_terr = next(g for g in sol.qa_gates if g.gate_id == "TACTICAL_TERRAIN_AND_RANGE")
            self.assertTrue(g_terr.passed, msg=g_terr.detail)

            ea_st = self.terr.sample_at(*sol.ea_center_xy)
            self.assertLessEqual(ea_st["slope_mean_deg"], 9.0)
            self.assertLessEqual(ea_st["tpi_m"], 12.0)

            for u in sol.units:
                if u.doctrinal_slot in ("MBZ_ATR", "ATR_OVERWATCH"):
                    self.assertLessEqual(math.hypot(u.x - sol.ea_center_xy[0], u.y - sol.ea_center_xy[1]), 5060.0)
            for sub in sol.subunits:
                sub_rd = self.terr.sample_at(sub.cx, sub.cy)["road_dist_m"]
                if sub.branch_type == "MORTAR":
                    self.assertLessEqual(sub.tpi_m, 5.0)
                    self.assertLessEqual(sub.slope_p90_deg, 11.5)
                    self.assertGreaterEqual(sub.road_connected_pct, 80.0)
                    if sub_rd > 220.0:
                        self.assertLessEqual(sub.valley_relief_m, 85.0)
                elif sub.branch_type in ("MECH_APC", "MOTORIZED"):
                    self.assertLessEqual(sub.slope_p90_deg, 14.0)
                    self.assertLessEqual(sub.tpi_m, 34.0)
                    self.assertGreaterEqual(sub.road_connected_pct, 80.0)
                    if sub_rd > 220.0:
                        self.assertLessEqual(sub.valley_relief_m, 90.0)
                elif sub.branch_type in ("MECH_IFV", "ARMOR"):
                    self.assertLessEqual(sub.slope_p90_deg, 16.0)
                    self.assertLessEqual(sub.tpi_m, 34.0)
                    self.assertGreaterEqual(sub.road_connected_pct, 80.0)
                    if sub_rd > 220.0:
                        self.assertLessEqual(sub.valley_relief_m, 100.0)
                if ecoa_id == "T_TERR_M3" and sub.subunit_id in ("CO_1_213_APC", "CO_2_213_APC", "CO_3_213_APC"):
                    self.assertLessEqual(sub.valley_relief_m, 90.0)
                    self.assertLessEqual(sub.slope_p90_deg, 14.0)
                    self.assertGreaterEqual(sub.road_connected_pct, 80.0)


if __name__ == "__main__":
    unittest.main()
