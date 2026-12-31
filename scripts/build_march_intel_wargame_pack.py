#!/usr/bin/env python3
"""Build S2 Intel, Sensor/EW/FA/UAS, 4-BTG Variant, Dwell Heatmap & Wargame Sandbox Pack.

Read-only inputs:
  - db/ntc_ipb_foundation.sqlite (mode=ro, SHA-256 preserved)
  - out/wargame_reports/northern_march_event_template.json
  - out/wargame_reports/composite_ecoa1_ecoa2_route_sweep.json
  - ipb_compiler/tactics_engine/cmbs_physics.py
  - Stitched 4m Raven LiDAR + 10m 3DEP DEM via run_northern_march_event_template._load_stitched_extended_dem_20m()

Output:
  - out/wargame_reports/northern_march_intel_pack.json (<= 1.5 MB)

Strict Option 1 S2-lane purity:
  - 0 named friendly battalions or brigades (no 81st, 1-204, 1-161, 3-161, 1-82, 2-146, 898th, 181st)
  - 0 raw compiler/binary/enum tokens in human-facing prose
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.layer4b_eventtemp.eventtemp_solver import utm11n_to_mgrs
from ipb_compiler.tactics_engine.cmbs_physics import (
    CMBS_UAV_SHORAD_CONSTANTS,
    compute_rea_reaction_parameters,
    evaluate_ew_environment,
    evaluate_lwr_aps_engagement,
    evaluate_opfor_c2_propagation,
    evaluate_uav_recon_mission,
    get_optics_tier,
)
from scripts.run_northern_march_event_template import (
    DT_MIN,
    T_STEPS,
    XMAX,
    XMIN,
    YMAX,
    YMIN,
    _eval_serial_vehicles_2d,
    _load_stitched_extended_dem_20m,
)

DB_PATH = ROOT / "db" / "ntc_ipb_foundation.sqlite"
OUT_DIR = ROOT / "out" / "wargame_reports"
MARCH_TEMPLATE_PATH = OUT_DIR / "northern_march_event_template.json"
ROUTE_SWEEP_PATH = OUT_DIR / "composite_ecoa1_ecoa2_route_sweep.json"
OUT_PACK_PATH = OUT_DIR / "northern_march_intel_pack.json"

EXPECTED_DB_SHA256 = "8ff99cc32dc4fa87c9aa05f94bab34720b32d91f1b90501525b48a613975617a"

NAI_BOUNDS = (524000.0, 3890000.0, 565000.0, 3936000.0)
DWELL_CELL_M = 400.0
DWELL_MIN_VEH_MIN = 25.0
DWELL_MAX_HOTSPOTS = 450

# Clean human-readable labels for DB vehicle_ids (prevents raw snake_case IDs in visible UI)
VEHICLE_LABELS: dict[str, str] = {
    "BTR_80A": "BTR-80A APC",
    "BTR_82": "BTR-82A APC",
    "BMP_3M": "BMP-3M IFV",
    "T_90A": "T-90A MBT",
    "T_90M": "T-90M MBT",
    "T_72B3": "T-72B3 MBT",
    "BRDM_2": "BRDM-2 Recon",
    "BRM_3K": "BRM-3K Recon",
    "ATGM_KORNET": "AT-14 Kornet ATGM",
    "MTR_2B11": "2B11 120mm Mortar",
    "MTR_2B16": "2B16 Nona-K Mortar",
    "SPH_2S19M1": "2S19M1 152mm SP",
    "HOW_2A65": "2A65 152mm Towed",
    "MRL_BM21": "BM-21 Grad MRL",
    "MRL_9A51": "9A51 Prima MRL",
    "ADA_PANTSIR_S1": "SA-22 Pantsir-S1",
    "ADA_TOR_SA15": "SA-15 Tor SHORAD",
    "ADA_2S6M": "2S6M Tunguska",
    "ADA_IGLA_SA18": "SA-18 Igla MANPADS",
    "EW_LEER3": "RB-341V Leer-3 EW",
    "EW_ZHITEL": "R-330Zh Zhitel EW",
    "EW_BORISOGLEBSK2": "Borisoglebsk-2 EW",
    "ENG_UMZ": "UMZ Mine Layer",
    "UAS_ORLAN10": "Orlan-10 UAS",
}

DECISION_NAI_CODES: set[str] = {
    "NAI 101",
    "NAI 201",
    "NAI 203",
    "NAI 204",
    "NAI 207",
    "NAI 208",
    "NAI 209",
    "NAI 210",
    "NAI 211",
    "NAI 301",
    "NAI 312",
    "NAI 401",
    "NAI 404",
    "NAI 407",
}

LEAK_AUDIT_RE = re.compile(
    r"(\b1-204\b|\b1-161\b|\b3-161\b|\b1-82\b|\b2-146\b|\b898th\b|\b181st\b|\b81st\b|"
    r"\b81\s*MBCT\b|\bMFRC\b|DAT_00|FUN_00|EW_TIER_|W1_1_204|\bBN_21\b|CALL_\d+)",
    re.IGNORECASE,
)


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _open_db_ro() -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _clean_text(s: str | None) -> str:
    if not s:
        return ""
    out = re.sub(r"\s+", " ", str(s)).strip()
    # Replace any underscore-joined CALL reference with human-readable space
    out = re.sub(r"\bCALL_(\d+)\b", r"CALL \1", out)
    return out


def _build_nais(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    xmin_q, ymin_q, xmax_q, ymax_q = NAI_BOUNDS
    rows = conn.execute(
        """
        SELECT nai_id, nai_code, quadrant, quad_label, name,
               xmin, ymin, xmax, ymax, cx, cy, mgrs_ctr,
               elev_range, pir_ref, ltiov, short_indicator, call_hpt
        FROM quadrant_nais
        WHERE xmax >= ? AND xmin <= ? AND ymax >= ? AND ymin <= ?
        ORDER BY nai_id
        """,
        (xmin_q, xmax_q, ymin_q, ymax_q),
    ).fetchall()

    dp_links: dict[str, list[str]] = {
        "NAI 203": ["DP-1"],
        "NAI 204": ["DP-1", "DP-3"],
        "NAI 208": ["DP-1", "DP-3"],
        "NAI 201": ["DP-2"],
        "NAI 209": ["DP-2"],
        "NAI 210": ["DP-2"],
        "NAI 207": ["DP-3"],
        "NAI 312": ["DP-4"],
        "NAI 401": ["DP-4"],
        "NAI 404": ["DP-4"],
        "NAI 407": ["DP-4"],
    }

    nais_out: list[dict[str, Any]] = []
    for r in rows:
        code = _clean_text(r["nai_code"])
        cx = round(float(r["cx"]), 1)
        cy = round(float(r["cy"]), 1)
        mgrs = utm11n_to_mgrs(cx, cy)
        nais_out.append(
            {
                "code": code,
                "name": _clean_text(r["name"]),
                "quadrant": _clean_text(r["quadrant"]),
                "bounds": [
                    round(float(r["xmin"]), 1),
                    round(float(r["ymin"]), 1),
                    round(float(r["xmax"]), 1),
                    round(float(r["ymax"]), 1),
                ],
                "cx": cx,
                "cy": cy,
                "mgrs": mgrs,
                "elev_range": _clean_text(r["elev_range"]),
                "pir_ref": _clean_text(r["pir_ref"]),
                "ltiov": _clean_text(r["ltiov"]),
                "indicator": _clean_text(r["short_indicator"]),
                "call_hpt": _clean_text(r["call_hpt"]),
                "is_decision_nai": code in DECISION_NAI_CODES,
                "dp_refs": dp_links.get(code, []),
            }
        )
    return nais_out


def _build_decision_points() -> list[dict[str, Any]]:
    specs = [
        (
            "DP-1",
            "DP-1 Barasu / Barium Fork",
            (559400.0, 3916740.0),
            ["NAI 208", "NAI 203", "NAI 204"],
            "Lead 211th or 212th APC serials clear Alpha, Bravo, or Barium saddles into Barasu Basin heading toward Siberia versus wheeling south down School Bus Wadi.",
            "Confirm ECOA 1 (Central Corridor) vs ECOA 2 (Whale Southern) main-effort commitment; push Brigade PIR 1 update and re-task RISTA collection.",
        ),
        (
            "DP-2",
            "DP-2 Granite / K-Bar vs Siberia",
            (549001.0, 3919107.0),
            ["NAI 201", "NAI 209", "NAI 210"],
            "Two or more mechanized companies compress into K-Bar Cut (120 m) and K6 Granite Exit (220 m) versus pivoting south into NAI 210 Siberia Hinge.",
            "Validate Central/Northern Corridor contact timing; broadcast 20-minute defile accordion window at K-Bar / K6 Granite and cue counter-battery watch on Echo Valley PAA.",
        ),
        (
            "DP-3",
            "DP-3 24th Tank 2nd-Ech Commit",
            (557200.0, 3914800.0),
            ["NAI 208", "NAI 207", "NAI 204"],
            "24th Tank BTG (T-90M wedges and 24th SP FA) departs Barasu staging basin behind 1st echelon toward Granite or Bitter Springs.",
            "Publish 2nd-echelon exploitation axis, updated time-of-arrival window, and Barasu South PAA / Barasu West SHORAD hide locations.",
        ),
        (
            "DP-4",
            "DP-4 Whale vs Alvord",
            (549700.0, 3901200.0),
            ["NAI 312", "NAI 401", "NAI 404", "NAI 407"],
            "Southern march force funnels into K4 Whale Gap (453 m floor / 174 m South cut) versus detaching a flank column south through NAI 407 Alvord South Gap.",
            "Update Whale Gap breaching timeline, track 214th Tank CAR coil release from Bitter North, and warn flank security of Alvord envelopment.",
        ),
    ]
    out = []
    for dp_id, label, (x, y), linked, rule, action in specs:
        out.append(
            {
                "id": dp_id,
                "label": label,
                "xy": [x, y],
                "mgrs": utm11n_to_mgrs(x, y),
                "linked_nais": linked,
                "trigger_rule": rule,
                "s2_action": action,
            }
        )
    return out


def _build_uas_orbits() -> list[dict[str, Any]]:
    point_r = float(CMBS_UAV_SHORAD_CONSTANTS["point_observe_radius_m"])
    abort_pct = round(float(CMBS_UAV_SHORAD_CONSTANTS["shorad_abort_threshold"]) * 100.0, 1)

    def _orbit_entry(
        oid: str,
        faction: str,
        name: str,
        platform: str,
        cmbs_plat: str,
        center_xy: tuple[float, float],
        rx_m: float,
        ry_m: float,
        rot_deg: float,
        period_min: float,
        phase_offset: float,
        sensor_radius_m: float,
        role: str,
        shorad_tier: str,
        shorad_cov_pct: float,
    ) -> dict[str, Any]:
        opt = get_optics_tier(cmbs_plat)
        pt_eval = evaluate_uav_recon_mission(
            uas_platform=cmbs_plat,
            mode="POINT",
            observe_radius_m=point_r,
            shorad_coverage_pct=shorad_cov_pct,
            shorad_tier=shorad_tier,
        )
        area_eval = evaluate_uav_recon_mission(
            uas_platform=cmbs_plat,
            mode="AREA",
            observe_radius_m=350.0,
            shorad_coverage_pct=shorad_cov_pct,
            shorad_tier=shorad_tier,
        )
        return {
            "id": oid,
            "faction": faction,
            "name": name,
            "platform": platform,
            "center_xy": [center_xy[0], center_xy[1]],
            "center_mgrs": utm11n_to_mgrs(center_xy[0], center_xy[1]),
            "rx_m": rx_m,
            "ry_m": ry_m,
            "rot_deg": rot_deg,
            "period_min": period_min,
            "phase_offset": phase_offset,
            "sensor_radius_m": sensor_radius_m,
            "point_radius_m": point_r,
            "thermal_range_m": opt.max_range_m,
            "shorad_abort_pct": abort_pct,
            "point_detect_prob": pt_eval.raw_detect_prob,
            "area_detect_prob": area_eval.raw_detect_prob,
            "shorad_risk_at_orbit_pct": round(pt_eval.shorad_attrition_prob * 100.0, 1),
            "role": role,
        }

    return [
        _orbit_entry(
            "RED_ORLAN10_CENTRAL",
            "RED",
            "21st EW Orlan-10 (Central RISTA)",
            "Orlan-10",
            "UAS_ORLAN10",
            (546500.0, 3911500.0),
            4200.0,
            1800.0,
            -18.0,
            18.0,
            0.0,
            1800.0,
            "OPFOR Recon-Fires Loop & 2S19M1 Targeting Orbit over Iron Triangle, Granite Bowl & Razish (Area choke prep + Maneuver/Mobile strike-EA tracking)",
            "MANPADS_ONLY",
            35.0,
        ),
        _orbit_entry(
            "RED_LEER3_EW",
            "RED",
            "21st EW Orlan-10 Leer-3 Peak Surge (DF/Jam)",
            "Orlan-10 (Leer-3 EW)",
            "UAS_ORLAN10",
            (549800.0, 3908400.0),
            4600.0,
            2100.0,
            -26.0,
            16.0,
            0.48,
            2200.0,
            "Peak-surge RB-341V Leer-3 airborne GSM/VHF DF & Tier-2 jamming relay launched from S20 GCS (1.5-3.0 km off Main TOC/IFC)",
            "MANPADS_ONLY",
            28.0,
        ),
        _orbit_entry(
            "RED_ZALA_WHALE",
            "RED",
            "21st Recon ZALA T-16 (Whale / Bitter)",
            "ZALA T-16",
            "UAS_ZALA",
            (548200.0, 3899800.0),
            3400.0,
            1500.0,
            22.0,
            14.0,
            0.35,
            1400.0,
            "OPFOR Southern Recon Cueing over Bitter Springs & K4 Whale Gap (Area breach watch + Maneuver/Mobile pursuit tracking)",
            "MANPADS_ONLY",
            30.0,
        ),
        _orbit_entry(
            "BLUE_GHOSTX_CENTRAL",
            "BLUE",
            "Collection sUAS Ghost-X (Central Screen)",
            "Ghost-X sUAS",
            "BLUE_UAS_GHOSTX",
            (539500.0, 3909200.0),
            3600.0,
            1700.0,
            12.0,
            16.0,
            0.62,
            1600.0,
            "Tactical 50 m Point / 350 m Area Thermal Screen (aborts at >=33% SHORAD risk)",
            "TUNGUSKA_MANPADS",
            25.0,
        ),
        _orbit_entry(
            "BLUE_GRAY_EAGLE_NORTH",
            "BLUE",
            "Higher-HQ MQ-1C Gray Eagle (North Standoff)",
            "MQ-1C Gray Eagle",
            "BLUE_UAS_GHOSTX",
            (536500.0, 3922500.0),
            5000.0,
            2000.0,
            -10.0,
            22.0,
            0.18,
            2400.0,
            "Deep EO/IR & GMTI Standoff Orbit watching Northern Passes & Echo Valley PAAs",
            "PANTSIR_TOR",
            15.0,
        ),
    ]


def _build_ew_ada_bubbles() -> list[dict[str, Any]]:
    ew2 = evaluate_ew_environment(2, n_ticks=30)
    abort_pct = round(float(CMBS_UAV_SHORAD_CONSTANTS["shorad_abort_threshold"]) * 100.0, 1)
    pantsir_risk = round(float(CMBS_UAV_SHORAD_CONSTANTS["shorad_tier_max_risk"]["PANTSIR_TOR"]) * 100.0, 1)
    tunguska_risk = round(float(CMBS_UAV_SHORAD_CONSTANTS["shorad_tier_max_risk"]["TUNGUSKA_MANPADS"]) * 100.0, 1)

    return [
        {
            "id": "ADA_21_SA17_BUK",
            "kind": "ADA",
            "subkind": "MRAD",
            "system": "SA-17 Buk-M2",
            "label": "21st AD SA-17 Buk (25 km)",
            "unit_label": "21st AD BN",
            "serial_ids": ["S19"],
            "paa_ids": ["HIDE_AD_SIBERIA_N", "HIDE_AD_BITTER_N", "HIDE_AD_GRANITE_E"],
            "radius_m": 25000.0,
            "color": "#ef4444",
            "dash": "10,6",
            "shorad_abort_pct": abort_pct,
            "shutoff_on_kill_21_ew": False,
            "shutoff_variants": ["MTZD_12"],
            "effect_summary": "25 km medium-range radar SAM umbrella; denies high-altitude ISR and fixed-wing CAS penetration until suppressed.",
        },
        {
            "id": "ADA_21_SA22_PANTSIR",
            "kind": "ADA",
            "subkind": "SHORAD",
            "system": "SA-22 Pantsir-S1",
            "label": "21st AD SA-22 Pantsir (12 km)",
            "unit_label": "21st AD BN",
            "serial_ids": ["S19"],
            "paa_ids": ["HIDE_AD_SIBERIA_N", "HIDE_AD_BITTER_N", "HIDE_AD_GRANITE_E"],
            "radius_m": 12000.0,
            "color": "#f97316",
            "dash": "6,4",
            "shorad_abort_pct": abort_pct,
            "max_suas_attrition_pct": pantsir_risk,
            "shutoff_on_kill_21_ew": False,
            "shutoff_variants": ["MTZD_12"],
            "effect_summary": f"12 km SHORAD missile/gun dome; up to {pantsir_risk:.0f}% sUAS attrition triggers {abort_pct:.0f}% tactical UAS abort threshold.",
        },
        {
            "id": "ADA_21_2S6M_TUNGUSKA",
            "kind": "ADA",
            "subkind": "SHORAD",
            "system": "2S6M Tunguska",
            "label": "21st AD 2S6M Tunguska (8 km)",
            "unit_label": "21st AD BN",
            "serial_ids": ["S19"],
            "paa_ids": ["HIDE_AD_SIBERIA_N", "HIDE_AD_BITTER_N", "HIDE_AD_GRANITE_E"],
            "radius_m": 8000.0,
            "color": "#fb923c",
            "dash": "4,3",
            "shorad_abort_pct": abort_pct,
            "max_suas_attrition_pct": tunguska_risk,
            "shutoff_on_kill_21_ew": False,
            "shutoff_variants": ["MTZD_12"],
            "effect_summary": f"8 km tracked SHORAD escort ring; {tunguska_risk:.0f}% peak sUAS risk exceeds {abort_pct:.0f}% sUAS abort threshold over maneuver columns.",
        },
        {
            "id": "EW_21_LEER3",
            "kind": "EW",
            "subkind": "JAM_DF",
            "system": "RB-341V Leer-3",
            "label": "21st EW RB-341V Leer-3 (14 km · Tier-2)",
            "unit_label": "21st EW / UAS Det",
            "serial_ids": ["S20"],
            "paa_ids": ["HIDE_EW_EAST_RIDGE", "HIDE_EW_BARASU_E"],
            "radius_m": 14000.0,
            "color": "#c084fc",
            "dash": "8,4",
            "ew_tier": ew2.ew_tier,
            "shutoff_on_kill_21_ew": True,
            "shutoff_variants": ["MTZD_12"],
            "ew_metrics": {
                "blue_handheld_atak_pct": int(round(ew2.blue_handheld_atak_reliability * 100)),
                "blue_vehicle_fbcb2_pct": int(round(ew2.blue_vehicle_fbcb2_reliability * 100)),
                "blue_fm_voice_pct": int(round(ew2.blue_fm_voice_reliability * 100)),
                "excalibur_gps_locked": ew2.excalibur_gps_locked,
                "arty_cep_m": ew2.arty_cep_m,
                "cff_delay_mult": ew2.cff_delay_mult,
                "radio_df_prob_per_tick_pct": round(ew2.radio_df_detect_prob_per_tick * 100.0, 2),
                "radio_df_30tick_cum_pct": round(ew2.radio_df_cumulative_detect_prob * 100.0, 1),
            },
            "effect_summary": (
                f"14 km Tier-2 EW dome: handheld ATAK {int(round(ew2.blue_handheld_atak_reliability * 100))}%, "
                f"vehicle FBCB2 {int(round(ew2.blue_vehicle_fbcb2_reliability * 100))}%, "
                f"Excalibur GPS locked out ({ew2.arty_cep_m:.0f} m unguided CEP, {ew2.cff_delay_mult:.2f}x CFF lag), "
                f"VHF emitter DF {ew2.radio_df_detect_prob_per_tick * 100:.1f}%/tick."
            ),
        },
        {
            "id": "ADA_24_TOR_TUNGUSKA",
            "kind": "ADA",
            "subkind": "SHORAD",
            "system": "SA-15 Tor / 2S6M",
            "label": "24th AD Barasu SHORAD (12 km)",
            "unit_label": "24th AD & EW",
            "serial_ids": ["S43"],
            "paa_ids": ["HIDE_24AD_BARASU"],
            "radius_m": 12000.0,
            "color": "#fb7185",
            "dash": "6,4",
            "shorad_abort_pct": abort_pct,
            "max_suas_attrition_pct": pantsir_risk,
            "shutoff_on_kill_21_ew": False,
            "shutoff_variants": ["MTZD_12"],
            "effect_summary": "12 km 2nd-echelon SHORAD umbrella shielding 24th Tank BTG Barasu assembly & Barasu South artillery PAA.",
        },
    ]


def _find_flat_scoot_bays(
    dem20: np.ndarray,
    slope20: np.ndarray,
    center_xy: tuple[float, float],
    n_bays: int = 4,
    target_offset_m: float = 400.0,
    max_slope_deg: float = 6.0,
) -> list[dict[str, Any]]:
    h_grid, w_grid = dem20.shape
    cx, cy = center_xy

    def _sample(arr: np.ndarray, x: float, y: float) -> float:
        c = max(0, min(w_grid - 1, int(round((x - XMIN) / 20.0))))
        r = max(0, min(h_grid - 1, int(round((YMAX - y) / 20.0))))
        return float(arr[r, c])

    cands: list[tuple[float, float, float, float, float, float]] = []
    for deg in range(0, 360, 10):
        rad_ang = math.radians(deg)
        for rad in (target_offset_m, target_offset_m - 20.0, target_offset_m + 20.0, target_offset_m - 40.0, target_offset_m + 50.0):
            bx = round(cx + rad * math.cos(rad_ang), 1)
            by = round(cy + rad * math.sin(rad_ang), 1)
            if not (XMIN + 100.0 <= bx <= XMAX - 100.0 and YMIN + 100.0 <= by <= YMAX - 100.0):
                continue
            c0 = max(1, min(w_grid - 2, int(round((bx - XMIN) / 20.0))))
            r0 = max(1, min(h_grid - 2, int(round((YMAX - by) / 20.0))))
            sl_max = float(np.nanmax(slope20[r0 - 1 : r0 + 2, c0 - 1 : c0 + 2]))
            sl_pt = _sample(slope20, bx, by)
            el_pt = _sample(dem20, bx, by)
            if math.isfinite(sl_max) and sl_max < max_slope_deg:
                score = sl_max + 0.015 * abs(rad - target_offset_m)
                cands.append((score, sl_pt, sl_max, el_pt, bx, by))

    cands.sort(key=lambda t: t[0])
    chosen: list[tuple[float, float, float, float, float, float]] = []
    for item in cands:
        _, _, _, _, bx, by = item
        if all(math.hypot(bx - ch[4], by - ch[5]) >= 360.0 for ch in chosen):
            chosen.append(item)
            if len(chosen) == n_bays:
                break

    if len(chosen) < 3:
        raise RuntimeError(f"Could not find >=3 flat (<{max_slope_deg} deg) bays around {center_xy}")

    # Order clockwise around PAA center for realistic alternating scoot cycle
    chosen.sort(key=lambda t: math.atan2(t[5] - cy, t[4] - cx))
    bays: list[dict[str, Any]] = []
    for idx, (_, sl_pt, sl_max, el_pt, bx, by) in enumerate(chosen, 1):
        bays.append(
            {
                "bay_id": f"BAY_{idx}",
                "xy": [round(bx, 1), round(by, 1)],
                "mgrs": utm11n_to_mgrs(bx, by),
                "elev_m": round(el_pt, 1),
                "slope_deg": round(sl_pt, 2),
                "footprint_60m_max_slope_deg": round(sl_max, 2),
                "offset_from_center_m": round(math.hypot(bx - cx, by - cy), 1),
            }
        )
    return bays


def _live_fa_centroid(
    nm: dict[str, Any] | None,
    sc_id: str,
    serial_ids: list[str],
) -> tuple[float, float] | None:
    if not nm or sc_id not in nm.get("scenarios", {}):
        return None
    tracks = nm["scenarios"][sc_id].get("spacing", {}).get("standard", {}).get("serial_tracks", {})
    xs: list[float] = []
    ys: list[float] = []
    for sid in serial_ids:
        tr = tracks.get(sid)
        if not tr:
            continue
        for p in tr.get("bp_platoons") or []:
            xs.append(float(p["cx"]))
            ys.append(float(p["cy"]))
    if not xs:
        return None
    return (round(sum(xs) / len(xs), 1), round(sum(ys) / len(ys), 1))


def _find_nearest_4bay_cluster(
    dem20: np.ndarray,
    slope20: np.ndarray,
    target_xy: tuple[float, float],
    max_slope_deg: float = 4.2,
) -> tuple[tuple[float, float], list[dict[str, Any]]] | None:
    """Find the closest center (<= 360 m from target_xy) with 4 real-terrain scoot bays <= max_slope_deg."""
    tx, ty = target_xy
    offsets: list[tuple[float, float]] = [(0.0, 0.0)]
    for r in (120.0, 240.0, 360.0):
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            offsets.append((r * math.cos(rad), r * math.sin(rad)))
    for dx, dy in offsets:
        cx, cy = round(tx + dx, 1), round(ty + dy, 1)
        try:
            bays = _find_flat_scoot_bays(
                dem20, slope20, (cx, cy), n_bays=4, target_offset_m=400.0, max_slope_deg=max_slope_deg
            )
        except RuntimeError:
            continue
        if len(bays) == 4 and all(
            b["elev_m"] > 400.0 and b["footprint_60m_max_slope_deg"] <= max_slope_deg for b in bays
        ):
            return (cx, cy), bays
    return None


def _build_fires_specs(
    dem20: np.ndarray,
    slope20: np.ndarray,
    nm: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    # All 12 scenarios (OPORD/NTC x ECOA1/2/3 x Area/Mobile) auto-sync EVERY FA serial (S15, S16, S17, S18, S42)
    # onto DEM-verified (<= 4.2 deg 60m slope) 4-bay scoot clusters strictly <= 1.2 km from live solver PAAs,
    # grouping only serials <= 2.0 km apart and auto-splitting any wider pair into dedicated per-serial specs.
    paa_defs: list[dict[str, Any]] = [
        # --- CENTRAL CORRIDOR AREA DEFENSE (ECOA1) ---
        {
            "id": "FA_PAA_NORTH_ECHO",
            "paa_id": "PAA_NORTH_ECHO",
            "label": "Echo Valley / North Granite PAA",
            "unit_label": "21st FA BN (1-2/21 SP FA)",
            "scenarios": ["NTC_ECOA1", "OPORD_ECOA1"],
            "serial_ids": ["S15"],
            "center_xy": (548600.0, 3920800.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 225.0,
            "fan_half_angle_deg": 52.0,
            "note": "Reverse-slope PAA 9 km NE of Razish behind Granite ridge; fires prep barrages into Iron Triangle & Granite exits.",
            "sync_sc": "OPORD_ECOA1",
        },
        {
            "id": "FA_PAA_SIBERIA_781",
            "paa_id": "PAA_SIBERIA_781",
            "label": "Siberia Rear SP FA PAA",
            "unit_label": "3/21 FA & 251st SP FA [Att]",
            "scenarios": ["NTC_ECOA1", "OPORD_ECOA1"],
            "serial_ids": ["S16", "S17"],
            "center_xy": (552700.0, 3909000.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 265.0,
            "fan_half_angle_deg": 58.0,
            "note": "Central basin SP firing complex 8 km east of Razish; covers Razish, John Wayne, Tiefort, and Siberia Hinge.",
            "sync_sc": "OPORD_ECOA1",
        },
        {
            "id": "FA_PAA_781_MRL_E1",
            "paa_id": "PAA_781_MRL",
            "label": "781 Bowl Rocket PAA (ECOA 1)",
            "unit_label": "2511 Prima / BM-21 Grad MRL",
            "scenarios": ["NTC_ECOA1", "OPORD_ECOA1"],
            "serial_ids": ["S18"],
            "center_xy": (554800.0, 3911750.0),
            "primary_system": "BM-21 Grad / Prima MRL",
            "secondary_system": "1L219 Zoopark-1M CBR",
            "max_range_m": 20400.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 265.0,
            "fan_half_angle_deg": 56.0,
            "note": "781 Bowl MRL & counter-battery radar complex firing rapid area salvos over Razish and John Wayne approaches.",
            "sync_sc": "OPORD_ECOA1",
        },
        # --- SOUTHERN WHALE AREA DEFENSE (ECOA2) ---
        {
            "id": "FA_PAA_BITTER_E",
            "paa_id": "PAA_BITTER_E",
            "label": "Bitter Springs East PAA",
            "unit_label": "21st FA BN (1-3/21 SP FA)",
            "scenarios": ["NTC_ECOA2", "OPORD_ECOA2"],
            "serial_ids": ["S15", "S16"],
            "center_xy": (554600.0, 3901850.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 250.0,
            "fan_half_angle_deg": 55.0,
            "note": "Southern Ecoa 2 firing complex supporting K4 Whale Gap breach, Whale Shoulder suppression, and Alvord flank fires.",
            "sync_sc": "OPORD_ECOA2",
        },
        {
            "id": "FA_PAA_SIBERIA_781_E2",
            "paa_id": "PAA_SIBERIA_781",
            "label": "Siberia Rear SP FA PAA (ECOA 2)",
            "unit_label": "251st SP FA [Att]",
            "scenarios": ["NTC_ECOA2", "OPORD_ECOA2"],
            "serial_ids": ["S17"],
            "center_xy": (552400.0, 3909000.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 245.0,
            "fan_half_angle_deg": 55.0,
            "note": "Northern-flank attached SP FA group in Siberia Rear firing into Tiefort South and Whale northern shoulder.",
            "sync_sc": "OPORD_ECOA2",
        },
        {
            "id": "FA_PAA_781_MRL_E2",
            "paa_id": "PAA_781_MRL",
            "label": "781 Bowl Rocket PAA (ECOA 2)",
            "unit_label": "2511 Prima / BM-21 Grad MRL",
            "scenarios": ["NTC_ECOA2", "OPORD_ECOA2"],
            "serial_ids": ["S18"],
            "center_xy": (555250.0, 3910750.0),
            "primary_system": "BM-21 Grad / Prima MRL",
            "secondary_system": "1L219 Zoopark-1M CBR",
            "max_range_m": 20400.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 245.0,
            "fan_half_angle_deg": 56.0,
            "note": "781 Bowl MRL & Zoopark-1M complex delivering area suppression into Bitter Springs and Whale Gap mouth.",
            "sync_sc": "OPORD_ECOA2",
        },
        {
            "id": "FA_PAA_24FA_BARASU",
            "paa_id": "PAA_24FA_BARASU",
            "label": "Barasu South 2nd-Ech PAA",
            "unit_label": "24th Tank BTG SP FA BN",
            "scenarios": ["NTC_ECOA1", "OPORD_ECOA1", "NTC_ECOA2", "OPORD_ECOA2"],
            "serial_ids": ["S42"],
            "center_xy": (557200.0, 3914800.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "BM-21 Grad MRL",
            "max_range_m": 24700.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 245.0,
            "fan_half_angle_deg": 55.0,
            "note": "2nd-echelon heavy SP artillery group staging off-axis in Barasu South basin to reinforce breakthrough fires.",
            "sync_sc": "OPORD_ECOA1",
        },
        # --- NORTHERN CORRIDOR (ECOA3 AREA DEFENSE: GRANITE PASS / IRON TRIANGLE) ---
        {
            "id": "FA_PAA_NORTH_ECHO_E3",
            "paa_id": "PAA_NORTH_ECHO",
            "label": "Echo Valley / North Granite PAA (ECOA 3)",
            "unit_label": "21st FA BN (1-2/21 SP FA)",
            "scenarios": ["NTC_ECOA3", "OPORD_ECOA3"],
            "serial_ids": ["S15"],
            "center_xy": (548600.0, 3920800.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 225.0,
            "fan_half_angle_deg": 52.0,
            "note": "Northern Granite Area Defense PAA behind Granite northern ridge; fires massed 152mm prep into K6 Granite mouth & Iron Triangle.",
            "sync_sc": "OPORD_ECOA3",
        },
        {
            "id": "FA_PAA_BARASU_EAST_E3",
            "paa_id": "PAA_BARASU_EAST",
            "label": "Barasu East / North Basin PAA (ECOA 3)",
            "unit_label": "3/21 FA & 251st SP FA [Att]",
            "scenarios": ["NTC_ECOA3", "OPORD_ECOA3"],
            "serial_ids": ["S16", "S17"],
            "center_xy": (558400.0, 3917100.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 265.0,
            "fan_half_angle_deg": 55.0,
            "note": "Level Barasu East firing complex 11 km east of K6 Granite; sustains 90s shoot-and-scoot counter-battery and Iron Triangle fires.",
            "sync_sc": "OPORD_ECOA3",
        },
        {
            "id": "FA_PAA_781_MRL_E3",
            "paa_id": "PAA_781_MRL",
            "label": "781 Bowl Rocket PAA (ECOA 3)",
            "unit_label": "2511 Prima / BM-21 Grad MRL",
            "scenarios": ["NTC_ECOA3", "OPORD_ECOA3"],
            "serial_ids": ["S18"],
            "center_xy": (555600.0, 3911800.0),
            "primary_system": "BM-21 Grad / Prima MRL",
            "secondary_system": "1L219 Zoopark-1M CBR",
            "max_range_m": 20400.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 275.0,
            "fan_half_angle_deg": 56.0,
            "note": "Southern-flank rocket PAA delivering rapid area salvos into Iron Triangle and Granite Pass south shoulders.",
            "sync_sc": "OPORD_ECOA3",
        },
        {
            "id": "FA_PAA_24FA_BARASU_E3",
            "paa_id": "PAA_24FA_BARASU_E",
            "label": "Barasu SE 2nd-Ech PAA (ECOA 3)",
            "unit_label": "24th Tank BTG SP FA BN",
            "scenarios": ["NTC_ECOA3", "OPORD_ECOA3"],
            "serial_ids": ["S42"],
            "center_xy": (559000.0, 3914500.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "BM-21 Grad MRL",
            "max_range_m": 24700.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 260.0,
            "fan_half_angle_deg": 55.0,
            "note": "2nd-echelon heavy SP artillery group on flat Barasu SE desert floor reinforcing northern-corridor breakthrough fires.",
            "sync_sc": "OPORD_ECOA3",
        },
        # --- CENTRAL RAZISH MANEUVER / MOBILE DEFENSE (ECOA1_MOB) ---
        {
            "id": "FA_PAA_NORTH_ECHO_E1M",
            "paa_id": "PAA_NORTH_ECHO",
            "label": "Echo Valley NE Recoil PAA (Razish Mobile)",
            "unit_label": "21st FA BN (1-2/21 SP FA)",
            "scenarios": ["NTC_ECOA1_MOB", "OPORD_ECOA1_MOB"],
            "serial_ids": ["S15"],
            "center_xy": (549800.0, 3921400.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 222.0,
            "fan_half_angle_deg": 54.0,
            "note": "Re-echeloned northern scoot PAA supporting 211th smoke disengagement from Razish and sealing northern flank of Siberia Strike EA.",
            "sync_sc": "OPORD_ECOA1_MOB",
            "area_ref_sc": "OPORD_ECOA1",
        },
        {
            "id": "FA_PAA_SIBERIA_E_E1M",
            "paa_id": "PAA_SIBERIA_781",
            "label": "East Range / Siberia Rear PAA (Razish Mobile)",
            "unit_label": "3/21 FA & 251st SP FA [Att]",
            "scenarios": ["NTC_ECOA1_MOB", "OPORD_ECOA1_MOB"],
            "serial_ids": ["S16", "S17"],
            "center_xy": (555400.0, 3909400.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 265.0,
            "fan_half_angle_deg": 58.0,
            "note": "Pulled 3.2 km east behind 212th/213th Siberia striking coils; provides 211th recoil smoke and isolation fires over Siberia Strike EA.",
            "sync_sc": "OPORD_ECOA1_MOB",
            "area_ref_sc": "OPORD_ECOA1",
        },
        {
            "id": "FA_PAA_781_MRL_E1M",
            "paa_id": "PAA_781_MRL",
            "label": "781 East Rocket PAA (Razish Mobile)",
            "unit_label": "2511 Prima / BM-21 Grad MRL",
            "scenarios": ["NTC_ECOA1_MOB", "OPORD_ECOA1_MOB"],
            "serial_ids": ["S18"],
            "center_xy": (556800.0, 3911800.0),
            "primary_system": "BM-21 Grad / Prima MRL",
            "secondary_system": "1L219 Zoopark-1M CBR",
            "max_range_m": 20400.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 265.0,
            "fan_half_angle_deg": 56.0,
            "note": "Deep East Range rocket bays firing counterattack prep and scatterable isolation salvos ahead of 212th/213th/214th flank strike.",
            "sync_sc": "OPORD_ECOA1_MOB",
            "area_ref_sc": "OPORD_ECOA1",
        },
        {
            "id": "FA_PAA_24FA_BARASU_E1M",
            "paa_id": "PAA_24FA_BARASU",
            "label": "Barasu SE 2nd-Ech PAA (Razish Mobile)",
            "unit_label": "24th Tank BTG SP FA BN",
            "scenarios": ["NTC_ECOA1_MOB", "OPORD_ECOA1_MOB"],
            "serial_ids": ["S42"],
            "center_xy": (558600.0, 3914600.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "BM-21 Grad MRL",
            "max_range_m": 24700.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 252.0,
            "fan_half_angle_deg": 55.0,
            "note": "Re-echeloned 2nd-echelon SP FA group cleanly clear of 24th Tank coils; reinforces Maneuver/Mobile counterattack fires into Central Bowl.",
            "sync_sc": "OPORD_ECOA1_MOB",
            "area_ref_sc": "OPORD_ECOA1",
        },
        # --- SOUTHERN WHALE MANEUVER / MOBILE DEFENSE (ECOA2_MOB) ---
        {
            "id": "FA_PAA_BITTER_FE_E2M",
            "paa_id": "PAA_BITTER_E",
            "label": "Bitter Far-East Recoil PAA (Whale Mobile)",
            "unit_label": "21st FA BN (1-3/21 SP FA)",
            "scenarios": ["NTC_ECOA2_MOB", "OPORD_ECOA2_MOB"],
            "serial_ids": ["S15", "S16"],
            "center_xy": (556400.0, 3903700.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 250.0,
            "fan_half_angle_deg": 56.0,
            "note": "Re-echeloned 3.2 km NE behind Bitter East striking coils; fires 211th Whale disengagement smoke and Whale Strike EA isolation.",
            "sync_sc": "OPORD_ECOA2_MOB",
            "area_ref_sc": "OPORD_ECOA2",
        },
        {
            "id": "FA_PAA_SIBERIA_S_E2M",
            "paa_id": "PAA_SIBERIA_781",
            "label": "Siberia South / 781 PAA (Whale Mobile)",
            "unit_label": "251st SP FA [Att]",
            "scenarios": ["NTC_ECOA2_MOB", "OPORD_ECOA2_MOB"],
            "serial_ids": ["S17"],
            "center_xy": (554800.0, 3909200.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 245.0,
            "fan_half_angle_deg": 55.0,
            "note": "Lateral northern-flank SP FA bays covering Tiefort South approach and 214th Tank CAR counterattack door-slam behind Whale Gap.",
            "sync_sc": "OPORD_ECOA2_MOB",
            "area_ref_sc": "OPORD_ECOA2",
        },
        {
            "id": "FA_PAA_781_MRL_E2M",
            "paa_id": "PAA_781_MRL",
            "label": "781 East Rocket PAA (Whale Mobile)",
            "unit_label": "2511 Prima / BM-21 Grad MRL",
            "scenarios": ["NTC_ECOA2_MOB", "OPORD_ECOA2_MOB"],
            "serial_ids": ["S18"],
            "center_xy": (556800.0, 3911800.0),
            "primary_system": "BM-21 Grad / Prima MRL",
            "secondary_system": "1L219 Zoopark-1M CBR",
            "max_range_m": 20400.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 245.0,
            "fan_half_angle_deg": 56.0,
            "note": "Deep 781 East MRL bays firing massed salvos into Bitter Springs kill bowl as 212th/213th/214th counterattack triggers.",
            "sync_sc": "OPORD_ECOA2_MOB",
            "area_ref_sc": "OPORD_ECOA2",
        },
        {
            "id": "FA_PAA_24FA_BARASU_E2M",
            "paa_id": "PAA_24FA_BARASU",
            "label": "Barasu SE 2nd-Ech PAA (Whale Mobile)",
            "unit_label": "24th Tank BTG SP FA BN",
            "scenarios": ["NTC_ECOA2_MOB", "OPORD_ECOA2_MOB"],
            "serial_ids": ["S42"],
            "center_xy": (558600.0, 3914600.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "BM-21 Grad MRL",
            "max_range_m": 24700.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 245.0,
            "fan_half_angle_deg": 55.0,
            "note": "2nd-echelon heavy SP FA staged on flat Barasu SE floor to weight southern counterattack and counter-battery duel.",
            "sync_sc": "OPORD_ECOA2_MOB",
            "area_ref_sc": "OPORD_ECOA2",
        },
        # --- NORTHERN GRANITE MANEUVER / MOBILE DEFENSE (ECOA3_MOB) ---
        {
            "id": "FA_PAA_LEACH_NE_E3M",
            "paa_id": "PAA_NORTH_ECHO",
            "label": "Leach / North Echo Recoil PAA (Granite Mobile)",
            "unit_label": "21st FA BN (1-2/21 SP FA)",
            "scenarios": ["NTC_ECOA3_MOB", "OPORD_ECOA3_MOB"],
            "serial_ids": ["S15"],
            "center_xy": (550600.0, 3922400.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 228.0,
            "fan_half_angle_deg": 54.0,
            "note": "Pulled 2.6 km NE into flat North Echo / Leach draws behind K6 Granite delay line; covers 211th recoil smoke and Granite Strike EA.",
            "sync_sc": "OPORD_ECOA3_MOB",
            "area_ref_sc": "OPORD_ECOA3",
        },
        {
            "id": "FA_PAA_BARASU_FE_E3M",
            "paa_id": "PAA_BARASU_EAST",
            "label": "Barasu Far-East Recoil PAA (Granite Mobile)",
            "unit_label": "3/21 FA & 251st SP FA [Att]",
            "scenarios": ["NTC_ECOA3_MOB", "OPORD_ECOA3_MOB"],
            "serial_ids": ["S16", "S17"],
            "center_xy": (559600.0, 3917200.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 265.0,
            "fan_half_angle_deg": 56.0,
            "note": "Deep Barasu Far-East scoot bays cleanly >= 6 km behind Granite Mobile striking coils; masses fires across Granite Bowl kill box.",
            "sync_sc": "OPORD_ECOA3_MOB",
            "area_ref_sc": "OPORD_ECOA3",
        },
        {
            "id": "FA_PAA_781_MRL_E3M",
            "paa_id": "PAA_781_MRL",
            "label": "781 East Rocket PAA (Granite Mobile)",
            "unit_label": "2511 Prima / BM-21 Grad MRL",
            "scenarios": ["NTC_ECOA3_MOB", "OPORD_ECOA3_MOB"],
            "serial_ids": ["S18"],
            "center_xy": (556800.0, 3911800.0),
            "primary_system": "BM-21 Grad / Prima MRL",
            "secondary_system": "1L219 Zoopark-1M CBR",
            "max_range_m": 20400.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 272.0,
            "fan_half_angle_deg": 56.0,
            "note": "Deep lateral rocket PAA delivering rapid suppression into Granite Bowl ahead of 212th/213th/214th pincer launch.",
            "sync_sc": "OPORD_ECOA3_MOB",
            "area_ref_sc": "OPORD_ECOA3",
        },
        {
            "id": "FA_PAA_24FA_BARASU_E3M",
            "paa_id": "PAA_24FA_BARASU_E",
            "label": "Barasu Far-SE 2nd-Ech PAA (Granite Mobile)",
            "unit_label": "24th Tank BTG SP FA BN",
            "scenarios": ["NTC_ECOA3_MOB", "OPORD_ECOA3_MOB"],
            "serial_ids": ["S42"],
            "center_xy": (560000.0, 3914400.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "BM-21 Grad MRL",
            "max_range_m": 24700.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 260.0,
            "fan_half_angle_deg": 55.0,
            "note": "Deep 2nd-echelon SP FA bays on Barasu Far-SE floor supporting 24th Tank Granite exploitation and counter-battery fires.",
            "sync_sc": "OPORD_ECOA3_MOB",
            "area_ref_sc": "OPORD_ECOA3",
        },
        # --- CENTRAL OFFENSIVE COAs (ECOA1_INT & ECOA1_DISP: RAZISH -> CRASH -> OBJ DEBNAM) ---
        {
            "id": "FA_PAA_IRON_FWD_E1_OFF",
            "paa_id": "PAA_IRON_FWD_OFF",
            "label": "Iron Triangle Forward Offensive PAA (COA 1C/1D)",
            "unit_label": "21st FA BN (1-2/21 SP FA)",
            "scenarios": ["NTC_ECOA1_INT", "OPORD_ECOA1_INT", "NTC_ECOA1_DISP", "OPORD_ECOA1_DISP"],
            "serial_ids": ["S15"],
            "center_xy": (544600.0, 3914800.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 242.0,
            "fan_half_angle_deg": 56.0,
            "note": "Forward-displaced northern offensive SP FA battery ranging Crash Hill, Debnam Pass & Pioneer foothills (24.7 km).",
            "sync_sc": "OPORD_ECOA1_INT",
        },
        {
            "id": "FA_PAA_SIBERIA_FWD_E1_OFF",
            "paa_id": "PAA_SIBERIA_FWD_OFF",
            "label": "Siberia West Forward Offensive PAA (COA 1C/1D)",
            "unit_label": "3/21 FA & 251st SP FA [Att]",
            "scenarios": ["NTC_ECOA1_INT", "OPORD_ECOA1_INT", "NTC_ECOA1_DISP", "OPORD_ECOA1_DISP"],
            "serial_ids": ["S16", "S17"],
            "center_xy": (547800.0, 3909500.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 258.0,
            "fan_half_angle_deg": 58.0,
            "note": "Forward-pushed Fire Group west of Siberia Hinge delivering rolling 152mm breach & exploitation fires across Hidden Valley to Bicycle Lake West.",
            "sync_sc": "OPORD_ECOA1_INT",
        },
        {
            "id": "FA_PAA_781_MRL_E1_OFF",
            "paa_id": "PAA_781_MRL_OFF",
            "label": "Siberia East Forward MRL & Zoopark PAA (COA 1C/1D)",
            "unit_label": "2511 Prima / BM-21 Grad MRL",
            "scenarios": ["NTC_ECOA1_INT", "OPORD_ECOA1_INT", "NTC_ECOA1_DISP", "OPORD_ECOA1_DISP"],
            "serial_ids": ["S18"],
            "center_xy": (549800.0, 3910800.0),
            "primary_system": "BM-21 Grad / Prima MRL",
            "secondary_system": "1L219 Zoopark-1M CBR",
            "max_range_m": 20400.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 258.0,
            "fan_half_angle_deg": 56.0,
            "note": "Forward rocket & Zoopark-1M counter-battery complex suppressing Blue indirect fires & saturating Debnam Pass defenders.",
            "sync_sc": "OPORD_ECOA1_INT",
        },
        {
            "id": "FA_PAA_24FA_SIBERIA_E1_OFF",
            "paa_id": "PAA_24FA_SIBERIA_OFF",
            "label": "Siberia Rear 2nd-Ech Offensive PAA (COA 1C/1D)",
            "unit_label": "24th Tank BTG SP FA BN",
            "scenarios": ["NTC_ECOA1_INT", "OPORD_ECOA1_INT", "NTC_ECOA1_DISP", "OPORD_ECOA1_DISP"],
            "serial_ids": ["S42"],
            "center_xy": (551800.0, 3909200.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "BM-21 Grad MRL",
            "max_range_m": 24700.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 258.0,
            "fan_half_angle_deg": 55.0,
            "note": "Forward-displaced 2nd-echelon SP FA supporting 24th Tank BTG follow-and-assume push west of Razish.",
            "sync_sc": "OPORD_ECOA1_INT",
        },
        # --- SOUTHERN WHALE OFFENSIVE COAs (ECOA2_INT & ECOA2_DISP: WHALE -> NO NAME -> OBJ LANGFORD) ---
        {
            "id": "FA_PAA_WHALE_E_OFF",
            "paa_id": "PAA_WHALE_E_OFF",
            "label": "Whale East / Bitter West Offensive PAA (COA 2C/2D)",
            "unit_label": "21st FA BN (1-3/21 SP FA)",
            "scenarios": ["NTC_ECOA2_INT", "OPORD_ECOA2_INT", "NTC_ECOA2_DISP", "OPORD_ECOA2_DISP"],
            "serial_ids": ["S15", "S16"],
            "center_xy": (549800.0, 3899800.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 252.0,
            "fan_half_angle_deg": 58.0,
            "note": "Forward-pushed southern SP FA complex 3 km east of K4 Whale delivering prep, smoke & counterfire all the way to Langford West & RUBA North.",
            "sync_sc": "OPORD_ECOA2_INT",
        },
        {
            "id": "FA_PAA_SIBERIA_FWD_E2_OFF",
            "paa_id": "PAA_SIBERIA_FWD_OFF",
            "label": "Siberia Forward Lateral PAA (COA 2C/2D)",
            "unit_label": "251st SP FA [Att]",
            "scenarios": ["NTC_ECOA2_INT", "OPORD_ECOA2_INT", "NTC_ECOA2_DISP", "OPORD_ECOA2_DISP"],
            "serial_ids": ["S17"],
            "center_xy": (547800.0, 3909500.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 232.0,
            "fan_half_angle_deg": 55.0,
            "note": "Northern-flank attached SP FA group suppressing VOD/Tiefort South & Bicycle-Langford lateral reinforcements.",
            "sync_sc": "OPORD_ECOA2_INT",
        },
        {
            "id": "FA_PAA_781_MRL_E2_OFF",
            "paa_id": "PAA_781_MRL_OFF",
            "label": "Siberia East MRL & Zoopark PAA (COA 2C/2D)",
            "unit_label": "2511 Prima / BM-21 Grad MRL",
            "scenarios": ["NTC_ECOA2_INT", "OPORD_ECOA2_INT", "NTC_ECOA2_DISP", "OPORD_ECOA2_DISP"],
            "serial_ids": ["S18"],
            "center_xy": (549800.0, 3910800.0),
            "primary_system": "BM-21 Grad / Prima MRL",
            "secondary_system": "1L219 Zoopark-1M CBR",
            "max_range_m": 20400.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 228.0,
            "fan_half_angle_deg": 56.0,
            "note": "Forward MRL & Zoopark-1M complex ranging No Name Valley & Langford East approaches.",
            "sync_sc": "OPORD_ECOA2_INT",
        },
        {
            "id": "FA_PAA_24FA_BITTER_E2_OFF",
            "paa_id": "PAA_24FA_BITTER_OFF",
            "label": "Bitter East 2nd-Ech Offensive PAA (COA 2C/2D)",
            "unit_label": "24th Tank BTG SP FA BN",
            "scenarios": ["NTC_ECOA2_INT", "OPORD_ECOA2_INT", "NTC_ECOA2_DISP", "OPORD_ECOA2_DISP"],
            "serial_ids": ["S42"],
            "center_xy": (553600.0, 3901600.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "BM-21 Grad MRL",
            "max_range_m": 24700.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 250.0,
            "fan_half_angle_deg": 55.0,
            "note": "Forward-pushed 24th Tank SP FA in Bitter Springs reinforcing deep southern exploitation onto OBJ Langford.",
            "sync_sc": "OPORD_ECOA2_INT",
        },
        # --- NORTHERN GRANITE OFFENSIVE COAs (ECOA3_INT & ECOA3_DISP: GRANITE -> UJEN -> BROWN PASS -> OBJ DRINKWATER) ---
        {
            "id": "FA_PAA_IRON_FWD_E3_OFF",
            "paa_id": "PAA_IRON_FWD_OFF",
            "label": "Iron Triangle Forward Offensive PAA (COA 3C/3D)",
            "unit_label": "21st FA BN (1-3/21 SP FA)",
            "scenarios": ["NTC_ECOA3_INT", "OPORD_ECOA3_INT", "NTC_ECOA3_DISP", "OPORD_ECOA3_DISP"],
            "serial_ids": ["S15", "S16"],
            "center_xy": (544600.0, 3914800.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 265.0,
            "fan_half_angle_deg": 58.0,
            "note": "Forward-displaced SP FA inside Iron Triangle delivering 152mm breach, smoke & counterfire across Ujen, Brown Pass & Drinkwater Basin.",
            "sync_sc": "OPORD_ECOA3_INT",
        },
        {
            "id": "FA_PAA_NORTH_ECHO_E3_OFF",
            "paa_id": "PAA_NORTH_ECHO",
            "label": "North Granite Lateral Offensive PAA (COA 3C/3D)",
            "unit_label": "251st SP FA [Att]",
            "scenarios": ["NTC_ECOA3_INT", "OPORD_ECOA3_INT", "NTC_ECOA3_DISP", "OPORD_ECOA3_DISP"],
            "serial_ids": ["S17"],
            "center_xy": (548600.0, 3920800.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "None",
            "max_range_m": 24700.0,
            "mrl_range_m": 0.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 248.0,
            "fan_half_angle_deg": 55.0,
            "note": "Northern Granite PAA supporting Granite Gap flank bypass & Drinkwater northern approach.",
            "sync_sc": "OPORD_ECOA3_INT",
        },
        {
            "id": "FA_PAA_781_MRL_E3_OFF",
            "paa_id": "PAA_781_MRL_OFF",
            "label": "Siberia North Forward MRL & Zoopark PAA (COA 3C/3D)",
            "unit_label": "2511 Prima / BM-21 Grad MRL",
            "scenarios": ["NTC_ECOA3_INT", "OPORD_ECOA3_INT", "NTC_ECOA3_DISP", "OPORD_ECOA3_DISP"],
            "serial_ids": ["S18"],
            "center_xy": (549800.0, 3910800.0),
            "primary_system": "BM-21 Grad / Prima MRL",
            "secondary_system": "1L219 Zoopark-1M CBR",
            "max_range_m": 20400.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 285.0,
            "fan_half_angle_deg": 56.0,
            "note": "Forward MRL & Zoopark-1M complex ranging Ujen Valley, Brown Pass & Pioneer Road.",
            "sync_sc": "OPORD_ECOA3_INT",
        },
        {
            "id": "FA_PAA_24FA_GRANITE_E3_OFF",
            "paa_id": "PAA_24FA_GRANITE_OFF",
            "label": "Granite East 2nd-Ech Offensive PAA (COA 3C/3D)",
            "unit_label": "24th Tank BTG SP FA BN",
            "scenarios": ["NTC_ECOA3_INT", "OPORD_ECOA3_INT", "NTC_ECOA3_DISP", "OPORD_ECOA3_DISP"],
            "serial_ids": ["S42"],
            "center_xy": (551200.0, 3916200.0),
            "primary_system": "2S19M1 152mm SP",
            "secondary_system": "BM-21 Grad MRL",
            "max_range_m": 24700.0,
            "mrl_range_m": 20400.0,
            "min_range_m": 4000.0,
            "fire_azimuth_deg": 265.0,
            "fan_half_angle_deg": 55.0,
            "note": "Forward-pushed 24th Tank SP FA in Granite Bowl supporting northern exploitation onto OBJ Drinkwater.",
            "sync_sc": "OPORD_ECOA3_INT",
        },
    ]

    out: list[dict[str, Any]] = []
    for p in paa_defs:
        sync_sc = p.get("sync_sc")
        sids = list(p["serial_ids"])

        # Auto-split multi-serial groups whenever live solver PAAs are > 2.0 km apart (or > 1.15 km from group centroid)
        sub_groups: list[tuple[str, str, list[str], tuple[float, float]]] = []
        if sync_sc and nm is not None and len(sids) > 1:
            indiv: list[tuple[str, tuple[float, float] | None]] = [
                (sid, _live_fa_centroid(nm, sync_sc, [sid])) for sid in sids
            ]
            valid_pts = [(sid, xy) for sid, xy in indiv if xy is not None]
            should_split = False
            if len(valid_pts) >= 2:
                mx = sum(xy[0] for _, xy in valid_pts) / len(valid_pts)
                my = sum(xy[1] for _, xy in valid_pts) / len(valid_pts)
                for i in range(len(valid_pts)):
                    if math.hypot(valid_pts[i][1][0] - mx, valid_pts[i][1][1] - my) > 1150.0:
                        should_split = True
                    for j in range(i + 1, len(valid_pts)):
                        if math.hypot(valid_pts[i][1][0] - valid_pts[j][1][0], valid_pts[i][1][1] - valid_pts[j][1][1]) > 2000.0:
                            should_split = True
            if should_split:
                for sid, xy in indiv:
                    sub_groups.append((f"{p['id']}_{sid}", f"{p['label']} ({sid})", [sid], xy or p["center_xy"]))
            else:
                grp_xy = _live_fa_centroid(nm, sync_sc, sids) or p["center_xy"]
                sub_groups.append((p["id"], p["label"], sids, grp_xy))
        else:
            live_xy = _live_fa_centroid(nm, sync_sc, sids) if (sync_sc and nm is not None) else None
            area_ref = p.get("area_ref_sc")
            target_xy = p["center_xy"]
            if live_xy is not None:
                if not area_ref:
                    target_xy = live_xy
                else:
                    area_xy = _live_fa_centroid(nm, area_ref, sids)
                    if area_xy is None or math.hypot(live_xy[0] - area_xy[0], live_xy[1] - area_xy[1]) >= 750.0:
                        target_xy = live_xy
            sub_groups.append((p["id"], p["label"], sids, target_xy))

        for spec_id, spec_label, grp_sids, target_xy in sub_groups:
            res = _find_nearest_4bay_cluster(dem20, slope20, target_xy, max_slope_deg=4.2)
            if res is None:
                res = _find_nearest_4bay_cluster(dem20, slope20, p["center_xy"], max_slope_deg=4.2)
            if res is not None:
                (cx, cy), bays = res
            else:
                cx, cy = target_xy
                bays = _find_flat_scoot_bays(dem20, slope20, (cx, cy), n_bays=4, target_offset_m=400.0, max_slope_deg=4.5)

            out.append(
                {
                    "id": spec_id,
                    "paa_id": p["paa_id"],
                    "label": spec_label,
                    "unit_label": p["unit_label"],
                    "scenarios": p["scenarios"],
                    "serial_ids": grp_sids,
                    "center_xy": [cx, cy],
                    "mgrs": utm11n_to_mgrs(cx, cy),
                    "primary_system": p["primary_system"],
                    "secondary_system": p["secondary_system"],
                    "max_range_m": p["max_range_m"],
                    "mrl_range_m": p["mrl_range_m"],
                    "min_range_m": p["min_range_m"],
                    "fire_azimuth_deg": p["fire_azimuth_deg"],
                    "fan_half_angle_deg": p["fan_half_angle_deg"],
                    "scoot_interval_min": 6,
                    "scoot_dwell_sec": 90,
                    "towed_dwell_sec": 210,
                    "scoot_offset_m": 400,
                    "firing_bays": bays,
                    "note": p["note"],
                }
            )
    return out


def _build_btg_variants(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    prof_rows = {
        r["force_id"]: dict(r)
        for r in conn.execute("SELECT * FROM force_profiles WHERE faction='OPFOR'").fetchall()
    }
    eq_by_force: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in conn.execute(
        "SELECT force_id, vehicle_id, qty FROM force_profile_equipment ORDER BY force_id, qty DESC"
    ).fetchall():
        eq_by_force[r["force_id"]].append(
            {
                "system": VEHICLE_LABELS.get(r["vehicle_id"], r["vehicle_id"].replace("_", " ")),
                "qty": int(r["qty"]),
            }
        )

    overrides: dict[str, dict[str, Any]] = {
        "MECH_APC_21": {
            "name": "21st MECH APC BTG",
            "short_label": "21st APC (Default)",
            "platform_mix": "BTR-80A + T-90A",
            "mobility_type": "Wheeled APC + Tank CAR",
            "speed_mult": 1.00,
            "defile_speed_mult": 1.00,
            "dispersion_frontage_mult": 1.00,
            "slope_cap_deg": 18,
            "fa_dwell_sec": 90,
            "fa_system": "2S19M1 SP (90s scoot)",
            "ew_tier": 2,
            "ew_active": True,
            "ew_system": "RB-341V Leer-3 (Tier-2)",
            "ada_system": "SA-17 Buk / SA-22 Pantsir / 2S6M",
            "has_arena_aps_lwr": False,
            "optics_platform": "BTR_80A",
            "aps_target": "BTR_80A",
            "tactical_note": "Baseline wheeled BTR-80A BTG: fast on graded MSRs, 18 deg slope ceiling forces valley channeling, full Tier-2 Leer-3 EW and 90s SP shoot-and-scoot; in Maneuver/Mobile Defense, 211th executes delay-and-fix while 212th/213th/214th coil mounted for flank counterattack.",
        },
        "MECH_IFV_111": {
            "name": "111th MECH IFV BTG",
            "short_label": "111th IFV (Tracked)",
            "platform_mix": "BMP-3M + T-90M (Arena APS/LWR)",
            "mobility_type": "Tracked IFV + Heavy Tank CAR",
            "speed_mult": 1.08,
            "defile_speed_mult": 0.85,
            "dispersion_frontage_mult": 1.05,
            "slope_cap_deg": 22,
            "fa_dwell_sec": 90,
            "fa_system": "2S19M1 SP (90s scoot)",
            "ew_tier": 2,
            "ew_active": True,
            "ew_system": "R-330Zh Zhitel (Tier-2)",
            "ada_system": "SA-15 Tor / 2S6M SHORAD",
            "has_arena_aps_lwr": True,
            "optics_platform": "BMP_3M",
            "aps_target": "T_90M",
            "tactical_note": "Tracked BMP-3M + T-90M climbs up to 20-22 deg firing shoulders (+8% off-road tempo) while concealing Maneuver/Mobile Defense strike coils in <=8 deg wadi draws; Zhitel Tier-2 EW and Arena APS/LWR (defeats 65% flat AT; top-attack bypasses 95%), with 0.85x pinch in 200 m defiles.",
        },
        "MTZD_12": {
            "name": "12th MOTORIZED BTG",
            "short_label": "12th MTZD (Towed / No EW)",
            "platform_mix": "BTR-82A + T-72B3 + Towed 2A65",
            "mobility_type": "Motorized Wheeled + Towed FA",
            "speed_mult": 0.82,
            "defile_speed_mult": 0.90,
            "dispersion_frontage_mult": 0.85,
            "slope_cap_deg": 18,
            "fa_dwell_sec": 210,
            "fa_system": "Towed 2A65 (210s limber)",
            "ew_tier": 0,
            "ew_active": False,
            "ew_system": "None (Tier-0 · EW OFF)",
            "ada_system": "SA-18 Igla MANPADS (5.2 km)",
            "has_arena_aps_lwr": False,
            "optics_platform": "BTR_82",
            "aps_target": "BTR_82",
            "tactical_note": "Slower 0.82x motorized tempo tethered to flat <=10 deg MSR corridors with Tier-0 EW (EW dome OFF, GPS precision fires unlocked) and 210s towed 2A65 limber lag; dismount infantry screen forward on 12-26 deg rocky spurs and wadi defilade while avoiding cliff escarpments.",
        },
        "TANK_24": {
            "name": "24th TANK REGIMENT",
            "short_label": "24th Tank (Heavy Wedge)",
            "platform_mix": "T-90M + BMP-2 / BMP-3M",
            "mobility_type": "Heavy Armor Twin-Wedge",
            "speed_mult": 1.14,
            "defile_speed_mult": 0.88,
            "dispersion_frontage_mult": 1.25,
            "slope_cap_deg": 15,
            "fa_dwell_sec": 90,
            "fa_system": "2S19M1 Heavy SP (90s scoot)",
            "ew_tier": 1,
            "ew_active": True,
            "ew_system": "Borisoglebsk-2 (Tier-1)",
            "ada_system": "2S6M Tunguska / SA-15 Tor",
            "has_arena_aps_lwr": True,
            "optics_platform": "T_90M",
            "aps_target": "T_90M",
            "tactical_note": "High-momentum 1.14x heavy armor force expanding into 1.25x wider battle wedges across <=15 deg valley floors; single organic Mech BN preserves the full forward fixing screen in Maneuver/Mobile Defense while T-90M wedges coil for flank counterattack under Tier-1 Borisoglebsk EW and Arena APS/LWR.",
        },
    }

    variants: dict[str, dict[str, Any]] = {}
    for fid in ("MECH_APC_21", "MECH_IFV_111", "MTZD_12", "TANK_24"):
        db_row = prof_rows[fid]
        ov = overrides[fid]
        ew_eval = evaluate_ew_environment(ov["ew_tier"], n_ticks=30)
        opt = get_optics_tier(ov["optics_platform"])
        aps_flat = evaluate_lwr_aps_engagement(
            "AT4_FLAT", ov["aps_target"], attack_profile="FLAT_DIRECT", aps_equipped=ov["has_arena_aps_lwr"]
        )
        aps_top = evaluate_lwr_aps_engagement(
            "ATGM_JAVELIN", ov["aps_target"], attack_profile="TOP_ATTACK", aps_equipped=ov["has_arena_aps_lwr"]
        )
        eq_list = eq_by_force.get(fid, [])
        eq_str = ", ".join(f"{e['qty']}x {e['system']}" for e in eq_list[:6])
        variants[fid] = {
            "id": fid,
            "name": ov["name"],
            "short_label": ov["short_label"],
            "platform_mix": ov["platform_mix"],
            "mobility_type": ov["mobility_type"],
            "speed_mult": ov["speed_mult"],
            "defile_speed_mult": ov["defile_speed_mult"],
            "dispersion_frontage_mult": ov["dispersion_frontage_mult"],
            "slope_cap_deg": ov["slope_cap_deg"],
            "db_road_kmh": float(db_row["march_road_kmh"]),
            "db_offroad_kmh": float(db_row["march_offroad_kmh"]),
            "db_df_range_m": float(db_row["organic_df_range_m"]),
            "db_if_range_m": float(db_row["organic_if_range_m"]),
            "ada_radius_m": float(db_row["organic_ada_radius_m"]),
            "ada_system": ov["ada_system"],
            "fa_dwell_sec": ov["fa_dwell_sec"],
            "fa_system": ov["fa_system"],
            "ew_tier": ov["ew_tier"],
            "ew_active": ov["ew_active"],
            "ew_system": ov["ew_system"],
            "ew_atak_pct": int(round(ew_eval.blue_handheld_atak_reliability * 100)),
            "ew_fbcb2_pct": int(round(ew_eval.blue_vehicle_fbcb2_reliability * 100)),
            "ew_excalibur_locked": ew_eval.excalibur_gps_locked,
            "ew_arty_cep_m": ew_eval.arty_cep_m,
            "has_arena_aps_lwr": ov["has_arena_aps_lwr"],
            "aps_flat_intercept_pct": int(round(aps_flat.aps_intercept_prob * 100)),
            "aps_top_attack_bypass_pct": int(round(aps_top.aps_bypass_prob * 100)),
            "thermal_range_m": opt.max_range_m,
            "equipment_summary": eq_str,
            "equipment": eq_list,
            "tactical_note": ov["tactical_note"],
        }
    return variants


def _reconstruct_eval_axes(nm: dict[str, Any]) -> dict[str, dict[str, Any]]:
    axes_eval: dict[str, dict[str, Any]] = {}
    for aid, ax in nm["axes"].items():
        pts = ax["pts_sxy"]
        s_m = np.array([float(p[0]) * 1000.0 for p in pts], dtype=np.float64)
        xs = np.array([float(p[1]) for p in pts], dtype=np.float64)
        ys = np.array([float(p[2]) for p in pts], dtype=np.float64)
        wl = np.array([float(p[5]) for p in pts], dtype=np.float64)
        wr = np.array([float(p[6]) for p in pts], dtype=np.float64)
        axes_eval[aid] = {
            "length_m": float(ax["length_km"]) * 1000.0,
            "s_m": s_m,
            "x": xs,
            "y": ys,
            "w_left_m": wl,
            "w_right_m": wr,
        }
    return axes_eval


def _build_dwell_heatmaps(nm: dict[str, Any]) -> dict[str, dict[str, list[list[float]]]]:
    units_by_id = {u["id"]: u for u in nm["units"]}
    axes_eval = _reconstruct_eval_axes(nm)
    nx_cell = int(math.ceil((XMAX - XMIN) / DWELL_CELL_M))
    ny_cell = int(math.ceil((YMAX - YMIN) / DWELL_CELL_M))

    heatmaps: dict[str, dict[str, list[list[float]]]] = {}
    for sc_id, sc_data in nm["scenarios"].items():
        heatmaps[sc_id] = {}
        for sp_key, sp_data in sc_data["spacing"].items():
            cell_vm: dict[tuple[int, int], float] = defaultdict(float)
            cell_vsum: dict[tuple[int, int], float] = defaultdict(float)
            serial_tracks = sp_data["serial_tracks"]

            for sid, tr in serial_tracks.items():
                u = units_by_id[sid]
                ax = axes_eval[tr["axis_id"]]
                s_head_arr = tr["s_head_by_t"]
                s_mid_arr = tr["s_mid_by_t"]
                v_cap = float(u["max_speed_kmh"])
                immobile_ticks = 0

                for t_idx, t_min in enumerate(T_STEPS):
                    coords, state = _eval_serial_vehicles_2d(u, tr, ax, t_idx, t_min)
                    if not coords:
                        continue
                    s_cur = float(s_mid_arr[t_idx])
                    dism_s = tr.get("dismount_s_km")
                    is_dism_hold = (dism_s is not None and float(s_head_arr[t_idx]) >= float(dism_s))
                    if state in ("PAA_DEPLOYED", "CAR_COIL", "BP_HULL_DOWN", "WADI_HIDE", "ATK_POS") or is_dism_hold:
                        v_kmh = 0.0
                        immobile_ticks += 1
                        if immobile_ticks > 12:
                            continue
                    elif t_idx > 0 and s_mid_arr[t_idx - 1] >= 0:
                        ds_mid = max(0.0, s_cur - float(s_mid_arr[t_idx - 1]))
                        ds_head = max(0.0, float(s_head_arr[t_idx]) - float(s_head_arr[t_idx - 1]))
                        v_kmh = min(v_cap, (ds_mid / (DT_MIN / 60.0)))
                        if ds_head < 0.02 and ds_mid < 0.02:
                            immobile_ticks += 1
                            # Cap post-arrival parked idle ticks at 24 min so real defile bottlenecks lead the heatmap
                            if immobile_ticks > 12:
                                continue
                        else:
                            immobile_ticks = 0
                    else:
                        v_kmh = min(v_cap, 22.0)

                    for vx, vy in coords:
                        if not (XMIN <= vx < XMAX and YMIN <= vy < YMAX):
                            continue
                        ix = min(nx_cell - 1, max(0, int((vx - XMIN) // DWELL_CELL_M)))
                        iy = min(ny_cell - 1, max(0, int((vy - YMIN) // DWELL_CELL_M)))
                        key = (ix, iy)
                        cell_vm[key] += float(DT_MIN)
                        cell_vsum[key] += float(DT_MIN) * v_kmh

            rows: list[list[float]] = []
            for (ix, iy), vm in cell_vm.items():
                if vm < DWELL_MIN_VEH_MIN:
                    continue
                cx = round(XMIN + (ix + 0.5) * DWELL_CELL_M, 0)
                cy = round(YMIN + (iy + 0.5) * DWELL_CELL_M, 0)
                avg_kmh = round(cell_vsum[(ix, iy)] / vm, 1)
                rows.append([int(cx), int(cy), int(round(vm)), avg_kmh])

            rows.sort(key=lambda r: r[2], reverse=True)
            heatmaps[sc_id][sp_key] = rows[:DWELL_MAX_HOTSPOTS]

    return heatmaps


def _downsample_polyline(timed_path: list[list[float]], stride: int = 2) -> list[list[float]]:
    if not timed_path:
        return []
    pts = [[round(float(p[0]), 0), round(float(p[1]), 0)] for p in timed_path[::stride]]
    last = [round(float(timed_path[-1][0]), 0), round(float(timed_path[-1][1]), 0)]
    if not pts or pts[-1] != last:
        pts.append(last)
    return pts


def _build_s3_handoff_overlay() -> dict[str, Any]:
    with ROUTE_SWEEP_PATH.open() as f:
        sweep = json.load(f)

    tais = [
        {
            "id": "TAI-1",
            "name": "TAI-1 Alpha / Bravo / Barium Saddles",
            "center_xy": [554451.0, 3919539.0],
            "mgrs": utm11n_to_mgrs(554451.0, 3919539.0),
            "radius_m": 1350.0,
            "gate_ids": ["GATE_ALPHA", "GATE_BRAVO", "GATE_BARIUM"],
            "linked_dp": "DP-1",
            "trigger_cue": "Lead 1st-echelon serial enters Alpha (372 m), Bravo (144 m), or Barium (204 m) northern saddle throat.",
            "role_generic_effect": "Scatterable obstacle (FASCAM) or interdiction fires at Barium/Bravo saddle exit; induces 40-minute breaching jam upstream.",
        },
        {
            "id": "TAI-2",
            "name": "TAI-2 K6 Granite / K-Bar Cut",
            "center_xy": [547202.0, 3918298.0],
            "mgrs": utm11n_to_mgrs(547202.0, 3918298.0),
            "radius_m": 1200.0,
            "gate_ids": ["GATE_KBAR", "GATE_GRANITE"],
            "linked_dp": "DP-2",
            "trigger_cue": "1st-echelon main body compresses into K-Bar Cut (120 m) and K6 Granite Exit (220 m).",
            "role_generic_effect": "High-payoff defile interdiction (FASCAM + 155 mm DPICM); holds armored serials stationary inside accordion.",
        },
        {
            "id": "TAI-3",
            "name": "TAI-3 Barasu Exit",
            "center_xy": [559400.0, 3916740.0],
            "mgrs": utm11n_to_mgrs(559400.0, 3916740.0),
            "radius_m": 1600.0,
            "gate_ids": ["GATE_BARASU"],
            "linked_dp": "DP-3",
            "trigger_cue": "24th Tank BTG 2nd echelon departs Barasu staging basin.",
            "role_generic_effect": "Deep shaping fires to delay 2nd-echelon tank wedges and suppress Barasu South SP artillery PAA.",
        },
        {
            "id": "TAI-4",
            "name": "TAI-4 K4 Whale Gap",
            "center_xy": [547142.0, 3898822.0],
            "mgrs": utm11n_to_mgrs(547142.0, 3898822.0),
            "radius_m": 1200.0,
            "gate_ids": ["GATE_WHALE"],
            "linked_dp": "DP-4",
            "trigger_cue": "Southern march force channels into K4 Whale Gap (453 m floor / 174 m South defilade cut).",
            "role_generic_effect": "Defile obstacle + indirect fires at Whale Gap throat; blunts 214th Tank CAR exploitation.",
        },
    ]

    # Pull actual winning ECOA 1 (John Wayne >25 deg Saddle & K8 CHOD >25 deg Crags) + ECOA 2 (K4 Whale >18 deg Shoulder)
    target_seams = [
        ("ecoa_1_central", "E1_R1_WINNER", "ECOA1", "PRIMARY", ">25 deg Red No-Go", "#22d3ee"),
        ("ecoa_1_central", "E1_R2_K8_NORTH", "ECOA1", "ALTERNATE", ">25 deg Red No-Go", "#38bdf8"),
        ("ecoa_2_whale", "E2_R1_WINNER", "ECOA2", "PRIMARY", ">18 deg Wheeled APC No-Go", "#34d399"),
    ]
    seams: list[dict[str, Any]] = []
    for ecoa_key, route_id, ecoa_tag, rank, ceiling_lbl, color in target_seams:
        matches = [r for r in sweep[ecoa_key]["routes"] if r["route_id"] == route_id]
        if not matches:
            raise KeyError(f"Expected route {route_id} in {ecoa_key}")
        rt = matches[0]
        tx, ty = float(rt["terminus_xy"][0]), float(rt["terminus_xy"][1])
        seams.append(
            {
                "id": route_id,
                "ecoa": ecoa_tag,
                "rank": rank,
                "name": _clean_text(rt["name"]),
                "slope_ceiling_label": ceiling_lbl,
                "color": color,
                "keyhole_xy": [round(tx, 1), round(ty, 1)],
                "keyhole_mgrs": utm11n_to_mgrs(tx, ty),
                "length_km": round(float(rt["length_km"]), 2),
                "transit_min": round(float(rt["blue_transit_min"]), 1),
                "max_slope_deg": round(float(rt["max_slope_deg"]), 1),
                "df_exposure_pct": round(float(rt["df_exposure_pct"]), 1),
                "red_impassable_at_objective": bool(rt.get("red_impassable_at_objective", True)),
                "polyline_xy": _downsample_polyline(rt["timed_path"], stride=2),
                "note": _clean_text(rt.get("modeling_note", "")),
            }
        )

    return {
        "role_generic_disclaimer": "S3 Handoff Cue Layer (OFF by default): Role-generic terrain seams, DPs, and TAIs only; no friendly unit assignments.",
        "tais": tais,
        "isv_keyhole_seams": seams,
    }


def _build_sandbox_physics() -> dict[str, Any]:
    # Exact CMBS C2 P_share & reaction delta when OPFOR EW/C2 is intact vs degraded/killed
    c2_intact = evaluate_opfor_c2_propagation(
        separation_m=2500.0, hops=2, los_to_hq=False, opfor_jam_tier=0, radio_intact=True
    )
    c2_degraded = evaluate_opfor_c2_propagation(
        separation_m=2500.0, hops=2, los_to_hq=False, opfor_jam_tier=1, radio_intact=True
    )
    c2_severe = evaluate_opfor_c2_propagation(
        separation_m=2500.0, hops=2, los_to_hq=False, opfor_jam_tier=2, radio_intact=True
    )
    rea_alive = compute_rea_reaction_parameters(ew_alive=True, toc_alive=True)
    rea_ew_dead = compute_rea_reaction_parameters(ew_alive=False, toc_alive=True)
    ew_t2 = evaluate_ew_environment(2, n_ticks=30)
    ew_t0 = evaluate_ew_environment(0, n_ticks=30)

    return {
        "breach_delay_min": 40,
        "duration_min": 240,
        "dpicm_attrition_pct": 18,
        "ew_kill_c2_drag_factor": 0.86,
        "fascam_default_radius_m": 900.0,
        "op_viewshed_max_range_m": 8000.0,
        "op_observer_height_m": 2.5,
        "op_target_height_m": 2.5,
        "cmbs_c2_p_share": {
            "opfor_ew_intact_p_share": c2_intact.p_share,
            "opfor_ew_degraded_t1_p_share": c2_degraded.p_share,
            "opfor_ew_degraded_t2_p_share": c2_severe.p_share,
            "p_share_delta_t0_to_t1": round(c2_intact.p_share - c2_degraded.p_share, 3),
            "red_c2_delay_ew_alive_min": rea_alive.red_c2_delay_min,
            "red_c2_delay_ew_killed_min": rea_ew_dead.red_c2_delay_min,
            "red_c2_delay_delta_min": round(rea_ew_dead.red_c2_delay_min - rea_alive.red_c2_delay_min, 1),
            "blue_ew_relief": {
                "atak_pct_tier2_to_tier0": [
                    int(round(ew_t2.blue_handheld_atak_reliability * 100)),
                    int(round(ew_t0.blue_handheld_atak_reliability * 100)),
                ],
                "fbcb2_pct_tier2_to_tier0": [
                    int(round(ew_t2.blue_vehicle_fbcb2_reliability * 100)),
                    int(round(ew_t0.blue_vehicle_fbcb2_reliability * 100)),
                ],
                "excalibur_locked_tier2_to_tier0": [ew_t2.excalibur_gps_locked, ew_t0.excalibur_gps_locked],
                "arty_cep_m_tier2_to_tier0": [ew_t2.arty_cep_m, ew_t0.arty_cep_m],
            },
            "summary": (
                f"Neutralizing 21st EW (S20) collapses OPFOR 2-hop C2 P_share from {c2_intact.p_share:.2f} "
                f"to {c2_degraded.p_share:.2f} (delta -{c2_intact.p_share - c2_degraded.p_share:.2f}), "
                f"stretching Red reaction lag from {rea_alive.red_c2_delay_min:.1f} to {rea_ew_dead.red_c2_delay_min:.1f} min "
                f"(0.86x march tempo drag) while restoring Blue ATAK 0%->100%, FBCB2 40%->100%, and Excalibur precision fires."
            ),
        },
        "fascam_presets": [
            {"id": "GATE_BARIUM", "label": "Barium Saddle 204m (TAI-1S)", "xy": [554451.0, 3919539.0], "mgrs": utm11n_to_mgrs(554451.0, 3919539.0)},
            {"id": "GATE_BRAVO", "label": "Bravo Pass 144m (TAI-1C)", "xy": [553618.0, 3920413.0], "mgrs": utm11n_to_mgrs(553618.0, 3920413.0)},
            {"id": "GATE_ALPHA", "label": "Alpha Pass 372m (TAI-1N)", "xy": [552598.0, 3921812.0], "mgrs": utm11n_to_mgrs(552598.0, 3921812.0)},
            {"id": "GATE_KBAR", "label": "K-Bar Cut 120m (TAI-2E)", "xy": [550915.0, 3918856.0], "mgrs": utm11n_to_mgrs(550915.0, 3918856.0)},
            {"id": "GATE_GRANITE", "label": "K6 Granite Exit 220m (TAI-2W)", "xy": [547202.0, 3918298.0], "mgrs": utm11n_to_mgrs(547202.0, 3918298.0)},
            {"id": "GATE_WHALE", "label": "K4 Whale Gap (TAI-4)", "xy": [547142.0, 3898822.0], "mgrs": utm11n_to_mgrs(547142.0, 3898822.0)},
            {"id": "GATE_BARASU", "label": "Barasu Basin Exit (TAI-3)", "xy": [559400.0, 3916740.0], "mgrs": utm11n_to_mgrs(559400.0, 3916740.0)},
        ],
        "op_presets": [
            {"id": "OP_K8_CHOD", "label": "K8 CHOD Hill OP", "xy": [540450.0, 3912150.0], "mgrs": utm11n_to_mgrs(540450.0, 3912150.0)},
            {"id": "OP_JOHN_WAYNE", "label": "John Wayne >25 deg Saddle", "xy": [541650.0, 3906950.0], "mgrs": utm11n_to_mgrs(541650.0, 3906950.0)},
            {"id": "OP_CRASH_HILL", "label": "Crash Hill OP", "xy": [537100.0, 3907050.0], "mgrs": utm11n_to_mgrs(537100.0, 3907050.0)},
            {"id": "OP_WHALE_SHOULDER", "label": "K4 Whale >18 deg Shoulder", "xy": [542650.0, 3898350.0], "mgrs": utm11n_to_mgrs(542650.0, 3898350.0)},
        ],
    }


def _audit_no_leaks(obj: Any, path: str = "root") -> list[str]:
    issues: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            issues.extend(_audit_no_leaks(v, f"{path}.{k}"))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            issues.extend(_audit_no_leaks(v, f"{path}[{i}]"))
    elif isinstance(obj, str):
        m = LEAK_AUDIT_RE.findall(obj)
        if m:
            issues.append(f"{path}: matched {m} in {obj!r}")
    return issues


def build_pack() -> dict[str, Any]:
    db_sha_before = _file_sha256(DB_PATH)
    if db_sha_before != EXPECTED_DB_SHA256:
        raise RuntimeError(f"DB SHA-256 mismatch before build: {db_sha_before}")

    with MARCH_TEMPLATE_PATH.open() as f:
        nm = json.load(f)

    dem20, slope20 = _load_stitched_extended_dem_20m()
    conn = _open_db_ro()
    try:
        nais = _build_nais(conn)
        btg_variants = _build_btg_variants(conn)
    finally:
        conn.close()

    decision_points = _build_decision_points()
    uas_orbits = _build_uas_orbits()
    ew_ada_bubbles = _build_ew_ada_bubbles()
    fires_specs = _build_fires_specs(dem20, slope20, nm)
    dwell_heatmaps = _build_dwell_heatmaps(nm)
    s3_handoff_overlay = _build_s3_handoff_overlay()
    sandbox_physics = _build_sandbox_physics()
    northern_entry_doors = nm.get("northern_entry_doors", [])
    reconsolidation_bowls = nm.get("reconsolidation_bowls", [])
    red_paas = nm.get("red_paas", [])
    red_enemy_nais = nm.get("red_enemy_nais", [])
    c2_sensor_network_meta = nm.get("c2_sensor_network_meta", {})

    pack: dict[str, Any] = {
        "meta": {
            "version": "v22_1_intel_12sc_synced_fa",
            "title": "OPFOR Northern Approach March — S2 Intel, C2/IFC/Radar Proximity, Accordion & Wargame Pack",
            "bounds": [XMIN, YMIN, XMAX, YMAX],
            "nai_query_bounds": list(NAI_BOUNDS),
            "db_sha256": db_sha_before,
            "s2_lane_purity": "Option 1 strict S2 enemy-and-terrain lane; zero named friendly battalions; role-generic S3 handoff cues only.",
            "recon_baseline_assumption": c2_sensor_network_meta.get("recon_baseline_assumption", {}),
            "platoon_bp_audit": nm.get("meta", {}).get("platoon_bp_audit", {}),
            "dwell_heatmap_meta": {
                "cell_size_m": DWELL_CELL_M,
                "min_veh_min": DWELL_MIN_VEH_MIN,
                "max_hotspots_per_slice": DWELL_MAX_HOTSPOTS,
                "tuple_format": "[x, y, veh_min, avg_kmh]",
            },
            "counts": {
                "nais": len(nais),
                "decision_nais": sum(1 for n in nais if n["is_decision_nai"]),
                "decision_points": len(decision_points),
                "uas_orbits": len(uas_orbits),
                "ew_ada_bubbles": len(ew_ada_bubbles),
                "fires_specs": len(fires_specs),
                "btg_variants": len(btg_variants),
                "dwell_slices": sum(len(v) for v in dwell_heatmaps.values()),
                "tais": len(s3_handoff_overlay["tais"]),
                "isv_keyhole_seams": len(s3_handoff_overlay["isv_keyhole_seams"]),
                "northern_entry_doors": len(northern_entry_doors),
                "reconsolidation_bowls": len(reconsolidation_bowls),
                "red_paas": len(red_paas),
                "red_enemy_nais": len(red_enemy_nais),
                "blue_sentinel_benches": len(c2_sensor_network_meta.get("blue_sentinel_benches", [])),
                "blue_flot_presets": len(c2_sensor_network_meta.get("blue_flot_presets", [])),
            },
        },
        "nais": nais,
        "decision_points": decision_points,
        "uas_orbits": uas_orbits,
        "ew_ada_bubbles": ew_ada_bubbles,
        "fires_specs": fires_specs,
        "btg_variants": btg_variants,
        "dwell_heatmaps": dwell_heatmaps,
        "s3_handoff_overlay": s3_handoff_overlay,
        "sandbox_physics": sandbox_physics,
        "northern_entry_doors": northern_entry_doors,
        "reconsolidation_bowls": reconsolidation_bowls,
        "red_paas": red_paas,
        "red_enemy_nais": red_enemy_nais,
        "c2_sensor_network_meta": c2_sensor_network_meta,
    }

    leaks = _audit_no_leaks(pack)
    if leaks:
        raise RuntimeError("S2-lane purity audit FAILED:\n  " + "\n  ".join(leaks[:20]))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(pack, separators=(",", ":"), allow_nan=False)
    OUT_PACK_PATH.write_text(raw, encoding="utf-8")

    size_bytes = OUT_PACK_PATH.stat().st_size
    if size_bytes > 2_600_000:
        raise RuntimeError(f"Output pack exceeds 2.6 MB budget (24 scenarios): {size_bytes:,} bytes")

    db_sha_after = _file_sha256(DB_PATH)
    if db_sha_after != EXPECTED_DB_SHA256:
        raise RuntimeError(f"DB SHA-256 changed during build: {db_sha_after}")

    print(f"Wrote {OUT_PACK_PATH} ({size_bytes / 1024.0:.1f} KB, 0 leaks, DB SHA-256 intact)")
    print("Counts:", json.dumps(pack["meta"]["counts"]))
    for sc_id, sp_map in dwell_heatmaps.items():
        for sp_k, pts in sp_map.items():
            top_vm = pts[0][2] if pts else 0
            print(f"  dwell[{sc_id}][{sp_k}]: {len(pts)} hotspots, max_veh_min={top_vm}")
    return pack


if __name__ == "__main__":
    build_pack()
