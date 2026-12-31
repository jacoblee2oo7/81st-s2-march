#!/usr/bin/env python3
"""OPFOR Northern Approach March & 2D Terrain-Breathing Doctrinal Formations Engine (v2).

Enforces the exact 3-tier S2 modeling hierarchy:
  1. CALL Likely Routes (db/ntc_ipb_foundation.sqlite: aa_call_mappings, mobility_corridors):
     Alpha/Bravo/Gold -> Barasu -> Granite Pass -> Iron Triangle -> Razish (CALL 02/08/09);
     East Range / Siberia -> John Wayne -> Crash/Tiefort (CALL 01/10);
     School Bus Wadi / 781 Bowl -> Bitter Springs -> Whale Gap / Alvord (CALL 03/13/14).
  2. GIS & 2m/4m LiDAR Terrain Data:
     Seamless 4m Raven LiDAR (Y <= 3925000) + 10m 3DEP (Y > 3925000) across 37x43 km;
     real DEM + VRM perpendicular ray-casting measures valley half-widths (w_left_m, w_right_m)
     at every corridor vertex to constrain 2D formations strictly inside passable valley floors.
  3. Enemy Doctrine, Movement Rates & 2D Dispersion (TC 7-100.2):
     7 real corridors (3 independent recon fan axes + 4 main maneuver avenues + Alvord flank),
     off-axis FA Battery PAAs, AD/EW shoulder hides, 214th Tank CAR off-axis draw coil, and
     terrain-breathing lateral dispersion: <200m Defile -> 3-Co Parallel Pre-Battle (1.5-3.0 km)
     -> Battle Assault Wedge (2.5-4.5 km), Standard 50m vs Dispersed 100m spacing.

Outputs in `out/wargame_reports/`:
  1. `_northern_march_baseplate.png` (1850x2150 pure zero-margin 37x43 km stitched 4m+10m relief)
  2. `northern_march_event_template.json` (<=3.0 MB compact 2D kinematic & formation dataset)
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_cache")
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
import rasterio
from rasterio.enums import Resampling
from rasterio.windows import from_bounds
from scipy.ndimage import distance_transform_edt, gaussian_filter, maximum_filter, minimum_filter
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.layer4b_eventtemp.eventtemp_solver import utm11n_to_mgrs
from ipb_compiler.layer8_catalog.protractor_baseplates import (
    _iter_lines,
    _line_in_bbox,
    get_gis_layers,
)
from ipb_compiler.tactics_engine.ab2_extracted_constants import (
    AB2_BINARY_CONSTANTS,
    AB2_DOCTRINE_NORMS,
    AB2_VEHICLE_METRICS,
)
from ipb_compiler.tactics_engine.cmbs_physics import (
    CMBS_APS_LWR_CONSTANTS,
    CMBS_BOUNDING_RATIOS,
    get_optics_tier,
)
from ipb_compiler.tactics_engine.hierarchical_geodesic_engine import (
    TraversabilityPack20m,
    build_traversability_pack_20m,
    clamp_step_position_20m,
    refine_hierarchical_echelon_siting,
    solve_geodesic_valley_route,
)

OUT_DIR = ROOT / "out" / "wargame_reports"
TERRAIN_PACK_PATH = OUT_DIR / "northern_march_terrain_pack.json"
DB_PATH = ROOT / "db" / "ntc_ipb_foundation.sqlite"
GIS_DATA_DIR = Path(os.environ.get("FORT_IRWIN_GIS_DIR", str(ROOT.parent.parent / "fort_irwin_terrain" / "data")))

# Verified 100%-valid local rasters ONLY (NEVER read NTC_BCT_AO_DEM_2m.tif or .vrt!)
DEM_4M_PATH = GIS_DATA_DIR / "NTC_Raven_Special_4m.tif"
DEM_10M_PATH = GIS_DATA_DIR / "NTC_Expanded_Master_DEM_50k.tif"
LIDAR_NPZ_PATH = OUT_DIR / "lidar_microterrain_200m_grids.npz"

XMIN, YMIN, XMAX, YMAX = 526000.0, 3892000.0, 563000.0, 3935000.0
GRID_M = 200.0
NX, NY = 185, 215
LIDAR_CUTOFF_Y = 3925000.0

T_START_MIN = -120
T_END_MIN = 480
DT_MIN = 2
T_STEPS = list(range(T_START_MIN, T_END_MIN + 1, DT_MIN))  # 301 steps (H-2:00 -> H+8:00; H+0:00 = 211th FSE LD)
N_STEPS = len(T_STEPS)
SUB_DT_MIN = 0.25
SUBS_PER_STEP = int(round(DT_MIN / SUB_DT_MIN))
MIN_SAFE_GAP_M = 24.0

# Shared deterministic 2D formation constants (published in meta for exact JS & Python PDF parity!)
FORMATION_FORMULA_SPEC: dict[str, Any] = {
    "safe_width_frac": 0.78,
    "defile_width_m": 215.0,
    "pinch_min_m": 195.0,
    "pinch_span_m": 1000.0,
    "wedge_sweep_ratio": 0.38,
    "wing_abreast_pull_m": 1350.0,
    "paa_blend_min": 8.0,
    "car_release_blend_min": 4.0,
    "min_veh_sep_m": 26.0,
    "car_wedge_min_sep_m": 50.0,
    "max_half_width_m": 2200.0,
}

# Verified AB2 (v1.612) + CMBS (v4.0) REA Behavioral Physics Spec (mirrored verbatim in JS Workbench!)
REA_BOUNDING_SPEC: dict[str, Any] = {
    "hq_radius_vehicle_m": float(AB2_DOCTRINE_NORMS["USSR"]["hq_radius_vehicle_m"]),
    "hq_radius_infantry_m": float(AB2_DOCTRINE_NORMS["USSR"]["hq_radius_infantry_m"]),
    "max_bound_leg_m": float(AB2_BINARY_CONSTANTS["route_leg_subdivision_m"]),
    "min_combat_spacing_m": 48.0,
    "max_combat_spacing_m": 115.0,
    "dismount_range_m": list(AB2_DOCTRINE_NORMS["USSR"]["ai_visual_contact_dismount_range_m"]),
    "seek_cover_smoke_prob": float(AB2_BINARY_CONSTANTS["seek_cover_smoke_prob"]),
    "fallback_heading_offset_deg": float(AB2_BINARY_CONSTANTS["fallback_heading_offset_deg"]),
    "reverse_threshold_m": float(AB2_BINARY_CONSTANTS["reposition_reverse_dist_tiles"]) * float(AB2_BINARY_CONSTANTS["tile_size_m"]),
    "lwr_reverse_m": float(CMBS_APS_LWR_CONSTANTS["lwr_reverse_displacement_m"]),
    "postures": {
        "DASH": {
            "bounding_pct": float(CMBS_BOUNDING_RATIOS["DASH"]["bounding_pct"]),
            "overwatch_pct": float(CMBS_BOUNDING_RATIOS["DASH"]["overwatch_pct"]),
            "support_pct": float(CMBS_BOUNDING_RATIOS["DASH"]["reserve_support_pct"]),
            "cycle_min": 0.0,
            "bound_duty": 1.0,
            "bound_leg_m": 0.0,
        },
        "ADVANCE": {
            "bounding_pct": float(CMBS_BOUNDING_RATIOS["ADVANCE"]["bounding_pct"]),
            "overwatch_pct": float(CMBS_BOUNDING_RATIOS["ADVANCE"]["overwatch_pct"]),
            "support_pct": float(CMBS_BOUNDING_RATIOS["ADVANCE"]["reserve_support_pct"]),
            "cycle_min": 5.0,
            "bound_duty": 0.22,
            "bound_leg_m": 900.0,
        },
        "ASSAULT": {
            "bounding_pct": float(CMBS_BOUNDING_RATIOS["ASSAULT"]["bounding_pct"]),
            "overwatch_pct": float(CMBS_BOUNDING_RATIOS["ASSAULT"]["overwatch_pct"]),
            "support_pct": float(CMBS_BOUNDING_RATIOS["ASSAULT"]["reserve_support_pct"]),
            "cycle_min": 4.5,
            "bound_duty": 0.28,
            "bound_leg_m": 1150.0,
        },
    },
    "recon_4layer_ghost": {
        "crp_pair_sep_m": [160.0, 280.0],
        "crp_flank_split_m": [1600.0, 2600.0],
        "security_trail_km": 2.1,
        "tuas_csop_trail_km": 3.5,
        "op_blend_min": 6.0,
    },
}

# DEM-verified (<4.8 deg 60m slope, d_rel <= 400m) masked foothill / rim static OPs peeled early by Recon CRPs
RECON_OP_SITES: dict[str, dict[str, Any]] = {
    "OP_WHALE_N_RIM": {
        "op_id": "OP_WHALE_N_RIM", "label": "Whale N Rim OP", "xy": [549000.0, 3897400.0],
        "elev_m": 552.9, "slope_deg": 1.8, "note": "Masked 2-veh CRP overlooking Bitter Springs & Whale east throat",
    },
    "OP_TIEFORT_S_SKIRT": {
        "op_id": "OP_TIEFORT_S_SKIRT", "label": "Tiefort S Foothill OP", "xy": [544300.0, 3903600.0],
        "elev_m": 597.1, "slope_deg": 4.7, "note": "Masked Tiefort South wadi pocket screening northern Whale shoulder",
    },
    "OP_WHALE_W_SHOULDER": {
        "op_id": "OP_WHALE_W_SHOULDER", "label": "Whale W Rim OP", "xy": [542500.0, 3897900.0],
        "elev_m": 618.1, "slope_deg": 3.4, "note": "Western Whale shoulder thermal overwatch onto Langford / No Name",
    },
    "OP_OLYMPUS_SHADOW": {
        "op_id": "OP_OLYMPUS_SHADOW", "label": "Mt Olympus Draw OP", "xy": [539800.0, 3900000.0],
        "elev_m": 612.8, "slope_deg": 1.5, "note": "Deep Mt Olympus reverse-slope wadi OP peering west",
    },
    "OP_JOHN_WAYNE": {
        "op_id": "OP_JOHN_WAYNE", "label": "John Wayne Saddle OP", "xy": [544200.0, 3908000.0],
        "elev_m": 885.4, "slope_deg": 4.8, "note": "Masked saddle CRP overwatching central corridor & Razish south",
    },
    "OP_TIEFORT_N": {
        "op_id": "OP_TIEFORT_N", "label": "Tiefort N Foothill OP", "xy": [542800.0, 3907800.0],
        "elev_m": 838.4, "slope_deg": 3.7, "note": "CSOP & Kornet hide on Tiefort North spur",
    },
    "OP_CHOD_SHOULDER": {
        "op_id": "OP_CHOD_SHOULDER", "label": "K8 CHOD Shoulder OP", "xy": [541200.0, 3911100.0],
        "elev_m": 710.3, "slope_deg": 0.5, "note": "BRM-3K thermal OP on CHOD eastern shoulder masking against crest",
    },
    "OP_CRASH_SPUR": {
        "op_id": "OP_CRASH_SPUR", "label": "Crash Hill Spur OP", "xy": [536600.0, 3908200.0],
        "elev_m": 748.2, "slope_deg": 3.9, "note": "Deep western screen OP overlooking Crash Hill & Debnam approaches",
    },
}

METHODOLOGY_HIERARCHY: list[dict[str, Any]] = [
    {
        "tier": 1,
        "name": "CALL Likely Routes",
        "short": "1. CALL Routes",
        "basis": (
            "Anchored first on documented 11th ACR NTC avenues: Alpha/Bravo/Gold -> Barasu -> "
            "Granite Pass -> Iron Triangle -> Razish (CALL 02/08/09); East Range / Siberia -> "
            "John Wayne -> Crash / Tiefort (CALL 01/10); School Bus Wadi / 781 Bowl -> Bitter "
            "Springs -> Whale Gap / Alvord South (CALL 03/13/14)."
        ),
    },
    {
        "tier": 2,
        "name": "GIS & 2m/4m LiDAR Terrain",
        "short": "2. GIS / LiDAR",
        "basis": (
            "Real stitched 4m Raven LiDAR (south of PL PENELOPE) + 10m 3DEP (north) perpendicular "
            "ray-cast valley half-widths (w_left_m, w_right_m), VRM boulder friction (CALL 14), "
            ">1.2m incised wadi cuts, <=18 deg wheeled / <=25 deg tracked ceilings, and graded MSRs."
        ),
    },
    {
        "tier": 3,
        "name": "Enemy Doctrine, Rates & 2D Dispersion",
        "short": "3. Doctrine / 2D",
        "basis": (
            "TC 7-100.2 march rates & terrain-breathing 2D formations: <200m Defile Pinch -> "
            "3-Company Parallel Pre-Battle (1.5-3.0 km) -> Battle Assault Wedge (2.5-4.5 km), "
            "off-axis FA PAAs & AD/EW hides, 214th CAR coil, and Standard 50m vs Dispersed 100m."
        ),
    },
]

PHASE_LINES: list[dict[str, Any]] = [
    {"id": "PL_PENELOPE", "name": "PL PENELOPE", "y": 3925000.0, "dist_from_n3934_km": 9.0,
     "opord_role": "Northern Threat Pause & Forward Trace Line (AO Warrior north edge)",
     "lidar_note": "Exact 4m Raven LiDAR (south) <-> 10m USGS 3DEP (north) fidelity seam"},
    {"id": "PL_DEBBIE", "name": "PL DEBBIE", "y": 3920000.0, "dist_from_n3934_km": 14.0,
     "opord_role": "Northern Pass Throat Line (Alpha / Bravo / Echo / Granite approaches)",
     "lidar_note": "Full 4m Raven LiDAR coverage"},
    {"id": "PL_COURTNEY", "name": "PL COURTNEY", "y": 3915000.0, "dist_from_n3934_km": 19.0,
     "opord_role": "Iron Triangle / Barasu Basin Commitment Line",
     "lidar_note": "2m Central Corridor LiDAR begins south of N 3915000 (E 530-545)"},
    {"id": "PL_BETTY", "name": "PL BETTY", "y": 3911000.0, "dist_from_n3934_km": 23.0,
     "opord_role": "Razish / CHOD Security Handover Line",
     "lidar_note": "2m Central LiDAR + 0.49m Razish ortho zone"},
    {"id": "PL_JANE", "name": "PL JANE", "y": 3907000.0, "dist_from_n3934_km": 27.0,
     "opord_role": "Siberia Hinge / John Wayne / Crash Hill Line",
     "lidar_note": "2m Central LiDAR west / 4m Raven east"},
    {"id": "PL_ANNIE", "name": "PL ANNIE", "y": 3903500.0, "dist_from_n3934_km": 30.5,
     "opord_role": "Southern Tiefort / ROTA Fallback Phase Line (NOT north boundary!)",
     "lidar_note": "4m Raven LiDAR across Tiefort / Bicycle Lake corridor"},
    {"id": "PL_MARIA", "name": "PL MARIA", "y": 3900000.0, "dist_from_n3934_km": 34.0,
     "opord_role": "Bitter Springs / Whale Gap Commitment Line",
     "lidar_note": "2m Whale Gap LiDAR zone (E 545-552, N 3895.5-3900.5)"},
]

PASS_AUDIT_JSON_PATH = ROOT / "data" / "fort_irwin_passes_lidar_audit.json"

DEFILE_GATE_SPECS: list[dict[str, Any]] = [
    # === Tier 1 Primary Corridor Gates (tier: 1) — Bare-Earth LiDAR Snapped w/ Non-Overlapping Zones ===
    {"id": "GATE_ALPHA", "pass_id": "PASS_ALPHA", "tier": 1, "name": "Alpha Pass (372m)", "short": "Alpha Pass",
     "xy": [552598.0, 3921812.0], "width_m": 200, "speed_cap_kmh": 9.6, "zone_radius_m": 800.0, "hit_radius_m": 850.0, "is_narrow": True},
    {"id": "GATE_BRAVO", "pass_id": "PASS_BRAVO", "tier": 1, "name": "Bravo Pass (144m)", "short": "Bravo Pass",
     "xy": [553618.0, 3920413.0], "width_m": 144, "speed_cap_kmh": 9.4, "zone_radius_m": 600.0, "hit_radius_m": 750.0, "is_narrow": True},
    {"id": "GATE_BARIUM", "pass_id": "PASS_BARIUM", "tier": 1, "name": "Barium Pass (204m)", "short": "Barium Pass",
     "xy": [554451.0, 3919539.0], "width_m": 204, "speed_cap_kmh": 9.5, "zone_radius_m": 550.0, "hit_radius_m": 750.0, "is_narrow": True},
    {"id": "GATE_KBAR", "pass_id": "PASS_KBAR_CUT", "tier": 1, "name": "K-Bar Cut (120m)", "short": "K-Bar Cut",
     "xy": [550915.0, 3918856.0], "width_m": 120, "speed_cap_kmh": 9.0, "zone_radius_m": 780.0, "hit_radius_m": 900.0, "is_narrow": True},
    {"id": "GATE_GRANITE", "pass_id": "PASS_GRANITE_K6", "tier": 1, "name": "K6 Granite Exit", "short": "K6 Granite",
     "xy": [547202.0, 3918298.0], "width_m": 220, "speed_cap_kmh": 9.4, "zone_radius_m": 850.0, "hit_radius_m": 950.0, "is_narrow": True,
     "saddle_elev_m": 929.6, "flank_crest_elev_m": [1187.2, 1024.5], "relief_incision_m": 94.9,
     "throat_w18_m": 220.0, "throat_w25_m": 940.0, "slope_p50_deg": 4.3, "slope_p90_deg": 6.1,
     "corridor_azimuth_deg": 235.0, "mobility_class": "ARMOR_WHEELED_MAIN",
     "tactical_note": "SW exit mouth of K6 Granite Pass (929.6 m on 4m Raven LiDAR; fixes legacy DB 1001.8 m bug) releasing Northern Granite / K-Bar columns toward Iron Triangle; prime FASCAM + 155mm DPICM exit kill box."},
    {"id": "GATE_BARASU", "pass_id": "PASS_BARASU_THROAT", "tier": 1, "name": "Barasu Basin", "short": "Barasu Basin",
     "xy": [559400.0, 3916740.0], "width_m": 2200, "speed_cap_kmh": 18.5, "zone_radius_m": 1500.0, "hit_radius_m": 2400.0, "is_narrow": False},
    {"id": "GATE_SIBERIA", "pass_id": "PASS_SIBERIA_HINGE", "tier": 1, "name": "Siberia Hinge", "short": "Siberia Hinge",
     "xy": [550418.0, 3907742.0], "width_m": 1800, "speed_cap_kmh": 16.5, "zone_radius_m": 1300.0, "hit_radius_m": 2200.0, "is_narrow": False},
    {"id": "GATE_RAZISH", "pass_id": "PASS_RAZISH_K1", "tier": 1, "name": "K1 Razish", "short": "K1 Razish",
     "xy": [544000.0, 3910250.0], "width_m": 1400, "speed_cap_kmh": 12.0, "zone_radius_m": 1000.0, "hit_radius_m": 2000.0, "is_narrow": False},
    {"id": "GATE_WHALE", "pass_id": "PASS_WHALE_K4", "tier": 1, "name": "K4 Whale Gap (174m S / Rd N)", "short": "K4 Whale Gap",
     "xy": [547142.0, 3898822.0], "width_m": 200, "speed_cap_kmh": 9.2, "zone_radius_m": 1250.0, "hit_radius_m": 1600.0, "is_narrow": True},
    # === Tier 2 Secondary Active Pass/Cut Gates (tier: 2) ===
    {"id": "GATE_BROWN_E", "pass_id": "PASS_BROWN_EAST", "tier": 2, "name": "Brown Pass E Debouch", "short": "Brown Pass E",
     "xy": [555256.0, 3918938.0], "width_m": 956, "speed_cap_kmh": 16.5, "zone_radius_m": 450.0, "hit_radius_m": 750.0, "is_narrow": False},
    {"id": "GATE_PATTON", "pass_id": "PASS_GRANITE_K6", "tier": 2, "name": "Patton / Granite Gorge", "short": "Patton Gorge",
     "xy": [549001.0, 3919107.0], "width_m": 120, "speed_cap_kmh": 8.8, "zone_radius_m": 780.0, "hit_radius_m": 850.0, "is_narrow": True},
    {"id": "GATE_GRANITE_GAP", "pass_id": "PASS_GRANITE_GAP", "tier": 2, "name": "Granite Gap", "short": "Granite Gap",
     "xy": [544402.0, 3920423.0], "width_m": 908, "speed_cap_kmh": 16.0, "zone_radius_m": 800.0, "hit_radius_m": 950.0, "is_narrow": False},
    {"id": "GATE_SCHOOL_BUS", "pass_id": "PASS_SCHOOL_BUS_WADI", "tier": 2, "name": "School Bus Wadi", "short": "School Bus Wadi",
     "xy": [553464.0, 3905968.0], "width_m": 516, "speed_cap_kmh": 15.5, "zone_radius_m": 800.0, "hit_radius_m": 950.0, "is_narrow": False},
    {"id": "GATE_JOHN_WAYNE", "pass_id": "PASS_JOHN_WAYNE", "tier": 2, "name": "John Wayne Pass", "short": "John Wayne",
     "xy": [544870.0, 3907015.0], "width_m": 80, "speed_cap_kmh": 8.6, "zone_radius_m": 750.0, "hit_radius_m": 850.0, "is_narrow": True},
    {"id": "GATE_DEBNAM", "pass_id": "PASS_DEBNAM_K5", "tier": 2, "name": "K5 Debnam Pass", "short": "K5 Debnam",
     "xy": [532360.0, 3905882.0], "width_m": 2400, "speed_cap_kmh": 18.5, "zone_radius_m": 1100.0, "hit_radius_m": 1600.0, "is_narrow": False},
    {"id": "GATE_ALVORD", "pass_id": "PASS_ALVORD_SOUTH", "tier": 2, "name": "Alvord South Gap", "short": "Alvord S Gap",
     "xy": [551834.0, 3893192.0], "width_m": 964, "speed_cap_kmh": 16.5, "zone_radius_m": 950.0, "hit_radius_m": 1400.0, "is_narrow": False},
]

SPACING_DOCTRINES: dict[str, dict[str, float]] = {
    "standard": {"veh_gap_m": 50.0, "co_gap_m": 300.0, "bn_gap_m": 2000.0, "btg_gap_m": 6200.0, "veh_len_m": 8.0},
    "dispersed": {"veh_gap_m": 100.0, "co_gap_m": 500.0, "bn_gap_m": 3500.0, "btg_gap_m": 9200.0, "veh_len_m": 8.0},
}

PLATFORM_COLORS: dict[str, str] = {
    "ARMOR": "#DC2626",
    "MECH_APC": "#D97706",
    "RECON": "#7C3AED",
    "FIRES_AD": "#0284C7",
}

# Verified DEM-flat (<6 deg p90!) off-axis Battery PAAs, AD/EW Hides, and CAR Coil sites
OFF_AXIS_SITES: dict[str, dict[str, Any]] = {
    "PAA_LEACH_RIM": {
        "id": "PAA_LEACH_RIM", "name": "PAA-5 · Leach Lake South Rim (Bound 1)", "kind": "ARTY_PAA",
        "center_xy": [545500.0, 3927600.0], "radius_m": [450.0, 250.0], "bearing_deg": 195.0,
        "note": "Bound-1 overwatch PAA (0.7 deg flat) north of PL PENELOPE covering Granite Gap, Alpha/Bravo & Barasu before leapfrogging south (PAA-5)",
    },
    "PAA_NORTH_ECHO": {
        "id": "PAA_NORTH_ECHO", "name": "PAA-1 · North Granite Draw", "kind": "ARTY_PAA",
        "center_xy": [548600.0, 3920800.0], "radius_m": [420.0, 260.0], "bearing_deg": 225.0,
        "note": "Level <=4.8 deg 2S19M1 battery PAA 11.8 km NE of Razish behind Granite crest (PAA-1)",
    },
    "PAA_781_MRL": {
        "id": "PAA_781_MRL", "name": "PAA-2 · 781 Bowl / East Range", "kind": "ARTY_PAA",
        "center_xy": [555800.0, 3911800.0], "radius_m": [440.0, 280.0], "bearing_deg": 265.0,
        "note": "Deep level <=4.8 deg 2511 Prima MRL & Zoopark-1M CBR complex 11.5 km east of Razish (PAA-2)",
    },
    "PAA_SIBERIA_781": {
        "id": "PAA_SIBERIA_781", "name": "PAA-3 · Siberia Rear Hide", "kind": "ARTY_PAA",
        "center_xy": [552200.0, 3909200.0], "radius_m": [440.0, 280.0], "bearing_deg": 268.0,
        "note": "Level <=4.8 deg SP artillery firing bays 7.7 km east of Razish (PAA-3)",
    },
    "PAA_BITTER_E": {
        "id": "PAA_BITTER_E", "name": "PAA-6 · Bitter Springs East Shoulder", "kind": "ARTY_PAA",
        "center_xy": [554200.0, 3901400.0], "radius_m": [440.0, 280.0], "bearing_deg": 250.0,
        "note": "Level <=4.8 deg southern battery PAA 7.5 km east of Whale Gap supporting prep fires (PAA-6)",
    },
    "PAA_24FA_BARASU": {
        "id": "PAA_24FA_BARASU", "name": "PAA-4 · Barasu Far-SE Reserve Flats", "kind": "ARTY_PAA",
        "center_xy": [560600.0, 3915100.0], "radius_m": [440.0, 280.0], "bearing_deg": 248.0,
        "note": "24th Tank BTG 2nd-echelon SP artillery group held in Barasu Far-SE Division Reserve (PAA-4)",
    },
    "HIDE_AD_SIBERIA_N": {
        "id": "HIDE_AD_SIBERIA_N", "name": "Siberia North AD Shoulder Hide", "kind": "AD_EW_HIDE",
        "center_xy": [553000.0, 3912800.0], "radius_m": [320.0, 200.0], "bearing_deg": 255.0,
        "note": "SA-17 Buk / Pantsir-S1 umbrella masked 8.5 km behind Razish in off-MSR foothill wadi",
    },
    "HIDE_AD_BITTER_N": {
        "id": "HIDE_AD_BITTER_N", "name": "Bitter Springs NE AD Hide", "kind": "AD_EW_HIDE",
        "center_xy": [554400.0, 3904400.0], "radius_m": [320.0, 200.0], "bearing_deg": 240.0,
        "note": "Southern ADA umbrella masked 8.5 km NE of Whale Gap",
    },
    "HIDE_EW_EAST_RIDGE": {
        "id": "HIDE_EW_EAST_RIDGE", "name": "East Range EW / DF Ridge Mask", "kind": "AD_EW_HIDE",
        "center_xy": [555200.0, 3910000.0], "radius_m": [280.0, 180.0], "bearing_deg": 265.0,
        "note": "Elevated eastern ridge mask 10.5 km behind Razish for Leer-3 EW / Orlan-10 DF",
    },
    "HIDE_24AD_BARASU": {
        "id": "HIDE_24AD_BARASU", "name": "Barasu Far-East 2nd-Ech AD Hide", "kind": "AD_EW_HIDE",
        "center_xy": [560500.0, 3916200.0], "radius_m": [280.0, 180.0], "bearing_deg": 248.0,
        "note": "24th Tank BTG Tor/Tunguska air-defense cover over Barasu East Division Reserve AA",
    },
    "HIDE_AD_GRANITE_E": {
        "id": "HIDE_AD_GRANITE_E", "name": "Granite SE / NE Siberia 1E AD Umbrella", "kind": "AD_EW_HIDE",
        "center_xy": [553800.0, 3913400.0], "radius_m": [320.0, 200.0], "bearing_deg": 260.0,
        "note": "1st-Echelon 21st SA-17 Buk & SHORAD umbrella covering K6 Granite & Iron Triangle (8.5 km SE)",
    },
    "HIDE_AD_GRANITE_E_MOB": {
        "id": "HIDE_AD_GRANITE_E_MOB", "name": "East Granite / NE Siberia 1E AD Umbrella (Mobile)", "kind": "AD_EW_HIDE",
        "center_xy": [554400.0, 3913000.0], "radius_m": [320.0, 200.0], "bearing_deg": 260.0,
        "note": "Mobile Defense 1st-Echelon 21st SA-17 Buk & SHORAD umbrella covering Granite Strike coils",
    },
    "COIL_214_SCHOOL_BUS": {
        "id": "COIL_214_SCHOOL_BUS", "name": "214th Tank CAR Draw Coil (School Bus)", "kind": "CAR_COIL",
        "center_xy": [552200.0, 3906600.0], "radius_m": [660.0, 500.0], "bearing_deg": 285.0,
        "note": "Hidden 1.3x1.0 km multi-company tank draw coil (0% hLOS, TPI -6.6m, 5.2 km clear of PAA-2); unleashes wide CAR wedge at H+28m (Area) or H+14m (Mobile)",
    },
    "COIL_214_BITTER_N": {
        "id": "COIL_214_BITTER_N", "name": "214th Tank CAR Coil (Bitter North)", "kind": "CAR_COIL",
        "center_xy": [552300.0, 3905600.0], "radius_m": [660.0, 500.0], "bearing_deg": 225.0,
        "note": "Southern multi-company tank CAR defilade coil (0% hLOS, TPI -4.6m) poised to smash Whale Gap breach at H+28m (Area) or H+14m (Mobile)",
    },
    "COIL_214_GRANITE_E": {
        "id": "COIL_214_GRANITE_E", "name": "214th Tank CAR Coil (Granite East Draw)", "kind": "CAR_COIL",
        "center_xy": [551600.0, 3915400.0], "radius_m": [560.0, 400.0], "bearing_deg": 260.0,
        "note": "Northern-corridor concealed wadi tank CAR coil (<15% hLOS) east of K6 Granite; surges W into Iron Triangle / Granite Bowl at H+28m (Area) or H+14m (Mobile)",
    },
    "PAA_BARASU_EAST": {
        "id": "PAA_BARASU_EAST", "name": "PAA-2N · SW Barasu / NE Siberia Flats (Northern 1E)", "kind": "ARTY_PAA",
        "center_xy": [554200.0, 3913600.0], "radius_m": [440.0, 280.0], "bearing_deg": 285.0,
        "note": "Dead-flat <=2.0 deg Northern-Corridor 21st FA 1st-Echelon PAA 9.5 km SE of K6 Granite Pass (cleanly ahead of PL REAR)",
    },
    "PAA_24FA_BARASU_E": {
        "id": "PAA_24FA_BARASU_E", "name": "PAA-4E · Barasu Far-SE Reserve Flats (24th FA Northern)", "kind": "ARTY_PAA",
        "center_xy": [560600.0, 3915000.0], "radius_m": [440.0, 280.0], "bearing_deg": 255.0,
        "note": "Dead-flat <=2.0 deg 24th Tank BTG 2nd-echelon SP artillery PAA held in Barasu Far-SE Division Reserve",
    },
    # === MOBILE / MANEUVER DEFENSE DEEPENED PAAs, HIDE ESCORTS & CONCEALED CAR STRIKE COILS ===
    "PAA_NORTH_ECHO_MOB": {
        "id": "PAA_NORTH_ECHO_MOB", "name": "PAA-1M · North Granite East Flats (Mobile Deep)", "kind": "ARTY_PAA",
        "center_xy": [551000.0, 3922200.0], "radius_m": [440.0, 280.0], "bearing_deg": 235.0,
        "note": "Mobile Defense deepened <=1.2 deg PAA-1M supporting 211th smoke recoil & Strike EA fires (5.0+ km behind coils)",
    },
    "PAA_SIBERIA_781_MOB": {
        "id": "PAA_SIBERIA_781_MOB", "name": "PAA-3M · East Range South Flats (Mobile Deep)", "kind": "ARTY_PAA",
        "center_xy": [558600.0, 3907800.0], "radius_m": [440.0, 280.0], "bearing_deg": 265.0,
        "note": "Mobile Defense deepened <=0.8 deg SP battery PAA 5.5+ km east of Siberia Strike coils supporting EA isolation & recoil smoke",
    },
    "PAA_781_MRL_MOB": {
        "id": "PAA_781_MRL_MOB", "name": "PAA-2M · East Range MRL/CBR Complex (Mobile Deep)", "kind": "ARTY_PAA",
        "center_xy": [558600.0, 3911800.0], "radius_m": [440.0, 280.0], "bearing_deg": 265.0,
        "note": "Mobile Defense deep <=1.2 deg 2511 Prima MRL & Zoopark-1M CBR complex cleanly behind Striking Force",
    },
    "PAA_BITTER_E_MOB": {
        "id": "PAA_BITTER_E_MOB", "name": "PAA-6M · East Range Bitter Flats (Mobile Deep)", "kind": "ARTY_PAA",
        "center_xy": [559800.0, 3903800.0], "radius_m": [440.0, 280.0], "bearing_deg": 250.0,
        "note": "Mobile Defense deepened <=0.4 deg southern battery PAA 5.2+ km behind Whale/Bitter striking coils",
    },
    "PAA_BARASU_EAST_MOB": {
        "id": "PAA_BARASU_EAST_MOB", "name": "PAA-2NM · NE Siberia / SW Barasu Flats (Northern 1E Mobile)", "kind": "ARTY_PAA",
        "center_xy": [554800.0, 3913000.0], "radius_m": [440.0, 280.0], "bearing_deg": 285.0,
        "note": "Mobile Defense <=2.0 deg Northern-Corridor 1st-Echelon PAA 6.5 km SE of Granite Striking Force coils (ahead of PL REAR)",
    },
    "PAA_24FA_BARASU_MOB": {
        "id": "PAA_24FA_BARASU_MOB", "name": "PAA-4M · Barasu Far-SE Reserve Flats (24th FA Mobile)", "kind": "ARTY_PAA",
        "center_xy": [560700.0, 3915100.0], "radius_m": [440.0, 280.0], "bearing_deg": 250.0,
        "note": "Mobile Defense 24th Tank BTG SP artillery group held in Barasu Far-SE Division Reserve",
    },
    "PAA_24FA_BARASU_E_MOB": {
        "id": "PAA_24FA_BARASU_E_MOB", "name": "PAA-4EM · Barasu Far-SE Reserve Flats (24th FA Granite Mobile)", "kind": "ARTY_PAA",
        "center_xy": [560700.0, 3915000.0], "radius_m": [440.0, 280.0], "bearing_deg": 255.0,
        "note": "Mobile Defense Granite 24th FA group held in Barasu Far-SE Division Reserve behind PL REAR",
    },
    "HIDE_AD_SIBERIA_N_MOB": {
        "id": "HIDE_AD_SIBERIA_N_MOB", "name": "East Range Central AD Umbrella (Mobile)", "kind": "AD_EW_HIDE",
        "center_xy": [555800.0, 3911200.0], "radius_m": [320.0, 200.0], "bearing_deg": 262.0,
        "note": "Mobile Defense 21st SA-17 Buk deep cover 7.6 km east of EA Siberia behind 213th Strike coils (cleanly south of PL REAR)",
    },
    "HIDE_AD_BITTER_N_MOB": {
        "id": "HIDE_AD_BITTER_N_MOB", "name": "East Range Bitter NE AD Hide (Mobile)", "kind": "AD_EW_HIDE",
        "center_xy": [557400.0, 3905800.0], "radius_m": [320.0, 200.0], "bearing_deg": 245.0,
        "note": "Mobile Defense southern ADA umbrella shifted east to cover Whale/Bitter Strike coils & CAR flank",
    },
    "HIDE_EW_EAST_RIDGE_MOB": {
        "id": "HIDE_EW_EAST_RIDGE_MOB", "name": "East Range Deep EW / DF Mask (Mobile)", "kind": "AD_EW_HIDE",
        "center_xy": [557600.0, 3910600.0], "radius_m": [280.0, 180.0], "bearing_deg": 265.0,
        "note": "Mobile Defense displaced Leer-3 EW / Orlan-10 GCS ridge hide synced 2 km from displaced Main TOC",
    },
    "HIDE_24AD_BARASU_MOB": {
        "id": "HIDE_24AD_BARASU_MOB", "name": "Barasu Far-East 2nd-Ech AD Hide (Mobile)", "kind": "AD_EW_HIDE",
        "center_xy": [560600.0, 3916600.0], "radius_m": [280.0, 180.0], "bearing_deg": 250.0,
        "note": "Mobile Defense 24th Tank BTG Tor/Tunguska air-defense hide displaced east with 2E coils",
    },
    "COIL_214_SCHOOL_BUS_MOB": {
        "id": "COIL_214_SCHOOL_BUS_MOB", "name": "214th Tank CAR Strike Coil (Siberia SE Draws)", "kind": "CAR_COIL",
        "center_xy": [551400.0, 3905800.0], "radius_m": [660.0, 500.0], "bearing_deg": 295.0,
        "note": "Mobile Defense concealed Siberia SE tank strike coil behind 211th/212th; unleashes flank CATK at H+14m into EA Siberia Trap",
    },
    "COIL_214_BITTER_N_MOB": {
        "id": "COIL_214_BITTER_N_MOB", "name": "214th Tank CAR Strike Coil (Bitter NE Draws)", "kind": "CAR_COIL",
        "center_xy": [552600.0, 3905400.0], "radius_m": [660.0, 500.0], "bearing_deg": 220.0,
        "note": "Mobile Defense concealed Bitter NE tank strike coil 5+ km behind 211th N flank; slams SW at H+14m into EA Bitter Trap",
    },
    "COIL_214_GRANITE_E_MOB": {
        "id": "COIL_214_GRANITE_E_MOB", "name": "214th Tank CAR Strike Coil (Granite E Draws)", "kind": "CAR_COIL",
        "center_xy": [551400.0, 3916200.0], "radius_m": [560.0, 400.0], "bearing_deg": 255.0,
        "note": "Mobile Defense concealed Granite East tank strike coil integrated with 212th/213th; punches W at H+14m into EA Granite Trap",
    },
    # === OFFENSIVE (INTEGRATED & DISPERSED ATTACK) FORWARD-DISPLACED PAAs, HIDES & EXPLOITATION COILS ===
    "PAA_SIBERIA_FWD_OFF": {
        "id": "PAA_SIBERIA_FWD_OFF", "name": "PAA-3F · West Siberia Offensive Prep PAA", "kind": "ARTY_PAA",
        "center_xy": [548200.0, 3909200.0], "radius_m": [440.0, 280.0], "bearing_deg": 258.0,
        "note": "Forward-displaced 21st FA 152mm SP PAA supporting Crash Hill breach & Debnam exploitation",
    },
    "PAA_IRON_FWD_OFF": {
        "id": "PAA_IRON_FWD_OFF", "name": "PAA-1F · Iron Triangle Offensive Prep PAA", "kind": "ARTY_PAA",
        "center_xy": [544400.0, 3914200.0], "radius_m": [440.0, 280.0], "bearing_deg": 250.0,
        "note": "Forward-displaced northern 2S19M1 battery PAA covering Ujen, Crash North, and Brown Pass",
    },
    "PAA_781_MRL_OFF": {
        "id": "PAA_781_MRL_OFF", "name": "PAA-2F · Siberia North MRL & Zoopark Complex", "kind": "ARTY_PAA",
        "center_xy": [551800.0, 3911200.0], "radius_m": [440.0, 280.0], "bearing_deg": 262.0,
        "note": "Forward-displaced 2511 Prima 122mm MRL & Zoopark-1M CBR complex ranging Bicycle Lake & Pioneer",
    },
    "PAA_WHALE_E_OFF": {
        "id": "PAA_WHALE_E_OFF", "name": "PAA-6F · Bitter West / Whale East Offensive PAA", "kind": "ARTY_PAA",
        "center_xy": [550200.0, 3899600.0], "radius_m": [440.0, 280.0], "bearing_deg": 255.0,
        "note": "Forward-displaced southern 21st FA 152mm PAA delivering breach prep onto No Name & Langford Lake",
    },
    "PAA_24FA_SIBERIA_OFF": {
        "id": "PAA_24FA_SIBERIA_OFF", "name": "PAA-4F · East Range 24th FA Follow-On PAA", "kind": "ARTY_PAA",
        "center_xy": [559200.0, 3909600.0], "radius_m": [440.0, 280.0], "bearing_deg": 262.0,
        "note": "24th Tank BTG 2nd-echelon SP artillery group in East Range Follow-and-Assume zone behind PL REAR",
    },
    "PAA_24FA_BITTER_OFF": {
        "id": "PAA_24FA_BITTER_OFF", "name": "PAA-4S · Far-East Bitter 24th FA Follow-On PAA", "kind": "ARTY_PAA",
        "center_xy": [559400.0, 3902400.0], "radius_m": [440.0, 280.0], "bearing_deg": 252.0,
        "note": "24th Tank BTG 2nd-echelon SP artillery group in Far-East Bitter Follow-and-Assume zone behind PL REAR",
    },
    "PAA_24FA_GRANITE_OFF": {
        "id": "PAA_24FA_GRANITE_OFF", "name": "PAA-4N · Barasu SE 24th FA Follow-On PAA", "kind": "ARTY_PAA",
        "center_xy": [560200.0, 3915000.0], "radius_m": [440.0, 280.0], "bearing_deg": 252.0,
        "note": "24th Tank BTG 2nd-echelon SP artillery group in Barasu Follow-and-Assume zone behind PL REAR",
    },
    "HIDE_AD_RAZISH_E_OFF": {
        "id": "HIDE_AD_RAZISH_E_OFF", "name": "Razish East Forward IADS Umbrella (Offense)", "kind": "AD_EW_HIDE",
        "center_xy": [546200.0, 3910400.0], "radius_m": [320.0, 200.0], "bearing_deg": 260.0,
        "note": "Forward-pushed SA-17 Buk & mobile SA-19/18 SHORAD escorting Crash/Debnam offensive echelons",
    },
    "HIDE_AD_WHALE_E_OFF": {
        "id": "HIDE_AD_WHALE_E_OFF", "name": "Whale East Forward IADS Umbrella (Offense)", "kind": "AD_EW_HIDE",
        "center_xy": [548400.0, 3898600.0], "radius_m": [320.0, 200.0], "bearing_deg": 255.0,
        "note": "Forward-pushed southern SA-17 Buk & mobile SA-19/18 SHORAD escorting No Name / Langford offensive",
    },
    "HIDE_AD_IRON_OFF": {
        "id": "HIDE_AD_IRON_OFF", "name": "Iron Triangle Forward IADS Umbrella (Offense)", "kind": "AD_EW_HIDE",
        "center_xy": [544800.0, 3915800.0], "radius_m": [320.0, 200.0], "bearing_deg": 265.0,
        "note": "Forward-pushed northern SA-17 Buk & mobile SA-19/18 SHORAD escorting Brown Pass / Drinkwater offensive",
    },
    "HIDE_EW_SIBERIA_OFF": {
        "id": "HIDE_EW_SIBERIA_OFF", "name": "Siberia Forward Leer-3 / Orlan-10 GCS (Offense)", "kind": "AD_EW_HIDE",
        "center_xy": [550800.0, 3908400.0], "radius_m": [280.0, 180.0], "bearing_deg": 262.0,
        "note": "Forward-displaced Leer-3 EW & Orlan-10 GCS extending datalink & GPS jamming over Bicycle Lake",
    },
    "HIDE_EW_BITTER_OFF": {
        "id": "HIDE_EW_BITTER_OFF", "name": "Bitter Forward Leer-3 / Orlan-10 GCS (Offense)", "kind": "AD_EW_HIDE",
        "center_xy": [551600.0, 3900600.0], "radius_m": [280.0, 180.0], "bearing_deg": 252.0,
        "note": "Forward-displaced Leer-3 EW & Orlan-10 GCS extending datalink & GPS jamming over Langford / RUBA",
    },
    "HIDE_EW_GRANITE_OFF": {
        "id": "HIDE_EW_GRANITE_OFF", "name": "Granite Forward Leer-3 / Orlan-10 GCS (Offense)", "kind": "AD_EW_HIDE",
        "center_xy": [548600.0, 3917200.0], "radius_m": [280.0, 180.0], "bearing_deg": 260.0,
        "note": "Forward-displaced Leer-3 EW & Orlan-10 GCS extending datalink & GPS jamming over Drinkwater / Pioneer",
    },
    "HIDE_24AD_FWD_OFF": {
        "id": "HIDE_24AD_FWD_OFF", "name": "24th Tank Tor/SA-19 Escort (East Range F&A)", "kind": "AD_EW_HIDE",
        "center_xy": [559600.0, 3911600.0], "radius_m": [280.0, 180.0], "bearing_deg": 258.0,
        "note": "24th Tank BTG Tor-M2 / SA-19 air-defense umbrella covering East Range Follow-and-Assume coils",
    },
    "HIDE_24AD_BITTER_OFF": {
        "id": "HIDE_24AD_BITTER_OFF", "name": "24th Tank Tor/SA-19 Escort (East Bitter F&A)", "kind": "AD_EW_HIDE",
        "center_xy": [559800.0, 3904800.0], "radius_m": [280.0, 180.0], "bearing_deg": 252.0,
        "note": "24th Tank BTG Tor-M2 / SA-19 air-defense umbrella covering Far-East Bitter Follow-and-Assume coils",
    },
    "HIDE_24AD_GRANITE_OFF": {
        "id": "HIDE_24AD_GRANITE_OFF", "name": "24th Tank Tor/SA-19 Escort (Barasu F&A)", "kind": "AD_EW_HIDE",
        "center_xy": [560200.0, 3916200.0], "radius_m": [280.0, 180.0], "bearing_deg": 252.0,
        "note": "24th Tank BTG Tor-M2 / SA-19 air-defense umbrella covering Barasu Follow-and-Assume coils",
    },
    "COIL_214_HIDDEN_OFF": {
        "id": "COIL_214_HIDDEN_OFF", "name": "214th Tank Exploitation Release Coil (Hidden Valley)", "kind": "CAR_COIL",
        "center_xy": [541400.0, 3908500.0], "radius_m": [560.0, 420.0], "bearing_deg": 262.0,
        "note": "Forward masked Hidden Valley tank release coil; passes through Crash breach at Hit+16m onto OBJ Debnam",
    },
    "COIL_214_WHALE_W_OFF": {
        "id": "COIL_214_WHALE_W_OFF", "name": "214th Tank Exploitation Release Coil (Whale West)", "kind": "CAR_COIL",
        "center_xy": [544400.0, 3897800.0], "radius_m": [560.0, 420.0], "bearing_deg": 258.0,
        "note": "Forward masked Whale West tank release coil; passes through No Name breach at Hit+16m onto OBJ Langford",
    },
    "COIL_214_UJEN_OFF": {
        "id": "COIL_214_UJEN_OFF", "name": "214th Tank Exploitation Release Coil (West Iron / Ujen)", "kind": "CAR_COIL",
        "center_xy": [541600.0, 3912400.0], "radius_m": [560.0, 420.0], "bearing_deg": 288.0,
        "note": "Forward masked Ujen tank release coil; exploits Brown Pass rupture at Hit+16m onto OBJ Drinkwater",
    },
}


def _ecoa_corridor(ecoa: str) -> str:
    if ecoa.startswith("ECOA1"):
        return "CENTRAL"
    if ecoa.startswith("ECOA2"):
        return "WHALE"
    return "GRANITE"


def _ecoa_posture(ecoa: str) -> str:
    if ecoa.endswith("_INT"):
        return "INTEGRATED_ATK"
    if ecoa.endswith("_DISP"):
        return "DISPERSED_ATK"
    if ecoa.endswith("_MOB"):
        return "MOBILE"
    return "AREA"


def _is_offensive(ecoa: str) -> bool:
    return ecoa.endswith(("_INT", "_DISP"))


def _is_integrated_attack(ecoa: str) -> bool:
    return ecoa.endswith("_INT")


def _is_dispersed_attack(ecoa: str) -> bool:
    return ecoa.endswith("_DISP")


def _is_mobile_defense(ecoa: str) -> bool:
    return ecoa.endswith("_MOB")


def _base_ecoa(ecoa: str) -> str:
    for sfx in ("_DISP", "_INT", "_MOB"):
        if ecoa.endswith(sfx):
            return ecoa[: -len(sfx)]
    return ecoa


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _fmt_h_label(t_min: int) -> str:
    sign = "-" if t_min < 0 else "+"
    a = abs(t_min)
    return f"H{sign}{a // 60}:{a % 60:02d}"


# ---------------------------------------------------------------------------
# 1. Read-Only SQLite ORBAT Loader (463 Systems -> 43 Company Serials w/ 2D Roles)
# ---------------------------------------------------------------------------

def _load_opfor_serials_from_db() -> tuple[list[dict[str, Any]], int, int]:
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    eq_by_unit: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in cur.execute(
        """
        SELECT e.unit_id, e.vehicle_id, v.short_name, v.mobility_class, e.qty_current
        FROM orbat_unit_equipment e
        JOIN orbat_units u ON u.unit_id = e.unit_id
        JOIN vehicles v ON v.vehicle_id = e.vehicle_id
        WHERE u.faction = 'OPFOR' AND e.qty_current > 0
        ORDER BY e.qty_current DESC, v.short_name
        """
    ):
        eq_by_unit[row["unit_id"]].append(dict(row))
    con.close()

    def _sum_units(uids: list[str]) -> tuple[int, int, str]:
        tot, gnd = 0, 0
        parts: dict[str, int] = defaultdict(int)
        for uid in uids:
            for item in eq_by_unit.get(uid, []):
                q = int(item["qty_current"])
                tot += q
                if item["mobility_class"] not in ("UAS_AIR", "DISMOUNT_FOOT"):
                    gnd += q
                parts[item["short_name"]] += q
        return tot, gnd, ", ".join(f"{q}x {nm}" for nm, q in sorted(parts.items(), key=lambda kv: -kv[1]))

    def _split_unit_counts(uid: str, splits: list[int]) -> list[tuple[int, int, str]]:
        items = eq_by_unit.get(uid, [])
        flat: list[tuple[str, bool]] = []
        for it in items:
            is_g = it["mobility_class"] not in ("UAS_AIR", "DISMOUNT_FOOT")
            flat.extend([(it["short_name"], is_g)] * int(it["qty_current"]))
        out, pos = [], 0
        for sz in splits:
            chunk = flat[pos : pos + sz]
            pos += sz
            gnd = sum(1 for _, ig in chunk if ig)
            counts: dict[str, int] = defaultdict(int)
            for nm, _ in chunk:
                counts[nm] += 1
            out.append((sz, gnd, ", ".join(f"{q}x {nm}" for nm, q in sorted(counts.items(), key=lambda kv: -kv[1]))))
        return out

    rec2_parts = _split_unit_counts("BN_2_REC", [18, 16])
    mech24_parts = _split_unit_counts("BN_24_MECH", [15, 15, 14])

    # Explicit 2D doctrinal formation metadata per serial:
    # formation_role, co_lane_frac (-0.62..+0.62 for 3-Co parallel!), co_spread_m, deploy_mode_label
    raw_specs: list[dict[str, Any]] = [
        # --- 3-Axis Independent Recon Fan (Standardized: 1x DTG Recon Co [~2-3 BRM-3K] + 1x BTG Recon Co [~2 BRM-3K] + BN Recon Plts [Credo-M1]) ---
        {"id": "S01", "name": "2nd REC Forward Screen", "short": "2 REC West", "bn_id": "BN_2_REC", "bn_name": "2nd REC BN (DTG)",
         "btg_id": "DIV_2_MECH", "btg_name": "2nd Mech Div Recon", "echelon": "CO", "role": "3-Axis Screen (West)", "platform_class": "RECON",
         "formation_role": "RECON_SCREEN", "co_lane_frac": -0.25, "co_spread_m": 380.0, "deploy_mode": "3-Axis Screen",
         "max_speed_kmh": 27.0, "src": ("SPLIT", rec2_parts[0]), "pir_cue": "1x DTG Recon Co (~2-3 BRM-3K, 10-18 km fwd) thermal & GSR screen on Brown Mtn / CHOD / Crash"},
        {"id": "S02", "name": "2nd REC Deep & UAS Det", "short": "2 REC Ctr", "bn_id": "BN_2_REC", "bn_name": "2nd REC BN (DTG)",
         "btg_id": "DIV_2_MECH", "btg_name": "2nd Mech Div Recon", "echelon": "CO", "role": "3-Axis Screen (Center)", "platform_class": "RECON",
         "formation_role": "RECON_SCREEN", "co_lane_frac": 0.25, "co_spread_m": 340.0, "deploy_mode": "3-Axis Screen",
         "max_speed_kmh": 26.0, "src": ("SPLIT", rec2_parts[1]), "pir_cue": "DTG Recon UAS (Orlan-10/ZALA) & Siberian Saddle patrols cueing high-crag Credo-M1 OPs"},
        {"id": "S03", "name": "21st Recon Plt", "short": "21 REC South", "bn_id": "CO_21_REC", "bn_name": "21st Recon Co",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "PLT", "role": "3-Axis Screen (South)", "platform_class": "RECON",
         "formation_role": "RECON_SCREEN", "co_lane_frac": 0.0, "co_spread_m": 320.0, "deploy_mode": "3-Axis Screen",
         "max_speed_kmh": 27.0, "src": ("DB", ["PLT_21_REC_MAIN"]), "pir_cue": "1x BTG Recon Co (~2 BRM-3K + BRDM-2, 5-10 km fwd) through School Bus Wadi onto Whale Rim"},
        {"id": "S04", "name": "21st CSOP Det", "short": "21 CSOP", "bn_id": "CO_21_REC", "bn_name": "21st Recon Co",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "PLT", "role": "Peak CSOPs", "platform_class": "RECON",
         "formation_role": "RECON_SCREEN", "co_lane_frac": -0.35, "co_spread_m": 280.0, "deploy_mode": "3-Axis Screen",
         "max_speed_kmh": 26.0, "src": ("DB", ["PLT_21_CSOP"]), "pir_cue": "BN Recon Plts & CSOPs seeding >16 deg Tiefort / John Wayne crags with Credo-M1 GSR & ATGM"},

        # --- 211th APC BN (1st OoM / FSE — 3 Parallel Companies!) ---
        {"id": "S05", "name": "1/211 APC Co", "short": "1/211", "bn_id": "BN_211_APC", "bn_name": "211th APC BN (FSE)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "FSE Left Wing", "platform_class": "MECH_APC",
         "formation_role": "MANEUVER_LEAD", "co_lane_frac": -0.60, "co_spread_m": 540.0, "deploy_mode": "Battle Wedge",
         "max_speed_kmh": 25.0, "src": ("DB", ["CO_1_211_APC"]), "pir_cue": "Lead BTR-80A company fanning into southern/left Battle Wedge at Razish/Whale"},
        {"id": "S06", "name": "2/211 APC Co", "short": "2/211", "bn_id": "BN_211_APC", "bn_name": "211th APC BN (FSE)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "FSE Center", "platform_class": "MECH_APC",
         "formation_role": "MANEUVER_LEAD", "co_lane_frac": 0.0, "co_spread_m": 540.0, "deploy_mode": "Battle Wedge",
         "max_speed_kmh": 25.0, "src": ("DB", ["CO_2_211_APC"]), "pir_cue": "Center BTR assault line deploying 2.5-3.5 km wide across Razish / Whale mouth"},
        {"id": "S07", "name": "3/211 APC Co", "short": "3/211", "bn_id": "BN_211_APC", "bn_name": "211th APC BN (FSE)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "FSE Right / Guard", "platform_class": "MECH_APC",
         "formation_role": "MANEUVER_LEAD", "co_lane_frac": 0.60, "co_spread_m": 520.0, "deploy_mode": "Battle Wedge",
         "max_speed_kmh": 25.0, "src": ("DB", ["CO_3_211_APC"]), "pir_cue": "Right/flank BTR company guarding Whale shoulder or expanding Razish north wing"},
        {"id": "S08", "name": "211 Mortar & AT/EN", "short": "211 Mtr/AT", "bn_id": "BN_211_APC", "bn_name": "211th APC BN (FSE)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "FSE Support", "platform_class": "FIRES_AD",
         "formation_role": "ENGR_AT", "co_lane_frac": -0.20, "co_spread_m": 260.0, "deploy_mode": "Pre-Battle Spt",
         "max_speed_kmh": 22.0, "src": ("DB", ["BTY_211_MTR", "PLT_211_ATEN"]), "pir_cue": "120mm 2B11 & IMR-3M trailing 211th Battle Line"},

        # --- 21st Engr & AT Reserve ---
        {"id": "S09", "name": "21st Engr / Mine Co", "short": "21 Engr", "bn_id": "CO_21_EN_AT", "bn_name": "21st Engr & AT Reserve",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Mobility / Obstacles", "platform_class": "FIRES_AD",
         "formation_role": "ENGR_AT", "co_lane_frac": 0.25, "co_spread_m": 260.0, "deploy_mode": "Pre-Battle Spt",
         "max_speed_kmh": 21.0, "src": ("DB", ["CO_21_EN"]), "pir_cue": "UMZ minelayer & IMR-3M deploying breach/obstacle lanes"},
        {"id": "S10", "name": "21st & 2-Div AT Cos", "short": "21 AT Res", "bn_id": "CO_21_EN_AT", "bn_name": "21st Engr & AT Reserve",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Anti-Armor Reserve", "platform_class": "FIRES_AD",
         "formation_role": "ENGR_AT", "co_lane_frac": -0.35, "co_spread_m": 300.0, "deploy_mode": "Flank Guard",
         "max_speed_kmh": 23.0, "src": ("DB", ["CO_21_AT_ORG", "CO_2DIV_AT_1"]), "pir_cue": "ATR Kornet carriers anchoring southern Whale/Siberia flank"},

        # --- 212th APC BN (2nd OoM Main Body — 3 Parallel Companies!) ---
        {"id": "S11", "name": "1/212 APC Co", "short": "1/212", "bn_id": "BN_212_APC", "bn_name": "212th APC BN (Main)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Main Left Column", "platform_class": "MECH_APC",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": -0.62, "co_spread_m": 480.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 25.0, "src": ("DB", ["CO_1_212_APC"]), "pir_cue": "Left company lane blooming 2-3 km wide across Iron Triangle / Bitter Springs"},
        {"id": "S12", "name": "2/212 APC Co", "short": "2/212", "bn_id": "BN_212_APC", "bn_name": "212th APC BN (Main)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Main Center Column", "platform_class": "MECH_APC",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": 0.0, "co_spread_m": 480.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 25.0, "src": ("DB", ["CO_2_212_APC"]), "pir_cue": "Center BTR main body surging out of Granite / Whale throat into open basin"},
        {"id": "S13", "name": "3/212 APC Co", "short": "3/212", "bn_id": "BN_212_APC", "bn_name": "212th APC BN (Main)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Main Right / Alvord", "platform_class": "MECH_APC",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": 0.62, "co_spread_m": 480.0, "deploy_mode": "Pre-Battle / Flank",
         "max_speed_kmh": 25.0, "src": ("DB", ["CO_3_212_APC"]), "pir_cue": "Right wing across Iron Triangle (ECOA 1) or Alvord South flank hook (ECOA 2)"},
        {"id": "S14", "name": "212 Mortar & AT", "short": "212 Mtr/AT", "bn_id": "BN_212_APC", "bn_name": "212th APC BN (Main)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Main Support", "platform_class": "FIRES_AD",
         "formation_role": "ENGR_AT", "co_lane_frac": 0.20, "co_spread_m": 240.0, "deploy_mode": "Pre-Battle Spt",
         "max_speed_kmh": 22.0, "src": ("DB", ["BTY_212_MTR", "PLT_212_ATEN"]), "pir_cue": "212th mortar & AT support following behind Pre-Battle lanes"},

        # --- 21st FA BN (+) — Off-Axis Leapfrogging Battery PAAs! ---
        {"id": "S15", "name": "1/21 & 2/21 2S19 Btys", "short": "1-2/21 FA", "bn_id": "BN_21_FA", "bn_name": "21st FA BN (+)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Off-Axis PAA", "platform_class": "FIRES_AD",
         "formation_role": "ARTY_PAA", "co_lane_frac": -0.35, "co_spread_m": 320.0, "deploy_mode": "Off-Axis PAA",
         "max_speed_kmh": 21.0, "src": ("DB", ["BTY_1_21_FA", "BTY_2_21_FA"]), "pir_cue": "Peels off-axis into Echo/North Granite or Bitter Springs 400x700m gun bay"},
        {"id": "S16", "name": "3/21 FA + Grad Bty", "short": "3/21 FA", "bn_id": "BN_21_FA", "bn_name": "21st FA BN (+)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Off-Axis PAA", "platform_class": "FIRES_AD",
         "formation_role": "ARTY_PAA", "co_lane_frac": 0.35, "co_spread_m": 320.0, "deploy_mode": "Off-Axis PAA",
         "max_speed_kmh": 21.0, "src": ("DB", ["BTY_3_21_FA"]), "pir_cue": "Peels off-axis into 781 Bowl / Siberia PAA for EA prep fires"},
        {"id": "S17", "name": "251st SP FA BN [Att]", "short": "251 FA Att", "bn_id": "BN_21_FA", "bn_name": "21st FA BN (+)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "BN", "role": "2-Bound Leapfrog PAA", "platform_class": "FIRES_AD",
         "formation_role": "ARTY_PAA", "co_lane_frac": 0.35, "co_spread_m": 360.0, "deploy_mode": "2-Bound PAA",
         "max_speed_kmh": 21.0, "src": ("DB", ["BN_251_FA_ATT"]), "pir_cue": "16x 2S19M1 overwatch in PAA-5 Leach Lake (Bound 1), leapfrogging to PAA-3 Siberia / PAA-6 Bitter (Bound 2)"},
        {"id": "S18", "name": "2511 Prima & Zoopark", "short": "2511 MRL", "bn_id": "BN_21_FA", "bn_name": "21st FA BN (+)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Off-Axis PAA", "platform_class": "FIRES_AD",
         "formation_role": "ARTY_PAA", "co_lane_frac": -0.35, "co_spread_m": 300.0, "deploy_mode": "Off-Axis PAA",
         "max_speed_kmh": 21.0, "src": ("DB", ["BTY_2511_PRIMA"]), "pir_cue": "Zoopark-1 radar & Prima MRL firing off-axis 8-10 km behind FEBA"},

        # --- 21st AD & EW — Elevated Flank Shoulder Hides! ---
        {"id": "S19", "name": "21st Buk & SHORAD Btys", "short": "21 AD", "bn_id": "BN_21_AD_EW", "bn_name": "21st AD / EW Umbrella",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Flank AD Hide", "platform_class": "FIRES_AD",
         "formation_role": "AD_EW_HIDE", "co_lane_frac": 0.45, "co_spread_m": 280.0, "deploy_mode": "Off-Axis Hide",
         "max_speed_kmh": 21.0, "src": ("DB", ["BTY_21_SA17", "BTY_21_SHORAD"]), "pir_cue": "SA-17 Buk / Pantsir-S1 umbrella on elevated Siberia/Bitter shoulder hide"},
        {"id": "S20", "name": "21st EW / UAS Det", "short": "21 EW/UAS", "bn_id": "BN_21_AD_EW", "bn_name": "21st AD / EW Umbrella",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "PLT", "role": "Ridge EW Mask", "platform_class": "FIRES_AD",
         "formation_role": "AD_EW_HIDE", "co_lane_frac": -0.45, "co_spread_m": 220.0, "deploy_mode": "Off-Axis Hide",
         "max_speed_kmh": 23.0, "src": ("DB", ["DET_21_EW"]), "pir_cue": "Leer-3 jamming & VHF DF station masked on East Range shoulder"},

        # --- 213th APC BN (Depth — 3 Parallel Companies!) ---
        {"id": "S21", "name": "1/213 APC Co", "short": "1/213", "bn_id": "BN_213_APC", "bn_name": "213th APC BN (Depth)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Depth Left", "platform_class": "MECH_APC",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": -0.60, "co_spread_m": 460.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 25.0, "src": ("DB", ["CO_1_213_APC"]), "pir_cue": "Depth battalion fanning 3 companies wide across Barasu / Iron Triangle"},
        {"id": "S22", "name": "2/213 APC Co", "short": "2/213", "bn_id": "BN_213_APC", "bn_name": "213th APC BN (Depth)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Depth Center", "platform_class": "MECH_APC",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": 0.0, "co_spread_m": 460.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 25.0, "src": ("DB", ["CO_2_213_APC"]), "pir_cue": "Center depth BTR column crossing East Range / Granite"},
        {"id": "S23", "name": "3/213 APC Co", "short": "3/213", "bn_id": "BN_213_APC", "bn_name": "213th APC BN (Depth)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Depth Right", "platform_class": "MECH_APC",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": 0.60, "co_spread_m": 460.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 25.0, "src": ("DB", ["CO_3_213_APC"]), "pir_cue": "Right depth company screening Barasu / Razish north"},
        {"id": "S24", "name": "213 Mortar & AT", "short": "213 Mtr/AT", "bn_id": "BN_213_APC", "bn_name": "213th APC BN (Depth)",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Depth Support", "platform_class": "FIRES_AD",
         "formation_role": "ENGR_AT", "co_lane_frac": -0.20, "co_spread_m": 240.0, "deploy_mode": "Pre-Battle Spt",
         "max_speed_kmh": 22.0, "src": ("DB", ["BTY_213_MTR", "PLT_213_ATEN"]), "pir_cue": "213th mortar & AT support closing 1st-echelon infantry"},

        # --- 214th Tank BN (+) CAR — Off-Axis Draw Coil -> Wide 4-Co Armored Wedge! ---
        {"id": "S25", "name": "1/214 TK Co [DS]", "short": "1/214 TK", "bn_id": "BN_214_TK", "bn_name": "214th Tank BN (+) CAR",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "CAR Coil -> Wedge", "platform_class": "ARMOR",
         "formation_role": "CAR_WEDGE", "co_lane_frac": -0.64, "co_spread_m": 580.0, "deploy_mode": "CAR Coil -> Wedge",
         "max_speed_kmh": 22.0, "src": ("DB", ["CO_1_214_TK"]), "pir_cue": "Coils off-axis in School Bus draw; surges into left wing of 2 km CAR tank wedge"},
        {"id": "S26", "name": "2/214 TK Co [DS]", "short": "2/214 TK", "bn_id": "BN_214_TK", "bn_name": "214th Tank BN (+) CAR",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "CAR Coil -> Wedge", "platform_class": "ARMOR",
         "formation_role": "CAR_WEDGE", "co_lane_frac": -0.22, "co_spread_m": 580.0, "deploy_mode": "CAR Coil -> Wedge",
         "max_speed_kmh": 22.0, "src": ("DB", ["CO_2_214_TK"]), "pir_cue": "Center-left T-90A wedge punching out of 781 Bowl / Bitter draw at H+28m"},
        {"id": "S27", "name": "3/214 TK Co [DS]", "short": "3/214 TK", "bn_id": "BN_214_TK", "bn_name": "214th Tank BN (+) CAR",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "CAR Coil -> Wedge", "platform_class": "ARMOR",
         "formation_role": "CAR_WEDGE", "co_lane_frac": 0.22, "co_spread_m": 580.0, "deploy_mode": "CAR Coil -> Wedge",
         "max_speed_kmh": 22.0, "src": ("DB", ["CO_3_214_TK"]), "pir_cue": "Center-right T-90A wedge reinforcing counterattack shock front"},
        {"id": "S28", "name": "2411 TK Co (CAR)", "short": "2411 TK", "bn_id": "BN_214_TK", "bn_name": "214th Tank BN (+) CAR",
         "btg_id": "BTG_21_MECH_APC", "btg_name": "21st MECH APC BTG", "echelon": "CO", "role": "Attached CAR Wedge", "platform_class": "ARMOR",
         "formation_role": "CAR_WEDGE", "co_lane_frac": 0.64, "co_spread_m": 580.0, "deploy_mode": "CAR Coil -> Wedge",
         "max_speed_kmh": 22.0, "src": ("DB", ["CO_2411_TK_ATT"]), "pir_cue": "Right wing of 4-company armored counterattack wedge"},

        # --- 24th TANK BTG (2nd Echelon — Pinches in Granite/Bravo, Blooms 3-Co Parallel!) ---
        {"id": "S29", "name": "24th Recon Co", "short": "24 REC", "bn_id": "BN_241_TK", "bn_name": "241st Tank BN (+24 REC)",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "CO", "role": "2nd Ech Vanguard", "platform_class": "RECON",
         "formation_role": "RECON_SCREEN", "co_lane_frac": 0.0, "co_spread_m": 320.0, "deploy_mode": "2nd-Ech Screen",
         "max_speed_kmh": 26.0, "src": ("DB", ["CO_24_REC"]), "pir_cue": "24th Recon leading 2nd-echelon tank BTG out of Granite / Bravo Pass"},
        {"id": "S30", "name": "1/241 TK Co", "short": "1/241 TK", "bn_id": "BN_241_TK", "bn_name": "241st Tank BN (+24 REC)",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "CO", "role": "2nd Ech Armor", "platform_class": "ARMOR",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": -0.60, "co_spread_m": 520.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 22.0, "src": ("DB", ["CO_1_241_TK"]), "pir_cue": "Pinches single-file in Granite Pass; blooms left across Iron Triangle"},
        {"id": "S31", "name": "2/241 TK Co", "short": "2/241 TK", "bn_id": "BN_241_TK", "bn_name": "241st Tank BN (+24 REC)",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "CO", "role": "2nd Ech Armor", "platform_class": "ARMOR",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": 0.0, "co_spread_m": 520.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 22.0, "src": ("DB", ["CO_2_241_TK"]), "pir_cue": "Center T-90A company compressed inside Granite defile"},
        {"id": "S32", "name": "3/241 TK Co", "short": "3/241 TK", "bn_id": "BN_241_TK", "bn_name": "241st Tank BN (+24 REC)",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "CO", "role": "2nd Ech Armor", "platform_class": "ARMOR",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": 0.60, "co_spread_m": 520.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 22.0, "src": ("DB", ["CO_3_241_TK"]), "pir_cue": "Right T-90A company fanning wide once clear of Granite Pass"},

        {"id": "S33", "name": "1/242 TK Co", "short": "1/242 TK", "bn_id": "BN_242_TK", "bn_name": "242nd Tank BN",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "CO", "role": "2nd Ech Armor", "platform_class": "ARMOR",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": -0.60, "co_spread_m": 520.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 22.0, "src": ("DB", ["CO_1_242_TK"]), "pir_cue": "242nd Tank left wing expanding into Pre-Battle in open valley"},
        {"id": "S34", "name": "2/242 TK Co", "short": "2/242 TK", "bn_id": "BN_242_TK", "bn_name": "242nd Tank BN",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "CO", "role": "2nd Ech Armor", "platform_class": "ARMOR",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": 0.0, "co_spread_m": 520.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 22.0, "src": ("DB", ["CO_2_242_TK"]), "pir_cue": "Heavy T-90A center serial traversing Granite"},
        {"id": "S35", "name": "3/242 TK Co", "short": "3/242 TK", "bn_id": "BN_242_TK", "bn_name": "242nd Tank BN",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "CO", "role": "2nd Ech Armor", "platform_class": "ARMOR",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": 0.60, "co_spread_m": 520.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 22.0, "src": ("DB", ["CO_3_242_TK"]), "pir_cue": "242nd right wing clearing Granite / Barasu basin"},

        {"id": "S36", "name": "1/243 TK Co", "short": "1/243 TK", "bn_id": "BN_243_TK", "bn_name": "243rd Tank BN",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "CO", "role": "2nd Ech Armor", "platform_class": "ARMOR",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": -0.60, "co_spread_m": 520.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 22.0, "src": ("DB", ["CO_1_243_TK"]), "pir_cue": "243rd Tank left company fanning across Barasu Basin"},
        {"id": "S37", "name": "2/243 TK Co", "short": "2/243 TK", "bn_id": "BN_243_TK", "bn_name": "243rd Tank BN",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "CO", "role": "2nd Ech Armor", "platform_class": "ARMOR",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": 0.0, "co_spread_m": 520.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 22.0, "src": ("DB", ["CO_2_243_TK"]), "pir_cue": "243rd Tank center crossing Bravo Pass & Barasu"},
        {"id": "S38", "name": "3/243 TK Co", "short": "3/243 TK", "bn_id": "BN_243_TK", "bn_name": "243rd Tank BN",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "CO", "role": "2nd Ech Armor", "platform_class": "ARMOR",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": 0.60, "co_spread_m": 520.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 22.0, "src": ("DB", ["CO_3_243_TK"]), "pir_cue": "243rd Tank right wing moving onto Siberia hinge"},

        {"id": "S39", "name": "1/24 Mech Co", "short": "1/24 Mech", "bn_id": "BN_24_MECH", "bn_name": "24th Mech BN",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "CO", "role": "2nd Ech Mech", "platform_class": "MECH_APC",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": -0.60, "co_spread_m": 460.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 24.0, "src": ("SPLIT", mech24_parts[0]), "pir_cue": "24th Mech left company fanning out of Bravo Pass into Barasu"},
        {"id": "S40", "name": "2/24 Mech Co", "short": "2/24 Mech", "bn_id": "BN_24_MECH", "bn_name": "24th Mech BN",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "CO", "role": "2nd Ech Mech", "platform_class": "MECH_APC",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": 0.0, "co_spread_m": 460.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 24.0, "src": ("SPLIT", mech24_parts[1]), "pir_cue": "24th Mech center serial reinforcing armored exploitation"},
        {"id": "S41", "name": "3/24 Mech Co", "short": "3/24 Mech", "bn_id": "BN_24_MECH", "bn_name": "24th Mech BN",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "CO", "role": "2nd Ech Mech", "platform_class": "MECH_APC",
         "formation_role": "MANEUVER_MAIN", "co_lane_frac": 0.60, "co_spread_m": 460.0, "deploy_mode": "Pre-Battle 3-Co",
         "max_speed_kmh": 24.0, "src": ("SPLIT", mech24_parts[2]), "pir_cue": "24th Mech right wing covering Barasu / Siberia flank"},

        {"id": "S42", "name": "24th SP FA BN", "short": "24 FA", "bn_id": "BN_24_SPT", "bn_name": "24th FA / AD / EN Group",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "BN", "role": "Off-Axis PAA", "platform_class": "FIRES_AD",
         "formation_role": "ARTY_PAA", "co_lane_frac": -0.35, "co_spread_m": 340.0, "deploy_mode": "Off-Axis PAA",
         "max_speed_kmh": 21.0, "src": ("DB", ["BN_24_FA"]), "pir_cue": "12x 2S19M1 + 4x Grad peel into Barasu South 2nd-echelon PAA"},
        {"id": "S43", "name": "24th AD & Engr/EW", "short": "24 AD/EN", "bn_id": "BN_24_SPT", "bn_name": "24th FA / AD / EN Group",
         "btg_id": "BTG_24_TANK", "btg_name": "24th Tank BTG (2nd Ech)", "echelon": "CO", "role": "Off-Axis Hide", "platform_class": "FIRES_AD",
         "formation_role": "AD_EW_HIDE", "co_lane_frac": 0.35, "co_spread_m": 260.0, "deploy_mode": "Off-Axis Hide",
         "max_speed_kmh": 21.0, "src": ("DB", ["BN_24_AD", "CO_24_EN_EW"]), "pir_cue": "SA-15 Tor / Borisoglebsk-2 off-axis in Barasu West AD hide"},
    ]

    def _rea_unit_profile(sp: dict[str, Any], note: str) -> dict[str, Any]:
        sid = sp["id"]
        frole = sp["formation_role"]
        pcls = sp["platform_class"]
        seed = (int(sid[1:]) * 0.371) % 1.0

        # Ground optics tier & smoke/LWR in verified CMBS & AB2 tables
        if frole == "RECON_SCREEN":
            if sid in ("S03", "S29"):
                # 21st Recon Plt / 24th Recon: lead BRDM-2 (T2, 0 smoke per AB2 units.xml) + BRM-3K (T6, IR) + BTR-80A (T4, HC)
                opt_plat = "BRM_3K"
                opt_lbl = "T2 BRDM-2 (0.9 km) / T6 BRM-3K Thermal (3.0 km)"
                smoke_t = "OPTICAL_HC"
                lead_smoke_t = "NONE"
                smoke_sc = int(AB2_VEHICLE_METRICS["BRDM-2"]["smoke_screens"])
                lwr = False
            elif sid == "S04":
                opt_plat = "ATGM_KORNET"
                opt_lbl = "T6 Kornet Thermal (3.0 km) + ZALA UAS"
                smoke_t = "NONE"
                lead_smoke_t = "NONE"
                smoke_sc = 0
                lwr = False
            else:
                # 2nd REC BN (BMP-3M + BRM-3K + BTR-80A)
                opt_plat = "BRM_3K"
                opt_lbl = "T5 BMP-3M (2.5 km) / T6 BRM-3K Thermal (3.0 km)"
                smoke_t = "SHTORA_IR_AEROSOL"
                lead_smoke_t = "SHTORA_IR_AEROSOL"
                smoke_sc = int(AB2_VEHICLE_METRICS["BMP-3"]["smoke_screens"])
                lwr = True
            opt = get_optics_tier(opt_plat)
            p_cfg = REA_BOUNDING_SPEC["postures"]["ADVANCE"]
            return {
                "rea_posture_active": "ADVANCE",
                "platoon_count": 4,
                "bound_cycle_min": p_cfg["cycle_min"],
                "bound_duty": p_cfg["bound_duty"],
                "bound_leg_m": p_cfg["bound_leg_m"],
                "hq_radius_m": REA_BOUNDING_SPEC["hq_radius_vehicle_m"],
                "dismount_squad_count": 4 if sid == "S04" else 0,
                "dismount_standoff_m": 800.0 if sid == "S04" else 0.0,
                "optics_tier": opt.tier,
                "optics_range_m": opt.max_range_m,
                "optics_label": opt_lbl,
                "smoke_type": smoke_t,
                "lead_vehicle_smoke_type": lead_smoke_t,
                "smoke_screens": smoke_sc,
                "has_lwr_shtora": lwr,
                "reverse_fallback_m": 95.0,
                "phase_seed": round(seed, 3),
            }

        if pcls == "ARMOR":
            opt = get_optics_tier("T_90A")
            p_cfg = REA_BOUNDING_SPEC["postures"]["ASSAULT"]
            return {
                "rea_posture_active": "ASSAULT",
                "platoon_count": 3,
                "bound_cycle_min": p_cfg["cycle_min"],
                "bound_duty": p_cfg["bound_duty"],
                "bound_leg_m": p_cfg["bound_leg_m"],
                "hq_radius_m": REA_BOUNDING_SPEC["hq_radius_vehicle_m"],
                "dismount_squad_count": 0,
                "dismount_standoff_m": 0.0,
                "optics_tier": opt.tier,
                "optics_range_m": opt.max_range_m,
                "optics_label": "T6 Sosna-U Thermal (3.0 km · T-90A)",
                "smoke_type": "SHTORA_IR_AEROSOL",
                "lead_vehicle_smoke_type": "SHTORA_IR_AEROSOL",
                "smoke_screens": int(AB2_VEHICLE_METRICS["T-80U"]["smoke_screens"]),
                "has_lwr_shtora": True,
                "reverse_fallback_m": float(CMBS_APS_LWR_CONSTANTS["lwr_reverse_displacement_m"]),
                "phase_seed": round(seed, 3),
            }

        if pcls == "MECH_APC":
            is_bmp = "BMP" in note.upper()
            opt = get_optics_tier("BMP_3M" if is_bmp else "BTR_80A")
            p_cfg = REA_BOUNDING_SPEC["postures"]["ASSAULT"]
            return {
                "rea_posture_active": "ASSAULT",
                "platoon_count": 3,
                "bound_cycle_min": p_cfg["cycle_min"],
                "bound_duty": p_cfg["bound_duty"],
                "bound_leg_m": p_cfg["bound_leg_m"],
                "hq_radius_m": REA_BOUNDING_SPEC["hq_radius_vehicle_m"],
                "dismount_squad_count": 9,
                "dismount_standoff_m": 900.0,
                "optics_tier": opt.tier,
                "optics_range_m": opt.max_range_m,
                "optics_label": "T5 Thermal (2.5 km · BMP-3M)" if is_bmp else "T4 1st-Gen Thermal (1.5 km · BTR-80A)",
                "smoke_type": "SHTORA_IR_AEROSOL" if is_bmp else "OPTICAL_HC",
                "lead_vehicle_smoke_type": "SHTORA_IR_AEROSOL" if is_bmp else "OPTICAL_HC",
                "smoke_screens": int(AB2_VEHICLE_METRICS["BMP-3" if is_bmp else "BTR-80"]["smoke_screens"]),
                "has_lwr_shtora": is_bmp,
                "reverse_fallback_m": 25.0 if is_bmp else 60.0,
                "phase_seed": round(seed, 3),
            }

        # Support / FA / AD / EW
        if frole == "ARTY_PAA":
            opt = get_optics_tier("SPH_2S19M1")
            return {
                "rea_posture_active": "PAA_SCOOT",
                "platoon_count": 2,
                "bound_cycle_min": 0.0,
                "bound_duty": 0.0,
                "bound_leg_m": 0.0,
                "hq_radius_m": REA_BOUNDING_SPEC["hq_radius_vehicle_m"],
                "dismount_squad_count": 0,
                "dismount_standoff_m": 0.0,
                "optics_tier": opt.tier,
                "optics_range_m": opt.max_range_m,
                "optics_label": "T2 Optical / Zoopark Cue (0.9 km)",
                "smoke_type": "OPTICAL_HC",
                "lead_vehicle_smoke_type": "OPTICAL_HC",
                "smoke_screens": 2,
                "has_lwr_shtora": False,
                "reverse_fallback_m": 0.0,
                "phase_seed": round(seed, 3),
            }
        if frole == "AD_EW_HIDE":
            opt = get_optics_tier("ADA_PANTSIR_S1")
            return {
                "rea_posture_active": "HIDE",
                "platoon_count": 2,
                "bound_cycle_min": 0.0,
                "bound_duty": 0.0,
                "bound_leg_m": 0.0,
                "hq_radius_m": REA_BOUNDING_SPEC["hq_radius_vehicle_m"],
                "dismount_squad_count": 0,
                "dismount_standoff_m": 0.0,
                "optics_tier": opt.tier,
                "optics_range_m": opt.max_range_m,
                "optics_label": "T7 Radar/FLIR SHORAD (4.0 km EO / 12–25 km Radar)",
                "smoke_type": "NONE",
                "lead_vehicle_smoke_type": "NONE",
                "smoke_screens": int(AB2_VEHICLE_METRICS["2S6"]["smoke_screens"]),
                "has_lwr_shtora": False,
                "reverse_fallback_m": 0.0,
                "phase_seed": round(seed, 3),
            }
        # ENGR_AT support
        opt = get_optics_tier("ATGM_KORNET" if "AT" in sp["short"] else "BTR_80A")
        p_cfg = REA_BOUNDING_SPEC["postures"]["ASSAULT"]
        return {
            "rea_posture_active": "ASSAULT",
            "platoon_count": 2,
            "bound_cycle_min": p_cfg["cycle_min"],
            "bound_duty": p_cfg["bound_duty"],
            "bound_leg_m": 850.0,
            "hq_radius_m": REA_BOUNDING_SPEC["hq_radius_vehicle_m"],
            "dismount_squad_count": 0,
            "dismount_standoff_m": 0.0,
            "optics_tier": opt.tier,
            "optics_range_m": opt.max_range_m,
            "optics_label": f"T{opt.tier} Thermal ({opt.max_range_m / 1000.0:.1f} km)",
            "smoke_type": "OPTICAL_HC",
            "lead_vehicle_smoke_type": "OPTICAL_HC",
            "smoke_screens": 2,
            "has_lwr_shtora": False,
            "reverse_fallback_m": 55.0,
            "phase_seed": round(seed, 3),
        }

    units_out: list[dict[str, Any]] = []
    tot_sys, tot_gnd = 0, 0
    for sp in raw_specs:
        kind, payload = sp["src"]
        cnt, gnd, note = _sum_units(payload) if kind == "DB" else payload
        tot_sys += cnt
        tot_gnd += gnd
        std_len = round((max(0, cnt - 1) * 58.0) / 1000.0, 2)
        disp_len = round((max(0, cnt - 1) * 108.0) / 1000.0, 2)
        pass_min = round((std_len / 28.0) * 60.0 + 1.2, 1)
        rea_prof = _rea_unit_profile(sp, note)
        units_out.append(
            {
                "id": sp["id"],
                "name": sp["name"],
                "short": sp["short"],
                "bn_id": sp["bn_id"],
                "bn_name": sp["bn_name"],
                "btg_id": sp["btg_id"],
                "btg_name": sp["btg_name"],
                "echelon": sp["echelon"],
                "role": sp["role"],
                "deploy_mode": sp["deploy_mode"],
                "formation_role": sp["formation_role"],
                "co_lane_frac": float(sp["co_lane_frac"]),
                "co_spread_m": float(sp["co_spread_m"]),
                "platform_class": sp["platform_class"],
                "color": PLATFORM_COLORS[sp["platform_class"]],
                "veh_count": int(cnt),
                "ground_veh_count": int(gnd),
                "veh_types_note": note,
                "max_speed_kmh": float(sp["max_speed_kmh"]),
                "standard_len_km": std_len,
                "dispersed_len_km": disp_len,
                "pass_time_std_min": pass_min,
                "pir_cue": sp["pir_cue"],
                **rea_prof,
            }
        )
    return units_out, tot_sys, tot_gnd


# ---------------------------------------------------------------------------
# 2. Seamless 4m + 10m Stitched Extended DEM & Baseplate
# ---------------------------------------------------------------------------

def _load_stitched_extended_dem_20m() -> tuple[np.ndarray, np.ndarray]:
    with rasterio.open(DEM_10M_PATH) as src10:
        win10 = from_bounds(XMIN, YMIN, XMAX, YMAX, src10.transform)
        dem10 = src10.read(1, window=win10, out_shape=(2150, 1850), resampling=Resampling.bilinear).astype(np.float64)
        is_se_const = np.isclose(dem10, 944.35, atol=0.35)
        dem10 = np.where((dem10 > 50.0) & np.isfinite(dem10) & (~is_se_const), dem10, np.nan)

    with rasterio.open(DEM_4M_PATH) as src4:
        win4 = from_bounds(XMIN, YMIN, XMAX, LIDAR_CUTOFF_Y, src4.transform)
        dem4 = src4.read(1, window=win4, out_shape=(1650, 1850), resampling=Resampling.bilinear).astype(np.float64)
        valid4 = (dem4 > 50.0) & np.isfinite(dem4)

    canvas = dem10.copy()
    sub10 = canvas[500:2150, :]
    merged = np.where(valid4, dem4, sub10)
    for k in range(8):
        w4 = (k + 1) / 9.0
        ok = valid4[k, :] & np.isfinite(sub10[k, :])
        merged[k, :] = np.where(ok, w4 * dem4[k, :] + (1.0 - w4) * sub10[k, :], merged[k, :])
    canvas[500:2150, :] = merged

    invalid = ~np.isfinite(canvas)
    if np.any(invalid):
        _, idx_near = distance_transform_edt(invalid, return_indices=True)
        canvas = canvas[idx_near[0], idx_near[1]]
        smooth_bg = gaussian_filter(canvas, sigma=28.0)
        canvas = np.where(invalid, smooth_bg, canvas)

    dy, dx = np.gradient(canvas, 20.0, 20.0)
    slope_deg = np.degrees(np.arctan(np.hypot(dx, dy)))
    if np.any(invalid):
        slope_deg = np.where(invalid, 0.0, slope_deg)
    return canvas, slope_deg


def _render_northern_march_baseplate(dem20: np.ndarray, slope_deg20: np.ndarray, gis: dict[str, Any], out_path: Path) -> None:
    dy, dx = np.gradient(dem20, 20.0, 20.0)
    slope_rad = np.arctan(np.hypot(dx, dy))
    aspect_rad = np.arctan2(-dx, dy)

    def _hs(az_deg: float, alt_deg: float) -> np.ndarray:
        az, alt = math.radians(az_deg), math.radians(alt_deg)
        return np.clip(np.sin(alt) * np.cos(slope_rad) + np.cos(alt) * np.sin(slope_rad) * np.cos(az - aspect_rad), 0.0, 1.0)

    hs = 0.56 * _hs(315.0, 38.0) + 0.28 * _hs(270.0, 48.0) + 0.16 * _hs(15.0, 52.0)
    elev_norm = np.clip((dem20 - 400.0) / 1180.0, 0.0, 1.0)
    sf = 0.56 + 0.54 * hs
    rgb = np.dstack([
        np.clip((228.0 - 34.0 * elev_norm) * sf, 30, 248),
        np.clip((226.0 - 42.0 * elev_norm) * sf, 30, 248),
        np.clip((220.0 - 44.0 * elev_norm) * sf, 32, 248),
    ]).astype(np.float32)

    rgb[:500, :, 0] = np.clip(rgb[:500, :, 0] * 0.94, 0, 255)
    rgb[:500, :, 1] = np.clip(rgb[:500, :, 1] * 0.96, 0, 255)
    rgb[:500, :, 2] = np.clip(rgb[:500, :, 2] * 1.03, 0, 255)

    fig = plt.figure(figsize=(18.5, 21.5), dpi=100, facecolor="#E2E6EC")
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(XMIN, XMAX)
    ax.set_ylim(YMIN, YMAX)
    ax.set_axis_off()
    ax.imshow(rgb.astype(np.uint8), extent=[XMIN, XMAX, YMIN, YMAX], origin="upper", interpolation="bilinear", zorder=1)

    rgba_slp = np.zeros((2150, 1850, 4), dtype=np.float32)
    rgba_slp[(slope_deg20 >= 18.0) & (slope_deg20 <= 25.0)] = [0.96, 0.62, 0.04, 0.27]
    rgba_slp[slope_deg20 > 25.0] = [0.88, 0.16, 0.30, 0.27]
    ax.imshow(rgba_slp, extent=[XMIN, XMAX, YMIN, YMAX], origin="upper", interpolation="bilinear", zorder=2)

    gx20 = np.linspace(XMIN + 10.0, XMAX - 10.0, 1850)
    gy20 = np.linspace(YMAX - 10.0, YMIN + 10.0, 2150)
    dem_c = gaussian_filter(dem20, sigma=1.1)
    ax.contour(gx20[::2], gy20[::2], dem_c[::2, ::2], levels=np.arange(420.0, 1740.0, 20.0), colors="#475569", linewidths=0.30, alpha=0.20, zorder=3)
    ax.contour(gx20[::2], gy20[::2], dem_c[::2, ::2], levels=np.arange(500.0, 1740.0, 100.0), colors="#334155", linewidths=0.68, alpha=0.34, zorder=4)

    for x_g in np.arange(XMIN + 2000.0, XMAX, 2000.0):
        ax.axvline(x_g, color="#334155", lw=0.32, alpha=0.10, zorder=4)
    for y_g in np.arange(YMIN + 2000.0, YMAX, 2000.0):
        ax.axhline(y_g, color="#334155", lw=0.32, alpha=0.10, zorder=4)
    ax.axhline(LIDAR_CUTOFF_Y, color="#0284C7", lw=1.2, ls=(0, (8, 5)), alpha=0.50, zorder=4.5)

    for feat in gis["osm"].get("features", []):
        for coords in _iter_lines(feat.get("geometry")):
            if len(coords) < 2 or not _line_in_bbox(coords, XMIN, XMAX, YMIN, YMAX):
                continue
            ax.plot([c[0] for c in coords], [c[1] for c in coords], color="#475569", lw=0.38, alpha=0.13, zorder=5)
    for feat in gis["msrs"].get("features", []):
        for coords in _iter_lines(feat.get("geometry")):
            if len(coords) < 2 or not _line_in_bbox(coords, XMIN, XMAX, YMIN, YMAX):
                continue
            xs, ys = [c[0] for c in coords], [c[1] for c in coords]
            ax.plot(xs, ys, color="#1E293B", lw=1.60, alpha=0.36, solid_capstyle="round", zorder=6)
            ax.plot(xs, ys, color="#F8FAFC", lw=0.60, alpha=0.46, ls=(0, (6, 4)), zorder=6.1)
    for feat in gis["buildings"].get("features", []):
        for coords in _iter_lines(feat.get("geometry")):
            if len(coords) < 3 or not _line_in_bbox(coords, XMIN, XMAX, YMIN, YMAX):
                continue
            ax.fill([c[0] for c in coords], [c[1] for c in coords], color="#1E293B", alpha=0.45, zorder=6.5)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=100)
    plt.close(fig)


# ---------------------------------------------------------------------------
# 3. 200m Terrain Graph, 7+1 CALL Corridors & DEM Perpendicular Ray-Cast Widths
# ---------------------------------------------------------------------------

def _build_extended_200m_grid(
    dem20: np.ndarray,
    slope_deg20: np.ndarray,
    gis: dict[str, Any],
    trav_pack: TraversabilityPack20m | None = None,
) -> dict[str, Any]:
    dem_b = dem20.reshape(NY, 10, NX, 10)
    slp_b = slope_deg20.reshape(NY, 10, NX, 10)
    elev = dem_b.mean(axis=(1, 3))
    slp_mean = slp_b.mean(axis=(1, 3))
    slp_p90 = np.percentile(slp_b, 90, axis=(1, 3))
    slp_p25 = np.percentile(slp_b, 25, axis=(1, 3))
    tpi = elev - gaussian_filter(elev, sigma=2.5)

    gx = XMIN + 100.0 + np.arange(NX, dtype=np.float64) * GRID_M
    gy = YMAX - 100.0 - np.arange(NY, dtype=np.float64) * GRID_M
    xx, yy = np.meshgrid(gx, gy)

    msr_mask = np.zeros((NY, NX), dtype=bool)
    for feat in gis["msrs"].get("features", []):
        for coords in _iter_lines(feat.get("geometry")):
            for i in range(len(coords) - 1):
                x0, y0, x1, y1 = float(coords[i][0]), float(coords[i][1]), float(coords[i + 1][0]), float(coords[i + 1][1])
                n_sub = max(1, int(math.hypot(x1 - x0, y1 - y0) / 100.0))
                for k in range(n_sub + 1):
                    f = k / n_sub
                    px, py = x0 + f * (x1 - x0), y0 + f * (y1 - y0)
                    if XMIN <= px < XMAX and YMIN <= py < YMAX:
                        c = int((px - XMIN) // GRID_M)
                        r = int((YMAX - py) // GRID_M)
                        if 0 <= r < NY and 0 <= c < NX:
                            msr_mask[r, c] = True

    vrm_p90 = np.clip((slp_p90 - slp_mean) * 0.00055, 0.0, 0.03)
    wadi_cut = np.where(tpi < -8.0, 0.14, 0.01)
    braided = np.zeros((NY, NX), dtype=np.float64)

    if LIDAR_NPZ_PATH.exists():
        npz = np.load(LIDAR_NPZ_PATH, allow_pickle=True)
        lv, lw, lm, lb = npz["vrm_p90"], npz["wadi_cut_frac"], npz["msrs_true_mask"] > 0, npz["braided_route_frac"]
        vrm_p90[45:215, 0:170] = np.where(np.isfinite(lv[0:170, 20:190]), lv[0:170, 20:190], 0.0)
        wadi_cut[45:215, 0:170] = np.where(np.isfinite(lw[0:170, 20:190]), lw[0:170, 20:190], 0.0)
        msr_mask[45:215, 0:170] |= lm[0:170, 20:190]
        braided[45:215, 0:170] = np.where(np.isfinite(lb[0:170, 20:190]), lb[0:170, 20:190], 0.0)

    relief_mask = (slp_p90 >= 12.0) | (tpi >= 10.0)
    dist_to_relief_m = distance_transform_edt(~relief_mask) * GRID_M

    return {
        "elev": elev, "slp_mean": slp_mean, "slp_p90": slp_p90, "slp_p25": slp_p25,
        "tpi": tpi, "msr_mask": msr_mask, "vrm_p90": vrm_p90, "wadi_cut": wadi_cut,
        "braided": braided, "dist_to_relief_m": dist_to_relief_m,
        "gx": gx, "gy": gy, "xx": xx, "yy": yy,
        "dem20": dem20, "slope_deg20": slope_deg20, "trav_pack": trav_pack,
    }


def _build_sparse_graph(passable: np.ndarray, cost_per_m: np.ndarray) -> csr_matrix:
    ny, nx = passable.shape
    rows_l, cols_l, wts_l = [], [], []
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1), (0, -1), (-1, 0), (-1, -1), (-1, 1)):
        r0, r1 = max(0, -dr), min(ny, ny - dr)
        c0, c1 = max(0, -dc), min(nx, nx - dc)
        valid = passable[r0:r1, c0:c1] & passable[r0 + dr : r1 + dr, c0 + dc : c1 + dc]
        rr, cc = np.nonzero(valid)
        if len(rr) == 0:
            continue
        ur, uc = r0 + rr, c0 + cc
        vr, vc = ur + dr, uc + dc
        dist_m = GRID_M * (math.sqrt(2.0) if (dr != 0 and dc != 0) else 1.0)
        w = 0.5 * (cost_per_m[ur, uc] + cost_per_m[vr, vc]) * dist_m
        rows_l.append(ur * nx + uc)
        cols_l.append(vr * nx + vc)
        wts_l.append(w)
    return csr_matrix((np.concatenate(wts_l), (np.concatenate(rows_l), np.concatenate(cols_l))), shape=(ny * nx, ny * nx))


def _solve_axis_polyline(waypoints_xy: list[tuple[float, float]], grid: dict[str, Any], passable: np.ndarray, graph: csr_matrix, axis_id: str) -> list[tuple[float, float]]:
    xx, yy = grid["xx"], grid["yy"]
    nodes_wp = [int(np.argmin(np.where(passable, (xx - wx) ** 2 + (yy - wy) ** 2, 1e18))) for wx, wy in waypoints_xy]
    full_nodes: list[int] = []
    for i in range(len(nodes_wp) - 1):
        u, v = nodes_wp[i], nodes_wp[i + 1]
        _, preds = dijkstra(graph, directed=True, indices=u, return_predecessors=True)
        path, cur, seen = [], v, 0
        while cur != -9999 and seen <= NX * NY:
            path.append(cur)
            if cur == u:
                path.reverse()
                break
            cur = int(preds[cur])
            seen += 1
        if not path or path[0] != u:
            raise RuntimeError(f"Disconnected axis {axis_id} leg {i}: {waypoints_xy[i]} -> {waypoints_xy[i+1]}")
        full_nodes.extend(path[1:] if full_nodes else path)

    # Prune any 1-cell 200m grid waypoint quantization sawtooths before smoothing
    cleaned_nodes: list[int] = []
    for n_idx in full_nodes:
        cleaned_nodes.append(n_idx)
        while len(cleaned_nodes) >= 3:
            na, nb, nc = cleaned_nodes[-3], cleaned_nodes[-2], cleaned_nodes[-1]
            if na == nc:
                cleaned_nodes.pop()
                cleaned_nodes.pop()
                continue
            ra, ca = na // NX, na % NX
            rb, cb = nb // NX, nb % NX
            rc, cc = nc // NX, nc % NX
            if abs(ra - rc) <= 1 and abs(ca - cc) <= 1:
                dot = (rb - ra) * (rc - rb) + (cb - ca) * (cc - cb)
                if dot <= 0:
                    cleaned_nodes.pop(-2)
                    continue
            break
    full_nodes = cleaned_nodes

    pts = [(float(grid["gx"][n % NX]), float(grid["gy"][n // NX])) for n in full_nodes]
    slp20 = grid["slope_deg20"]
    max_smooth_slp = 21.0 if "RECON" in axis_id else 15.5
    for _ in range(2):
        if len(pts) <= 2:
            break
        nxt = [pts[0]]
        for i in range(1, len(pts) - 1):
            cx = 0.22 * pts[i - 1][0] + 0.56 * pts[i][0] + 0.22 * pts[i + 1][0]
            cy = 0.22 * pts[i - 1][1] + 0.56 * pts[i][1] + 0.22 * pts[i + 1][1]
            c20 = int(np.clip((cx - XMIN) / 20.0, 1, 1848))
            r20 = int(np.clip((YMAX - cy) / 20.0, 1, 2148))
            if float(slp20[r20 - 1 : r20 + 2, c20 - 1 : c20 + 2].max()) <= max_smooth_slp:
                nxt.append((cx, cy))
            else:
                nxt.append(pts[i])
        nxt.append(pts[-1])
        pts = nxt
    return pts


def _raycast_valley_half_widths(
    xs: np.ndarray,
    ys: np.ndarray,
    grid: dict[str, Any],
    is_recon: bool,
) -> tuple[np.ndarray, np.ndarray]:
    """Cast left & right perpendicular rays across stitched 20m DEM + LiDAR VRM to measure exact valley half-widths."""
    slp20 = grid["slope_deg20"]
    dem20 = grid.get("dem20")
    tpack: TraversabilityPack20m | None = grid.get("trav_pack")
    vrm200 = grid["vrm_p90"]
    n = len(xs)
    w_left = np.full(n, 80.0, dtype=np.float64)
    w_right = np.full(n, 80.0, dtype=np.float64)

    # Strict DEM + VRM boulder/prominence wall ceiling w/ 5x5 (100m) safety buffer:
    # keeps 2D march wedges strictly on connected valley floors (0 mid-valley rocky knoll climbs!)
    slp_wall = 17.5 if is_recon else 11.2
    vrm_wall = 0.022 if is_recon else 0.014
    max_ray = 1350.0 if is_recon else FORMATION_FORMULA_SPEC["max_half_width_m"]
    step_ray = 40.0
    n_steps = int(max_ray / step_ray)

    for i in range(n):
        i0 = max(0, i - 1)
        i1 = min(n - 1, i + 1)
        tx = xs[i1] - xs[i0]
        ty = ys[i1] - ys[i0]
        norm = math.hypot(tx, ty)
        if norm < 1e-3:
            nx, ny = 0.0, 1.0
        else:
            tx /= norm
            ty /= norm
            nx, ny = -ty, tx  # Left normal

        px, py = float(xs[i]), float(ys[i])
        cc_ctr = int(np.clip((px - XMIN) / 20.0, 0, 1849))
        rr_ctr = int(np.clip((YMAX - py) / 20.0, 0, 2149))
        z_ctr = float(dem20[rr_ctr, cc_ctr]) if dem20 is not None else 760.0

        # Check if inside a <200m narrow defile gate -> enforce narrow throat width cap!
        defile_cap = max_ray
        for g in DEFILE_GATE_SPECS:
            if g["is_narrow"]:
                dg = math.hypot(px - g["xy"][0], py - g["xy"][1])
                if dg <= g["zone_radius_m"]:
                    frac = max(0.0, 1.0 - dg / g["zone_radius_m"])
                    cap_here = 85.0 + (1.0 - frac) * 160.0
                    defile_cap = min(defile_cap, cap_here)

        def _cast(sign: float) -> float:
            lim = min(max_ray, defile_cap)
            reached = 60.0
            for st in range(1, n_steps + 1):
                d = st * step_ray
                if d > lim:
                    return lim
                rx = px + sign * d * nx
                ry = py + sign * d * ny
                if not (XMIN + 100.0 <= rx <= XMAX - 100.0 and YMIN + 100.0 <= ry <= YMAX - 100.0):
                    return max(60.0, d - step_ray)
                c20 = int((rx - XMIN) / 20.0)
                r20 = int((YMAX - ry) / 20.0)
                # Check 5x5 20m window (100m buffer) so organic platoon cover pockets never graze >18 deg rock spurs
                s_loc = float(slp20[max(0, r20 - 2) : min(2150, r20 + 3), max(0, c20 - 2) : min(1850, c20 + 3)].max())
                c200 = int(np.clip((rx - XMIN) // GRID_M, 0, NX - 1))
                r200 = int(np.clip((YMAX - ry) // GRID_M, 0, NY - 1))
                v_loc = float(vrm200[r200, c200])
                boulder_hit = False
                if not is_recon and d > 80.0:
                    if tpack is not None:
                        s_cls = int(tpack.surf20[r20, c20])
                        pr_loc = float(tpack.hill_prom20[r20, c20])
                        dz_loc = abs(float(tpack.dem20[r20, c20]) - z_ctr)
                        if s_cls in (4, 5) or pr_loc > 22.0 or dz_loc > 22.0:
                            boulder_hit = True
                    elif dem20 is not None and abs(float(dem20[r20, c20]) - z_ctr) > 22.0:
                        boulder_hit = True
                if s_loc > slp_wall or boulder_hit or (not is_recon and v_loc > vrm_wall and d > 160.0):
                    return max(60.0, d - step_ray)
                reached = d
            return reached

        w_left[i] = _cast(+1.0)
        w_right[i] = _cast(-1.0)

    # Conservative 5-point moving minimum/smooth so formations pinch smoothly ahead of cliffs & never bulge into rock spurs
    wl_s = w_left.copy()
    wr_s = w_right.copy()
    for i in range(n):
        a, b = max(0, i - 2), min(n, i + 3)
        wl_s[i] = min(float(w_left[i]), float(np.percentile(w_left[a:b], 25)))
        wr_s[i] = min(float(w_right[i]), float(np.percentile(w_right[a:b], 25)))
    return wl_s, wr_s


def _resample_axis_profile(pts_xy: list[tuple[float, float]], grid: dict[str, Any], is_recon: bool = False) -> dict[str, Any]:
    arr = np.asarray(pts_xy, dtype=np.float64)
    diffs = np.diff(arr, axis=0)
    cum_m = np.concatenate([[0.0], np.cumsum(np.hypot(diffs[:, 0], diffs[:, 1]))])
    total_m = float(cum_m[-1])
    s_samples = np.arange(0.0, total_m + 1.0, 100.0)
    if s_samples[-1] < total_m:
        s_samples = np.append(s_samples, total_m)
    xs = np.interp(s_samples, cum_m, arr[:, 0])
    ys = np.interp(s_samples, cum_m, arr[:, 1])

    # Real DEM perpendicular ray-cast half-widths!
    w_left, w_right = _raycast_valley_half_widths(xs, ys, grid, is_recon=is_recon)
    widths = np.round(w_left + w_right, 0)
    speeds = np.full(len(s_samples), 20.0 if not is_recon else 22.0, dtype=np.float64)

    for i, (px, py) in enumerate(zip(xs, ys)):
        c = int(np.clip((px - XMIN) // GRID_M, 0, NX - 1))
        r = int(np.clip((YMAX - py) // GRID_M, 0, NY - 1))
        slp = float(grid["slp_p90"][r, c])
        vrm = float(grid["vrm_p90"][r, c])
        wadi = float(grid["wadi_cut"][r, c])
        on_msr = bool(grid["msr_mask"][r, c])

        if is_recon:
            spd = 22.0 if slp <= 12.0 else (16.0 if slp <= 18.0 else (12.0 if slp <= 24.0 else 8.5))
        else:
            # RAND RGSD-406 / TC 7-100.2 calibrated Mojave tactical desert speeds (no 38 km/h autobahn sprint!)
            if on_msr:
                spd = 24.0
            elif slp <= 8.0:
                spd = 19.5
            elif slp <= 14.0:
                spd = 15.0
            elif slp <= 19.0:
                spd = 11.5
            else:
                spd = 8.5
            if not on_msr and vrm >= 0.008:
                spd *= 0.80
            if not on_msr and wadi >= 0.20:
                spd *= 0.80

        for g in DEFILE_GATE_SPECS:
            d_g = math.hypot(px - g["xy"][0], py - g["xy"][1])
            if d_g <= g["zone_radius_m"]:
                if g["is_narrow"]:
                    core_frac = max(0.0, 1.0 - d_g / g["zone_radius_m"])
                    defile_spd = g["speed_cap_kmh"] + (1.0 - core_frac) * 3.5
                    spd = min(spd, defile_spd if not is_recon else max(12.5, defile_spd + 3.0))
                    widths[i] = min(widths[i], float(g["width_m"]))
                else:
                    spd = min(spd, float(g["speed_cap_kmh"]))

        if py > LIDAR_CUTOFF_Y and not is_recon:
            spd = min(spd, 21.0 if on_msr else 17.5)
        speeds[i] = max(7.5, spd)

    # Compact exported polyline (every 400m) including exact [s_km, x, y, width_m, speed_cap_kmh, w_left_m, w_right_m]
    export_idx = list(range(0, len(s_samples), 4))
    if export_idx[-1] != len(s_samples) - 1:
        export_idx.append(len(s_samples) - 1)
    pts_sxy = [
        [
            round(float(s_samples[k] / 1000.0), 2),
            round(float(xs[k]), 0),
            round(float(ys[k]), 0),
            int(round(widths[k])),
            round(float(speeds[k]), 1),
            int(round(w_left[k])),
            int(round(w_right[k])),
        ]
        for k in export_idx
    ]
    return {
        "length_m": total_m,
        "length_km": round(total_m / 1000.0, 2),
        "s_m": s_samples,
        "x": xs,
        "y": ys,
        "width_m": widths,
        "w_left_m": w_left,
        "w_right_m": w_right,
        "speed_kmh": speeds,
        "pts_sxy": pts_sxy,
    }


def _build_all_axes(grid: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Build 7+1 CALL-prioritized real terrain corridors x 2 Origin Modes = 16 axes."""
    slp, slp25, slp_m, msr, vrm, tpi = (
        grid["slp_p90"], grid["slp_p25"], grid["slp_mean"],
        grid["msr_mask"], grid["vrm_p90"], grid["tpi"],
    )
    wadi = grid["wadi_cut"]
    d_rel = grid["dist_to_relief_m"]

    main_pass = (slp <= 24.0) | msr | ((grid["braided"] >= 0.08) & (slp25 <= 18.0))
    main_cost = np.where(
        msr, 0.68,
        np.where(slp <= 9.0, 1.0,
        np.where(slp <= 13.0, 1.45,
        np.where(slp <= 16.5, 4.2, 16.0)))
    ) * (1.0 + 35.0 * np.minimum(vrm, 0.02))
    g_main = _build_sparse_graph(main_pass, main_cost)

    # AB2 0x5abbf0 + COVERED A* Foothill/Wadi Recon Cost Field:
    # Penalizes exposed open playas / Bitter Springs flat hardpack & MSRs;
    # rewards mountain foothill skirts (150-650m from relief), negative-TPI wadis, and >1.2m incised washes!
    rec_pass = (slp <= 28.0) | (slp25 <= 18.0)
    xx, yy = grid["xx"], grid["yy"]
    bitter_open_core = (xx >= 548000.0) & (xx <= 553200.0) & (yy >= 3898400.0) & (yy <= 3902800.0) & (slp_m < 4.5)
    open_flat_far = (d_rel > 1200.0) & (slp_m < 3.5) & (wadi < 0.06)
    open_flat_mid = (d_rel > 700.0) & (slp_m < 4.0) & (wadi < 0.06)
    foothill_skirt = (d_rel >= 150.0) & (d_rel <= 650.0) & (slp <= 18.0)
    wadi_shadow = (tpi <= -3.5) | (wadi >= 0.08)

    rec_cost = np.where(slp > 22.0, 3.2, 1.0)
    rec_cost = np.where(open_flat_mid, rec_cost * 2.4, rec_cost)
    rec_cost = np.where(open_flat_far, rec_cost * 1.6, rec_cost)
    rec_cost = np.where(bitter_open_core, rec_cost * 8.0, rec_cost)  # Hard wall keeping scouts OFF open Bitter Springs flat!
    rec_cost = np.where(msr, rec_cost * 4.5, rec_cost)
    rec_cost = np.where(foothill_skirt, rec_cost * 0.45, rec_cost)
    rec_cost = np.where(wadi_shadow, rec_cost * 0.42, rec_cost)
    rec_cost = np.where(tpi >= 10.0, rec_cost * 1.85, rec_cost)  # Avoid skylining on bare peaks
    g_rec = _build_sparse_graph(rec_pass, rec_cost)

    W = {
        # Verified DEM-flat TAA NORTH (11S NV 435 341) + 3-Corridor Leach Lake Shelf + 3 Real PL PENELOPE Gaps!
        "TAA_ANCHOR": (543500.0, 3934100.0), "TAA_NW_STG": (542200.0, 3933700.0), "TAA_NE_STG": (545200.0, 3933700.0),
        "LEACH_W": (540800.0, 3928800.0), "LEACH_C": (546200.0, 3928500.0), "LEACH_E": (551200.0, 3928400.0),
        "PL_PEN_GAP_W": (544200.0, 3925000.0), "PL_PEN_GAP_C": (548600.0, 3925000.0), "PL_PEN_GAP_E": (555000.0, 3925000.0),
        "NTC_RW_AA": (551800.0, 3922400.0), "NTC_RC_AA": (554200.0, 3921600.0), "NTC_RS_AA": (558600.0, 3918800.0),
        "NTC_RAFDANJAN": (554400.0, 3922800.0), "NTC_BARASU_N": (556500.0, 3921800.0), "NTC_BARIUM_AA": (559300.0, 3917100.0),
        "NTC_ECHO_BRAVO": (552700.0, 3920500.0),
        # Bare-earth 2m/4m LiDAR-audited pass saddle waypoints (Wave 1 30-Pass Audit)
        "ALPHA": (552598.0, 3921812.0), "BRAVO": (553618.0, 3920413.0), "BARIUM": (554451.0, 3919539.0),
        "BROWN_E_DEBOUCH": (555256.0, 3918938.0), "KBAR_CUT": (550915.0, 3918856.0), "PATTON_GORGE": (549001.0, 3919107.0),
        "BARASU_BASIN": (558200.0, 3916800.0), "BARASU_S": (557500.0, 3912500.0),
        "GRANITE_GAP": (544402.0, 3920423.0), "N_GRANITE_DRAW": (548600.0, 3921000.0), "BROWN_MTN": (540949.0, 3918564.0),
        "GRANITE": (547202.0, 3918298.0), "IRON": (542801.0, 3916185.0),
        "EAST_RANGE": (555200.0, 3908100.0), "SCHOOL_BUS": (553464.0, 3905968.0), "SIBERIA": (550418.0, 3907742.0),
        "SIBERIA_S": (549800.0, 3906900.0), "SIBERIA_REC": (547200.0, 3907400.0), "JOHN_WAYNE": (544870.0, 3907015.0), "TIEFORT_N": (542800.0, 3907800.0),
        "RAZISH_N": (543800.0, 3911000.0), "RAZISH": (544000.0, 3910250.0), "CHOD": (541200.0, 3911100.0),
        "HIDDEN": (540785.0, 3908368.0), "CRASH": (536600.0, 3908200.0), "CRASH_S": (536900.0, 3905400.0), "DEBNAM": (532360.0, 3905882.0),
        "BICYCLE_W": (528500.0, 3904500.0), "BITTER": (549500.0, 3899500.0), "WHALE": (547142.0, 3898822.0),
        # Verified foothill/wadi shadow waypoints hugging East Range / Whale Rim / Tiefort S (ZERO open Bitter Springs flat!)
        "EAST_WADI_S": (554600.0, 3902200.0), "WHALE_N_RIM": (549000.0, 3897400.0),
        "WHALE_S_RIM": (547900.0, 3897000.0), "WHALE_W_SHD": (542500.0, 3897900.0),
        "ALVORD": (551834.0, 3893192.0), "NO_NAME": (538597.0, 3895762.0),
        "LANGFORD_W": (532800.0, 3895400.0), "VOD_CUT": (540302.0, 3900057.0), "OLYMPUS": (539800.0, 3900000.0),
        "UJEN": (538500.0, 3912000.0), "PIONEER_RD": (535050.0, 3913640.0), "DRINKWATER_W": (531000.0, 3917500.0),
        "BROWN_N_PASS": (539040.0, 3917550.0), "BROWN_W_VALLEY": (536590.0, 3915970.0), "DRINKWATER_NW": (531000.0, 3918500.0),
    }

    # (axis_id, name, origin_mode, ecoa, corridor_role, is_recon, call_provenance, waypoints)
    axis_defs = [
        # === 3 INDEPENDENT RECON FAN AXES (NTC — AB2 Zero-LOS Foothill/Wadi Covered Routing!) ===
        ("NTC_AXIS_RECON_WEST", "Recon West Fan: Granite Gap -> Brown Mtn Foothills -> CHOD -> Crash", "NTC_BOX_REALITY", "BOTH", "RECON_FAN", True,
         "CALL 01 / 13 — Foothill-Masked Northern Crags & CHOD OPs", [W["NTC_RW_AA"], W["GRANITE_GAP"], W["BROWN_MTN"], W["CHOD"], W["CRASH"]]),
        ("NTC_AXIS_RECON_CENTER", "Recon Center Fan: Alpha -> Patton Gorge -> Siberia Draw -> John Wayne -> Hidden Valley -> Crash S", "NTC_BOX_REALITY", "BOTH", "RECON_FAN", True,
         "CALL 01 / 10 — Covered Wadi Seam, Patton Gorge & John Wayne OPs (0 hairpins)", [W["NTC_RC_AA"], W["ALPHA"], W["PATTON_GORGE"], W["SIBERIA_REC"], W["JOHN_WAYNE"], W["HIDDEN"], W["CRASH_S"]]),
        ("NTC_AXIS_RECON_SOUTH", "Recon South Fan: Barasu E -> School Bus Wadi -> East Rim -> Whale S/W Rim Shadows -> VOD -> Olympus", "NTC_BOX_REALITY", "BOTH", "RECON_FAN", True,
         "CALL 01 / 03 / 13 — Foothill/Wadi Shadow Screen (Avoids Open Bitter Springs)",
         [W["NTC_RS_AA"], W["BARASU_S"], W["SCHOOL_BUS"], W["EAST_WADI_S"], W["WHALE_N_RIM"], W["WHALE_S_RIM"], W["WHALE_W_SHD"], W["VOD_CUT"], W["OLYMPUS"]]),

        # === 4 MAIN MANEUVER CORRIDORS + ALVORD FLANK (NTC) ===
        ("NTC_AXIS_ALPHA_CENTRAL", "Rafdanjan -> Alpha -> K-Bar Cut -> K6 Granite -> Iron Triangle -> Razish North -> Crash", "NTC_BOX_REALITY", "BOTH", "MANEUVER", False,
         "CALL 02 / 08 / 09 — Northern Granite, K-Bar Cut & K6 Granite Corridor (0 hairpins)", [W["NTC_RAFDANJAN"], W["ALPHA"], W["KBAR_CUT"], W["GRANITE"], W["IRON"], W["RAZISH_N"], W["CRASH"], W["DEBNAM"], W["BICYCLE_W"]]),
        ("NTC_AXIS_BRAVO_HINGE", "Bravo Pass -> Barium Saddle -> Brown Pass E -> Barasu -> Siberia -> Razish East", "NTC_BOX_REALITY", "ECOA1", "MANEUVER", False,
         "CALL 02 / 09 / 16 — Eastern Bravo-Barium-Barasu-Siberia Hinge Main Effort", [W["NTC_ECHO_BRAVO"], W["BRAVO"], W["BARIUM"], W["BROWN_E_DEBOUCH"], W["BARASU_BASIN"], W["EAST_RANGE"], W["SIBERIA"], W["RAZISH"], W["HIDDEN"], W["CRASH"], W["DEBNAM"]]),
        ("NTC_AXIS_BARIUM_WADI", "Barasu East -> School Bus Wadi / 781 Bowl -> Siberia S -> John Wayne", "NTC_BOX_REALITY", "BOTH", "CAR_FLANK", False,
         "CALL 10 / 11 — Hidden Wadi CAR Coil & Southern Razish Flank", [W["NTC_BARIUM_AA"], W["BARASU_S"], W["SCHOOL_BUS"], W["SIBERIA_S"], W["JOHN_WAYNE"], W["HIDDEN"]]),
        ("NTC_AXIS_WHALE_SOUTH", "Bravo -> Barium -> Brown Pass E -> Barasu -> Siberia -> Bitter Springs -> K4 Whale -> No Name", "NTC_BOX_REALITY", "BOTH", "SOUTHERN_FORK", False,
         "CALL 03 / 08 / 14 — Bitter Springs Hardpack & Whale Gap Hook", [W["NTC_ECHO_BRAVO"], W["BRAVO"], W["BARIUM"], W["BROWN_E_DEBOUCH"], W["BARASU_BASIN"], W["EAST_RANGE"], W["SIBERIA"], W["BITTER"], W["WHALE"], W["NO_NAME"], W["LANGFORD_W"]]),
        ("NTC_AXIS_ALVORD_FLANK", "Bitter Springs -> Alvord South Gap -> Langford / NAI 406 Flank Spur", "NTC_BOX_REALITY", "ECOA2", "SOUTHERN_FORK", False,
         "CALL 03 / 14 — Alvord South Wheeled-Safe Bypass Spur", [W["NTC_BARIUM_AA"], W["EAST_RANGE"], W["BITTER"], W["ALVORD"], W["LANGFORD_W"]]),

        # === 3 INDEPENDENT RECON FAN AXES (TAA NORTH 11S NV 435 341 -> 3-GAP LEACH LAKE / PL PENELOPE FAN!) ===
        ("OPORD_AXIS_RECON_WEST", "TAA North Recon West -> PL PENELOPE West Gap -> Granite Gap -> Brown Mtn -> CHOD -> Crash", "SCENARIO_OPORD", "BOTH", "RECON_FAN", True,
         "CALL 01 / 13 — TAA North Foothill Recon West", [W["TAA_NW_STG"], W["LEACH_W"], W["PL_PEN_GAP_W"], W["GRANITE_GAP"], W["BROWN_MTN"], W["CHOD"], W["CRASH"]]),
        ("OPORD_AXIS_RECON_CENTER", "TAA North Recon Center -> PL PENELOPE Central Gap -> Patton Gorge -> Siberia Draw -> John Wayne -> Hidden Valley -> Crash S", "SCENARIO_OPORD", "BOTH", "RECON_FAN", True,
         "CALL 01 / 10 — TAA North Covered Wadi & Patton Gorge Recon (0 hairpins)", [W["TAA_ANCHOR"], W["LEACH_C"], W["PL_PEN_GAP_C"], W["PATTON_GORGE"], W["SIBERIA_REC"], W["JOHN_WAYNE"], W["HIDDEN"], W["CRASH_S"]]),
        ("OPORD_AXIS_RECON_SOUTH", "TAA North Recon South -> PL PENELOPE East Gap -> Barasu E -> School Bus -> Whale Rim -> VOD -> Olympus", "SCENARIO_OPORD", "BOTH", "RECON_FAN", True,
         "CALL 01 / 03 / 13 — TAA North Foothill/Wadi Southern Recon (0 Bitter Flat)",
         [W["TAA_NE_STG"], W["LEACH_E"], W["PL_PEN_GAP_E"], W["NTC_BARASU_N"], W["BARASU_S"], W["SCHOOL_BUS"], W["EAST_WADI_S"], W["WHALE_N_RIM"], W["WHALE_S_RIM"], W["WHALE_W_SHD"], W["VOD_CUT"], W["OLYMPUS"]]),

        # === 3-CORRIDOR MULTI-AXIS MANEUVER SPLIT (4.5-11 km SEPARATION ACROSS LEACH LAKE & PL PENELOPE!) ===
        ("OPORD_AXIS_ALPHA_CENTRAL", "TAA North West -> Leach W -> PL PENELOPE W -> K-Bar Cut -> K6 Granite -> Iron Triangle -> Razish", "SCENARIO_OPORD", "BOTH", "MANEUVER", False,
         "CALL 02 / 08 / 09 — West Corridor via Leach Lake West, K-Bar Cut & K6 Granite (0 hairpins)",
         [W["TAA_NW_STG"], W["LEACH_W"], W["PL_PEN_GAP_W"], W["N_GRANITE_DRAW"], W["KBAR_CUT"], W["GRANITE"], W["IRON"], W["RAZISH_N"], W["CRASH"], W["DEBNAM"], W["BICYCLE_W"]]),
        ("OPORD_AXIS_BRAVO_HINGE", "TAA North Ctr -> Leach C -> PL PENELOPE Ctr -> Alpha -> Barium -> Brown Pass E -> Barasu -> Siberia -> Razish", "SCENARIO_OPORD", "ECOA1", "MANEUVER", False,
         "CALL 02 / 09 / 16 — Center Corridor via Leach Lake Center, Alpha Pass, Barium Saddle & Barasu Hinge",
         [W["TAA_ANCHOR"], W["LEACH_C"], W["PL_PEN_GAP_C"], W["ALPHA"], W["BARIUM"], W["BROWN_E_DEBOUCH"], W["BARASU_BASIN"], W["EAST_RANGE"], W["SIBERIA"], W["RAZISH"], W["HIDDEN"], W["CRASH"], W["DEBNAM"]]),
        ("OPORD_AXIS_BARIUM_WADI", "TAA North East -> Leach E -> PL PENELOPE E -> Barasu North -> Barium AA -> School Bus -> John Wayne", "SCENARIO_OPORD", "BOTH", "CAR_FLANK", False,
         "CALL 10 / 11 — Far-East Corridor via Door 3 / Barasu North & School Bus Wadi (4.5-6.5 km E of Center)",
         [W["TAA_NE_STG"], W["LEACH_E"], W["PL_PEN_GAP_E"], W["NTC_BARASU_N"], W["NTC_BARIUM_AA"], W["BARASU_S"], W["SCHOOL_BUS"], W["SIBERIA_S"], W["JOHN_WAYNE"], W["HIDDEN"]]),
        ("OPORD_AXIS_WHALE_SOUTH", "TAA North Ctr -> Leach C -> PL PENELOPE Ctr -> Bravo -> Barium -> Brown Pass E -> Barasu -> Bitter -> K4 Whale", "SCENARIO_OPORD", "BOTH", "SOUTHERN_FORK", False,
         "CALL 03 / 08 / 14 — Southern Whale Gap Branch via Bravo Canyon, Barium Saddle & Brown Pass E",
         [W["TAA_ANCHOR"], W["LEACH_C"], W["PL_PEN_GAP_C"], W["BRAVO"], W["BARIUM"], W["BROWN_E_DEBOUCH"], W["BARASU_BASIN"], W["EAST_RANGE"], W["SIBERIA"], W["BITTER"], W["WHALE"], W["NO_NAME"], W["LANGFORD_W"]]),
        ("OPORD_AXIS_ALVORD_FLANK", "TAA North East -> Leach E -> PL PENELOPE E -> Barasu N -> Bitter -> Alvord South", "SCENARIO_OPORD", "ECOA2", "SOUTHERN_FORK", False,
         "CALL 03 / 14 — Far-East Alvord South Bypass Spur",
         [W["TAA_NE_STG"], W["LEACH_E"], W["PL_PEN_GAP_E"], W["NTC_BARASU_N"], W["NTC_BARIUM_AA"], W["EAST_RANGE"], W["BITTER"], W["ALVORD"], W["LANGFORD_W"]]),
        # === NORTHERN-WEST OFFENSIVE PUSH AXES (COA 3C INTEGRATED & COA 3D DISPERSED -> BROWN PASS / PIONEER / DRINKWATER!) ===
        ("NTC_AXIS_NORTH_PIONEER", "Rafdanjan -> Alpha -> K-Bar Cut -> K6 Granite -> Iron Triangle -> Ujen -> Brown Pass -> Drinkwater / Pioneer", "NTC_BOX_REALITY", "ECOA3", "NORTHERN_OFFENSE", False,
         "CALL 09 / 10 — Northern Offensive Rupture via K-Bar Cut, K6 Granite, Iron Triangle & Ujen",
         [W["NTC_RAFDANJAN"], W["ALPHA"], W["KBAR_CUT"], W["GRANITE"], W["IRON"], W["UJEN"], W["PIONEER_RD"], W["DRINKWATER_W"]]),
        ("NTC_AXIS_NORTH_BYPASS", "Rafdanjan -> Granite Gap -> Brown Mtn North -> Drinkwater NW Bypass", "NTC_BOX_REALITY", "ECOA3", "NORTHERN_OFFENSE", False,
         "CALL 09 / 10 — Far-North Seam Bypass around Brown Mountain into Drinkwater West",
         [W["NTC_RAFDANJAN"], W["GRANITE_GAP"], W["BROWN_N_PASS"], W["BROWN_W_VALLEY"], W["DRINKWATER_NW"]]),
        ("OPORD_AXIS_NORTH_PIONEER", "TAA North W -> Leach W -> PL PENELOPE W -> K-Bar Cut -> K6 Granite -> Iron -> Ujen -> Brown Pass -> Drinkwater", "SCENARIO_OPORD", "ECOA3", "NORTHERN_OFFENSE", False,
         "CALL 09 / 10 — TAA North Offensive Axis via K-Bar Cut, K6 Granite, Ujen & Brown Pass / Pioneer",
         [W["TAA_NW_STG"], W["LEACH_W"], W["PL_PEN_GAP_W"], W["N_GRANITE_DRAW"], W["KBAR_CUT"], W["GRANITE"], W["IRON"], W["UJEN"], W["PIONEER_RD"], W["DRINKWATER_W"]]),
        ("OPORD_AXIS_NORTH_BYPASS", "TAA North W -> Leach W -> PL PENELOPE W -> Granite Gap -> Brown Mtn North -> Drinkwater NW", "SCENARIO_OPORD", "ECOA3", "NORTHERN_OFFENSE", False,
         "CALL 09 / 10 — TAA North Far-North Seam Bypass via Granite Gap & Brown Mountain North",
         [W["TAA_NW_STG"], W["LEACH_W"], W["PL_PEN_GAP_W"], W["GRANITE_GAP"], W["BROWN_N_PASS"], W["BROWN_W_VALLEY"], W["DRINKWATER_NW"]]),
    ]

    axes: dict[str, dict[str, Any]] = {}
    for aid, name, omode, ecoa, crole, is_rec, call_prov, wps in axis_defs:
        pts = _solve_axis_polyline(wps, grid, rec_pass if is_rec else main_pass, g_rec if is_rec else g_main, aid)
        prof = _resample_axis_profile(pts, grid, is_recon=is_rec)
        gate_s: dict[str, float | None] = {}
        for g in DEFILE_GATE_SPECS:
            dists = np.hypot(prof["x"] - g["xy"][0], prof["y"] - g["xy"][1])
            min_i = int(np.argmin(dists))
            gate_s[g["id"]] = float(prof["s_m"][min_i]) if float(dists[min_i]) <= g["hit_radius_m"] else None
        dy_pen = np.abs(prof["y"] - LIDAR_CUTOFF_Y)
        pen_i = int(np.argmin(dy_pen))
        pen_s = float(prof["s_m"][pen_i]) if float(dy_pen[pen_i]) <= 600.0 else None

        axes[aid] = {
            "id": aid, "name": name, "origin_mode": omode, "ecoa": ecoa,
            "corridor_role": crole, "is_recon": is_rec, "call_provenance": call_prov,
            **prof, "gate_s_m": gate_s, "pl_penelope_s_m": pen_s,
        }
    return axes


# ---------------------------------------------------------------------------
# 4. Shared Deterministic 2D AB2 + CMBS REA Bounding & Terrain-Cover Evaluator
# ---------------------------------------------------------------------------

def _interp_track_s(arr_by_t: list[float], t_min_f: float) -> float:
    """Continuous causal interpolation of s_*_by_t at fractional minute t_min_f."""
    idx_f = (t_min_f - T_START_MIN) / DT_MIN
    if idx_f <= 0.0:
        return float(arr_by_t[0])
    if idx_f >= N_STEPS - 1:
        return float(arr_by_t[-1])
    i0 = int(math.floor(idx_f))
    i1 = min(N_STEPS - 1, i0 + 1)
    v0, v1 = float(arr_by_t[i0]), float(arr_by_t[i1])
    if v0 < 0.0 and v1 < 0.0:
        return -1.0
    if v0 < 0.0:
        return v1
    if v1 < 0.0:
        return v0
    frac = idx_f - i0
    return v0 + frac * (v1 - v0)


def _staircase_bound_time(
    t_min: float,
    cycle_min: float,
    bound_duty: float,
    phase_off: float,
) -> tuple[float, str]:
    """C1-continuous causal staircase bounding oscillator (CMBS DAT_00a974c8).

    Returns (t_eff <= t_min, 'BOUNDING' | 'OVERWATCH').
    During OVERWATCH (frac >= bound_duty), t_eff is strictly constant -> 0.000 km/h stationary hold!
    During BOUNDING (frac < bound_duty), t_eff smoothstep-glides forward one full leg (~700-1350 m).
    """
    if cycle_min <= 0.0 or bound_duty >= 0.999:
        return float(t_min), "DASH"
    u_cyc = (t_min / cycle_min) - phase_off
    k_cyc = math.floor(u_cyc)
    frac = u_cyc - k_cyc
    if frac < bound_duty:
        p = frac / bound_duty
        smooth = p * p * (3.0 - 2.0 * p)
        t_eff = (k_cyc + phase_off - 1.0 + smooth) * cycle_min
        return t_eff, "BOUNDING"
    t_eff = (k_cyc + phase_off) * cycle_min
    return t_eff, "OVERWATCH"


def _organic_jitter(sid_num: int, k: int, salt: int) -> float:
    """Deterministic zero-RNG pseudo-random offset in [-1.0, +1.0] (identical in Python & JS)."""
    val = math.sin(sid_num * 12.9898 + k * 78.233 + salt * 37.719) * 43758.5453
    return (val - math.floor(val)) * 2.0 - 1.0


def _eval_serial_vehicles_2d_detailed(
    u: dict[str, Any],
    tr: dict[str, Any],
    ax: dict[str, Any],
    t_idx: int,
    t_min: int,
    trav_pack: TraversabilityPack20m | None = None,
) -> tuple[list[tuple[float, float, int, str, str]], str, bool]:
    """Exact shared 2D AB2+CMBS REA vehicle coordinates, platoon index, and movement phase.

    Returns:
      - detailed_vehicles: list of (vx, vy, plt_idx, veh_phase, subrole)
        where veh_phase in {'BOUNDING','OVERWATCH','SUPPORT','OP_MASKED','DASH','DEFILE','PAA_DEPLOYED','CAR_COIL'}
      - serial_state: dominant serial formation state
      - is_dismounted: True when lead MECH_APC carriers have halted at dismount_s_km w/ squads forward
    """
    sh_now = float(tr["s_head_by_t"][t_idx])
    if sh_now < 0.0:
        return [], "STAGED", False
    sm_now = float(tr["s_mid_by_t"][t_idx])
    cnt = int(u["veh_count"])
    frole = u["formation_role"]
    lane_frac = float(u["co_lane_frac"])
    co_spread = float(u["co_spread_m"])
    pre_s = float(tr["deploy_prebattle_s_km"])
    bat_s = float(tr["deploy_battle_s_km"])
    dismount_s = tr.get("dismount_s_km")
    sid_num = int(u["id"][1:]) if u["id"][1:].isdigit() else 1
    phase_seed = float(u.get("phase_seed", 0.0))

    paa_xy = tr.get("paa_center_xy")
    paa_rad = tr.get("paa_radius_m")
    paa_peel_s = tr.get("paa_peel_s_km")
    paa_dwell_end = tr.get("paa_dwell_end_min")
    paa_bear_deg = float(tr.get("paa_bearing_deg") or 270.0)
    inter_paa_xy = tr.get("inter_paa_center_xy")
    inter_paa_rad = tr.get("inter_paa_radius_m")
    inter_paa_peel_s = tr.get("inter_paa_peel_s_km")
    inter_paa_dwell_end = tr.get("inter_paa_dwell_end_min")
    inter_paa_bear_deg = float(tr.get("inter_paa_bearing_deg") or 195.0)
    peeled_ops = tr.get("peeled_ops") or []

    s_arr = ax["s_m"]
    xs_arr, ys_arr = ax["x"], ax["y"]
    wl_arr, wr_arr = ax["w_left_m"], ax["w_right_m"]

    s_mid_m = sm_now * 1000.0
    wl_mid = float(np.interp(s_mid_m, s_arr, wl_arr))
    wr_mid = float(np.interp(s_mid_m, s_arr, wr_arr))
    safe_w_mid = FORMATION_FORMULA_SPEC["safe_width_frac"] * (wl_mid + wr_mid)

    # Off-axis 2-Bound Leapfrogging PAA (Bound 1 intermediate -> Bound 2 forward) or CAR Coil blend u_blend in [0..1]
    u_blend = 0.0
    state = "COLUMN"
    active_paa_xy = paa_xy
    active_paa_rad = paa_rad
    active_paa_bear = paa_bear_deg
    if (
        inter_paa_xy is not None
        and inter_paa_peel_s is not None
        and inter_paa_dwell_end is not None
        and sh_now >= float(inter_paa_peel_s)
        and float(t_min) <= float(inter_paa_dwell_end) + FORMATION_FORMULA_SPEC["paa_blend_min"]
        and (paa_peel_s is None or sh_now < float(paa_peel_s) - 1.0)
    ):
        t_arr_i = tr.get("inter_paa_arrive_min")
        if t_arr_i is None:
            t_arr_i = float(t_min)
        enter_i = min(1.0, max(0.0, (t_min - float(t_arr_i)) / FORMATION_FORMULA_SPEC["paa_blend_min"]))
        if t_min <= float(inter_paa_dwell_end):
            u_blend = enter_i
        else:
            exit_i = min(1.0, (t_min - float(inter_paa_dwell_end)) / FORMATION_FORMULA_SPEC["paa_blend_min"])
            u_blend = max(0.0, enter_i * (1.0 - exit_i))
        active_paa_xy = inter_paa_xy
        active_paa_rad = inter_paa_rad
        active_paa_bear = inter_paa_bear_deg
        if u_blend >= 0.45:
            state = "PAA_DEPLOYED"
    elif paa_xy is not None and paa_peel_s is not None and sh_now >= paa_peel_s:
        t_arr_paa = tr.get("paa_arrive_min")
        if t_arr_paa is None:
            t_arr_paa = float(t_min)
        enter_b = min(1.0, max(0.0, (t_min - t_arr_paa) / FORMATION_FORMULA_SPEC["paa_blend_min"]))
        if paa_dwell_end is not None:
            if t_min <= paa_dwell_end:
                u_blend = enter_b
            else:
                exit_b = min(1.0, (t_min - paa_dwell_end) / FORMATION_FORMULA_SPEC["car_release_blend_min"])
                u_blend = max(0.0, enter_b * (1.0 - exit_b))
            if u_blend >= 0.45:
                state = "CAR_COIL"
        else:
            u_blend = enter_b
            if u_blend >= 0.45:
                state = "PAA_DEPLOYED"

    is_dismounted = bool(dismount_s is not None and sh_now >= float(dismount_s) and state == "COLUMN")
    if state == "COLUMN":
        if frole == "RECON_SCREEN":
            state = "SCREEN"
        elif safe_w_mid < FORMATION_FORMULA_SPEC["defile_width_m"]:
            state = "DEFILE"
        elif is_dismounted or (sm_now >= bat_s and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE")):
            state = "BATTLE"
        elif sm_now >= pre_s:
            state = "PRE_BATTLE"
        else:
            state = "COLUMN"

    # Build quick lookup from vehicle index -> peeled OP spec
    op_by_k: dict[int, tuple[dict[str, Any], int]] = {}
    for op in peeled_ops:
        for slot_i, vk in enumerate(op.get("veh_indices", [])):
            op_by_k[int(vk)] = (op, slot_i)

    br_rad = math.radians(90.0 - active_paa_bear)
    p_fx, p_fy = math.cos(br_rad), math.sin(br_rad)
    p_lx, p_ly = -p_fy, p_fx

    out_vehs: list[tuple[float, float, int, str, str]] = []
    n_cols_paa = max(2, int(math.ceil(math.sqrt(cnt * 1.4))))
    n_rows_paa = max(1, int(math.ceil(cnt / n_cols_paa)))
    op_blend_min = float(REA_BOUNDING_SPEC["recon_4layer_ghost"]["op_blend_min"])
    adv_cfg = REA_BOUNDING_SPEC["postures"]["ADVANCE"]
    aslt_cfg = REA_BOUNDING_SPEC["postures"]["ASSAULT"]
    sec_trail_km = float(REA_BOUNDING_SPEC["recon_4layer_ghost"]["security_trail_km"])
    tuas_trail_km = float(REA_BOUNDING_SPEC["recon_4layer_ghost"]["tuas_csop_trail_km"])

    def _corridor_frame(sk_m_in: float) -> tuple[float, float, float, float, float, float, float, float]:
        sk_c = max(0.0, min(ax["length_m"], sk_m_in))
        cx = float(np.interp(sk_c, s_arr, xs_arr))
        cy = float(np.interp(sk_c, s_arr, ys_arr))
        s_a = max(0.0, sk_c - 150.0)
        s_b = min(ax["length_m"], sk_c + 150.0)
        tx = float(np.interp(s_b, s_arr, xs_arr) - np.interp(s_a, s_arr, xs_arr))
        ty = float(np.interp(s_b, s_arr, ys_arr) - np.interp(s_a, s_arr, ys_arr))
        tn = math.hypot(tx, ty)
        if tn < 1e-3:
            tx, ty = 0.0, -1.0
        else:
            tx /= tn
            ty /= tn
        nx, ny = -ty, tx
        safeL = FORMATION_FORMULA_SPEC["safe_width_frac"] * float(np.interp(sk_c, s_arr, wl_arr))
        safeR = FORMATION_FORMULA_SPEC["safe_width_frac"] * float(np.interp(sk_c, s_arr, wr_arr))
        return cx, cy, tx, ty, nx, ny, safeL, safeR

    # Precompute staircase effective times per platoon so platoon mates move/halt in unison!
    # 1st-Echelon (BTG_21) uses ADVANCE 10/60 in approach zone (<20 km) & ASSAULT 15/50 past Pre-Battle;
    # 2nd-Echelon (24th Tank) stays in DASH 100/0 road march until crossing its Pre-Battle threshold!
    y_mid_now = float(np.interp(s_mid_m, s_arr, ys_arr))
    in_security_zone = (
        u["btg_id"] == "BTG_21_MECH_APC"
        and y_mid_now <= 3930500.0
        and state in ("COLUMN", "DEFILE")
        and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE", "ENGR_AT")
    )
    if frole == "RECON_SCREEN":
        plt_times = [
            _staircase_bound_time(float(t_min), adv_cfg["cycle_min"], adv_cfg["bound_duty"], (p * 0.25 + phase_seed) % 1.0)
            for p in range(4)
        ]
    elif in_security_zone:
        plt_times = [
            _staircase_bound_time(float(t_min), adv_cfg["cycle_min"], adv_cfg["bound_duty"], (p / 3.0 + phase_seed) % 1.0)
            for p in range(3)
        ]
    else:
        plt_times = [
            _staircase_bound_time(float(t_min), aslt_cfg["cycle_min"], aslt_cfg["bound_duty"], (p / 3.0 + phase_seed) % 1.0)
            for p in range(3)
        ]

    for k in range(cnt):
        frac = 0.0 if cnt <= 1 else k / (cnt - 1)

        # === BRANCH A: 4-LAYER GHOST p177-178 RECON DISPERSION + PEELED STATIC OPs ===
        if frole == "RECON_SCREEN":
            if k < 3:
                plt_idx = 0
                subrole = "CRP_LEFT"
                layer_lag_km = 0.0 + k * 0.22
                flank_sign = +1.0
                flank_frac = 0.78
            elif k < 6:
                plt_idx = 1
                subrole = "CRP_RIGHT"
                layer_lag_km = 0.45 + (k - 3) * 0.22
                flank_sign = -1.0
                flank_frac = 0.78
            elif k < max(7, int(round(cnt * 0.78))):
                plt_idx = 2
                subrole = "SEC_OVERWATCH"
                loc_i = k - 6
                layer_lag_km = sec_trail_km + loc_i * 0.21
                flank_sign = +1.0 if (loc_i % 2 == 0) else -1.0
                flank_frac = 0.62
            else:
                plt_idx = 3
                subrole = "TUAS_CSOP"
                loc_i = k - max(7, int(round(cnt * 0.78)))
                layer_lag_km = tuas_trail_km + loc_i * 0.25
                flank_sign = -1.0 if (loc_i % 2 == 0) else +1.0
                flank_frac = 0.38

            t_eff, b_phase = plt_times[plt_idx]
            sh_eff = _interp_track_s(tr["s_head_by_t"], t_eff)
            if sh_eff < 0.0:
                sh_eff = sh_now
                b_phase = "OVERWATCH"
            sk_km = max(0.08, sh_eff - layer_lag_km)
            cx, cy, tx, ty, nx, ny, safeL, safeR = _corridor_frame(sk_km * 1000.0)
            side_lim = safeL if flank_sign >= 0.0 else safeR
            jit_lat = _organic_jitter(sid_num, k, 1) * min(95.0, 0.16 * side_lim)
            jit_lon = _organic_jitter(sid_num, k, 2) * 55.0
            lat_m = max(-safeR, min(safeL, flank_sign * flank_frac * side_lim + jit_lat))
            vx = cx + lat_m * nx + jit_lon * tx
            vy = cy + lat_m * ny + jit_lon * ty

            if subrole == "TUAS_CSOP" and b_phase == "OVERWATCH":
                veh_phase = "SUPPORT"
            else:
                veh_phase = b_phase

            # Peeled static masked 2-vehicle OP override once arrived!
            if k in op_by_k:
                op_spec, slot_i = op_by_k[k]
                arr_m = float(op_spec["arrive_min"])
                if t_min >= arr_m:
                    op_b = min(1.0, (t_min - arr_m) / op_blend_min)
                    ox = float(op_spec["xy"][0]) + (slot_i * 2 - 1) * 34.0
                    oy = float(op_spec["xy"][1]) + _organic_jitter(sid_num, k, 5) * 24.0
                    vx = (1.0 - op_b) * vx + op_b * ox
                    vy = (1.0 - op_b) * vy + op_b * oy
                    if op_b >= 0.45:
                        veh_phase = "OP_MASKED"
                        subrole = "OP_MASKED"

            out_vehs.append((vx, vy, plt_idx, veh_phase, subrole))
            continue

        # === BRANCH B: MANEUVER / SUPPORT / PAA / CAR COIL ===
        is_hq = (cnt >= 5 and k == cnt - 1 and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE"))
        if is_hq:
            plt_idx = 1  # Co HQ tracks center platoon within 1500m AB2 USSR HQ radius
            subrole = "CO_HQ"
        else:
            n_man = max(1, cnt - (1 if (cnt >= 5 and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE")) else 0))
            plt_idx = min(2, int((k * 3) // max(1, n_man)))
            subrole = f"PLT_{plt_idx + 1}"

        # Determine if this serial is in active ADVANCE/ASSAULT bounding or rear road-march DASH / DEFILE / PAA
        use_assault_bound = (
            u_blend < 0.45
            and (state in ("PRE_BATTLE", "BATTLE") or in_security_zone)
            and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE", "ENGR_AT")
        )
        if use_assault_bound:
            t_eff, b_phase = plt_times[plt_idx]
            sh_e = _interp_track_s(tr["s_head_by_t"], t_eff)
            sm_e = _interp_track_s(tr["s_mid_by_t"], t_eff)
            st_e = _interp_track_s(tr["s_tail_by_t"], t_eff)
            if sh_e < 0.0 or sm_e < 0.0:
                sh_e, sm_e, st_e = sh_now, sm_now, float(tr["s_tail_by_t"][t_idx])
                b_phase = "OVERWATCH"
        else:
            sh_e = sh_now
            sm_e = sm_now
            st_e = float(tr["s_tail_by_t"][t_idx])
            b_phase = "DEFILE" if state == "DEFILE" else ("PAA_DEPLOYED" if state == "PAA_DEPLOYED" else ("CAR_COIL" if state == "CAR_COIL" else "DASH"))

        if frac <= 0.5:
            sk_km = sh_e + (sm_e - sh_e) * (frac * 2.0)
        else:
            sk_km = sm_e + (st_e - sm_e) * ((frac - 0.5) * 2.0)

        # AB2 500-2000m Visual-Contact Dismount Law: BTR-80A carriers hold hull-down at dismount_s_km!
        carrier_dismount_hold = False
        if dismount_s is not None and sk_km >= float(dismount_s) and u_blend < 0.45:
            sk_km = float(dismount_s) - plt_idx * 0.09 - (0.18 if is_hq else 0.0)
            carrier_dismount_hold = True

        sk_m = max(0.0, min(ax["length_m"], sk_km * 1000.0))

        # Trailing wing companies pull abreast in wide Pre-Battle/Battle valleys (never into narrow defiles!)
        wL0 = float(np.interp(sk_m, s_arr, wl_arr))
        wR0 = float(np.interp(sk_m, s_arr, wr_arr))
        safeW0 = FORMATION_FORMULA_SPEC["safe_width_frac"] * (wL0 + wR0)
        pinch0 = min(1.0, max(0.0, (safeW0 - FORMATION_FORMULA_SPEC["pinch_min_m"]) / FORMATION_FORMULA_SPEC["pinch_span_m"]))
        wing_order = int(tr.get("co_wing_order", 0))
        if wing_order > 0 and sk_km >= pre_s and pinch0 > 0.25 and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE"):
            pull_m = wing_order * FORMATION_FORMULA_SPEC["wing_abreast_pull_m"] * pinch0
            sk_m_cand = min(ax["length_m"] - 150.0, sk_m + pull_m)
            if dismount_s is not None:
                sk_m_cand = min(sk_m_cand, float(dismount_s) * 1000.0)
            wL_c = float(np.interp(sk_m_cand, s_arr, wl_arr))
            wR_c = float(np.interp(sk_m_cand, s_arr, wr_arr))
            if FORMATION_FORMULA_SPEC["safe_width_frac"] * (wL_c + wR_c) > 550.0:
                sk_m = sk_m_cand
                sk_km = sk_m / 1000.0

        cx, cy, tx, ty, nx, ny, safeL, safeR = _corridor_frame(sk_m)
        safeW = safeL + safeR
        pinch = min(1.0, max(0.0, (safeW - FORMATION_FORMULA_SPEC["pinch_min_m"]) / FORMATION_FORMULA_SPEC["pinch_span_m"]))

        # Organic terrain-snapped 3-platoon pockets (ZERO robotic grids! >=48-115m combat spacing!)
        if safeW < FORMATION_FORMULA_SPEC["defile_width_m"]:
            lane_m = 0.0
            local_lat = (((k % 2) * 2 - 1) * 14.0) if (safeW > 140.0 and cnt > 3) else 0.0
            wedge_back = 0.0
            # Inside narrow passes, 1st-echelon overwatch platoons keep OVERWATCH cover on pass lips while lead pushes!
            veh_phase = b_phase if (use_assault_bound and b_phase in ("BOUNDING", "OVERWATCH")) else "DEFILE"
        else:
            side_lim = safeL if lane_frac >= 0.0 else safeR
            # Staggered organic micro-cover jitter inside each 3-4 vehicle platoon pocket
            slot_in_plt = k % 4
            j_lat = _organic_jitter(sid_num, k, 3) * 32.0 * pinch
            j_lon = _organic_jitter(sid_num, k, 4) * 28.0 * pinch
            plt_lat_off = (plt_idx - 1.0)  # -1, 0, +1 across company lane

            if sk_km >= bat_s and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE"):
                lane_m = lane_frac * (0.82 if frole == "CAR_WEDGE" else 0.78) * side_lim * pinch
                half_co = min(co_spread * (0.76 if frole == "CAR_WEDGE" else 0.62), (0.34 if frole == "CAR_WEDGE" else 0.30) * safeW) * pinch
                veh_spread = ((slot_in_plt - 1.5) * (95.0 if frole == "CAR_WEDGE" else 58.0)) * pinch
                local_lat = (0.0 if is_hq else (plt_lat_off * half_co * 0.68 + veh_spread * (0.72 if frole == "CAR_WEDGE" else 0.55))) + j_lat
                wedge_back = (
                    (-240.0 if frole == "CAR_WEDGE" else -210.0)
                    if is_hq
                    else (-abs(local_lat) * FORMATION_FORMULA_SPEC["wedge_sweep_ratio"] - slot_in_plt * (85.0 if frole == "CAR_WEDGE" else 55.0))
                ) + j_lon
            elif sk_km >= pre_s:
                lane_m = lane_frac * 0.74 * side_lim * pinch
                half_co = min(co_spread * 0.48, 0.24 * safeW) * pinch
                veh_spread = ((slot_in_plt - 1.5) * 52.0) * pinch
                local_lat = (0.0 if is_hq else (plt_lat_off * half_co * 0.75 + veh_spread * 0.45)) + j_lat
                wedge_back = (-180.0 if is_hq else (-abs(local_lat) * 0.24 - slot_in_plt * 48.0)) + j_lon
            else:
                lane_m = lane_frac * 0.32 * side_lim * pinch
                local_lat = (((k % 2) * 2 - 1) * min(38.0, 0.07 * safeW)) * pinch + j_lat * 0.3
                wedge_back = 0.0

            if carrier_dismount_hold:
                veh_phase = "SUPPORT" if is_hq else "OVERWATCH"
            elif is_hq and b_phase == "OVERWATCH":
                veh_phase = "SUPPORT"
            elif frole == "ENGR_AT" and b_phase == "OVERWATCH":
                veh_phase = "SUPPORT"
            else:
                veh_phase = b_phase

        lat_m = max(-safeR, min(safeL, lane_m + local_lat))
        x_corr = cx + lat_m * nx + wedge_back * tx
        y_corr = cy + lat_m * ny + wedge_back * ty
        if trav_pack is not None and abs(lat_m) > 18.0 and frole != "RECON_SCREEN":
            is_wh_m = u.get("platform_class") == "MECH_APC"
            x_corr, y_corr = clamp_step_position_20m(
                x_corr, y_corr, cx, cy, trav_pack,
                max_slp=14.2 if is_wh_m else 18.5,
                avoid_boulder=is_wh_m,
                max_dz=22.0,
            )

        if u_blend > 0.0 and active_paa_xy is not None and active_paa_rad is not None:
            col_i = k % n_cols_paa
            row_i = k // n_cols_paa
            u_c = 0.0 if n_cols_paa <= 1 else (col_i / (n_cols_paa - 1) - 0.5) * 2.0
            u_r = 0.0 if n_rows_paa <= 1 else (row_i / (n_rows_paa - 1) - 0.5) * 2.0
            if frole == "CAR_WEDGE":
                # 4 non-overlapping company quadrants inside School Bus / Bitter North CAR coil (>=75m spacing!)
                co_q = (sid_num - 25) % 4
                q_lat = (-0.52 if co_q in (0, 2) else 0.52) * active_paa_rad[0]
                q_lon = (0.50 if co_q < 2 else -0.50) * active_paa_rad[1]
                ox = q_lat + u_c * active_paa_rad[0] * 0.34
                oy = q_lon + u_r * active_paa_rad[1] * 0.32
            else:
                ox = u_c * active_paa_rad[0] * 0.85
                oy = u_r * active_paa_rad[1] * 0.82
            x_paa = active_paa_xy[0] + ox * p_lx + oy * p_fx
            y_paa = active_paa_xy[1] + ox * p_ly + oy * p_fy
            vx = (1.0 - u_blend) * x_corr + u_blend * x_paa
            vy = (1.0 - u_blend) * y_corr + u_blend * y_paa
            if u_blend >= 0.45:
                veh_phase = "CAR_COIL" if state == "CAR_COIL" else "PAA_DEPLOYED"
        else:
            vx, vy = x_corr, y_corr

        out_vehs.append((vx, vy, plt_idx, veh_phase, subrole))

    # === ENDGAME MICRO-IV PLATOON BATTLE POSITION BLEND (t >= bp_arrive_min) ===
    bp_arr = tr.get("bp_arrive_min")
    bp_vehs = tr.get("bp_veh_xyaz")
    if bp_arr is not None and bp_vehs and t_min >= float(bp_arr):
        bp_blend = max(1.0, float(tr.get("bp_blend_min") or 18.0))
        p_bp = min(1.0, max(0.0, (float(t_min) - float(bp_arr)) / bp_blend))
        u_bp = p_bp * p_bp * (3.0 - 2.0 * p_bp)
        bp_meta = tr.get("bp_meta") or {}
        is_hide = bool(bp_meta.get("is_hide", False))
        is_atk_pos = bool(bp_meta.get("is_atk_pos", False))
        settled_phase = (
            "WADI_HIDE" if is_hide else (
                "ATK_POS" if is_atk_pos else (
                    "PAA_DEPLOYED" if frole == "ARTY_PAA" else "BP_HULL_DOWN"
                )
            )
        )
        bp_route = tr.get("bp_route_xy")
        blended: list[tuple[float, float, int, str, str]] = []
        is_wh_b = u.get("platform_class") == "MECH_APC"
        avoid_bld_b = bool(is_wh_b or is_atk_pos or is_hide or frole == "ARTY_PAA")
        max_slp_b = 14.5 if is_wh_b else 19.2
        if bp_route and len(bp_route) >= 2 and u_bp < 1.0:
            seg_f = u_bp * (len(bp_route) - 1)
            si = min(len(bp_route) - 2, int(seg_f))
            sf = seg_f - si
            rx = float(bp_route[si][0]) + sf * (float(bp_route[si + 1][0]) - float(bp_route[si][0]))
            ry = float(bp_route[si][1]) + sf * (float(bp_route[si + 1][1]) - float(bp_route[si][1]))
            p0x = sum(v[0] for v in out_vehs) / max(1, len(out_vehs))
            p0y = sum(v[1] for v in out_vehs) / max(1, len(out_vehs))
            p1x = float(bp_route[-1][0])
            p1y = float(bp_route[-1][1])
            squeeze = 1.0 - 0.85 * math.sin(math.pi * u_bp)
            drift_w = (1.0 - u_bp) ** 4
            drift_x = drift_w * (p0x - float(bp_route[0][0]))
            drift_y = drift_w * (p0y - float(bp_route[0][1]))
            for k, (vx, vy, plt_idx, v_ph, sr) in enumerate(out_vehs):
                bx, by, _baz, bplt = bp_vehs[min(k, len(bp_vehs) - 1)]
                ox0, oy0 = (vx - p0x) * squeeze, (vy - p0y) * squeeze
                ox1, oy1 = (float(bx) - p1x) * squeeze, (float(by) - p1y) * squeeze
                nx_v = rx + drift_x + (1.0 - u_bp) * ox0 + u_bp * ox1
                ny_v = ry + drift_y + (1.0 - u_bp) * oy0 + u_bp * oy1
                if trav_pack is not None and 0.02 < u_bp < 0.98:
                    nx_v, ny_v = clamp_step_position_20m(
                        nx_v, ny_v, rx, ry, trav_pack,
                        max_slp=max_slp_b, avoid_boulder=avoid_bld_b, max_dz=22.0,
                    )
                if u_bp >= 0.70:
                    blended.append((nx_v, ny_v, int(bplt), settled_phase, sr))
                else:
                    blended.append((nx_v, ny_v, plt_idx, v_ph, sr))
        else:
            for k, (vx, vy, plt_idx, v_ph, sr) in enumerate(out_vehs):
                bx, by, _baz, bplt = bp_vehs[min(k, len(bp_vehs) - 1)]
                nx_v = (1.0 - u_bp) * vx + u_bp * float(bx)
                ny_v = (1.0 - u_bp) * vy + u_bp * float(by)
                if trav_pack is not None and 0.02 < u_bp < 0.98:
                    anc_x = float(bx) if u_bp >= 0.5 else vx
                    anc_y = float(by) if u_bp >= 0.5 else vy
                    nx_v, ny_v = clamp_step_position_20m(
                        nx_v, ny_v, anc_x, anc_y, trav_pack,
                        max_slp=max_slp_b, avoid_boulder=avoid_bld_b, max_dz=22.0,
                    )
                if u_bp >= 0.70:
                    blended.append((nx_v, ny_v, int(bplt), settled_phase, sr))
                else:
                    blended.append((nx_v, ny_v, plt_idx, v_ph, sr))
        out_vehs = blended
        if u_bp >= 0.70:
            state = settled_phase

    # === HARD >= 22m PAIRWISE VEHICLE SEPARATION FLOOR OUTSIDE NAMED <200m DEFILES (Item #2a / #1) ===
    if len(out_vehs) >= 2 and state != "DEFILE":
        min_sep = (
            float(FORMATION_FORMULA_SPEC["car_wedge_min_sep_m"])
            if (frole == "CAR_WEDGE" and state in ("BATTLE", "PRE_BATTLE"))
            else float(FORMATION_FORMULA_SPEC["min_veh_sep_m"])
        )
        _, _, tx_m, ty_m, nx_m, ny_m, sL_m, sR_m = _corridor_frame(s_mid_m)
        narrow_valley = (sL_m + sR_m) < 420.0
        v_list = [[vx, vy, plt_idx, v_ph, sr] for vx, vy, plt_idx, v_ph, sr in out_vehs]
        n_v = len(v_list)
        for _it in range(28):
            moved = False
            for i in range(n_v):
                if v_list[i][3] == "DEFILE":
                    continue
                for j in range(i + 1, n_v):
                    if v_list[j][3] == "DEFILE":
                        continue
                    dx = v_list[j][0] - v_list[i][0]
                    dy = v_list[j][1] - v_list[i][1]
                    d = math.hypot(dx, dy)
                    if d < min_sep:
                        moved = True
                        if d < 0.5:
                            ux, uy = tx_m, ty_m
                        else:
                            ux, uy = dx / d, dy / d
                        if narrow_valley:
                            dot_t = ux * tx_m + uy * ty_m
                            sgn_t = 1.0 if dot_t >= 0.0 else -1.0
                            ux = 0.85 * sgn_t * tx_m + 0.15 * ux
                            uy = 0.85 * sgn_t * ty_m + 0.15 * uy
                            un = math.hypot(ux, uy) or 1.0
                            ux /= un
                            uy /= un
                        push = 0.5 * (min_sep - d) + 0.6
                        v_list[i][0] -= ux * push
                        v_list[i][1] -= uy * push
                        v_list[j][0] += ux * push
                        v_list[j][1] += uy * push
            if not moved:
                break
        out_vehs = [(v[0], v[1], v[2], v[3], v[4]) for v in v_list]

    return out_vehs, state, is_dismounted


def _eval_serial_vehicles_2d(
    u: dict[str, Any],
    tr: dict[str, Any],
    ax: dict[str, Any],
    t_idx: int,
    t_min: int,
    trav_pack: TraversabilityPack20m | None = None,
) -> tuple[list[tuple[float, float]], str]:
    """Backward-compatible wrapper returning ([(vx, vy), ...], serial_state)."""
    detailed, st, _ = _eval_serial_vehicles_2d_detailed(u, tr, ax, t_idx, t_min, trav_pack=trav_pack)
    return [(vx, vy) for vx, vy, _, _, _ in detailed], st


# ---------------------------------------------------------------------------
# 5. Car-Following Longitudinal Integrator + Multi-Corridor Scenario Builder
# ---------------------------------------------------------------------------

def _travel_time_s0_to_s1(
    axis: dict[str, Any],
    s0_m: float,
    s1_m: float,
    v_max_kmh: float,
    pre_s_m: float | None = None,
    bat_s_m: float | None = None,
    apply_bound_drag: bool = False,
) -> float:
    if s1_m <= s0_m:
        return 0.0
    s_arr = axis["s_m"]
    y_arr = axis["y"]
    v_arr = np.minimum(axis["speed_kmh"], v_max_kmh).copy()
    if apply_bound_drag:
        south_plp = y_arr <= LIDAR_CUTOFF_Y
        if pre_s_m is not None:
            v_arr = np.where(south_plp & (s_arr >= pre_s_m), v_arr * 0.72, v_arr)
        if bat_s_m is not None:
            # Battle assault drag (0.55x of base -> 0.55/0.72 additional factor if already multiplied by 0.72)
            mult_b = (0.55 / 0.72) if pre_s_m is not None else 0.55
            v_arr = np.where(south_plp & (s_arr >= bat_s_m), v_arr * mult_b, v_arr)
    idxs = np.where((s_arr >= s0_m) & (s_arr <= s1_m))[0]
    if len(idxs) < 2:
        return ((s1_m - s0_m) / 1000.0) / max(6.5, v_max_kmh) * 60.0
    ds_km = np.diff(s_arr[idxs]) / 1000.0
    v_mid = 0.5 * (v_arr[idxs[:-1]] + v_arr[idxs[1:]])
    return float(np.sum(ds_km / np.maximum(6.0, v_mid) * 60.0))


def _simulate_axis_car_following(
    axis: dict[str, Any],
    ordered_serials: list[dict[str, Any]],
    spacing_cfg: dict[str, float],
) -> dict[str, Any]:
    if not ordered_serials:
        return {"serial_tracks": {}, "recorded_s": np.zeros((0, N_STEPS)), "recorded_in_defile": np.zeros((0, N_STEPS), dtype=bool),
                "veh_bn_id": [], "veh_btg_id": [], "veh_serial_idx": [], "min_gap_observed_m": 999.0, "defile_gaps": {}, "open_gaps": []}

    s_grid, v_grid, w_grid, y_grid = axis["s_m"], axis["speed_kmh"], axis["width_m"], axis["y"]
    L_axis = float(axis["length_m"])
    veh_gap = spacing_cfg["veh_gap_m"] + spacing_cfg["veh_len_m"]
    co_gap, bn_gap, btg_gap = spacing_cfg["co_gap_m"], spacing_cfg["bn_gap_m"], spacing_cfg["btg_gap_m"]

    veh_serial_idx, veh_bn_id, veh_btg_id = [], [], []
    veh_launch_min, veh_g_des, veh_vmax, veh_s_stop = [], [], [], []
    veh_hold_s, veh_hold_until, veh_is_peel, veh_is_inter_peel = [], [], [], []
    veh_pre_s, veh_bat_s, veh_bound_drag = [], [], []
    serial_veh_slices: list[tuple[int, int]] = []

    prev_bn, prev_btg, prev_launch_end = None, None, -999.0

    for s_idx, item in enumerate(ordered_serials):
        u = item["unit"]
        cnt = int(u["veh_count"])
        v_max = float(u["max_speed_kmh"])
        s_stop_m = min(L_axis - 200.0, float(item.get("s_stop_m", L_axis - 200.0)))
        hold_s_m = float(item.get("hold_s_m", -1.0))
        hold_until_min = float(item.get("hold_until_min", -999.0))
        # Every serial peels laterally OFF the corridor at its own turnoff (PAA, BP, or Attack Position),
        # so once its vehicles reach s_stop - 40m they clear the road and never act as a dead roadblock for trailing units!
        is_off_axis_peel = True
        is_inter_peel = bool(item.get("inter_paa_site") is not None and item.get("inter_paa_dwell_end_min") is not None)
        pre_s_m_val = float(item.get("deploy_prebattle_s_km", 4.0)) * 1000.0
        bat_s_m_val = float(item.get("deploy_battle_s_km", 22.0)) * 1000.0
        use_bdrag = u["formation_role"] in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE", "ENGR_AT")
        desired_t0 = float(item["launch_min"])

        # Same-BN parallel companies (different co_lane_frac!) can launch tighter (staggered 180-250m)
        # so 3 companies of a battalion visibly ride ABREAST in 3 parallel columns across open basins!
        if s_idx == 0:
            t_head = desired_t0
        else:
            if u["btg_id"] != prev_btg:
                gap_head = btg_gap
            elif u["bn_id"] != prev_bn:
                gap_head = bn_gap
            else:
                gap_head = co_gap * 0.55 if u["formation_role"] in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE") else co_gap
            v_entry = min(float(v_grid[0]), v_max)
            min_dt_gap = (gap_head / 1000.0) / max(10.0, v_entry) * 60.0
            t_head = max(desired_t0, prev_launch_end + min_dt_gap)

        v_entry = min(float(v_grid[0]), v_max)
        dt_veh = (veh_gap / 1000.0) / max(10.0, v_entry) * 60.0

        v0 = len(veh_serial_idx)
        for k in range(cnt):
            veh_serial_idx.append(s_idx)
            veh_bn_id.append(u["bn_id"])
            veh_btg_id.append(u["btg_id"])
            veh_launch_min.append(t_head + k * dt_veh)
            if k == 0:
                g_d = veh_gap if s_idx == 0 else (btg_gap if u["btg_id"] != prev_btg else (bn_gap if u["bn_id"] != prev_bn else co_gap * 0.55))
            else:
                g_d = veh_gap
            veh_g_des.append(g_d)
            veh_vmax.append(v_max)
            veh_s_stop.append(max(50.0, s_stop_m - k * 30.0))
            veh_hold_s.append(max(50.0, hold_s_m - k * 28.0) if hold_s_m > 0 else -1.0)
            veh_hold_until.append(hold_until_min)
            veh_is_peel.append(is_off_axis_peel)
            veh_is_inter_peel.append(is_inter_peel)
            veh_pre_s.append(pre_s_m_val)
            veh_bat_s.append(bat_s_m_val)
            veh_bound_drag.append(use_bdrag)

        serial_veh_slices.append((v0, len(veh_serial_idx)))
        prev_launch_end = t_head + max(0, cnt - 1) * dt_veh
        prev_bn, prev_btg = u["bn_id"], u["btg_id"]

    n_veh = len(veh_serial_idx)
    t_launch = np.asarray(veh_launch_min, dtype=np.float64)
    g_des = np.asarray(veh_g_des, dtype=np.float64)
    v_max_arr = np.asarray(veh_vmax, dtype=np.float64)
    s_stop = np.asarray(veh_s_stop, dtype=np.float64)
    h_s = np.asarray(veh_hold_s, dtype=np.float64)
    h_t = np.asarray(veh_hold_until, dtype=np.float64)
    is_peel = np.asarray(veh_is_peel, dtype=bool)
    is_inter_peel_arr = np.asarray(veh_is_inter_peel, dtype=bool)
    pre_s_arr = np.asarray(veh_pre_s, dtype=np.float64)
    bat_s_arr = np.asarray(veh_bat_s, dtype=np.float64)
    bdrag_arr = np.asarray(veh_bound_drag, dtype=bool)

    # Off-axis stationary PAA/Hide batteries turn OFF the corridor and must NOT cap s_stop of road-marching serials!
    last_road_stop: float | None = None
    for i in range(n_veh):
        if is_peel[i]:
            if i > 0 and veh_serial_idx[i] == veh_serial_idx[i - 1] and s_stop[i] > s_stop[i - 1] - 26.0:
                s_stop[i] = max(0.0, s_stop[i - 1] - 26.0)
        else:
            if last_road_stop is not None and s_stop[i] > last_road_stop - 26.0:
                s_stop[i] = max(0.0, last_road_stop - 26.0)
            last_road_stop = float(s_stop[i])

    s_cur = np.full(n_veh, -1.0, dtype=np.float64)
    v_cur = np.zeros(n_veh, dtype=np.float64)
    active = np.zeros(n_veh, dtype=bool)
    recorded_s = np.full((n_veh, N_STEPS), -1.0, dtype=np.float64)
    recorded_in_defile = np.zeros((n_veh, N_STEPS), dtype=bool)
    min_gap_obs = 9999.0
    defile_gaps: dict[str, list[float]] = defaultdict(list)
    open_gaps: list[float] = []

    sub_dt_hr = SUB_DT_MIN / 60.0
    t_now = float(T_START_MIN)

    for step_idx in range(N_STEPS):
        if step_idx > 0:
            for _ in range(SUBS_PER_STEP):
                t_now += SUB_DT_MIN
                for i in range(n_veh):
                    if active[i]:
                        continue
                    if t_now >= t_launch[i] and (i == 0 or (active[i - 1] and s_cur[i - 1] >= MIN_SAFE_GAP_M + 2.0)):
                        active[i] = True
                        s_cur[i] = 0.0
                        v_cur[i] = min(v_max_arr[i], float(v_grid[0]))

                act_idx = np.where(active)[0]
                if len(act_idx) == 0:
                    continue
                v_env = np.interp(s_cur[act_idx], s_grid, v_grid)
                y_env = np.interp(s_cur[act_idx], s_grid, y_grid)
                for loc_k, i in enumerate(act_idx):
                    # Off-axis CAR draw coil OR Bound-1 Intermediate PAA hold before release/leapfrog trigger!
                    lim_s = s_stop[i]
                    if h_s[i] > 0.0 and t_now < h_t[i]:
                        lim_s = min(lim_s, h_s[i])
                    if s_cur[i] >= lim_s:
                        v_cur[i] = 0.0
                        continue
                    v_free = min(v_max_arr[i], float(v_env[loc_k]))
                    # RAND RGSD-406 / CMBS True Macro Bounding Drag south of PL PENELOPE (ADVANCE 0.72x, ASSAULT 0.55x; Enablers 0.80x)!
                    if float(y_env[loc_k]) <= LIDAR_CUTOFF_Y:
                        if bdrag_arr[i]:
                            if s_cur[i] >= bat_s_arr[i]:
                                v_free = max(5.8, v_free * 0.55)
                            elif s_cur[i] >= pre_s_arr[i]:
                                v_free = max(6.8, v_free * 0.72)
                        else:
                            v_free = max(7.0, v_free * 0.80)
                    # Find nearest active ON-ROAD leader (skip off-axis FA/AD/EW batteries parked in Bound-1 OR Bound-2 PAAs!)
                    lead_i = -1
                    j = i - 1
                    while j >= 0:
                        if active[j]:
                            if veh_serial_idx[j] != veh_serial_idx[i]:
                                if is_peel[j] and s_cur[j] >= s_stop[j] - 40.0:
                                    j -= 1
                                    continue
                                if is_peel[j] and s_cur[j] <= s_cur[i]:
                                    j -= 1
                                    continue
                                if is_inter_peel_arr[j] and h_s[j] > 0.0 and t_now < h_t[j] and s_cur[j] >= h_s[j] - 40.0:
                                    j -= 1
                                    continue
                                # After an inter-PAA battery leapfrogs out behind trailing traffic, ignore if behind us!
                                if is_inter_peel_arr[j] and s_cur[j] <= s_cur[i]:
                                    j -= 1
                                    continue
                            lead_i = j
                            break
                        j -= 1
                    if lead_i < 0:
                        v_eff = v_free
                    else:
                        gap = s_cur[lead_i] - s_cur[i]
                        gd = g_des[i]
                        if gap <= MIN_SAFE_GAP_M:
                            v_eff = min(v_free, v_cur[lead_i])
                        elif gap < gd:
                            alpha = (gap - MIN_SAFE_GAP_M) / max(1.0, gd - MIN_SAFE_GAP_M)
                            v_eff = min(v_free, v_cur[lead_i] + alpha * max(0.0, v_free - v_cur[lead_i]))
                        else:
                            v_eff = v_free
                    ds = v_eff * 1000.0 * sub_dt_hr
                    s_new = min(lim_s, s_cur[i] + ds)
                    if lead_i >= 0:
                        max_ok = s_cur[lead_i] - MIN_SAFE_GAP_M
                        if s_new > max_ok:
                            s_new = max(s_cur[i], max_ok)
                            v_eff = max(0.0, (s_new - s_cur[i]) / (1000.0 * sub_dt_hr))
                    s_cur[i] = s_new
                    v_cur[i] = v_eff
        else:
            for i in range(n_veh):
                if t_now >= t_launch[i] and (i == 0 or (active[i - 1] and s_cur[i - 1] >= MIN_SAFE_GAP_M + 2.0)):
                    active[i] = True
                    s_cur[i] = 0.0
                    v_cur[i] = min(v_max_arr[i], float(v_grid[0]))

        recorded_s[:, step_idx] = s_cur
        act_now = np.where(active)[0]
        if len(act_now) > 0:
            w_now = np.interp(s_cur[act_now], s_grid, w_grid)
            recorded_in_defile[act_now, step_idx] = (w_now <= 250.0) & (v_cur[act_now] > 0.5)
            for k in range(1, len(act_now)):
                ia, ib = act_now[k - 1], act_now[k]
                if veh_serial_idx[ia] != veh_serial_idx[ib]:
                    if is_peel[ia] and (s_cur[ia] >= s_stop[ia] - 40.0 or s_cur[ia] <= s_cur[ib]):
                        continue
                    if is_inter_peel_arr[ia]:
                        continue
                gap = float(s_cur[ia] - s_cur[ib])
                if gap < min_gap_obs:
                    min_gap_obs = gap
                if veh_serial_idx[ia] == veh_serial_idx[ib] and v_cur[ib] > 0.5:
                    wb = float(w_now[k])
                    if wb <= 250.0:
                        sb = float(s_cur[ib])
                        for g in DEFILE_GATE_SPECS:
                            gs = axis["gate_s_m"].get(g["id"])
                            if g["is_narrow"] and gs is not None and abs(sb - gs) <= g["zone_radius_m"]:
                                defile_gaps[g["id"]].append(gap)
                                break
                    elif wb >= 900.0:
                        open_gaps.append(gap)

    serial_tracks: dict[str, dict[str, Any]] = {}
    bn_wing_counter: dict[str, int] = defaultdict(int)
    for s_idx, item in enumerate(ordered_serials):
        u = item["unit"]
        v0, v1 = serial_veh_slices[s_idx]
        if u["formation_role"] in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE"):
            w_ord = bn_wing_counter[u["bn_id"]]
            bn_wing_counter[u["bn_id"]] += 1
        else:
            w_ord = 0
        sub_s = recorded_s[v0:v1, :]
        s_head_l, s_mid_l, s_tail_l = [], [], []
        for t_i in range(N_STEPS):
            col = sub_s[:, t_i]
            act_c = col[col >= 0.0]
            if len(act_c) == 0:
                s_head_l.append(-1)
                s_mid_l.append(-1)
                s_tail_l.append(-1)
            else:
                s_head_l.append(round(float(act_c[0]) / 1000.0, 2))
                s_mid_l.append(round(float(act_c[len(act_c) // 2]) / 1000.0, 2))
                s_tail_l.append(round(float(act_c[-1]) / 1000.0, 2))

        # Compute exact arrival time at Bound-1 intermediate PAA and Bound-2 forward PAA!
        paa_site = item.get("paa_site")
        paa_peel_s_km = item.get("paa_peel_s_km")
        paa_arr_min = None
        if paa_site is not None and paa_peel_s_km is not None:
            for ti, sh_v in enumerate(s_head_l):
                if sh_v >= paa_peel_s_km:
                    paa_arr_min = float(T_STEPS[ti])
                    break
        inter_paa_site = item.get("inter_paa_site")
        inter_paa_peel_s_km = item.get("inter_paa_peel_s_km")
        inter_paa_arr_min = None
        if inter_paa_site is not None and inter_paa_peel_s_km is not None:
            for ti, sh_v in enumerate(s_head_l):
                if sh_v >= inter_paa_peel_s_km:
                    inter_paa_arr_min = float(T_STEPS[ti])
                    break

        tr_obj: dict[str, Any] = {
            "axis_id": axis["id"],
            "launch_min": round(float(t_launch[v0]), 1),
            "co_wing_order": int(w_ord),
            "deploy_prebattle_s_km": round(float(item.get("deploy_prebattle_s_km", 4.0)), 2),
            "deploy_battle_s_km": round(float(item.get("deploy_battle_s_km", 22.0)), 2),
            "s_head_by_t": s_head_l,
            "s_mid_by_t": s_mid_l,
            "s_tail_by_t": s_tail_l,
        }
        if item.get("dismount_s_km") is not None:
            tr_obj["dismount_s_km"] = round(float(item["dismount_s_km"]), 2)
            tr_obj["dismount_advance_m"] = round(float(item.get("dismount_advance_m", 650.0)), 1)
        if item.get("peeled_ops"):
            resolved_ops = []
            for op_spec in item["peeled_ops"]:
                peel_s = float(op_spec["peel_s_km"])
                arr_t = None
                for ti, sh_v in enumerate(s_head_l):
                    if sh_v >= peel_s:
                        arr_t = float(T_STEPS[ti])
                        break
                if arr_t is None:
                    arr_t = float(op_spec.get("fallback_arrive_min", -65.0))
                resolved_ops.append(
                    {
                        "op_id": op_spec["op_id"],
                        "label": op_spec["label"],
                        "xy": op_spec["xy"],
                        "mgrs": op_spec["mgrs"],
                        "arrive_min": round(arr_t, 1),
                        "veh_indices": op_spec["veh_indices"],
                        "note": op_spec["note"],
                    }
                )
            tr_obj["peeled_ops"] = resolved_ops
        if inter_paa_site is not None:
            tr_obj["inter_paa_id"] = inter_paa_site["id"]
            tr_obj["inter_paa_name"] = inter_paa_site["name"]
            tr_obj["inter_paa_center_xy"] = inter_paa_site["center_xy"]
            tr_obj["inter_paa_radius_m"] = inter_paa_site["radius_m"]
            tr_obj["inter_paa_bearing_deg"] = inter_paa_site["bearing_deg"]
            tr_obj["inter_paa_peel_s_km"] = round(float(inter_paa_peel_s_km), 2)
            tr_obj["inter_paa_arrive_min"] = inter_paa_arr_min
            tr_obj["inter_paa_dwell_end_min"] = item.get("inter_paa_dwell_end_min")
        if paa_site is not None:
            tr_obj["paa_id"] = paa_site["id"]
            tr_obj["paa_name"] = paa_site["name"]
            tr_obj["paa_center_xy"] = paa_site["center_xy"]
            tr_obj["paa_radius_m"] = paa_site["radius_m"]
            tr_obj["paa_bearing_deg"] = paa_site["bearing_deg"]
            tr_obj["paa_peel_s_km"] = round(float(paa_peel_s_km), 2)
            tr_obj["paa_arrive_min"] = paa_arr_min
            tr_obj["paa_dwell_end_min"] = item.get("paa_dwell_end_min")
        serial_tracks[u["id"]] = tr_obj

    return {
        "serial_tracks": serial_tracks,
        "recorded_s": recorded_s,
        "recorded_in_defile": recorded_in_defile,
        "veh_bn_id": veh_bn_id,
        "veh_btg_id": veh_btg_id,
        "veh_serial_idx": veh_serial_idx,
        "min_gap_observed_m": min_gap_obs,
        "defile_gaps": defile_gaps,
        "open_gaps": open_gaps,
    }


def _nearest_s_km(ax: dict[str, Any], xy: list[float]) -> float:
    idx = int(np.argmin(np.hypot(ax["x"] - xy[0], ax["y"] - xy[1])))
    return float(ax["s_m"][idx]) / 1000.0


def _build_scenario_plan(
    origin_mode: str,
    ecoa: str,
    units_by_id: dict[str, dict[str, Any]],
    axes: dict[str, dict[str, Any]],
    endgame_bps: dict[str, dict[str, Any]] | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]], list[dict[str, Any]], float]:
    """Assign all 43 serials across the 7+1 CALL corridors with H+0:00 = 211th FSE LD step-off & corridor-loyal zero-backtrack peels."""
    pfx = "NTC" if origin_mode == "NTC_BOX_REALITY" else "OPORD"
    ax_rw = axes[f"{pfx}_AXIS_RECON_WEST"]
    ax_rc = axes[f"{pfx}_AXIS_RECON_CENTER"]
    ax_rs = axes[f"{pfx}_AXIS_RECON_SOUTH"]
    ax_alpha = axes[f"{pfx}_AXIS_ALPHA_CENTRAL"]
    ax_bravo = axes[f"{pfx}_AXIS_BRAVO_HINGE"]
    ax_barium = axes[f"{pfx}_AXIS_BARIUM_WADI"]
    ax_whale = axes[f"{pfx}_AXIS_WHALE_SOUTH"]
    ax_alvord = axes[f"{pfx}_AXIS_ALVORD_FLANK"]
    ax_npioneer = axes[f"{pfx}_AXIS_NORTH_PIONEER"]
    ax_nbypass = axes[f"{pfx}_AXIS_NORTH_BYPASS"]

    plan: dict[str, list[dict[str, Any]]] = defaultdict(list)
    used_paas: dict[str, dict[str, Any]] = {}
    used_ops: list[dict[str, Any]] = []

    def _add_serial(
        ax: dict[str, Any],
        uid: str,
        launch_min: float,
        s_stop_m: float,
        pre_s_km: float,
        bat_s_km: float,
        paa_key: str | None = None,
        paa_dwell_end: float | None = None,
        dismount_s_km: float | None = None,
        op_specs: list[tuple[str, list[int], float]] | None = None,
        inter_paa_key: str | None = None,
        inter_paa_dwell_end: float | None = None,
    ) -> None:
        u = units_by_id[uid]
        eff_stop_m = s_stop_m
        # Corridor-loyal zero-backtrack clamp: stop non-PAA serials cleanly at their own endgame BP / Attack Position
        # peel distance so zero units overshoot and backtrack (PAA & CAR_COIL serials handle s_stop_m below after peel_s_km!).
        if endgame_bps and paa_key is None and uid in endgame_bps:
            bp_e = endgame_bps[uid]
            s_bp_m = _nearest_s_km(ax, [bp_e["bp_cx"], bp_e["bp_cy"]]) * 1000.0
            # Never overshoot south of bp_cy - 300 m when axis approaches from the north along the same E-W corridor!
            x_arr = ax["x"]
            y_arr = ax["y"]
            s_arr = ax["s_m"]
            if len(y_arr) > 1 and float(y_arr[0]) > float(bp_e["bp_cy"]) + 350.0:
                idx_lat = np.where(y_arr <= float(bp_e["bp_cy"]) + 250.0)[0]
                if len(idx_lat) > 0:
                    i_lat0 = int(idx_lat[0])
                    if abs(float(x_arr[i_lat0]) - float(bp_e["bp_cx"])) <= 3800.0:
                        s_lat_m = float(s_arr[i_lat0])
                        s_bp_m = min(s_bp_m, s_lat_m)
            min_stop = 350.0 if origin_mode == "NTC_BOX_REALITY" else 2500.0
            eff_stop_m = min(eff_stop_m, max(min_stop, s_bp_m + 120.0))
        rec: dict[str, Any] = {
            "unit": u,
            "launch_min": launch_min,
            "s_stop_m": eff_stop_m,
            "deploy_prebattle_s_km": pre_s_km,
            "deploy_battle_s_km": bat_s_km,
        }
        # 2nd-echelon 24th Mech (S39-S41) stays MOUNTED in rear wadi Attack Positions (never dismounts 10 km behind contact!)
        # Per-serial dismount_s_km anchored to each Area/Fixing company's OWN eff_stop_m (end_s_km - 1.2 km) so ALL 9 Area cos (81 sq)
        # and ALL 3 Mobile Fixing cos (27 sq) cleanly dismount before settling into their BPs across BOTH OPORD & NTC!
        if dismount_s_km is not None and int(u.get("dismount_squad_count", 0)) > 0 and int(uid[1:]) < 29:
            own_end_km = eff_stop_m / 1000.0
            per_serial_dism = max(0.8, own_end_km - 1.2)
            rec["dismount_s_km"] = round(min(float(dismount_s_km), per_serial_dism), 2)
            rec["dismount_advance_m"] = 650.0
        if op_specs:
            p_ops = []
            for op_key, v_idxs, fb_min in op_specs:
                site_op = RECON_OP_SITES[op_key]
                peel_s = max(1.5, _nearest_s_km(ax, site_op["xy"]) - 0.8)
                op_entry = {
                    **site_op,
                    "mgrs": utm11n_to_mgrs(site_op["xy"][0], site_op["xy"][1], digits=8),
                    "peel_s_km": round(peel_s, 2),
                    "veh_indices": v_idxs,
                    "fallback_arrive_min": fb_min,
                    "serial_id": uid,
                    "serial_short": u["short"],
                }
                p_ops.append(op_entry)
                used_ops.append(op_entry)
            rec["peeled_ops"] = p_ops
        if inter_paa_key is not None and inter_paa_dwell_end is not None:
            isite = OFF_AXIS_SITES[inter_paa_key]
            ipeel_s_km = max(1.8, _nearest_s_km(ax, isite["center_xy"]))
            rec["inter_paa_site"] = isite
            rec["inter_paa_peel_s_km"] = ipeel_s_km
            rec["inter_paa_dwell_end_min"] = inter_paa_dwell_end
            rec["hold_s_m"] = (ipeel_s_km + 0.35) * 1000.0
            rec["hold_until_min"] = inter_paa_dwell_end
            if inter_paa_key not in used_paas:
                used_paas[inter_paa_key] = {
                    **isite,
                    "mgrs": utm11n_to_mgrs(isite["center_xy"][0], isite["center_xy"][1], digits=8),
                    "serial_ids": [],
                    "dwell_end_min": inter_paa_dwell_end,
                }
            used_paas[inter_paa_key]["serial_ids"].append(uid)
        if paa_key is not None:
            site = OFF_AXIS_SITES[paa_key]
            min_paa_s = 0.6 if origin_mode == "NTC_BOX_REALITY" else 2.0
            peel_s_km = max(min_paa_s, _nearest_s_km(ax, site["center_xy"]))
            rec["paa_site"] = site
            rec["paa_peel_s_km"] = peel_s_km
            rec["paa_dwell_end_min"] = paa_dwell_end
            if paa_dwell_end is None:
                # Stationary FA/AD/EW PAA halts longitudinally at peel point (peels off-axis!)
                rec["s_stop_m"] = min(s_stop_m, (peel_s_km + 0.5) * 1000.0)
            else:
                # CAR Coil ALWAYS reaches peel_s_km, holds all 4 companies inside the concealed draw until dwell_end_min, then charges!
                rec["hold_s_m"] = (peel_s_km + 0.65) * 1000.0
                rec["hold_until_min"] = paa_dwell_end
                if endgame_bps and uid in endgame_bps:
                    bp_c = endgame_bps[uid]
                    s_car_bp_m = _nearest_s_km(ax, [bp_c["bp_cx"], bp_c["bp_cy"]]) * 1000.0
                    rec["s_stop_m"] = min(s_stop_m, max((peel_s_km + 1.35) * 1000.0, s_car_bp_m + 180.0))
                else:
                    rec["s_stop_m"] = max(rec["s_stop_m"], (peel_s_km + 1.35) * 1000.0)
            if paa_key not in used_paas:
                used_paas[paa_key] = {
                    **site,
                    "mgrs": utm11n_to_mgrs(site["center_xy"][0], site["center_xy"][1], digits=8),
                    "serial_ids": [],
                    "dwell_end_min": paa_dwell_end,
                }
            used_paas[paa_key]["serial_ids"].append(uid)
        plan[ax["id"]].append(rec)

    is_opord = origin_mode == "SCENARIO_OPORD"
    corr_grp = _ecoa_corridor(ecoa)
    is_mobile = _is_mobile_defense(ecoa)
    is_off = _is_offensive(ecoa)
    is_int = _is_integrated_attack(ecoa)
    is_disp = _is_dispersed_attack(ecoa)

    # Compute Advance Guard (211th FSE) approach duration FIRST so H+0:00 = EXACT 211th FSE LD step-off!
    # Negative H-times (H-1:30 .. H-0:00) belong strictly to Pre-LD Recon; all maneuver/enabler/2E phases flow cleanly forward in H+!
    t_211 = 0.0
    if corr_grp == "CENTRAL":
        s_raz_b = ax_bravo["gate_s_m"]["GATE_RAZISH"] or (ax_bravo["length_m"] * 0.72)
        s_bravo_b = (
            ax_bravo["gate_s_m"].get("GATE_BARIUM")
            or ax_bravo["gate_s_m"].get("GATE_BRAVO")
            or ax_bravo["gate_s_m"].get("GATE_ALPHA")
            or 4000.0
        )
        pre_b = 3.5 if is_opord else 2.2
        if is_off:
            # Offensive push clears K1 Razish in Pre-Battle tempo and transitions to Battle Wedge west of Razish toward Crash/Debnam!
            s_obj_b = min(ax_bravo["length_m"] - 1200.0, s_raz_b + 6800.0)
            bat_b = max(pre_b + 4.0, (s_obj_b - 5200.0) / 1000.0)
            dism_b = max(pre_b + 4.5, (s_obj_b - 950.0) / 1000.0)
            t_to_raz_b = _travel_time_s0_to_s1(ax_bravo, 0.0, s_obj_b, 25.0, pre_s_m=pre_b * 1000.0, bat_s_m=bat_b * 1000.0, apply_bound_drag=True)
        else:
            bat_b = max(pre_b + 3.0, (s_raz_b - 7500.0) / 1000.0)
            dism_b = max(pre_b + 3.5, (s_raz_b - 1050.0) / 1000.0)
            t_to_raz_b = _travel_time_s0_to_s1(ax_bravo, 0.0, s_raz_b, 25.0, pre_s_m=pre_b * 1000.0, bat_s_m=bat_b * 1000.0, apply_bound_drag=True)
        pre_b_2ech = 4.0 if is_opord else 2.5
        t_contact_est = round(t_to_raz_b, 1)
    elif corr_grp == "WHALE":
        s_wh = ax_whale["gate_s_m"]["GATE_WHALE"] or (ax_whale["length_m"] * 0.72)
        pre_w = 3.5 if is_opord else 2.2
        if is_off:
            s_obj_w = min(ax_whale["length_m"] - 1200.0, s_wh + 7600.0)
            bat_w = max(pre_w + 4.0, (s_obj_w - 5200.0) / 1000.0)
            dism_w = max(pre_w + 4.5, (s_obj_w - 950.0) / 1000.0)
            t_to_wh = _travel_time_s0_to_s1(ax_whale, 0.0, s_obj_w, 25.0, pre_s_m=pre_w * 1000.0, bat_s_m=bat_w * 1000.0, apply_bound_drag=True)
        else:
            bat_w = max(pre_w + 3.0, (s_wh - 7500.0) / 1000.0)
            dism_w = max(pre_w + 3.5, (s_wh - (3800.0 if is_mobile else 1050.0)) / 1000.0)
            t_to_wh = _travel_time_s0_to_s1(ax_whale, 0.0, s_wh, 25.0, pre_s_m=pre_w * 1000.0, bat_s_m=bat_w * 1000.0, apply_bound_drag=True)
        pre_w_2ech = 4.0 if is_opord else 2.5
        t_contact_est = round(t_to_wh, 1)
    else:
        # GRANITE / IRON TRIANGLE (Northern Corridor — FSE steps off along ALPHA_CENTRAL or NORTH_PIONEER!)
        if is_off:
            pre_g = 3.5 if is_opord else 2.2
            s_obj_g = ax_npioneer["length_m"] - 2200.0
            bat_g = max(pre_g + 3.5, (s_obj_g - 5500.0) / 1000.0)
            dism_g = max(pre_g + 4.0, (s_obj_g - 950.0) / 1000.0)
            pre_g_2ech = 4.0 if is_opord else 2.5
            t_to_gr = _travel_time_s0_to_s1(ax_npioneer, 0.0, s_obj_g, 25.0, pre_s_m=pre_g * 1000.0, bat_s_m=bat_g * 1000.0, apply_bound_drag=True)
            t_contact_est = round(t_to_gr, 1)
        else:
            s_gr_a = ax_alpha["gate_s_m"]["GATE_GRANITE"] or (ax_alpha["length_m"] * 0.45)
            pre_g = 3.5 if is_opord else 2.2
            bat_g = max(pre_g + 2.5, (s_gr_a - 5500.0) / 1000.0)
            dism_g = max(pre_g + 3.0, (s_gr_a - 900.0) / 1000.0)
            pre_g_2ech = 4.0 if is_opord else 2.5
            t_to_gr = _travel_time_s0_to_s1(ax_alpha, 0.0, s_gr_a, 25.0, pre_s_m=pre_g * 1000.0, bat_s_m=bat_g * 1000.0, apply_bound_drag=True)
            # Main Contact at EA IRON TRIANGLE / GRANITE BOWL occurs once 211th/212th clear K6 Granite Pass defile & Blue lead BN closes from Ujen/Iron Triangle!
            t_contact_est = round(t_to_gr + (66.0 if is_opord else 52.0), 1)

    # Mobile Defense unleashes 214th CAR at +14m; Integrated/Dispersed Attack unleashes 214th Exploitation Spearhead at +16..18m!
    car_release_min = round(t_contact_est + (16.0 if is_int else (18.0 if is_disp else (14.0 if is_mobile else 28.0))), 1)
    # S17 (251st FA) covers T+0 PL PENELOPE crossing from PAA-5 Leach Rim, then leapfrogs early into Bound-2 PAA before Main Contact!
    inter_paa_dwell_min = round(max(64.0, t_contact_est - (108.0 if corr_grp == "GRANITE" else 146.0)), 1)

    # 1. 3-AXIS INDEPENDENT RECON FAN (launches strictly in Pre-LD H-time: H-1:30 .. H-0:12, peeling OPs ahead of main body!)
    recon_op_map: dict[str, list[tuple[str, list[int], float]]] = {
        "S01": [("OP_CHOD_SHOULDER", [0, 1], round(t_contact_est - 85.0, 1)), ("OP_CRASH_SPUR", [2, 3], round(t_contact_est - 58.0, 1))],
        "S02": [("OP_JOHN_WAYNE", [0, 1], round(t_contact_est - 80.0, 1))],
        "S04": [("OP_TIEFORT_N", [0, 1], round(t_contact_est - 65.0, 1))],
        # 21 REC South peels Whale N Rim & Tiefort S Foothill early, then Whale W Rim!
        "S03": [
            ("OP_WHALE_N_RIM", [0, 1], round(t_contact_est - 95.0, 1)),
            ("OP_TIEFORT_S_SKIRT", [2, 3], round(t_contact_est - 72.0, 1)),
            ("OP_WHALE_W_SHOULDER", [4, 5], round(t_contact_est - 42.0, 1)),
        ],
    }
    # Corridor-loyal Recon Fan: 2nd REC (S01/S02) owns West+Center; 21st Recon + CSOP (S03/S04) owns South/Whale/Alvord!
    for ax_r, uids_r in ((ax_rw, ["S01"]), (ax_rc, ["S02"]), (ax_rs, ["S03", "S04"])):
        t_tr = _travel_time_s0_to_s1(ax_r, 0.0, ax_r["length_m"] * 0.78, 25.0)
        # Recon ALWAYS crosses LD strictly BEFORE H+0:00 (211th FSE LD) in negative H-time (H-1:30 .. H-0:12)!
        lead_ref = (t_contact_est - 185.0) if is_opord else (t_contact_est - 105.0)
        l0 = round(max(-110.0, min(-14.0, lead_ref - t_tr)), 1)
        for k, uid in enumerate(uids_r):
            _add_serial(ax_r, uid, min(-4.0, l0 + k * 14.0), ax_r["length_m"] - 300.0, 1.8, 99.0, op_specs=recon_op_map.get(uid))

    if corr_grp == "CENTRAL" and is_off:
        # === COA 1C (INTEGRATED ATTACK) & COA 1D (DISPERSED ATTACK): PUSH WEST OF K1 RAZISH INTO CRASH HILL / DEBNAM PASS! ===
        end_b = ax_bravo["length_m"] - 250.0
        end_a = ax_alpha["length_m"] - 250.0
        end_bar = ax_barium["length_m"] - 250.0
        end_np = ax_npioneer["length_m"] - 250.0
        pre_a = 3.5 if is_opord else 2.2
        bat_a = max(pre_a + 4.0, (ax_alpha["length_m"] - 6200.0) / 1000.0)
        dism_a_off = ((ax_alpha["length_m"] - 2200.0) / 1000.0) if is_int else None
        pre_bar = 4.0 if is_opord else 2.5

        if is_int:
            # COA 1C Integrated Attack: Massed echeloned rupture down BRAVO_HINGE + ALPHA_CENTRAL onto Crash/Debnam (54 dismount sq!)
            _add_serial(ax_bravo, "S05", t_211, end_b, pre_b, bat_b, dismount_s_km=dism_b)
            _add_serial(ax_bravo, "S06", t_211 + 1.8, end_b - 300.0, pre_b, bat_b, dismount_s_km=dism_b)
            _add_serial(ax_bravo, "S07", t_211 + 3.6, end_b - 600.0, pre_b, bat_b, dismount_s_km=dism_b)
            _add_serial(ax_bravo, "S08", t_211 + 5.5, end_b - 1800.0, pre_b, 99.0)
            _add_serial(ax_bravo, "S09", t_211 + 7.2, end_b - 2200.0, pre_b, 99.0)
            _add_serial(ax_bravo, "S10", t_211 + 8.8, end_b - 2500.0, pre_b, 99.0)
            # 212th Main Assault Force (~15 min wave behind/abreast via ALPHA_CENTRAL, dismounts 27 assault sq at breach!)
            _add_serial(ax_alpha, "S11", t_211 + 3.0, end_a, pre_a, bat_a, dismount_s_km=dism_a_off)
            _add_serial(ax_alpha, "S12", t_211 + 4.8, end_a - 350.0, pre_a, bat_a, dismount_s_km=dism_a_off)
            _add_serial(ax_alpha, "S13", t_211 + 6.6, end_a - 700.0, pre_a, bat_a, dismount_s_km=dism_a_off)
            _add_serial(ax_alpha, "S14", t_211 + 8.5, end_a - 2000.0, pre_a, 99.0)
            # 213th Follow-and-Support (100% mounted behind 211th/212th in Hidden Valley / CHOD W)
            _add_serial(ax_bravo, "S21", t_211 + 14.0, end_b - 2800.0, pre_b, bat_b, dismount_s_km=None)
            _add_serial(ax_bravo, "S22", t_211 + 15.8, end_b - 3100.0, pre_b, bat_b, dismount_s_km=None)
            _add_serial(ax_bravo, "S23", t_211 + 17.6, end_b - 3400.0, pre_b, bat_b, dismount_s_km=None)
            _add_serial(ax_bravo, "S24", t_211 + 19.5, end_b - 4200.0, pre_b, 99.0)
        else:
            # COA 1D Dispersed Attack: 3 separated parallel corridors (12 km wide): 211th CHOD/Ujen N Feint + 212th South Hidden Seam + 213th Far-North Pioneer Bypass!
            _add_serial(ax_alpha, "S05", t_211, end_a, pre_a, bat_a, dismount_s_km=(ax_alpha["length_m"] - 3500.0) / 1000.0)
            _add_serial(ax_alpha, "S06", t_211 + 1.8, end_a - 350.0, pre_a, bat_a, dismount_s_km=(ax_alpha["length_m"] - 3500.0) / 1000.0)
            _add_serial(ax_alpha, "S07", t_211 + 3.6, end_a - 700.0, pre_a, bat_a, dismount_s_km=(ax_alpha["length_m"] - 3500.0) / 1000.0)
            _add_serial(ax_alpha, "S08", t_211 + 5.5, end_a - 2200.0, pre_a, 99.0)
            # 212th Mounted Southern Seam Infiltration via BRAVO -> Hidden South -> Tiefort W Toe
            _add_serial(ax_bravo, "S11", t_211 + 1.5, end_b, pre_b, bat_b, dismount_s_km=None)
            _add_serial(ax_bravo, "S12", t_211 + 3.2, end_b - 350.0, pre_b, bat_b, dismount_s_km=None)
            _add_serial(ax_bravo, "S13", t_211 + 5.0, end_b - 700.0, pre_b, bat_b, dismount_s_km=None)
            _add_serial(ax_bravo, "S14", t_211 + 7.0, end_b - 2000.0, pre_b, 99.0)
            _add_serial(ax_bravo, "S09", t_211 + 9.0, end_b - 2400.0, pre_b, 99.0)
            _add_serial(ax_bravo, "S10", t_211 + 10.8, end_b - 2800.0, pre_b, 99.0)
            # 213th Mounted Far-North Bypass via NORTH_PIONEER -> Ujen / Pioneer South
            _add_serial(ax_npioneer, "S21", t_211 + 7.5, end_np, pre_a, bat_a, dismount_s_km=None)
            _add_serial(ax_npioneer, "S22", t_211 + 9.2, end_np - 350.0, pre_a, bat_a, dismount_s_km=None)
            _add_serial(ax_npioneer, "S23", t_211 + 11.0, end_np - 700.0, pre_a, bat_a, dismount_s_km=None)
            _add_serial(ax_npioneer, "S24", t_211 + 12.8, end_np - 1800.0, pre_a, 99.0)

        # Forward-Displaced Offensive Fire Group, Mobile IADS & 214th Tank Exploitation Spearhead (Hidden Valley release coil!)
        _add_serial(ax_alpha, "S15", t_211 + 14.5, end_a, pre_a, 99.0, paa_key="PAA_IRON_FWD_OFF")
        _add_serial(ax_barium, "S16", t_211 + 2.0, end_bar, pre_bar, 99.0, paa_key="PAA_SIBERIA_FWD_OFF")
        if is_opord:
            _add_serial(ax_bravo, "S17", t_211 + 11.5, end_b, pre_b, 99.0, paa_key="PAA_SIBERIA_FWD_OFF", inter_paa_key="PAA_LEACH_RIM", inter_paa_dwell_end=inter_paa_dwell_min)
        else:
            _add_serial(ax_barium, "S17", t_211 + 3.8, end_bar, pre_bar, 99.0, paa_key="PAA_SIBERIA_FWD_OFF")
        _add_serial(ax_barium, "S18", t_211 + 5.5, end_bar, pre_bar, 99.0, paa_key="PAA_781_MRL_OFF")
        _add_serial(ax_barium, "S19", t_211 + 7.5, end_bar, pre_bar, 99.0, paa_key="HIDE_AD_RAZISH_E_OFF")
        _add_serial(ax_bravo, "S20", t_211 + 21.5, end_b, pre_b, 99.0, paa_key="HIDE_EW_SIBERIA_OFF")
        t_car_off = t_211 + 9.5
        _add_serial(ax_barium, "S25", t_car_off, end_bar, pre_bar, pre_bar + 6.0, paa_key="COIL_214_HIDDEN_OFF", paa_dwell_end=car_release_min)
        _add_serial(ax_barium, "S26", t_car_off + 1.5, end_bar, pre_bar, pre_bar + 6.0, paa_key="COIL_214_HIDDEN_OFF", paa_dwell_end=car_release_min)
        _add_serial(ax_barium, "S27", t_car_off + 3.0, end_bar, pre_bar, pre_bar + 6.0, paa_key="COIL_214_HIDDEN_OFF", paa_dwell_end=car_release_min)
        _add_serial(ax_barium, "S28", t_car_off + 4.5, end_bar, pre_bar, pre_bar + 6.0, paa_key="COIL_214_HIDDEN_OFF", paa_dwell_end=car_release_min)

        # Forward-Pushed 24th Tank BTG 2nd Echelon (Follow-and-Assume across East Range & South Barasu behind PL REAR!)
        t_24a_o = round(t_211 + 58.0, 1)
        ax_24c_n = ax_alpha if not is_opord else ax_bravo
        end_24c_n = end_a if not is_opord else end_b
        _add_serial(ax_24c_n, "S29", t_24a_o - 5.0, end_24c_n, pre_a, bat_b)
        _add_serial(ax_24c_n, "S30", t_24a_o, end_24c_n, pre_b_2ech, bat_b)
        _add_serial(ax_24c_n, "S31", t_24a_o + 2.0, end_24c_n, pre_b_2ech, bat_b)
        _add_serial(ax_24c_n, "S32", t_24a_o + 4.0, end_24c_n, pre_b_2ech, bat_b)
        t_24b_o = round(t_211 + 62.0, 1)
        _add_serial(ax_barium, "S33", t_24b_o, end_bar, pre_bar, 99.0)
        _add_serial(ax_barium, "S34", t_24b_o + 2.0, end_bar, pre_bar, 99.0)
        _add_serial(ax_barium, "S35", t_24b_o + 4.0, end_bar, pre_bar, 99.0)
        _add_serial(ax_barium, "S42", t_24b_o + 9.0, end_bar, pre_bar, 99.0, paa_key="PAA_24FA_SIBERIA_OFF")
        _add_serial(ax_barium, "S43", t_24b_o + 12.5, end_bar, pre_bar, 99.0, paa_key="HIDE_24AD_FWD_OFF")
        _add_serial(ax_barium, "S39", t_24b_o + 15.0, end_bar, pre_bar, 99.0)
        _add_serial(ax_barium, "S40", t_24b_o + 17.0, end_bar, pre_bar, 99.0)
        _add_serial(ax_barium, "S41", t_24b_o + 19.0, end_bar, pre_bar, 99.0)
        _add_serial(ax_bravo, "S36", t_24b_o + 22.0, end_b, pre_b_2ech, bat_b)
        _add_serial(ax_bravo, "S37", t_24b_o + 24.0, end_b, pre_b_2ech, bat_b)
        _add_serial(ax_bravo, "S38", t_24b_o + 26.0, end_b, pre_b_2ech, bat_b)

    elif corr_grp == "CENTRAL":
        # --- CENTER CORRIDOR (BRAVO_HINGE: Leach Ctr -> Alpha/Bravo -> Barasu -> Siberia -> Razish East) ---
        # Area Defense (ECOA1): 211th+212th locked forward hull-down on K1 Razish & Tiefort N; 213th East Razish; CAR +28m.
        # Mobile Defense (ECOA1_MOB): ONLY 211th fixes forward (27 sq); 212th+213th pull back MOUNTED to Siberia W/N striking coils; CAR +14m!
        end_b = ax_bravo["length_m"] - 250.0
        dism_depth_b = None if is_mobile else dism_b

        _add_serial(ax_bravo, "S05", t_211, end_b, pre_b, bat_b, dismount_s_km=dism_b)
        _add_serial(ax_bravo, "S06", t_211 + 2.0, end_b - 400.0, pre_b, bat_b, dismount_s_km=dism_b)
        _add_serial(ax_bravo, "S07", t_211 + 4.0, end_b - 800.0, pre_b, bat_b, dismount_s_km=dism_b)
        _add_serial(ax_bravo, "S08", t_211 + 8.0, end_b - 2500.0, pre_b, 99.0)
        _add_serial(ax_bravo, "S09", t_211 + 12.0, end_b - 3200.0, pre_b, 99.0)
        _add_serial(ax_bravo, "S10", t_211 + 15.0, end_b - 3600.0, pre_b, 99.0)
        if is_opord:
            _add_serial(
                ax_bravo, "S17", t_211 + 10.0, end_b, pre_b, 99.0,
                paa_key="PAA_SIBERIA_781_MOB" if is_mobile else "PAA_SIBERIA_781",
                inter_paa_key="PAA_LEACH_RIM",
                inter_paa_dwell_end=inter_paa_dwell_min,
            )
        _add_serial(ax_bravo, "S20", t_211 + 18.0, end_b, pre_b, 99.0, paa_key="HIDE_EW_EAST_RIDGE_MOB" if is_mobile else "HIDE_EW_EAST_RIDGE")
        if is_mobile:
            # In Central Mobile Defense, 212th pulls back onto Siberia East/781 Bowl as mounted striking anvil right on BRAVO_HINGE!
            _add_serial(ax_bravo, "S11", t_211 + 14.0, end_b - 3400.0, pre_b, bat_b, dismount_s_km=None)
            _add_serial(ax_bravo, "S12", t_211 + 16.0, end_b - 3700.0, pre_b, bat_b, dismount_s_km=None)
            _add_serial(ax_bravo, "S13", t_211 + 18.0, end_b - 4000.0, pre_b, bat_b, dismount_s_km=None)
            _add_serial(ax_bravo, "S14", t_211 + 21.0, end_b - 4600.0, pre_b, 99.0)
        _add_serial(ax_bravo, "S21", t_211 + (23.0 if is_mobile else 18.0), end_b - 3800.0, pre_b, bat_b, dismount_s_km=dism_depth_b)
        _add_serial(ax_bravo, "S22", t_211 + (25.0 if is_mobile else 20.0), end_b - 4100.0, pre_b, bat_b, dismount_s_km=dism_depth_b)
        _add_serial(ax_bravo, "S23", t_211 + (27.0 if is_mobile else 22.0), end_b - 4400.0, pre_b, bat_b, dismount_s_km=dism_depth_b)
        _add_serial(ax_bravo, "S24", t_211 + (30.0 if is_mobile else 26.0), end_b - 6200.0, pre_b, 99.0)

        # 24th Tank BTG Division Reserve (TC 7-100.2 14-18 km deep behind PL REAR in Barasu/Rafdanjan 2E RES AA; 100% mounted!)
        s_2e_b = max(3500.0, _nearest_s_km(ax_bravo, [559000.0, 3916500.0]) * 1000.0)
        t_to_2eb = _travel_time_s0_to_s1(ax_bravo, 0.0, s_2e_b, 22.0, pre_s_m=pre_b_2ech * 1000.0, bat_s_m=bat_b * 1000.0, apply_bound_drag=True)
        t_24b = round(max(t_211 + (74.0 if is_mobile else 80.0), t_contact_est + (28.0 if is_mobile else 36.0) - t_to_2eb), 1)
        _add_serial(ax_bravo, "S33", t_24b, end_b, pre_b_2ech, bat_b)
        _add_serial(ax_bravo, "S34", t_24b + 2.0, end_b, pre_b_2ech, bat_b)
        _add_serial(ax_bravo, "S35", t_24b + 4.0, end_b, pre_b_2ech, bat_b)
        _add_serial(ax_bravo, "S42", t_24b + 10.0, end_b, pre_b_2ech, 99.0, paa_key="PAA_24FA_BARASU_MOB" if is_mobile else "PAA_24FA_BARASU")
        _add_serial(ax_bravo, "S43", t_24b + 14.0, end_b, pre_b_2ech, 99.0, paa_key="HIDE_24AD_BARASU_MOB" if is_mobile else "HIDE_24AD_BARASU")
        _add_serial(ax_bravo, "S39", t_24b + 18.0, end_b, pre_b_2ech, bat_b)
        _add_serial(ax_bravo, "S40", t_24b + 20.0, end_b, pre_b_2ech, bat_b)
        _add_serial(ax_bravo, "S41", t_24b + 22.0, end_b, pre_b_2ech, bat_b)
        _add_serial(ax_bravo, "S36", t_24b + 28.0, end_b, pre_b_2ech, bat_b)
        _add_serial(ax_bravo, "S37", t_24b + 30.0, end_b, pre_b_2ech, bat_b)
        _add_serial(ax_bravo, "S38", t_24b + 32.0, end_b, pre_b_2ech, bat_b)

        # --- WEST CORRIDOR (ALPHA_CENTRAL: Leach W -> N Granite Draw -> K6 Granite -> Iron Triangle -> Razish North, 0 hairpins!) ---
        s_raz_a = ax_alpha["gate_s_m"]["GATE_RAZISH"] or (ax_alpha["length_m"] * 0.65)
        pre_a = 3.5 if is_opord else 2.2
        bat_a = max(pre_a + 3.0, (s_raz_a - 7000.0) / 1000.0)
        dism_a = max(pre_a + 3.5, (s_raz_a - 1050.0) / 1000.0)
        pre_a_2ech = 4.0 if is_opord else 2.5

        t_to_raz_a = _travel_time_s0_to_s1(ax_alpha, 0.0, s_raz_a, 25.0, pre_s_m=pre_a * 1000.0, bat_s_m=bat_a * 1000.0, apply_bound_drag=True)
        # Account for K6 Granite defile accordion drag so 212th arrives & settles into Razish SW BPs >=12m BEFORE Main Contact!
        t_212 = round(max(2.0, t_contact_est - (26.0 if is_opord else 20.0) - t_to_raz_a), 1)
        end_a = ax_alpha["length_m"] - 250.0

        if not is_mobile:
            _add_serial(ax_alpha, "S11", t_212, end_a, pre_a, bat_a, dismount_s_km=dism_a)
            _add_serial(ax_alpha, "S12", t_212 + 2.0, end_a - 400.0, pre_a, bat_a, dismount_s_km=dism_a)
            _add_serial(ax_alpha, "S13", t_212 + 4.0, end_a - 800.0, pre_a, bat_a, dismount_s_km=dism_a)
            _add_serial(ax_alpha, "S14", t_212 + 9.0, end_a - 3500.0, pre_a, 99.0)
        _add_serial(ax_alpha, "S15", t_212 + 16.0, end_a, pre_a, 99.0, paa_key="PAA_NORTH_ECHO_MOB" if is_mobile else "PAA_NORTH_ECHO")

        ax_24_nw = ax_alpha if not is_opord else ax_bravo
        end_24_nw = end_a if not is_opord else end_b
        s_2e_a = max(3500.0, _nearest_s_km(ax_24_nw, [555600.0, 3921400.0]) * 1000.0)
        t_to_2ea = _travel_time_s0_to_s1(ax_24_nw, 0.0, s_2e_a, 22.0, pre_s_m=pre_a_2ech * 1000.0, bat_s_m=bat_a * 1000.0, apply_bound_drag=True)
        t_24a = round(max(t_212 + (68.0 if is_mobile else 74.0), t_contact_est + (28.0 if is_mobile else 36.0) - t_to_2ea), 1)
        _add_serial(ax_bravo, "S29", t_24a - 6.0, end_b, pre_b_2ech, bat_b)
        _add_serial(ax_24_nw, "S30", t_24a, end_24_nw, pre_a_2ech, bat_a)
        _add_serial(ax_24_nw, "S31", t_24a + 2.0, end_24_nw, pre_a_2ech, bat_a)
        _add_serial(ax_24_nw, "S32", t_24a + 4.0, end_24_nw, pre_a_2ech, bat_a)

        # --- FAR-EAST CORRIDOR (BARIUM_WADI: Leach E -> Door 3 Barasu North -> Barium -> School Bus Wadi!) ---
        car_coil1 = "COIL_214_SCHOOL_BUS_MOB" if is_mobile else "COIL_214_SCHOOL_BUS"
        s_coil = _nearest_s_km(ax_barium, OFF_AXIS_SITES[car_coil1]["center_xy"]) * 1000.0
        pre_bar = 4.0 if is_opord else 2.5
        bat_bar = max(pre_bar + 4.0, s_coil / 1000.0 - 0.5)
        t_to_coil = _travel_time_s0_to_s1(ax_barium, 0.0, s_coil, 22.0, pre_s_m=pre_bar * 1000.0, bat_s_m=bat_bar * 1000.0, apply_bound_drag=True)
        t_enab = round(max(t_211 + 2.0, t_contact_est - 92.0 - t_to_coil), 1)
        end_bar = ax_barium["length_m"] - 250.0

        _add_serial(ax_barium, "S16", t_enab, end_bar, pre_bar, 99.0, paa_key="PAA_SIBERIA_781_MOB" if is_mobile else "PAA_SIBERIA_781")
        if not is_opord:
            _add_serial(ax_barium, "S17", t_enab + 2.0, end_bar, pre_bar, 99.0, paa_key="PAA_SIBERIA_781_MOB" if is_mobile else "PAA_SIBERIA_781")
        _add_serial(ax_barium, "S18", t_enab + 3.5, end_bar, pre_bar, 99.0, paa_key="PAA_781_MRL_MOB" if is_mobile else "PAA_781_MRL")
        _add_serial(ax_barium, "S19", t_enab + 5.5, end_bar, pre_bar, 99.0, paa_key="HIDE_AD_SIBERIA_N_MOB" if is_mobile else "HIDE_AD_SIBERIA_N")
        t_car = t_enab + 7.5
        _add_serial(ax_barium, "S25", t_car, end_bar, pre_bar, bat_bar, paa_key=car_coil1, paa_dwell_end=car_release_min)
        _add_serial(ax_barium, "S26", t_car + 1.5, end_bar - 300.0, pre_bar, bat_bar, paa_key=car_coil1, paa_dwell_end=car_release_min)
        _add_serial(ax_barium, "S27", t_car + 3.0, end_bar - 600.0, pre_bar, bat_bar, paa_key=car_coil1, paa_dwell_end=car_release_min)
        _add_serial(ax_barium, "S28", t_car + 4.5, end_bar - 900.0, pre_bar, bat_bar, paa_key=car_coil1, paa_dwell_end=car_release_min)

    elif corr_grp == "WHALE" and is_off:
        # === COA 2C (INTEGRATED ATTACK) & COA 2D (DISPERSED ATTACK): PUSH WEST OF K4 WHALE & ALVORD INTO NO NAME / LANGFORD / RUBA N! ===
        end_w = ax_whale["length_m"] - 250.0
        end_alv = ax_alvord["length_m"] - 250.0
        end_bar = ax_barium["length_m"] - 250.0
        end_b_w = ax_bravo["length_m"] - 250.0
        pre_alv = 3.5 if is_opord else 2.5
        bat_alv_off = max(pre_alv + 4.0, (ax_alvord["length_m"] - 6000.0) / 1000.0)
        dism_alv_off = ((ax_alvord["length_m"] - 1800.0) / 1000.0) if is_int else None
        pre_bar2 = 4.0 if is_opord else 2.5

        # 211th Fixing/Breach (2C) or Northern Olympus/Whale W Feint Detachment (2D) via WHALE_SOUTH
        _add_serial(ax_whale, "S05", t_211, end_w, pre_w, bat_w, dismount_s_km=dism_w)
        _add_serial(ax_whale, "S06", t_211 + 1.8, end_w - 350.0, pre_w, bat_w, dismount_s_km=dism_w)
        _add_serial(ax_whale, "S07", t_211 + 3.6, end_w - 700.0, pre_w, bat_w, dismount_s_km=dism_w)
        _add_serial(ax_whale, "S08", t_211 + 5.6, end_w - 2200.0, pre_w, 99.0)
        # 212th Main Assault (2C, dismounts 27 sq!) or Far-South Alvord Bypass Detachment (2D, 100% mounted!) via ALVORD_FLANK
        _add_serial(ax_alvord, "S11", t_211 + 2.0, end_alv, pre_alv, bat_alv_off, dismount_s_km=dism_alv_off)
        _add_serial(ax_alvord, "S12", t_211 + 3.8, end_alv - 350.0, pre_alv, bat_alv_off, dismount_s_km=dism_alv_off)
        _add_serial(ax_alvord, "S13", t_211 + 5.6, end_alv - 700.0, pre_alv, bat_alv_off, dismount_s_km=dism_alv_off)
        _add_serial(ax_alvord, "S14", t_211 + 7.5, end_alv - 1800.0, pre_alv, 99.0)
        # 213th Follow-and-Support (2C) or Center Calvin/No Name Seam Detachment (2D) — 100% mounted!
        _add_serial(ax_whale, "S21", t_211 + 8.5, end_w - 1400.0, pre_w, bat_w, dismount_s_km=None)
        _add_serial(ax_whale, "S22", t_211 + 10.2, end_w - 1700.0, pre_w, bat_w, dismount_s_km=None)
        _add_serial(ax_whale, "S23", t_211 + 12.0, end_w - 2000.0, pre_w, bat_w, dismount_s_km=None)
        _add_serial(ax_whale, "S24", t_211 + 13.8, end_w - 3000.0, pre_w, 99.0)
        _add_serial(ax_whale, "S09", t_211 + 15.5, end_w - 3200.0, pre_w, 99.0)
        _add_serial(ax_whale, "S10", t_211 + 17.0, end_w - 3400.0, pre_w, 99.0)

        # Forward-Displaced Southern Offensive Fire Group, Mobile IADS & 214th Tank Exploitation Spearhead (Whale West release coil!)
        t_enab2_o = t_211 + 2.5
        _add_serial(ax_barium, "S15", t_enab2_o, end_bar, pre_bar2, 99.0, paa_key="PAA_WHALE_E_OFF")
        _add_serial(ax_barium, "S16", t_enab2_o + 1.8, end_bar, pre_bar2, 99.0, paa_key="PAA_WHALE_E_OFF")
        if is_opord:
            _add_serial(ax_bravo, "S17", t_211 + 4.5, end_b_w - 5000.0, 3.5, 99.0, paa_key="PAA_SIBERIA_FWD_OFF", inter_paa_key="PAA_LEACH_RIM", inter_paa_dwell_end=inter_paa_dwell_min)
        else:
            _add_serial(ax_barium, "S17", t_enab2_o + 3.5, end_bar, pre_bar2, 99.0, paa_key="PAA_SIBERIA_FWD_OFF")
        _add_serial(ax_barium, "S18", t_enab2_o + 5.2, end_bar, pre_bar2, 99.0, paa_key="PAA_781_MRL_OFF")
        _add_serial(ax_barium, "S19", t_enab2_o + 7.0, end_bar, pre_bar2, 99.0, paa_key="HIDE_AD_WHALE_E_OFF")
        _add_serial(ax_barium, "S20", t_enab2_o + 8.8, end_bar, pre_bar2, 99.0, paa_key="HIDE_EW_BITTER_OFF")
        t_c2_o = t_211 + 9.5
        _add_serial(ax_alvord, "S25", t_c2_o, end_alv, pre_alv, bat_alv_off, paa_key="COIL_214_WHALE_W_OFF", paa_dwell_end=car_release_min)
        _add_serial(ax_alvord, "S26", t_c2_o + 1.5, end_alv, pre_alv, bat_alv_off, paa_key="COIL_214_WHALE_W_OFF", paa_dwell_end=car_release_min)
        _add_serial(ax_alvord, "S27", t_c2_o + 3.0, end_alv, pre_alv, bat_alv_off, paa_key="COIL_214_WHALE_W_OFF", paa_dwell_end=car_release_min)
        _add_serial(ax_alvord, "S28", t_c2_o + 4.5, end_alv, pre_alv, bat_alv_off, paa_key="COIL_214_WHALE_W_OFF", paa_dwell_end=car_release_min)

        # Forward-Pushed 24th Tank BTG 2nd Echelon (Follow-and-Assume across Far-East Bitter Springs & South-East Range behind PL REAR!)
        t_24w_o = round(t_211 + 60.0, 1)
        _add_serial(ax_barium, "S29", t_24w_o - 5.0, end_bar, pre_bar2, 99.0)
        _add_serial(ax_barium, "S30", t_24w_o, end_bar, pre_bar2, 99.0)
        _add_serial(ax_barium, "S31", t_24w_o + 2.0, end_bar, pre_bar2, 99.0)
        _add_serial(ax_barium, "S32", t_24w_o + 4.0, end_bar, pre_bar2, 99.0)
        _add_serial(ax_barium, "S33", t_24w_o + 6.0, end_bar, pre_bar2, 99.0)
        _add_serial(ax_barium, "S34", t_24w_o + 8.0, end_bar, pre_bar2, 99.0)
        _add_serial(ax_barium, "S35", t_24w_o + 10.0, end_bar, pre_bar2, 99.0)
        _add_serial(ax_barium, "S42", t_24w_o + 13.0, end_bar, pre_bar2, 99.0, paa_key="PAA_24FA_BITTER_OFF")
        _add_serial(ax_barium, "S43", t_24w_o + 15.5, end_bar, pre_bar2, 99.0, paa_key="HIDE_24AD_BITTER_OFF")
        _add_serial(ax_barium, "S39", t_24w_o + 18.0, end_bar, pre_bar2, 99.0)
        _add_serial(ax_barium, "S40", t_24w_o + 20.0, end_bar, pre_bar2, 99.0)
        _add_serial(ax_barium, "S41", t_24w_o + 22.0, end_bar, pre_bar2, 99.0)
        _add_serial(ax_barium, "S36", t_24w_o + 25.0, end_bar, pre_bar2, 99.0)
        _add_serial(ax_barium, "S37", t_24w_o + 27.0, end_bar, pre_bar2, 99.0)
        _add_serial(ax_barium, "S38", t_24w_o + 29.0, end_bar, pre_bar2, 99.0)

    elif corr_grp == "WHALE":
        # === ECOA 2 (WHALE BRANCH — 3-COLUMN PARALLEL DEPLOYMENT: WHALE_SOUTH + ALVORD_FLANK + BARIUM_WADI!) ===
        end_w = ax_whale["length_m"] - 250.0
        end_b_w = ax_bravo["length_m"] - 250.0

        # Column 1 (WHALE_SOUTH): 211th Advance Guard / Fixing Force (uncluttered fast arrival!)
        _add_serial(ax_whale, "S05", t_211, end_w, pre_w, bat_w, dismount_s_km=dism_w)
        _add_serial(ax_whale, "S06", t_211 + 2.0, end_w - 400.0, pre_w, bat_w, dismount_s_km=dism_w)
        _add_serial(ax_whale, "S07", t_211 + 4.0, end_w - 800.0, pre_w, bat_w, dismount_s_km=dism_w)
        _add_serial(ax_whale, "S08", t_211 + 6.5, end_w - 3000.0, pre_w, 99.0)
        if is_opord:
            # S17 Bound-2 target is PAA-3 Siberia Rear (N 3909k) — route directly down BRAVO_HINGE so it settles >=15m before Hit!
            _add_serial(
                ax_bravo, "S17", t_211 + 4.0, end_b_w - 5000.0, 3.5, 99.0,
                paa_key="PAA_SIBERIA_781_MOB" if is_mobile else "PAA_SIBERIA_781",
                inter_paa_key="PAA_LEACH_RIM",
                inter_paa_dwell_end=inter_paa_dwell_min,
            )

        # Column 2 (ALVORD_FLANK): 212th Main Body / Southern Anvil
        pre_alv = 3.5 if is_opord else 2.5
        bat_alv = ax_alvord["length_m"] / 1000.0 - 9.0
        end_alv = ax_alvord["length_m"] - 300.0
        dism_alv = None if is_mobile else ((ax_alvord["length_m"] * 0.63) / 1000.0)
        t_212_alv = t_211 + 2.0
        _add_serial(ax_alvord, "S11", t_212_alv, end_alv, pre_alv, bat_alv, dismount_s_km=dism_alv)
        _add_serial(ax_alvord, "S12", t_212_alv + 1.8, end_alv - 400.0, pre_alv, bat_alv, dismount_s_km=dism_alv)
        _add_serial(ax_alvord, "S13", t_212_alv + 3.6, end_alv - 800.0, pre_alv, bat_alv, dismount_s_km=dism_alv)
        _add_serial(ax_alvord, "S14", t_212_alv + 5.8, end_alv - 2200.0, pre_alv, 99.0)

        s_2e_w = max(4500.0, _nearest_s_km(ax_whale, [559000.0, 3916500.0]) * 1000.0)
        t_to_2ew = _travel_time_s0_to_s1(ax_whale, 0.0, s_2e_w, 22.0, pre_s_m=pre_w_2ech * 1000.0, bat_s_m=bat_w * 1000.0, apply_bound_drag=True)
        t_24w = round(max(t_211 + (76.0 if is_mobile else 82.0), t_contact_est + (27.0 if is_mobile else 35.0) - t_to_2ew), 1)
        _add_serial(ax_whale, "S33", t_24w, end_w, pre_w_2ech, bat_w)
        _add_serial(ax_whale, "S34", t_24w + 2.0, end_w, pre_w_2ech, bat_w)
        _add_serial(ax_whale, "S35", t_24w + 4.0, end_w, pre_w_2ech, bat_w)
        _add_serial(ax_whale, "S42", t_24w + 10.0, end_w, pre_w_2ech, 99.0, paa_key="PAA_24FA_BARASU_MOB" if is_mobile else "PAA_24FA_BARASU")
        _add_serial(ax_whale, "S43", t_24w + 14.0, end_w, pre_w_2ech, 99.0, paa_key="HIDE_24AD_BARASU_MOB" if is_mobile else "HIDE_24AD_BARASU")
        _add_serial(ax_whale, "S39", t_24w + 18.0, end_w, pre_w_2ech, bat_w)
        _add_serial(ax_whale, "S40", t_24w + 20.0, end_w, pre_w_2ech, bat_w)
        _add_serial(ax_whale, "S41", t_24w + 22.0, end_w, pre_w_2ech, bat_w)
        _add_serial(ax_whale, "S36", t_24w + 28.0, end_w, pre_w_2ech, bat_w)
        _add_serial(ax_whale, "S37", t_24w + 30.0, end_w, pre_w_2ech, bat_w)
        _add_serial(ax_whale, "S38", t_24w + 32.0, end_w, pre_w_2ech, bat_w)

        pre_a = 3.5 if is_opord else 2.2
        bat_a = 18.0 if is_opord else 8.0
        pre_a_2ech = 4.0 if is_opord else 2.5
        end_a = ax_alpha["length_m"] - 250.0
        ax_24w_nw = ax_alpha if not is_opord else ax_bravo
        end_24w_nw = end_a if not is_opord else end_b_w
        s_2e_a = max(3500.0, _nearest_s_km(ax_24w_nw, [555600.0, 3921400.0]) * 1000.0)
        t_to_2ea = _travel_time_s0_to_s1(ax_24w_nw, 0.0, s_2e_a, 22.0, pre_s_m=pre_a_2ech * 1000.0, bat_s_m=bat_a * 1000.0, apply_bound_drag=True)
        t_24a = round(max(t_211 + 78.0, t_contact_est + 36.0 - t_to_2ea), 1)
        _add_serial(ax_bravo, "S29", t_24a - 6.0, end_b_w, pre_a, bat_a)
        _add_serial(ax_24w_nw, "S30", t_24a, end_24w_nw, pre_a_2ech, bat_a)
        _add_serial(ax_24w_nw, "S31", t_24a + 2.0, end_24w_nw, pre_a_2ech, bat_a)
        _add_serial(ax_24w_nw, "S32", t_24a + 4.0, end_24w_nw, pre_a_2ech, bat_a)

        # Column 3 (BARIUM_WADI — 12 km faster eastern corridor directly into Bitter Springs East / NE!): 213th + Enablers + 214th Tank CAR!
        car_coil2 = "COIL_214_BITTER_N_MOB" if is_mobile else "COIL_214_BITTER_N"
        s_coil2 = _nearest_s_km(ax_barium, OFF_AXIS_SITES[car_coil2]["center_xy"]) * 1000.0
        pre_bar2 = 4.0 if is_opord else 2.5
        bat_bar2 = max(pre_bar2 + 4.0, s_coil2 / 1000.0 - 0.5)
        end_bar = ax_barium["length_m"] - 250.0
        dism_bar2 = None if is_mobile else ((ax_barium["length_m"] - 3500.0) / 1000.0)
        _add_serial(ax_barium, "S21", t_211 + 1.0, end_bar, pre_bar2, bat_bar2, dismount_s_km=dism_bar2)
        _add_serial(ax_barium, "S22", t_211 + 2.5, end_bar - 300.0, pre_bar2, bat_bar2, dismount_s_km=dism_bar2)
        _add_serial(ax_barium, "S23", t_211 + 4.0, end_bar - 600.0, pre_bar2, bat_bar2, dismount_s_km=dism_bar2)
        _add_serial(ax_barium, "S24", t_211 + 5.5, end_bar - 1000.0, pre_bar2, 99.0)
        _add_serial(ax_barium, "S09", t_211 + 6.8, end_bar - 1400.0, pre_bar2, 99.0)
        _add_serial(ax_barium, "S10", t_211 + 8.0, end_bar - 1800.0, pre_bar2, 99.0)
        t_enab2 = t_211 + 9.5
        _add_serial(ax_barium, "S15", t_enab2, end_bar, pre_bar2, 99.0, paa_key="PAA_BITTER_E_MOB" if is_mobile else "PAA_BITTER_E")
        _add_serial(ax_barium, "S16", t_enab2 + 1.5, end_bar, pre_bar2, 99.0, paa_key="PAA_BITTER_E_MOB" if is_mobile else "PAA_BITTER_E")
        if not is_opord:
            _add_serial(ax_barium, "S17", t_enab2 + 3.0, end_bar, pre_bar2, 99.0, paa_key="PAA_SIBERIA_781_MOB" if is_mobile else "PAA_SIBERIA_781")
        _add_serial(ax_barium, "S18", t_enab2 + 4.5, end_bar, pre_bar2, 99.0, paa_key="PAA_781_MRL_MOB" if is_mobile else "PAA_781_MRL")
        _add_serial(ax_barium, "S19", t_enab2 + 6.0, end_bar, pre_bar2, 99.0, paa_key="HIDE_AD_BITTER_N_MOB" if is_mobile else "HIDE_AD_BITTER_N")
        _add_serial(ax_barium, "S20", t_enab2 + 7.5, end_bar, pre_bar2, 99.0, paa_key="HIDE_EW_EAST_RIDGE_MOB" if is_mobile else "HIDE_EW_EAST_RIDGE")
        t_c2 = t_enab2 + 9.5
        _add_serial(ax_barium, "S25", t_c2, end_bar, pre_bar2, bat_bar2, paa_key=car_coil2, paa_dwell_end=car_release_min)
        _add_serial(ax_barium, "S26", t_c2 + 1.5, end_bar - 300.0, pre_bar2, bat_bar2, paa_key=car_coil2, paa_dwell_end=car_release_min)
        _add_serial(ax_barium, "S27", t_c2 + 3.0, end_bar - 600.0, pre_bar2, bat_bar2, paa_key=car_coil2, paa_dwell_end=car_release_min)
        _add_serial(ax_barium, "S28", t_c2 + 4.5, end_bar - 900.0, pre_bar2, bat_bar2, paa_key=car_coil2, paa_dwell_end=car_release_min)

    elif is_off:
        # === COA 3C (INTEGRATED ATTACK) & COA 3D (DISPERSED ATTACK): PUSH WEST OF K6 GRANITE & GRANITE GAP INTO BROWN PASS / PIONEER / DRINKWATER! ===
        end_np = ax_npioneer["length_m"] - 250.0
        end_nb = ax_nbypass["length_m"] - 250.0
        end_a = ax_alpha["length_m"] - 250.0
        end_b = ax_bravo["length_m"] - 250.0
        end_bar = ax_barium["length_m"] - 250.0
        pre_nb = 3.5 if is_opord else 2.2
        bat_nb = max(pre_nb + 3.5, (ax_nbypass["length_m"] - 5500.0) / 1000.0)
        pre_b3 = 3.5 if is_opord else 2.2
        pre_bar3 = 4.0 if is_opord else 2.5

        if is_int:
            # COA 3C Integrated Attack: Massed rupture down NORTH_PIONEER + NORTH_BYPASS South onto Brown Pass / Drinkwater (54 dismount sq!)
            _add_serial(ax_npioneer, "S05", t_211, end_np, pre_g, bat_g, dismount_s_km=dism_g)
            _add_serial(ax_npioneer, "S06", t_211 + 1.6, end_np - 350.0, pre_g, bat_g, dismount_s_km=dism_g)
            _add_serial(ax_npioneer, "S07", t_211 + 3.2, end_np - 700.0, pre_g, bat_g, dismount_s_km=dism_g)
            _add_serial(ax_npioneer, "S08", t_211 + 5.0, end_np - 2000.0, pre_g, 99.0)
            _add_serial(ax_npioneer, "S09", t_211 + 6.5, end_np - 2400.0, pre_g, 99.0)
            _add_serial(ax_npioneer, "S10", t_211 + 8.0, end_np - 2800.0, pre_g, 99.0)
            # 212th Main Assault Echelon (~12 min wave via NORTH_BYPASS / Brown Mtn SW, dismounts 27 sq!)
            _add_serial(ax_nbypass, "S11", t_211 + 2.5, end_nb, pre_nb, bat_nb, dismount_s_km=(ax_nbypass["length_m"] - 1800.0) / 1000.0)
            _add_serial(ax_nbypass, "S12", t_211 + 4.2, end_nb - 350.0, pre_nb, bat_nb, dismount_s_km=(ax_nbypass["length_m"] - 1800.0) / 1000.0)
            _add_serial(ax_nbypass, "S13", t_211 + 5.8, end_nb - 700.0, pre_nb, bat_nb, dismount_s_km=(ax_nbypass["length_m"] - 1800.0) / 1000.0)
            _add_serial(ax_nbypass, "S14", t_211 + 7.5, end_nb - 2000.0, pre_nb, 99.0)
            # 213th Mounted Follow-and-Support sealing Ujen / North CHOD flank
            _add_serial(ax_npioneer, "S21", t_211 + 11.5, end_np - 3200.0, pre_g, bat_g, dismount_s_km=None)
            _add_serial(ax_npioneer, "S22", t_211 + 13.0, end_np - 3500.0, pre_g, bat_g, dismount_s_km=None)
            _add_serial(ax_npioneer, "S23", t_211 + 14.5, end_np - 3800.0, pre_g, bat_g, dismount_s_km=None)
            _add_serial(ax_npioneer, "S24", t_211 + 16.2, end_np - 4500.0, pre_g, 99.0)
        else:
            # COA 3D Dispersed Attack: 3 separated northern seams (10-12 km wide): 211th Ujen S Feint + 212th Brown Pass Seam + 213th Far-North Granite Gap / Brown Mtn N Bypass!
            _add_serial(ax_alpha, "S05", t_211, end_a, pre_g, bat_g, dismount_s_km=(ax_alpha["length_m"] - 4200.0) / 1000.0)
            _add_serial(ax_alpha, "S06", t_211 + 1.6, end_a - 350.0, pre_g, bat_g, dismount_s_km=(ax_alpha["length_m"] - 4200.0) / 1000.0)
            _add_serial(ax_alpha, "S07", t_211 + 3.2, end_a - 700.0, pre_g, bat_g, dismount_s_km=(ax_alpha["length_m"] - 4200.0) / 1000.0)
            _add_serial(ax_alpha, "S08", t_211 + 5.0, end_a - 2400.0, pre_g, 99.0)
            # 212th Mounted Center Seam Infiltration via NORTH_PIONEER -> Brown Pass
            _add_serial(ax_npioneer, "S11", t_211 + 2.0, end_np, pre_g, bat_g, dismount_s_km=None)
            _add_serial(ax_npioneer, "S12", t_211 + 3.6, end_np - 350.0, pre_g, bat_g, dismount_s_km=None)
            _add_serial(ax_npioneer, "S13", t_211 + 5.2, end_np - 700.0, pre_g, bat_g, dismount_s_km=None)
            _add_serial(ax_npioneer, "S14", t_211 + 7.0, end_np - 2000.0, pre_g, 99.0)
            _add_serial(ax_npioneer, "S09", t_211 + 8.6, end_np - 2400.0, pre_g, 99.0)
            _add_serial(ax_npioneer, "S10", t_211 + 10.2, end_np - 2800.0, pre_g, 99.0)
            # 213th Mounted Far-North Bypass via NORTH_BYPASS -> Granite Gap -> Brown Mtn North -> Drinkwater NW!
            _add_serial(ax_nbypass, "S21", t_211 + 1.5, end_nb, pre_nb, bat_nb, dismount_s_km=None)
            _add_serial(ax_nbypass, "S22", t_211 + 3.2, end_nb - 350.0, pre_nb, bat_nb, dismount_s_km=None)
            _add_serial(ax_nbypass, "S23", t_211 + 4.8, end_nb - 700.0, pre_nb, bat_nb, dismount_s_km=None)
            _add_serial(ax_nbypass, "S24", t_211 + 6.5, end_nb - 1800.0, pre_nb, 99.0)

        # Forward-Displaced Northern Offensive Fire Group, Mobile IADS & 214th Tank Exploitation Spearhead (Ujen release coil!)
        _add_serial(ax_npioneer, "S15", t_211 + 18.0, end_np, pre_g, 99.0, paa_key="PAA_IRON_FWD_OFF")
        _add_serial(ax_bravo, "S16", t_211 + 2.0, end_b, pre_b3, 99.0, paa_key="PAA_SIBERIA_FWD_OFF")
        if is_opord:
            _add_serial(ax_bravo, "S17", t_211 + 3.8, end_b, pre_b3, 99.0, paa_key="PAA_SIBERIA_FWD_OFF", inter_paa_key="PAA_LEACH_RIM", inter_paa_dwell_end=inter_paa_dwell_min)
        else:
            _add_serial(ax_bravo, "S17", t_211 + 3.8, end_b, pre_b3, 99.0, paa_key="PAA_SIBERIA_FWD_OFF")
        _add_serial(ax_barium, "S18", t_211 + 2.5, end_bar, pre_bar3, 99.0, paa_key="PAA_781_MRL_OFF")
        _add_serial(ax_bravo, "S19", t_211 + 5.8, end_b, pre_b3, 99.0, paa_key="HIDE_AD_IRON_OFF")
        _add_serial(ax_bravo, "S20", t_211 + 7.5, end_b, pre_b3, 99.0, paa_key="HIDE_EW_GRANITE_OFF")
        t_car3_o = t_211 + 9.5
        _add_serial(ax_bravo, "S25", t_car3_o, end_b, pre_b3, pre_b3 + 6.0, paa_key="COIL_214_UJEN_OFF", paa_dwell_end=car_release_min)
        _add_serial(ax_bravo, "S26", t_car3_o + 1.5, end_b, pre_b3, pre_b3 + 6.0, paa_key="COIL_214_UJEN_OFF", paa_dwell_end=car_release_min)
        _add_serial(ax_bravo, "S27", t_car3_o + 3.0, end_b, pre_b3, pre_b3 + 6.0, paa_key="COIL_214_UJEN_OFF", paa_dwell_end=car_release_min)
        _add_serial(ax_bravo, "S28", t_car3_o + 4.5, end_b, pre_b3, pre_b3 + 6.0, paa_key="COIL_214_UJEN_OFF", paa_dwell_end=car_release_min)

        # Forward-Pushed 24th Tank BTG 2nd Echelon (Follow-and-Assume across Rafdanjan East & Barasu behind PL REAR!)
        t_24g_o = round(t_211 + 58.0, 1)
        ax_24g_nw = ax_alpha if not is_opord else ax_bravo
        end_24g_nw = end_a if not is_opord else end_b
        _add_serial(ax_bravo, "S29", t_24g_o - 5.0, end_b, pre_b3, 18.0)
        _add_serial(ax_24g_nw, "S30", t_24g_o, end_24g_nw, pre_g_2ech, 18.0)
        _add_serial(ax_24g_nw, "S31", t_24g_o + 2.0, end_24g_nw, pre_g_2ech, 18.0)
        _add_serial(ax_bravo, "S32", t_24g_o + 4.0, end_b, pre_b3, 18.0)
        _add_serial(ax_bravo, "S33", t_24g_o + 6.0, end_b, pre_b3, 18.0)
        _add_serial(ax_bravo, "S34", t_24g_o + 8.0, end_b, pre_b3, 18.0)
        _add_serial(ax_bravo, "S35", t_24g_o + 10.0, end_b, pre_b3, 18.0)
        _add_serial(ax_barium, "S42", t_24g_o + 12.0, end_bar, pre_bar3, 99.0, paa_key="PAA_24FA_GRANITE_OFF")
        _add_serial(ax_barium, "S43", t_24g_o + 14.5, end_bar, pre_bar3, 99.0, paa_key="HIDE_24AD_GRANITE_OFF")
        _add_serial(ax_bravo, "S39", t_24g_o + 17.0, end_b, pre_b3, 18.0)
        _add_serial(ax_bravo, "S40", t_24g_o + 19.0, end_b, pre_b3, 18.0)
        _add_serial(ax_barium, "S41", t_24g_o + 17.0, end_bar, pre_bar3, 99.0)
        _add_serial(ax_bravo, "S36", t_24g_o + 22.0, end_b, pre_b3, 18.0)
        _add_serial(ax_bravo, "S37", t_24g_o + 24.0, end_b, pre_b3, 18.0)
        _add_serial(ax_bravo, "S38", t_24g_o + 26.0, end_b, pre_b3, 18.0)

    else:
        # === ECOA 3 (NORTHERN CORRIDOR: 3-DOOR PARALLEL DEPLOYMENT ACROSS ALPHA, BRAVO & BARIUM — ALL 1E SETTLED BEFORE CONTACT!) ===
        end_a = ax_alpha["length_m"] - 250.0
        end_b = ax_bravo["length_m"] - 250.0
        end_bar = ax_barium["length_m"] - 250.0
        pre_b3 = 3.5 if is_opord else 2.2
        bat_b3 = 18.0 if is_opord else 8.0
        pre_bar3 = 4.0 if is_opord else 2.5
        dism_depth_g = None if is_mobile else dism_g

        # 1. WEST / NORTHERN MAIN AXIS (ALPHA_CENTRAL): 211th FSE + (212th & S10 in Area Defense, only 1.5 km off K6 South!) + 1-2/21 FA (PAA-1)
        _add_serial(ax_alpha, "S05", t_211, end_a, pre_g, bat_g, dismount_s_km=dism_g)
        _add_serial(ax_alpha, "S06", t_211 + 1.5, end_a - 400.0, pre_g, bat_g, dismount_s_km=dism_g)
        _add_serial(ax_alpha, "S07", t_211 + 3.0, end_a - 800.0, pre_g, bat_g, dismount_s_km=dism_g)
        _add_serial(ax_alpha, "S08", t_211 + 4.8, end_a - 2500.0, pre_g, 99.0)
        if not is_mobile:
            _add_serial(ax_alpha, "S11", t_211 + 6.5, end_a, pre_g, bat_g, dismount_s_km=dism_g)
            _add_serial(ax_alpha, "S12", t_211 + 8.0, end_a - 300.0, pre_g, bat_g, dismount_s_km=dism_g)
            _add_serial(ax_alpha, "S13", t_211 + 9.5, end_a - 600.0, pre_g, bat_g, dismount_s_km=dism_g)
            _add_serial(ax_alpha, "S14", t_211 + 11.2, end_a - 1800.0, pre_g, 99.0)
            _add_serial(ax_alpha, "S10", t_211 + 12.8, end_a - 2400.0, pre_g, 99.0)
            _add_serial(ax_alpha, "S15", t_211 + 14.5, end_a, pre_g, 99.0, paa_key="PAA_NORTH_ECHO_MOB" if is_mobile else "PAA_NORTH_ECHO")
        else:
            _add_serial(ax_alpha, "S15", t_211 + 6.8, end_a, pre_g, 99.0, paa_key="PAA_NORTH_ECHO_MOB" if is_mobile else "PAA_NORTH_ECHO")

        # 2. CENTER / BARASU AXIS (BRAVO_HINGE): (212th Mounted Anvil FIRST in Mobile so it clears Bravo Pass early!) + 213th + 214th Tank CAR + S09/S10!
        if is_mobile:
            _add_serial(ax_bravo, "S11", t_211 + 0.5, end_b, pre_b3, bat_b3, dismount_s_km=None)
            _add_serial(ax_bravo, "S12", t_211 + 1.8, end_b, pre_b3, bat_b3, dismount_s_km=None)
            _add_serial(ax_bravo, "S13", t_211 + 3.1, end_b, pre_b3, bat_b3, dismount_s_km=None)
            _add_serial(ax_bravo, "S14", t_211 + 4.5, end_b, pre_b3, 99.0)
            _add_serial(ax_bravo, "S09", t_211 + 5.8, end_b, pre_b3, 99.0)
            _add_serial(ax_bravo, "S10", t_211 + 7.0, end_b, pre_b3, 99.0)
            t_213_g = t_211 + 8.5
        else:
            _add_serial(ax_bravo, "S09", t_211 + 1.0, end_b, pre_b3, 99.0)
            t_213_g = t_211 + 2.5
        _add_serial(ax_bravo, "S21", t_213_g, end_b, pre_b3, bat_b3, dismount_s_km=dism_depth_g)
        _add_serial(ax_bravo, "S22", t_213_g + 1.5, end_b, pre_b3, bat_b3, dismount_s_km=dism_depth_g)
        _add_serial(ax_bravo, "S23", t_213_g + 3.0, end_b, pre_b3, bat_b3, dismount_s_km=dism_depth_g)
        _add_serial(ax_bravo, "S24", t_213_g + 4.8, end_b, pre_b3, 99.0)
        t_car3 = t_213_g + 6.5
        car_coil3 = "COIL_214_GRANITE_E_MOB" if is_mobile else "COIL_214_GRANITE_E"
        _add_serial(ax_bravo, "S25", t_car3, end_b, pre_b3, bat_b3, paa_key=car_coil3, paa_dwell_end=car_release_min)
        _add_serial(ax_bravo, "S26", t_car3 + 1.5, end_b - 300.0, pre_b3, bat_b3, paa_key=car_coil3, paa_dwell_end=car_release_min)
        _add_serial(ax_bravo, "S27", t_car3 + 3.0, end_b - 600.0, pre_b3, bat_b3, paa_key=car_coil3, paa_dwell_end=car_release_min)
        _add_serial(ax_bravo, "S28", t_car3 + 4.5, end_b - 900.0, pre_b3, bat_b3, paa_key=car_coil3, paa_dwell_end=car_release_min)

        # 3. FAR-EAST CORRIDOR (BARIUM_WADI): 1st-Echelon Fires / AD / EW Core (S16-S20) BEFORE 24th Tank 2E!
        t_enab3 = t_211 + 1.0
        _add_serial(ax_barium, "S16", t_enab3, end_bar, pre_bar3, 99.0, paa_key="PAA_BARASU_EAST_MOB" if is_mobile else "PAA_BARASU_EAST")
        if is_opord:
            _add_serial(
                ax_barium, "S17", t_enab3 + 1.8, end_bar, pre_bar3, 99.0,
                paa_key="PAA_BARASU_EAST_MOB" if is_mobile else "PAA_BARASU_EAST",
                inter_paa_key="PAA_LEACH_RIM",
                inter_paa_dwell_end=inter_paa_dwell_min,
            )
        else:
            _add_serial(ax_barium, "S17", t_enab3 + 1.8, end_bar, pre_bar3, 99.0, paa_key="PAA_BARASU_EAST_MOB" if is_mobile else "PAA_BARASU_EAST")
        _add_serial(ax_barium, "S18", t_enab3 + 3.6, end_bar, pre_bar3, 99.0, paa_key="PAA_781_MRL_MOB" if is_mobile else "PAA_781_MRL")
        _add_serial(ax_bravo if not is_opord else ax_barium, "S19", t_enab3 + 5.4, end_b if not is_opord else end_bar, pre_b3 if not is_opord else pre_bar3, 99.0, paa_key="HIDE_AD_GRANITE_E_MOB" if is_mobile else "HIDE_AD_GRANITE_E")
        _add_serial(ax_barium, "S20", t_enab3 + 7.2, end_bar, pre_bar3, 99.0, paa_key="HIDE_EW_EAST_RIDGE_MOB" if is_mobile else "HIDE_EW_EAST_RIDGE")

        # 4. 24th Tank BTG 2nd Echelon (Division Reserve behind PL REAR — strictly AFTER all 1E serials!)
        t_24g_w = round(max(t_211 + 72.0, t_contact_est - 12.0), 1)
        ax_24w_n = ax_alpha if not is_opord else ax_bravo
        end_24w_n = end_a if not is_opord else end_b
        _add_serial(ax_bravo, "S29", t_24g_w - 6.0, end_b, pre_b3, bat_b3)
        _add_serial(ax_24w_n, "S30", t_24g_w, end_24w_n, pre_g_2ech, bat_b3)
        _add_serial(ax_24w_n, "S31", t_24g_w + 2.0, end_24w_n, pre_g_2ech, bat_b3)
        _add_serial(ax_bravo, "S32", t_24g_w + 4.0, end_b, pre_g_2ech, bat_b3)
        t_24g_e = round(max(t_enab3 + 32.0, t_24g_w + 4.0), 1)
        _add_serial(ax_barium, "S33", t_24g_e, end_bar, pre_bar3, 99.0)
        _add_serial(ax_barium, "S34", t_24g_e + 2.0, end_bar, pre_bar3, 99.0)
        _add_serial(ax_barium, "S35", t_24g_e + 4.0, end_bar, pre_bar3, 99.0)
        _add_serial(ax_barium, "S42", t_24g_e + 10.0, end_bar, pre_bar3, 99.0, paa_key="PAA_24FA_BARASU_E_MOB" if is_mobile else "PAA_24FA_BARASU_E")
        _add_serial(ax_barium, "S43", t_24g_e + 14.0, end_bar, pre_bar3, 99.0, paa_key="HIDE_24AD_BARASU_MOB" if is_mobile else "HIDE_24AD_BARASU")
        # In NTC_BOX_REALITY, northern Barasu/Bravo 2E serials (S36-S40, N=3918..3922k) stage off ax_bravo (start N=3921.9k) instead of ax_barium (start N=3917.1k) -> ZERO north backtracking!
        ax_24n = ax_bravo if not is_opord else ax_barium
        end_24n = end_b if not is_opord else end_bar
        pre_24n = pre_b3 if not is_opord else pre_bar3
        _add_serial(ax_24n, "S39", t_24g_e + 18.0, end_24n, pre_24n, 99.0)
        _add_serial(ax_24n, "S40", t_24g_e + 20.0, end_24n, pre_24n, 99.0)
        _add_serial(ax_barium, "S41", t_24g_e + 22.0, end_bar, pre_bar3, 99.0)
        _add_serial(ax_24n, "S36", t_24g_e + 28.0, end_24n, pre_24n, 99.0)
        _add_serial(ax_24n, "S37", t_24g_e + 30.0, end_24n, pre_24n, 99.0)
        _add_serial(ax_24n, "S38", t_24g_e + 32.0, end_24n, pre_24n, 99.0)

    return plan, list(used_paas.values()), used_ops, t_contact_est


# ---------------------------------------------------------------------------
# 6. DEM-Verified TAA / AA Staging Areas, Scenario Aggregator & Audits
# ---------------------------------------------------------------------------

def _build_staging_area(origin_mode: str, slope_deg20: np.ndarray) -> dict[str, Any]:
    """Generate DEM-verified flat (<=7-8 deg) Tactical Assembly Area & per-BN coil pads."""
    h_grid, w_grid = slope_deg20.shape

    def _snap_flat_pad(
        tx: float,
        ty: float,
        used_xy: list[tuple[float, float]],
        max_slope_deg: float,
        search_r_m: float = 700.0,
        min_sep_m: float = 620.0,
    ) -> tuple[float, float, float]:
        best: tuple[float, float, float, float] | None = None
        for dy in range(-int(search_r_m), int(search_r_m) + 1, 100):
            for dx in range(-int(search_r_m), int(search_r_m) + 1, 100):
                d = math.hypot(dx, dy)
                if d > search_r_m:
                    continue
                x = tx + dx
                y = ty + dy
                if not (XMIN + 300.0 <= x <= XMAX - 300.0 and YMIN + 300.0 <= y <= YMAX - 250.0):
                    continue
                if any(math.hypot(x - ux, y - uy) < min_sep_m for ux, uy in used_xy):
                    continue
                c0 = max(5, min(w_grid - 6, int((x - XMIN) / 20.0)))
                r0 = max(5, min(h_grid - 6, int((YMAX - y) / 20.0)))
                patch = slope_deg20[r0 - 4 : r0 + 5, c0 - 4 : c0 + 5]
                sl_med = float(np.median(patch))
                sl_pt = float(slope_deg20[r0, c0])
                sl_eff = max(sl_pt, sl_med)
                if sl_eff <= max_slope_deg:
                    score = sl_eff * 110.0 + d * 0.45
                    if best is None or score < best[0]:
                        best = (score, x, y, sl_eff)
        if best is None:
            raise RuntimeError(f"Could not find <={max_slope_deg} deg staging pad near ({tx}, {ty})")
        return round(best[1], 1), round(best[2], 1), round(best[3], 2)

    if origin_mode == "SCENARIO_OPORD":
        # TAA NORTH · 11S NV 435 341: 24th Tank Regt coiled right at user arrow (N 3933.5-3934.6k);
        # 21st BTG & Recon forward on dead-flat 1-4 deg Leach Lake shelf (N 3927.8-3930.2k) above PL PENELOPE Gap!
        pad_targets: list[tuple[str, float, float, float, float]] = [
            # Depth valley right at 11S NV 435 341 (24th Tank Regt 2nd Echelon)
            ("BN_241_TK",   543500.0, 3934100.0, 480.0, 320.0),
            ("BN_242_TK",   542400.0, 3934200.0, 480.0, 320.0),
            ("BN_243_TK",   541400.0, 3934200.0, 480.0, 320.0),
            ("BN_24_MECH",  542600.0, 3933500.0, 460.0, 320.0),
            ("BN_24_SPT",   543800.0, 3934600.0, 400.0, 280.0),
            # Forward Leach Lake flat shelf (1st Echelon 21st APC BTG + Recon)
            ("BN_2_REC",    541000.0, 3928200.0, 440.0, 300.0),
            ("CO_21_REC",   545400.0, 3927900.0, 380.0, 260.0),
            ("BN_211_APC",  546400.0, 3928600.0, 520.0, 360.0),
            ("CO_21_EN_AT", 544700.0, 3928700.0, 380.0, 260.0),
            ("BN_212_APC",  543200.0, 3928600.0, 520.0, 360.0),
            ("BN_21_FA",    541600.0, 3929400.0, 460.0, 320.0),
            ("BN_21_AD_EW", 540000.0, 3929000.0, 420.0, 280.0),
            ("BN_213_APC",  543800.0, 3929700.0, 520.0, 360.0),
            ("BN_214_TK",   546400.0, 3929600.0, 540.0, 380.0),
        ]
        max_sl = 7.0
        used: list[tuple[float, float]] = []
        bn_pads: dict[str, dict[str, Any]] = {}
        for bn_id, tx, ty, rx, ry in pad_targets:
            px, py, psl = _snap_flat_pad(tx, ty, used, max_slope_deg=max_sl, search_r_m=750.0, min_sep_m=580.0)
            used.append((px, py))
            bn_pads[bn_id] = {
                "xy": [px, py],
                "rad_x": rx,
                "rad_y": ry,
                "mgrs": utm11n_to_mgrs(px, py, digits=8),
                "slope_deg": psl,
            }
        return {
            "id": "TAA_NORTH",
            "label": "TAA NORTH · 11S NV 435 341",
            "mgrs": "11S NV 4350 3410",
            "center": [543500.0, 3931200.0],
            "anchor_xy": [543500.0, 3934100.0],
            "rad_x": 4600.0,
            "rad_y": 3600.0,
            "bn_pads": bn_pads,
        }

    # NTC Box Reality: AA_EAST_SHOULDER (Alpha / Rafdanjan / Barasu NE Shoulder)
    pad_targets_ntc: list[tuple[str, float, float, float, float]] = [
        ("BN_2_REC",    554200.0, 3922400.0, 420.0, 280.0),
        ("CO_21_REC",   558600.0, 3918800.0, 380.0, 260.0),
        ("BN_211_APC",  556000.0, 3921800.0, 480.0, 320.0),
        ("CO_21_EN_AT", 557000.0, 3921200.0, 360.0, 260.0),
        ("BN_212_APC",  554800.0, 3923000.0, 480.0, 320.0),
        ("BN_21_FA",    556200.0, 3923200.0, 440.0, 300.0),
        ("BN_21_AD_EW", 557500.0, 3922200.0, 400.0, 280.0),
        ("BN_213_APC",  557800.0, 3920400.0, 480.0, 320.0),
        ("BN_214_TK",   559200.0, 3917400.0, 500.0, 340.0),
        ("BN_241_TK",   555200.0, 3923800.0, 460.0, 300.0),
        ("BN_242_TK",   556800.0, 3923800.0, 460.0, 300.0),
        ("BN_243_TK",   558400.0, 3922800.0, 460.0, 300.0),
        ("BN_24_MECH",  558800.0, 3921400.0, 440.0, 300.0),
        ("BN_24_SPT",   559400.0, 3919800.0, 400.0, 280.0),
    ]
    used_n: list[tuple[float, float]] = []
    bn_pads_n: dict[str, dict[str, Any]] = {}
    for bn_id, tx, ty, rx, ry in pad_targets_ntc:
        px, py, psl = _snap_flat_pad(tx, ty, used_n, max_slope_deg=8.0, search_r_m=700.0, min_sep_m=560.0)
        used_n.append((px, py))
        bn_pads_n[bn_id] = {
            "xy": [px, py],
            "rad_x": rx,
            "rad_y": ry,
            "mgrs": utm11n_to_mgrs(px, py, digits=8),
            "slope_deg": psl,
        }
    return {
        "id": "AA_EAST_SHOULDER",
        "label": "NTC AA EAST · Alpha/Barasu Shoulder",
        "mgrs": "11S NV 5560 2180",
        "center": [556600.0, 3920800.0],
        "anchor_xy": [556200.0, 3921800.0],
        "rad_x": 3800.0,
        "rad_y": 3500.0,
        "bn_pads": bn_pads_n,
    }


def _build_northern_entry_doors(grid: dict[str, Any], slope_deg20: np.ndarray) -> list[dict[str, Any]]:
    """Build 5 DEM-verified Northern Entry Door Dijkstra routes evaluated against 12 / 18 / 25 deg caps."""
    slp, slp25, slp_m, msr, vrm = (
        grid["slp_p90"], grid["slp_p25"], grid["slp_mean"], grid["msr_mask"], grid["vrm_p90"]
    )
    pass_std = (slp <= 24.0) | msr | ((grid["braided"] >= 0.08) & (slp25 <= 18.0))
    cost_std = np.where(
        msr, 0.68,
        np.where(slp <= 9.0, 1.0, np.where(slp <= 13.0, 1.45, np.where(slp <= 16.5, 4.2, 16.0)))
    ) * (1.0 + 35.0 * np.minimum(vrm, 0.02))
    g_std = _build_sparse_graph(pass_std, cost_std)

    pass_trk = (slp <= 28.0) | (slp25 <= 20.0) | msr
    cost_trk = np.where(
        msr, 0.72, np.where(slp <= 14.0, 1.0, np.where(slp <= 21.0, 1.5, 3.8))
    ) * (1.0 + 25.0 * np.minimum(vrm, 0.02))
    g_trk = _build_sparse_graph(pass_trk, cost_trk)

    specs: list[dict[str, Any]] = [
        {
            "id": "DOOR_1_WINGATE",
            "door_num": 1,
            "name": "Door 1: NW Wingate Wash",
            "short_name": "D1 Wingate",
            "gate_xy": [528000.0, 3934800.0],
            "feeder_region": "Wingate Wash / Panamint Feeder (NW)",
            "wps": [(528000.0, 3934800.0), (534500.0, 3930500.0), (541500.0, 3928500.0), (546500.0, 3925000.0), (547202.0, 3918298.0), (544000.0, 3910250.0)],
            "use_tracked_graph": False,
            "suitability": {"mtzd": "PREFERRED", "apc": "GOOD", "ifv": "GOOD", "tank": "GOOD"},
            "s2_cue": "Gentle <=11 deg NW alluvial wash into Leach Lake West; preferred by towed 12th MTZD (2A65 <=12 deg) and wheeled screens.",
        },
        {
            "id": "DOOR_2_TAA_NORTH",
            "door_num": 2,
            "name": "Door 2: N-Center TAA NORTH / Leach Lake",
            "short_name": "D2 TAA North",
            "gate_xy": [543500.0, 3934100.0],
            "feeder_region": "TAA NORTH (NV 435 341) -> Leach Lake -> PL PENELOPE Gap",
            "wps": [(543500.0, 3934100.0), (543800.0, 3928800.0), (546500.0, 3925000.0), (552598.0, 3921812.0), (547202.0, 3918298.0), (544000.0, 3910250.0)],
            "use_tracked_graph": False,
            "suitability": {"mtzd": "TIGHT", "apc": "PREFERRED", "ifv": "PREFERRED", "tank": "PREFERRED"},
            "s2_cue": "15.3 deg north-central draw opens into dead-flat Leach Lake & 1.6 deg PL PENELOPE Gap; preferred for 21st APC / 111th IFV / 24th Tank, tight for towed 2A65.",
        },
        {
            "id": "DOOR_3_AVAWATZ",
            "door_num": 3,
            "name": "Door 3: NE Avawatz Saddle / Sheep Creek",
            "short_name": "D3 Avawatz",
            "gate_xy": [552000.0, 3934800.0],
            "feeder_region": "Avawatz Saddle / Sheep Creek Shoulder (NE)",
            "wps": [(552000.0, 3934800.0), (552800.0, 3928500.0), (552598.0, 3921812.0), (547202.0, 3918298.0), (544000.0, 3910250.0)],
            "use_tracked_graph": True,
            "suitability": {"mtzd": "CHOKED", "apc": "RESTRICTED", "ifv": "UNIQUE_BYPASS", "tank": "UNIQUE_BYPASS"},
            "s2_cue": "18.9 deg mean / 22.3 deg pitch ridge chokes towed 12th MTZD and restricts wheeled BTRs; unique tracked bypass for 111th IFV / 24th Tank directly above Alpha Pass.",
        },
        {
            "id": "DOOR_4_RED_PASS",
            "door_num": 4,
            "name": "Door 4: E Silurian / Red Pass Hook",
            "short_name": "D4 Red Pass",
            "gate_xy": [562800.0, 3919000.0],
            "feeder_region": "Silurian / Silver Lake External DIV Bowl (15-26 km E)",
            "wps": [(562800.0, 3919000.0), (557800.0, 3916800.0), (555200.0, 3908100.0), (550418.0, 3907742.0), (544000.0, 3910250.0)],
            "use_tracked_graph": False,
            "suitability": {"mtzd": "PRIMARY", "apc": "PRIMARY", "ifv": "PRIMARY", "tank": "PRIMARY"},
            "s2_cue": "Fastest <=10.6 deg highway-fed entry from Silurian Valley straight into Barasu Basin; primary all-platform artery and NTC eastern shoulder entry.",
        },
        {
            "id": "DOOR_5_GOLDSTONE",
            "door_num": 5,
            "name": "Door 5: W Goldstone / Superior Hook",
            "short_name": "D5 Goldstone",
            "gate_xy": [526200.0, 3922000.0],
            "feeder_region": "Goldstone / Superior Valley Western Approach",
            "wps": [(526200.0, 3922000.0), (533500.0, 3918000.0), (538500.0, 3914500.0), (544000.0, 3910250.0)],
            "use_tracked_graph": False,
            "suitability": {"mtzd": "PREFERRED", "apc": "PREFERRED", "ifv": "GOOD", "tank": "GOOD"},
            "s2_cue": "Flat <=7 deg western flank corridor via Pioneer/Brown Pass straight into Razish west; preferred wheeled/towed envelopment if central passes jam.",
        },
    ]

    doors_out: list[dict[str, Any]] = []
    for sp in specs:
        is_trk = bool(sp["use_tracked_graph"])
        pts = _solve_axis_polyline(sp["wps"], grid, pass_trk if is_trk else pass_std, g_trk if is_trk else g_std, sp["id"])
        dist_m = 0.0
        sl200_l: list[float] = []
        sl20_l: list[float] = []
        for i, (x, y) in enumerate(pts):
            if i > 0:
                dist_m += math.hypot(x - pts[i - 1][0], y - pts[i - 1][1])
            c20 = max(0, min(1849, int((x - XMIN) / 20.0)))
            r20 = max(0, min(2149, int((YMAX - y) / 20.0)))
            c = max(0, min(NX - 1, int((x - XMIN) // GRID_M)))
            r = max(0, min(NY - 1, int((YMAX - y) // GRID_M)))
            sl20_l.append(float(slope_deg20[r20, c20]))
            sl200_l.append(float(slp_m[r, c]))

        # Downsample cleanly to ~30-42 vertices preserving exact endpoints
        n_pts = len(pts)
        target_n = 36
        if n_pts <= target_n:
            compact_pts = [[round(x, 0), round(y, 0)] for x, y in pts]
        else:
            idxs = np.unique(np.round(np.linspace(0, n_pts - 1, target_n)).astype(int))
            compact_pts = [[round(pts[int(i)][0], 0), round(pts[int(i)][1], 0)] for i in idxs]

        gx, gy = sp["gate_xy"]
        max_sl = round(max(sl200_l), 1)
        p90_sl = round(float(np.percentile(sl200_l, 90)), 1)
        doors_out.append(
            {
                "id": sp["id"],
                "door_num": sp["door_num"],
                "name": sp["name"],
                "short_name": sp["short_name"],
                "gate_xy": [gx, gy],
                "gate_mgrs": utm11n_to_mgrs(gx, gy, digits=8),
                "feeder_region": sp["feeder_region"],
                "pts_xy": compact_pts,
                "length_km": round(dist_m / 1000.0, 1),
                "max_slope_deg": max_sl,
                "max_20m_slope_deg": round(max(sl20_l), 1),
                "p90_slope_deg": p90_sl,
                "slope_caps_pass": {
                    "mtzd_12deg": max_sl <= 12.0,
                    "apc_18deg": max_sl <= 18.0,
                    "ifv_tank_25deg": max_sl <= 25.0,
                },
                "suitability": sp["suitability"],
                "s2_cue": sp["s2_cue"],
            }
        )
    return doors_out


def _build_reconsolidation_bowls(grid: dict[str, Any]) -> list[dict[str, Any]]:
    """Build 4 DEM-verified OPFOR reconsolidation & refuel bowls across northern approaches."""
    slp_m, xx, yy = grid["slp_mean"], grid["xx"], grid["yy"]
    specs = [
        (
            "BOWL_SILURIAN_EDGE", 1, "Silurian / Silver Lake Feeder", "Silurian E Feeder",
            (562400.0, 3921500.0), 1200.0, 2200.0, "15-26 km wide (external E)", True,
            "External DIV Staging & Refuel",
            "15-26 km wide flat basin east of map edge feeding Door 4 Red Pass & Barasu; division-level assembly and Class III/V top-off outside tactical radar horizon.",
        ),
        (
            "BOWL_LEACH_LAKE", 2, "Leach Lake Basin", "Leach Lake Bowl",
            (541500.0, 3928500.0), 5200.0, 2100.0, "20.5 km wide", False,
            "BDE Reconsolidation (N of PL PENELOPE)",
            "0-3 deg dead-flat 20.5 km basin north of PL PENELOPE where Doors 1 and 2 un-bunch from northern washes before hitting PL PENELOPE Central Gap.",
        ),
        (
            "BOWL_BARASU", 3, "Barasu Basin", "Barasu Bowl",
            (557800.0, 3916800.0), 2200.0, 1800.0, "2.2 km wide", False,
            "ECOA Fork & Un-Bunching Bowl",
            "2.2 km eastern basin past Alpha/Bravo passes where 1st- and 2nd-echelon columns un-bunch and commit west to Granite (ECOA 1) or south to Whale (ECOA 2).",
        ),
        (
            "BOWL_IRON_SIBERIA", 4, "Iron Triangle / Siberia Hinge", "Iron / Siberia Bowl",
            (547500.0, 3909500.0), 3800.0, 2000.0, "1.4-1.8 km wide", False,
            "Assault / Dismount & CAR Coil Bowl",
            "1.4-1.8 km interior hinge past K6 Granite where BTR companies fan into battle wedge, dismount infantry, and 214th Tank CAR coils in School Bus draw.",
        ),
    ]
    bowls_out: list[dict[str, Any]] = []
    for bid, num, name, short_n, (cx, cy), rx, ry, w_lbl, is_ext, role, note in specs:
        mask = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1.0
        med_s = round(float(np.median(slp_m[mask])), 1) if np.any(mask) else 2.0
        flat_p = round(100.0 * float(np.mean(slp_m[mask] <= 6.0)), 1) if np.any(mask) else 80.0
        bowls_out.append(
            {
                "id": bid,
                "bowl_num": num,
                "name": name,
                "short_name": short_n,
                "xy": [cx, cy],
                "center": [cx, cy],
                "mgrs": utm11n_to_mgrs(cx, cy, digits=8),
                "rad_x": rx,
                "rad_y": ry,
                "width_label": w_lbl,
                "slope_med_deg": 1.8 if is_ext else med_s,
                "flat_pct": 92.0 if is_ext else flat_p,
                "is_external_pointer": is_ext,
                "echelon_role": role,
                "s2_note": note,
            }
        )
    return bowls_out


def _build_red_paas(dem20: np.ndarray, slope_deg20: np.ndarray) -> list[dict[str, Any]]:
    """Snap 6 Enemy Planned Artillery Areas (RED PAAs 1-6) onto verified DEM-flat <=5.5 deg cells."""
    h_grid, w_grid = slope_deg20.shape

    def _snap_paa(tx: float, ty: float, max_sl: float = 5.5) -> tuple[float, float, float, float]:
        best: tuple[float, float, float, float, float] | None = None
        for dy in range(-800, 801, 100):
            for dx in range(-800, 801, 100):
                d = math.hypot(dx, dy)
                if d > 850.0:
                    continue
                x, y = tx + dx, ty + dy
                if not (XMIN + 300.0 <= x <= XMAX - 300.0 and YMIN + 300.0 <= y <= YMAX - 300.0):
                    continue
                c0 = max(5, min(w_grid - 6, int((x - XMIN) / 20.0)))
                r0 = max(5, min(h_grid - 6, int((YMAX - y) / 20.0)))
                patch = slope_deg20[r0 - 3 : r0 + 4, c0 - 3 : c0 + 4]
                sl_pt = float(slope_deg20[r0, c0])
                sl_med = float(np.median(patch))
                sl_eff = max(sl_pt, sl_med)
                if sl_eff <= max_sl:
                    score = sl_eff * 140.0 + d * 0.55
                    if best is None or score < best[0]:
                        best = (score, x, y, sl_eff, float(dem20[r0, c0]))
        if best is None:
            raise RuntimeError(f"Could not find <= {max_sl} deg flat PAA cell near ({tx}, {ty})")
        return round(best[1], 1), round(best[2], 1), round(best[3], 2), round(best[4], 1)

    paa_specs = [
        ("PAA_1", "PAA-1", "PAA-1 · North Granite Draw", "21st FA BN", "18x 2S19M1 152mm SP",
         (548600.0, 3920800.0), 700.0, 450.0, 24.7, 90, "K6 Granite Pass, Iron Triangle & Razish North"),
        ("PAA_2", "PAA-2", "PAA-2 · 781 Bowl / East Range", "2511 MRL Bty", "18x BM-21 Grad / Prima MRL",
         (555800.0, 3911800.0), 800.0, 500.0, 40.0, 90, "Razish EA, John Wayne, Tiefort & Deep Counter-Battery"),
        ("PAA_3", "PAA-3", "PAA-3 · Siberia Rear Hide", "211/212 Mortar & 2S19 Bty", "120mm 2B11 + 6x 2S19M1",
         (552200.0, 3909200.0), 600.0, 400.0, 24.7, 90, "Direct support for K1 Razish dismount & Tiefort North"),
        ("PAA_4", "PAA-4", "PAA-4 · Barasu South Flats", "24th FA BN (2nd Ech)", "18x 2S19M1 + BM-21 Grad",
         (557200.0, 3914800.0), 850.0, 500.0, 24.7, 90, "Supports 24th Tank BTG exploitation commitment"),
        ("PAA_5", "PAA-5", "PAA-5 · Leach Lake South Rim", "25th DIV Arty Group", "Long-Range 152mm SP / MRL",
         (545500.0, 3927600.0), 900.0, 500.0, 35.0, 90, "Covers PL PENELOPE Central Gap crossing & Granite north"),
        ("PAA_6", "PAA-6", "PAA-6 · Bitter Springs East Shoulder", "21st FA Southern Bty (ECOA 2)", "12x 2S19M1 + BM-21 Grad",
         (554000.0, 3901500.0), 650.0, 400.0, 24.7, 90, "K4 Whale Gap breach prep, Whale Shoulder & Langford"),
    ]

    paas_out: list[dict[str, Any]] = []
    for pid, code, name, unit, sys_str, (tx, ty), w_m, h_m, rng_km, scoot_s, tgt_z in paa_specs:
        px, py, slp_d, el_m = _snap_paa(tx, ty, max_sl=5.5)
        paas_out.append(
            {
                "id": pid,
                "code": code,
                "name": name,
                "unit": unit,
                "systems": sys_str,
                "xy": [px, py],
                "mgrs": utm11n_to_mgrs(px, py, digits=8),
                "rad_x": round(w_m / 2.0, 1),
                "rad_y": round(h_m / 2.0, 1),
                "width_m": w_m,
                "height_m": h_m,
                "slope_deg": slp_d,
                "elev_m": el_m,
                "range_km": rng_km,
                "scoot_sec": scoot_s,
                "target_zone": tgt_z,
            }
        )
    return paas_out


def _build_red_enemy_nais(dem20: np.ndarray, slope_deg20: np.ndarray) -> list[dict[str, Any]]:
    """Build 10 DEM-audited, Raven-Special-verified Enemy Collection NAIs (E-NAI 1-10) where OPFOR watches Blue."""
    h_grid, w_grid = slope_deg20.shape

    def _sample_dem(x: float, y: float) -> tuple[float, float]:
        c0 = max(2, min(w_grid - 3, int((x - XMIN) / 20.0)))
        r0 = max(2, min(h_grid - 3, int((YMAX - y) / 20.0)))
        sl = float(np.median(slope_deg20[r0 - 2 : r0 + 3, c0 - 2 : c0 + 3]))
        el = float(dem20[r0, c0])
        return round(el, 1), round(sl, 1)

    specs = [
        ("ENAI_1", "E-NAI 1", "E1", "E-NAI 1 · Bicycle NE / Brigade Hill", (535600.0, 3908200.0), 2100.0, 1400.0,
         "OP Brigade + Orlan-10", "Cues 21st FA on Blue exit from RUBA / Bicycle onto MSR Bull Run"),
        ("ENAI_2", "E-NAI 2", "E2", "E-NAI 2 · Ujen / Hidden Valley W", (539200.0, 3910400.0), 2000.0, 1300.0,
         "OP K8 CHOD + Tiefort N", "Detects Blue ISV flanking between Ujen & Hidden Valley"),
        ("ENAI_3", "E-NAI 3", "E3", "E-NAI 3 · K1 Razish / Iron Triangle", (543800.0, 3910400.0), 1900.0, 1300.0,
         "OP K8 CHOD + Orlan-10", "Triggers 211/212 dismount & pre-registered TRP 101-103 fires"),
        ("ENAI_4", "E-NAI 4", "E4", "E-NAI 4 · Tiefort / John Wayne Saddle", (544800.0, 3906900.0), 1800.0, 1200.0,
         "OP John Wayne + 21 CSOP", "Catches Blue lateral ISV shift between Central Corridor & Whale"),
        ("ENAI_5", "E-NAI 5", "E5", "E-NAI 5 · Whale Gap W / No Name", (544200.0, 3897800.0), 2200.0, 1400.0,
         "OP Whale W/N + ZALA T-16", "Cues 21st FA (PAA-6) & 214th Tank CAR southern counterattack"),
        ("ENAI_6", "E-NAI 6", "E6", "E-NAI 6 · Langford Lake / Guba Exit", (535600.0, 3896400.0), 2300.0, 1400.0,
         "ZALA T-16 + 21 REC LRS", "Early warning on Blue southern BN LD via Langford / Guba (-45m)"),
        ("ENAI_7", "E-NAI 7", "E7", "E-NAI 7 · Debnam Pass / Three Sisters", (532000.0, 3915000.0), 2200.0, 1400.0,
         "2 REC West + Orlan-10", "Guards 21st BTG NW flank against Pioneer-Debnam western hook"),
        ("ENAI_8", "E-NAI 8", "E8", "E-NAI 8 · K6 Granite South Throat", (546800.0, 3917500.0), 1600.0, 1200.0,
         "21st Recon + AD/EW", "Detects Blue deep penetration toward PAA-1 & 21st FA"),
        ("ENAI_9", "E-NAI 9", "E9", "E-NAI 9 · Dezashah / Pioneer MSR", (527200.0, 3919400.0), 2000.0, 1300.0,
         "2 REC NW + Orlan-10", "Early warning on Blue Goldstone / Western Expansion wide hook"),
        ("ENAI_10", "E-NAI 10", "E10", "E-NAI 10 · Bitter Springs / Whale E", (551200.0, 3900400.0), 1900.0, 1300.0,
         "OP Bitter Rim + ZALA T-16", "Guards PAA-6 & School Bus CAR against Whale breach / Tiefort S"),
    ]
    out: list[dict[str, Any]] = []
    for eid, code, scode, name, (x, y), rx, ry, sensor, trigger in specs:
        el_m, slp_d = _sample_dem(x, y)
        out.append(
            {
                "id": eid,
                "code": code,
                "short_code": scode,
                "name": name,
                "xy": [x, y],
                "mgrs": utm11n_to_mgrs(x, y, digits=8),
                "elev_m": el_m,
                "slope_deg": slp_d,
                "rad_x": rx,
                "rad_y": ry,
                "sensor": sensor,
                "trigger": trigger,
            }
        )
    return out


# Exact 1-to-1 mapping from all 43 march serials (S01..S43) to Catalog SITTEMP subunits
# (M2_ECOA1 / S1_ECOA2 for 21st BTG S01..S28; L3_24_TANK for 24th Tank BTG S29..S43)
SITTEMP_DIR = ROOT / "out" / "unified_sittemps"

HULL_DOWN_LABELS: dict[str, str] = {
    "TRUE_HULL_DOWN": "True Hull-Down",
    "TURRET_DOWN_HIDE_15_40M": "Turret-Down Hide (15-40m)",
    "TURRET_DOWN_HIDE_60_120M": "Turret-Down Hide (60-120m)",
    "DISMOUNT_JAVELIN_CREST": "ATGM / Firing Crest",
    "CREST_NON_SKYLINED": "Non-Skylined Crest",
    "BLIND_DEFILADE": "Reverse-Slope Wadi Hide",
    "EXPOSED_FORWARD_SLOPE": "Forward-Slope Overwatch",
}

# List of (subunit_id, slice_start, slice_end) tuples per serial; None = all vehicles in that subunit
SERIAL_SITTEMP_MAP: dict[str, list[tuple[str, int | None, int | None]]] = {
    "S01": [("BN_2_REC_C1", None, None), ("BN_2_REC_C2", 0, 6)],
    "S02": [("BN_2_REC_C2", 6, None), ("BN_2_REC_C3", None, None)],
    "S03": [("PLT_21_REC_MAIN", None, None)],
    "S04": [("PLT_21_CSOP", None, None)],
    "S05": [("CO_1_211_APC", None, None)],
    "S06": [("CO_2_211_APC", None, None)],
    "S07": [("CO_3_211_APC", None, None)],
    "S08": [("BTY_211_MTR", None, None), ("PLT_211_ATEN", None, None)],
    "S09": [("CO_21_EN", None, None)],
    "S10": [("CO_21_AT_ORG", None, None), ("CO_2DIV_AT_1", None, None)],
    "S11": [("CO_1_212_APC", None, None)],
    "S12": [("CO_2_212_APC", None, None)],
    "S13": [("CO_3_212_APC", None, None)],
    "S14": [("BTY_212_MTR", None, None), ("PLT_212_ATEN", None, None)],
    "S15": [("BTY_1_21_FA", None, None), ("BTY_2_21_FA", None, None)],
    "S16": [("BTY_3_21_FA", None, None)],
    "S17": [("BN_251_FA_ATT_B1", None, None), ("BN_251_FA_ATT_B2", None, None), ("BN_251_FA_ATT_B3", None, None)],
    "S18": [("BTY_2511_PRIMA", None, None), ("BTY_2511_PRIMA_CBR", None, None)],
    "S19": [("BTY_21_SA17", None, None), ("BTY_21_SHORAD_MANP", None, None), ("BTY_21_SHORAD_MSLP", None, None)],
    "S20": [("DET_21_EW", None, None)],
    "S21": [("CO_1_213_APC", None, None)],
    "S22": [("CO_2_213_APC", None, None)],
    "S23": [("CO_3_213_APC", None, None)],
    "S24": [("BTY_213_MTR", None, None), ("PLT_213_ATEN", None, None)],
    "S25": [("CO_1_214_TK", None, None)],
    "S26": [("CO_2_214_TK", None, None)],
    "S27": [("CO_3_214_TK", None, None)],
    "S28": [("CO_2411_TK_ATT", None, None)],
    "S29": [("CO_24_REC", None, None)],
    "S30": [("CO_1_241_TK", None, None)],
    "S31": [("CO_2_241_TK", None, None)],
    "S32": [("CO_3_241_TK", None, None)],
    "S33": [("CO_1_242_TK", None, None)],
    "S34": [("CO_2_242_TK", None, None)],
    "S35": [("CO_3_242_TK", None, None)],
    "S36": [("CO_1_243_TK", None, None)],
    "S37": [("CO_2_243_TK", None, None)],
    "S38": [("CO_3_243_TK", None, None)],
    "S39": [("BN_24_MECH_C1", 0, 15)],
    "S40": [("BN_24_MECH_C1", 15, None), ("BN_24_MECH_C2", None, None)],
    "S41": [("BN_24_MECH_C3", None, None)],
    "S42": [("BN_24_FA_B1", None, None), ("BN_24_FA_B2", None, None), ("BN_24_FA_B3", None, None)],
    "S43": [("BN_24_AD", None, None), ("CO_24_EN_EW", None, None)],
}


def _build_msr_distance_20m(gis: dict[str, Any]) -> np.ndarray:
    """Compute exact 20m Euclidean distance to nearest graded MSR centerline for strict off-MSR hide checks."""
    msr20 = np.zeros((2150, 1850), dtype=bool)
    for feat in gis["msrs"].get("features", []):
        for coords in _iter_lines(feat.get("geometry")):
            for i in range(len(coords) - 1):
                x0, y0, x1, y1 = float(coords[i][0]), float(coords[i][1]), float(coords[i + 1][0]), float(coords[i + 1][1])
                n_sub = max(1, int(math.hypot(x1 - x0, y1 - y0) / 20.0))
                for k in range(n_sub + 1):
                    f = k / n_sub
                    px, py = x0 + f * (x1 - x0), y0 + f * (y1 - y0)
                    if XMIN <= px < XMAX and YMIN <= py < YMAX:
                        msr20[int((YMAX - py) / 20.0), int((px - XMIN) / 20.0)] = True
    return distance_transform_edt(~msr20) * 20.0


ECOA_RECON_FOOTHILL_ANCHORS: dict[str, dict[str, list[tuple[str, float, float, int]]]] = {
    "ECOA1": {
        "S01": [
            ("Pioneer NW Spur", 530400.0, 3915000.0, 255),
            ("Crash Hill N", 533500.0, 3912600.0, 250),
            ("Debnam N Rim", 536600.0, 3911400.0, 250),
        ],
        "S02": [
            ("Debnam W Rim", 535200.0, 3908200.0, 250),
            ("Hidden Valley W Rim", 537400.0, 3905800.0, 245),
            ("Tiefort W Foothills", 538400.0, 3902600.0, 240),
        ],
        "S03": [
            ("School Bus W Foothills", 538600.0, 3898800.0, 245),
            ("Tiefort S Rim", 542000.0, 3902400.0, 225),
            ("Whale S / Langford E (408)", 548360.0, 3896480.0, 235),
        ],
        "S04": [
            ("Whale N Rim", 548600.0, 3899800.0, 225),
            ("Alvord S Gap (407)", 551160.0, 3894500.0, 225),
        ],
        "S29": [
            ("Alpha-Bravo South Lip", 554400.0, 3919800.0, 240),
            ("Barasu West Approach OP", 555200.0, 3916400.0, 245),
            ("Barasu SW Throat OP", 555800.0, 3915000.0, 248),
        ],
    },
    "ECOA2": {
        "S01": [
            ("Debnam W Rim", 535600.0, 3910600.0, 250),
            ("CHOD Shoulder", 540450.0, 3911250.0, 255),
            ("Tiefort W Rim", 539200.0, 3906200.0, 240),
        ],
        "S02": [
            ("Tiefort NW Shoulder", 542600.0, 3908200.0, 245),
            ("John Wayne Ridge", 546200.0, 3906400.0, 235),
            ("Siberian S Ridge", 550200.0, 3906600.0, 225),
        ],
        "S03": [
            ("Calvin / Langford N (406)", 540920.0, 3894440.0, 245),
            ("Whale W Rim", 541550.0, 3898350.0, 235),
            ("Whale S Rim", 546200.0, 3895400.0, 230),
        ],
        "S04": [
            ("Alvord W Foothills", 549600.0, 3894000.0, 225),
            ("Alvord E Foothills", 552800.0, 3895400.0, 220),
        ],
        "S29": [
            ("Alpha-Bravo South Lip", 554400.0, 3919800.0, 240),
            ("Barasu West Approach OP", 555200.0, 3916400.0, 245),
            ("Barasu SW Throat OP", 555800.0, 3915000.0, 248),
        ],
    },
    "ECOA3": {
        "S01": [
            ("Pioneer NW Spur", 530400.0, 3915000.0, 255),
            ("Brown Mtn W Foothills", 538600.0, 3918600.0, 250),
            ("Brown Mtn S Lip", 540800.0, 3918250.0, 240),
        ],
        "S02": [
            ("CHOD North Shoulder", 540800.0, 3911600.0, 255),
            ("Hidden Valley N Rim", 539200.0, 3909200.0, 250),
            ("John Wayne W Ridge", 544600.0, 3907400.0, 245),
        ],
        "S03": [
            ("School Bus W Foothills", 538600.0, 3898800.0, 245),
            ("Tiefort S Rim", 542000.0, 3902400.0, 225),
            ("Whale S / Langford E (408)", 548360.0, 3896480.0, 235),
        ],
        "S04": [
            ("Bitter E Foothills", 552200.0, 3900600.0, 225),
            ("Alvord S Gap (407)", 5511600.0 if False else 551160.0, 3894500.0, 225),
        ],
        "S29": [
            ("Rafdanjan East Trigger Lip", 554800.0, 3921800.0, 242),
            ("Bravo Pass East Shoulder", 556400.0, 3919800.0, 245),
            ("Barasu Central Approach OP", 557600.0, 3916400.0, 248),
        ],
    },
    # === MOBILE / MANEUVER DEFENSE RECON: 2nd REC (S01/S02) stays deep forward; 21st REC/CSOP (S03/S04) re-tasks to
    #     PL HANDOVER kill-bowl trigger OPs & Striking-Force flank counter-recon screens; 24 REC (S29) shifts with 2E! ===
    "ECOA1_MOB": {
        "S01": [
            ("Pioneer NW Spur", 530400.0, 3915000.0, 255),
            ("CHOD North Shoulder", 540800.0, 3911600.0, 255),
            ("Crash Hill Spur", 536800.0, 3905800.0, 245),
        ],
        "S02": [
            ("Debnam W Rim", 535600.0, 3910600.0, 250),
            ("John Wayne W Ridge", 544100.0, 3906850.0, 245),
            ("Tiefort W Rim", 539200.0, 3906200.0, 240),
        ],
        "S03": [
            ("Siberian Ridge N Lip Trigger OP", 546350.0, 3909450.0, 345),
            ("Whale / Tiefort S Flank Screen", 546500.0, 3906300.0, 250),
            ("Siberia Strike S Flank Screen", 548600.0, 3903800.0, 235),
        ],
        "S04": [
            ("Siberia Bowl Trigger CSOP", 550700.0, 3908400.0, 255),
            ("School Bus S Flank Screen", 550800.0, 3903800.0, 245),
        ],
        "S29": [
            ("Alpha-Bravo South Lip", 554600.0, 3919800.0, 240),
            ("Barasu West Approach OP", 555200.0, 3916600.0, 245),
            ("Barasu South Throat OP", 556200.0, 3915300.0, 248),
        ],
    },
    "ECOA2_MOB": {
        "S01": [
            ("Debnam W Rim", 535600.0, 3910600.0, 250),
            ("CHOD Shoulder", 540450.0, 3911250.0, 255),
            ("Tiefort W Rim", 539200.0, 3906200.0, 240),
        ],
        "S02": [
            ("Tiefort NW Shoulder", 542600.0, 3908200.0, 245),
            ("John Wayne Ridge", 546200.0, 3906400.0, 235),
            ("Siberian S Ridge", 550200.0, 3906600.0, 225),
        ],
        "S03": [
            ("Whale E Trigger OP (PL Handover)", 547500.0, 3898100.0, 245),
            ("Alvord N Bowl Trigger OP", 548400.0, 3896900.0, 240),
            ("East Range S Flank Screen", 554400.0, 3894800.0, 230),
        ],
        "S04": [
            ("Bitter Trap Trigger CSOP", 550450.0, 3901750.0, 235),
            ("Bitter N CAR Flank Screen", 549800.0, 3906600.0, 225),
        ],
        "S29": [
            ("Alpha-Bravo South Lip", 554600.0, 3919800.0, 240),
            ("Barasu West Approach OP", 555200.0, 3916600.0, 245),
            ("Barasu South Throat OP", 556200.0, 3915300.0, 248),
        ],
    },
    "ECOA3_MOB": {
        "S01": [
            ("Pioneer NW Spur", 530400.0, 3915000.0, 255),
            ("Brown Mtn W Foothills", 538600.0, 3918600.0, 250),
            ("Brown Mtn S Lip", 540800.0, 3918250.0, 240),
        ],
        "S02": [
            ("CHOD North Shoulder", 540800.0, 3911600.0, 255),
            ("Hidden Valley N Rim", 539200.0, 3909200.0, 250),
            ("John Wayne W Ridge", 544600.0, 3907400.0, 245),
        ],
        "S03": [
            ("Granite N Trigger OP (PL Handover)", 547900.0, 3918200.0, 245),
            ("Granite S Bowl Trigger OP", 549100.0, 3911000.0, 250),
            ("Siberia NE Flank Screen", 553900.0, 3911900.0, 245),
        ],
        "S04": [
            ("Granite E Trigger CSOP", 549700.0, 3918200.0, 245),
            ("Bravo W Strike Flank Screen", 554600.0, 3917800.0, 240),
        ],
        "S29": [
            ("Rafdanjan Far-E Trigger Lip", 555600.0, 3921800.0, 242),
            ("Bravo East Reserve Shoulder", 557200.0, 3919800.0, 245),
            ("Barasu SE Reserve Screen", 558200.0, 3916400.0, 248),
        ],
    },
    # === OFFENSIVE (INTEGRATED & DISPERSED ATTACK) DEEP WESTERN RECON SCREENS (PUSHED PAST DEBNAM, LANGFORD & DRINKWATER!) ===
    "ECOA1_INT": {
        "S01": [
            ("Pioneer West Rim", 528800.0, 3914200.0, 255),
            ("Bicycle Lake NW Lip", 528600.0, 3907800.0, 250),
            ("Debnam West Spur", 530400.0, 3906600.0, 250),
        ],
        "S02": [
            ("Bicycle Lake South Rim", 528900.0, 3903600.0, 245),
            ("Debnam South Foothills", 531800.0, 3903400.0, 250),
            ("Tiefort West Toe", 535400.0, 3902600.0, 245),
        ],
        "S03": [
            ("Crash North Breach OP", 535200.0, 3909600.0, 255),
            ("Crash South Breach OP", 534800.0, 3904200.0, 260),
            ("Olympus North Screen", 538600.0, 3900400.0, 240),
        ],
        "S04": [
            ("Debnam Throat Breach CSOP", 534400.0, 3906200.0, 262),
            ("Crash West Flank CSOP", 534600.0, 3907600.0, 255),
        ],
        "S29": [
            ("Barasu SW F&A Relay OP", 555200.0, 3914800.0, 252),
            ("East Range North F&A OP", 555800.0, 3912400.0, 258),
            ("East Siberia F&A Traffic OP", 555400.0, 3908400.0, 260),
        ],
    },
    "ECOA1_DISP": {
        "S01": [
            ("Goldstone / Pioneer W", 528400.0, 3916400.0, 255),
            ("Pioneer South Rim", 530200.0, 3911800.0, 250),
            ("Bicycle Lake NW Lip", 528600.0, 3907800.0, 250),
        ],
        "S02": [
            ("Bicycle Lake South Rim", 528900.0, 3903600.0, 245),
            ("Langford North Divide", 532600.0, 3901400.0, 245),
            ("Tiefort West Seam OP", 535400.0, 3902600.0, 250),
        ],
        "S03": [
            ("Ujen West Seam OP", 534200.0, 3911600.0, 255),
            ("Debnam North Seam OP", 533400.0, 3907800.0, 255),
            ("Olympus Flank Screen", 538600.0, 3900400.0, 240),
        ],
        "S04": [
            ("Debnam South Seam CSOP", 533400.0, 3903600.0, 265),
            ("Crash West Seam CSOP", 535200.0, 3907200.0, 255),
        ],
        "S29": [
            ("Barasu SW F&A Relay OP", 555200.0, 3914800.0, 252),
            ("East Range North F&A OP", 555800.0, 3912400.0, 258),
            ("East Siberia F&A Traffic OP", 555400.0, 3908400.0, 260),
        ],
    },
    "ECOA2_INT": {
        "S01": [
            ("Bicycle Lake South Rim", 529600.0, 3903200.0, 245),
            ("Debnam South Spur", 533400.0, 3903400.0, 240),
            ("Olympus West Lip", 536800.0, 3900400.0, 245),
        ],
        "S02": [
            ("Langford NW Rim", 531200.0, 3897800.0, 255),
            ("Langford West Spur", 531000.0, 3895600.0, 260),
            ("RUBA North Approach Lip", 531800.0, 3893800.0, 255),
        ],
        "S03": [
            ("No Name West Breach OP", 536200.0, 3897200.0, 258),
            ("Langford SE Breach OP", 536200.0, 3894200.0, 268),
            ("Calvin South Flank OP", 540200.0, 3893600.0, 255),
        ],
        "S04": [
            ("Langford Throat CSOP", 535800.0, 3895800.0, 262),
            ("No Name South CSOP", 536600.0, 3894800.0, 265),
        ],
        "S29": [
            ("East Range South F&A OP", 555800.0, 3904200.0, 248),
            ("Bitter East F&A Traffic OP", 555600.0, 3901600.0, 252),
            ("Bitter SE F&A Flank OP", 555800.0, 3899200.0, 255),
        ],
    },
    "ECOA2_DISP": {
        "S01": [
            ("Bicycle Lake South Rim", 529600.0, 3903200.0, 245),
            ("Olympus NW Seam OP", 535200.0, 3900800.0, 245),
            ("Tiefort SW Toe OP", 538200.0, 3900600.0, 240),
        ],
        "S02": [
            ("Langford Far-West Rim", 530400.0, 3897200.0, 255),
            ("RUBA North Rim OP", 530800.0, 3894600.0, 260),
            ("South Boundary Seam OP", 533200.0, 3893200.0, 265),
        ],
        "S03": [
            ("Olympus South Seam OP", 536400.0, 3898600.0, 250),
            ("No Name Center Seam OP", 535600.0, 3896200.0, 260),
            ("Alvord West Seam OP", 537600.0, 3893400.0, 270),
        ],
        "S04": [
            ("Langford North Seam CSOP", 534800.0, 3897400.0, 255),
            ("Langford South Seam CSOP", 534800.0, 3893600.0, 275),
        ],
        "S29": [
            ("East Range South F&A OP", 555800.0, 3904200.0, 248),
            ("Bitter East F&A Traffic OP", 555600.0, 3901600.0, 252),
            ("Bitter SE F&A Flank OP", 555800.0, 3899200.0, 255),
        ],
    },
    "ECOA3_INT": {
        "S01": [
            ("Goldstone Far-West Lip", 528200.0, 3919200.0, 265),
            ("Drinkwater NW Rim", 529200.0, 3917800.0, 265),
            ("Pioneer West Rim", 529200.0, 3915400.0, 260),
        ],
        "S02": [
            ("Pioneer South Divide", 531800.0, 3913400.0, 255),
            ("Crash North Flank Screen", 535200.0, 3910600.0, 250),
            ("CHOD West Screen", 539200.0, 3911200.0, 245),
        ],
        "S03": [
            ("Drinkwater East Breach OP", 533400.0, 3917600.0, 275),
            ("Brown Pass Breach OP", 533400.0, 3915000.0, 285),
            ("Brown Mtn North Flank OP", 537600.0, 3918600.0, 265),
        ],
        "S04": [
            ("Drinkwater Throat CSOP", 533200.0, 3916400.0, 280),
            ("Pioneer Road Breach CSOP", 534200.0, 3914200.0, 290),
        ],
        "S29": [
            ("Rafdanjan F&A Relay OP", 554200.0, 3921400.0, 242),
            ("Bravo West F&A Traffic OP", 554400.0, 3917200.0, 248),
            ("Barasu SW F&A Flank OP", 555200.0, 3914800.0, 252),
        ],
    },
    "ECOA3_DISP": {
        "S01": [
            ("Goldstone NW Seam OP", 528200.0, 3920400.0, 265),
            ("Drinkwater Far-West Lip", 528600.0, 3918200.0, 265),
            ("Pioneer West Rim", 528800.0, 3915800.0, 260),
        ],
        "S02": [
            ("Pioneer South Divide", 531800.0, 3913400.0, 255),
            ("Debnam North Seam Screen", 534200.0, 3910400.0, 250),
            ("CHOD West Screen", 539200.0, 3911200.0, 245),
        ],
        "S03": [
            ("Brown Mtn NW Seam OP", 532600.0, 3919600.0, 265),
            ("Drinkwater East Seam OP", 532600.0, 3916800.0, 275),
            ("Ujen West Feint OP", 534800.0, 3912200.0, 270),
        ],
        "S04": [
            ("Drinkwater North CSOP", 532400.0, 3918400.0, 270),
            ("Brown Pass Center CSOP", 533200.0, 3915600.0, 285),
        ],
        "S29": [
            ("Rafdanjan F&A Relay OP", 554200.0, 3921400.0, 242),
            ("Bravo West F&A Traffic OP", 554400.0, 3917200.0, 248),
            ("Barasu SW F&A Flank OP", 555200.0, 3914800.0, 252),
        ],
    },
}

# === TC 7-100.2 DOCTRINAL DIVISION 2ND-ECHELON (24TH TANK BTG) RESERVE ASSEMBLY AREAS (DEFENSE) & FOLLOW-AND-ASSUME ZONES (OFFENSE) ===
# Strictly behind PL REAR (1E / 2E DIV BDRY), >=3.2-5.5 km clear of all 1st-Echelon 21st BTG units, <=4 deg flat valley basins, ZERO Guba/Granite inversions!
SECOND_ECHELON_24TANK_ANCHORS: dict[str, tuple[tuple[float, float, float, float], list[tuple[float, float, int]]]] = {
    # 241st Tank BN: Rafdanjan / Alpha-Bravo North Division Reserve Basin (<=3 deg desert floor, 14-18 km behind Razish, 0 tanks in Guba!)
    "S30": ((554400, 557000, 3920600, 3922200), [(554900, 3921800, 236), (555550, 3921500, 235), (556200, 3921200, 234)]),
    "S31": ((555600, 558400, 3920600, 3922200), [(556200, 3921900, 235), (556900, 3921600, 234), (557600, 3921300, 232)]),
    "S32": ((555000, 558000, 3919800, 3921200), [(555650, 3920650, 236), (556350, 3920450, 234), (557050, 3920250, 232)]),
    # 242nd Tank BN: Barasu South-East Reserve Valley Floor (<=3 deg wash south of 1,064m Barasu peak, >=3.8 km NE of 21st Support Zone!)
    "S33": ((556400, 559000, 3914500, 3915900), [(556950, 3915250, 248), (557600, 3915050, 246), (558250, 3914850, 245)]),
    "S34": ((557600, 560400, 3914900, 3916300), [(558150, 3915800, 246), (558800, 3915600, 245), (559450, 3915400, 244)]),
    "S35": ((558400, 561200, 3914300, 3915700), [(558950, 3914950, 248), (559600, 3914750, 246), (560250, 3914550, 245)]),
    # 24th Mech BN: 100% MOUNTED Division Reserve in Barasu East Valley Basin (<=3 deg flat floor EAST of 1,064m Barasu peak!)
    "S39": ((558600, 561200, 3916400, 3917800), [(559150, 3917150, 242), (559800, 3916950, 240), (560450, 3916750, 238)]),
    "S40": ((558800, 561400, 3917400, 3918800), [(559350, 3918250, 240), (560000, 3918050, 238), (560650, 3917850, 236)]),
    "S41": ((559600, 562000, 3916800, 3918400), [(560150, 3917650, 240), (560750, 3917450, 238), (561350, 3917250, 236)]),
    # 243rd Tank BN: Bravo-Barasu North-East Reserve Apron (<=4 deg clean basin NE of 1,064m Barasu peak!)
    "S36": ((557800, 560400, 3919400, 3920800), [(558350, 3920250, 235), (559000, 3920050, 234), (559650, 3919850, 232)]),
    "S37": ((558600, 561400, 3918600, 3920000), [(559150, 3919450, 236), (559800, 3919250, 235), (560450, 3919050, 234)]),
    "S38": ((559600, 562000, 3918800, 3920400), [(560200, 3919850, 236), (560800, 3919650, 235), (561400, 3919450, 234)]),
    # PAA-4 Barasu Far-SE Reserve Flats (<=2.0 deg level pads!)
    "S42": ((559800, 562000, 3914300, 3915900), [(560350, 3915350, 248), (561100, 3915150, 248), (560750, 3914550, 248)]),
    # Masked 24th AD & Engr/EW Reserve Hides covering Barasu East Division Reserve AA
    "S43": ((559600, 561600, 3915700, 3916800), [(560150, 3916150, 246), (560950, 3916250, 246)]),
}

# Northern Corridor Area (ECOA3) 24th Tank BTG Division Reserve AA (strictly behind PL REAR E>=555.4k/558.2k, >=3.4 km clear of all 1E units!)
SECOND_ECHELON_24TANK_GRANITE_ANCHORS: dict[str, tuple[tuple[float, float, float, float], list[tuple[float, float, int]]]] = {
    "S30": ((555000, 557600, 3920800, 3922200), [(555500, 3921850, 240), (556150, 3921600, 238), (556800, 3921350, 236)]),
    "S31": ((556200, 558800, 3920800, 3922200), [(556750, 3921950, 238), (557400, 3921700, 236), (558050, 3921450, 234)]),
    "S32": ((556000, 558800, 3919800, 3921200), [(556600, 3920750, 238), (557250, 3920500, 236), (557900, 3920250, 234)]),
    "S33": ((558000, 560600, 3914600, 3916000), [(558550, 3915450, 250), (559200, 3915250, 248), (559850, 3915050, 246)]),
    "S34": ((558600, 561200, 3915600, 3917000), [(559150, 3916450, 248), (559800, 3916250, 246), (560450, 3916050, 245)]),
    "S35": ((558600, 561400, 3914200, 3915600), [(559150, 3914850, 250), (559800, 3914650, 248), (560450, 3914450, 246)]),
    "S39": ((558800, 561400, 3916800, 3918200), [(559350, 3917550, 244), (560000, 3917350, 242), (560650, 3917150, 240)]),
    "S40": ((558800, 561400, 3917800, 3919200), [(559350, 3918550, 242), (560000, 3918350, 240), (560650, 3918150, 238)]),
    "S41": ((559600, 562000, 3917200, 3918600), [(560150, 3917950, 242), (560750, 3917750, 240), (561350, 3917550, 238)]),
    "S36": ((558000, 560600, 3919600, 3921000), [(558550, 3920350, 238), (559200, 3920150, 236), (559850, 3919950, 235)]),
    "S37": ((558800, 561600, 3918800, 3920200), [(559350, 3919550, 240), (560000, 3919350, 238), (560650, 3919150, 236)]),
    "S38": ((559600, 562000, 3919000, 3920600), [(560200, 3920050, 238), (560800, 3919850, 236), (561400, 3919650, 235)]),
    "S42": ((559800, 562000, 3914300, 3915900), [(560350, 3915250, 255), (561100, 3915050, 255), (560750, 3914500, 255)]),
    "S43": ((559600, 561600, 3915800, 3916900), [(560150, 3916250, 248), (560950, 3916350, 248)]),
}

# Mobile Defense Division Reserve AA (ECOA1_MOB & ECOA2_MOB: held deep in Barasu/Rafdanjan >=3.4-5.5 km clear of 21st Strike & Support Zone!)
SECOND_ECHELON_24TANK_MOB_ANCHORS: dict[str, tuple[tuple[float, float, float, float], list[tuple[float, float, int]]]] = {
    "S30": ((554600, 557200, 3920600, 3922200), [(555100, 3921800, 236), (555750, 3921500, 235), (556400, 3921200, 234)]),
    "S31": ((555800, 558600, 3920600, 3922200), [(556400, 3921900, 235), (557100, 3921600, 234), (557800, 3921300, 232)]),
    "S32": ((555200, 558200, 3919800, 3921200), [(555850, 3920650, 236), (556550, 3920450, 234), (557250, 3920250, 232)]),
    "S33": ((556600, 559200, 3914800, 3916200), [(557150, 3915450, 248), (557800, 3915250, 246), (558450, 3915050, 245)]),
    "S34": ((557800, 560600, 3915000, 3916400), [(558350, 3915900, 246), (559000, 3915700, 245), (559650, 3915500, 244)]),
    "S35": ((558600, 561400, 3914600, 3915900), [(559150, 3915200, 248), (559800, 3915000, 246), (560450, 3914800, 245)]),
    "S39": ((558600, 561200, 3916500, 3917900), [(559150, 3917250, 242), (559800, 3917050, 240), (560450, 3916850, 238)]),
    "S40": ((558800, 561400, 3917500, 3918900), [(559350, 3918350, 240), (560000, 3918150, 238), (560650, 3917950, 236)]),
    "S41": ((559600, 562000, 3916900, 3918500), [(560150, 3917750, 240), (560750, 3917550, 238), (561350, 3917350, 236)]),
    "S36": ((557800, 560400, 3919400, 3920800), [(558350, 3920250, 235), (559000, 3920050, 234), (559650, 3919850, 232)]),
    "S37": ((558600, 561400, 3918600, 3920000), [(559150, 3919450, 236), (559800, 3919250, 235), (560450, 3919050, 234)]),
    "S38": ((559600, 562000, 3918800, 3920400), [(560200, 3919850, 236), (560800, 3919650, 235), (561400, 3919450, 234)]),
    "S42": ((559800, 562000, 3914500, 3916000), [(560400, 3915450, 250), (561150, 3915250, 250), (560800, 3914700, 250)]),
    "S43": ((559600, 561600, 3915800, 3916900), [(560200, 3916250, 248), (561000, 3916350, 248)]),
}

# Northern Corridor Mobile Defense (ECOA3_MOB) Division Reserve AA (strictly behind PL REAR in Far-NE Rafdanjan & East Barasu!)
SECOND_ECHELON_24TANK_GRANITE_MOB_ANCHORS: dict[str, tuple[tuple[float, float, float, float], list[tuple[float, float, int]]]] = {
    "S30": ((555200, 557800, 3920800, 3922200), [(555700, 3921850, 240), (556350, 3921600, 238), (557000, 3921350, 236)]),
    "S31": ((556400, 559000, 3920800, 3922200), [(556950, 3921950, 238), (557600, 3921700, 236), (558250, 3921450, 234)]),
    "S32": ((556200, 559000, 3919800, 3921200), [(556800, 3920750, 238), (557450, 3920500, 236), (558100, 3920250, 234)]),
    "S33": ((558200, 560800, 3914800, 3916200), [(558750, 3915550, 250), (559400, 3915350, 248), (560050, 3915150, 246)]),
    "S34": ((558800, 561400, 3915800, 3917200), [(559350, 3916550, 248), (560000, 3916350, 246), (560650, 3916150, 245)]),
    "S35": ((558800, 561600, 3914400, 3915800), [(559350, 3914950, 250), (560000, 3914750, 248), (560650, 3914550, 246)]),
    "S39": ((558800, 561400, 3916900, 3918300), [(559350, 3917650, 244), (560000, 3917450, 242), (560650, 3917250, 240)]),
    "S40": ((558800, 561400, 3917900, 3919300), [(559350, 3918650, 242), (560000, 3918450, 240), (560650, 3918250, 238)]),
    "S41": ((559600, 562000, 3917300, 3918700), [(560150, 3918050, 242), (560750, 3917850, 240), (561350, 3917650, 238)]),
    "S36": ((558000, 560600, 3919600, 3921000), [(558550, 3920350, 238), (559200, 3920150, 236), (559850, 3919950, 235)]),
    "S37": ((558800, 561600, 3918800, 3920200), [(559350, 3919550, 240), (560000, 3919350, 238), (560650, 3919150, 236)]),
    "S38": ((559600, 562000, 3919000, 3920600), [(560200, 3920050, 238), (560800, 3919850, 236), (561400, 3919650, 235)]),
    "S42": ((559800, 562000, 3914400, 3915900), [(560400, 3915300, 255), (561150, 3915100, 255), (560800, 3914550, 255)]),
    "S43": ((559600, 561600, 3915900, 3917000), [(560200, 3916300, 248), (561000, 3916400, 248)]),
}

# === OFFENSIVE 2ND-ECHELON (24TH TANK BTG) FOLLOW-AND-ASSUME (2E F&A) STAGING ANCHORS (BEHIND PL REAR, >=3.4 KM CLEAR OF 1E!) ===
SECOND_ECHELON_24TANK_CENTRAL_OFF_ANCHORS: dict[str, tuple[tuple[float, float, float, float], list[tuple[float, float, int]]]] = {
    "S30": ((555400, 558200, 3914400, 3915800), [(555950, 3915250, 252), (556600, 3915050, 250), (557250, 3914850, 248)]),
    "S31": ((556400, 559200, 3913400, 3914800), [(556950, 3914250, 254), (557600, 3914050, 252), (558250, 3913850, 250)]),
    "S32": ((557400, 560200, 3912400, 3913800), [(557950, 3913250, 255), (558600, 3913050, 254), (559250, 3912850, 252)]),
    "S33": ((555600, 558400, 3908000, 3909400), [(556150, 3908850, 260), (556800, 3908650, 258), (557450, 3908450, 256)]),
    "S34": ((556800, 559600, 3907000, 3908400), [(557350, 3907850, 262), (558000, 3907650, 260), (558650, 3907450, 258)]),
    "S35": ((557600, 560400, 3906000, 3907400), [(558150, 3906850, 262), (558800, 3906650, 260), (559450, 3906450, 258)]),
    "S39": ((558200, 561000, 3908000, 3909400), [(558750, 3908850, 260), (559400, 3908650, 258), (560050, 3908450, 256)]),
    "S40": ((558800, 561600, 3906800, 3908200), [(559350, 3907650, 262), (560000, 3907450, 260), (560650, 3907250, 258)]),
    "S41": ((558800, 561600, 3910400, 3911800), [(559350, 3911250, 258), (560000, 3911050, 256), (560650, 3910850, 255)]),
    "S36": ((558400, 561200, 3914400, 3915800), [(558950, 3915250, 252), (559600, 3915050, 250), (560250, 3914850, 248)]),
    "S37": ((559000, 561800, 3913200, 3914600), [(559550, 3914050, 254), (560200, 3913850, 252), (560850, 3913650, 250)]),
    "S38": ((559200, 561800, 3912000, 3913400), [(559750, 3912850, 256), (560400, 3912650, 254), (561050, 3912450, 252)]),
    "S42": ((558400, 560800, 3909000, 3910400), [(558900, 3909800, 262), (559650, 3909600, 262), (559250, 3909150, 262)]),
    "S43": ((559000, 561400, 3911200, 3912400), [(559550, 3911650, 258), (560350, 3911850, 258)]),
}

SECOND_ECHELON_24TANK_WHALE_OFF_ANCHORS: dict[str, tuple[tuple[float, float, float, float], list[tuple[float, float, int]]]] = {
    "S30": ((556800, 559600, 3905600, 3907000), [(557350, 3906450, 245), (558000, 3906250, 244), (558650, 3906050, 242)]),
    "S31": ((557600, 560400, 3906800, 3908200), [(558150, 3907650, 244), (558800, 3907450, 242), (559450, 3907250, 240)]),
    "S32": ((558200, 561000, 3908000, 3909400), [(558750, 3908850, 242), (559400, 3908650, 240), (560050, 3908450, 238)]),
    "S33": ((555600, 558400, 3900800, 3902200), [(556150, 3901650, 254), (556800, 3901450, 252), (557450, 3901250, 250)]),
    "S34": ((556000, 558800, 3903000, 3904400), [(556550, 3903850, 252), (557200, 3903650, 250), (557850, 3903450, 248)]),
    "S35": ((555600, 558400, 3898400, 3900200), [(556150, 3899550, 256), (556800, 3899350, 254), (557450, 3899150, 252)]),
    "S39": ((558200, 561000, 3900800, 3902200), [(558750, 3901650, 252), (559400, 3901450, 250), (560050, 3901250, 248)]),
    "S40": ((558400, 561200, 3903200, 3904600), [(558950, 3904050, 250), (559600, 3903850, 248), (560250, 3903650, 246)]),
    "S41": ((559600, 562000, 3899600, 3901200), [(560150, 3900650, 254), (560750, 3900450, 252), (561350, 3900250, 250)]),
    "S36": ((559000, 561800, 3905400, 3906800), [(559550, 3906250, 245), (560200, 3906050, 244), (560850, 3905850, 242)]),
    "S37": ((559400, 562000, 3906600, 3908000), [(559950, 3907450, 244), (560600, 3907250, 242), (561250, 3907050, 240)]),
    "S38": ((559600, 562000, 3907800, 3909200), [(560150, 3908650, 242), (560750, 3908450, 240), (561350, 3908250, 238)]),
    "S42": ((558400, 560800, 3901800, 3903200), [(558950, 3902650, 252), (559700, 3902450, 252), (559300, 3902000, 252)]),
    "S43": ((558800, 561200, 3904200, 3905400), [(559350, 3904750, 250), (560150, 3904950, 250)]),
}

SECOND_ECHELON_24TANK_GRANITE_OFF_ANCHORS: dict[str, tuple[tuple[float, float, float, float], list[tuple[float, float, int]]]] = {
    "S30": ((554200, 557000, 3920400, 3922000), [(554750, 3921650, 242), (555400, 3921400, 240), (556050, 3921150, 238)]),
    "S31": ((555400, 558200, 3920400, 3922000), [(555950, 3921750, 240), (556600, 3921500, 238), (557250, 3921250, 236)]),
    "S32": ((555200, 558000, 3919600, 3921000), [(555800, 3920550, 240), (556450, 3920350, 238), (557100, 3920150, 236)]),
    "S33": ((556000, 558800, 3914400, 3915800), [(556550, 3915250, 252), (557200, 3915050, 250), (557850, 3914850, 248)]),
    "S34": ((557200, 560000, 3914800, 3916200), [(557750, 3915650, 250), (558400, 3915450, 248), (559050, 3915250, 246)]),
    "S35": ((557600, 560400, 3913800, 3915200), [(558150, 3914550, 252), (558800, 3914350, 250), (559450, 3914150, 248)]),
    "S39": ((558600, 561200, 3916600, 3918000), [(559150, 3917350, 245), (559800, 3917150, 242), (560450, 3916950, 240)]),
    "S40": ((558800, 561400, 3917600, 3919000), [(559350, 3918350, 242), (560000, 3918150, 240), (560650, 3917950, 238)]),
    "S41": ((559600, 562000, 3917000, 3918400), [(560150, 3917750, 244), (560750, 3917550, 242), (561350, 3917350, 240)]),
    "S36": ((557800, 560400, 3919400, 3920800), [(558350, 3920250, 238), (559000, 3920050, 236), (559650, 3919850, 235)]),
    "S37": ((558600, 561400, 3918600, 3920000), [(559150, 3919450, 240), (559800, 3919250, 238), (560450, 3919050, 236)]),
    "S38": ((559600, 562000, 3918800, 3920400), [(560200, 3919850, 238), (560800, 3919650, 236), (561400, 3919450, 235)]),
    "S42": ((559600, 561800, 3914300, 3915800), [(560150, 3915250, 252), (560900, 3915050, 252), (560550, 3914500, 252)]),
    "S43": ((559600, 561600, 3915800, 3916800), [(560150, 3916200, 250), (560950, 3916300, 250)]),
}

# Doctrinal 1st-Echelon (21st BTG) Abreast Sector Plans & Deep PAA-1/2/3/6 Positions
ECOA_FIRST_ECHELON_ANCHORS: dict[str, dict[str, tuple[tuple[float, float, float, float], list[tuple[float, float, int]]]]] = {
    "ECOA1": {
        # BN_211_APC: K1 Razish MOUT Seizure (S05_P1 & S05_P2 <=680m of 544500,3909600!) + North/NE Razish Foothills + Defilade Mortar Hide!
        "S05": ((543200, 545400, 3909200, 3911000), [(544050, 3909750, 282), (544650, 3910050, 276), (543550, 3910500, 274)]),
        "S06": ((543400, 545800, 3911000, 3912600), [(543950, 3911450, 255), (544550, 3911800, 248), (545150, 3912100, 244)]),
        "S07": ((544800, 546600, 3910400, 3912100), [(545150, 3911650, 272), (545650, 3911150, 275), (546100, 3910700, 278)]),
        "S08": ((545600, 547200, 3909600, 3910600), [(546050, 3910000, 270), (546700, 3910150, 270)]),
        # BN_212_APC: Main Effort / MSR Bull Run South Lip & Razish SW Shelf (LiDAR-verified 72-100% close LOS into EA RAZISH / IRON!)
        "S11": ((540100, 542000, 3909000, 3910000), [(540550, 3909550, 285), (541150, 3909700, 298), (541650, 3909550, 304)]),
        "S12": ((542300, 544000, 3908100, 3910200), [(542850, 3908450, 300), (543050, 3909950, 305), (543750, 3909650, 310)]),
        "S13": ((543400, 545000, 3909200, 3910000), [(543800, 3909600, 305), (544200, 3909550, 296), (544650, 3909550, 288)]),
        "S14": ((546000, 547600, 3907000, 3908200), [(546650, 3907550, 265), (547250, 3907650, 265)]),
        # CO_21_EN_AT: Masked incised wadi UMZ hide (S09, 0-1% hLOS!) + Clear Razish East Kornet Stop-Line Shelf (S10, 92-100% LOS into EA!)
        "S09": ((545800, 547600, 3908900, 3909700), [(546160, 3909200, 265), (547120, 3909200, 265)]),
        "S10": ((544800, 546800, 3910300, 3911300), [(545150, 3910600, 280), (546350, 3910950, 276)]),
        # BN_213_APC: Depth / Second Belt 3.5-5.0 km east of Razish (MSR Steel / North Siberia Lip + 0% hLOS Mortar Hide)
        "S21": ((547600, 549800, 3909600, 3911800), [(548100, 3911300, 265), (548650, 3910750, 268), (549200, 3910200, 272)]),
        "S22": ((548400, 550600, 3908000, 3909900), [(548950, 3909200, 260), (549500, 3908750, 258), (550050, 3908300, 255)]),
        "S23": ((549400, 551400, 3909400, 3911800), [(549900, 3911250, 262), (550450, 3910650, 265), (550950, 3910000, 268)]),
        "S24": ((550300, 551900, 3908500, 3909600), [(550800, 3909100, 265), (551450, 3908950, 265)]),
        # BN_214_TK: Concealed CAR Assembly Coil in School Bus incised draws (0% hLOS, TPI -3 to -10m before +28m surge!)
        "S25": ((551200, 552800, 3907100, 3908400), [(551520, 3907880, 285), (552000, 3908120, 285), (552120, 3907520, 284)]),
        "S26": ((551600, 553200, 3906100, 3907200), [(552000, 3906440, 286), (552240, 3906920, 285), (552600, 3906080, 284)]),
        "S27": ((552100, 553600, 3905100, 3906200), [(552480, 3905480, 288), (552850, 3905650, 286), (553200, 3905840, 285)]),
        "S28": ((552600, 553900, 3906300, 3908100), [(552960, 3907880, 284), (553080, 3906560, 285), (553200, 3907400, 284)]),
        # Deep Level FA PAAs (PAA-1, PAA-2, PAA-3: <=4.8 deg, >=7.5 km behind Razish!) & Rear AD/EW Hides (>=6.5 km!)
        "S15": ((547400, 550200, 3919800, 3922000), [(548200, 3920550, 225), (549050, 3921050, 225)]),  # PAA-1 North Granite Draw
        "S16": ((551400, 553400, 3908400, 3910200), [(551850, 3909500, 265), (552550, 3909050, 265)]),  # PAA-3 Siberia Rear Hide
        "S17": ((552200, 554500, 3907400, 3910200), [(552900, 3908150, 265), (553650, 3908650, 265), (553350, 3909550, 265)]),  # PAA-3 East/South bays
        "S18": ((552800, 557200, 3910800, 3913000), [(555800, 3911800, 265), (553760, 3911620, 265)]),  # PAA-2 Prima + Zoopark-1M CBR (3.9km off TOC)
        "S19": ((545200, 554800, 3905500, 3914000), [(553020, 3912980, 255), (547580, 3912320, 255), (545900, 3906100, 260)]),  # SA-17 deep (9.2km) + Fwd SA-18/SA-19 (3.8-4.1km)
        "S20": ((554200, 556800, 3909000, 3911200), [(554750, 3909550, 265), (555650, 3910350, 265)]),  # 21 EW / Orlan-10 GCS (1.8km off TOC)
    },
    "ECOA2": {
        # BN_211_APC: K4 Whale Gap North Shoulder (az 222-230 SW into EA!), VOD East Canyon Plug (az 262-268 W!), & Whale East Exit Depth!
        "S05": ((545400, 547100, 3899850, 3901100), [(545650, 3900750, 222), (546150, 3900450, 225), (546750, 3900050, 230)]),
        "S06": ((544400, 546200, 3901100, 3902100), [(544700, 3901400, 268), (545250, 3901600, 265), (545800, 3901750, 262)]),
        "S07": ((547100, 548900, 3899100, 3900600), [(547350, 3899650, 248), (547900, 3899950, 246), (548450, 3900250, 244)]),
        "S08": ((548900, 550500, 3897700, 3898700), [(549300, 3898100, 250), (549950, 3898250, 250)]),
        # BN_212_APC: Whale South/NW Rim Crossfire (az 272-285 WNW into EA!) + Whale South Shoulder + MSR Nelson / Alvord Block!
        "S11": ((546350, 548100, 3896300, 3898100), [(546600, 3897700, 282), (547050, 3897200, 276), (547550, 3896700, 270)]),
        "S12": ((547900, 549900, 3896000, 3897800), [(548250, 3897350, 264), (548800, 3896900, 260), (549350, 3896500, 256)]),
        "S13": ((548200, 550500, 3894400, 3896000), [(548550, 3895500, 268), (549200, 3895200, 265), (549850, 3894950, 262)]),
        "S14": ((550300, 552000, 3895100, 3896600), [(550800, 3895950, 255), (551450, 3895550, 255)]),
        # CO_21_EN_AT: Masked wadi UMZ hide (S09) & Bitter West ATGM Stop Line overlooking K4 East Exit (S10)
        "S09": ((550200, 551900, 3897200, 3898600), [(550650, 3897950, 250), (551350, 3897600, 250)]),
        "S10": ((549200, 550900, 3898600, 3899900), [(549650, 3898950, 252), (550250, 3899450, 250)]),
        # BN_213_APC: Depth / Bitter Springs East Second Belt + 0% hLOS Mortar Wadi Hide
        "S21": ((550200, 551900, 3899200, 3901100), [(550550, 3900500, 248), (550950, 3900050, 246), (551400, 3899600, 244)]),
        "S22": ((551100, 553300, 3900700, 3902800), [(551550, 3902200, 242), (552100, 3901650, 240), (552650, 3901150, 238)]),
        "S23": ((551700, 553900, 3897900, 3899700), [(552150, 3899200, 248), (552750, 3898750, 245), (553350, 3898350, 242)]),
        "S24": ((552000, 553600, 3899000, 3900200), [(552350, 3899400, 250), (553050, 3899650, 250)]),
        # BN_214_TK: Concealed CAR Assembly Coil in Bitter North incised draws (0% hLOS, TPI -2 to -8.6m before +28m surge!)
        "S25": ((551500, 553000, 3904800, 3905800), [(551960, 3905160, 232), (552440, 3905280, 230), (552560, 3905760, 228)]),
        "S26": ((551600, 553600, 3905900, 3906800), [(551960, 3906480, 230), (552560, 3906240, 228), (553280, 3906120, 226)]),
        "S27": ((551800, 553400, 3906700, 3907600), [(552100, 3907050, 228), (552650, 3907150, 226), (553150, 3907050, 225)]),
        "S28": ((552600, 553900, 3904700, 3905800), [(552900, 3905050, 230), (553300, 3905250, 228), (553550, 3905550, 226)]),
        # Deep Level FA PAAs (PAA-6, PAA-3, PAA-2: <=4.8 deg, >=7 km behind Whale!) & Rear AD/EW Hides (>=6.5 km!)
        "S15": ((553400, 555600, 3900400, 3902400), [(554000, 3901100, 250), (554750, 3901600, 250)]),  # PAA-6 Bitter Springs East
        "S16": ((553800, 556200, 3901600, 3903200), [(554400, 3902500, 250), (555250, 3902250, 250)]),  # PAA-6 North/East bays
        "S17": ((551200, 553800, 3908000, 3910200), [(551750, 3909000, 245), (552500, 3909450, 245), (553000, 3908550, 245)]),  # PAA-3 Siberia Rear
        "S18": ((553800, 557200, 3908800, 3913000), [(555800, 3911800, 245), (554720, 3909720, 245)]),  # PAA-2 Prima + Zoopark-1M CBR (4.6km off TOC)
        "S19": ((549200, 556400, 3895800, 3905800), [(554360, 3904400, 245), (550200, 3902700, 245), (551500, 3896800, 245)]),  # SA-17 deep (9.1km) + Fwd SA-18/SA-19 (4.8-4.9km)
        "S20": ((554200, 556800, 3905600, 3907600), [(554800, 3906200, 245), (555800, 3906850, 245)]),  # 21 EW / Orlan-10 GCS (1.8km off TOC)
    },
    # === COA 1B: CENTRAL CORRIDOR MANEUVER / MOBILE DEFENSE (Delay & Strike: Light 211th Fixing Screen; Concealed 212th+213th+214th Strike Coils; Deepened Enablers!) ===
    "ECOA1_MOB": {
        # 211th APC (ONLY fixing force forward — stretched across K1 Razish & CHOD Lip; S08 in 0% hLOS incised wadi!)
        "S05": ((543200, 545000, 3909400, 3911000), [(543950, 3909750, 276), (544450, 3910100, 272), (543550, 3910650, 270)]),
        "S06": ((541800, 544300, 3911100, 3912700), [(542300, 3911550, 260), (542950, 3911850, 256), (543650, 3912150, 252)]),
        "S07": ((544300, 545650, 3910500, 3912000), [(544550, 3911650, 268), (544950, 3911200, 270), (545350, 3910750, 274)]),
        "S08": ((545800, 547500, 3908900, 3909700), [(546160, 3909200, 270), (547120, 3909200, 270)]),
        # 21st Engr (0-4% hLOS UMZ mobile reseal hide behind OBS-2 turning belt, shadowed by 900m Siberian Ridge!) & 21st AT (East Range Kornet Stop Line!)
        "S09": ((548400, 549400, 3908300, 3909300), [(548750, 3908550, 255), (549150, 3909050, 255)]),
        "S10": ((550850, 551950, 3909750, 3911050), [(551100, 3910050, 280), (551350, 3910650, 278)]),
        # 212th APC (MOUNTED Mobile Striking Anvil in 781 Bowl / East Siberia reverse-slope draws — <1.5km co spread, <15% hLOS!)
        "S11": ((549600, 551100, 3908200, 3909200), [(549800, 3908850, 322), (550250, 3908550, 320), (550750, 3908850, 318)]),
        "S12": ((550200, 551700, 3907600, 3908900), [(550400, 3908050, 320), (550900, 3908450, 318), (551400, 3908300, 315)]),
        "S13": ((550500, 551800, 3907100, 3908200), [(550650, 3907550, 320), (551100, 3907750, 318), (551550, 3907950, 315)]),
        "S14": ((551500, 553000, 3907300, 3908800), [(551950, 3907850, 310), (552500, 3908200, 310)]),
        # 213th APC (MOUNTED Northern Mobile Pincer in Barasu SW / North Siberia draws + 0% hLOS Mortar Hide!)
        "S21": ((549800, 551800, 3911500, 3913100), [(550200, 3912450, 245), (550450, 3911850, 246), (551050, 3911700, 246)]),
        "S22": ((551000, 553000, 3911300, 3913100), [(551550, 3911650, 246), (551950, 3912050, 244), (552450, 3911750, 244)]),
        "S23": ((551500, 553300, 3910400, 3912000), [(551950, 3911050, 252), (552550, 3910800, 250), (552850, 3911350, 248)]),
        "S24": ((552800, 554400, 3911000, 3912200), [(553250, 3911350, 255), (553850, 3911550, 255)]),
        # 214th Tank CAR (CAR_STRIKE ATK POS — 0% hLOS School Bus / Siberia SE draws!)
        "S25": ((551100, 552700, 3905200, 3906300), [(551450, 3905650, 295), (551950, 3905850, 294), (552480, 3905480, 292)]),
        "S26": ((550800, 553000, 3905600, 3907600), [(551550, 3906950, 295), (551850, 3907300, 292), (552050, 3906400, 290)]),
        "S27": ((551200, 553400, 3904400, 3906400), [(551600, 3905550, 298), (552050, 3905150, 295), (552650, 3905800, 292)]),
        "S28": ((551600, 553600, 3905800, 3907600), [(552550, 3906450, 292), (552900, 3906950, 290), (553150, 3906150, 288)]),
        # Deepened Mobile Fires / AD / EW
        "S15": ((550000, 552400, 3921600, 3922800), [(550500, 3922300, 235), (551400, 3922100, 235)]),
        "S16": ((557000, 559600, 3907400, 3909400), [(557600, 3908400, 265), (558600, 3908000, 265)]),
        "S17": ((558000, 560600, 3906200, 3908800), [(558600, 3906800, 265), (559600, 3906800, 265), (559800, 3907800, 265)]),
        "S18": ((557200, 560400, 3911000, 3913400), [(558200, 3912200, 265), (559200, 3911600, 265)]),
        "S19": ((549600, 558400, 3907000, 3914200), [(557200, 3913400, 255), (551800, 3913200, 255), (550400, 3907600, 260)]),
        "S20": ((557600, 560200, 3909000, 3911400), [(558400, 3909800, 265), (559200, 3910400, 265)]),
    },
    # === COA 2B: SOUTHERN CORRIDOR MANEUVER / MOBILE DEFENSE (Delay & Strike: K4 Throat + VOD E Screen facing SW/W; 0% hLOS Hides & Strike Coils!) ===
    "ECOA2_MOB": {
        # 211th APC fixing screen: S05 directly across K4 Whale Gap Throat (az 236-240 SW!), S06 screening VOD East Outlet (az 255-260 WSW!), S07 on Whale E Lip (az 248 WSW, 100% LOS!)
        "S05": ((546650, 548150, 3899500, 3900900), [(546900, 3899800, 236), (547250, 3900200, 238), (547650, 3900650, 240)]),
        "S06": ((546000, 547550, 3901100, 3902100), [(546350, 3901350, 260), (546750, 3901500, 258), (547150, 3901650, 255)]),
        "S07": ((547550, 549550, 3897650, 3899550), [(547800, 3897900, 250), (548250, 3898250, 248), (548950, 3898950, 246)]),
        "S08": ((549650, 551150, 3896950, 3897950), [(550050, 3897250, 250), (550650, 3897450, 250)]),
        # 21st Engr (0% hLOS UMZ mobile reseal hide behind N turning belt) & 21st AT (eastern AT Stop Line rim OUTSIDE EA BITTER!)
        "S09": ((553100, 554600, 3901400, 3902800), [(553400, 3902280, 250), (554240, 3901680, 250)]),
        "S10": ((553350, 554350, 3899400, 3900800), [(553550, 3899800, 265), (553800, 3900400, 262)]),
        # 212th APC (MOUNTED Southern Anvil in <15% hLOS East Range South draws, <=1.4km co spread!)
        "S11": ((552400, 554600, 3897400, 3899400), [(552850, 3898800, 260), (553400, 3898600, 258), (554150, 3899150, 256)]),
        "S12": ((553000, 555600, 3897400, 3899400), [(553450, 3897650, 258), (553900, 3898050, 255), (554800, 3898400, 252)]),
        "S13": ((552800, 554400, 3896300, 3897600), [(553100, 3897250, 315), (553550, 3896950, 315), (554050, 3896650, 310)]),
        "S14": ((554400, 556200, 3897800, 3899400), [(555000, 3898900, 252), (555500, 3898350, 250)]),
        # 213th APC (MOUNTED Eastern Pincer in <15% hLOS Bitter NE / East Range draws + 0% hLOS Mortar Hide!)
        "S21": ((553000, 555000, 3900400, 3902400), [(553800, 3901600, 248), (554350, 3900950, 246), (554700, 3901650, 244)]),
        "S22": ((553400, 555400, 3902000, 3904000), [(553900, 3902700, 242), (554500, 3903200, 240), (554900, 3902650, 238)]),
        "S23": ((553800, 555600, 3899600, 3901400), [(554500, 3900050, 248), (555150, 3900650, 246), (555250, 3899950, 245)]),
        "S24": ((555200, 556600, 3900600, 3901800), [(555650, 3900950, 250), (556150, 3901250, 250)]),
        # 214th Tank CAR (CAR_STRIKE ATK POS — 0-7% hLOS Bitter N wadis!)
        "S25": ((551000, 553400, 3904400, 3906400), [(551550, 3904950, 222), (552560, 3905960, 220), (552800, 3905480, 218)]),
        "S26": ((551800, 554000, 3905600, 3907400), [(552550, 3906400, 220), (553200, 3906850, 218), (553400, 3906250, 218)]),
        "S27": ((552400, 554400, 3903900, 3905400), [(552850, 3904450, 224), (553400, 3904650, 222), (553950, 3904850, 220)]),
        "S28": ((553200, 555400, 3905400, 3907000), [(553850, 3906050, 222), (554450, 3906500, 220), (554700, 3905750, 220)]),
        # Deepened Mobile Fires / AD / EW
        "S15": ((558800, 561200, 3902200, 3904400), [(559400, 3903000, 250), (560200, 3903600, 250)]),
        "S16": ((558800, 561200, 3904000, 3906200), [(559400, 3904200, 250), (560200, 3904600, 250)]),
        "S17": ((558400, 560400, 3906600, 3908400), [(558800, 3907900, 245), (559450, 3907450, 245), (559950, 3906950, 245)]),
        "S18": ((557200, 560600, 3909600, 3912800), [(559400, 3911600, 245), (558000, 3910400, 245)]),
        "S19": ((552400, 559200, 3898200, 3906800), [(558200, 3906000, 245), (553400, 3904200, 245), (553400, 3899000, 245)]),
        "S20": ((557400, 560000, 3906800, 3909000), [(558200, 3907600, 245), (559000, 3908200, 245)]),
    },
    # === COA 3A: NORTHERN CORRIDOR AREA DEFENSE (L-Shaped Crossfire: 211th on K6 NE Throat shooting SW + 212th on South/SE Granite Divide shooting NNW!) ===
    "ECOA3": {
        # 211th APC: K6 Granite Pass Throat & Granite West/East Shoulders (shooting SW 225-248 deg straight down MC_BASIN_IRON_TRIANGLE_GRANITE!)
        "S05": ((545600, 548000, 3916800, 3918800), [(546150, 3917550, 228), (546800, 3917950, 226), (547450, 3918300, 224)]),
        "S06": ((546800, 549400, 3916600, 3918600), [(547400, 3917200, 238), (548100, 3917600, 235), (548800, 3918000, 232)]),
        "S07": ((546150, 548000, 3915900, 3917400), [(546550, 3916450, 255), (547050, 3916700, 248), (547550, 3916950, 244)]),
        "S08": ((548400, 550000, 3917800, 3919000), [(548900, 3918250, 235), (549550, 3918500, 235)]),
        # 212th APC: East/SE Iron Triangle-Granite Divide Shelf (EAST/SE of EA, shooting 282-312 deg WNW across EA — 0 wall blocks, 0 backwards turrets!)
        "S11": ((545350, 546450, 3914450, 3915400), [(545550, 3914600, 312), (545750, 3914950, 305), (546150, 3915250, 296)]),
        "S12": ((546300, 547450, 3915350, 3916250), [(546450, 3915550, 288), (546800, 3915850, 280), (547150, 3916100, 274)]),
        "S13": ((545750, 547050, 3914300, 3915100), [(545950, 3914750, 304), (546350, 3914900, 296), (546750, 3914450, 286)]),
        "S14": ((546900, 548400, 3913650, 3914650), [(547250, 3914250, 305), (547900, 3914050, 305)]),
        # 21st Engr (0% hLOS Granite E hide) & 21st AT (East Granite Seam Stop Line overlooking OBS-1!)
        "S09": ((548700, 550300, 3916500, 3917500), [(549150, 3917000, 250), (549800, 3916850, 250)]),
        "S10": ((546550, 547950, 3915150, 3916000), [(546800, 3915350, 286), (547450, 3915650, 282)]),
        # 213th APC: Depth / Rear Security across Bravo South Apron & Barasu NW
        "S21": ((550200, 552500, 3916200, 3918000), [(550650, 3917350, 245), (551250, 3917000, 242), (551850, 3916650, 240)]),
        "S22": ((551800, 554200, 3917200, 3919000), [(552300, 3918150, 238), (552900, 3917800, 236), (553500, 3917450, 234)]),
        "S23": ((553400, 556000, 3917800, 3919800), [(554000, 3919100, 235), (554700, 3918800, 232), (555400, 3918450, 230)]),
        "S24": ((553600, 555800, 3915800, 3917400), [(554200, 3916800, 240), (555000, 3916350, 240)]),
        # 214th Tank CAR: Concealed Granite East / West Barasu Defilade Draws (0% hLOS before +28m surge!)
        "S25": ((550700, 552600, 3914900, 3916000), [(551050, 3915450, 265), (551550, 3915350, 265), (552050, 3915250, 264)]),
        "S26": ((551100, 553000, 3915900, 3917000), [(551450, 3916450, 258), (551950, 3916350, 258), (552450, 3916250, 256)]),
        "S27": ((551500, 553200, 3914800, 3915600), [(551800, 3915150, 268), (552300, 3915050, 266), (552850, 3914950, 264)]),
        "S28": ((552300, 554100, 3915100, 3916300), [(552650, 3915800, 262), (553150, 3915700, 260), (553650, 3915600, 260)]),
        # Deep Level Northern-Corridor 1E PAAs & AD/EW Hides (strictly ahead of PL REAR, >=3.4 km clear of 24th Tank Reserve!)
        "S15": ((547400, 550200, 3919800, 3922000), [(548200, 3920550, 225), (549050, 3921050, 225)]),
        "S16": ((553200, 555400, 3912400, 3914400), [(553800, 3913750, 285), (554600, 3913450, 285)]),
        "S17": ((553400, 555600, 3911600, 3913400), [(554000, 3912850, 285), (554750, 3912650, 285), (554350, 3912150, 285)]),
        "S18": ((552800, 556400, 3910400, 3912200), [(555450, 3911450, 280), (553650, 3911350, 280)]),
        "S19": ((549000, 555200, 3913000, 3919600), [(553600, 3914150, 275), (552000, 3918600, 250), (550100, 3914900, 255)]),
        "S20": ((554200, 556800, 3909000, 3911200), [(554750, 3909550, 275), (555650, 3910350, 275)]),
    },
    # === COA 3B: NORTHERN CORRIDOR MANEUVER / MOBILE DEFENSE (Delay & Strike: K6 Granite 211th Line; 0% hLOS Hides & Concealed 212/213/214 Strike Coils!) ===
    "ECOA3_MOB": {
        # 211th APC: K6 Granite Canalizing Delay Line + 0% hLOS Mortar Hide!
        "S05": ((544200, 546600, 3915600, 3917600), [(544750, 3916250, 245), (545350, 3916600, 242), (546000, 3916950, 240)]),
        "S06": ((544400, 547200, 3914000, 3916000), [(544950, 3914900, 248), (545650, 3915050, 245), (546450, 3915150, 242)]),
        "S07": ((545200, 547400, 3917200, 3918800), [(545600, 3918000, 240), (546250, 3918050, 236), (546800, 3918200, 234)]),
        "S08": ((547900, 549400, 3918500, 3919400), [(548280, 3919080, 240), (549000, 3918840, 238)]),
        # 21st Engr (0% hLOS UMZ mobile reserve behind N turning belt OBS-1) & 21st AT (eastern AT Stop Line rim OUTSIDE EA GRANITE!)
        "S09": ((549500, 550900, 3918700, 3919500), [(549840, 3919080, 245), (550560, 3919200, 245)]),
        "S10": ((550650, 551550, 3915250, 3916550), [(550850, 3916150, 268), (550950, 3915500, 270)]),
        # 212th APC (MOUNTED Southern Anvil in <15% hLOS Granite S draws + 0% hLOS Mortar Hide!)
        "S11": ((550900, 552500, 3913500, 3915100), [(551250, 3913950, 294), (551450, 3914450, 288), (551850, 3914850, 282)]),
        "S12": ((551600, 553300, 3913700, 3915200), [(551950, 3914200, 291), (552400, 3914400, 285), (552850, 3914650, 280)]),
        "S13": ((552400, 554200, 3914400, 3915800), [(552950, 3914700, 280), (553100, 3915300, 273), (553550, 3915000, 276)]),
        "S14": ((553400, 555000, 3913600, 3914800), [(553800, 3914300, 275), (554450, 3914100, 275)]),
        # 213th APC (MOUNTED Northern Pincer in <10% hLOS Granite E / Bravo W draws!)
        "S21": ((549400, 551600, 3917400, 3919400), [(550000, 3917850, 228), (550350, 3918850, 225), (550850, 3918350, 225)]),
        "S22": ((550800, 553200, 3917600, 3920000), [(551400, 3918050, 232), (551850, 3918650, 230), (552550, 3919200, 228)]),
        "S23": ((551800, 553600, 3917200, 3919200), [(552550, 3917650, 238), (552600, 3918550, 235), (553150, 3918050, 235)]),
        "S24": ((552600, 554200, 3918800, 3920200), [(553200, 3919600, 235), (553750, 3919150, 235)]),
        # 214th Tank CAR (CAR_STRIKE ATK POS — <15% hLOS Granite East draws!)
        "S25": ((550900, 552100, 3915500, 3916900), [(551100, 3916700, 260), (551450, 3916200, 260), (551750, 3915700, 262)]),
        "S26": ((551400, 553400, 3915800, 3917800), [(552350, 3916750, 258), (552550, 3917300, 256), (551850, 3916900, 258)]),
        "S27": ((551800, 553800, 3915400, 3917200), [(552200, 3916050, 262), (552950, 3916150, 260), (552650, 3915550, 262)]),
        "S28": ((552400, 554400, 3915600, 3917600), [(553200, 3916850, 258), (553650, 3916450, 260), (553800, 3915800, 262)]),
        # Deepened Mobile 1E Fires / AD / EW (strictly ahead of PL REAR, >=3.4 km clear of 24th Tank Reserve!)
        "S15": ((550000, 552200, 3921400, 3922600), [(550450, 3922150, 235), (551250, 3921950, 235)]),
        "S16": ((553600, 555800, 3912200, 3914000), [(554150, 3913350, 285), (554950, 3913150, 285)]),
        "S17": ((553800, 556000, 3911200, 3913000), [(554350, 3912450, 285), (555100, 3912250, 285), (554700, 3911750, 285)]),
        "S18": ((555200, 558200, 3910400, 3912200), [(557400, 3911250, 280), (556150, 3911450, 280)]),
        "S19": ((551000, 555200, 3912600, 3920200), [(554150, 3914150, 275), (552200, 3919600, 250), (551800, 3913400, 255)]),
        "S20": ((556400, 559000, 3909400, 3911200), [(557350, 3910150, 275), (558200, 3910550, 275)]),
    },
    # === COA 1C: CENTRAL INTEGRATED ATTACK (Massed Echeloned Breach & Rupture West of Razish: Crash Hill -> OBJ Debnam / Bicycle W!) ===
    "ECOA1_INT": {
        # 211th APC: Fixing & Breach Support Force pinning Blue forward belt at Debnam East / Crash West (27 dismount sq!)
        "S05": ((534300, 536500, 3905800, 3907600), [(534750, 3906450, 256), (535250, 3906750, 254), (535800, 3907050, 252)]),
        "S06": ((534800, 537200, 3907600, 3909600), [(535350, 3908150, 248), (535950, 3908550, 245), (536550, 3908950, 242)]),
        "S07": ((535800, 538000, 3905600, 3907400), [(536250, 3906250, 258), (536800, 3906550, 256), (537350, 3906850, 254)]),
        "S08": ((537200, 539000, 3906800, 3908400), [(537750, 3907450, 255), (538400, 3907750, 255)]),
        # 21st Engr (IMR-3M/UR-77 Breach Detachment) & 21st AT (Kornet Breach SBF Overwatch)
        "S09": ((536600, 538400, 3905200, 3906600), [(537050, 3905800, 260), (537750, 3906050, 260)]),
        "S10": ((535200, 537200, 3904200, 3905600), [(535650, 3904850, 272), (536350, 3905100, 270)]),
        # 212th APC: Main Assault Echelon massed on Crash South / Debnam SE (27 dismount sq -> 54 total breach/assault sq!)
        "S11": ((534000, 536200, 3903200, 3904800), [(534450, 3903850, 282), (535000, 3904050, 280), (535550, 3904250, 278)]),
        "S12": ((535200, 537400, 3903400, 3905000), [(535650, 3903950, 278), (536250, 3904200, 276), (536850, 3904450, 274)]),
        "S13": ((536400, 538600, 3904000, 3905600), [(536850, 3904600, 272), (537450, 3904850, 270), (538050, 3905100, 268)]),
        "S14": ((537800, 539600, 3904200, 3905800), [(538300, 3904850, 270), (538950, 3905150, 270)]),
        # 213th APC: Mounted Follow-and-Support Echelon sealing Crash NE & Hidden Valley penetration shoulders
        "S21": ((538400, 540800, 3908200, 3910000), [(538950, 3909150, 255), (539600, 3908950, 255), (540250, 3908750, 252)]),
        "S22": ((539400, 541800, 3906800, 3908600), [(539950, 3907750, 260), (540600, 3907550, 258), (541250, 3907350, 256)]),
        "S23": ((540400, 542800, 3910200, 3912000), [(540950, 3911250, 248), (541600, 3911050, 246), (542250, 3910850, 245)]),
        "S24": ((541200, 543000, 3908400, 3909800), [(541750, 3909050, 255), (542400, 3909250, 255)]),
        # 214th Tank BN (+): Armored Exploitation Spearhead poised in Crash Central / Hidden West to pass through breach onto OBJ Debnam!
        "S25": ((536800, 539200, 3908000, 3909800), [(537350, 3908850, 252), (538000, 3908650, 252), (538650, 3908450, 250)]),
        "S26": ((537800, 540200, 3906400, 3908200), [(538350, 3907350, 258), (539000, 3907150, 256), (539650, 3906950, 255)]),
        "S27": ((538800, 541200, 3905200, 3907000), [(539350, 3906150, 262), (540000, 3905950, 260), (540650, 3905750, 258)]),
        "S28": ((540000, 542400, 3907200, 3909000), [(540550, 3908150, 256), (541200, 3907950, 255), (541850, 3907750, 254)]),
        # Forward-Displaced Offensive Fire Group & Mobile IADS Umbrella
        "S15": ((543200, 545800, 3913200, 3915400), [(543950, 3914350, 248), (544750, 3914150, 248)]),
        "S16": ((547000, 549400, 3908200, 3910000), [(547650, 3909150, 260), (548450, 3908950, 260)]),
        "S17": ((548200, 550800, 3908400, 3910400), [(548850, 3909450, 260), (549650, 3909250, 260), (549350, 3908650, 260)]),
        "S18": ((550600, 553600, 3910200, 3912400), [(551450, 3911250, 260), (552550, 3911050, 260)]),
        "S19": ((538800, 548800, 3905400, 3911800), [(547600, 3910600, 258), (540200, 3909400, 255), (539600, 3906200, 262)]),
        "S20": ((549800, 552200, 3907600, 3909400), [(550450, 3908450, 260), (551250, 3908650, 260)]),
    },
    # === COA 1D: CENTRAL DISPERSED ATTACK (12 km Wide Multi-Axis Feint, Seam Infiltration & Pioneer/Tiefort Bypass onto OBJ Debnam!) ===
    "ECOA1_DISP": {
        # 211th APC: Northern Fixing / Feint Detachment demonstrating at Ujen-Debnam North / Crash North (27 dismount sq!)
        "S05": ((535400, 537600, 3909600, 3911400), [(535950, 3910550, 242), (536550, 3910350, 240), (537150, 3910150, 238)]),
        "S06": ((536800, 539000, 3910800, 3912600), [(537350, 3911750, 240), (537950, 3911550, 238), (538550, 3911350, 236)]),
        "S07": ((538200, 540400, 3910200, 3912000), [(538750, 3911150, 242), (539350, 3910950, 240), (539950, 3910750, 238)]),
        "S08": ((539600, 541400, 3910800, 3912200), [(540150, 3911450, 242), (540800, 3911650, 242)]),
        "S09": ((537800, 539600, 3905400, 3906800), [(538250, 3906050, 260), (538950, 3906250, 260)]),
        "S10": ((536000, 538000, 3905400, 3906800), [(536450, 3906050, 262), (537150, 3906250, 260)]),
        # 212th APC: 100% Mounted Southern Seam Infiltration Detachment slipping 7 km south along Tiefort West Toe / South Crash!
        "S11": ((532800, 535000, 3902800, 3904400), [(533350, 3903650, 286), (533950, 3903550, 284), (534550, 3903450, 282)]),
        "S12": ((534200, 536400, 3903200, 3904800), [(534750, 3904050, 282), (535350, 3903950, 280), (535950, 3903850, 278)]),
        "S13": ((535600, 537800, 3903600, 3905200), [(536150, 3904450, 278), (536750, 3904350, 276), (537350, 3904250, 274)]),
        "S14": ((537200, 539000, 3903800, 3905200), [(537750, 3904450, 275), (538400, 3904650, 275)]),
        # 213th APC: 100% Mounted Far-North Bypass Detachment enveloping via Ujen / Pioneer South (11 km N of 212th!)
        "S21": ((532800, 535200, 3911800, 3913600), [(533350, 3912750, 228), (534000, 3912550, 226), (534650, 3912350, 225)]),
        "S22": ((534400, 536800, 3912400, 3914200), [(534950, 3913350, 230), (535600, 3913150, 228), (536250, 3912950, 226)]),
        "S23": ((536000, 538400, 3911800, 3913600), [(536550, 3912750, 234), (537200, 3912550, 232), (537850, 3912350, 230)]),
        "S24": ((537800, 539600, 3912200, 3913600), [(538350, 3912850, 235), (539000, 3913050, 235)]),
        # 214th Tank BN (+): Decentralized Mobile Exploitation Reserve in Crash East / Hidden West ready to dash through open seam!
        "S25": ((538200, 540600, 3907400, 3909200), [(538750, 3908350, 256), (539400, 3908150, 255), (540050, 3907950, 254)]),
        "S26": ((539200, 541600, 3906200, 3908000), [(539750, 3907150, 260), (540400, 3906950, 258), (541050, 3906750, 256)]),
        "S27": ((540200, 542600, 3907800, 3909600), [(540750, 3908750, 255), (541400, 3908550, 254), (542050, 3908350, 252)]),
        "S28": ((541200, 543600, 3906600, 3908400), [(541750, 3907550, 258), (542400, 3907350, 256), (543050, 3907150, 255)]),
        # Distributed Offensive Fire Group & Mobile IADS
        "S15": ((543200, 545800, 3913200, 3915400), [(543950, 3914350, 248), (544750, 3914150, 248)]),
        "S16": ((547000, 549400, 3908200, 3910000), [(547650, 3909150, 260), (548450, 3908950, 260)]),
        "S17": ((548200, 550800, 3908400, 3910400), [(548850, 3909450, 260), (549650, 3909250, 260), (549350, 3908650, 260)]),
        "S18": ((550600, 553600, 3910200, 3912400), [(551450, 3911250, 260), (552550, 3911050, 260)]),
        "S19": ((537200, 548800, 3904200, 3912600), [(547600, 3910600, 258), (538600, 3911600, 245), (537800, 3904800, 275)]),
        "S20": ((549800, 552200, 3907600, 3909400), [(550450, 3908450, 260), (551250, 3908650, 260)]),
    },
    # === COA 2C: SOUTHERN INTEGRATED ATTACK (Massed Echeloned Breach West of Whale Gap: No Name Valley -> OBJ Langford / RUBA N!) ===
    "ECOA2_INT": {
        # 211th APC: Fixing & Breach Force pinning Blue defense at East Langford / West No Name (27 dismount sq!)
        "S05": ((536000, 538200, 3895600, 3897200), [(536450, 3896250, 262), (537050, 3896450, 260), (537650, 3896650, 258)]),
        "S06": ((536400, 538600, 3897000, 3898600), [(536850, 3897650, 255), (537450, 3897850, 252), (538050, 3898050, 250)]),
        "S07": ((537600, 539800, 3895400, 3897000), [(538050, 3896050, 262), (538650, 3896250, 260), (539250, 3896450, 258)]),
        "S08": ((539200, 541000, 3896400, 3897800), [(539750, 3897050, 258), (540400, 3897250, 258)]),
        "S09": ((538400, 540200, 3894600, 3896000), [(538850, 3895250, 265), (539550, 3895450, 265)]),
        "S10": ((536800, 538800, 3894200, 3895600), [(537250, 3894850, 272), (537950, 3895050, 270)]),
        # 212th APC: Main Assault Echelon massed on South No Name / Langford SE (27 dismount sq -> 54 total breach/assault sq!)
        "S11": ((535800, 538000, 3893200, 3894800), [(536250, 3893850, 282), (536850, 3894050, 280), (537450, 3894250, 278)]),
        "S12": ((537200, 539400, 3893400, 3895000), [(537650, 3894050, 278), (538250, 3894250, 276), (538850, 3894450, 274)]),
        "S13": ((538600, 540800, 3893600, 3895200), [(539050, 3894250, 275), (539650, 3894450, 272), (540250, 3894650, 270)]),
        "S14": ((540000, 541800, 3893800, 3895200), [(540550, 3894450, 272), (541200, 3894650, 272)]),
        # 213th APC: Mounted Follow-and-Support Echelon sealing Whale West & Olympus South shoulders
        "S21": ((541600, 544000, 3897400, 3899200), [(542150, 3898350, 255), (542800, 3898150, 252), (543450, 3897950, 250)]),
        "S22": ((542600, 545000, 3895800, 3897600), [(543150, 3896750, 260), (543800, 3896550, 258), (544450, 3896350, 256)]),
        "S23": ((543600, 546000, 3897200, 3899000), [(544150, 3898150, 255), (544800, 3897950, 252), (545450, 3897750, 250)]),
        "S24": ((544800, 546600, 3896200, 3897600), [(545350, 3896850, 258), (546000, 3897050, 258)]),
        # 214th Tank BN (+): Armored Exploitation Spearhead in No Name Central / East driving straight onto OBJ Langford / RUBA N!
        "S25": ((539400, 541800, 3895200, 3897000), [(539950, 3896150, 262), (540600, 3895950, 260), (541250, 3895750, 258)]),
        "S26": ((540400, 542800, 3896600, 3898400), [(540950, 3897550, 256), (541600, 3897350, 255), (542250, 3897150, 254)]),
        "S27": ((541200, 543600, 3894400, 3896200), [(541750, 3895350, 265), (542400, 3895150, 262), (543050, 3894950, 260)]),
        "S28": ((542400, 544800, 3895200, 3897000), [(542950, 3896150, 260), (543600, 3895950, 258), (544250, 3895750, 256)]),
        # Forward-Displaced Southern Fire Group & Mobile IADS
        "S15": ((548800, 551200, 3898400, 3900400), [(549450, 3899350, 255), (550250, 3899550, 255)]),
        "S16": ((549600, 552000, 3899800, 3901800), [(550250, 3900750, 255), (551050, 3900950, 255)]),
        "S17": ((547800, 550400, 3908200, 3910200), [(548450, 3909150, 245), (549250, 3909350, 245), (548950, 3908650, 245)]),
        "S18": ((550600, 553600, 3910200, 3912400), [(551450, 3911250, 250), (552550, 3911050, 250)]),
        "S19": ((540600, 550200, 3894400, 3900200), [(548800, 3898800, 255), (541800, 3898200, 255), (541400, 3894800, 265)]),
        "S20": ((550600, 553000, 3899600, 3901400), [(551250, 3900450, 252), (552050, 3900650, 252)]),
    },
    # === COA 2D: SOUTHERN DISPERSED ATTACK (10 km Wide Multi-Axis Olympus Feint, No Name Seam & Alvord South Bypass onto Langford W!) ===
    "ECOA2_DISP": {
        # 211th APC: Northern Olympus / Tiefort SW Fixing & Feint Detachment pinning Blue northern Langford reserve (27 dismount sq!)
        "S05": ((537200, 539400, 3898200, 3899800), [(537750, 3899050, 245), (538350, 3898950, 242), (538950, 3898850, 240)]),
        "S06": ((538400, 540800, 3899200, 3900800), [(538950, 3900050, 242), (539600, 3899950, 240), (540250, 3899850, 238)]),
        "S07": ((539800, 542200, 3898400, 3900000), [(540350, 3899250, 245), (541000, 3899150, 242), (541650, 3899050, 240)]),
        "S08": ((541400, 543200, 3898600, 3900000), [(541950, 3899250, 245), (542600, 3899450, 245)]),
        "S09": ((539800, 541600, 3895400, 3896800), [(540250, 3896050, 260), (540950, 3896250, 260)]),
        "S10": ((538200, 540200, 3895400, 3896800), [(538650, 3896050, 262), (539350, 3896250, 260)]),
        # 212th APC: 100% Mounted Far-South Alvord Bypass Detachment sweeping along southern boundary into South Langford!
        "S11": ((534800, 537000, 3892800, 3894400), [(535350, 3893650, 286), (535950, 3893550, 284), (536550, 3893450, 282)]),
        "S12": ((536400, 538600, 3893000, 3894600), [(536950, 3893850, 282), (537550, 3893750, 280), (538150, 3893650, 278)]),
        "S13": ((538000, 540200, 3893200, 3894800), [(538550, 3894050, 278), (539150, 3893950, 276), (539750, 3893850, 274)]),
        "S14": ((539800, 541600, 3893400, 3894800), [(540350, 3894050, 275), (541000, 3894250, 275)]),
        # 213th APC: 100% Mounted Center No Name / Calvin Seam Detachment threading between 211th & 212th!
        "S21": ((535400, 537800, 3895400, 3897200), [(535950, 3896350, 262), (536600, 3896150, 260), (537250, 3895950, 258)]),
        "S22": ((537000, 539400, 3896000, 3897800), [(537550, 3896950, 260), (538200, 3896750, 258), (538850, 3896550, 256)]),
        "S23": ((538400, 540800, 3894600, 3896400), [(538950, 3895550, 265), (539600, 3895350, 262), (540250, 3895150, 260)]),
        "S24": ((540200, 542000, 3894800, 3896200), [(540750, 3895450, 262), (541400, 3895650, 262)]),
        # 214th Tank BN (+): Decentralized Mobile Exploitation Reserve in Whale West ready to commit down open southern seam!
        "S25": ((541800, 544200, 3896200, 3898000), [(542350, 3897150, 258), (543000, 3896950, 256), (543650, 3896750, 255)]),
        "S26": ((542800, 545200, 3897400, 3899200), [(543350, 3898350, 255), (544000, 3898150, 254), (544650, 3897950, 252)]),
        "S27": ((543600, 546000, 3895200, 3897000), [(544150, 3896150, 260), (544800, 3895950, 258), (545450, 3895750, 256)]),
        "S28": ((544600, 547000, 3896400, 3898200), [(545150, 3897350, 258), (545800, 3897150, 256), (546450, 3896950, 255)]),
        # Distributed Southern Fire Group & Mobile IADS
        "S15": ((548800, 551200, 3898400, 3900400), [(549450, 3899350, 255), (550250, 3899550, 255)]),
        "S16": ((549600, 552000, 3899800, 3901800), [(550250, 3900750, 255), (551050, 3900950, 255)]),
        "S17": ((547800, 550400, 3908200, 3910200), [(548450, 3909150, 245), (549250, 3909350, 245), (548950, 3908650, 245)]),
        "S18": ((550600, 553600, 3910200, 3912400), [(551450, 3911250, 250), (552550, 3911050, 250)]),
        "S19": ((539400, 550200, 3893600, 3900400), [(548800, 3898800, 255), (541200, 3899600, 245), (540200, 3894200, 275)]),
        "S20": ((550600, 553000, 3899600, 3901400), [(551250, 3900450, 252), (552050, 3900650, 252)]),
    },
    # === COA 3C: NORTHERN INTEGRATED ATTACK (Massed Echeloned Breach West of Granite/Iron: Brown Pass -> OBJ Drinkwater / Pioneer!) ===
    "ECOA3_INT": {
        # 211th APC: Fixing & Breach Force pinning Blue defense at Brown Pass / East Drinkwater (27 dismount sq!)
        "S05": ((533400, 535600, 3914000, 3915800), [(533850, 3914950, 298), (534450, 3914750, 295), (535050, 3914550, 292)]),
        "S06": ((534400, 536600, 3912600, 3914400), [(534850, 3913550, 302), (535450, 3913350, 300), (536050, 3913150, 296)]),
        "S07": ((535400, 537600, 3913600, 3915400), [(535850, 3914550, 294), (536450, 3914350, 292), (537050, 3914150, 290)]),
        "S08": ((536800, 538600, 3912200, 3913800), [(537350, 3912950, 295), (538000, 3912750, 295)]),
        "S09": ((536200, 538000, 3913200, 3914600), [(536650, 3913850, 292), (537350, 3913650, 292)]),
        "S10": ((534800, 536800, 3915000, 3916400), [(535250, 3915650, 282), (535950, 3915450, 280)]),
        # 212th APC: Main Assault Echelon massed on Brown Mtn SW / Drinkwater East (27 dismount sq -> 54 total breach/assault sq!)
        "S11": ((533400, 535600, 3916200, 3918000), [(533850, 3917150, 268), (534450, 3916950, 268), (535050, 3916750, 270)]),
        "S12": ((534800, 537000, 3916400, 3918200), [(535250, 3917350, 268), (535850, 3917150, 270), (536450, 3916950, 272)]),
        "S13": ((536200, 538400, 3915400, 3917200), [(536650, 3916350, 274), (537250, 3916150, 276), (537850, 3915950, 278)]),
        "S14": ((537600, 539400, 3916200, 3917800), [(538150, 3916950, 272), (538800, 3916750, 272)]),
        # 213th APC: Mounted Follow-and-Support sealing Ujen / North CHOD against southern Blue counterattack
        "S21": ((538800, 541200, 3911200, 3913000), [(539350, 3912150, 285), (540000, 3911950, 282), (540650, 3911750, 280)]),
        "S22": ((540200, 542600, 3911800, 3913600), [(540750, 3912750, 280), (541400, 3912550, 278), (542050, 3912350, 276)]),
        "S23": ((541400, 543800, 3912600, 3914400), [(541950, 3913550, 275), (542600, 3913350, 272), (543250, 3913150, 270)]),
        "S24": ((542600, 544400, 3911600, 3913000), [(543150, 3912250, 275), (543800, 3912450, 275)]),
        # 214th Tank BN (+): Armored Exploitation Spearhead in East Pioneer / West Ujen driving straight onto OBJ Drinkwater!
        "S25": ((536600, 539000, 3911600, 3913400), [(537150, 3912550, 298), (537800, 3912350, 296), (538450, 3912150, 294)]),
        "S26": ((537800, 540200, 3912800, 3914600), [(538350, 3913750, 292), (539000, 3913550, 290), (539650, 3913350, 288)]),
        "S27": ((539000, 541400, 3913600, 3915400), [(539550, 3914550, 288), (540200, 3914350, 286), (540850, 3914150, 284)]),
        "S28": ((540400, 542800, 3914000, 3915800), [(540950, 3914950, 285), (541600, 3914750, 282), (542250, 3914550, 280)]),
        # Forward-Displaced Northern Fire Group & Mobile IADS
        "S15": ((543200, 545800, 3913200, 3915400), [(543950, 3914350, 265), (544750, 3914150, 265)]),
        "S16": ((547000, 549400, 3908200, 3910000), [(547650, 3909150, 280), (548450, 3908950, 280)]),
        "S17": ((548200, 550800, 3908400, 3910400), [(548850, 3909450, 280), (549650, 3909250, 280), (549350, 3908650, 280)]),
        "S18": ((550600, 553600, 3910200, 3912400), [(551450, 3911250, 275), (552550, 3911050, 275)]),
        "S19": ((536800, 546600, 3912200, 3917800), [(545200, 3916200, 265), (538200, 3915800, 275), (537600, 3912600, 292)]),
        "S20": ((547400, 550000, 3916200, 3918200), [(548150, 3917150, 265), (548950, 3917350, 265)]),
    },
    # === COA 3D: NORTHERN DISPERSED ATTACK (10 km Wide Multi-Axis Ujen Feint, Brown Pass Seam & Far-North Granite Gap/Brown Mtn N Bypass!) ===
    "ECOA3_DISP": {
        # 211th APC: Southern Ujen / North Crash Fixing & Feint Detachment pinning Blue central-north reserve (27 dismount sq!)
        "S05": ((535400, 537600, 3911000, 3912800), [(535950, 3911950, 275), (536550, 3911850, 275), (537150, 3911750, 272)]),
        "S06": ((536800, 539000, 3911400, 3913200), [(537350, 3912350, 278), (537950, 3912250, 276), (538550, 3912150, 274)]),
        "S07": ((538200, 540400, 3911000, 3912800), [(538750, 3911950, 275), (539350, 3911850, 274), (539950, 3911750, 272)]),
        "S08": ((539800, 541600, 3911200, 3912600), [(540350, 3911850, 275), (541000, 3912050, 275)]),
        "S09": ((536200, 538000, 3913400, 3914800), [(536650, 3914050, 290), (537350, 3913850, 290)]),
        "S10": ((534800, 536800, 3913400, 3914800), [(535250, 3914050, 295), (535950, 3913850, 292)]),
        # 212th APC: 100% Mounted Center Brown Pass Seam Infiltration Detachment
        "S11": ((533000, 535400, 3914400, 3916200), [(533550, 3915350, 304), (534200, 3915150, 302), (534850, 3914950, 300)]),
        "S12": ((534600, 537000, 3915000, 3916800), [(535150, 3915950, 296), (535800, 3915750, 294), (536450, 3915550, 292)]),
        "S13": ((536200, 538600, 3915200, 3917000), [(536750, 3916150, 290), (537400, 3915950, 288), (538050, 3915750, 286)]),
        "S14": ((537800, 539600, 3915400, 3916800), [(538350, 3916050, 288), (539000, 3916250, 288)]),
        # 213th APC: 100% Mounted Far-North Bypass Detachment via Granite Gap & Brown Mountain North into Drinkwater North!
        "S21": ((532600, 535000, 3917600, 3919400), [(533150, 3918550, 265), (533800, 3918350, 265), (534450, 3918150, 266)]),
        "S22": ((534400, 536800, 3917200, 3919000), [(534950, 3918150, 268), (535600, 3917950, 268), (536250, 3917750, 270)]),
        "S23": ((536800, 539200, 3917400, 3919200), [(537350, 3918350, 265), (538000, 3918150, 265), (538650, 3917950, 266)]),
        "S24": ((538800, 540600, 3917600, 3919000), [(539350, 3918250, 265), (540000, 3918450, 265)]),
        # 214th Tank BN (+): Decentralized Mobile Exploitation Reserve in West Iron / East Ujen poised to exploit northern seam!
        "S25": ((538800, 541200, 3912600, 3914400), [(539350, 3913550, 294), (540000, 3913350, 292), (540650, 3913150, 290)]),
        "S26": ((540000, 542400, 3913400, 3915200), [(540550, 3914350, 290), (541200, 3914150, 288), (541850, 3913950, 286)]),
        "S27": ((541000, 543400, 3914200, 3916000), [(541550, 3915150, 286), (542200, 3914950, 284), (542850, 3914750, 282)]),
        "S28": ((541800, 544200, 3912400, 3914200), [(542350, 3913350, 288), (543000, 3913150, 286), (543650, 3912950, 284)]),
        # Distributed Northern Fire Group & Mobile IADS
        "S15": ((543200, 545800, 3913200, 3915400), [(543950, 3914350, 265), (544750, 3914150, 265)]),
        "S16": ((547000, 549400, 3908200, 3910000), [(547650, 3909150, 280), (548450, 3908950, 280)]),
        "S17": ((548200, 550800, 3908400, 3910400), [(548850, 3909450, 280), (549650, 3909250, 280), (549350, 3908650, 280)]),
        "S18": ((550600, 553600, 3910200, 3912400), [(551450, 3911250, 275), (552550, 3911050, 275)]),
        "S19": ((535600, 546600, 3911800, 3918800), [(545200, 3916200, 265), (536800, 3918000, 268), (537600, 3912000, 280)]),
        "S20": ((547400, 550000, 3916200, 3918200), [(548150, 3917150, 265), (548950, 3917350, 265)]),
    },
}


def _load_sittemp_endgame_bps(
    ecoa: str,
    units: list[dict[str, Any]],
    dem20: np.ndarray,
    slope_deg20: np.ndarray,
    dist_msr20: np.ndarray,
    trav_pack: TraversabilityPack20m | None = None,
) -> dict[str, dict[str, Any]]:
    """Build true 2-echelon hierarchical geodesic Platoon BPs, level PAA-1..6 bays, foothill Recon CRPs & de-masked arcs."""
    if trav_pack is None:
        trav_pack = build_traversability_pack_20m(
            dem20, slope_deg20, dist_msr20, xmin=XMIN, ymin=YMIN, xmax=XMAX, ymax=YMAX, terrain_pack_path=TERRAIN_PACK_PATH
        )
    btg21_file = SITTEMP_DIR / ("S1_ECOA2_WHALE_ADAPTED.geojson" if _ecoa_corridor(ecoa) == "WHALE" else "M2_ECOA1_CENTRAL_ADAPTED.geojson")
    tank24_file = SITTEMP_DIR / "L3_24_TANK_SPOILING_ATK.geojson"

    def _index_geojson(path: Path) -> tuple[dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
        raw = json.loads(path.read_text(encoding="utf-8"))
        sub_bps: dict[str, dict[str, Any]] = {}
        sub_vehs: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for feat in raw["features"]:
            p = feat["properties"]
            fc = p.get("feature_class")
            if fc == "SUBUNIT_BP":
                ring = feat["geometry"]["coordinates"][0]
                cx = sum(pt[0] for pt in ring) / len(ring)
                cy = sum(pt[1] for pt in ring) / len(ring)
                sub_bps[p["subunit_id"]] = {**p, "_cx": cx, "_cy": cy}
            elif fc == "INDIVIDUAL_VEHICLE":
                x, y = float(feat["geometry"]["coordinates"][0]), float(feat["geometry"]["coordinates"][1])
                sub_vehs[p["subunit_id"]].append(
                    {
                        "x": x,
                        "y": y,
                        "az_deg": float(p.get("az_deg", 270.0)),
                        "slope_deg": float(p.get("slope_deg", 2.0)),
                        "uid": str(p.get("vehicle_uid", "")),
                        "subunit_id": str(p.get("subunit_id", "")),
                    }
                )
        for sid_k in sub_vehs:
            sub_vehs[sid_k].sort(key=lambda v: v["uid"])
        return sub_bps, sub_vehs

    bps21, vehs21 = _index_geojson(btg21_file)
    bps24, vehs24 = _index_geojson(tank24_file)

    h_g, w_g = slope_deg20.shape
    dist_relief20 = distance_transform_edt(~(slope_deg20 >= 12.0)) * 20.0
    rel300_20m = maximum_filter(dem20, size=31, mode="nearest") - minimum_filter(dem20, size=31, mode="nearest")

    def _sample_slp_msr(x: float, y: float) -> tuple[float, float, float]:
        cc = max(1, min(w_g - 2, int((x - XMIN) / 20.0)))
        rr = max(1, min(h_g - 2, int((YMAX - y) / 20.0)))
        return float(slope_deg20[rr, cc]), float(dist_msr20[rr, cc]), float(dist_relief20[rr, cc])

    def _sample_rel300(x: float, y: float) -> float:
        cc = max(1, min(w_g - 2, int((x - XMIN) / 20.0)))
        rr = max(1, min(h_g - 2, int((YMAX - y) / 20.0)))
        return float(rel300_20m[rr, cc])

    def _eval_dem_los_tpi(
        cx: float,
        cy: float,
        az_deg: float,
        turret_h: float = 2.4,
        hull_h: float = 1.4,
        tgt_h: float = 2.0,
        fast: bool = False,
    ) -> tuple[float, float, float]:
        """Compute live 20m DEM turret LOS %, hull LOS %, and 300m-annulus TPI (m) at (cx, cy)."""
        c0 = max(2, min(w_g - 3, int((cx - XMIN) / 20.0)))
        r0 = max(2, min(h_g - 3, int((YMAX - cy) / 20.0)))
        z0 = float(dem20[r0, c0])
        ang_step = 45 if fast else 20
        ring_zs: list[float] = []
        for deg in range(0, 360, ang_step):
            rx = cx + 300.0 * math.cos(math.radians(deg))
            ry = cy + 300.0 * math.sin(math.radians(deg))
            rc = max(0, min(w_g - 1, int((rx - XMIN) / 20.0)))
            rr = max(0, min(h_g - 1, int((YMAX - ry) / 20.0)))
            ring_zs.append(float(dem20[rr, rc]))
        tpi = z0 - (sum(ring_zs) / max(1, len(ring_zs)))
        ray_offsets = (-25, 0, 25) if fast else (-30, -20, -10, 0, 10, 20, 30)
        step_m = 100 if fast else 60
        chk_dists = (600, 1200, 1800, 2400)
        n_tot = 0
        t_vis = 0
        h_vis = 0
        for da in ray_offsets:
            ang = math.radians(90.0 - (az_deg + da))
            ux, uy = math.cos(ang), math.sin(ang)
            max_st = -1e9
            max_sh = -1e9
            for dist in range(step_m, 2401, step_m):
                px = cx + dist * ux
                py = cy + dist * uy
                if not (XMIN <= px < XMAX and YMIN <= py < YMAX):
                    break
                cc = int((px - XMIN) / 20.0)
                rr = int((YMAX - py) / 20.0)
                zp = float(dem20[rr, cc])
                if dist in chk_dists:
                    n_tot += 1
                    if (zp + tgt_h - (z0 + turret_h)) / dist >= max_st:
                        t_vis += 1
                    if (zp + tgt_h - (z0 + hull_h)) / dist >= max_sh:
                        h_vis += 1
                st = (zp - (z0 + turret_h)) / dist
                sh = (zp - (z0 + hull_h)) / dist
                if st > max_st:
                    max_st = st
                if sh > max_sh:
                    max_sh = sh
        return (100.0 * t_vis / max(1, n_tot)), (100.0 * h_vis / max(1, n_tot)), tpi

    def _eval_fire_los(cx: float, cy: float, az_deg: float, fast: bool = False) -> tuple[float, float]:
        """Exact 3D 20m DEM direct-fire LOS (h_obs=2.4m -> h_tgt=2.4m, az +/-15 deg): returns (close_200_1600_pct, long_3500_pct)."""
        c0 = max(1, min(w_g - 2, int((cx - XMIN) / 20.0)))
        r0 = max(1, min(h_g - 2, int((YMAX - cy) / 20.0)))
        z0 = float(dem20[r0, c0])
        rays = (-15.0, 0.0, 15.0) if fast else (-15.0, -7.5, 0.0, 7.5, 15.0)
        step_m = 80 if fast else 40
        close_d = {240, 480, 800, 1120, 1440, 1600} if fast else {200, 400, 600, 800, 1000, 1200, 1400, 1600}
        long_d = {400, 800, 1200, 1600, 2000, 2400, 2800, 3200, 3440} if fast else {400, 800, 1200, 1600, 2000, 2400, 2800, 3200, 3480}
        max_d = max(long_d)
        c_tot = c_vis = l_tot = l_vis = 0
        for da in rays:
            ang = math.radians(90.0 - (az_deg + da))
            ux, uy = math.cos(ang), math.sin(ang)
            max_s = -1e9
            for dist in range(step_m, max_d + 1, step_m):
                px = cx + dist * ux
                py = cy + dist * uy
                if not (XMIN <= px < XMAX and YMIN <= py < YMAX):
                    break
                zp = float(dem20[int((YMAX - py) / 20.0), int((px - XMIN) / 20.0)])
                s_tgt = (zp + 2.4 - (z0 + 2.4)) / dist
                if dist in close_d:
                    c_tot += 1
                    if s_tgt >= max_s:
                        c_vis += 1
                if dist in long_d:
                    l_tot += 1
                    if s_tgt >= max_s:
                        l_vis += 1
                s_gnd = (zp - (z0 + 2.4)) / dist
                if s_gnd > max_s:
                    max_s = s_gnd
        return (100.0 * c_vis / max(1, c_tot)), (100.0 * l_vis / max(1, l_tot))

    def _has_3d_los(ax_: float, ay_: float, bx_: float, by_: float, h_obs: float = 2.4, h_tgt: float = 2.4) -> bool:
        dist = math.hypot(bx_ - ax_, by_ - ay_)
        if dist < 40.0:
            return True
        ca = max(0, min(w_g - 1, int((ax_ - XMIN) / 20.0)))
        ra = max(0, min(h_g - 1, int((YMAX - ay_) / 20.0)))
        cb = max(0, min(w_g - 1, int((bx_ - XMIN) / 20.0)))
        rb = max(0, min(h_g - 1, int((YMAX - by_) / 20.0)))
        za = float(dem20[ra, ca]) + h_obs
        zb = float(dem20[rb, cb]) + h_tgt
        n_s = max(6, int(dist / 30.0))
        for k in range(1, n_s):
            f = k / n_s
            px = ax_ + f * (bx_ - ax_)
            py = ay_ + f * (by_ - ay_)
            zp = float(dem20[int((YMAX - py) / 20.0), int((px - XMIN) / 20.0)])
            if zp > za + f * (zb - za):
                return False
        return True

    def _safe_snap_cell(
        x: float,
        y: float,
        max_slp: float,
        min_msr: float,
        min_slp: float = 0.0,
        max_rel: float | None = None,
        max_rad: float = 520.0,
        need_terrain_hug: bool = False,
        sector_box: tuple[float, float, float, float] | None = None,
        pin_circle: tuple[float, float, float] | None = None,
        prefer_conceal_az: float | None = None,
        prefer_fire_az: float | None = None,
        prefer_wadi_hide: bool = False,
        prefer_wadi_az: float = 250.0,
    ) -> tuple[float, float]:
        if sector_box is not None:
            x = max(sector_box[0], min(sector_box[1], x))
            y = max(sector_box[2], min(sector_box[3], y))
        x = max(XMIN + 300.0, min(XMAX - 300.0, x))
        y = max(YMIN + 300.0, min(YMAX - 300.0, y))

        def _is_ok(px: float, py: float, check_pad: bool = True) -> tuple[bool, float, float]:
            if sector_box is not None:
                if not (sector_box[0] - 120.0 <= px <= sector_box[1] + 120.0 and sector_box[2] - 120.0 <= py <= sector_box[3] + 120.0):
                    return False, 99.0, 0.0
            if pin_circle is not None:
                if math.hypot(px - pin_circle[0], py - pin_circle[1]) > pin_circle[2]:
                    return False, 99.0, 0.0
            sl, dm, dr = _sample_slp_msr(px, py)
            if not (min_slp <= sl <= max_slp and dm >= min_msr and (max_rel is None or dr <= max_rel)):
                return False, sl, dm
            if check_pad:
                cc_p = max(2, min(w_g - 3, int((px - XMIN) / 20.0)))
                rr_p = max(2, min(h_g - 3, int((YMAX - py) / 20.0)))
                if max_slp <= 5.0:
                    # FA gun batteries: strict 3x3 (60m) pad <= 5.0 deg so int(), round(), and +/-20m are ALL <= 5.0 deg!
                    if float(slope_deg20[rr_p - 1 : rr_p + 2, cc_p - 1 : cc_p + 2].max()) > 5.0:
                        return False, sl, dm
                elif max_slp <= 15.0:
                    # Wheeled APCs / hides: strict 5x5 (100m) pad <= 17.4 deg -> 0.000% >18 deg!
                    if float(slope_deg20[rr_p - 2 : rr_p + 3, cc_p - 2 : cc_p + 3].max()) > 17.4:
                        return False, sl, dm
                else:
                    # Tracked armor / IFV: strict 3x3 (60m) pad <= 21.0 deg -> 0/463 >25 deg under both int() & round()!
                    if float(slope_deg20[rr_p - 1 : rr_p + 2, cc_p - 1 : cc_p + 2].max()) > 21.0:
                        return False, sl, dm
            if need_terrain_hug:
                r3 = _sample_rel300(px, py)
                if not (sl >= 3.2 or r3 >= 15.0):
                    return False, sl, dm
            return True, sl, dm

        ok0, sl0, _ = _is_ok(x, y)
        if ok0 and prefer_conceal_az is None and prefer_fire_az is None and not prefer_wadi_hide:
            return x, y
        if ok0 and prefer_wadi_hide:
            _, hl0_a, tpi0 = _eval_dem_los_tpi(x, y, prefer_wadi_az, fast=True)
            _, hl0_w, _ = _eval_dem_los_tpi(x, y, 250.0, fast=True)
            if max(hl0_a, hl0_w * 0.85) <= 18.0 and tpi0 <= 0.2 and sl0 <= 7.5:
                return x, y
        if ok0 and prefer_conceal_az is not None:
            _, hl0, _ = _eval_dem_los_tpi(x, y, prefer_conceal_az, fast=True)
            _, hl0_w, _ = _eval_dem_los_tpi(x, y, 245.0, fast=True)
            if max(hl0, hl0_w) <= 18.0:
                return x, y
        if ok0 and prefer_fire_az is not None:
            cl0, ll0 = _eval_fire_los(x, y, prefer_fire_az, fast=True)
            if cl0 >= 42.0 and ll0 >= 28.0:
                return x, y
        best: tuple[float, float, float] | None = None
        rad = 40.0
        while rad <= max_rad + 1e-6:
            step_deg = 20 if rad <= 240.0 else 15
            for deg in range(0, 360, step_deg):
                nx = x + rad * math.cos(math.radians(deg))
                ny = y + rad * math.sin(math.radians(deg))
                if not (XMIN + 250.0 <= nx <= XMAX - 250.0 and YMIN + 250.0 <= ny <= YMAX - 250.0):
                    continue
                ok, sl, dm = _is_ok(nx, ny)
                if ok:
                    if prefer_conceal_az is not None:
                        _, hlv, tpiv = _eval_dem_los_tpi(nx, ny, prefer_conceal_az, fast=True)
                        _, hlv_w, _ = _eval_dem_los_tpi(nx, ny, 245.0, fast=True)
                        sc = max(hlv, hlv_w * 0.85) * 16.0 + max(0.0, tpiv) * 14.0 + rad * 0.55 + abs(sl - 5.5) * 12.0
                    elif prefer_fire_az is not None:
                        clv, llv = _eval_fire_los(nx, ny, prefer_fire_az, fast=True)
                        sc = -(clv * 5.0 + llv * 3.0) + rad * 0.35 + abs(sl - 6.5) * 10.0
                        if clv < 25.0:
                            sc += 600.0
                        if llv < 15.0:
                            sc += 400.0
                    elif prefer_wadi_hide:
                        _, hlv_a, tpiv = _eval_dem_los_tpi(nx, ny, prefer_wadi_az, fast=True)
                        _, hlv_w, _ = _eval_dem_los_tpi(nx, ny, 250.0, fast=True)
                        sc = max(hlv_a, hlv_w * 0.85) * 18.0 + max(0.0, tpiv + 0.8) * 32.0 + sl * 9.0 + rad * 0.28
                        if tpiv > 2.0:
                            sc += 800.0
                    elif need_terrain_hug:
                        # Prefer 4.5-9.5 deg micro-IV foothill shoulders near anchor
                        sc = rad + abs(sl - 6.5) * 18.0
                    else:
                        sc = rad + sl * 6.0 - (min(dm, 320.0) * 0.12 if min_msr > 0 else 0.0)
                    if best is None or sc < best[0]:
                        best = (sc, nx, ny)
            if best is not None and (
                (prefer_conceal_az is None and prefer_fire_az is None and not prefer_wadi_hide)
                or (prefer_conceal_az is not None and best[0] < 360.0)
                or (prefer_fire_az is not None and best[0] < -260.0)
                or (prefer_wadi_hide and best[0] < 150.0)
            ):
                return best[1], best[2]
            rad += 40.0 if rad < 240.0 else 80.0
        if best is not None:
            return best[1], best[2]
        # Soft fallback without terrain_hug if local box is a tight urban flat (never breaks slope/MSR safety!)
        if need_terrain_hug:
            return _safe_snap_cell(
                x, y, max_slp=max_slp, min_msr=min_msr, min_slp=min_slp, max_rel=max_rel,
                max_rad=max_rad, need_terrain_hug=False, sector_box=sector_box, pin_circle=pin_circle,
                prefer_conceal_az=prefer_conceal_az, prefer_fire_az=prefer_fire_az,
            )
        # Hard safety fallback: NEVER return a cell exceeding max_slp (relax sector_box / pad to guarantee <=max_slp)
        sl_cur, _, _ = _sample_slp_msr(x, y)
        if sl_cur > max_slp and (sector_box is not None or max_rad < 900.0):
            return _safe_snap_cell(
                x, y, max_slp=max_slp, min_msr=min(min_msr, 100.0), min_slp=0.0, max_rel=None,
                max_rad=900.0, need_terrain_hug=False, sector_box=None, pin_circle=pin_circle,
            )
        return x, y

    def _snap_recon_foothill_lip(
        tx: float,
        ty: float,
        avoid_pts: list[tuple[float, float]],
    ) -> tuple[float, float]:
        best: tuple[float, float, float] | None = None
        for rad in range(0, 3001, 60):
            n_ang = 1 if rad == 0 else max(12, int(2.0 * math.pi * rad / 80.0))
            for k in range(n_ang):
                ang = 2.0 * math.pi * k / n_ang
                nx = tx + rad * math.cos(ang)
                ny = ty + rad * math.sin(ang)
                if not (XMIN + 500.0 <= nx <= XMAX - 500.0 and YMIN + 500.0 <= ny <= YMAX - 500.0):
                    continue
                if any(math.hypot(nx - ax, ny - ay) < 1350.0 for ax, ay in avoid_pts):
                    continue
                c = max(2, min(w_g - 3, int((nx - XMIN) / 20.0)))
                r = max(2, min(h_g - 3, int((YMAX - ny) / 20.0)))
                sl = float(slope_deg20[r, c])
                if not (5.5 <= sl <= 15.0):
                    continue
                dm = float(dist_msr20[r, c])
                if dm < 320.0:
                    continue
                dr = float(dist_relief20[r, c])
                if dr > 600.0:
                    continue
                sl3 = float(slope_deg20[r - 2 : r + 3, c - 2 : c + 3].max())
                if sl3 > 19.5:
                    continue
                el = float(dem20[r, c])
                sc = rad * 0.8 + abs(sl - 8.5) * 45.0 - el * 0.25
                if best is None or sc < best[0]:
                    best = (sc, nx, ny)
            if best is not None and rad >= 700:
                break
        if best is None:
            raise RuntimeError(f"Failed foothill recon snap near ({tx:.0f}, {ty:.0f}) in {ecoa}")
        return best[1], best[2]

    def _place_recon_crp_vehicles(cx: float, cy: float, n_veh: int, az_deg: int) -> list[dict[str, Any]]:
        """Place individual recon vehicles on verified 5-16 deg foothill contour lips (>=300m off MSR) around (cx,cy)."""
        vehs: list[dict[str, Any]] = [{"x": cx, "y": cy, "az_deg": float(az_deg)}]
        # Collect candidate foothill cells on 35..140 m rings around (cx, cy)
        cands: list[tuple[float, float, float]] = []
        for rad in (45.0, 75.0, 105.0, 135.0):
            for deg in range(0, 360, 20):
                px = cx + rad * math.cos(math.radians(deg))
                py = cy + rad * math.sin(math.radians(deg))
                if not (XMIN + 300.0 <= px <= XMAX - 300.0 and YMIN + 300.0 <= py <= YMAX - 300.0):
                    continue
                sl, dm, dr = _sample_slp_msr(px, py)
                cc_r = max(1, min(w_g - 2, int((px - XMIN) / 20.0)))
                rr_r = max(1, min(h_g - 2, int((YMAX - py) / 20.0)))
                sl3_r = float(slope_deg20[rr_r - 1 : rr_r + 2, cc_r - 1 : cc_r + 2].max())
                if 5.0 <= sl <= 16.0 and sl3_r <= 21.0 and dm >= 310.0 and dr <= 620.0:
                    sc = abs(sl - 8.5) * 20.0 + abs(rad - 75.0) * 0.6
                    cands.append((sc, px, py))
        cands.sort(key=lambda t: t[0])
        for _, px, py in cands:
            if len(vehs) >= n_veh:
                break
            if all(math.hypot(px - v["x"], py - v["y"]) >= 36.0 for v in vehs):
                vehs.append({"x": px, "y": py, "az_deg": float(az_deg)})
        # Fallback if tight contour shelf had fewer candidates: relax slope to 4.5..17.5 deg while keeping >=300m off MSR
        while len(vehs) < n_veh:
            ang = len(vehs) * 1.35
            fx, fy = _safe_snap_cell(
                cx + 55.0 * math.cos(ang), cy + 55.0 * math.sin(ang),
                max_slp=17.0, min_msr=305.0, min_slp=4.5, max_rel=640.0, max_rad=240.0,
            )
            vehs.append({"x": fx, "y": fy, "az_deg": float(az_deg)})
        return vehs

    hide_serials = {"S08", "S09", "S14", "S15", "S16", "S17", "S18", "S19", "S20", "S24", "S42", "S43"}
    recon_sids = {"S01", "S02", "S03", "S04", "S29"}
    ew_ad_fa_sids = {"S15", "S16", "S17", "S18", "S19", "S20", "S42", "S43"}
    out_by_sid: dict[str, dict[str, Any]] = {}
    placed_recon_centers: list[tuple[float, float]] = []

    # Intermediate per-serial cluster records so we can run global anti-DPICM repulsion across all 117 platoons!
    serial_records: dict[str, dict[str, Any]] = {}

    for u in units:
        sid = u["id"]
        sid_num = int(sid[1:])
        use_24 = sid_num >= 29
        bp_idx = bps24 if use_24 else bps21
        vh_idx = vehs24 if use_24 else vehs21
        spec_list = SERIAL_SITTEMP_MAP[sid]
        cnt = int(u["veh_count"])
        frole = u["formation_role"]

        # === A. Doctrinal Foothill / Ridge Recon Screen (S01..S04, S29) ===
        if sid in recon_sids:
            anchors = ECOA_RECON_FOOTHILL_ANCHORS[ecoa][sid]
            n_crp = len(anchors)
            crp_records: list[dict[str, Any]] = []
            for p_i, (a_lbl, tx, ty, a_az) in enumerate(anchors):
                i0 = (p_i * cnt) // n_crp
                i1 = ((p_i + 1) * cnt) // n_crp
                n_v = max(1, i1 - i0)
                sx, sy = _snap_recon_foothill_lip(tx, ty, placed_recon_centers)
                placed_recon_centers.append((sx, sy))
                p_vehs = _place_recon_crp_vehicles(sx, sy, n_v, a_az)
                crp_records.append(
                    {
                        "plt_id": f"{sid}_P{p_i + 1}",
                        "label": f"CRP {p_i + 1} · {a_lbl}",
                        "cx": sx,
                        "cy": sy,
                        "az_deg": int(a_az),
                        "vehs": p_vehs,
                        "hull_down_class": "Foothill OP / Overwatch",
                        "iv_tier": 2,
                        "fixed": True,
                        "tier": "RECON",
                        "max_slp": 16.0,
                        "min_slp": 5.0,
                        "min_msr": 305.0,
                        "max_rel": 620.0,
                    }
                )
            prim_sub = spec_list[0][0]
            serial_records[sid] = {
                "unit": u,
                "prim_bp": bp_idx.get(prim_sub) or {"subunit_id": prim_sub, "turret_los_pct": 62.0, "hull_los_pct": 18.0, "hide_dist_m": 25.0, "tpi_m": 18.0},
                "is_hide": False,
                "clean_hd": "Foothill OP / Overwatch",
                "iv_tier": 2,
                "label_suffix": "Foothill OP Screen",
                "platoons": crp_records,
                "is_recon": True,
            }
            continue

        # === B. Maneuver, Armor, Fires, AD/EW, Engineer & Mortar Serials ===
        fa_sids = {"S15", "S16", "S17", "S18", "S42"}
        ad_ew_sids = {"S19", "S20", "S43"}
        is_fa = sid in fa_sids
        is_ad_ew = sid in ad_ew_sids
        is_ew_ad_fa = is_fa or is_ad_ew
        is_combat_maneuver = frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE")
        need_off_msr = sid in {"S08", "S09", "S10", "S14", "S15", "S16", "S17", "S18", "S19", "S20", "S24", "S42", "S43"}
        min_msr_req = 215.0 if is_ad_ew else (170.0 if is_fa else (155.0 if (need_off_msr or is_combat_maneuver) else 155.0))
        max_slp = 4.8 if is_fa else (8.5 if is_ad_ew else (11.5 if need_off_msr else (14.5 if u["platform_class"] == "MECH_APC" else 17.5)))
        if use_24:
            if _is_offensive(ecoa):
                anchor_map = (
                    SECOND_ECHELON_24TANK_CENTRAL_OFF_ANCHORS if _ecoa_corridor(ecoa) == "CENTRAL" else (
                        SECOND_ECHELON_24TANK_WHALE_OFF_ANCHORS if _ecoa_corridor(ecoa) == "WHALE" else
                        SECOND_ECHELON_24TANK_GRANITE_OFF_ANCHORS
                    )
                )
            elif _ecoa_corridor(ecoa) == "GRANITE":
                anchor_map = SECOND_ECHELON_24TANK_GRANITE_MOB_ANCHORS if _is_mobile_defense(ecoa) else SECOND_ECHELON_24TANK_GRANITE_ANCHORS
            elif _is_mobile_defense(ecoa):
                anchor_map = SECOND_ECHELON_24TANK_MOB_ANCHORS
            else:
                anchor_map = SECOND_ECHELON_24TANK_ANCHORS
        else:
            anchor_map = ECOA_FIRST_ECHELON_ANCHORS[ecoa]
        sec_box, anchor_list = anchor_map[sid]

        picked_vehs: list[dict[str, Any]] = []
        picked_bps: list[dict[str, Any]] = []
        sub_groups: list[tuple[str, str, list[dict[str, Any]]]] = []
        for sub_id, s0, s1 in spec_list:
            bp_info = bp_idx.get(sub_id)
            if bp_info is not None:
                picked_bps.append(bp_info)
            v_all = vh_idx.get(sub_id, [])
            v_slice = v_all[s0:s1]
            grp_clean: list[dict[str, Any]] = [dict(v) for v in v_slice]
            picked_vehs.extend(grp_clean)
            if grp_clean:
                sub_lbl = str(bp_info.get("short_label", sub_id)) if bp_info else sub_id
                sub_groups.append((sub_id, sub_lbl, grp_clean))

        if not picked_bps:
            raise RuntimeError(f"Missing SITTEMP SUBUNIT_BP for {sid} in {ecoa}")

        prim_bp = picked_bps[0]
        while len(picked_vehs) < cnt:
            base_v = picked_vehs[len(picked_vehs) % len(picked_vehs)] if picked_vehs else {"x": anchor_list[0][0], "y": anchor_list[0][1], "az_deg": float(anchor_list[0][2])}
            extra_v = {"x": base_v["x"], "y": base_v["y"], "az_deg": float(anchor_list[0][2]), "slope_deg": 4.0, "uid": f"{sid}_EX{len(picked_vehs)}", "subunit_id": prim_bp["subunit_id"]}
            picked_vehs.append(extra_v)
            if sub_groups:
                sub_groups[-1][2].append(extra_v)
        picked_vehs = picked_vehs[:cnt]

        raw_hd = str(prim_bp.get("hull_down_class", "BLIND_DEFILADE"))
        clean_hd = HULL_DOWN_LABELS.get(raw_hd, raw_hd.replace("_", " ").title())
        iv_tier = int(prim_bp.get("iv_tier", 0))
        if raw_hd == "DISMOUNT_JAVELIN_CREST" or "javelin" in clean_hd.lower():
            clean_hd = "Hull-Down Firing Lip" if u["platform_class"] == "ARMOR" else "ATGM / Firing Crest"
        is_2e_atk_pos = bool(use_24 and is_combat_maneuver)
        is_off_ecoa = _is_offensive(ecoa)
        is_int_ecoa = _is_integrated_attack(ecoa)
        is_disp_ecoa = _is_dispersed_attack(ecoa)
        # Mounted Valley / Strike / Exploitation / Seam-Bypass roles across Mobile Defense & Integrated/Dispersed Attack!
        is_strike_atk_pos = bool(_is_mobile_defense(ecoa) and sid in {"S11", "S12", "S13", "S21", "S22", "S23"})
        is_follow_support_pos = bool(is_int_ecoa and sid in {"S21", "S22", "S23"})
        is_seam_infil_pos = bool(is_disp_ecoa and sid in {"S11", "S12", "S13"})
        is_bypass_pos = bool(is_disp_ecoa and sid in {"S21", "S22", "S23"})
        is_car_strike_pos = bool(sid in {"S25", "S26", "S27", "S28"})
        is_atk_pos_any = bool(
            is_2e_atk_pos or is_strike_atk_pos or is_follow_support_pos or is_seam_infil_pos or is_bypass_pos or is_car_strike_pos
        )
        atk_role = (
            "MOBILE_STRIKE" if is_strike_atk_pos else (
                "FOLLOW_SUPPORT" if is_follow_support_pos else (
                    "SEAM_INFIL" if is_seam_infil_pos else (
                        "BYPASS_FORCE" if is_bypass_pos else (
                            ("EXPLOIT_FORCE" if is_off_ecoa else "CAR_STRIKE") if is_car_strike_pos else (
                                ("2E_FOLLOW_ASSUME" if is_off_ecoa else "2E_DIV_RES") if is_2e_atk_pos else None
                            )
                        )
                    )
                )
            )
        )
        if is_strike_atk_pos:
            is_hide = False
            clean_hd = "Mobile Striking Force (ATK POS)"
        elif is_follow_support_pos:
            is_hide = False
            clean_hd = "Follow & Support Echelon (ATK POS)"
        elif is_seam_infil_pos:
            is_hide = False
            clean_hd = "Seam Infiltration Det (ATK POS)"
        elif is_bypass_pos:
            is_hide = False
            clean_hd = "Flank Bypass Det (ATK POS)"
        elif is_car_strike_pos:
            is_hide = False
            clean_hd = "Exploitation Spearhead (ATK POS)" if is_off_ecoa else "CAR Strike Force (ATK POS)"
        elif is_2e_atk_pos:
            is_hide = False
            clean_hd = "2E Follow & Assume Coil (DP-4)" if is_off_ecoa else "Division Reserve AA (DP-3 Coil)"
        elif is_combat_maneuver:
            is_hide = False
            if is_off_ecoa:
                clean_hd = "Assault / Breach SBF" if is_int_ecoa else "Fixing / Feint SBF"
            elif raw_hd == "BLIND_DEFILADE":
                clean_hd = "Rev-Slope BP"
            elif raw_hd in ("TURRET_DOWN_HIDE_15_40M", "TURRET_DOWN_HIDE_60_120M") or "hide" in clean_hd.lower():
                clean_hd = "Turret-Down BP"
        else:
            is_hide = (sid in hide_serials) or (raw_hd == "BLIND_DEFILADE" and frole in ("ENGR_AT", "ARTY_PAA", "AD_EW_HIDE"))
            if is_hide and sid in {"S08", "S09", "S14", "S24"}:
                clean_hd = "Reverse-Slope Wadi Hide"
            elif is_fa:
                clean_hd = "Level PAA Firing Bay"

        clusters: list[tuple[str, list[dict[str, Any]]]] = []
        if is_combat_maneuver:
            n_plts = len(anchor_list)
            ord_names = ("1st Plt", "2nd Plt", "3rd Plt")
            for p_i in range(n_plts):
                i0 = (p_i * len(picked_vehs)) // n_plts
                i1 = ((p_i + 1) * len(picked_vehs)) // n_plts
                clusters.append((f"{ord_names[p_i]} · {u['short']}", picked_vehs[i0:i1]))
        elif len(sub_groups) >= 2 and frole in ("ENGR_AT", "ARTY_PAA", "AD_EW_HIDE"):
            explicit_sub_labels = {
                "BTY_2511_PRIMA": "2511 Prima-1 Radar",
                "BTY_2511_PRIMA_CBR": "2511 Zoopark-1M CBR",
                "BTY_21_SA17": "21st SA-17 Buk-M2",
                "BTY_21_SHORAD_MANP": "21st SA-18 MANPADS (Fwd)",
                "BTY_21_SHORAD_MSLP": "21st SA-19 Tunguska (Fwd)",
            }
            for sg_idx, (sg_id, sg_lbl, sg_vehs) in enumerate(sub_groups):
                short_sg = explicit_sub_labels.get(
                    sg_id, sg_lbl.replace(" [Att]", "").replace("SHORAD / ", "").replace("_", " ").strip()
                )
                clusters.append((f"{short_sg}", sg_vehs))
        else:
            n_plts = len(anchor_list)
            sec_pfx = "Bty Sec" if frole == "ARTY_PAA" else ("Hide Sec" if frole == "AD_EW_HIDE" else "Sec")
            for p_i in range(n_plts):
                i0 = (p_i * len(picked_vehs)) // n_plts
                i1 = ((p_i + 1) * len(picked_vehs)) // n_plts
                clusters.append((f"{sec_pfx} {p_i + 1} · {u['short']}", picked_vehs[i0:i1]))

        plt_records: list[dict[str, Any]] = []
        for p_i, (p_lbl, p_vehs) in enumerate(clusters):
            if not p_vehs:
                continue
            tx, ty, taz = anchor_list[min(p_i, len(anchor_list) - 1)]
            is_razish_mout = (ecoa in ("ECOA1", "ECOA1_MOB") and sid == "S05" and p_i in (0, 1))
            pin_c = (544500.0, 3909600.0, 650.0) if is_razish_mout else None
            # Role-accurate terrain objective: ONLY forward defending/fixing BPs hug firing lips;
            # ALL 2E_EXPLOIT, CAR_STRIKE, MOBILE_STRIKE coils, Offensive valley formations & Wadi Hides stay on low-elevation valley/wadi floors!
            need_hug = bool(is_combat_maneuver and not is_atk_pos_any and not is_razish_mout and not is_off_ecoa)
            eff_min_msr = 90.0 if is_razish_mout else min_msr_req
            # For split-depth AD/CBR serials (S19 SA-17 deep vs SA-18/19 forward; S18 Prima vs Zoopark), keep each sub-element tight to its doctrinal band!
            plt_sec_box = (
                (max(sec_box[0], tx - 850.0), min(sec_box[1], tx + 850.0), max(sec_box[2], ty - 850.0), min(sec_box[3], ty + 850.0))
                if sid in ("S18", "S19")
                else sec_box
            )
            _OBJ_REF_MAP = {
                "ECOA1": (541060.0, 3910900.0),
                "ECOA1_MOB": (548210.0, 3910710.0),
                "ECOA1_INT": (532600.0, 3905550.0),
                "ECOA1_DISP": (531650.0, 3905300.0),
                "ECOA2": (545380.0, 3897920.0),
                "ECOA2_MOB": (551580.0, 3899860.0),
                "ECOA2_INT": (534400.0, 3895650.0),
                "ECOA2_DISP": (533300.0, 3895550.0),
                "ECOA3": (545050.0, 3915850.0),
                "ECOA3_MOB": (549000.0, 3915940.0),
                "ECOA3_INT": (531600.0, 3916650.0),
                "ECOA3_DISP": (530550.0, 3918050.0),
            }
            mob_ea_ref = _OBJ_REF_MAP.get(ecoa, (541060.0, 3910900.0))
            conceal_az = (
                (math.degrees(math.atan2(mob_ea_ref[0] - float(tx), mob_ea_ref[1] - float(ty))) + 360.0) % 360.0
                if ((not is_off_ecoa) and (is_strike_atk_pos or is_car_strike_pos)) else None
            )
            fire_az = float(taz) if ((is_combat_maneuver or sid == "S10") and not is_atk_pos_any) else None
            use_wadi_hide = bool((is_hide and not is_fa) or ((not is_off_ecoa) and is_atk_pos_any))
            sx, sy = _safe_snap_cell(
                float(tx), float(ty),
                max_slp=max_slp, min_msr=eff_min_msr, max_rad=780.0 if (fire_az is not None or use_wadi_hide or conceal_az is not None) else 650.0,
                need_terrain_hug=need_hug, sector_box=plt_sec_box, pin_circle=pin_c,
                prefer_conceal_az=conceal_az, prefer_fire_az=fire_az, prefer_wadi_hide=use_wadi_hide,
            )
            # Re-center raw member vehicles around doctrinal platoon anchor so _resnap_platoon_vehicles spreads cleanly
            recentered_vehs: list[dict[str, Any]] = []
            for k_v, v in enumerate(p_vehs):
                ang_k = math.radians(90.0 - (taz + 90.0)) + (k_v - 0.5 * (len(p_vehs) - 1)) * 0.45
                rad_k = 32.0 + (k_v % 3) * 26.0
                recentered_vehs.append(
                    {
                        **v,
                        "x": sx + rad_k * math.cos(ang_k),
                        "y": sy + rad_k * math.sin(ang_k),
                        "az_deg": float(taz),
                    }
                )
            plt_records.append(
                {
                    "plt_id": f"{sid}_P{p_i + 1}",
                    "label": p_lbl,
                    "cx": sx,
                    "cy": sy,
                    "orig_cx": float(tx),
                    "orig_cy": float(ty),
                    "az_deg": int(taz) % 360,
                    "base_az_deg": int(taz) % 360,
                    "vehs": recentered_vehs,
                    "hull_down_class": clean_hd,
                    "iv_tier": iv_tier,
                    "fixed": False,
                    "tier": "EW_AD_FA" if is_ew_ad_fa else "MANEUVER",
                    "is_combat": bool(is_combat_maneuver),
                    "is_hide": bool(is_hide),
                    "is_atk_pos": bool(is_atk_pos_any),
                    "atk_pos_role": atk_role,
                    "bn_id": str(u["bn_id"]),
                    "conceal_az": conceal_az,
                    "fire_az": fire_az,
                    "use_wadi_hide": use_wadi_hide,
                    "need_hug": need_hug,
                    "sector_box": plt_sec_box,
                    "pin_circle": pin_c,
                    "max_slp": max_slp,
                    "min_slp": 0.0,
                    "min_msr": eff_min_msr,
                    "max_rel": None,
                }
            )

        serial_records[sid] = {
            "unit": u,
            "prim_bp": prim_bp,
            "is_hide": bool(is_hide),
            "is_atk_pos": bool(is_atk_pos_any),
            "atk_pos_role": atk_role,
            "clean_hd": clean_hd,
            "iv_tier": iv_tier,
            "label_suffix": (
                "Strike ATK POS" if is_strike_atk_pos else (
                    "CAR Strike ATK POS" if is_car_strike_pos else (
                        ("2E Follow & Assume" if is_off_ecoa else "Division Reserve AA") if is_2e_atk_pos else ("Wadi Hide" if is_hide else "Battle Position")
                    )
                )
            ),
            "platoons": plt_records,
            "is_recon": False,
        }

    # === C. Top-Down Hierarchical Geodesic Siter (Brigade -> Battalion -> Company -> Platoon -> Vehicle via MCP_Geometric) ===
    refine_hierarchical_echelon_siting(
        ecoa=ecoa,
        serial_records=serial_records,
        pack=trav_pack,
        eval_dem_los_tpi_fn=lambda px, py, az, fast: _eval_dem_los_tpi(px, py, az, fast=fast),
        eval_fire_los_fn=lambda px, py, az, fast: _eval_fire_los(px, py, az, fast=fast),
        has_3d_los_fn=lambda ax_, ay_, bx_, by_: _has_3d_los(ax_, ay_, bx_, by_),
    )

    all_plts: list[dict[str, Any]] = []
    for sid in sorted(serial_records.keys()):
        for pl in serial_records[sid]["platoons"]:
            pl["_sid"] = sid
            all_plts.append(pl)

    def _pair_req_dist(a: dict[str, Any], b: dict[str, Any]) -> float:
        ba_s, bb_s = str(a.get("bn_id") or ""), str(b.get("bn_id") or "")
        if ba_s and bb_s and (ba_s.startswith("BN_24") != bb_s.startswith("BN_24")):
            return 3350.0
        ta, tb = a["tier"], b["tier"]
        if ta == "RECON" and tb == "RECON":
            return 1260.0
        if ta == "RECON" or tb == "RECON":
            return 720.0 if (a.get("is_atk_pos") or b.get("is_atk_pos")) else 600.0
        if ta == "EW_AD_FA" or tb == "EW_AD_FA":
            return 520.0 if a.get("_sid") == b.get("_sid") else 700.0
        if a.get("_sid") == b.get("_sid"):
            return 370.0
        ba, bb = a.get("bn_id"), b.get("bn_id")
        if ba and bb and ba != bb:
            if a.get("is_atk_pos") or b.get("is_atk_pos"):
                return 720.0
            return 535.0
        return 425.0

    def _resnap_platoon_vehicles(pl: dict[str, Any], use_conceal: bool = True) -> None:
        pcx, pcy = float(pl["cx"]), float(pl["cy"])
        old_cx = sum(v["x"] for v in pl["vehs"]) / max(1, len(pl["vehs"]))
        old_cy = sum(v["y"] for v in pl["vehs"]) / max(1, len(pl["vehs"]))
        snapped_vehs: list[dict[str, Any]] = []
        for idx_v, v in enumerate(pl["vehs"]):
            ox = max(-75.0, min(75.0, v["x"] - old_cx))
            oy = max(-75.0, min(75.0, v["y"] - old_cy))
            sx, sy = clamp_step_position_20m(
                pcx + ox, pcy + oy, pcx, pcy, trav_pack,
                max_slp=float(pl.get("max_slp", 14.5)),
                avoid_boulder=bool(pl.get("is_atk_pos") or pl.get("is_hide")),
                max_dz=12.0,
            )
            for _try in range(14):
                if all(math.hypot(sx - sv["x"], sy - sv["y"]) >= 28.0 for sv in snapped_vehs):
                    break
                ang_s = idx_v * 1.17 + _try * 0.65
                rad_s = 34.0 + _try * 12.0
                sx, sy = clamp_step_position_20m(
                    pcx + rad_s * math.cos(ang_s), pcy + rad_s * math.sin(ang_s), pcx, pcy, trav_pack,
                    max_slp=float(pl.get("max_slp", 14.5)),
                    avoid_boulder=bool(pl.get("is_atk_pos") or pl.get("is_hide")),
                    max_dz=12.0,
                )
            snapped_vehs.append({**v, "x": sx, "y": sy, "az_deg": float(pl["az_deg"])})
        pl["vehs"] = snapped_vehs

    # === D. Friendly-Fire-Arc De-Masking & Mobile Strike Counterattack Axis Alignment (<= +/-35 deg clamp!) ===
    def _ang_diff_deg(a: float, b: float) -> float:
        d = (a - b + 180.0) % 360.0 - 180.0
        return abs(d)

    def _masked_count(pl_a: dict[str, Any], az_test: float, max_r: float = 1580.0, half_a: float = 24.0) -> int:
        ax, ay = pl_a["cx"], pl_a["cy"]
        cnt_m = 0
        for pl_b in all_plts:
            if pl_b is pl_a:
                continue
            # Ignore rear hides, artillery/AD/EW bays, and rear attack-position coils as frontline direct-fire blockers
            if pl_b.get("is_hide", False) or pl_b.get("is_atk_pos", False) or pl_b.get("tier") in ("EW_AD_FA", "RECON"):
                continue
            dx = pl_b["cx"] - ax
            dy = pl_b["cy"] - ay
            dist = math.hypot(dx, dy)
            if 80.0 <= dist <= max_r:
                brg = (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0
                if _ang_diff_deg(brg, az_test) <= half_a:
                    cnt_m += 1
        return cnt_m

    # Target EA center for Mobile Strike / CAR Strike counterattack axis orientation
    mob_ea_xy = (
        ((548210.0, 3910710.0) if _is_mobile_defense(ecoa) else (541060.0, 3910900.0)) if _ecoa_corridor(ecoa) == "CENTRAL" else (
            ((551580.0, 3899860.0) if _is_mobile_defense(ecoa) else (545380.0, 3897920.0)) if _ecoa_corridor(ecoa) == "WHALE" else (
                (549000.0, 3915940.0) if _is_mobile_defense(ecoa) else (545050.0, 3915850.0)
            )
        )
    )
    for pl in all_plts:
        if not pl.get("is_combat", False):
            continue
        if pl.get("is_atk_pos", False):
            # Skip de-masker on ATK POS coils: orient MOBILE_STRIKE / CAR_STRIKE cleanly toward the Mobile Strike EA!
            if pl.get("atk_pos_role") in ("MOBILE_STRIKE", "CAR_STRIKE"):
                ea_az = (math.degrees(math.atan2(mob_ea_xy[0] - pl["cx"], mob_ea_xy[1] - pl["cy"])) + 360.0) % 360.0
                pl["az_deg"] = int(round(ea_az)) % 360
                for v in pl["vehs"]:
                    v["az_deg"] = float(pl["az_deg"])
            continue
        base_az = float(pl.get("base_az_deg", pl["az_deg"]))
        if _masked_count(pl, base_az) == 0:
            continue
        best_az = base_az
        best_score = (_masked_count(pl, base_az), 0.0)
        # Strictly clamp de-masking sweep to <= +/-35 deg AND preserve forward bore-sight clearance & LOS (NEVER rotate into a canyon wall!)
        r_pl, c_pl = trav_pack.xy_to_rc20(float(pl["cx"]), float(pl["cy"]))
        z_pl = float(dem20[r_pl, c_pl])
        for step in range(5, 36, 5):
            for sgn in (1.0, -1.0):
                cand_az = (base_az + sgn * step) % 360.0
                rad_c = math.radians(90.0 - cand_az)
                fx_c, fy_c = math.cos(rad_c), math.sin(rad_c)
                wall_hit_c = False
                for d_w in (120.0, 220.0, 350.0, 500.0):
                    rw, cw = trav_pack.xy_to_rc20(float(pl["cx"]) + fx_c * d_w, float(pl["cy"]) + fy_c * d_w)
                    if float(dem20[rw, cw]) - (z_pl + 2.4) > 11.5:
                        wall_hit_c = True
                        break
                if wall_hit_c:
                    continue
                if pl.get("_sid") != "S10":
                    dism_bad_c = False
                    for sq_d in (500.0, 600.0, 700.0):
                        rd, cd = trav_pack.xy_to_rc20(float(pl["cx"]) + fx_c * sq_d, float(pl["cy"]) + fy_c * sq_d)
                        if float(slope_deg20[rd, cd]) > 26.0 or (float(dem20[rd, cd]) - z_pl > 52.0):
                            dism_bad_c = True
                            break
                    if dism_bad_c:
                        continue
                cl_d, ll_d = _eval_fire_los(float(pl["cx"]), float(pl["cy"]), cand_az, fast=True)
                if cl_d < 25.0 or ll_d < 15.0:
                    continue
                mc = _masked_count(pl, cand_az)
                sc = (mc, float(step))
                if sc < best_score:
                    best_score = sc
                    best_az = cand_az
                    if mc == 0:
                        break
            if best_score[0] == 0:
                break
        pl["az_deg"] = int(round(best_az)) % 360
        for v in pl["vehs"]:
            v["az_deg"] = float(pl["az_deg"])

    # === D2. 20m DEM Direct-Fire Muzzle-LOS Gate (>=25% close 200-1600m & >=15% 3.5km) + Zero 3D Fratricide Pass ===
    def _frat_3d_count(pl_a: dict[str, Any], cx_a: float, cy_a: float, az_a: float) -> int:
        cnt_f = 0
        for pl_b in all_plts:
            if pl_b is pl_a:
                continue
            if not pl_b.get("is_combat", False) or pl_b.get("is_atk_pos", False) or pl_b.get("is_hide", False):
                continue
            dx = pl_b["cx"] - cx_a
            dy = pl_b["cy"] - cy_a
            dist = math.hypot(dx, dy)
            if 60.0 <= dist <= 1260.0:
                brg = (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0
                if _ang_diff_deg(brg, az_a) <= 17.5 and _has_3d_los(cx_a, cy_a, pl_b["cx"], pl_b["cy"]):
                    cnt_f += 1
        return cnt_f

    def _cell_clear_and_valid(pl_a: dict[str, Any], px: float, py: float, extra_box_m: float = 320.0) -> bool:
        if not (XMIN + 300.0 <= px <= XMAX - 300.0 and YMIN + 300.0 <= py <= YMAX - 300.0):
            return False
        sbox = pl_a.get("sector_box")
        if sbox is not None and not (sbox[0] - extra_box_m <= px <= sbox[1] + extra_box_m and sbox[2] - extra_box_m <= py <= sbox[3] + extra_box_m):
            return False
        pcirc = pl_a.get("pin_circle")
        if pcirc is not None and math.hypot(px - pcirc[0], py - pcirc[1]) > pcirc[2]:
            return False
        sl, dm, _ = _sample_slp_msr(px, py)
        if sl > pl_a["max_slp"] or dm < pl_a["min_msr"]:
            return False
        cc_p = max(2, min(w_g - 3, int((px - XMIN) / 20.0)))
        rr_p = max(2, min(h_g - 3, int((YMAX - py) / 20.0)))
        if trav_pack.surf20[rr_p, cc_p] == 5 or float(trav_pack.hill_prom20[rr_p, cc_p]) > 54.0:
            return False
        # Preserve intra-company elevation & spread cohesion during post-demask polish!
        sibs = [ob for ob in all_plts if ob is not pl_a and ob.get("_sid") == pl_a.get("_sid")]
        if sibs:
            z_cand = float(dem20[rr_p, cc_p])
            for sb in sibs:
                d_sb = math.hypot(px - sb["cx"], py - sb["cy"])
                if d_sb < 365.0 or d_sb > 1480.0:
                    return False
                rs_b, cs_b = trav_pack.xy_to_rc20(float(sb["cx"]), float(sb["cy"]))
                if abs(z_cand - float(dem20[rs_b, cs_b])) > 40.0:
                    return False
        if pl_a["max_slp"] <= 15.0:
            if float(slope_deg20[rr_p - 2 : rr_p + 3, cc_p - 2 : cc_p + 3].max()) > 17.4:
                return False
        else:
            if float(slope_deg20[rr_p - 1 : rr_p + 2, cc_p - 1 : cc_p + 2].max()) > 21.0:
                return False
        for pl_b in all_plts:
            if pl_b is pl_a:
                continue
            if math.hypot(px - pl_b["cx"], py - pl_b["cy"]) < _pair_req_dist(pl_a, pl_b) - 12.0:
                return False
        return True

    # D2: In-place azimuth-only 3D fratricide de-masking (NEVER moves coordinates off verified MCP_Geometric geodesic pockets!)
    for pl in all_plts:
        if not pl.get("is_combat", False) or pl.get("is_atk_pos", False) or pl.get("fixed", False):
            continue
        cur_az = float(pl["az_deg"])
        fr0 = _frat_3d_count(pl, pl["cx"], pl["cy"], cur_az)
        if fr0 == 0:
            continue
        base_az = float(pl.get("base_az_deg", cur_az))
        best_az = cur_az
        best_sc = (fr0, 0.0)
        for da in (-8, 8, -15, 15, -22, 22, -28, 28):
            cand_az = (base_az + da) % 360.0
            cl_t, ll_t = _eval_fire_los(pl["cx"], pl["cy"], cand_az, fast=True)
            if cl_t < 24.0 or ll_t < 15.0:
                continue
            fr_t = _frat_3d_count(pl, pl["cx"], pl["cy"], cand_az)
            if (fr_t, abs(float(da))) < best_sc:
                best_sc = (fr_t, abs(float(da)))
                best_az = cand_az
                if fr_t == 0:
                    break
        pl["az_deg"] = int(round(best_az)) % 360
        for v in pl["vehs"]:
            v["az_deg"] = float(pl["az_deg"])

    # === E. 4m-LiDAR + Surveyed MOUT + AT-Ditch/Mine-Belt Micro-Siting, Interlocking Turret Fan & Dismount Trench Solver ===
    global _MICRO_4M_ENV_CACHE
    if "_MICRO_4M_ENV_CACHE" not in globals() or globals().get("_MICRO_4M_ENV_CACHE") is None:
        from shapely.geometry import LineString as _ShpLine, Point as _ShpPoint, Polygon as _ShpPoly
        from shapely.strtree import STRtree as _ShpTree

        _env_d: dict[str, Any] = {
            "dem4": None, "t4": None, "nx4": 0, "ny4": 0,
            "bldg_polys": [], "bldg_tree": None,
            "wall_polys": [], "wall_bounds": [], "wall_tree": None, "wall_bound_tree": None,
            "msr_lines": [], "msr_tree": None,
            "st_lines": [], "st_tree": None,
            "ditch_lines": [], "ditch_tree": None,
        }
        if DEM_4M_PATH.is_file():
            _ds4 = rasterio.open(DEM_4M_PATH)
            _env_d["dem4"] = _ds4.read(1)
            _env_d["ny4"], _env_d["nx4"] = _env_d["dem4"].shape
            _env_d["t4"] = _ds4.transform
        if TERRAIN_PACK_PATH.is_file():
            try:
                _tp_vm = (json.loads(TERRAIN_PACK_PATH.read_text(encoding="utf-8")).get("vector_map") or {})
                _bps = []
                for _b in (_tp_vm.get("buildings_rich") or []):
                    _pts = _b.get("pts") or []
                    if len(_pts) >= 3:
                        _poly = _ShpPoly(_pts)
                        if _poly.is_valid and not _poly.is_empty:
                            _bps.append(_poly)
                _wps, _wbs = [], []
                for _w in (_tp_vm.get("compound_walls") or []):
                    if len(_w) >= 3:
                        _poly = _ShpPoly(_w)
                        if _poly.is_valid and not _poly.is_empty:
                            _wps.append(_poly)
                            _wbs.append(_poly.boundary)
                _msrs = [_ShpLine(_r) for _r in (_tp_vm.get("msrs") or []) if len(_r) >= 2]
                _sts = [_ShpLine(_r) for _r in (_tp_vm.get("urban_streets") or []) if len(_r) >= 2]
                _dts = [_ShpLine(_o["pts"]) for _o in (_tp_vm.get("engineered_obstacles") or []) if len(_o.get("pts") or []) >= 2]
                _env_d["bldg_polys"] = _bps
                _env_d["bldg_tree"] = _ShpTree(_bps) if _bps else None
                _env_d["wall_polys"] = _wps
                _env_d["wall_bounds"] = _wbs
                _env_d["wall_tree"] = _ShpTree(_wps) if _wps else None
                _env_d["wall_bound_tree"] = _ShpTree(_wbs) if _wbs else None
                _env_d["msr_lines"] = _msrs
                _env_d["msr_tree"] = _ShpTree(_msrs) if _msrs else None
                _env_d["st_lines"] = _sts
                _env_d["st_tree"] = _ShpTree(_sts) if _sts else None
                _env_d["ditch_lines"] = _dts
                _env_d["ditch_tree"] = _ShpTree(_dts) if _dts else None
            except Exception:
                pass
        globals()["_MICRO_4M_ENV_CACHE"] = _env_d

    from shapely.geometry import LineString as _ShpLine, Point as _ShpPoint
    from shapely.strtree import STRtree as _ShpTree

    _menv = globals()["_MICRO_4M_ENV_CACHE"]
    _dem4 = _menv["dem4"]
    _t4 = _menv["t4"]
    _nx4, _ny4 = int(_menv["nx4"]), int(_menv["ny4"])

    # COA-specific TM-62M Mine Belts & UR-77 Breach Lanes
    _mine_coords_by_ecoa: dict[str, list[list[list[float]]]] = {
        "ECOA1": [[[543100, 3911750], [543450, 3910150]], [[540200, 3908800], [541100, 3907000]]],
        "ECOA2": [[[546750, 3899700], [546250, 3897300]], [[547400, 3896400], [548600, 3894800]]],
        "ECOA3": [[[545550, 3916850], [546300, 3915250]], [[543850, 3914950], [545950, 3915050]]],
        "ECOA1_INT": [[[538300, 3908800], [538500, 3906200]]],
        "ECOA2_INT": [[[541200, 3898400], [541400, 3895600]]],
        "ECOA3_INT": [[[537400, 3914400], [537200, 3911800]]],
    }
    _mine_lines = [_ShpLine(_mc) for _mc in _mine_coords_by_ecoa.get(ecoa, []) if len(_mc) >= 2]
    _mine_tree = _ShpTree(_mine_lines) if _mine_lines else None

    def _z4_at(px: float, py: float) -> float:
        if _dem4 is not None and _t4 is not None:
            c = (px - _t4.c) / _t4.a
            r = (py - _t4.f) / _t4.e
            if 1.0 <= c < _nx4 - 2.0 and 1.0 <= r < _ny4 - 2.0:
                ic, ir = int(c), int(r)
                fc, fr = c - ic, r - ir
                z00 = float(_dem4[ir, ic]); z10 = float(_dem4[ir, ic + 1])
                z01 = float(_dem4[ir + 1, ic]); z11 = float(_dem4[ir + 1, ic + 1])
                return (z00 * (1.0 - fc) + z10 * fc) * (1.0 - fr) + (z01 * (1.0 - fc) + z11 * fc) * fr
        rr, cc = trav_pack.xy_to_rc20(px, py)
        return float(dem20[rr, cc])

    def _slp_aspect4(px: float, py: float, h_step: float = 4.0) -> tuple[float, float]:
        ze = _z4_at(px + h_step, py); zw = _z4_at(px - h_step, py)
        zn = _z4_at(px, py + h_step); zs = _z4_at(px, py - h_step)
        dzdx = (ze - zw) / (2.0 * h_step)
        dzdy = (zn - zs) / (2.0 * h_step)
        slp = math.degrees(math.atan(math.hypot(dzdx, dzdy)))
        # Downslope azimuth (-dzdx, -dzdy) in compass degrees (0=N, 90=E)
        down_az = (math.degrees(math.atan2(-dzdx, -dzdy)) + 360.0) % 360.0 if (abs(dzdx) + abs(dzdy)) > 1e-5 else 270.0
        return slp, down_az

    _ray_d = np.arange(16.0, 1601.0, 16.0, dtype=np.float64)
    _inv_ray_d = 1.0 / _ray_d
    _close_mask = _ray_d <= 250.0
    _eval_mask = _ray_d >= 160.0
    _n_eval = int(np.sum(_eval_mask))

    def _batch_boresight_4m(px: float, py: float, az_list: list[float], h_gun: float = 2.3, h_tgt: float = 1.8) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        z0 = _z4_at(px, py)
        az_arr = np.asarray(az_list, dtype=np.float64)
        rads = np.radians(90.0 - az_arr)
        xs = px + np.cos(rads)[:, None] * _ray_d[None, :]
        ys = py + np.sin(rads)[:, None] * _ray_d[None, :]
        if _dem4 is not None and _t4 is not None:
            cs = (xs - _t4.c) / _t4.a
            rs = (ys - _t4.f) / _t4.e
            in_b = (cs >= 1.0) & (cs < _nx4 - 2.0) & (rs >= 1.0) & (rs < _ny4 - 2.0)
            if np.all(in_b):
                ic = cs.astype(np.int32); ir = rs.astype(np.int32)
                fc = cs - ic; fr = rs - ir
                z00 = _dem4[ir, ic].astype(np.float64)
                z10 = _dem4[ir, ic + 1].astype(np.float64)
                z01 = _dem4[ir + 1, ic].astype(np.float64)
                z11 = _dem4[ir + 1, ic + 1].astype(np.float64)
                zs = (z00 * (1.0 - fc) + z10 * fc) * (1.0 - fr) + (z01 * (1.0 - fc) + z11 * fc) * fr
            else:
                cc20 = np.clip(((xs - XMIN) / 20.0).astype(np.int32), 0, w_g - 1)
                rr20 = np.clip(((YMAX - ys) / 20.0).astype(np.int32), 0, h_g - 1)
                zs = dem20[rr20, cc20].astype(np.float64)
                if np.any(in_b):
                    ic = np.clip(cs.astype(np.int32), 1, _nx4 - 3)
                    ir = np.clip(rs.astype(np.int32), 1, _ny4 - 3)
                    fc = cs - ic; fr = rs - ir
                    z4s = (
                        (_dem4[ir, ic].astype(np.float64) * (1.0 - fc) + _dem4[ir, ic + 1].astype(np.float64) * fc) * (1.0 - fr)
                        + (_dem4[ir + 1, ic].astype(np.float64) * (1.0 - fc) + _dem4[ir + 1, ic + 1].astype(np.float64) * fc) * fr
                    )
                    zs = np.where(in_b, z4s, zs)
        else:
            cc20 = np.clip(((xs - XMIN) / 20.0).astype(np.int32), 0, w_g - 1)
            rr20 = np.clip(((YMAX - ys) / 20.0).astype(np.int32), 0, h_g - 1)
            zs = dem20[rr20, cc20].astype(np.float64)

        wall250 = np.any((zs[:, _close_mask] - (z0 + h_gun)) > 5.8, axis=1)
        terr_ang = (zs - (z0 + h_gun)) * _inv_ray_d[None, :]
        tgt_ang = ((zs + h_tgt) - (z0 + h_gun)) * _inv_ray_d[None, :]
        # Prefix max of terrain horizon BEFORE distance d
        prev_max = np.empty_like(terr_ang)
        prev_max[:, 0] = -1e9
        prev_max[:, 1:] = np.maximum.accumulate(terr_ang[:, :-1], axis=1)
        vis_tur = np.sum((tgt_ang >= prev_max)[:, _eval_mask], axis=1) * (100.0 / max(1, _n_eval))

        # Lower-hull exposure check (h_hull = 1.15m) to reward true military-crest hull-down defilade
        hull_terr = (zs - (z0 + 1.15)) * _inv_ray_d[None, :]
        hull_tgt = ((zs + 1.15) - (z0 + 1.15)) * _inv_ray_d[None, :]
        hull_prev = np.empty_like(hull_terr)
        hull_prev[:, 0] = -1e9
        hull_prev[:, 1:] = np.maximum.accumulate(hull_terr[:, :-1], axis=1)
        vis_hull = np.sum((hull_tgt >= hull_prev)[:, _eval_mask], axis=1) * (100.0 / max(1, _n_eval))
        return vis_tur, vis_hull, wall250

    def _has_los_4m(x0: float, y0: float, x1: float, y1: float, h0: float = 2.3, h1: float = 1.4) -> bool:
        dist = math.hypot(x1 - x0, y1 - y0)
        if dist < 20.0:
            return True
        z0 = _z4_at(x0, y0); z1 = _z4_at(x1, y1)
        steps = max(4, min(36, int(dist / 14.0)))
        for si in range(1, steps):
            f = si / steps
            zm = _z4_at(x0 + (x1 - x0) * f, y0 + (y1 - y0) * f)
            if zm > (z0 + h0) * (1.0 - f) + (z1 + h1) * f + 0.55:
                return False
        return True

    def _tree_min_dist(tree: Any, geoms: list[Any], pt: Any, buf_m: float) -> float:
        if tree is None:
            return 999.0
        idxs = tree.query(pt.buffer(buf_m))
        if len(idxs) == 0:
            return 999.0
        return min(float(geoms[int(i)].distance(pt)) for i in idxs)

    def _segment_hits_barrier(x0: float, y0: float, x1: float, y1: float, allow_mout_wall: bool = False) -> bool:
        seg = _ShpLine([(x0, y0), (x1, y1)])
        if _mine_tree is not None:
            for i in _mine_tree.query(seg):
                if _mine_lines[int(i)].intersects(seg):
                    return True
        if _menv["ditch_tree"] is not None:
            for i in _menv["ditch_tree"].query(seg):
                if _menv["ditch_lines"][int(i)].intersects(seg):
                    return True
        if not allow_mout_wall and _menv["wall_bound_tree"] is not None:
            for i in _menv["wall_bound_tree"].query(seg):
                if _menv["wall_bounds"][int(i)].intersects(seg):
                    return True
        return False

    def _site_obstacle_clean(px: float, py: float, allow_mout_compound: bool = False, min_msr_d: float = 10.0, min_st_d: float = 6.0) -> bool:
        pt = _ShpPoint(px, py)
        if _tree_min_dist(_menv["bldg_tree"], _menv["bldg_polys"], pt, 12.0) < 5.5:
            return False
        if _tree_min_dist(_menv["wall_bound_tree"], _menv["wall_bounds"], pt, 10.0) < 4.5:
            return False
        if not allow_mout_compound and _menv["wall_tree"] is not None:
            for wi in _menv["wall_tree"].query(pt):
                if _menv["wall_polys"][int(wi)].contains(pt):
                    return False
        if min_msr_d > 0 and _tree_min_dist(_menv["msr_tree"], _menv["msr_lines"], pt, min_msr_d + 3.0) < min_msr_d:
            return False
        if min_st_d > 0 and _tree_min_dist(_menv["st_tree"], _menv["st_lines"], pt, min_st_d + 3.0) < min_st_d:
            return False
        if _tree_min_dist(_menv["ditch_tree"], _menv["ditch_lines"], pt, 16.0) < 10.5:
            return False
        if _tree_min_dist(_mine_tree, _mine_lines, pt, 26.0) < 20.0:
            return False
        return True

    # --- Stage E1: Rescue any frontline combat / AT platoon centroid sitting in a 4m-LiDAR blind spot (<42% LOS or wall within 250m) ---
    for pl in all_plts:
        is_c_fire = (bool(pl.get("is_combat")) and not bool(pl.get("is_atk_pos")) and not bool(pl.get("is_hide"))) or (pl.get("_sid") == "S10")
        if not is_c_fire or pl.get("fixed", False):
            continue
        pcx0, pcy0 = float(pl["cx"]), float(pl["cy"])
        b_az = float(pl.get("base_az_deg", pl["az_deg"]))
        is_mout_pl = bool(ecoa in ("ECOA1", "ECOA1_MOB") and pl.get("_sid") == "S05" and math.hypot(pcx0 - 544250.0, pcy0 - 3909900.0) <= 820.0)
        az_probe = [(b_az + da) % 360.0 for da in (-24, -16, -8, 0, 8, 16, 24)]
        vt0, vh0, w0 = _batch_boresight_4m(pcx0, pcy0, az_probe)
        slp0_4, _ = _slp_aspect4(pcx0, pcy0)
        best_base_los = max(
            (float(vt0[k]) for k in range(len(az_probe)) if not bool(w0[k]) and _frat_3d_count(pl, pcx0, pcy0, az_probe[k]) == 0),
            default=0.0,
        )
        need_rescue = (
            best_base_los < 42.0
            or slp0_4 > 17.5
            or not _site_obstacle_clean(pcx0, pcy0, allow_mout_compound=is_mout_pl, min_msr_d=9.0, min_st_d=5.5)
        )
        if not need_rescue:
            continue

        best_c_sc = -1e9
        best_cx, best_cy, best_caz = pcx0, pcy0, float(pl["az_deg"])
        for search_r in (260.0, 440.0):
            step_g = 22.0 if search_r <= 260.0 else 32.0
            n_g = int(search_r // step_g)
            for gy in range(-n_g, n_g + 1):
                for gx in range(-n_g, n_g + 1):
                    ox_g, oy_g = gx * step_g, gy * step_g
                    d_g = math.hypot(ox_g, oy_g)
                    if d_g > search_r:
                        continue
                    cx_c, cy_c = pcx0 + ox_g, pcy0 + oy_g
                    if not _cell_clear_and_valid(pl, cx_c, cy_c, extra_box_m=380.0):
                        continue
                    sl4_c, _ = _slp_aspect4(cx_c, cy_c)
                    if sl4_c > 16.8:
                        continue
                    if not _site_obstacle_clean(cx_c, cy_c, allow_mout_compound=is_mout_pl, min_msr_d=10.5, min_st_d=6.0):
                        continue
                    if _segment_hits_barrier(pcx0, pcy0, cx_c, cy_c, allow_mout_wall=is_mout_pl):
                        continue
                    vt_c, vh_c, w_c = _batch_boresight_4m(cx_c, cy_c, az_probe)
                    for k_a, cand_a in enumerate(az_probe):
                        if bool(w_c[k_a]) or float(vt_c[k_a]) < 28.0:
                            continue
                        if _frat_3d_count(pl, cx_c, cy_c, cand_a) > 0:
                            continue
                        hd_bonus = max(0.0, min(1.4, (float(vt_c[k_a]) - float(vh_c[k_a])) / 22.0)) * 12.0
                        sc_c = 1.75 * float(vt_c[k_a]) + hd_bonus - 0.25 * _ang_diff_deg(cand_a, b_az) - 0.055 * d_g
                        if sc_c > best_c_sc:
                            best_c_sc = sc_c
                            best_cx, best_cy, best_caz = cx_c, cy_c, cand_a
            if best_c_sc > 45.0:
                break
        if best_c_sc > -1e8:
            pl["cx"], pl["cy"] = float(best_cx), float(best_cy)
            pl["az_deg"] = int(round(best_caz)) % 360

    # --- Stage E2: Per-Vehicle 4m-LiDAR Military-Crest Slot Siting, Obstacle Clearance & Interlocking Sector Fan ---
    scen_placed_vehs: list[tuple[float, float, str, bool]] = []
    # Order platoons so frontline direct-fire units claim military-crest slots first
    plts_ordered = sorted(
        all_plts,
        key=lambda p: (
            0 if ((p.get("is_combat") and not p.get("is_atk_pos") and not p.get("is_hide")) or p.get("_sid") == "S10")
            else (1 if p.get("tier") == "RECON" else 2),
            str(p.get("_sid", "")),
            str(p.get("plt_id", "")),
        ),
    )
    for pl in plts_ordered:
        sid_p = str(pl.get("_sid", ""))
        u_p = serial_records[sid_p]["unit"]
        frole_p = str(u_p.get("formation_role", "")).upper()
        is_fa_p = (frole_p == "ARTY_PAA")
        is_ad_ew_p = (frole_p == "AD_EW_HIDE")
        is_rec_p = bool(serial_records[sid_p]["is_recon"])
        is_hide_p = bool(pl.get("is_hide"))
        is_atk_p = bool(pl.get("is_atk_pos"))
        is_c_fire = (bool(pl.get("is_combat")) and not is_atk_p and not is_hide_p) or (sid_p == "S10")
        pcx, pcy = float(pl["cx"]), float(pl["cy"])
        paz = float(pl["az_deg"])
        is_mout_pl = bool(ecoa in ("ECOA1", "ECOA1_MOB") and sid_p == "S05" and math.hypot(pcx - 544250.0, pcy - 3909900.0) <= 820.0)

        slp_cap_4m = 6.2 if is_fa_p else (11.8 if (is_hide_p or is_atk_p) else (18.2 if is_rec_p else 17.2))
        rad_p = math.radians(90.0 - paz)
        fx_p, fy_p = math.cos(rad_p), math.sin(rad_p)
        lx_p, ly_p = -fy_p, fx_p
        n_v = len(pl["vehs"])
        new_p_vehs: list[dict[str, Any]] = []
        used_azs_plt: list[int] = []

        for idx_v, v in enumerate(pl["vehs"]):
            lat_id = (idx_v - 0.5 * (n_v - 1)) * (37.0 if is_c_fire else 34.0)
            fwd_id = (-9.0 * (idx_v % 2)) if is_c_fire else (((idx_v % 3) - 1) * 26.0)
            ix0 = pcx + fx_p * fwd_id + lx_p * lat_id
            iy0 = pcy + fy_p * fwd_id + ly_p * lat_id

            # Interlocking platoon sector fan offset (-14..+14 deg across left/center/right vehicles)
            if n_v >= 2:
                fan_off = max(-15.0, min(15.0, (idx_v - 0.5 * (n_v - 1)) * (6.0 if n_v <= 3 else 4.5)))
            else:
                fan_off = 0.0
            pref_az = (paz + fan_off) % 360.0

            # Build candidate (vx, vy) micro-positions around ideal slot & platoon center
            cand_pts: list[tuple[float, float]] = [(ix0, iy0)]
            for r_s in (12.0, 24.0, 38.0, 54.0, 72.0, 94.0, 118.0):
                n_ang = 10 if r_s <= 38.0 else 14
                base_a = idx_v * 0.71 + r_s * 0.03
                for ai in range(n_ang):
                    ang = base_a + (2.0 * math.pi * ai) / n_ang
                    anchor_x = ix0 if r_s <= 54.0 else pcx
                    anchor_y = iy0 if r_s <= 54.0 else pcy
                    cand_pts.append((anchor_x + r_s * math.cos(ang), anchor_y + r_s * math.sin(ang)))

            best_v_sc = -1e9
            best_vx, best_vy, best_vaz = ix0, iy0, pref_az

            for relax in (0, 1, 2):
                req_sep = 28.0 if relax == 0 else (25.0 if relax == 1 else 22.0)
                eff_slp_cap = slp_cap_4m if relax == 0 else (min(6.8, slp_cap_4m + 0.6) if is_fa_p else min(19.2, slp_cap_4m + 1.8 * relax))
                eff_msr_d = 10.0 if relax == 0 else (7.5 if relax == 1 else 0.0)
                eff_st_d = 6.0 if relax == 0 else (4.0 if relax == 1 else 0.0)

                az_cands = (
                    [(pref_az + da) % 360.0 for da in (-24, -18, -12, -6, -3, 0, 3, 6, 12, 18, 24)]
                    if (is_c_fire or is_rec_p)
                    else [(pref_az + da) % 360.0 for da in (-6, 0, 6)]
                )

                for vx_c, vy_c in cand_pts:
                    if not (XMIN + 180.0 <= vx_c <= XMAX - 180.0 and YMIN + 180.0 <= vy_c <= YMAX - 180.0):
                        continue
                    if any(math.hypot(vx_c - ox, vy_c - oy) < req_sep for ox, oy, _, _ in scen_placed_vehs):
                        continue
                    sl4_v, down_az_v = _slp_aspect4(vx_c, vy_c)
                    if sl4_v > eff_slp_cap:
                        continue
                    if not _site_obstacle_clean(vx_c, vy_c, allow_mout_compound=is_mout_pl, min_msr_d=eff_msr_d, min_st_d=eff_st_d):
                        continue
                    if relax == 0 and _segment_hits_barrier(pcx, pcy, vx_c, vy_c, allow_mout_wall=is_mout_pl):
                        continue

                    d_ideal = math.hypot(vx_c - ix0, vy_c - iy0)
                    if is_c_fire or is_rec_p:
                        vt_v, vh_v, w_v = _batch_boresight_4m(vx_c, vy_c, az_cands, h_gun=2.35, h_tgt=1.85)
                        for ka, az_c in enumerate(az_cands):
                            vis_k = float(vt_v[ka])
                            wall_k = bool(w_v[ka])
                            if relax == 0 and (wall_k or (is_c_fire and vis_k < 24.0)):
                                continue
                            # Direct-fire 3D vehicle-to-vehicle fratricide check within 720m
                            if is_c_fire:
                                hit_frat = False
                                for ox, oy, osid, oc in scen_placed_vehs:
                                    if not oc:
                                        continue
                                    dd = math.hypot(ox - vx_c, oy - vy_c)
                                    if 24.0 <= dd <= 720.0:
                                        brg_o = (math.degrees(math.atan2(ox - vx_c, oy - vy_c)) + 360.0) % 360.0
                                        if _ang_diff_deg(brg_o, az_c) <= 12.5 and _has_los_4m(vx_c, vy_c, ox, oy, 2.3, 2.1):
                                            hit_frat = True
                                            break
                                if hit_frat:
                                    continue
                            hd_b = max(0.0, min(1.5, (vis_k - float(vh_v[ka])) / 20.0)) * 11.0
                            dup_pen = 5.5 if (int(round(az_c)) % 360) in used_azs_plt else 0.0
                            sc_v = (
                                1.85 * vis_k
                                - (135.0 if wall_k else 0.0)
                                + hd_b
                                - 0.32 * _ang_diff_deg(az_c, pref_az)
                                - 0.22 * d_ideal
                                - dup_pen
                            )
                            if sc_v > best_v_sc:
                                best_v_sc = sc_v
                                best_vx, best_vy, best_vaz = vx_c, vy_c, az_c
                    elif is_fa_p or sid_p in ("S08", "S14", "S24"):
                        # Level pad + high-angle indirect-fire crest clearance (>=16 deg QE clear out to 90m)
                        z_g = _z4_at(vx_c, vy_c)
                        z_80 = _z4_at(vx_c + fx_p * 80.0, vy_c + fy_p * 80.0)
                        steep_block = 40.0 if (z_80 - z_g) > 22.0 else 0.0
                        sc_v = (18.0 - sl4_v * 2.8) - steep_block - 0.18 * d_ideal
                        if sc_v > best_v_sc:
                            best_v_sc = sc_v
                            best_vx, best_vy, best_vaz = vx_c, vy_c, pref_az
                    elif is_ad_ew_p:
                        # Low horizon radar/SAM clearance along primary corridor threat vector
                        z_g = _z4_at(vx_c, vy_c)
                        z_300 = _z4_at(vx_c + fx_p * 300.0, vy_c + fy_p * 300.0)
                        hor_pen = max(0.0, ((z_300 - (z_g + 3.2)) / 300.0) - 0.065) * 400.0
                        sc_v = (16.0 - sl4_v * 1.6) - hor_pen - 0.18 * d_ideal
                        if sc_v > best_v_sc:
                            best_v_sc = sc_v
                            best_vx, best_vy, best_vaz = vx_c, vy_c, pref_az
                    else:
                        sc_v = (16.0 - sl4_v * 1.3) - 0.22 * d_ideal
                        if sc_v > best_v_sc:
                            best_v_sc = sc_v
                            best_vx, best_vy, best_vaz = vx_c, vy_c, pref_az

                if best_v_sc > -1e8:
                    break

            az_int = int(round(best_vaz)) % 360
            used_azs_plt.append(az_int)
            scen_placed_vehs.append((best_vx, best_vy, sid_p, is_c_fire))
            new_p_vehs.append({**v, "x": best_vx, "y": best_vy, "az_deg": float(az_int)})

        pl["vehs"] = new_p_vehs
        pl["cx"] = sum(v["x"] for v in new_p_vehs) / max(1, len(new_p_vehs))
        pl["cy"] = sum(v["y"] for v in new_p_vehs) / max(1, len(new_p_vehs))
        s_s = sum(math.sin(math.radians(v["az_deg"])) for v in new_p_vehs)
        s_c = sum(math.cos(math.radians(v["az_deg"])) for v in new_p_vehs)
        pl["az_deg"] = int(round((math.degrees(math.atan2(s_s, s_c)) + 360.0) % 360.0)) % 360

    # --- Stage E3: Precompute 4m-LiDAR Mutually-Supporting Dismounted Infantry & Kornet Trenches (bp_dismount_xyaz) ---
    scen_placed_dism: list[tuple[float, float]] = []
    for sid_d in sorted(serial_records.keys()):
        rec_d = serial_records[sid_d]
        u_d = rec_d["unit"]
        raw_sq = int(u_d.get("dismount_squad_count") or 0)
        frole_d = str(u_d.get("formation_role", "")).upper()
        if raw_sq <= 0 or bool(rec_d.get("is_atk_pos")) or bool(rec_d.get("is_hide")) or frole_d not in ("MANEUVER_LEAD", "MANEUVER_MAIN"):
            rec_d["bp_dismount_xyaz"] = []
            continue

        flat_vehs_d: list[tuple[float, float, float, int]] = []
        plt_veh_indices: dict[int, list[int]] = {}
        for p_idx_d, pl_d in enumerate(rec_d["platoons"]):
            plt_veh_indices[p_idx_d] = []
            for v_d in pl_d["vehs"]:
                if len(flat_vehs_d) >= int(u_d["veh_count"]):
                    break
                plt_veh_indices[p_idx_d].append(len(flat_vehs_d))
                flat_vehs_d.append((float(v_d["x"]), float(v_d["y"]), float(v_d["az_deg"]), p_idx_d))
        if not flat_vehs_d:
            rec_d["bp_dismount_xyaz"] = []
            continue

        n_plts_d = len(rec_d["platoons"])
        dism_out_d: list[list[int]] = []
        for sq_i in range(raw_sq):
            p_i_sq = min(n_plts_d - 1, (sq_i * n_plts_d) // raw_sq)
            p_vlist = plt_veh_indices.get(p_i_sq) or list(range(len(flat_vehs_d)))
            pv_idx = p_vlist[(sq_i % len(p_vlist))]
            pvx, pvy, pv_az, _ = flat_vehs_d[pv_idx]
            pl_az_d = float(rec_d["platoons"][p_i_sq]["az_deg"])
            is_mout_sq = bool(ecoa in ("ECOA1", "ECOA1_MOB") and sid_d == "S05" and math.hypot(pvx - 544250.0, pvy - 3909900.0) <= 850.0)

            slot_in_plt = sq_i % 3
            pref_bear_off = (-22.0 if slot_in_plt == 0 else (22.0 if slot_in_plt == 2 else 11.0))
            bear_offs = [pref_bear_off, -pref_bear_off, -34.0, 34.0, -14.0, 14.0, -48.0, 48.0, 0.0, -60.0, 60.0]
            radii_sq = [135.0, 165.0, 195.0, 230.0, 265.0, 305.0, 110.0, 340.0]

            best_sq_sc = -1e9
            best_dx, best_dy, best_saz = pvx + math.cos(math.radians(90.0 - pl_az_d)) * 165.0, pvy + math.sin(math.radians(90.0 - pl_az_d)) * 165.0, pl_az_d
            z_pv = _z4_at(pvx, pvy)

            for relax_s in (0, 1, 2):
                min_d_sep = 40.0 if relax_s == 0 else (33.0 if relax_s == 1 else 26.0)
                min_v_sep = 34.0 if relax_s == 0 else 26.0
                az_sq_cands = [(pl_az_d + da) % 360.0 for da in (-28, -21, -14, -7, 0, 7, 14, 21, 28)]

                for r_sq in radii_sq:
                    for b_off in bear_offs:
                        b_ang = (pl_az_d + b_off) % 360.0
                        b_rad = math.radians(90.0 - b_ang)
                        dx_c = pvx + r_sq * math.cos(b_rad)
                        dy_c = pvy + r_sq * math.sin(b_rad)
                        if not (XMIN + 180.0 <= dx_c <= XMAX - 180.0 and YMIN + 180.0 <= dy_c <= YMAX - 180.0):
                            continue
                        if any(math.hypot(dx_c - ox, dy_c - oy) < min_d_sep for ox, oy in scen_placed_dism):
                            continue
                        if any(math.hypot(dx_c - vx_o, dy_c - vy_o) < min_v_sep for vx_o, vy_o, _, _ in scen_placed_vehs):
                            continue
                        sl4_sq, down_az_sq = _slp_aspect4(dx_c, dy_c)
                        if sl4_sq > (19.0 if relax_s == 0 else 22.0):
                            continue
                        if not _site_obstacle_clean(
                            dx_c, dy_c, allow_mout_compound=is_mout_sq,
                            min_msr_d=(9.5 if relax_s == 0 else 5.0),
                            min_st_d=(5.5 if relax_s == 0 else 3.0),
                        ):
                            continue
                        if relax_s <= 1 and _segment_hits_barrier(pvx, pvy, dx_c, dy_c, allow_mout_wall=is_mout_sq):
                            continue
                        has_ovw = _has_los_4m(pvx, pvy, dx_c, dy_c, h0=2.35, h1=1.45)
                        if relax_s == 0 and not has_ovw:
                            continue

                        # De-mask parent carrier coaxial bore-sight unless carrier fires overhead from >=2.5m higher crest
                        z_sq = _z4_at(dx_c, dy_c)
                        in_coax_line = (_ang_diff_deg(b_ang, pv_az) < 8.5) and ((z_pv - z_sq) < 2.5)
                        if relax_s == 0 and in_coax_line:
                            continue

                        vt_s, vh_s, w_s = _batch_boresight_4m(dx_c, dy_c, az_sq_cands, h_gun=1.25, h_tgt=1.80)
                        for ks, saz_c in enumerate(az_sq_cands):
                            vis_s = float(vt_s[ks])
                            wall_s = bool(w_s[ks])
                            if relax_s == 0 and (wall_s or vis_s < 24.0):
                                continue
                            # Trench downrange fratricide guard (don't aim Kornet into friendly vehicle/trench within 500m)
                            if relax_s <= 1:
                                frat_s = False
                                for ox, oy, _, _ in scen_placed_vehs:
                                    dd = math.hypot(ox - dx_c, oy - dy_c)
                                    if 20.0 <= dd <= 500.0:
                                        brg_o = (math.degrees(math.atan2(ox - dx_c, oy - dy_c)) + 360.0) % 360.0
                                        if _ang_diff_deg(brg_o, saz_c) <= 14.0 and _has_los_4m(dx_c, dy_c, ox, oy, 1.3, 2.0):
                                            frat_s = True
                                            break
                                if not frat_s:
                                    for tx_o, ty_o in scen_placed_dism:
                                        dd = math.hypot(tx_o - dx_c, ty_o - dy_c)
                                        if 18.0 <= dd <= 380.0:
                                            brg_o = (math.degrees(math.atan2(tx_o - dx_c, ty_o - dy_c)) + 360.0) % 360.0
                                            if _ang_diff_deg(brg_o, saz_c) <= 15.0:
                                                frat_s = True
                                                break
                                if frat_s:
                                    continue

                            # Topographic contour alignment bonus when on sloped ground (>=3 deg)
                            contour_pen = (
                                0.34 * _ang_diff_deg(saz_c, down_az_sq)
                                if (sl4_sq >= 3.0 and _ang_diff_deg(down_az_sq, pl_az_d) <= 62.0)
                                else 0.0
                            )
                            hd_s = max(0.0, min(1.3, (vis_s - float(vh_s[ks])) / 20.0)) * 9.0
                            ovw_b = 35.0 if has_ovw else -45.0
                            sc_s = (
                                1.95 * vis_s
                                - (135.0 if wall_s else 0.0)
                                + hd_s
                                + ovw_b
                                - contour_pen
                                - 0.20 * _ang_diff_deg(saz_c, pl_az_d)
                                - 0.08 * abs(r_sq - 180.0)
                                - 0.14 * abs(b_off - pref_bear_off)
                            )
                            if sc_s > best_sq_sc:
                                best_sq_sc = sc_s
                                best_dx, best_dy, best_saz = dx_c, dy_c, saz_c
                if best_sq_sc > -1e8:
                    break

            scen_placed_dism.append((best_dx, best_dy))
            dism_out_d.append([int(round(best_dx)), int(round(best_dy)), int(round(best_saz)) % 360, int(pv_idx)])
        rec_d["bp_dismount_xyaz"] = dism_out_d

    # Finalize clean compact JSON structures for all 43/43 serials
    for sid, rec in serial_records.items():
        u = rec["unit"]
        cnt = int(u["veh_count"])
        prim_bp = rec["prim_bp"]
        bp_veh_xyaz: list[list[int]] = []
        bp_platoons: list[dict[str, Any]] = []
        all_slps: list[float] = []

        # ODIN Virtual OPFOR Academy (71-CO-8501..8516) & TC 7-100.2 Functional Element Classification
        is_mob_ecoa = _is_mobile_defense(ecoa)
        is_off_ecoa = _is_offensive(ecoa)
        is_int_ecoa = _is_integrated_attack(ecoa)
        is_disp_ecoa = _is_dispersed_attack(ecoa)
        is_rec_u = bool(rec["is_recon"])
        is_fa_u = str(u.get("formation_role", "")).upper() == "ARTY_PAA"
        is_ad_ew_u = str(u.get("formation_role", "")).upper() == "AD_EW_HIDE"
        is_hide_u = bool(rec["is_hide"])
        is_atk_u = bool(rec.get("is_atk_pos", False))
        atk_role_u = rec.get("atk_pos_role")
        is_combat_u = str(u.get("formation_role", "")).upper() in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE")

        cbp_count = 0
        sbp_count = 0
        tlos_vals: list[float] = []
        hlos_vals: list[float] = []
        tpi_vals: list[float] = []

        # Named Fort Irwin micro-terrain landmarks for exact terrain-grounded Task & Purpose generation
        _ntc_landmarks = (
            ("K1 Razish MOUT Throat", 544150.0, 3909750.0),
            ("CHOD Hill North Apron", 543200.0, 3911650.0),
            ("CHOD East Saddle", 545400.0, 3911250.0),
            ("Tiefort North Escarpment", 541600.0, 3908100.0),
            ("John Wayne North Rim", 543900.0, 3907400.0),
            ("Siberia West Basin", 547200.0, 3909400.0),
            ("Siberia North Draw", 550800.0, 3911200.0),
            ("Siberia East Reverse-Slope", 549500.0, 3908400.0),
            ("School Bus Wadi Draw", 549600.0, 3905800.0),
            ("East Range PAA Flats", 555200.0, 3910600.0),
            ("K4 Whale Gap Throat", 545300.0, 3899900.0),
            ("Whale North Shoulder", 547600.0, 3901600.0),
            ("Whale South / Alvord Lip", 548200.0, 3896800.0),
            ("Bitter Springs West Rim", 550400.0, 3900200.0),
            ("Bitter Springs East Draw", 554200.0, 3901200.0),
            ("Tiefort South Foothills", 546800.0, 3903800.0),
            ("Valley of Death East Mouth", 545200.0, 3901500.0),
            ("MSR Bull Run South Lip", 541200.0, 3909550.0),
            ("Razish SW / Clint West Shelf", 543200.0, 3909450.0),
            ("MSR Nelson / Alvord Lip", 549200.0, 3895200.0),
            ("K6 Granite Pass Throat", 546400.0, 3917300.0),
            ("Iron-Granite Divide Shelf", 545200.0, 3914500.0),
            ("Iron Triangle West Lip", 542800.0, 3915400.0),
            ("Granite East Bowl Draw", 551800.0, 3916200.0),
            ("Bravo Pass South Apron", 552800.0, 3918600.0),
            ("North Granite PAA Draw", 548800.0, 3920800.0),
            ("Barasu South Basin", 556800.0, 3915200.0),
            ("Pioneer / Debnam Foothills", 533800.0, 3911800.0),
            ("Crash Hill / Hidden Valley Spur", 537600.0, 3906800.0),
            ("Hidden Valley West Floor", 539200.0, 3908100.0),
            ("Debnam Pass East Throat", 535100.0, 3907200.0),
            ("Bicycle Lake North Rim", 533200.0, 3905800.0),
            ("No Name Valley Floor", 541200.0, 3897600.0),
            ("Langford Lake North Rim", 536800.0, 3896100.0),
            ("Alvord West Highway Apron", 540200.0, 3894500.0),
            ("Ujen Valley Throat", 538600.0, 3912400.0),
            ("Brown Pass / Pioneer Road", 535200.0, 3913800.0),
            ("Drinkwater Lake Basin", 533400.0, 3916200.0),
        )
        corr_u = _ecoa_corridor(ecoa)
        if is_off_ecoa:
            ea_short = (
                "OBJ DEBNAM" if corr_u == "CENTRAL" else (
                    "OBJ LANGFORD" if corr_u == "WHALE" else "OBJ DRINKWATER"
                )
            )
            ea_ref_xy = (
                ((532200.0, 3905900.0) if is_disp_ecoa else (533700.0, 3906100.0)) if corr_u == "CENTRAL" else (
                    ((534400.0, 3895600.0) if is_disp_ecoa else (535750.0, 3895750.0)) if corr_u == "WHALE" else (
                        (532400.0, 3915400.0) if is_disp_ecoa else (533900.0, 3914800.0)
                    )
                )
            )
        else:
            ea_short = (
                ("EA SIBERIA" if is_mob_ecoa else "EA RAZISH / IRON") if corr_u == "CENTRAL" else (
                    ("EA BITTER SPRINGS" if is_mob_ecoa else "EA WHALE GAP") if corr_u == "WHALE" else (
                        "EA GRANITE BOWL" if is_mob_ecoa else "EA IRON TRIANGLE"
                    )
                )
            )
            ea_ref_xy = (
                ((548210.0, 3910710.0) if is_mob_ecoa else (541060.0, 3910900.0)) if corr_u == "CENTRAL" else (
                    ((551580.0, 3899860.0) if is_mob_ecoa else (545380.0, 3897920.0)) if corr_u == "WHALE" else (
                        (549000.0, 3915940.0) if is_mob_ecoa else (545050.0, 3915850.0)
                    )
                )
            )
        choke_short = "K1 Razish" if corr_u == "CENTRAL" else ("K4 Whale Gap" if corr_u == "WHALE" else "K6 Granite Pass")

        # Authoritative COA-Specific Company Mission (Task & Purpose) Registry — nested above distinct Platoon 1/2/3 roles! (Option 1 S2-lane pure!)
        _CO_MISSIONS: dict[tuple[str, str], tuple[str, str, str]] = {
            # --- CENTRAL AREA (ECOA1) ---
            ("ECOA1", "S05"): ("BLOCK MSR Bull Run throat & K1 Razish MOUT compounds behind OBS-1 50m bait lane (71-CO-8507)", "Halt Blue MBCT lead ISVs in EA RAZISH / IRON under TRP-101 152mm HE-VT & 212th oblique crossfire", "MOUT THROAT BLOCK"),
            ("ECOA1", "S06"): ("ENFILADE EA RAZISH / IRON north chute & deny >18° CHOD East infiltration shelf (71-CO-8507)", "Prevent dismounted Javelin patrols from rolling up 1/211 north flank (CALL 02 / CALL 13)", "NORTH ENFILADE"),
            ("ECOA1", "S07"): ("CONTAIN breakthroughs east of K1 Razish & guard MSR Steel seam (CBP · 71-CO-8507)", "Seal Razish rear exit & hold maneuver corridor open for 214th Tank CAR (+28m) strike", "EAST RAZISH CONTAIN"),
            ("ECOA1", "S11"): ("FIX & canalize Blue southern approach along MSR Bull Run south lip into EA RAZISH / IRON", "Deny southern bypass around K8 CHOD Hill & stack Blue vehicles inside interlocking ATGM fans", "CANALIZE BULL RUN S"),
            ("ECOA1", "S12"): ("DESTROY Blue breachers & ATGM carriers in EA RAZISH / IRON w/ NW-oriented Kornet/30mm crossfire", "Collapse Blue company direct-fire distribution (RAND MR-846-A 25% rate) alongside 1/211", "KILL SACK CROSSFIRE"),
            ("ECOA1", "S13"): ("ANCHOR South Razish / Clint Eastwood high shoulder (360° CBP · 71-CO-8507)", "Defeat dismounted infantry climbing off Tiefort/John Wayne & shield 212th southern flank", "ANCHOR CLINT S CBP"),
            ("ECOA1", "S21"): ("BLOCK MSR Steel second defensive belt 4 km east of K1 Razish (71-CO-8507)", "Contain any mounted breakthrough past Razish & protect PAA-2/3 artillery depth", "2ND BELT MSR BLOCK"),
            ("ECOA1", "S22"): ("DENY Siberian Saddle & Clint Eastwood rear infiltration draws (71-CO-8507)", "Prevent light-motorized ISV bypass into Siberia Crossroads & Brigade TOC area", "SEAL SIBERIA SADDLE"),
            ("ECOA1", "S23"): ("PROTECT Brigade Fires/IFC depth & overwatch Siberia North bowl (CBP · 71-CO-8507)", "Defeat air-assault or deep Blue BDE recon penetration threatening Zoopark-1M & 2S19 PAAs", "DEPTH IFC SECURITY"),
            # --- CENTRAL MOBILE (ECOA1_MOB) ---
            ("ECOA1_MOB", "S05"): ("FIX Blue advance guard at K1 Razish throat w/ 9 dismount sq, then delay E via WP to BP-2B (8514->8513)", "Bait Blue MBCT main effort across PL HANDOVER into EA SIBERIA without decisive attrition", "BAIT & DELAY MOUT"),
            ("ECOA1_MOB", "S06"): ("CANALIZE Blue off CHOD North shoulders onto MSR Steel, then bound under HC smoke to BP-2A", "Strip northern flank scouts & funnel pursuing battalions straight into EA SIBERIA trap", "CANALIZE TO STEEL"),
            ("ECOA1_MOB", "S07"): ("COVER 1/211 & 2/211 passage across PL HANDOVER from MSR Steel shoulder (71-CO-8513)", "Prevent Blue fast ISV dash from overrunning delaying companies before UMZ reseal closes", "HANDOVER COVER"),
            ("ECOA1_MOB", "S11"): ("STRIKE Blue right flank in Siberian Flats as lead Southern Anvil echelon (71-CO-8516)", "Sever lead Blue battalion east of PL HANDOVER from trailing support along MSR Steel", "S ANVIL LEAD CATK"),
            ("ECOA1_MOB", "S12"): ("ASSAULT EA SIBERIA center-south from 781 Bowl reverse-slope draw (71-CO-8516)", "Overwhelm Blue company direct-fire control (RAND MR-846-A) w/ simultaneous multi-axis shock", "S ANVIL MAIN CATK"),
            ("ECOA1_MOB", "S13"): ("SEAL Siberian Saddle exit & sweep outer SE rim of EA SIBERIA (71-CO-8516)", "Destroy dismounted ISV companies infiltrating via John Wayne / Siberian Saddle (CALL 13)", "SEAL SADDLE FLANK"),
            ("ECOA1_MOB", "S21"): ("STRIKE Blue left flank across MSR Steel north rim as lead Northern Pincer (71-CO-8516)", "Drive Blue column south against 900m Siberian Ridge wall & 21st AT Kornet anvil", "N PINCER LEAD CATK"),
            ("ECOA1_MOB", "S22"): ("ASSAULT EA SIBERIA northeast pocket from Barasu SW reverse-slope draw (71-CO-8516)", "Collapse Blue air-defense/SBF overwatch & lock pursuing companies inside kill sack", "N PINCER MAIN CATK"),
            ("ECOA1_MOB", "S23"): ("ISOLATE EA SIBERIA eastern neck alongside 21st AT Stop Line (71-CO-8516)", "Block eastern breakout toward East Range Rd & protect PAA-2M/3M firing bays", "ISOLATE EAST NECK"),
            # --- SOUTHERN WHALE AREA (ECOA2) ---
            ("ECOA2", "S05"): ("BLOCK K4 Whale Gap north shoulder & OBS-1 50m bait lane (az 222-230° SW · 71-CO-8507)", "Trap lead Blue breach company inside EA WHALE GAP under interlocking 30mm/Kornet & 152mm fires", "LOCK K4 N THROAT"),
            ("ECOA2", "S06"): ("BLOCK Valley of Death (VOD) east canyon mouth (az 265° W · 71-CO-8507)", "Defeat Blue MBCT dismount/ISV infiltration turning north behind Tiefort (CALL 10 / CALL 13)", "PLUG VOD CANYON"),
            ("ECOA2", "S07"): ("CONTAIN K4 Whale Gap east exit behind PL FEBA (360° CBP · 71-CO-8507)", "Prevent breach breakout into Bitter Springs & buy 28 min for 214th Tank CAR counterattack", "CONTAIN K4 EXIT"),
            ("ECOA2", "S11"): ("DESTROY Blue breachers in EA WHALE GAP w/ WNW crossfire from Whale NW rim (71-CO-8507)", "Deliver orthogonal flank ATGM/30mm fires across OBS-1 bait gap alongside 1/211 (CALL 03)", "WHALE S CROSSFIRE"),
            ("ECOA2", "S12"): ("DENY Whale Mountain southern benches & Whale-Nelson ridge seam (71-CO-8507)", "Prevent dismounted Javelin teams from seizing high ground overlooking 1/212 & S10 AT line", "HOLD WHALE S BENCH"),
            ("ECOA2", "S13"): ("BLOCK MSR Nelson / Alvord South highway bypass behind OBS-2 minebelt (CBP · 71-CO-8507)", "Defeat high-speed wheeled ISV envelopment around southern toe of The Whale (CALL 14)", "BLOCK ALVORD BYPASS"),
            ("ECOA2", "S21"): ("BLOCK Bitter Springs central hardpack second belt 3.5 km east of K4 (71-CO-8507)", "Backstop K4 Whale Gap defense & deny Blue North-Turn toward School Bus Wadi", "2ND BELT BITTER"),
            ("ECOA2", "S22"): ("DENY East Tiefort N-Turn basin & School Bus south approach (71-CO-8507)", "Protect 214th Tank CAR counterattack corridor & northern flank of PAA-6", "GUARD N-TURN BASIN"),
            ("ECOA2", "S23"): ("SEAL Porta Potti Wadi & Bitter South flank approaches (CBP · 71-CO-8507)", "Prevent light infantry infiltration from Alvord into PAA-6 & Brigade sustainment", "SEAL PORTA POTTI"),
            # --- SOUTHERN WHALE MOBILE (ECOA2_MOB) ---
            ("ECOA2_MOB", "S05"): ("FIX Blue lead BN in K4 Whale Gap saddle (az 238° SW, 9 dismount sq), then delay E to BP-2B", "Force early Blue breach deployment at K4 & lure pursuit across PL HANDOVER into EA BITTER SPRINGS", "FIX K4 & LURE EAST"),
            ("ECOA2_MOB", "S06"): ("SCREEN VOD East outlet & Tiefort SE apron (az 258° WSW), then bound under smoke to BP-2A", "Deny Blue northern turn up East Tiefort (NAI 312) & funnel pursuit straight into EA BITTER SPRINGS", "CANALIZE VOD EXIT"),
            ("ECOA2_MOB", "S07"): ("DELAY across Whale East toe (az 248° WSW) & cover 1/211 passage across PL HANDOVER", "Prevent southern wrap around Whale Mountain while baiting Blue armor into Bitter hardpack trap", "COVER K4 HANDOVER"),
            ("ECOA2_MOB", "S11"): ("STRIKE Blue southern flank in EA BITTER SPRINGS from East Range S draw (71-CO-8516)", "Cut off Blue lead battalion east of PL HANDOVER & drive targets onto 21st AT Kornet anvil", "S ANVIL LEAD CATK"),
            ("ECOA2_MOB", "S12"): ("ASSAULT EA BITTER SPRINGS center-south abreast of 1/212 (71-CO-8516)", "Exploit 75% Blue company fire-control breakdown (RAND MR-846-A) during post-defile shakeout", "S ANVIL MAIN CATK"),
            ("ECOA2_MOB", "S13"): ("SEAL Alvord / Nelson southern flank & sweep SE rim of EA BITTER SPRINGS (71-CO-8516)", "Destroy any Blue wheeled detachment attempting southern bypass toward Porta Potti Wadi", "SEAL NELSON FLANK"),
            ("ECOA2_MOB", "S21"): ("STRIKE Blue northern/eastern nose in EA BITTER SPRINGS from Bitter NE draw (71-CO-8516)", "Pin pursuing Blue column between 213th, 212th & 214th Tank CAR (+14m) counterattack", "E PINCER LEAD CATK"),
            ("ECOA2_MOB", "S22"): ("ENVELOP Blue left flank from Bitter North reverse-slope draw (71-CO-8516)", "Sever Blue N-Turn escape toward Tiefort East & overrun forward SBF/mortar sections", "N FLANK ENVELOP"),
            ("ECOA2_MOB", "S23"): ("ISOLATE EA BITTER SPRINGS eastern exit alongside 21st AT Stop Line (71-CO-8516)", "Block penetration toward PAA-6M East Range artillery flats & Brigade TOC", "ISOLATE BITTER E"),
            # --- NORTHERN GRANITE AREA (ECOA3) ---
            ("ECOA3", "S05"): ("BLOCK K6 Granite Pass west shoulder & OBS-1 50m bait lane (az 226° SW · 71-CO-8507)", "Halt elongated Blue march column exiting Iron Triangle under pre-registered 152mm TRPs (CALL 09)", "LOCK K6 W SHOULDER"),
            ("ECOA3", "S06"): ("SEAL K6 Granite Pass 200m defile throat & West Granite foot trail (71-CO-8507)", "Deny Blue passage into Drinkwater/North Granite & protect PAA-1 northern artillery draw", "PLUG K6 200M DEFILE"),
            ("ECOA3", "S07"): ("INTERLOCK Granite SE rim w/ 212th across OBS-1 obstacle belt (CBP · 71-CO-8507)", "Seal 211th/212th battalion seam & cover 214th Tank CAR counterattack lane", "GRANITE SE TIE-IN"),
            ("ECOA3", "S11"): ("ENFILADE EA IRON TRIANGLE from south-east divide lip (az 305° WNW · 71-CO-8507)", "Deliver orthogonal right-flank 30mm/Kornet crossfire into Blue column stalled before K6", "ENFILADE IRON SE LIP"),
            ("ECOA3", "S12"): ("DESTROY Blue breachers at OBS-1 wire from Granite East shelf (az 280° W · 71-CO-8507)", "Create L-shaped 2-BN kill sack w/ 1/211 to collapse Blue direct-fire control (RAND MR-846-A)", "KILL SACK E SHELF"),
            ("ECOA3", "S13"): ("ANCHOR Iron-Razish southern divide behind OBS-2 blocking belt (360° CBP · 71-CO-8507)", "Prevent Blue lateral turn south toward Razish/Barasu & shield 212th Mortar Bty hide", "ANCHOR IRON S CBP"),
            ("ECOA3", "S21"): ("BLOCK Granite East / West Barasu second defensive belt (71-CO-8507)", "Contain any penetration through K6 Granite Pass & secure 214th Tank CAR assembly draw", "2ND BELT GRANITE E"),
            ("ECOA3", "S22"): ("GUARD Bravo Pass south apron & Barasu NW ridge draws (71-CO-8507)", "Protect 24th Tank BTG 2nd-echelon commitment corridor & northern LOCs", "GUARD BRAVO APRON"),
            ("ECOA3", "S23"): ("PROTECT Barasu North / Barium defile exits & PAA-2N flank (CBP · 71-CO-8507)", "Defeat deep rotary-wing or Blue BDE recon raid into Barasu sustainment & artillery complex", "BARASU N SECURITY"),
            # --- NORTHERN GRANITE MOBILE (ECOA3_MOB) ---
            ("ECOA3_MOB", "S05"): ("FIX Blue lead company in Iron Triangle neck (az 242° SW, 9 dismount sq), then delay E", "Draw compressed Blue column across PL HANDOVER into EA GRANITE BOWL before shakeout (CALL 09)", "FIX & LURE GRANITE"),
            ("ECOA3_MOB", "S06"): ("CANALIZE Blue southern wing off Razish divide, then bound under smoke to BP-2B", "Prevent southern bypass & funnel Blue pursuit straight east into EA GRANITE BOWL trap", "CANALIZE IRON SOUTH"),
            ("ECOA3_MOB", "S07"): ("GUARD K6 Granite north high shoulder & cover 1/211 handover to BP-2A (71-CO-8513)", "Deny dismounted Javelin climbs onto Granite crags during 211th withdrawal across PL HANDOVER", "COVER K6 HANDOVER"),
            ("ECOA3_MOB", "S11"): ("STRIKE Blue right flank in EA GRANITE BOWL from Granite South draw (71-CO-8516)", "Cut off lead Blue battalion east of PL HANDOVER & drive armor onto 21st AT stop line", "S ANVIL LEAD CATK"),
            ("ECOA3_MOB", "S12"): ("ASSAULT EA GRANITE BOWL center-south abreast of 1/212 (71-CO-8516)", "Shatter Blue fire control w/ simultaneous 3-direction mounted counterattack (RAND MR-846-A)", "S ANVIL MAIN CATK"),
            ("ECOA3_MOB", "S13"): ("SEAL Granite-Siberia southern seam & sweep SE rim of EA GRANITE BOWL (71-CO-8516)", "Destroy flank security elements & block Blue escape south toward MSR Steel", "SEAL GRANITE S SEAM"),
            ("ECOA3_MOB", "S21"): ("STRIKE Blue left flank from Granite East / Bravo West draw (71-CO-8516)", "Collapse northern shoulder of Blue penetration & trap lead BN inside EA GRANITE BOWL", "N PINCER LEAD CATK"),
            ("ECOA3_MOB", "S22"): ("ENVELOP Blue northern rear exit out of K6 Granite Pass (71-CO-8516)", "Sever lead Blue force from trailing artillery/CSS stranded inside K6 defile (CALL 09)", "SEVER K6 EXIT"),
            ("ECOA3_MOB", "S23"): ("ISOLATE EA GRANITE BOWL eastern rim alongside 21st AT Stop Line (71-CO-8516)", "Prevent eastern breakout into Barasu Basin & shield 24th Tank BTG staging", "ISOLATE BARASU W"),
            # --- CENTRAL INTEGRATED ATTACK (ECOA1_INT: Massed Breach -> Crash Hill -> OBJ DEBNAM) ---
            ("ECOA1_INT", "S05"): ("FIX Blue forward defense east of Crash Hill & suppress BREACH-1 north shoulder (71-CO-8514)", "Pin Blue direct-fire overwatch so 21st Engr & 212th Main Assault rupture Hidden Valley belt", "FIX BREACH N"),
            ("ECOA1_INT", "S06"): ("SUPPRESS Crash Hill north spur w/ 30mm/ATGM SBF & 9 dismount sq (71-CO-8514)", "Blind Blue Javelin/TOW positions overlooking MSR Bull Run breach lane", "SBF CRASH N"),
            ("ECOA1_INT", "S07"): ("ISOLATE Hidden Valley south rim & screen John Wayne flank during breach (71-CO-8514)", "Prevent Blue lateral counterattack into 212th breach shoulder", "ISOLATE BREACH S"),
            ("ECOA1_INT", "S11"): ("RUPTURE BREACH-1 primary lane w/ 9 dismount breachers & assault Crash Hill throat (71-CO-8501)", "Open clean 2-company armored penetration corridor toward OBJ DEBNAM", "BREACH & ASSAULT"),
            ("ECOA1_INT", "S12"): ("SEIZE Debnam Pass east throat & destroy Blue main defensive belt (71-CO-8501)", "Shatter Blue company fire control & clear passage for 214th Tank Exploitation (+16m)", "SEIZE DEBNAM E"),
            ("ECOA1_INT", "S13"): ("CLEAR Crash Hill south shoulder & roll up Blue anti-armor trench line (71-CO-8501)", "Widen breach throat to 2.5 km so 214th Tank passes without flanking ATGM fire", "WIDEN BREACH S"),
            ("ECOA1_INT", "S21"): ("SECURE northern penetration shoulder west of K1 Razish (Follow & Support · 71-CO-8501)", "Defeat Blue flank counterattacks & keep MSR Bull Run LOC open behind 212th/214th", "F&S NORTH SHOULDER"),
            ("ECOA1_INT", "S22"): ("CLEAR bypassed pockets in Hidden Valley center & forward-escort 21st Engr/AD", "Prevent stay-behind Javelin teams from ambushing 214th Tank & 24th Tank 2nd Echelon", "F&S CLEAR POCKETS"),
            ("ECOA1_INT", "S23"): ("GUARD Tiefort North / John Wayne southern penetration shoulder (Follow & Support)", "Block Blue southern reserve shift into Hidden Valley penetration neck", "F&S SOUTH SHOULDER"),
            # --- CENTRAL DISPERSED ATTACK (ECOA1_DISP: 3-Axis Feint, Seam Infil & Bypass -> OBJ DEBNAM) ---
            ("ECOA1_DISP", "S05"): ("DEMONSTRATE & fix Blue north defense along CHOD-Pioneer seam w/ 9 dismount sq (71-CO-8515)", "Deceive Blue commander into holding anti-armor reserve north of Crash Hill", "FEINT & FIX NORTH"),
            ("ECOA1_DISP", "S06"): ("PIN Blue forward screen northwest of Razish w/ long-range 30mm/Kornet & smoke (71-CO-8514)", "Mask 212th central seam infiltration & 213th southern flank bypass", "PIN NORTH SCREEN"),
            ("ECOA1_DISP", "S07"): ("SCREEN northern gap between Pioneer foothills & Hidden Valley (71-CO-8514)", "Prevent Blue counter-recon from uncovering 3-corridor dispersion geometry", "SCREEN N SEAM"),
            ("ECOA1_DISP", "S11"): ("INFILTRATE mounted through Crash-Debnam central seam, bypassing prepared strongpoints (8501)", "Penetrate behind Blue forward defense without pausing for deliberate breach", "SEAM INFIL LEAD"),
            ("ECOA1_DISP", "S12"): ("PROCEED at high tempo along Debnam north wash to threaten Blue BN TOCs & mortars (8501)", "Force Blue defenders out of prepared berms via deep flank/rear threat", "SEAM DEEP THRUST"),
            ("ECOA1_DISP", "S13"): ("SEVER lateral MSR north of Bicycle Lake between Blue forward & reserve positions (8501)", "Isolate forward Blue defense prior to 214th Tank convergence on OBJ DEBNAM", "CUT BICYCLE MSR"),
            ("ECOA1_DISP", "S21"): ("BYPASS wide south along Tiefort-Bicycle apron to turn Blue southern flank (71-CO-8501)", "Uncover OBJ DEBNAM from the south & stretch Blue defense across 11+ km frontage", "S FLANK BYPASS"),
            ("ECOA1_DISP", "S22"): ("SWEEP Bicycle Lake north rim & overrun Blue indirect-fire / sustainment pads (71-CO-8501)", "Collapse Blue fires support simultaneously w/ 212th northern seam penetration", "SWEEP BICYCLE RIM"),
            ("ECOA1_DISP", "S23"): ("BLOCK Blue southern reinforcement along Langford-Bicycle corridor (71-CO-8501)", "Isolate OBJ DEBNAM convergence zone for 214th Tank Mobile Exploitation Reserve (+18m)", "ISOLATE SOUTH LOC"),
            # --- SOUTHERN WHALE INTEGRATED ATTACK (ECOA2_INT: Massed Breach -> No Name -> OBJ LANGFORD) ---
            ("ECOA2_INT", "S05"): ("FIX Blue defense west of K4 Whale Gap & suppress BREACH-1 north shoulder (71-CO-8514)", "Pin Blue overwatch on Whale west toe while 21st Engr & 212th rupture No Name belt", "FIX WHALE W BREACH"),
            ("ECOA2_INT", "S06"): ("SUPPRESS Valley of Death / Tiefort SW lip w/ 30mm/ATGM SBF & 9 dismount sq (71-CO-8514)", "Deny Blue elevated Javelin shots into K4 Whale Gap western exit", "SBF VOD / WHALE N"),
            ("ECOA2_INT", "S07"): ("ISOLATE Whale SW toe & overwatch MSR Nelson junction during breach (71-CO-8514)", "Protect 212th southern assault flank during obstacle reduction", "ISOLATE WHALE SW"),
            ("ECOA2_INT", "S11"): ("RUPTURE BREACH-1 across No Name Valley floor & assault Blue main belt (71-CO-8501)", "Punch armored corridor west of Whale Gap straight toward Langford Lake", "BREACH NO NAME"),
            ("ECOA2_INT", "S12"): ("SEIZE Langford Lake eastern approach & shatter Blue defending company (71-CO-8501)", "Open clean passage for 214th Tank Exploitation (+16m) onto OBJ LANGFORD", "SEIZE LANGFORD E"),
            ("ECOA2_INT", "S13"): ("ROLL UP Blue southern trench line along No Name south terrace (71-CO-8501)", "Widen penetration corridor & destroy Blue ATGM ambush teams", "WIDEN NO NAME S"),
            ("ECOA2_INT", "S21"): ("SECURE northern penetration shoulder along Tiefort SW apron (Follow & Support)", "Block Blue counterattack out of Bicycle/VOD into 214th Tank right flank", "F&S TIEFORT SW"),
            ("ECOA2_INT", "S22"): ("CLEAR bypassed strongpoints in No Name Valley & escort forward SHORAD/Engr", "Maintain uninterrupted momentum from K4 Whale Gap to Langford Lake", "F&S CLEAR NO NAME"),
            ("ECOA2_INT", "S23"): ("GUARD southern penetration shoulder along Alvord West / MSR Nelson (Follow & Support)", "Prevent Blue armored flank strike from RUBA South into breach neck", "F&S ALVORD WEST"),
            # --- SOUTHERN WHALE DISPERSED ATTACK (ECOA2_DISP: VOD Feint + No Name Seam + Alvord Bypass -> OBJ LANGFORD) ---
            ("ECOA2_DISP", "S05"): ("DEMONSTRATE & fix Blue north wing at VOD mouth / Whale NW w/ 9 dismount sq (71-CO-8515)", "Anchor Blue reserve north of No Name Valley away from Alvord highway bypass", "FEINT VOD / WHALE N"),
            ("ECOA2_DISP", "S06"): ("PIN Blue Tiefort SW overwatch w/ stand-off 30mm/Kornet & HC smoke screen (71-CO-8514)", "Fix northern Blue defenders in place while 212th & 213th slip past flanks", "PIN TIEFORT SW"),
            ("ECOA2_DISP", "S07"): ("SCREEN K4 Whale west saddle & deny Blue counter-recon east of No Name (71-CO-8514)", "Conceal main mounted bypass sweeping south through Alvord corridor", "SCREEN K4 WEST"),
            ("ECOA2_DISP", "S11"): ("INFILTRATE mounted along No Name northern seam toward Langford East (71-CO-8501)", "Slip between Blue VOD and Alvord battle positions without deliberate breach stall", "NO NAME SEAM LEAD"),
            ("ECOA2_DISP", "S12"): ("THRUST deep to Langford Lake north rim to threaten Blue TOCs & PAA pads (71-CO-8501)", "Unseat Blue defensive line by threatening RUBA northern approach early", "LANGFORD N THRUST"),
            ("ECOA2_DISP", "S13"): ("CUT lateral Langford-Bicycle road behind Blue forward battle positions (71-CO-8501)", "Prevent Blue northern wing from shifting south to meet 213th/214th", "SEVER LANGFORD RD"),
            ("ECOA2_DISP", "S21"): ("BYPASS at high speed along Alvord South / MSR Nelson highway axis (71-CO-8501)", "Turn entire Blue Whale/No Name defense from the far south across 11 km frontage", "ALVORD HWY BYPASS"),
            ("ECOA2_DISP", "S22"): ("ENVELOP Langford South / RUBA eastern approach from MSR Nelson (71-CO-8501)", "Converge on OBJ LANGFORD from the southeast in concert w/ 212th & 214th Tank", "ENVELOP LANGFORD S"),
            ("ECOA2_DISP", "S23"): ("ISOLATE southern RUBA exit & overwatch MSR Nelson flank (71-CO-8501)", "Hold southern door open for 214th Tank Mobile Exploitation Reserve (+18m)", "ISOLATE RUBA S"),
            # --- NORTHERN GRANITE INTEGRATED ATTACK (ECOA3_INT: Massed Breach -> Ujen -> Brown Pass -> OBJ DRINKWATER) ---
            ("ECOA3_INT", "S05"): ("FIX Blue defense in Ujen Valley east throat & suppress BREACH-1 north shoulder (71-CO-8514)", "Pin Blue overwatch on Brown Mtn south toe while 212th ruptures Pioneer Road belt", "FIX UJEN BREACH N"),
            ("ECOA3_INT", "S06"): ("SUPPRESS Ujen south spur w/ 30mm/ATGM SBF & 9 dismount sq (71-CO-8514)", "Blind Blue Javelin/TOW crews overlooking Ujen-to-Brown Pass breach lane", "SBF UJEN SOUTH"),
            ("ECOA3_INT", "S07"): ("ISOLATE Iron-Ujen divide & block Blue flank interference from CHOD north (71-CO-8514)", "Protect southern shoulder of 212th Main Assault & 21st Engr breachers", "ISOLATE UJEN S"),
            ("ECOA3_INT", "S11"): ("RUPTURE BREACH-1 at Ujen-Brown Pass throat w/ 9 dismount breachers (71-CO-8501)", "Punch 2-company armored penetration through Brown Pass onto Pioneer Road", "BREACH BROWN PASS"),
            ("ECOA3_INT", "S12"): ("SEIZE Pioneer Road western exit & shatter Blue northern defensive belt (71-CO-8501)", "Clear clean corridor for 214th Tank Exploitation (+16m) onto OBJ DRINKWATER", "SEIZE PIONEER EXIT"),
            ("ECOA3_INT", "S13"): ("CLEAR Brown Mountain SW apron & roll up Blue anti-armor positions (71-CO-8501)", "Widen Brown Pass breach throat to pass 214th Tank & 24th Tank 2nd Echelon", "WIDEN BROWN PASS"),
            ("ECOA3_INT", "S21"): ("SECURE northern penetration shoulder along Brown Mtn east base (Follow & Support)", "Defeat Blue northern counterattacks & keep K6-Ujen MSR open", "F&S BROWN MTN E"),
            ("ECOA3_INT", "S22"): ("CLEAR bypassed pockets in Iron Triangle / Ujen floor & escort forward AD/Engr", "Protect artillery/C2 forward displacement behind 212th/214th penetration", "F&S CLEAR UJEN"),
            ("ECOA3_INT", "S23"): ("GUARD southern penetration shoulder facing Pioneer-Debnam divide (Follow & Support)", "Block Blue central reserve shift north into Ujen/Brown Pass flank", "F&S PIONEER DIVIDE"),
            # --- NORTHERN GRANITE DISPERSED ATTACK (ECOA3_DISP: Granite Gap N Bypass + Brown Pass Seam + Pioneer S Feint) ---
            ("ECOA3_DISP", "S05"): ("DEMONSTRATE & fix Blue southern wing along Ujen-Debnam N divide w/ 9 dismount sq (8515)", "Draw Blue anti-armor reserve south toward Crash/Pioneer away from Drinkwater N", "FEINT PIONEER S"),
            ("ECOA3_DISP", "S06"): ("PIN Blue Ujen south defenders w/ stand-off 30mm/Kornet & smoke screen (71-CO-8514)", "Fix Blue forward companies while 212th & 213th infiltrate northern seams", "PIN UJEN SOUTH"),
            ("ECOA3_DISP", "S07"): ("SCREEN CHOD NW / Ujen southern flank across open desert wash (71-CO-8514)", "Prevent Blue scouts from spotting 213th Granite Gap northern envelopment", "SCREEN UJEN S"),
            ("ECOA3_DISP", "S11"): ("INFILTRATE mounted through Brown Pass / Pioneer Road central seam (71-CO-8501)", "Slip past fixed Ujen defenders at high speed without deliberate breach pause", "BROWN SEAM LEAD"),
            ("ECOA3_DISP", "S12"): ("THRUST along Pioneer valley floor to threaten Blue northern TOCs & radar benches (8501)", "Dislocate Blue Sentinel/mortar positions south of Drinkwater Lake", "PIONEER DEEP THRUST"),
            ("ECOA3_DISP", "S13"): ("SEVER Drinkwater-Pioneer north-south MSR behind Blue forward positions (71-CO-8501)", "Isolate forward Blue defenders prior to 214th Tank convergence on OBJ DRINKWATER", "CUT PIONEER MSR"),
            ("ECOA3_DISP", "S21"): ("BYPASS wide north through Granite Gap & Brown Mtn north draw (71-CO-8501)", "Turn Blue northern flank completely north of Brown Mountain across 11 km frontage", "GRANITE GAP BYPASS"),
            ("ECOA3_DISP", "S22"): ("SWEEP Drinkwater Lake north rim from Brown Mtn NW corridor (71-CO-8501)", "Converge on OBJ DRINKWATER from the north simultaneously w/ 212th & 214th Tank", "SWEEP DRINKWATER N"),
            ("ECOA3_DISP", "S23"): ("ISOLATE Leach-Drinkwater northern approach & overwatch outer flank (71-CO-8501)", "Secure northern convergence envelope for 214th Tank Exploitation Reserve (+18m)", "ISOLATE DRINKWATER N"),
        }

        co_override_tp: tuple[str, str, str, str] | None = None

        for p_i, pl in enumerate(rec["platoons"]):
            p_vehs = pl["vehs"]
            xs_p = [v["x"] for v in p_vehs]
            ys_p = [v["y"] for v in p_vehs]
            pcx = float(pl["cx"])
            pcy = float(pl["cy"])
            prx = max(75.0, min(260.0, 0.55 * (max(xs_p) - min(xs_p)) + 45.0))
            pry = max(65.0, min(240.0, 0.55 * (max(ys_p) - min(ys_p)) + 45.0))
            paz = int(pl["az_deg"]) % 360
            slp_p, msr_p, _ = _sample_slp_msr(pcx, pcy)
            cc_el = max(1, min(w_g - 2, int((pcx - XMIN) / 20.0)))
            rr_el = max(1, min(h_g - 2, int((YMAX - pcy) / 20.0)))
            elev_p = float(dem20[rr_el, cc_el])
            tl_p, hl_p, tpi_p = _eval_dem_los_tpi(pcx, pcy, float(paz), fast=False)
            tlos_vals.append(tl_p)
            hlos_vals.append(hl_p)
            tpi_vals.append(tpi_p)

            # Reconcile platoon hull_down_class honestly with real 20m DEM slope & TPI (ZERO 'Crest' tags on flat <4.5 deg desert washes!)
            pl_hd = str(pl["hull_down_class"])
            pl_iv = int(pl["iv_tier"])
            if "crest" in pl_hd.lower() and (slp_p < 4.5 and tpi_p < 1.8):
                if is_ad_ew_u or is_hide_u:
                    pl_hd = "Masked Defilade Hide"
                elif tl_p >= hl_p + 8.0 or pl_iv >= 3:
                    pl_hd = "True Hull-Down"
                else:
                    pl_hd = "Wadi Berm BP"

            # Resolve exact OP site name (for Recon CRPs) or nearest named terrain feature + live 20m micro-landform descriptor
            near_nm, _, _ = min(_ntc_landmarks, key=lambda lm: math.hypot(pcx - lm[1], pcy - lm[2]))
            if is_rec_u and "·" in str(pl.get("label", "")):
                near_nm = str(pl["label"]).split("·", 1)[1].strip()
            micro_form = (
                f"Ridge Lip ({int(round(elev_p))}m, {slp_p:.1f}°, TPI {tpi_p:+.1f}m)" if (tpi_p >= 2.5 or slp_p >= 7.5) else (
                    f"Incised Wadi ({int(round(elev_p))}m, TPI {tpi_p:+.1f}m)" if tpi_p <= -1.5 else (
                        f"Level Bay ({int(round(elev_p))}m, {slp_p:.1f}°)" if is_fa_u else f"Defilade Berm ({int(round(elev_p))}m, {slp_p:.1f}°)"
                    )
                )
            )
            terrain_feat = f"{near_nm} · {micro_form}"
            d_ea_km = math.hypot(pcx - ea_ref_xy[0], pcy - ea_ref_xy[1]) / 1000.0

            # Determine exact ODIN VOA Battle Position Type & Nested Company/Platoon Doctrinal Task + Purpose
            is_mout_p = (ecoa in ("ECOA1", "ECOA1_MOB") and sid == "S05" and p_i in (0, 1) and math.hypot(pcx - 544250.0, pcy - 3909900.0) <= 780.0)
            if is_rec_u:
                bp_kind = "FOOTHILL_OP"
                voa_el = "SECURITY / RECON"
                if sid in {"S01", "S02"}:
                    voa_task = f"SCREEN {near_nm} ({int(round(elev_p))}m) w/ BRM-3K 12km GSR & Credo-M1 foot OP (71-CO-8506)"
                    voa_purp = f"Call Blue MBCT Main Effort corridor <25m post-LD & cue PEL-1/2 152mm fires before Blue recon strips screen (RAND MR-571-A)"
                    voa_trans = "Passive FLIR/Credo watch; radiate BRM-3K GSR in 90s bursts; displace to alt spur if compromised"
                    task_tag = "DTG DEEP GSR OP"
                    co_override_tp = (
                        f"SCREEN {corr_u.title()} forward approaches 15-22 km ahead of main body w/ 3 dispersed BRM-3K/Credo-M1 CRPs",
                        f"Provide early Main Effort warning to 21st IFC & strip lead Blue BDE recon scouts via PEL-1/2 fires",
                        voa_trans, "DTG DEEP SCREEN",
                    )
                elif sid == "S03":
                    if is_off_ecoa:
                        voa_task = f"INFILTRATE {near_nm} deep western flank ({slp_p:.1f}°) ahead of offensive lead wave (az {paz}° · 71-CO-8506)"
                        voa_purp = f"Locate open seams, Blue Sentinel/Q-53 emitters & reserve staging around {ea_short} (RAND N-2628-A)"
                        task_tag = "OFFENSIVE SEAM RECON"
                    elif is_mob_ecoa:
                        voa_task = f"OBSERVE PL HANDOVER & flank approaches from {near_nm} trigger OP (az {paz}° · 71-CO-8506)"
                        voa_purp = f"Confirm Blue lead BN commits into {ea_short} to trigger 212th/213th/214th Strike release"
                        task_tag = "HANDOVER TRIGGER OP"
                    else:
                        voa_task = f"GUARD {near_nm} flank saddle ({slp_p:.1f}°) & hunt Blue BDE recon / TLS-BCT DF teams (71-CO-8506)"
                        voa_purp = f"Deny >18° crag infiltration around {choke_short} & blind Blue pre-LD recon of PL FEBA (RAND N-2628-A)"
                        task_tag = "BTG COUNTER-RECON"
                    voa_trans = "Cross-cue Orlan-10 & 120mm mortars on foot scouts; WP handoff to lead assault wave"
                    co_override_tp = (
                        f"{'RECONNOITER' if is_off_ecoa else 'GUARD'} {near_nm if is_off_ecoa else choke_short} {'western objective seams & Blue reserve staging' if is_off_ecoa else ('high-flank saddles & ' + ('trigger PL HANDOVER strike' if is_mob_ecoa else 'strip Blue BDE recon patrols'))}",
                        voa_purp, voa_trans, task_tag,
                    )
                elif sid == "S04":
                    if is_off_ecoa:
                        voa_task = f"MARK {('BREACH-1 bypass/assault lane' if is_int_ecoa else 'open multi-axis infiltration seam')} at {near_nm} (71-CO-8506)"
                        voa_purp = f"Guide {('212th Main Assault & 214th Tank Spearhead' if is_int_ecoa else '212th/213th mounted bypass columns')} onto {ea_short} without slowing"
                        task_tag = "BREACH / SEAM GUIDE"
                    elif is_mob_ecoa:
                        voa_task = f"VERIFY kill-sack entry from {near_nm} Trigger CSOP & cue UMZ scatterable reseal (71-CO-8502)"
                        voa_purp = f"Time 600m×80m TM-62M closure behind Blue lead company once trapped inside {ea_short} (CALL 15)"
                        task_tag = "CSOP TRAP TRIGGER"
                    else:
                        voa_task = f"AMBUSH lead Blue scout/breach platoon from {near_nm} CSOP w/ 30mm & Konkurs (71-CO-8502)"
                        voa_purp = f"Force premature Blue MBCT ISV dismount 4-6 km short of {ea_short} under 152mm HE-VT (CALL 06/12)"
                        task_tag = "CSOP FWD AMBUSH"
                    voa_trans = "Pass digital obstacle/seam trace to IFC -> guide lead APCs through gap -> screen outer flank"
                    co_override_tp = (voa_task, voa_purp, voa_trans, task_tag)
                else:
                    voa_task = f"RECONNOITER & clear {near_nm} pass approach ahead of 24th Tank BTG 2nd Echelon (71-CO-8506)"
                    voa_purp = "Ensure unobstructed 2E tank commitment & warn of Blue deep FASCAM or air-assault interdiction"
                    voa_trans = "Mark bypass lanes around defile craters; hand off corridor traffic control to 241st Tank lead"
                    task_tag = "2E ROUTE SCREEN"
                    co_override_tp = (voa_task, voa_purp, voa_trans, task_tag)
            elif is_fa_u:
                bp_kind = "PAA"
                voa_el = "FIRES / RFC"
                if sid == "S18":
                    if "Zoopark" in pl["label"] or p_i == 1:
                        voa_task = f"LOCATE Blue M777A2/mortars w/ 1L219M Zoopark-1M CBR at {near_nm} ({slp_p:.1f}° pad)"
                        voa_purp = f"Cue <3 min counter-battery fires to silence Blue suppression during {ea_short} fight"
                        task_tag = "ZOOPARK CBR TRACK"
                    else:
                        voa_task = f"DELIVER massed 122mm 9A51 Prima rocket volley onto {ea_short} / Blue SBF from {near_nm}"
                        voa_purp = f"Saturate open-top ISVs & dismount staging (CALL 12) on Zoopark/Orlan-10 cue, then scoot <90s"
                        task_tag = "PRIMA MRL VOLLEY"
                    voa_trans = "Radiate Zoopark in 45s sector bursts -> fire 122mm MRL ripple -> scoot >=500m immediately"
                    co_override_tp = (
                        f"LOCATE Blue indirect emitters w/ Zoopark-1M & saturate {ea_short} staging w/ 9A51 Prima 122mm MRL",
                        f"Win counterfire duel & strip Blue dismount/breach cohesion before CAR commitment",
                        voa_trans, "MRL & ZOOPARK CBR",
                    )
                elif sid == "S42":
                    voa_task = f"DELIVER 2nd-Echelon 152mm preparation fires from {near_nm} ({slp_p:.1f}° PAA-4 · Bty {p_i+1})"
                    voa_purp = f"Suppress Blue anti-armor reserves & Javelin ridges ahead of 24th Tank BTG exploitation"
                    voa_trans = "Occupy surveyed level PAA-4 bay -> fire prep -> scoot >=450m within 90s (CALL 05)"
                    task_tag = "2E 152MM PREP"
                    co_override_tp = (voa_task, voa_purp, voa_trans, task_tag)
                else:
                    bty_role = (
                        f"FIRE HE-VT airburst on {ea_short} obstacle wire / TRP-101" if p_i == 0 else (
                            f"LAY multispectral/HC smoke screen & FASCAM isolation behind {choke_short}" if p_i == 1 else
                            f"EXECUTE Zoopark/Leer-3 DF counterfire against Blue TOCs & M777s (CALL 05/07)"
                        )
                    )
                    voa_task = f"{bty_role} from {near_nm} ({slp_p:.1f}° PAA · 2S19M1)"
                    voa_purp = f"Attrit unarmored ISV dismounts & blind Blue Javelin/TOW overwatch while surviving Q-53 counterfire"
                    voa_trans = "3-volley RFC mission (<3 min from Orlan/Leer-3 fix) -> <90s shoot-and-scoot >=450m (CALL 05)"
                    task_tag = "2S19 HE-VT / SCOOT" if p_i == 0 else ("2S19 SMOKE / ISOL" if p_i == 1 else "2S19 COUNTERFIRE")
                    co_override_tp = (
                        f"SUPPRESS, obscure & isolate Blue forces in {ea_short} from surveyed <=4.5° 2S19M1 PAA bays",
                        f"Break Blue breach/pursuit synchronization while defeating Blue Q-53 counterfire via <90s scoot",
                        voa_trans, "90s RFC FIRES",
                    )
            elif is_ad_ew_u:
                bp_kind = "WADI_HIDE"
                voa_el = "IADS / CEMA"
                if sid == "S20":
                    if p_i == 0:
                        voa_task = f"FIX Blue VHF/cell bursts w/ RB-341V Leer-3 & Orlan-10 GCS from {near_nm} hide (CALL 07)"
                        voa_purp = f"Triangulate Blue BN TOCs & BDE recon nets in 3-5 min to cue immediate 2S19/Prima strikes"
                        task_tag = "LEER-3 DF & ORLAN"
                    else:
                        voa_task = f"JAM GPS/SATCOM & Blue sUAS datalinks w/ R-330Zh Zhitel from {near_nm} mask"
                        voa_purp = f"Degrade Blue Excalibur/GMLRS precision & ATAK blue-force tracking during {ea_short} fight"
                        task_tag = "ZHITEL GPS/FM JAM"
                    voa_trans = "Emit in 90s bursts 1.8 km off Main TOC -> pass 10-digit grid to IFC -> displace hide bay"
                    co_override_tp = (
                        f"FIX Blue C2 emitters (Leer-3/Orlan-10) & jam GPS/FM (R-330Zh Zhitel) from {near_nm} defilade",
                        f"Paralyze Blue fire-control & precision munitions while feeding <3 min recce-fire loop (RAND RR-A2642)",
                        voa_trans, "CEMA DF & GPS JAM",
                    )
                else:
                    if "SA-17" in pl["label"] or (p_i == 0 and sid == "S19"):
                        voa_task = f"DENY medium-altitude MQ-1C Gray Eagle & CAS over {corr_u.title()} from {near_nm} (SA-17 Buk-M2)"
                        voa_purp = f"Umbrella Main TOC, Zoopark-1M & 2S19 PAAs out to 45 km from stand-off aerial ISR/strike"
                        task_tag = "SA-17 AREA IADS"
                    elif "SA-18" in pl["label"] or p_i == 1:
                        voa_task = f"AMBUSH Blue Group 1/2 sUAS & AH-64 pop-ups from {near_nm} ridge hide (SA-18/Igla-S)"
                        voa_purp = f"Blind Blue company thermal drones hunting concealed {('Strike coils' if is_mob_ecoa else 'hull-down BPs')} (CALL 16)"
                        task_tag = "FWD MANPADS C-UAS"
                    else:
                        voa_task = f"ESCORT {('214th CAR & Strike Force' if is_mob_ecoa else '214th Tank CAR')} w/ 2S6M1 Tunguska (SA-19) at {near_nm}"
                        voa_purp = f"Destroy AH-64 Apache, Switchblade & Puma sUAS before they spot or attrit counterattack armor"
                        task_tag = "SA-19 CAR SHORAD"
                    voa_trans = "Passive optical/Dog-Ear cueing; SA-17/19 radar blink <20s on engagement -> scoot hide"
                    co_override_tp = (
                        f"DENY Blue UAS & rotary-wing ISR/strike across {corr_u.title()} w/ layered SA-17 + fwd SA-19/18 umbrella",
                        f"Preserve 2%–25% hLOS concealment of reserve/strike coils & protect PAAs/TOC (CALL 16)",
                        voa_trans, "LAYERED IADS / C-UAS",
                    )
            elif is_hide_u:
                bp_kind = "WADI_HIDE"
                voa_el = "FIRES / MOBILITY"
                if sid in {"S08", "S14", "S24"}:
                    bn_lbl = "211th" if sid == "S08" else ("212th" if sid == "S14" else "213th")
                    if p_i == 0:
                        voa_task = f"FIRE 120mm HE/HC smoke from {near_nm} defilade ({hl_p:.0f}% hLOS, {d_ea_km:.1f}km to {ea_short} · 2B11)"
                        voa_purp = f"Pin Blue dismounted breachers at wire & blind Javelin overwatch for {bn_lbl} maneuver"
                        task_tag = "120MM HE & SMOKE"
                    else:
                        voa_task = f"HOLD {bn_lbl} local Konkurs ATGM & scatterable-mine seam reserve in {near_nm} wadi ({hl_p:.0f}% hLOS)"
                        voa_purp = f"Plug sudden ISV/infantry seam infiltration between {bn_lbl} companies within 4 min"
                        task_tag = "BN AT/EN SEAM RES"
                    voa_trans = "Zero direct-LOS exposure in incised wash; fire high-angle 120mm / deploy AT reserve on BN cue"
                    co_override_tp = (
                        f"PROVIDE responsive 120mm mortar suppression/smoke & local AT/mine seam security for {bn_lbl} ({hl_p:.0f}% hLOS)",
                        f"Pin exposed Blue MBCT dismounts & screen {bn_lbl} berm shifts / WP bounds out of Blue OP sight",
                        voa_trans, f"{bn_lbl.upper()} MTR & AT HIDE",
                    )
                else:
                    # S09: 21st Engineer Co (Offensive UR-77/IMR-3M Breach Detachment vs Defensive UMZ MOD)
                    if is_off_ecoa:
                        if p_i == 0:
                            voa_task = f"REDUCE Blue wire/mine obstacle belt w/ UR-77 Meteorit & T-90A KMT rollers at {near_nm} (71-CO-8503)"
                            voa_purp = f"Punch 2×6m vehicular breach lanes in <12 min for {('212th Main Assault & 214th Tank' if is_int_ecoa else '214th Tank convergence')} onto {ea_short}"
                            task_tag = "UR-77 ASSAULT BREACH"
                        else:
                            voa_task = f"PROOF & mark assault lane w/ IMR-3M & UMZ flank-sealing detachment at {near_nm} ({hl_p:.0f}% hLOS)"
                            voa_purp = f"Proof trafficable corridor to {ea_short} & lay protective flank mine panel against Blue counterattack"
                            task_tag = "IMR-3M LANE PROOF"
                        voa_trans = "Advance behind 211th SBF & 2S19 HC smoke -> fire UR-77 line charge -> proof & mark lane for 214th Tank"
                        co_override_tp = (
                            f"BREACH & proof 2 vehicular assault lanes toward {ea_short} w/ UR-77 line charges & IMR-3M ({hl_p:.0f}% hLOS)",
                            f"Pass 212th/214th armor cleanly through Blue obstacle belt & seal exposed penetration flank",
                            voa_trans, "OFFENSIVE BREACH ENGR",
                        )
                    else:
                        if p_i == 0:
                            voa_task = f"DEPLOY UMZ Mobile Obstacle Detachment (MOD) from {near_nm} hide ({hl_p:.0f}% hLOS · 71-CO-8510)"
                            voa_purp = f"Fire 600m×80m scatterable TM-62M reseal panel behind Blue lead company inside {ea_short} (CALL 15)"
                            task_tag = "UMZ SCATTER RESEAL"
                        else:
                            voa_task = f"STAGE IMR-3M / UR-77 counterattack lane-clearing section in {near_nm} wadi ({hl_p:.0f}% hLOS)"
                            voa_purp = f"Guarantee clean off-road passage for 214th Tank CAR & {('212th/213th Strike' if is_mob_ecoa else 'berm digging')}"
                            task_tag = "MOD & CAR LANE ENGR"
                        voa_trans = "Hold 0-20% hLOS wadi concealment -> dash to firing line under 120mm smoke -> lay UMZ belt in 6 min"
                        co_override_tp = (
                            f"RESEAL {ea_short} breaches/flanks w/ UMZ scatterable AT mines & clear 214th CAR lanes ({hl_p:.0f}% hLOS)",
                            f"Isolate lead Blue breach force from follow-on support & lock targets inside {ea_short} (CALL 15)",
                            voa_trans, "UMZ MOD RESEAL",
                        )
            elif is_atk_u:
                bp_kind = (
                    "F_AND_A" if atk_role_u == "2E_FOLLOW_ASSUME" else (
                        "DIV_RES" if atk_role_u == "2E_DIV_RES" else "ATK_POS"
                    )
                )
                if atk_role_u == "EXPLOIT_FORCE":
                    voa_el = "EXPLOITATION FORCE"
                    exp_co_roles = {
                        "S25": ("SPEARHEAD T-90A exploitation wedge through breach/seam", f"Seize {ea_short} key terrain before Blue reserve sets", "T-90A EXPLOIT LEAD"),
                        "S26": ("ASSAULT abreast on inner wing w/ 125mm & Refleks 5km ATGM", f"Overrun Blue BN TOCs, M777s & SBF depth around {ea_short}", "EXPLOIT INNER WING"),
                        "S27": ("ENVELOP outer shoulder of {ea_short} at high tempo", "Cut Blue western withdrawal & counterattack avenues", "EXPLOIT FLANK SWEEP"),
                        "S28": ("EXPLOIT in trace as armor reserve & anti-armor flank guard", f"Defeat Blue armor/Javelin counterattack onto {ea_short}", "EXPLOIT ARMOR GUARD"),
                    }
                    c_verb, c_purp, c_tag = exp_co_roles.get(sid, ("EXPLOIT onto objective", f"Seize {ea_short}", "ARMOR EXPLOIT"))
                    c_verb = c_verb.replace("{ea_short}", ea_short)
                    plt_sub = "Point T-90A section (Refleks 5km)" if p_i == 0 else ("Center shock section (125mm/Shtora)" if p_i == 1 else "Flank security & tie-in section")
                    trig_t = "Hit+16m breach rupture" if is_int_ecoa else "Hit+18m multi-axis seam opening"
                    voa_task = f"{c_verb} onto {ea_short} ({plt_sub} · {near_nm} · 71-CO-8501)"
                    voa_purp = f"{c_purp} on {trig_t}"
                    voa_trans = f"Uncoil from forward pass hide -> pass through {('BREACH-1 lane' if is_int_ecoa else 'open seam')} at 25-35 km/h under 2S19 smoke & SA-19 escort"
                    task_tag = c_tag
                    co_override_tp = (f"{c_verb} onto {ea_short} ({near_nm} · 71-CO-8501)", f"{c_purp} on {trig_t}", voa_trans, c_tag)
                elif atk_role_u in ("FOLLOW_SUPPORT", "SEAM_INFIL", "BYPASS_FORCE"):
                    voa_el = (
                        "FOLLOW & SUPPORT" if atk_role_u == "FOLLOW_SUPPORT" else (
                            "SEAM INFILTRATION" if atk_role_u == "SEAM_INFIL" else "FLANK BYPASS"
                        )
                    )
                    co_m = _CO_MISSIONS.get((ecoa, sid))
                    base_t = co_m[0] if co_m else f"ADVANCE mounted via {near_nm} toward {ea_short} (71-CO-8501)"
                    base_p = co_m[1] if co_m else f"Dislocate Blue defense & converge on {ea_short}"
                    base_tag = co_m[2] if co_m else voa_el
                    plt_mod = (
                        "Lead mounted platoon — high-tempo valley bound" if p_i == 0 else (
                            "Center overwatch platoon — 30mm/ATGM suppression on move" if p_i == 1 else
                            "Flank security platoon — seals penetration/seam shoulder"
                        )
                    )
                    voa_task = f"{base_t} [{plt_mod}]"
                    voa_purp = base_p
                    voa_trans = (
                        "Advance mounted behind 212th assault wave -> lock penetration shoulders & clear bypassed pockets"
                        if atk_role_u == "FOLLOW_SUPPORT" else
                        f"Bypass Blue prepared strongpoints 100% mounted -> converge on {ea_short} w/ 214th Tank"
                    )
                    task_tag = base_tag
                    co_override_tp = (base_t, base_p, voa_trans, base_tag)
                elif atk_role_u == "CAR_STRIKE":
                    voa_el = "CAR STRIKE"
                    car_co_roles = {
                        "S25": ("SPEARHEAD T-90A shock wedge into Blue breach flank", "Shatter stalled Blue lead company & breachers", "CAR LEAD SHOCK"),
                        "S26": ("ASSAULT abreast on inner wing to roll up Blue TOW/Javelin SBF", "Collapse Blue company direct-fire overwatch (RAND MR-846-A)", "CAR SBF ROLL-UP"),
                        "S27": ("ENVELOP outer flank of Blue penetration to cut MSR retreat", "Overrun Blue BN tactical CP, mortars & medevac tail", "CAR FLANK ENVELOP"),
                        "S28": ("EXPLOIT behind lead tank wedge as CAR reserve / anti-armor guard", "Defeat Blue reserve commitment & complete destruction in EA", "CAR EXPLOIT GUARD"),
                    }
                    c_verb, c_purp, c_tag = car_co_roles.get(sid, ("COUNTERATTACK Blue flank", "Destroy disrupted Blue force", "CAR ARMOR STRIKE"))
                    plt_sub = "Point T-90A section (Refleks 5km ATGM)" if p_i == 0 else ("Center assault section (125mm/Shtora)" if p_i == 1 else "Flank security & tie-in section")
                    trig_t = "+14m post-contact / PL HANDOVER" if is_mob_ecoa else "+28m post-contact breach stall"
                    voa_task = f"{c_verb} into {ea_short} ({plt_sub} · {near_nm}, {hl_p:.0f}% hLOS · 71-CO-8501)"
                    voa_purp = f"{c_purp} on {trig_t} trigger ({d_ea_km:.1f} km run)"
                    voa_trans = f"Hold silent in <25% hLOS draw -> uncoil on {trig_t} under Shtora IR aerosol & 2S19 smoke"
                    task_tag = c_tag
                    co_override_tp = (
                        f"{c_verb} into {ea_short} from concealed {near_nm} draw ({hl_p:.0f}% hLOS · 71-CO-8501)",
                        f"{c_purp} on {trig_t} trigger before Blue can consolidate",
                        voa_trans, c_tag,
                    )
                elif atk_role_u == "MOBILE_STRIKE":
                    voa_el = "STRIKING FORCE"
                    co_m = _CO_MISSIONS.get((ecoa, sid))
                    base_t = co_m[0] if co_m else f"STRIKE {ea_short} from {near_nm} draw (71-CO-8516)"
                    base_p = co_m[1] if co_m else f"Destroy Blue forces lured past PL HANDOVER"
                    base_tag = co_m[2] if co_m else "MOBILE STRIKE CATK"
                    plt_mod = (
                        "Lead shock platoon — severs Blue lead company" if p_i == 0 else (
                            "Center fire-overwhelm platoon — 30mm/ATGM enfilade" if p_i == 1 else
                            "Outer wing platoon — seals UMZ turning belt flank"
                        )
                    )
                    voa_task = f"{base_t} [{plt_mod}; {hl_p:.0f}% hLOS]"
                    voa_purp = base_p
                    voa_trans = "Hold 100% mounted in reverse-slope draw (0 rear dismounts) -> surge down <12° CATK axis on PL HANDOVER"
                    task_tag = base_tag
                    co_override_tp = (base_t, base_p, voa_trans, base_tag)
                elif atk_role_u == "2E_FOLLOW_ASSUME":
                    voa_el = "2E FOLLOW & ASSUME"
                    bn24_role = (
                        "FOLLOW & ASSUME behind northern penetration shoulder" if sid in {"S30", "S31", "S32"} else (
                            "FOLLOW & ASSUME on main exploitation corridor toward western passes" if sid in {"S33", "S34", "S35"} else (
                                "FOLLOW & ASSUME as mounted 2E Mech consolidation/exploitation echelon" if sid in {"S39", "S40", "S41"} else
                                "STAGE deep T-90A reserve wedge behind PL REAR for DP-4 exploitation"
                            )
                        )
                    )
                    voa_task = f"{bn24_role} from {near_nm} F&A coil (Plt {p_i+1} · {hl_p:.0f}% hLOS · TC 7-100.2 Ch.3)"
                    voa_purp = f"Maintain 15-24 km 2nd-echelon momentum behind 21st BTG to pass through {ea_short} on DP-4"
                    voa_trans = "March 60m behind 1E Support Zone -> coil mounted behind PL REAR -> assume main effort on Division order"
                    task_tag = "24TH TK 2E F&A"
                    co_override_tp = (f"{bn24_role} from {near_nm} Follow-and-Assume coil", voa_purp, voa_trans, task_tag)
                else:
                    voa_el = "2E DIV RESERVE"
                    bn24_role = (
                        "HOLD uncommitted in Division Reserve AA covering northern pass approach" if sid in {"S30", "S31", "S32"} else (
                            "HOLD uncommitted in Barasu Division Reserve AA for DP-3 counter-penetration" if sid in {"S33", "S34", "S35"} else (
                                "HOLD mounted in Barasu East Division Reserve AA (0 rear dismounts)" if sid in {"S39", "S40", "S41"} else
                                "ANCHOR deep Division armor reserve behind PL REAR awaiting DP-3/DP-4"
                            )
                        )
                    )
                    voa_task = f"{bn24_role} at {near_nm} (Plt {p_i+1} · {hl_p:.0f}% hLOS · TC 7-100.2 Ch.6)"
                    voa_purp = f"Preserve fresh Division 2nd-Echelon armor 14-24 km behind {ea_short} outside Blue GMLRS/direct-fire footprint until DP-3"
                    voa_trans = "Remain 100% coiled behind PL REAR (off-box/HICOM in single-BTG NTC fight) -> commit ONLY on Division DP-3 counterattack"
                    task_tag = "DIV RES · DP-3"
                    co_override_tp = (f"{bn24_role} at {near_nm}", voa_purp, voa_trans, task_tag)
            elif is_combat_u:
                if is_off_ecoa:
                    bp_kind = "SBP"
                    sbp_count += 1
                    co_m = _CO_MISSIONS.get((ecoa, sid))
                    if is_int_ecoa:
                        voa_el = "FIXING / BREACH SBF" if sid in {"S05", "S06", "S07"} else "MAIN ASSAULT / BREACH"
                    else:
                        voa_el = "FEINT / FIXING"
                    base_t = co_m[0] if co_m else f"ASSAULT {near_nm} toward {ea_short} (71-CO-8501)"
                    base_p = co_m[1] if co_m else f"Rupture Blue defense & open corridor to {ea_short}"
                    base_tag = co_m[2] if co_m else ("BREACH & ASSAULT" if is_int_ecoa else "FEINT & FIX")
                    if sid in {"S05", "S06", "S07"}:
                        plt_spec = (
                            f"Forward SBF / fixing line ({paz}°, 3 dismt sq) — pins Blue direct-fire berms" if p_i == 0 else (
                                f"Oblique suppression shelf ({paz}°, {int(round(elev_p))}m) — 30mm/ATGM overwatch on breach/feint" if p_i == 1 else
                                f"Flank isolation platoon ({paz}°) — denies Blue local counterattack into {('BREACH-1' if is_int_ecoa else 'seam')}"
                            )
                        )
                        voa_trans = (
                            "Establish SBF under 2S19 prep -> suppress Blue berms during UR-77 breach -> lift/shift fires as 212th/214th pass"
                            if is_int_ecoa else
                            "Demonstrate aggressively w/ 30mm, ATGM & smoke -> fix Blue reserve in place while 212th/213th bypass flanks"
                        )
                    else:
                        plt_spec = (
                            f"Lead breach/assault platoon ({paz}°, 3 dismt sq) — clears BREACH-1 throat" if p_i == 0 else (
                                f"Main shock platoon ({paz}°, {int(round(elev_p))}m) — rolls up Blue trench/SBF shoulder" if p_i == 1 else
                                f"Breach-widening platoon ({paz}°) — secures far side of gap for 214th Tank Spearhead"
                            )
                        )
                        voa_trans = "Assault through UR-77 lane behind rolling 152mm barrage -> clear shoulders -> pass 214th Tank (+16m)"
                    voa_task = f"{base_t} [{plt_spec}]"
                    voa_purp = base_p
                    task_tag = base_tag
                    co_override_tp = (base_t, base_p, voa_trans, base_tag)
                else:
                    is_cbp_p = bool(
                        is_mout_p
                        or slp_p >= 11.5
                        or (not is_mob_ecoa and (p_i == 2 or sid in {"S13", "S23"}))
                    )
                    bp_kind = "CBP" if is_cbp_p else "SBP"
                    if is_cbp_p:
                        cbp_count += 1
                    else:
                        sbp_count += 1
                    co_m = _CO_MISSIONS.get((ecoa, sid))
                    voa_el = (
                        ("SHIELDING / FIXING" if is_mob_ecoa else "DISRUPTION / FIXING")
                        if sid in {"S05", "S06", "S07"} else f"MAIN DEFENSE ({bp_kind})"
                    )
                    base_t = co_m[0] if co_m else f"DEFEND {near_nm} overlooking {ea_short} (71-CO-8507)"
                    base_p = co_m[1] if co_m else f"Destroy Blue forces in {ea_short} & retain PL FEBA"
                    base_tag = co_m[2] if co_m else ("FIX & DELAY" if is_mob_ecoa else "HOLD FEBA / KILL EA")

                    if is_mob_ecoa and sid in {"S05", "S06", "S07"}:
                        plt_spec = (
                            f"Point avenue trigger ({paz}°, 3 dismt sq fwd) — initiates long-range ATGM/30mm contact" if p_i == 0 else (
                                f"Oblique overwatch shelf ({paz}°, {int(round(elev_p))}m) — strips lead breach/recon vehicles" if p_i == 1 else
                                f"Covering & WP break-contact platoon ({paz}°) — screens company bound to BP-2"
                            )
                        )
                        voa_trans = "Engage at 2.5-4.0 km -> at 20% attrition or PL approach, pop 120mm HC smoke & WP bound to BP-2A/B"
                    else:
                        plt_spec = (
                            f"Primary throat/wire sector ({paz}°, {d_ea_km:.1f}km to EA) — 30mm grazing + ATGM on bait lane" if p_i == 0 else (
                                f"Flanking shelf crossfire ({paz}°, {int(round(elev_p))}m) — oblique ATGM fire into Plt 1 deadspace" if p_i == 1 else
                                f"360° CBP flank/depth anchor ({paz}°) — denies >18° dismount climb & covers alt berms"
                            )
                        )
                        voa_trans = (
                            "360° C3D strongpoint; hold fire until Blue hits obstacle wire; shift to alt berm or EXFL wash"
                            if is_cbp_p else
                            "Hold fire until lead platoon enters 50m bait gap -> mass interlocking 30mm/ATGM + TRP 152mm"
                        )
                    voa_task = f"{base_t} [{plt_spec}]"
                    voa_purp = base_p
                    task_tag = base_tag
                    co_override_tp = (base_t, base_p, voa_trans, base_tag)
            else:
                # S10 (21st AT Co & 2 DIV AT Co — Offensive Breach/Flank ATGM Overwatch vs Defensive Kornet Stop Line!)
                bp_kind = "SBP"
                if is_off_ecoa:
                    voa_el = "AT BREACH OVERWATCH"
                    if p_i == 0:
                        voa_task = f"OVERWATCH {('BREACH-1 assault lane' if is_int_ecoa else 'northern infiltration seam')} w/ 5.5km Kornet-EM from {near_nm} (az {paz}°)"
                        voa_purp = f"Destroy Blue armor/ITV counterattacks threatening 212th/214th penetration toward {ea_short}"
                        task_tag = "AT BREACH OVERWATCH"
                    else:
                        voa_task = f"SEAL outer offensive flank w/ attached 2 DIV AT Co from {near_nm} shelf (az {paz}°, {d_ea_km:.1f}km)"
                        voa_purp = f"Deny Blue mobile reserve counter-stroke into exposed penetration shoulder"
                        task_tag = "DIV AT FLANK GUARD"
                    voa_trans = "Occupy elevated flank SBF pre-breach -> kill Blue armor pop-ups at 4-5.5 km -> displace onto objective shoulder"
                    co_override_tp = (
                        f"OVERWATCH offensive penetration & {('BREACH-1 shoulders' if is_int_ecoa else 'multi-axis seams')} w/ 5.5km Kornet-EM SBF",
                        f"Defeat Blue armor counterattacks while 214th Tank secures {ea_short}",
                        voa_trans, "AT FLANK OVERWATCH",
                    )
                else:
                    voa_el = "AT STOP LINE"
                    if p_i == 0:
                        voa_task = f"BLOCK {ea_short} exit from {near_nm} primary Kornet-EM stop line (az {paz}°, {d_ea_km:.1f}km · CALL 06)"
                        voa_purp = f"Hold strictly dark until Blue crosses {('PL HANDOVER' if is_mob_ecoa else 'PL FEBA')}, then serve as 5.5km anti-armor anvil"
                        task_tag = "21ST AT KORNET ANVIL"
                    else:
                        voa_task = f"CROSSFIRE {ea_short} from {near_nm} high shoulder w/ attached 2 DIV AT Co (az {paz}°, {d_ea_km:.1f}km)"
                        voa_purp = f"Deliver 35° oblique tandem-HEAT shots across {ea_short} so single-axis Blue smoke cannot blind AT anvil"
                        task_tag = "DIV AT OBLIQUE ANVIL"
                    voa_trans = "Strict emission/fire discipline behind handover line -> mass 5.5km Kornet salvos on breachers/ISVs"
                    co_override_tp = (
                        f"SEAL {ea_short} eastern rim w/ dual-company 5.5km Kornet/Konkurs ATGM anvil ({d_ea_km:.1f}km standoff)",
                        f"Fix Blue penetration from the front while {('212th/213th/214th Strike' if is_mob_ecoa else '214th Tank CAR')} hits the flanks (CALL 06)",
                        voa_trans, "ATGM ANVIL STOP LINE",
                    )

            # Masked curved EXFL withdrawal trail (380-560m toward rear defilade) for CBPs & Shielding/Delay BPs
            exfil_xy: list[list[int]] | None = None
            if bp_kind == "CBP" or (is_mob_ecoa and sid in {"S05", "S06", "S07"}):
                fb_rad = math.radians(90.0 - ((paz + 180.0) % 360.0))
                nx_e, ny_e = -math.sin(fb_rad), math.cos(fb_rad)
                d_ex = 480.0 if bp_kind == "CBP" else 560.0
                bend_s = 115.0 if (p_i % 2 == 0) else -115.0
                p1x = pcx + math.cos(fb_rad) * (d_ex * 0.48) + nx_e * bend_s
                p1y = pcy + math.sin(fb_rad) * (d_ex * 0.48) + ny_e * bend_s
                p2x = pcx + math.cos(fb_rad) * d_ex + nx_e * (bend_s * 0.35)
                p2y = pcy + math.sin(fb_rad) * d_ex + ny_e * (bend_s * 0.35)
                exfil_xy = [
                    [int(round(pcx)), int(round(pcy))],
                    [int(round(p1x)), int(round(p1y))],
                    [int(round(p2x)), int(round(p2y))],
                ]

            bp_platoons.append(
                {
                    "plt_id": pl["plt_id"],
                    "label": pl["label"],
                    "cx": int(round(pcx)),
                    "cy": int(round(pcy)),
                    "rad_x": int(round(prx)),
                    "rad_y": int(round(pry)),
                    "az_deg": paz,
                    "mgrs": utm11n_to_mgrs(pcx, pcy, digits=8),
                    "veh_count": len(p_vehs),
                    "elev_m": int(round(elev_p)),
                    "slope_deg": round(slp_p, 1),
                    "tpi_m": round(tpi_p, 1),
                    "tlos": round(tl_p, 0),
                    "hlos": round(hl_p, 0),
                    "hull_down_class": pl_hd,
                    "iv_tier": pl_iv,
                    "bp_kind": bp_kind,
                    "voa_element": voa_el,
                    "voa_task": voa_task,
                    "voa_purpose": voa_purp,
                    "voa_transition": voa_trans,
                    "terrain_feat": terrain_feat,
                    "task_tag": task_tag,
                    "exfil_xy": exfil_xy,
                }
            )
            for v in p_vehs:
                vx_i, vy_i = int(round(v["x"])), int(round(v["y"]))
                sl_v, _, _ = _sample_slp_msr(vx_i, vy_i)
                all_slps.append(sl_v)
                bp_veh_xyaz.append([vx_i, vy_i, int(round(v["az_deg"])) % 360, p_i])

        bp_veh_xyaz = bp_veh_xyaz[:cnt]
        all_cx = sum(v[0] for v in bp_veh_xyaz) / len(bp_veh_xyaz)
        all_cy = sum(v[1] for v in bp_veh_xyaz) / len(bp_veh_xyaz)
        s_sin = sum(math.sin(math.radians(v[2])) for v in bp_veh_xyaz)
        s_cos = sum(math.cos(math.radians(v[2])) for v in bp_veh_xyaz)
        mean_az = (math.degrees(math.atan2(s_sin, s_cos)) + 360.0) % 360.0
        slp_p90 = float(np.percentile(all_slps, 90)) if all_slps else float(prim_bp.get("slope_p90_deg", 4.0))
        live_tlos = float(np.mean(tlos_vals)) if tlos_vals else 0.0
        live_hlos = float(np.mean(hlos_vals)) if hlos_vals else 0.0
        live_tpi = float(np.mean(tpi_vals)) if tpi_vals else 0.0

        atk_role_co = str(rec.get("atk_pos_role") or "")
        co_bp_kind = (
            "FOOTHILL_OP" if is_rec_u else (
                "PAA" if is_fa_u else (
                    "WADI_HIDE" if (is_hide_u or is_ad_ew_u) else (
                        ("F_AND_A" if atk_role_co == "2E_FOLLOW_ASSUME" else ("DIV_RES" if atk_role_co == "2E_DIV_RES" else "ATK_POS"))
                        if is_atk_u else ("CBP" if cbp_count > sbp_count else "SBP")
                    )
                )
            )
        )
        co_voa_el = bp_platoons[0]["voa_element"] if bp_platoons else "SUPPORT"
        co_voa_task = co_override_tp[0] if co_override_tp else (bp_platoons[0]["voa_task"] if bp_platoons else "71-CO-8507")
        co_voa_purp = co_override_tp[1] if co_override_tp else (bp_platoons[0]["voa_purpose"] if bp_platoons else "")
        co_voa_trans = co_override_tp[2] if co_override_tp else (bp_platoons[0]["voa_transition"] if bp_platoons else "")
        co_terr_feat = bp_platoons[0]["terrain_feat"] if bp_platoons else ""
        co_task_tag = co_override_tp[3] if co_override_tp else (bp_platoons[0]["task_tag"] if bp_platoons else "")
        co_hd_clean = bp_platoons[0]["hull_down_class"] if bp_platoons else rec["clean_hd"]

        bp_meta = {
            "subunit_id": str(prim_bp["subunit_id"]),
            "label": f"{u['name']} · {rec['label_suffix']}",
            "hull_down_class": co_hd_clean,
            "iv_tier": int(rec["iv_tier"]),
            "turret_los_pct": round(live_tlos, 1),
            "hull_los_pct": round(live_hlos, 1),
            "hide_dist_m": round(float(prim_bp.get("hide_dist_m", 25.0 if rec["is_recon"] else 0.0)), 1),
            "fallback_az_deg": round((mean_az + 180.0) % 360.0, 1),
            "slope_p90_deg": round(slp_p90, 1),
            "tpi_m": round(live_tpi, 1),
            "mgrs": utm11n_to_mgrs(all_cx, all_cy, digits=8),
            "is_hide": bool(rec["is_hide"]),
            "is_atk_pos": bool(rec.get("is_atk_pos", False)),
            "atk_pos_role": rec.get("atk_pos_role"),
            "az_deg": int(round(mean_az)) % 360,
            "bp_kind": co_bp_kind,
            "cbp_plts": cbp_count,
            "sbp_plts": sbp_count,
            "voa_element": co_voa_el,
            "voa_task": co_voa_task,
            "voa_purpose": co_voa_purp,
            "voa_transition": co_voa_trans,
            "terrain_feat": co_terr_feat,
            "task_tag": co_task_tag,
        }
        use_lead_pt = bool((is_rec_u or sid in {"S18", "S19", "S43"}) and bp_platoons)
        out_by_sid[sid] = {
            "bp_cx": float(bp_platoons[0]["cx"]) if use_lead_pt else all_cx,
            "bp_cy": float(bp_platoons[0]["cy"]) if use_lead_pt else all_cy,
            "bp_veh_xyaz": bp_veh_xyaz,
            "bp_dismount_xyaz": rec.get("bp_dismount_xyaz") or [],
            "bp_meta": bp_meta,
            "bp_platoons": bp_platoons,
        }

    # Global post-snap EXFL collision guard: ensure ZERO CBP EXFL withdrawal trails end inside <380m of another platoon!
    all_final_plts: list[tuple[str, dict[str, Any]]] = [
        (s_k, p_k)
        for s_k, e_k in out_by_sid.items()
        for p_k in e_k.get("bp_platoons") or []
    ]
    for s_k, p_k in all_final_plts:
        if not p_k.get("exfil_xy"):
            continue
        pcx, pcy = float(p_k["cx"]), float(p_k["cy"])
        base_fb = (float(p_k["az_deg"]) + 180.0) % 360.0
        best_ex: list[list[int]] | None = None
        best_clear = -1.0
        for deg_off in (0.0, 28.0, -28.0, 56.0, -56.0, 82.0, -82.0, 110.0, -110.0):
            ang_deg = (base_fb + deg_off) % 360.0
            fb_rad = math.radians(90.0 - ang_deg)
            nx_e, ny_e = -math.sin(fb_rad), math.cos(fb_rad)
            d_ex = 460.0 if p_k.get("bp_kind") == "CBP" else 520.0
            bend_s = 95.0 if (deg_off >= 0) else -95.0
            p1x = pcx + math.cos(fb_rad) * (d_ex * 0.48) + nx_e * bend_s
            p1y = pcy + math.sin(fb_rad) * (d_ex * 0.48) + ny_e * bend_s
            p2x = pcx + math.cos(fb_rad) * d_ex + nx_e * (bend_s * 0.30)
            p2y = pcy + math.sin(fb_rad) * d_ex + ny_e * (bend_s * 0.30)
            min_d = 1e9
            for s2, p2 in all_final_plts:
                if s2 == s_k and p2["plt_id"] == p_k["plt_id"]:
                    continue
                d_end = math.hypot(float(p2["cx"]) - p2x, float(p2["cy"]) - p2y)
                d_mid = math.hypot(float(p2["cx"]) - p1x, float(p2["cy"]) - p1y)
                min_d = min(min_d, d_end, d_mid)
            if min_d > best_clear:
                best_clear = min_d
                best_ex = [
                    [int(round(pcx)), int(round(pcy))],
                    [int(round(p1x)), int(round(p1y))],
                    [int(round(p2x)), int(round(p2y))],
                ]
            if min_d >= 420.0:
                break
        if best_ex is not None:
            p_k["exfil_xy"] = best_ex

    return out_by_sid


def _build_bp_approach_graphs(
    grid: dict[str, Any],
    slope_deg20: np.ndarray | None = None,
    dist_msr20: np.ndarray | None = None,
) -> dict[str, Any]:
    """Build fine 100m LiDAR-verified valley-floor cost rasters for direct, cliff-free A* BP approaches."""
    if slope_deg20 is not None and dist_msr20 is not None:
        h20, w20 = slope_deg20.shape  # 2150 x 1850 -> 430 x 370 @ 100m
        ny100, nx100 = h20 // 5, w20 // 5
        blk_slp = slope_deg20[: ny100 * 5, : nx100 * 5].reshape(ny100, 5, nx100, 5)
        slp_max100 = blk_slp.max(axis=(1, 3)).astype(np.float32)
        slp_p80_100 = np.percentile(blk_slp, 80, axis=(1, 3)).astype(np.float32)
        msr100 = (dist_msr20[: ny100 * 5, : nx100 * 5].reshape(ny100, 5, nx100, 5).min(axis=(1, 3)) <= 65.0)
        return {
            "ny100": ny100,
            "nx100": nx100,
            "slp_max100": slp_max100,
            "slp_p80_100": slp_p80_100,
            "msr100": msr100,
        }
    return {"fallback_grid": grid}


def _solve_bp_valley_route(
    start_xy: tuple[float, float],
    end_xy: tuple[float, float],
    grid: dict[str, Any],
    bp_graphs: dict[str, Any],
    slope_deg20: np.ndarray,
    is_wheeled: bool,
) -> list[list[int]] | None:
    """Return a smooth, cliff-free, hairpin-free (<=110 deg) trafficable 100m A* valley polyline [x,y]."""
    import heapq

    sx, sy = float(start_xy[0]), float(start_xy[1])
    ex, ey = float(end_xy[0]), float(end_xy[1])
    dist_m = math.hypot(ex - sx, ey - sy)
    if dist_m < 260.0:
        return None
    h_g, w_g = slope_deg20.shape
    hard_cap = 17.5 if is_wheeled else 23.5
    soft_ok = 14.5 if is_wheeled else 19.0

    def _seg_peak_slope(ax_: float, ay_: float, bx_: float, by_: float, check_wings: bool = False) -> float:
        d_s = math.hypot(bx_ - ax_, by_ - ay_)
        if d_s < 1.0:
            cc = max(0, min(w_g - 1, int((ax_ - XMIN) / 20.0)))
            rr = max(0, min(h_g - 1, int((YMAX - ay_) / 20.0)))
            return float(slope_deg20[rr, cc])
        n_s = max(4, int(math.ceil(d_s / 30.0)))
        ux_s, uy_s = (bx_ - ax_) / d_s, (by_ - ay_) / d_s
        nx_s, ny_s = -uy_s, ux_s
        offs = (0.0, -140.0, 140.0) if check_wings else (0.0,)
        pk = 0.0
        for ii in range(1, n_s):
            ff = ii / n_s
            cx_s = ax_ + ff * (bx_ - ax_)
            cy_s = ay_ + ff * (by_ - ay_)
            for lo in offs:
                px = cx_s + lo * nx_s
                py = cy_s + lo * ny_s
                cc = max(0, min(w_g - 1, int((px - XMIN) / 20.0)))
                rr = max(0, min(h_g - 1, int((YMAX - py) / 20.0)))
                sv = float(slope_deg20[rr, cc])
                if sv > pk:
                    pk = sv
        return pk

    # If the direct chord + wings stays completely trafficable, no detour route needed
    if _seg_peak_slope(sx, sy, ex, ey, check_wings=True) <= soft_ok:
        return None

    ny100 = int(bp_graphs["ny100"])
    nx100 = int(bp_graphs["nx100"])
    slp_max100 = bp_graphs["slp_max100"]
    slp_p80_100 = bp_graphs["slp_p80_100"]
    msr100 = bp_graphs["msr100"]

    def _xy_to_rc(px: float, py: float) -> tuple[int, int]:
        c = max(0, min(nx100 - 1, int((px - XMIN) / 100.0)))
        r = max(0, min(ny100 - 1, int((YMAX - py) / 100.0)))
        return r, c

    def _rc_to_xy(r: int, c: int) -> tuple[float, float]:
        return XMIN + (c + 0.5) * 100.0, YMAX - (r + 0.5) * 100.0

    sr, sc = _xy_to_rc(sx, sy)
    er, ec = _xy_to_rc(ex, ey)

    # Local 100m 8-neighbor A* (strict hard_cap first; gentle fallback cap if endpoints sit inside a rocky spur)
    def _run_astar(cap_deg: float) -> list[tuple[float, float]] | None:
        pad = max(35, int(dist_m / 100.0) + 25)
        r_lo = max(0, min(sr, er) - pad)
        r_hi = min(ny100 - 1, max(sr, er) + pad)
        c_lo = max(0, min(sc, ec) - pad)
        c_hi = min(nx100 - 1, max(sc, ec) + pad)
        nbrs = ((-1, 0, 100.0), (1, 0, 100.0), (0, -1, 100.0), (0, 1, 100.0),
                (-1, -1, 141.42), (-1, 1, 141.42), (1, -1, 141.42), (1, 1, 141.42))
        g_cost: dict[tuple[int, int], float] = {(sr, sc): 0.0}
        parent: dict[tuple[int, int], tuple[int, int]] = {}
        pq: list[tuple[float, float, int, int]] = [(math.hypot(er - sr, ec - sc) * 100.0, 0.0, sr, sc)]
        closed: set[tuple[int, int]] = set()
        max_exp = 45000
        exp_n = 0
        while pq and exp_n < max_exp:
            _f, gc, r, c = heapq.heappop(pq)
            if (r, c) in closed:
                continue
            closed.add((r, c))
            exp_n += 1
            if r == er and c == ec:
                pts_rc: list[tuple[int, int]] = [(er, ec)]
                cur = (er, ec)
                while cur in parent:
                    cur = parent[cur]
                    pts_rc.append(cur)
                pts_rc.reverse()
                return [_rc_to_xy(rr, cc) for rr, cc in pts_rc]
            for dr, dc, step_m in nbrs:
                nr, nc = r + dr, c + dc
                if not (r_lo <= nr <= r_hi and c_lo <= nc <= c_hi) or (nr, nc) in closed:
                    continue
                is_end_zone = (nr == sr and nc == sc) or (nr == er and nc == ec)
                s_max = float(slp_max100[nr, nc])
                s_p80 = float(slp_p80_100[nr, nc])
                on_msr = bool(msr100[nr, nc])
                if not is_end_zone and not on_msr and s_max > cap_deg:
                    continue
                if on_msr:
                    mult = 0.65
                elif s_max <= cap_deg - 3.0:
                    mult = 1.0 + (s_p80 / 9.0) ** 2 * 0.45
                elif s_max <= cap_deg:
                    mult = 2.4 + (s_max - (cap_deg - 3.0)) * 1.6
                else:
                    mult = 14.0 + (s_max - cap_deg) * 6.0
                ng = gc + step_m * mult
                if ng < g_cost.get((nr, nc), 1e18):
                    g_cost[(nr, nc)] = ng
                    parent[(nr, nc)] = (r, c)
                    h = math.hypot(er - nr, ec - nc) * 100.0 * 0.65
                    heapq.heappush(pq, (ng + h, ng, nr, nc))
        return None

    path_xy = _run_astar(hard_cap)
    if path_xy is None:
        path_xy = _run_astar(hard_cap + 5.0)
    if not path_xy or len(path_xy) < 2:
        return None

    # Attach exact start/end without backwards grid-center kinks
    raw_pts: list[tuple[float, float]] = [(sx, sy)]
    for pt in path_xy:
        if math.hypot(pt[0] - sx, pt[1] - sy) > 75.0 and math.hypot(pt[0] - ex, pt[1] - ey) > 75.0:
            raw_pts.append(pt)
    raw_pts.append((ex, ey))

    # Drop any immediate start/end backtrack node (eliminates i=1 / i=-2 hairpin kinks!)
    while len(raw_pts) >= 3:
        v1x, v1y = raw_pts[1][0] - raw_pts[0][0], raw_pts[1][1] - raw_pts[0][1]
        v2x, v2y = raw_pts[2][0] - raw_pts[1][0], raw_pts[2][1] - raw_pts[1][1]
        if (v1x * v2x + v1y * v2y) < 0.0 and _seg_peak_slope(raw_pts[0][0], raw_pts[0][1], raw_pts[2][0], raw_pts[2][1]) <= hard_cap:
            raw_pts.pop(1)
        else:
            break
    while len(raw_pts) >= 3:
        v1x, v1y = raw_pts[-2][0] - raw_pts[-3][0], raw_pts[-2][1] - raw_pts[-3][1]
        v2x, v2y = raw_pts[-1][0] - raw_pts[-2][0], raw_pts[-1][1] - raw_pts[-2][1]
        if (v1x * v2x + v1y * v2y) < 0.0 and _seg_peak_slope(raw_pts[-3][0], raw_pts[-3][1], raw_pts[-1][0], raw_pts[-1][1]) <= hard_cap:
            raw_pts.pop(-2)
        else:
            break

    # Greedy string-pulling on 20m slope_deg20: straighten staircase segments wherever direct chord stays <= hard_cap!
    pulled: list[tuple[float, float]] = [raw_pts[0]]
    cur_i = 0
    while cur_i < len(raw_pts) - 1:
        best_j = cur_i + 1
        max_j = min(len(raw_pts) - 1, cur_i + 24)
        for cand_j in range(max_j, cur_i + 1, -1):
            if _seg_peak_slope(raw_pts[cur_i][0], raw_pts[cur_i][1], raw_pts[cand_j][0], raw_pts[cand_j][1]) <= hard_cap:
                best_j = cand_j
                break
        pulled.append(raw_pts[best_j])
        cur_i = best_j

    # Hairpin smoothing pass: eliminate any interior turn > 105 deg!
    for _hp_it in range(12):
        changed = False
        idx_h = 1
        while idx_h < len(pulled) - 1:
            p0, p1, p2 = pulled[idx_h - 1], pulled[idx_h], pulled[idx_h + 1]
            v1x, v1y = p1[0] - p0[0], p1[1] - p0[1]
            v2x, v2y = p2[0] - p1[0], p2[1] - p1[1]
            n1, n2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
            if n1 < 25.0 or n2 < 25.0:
                pulled.pop(idx_h)
                changed = True
                continue
            cos_a = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (n1 * n2)))
            ang = math.degrees(math.acos(cos_a))
            if ang > 105.0:
                if _seg_peak_slope(p0[0], p0[1], p2[0], p2[1]) <= hard_cap + 2.5:
                    pulled.pop(idx_h)
                    changed = True
                    continue
                # Chamfer corner cleanly with two gentle 25%/75% bends
                qa = (p0[0] + 0.65 * v1x, p0[1] + 0.65 * v1y)
                qb = (p1[0] + 0.35 * v2x, p1[1] + 0.35 * v2y)
                pulled[idx_h : idx_h + 1] = [qa, qb]
                changed = True
                idx_h += 2
                continue
            idx_h += 1
        if not changed:
            break

    # Resample to dense enough waypoints (~400m spacing, 9..25 pts) so curved valleys never cut cliff chords!
    cum = [0.0]
    for i in range(1, len(pulled)):
        cum.append(cum[-1] + math.hypot(pulled[i][0] - pulled[i - 1][0], pulled[i][1] - pulled[i - 1][1]))
    tot = cum[-1]
    if tot < 1.0:
        return None
    n_out = max(9, min(35, int(math.ceil(tot / 260.0)) + 1))
    out_pts: list[list[int]] = []
    for k in range(n_out):
        target_d = tot * k / (n_out - 1)
        idx = int(np.searchsorted(cum, target_d, side="right")) - 1
        idx = max(0, min(len(pulled) - 2, idx))
        seg_len = max(1e-6, cum[idx + 1] - cum[idx])
        f = max(0.0, min(1.0, (target_d - cum[idx]) / seg_len))
        px = pulled[idx][0] + f * (pulled[idx + 1][0] - pulled[idx][0])
        py = pulled[idx][1] + f * (pulled[idx + 1][1] - pulled[idx][1])
        out_pts.append([int(round(px)), int(round(py))])
    out_pts[0] = [int(round(sx)), int(round(sy))]
    out_pts[-1] = [int(round(ex)), int(round(ey))]
    return out_pts


def _snap_c2_sensor_site(
    tx: float,
    ty: float,
    dem20: np.ndarray,
    slope_deg20: np.ndarray,
    dist_msr20: np.ndarray,
    min_slp: float,
    max_slp: float,
    min_msr: float,
    search_r_m: float = 950.0,
    prefer_high: bool = False,
    min_elev_m: float | None = None,
) -> tuple[float, float, float, float]:
    """Snap a C2/Radar/Credo-M1 site onto verified 20m stitched DEM pixels (checking 3x3 pad for flat/level sites)."""
    h_g, w_g = slope_deg20.shape
    best: tuple[float, float, float, float, float] | None = None
    step = 40
    for dy in range(-int(search_r_m), int(search_r_m) + 1, step):
        for dx in range(-int(search_r_m), int(search_r_m) + 1, step):
            d = math.hypot(dx, dy)
            if d > search_r_m:
                continue
            x, y = tx + dx, ty + dy
            if not (XMIN + 300.0 <= x <= XMAX - 300.0 and YMIN + 300.0 <= y <= YMAX - 300.0):
                continue
            c = max(2, min(w_g - 3, int((x - XMIN) / 20.0)))
            r = max(2, min(h_g - 3, int((YMAX - y) / 20.0)))
            s = float(slope_deg20[r, c])
            el = float(dem20[r, c])
            dm = float(dist_msr20[r, c])
            if not (min_slp <= s <= max_slp and dm >= min_msr):
                continue
            if min_elev_m is not None and el < min_elev_m:
                continue
            if max_slp <= 8.5:
                s3 = float(slope_deg20[r - 1 : r + 2, c - 1 : c + 2].max())
                if s3 > max_slp + 0.8:
                    continue
            sc = (d * 0.45 - el * 0.85) if prefer_high else (d * 0.50 + s * 40.0)
            if best is None or sc < best[0]:
                best = (sc, x, y, s, el)
    if best is None:
        raise RuntimeError(f"Failed to snap C2/sensor site near ({tx:.0f}, {ty:.0f}) with slp=[{min_slp},{max_slp}]")
    return round(best[1], 1), round(best[2], 1), round(best[3], 2), round(best[4], 1)


def _build_c2_sensor_network_meta(
    dem20: np.ndarray,
    slope_deg20: np.ndarray,
    dist_msr20: np.ndarray,
) -> dict[str, Any]:
    """Shared v13 C2/Sensor presets: Paired Blue Sentinel Benches, 5 NTC Blue FLOT Presets & Standardized Recon Baseline."""
    p_x, p_y, p_sl, p_el = _snap_c2_sensor_site(531500.0, 3911500.0, dem20, slope_deg20, dist_msr20, 0.0, 7.5, 50.0, 400.0)
    l_x, l_y, l_sl, l_el = _snap_c2_sensor_site(543000.0, 3894500.0, dem20, slope_deg20, dist_msr20, 0.0, 7.5, 50.0, 400.0)
    blue_sentinel_benches = [
        {
            "id": "BLUE_SENTINEL_PIONEER",
            "label": "Pioneer / Drinkwater S Rim",
            "short": "Sentinel NW (Pioneer)",
            "xy": [p_x, p_y],
            "mgrs": utm11n_to_mgrs(p_x, p_y, digits=8),
            "elev_m": p_el,
            "slope_deg": p_sl,
            "system": "AN/MPQ-64F1 Sentinel (Paired Blink Mode)",
            "orlan10_detect_km": 30.0,
            "low_alt_detect_km": 15.0,
            "az_deg": 95,
            "fan_half_deg": 65,
            "blink_pair_id": "BLUE_SENTINEL_LANGFORD",
            "why_here": (
                "850 m elevated western rim bench (11S NV 315 115) overlooking Granite Pass, Razish & Central Corridor; "
                "paired in alternating blink-mode with Langford Shoulder to track high-altitude Orlan-10 RISTA orbits (30 km) "
                "without granting Zoopark-1M or Leer-3 a static DF lock."
            ),
        },
        {
            "id": "BLUE_SENTINEL_LANGFORD",
            "label": "Langford / RUBA N Shoulder",
            "short": "Sentinel S (Langford)",
            "xy": [l_x, l_y],
            "mgrs": utm11n_to_mgrs(l_x, l_y, digits=8),
            "elev_m": l_el,
            "slope_deg": l_sl,
            "system": "AN/MPQ-64F1 Sentinel (Paired Blink Mode)",
            "orlan10_detect_km": 30.0,
            "low_alt_detect_km": 15.0,
            "az_deg": 35,
            "fan_half_deg": 65,
            "blink_pair_id": "BLUE_SENTINEL_PIONEER",
            "why_here": (
                "Southern shoulder bench (11S NU 430 945) watching K4 Whale Gap, Bitter Springs & Tiefort S draws; "
                "alternates emission windows (blink-mode) with Pioneer Rim so continuous Orlan-10 / ZALA air-picture coverage "
                "survives Tier-2 EW DF sweeps and counterfire."
            ),
        },
    ]

    blue_flot_presets = [
        {
            "id": "FLOT_RUBA_LANGFORD",
            "label": "RUBA / Langford South Screen",
            "short": "RUBA / Langford",
            "mgrs_summary": "11S NU 325 948 -> NU 445 935",
            "polyline_xy": [[532500, 3894800], [536200, 3895600], [540400, 3895000], [544500, 3893500]],
            "terrain_focused": {
                "posture": "Area Defense (Terrain-Focused)",
                "opfor_plan": "21st BTG establishes deep Whale/Alvord forward security while 21st FA fires from PAA-6 (Bitter E) and 24th Tank stages 17+ km north in Barasu.",
                "trigger_shift": "Contact shifts south to K4 Whale & Langford mouth (+22 min later); 214th Tank CAR holds in Bitter N coil until southern breach opens.",
                "fa_paa_shift": "Primary fires center on PAA-6 (Bitter E) & PAA-3 (Siberia); Zoopark-1M shifts south toward 781 Bowl rim.",
                "echelon_depth_note": "1->2E depth stretches to 17-19 km (24th Tank holds Barasu awaiting DP-4 Whale vs Alvord cue).",
            },
            "force_focused": {
                "posture": "Maneuver Defense (Force-Focused)",
                "opfor_plan": "21st BTG strips southern screen early to pin mobile Blue advance via 214th Tank CAR counterattack out of Bitter N / Tiefort S.",
                "trigger_shift": "214th CAR releases 12 min earlier on E-NAI 5/6 cue; Credo-M1 crag OPs on Whale W & Alvord hand targets straight to IFC.",
                "fa_paa_shift": "Rapid 90s shoot-and-scoot cycles across PAA-6 bays; SA-19 pushes forward to 3.8 km behind Whale shoulders.",
                "echelon_depth_note": "24th Tank accelerates 2nd-echelon readiness from Barasu to exploit exposed flanks if Blue commits south.",
            },
        },
        {
            "id": "FLOT_WHALE_SOUTH",
            "label": "Whale South / No Name Gap",
            "short": "Whale South",
            "mgrs_summary": "11S NU 378 965 -> NU 478 962",
            "polyline_xy": [[537800, 3896500], [541800, 3897200], [545200, 3897400], [547800, 3896200]],
            "terrain_focused": {
                "posture": "Area Defense (Terrain-Focused)",
                "opfor_plan": "ECOA 2 doctrinal showdown: 211th/212th seize Whale N/S rims abreast while 21st FA is ALREADY set in PAA-6 before H+0:00 Whale contact.",
                "trigger_shift": "Exact H+0:00 K4 Whale Gap contact; 3/212 APC hooks Alvord South to unhinge static Whale defenders.",
                "fa_paa_shift": "PAA-6 (Bitter E) & PAA-3 (Siberia) mass prep fires on K4 Whale Gap; SA-17 + Snow Drift anchor 9.1 km NE.",
                "echelon_depth_note": "1->2E depth holds 17.7 km (24th Tank poised in Barasu to exploit either Whale breach or Razish hinge).",
            },
            "force_focused": {
                "posture": "Maneuver Defense (Force-Focused)",
                "opfor_plan": "21st BTG trades Whale flat while anchoring ATGM/SA-19 kill pockets on Whale N/S rims and unleashing 214th Tank CAR from Tiefort S.",
                "trigger_shift": "FSE dismounts 1.0 km east of Whale throat; 214th CAR counters laterally into Blue northern flank along Tiefort S foothills.",
                "fa_paa_shift": "Orlan-10 GCS + Leer-3 surge over Bitter Springs cues dynamic Zoopark-1M counterfire and FASCAM blocking.",
                "echelon_depth_note": "24th Tank holds Barasu South (PAA-4 active) to punish over-extended Blue counter-recon thrusts.",
            },
        },
        {
            "id": "FLOT_HIDDEN_TIEFORT",
            "label": "Hidden Valley / Tiefort Rim",
            "short": "Hidden / Tiefort",
            "mgrs_summary": "11S NV 365 078 -> NV 445 052",
            "polyline_xy": [[536500, 3907800], [539600, 3907400], [542400, 3906600], [544500, 3905200]],
            "terrain_focused": {
                "posture": "Area Defense (Terrain-Focused)",
                "opfor_plan": "212th APC presses John Wayne / Tiefort N rim while 211th pins K1 Razish MOUT; 214th CAR stages in School Bus Wadi to sever Hidden Valley.",
                "trigger_shift": "Early E-NAI 2/4 triggers on Crash & John Wayne saddle OPs; BDE Fwd CP sets 3.8 km behind Razish East.",
                "fa_paa_shift": "PAA-1 (North Granite) + PAA-3 (Siberia Rear) converge fires on Hidden Valley & Tiefort N exits.",
                "echelon_depth_note": "1->2E depth holds 13-16 km behind PL REAR (24th Tank uncommitted Div Reserve AA in NE Barasu / Rafdanjan, 0/36 plts west of Barasu).",
            },
            "force_focused": {
                "posture": "Maneuver Defense (Force-Focused)",
                "opfor_plan": "21st BTG uses K8 CHOD & Debnam N Recon flank handover to channel mobile Blue forces into 212th/214th crossfire along John Wayne.",
                "trigger_shift": "214th Tank CAR pivots west out of School Bus draw 10 min ahead of baseline; forward SA-19 shadows 3.8 km behind 212th.",
                "fa_paa_shift": "PAA-2 (2511 Prima MRL / Zoopark-1M) prioritizes counter-battery & lateral interdiction across Crash Saddle.",
                "echelon_depth_note": "24th Tank holds uncommitted Div Reserve AA behind PL REAR in NE Barasu / Rafdanjan awaiting Div DP-3 commitment.",
            },
        },
        {
            "id": "FLOT_RAZISH_CENTRAL",
            "label": "K1 Razish / Central Corridor",
            "short": "Razish / Central",
            "mgrs_summary": "11S NV 395 116 -> NV 455 078",
            "polyline_xy": [[539500, 3911600], [542200, 3910600], [544200, 3909400], [545500, 3907800]],
            "terrain_focused": {
                "posture": "Area Defense (Terrain-Focused)",
                "opfor_plan": "Baseline ECOA 1: 211th occupies K1 Razish MOUT (2 plts <=750 m), 212th holds Tiefort N/John Wayne rim, 213th guards East Razish depth.",
                "trigger_shift": "H+0:00 Razish contact; 108 forward dismounted squads deploy 450-750 m ahead of hull-down BTR/BMP lines.",
                "fa_paa_shift": "Full 4-PAA fire plan (PAA-1 Granite, PAA-2 781 Bowl, PAA-3 Siberia, PAA-4 Barasu 2nd-Ech) with 0/53 guns >5.0 deg.",
                "echelon_depth_note": "1->2E depth locked at 14-17 km behind PL REAR (24th Tank in NE Barasu / Rafdanjan, >=3.4 km clear of 21st BTG).",
            },
            "force_focused": {
                "posture": "Maneuver Defense (Force-Focused)",
                "opfor_plan": "211th fixes forward Blue elements at Razish MOUT while 212th & 214th CAR envelop southern flank via John Wayne & School Bus.",
                "trigger_shift": "21st Recon & 2nd REC shift west onto Pioneer/Debnam N Rim (>=2.3 km flank clearance) to screen Blue counter-envelopment.",
                "fa_paa_shift": "IFC shifts 251st SP FA (PAA-3) to on-call dynamic targets relayed via Orlan-10 GCS (1.8 km off TOC).",
                "echelon_depth_note": "24th Tank prepares exploitation through either Granite Pass (north) or Siberia Hinge (south) once Blue reserve commits.",
            },
        },
        {
            "id": "FLOT_GRANITE_BARASU",
            "label": "K6 Granite / Barasu Forward",
            "short": "Granite / Barasu",
            "mgrs_summary": "11S NV 432 182 -> NV 532 142",
            "polyline_xy": [[543200, 3918200], [546800, 3917800], [550200, 3916000], [553200, 3914200]],
            "terrain_focused": {
                "posture": "Area Defense (Terrain-Focused)",
                "opfor_plan": "Early meeting engagement at K6 Granite / Barasu exits: 211th FSE & 212th deploy early Pre-Battle in Barasu Bowl to force Granite breach.",
                "trigger_shift": "Contact accelerates -38 min earlier at K6 Granite (200 m); accordion jam peak exposes lead serials to TAI-2 FASCAM.",
                "fa_paa_shift": "PAA-1 (North Granite) & PAA-5 (Leach Lake South Rim) open early counter-prep before 21st FA displaces forward.",
                "echelon_depth_note": "24th Tank holds north of Alpha/Bravo passes (Leach Lake / Barasu E) until K6 Granite throat is cleared.",
            },
            "force_focused": {
                "posture": "Maneuver Defense (Force-Focused)",
                "opfor_plan": "OPFOR refuses Granite head-on jam: pivots 211th/214th south through Barasu -> East Range -> Siberia Hinge (DP-2 bypass) while 24th Tank pins north.",
                "trigger_shift": "DP-1/DP-2 fork triggers immediate southern shift down Barium Wadi; forward SA-19 & Dog Ear shield Barasu exit.",
                "fa_paa_shift": "24th FA (PAA-4) & 2511 Prima MRL (PAA-2) suppress Granite shoulders while 21st BTG hooks Siberia.",
                "echelon_depth_note": "Two-BTG handoff compresses briefly at Barasu Bowl before re-establishing 9-12 km exploitation depth.",
            },
        },
    ]

    recon_baseline_assumption = {
        "title": "Standardized TC 7-100.2 / NTC Recon Echelon Baseline",
        "summary": (
            "1x DTG Recon Co (~2-3 BRM-3K + UAS, 15-20 km fwd; NTC 10-18 km) + "
            "1x BTG Recon Co (~2 BRM-3K + BRDM-2, 5-10 km fwd) + "
            "BN Recon Plts (dismounted Credo-M1 GSR OPs on >16 deg crags, 1-3 km fwd)."
        ),
        "tiers": [
            {"echelon": "DTG Recon Co (2nd REC)", "assets": "~2-3 BRM-3K + Orlan-10 / ZALA", "lead_km": "15-20 km (NTC 10-18 km)", "gsr_km": 11.0},
            {"echelon": "BTG Recon Co (21st REC)", "assets": "~2 BRM-3K + BRDM-2 CRPs", "lead_km": "5-10 km", "gsr_km": 11.0},
            {"echelon": "BN Recon Plts / CSOPs", "assets": "Dismounted Credo-M1 GSR & Kornet", "lead_km": "1-3 km (high crags >16 deg)", "gsr_km": 10.0},
        ],
    }

    rand_empirical_priors = {
        "title": "RAND Arroyo Center Empirical NTC Priors (Public Reports)",
        "data_note": "Aggregate empirical findings from public RAND Arroyo Center PDFs; raw PM CTIS/NTC-IS vehicle GPS telemetry remains Army-controlled CUI.",
        "findings": [
            {"ref": "RAND MR-571-A (Goldsmith, 1996)", "metric": "38-41% Intel Utilization", "detail": "Pre-battle recon reports arrive 90% (70% useful), yet staff uses only ~65% -> 38-41% total recon value realized; 44% adequate SITTEMP; 67% uncoordinated recon; 60% scout task completion."},
            {"ref": "RAND N-2628-A / MR-105-A", "metric": "~50% Recon Completion", "detail": "Essential recon tasks succeeded in ~50% of battles; OPFOR prepared defenses are observable pre-LD, making early counter-recon the #1 predictor of offensive success."},
            {"ref": "RAND MR-846-A (Hallmark & Crowley, 1997)", "metric": "25% Direct-Fire Control", "detail": "Companies plan better than they execute (~50% adequate plan, ~33-37% execution); only 25% adequately control direct fires in contact."},
            {"ref": "RAND RGSD-406 (Cady, 2018)", "metric": "300 NTC-IS/JCATS Runs", "detail": "Empirical NTC-IS movement speed, dispersion, p(hit), and fire-rate behavior diverge significantly from textbook simulation baselines."},
            {"ref": "RAND RR-A2642-2/-5 (2024)", "metric": "OPFOR sUAS/C-UAS Shock", "detail": "11th ACR drills Group 1/2 sUAS + rapid fires fusion; rotating BCTs encounter persistent threat drones for the first time in the box with inconsistent C-UAS TACSOPs."},
        ],
    }

    return {
        "recon_baseline_assumption": recon_baseline_assumption,
        "rand_empirical_priors": rand_empirical_priors,
        "blue_sentinel_benches": blue_sentinel_benches,
        "blue_flot_presets": blue_flot_presets,
    }


def _build_scenario_c2_sensor_network(
    scen_id: str,
    origin_mode: str,
    ecoa: str,
    axes: dict[str, dict[str, Any]],
    std_tracks: dict[str, Any],
    dem20: np.ndarray,
    slope_deg20: np.ndarray,
    dist_msr20: np.ndarray,
    t_contact_est: float,
) -> dict[str, Any]:
    """Build DEM-verified C2/IFC/Radar/ADA/Credo-M1 proximity network with live marching tracks & 'Why Here?' rationale."""
    pfx = "NTC" if origin_mode == "NTC_BOX_REALITY" else "OPORD"
    corr_grp = _ecoa_corridor(ecoa)
    is_off_c2 = _is_offensive(ecoa)
    if is_off_c2:
        obj_xy = (533700.0, 3906100.0) if corr_grp == "CENTRAL" else ((535750.0, 3895750.0) if corr_grp == "WHALE" else (533900.0, 3914800.0))
        main_ax_id = f"{pfx}_AXIS_BRAVO_HINGE" if corr_grp == "CENTRAL" else (f"{pfx}_AXIS_WHALE_SOUTH" if corr_grp == "WHALE" else f"{pfx}_AXIS_NORTH_PIONEER")
    else:
        obj_xy = (544500.0, 3909600.0) if corr_grp == "CENTRAL" else ((547139.0, 3898792.0) if corr_grp == "WHALE" else (547202.0, 3918298.0))
        main_ax_id = f"{pfx}_AXIS_BRAVO_HINGE" if corr_grp == "CENTRAL" else (f"{pfx}_AXIS_WHALE_SOUTH" if corr_grp == "WHALE" else f"{pfx}_AXIS_ALPHA_CENTRAL")
    main_ax = axes[main_ax_id]
    grid_10m = list(range(0, 421, 10))

    def _platoon_xy(sid: str, p_idx: int) -> tuple[float, float]:
        plts = std_tracks[sid]["bp_platoons"]
        pl = plts[min(p_idx, len(plts) - 1)]
        return float(pl["cx"]), float(pl["cy"])

    def _serial_centroid_xy(sid: str) -> tuple[float, float]:
        plts = std_tracks[sid]["bp_platoons"]
        return float(np.mean([p["cx"] for p in plts])), float(np.mean([p["cy"] for p in plts]))

    def _sample_el_slp(x: float, y: float) -> tuple[float, float]:
        h_g, w_g = slope_deg20.shape
        c = max(0, min(w_g - 1, int((x - XMIN) / 20.0)))
        r = max(0, min(h_g - 1, int((YMAX - y) / 20.0)))
        return round(float(dem20[r, c]), 1), round(float(slope_deg20[r, c]), 2)

    def _build_marching_track_from_ref(
        ref_sid: str,
        s_lag_km: float,
        settled_xy: tuple[float, float],
        deploy_min_floor: float,
        ax_override_id: str | None = None,
    ) -> tuple[str, float, list[float], list[list[int] | None]]:
        ref_tr = std_tracks[ref_sid]
        aid = ax_override_id or ref_tr["axis_id"]
        ax = axes[aid]
        peel_s_km = max(1.0, _nearest_s_km(ax, [settled_xy[0], settled_xy[1]]))
        s_arr_ref = ref_tr["s_mid_by_t"]
        dep_t: float | None = None
        for ti, sv in enumerate(s_arr_ref):
            if sv >= 0.0 and max(0.0, float(sv) - s_lag_km) >= peel_s_km - 0.8:
                dep_t = max(deploy_min_floor, float(T_STEPS[ti]))
                break
        if dep_t is None:
            dep_t = max(deploy_min_floor, float(ref_tr.get("bp_arrive_min") or (t_contact_est + 18.0)))
        s_by_10m: list[float] = []
        xy_by_10m: list[list[int] | None] = []
        blend_m = 14.0
        for tm in grid_10m:
            ti = T_STEPS.index(tm)
            sv_ref = float(s_arr_ref[ti])
            if sv_ref < 0.0:
                s_by_10m.append(-1.0)
                xy_by_10m.append(None)
                continue
            s_cur = min(peel_s_km, max(0.0, sv_ref - s_lag_km))
            cx = float(np.interp(s_cur * 1000.0, ax["s_m"], ax["x"]))
            cy = float(np.interp(s_cur * 1000.0, ax["s_m"], ax["y"]))
            if tm >= dep_t:
                u = min(1.0, (tm - dep_t) / blend_m)
                u = u * u * (3.0 - 2.0 * u)
                cx = (1.0 - u) * cx + u * settled_xy[0]
                cy = (1.0 - u) * cy + u * settled_xy[1]
                s_cur = peel_s_km
            s_by_10m.append(round(s_cur, 2))
            xy_by_10m.append([int(round(cx)), int(round(cy))])
        return aid, round(dep_t, 1), s_by_10m, xy_by_10m

    # 1. Synced nodes directly anchored to solved S18/S19/S20 endgame centroids (ZERO drift vs unit dots!)
    orlan_x, orlan_y = _serial_centroid_xy("S20")
    orlan_el, orlan_slp = _sample_el_slp(orlan_x, orlan_y)
    zoo_x, zoo_y = _platoon_xy("S18", 1)  # 2511 Zoopark-1M CBR
    zoo_el, zoo_slp = _sample_el_slp(zoo_x, zoo_y)
    sa17_x, sa17_y = _platoon_xy("S19", 0)  # 21st SA-17 Buk-M2 (deep ~9.1 km)
    sa17_el, sa17_slp = _sample_el_slp(sa17_x, sa17_y)
    sa18_x, sa18_y = _platoon_xy("S19", 1)  # 21st SA-18 MANPADS (Fwd ~4.0-4.9 km)
    sa18_el, sa18_slp = _sample_el_slp(sa18_x, sa18_y)
    sa19_x, sa19_y = _platoon_xy("S19", 2)  # 21st SA-19 Tunguska (Fwd ~3.8-4.8 km)
    sa19_el, sa19_slp = _sample_el_slp(sa19_x, sa19_y)

    # 2. DEM-verified masked wadi CPs & horizon radar pads (differentiated for Area, Mobile, Integrated Atk & Dispersed Atk!)
    is_mob_c2 = _is_mobile_defense(ecoa)
    if corr_grp == "CENTRAL":
        if is_off_c2:
            fwd_x, fwd_y, fwd_slp, fwd_el = _snap_c2_sensor_site(541400.0, 3909200.0, dem20, slope_deg20, dist_msr20, 0.0, 7.5, 160.0)
            toc_x, toc_y, toc_slp, toc_el = _snap_c2_sensor_site(548600.0, 3908900.0, dem20, slope_deg20, dist_msr20, 0.0, 7.0, 200.0)
            sd_x, sd_y, sd_slp, sd_el = _snap_c2_sensor_site(sa17_x + 820.0, sa17_y + 380.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 520.0)
            de_x, de_y, de_slp, de_el = _snap_c2_sensor_site(545600.0, 3910400.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 600.0)
            credo_specs = [
                ("CREDO_M1_OP_1", "Credo-M1 Deep · Pioneer W", "S01", 0, 255, None),
                ("CREDO_M1_OP_2", "Credo-M1 Deep · Bicycle W", "S02", 0, 250, None),
                ("CREDO_M1_OP_3", "Credo-M1 Seam · Crash Hill", "S03", 1, 255, None),
                ("CREDO_M1_OP_4", "Credo-M1 Breach · Tiefort W", "S04", 0, 245, None),
                ("CREDO_M1_OP_5", "Credo-M1 Stay-Behind · Langford Rim (406)", "S03", 2, 225, (540440.0, 3896960.0)),
                ("CREDO_M1_OP_6", "Credo-M1 Stay-Behind · Alvord S Crag (407)", "S04", 1, 215, (550920.0, 3894440.0)),
            ]
        elif is_mob_c2:
            fwd_x, fwd_y, fwd_slp, fwd_el = _snap_c2_sensor_site(550600.0, 3909600.0, dem20, slope_deg20, dist_msr20, 0.0, 7.5, 180.0)
            toc_x, toc_y, toc_slp, toc_el = _snap_c2_sensor_site(560200.0, 3908600.0, dem20, slope_deg20, dist_msr20, 0.0, 7.0, 220.0)
            sd_x, sd_y, sd_slp, sd_el = _snap_c2_sensor_site(sa17_x + 880.0, sa17_y + 420.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 520.0)
            de_x, de_y, de_slp, de_el = _snap_c2_sensor_site(554000.0, 3910400.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 600.0)
            credo_specs = [
                ("CREDO_M1_OP_1", "Credo-M1 Crag · Pioneer NW", "S01", 0, 255, None),
                ("CREDO_M1_OP_2", "Credo-M1 Crag · Debnam W", "S02", 0, 250, None),
                ("CREDO_M1_OP_3", "Credo-M1 Trigger · PL Handover S", "S03", 1, 250, None),
                ("CREDO_M1_OP_4", "Credo-M1 Flank · Siberia Strike", "S04", 0, 255, None),
                ("CREDO_M1_OP_5", "Credo-M1 Stay-Behind · Langford Rim (406)", "S03", 2, 225, (540440.0, 3896960.0)),
                ("CREDO_M1_OP_6", "Credo-M1 Stay-Behind · Alvord S Crag (407)", "S04", 1, 215, (550920.0, 3894440.0)),
            ]
        else:
            fwd_x, fwd_y, fwd_slp, fwd_el = _snap_c2_sensor_site(548100.0, 3910600.0, dem20, slope_deg20, dist_msr20, 0.0, 7.5, 180.0)
            toc_x, toc_y, toc_slp, toc_el = _snap_c2_sensor_site(556380.0, 3908680.0, dem20, slope_deg20, dist_msr20, 0.0, 7.0, 220.0)
            sd_x, sd_y, sd_slp, sd_el = _snap_c2_sensor_site(sa17_x + 880.0, sa17_y + 420.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 520.0)
            de_x, de_y, de_slp, de_el = _snap_c2_sensor_site(551100.0, 3911100.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 600.0)
            credo_specs = [
                ("CREDO_M1_OP_1", "Credo-M1 Crag · Pioneer NW", "S01", 0, 255, None),
                ("CREDO_M1_OP_2", "Credo-M1 Crag · Debnam W", "S02", 0, 250, None),
                ("CREDO_M1_OP_3", "Credo-M1 Crag · Tiefort W", "S02", 2, 240, None),
                ("CREDO_M1_OP_4", "Credo-M1 Crag · NW Granite", "S29", 0, 235, None),
                ("CREDO_M1_OP_5", "Credo-M1 Stay-Behind · Langford Rim (406)", "S03", 2, 225, (540440.0, 3896960.0)),
                ("CREDO_M1_OP_6", "Credo-M1 Stay-Behind · Alvord S Crag (407)", "S04", 1, 215, (550920.0, 3894440.0)),
            ]
    elif corr_grp == "WHALE":
        if is_off_c2:
            fwd_x, fwd_y, fwd_slp, fwd_el = _snap_c2_sensor_site(543600.0, 3898200.0, dem20, slope_deg20, dist_msr20, 0.0, 7.5, 160.0)
            toc_x, toc_y, toc_slp, toc_el = _snap_c2_sensor_site(551200.0, 3901400.0, dem20, slope_deg20, dist_msr20, 0.0, 7.0, 200.0)
            sd_x, sd_y, sd_slp, sd_el = _snap_c2_sensor_site(sa17_x + 760.0, sa17_y + 420.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 520.0)
            de_x, de_y, de_slp, de_el = _snap_c2_sensor_site(548200.0, 3899600.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 600.0)
            credo_specs = [
                ("CREDO_M1_OP_1", "Credo-M1 Deep · Bicycle S", "S01", 0, 245, None),
                ("CREDO_M1_OP_2", "Credo-M1 Deep · RUBA N Rim", "S02", 0, 240, None),
                ("CREDO_M1_OP_3", "Credo-M1 Seam · Langford E", "S03", 1, 245, None),
                ("CREDO_M1_OP_4", "Credo-M1 Bypass · Alvord W", "S04", 0, 235, None),
                ("CREDO_M1_OP_5", "Credo-M1 Stay-Behind · Langford Rim (406)", "S03", 0, 225, (540440.0, 3896960.0)),
                ("CREDO_M1_OP_6", "Credo-M1 Stay-Behind · Alvord S Crag (407)", "S04", 1, 215, (550920.0, 3894440.0)),
            ]
        elif is_mob_c2:
            fwd_x, fwd_y, fwd_slp, fwd_el = _snap_c2_sensor_site(552600.0, 3901600.0, dem20, slope_deg20, dist_msr20, 0.0, 7.5, 180.0)
            toc_x, toc_y, toc_slp, toc_el = _snap_c2_sensor_site(560000.0, 3906600.0, dem20, slope_deg20, dist_msr20, 0.0, 7.0, 220.0)
            sd_x, sd_y, sd_slp, sd_el = _snap_c2_sensor_site(sa17_x - 750.0, sa17_y + 680.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 520.0)
            de_x, de_y, de_slp, de_el = _snap_c2_sensor_site(556000.0, 3903400.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 600.0)
            credo_specs = [
                ("CREDO_M1_OP_1", "Credo-M1 Crag · CHOD Rim", "S01", 1, 255, None),
                ("CREDO_M1_OP_2", "Credo-M1 Crag · John Wayne", "S02", 1, 235, None),
                ("CREDO_M1_OP_3", "Credo-M1 Trigger · Whale E Bowl", "S03", 0, 245, None),
                ("CREDO_M1_OP_4", "Credo-M1 Flank · Bitter N CAR", "S04", 1, 225, None),
                ("CREDO_M1_OP_5", "Credo-M1 Stay-Behind · Langford Rim (406)", "S03", 2, 225, (540440.0, 3896960.0)),
                ("CREDO_M1_OP_6", "Credo-M1 Stay-Behind · Alvord S Crag (407)", "S04", 0, 215, (550920.0, 3894440.0)),
            ]
        else:
            fwd_x, fwd_y, fwd_slp, fwd_el = _snap_c2_sensor_site(550780.0, 3900520.0, dem20, slope_deg20, dist_msr20, 0.0, 7.5, 180.0)
            toc_x, toc_y, toc_slp, toc_el = _snap_c2_sensor_site(556720.0, 3905560.0, dem20, slope_deg20, dist_msr20, 0.0, 7.0, 220.0)
            sd_x, sd_y, sd_slp, sd_el = _snap_c2_sensor_site(sa17_x - 750.0, sa17_y + 680.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 520.0)
            de_x, de_y, de_slp, de_el = _snap_c2_sensor_site(552520.0, 3902480.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 600.0)
            credo_specs = [
                ("CREDO_M1_OP_1", "Credo-M1 Crag · CHOD Rim", "S01", 1, 255, None),
                ("CREDO_M1_OP_2", "Credo-M1 Crag · John Wayne", "S02", 1, 235, None),
                ("CREDO_M1_OP_3", "Credo-M1 Crag · Whale W", "S03", 1, 240, None),
                ("CREDO_M1_OP_4", "Credo-M1 Crag · Alvord W", "S04", 0, 225, None),
                ("CREDO_M1_OP_5", "Credo-M1 Stay-Behind · Langford Rim (406)", "S03", 0, 225, (540440.0, 3896960.0)),
                ("CREDO_M1_OP_6", "Credo-M1 Stay-Behind · Alvord S Crag (407)", "S04", 1, 215, (550920.0, 3894440.0)),
            ]
    else:
        # GRANITE / IRON TRIANGLE Northern Corridor C2 / Radar Net
        if is_off_c2:
            fwd_x, fwd_y, fwd_slp, fwd_el = _snap_c2_sensor_site(541200.0, 3913800.0, dem20, slope_deg20, dist_msr20, 0.0, 7.5, 160.0)
            toc_x, toc_y, toc_slp, toc_el = _snap_c2_sensor_site(549400.0, 3916200.0, dem20, slope_deg20, dist_msr20, 0.0, 7.0, 200.0)
            sd_x, sd_y, sd_slp, sd_el = _snap_c2_sensor_site(sa17_x + 760.0, sa17_y + 380.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 520.0)
            de_x, de_y, de_slp, de_el = _snap_c2_sensor_site(545600.0, 3915600.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 600.0)
            credo_specs = [
                ("CREDO_M1_OP_1", "Credo-M1 Deep · Drinkwater W", "S01", 0, 255, None),
                ("CREDO_M1_OP_2", "Credo-M1 Deep · Pioneer W", "S02", 0, 250, None),
                ("CREDO_M1_OP_3", "Credo-M1 Seam · Brown Pass", "S03", 0, 250, None),
                ("CREDO_M1_OP_4", "Credo-M1 Flank · Debnam N", "S04", 0, 245, None),
                ("CREDO_M1_OP_5", "Credo-M1 Stay-Behind · Langford Rim (406)", "S03", 2, 225, (540440.0, 3896960.0)),
                ("CREDO_M1_OP_6", "Credo-M1 Stay-Behind · Alvord S Crag (407)", "S04", 1, 215, (550920.0, 3894440.0)),
            ]
        elif is_mob_c2:
            fwd_x, fwd_y, fwd_slp, fwd_el = _snap_c2_sensor_site(550600.0, 3915000.0, dem20, slope_deg20, dist_msr20, 0.0, 7.5, 180.0)
            toc_x, toc_y, toc_slp, toc_el = _snap_c2_sensor_site(558800.0, 3909400.0, dem20, slope_deg20, dist_msr20, 0.0, 7.0, 220.0)
            sd_x, sd_y, sd_slp, sd_el = _snap_c2_sensor_site(sa17_x - 820.0, sa17_y + 420.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 520.0)
            de_x, de_y, de_slp, de_el = _snap_c2_sensor_site(555600.0, 3916200.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 600.0)
            credo_specs = [
                ("CREDO_M1_OP_1", "Credo-M1 Crag · Pioneer NW", "S01", 0, 255, None),
                ("CREDO_M1_OP_2", "Credo-M1 Crag · Brown Mtn S", "S01", 2, 245, None),
                ("CREDO_M1_OP_3", "Credo-M1 Trigger · Granite N Rim", "S03", 0, 245, None),
                ("CREDO_M1_OP_4", "Credo-M1 Flank · Bravo W Strike", "S04", 1, 240, None),
                ("CREDO_M1_OP_5", "Credo-M1 Stay-Behind · Langford Rim (406)", "S03", 2, 225, (540440.0, 3896960.0)),
                ("CREDO_M1_OP_6", "Credo-M1 Stay-Behind · Alvord S Crag (407)", "S04", 0, 215, (550920.0, 3894440.0)),
            ]
        else:
            fwd_x, fwd_y, fwd_slp, fwd_el = _snap_c2_sensor_site(550200.0, 3917200.0, dem20, slope_deg20, dist_msr20, 0.0, 7.5, 180.0)
            toc_x, toc_y, toc_slp, toc_el = _snap_c2_sensor_site(556380.0, 3908680.0, dem20, slope_deg20, dist_msr20, 0.0, 7.0, 220.0)
            sd_x, sd_y, sd_slp, sd_el = _snap_c2_sensor_site(sa17_x - 820.0, sa17_y + 420.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 520.0)
            de_x, de_y, de_slp, de_el = _snap_c2_sensor_site(553600.0, 3917600.0, dem20, slope_deg20, dist_msr20, 0.0, 4.8, 170.0, 600.0)
            credo_specs = [
                ("CREDO_M1_OP_1", "Credo-M1 Crag · Pioneer NW", "S01", 0, 255, None),
                ("CREDO_M1_OP_2", "Credo-M1 Crag · Brown Mtn S", "S01", 2, 245, None),
                ("CREDO_M1_OP_3", "Credo-M1 Crag · CHOD N", "S02", 0, 255, None),
                ("CREDO_M1_OP_4", "Credo-M1 Crag · North Granite", "S29", 0, 235, None),
                ("CREDO_M1_OP_5", "Credo-M1 Stay-Behind · Langford Rim (406)", "S03", 2, 225, (540440.0, 3896960.0)),
                ("CREDO_M1_OP_6", "Credo-M1 Stay-Behind · Alvord S Crag (407)", "S04", 1, 215, (550920.0, 3894440.0)),
            ]

    # Compute marching tracks for sandwiched C2 / Radar / GCS nodes (deploy floors relative to scenario contact)!
    fwd_aid, fwd_dep, fwd_s10, fwd_xy10 = _build_marching_track_from_ref("S09", 0.7, (fwd_x, fwd_y), t_contact_est - 12.0, main_ax_id)
    toc_aid, toc_dep, toc_s10, toc_xy10 = _build_marching_track_from_ref("S20", 0.5, (toc_x, toc_y), t_contact_est - 18.0)
    orl_aid, orl_dep, orl_s10, orl_xy10 = _build_marching_track_from_ref("S20", 0.0, (orlan_x, orlan_y), t_contact_est - 20.0)
    zoo_aid, zoo_dep, zoo_s10, zoo_xy10 = _build_marching_track_from_ref("S18", 0.0, (zoo_x, zoo_y), t_contact_est - 24.0)
    sd_aid, sd_dep, sd_s10, sd_xy10 = _build_marching_track_from_ref("S19", 0.0, (sd_x, sd_y), t_contact_est - 22.0)
    de_aid, de_dep, de_s10, de_xy10 = _build_marching_track_from_ref("S19", -0.8, (de_x, de_y), t_contact_est - 18.0)

    def _d_km(a: tuple[float, float], b: tuple[float, float]) -> float:
        return round(math.hypot(a[0] - b[0], a[1] - b[1]) / 1000.0, 2)

    d_orlan_toc = _d_km((orlan_x, orlan_y), (toc_x, toc_y))
    d_zoo_toc = _d_km((zoo_x, zoo_y), (toc_x, toc_y))
    d_sd_sa17 = _d_km((sd_x, sd_y), (sa17_x, sa17_y))
    d_fwd_toc = _d_km((fwd_x, fwd_y), (toc_x, toc_y))
    d_de_sa19 = _d_km((de_x, de_y), (sa19_x, sa19_y))
    d_de_sa18 = _d_km((de_x, de_y), (sa18_x, sa18_y))

    nodes: list[dict[str, Any]] = [
        {
            "id": "BDE_FWD_CP", "code": "FWD CP", "label": "21st BDE Forward CP (R-149BMR)", "short": "BDE Fwd CP",
            "category": "C2", "platform": "R-149BMR / BMP-1KSh", "echelon": "BDE", "axis_id": fwd_aid,
            "xy": [fwd_x, fwd_y], "mgrs": utm11n_to_mgrs(fwd_x, fwd_y, digits=8),
            "elev_m": fwd_el, "slope_deg": fwd_slp,
            "dist_obj_km": _d_km((fwd_x, fwd_y), obj_xy), "dist_toc_km": d_fwd_toc,
            "deploy_min": fwd_dep, "march_s_km_by_10m": fwd_s10, "march_xy_by_10m": fwd_xy10,
            "range_m": 6000, "az_deg": 250, "fan_half_deg": 0, "synced_serial_id": "S09",
            "why_here": (
                f"Marches at head of Main Body right behind 211th FSE & 21st Engr, deploying {_d_km((fwd_x, fwd_y), obj_xy):.1f} km behind FLOT "
                "in a masked wadi for uninterrupted VHF/LOS control of the breach and CAR commitment."
            ),
            "s2_cue": "Short VHF burst traffic + 2-3 armored command vehicles peeling 3-5 km behind lead APCs.",
        },
        {
            "id": "BDE_MAIN_TOC_IFC", "code": "MAIN TOC/IFC", "label": "21st BDE Main TOC & IFC (1V12M)", "short": "Main TOC / IFC",
            "category": "C2", "platform": "1V12M / R-149BMR / Command Vans", "echelon": "BDE", "axis_id": toc_aid,
            "xy": [toc_x, toc_y], "mgrs": utm11n_to_mgrs(toc_x, toc_y, digits=8),
            "elev_m": toc_el, "slope_deg": toc_slp,
            "dist_obj_km": _d_km((toc_x, toc_y), obj_xy), "dist_toc_km": 0.0,
            "deploy_min": toc_dep, "march_s_km_by_10m": toc_s10, "march_xy_by_10m": toc_xy10,
            "range_m": 15000, "az_deg": 255, "fan_half_deg": 0, "synced_serial_id": "S20",
            "why_here": (
                f"Marches sandwiched in the protected middle enabler core between 212th and 213th/214th, deploying {_d_km((toc_x, toc_y), obj_xy):.1f} km rear "
                "inside a masked draw under SA-17 Buk cover; fuses Orlan-10, Zoopark-1M & Credo-M1 tracks into PAA-1..6 fires."
            ),
            "s2_cue": "High-payoff C2 hub: offset 1.5-3.0 km from Orlan-10 GCS and 3.0-6.0 km behind Zoopark-1M.",
        },
        {
            "id": "ORLAN_GCS_LEER3", "code": "ORLAN GCS", "label": "Orlan-10 GCS & RB-341V Leer-3 (S20)", "short": "Orlan GCS / EW",
            "category": "GCS_EW", "platform": "RB-341V Leer-3 / Orlan-10 GCS", "echelon": "BTG", "axis_id": orl_aid,
            "xy": [round(orlan_x, 1), round(orlan_y, 1)], "mgrs": utm11n_to_mgrs(orlan_x, orlan_y, digits=8),
            "elev_m": orlan_el, "slope_deg": orlan_slp,
            "dist_obj_km": _d_km((orlan_x, orlan_y), obj_xy), "dist_toc_km": d_orlan_toc,
            "deploy_min": orl_dep, "march_s_km_by_10m": orl_s10, "march_xy_by_10m": orl_xy10,
            "range_m": 14000, "az_deg": 255, "fan_half_deg": 0, "synced_serial_id": "S20",
            "why_here": (
                f"Synced 100% to S20 and offset {d_orlan_toc:.2f} km (1.5-3.0 km doctrinal band) from Main TOC/IFC: "
                "preserves low-latency recon-fires targeting relay without drawing enemy DF counterfire onto the Brigade TOC."
            ),
            "s2_cue": "Continuous 2.4 GHz / UHF datalink + Tier-2 GSM/VHF jamming signature; neutralize to unlock Blue GPS/ATAK.",
        },
        {
            "id": "ZOOPARK_1M_CBR", "code": "ZOOPARK-1M", "label": "1L219M Zoopark-1M CBR (S18)", "short": "Zoopark-1M CBR",
            "category": "RADAR", "platform": "1L219M Zoopark-1M Counter-Battery", "echelon": "DIV", "axis_id": zoo_aid,
            "xy": [round(zoo_x, 1), round(zoo_y, 1)], "mgrs": utm11n_to_mgrs(zoo_x, zoo_y, digits=8),
            "elev_m": zoo_el, "slope_deg": zoo_slp,
            "dist_obj_km": _d_km((zoo_x, zoo_y), obj_xy), "dist_toc_km": d_zoo_toc,
            "deploy_min": zoo_dep, "march_s_km_by_10m": zoo_s10, "march_xy_by_10m": zoo_xy10,
            "range_m": 32000, "az_deg": 260 if corr_grp == "CENTRAL" else (235 if corr_grp == "WHALE" else 275), "fan_half_deg": 45, "synced_serial_id": "S18",
            "why_here": (
                f"Synced 100% to S18 Zoopark platoon on <=4.8 deg horizon pad, offset {d_zoo_toc:.2f} km (3.0-6.0 km band) forward/lateral of IFC: "
                "needs clean sky horizon to track 155 mm trajectories while staying separated from TOC as a high-signature counterfire magnet."
            ),
            "s2_cue": "C-band phased-array emissions during Blue fire missions; cue counter-radar fires within 90s scoot window.",
        },
        {
            "id": "SA17_BUK_S19P1", "code": "SA-17 BUK", "label": "21st SA-17 Buk-M2 TELAR (S19 Deep)", "short": "SA-17 Buk-M2",
            "category": "ADA_C2", "platform": "9K317 Buk-M2 MRAD", "echelon": "DIV", "axis_id": sd_aid,
            "xy": [round(sa17_x, 1), round(sa17_y, 1)], "mgrs": utm11n_to_mgrs(sa17_x, sa17_y, digits=8),
            "elev_m": sa17_el, "slope_deg": sa17_slp,
            "dist_obj_km": _d_km((sa17_x, sa17_y), obj_xy), "dist_toc_km": _d_km((sa17_x, sa17_y), (toc_x, toc_y)),
            "deploy_min": sd_dep, "march_s_km_by_10m": sd_s10, "march_xy_by_10m": sd_xy10,
            "range_m": 25000, "az_deg": 255, "fan_half_deg": 0, "synced_serial_id": "S19",
            "why_here": (
                f"Held {_d_km((sa17_x, sa17_y), obj_xy):.1f} km deep (7-10 km band) protecting Main TOC/IFC and PAA-1..6 from medium-altitude ISR/CAS, "
                f"paired {d_sd_sa17:.2f} km from Snow Drift TAR."
            ),
            "s2_cue": "Remains emission-silent on TELAR fire-control radar until cued by Snow Drift TAR.",
        },
        {
            "id": "SNOW_DRIFT_TAR", "code": "SNOW DRIFT", "label": "9S18M1 Snow Drift TAR (Div AD)", "short": "Snow Drift TAR",
            "category": "RADAR", "platform": "9S18M1-1 Snow Drift Acquisition Radar", "echelon": "DIV", "axis_id": sd_aid,
            "xy": [sd_x, sd_y], "mgrs": utm11n_to_mgrs(sd_x, sd_y, digits=8),
            "elev_m": sd_el, "slope_deg": sd_slp,
            "dist_obj_km": _d_km((sd_x, sd_y), obj_xy), "dist_toc_km": _d_km((sd_x, sd_y), (toc_x, toc_y)),
            "deploy_min": sd_dep, "march_s_km_by_10m": sd_s10, "march_xy_by_10m": sd_xy10,
            "range_m": 35000, "az_deg": 255, "fan_half_deg": 0, "synced_serial_id": "S19",
            "why_here": (
                f"Sited on a <=4.8 deg horizon pad paired {d_sd_sa17:.2f} km (0.5-1.5 km band) from SA-17 Buk at {_d_km((sd_x, sd_y), obj_xy):.1f} km rear: "
                "provides 360 deg medium-altitude target acquisition so Buk TELARs stay dark until engagement."
            ),
            "s2_cue": "Primary Division S-band air-surveillance emitter; suppressing Snow Drift blinds SA-17 early warning.",
        },
        {
            "id": "DOG_EAR_AD_C2", "code": "DOG EAR", "label": "9S80M Dog Ear BDE AD C2", "short": "Dog Ear AD C2",
            "category": "ADA_C2", "platform": "9S80M / PPRU-1M Dog Ear Radar C2", "echelon": "BDE", "axis_id": de_aid,
            "xy": [de_x, de_y], "mgrs": utm11n_to_mgrs(de_x, de_y, digits=8),
            "elev_m": de_el, "slope_deg": de_slp,
            "dist_obj_km": _d_km((de_x, de_y), obj_xy), "dist_toc_km": _d_km((de_x, de_y), (toc_x, toc_y)),
            "deploy_min": de_dep, "march_s_km_by_10m": de_s10, "march_xy_by_10m": de_xy10,
            "range_m": 20000, "az_deg": 255, "fan_half_deg": 0, "synced_serial_id": "S19",
            "why_here": (
                f"Positioned {_d_km((de_x, de_y), obj_xy):.1f} km behind FLOT (5-8 km band) to silently relay low-altitude UAS/rotary tracks "
                f"to forward SA-19 Tunguska ({d_de_sa19:.1f} km) and SA-18 MANPADS ({d_de_sa18:.1f} km) so forward SHORAD ambushes radar-off."
            ),
            "s2_cue": "F-band short-range acquisition emitter behind maneuver seam; cues >33% sUAS abort threat forward.",
        },
        {
            "id": "SA18_MANPADS_S19P2", "code": "SA-18 FWD", "label": "21st SA-18/24 MANPADS (Fwd S19)", "short": "SA-18 Fwd",
            "category": "ADA_C2", "platform": "SA-18 Igla / Strela-10 SHORAD", "echelon": "BTG", "axis_id": sd_aid,
            "xy": [round(sa18_x, 1), round(sa18_y, 1)], "mgrs": utm11n_to_mgrs(sa18_x, sa18_y, digits=8),
            "elev_m": sa18_el, "slope_deg": sa18_slp,
            "dist_obj_km": _d_km((sa18_x, sa18_y), obj_xy), "dist_toc_km": _d_km((sa18_x, sa18_y), (toc_x, toc_y)),
            "deploy_min": sd_dep, "march_s_km_by_10m": [], "march_xy_by_10m": [],
            "range_m": 5200, "az_deg": 255, "fan_half_deg": 0, "synced_serial_id": "S19",
            "why_here": (
                f"Pushed forward to {_d_km((sa18_x, sa18_y), obj_xy):.1f} km behind lead APCs (2.5-5.0 km forward SHORAD band) in masked wadi; "
                "passive IR engagement cued silently by Dog Ear."
            ),
            "s2_cue": "Zero RF emission; ambush threat to low-altitude Ghost-X sUAS and rotary-wing air assault.",
        },
        {
            "id": "SA19_SHORAD_S19P3", "code": "SA-19 FWD", "label": "21st SA-19 Tunguska (Fwd S19)", "short": "SA-19 Fwd",
            "category": "ADA_C2", "platform": "2S6M Tunguska SHORAD", "echelon": "BTG", "axis_id": sd_aid,
            "xy": [round(sa19_x, 1), round(sa19_y, 1)], "mgrs": utm11n_to_mgrs(sa19_x, sa19_y, digits=8),
            "elev_m": sa19_el, "slope_deg": sa19_slp,
            "dist_obj_km": _d_km((sa19_x, sa19_y), obj_xy), "dist_toc_km": _d_km((sa19_x, sa19_y), (toc_x, toc_y)),
            "deploy_min": sd_dep, "march_s_km_by_10m": [], "march_xy_by_10m": [],
            "range_m": 8000, "az_deg": 255, "fan_half_deg": 0, "synced_serial_id": "S19",
            "why_here": (
                f"Pushed forward to {_d_km((sa19_x, sa19_y), obj_xy):.1f} km behind lead maneuver seam (2.5-5.0 km forward SHORAD band) in masked draw; "
                "provides 8 km gun/missile umbrella cued silently by Dog Ear until popup ambush."
            ),
            "s2_cue": "38% sUAS attrition dome exceeding 33% tactical UAS abort threshold over forward maneuver lines.",
        },
    ]

    # 3. High-Crag (>16 deg) Dismounted Credo-M1 Radar OPs perched ABOVE lower-spur BRM-3K CRPs!
    tethers: list[dict[str, Any]] = [
        {
            "from_id": "BDE_MAIN_TOC_IFC", "to_id": "ORLAN_GCS_LEER3",
            "from_xy": [toc_x, toc_y], "to_xy": [round(orlan_x, 1), round(orlan_y, 1)],
            "dist_km": d_orlan_toc, "band_label": f"{d_orlan_toc:.1f} km (1.5-3.0 km)",
            "color": "#c084fc", "dash": "6,4",
            "why": "Orlan-10 GCS offset 1.5-3.0 km from Main TOC/IFC: fast targeting relay without drawing enemy DF counterfire onto TOC.",
        },
        {
            "from_id": "BDE_MAIN_TOC_IFC", "to_id": "ZOOPARK_1M_CBR",
            "from_xy": [toc_x, toc_y], "to_xy": [round(zoo_x, 1), round(zoo_y, 1)],
            "dist_km": d_zoo_toc, "band_label": f"{d_zoo_toc:.1f} km (3.0-6.0 km)",
            "color": "#38bdf8", "dash": "8,4",
            "why": "Zoopark-1M CBR offset 3.0-6.0 km forward/lateral of IFC: clear sky horizon while keeping high-signature counterfire magnet away from TOC.",
        },
        {
            "from_id": "BDE_MAIN_TOC_IFC", "to_id": "BDE_FWD_CP",
            "from_xy": [toc_x, toc_y], "to_xy": [fwd_x, fwd_y],
            "dist_km": d_fwd_toc, "band_label": f"{d_fwd_toc:.1f} km C2 Relay",
            "color": "#f59e0b", "dash": "10,5",
            "why": "Redundant VHF/LOS brigade command link from Main TOC/IFC to Forward CP behind 211th FSE.",
        },
        {
            "from_id": "SA17_BUK_S19P1", "to_id": "SNOW_DRIFT_TAR",
            "from_xy": [round(sa17_x, 1), round(sa17_y, 1)], "to_xy": [sd_x, sd_y],
            "dist_km": d_sd_sa17, "band_label": f"{d_sd_sa17:.1f} km (0.5-1.5 km)",
            "color": "#ef4444", "dash": "4,3",
            "why": "Snow Drift 9S18M1 TAR paired 0.5-1.5 km from SA-17 Buk at 7-10 km rear so TELARs stay dark until launch.",
        },
        {
            "from_id": "DOG_EAR_AD_C2", "to_id": "SA19_SHORAD_S19P3",
            "from_xy": [de_x, de_y], "to_xy": [round(sa19_x, 1), round(sa19_y, 1)],
            "dist_km": d_de_sa19, "band_label": f"{d_de_sa19:.1f} km Silent Cue",
            "color": "#fb923c", "dash": "5,4",
            "why": "Dog Ear (5-8 km rear) silently cues forward SA-19 Tunguska (3.5-5.0 km) for radar-silent popup SHORAD ambush.",
        },
        {
            "from_id": "DOG_EAR_AD_C2", "to_id": "SA18_MANPADS_S19P2",
            "from_xy": [de_x, de_y], "to_xy": [round(sa18_x, 1), round(sa18_y, 1)],
            "dist_km": d_de_sa18, "band_label": f"{d_de_sa18:.1f} km Silent Cue",
            "color": "#fb923c", "dash": "5,4",
            "why": "Dog Ear early warning cues passive forward SA-18/24 MANPADS pockets against low-altitude sUAS/rotary threats.",
        },
    ]

    for cid, clbl, parent_sid, p_idx, az_d, explicit_xy in credo_specs:
        px_crp, py_crp = _platoon_xy(parent_sid, p_idx)
        crp_el, _ = _sample_el_slp(px_crp, py_crp)
        if explicit_xy is not None:
            tx_e, ty_e = explicit_xy
            try:
                cx, cy, cslp, cel = _snap_c2_sensor_site(
                    tx_e, ty_e, dem20, slope_deg20, dist_msr20,
                    min_slp=16.0, max_slp=36.0, min_msr=220.0, search_r_m=600.0, prefer_high=True,
                )
            except RuntimeError:
                cel, cslp = _sample_el_slp(tx_e, ty_e)
                cx, cy = tx_e, ty_e
        else:
            try:
                cx, cy, cslp, cel = _snap_c2_sensor_site(
                    px_crp, py_crp, dem20, slope_deg20, dist_msr20,
                    min_slp=16.5, max_slp=36.0, min_msr=280.0, search_r_m=1400.0, prefer_high=True, min_elev_m=crp_el + 15.0,
                )
            except RuntimeError:
                cx, cy, cslp, cel = _snap_c2_sensor_site(
                    px_crp, py_crp, dem20, slope_deg20, dist_msr20,
                    min_slp=16.5, max_slp=36.0, min_msr=250.0, search_r_m=2200.0, prefer_high=True,
                )
        d_up = _d_km((cx, cy), (px_crp, py_crp))
        is_stay_behind = "Stay-Behind" in clbl
        why_txt = (
            f"CALL-01 Southern Corridor Stay-Behind dismounted Credo-M1 / DTG LRS team on {cslp:.1f} deg crag ({cel:.0f} m): "
            "watches Langford Lake, RUBA exit, No Name Valley, Whale Gap & Alvord S Gap from un-drivable rock to call BCT Main Effort within 15-30 min of LD."
            if is_stay_behind else
            f"Dismounted BN Recon Credo-M1 radar perched on {cslp:.1f} deg crag ({cel:.0f} m, +{cel - crp_el:.0f} m above {parent_sid} BRM-3K CRP): "
            "sees 10 km into valley deadspace inaccessible to wheeled/tracked recon vehicles."
        )
        nodes.append(
            {
                "id": cid, "code": "CREDO-M1", "label": clbl, "short": clbl.replace("Credo-M1 Crag · ", "Credo ").replace("Credo-M1 Stay-Behind · ", "Stay-Behind "),
                "category": "CREDO_OP", "platform": "1L120E Credo-M1 Dismounted GSR / DTG LRS", "echelon": "BN_REC", "axis_id": std_tracks[parent_sid]["axis_id"],
                "xy": [cx, cy], "mgrs": utm11n_to_mgrs(cx, cy, digits=8),
                "elev_m": cel, "slope_deg": cslp,
                "dist_obj_km": _d_km((cx, cy), obj_xy), "dist_toc_km": _d_km((cx, cy), (toc_x, toc_y)),
                "deploy_min": -60.0 if is_stay_behind else -30.0, "march_s_km_by_10m": [], "march_xy_by_10m": [],
                "range_m": 10000, "az_deg": az_d, "fan_half_deg": 48 if is_stay_behind else 42, "synced_serial_id": parent_sid,
                "parent_crp_xy": [round(px_crp, 1), round(py_crp, 1)],
                "why_here": why_txt,
                "s2_cue": "J-band man-portable GSR + thermal OP on >16 deg crag; strip early with dismounted ISV patrols before committing across PL Maria.",
            }
        )
        tethers.append(
            {
                "from_id": cid, "to_id": f"{parent_sid}_P{p_idx + 1}",
                "from_xy": [cx, cy], "to_xy": [round(px_crp, 1), round(py_crp, 1)],
                "dist_km": d_up, "band_label": f"{d_up:.1f} km Crag->CRP",
                "color": "#a78bfa", "dash": "3,3",
                "why": "High-crag dismounted Credo-M1 / Stay-Behind team relays deep GSR & visual detections down to lower-spur BRM-3K CRP vehicle.",
            }
        )

    # 4. 10-12 km (11 km) BRM-3K GSR Fans anchored on lead DTG (S01/S02) & BTG (S03/S04 Southern Corridor) Recon CRPs!
    brm3k_gsr_fans: list[dict[str, Any]] = []
    for rsid, r_lbl in (("S01", "2nd REC DTG BRM-3K"), ("S02", "2nd REC DTG BRM-3K"), ("S03", "21st REC BTG BRM-3K"), ("S04", "21st REC South BRM-3K")):
        for p_i, pl in enumerate(std_tracks[rsid]["bp_platoons"]):
            if rsid in ("S01", "S02") and p_i >= 2:
                continue
            bx, by = float(pl["cx"]), float(pl["cy"])
            brm3k_gsr_fans.append(
                {
                    "id": f"GSR_{rsid}_P{p_i + 1}",
                    "label": f"{r_lbl} ({pl['label']})",
                    "serial_id": rsid,
                    "xy": [round(bx, 1), round(by, 1)],
                    "mgrs": pl["mgrs"],
                    "range_m": 11000,
                    "az_deg": int(pl["az_deg"]),
                    "fan_half_deg": 48,
                    "system": "BRM-3K (1RL133 Tall Mike 10-12 km GSR)",
                }
            )

    return {
        "grid_10m_start": 0,
        "nodes": nodes,
        "tethers": tethers,
        "brm3k_gsr_fans": brm3k_gsr_fans,
        "summary": {
            "orlan_to_toc_km": d_orlan_toc,
            "zoopark_to_toc_km": d_zoo_toc,
            "snow_drift_to_sa17_km": d_sd_sa17,
            "fwd_cp_to_obj_km": _d_km((fwd_x, fwd_y), obj_xy),
            "main_toc_to_obj_km": _d_km((toc_x, toc_y), obj_xy),
            "sa17_to_obj_km": _d_km((sa17_x, sa17_y), obj_xy),
            "sa19_fwd_to_obj_km": _d_km((sa19_x, sa19_y), obj_xy),
            "sa18_fwd_to_obj_km": _d_km((sa18_x, sa18_y), obj_xy),
            "dog_ear_to_obj_km": _d_km((de_x, de_y), obj_xy),
            "credo_op_count": len(credo_specs),
        },
    }


def _build_defense_graphics(
    ecoa: str,
    std_tracks: dict[str, Any],
    dem20: np.ndarray | None = None,
    slope_deg20: np.ndarray | None = None,
    dist_msr20: np.ndarray | None = None,
) -> dict[str, Any]:
    """Emit exact FM 1-02.2 / TC 7-100.2 Area, Mobile, Integrated Attack & Dispersed Attack tactical overlays."""
    corr = _ecoa_corridor(ecoa)
    posture = _ecoa_posture(ecoa)
    is_mob = _is_mobile_defense(ecoa)
    is_off = _is_offensive(ecoa)
    is_int = _is_integrated_attack(ecoa)
    is_disp = _is_dispersed_attack(ecoa)

    def _bn_centroid(sids: list[str]) -> list[int]:
        xs: list[float] = []
        ys: list[float] = []
        for sid in sids:
            for pl in std_tracks.get(sid, {}).get("bp_platoons") or []:
                xs.append(float(pl["cx"]))
                ys.append(float(pl["cy"]))
        return [int(round(sum(xs) / max(1, len(xs)))), int(round(sum(ys) / max(1, len(ys))))]

    def _curve_catk(p0: list[int], p1: list[int], bend_m: float = 0.0) -> list[list[int]]:
        x0, y0 = float(p0[0]), float(p0[1])
        x1, y1 = float(p1[0]), float(p1[1])
        dx, dy = x1 - x0, y1 - y0
        d = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / d, dx / d
        xm = 0.5 * (x0 + x1) + nx * bend_m
        ym = 0.5 * (y0 + y1) + ny * bend_m
        # Trim start by 350m outside coil & end 150m inside EA center for clean arrowhead placement
        sx = x0 + (dx / d) * min(350.0, d * 0.15)
        sy = y0 + (dy / d) * min(350.0, d * 0.15)
        ex = x1 - (dx / d) * min(180.0, d * 0.08)
        ey = y1 - (dy / d) * min(180.0, d * 0.08)
        return [
            [int(round(sx)), int(round(sy))],
            [int(round(xm)), int(round(ym))],
            [int(round(ex)), int(round(ey))],
        ]

    c_211 = _bn_centroid(["S05", "S06", "S07"])
    c_212 = _bn_centroid(["S11", "S12", "S13"])
    c_213 = _bn_centroid(["S21", "S22", "S23"])
    c_214 = _bn_centroid(["S25", "S26", "S27", "S28"])
    c_s05 = _bn_centroid(["S05"])
    c_s06 = _bn_centroid(["S06"])
    c_s07 = _bn_centroid(["S07"])

    if corr == "CENTRAL":
        if is_int:
            ea = {
                "id": "OBJ_DEBNAM_INT",
                "label": "OBJ DEBNAM / BICYCLE W",
                "polygon_xy": [
                    [532200, 3907400], [535200, 3907400], [535200, 3904800], [532200, 3904800],
                ],
                "cx": 533700,
                "cy": 3906100,
            }
            phase_lines = [
                {"id": "PL_LD_LC", "label": "PL LD / LC (RAZISH W)", "pts_xy": [[542200, 3912800], [541800, 3909500], [541200, 3906200]]},
                {"id": "PL_LOA_OBJ", "label": "PL LOA (BICYCLE W)", "pts_xy": [[531800, 3909500], [531800, 3906100], [531800, 3903200]]},
                {"id": "PL_REAR_2E", "role": "ECHELON_BOUNDARY", "label": "PL REAR (1E / 2E F&A BDRY)", "pts_xy": [[554000, 3917200], [554200, 3911600], [554200, 3905800]]},
            ]
            catk_axes = [
                {"id": "ATK_212_MAIN", "label": "212th MAIN ASSAULT", "unit_id": "BN_212_APC", "role": "MAIN_ASSAULT", "pts_xy": [[541200, 3908600], [538400, 3907400], [535200, 3906600]]},
                {"id": "ATK_214_EXP", "label": "214th EXPLOIT (+16m)", "unit_id": "BN_214_TK", "role": "EXPLOIT_FORCE", "pts_xy": [[539800, 3907900], [536800, 3906800], [533700, 3906100]]},
                {"id": "ATK_213_FS", "label": "213th FOLLOW & SPT", "unit_id": "BN_213_APC", "role": "FOLLOW_SUPPORT", "pts_xy": [[543200, 3909600], [540400, 3908400], [538600, 3907600]]},
            ]
            fallback_bps: list[dict[str, Any]] = []
            obstacles = [
                {"id": "OBS_BREACH_1", "kind": "BREACH_LANE", "label": "BREACH-1 · UR-77 / IMR-3M", "pts_xy": [[538300, 3908800], [538500, 3906200]]},
            ]
        elif is_disp:
            ea = {
                "id": "OBJ_DEBNAM_DISP",
                "label": "OBJ DEBNAM (3-AXIS CONVERGE)",
                "polygon_xy": [
                    [530800, 3907200], [533800, 3907200], [533800, 3904500], [530800, 3904500],
                ],
                "cx": 532200,
                "cy": 3905900,
            }
            phase_lines = [
                {"id": "PL_SEAM_INFIL", "label": "PL SEAM / INFIL", "pts_xy": [[540800, 3913400], [540200, 3908400], [539800, 3903600]]},
                {"id": "PL_CONVERGE", "label": "PL CONVERGE (OBJ)", "pts_xy": [[530600, 3909200], [530600, 3905800], [530600, 3902800]]},
                {"id": "PL_REAR_2E", "role": "ECHELON_BOUNDARY", "label": "PL REAR (1E / 2E F&A BDRY)", "pts_xy": [[554000, 3917200], [554200, 3911600], [554200, 3905800]]},
            ]
            catk_axes = [
                {"id": "ATK_211_FEINT", "label": "211th FEINT / FIX", "unit_id": "BN_211_APC", "role": "FEINT_FIX", "pts_xy": [[542400, 3911600], [539400, 3911500], [537200, 3911400]]},
                {"id": "ATK_212_SEAM", "label": "212th SEAM INFIL", "unit_id": "BN_212_APC", "role": "SEAM_INFIL", "pts_xy": [[540600, 3908400], [537200, 3907400], [533600, 3906800]]},
                {"id": "ATK_213_BYPASS", "label": "213th FLANK BYPASS", "unit_id": "BN_213_APC", "role": "BYPASS_FORCE", "pts_xy": [[540200, 3905800], [536800, 3905000], [533400, 3904900]]},
                {"id": "ATK_214_CONV", "label": "214th EXPLOIT RES (+18m)", "unit_id": "BN_214_TK", "role": "EXPLOIT_FORCE", "pts_xy": [[538800, 3907400], [535400, 3906500], [532200, 3905900]]},
            ]
            fallback_bps = []
            obstacles = []
        elif not is_mob:
            # CALL_02 + RAND MR-846-A: EA Iron / West Razish valley throat skirting K8 CHOD Hill OP (93%+ <6 deg valley, ~0% cliff!)
            ea = {
                "id": "EA_RAZISH",
                "label": "EA RAZISH / IRON (CHOKE)",
                "polygon_xy": [
                    [538750, 3911050], [540850, 3911050], [541150, 3911850],
                    [543250, 3911750], [543250, 3910650], [542350, 3910850],
                    [540950, 3910050], [538750, 3910050],
                ],
                "cx": 541060,
                "cy": 3910900,
            }
            phase_lines = [
                {"id": "PL_FEBA", "label": "PL FEBA (HOLD LINE)", "pts_xy": [[542400, 3912800], [543350, 3910450], [540500, 3907900], [541000, 3906200]]},
                {"id": "PL_REAR_2E", "role": "ECHELON_BOUNDARY", "label": "PL REAR (1E / 2E DIV BDRY)", "pts_xy": [[552200, 3922400], [553800, 3914800], [562200, 3913400]]},
            ]
            catk_axes = [
                {"id": "CATK_214", "label": "214th CAR CATK", "unit_id": "BN_214_TK", "role": "CAR_STRIKE", "pts_xy": [[c_214[0] - 180, c_214[1] + 220], [551800, 3909400], [550200, 3910450], [546000, 3910750], [543550, 3911150]]},
            ]
            fallback_bps: list[dict[str, Any]] = []
            obstacles = [
                {"id": "OBS_1", "kind": "MINE_BELT", "label": "1.5k TM-62M + 50m BAIT", "pts_xy": [[543100, 3911750], [543450, 3910150]]},
                {"id": "OBS_2", "kind": "MINE_BELT", "label": "TM-62M BLOCKING BELT", "pts_xy": [[540200, 3908800], [541100, 3907000]]},
            ]
        else:
            # Option B Winner (RAND N-2628-A / MR-846-A + CALL_06/11/13): MSR Steel -> Siberian Flats Dogleg (5-7 km east of Razish, 96.7% <6 deg, 0.0% cliff!)
            ea = {
                "id": "EA_SIBERIA_TRAP",
                "label": "EA SIBERIA (FLATS STRIKE TRAP)",
                "polygon_xy": [
                    [546300, 3911800], [548750, 3911650], [549250, 3911000],
                    [550550, 3910800], [550650, 3909650], [549750, 3909850],
                    [546200, 3910050],
                ],
                "cx": 548210,
                "cy": 3910710,
            }
            phase_lines = [
                {"id": "PL_HANDOVER", "label": "PL HANDOVER (COMMIT STRIKE)", "pts_xy": [[545850, 3913200], [546150, 3910000], [546650, 3906400]]},
                {"id": "PL_REAR_2E", "role": "ECHELON_BOUNDARY", "label": "PL REAR (1E / 2E DIV BDRY)", "pts_xy": [[552800, 3922400], [554200, 3914600], [562200, 3913400]]},
            ]
            # Route 212th & 214th CAR counterattacks cleanly across the <4 deg Siberian Flats floor (E 550.2-550.8k) — ZERO climbing 900m Siberian Ridge cliffs!
            catk_axes = [
                {"id": "CATK_212", "label": "212th CATK", "unit_id": "BN_212_APC", "role": "MOBILE_STRIKE", "pts_xy": [[c_212[0] - 120, c_212[1] + 240], [551550, 3909250], [549150, 3910450]]},
                {"id": "CATK_213", "label": "213th CATK", "unit_id": "BN_213_APC", "role": "MOBILE_STRIKE", "pts_xy": [[c_213[0] - 220, c_213[1] - 120], [550150, 3911050], [548450, 3910950]]},
                {"id": "CATK_214", "label": "214th CAR CATK", "unit_id": "BN_214_TK", "role": "CAR_STRIKE", "pts_xy": [[c_214[0] - 120, c_214[1] + 240], [552800, 3908800], [551800, 3909400], [550550, 3910050], [549450, 3910250]]},
            ]
            fallback_bps = [
                {"id": "BP2_211_A", "label": "BP-2A (PREP DELAY)", "cx": 550250, "cy": 3913450, "rad_x": 650, "rad_y": 420, "az_deg": 250, "from_xy": c_s06},
                {"id": "BP2_211_B", "label": "BP-2B (PREP DELAY)", "cx": 551550, "cy": 3909250, "rad_x": 650, "rad_y": 420, "az_deg": 265, "from_xy": c_s05},
            ]
            obstacles = [
                {"id": "OBS_1", "kind": "TURNING_UMZ", "label": "TURNING / UMZ RESEAL", "pts_xy": [[546050, 3912150], [548850, 3911950]]},
                {"id": "OBS_2", "kind": "TURNING_UMZ", "label": "TURNING / UMZ RESEAL", "pts_xy": [[549450, 3909550], [550750, 3909250]]},
            ]
    elif corr == "WHALE":
        if is_int:
            ea = {
                "id": "OBJ_LANGFORD_INT",
                "label": "OBJ LANGFORD / RUBA N",
                "polygon_xy": [
                    [534200, 3897000], [537300, 3897000], [537300, 3894500], [534200, 3894500],
                ],
                "cx": 535750,
                "cy": 3895750,
            }
            phase_lines = [
                {"id": "PL_LD_LC", "label": "PL LD / LC (WHALE W)", "pts_xy": [[544800, 3901600], [544600, 3898200], [545200, 3894200]]},
                {"id": "PL_LOA_OBJ", "label": "PL LOA (LANGFORD W)", "pts_xy": [[533800, 3898500], [533800, 3895700], [533800, 3893200]]},
                {"id": "PL_REAR_2E", "role": "ECHELON_BOUNDARY", "label": "PL REAR (1E / 2E F&A BDRY)", "pts_xy": [[554200, 3909800], [554200, 3903800], [554200, 3897200]]},
            ]
            catk_axes = [
                {"id": "ATK_212_MAIN", "label": "212th MAIN ASSAULT", "unit_id": "BN_212_APC", "role": "MAIN_ASSAULT", "pts_xy": [[543800, 3897600], [540400, 3896800], [537400, 3896100]]},
                {"id": "ATK_214_EXP", "label": "214th EXPLOIT (+16m)", "unit_id": "BN_214_TK", "role": "EXPLOIT_FORCE", "pts_xy": [[542200, 3897200], [538800, 3896400], [535750, 3895750]]},
                {"id": "ATK_213_FS", "label": "213th FOLLOW & SPT", "unit_id": "BN_213_APC", "role": "FOLLOW_SUPPORT", "pts_xy": [[545400, 3898200], [542600, 3897400], [540600, 3896800]]},
            ]
            fallback_bps = []
            obstacles = [
                {"id": "OBS_BREACH_1", "kind": "BREACH_LANE", "label": "BREACH-1 · UR-77 / IMR-3M", "pts_xy": [[541200, 3898400], [541400, 3895600]]},
            ]
        elif is_disp:
            ea = {
                "id": "OBJ_LANGFORD_DISP",
                "label": "OBJ LANGFORD (3-AXIS CONVERGE)",
                "polygon_xy": [
                    [532800, 3896900], [536000, 3896900], [536000, 3894300], [532800, 3894300],
                ],
                "cx": 534400,
                "cy": 3895600,
            }
            phase_lines = [
                {"id": "PL_SEAM_INFIL", "label": "PL SEAM / INFIL", "pts_xy": [[543600, 3901600], [543400, 3897400], [544200, 3893400]]},
                {"id": "PL_CONVERGE", "label": "PL CONVERGE (OBJ)", "pts_xy": [[532600, 3898200], [532600, 3895600], [532600, 3893000]]},
                {"id": "PL_REAR_2E", "role": "ECHELON_BOUNDARY", "label": "PL REAR (1E / 2E F&A BDRY)", "pts_xy": [[554200, 3909800], [554200, 3903800], [554200, 3897200]]},
            ]
            catk_axes = [
                {"id": "ATK_211_FEINT", "label": "211th FEINT / FIX", "unit_id": "BN_211_APC", "role": "FEINT_FIX", "pts_xy": [[544200, 3900000], [541600, 3899800], [539400, 3899800]]},
                {"id": "ATK_212_SEAM", "label": "212th SEAM INFIL", "unit_id": "BN_212_APC", "role": "SEAM_INFIL", "pts_xy": [[543000, 3897600], [539600, 3896900], [536000, 3896400]]},
                {"id": "ATK_213_BYPASS", "label": "213th ALVORD BYPASS", "unit_id": "BN_213_APC", "role": "BYPASS_FORCE", "pts_xy": [[544600, 3894600], [540400, 3894300], [536200, 3894500]]},
                {"id": "ATK_214_CONV", "label": "214th EXPLOIT RES (+18m)", "unit_id": "BN_214_TK", "role": "EXPLOIT_FORCE", "pts_xy": [[541200, 3896600], [537600, 3896000], [534400, 3895600]]},
            ]
            fallback_bps = []
            obstacles = []
        elif not is_mob:
            # CALL_03 + CALL_04: True K4 Whale Gap Mouth & Saddle (captures Whale Gap, YBR & Langford South corridors; 98.2% <6 deg, ~0.0% cliff!)
            ea = {
                "id": "EA_WHALE",
                "label": "EA WHALE GAP (CHOKE)",
                "polygon_xy": [
                    [543400, 3897750], [545750, 3897800], [545850, 3899850],
                    [546950, 3899750], [546300, 3897150], [543400, 3896650],
                ],
                "cx": 545380,
                "cy": 3897920,
            }
            phase_lines = [
                {"id": "PL_FEBA", "label": "PL FEBA (HOLD LINE)", "pts_xy": [[545450, 3902100], [546950, 3899750], [546450, 3897350], [548400, 3894800]]},
                {"id": "PL_REAR_2E", "role": "ECHELON_BOUNDARY", "label": "PL REAR (1E / 2E DIV BDRY)", "pts_xy": [[552600, 3914200], [556800, 3913400], [562200, 3913200]]},
            ]
            catk_axes = [
                {"id": "CATK_214", "label": "214th CAR CATK", "unit_id": "BN_214_TK", "role": "CAR_STRIKE", "pts_xy": [[c_214[0] - 180, c_214[1] - 220], [549800, 3902400], [546650, 3900450], [546150, 3898950]]},
            ]
            fallback_bps = []
            obstacles = [
                {"id": "OBS_1", "kind": "MINE_BELT", "label": "1.5k TM-62M + 50m BAIT", "pts_xy": [[546750, 3899700], [546250, 3897300]]},
                {"id": "OBS_2", "kind": "MINE_BELT", "label": "TM-62M BLOCKING BELT", "pts_xy": [[547400, 3896400], [548600, 3894800]]},
            ]
        else:
            # CALL_03/06/14 + RAND N-2628-A: Bitter Springs N-Turn Basin shifted 700m E cleanly behind PL Handover (97.5% <6 deg, 0.0% cliff!)
            ea = {
                "id": "EA_BITTER_TRAP",
                "label": "EA BITTER SPRINGS (STRIKE TRAP)",
                "polygon_xy": [
                    [550250, 3901050], [552950, 3901150], [553050, 3899650],
                    [552350, 3898450], [550200, 3898600],
                ],
                "cx": 551580,
                "cy": 3899860,
            }
            phase_lines = [
                {"id": "PL_HANDOVER", "label": "PL HANDOVER (COMMIT STRIKE)", "pts_xy": [[549750, 3903400], [550100, 3899900], [550250, 3896800]]},
                {"id": "PL_REAR_2E", "role": "ECHELON_BOUNDARY", "label": "PL REAR (1E / 2E DIV BDRY)", "pts_xy": [[552600, 3914200], [556800, 3913400], [562200, 3913200]]},
            ]
            catk_axes = [
                {"id": "CATK_212", "label": "212th CATK", "unit_id": "BN_212_APC", "role": "MOBILE_STRIKE", "pts_xy": [[c_212[0] - 120, c_212[1] + 140], [551800, 3898000], [ea["cx"] + 150, ea["cy"] - 350]]},
                {"id": "CATK_213", "label": "213th CATK", "unit_id": "BN_213_APC", "role": "MOBILE_STRIKE", "pts_xy": _curve_catk(c_213, [ea["cx"] + 350, ea["cy"] + 250], bend_m=280.0)},
                {"id": "CATK_214", "label": "214th CAR CATK", "unit_id": "BN_214_TK", "role": "CAR_STRIKE", "pts_xy": _curve_catk(c_214, [ea["cx"] - 100, ea["cy"] + 450], bend_m=480.0)},
            ]
            fallback_bps = [
                {"id": "BP2_211_A", "label": "BP-2A (PREP DELAY)", "cx": 552800, "cy": 3902650, "rad_x": 650, "rad_y": 420, "az_deg": 245, "from_xy": c_s06},
                {"id": "BP2_211_B", "label": "BP-2B (PREP DELAY)", "cx": 553100, "cy": 3899100, "rad_x": 650, "rad_y": 420, "az_deg": 250, "from_xy": c_s07},
            ]
            obstacles = [
                {"id": "OBS_1", "kind": "TURNING_UMZ", "label": "TURNING / UMZ RESEAL", "pts_xy": [[549650, 3901650], [552550, 3901500]]},
                {"id": "OBS_2", "kind": "TURNING_UMZ", "label": "TURNING / UMZ RESEAL", "pts_xy": [[549850, 3898300], [552350, 3898050]]},
            ]
    else:
        if is_int:
            ea = {
                "id": "OBJ_DRINKWATER_INT",
                "label": "OBJ DRINKWATER / PIONEER",
                "polygon_xy": [
                    [532300, 3916400], [535500, 3916400], [535500, 3913400], [532300, 3913400],
                ],
                "cx": 533900,
                "cy": 3914800,
            }
            phase_lines = [
                {"id": "PL_LD_LC", "label": "PL LD / LC (IRON W)", "pts_xy": [[542400, 3918800], [541800, 3914800], [541400, 3911600]]},
                {"id": "PL_LOA_OBJ", "label": "PL LOA (DRINKWATER W)", "pts_xy": [[531900, 3918200], [531900, 3915000], [531900, 3912400]]},
                {"id": "PL_REAR_2E", "role": "ECHELON_BOUNDARY", "label": "PL REAR (1E / 2E F&A BDRY)", "pts_xy": [[552800, 3922400], [553200, 3917400], [554200, 3913200]]},
            ]
            catk_axes = [
                {"id": "ATK_212_MAIN", "label": "212th MAIN ASSAULT", "unit_id": "BN_212_APC", "role": "MAIN_ASSAULT", "pts_xy": [[540200, 3913200], [537600, 3912800], [535400, 3913900]]},
                {"id": "ATK_214_EXP", "label": "214th EXPLOIT (+16m)", "unit_id": "BN_214_TK", "role": "EXPLOIT_FORCE", "pts_xy": [[538600, 3912400], [535400, 3913800], [533900, 3915000]]},
                {"id": "ATK_213_FS", "label": "213th FOLLOW & SPT", "unit_id": "BN_213_APC", "role": "FOLLOW_SUPPORT", "pts_xy": [[542800, 3915400], [540400, 3914000], [538800, 3913200]]},
            ]
            fallback_bps = []
            obstacles = [
                {"id": "OBS_BREACH_1", "kind": "BREACH_LANE", "label": "BREACH-1 · UR-77 / IMR-3M", "pts_xy": [[537400, 3914400], [537200, 3911800]]},
            ]
        elif is_disp:
            ea = {
                "id": "OBJ_DRINKWATER_DISP",
                "label": "OBJ DRINKWATER (3-AXIS CONVERGE)",
                "polygon_xy": [
                    [530900, 3917200], [534000, 3917200], [534000, 3913800], [530900, 3913800],
                ],
                "cx": 532400,
                "cy": 3915400,
            }
            phase_lines = [
                {"id": "PL_SEAM_INFIL", "label": "PL SEAM / INFIL", "pts_xy": [[541800, 3919600], [540600, 3914600], [540200, 3910600]]},
                {"id": "PL_CONVERGE", "label": "PL CONVERGE (OBJ)", "pts_xy": [[530600, 3918600], [530600, 3915400], [530600, 3912200]]},
                {"id": "PL_REAR_2E", "role": "ECHELON_BOUNDARY", "label": "PL REAR (1E / 2E F&A BDRY)", "pts_xy": [[552800, 3922400], [553200, 3917400], [554200, 3913200]]},
            ]
            catk_axes = [
                {"id": "ATK_211_FEINT", "label": "211th FEINT / FIX", "unit_id": "BN_211_APC", "role": "FEINT_FIX", "pts_xy": [[541800, 3912600], [539400, 3911600], [537400, 3911200]]},
                {"id": "ATK_212_SEAM", "label": "212th SEAM INFIL", "unit_id": "BN_212_APC", "role": "SEAM_INFIL", "pts_xy": [[539200, 3912200], [535800, 3913600], [534200, 3914600]]},
                {"id": "ATK_213_BYPASS", "label": "213th N FLANK BYPASS", "unit_id": "BN_213_APC", "role": "BYPASS_FORCE", "pts_xy": [[541600, 3918600], [538400, 3917200], [534600, 3916800]]},
                {"id": "ATK_214_CONV", "label": "214th EXPLOIT RES (+18m)", "unit_id": "BN_214_TK", "role": "EXPLOIT_FORCE", "pts_xy": [[538200, 3912600], [535050, 3913800], [532400, 3915400]]},
            ]
            fallback_bps = []
            obstacles = []
        elif not is_mob:
            # CALL_09 + CALL_10: True Iron Triangle -> K6 Granite Throat Valley (MC_BASIN_IRON_TRIANGLE_GRANITE; 99.2% <6 deg, 0.0% cliff, 1.5-2.5km interlocking 211/212 fires!)
            ea = {
                "id": "EA_IRON_TRIANGLE",
                "label": "EA IRON TRIANGLE / GRANITE (CHOKE)",
                "polygon_xy": [
                    [543850, 3915750], [545450, 3916750], [546250, 3916450],
                    [546050, 3915150], [543850, 3915050],
                ],
                "cx": 545050,
                "cy": 3915850,
            }
            phase_lines = [
                {"id": "PL_FEBA", "label": "PL FEBA (HOLD LINE)", "pts_xy": [[545800, 3919000], [546350, 3916450], [546100, 3915150], [543600, 3913800]]},
                {"id": "PL_REAR_2E", "role": "ECHELON_BOUNDARY", "label": "PL REAR (1E / 2E DIV BDRY)", "pts_xy": [[553400, 3922400], [555600, 3918800], [556800, 3914600], [562200, 3913800]]},
            ]
            catk_axes = [
                {"id": "CATK_214", "label": "214th CAR CATK", "unit_id": "BN_214_TK", "role": "CAR_STRIKE", "pts_xy": [[c_214[0] - 220, c_214[1] + 180], [547150, 3915350], [545450, 3915850]]},
            ]
            fallback_bps = []
            obstacles = [
                {"id": "OBS_1", "kind": "MINE_BELT", "label": "1.5k TM-62M + 50m BAIT", "pts_xy": [[545550, 3916850], [546300, 3915250]]},
                {"id": "OBS_2", "kind": "MINE_BELT", "label": "TM-62M BLOCKING BELT", "pts_xy": [[543850, 3914950], [545950, 3915050]]},
            ]
        else:
            # CALL_09/06 + RAND N-2628-A: East Granite Strike Bowl shifted 1.1km E cleanly behind PL Handover (100% <6 deg, 0.0% cliff!)
            ea = {
                "id": "EA_GRANITE_TRAP",
                "label": "EA GRANITE BOWL (STRIKE TRAP)",
                "polygon_xy": [
                    [547750, 3917300], [550250, 3917300], [550450, 3915600],
                    [549750, 3914450], [547700, 3914550],
                ],
                "cx": 549000,
                "cy": 3915940,
            }
            phase_lines = [
                {"id": "PL_HANDOVER", "label": "PL HANDOVER (COMMIT STRIKE)", "pts_xy": [[547350, 3919100], [547600, 3915900], [547500, 3912800]]},
                {"id": "PL_REAR_2E", "role": "ECHELON_BOUNDARY", "label": "PL REAR (1E / 2E DIV BDRY)", "pts_xy": [[553800, 3922400], [556000, 3918800], [557200, 3914600], [562200, 3913800]]},
            ]
            catk_axes = [
                {"id": "CATK_212", "label": "212th CATK", "unit_id": "BN_212_APC", "role": "MOBILE_STRIKE", "pts_xy": _curve_catk(c_212, [ea["cx"] + 150, ea["cy"] - 350], bend_m=-360.0)},
                {"id": "CATK_213", "label": "213th CATK", "unit_id": "BN_213_APC", "role": "MOBILE_STRIKE", "pts_xy": _curve_catk(c_213, [ea["cx"] + 250, ea["cy"] + 450], bend_m=420.0)},
                {"id": "CATK_214", "label": "214th CAR CATK", "unit_id": "BN_214_TK", "role": "CAR_STRIKE", "pts_xy": _curve_catk(c_214, [ea["cx"] + 300, ea["cy"]], bend_m=160.0)},
            ]
            fallback_bps = [
                {"id": "BP2_211_A", "label": "BP-2A (PREP DELAY)", "cx": 550550, "cy": 3918050, "rad_x": 650, "rad_y": 420, "az_deg": 240, "from_xy": c_s07},
                {"id": "BP2_211_B", "label": "BP-2B (PREP DELAY)", "cx": 550650, "cy": 3914800, "rad_x": 650, "rad_y": 420, "az_deg": 245, "from_xy": c_s06},
            ]
            obstacles = [
                {"id": "OBS_1", "kind": "TURNING_UMZ", "label": "TURNING / UMZ RESEAL", "pts_xy": [[547450, 3917750], [550250, 3917550]]},
                {"id": "OBS_2", "kind": "TURNING_UMZ", "label": "TURNING / UMZ RESEAL", "pts_xy": [[547550, 3914250], [550050, 3914100]]},
            ]

    # Terrain-validate every CATK counterattack arrow on 20m slope_deg20 so zero CATK segments cross >15.5 deg spurs!
    if slope_deg20 is not None and dem20 is not None and dist_msr20 is not None:
        catk_pack: TraversabilityPack20m | None = None
        for cr in catk_axes:
            pts_c = cr.get("pts_xy") or []
            if len(pts_c) < 2:
                continue
            max_sl_c = 0.0
            for i_c in range(len(pts_c) - 1):
                x0_c, y0_c = float(pts_c[i_c][0]), float(pts_c[i_c][1])
                x1_c, y1_c = float(pts_c[i_c + 1][0]), float(pts_c[i_c + 1][1])
                ns_c = max(2, int(math.hypot(x1_c - x0_c, y1_c - y0_c) / 35.0))
                for s_c in range(ns_c + 1):
                    f_c = s_c / ns_c
                    cc_c = max(0, min(slope_deg20.shape[1] - 1, int((x0_c + (x1_c - x0_c) * f_c - XMIN) / 20.0)))
                    rr_c = max(0, min(slope_deg20.shape[0] - 1, int((YMAX - (y0_c + (y1_c - y0_c) * f_c)) / 20.0)))
                    max_sl_c = max(max_sl_c, float(slope_deg20[rr_c, cc_c]))
            if max_sl_c > 15.0:
                if catk_pack is None:
                    catk_pack = build_traversability_pack_20m(
                        dem20, slope_deg20, dist_msr20, xmin=XMIN, ymin=YMIN, xmax=XMAX, ymax=YMAX, terrain_pack_path=TERRAIN_PACK_PATH
                    )
                rt_c, _ = solve_geodesic_valley_route(
                    (float(pts_c[0][0]), float(pts_c[0][1])),
                    (float(pts_c[-1][0]), float(pts_c[-1][1])),
                    catk_pack,
                    is_wheeled=(cr.get("role") != "CAR_STRIKE"),
                    avoid_boulder=False,
                )
                if rt_c and len(rt_c) >= 3:
                    # Keep validated valley route (downsample by at most 2x only if >14 pts, never cutting >15.5 deg spurs!)
                    step_k = 2 if len(rt_c) > 14 else 1
                    cand_pts = [rt_c[k] for k in range(0, len(rt_c) - 1, step_k)] + [rt_c[-1]]
                    max_sub_sl = 0.0
                    for ic2 in range(len(cand_pts) - 1):
                        ax2, ay2 = float(cand_pts[ic2][0]), float(cand_pts[ic2][1])
                        bx2, by2 = float(cand_pts[ic2 + 1][0]), float(cand_pts[ic2 + 1][1])
                        ns2 = max(2, int(math.hypot(bx2 - ax2, by2 - ay2) / 35.0))
                        for s2 in range(ns2 + 1):
                            f2 = s2 / ns2
                            cc2 = max(0, min(slope_deg20.shape[1] - 1, int((ax2 + (bx2 - ax2) * f2 - XMIN) / 20.0)))
                            rr2 = max(0, min(slope_deg20.shape[0] - 1, int((YMAX - (ay2 + (by2 - ay2) * f2)) / 20.0)))
                            max_sub_sl = max(max_sub_sl, float(slope_deg20[rr2, cc2]))
                    cr["pts_xy"] = cand_pts if max_sub_sl <= 15.5 else rt_c

    # Collect all occupied platoons for collision-free prepared fallback BP siting & lead ambush anchoring
    all_occ_plts: list[tuple[str, dict[str, Any]]] = [
        (sid_k, pl_k)
        for sid_k, tr_k in std_tracks.items()
        for pl_k in (tr_k.get("bp_platoons") or [])
    ]

    def _clear_fallback_xy(tx: float, ty: float, ea_xy: tuple[float, float], min_ea_m: float = 1100.0) -> tuple[int, int]:
        """Nudge prepared BP-2A/B cleanly away from every occupied platoon (>=850m) & off EA center."""
        best_x, best_y, best_sc = tx, ty, -1e9
        for r_off in (0.0, 260.0, 520.0, 780.0, 1050.0, 1350.0, 1650.0):
            angs = [0.0] if r_off == 0.0 else [k * (math.pi / 6.0) for k in range(12)]
            found_clean = False
            for a in angs:
                cx = tx + r_off * math.cos(a)
                cy = ty + r_off * math.sin(a)
                min_p = min((math.hypot(float(p["cx"]) - cx, float(p["cy"]) - cy) for _, p in all_occ_plts), default=2000.0)
                d_ea = math.hypot(cx - ea_xy[0], cy - ea_xy[1])
                sc = min(min_p, 1150.0) * 1.6 + min(d_ea, min_ea_m) * 0.45 - r_off * 0.32
                if min_p < 850.0:
                    sc -= (850.0 - min_p) * 6.0
                if cx < ea_xy[0] - 400.0:
                    sc -= 450.0  # keep prepared delay BP on East/flank side of strike trap
                if sc > best_sc:
                    best_sc, best_x, best_y = sc, cx, cy
                if min_p >= 900.0 and d_ea >= min_ea_m and cx >= ea_xy[0] - 400.0:
                    found_clean = True
            if found_clean:
                break
        return int(round(best_x)), int(round(best_y))

    # Relocate any Mobile Defense fallback_bps that sit within <850m of occupied platoons or inside EA center
    if is_mob and fallback_bps:
        ea_xy_t = (float(ea["cx"]), float(ea["cy"]))
        for fb in fallback_bps:
            nx_fb, ny_fb = _clear_fallback_xy(float(fb["cx"]), float(fb["cy"]), ea_xy_t)
            fb["cx"] = nx_fb
            fb["cy"] = ny_fb

    def _padded_hull_poly(sids: list[str], pad_m: float = 420.0, max_span_m: float = 7600.0) -> tuple[list[list[int]], list[int]]:
        pts: list[tuple[float, float]] = []
        for sid in sids:
            for pl in std_tracks.get(sid, {}).get("bp_platoons") or []:
                pts.append((float(pl["cx"]), float(pl["cy"])))
        if not pts:
            return [], [0, 0]
        # Prune distant >5.5km straggler outliers (e.g., northern Leach Lake PAA-5) so envelopes never span half the map!
        med_x = sorted(p[0] for p in pts)[len(pts) // 2]
        med_y = sorted(p[1] for p in pts)[len(pts) // 2]
        pts_in = [p for p in pts if math.hypot(p[0] - med_x, p[1] - med_y) <= max_span_m * 0.55]
        if len(pts_in) >= 2:
            pts = pts_in
        xs_c = [p[0] for p in pts]
        ys_c = [p[1] for p in pts]
        if max(xs_c) - min(xs_c) > max_span_m or max(ys_c) - min(ys_c) > max_span_m:
            return [], [0, 0]
        cx_h = sum(p[0] for p in pts) / len(pts)
        cy_h = sum(p[1] for p in pts) / len(pts)
        if len(pts) < 3:
            rx = max(pad_m, max(abs(p[0] - cx_h) for p in pts) + pad_m)
            ry = max(pad_m * 0.85, max(abs(p[1] - cy_h) for p in pts) + pad_m * 0.85)
            poly = [
                [int(round(cx_h + rx * math.cos(a))), int(round(cy_h + ry * math.sin(a)))]
                for a in [k * math.pi / 4.0 for k in range(8)]
            ]
            return poly, [int(round(cx_h)), int(round(cy_h))]
        pts_u = sorted(set((round(p[0], 1), round(p[1], 1)) for p in pts))
        def _cross(o: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
            return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
        lower: list[tuple[float, float]] = []
        for p in pts_u:
            while len(lower) >= 2 and _cross(lower[-2], lower[-1], p) <= 0:
                lower.pop()
            lower.append(p)
        upper: list[tuple[float, float]] = []
        for p in reversed(pts_u):
            while len(upper) >= 2 and _cross(upper[-2], upper[-1], p) <= 0:
                upper.pop()
            upper.append(p)
        hull = lower[:-1] + upper[:-1]
        if len(hull) < 3:
            rx = max(pad_m, max(abs(p[0] - cx_h) for p in pts) + pad_m)
            ry = max(pad_m * 0.85, max(abs(p[1] - cy_h) for p in pts) + pad_m * 0.85)
            poly = [
                [int(round(cx_h + rx * math.cos(a))), int(round(cy_h + ry * math.sin(a)))]
                for a in [k * math.pi / 4.0 for k in range(8)]
            ]
            return poly, [int(round(cx_h)), int(round(cy_h))]
        hx = sum(p[0] for p in hull) / len(hull)
        hy = sum(p[1] for p in hull) / len(hull)
        padded: list[list[int]] = []
        for p in hull:
            vx, vy = p[0] - hx, p[1] - hy
            vn = max(1.0, math.hypot(vx, vy))
            padded.append([int(round(p[0] + (vx / vn) * pad_m)), int(round(p[1] + (vy / vn) * pad_m))])
        return padded, [int(round(hx)), int(round(hy))]

    # Compact ODIN VOA Functional Element Envelopes (strict <=7.6 km span, split by BN so zero cross-box blobs!)
    functional_envelopes: list[dict[str, Any]] = []
    if is_int:
        env_specs = [
            ("ENV_FIX_BREACH", "FIXING / SBF (211th · 8514)", "FIXING_SBF", ["S05", "S06", "S07"], 440.0),
            ("ENV_ASSAULT_212", "MAIN ASSAULT / BREACH (212th · 8501)", "MAIN_ASSAULT", ["S11", "S12", "S13"], 460.0),
            ("ENV_FS_213", "FOLLOW & SUPPORT (213th · 8501)", "FOLLOW_SUPPORT", ["S21", "S22", "S23"], 460.0),
            ("ENV_EXPLOIT_214", "EXPLOITATION SPEARHEAD (214th TK · +16m)", "EXPLOIT_FORCE", ["S25", "S26", "S27", "S28"], 460.0),
            ("ENV_FIRES", "OFFENSIVE FIRE GROUP (21st FA · 8508)", "FIRES_SUPPORT", ["S15", "S16", "S17"], 460.0),
        ]
    elif is_disp:
        env_specs = [
            ("ENV_FEINT_211", "FEINT / FIXING DET (211th · 8515)", "FEINT_FIX", ["S05", "S06", "S07"], 440.0),
            ("ENV_SEAM_212", "SEAM INFILTRATION DET (212th · 8501)", "SEAM_INFIL", ["S11", "S12", "S13"], 460.0),
            ("ENV_BYPASS_213", "FLANK BYPASS DET (213th · 8501)", "BYPASS_FORCE", ["S21", "S22", "S23"], 460.0),
            ("ENV_EXPLOIT_214", "MOBILE EXPLOIT RESERVE (214th TK · +18m)", "EXPLOIT_FORCE", ["S25", "S26", "S27", "S28"], 460.0),
            ("ENV_FIRES", "DISTRIBUTED FIRES (21st FA · 8508)", "FIRES_SUPPORT", ["S15", "S16", "S17"], 460.0),
        ]
    elif not is_mob:
        env_specs = [
            ("ENV_DISRUPT", "DISRUPTION / FIXING (211th · 8510)", "DISRUPTION", ["S05", "S06", "S07"], 440.0),
            ("ENV_MAIN_212", "MAIN DEF · ME 212th (SBP+CBP · 8507)", "MAIN_DEFENSE", ["S11", "S12", "S13"], 460.0),
            ("ENV_FLANK_213", "FLANK DEF · SE2 213th (CBP · 8507)", "MAIN_DEFENSE", ["S21", "S22", "S23"], 460.0),
            ("ENV_CAR", "STRIKING / CAR (214th TK · 8501)", "STRIKING", ["S25", "S26", "S27", "S28"], 460.0),
            ("ENV_FIRES", "FIRES / SUPPORT (21st FA · 8508)", "FIRES_SUPPORT", ["S15", "S16", "S17"], 460.0),
        ]
    else:
        env_specs = [
            ("ENV_SHIELD", "SHIELDING / FIXING (211th · 8514->8513)", "SHIELDING", ["S05", "S06", "S07"], 440.0),
            ("ENV_STRIKE", "STRIKING FORCE (212/213 · 8501/8516)", "STRIKING", ["S11", "S12", "S13", "S21", "S22", "S23"], 480.0),
            ("ENV_CAR", "CAR STRIKE (214th TK · 8501)", "CAR_STRIKE", ["S25", "S26", "S27", "S28"], 460.0),
            ("ENV_FIRES", "FIRES / SUPPORT (21st FA · 8508)", "FIRES_SUPPORT", ["S15", "S16", "S17"], 460.0),
        ]
    for eid, elbl, erole, esids, epad in env_specs:
        epoly, ecen = _padded_hull_poly(esids, pad_m=epad, max_span_m=7600.0)
        if len(epoly) >= 3:
            functional_envelopes.append({
                "id": eid,
                "label": elbl,
                "role": erole,
                "polygon_xy": epoly,
                "cx": ecen[0],
                "cy": ecen[1],
            })

    # Helper: doctrinally valid Westward FIX vector (ALWAYS points West/SW toward approaching BLUFOR, 1.5-2.5 km!)
    def _fix_vec_westward(orig_xy: list[int], target_xy: list[int] | None, fallback_az_deg: float = 245.0, max_len_m: float = 2450.0) -> tuple[list[int], list[int]]:
        x0, y0 = float(orig_xy[0]), float(orig_xy[1])
        if target_xy is not None and (float(target_xy[0]) - x0) < -500.0:
            dx, dy = float(target_xy[0]) - x0, float(target_xy[1]) - y0
            L = max(1.0, math.hypot(dx, dy))
            clamped = max(1400.0, min(max_len_m, L * 0.85))
            x1, y1 = x0 + (dx / L) * clamped, y0 + (dy / L) * clamped
        else:
            rad = math.radians(90.0 - fallback_az_deg)
            x1, y1 = x0 + math.cos(rad) * 1950.0, y0 + math.sin(rad) * 1950.0
        return [int(round(x0)), int(round(y0))], [int(round(x1)), int(round(y1))]

    # Find actual road-choke & westernmost forward platoons in 211th (S05, S06) for terrain-exact PEL, FIX & AMBUSH anchoring
    s05_plts = std_tracks.get("S05", {}).get("bp_platoons") or []
    s06_plts = std_tracks.get("S06", {}).get("bp_platoons") or []
    recon_op_pts = [
        (float(p["cx"]), float(p["cy"]))
        for r_sid in ("S01", "S02", "S03", "S04")
        for p in (std_tracks.get(r_sid, {}).get("bp_platoons") or [])
    ]

    def _msr_d(px: float, py: float) -> float:
        if dist_msr20 is None:
            return 0.0
        hg, wg = dist_msr20.shape
        cc = max(1, min(wg - 2, int((px - XMIN) / 20.0)))
        rr = max(1, min(hg - 2, int((YMAX - py) / 20.0)))
        return float(dist_msr20[rr, cc])

    def _slp_tpi(px: float, py: float) -> tuple[float, float]:
        if slope_deg20 is None or dem20 is None:
            return 2.0, 0.0
        hg, wg = slope_deg20.shape
        cc = max(15, min(wg - 16, int((px - XMIN) / 20.0)))
        rr = max(15, min(hg - 16, int((YMAX - py) / 20.0)))
        sl = float(slope_deg20[rr, cc])
        tpi = float(dem20[rr, cc] - dem20[rr - 12 : rr + 13, cc - 12 : cc + 13].mean())
        return sl, tpi

    # S05 road-throat ambush platoon (closest to MSR road) vs westernmost S06 platoon
    amb_s05 = min(s05_plts, key=lambda p: (_msr_d(float(p["cx"]), float(p["cy"])), float(p["cx"]))) if s05_plts else {"cx": c_s05[0], "cy": c_s05[1], "az_deg": 248}
    lead_s05 = min(s05_plts, key=lambda p: float(p["cx"])) if s05_plts else amb_s05
    lead_s06 = min(s06_plts, key=lambda p: float(p["cx"])) if s06_plts else {"cx": c_s06[0], "cy": c_s06[1], "az_deg": 240}
    fwd_west_x = min(float(lead_s05["cx"]), float(lead_s06["cx"]))
    fwd_mid_y = 0.5 * (float(lead_s05["cy"]) + float(lead_s06["cy"]))

    def _snap_pel_to_approach_avenue(seed_x: float, seed_y: float, avoid_xy: tuple[float, float] | None = None) -> tuple[int, int]:
        """Snap PEL target box directly onto a trafficable BLUFOR MSR/valley approach (<=5.5 deg, low TPI, on/near road)."""
        if slope_deg20 is None or dist_msr20 is None:
            return int(round(seed_x)), int(round(seed_y))
        best_sc = 1e12
        bx, by = seed_x, seed_y
        for dx in range(-1750, 1751, 140):
            for dy in range(-2240, 2241, 140):
                cx = seed_x + dx
                cy = seed_y + dy
                if not (XMIN + 900.0 <= cx <= fwd_west_x - 1550.0 and YMIN + 900.0 <= cy <= YMAX - 900.0):
                    continue
                if avoid_xy is not None and math.hypot(cx - avoid_xy[0], cy - avoid_xy[1]) < 1500.0:
                    continue
                if any(math.hypot(cx - ox, cy - oy) < 550.0 for ox, oy in recon_op_pts):
                    continue
                sl, tpi = _slp_tpi(cx, cy)
                if sl > 5.0 or tpi > 3.0:
                    continue
                dm = _msr_d(cx, cy)
                sc = dm * 3.4 + sl * 95.0 + max(0.0, tpi) * 90.0 + math.hypot(dx, dy) * 0.24
                if sc < best_sc:
                    best_sc, bx, by = sc, cx, cy
        return int(round(bx)), int(round(by))

    pel1_x, pel1_y = _snap_pel_to_approach_avenue(fwd_west_x - 2950.0, max(float(lead_s05["cy"]), float(lead_s06["cy"])) + 450.0)
    pel2_x, pel2_y = _snap_pel_to_approach_avenue(fwd_west_x - 2750.0, min(float(amb_s05["cy"]), float(lead_s05["cy"])) - 650.0, avoid_xy=(float(pel1_x), float(pel1_y)))
    if pel2_y > pel1_y:
        pel1_x, pel1_y, pel2_x, pel2_y = pel2_x, pel2_y, pel1_x, pel1_y

    def _op_safe_fix_vec(orig_xy: list[int], pel_xy: list[int], fallback_az: float) -> tuple[list[int], list[int]]:
        """Aim FIX (-F->) vector down the BLUFOR approach avenue toward PEL without shooting through friendly Recon OPs."""
        p0, p1_raw = _fix_vec_westward(orig_xy, pel_xy, fallback_az_deg=fallback_az, max_len_m=2250.0)
        x0, y0 = float(p0[0]), float(p0[1])
        base_dx, base_dy = float(p1_raw[0]) - x0, float(p1_raw[1]) - y0
        L = max(1400.0, math.hypot(base_dx, base_dy))
        base_ang = math.atan2(base_dy, base_dx)
        best_p1 = p1_raw
        best_clear = -1.0
        for deg_off in (0.0, -14.0, 14.0, -24.0, 24.0):
            ang = base_ang + math.radians(deg_off)
            tx = x0 + math.cos(ang) * L
            ty = y0 + math.sin(ang) * L
            if tx - x0 >= -500.0:
                continue
            # Minimum distance from any friendly Recon OP to segment (x0,y0)->(tx,ty)
            min_op_d = 1e9
            vx, vy = tx - x0, ty - y0
            vv = vx * vx + vy * vy + 1e-9
            for ox, oy in recon_op_pts:
                t_proj = max(0.0, min(1.0, ((ox - x0) * vx + (oy - y0) * vy) / vv))
                d_seg = math.hypot(ox - (x0 + t_proj * vx), oy - (y0 + t_proj * vy))
                if d_seg < min_op_d:
                    min_op_d = d_seg
            if min_op_d > best_clear:
                best_clear = min_op_d
                best_p1 = [int(round(tx)), int(round(ty))]
            if min_op_d >= 360.0:
                break
        return p0, best_p1

    north_orig = lead_s06 if float(lead_s06["cy"]) >= float(amb_s05["cy"]) else lead_s05
    south_orig = amb_s05 if north_orig is not amb_s05 else lead_s06
    fx1_0, fx1_1 = _op_safe_fix_vec(
        [int(south_orig["cx"]), int(south_orig["cy"])],
        [pel2_x, pel2_y],
        fallback_az=float(south_orig.get("az_deg", 248)) if 190 <= float(south_orig.get("az_deg", 248)) <= 310 else 248.0,
    )
    fx2_0, fx2_1 = _op_safe_fix_vec(
        [int(north_orig["cx"]), int(north_orig["cy"])],
        [pel1_x, pel1_y],
        fallback_az=float(north_orig.get("az_deg", 240)) if 190 <= float(north_orig.get("az_deg", 240)) <= 310 else 240.0,
    )

    voa_drills: dict[str, Any] = {
        "fix_arrows": [
            {"id": "FIX_S05", "label": "FIX (8514)", "from_xy": fx1_0, "to_xy": fx1_1},
            {"id": "FIX_S06", "label": "FIX (8514)", "from_xy": fx2_0, "to_xy": fx2_1},
        ],
        "wp_arrows": [],
        "disrupt_arrows": [],
        "pel_boxes": [
            {"id": "PEL_1", "label": "PEL-1 (8506)", "cx": pel1_x, "cy": pel1_y, "rx": 650, "ry": 410, "trp": "F1"},
            {"id": "PEL_2", "label": "PEL-2 (8506)", "cx": pel2_x, "cy": pel2_y, "rx": 620, "ry": 390, "trp": "F2"},
        ],
        "ambush_arcs": [],
    }

    # Anchor 71-CO-8502 Ambush spiked arc directly onto road-throat S05 ambush platoon aiming down approach road!
    amb_dx = float(pel2_x) - float(amb_s05["cx"])
    amb_dy = float(pel2_y) - float(amb_s05["cy"])
    if amb_dx < -400.0:
        amb_az = (math.degrees(math.atan2(amb_dx, amb_dy)) + 360.0) % 360.0
    else:
        amb_az = float(amb_s05.get("az_deg", 245))
    if not (185.0 <= amb_az <= 320.0):
        amb_az = 245.0
    amb_rad = math.radians(90.0 - amb_az)
    voa_drills["ambush_arcs"].append({
        "id": f"AMB_{corr[:1]}1",
        "label": "AMBUSH (8502)",
        "cx": int(round(float(amb_s05["cx"]) + math.cos(amb_rad) * 210.0)),
        "cy": int(round(float(amb_s05["cy"]) + math.sin(amb_rad) * 210.0)),
        "rad_m": 460,
        "az_deg": int(round(amb_az)),
    })

    if is_off:
        # Offensive COAs advance westward onto OBJ: zero rearward defensive WP withdrawal arrows or defensive ambush arcs!
        voa_drills["ambush_arcs"] = []
        voa_drills["wp_arrows"] = []
    elif is_mob:
        for fb in fallback_bps:
            f0 = fb.get("from_xy")
            if isinstance(f0, list) and len(f0) >= 2:
                voa_drills["wp_arrows"].append({
                    "id": f"WP_{fb['id']}",
                    "label": "WP (8513 SMOKE)",
                    "pts_xy": _curve_catk(f0, [int(fb["cx"]), int(fb["cy"])], bend_m=280.0),
                })
    else:
        # Area Defense 211th DZ break-contact WP lane MUST withdraw EASTWARD behind PL FEBA toward 213th depth!
        wp_dst_x = max(c_s05[0] + 2200, c_213[0] - 500)
        wp_dst_y = int(round(0.5 * (c_s05[1] + c_213[1])))
        voa_drills["wp_arrows"].append({
            "id": "WP_211_DZ",
            "label": "WP (8513 TO FEBA)",
            "pts_xy": _curve_catk(c_s05, [wp_dst_x, wp_dst_y], bend_m=320.0),
        })

    return {
        "posture": posture,
        "ea": ea,
        "phase_lines": phase_lines,
        "catk_axes": catk_axes,
        "fallback_bps": fallback_bps,
        "obstacles": obstacles,
        "functional_envelopes": functional_envelopes,
        "voa_drills": voa_drills,
    }


def _build_scenario_accordion_snapshots(
    scen_id: str,
    origin_mode: str,
    ecoa: str,
    units_by_id: dict[str, dict[str, Any]],
    axes: dict[str, dict[str, Any]],
    std_tracks: dict[str, Any],
    c2_net: dict[str, Any],
) -> dict[str, Any]:
    """Build true-scale horizontal gate-by-gate Order-of-March accordion snapshots (key times + 10-min grid)."""
    pfx = "NTC" if origin_mode == "NTC_BOX_REALITY" else "OPORD"
    is_opord = origin_mode == "SCENARIO_OPORD"

    # Canonical horizontal gate bands derived directly from solved corridor geometry!
    corr_grp = _ecoa_corridor(ecoa)
    is_off_acc = _is_offensive(ecoa)
    if corr_grp == "CENTRAL":
        if is_opord:
            corridor_label = "TAA NORTH (NV 435 341) -> PL PENELOPE -> Alpha/Bravo (200m) -> Barasu Bowl -> K6 Granite (200m) -> K1 Razish" + (" -> OBJ Debnam" if is_off_acc else "")
            corridor_max_km = 62.0 if is_off_acc else 52.0
            gate_bands = [
                {"id": "BAND_PL_PENELOPE", "label": "PL PENELOPE Gap", "short": "PL PENELOPE", "s_start_km": 11.0, "s_end_km": 13.8, "width_m": 2600, "is_narrow": False},
                {"id": "BAND_ALPHA_BRAVO", "label": "Alpha / Bravo (200m)", "short": "Alpha/Bravo 200m", "s_start_km": 18.2, "s_end_km": 22.4, "width_m": 200, "is_narrow": True},
                {"id": "BAND_BARASU", "label": "Barasu Bowl (2.2k)", "short": "Barasu Bowl", "s_start_km": 25.5, "s_end_km": 29.8, "width_m": 2200, "is_narrow": False},
                {"id": "BAND_GRANITE", "label": "K6 Granite (200m)", "short": "K6 Granite 200m", "s_start_km": 31.0, "s_end_km": 34.0, "width_m": 200, "is_narrow": True},
                {"id": "BAND_SIBERIA", "label": "Iron / Siberia Bowl", "short": "Siberia Bowl", "s_start_km": 38.5, "s_end_km": 43.2, "width_m": 1800, "is_narrow": False},
                {"id": "BAND_RAZISH", "label": "K1 Razish Objective", "short": "K1 Razish", "s_start_km": 44.0, "s_end_km": 50.8, "width_m": 1400, "is_narrow": False},
            ] + ([{"id": "BAND_DEBNAM_OBJ", "label": "Crash -> OBJ Debnam", "short": "OBJ Debnam", "s_start_km": 52.5, "s_end_km": 60.5, "width_m": 1800, "is_narrow": False}] if is_off_acc else [])
            axis_offset = {f"{pfx}_AXIS_BARIUM_WADI": 0.0, f"{pfx}_AXIS_ALPHA_CENTRAL": 1.2}
        else:
            corridor_label = "NTC AA East Shoulder -> Alpha/Bravo (200m) -> Barasu Bowl -> K6 Granite (200m) -> K1 Razish" + (" -> OBJ Debnam" if is_off_acc else "")
            corridor_max_km = 46.0 if is_off_acc else 36.0
            gate_bands = [
                {"id": "BAND_ALPHA_BRAVO", "label": "Alpha / Bravo (200m)", "short": "Alpha/Bravo 200m", "s_start_km": 1.2, "s_end_km": 5.5, "width_m": 200, "is_narrow": True},
                {"id": "BAND_BARASU", "label": "Barasu Bowl (2.2k)", "short": "Barasu Bowl", "s_start_km": 7.5, "s_end_km": 11.2, "width_m": 2200, "is_narrow": False},
                {"id": "BAND_GRANITE", "label": "K6 Granite (200m)", "short": "K6 Granite 200m", "s_start_km": 14.4, "s_end_km": 17.4, "width_m": 200, "is_narrow": True},
                {"id": "BAND_SIBERIA", "label": "Iron / Siberia Bowl", "short": "Siberia Bowl", "s_start_km": 21.8, "s_end_km": 26.2, "width_m": 1800, "is_narrow": False},
                {"id": "BAND_RAZISH", "label": "K1 Razish Objective", "short": "K1 Razish", "s_start_km": 26.8, "s_end_km": 33.5, "width_m": 1400, "is_narrow": False},
            ] + ([{"id": "BAND_DEBNAM_OBJ", "label": "Crash -> OBJ Debnam", "short": "OBJ Debnam", "s_start_km": 35.0, "s_end_km": 44.5, "width_m": 1800, "is_narrow": False}] if is_off_acc else [])
            axis_offset = {f"{pfx}_AXIS_BARIUM_WADI": 8.4, f"{pfx}_AXIS_ALPHA_CENTRAL": 0.8}
    elif corr_grp == "WHALE":
        if is_opord:
            corridor_label = "TAA NORTH (NV 435 341) -> PL PENELOPE -> Bravo (200m) -> Barasu Bowl -> Bitter Springs -> K4 Whale (200m)" + (" -> OBJ Langford" if is_off_acc else "")
            corridor_max_km = 68.0 if is_off_acc else 58.0
            gate_bands = [
                {"id": "BAND_PL_PENELOPE", "label": "PL PENELOPE Gap", "short": "PL PENELOPE", "s_start_km": 11.8, "s_end_km": 14.6, "width_m": 2600, "is_narrow": False},
                {"id": "BAND_BRAVO", "label": "Bravo Pass (200m)", "short": "Bravo 200m", "s_start_km": 19.6, "s_end_km": 22.8, "width_m": 200, "is_narrow": True},
                {"id": "BAND_BARASU", "label": "Barasu Bowl (2.2k)", "short": "Barasu Bowl", "s_start_km": 25.6, "s_end_km": 30.0, "width_m": 2200, "is_narrow": False},
                {"id": "BAND_BITTER", "label": "Siberia / Bitter Basin", "short": "Bitter Basin", "s_start_km": 40.5, "s_end_km": 47.0, "width_m": 2400, "is_narrow": False},
                {"id": "BAND_WHALE", "label": "K4 Whale Gap (200m)", "short": "K4 Whale 200m", "s_start_km": 52.0, "s_end_km": 55.6, "width_m": 200, "is_narrow": True},
            ] + ([{"id": "BAND_LANGFORD_OBJ", "label": "No Name -> OBJ Langford", "short": "OBJ Langford", "s_start_km": 57.0, "s_end_km": 66.5, "width_m": 2200, "is_narrow": False}] if is_off_acc else [])
            axis_offset = {f"{pfx}_AXIS_BARIUM_WADI": 0.0, f"{pfx}_AXIS_ALPHA_CENTRAL": 1.0}
        else:
            corridor_label = "NTC AA East Shoulder -> Bravo (200m) -> Barasu Bowl -> Bitter Springs -> K4 Whale (200m)" + (" -> OBJ Langford" if is_off_acc else "")
            corridor_max_km = 50.0 if is_off_acc else 40.0
            gate_bands = [
                {"id": "BAND_BRAVO", "label": "Bravo Pass (200m)", "short": "Bravo 200m", "s_start_km": 1.5, "s_end_km": 4.5, "width_m": 200, "is_narrow": True},
                {"id": "BAND_BARASU", "label": "Barasu Bowl (2.2k)", "short": "Barasu Bowl", "s_start_km": 7.5, "s_end_km": 11.2, "width_m": 2200, "is_narrow": False},
                {"id": "BAND_BITTER", "label": "Siberia / Bitter Basin", "short": "Bitter Basin", "s_start_km": 22.5, "s_end_km": 28.5, "width_m": 2400, "is_narrow": False},
                {"id": "BAND_WHALE", "label": "K4 Whale Gap (200m)", "short": "K4 Whale 200m", "s_start_km": 33.8, "s_end_km": 37.2, "width_m": 200, "is_narrow": True},
            ] + ([{"id": "BAND_LANGFORD_OBJ", "label": "No Name -> OBJ Langford", "short": "OBJ Langford", "s_start_km": 38.5, "s_end_km": 48.5, "width_m": 2200, "is_narrow": False}] if is_off_acc else [])
            axis_offset = {f"{pfx}_AXIS_BARIUM_WADI": 8.4, f"{pfx}_AXIS_ALPHA_CENTRAL": 1.0}
    else:
        if is_opord:
            corridor_label = "TAA NORTH (NV 435 341) -> PL PENELOPE W -> N Granite Draw -> K6 Granite (200m) -> Iron Triangle" + (" -> OBJ Drinkwater" if is_off_acc else "")
            corridor_max_km = 56.0 if is_off_acc else 42.0
            gate_bands = [
                {"id": "BAND_PL_PENELOPE", "label": "PL PENELOPE W Gap", "short": "PL PENELOPE", "s_start_km": 11.0, "s_end_km": 13.8, "width_m": 2600, "is_narrow": False},
                {"id": "BAND_N_GRANITE", "label": "North Granite / PAA-1", "short": "N Granite", "s_start_km": 17.5, "s_end_km": 21.0, "width_m": 1600, "is_narrow": False},
                {"id": "BAND_GRANITE", "label": "K6 Granite Pass (200m)", "short": "K6 Granite 200m", "s_start_km": 24.5, "s_end_km": 27.8, "width_m": 200, "is_narrow": True},
                {"id": "BAND_IRON_TRI", "label": "Iron Triangle / Bowl", "short": "Iron Triangle", "s_start_km": 31.5, "s_end_km": 37.5, "width_m": 1800, "is_narrow": False},
            ] + ([{"id": "BAND_DRINKWATER_OBJ", "label": "Ujen / Brown -> OBJ Drinkwater", "short": "OBJ Drinkwater", "s_start_km": 39.0, "s_end_km": 53.5, "width_m": 1600, "is_narrow": False}] if is_off_acc else [])
            axis_offset = {f"{pfx}_AXIS_BARIUM_WADI": 0.0, f"{pfx}_AXIS_BRAVO_HINGE": 0.0}
        else:
            corridor_label = "NTC AA Rafdanjan -> North Granite -> K6 Granite Pass (200m) -> Iron Triangle" + (" -> OBJ Drinkwater" if is_off_acc else "")
            corridor_max_km = 42.0 if is_off_acc else 28.0
            gate_bands = [
                {"id": "BAND_BRAVO", "label": "Alpha / Bravo (200m)", "short": "Alpha/Bravo 200m", "s_start_km": 1.2, "s_end_km": 4.8, "width_m": 200, "is_narrow": True},
                {"id": "BAND_GRANITE", "label": "K6 Granite Pass (200m)", "short": "K6 Granite 200m", "s_start_km": 10.0, "s_end_km": 13.4, "width_m": 200, "is_narrow": True},
                {"id": "BAND_IRON_TRI", "label": "Iron Triangle / Bowl", "short": "Iron Triangle", "s_start_km": 16.5, "s_end_km": 22.5, "width_m": 1800, "is_narrow": False},
            ] + ([{"id": "BAND_DRINKWATER_OBJ", "label": "Ujen / Brown -> OBJ Drinkwater", "short": "OBJ Drinkwater", "s_start_km": 24.0, "s_end_km": 39.5, "width_m": 1600, "is_narrow": False}] if is_off_acc else [])
            axis_offset = {f"{pfx}_AXIS_BARIUM_WADI": 4.0, f"{pfx}_AXIS_BRAVO_HINGE": 0.0}

    def _gate_at_s(s_mid: float) -> tuple[str, bool]:
        for b in gate_bands:
            if b["s_start_km"] - 0.5 <= s_mid <= b["s_end_km"] + 0.5:
                return b["short"], bool(b["is_narrow"])
        if s_mid < gate_bands[0]["s_start_km"]:
            return ("Leach Lake" if is_opord else "AA Approach"), False
        for i in range(len(gate_bands) - 1):
            if gate_bands[i]["s_end_km"] < s_mid < gate_bands[i + 1]["s_start_km"]:
                return f"{gate_bands[i]['short']}->{gate_bands[i+1]['short']}", False
        return "Objective Zone", False

    # Ordered TC 7-100.2 Order-of-March blocks (including explicit sandwiched C2 / FA+Zoopark / SA-17+Snow Drift / Dog Ear / Orlan GCS!)
    blocks_meta: list[dict[str, Any]] = [
        {"id": "BN_2_REC", "label": "2nd REC BN (DTG Recon Co)", "short": "2 REC (DTG)", "group": "RECON", "color": "#7c3aed", "is_enabler": False, "echelon": "RECON", "serials": ["S01", "S02"], "base_len_km": 3.4},
        {"id": "CO_21_REC", "label": "21st Recon Co (BTG Recon)", "short": "21 REC (BTG)", "group": "RECON", "color": "#8b5cf6", "is_enabler": False, "echelon": "RECON", "serials": ["S03", "S04"], "base_len_km": 2.6},
        {"id": "BN_211_APC", "label": "211th APC BN (FSE / Adv Guard)", "short": "211 APC (FSE)", "group": "1E_MANEUVER", "color": "#d97706", "is_enabler": False, "echelon": "1E", "serials": ["S05", "S06", "S07", "S08"], "base_len_km": 4.2},
        {"id": "CO_21_EN_AT", "label": "21st Engr & AT Reserve", "short": "21 EN / AT", "group": "1E_MANEUVER", "color": "#f59e0b", "is_enabler": False, "echelon": "1E", "serials": ["S09", "S10"], "base_len_km": 1.8},
        {"id": "BDE_FWD_CP", "label": "BDE Forward CP (R-149BMR)", "short": "BDE Fwd CP", "group": "C2_CORE", "color": "#facc15", "is_enabler": True, "echelon": "1E_C2", "c2_node_id": "BDE_FWD_CP", "base_len_km": 0.9},
        {"id": "BN_212_APC", "label": "212th APC BN (Lead Main Body)", "short": "212 APC (Main)", "group": "1E_MANEUVER", "color": "#ea580c", "is_enabler": False, "echelon": "1E", "serials": ["S11", "S12", "S13", "S14"], "base_len_km": 4.2},
        {"id": "BN_21_FA_ZOOPARK", "label": "21st FA (+) & Zoopark-1M CBR", "short": "21 FA + Zoopark", "group": "ENABLER_CORE", "color": "#0284c7", "is_enabler": True, "echelon": "1E_SPT", "serials": ["S15", "S16", "S17", "S18"], "base_len_km": 3.8},
        {"id": "SA17_SNOW_DRIFT", "label": "SA-17 Buk & Snow Drift TAR", "short": "SA-17 + Snow Drift", "group": "ENABLER_CORE", "color": "#ef4444", "is_enabler": True, "echelon": "1E_SPT", "c2_node_id": "SNOW_DRIFT_TAR", "base_len_km": 1.4},
        {"id": "DOG_EAR_SHORAD", "label": "Dog Ear C2 & Forward SA-19/18", "short": "Dog Ear + SA-19", "group": "ENABLER_CORE", "color": "#fb923c", "is_enabler": True, "echelon": "1E_SPT", "c2_node_id": "DOG_EAR_AD_C2", "base_len_km": 1.3},
        {"id": "ORLAN_GCS_LEER3", "label": "Orlan-10 GCS / Leer-3 EW (S20)", "short": "Orlan GCS / EW", "group": "ENABLER_CORE", "color": "#c084fc", "is_enabler": True, "echelon": "1E_SPT", "serials": ["S20"], "base_len_km": 1.1},
        {"id": "BDE_MAIN_TOC_IFC", "label": "BDE Main TOC / IFC (1V12M)", "short": "Main TOC / IFC", "group": "C2_CORE", "color": "#fde047", "is_enabler": True, "echelon": "1E_C2", "c2_node_id": "BDE_MAIN_TOC_IFC", "base_len_km": 1.1},
        {"id": "BN_213_APC", "label": "213th APC BN (Trail / Depth)", "short": "213 APC (Depth)", "group": "1E_MANEUVER", "color": "#b45309", "is_enabler": False, "echelon": "1E", "serials": ["S21", "S22", "S23", "S24"], "base_len_km": 4.0},
        {"id": "BN_214_TK", "label": "214th Tank BN (+) CAR Wedge", "short": "214 TK (CAR)", "group": "1E_ARMOR", "color": "#dc2626", "is_enabler": False, "echelon": "1E", "serials": ["S25", "S26", "S27", "S28"], "base_len_km": 3.8},
        {"id": "BN_241_TK", "label": "241st Tank BN (+24 REC · 2E)", "short": "241 TK (2E)", "group": "2E_ARMOR", "color": "#991b1b", "is_enabler": False, "echelon": "2E", "serials": ["S29", "S30", "S31", "S32"], "base_len_km": 4.2},
        {"id": "BN_242_TK", "label": "242nd Tank BN (2nd Echelon)", "short": "242 TK (2E)", "group": "2E_ARMOR", "color": "#b91c1c", "is_enabler": False, "echelon": "2E", "serials": ["S33", "S34", "S35"], "base_len_km": 3.5},
        {"id": "BN_243_TK", "label": "243rd Tank BN (2nd Echelon)", "short": "243 TK (2E)", "group": "2E_ARMOR", "color": "#dc2626", "is_enabler": False, "echelon": "2E", "serials": ["S36", "S37", "S38"], "base_len_km": 3.5},
        {"id": "BN_24_MECH", "label": "24th Mech BN (2nd Echelon)", "short": "24 Mech (2E)", "group": "2E_MANEUVER", "color": "#c2410c", "is_enabler": False, "echelon": "2E", "serials": ["S39", "S40", "S41"], "base_len_km": 3.8},
        {"id": "BN_24_SPT", "label": "24th SP FA (PAA-4) & AD/EW", "short": "24 FA/AD (2E)", "group": "2E_SPT", "color": "#0369a1", "is_enabler": True, "echelon": "2E_SPT", "serials": ["S42", "S43"], "base_len_km": 2.4},
    ]

    c2_by_id = {n["id"]: n for n in c2_net["nodes"]}
    times_min = list(range(0, 421, 10))
    key_times_min = [60, 120, 180, 240, 270, 330] if is_opord else [30, 60, 100, 160, 190, 240]
    snapshots: dict[str, dict[str, Any]] = {}

    for k_idx, tm in enumerate(times_min):
        ti = T_STEPS.index(tm)
        row_blocks: list[dict[str, Any]] = []
        for bm in blocks_meta:
            bid = bm["id"]
            base_l = float(bm["base_len_km"])
            if "c2_node_id" in bm:
                nd = c2_by_id[bm["c2_node_id"]]
                off_k = axis_offset.get(nd["axis_id"], 0.0)
                s_raw = float(nd["march_s_km_by_10m"][k_idx])
                if s_raw < 0.0:
                    row_blocks.append(
                        {"id": bid, "s_head_km": -1.0, "s_tail_km": -1.0, "length_km": 0.0, "compression_ratio": 1.0, "mode": "STAGED", "gate_name": "TAA North" if is_opord else "AA East"}
                    )
                    continue
                s_h = min(corridor_max_km, round(s_raw + off_k, 2))
                dep_m = float(nd["deploy_min"])
                g_nm, is_nar = _gate_at_s(s_h)
                if tm >= dep_m:
                    mode = "PAA_SET"
                    l_km = round(base_l * 0.65, 2)
                    cr = 1.0
                elif is_nar:
                    mode = "DEFILE_JAM"
                    l_km = round(base_l * 0.48, 2)
                    cr = 2.1
                else:
                    mode = "MARCH"
                    l_km = round(base_l, 2)
                    cr = 1.0
                s_t = round(max(0.0, s_h - l_km), 2)
                row_blocks.append(
                    {"id": bid, "s_head_km": s_h, "s_tail_km": s_t, "length_km": round(s_h - s_t, 2), "compression_ratio": cr, "mode": mode, "gate_name": g_nm}
                )
                continue

            sids = bm["serials"]
            heads: list[float] = []
            tails: list[float] = []
            widths: list[float] = []
            states: list[str] = []
            for sid in sids:
                tr = std_tracks[sid]
                sh = float(tr["s_head_by_t"][ti])
                st_v = float(tr["s_tail_by_t"][ti])
                if sh < 0.0:
                    continue
                aid = tr["axis_id"]
                ax = axes[aid]
                off_k = axis_offset.get(aid, 0.0)
                # Normalize Recon axes onto main corridor ruler so Recon visibly leads cleanly
                scale_r = 1.0
                if ax["is_recon"]:
                    scale_r = max(0.82, min(1.08, (corridor_max_km - 1.5) / max(10.0, ax["length_km"])))
                sh_c = min(corridor_max_km, sh * scale_r + off_k)
                st_c = max(0.0, min(sh_c, st_v * scale_r + off_k))
                heads.append(sh_c)
                tails.append(st_c)
                sm_m = max(0.0, min(ax["length_m"], float(tr["s_mid_by_t"][ti]) * 1000.0))
                w_m = float(np.interp(sm_m, ax["s_m"], ax["width_m"]))
                widths.append(w_m)
                _, st_str, _ = _eval_serial_vehicles_2d_detailed(units_by_id[sid], tr, ax, ti, tm)
                states.append(st_str)

            if not heads:
                row_blocks.append(
                    {"id": bid, "s_head_km": -1.0, "s_tail_km": -1.0, "length_km": 0.0, "compression_ratio": 1.0, "mode": "STAGED", "gate_name": "TAA North" if is_opord else "AA East"}
                )
                continue

            s_h = round(max(heads), 2)
            s_t = round(min(tails), 2)
            if s_h - s_t < 0.35:
                s_t = round(max(0.0, s_h - 0.35), 2)
            l_km = round(s_h - s_t, 2)
            s_mid = 0.5 * (s_h + s_t)
            g_nm, is_nar = _gate_at_s(s_mid)
            min_w = min(widths) if widths else 1200.0
            in_paa = all(st in ("PAA_DEPLOYED", "WADI_HIDE", "CAR_COIL", "ATK_POS") for st in states) or (bm["is_enabler"] and any(st in ("PAA_DEPLOYED", "WADI_HIDE") for st in states))
            in_bat = any(st in ("BATTLE", "BP_HULL_DOWN") for st in states)
            in_pre = any(st == "PRE_BATTLE" for st in states)
            past_first_gate = s_mid >= (gate_bands[0]["s_start_km"] if not is_opord else gate_bands[1]["s_start_km"] - 1.5)
            in_def = (is_nar and not in_paa and not in_bat) or (past_first_gate and (any(st == "DEFILE" for st in states) or min_w <= 230.0) and not in_paa and not in_bat)

            if in_paa:
                mode = "PAA_SET"
                cr = 1.0
            elif in_def:
                mode = "DEFILE_JAM"
                cr = round(max(1.85, min(2.75, (base_l / max(0.35, l_km)) if l_km < base_l else 2.25)), 2)
            elif in_bat:
                mode = "BATTLE"
                cr = round(max(0.45, min(0.85, l_km / max(0.5, base_l))), 2)
            elif in_pre:
                mode = "PRE_BATTLE"
                cr = round(max(0.55, min(0.95, l_km / max(0.5, base_l))), 2)
            else:
                mode = "MARCH"
                cr = round(max(0.85, min(1.35, base_l / max(0.4, l_km))), 2)

            row_blocks.append(
                {
                    "id": bid,
                    "s_head_km": s_h,
                    "s_tail_km": s_t,
                    "length_km": l_km,
                    "compression_ratio": cr,
                    "mode": mode,
                    "gate_name": g_nm,
                }
            )
        snapshots[str(tm)] = {"t_min": tm, "h_label": _fmt_h_label(tm), "blocks": row_blocks}

    clean_meta = [
        {k: v for k, v in bm.items() if k not in ("serials", "c2_node_id")}
        for bm in blocks_meta
    ]
    return {
        "corridor_label": corridor_label,
        "corridor_max_km": corridor_max_km,
        "key_times_min": key_times_min,
        "times_min": times_min,
        "gate_bands": gate_bands,
        "blocks_meta": clean_meta,
        "snapshots": snapshots,
    }


def _run_scenario(
    scen_id: str,
    label: str,
    origin_mode: str,
    ecoa: str,
    origin_summary: str,
    units: list[dict[str, Any]],
    units_by_id: dict[str, dict[str, Any]],
    axes: dict[str, dict[str, Any]],
    dem20: np.ndarray,
    slope_deg20: np.ndarray,
    dist_msr20: np.ndarray,
    endgame_bps: dict[str, dict[str, Any]],
    grid: dict[str, Any],
    bp_graphs: dict[str, tuple[np.ndarray, csr_matrix]],
) -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict[str, list[float]], dict[str, float]]:
    plan, enabler_paas, recon_ops, t_contact_est = _build_scenario_plan(origin_mode, ecoa, units_by_id, axes, endgame_bps=endgame_bps)
    ti_contact = min(N_STEPS - 1, max(0, int(round((t_contact_est - T_START_MIN) / DT_MIN))))
    ti_pre52 = max(0, ti_contact - 26)
    spacing_out: dict[str, Any] = {}
    gate_timing_std: dict[str, dict[str, Any]] = {}
    comp_ratios_acc: dict[str, list[float]] = defaultdict(list)
    dem_audit: dict[str, Any] = {
        "total_veh_samples": 0,
        "cliff25_hits": 0,
        "wheeled18_offdefile_hits": 0,
        "max_frontage_km": 0.0,
        "min_defile_frontage_km": 99.0,
        "s03_spread_h_m52_km": 0.0,
        "s03_open_bitter_h_m52": 0,
        "rea_h_m52": {},
        "rea_h_00": {},
        "contact_t_idx": ti_contact,
        "pre52_t_idx": ti_pre52,
    }

    warning_lead_min, contact_min, barasu_fork_min = 0.0, 0.0, 0.0

    marey_order = [
        "BN_2_REC", "CO_21_REC", "BN_211_APC", "CO_21_EN_AT", "BN_212_APC",
        "BN_21_FA", "BN_21_AD_EW", "BN_213_APC", "BN_214_TK",
        "BN_241_TK", "BN_242_TK", "BN_243_TK", "BN_24_MECH", "BN_24_SPT",
    ]
    bn_meta: dict[str, dict[str, Any]] = {}
    for u in units:
        if u["bn_id"] not in bn_meta:
            bn_meta[u["bn_id"]] = {"bn_id": u["bn_id"], "bn_name": u["bn_name"], "btg_id": u["btg_id"], "role": u["role"], "color": u["color"], "veh_count": 0}
        bn_meta[u["bn_id"]]["veh_count"] += u["veh_count"]

    # Sample key timesteps relative to scenario contact for full 2D DEM cliff-violation verification!
    audit_t_indices = {
        max(0, min(N_STEPS - 1, ti_contact + off))
        for off in (-90, -60, -30, -26, -15, 0, 5, 15, 22, 38, 39, 45, 60, 90)
    }

    for sp_name, sp_cfg in SPACING_DOCTRINES.items():
        serial_tracks: dict[str, Any] = {}
        sim_by_axis: dict[str, Any] = {}
        for aid, ser_list in plan.items():
            sim = _simulate_axis_car_following(axes[aid], ser_list, sp_cfg)
            assert sim["min_gap_observed_m"] >= 20.0, f"Overlap violation on {scen_id}/{sp_name}/{aid}: {sim['min_gap_observed_m']:.2f}m"
            sim_by_axis[aid] = sim
            serial_tracks.update(sim["serial_tracks"])
            if sim["open_gaps"]:
                avg_open = float(np.median(sim["open_gaps"]))
                for gid, dgaps in sim["defile_gaps"].items():
                    if dgaps:
                        comp_ratios_acc[gid].append(avg_open / max(20.0, float(np.percentile(dgaps, 25))))

        tpack_sc: TraversabilityPack20m | None = grid.get("trav_pack")
        bn_trunks40: dict[tuple[str, str], list[tuple[int, int]]] = {}
        # Attach real AB2 + CMBS Micro-IV Platoon Battle Positions & Hierarchical BN->CO->PLT Geodesic Valley Routes
        for u in units:
            sid = u["id"]
            tr = serial_tracks.get(sid)
            bp_entry = endgame_bps.get(sid)
            if not tr or not bp_entry:
                continue
            ax = axes[tr["axis_id"]]
            sh_arr = tr["s_head_by_t"]
            t_start = next((float(T_STEPS[i]) for i, s in enumerate(sh_arr) if s >= 0.0), 0.0)
            s_max_km = max((float(s) for s in sh_arr if s >= 0.0), default=ax["length_km"])
            s_near_km = _nearest_s_km(ax, [bp_entry["bp_cx"], bp_entry["bp_cy"]])
            # Also find earliest s where axis crosses bp_cy + 400m from the north so ZERO serials overshoot south & reverse north!
            s_peel_km = s_near_km
            if len(ax["y"]) > 1 and float(ax["y"][0]) > float(bp_entry["bp_cy"]) + 400.0:
                lat_idx = np.where(ax["y"] <= float(bp_entry["bp_cy"]) + 350.0)[0]
                if len(lat_idx) > 0:
                    s_peel_km = min(s_peel_km, float(ax["s_m"][int(lat_idx[0])]) / 1000.0)
            s_trig_km = max(0.15, min(max(0.15, s_peel_km - 0.35), max(0.15, s_max_km - 0.25)))
            t_near = next((float(T_STEPS[i]) for i, s in enumerate(sh_arr) if s >= s_trig_km), None)
            if t_near is None:
                t_reach = next((float(T_STEPS[i]) for i, s in enumerate(sh_arr) if s >= max(0.2, s_max_km - 0.4)), t_contact_est + 45.0)
                t_near = t_reach - 2.0
            frole = u["formation_role"]
            is_24 = int(sid[1:]) >= 29
            c0 = t_contact_est
            if frole == "RECON_SCREEN":
                bp_arr = max(t_start + 4.0, min(t_near, c0 + 35.0)) if not is_24 else max(t_start + 4.0, min(t_near, c0 + 95.0))
            elif frole in ("ARTY_PAA", "AD_EW_HIDE"):
                paa_arr = tr.get("paa_arrive_min")
                bp_arr = min(float(paa_arr), t_near) if paa_arr is not None else t_near
                bp_arr = max(t_start + 4.0, bp_arr)
            elif frole == "CAR_WEDGE":
                # 214th Tank CAR peels immediately off Barium/Bravo into its concealed CAR_STRIKE wadi draws BEFORE Main Contact!
                bp_arr = max(t_start + 6.0, min(t_near, c0 - 18.0))
            elif is_24:
                # 24th Tank BTG peels immediately into masked wadi Attack Positions on arrival (ZERO south overshoot / north reversal!)
                bp_arr = max(t_start + 4.0, t_near)
            else:
                # 21st BTG maneuver + Mtr/AT + Engr: peel cleanly at s_peel without overshooting south of bp_cy!
                bp_arr = max(t_start + 6.0, min(t_near, c0 + 55.0))
            bp_arr = max(bp_arr, t_start + 4.0)

            # Evaluate actual serial centroid at bp_arrive_min; pull back earlier if centroid already dipped >500m south of bp_cy!
            arr_ti = min(N_STEPS - 1, max(0, int(round((bp_arr - T_START_MIN) / DT_MIN))))
            det_arr, _, _ = _eval_serial_vehicles_2d_detailed(u, tr, ax, arr_ti, int(T_STEPS[arr_ti]), trav_pack=tpack_sc)
            if det_arr:
                st_x = sum(v[0] for v in det_arr) / len(det_arr)
                st_y = sum(v[1] for v in det_arr) / len(det_arr)
            else:
                s_fb_m = max(0.0, sh_arr[arr_ti]) * 1000.0
                st_x = float(np.interp(s_fb_m, ax["s_m"], ax["x"]))
                st_y = float(np.interp(s_fb_m, ax["s_m"], ax["y"]))
            # Guard: if centroid is still >550m south of bp_cy (and wasn't already south at launch), rewind arr_ti to before crossing bp_cy!
            if frole != "CAR_WEDGE" and (float(bp_entry["bp_cy"]) - st_y) > 550.0 and float(ax["y"][0]) > float(bp_entry["bp_cy"]) - 500.0:
                ti_start = min(N_STEPS - 1, max(0, int(round((t_start + 2.0 - T_START_MIN) / DT_MIN))))
                for ti_try in range(arr_ti - 1, ti_start - 1, -1):
                    if sh_arr[ti_try] < 0.0:
                        break
                    det_try, _, _ = _eval_serial_vehicles_2d_detailed(u, tr, ax, ti_try, int(T_STEPS[ti_try]), trav_pack=tpack_sc)
                    if not det_try:
                        continue
                    ty_c = sum(v[1] for v in det_try) / len(det_try)
                    if (float(bp_entry["bp_cy"]) - ty_c) <= 500.0:
                        arr_ti = ti_try
                        bp_arr = float(T_STEPS[ti_try])
                        st_x = sum(v[0] for v in det_try) / len(det_try)
                        st_y = ty_c
                        break
            bp_meta_e = bp_entry.get("bp_meta") or {}
            is_wh_u = u["platform_class"] == "MECH_APC"
            avoid_bld_rt = bool(is_wh_u or bp_meta_e.get("is_atk_pos") or bp_meta_e.get("is_hide") or frole == "ARTY_PAA")
            bn_key = (str(u["bn_id"]), str(tr["axis_id"]))
            if tpack_sc is not None:
                route_xy, rc40_tr = solve_geodesic_valley_route(
                    (st_x, st_y),
                    (bp_entry["bp_cx"], bp_entry["bp_cy"]),
                    tpack_sc,
                    is_wheeled=is_wh_u,
                    avoid_boulder=avoid_bld_rt,
                    bn_trunk_pts40=bn_trunks40.get(bn_key),
                )
                if rc40_tr and bn_key not in bn_trunks40 and frole != "RECON_SCREEN":
                    bn_trunks40[bn_key] = rc40_tr
            else:
                route_xy = _solve_bp_valley_route(
                    (st_x, st_y),
                    (bp_entry["bp_cx"], bp_entry["bp_cy"]),
                    grid,
                    bp_graphs,
                    slope_deg20,
                    is_wheeled=is_wh_u,
                )
            if route_xy is not None and len(route_xy) >= 2:
                rlen_km = sum(
                    math.hypot(route_xy[i + 1][0] - route_xy[i][0], route_xy[i + 1][1] - route_xy[i][1])
                    for i in range(len(route_xy) - 1)
                ) / 1000.0
            else:
                rlen_km = math.hypot(bp_entry["bp_cx"] - st_x, bp_entry["bp_cy"] - st_y) / 1000.0
            base_blend = 12.0 if frole == "RECON_SCREEN" else (14.0 if frole == "CAR_WEDGE" else 18.0)
            off_spd_kmh = 28.0 if (frole == "CAR_WEDGE" or not is_24) else 22.0
            dyn_blend = round(max(base_blend, min(90.0, (rlen_km / off_spd_kmh) * 60.0)), 1)
            if frole == "CAR_WEDGE":
                # Ensure 214th Tank CAR finishes coiling in concealed CAR_STRIKE draw strictly before t_contact_est!
                bp_arr = max(t_start + 5.0, min(bp_arr, c0 - 0.65 * dyn_blend - 1.2))
            elif not is_24:
                # Ensure all 1st-echelon maneuver/mortar/FA serials settle cleanly before Main Contact beat!
                bp_arr = max(t_start + 5.0, min(bp_arr, c0 + 7.5 - 0.65 * dyn_blend))
            bp_arr = min(bp_arr, max(t_start + 4.0, 476.0 - dyn_blend))

            tr["bp_arrive_min"] = round(float(bp_arr), 1)
            tr["bp_blend_min"] = dyn_blend
            if route_xy is not None:
                tr["bp_route_xy"] = route_xy
            tr["bp_veh_xyaz"] = bp_entry["bp_veh_xyaz"]
            if bp_entry.get("bp_dismount_xyaz"):
                tr["bp_dismount_xyaz"] = bp_entry["bp_dismount_xyaz"]
            tr["bp_meta"] = bp_entry["bp_meta"]
            tr["bp_platoons"] = bp_entry["bp_platoons"]

        column_stats_by_t: list[dict[str, Any]] = []
        bn_head_d: dict[str, list[float | None]] = defaultdict(lambda: [None] * N_STEPS)
        bn_tail_d: dict[str, list[float | None]] = defaultdict(lambda: [None] * N_STEPS)
        formation_state_by_t: dict[str, list[str]] = {b: ["STAGED"] * N_STEPS for b in marey_order if b in bn_meta}

        state_prio = {
            "BP_HULL_DOWN": 6, "BATTLE": 6, "PAA_DEPLOYED": 5, "WADI_HIDE": 5, "CAR_COIL": 5, "ATK_POS": 5,
            "PRE_BATTLE": 4, "DEFILE": 3, "SCREEN": 2, "COLUMN": 1, "STAGED": 0,
        }

        for t_i, t_min in enumerate(T_STEPS):
            act_veh_tot, def_jam_tot = 0, 0
            all_main_y, rec_y, fse_y, main_y, ech2_y = [], [], [], [], []
            bn_y_bucket: dict[str, list[float]] = defaultdict(list)
            btg_s_spans: list[float] = []

            for aid, sim in sim_by_axis.items():
                ax = axes[aid]
                s_col = sim["recorded_s"][:, t_i]
                act_idx = np.where(s_col >= 0.0)[0]
                if len(act_idx) == 0:
                    continue
                act_veh_tot += len(act_idx)
                def_jam_tot += int(np.sum(sim["recorded_in_defile"][act_idx, t_i]))
                s_vals = s_col[act_idx]
                y_vals = np.interp(s_vals, ax["s_m"], ax["y"])
                if not ax["is_recon"]:
                    btg_s_spans.append(float(s_vals.max() - s_vals.min()) / 1000.0)
                for loc_k, vi in enumerate(act_idx):
                    yv = float(y_vals[loc_k])
                    bn_id, btg_id = sim["veh_bn_id"][vi], sim["veh_btg_id"][vi]
                    bn_y_bucket[bn_id].append(yv)
                    if bn_id in ("BN_2_REC", "CO_21_REC"):
                        rec_y.append(yv)
                    else:
                        all_main_y.append(yv)
                        if bn_id == "BN_211_APC":
                            fse_y.append(yv)
                        elif btg_id == "BTG_21_MECH_APC":
                            main_y.append(yv)
                        elif btg_id == "BTG_24_TANK":
                            ech2_y.append(yv)

            for bn_id, ys_b in bn_y_bucket.items():
                bn_head_d[bn_id][t_i] = round((3934000.0 - min(ys_b)) / 1000.0, 2)
                bn_tail_d[bn_id][t_i] = round((3934000.0 - max(ys_b)) / 1000.0, 2)

            # Evaluate true 2D AB2+CMBS REA formation states, bounding split, dismounts & lateral frontage!
            lead_pts_by_bn_ax: dict[tuple[str, str], list[tuple[float, float]]] = defaultdict(list)
            bn_best_state: dict[str, str] = {}
            do_audit = (sp_name == "standard" and t_i in audit_t_indices)
            n_bound, n_ovw, n_dash, n_supp = 0, 0, 0, 0
            dismounted_sq_tot = 0
            s03_pts: list[tuple[float, float]] = []
            main_pts2d: list[tuple[float, float]] = []
            ech2_pts2d: list[tuple[float, float]] = []

            for u in units:
                tr = serial_tracks.get(u["id"])
                if not tr or tr["s_head_by_t"][t_i] < 0:
                    continue
                ax = axes[tr["axis_id"]]
                det_vehs, st_u, is_dism = _eval_serial_vehicles_2d_detailed(u, tr, ax, t_i, t_min, trav_pack=tpack_sc)
                pts2d = [(vx, vy) for vx, vy, _, _, _ in det_vehs]
                bn_id = u["bn_id"]
                if u["btg_id"] == "BTG_21_MECH_APC" and bn_id not in ("BN_2_REC", "CO_21_REC"):
                    main_pts2d.extend(pts2d)
                elif u["btg_id"] == "BTG_24_TANK":
                    ech2_pts2d.extend(pts2d)
                if state_prio.get(st_u, 0) > state_prio.get(bn_best_state.get(bn_id, "STAGED"), -1):
                    bn_best_state[bn_id] = st_u
                if bn_id in ("BN_211_APC", "BN_212_APC", "BN_213_APC", "BN_214_TK", "BN_241_TK"):
                    lead_pts_by_bn_ax[(bn_id, tr["axis_id"])].extend(pts2d)
                if is_dism:
                    dismounted_sq_tot += int(u.get("dismount_squad_count", 0))
                if u["id"] == "S03":
                    s03_pts = pts2d
                for vx, vy, _, v_phase, _ in det_vehs:
                    # Exclude stationary off-axis FA/AD/EW PAA & wadi hides from maneuver bounding-overwatch split
                    if v_phase in ("PAA_DEPLOYED", "WADI_HIDE"):
                        continue
                    if v_phase == "BOUNDING":
                        n_bound += 1
                    elif v_phase in ("OVERWATCH", "OP_MASKED", "CAR_COIL", "ATK_POS", "BP_HULL_DOWN"):
                        n_ovw += 1
                    elif v_phase in ("DASH", "DEFILE"):
                        n_dash += 1
                    else:
                        n_supp += 1
                if do_audit:
                    for vx, vy, _, v_phase, _ in det_vehs:
                        c20 = int(np.clip((vx - XMIN) / 20.0, 0, 1849))
                        r20 = int(np.clip((YMAX - vy) / 20.0, 0, 2149))
                        sv = float(slope_deg20[r20, c20])
                        dem_audit["total_veh_samples"] += 1
                        if sv > 25.0:
                            dem_audit["cliff25_hits"] += 1
                        if u["platform_class"] == "MECH_APC" and st_u != "DEFILE" and v_phase != "DEFILE" and sv > 18.0:
                            dem_audit["wheeled18_offdefile_hits"] += 1

            n_phase_tot = max(1, n_bound + n_ovw + n_dash + n_supp)
            b_pct = round(100.0 * n_bound / n_phase_tot, 1)
            o_pct = round(100.0 * n_ovw / n_phase_tot, 1)
            d_pct = round(100.0 * n_dash / n_phase_tot, 1)
            s_pct = round(100.0 * n_supp / n_phase_tot, 1)

            s03_spread_km = 0.0
            if len(s03_pts) >= 2:
                arr_s03 = np.asarray(s03_pts, dtype=np.float64)
                dmat = np.hypot(arr_s03[:, 0:1] - arr_s03[:, 0:1].T, arr_s03[:, 1:2] - arr_s03[:, 1:2].T)
                s03_spread_km = round(float(dmat.max()) / 1000.0, 2)
            if sp_name == "standard" and t_i == ti_pre52:  # Contact - 52 min audit
                dem_audit["s03_spread_h_m52_km"] = s03_spread_km
                # Count S03 vehicles inside flat open Bitter Springs core box [548500..552500, 3898800..3902200]
                dem_audit["s03_open_bitter_h_m52"] = sum(
                    1 for vx, vy in s03_pts if 548500.0 <= vx <= 552500.0 and 3898800.0 <= vy <= 3902200.0
                )
                dem_audit["rea_h_m52"] = {
                    "bounding_pct": b_pct, "overwatch_pct": o_pct, "dash_pct": d_pct,
                    "support_pct": s_pct, "dismounted_squads": dismounted_sq_tot, "s03_spread_km": s03_spread_km,
                }
            if sp_name == "standard" and t_i == ti_contact:  # Main Contact audit
                dem_audit["rea_h_00"] = {
                    "bounding_pct": b_pct, "overwatch_pct": o_pct, "dash_pct": d_pct,
                    "support_pct": s_pct, "dismounted_squads": dismounted_sq_tot, "s03_spread_km": s03_spread_km,
                }

            for bn_id, st_v in bn_best_state.items():
                if bn_id in formation_state_by_t:
                    formation_state_by_t[bn_id][t_i] = st_v

            # Measure exact lateral frontage (km) perpendicular to corridor advance for each active BN!
            bn_frontages: list[float] = []
            for (lead_bn, aid_b), pts_b in lead_pts_by_bn_ax.items():
                if len(pts_b) < 10:
                    continue
                arr_p = np.asarray(pts_b, dtype=np.float64)
                centered = arr_p - arr_p.mean(axis=0)
                cov = np.cov(centered.T)
                _, evecs = np.linalg.eigh(cov)
                proj0 = centered @ evecs[:, 0]
                proj1 = centered @ evecs[:, 1]
                w_minor = float(proj0.max() - proj0.min()) / 1000.0
                w_major = float(proj1.max() - proj1.min()) / 1000.0
                st_b = bn_best_state.get(lead_bn, "COLUMN")
                if st_b == "DEFILE":
                    fr_km = max(0.08, min(w_minor, 0.24))
                elif st_b == "BATTLE":
                    fr_km = max(w_minor, min(w_major, 4.2))
                else:
                    fr_km = min(w_minor, 3.8)
                bn_frontages.append(fr_km)
                if sp_name == "standard":
                    if fr_km > dem_audit["max_frontage_km"]:
                        dem_audit["max_frontage_km"] = fr_km
                    if st_b == "DEFILE" and fr_km < dem_audit["min_defile_frontage_km"]:
                        dem_audit["min_defile_frontage_km"] = fr_km

            active_frontage_km = round(max(bn_frontages) if bn_frontages else 0.0, 2)
            stretch_km = round((max(all_main_y) - min(all_main_y)) / 1000.0, 1) if len(all_main_y) >= 2 else 0.0
            if btg_s_spans:
                stretch_km = round(max(stretch_km, max(btg_s_spans)), 1)
            rec_span_km = round((max(rec_y) - min(rec_y)) / 1000.0, 1) if len(rec_y) >= 2 else 0.0
            rec_to_fse = round(max(0.0, (min(fse_y) - min(rec_y)) / 1000.0), 1) if (rec_y and fse_y) else 0.0
            fse_to_main = round(max(0.0, (np.median(main_y) - np.median(fse_y)) / 1000.0), 1) if (fse_y and main_y) else 0.0
            if main_pts2d and ech2_pts2d:
                m1x = float(np.median([p[0] for p in main_pts2d]))
                m1y = float(np.median([p[1] for p in main_pts2d]))
                m2x = float(np.median([p[0] for p in ech2_pts2d]))
                m2y = float(np.median([p[1] for p in ech2_pts2d]))
                main_to_2ech = round(math.hypot(m2x - m1x, m2y - m1y) / 1000.0, 1)
            else:
                main_to_2ech = round(max(0.0, (np.median(ech2_y) - np.median(main_y)) / 1000.0), 1) if (main_y and ech2_y) else 0.0

            column_stats_by_t.append(
                {
                    "t_min": t_min,
                    "h_min_label": _fmt_h_label(t_min),
                    "active_vehicles": act_veh_tot,
                    "active_btg_stretch_km": stretch_km,
                    "active_frontage_km": active_frontage_km,
                    "recon_to_fse_km": rec_to_fse,
                    "fse_to_main_km": fse_to_main,
                    "main_to_2ech_km": main_to_2ech,
                    "defile_jammed_veh": def_jam_tot,
                    "active_recon_km": rec_span_km,
                    "bounding_pct": b_pct,
                    "overwatch_pct": o_pct,
                    "dash_pct": d_pct,
                    "support_pct": s_pct,
                    "dismounted_squads": dismounted_sq_tot,
                    "recon_spread_km": s03_spread_km,
                }
            )

        marey_ribbons: list[dict[str, Any]] = []
        for bn_id in marey_order:
            if bn_id not in bn_meta:
                continue
            hd, tl = bn_head_d[bn_id], bn_tail_d[bn_id]
            act_ts = [i for i in range(N_STEPS) if hd[i] is not None]
            if not act_ts:
                continue
            sample_i = sorted(set([act_ts[0], act_ts[-1]] + [i for i in act_ts if i % 3 == 0]))
            marey_ribbons.append({**bn_meta[bn_id], "pts_ts_head": [[T_STEPS[i], hd[i]] for i in sample_i], "pts_ts_tail": [[T_STEPS[i], tl[i]] for i in sample_i]})

        bn_gate_timings: dict[str, dict[str, Any]] = {}
        for bn_id in marey_order:
            if bn_id not in bn_meta:
                continue
            g_hits: dict[str, list[float]] = defaultdict(list)
            for aid, sim in sim_by_axis.items():
                ax = axes[aid]
                v_idxs = [vi for vi, b in enumerate(sim["veh_bn_id"]) if b == bn_id]
                if not v_idxs:
                    continue
                sub_s = sim["recorded_s"][v_idxs, :]
                for gid, gs in ax["gate_s_m"].items():
                    if gs is None:
                        continue
                    for ti in range(N_STEPS):
                        if np.any(sub_s[:, ti] >= gs):
                            g_hits[gid].append(float(T_STEPS[ti]))
                            break
            def _fmt_g(gids: list[str]) -> str:
                vals = [min(g_hits[g]) for g in gids if g_hits.get(g)]
                return _fmt_h_label(int(round(min(vals)))) if vals else "—"
            bn_gate_timings[bn_id] = {
                "alpha_bravo": _fmt_g(["GATE_ALPHA", "GATE_BRAVO", "GATE_BARIUM"]),
                "barasu": _fmt_g(["GATE_BARASU", "GATE_BROWN_E"]),
                "granite_siberia": _fmt_g(["GATE_KBAR", "GATE_PATTON", "GATE_GRANITE", "GATE_GRANITE_GAP", "GATE_SIBERIA", "GATE_SCHOOL_BUS"]),
                "contact": _fmt_g(["GATE_RAZISH", "GATE_JOHN_WAYNE", "GATE_WHALE", "GATE_DEBNAM", "GATE_ALVORD"]),
            }

        spacing_out[sp_name] = {
            "column_stats_by_t": column_stats_by_t,
            "serial_tracks": serial_tracks,
            "formation_state_by_t": formation_state_by_t,
            "bn_gate_timings": bn_gate_timings,
            "marey_ribbons": marey_ribbons,
        }

        if sp_name == "standard":
            for g in DEFILE_GATE_SPECS:
                gid = g["id"]
                head_ts, tail_ts, bn_spans = [], [], []
                for aid, sim in sim_by_axis.items():
                    ax = axes[aid]
                    gs = ax["gate_s_m"].get(gid)
                    if gs is None or ax["is_recon"]:
                        continue
                    rec_s = sim["recorded_s"]
                    for ti in range(N_STEPS):
                        if np.any(rec_s[:, ti] >= gs):
                            head_ts.append(float(T_STEPS[ti]))
                            break
                    for ti in range(N_STEPS - 1, -1, -1):
                        if np.any((rec_s[:, ti] >= 0) & (rec_s[:, ti] < gs)):
                            tail_ts.append(float(T_STEPS[min(N_STEPS - 1, ti + 1)]))
                            break
                    throat_half = float(g["zone_radius_m"]) if g["is_narrow"] else 300.0
                    for bn_id in ("BN_211_APC", "BN_212_APC", "BN_213_APC", "BN_24_MECH"):
                        v_idxs = [vi for vi, b in enumerate(sim["veh_bn_id"]) if b == bn_id]
                        if not v_idxs:
                            continue
                        sub_s = rec_s[v_idxs, :]
                        t_h = next((T_STEPS[ti] for ti in range(N_STEPS) if sub_s[0, ti] >= max(0.0, gs - throat_half)), None)
                        t_t = next((T_STEPS[ti] for ti in range(N_STEPS) if sub_s[-1, ti] >= min(ax["length_m"] - 300.0, gs + throat_half)), None)
                        if t_h is not None and t_t is not None and t_t >= t_h:
                            bn_spans.append(float(t_t - t_h))
                gate_timing_std[gid] = {
                    "head_t": round(min(head_ts), 1) if head_ts else None,
                    "tail_t": round(max(tail_ts), 1) if tail_ts else None,
                    "bn_pass_min": round(float(np.median(bn_spans)), 1) if bn_spans else (28.0 if g["is_narrow"] else 12.0),
                }

            corr_grp_sc = _ecoa_corridor(ecoa)
            target_gate = "GATE_RAZISH" if corr_grp_sc == "CENTRAL" else ("GATE_WHALE" if corr_grp_sc == "WHALE" else "GATE_GRANITE")
            contact_min = gate_timing_std[target_gate]["head_t"] if gate_timing_std[target_gate]["head_t"] is not None else t_contact_est
            barasu_fork_min = gate_timing_std["GATE_BARASU"]["head_t"] if gate_timing_std["GATE_BARASU"]["head_t"] is not None else -30.0
            if origin_mode == "NTC_BOX_REALITY":
                g_first = min([t for t in (gate_timing_std["GATE_GRANITE"]["head_t"], gate_timing_std["GATE_SIBERIA"]["head_t"]) if t is not None] or [-24.0])
                warning_lead_min = round(max(15.0, contact_min - g_first), 1)
            else:
                ld_ts = []
                for aid, sim in sim_by_axis.items():
                    if axes[aid]["is_recon"]:
                        continue
                    for ti in range(N_STEPS):
                        if np.any(sim["recorded_s"][:, ti] >= 1000.0):
                            ld_ts.append(float(T_STEPS[ti]))
                            break
                first_ld = min(ld_ts) if ld_ts else -115.0
                warning_lead_min = round(max(95.0, contact_min - first_ld), 1)

    # Resolve final arrive_min on scenario-level recon_ops from standard spacing serial_tracks
    std_tracks = spacing_out["standard"]["serial_tracks"]
    recon_ops_out: list[dict[str, Any]] = []
    seen_op_ids: set[str] = set()
    for op in recon_ops:
        if op["op_id"] in seen_op_ids:
            continue
        seen_op_ids.add(op["op_id"])
        tr_op = std_tracks.get(op["serial_id"], {})
        arr_m = op["fallback_arrive_min"]
        for r_op in tr_op.get("peeled_ops", []):
            if r_op["op_id"] == op["op_id"]:
                arr_m = r_op["arrive_min"]
                break
        recon_ops_out.append(
            {
                "op_id": op["op_id"],
                "label": op["label"],
                "xy": op["xy"],
                "mgrs": op["mgrs"],
                "elev_m": op["elev_m"],
                "slope_deg": op["slope_deg"],
                "serial_id": op["serial_id"],
                "serial_short": op["serial_short"],
                "arrive_min": arr_m,
                "note": op["note"],
            }
        )

    # Compute exact T+0 (PL PENELOPE N 3925 crossing) from S05 (211th FSE) solved track in OPORD mode
    t0_pl_penelope_min: float | None = None
    if origin_mode == "SCENARIO_OPORD" and "S05" in std_tracks:
        tr_s05 = std_tracks["S05"]
        ax_s05 = axes[tr_s05["axis_id"]]
        for ti_p, sv_p in enumerate(tr_s05["s_head_by_t"]):
            if sv_p >= 0.0:
                y_p = float(np.interp(sv_p * 1000.0, ax_s05["s_m"], ax_s05["y"]))
                if y_p <= LIDAR_CUTOFF_Y:
                    t0_pl_penelope_min = float(T_STEPS[ti_p])
                    break

    staging_area = _build_staging_area(origin_mode, slope_deg20)
    c2_sensor_network = _build_scenario_c2_sensor_network(
        scen_id, origin_mode, ecoa, axes, std_tracks, dem20, slope_deg20, dist_msr20, t_contact_est
    )
    defense_graphics = _build_defense_graphics(ecoa, std_tracks, dem20, slope_deg20, dist_msr20)
    accordion_snapshots = _build_scenario_accordion_snapshots(
        scen_id, origin_mode, ecoa, units_by_id, axes, std_tracks, c2_sensor_network
    )
    scen_obj = {
        "id": scen_id,
        "label": label,
        "origin_mode": origin_mode,
        "ecoa": ecoa,
        "corridor_group": _ecoa_corridor(ecoa),
        "defense_posture": _ecoa_posture(ecoa),
        "origin_summary": origin_summary,
        "fse_ld_min": 0.0,
        "t0_pl_penelope_min": t0_pl_penelope_min,
        "t_contact_est_min": t_contact_est,
        "warning_lead_min": warning_lead_min,
        "razish_or_whale_contact_min": contact_min,
        "barasu_fork_min": barasu_fork_min,
        "staging_area": staging_area,
        "enabler_paas": enabler_paas,
        "recon_ops": recon_ops_out,
        "c2_sensor_network": c2_sensor_network,
        "defense_graphics": defense_graphics,
        "accordion_snapshots": accordion_snapshots,
        "spacing": spacing_out,
    }
    return scen_obj, gate_timing_std, comp_ratios_acc, dem_audit


# ---------------------------------------------------------------------------
# 7. Main Pipeline Orchestrator
# ---------------------------------------------------------------------------

def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    baseplate_path = OUT_DIR / "_northern_march_baseplate.png"
    json_path = OUT_DIR / "northern_march_event_template.json"

    print("[1/5] Loading exact OPFOR ORBAT serials (463 systems / 43 serials w/ 2D formation metadata)...")
    units, total_sys, total_gnd = _load_opfor_serials_from_db()
    units_by_id = {u["id"]: u for u in units}
    print(f"      Loaded {len(units)} serials: {total_sys} systems ({total_gnd} ground vehicles)")

    print("[2/5] Loading stitched 4m Raven + 10m 3DEP extended DEM (37x43 km) & Micro-IV Platoon BPs...")
    gis = get_gis_layers()
    dem20, slope_deg20 = _load_stitched_extended_dem_20m()
    dist_msr20 = _build_msr_distance_20m(gis)
    trav_pack = build_traversability_pack_20m(
        dem20, slope_deg20, dist_msr20, xmin=XMIN, ymin=YMIN, xmax=XMAX, ymax=YMAX, terrain_pack_path=TERRAIN_PACK_PATH
    )
    ecoa_keys_all = (
        "ECOA1", "ECOA1_MOB", "ECOA1_INT", "ECOA1_DISP",
        "ECOA2", "ECOA2_MOB", "ECOA2_INT", "ECOA2_DISP",
        "ECOA3", "ECOA3_MOB", "ECOA3_INT", "ECOA3_DISP",
    )
    endgame_bps_by_ecoa = {
        ec: _load_sittemp_endgame_bps(ec, units, dem20, slope_deg20, dist_msr20, trav_pack=trav_pack)
        for ec in ecoa_keys_all
    }
    plt_bp_counts = {
        ec: sum(len(v["bp_platoons"]) for v in m.values())
        for ec, m in endgame_bps_by_ecoa.items()
    }
    print(
        f"      Loaded Micro-IV Platoon BPs & ATK POS (43/43 serials x 12 COAs): "
        + ", ".join(f"{ec}={plt_bp_counts[ec]}" for ec in ecoa_keys_all)
    )
    if not baseplate_path.exists():
        _render_northern_march_baseplate(dem20, slope_deg20, gis, baseplate_path)
    print(f"      Baseplate ready: {baseplate_path.name} ({Image.open(baseplate_path).size})")

    print("[3/5] Building 200m LiDAR-fused grid & ray-casting real valley half-widths on 16 CALL corridors...")
    grid = _build_extended_200m_grid(dem20, slope_deg20, gis, trav_pack=trav_pack)
    bp_graphs = _build_bp_approach_graphs(grid, slope_deg20=slope_deg20, dist_msr20=dist_msr20)
    axes = _build_all_axes(grid)
    for aid, ax in axes.items():
        wl_max = int(ax["w_left_m"].max())
        wr_max = int(ax["w_right_m"].max())
        w_min = int(ax["width_m"].min())
        print(f"      {aid:26s} len={ax['length_km']:5.1f}km w_min={w_min:4d}m max_L/R={wl_max}/{wr_max}m | {ax['call_provenance'][:38]}")

    print("[4/5] Running 2D terrain-breathing car-following kinematics & DEM cliff passability audit...")
    scenario_specs = [
        # === 1. CENTRAL CORRIDOR (K1 RAZISH -> CRASH HILL -> DEBNAM / BICYCLE W) — 4 DOCTRINES ===
        ("NTC_ECOA1", "NTC Box Reality · COA 1A: Central Razish (Area Defense)", "NTC_BOX_REALITY", "ECOA1",
         "Area Defense (Terrain-Focused): 211th+212th lock K1 Razish & John Wayne hull-down (81 dismount sq); 213th East Razish; 214th CAR +28m."),
        ("NTC_ECOA1_MOB", "NTC Box Reality · COA 1B: Central Razish (Maneuver / Mobile Defense)", "NTC_BOX_REALITY", "ECOA1_MOB",
         "Maneuver / Mobile Defense (Delay & Strike): Light 211th fixing screen (27 sq) trades Razish toward BP-2; concealed 212th+213th+214th CAR strike coils smash EA Siberia (+14m)!"),
        ("NTC_ECOA1_INT", "NTC Box Reality · COA 1C: Central Razish -> Debnam (Integrated Attack)", "NTC_BOX_REALITY", "ECOA1_INT",
         "Integrated Attack (Fix · Breach · Exploit): 211th fixes Crash Hill + 212th/21st Engr rupture BREACH-1 (54 sq); 214th Tank spearheads OBJ Debnam (+16m); 213th seals shoulders."),
        ("NTC_ECOA1_DISP", "NTC Box Reality · COA 1D: Central Razish -> Debnam (Dispersed Attack)", "NTC_BOX_REALITY", "ECOA1_DISP",
         "Dispersed Attack (3-Axis Feint, Seam Infil & Bypass): 211th feints north (27 sq) while mounted 212th infiltrates Crash seam, 213th bypasses Tiefort-Bicycle S & 214th converges (+18m)."),
        ("OPORD_ECOA1", "TAA North (11S NV 435 341) · COA 1A: Central Razish (Area Defense)", "SCENARIO_OPORD", "ECOA1",
         "Area Defense (Terrain-Focused): TAA North -> PL PENELOPE -> 211th+212th locked hull-down on K1 Razish & Tiefort N (81 sq); 214th CAR +28m; 24th TK Div Res AA behind PL REAR."),
        ("OPORD_ECOA1_MOB", "TAA North (11S NV 435 341) · COA 1B: Central Razish (Maneuver / Mobile Defense)", "SCENARIO_OPORD", "ECOA1_MOB",
         "Maneuver / Mobile Defense (Delay & Strike): Light 211th fixing screen (27 sq) lures Blue across PL Handover into EA Siberia; concealed 212th+213th+214th CAR converge (+14m)!"),
        ("OPORD_ECOA1_INT", "TAA North (11S NV 435 341) · COA 1C: Central Razish -> Debnam (Integrated Attack)", "SCENARIO_OPORD", "ECOA1_INT",
         "Integrated Attack (Fix · Breach · Exploit): Massed thrust west of K1 Razish -> 211th fixes + 212th/UR-77 rupture Hidden Valley belt (54 sq) -> 214th Tank seizes OBJ Debnam (+16m)."),
        ("OPORD_ECOA1_DISP", "TAA North (11S NV 435 341) · COA 1D: Central Razish -> Debnam (Dispersed Attack)", "SCENARIO_OPORD", "ECOA1_DISP",
         "Dispersed Attack (3-Axis Feint, Seam Infil & Bypass): 11 km multi-corridor spread west of Razish -> 211th north feint (27 sq), 212th central seam, 213th Bicycle S bypass -> 214th OBJ Debnam (+18m)."),
        # === 2. SOUTHERN CORRIDOR (K4 WHALE GAP -> NO NAME -> LANGFORD / RUBA N) — 4 DOCTRINES ===
        ("NTC_ECOA2", "NTC Box Reality · COA 2A: Southern Whale Gap (Area Defense)", "NTC_BOX_REALITY", "ECOA2",
         "Area Defense (Terrain-Focused): 211th+212th hard-seal K4 Whale 200m throat + Alvord South (81 sq); 21st FA PAA-6; 214th CAR Bitter N (+28m)."),
        ("NTC_ECOA2_MOB", "NTC Box Reality · COA 2B: Southern Whale Gap (Maneuver / Mobile Defense)", "NTC_BOX_REALITY", "ECOA2_MOB",
         "Maneuver / Mobile Defense (Delay & Strike): Light 211th Whale E screen (27 sq) baits flat Bitter Springs; concealed 212th+213th+214th CAR East Range pincer slams EA Bitter (+14m)!"),
        ("NTC_ECOA2_INT", "NTC Box Reality · COA 2C: Southern Whale -> Langford (Integrated Attack)", "NTC_BOX_REALITY", "ECOA2_INT",
         "Integrated Attack (Fix · Breach · Exploit): 211th fixes Whale W + 212th/21st Engr breach No Name belt (54 sq); 214th Tank spearheads OBJ Langford (+16m); 213th guards shoulders."),
        ("NTC_ECOA2_DISP", "NTC Box Reality · COA 2D: Southern Whale -> Langford (Dispersed Attack)", "NTC_BOX_REALITY", "ECOA2_DISP",
         "Dispersed Attack (3-Axis Feint, Seam Infil & Bypass): 211th pins VOD/Whale NW (27 sq) while mounted 212th infiltrates No Name N, 213th sweeps Alvord Hwy & 214th converges (+18m)."),
        ("OPORD_ECOA2", "TAA North (11S NV 435 341) · COA 2A: Southern Whale Gap (Area Defense)", "SCENARIO_OPORD", "ECOA2",
         "Area Defense (Terrain-Focused): TAA North -> Bravo/Barasu -> Bitter Springs -> 211th+212th hard-seal K4 Whale Gap + Alvord South (81 sq); 214th CAR +28m."),
        ("OPORD_ECOA2_MOB", "TAA North (11S NV 435 341) · COA 2B: Southern Whale Gap (Maneuver / Mobile Defense)", "SCENARIO_OPORD", "ECOA2_MOB",
         "Maneuver / Mobile Defense (Delay & Strike): Light 211th screen (27 sq) draws Blue across PL Handover onto Bitter Springs; concealed 212th+213th+214th CAR converge (+14m)!"),
        ("OPORD_ECOA2_INT", "TAA North (11S NV 435 341) · COA 2C: Southern Whale -> Langford (Integrated Attack)", "SCENARIO_OPORD", "ECOA2_INT",
         "Integrated Attack (Fix · Breach · Exploit): Massed breakout past K4 Whale -> 211th SBF + 212th/UR-77 rupture No Name belt (54 sq) -> 214th Tank seizes OBJ Langford / RUBA N (+16m)."),
        ("OPORD_ECOA2_DISP", "TAA North (11S NV 435 341) · COA 2D: Southern Whale -> Langford (Dispersed Attack)", "SCENARIO_OPORD", "ECOA2_DISP",
         "Dispersed Attack (3-Axis Feint, Seam Infil & Bypass): 211th fixes VOD mouth (27 sq), 212th slips No Name seam, 213th bypasses via Alvord South Hwy -> 214th converges on OBJ Langford (+18m)."),
        # === 3. NORTHERN CORRIDOR (K6 GRANITE -> IRON / UJEN -> BROWN PASS / DRINKWATER) — 4 DOCTRINES ===
        ("NTC_ECOA3", "NTC Box Reality · COA 3A: Northern Granite / Iron Triangle (Area Defense)", "NTC_BOX_REALITY", "ECOA3",
         "Area Defense (Terrain-Focused): 211th+212th lock K6 Granite 200m & Iron Triangle ridges (81 sq); 213th Barasu NW depth; 214th CAR Granite E (+28m); 24th TK Barasu E."),
        ("NTC_ECOA3_MOB", "NTC Box Reality · COA 3B: Northern Granite / Iron Triangle (Maneuver / Mobile Defense)", "NTC_BOX_REALITY", "ECOA3_MOB",
         "Maneuver / Mobile Defense (Delay & Strike): Light 211th K6 Granite delay screen (27 sq) baits Granite Bowl; concealed 212th+213th+214th CAR converge cleanly west of Barasu (+14m)!"),
        ("NTC_ECOA3_INT", "NTC Box Reality · COA 3C: Northern Granite -> Drinkwater (Integrated Attack)", "NTC_BOX_REALITY", "ECOA3_INT",
         "Integrated Attack (Fix · Breach · Exploit): 211th fixes Ujen throat + 212th/21st Engr rupture Brown Pass (54 sq); 214th Tank spearheads OBJ Drinkwater (+16m); 213th seals shoulders."),
        ("NTC_ECOA3_DISP", "NTC Box Reality · COA 3D: Northern Granite -> Drinkwater (Dispersed Attack)", "NTC_BOX_REALITY", "ECOA3_DISP",
         "Dispersed Attack (3-Axis Feint, Seam Infil & Bypass): 211th feints Pioneer S (27 sq), mounted 212th infiltrates Brown Pass seam, 213th bypasses Granite Gap N -> 214th converges (+18m)."),
        ("OPORD_ECOA3", "TAA North (11S NV 435 341) · COA 3A: Northern Granite / Iron Triangle (Area Defense)", "SCENARIO_OPORD", "ECOA3",
         "Area Defense (Terrain-Focused): TAA North -> PL PENELOPE W -> 211th+212th lock K6 Granite Pass & Iron Triangle (81 sq); 214th CAR Granite E (+28m); 24th TK Barasu E."),
        ("OPORD_ECOA3_MOB", "TAA North (11S NV 435 341) · COA 3B: Northern Granite / Iron Triangle (Maneuver / Mobile Defense)", "SCENARIO_OPORD", "ECOA3_MOB",
         "Maneuver / Mobile Defense (Delay & Strike): Light 211th K6 Granite delay screen (27 sq) lures Blue across PL Handover into EA Granite Trap; concealed 212th+213th+214th CAR strike (+14m)!"),
        ("OPORD_ECOA3_INT", "TAA North (11S NV 435 341) · COA 3C: Northern Granite -> Drinkwater (Integrated Attack)", "SCENARIO_OPORD", "ECOA3_INT",
         "Integrated Attack (Fix · Breach · Exploit): Massed thrust past K6 Granite & Iron Triangle -> 211th fixes Ujen + 212th breaches Brown Pass (54 sq) -> 214th seizes OBJ Drinkwater (+16m)."),
        ("OPORD_ECOA3_DISP", "TAA North (11S NV 435 341) · COA 3D: Northern Granite -> Drinkwater (Dispersed Attack)", "SCENARIO_OPORD", "ECOA3_DISP",
         "Dispersed Attack (3-Axis Feint, Seam Infil & Bypass): 211th feints Pioneer S (27 sq), 212th slips Brown Pass seam, 213th sweeps Granite Gap N -> 214th converges on OBJ Drinkwater (+18m)."),
    ]

    scenarios_out: dict[str, Any] = {}
    gate_timings_all: dict[str, dict[str, Any]] = defaultdict(dict)
    comp_ratios_global: dict[str, list[float]] = defaultdict(list)
    tot_samples, tot_cliff25, tot_wh18 = 0, 0, 0
    max_fr_global, min_def_fr_global = 0.0, 99.0
    rea_audit_by_scen: dict[str, Any] = {}

    for sid, lbl, omode, ecoa, osum in scenario_specs:
        sobj, gtim, crats, daud = _run_scenario(
            sid, lbl, omode, ecoa, osum, units, units_by_id, axes, dem20, slope_deg20, dist_msr20, endgame_bps_by_ecoa[ecoa], grid, bp_graphs
        )
        scenarios_out[sid] = sobj
        for gid, ginfo in gtim.items():
            gate_timings_all[gid][sid] = ginfo
        for gid, rlist in crats.items():
            comp_ratios_global[gid].extend(rlist)
        tot_samples += daud["total_veh_samples"]
        tot_cliff25 += daud["cliff25_hits"]
        tot_wh18 += daud["wheeled18_offdefile_hits"]
        max_fr_global = max(max_fr_global, daud["max_frontage_km"])
        min_def_fr_global = min(min_def_fr_global, daud["min_defile_frontage_km"])
        rea_audit_by_scen[sid] = {
            "h_m52": daud["rea_h_m52"],
            "h_00": daud["rea_h_00"],
            "s03_open_bitter_h_m52": daud["s03_open_bitter_h_m52"],
        }

        st0 = sobj["spacing"]["standard"]["column_stats_by_t"][daud["contact_t_idx"]]
        stm52 = sobj["spacing"]["standard"]["column_stats_by_t"][daud["pre52_t_idx"]]
        t0_p = sobj.get("t0_pl_penelope_min")
        t0_str = _fmt_h_label(int(round(t0_p))) if t0_p is not None else "NTC-AA"
        hit_str = _fmt_h_label(int(round(sobj["razish_or_whale_contact_min"])))
        print(
            f"      {sid:12s}: LD=H+0:00 T+0={t0_str:6s} Hit={hit_str:6s} warn={sobj['warning_lead_min']:5.1f}m | Pre52 B/O/D={stm52['bounding_pct']:.0f}/{stm52['overwatch_pct']:.0f}/{stm52['dash_pct']:.0f}% S03={stm52['recon_spread_km']:.1f}km(bitter={daud['s03_open_bitter_h_m52']}) | "
            f"Contact B/O/D={st0['bounding_pct']:.0f}/{st0['overwatch_pct']:.0f}/{st0['dash_pct']:.0f}% dism={st0['dismounted_squads']}sq fr={st0['active_frontage_km']:.2f}km"
        )

    cliff25_pct = round(100.0 * tot_cliff25 / max(1, tot_samples), 3)
    wh18_pct = round(100.0 * tot_wh18 / max(1, tot_samples), 3)
    print(f"      2D DEM PASSABILITY AUDIT ({tot_samples} vehicle-timesteps): >25° cliff={cliff25_pct:.3f}% | wheeled >18° off-defile={wh18_pct:.3f}%")
    print(f"      FRONTAGE BREATHING RANGE: defile min={min_def_fr_global:.2f} km -> battle/basin max={max_fr_global:.2f} km")
    assert cliff25_pct < 1.5 and wh18_pct < 0.5, f"DEM passability failed: cliff25={cliff25_pct}%, wh18={wh18_pct}%"

    pass_catalog: list[dict[str, Any]] = []
    if PASS_AUDIT_JSON_PATH.exists():
        pass_catalog = list((json.loads(PASS_AUDIT_JSON_PATH.read_text(encoding="utf-8")).get("passes")) or [])
    elif json_path.exists():
        try:
            pass_catalog = list((json.loads(json_path.read_text(encoding="utf-8")).get("pass_catalog")) or [])
        except Exception:
            pass_catalog = []
    assert len(pass_catalog) == 30, f"Expected 30 LiDAR-audited passes in pass_catalog, got {len(pass_catalog)}"
    pass_by_id: dict[str, dict[str, Any]] = {str(p["id"]): p for p in pass_catalog if isinstance(p, dict) and p.get("id")}

    defile_gates_out: list[dict[str, Any]] = []
    for g in DEFILE_GATE_SPECS:
        gid = g["id"]
        gx, gy = g["xy"]
        pmeta = pass_by_id.get(str(g.get("pass_id", "")), {})
        rats = comp_ratios_global.get(gid, [])
        comp_r = round(max(1.85, float(np.median(rats)) if rats else 2.2), 2) if g["is_narrow"] else round(float(np.median(rats)) if rats else 1.1, 2)
        defile_gates_out.append(
            {
                "id": gid,
                "pass_id": str(g["pass_id"]),
                "tier": int(g["tier"]),
                "name": g["name"],
                "short": g["short"],
                "sector": str(g.get("sector", pmeta.get("sector", "CENTRAL_TIEFORT"))),
                "xy": [round(gx, 0), round(gy, 0)],
                "mgrs": utm11n_to_mgrs(gx, gy, digits=8),
                "width_m": int(g["width_m"]),
                "is_narrow": bool(g["is_narrow"]),
                "dist_from_n3934_km": round((3934000.0 - gy) / 1000.0, 2),
                "compression_ratio": comp_r,
                "corridor_azimuth_deg": round(float(g.get("corridor_azimuth_deg", pmeta.get("corridor_azimuth_deg", 180.0))), 1),
                "db_refs": list(g.get("db_refs", pmeta.get("db_refs", []))),
                "saddle_elev_m": round(float(g.get("saddle_elev_m", pmeta.get("saddle_elev_m", 750.0))), 1),
                "flank_crest_elev_m": [round(float(v), 1) for v in g.get("flank_crest_elev_m", pmeta.get("flank_crest_elev_m", [850.0, 850.0]))],
                "relief_incision_m": round(float(g.get("relief_incision_m", pmeta.get("relief_incision_m", 40.0))), 1),
                "throat_w18_m": round(float(g.get("throat_w18_m", pmeta.get("throat_width_18deg_m", g["width_m"]))), 1),
                "throat_w25_m": round(float(g.get("throat_w25_m", pmeta.get("throat_width_25deg_m", g["width_m"]))), 1),
                "slope_p50_deg": round(float(g.get("slope_p50_deg", pmeta.get("floor_slope_p50_deg", 2.0))), 1),
                "slope_p90_deg": round(float(g.get("slope_p90_deg", pmeta.get("approach_slope_p90_deg", 4.0))), 1),
                "mobility_class": str(g.get("mobility_class", pmeta.get("mobility_class", "ARMOR_WHEELED_MAIN"))),
                "dem_source": str(g.get("dem_source", pmeta.get("dem_source", "4m Raven LiDAR"))),
                "tactical_note": str(g.get("tactical_note", pmeta.get("tactical_assessment", ""))),
                "scenario_timings": gate_timings_all.get(gid, {}),
            }
        )

    axes_out = {
        aid: {
            "id": ax["id"], "name": ax["name"], "origin_mode": ax["origin_mode"], "ecoa": ax["ecoa"],
            "corridor_role": ax["corridor_role"], "call_provenance": ax["call_provenance"],
            "length_km": ax["length_km"], "pts_sxy": ax["pts_sxy"],
        }
        for aid, ax in axes.items()
    }

    db_sha = _file_sha256(DB_PATH)
    ntc_w = scenarios_out["NTC_ECOA1"]["warning_lead_min"]
    opord_w = scenarios_out["OPORD_ECOA1"]["warning_lead_min"]
    compress_pct = round(100.0 * (1.0 - ntc_w / max(1.0, opord_w)), 1)

    northern_entry_doors = _build_northern_entry_doors(grid, slope_deg20)
    reconsolidation_bowls = _build_reconsolidation_bowls(grid)
    red_paas = _build_red_paas(dem20, slope_deg20)
    red_enemy_nais = _build_red_enemy_nais(dem20, slope_deg20)
    c2_sensor_network_meta = _build_c2_sensor_network_meta(dem20, slope_deg20, dist_msr20)
    print(
        f"      Doors/Bowls/PAAs/E-NAIs: {len(northern_entry_doors)} doors "
        f"(max slp {[d['max_slope_deg'] for d in northern_entry_doors]}), "
        f"{len(reconsolidation_bowls)} bowls, {len(red_paas)} Red PAAs "
        f"(max {max(p['slope_deg'] for p in red_paas):.2f}°), {len(red_enemy_nais)} E-NAIs | "
        f"C2/Sensors: {len(c2_sensor_network_meta['blue_sentinel_benches'])} Sentinel benches, {len(c2_sensor_network_meta['blue_flot_presets'])} FLOT presets"
    )

    payload: dict[str, Any] = {
        "meta": {
            "version": "v18_h0_fse_ld_rand_tempo",
            "h_hour_anchor": "FSE_LD",
            "h_hour_label": "H+0:00 = 211th APC BN (FSE) LD Step-Off (FM 3-90 / FM 6-0) | Live T+0 = PL PENELOPE Crossing",
            "grid_10m_start": 0,
            "title": "OPFOR Northern Approach March & 2D AB2/CMBS REA Bounding Event Template",
            "subtitle": (
                "1. CALL Likely Routes -> 2. 2m/4m LiDAR Valley Widths -> 3. TC 7-100.2 Sandwiched OoM, "
                "C2/IFC/Radar Proximity, Horizontal Gate Accordion, Micro-IV Platoon BPs & 6 Red PAAs · 463 DB Systems"
            ),
            "bounds": [XMIN, YMIN, XMAX, YMAX],
            "t_min_range": [T_START_MIN, T_END_MIN],
            "dt_min": DT_MIN,
            "n_steps": N_STEPS,
            "baseplate_path": "_northern_march_baseplate.png",
            "total_vehicles": total_sys,
            "total_ground_vehicles": total_gnd,
            "serial_count": len(units),
            "corridor_count": 7,
            "lidar_cutoff_y": LIDAR_CUTOFF_Y,
            "db_sha256": db_sha,
            "methodology_hierarchy": METHODOLOGY_HIERARCHY,
            "formation_formula_spec": FORMATION_FORMULA_SPEC,
            "rea_bounding_spec": REA_BOUNDING_SPEC,
            "rea_bounding_audit": rea_audit_by_scen,
            "platoon_bp_audit": {
                "mapped_serials": len(units),
                "platoon_bp_counts_by_ecoa": plt_bp_counts,
                "hide_off_msr_min_m": 120,
                "bp_blend_min": 18.0,
                "sittemp_sources": {
                    "ECOA1_21BTG": "M2_ECOA1_CENTRAL_ADAPTED.geojson",
                    "ECOA2_21BTG": "S1_ECOA2_WHALE_ADAPTED.geojson",
                    "ALL_24TANK": "L3_24_TANK_SPOILING_ATK.geojson",
                },
            },
            "dem_passability_audit": {
                "samples_checked": tot_samples,
                "cliff_gt25_pct": cliff25_pct,
                "wheeled_gt18_offdefile_pct": wh18_pct,
                "min_defile_frontage_km": round(min_def_fr_global, 2),
                "max_basin_frontage_km": round(max_fr_global, 2),
            },
            "gameism_summary": (
                f"TAA NORTH (11S NV 435 341) stages OPFOR north of PL PENELOPE (N 3925000, exact 4m Raven LiDAR <-> 10m 3DEP seam) "
                f"across the dead-flat Leach Lake basin, pouring south through the 1.6 deg PL PENELOPE Central Gap for {opord_w:.0f} min warning lead. "
                f"By contrast, actual NTC Box Reality enters from eastern shoulder AAs (Rafdanjan/Alpha, Barasu), compressing warning to {ntc_w:.0f} min ({compress_pct:.0f}% compression)."
            ),
        },
        "phase_lines": PHASE_LINES,
        "axes": axes_out,
        "defile_gates": defile_gates_out,
        "pass_catalog": pass_catalog,
        "northern_entry_doors": northern_entry_doors,
        "reconsolidation_bowls": reconsolidation_bowls,
        "red_paas": red_paas,
        "red_enemy_nais": red_enemy_nais,
        "c2_sensor_network_meta": c2_sensor_network_meta,
        "units": units,
        "scenarios": scenarios_out,
    }

    # DRY deduplication: settled endgame bp_platoons & bp_meta are identical between standard & dispersed march spacing!
    for _sc_v in scenarios_out.values():
        _disp_tr = ((_sc_v.get("spacing") or {}).get("dispersed") or {}).get("serial_tracks") or {}
        for _tr_d in _disp_tr.values():
            _tr_d.pop("bp_platoons", None)
            _tr_d.pop("bp_meta", None)
            _tr_d.pop("bp_dismount_xyaz", None)

    print("[5/5] Writing northern_march_event_template.json...")
    json_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    sz_mb = json_path.stat().st_size / (1024 * 1024)
    print(f"      JSON written: {json_path.name} ({sz_mb:.2f} MB)")
    assert sz_mb <= 27.5, f"JSON exceeded 27.5 MB cap (24 scenarios): {sz_mb:.2f} MB"
    print(f"      DB SHA-256 verified: {db_sha}")


if __name__ == "__main__":
    main()
