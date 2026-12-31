"""Durable Archive of Armored Brigade II (v1.612) Harvested Binary & XML Tactical Constants.

Every entry below was extracted read-only from the shipped AB2 executable (via Ghidra 12.1.4 REA)
and default XML tables (`units.xml`, `formations.xml`, `factions.xml`, `eras.xml`, `locations.xml`)
so `IPB_COMPILER` retains full fidelity independently of the external game installation.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Binary Constants Recovered via Static Ghidra 12.1.4 REA (ArmoredBrigade2.exe)
# ---------------------------------------------------------------------------
AB2_BINARY_CONSTANTS: dict[str, object] = {
    # Map geometry & Bresenham LOS (0x5ff690, 0x600580, 0x6006f0, 0x5b86c0)
    "tile_size_m": 30.0,  # 48 internal units * 0.625 m/unit
    "ground_max_los_m": 4000.0,  # Hard ground LOS range cap in 0x600580 / 0x5b9040 / 0x714230
    "air_max_los_m": 8000.0,  # Air/UAS LOS range cap in 0x5b86c0 / 0x5b9040
    "diag_ray_scale": 1.41421,  # sqrt(2) diagonal attenuation multiplier in 0x5ff690
    "default_observer_height_m": 2.0,
    "air_sweep_min_alt_m": 8.0,
    "air_sweep_max_alt_m": 50.0,
    # Spotting, Concealment & Defilade (0x5b9040, 0x572410, 0x5b5ca0, 0x54d450)
    "spotting_prob_min_pct": 0.01,
    "spotting_prob_max_pct": 95.0,
    "uncovered_close_range_m": 60.0,  # 0x572410: <=60m uncovered spot chance floor = 25%
    "uncovered_close_floor_pct": 25.0,
    "proximity_reveal_hard_m": 150.0,  # 0x5b5ca0: <=150m halves response delay unconditionally
    "proximity_reveal_los_m": 300.0,  # 0x5b5ca0: <=300m with LOS triggers response reveal
    "recon_delay_bounds_s": (1.0, 3.0),
    "std_delay_bounds_s": (2.0, 6.0),
    # Movement, Stacking, Survival & Pathing (0x68f390, 0x68fed0, 0x5a83b0, 0x5a7d30, 0x4f3380)
    "max_total_elements_per_tile": 2,  # 0x68fed0: grid+0x3c < 3
    "max_combat_elements_per_tile": 1,
    "degraded_mobility_1_factor": 0.75,
    "degraded_mobility_2_factor": 0.50,
    "route_leg_subdivision_m": 2000.0,  # 0x4f3380: >3200 world units = 2000 m
    "seek_cover_smoke_prob": 0.50,  # 0x5a83b0: rand(100) < 50.0 -> POP SMOKE
    "fallback_heading_offset_deg": 180.0,  # 0x5a7d30: strict opposite threat bearing
    "bp_reposition_window_tiles": 6,  # 0x714230: 13x13 window = 180m radius (LOS -> Cover -> Conc -> Dist)
    "overwatch_radius_multiplier": 2.0,  # 0x5b2d30: unit+0xac8 == 2 doubles search radius
    # Defilade eligibility, reverse threshold & symmetric LOS (0x5ac780, 0x718db0, 0x5ffb40)
    "defilade_invalid_terrain_code": 0x17,  # 0x5ac780: terrain type byte != 0x17 & 4 LUT checks (+0x1bf8..+0x1ef8)
    "defilade_valid_map_modes": (1, 2),  # 0x5ac780: map+0x23c84 in {1,2}; inf stance==3, veh stance==1
    "reposition_reverse_dist_tiles": 4.0,  # 0x718db0: <4.0 tiles (120m) & heading diff >120 deg -> reverse
    "reposition_reverse_heading_deg": 120.0,
    "symmetric_los_floor_pct": 0.0,  # 0x5ffb40: averages forward + reverse 0x5ff690 ray w/ smoke (+0xc/+0x10)
}

# ---------------------------------------------------------------------------
# Faction Doctrine & Era Radii (factions.xml, eras.xml)
# ---------------------------------------------------------------------------
AB2_DOCTRINE_NORMS: dict[str, dict[str, object]] = {
    "USSR": {
        "era_from": "1988,1",
        "command_delay_s": 30,
        "arty_delay_min_s": 120,
        "arty_delay_max_s": 1200,
        "arty_ai_fire_outside_trp": False,  # Soviet doctrine requires pre-registered TRPs
        "arty_gun_num": 18,
        "arty_trp_num": 6,
        "arty_trp_radius_m": 800.0,
        "arty_adjust_radius_m": 800.0,
        "hq_radius_infantry_m": 1000.0,
        "hq_radius_vehicle_m": 1500.0,
        "ai_visual_contact_dismount_range_m": (500.0, 2000.0),
    },
    "US_ARMY": {
        "era_from": "1987,1",
        "command_delay_s": 20,
        "arty_delay_min_s": 90,
        "arty_delay_max_s": 300,
        "arty_ai_fire_outside_trp": True,
        "arty_gun_num": 4,
        "arty_trp_num": 2,
        "arty_trp_radius_m": 800.0,
        "arty_adjust_radius_m": 800.0,
        "hq_radius_infantry_m": 1000.0,
        "hq_radius_vehicle_m": 1500.0,
        "thermal_imaging_min_range_m": 3500.0,
        "ai_visual_contact_dismount_range_m": (500.0, 2000.0),
    },
}

# ---------------------------------------------------------------------------
# Selected Vehicle Profiles (units.xml)
# ---------------------------------------------------------------------------
AB2_VEHICLE_METRICS: dict[str, dict[str, object]] = {
    "T-72B": {"hull_h_m": 1.45, "turret_h_m": 0.75, "length_m": 6.86, "width_m": 3.59, "offroad_mob": 85.0, "smoke_gen": True, "smoke_screens": 2},
    "T-80U": {"hull_h_m": 1.468, "turret_h_m": 0.735, "length_m": 6.78, "width_m": 3.755, "offroad_mob": 85.0, "smoke_gen": True, "smoke_screens": 2},
    "BMP-2": {"hull_h_m": 1.63, "turret_h_m": 0.43, "length_m": 6.735, "width_m": 3.14, "offroad_mob": 85.0, "smoke_gen": True, "smoke_screens": 2},
    "BMP-3": {"hull_h_m": 1.91, "turret_h_m": 0.54, "length_m": 6.715, "width_m": 3.30, "offroad_mob": 85.0, "smoke_gen": True, "smoke_screens": 2},
    "BTR-80": {"hull_h_m": 1.91, "turret_h_m": 0.365, "length_m": 7.65, "width_m": 2.90, "offroad_mob": 70.0, "smoke_gen": False, "smoke_screens": 2},
    "BRDM-2": {"hull_h_m": 1.945, "turret_h_m": 0.365, "length_m": 5.75, "width_m": 2.35, "offroad_mob": 70.0, "smoke_gen": False, "smoke_screens": 0},
    "2S6": {"hull_h_m": 2.10, "turret_h_m": 1.90, "length_m": 7.88, "width_m": 3.40, "offroad_mob": 85.0, "smoke_gen": False, "smoke_screens": 0},
    "M1A1": {"hull_h_m": 1.47, "turret_h_m": 0.90, "length_m": 7.92, "width_m": 3.60, "offroad_mob": 85.0, "smoke_gen": True, "smoke_screens": 2},
    "M2A2": {"hull_h_m": 1.981, "turret_h_m": 1.03, "length_m": 6.55, "width_m": 3.28, "offroad_mob": 85.0, "smoke_gen": True, "smoke_screens": 2},
    "M113A2": {"hull_h_m": 1.83, "turret_h_m": 0.00, "length_m": 4.86, "width_m": 2.69, "offroad_mob": 85.0, "smoke_gen": False, "smoke_screens": 2},
}
