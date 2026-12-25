#!/usr/bin/env python3
"""Stage 2B: Deterministic 81st MBCT S2 Study Suite Pack Compiler.

Fuses:
  1. `db/ntc_ipb_foundation.sqlite` (40 vehicles, 6 force_profiles, 154 orbat_units,
     216 orbat_unit_equipment, 16 key_terrain, 13 msr_routes, 60 quadrant_nais,
     8 doctemp_templates, 34 doctemp_spacing_rules, 16 call_lessons, 18 mbct_isv_deltas)
  2. `WEG_Data_20260807.odin` (official TRADOC ODIN WEG photographs -> crisp 360x220 WebP)
  3. `cleaned_threat_systems.json` (50 curated NTC OPFOR / 11th ACR vismod threat cards)
  4. `out/wargame_reports/northern_march_event_template.json` (30 LiDAR-audited passes,
     43 march serials S01-S43, 5 northern entry doors, 4 reconsolidation bowls,
     6 Red PAAs, 10 Red Enemy NAIs)

Outputs:
  `out/wargame_reports/northern_march_study_pack.json`
without modifying `db/ntc_ipb_foundation.sqlite`.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import sqlite3
import urllib.parse
import zipfile
from pathlib import Path
from typing import Any

from PIL import Image

try:
    import pillow_avif  # type: ignore  # noqa: F401
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "db" / "ntc_ipb_foundation.sqlite"
EXPECTED_DB_SHA = "8ff99cc32dc4fa87c9aa05f94bab34720b32d91f1b90501525b48a613975617a"
EVENT_JSON_PATH = ROOT / "out" / "wargame_reports" / "northern_march_event_template.json"
OUT_STUDY_PATH = ROOT / "out" / "wargame_reports" / "northern_march_study_pack.json"

DEFAULT_ODIN_PATH = Path(
    os.environ.get(
        "ODIN_WEG_BUNDLE_PATH",
        str(ROOT.parent.parent / "WEG_Bundle_20260807" / "WEG_Data_20260807.odin"),
    )
)
DEFAULT_CLEANED_THREATS_PATH = Path(
    os.environ.get(
        "CLEANED_THREAT_SYSTEMS_JSON",
        str(ROOT.parent.parent / "MA" / "03_Staff_Working_Drafts" / "MDMP_Flashcards_and_Doctrine" / "cleaned_threat_systems.json"),
    )
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# Clean normalized role & weapon overrides for DB vehicles where ODIN auto-extracted a sub-weapon
VEHICLE_CURATED_OVERRIDES: dict[str, dict[str, Any]] = {
    "T_90M": {
        "role_group": "ARMOR_IFV",
        "role_badge": "Main Battle Tank (Proryv-3)",
        "primary_weapon_clean": "125mm 2A46M-5 Smoothbore + 9M119M1 Invar-M (AT-11B) ATGM",
        "turn_r_m": 6.5,
    },
    "T_90A": {
        "role_group": "ARMOR_IFV",
        "role_badge": "Main Battle Tank",
        "primary_weapon_clean": "125mm 2A46M-5 Smoothbore + AT-11 Sniper ATGM & Shtora-1 APS",
        "turn_r_m": 6.5,
    },
    "T_72B3": {
        "role_group": "ARMOR_IFV",
        "role_badge": "Main Battle Tank",
        "primary_weapon_clean": "125mm 2A46M-5 Smoothbore + Sosna-U Thermal & 9M119M ATGM",
        "turn_r_m": 6.8,
    },
    "T_80B": {
        "role_group": "ARMOR_IFV",
        "role_badge": "Gas-Turbine Main Battle Tank",
        "primary_weapon_clean": "125mm 2A46M-1 Smoothbore + 9K112 Kobra (AT-8) ATGM",
        "turn_r_m": 6.8,
    },
    "BMP_3M": {
        "role_group": "ARMOR_IFV",
        "role_badge": "Tracked Infantry Fighting Vehicle",
        "primary_weapon_clean": "100mm 2A70 Gun/AT-10 Launcher + 30mm 2A72 Autocannon",
        "turn_r_m": 7.0,
    },
    "BMP_2": {
        "role_group": "ARMOR_IFV",
        "role_badge": "Tracked Infantry Fighting Vehicle",
        "primary_weapon_clean": "30mm 2A42 Autocannon + 9M113 Konkurs (AT-5) ATGM",
        "turn_r_m": 7.0,
    },
    "BTR_80A": {
        "role_group": "APC_MTZD",
        "role_badge": "8x8 Wheeled Armored Personnel Carrier",
        "primary_weapon_clean": "30mm 2A72 Autocannon + 7.62mm PKT Coax (BPPU-1 Turret)",
        "turn_r_m": 13.2,
    },
    "BTR_82A": {
        "role_group": "APC_MTZD",
        "role_badge": "8x8 Wheeled APC (Stabilized 30mm)",
        "primary_weapon_clean": "Stabilized 30mm 2A72 Autocannon + TKN-4GA-02 Thermal",
        "turn_r_m": 13.2,
    },
    "MT_LB": {
        "role_group": "APC_MTZD",
        "role_badge": "Tracked Multipurpose Prime Mover / APC",
        "primary_weapon_clean": "7.62mm PKT / Towed Gun & Mortar Prime Mover",
        "turn_r_m": 7.2,
    },
    "KAMAZ_5350": {
        "role_group": "APC_MTZD",
        "role_badge": "6x6 Tactical Sustainment / GCS Truck",
        "primary_weapon_clean": "Unarmed 6x6 Chassis (C2 / EW / UAS GCS / Towed 2A65 Mover)",
        "turn_r_m": 15.2,
    },
    "BRM_3K": {
        "role_group": "RECON_UAS",
        "role_badge": "Tracked Combat Reconnaissance Vehicle (Rys)",
        "primary_weapon_clean": "30mm 2A72 + 1RL133-1 Credo-1E 11km GSR & Thermal Mast",
        "turn_r_m": 7.0,
    },
    "BRDM_2": {
        "role_group": "RECON_UAS",
        "role_badge": "4x4 Wheeled Scout / ATGM Carrier",
        "primary_weapon_clean": "14.5mm KPVT HMG or 9P148 Konkurs / Kornet 5.5km ATGM Rack",
        "turn_r_m": 9.8,
    },
    "TIGR_M": {
        "role_group": "RECON_UAS",
        "role_badge": "4x4 Light Armored Scout / Kornet-D Mobility",
        "primary_weapon_clean": "12.7mm Kord / Arbalet-DM RWS or Kornet-EM ATGM",
        "turn_r_m": 8.9,
    },
    "UAS_ORLAN10": {
        "role_group": "RECON_UAS",
        "role_badge": "Group 2/3 Tactical Recon & Leer-3 EW UAS",
        "primary_weapon_clean": "EO/MWIR Gimbal + Cellular/VHF DF Payload (120 km Radius)",
        "turn_r_m": 0.0,
    },
    "UAS_ZALA": {
        "role_group": "RECON_UAS",
        "role_badge": "Tactical Recon & Lancet Cueing UAS",
        "primary_weapon_clean": "Silent Electric EO/IR Spotter Pairing w/ Lancet-3 Loitering Munition",
        "turn_r_m": 0.0,
    },
    "UAS_LANCET3": {
        "role_group": "RECON_UAS",
        "role_badge": "Loitering Strike Munition (Izdeliye-52)",
        "primary_weapon_clean": "3–5 kg KZ-6 Shaped-Charge Warhead (40 km Counter-Battery/Radar)",
        "turn_r_m": 0.0,
    },
    "SPH_2S19M1": {
        "role_group": "FIRES_MRL",
        "role_badge": "152mm Self-Propelled Howitzer (Msta-S)",
        "primary_weapon_clean": "152mm 2A64 Howitzer (24.7 km HE-Frag / 28.9 km BB · <90s Scoot)",
        "turn_r_m": 7.5,
    },
    "SPH_2S1": {
        "role_group": "FIRES_MRL",
        "role_badge": "122mm Amphibious SP Howitzer (Gvozdika)",
        "primary_weapon_clean": "122mm 2A31 Howitzer (15.2 km HE / 21.9 km RAP)",
        "turn_r_m": 7.2,
    },
    "SPH_2S3M": {
        "role_group": "FIRES_MRL",
        "role_badge": "152mm Self-Propelled Howitzer (Akatsiya)",
        "primary_weapon_clean": "152mm D-22 Howitzer (18.5 km HE / 24.0 km RAP)",
        "turn_r_m": 7.4,
    },
    "HOW_2A65": {
        "role_group": "FIRES_MRL",
        "role_badge": "152mm Towed Howitzer (Msta-B)",
        "primary_weapon_clean": "152mm Towed 2A65 (24.7 km HE · 210s Limber Lag Vulnerability!)",
        "turn_r_m": 15.2,
    },
    "MRL_BM21": {
        "role_group": "FIRES_MRL",
        "role_badge": "122mm 40-Tube Multiple Rocket Launcher (Grad)",
        "primary_weapon_clean": "40 x 122mm Rockets (20.4 km Std / 40 km 9M521 Tornado-G)",
        "turn_r_m": 13.8,
    },
    "MRL_9A51_PRIMA": {
        "role_group": "FIRES_MRL",
        "role_badge": "122mm 50-Tube High-Volume MRL (Prima)",
        "primary_weapon_clean": "50 x 122mm Frag/Submunition Rockets (20.4 km Saturation Salvo)",
        "turn_r_m": 13.8,
    },
    "MRL_BM27": {
        "role_group": "FIRES_MRL",
        "role_badge": "220mm 16-Tube Heavy MRL (Uragan)",
        "primary_weapon_clean": "16 x 220mm HE / PFM-1 / PTM-3 Scatterable Mine Rockets (35 km)",
        "turn_r_m": 16.5,
    },
    "MRL_BM30": {
        "role_group": "FIRES_MRL",
        "role_badge": "300mm 12-Tube Theater MRL (Smerch / Tornado-S)",
        "primary_weapon_clean": "12 x 300mm Precision/DPICM/Thermobaric Rockets (70–120 km)",
        "turn_r_m": 17.5,
    },
    "MTR_2B11": {
        "role_group": "FIRES_MRL",
        "role_badge": "120mm Battalion Mortar Complex (2S12 Sani)",
        "primary_weapon_clean": "120mm 2B11 Smoothbore Mortar (7.1 km HE-Frag / Smoke)",
        "turn_r_m": 13.0,
    },
    "ATGM_KORNET": {
        "role_group": "ARMOR_IFV",
        "role_badge": "9M133 Kornet (AT-14 Spriggan) Heavy ATGM",
        "primary_weapon_clean": "152mm Laser-Beam-Riding Tandem HEAT/Thermobaric (5.5 km)",
        "turn_r_m": 0.0,
    },
    "ADA_BUK_SA17": {
        "role_group": "ADA_SHORAD",
        "role_badge": "SA-17 Grizzly (9K37M2 Buk-M2) Medium SAM",
        "primary_weapon_clean": "4 x 9M317 Radar-Guided SAMs (45 km Range / 25 km Alt)",
        "turn_r_m": 7.8,
    },
    "ADA_TOR_SA15": {
        "role_group": "ADA_SHORAD",
        "role_badge": "SA-15 Gauntlet (9K332 Tor-M2) Tracked SHORAD",
        "primary_weapon_clean": "16 x 9M338 Vertical-Launch C-UAS/PGM SAMs (12–16 km)",
        "turn_r_m": 7.4,
    },
    "ADA_PANTSIR_SA22": {
        "role_group": "ADA_SHORAD",
        "role_badge": "SA-22 Greyhound (96K6 Pantsir-S1) 8x8 SPAAGM",
        "primary_weapon_clean": "12 x 57E6 SAMs (20 km) + Dual 30mm 2A38M (4 km) on 8x8 KamAZ",
        "turn_r_m": 15.5,
    },
    "ADA_2S6M": {
        "role_group": "ADA_SHORAD",
        "role_badge": "2S6M1 Tunguska (SA-19 Grison) Tracked SPAAGM",
        "primary_weapon_clean": "8 x 9M311M SAMs (8–10 km) + Dual 30mm 2A38M Autocannons (4 km)",
        "turn_r_m": 7.2,
    },
    "ADA_IGLA_SA18": {
        "role_group": "ADA_SHORAD",
        "role_badge": "SA-18 Grouse / SA-24 Verba MANPADS",
        "primary_weapon_clean": "72mm Dual-Band IR Homing MANPADS (5.2 km Range / 3.5 km Alt)",
        "turn_r_m": 0.0,
    },
    "RADAR_ZOOPARK": {
        "role_group": "C2_EW_RADAR",
        "role_badge": "1L219M Zoopark-1M Phased-Array Counter-Battery Radar",
        "primary_weapon_clean": "3D X-Band Phased-Array WLR (Tracks Mortars 22 km / Howitzers 27 km)",
        "turn_r_m": 7.4,
    },
    "EW_ZHITEL": {
        "role_group": "C2_EW_RADAR",
        "role_badge": "R-330Zh Zhitel Automated VHF/SATCOM/GPS Jammer",
        "primary_weapon_clean": "100–2000 MHz DF & Barrage Jammer (25–30 km GPS/SINCGARS/Inmarsat)",
        "turn_r_m": 15.2,
    },
    "EW_LEER3": {
        "role_group": "C2_EW_RADAR",
        "role_badge": "RB-341V Leer-3 Airborne Cellular/RF EW & Orlan-10 C2",
        "primary_weapon_clean": "KamAZ GCS + 2–3 Orlan-10 Payloads Spoofing GSM/LTE & DFing TOCs",
        "turn_r_m": 15.2,
    },
    "C2_R149BMR": {
        "role_group": "C2_EW_RADAR",
        "role_badge": "R-149BMR Kushetka-B Armored Command Vehicle",
        "primary_weapon_clean": "Andromeda-D C2 Suite + HF/VHF/SATCOM Masts (BTR-80 / MT-LBu)",
        "turn_r_m": 13.2,
    },
    "ENG_UR77": {
        "role_group": "ENGINEER",
        "role_badge": "UR-77 Meteorit Explosive Mine-Clearing Line Charge",
        "primary_weapon_clean": "2 x UZ-67 Rocket Line Charges (Clears 90m x 6m Lane Under Armor)",
        "turn_r_m": 7.2,
    },
    "ENG_IMR3M": {
        "role_group": "ENGINEER",
        "role_badge": "IMR-3M Combat Engineer Vehicle (T-90 Chassis)",
        "primary_weapon_clean": "U-Dozer Blade + Telescopic Boom & KMT Electromagnetic Mine Plow",
        "turn_r_m": 6.8,
    },
    "ENG_UMZ": {
        "role_group": "ENGINEER",
        "role_badge": "UMZ / Zemledeliye Scatterable Minelayer",
        "primary_weapon_clean": "6 x 30-Tube Dispensers (180 Cassettes: 600m x 80m PTM-3/PFM-1 Panel)",
        "turn_r_m": 14.5,
    },
    "M1301_ISV": {
        "role_group": "BLUE_81_MBCT",
        "role_badge": "81st MBCT M1301 Infantry Squad Vehicle (9-Soldier)",
        "primary_weapon_clean": "Unarmored High-Agility 4x4 (9-Man Rifle/Javelin Squad · Dismount 2.5km Short!)",
        "turn_r_m": 6.2,
    },
    "MBCT_DISMOUNT_INF": {
        "role_group": "BLUE_81_MBCT",
        "role_badge": "81st MBCT Dismounted Rifle / Javelin Crag Team",
        "primary_weapon_clean": "FGM-148 Javelin (2.5 km) + M3E1 MAAWS (700 m) on >18° Crag Shoulders",
        "turn_r_m": 0.0,
    },
    "ATGM_JAVELIN": {
        "role_group": "BLUE_81_MBCT",
        "role_badge": "81st MBCT FGM-148F Javelin Fire-and-Forget ATGM",
        "primary_weapon_clean": "Top-Attack Tandem HEAT IIR Seeker (2,500 m Effective Range)",
        "turn_r_m": 0.0,
    },
    "MTR_M120": {
        "role_group": "BLUE_81_MBCT",
        "role_badge": "81st MBCT M120A1 120mm Battalion Mortar",
        "primary_weapon_clean": "120mm Smoothbore Mortar (7,200 m HE-VT / WP Smoke Obscuration)",
        "turn_r_m": 0.0,
    },
    "BLUE_UAS_GHOSTX": {
        "role_group": "BLUE_81_MBCT",
        "role_badge": "81st MBCT Company/BN Group 1–2 Tactical sUAS",
        "primary_weapon_clean": "EO/Thermal Crag Overwatch & Defilade Target Spotting (12–15 km)",
        "turn_r_m": 0.0,
    },
    "M1A2_ABRAMS_REF": {
        "role_group": "BLUE_81_MBCT",
        "role_badge": "Legacy ABCT M1A2 SEPv3 Reference Baseline",
        "primary_weapon_clean": "120mm M256 Smoothbore (4.0 km · Contrast w/ Zero-Armor 81st MBCT)",
        "turn_r_m": 7.0,
    },
}

# Fallback ODIN zip image search keywords for platforms whose JSON URL differed
ODIN_IMAGE_FALLBACK_KEYWORDS: dict[str, list[str]] = {
    "BTR_80A": ["btr80%28f%29", "btr80kcommand%28a%29", "btr82"],
    "BTR_82A": ["btr82", "btr80%28f%29"],
    "M1A2_ABRAMS_REF": ["m1a2sepv1", "m1a2%28c%29", "m1a1_abrams%28a%29"],
    "EW_LEER3": ["leer", "rb-341", "orlan"],
    "EW_ZHITEL": ["r-330", "zhitel", "krasukha", "borisoglebsk"],
    "RADAR_ZOOPARK": ["zoopark", "1l219", "snar"],
    "C2_R149BMR": ["r-149", "kushetka", "btr80kcommand"],
    "ENG_UR77": ["ur-77", "ur77", "meteorit"],
    "MTR_M120": ["soltam_k6", "m120"],
    "ATGM_JAVELIN": ["javelin", "m47_dragon"],
    "SYS_MDK3_DITCHER": ["mdk2_ditch", "btm_"],
    "SYS_CREDO_M1": ["credo_"],
    "SYS_9S80_DOGEAR": ["snowdriftradar", "barnaul"],
    "SYS_ZSU23_4": ["2s6m_", "kub_"],
}


def _encode_odin_webp_data_uri(raw_bytes: bytes, max_w: int = 320, max_h: int = 196) -> str | None:
    try:
        with Image.open(io.BytesIO(raw_bytes)) as im:
            im = im.convert("RGB")
            w, h = im.size
            scale = min(max_w / max(1, w), max_h / max(1, h), 1.0)
            nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
            if (nw, nh) != (w, h):
                im = im.resize((nw, nh), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="WEBP", quality=64, method=6)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/webp;base64,{b64}"
    except Exception:
        return None


def _resolve_odin_image_and_meta(
    zf: zipfile.ZipFile | None,
    names_set: set[str],
    da_hash_to_avif: dict[str, str],
    all_avifs_lower: list[tuple[str, str]],
    veh_id: str,
    odin_file: str | None,
    search_terms: list[str],
) -> tuple[str | None, dict[str, str]]:
    if zf is None:
        return None, {}
    meta_out: dict[str, str] = {}
    cand_avif: str | None = None

    if odin_file and odin_file in names_set:
        try:
            j = json.loads(zf.read(odin_file))
            if j.get("notes"):
                meta_out["odin_notes"] = re.sub(r"\s+", " ", str(j["notes"])).strip()[:520]
            if j.get("originSort"):
                meta_out["origin_country"] = str(j["originSort"]).strip()
            if j.get("dateOfIntroduction"):
                meta_out["intro_year"] = str(j["dateOfIntroduction"])[:4]
            imgs = j.get("images") or []
            if isinstance(imgs, str):
                imgs = json.loads(imgs)
            for im_entry in imgs:
                u = im_entry.get("url", "")
                if not u:
                    continue
                for c in ("images" + u, "images" + urllib.parse.unquote(u)):
                    if c in names_set:
                        cand_avif = c
                        break
                if not cand_avif:
                    m_da = re.search(r"/dA/([0-9a-f]{24,40})/", u)
                    if m_da and m_da.group(1) in da_hash_to_avif:
                        cand_avif = da_hash_to_avif[m_da.group(1)]
                if cand_avif:
                    break
        except Exception:
            pass

    if not cand_avif:
        kws = list(ODIN_IMAGE_FALLBACK_KEYWORDS.get(veh_id, [])) + [
            t.lower().replace(" ", "") for t in search_terms if len(t) >= 4
        ]
        for kw in kws:
            kw_l = kw.lower()
            for low_path, orig_path in all_avifs_lower:
                fname = low_path.rsplit("/", 1)[-1]
                if kw_l in fname:
                    cand_avif = orig_path
                    break
            if cand_avif:
                break

    if cand_avif:
        uri = _encode_odin_webp_data_uri(zf.read(cand_avif))
        return uri, meta_out
    return None, meta_out


def _compute_mbct_standoff_verdict(v: dict[str, Any]) -> dict[str, Any]:
    """Compare threat engagement envelope against 81st MBCT Javelin (2.5 km) & TOW-2B (4.2 km)."""
    if v["faction"] == "BLUE":
        return {
            "badge": "81ST MBCT ORGANIC",
            "tone": "blue",
            "max_threat_m": int(max(v.get("df_eff_range_m") or 0, v.get("atgm_range_m") or 0, v.get("if_max_range_m") or 0)),
            "advice": "Exploit >18 deg boulder/crag shoulders & reverse-slope wadi cuts where wheeled BTR-80As cannot climb.",
        }
    atgm = float(v.get("atgm_range_m") or 0)
    df = float(v.get("df_eff_range_m") or 0)
    idf = float(v.get("if_max_range_m") or 0)
    ada = float(v.get("ada_range_m") or 0)
    ew = float(v.get("ew_range_m") or 0)
    sens = float(v.get("sensor_range_m") or 0)
    direct_max = max(atgm, df)

    if idf >= 7000:
        scoot = int(v.get("dwell_limber_s") or 90)
        return {
            "badge": f"INDIRECT {idf/1000:.1f} KM · {scoot}S SCOOT",
            "tone": "amber" if scoot >= 150 else "crimson",
            "max_threat_m": int(idf),
            "advice": (
                f"Towed {scoot}s limber lag — prime Q-53 -> 155mm / HIMARS counter-battery kill!"
                if scoot >= 150
                else f"SP <={scoot}s shoot-and-scoot — pre-cue Q-53 radar sector & loitering munitions on PAA!"
            ),
        }
    if ada >= 5000:
        return {
            "badge": f"IADS / C-UAS {ada/1000:.1f} KM",
            "tone": "crimson",
            "max_threat_m": int(ada),
            "advice": "Strips Group 1–3 Blue sUAS unless suppressed via ARL-E / TLS ELINT -> GMLRS/155mm SEAD first.",
        }
    if ew >= 3000 or sens >= 10000:
        rng = max(ew, sens)
        return {
            "badge": f"SENSOR / EW {rng/1000:.1f} KM",
            "tone": "purple",
            "max_threat_m": int(rng),
            "advice": "High-payoff HPT! Keep Blue FM bursts <15s, remote TOC antennas >=300m on fiber, and hunt GCS trucks.",
        }
    if direct_max > 2500:
        delta_km = (direct_max - 2500.0) / 1000.0
        return {
            "badge": f"OUTRANGES JAVELIN (+{delta_km:.1f} KM)",
            "tone": "crimson",
            "max_threat_m": int(direct_max),
            "advice": f"Threat reaches {direct_max/1000:.1f} km vs Javelin 2.5 km — never duel across open desert playas; ambush from >18 deg crag defilade or cue TOW-2B (4.2 km) / 120mm smoke.",
        }
    if direct_max > 0:
        return {
            "badge": f"JAVELIN OVERMATCH ({2.5 - direct_max/1000:.1f} KM EDGE)",
            "tone": "emerald",
            "max_threat_m": int(direct_max),
            "advice": f"Javelin (2.5 km) & TOW-2B (4.2 km) outrange its {direct_max/1000:.1f} km direct fire — strip from elevated flanks before closing.",
        }
    return {
        "badge": "COMBAT SUPPORT / BREACH",
        "tone": "amber",
        "max_threat_m": 1200,
        "advice": "Priority engineer/C2 HPT — killing UR-77/IMR-3M/UMZ stalls the entire OPFOR breach or reseal drill.",
    }


def main() -> None:
    assert _sha256(DB_PATH) == EXPECTED_DB_SHA, "Foundation DB SHA-256 mismatch before build!"
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    ev_data = json.loads(EVENT_JSON_PATH.read_text(encoding="utf-8"))
    cleaned_cards: list[dict[str, Any]] = []
    if DEFAULT_CLEANED_THREATS_PATH.is_file():
        cleaned_cards = json.loads(DEFAULT_CLEANED_THREATS_PATH.read_text(encoding="utf-8"))

    odin_zf: zipfile.ZipFile | None = None
    odin_names: set[str] = set()
    odin_avifs_lower: list[tuple[str, str]] = []
    da_hash_to_avif: dict[str, str] = {}
    if DEFAULT_ODIN_PATH.is_file() and zipfile.is_zipfile(DEFAULT_ODIN_PATH):
        odin_zf = zipfile.ZipFile(DEFAULT_ODIN_PATH, "r")
        odin_names = set(odin_zf.namelist())
        for n in odin_names:
            if n.lower().endswith(".avif"):
                odin_avifs_lower.append((n.lower(), n))
                m_h = re.search(r"images/dA/([0-9a-f]{24,40})/", n)
                if m_h and m_h.group(1) not in da_hash_to_avif:
                    da_hash_to_avif[m_h.group(1)] = n

    # Map cleaned_threat_systems cards by normalized keyword so DB vehicles inherit rich capability/effects/vulnerability text
    def _match_cleaned_card(short_name: str, full_name: str, veh_id: str) -> dict[str, Any] | None:
        key_tokens = [
            veh_id.lower().replace("_", "-"),
            short_name.lower(),
            short_name.lower().split()[0],
        ]
        best: dict[str, Any] | None = None
        for c in cleaned_cards:
            sys_l = str(c.get("system", "")).lower()
            if short_name.lower() in sys_l:
                return c
            for tok in key_tokens:
                if len(tok) >= 4 and tok in sys_l:
                    best = best or c
        return best

    # Map which active march serials (S01-S43) and ORBAT units use each vehicle
    serials_by_veh_kw: dict[str, list[dict[str, str]]] = {}
    for u in ev_data.get("units", []):
        note = str(u.get("veh_types_note") or "")
        serials_by_veh_kw[u["id"]] = note  # temporary

    orbat_equip_rows = [dict(r) for r in conn.execute("SELECT * FROM orbat_unit_equipment").fetchall()]
    orbat_units_rows = [dict(r) for r in conn.execute("SELECT * FROM orbat_units ORDER BY sort_order").fetchall()]
    unit_by_id = {u["unit_id"]: u for u in orbat_units_rows}

    equip_by_veh: dict[str, list[dict[str, Any]]] = {}
    for eq in orbat_equip_rows:
        vid = eq["vehicle_id"]
        u = unit_by_id.get(eq["unit_id"], {})
        equip_by_veh.setdefault(vid, []).append({
            "unit_id": eq["unit_id"],
            "unit_label": u.get("short_label") or eq["unit_id"],
            "qty_auth": eq["qty_authorized"],
            "qty_cur": eq["qty_current"],
            "role_note": eq["role_note"] or "",
        })

    # 1. Build Unified Vehicle & Threat System Encyclopedia
    db_vehicles = [dict(r) for r in conn.execute("SELECT * FROM vehicles ORDER BY faction DESC, vehicle_id").fetchall()]
    vehicles_out: list[dict[str, Any]] = []
    img_count = 0
    matched_card_slides: set[int] = set()

    for v in db_vehicles:
        vid = v["vehicle_id"]
        ovr = VEHICLE_CURATED_OVERRIDES.get(vid, {})
        cc = _match_cleaned_card(v["short_name"], v["name"], vid)
        if cc:
            matched_card_slides.add(int(cc["slide"]))

        img_uri, odin_meta = _resolve_odin_image_and_meta(
            odin_zf,
            odin_names,
            da_hash_to_avif,
            odin_avifs_lower,
            vid,
            v.get("odin_file"),
            [v["short_name"], v["name"].split("(")[0].strip()],
        )
        if img_uri:
            img_count += 1

        # Match march serials S01..S43 mentioning this vehicle's short name
        tok0 = v["short_name"].split()[0].replace("-M2", "").replace("M1", "")
        serial_refs: list[dict[str, str]] = []
        for su in ev_data.get("units", []):
            vnote = str(su.get("veh_types_note") or "")
            if v["short_name"].lower() in vnote.lower() or (len(tok0) >= 4 and tok0.lower() in vnote.lower()):
                serial_refs.append({"id": su["id"], "short": su.get("short") or su["name"], "bn": su.get("bn_name") or ""})

        standoff = _compute_mbct_standoff_verdict(v)
        is_wheeled = "WHEEL" in str(v.get("mobility_class") or "")
        is_foot = "FOOT" in str(v.get("mobility_class") or "") or "DISMOUNT" in str(v.get("mobility_class") or "")
        is_air = "AIR" in str(v.get("mobility_class") or "") or vid.startswith("UAS_") or vid.startswith("BLUE_UAS")

        vehicles_out.append({
            "id": vid,
            "name": v["name"],
            "short_name": v["short_name"],
            "faction": v["faction"],
            "role_group": ovr.get("role_group", "BLUE_81_MBCT" if v["faction"] == "BLUE" else "APC_MTZD"),
            "role_badge": ovr.get("role_badge", v["category"]),
            "mobility_class": v["mobility_class"],
            "traction": "UAS / Air" if is_air else ("Dismount / Crew" if is_foot else ("Wheeled" if is_wheeled else "Tracked")),
            "vismod_surrogate": v["vismod_surrogate"] or (cc.get("surrogate") if cc else "Standard Configuration"),
            "intro_year": (cc.get("year") if cc and cc.get("year") else odin_meta.get("intro_year")) or "—",
            "crew_count": v["crew_count"],
            "dismount_count": v["dismount_count"],
            "combat_weight_t": v["combat_weight_t"],
            "length_m": v["length_m"],
            "width_m": v["width_m"],
            "height_m": v["height_m"],
            "max_road_speed_kmh": v["max_road_speed_kmh"],
            "max_offroad_speed_kmh": v["max_offroad_speed_kmh"],
            "max_slope_deg": v["max_slope_deg"],
            "turn_r_m": ovr.get("turn_r_m", 13.2 if is_wheeled else (7.0 if not (is_foot or is_air) else 0.0)),
            "road_tether_m": v["road_tether_m"],
            "dwell_limber_s": v["dwell_limber_s"],
            "thermal_signature": v["thermal_signature"],
            "armor_class": v["armor_class"] or "Light / Soft-Skin",
            "primary_weapon": ovr.get("primary_weapon_clean") or v["primary_weapon"] or "—",
            "df_eff_range_m": v["df_eff_range_m"] or 0.0,
            "df_max_range_m": v["df_max_range_m"] or 0.0,
            "atgm_range_m": v["atgm_range_m"] or 0.0,
            "if_max_range_m": v["if_max_range_m"] or 0.0,
            "ada_range_m": v["ada_range_m"] or 0.0,
            "sensor_range_m": v["sensor_range_m"] or 0.0,
            "ew_range_m": v["ew_range_m"] or 0.0,
            "combat_power_per_btg": (cc.get("combat_power") if cc else None) or "See ORBAT",
            "mission": (cc.get("mission") if cc else None) or ovr.get("role_badge", v["category"]),
            "capability_detail": (cc.get("capability") if cc else None) or odin_meta.get("odin_notes") or v["notes"] or "",
            "effects_detail": (cc.get("effects") if cc else None) or "",
            "vulnerability": (cc.get("vulnerability") if cc else None) or "EO/IR/Thermal, Javelin/TOW flank ambush, 155mm/GMLRS",
            "standoff": standoff,
            "serial_refs": serial_refs[:10],
            "orbat_allocations": equip_by_veh.get(vid, [])[:10],
            "image_uri": img_uri,
        })

    # Also append high-value curated NTC systems from cleaned_threat_systems.json not in the 40-row DB table
    # (e.g. Andromeda-D, Strelets, SNAR-10M1, Credo-M1, Aistenok, Borisoglebsk-2, Krasukha-4, MDK-3, GMZ-3)
    EXTRA_SLIDE_MAP = {
        1: ("SYS_ANDROMEDA_D", "C2_EW_RADAR", "Digital C2 Battle Management Network", ["kapustnik", "barnaul"]),
        11: ("SYS_CREDO_M1", "RECON_UAS", "1RL133-1 Credo-M1 Man-Portable Ground Surveillance Radar", ["credo_"]),
        15: ("SYS_MI24_HIND", "RECON_UAS", "Mi-24P / Mi-35M Hind Attack Helicopter", ["mi24", "mi-24", "mi35"]),
        26: ("SYS_FORPOST_UAS", "RECON_UAS", "Forpost-R Operational Recon & Laser-Designator UAS", ["forposts", "searcher_mk"]),
        34: ("SYS_RP377_LORANDIT", "C2_EW_RADAR", "RP-377L Lorandit Tactical VHF DF & Jammer", ["infauna", "bylina"]),
        36: ("SYS_9S80_DOGEAR", "ADA_SHORAD", "9S80 Dog Ear / 9S18M1 Target Acquisition Radar", ["snowdriftradar", "barnaul"]),
        41: ("SYS_SA8_OSA", "ADA_SHORAD", "9K33M3 Osa-AKM (SA-8 Gecko) 6x6 Amphibious SAM", ["osa_", "9k33"]),
        42: ("SYS_SA6_KUB", "ADA_SHORAD", "2K12 Kub (SA-6 Gainful) Medium-Range Tracked SAM", ["kub_"]),
        43: ("SYS_ZSU23_4", "ADA_SHORAD", "ZSU-23-4M4 Shilka Quad 23mm Radar-Guided SPAAG", ["zsu", "2s6m_"]),
        50: ("SYS_MDK3_DITCHER", "ENGINEER", "MDK-3 / BTM-4M High-Speed Anti-Tank Ditching Machine", ["mdk2_ditch", "btm_"]),
    }
    for c in cleaned_cards:
        sl = int(c.get("slide") or 0)
        if sl in matched_card_slides or sl not in EXTRA_SLIDE_MAP:
            continue
        eid, rgrp, rbadge, kws = EXTRA_SLIDE_MAP[sl]
        img_uri, _ = _resolve_odin_image_and_meta(odin_zf, odin_names, da_hash_to_avif, odin_avifs_lower, eid, None, kws)
        if img_uri:
            img_count += 1
        vehicles_out.append({
            "id": eid,
            "name": c["system"],
            "short_name": c["system"].split("(")[0].strip()[:28],
            "faction": "OPFOR",
            "role_group": rgrp,
            "role_badge": rbadge,
            "mobility_class": "SPECIAL_C4ISR",
            "traction": "C4ISR / Specialist",
            "vismod_surrogate": c.get("surrogate") or "NTC EW/Radar Sim",
            "intro_year": c.get("year") or "—",
            "crew_count": int(str(c.get("crew") or "3").split()[0]) if str(c.get("crew") or "").split()[:1] and str(c.get("crew")).split()[0].isdigit() else 3,
            "dismount_count": 0,
            "combat_weight_t": None,
            "length_m": None,
            "width_m": None,
            "height_m": None,
            "max_road_speed_kmh": 60.0,
            "max_offroad_speed_kmh": 30.0,
            "max_slope_deg": 18.0,
            "turn_r_m": 13.5,
            "road_tether_m": 1200.0,
            "dwell_limber_s": 120.0,
            "thermal_signature": "HIGH_EMITTER",
            "armor_class": "Light / Shelter",
            "primary_weapon": rbadge,
            "df_eff_range_m": 0.0,
            "df_max_range_m": 0.0,
            "atgm_range_m": 0.0,
            "if_max_range_m": 0.0,
            "ada_range_m": 0.0,
            "sensor_range_m": 15000.0 if "RADAR" in rgrp or "RECON" in rgrp else 0.0,
            "ew_range_m": 25000.0 if "Jammer" in rbadge else 0.0,
            "combat_power_per_btg": c.get("combat_power") or "1–2 per BTG/DTG",
            "mission": c.get("mission") or rbadge,
            "capability_detail": c.get("capability") or "",
            "effects_detail": c.get("effects") or "",
            "vulnerability": c.get("vulnerability") or "ARL-E / TLS-BCT ELINT DF -> GMLRS / 155mm",
            "standoff": {
                "badge": "HIGH-PAYOFF C4ISR / ENABLER",
                "tone": "purple",
                "max_threat_m": 25000,
                "advice": "Top Brigade HPTL target — locate via SIGINT/ELINT or sUAS and strike before Main Body breach.",
            },
            "serial_refs": [],
            "orbat_allocations": [],
            "image_uri": img_uri,
        })

    if odin_zf is not None:
        odin_zf.close()

    # 2. All 60 Standard Numbered Quadrant NAIs (101-512) + 6 Red PAAs + 10 Red E-NAIs
    quadrant_nais = []
    for r in conn.execute("SELECT * FROM quadrant_nais ORDER BY nai_id").fetchall():
        d = dict(r)
        # Ensure full 11S prefix on MGRS center string
        m = str(d.get("mgrs_ctr") or "").strip()
        if m and not m.startswith("11S"):
            m = "11S " + m
        d["mgrs_full"] = m
        quadrant_nais.append(d)

    # 3. Terrain Study Dataset: 30 Passes + 16 Key Terrain (K1-K16) + 13 MSRs/Trails + 5 Doors + 4 Bowls
    # Note: True bare-earth LiDAR fixes known legacy DB elevation typos on K1 Razish (732m vs 635m), K4 Whale (453m vs 885m), and K6 Granite (930m vs 1002m)
    KT_LIDAR_FIXES = {
        "K1": {"elev_m": 731.8, "mgrs": "11S NV 4400 1025"},
        "K4": {"elev_m": 453.4, "mgrs": "11S NU 4714 9882"},
        "K6": {"elev_m": 929.6, "mgrs": "11S NV 4720 1830"},
    }
    key_terrain = []
    for r in conn.execute("SELECT * FROM key_terrain ORDER BY CAST(SUBSTR(kt_id, 2) AS INTEGER)").fetchall():
        d = dict(r)
        fix = KT_LIDAR_FIXES.get(d["kt_id"])
        if fix:
            d.update(fix)
        key_terrain.append(d)

    msr_routes = [
        dict(r)
        for r in conn.execute(
            "SELECT msr_id, name, route_class, surface, ROUND(length_km, 2) AS length_km, ROUND(slope_p90_deg, 1) AS slope_p90_deg FROM msr_routes ORDER BY route_class, length_km DESC"
        ).fetchall()
    ]

    # 4. Enemy Units, Force Profiles, Full 154-Unit ORBAT, 8 DOCTEMPs, 16 CALL Lessons & 18 MBCT ISV Deltas
    force_profiles = [dict(r) for r in conn.execute("SELECT * FROM force_profiles").fetchall()]
    echelon_norms = [dict(r) for r in conn.execute("SELECT * FROM echelon_geometry_norms").fetchall()]
    doctemps = []
    rules_by_dt: dict[str, list[dict[str, Any]]] = {}
    for r in conn.execute("SELECT * FROM doctemp_spacing_rules ORDER BY rule_id").fetchall():
        d = dict(r)
        rules_by_dt.setdefault(d["doctemp_id"], []).append(d)
    layers_by_dt: dict[str, list[dict[str, Any]]] = {}
    for r in conn.execute("SELECT * FROM doctemp_contact_layers ORDER BY seq_order").fetchall():
        d = dict(r)
        layers_by_dt.setdefault(d["doctemp_id"], []).append(d)
    for r in conn.execute("SELECT * FROM doctemp_templates").fetchall():
        d = dict(r)
        d["spacing_rules"] = rules_by_dt.get(d["doctemp_id"], [])
        d["contact_layers"] = layers_by_dt.get(d["doctemp_id"], [])
        doctemps.append(d)

    call_lessons = [dict(r) for r in conn.execute("SELECT * FROM call_lessons ORDER BY call_id").fetchall()]
    isv_deltas = [dict(r) for r in conn.execute("SELECT * FROM mbct_isv_deltas ORDER BY delta_id").fetchall()]

    # Attach equipment list to each ORBAT unit
    equip_by_unit: dict[str, list[dict[str, Any]]] = {}
    veh_short_map = {v["id"]: v["short_name"] for v in vehicles_out}
    for eq in orbat_equip_rows:
        equip_by_unit.setdefault(eq["unit_id"], []).append({
            "vehicle_id": eq["vehicle_id"],
            "short_name": veh_short_map.get(eq["vehicle_id"], eq["vehicle_id"]),
            "qty_auth": eq["qty_authorized"],
            "qty_cur": eq["qty_current"],
            "role_note": eq["role_note"] or "",
        })
    orbat_compact = []
    for u in orbat_units_rows:
        orbat_compact.append({
            "id": u["unit_id"],
            "parent_id": u["parent_unit_id"],
            "name": u["designation"],
            "short": u["short_label"],
            "faction": u["faction"],
            "echelon": u["echelon_id"],
            "force_id": u["force_id"],
            "branch": u["branch_type"],
            "role": u["functional_default"],
            "wff": u["wff"],
            "cmd_rel": u["command_rel"],
            "auth_pct": u["authorized_pct"],
            "bda_pct": u["current_bda_pct"],
            "notes": u["notes"] or "",
            "equipment": equip_by_unit.get(u["unit_id"], []),
        })

    conn.close()
    assert _sha256(DB_PATH) == EXPECTED_DB_SHA, "Foundation DB SHA-256 mismatch after build!"

    study_pack = {
        "meta": {
            "version": "v42-s2-field-study-suite",
            "db_sha256": EXPECTED_DB_SHA,
            "counts": {
                "vehicles": len(vehicles_out),
                "vehicles_with_photo": img_count,
                "quadrant_nais": len(quadrant_nais),
                "red_paas": len(ev_data.get("red_paas", [])),
                "red_enemy_nais": len(ev_data.get("red_enemy_nais", [])),
                "passes": len(ev_data.get("pass_catalog", [])),
                "key_terrain": len(key_terrain),
                "msr_routes": len(msr_routes),
                "orbat_units": len(orbat_compact),
                "march_serials": len(ev_data.get("units", [])),
                "doctemps": len(doctemps),
                "call_lessons": len(call_lessons),
                "isv_deltas": len(isv_deltas),
            },
        },
        "vehicles": vehicles_out,
        "quadrant_nais": quadrant_nais,
        "key_terrain": key_terrain,
        "msr_routes": msr_routes,
        "force_profiles": force_profiles,
        "echelon_norms": echelon_norms,
        "orbat_units": orbat_compact,
        "doctemps": doctemps,
        "call_lessons": call_lessons,
        "isv_deltas": isv_deltas,
    }

    OUT_STUDY_PATH.parent.mkdir(parents=True, exist_ok=True)
    raw_json = json.dumps(study_pack, ensure_ascii=False, separators=(",", ":"))
    OUT_STUDY_PATH.write_text(raw_json, encoding="utf-8")
    import gzip
    gz_kb = len(gzip.compress(raw_json.encode("utf-8"), compresslevel=9)) / 1024.0
    print(
        f"[OK] Built S2 Study Suite Pack: {OUT_STUDY_PATH} "
        f"(raw={len(raw_json)/1024:.1f} KB | gzip={gz_kb:.1f} KB | "
        f"vehicles={len(vehicles_out)} [{img_count} WebP photos] | "
        f"nais={len(quadrant_nais)} | kt={len(key_terrain)} | orbat={len(orbat_compact)} | "
        f"doctemps={len(doctemps)} | call={len(call_lessons)} | isv_deltas={len(isv_deltas)})"
    )


if __name__ == "__main__":
    main()
