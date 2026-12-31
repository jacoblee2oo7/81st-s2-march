"""Unit & Integration Tests for CMBS (CMx2 v4.0) EW/C2/Optics/APS/Tempo/UAV Physics & W1 Parity."""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import DEFAULT_DB_PATH, IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.unified_sittemp_solver import solve_unified_sittemp
from ipb_compiler.layer5_wargame.rcp_and_bypass_engine import (
    compute_bn_shaping_slice,
    run_wargame_analysis,
)
from ipb_compiler.tactics_engine.cmbs_physics import (
    CMBS_OPTICS_TIERS,
    CMBS_UAV_SHORAD_CONSTANTS,
    compute_rea_reaction_parameters,
    evaluate_bounding_posture,
    evaluate_ew_environment,
    evaluate_lwr_aps_engagement,
    evaluate_opfor_c2_propagation,
    evaluate_overwatch_bounding_matrix,
    evaluate_thermal_spotting,
    evaluate_thermal_standoff,
    evaluate_uav_recon_mission,
    get_optics_tier,
    get_thermal_max_range_m,
)
from scripts.run_phase3_qualification import CASES


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


class TestCmbsPhysicsAndWargame(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = IPBFoundationDB()
        cls.terr = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)
        cls.db_sha_before = _sha256(DEFAULT_DB_PATH)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.db.close()

    def test_1_four_tier_ew_and_opfor_c2_graph(self) -> None:
        ew0 = evaluate_ew_environment(0)
        ew1 = evaluate_ew_environment(1)
        ew2 = evaluate_ew_environment(2)
        ew3 = evaluate_ew_environment(3)

        self.assertEqual(ew0.blue_handheld_atak_reliability, 1.0)
        self.assertEqual(ew0.blue_vehicle_fbcb2_reliability, 1.0)
        self.assertFalse(ew0.excalibur_gps_locked)
        self.assertEqual(ew0.radio_df_detect_prob_per_tick, 0.0)

        self.assertEqual(ew2.blue_handheld_atak_reliability, 0.0)
        self.assertAlmostEqual(ew2.blue_vehicle_fbcb2_reliability, 0.40, places=2)
        self.assertTrue(ew2.excalibur_gps_locked)
        self.assertTrue(ew3.excalibur_gps_locked)
        self.assertEqual(ew3.blue_handheld_atak_reliability, 0.0)

        # Active emitter radio DF counter-detection in verified 1.2-2.3%/tick range
        self.assertGreaterEqual(ew1.radio_df_detect_prob_per_tick, 0.012)
        self.assertLessEqual(ew3.radio_df_detect_prob_per_tick, 0.023)
        self.assertLess(ew1.radio_df_detect_prob_per_tick, ew2.radio_df_detect_prob_per_tick)
        self.assertLess(ew2.radio_df_detect_prob_per_tick, ew3.radio_df_detect_prob_per_tick)
        self.assertGreater(ew2.radio_df_cumulative_detect_prob, 0.35)

        # OPFOR multi-channel C2 graph: Voice (20/50m), Close Visual (100m), Radio Markov (>100m)
        c2_voice = evaluate_opfor_c2_propagation(18.0, hops=2, los_to_hq=True, opfor_jam_tier=2)
        c2_open_voice = evaluate_opfor_c2_propagation(45.0, hops=2, los_to_hq=True, opfor_jam_tier=2)
        c2_close_vis = evaluate_opfor_c2_propagation(90.0, hops=2, los_to_hq=True, opfor_jam_tier=2)
        c2_far_clear = evaluate_opfor_c2_propagation(350.0, hops=2, los_to_hq=True, opfor_jam_tier=0)
        c2_far_jammed = evaluate_opfor_c2_propagation(350.0, hops=2, los_to_hq=True, opfor_jam_tier=2)

        self.assertIn("VOICE_CLOSE", c2_voice.active_channels)
        self.assertIn("VOICE_OPEN", c2_open_voice.active_channels)
        self.assertIn("CLOSE_VISUAL", c2_close_vis.active_channels)
        self.assertFalse(c2_close_vis.c2_fractured)
        self.assertGreater(c2_close_vis.p_share, 0.70)

        # Separating >100m under EW jamming collapses OPFOR contact sharing P_share
        self.assertNotIn("CLOSE_VISUAL", c2_far_jammed.active_channels)
        self.assertGreater(c2_far_clear.p_share, 0.75)
        self.assertLess(c2_far_jammed.p_share, 0.20)
        self.assertTrue(c2_far_jammed.c2_fractured)
        self.assertGreater(c2_far_clear.p_share - c2_far_jammed.p_share, 0.60)

    def test_2_ten_tier_thermal_optics_and_dual_band_smoke(self) -> None:
        self.assertEqual(len(CMBS_OPTICS_TIERS), 10)
        self.assertEqual(CMBS_OPTICS_TIERS[0].max_range_m, 375.0)
        self.assertEqual(CMBS_OPTICS_TIERS[9].max_range_m, 8000.0)
        ranges = [t.max_range_m for t in CMBS_OPTICS_TIERS]
        self.assertEqual(ranges, sorted(ranges))

        # 1st-gen Russian vehicle thermals (1.5-3.0km) vs Javelin CLU (2.5-4.0km) vs Scout/UAS (6-8km)
        self.assertEqual(get_optics_tier("BTR_80A").max_range_m, 1500.0)
        self.assertEqual(get_optics_tier("BMP_3M").max_range_m, 2500.0)
        self.assertEqual(get_optics_tier("T_90M").max_range_m, 3000.0)
        self.assertEqual(get_optics_tier("ATGM_JAVELIN").max_range_m, 4000.0)
        self.assertEqual(get_optics_tier("SCOUT_MFRC").max_range_m, 6000.0)
        self.assertEqual(get_optics_tier("BLUE_UAS_GHOSTX").max_range_m, 8000.0)

        standoff = evaluate_thermal_standoff("ATGM_JAVELIN", "BTR_80A", "BLUE_UAS_GHOSTX")
        self.assertEqual(standoff.atgm_standoff_edge_m, 2500.0)
        self.assertEqual(standoff.uas_standoff_edge_m, 6500.0)

        # Dual-band smoke: optical HC blinds NVG/optical, thermal CLU sees through; IR aerosol defeats both
        nvg_hc = evaluate_thermal_spotting("MBCT_DISMOUNT_INF", 400.0, smoke_type="STANDARD_HC_OPTICAL")
        jav_hc = evaluate_thermal_spotting("ATGM_JAVELIN", 2500.0, smoke_type="STANDARD_HC_OPTICAL")
        jav_ir = evaluate_thermal_spotting("ATGM_JAVELIN", 2500.0, smoke_type="MULTISPECTRAL_IR_AEROSOL")
        self.assertFalse(nvg_hc.can_detect)
        self.assertTrue(jav_hc.can_detect)
        self.assertFalse(jav_ir.can_detect)
        self.assertGreater(
            get_thermal_max_range_m("ATGM_JAVELIN", "STANDARD_HC_OPTICAL"),
            get_thermal_max_range_m("ATGM_JAVELIN", "MULTISPECTRAL_IR_AEROSOL") * 5.0,
        )

    def test_3_lwr_shtora_and_arena_aps_top_attack_asymmetry(self) -> None:
        jav_vs_t90 = evaluate_lwr_aps_engagement("ATGM_JAVELIN", "T_90M", attack_profile="TOP_ATTACK")
        flat_vs_t90 = evaluate_lwr_aps_engagement("ATGM_TOW", "T_90M", attack_profile="FLAT_DIRECT")
        laser_vs_t90 = evaluate_lwr_aps_engagement("LASER_ATGM", "T_90M", attack_profile="LASER_GUIDED")
        flat_vs_btr = evaluate_lwr_aps_engagement("ATGM_TOW", "BTR_80A", attack_profile="FLAT_DIRECT")

        # Javelin passive top-attack: zero LWR trigger, ~95% APS bypass
        self.assertFalse(jav_vs_t90.lwr_triggered)
        self.assertFalse(jav_vs_t90.shtora_ir_smoke_popped)
        self.assertAlmostEqual(jav_vs_t90.aps_bypass_prob, 0.95, places=2)

        # Flat direct ATGM faces ~65% Arena APS intercept
        self.assertAlmostEqual(flat_vs_t90.aps_intercept_prob, 0.65, places=2)
        self.assertAlmostEqual(flat_vs_t90.aps_bypass_prob, 0.35, places=2)
        self.assertGreater(jav_vs_t90.net_terminal_penetration_prob, flat_vs_t90.net_terminal_penetration_prob + 0.50)

        # Laser designation triggers Shtora IR smoke + reverse, breaking sustained designation
        self.assertTrue(laser_vs_t90.lwr_triggered)
        self.assertTrue(laser_vs_t90.shtora_ir_smoke_popped)
        self.assertGreaterEqual(laser_vs_t90.reverse_displacement_m, 20.0)
        self.assertGreater(laser_vs_t90.laser_break_prob, 0.75)

        # Unprotected BTR-80A lacks LWR & Arena APS
        self.assertFalse(flat_vs_btr.aps_equipped)
        self.assertEqual(flat_vs_btr.aps_intercept_prob, 0.0)
        self.assertEqual(flat_vs_btr.aps_bypass_prob, 1.0)

    def test_4_overwatch_bounding_ratios_tempo_and_exposure(self) -> None:
        mat = evaluate_overwatch_bounding_matrix(distance_km=12.0, base_speed_kmh=28.0, corridor_df_exposure_pct=40.0)
        adv, aslt, dash = mat["ADVANCE"], mat["ASSAULT"], mat["DASH"]

        self.assertEqual((adv.bounding_pct, adv.overwatch_pct), (10.0, 60.0))
        self.assertEqual((aslt.bounding_pct, aslt.overwatch_pct), (15.0, 50.0))
        self.assertEqual((dash.bounding_pct, dash.overwatch_pct), (100.0, 0.0))

        self.assertLess(dash.transit_min, aslt.transit_min)
        self.assertLess(aslt.transit_min, adv.transit_min)
        self.assertLess(adv.simultaneous_exposed_force_pct, aslt.simultaneous_exposed_force_pct)
        self.assertLess(aslt.simultaneous_exposed_force_pct, dash.simultaneous_exposed_force_pct)
        self.assertAlmostEqual(adv.simultaneous_exposed_force_pct, 4.0, places=2)
        self.assertAlmostEqual(dash.simultaneous_exposed_force_pct, 40.0, places=2)

        with self.assertRaises(ValueError):
            evaluate_bounding_posture("INVALID_POSTURE", 5.0, 20.0)

    def test_5_uav_50m_point_vs_area_and_33pct_shorad_abort(self) -> None:
        self.assertAlmostEqual(CMBS_UAV_SHORAD_CONSTANTS["shorad_abort_threshold"], 0.33, places=2)
        pt_clear = evaluate_uav_recon_mission("BLUE_UAS_GHOSTX", mode="POINT", shorad_coverage_pct=0.0)
        ar_clear = evaluate_uav_recon_mission("BLUE_UAS_GHOSTX", mode="AREA", shorad_coverage_pct=0.0)
        self.assertEqual(pt_clear.observe_radius_m, 50.0)
        self.assertGreater(pt_clear.raw_detect_prob, ar_clear.raw_detect_prob * 3.0)
        self.assertFalse(pt_clear.mission_aborted)

        # Active Pantsir/Tor SHORAD breaches 33% abort threshold -> abort!
        pt_shorad = evaluate_uav_recon_mission(
            "BLUE_UAS_GHOSTX", mode="POINT", shorad_coverage_pct=55.0, shorad_tier="PANTSIR_TOR", shorad_suppressed=False
        )
        self.assertGreaterEqual(pt_shorad.shorad_attrition_prob, 0.33)
        self.assertTrue(pt_shorad.mission_aborted)
        self.assertEqual(pt_shorad.effective_detect_prob, 0.0)

        # Post-SEAD suppression drops SHORAD risk below 33% -> mission resumes
        pt_sead = evaluate_uav_recon_mission(
            "BLUE_UAS_GHOSTX", mode="POINT", shorad_coverage_pct=55.0, shorad_tier="PANTSIR_TOR", shorad_suppressed=True
        )
        self.assertLess(pt_sead.shorad_attrition_prob, 0.33)
        self.assertFalse(pt_sead.mission_aborted)
        self.assertGreater(pt_sead.effective_detect_prob, 0.70)

    def test_6_w1_whale_bde_parity_bn_slice_south_corridor_and_cmbs_audit(self) -> None:
        sit_w1 = solve_unified_sittemp(
            self.db,
            self.terr,
            "BTG_21_MECH_APC",
            "BTG_AREA_DEFENSE",
            ["AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"],
            "AA_BLUE_OPT2_WHALE_HOOK",
            "W1_1_204_BN_VS_21APC_WHALE",
            anchor_kt_id="K4",
            adaptation_phase="ADAPTED_MBCT",
        )
        rep = run_wargame_analysis(
            self.db,
            self.terr,
            sit_w1,
            blue_unit_id="BDE_81_MBCT",
            wargame_id="W1_1_204_BN_VS_21APC_WHALE",
        )
        self.assertTrue(rep.all_hard_gates_passed, msg=[g for g in rep.qa_gates if not g.passed])

        # 1) Primary W1 fight is full 81st MBCT vs 21st APC BTG (~0.84:1, NOT 0.21:1 lone BN!)
        self.assertEqual(rep.rcp.blue_unit_id, "BDE_81_MBCT")
        self.assertEqual(rep.rcp.red_unit_id, "BTG_21_MECH_APC")
        self.assertAlmostEqual(rep.rcp.overall_force_ratio, 0.84, delta=0.04)

        # 2) Nested BN-on-BN Whale Security Zone Guard shaping slice (~0.92:1 parity)
        self.assertIsNotNone(rep.bn_shaping_slice)
        sl = rep.bn_shaping_slice
        assert sl is not None
        self.assertEqual(sl.blue_unit_id, "BN_1_204_IN")
        self.assertIn("BN_211_APC", sl.red_unit_ids)
        self.assertGreaterEqual(sl.force_ratio, 0.85)
        self.assertLessEqual(sl.force_ratio, 1.05)
        self.assertAlmostEqual(sl.organic_bn_only_ratio, 1.71, delta=0.05)

        # Direct helper sanity check
        sl_direct = compute_bn_shaping_slice(self.db, "BN_1_204_IN", ["BN_211_APC"])
        self.assertAlmostEqual(sl_direct.force_ratio, 1.71, delta=0.05)

        # 3) W1 bypass route honestly stays in Southern Whale corridor (NEVER escapes north to Razish!)
        byp = rep.bypass_audit
        self.assertEqual(byp.bypass_flank_direction, "SOUTH_FLANK")
        self.assertTrue(byp.corridor_aligned)
        self.assertEqual(byp.verdict, "CLEAN_BYPASS_FOUND")
        self.assertLess(byp.bypass_df_exposure_pct, 12.0)
        max_y = max(p[1] for p in byp.bypass_path_xy)
        self.assertLessEqual(max_y, 3904000.0, msg=f"W1 bypass strayed north into Central/Razish: max_y={max_y}")

        # 4) cmbs_audit present, JSON-serializable, and populated with all 5 sub-models
        self.assertIsNotNone(rep.cmbs_audit)
        d = json.loads(json.dumps(rep.to_dict()))
        ca = d["cmbs_audit"]
        for key in ("ew_c2_delta", "thermal_standoff", "lwr_aps_asymmetry", "overwatch_bounding", "uav_shorad"):
            self.assertIn(key, ca)
        self.assertTrue(ca["ew_c2_delta"]["excalibur_unlocked_by_ew_kill"])
        self.assertEqual(ca["thermal_standoff"]["summary"]["atgm_standoff_edge_m"], 2500.0)
        self.assertAlmostEqual(ca["lwr_aps_asymmetry"]["javelin_top_attack"]["aps_bypass_prob"], 0.95, places=2)
        self.assertIn("ADVANCE", ca["overwatch_bounding"]["blue_bypass_infiltration"])
        self.assertIn("DASH", ca["overwatch_bounding"]["red_counterattack_bound"])
        self.assertAlmostEqual(ca["uav_shorad"]["shorad_abort_threshold"], 0.33, places=2)

        # 5) DB immutability verified
        self.assertEqual(self.db_sha_before, _sha256(DEFAULT_DB_PATH))

    def test_7_rea_reaction_parameters_grounded_in_ab2_and_cmbs(self) -> None:
        intact = compute_rea_reaction_parameters(ew_alive=True, toc_alive=True)
        degraded = compute_rea_reaction_parameters(ew_alive=False, toc_alive=True)
        toc_lost = compute_rea_reaction_parameters(ew_alive=False, toc_alive=False)

        self.assertAlmostEqual(intact.red_p_share, 0.81, places=2)
        self.assertAlmostEqual(intact.red_c2_delay_min, 12.0, delta=0.5)
        self.assertGreater(degraded.red_c2_delay_min, intact.red_c2_delay_min + 6.0)
        self.assertGreaterEqual(toc_lost.red_c2_delay_min, degraded.red_c2_delay_min)
        self.assertEqual(intact.red_optics_detect_range_m, 3000.0)
        self.assertEqual(intact.red_uas_detect_range_m, 6000.0)
        self.assertEqual(intact.blue_bounding_posture, "ASSAULT")
        self.assertAlmostEqual(intact.blue_mounted_speed_kmh, 23.1, places=1)
        self.assertGreater(intact.red_tracked_nominal_kmh, intact.red_wheeled_nominal_kmh)
        self.assertEqual(intact.red_wheeled_max_slope_deg, 18.0)
        self.assertEqual(intact.red_tracked_max_slope_deg, 25.0)
        self.assertEqual(intact.rea_basis["ab2_ussr_cmd_delay_s"], 30.0)
        self.assertEqual(intact.rea_basis["ab2_hq_radius_veh_m"], 1500.0)
        self.assertEqual(intact.rea_basis["ab2_reveal_hard_m"], 150.0)
        self.assertEqual(intact.rea_basis["ab2_reveal_los_m"], 300.0)
        self.assertEqual(intact.rea_basis["ab2_degradation_factors"], [1.0, 0.75, 0.5])

    def test_8_dynamic_red_intercept_keyhole_detour_cap_and_w4_avoids_k11_nai312_trap(self) -> None:
        banned_friendly_bns = re.compile(r"\b(1-204|1-161|3-161|1-82|2-146|898th|181st)\b")
        banned_raw_ids = re.compile(r"(DAT_00a|FUN_007|EW_TIER_|W1_1_204|TEMPO_WIN_|FIXING_REQUIRED_|BN_21|CO_1_111)")
        required_ta_keys = {
            "blue_transit_min",
            "blue_post_detect_min",
            "detour_ratio",
            "nearest_red_responder_id",
            "nearest_red_responder_label",
            "red_c2_delay_min",
            "red_p_share",
            "red_optics_detect_range_m",
            "blue_bounding_posture",
            "red_response_posture",
            "red_intercept_min",
            "red_impassable_at_objective",
            "tempo_margin_min",
            "intercept_verdict",
            "objective_keyhole_mgrs",
            "objective_keyhole_label",
            "plain_english_tempo_summary",
            "rea_basis",
        }

        for cs in CASES:
            sit = solve_unified_sittemp(
                self.db,
                self.terr,
                cs["red_unit_id"],
                cs["doctemp_id"],
                cs["blue_aas"],
                cs["me_aa"],
                cs["wg_id"],
                anchor_kt_id=cs["anchor"],
                adaptation_phase=cs["adapt"],
            )
            rep = run_wargame_analysis(
                self.db,
                self.terr,
                sit,
                blue_unit_id=cs["blue_unit_id"],
                wargame_id=cs["wg_id"],
                bn_shaping_slice_spec=cs.get("bn_shaping_slice_spec"),
            )
            self.assertTrue(rep.all_hard_gates_passed, msg=f"{cs['wg_id']} failed: {[g for g in rep.qa_gates if not g.passed]}")
            self.assertIsNotNone(rep.tempo_intercept_audit)
            ta = rep.tempo_intercept_audit
            assert ta is not None
            self.assertTrue(required_ta_keys.issubset(ta.keys()), msg=f"Missing keys on {cs['wg_id']}: {required_ta_keys - set(ta.keys())}")

            # Realistic high-tempo detour cap (<=1.45x frontal) and clean flank keyhole standoff (1.6-4.8km EA, NOT rear DS_ARTY!)
            self.assertLessEqual(ta["detour_ratio"], 1.45, msg=f"{cs['wg_id']} detour_ratio={ta['detour_ratio']}")
            self.assertEqual(rep.bypass_audit.verdict, "CLEAN_BYPASS_FOUND", msg=f"{cs['wg_id']} df={rep.bypass_audit.bypass_df_exposure_pct}%")
            d_obj_ea = math.hypot(
                rep.bypass_audit.objective_xy[0] - sit.ea_center_xy[0],
                rep.bypass_audit.objective_xy[1] - sit.ea_center_xy[1],
            )
            self.assertGreaterEqual(d_obj_ea, 1600.0, msg=f"{cs['wg_id']} keyhole too close to EA: {d_obj_ea:.0f}m")
            self.assertLessEqual(d_obj_ea, 4800.0, msg=f"{cs['wg_id']} keyhole too far from EA: {d_obj_ea:.0f}m")
            for ru in sit.units:
                if ru.doctrinal_slot in ("DS_ARTY", "TOC"):
                    d_rear = math.hypot(rep.bypass_audit.objective_xy[0] - ru.x, rep.bypass_audit.objective_xy[1] - ru.y)
                    self.assertGreaterEqual(d_rear, 2000.0, msg=f"{cs['wg_id']} drove onto rear {ru.unit_id}: {d_rear:.0f}m")

            # Strict S2-lane plain-English hygiene on plain_english_tempo_summary & objective_keyhole_label
            summary = ta["plain_english_tempo_summary"]
            self.assertIsNone(banned_friendly_bns.search(summary), msg=f"Friendly BN leak in {cs['wg_id']}: {summary}")
            self.assertIsNone(banned_raw_ids.search(summary), msg=f"Raw ID leak in {cs['wg_id']}: {summary}")
            self.assertIsNone(banned_friendly_bns.search(ta["objective_keyhole_label"]))

            # Specific W4 (111th Mech IFV) verification: NO loop south into K14 Tiefort / K11 FOB / NAI 312 / Siberia!
            if cs["wg_id"] == "W4_81MBCT_VS_111IFV_CENTRAL":
                self.assertEqual(rep.bypass_audit.bypass_flank_direction, "NORTH_FLANK")
                self.assertIn("K8 CHOD", ta["objective_keyhole_label"])
                self.assertTrue(ta["red_impassable_at_objective"])
                self.assertIsNone(ta["red_intercept_min"])
                self.assertEqual(ta["intercept_verdict"], "TEMPO_WIN_IMPASSABLE_TERRAIN")
                self.assertLessEqual(rep.bypass_audit.bypass_length_km, 25.0)
                # Ensure zero waypoints enter K11 FOB / NAI 312 / Siberia box (x >= 542000 and y <= 3908000)
                in_k11_trap = [p for p in rep.bypass_audit.bypass_path_xy if p[0] >= 542000.0 and p[1] <= 3908000.0]
                self.assertEqual(in_k11_trap, [], msg=f"W4 entered K11/NAI312 trap: {in_k11_trap[:5]}")

        self.assertEqual(self.db_sha_before, _sha256(DEFAULT_DB_PATH))


if __name__ == "__main__":
    unittest.main()
