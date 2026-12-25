"""Unit & Integration Tests for CMx2 v4.0 6-Band Micro-IV Slicer, 50m Zero-LOS TRPs & 10-Tier Optics."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import DEFAULT_DB_PATH, IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.render_sittemp_plate import export_unified_geojson
from ipb_compiler.layer4_solver.unified_sittemp_solver import solve_unified_sittemp
from ipb_compiler.layer6_campaign import CampaignEngine, CampaignStateStore, evaluate_campaign_qa_gates
from ipb_compiler.tactics_engine.bp_solver import BPSelectionConfig, LexicographicBPSolver
from ipb_compiler.tactics_engine.micro_iv import (
    CMX2_NEAR_CREST_DISTS_M,
    CMX2_VERTICAL_BANDS_M,
    HULL_DOWN_BLIND,
    HULL_DOWN_JAVELIN_CREST,
    HULL_DOWN_TRUE,
    HULL_DOWN_TURRET_HIDE_15_40M,
    HULL_DOWN_TURRET_HIDE_60_120M,
    LIDAR_GROUP_RECON_DISMOUNT,
    LIDAR_GROUP_TRACKED_COMBAT,
    LIDAR_GROUP_WHEELED_SUPPORT,
    evaluate_lidar_siting_batch,
    evaluate_micro_iv_batch,
    get_lidar_microterrain_cache,
    get_master_10m_dem,
    lidar_platform_group_for_branch,
    slice_6band_los_10m,
)
from ipb_compiler.tactics_engine.mobility_grid import MobilityClass
from ipb_compiler.tactics_engine.spotting_and_setup import (
    CMX2_OPTICS_TIER_RANGES_M,
    CMX2_TRP_RADIUS_M,
    cmx2_spotting_range_m,
    recon_exposure_score,
)


def _make_synthetic_dem_cache(
    dem_arr: np.ndarray,
    *,
    x0: float = 500000.0,
    y0: float = 3902000.0,
    dx: float = 10.0,
    dy: float = -10.0,
) -> dict[str, object]:
    """Build an in-memory 10m DEM cache dict with the exact schema used by micro_iv.py."""
    h, w = dem_arr.shape
    return {
        "dem": dem_arr.astype(np.float32),
        "x0": float(x0),
        "dx": float(dx),
        "y0": float(y0),
        "dy": float(dy),
        "h": int(h),
        "w": int(w),
    }


class TestCMBSMicroIV(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = IPBFoundationDB()
        cls.db_sha_init = hashlib.sha256(DEFAULT_DB_PATH.read_bytes()).hexdigest()
        cls.terr_core = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)
        cls.terr_wg = FortIrwinTerrainAdapter("S2_whale_gap", cell_size_m=50.0)
        get_master_10m_dem()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.db.close()

    def test_6band_constants_and_fine_near_crest_sampling(self) -> None:
        self.assertEqual(CMX2_VERTICAL_BANDS_M, (0.35, 1.25, 1.60, 2.10, 2.55, 25.0))
        self.assertGreaterEqual(len(CMX2_NEAR_CREST_DISTS_M), 12)
        self.assertLessEqual(CMX2_NEAR_CREST_DISTS_M[0], 25.0)
        self.assertGreaterEqual(CMX2_NEAR_CREST_DISTS_M[-1], 340.0)
        for a, b in zip(CMX2_NEAR_CREST_DISTS_M[:-1], CMX2_NEAR_CREST_DISTS_M[1:]):
            self.assertLessEqual(b - a, 25.0, f"Near-crest step exceeded 25m: {a} -> {b}")

        # Verify a thin 20m-wide micro-berm located 35 m ahead of the firing lip is resolved
        dem = np.full((60, 220), 500.0, dtype=np.float32)
        # Observer at col 40 (x=500400), target at col 160 (x=501600, 1200m east)
        # Place a 20m-wide, 1.90m high berm at cols 43-44 (30-40m east of observer)
        dem[:, 43:45] = 501.90
        cache = _make_synthetic_dem_cache(dem)
        obs = np.array([[500400.0, 3901700.0]])
        tgt = np.array([[501600.0, 3901700.0]])
        vis = slice_6band_los_10m(obs, tgt, tgt_h=2.0, max_range_m=5200.0, dem_cache=cache)[0, 0]
        # 0.35, 1.25, 1.60 m blocked by 1.90 m berm; 2.10, 2.55, 25.0 m clear
        self.assertEqual(vis.tolist(), [False, False, False, True, True, True])

    def test_synthetic_true_hull_down_javelin_crest_and_uas_band(self) -> None:
        # Three isolated rows (row 10, row 30, row 50) looking east from col 40 -> col 160 (1200 m)
        dem = np.full((70, 220), 500.0, dtype=np.float32)
        # Row 10 (y=3901900): TRUE_HULL_DOWN berm (+1.90 m at 35 m ahead of lip)
        dem[8:13, 43:45] = 501.90
        # Row 30 (y=3901700): DISMOUNT_JAVELIN_CREST micro-lip (+0.85 m at 35 m ahead of lip)
        dem[28:33, 43:45] = 500.85
        # Row 50 (y=3901500): Deep defilade ridge (+8.0 m at 100 m ahead) -> blind on ground, clear for 25 m sUAS
        dem[48:53, 50:52] = 508.00

        cache = _make_synthetic_dem_cache(dem)
        c_xy = np.array([
            [500400.0, 3901900.0],  # A: TRUE_HULL_DOWN
            [500400.0, 3901700.0],  # B: DISMOUNT_JAVELIN_CREST
            [500400.0, 3901500.0],  # C: BLIND_DEFILADE (UAS-only)
        ])
        tgt_xy = np.array([[501600.0, 3901700.0]])
        # Evaluate each candidate against a target along its own row so rays stay in each isolated lane
        res_a = evaluate_micro_iv_batch(c_xy[0:1], np.array([[501600.0, 3901900.0]]), dem_cache=cache)
        res_b = evaluate_micro_iv_batch(c_xy[1:2], np.array([[501600.0, 3901700.0]]), dem_cache=cache)
        res_c = evaluate_micro_iv_batch(c_xy[2:3], np.array([[501600.0, 3901500.0]]), dem_cache=cache)

        # A: TRUE_HULL_DOWN (2.10-2.55 m clears 100%, 1.25-1.60 m hull masked 0%)
        self.assertEqual(str(res_a["hull_down_class"][0]), HULL_DOWN_TRUE)
        self.assertEqual(int(res_a["iv_tier"][0]), 3)
        self.assertAlmostEqual(float(res_a["turret_los_pct"][0]), 100.0)
        self.assertAlmostEqual(float(res_a["hull_los_pct"][0]), 0.0)
        self.assertFalse(bool(res_a["javelin_crest"][0]))

        # B: DISMOUNT_JAVELIN_CREST (0.35 m prone masked 0%, 1.25 m kneeling CLU clears 100%)
        self.assertEqual(str(res_b["hull_down_class"][0]), HULL_DOWN_JAVELIN_CREST)
        self.assertTrue(bool(res_b["javelin_crest"][0]))
        self.assertAlmostEqual(float(res_b["prone_los_pct"][0]), 0.0)
        self.assertAlmostEqual(float(res_b["kneeling_los_pct"][0]), 100.0)
        self.assertGreaterEqual(int(res_b["iv_tier"][0]), 2)

        # C: BLIND_DEFILADE on ground (0.35-2.55 m = 0%) but 25.0 m sUAS hover band clears 100%
        self.assertEqual(str(res_c["hull_down_class"][0]), HULL_DOWN_BLIND)
        self.assertEqual(int(res_c["iv_tier"][0]), 0)
        self.assertAlmostEqual(float(res_c["turret_los_pct"][0]), 0.0)
        self.assertAlmostEqual(float(res_c["uas_los_pct"][0]), 100.0)

    def test_synthetic_turret_down_hide_15_40m_and_60_120m(self) -> None:
        dem = np.full((60, 220), 500.0, dtype=np.float32)

        # Lane 1 (row 15, y=3901850): Crest at col 50 (510 m), forward slope east down to 500 m,
        # sharp reverse slope dropping to 505 m by col 47-48 (20-30 m west of firing lip!)
        dem[12:19, :49] = 504.0   # 20 m behind lip drops -6.0 m below crest lip -> masks 2.55 m turret
        dem[12:19, 49:52] = 510.0 # sharp crest lip at col 50 (500500)
        # Taper forward slope east of col 51 smoothly down to 500 m
        for dc in range(1, 11):
            dem[12:19, 51 + dc] = 510.0 - float(dc)

        # Lane 2 (row 40, y=3901600): Broad flat plateau behind crest through 40 m (cols 46..51 = 510 m),
        # then drops -7.0 m at 60 m behind lip (cols <= 44 = 503 m)
        dem[37:44, :45] = 503.0
        dem[37:44, 45:52] = 510.0
        for dc in range(1, 11):
            dem[37:44, 51 + dc] = 510.0 - float(dc)

        cache = _make_synthetic_dem_cache(dem)
        res_near = evaluate_micro_iv_batch(
            np.array([[500500.0, 3901850.0]]), np.array([[501800.0, 3901850.0]]), dem_cache=cache,
        )
        res_far = evaluate_micro_iv_batch(
            np.array([[500500.0, 3901600.0]]), np.array([[501800.0, 3901600.0]]), dem_cache=cache,
        )

        # Near 15-40m turret-down hide pocket
        self.assertEqual(str(res_near["hull_down_class"][0]), HULL_DOWN_TURRET_HIDE_15_40M)
        self.assertGreaterEqual(float(res_near["hide_dist_m"][0]), 15.0)
        self.assertLessEqual(float(res_near["hide_dist_m"][0]), 40.0)
        self.assertLessEqual(float(res_near["near_hide_los_10m"][0]), 15.0)
        self.assertEqual(int(res_near["iv_tier"][0]), 3)

        # Far 60-120m turret-down hide pocket (plateau stays exposed through 40 m, masks at 60 m)
        self.assertEqual(str(res_far["hull_down_class"][0]), HULL_DOWN_TURRET_HIDE_60_120M)
        self.assertGreaterEqual(float(res_far["hide_dist_m"][0]), 60.0)
        self.assertLessEqual(float(res_far["hide_dist_m"][0]), 120.0)
        self.assertAlmostEqual(float(res_far["near_hide_los_10m"][0]), 100.0)
        self.assertLessEqual(float(res_far["far_hide_los_10m"][0]), 15.0)
        self.assertEqual(int(res_far["iv_tier"][0]), 3)

    def test_real_fort_irwin_10m_dem_6band_monotonicity_and_speed(self) -> None:
        ea = np.array([
            [543000.0, 3895200.0],
            [543600.0, 3895600.0],
            [544200.0, 3896000.0],
            [543200.0, 3896000.0],
            [544000.0, 3895200.0],
        ])
        gx = np.linspace(544000.0, 547500.0, 12)
        gy = np.linspace(3895500.0, 3899000.0, 10)
        xx, yy = np.meshgrid(gx, gy)
        pts = np.column_stack([xx.ravel(), yy.ravel()])  # 120 real Fort Irwin points

        t0 = time.perf_counter()
        res = evaluate_micro_iv_batch(pts, ea)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self.assertLess(elapsed_ms, 25.0, f"6-band 120-point Micro-IV batch too slow: {elapsed_ms:.2f} ms")
        bands = res["band_los_10m"]
        self.assertEqual(bands.shape, (120, 6))
        # Visibility must be monotonically non-decreasing across ascending vertical bands
        for bi in range(5):
            self.assertTrue(np.all(bands[:, bi] <= bands[:, bi + 1] + 1e-4))
        self.assertTrue(np.all(res["hull_los_pct"] <= res["turret_los_pct"] + 1e-4))
        self.assertTrue(np.any(res["hull_down_class"] == HULL_DOWN_TRUE))
        self.assertTrue(np.any(res["javelin_crest"]))
        self.assertTrue(np.any((res["hide_dist_m"] >= 15.0) & (res["hide_dist_m"] <= 40.0)))

    def test_bp_solver_footprint_geojson_6band_and_50m_blind_trps(self) -> None:
        # 1. Verify BPCandidateResult exposes all 5 new 6-band telemetry fields
        bp_solver = LexicographicBPSolver(self.terr_wg, self.terr_wg.tactical_grid(), self.terr_wg.los_engine())
        ea_targets = np.array([[543200.0, 3895600.0], [543600.0, 3895900.0], [544000.0, 3895600.0]], dtype=np.float64)
        res_bp = bp_solver.select_best_bp(
            (545200.0, 3896800.0), ea_targets, MobilityClass.WHEELED,
            config=BPSelectionConfig(search_radius_m=900.0, overwatch_double_radius=True, max_range_m=5200.0),
        )
        self.assertIsNotNone(res_bp)
        self.assertIsInstance(res_bp.hull_down_class, str)
        self.assertIsInstance(res_bp.javelin_crest, bool)
        self.assertGreaterEqual(res_bp.turret_los_pct, res_bp.hull_los_pct)
        self.assertGreaterEqual(res_bp.hide_dist_m, 0.0)

        # 2. Verify end-to-end M2 (Central Razish) and M3 (Whale Gap) DeployedSubunitBP & GeoJSON properties
        cases = [
            ("M2_CMBS_TEST", "BTG_21_MECH_APC", "BTG_AREA_DEFENSE", ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_MBCT_VOD_NTURN"], "AA_BLUE_OPT1_CENTRAL", "K1"),
            ("M3_CMBS_TEST", "BTG_21_MECH_APC", "SEC_ZONE_COUNTER_RECON", ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"], "AA_BLUE_OPT2_WHALE_HOOK", "K4"),
            ("L2_CMBS_TEST", "BTG_12_MTZD", "BTG_AREA_DEFENSE", ["AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_OPT1_CENTRAL"], "AA_BLUE_OPT1_NORTH_GRANITE", "K6"),
        ]
        with tempfile.TemporaryDirectory() as td:
            for name, uid, dt, aas, me, kt in cases:
                sol = solve_unified_sittemp(
                    self.db, self.terr_core, uid, dt, aas, me, name, anchor_kt_id=kt, adaptation_phase="ADAPTED_MBCT",
                )
                self.assertTrue(sol.all_hard_gates_passed, f"{name} failed: {[g for g in sol.qa_gates if not g.passed]}")
                gj_path = export_unified_geojson(sol, Path(td) / f"{name}.geojson")
                gj = json.loads(gj_path.read_text(encoding="utf-8"))

                sub_feats = [f["properties"] for f in gj["features"] if f["properties"].get("feature_class") == "SUBUNIT_BP"]
                self.assertGreater(len(sub_feats), 10)
                for sp in sub_feats:
                    for key in ("hull_down_class", "javelin_crest", "hide_dist_m", "turret_los_pct", "hull_los_pct", "iv_tier"):
                        self.assertIn(key, sp, f"Missing {key} on SUBUNIT_BP {sp.get('subunit_id')}")
                    self.assertLessEqual(float(sp["hull_los_pct"]), float(sp["turret_los_pct"]) + 1e-3)
                # Confirm real Fort Irwin scenarios detect TRUE_HULL_DOWN & 15-40m hide pockets
                self.assertTrue(
                    any(sp["hull_down_class"] == HULL_DOWN_TRUE for sp in sub_feats),
                    f"{name} found no TRUE_HULL_DOWN subunit BPs",
                )
                self.assertTrue(
                    any(15.0 <= float(sp["hide_dist_m"]) <= 40.0 for sp in sub_feats),
                    f"{name} found no 15-40m turret-down hide pockets",
                )

                # Verify 3 pre-registered 50 m zero-LOS blind-pocket TRPs exported cleanly in GeoJSON
                trp_feats = [f["properties"] for f in gj["features"] if f["properties"].get("feature_class") == "TRP"]
                self.assertEqual(len(trp_feats), 3)
                for tp in trp_feats:
                    self.assertEqual(tp.get("trp_radius_m"), CMX2_TRP_RADIUS_M)
                    self.assertTrue(tp.get("zero_los_blind_pocket"), f"{name} {tp.get('label')} not blind pocket: {tp}")
                    self.assertLessEqual(float(tp.get("defender_los_pct", 100.0)), 10.0)

    def test_cmx2_10tier_optics_and_dual_band_smoke_in_spotting(self) -> None:
        self.assertEqual(len(CMX2_OPTICS_TIER_RANGES_M), 10)
        self.assertAlmostEqual(CMX2_OPTICS_TIER_RANGES_M[0], 375.0)
        self.assertAlmostEqual(CMX2_OPTICS_TIER_RANGES_M[-1], 8000.0)

        r_inf = cmx2_spotting_range_m("MBCT_DISMOUNT_INF")
        r_btr = cmx2_spotting_range_m("BTR_80A")
        r_jav = cmx2_spotting_range_m("ATGM_JAVELIN")
        r_uas = cmx2_spotting_range_m("BLUE_UAS_GHOSTX")
        self.assertLess(r_inf, r_btr)
        self.assertLess(r_btr, r_jav)
        self.assertLess(r_jav, r_uas)

        # Dual-band smoke asymmetry: standard HC optical smoke blinds non-thermal inf while thermal penetrates;
        # multispectral IR aerosol degrades thermal Javelin CLU sharply
        self.assertLess(cmx2_spotting_range_m("MBCT_DISMOUNT_INF", smoke_type="STANDARD_HC_OPTICAL"), 250.0)
        self.assertGreater(cmx2_spotting_range_m("ATGM_JAVELIN", smoke_type="STANDARD_HC_OPTICAL"), 3000.0)
        self.assertLess(cmx2_spotting_range_m("ATGM_JAVELIN", smoke_type="MULTISPECTRAL_IR_AEROSOL"), 700.0)

        # Verify recon_exposure_score responds to observer platform optics tier & dual-band smoke
        # Clear-LOS 2,417 m pair on Whale Gap: outside BTR-80A (1.5 km), inside Javelin (4 km) & Ghost-X (8 km)
        obs_xy = (543800.0, 3895600.0)
        flot_far = np.array([[541600.0, 3894600.0]], dtype=np.float64)
        t_grid = self.terr_wg.tactical_grid()
        los_eng = self.terr_wg.los_engine()
        exp_btr = recon_exposure_score(obs_xy, flot_far, self.terr_wg, t_grid, los_eng, observer_platform="BTR_80A")
        exp_jav = recon_exposure_score(obs_xy, flot_far, self.terr_wg, t_grid, los_eng, observer_platform="ATGM_JAVELIN")
        exp_jav_hc = recon_exposure_score(
            obs_xy, flot_far, self.terr_wg, t_grid, los_eng,
            observer_platform="ATGM_JAVELIN", smoke_type="STANDARD_HC_OPTICAL",
        )
        exp_jav_ir = recon_exposure_score(
            obs_xy, flot_far, self.terr_wg, t_grid, los_eng,
            observer_platform="ATGM_JAVELIN", smoke_type="MULTISPECTRAL_IR_AEROSOL",
        )
        exp_uas = recon_exposure_score(
            obs_xy, flot_far, self.terr_wg, t_grid, los_eng, observer_platform="BLUE_UAS_GHOSTX",
        )
        self.assertEqual(exp_btr, 0.0)
        self.assertGreater(exp_jav, 0.0)
        self.assertGreater(exp_jav_hc, 0.0)
        self.assertLess(exp_jav_hc, exp_jav)
        self.assertGreater(exp_uas, exp_jav)
        self.assertEqual(exp_jav_ir, 0.0)

    def test_live_recompile_latency_under_1500ms_and_db_immutable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with CampaignStateStore(Path(tmp) / "state.sqlite") as store:
                store.create_campaign(
                    "T_CMBS_LAT",
                    "CMBS Micro-IV Latency Gate",
                    blue_aa_ids=["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE"],
                    main_effort_aa_id="AA_BLUE_OPT1_CENTRAL",
                    enemy_adaptation_phase="ADAPTED_MBCT",
                )
                store.update_campaign_state("T_CMBS_LAT", current_phase_idx=1, current_hour_h=24.0)
                engine = CampaignEngine(self.db, self.terr_core, store)
                base = engine.compile_current_phase("T_CMBS_LAT", save_snapshot=True)
                after, diff = engine.apply_bda_and_recompile(
                    "T_CMBS_LAT", hour_h=26.0, unit_id="BN_211_APC", attrition_pct=92.0, prev_result=base,
                )
                self.assertLessEqual(
                    diff.latency_ms, 1500.0,
                    f"Live recompile latency exceeded 1500 ms budget: {diff.latency_ms:.1f} ms",
                )
                gates = evaluate_campaign_qa_gates(self.db, store, "T_CMBS_LAT", [after], [diff])
                lat_gate = next(g for g in gates if g.gate_id == "LIVE_RECOMPILE_LATENCY_AND_DIFF")
                self.assertTrue(lat_gate.passed, msg=f"Latency gate failed: {lat_gate}")

        sha_after = hashlib.sha256(DEFAULT_DB_PATH.read_bytes()).hexdigest()
        self.assertEqual(sha_after, self.db_sha_init)

    def test_m3_central_hedged_security_zone_geometry(self) -> None:
        """Verify M3 holds 211th Guard forward at K4 Whale while hedging BTG Main Body north on Central Hinge."""
        sol_m3 = solve_unified_sittemp(
            self.db,
            self.terr_core,
            root_unit_id="BTG_21_MECH_APC",
            doctemp_id="SEC_ZONE_COUNTER_RECON",
            blue_aa_ids=["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"],
            main_effort_aa_id="AA_BLUE_OPT2_WHALE_HOOK",
            ecoa_id="M3_ECOA2_SEC_ZONE_GUARD",
            anchor_kt_id="K4",
            adaptation_phase="ADAPTED_MBCT",
        )
        self.assertTrue(
            sol_m3.all_hard_gates_passed,
            msg=f"M3 hard gates failed: {[g for g in sol_m3.qa_gates if not g.passed]}",
        )
        by_id = {u.unit_id: u for u in sol_m3.units}

        # Forward Whale Security Zone Guard elements remain south at K4 Whale Gap (y < 3900000)
        for fwd_uid in ("BN_211_APC", "BN_21_AT", "CO_21_EN", "CO_21_REC", "BN_2_REC"):
            self.assertIn(fwd_uid, by_id)
            self.assertLess(
                by_id[fwd_uid].y, 3900000.0,
                f"Expected forward Whale Security Zone element {fwd_uid} at y < 3900000, got y={by_id[fwd_uid].y}",
            )

        # BTG Main Body stays hedged north of Bitter Springs on Siberia/John Wayne/Razish Central Hinge (y >= 3904000)
        central_ids = (
            "BN_212_APC",
            "BN_213_APC",
            "BN_214_TK",
            "BN_21_AD",
            "BN_21_FA",
            "DET_21_EW",
            "BTG_21_MECH_APC_TOC",
        )
        for cen_uid in central_ids:
            self.assertIn(cen_uid, by_id)
            u = by_id[cen_uid]
            self.assertGreaterEqual(
                u.y, 3904000.0,
                f"Expected Central-Hedged Main Body {cen_uid} north of Bitter Springs (y >= 3904000), got y={u.y}",
            )
            self.assertLessEqual(u.y, 3912000.0)
            self.assertGreaterEqual(u.x, 543500.0)
            self.assertLessEqual(u.x, 555000.0)

        # 21st FA (2S19, 24 km range) still ranges EA Whale & stays masked; 21st EW/TOC stay masked
        fa_u = by_id["BN_21_FA"]
        d_fa_ea_km = float(np.hypot(fa_u.x - sol_m3.ea_center_xy[0], fa_u.y - sol_m3.ea_center_xy[1])) / 1000.0
        self.assertLessEqual(d_fa_ea_km, 22.0, f"21st FA too far from EA Whale: {d_fa_ea_km:.1f} km")
        for masked_uid in ("BN_21_FA", "DET_21_EW", "BTG_21_MECH_APC_TOC"):
            self.assertLessEqual(by_id[masked_uid].blue_flot_los_pct, 5.0)

        # 214th Tank CAR covered counterattack route reaches EA Whale cleanly
        catk = next(g for g in sol_m3.graphics if g.kind == "COUNTERATTACK_AXIS")
        cov_pts = catk.meta.get("ab2_covered_waypoints_xy") or []
        self.assertGreater(len(cov_pts), 4)
        self.assertLessEqual(
            float(np.hypot(cov_pts[-1][0] - sol_m3.ea_center_xy[0], cov_pts[-1][1] - sol_m3.ea_center_xy[1])),
            450.0,
        )

        # Contrast: S1 (BTG_AREA_DEFENSE at K4) remains full ECOA 2 southern commitment (212th/213th south < 3904000)
        sol_s1 = solve_unified_sittemp(
            self.db,
            self.terr_core,
            root_unit_id="BTG_21_MECH_APC",
            doctemp_id="BTG_AREA_DEFENSE",
            blue_aa_ids=["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN", "AA_BLUE_SOUTH_ALVORD_ENV"],
            main_effort_aa_id="AA_BLUE_OPT2_WHALE_HOOK",
            ecoa_id="S1_ECOA2_WHALE_ADAPTED",
            anchor_kt_id="K4",
            adaptation_phase="ADAPTED_MBCT",
        )
        self.assertTrue(sol_s1.all_hard_gates_passed)
        s1_by_id = {u.unit_id: u for u in sol_s1.units}
        self.assertLess(s1_by_id["BN_212_APC"].y, 3904000.0)
        self.assertLess(s1_by_id["BN_213_APC"].y, 3904000.0)

    def test_lidar_vrm_wadi_micro_siting_eliminates_boulder_escarpment_units(self) -> None:
        """Verify 2m/4m LiDAR VRM & wadi micro-siting keeps non-recon units off BoulderVRM & >25 deg Escarpments."""
        cache1 = get_lidar_microterrain_cache()
        self.assertIsNotNone(cache1, "Expected 200m LiDAR micro-terrain cache to load from out/wargame_reports/")
        t0 = time.perf_counter()
        cache2 = get_lidar_microterrain_cache()
        cache_hit_ms = (time.perf_counter() - t0) * 1000.0
        self.assertIs(cache1, cache2)
        self.assertLess(cache_hit_ms, 1.0)
        self.assertGreaterEqual(cache1["scar_xy"].shape[0], 80)

        # Unit check on known NTC coordinates:
        #   - (544750, 3906350): >25 deg Escarpment (former L1 PLT_111_ATGM)
        #   - (544250, 3907250): BoulderVRM high-roughness apron (former M2 BN_212_APC / L1 CO_2_111_MRC)
        #   - (551350, 3910650): Firm Desert Pavement
        #   - (500000, 3850000): Out-of-bounds -> neutral safe tier=2, penalty=0
        pts = np.array([
            [544750.0, 3906350.0],
            [544250.0, 3907250.0],
            [551350.0, 3910650.0],
            [500000.0, 3850000.0],
        ], dtype=np.float64)
        w_eval = evaluate_lidar_siting_batch(pts, platform_group=LIDAR_GROUP_WHEELED_SUPPORT)
        t_eval = evaluate_lidar_siting_batch(pts, platform_group=LIDAR_GROUP_TRACKED_COMBAT)
        r_eval = evaluate_lidar_siting_batch(pts, platform_group=LIDAR_GROUP_RECON_DISMOUNT)

        # Wheeled/support strictly avoids Escarp>25 & BoulderVRM; firm & OOB are tier 2
        self.assertEqual(int(w_eval["surface_class"][0]), 5)
        self.assertEqual(int(w_eval["surface_class"][1]), 4)
        self.assertEqual(w_eval["lidar_tier"].tolist(), [0, 0, 2, 2])
        self.assertGreaterEqual(float(w_eval["lidar_penalty"][0]), 20.0)
        self.assertGreaterEqual(float(w_eval["lidar_penalty"][1]), 12.0)
        self.assertEqual(float(w_eval["lidar_penalty"][3]), 0.0)

        # Tracked avoids Escarp>25 & extreme vrm>0.0055 (both points exceed 0.007)
        self.assertEqual(t_eval["lidar_tier"].tolist(), [0, 0, 2, 2])
        # Recon/dismounted remains allowed to exploit BoulderVRM rocky cover
        self.assertEqual(int(r_eval["lidar_tier"][1]), 2)
        self.assertEqual(float(r_eval["lidar_penalty"][1]), 0.0)

        # Persistent earthwork scar soft tie-breaker (+0.06 within 400 m on clean ground, 0.0 for RECON)
        scar_pt = cache1["scar_xy"][0:1]
        s_w = evaluate_lidar_siting_batch(scar_pt, platform_group=LIDAR_GROUP_WHEELED_SUPPORT)
        s_r = evaluate_lidar_siting_batch(scar_pt, platform_group=LIDAR_GROUP_RECON_DISMOUNT)
        self.assertTrue(bool(s_w["near_scar_400m"][0]))
        if int(s_w["lidar_tier"][0]) >= 1:
            self.assertAlmostEqual(float(s_w["scar_tie_bonus"][0]), 0.06, places=4)
        self.assertEqual(float(s_r["scar_tie_bonus"][0]), 0.0)

        # End-to-end check across M2, L1, S1, M3: 0 non-recon ORBAT_UNITs or wheeled/support vehicles on BoulderVRM/Escarp>25
        scenarios = [
            ("M2_ECOA1_CENTRAL_ADAPTED", "BTG_21_MECH_APC", "BTG_AREA_DEFENSE",
             ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_MBCT_VOD_NTURN"], "AA_BLUE_OPT1_CENTRAL", "K1"),
            ("L1_111_IFV_CENTRAL", "BTG_111_MECH_IFV", "BTG_AREA_DEFENSE",
             ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_MBCT_VOD_NTURN"], "AA_BLUE_OPT1_CENTRAL", "K1"),
            ("S1_ECOA2_WHALE_ADAPTED", "BTG_21_MECH_APC", "BTG_AREA_DEFENSE",
             ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN", "AA_BLUE_SOUTH_ALVORD_ENV"], "AA_BLUE_OPT2_WHALE_HOOK", "K4"),
            ("M3_ECOA2_SEC_ZONE_GUARD", "BTG_21_MECH_APC", "SEC_ZONE_COUNTER_RECON",
             ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"], "AA_BLUE_OPT2_WHALE_HOOK", "K4"),
        ]
        for ecoa_id, root_uid, dt_id, aas, me_aa, kt in scenarios:
            sol = solve_unified_sittemp(
                self.db, self.terr_core, root_uid, dt_id, aas, me_aa, ecoa_id,
                anchor_kt_id=kt, adaptation_phase="ADAPTED_MBCT",
            )
            self.assertTrue(sol.all_hard_gates_passed, f"{ecoa_id} failed hard gates")
            for u in sol.units:
                grp = lidar_platform_group_for_branch(u.branch_type, u.doctrinal_slot)
                if grp == LIDAR_GROUP_RECON_DISMOUNT:
                    continue
                ev = evaluate_lidar_siting_batch(np.array([[u.x, u.y]]), platform_group=grp)
                sc_u = int(ev["surface_class"][0])
                lt_u = int(ev["lidar_tier"][0])
                self.assertNotIn(
                    sc_u, (4, 5),
                    f"{ecoa_id} non-recon ORBAT unit {u.unit_id} ({u.branch_type}/{u.doctrinal_slot}) landed on sc={sc_u} @ ({u.x},{u.y})",
                )
                self.assertGreaterEqual(
                    lt_u, 1,
                    f"{ecoa_id} non-recon ORBAT unit {u.unit_id} landed on LiDAR hazard tier=0 @ ({u.x},{u.y})",
                )
            self.assertGreater(len(sol.vehicles), 50)
            for v in sol.vehicles:
                if v.veh_class == "RECON" or "REC" in v.subunit_id or "CSOP" in v.subunit_id:
                    continue
                is_trk = (v.veh_class == "TANK") or (v.veh_class == "APC_IFV" and "BMP" in v.short_name)
                grp_v = LIDAR_GROUP_TRACKED_COMBAT if is_trk else LIDAR_GROUP_WHEELED_SUPPORT
                ev_v = evaluate_lidar_siting_batch(np.array([[v.x, v.y]]), platform_group=grp_v)
                self.assertGreaterEqual(
                    int(ev_v["lidar_tier"][0]), 1,
                    f"{ecoa_id} vehicle {v.vehicle_uid} ({v.short_name}) landed on LiDAR hazard tier=0 (sc={int(ev_v['surface_class'][0])})",
                )


if __name__ == "__main__":
    unittest.main()
