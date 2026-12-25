#!/usr/bin/env python3
"""Generate ultra-crisp 250-DPI BIG-FONT dedicated v13 PNG plates for Catalog Act 0 (P07-P14).

Self-contained generator (zero dependency on ``scripts/render_northern_march_pdf.py``) reading
``out/wargame_reports/northern_march_event_template.json`` and
``out/wargame_reports/_northern_march_baseplate.png`` to output:

  1. ``_plate_p07_northern_march_v13.png`` (1983 x 2261 px @ 250 DPI — P07 v13 overview + C2/radar net)
  2. ``_plate_column_rulers_large.png``    (2900 x 940 px @ 250 DPI — P08 sandwiched OOM rulers)
  3. ``_plate_gate_accordion_v13.png``     (2900 x 1060 px @ 250 DPI — Horizontal Gate-by-Gate Accordion)
  4. ``_plate_dual_marey_fullpage.png``    (2900 x 1320 px @ 250 DPI — P09 full-page dual Marey)
  5. ``_plate_5doors_bowls.png``           (1983 x 2261 px @ 250 DPI — P10 5 Doors/Bowls/PAAs/E-NAIs)
  6. ``_plate_tpl_t0_full.png``            (1750 x 1980 px @ 250 DPI — P11 full-page T+0 pure map)
  7. ``_plate_tpl_t1_full.png``            (1750 x 1980 px @ 250 DPI — P12 full-page T+1 pure map)
  8. ``_plate_tpl_t2_full.png``            (1750 x 1980 px @ 250 DPI — P13 full-page T+2 pure map)
  9. ``_plate_tpl_t3_full.png``            (1750 x 1980 px @ 250 DPI — P14 full-page T+3/+4 pure map)

Hard guardrails:
  - Exact 1:1 metric aspect ratio on every map baseplate (zero stretching/distortion).
  - Big, crisp, TOC-readable typography (9-12.5 pt on dedicated full-page plates, zero overlaps).
  - Option 1 S2-lane purity: zero named friendly BNs, zero raw compiler/enum IDs.
  - Strictly read-only on DB, legacy PDFs, and prior v1/v2 route outputs.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

WARGAME_DIR = ROOT / "out" / "wargame_reports"
DEFAULT_JSON = WARGAME_DIR / "northern_march_event_template.json"
DEFAULT_BASEPLATE = WARGAME_DIR / "_northern_march_baseplate.png"
DB_PATH = ROOT / "db" / "ntc_ipb_foundation.sqlite"
EXPECTED_DB_SHA256 = "8ff99cc32dc4fa87c9aa05f94bab34720b32d91f1b90501525b48a613975617a"

# Harmonized 81st MBCT IPB Publication Suite Palette (self-contained)
C_NAVY = colors.HexColor("#0F172A")
C_SLATE_DARK = colors.HexColor("#1E293B")
C_SLATE = colors.HexColor("#334155")
C_SLATE_MID = colors.HexColor("#475569")
C_SLATE_MUTED = colors.HexColor("#64748B")
C_BORDER = colors.HexColor("#CBD5E1")
C_BORDER_LIGHT = colors.HexColor("#E2E8F0")
C_BG_STRIPE = colors.HexColor("#F1F5F9")
C_BG_ROSE = colors.HexColor("#FEF2F2")
C_BG_AMBER = colors.HexColor("#FFFBEB")
C_BG_BLUE = colors.HexColor("#EFF6FF")
C_BG_INDIGO = colors.HexColor("#EEF2FF")
C_BG_EMERALD = colors.HexColor("#ECFDF5")
C_BG_CYAN = colors.HexColor("#ECFEFF")
C_BG_PURPLE = colors.HexColor("#FAF5FF")

C_RED = colors.HexColor("#DC2626")
C_RED_DARK = colors.HexColor("#991B1B")
C_ORANGE = colors.HexColor("#EA580C")
C_AMBER = colors.HexColor("#D97706")
C_GOLD = colors.HexColor("#F59E0B")
C_INDIGO = colors.HexColor("#4F46E5")
C_PURPLE = colors.HexColor("#7C3AED")
C_PURPLE_DARK = colors.HexColor("#581C87")
C_TEAL = colors.HexColor("#0D9488")
C_CYAN = colors.HexColor("#0891B2")
C_EMERALD = colors.HexColor("#059669")
C_EMERALD_DARK = colors.HexColor("#065F46")
C_BLUE = colors.HexColor("#1D4ED8")
C_WHITE = colors.white
C_MAGENTA = colors.HexColor("#C026D3")
C_MAGENTA_DARK = colors.HexColor("#86198F")
C_SKY = colors.HexColor("#0284C7")
C_C2_CRIMSON = colors.HexColor("#BE123C")
C_RADAR_GOLD = colors.HexColor("#B45309")

ECHELON_PALETTE: dict[str, str] = {
    "2ND_REC": "#0D9488",
    "21_REC": "#0F766E",
    "211": "#DC2626",
    "21_ENG": "#B91C1C",
    "212": "#EA580C",
    "21_FA": "#D97706",
    "21_AD": "#CA8A04",
    "21_EW": "#A16207",
    "213": "#E11D48",
    "214": "#7C3AED",
    "241": "#1D4ED8",
    "242": "#2563EB",
    "243": "#1E40AF",
    "24_MECH": "#4338CA",
    "24_FA": "#6D28D9",
    "24_AD": "#5B21B6",
    "24_TK": "#1D4ED8",
}

FORBIDDEN_FRIENDLY_BN_RE = re.compile(r"\b(1-204|1-161|3-161|1-82|2-146)\b", re.IGNORECASE)
FORBIDDEN_RAW_ID_RE = re.compile(
    r"\b(NTC_ECOA1|NTC_ECOA2|OPORD_ECOA1|OPORD_ECOA2|"
    r"NTC_AXIS_[A-Z0-9_]+|OPORD_AXIS_[A-Z0-9_]+|"
    r"AXIS_ALPHA_CENTRAL|AXIS_BRAVO_HINGE|AXIS_BRAVO_WHALE|AXIS_RECON_WADI|"
    r"AXIS_RECON_WEST|AXIS_RECON_CENTER|AXIS_RECON_SOUTH|AXIS_BARIUM_WADI|AXIS_WHALE_SOUTH|AXIS_ALVORD_FLANK|"
    r"AXIS_ALPHA|AXIS_BRAVO|AXIS_RECON|"
    r"MANEUVER_LEAD|MANEUVER_MAIN|CAR_WEDGE|RECON_SCREEN|ARTY_PAA|AD_EW_HIDE|ENGR_AT|"
    r"PAA_DEPLOYED|PRE_BATTLE|CAR_COIL|OP_MASKED|CRP_LEFT|CRP_RIGHT|SEC_OVERWATCH|TUAS_CSOP|"
    r"BP_HULL_DOWN|WADI_HIDE|DEFILE_JAM|PAA_SET|"
    r"BDE_FWD_CP|BDE_MAIN_TOC_IFC|ORLAN_GCS_LEER3|ZOOPARK_1M_CBR|SNOW_DRIFT_TAR|DOG_EAR_AD_C2|CREDO_M1_OPS|"
    r"BLUE_SENTINEL_BENCHES|BLUE_FLOT_PRESETS|"
    r"TAA_NORTH|AA_EAST_SHOULDER|SHTORA_IR_AEROSOL|OPTICAL_HC|"
    r"OP_CHOD_SHOULDER|OP_CRASH_SPUR|OP_JOHN_WAYNE|OP_TIEFORT_N|OP_WHALE_N_RIM|OP_TIEFORT_S_SKIRT|OP_WHALE_W_SHOULDER|"
    r"BN_211|BN_212|BN_213|BN_214|BN_241|BN_242|BN_243|BTG_21|BTG_24|DET_21|CO_21|"
    r"W1_1_204|EW_TIER|DAT_00a9|FUN_0076|NTC_BOX_REALITY|SCENARIO_OPORD)\b"
)

EXTRA_RAW_ID_RE = re.compile(
    r"\b(DOOR_1_WINGATE|DOOR_2_TAA_NORTH|DOOR_3_AVAWATZ|DOOR_4_RED_PASS|DOOR_5_GOLDSTONE|"
    r"BOWL_SILURIAN_EDGE|BOWL_LEACH_LAKE|BOWL_BARASU|BOWL_IRON_SIBERIA|"
    r"PAA_1|PAA_2|PAA_3|PAA_4|PAA_5|PAA_6|"
    r"ENAI_1|ENAI_2|ENAI_3|ENAI_4|ENAI_5|ENAI_6|ENAI_7|ENAI_8|ENAI_9|ENAI_10|UNIQUE_BYPASS|"
    r"BAND_PL_PENELOPE|BAND_ALPHA_BRAVO|BAND_BARASU|BAND_GRANITE|BAND_SIBERIA|BAND_RAZISH|"
    r"BN_2_REC|CO_21_REC|CO_21_EN_AT|BN_21_FA_ZOOPARK|SA17_SNOW_DRIFT|DOG_EAR_SHORAD|"
    r"SA17_BUK_S19P1|SA18_MANPADS_S19P2|SA19_SHORAD_S19P3|"
    r"CREDO_M1_OP_1|CREDO_M1_OP_2|CREDO_M1_OP_3|CREDO_M1_OP_4|CREDO_M1_OP_5|CREDO_M1_OP_6|"
    r"BLUE_SENTINEL_PIONEER|BLUE_SENTINEL_LANGFORD|FLOT_RUBA_LANGFORD|BN_24_MECH|BN_24_SPT)\b"
)

DPI_OUT = 250
PT_PER_INCH = 72.0

# Exact v14 pixel dimensions converted to native ReportLab points @ 250 DPI:
# Full-width Page 12 Rulers (15.6 x 4.6 in -> 1.00x print scale):
RULERS_W_PT = 3900.0 * PT_PER_INCH / DPI_OUT      # 1123.20 pt -> 3900 px exact
RULERS_H_PT = 1150.0 * PT_PER_INCH / DPI_OUT      # 331.20 pt -> 1150 px exact

# Full-page Page 13 Gate Accordion Strip (15.8 x 6.4 in -> 1.00x print scale):
ACCORDION_W_PT = 3950.0 * PT_PER_INCH / DPI_OUT   # 1137.60 pt -> 3950 px exact
ACCORDION_H_PT = 1600.0 * PT_PER_INCH / DPI_OUT   # 460.80 pt -> 1600 px exact

MAREY_W_PT = 2900.0 * PT_PER_INCH / DPI_OUT       # 835.20 pt -> 2900 px exact
MAREY_H_PT = 1320.0 * PT_PER_INCH / DPI_OUT       # 380.16 pt -> 1320 px exact

HOURLY_FULL_W_PT = 1750.0 * PT_PER_INCH / DPI_OUT  # 504.00 pt -> 1750 px exact
HOURLY_FULL_H_PT = 1980.0 * PT_PER_INCH / DPI_OUT  # 570.24 pt -> 1980 px exact

DOORS_W_PT = 571.0  # -> 1983 px @ 250 DPI (also exact P07/P11 map panel width)
DOORS_H_PT = 651.0  # -> 2261 px @ 250 DPI (also exact P07/P11 map panel height)

# v14 Catalog target printed widths (inches) on 11x17 sheets for exact effective-pt audit:
PLATE_PRINT_SLOTS_IN: dict[str, tuple[float, float]] = {
    "_plate_p07_northern_march_v13.png": (7.58, 8.65),
    "_plate_column_rulers_large.png": (15.60, 4.60),
    "_plate_gate_accordion_v13.png": (15.80, 6.40),
    "_plate_dual_marey_fullpage.png": (15.26, 6.94),
    "_plate_5doors_bowls.png": (6.88, 7.83),
    "_plate_tpl_t0_full.png": (7.83, 8.85),
    "_plate_tpl_t1_full.png": (7.83, 8.85),
    "_plate_tpl_t2_full.png": (7.83, 8.85),
    "_plate_tpl_t3_full.png": (7.83, 8.85),
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sanitize_s2_text(text: str) -> str:
    """Convert any raw compiler/enum token into clean doctrinal S2 English."""
    replacements = [
        ("NTC_ECOA1", "NTC Shoulder AA (ECOA 1)"),
        ("NTC_ECOA2", "NTC Shoulder AA (ECOA 2)"),
        ("OPORD_ECOA1", "TAA NORTH (ECOA 1)"),
        ("OPORD_ECOA2", "TAA NORTH (ECOA 2)"),
        ("NTC_BOX_REALITY", "NTC Shoulder AA"),
        ("SCENARIO_OPORD", "TAA NORTH Approach"),
        ("TAA_NORTH", "TAA NORTH"),
        ("AA_EAST_SHOULDER", "NTC Shoulder AA"),
        ("AXIS_ALPHA_CENTRAL", "Central Granite Axis"),
        ("AXIS_BRAVO_HINGE", "Bravo-Siberia Hinge Axis"),
        ("AXIS_BRAVO_WHALE", "Whale Gap Axis"),
        ("AXIS_WHALE_SOUTH", "Whale South Corridor"),
        ("AXIS_ALVORD_FLANK", "Alvord South Bypass"),
        ("AXIS_BARIUM_WADI", "Barium / School Bus Wadi"),
        ("AXIS_RECON_WEST", "West Recon Fan"),
        ("AXIS_RECON_CENTER", "Center Recon Fan"),
        ("AXIS_RECON_SOUTH", "South Recon Fan"),
        ("AXIS_RECON_WADI", "Recon Wadi Screen"),
        ("MANEUVER_LEAD", "Battle Wedge"),
        ("MANEUVER_MAIN", "Pre-Battle 3-Co"),
        ("CAR_WEDGE", "CAR Coil / Wedge"),
        ("RECON_SCREEN", "4-Layer Screen"),
        ("ARTY_PAA", "Off-Axis PAA"),
        ("AD_EW_HIDE", "AD/EW Hide"),
        ("ENGR_AT", "Breach / AT"),
        ("PAA_DEPLOYED", "Off-Axis PAA"),
        ("PRE_BATTLE", "Pre-Battle 3-Co"),
        ("CAR_COIL", "CAR Coil"),
        ("DEFILE_JAM", "Defile Jam"),
        ("PAA_SET", "PAA Set"),
        ("BDE_FWD_CP", "BDE Fwd CP"),
        ("BDE_MAIN_TOC_IFC", "Main TOC/IFC"),
        ("ORLAN_GCS_LEER3", "Orlan/Leer-3 GCS"),
        ("ZOOPARK_1M_CBR", "Zoopark-1M CBR"),
        ("SNOW_DRIFT_TAR", "Snow Drift TAR"),
        ("DOG_EAR_AD_C2", "Dog Ear AD C2"),
        ("CREDO_M1_OPS", "Credo-M1 OP"),
        ("SHTORA_IR_AEROSOL", "Shtora IR"),
        ("OPTICAL_HC", "Optical HC"),
        ("BTG_21", "21st APC BTG"),
        ("BTG_24", "24th Tank BTG"),
    ]
    out = str(text)
    for k, v in replacements:
        out = out.replace(k, v)
    return out


def truncate_text(text: str, font_name: str, font_size: float, max_w: float) -> str:
    s = sanitize_s2_text(text).strip()
    if stringWidth(s, font_name, font_size) <= max_w:
        return s
    ell = "..."
    while len(s) > 1 and stringWidth(s + ell, font_name, font_size) > max_w:
        s = s[:-1]
    return s.rstrip() + ell


def fmt_h_time(t_min: float | None) -> str:
    if t_min is None:
        return "--"
    try:
        val = float(t_min)
        if not math.isfinite(val):
            return "--"
    except (TypeError, ValueError):
        return "--"
    sign = "-" if val < 0 else "+"
    aval = int(round(abs(val)))
    hh, mm = divmod(aval, 60)
    return f"H{sign}{hh}:{mm:02d}"


def safe_hex_color(hex_str: str | None, fallback: Any = C_RED) -> Any:
    if not hex_str:
        return fallback
    try:
        s = str(hex_str).strip()
        if not s.startswith("#"):
            s = "#" + s
        return colors.HexColor(s)
    except Exception:
        return fallback


def pick_unit_color(unit: dict[str, Any]) -> Any:
    if unit.get("color"):
        return safe_hex_color(unit["color"])
    key_text = f"{unit.get('bn_id', '')} {unit.get('bn_name', '')} {unit.get('name', '')}".upper()
    if "2ND REC" in key_text or "2REC" in key_text:
        return colors.HexColor(ECHELON_PALETTE["2ND_REC"])
    if "21" in key_text and "REC" in key_text:
        return colors.HexColor(ECHELON_PALETTE["21_REC"])
    if "211" in key_text:
        return colors.HexColor(ECHELON_PALETTE["211"])
    if "212" in key_text:
        return colors.HexColor(ECHELON_PALETTE["212"])
    if "213" in key_text:
        return colors.HexColor(ECHELON_PALETTE["213"])
    if "214" in key_text:
        return colors.HexColor(ECHELON_PALETTE["214"])
    if "241" in key_text or "242" in key_text or "243" in key_text or "24TH" in key_text or "24 " in key_text:
        if "MECH" in key_text or "BMP" in key_text:
            return colors.HexColor(ECHELON_PALETTE["24_MECH"])
        if "FA" in key_text or "ART" in key_text or "AD" in key_text or "ENG" in key_text:
            return colors.HexColor(ECHELON_PALETTE["24_FA"])
        return colors.HexColor(ECHELON_PALETTE["24_TK"])
    if "FA" in key_text or "HOW" in key_text or "MORT" in key_text:
        return colors.HexColor(ECHELON_PALETTE["21_FA"])
    if "AD" in key_text or "EW" in key_text or "UAS" in key_text:
        return colors.HexColor(ECHELON_PALETTE["21_AD"])
    if "ENG" in key_text or "AT" in key_text:
        return colors.HexColor(ECHELON_PALETTE["21_ENG"])
    return C_RED


def get_time_grid(data: dict[str, Any]) -> np.ndarray:
    meta = data.get("meta", {})
    if "t_mins" in meta and isinstance(meta["t_mins"], list) and len(meta["t_mins"]) > 1:
        return np.asarray(meta["t_mins"], dtype=float)
    tr = meta.get("t_min_range", [-120, 480])
    dt = float(meta.get("dt_min", 2.0))
    n = int(round((float(tr[1]) - float(tr[0])) / dt)) + 1
    return np.linspace(float(tr[0]), float(tr[1]), n)


def get_time_index(t_grid: np.ndarray, t_target: float) -> int:
    return int(np.argmin(np.abs(t_grid - t_target)))


def get_scenario_spacing(data: dict[str, Any], scenario_key: str, spacing_key: str = "standard") -> dict[str, Any]:
    sc = data.get("scenarios", {}).get(scenario_key, {})
    sp = sc.get("spacing", {})
    if spacing_key in sp:
        return sp[spacing_key]
    if sp:
        return next(iter(sp.values()))
    return sc


def get_col_stat_at(spacing_block: dict[str, Any], idx_t: int) -> dict[str, Any]:
    cs = spacing_block.get("column_stats_by_t", [])
    if isinstance(cs, list) and idx_t < len(cs):
        row = cs[idx_t]
        if isinstance(row, dict):
            return row
    return {}


def normalize_defile_gates(data: dict[str, Any]) -> list[dict[str, Any]]:
    raw = data.get("defile_gates", [])
    if isinstance(raw, dict):
        return [dict(v, id=k) for k, v in raw.items()]
    return [dict(g) for g in raw]


def extract_marey_ribbons(data: dict[str, Any], sc_key: str, spacing_key: str = "standard") -> list[dict[str, Any]]:
    sp = get_scenario_spacing(data, sc_key, spacing_key)
    raw = sp.get("marey_ribbons", [])
    ribbons: list[dict[str, Any]] = []
    if isinstance(raw, list) and raw:
        for item in raw:
            if isinstance(item, dict):
                ribbons.append({
                    "bn_id": str(item.get("bn_id", item.get("id", ""))),
                    "bn_name": sanitize_s2_text(item.get("bn_name", item.get("name", "Unit"))),
                    "role": sanitize_s2_text(item.get("role", "")),
                    "color": safe_hex_color(item.get("color")),
                    "pts_ts_head": item.get("pts_ts_head", []),
                    "pts_ts_tail": item.get("pts_ts_tail", []),
                })
    return ribbons


def normalize_axes(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw = data.get("axes", {})
    items = raw.items() if isinstance(raw, dict) else [(a.get("id", f"axis_{i}"), a) for i, a in enumerate(raw)]
    out: dict[str, dict[str, Any]] = {}
    for aid, aval in items:
        pts = np.asarray(aval.get("pts_sxy", aval.get("points", [])), dtype=float)
        if pts.ndim != 2 or pts.shape[0] < 2 or pts.shape[1] < 3:
            continue
        s_km = pts[:, 0]
        s_m = s_km * 1000.0
        x = pts[:, 1]
        y = pts[:, 2]
        w_m = pts[:, 3] if pts.shape[1] > 3 else np.full_like(s_km, 400.0)
        v_cap = pts[:, 4] if pts.shape[1] > 4 else np.full_like(s_km, 25.0)
        w_left = pts[:, 5] if pts.shape[1] > 5 else (w_m * 0.5)
        w_right = pts[:, 6] if pts.shape[1] > 6 else (w_m * 0.5)
        dx = np.gradient(x)
        dy = np.gradient(y)
        norm = np.hypot(dx, dy)
        norm = np.where(norm < 1e-6, 1.0, norm)
        tx = dx / norm
        ty = dy / norm
        nx = -ty
        ny = tx
        aid_s = str(aid)
        out[aid_s] = {
            "id": aid_s,
            "name": str(aval.get("name", aid_s)),
            "corridor_role": str(aval.get("corridor_role", "")),
            "s_km": s_km,
            "s_m": s_m,
            "length_m": float(s_m[-1]),
            "x": x,
            "y": y,
            "width_m": w_m,
            "speed_cap_kmh": v_cap,
            "w_left_m": w_left,
            "w_right_m": w_right,
            "tx": tx,
            "ty": ty,
            "nx": nx,
            "ny": ny,
            "s_max": float(s_km[-1]),
        }
    return out


def _convex_hull_2d(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    uniq = sorted(set((round(p[0], 2), round(p[1], 2)) for p in pts))
    if len(uniq) <= 2:
        return uniq

    def cross(o: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[tuple[float, float]] = []
    for p in uniq:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list[tuple[float, float]] = []
    for p in reversed(uniq):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _pad_polygon(hull: list[tuple[float, float]], pad_pt: float = 3.6) -> list[tuple[float, float]]:
    if len(hull) < 3:
        return hull
    cx = sum(p[0] for p in hull) / len(hull)
    cy = sum(p[1] for p in hull) / len(hull)
    out: list[tuple[float, float]] = []
    for px, py in hull:
        vx, vy = px - cx, py - cy
        d = math.hypot(vx, vy)
        out.append((px, py) if d < 1e-4 else (px + (vx / d) * pad_pt, py + (vy / d) * pad_pt))
    return out


def _organic_jitter(sid_num: int, k: int, salt: int) -> float:
    val = math.sin(sid_num * 12.9898 + k * 78.233 + salt * 37.719) * 43758.5453
    return (val - math.floor(val)) * 2.0 - 1.0


def _interp_track_s(arr_by_t: list[float], t_min_f: float, t_start: float = -120.0, dt: float = 2.0) -> float:
    n_steps = len(arr_by_t)
    if n_steps == 0:
        return -1.0
    idx_f = (t_min_f - t_start) / dt
    if idx_f <= 0.0:
        return float(arr_by_t[0])
    if idx_f >= n_steps - 1:
        return float(arr_by_t[-1])
    i0 = int(math.floor(idx_f))
    i1 = min(n_steps - 1, i0 + 1)
    v0, v1 = float(arr_by_t[i0]), float(arr_by_t[i1])
    if v0 < 0.0 and v1 < 0.0:
        return -1.0
    if v0 < 0.0:
        return v1
    if v1 < 0.0:
        return v0
    return v0 + (idx_f - i0) * (v1 - v0)


def _staircase_bound_time(t_min: float, cycle_min: float, bound_duty: float, phase_off: float) -> tuple[float, str]:
    if cycle_min <= 0.0 or bound_duty >= 0.999:
        return float(t_min), "DASH"
    u_cyc = (t_min / cycle_min) - phase_off
    k_cyc = math.floor(u_cyc)
    frac = u_cyc - k_cyc
    if frac < bound_duty:
        p = frac / bound_duty
        smooth = p * p * (3.0 - 2.0 * p)
        return (k_cyc + phase_off - 1.0 + smooth) * cycle_min, "BOUNDING"
    return (k_cyc + phase_off) * cycle_min, "OVERWATCH"


def compute_serial_2d_v13(
    unit: dict[str, Any],
    track: dict[str, Any],
    axis: dict[str, Any],
    idx_t: int,
    t_min: float,
    formula_spec: dict[str, Any],
    rea_spec: dict[str, Any],
    t_start: float = -120.0,
    dt_min: float = 2.0,
) -> dict[str, Any] | None:
    """Exact mirror of v12/v13 ``_eval_serial_vehicles_2d_detailed`` + BP/PAA/wadi-hide blend + dismounts."""
    s_heads = track.get("s_head_by_t", [])
    s_mids = track.get("s_mid_by_t", [])
    s_tails = track.get("s_tail_by_t", [])
    if idx_t >= len(s_heads) or s_heads[idx_t] is None:
        return None
    sh_now = float(s_heads[idx_t])
    if sh_now < 0.0:
        return None
    sm_now = float(s_mids[idx_t]) if (idx_t < len(s_mids) and s_mids[idx_t] is not None and float(s_mids[idx_t]) >= 0) else sh_now
    st_now = float(s_tails[idx_t]) if (idx_t < len(s_tails) and s_tails[idx_t] is not None and float(s_tails[idx_t]) >= 0) else sm_now

    cnt = max(1, int(unit.get("veh_count", 1)))
    frole = str(unit.get("formation_role", "MANEUVER_MAIN")).upper()
    lane_frac = float(unit.get("co_lane_frac", 0.0))
    co_spread = float(unit.get("co_spread_m", 240.0))
    pre_s = float(track.get("deploy_prebattle_s_km", 4.5))
    bat_s = float(track.get("deploy_battle_s_km", 22.0))
    dismount_s = track.get("dismount_s_km")
    dismount_adv_m = float(track.get("dismount_advance_m", 650.0))
    uid_str = str(unit.get("id", "S1"))
    sid_num = int(uid_str[1:]) if uid_str[1:].isdigit() else 1
    phase_seed = float(unit.get("phase_seed", 0.0))

    paa_xy = track.get("paa_center_xy")
    paa_rad = track.get("paa_radius_m")
    paa_peel_s = track.get("paa_peel_s_km")
    paa_dwell_end = track.get("paa_dwell_end_min")
    paa_bear_deg = float(track.get("paa_bearing_deg") or 270.0)
    inter_paa_xy = track.get("inter_paa_center_xy")
    inter_paa_rad = track.get("inter_paa_radius_m")
    inter_paa_peel_s = track.get("inter_paa_peel_s_km")
    inter_paa_dwell_end = track.get("inter_paa_dwell_end_min")
    inter_paa_bear_deg = float(track.get("inter_paa_bearing_deg") or 195.0)
    peeled_ops = track.get("peeled_ops") or []

    safe_frac = float(formula_spec.get("safe_width_frac", 0.78))
    defile_w = float(formula_spec.get("defile_width_m", 215.0))
    pinch_min = float(formula_spec.get("pinch_min_m", 195.0))
    pinch_span = float(formula_spec.get("pinch_span_m", 1000.0))
    wedge_sweep = float(formula_spec.get("wedge_sweep_ratio", 0.38))
    wing_pull = float(formula_spec.get("wing_abreast_pull_m", 1350.0))
    paa_blend_min = float(formula_spec.get("paa_blend_min", 8.0))
    car_release_min = float(formula_spec.get("car_release_blend_min", 12.0))
    min_veh_sep_m = float(formula_spec.get("min_veh_sep_m", 22.0))
    car_wedge_min_sep_m = float(formula_spec.get("car_wedge_min_sep_m", 38.0))

    postures = rea_spec.get("postures", {})
    adv_cfg = postures.get("ADVANCE", {"cycle_min": 5.0, "bound_duty": 0.22})
    aslt_cfg = postures.get("ASSAULT", {"cycle_min": 4.5, "bound_duty": 0.28})
    r_ghost = rea_spec.get("recon_4layer_ghost", {})
    op_blend_min = float(r_ghost.get("op_blend_min", 6.0))
    sec_trail_km = float(r_ghost.get("security_trail_km", 2.1))
    tuas_trail_km = float(r_ghost.get("tuas_csop_trail_km", 3.5))

    s_arr = axis["s_m"]
    length_m = axis["length_m"]
    xs_arr, ys_arr = axis["x"], axis["y"]
    wl_arr, wr_arr = axis["w_left_m"], axis["w_right_m"]

    def _corridor_frame(sk_m_in: float) -> tuple[float, float, float, float, float, float, float, float]:
        sk_c = max(0.0, min(length_m, sk_m_in))
        cx = float(np.interp(sk_c, s_arr, xs_arr))
        cy = float(np.interp(sk_c, s_arr, ys_arr))
        s_a = max(0.0, sk_c - 150.0)
        s_b = min(length_m, sk_c + 150.0)
        tx = float(np.interp(s_b, s_arr, xs_arr) - np.interp(s_a, s_arr, xs_arr))
        ty = float(np.interp(s_b, s_arr, ys_arr) - np.interp(s_a, s_arr, ys_arr))
        tn = math.hypot(tx, ty)
        if tn < 1e-3:
            tx, ty = 0.0, -1.0
        else:
            tx /= tn
            ty /= tn
        nx, ny = -ty, tx
        safeL = safe_frac * float(np.interp(sk_c, s_arr, wl_arr))
        safeR = safe_frac * float(np.interp(sk_c, s_arr, wr_arr))
        return cx, cy, tx, ty, nx, ny, safeL, safeR

    s_mid_m = sm_now * 1000.0
    wl_mid = float(np.interp(s_mid_m, s_arr, wl_arr))
    wr_mid = float(np.interp(s_mid_m, s_arr, wr_arr))
    safe_w_mid = safe_frac * (wl_mid + wr_mid)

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
        and float(t_min) <= float(inter_paa_dwell_end) + paa_blend_min
        and (paa_peel_s is None or sh_now < float(paa_peel_s) - 1.0)
    ):
        t_arr_i = track.get("inter_paa_arrive_min")
        if t_arr_i is None:
            t_arr_i = float(t_min)
        enter_i = min(1.0, max(0.0, (float(t_min) - float(t_arr_i)) / paa_blend_min))
        if float(t_min) <= float(inter_paa_dwell_end):
            u_blend = enter_i
        else:
            exit_i = min(1.0, (float(t_min) - float(inter_paa_dwell_end)) / paa_blend_min)
            u_blend = max(0.0, enter_i * (1.0 - exit_i))
        active_paa_xy = inter_paa_xy
        active_paa_rad = inter_paa_rad
        active_paa_bear = inter_paa_bear_deg
        if u_blend >= 0.45:
            state = "PAA_DEPLOYED"
    elif paa_xy is not None and paa_peel_s is not None and sh_now >= float(paa_peel_s):
        t_arr_paa = track.get("paa_arrive_min")
        if t_arr_paa is None:
            t_arr_paa = float(t_min)
        enter_b = min(1.0, max(0.0, (float(t_min) - float(t_arr_paa)) / paa_blend_min))
        if paa_dwell_end is not None:
            if float(t_min) <= float(paa_dwell_end):
                u_blend = enter_b
            else:
                exit_b = min(1.0, (float(t_min) - float(paa_dwell_end)) / car_release_min)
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
        elif safe_w_mid < defile_w:
            state = "DEFILE"
        elif is_dismounted or (sm_now >= bat_s and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE")):
            state = "BATTLE"
        elif sm_now >= pre_s:
            state = "PRE_BATTLE"
        else:
            state = "COLUMN"

    op_by_k: dict[int, tuple[dict[str, Any], int]] = {}
    for op in peeled_ops:
        for slot_i, vk in enumerate(op.get("veh_indices", [])):
            op_by_k[int(vk)] = (op, slot_i)

    br_rad = math.radians(90.0 - active_paa_bear)
    p_fx, p_fy = math.cos(br_rad), math.sin(br_rad)
    p_lx, p_ly = -p_fy, p_fx
    n_cols_paa = max(2, int(math.ceil(math.sqrt(cnt * 1.4))))
    n_rows_paa = max(1, int(math.ceil(cnt / n_cols_paa)))
    wing_order = int(track.get("co_wing_order", 0))

    y_mid_now = float(np.interp(s_mid_m, s_arr, ys_arr))
    in_security_zone = (
        str(unit.get("btg_id", "")) == "BTG_21_MECH_APC"
        and y_mid_now <= 3930500.0
        and state in ("COLUMN", "DEFILE")
        and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE", "ENGR_AT")
    )
    if frole == "RECON_SCREEN":
        plt_times = [
            _staircase_bound_time(float(t_min), float(adv_cfg["cycle_min"]), float(adv_cfg["bound_duty"]), (p * 0.25 + phase_seed) % 1.0)
            for p in range(4)
        ]
    elif in_security_zone:
        plt_times = [
            _staircase_bound_time(float(t_min), float(adv_cfg["cycle_min"]), float(adv_cfg["bound_duty"]), (p / 3.0 + phase_seed) % 1.0)
            for p in range(3)
        ]
    else:
        plt_times = [
            _staircase_bound_time(float(t_min), float(aslt_cfg["cycle_min"]), float(aslt_cfg["bound_duty"]), (p / 3.0 + phase_seed) % 1.0)
            for p in range(3)
        ]

    v_rows: list[list[Any]] = []
    s_out = np.zeros(cnt, dtype=float)

    for k in range(cnt):
        frac = 0.0 if cnt <= 1 else k / (cnt - 1)
        if frole == "RECON_SCREEN":
            if k < 3:
                plt_idx, subrole, layer_lag_km, flank_sign, flank_frac = 0, "CRP_LEFT", 0.0 + k * 0.22, +1.0, 0.78
            elif k < 6:
                plt_idx, subrole, layer_lag_km, flank_sign, flank_frac = 1, "CRP_RIGHT", 0.45 + (k - 3) * 0.22, -1.0, 0.78
            elif k < max(7, int(round(cnt * 0.78))):
                loc_i = k - 6
                plt_idx, subrole, layer_lag_km = 2, "SEC_OVERWATCH", sec_trail_km + loc_i * 0.21
                flank_sign, flank_frac = (+1.0 if (loc_i % 2 == 0) else -1.0), 0.62
            else:
                loc_i = k - max(7, int(round(cnt * 0.78)))
                plt_idx, subrole, layer_lag_km = 3, "TUAS_CSOP", tuas_trail_km + loc_i * 0.25
                flank_sign, flank_frac = (-1.0 if (loc_i % 2 == 0) else +1.0), 0.38

            t_eff, b_phase = plt_times[plt_idx]
            sh_eff = _interp_track_s(s_heads, t_eff, t_start, dt_min)
            if sh_eff < 0.0:
                sh_eff, b_phase = sh_now, "OVERWATCH"
            sk_km = max(0.08, sh_eff - layer_lag_km)
            cx, cy, tx, ty, nx, ny, safeL, safeR = _corridor_frame(sk_km * 1000.0)
            side_lim = safeL if flank_sign >= 0.0 else safeR
            jit_lat = _organic_jitter(sid_num, k, 1) * min(95.0, 0.16 * side_lim)
            jit_lon = _organic_jitter(sid_num, k, 2) * 55.0
            lat_m = max(-safeR, min(safeL, flank_sign * flank_frac * side_lim + jit_lat))
            vx = cx + lat_m * nx + jit_lon * tx
            vy = cy + lat_m * ny + jit_lon * ty
            veh_phase = "SUPPORT" if (subrole == "TUAS_CSOP" and b_phase == "OVERWATCH") else b_phase

            if k in op_by_k:
                op_spec, slot_i = op_by_k[k]
                arr_m = float(op_spec["arrive_min"])
                if float(t_min) >= arr_m:
                    op_b = min(1.0, (float(t_min) - arr_m) / op_blend_min)
                    ox = float(op_spec["xy"][0]) + (slot_i * 2 - 1) * 34.0
                    oy = float(op_spec["xy"][1]) + _organic_jitter(sid_num, k, 5) * 24.0
                    vx = (1.0 - op_b) * vx + op_b * ox
                    vy = (1.0 - op_b) * vy + op_b * oy
                    if op_b >= 0.45:
                        veh_phase = "OP_MASKED"

            s_out[k] = sk_km
            v_rows.append([vx, vy, plt_idx, veh_phase])
            continue

        is_hq = (cnt >= 5 and k == cnt - 1 and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE"))
        if is_hq:
            plt_idx = 1
        else:
            n_man = max(1, cnt - (1 if (cnt >= 5 and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE")) else 0))
            plt_idx = min(2, int((k * 3) // max(1, n_man)))

        use_assault_bound = (
            u_blend < 0.45
            and (state in ("PRE_BATTLE", "BATTLE") or in_security_zone)
            and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE", "ENGR_AT")
        )
        if use_assault_bound:
            t_eff, b_phase = plt_times[plt_idx]
            sh_e = _interp_track_s(s_heads, t_eff, t_start, dt_min)
            sm_e = _interp_track_s(s_mids, t_eff, t_start, dt_min)
            st_e = _interp_track_s(s_tails, t_eff, t_start, dt_min)
            if sh_e < 0.0 or sm_e < 0.0:
                sh_e, sm_e, st_e, b_phase = sh_now, sm_now, st_now, "OVERWATCH"
        else:
            sh_e, sm_e, st_e = sh_now, sm_now, st_now
            b_phase = "DEFILE" if state == "DEFILE" else ("PAA_DEPLOYED" if state == "PAA_DEPLOYED" else ("CAR_COIL" if state == "CAR_COIL" else "DASH"))

        sk_km = (sh_e + (sm_e - sh_e) * (frac * 2.0)) if frac <= 0.5 else (sm_e + (st_e - sm_e) * ((frac - 0.5) * 2.0))
        carrier_dismount_hold = False
        if dismount_s is not None and sk_km >= float(dismount_s) and u_blend < 0.45:
            sk_km = float(dismount_s) - plt_idx * 0.09 - (0.18 if is_hq else 0.0)
            carrier_dismount_hold = True

        sk_m = max(0.0, min(length_m, sk_km * 1000.0))
        wL0 = float(np.interp(sk_m, s_arr, wl_arr))
        wR0 = float(np.interp(sk_m, s_arr, wr_arr))
        safeW0 = safe_frac * (wL0 + wR0)
        pinch0 = min(1.0, max(0.0, (safeW0 - pinch_min) / pinch_span))
        if wing_order > 0 and sk_km >= pre_s and pinch0 > 0.25 and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE"):
            pull_m = wing_order * wing_pull * pinch0
            sk_m_cand = min(length_m - 150.0, sk_m + pull_m)
            if dismount_s is not None:
                sk_m_cand = min(sk_m_cand, float(dismount_s) * 1000.0)
            wL_c = float(np.interp(sk_m_cand, s_arr, wl_arr))
            wR_c = float(np.interp(sk_m_cand, s_arr, wr_arr))
            if safe_frac * (wL_c + wR_c) > 550.0:
                sk_m = sk_m_cand
                sk_km = sk_m / 1000.0

        cx, cy, tx, ty, nx, ny, safeL, safeR = _corridor_frame(sk_m)
        safeW = safeL + safeR
        pinch = min(1.0, max(0.0, (safeW - pinch_min) / pinch_span))

        if safeW < defile_w:
            lane_m = 0.0
            local_lat = (((k % 2) * 2 - 1) * 14.0) if (safeW > 140.0 and cnt > 3) else 0.0
            wedge_back = 0.0
            veh_phase = b_phase if (use_assault_bound and b_phase in ("BOUNDING", "OVERWATCH")) else "DEFILE"
        else:
            side_lim = safeL if lane_frac >= 0.0 else safeR
            slot_in_plt = k % 4
            j_lat = _organic_jitter(sid_num, k, 3) * 32.0 * pinch
            j_lon = _organic_jitter(sid_num, k, 4) * 28.0 * pinch
            plt_lat_off = plt_idx - 1.0
            if sk_km >= bat_s and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE"):
                lane_m = lane_frac * (0.82 if frole == "CAR_WEDGE" else 0.78) * side_lim * pinch
                half_co = min(co_spread * (0.76 if frole == "CAR_WEDGE" else 0.62), (0.34 if frole == "CAR_WEDGE" else 0.30) * safeW) * pinch
                veh_spread = ((slot_in_plt - 1.5) * (95.0 if frole == "CAR_WEDGE" else 58.0)) * pinch
                local_lat = (0.0 if is_hq else (plt_lat_off * half_co * 0.68 + veh_spread * (0.72 if frole == "CAR_WEDGE" else 0.55))) + j_lat
                wedge_back = (
                    (-240.0 if frole == "CAR_WEDGE" else -210.0)
                    if is_hq
                    else (-abs(local_lat) * wedge_sweep - slot_in_plt * (85.0 if frole == "CAR_WEDGE" else 55.0))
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
            veh_phase = "SUPPORT" if (carrier_dismount_hold and is_hq) else ("OVERWATCH" if carrier_dismount_hold else b_phase)

        lat_m = max(-safeR, min(safeL, lane_m + local_lat))
        x_corr = cx + lat_m * nx + wedge_back * tx
        y_corr = cy + lat_m * ny + wedge_back * ty

        if u_blend > 0.0 and active_paa_xy is not None and active_paa_rad is not None:
            prx = float(active_paa_rad[0]) if isinstance(active_paa_rad, (list, tuple)) else float(active_paa_rad)
            pry = float(active_paa_rad[1]) if (isinstance(active_paa_rad, (list, tuple)) and len(active_paa_rad) > 1) else prx * 0.72
            col_i = k % n_cols_paa
            row_i = k // n_cols_paa
            u_c = 0.0 if n_cols_paa <= 1 else (col_i / (n_cols_paa - 1) - 0.5) * 2.0
            u_r = 0.0 if n_rows_paa <= 1 else (row_i / (n_rows_paa - 1) - 0.5) * 2.0
            if frole == "CAR_WEDGE":
                co_q = (sid_num - 25) % 4
                q_lat = (-0.52 if co_q in (0, 2) else 0.52) * prx
                q_lon = (0.50 if co_q < 2 else -0.50) * pry
                ox = q_lat + u_c * prx * 0.34
                oy = q_lon + u_r * pry * 0.32
            else:
                ox = u_c * prx * 0.85
                oy = u_r * pry * 0.82
            x_paa = float(active_paa_xy[0]) + ox * p_lx + oy * p_fx
            y_paa = float(active_paa_xy[1]) + ox * p_ly + oy * p_fy
            vx = (1.0 - u_blend) * x_corr + u_blend * x_paa
            vy = (1.0 - u_blend) * y_corr + u_blend * y_paa
            if u_blend >= 0.45:
                veh_phase = "CAR_COIL" if state == "CAR_COIL" else "PAA_DEPLOYED"
        else:
            vx, vy = x_corr, y_corr

        s_out[k] = sk_km
        v_rows.append([vx, vy, plt_idx, veh_phase])

    # === ENDGAME MICRO-IV PLATOON BATTLE POSITION / OCCUPIED PAA / WADI HIDE BLEND ===
    bp_arr = track.get("bp_arrive_min")
    bp_vehs = track.get("bp_veh_xyaz")
    u_bp = 0.0
    if bp_arr is not None and bp_vehs and float(t_min) >= float(bp_arr):
        bp_blend = max(1.0, float(track.get("bp_blend_min") or 18.0))
        p_bp = min(1.0, max(0.0, (float(t_min) - float(bp_arr)) / bp_blend))
        u_bp = p_bp * p_bp * (3.0 - 2.0 * p_bp)
        bp_meta = track.get("bp_meta") or {}
        is_hide = bool(bp_meta.get("is_hide", False))
        settled_phase = "WADI_HIDE" if is_hide else ("PAA_DEPLOYED" if frole == "ARTY_PAA" else "BP_HULL_DOWN")
        bp_route = track.get("bp_route_xy")
        if bp_route and len(bp_route) >= 2 and u_bp < 1.0:
            seg_f = u_bp * (len(bp_route) - 1)
            si = min(len(bp_route) - 2, int(seg_f))
            sf = seg_f - si
            rx = float(bp_route[si][0]) + sf * (float(bp_route[si + 1][0]) - float(bp_route[si][0]))
            ry = float(bp_route[si][1]) + sf * (float(bp_route[si + 1][1]) - float(bp_route[si][1]))
            p0x = sum(v[0] for v in v_rows) / max(1, len(v_rows))
            p0y = sum(v[1] for v in v_rows) / max(1, len(v_rows))
            p1x, p1y = float(bp_route[-1][0]), float(bp_route[-1][1])
            squeeze = 1.0 - 0.85 * math.sin(math.pi * u_bp)
            drift_w = (1.0 - u_bp) ** 4
            drift_x = drift_w * (p0x - float(bp_route[0][0]))
            drift_y = drift_w * (p0y - float(bp_route[0][1]))
            for k, row in enumerate(v_rows):
                bx, by, _baz, bplt = bp_vehs[min(k, len(bp_vehs) - 1)]
                ox0, oy0 = (row[0] - p0x) * squeeze, (row[1] - p0y) * squeeze
                ox1, oy1 = (float(bx) - p1x) * squeeze, (float(by) - p1y) * squeeze
                row[0] = rx + drift_x + (1.0 - u_bp) * ox0 + u_bp * ox1
                row[1] = ry + drift_y + (1.0 - u_bp) * oy0 + u_bp * oy1
                if u_bp >= 0.70:
                    row[2] = int(bplt)
                    row[3] = settled_phase
        else:
            for k, row in enumerate(v_rows):
                bx, by, _baz, bplt = bp_vehs[min(k, len(bp_vehs) - 1)]
                row[0] = (1.0 - u_bp) * row[0] + u_bp * float(bx)
                row[1] = (1.0 - u_bp) * row[1] + u_bp * float(by)
                if u_bp >= 0.70:
                    row[2] = int(bplt)
                    row[3] = settled_phase
        if u_bp >= 0.70:
            state = settled_phase

    # === HARD >= 22m PAIRWISE VEHICLE SEPARATION FLOOR OUTSIDE NAMED <200m DEFILES ===
    if len(v_rows) >= 2 and state != "DEFILE":
        min_sep = car_wedge_min_sep_m if (frole == "CAR_WEDGE" and state in ("BATTLE", "PRE_BATTLE")) else min_veh_sep_m
        _, _, tx_m, ty_m, _, _, sL_m, sR_m = _corridor_frame(s_mid_m)
        narrow_valley = (sL_m + sR_m) < 420.0
        n_v = len(v_rows)
        for _it in range(24):
            moved = False
            for i in range(n_v):
                if v_rows[i][3] == "DEFILE":
                    continue
                for j in range(i + 1, n_v):
                    if v_rows[j][3] == "DEFILE":
                        continue
                    dx = v_rows[j][0] - v_rows[i][0]
                    dy = v_rows[j][1] - v_rows[i][1]
                    d = math.hypot(dx, dy)
                    if d < min_sep:
                        moved = True
                        ux, uy = (tx_m, ty_m) if d < 0.5 else (dx / d, dy / d)
                        if narrow_valley:
                            sgn_t = 1.0 if (ux * tx_m + uy * ty_m) >= 0.0 else -1.0
                            ux = 0.85 * sgn_t * tx_m + 0.15 * ux
                            uy = 0.85 * sgn_t * ty_m + 0.15 * uy
                            un = math.hypot(ux, uy) or 1.0
                            ux /= un
                            uy /= un
                        push = 0.5 * (min_sep - d) + 0.6
                        v_rows[i][0] -= ux * push
                        v_rows[i][1] -= uy * push
                        v_rows[j][0] += ux * push
                        v_rows[j][1] += uy * push
            if not moved:
                break

    xs_out = np.asarray([r[0] for r in v_rows], dtype=float)
    ys_out = np.asarray([r[1] for r in v_rows], dtype=float)
    phases_out = [str(r[3]) for r in v_rows]

    # Spawn AB2 Dismounted INF/ATGM Squads 380-750m ahead of hull-down BTR-80A carriers!
    # Once carriers blend into Micro-IV hull-down BPs (u_bp > 0), anchor dismounts directly
    # forward along each carrier's actual BP firing azimuth so zero cross-mountain tethers occur!
    dismount_squads: list[tuple[float, float, float, float]] = []
    raw_sq_cnt = int(unit.get("dismount_squad_count", 0) or 0)
    if is_dismounted and raw_sq_cnt > 0 and dismount_s is not None and cnt > 0:
        ax_len_km = axis["s_max"]
        adv_frac = min(1.0, max(0.28, (sh_now - float(dismount_s)) / 1.1))
        for sq in range(raw_sq_cnt):
            par_i = sq % cnt
            px_par = float(xs_out[par_i])
            py_par = float(ys_out[par_i])
            if u_bp >= 0.15 and bp_vehs:
                _, _, baz, _ = bp_vehs[min(par_i, len(bp_vehs) - 1)]
                ang_r = math.radians(90.0 - float(baz))
                fx_b, fy_b = math.cos(ang_r), math.sin(ang_r)
                lx_b, ly_b = -fy_b, fx_b
                fwd_b = 420.0 + _organic_jitter(sid_num, sq, 7) * 95.0
                lat_b = (((sq % 3) - 1) * 42.0) + _organic_jitter(sid_num, sq, 8) * 35.0
                sx_bp = px_par + fwd_b * fx_b + lat_b * lx_b
                sy_bp = py_par + fwd_b * fy_b + lat_b * ly_b
                dismount_squads.append((sx_bp, sy_bp, px_par, py_par))
                continue
            sq_plt = (sq // 3) % 3
            fwd_m = dismount_adv_m * adv_frac + _organic_jitter(sid_num, sq, 7) * 145.0
            sk_sq = min(ax_len_km - 0.08, float(dismount_s) + max(0.26, fwd_m / 1000.0))
            cx_s, cy_s, _, _, nx_s, ny_s, safeL_s, safeR_s = _corridor_frame(sk_sq * 1000.0)
            safeW_s = safeL_s + safeR_s
            pinch_sq = min(1.0, max(0.0, (safeW_s - pinch_min) / pinch_span))
            side_lim_sq = safeL_s if lane_frac >= 0.0 else safeR_s
            base_lane = lane_frac * 0.78 * side_lim_sq * pinch_sq
            half_co_sq = min(co_spread * 0.65, 0.34 * safeW_s) * pinch_sq
            lat_sq = max(
                -safeR_s,
                min(
                    safeL_s,
                    base_lane
                    + (sq_plt - 1.0) * half_co_sq * 0.72
                    + ((sq % 3) - 1) * 44.0
                    + _organic_jitter(sid_num, sq, 8) * 65.0,
                ),
            )
            sx_c = cx_s + lat_sq * nx_s
            sy_c = cy_s + lat_sq * ny_s
            if math.hypot(sx_c - px_par, sy_c - py_par) <= 1450.0:
                dismount_squads.append((sx_c, sy_c, px_par, py_par))

    return {
        "xs": xs_out,
        "ys": ys_out,
        "phases": phases_out,
        "s_vals": s_out,
        "mode": state,
        "is_dismounted": is_dismounted,
        "dismount_squads": dismount_squads,
    }


FORBIDDEN_QTY_SLASH_RE = re.compile(
    r"(\bAuth\b|\bAuthorized\b|Auth/Act|\b\d+\s*[gs]\s*/\s*\d+\s*[gs]\b)",
    re.IGNORECASE,
)


def _pdf_bytes_to_png_and_audit(pdf_bytes: bytes, out_png: Path, dpi: int = DPI_OUT) -> dict[str, Any]:
    """Rasterize single-page vector PDF bytes to 250-DPI PNG and verify S2 purity, 0 overlaps, 0 clips."""
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    page = doc[0]
    pr = page.rect
    text_chunks: list[str] = []
    min_pt = 999.0
    spans_meta: list[tuple[str, float, float, float, float]] = []
    clipped_spans: list[str] = []

    for blk in page.get_text("dict").get("blocks", []):
        if blk.get("type") != 0:
            continue
        for ln in blk.get("lines", []):
            for sp in ln.get("spans", []):
                stxt = sp.get("text", "")
                if stxt.strip():
                    text_chunks.append(stxt)
                    min_pt = min(min_pt, float(sp.get("size", 99.0)))
                    x0, y0, x1, y1 = [float(v) for v in sp.get("bbox", [0, 0, 0, 0])]
                    if x0 < -1.0 or y0 < -1.0 or x1 > float(pr.width) + 1.0 or y1 > float(pr.height) + 1.0:
                        clipped_spans.append(stxt.strip())
                    spans_meta.append((stxt.strip(), x0 + 0.5, y0 + 1.4, x1 - 0.5, y1 - 1.4))

    overlaps: list[tuple[str, str]] = []
    for i in range(len(spans_meta)):
        t1, ax0, ay0, ax1, ay1 = spans_meta[i]
        for j in range(i + 1, len(spans_meta)):
            t2, bx0, by0, bx1, by1 = spans_meta[j]
            if not (ax1 <= bx0 or ax0 >= bx1 or ay1 <= by0 or ay0 >= by1):
                overlaps.append((t1, t2))

    full_text = " ".join(text_chunks)
    bn_hits = sorted(set(FORBIDDEN_FRIENDLY_BN_RE.findall(full_text)))
    id_hits = sorted(set(FORBIDDEN_RAW_ID_RE.findall(full_text)) | set(EXTRA_RAW_ID_RE.findall(full_text)))
    qty_slash_hits = sorted(set(FORBIDDEN_QTY_SLASH_RE.findall(full_text)))

    pix = page.get_pixmap(dpi=dpi, alpha=False)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    pix.save(str(out_png))
    w_px, h_px = pix.width, pix.height
    doc.close()
    return {
        "png_path": str(out_png),
        "width_px": w_px,
        "height_px": h_px,
        "min_font_pt": round(min_pt, 2),
        "bn_leaks": bn_hits,
        "raw_id_leaks": id_hits,
        "qty_slash_hits": qty_slash_hits,
        "text_overlaps": len(overlaps),
        "overlap_samples": overlaps[:6],
        "clipped_spans": clipped_spans[:6],
        "clean": (
            len(bn_hits) == 0
            and len(id_hits) == 0
            and len(qty_slash_hits) == 0
            and len(overlaps) == 0
            and len(clipped_spans) == 0
        ),
    }


def _make_cropped_baseplate_reader(
    baseplate_path: Path,
    full_bounds: tuple[float, float, float, float],
    crop_bounds: tuple[float, float, float, float],
) -> ImageReader:
    """Crop ``baseplate_path`` cleanly in pixel space to ``crop_bounds`` without any stretching."""
    fx0, fy0, fx1, fy1 = full_bounds
    cx0, cy0, cx1, cy1 = crop_bounds
    with Image.open(baseplate_path) as im:
        iw, ih = im.size
        left = max(0, int(round(((cx0 - fx0) / (fx1 - fx0)) * iw)))
        right = min(iw, int(round(((cx1 - fx0) / (fx1 - fx0)) * iw)))
        top = max(0, int(round(((fy1 - cy1) / (fy1 - fy0)) * ih)))
        bottom = min(ih, int(round(((fy1 - cy0) / (fy1 - fy0)) * ih)))
        cropped = im.crop((left, top, right, bottom)).convert("RGB")
        buf = io.BytesIO()
        cropped.save(buf, format="PNG", compress_level=1)
        buf.seek(0)
        return ImageReader(buf)


class _PillPlacer:
    """Deterministic collision-free map callout pill manager with crisp leader lines."""

    def __init__(self, x0: float, y0: float, x1: float, y1: float) -> None:
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        self.boxes: list[tuple[float, float, float, float]] = []

    def reserve(self, rx0: float, ry0: float, rx1: float, ry1: float) -> None:
        self.boxes.append((rx0, ry0, rx1, ry1))

    def place(
        self,
        c: canvas.Canvas,
        ax_pt: float,
        ay_pt: float,
        lines: list[str],
        border_col: Any,
        bg_col: Any,
        fg_col: Any,
        candidates: list[tuple[float, float]],
        font_size: float = 9.5,
        draw_leader: bool = True,
        pad_x: float = 5.0,
        pad_y: float = 2.6,
    ) -> tuple[float, float, float, float]:
        max_tw = max(stringWidth(ln, "Helvetica-Bold", font_size) for ln in lines)
        bw = max_tw + 2.0 * pad_x
        bh = len(lines) * (font_size + 2.3) + 2.0 * pad_y
        chosen: tuple[float, float] | None = None

        def _fits(bx_c: float, by_c: float) -> bool:
            r = (bx_c - 2.2, by_c - 2.2, bx_c + bw + 2.2, by_c + bh + 2.2)
            return not any(
                not (r[2] < ob[0] or r[0] > ob[2] or r[3] < ob[1] or r[1] > ob[3])
                for ob in self.boxes
            )

        for dx, dy in candidates:
            bx = max(self.x0 + 3.5, min(self.x1 - bw - 3.5, ax_pt + dx))
            by = max(self.y0 + 3.5, min(self.y1 - bh - 3.5, ay_pt + dy))
            if _fits(bx, by):
                chosen = (bx, by)
                break

        if chosen is None:
            for rad_s in (20, 36, 52, 72, 95, 120, 148):
                for ang in range(0, 360, 20):
                    r_rad = math.radians(ang)
                    bx = max(self.x0 + 3.5, min(self.x1 - bw - 3.5, ax_pt + math.cos(r_rad) * rad_s - bw * 0.5))
                    by = max(self.y0 + 3.5, min(self.y1 - bh - 3.5, ay_pt + math.sin(r_rad) * rad_s - bh * 0.5))
                    if _fits(bx, by):
                        chosen = (bx, by)
                        break
                if chosen is not None:
                    break

        if chosen is None:
            dx, dy = candidates[0]
            chosen = (
                max(self.x0 + 3.5, min(self.x1 - bw - 3.5, ax_pt + dx)),
                max(self.y0 + 3.5, min(self.y1 - bh - 3.5, ay_pt + dy)),
            )

        bx, by = chosen
        self.boxes.append((bx - 2.2, by - 2.2, bx + bw + 2.2, by + bh + 2.2))

        if draw_leader:
            c.saveState()
            c.setStrokeColor(border_col)
            c.setLineWidth(1.15)
            lx = bx if bx > ax_pt else (bx + bw if bx + bw < ax_pt else bx + bw * 0.5)
            ly = by + bh * 0.5
            c.line(ax_pt, ay_pt, lx, ly)
            c.restoreState()

        c.saveState()
        c.setFillColor(bg_col)
        c.setStrokeColor(border_col)
        c.setLineWidth(1.05)
        c.roundRect(bx, by, bw, bh, 2.6, stroke=1, fill=1)
        c.setFont("Helvetica-Bold", font_size)
        c.setFillColor(fg_col)
        ty = by + bh - font_size - pad_y + 0.4
        for ln in lines:
            c.drawString(bx + pad_x, ty, ln)
            ty -= (font_size + 2.3)
        c.restoreState()
        return (bx, by, bx + bw, by + bh)


# ---------------------------------------------------------------------------
# SHARED v13 C2 / RADAR / SHORAD / CREDO-M1 OVERLAY HELPERS
# ---------------------------------------------------------------------------
def _resolve_c2_node_xy(
    node: dict[str, Any],
    t_min: float,
    force_deployed: bool = False,
    grid_start: float | None = None,
) -> tuple[tuple[float, float] | None, bool]:
    """Return ``((ux, uy), is_deployed)`` for a v13 ``c2_sensor_network`` node."""
    dep_xy = node.get("xy")
    dep_min = float(node.get("deploy_min", -999.0) or -999.0)
    if force_deployed or t_min >= dep_min:
        if dep_xy and len(dep_xy) >= 2:
            return (float(dep_xy[0]), float(dep_xy[1])), True
        return None, False

    mxy = node.get("march_xy_by_10m") or []
    if not mxy:
        return None, False
    gs = float(grid_start) if grid_start is not None else 0.0
    f_idx = (t_min - gs) / 10.0
    if f_idx < 0.0:
        return None, False
    i0 = max(0, min(len(mxy) - 1, int(math.floor(f_idx))))
    i1 = max(0, min(len(mxy) - 1, int(math.ceil(f_idx))))
    p0, p1 = mxy[i0], mxy[i1]
    if p0 is not None and p1 is not None:
        frac = f_idx - i0
        return (
            float(p0[0]) + frac * (float(p1[0]) - float(p0[0])),
            float(p0[1]) + frac * (float(p1[1]) - float(p0[1])),
        ), False
    if p0 is not None:
        return (float(p0[0]), float(p0[1])), False
    if p1 is not None:
        return (float(p1[0]), float(p1[1])), False
    return None, False


def _draw_c2_symbol(c: canvas.Canvas, px: float, py: float, cat: str, nid: str, deployed: bool, scale: float = 1.0) -> None:
    """Draw high-contrast tactical symbology for v13 C2 / Radar / AD / EW / Credo-M1 nodes."""
    c.saveState()
    if cat == "C2":
        # Bright gold box + navy outline + bold inner diamond/star (BDE Fwd CP / Main TOC-IFC)
        r = 5.0 * scale if deployed else 4.2 * scale
        c.setFillColor(colors.HexColor("#FACC15"))
        c.setStrokeColor(C_NAVY)
        c.setLineWidth(1.35 if deployed else 1.0)
        c.roundRect(px - r, py - r, 2 * r, 2 * r, 1.5, stroke=1, fill=1)
        ri = r * 0.52
        c.setFillColor(C_NAVY)
        p = c.beginPath()
        p.moveTo(px, py + ri)
        p.lineTo(px + ri, py)
        p.lineTo(px, py - ri)
        p.lineTo(px - ri, py)
        p.close()
        c.drawPath(p, stroke=0, fill=1)
    elif cat == "RADAR":
        # Sky-blue diamond + white stroke + dark center bullseye (Zoopark-1M CBR / Snow Drift TAR)
        r = 5.2 * scale if deployed else 4.2 * scale
        c.setFillColor(C_SKY)
        c.setStrokeColor(C_WHITE)
        c.setLineWidth(1.2)
        p = c.beginPath()
        p.moveTo(px, py + r)
        p.lineTo(px + r, py)
        p.lineTo(px, py - r)
        p.lineTo(px - r, py)
        p.close()
        c.drawPath(p, stroke=1, fill=1)
        c.setFillColor(C_NAVY)
        c.circle(px, py, 1.5 * scale, stroke=0, fill=1)
    elif cat == "GCS_EW":
        # Vivid magenta hexagon/circle + white border (Orlan-10 GCS & Leer-3 EW)
        r = 4.8 * scale if deployed else 4.0 * scale
        c.setFillColor(C_MAGENTA)
        c.setStrokeColor(C_WHITE)
        c.setLineWidth(1.2)
        p = c.beginPath()
        for idx_h in range(6):
            ang = math.radians(idx_h * 60.0 + 30.0)
            hx = px + math.cos(ang) * r
            hy = py + math.sin(ang) * r
            if idx_h == 0:
                p.moveTo(hx, hy)
            else:
                p.lineTo(hx, hy)
        p.close()
        c.drawPath(p, stroke=1, fill=1)
        c.setFillColor(C_WHITE)
        c.circle(px, py, 1.4 * scale, stroke=0, fill=1)
    elif cat == "CREDO_OP":
        # Deep purple high-crag triangle + gold core dot (>=16.5 deg Credo-M1 OPs)
        r = 5.0 * scale
        c.setFillColor(C_PURPLE_DARK)
        c.setStrokeColor(C_WHITE)
        c.setLineWidth(1.1)
        p = c.beginPath()
        p.moveTo(px, py + r + 0.8)
        p.lineTo(px - r, py - r * 0.78)
        p.lineTo(px + r, py - r * 0.78)
        p.close()
        c.drawPath(p, stroke=1, fill=1)
        c.setFillColor(colors.HexColor("#FDE047"))
        c.circle(px, py - 0.5, 1.5 * scale, stroke=0, fill=1)
    else:
        # ADA_C2: SA-17 Buk (crimson shield), Dog Ear / Fwd SA-19 / SA-18 (bright orange shield)
        is_sa17 = "SA17" in nid.upper()
        r = 4.8 * scale if deployed else 4.0 * scale
        c.setFillColor(C_RED if is_sa17 else C_ORANGE)
        c.setStrokeColor(C_WHITE)
        c.setLineWidth(1.15)
        p = c.beginPath()
        p.moveTo(px - r, py + r * 0.65)
        p.lineTo(px + r, py + r * 0.65)
        p.lineTo(px + r * 0.8, py - r * 0.2)
        p.lineTo(px, py - r * 1.05)
        p.lineTo(px - r * 0.8, py - r * 0.2)
        p.close()
        c.drawPath(p, stroke=1, fill=1)
        c.setFillColor(C_WHITE)
        c.circle(px, py + 0.2, 1.3 * scale, stroke=0, fill=1)
    c.restoreState()


def _draw_c2_sensor_network(
    c: canvas.Canvas,
    c2_net: dict[str, Any],
    utm_to_pt: Any,
    map_rect: tuple[float, float, float, float],
    t_min: float,
    force_deployed: bool = False,
    draw_gsr_arcs: bool = False,
    bw: float = 37000.0,
    bh: float = 43000.0,
    scale: float = 1.0,
) -> dict[str, tuple[float, float, bool, dict[str, Any]]]:
    """Render v13 C2/Radar/SHORAD proximity tethers + symbols. Returns node_id -> (px, py, deployed, node)."""
    map_x0, map_y0, map_x1, map_y1 = map_rect
    map_w, map_h = map_x1 - map_x0, map_y1 - map_y0
    nodes = c2_net.get("nodes", [])
    tethers = c2_net.get("tethers", [])
    resolved: dict[str, tuple[float, float, bool, dict[str, Any]]] = {}

    grid_start_c2 = c2_net.get("grid_10m_start", 0.0)
    for nd in nodes:
        nid = str(nd.get("id", ""))
        xy, is_dep = _resolve_c2_node_xy(nd, t_min, force_deployed=force_deployed, grid_start=grid_start_c2)
        if xy is None:
            continue
        px, py = utm_to_pt(xy[0], xy[1])
        if map_x0 <= px <= map_x1 and map_y0 <= py <= map_y1:
            resolved[nid] = (px, py, is_dep, nd)

    # Optional subtle BRM-3K 11 km GSR directional arc ticks (light teal dashed wedge arcs)
    if draw_gsr_arcs:
        for fan in c2_net.get("brm3k_gsr_fans", []):
            fxy = fan.get("xy")
            if not fxy:
                continue
            fx, fy = utm_to_pt(float(fxy[0]), float(fxy[1]))
            if not (map_x0 <= fx <= map_x1 and map_y0 <= fy <= map_y1):
                continue
            rm = float(fan.get("range_m", 11000.0))
            rx_pt = (rm / bw) * map_w
            ry_pt = (rm / bh) * map_h
            az = float(fan.get("az_deg", 250.0))
            half = float(fan.get("fan_half_deg", 48.0))
            math_mid = 90.0 - az
            c.saveState()
            c.setStrokeColorRGB(0.05, 0.58, 0.53, alpha=0.22)
            c.setLineWidth(0.75)
            c.setDash([3.0, 2.5])
            p_arc = c.beginPath()
            n_seg = 12
            for si in range(n_seg + 1):
                a_deg = (math_mid - half) + (2.0 * half) * (si / n_seg)
                ar = math.radians(a_deg)
                ax_p = fx + math.cos(ar) * rx_pt
                ay_p = fy + math.sin(ar) * ry_pt
                if si == 0:
                    p_arc.moveTo(ax_p, ay_p)
                else:
                    p_arc.lineTo(ax_p, ay_p)
            c.drawPath(p_arc, stroke=1, fill=0)
            c.restoreState()

    # Proximity tethers (draw whenever both endpoints are deployed, or when force_deployed=True)
    for teth in tethers:
        fid, tid = str(teth.get("from_id", "")), str(teth.get("to_id", ""))
        f_info = resolved.get(fid)
        t_info = resolved.get(tid)
        if not force_deployed:
            if not f_info or not f_info[2]:
                continue
            if tid in resolved and not resolved[tid][2]:
                continue
        fxy = teth.get("from_xy")
        txy = teth.get("to_xy")
        if not fxy or not txy:
            continue
        x0, y0 = utm_to_pt(float(fxy[0]), float(fxy[1]))
        x1, y1 = utm_to_pt(float(txy[0]), float(txy[1]))
        # Skip sub-pixel crag->CRP 40m micro-tethers so they don't smudge the crag icon
        if math.hypot(x1 - x0, y1 - y0) < 4.0:
            continue
        tcol = safe_hex_color(teth.get("color"), C_AMBER)
        c.saveState()
        c.setStrokeColorRGB(tcol.red, tcol.green, tcol.blue, alpha=0.88)
        c.setLineWidth(1.35 * scale)
        c.setDash([3.5, 2.0])
        c.line(x0, y0, x1, y1)
        c.restoreState()

    # Draw tactical node icons on top of tethers (C2 on very top!)
    order_rank = {"CREDO_OP": 0, "ADA_C2": 1, "GCS_EW": 2, "RADAR": 3, "C2": 4}
    for nid, (px, py, is_dep, nd) in sorted(
        resolved.items(),
        key=lambda kv: order_rank.get(str(kv[1][3].get("category", "")).upper(), 1),
    ):
        _draw_c2_symbol(c, px, py, str(nd.get("category", "")).upper(), nid, is_dep, scale=scale)

    return resolved


def _draw_defense_graphics(
    c: canvas.Canvas,
    def_gfx: dict[str, Any] | None,
    utm_to_pt: Any,
    scale: float = 1.0,
) -> None:
    """Render clean Sprint v22.1 defense graphics (EA polygon, PL FEBA, TM-62M mine belts, CAR CATK arrow)."""
    if not isinstance(def_gfx, dict) or not def_gfx:
        return

    # 1. Engagement Area (EA CHOKE / EA STRIKE TRAP) subtle translucent crimson polygon
    ea = def_gfx.get("ea") or {}
    ea_pts = ea.get("polygon_xy") or []
    if len(ea_pts) >= 3:
        p = c.beginPath()
        x0, y0 = utm_to_pt(float(ea_pts[0][0]), float(ea_pts[0][1]))
        p.moveTo(x0, y0)
        for ux, uy in ea_pts[1:]:
            p.lineTo(*utm_to_pt(float(ux), float(uy)))
        p.close()
        c.saveState()
        c.setFillColorRGB(0.86, 0.15, 0.15, alpha=0.11)
        c.setStrokeColorRGB(0.75, 0.08, 0.08, alpha=0.82)
        c.setLineWidth(1.35 * scale)
        c.setDash([4.5, 2.5])
        c.drawPath(p, stroke=1, fill=1)
        c.restoreState()

    # 2. Defensive Phase Line (PL FEBA / PL HANDOVER)
    for pl in def_gfx.get("phase_lines") or []:
        pts = pl.get("pts_xy") or []
        if len(pts) < 2:
            continue
        p = c.beginPath()
        x0, y0 = utm_to_pt(float(pts[0][0]), float(pts[0][1]))
        p.moveTo(x0, y0)
        for ux, uy in pts[1:]:
            p.lineTo(*utm_to_pt(float(ux), float(uy)))
        c.saveState()
        c.setStrokeColorRGB(0.65, 0.07, 0.25, alpha=0.82)
        c.setLineWidth(1.45 * scale)
        c.setDash([5.5, 2.5])
        c.drawPath(p, stroke=1, fill=0)
        c.restoreState()

    # 3. Obstacles (TM-62M Mine Belts / UMZ Turning Obstacles with perpendicular teeth)
    for obs in def_gfx.get("obstacles") or []:
        pts = obs.get("pts_xy") or []
        if len(pts) < 2:
            continue
        p0x, p0y = utm_to_pt(float(pts[0][0]), float(pts[0][1]))
        p1x, p1y = utm_to_pt(float(pts[-1][0]), float(pts[-1][1]))
        c.saveState()
        c.setStrokeColor(C_RED_DARK)
        c.setLineWidth(1.65 * scale)
        c.line(p0x, p0y, p1x, p1y)
        dx, dy = p1x - p0x, p1y - p0y
        seg_len = math.hypot(dx, dy)
        if seg_len > 6.0:
            nx, ny = -dy / seg_len, dx / seg_len
            n_teeth = max(2, int(seg_len // 6.5))
            c.setLineWidth(1.0 * scale)
            for ti in range(1, n_teeth):
                frac = ti / n_teeth
                mx, my = p0x + dx * frac, p0y + dy * frac
                c.line(mx - nx * 2.4, my - ny * 2.4, mx + nx * 2.4, my + ny * 2.4)
        c.restoreState()

    # 4. Counterattack Axes (214th CAR CATK white-cased dashed vector arrow)
    for ax_c in def_gfx.get("catk_axes") or []:
        pts = ax_c.get("pts_xy") or []
        if len(pts) < 2:
            continue
        sc_pts = [utm_to_pt(float(ux), float(uy)) for ux, uy in pts]
        p = c.beginPath()
        p.moveTo(sc_pts[0][0], sc_pts[0][1])
        for px, py in sc_pts[1:]:
            p.lineTo(px, py)
        c.saveState()
        c.setStrokeColorRGB(1.0, 1.0, 1.0, alpha=0.80)
        c.setLineWidth(3.1 * scale)
        c.drawPath(p, stroke=1, fill=0)
        c.setStrokeColor(C_PURPLE_DARK)
        c.setLineWidth(1.7 * scale)
        c.setDash([4.5, 2.2])
        c.drawPath(p, stroke=1, fill=0)
        c.setDash([])
        _draw_arrowhead(c, sc_pts[-2][0], sc_pts[-2][1], sc_pts[-1][0], sc_pts[-1][1], C_PURPLE_DARK, size=6.2 * scale)
        c.restoreState()

    # 5. ODIN VOA Collective Drills (71-CO-8506 PEL Boxes, 71-CO-8514 Jagged Fix, 71-CO-8513 WP Break Contact)
    voa = def_gfx.get("voa_drills") or {}
    if isinstance(voa, dict):
        # 5a. PEL Dashed Rounded Boxes + Crosshair (pure vector, zero clutter)
        for pel in voa.get("pel_boxes") or []:
            px_c, py_c = utm_to_pt(float(pel["cx"]), float(pel["cy"]))
            px_r, _ = utm_to_pt(float(pel["cx"]) + float(pel.get("rx", 650.0)), float(pel["cy"]))
            _, py_r = utm_to_pt(float(pel["cx"]), float(pel["cy"]) + float(pel.get("ry", 420.0)))
            rw = max(5.5, abs(px_r - px_c))
            rh = max(4.0, abs(py_r - py_c))
            c.saveState()
            c.setFillColorRGB(0.86, 0.15, 0.15, alpha=0.07)
            c.setStrokeColorRGB(0.75, 0.10, 0.10, alpha=0.78)
            c.setLineWidth(1.0 * scale)
            c.setDash([3.2, 2.0])
            c.roundRect(px_c - rw, py_c - rh, 2.0 * rw, 2.0 * rh, 2.5, stroke=1, fill=1)
            c.setDash([])
            arm = max(2.6, min(4.2, rh * 0.48))
            c.line(px_c - arm, py_c, px_c + arm, py_c)
            c.line(px_c, py_c - arm, px_c, py_c + arm)
            c.restoreState()

        # 5b. 71-CO-8514 Jagged Fix Arrows (-F->) pinning BLUFOR into EA
        for fx in voa.get("fix_arrows") or []:
            f0 = fx.get("from_xy")
            f1 = fx.get("to_xy")
            if not (isinstance(f0, list) and isinstance(f1, list) and len(f0) >= 2 and len(f1) >= 2):
                continue
            x0, y0 = utm_to_pt(float(f0[0]), float(f0[1]))
            x1, y1 = utm_to_pt(float(f1[0]), float(f1[1]))
            dx, dy = x1 - x0, y1 - y0
            L = math.hypot(dx, dy)
            if L < 10.0:
                continue
            ux, uy = dx / L, dy / L
            nx, ny = -uy, ux
            n_z = max(3, min(5, int(L // 8.0)))
            amp = max(2.2, min(4.0, L * 0.09))
            p = c.beginPath()
            p.moveTo(x0, y0)
            p.lineTo(x0 + ux * (L * 0.15), y0 + uy * (L * 0.15))
            for zi in range(n_z):
                s = L * (0.15 + 0.65 * ((zi + 0.5) / n_z))
                sgn = 1.0 if zi % 2 == 0 else -1.0
                p.lineTo(x0 + ux * s + nx * amp * sgn, y0 + uy * s + ny * amp * sgn)
            p.lineTo(x0 + ux * (L * 0.80), y0 + uy * (L * 0.80))
            p.lineTo(x1, y1)
            c.saveState()
            c.setStrokeColorRGB(1.0, 1.0, 1.0, alpha=0.75)
            c.setLineWidth(2.4 * scale)
            c.drawPath(p, stroke=1, fill=0)
            c.setStrokeColor(C_RED)
            c.setLineWidth(1.25 * scale)
            c.drawPath(p, stroke=1, fill=0)
            _draw_arrowhead(c, x0 + ux * (L * 0.80), y0 + uy * (L * 0.80), x1, y1, C_RED, size=4.6 * scale)
            c.restoreState()

        # 5c. 71-CO-8513 Curved 'WP' (Withdraw Under Pressure) Dashed Recoil Arrows
        for wp in voa.get("wp_arrows") or []:
            pts_w = wp.get("pts_xy") or []
            if len(pts_w) < 2:
                continue
            sc_w = [utm_to_pt(float(ux), float(uy)) for ux, uy in pts_w]
            p = c.beginPath()
            p.moveTo(sc_w[0][0], sc_w[0][1])
            for px, py in sc_w[1:]:
                p.lineTo(px, py)
            c.saveState()
            c.setStrokeColorRGB(1.0, 1.0, 1.0, alpha=0.78)
            c.setLineWidth(2.6 * scale)
            c.drawPath(p, stroke=1, fill=0)
            c.setStrokeColor(C_AMBER)
            c.setLineWidth(1.35 * scale)
            c.setDash([3.5, 2.0])
            c.drawPath(p, stroke=1, fill=0)
            c.setDash([])
            _draw_arrowhead(c, sc_w[-2][0], sc_w[-2][1], sc_w[-1][0], sc_w[-1][1], C_AMBER, size=5.0 * scale)
            c.restoreState()


# ---------------------------------------------------------------------------
# PLATE 1: Dedicated v13 P07 Northern Approach Overview Map (1983 x 2261 px)
# ---------------------------------------------------------------------------
def render_p07_overview_v13(
    data: dict[str, Any],
    baseplate_path: Path,
    out_png: Path,
) -> dict[str, Any]:
    """Render standalone 1983 x 2261 px (250 DPI) v13 P07 Overview Map with C2/Radar/SHORAD net."""
    meta = data.get("meta", {})
    bounds = meta.get("bounds", [526000.0, 3892000.0, 563000.0, 3935000.0])
    xmin, ymin, xmax, ymax = [float(b) for b in bounds]
    bw, bh = xmax - xmin, ymax - ymin  # 37000 x 43000 m

    t_grid = get_time_grid(data)
    t_start = float(t_grid[0])
    dt_min = float(meta.get("dt_min", 2.0))

    axes = normalize_axes(data)
    units = data.get("units", [])
    unit_by_id = {str(u.get("id")): u for u in units}
    scenarios = data.get("scenarios", {})
    sc_op1 = scenarios.get("OPORD_ECOA1", {})
    sc_ntc1 = scenarios.get("NTC_ECOA1", {})
    contact_t = float(sc_op1.get("razish_or_whale_contact_min", 246.0) or 246.0)
    idx_h0 = get_time_index(t_grid, contact_t)
    t_h0 = float(t_grid[idx_h0])
    sp_op1 = get_scenario_spacing(data, "OPORD_ECOA1", "standard")
    stat_h0 = get_col_stat_at(sp_op1, idx_h0)
    tracks_op1 = sp_op1.get("serial_tracks", {})
    formula_spec = meta.get("formation_formula_spec", {})
    rea_spec = meta.get("rea_bounding_spec", {})

    op_warn = int(round(float(sc_op1.get("warning_lead_min", 160.0) or 160.0)))
    ntc_warn = int(round(float(sc_ntc1.get("warning_lead_min", 26.0) or 26.0)))
    warn_drop = max(0.0, (1.0 - ntc_warn / max(1.0, op_warn)) * 100.0)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(DOORS_W_PT, DOORS_H_PT))
    c.setFillColor(C_WHITE)
    c.rect(0, 0, DOORS_W_PT, DOORS_H_PT, stroke=0, fill=1)

    map_h = 584.0
    map_w = map_h * (bw / bh)  # 502.512 pt exact 37:43 metric aspect!
    map_x0 = 42.0
    map_y0 = 52.0
    map_x1 = map_x0 + map_w
    map_y1 = map_y0 + map_h

    def utm_to_pt(ux: float, uy: float) -> tuple[float, float]:
        return (
            map_x0 + ((ux - xmin) / bw) * map_w,
            map_y0 + ((uy - ymin) / bh) * map_h,
        )

    c.drawImage(ImageReader(str(baseplate_path)), map_x0, map_y0, width=map_w, height=map_h, preserveAspectRatio=True)

    c.saveState()
    clip = c.beginPath()
    clip.rect(map_x0, map_y0, map_w, map_h)
    c.clipPath(clip, stroke=0, fill=0)

    # 1. 10m 3DEP northern tint + 5 km UTM grid + PL PENELOPE & PL ANNIE
    _, py_pen = utm_to_pt(xmin, float(meta.get("lidar_cutoff_y", 3925000.0)))
    if py_pen < map_y1:
        c.setFillColorRGB(0.85, 0.47, 0.02, alpha=0.08)
        c.rect(map_x0, py_pen, map_w, map_y1 - py_pen, stroke=0, fill=1)

    c.setStrokeColorRGB(0.15, 0.23, 0.35, alpha=0.20)
    c.setLineWidth(0.4)
    for e_km in range(530, 565, 5):
        px, _ = utm_to_pt(e_km * 1000.0, ymin)
        c.line(px, map_y0, px, map_y1)
    for n_km in range(3895, 3936, 5):
        _, py = utm_to_pt(xmin, n_km * 1000.0)
        c.line(map_x0, py, map_x1, py)

    c.saveState()
    c.setStrokeColor(C_AMBER)
    c.setLineWidth(1.9)
    c.setDash([6.0, 3.0])
    c.line(map_x0, py_pen, map_x1, py_pen)
    _, py_ann = utm_to_pt(xmin, 3903500.0)
    c.setStrokeColor(C_BLUE)
    c.setLineWidth(1.15)
    c.setDash([4.5, 3.0])
    c.line(map_x0, py_ann, map_x1, py_ann)
    c.restoreState()

    # 2. AA TAA NORTH & NTC Shoulder AA game-ism footprint ovals
    taa_sa = sc_op1.get("staging_area") or {}
    if taa_sa.get("center"):
        tcx, tcy = utm_to_pt(float(taa_sa["center"][0]), float(taa_sa["center"][1]))
        trx = (float(taa_sa.get("rad_x", 4600.0)) / bw) * map_w
        try_ = (float(taa_sa.get("rad_y", 3600.0)) / bh) * map_h
        c.saveState()
        c.setFillColorRGB(0.96, 0.62, 0.04, alpha=0.13)
        c.setStrokeColor(C_AMBER)
        c.setLineWidth(1.7)
        c.setDash([5.5, 3.0])
        c.ellipse(tcx - trx, tcy - try_, tcx + trx, tcy + try_, stroke=1, fill=1)
        c.restoreState()

    ntc_sa = sc_ntc1.get("staging_area") or {}
    if ntc_sa.get("center"):
        ncx, ncy = utm_to_pt(float(ntc_sa["center"][0]), float(ntc_sa["center"][1]))
        nrx = (float(ntc_sa.get("rad_x", 3800.0)) / bw) * map_w
        nry = (float(ntc_sa.get("rad_y", 3500.0)) / bh) * map_h
        c.saveState()
        c.setFillColorRGB(0.03, 0.57, 0.70, alpha=0.10)
        c.setStrokeColor(C_CYAN)
        c.setLineWidth(1.4)
        c.setDash([4.5, 3.0])
        c.ellipse(ncx - nrx, ncy - nry, ncx + nrx, ncy + nry, stroke=1, fill=1)
        c.restoreState()

    # 3. Subtle OPORD corridor guides
    for aid, ax in axes.items():
        up = aid.upper()
        if not up.startswith("OPORD_") or "WHALE" in up or "ALVORD" in up:
            continue
        p = c.beginPath()
        px0, py0 = utm_to_pt(float(ax["x"][0]), float(ax["y"][0]))
        p.moveTo(px0, py0)
        for ux, uy in zip(ax["x"][1::2], ax["y"][1::2]):
            p.lineTo(*utm_to_pt(float(ux), float(uy)))
        c.saveState()
        c.setStrokeColorRGB(0.05, 0.58, 0.53, alpha=0.28) if "RECON" in up else c.setStrokeColorRGB(0.86, 0.15, 0.15, alpha=0.22)
        c.setLineWidth(0.95 if "RECON" in up else 1.1)
        c.setDash([4.0, 3.0])
        c.drawPath(p, stroke=1, fill=0)
        c.restoreState()

    # 4. Live v13 H+0:00 2D Vehicles + Hulls + Occupied PAAs + Emerald Dismounts
    bn_cloud_pts: dict[str, tuple[Any, list[tuple[float, float]]]] = {}
    veh_queue: list[tuple[float, float, Any, str, bool]] = []
    dism_queue: list[tuple[float, float, float, float]] = []
    ech_pts: dict[str, list[tuple[float, float]]] = {"FSE": [], "MAIN": [], "CAR": [], "E2": [], "REC": []}

    for uid, tr in tracks_op1.items():
        u = unit_by_id.get(str(uid), {})
        ax = axes.get(str(tr.get("axis_id", "")))
        if not ax:
            continue
        bn_id = str(u.get("bn_id", uid))
        col = pick_unit_color(u)
        pclass = str(u.get("platform_class", "")).upper()
        res = compute_serial_2d_v13(u, tr, ax, idx_h0, t_h0, formula_spec, rea_spec, t_start, dt_min)
        if res is None:
            continue

        pts_this: list[tuple[float, float]] = []
        for ux, uy, vph in zip(res["xs"], res["ys"], res["phases"]):
            px, py = utm_to_pt(float(ux), float(uy))
            if not (map_x0 <= px <= map_x1 and map_y0 <= py <= map_y1):
                continue
            veh_queue.append((px, py, col, pclass, bool(res["is_dismounted"]) and vph == "OVERWATCH"))
            if vph != "OP_MASKED":
                pts_this.append((px, py))
            if bn_id in ("BN_2_REC", "CO_21_REC"):
                ech_pts["REC"].append((px, py))
            elif bn_id in ("BN_211_APC", "CO_21_EN_AT"):
                ech_pts["FSE"].append((px, py))
            elif bn_id == "BN_214_TK":
                ech_pts["CAR"].append((px, py))
            elif bn_id.startswith("BN_24"):
                ech_pts["E2"].append((px, py))
            else:
                ech_pts["MAIN"].append((px, py))

        for sx, sy, par_x, par_y in res["dismount_squads"]:
            spx, spy = utm_to_pt(sx, sy)
            ppx, ppy = utm_to_pt(par_x, par_y)
            if map_x0 <= spx <= map_x1 and map_y0 <= spy <= map_y1:
                dism_queue.append((spx, spy, ppx, ppy))

        if pts_this and str(u.get("formation_role", "")).upper() != "RECON_SCREEN" and res["mode"] not in ("PAA_DEPLOYED", "CAR_COIL", "SCREEN", "WADI_HIDE"):
            hull_key = f"{bn_id}__{tr.get('axis_id', '')}"
            bn_cloud_pts.setdefault(hull_key, (col, []))[1].extend(pts_this)

    for _hk, (col, pts_l) in bn_cloud_pts.items():
        if len(pts_l) < 3:
            continue
        xs_h, ys_h = [p[0] for p in pts_l], [p[1] for p in pts_l]
        if math.hypot(max(xs_h) - min(xs_h), max(ys_h) - min(ys_h)) > 118.0:
            continue
        hull = _pad_polygon(_convex_hull_2d(pts_l), pad_pt=3.2)
        if len(hull) < 3:
            continue
        poly = c.beginPath()
        poly.moveTo(hull[0][0], hull[0][1])
        for hx_p, hy_p in hull[1:]:
            poly.lineTo(hx_p, hy_p)
        poly.close()
        c.saveState()
        c.setFillColorRGB(col.red, col.green, col.blue, alpha=0.14)
        c.setStrokeColorRGB(col.red, col.green, col.blue, alpha=0.68)
        c.setLineWidth(0.9)
        c.drawPath(poly, stroke=1, fill=1)
        c.restoreState()

    # Occupied Enabler PAAs & Red PAA-1..6 footprints
    for ep in sc_op1.get("enabler_paas", []):
        cxy = ep.get("center_xy")
        if not cxy:
            continue
        px_c, py_c = utm_to_pt(float(cxy[0]), float(cxy[1]))
        if not (map_x0 <= px_c <= map_x1 and map_y0 <= py_c <= map_y1):
            continue
        kind = str(ep.get("kind", "ARTY_PAA")).upper()
        pcol = C_AMBER if kind == "ARTY_PAA" else (C_PURPLE if kind == "CAR_COIL" else C_TEAL)
        rad = ep.get("radius_m", [320.0, 200.0])
        rx_pt = max(5.8, (float(rad[0]) / bw) * map_w)
        ry_pt = max(4.2, (float(rad[1]) / bh) * map_h)
        c.saveState()
        c.setFillColorRGB(pcol.red, pcol.green, pcol.blue, alpha=0.22)
        c.setStrokeColor(pcol)
        c.setLineWidth(1.1)
        c.setDash([3.0, 1.8])
        if kind == "ARTY_PAA":
            c.roundRect(px_c - rx_pt, py_c - ry_pt, 2.0 * rx_pt, 2.0 * ry_pt, 2.0, stroke=1, fill=1)
        else:
            c.ellipse(px_c - rx_pt, py_c - ry_pt, px_c + rx_pt, py_c + ry_pt, stroke=1, fill=1)
        c.restoreState()

    # Individual vehicles
    for px, py, col, pclass, is_hd in veh_queue:
        c.saveState()
        if is_hd:
            c.setStrokeColor(C_EMERALD_DARK)
            c.setLineWidth(0.75)
            c.circle(px, py, 2.6, stroke=1, fill=0)
        c.setFillColor(col)
        c.setStrokeColor(C_NAVY)
        c.setLineWidth(0.32)
        r = 1.65
        if "TANK" in pclass or "ARMOR" in pclass:
            c.rect(px - r, py - r, 2 * r, 2 * r, stroke=1, fill=1)
        elif "REC" in pclass:
            p = c.beginPath()
            p.moveTo(px, py + r + 0.35)
            p.lineTo(px - r, py - r)
            p.lineTo(px + r, py - r)
            p.close()
            c.drawPath(p, stroke=1, fill=1)
        else:
            c.circle(px, py, r, stroke=1, fill=1)
        c.restoreState()

    # Emerald dismount squads
    for spx, spy, ppx, ppy in dism_queue:
        c.saveState()
        c.setStrokeColorRGB(0.02, 0.59, 0.41, alpha=0.45)
        c.setLineWidth(0.5)
        c.line(ppx, ppy, spx, spy)
        c.setFillColor(C_EMERALD)
        c.setStrokeColor(C_WHITE)
        c.setLineWidth(0.6)
        rt = 2.5
        pt = c.beginPath()
        pt.moveTo(spx, spy + rt + 0.4)
        pt.lineTo(spx - rt, spy - rt * 0.85)
        pt.lineTo(spx + rt, spy - rt * 0.85)
        pt.close()
        c.drawPath(pt, stroke=1, fill=1)
        c.restoreState()

    # 4b. Sprint v22.1 Defense Graphics (EA Razish Choke + PL FEBA + TM-62M Mine Belts + 214th CAR CATK!)
    _draw_defense_graphics(c, sc_op1.get("defense_graphics"), utm_to_pt, scale=0.95)

    # 5. Complete v13 C2 / IFC / Radar / Forward SHORAD / Credo-M1 Network + 12 Proximity Tethers!
    c2_net = sc_op1.get("c2_sensor_network") or {}
    c2_res = _draw_c2_sensor_network(
        c,
        c2_net,
        utm_to_pt,
        (map_x0, map_y0, map_x1, map_y1),
        t_min=t_h0,
        force_deployed=True,
        draw_gsr_arcs=True,
        bw=bw,
        bh=bh,
        scale=1.05,
    )

    # 6. Zero-Overlap Big Callouts
    placer = _PillPlacer(map_x0, map_y0, map_x1, map_y1)

    bnr_txt = f"{fmt_h_time(t_h0)} MAIN CONTACT | TAA NORTH -> RAZISH (H+0:00 = FSE LD)"
    bnr_w = stringWidth(bnr_txt, "Helvetica-Bold", 10.0) + 16.0
    bnr_x, bnr_y, bnr_h = map_x0 + 5.0, map_y1 - 23.0, 18.5
    c.saveState()
    c.setFillColor(C_NAVY)
    c.setStrokeColor(C_RED)
    c.setLineWidth(1.35)
    c.roundRect(bnr_x, bnr_y, bnr_w, bnr_h, 2.8, stroke=1, fill=1)
    c.setFillColor(C_RED)
    c.rect(bnr_x, bnr_y, 4.5, bnr_h, stroke=0, fill=1)
    c.setFont("Helvetica-Bold", 10.0)
    c.setFillColor(C_WHITE)
    c.drawString(bnr_x + 9.5, bnr_y + 5.5, bnr_txt)
    c.restoreState()
    placer.reserve(bnr_x - 3, bnr_y - 3, bnr_x + bnr_w + 4, map_y1)

    for py_l, ptxt, pbg, pbd, pfg, r_side in [
        (py_pen, "PL PENELOPE (N 3925 | 4m · 10m)", C_BG_AMBER, C_AMBER, colors.HexColor("#92400E"), False),
        (py_ann, "PL ANNIE (N 3903.5)", C_BG_BLUE, C_BLUE, C_BLUE, True),
    ]:
        pw = stringWidth(ptxt, "Helvetica-Bold", 9.0) + 8.5
        px_l = (map_x1 - pw - 4.0) if r_side else (map_x0 + 4.0)
        c.saveState()
        c.setFillColor(pbg)
        c.setStrokeColor(pbd)
        c.setLineWidth(0.8)
        c.roundRect(px_l, py_l + 2.0, pw, 13.2, 2.2, stroke=1, fill=1)
        c.setFont("Helvetica-Bold", 9.0)
        c.setFillColor(pfg)
        c.drawString(px_l + 4.2, py_l + 5.0, ptxt)
        c.restoreState()
        placer.reserve(px_l - 2, py_l, px_l + pw + 3, py_l + 17)

    # Reserve deployed C2 icon coordinates slightly so pills don't sit squarely atop icons
    for _nid, (npx, npy, _dep, _nd) in c2_res.items():
        placer.reserve(npx - 5.5, npy - 5.5, npx + 5.5, npy + 5.5)

    def _med_xy(pts_l: list[tuple[float, float]], fb_utm: tuple[float, float]) -> tuple[float, float]:
        if pts_l:
            return float(np.median([p[0] for p in pts_l])), float(np.median([p[1] for p in pts_l]))
        return utm_to_pt(*fb_utm)

    gap_h0 = float(stat_h0.get("main_to_2ech_km", 13.9) or 13.9)
    dism_h0 = int(stat_h0.get("dismounted_squads", len(dism_queue)) or len(dism_queue))

    if taa_sa.get("center"):
        tx, ty = utm_to_pt(float(taa_sa["center"][0]), float(taa_sa["center"][1]))
        placer.place(c, tx, ty, ["AA TAA NORTH (NV 435 341)", f"{op_warn}m Warn | 1E->2E {gap_h0:.1f}k"], C_AMBER, C_BG_AMBER, colors.HexColor("#92400E"), [(42, -32), (-175, -24), (24, -52)], font_size=9.2, pad_x=4.4, pad_y=2.0)

    if ntc_sa.get("center"):
        nx_s, ny_s = utm_to_pt(float(ntc_sa["center"][0]), float(ntc_sa["center"][1]))
        placer.place(c, nx_s, ny_s, ["NTC Shoulder AA (Game-ism)", f"{ntc_warn}m Warn (-{warn_drop:.0f}% Loss)"], C_CYAN, C_BG_CYAN, colors.HexColor("#155E75"), [(-175, 10), (-180, -34), (-170, 34)], font_size=9.0, pad_x=4.4, pad_y=2.0)

    ax_e2, ay_e2 = _med_xy(ech_pts["E2"], (551000.0, 3922000.0))
    placer.place(c, ax_e2, ay_e2, ["24th Tank BTG (2nd Ech)", f"{gap_h0:.1f} km Depth Behind 1E"], C_BLUE, C_BG_BLUE, C_BLUE, [(-178, -14), (-182, 20), (18, -28)], font_size=9.0, pad_x=4.4, pad_y=2.0)

    # C2 & Radar Network Callout Pills (>= 9.0 pt bold -> >= 8.6 pt effective printed!)
    if "BDE_FWD_CP" in c2_res:
        fx_c, fy_c, _, _ = c2_res["BDE_FWD_CP"]
        placer.place(c, fx_c, fy_c, ["BDE Fwd CP (R-149BMR)", "3.8 km Rear Wadi (VHF)"], colors.HexColor("#CA8A04"), C_BG_AMBER, C_NAVY, [(-178, 66), (-170, 86), (-175, -42)], font_size=9.0, pad_x=4.2, pad_y=1.9)

    if "SA17_BUK_S19P1" in c2_res:
        sx_c, sy_c, _, _ = c2_res["SA17_BUK_S19P1"]
        placer.place(c, sx_c, sy_c, ["SA-17 + Snow Drift (1.0k)", "Zoopark CBR + Dog Ear C2"], C_SKY, C_BG_BLUE, C_NAVY, [(-186, 46), (-198, 22), (-180, 72)], font_size=9.0, pad_x=4.2, pad_y=1.9)

    if "BDE_MAIN_TOC_IFC" in c2_res:
        mx_c, my_c, _, _ = c2_res["BDE_MAIN_TOC_IFC"]
        placer.place(c, mx_c, my_c, ["Main TOC/IFC + Orlan GCS", "11.9k Rear | 1.7k & 4.0k Tether"], C_MAGENTA, C_BG_PURPLE, C_PURPLE_DARK, [(-175, -76), (-185, -98), (-170, -52)], font_size=9.0, pad_x=4.2, pad_y=1.9)

    if "SA19_SHORAD_S19P3" in c2_res:
        ax_s19, ay_s19, _, _ = c2_res["SA19_SHORAD_S19P3"]
        placer.place(c, ax_s19, ay_s19, ["Fwd SA-19 & SA-18 SHORAD", "3.7-5.0k Rear (Silent Cue)"], C_ORANGE, C_BG_ROSE, C_RED_DARK, [(-154, -56), (-166, -78), (-42, -66)], font_size=9.0, pad_x=4.2, pad_y=1.9)

    if "CREDO_M1_OP_2" in c2_res:
        cx_op, cy_op, _, _ = c2_res["CREDO_M1_OP_2"]
        n_credo_p07 = sum(1 for n in c2_net.get("nodes", []) if str(n.get("category", "")).upper() == "CREDO_OP")
        placer.place(c, cx_op, cy_op, [f"{n_credo_p07}x Credo-M1 Crag OPs", "Incl. Langford 755m & Alvord S"], C_PURPLE, C_BG_PURPLE, C_PURPLE_DARK, [(-38, 12), (-38, 36), (-6, -54)], font_size=9.0, pad_x=4.2, pad_y=1.9)

    dism_pts_p07 = [(p[0], p[1]) for p in dism_queue]
    ax_fse, ay_fse = _med_xy(dism_pts_p07 or ech_pts["FSE"], (543500.0, 3910000.0))
    placer.place(c, ax_fse, ay_fse, ["EA Razish (Choke) · PL FEBA", f"{dism_h0} Dismount Sq + TM-62M"], C_EMERALD_DARK, C_BG_EMERALD, C_EMERALD_DARK, [(-164, -84), (-164, -104), (-154, 78)], font_size=9.1, pad_x=4.4, pad_y=2.0)

    c.restoreState()  # End map clip

    # Frame & Crisp 9.5 pt UTM Ticks
    c.setStrokeColor(C_SLATE_DARK)
    c.setLineWidth(1.1)
    c.rect(map_x0, map_y0, map_w, map_h, stroke=1, fill=0)

    c.setFont("Helvetica-Bold", 9.5)
    c.setFillColor(C_SLATE)
    for n_km in range(3895, 3936, 5):
        _, py = utm_to_pt(xmin, n_km * 1000.0)
        c.line(map_x0 - 3.5, py, map_x0, py)
        c.drawRightString(map_x0 - 5.5, py - 3.2, str(n_km))
    for e_km in range(530, 565, 5):
        px, _ = utm_to_pt(e_km * 1000.0, ymin)
        c.line(px, map_y0 - 3.5, px, map_y0)
        c.drawCentredString(px, map_y0 - 13.8, f"E {e_km}")

    # Crisp 2-Row Bottom Key (9.0 pt bold -> 8.60 pt effective printed, dynamically spaced!)
    ly1, ly2 = 22.0, 8.0
    lx = 10.0
    fs_k = 9.0
    c.setFont("Helvetica-Bold", fs_k)

    r1_items = [
        ("C2", "BDE_FWD_CP", "Fwd CP / TOC", C_NAVY),
        ("RADAR", "ZOOPARK_1M_CBR", "Zoopark / Snow Dr.", C_NAVY),
        ("ADA_C2", "SA19_SHORAD_S19P3", "SA-17/SA-19 / Dog Ear", C_NAVY),
        ("GCS_EW", "ORLAN_GCS_LEER3", "Orlan / EW", C_NAVY),
        ("CREDO_OP", "CREDO_M1_OP_1", "Credo-M1 OP", C_PURPLE_DARK),
    ]
    cur_x = lx
    for cat_i, nid_i, lbl_i, fg_i in r1_items:
        _draw_c2_symbol(c, cur_x + 4.5, ly1 + 3.4, cat_i, nid_i, True, scale=0.84)
        c.setFont("Helvetica-Bold", fs_k)
        c.setFillColor(fg_i)
        c.drawString(cur_x + 12.0, ly1, lbl_i)
        cur_x += 12.0 + stringWidth(lbl_i, "Helvetica-Bold", fs_k) + 12.5

    # Row 2 (dynamically spaced at 9.0 pt bold!)
    cur_x = lx
    c.setFillColor(C_BLUE)
    c.rect(cur_x + 1.0, ly2 + 0.6, 6.6, 6.6, stroke=0, fill=1)
    c.setFont("Helvetica-Bold", fs_k)
    c.setFillColor(C_SLATE_DARK)
    t_r2_1 = "Tank (24th, 214th)"
    c.drawString(cur_x + 10.5, ly2, t_r2_1)
    cur_x += 10.5 + stringWidth(t_r2_1, "Helvetica-Bold", fs_k) + 16.0

    c.setFillColor(C_RED)
    c.circle(cur_x + 3.6, ly2 + 3.8, 3.2, stroke=0, fill=1)
    c.setFillColor(C_SLATE_DARK)
    t_r2_2 = "APC / BTR"
    c.drawString(cur_x + 10.0, ly2, t_r2_2)
    cur_x += 10.0 + stringWidth(t_r2_2, "Helvetica-Bold", fs_k) + 16.0

    c.setFillColor(C_EMERALD)
    ptk = c.beginPath()
    ptk.moveTo(cur_x + 4.0, ly2 + 7.6)
    ptk.lineTo(cur_x, ly2)
    ptk.lineTo(cur_x + 8.0, ly2)
    ptk.close()
    c.drawPath(ptk, stroke=0, fill=1)
    c.setFillColor(C_EMERALD_DARK)
    t_r2_3 = "Dismount Sq"
    c.drawString(cur_x + 11.0, ly2, t_r2_3)
    cur_x += 11.0 + stringWidth(t_r2_3, "Helvetica-Bold", fs_k) + 16.0

    c.saveState()
    c.setFillColorRGB(0.85, 0.47, 0.02, alpha=0.24)
    c.setStrokeColor(C_AMBER)
    c.setLineWidth(1.0)
    c.setDash([2.5, 1.5])
    c.rect(cur_x, ly2 + 0.3, 12.0, 7.0, stroke=1, fill=1)
    c.restoreState()
    c.setFillColor(C_SLATE_DARK)
    t_r2_4 = "Occupied PAA"
    c.drawString(cur_x + 15.0, ly2, t_r2_4)
    cur_x += 15.0 + stringWidth(t_r2_4, "Helvetica-Bold", fs_k) + 16.0

    c.saveState()
    c.setStrokeColor(C_AMBER)
    c.setLineWidth(1.5)
    c.setDash([3.2, 1.8])
    c.line(cur_x, ly2 + 3.8, cur_x + 14.0, ly2 + 3.8)
    c.restoreState()
    c.setFillColor(C_SLATE_DARK)
    c.drawString(cur_x + 17.0, ly2, "Tether / PL")

    c.showPage()
    c.save()
    return _pdf_bytes_to_png_and_audit(buf.getvalue(), out_png, dpi=DPI_OUT)


# ---------------------------------------------------------------------------
# PLATE 2: Dedicated Large-Font Sandwiched OOM Column Rulers (2900 x 940 px -> P08)
# ---------------------------------------------------------------------------
def render_column_rulers_large(data: dict[str, Any], out_png: Path) -> dict[str, Any]:
    """Render wide-format big-font (9-11 pt) v13 Sandwiched TC 7-100.2 Column Rulers for P08."""
    units = data.get("units", [])
    gates = normalize_defile_gates(data)
    t_grid = get_time_grid(data)
    sp_op_std = get_scenario_spacing(data, "OPORD_ECOA1", "standard")
    sp_ntc_std = get_scenario_spacing(data, "NTC_ECOA1", "standard")

    # True v13 TC 7-100.2 Sandwiched Order-of-March:
    # Recon -> 211th FSE -> [BDE Fwd CP] -> 212th APC -> [21 FA+Zoopark] -> [SA-17/Snow Drift/Dog Ear/Orlan GCS/Main TOC-IFC] -> 213th APC -> 214th TK -> Inter-BTG Gap -> 24th Tank BTG
    seg_defs: list[tuple[str, Any, Any, float, float, bool]] = [
        ("2nd/21st REC", lambda u: str(u.get("bn_id", "")).upper() in ("BN_2_REC", "CO_21_REC"), colors.HexColor("#0D9488"), 0.0, 0.0, False),
        ("211th FSE", lambda u: str(u.get("bn_id", "")).upper() in ("BN_211_APC", "CO_21_EN_AT"), colors.HexColor("#DC2626"), 0.0, 0.0, False),
        ("Fwd CP", None, colors.HexColor("#CA8A04"), 0.9, 1.3, True),
        ("212th APC", lambda u: str(u.get("bn_id", "")).upper() == "BN_212_APC", colors.HexColor("#EA580C"), 0.0, 0.0, False),
        ("FA + Zoopark", lambda u: str(u.get("bn_id", "")).upper() == "BN_21_FA", colors.HexColor("#0284C7"), 0.0, 0.0, True),
        ("AD/EW + TOC", lambda u: str(u.get("bn_id", "")).upper() == "BN_21_AD_EW", colors.HexColor("#9333EA"), 1.1, 1.6, True),
        ("213th APC", lambda u: str(u.get("bn_id", "")).upper() == "BN_213_APC", colors.HexColor("#E11D48"), 0.0, 0.0, False),
        ("214th TK", lambda u: str(u.get("bn_id", "")).upper() == "BN_214_TK", colors.HexColor("#6D28D9"), 0.0, 0.0, False),
        ("24th Tank BTG (5 BNs)", lambda u: str(u.get("btg_id", "")).upper() == "BTG_24_TANK" or str(u.get("bn_id", "")).upper().startswith("BN_24"), colors.HexColor("#1D4ED8"), 0.0, 0.0, False),
    ]

    segs_info: list[tuple[str, int, int, float, float, Any, bool]] = []
    for lbl, fn, col, add_std, add_disp, is_c2_core in seg_defs:
        if fn is None:
            # Explicit BDE Fwd CP tactical command group (3 armored C2 vehs sandwiched behind FSE)
            segs_info.append((lbl, 3, 3, add_std, add_disp, col, is_c2_core))
        else:
            grp = [u for u in units if fn(u)]
            scnt = sum(int(u.get("veh_count", 0)) for u in grp)
            gcnt = sum(int(u["ground_veh_count"]) if u.get("ground_veh_count") is not None else int(u.get("veh_count", 0)) for u in grp)
            l_std = sum(float(u.get("standard_len_km", 0.0) or 0.0) for u in grp) + add_std
            l_disp = sum(float(u.get("dispersed_len_km", 0.0) or 0.0) for u in grp) + add_disp
            segs_info.append((lbl, scnt, gcnt, l_std, l_disp, col, is_c2_core))

    def build_ruler_layout(mode: str, bn_gap_km: float, inter_btg_km: float, speed_kmh: float) -> tuple[list[tuple[str, float, float, Any, int, bool]], float, float]:
        blocks: list[tuple[str, float, float, Any, int, bool]] = []
        cursor = 0.0
        for idx_s, (lbl, scnt, gcnt, l_std, l_disp, col, is_c2_core) in enumerate(segs_info):
            if scnt <= 0:
                continue
            if mode == "dispersed":
                seg_len_km = max(1.2, l_disp)
            elif mode == "standard":
                seg_len_km = max(0.85, l_std)
            else:
                seg_len_km = max(0.50, l_std * 0.45)
            blocks.append((lbl, cursor, cursor + seg_len_km, col, gcnt, is_c2_core))
            cursor += seg_len_km
            if idx_s < len(segs_info) - 1:
                if idx_s == len(segs_info) - 2:
                    cursor += inter_btg_km
                elif lbl == "Fwd CP" or (idx_s + 1 < len(segs_info) and segs_info[idx_s + 1][0] == "Fwd CP"):
                    cursor += bn_gap_km * 0.45
                else:
                    cursor += bn_gap_km
        return blocks, cursor, (cursor / max(6.0, speed_kmh)) * 60.0

    sc_op1_r = data.get("scenarios", {}).get("OPORD_ECOA1", {})
    op_con_r = float(sc_op1_r.get("razish_or_whale_contact_min", 248.0) or 248.0)
    idx_op_r = get_time_index(t_grid, op_con_r)
    live_inter_op = float(get_col_stat_at(sp_op_std, idx_op_r).get("main_to_2ech_km", 11.5) or 11.5)
    r_disp = build_ruler_layout("dispersed", bn_gap_km=1.0, inter_btg_km=max(13.5, round(live_inter_op + 2.0, 1)), speed_kmh=26.0)
    r_std = build_ruler_layout("standard", bn_gap_km=0.75, inter_btg_km=live_inter_op, speed_kmh=24.0)
    r_jam = build_ruler_layout("jam", bn_gap_km=0.25, inter_btg_km=2.0, speed_kmh=11.0)

    max_km_axis = max(75.0, math.ceil(r_disp[1] / 5.0) * 5.0)
    tight_comps = [float(g.get("compression_ratio", 2.0)) for g in gates if float(g.get("width_m", 400)) <= 220.0]
    c_lo = min(tight_comps) if tight_comps else 1.9
    c_hi = max(tight_comps) if tight_comps else 2.4

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(RULERS_W_PT, RULERS_H_PT))
    c.setFillColor(C_WHITE)
    c.rect(0, 0, RULERS_W_PT, RULERS_H_PT, stroke=0, fill=1)

    bar_x0 = 244.0
    bar_x1 = RULERS_W_PT - 16.0
    bar_w = bar_x1 - bar_x0

    def km_to_x(km_v: float) -> float:
        return bar_x0 + (km_v / max_km_axis) * bar_w

    # Vertical gridlines every 5 km + BIG 9.4-10.2 pt ticks (1:1 print scale @ 3900x1150 px!)
    grid_top = RULERS_H_PT - 18.0
    grid_bot = 56.0
    c.saveState()
    for km_tick in range(0, int(max_km_axis) + 1, 5):
        gx = km_to_x(float(km_tick))
        is_maj = (km_tick % 10 == 0)
        c.setStrokeColor(C_BORDER if is_maj else C_BORDER_LIGHT)
        c.setLineWidth(1.0 if is_maj else 0.55)
        c.line(gx, grid_bot, gx, grid_top)
        c.setFont("Helvetica-Bold" if is_maj else "Helvetica", 10.2 if is_maj else 9.4)
        c.setFillColor(C_NAVY if is_maj else C_SLATE_MID)
        c.drawCentredString(gx, grid_bot - 15.0, f"{km_tick} km")
    c.restoreState()

    rulers = [
        ("DISPERSED (100m / 500m)", "Air/Arty Survivability @ 26 km/h", r_disp, 236.0, C_BLUE, False),
        ("STANDARD (50m / 300m)", "Doctrinal March @ 24 km/h", r_std, 152.0, C_ORANGE, False),
        ("DEFILE JAM (<200m -> 24m)", "Accordion Squeeze @ 11 km/h", r_jam, 70.0, C_RED_DARK, True),
    ]
    bar_h = 47.0
    for r_idx, (r_title, r_sub, (blocks, tot_km, pass_min), by, accent_c, is_jam) in enumerate(rulers):
        lx, lw = 10.0, 224.0
        c.setFillColor(C_BG_ROSE if is_jam else C_BG_STRIPE)
        c.setStrokeColor(accent_c if is_jam else C_BORDER)
        c.setLineWidth(1.15 if is_jam else 0.85)
        c.roundRect(lx, by - 5.0, lw, bar_h + 11.0, 3.5, stroke=1, fill=1)
        c.setFillColor(accent_c)
        c.rect(lx, by - 5.0, 5.5, bar_h + 11.0, stroke=0, fill=1)
        c.setFont("Helvetica-Bold", 11.6)
        c.setFillColor(C_NAVY)
        c.drawString(lx + 11.5, by + 35.0, r_title)
        c.setFont("Helvetica", 9.6)
        c.setFillColor(C_SLATE_MID)
        c.drawString(lx + 11.5, by + 19.5, r_sub)
        c.setFont("Helvetica-Bold", 11.0)
        c.setFillColor(accent_c)
        c.drawString(lx + 11.5, by + 3.0, f"{tot_km:.1f} km  |  Pass: {int(round(pass_min))} min")

        c.setStrokeColor(C_BORDER)
        c.setLineWidth(1.4)
        c.line(bar_x0, by + bar_h * 0.5, km_to_x(tot_km), by + bar_h * 0.5)

        prev_end_x: float | None = None
        core_x0, core_x1 = 9999.0, -1.0
        for idx_b, (lbl, s_km, e_km, bcol, vc, is_c2_core) in enumerate(blocks):
            bx0, bx1 = km_to_x(s_km), km_to_x(e_km)
            bw_seg = max(8.0, bx1 - bx0)
            if lbl in ("FA + Zoopark", "AD/EW + TOC"):
                core_x0 = min(core_x0, bx0)
                core_x1 = max(core_x1, bx1)

            if prev_end_x is not None and (bx0 - prev_end_x) >= 42.0:
                gap_km = s_km - blocks[idx_b - 1][2]
                ym = by + bar_h * 0.5
                c.saveState()
                c.setStrokeColor(C_AMBER)
                c.setLineWidth(1.9)
                c.setDash([4.2, 2.5])
                c.line(prev_end_x + 2, ym, bx0 - 2, ym)
                c.restoreState()
                c.setFont("Helvetica-Bold", 10.4)
                c.setFillColor(colors.HexColor("#92400E"))
                c.drawCentredString((prev_end_x + bx0) * 0.5, by + bar_h + 6.5, f"Inter-BTG Gap: {gap_km:.1f} km")

            c.setFillColor(bcol)
            if is_c2_core and not is_jam:
                c.setStrokeColor(colors.HexColor("#FACC15"))
                c.setLineWidth(1.8)
            else:
                c.setStrokeColor(C_RED_DARK if is_jam else C_WHITE)
                c.setLineWidth(1.15 if is_jam else 1.0)
            c.roundRect(bx0, by, bw_seg, bar_h, 3.0, stroke=1, fill=1)

            seg_km = e_km - s_km
            full_lbl = f"{lbl} ({seg_km:.1f}k)"
            if lbl.startswith("2nd"):
                short_lbl = "REC"
            elif lbl == "Fwd CP":
                short_lbl = "CP"
            elif lbl.startswith("FA +"):
                short_lbl = "FA/Zpk"
            elif lbl.startswith("AD/EW"):
                short_lbl = "AD/TOC"
            elif lbl.startswith("24th"):
                short_lbl = "24th TK"
            else:
                short_lbl = lbl.split()[0]

            if bw_seg >= stringWidth(full_lbl, "Helvetica-Bold", 10.5) + 9.0:
                c.setFont("Helvetica-Bold", 10.5)
                c.setFillColor(C_WHITE)
                c.drawCentredString(bx0 + bw_seg * 0.5, by + 26.5, full_lbl)
                c.setFont("Helvetica-Bold", 9.6)
                c.drawCentredString(bx0 + bw_seg * 0.5, by + 10.0, f"{vc} veh")
            elif bw_seg >= stringWidth(lbl, "Helvetica-Bold", 10.0) + 6.0:
                c.setFont("Helvetica-Bold", 10.0)
                c.setFillColor(C_WHITE)
                c.drawCentredString(bx0 + bw_seg * 0.5, by + 26.5, lbl)
                c.setFont("Helvetica-Bold", 9.4)
                c.drawCentredString(bx0 + bw_seg * 0.5, by + 10.0, f"{vc}v")
            elif bw_seg >= stringWidth(short_lbl, "Helvetica-Bold", 9.2) + 3.5:
                c.setFont("Helvetica-Bold", 9.2)
                c.setFillColor(C_WHITE)
                c.drawCentredString(bx0 + bw_seg * 0.5, by + 19.5, short_lbl)
            elif bw_seg >= 16.0 and lbl.startswith("FA"):
                c.setFont("Helvetica-Bold", 9.0)
                c.setFillColor(C_WHITE)
                c.drawCentredString(bx0 + bw_seg * 0.5, by + 19.5, "FA")
            prev_end_x = bx1

        # Top Gold Callout Bracket above Dispersed Ruler highlighting the Sandwiched Enabler Core!
        if r_idx == 0 and core_x1 > core_x0:
            br_y = by + bar_h + 4.5
            c.saveState()
            c.setStrokeColor(colors.HexColor("#B45309"))
            c.setLineWidth(1.5)
            c.line(core_x0, br_y, core_x0, br_y + 5.5)
            c.line(core_x0, br_y + 5.5, core_x1, br_y + 5.5)
            c.line(core_x1, br_y, core_x1, br_y + 5.5)
            bt_txt = "SANDWICHED CORE: Fwd CP | FA+Zoopark | SA-17/Snow Drift/Dog Ear | Orlan+TOC"
            c.setFont("Helvetica-Bold", 9.8)
            c.setFillColor(colors.HexColor("#92400E"))
            c.drawString(bar_x0 + 4.0, br_y + 11.0, bt_txt)
            c.restoreState()

        end_x = km_to_x(tot_km)
        if is_jam:
            jam_txt = f"SINGLE-FILE <200m FUNNEL ({tot_km:.1f} km, {int(round(pass_min))}m PASS) -> {c_lo:.1f}-{c_hi:.1f}x DENSITY SPIKE (PRIME FIRES)"
            jw = stringWidth(jam_txt, "Helvetica-Bold", 10.6) + 20.0
            jx = min(bar_x1 - jw, end_x + 14.0)
            c.setFillColor(C_BG_ROSE)
            c.setStrokeColor(C_RED)
            c.setLineWidth(1.4)
            c.roundRect(jx, by + 6.0, jw, 35.0, 3.5, stroke=1, fill=1)
            c.setFont("Helvetica-Bold", 10.6)
            c.setFillColor(C_RED_DARK)
            c.drawString(jx + 10.0, by + 19.5, jam_txt)
        elif accent_c == C_ORANGE:
            pb_l1 = "3-CO PARALLEL PRE-BATTLE + SANDWICHED C2 / PAA PEEL"
            pb_l2 = "1.5-4.2 km Wide Bowls -> Cuts Depth ~3x; Enablers Peel Off-Axis"
            pw = max(stringWidth(pb_l1, "Helvetica-Bold", 10.2), stringWidth(pb_l2, "Helvetica-Bold", 9.8)) + 20.0
            px_b = max(end_x + 12.0, min(bar_x1 - pw, end_x + 16.0))
            if px_b + pw > bar_x1:
                pw = bar_x1 - px_b
            c.setFillColor(C_BG_CYAN)
            c.setStrokeColor(C_TEAL)
            c.setLineWidth(1.35)
            c.roundRect(px_b, by + 2.5, pw, 42.0, 3.5, stroke=1, fill=1)
            c.setFont("Helvetica-Bold", 10.2)
            c.setFillColor(colors.HexColor("#115E59"))
            c.drawString(px_b + 10.0, by + 27.0, truncate_text(pb_l1, "Helvetica-Bold", 10.2, pw - 16.0))
            c.setFont("Helvetica-Bold", 9.8)
            c.setFillColor(C_SLATE_DARK)
            c.drawString(px_b + 10.0, by + 10.0, truncate_text(pb_l2, "Helvetica-Bold", 9.8, pw - 16.0))

    # Bottom Echelon & Sandwiched C2 Key Strip (9.2 pt bold across 1103 pt -> ZERO right-edge clip!)
    c.setFillColor(C_BG_STRIPE)
    c.setStrokeColor(C_BORDER)
    c.setLineWidth(0.75)
    c.roundRect(10.0, 7.0, RULERS_W_PT - 20.0, 26.0, 3.0, stroke=1, fill=1)
    kx, ky = 18.0, 16.2
    c.setFont("Helvetica-Bold", 9.4)
    c.setFillColor(C_SLATE_MID)
    c.drawString(kx, ky, "v23 OOM:")
    kx += 54.0
    key_short_map = {
        "2nd/21st REC": "2nd+21st REC",
        "211th FSE": "211 FSE",
        "Fwd CP": "Fwd CP",
        "212th APC": "212 APC",
        "FA + Zoopark": "FA+Zpk",
        "AD/EW + TOC": "AD/EW+TOC",
        "213th APC": "213 APC",
        "214th TK": "214 TK",
        "24th Tank BTG (5 BNs)": "24th TK",
    }
    for lbl, scnt, gcnt, _, _, col, is_c2_core in segs_info:
        c.setFillColor(col)
        c.setStrokeColor(colors.HexColor("#FACC15") if is_c2_core else col)
        c.setLineWidth(1.15 if is_c2_core else 0.5)
        c.rect(kx, ky - 0.5, 9.0, 8.5, stroke=1, fill=1)
        c.setFont("Helvetica-Bold", 9.2)
        c.setFillColor(C_SLATE_DARK)
        sk = key_short_map.get(lbl, lbl)
        txt = f"{sk} ({gcnt}v)"
        c.drawString(kx + 11.5, ky, txt)
        kx += stringWidth(txt, "Helvetica-Bold", 9.2) + 21.0

    c.showPage()
    c.save()
    return _pdf_bytes_to_png_and_audit(buf.getvalue(), out_png, dpi=DPI_OUT)


# ---------------------------------------------------------------------------
# PLATE 3: NEW Horizontal Gate-by-Gate Order-of-March Accordion Strip (2900 x 1060 px)
# ---------------------------------------------------------------------------
def render_gate_accordion_v13(data: dict[str, Any], out_png: Path) -> dict[str, Any]:
    """Render 6-row Horizontal Gate-by-Gate Order-of-March Accordion Strip from v13 ``accordion_snapshots``."""
    sc_op1 = data.get("scenarios", {}).get("OPORD_ECOA1", {})
    acc = sc_op1.get("accordion_snapshots") or {}
    gate_bands = acc.get("gate_bands", [])
    blocks_meta = acc.get("blocks_meta", [])
    snapshots = acc.get("snapshots", {})
    key_times = acc.get("key_times_min") or [60, 120, 180, 240, 270, 330]
    max_km = float(acc.get("corridor_max_km", 52.0) or 52.0)

    meta_by_id = {str(b["id"]): b for b in blocks_meta}

    # Assign each of the 18 blocks to 1 of 4 clean sub-lanes per time row (ZERO bar collision!):
    #   lane 0: Recon & Lead FSE        (2 REC, 21 REC, 211 FSE, 21 EN/AT)
    #   lane 1: Main Body & CAR         (212 APC, 213 APC, 214 CAR)
    #   lane 2: Sandwiched C2/FA/AD/EW  (BDE Fwd CP, 21 FA+Zoopark, SA-17/Snow Drift, Dog Ear, Orlan, Main TOC)
    #   lane 3: 2nd-Echelon 24th Tank   (241 TK, 242 TK, 243 TK, 24 Mech, 24 FA/AD)
    def _block_lane(bid: str) -> int:
        if bid in ("BN_2_REC", "CO_21_REC", "BN_211_APC", "CO_21_EN_AT"):
            return 0
        if bid in ("BN_212_APC", "BN_213_APC", "BN_214_TK"):
            return 1
        bm = meta_by_id.get(bid, {})
        grp = str(bm.get("group", "")).upper()
        if grp in ("C2_CORE", "ENABLER_CORE"):
            return 2
        return 3

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(ACCORDION_W_PT, ACCORDION_H_PT))
    c.setFillColor(C_WHITE)
    c.rect(0, 0, ACCORDION_W_PT, ACCORDION_H_PT, stroke=0, fill=1)

    plot_x0 = 172.0
    plot_x1 = ACCORDION_W_PT - 16.0
    plot_w = plot_x1 - plot_x0
    plot_y0 = 56.0
    plot_y1 = ACCORDION_H_PT - 38.0  # 422.80 pt -> 366.80 pt for 6 rows (~61.1 pt/row, 13.4 pt/sub-lane!)
    plot_h = plot_y1 - plot_y0

    def s_to_x(s_km: float) -> float:
        return plot_x0 + (max(0.0, min(max_km, s_km)) / max_km) * plot_w

    # 1. Shaded Vertical Gate & Bowl Columns + Big 10.0 pt Top Header Pills
    for gb in gate_bands:
        s0, s1 = float(gb.get("s_start_km", 0.0)), float(gb.get("s_end_km", 0.0))
        gx0, gx1 = s_to_x(s0), s_to_x(s1)
        is_n = bool(gb.get("is_narrow"))
        c.saveState()
        if is_n:
            c.setFillColorRGB(0.86, 0.15, 0.15, alpha=0.14)
            c.rect(gx0, plot_y0, gx1 - gx0, plot_h, stroke=0, fill=1)
            c.setStrokeColorRGB(0.86, 0.15, 0.15, alpha=0.55)
            c.setLineWidth(1.0)
            c.setDash([3.5, 2.2])
            c.line(gx0, plot_y0, gx0, plot_y1)
            c.line(gx1, plot_y0, gx1, plot_y1)
        else:
            c.setFillColorRGB(0.05, 0.58, 0.53, alpha=0.075)
            c.rect(gx0, plot_y0, gx1 - gx0, plot_h, stroke=0, fill=1)
            c.setStrokeColorRGB(0.05, 0.58, 0.53, alpha=0.28)
            c.setLineWidth(0.65)
            c.line(gx0, plot_y0, gx0, plot_y1)
            c.line(gx1, plot_y0, gx1, plot_y1)
        c.restoreState()

        glbl = sanitize_s2_text(gb.get("short") or gb.get("label", "Gate"))
        pw = max(gx1 - gx0, stringWidth(glbl, "Helvetica-Bold", 9.8) + 12.0)
        cx_g = (gx0 + gx1) * 0.5
        px_g = max(plot_x0, min(plot_x1 - pw, cx_g - pw * 0.5))
        c.saveState()
        c.setFillColor(C_RED_DARK if is_n else colors.HexColor("#115E59"))
        c.roundRect(px_g, plot_y1 + 7.5, pw, 22.0, 3.2, stroke=0, fill=1)
        c.setFont("Helvetica-Bold", 9.8)
        c.setFillColor(C_WHITE)
        c.drawCentredString(px_g + pw * 0.5, plot_y1 + 14.5, glbl)
        c.restoreState()

    # Vertical 5 km ticks & BIG 9.4-10.2 pt bottom X-axis
    c.saveState()
    for km_t in range(0, int(max_km) + 1, 5):
        tx = s_to_x(float(km_t))
        c.setStrokeColor(C_BORDER_LIGHT)
        c.setLineWidth(0.55)
        c.line(tx, plot_y0, tx, plot_y1)
        is_maj_k = (km_t % 10 == 0)
        c.setFont("Helvetica-Bold" if is_maj_k else "Helvetica", 10.0 if is_maj_k else 9.2)
        c.setFillColor(C_NAVY if is_maj_k else C_SLATE_MID)
        c.drawCentredString(tx, plot_y0 - 14.5, f"{km_t} km")
    c.restoreState()

    c.setFont("Helvetica-Bold", 10.6)
    c.setFillColor(C_NAVY)
    c.drawString(12.0, plot_y1 + 14.5, "TIME / PHASE (4-LANE)")

    # 2. Six Stacked Horizontal Time Rows (4 spacious 13.4 pt sub-lanes per row -> >= 9.0 pt text!)
    n_rows = len(key_times)
    row_h = plot_h / max(1, n_rows)
    sub_h = (row_h - 8.5) / 4.0  # ~13.15 pt per crisp micro-lane!

    mode_border = {
        "DEFILE_JAM": (C_RED_DARK, 1.85, False),
        "PAA_SET": (C_NAVY, 1.4, True),
        "PRE_BATTLE": (C_AMBER, 1.35, False),
        "BATTLE": (C_EMERALD_DARK, 1.5, False),
        "MARCH": (C_WHITE, 0.8, False),
    }

    short_code_map = {
        "BN_2_REC": "2 REC",
        "CO_21_REC": "21 REC",
        "BN_211_APC": "211 FSE",
        "CO_21_EN_AT": "21 EN",
        "BDE_FWD_CP": "Fwd CP",
        "BN_212_APC": "212 APC",
        "BN_21_FA_ZOOPARK": "21 FA+Zpk",
        "SA17_SNOW_DRIFT": "SA17",
        "DOG_EAR_SHORAD": "DogEar",
        "ORLAN_GCS_LEER3": "Orlan",
        "BDE_MAIN_TOC_IFC": "TOC",
        "BN_213_APC": "213 APC",
        "BN_214_TK": "214 CAR",
        "BN_241_TK": "241 TK",
        "BN_242_TK": "242 TK",
        "BN_243_TK": "243 TK",
        "BN_24_MECH": "24 Mech",
        "BN_24_SPT": "24 FA/AD",
    }

    for r_i, t_key in enumerate(key_times):
        sn = snapshots.get(str(int(t_key))) or snapshots.get(str(t_key)) or {}
        h_lbl = str(sn.get("h_label") or fmt_h_time(float(t_key)))
        blks = sn.get("blocks", [])

        row_y1 = plot_y1 - r_i * row_h
        row_y0 = row_y1 - row_h

        if r_i % 2 == 1:
            c.setFillColorRGB(0.95, 0.97, 0.99, alpha=0.45)
            c.rect(plot_x0, row_y0, plot_w, row_h, stroke=0, fill=1)
        c.setStrokeColor(C_BORDER)
        c.setLineWidth(0.9)
        c.line(plot_x0, row_y0, plot_x1, row_y0)

        jam_blks = [b for b in blks if b.get("mode") == "DEFILE_JAM"]
        paa_blks = [b for b in blks if b.get("mode") == "PAA_SET"]
        bat_blks = [b for b in blks if b.get("mode") == "BATTLE"]
        max_comp = max((float(b.get("compression_ratio", 1.0) or 1.0) for b in blks if b.get("s_head_km") is not None and float(b["s_head_km"]) >= 0), default=1.0)

        if jam_blks:
            row_accent, row_bg = C_RED_DARK, C_BG_ROSE
            row_sub = f"JAM: {len(jam_blks)} blks ({max_comp:.1f}x)"
        elif bat_blks:
            row_accent, row_bg = C_EMERALD_DARK, C_BG_EMERALD
            row_sub = f"BATTLE ({len(bat_blks)}) | PAA ({len(paa_blks)})"
        else:
            row_accent, row_bg = C_BLUE, C_BG_STRIPE
            row_sub = f"MARCH ({len([b for b in blks if b.get('s_head_km') is not None and float(b['s_head_km']) >= 0])} active)"

        lx, lw = 10.0, plot_x0 - 20.0
        c.setFillColor(row_bg)
        c.setStrokeColor(row_accent if jam_blks else C_BORDER)
        c.setLineWidth(1.2 if jam_blks else 0.85)
        c.roundRect(lx, row_y0 + 3.5, lw, row_h - 7.0, 3.2, stroke=1, fill=1)
        c.setFillColor(row_accent)
        c.rect(lx, row_y0 + 3.5, 5.2, row_h - 7.0, stroke=0, fill=1)
        c.setFont("Helvetica-Bold", 12.0)
        c.setFillColor(C_NAVY)
        c.drawString(lx + 11.0, row_y1 - 22.0, h_lbl)
        c.setFont("Helvetica-Bold", 9.6)
        c.setFillColor(row_accent)
        c.drawString(lx + 11.0, row_y0 + 11.5, truncate_text(row_sub, "Helvetica-Bold", 9.6, lw - 16.0))

        for ln_i in (1, 2, 3):
            ly_g = row_y1 - 2.6 - ln_i * (sub_h + 1.1)
            c.setStrokeColorRGB(0.82, 0.86, 0.91, alpha=0.45)
            c.setLineWidth(0.4)
            c.line(plot_x0, ly_g, plot_x1, ly_g)

        lane_items: dict[int, list[dict[str, Any]]] = {0: [], 1: [], 2: [], 3: []}
        for b in blks:
            sh = b.get("s_head_km")
            st = b.get("s_tail_km")
            if sh is None or st is None or float(sh) < 0.0:
                continue
            bid_c = str(b["id"])
            lane_items[_block_lane(bid_c)].append(b)

        fs_bar = 9.2
        for ln_i in (0, 1, 2, 3):
            ly0 = row_y1 - 2.6 - (ln_i + 1) * sub_h - ln_i * 1.1
            items_sorted = sorted(lane_items[ln_i], key=lambda item: float(item["s_tail_km"]))

            # Precompute exact pixel geometry for every bar in this sub-lane
            bar_records: list[dict[str, Any]] = []
            for b in items_sorted:
                bid = str(b["id"])
                bm = meta_by_id.get(bid, {})
                bcol = safe_hex_color(bm.get("color"), C_RED)
                is_c2 = str(bm.get("group", "")).upper() == "C2_CORE"
                slbl = short_code_map.get(bid, sanitize_s2_text(bm.get("short", bid)))
                s_tail = float(b["s_tail_km"])
                s_head = float(b["s_head_km"])
                mode = str(b.get("mode", "MARCH")).upper()
                comp = float(b.get("compression_ratio", 1.0) or 1.0)
                bx0 = s_to_x(min(s_tail, s_head))
                bx1 = s_to_x(max(s_tail, s_head))
                bw_b = max(9.0, bx1 - bx0)
                if bx0 + bw_b > plot_x1:
                    bx0 = plot_x1 - bw_b
                    bx1 = plot_x1
                else:
                    bx1 = bx0 + bw_b
                is_fa_paa_bg = (bid == "BN_21_FA_ZOOPARK" and mode == "PAA_SET")
                bar_records.append({
                    "bid": bid,
                    "bcol": bcol,
                    "is_c2": is_c2,
                    "slbl": slbl,
                    "mode": mode,
                    "comp": comp,
                    "bx0": bx0,
                    "bx1": bx1,
                    "bw": bw_b,
                    "is_fa_paa_bg": is_fa_paa_bg,
                })

            # PASS 1: Draw ALL bars first (FA PAA background span first, then widest -> narrowest so narrow jams/C2 stay visible!)
            pass1_order = sorted(
                bar_records,
                key=lambda r: (0 if r["is_fa_paa_bg"] else 1, -r["bw"]),
            )
            for rec in pass1_order:
                bd_col, bd_w, bd_dash = mode_border.get(rec["mode"], (C_WHITE, 0.8, False))
                c.saveState()
                if rec["is_fa_paa_bg"]:
                    c.setFillColorRGB(rec["bcol"].red, rec["bcol"].green, rec["bcol"].blue, alpha=0.28)
                else:
                    c.setFillColor(rec["bcol"])
                c.setStrokeColor(bd_col)
                c.setLineWidth(bd_w)
                if bd_dash:
                    c.setDash([2.8, 1.8])
                c.roundRect(rec["bx0"], ly0, rec["bw"], sub_h, 2.0, stroke=1, fill=1)
                c.restoreState()

            # PASS 2: Draw ALL labels strictly ON TOP of ALL bars (ZERO bar-over-text slicing, ZERO text overlaps!)
            placed_lbl_ranges: list[tuple[float, float]] = []

            def _lbl_free(lx0: float, lx1: float) -> bool:
                return (
                    lx0 >= plot_x0 + 1.0
                    and lx1 <= plot_x1 - 1.0
                    and not any(not (lx1 + 2.2 < r0 or lx0 - 2.2 > r1) for r0, r1 in placed_lbl_ranges)
                )

            def _bar_obstructed(rec_in: dict[str, Any], lx0: float, lx1: float) -> bool:
                """True if another narrower bar drawn on top of rec_in overlaps [lx0, lx1]."""
                for ob in bar_records:
                    if ob is rec_in or ob["is_fa_paa_bg"]:
                        continue
                    if ob["bw"] < rec_in["bw"] and not (lx1 < ob["bx0"] or lx0 > ob["bx1"]):
                        return True
                return False

            # Priority: C2/DEFILE_JAM/narrow bars first, FA PAA span chip right after, then wider bars!
            pass2_order = sorted(
                bar_records,
                key=lambda r: (
                    0 if r["is_c2"] else (1 if r["mode"] == "DEFILE_JAM" else (3 if r["is_fa_paa_bg"] else 2)),
                    r["bx0"],
                ),
            )
            for rec in pass2_order:
                slbl = rec["slbl"]
                bcol = rec["bcol"]
                bx0, bx1, bw_b = rec["bx0"], rec["bx1"], rec["bw"]
                tag_full = f"{slbl} {rec['comp']:.1f}x" if (rec["mode"] == "DEFILE_JAM" and rec["comp"] >= 1.75) else slbl
                fg_inline = C_NAVY if (rec["is_c2"] or rec["is_fa_paa_bg"]) else C_WHITE

                # Special crisp adjacent chip for translucent FA PAA span
                if rec["is_fa_paa_bg"]:
                    fa_txt = "FA+Zpk"
                    tw_f = stringWidth(fa_txt, "Helvetica-Bold", fs_bar) + 5.5
                    for fx_cand in (bx1 + 2.5, bx0 - tw_f - 2.5, bx0 + 3.0, bx1 - tw_f - 3.0):
                        if _lbl_free(fx_cand, fx_cand + tw_f):
                            c.saveState()
                            c.setFillColorRGB(1.0, 1.0, 1.0, alpha=0.95)
                            c.setStrokeColor(bcol)
                            c.setLineWidth(0.85)
                            c.roundRect(fx_cand, ly0 + 0.5, tw_f, sub_h - 1.0, 1.8, stroke=1, fill=1)
                            c.setFont("Helvetica-Bold", fs_bar)
                            c.setFillColor(C_NAVY)
                            c.drawString(fx_cand + 2.7, ly0 + 3.0, fa_txt)
                            c.restoreState()
                            placed_lbl_ranges.append((fx_cand, fx_cand + tw_f))
                            break
                    continue

                # Try crisp inline text inside unobstructed center of bar first
                tw_full = stringWidth(tag_full, "Helvetica-Bold", fs_bar)
                tw_short = stringWidth(slbl, "Helvetica-Bold", fs_bar)
                placed_ok = False
                for txt_try, tw_try in ((tag_full, tw_full), (slbl, tw_short)):
                    cx_b = (bx0 + bx1) * 0.5
                    lx0, lx1 = cx_b - tw_try * 0.5 - 2.0, cx_b + tw_try * 0.5 + 2.0
                    if bw_b >= tw_try + 5.0 and _lbl_free(lx0, lx1) and not _bar_obstructed(rec, lx0, lx1):
                        c.setFont("Helvetica-Bold", fs_bar)
                        c.setFillColor(fg_inline)
                        c.drawCentredString(cx_b, ly0 + 3.0, txt_try)
                        placed_lbl_ranges.append((lx0, lx1))
                        placed_ok = True
                        break

                if placed_ok:
                    continue

                # Otherwise draw a high-contrast white-backed pill ON TOP of all bars in the nearest free slot!
                tw_p = tw_short + 5.5
                cx_b = (bx0 + bx1) * 0.5
                cand_xs = [
                    bx1 + 2.5,
                    bx0 - tw_p - 2.5,
                    cx_b - tw_p * 0.5,
                    bx1 - tw_p - 2.0,
                    bx0 + 2.0,
                    bx1 + 16.0,
                    bx0 - tw_p - 16.0,
                    bx1 + 34.0,
                    bx0 - tw_p - 34.0,
                ]
                for px_cand in cand_xs:
                    px_clamped = max(plot_x0 + 1.5, min(plot_x1 - tw_p - 1.5, px_cand))
                    if _lbl_free(px_clamped, px_clamped + tw_p):
                        c.saveState()
                        c.setFillColorRGB(1.0, 1.0, 1.0, alpha=0.96)
                        c.setStrokeColor(bcol)
                        c.setLineWidth(0.9)
                        c.roundRect(px_clamped, ly0 + 0.5, tw_p, sub_h - 1.0, 1.8, stroke=1, fill=1)
                        c.setFont("Helvetica-Bold", fs_bar)
                        c.setFillColor(C_NAVY)
                        c.drawString(px_clamped + 2.7, ly0 + 3.0, slbl)
                        c.restoreState()
                        placed_lbl_ranges.append((px_clamped, px_clamped + tw_p))
                        break

    # Outer plot frame
    c.setStrokeColor(C_SLATE_DARK)
    c.setLineWidth(1.2)
    c.rect(plot_x0, plot_y0, plot_w, plot_h, stroke=1, fill=0)

    # Bottom Legend Strip (9.6 pt bold across 1117 pt -> ZERO overlap, ZERO clip!)
    c.setFillColor(C_BG_STRIPE)
    c.setStrokeColor(C_BORDER)
    c.setLineWidth(0.75)
    c.roundRect(10.0, 7.0, ACCORDION_W_PT - 20.0, 26.0, 3.0, stroke=1, fill=1)
    kx, ky = 18.0, 16.0
    c.setFont("Helvetica-Bold", 9.6)
    c.setFillColor(C_NAVY)
    c.drawString(kx, ky, "4 LANES/ROW:  L1 Recon/FSE  |  L2 Main/CAR  |  L3 Sandwiched C2/FA/AD/EW  |  L4 2E 24th Tank")
    kx = 678.0
    for m_col, m_dash, m_lbl in [
        (C_RED_DARK, False, "DEFILE JAM (1.8-2.8x)"),
        (C_NAVY, True, "PAA / WADI SET"),
        (C_EMERALD_DARK, False, "BATTLE"),
    ]:
        c.saveState()
        c.setFillColor(C_WHITE)
        c.setStrokeColor(m_col)
        c.setLineWidth(1.65)
        if m_dash:
            c.setDash([3.0, 1.8])
        c.roundRect(kx, ky - 1.0, 13.0, 9.5, 1.5, stroke=1, fill=1)
        c.restoreState()
        c.setFont("Helvetica-Bold", 9.6)
        c.setFillColor(m_col)
        c.drawString(kx + 16.5, ky, m_lbl)
        kx += stringWidth(m_lbl, "Helvetica-Bold", 9.6) + 30.0

    c.showPage()
    c.save()
    return _pdf_bytes_to_png_and_audit(buf.getvalue(), out_png, dpi=DPI_OUT)


# ---------------------------------------------------------------------------
# PLATE 2: Dedicated Full-Page Dual Marey Diagram (2900 x 1320 px -> P09)
# ---------------------------------------------------------------------------
def render_dual_marey_fullpage(data: dict[str, Any], out_png: Path) -> dict[str, Any]:
    """Render full-page big-font (9.5-11.5 pt) Dual-Scenario Marey Time-Space Diagram for P09."""
    gates = normalize_defile_gates(data)
    t_grid = get_time_grid(data)
    meta = data.get("meta", {})
    scenarios = data.get("scenarios", {})
    sc_op1 = scenarios.get("OPORD_ECOA1", {})
    sc_ntc1 = scenarios.get("NTC_ECOA1", {})
    sp_op_std = get_scenario_spacing(data, "OPORD_ECOA1", "standard")
    op_contact = float(sc_op1.get("razish_or_whale_contact_min", 246.0) or 246.0)
    ntc_contact = float(sc_ntc1.get("razish_or_whale_contact_min", 160.0) or 160.0)
    t0_pen = sc_op1.get("t0_pl_penelope_min")
    idx_h0 = get_time_index(t_grid, op_contact)
    live_inter_op = float(get_col_stat_at(sp_op_std, idx_h0).get("main_to_2ech_km", 14.1) or 14.1)

    op_warn = int(round(float(scenarios.get("OPORD_ECOA1", {}).get("warning_lead_min", 156.0) or 156.0)))
    ntc_warn = int(round(float(scenarios.get("NTC_ECOA1", {}).get("warning_lead_min", 44.0) or 44.0)))
    warn_drop = max(0.0, (1.0 - ntc_warn / max(1.0, op_warn)) * 100.0)
    tight_c = [float(g.get("compression_ratio", 2.0)) for g in gates if float(g.get("width_m", 400)) <= 220.0]
    c_lo, c_hi = (min(tight_c), max(tight_c)) if tight_c else (1.9, 2.4)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(MAREY_W_PT, MAREY_H_PT))
    c.setFillColor(C_WHITE)
    c.rect(0, 0, MAREY_W_PT, MAREY_H_PT, stroke=0, fill=1)

    # Spacious full-width plot geometry with generous right margin so "H+4:00" never clips!
    plot_x0 = 154.0
    plot_x1 = MAREY_W_PT - 26.0  # 809.2 -> 655.2 pt plot width, 26 pt right margin for H+4:00!
    plot_y0 = 36.0
    plot_y1 = MAREY_H_PT - 12.0  # 368.16 -> 332.16 pt plot height!
    plot_w = plot_x1 - plot_x0
    plot_h = plot_y1 - plot_y0

    t_min_lo, t_min_hi = float(t_grid[0]), float(t_grid[-1])
    d_min_lo, d_max_hi = 0.0, 42.0

    def t_to_x(tv: float) -> float:
        return plot_x0 + ((tv - t_min_lo) / (t_min_hi - t_min_lo)) * plot_w

    def d_to_y(dv: float) -> float:
        return plot_y1 - ((dv - d_min_lo) / (d_max_hi - d_min_lo)) * plot_h

    # Shaded TAA NORTH -> PL PENELOPE Central Gap northern zone (0..9 km)
    y_pen = d_to_y(9.0)
    c.setFillColorRGB(0.96, 0.62, 0.04, alpha=0.10)
    c.rect(plot_x0, y_pen, plot_w, plot_y1 - y_pen, stroke=0, fill=1)

    # Horizontal Defile & Phase-Line Bands + BIG 9.2 pt Left Y-Axis Labels
    band_items: list[tuple[float, str, bool, float]] = [
        (0.8, "TAA NORTH 435 341", False, 0.6),
        (9.0, "PL PENELOPE (4m · 10m)", False, 0.6),
    ]
    for g in gates:
        xy = g.get("xy") or [0, 3910000]
        d_km = max(0.5, min(41.5, float(g["dist_from_n3934_km"]) if g.get("dist_from_n3934_km") is not None else (3934000.0 - float(xy[1])) / 1000.0))
        wm = float(g.get("width_m", 400.0))
        gname = sanitize_s2_text(g.get("short") or g.get("name", "Gate")).replace(" (200m)", "")
        if wm <= 220.0:
            gname = f"{gname} ({int(round(wm))}m)"
        band_items.append((d_km, gname, wm <= 220.0, 1.35 if wm <= 220.0 else 0.7))

    band_items.sort(key=lambda it: it[0])
    last_lbl_y = plot_y1 + 22.0
    for d_km, lbl, is_tight, bw_km in band_items:
        yc = d_to_y(d_km)
        bh_band = (bw_km / d_max_hi) * plot_h
        if "PENELOPE" in lbl:
            c.saveState()
            c.setStrokeColor(C_AMBER)
            c.setLineWidth(1.7)
            c.setDash([6, 3])
            c.line(plot_x0, yc, plot_x1, yc)
            c.restoreState()
        elif "TAA NORTH" in lbl:
            c.saveState()
            c.setStrokeColor(C_AMBER)
            c.setLineWidth(1.0)
            c.line(plot_x0, yc, plot_x1, yc)
            c.restoreState()
        elif is_tight:
            c.setFillColorRGB(0.86, 0.15, 0.15, alpha=0.14)
            c.rect(plot_x0, yc - bh_band * 0.5, plot_w, bh_band, stroke=0, fill=1)
            c.setStrokeColorRGB(0.86, 0.15, 0.15, alpha=0.45)
            c.setLineWidth(0.7)
            c.line(plot_x0, yc, plot_x1, yc)
        else:
            c.setFillColorRGB(0.28, 0.36, 0.48, alpha=0.07)
            c.rect(plot_x0, yc - bh_band * 0.5, plot_w, bh_band, stroke=0, fill=1)
            c.setStrokeColorRGB(0.39, 0.45, 0.55, alpha=0.35)
            c.setLineWidth(0.55)
            c.line(plot_x0, yc, plot_x1, yc)

        lbl_y = max(plot_y0 + 6.0, min(yc, last_lbl_y - 14.5))
        last_lbl_y = lbl_y
        is_hi = is_tight or ("PENELOPE" in lbl) or ("TAA NORTH" in lbl)
        c.setFont("Helvetica-Bold" if is_hi else "Helvetica", 9.0)
        c.setFillColor(C_RED_DARK if is_tight else (colors.HexColor("#92400E") if is_hi else C_SLATE_DARK))
        c.drawRightString(plot_x0 - 7.0, lbl_y - 3.0, truncate_text(f"{lbl} ({d_km:.0f}k)", "Helvetica-Bold", 9.0, 144.0))
        if abs(lbl_y - yc) > 2.5:
            c.setStrokeColor(C_BORDER)
            c.setLineWidth(0.6)
            c.line(plot_x0 - 5.0, lbl_y, plot_x0, yc)

    # Vertical Hourly Time Gridlines + BIG 9.8 pt X-Axis Ticks (H+0:00 = 211th FSE LD!)
    for tm in range(int(t_min_lo), int(t_min_hi) + 1, 30):
        gx = t_to_x(float(tm))
        is_hr, is_h0 = (tm % 60 == 0), (tm == 0)
        c.saveState()
        if is_h0:
            c.setStrokeColor(C_AMBER)
            c.setLineWidth(2.0)
            c.setDash([5, 2.5])
            c.line(gx, plot_y0, gx, plot_y1)
        elif is_hr:
            c.setStrokeColor(C_BORDER)
            c.setLineWidth(0.75)
            c.line(gx, plot_y0, gx, plot_y1)
        else:
            c.setStrokeColor(C_BORDER_LIGHT)
            c.setLineWidth(0.4)
            c.line(gx, plot_y0, gx, plot_y1)
        c.restoreState()
        if is_hr:
            c.setFont("Helvetica-Bold", 9.6)
            c.setFillColor(colors.HexColor("#B45309") if is_h0 else C_SLATE_DARK)
            c.drawCentredString(gx, plot_y0 - 14.5, "H+0 LD" if is_h0 else fmt_h_time(tm))

    # Vertical Key Event Guides: T+0 (PL PENELOPE), NTC Contact & OPORD Razish Contact (labels in wide-open bottom strip!)
    for ev_t, ev_col, ev_lbl in [
        (float(t0_pen) if t0_pen is not None else 48.0, C_SKY, "T+0 PEN (H+0:48)"),
        (ntc_contact, C_CYAN, f"NTC HIT {fmt_h_time(ntc_contact)}"),
        (op_contact, C_RED, f"OPORD HIT {fmt_h_time(op_contact)}"),
    ]:
        if t_min_lo <= ev_t <= t_min_hi:
            ex_l = t_to_x(ev_t)
            c.saveState()
            c.setStrokeColor(ev_col)
            c.setLineWidth(1.6 if ev_col == C_RED else 1.25)
            c.setDash([4.5, 2.5])
            c.line(ex_l, plot_y0, ex_l, plot_y1)
            c.setDash([])
            pw = stringWidth(ev_lbl, "Helvetica-Bold", 8.2) + 8.0
            px_b = min(plot_x1 - pw - 2.0, ex_l + 3.0)
            py_b = plot_y0 + 4.5
            c.setFillColorRGB(1.0, 1.0, 1.0, alpha=0.95)
            c.setStrokeColor(ev_col)
            c.setLineWidth(0.8)
            c.roundRect(px_b, py_b, pw, 12.5, 2.0, stroke=1, fill=1)
            c.setFont("Helvetica-Bold", 8.2)
            c.setFillColor(ev_col)
            c.drawString(px_b + 4.0, py_b + 3.4, ev_lbl)
            c.restoreState()

    c.setFont("Helvetica-Bold", 9.3)
    c.setFillColor(C_SLATE)
    c.drawCentredString((plot_x0 + plot_x1) * 0.5, 7.0, f"MISSION TIME RELATIVE TO H-HOUR (211th FSE LD = H+0:00  |  OPORD HIT = {fmt_h_time(op_contact)} vs NTC HIT = {fmt_h_time(ntc_contact)}  |  SOLID = TAA {op_warn}m vs DASHED = NTC {ntc_warn}m)")

    # Clipped Marey Ribbons & Big Callout Cards
    c.saveState()
    mclip = c.beginPath()
    mclip.rect(plot_x0, plot_y0, plot_w, plot_h)
    c.clipPath(mclip, stroke=0, fill=0)

    def draw_ribbon_set(ribbons: list[dict[str, Any]], dashed: bool) -> list[tuple[str, float, float, Any]]:
        anchors: list[tuple[str, float, float, Any]] = []
        for rib in ribbons:
            ph, pt = rib.get("pts_ts_head", []), rib.get("pts_ts_tail", [])
            if len(ph) < 2 or len(pt) < 2:
                continue
            col = rib.get("color", C_RED)
            r_col, g_col, b_col = col.red, col.green, col.blue
            poly = c.beginPath()
            poly.moveTo(t_to_x(float(ph[0][0])), d_to_y(float(ph[0][1])))
            for tv, dv in ph[1:]:
                poly.lineTo(t_to_x(float(tv)), d_to_y(float(dv)))
            for tv, dv in reversed(pt):
                poly.lineTo(t_to_x(float(tv)), d_to_y(float(dv)))
            poly.close()
            c.saveState()
            c.setFillColorRGB(r_col, g_col, b_col, alpha=0.10 if dashed else 0.28)
            c.drawPath(poly, stroke=0, fill=1)

            c.setStrokeColorRGB(r_col, g_col, b_col, alpha=0.65 if dashed else 0.96)
            c.setLineWidth(1.25 if dashed else 1.9)
            if dashed:
                c.setDash([5.0, 3.0])
            lh = c.beginPath()
            lh.moveTo(t_to_x(float(ph[0][0])), d_to_y(float(ph[0][1])))
            for tv, dv in ph[1:]:
                lh.lineTo(t_to_x(float(tv)), d_to_y(float(dv)))
            c.drawPath(lh, stroke=1, fill=0)

            c.setLineWidth(0.75 if dashed else 1.05)
            lt = c.beginPath()
            lt.moveTo(t_to_x(float(pt[0][0])), d_to_y(float(pt[0][1])))
            for tv, dv in pt[1:]:
                lt.lineTo(t_to_x(float(tv)), d_to_y(float(dv)))
            c.drawPath(lt, stroke=1, fill=0)
            c.restoreState()

            if not dashed:
                mid = ph[min(len(ph) - 1, max(1, int(len(ph) * 0.65)))]
                anchors.append((rib["bn_name"], t_to_x(float(mid[0])), d_to_y(float(mid[1])), col))
        return anchors

    ntc_ribbons = extract_marey_ribbons(data, "NTC_ECOA1", "standard")
    op_ribbons = extract_marey_ribbons(data, "OPORD_ECOA1", "standard")
    draw_ribbon_set(ntc_ribbons, dashed=True)
    solid_anchors = draw_ribbon_set(op_ribbons, dashed=False)

    # Overlay live v13 Sandwiched BDE Fwd CP & Main TOC/IFC trajectories (gold dashed traces!)
    c2_net_m = scenarios.get("OPORD_ECOA1", {}).get("c2_sensor_network", {})
    c2_nodes_m = c2_net_m.get("nodes", [])
    grid_start_m = float(c2_net_m.get("grid_10m_start", meta.get("grid_10m_start", 0.0)))
    for nd in c2_nodes_m:
        nid = str(nd.get("id", ""))
        if nid not in ("BDE_FWD_CP", "BDE_MAIN_TOC_IFC"):
            continue
        mxy = nd.get("march_xy_by_10m") or []
        pts_c2: list[tuple[float, float]] = []
        for k_i, xy_v in enumerate(mxy):
            if xy_v is None:
                continue
            tm_v = grid_start_m + k_i * 10.0
            dk_v = max(0.2, min(d_max_hi - 0.2, (3934000.0 - float(xy_v[1])) / 1000.0))
            pts_c2.append((tm_v, dk_v))
        if len(pts_c2) >= 2:
            c.saveState()
            c.setStrokeColor(colors.HexColor("#CA8A04") if nid == "BDE_FWD_CP" else colors.HexColor("#92400E"))
            c.setLineWidth(1.9 if nid == "BDE_FWD_CP" else 1.55)
            c.setDash([5.5, 2.5] if nid == "BDE_FWD_CP" else [2.5, 2.0])
            pc2 = c.beginPath()
            pc2.moveTo(t_to_x(pts_c2[0][0]), d_to_y(pts_c2[0][1]))
            for tv_c, dv_c in pts_c2[1:]:
                pc2.lineTo(t_to_x(tv_c), d_to_y(dv_c))
            c.drawPath(pc2, stroke=1, fill=0)
            # Mark final wadi settle dot
            ex_c, ey_c = t_to_x(pts_c2[-1][0]), d_to_y(pts_c2[-1][1])
            c.setDash([])
            c.setFillColor(colors.HexColor("#FACC15"))
            c.setStrokeColor(C_NAVY)
            c.setLineWidth(0.9)
            c.rect(ex_c - 3.2, ey_c - 3.2, 6.4, 6.4, stroke=1, fill=1)
            c.restoreState()

    used_boxes: list[tuple[float, float, float, float]] = []

    # Inline Compact Legend Bar in wide-open upper-right space
    leg_w, leg_h = 342.0, 22.0
    leg_x, leg_y = plot_x1 - leg_w - 6.0, plot_y1 - leg_h - 6.0
    used_boxes.append((leg_x - 4, leg_y - 4, leg_x + leg_w + 4, plot_y1))
    c.saveState()
    c.setFillColorRGB(1.0, 1.0, 1.0, alpha=0.96)
    c.setStrokeColor(C_SLATE_MID)
    c.setLineWidth(0.85)
    c.roundRect(leg_x, leg_y, leg_w, leg_h, 2.5, stroke=1, fill=1)
    c.setFillColorRGB(0.86, 0.15, 0.15, alpha=0.32)
    c.setStrokeColor(C_RED)
    c.setLineWidth(1.3)
    c.rect(leg_x + 7, leg_y + 6.5, 13, 8.5, stroke=1, fill=1)
    c.setFont("Helvetica-Bold", 8.4)
    c.setFillColor(C_NAVY)
    c.drawString(leg_x + 23, leg_y + 7.8, f"TAA NORTH ({op_warn}m)")
    c.setFillColorRGB(0.03, 0.57, 0.70, alpha=0.16)
    c.setStrokeColor(C_CYAN)
    c.setLineWidth(1.1)
    c.setDash([3, 1.5])
    c.rect(leg_x + 112, leg_y + 6.5, 13, 8.5, stroke=1, fill=1)
    c.setDash([])
    c.setFillColor(C_NAVY)
    c.drawString(leg_x + 128, leg_y + 7.8, f"NTC Shoulder ({ntc_warn}m)")
    c.setStrokeColor(colors.HexColor("#CA8A04"))
    c.setLineWidth(1.8)
    c.setDash([4.0, 2.0])
    c.line(leg_x + 225, leg_y + 10.8, leg_x + 240, leg_y + 10.8)
    c.setDash([])
    c.setFillColor(colors.HexColor("#92400E"))
    c.drawString(leg_x + 244, leg_y + 7.8, "C2 (Fwd CP/TOC)")
    c.restoreState()

    def draw_big_callout(
        tx_min: float,
        d_km: float,
        title_c: str,
        body_c: str,
        col_bd: Any,
        col_bg: Any,
        target_td: tuple[float, float] | None = None,
    ) -> None:
        cx, cy = t_to_x(tx_min), d_to_y(d_km)
        bw_c = max(stringWidth(title_c, "Helvetica-Bold", 9.4), stringWidth(body_c, "Helvetica", 8.8)) + 14.0
        bh_c = 28.5
        bx = max(plot_x0 + 6.0, min(plot_x1 - bw_c - 6.0, cx))
        by = max(plot_y0 + 6.0, min(plot_y1 - bh_c - 8.0, cy))
        used_boxes.append((bx - 4.0, by - 4.0, bx + bw_c + 4.0, by + bh_c + 4.0))
        if target_td is not None:
            tx_p, ty_p = t_to_x(target_td[0]), d_to_y(target_td[1])
            lx = bx + bw_c if tx_p > bx + bw_c else (bx if tx_p < bx else bx + bw_c * 0.5)
            ly = by + bh_c * 0.5
            c.saveState()
            c.setStrokeColor(col_bd)
            c.setLineWidth(1.25)
            c.line(lx, ly, tx_p, ty_p)
            c.setFillColor(col_bd)
            c.circle(tx_p, ty_p, 3.2, stroke=0, fill=1)
            c.restoreState()
        c.saveState()
        c.setFillColor(col_bg)
        c.setStrokeColor(col_bd)
        c.setLineWidth(1.1)
        c.roundRect(bx, by, bw_c, bh_c, 2.8, stroke=1, fill=1)
        c.setFont("Helvetica-Bold", 9.4)
        c.setFillColor(col_bd)
        c.drawString(bx + 7.0, by + 16.5, title_c)
        c.setFont("Helvetica", 8.8)
        c.setFillColor(C_SLATE_DARK)
        c.drawString(bx + 7.0, by + 5.0, body_c)
        c.restoreState()

    t0_pen_str = fmt_h_time(float(t0_pen) if t0_pen is not None else 48.0)
    dism_m_area = int(get_col_stat_at(sp_op_std, idx_h0).get("dismounted_squads", 81) or 81)
    draw_big_callout(
        -108.0,
        15.8,
        f"TAA NORTH (SOLID): {op_warn} MIN NAI WARNING",
        f"H+0:00 FSE LD -> T+0 PL PENELOPE ({t0_pen_str}) -> Hit {fmt_h_time(op_contact)}",
        C_AMBER,
        colors.Color(1.0, 0.98, 0.92, alpha=0.96),
        target_td=(float(t0_pen) if t0_pen is not None else 48.0, 9.0),
    )
    draw_big_callout(
        -108.0,
        24.8,
        "TAI-1: <200m DEFILE FUNNEL (GRANITE & ALPHA)",
        f"3-Co lanes pinch single-file ({c_hi:.1f}x density, 9.4 km/h)",
        C_RED_DARK,
        colors.Color(1.0, 0.95, 0.95, alpha=0.96),
        target_td=(120.0, 15.7),
    )
    draw_big_callout(
        -108.0,
        34.2,
        f"RAZISH CONTACT ({fmt_h_time(op_contact)}) & C2/PAA ARRAY",
        f"4.2 km frontage | {dism_m_area} Area (27 Mob) dism | PAA-1..6 set",
        C_EMERALD_DARK,
        colors.Color(0.93, 0.99, 0.96, alpha=0.96),
        target_td=(op_contact, 23.9),
    )
    draw_big_callout(
        304.0,
        10.2,
        f"NTC SHOULDER AA (DASHED): -{warn_drop:.0f}% WARN LOSS",
        f"LD=H+0 -> Hit {fmt_h_time(ntc_contact)} ({ntc_warn}m warn); 24th TK {live_inter_op:.1f}k deep",
        C_CYAN,
        colors.Color(0.93, 0.99, 1.0, alpha=0.96),
        target_td=(ntc_contact, 23.9),
    )

    # Big Crisp Non-Overlapping Battalion Ribbon Labels (9.0 pt bold!)
    bn_short_map = {
        "2nd REC BN (DTG)": "2nd REC BN",
        "21st Recon Co": "21st Recon Co",
        "211th APC BN (FSE)": "211th APC (FSE)",
        "21st Engr & AT Reserve": "21st Engr & AT",
        "212th APC BN (Main)": "212th APC",
        "21st FA BN (+)": "21st FA BN",
        "21st AD / EW Umbrella": "21st AD/EW",
        "213th APC BN (Depth)": "213th APC",
        "214th Tank BN (+) CAR": "214th TK CAR",
        "241st Tank BN (+24 REC)": "241st Tank BN",
        "242nd Tank BN": "242nd Tank BN",
        "243rd Tank BN": "243rd Tank BN",
        "24th Mech BN": "24th Mech BN",
        "24th FA / AD / EN Group": "24th FA/AD/EN",
    }
    for bn_nm, ax_p, ay_p, col in solid_anchors:
        short_nm = bn_short_map.get(bn_nm, bn_nm.split("(")[0].strip())
        tw = stringWidth(short_nm, "Helvetica-Bold", 8.8) + 8.0
        th = 12.6
        bx = max(plot_x0 + 6.0, min(plot_x1 - tw - 6.0, ax_p - tw * 0.5))
        by = max(plot_y0 + 6.0, min(plot_y1 - th - 10.0, ay_p - th * 0.5))
        rect = (bx - 2.5, by - 2.5, bx + tw + 2.5, by + th + 2.5)
        if any(not (rect[2] < ob[0] or rect[0] > ob[2] or rect[3] < ob[1] or rect[1] > ob[3]) for ob in used_boxes):
            continue
        used_boxes.append(rect)
        c.saveState()
        c.setFillColorRGB(1.0, 1.0, 1.0, alpha=0.94)
        c.setStrokeColor(col)
        c.setLineWidth(0.9)
        c.roundRect(bx, by, tw, th, 2.2, stroke=1, fill=1)
        c.setFont("Helvetica-Bold", 8.8)
        c.setFillColor(col)
        c.drawString(bx + 4.0, by + 3.2, short_nm)
        c.restoreState()

    c.restoreState()  # End Marey clip

    c.setStrokeColor(C_SLATE_DARK)
    c.setLineWidth(1.1)
    c.rect(plot_x0, plot_y0, plot_w, plot_h, stroke=1, fill=0)

    c.showPage()
    c.save()
    return _pdf_bytes_to_png_and_audit(buf.getvalue(), out_png, dpi=DPI_OUT)


# ---------------------------------------------------------------------------
# PLATES 3-6: Dedicated Full-Page Portrait Hourly Pure Maps (1750 x 1980 px)
# ---------------------------------------------------------------------------
HOURLY_FULL_SPECS: list[dict[str, Any]] = [
    {
        "file": "_plate_tpl_t0_full.png",
        "t_min": 60.0,
        "banner": "T+0 | H+1:00 | PL PENELOPE 3-GAP",
        "accent": C_AMBER,
        "highlight_defile": False,
    },
    {
        "file": "_plate_tpl_t1_full.png",
        "t_min": 120.0,
        "banner": "T+1 | H+2:00 | DEFILE & BARASU",
        "accent": C_RED,
        "highlight_defile": True,
    },
    {
        "file": "_plate_tpl_t2_full.png",
        "t_min": 260.0,
        "banner": "T+3 | H+4:20 | RAZISH CONTACT",
        "accent": C_EMERALD_DARK,
        "highlight_defile": False,
    },
    {
        "file": "_plate_tpl_t3_full.png",
        "t_min": 320.0,
        "banner": "T+4 | H+5:20 | 2ND-ECH & PAA-4",
        "accent": C_INDIGO,
        "highlight_defile": False,
    },
]


def render_hourly_full_pure_map(
    data: dict[str, Any],
    baseplate_reader: ImageReader,
    crop_bounds: tuple[float, float, float, float],
    spec: dict[str, Any],
    out_png: Path,
) -> dict[str, Any]:
    """Render pure full-page portrait 1750 x 1980 px (250 DPI) Hourly Map Plate (P11-P14)."""
    cx0, cy0, cx1, cy1 = crop_bounds
    bw, bh = cx1 - cx0, cy1 - cy0  # 37000 x 41500 m (E 526-563k x N 3893.5-3935k)

    meta = data.get("meta", {})
    t_grid = get_time_grid(data)
    t_start = float(t_grid[0])
    dt_min = float(meta.get("dt_min", 2.0))
    t_target = float(spec["t_min"])
    idx_t = get_time_index(t_grid, t_target)
    t_val = float(t_grid[idx_t])

    axes = normalize_axes(data)
    gates = normalize_defile_gates(data)
    units = data.get("units", [])
    sc_op1 = data.get("scenarios", {}).get("OPORD_ECOA1", {})
    sp_op1 = get_scenario_spacing(data, "OPORD_ECOA1", "standard")
    stat_t = get_col_stat_at(sp_op1, idx_t)
    tracks_op1 = sp_op1.get("serial_tracks", {})
    formula_spec = meta.get("formation_formula_spec", {})
    rea_spec = meta.get("rea_bounding_spec", {})
    unit_by_id = {str(u.get("id")): u for u in units}

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(HOURLY_FULL_W_PT, HOURLY_FULL_H_PT))
    c.setFillColor(C_WHITE)
    c.rect(0, 0, HOURLY_FULL_W_PT, HOURLY_FULL_H_PT, stroke=0, fill=1)

    # Exact 1:1 metric aspect ratio map frame filling 504 x 570.24 pt portrait plate cleanly!
    map_h = 514.0
    map_w = map_h * (bw / bh)  # 458.265 pt exact 37:41.5 ratio!
    map_x0 = 37.5
    map_y0 = 48.0
    map_x1 = map_x0 + map_w
    map_y1 = map_y0 + map_h

    def utm_to_pt(ux: float, uy: float) -> tuple[float, float]:
        return (
            map_x0 + ((ux - cx0) / bw) * map_w,
            map_y0 + ((uy - cy0) / bh) * map_h,
        )

    c.drawImage(baseplate_reader, map_x0, map_y0, width=map_w, height=map_h, preserveAspectRatio=True)

    c.saveState()
    clip = c.beginPath()
    clip.rect(map_x0, map_y0, map_w, map_h)
    c.clipPath(clip, stroke=0, fill=0)

    # 1. 10m 3DEP northern tint + 5 km UTM grid + PL PENELOPE & PL ANNIE
    _, py_pen = utm_to_pt(cx0, float(meta.get("lidar_cutoff_y", 3925000.0)))
    if py_pen < map_y1:
        c.setFillColorRGB(0.85, 0.47, 0.02, alpha=0.09)
        c.rect(map_x0, py_pen, map_w, map_y1 - py_pen, stroke=0, fill=1)

    c.setStrokeColorRGB(0.15, 0.23, 0.35, alpha=0.20)
    c.setLineWidth(0.42)
    for e_km in range(530, 565, 5):
        px, _ = utm_to_pt(e_km * 1000.0, cy0)
        c.line(px, map_y0, px, map_y1)
    for n_km in range(3895, 3936, 5):
        _, py = utm_to_pt(cx0, n_km * 1000.0)
        c.line(map_x0, py, map_x1, py)

    c.saveState()
    c.setStrokeColor(C_AMBER)
    c.setLineWidth(2.0)
    c.setDash([6.0, 3.0])
    c.line(map_x0, py_pen, map_x1, py_pen)
    _, py_ann = utm_to_pt(cx0, 3903500.0)
    c.setStrokeColor(C_BLUE)
    c.setLineWidth(1.2)
    c.setDash([4.5, 3.0])
    c.line(map_x0, py_ann, map_x1, py_ann)
    c.restoreState()

    # 2. Dashed Amber AA · TAA NORTH · 11S NV 435 341
    taa_sa = sc_op1.get("staging_area") or {}
    bn_pads = taa_sa.get("bn_pads", {})
    if taa_sa.get("center"):
        tcx, tcy = utm_to_pt(float(taa_sa["center"][0]), float(taa_sa["center"][1]))
        trx = (float(taa_sa.get("rad_x", 4600.0)) / bw) * map_w
        try_ = (float(taa_sa.get("rad_y", 3600.0)) / bh) * map_h
        c.saveState()
        c.setFillColorRGB(0.96, 0.62, 0.04, alpha=0.14)
        c.setStrokeColor(C_AMBER)
        c.setLineWidth(1.8)
        c.setDash([5.5, 3.0])
        c.ellipse(tcx - trx, tcy - try_, tcx + trx, tcy + try_, stroke=1, fill=1)
        c.restoreState()

    # 3. Subtle OPORD corridor guides
    for aid, ax in axes.items():
        up = aid.upper()
        if not up.startswith("OPORD_") or "WHALE" in up or "ALVORD" in up:
            continue
        p = c.beginPath()
        px0, py0 = utm_to_pt(float(ax["x"][0]), float(ax["y"][0]))
        p.moveTo(px0, py0)
        for ux, uy in zip(ax["x"][1::2], ax["y"][1::2]):
            p.lineTo(*utm_to_pt(float(ux), float(uy)))
        c.saveState()
        c.setStrokeColorRGB(0.05, 0.58, 0.53, alpha=0.28) if "RECON" in up else c.setStrokeColorRGB(0.86, 0.15, 0.15, alpha=0.25)
        c.setLineWidth(1.05 if "RECON" in up else 1.2)
        c.setDash([4.0, 3.0])
        c.drawPath(p, stroke=1, fill=0)
        c.restoreState()

    # 4. Highlight <200m Prime Fires Defile Zones at T+1
    if spec.get("highlight_defile"):
        for g in gates:
            gname_u = str(g.get("name", "")).upper()
            if any(k in gname_u for k in ("ALPHA", "BRAVO", "GRANITE")):
                gxy = g.get("xy")
                if gxy:
                    gpx, gpy = utm_to_pt(float(gxy[0]), float(gxy[1]))
                    c.saveState()
                    c.setFillColorRGB(0.86, 0.15, 0.15, alpha=0.22)
                    c.setStrokeColor(C_RED)
                    c.setLineWidth(1.8)
                    c.setDash([3.5, 2.0])
                    c.circle(gpx, gpy, 16.5, stroke=1, fill=1)
                    c.restoreState()

    # 5. Live v4 Active Vehicles + Coiled PRE-LD Vehicles Inside TAA NORTH bn_pads
    bn_cloud_pts: dict[str, tuple[Any, list[tuple[float, float]]]] = {}
    veh_queue: list[tuple[float, float, Any, str, bool]] = []
    dism_queue: list[tuple[float, float, float, float]] = []
    staged_bns_active: dict[str, list[tuple[dict[str, Any], int]]] = {}
    ech_pts: dict[str, list[tuple[float, float]]] = {"FSE": [], "MAIN": [], "CAR": [], "E2": [], "REC": []}
    active_paa_ids: set[str] = set()

    for uid, tr in tracks_op1.items():
        u = unit_by_id.get(str(uid), {})
        ax = axes.get(str(tr.get("axis_id", "")))
        if not ax:
            continue
        bn_id = str(u.get("bn_id", uid))
        col = pick_unit_color(u)
        pclass = str(u.get("platform_class", "")).upper()

        res = compute_serial_2d_v13(u, tr, ax, idx_t, t_val, formula_spec, rea_spec, t_start, dt_min)
        if res is None:
            staged_bns_active.setdefault(bn_id, []).append((u, int(u.get("veh_count", 10))))
            continue

        if res["mode"] in ("PAA_DEPLOYED", "CAR_COIL"):
            if tr.get("inter_paa_id") and tr.get("inter_paa_dwell_end_min") is not None and t_val <= float(tr["inter_paa_dwell_end_min"]) + 8.0:
                active_paa_ids.add(str(tr["inter_paa_id"]))
            elif tr.get("paa_id"):
                active_paa_ids.add(str(tr["paa_id"]))

        pts_this: list[tuple[float, float]] = []
        for ux, uy, vph in zip(res["xs"], res["ys"], res["phases"]):
            px, py = utm_to_pt(float(ux), float(uy))
            if not (map_x0 <= px <= map_x1 and map_y0 <= py <= map_y1):
                continue
            veh_queue.append((px, py, col, pclass, bool(res["is_dismounted"]) and vph == "OVERWATCH"))
            if vph != "OP_MASKED":
                pts_this.append((px, py))
            if bn_id in ("BN_2_REC", "CO_21_REC"):
                ech_pts["REC"].append((px, py))
            elif bn_id in ("BN_211_APC", "CO_21_EN_AT"):
                ech_pts["FSE"].append((px, py))
            elif bn_id == "BN_214_TK":
                ech_pts["CAR"].append((px, py))
            elif bn_id.startswith("BN_24"):
                ech_pts["E2"].append((px, py))
            else:
                ech_pts["MAIN"].append((px, py))

        for sx, sy, par_x, par_y in res["dismount_squads"]:
            spx, spy = utm_to_pt(sx, sy)
            ppx, ppy = utm_to_pt(par_x, par_y)
            if map_x0 <= spx <= map_x1 and map_y0 <= spy <= map_y1:
                dism_queue.append((spx, spy, ppx, ppy))

        if pts_this and str(u.get("formation_role", "")).upper() != "RECON_SCREEN" and res["mode"] not in ("PAA_DEPLOYED", "CAR_COIL", "SCREEN", "WADI_HIDE"):
            hull_key = f"{bn_id}__{tr.get('axis_id', '')}"
            bn_cloud_pts.setdefault(hull_key, (col, []))[1].extend(pts_this)

    # 5a. Coiled PRE-LD Units Physically Inside TAA NORTH bn_pads
    coiled_pts_e2: list[tuple[float, float]] = []
    for bn_id, u_list in staged_bns_active.items():
        pad = bn_pads.get(bn_id) if isinstance(bn_pads, dict) else None
        if not pad or not pad.get("xy"):
            continue
        pcx, pcy = float(pad["xy"][0]), float(pad["xy"][1])
        ppx, ppy = utm_to_pt(pcx, pcy)
        prx_pt = max(5.5, (float(pad.get("rad_x", 450.0)) / bw) * map_w)
        pry_pt = max(4.0, (float(pad.get("rad_y", 300.0)) / bh) * map_h)
        col = pick_unit_color(u_list[0][0])
        c.saveState()
        c.setFillColorRGB(col.red, col.green, col.blue, alpha=0.22)
        c.setStrokeColor(col)
        c.setLineWidth(1.0)
        c.setDash([2.5, 1.8])
        c.ellipse(ppx - prx_pt, ppy - pry_pt, ppx + prx_pt, ppy + pry_pt, stroke=1, fill=1)
        c.restoreState()
        tot_u = sum(vc for _, vc in u_list)
        n_ring = min(tot_u, 20)
        for k in range(n_ring):
            ang = (2.0 * math.pi * k) / max(1, n_ring)
            r_sc = 0.68 if (k % 2 == 0) else 0.35
            vx_pt = ppx + math.cos(ang) * prx_pt * r_sc
            vy_pt = ppy + math.sin(ang) * pry_pt * r_sc
            veh_queue.append((vx_pt, vy_pt, col, "TANK" if "TK" in bn_id else "APC", False))
            coiled_pts_e2.append((vx_pt, vy_pt))

    # 5b. Translucent 2D Battalion/Corridor Formation Hulls (filtered against cross-mountain spans!)
    for hull_key, (col, pts_l) in bn_cloud_pts.items():
        if len(pts_l) < 3:
            continue
        xs_h, ys_h = [p[0] for p in pts_l], [p[1] for p in pts_l]
        if math.hypot(max(xs_h) - min(xs_h), max(ys_h) - min(ys_h)) > 118.0:
            continue
        hull = _pad_polygon(_convex_hull_2d(pts_l), pad_pt=3.6)
        if len(hull) < 3:
            continue
        poly = c.beginPath()
        poly.moveTo(hull[0][0], hull[0][1])
        for hx_p, hy_p in hull[1:]:
            poly.lineTo(hx_p, hy_p)
        poly.close()
        c.saveState()
        c.setFillColorRGB(col.red, col.green, col.blue, alpha=0.17)
        c.setStrokeColorRGB(col.red, col.green, col.blue, alpha=0.75)
        c.setLineWidth(1.05)
        c.drawPath(poly, stroke=1, fill=1)
        c.restoreState()

    # 5c. Off-Axis Enabler PAAs / CAR Coil (synced to Sprint v22.1 H+0:00 = LD schedule!)
    for ep in sc_op1.get("enabler_paas", []):
        cxy = ep.get("center_xy")
        if not cxy:
            continue
        px_c, py_c = utm_to_pt(float(cxy[0]), float(cxy[1]))
        if not (map_x0 <= px_c <= map_x1 and map_y0 <= py_c <= map_y1):
            continue
        ep_id = str(ep.get("id", ""))
        is_leach = "LEACH" in ep_id.upper()
        is_24 = "24" in ep_id
        is_act = (
            ep_id in active_paa_ids
            or (is_leach and 60.0 <= t_val <= 135.0)
            or (not is_24 and not is_leach and t_val >= 154.0)
            or (is_24 and t_val >= 280.0)
        )
        kind = str(ep.get("kind", "ARTY_PAA")).upper()
        pcol = C_AMBER if kind == "ARTY_PAA" else (C_PURPLE if kind == "CAR_COIL" else C_TEAL)
        rad = ep.get("radius_m", [320.0, 200.0])
        rx_pt = max(5.8, (float(rad[0]) / bw) * map_w)
        ry_pt = max(4.4, (float(rad[1]) / bh) * map_h)
        c.saveState()
        c.setFillColorRGB(pcol.red, pcol.green, pcol.blue, alpha=0.26 if is_act else 0.08)
        c.setStrokeColorRGB(pcol.red, pcol.green, pcol.blue, alpha=0.95 if is_act else 0.35)
        c.setLineWidth(1.25 if is_act else 0.7)
        c.setDash([3.0, 1.8])
        if kind == "ARTY_PAA":
            c.roundRect(px_c - rx_pt, py_c - ry_pt, 2.0 * rx_pt, 2.0 * ry_pt, 2.0, stroke=1, fill=1)
        else:
            c.ellipse(px_c - rx_pt, py_c - ry_pt, px_c + rx_pt, py_c + ry_pt, stroke=1, fill=1)
        c.restoreState()

    # 5d. Active Peeled Static Recon OPs
    for op in sc_op1.get("recon_ops", []):
        if float(op.get("arrive_min", -999.0)) > t_val:
            continue
        oxy = op.get("xy")
        if not oxy:
            continue
        opx, opy = utm_to_pt(float(oxy[0]), float(oxy[1]))
        if not (map_x0 <= opx <= map_x1 and map_y0 <= opy <= map_y1):
            continue
        c.saveState()
        dr = 4.6
        c.setFillColor(C_PURPLE_DARK)
        c.setStrokeColor(C_WHITE)
        c.setLineWidth(1.0)
        p = c.beginPath()
        p.moveTo(opx, opy + dr)
        p.lineTo(opx + dr, opy)
        p.lineTo(opx, opy - dr)
        p.lineTo(opx - dr, opy)
        p.close()
        c.drawPath(p, stroke=1, fill=1)
        c.setFillColor(C_WHITE)
        c.circle(opx, opy, 1.2, stroke=0, fill=1)
        c.restoreState()

    # 5e. Platform-Coded Individual Vehicle Dots
    for px, py, col, pclass, is_hd in veh_queue:
        c.saveState()
        if is_hd:
            c.setStrokeColor(C_EMERALD_DARK)
            c.setLineWidth(0.85)
            c.circle(px, py, 3.0, stroke=1, fill=0)
        c.setFillColor(col)
        c.setStrokeColor(C_NAVY)
        c.setLineWidth(0.35)
        r = 1.9
        if "TANK" in pclass or "ARMOR" in pclass:
            c.rect(px - r, py - r, 2 * r, 2 * r, stroke=1, fill=1)
        elif "REC" in pclass:
            p = c.beginPath()
            p.moveTo(px, py + r + 0.4)
            p.lineTo(px - r, py - r)
            p.lineTo(px + r, py - r)
            p.close()
            c.drawPath(p, stroke=1, fill=1)
        else:
            c.circle(px, py, r, stroke=1, fill=1)
        c.restoreState()

    # 5f. Bright Emerald ▲ Dismounted INF/ATGM Squads
    for spx, spy, ppx, ppy in dism_queue:
        c.saveState()
        c.setStrokeColorRGB(0.02, 0.59, 0.41, alpha=0.45)
        c.setLineWidth(0.55)
        c.line(ppx, ppy, spx, spy)
        c.setFillColor(C_EMERALD)
        c.setStrokeColor(C_WHITE)
        c.setLineWidth(0.65)
        rt = 2.8
        pt = c.beginPath()
        pt.moveTo(spx, spy + rt + 0.5)
        pt.lineTo(spx - rt, spy - rt * 0.85)
        pt.lineTo(spx + rt, spy - rt * 0.85)
        pt.close()
        c.drawPath(pt, stroke=1, fill=1)
        c.restoreState()

    # 5f-b. Sprint v22.1 Defense Graphics (EA Razish Choke, PL FEBA, TM-62M Belts, 214th CAR CATK) at Contact/Endgame!
    if t_target >= 240.0:
        _draw_defense_graphics(c, sc_op1.get("defense_graphics"), utm_to_pt, scale=0.95)

    # 5g. Live v13/v22.1 C2 / IFC / Radar / Forward SHORAD / Credo-M1 Network Overlay!
    c2_net = sc_op1.get("c2_sensor_network") or {}
    c2_res = _draw_c2_sensor_network(
        c,
        c2_net,
        utm_to_pt,
        (map_x0, map_y0, map_x1, map_y1),
        t_min=t_val,
        force_deployed=False,
        draw_gsr_arcs=(t_target >= 240.0),
        bw=bw,
        bh=bh,
        scale=1.0,
    )

    # 6. BIG, BOLD, ZERO-OVERLAP 10.0-11.2 pt CALLOUTS!
    placer = _PillPlacer(map_x0, map_y0, map_x1, map_y1)

    # Top-Left Bold Timestamp Banner (11.2 pt bold!)
    bnr_txt = spec["banner"]
    bnr_w = stringWidth(bnr_txt, "Helvetica-Bold", 11.2) + 18.0
    bnr_x, bnr_y, bnr_h = map_x0 + 6.0, map_y1 - 26.0, 20.5
    c.saveState()
    c.setFillColor(C_NAVY)
    c.setStrokeColor(spec["accent"])
    c.setLineWidth(1.5)
    c.roundRect(bnr_x, bnr_y, bnr_w, bnr_h, 3.0, stroke=1, fill=1)
    c.setFillColor(spec["accent"])
    c.rect(bnr_x, bnr_y, 5.0, bnr_h, stroke=0, fill=1)
    c.setFont("Helvetica-Bold", 11.2)
    c.setFillColor(C_WHITE)
    c.drawString(bnr_x + 10.5, bnr_y + 6.2, bnr_txt)
    c.restoreState()
    placer.reserve(bnr_x - 3, bnr_y - 3, bnr_x + bnr_w + 4, map_y1)

    # Crisp Phase Line Pills (PL PENELOPE left, PL ANNIE right)
    for py_l, ptxt, pbg, pbd, pfg, r_side in [
        (py_pen, "PL PENELOPE (N 3925 | 4m · 10m Gap)", C_BG_AMBER, C_AMBER, colors.HexColor("#92400E"), False),
        (py_ann, "PL ANNIE (N 3903.5 | ROTA)", C_BG_BLUE, C_BLUE, C_BLUE, True),
    ]:
        pw = stringWidth(ptxt, "Helvetica-Bold", 9.0) + 9.0
        px_l = (map_x1 - pw - 5.0) if r_side else (map_x0 + 5.0)
        c.saveState()
        c.setFillColor(pbg)
        c.setStrokeColor(pbd)
        c.setLineWidth(0.8)
        c.roundRect(px_l, py_l + 2.5, pw, 13.0, 2.2, stroke=1, fill=1)
        c.setFont("Helvetica-Bold", 9.0)
        c.setFillColor(pfg)
        c.drawString(px_l + 4.5, py_l + 5.6, ptxt)
        c.restoreState()
        placer.reserve(px_l - 2, py_l, px_l + pw + 3, py_l + 18)

    # Reserve deployed C2/Radar icon coordinates so callout pills never cover radar/AD icons!
    for _nid, (npx, npy, _dep, _nd) in c2_res.items():
        placer.reserve(npx - 6.0, npy - 6.0, npx + 6.0, npy + 6.0)

    def _med_xy(pts_l: list[tuple[float, float]], fallback_utm: tuple[float, float]) -> tuple[float, float]:
        if pts_l:
            return float(np.median([p[0] for p in pts_l])), float(np.median([p[1] for p in pts_l]))
        return utm_to_pt(*fallback_utm)

    jam_v = int(stat_t.get("defile_jammed_veh", 86) or 86)
    gap_now = float(stat_t.get("main_to_2ech_km", 11.5) or 11.5)
    dism_n = int(stat_t.get("dismounted_squads", len(dism_queue)) or len(dism_queue))

    if t_target <= 90.0:
        # T+0 (H+1:00 Post-LD): 3-Corridor PL PENELOPE Crossing + Bound-1 PAA-5 Overwatch
        ax_taa, ay_taa = _med_xy(coiled_pts_e2, (543500.0, 3932500.0))
        placer.place(c, ax_taa, ay_taa, ["AA TAA NORTH (435 341)", "24th TK Coiled + PAA-5 Hot"], C_AMBER, C_BG_AMBER, colors.HexColor("#92400E"), [(38, -28), (34, -52), (-185, -36)], font_size=9.6)
        ax_fse, ay_fse = _med_xy(ech_pts["FSE"], (550000.0, 3923000.0))
        placer.place(c, ax_fse, ay_fse, ["3-Corridor Crossing (10.6k)", "211th/212th Lead · Arty Behind"], C_RED, C_BG_ROSE, C_RED_DARK, [(-198, -28), (16, -24), (16, 14)], font_size=9.6)
        ax_rec, ay_rec = _med_xy(ech_pts["REC"], (543000.0, 3908000.0))
        placer.place(c, ax_rec, ay_rec, ["4-Layer Foothill Recon + OPs", "Incl. Langford 755m & Alvord S"], C_PURPLE, C_BG_PURPLE, C_PURPLE_DARK, [(-175, -42), (18, -32), (-175, 22)], font_size=9.6)
    elif t_target <= 180.0:
        # T+1 (H+2:00 Post-LD): Defile Squeeze across Granite/Alpha/Bravo + Early Barasu Spread + PAA-5->PAA-3 Leapfrog
        ax_e2, ay_e2 = _med_xy(ech_pts["E2"] or coiled_pts_e2, (545500.0, 3929000.0))
        placer.place(c, ax_e2, ay_e2, ["PAA-5 Bound-1 Overwatch", "24th Tank Uncoiling TAA NORTH"], C_BLUE, C_BG_BLUE, C_BLUE, [(34, -18), (34, -44), (-185, -24)], font_size=9.6)
        ax_jam, ay_jam = utm_to_pt(552500.0, 3920500.0)
        placer.place(c, ax_jam, ay_jam, [f"DEFILE SQUEEZE ({jam_v}v · 9.4 km/h)", "Granite / Alpha / Bravo Throats"], C_RED_DARK, C_BG_ROSE, C_RED_DARK, [(-218, -10), (-218, -40), (-198, 22)], font_size=9.6)
        ax_paa, ay_paa = utm_to_pt(557200.0, 3916200.0)
        placer.place(c, ax_paa, ay_paa, ["Barasu Early Pre-Battle Spread", "21st FA Trailing -> PAA-1..3"], C_SKY, C_BG_BLUE, C_NAVY, [(-200, -48), (-195, -22), (-205, 18)], font_size=9.6)
    elif t_target <= 280.0:
        # T+3 (H+4:20 Post-LD): Main Contact + Full Deployed C2/Radar/SHORAD Net + 81 Dismounts + EA Razish
        ax_e2, ay_e2 = _med_xy(ech_pts["E2"], (549500.0, 3923500.0))
        placer.place(c, ax_e2, ay_e2, ["24th Tank BTG Crossing", f"PL PENELOPE ({gap_now:.1f} km Trail)"], C_BLUE, C_BG_BLUE, C_BLUE, [(24, 14), (-185, -26), (24, -22)], font_size=9.6)
        dism_pts_h = [(p[0], p[1]) for p in dism_queue]
        ax_fse, ay_fse = _med_xy(dism_pts_h or ech_pts["FSE"], (543500.0, 3910000.0))
        placer.place(c, ax_fse, ay_fse, ["EA Razish · PL FEBA Contact", f"{dism_n} Dismount Sq + TM-62M"], C_EMERALD_DARK, C_BG_EMERALD, C_EMERALD_DARK, [(-175, -56), (-175, 34), (16, -54)], font_size=9.6)
        if "BDE_MAIN_TOC_IFC" in c2_res:
            mx_c, my_c, _, _ = c2_res["BDE_MAIN_TOC_IFC"]
            placer.place(c, mx_c, my_c, ["C2 / Radar Net Deployed", "Fwd CP (3.8k) | Main TOC (11.9k)"], colors.HexColor("#CA8A04"), C_BG_AMBER, C_NAVY, [(-185, 62), (-195, 78), (-205, -52)], font_size=9.4)
        car_dwell = tracks_op1.get("S25", {}).get("paa_dwell_end_min", 272.8)
        ax_car, ay_car = utm_to_pt(552200.0, 3906600.0)
        placer.place(c, ax_car, ay_car, ["214th CAR + Fwd SA-19", f"School Bus Draw ({fmt_h_time(car_dwell)} Surge)"], C_PURPLE, C_BG_PURPLE, C_PURPLE_DARK, [(-115, -62), (-185, -58)], font_size=9.4)
    else:
        # T+4 (H+5:20 Post-LD): 2nd-Echelon 2E ATK POS (0 rear dismounts) + Endgame Battle Array
        n_credo_h = sum(1 for n in c2_net.get("nodes", []) if str(n.get("category", "")).upper() == "CREDO_OP")
        ax_e2, ay_e2 = _med_xy(ech_pts["E2"], (554000.0, 3915000.0))
        placer.place(c, ax_e2, ay_e2, ["24th Tank 2E ATK POS (140v)", f"Mounted Coils ({gap_now:.1f}k Depth)"], C_INDIGO, C_BG_INDIGO, C_INDIGO, [(-198, 26), (-198, -28), (14, 24)], font_size=9.6)
        ax_car, ay_car = _med_xy(ech_pts["CAR"], (550000.0, 3907500.0))
        placer.place(c, ax_car, ay_car, ["214th CAR CATK + Fwd SA-19", "Armored Flank Exploitation"], C_PURPLE, C_BG_PURPLE, C_PURPLE_DARK, [(-165, -72), (-185, -56)], font_size=9.4)
        dism_pts_h = [(p[0], p[1]) for p in dism_queue]
        ax_fse, ay_fse = _med_xy(dism_pts_h or ech_pts["FSE"], (543500.0, 3910000.0))
        placer.place(c, ax_fse, ay_fse, ["EA Razish Endgame (0% Mask)", f"{dism_n} Dismount Sq + {n_credo_h}x Credo OPs"], C_EMERALD_DARK, C_BG_EMERALD, C_EMERALD_DARK, [(-175, 48), (-175, -60)], font_size=9.6)
        if "SA17_BUK_S19P1" in c2_res:
            sx_c, sy_c, _, _ = c2_res["SA17_BUK_S19P1"]
            placer.place(c, sx_c, sy_c, ["PAA-1..6 + C2/Radar Locked", "Zoopark | SA-17 + Snow Drift | TOC"], C_SKY, C_BG_BLUE, C_NAVY, [(-95, -168), (-120, -185), (-198, 90)], font_size=9.2)

    c.restoreState()  # End map clip

    # Crisp Outer Frame & Big 9.5 pt UTM Ticks
    c.setStrokeColor(C_SLATE_DARK)
    c.setLineWidth(1.1)
    c.rect(map_x0, map_y0, map_w, map_h, stroke=1, fill=0)

    c.setFont("Helvetica-Bold", 9.5)
    c.setFillColor(C_SLATE)
    for n_km in range(3895, 3936, 5):
        _, py = utm_to_pt(cx0, n_km * 1000.0)
        if map_y0 + 4 <= py <= map_y1 - 4:
            c.line(map_x0 - 3.5, py, map_x0, py)
            c.drawRightString(map_x0 - 5.5, py - 3.2, str(n_km))
    for e_km in range(530, 565, 5):
        px, _ = utm_to_pt(e_km * 1000.0, cy0)
        c.line(px, map_y0 - 3.5, px, map_y0)
        c.drawCentredString(px, map_y0 - 13.5, f"E {e_km}")

    # Clean Spacious 2-Row Bottom Map Key (8.4 pt bold, incl. v13 C2/Radar/SHORAD!)
    ly1, ly2 = 20.0, 7.5
    lx = 10.0
    c.setFont("Helvetica-Bold", 8.4)
    c.setFillColor(C_BLUE)
    c.rect(lx, ly1 + 0.5, 6.2, 6.2, stroke=0, fill=1)
    c.setFillColor(C_SLATE_DARK)
    c.drawString(lx + 9.0, ly1, "Tank (24,214)")

    x2 = lx + 74
    c.setFillColor(C_RED)
    c.circle(x2 + 3.2, ly1 + 3.5, 3.0, stroke=0, fill=1)
    c.setFillColor(C_SLATE_DARK)
    c.drawString(x2 + 9.5, ly1, "APC/BTR")

    x3 = x2 + 58
    c.setFillColor(C_EMERALD)
    ptk = c.beginPath()
    ptk.moveTo(x3 + 3.8, ly1 + 7.2)
    ptk.lineTo(x3, ly1)
    ptk.lineTo(x3 + 7.6, ly1)
    ptk.close()
    c.drawPath(ptk, stroke=0, fill=1)
    c.setFillColor(C_EMERALD_DARK)
    c.drawString(x3 + 10.5, ly1, "Dismount Sq")

    x4 = x3 + 72
    _draw_c2_symbol(c, x4 + 4.5, ly1 + 3.5, "C2", "BDE_FWD_CP", True, scale=0.82)
    c.setFillColor(C_NAVY)
    c.drawString(x4 + 12.0, ly1, "Fwd CP / Main TOC")

    x5 = x4 + 102
    _draw_c2_symbol(c, x5 + 4.5, ly1 + 3.5, "RADAR", "ZOOPARK_1M_CBR", True, scale=0.82)
    c.setFillColor(C_NAVY)
    c.drawString(x5 + 12.0, ly1, "Zoopark / Snow Drift")

    x6 = x5 + 102
    _draw_c2_symbol(c, x6 + 4.5, ly1 + 3.5, "ADA_C2", "SA19_SHORAD_S19P3", True, scale=0.82)
    c.setFillColor(C_NAVY)
    c.drawString(x6 + 12.0, ly1, "SA-17/19")

    # Row 2
    _draw_c2_symbol(c, lx + 4.0, ly2 + 3.5, "GCS_EW", "ORLAN_GCS_LEER3", True, scale=0.80)
    c.setFillColor(C_SLATE_DARK)
    c.drawString(lx + 11.5, ly2, "Orlan GCS / EW")

    rx2 = lx + 88
    _draw_c2_symbol(c, rx2 + 4.0, ly2 + 3.5, "CREDO_OP", "CREDO_M1_OP_1", True, scale=0.80)
    c.setFillColor(C_PURPLE_DARK)
    c.drawString(rx2 + 11.5, ly2, "Credo Crag / OP")

    rx3 = rx2 + 88
    c.saveState()
    c.setFillColorRGB(0.85, 0.47, 0.02, alpha=0.25)
    c.setStrokeColor(C_AMBER)
    c.setLineWidth(1.0)
    c.setDash([2.5, 1.5])
    c.rect(rx3, ly2, 11.5, 6.8, stroke=1, fill=1)
    c.restoreState()
    c.setFillColor(C_SLATE_DARK)
    c.drawString(rx3 + 14.5, ly2, "Occupied PAA / Coil")

    rx4 = rx3 + 104
    c.saveState()
    c.setStrokeColor(C_AMBER)
    c.setLineWidth(1.6)
    c.setDash([4.0, 2.0])
    c.line(rx4, ly2 + 3.5, rx4 + 13.0, ly2 + 3.5)
    c.restoreState()
    c.drawString(rx4 + 16.0, ly2, "PL PENELOPE / Tether")

    rx5 = rx4 + 116
    c.saveState()
    c.setFillColorRGB(0.86, 0.15, 0.15, alpha=0.22)
    c.setStrokeColor(C_RED)
    c.setLineWidth(1.1)
    c.setDash([2.5, 1.5])
    c.circle(rx5 + 4.2, ly2 + 3.5, 3.8, stroke=1, fill=1)
    c.restoreState()
    c.setFillColor(C_RED_DARK)
    c.drawString(rx5 + 11.0, ly2, "<200m Jam")

    c.showPage()
    c.save()
    return _pdf_bytes_to_png_and_audit(buf.getvalue(), out_png, dpi=DPI_OUT)


# ---------------------------------------------------------------------------
# PLATE 7: Refreshed +15% Bolder 5 Doors + 4 Bowls + Red PAAs + E-NAIs (P10)
# ---------------------------------------------------------------------------
def _door_visual_style(door: dict[str, Any]) -> tuple[Any, str, bool]:
    suit = door.get("suitability", {})
    mtzd = str(suit.get("mtzd", "")).upper()
    ifv = str(suit.get("ifv", "")).upper()
    if mtzd == "PRIMARY":
        return C_EMERALD, "ALL · PRIMARY", False
    if ifv == "UNIQUE_BYPASS" or mtzd == "CHOKED":
        return C_PURPLE, "IFV/TK ONLY", True
    if mtzd == "TIGHT":
        return C_AMBER, "APC/IFV/TK (MTZD TIGHT)", False
    return C_SKY, "MTZD/APC PREF", False


def _draw_arrowhead(c: canvas.Canvas, x0: float, y0: float, x1: float, y1: float, col: Any, size: float = 6.6) -> None:
    ang = math.atan2(y1 - y0, x1 - x0)
    p = c.beginPath()
    p.moveTo(x1, y1)
    p.lineTo(x1 - size * math.cos(ang - 0.45), y1 - size * math.sin(ang - 0.45))
    p.lineTo(x1 - size * math.cos(ang + 0.45), y1 - size * math.sin(ang + 0.45))
    p.close()
    c.saveState()
    c.setFillColor(col)
    c.drawPath(p, stroke=0, fill=1)
    c.restoreState()


def render_5doors_bowls_plate(
    data: dict[str, Any],
    baseplate_path: Path,
    out_png: Path,
) -> dict[str, Any]:
    """Render 1983 x 2261 px (250 DPI) +15% Bolder 5 Doors + 4 Bowls + Red PAAs + E-NAIs Plate."""
    meta = data.get("meta", {})
    bounds = meta.get("bounds", [526000.0, 3892000.0, 563000.0, 3935000.0])
    xmin, ymin, xmax, ymax = [float(b) for b in bounds]
    bw, bh = xmax - xmin, ymax - ymin

    doors = data.get("northern_entry_doors", [])
    bowls = data.get("reconsolidation_bowls", [])
    red_paas = data.get("red_paas", [])
    red_nais = data.get("red_enemy_nais", [])
    if not doors or not bowls:
        raise ValueError("Missing northern_entry_doors or reconsolidation_bowls in JSON.")

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(DOORS_W_PT, DOORS_H_PT))
    c.setFillColor(C_WHITE)
    c.rect(0, 0, DOORS_W_PT, DOORS_H_PT, stroke=0, fill=1)

    map_h = 582.0
    map_w = map_h * (bw / bh)  # 500.791 pt exact 37:43 metric aspect!
    map_x0 = 43.0
    map_y0 = 54.0
    map_x1 = map_x0 + map_w
    map_y1 = map_y0 + map_h

    def utm_to_pt(ux: float, uy: float) -> tuple[float, float]:
        return (
            map_x0 + ((ux - xmin) / bw) * map_w,
            map_y0 + ((uy - ymin) / bh) * map_h,
        )

    c.drawImage(ImageReader(str(baseplate_path)), map_x0, map_y0, width=map_w, height=map_h, preserveAspectRatio=True)

    c.saveState()
    clip = c.beginPath()
    clip.rect(map_x0, map_y0, map_w, map_h)
    c.clipPath(clip, stroke=0, fill=0)

    # 1. 10m 3DEP band + 5 km grid + Phase Lines
    _, py_pen = utm_to_pt(xmin, float(meta.get("lidar_cutoff_y", 3925000.0)))
    if py_pen < map_y1:
        c.setFillColorRGB(0.85, 0.47, 0.02, alpha=0.08)
        c.rect(map_x0, py_pen, map_w, map_y1 - py_pen, stroke=0, fill=1)

    c.setStrokeColorRGB(0.15, 0.23, 0.35, alpha=0.20)
    c.setLineWidth(0.4)
    for e_km in range(530, 565, 5):
        px, _ = utm_to_pt(e_km * 1000.0, ymin)
        c.line(px, map_y0, px, map_y1)
    for n_km in range(3895, 3936, 5):
        _, py = utm_to_pt(xmin, n_km * 1000.0)
        c.line(map_x0, py, map_x1, py)

    c.saveState()
    c.setStrokeColor(C_AMBER)
    c.setLineWidth(1.8)
    c.setDash([6.0, 3.0])
    c.line(map_x0, py_pen, map_x1, py_pen)
    _, py_ann = utm_to_pt(xmin, 3903500.0)
    c.setStrokeColor(C_BLUE)
    c.setLineWidth(1.1)
    c.setDash([4.5, 3.0])
    c.line(map_x0, py_ann, map_x1, py_ann)
    c.restoreState()

    placer = _PillPlacer(map_x0, map_y0, map_x1, map_y1)

    # Crisp >= 9.6 pt Phase Line Pills (9.6 * 0.866 = 8.31 pt effective printed!)
    for py_l, ptxt, pbg, pbd, pfg, right_side in [
        (py_pen, "PL PENELOPE (N 3925 | 4m · 10m)", C_BG_AMBER, C_AMBER, colors.HexColor("#92400E"), False),
        (py_ann, "PL ANNIE (N 3903.5)", C_BG_BLUE, C_BLUE, C_BLUE, True),
    ]:
        pw = stringWidth(ptxt, "Helvetica-Bold", 9.6) + 9.0
        px_l = (map_x1 - pw - 4.0) if right_side else (map_x0 + 4.0)
        c.saveState()
        c.setFillColor(pbg)
        c.setStrokeColor(pbd)
        c.setLineWidth(0.85)
        c.roundRect(px_l, py_l + 2.2, pw, 14.2, 2.4, stroke=1, fill=1)
        c.setFont("Helvetica-Bold", 9.6)
        c.setFillColor(pfg)
        c.drawString(px_l + 4.5, py_l + 5.6, ptxt)
        c.restoreState()
        placer.reserve(px_l - 2, py_l, px_l + pw + 3, py_l + 18)

    # 2. 4 Reconsolidation Bowls
    bowl_anchors: list[tuple[dict[str, Any], float, float]] = []
    for b in bowls:
        b_id = str(b.get("id", "")).upper()
        bxy = b.get("xy") or b.get("center_xy") or b.get("center") or [545000.0, 3920000.0]
        bx, by = utm_to_pt(float(bxy[0]), float(bxy[1]))
        is_ext = "SILURIAN" in b_id or bool(b.get("is_external_pointer"))
        if is_ext:
            ax_e = min(map_x1 - 5.0, bx)
            c.saveState()
            c.setStrokeColor(C_TEAL)
            c.setLineWidth(2.8)
            c.line(ax_e - 26.0, by, ax_e - 2.0, by)
            _draw_arrowhead(c, ax_e - 26.0, by, ax_e - 1.0, by, C_TEAL, size=7.2)
            c.restoreState()
            bowl_anchors.append((b, ax_e - 14.0, by))
        else:
            rx_pt = (float(b.get("rad_x", 3000.0)) / bw) * map_w
            ry_pt = (float(b.get("rad_y", 1800.0)) / bh) * map_h
            c.saveState()
            c.setFillColorRGB(0.05, 0.58, 0.53, alpha=0.14)
            c.setStrokeColor(C_TEAL)
            c.setLineWidth(1.65)
            c.setDash([5.5, 3.0])
            c.ellipse(bx - rx_pt, by - ry_pt, bx + rx_pt, by + ry_pt, stroke=1, fill=1)
            c.restoreState()
            bowl_anchors.append((b, bx, by))

    # 3. 8 Enemy Collection NAIs (magenta dotted ellipses underneath routes; bold 8.8 pt E1..E8 badges ON TOP!)
    enai_badge_queue: list[tuple[str, float, float]] = []
    for idx_n, en in enumerate(red_nais, start=1):
        exy = en.get("xy") or en.get("center_xy") or [540000.0, 3905000.0]
        ex, ey = utm_to_pt(float(exy[0]), float(exy[1]))
        rx_pt = max(9.5, (float(en.get("rad_x", 2000.0)) / bw) * map_w)
        ry_pt = max(7.0, (float(en.get("rad_y", 1300.0)) / bh) * map_h)
        c.saveState()
        c.setFillColorRGB(0.75, 0.15, 0.83, alpha=0.12)
        c.setStrokeColor(C_MAGENTA)
        c.setLineWidth(1.3)
        c.setDash([2.4, 2.0])
        c.ellipse(ex - rx_pt, ey - ry_pt, ex + rx_pt, ey + ry_pt, stroke=1, fill=1)
        c.restoreState()
        m_num = re.search(r"(\d+)", str(en.get("short_code") or en.get("code") or en.get("id") or idx_n))
        enai_badge_queue.append((f"E{m_num.group(1)}" if m_num else f"E{idx_n}", ex, ey))

    # 4. 5 DEM-Verified Northern Entry Doors (white-cased bold routes + bigger 10.2 pt numbered medallions!)
    door_anchors: list[tuple[dict[str, Any], float, float, Any, str]] = []
    for idx_d, dr in enumerate(doors, start=1):
        dnum = int(dr.get("door_num", idx_d))
        pts = dr.get("pts_xy", [])
        col, plat_tag, is_dashed = _door_visual_style(dr)
        if len(pts) >= 2:
            c.saveState()
            c.setLineCap(1)
            c.setLineJoin(1)
            p_cas = c.beginPath()
            px0, py0 = utm_to_pt(float(pts[0][0]), float(pts[0][1]))
            p_cas.moveTo(px0, py0)
            for ux, uy in pts[1:]:
                p_cas.lineTo(*utm_to_pt(float(ux), float(uy)))
            c.setStrokeColorRGB(1.0, 1.0, 1.0, alpha=0.84)
            c.setLineWidth(5.2 if dnum == 4 else 4.4)
            c.drawPath(p_cas, stroke=1, fill=0)

            c.setStrokeColor(col)
            c.setLineWidth(3.3 if dnum == 4 else 2.6)
            if is_dashed:
                c.setDash([6.5, 3.2])
            c.drawPath(p_cas, stroke=1, fill=0)
            c.restoreState()

            for frac_a in (0.36, 0.84):
                ai = max(1, min(len(pts) - 1, int(round(frac_a * (len(pts) - 1)))))
                ax0, ay0 = utm_to_pt(float(pts[ai - 1][0]), float(pts[ai - 1][1]))
                ax1, ay1 = utm_to_pt(float(pts[ai][0]), float(pts[ai][1]))
                _draw_arrowhead(c, ax0, ay0, ax1, ay1, col, size=6.8)

        gxy = dr.get("gate_xy") or (pts[0] if pts else [545000.0, 3934000.0])
        gx, gy = utm_to_pt(float(gxy[0]), float(gxy[1]))
        gx_c = max(map_x0 + 13.0, min(map_x1 - 13.0, gx))
        gy_c = max(map_y0 + 13.0, min(map_y1 - 13.0, gy))
        c.saveState()
        c.setFillColor(col)
        c.setStrokeColor(C_WHITE)
        c.setLineWidth(1.65)
        c.circle(gx_c, gy_c, 9.4, stroke=1, fill=1)
        c.setFont("Helvetica-Bold", 10.8)
        c.setFillColor(C_WHITE)
        c.drawCentredString(gx_c, gy_c - 3.8, str(dnum))
        c.restoreState()
        placer.reserve(gx_c - 11.5, gy_c - 11.5, gx_c + 11.5, gy_c + 11.5)
        door_anchors.append((dr, gx_c, gy_c, col, plat_tag))

    # 4b. Crisp 9.6 pt E1..E10 Badge Chips ON TOP of Door Routes!
    for etag, ex, ey in enai_badge_queue:
        if etag == "E3":
            ecands = [(-32, 8), (-32, -18), (14, 8), (-10, 14)]
        elif etag == "E8":
            ecands = [(-32, -6), (14, -6), (-10, 12), (-30, 12)]
        elif etag == "E9":
            ecands = [(10, -8), (10, 8), (-26, -8), (10, -22)]
        elif etag == "E10":
            ecands = [(-16, 10), (-16, -20), (14, 4), (-34, 4)]
        else:
            ecands = [(-11, -7), (8, -7), (-11, 8), (-24, -7)]
        placer.place(
            c,
            ex,
            ey,
            [etag],
            C_WHITE,
            C_MAGENTA_DARK,
            C_WHITE,
            ecands,
            font_size=9.4,
            draw_leader=(etag in ("E3", "E8", "E9", "E10")),
            pad_x=3.8,
            pad_y=1.8,
        )

    # 5. Crisp 9.6 pt 6 Red Planned Artillery Areas (PAA-1..6)
    for idx_p, paa in enumerate(red_paas, start=1):
        pxy = paa.get("xy") or paa.get("center_xy") or [550000.0, 3915000.0]
        px, py = utm_to_pt(float(pxy[0]), float(pxy[1]))
        rx_pt = max(6.4, (float(paa.get("rad_x", 380.0)) / bw) * map_w)
        ry_pt = max(4.6, (float(paa.get("rad_y", 240.0)) / bh) * map_h)
        c.saveState()
        c.setFillColorRGB(0.86, 0.15, 0.15, alpha=0.26)
        c.setStrokeColor(C_RED)
        c.setLineWidth(1.4)
        c.setDash([3.2, 1.8])
        c.roundRect(px - rx_pt, py - ry_pt, 2.0 * rx_pt, 2.0 * ry_pt, 2.0, stroke=1, fill=1)
        c.restoreState()

        m_p = re.search(r"(\d+)", str(paa.get("code") or paa.get("id") or idx_p))
        p_code = f"PAA-{m_p.group(1)}" if m_p else f"PAA-{idx_p}"
        p_cands = [(12, 4), (-58, 4), (12, -18), (-58, -18), (16, 18), (-60, 18)]
        if p_code in ("PAA-1", "PAA-5"):
            p_cands = [(-60, 4), (-60, -18), (12, 6)]
        elif p_code in ("PAA-2", "PAA-4"):
            p_cands = [(12, -16), (12, 6), (-58, -18)]
        placer.place(
            c,
            px,
            py,
            [p_code],
            C_WHITE,
            C_RED_DARK,
            C_WHITE,
            p_cands,
            font_size=9.6,
            draw_leader=True,
            pad_x=4.2,
            pad_y=1.9,
        )

    # 6. Crisp >= 9.6 pt Callouts for All 5 Doors & 4 Reconsolidation Bowls!
    for dr, gx, gy, col, plat_tag in door_anchors:
        dnum = int(dr.get("door_num", 1))
        sname = sanitize_s2_text(dr.get("short_name") or dr.get("name") or f"Door {dnum}")
        sname_clean = re.sub(r"^(?:Door\s*\d+\s*[:\-]?\s*|D\d+\s+)", "", sname, flags=re.IGNORECASE).strip()
        max_sl = float(dr.get("max_slope_deg", 12.0) or 12.0)
        line1 = f"DOOR {dnum}: {sname_clean}"
        pt_compact = plat_tag.replace(" (MTZD TIGHT)", " (TIGHT)")
        line2 = f"{pt_compact} (<={max_sl:.0f} deg)"
        if dnum == 1:
            cands = [(14, -20), (14, -40), (14, 4)]
        elif dnum == 2:
            cands = [(-90, -44), (16, -26), (-175, -24)]
        elif dnum == 3:
            cands = [(-158, -36), (-168, -56), (14, -32)]
        elif dnum == 4:
            cands = [(-176, -30), (-184, -52), (-170, 20)]
        else:
            cands = [(14, 12), (14, -34), (14, 34)]
        placer.place(c, gx, gy, [line1, line2], col, colors.Color(1.0, 1.0, 1.0, alpha=0.96), C_NAVY, cands, font_size=9.6, draw_leader=True, pad_x=4.4, pad_y=2.0)

    for b, bx, by in bowl_anchors:
        b_id = str(b.get("id", "")).upper()
        if "SILURIAN" in b_id:
            blines = ["-> SILURIAN (15-26k E)", "External DIV Bowl"]
            bcands = [(-168, 12), (-168, -36), (-172, 34)]
        elif "LEACH" in b_id:
            blines = ["LEACH LAKE (20.5k)", "0-2 deg BDE Basin"]
            bcands = [(-98, -16), (-162, -20), (14, -24)]
        elif "BARASU" in b_id:
            blines = ["BARASU BOWL (2.2k)", "Un-Bunch & E1/E2 Fork"]
            bcands = [(-158, 16), (-158, -36), (-164, 34)]
        else:
            blines = ["IRON TRIANGLE / SIBERIA", "Assault & CAR Coil"]
            bcands = [(-166, -38), (16, -40), (-166, 26)]
        placer.place(c, bx, by, blines, C_TEAL, C_BG_CYAN, colors.HexColor("#115E59"), bcands, font_size=9.6, draw_leader=True, pad_x=4.2, pad_y=1.9)

    # 7. v13 Paired Blink-Mode Counter-UAS Sentinel Radar Benches (9.6 pt bold!)
    benches = data.get("c2_sensor_network_meta", {}).get("blue_sentinel_benches", [])
    for idx_sb, sb in enumerate(benches):
        sxy = sb.get("xy")
        if not sxy:
            continue
        sx, sy = utm_to_pt(float(sxy[0]), float(sxy[1]))
        if not (map_x0 <= sx <= map_x1 and map_y0 <= sy <= map_y1):
            continue
        c.saveState()
        dr = 6.2
        c.setFillColor(C_BLUE)
        c.setStrokeColor(C_WHITE)
        c.setLineWidth(1.4)
        p = c.beginPath()
        p.moveTo(sx, sy + dr)
        p.lineTo(sx + dr, sy)
        p.lineTo(sx, sy - dr)
        p.lineTo(sx - dr, sy)
        p.close()
        c.drawPath(p, stroke=1, fill=1)
        c.setFillColor(C_WHITE)
        c.circle(sx, sy, 1.7, stroke=0, fill=1)
        c.restoreState()
        placer.reserve(sx - 7.5, sy - 7.5, sx + 7.5, sy + 7.5)
        elev_m = float(sb.get("elev_m", 0.0) or 0.0)
        is_pioneer = "PIONEER" in str(sb.get("id", "")).upper()
        sb_lines = (
            [f"Sentinel: Pioneer ({elev_m:.0f}m)", "Blink C-UAS (30k Orlan)"]
            if is_pioneer
            else [f"Sentinel: Langford ({elev_m:.0f}m)", "Paired Blink (30k Orlan)"]
        )
        sb_cands = [(14, 16), (14, -36), (14, 44)] if is_pioneer else [(-168, 14), (16, 14), (-168, -32)]
        placer.place(c, sx, sy, sb_lines, C_BLUE, C_BG_BLUE, C_BLUE, sb_cands, font_size=9.6, draw_leader=True, pad_x=4.0, pad_y=1.9)

    c.restoreState()  # End map clip

    # Crisp frame & bigger 9.8 pt UTM Ticks
    c.setStrokeColor(C_SLATE_DARK)
    c.setLineWidth(1.1)
    c.rect(map_x0, map_y0, map_w, map_h, stroke=1, fill=0)

    c.setFont("Helvetica-Bold", 9.8)
    c.setFillColor(C_SLATE)
    for n_km in range(3895, 3936, 5):
        _, py = utm_to_pt(xmin, n_km * 1000.0)
        c.line(map_x0 - 3.5, py, map_x0, py)
        c.drawRightString(map_x0 - 5.5, py - 3.3, str(n_km))
    for e_km in range(530, 565, 5):
        px, _ = utm_to_pt(e_km * 1000.0, ymin)
        c.line(px, map_y0 - 3.5, px, map_y0)
        c.drawCentredString(px, map_y0 - 14.2, f"E {e_km}")

    # Crisp 9.6 pt Bold 2-Row Bottom Legend Strip (9.6 * 0.866 = 8.31 pt effective printed!)
    ly1, ly2 = 23.0, 8.5
    lx = 10.0
    fs_d = 9.6
    c.setFont("Helvetica-Bold", fs_d)
    items_r1 = [
        (C_EMERALD, False, "D4: PRIMARY"),
        (C_SKY, False, "D1 & D5: MTZD/APC"),
        (C_AMBER, False, "D2: APC/IFV/TK"),
        (C_PURPLE, True, "D3: IFV/TK ONLY"),
    ]
    cur_x = lx
    for col_l, dash_l, txt_l in items_r1:
        c.saveState()
        c.setStrokeColor(col_l)
        c.setLineWidth(2.8)
        if dash_l:
            c.setDash([4.5, 2.2])
        c.line(cur_x, ly1 + 3.4, cur_x + 14.0, ly1 + 3.4)
        c.restoreState()
        c.setFont("Helvetica-Bold", fs_d)
        c.setFillColor(C_SLATE_DARK)
        c.drawString(cur_x + 17.0, ly1, txt_l)
        cur_x += 17.0 + stringWidth(txt_l, "Helvetica-Bold", fs_d) + 15.0

    cur_x = lx
    c.saveState()
    c.setFillColorRGB(0.05, 0.58, 0.53, alpha=0.18)
    c.setStrokeColor(C_TEAL)
    c.setLineWidth(1.25)
    c.setDash([3.0, 1.5])
    c.ellipse(cur_x, ly2 + 0.4, cur_x + 14.0, ly2 + 7.6, stroke=1, fill=1)
    c.restoreState()
    c.setFont("Helvetica-Bold", fs_d)
    c.setFillColor(C_SLATE_DARK)
    t_b1 = "Reconsol. Bowl (4)"
    c.drawString(cur_x + 17.5, ly2, t_b1)
    cur_x += 17.5 + stringWidth(t_b1, "Helvetica-Bold", fs_d) + 16.0

    c.saveState()
    c.setFillColorRGB(0.86, 0.15, 0.15, alpha=0.25)
    c.setStrokeColor(C_RED)
    c.setLineWidth(1.25)
    c.setDash([2.8, 1.6])
    c.rect(cur_x, ly2 + 0.4, 13.5, 7.2, stroke=1, fill=1)
    c.restoreState()
    c.setFillColor(C_RED_DARK)
    t_b2 = "Red PAA-1..6 (<=5.0 deg)"
    c.drawString(cur_x + 17.0, ly2, t_b2)
    cur_x += 17.0 + stringWidth(t_b2, "Helvetica-Bold", fs_d) + 16.0

    c.saveState()
    c.setFillColorRGB(0.75, 0.15, 0.83, alpha=0.14)
    c.setStrokeColor(C_MAGENTA)
    c.setLineWidth(1.25)
    c.setDash([2.0, 1.6])
    c.ellipse(cur_x, ly2 + 0.4, cur_x + 13.5, ly2 + 7.4, stroke=1, fill=1)
    c.restoreState()
    c.setFillColor(C_MAGENTA_DARK)
    t_b3 = "E-NAI (E1..E10)"
    c.drawString(cur_x + 17.0, ly2, t_b3)
    cur_x += 17.0 + stringWidth(t_b3, "Helvetica-Bold", fs_d) + 16.0

    c.saveState()
    c.setFillColor(C_BLUE)
    c.setStrokeColor(C_WHITE)
    c.setLineWidth(0.9)
    psb = c.beginPath()
    psb.moveTo(cur_x + 4.5, ly2 + 8.0)
    psb.lineTo(cur_x + 9.0, ly2 + 4.0)
    psb.lineTo(cur_x + 4.5, ly2)
    psb.lineTo(cur_x, ly2 + 4.0)
    psb.close()
    c.drawPath(psb, stroke=1, fill=1)
    c.restoreState()
    c.setFillColor(C_BLUE)
    c.drawString(cur_x + 12.0, ly2, "Sentinel (2)")

    c.showPage()
    c.save()
    return _pdf_bytes_to_png_and_audit(buf.getvalue(), out_png, dpi=DPI_OUT)


def generate_all_dedicated_plates(
    json_path: Path = DEFAULT_JSON,
    baseplate_path: Path = DEFAULT_BASEPLATE,
    out_dir: Path = WARGAME_DIR,
) -> dict[str, Any]:
    if not json_path.exists():
        raise FileNotFoundError(f"Kinematic JSON not found: {json_path}")
    data = json.loads(json_path.read_text(encoding="utf-8"))
    bounds = tuple(float(b) for b in data.get("meta", {}).get("bounds", [526000.0, 3892000.0, 563000.0, 3935000.0]))
    # Exact requested hourly framing: E 526-563k x N 3893.5-3935k (37 x 41.5 km)
    hourly_crop = (bounds[0], 3893500.0, bounds[2], bounds[3])
    baseplate_reader = _make_cropped_baseplate_reader(baseplate_path, bounds, hourly_crop)

    results: list[dict[str, Any]] = [
        render_p07_overview_v13(data, baseplate_path, out_dir / "_plate_p07_northern_march_v13.png"),
        render_column_rulers_large(data, out_dir / "_plate_column_rulers_large.png"),
        render_gate_accordion_v13(data, out_dir / "_plate_gate_accordion_v13.png"),
        render_dual_marey_fullpage(data, out_dir / "_plate_dual_marey_fullpage.png"),
    ]
    for sp in HOURLY_FULL_SPECS:
        results.append(render_hourly_full_pure_map(data, baseplate_reader, hourly_crop, sp, out_dir / sp["file"]))
    results.append(render_5doors_bowls_plate(data, baseplate_path, out_dir / "_plate_5doors_bowls.png"))

    # Compute exact v14 11x17 effective printed font size floor (>= 8.0 pt HARD GATE!)
    for r in results:
        fname = Path(r["png_path"]).name
        slot = PLATE_PRINT_SLOTS_IN.get(fname)
        if slot:
            scale_x = (slot[0] * DPI_OUT) / max(1, int(r["width_px"]))
            scale_y = (slot[1] * DPI_OUT) / max(1, int(r["height_px"]))
            pscale = min(scale_x, scale_y)
            eff_pt = float(r["min_font_pt"]) * pscale
            r["print_slot_in"] = [slot[0], slot[1]]
            r["print_scale"] = round(pscale, 4)
            r["effective_min_font_pt"] = round(eff_pt, 2)
            r["effective_floor_ok"] = eff_pt >= 8.0
            r["clean"] = bool(r["clean"]) and r["effective_floor_ok"]

    db_sha = sha256_file(DB_PATH) if DB_PATH.exists() else "MISSING"
    all_clean = all(r["clean"] for r in results) and (db_sha == EXPECTED_DB_SHA256)
    return {
        "version": data.get("meta", {}).get("version"),
        "plates": results,
        "db_sha256_ok": (db_sha == EXPECTED_DB_SHA256),
        "all_clean": all_clean,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate all 9 dedicated v13 250-DPI BIG-FONT PNG plates for Catalog Act 0 (P07-P14).")
    parser.add_argument("--json", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--baseplate", type=Path, default=DEFAULT_BASEPLATE)
    parser.add_argument("--out-dir", type=Path, default=WARGAME_DIR)
    args = parser.parse_args(argv)

    rep = generate_all_dedicated_plates(json_path=args.json, baseplate_path=args.baseplate, out_dir=args.out_dir)
    print(json.dumps(rep, indent=2))
    return 0 if rep.get("all_clean") else 1


if __name__ == "__main__":
    raise SystemExit(main())
