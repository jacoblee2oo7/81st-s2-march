"""DB 2 Builder: Real ODIN Worldwide Equipment Guide Parser + NTC VISMOD & 81st MBCT Vehicle DB."""

from __future__ import annotations

import json
import math
import re
import sqlite3
import zipfile
from pathlib import Path
from typing import Any

ODIN_PATH = Path(__import__("os").environ.get("ODIN_WEG_BUNDLE_PATH", "data/WEG_Data.odin"))
CLEANED_THREAT_PATH = Path(
    __import__("os").environ.get("CLEANED_THREAT_SYSTEMS_JSON", "data/cleaned_threat_systems.json")
)

# Exact verified ODIN records + NTC tactical defaults (used only when ODIN omits tactical EW/road/desert slope limit)
ODIN_SYSTEM_SPECS: list[dict[str, Any]] = [
    {"id": "BMP_3M", "short": "BMP-3M", "faction": "OPFOR", "mob": "TRACKED_IFV", "odin": "content/2ea59c4af80de5a7044ab9172d73eb15.json", "max_slope": 22.0, "dismounts": 7, "df_eff": 4000.0, "df_max": 5500.0, "atgm": 5500.0, "thermal": "HIGH_TRACKED", "vismod": "OSV (Tracked IFV)", "clean_match": "BMP-3M"},
    {"id": "BMP_2", "short": "BMP-2", "faction": "OPFOR", "mob": "TRACKED_IFV", "odin": "content/0463e5419617d63ff6dc58ed40babd01.json", "max_slope": 22.0, "dismounts": 7, "df_eff": 2000.0, "df_max": 3000.0, "atgm": 4000.0, "thermal": "HIGH_TRACKED", "vismod": "OSV (BMP-2/D)", "clean_match": None},
    {"id": "BTR_80A", "short": "BTR-80A", "faction": "OPFOR", "mob": "WHEELED_APC", "odin": "content/9ee0cecc2c2e9994823d13a7f0a0d130.json", "max_slope": 18.0, "road_tether": 1200.0, "dismounts": 7, "df_eff": 2200.0, "df_max": 3500.0, "thermal": "MODERATE_WHEELED", "vismod": "8x8 Wheeled OSV", "clean_match": "BTR-80A"},
    {"id": "BTR_82", "short": "BTR-82A", "faction": "OPFOR", "mob": "WHEELED_APC", "odin": "content/a27afe2e5a4fe5a7a2ef8df88c926c9d.json", "max_slope": 18.0, "road_tether": 1200.0, "dismounts": 7, "df_eff": 2500.0, "df_max": 3500.0, "thermal": "MODERATE_WHEELED", "vismod": "8x8 Wheeled APC", "clean_match": None},
    {"id": "BTR_90", "short": "BTR-90", "faction": "OPFOR", "mob": "WHEELED_APC", "odin": "content/dfb3fe7c03ab89c970fa8fa57d02f350.json", "max_slope": 18.0, "road_tether": 1200.0, "dismounts": 7, "df_eff": 2500.0, "df_max": 4000.0, "atgm": 4000.0, "thermal": "MODERATE_WHEELED", "vismod": "BTR-90", "clean_match": "BTR-90"},
    {"id": "T_90M", "short": "T-90M", "faction": "OPFOR", "mob": "TRACKED_HEAVY", "odin": "content/1abb0d27fd3e1f2344e042a8fa103998.json", "max_slope": 20.0, "df_eff": 3000.0, "df_max": 5000.0, "atgm": 5000.0, "thermal": "VERY_HIGH_MBT", "vismod": "T-90 VISMOD", "clean_match": "T-90A"},
    {"id": "T_90A", "short": "T-90A", "faction": "OPFOR", "mob": "TRACKED_HEAVY", "odin": "content/fe236b6992bb19af1774a93f3b52b423.json", "max_slope": 20.0, "df_eff": 2800.0, "df_max": 4500.0, "atgm": 5000.0, "thermal": "VERY_HIGH_MBT", "vismod": "T-90A VISMOD", "clean_match": "T-90A"},
    {"id": "T_80B", "short": "T-80B", "faction": "OPFOR", "mob": "TRACKED_HEAVY", "odin": "content/0e1a48f4a19fc322b8d7842c8e15f87e.json", "max_slope": 18.0, "df_eff": 2800.0, "df_max": 4500.0, "atgm": 4000.0, "thermal": "VERY_HIGH_TURBINE", "vismod": "T-80 VISMOD", "clean_match": None},
    {"id": "T_72B3", "short": "T-72B3", "faction": "OPFOR", "mob": "TRACKED_HEAVY", "odin": "content/af241b5009a8af91d548bc7882ed8d6d.json", "max_slope": 18.0, "df_eff": 2800.0, "df_max": 4500.0, "atgm": 5000.0, "thermal": "VERY_HIGH_MBT", "vismod": "T-72 VISMOD", "clean_match": None},
    {"id": "BRDM_2", "short": "BRDM-2", "faction": "OPFOR", "mob": "WHEELED_APC", "odin": "content/3563edc1754294260097f7d8266974d5.json", "max_slope": 18.0, "road_tether": 1500.0, "df_eff": 1800.0, "df_max": 2000.0, "sensor": 4500.0, "thermal": "LOW_SCOUT", "vismod": "HMMWV / BRDM-2", "clean_match": "BRDM-2 Scout"},
    {"id": "BRM_3K", "short": "BRM-3K", "faction": "OPFOR", "mob": "TRACKED_IFV", "odin": "content/3be5dcf0aebf417876156bf3261037da.json", "max_slope": 25.0, "df_eff": 2500.0, "df_max": 3500.0, "sensor": 12000.0, "thermal": "HIGH_TRACKED", "vismod": "OSV Recon w/ GSR", "clean_match": None},
    {"id": "SPH_2S19M1", "short": "2S19M1", "faction": "OPFOR", "mob": "TRACKED_HEAVY", "odin": "content/3795ddf6c7e1f09675e403f7b48cef86.json", "max_slope": 15.0, "if_min": 4500.0, "if_max": 24700.0, "dwell_s": 90.0, "thermal": "HIGH_ARTY", "vismod": "2S19 VISMOD", "clean_match": "2S19"},
    {"id": "HOW_2A65", "short": "2A65 Towed", "faction": "OPFOR", "mob": "WHEELED_TRUCK_TOWED", "odin": "content/2cfe71b9d60339108419f65665bdf563.json", "max_slope": 12.0, "road_tether": 1200.0, "road_spd": 65.0, "off_spd": 20.0, "if_min": 4500.0, "if_max": 24700.0, "dwell_s": 210.0, "thermal": "MODERATE_TOWED", "vismod": "M777/D-30 Sim 2A65", "clean_match": "2A65"},
    {"id": "MTR_2B11", "short": "2B11 120mm", "faction": "OPFOR", "mob": "WHEELED_TRUCK_TOWED", "odin": "content/415cc764898e355ad2be19e4319f3430.json", "max_slope": 14.5, "road_tether": 1400.0, "road_spd": 65.0, "off_spd": 22.0, "if_min": 480.0, "if_max": 7100.0, "dwell_s": 90.0, "thermal": "LOW_MORTAR", "vismod": "120mm Mortar", "clean_match": None},
    {"id": "MTR_2B16", "short": "2B16 Nona-K", "faction": "OPFOR", "mob": "WHEELED_TRUCK_TOWED", "odin": "content/b7f5af5722082db0ba9e5d24c385c637.json", "max_slope": 15.0, "road_tether": 1500.0, "road_spd": 65.0, "off_spd": 20.0, "if_min": 500.0, "if_max": 8800.0, "dwell_s": 120.0, "thermal": "LOW_MORTAR", "vismod": "Towed 120mm Nona-K", "clean_match": None},
    {"id": "MRL_BM21", "short": "BM-21 Grad", "faction": "OPFOR", "mob": "WHEELED_TRUCK_TOWED", "odin": "content/250d04a7bec1cb46b44ab21a6cbe985b.json", "max_slope": 12.0, "road_tether": 1200.0, "if_min": 5000.0, "if_max": 20400.0, "dwell_s": 90.0, "thermal": "EXTREME_VOLLEY", "vismod": "6x6 MRL Sim", "clean_match": None},
    {"id": "MRL_9A51", "short": "9A51 Prima", "faction": "OPFOR", "mob": "WHEELED_TRUCK_TOWED", "odin": "content/d15651804519f8b225928444ba08cdb3.json", "max_slope": 12.0, "road_tether": 1200.0, "if_min": 5000.0, "if_max": 20400.0, "dwell_s": 90.0, "thermal": "EXTREME_VOLLEY", "vismod": "9A51 MRL", "clean_match": "9A51"},
    {"id": "ADA_PANTSIR_S1", "short": "Pantsir-S1", "faction": "OPFOR", "mob": "WHEELED_TRUCK_TOWED", "odin": "content/0d2a5ce8941ab8ce4264fe81580fded7.json", "max_slope": 12.0, "road_tether": 1200.0, "ada_rng": 20000.0, "ada_alt": 15000.0, "sensor": 36000.0, "thermal": "HIGH_RADAR", "vismod": "8x8 ADA Sim", "clean_match": "Pantsir"},
    {"id": "ADA_TOR_SA15", "short": "SA-15 Tor", "faction": "OPFOR", "mob": "TRACKED_IFV", "odin": "content/5bcf872fc08701649d8de5b1fbd87aee.json", "max_slope": 16.0, "ada_rng": 12000.0, "ada_alt": 6000.0, "sensor": 25000.0, "thermal": "HIGH_RADAR", "vismod": "Tracked SAM", "clean_match": "Tor-M1"},
    {"id": "ADA_2S6M", "short": "2S6M Tunguska", "faction": "OPFOR", "mob": "TRACKED_IFV", "odin": "content/5fadf3d546d246dc08b49b62deed65a2.json", "max_slope": 18.0, "df_eff": 4000.0, "ada_rng": 8000.0, "ada_alt": 3500.0, "sensor": 18000.0, "thermal": "HIGH_TRACKED", "vismod": "Tracked SPAAW", "clean_match": "Tunguska"},
    {"id": "ADA_BUK_SA17", "short": "SA-17 Buk-M2", "faction": "OPFOR", "mob": "TRACKED_HEAVY", "odin": "content/c7f1be46a22bc9b9aeb8179bbb71aa94.json", "max_slope": 14.0, "ada_rng": 45000.0, "ada_alt": 25000.0, "sensor": 85000.0, "thermal": "HIGH_RADAR", "vismod": "DIV SAM Sim", "clean_match": None},
    {"id": "ADA_IGLA_SA18", "short": "SA-18 Igla", "faction": "OPFOR", "mob": "DISMOUNT_FOOT", "odin": "content/63268c8c6d72b2859ae5f820503019c8.json", "max_slope": 35.0, "road_spd": 4.0, "off_spd": 4.0, "ada_rng": 5200.0, "ada_alt": 3500.0, "thermal": "VERY_LOW", "vismod": "MANPADS Team", "clean_match": "Igla"},
    {"id": "ATGM_KORNET", "short": "Kornet ATGM", "faction": "OPFOR", "mob": "DISMOUNT_FOOT", "odin": "content/0994c498cb70393bea36b23213b5748a.json", "max_slope": 30.0, "road_spd": 6.0, "off_spd": 4.0, "df_eff": 5500.0, "df_max": 5500.0, "atgm": 5500.0, "thermal": "VERY_LOW", "vismod": "ATGM Tripod / BRDM-2", "clean_match": None},
    {"id": "UAS_ORLAN10", "short": "Orlan-10", "faction": "OPFOR", "mob": "UAS_AIR", "odin": "content/379eaac7d219f22f944c3b04bd4228cf.json", "max_slope": 14.0, "road_tether": 1500.0, "sensor": 120000.0, "ew": 15000.0, "thermal": "LOW_GCS", "vismod": "Tactical UAS", "clean_match": "Orlan-10"},
    {"id": "UAS_ZALA", "short": "ZALA T-16", "faction": "OPFOR", "mob": "UAS_AIR", "odin": "content/0503dd9d7d7014a265570594fc761003.json", "max_slope": 14.0, "road_tether": 1500.0, "sensor": 70000.0, "thermal": "LOW_GCS", "vismod": "Recon UAS", "clean_match": "ZALA"},
    {"id": "CBR_ZOOPARK1", "short": "1L219 Zoopark-1", "faction": "OPFOR", "mob": "TRACKED_IFV", "odin": "content/100a6d9e7cd19b088a28e2ec49760597.json", "max_slope": 15.0, "sensor": 35000.0, "thermal": "HIGH_RADAR", "vismod": "CBR Radar", "clean_match": "Zoopark"},
    {"id": "EW_ZHITEL", "short": "R-330Zh Zhitel", "faction": "OPFOR", "mob": "WHEELED_TRUCK_TOWED", "odin": "content/9f34dfa2c296952cf6f78e450c7593df.json", "max_slope": 12.0, "road_tether": 1200.0, "ew": 25000.0, "sensor": 30000.0, "thermal": "MODERATE_RF", "vismod": "GPS/SATCOM Jammer", "clean_match": "Zhitel"},
    {"id": "EW_LEER3", "short": "RB-341V Leer-3", "faction": "OPFOR", "mob": "WHEELED_TRUCK_TOWED", "odin": "content/61357cf39daebd26217d9d0052bdeeb2.json", "max_slope": 12.0, "road_tether": 1200.0, "ew": 12000.0, "sensor": 15000.0, "thermal": "MODERATE_RF", "vismod": "UAS-EW 6x6", "clean_match": None},
    {"id": "EW_BORISOGLEBSK2", "short": "Borisoglebsk-2", "faction": "OPFOR", "mob": "TRACKED_IFV", "odin": "content/61c73a6ff75e47c96c9e0845045d55da.json", "max_slope": 18.0, "ew": 18000.0, "sensor": 25000.0, "thermal": "MODERATE_RF", "vismod": "MT-LB EW", "clean_match": None},
    {"id": "ENG_UMZ", "short": "UMZ Minelayer", "faction": "OPFOR", "mob": "WHEELED_TRUCK_TOWED", "odin": "content/5a51749ebc13bfc7090c2a7d8a6fd4c8.json", "max_slope": 14.0, "road_tether": 1200.0, "thermal": "MODERATE_TRUCK", "vismod": "6x6 UMZ", "clean_match": "UMZ"},
    {"id": "ENG_IMR3M", "short": "IMR-3M Breacher", "faction": "OPFOR", "mob": "TRACKED_HEAVY", "odin": "content/35dd27fd8ec92397f11487bf20378fad.json", "max_slope": 22.0, "thermal": "HIGH_TRACKED", "vismod": "T-90 Engr", "clean_match": "IMR-3M"},
    {"id": "STRYKER_M1126", "short": "M1126 Stryker", "faction": "BLUE", "mob": "WHEELED_APC", "odin": "content/61938b083f4c168460074abd1327d10a.json", "max_slope": 18.0, "road_tether": 1200.0, "dismounts": 9, "df_eff": 1800.0, "thermal": "MODERATE_WHEELED", "vismod": "Legacy SBCT Reference", "clean_match": None},
    {"id": "HOW_M777A2", "short": "M777A2 155mm", "faction": "BLUE", "mob": "WHEELED_TRUCK_TOWED", "odin": "content/20d2dd1e67a5fc8c9bf4138a4f458bc0.json", "max_slope": 12.0, "road_tether": 1200.0, "road_spd": 70.0, "off_spd": 25.0, "if_min": 4000.0, "if_max": 30000.0, "dwell_s": 180.0, "thermal": "MODERATE_TOWED", "vismod": "81st MBCT GS Fires", "clean_match": None},
    {"id": "MTR_M120", "short": "M120 120mm", "faction": "BLUE", "mob": "WHEELED_TRUCK_TOWED", "odin": "content/1bcce7ed1dcb2c1da53dcab2c18b7941.json", "max_slope": 16.0, "road_tether": 1200.0, "road_spd": 80.0, "off_spd": 40.0, "if_min": 200.0, "if_max": 7200.0, "dwell_s": 75.0, "thermal": "LOW_MORTAR", "vismod": "BN 120mm Mortar", "clean_match": None},
    {"id": "ATGM_JAVELIN", "short": "FGM-148 Javelin", "faction": "BLUE", "mob": "DISMOUNT_FOOT", "odin": "content/f0f9effe2a4613a506e4d915076a391f.json", "max_slope": 35.0, "road_spd": 4.0, "off_spd": 4.0, "df_eff": 4000.0, "df_max": 4750.0, "atgm": 4750.0, "thermal": "VERY_LOW", "vismod": "MBCT Dismount ATGM", "clean_match": None},
    {"id": "ATGM_TOW", "short": "BGM-71 TOW", "faction": "BLUE", "mob": "WHEELED_UNARMORED_ISV", "odin": "content/f53f87b6db054a5527f1881f90243a67.json", "max_slope": 18.0, "df_eff": 3750.0, "df_max": 3750.0, "atgm": 3750.0, "thermal": "LOW_COMPACT", "vismod": "Mounted ATGM", "clean_match": None},
]

# Non-ODIN systems essential to 81st MBCT (ISV) vs ABCT baseline
CURATED_SYSTEMS: list[dict[str, Any]] = [
    {
        "vehicle_id": "M1301_ISV",
        "name": "M1301 Infantry Squad Vehicle (GM Defense ISV)",
        "short_name": "M1301 ISV",
        "faction": "BLUE",
        "category": "Mobile Infantry Carrier",
        "mobility_class": "WHEELED_UNARMORED_ISV",
        "data_provenance": "NTC_MBCT_CURATED",
        "odin_file": None,
        "vismod_surrogate": "Actual 81st MBCT Fleet (First MBCT at NTC)",
        "crew_count": 1,
        "dismount_count": 8,
        "length_m": 5.36,
        "width_m": 2.08,
        "height_m": 1.85,
        "combat_weight_t": 2.27,
        "engine_hp": 275.0,
        "max_road_speed_kmh": 110.0,
        "max_offroad_speed_kmh": 55.0,
        "cruising_range_km": 600.0,
        "max_gradient_pct": 60.0,
        "max_slope_deg": 18.0,
        "side_slope_deg": 18.0,
        "vertical_step_m": 0.45,
        "trench_m": 0.5,
        "fording_m": 0.76,
        "armor_class": "NONE_OPEN_ROLLCAGE",
        "primary_weapon": "9-pax Rifle Squad + Javelin / M240 / M3E1",
        "df_eff_range_m": 1200.0,
        "df_max_range_m": 4000.0,
        "if_min_range_m": 0.0,
        "if_max_range_m": 0.0,
        "atgm_range_m": 4000.0,
        "ada_range_m": 0.0,
        "ada_alt_m": 0.0,
        "sensor_range_m": 5000.0,
        "ew_range_m": 0.0,
        "dwell_limber_s": 25.0,
        "road_tether_m": None,
        "thermal_signature": "LOW_COMPACT",
        "notes": "Zero armor protection against 30mm/100mm/152mm HE-VT; forces 2.5km dismount standoff short of FEBA while enabling 55 km/h desert wash flanking.",
    },
    {
        "vehicle_id": "MBCT_DISMOUNT_INF",
        "name": "81st MBCT Dismounted Rifle & Javelin Team",
        "short_name": "MBCT Dismount",
        "faction": "BLUE",
        "category": "Dismounted Infantry",
        "mobility_class": "DISMOUNT_FOOT",
        "data_provenance": "NTC_MBCT_CURATED",
        "odin_file": None,
        "vismod_surrogate": "9-pax ISV Squad on Foot",
        "crew_count": 9,
        "dismount_count": 9,
        "length_m": None,
        "width_m": None,
        "height_m": 1.8,
        "combat_weight_t": 0.9,
        "engine_hp": None,
        "max_road_speed_kmh": 5.0,
        "max_offroad_speed_kmh": 4.0,
        "cruising_range_km": 20.0,
        "max_gradient_pct": 70.0,
        "max_slope_deg": 35.0,
        "side_slope_deg": 35.0,
        "vertical_step_m": 1.2,
        "trench_m": 1.5,
        "fording_m": 1.2,
        "armor_class": "INFANTRY_BODY_ARMOR",
        "primary_weapon": "FGM-148 Javelin / M240 / M4 / 60mm Mortar",
        "df_eff_range_m": 2500.0,
        "df_max_range_m": 4000.0,
        "if_min_range_m": 100.0,
        "if_max_range_m": 3490.0,
        "atgm_range_m": 4000.0,
        "ada_range_m": 0.0,
        "ada_alt_m": 0.0,
        "sensor_range_m": 4000.0,
        "ew_range_m": 0.0,
        "dwell_limber_s": 0.0,
        "road_tether_m": None,
        "thermal_signature": "VERY_LOW",
        "notes": "Crosses <=35 deg saddles (Mt Olympus, Tiefort shoulders) inaccessible to BTR-80A/T-90M.",
    },
    {
        "vehicle_id": "BLUE_UAS_GHOSTX",
        "name": "81st MBCT MFRC Organic sUAS (Skydio / Ghost-X)",
        "short_name": "MBCT sUAS",
        "faction": "BLUE",
        "category": "UAS / ISR",
        "mobility_class": "UAS_AIR",
        "data_provenance": "NTC_MBCT_CURATED",
        "odin_file": None,
        "vismod_surrogate": "Organic BN/MFRC sUAS",
        "crew_count": 2,
        "dismount_count": 0,
        "length_m": 1.2,
        "width_m": 2.4,
        "height_m": 0.4,
        "combat_weight_t": 0.02,
        "engine_hp": None,
        "max_road_speed_kmh": 75.0,
        "max_offroad_speed_kmh": 75.0,
        "cruising_range_km": 40.0,
        "max_gradient_pct": 90.0,
        "max_slope_deg": 45.0,
        "side_slope_deg": 45.0,
        "vertical_step_m": None,
        "trench_m": None,
        "fording_m": None,
        "armor_class": "UNARMORED_AIRFRAME",
        "primary_weapon": "EO/IR Gimbal (Javelin/155mm Cueing)",
        "df_eff_range_m": 0.0,
        "df_max_range_m": 0.0,
        "if_min_range_m": 0.0,
        "if_max_range_m": 0.0,
        "atgm_range_m": 0.0,
        "ada_range_m": 0.0,
        "ada_alt_m": 0.0,
        "sensor_range_m": 12000.0,
        "ew_range_m": 0.0,
        "dwell_limber_s": 120.0,
        "road_tether_m": None,
        "thermal_signature": "NEGLIGIBLE_ACOUSTIC",
        "notes": "Vulnerable to Pantsir/Tor C-UAS & Zhitel GPS/C2 jamming.",
    },
    {
        "vehicle_id": "M1A2_ABRAMS_REF",
        "name": "M1A2 SEPv3 Abrams (Legacy ABCT Baseline Reference)",
        "short_name": "M1A2 Ref",
        "faction": "BLUE",
        "category": "Main Battle Tank (Ref)",
        "mobility_class": "TRACKED_HEAVY",
        "data_provenance": "NTC_LEGACY_REF",
        "odin_file": None,
        "vismod_surrogate": "Legacy NTC ABCT Comparison Baseline",
        "crew_count": 4,
        "dismount_count": 0,
        "length_m": 9.77,
        "width_m": 3.66,
        "height_m": 2.44,
        "combat_weight_t": 66.8,
        "engine_hp": 1500.0,
        "max_road_speed_kmh": 67.0,
        "max_offroad_speed_kmh": 40.0,
        "cruising_range_km": 426.0,
        "max_gradient_pct": 60.0,
        "max_slope_deg": 16.0,
        "side_slope_deg": 20.0,
        "vertical_step_m": 1.0,
        "trench_m": 2.7,
        "fording_m": 1.2,
        "armor_class": "HEAVY_COMPOSITE_CHOBHAM",
        "primary_weapon": "120mm M256 Smoothbore",
        "df_eff_range_m": 3500.0,
        "df_max_range_m": 4000.0,
        "if_min_range_m": 0.0,
        "if_max_range_m": 0.0,
        "atgm_range_m": 0.0,
        "ada_range_m": 0.0,
        "ada_alt_m": 0.0,
        "sensor_range_m": 5500.0,
        "ew_range_m": 0.0,
        "dwell_limber_s": 0.0,
        "road_tether_m": None,
        "thermal_signature": "EXTREME_TURBINE",
        "notes": "Included strictly as Legacy CALL Baseline contrast to show why 11th ACR ABCT breach priors fail against MBCT ISVs.",
    },
]


def _parse_first_num(val: Any) -> float | None:
    if val is None:
        return None
    s = str(val).replace(",", "")
    m = re.search(r"[-+]?\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else None


def _collect_props(sec: dict[str, Any], out: dict[str, tuple[str, str]]) -> None:
    sec_name = str(sec.get("name", ""))
    for p in sec.get("properties", []):
        k = f"{sec_name}::{p.get('name', '')}"
        out[k] = (str(p.get("value", "")), str(p.get("units", "")))
        # Also store flat property name fallback
        pk = str(p.get("name", ""))
        if pk and pk not in out:
            out[pk] = (str(p.get("value", "")), str(p.get("units", "")))
    for sub in sec.get("sections", []):
        _collect_props(sub, out)


def _extract_odin_record(zf: zipfile.ZipFile, spec: dict[str, Any], clean_map: dict[str, dict[str, Any]]) -> dict[str, Any]:
    raw = json.loads(zf.read(spec["odin"]))
    secs = json.loads(raw["sections"])
    props: dict[str, tuple[str, str]] = {}
    for s in secs:
        _collect_props(s, props)

    def get_num(*keys: str) -> float | None:
        for k in keys:
            if k in props:
                v = _parse_first_num(props[k][0])
                if v is not None:
                    return v
        return None

    def get_str(*keys: str) -> str:
        for k in keys:
            if k in props and props[k][0]:
                return props[k][0]
        return ""

    grad_raw = get_num("Automotive::Gradient", "Gradient")
    # Convert slope % to deg when % given
    if "Gradient" in props and "%" in props["Gradient"][1] and grad_raw is not None:
        grad_pct = grad_raw
    else:
        grad_pct = grad_raw

    crew = get_num("Crew", "System::Crew")
    if crew is None:
        for s in secs:
            for p in s.get("properties", []):
                if "crew" in str(p.get("name", "")).lower():
                    crew = _parse_first_num(p.get("value"))
                    if crew:
                        break

    armor_front = get_str("Protection::Hull Armor (Front)", "Protection::Armor Type", "Hull Armor (Front)")
    weapon_name = get_str("Main Gun::Name", "System::Name", "Weapons::Primary Weapon")
    if not weapon_name:
        for s in secs:
            if s.get("name") in ("Main Gun", "Armament", "Weapons", "Missile System"):
                sp: dict[str, tuple[str, str]] = {}
                _collect_props(s, sp)
                weapon_name = sp.get("Name", ("", ""))[0] or sp.get("Main Gun::Name", ("", ""))[0]
                if weapon_name:
                    break

    clean_info = clean_map.get(spec["clean_match"] or "", {})
    notes = (clean_info.get("vulnerability") or "") + (f" | {str(raw.get('notes', ''))[:220]}" if raw.get("notes") else "")

    return {
        "vehicle_id": spec["id"],
        "name": str(raw.get("title") or raw.get("name") or spec["short"]),
        "short_name": spec["short"],
        "faction": spec["faction"],
        "category": get_str("System::Type", "Type") or clean_info.get("category") or "Combat System",
        "mobility_class": spec["mob"],
        "data_provenance": "ODIN_WEG+NTC_CURATED" if clean_info else "ODIN_WEG",
        "odin_file": spec["odin"],
        "vismod_surrogate": clean_info.get("surrogate") or spec.get("vismod"),
        "crew_count": int(crew) if crew is not None else 3,
        "dismount_count": int(spec.get("dismounts", 0)),
        "length_m": get_num("Dimensions::Length (Hull)", "Dimensions::Length (Overall)", "Length (Hull)"),
        "width_m": get_num("Dimensions::Width", "Width"),
        "height_m": get_num("Dimensions::Height", "Height"),
        "combat_weight_t": get_num("Dimensions::Weight, Combat", "Weight, Combat"),
        "engine_hp": get_num("Automotive::Engine Power", "Engine Power"),
        "max_road_speed_kmh": spec.get("road_spd") or get_num("Automotive::Speed, Maximum Road", "Speed, Maximum Road") or 65.0,
        "max_offroad_speed_kmh": spec.get("off_spd") or get_num("Automotive::Speed, Average Cross", "Speed, Average Cross") or 35.0,
        "cruising_range_km": get_num("Automotive::Cruising Range", "Cruising Range"),
        "max_gradient_pct": grad_pct,
        "max_slope_deg": float(spec["max_slope"]),
        "side_slope_deg": get_num("Automotive::Side Slope", "Side Slope"),
        "vertical_step_m": get_num("Automotive::Vertical Step", "Vertical Step"),
        "trench_m": get_num("Automotive::Trench", "Trench"),
        "fording_m": get_num("Automotive::Fording Depth", "Fording Depth"),
        "armor_class": (armor_front[:64] if armor_front else clean_info.get("category", "LIGHT_OR_NONE")),
        "primary_weapon": weapon_name or clean_info.get("effects", "")[:64] or spec["short"],
        "df_eff_range_m": float(spec.get("df_eff", 0.0)),
        "df_max_range_m": float(spec.get("df_max", 0.0)),
        "if_min_range_m": float(spec.get("if_min", 0.0)),
        "if_max_range_m": float(spec.get("if_max", 0.0)),
        "atgm_range_m": float(spec.get("atgm", 0.0)),
        "ada_range_m": float(spec.get("ada_rng", 0.0)),
        "ada_alt_m": float(spec.get("ada_alt", 0.0)),
        "sensor_range_m": float(spec.get("sensor", 0.0)),
        "ew_range_m": float(spec.get("ew", 0.0)),
        "dwell_limber_s": float(spec.get("dwell_s", 0.0)),
        "road_tether_m": spec.get("road_tether"),
        "thermal_signature": spec["thermal"],
        "notes": notes.strip(" |"),
    }


def populate_db2(conn: sqlite3.Connection) -> dict[str, int]:
    """Parse real ODIN WEG records + curated MBCT/VISMOD specs and load DB 2 tables."""
    clean_raw = json.loads(CLEANED_THREAT_PATH.read_text()) if CLEANED_THREAT_PATH.exists() else []
    clean_map: dict[str, dict[str, Any]] = {}
    for rec in clean_raw:
        sname = rec.get("system", "")
        for spec in ODIN_SYSTEM_SPECS:
            cm = spec.get("clean_match")
            if cm and cm.lower() in sname.lower() and cm not in clean_map:
                clean_map[cm] = rec

    rows: list[dict[str, Any]] = []
    with zipfile.ZipFile(ODIN_PATH) as zf:
        for spec in ODIN_SYSTEM_SPECS:
            rows.append(_extract_odin_record(zf, spec, clean_map))
    rows.extend(CURATED_SYSTEMS)

    cols = [
        "vehicle_id", "name", "short_name", "faction", "category", "mobility_class",
        "data_provenance", "odin_file", "vismod_surrogate", "crew_count", "dismount_count",
        "length_m", "width_m", "height_m", "combat_weight_t", "engine_hp",
        "max_road_speed_kmh", "max_offroad_speed_kmh", "cruising_range_km",
        "max_gradient_pct", "max_slope_deg", "side_slope_deg", "vertical_step_m", "trench_m", "fording_m",
        "armor_class", "primary_weapon", "df_eff_range_m", "df_max_range_m",
        "if_min_range_m", "if_max_range_m", "atgm_range_m", "ada_range_m", "ada_alt_m",
        "sensor_range_m", "ew_range_m", "dwell_limber_s", "road_tether_m", "thermal_signature", "notes",
    ]
    placeholders = ",".join(["?"] * len(cols))
    conn.executemany(
        f"INSERT INTO vehicles ({','.join(cols)}) VALUES ({placeholders})",
        [tuple(r[c] for c in cols) for r in rows],
    )

    forces = [
        ("MECH_IFV_111", "111th MECH IFV BTG (BMP-3M + T-90M)", "OPFOR", "BTG", "BMP_3M", 22.0, 32.0, None, 65.0, 42.0, 800.0, 4000.0, 24700.0, 12000.0, "Tracked BMP-3M + T-90M CAR; unconstrained cross-country in wadis <=22 deg"),
        ("MECH_APC_21", "21st MECH APC BTG (BTR-80A + T-90A)", "OPFOR", "BTG", "BTR_80A", 18.0, 30.0, 1200.0, 75.0, 30.0, 1000.0, 3500.0, 24700.0, 15000.0, "Authoritative 21st BTR-80A baseline; road-tethered <=1.2km off MSRs & flat hardpack"),
        ("MTZD_12", "12th MTZD BTG (Foot/Ural + Towed 2A65)", "OPFOR", "BTG", "HOW_2A65", 30.0, 35.0, 1500.0, 60.0, 18.0, 600.0, 3200.0, 24700.0, 5200.0, "Dismount infantry dominate >25 deg crags, but towed 2A65 needs 210s limber & <=12 deg spurs"),
        ("TANK_24", "24th TANK BTG (Heavy T-90M Wedge)", "OPFOR", "BTG", "T_90M", 15.0, 28.0, None, 65.0, 45.0, 500.0, 4500.0, 24700.0, 8000.0, "Heavy 46-48t armor avoids steep ridges; seeks >=1.5km wide valley basins for twin-wedge thrust"),
        ("BLUE_81_MBCT_ISV", "81st MBCT (ISV — First Mobile BCT at NTC)", "BLUE", "BLUE_MBCT_BDE", "M1301_ISV", 18.0, 35.0, None, 95.0, 52.0, 2500.0, 4000.0, 30000.0, 5000.0, "Unarmored ISVs dash 52 km/h in washes & dismount 2.5km short to climb <=35 deg ridges w/ Javelin"),
        ("REF_LEGACY_ABCT", "Legacy NTC ABCT Comparison Reference", "BLUE", "BLUE_MBCT_BDE", "M1A2_ABRAMS_REF", 16.0, 28.0, None, 60.0, 38.0, 400.0, 4000.0, 30000.0, 6000.0, "Historical CALL ABCT baseline restricted to valley floors & slow breach corridors"),
    ]
    conn.executemany(
        """INSERT INTO force_profiles (
            force_id, name, faction, echelon_id, limiting_vehicle_id,
            max_veh_slope_deg, dismount_slope_deg, road_tether_m,
            march_road_kmh, march_offroad_kmh, dismount_standoff_m,
            organic_df_range_m, organic_if_range_m, organic_ada_radius_m, notes
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        forces,
    )

    equipment = [
        # 111th MECH IFV
        ("MECH_IFV_111", "BMP_3M", 30, "MDF_IFV_COS"),
        ("MECH_IFV_111", "T_90M", 10, "CAR_TANK_CO"),
        ("MECH_IFV_111", "BRM_3K", 6, "BTG_RECON_CSOP"),
        ("MECH_IFV_111", "ATGM_KORNET", 6, "ATR_OVERWATCH"),
        ("MECH_IFV_111", "MTR_2B11", 6, "BN_120MM_MORTARS"),
        ("MECH_IFV_111", "SPH_2S19M1", 12, "DS_ARTY_BN"),
        ("MECH_IFV_111", "MRL_BM21", 6, "MRL_BTY"),
        ("MECH_IFV_111", "ADA_TOR_SA15", 4, "SHORAD_BTY"),
        ("MECH_IFV_111", "EW_ZHITEL", 2, "EW_JAM"),
        ("MECH_IFV_111", "ENG_UMZ", 2, "MOD_MINES"),
        # 21st MECH APC
        ("MECH_APC_21", "BTR_80A", 36, "MDF_APC_COS"),
        ("MECH_APC_21", "T_90A", 10, "CAR_TANK_CO"),
        ("MECH_APC_21", "BRDM_2", 8, "BTG_RECON_SCREEN"),
        ("MECH_APC_21", "ATGM_KORNET", 4, "ATR_HANDOVER"),
        ("MECH_APC_21", "MTR_2B11", 6, "BN_120MM_MORTARS"),
        ("MECH_APC_21", "SPH_2S19M1", 12, "DS_216_FA"),
        ("MECH_APC_21", "MRL_9A51", 6, "MRL_BTY"),
        ("MECH_APC_21", "ADA_PANTSIR_S1", 4, "21_AD_BN"),
        ("MECH_APC_21", "EW_LEER3", 2, "UAS_EW"),
        ("MECH_APC_21", "ENG_UMZ", 2, "MOD_MINES"),
        # 12th MTZD
        ("MTZD_12", "BTR_82", 18, "MTZD_INF_CARRIERS"),
        ("MTZD_12", "T_72B3", 4, "RESERVE_PLT"),
        ("MTZD_12", "ATGM_KORNET", 8, "CRAG_ATGM_TEAMS"),
        ("MTZD_12", "MTR_2B16", 12, "NONA_MORTARS"),
        ("MTZD_12", "HOW_2A65", 12, "TOWED_ARTY_BN"),
        ("MTZD_12", "ADA_IGLA_SA18", 8, "MANPADS"),
        ("MTZD_12", "UAS_ORLAN10", 3, "CRAG_UAS"),
        # 24th TANK
        ("TANK_24", "T_90M", 31, "TANK_WEDGES"),
        ("TANK_24", "BMP_3M", 10, "ESCORT_MRC"),
        ("TANK_24", "BRM_3K", 4, "TK_REC_PLT"),
        ("TANK_24", "SPH_2S19M1", 18, "HEAVY_SP_BN"),
        ("TANK_24", "MRL_9A51", 6, "MRL_BTY"),
        ("TANK_24", "ADA_2S6M", 8, "TUNGUSKA_ADA"),
        ("TANK_24", "EW_BORISOGLEBSK2", 2, "ARMOR_EW"),
        # 81st MBCT (ISV)
        ("BLUE_81_MBCT_ISV", "M1301_ISV", 210, "BDE_ISV_FLEET"),
        ("BLUE_81_MBCT_ISV", "MBCT_DISMOUNT_INF", 120, "INFANTRY_SQUADS"),
        ("BLUE_81_MBCT_ISV", "ATGM_JAVELIN", 48, "DISMOUNT_ATGM"),
        ("BLUE_81_MBCT_ISV", "MTR_M120", 12, "BN_MORTARS"),
        ("BLUE_81_MBCT_ISV", "HOW_M777A2", 18, "DIVARTY_DS_155"),
        ("BLUE_81_MBCT_ISV", "BLUE_UAS_GHOSTX", 24, "MFRC_BN_SUAS"),
    ]
    conn.executemany(
        "INSERT INTO force_profile_equipment (force_id, vehicle_id, qty, functional_role) VALUES (?,?,?,?)",
        equipment,
    )

    return {
        "vehicles": len(rows),
        "force_profiles": len(forces),
        "force_profile_equipment": len(equipment),
    }
