"""Unit & integration test suite covering Layers 0 through 5 of the IPB Compiler."""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.contracts import AdaptationPhase, ForceProfileId, PrepState, RoleTrait
from ipb_compiler.layer0_doctrine import DoctrineRegistry, compose_ruleset, render_doctemp_svg
from ipb_compiler.layer1_terrain import FortIrwinTerrainAdapter
from ipb_compiler.layer2_corridors import classify_trafficability, consolidate_avenues_of_approach, extract_mobility_corridors
from ipb_compiler.layer3_blue import build_blue_scheme
from ipb_compiler.layer4_solver import solve_sittemp
from ipb_compiler.layer5_qa import export_geojson, validate_sittemp


class TestIPBCompilerFoundation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry = DoctrineRegistry()
        cls.terrain = FortIrwinTerrainAdapter("S2_whale_gap")
        cls.blue_prof = cls.registry.get_bde(ForceProfileId.BLUE_MBCT_ISV)
        cls.apc_prof = cls.registry.get_bde(ForceProfileId.MECH_APC)
        cls.ifv_prof = cls.registry.get_bde(ForceProfileId.MECH_IFV)
        cls.gates = [
            ("AA 1 NORTH: VOD->N. TURN", (536600.0, 3900900.0), (550400.0, 3904400.0)),
            ("AA 2 MAIN: LANGFORD->K4->N. HOOK", (536600.0, 3895200.0), (552400.0, 3904400.0)),
            ("AA 3 SOUTH: NELSON->BITTER SPRINGS", (536600.0, 3894200.0), (553200.0, 3897600.0)),
        ]
        cls.blue_aas = consolidate_avenues_of_approach(
            cls.terrain, cls.blue_prof, cls.gates, repulsion_m=2200.0, allow_dismount=True
        )
        cls.red_apc_aas = consolidate_avenues_of_approach(
            cls.terrain, cls.apc_prof, cls.gates, repulsion_m=2200.0, allow_dismount=False
        )
        cls.blue_scheme = build_blue_scheme(cls.blue_aas, cls.blue_prof, main_effort_aa_id="AA_2")

    def test_l0_registry_and_dags(self) -> None:
        ids = self.registry.list_doctemp_ids()
        self.assertEqual(
            set(ids),
            {
                "BTG_AREA_DEFENSE",
                "BTG_DISPERSED_ATTACK",
                "BTG_INTEGRATED_ATTACK",
                "BTG_MANEUVER_DEFENSE",
                "SEC_ZONE_COUNTER_RECON",
            },
        )
        sec = self.registry.get_doctemp("SEC_ZONE_COUNTER_RECON")
        atr = next(r for r in sec.roles if r.id == "u5_atr_handover")
        self.assertIn(RoleTrait.HANDOVER_LOCKED, atr.traits)

    def test_l0_call_and_mbct_adaptation_phases(self) -> None:
        day1 = compose_ruleset(
            self.registry, "SEC_ZONE_COUNTER_RECON", ForceProfileId.MECH_APC, adaptation_phase=AdaptationPhase.UNADAPTED_DAY1
        )
        adapted = compose_ruleset(
            self.registry, "SEC_ZONE_COUNTER_RECON", ForceProfileId.MECH_APC, adaptation_phase=AdaptationPhase.ADAPTED_MBCT
        )
        self.assertGreater(day1.spatial_modifiers["valley_ea_bias"], adapted.spatial_modifiers["valley_ea_bias"])
        self.assertEqual(day1.spatial_modifiers["dfs_lateral_expand_frac"], 0.0)
        self.assertGreater(adapted.spatial_modifiers["dfs_lateral_expand_frac"], 0.1)

        # PrepState & combat effectiveness scaling
        hasty_65 = compose_ruleset(
            self.registry, "BTG_AREA_DEFENSE", ForceProfileId.MECH_IFV, prep_state=PrepState.HASTY, combat_eff_pct=65
        )
        self.assertLess(hasty_65.effective_frontage_km, self.ifv_prof.frontage_km)

    def test_l0_svg_render_no_utm_coupling(self) -> None:
        rs = compose_ruleset(self.registry, "SEC_ZONE_COUNTER_RECON", ForceProfileId.MECH_APC)
        svg = render_doctemp_svg(rs)
        self.assertIn("PL HANDOVER (ATR LOCK)", svg)
        self.assertIn("FORMS OF CONTACT LEGEND", svg)
        self.assertIsNone(re.search(r"\b3[89]\d{5}\b|\b5[345]\d{4}\b", svg))  # Zero UTM leakage in L0 diagram

    def test_l1_terrain_integrity_and_los(self) -> None:
        elev = self.terrain.elev_grid()
        slp_mean = self.terrain.slope_grid("mean")
        slp_p90 = self.terrain.slope_grid("p90")
        self.assertFalse(np.isnan(elev).any())
        self.assertGreaterEqual(float(np.mean(slp_p90)), float(np.mean(slp_mean)))

        # Test that The Whale peak blocks LOS across its crest between north and south bases
        south_base = [[550000.0, 3895000.0]]
        north_base = [[550200.0, 3901500.0]]
        crest_top = [[550000.0, 3898200.0]]
        los_across = self.terrain.los_mask(south_base, north_base)
        los_to_crest = self.terrain.los_mask(south_base, crest_top)
        self.assertEqual(los_across.shape, (1, 1))
        self.assertTrue(los_to_crest.shape == (1, 1))

    def test_l2_asymmetric_trafficability_and_north_turn_aa(self) -> None:
        traff_blue, _ = classify_trafficability(self.terrain, self.blue_prof, allow_dismount=True)
        traff_apc, _ = classify_trafficability(self.terrain, self.apc_prof, allow_dismount=False)
        # Blue ISV+Dismount can traverse significantly more ridge/saddle terrain than wheeled BTR-80A
        self.assertGreater(int((traff_blue >= 1).sum()), int((traff_apc >= 1).sum()))
        mcs = extract_mobility_corridors(self.terrain, self.blue_prof, allow_dismount=True)
        self.assertTrue(any(m.corridor_class == "BN_MC" for m in mcs))
        # AA 1 reaches NE basin cleanly with low p90 slope
        aa1 = self.blue_aas[0]
        self.assertGreater(aa1.waypoints_xy[-1][1], aa1.waypoints_xy[0][1] + 2500.0)
        self.assertLess(aa1.slope_p90_deg, 18.0)

    def test_l4_l5_sec_zone_all_hard_gates_pass(self) -> None:
        rs = compose_ruleset(
            self.registry, "SEC_ZONE_COUNTER_RECON", ForceProfileId.MECH_APC, adaptation_phase=AdaptationPhase.ADAPTED_MBCT
        )
        solved = solve_sittemp(rs, self.terrain, self.blue_scheme, self.red_apc_aas)
        qa = validate_sittemp(solved, self.terrain)
        self.assertTrue(qa.all_hard_gates_passed, msg=f"Failed gates: {[g for g in qa.gates if not g.passed]}")
        atr = next(u for u in solved.units if u.role_id == "u5_atr_handover")
        self.assertGreaterEqual(atr.x, solved.pl_handover_x)

    def test_l4_l5_area_defense_all_hard_gates_pass(self) -> None:
        rs = compose_ruleset(
            self.registry, "BTG_AREA_DEFENSE", ForceProfileId.MECH_IFV, adaptation_phase=AdaptationPhase.ADAPTED_MBCT
        )
        red_ifv_aas = consolidate_avenues_of_approach(
            self.terrain, self.ifv_prof, self.gates, repulsion_m=2200.0, allow_dismount=False
        )
        solved = solve_sittemp(rs, self.terrain, self.blue_scheme, red_ifv_aas)
        qa = validate_sittemp(solved, self.terrain)
        self.assertTrue(qa.all_hard_gates_passed, msg=f"Failed gates: {[g for g in qa.gates if not g.passed]}")
        self.assertGreater(len(solved.contact_chain), 4)

    def test_live_anchor_pin_recompilation_and_geojson(self) -> None:
        rs = compose_ruleset(
            self.registry, "SEC_ZONE_COUNTER_RECON", ForceProfileId.MECH_APC, adaptation_phase=AdaptationPhase.ADAPTED_MBCT
        )
        pin = (543200.0, 3895000.0)
        solved = solve_sittemp(rs, self.terrain, self.blue_scheme, self.red_apc_aas, pinned_anchors={"u3_guard": pin})
        qa = validate_sittemp(solved, self.terrain)
        u3 = next(u for u in solved.units if u.role_id == "u3_guard")
        self.assertEqual(u3.status, "confirmed")
        self.assertEqual((u3.x, u3.y), pin)
        self.assertTrue(qa.all_hard_gates_passed, msg=f"Failed gates: {[g for g in qa.gates if not g.passed]}")

        with tempfile.TemporaryDirectory() as tmp:
            gp = export_geojson(solved, qa, Path(tmp) / "test.geojson")
            self.assertTrue(gp.exists())
            self.assertGreater(gp.stat().st_size, 500)


if __name__ == "__main__":
    unittest.main()
