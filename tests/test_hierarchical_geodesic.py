"""Unit tests for the Hierarchical Geodesic Echelon Siter & Step-Validated Movement Engine."""

from __future__ import annotations

import math
import unittest

import numpy as np

from ipb_compiler.tactics_engine.hierarchical_geodesic_engine import (
    IMPASSABLE_COST,
    build_traversability_pack_20m,
    clamp_step_position_20m,
    refine_hierarchical_echelon_siting,
    solve_geodesic_valley_route,
)


def _make_synthetic_peak_basin_dem() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Create a 300x300 (6x6 km @ 20m) desert basin with a 220m tall rocky peak right in the center."""
    ny, nx = 300, 300
    xs = 553000.0 + (np.arange(nx, dtype=np.float32) + 0.5) * 20.0
    ys = 3920000.0 - (np.arange(ny, dtype=np.float32) + 0.5) * 20.0
    xx, yy = np.meshgrid(xs, ys)

    # Gently sloping 2.5% bajada floor + 220m central rocky mountain peak at (556000, 3917000)
    bajada = 760.0 + 0.018 * (yy - 3914000.0)
    r_peak = np.hypot(xx - 556000.0, yy - 3917000.0)
    peak = 230.0 * np.exp(-((r_peak / 620.0) ** 2))
    # Add high-frequency boulder roughness on peak flanks (r < 850m)
    rough = np.where(
        r_peak < 850.0,
        2.2 * np.sin(xx * 0.17) * np.cos(yy * 0.19),
        0.0,
    )
    dem20 = (bajada + peak + rough).astype(np.float32)
    gy, gx = np.gradient(dem20, 20.0)
    slope20 = np.degrees(np.arctan(np.hypot(gx, gy))).astype(np.float32)
    # MSR running along eastern valley floor at x = 558200
    dist_msr20 = np.abs(xx - 558200.0).astype(np.float32)
    return dem20, slope20, dist_msr20


class TestHierarchicalGeodesicEngine(unittest.TestCase):
    def test_morphological_prominence_isolates_peak_from_sloping_bajada(self) -> None:
        dem20, slope20, dist_msr20 = _make_synthetic_peak_basin_dem()
        pack = build_traversability_pack_20m(
            dem20, slope20, dist_msr20, xmin=553000.0, ymin=3914000.0, xmax=559000.0, ymax=3920000.0
        )
        # Peak center (556000, 3917000) must have high prominence (>100m) and impassable valley cost
        rp, cp = pack.xy_to_rc20(556000.0, 3917000.0)
        self.assertGreater(float(pack.hill_prom20[rp, cp]), 100.0)
        self.assertFalse(bool(pack.reachable_valley20[rp, cp]))
        self.assertGreaterEqual(float(pack.cost_valley20[rp, cp]), IMPASSABLE_COST * 0.5)

        # Tilted bajada valley floor (554200, 3917000) must have ~0m prominence and be reachable
        rv, cv = pack.xy_to_rc20(554200.0, 3917000.0)
        self.assertLess(abs(float(pack.hill_prom20[rv, cv])), 5.0)
        self.assertTrue(bool(pack.reachable_valley20[rv, cv]))
        self.assertLess(float(pack.cost_valley20[rv, cv]), 3.0)

    def test_company_coils_slide_off_peak_into_single_geodesic_valley_pocket(self) -> None:
        dem20, slope20, dist_msr20 = _make_synthetic_peak_basin_dem()
        pack = build_traversability_pack_20m(
            dem20, slope20, dist_msr20, xmin=553000.0, ymin=3914000.0, xmax=559000.0, ymax=3920000.0
        )
        # Deliberately anchor a 3-platoon 24th Tank 2E company directly across the 230m mountain summit!
        plts = []
        for i, (px, py) in enumerate([(555550.0, 3917350.0), (556000.0, 3917000.0), (556450.0, 3916650.0)]):
            plts.append(
                {
                    "plt_id": f"S39_P{i + 1}",
                    "label": f"{i + 1} Plt",
                    "cx": px,
                    "cy": py,
                    "orig_cx": px,
                    "orig_cy": py,
                    "az_deg": 240,
                    "base_az_deg": 240,
                    "vehs": [
                        {"x": px + k * 25.0, "y": py, "az_deg": 240.0, "uid": f"V{i}_{k}"}
                        for k in range(3)
                    ],
                    "hull_down_class": "2E Attack Position (Wadi Coil)",
                    "iv_tier": 1,
                    "fixed": False,
                    "tier": "MANEUVER",
                    "is_combat": True,
                    "is_hide": False,
                    "is_atk_pos": True,
                    "atk_pos_role": "2E_EXPLOIT",
                    "bn_id": "BN_24_MECH",
                    "min_msr": 150.0,
                    "max_slp": 8.0,
                }
            )
        serial_records = {
            "S39": {
                "unit": {"id": "S39", "bn_id": "BN_24_MECH", "platform_class": "ARMOR", "veh_count": 9, "formation_role": "MANEUVER_MAIN"},
                "is_recon": False,
                "is_hide": False,
                "is_atk_pos": True,
                "atk_pos_role": "2E_EXPLOIT",
                "platoons": plts,
            }
        }
        refine_hierarchical_echelon_siting(
            "ECOA1",
            serial_records,
            pack,
            eval_dem_los_tpi_fn=lambda x, y, az, fast: (15.0, 8.0, -1.0),
            eval_fire_los_fn=lambda x, y, az, fast: (45.0, 30.0),
            has_3d_los_fn=lambda ax, ay, bx, by: False,
        )

        zs = []
        for p in plts:
            r, c = pack.xy_to_rc20(p["cx"], p["cy"])
            # Must move completely off the central peak (r_peak >= 850m) onto <= 8 deg valley floor!
            self.assertGreater(math.hypot(p["cx"] - 556000.0, p["cy"] - 3917000.0), 820.0)
            self.assertLessEqual(float(pack.slope_deg20[r, c]), 8.0)
            self.assertNotIn(int(pack.surf20[r, c]), (4, 5))
            self.assertLessEqual(float(pack.hill_prom20[r, c]), 21.5)
            zs.append(float(pack.dem20[r, c]))

        # All 3 platoons must sit in the SAME valley pocket (max intra-company dZ <= 28m, zero cross-peak split!)
        self.assertLessEqual(max(zs) - min(zs), 28.0)
        for i in range(len(plts)):
            for j in range(i + 1, len(plts)):
                d_ij = math.hypot(plts[i]["cx"] - plts[j]["cx"], plts[i]["cy"] - plts[j]["cy"])
                self.assertGreaterEqual(d_ij, 340.0)
                self.assertLessEqual(d_ij, 1250.0)

    def test_geodesic_valley_route_detours_cleanly_around_central_peak(self) -> None:
        dem20, slope20, dist_msr20 = _make_synthetic_peak_basin_dem()
        pack = build_traversability_pack_20m(
            dem20, slope20, dist_msr20, xmin=553000.0, ymin=3914000.0, xmax=559000.0, ymax=3920000.0
        )
        # Route from NE of peak (557500, 3918600) to SW of peak (554400, 3915400): direct chord hits peak center!
        route, trunk = solve_geodesic_valley_route(
            (557500.0, 3918600.0),
            (554400.0, 3915400.0),
            pack,
            is_wheeled=True,
            avoid_boulder=True,
        )
        self.assertIsNotNone(route)
        self.assertIsNotNone(trunk)
        assert route is not None
        self.assertGreaterEqual(len(route), 9)
        for wx, wy in route:
            r, c = pack.xy_to_rc20(float(wx), float(wy))
            self.assertLessEqual(float(pack.hill_prom20[r, c]), 28.0)
            self.assertNotEqual(int(pack.surf20[r, c]), 5)

    def test_step_position_clamp_pulls_off_peak_flank(self) -> None:
        dem20, slope20, dist_msr20 = _make_synthetic_peak_basin_dem()
        pack = build_traversability_pack_20m(
            dem20, slope20, dist_msr20, xmin=553000.0, ymin=3914000.0, xmax=559000.0, ymax=3920000.0
        )
        cx, cy = clamp_step_position_20m(
            555850.0, 3917000.0,  # steep peak flank
            554300.0, 3917000.0,  # valley corridor anchor
            pack,
            max_slp=12.0,
            avoid_boulder=True,
        )
        r, c = pack.xy_to_rc20(cx, cy)
        self.assertLessEqual(float(pack.slope_deg20[r, c]), 12.0)
        self.assertNotIn(int(pack.surf20[r, c]), (4, 5))


if __name__ == "__main__":
    unittest.main()
