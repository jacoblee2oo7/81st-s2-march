"""Unit & Integration Qualification Tests for AB2 Tactics Engine Port (Step 4)."""

from __future__ import annotations

import hashlib
import math
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.render_sittemp_plate import export_unified_geojson
from ipb_compiler.layer4_solver.unified_sittemp_solver import solve_unified_sittemp
from ipb_compiler.layer4b_eventtemp import solve_eventtemp
from ipb_compiler.layer8_catalog.vector_overlay_bridge import (
    _compact_sub_label,
    _smart_short_name,
    compile_sittemp_overlay_svg,
)
from ipb_compiler.tactics_engine import (
    AB2_BINARY_CONSTANTS,
    AB2_DOCTRINE_NORMS,
    BPSelectionConfig,
    BresenhamLOSEngine,
    DegradationState,
    DualModePathfinder,
    LOSBand,
    LexicographicBPSolver,
    MobilityClass,
    PathMode,
    ReactiveSOPEngine,
    TileOccupancyGrid,
    classify_los,
    effective_mobility,
    in_fire_arc,
    mobility_class_for_branch,
    subdivide_route,
)

DB_PATH = ROOT / "db" / "ntc_ipb_foundation.sqlite"


class TestAB2TacticsEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = IPBFoundationDB()
        cls.db_sha_init = hashlib.sha256(DB_PATH.read_bytes()).hexdigest()
        cls.terr_wg = FortIrwinTerrainAdapter("S2_whale_gap", cell_size_m=50.0)
        cls.terr_core = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)
        cls.tgrid_wg = cls.terr_wg.tactical_grid()
        cls.los_wg = cls.terr_wg.los_engine()
        cls.bp_wg = LexicographicBPSolver(cls.terr_wg, cls.tgrid_wg, cls.los_wg)
        cls.pf_wg = DualModePathfinder(cls.terr_wg, cls.tgrid_wg, cls.los_wg)
        cls.sop_wg = ReactiveSOPEngine(cls.terr_wg, cls.tgrid_wg, cls.los_wg, cls.pf_wg)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.db.close()

    def test_mobility_grid_4_classes_degradation_cover_and_tile_cap(self) -> None:
        self.assertEqual(mobility_class_for_branch("ARMOR", "TANK"), MobilityClass.TRACKED)
        self.assertEqual(mobility_class_for_branch("MECH_APC", "APC_IFV"), MobilityClass.WHEELED)
        self.assertEqual(mobility_class_for_branch("INFANTRY"), MobilityClass.DISMOUNTED_INF)
        self.assertEqual(mobility_class_for_branch("RECON", "AMPHIB"), MobilityClass.AMPHIBIOUS)

        self.assertAlmostEqual(effective_mobility(80.0, DegradationState.NOMINAL), 80.0)
        self.assertAlmostEqual(effective_mobility(80.0, DegradationState.DEGRADED_1), 60.0)
        self.assertAlmostEqual(effective_mobility(80.0, DegradationState.DEGRADED_2), 40.0)

        slp = self.terr_wg.slope_grid("p90")
        steep_cells = slp > 15.0
        self.assertTrue(np.any(steep_cells))
        self.assertTrue(np.all(self.tgrid_wg.impassable_slope_mask[MobilityClass.WHEELED][steep_cells]))
        self.assertTrue(np.any(~self.tgrid_wg.impassable_slope_mask[MobilityClass.DISMOUNTED_INF][steep_cells]))

        # Degradation tightens feasible ground corridor footprint
        m_nom = self.tgrid_wg.passable_mask(MobilityClass.WHEELED, DegradationState.NOMINAL, require_road_connected=False)
        m_deg2 = self.tgrid_wg.passable_mask(MobilityClass.WHEELED, DegradationState.DEGRADED_2, require_road_connected=False)
        self.assertLessEqual(int(m_deg2.sum()), int(m_nom.sum()))

        # Cover and concealment grids are bounded [0, 1] and 0 on playas
        playa = self.terr_wg.playa_mask()
        if np.any(playa):
            self.assertTrue(np.all(self.tgrid_wg.cover_grid[playa] == 0.0))
            self.assertTrue(np.all(self.tgrid_wg.concealment_grid[playa] == 0.0))
        self.assertGreater(float(self.tgrid_wg.cover_grid.max()), 0.3)

        # Defilade gradient responds relative to threat direction
        def_g = self.tgrid_wg.defilade_bonus_grid((540000.0, 3897000.0))
        self.assertEqual(def_g.shape, self.terr_wg.elev_grid().shape)
        self.assertGreater(float(def_g.max()), 0.0)

        # TileOccupancyGrid strictly enforces max 1 combat / < 3 total per 30m cell
        occ = TileOccupancyGrid(self.terr_wg.bounds, tile_size_m=30.0, max_combat_per_tile=1, max_total_per_tile=2)
        self.assertTrue(occ.can_place(540005.0, 3897005.0, is_combat=True))
        occ.reserve(540005.0, 3897005.0, is_combat=True)
        self.assertFalse(occ.can_place(540015.0, 3897015.0, is_combat=True))
        self.assertTrue(occ.can_place(540015.0, 3897015.0, is_combat=False))
        occ.reserve(540015.0, 3897015.0, is_combat=False)
        self.assertFalse(occ.can_place(540010.0, 3897010.0, is_combat=False))
        self.assertEqual(occ.max_stacking(), (1, 2))

    def test_bresenham_los_symmetry_ceilings_altitude_sweep_and_arc(self) -> None:
        a = (543800.0, 3895600.0)
        b = (545600.0, 3897200.0)
        los_ab = self.terr_wg.symmetric_los_pct(a, b, obs_h=2.5, tgt_h=2.0, max_range_m=4000.0)
        los_ba = self.terr_wg.symmetric_los_pct(b, a, obs_h=2.0, tgt_h=2.5, max_range_m=4000.0)
        self.assertAlmostEqual(los_ab, los_ba, delta=1e-4)

        # Beyond 4000 m ceiling returns 0.0
        far = (543800.0 + 4600.0, 3895600.0)
        self.assertEqual(self.terr_wg.symmetric_los_pct(a, far, max_range_m=4000.0), 0.0)

        # Altitude sweep clears terrain up to 8000 m while returning None beyond 8000 m
        self.assertIsNone(self.terr_wg.min_clearing_altitude_m((537000.0, 3896000.0), (546500.0, 3899000.0), max_range_m=8000.0))
        self.assertEqual(self.terr_wg.symmetric_los_pct((543500.0, 3896000.0), (546000.0, 3897500.0), obs_h=2.0, tgt_h=2.0, max_range_m=8000.0), 0.0)
        alt_berm = self.terr_wg.min_clearing_altitude_m((543500.0, 3896000.0), (546000.0, 3897500.0), max_range_m=8000.0)
        self.assertIsNotNone(alt_berm)
        self.assertGreater(alt_berm, 8.0)
        self.assertLessEqual(alt_berm, 50.0)

        # Fire arc normalized wraparound check
        self.assertTrue(in_fire_arc((0.0, 0.0), 355.0, (10.0, 100.0), primary_half_arc_deg=15.0))
        self.assertFalse(in_fire_arc((0.0, 0.0), 355.0, (100.0, 0.0), primary_half_arc_deg=30.0))
        self.assertTrue(in_fire_arc((0.0, 0.0), 355.0, (100.0, 0.0), primary_half_arc_deg=30.0, secondary_half_arc_deg=100.0))

        # 4 UI bands
        self.assertEqual(classify_los(0.0), LOSBand.NO_LOS)
        self.assertEqual(classify_los(0.5), LOSBand.LT_1PCT)
        self.assertEqual(classify_los(25.0), LOSBand.PARTIAL)
        self.assertEqual(classify_los(75.0), LOSBand.CLEAR)

    def test_lexicographic_bp_overwatch_and_indirect_masking(self) -> None:
        ea_targets = np.array([[543200.0, 3895600.0], [543600.0, 3895900.0], [544000.0, 3895600.0]], dtype=np.float64)
        df_cfg = BPSelectionConfig(search_radius_m=900.0, overwatch_double_radius=True, is_indirect=False, max_range_m=5200.0)
        res_df = self.bp_wg.select_best_bp((545200.0, 3896800.0), ea_targets, MobilityClass.WHEELED, config=df_cfg)
        self.assertIsNotNone(res_df)
        self.assertGreater(res_df.ea_los_pct, 0.0)

        if_cfg = BPSelectionConfig(search_radius_m=1500.0, overwatch_double_radius=False, is_indirect=True, max_indirect_los_pct=15.0, max_range_m=5200.0)
        res_if = self.bp_wg.select_best_bp((548800.0, 3898200.0), ea_targets, MobilityClass.WHEELED, config=if_cfg)
        self.assertIsNotNone(res_if)
        self.assertLessEqual(res_if.ea_los_pct, 15.0)

    def test_dual_mode_pathfinder_and_reactive_sops(self) -> None:
        start = (547500.0, 3901500.0)
        goal = (544000.0, 3896000.0)
        threat = (543500.0, 3895600.0)

        r_fast = self.pf_wg.find_route(start, goal, MobilityClass.TRACKED, mode=PathMode.FAST, threat_xy=threat)
        r_cov = self.pf_wg.find_route(start, goal, MobilityClass.TRACKED, mode=PathMode.COVERED, threat_xy=threat)
        self.assertGreater(len(r_cov.waypoints_xy), 2)
        self.assertLessEqual(r_cov.exposed_fraction, r_fast.exposed_fraction + 0.02)

        # Verify every leg <= 2000 m (subdivide_route)
        sub_pts = subdivide_route([(0.0, 0.0), (5000.0, 0.0)], max_leg_m=2000.0)
        for p0, p1 in zip(sub_pts[:-1], sub_pts[1:]):
            self.assertLessEqual(math.hypot(p1[0] - p0[0], p1[1] - p0[1]), 2000.1)

        # Seek cover shift increases cover or retains current peak with smoke prob
        sc = self.sop_wg.seek_cover_shift((543800.0, 3895800.0), MobilityClass.WHEELED, has_smoke=True)
        self.assertGreaterEqual(sc["to_cover"], sc["from_cover"])
        if sc["shifted"]:
            self.assertEqual(sc["smoke_pop_prob"], 0.50)

        # 180 deg evasion opposite threat
        fb = self.sop_wg.fallback_evasion_plan((545000.0, 3896500.0), threat, MobilityClass.WHEELED, rear_bp_xy=start)
        ang_diff = abs(fb["evade_az_deg"] - ((fb["threat_az_deg"] + 180.0) % 360.0))
        self.assertLessEqual(min(ang_diff, 360.0 - ang_diff), 1.0)
        self.assertIsNotNone(fb["covered_route"])

        # Recon infiltration 10-trial probe
        inf = self.sop_wg.plan_recon_infiltration((543000.0, 3897000.0, 549000.0, 3902000.0), [threat], MobilityClass.WHEELED, n_trials=10)
        self.assertIn("infiltrated", inf)
        self.assertIsNotNone(inf["x"])

    def test_end_to_end_sittemp_stacking_slopes_and_db_immutability(self) -> None:
        sol = solve_unified_sittemp(
            self.db,
            self.terr_core,
            root_unit_id="BTG_21_MECH_APC",
            doctemp_id="SEC_ZONE_COUNTER_RECON",
            blue_aa_ids=["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"],
            main_effort_aa_id="AA_BLUE_OPT2_WHALE_HOOK",
            ecoa_id="TEST_AB2_E2E",
            anchor_kt_id="K4",
            adaptation_phase="ADAPTED_MBCT",
        )
        self.assertTrue(sol.all_hard_gates_passed)
        fp_gate = next(g for g in sol.qa_gates if g.gate_id == "VEHICLE_FOOTPRINT_CONSERVATION")
        self.assertTrue(fp_gate.passed)

        # Verify every 30 m tile holds <= 1 combat vehicle and <= 2 total vehicles
        xmin, ymin, _, _ = self.terr_core.bounds
        counts: dict[tuple[int, int], int] = {}
        for v in sol.vehicles:
            self.assertLessEqual(v.slope_deg, v.max_slope_deg + 3.0)
            k = (int(math.floor((v.x - xmin) / 30.0)), int(math.floor((v.y - ymin) / 30.0)))
            counts[k] = counts.get(k, 0) + 1
        self.assertLessEqual(max(counts.values()), 1)

        # Verify CATK axis carries DualModePathfinder covered route metadata
        catk = next(g for g in sol.graphics if g.kind == "COUNTERATTACK_AXIS")
        self.assertIn("ab2_covered_waypoints_xy", catk.meta)
        self.assertGreater(len(catk.meta["ab2_covered_waypoints_xy"]), 2)

        # Verify SQLite foundation DB untouched
        sha_after = hashlib.sha256(DB_PATH.read_bytes()).hexdigest()
        self.assertEqual(sha_after, self.db_sha_init)

    def test_batch_a_and_b_polish_and_e1_nai_discrimination(self) -> None:
        # 1. Phase 2 E1 NAI discrimination coverage passes cleanly without stealing opposite ECOA hits
        sol_day1 = solve_unified_sittemp(
            self.db, self.terr_core, "BTG_21_MECH_APC", "BTG_AREA_DEFENSE",
            ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"],
            "AA_BLUE_OPT1_CENTRAL", "ECOA1_CENTRAL_DAY1", anchor_kt_id="K1", adaptation_phase="UNADAPTED_DAY1",
        )
        sol_adap = solve_unified_sittemp(
            self.db, self.terr_core, "BTG_21_MECH_APC", "BTG_AREA_DEFENSE",
            ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"],
            "AA_BLUE_OPT1_CENTRAL", "ECOA1_CENTRAL_ADAPTED", anchor_kt_id="K1", adaptation_phase="ADAPTED_MBCT",
        )
        ev = solve_eventtemp(
            self.db, sol_day1, sol_adap, "E1_DAY1_VS_ADAPTED_CENTRAL",
            extra_tpl_axes=[("AA_BLUE_MBCT_VOD_NTURN", "M1301_ISV"), ("AA_BLUE_MBCT_VOD_NTURN", "BTR_80A")],
        )
        self.assertTrue(ev.all_hard_gates_passed, f"Failed E1 gates: {[g.gate_id for g in ev.qa_gates if not g.passed]}")
        e1_cnt = sum(1 for n in ev.active_nais if n.discrimination_type == "CONFIRM_ECOA1")
        e2_cnt = sum(1 for n in ev.active_nais if n.discrimination_type == "CONFIRM_ECOA2")
        self.assertGreaterEqual(e1_cnt, 2)
        self.assertGreaterEqual(e2_cnt, 2)

        # 2. Granite Pass 50m has 0 vehicles > 12 deg mean slope
        terr_g = FortIrwinTerrainAdapter("S3_granite_pass", cell_size_m=50.0)
        sol_g = solve_unified_sittemp(
            self.db, terr_g, "BTG_12_MTZD", "BTG_AREA_DEFENSE",
            ["AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_OPT1_CENTRAL"],
            "AA_BLUE_OPT1_NORTH_GRANITE", "L2_12_MTZD_GRANITE_TEST", anchor_kt_id="K6", adaptation_phase="ADAPTED_MBCT",
        )
        gt12 = [v for v in sol_g.vehicles if v.slope_deg > 12.0]
        self.assertEqual(len(gt12), 0, f"Unexpected >12 deg vehicles on Granite: {gt12}")

        # 3. Label normalization & word-safe NAI truncation
        self.assertEqual(_compact_sub_label("1/124th TK Cos"), "1/124 Tk")
        self.assertFalse(_compact_sub_label("2/124th TK Cos").endswith("ths"))
        self.assertEqual(_smart_short_name("Hill 780 & Bushar Pass"), "Hill 780 & Bushar Pass")
        self.assertFalse(_smart_short_name("Valley of Death & No-Go Gulch", max_len=24).endswith("No"))

        # 4. Whale Gap CO_1_213_APC azimuth opens toward visible terrain (not 0%-LOS cliff face)
        sol_m3 = solve_unified_sittemp(
            self.db, self.terr_wg, "BTG_21_MECH_APC", "SEC_ZONE_COUNTER_RECON",
            ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"],
            "AA_BLUE_OPT2_WHALE_HOOK", "M3_AZ_TEST", anchor_kt_id="K4", adaptation_phase="ADAPTED_MBCT",
        )
        sub_1_213 = next(s for s in sol_m3.subunits if s.subunit_id == "CO_1_213_APC")
        v_1_213 = next(v for v in sol_m3.vehicles if v.subunit_id == "CO_1_213_APC")
        rad_az = math.radians(90.0 - float(v_1_213.az_deg))
        probes = [
            (sub_1_213.cx + math.cos(rad_az) * d, sub_1_213.cy + math.sin(rad_az) * d)
            for d in (700.0, 1400.0, 2200.0)
        ]
        los_along = self.los_wg.symmetric_los_batch(
            [[sub_1_213.cx, sub_1_213.cy]], np.asarray(probes, dtype=np.float64),
            obs_h=2.5, tgt_h=2.0, max_range_m=2600.0,
        )[0]
        self.assertGreater(float(np.max(los_along)), 0.0)

    def test_ab2_v2_recon_ops_shaped_ea_and_focused_sectors(self) -> None:
        import json
        import tempfile
        from shapely.geometry import Polygon as ShpPoly

        self.assertEqual(AB2_BINARY_CONSTANTS["tile_size_m"], 30.0)
        self.assertFalse(AB2_DOCTRINE_NORMS["USSR"]["arty_ai_fire_outside_trp"])

        sol_m3 = solve_unified_sittemp(
            self.db, self.terr_core, "BTG_21_MECH_APC", "SEC_ZONE_COUNTER_RECON",
            ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"],
            "AA_BLUE_OPT2_WHALE_HOOK", "M3_V2_OPT_TEST", anchor_kt_id="K4", adaptation_phase="ADAPTED_MBCT",
        )
        self.assertTrue(sol_m3.all_hard_gates_passed, f"M3 hard gates failed: {[g for g in sol_m3.qa_gates if not g.passed]}")

        kinds = [g.kind for g in sol_m3.graphics]
        self.assertGreaterEqual(kinds.count("OP_MARKER"), 2)
        self.assertIn("SCREEN_LINE", kinds)
        self.assertEqual(kinds.count("TRP"), 3)
        self.assertGreaterEqual(kinds.count("SUBSEQUENT_BP"), 1)
        self.assertGreaterEqual(kinds.count("RETROGRADE_BOUND"), 1)

        ea_g = next(g for g in sol_m3.graphics if g.kind == "EA")
        self.assertTrue(ea_g.meta.get("terrain_shaped"))
        ea_poly = ShpPoly(ea_g.pts_xy).buffer(0)
        self.assertFalse(ea_poly.is_empty)

        # Shaped EA clears forward defending subunit BP hulls by >= 350m
        u_slot = {u.unit_id: u.doctrinal_slot for u in sol_m3.units}
        for s in sol_m3.subunits:
            if u_slot.get(s.parent_unit_id, s.doctrinal_slot) in ("MDF_1ST_ECH", "GUARD", "MBZ_ATR", "ATR_OVERWATCH") and len(s.hull_xy) >= 3:
                bp_poly = ShpPoly(s.hull_xy).buffer(0)
                self.assertGreaterEqual(ea_poly.distance(bp_poly), 350.0, f"EA overlapped forward BP {s.subunit_id}")

        # OP markers sit on elevated flanks (TPI >= 2.0)
        ops = [g for g in sol_m3.graphics if g.kind == "OP_MARKER"]
        self.assertTrue(any(float(op.meta.get("tpi_m", 0.0)) >= 2.0 for op in ops))

        # Overlay compiles cleanly with focused DF sectors, FM 1-02.2 symbols & OP triangle, & concise legend <= 11
        with tempfile.TemporaryDirectory() as td:
            gj_path = Path(td) / "m3.geojson"
            meta_path = Path(td) / "m3_meta.json"
            export_unified_geojson(sol_m3, gj_path)
            from ipb_compiler.layer4_solver.unified_sittemp_solver import _stitch_aa_from_db
            aa_obj = _stitch_aa_from_db(self.db, "AA_BLUE_OPT2_WHALE_HOOK", self.terr_core.bounds)
            meta_path.write_text(json.dumps({"rendered_aa_polylines": [aa_obj.waypoints_xy]}), encoding="utf-8")
            win = {
                "xmin": 539000.0,
                "xmax": 557000.0,
                "ymin": 3892000.0,
                "ymax": 3904000.0,
                "width_m": 18000.0,
            }
            svg, leg, _, _ = compile_sittemp_overlay_svg("M3_V2_OPT_TEST", gj_path, meta_path, self.db, win)
            self.assertLessEqual(len(leg), 11, f"Legend too long: {len(leg)}")
            self.assertIn("OP 1", svg)
            self.assertIn("TRP 101", svg)
            self.assertIn("rgba(220,38,38,0.035)", svg)
            self.assertIn("EA WHALE", svg)
            self.assertIn('id="op-markers-layer"', svg)
            op_grp = svg.split('id="op-markers-layer"')[1].split("</g>")[0]
            self.assertIn("<polygon ", op_grp)
            self.assertNotIn('r="9"', op_grp)

    def test_company_task_purpose_matrix_and_low_noise_overlay(self) -> None:
        import json
        import tempfile
        from ipb_compiler.layer8_catalog.task_purpose_engine import extract_company_task_purpose_rows

        sol_m3 = solve_unified_sittemp(
            self.db, self.terr_core, "BTG_21_MECH_APC", "SEC_ZONE_COUNTER_RECON",
            ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"],
            "AA_BLUE_OPT2_WHALE_HOOK", "M3_TP_TEST", anchor_kt_id="K4", adaptation_phase="ADAPTED_MBCT",
        )
        # Verify (P) BP 1A clears every occupied subunit BP centroid by >= 500m
        sbp = next(g for g in sol_m3.graphics if g.kind == "SUBSEQUENT_BP")
        scx = sum(p[0] for p in sbp.pts_xy[:-1]) / max(1, len(sbp.pts_xy) - 1)
        scy = sum(p[1] for p in sbp.pts_xy[:-1]) / max(1, len(sbp.pts_xy) - 1)
        for sub in sol_m3.subunits:
            self.assertGreaterEqual(
                math.hypot(scx - sub.cx, scy - sub.cy), 500.0,
                f"Prepared BP overlapped occupied subunit {sub.subunit_id}",
            )

        win = {"xmin": 539000.0, "xmax": 557000.0, "ymin": 3892000.0, "ymax": 3904000.0, "width_m": 18000.0}
        with tempfile.TemporaryDirectory() as td:
            gj_p = Path(td) / "m3.geojson"
            meta_p = Path(td) / "m3_meta.json"
            export_unified_geojson(sol_m3, gj_p)
            from ipb_compiler.layer4_solver.unified_sittemp_solver import _stitch_aa_from_db
            aa_obj = _stitch_aa_from_db(self.db, "AA_BLUE_OPT2_WHALE_HOOK", self.terr_core.bounds)
            meta_p.write_text(json.dumps({"rendered_aa_polylines": [aa_obj.waypoints_xy]}), encoding="utf-8")

            tp = extract_company_task_purpose_rows(
                gj_p, self.db, win, doctemp_id="SEC_ZONE_COUNTER_RECON", adaptation_phase="ADAPTED_MBCT",
            )
            self.assertIn("EA WHALE", tp["btg_mission"])
            self.assertTrue(len(tp["btg_task"]) > 20 and len(tp["btg_purpose"]) > 20)
            self.assertGreaterEqual(len(tp["maneuver_groups"]), 4)
            self.assertGreaterEqual(len(tp["support_groups"]), 4)
            for grp in tp["maneuver_groups"] + tp["support_groups"]:
                self.assertIn("IOT", grp["mission"])
            self.assertEqual(sum(len(g["rows"]) for g in tp["maneuver_groups"]), 15)
            self.assertEqual(sum(len(g["rows"]) for g in tp["support_groups"]), 15)
            by_lbl = {r["label"]: r for r in tp["maneuver_rows"] + tp["support_rows"]}
            self.assertEqual(by_lbl["21 AT Co"]["verb"], "BLOCK")
            self.assertEqual(by_lbl["2 Div AT"]["verb"], "ISOLATE")
            self.assertEqual(by_lbl["21st EW/UAS"]["verb"], "DEGRADE")
            self.assertEqual(len(tp["maneuver_rows"]), 15)
            self.assertEqual(len(tp["support_rows"]), 15)
            for r in tp["maneuver_rows"] + tp["support_rows"]:
                self.assertIn("IOT", r["body"])
                self.assertRegex(r["mgrs6"], r"^(NU|NV) \d{3} \d{3}\*?$")
                self.assertLessEqual(len(r["verb"]) + 1 + len(r["body"]), 108)

            # Verify M2 (21st Mech APC) and L2 (12th MTZD Granite) BTG mission identity accuracy
            m2_gj = ROOT / "out" / "unified_sittemps" / "M2_ECOA1_CENTRAL_ADAPTED.geojson"
            l2_gj = ROOT / "out" / "unified_sittemps" / "L2_12_MTZD_GRANITE.geojson"
            if m2_gj.exists() and l2_gj.exists():
                tp_m2 = extract_company_task_purpose_rows(m2_gj, self.db, win, "BTG_AREA_DEFENSE", "ADAPTED_MBCT")
                self.assertIn("21st Mech (APC) BTG", tp_m2["btg_mission"])
                self.assertIn("EA RAZISH", tp_m2["btg_mission"])
                tp_l2 = extract_company_task_purpose_rows(l2_gj, self.db, win, "BTG_AREA_DEFENSE", "ADAPTED_MBCT")
                self.assertIn("12th Motorized (APC) BTG", tp_l2["btg_mission"])
                self.assertIn("EA GRANITE", tp_l2["btg_mission"])
            l1_gj = ROOT / "out" / "unified_sittemps" / "L1_111_IFV_CENTRAL.geojson"
            if l1_gj.exists():
                tp_l1 = extract_company_task_purpose_rows(l1_gj, self.db, win, "BTG_AREA_DEFENSE", "ADAPTED_MBCT")
                l1_lbls = {r["label"]: r for r in tp_l1["maneuver_rows"] + tp_l1["support_rows"]}
                self.assertIn("111th AD SAM", l1_lbls)
                self.assertIn("111th AD SA-18", l1_lbls)
                self.assertIn("111th FA CBR", l1_lbls)

            svg, leg, _, _ = compile_sittemp_overlay_svg("M3_TP_TEST", gj_p, meta_p, self.db, win)
            self.assertIn("rgba(220,38,38,0.035)", svg)
            self.assertLessEqual(len(leg), 11)
            for col in ("#dc2626", "#7c3aed", "#b45309", "#334155"):
                self.assertIn(f'fill="{col}"', svg)
            import re
            svg_fonts = [float(x) for x in re.findall(r'font-size="([0-9.]+)"', svg)]
            self.assertTrue(svg_fonts and min(svg_fonts) >= 12.8, f"Found SVG font < 12.8px: {min(svg_fonts) if svg_fonts else None}")

    def test_doctrinal_terrain_anchored_minefields_and_umz_adaptation(self) -> None:
        import json
        import tempfile

        scenarios = [
            ("BTG_21_MECH_APC", "SEC_ZONE_COUNTER_RECON", ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"], "AA_BLUE_OPT2_WHALE_HOOK", "K4", "ADAPTED_MBCT", False),
            ("BTG_21_MECH_APC", "BTG_AREA_DEFENSE", ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_MBCT_VOD_NTURN"], "AA_BLUE_OPT1_CENTRAL", "K1", "UNADAPTED_DAY1", False),
            ("BTG_21_MECH_APC", "BTG_AREA_DEFENSE", ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_MBCT_VOD_NTURN"], "AA_BLUE_OPT1_CENTRAL", "K1", "ADAPTED_MBCT", False),
            ("BTG_12_MTZD", "BTG_AREA_DEFENSE", ["AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_OPT1_CENTRAL"], "AA_BLUE_OPT1_NORTH_GRANITE", "K6", "ADAPTED_MBCT", False),
            ("BTG_24_TANK", "BTG_INTEGRATED_ATTACK", ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT2_WHALE_HOOK"], "AA_BLUE_OPT1_CENTRAL", "K1", "ADAPTED_MBCT", True),
        ]
        scat_counts: dict[str, int] = {}
        for uid, dt, aas, me, kt, ph, is_atk in scenarios:
            sol = solve_unified_sittemp(
                self.db, self.terr_core, uid, dt, aas, me, f"MINE_{dt}_{ph}",
                anchor_kt_id=kt, adaptation_phase=ph,
                opfor_attack_aa_id="AA_RED_CENTRAL_SPOILING" if is_atk else None,
            )
            self.assertTrue(sol.all_hard_gates_passed, f"Gates failed for {dt}/{ph}: {[g for g in sol.qa_gates if not g.passed]}")
            kinds = [g.kind for g in sol.graphics]
            self.assertNotIn("OBSTACLE_BELT", kinds)

            if is_atk:
                self.assertEqual(kinds.count("MINEFIELD_FIX"), 0)
                self.assertEqual(kinds.count("AT_DITCH"), 0)
                self.assertGreaterEqual(kinds.count("MINEFIELD_SCAT"), 1)
            else:
                self.assertGreaterEqual(kinds.count("MINEFIELD_FIX"), 2)
                self.assertGreaterEqual(kinds.count("MINEFIELD_TURN"), 1)
                self.assertGreaterEqual(kinds.count("AT_DITCH"), 1)
                self.assertGreaterEqual(kinds.count("MINEFIELD_SCAT"), 1)
                self.assertTrue(any(g.kind == "OBSTACLE_LANE" and g.label == "50m GAP" for g in sol.graphics))
                scat_counts[f"{dt}_{ph}"] = kinds.count("MINEFIELD_SCAT")

            # Every minefield stays on GO terrain (slope_p90 <= 13.5d) & realistic frontage <= 750m & clear of subunits
            for g in sol.graphics:
                if g.kind in ("MINEFIELD_FIX", "MINEFIELD_TURN", "MINEFIELD_SCAT"):
                    slps = [self.terr_core.sample_at(float(p[0]), float(p[1]))["slope_p90_deg"] for p in g.pts_xy[:-1]]
                    self.assertLessEqual(float(np.mean(slps)), 13.5, f"Steep minefield {g.kind} {g.label}")
                    self.assertLessEqual(float(g.meta.get("length_m", 0.0)), 750.0)
                    mx = sum(float(p[0]) for p in g.pts_xy[:-1]) / max(1, len(g.pts_xy) - 1)
                    my = sum(float(p[1]) for p in g.pts_xy[:-1]) / max(1, len(g.pts_xy) - 1)
                    for sub in sol.subunits:
                        if sub.doctrinal_slot not in ("BTG_RECON", "DTG_RECON"):
                            self.assertGreaterEqual(math.hypot(mx - sub.cx, my - sub.cy), 180.0)

        self.assertGreaterEqual(scat_counts["BTG_AREA_DEFENSE_ADAPTED_MBCT"], scat_counts["BTG_AREA_DEFENSE_UNADAPTED_DAY1"])

        # Verify SVG rendering emits minefields-layer with AT circles & sawtooth polygons
        sol_m3 = solve_unified_sittemp(
            self.db, self.terr_core, "BTG_21_MECH_APC", "SEC_ZONE_COUNTER_RECON",
            ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"],
            "AA_BLUE_OPT2_WHALE_HOOK", "M3_MINE_SVG", anchor_kt_id="K4", adaptation_phase="ADAPTED_MBCT",
        )
        win = {"xmin": 539000.0, "xmax": 557000.0, "ymin": 3892000.0, "ymax": 3904000.0, "width_m": 18000.0}
        with tempfile.TemporaryDirectory() as td:
            gj_p = Path(td) / "m3.geojson"
            meta_p = Path(td) / "m3_meta.json"
            export_unified_geojson(sol_m3, gj_p)
            from ipb_compiler.layer4_solver.unified_sittemp_solver import _stitch_aa_from_db
            aa_obj = _stitch_aa_from_db(self.db, "AA_BLUE_OPT2_WHALE_HOOK", self.terr_core.bounds)
            meta_p.write_text(json.dumps({"rendered_aa_polylines": [aa_obj.waypoints_xy]}), encoding="utf-8")
            svg, leg, _, _ = compile_sittemp_overlay_svg("M3_MINE_SVG", gj_p, meta_p, self.db, win)
            self.assertIn('id="minefields-layer"', svg)
            mine_grp = svg.split('id="minefields-layer"')[1].split("</g>")[0]
            self.assertIn("<circle ", mine_grp)
            self.assertIn("<polygon ", mine_grp)
            self.assertIn("50m GAP", svg)
            self.assertLessEqual(len(leg), 11)


if __name__ == "__main__":
    unittest.main()
