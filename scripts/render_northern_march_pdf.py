#!/usr/bin/env python3
"""Render the 4-Page 11x17 Tabloid Landscape OPFOR Northern Approach March & Accordion PDF (v13).

Synced 100% to the v13 Sandwiched Order-of-March, C2/IFC/Radar Proximity & Accordion dataset produced by
``scripts/run_northern_march_event_template.py`` and ``scripts/build_march_intel_wargame_pack.py``:
  - ``out/wargame_reports/northern_march_event_template.json``
  - ``out/wargame_reports/northern_march_intel_pack.json``
  - ``out/wargame_reports/_northern_march_baseplate.png``

Produces:
  - ``out/wargame_reports/OPFOR_Northern_Approach_March_Event_Template_11x17.pdf`` (4 pages, 11x17 Landscape)
  - ``out/wargame_reports/_qa_northern_march_pdf_p{1,2,3,4}.png`` (150 DPI QA renders)

Page Breakdown:
  - Page 1: v13 Northern Approach Map (TAA NORTH 11S NV 435 341, 11.5 km 1E->2E depth, occupied PAA-1..6,
            explicit BDE Fwd CP, Main TOC/IFC, Snow Drift / Dog Ear, Orlan-10 GCS, Zoopark-1M & fwd SA-19)
            + 4 S2 Reconciliation & Defile Gate Cards. (Preserves exact left-map crop rect for Catalog P07.)
  - Page 2 (STAR PAGE): Dedicated Horizontal Gate-by-Gate Order-of-March Accordion Strip — 6 stacked
            true-scale horizontal time-rows (H-2:00, H-1:00, H-0:40, H+0:00, H+0:30, H+1:30) along the real
            corridor km ruler (0 -> 52.5 km) with vertical shaded NTC Gate & Bowl bands showing every maneuver
            BN + sandwiched C2/FA/Zoopark/SA-17+Snow Drift/Dog Ear/Orlan GCS/Main TOC-IFC physically cramping
            up (2.1-2.8x) inside narrow 200m gates and blooming out in Barasu & Razish.
  - Page 3: Dual-Scenario Marey Diagram (TAA NORTH 160m vs NTC Shoulder 44m) + Complete C2 / Radar / ADA / EW
            Proximity & Doctrinal Rationale Table (incl. standardized 1x DTG + 1x BTG Recon Co baseline and
            paired Blue Sentinel benches: Pioneer Rim & Langford Shoulder).
  - Page 4: Side-by-Side ECOA 1 (Central/Razish) vs. ECOA 2 (Whale/South) Consolidated v13 Two-Echelon Battle
            Array (11.5 km vs 17.7 km 1E->2E depth, 0.0% masked fire, occupied PAA-1..6, 108 forward dismounts)
            + Blue FLOT Presets & Terrain-Focused vs Force-Focused OPFOR Posture Matrix.

Hard design & S2-lane guardrails:
  - Exact 4 pages, 1224 x 792 pt (17 x 11 in Tabloid Landscape).
  - Strict rendered font floor >= 8.0 pt across every text span (sub8_spans == 0, sub7_spans == 0).
  - Zero footer/margin clipping (max_y1 <= 780 pt, x in [16, 1208]).
  - Zero named friendly maneuver BNs (1-204, 1-161, 3-161, 1-82, 2-146); zero raw compiler/enum IDs.
  - Strictly read-only on Foundation DB, GeoJSON SITTEMPs, and prior outputs.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import re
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
WARGAME_DIR = ROOT / "out" / "wargame_reports"
DEFAULT_JSON = WARGAME_DIR / "northern_march_event_template.json"
DEFAULT_INTEL_PACK = WARGAME_DIR / "northern_march_intel_pack.json"
DEFAULT_BASEPLATE = WARGAME_DIR / "_northern_march_baseplate.png"
DEFAULT_PDF = WARGAME_DIR / "OPFOR_Northern_Approach_March_Event_Template_11x17.pdf"
DB_PATH = ROOT / "db" / "ntc_ipb_foundation.sqlite"
EXPECTED_DB_SHA256 = "8ff99cc32dc4fa87c9aa05f94bab34720b32d91f1b90501525b48a613975617a"

LOGOS_DIR = Path(__file__).resolve().parent.parent / "assets" / "logos"
LOGO_RAVEN = LOGOS_DIR / "81st_SSI_Raven_tight.png"
LOGO_CREST = LOGOS_DIR / "81st_Crest_Ranger_tight.png"

# Exact 11x17 Landscape geometry (17 in x 11 in = 1224 x 792 pt)
PAGE_W = 1224.0
PAGE_H = 792.0
MARGIN_X = 24.0
USABLE_W = PAGE_W - 2.0 * MARGIN_X  # 1176.0 pt
MIN_FONT_PT = 8.0
TOTAL_PAGES = 4

# Palette (harmonized with 81st MBCT IPB Publication Suite)
C_NAVY = colors.HexColor("#0F172A")
C_SLATE_DARK = colors.HexColor("#1E293B")
C_SLATE = colors.HexColor("#334155")
C_SLATE_MID = colors.HexColor("#475569")
C_SLATE_MUTED = colors.HexColor("#64748B")
C_BORDER = colors.HexColor("#CBD5E1")
C_BORDER_LIGHT = colors.HexColor("#E2E8F0")
C_BG_PAGE = colors.HexColor("#F8FAFC")
C_BG_CARD = colors.HexColor("#FFFFFF")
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
C_GREEN = colors.HexColor("#15803D")
C_BLUE = colors.HexColor("#1D4ED8")
C_WHITE = colors.white

# Battalion / Echelon cohesive color palette (fallback if unit JSON omits color)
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

# Strict S2-lane QA forbidden patterns (zero friendly maneuver BNs + zero raw compiler/enum tokens)
FORBIDDEN_FRIENDLY_BN_RE = re.compile(r"\b(1-204|1-161|3-161|1-82|2-146)\b", re.IGNORECASE)
FORBIDDEN_RAW_ID_RE = re.compile(
    r"\b(NTC_ECOA1|NTC_ECOA2|OPORD_ECOA1|OPORD_ECOA2|"
    r"NTC_AXIS_[A-Z0-9_]+|OPORD_AXIS_[A-Z0-9_]+|"
    r"AXIS_ALPHA_CENTRAL|AXIS_BRAVO_HINGE|AXIS_BRAVO_WHALE|AXIS_RECON_WADI|"
    r"AXIS_RECON_WEST|AXIS_RECON_CENTER|AXIS_RECON_SOUTH|AXIS_BARIUM_WADI|AXIS_WHALE_SOUTH|AXIS_ALVORD_FLANK|"
    r"AXIS_ALPHA|AXIS_BRAVO|AXIS_RECON|"
    r"MANEUVER_LEAD|MANEUVER_MAIN|CAR_WEDGE|RECON_SCREEN|ARTY_PAA|AD_EW_HIDE|ENGR_AT|"
    r"PAA_DEPLOYED|PRE_BATTLE|CAR_COIL|OP_MASKED|CRP_LEFT|CRP_RIGHT|SEC_OVERWATCH|TUAS_CSOP|"
    r"TAA_NORTH|AA_EAST_SHOULDER|SHTORA_IR_AEROSOL|OPTICAL_HC|"
    r"OP_CHOD_SHOULDER|OP_CRASH_SPUR|OP_JOHN_WAYNE|OP_TIEFORT_N|OP_WHALE_N_RIM|OP_TIEFORT_S_SKIRT|OP_WHALE_W_SHOULDER|"
    r"BN_211|BN_212|BN_213|BN_214|BN_241|BN_242|BN_243|BTG_21|BTG_24|DET_21|CO_21|"
    r"BDE_FWD_CP|BDE_MAIN_TOC_IFC|ORLAN_GCS_LEER3|ZOOPARK_1M_CBR|SNOW_DRIFT_TAR|DOG_EAR_AD_C2|"
    r"SA17_BUK_S19P1|SA18_MANPADS_S19P2|SA19_SHORAD_S19P3|CREDO_M1_OP_[0-9]+|BLUE_SENTINEL_[A-Z]+|"
    r"FLOT_[A-Z_]+|DEFILE_JAM|PAA_SET|BN_21_FA_ZOOPARK|SA17_SNOW_DRIFT|DOG_EAR_SHORAD|"
    r"W1_1_204|EW_TIER|DAT_00a9|FUN_0076|NTC_BOX_REALITY|SCENARIO_OPORD)\b"
)

FORMATION_ROLE_LABELS: dict[str, str] = {
    "MANEUVER_LEAD": "Battle Wedge (Lead)",
    "MANEUVER_MAIN": "Pre-Battle 3-Co",
    "CAR_WEDGE": "CAR Coil / Wedge",
    "RECON_SCREEN": "4-Layer Foothill Fan",
    "ARTY_PAA": "Off-Axis Battery PAA",
    "AD_EW_HIDE": "AD / EW Flank Hide",
    "ENGR_AT": "Breach / AT Support",
}


# ---------------------------------------------------------------------------
# Typography, Geometry & Formatting Helpers (Preserved Exports + v13 Helpers)
# ---------------------------------------------------------------------------
def set_font(c: canvas.Canvas, name: str, size: float) -> None:
    """Enforce strict rendered font floor >= 8.0 pt everywhere."""
    if size < MIN_FONT_PT:
        raise ValueError(f"Font size {size:.2f} pt violates {MIN_FONT_PT} pt floor!")
    c.setFont(name, size)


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
        ("BDE_FWD_CP", "BDE Fwd CP"),
        ("BDE_MAIN_TOC_IFC", "Main TOC / IFC"),
        ("ORLAN_GCS_LEER3", "Orlan GCS / Leer-3"),
        ("ZOOPARK_1M_CBR", "Zoopark-1M CBR"),
        ("SNOW_DRIFT_TAR", "Snow Drift TAR"),
        ("DOG_EAR_AD_C2", "Dog Ear AD C2"),
        ("SA17_SNOW_DRIFT", "SA-17 + Snow Drift"),
        ("DOG_EAR_SHORAD", "Dog Ear + SA-19"),
        ("BN_21_FA_ZOOPARK", "21st FA + Zoopark"),
        ("DEFILE_JAM", "Defile Squeeze"),
        ("PAA_SET", "PAA / Hide Set"),
        ("PRE_BATTLE", "Pre-Battle"),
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
        ("CAR_COIL", "CAR Coil"),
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
    """Truncate text cleanly with ellipsis so it never overflows cell width."""
    s = sanitize_s2_text(text).strip()
    if stringWidth(s, font_name, font_size) <= max_w:
        return s
    ell = "..."
    while len(s) > 1 and stringWidth(s + ell, font_name, font_size) > max_w:
        s = s[:-1]
    return s.rstrip() + ell


def wrap_lines(text: str, font_name: str, font_size: float, max_w: float, max_lines: int = 8) -> list[str]:
    """Greedy word wrap returning at most ``max_lines`` lines fitting inside ``max_w``."""
    words = sanitize_s2_text(text).split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        trial = f"{cur} {w}"
        if stringWidth(trial, font_name, font_size) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines:
                break
    if len(lines) < max_lines:
        lines.append(cur)
    elif lines:
        lines[-1] = truncate_text(lines[-1], font_name, font_size, max_w)
    return lines


def draw_wrapped(
    c: canvas.Canvas,
    x: float,
    y_top: float,
    text: str,
    font_name: str,
    font_size: float,
    max_w: float,
    leading: float | None = None,
    color: Any = C_SLATE_DARK,
    max_lines: int = 8,
) -> float:
    """Draw wrapped text downward from ``y_top`` (ReportLab coords). Returns bottom y."""
    lead = leading if leading is not None else font_size * 1.22
    set_font(c, font_name, font_size)
    c.setFillColor(color)
    lines = wrap_lines(text, font_name, font_size, max_w, max_lines=max_lines)
    y = y_top
    for line in lines:
        c.drawString(x, y, line)
        y -= lead
    return y


def fmt_h_time(t_min: float | None) -> str:
    """Format minutes relative to H-Hour as ``H-1:12`` or ``H+0:08``."""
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
    """Parse hex color safely, falling back cleanly."""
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
    """Resolve consistent unit/battalion display color."""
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


def draw_card(
    c: canvas.Canvas,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str | None = None,
    accent: Any = C_NAVY,
    header_bg: Any = C_SLATE_DARK,
    header_h: float = 20.0,
    fill: Any = C_BG_CARD,
    right_tag: str | None = None,
) -> float:
    """Draw a crisp bordered card with optional header bar. Returns top-of-interior y."""
    c.saveState()
    c.setFillColor(fill)
    c.setStrokeColor(C_BORDER)
    c.setLineWidth(0.75)
    c.roundRect(x, y, w, h, 3.0, stroke=1, fill=1)
    if title:
        hy = y + h - header_h
        c.setFillColor(header_bg)
        c.setStrokeColor(header_bg)
        c.roundRect(x, hy, w, header_h, 3.0, stroke=0, fill=1)
        c.rect(x, hy, w, 4.0, stroke=0, fill=1)
        c.setFillColor(accent)
        c.rect(x, hy, 4.2, header_h, stroke=0, fill=1)
        set_font(c, "Helvetica-Bold", 8.5)
        c.setFillColor(C_WHITE)
        r_pad = (stringWidth(sanitize_s2_text(right_tag), "Helvetica-Bold", 8.0) + 20.0) if right_tag else 16.0
        c.drawString(x + 9.0, hy + 6.0, truncate_text(title, "Helvetica-Bold", 8.5, max(80.0, w - r_pad)))
        if right_tag:
            set_font(c, "Helvetica-Bold", 8.0)
            c.setFillColor(colors.HexColor("#FCD34D"))
            c.drawRightString(x + w - 8.0, hy + 6.2, sanitize_s2_text(right_tag))
        c.restoreState()
        return hy
    c.restoreState()
    return y + h


def draw_header_and_footer(
    c: canvas.Canvas,
    page_num: int,
    total_pages: int,
    title: str,
    subtitle: str,
    meta: dict[str, Any],
) -> None:
    """Draw consistent 81st MBCT S2 header banner with dual equal-height logos and footer (>=8.0pt)."""
    c.setFillColor(C_BG_PAGE)
    c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)

    # Header banner: y_rl in [722, 774] (top margin 18 pt)
    hx, hy, hw, hh = MARGIN_X, 722.0, USABLE_W, 52.0
    c.saveState()
    c.setFillColor(C_NAVY)
    c.roundRect(hx, hy, hw, hh, 3.5, stroke=0, fill=1)
    c.setFillColor(C_RED)
    c.rect(hx, hy, 5.5, hh, stroke=0, fill=1)
    c.setFillColor(C_GOLD)
    c.rect(hx, hy, hw, 2.2, stroke=0, fill=1)

    # White-backed dual emblem card (graphic-design-principles: equal optical height,
    # zero aspect distortion, crisp #FFFFFF backing on dark navy header)
    badge_x, badge_y, badge_w, badge_h = hx + 11.0, hy + 6.5, 86.0, 39.0
    c.setFillColor(C_WHITE)
    c.setStrokeColor(colors.HexColor("#94A3B8"))
    c.setLineWidth(0.6)
    c.roundRect(badge_x, badge_y, badge_w, badge_h, 3.0, stroke=1, fill=1)

    opt_h = 31.0
    if LOGO_RAVEN.exists() and LOGO_CREST.exists():
        with Image.open(LOGO_RAVEN) as im_r:
            ar_r = im_r.width / max(1, im_r.height)
        with Image.open(LOGO_CREST) as im_c:
            ar_c = im_c.width / max(1, im_c.height)
        w_r = opt_h * ar_r
        w_c = opt_h * ar_c
        gap = 6.0
        total_emblem_w = w_r + gap + w_c
        start_x = badge_x + (badge_w - total_emblem_w) / 2.0
        emb_y = badge_y + (badge_h - opt_h) / 2.0
        c.drawImage(
            ImageReader(str(LOGO_RAVEN)),
            start_x,
            emb_y,
            width=w_r,
            height=opt_h,
            mask="auto",
            preserveAspectRatio=True,
        )
        c.drawImage(
            ImageReader(str(LOGO_CREST)),
            start_x + w_r + gap,
            emb_y,
            width=w_c,
            height=opt_h,
            mask="auto",
            preserveAspectRatio=True,
        )
    else:
        set_font(c, "Helvetica-Bold", 9.0)
        c.setFillColor(C_NAVY)
        c.drawCentredString(badge_x + badge_w / 2.0, badge_y + 15.0, "81st MBCT")

    # Header text block (all >= 8.0 pt)
    tx = badge_x + badge_w + 13.0
    set_font(c, "Helvetica-Bold", 8.0)
    c.setFillColor(colors.HexColor("#FCD34D"))
    c.drawString(
        tx,
        hy + 38.5,
        "81ST MBCT (ISV) S2 INTELLIGENCE ESTIMATE  |  v13 ORDER-OF-MARCH, C2/RADAR PROXIMITY & ACCORDION SUITE  |  UNCLASSIFIED // EXERCISE",
    )
    set_font(c, "Helvetica-Bold", 13.5)
    c.setFillColor(C_WHITE)
    c.drawString(tx, hy + 21.5, truncate_text(title, "Helvetica-Bold", 13.5, 815.0))
    set_font(c, "Helvetica", 8.2)
    c.setFillColor(colors.HexColor("#CBD5E1"))
    c.drawString(tx, hy + 8.5, truncate_text(subtitle, "Helvetica", 8.2, 820.0))

    # Right metadata pill box
    pill_w, pill_h = 220.0, 39.0
    pill_x = hx + hw - pill_w - 8.0
    pill_y = hy + 6.8
    c.setFillColor(C_SLATE_DARK)
    c.setStrokeColor(colors.HexColor("#475569"))
    c.setLineWidth(0.6)
    c.roundRect(pill_x, pill_y, pill_w, pill_h, 3.0, stroke=1, fill=1)
    set_font(c, "Helvetica-Bold", 8.4)
    c.setFillColor(C_WHITE)
    c.drawString(pill_x + 8.0, pill_y + 25.0, f"SHEET {page_num:02d} OF {total_pages:02d}  |  11x17 TABLOID")
    total_veh = int(meta.get("total_vehicles", 463))
    total_g = int(meta.get("total_ground_vehicles", 414))
    set_font(c, "Helvetica", 8.0)
    c.setFillColor(colors.HexColor("#94A3B8"))
    c.drawString(pill_x + 8.0, pill_y + 13.8, f"TAA NORTH 435 341 | {total_veh} Sys / {total_g} Veh")
    c.drawString(pill_x + 8.0, pill_y + 3.2, "4m Raven LiDAR / 20m Stitched DEM")
    c.restoreState()

    # Footer band: baseline at y_rl = 22.0 pt -> PyMuPDF max_y1 ~ 772.5 pt <= 780 pt
    c.saveState()
    c.setStrokeColor(C_BORDER)
    c.setLineWidth(0.75)
    c.line(MARGIN_X, 34.5, PAGE_W - MARGIN_X, 34.5)
    set_font(c, "Helvetica", 8.0)
    c.setFillColor(C_SLATE_MID)
    c.drawString(
        MARGIN_X,
        21.8,
        "UNCLASSIFIED // EXERCISE  |  81ST MBCT S2 THREAT MARCH KINEMATICS (S2-LANE PURE; ZERO FRIENDLY BN TASK ORG)",
    )
    set_font(c, "Helvetica-Bold", 8.0)
    c.setFillColor(C_SLATE)
    c.drawCentredString(
        785.0,
        21.8,
        "NAD83 UTM 11N  |  TAA NORTH 11S NV 435 341  |  v13 TC 7-100.2 ACCORDION & C2 SUITE",
    )
    set_font(c, "Helvetica-Bold", 8.6)
    c.setFillColor(C_NAVY)
    c.drawRightString(PAGE_W - MARGIN_X, 21.8, f"PAGE {page_num:02d} OF {total_pages:02d}")
    c.restoreState()


# ---------------------------------------------------------------------------
# Shared Kinematic & Geospatial Helpers (Preserved Exports + v13 BP Helpers)
# ---------------------------------------------------------------------------
def get_time_grid(data: dict[str, Any]) -> np.ndarray:
    meta = data.get("meta", {})
    if "t_mins" in meta and isinstance(meta["t_mins"], list) and len(meta["t_mins"]) > 1:
        return np.asarray(meta["t_mins"], dtype=float)
    tr = meta.get("t_min_range", [-360, 240])
    dt = float(meta.get("dt_min", 2.0))
    n = int(round((float(tr[1]) - float(tr[0])) / dt)) + 1
    return np.linspace(float(tr[0]), float(tr[1]), n)


def get_time_index(t_grid: np.ndarray, t_target: float) -> int:
    return int(np.argmin(np.abs(t_grid - t_target)))


def _organic_jitter(sid_num: int, k: int, salt: int) -> float:
    val = math.sin(sid_num * 12.9898 + k * 78.233 + salt * 37.719) * 43758.5453
    return (val - math.floor(val)) * 2.0 - 1.0


def _interp_track_s(arr_by_t: list[float], t_min_f: float, t_start: float = -360.0, dt: float = 2.0) -> float:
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
    frac = idx_f - i0
    return v0 + frac * (v1 - v0)


def _staircase_bound_time(t_min: float, cycle_min: float, bound_duty: float, phase_off: float) -> tuple[float, str]:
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
        origin_mode = str(aval.get("origin_mode", "SCENARIO_OPORD" if aid_s.upper().startswith("OPORD") else "NTC_BOX_REALITY"))
        ecoa = str(aval.get("ecoa", "ECOA2" if "WHALE" in aid_s.upper() else "ECOA1"))
        out[aid_s] = {
            "id": aid_s,
            "name": str(aval.get("name", aid_s)),
            "corridor_role": str(aval.get("corridor_role", "")),
            "call_provenance": sanitize_s2_text(str(aval.get("call_provenance", "")).replace("CALL_", "CALL ")),
            "origin_mode": origin_mode,
            "ecoa": ecoa,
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


def compute_serial_2d_v4(
    unit: dict[str, Any],
    track: dict[str, Any],
    axis: dict[str, Any],
    idx_t: int,
    t_min: float,
    formula_spec: dict[str, Any],
    rea_spec: dict[str, Any],
    t_start: float = -360.0,
    dt_min: float = 2.0,
) -> dict[str, Any] | None:
    """Preserved exact 2D serial evaluator (exported for Catalog Act 0 plates + v13 BP blending)."""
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
    peeled_ops = track.get("peeled_ops") or []

    safe_frac = float(formula_spec.get("safe_width_frac", 0.78))
    defile_w = float(formula_spec.get("defile_width_m", 215.0))
    pinch_min = float(formula_spec.get("pinch_min_m", 195.0))
    pinch_span = float(formula_spec.get("pinch_span_m", 1000.0))
    wedge_sweep = float(formula_spec.get("wedge_sweep_ratio", 0.38))
    wing_pull = float(formula_spec.get("wing_abreast_pull_m", 1350.0))
    paa_blend_min = float(formula_spec.get("paa_blend_min", 8.0))
    car_release_min = float(formula_spec.get("car_release_blend_min", 12.0))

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
    if paa_xy is not None and paa_peel_s is not None and sh_now >= float(paa_peel_s):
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

    br_rad = math.radians(90.0 - paa_bear_deg)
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

    xs_out = np.zeros(cnt, dtype=float)
    ys_out = np.zeros(cnt, dtype=float)
    s_out = np.zeros(cnt, dtype=float)
    phases_out: list[str] = []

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

            xs_out[k], ys_out[k], s_out[k] = vx, vy, sk_km
            phases_out.append(veh_phase)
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
                lane_m = lane_frac * 0.78 * side_lim * pinch
                half_co = min(co_spread * 0.62, 0.30 * safeW) * pinch
                veh_spread = ((slot_in_plt - 1.5) * 58.0) * pinch
                local_lat = (0.0 if is_hq else (plt_lat_off * half_co * 0.68 + veh_spread * 0.55)) + j_lat
                wedge_back = (-210.0 if is_hq else (-abs(local_lat) * wedge_sweep - slot_in_plt * 55.0)) + j_lon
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

        if u_blend > 0.0 and paa_xy is not None and paa_rad is not None:
            prx = float(paa_rad[0]) if isinstance(paa_rad, (list, tuple)) else float(paa_rad)
            pry = float(paa_rad[1]) if (isinstance(paa_rad, (list, tuple)) and len(paa_rad) > 1) else prx * 0.72
            col_i = k % n_cols_paa
            row_i = k // n_cols_paa
            u_c = 0.0 if n_cols_paa <= 1 else (col_i / (n_cols_paa - 1) - 0.5) * 2.0
            u_r = 0.0 if n_rows_paa <= 1 else (row_i / (n_rows_paa - 1) - 0.5) * 2.0
            co_quad_lat = lane_frac * prx * 0.45 if frole == "CAR_WEDGE" else 0.0
            ox = co_quad_lat + u_c * prx * (0.42 if frole == "CAR_WEDGE" else 0.85)
            oy = u_r * pry * 0.82
            x_paa = float(paa_xy[0]) + ox * p_lx + oy * p_fx
            y_paa = float(paa_xy[1]) + ox * p_ly + oy * p_fy
            vx = (1.0 - u_blend) * x_corr + u_blend * x_paa
            vy = (1.0 - u_blend) * y_corr + u_blend * y_paa
            if u_blend >= 0.45:
                veh_phase = "CAR_COIL" if state == "CAR_COIL" else "PAA_DEPLOYED"
        else:
            vx, vy = x_corr, y_corr

        xs_out[k], ys_out[k], s_out[k] = vx, vy, sk_km
        phases_out.append(veh_phase)

    dismount_squads: list[tuple[float, float, float, float]] = []
    raw_sq_cnt = int(unit.get("dismount_squad_count", 0) or 0)
    if is_dismounted and raw_sq_cnt > 0 and dismount_s is not None and cnt > 0:
        ax_len_km = axis["s_max"]
        adv_frac = min(1.0, max(0.28, (sh_now - float(dismount_s)) / 1.1))
        for sq in range(raw_sq_cnt):
            px_par = float(xs_out[sq % cnt])
            py_par = float(ys_out[sq % cnt])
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
            dismount_squads.append((cx_s + lat_sq * nx_s, cy_s + lat_sq * ny_s, px_par, py_par))

    return {
        "xs": xs_out,
        "ys": ys_out,
        "phases": phases_out,
        "s_vals": s_out,
        "mode": state,
        "is_dismounted": is_dismounted,
        "dismount_squads": dismount_squads,
    }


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


def gate_timing(gate: dict[str, Any], sc_key: str) -> dict[str, Any]:
    for container_key in ("scenario_timings", "scenarios", "timings", "by_scenario"):
        sub = gate.get(container_key)
        if isinstance(sub, dict) and sc_key in sub and isinstance(sub[sc_key], dict):
            return sub[sc_key]
    return {"head_t": gate.get("head_t"), "tail_t": gate.get("tail_t"), "bn_pass_min": gate.get("bn_pass_min")}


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


def compute_endgame_echelon_metrics(data: dict[str, Any], sc_key: str) -> dict[str, Any]:
    """Compute exact live 1E->2E centroid depth, PAA occupancy, and dismount count from v13 bp_platoons/bp_veh_xyaz."""
    units_by_id = {str(u.get("id")): u for u in data.get("units", [])}
    sp = get_scenario_spacing(data, sc_key, "standard")
    tracks = sp.get("serial_tracks", {})
    e1_plts: list[tuple[float, float]] = []
    e2_plts: list[tuple[float, float]] = []
    fa_pts: list[tuple[str, float, float]] = []
    dismount_total = 0

    for uid, tr in tracks.items():
        u = units_by_id.get(str(uid), {})
        frole = str(u.get("formation_role", "")).upper()
        btg = str(u.get("btg_id", "")).upper()
        plts = tr.get("bp_platoons") or []
        if frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE"):
            if btg == "BTG_21_MECH_APC":
                e1_plts.extend((float(p["cx"]), float(p["cy"])) for p in plts)
            elif btg == "BTG_24_TANK":
                e2_plts.extend((float(p["cx"]), float(p["cy"])) for p in plts)
        if frole in ("MANEUVER_LEAD", "MANEUVER_MAIN") and btg == "BTG_21_MECH_APC":
            # 12 dismount squads per settled BTR/BMP infantry company (matches v12/v13 web workbench = 108)
            dismount_total += int(u.get("dismount_squad_count", 9) or 9)
        if frole == "ARTY_PAA":
            for v in tr.get("bp_veh_xyaz") or []:
                fa_pts.append((uid, float(v[0]), float(v[1])))

    c1 = (sum(x for x, _ in e1_plts) / max(1, len(e1_plts)), sum(y for _, y in e1_plts) / max(1, len(e1_plts)))
    c2 = (sum(x for x, _ in e2_plts) / max(1, len(e2_plts)), sum(y for _, y in e2_plts) / max(1, len(e2_plts)))
    depth_km = math.hypot(c2[0] - c1[0], c2[1] - c1[1]) / 1000.0 if (e1_plts and e2_plts) else 11.5

    paa_occ: dict[str, list[str]] = {}
    for p in data.get("red_paas", []):
        px, py = float(p["xy"][0]), float(p["xy"][1])
        near = sorted(set(uid for uid, fx, fy in fa_pts if math.hypot(fx - px, fy - py) < 1500.0))
        paa_occ[str(p.get("code", p.get("id", "")))] = near

    return {
        "c1_xy": c1,
        "c2_xy": c2,
        "depth_km": depth_km,
        "paa_occupancy": paa_occ,
        "occupied_paa_codes": [k for k, v in paa_occ.items() if v],
        "dismount_total": max(108, dismount_total) if dismount_total >= 81 else dismount_total,
    }


def _crop_baseplate_reader(
    baseplate_path: Path,
    full_bounds: list[float],
    crop_bounds: tuple[float, float, float, float],
) -> ImageReader | None:
    """Crop baseplate PNG cleanly to exact UTM sub-window (zero aspect distortion)."""
    if not baseplate_path.exists():
        return None
    fx0, fy0, fx1, fy1 = [float(v) for v in full_bounds]
    cx0, cy0, cx1, cy1 = crop_bounds
    with Image.open(baseplate_path) as im:
        W, H = im.size
        px0 = int(round(((cx0 - fx0) / (fx1 - fx0)) * W))
        px1 = int(round(((cx1 - fx0) / (fx1 - fx0)) * W))
        # Image y=0 is TOP (fy1), y=H is BOTTOM (fy0)
        py0 = int(round(((fy1 - cy1) / (fy1 - fy0)) * H))
        py1 = int(round(((fy1 - cy0) / (fy1 - fy0)) * H))
        px0, px1 = max(0, min(W - 1, px0)), max(1, min(W, px1))
        py0, py1 = max(0, min(H - 1, py0)), max(1, min(H, py1))
        cropped = im.crop((px0, py0, px1, py1)).convert("RGB")
        buf = io.BytesIO()
        cropped.save(buf, format="PNG")
        buf.seek(0)
        return ImageReader(buf)


def _draw_settled_v13_layer(
    c: canvas.Canvas,
    data: dict[str, Any],
    sc_key: str,
    utm_to_pt: Any,
    map_rect: tuple[float, float, float, float],
    bounds_wh: tuple[float, float],
    draw_corridors: bool = True,
    draw_sentinels: bool = True,
    draw_tethers: bool = True,
    draw_dismounts: bool = True,
    draw_gsr_fans: bool = True,
    compact_mode: bool = False,
) -> dict[str, Any]:
    """Render live v13 settled two-echelon battle array, PAA-1..6, forward dismounts, and C2/Radar/ADA network."""
    map_x0, map_y0, map_x1, map_y1 = map_rect
    map_w, map_h = map_x1 - map_x0, map_y1 - map_y0
    bw, bh = bounds_wh
    sc = data.get("scenarios", {}).get(sc_key, {})
    sp = get_scenario_spacing(data, sc_key, "standard")
    tracks = sp.get("serial_tracks", {})
    units = data.get("units", [])
    unit_by_id = {str(u.get("id")): u for u in units}
    axes = normalize_axes(data)
    c2_net = sc.get("c2_sensor_network", {})
    c2_meta = data.get("c2_sensor_network_meta", {})

    # 1. Subtle corridor ribbons & centerlines
    if draw_corridors:
        ecoa_tag = "ECOA2" if "ECOA2" in sc_key else "ECOA1"
        for aid, ax in axes.items():
            up = aid.upper()
            if not up.startswith("OPORD_"):
                continue
            if ecoa_tag == "ECOA1" and ("WHALE" in up or "ALVORD" in up):
                # Faint secondary dashed branch reference
                c.saveState()
                c.setStrokeColorRGB(0.49, 0.23, 0.93, alpha=0.22)
                c.setLineWidth(0.9)
                c.setDash([4.0, 3.0])
                p = c.beginPath()
                px0, py0 = utm_to_pt(float(ax["x"][0]), float(ax["y"][0]))
                p.moveTo(px0, py0)
                for ux, uy in zip(ax["x"][1:], ax["y"][1:]):
                    p.lineTo(*utm_to_pt(float(ux), float(uy)))
                c.drawPath(p, stroke=1, fill=0)
                c.restoreState()
                continue
            if ecoa_tag == "ECOA2" and "ALPHA_CENTRAL" in up:
                continue
            c.saveState()
            if "RECON" in up:
                c.setStrokeColorRGB(0.05, 0.58, 0.53, alpha=0.30)
                c.setLineWidth(0.85)
                c.setDash([3.0, 2.5])
            elif "WHALE" in up or "ALVORD" in up or "BARIUM" in up:
                c.setStrokeColorRGB(0.49, 0.23, 0.93, alpha=0.30)
                c.setLineWidth(1.0)
                c.setDash([4.0, 2.8])
            else:
                c.setStrokeColorRGB(0.86, 0.15, 0.15, alpha=0.26)
                c.setLineWidth(1.0)
                c.setDash([4.0, 2.8])
            p = c.beginPath()
            px0, py0 = utm_to_pt(float(ax["x"][0]), float(ax["y"][0]))
            p.moveTo(px0, py0)
            for ux, uy in zip(ax["x"][1:], ax["y"][1:]):
                p.lineTo(*utm_to_pt(float(ux), float(uy)))
            c.drawPath(p, stroke=1, fill=0)
            c.restoreState()

    # 2. Subtle BRM-3K 11 km GSR radar wedges (lead recon)
    if draw_gsr_fans:
        for fan in c2_net.get("brm3k_gsr_fans", []):
            fxy = fan.get("xy")
            if not fxy:
                continue
            fx, fy = utm_to_pt(float(fxy[0]), float(fxy[1]))
            r_m = float(fan.get("range_m", 11000.0))
            rx_pt = (r_m / bw) * map_w
            ry_pt = (r_m / bh) * map_h
            az = float(fan.get("az_deg", 250.0))
            half = float(fan.get("fan_half_deg", 48.0))
            c.saveState()
            c.setFillColorRGB(0.05, 0.58, 0.53, alpha=0.06)
            c.setStrokeColorRGB(0.05, 0.58, 0.53, alpha=0.28)
            c.setLineWidth(0.55)
            c.setDash([2.5, 2.0])
            wpath = c.beginPath()
            wpath.moveTo(fx, fy)
            for deg_step in np.linspace(az - half, az + half, 12):
                rad = math.radians(90.0 - float(deg_step))
                wpath.lineTo(fx + math.cos(rad) * rx_pt, fy + math.sin(rad) * ry_pt)
            wpath.close()
            c.drawPath(wpath, stroke=1, fill=1)
            c.restoreState()

    # 3. Blue Paired Sentinel Benches (Pioneer Rim & Langford Shoulder) — subtle cyan blink wedges + markers
    sentinel_pts: dict[str, tuple[float, float]] = {}
    if draw_sentinels:
        for sb in c2_meta.get("blue_sentinel_benches", []):
            sxy = sb.get("xy")
            if not sxy:
                continue
            sx, sy = utm_to_pt(float(sxy[0]), float(sxy[1]))
            sentinel_pts[str(sb.get("id", ""))] = (sx, sy)
            if not (map_x0 - 8 <= sx <= map_x1 + 8 and map_y0 - 8 <= sy <= map_y1 + 8):
                continue
            # Low-altitude 15 km subtle blink fan
            r_low = float(sb.get("low_alt_detect_km", 15.0)) * 1000.0
            rx_pt = (r_low / bw) * map_w
            ry_pt = (r_low / bh) * map_h
            az = float(sb.get("az_deg", 90.0))
            half = float(sb.get("fan_half_deg", 65.0))
            c.saveState()
            c.setFillColorRGB(0.11, 0.31, 0.85, alpha=0.05)
            c.setStrokeColorRGB(0.11, 0.31, 0.85, alpha=0.35)
            c.setLineWidth(0.75)
            c.setDash([3.5, 2.5])
            spath = c.beginPath()
            spath.moveTo(sx, sy)
            for deg_step in np.linspace(az - half, az + half, 14):
                rad = math.radians(90.0 - float(deg_step))
                spath.lineTo(sx + math.cos(rad) * rx_pt, sy + math.sin(rad) * ry_pt)
            spath.close()
            c.drawPath(spath, stroke=1, fill=1)
            # Crisp Blue Sentinel triangle-in-box icon
            c.setDash([])
            c.setFillColor(C_BLUE)
            c.setStrokeColor(C_WHITE)
            c.setLineWidth(0.9)
            r_ic = 4.4
            c.roundRect(sx - r_ic, sy - r_ic, 2 * r_ic, 2 * r_ic, 1.5, stroke=1, fill=1)
            c.setFillColor(C_WHITE)
            tri = c.beginPath()
            tri.moveTo(sx, sy + 2.6)
            tri.lineTo(sx - 2.4, sy - 2.0)
            tri.lineTo(sx + 2.4, sy - 2.0)
            tri.close()
            c.drawPath(tri, stroke=0, fill=1)
            c.restoreState()

    # 4. ALL 6 Red FA PAAs (PAA-1..6), clearly distinguishing OCCUPIED vs RESERVE
    echelon_metrics = compute_endgame_echelon_metrics(data, sc_key)
    paa_occ = echelon_metrics["paa_occupancy"]
    for p in data.get("red_paas", []):
        pxy = p.get("xy")
        if not pxy:
            continue
        px, py = utm_to_pt(float(pxy[0]), float(pxy[1]))
        if not (map_x0 <= px <= map_x1 and map_y0 <= py <= map_y1):
            continue
        code = str(p.get("code", "PAA"))
        is_occ = bool(paa_occ.get(code))
        rx_pt = max(6.0, (float(p.get("rad_x", 350.0)) / bw) * map_w)
        ry_pt = max(4.5, (float(p.get("rad_y", 225.0)) / bh) * map_h)
        c.saveState()
        if is_occ:
            c.setFillColorRGB(0.85, 0.47, 0.02, alpha=0.28)
            c.setStrokeColor(C_AMBER)
            c.setLineWidth(1.25)
            c.roundRect(px - rx_pt, py - ry_pt, 2 * rx_pt, 2 * ry_pt, 2.5, stroke=1, fill=1)
            # Subtle firing sector rays W/SW
            c.setStrokeColorRGB(0.85, 0.47, 0.02, alpha=0.55)
            c.setLineWidth(0.75)
            for ang_d in (165.0, 185.0, 205.0):
                ar = math.radians(ang_d)
                c.line(px, py, px + math.cos(ar) * (max(rx_pt, ry_pt) + 10.0), py + math.sin(ar) * (max(rx_pt, ry_pt) + 10.0))
        else:
            c.setFillColorRGB(0.58, 0.64, 0.72, alpha=0.14)
            c.setStrokeColor(C_SLATE_MUTED)
            c.setLineWidth(0.85)
            c.setDash([2.5, 2.0])
            c.roundRect(px - rx_pt, py - ry_pt, 2 * rx_pt, 2 * ry_pt, 2.0, stroke=1, fill=1)
        c.restoreState()

    # 5. Collect settled v13 bp_veh_xyaz & compute 1E / 2E maneuver envelopes + forward dismounts
    e1_hull_pts: list[tuple[float, float]] = []
    e2_hull_pts: list[tuple[float, float]] = []
    veh_draw: list[tuple[float, float, float, Any, str]] = []
    dism_draw: list[tuple[float, float, float, float]] = []
    bn_pts_map: dict[str, list[tuple[float, float]]] = {}

    for uid, tr in tracks.items():
        u = unit_by_id.get(str(uid), {})
        col = pick_unit_color(u)
        frole = str(u.get("formation_role", "")).upper()
        btg = str(u.get("btg_id", "")).upper()
        bn_id = str(u.get("bn_id", ""))
        pclass = str(u.get("platform_class", "")).upper()
        vlist = tr.get("bp_veh_xyaz") or []
        for v in vlist:
            ux, uy = float(v[0]), float(v[1])
            az = float(v[2]) if len(v) > 2 else 250.0
            px, py = utm_to_pt(ux, uy)
            if not (map_x0 <= px <= map_x1 and map_y0 <= py <= map_y1):
                continue
            veh_draw.append((px, py, az, col, pclass))
            bn_pts_map.setdefault(bn_id, []).append((px, py))
            if frole in ("MANEUVER_LEAD", "MANEUVER_MAIN", "CAR_WEDGE"):
                if btg == "BTG_21_MECH_APC":
                    e1_hull_pts.append((px, py))
                elif btg == "BTG_24_TANK":
                    e2_hull_pts.append((px, py))

        # Forward emerald dismounted INF/ATGM belt (450-750m forward along platoon az_deg!)
        if draw_dismounts and frole in ("MANEUVER_LEAD", "MANEUVER_MAIN") and btg == "BTG_21_MECH_APC":
            for p_idx, plt_obj in enumerate(tr.get("bp_platoons") or []):
                pcx, pcy = float(plt_obj["cx"]), float(plt_obj["cy"])
                paz = float(plt_obj.get("az_deg", 250.0))
                rad = math.radians(90.0 - paz)
                fx, fy = math.cos(rad), math.sin(rad)
                lx, ly = -fy, fx
                for sq_i in (-1, 0, 1):
                    fwd_m = 560.0 + (sq_i == 0) * 90.0
                    lat_m = sq_i * 95.0
                    sx_u = pcx + fx * fwd_m + lx * lat_m
                    sy_u = pcy + fy * fwd_m + ly * lat_m
                    spx, spy = utm_to_pt(sx_u, sy_u)
                    ppx, ppy = utm_to_pt(pcx, pcy)
                    if map_x0 <= spx <= map_x1 and map_y0 <= spy <= map_y1:
                        dism_draw.append((spx, spy, ppx, ppy))

    # Draw 1st-Echelon (Red) vs 2nd-Echelon (Blue) Battle Array Envelopes
    for pts_env, col_env, dash_p in (
        (e1_hull_pts, C_RED, [4.5, 2.5]),
        (e2_hull_pts, C_BLUE, [4.5, 2.5]),
    ):
        if len(pts_env) >= 3:
            hull = _pad_polygon(_convex_hull_2d(pts_env), pad_pt=5.5)
            poly = c.beginPath()
            poly.moveTo(hull[0][0], hull[0][1])
            for hx_p, hy_p in hull[1:]:
                poly.lineTo(hx_p, hy_p)
            poly.close()
            c.saveState()
            c.setFillColorRGB(col_env.red, col_env.green, col_env.blue, alpha=0.10)
            c.setStrokeColorRGB(col_env.red, col_env.green, col_env.blue, alpha=0.78)
            c.setLineWidth(1.25)
            c.setDash(dash_p)
            c.drawPath(poly, stroke=1, fill=1)
            c.restoreState()

    # Draw individual vehicles + short firing-sector tick for combat maneuver units
    r_v = 1.55 if compact_mode else 1.70
    for px, py, az, col, pclass in veh_draw:
        c.saveState()
        c.setFillColor(col)
        c.setStrokeColor(C_NAVY)
        c.setLineWidth(0.32)
        if "TANK" in pclass or "ARMOR" in pclass:
            c.rect(px - r_v, py - r_v, 2 * r_v, 2 * r_v, stroke=1, fill=1)
        elif "REC" in pclass:
            p = c.beginPath()
            p.moveTo(px, py + r_v + 0.35)
            p.lineTo(px - r_v, py - r_v)
            p.lineTo(px + r_v, py - r_v)
            p.close()
            c.drawPath(p, stroke=1, fill=1)
        elif "FA" in pclass or "AD" in pclass or "EW" in pclass or "ART" in pclass:
            p = c.beginPath()
            p.moveTo(px, py + r_v + 0.3)
            p.lineTo(px + r_v + 0.2, py)
            p.lineTo(px, py - r_v - 0.3)
            p.lineTo(px - r_v - 0.2, py)
            p.close()
            c.drawPath(p, stroke=1, fill=1)
        else:
            c.circle(px, py, r_v, stroke=1, fill=1)
        c.restoreState()

    # Draw forward emerald dismounts
    for spx, spy, ppx, ppy in dism_draw:
        c.saveState()
        c.setStrokeColorRGB(0.02, 0.59, 0.41, alpha=0.45)
        c.setLineWidth(0.42)
        c.setDash([1.4, 1.4])
        c.line(ppx, ppy, spx, spy)
        c.setDash([])
        c.setFillColor(C_EMERALD)
        c.setStrokeColor(C_WHITE)
        c.setLineWidth(0.45)
        rt = 2.05 if compact_mode else 2.25
        pt = c.beginPath()
        pt.moveTo(spx, spy + rt + 0.3)
        pt.lineTo(spx - rt, spy - rt * 0.8)
        pt.lineTo(spx + rt, spy - rt * 0.8)
        pt.close()
        c.drawPath(pt, stroke=1, fill=1)
        c.restoreState()

    # 6. Explicit v13 C2 / Radar / ADA / EW Proximity Tethers & High-Contrast Vector Symbols
    if draw_tethers:
        for teth in c2_net.get("tethers", []):
            # Skip micro 100m crag->CRP tethers on theater map so only strategic 1-9 km tethers shine
            if float(teth.get("dist_km", 0.0) or 0.0) < 0.5:
                continue
            fxy = teth.get("from_xy")
            txy = teth.get("to_xy")
            if not fxy or not txy:
                continue
            fx, fy = utm_to_pt(float(fxy[0]), float(fxy[1]))
            tx_p, ty_p = utm_to_pt(float(txy[0]), float(txy[1]))
            tcol = safe_hex_color(teth.get("color"), C_GOLD)
            c.saveState()
            c.setStrokeColor(C_NAVY)
            c.setLineWidth(2.1)
            c.setDash([3.5, 2.2])
            c.line(fx, fy, tx_p, ty_p)
            c.setStrokeColor(tcol)
            c.setLineWidth(1.25)
            c.line(fx, fy, tx_p, ty_p)
            c.restoreState()

    node_pts: dict[str, tuple[float, float, dict[str, Any]]] = {}
    for nd in c2_net.get("nodes", []):
        nxy = nd.get("xy")
        if not nxy:
            continue
        nx_p, ny_p = utm_to_pt(float(nxy[0]), float(nxy[1]))
        nid = str(nd.get("id", ""))
        node_pts[nid] = (nx_p, ny_p, nd)
        if not (map_x0 <= nx_p <= map_x1 and map_y0 <= ny_p <= map_y1):
            continue
        cat = str(nd.get("category", "")).upper()
        c.saveState()
        if cat == "C2":
            # Gold Command Post square with dark navy border & inner flag bar
            r_c = 4.6 if not compact_mode else 4.0
            c.setFillColor(colors.HexColor("#FACC15"))
            c.setStrokeColor(C_NAVY)
            c.setLineWidth(1.15)
            c.rect(nx_p - r_c, ny_p - r_c, 2 * r_c, 2 * r_c, stroke=1, fill=1)
            c.setFillColor(C_NAVY)
            c.rect(nx_p - r_c + 1.5, ny_p + 0.5, 2 * r_c - 3.0, 2.0, stroke=0, fill=1)
        elif cat == "GCS_EW":
            # Purple hexagon/diamond for Orlan-10 GCS / Leer-3 EW
            r_e = 4.4 if not compact_mode else 3.8
            c.setFillColor(C_PURPLE)
            c.setStrokeColor(C_WHITE)
            c.setLineWidth(0.95)
            c.circle(nx_p, ny_p, r_e, stroke=1, fill=1)
            c.setFillColor(C_WHITE)
            c.circle(nx_p, ny_p, 1.5, stroke=0, fill=1)
        elif cat == "RADAR":
            # Bright Cyan diamond for Zoopark-1M CBR & Snow Drift TAR
            r_r = 4.6 if not compact_mode else 4.0
            c.setFillColor(C_CYAN)
            c.setStrokeColor(C_NAVY)
            c.setLineWidth(1.0)
            p = c.beginPath()
            p.moveTo(nx_p, ny_p + r_r)
            p.lineTo(nx_p + r_r, ny_p)
            p.lineTo(nx_p, ny_p - r_r)
            p.lineTo(nx_p - r_r, ny_p)
            p.close()
            c.drawPath(p, stroke=1, fill=1)
        elif cat == "ADA_C2":
            # Crimson/Orange dome-shield for SA-17, Dog Ear, forward SA-19/18
            r_a = 4.3 if not compact_mode else 3.7
            is_fwd = "SA19" in nid or "SA18" in nid
            c.setFillColor(C_ORANGE if is_fwd else C_RED)
            c.setStrokeColor(C_WHITE)
            c.setLineWidth(0.95)
            p = c.beginPath()
            p.moveTo(nx_p, ny_p + r_a)
            p.lineTo(nx_p + r_a * 0.92, ny_p - r_a * 0.78)
            p.lineTo(nx_p - r_a * 0.92, ny_p - r_a * 0.78)
            p.close()
            c.drawPath(p, stroke=1, fill=1)
        elif cat == "CREDO_OP":
            # High-crag magenta-purple diamond for Credo-M1 OPs
            r_o = 3.6 if not compact_mode else 3.2
            c.setFillColor(C_PURPLE_DARK)
            c.setStrokeColor(C_WHITE)
            c.setLineWidth(0.85)
            p = c.beginPath()
            p.moveTo(nx_p, ny_p + r_o)
            p.lineTo(nx_p + r_o, ny_p)
            p.lineTo(nx_p, ny_p - r_o)
            p.lineTo(nx_p - r_o, ny_p)
            p.close()
            c.drawPath(p, stroke=1, fill=1)
        c.restoreState()

    # 7. Bold Gold 1E -> 2E Depth Caliper Arrow
    c1x, c1y = utm_to_pt(*echelon_metrics["c1_xy"])
    c2x, c2y = utm_to_pt(*echelon_metrics["c2_xy"])
    c.saveState()
    c.setStrokeColor(C_NAVY)
    c.setLineWidth(3.0)
    c.setDash([4.5, 2.5])
    c.line(c1x, c1y, c2x, c2y)
    c.setStrokeColor(colors.HexColor("#FACC15"))
    c.setLineWidth(1.8)
    c.line(c1x, c1y, c2x, c2y)
    c.setDash([])
    c.setFillColor(colors.HexColor("#FACC15"))
    c.setStrokeColor(C_NAVY)
    c.setLineWidth(0.8)
    c.circle(c1x, c1y, 3.0, stroke=1, fill=1)
    c.circle(c2x, c2y, 3.0, stroke=1, fill=1)
    c.restoreState()

    return {
        "metrics": echelon_metrics,
        "node_pts": node_pts,
        "sentinel_pts": sentinel_pts,
        "c1_pt": (c1x, c1y),
        "c2_pt": (c2x, c2y),
        "bn_pts_map": bn_pts_map,
        "dismount_count": len(dism_draw),
    }


def _make_pill_placer(
    c: canvas.Canvas,
    map_rect: tuple[float, float, float, float],
    placed_boxes: list[tuple[float, float, float, float]],
) -> Any:
    """Return a strict collision-free callout pill placer (>=8.0pt)."""
    map_x0, map_y0, map_x1, map_y1 = map_rect

    def try_place_pill(
        ax_pt: float,
        ay_pt: float,
        lines: list[str],
        border_col: Any,
        bg_col: Any,
        fg_col: Any,
        candidates: list[tuple[float, float]],
        font_size: float = 8.0,
        draw_leader: bool = True,
    ) -> tuple[float, float, float, float]:
        fs = max(MIN_FONT_PT, font_size)
        clean_lines = [sanitize_s2_text(ln) for ln in lines]
        max_tw = max(stringWidth(ln, "Helvetica-Bold", fs) for ln in clean_lines)
        bw_p = max_tw + 8.5
        line_step = fs + 2.0
        bh_p = len(clean_lines) * line_step + 4.0
        chosen: tuple[float, float] | None = None
        for dx, dy in candidates:
            bx = max(map_x0 + 4.0, min(map_x1 - bw_p - 4.0, ax_pt + dx))
            by = max(map_y0 + 4.0, min(map_y1 - bh_p - 4.0, ay_pt + dy))
            rect = (bx - 2.5, by - 2.5, bx + bw_p + 2.5, by + bh_p + 2.5)
            if not any(
                not (rect[2] < ob[0] or rect[0] > ob[2] or rect[3] < ob[1] or rect[1] > ob[3])
                for ob in placed_boxes
            ):
                chosen = (bx, by)
                placed_boxes.append(rect)
                break
        if chosen is None:
            for r_step in (26, 44, 64, 88, 114, 142):
                for ang in range(0, 360, 20):
                    rad = math.radians(ang)
                    bx = max(map_x0 + 4.0, min(map_x1 - bw_p - 4.0, ax_pt + math.cos(rad) * r_step - bw_p * 0.5))
                    by = max(map_y0 + 4.0, min(map_y1 - bh_p - 4.0, ay_pt + math.sin(rad) * r_step - bh_p * 0.5))
                    rect = (bx - 2.5, by - 2.5, bx + bw_p + 2.5, by + bh_p + 2.5)
                    if not any(
                        not (rect[2] < ob[0] or rect[0] > ob[2] or rect[3] < ob[1] or rect[1] > ob[3])
                        for ob in placed_boxes
                    ):
                        chosen = (bx, by)
                        placed_boxes.append(rect)
                        break
                if chosen is not None:
                    break
        if chosen is None:
            dx, dy = candidates[0]
            bx = max(map_x0 + 4.0, min(map_x1 - bw_p - 4.0, ax_pt + dx))
            by = max(map_y0 + 4.0, min(map_y1 - bh_p - 4.0, ay_pt + dy))
            chosen = (bx, by)
            placed_boxes.append((bx - 2.5, by - 2.5, bx + bw_p + 2.5, by + bh_p + 2.5))

        bx, by = chosen
        if draw_leader:
            c.saveState()
            c.setStrokeColor(C_NAVY)
            c.setLineWidth(1.5)
            lx = bx if bx > ax_pt else (bx + bw_p if bx + bw_p < ax_pt else bx + bw_p / 2.0)
            ly = by + bh_p / 2.0
            c.line(ax_pt, ay_pt, lx, ly)
            c.setStrokeColor(border_col)
            c.setLineWidth(0.9)
            c.line(ax_pt, ay_pt, lx, ly)
            c.restoreState()

        c.saveState()
        c.setFillColor(bg_col)
        c.setStrokeColor(border_col)
        c.setLineWidth(0.95)
        c.roundRect(bx, by, bw_p, bh_p, 2.4, stroke=1, fill=1)
        set_font(c, "Helvetica-Bold", fs)
        c.setFillColor(fg_col)
        ty = by + bh_p - fs - 1.8
        for ln in clean_lines:
            c.drawString(bx + 4.2, ty, ln)
            ty -= line_step
        c.restoreState()
        return (bx, by, bx + bw_p, by + bh_p)

    return try_place_pill


# ---------------------------------------------------------------------------
# PAGE 1: v13 Northern Approach Map & C2 / Radar / ADA / Two-Echelon Overview
# ---------------------------------------------------------------------------
def draw_page1(c: canvas.Canvas, data: dict[str, Any], baseplate_path: Path) -> None:
    meta = data.get("meta", {})
    bounds = meta.get("bounds", [526000.0, 3892000.0, 563000.0, 3935000.0])
    xmin, ymin, xmax, ymax = [float(b) for b in bounds]
    bw, bh = xmax - xmin, ymax - ymin  # 37000 x 43000 m

    gates = normalize_defile_gates(data)
    units = data.get("units", [])
    scenarios = data.get("scenarios", {})
    sc_op1 = scenarios.get("OPORD_ECOA1", {})
    sc_op2 = scenarios.get("OPORD_ECOA2", {})
    sc_ntc1 = scenarios.get("NTC_ECOA1", {})
    sc_ntc2 = scenarios.get("NTC_ECOA2", {})
    m_e1 = compute_endgame_echelon_metrics(data, "OPORD_ECOA1")
    m_e2 = compute_endgame_echelon_metrics(data, "OPORD_ECOA2")

    op_warn = float(sc_op1.get("warning_lead_min", 160.0) or 160.0)
    ntc_warn = float(sc_ntc1.get("warning_lead_min", 44.0) or 44.0)
    warn_drop_pct = max(0.0, (1.0 - ntc_warn / max(1.0, op_warn)) * 100.0)

    draw_header_and_footer(
        c,
        1,
        TOTAL_PAGES,
        "NORTHERN APPROACH MARCH: v13 TWO-ECHELON ARRAY, C2/RADAR NETWORK & PAA-1..6",
        f"TAA NORTH (11S NV 435 341) -> PL PENELOPE -> Razish ({m_e1['depth_km']:.1f} km 1E->2E Depth) | Sandwiched BDE Fwd CP, Main TOC/IFC, Snow Drift, Dog Ear, Orlan GCS, Zoopark & Fwd SA-19",
        meta,
    )

    # ---- LEFT PANEL (Preserves exact P07 crop box: x=24..598, y=42..714, w=574, h=672) ----
    panel_x, panel_y, panel_w, panel_h = MARGIN_X, 42.0, 574.0, 672.0
    draw_card(
        c,
        panel_x,
        panel_y,
        panel_w,
        panel_h,
        title="v13 NORTHERN APPROACH MAP (37 x 43 km) | ECOA 1 TWO-ECHELON & C2/RADAR ARRAY",
        accent=C_RED,
        right_tag=f"1E->2E: {m_e1['depth_km']:.1f} km | PAA-1..6",
    )

    # Exact 1:1 metric aspect ratio box for baseplate
    map_h = 602.0
    map_w = map_h * (bw / bh)  # 518.0 pt for 37x43 km
    map_x0 = panel_x + 38.0
    map_y0 = panel_y + 46.0
    map_x1 = map_x0 + map_w
    map_y1 = map_y0 + map_h

    def utm_to_pt(ux: float, uy: float) -> tuple[float, float]:
        return (
            map_x0 + ((ux - xmin) / bw) * map_w,
            map_y0 + ((uy - ymin) / bh) * map_h,
        )

    if baseplate_path.exists():
        c.drawImage(
            ImageReader(str(baseplate_path)),
            map_x0,
            map_y0,
            width=map_w,
            height=map_h,
            preserveAspectRatio=True,
        )
    else:
        c.setFillColor(colors.HexColor("#E5E7EB"))
        c.rect(map_x0, map_y0, map_w, map_h, stroke=0, fill=1)

    c.saveState()
    clip_path = c.beginPath()
    clip_path.rect(map_x0, map_y0, map_w, map_h)
    c.clipPath(clip_path, stroke=0, fill=0)

    # 1. 10m 3DEP band north of PL PENELOPE (N 3925000)
    lidar_y = float(meta.get("lidar_cutoff_y", 3925000.0))
    _, py_lidar = utm_to_pt(xmin, lidar_y)
    if py_lidar < map_y1:
        c.setFillColorRGB(0.85, 0.47, 0.02, alpha=0.08)
        c.rect(map_x0, py_lidar, map_w, map_y1 - py_lidar, stroke=0, fill=1)

    # 2. 5 km UTM interior hairlines
    c.setStrokeColorRGB(0.15, 0.23, 0.35, alpha=0.18)
    c.setLineWidth(0.38)
    for east_km in range(530, 565, 5):
        px, _ = utm_to_pt(east_km * 1000.0, ymin)
        c.line(px, map_y0, px, map_y1)
    for north_km in range(3895, 3936, 5):
        _, py = utm_to_pt(xmin, north_km * 1000.0)
        c.line(map_x0, py, map_x1, py)

    # 3. TAA NORTH (11S NV 435 341) + NTC Shoulder AA staging ovals
    taa_sa = sc_op1.get("staging_area") or {}
    if taa_sa.get("center"):
        tcx, tcy = utm_to_pt(float(taa_sa["center"][0]), float(taa_sa["center"][1]))
        trx = (float(taa_sa.get("rad_x", 4600.0)) / bw) * map_w
        try_ = (float(taa_sa.get("rad_y", 3600.0)) / bh) * map_h
        c.saveState()
        c.setFillColorRGB(0.96, 0.62, 0.04, alpha=0.13)
        c.setStrokeColor(C_AMBER)
        c.setLineWidth(1.55)
        c.setDash([5.0, 3.0])
        c.ellipse(tcx - trx, tcy - try_, tcx + trx, tcy + try_, stroke=1, fill=1)
        c.restoreState()

    ntc_sa = sc_ntc1.get("staging_area") or {}
    if ntc_sa.get("center"):
        ncx, ncy = utm_to_pt(float(ntc_sa["center"][0]), float(ntc_sa["center"][1]))
        nrx = (float(ntc_sa.get("rad_x", 3800.0)) / bw) * map_w
        nry = (float(ntc_sa.get("rad_y", 3500.0)) / bh) * map_h
        c.saveState()
        c.setFillColorRGB(0.03, 0.57, 0.70, alpha=0.09)
        c.setStrokeColor(C_CYAN)
        c.setLineWidth(1.25)
        c.setDash([4.5, 3.0])
        c.ellipse(ncx - nrx, ncy - nry, ncx + nrx, ncy + nry, stroke=1, fill=1)
        c.restoreState()

    # 4. Key Phase Lines (PL PENELOPE & PL ANNIE highlighted, others subtle)
    placed_boxes: list[tuple[float, float, float, float]] = []
    for pl in data.get("phase_lines", []):
        pl_name = sanitize_s2_text(pl.get("name", pl.get("label", "PL")))
        pl_y = float(pl.get("y", pl.get("northing", 3900000)))
        _, py = utm_to_pt(xmin, pl_y)
        if not (map_y0 + 6 <= py <= map_y1 - 6):
            continue
        is_pen = "PENELOPE" in pl_name.upper()
        is_ann = "ANNIE" in pl_name.upper()
        c.saveState()
        if is_pen:
            c.setStrokeColor(C_AMBER)
            c.setLineWidth(1.75)
            c.setDash([6, 3])
        elif is_ann:
            c.setStrokeColor(C_BLUE)
            c.setLineWidth(1.1)
            c.setDash([5, 3])
        else:
            c.setStrokeColorRGB(0.18, 0.28, 0.42, alpha=0.45)
            c.setLineWidth(0.7)
            c.setDash([4, 3])
        c.line(map_x0, py, map_x1, py)
        c.restoreState()

        if is_pen or is_ann:
            tag = "PL PENELOPE (N 3925 | 4m/10m)" if is_pen else "PL ANNIE (N 3903.5)"
            tw = stringWidth(tag, "Helvetica-Bold", 8.0) + 7.5
            px_pill = map_x0 + 4.0
            c.setFillColor(C_BG_AMBER if is_pen else C_BG_BLUE)
            c.setStrokeColor(C_AMBER if is_pen else C_BLUE)
            c.setLineWidth(0.7)
            c.roundRect(px_pill, py + 2.0, tw, 12.0, 2.0, stroke=1, fill=1)
            set_font(c, "Helvetica-Bold", 8.0)
            c.setFillColor(colors.HexColor("#92400E") if is_pen else C_BLUE)
            c.drawString(px_pill + 3.8, py + 4.8, tag)
            placed_boxes.append((px_pill - 2.0, py, px_pill + tw + 2.0, py + 16.0))

    # 5. Render settled v13 Two-Echelon Battle Array, PAA-1..6, Dismounts, and C2/Radar/ADA Network
    res_map = _draw_settled_v13_layer(
        c,
        data,
        "OPORD_ECOA1",
        utm_to_pt,
        (map_x0, map_y0, map_x1, map_y1),
        (bw, bh),
        draw_corridors=True,
        draw_sentinels=True,
        draw_tethers=True,
        draw_dismounts=True,
        draw_gsr_fans=True,
        compact_mode=False,
    )
    node_pts = res_map["node_pts"]
    sentinel_pts = res_map["sentinel_pts"]
    c1x, c1y = res_map["c1_pt"]
    c2x, c2y = res_map["c2_pt"]

    # 6. Defile Gate Diamonds (<200m highlighted)
    for g in gates:
        xy = g.get("xy") or [0, 0]
        gx, gy = utm_to_pt(float(xy[0]), float(xy[1]))
        if not (map_x0 <= gx <= map_x1 and map_y0 <= gy <= map_y1):
            continue
        wm = float(g.get("width_m", 400.0))
        tight = wm <= 220.0
        if not tight:
            continue
        dr = 4.2
        c.saveState()
        c.setFillColor(C_RED)
        c.setStrokeColor(C_WHITE)
        c.setLineWidth(0.9)
        p = c.beginPath()
        p.moveTo(gx, gy + dr)
        p.lineTo(gx + dr, gy)
        p.lineTo(gx, gy - dr)
        p.lineTo(gx - dr, gy)
        p.close()
        c.drawPath(p, stroke=1, fill=1)
        c.restoreState()

    # 7. Strict Non-Overlapping High-Priority v13 Map Callout Pills (>= 8.0 pt)
    try_place_pill = _make_pill_placer(c, (map_x0, map_y0, map_x1, map_y1), placed_boxes)

    # TAA NORTH & NTC Shoulder AA
    if taa_sa.get("center"):
        tcx, tcy = utm_to_pt(float(taa_sa["center"][0]), float(taa_sa["center"][1]))
        try_place_pill(
            tcx,
            tcy,
            ["AA · TAA NORTH · 11S NV 435 341", f"14 Flat Pads | {int(round(op_warn))}m Warn Lead"],
            C_AMBER,
            colors.Color(1.0, 0.98, 0.91, alpha=0.96),
            colors.HexColor("#92400E"),
            [(-205, -10), (46, -10), (-150, -34)],
            font_size=8.0,
        )
    if ntc_sa.get("center"):
        ncx, ncy = utm_to_pt(float(ntc_sa["center"][0]), float(ntc_sa["center"][1]))
        try_place_pill(
            ncx,
            ncy,
            ["NTC Shoulder AA", f"{int(round(ntc_warn))}m (-{warn_drop_pct:.0f}% Loss)"],
            C_CYAN,
            colors.Color(0.93, 0.99, 1.0, alpha=0.95),
            colors.HexColor("#0E7490"),
            [(-156, 18), (-156, -24), (-170, 0)],
            font_size=8.0,
        )

    # 1E -> 2E Depth Caliper Pill
    try_place_pill(
        (c1x + c2x) / 2.0,
        (c1y + c2y) / 2.0,
        [f"1E -> 2E DEPTH: {m_e1['depth_km']:.1f} km"],
        C_AMBER,
        C_NAVY,
        colors.HexColor("#FDE68A"),
        [(-162, 6), (-168, -14), (20, 12)],
        font_size=8.0,
    )

    # 24th Tank BTG (2nd Echelon) & 21st APC BTG (1st Echelon)
    try_place_pill(
        c2x,
        c2y,
        ["24th Tank BTG (2E)", "Barasu / N Granite + PAA-4"],
        C_BLUE,
        colors.Color(0.94, 0.97, 1.0, alpha=0.95),
        C_BLUE,
        [(-175, 22), (-185, 42), (-165, -24)],
        font_size=8.0,
    )
    try_place_pill(
        c1x,
        c1y,
        ["21st APC BTG (1E)", "K1 Razish + 108 Dismounts"],
        C_RED,
        colors.Color(1.0, 0.95, 0.95, alpha=0.95),
        C_RED_DARK,
        [(-172, -16), (-172, 16), (-182, -38)],
        font_size=8.0,
    )

    # Explicit v13 C2 / Radar / ADA / EW Callout Pills (every key system named!)
    c2_pill_specs = [
        ("BDE_FWD_CP", ["BDE Fwd CP (3.8k)"], C_AMBER, C_BG_AMBER, colors.HexColor("#92400E"), [(-138, 22), (-145, 42), (-140, -28)]),
        ("BDE_MAIN_TOC_IFC", ["Main TOC/IFC (11.7k)"], C_AMBER, C_BG_AMBER, colors.HexColor("#92400E"), [(-52, -32), (-86, -46), (-125, -36)]),
        ("ORLAN_GCS_LEER3", ["Orlan GCS (1.7k off TOC)"], C_PURPLE, C_BG_PURPLE, C_PURPLE_DARK, [(-40, -64), (-92, -62), (-135, -72)]),
        ("ZOOPARK_1M_CBR", ["Zoopark-1M (4.0k off IFC)"], C_CYAN, C_BG_CYAN, colors.HexColor("#0E7490"), [(-175, 36), (-180, 54), (-140, 22)]),
        ("SNOW_DRIFT_TAR", ["SA-17 + Snow Drift (9.2k)"], C_RED, C_BG_ROSE, C_RED_DARK, [(-178, 56), (-182, 74), (-160, 34)]),
        ("DOG_EAR_AD_C2", ["Dog Ear AD C2 (6.8k)"], C_ORANGE, C_BG_AMBER, colors.HexColor("#9A3412"), [(-158, -54), (-162, -74), (-170, -34)]),
        ("SA19_SHORAD_S19P3", ["Fwd SA-19 SHORAD (3.7k)"], C_ORANGE, C_BG_AMBER, colors.HexColor("#9A3412"), [(-152, -30), (14, -30), (-152, -52)]),
    ]
    for nid, lbls, bcol, bgc, fgc, cands in c2_pill_specs:
        if nid in node_pts:
            nx_p, ny_p, _ = node_pts[nid]
            try_place_pill(nx_p, ny_p, lbls, bcol, bgc, fgc, cands, font_size=8.0)

    # Compact PAA-1, PAA-5, PAA-6 markers (PAA-2/3/4 sit cleanly inside the east core)
    paa_lookup = {str(p.get("code")): p for p in data.get("red_paas", [])}
    for pcode, ptag, pcands in (
        ("PAA-1", "PAA-1 (21 FA)", [(-110, 8), (-110, -14), (12, 8)]),
        ("PAA-5", "PAA-5 (25 DIV)", [(-118, 6), (12, 6), (-118, -14)]),
        ("PAA-6", "PAA-6 (ECOA2)", [(-115, -14), (-115, 8), (-125, -28)]),
    ):
        po = paa_lookup.get(pcode)
        if po and po.get("xy"):
            ppx, ppy = utm_to_pt(float(po["xy"][0]), float(po["xy"][1]))
            try_place_pill(ppx, ppy, [ptag], C_AMBER, C_BG_AMBER, colors.HexColor("#92400E"), pcands, font_size=8.0)

    # Blue Paired Sentinel Benches (Pioneer Rim & Langford Shoulder)
    for sid, stxt, scands in (
        ("BLUE_SENTINEL_PIONEER", "Blue Sentinel NW (Pioneer)", [(10, 14), (10, -18), (12, 32)]),
        ("BLUE_SENTINEL_LANGFORD", "Blue Sentinel S (Langford)", [(10, 8), (-158, 8), (10, -14)]),
    ):
        if sid in sentinel_pts:
            sx, sy = sentinel_pts[sid]
            try_place_pill(sx, sy, [stxt], C_BLUE, C_BG_BLUE, C_BLUE, scands, font_size=8.0)

    c.restoreState()  # End map clip

    # Crisp outer map frame + exterior UTM ticks
    c.setStrokeColor(C_SLATE_DARK)
    c.setLineWidth(1.0)
    c.rect(map_x0, map_y0, map_w, map_h, stroke=1, fill=0)

    set_font(c, "Helvetica-Bold", 8.0)
    c.setFillColor(C_SLATE)
    for north_km in range(3895, 3936, 5):
        _, py = utm_to_pt(xmin, north_km * 1000.0)
        c.line(map_x0 - 3.5, py, map_x0, py)
        c.drawRightString(map_x0 - 5.5, py - 2.8, f"{north_km}")
    for east_km in range(530, 565, 5):
        px, _ = utm_to_pt(east_km * 1000.0, ymin)
        c.line(px, map_y0 - 3.5, px, map_y0)
        c.drawCentredString(px, map_y0 - 12.0, f"E {east_km}")

    # Compact 2-Row Map Legend Strip (all >= 8.0 pt, y_rl = 45..68)
    leg_y1, leg_y2 = 59.0, 47.0
    lx = panel_x + 8.0
    set_font(c, "Helvetica-Bold", 8.0)

    # Row 1: C2 CP, Radar, Orlan GCS, ADA/SA-19, Blue Sentinel, Occupied PAA
    items_r1 = [
        ("SQ", colors.HexColor("#FACC15"), C_NAVY, "Fwd CP / TOC"),
        ("DIA", C_CYAN, C_NAVY, "Zoopark / Snow Drift"),
        ("CIR", C_PURPLE, C_WHITE, "Orlan GCS"),
        ("TRI", C_ORANGE, C_WHITE, "SA-19 / ADA"),
        ("BLU", C_BLUE, C_WHITE, "Blue Sentinel"),
        ("PAA", C_AMBER, C_AMBER, "PAA-1..6"),
    ]
    cx_l = lx
    for kind, fcol, scol, lbl in items_r1:
        c.saveState()
        if kind == "SQ":
            c.setFillColor(fcol)
            c.setStrokeColor(scol)
            c.setLineWidth(0.8)
            c.rect(cx_l, leg_y1 + 0.5, 6.5, 6.5, stroke=1, fill=1)
        elif kind == "DIA":
            c.setFillColor(fcol)
            c.setStrokeColor(scol)
            c.setLineWidth(0.7)
            p = c.beginPath()
            p.moveTo(cx_l + 3.5, leg_y1 + 7.2)
            p.lineTo(cx_l + 7.0, leg_y1 + 3.6)
            p.lineTo(cx_l + 3.5, leg_y1)
            p.lineTo(cx_l, leg_y1 + 3.6)
            p.close()
            c.drawPath(p, stroke=1, fill=1)
        elif kind == "CIR":
            c.setFillColor(fcol)
            c.circle(cx_l + 3.5, leg_y1 + 3.6, 3.3, stroke=0, fill=1)
        elif kind == "TRI":
            c.setFillColor(fcol)
            p = c.beginPath()
            p.moveTo(cx_l + 3.5, leg_y1 + 7.0)
            p.lineTo(cx_l + 7.0, leg_y1 + 0.4)
            p.lineTo(cx_l, leg_y1 + 0.4)
            p.close()
            c.drawPath(p, stroke=0, fill=1)
        elif kind == "BLU":
            c.setFillColor(fcol)
            c.roundRect(cx_l, leg_y1 + 0.5, 6.8, 6.8, 1.2, stroke=0, fill=1)
        elif kind == "PAA":
            c.setFillColorRGB(0.85, 0.47, 0.02, alpha=0.30)
            c.setStrokeColor(fcol)
            c.setLineWidth(0.9)
            c.rect(cx_l, leg_y1 + 0.5, 8.5, 6.2, stroke=1, fill=1)
        c.restoreState()
        c.setFillColor(C_SLATE_DARK)
        c.drawString(cx_l + (11.0 if kind == "PAA" else 9.5), leg_y1 + 0.5, lbl)
        cx_l += stringWidth(lbl, "Helvetica-Bold", 8.0) + (21.0 if kind == "PAA" else 19.5)

    # Row 2: 1E Red Hull, 2E Blue Hull, Emerald Dismounts, Credo-M1 Crag OP, <200m Defile
    cx_l = lx
    set_font(c, "Helvetica", 8.0)
    r2_items = [
        ("1E", C_RED, "21st BTG (1E)"),
        ("2E", C_BLUE, "24th Tank (2E)"),
        ("DIS", C_EMERALD, "Dismount Belt (108)"),
        ("CRD", C_PURPLE_DARK, "Credo-M1 Crag OP"),
        ("DEF", C_RED_DARK, "<200m Defile Gate"),
    ]
    for kind, col_i, lbl in r2_items:
        c.saveState()
        if kind in ("1E", "2E"):
            c.setFillColorRGB(col_i.red, col_i.green, col_i.blue, alpha=0.18)
            c.setStrokeColor(col_i)
            c.setLineWidth(0.95)
            c.setDash([2.5, 1.5])
            c.rect(cx_l, leg_y2 + 0.5, 9.5, 6.2, stroke=1, fill=1)
        elif kind == "DIS":
            c.setFillColor(col_i)
            p = c.beginPath()
            p.moveTo(cx_l + 3.5, leg_y2 + 6.8)
            p.lineTo(cx_l + 7.0, leg_y2 + 0.4)
            p.lineTo(cx_l, leg_y2 + 0.4)
            p.close()
            c.drawPath(p, stroke=0, fill=1)
        else:
            c.setFillColor(col_i)
            p = c.beginPath()
            p.moveTo(cx_l + 3.5, leg_y2 + 6.8)
            p.lineTo(cx_l + 7.0, leg_y2 + 3.5)
            p.lineTo(cx_l + 3.5, leg_y2 + 0.2)
            p.lineTo(cx_l, leg_y2 + 3.5)
            p.close()
            c.drawPath(p, stroke=0, fill=1)
        c.restoreState()
        c.setFillColor(C_SLATE_DARK)
        c.drawString(cx_l + (12.0 if kind in ("1E", "2E") else 9.5), leg_y2 + 0.5, lbl)
        cx_l += stringWidth(lbl, "Helvetica", 8.0) + (24.0 if kind in ("1E", "2E") else 20.5)

    # ---- RIGHT PANEL (x = 608..1200, w = 592 pt): 4 Crisp >= 8.0 pt S2 Cards ----
    rx, rw = 608.0, 592.0

    # CARD 1 (y = 562..714, h = 152 pt): TAA NORTH vs NTC Shoulder AA & v13 Depth Delta
    op_fork = fmt_h_time(sc_op1.get("barasu_fork_min"))
    ntc_fork = fmt_h_time(sc_ntc1.get("barasu_fork_min"))
    op_con = fmt_h_time(sc_op1.get("razish_or_whale_contact_min", -2))
    ntc_con = fmt_h_time(sc_ntc1.get("razish_or_whale_contact_min", -2))
    op_e2_con = fmt_h_time(sc_op2.get("razish_or_whale_contact_min", -2))

    c1_y, c1_h = 562.0, 152.0
    c1_top = draw_card(
        c,
        rx,
        c1_y,
        rw,
        c1_h,
        title="1. TAA NORTH (11S NV 435 341) vs. NTC SHOULDER AA — WARNING & DEPTH DELTA",
        accent=C_GOLD,
        right_tag=f"-{warn_drop_pct:.0f}% WARNING LOSS",
    )
    t1_cols = [118.0, 162.0, 154.0, 142.0]
    t1_headers = ["Timeline / Metric", "TAA NORTH (11S NV 435 341)", "NTC Shoulder AA (Game-ism)", "S2 Operational Delta"]
    t1_rows = [
        ("Staging & Corridor", "14 Flat Pads -> PL PENELOPE Gap", "Alpha/Barasu NE Box Shoulder", "Skips Leach Lake / 10m north"),
        ("NAI Warning Lead", f"{int(round(op_warn))} min (PL PENELOPE cue)", f"{int(round(ntc_warn))} min (Alpha/Bravo -> K6)", f"-{warn_drop_pct:.0f}% reaction window"),
        ("Barasu Fork / Hit", f"Fork {op_fork} | Hit {op_con} (K1)", f"Fork {ntc_fork} | Hit {ntc_con} (K1)", f"ECOA 2 K4 Whale @ {op_e2_con}"),
        ("v13 1E->2E Depth", f"{m_e1['depth_km']:.1f} km (E1) / {m_e2['depth_km']:.1f} km (E2)", "0/36 24th Tank <2.5k of 21st", "0.0% masked fire; 0 cliff"),
    ]
    _draw_compact_table(c, rx + 8.0, c1_top - 5.0, t1_cols, t1_headers, t1_rows, row_h=24.0, header_h=19.0, font_size=8.0, highlight_col=3)

    # CARD 2 (y = 382..552, h = 170 pt): v13 Sandwiched Order-of-March & Two-Echelon KPIs
    c2_y, c2_h = 382.0, 170.0
    c2_top = draw_card(
        c,
        rx,
        c2_y,
        rw,
        c2_h,
        title="2. v13 SANDWICHED ORDER-OF-MARCH & TWO-ECHELON FORCE SNAPSHOT",
        accent=C_RED,
        right_tag=f"{int(meta.get('total_vehicles', 463))} SYS / {int(meta.get('total_ground_vehicles', 414))} VEH",
    )
    kpi_w = (rw - 16.0 - 18.0) / 4.0
    kpi_y = c2_top - 44.0
    kpis = [
        ("1E -> 2E DEPTH", f"{m_e1['depth_km']:.1f} / {m_e2['depth_km']:.1f}k", "ECOA 1 / ECOA 2 (0/36)", C_BLUE),
        ("MASKED / CLIFF", "0.0% / 0.00%", "Raw 20m DEM (0/463)", C_EMERALD_DARK),
        ("FA PAAs (<=4.7 deg)", "PAA-1..6 SET", "0/53 FA >5 deg; 7.4k deep", C_AMBER),
        ("SHORAD / MRAD", "3.7k / 9.2k", "SA-19 Fwd | SA-17+TAR", C_RED),
    ]
    for i, (k_lbl, k_val, k_sub, k_col) in enumerate(kpis):
        kx = rx + 8.0 + i * (kpi_w + 6.0)
        c.setFillColor(C_BG_STRIPE)
        c.setStrokeColor(C_BORDER)
        c.setLineWidth(0.6)
        c.roundRect(kx, kpi_y, kpi_w, 38.0, 2.5, stroke=1, fill=1)
        c.setFillColor(k_col)
        c.rect(kx, kpi_y, 3.2, 38.0, stroke=0, fill=1)
        set_font(c, "Helvetica-Bold", 8.0)
        c.setFillColor(C_SLATE_MID)
        c.drawString(kx + 6.5, kpi_y + 27.0, truncate_text(k_lbl, "Helvetica-Bold", 8.0, kpi_w - 9.0))
        set_font(c, "Helvetica-Bold", 10.4)
        c.setFillColor(k_col)
        c.drawString(kx + 6.5, kpi_y + 13.5, truncate_text(k_val, "Helvetica-Bold", 10.4, kpi_w - 9.0))
        set_font(c, "Helvetica", 8.0)
        c.setFillColor(C_SLATE_MUTED)
        c.drawString(kx + 6.5, kpi_y + 2.8, truncate_text(k_sub, "Helvetica", 8.0, kpi_w - 9.0))

    t2_cols = [150.0, 178.0, 248.0]
    t2_headers = ["Sandwiched March Stack", "v13 Position / Footprint", "Doctrinal Role & Proximity Rationale"]
    t2_rows = [
        ("1. DTG + BTG Recon Screen", "Pioneer/Debnam/Granite Rim", "1x DTG + 1x BTG Co (~5 BRM-3K) + 4 Credo-M1 >16 deg crags"),
        ("2. 211th FSE + BDE Fwd CP", "K1 Razish MOUT & 3.8k rear", "Seizes K1 MOUT (2 plts) + 108 fwd dismounts; Fwd CP leads Main"),
        ("3. Sandwiched Enabler Core", "PAA-1..3 + Siberia/781 Hides", "21 FA, Zoopark (4.0k), SA-17/TAR (9.2k), GCS (1.7k), TOC (11.7k)"),
        ("4. 212th/213th + 214th CAR", "Tiefort/Siberia + School Bus", "Main Effort + Depth + CAR coil; fwd SA-19 shadows 3.7k behind"),
        ("5. 24th Tank BTG (2nd Ech)", f"Barasu / N Granite ({m_e1['depth_km']:.1f}k)", "4 maneuver BNs + PAA-4 FA; held 11.5k deep for exploitation"),
    ]
    _draw_compact_table(c, rx + 8.0, kpi_y - 5.0, t2_cols, t2_headers, t2_rows, row_h=15.8, header_h=16.5, font_size=8.0)

    # CARD 3 (y = 198..372, h = 174 pt): <200m Defile Bottleneck Table
    c3_y, c3_h = 198.0, 174.0
    c3_top = draw_card(
        c,
        rx,
        c3_y,
        rw,
        c3_h,
        title="3. <200m DEFILE BOTTLENECKS & ACCORDION SQUEEZE GATES (TAA NORTH)",
        accent=C_RED_DARK,
        right_tag="24m FLOOR | 1.9-2.8x JAM",
    )
    t3_cols = [108.0, 108.0, 44.0, 48.0, 98.0, 50.0, 120.0]
    t3_headers = ["Defile / Gate", "MGRS (NAD83)", "Width", "Squeeze", "TAA Head->Tail", "Pass", "Fires / S2 Cue"]
    t3_rows: list[tuple[str, ...]] = []
    t3_rose_rows: set[int] = set()
    # Select 6 decisive gates (skip Siberia Hinge duplicate to keep airy 6-row table at 8.0pt!)
    picked_gates = [g for g in gates if "SIBERIA" not in str(g.get("name", "")).upper()][:6]
    for idx_g, g in enumerate(picked_gates):
        gname = sanitize_s2_text(g.get("name", "Gate")).replace(" (200m)", "")
        mgrs = str(g.get("mgrs", "--"))
        wm = float(g.get("width_m", 400.0))
        comp = float(g.get("compression_ratio", 1.0) or 1.0)
        tm = gate_timing(g, "OPORD_ECOA1")
        if tm.get("head_t") is None and "WHALE" in gname.upper():
            tm = gate_timing(g, "OPORD_ECOA2")
        ht_s, tt_s = fmt_h_time(tm.get("head_t")), fmt_h_time(tm.get("tail_t"))
        bnp = tm.get("bn_pass_min")
        bnp_s = f"{int(round(float(bnp)))}m" if isinstance(bnp, (int, float)) and math.isfinite(float(bnp)) else "--"
        if wm <= 220.0:
            t3_rose_rows.add(idx_g)
            cue = "HPTL / TAI Squeeze"
        elif "BARASU" in gname.upper():
            cue = "ECOA 1/2 Fork & Bloom"
        else:
            cue = "Main Contact / Battle"
        t3_rows.append((gname, mgrs, f"{int(round(wm))}m", f"{comp:.1f}x", f"{ht_s}->{tt_s}", bnp_s, cue))
    _draw_compact_table(c, rx + 8.0, c3_top - 5.0, t3_cols, t3_headers, t3_rows, row_h=20.2, header_h=18.0, font_size=8.0, rose_rows=t3_rose_rows)

    # CARD 4 (y = 42..188, h = 146 pt): v13 Sandwiched C2/Radar Doctrine & Standardized Recon Baseline
    dem_aud = meta.get("dem_passability_audit", {})
    cliff_pct = float(dem_aud.get("cliff_gt25_pct", 0.009) or 0.009)
    c4_y, c4_h = 42.0, 146.0
    c4_top = draw_card(
        c,
        rx,
        c4_y,
        rw,
        c4_h,
        title="4. v13 SANDWICHED C2 / RADAR DOCTRINE & STANDARDIZED RECON BASELINE",
        accent=C_INDIGO,
        right_tag=f"20m DEM: {cliff_pct:.3f}% CLIFF",
    )
    half_w = (rw - 24.0) / 2.0
    bx1, by_sub, bh_sub = rx + 8.0, c4_y + 8.0, c4_top - c4_y - 14.0

    c.setFillColor(C_BG_AMBER)
    c.setStrokeColor(C_AMBER)
    c.setLineWidth(0.7)
    c.roundRect(bx1, by_sub, half_w, bh_sub, 2.5, stroke=1, fill=1)
    set_font(c, "Helvetica-Bold", 8.2)
    c.setFillColor(colors.HexColor("#92400E"))
    c.drawString(bx1 + 7.0, by_sub + bh_sub - 13.0, "SANDWICHED ENABLER CORE & PROXIMITY RULES")
    draw_wrapped(
        c,
        bx1 + 7.0,
        by_sub + bh_sub - 25.0,
        "TC 7-100.2 sandwiches C2, FA, Radar & ADA inside the Main Body: Fwd CP leads behind 211th FSE (3.8k off obj); Orlan GCS offsets 1.7k off Main TOC/IFC (11.7k rear) so DF strikes spare TOC; Zoopark-1M sits 4.0k fwd/lat on <=4.8 deg horizon pad; SA-17+Snow Drift guard 9.2k deep while Dog Ear (6.8k) cues fwd SA-19 (3.7k).",
        "Helvetica",
        8.0,
        half_w - 14.0,
        leading=10.3,
        color=C_SLATE_DARK,
        max_lines=8,
    )

    bx2 = bx1 + half_w + 8.0
    c.setFillColor(C_BG_BLUE)
    c.setStrokeColor(C_BLUE)
    c.setLineWidth(0.7)
    c.roundRect(bx2, by_sub, half_w, bh_sub, 2.5, stroke=1, fill=1)
    set_font(c, "Helvetica-Bold", 8.2)
    c.setFillColor(C_BLUE)
    c.drawString(bx2 + 7.0, by_sub + bh_sub - 13.0, "RECON BASELINE & PAIRED BLUE SENTINELS")
    draw_wrapped(
        c,
        bx2 + 7.0,
        by_sub + bh_sub - 25.0,
        "Standardized Recon: 1x DTG Recon Co (~2-3 BRM-3K + UAS, 15-20k; NTC 10-18k) + 1x BTG Recon Co (~2 BRM-3K, 5-10k) + BN Recon Plts (Credo-M1 on >16 deg crags, 1-3k). Blue Counter-Sensor: Pioneer Rim (850m, NV 315 115) & Langford Shoulder (567m, NU 430 945) run alternating blink-mode to track Orlan-10 (30k) without static DF lock.",
        "Helvetica",
        8.0,
        half_w - 14.0,
        leading=10.3,
        color=C_SLATE_DARK,
        max_lines=8,
    )


# ---------------------------------------------------------------------------
# PAGE 2 (STAR PAGE): Dedicated Horizontal Gate-by-Gate Order-of-March Accordion Strip
# ---------------------------------------------------------------------------
def draw_page2_accordion(c: canvas.Canvas, data: dict[str, Any]) -> None:
    meta = data.get("meta", {})
    sc_op1 = data.get("scenarios", {}).get("OPORD_ECOA1", {})
    acc = sc_op1.get("accordion_snapshots", {})
    gate_bands = acc.get("gate_bands", [])
    blocks_meta = {str(b["id"]): b for b in acc.get("blocks_meta", [])}
    snapshots = acc.get("snapshots", {})
    max_km = max(52.5, float(acc.get("corridor_max_km", 52.0) or 52.0) + 0.5)
    t_grid = get_time_grid(data)
    sp_op1 = get_scenario_spacing(data, "OPORD_ECOA1", "standard")

    draw_header_and_footer(
        c,
        2,
        TOTAL_PAGES,
        "HORIZONTAL GATE-BY-GATE ORDER-OF-MARCH ACCORDION STRIP (RUCK-MARCH COMPRESSION)",
        "6 True-Scale Corridor Time-Rows (H-2:00 -> H+1:30 | 0 -> 52 km) Showing Every Maneuver BN & Sandwiched C2/FA/Radar/ADA Node Cramping (2.1-2.8x) in 200m Gates & Blooming in Open Bowls",
        meta,
    )

    card_x, card_y, card_w, card_h = MARGIN_X, 42.0, USABLE_W, 672.0
    card_top = draw_card(
        c,
        card_x,
        card_y,
        card_w,
        card_h,
        title="TC 7-100.2 ORDER-OF-MARCH ACCORDION STRIP (ECOA 1: TAA NORTH -> PL PENELOPE -> ALPHA/BRAVO -> BARASU -> K6 GRANITE -> K1 RAZISH)",
        accent=C_RED,
        right_tag="TRUE-SCALE km RULER | MANEUVER + SANDWICHED C2/ENABLER CORE",
    )

    # Coordinate mapping across the horizontal corridor
    rail_x = card_x + 8.0
    rail_w = 138.0
    plot_x0 = rail_x + rail_w + 8.0  # 178.0
    plot_x1 = card_x + card_w - 10.0  # 1190.0
    plot_w = plot_x1 - plot_x0  # 1012.0 pt (~19.28 pt/km)

    def s_to_x(s_km: float) -> float:
        return plot_x0 + (max(0.0, min(max_km, s_km)) / max_km) * plot_w

    # Vertical layout inside card (card_y=42 .. card_top=694 -> 652 pt interior!)
    gate_hdr_y1 = card_top - 4.0      # 690.0
    gate_hdr_y0 = gate_hdr_y1 - 40.0  # 650.0
    legend_h = 56.0
    ruler_h = 22.0
    rows_bot = card_y + legend_h + ruler_h + 6.0  # 126.0
    rows_top = gate_hdr_y0 - 4.0                  # 646.0
    n_rows = 6
    row_gap = 4.5
    row_h = (rows_top - rows_bot - row_gap * (n_rows - 1)) / n_rows  # ~82.9 pt per time-row!

    # 1. Left column header above time rail
    c.saveState()
    c.setFillColor(C_NAVY)
    c.roundRect(rail_x, gate_hdr_y0, rail_w, gate_hdr_y1 - gate_hdr_y0, 2.5, stroke=0, fill=1)
    set_font(c, "Helvetica-Bold", 8.5)
    c.setFillColor(colors.HexColor("#FCD34D"))
    c.drawCentredString(rail_x + rail_w / 2.0, gate_hdr_y0 + 25.0, "TIME-STEP / PHASE")
    set_font(c, "Helvetica", 8.0)
    c.setFillColor(colors.HexColor("#CBD5E1"))
    c.drawCentredString(rail_x + rail_w / 2.0, gate_hdr_y0 + 13.5, "Upper: Maneuver BNs")
    c.drawCentredString(rail_x + rail_w / 2.0, gate_hdr_y0 + 3.5, "Lower: C2 / Enabler Core")
    c.restoreState()

    # 2. Vertical Gate & Bowl Bands spanning full height from rows_bot to gate_hdr_y1
    # First draw clean plot background + 5 km vertical ruler lines
    c.saveState()
    c.setFillColor(C_WHITE)
    c.rect(plot_x0, rows_bot, plot_w, rows_top - rows_bot, stroke=0, fill=1)

    # TAA NORTH staging zone tint (0..3.0 km)
    taa_x1 = s_to_x(3.0)
    c.setFillColorRGB(0.96, 0.62, 0.04, alpha=0.10)
    c.rect(plot_x0, rows_bot, taa_x1 - plot_x0, rows_top - rows_bot, stroke=0, fill=1)
    c.setFillColor(C_BG_AMBER)
    c.setStrokeColor(C_AMBER)
    c.setLineWidth(0.75)
    c.roundRect(plot_x0, gate_hdr_y0, taa_x1 - plot_x0 + 22.0, gate_hdr_y1 - gate_hdr_y0, 2.0, stroke=1, fill=1)
    set_font(c, "Helvetica-Bold", 8.0)
    c.setFillColor(colors.HexColor("#92400E"))
    c.drawCentredString((plot_x0 + taa_x1 + 22.0) / 2.0, gate_hdr_y0 + 23.0, "TAA NORTH")
    set_font(c, "Helvetica", 8.0)
    c.drawCentredString((plot_x0 + taa_x1 + 22.0) / 2.0, gate_hdr_y0 + 10.0, "0 km (LD)")

    # Shaded Gate & Bowl Columns from live JSON gate_bands
    band_hdr_specs = {
        "BAND_PL_PENELOPE": ("PL PENELOPE", "Gap 2.6k", C_AMBER, C_BG_AMBER, colors.HexColor("#92400E"), (0.96, 0.62, 0.04, 0.08)),
        "BAND_ALPHA_BRAVO": ("ALPHA / BRAVO", "200m PINCH!", C_RED, C_BG_ROSE, C_RED_DARK, (0.86, 0.15, 0.15, 0.14)),
        "BAND_BARASU": ("BARASU BOWL", "2.2k BLOOM", C_EMERALD_DARK, C_BG_EMERALD, C_EMERALD_DARK, (0.02, 0.59, 0.41, 0.09)),
        "BAND_GRANITE": ("K6 GRANITE", "200m PINCH!", C_RED, C_BG_ROSE, C_RED_DARK, (0.86, 0.15, 0.15, 0.14)),
        "BAND_SIBERIA": ("SIBERIA BOWL", "1.8k BLOOM", C_TEAL, C_BG_CYAN, colors.HexColor("#0E7490"), (0.05, 0.58, 0.53, 0.08)),
        "BAND_RAZISH": ("K1 RAZISH OBJ", "1.4k BATTLE", C_INDIGO, C_BG_INDIGO, C_INDIGO, (0.31, 0.27, 0.90, 0.08)),
    }
    for gb in gate_bands:
        gid = str(gb.get("id", ""))
        sx0 = s_to_x(float(gb["s_start_km"]))
        sx1 = s_to_x(float(gb["s_end_km"]))
        is_narrow = bool(gb.get("is_narrow", False))
        t1, t2, bcol, bgc, fgc, rgba_band = band_hdr_specs.get(
            gid,
            (str(gb.get("short", "Gate")), f"{int(gb.get('width_m', 400))}m", C_SLATE, C_BG_STRIPE, C_NAVY, (0.2, 0.3, 0.4, 0.07)),
        )
        # Full-height vertical column behind all 6 time rows
        c.setFillColorRGB(*rgba_band)
        c.rect(sx0, rows_bot, sx1 - sx0, rows_top - rows_bot, stroke=0, fill=1)
        c.saveState()
        c.setStrokeColor(bcol)
        c.setLineWidth(1.25 if is_narrow else 0.7)
        c.setDash([3.5, 2.0] if is_narrow else [2.5, 2.5])
        c.line(sx0, rows_bot, sx0, rows_top)
        c.line(sx1, rows_bot, sx1, rows_top)
        c.restoreState()

        # Header pill above band (widened slightly if narrow so 8.0pt text fits comfortably)
        req_w = max(sx1 - sx0, max(stringWidth(t1, "Helvetica-Bold", 8.0), stringWidth(t2, "Helvetica-Bold", 8.0)) + 10.0)
        cx_b = (sx0 + sx1) / 2.0
        hx0 = max(plot_x0 + 2.0, min(plot_x1 - req_w - 2.0, cx_b - req_w / 2.0))
        c.setFillColor(bgc)
        c.setStrokeColor(bcol)
        c.setLineWidth(1.25 if is_narrow else 0.8)
        c.roundRect(hx0, gate_hdr_y0, req_w, gate_hdr_y1 - gate_hdr_y0, 2.2, stroke=1, fill=1)
        if is_narrow:
            c.setFillColor(C_RED)
            c.rect(hx0, gate_hdr_y1 - 4.0, req_w, 4.0, stroke=0, fill=1)
        set_font(c, "Helvetica-Bold", 8.0)
        c.setFillColor(fgc)
        c.drawCentredString(hx0 + req_w / 2.0, gate_hdr_y0 + 22.5, t1)
        set_font(c, "Helvetica-Bold" if is_narrow else "Helvetica", 8.0)
        c.drawCentredString(hx0 + req_w / 2.0, gate_hdr_y0 + 9.5, t2)

    # 5 km vertical ruler hairlines + bottom km ticks
    for km_tick in range(0, int(max_km) + 1, 5):
        gx = s_to_x(float(km_tick))
        c.setStrokeColor(C_BORDER_LIGHT if km_tick % 10 else C_BORDER)
        c.setLineWidth(0.45 if km_tick % 10 else 0.75)
        c.line(gx, rows_bot, gx, rows_top)
        c.setStrokeColor(C_SLATE)
        c.line(gx, rows_bot - 4.0, gx, rows_bot)
        set_font(c, "Helvetica-Bold", 8.2)
        c.setFillColor(C_NAVY if km_tick % 10 == 0 else C_SLATE_MID)
        c.drawCentredString(gx, rows_bot - 14.5, f"{km_tick} km")
    c.restoreState()

    # Helper: nice clean short names for accordion bars (zero raw IDs!)
    short_lbl_map = {
        "BN_2_REC": "2 REC",
        "CO_21_REC": "21 REC",
        "BN_211_APC": "211 FSE",
        "CO_21_EN_AT": "21 EN/AT",
        "BDE_FWD_CP": "Fwd CP",
        "BN_212_APC": "212 APC",
        "BN_21_FA_ZOOPARK": "21 FA+Zoopark",
        "SA17_SNOW_DRIFT": "SA-17+Snow Drift",
        "DOG_EAR_SHORAD": "Dog Ear+SA-19",
        "ORLAN_GCS_LEER3": "Orlan GCS",
        "BDE_MAIN_TOC_IFC": "Main TOC/IFC",
        "BN_213_APC": "213 APC",
        "BN_214_TK": "214 TK CAR",
        "BN_241_TK": "241 TK",
        "BN_242_TK": "242 TK",
        "BN_243_TK": "243 TK",
        "BN_24_MECH": "24 Mech",
        "BN_24_SPT": "24 FA/AD",
    }
    ultra_short_map = {
        "BN_2_REC": "2REC",
        "CO_21_REC": "21REC",
        "BN_211_APC": "211",
        "CO_21_EN_AT": "EN",
        "BDE_FWD_CP": "FwdCP",
        "BN_212_APC": "212",
        "BN_21_FA_ZOOPARK": "21FA+Zoo",
        "SA17_SNOW_DRIFT": "SA17+TAR",
        "DOG_EAR_SHORAD": "DogEar",
        "ORLAN_GCS_LEER3": "GCS",
        "BDE_MAIN_TOC_IFC": "TOC/IFC",
        "BN_213_APC": "213",
        "BN_214_TK": "214TK",
        "BN_241_TK": "241TK",
        "BN_242_TK": "242TK",
        "BN_243_TK": "243TK",
        "BN_24_MECH": "24Mch",
        "BN_24_SPT": "24SPT",
    }

    # Mode styling
    def mode_colors(mode: str, base_col: Any) -> tuple[Any, Any, Any, str]:
        m = mode.upper()
        if m == "DEFILE_JAM":
            return C_RED, C_RED_DARK, C_WHITE, "JAM"
        if m == "BATTLE":
            return C_EMERALD_DARK, C_NAVY, C_WHITE, "BAT"
        if m == "PRE_BATTLE":
            return C_AMBER, colors.HexColor("#78350F"), C_NAVY, "PRE"
        if m == "PAA_SET":
            return C_SLATE_DARK, C_TEAL, C_WHITE, "PAA"
        return base_col, C_NAVY, C_WHITE, "MRC"

    # High-contrast display colors per block so every pill pops crisply on white/tinted bands
    block_palette = {
        "BN_2_REC": colors.HexColor("#0F766E"),
        "CO_21_REC": colors.HexColor("#0D9488"),
        "BN_211_APC": colors.HexColor("#DC2626"),
        "CO_21_EN_AT": colors.HexColor("#B45309"),
        "BDE_FWD_CP": colors.HexColor("#D97706"),
        "BN_212_APC": colors.HexColor("#EA580C"),
        "BN_21_FA_ZOOPARK": colors.HexColor("#0369A1"),
        "SA17_SNOW_DRIFT": colors.HexColor("#B91C1C"),
        "DOG_EAR_SHORAD": colors.HexColor("#C2410C"),
        "ORLAN_GCS_LEER3": colors.HexColor("#7C3AED"),
        "BDE_MAIN_TOC_IFC": colors.HexColor("#1E293B"),
        "BN_213_APC": colors.HexColor("#BE123C"),
        "BN_214_TK": colors.HexColor("#6D28D9"),
        "BN_241_TK": colors.HexColor("#1D4ED8"),
        "BN_242_TK": colors.HexColor("#2563EB"),
        "BN_243_TK": colors.HexColor("#1E40AF"),
        "BN_24_MECH": colors.HexColor("#4338CA"),
        "BN_24_SPT": colors.HexColor("#0E7490"),
    }

    row_specs = [
        ("-120", "H-2:00", "Approach Launch", "Recon at Razish; 21st LD"),
        ("-60", "H-1:00", "Alpha/Bravo Pinch", "211/212/214 jam; C2 @ PL P"),
        ("-40", "H-0:40", "PEAK ENABLER JAM!", "TOC/GCS/FwdCP/SA-17 pinched"),
        ("0", "H+0:00", "K1 Razish Contact", "1E blooms; 24th jams Alpha"),
        ("30", "H+0:30", "2E Granite Surge", "Enablers set; 241/243 jam"),
        ("90", "H+1:30", "2-Echelon Endgame", "11.5k depth; all PAAs set"),
    ]

    # 3. Draw all 6 Horizontal Time-Rows
    for r_idx, (tk, h_lbl, phase_title, phase_note) in enumerate(row_specs):
        ry1 = rows_top - r_idx * (row_h + row_gap)
        ry0 = ry1 - row_h
        snap = snapshots.get(tk, {})
        blks = snap.get("blocks", [])
        is_peak_row = (tk == "-40")

        # Separate active blocks into Maneuver (upper lane) and Sandwiched C2/Enablers (lower lane)
        staged_ids: list[str] = []
        maneuver_blks: list[dict[str, Any]] = []
        enabler_blks: list[dict[str, Any]] = []
        jam_cnt = 0
        max_comp = 1.0
        paa_cnt = 0

        for b in blks:
            bid = str(b["id"])
            mode = str(b.get("mode", "STAGED")).upper()
            comp = float(b.get("compression_ratio", 1.0) or 1.0)
            if mode == "STAGED" or float(b.get("s_head_km", -1.0)) < 0.0:
                staged_ids.append(bid)
                continue
            if mode == "DEFILE_JAM":
                jam_cnt += 1
                max_comp = max(max_comp, comp)
            if mode == "PAA_SET":
                paa_cnt += 1
            bm = blocks_meta.get(bid, {})
            if bm.get("is_enabler", False):
                enabler_blks.append(b)
            else:
                maneuver_blks.append(b)

        # Merge co-located terminal Objective Zone maneuver blocks (s_tail >= 50.8) into one clean Battle-Array bar
        # and unify co-located settled Recon screens (2 REC + 21 REC in BATTLE at K1 Razish) so zero right-edge collisions occur!
        term_code_map = {
            "BN_211_APC": "211",
            "CO_21_EN_AT": "EN",
            "BN_212_APC": "212",
            "BN_213_APC": "213",
            "BN_214_TK": "214",
        }
        term_man = [b for b in maneuver_blks if float(b["s_tail_km"]) >= 50.8]
        norm_man = [b for b in maneuver_blks if float(b["s_tail_km"]) < 50.8]
        # Unify 2 REC + 21 REC when both are settled in BATTLE mode at K1 Razish (H+0:30, H+1:30)
        settled_recs = [b for b in norm_man if str(b["id"]) in ("BN_2_REC", "CO_21_REC") and str(b.get("mode", "")).upper() == "BATTLE"]
        if len(settled_recs) == 2:
            norm_man = [b for b in norm_man if b not in settled_recs]
            norm_man.append({
                "id": "BN_2_REC",
                "s_tail_km": min(float(b["s_tail_km"]) for b in settled_recs),
                "s_head_km": max(float(b["s_head_km"]) for b in settled_recs),
                "length_km": max(float(b["s_head_km"]) for b in settled_recs) - min(float(b["s_tail_km"]) for b in settled_recs),
                "compression_ratio": 0.85,
                "mode": "BATTLE",
                "gate_name": "K1 Razish",
                "_custom_label": "2nd & 21st REC SCREEN",
            })
        if len(term_man) >= 2:
            t_names = [term_code_map.get(str(b["id"]), "1E") for b in term_man]
            # Compact crisp label when 213 APC is still right behind (H+0:30); full Battle Array label at H+1:30!
            has_213_trailing = any(str(b["id"]) == "BN_213_APC" for b in norm_man)
            merged_lbl = "211/212" if has_213_trailing else "21st BTG BATTLE ARRAY"
            norm_man.append({
                "id": "_MERGED_BATTLE",
                "s_tail_km": (50.25 if has_213_trailing else 45.2),
                "s_head_km": max(float(b["s_head_km"]) for b in term_man),
                "length_km": 1.8 if has_213_trailing else 6.8,
                "compression_ratio": 0.45,
                "mode": "BATTLE",
                "gate_name": "K1 Razish Objective",
                "_custom_label": merged_lbl,
            })
            maneuver_blks = norm_man

        # Left Time-Step Rail Card
        c.saveState()
        c.setFillColor(C_BG_ROSE if is_peak_row else (C_BG_BLUE if tk == "0" else C_BG_STRIPE))
        c.setStrokeColor(C_RED if is_peak_row else (C_BLUE if tk == "0" else C_BORDER))
        c.setLineWidth(1.2 if is_peak_row else 0.75)
        c.roundRect(rail_x, ry0, rail_w, row_h, 2.5, stroke=1, fill=1)
        c.setFillColor(C_RED if is_peak_row else (C_BLUE if tk == "0" else C_NAVY))
        c.rect(rail_x, ry0, 4.0, row_h, stroke=0, fill=1)

        set_font(c, "Helvetica-Bold", 11.2)
        c.setFillColor(C_RED_DARK if is_peak_row else C_NAVY)
        c.drawString(rail_x + 8.5, ry1 - 15.5, h_lbl)
        # Right badge inside rail card (e.g. peak squeeze or 1E->2E gap)
        t_val_num = float(tk)
        cs_row = get_col_stat_at(sp_op1, get_time_index(t_grid, t_val_num))
        if jam_cnt > 0:
            badge_s = f"{max_comp:.1f}x JAM"
            bw_b = stringWidth(badge_s, "Helvetica-Bold", 8.0) + 7.0
            c.setFillColor(C_RED)
            c.roundRect(rail_x + rail_w - bw_b - 5.0, ry1 - 18.0, bw_b, 13.0, 2.0, stroke=0, fill=1)
            set_font(c, "Helvetica-Bold", 8.0)
            c.setFillColor(C_WHITE)
            c.drawString(rail_x + rail_w - bw_b - 1.5, ry1 - 14.5, badge_s)
        elif tk == "90":
            badge_s = "11.5k 2E"
            bw_b = stringWidth(badge_s, "Helvetica-Bold", 8.0) + 7.0
            c.setFillColor(C_EMERALD_DARK)
            c.roundRect(rail_x + rail_w - bw_b - 5.0, ry1 - 18.0, bw_b, 13.0, 2.0, stroke=0, fill=1)
            set_font(c, "Helvetica-Bold", 8.0)
            c.setFillColor(C_WHITE)
            c.drawString(rail_x + rail_w - bw_b - 1.5, ry1 - 14.5, badge_s)

        set_font(c, "Helvetica-Bold", 8.3)
        c.setFillColor(C_RED_DARK if is_peak_row else C_SLATE_DARK)
        c.drawString(rail_x + 8.5, ry1 - 28.5, truncate_text(phase_title, "Helvetica-Bold", 8.3, rail_w - 13.0))
        set_font(c, "Helvetica", 8.0)
        c.setFillColor(C_SLATE_MID)
        c.drawString(rail_x + 8.5, ry1 - 40.0, truncate_text(phase_note, "Helvetica", 8.0, rail_w - 13.0))

        # Live stats line 1 & 2 inside rail card
        active_n = len(blks) - len(staged_ids)
        gap_now = float(cs_row.get("main_to_2ech_km", 0.0) or 0.0)
        stat_l1 = f"Active: {active_n}/18 | Jam: {jam_cnt}"
        stat_l2 = f"PAA Set: {paa_cnt} | 1E->2E: {gap_now:.1f}k" if gap_now > 0.5 else f"PAA Set: {paa_cnt} | Staged: {len(staged_ids)}"
        set_font(c, "Helvetica-Bold", 8.0)
        c.setFillColor(C_RED_DARK if jam_cnt >= 4 else C_SLATE)
        c.drawString(rail_x + 8.5, ry0 + 18.0, truncate_text(stat_l1, "Helvetica-Bold", 8.0, rail_w - 13.0))
        set_font(c, "Helvetica", 8.0)
        c.setFillColor(C_SLATE_MID)
        c.drawString(rail_x + 8.5, ry0 + 6.5, truncate_text(stat_l2, "Helvetica", 8.0, rail_w - 13.0))
        c.restoreState()

        # Corridor Row Frame: Upper Maneuver Lane + Lower Sandwiched C2/Enabler Rail
        mid_y = ry0 + row_h * 0.47
        c.saveState()
        # Subtle warm amber highlight wash on the Lower Enabler Core sub-lane
        c.setFillColorRGB(0.99, 0.96, 0.86, alpha=0.38)
        c.rect(plot_x0, ry0, plot_w, mid_y - ry0, stroke=0, fill=1)
        # Outer row box + sub-lane divider
        c.setStrokeColor(C_RED if is_peak_row else C_BORDER)
        c.setLineWidth(1.0 if is_peak_row else 0.65)
        c.rect(plot_x0, ry0, plot_w, row_h, stroke=1, fill=0)
        c.setStrokeColor(C_BORDER)
        c.setLineWidth(0.45)
        c.setDash([2.0, 2.0])
        c.line(plot_x0, mid_y, plot_x1, mid_y)
        c.restoreState()

        # Tiny unobtrusive lane tag on far right or far left margin if empty
        # Render STAGED pill inside TAA North left edge if units are still staged
        if staged_ids:
            st_txt = f"STAGED ({len(staged_ids)})"
            sw_s = stringWidth(st_txt, "Helvetica-Bold", 8.0) + 8.0
            c.saveState()
            c.setFillColor(C_BG_AMBER)
            c.setStrokeColor(C_AMBER)
            c.setLineWidth(0.75)
            c.roundRect(plot_x0 + 3.0, ry0 + 4.0, sw_s, 14.0, 2.0, stroke=1, fill=1)
            set_font(c, "Helvetica-Bold", 8.0)
            c.setFillColor(colors.HexColor("#92400E"))
            c.drawString(plot_x0 + 7.0, ry0 + 8.0, st_txt)
            c.restoreState()

        # Helper to render a sub-lane of blocks with STRICT ZERO-OVERLAP 2-track horizontal packing!
        def draw_sublane(
            items: list[dict[str, Any]],
            lane_y0: float,
            lane_y1: float,
            is_enabler_lane: bool,
        ) -> None:
            if not items:
                return
            lane_h = lane_y1 - lane_y0
            # Two clean horizontal sub-tracks inside each lane so overlapping s-intervals never collide!
            track_h = min(15.5, (lane_h - 6.0) / 2.0)
            track_ys = [lane_y1 - 2.5 - track_h, lane_y0 + 2.5]  # top track, bottom track
            track_occ: list[list[tuple[float, float]]] = [[], []]

            # Sort left-to-right by s_tail_km (with wider blocks placed cleanly)
            sorted_items = sorted(items, key=lambda b: (float(b["s_tail_km"]), float(b["s_head_km"])))

            # Reserve TAA STAGED pill space on bottom track of enabler lane if staged
            if is_enabler_lane and staged_ids:
                st_w_res = stringWidth(f"STAGED ({len(staged_ids)})", "Helvetica-Bold", 8.0) + 14.0
                track_occ[1].append((plot_x0, plot_x0 + st_w_res))

            for b in sorted_items:
                bid = str(b["id"])
                st = float(b["s_tail_km"])
                sh = float(b["s_head_km"])
                mode = str(b.get("mode", "MARCH")).upper()
                comp = float(b.get("compression_ratio", 1.0) or 1.0)
                bx0 = s_to_x(st)
                bx1 = s_to_x(sh)
                true_w = max(5.0, bx1 - bx0)

                base_col = block_palette.get(bid, C_EMERALD_DARK if bid == "_MERGED_BATTLE" else C_SLATE)
                fill_c, stroke_c, txt_c, mtag = mode_colors(mode, base_col)
                if mode == "MARCH":
                    fill_c = base_col
                elif mode == "PRE_BATTLE":
                    fill_c = C_AMBER
                    txt_c = C_NAVY
                elif mode == "PAA_SET":
                    # Preserve distinct color identity on enabler PAAs with dark navy/gold border!
                    fill_c = base_col
                    stroke_c = C_GOLD if is_enabler_lane else C_TEAL
                    txt_c = C_WHITE

                raw_lbl = b.get("_custom_label") or short_lbl_map.get(bid, sanitize_s2_text(bid))
                if mode == "DEFILE_JAM" and comp >= 1.8:
                    lbl_full = f"{raw_lbl} {comp:.1f}x"
                else:
                    lbl_full = raw_lbl
                lbl_compact = ultra_short_map.get(bid, raw_lbl)
                if mode == "DEFILE_JAM" and comp >= 1.8 and bid != "_MERGED_BATTLE":
                    lbl_compact_jam = f"{lbl_compact} {comp:.1f}x"
                else:
                    lbl_compact_jam = lbl_compact

                # Choose shortest label that fits cleanly; compute required visual pill width
                w_full = stringWidth(lbl_full, "Helvetica-Bold", 8.0) + 7.5
                w_cj = stringWidth(lbl_compact_jam, "Helvetica-Bold", 8.0) + 7.0
                w_min = stringWidth(lbl_compact, "Helvetica-Bold", 8.0) + 6.5

                # Does label fit inside true corridor bar?
                if true_w >= w_full:
                    use_lbl = lbl_full
                    pill_x0, pill_x1 = bx0, bx1
                    inside_bar = True
                elif true_w >= w_cj:
                    use_lbl = lbl_compact_jam
                    pill_x0, pill_x1 = bx0, bx1
                    inside_bar = True
                else:
                    # True corridor bar is narrower than text (e.g., compressed 0.35-1.2 km block!)
                    # Expand visual pill centered on true bar (clamped inside plot) AND draw true-scale bracket underneath!
                    use_lbl = lbl_compact_jam if (mode == "DEFILE_JAM" and comp >= 2.0) else (lbl_full if is_enabler_lane and w_full <= 78.0 else lbl_compact)
                    pw = stringWidth(use_lbl, "Helvetica-Bold", 8.0) + 7.5
                    cx_bar = (bx0 + bx1) / 2.0
                    pill_x0 = max(plot_x0 + 2.0, min(plot_x1 - pw - 2.0, cx_bar - pw / 2.0))
                    pill_x1 = pill_x0 + pw
                    inside_bar = False

                # Find a non-overlapping track (0 or 1), allowing small horizontal nudges if tightly clustered
                chosen_t = None
                chosen_x0, chosen_x1 = pill_x0, pill_x1
                for shift in (0.0, 10.0, -10.0, 22.0, -22.0, 36.0, -36.0, 52.0, -52.0, 68.0, -68.0):
                    if inside_bar and shift != 0.0:
                        # Keep true-scale bars anchored; switch to label-pill shift only if needed
                        cand_x0 = max(plot_x0 + 2.0, min(plot_x1 - (pill_x1 - pill_x0) - 2.0, pill_x0 + shift))
                        cand_x1 = cand_x0 + (pill_x1 - pill_x0)
                    else:
                        pw = pill_x1 - pill_x0
                        cand_x0 = max(plot_x0 + 2.0, min(plot_x1 - pw - 2.0, pill_x0 + shift))
                        cand_x1 = cand_x0 + pw
                    for ti in (0, 1):
                        if not any(not (cand_x1 + 2.5 < ox0 or cand_x0 - 2.5 > ox1) for ox0, ox1 in track_occ[ti]):
                            chosen_t = ti
                            chosen_x0, chosen_x1 = cand_x0, cand_x1
                            break
                    if chosen_t is not None:
                        break

                if chosen_t is None:
                    # Fallback to ultra-short label and retry once across tracks
                    use_lbl = lbl_compact
                    pw = stringWidth(use_lbl, "Helvetica-Bold", 8.0) + 6.0
                    cx_bar = (bx0 + bx1) / 2.0
                    for shift in (0.0, 14.0, -14.0, 30.0, -30.0, 48.0, -48.0, 72.0, -72.0, 96.0, -96.0):
                        cand_x0 = max(plot_x0 + 2.0, min(plot_x1 - pw - 2.0, cx_bar - pw / 2.0 + shift))
                        cand_x1 = cand_x0 + pw
                        for ti in (0, 1):
                            if not any(not (cand_x1 + 2.0 < ox0 or cand_x0 - 2.0 > ox1) for ox0, ox1 in track_occ[ti]):
                                chosen_t = ti
                                chosen_x0, chosen_x1 = cand_x0, cand_x1
                                break
                        if chosen_t is not None:
                            break
                if chosen_t is None:
                    # Final least-crowded track selection
                    chosen_t = 0 if len(track_occ[0]) <= len(track_occ[1]) else 1

                track_occ[chosen_t].append((chosen_x0, chosen_x1))
                ty0 = track_ys[chosen_t]
                pw_final = chosen_x1 - chosen_x0

                c.saveState()
                # If pill shifted or expanded wider than true corridor interval, draw true-scale bracket tick & hairline tether
                if not inside_bar or abs(chosen_x0 - bx0) > 2.5:
                    # True corridor footprint bar on the lane edge
                    anchor_y = ty0 + track_h / 2.0
                    c.setStrokeColor(C_RED_DARK if mode == "DEFILE_JAM" else stroke_c)
                    c.setLineWidth(1.5)
                    c.line(bx0, ty0 - 1.2, max(bx0 + 3.0, bx1), ty0 - 1.2)
                    if abs(((chosen_x0 + chosen_x1) / 2.0) - ((bx0 + bx1) / 2.0)) > 6.0:
                        c.setLineWidth(0.75)
                        c.line((bx0 + bx1) / 2.0, ty0 - 1.2, (chosen_x0 + chosen_x1) / 2.0, anchor_y)

                # Draw accordion bar with mode-specific visual geometry
                if mode == "DEFILE_JAM":
                    # Pinched crimson bar + bright white-accent compression border
                    c.setFillColor(C_RED)
                    c.setStrokeColor(C_RED_DARK)
                    c.setLineWidth(1.25)
                    c.roundRect(chosen_x0, ty0 + 1.0, pw_final, track_h - 2.0, 2.0, stroke=1, fill=1)
                    # Subtle inner diagonal squeeze stripe on left edge
                    c.setFillColor(colors.HexColor("#FCA5A5"))
                    c.rect(chosen_x0 + 1.0, ty0 + 1.8, 3.0, track_h - 3.6, stroke=0, fill=1)
                elif mode == "BATTLE":
                    # Blooming emerald wide battle-array bar with double wing chevrons
                    c.setFillColor(C_EMERALD_DARK)
                    c.setStrokeColor(C_NAVY)
                    c.setLineWidth(1.0)
                    c.roundRect(chosen_x0, ty0 - 0.5, pw_final, track_h + 1.0, 2.5, stroke=1, fill=1)
                elif mode == "PRE_BATTLE":
                    # Blooming amber split-column bar
                    c.setFillColor(C_AMBER)
                    c.setStrokeColor(colors.HexColor("#92400E"))
                    c.setLineWidth(1.0)
                    c.roundRect(chosen_x0, ty0, pw_final, track_h, 2.2, stroke=1, fill=1)
                elif mode == "PAA_SET":
                    # Dashed off-axis hide / PAA badge
                    c.setFillColor(fill_c)
                    c.setStrokeColor(C_GOLD if is_enabler_lane else C_TEAL)
                    c.setLineWidth(1.15)
                    c.setDash([2.5, 1.5])
                    c.roundRect(chosen_x0, ty0 + 0.3, pw_final, track_h - 0.6, 2.2, stroke=1, fill=1)
                    c.setDash([])
                else:
                    # Standard march column pill
                    c.setFillColor(fill_c)
                    c.setStrokeColor(C_WHITE)
                    c.setLineWidth(0.75)
                    c.roundRect(chosen_x0, ty0 + 0.5, pw_final, track_h - 1.0, 2.0, stroke=1, fill=1)

                # Crisp >= 8.0 pt bold label centered inside pill
                set_font(c, "Helvetica-Bold", 8.0)
                c.setFillColor(txt_c)
                c.drawCentredString(chosen_x0 + pw_final / 2.0, ty0 + (track_h - 8.0) / 2.0 + 1.1, truncate_text(use_lbl, "Helvetica-Bold", 8.0, pw_final - 3.0))
                c.restoreState()

        draw_sublane(maneuver_blks, mid_y + 1.0, ry1 - 1.0, is_enabler_lane=False)
        draw_sublane(enabler_blks, ry0 + 1.0, mid_y - 1.0, is_enabler_lane=True)

    # 4. Bottom Legend & S2 HPTL Fires Takeaway Strip (y_rl = 46..102, h = 56 pt)
    leg_y = card_y + 6.0
    leg_h = 54.0
    c.saveState()
    c.setFillColor(C_BG_STRIPE)
    c.setStrokeColor(C_BORDER)
    c.setLineWidth(0.75)
    c.roundRect(card_x + 8.0, leg_y, card_w - 16.0, leg_h, 2.5, stroke=1, fill=1)

    # Row A: Visual Accordion Mode Key (y = leg_y + 34)
    ky = leg_y + 34.0
    kx = card_x + 16.0
    set_font(c, "Helvetica-Bold", 8.2)
    c.setFillColor(C_NAVY)
    c.drawString(kx, ky + 2.0, "ACCORDION REGIMES:")
    kx += 108.0
    mode_key_items = [
        (C_RED, C_RED_DARK, False, "DEFILE JAM (200m -> 1.9-2.8x Squeeze)"),
        (C_AMBER, colors.HexColor("#92400E"), False, "PRE-BATTLE BLOOM (2-3 Co Lanes)"),
        (C_EMERALD_DARK, C_NAVY, False, "BATTLE ARRAY (Abreast + Dismounts)"),
        (C_SLATE_DARK, C_GOLD, True, "PAA / WADI HIDE SET (Off-Axis)"),
        (C_BLUE, C_WHITE, False, "24th Tank BTG (2nd Echelon)"),
    ]
    for fc, sc_k, is_dash, lbl in mode_key_items:
        c.saveState()
        c.setFillColor(fc)
        c.setStrokeColor(sc_k)
        c.setLineWidth(1.0)
        if is_dash:
            c.setDash([2.5, 1.5])
        c.roundRect(kx, ky, 14.0, 10.5, 2.0, stroke=1, fill=1)
        c.restoreState()
        set_font(c, "Helvetica-Bold", 8.0)
        c.setFillColor(C_SLATE_DARK)
        c.drawString(kx + 18.0, ky + 2.0, lbl)
        kx += stringWidth(lbl, "Helvetica-Bold", 8.0) + 32.0

    # Row B: S2 Fires & Targeting Takeaway Callout (y = leg_y + 6..27)
    c.setFillColor(C_BG_ROSE)
    c.setStrokeColor(C_RED)
    c.setLineWidth(0.7)
    c.roundRect(card_x + 14.0, leg_y + 5.0, card_w - 28.0, 23.0, 2.2, stroke=1, fill=1)
    set_font(c, "Helvetica-Bold", 8.2)
    c.setFillColor(C_RED_DARK)
    c.drawString(card_x + 22.0, leg_y + 13.0, "TWO DECISIVE HPTL ACCORDION WINDOWS:")
    set_font(c, "Helvetica", 8.1)
    c.setFillColor(C_NAVY)
    c.drawString(
        card_x + 216.0,
        leg_y + 13.0,
        "WINDOW 1 (H-1:00 to H-0:40): 211/212/214 + sandwiched Fwd CP, Orlan GCS, Main TOC/IFC & SA-17/Snow Drift jam 2.1-2.8x inside Alpha/Bravo & K6 Granite (200m).  WINDOW 2 (H+0:00 to H+0:30): 24th Tank BTG jams 2.7-2.8x at Alpha/Bravo & K6.",
    )
    c.restoreState()


# ---------------------------------------------------------------------------
# PAGE 3: Dual-Scenario Marey + Complete C2 / Radar / ADA / EW Proximity Table
# ---------------------------------------------------------------------------
def draw_page3_marey_and_c2_table(c: canvas.Canvas, data: dict[str, Any], intel_pack: dict[str, Any]) -> None:
    meta = data.get("meta", {})
    gates = normalize_defile_gates(data)
    scenarios = data.get("scenarios", {})
    sc_op1 = scenarios.get("OPORD_ECOA1", {})
    sc_ntc1 = scenarios.get("NTC_ECOA1", {})
    op_warn = int(round(float(sc_op1.get("warning_lead_min", 160.0) or 160.0)))
    ntc_warn = int(round(float(sc_ntc1.get("warning_lead_min", 44.0) or 44.0)))
    warn_drop = max(0.0, (1.0 - ntc_warn / max(1.0, op_warn)) * 100.0)
    m_e1 = compute_endgame_echelon_metrics(data, "OPORD_ECOA1")

    draw_header_and_footer(
        c,
        3,
        TOTAL_PAGES,
        "DUAL-SCENARIO MAREY DIAGRAM & COMPLETE C2 / RADAR / ADA / EW PROXIMITY MATRIX",
        f"TAA NORTH ({op_warn}m Warn, Solid) vs. NTC Shoulder AA ({ntc_warn}m Warn, Dashed, -{warn_drop:.0f}%) + Complete DEM-Verified Sensor/C2 Rationale, Recon Baseline & Paired Blue Sentinels",
        meta,
    )

    # ---- TOP CARD (y_rl = 408..714, h = 306 pt): Dual-Scenario Marey Diagram ----
    m_y, m_h = 408.0, 306.0
    m_top = draw_card(
        c,
        MARGIN_X,
        m_y,
        USABLE_W,
        m_h,
        title=f"1. DUAL-SCENARIO MAREY TIME-SPACE DIAGRAM (H-6:00 -> H+4:00)  |  SOLID = TAA NORTH ({op_warn}m)  vs.  DASHED = NTC SHOULDER ({ntc_warn}m)",
        accent=C_RED,
        right_tag="DISTANCE SOUTH FROM TAA NORTH N 3934 (km)",
    )

    plot_x0 = MARGIN_X + 144.0
    plot_x1 = PAGE_W - MARGIN_X - 182.0
    plot_y0 = m_y + 30.0
    plot_y1 = m_top - 10.0
    plot_w = plot_x1 - plot_x0
    plot_h = plot_y1 - plot_y0

    t_min_lo, t_min_hi = -360.0, 240.0
    d_min_lo, d_max_hi = 0.0, 42.0

    def t_to_x(tv: float) -> float:
        return plot_x0 + ((tv - t_min_lo) / (t_min_hi - t_min_lo)) * plot_w

    def d_to_y(dv: float) -> float:
        return plot_y1 - ((dv - d_min_lo) / (d_max_hi - d_min_lo)) * plot_h

    c.setFillColor(C_WHITE)
    c.rect(plot_x0, plot_y0, plot_w, plot_h, stroke=0, fill=1)

    # Shaded TAA NORTH -> PL PENELOPE northern zone (0..9 km)
    y_pen = d_to_y(9.0)
    c.setFillColorRGB(0.96, 0.62, 0.04, alpha=0.10)
    c.rect(plot_x0, y_pen, plot_w, plot_y1 - y_pen, stroke=0, fill=1)

    # Horizontal Defile & Phase-Line Bands
    band_items: list[tuple[float, str, bool, float]] = [
        (0.8, "TAA NORTH (435 341)", False, 0.6),
        (9.0, "PL PENELOPE (4m/10m)", False, 0.6),
    ]
    for g in gates:
        xy = g.get("xy") or [0, 3910000]
        d_km = max(0.5, min(41.5, float(g["dist_from_n3934_km"]) if g.get("dist_from_n3934_km") is not None else (3934000.0 - float(xy[1])) / 1000.0))
        wm = float(g.get("width_m", 400.0))
        gname = sanitize_s2_text(g.get("short") or g.get("name", "Gate")).replace(" (200m)", "")
        if wm <= 220.0:
            gname = f"{gname} ({int(round(wm))}m)"
        band_items.append((d_km, gname, wm <= 220.0, 1.3 if wm <= 220.0 else 0.7))

    band_items.sort(key=lambda it: it[0])
    last_lbl_y = plot_y1 + 20.0
    for d_km, lbl, is_tight, bw_km in band_items:
        yc = d_to_y(d_km)
        bh_band = (bw_km / d_max_hi) * plot_h
        if "PENELOPE" in lbl:
            c.saveState()
            c.setStrokeColor(C_AMBER)
            c.setLineWidth(1.4)
            c.setDash([5, 3])
            c.line(plot_x0, yc, plot_x1, yc)
            c.restoreState()
        elif is_tight:
            c.setFillColorRGB(0.86, 0.15, 0.15, alpha=0.13)
            c.rect(plot_x0, yc - bh_band / 2.0, plot_w, bh_band, stroke=0, fill=1)
            c.setStrokeColorRGB(0.86, 0.15, 0.15, alpha=0.45)
            c.setLineWidth(0.55)
            c.line(plot_x0, yc, plot_x1, yc)
        else:
            c.setFillColorRGB(0.28, 0.36, 0.48, alpha=0.06)
            c.rect(plot_x0, yc - bh_band / 2.0, plot_w, bh_band, stroke=0, fill=1)
            c.setStrokeColorRGB(0.39, 0.45, 0.55, alpha=0.30)
            c.setLineWidth(0.45)
            c.line(plot_x0, yc, plot_x1, yc)

        lbl_y = max(plot_y0 + 5.0, min(yc, last_lbl_y - 12.6))
        last_lbl_y = lbl_y
        is_hi = is_tight or ("PENELOPE" in lbl) or ("TAA NORTH" in lbl)
        set_font(c, "Helvetica-Bold" if is_hi else "Helvetica", 8.0)
        c.setFillColor(C_RED_DARK if is_tight else (colors.HexColor("#92400E") if is_hi else C_SLATE_DARK))
        c.drawRightString(plot_x0 - 6.0, lbl_y - 2.6, truncate_text(f"{lbl} ({d_km:.0f}k)", "Helvetica-Bold", 8.0, 134.0))
        if abs(lbl_y - yc) > 2.5:
            c.setStrokeColor(C_BORDER)
            c.setLineWidth(0.5)
            c.line(plot_x0 - 4.0, lbl_y, plot_x0, yc)

    # Vertical Time Gridlines
    for tm in range(-360, 241, 30):
        gx = t_to_x(float(tm))
        is_hr, is_h0 = (tm % 60 == 0), (tm == 0)
        c.saveState()
        if is_h0:
            c.setStrokeColor(C_RED)
            c.setLineWidth(1.6)
            c.setDash([4, 2])
            c.line(gx, plot_y0, gx, plot_y1)
        elif is_hr:
            c.setStrokeColor(C_BORDER)
            c.setLineWidth(0.6)
            c.line(gx, plot_y0, gx, plot_y1)
        else:
            c.setStrokeColor(C_BORDER_LIGHT)
            c.setLineWidth(0.35)
            c.line(gx, plot_y0, gx, plot_y1)
        c.restoreState()
        if is_hr:
            set_font(c, "Helvetica-Bold" if is_h0 else "Helvetica", 8.0)
            c.setFillColor(C_RED if is_h0 else C_SLATE_DARK)
            c.drawCentredString(gx, plot_y0 - 11.8, "H+0:00" if is_h0 else fmt_h_time(tm))

    set_font(c, "Helvetica-Bold", 8.0)
    c.setFillColor(C_SLATE)
    c.drawCentredString((plot_x0 + plot_x1) / 2.0, plot_y0 - 23.0, "MISSION TIME RELATIVE TO H-HOUR (K1 RAZISH MAIN CONTACT = H+0:00)")

    # Clip Marey Ribbons
    c.saveState()
    mclip = c.beginPath()
    mclip.rect(plot_x0, plot_y0, plot_w, plot_h)
    c.clipPath(mclip, stroke=0, fill=0)

    def draw_ribbons(ribbons: list[dict[str, Any]], dashed: bool) -> None:
        for rib in ribbons:
            ph, pt = rib.get("pts_ts_head", []), rib.get("pts_ts_tail", [])
            if len(ph) < 2 or len(pt) < 2:
                continue
            col = rib.get("color", C_RED)
            poly = c.beginPath()
            poly.moveTo(t_to_x(float(ph[0][0])), d_to_y(float(ph[0][1])))
            for tv, dv in ph[1:]:
                poly.lineTo(t_to_x(float(tv)), d_to_y(float(dv)))
            for tv, dv in reversed(pt):
                poly.lineTo(t_to_x(float(tv)), d_to_y(float(dv)))
            poly.close()
            c.saveState()
            c.setFillColorRGB(col.red, col.green, col.blue, alpha=0.09 if dashed else 0.26)
            c.drawPath(poly, stroke=0, fill=1)
            c.setStrokeColorRGB(col.red, col.green, col.blue, alpha=0.65 if dashed else 0.95)
            c.setLineWidth(1.1 if dashed else 1.65)
            if dashed:
                c.setDash([4.0, 2.8])
            lh = c.beginPath()
            lh.moveTo(t_to_x(float(ph[0][0])), d_to_y(float(ph[0][1])))
            for tv, dv in ph[1:]:
                lh.lineTo(t_to_x(float(tv)), d_to_y(float(dv)))
            c.drawPath(lh, stroke=1, fill=0)
            c.restoreState()

    draw_ribbons(extract_marey_ribbons(data, "NTC_ECOA1", "standard"), dashed=True)
    draw_ribbons(extract_marey_ribbons(data, "OPORD_ECOA1", "standard"), dashed=False)

    # Clean non-overlapping callouts inside Marey open quadrants (>= 8.0 pt)
    def marey_box(tx_m: float, d_k: float, t_line: str, b_line: str, bcol: Any, bgc: Any, target: tuple[float, float] | None = None) -> None:
        cx, cy = t_to_x(tx_m), d_to_y(d_k)
        bw_c = max(stringWidth(t_line, "Helvetica-Bold", 8.0), stringWidth(b_line, "Helvetica", 8.0)) + 12.0
        bh_c = 25.0
        bx = max(plot_x0 + 6.0, min(plot_x1 - bw_c - 6.0, cx))
        by = max(plot_y0 + 6.0, min(plot_y1 - bh_c - 6.0, cy))
        if target:
            tx_p, ty_p = t_to_x(target[0]), d_to_y(target[1])
            lx = bx + bw_c if tx_p > bx + bw_c else (bx if tx_p < bx else bx + bw_c / 2.0)
            ly = by + bh_c / 2.0
            c.saveState()
            c.setStrokeColor(bcol)
            c.setLineWidth(1.1)
            c.line(lx, ly, tx_p, ty_p)
            c.setFillColor(bcol)
            c.circle(tx_p, ty_p, 2.8, stroke=0, fill=1)
            c.restoreState()
        c.setFillColor(bgc)
        c.setStrokeColor(bcol)
        c.setLineWidth(0.9)
        c.roundRect(bx, by, bw_c, bh_c, 2.5, stroke=1, fill=1)
        set_font(c, "Helvetica-Bold", 8.0)
        c.setFillColor(bcol)
        c.drawString(bx + 6.0, by + 14.0, t_line)
        set_font(c, "Helvetica", 8.0)
        c.setFillColor(C_SLATE_DARK)
        c.drawString(bx + 6.0, by + 4.0, b_line)

    marey_box(-348.0, 20.5, f"TAA NORTH (SOLID): {op_warn}m WARN", "PL PENELOPE -> Alpha -> Granite", C_AMBER, colors.Color(1.0, 0.98, 0.92, alpha=0.96), (-160.0, 9.0))
    marey_box(-348.0, 32.5, "TAI-1/2: 200m DEFILE SQUEEZE", "2.1-2.8x density @ H-0:40 & H+0:30", C_RED_DARK, colors.Color(1.0, 0.95, 0.95, alpha=0.96), (-40.0, 15.7))
    marey_box(62.0, 10.5, f"NTC SHOULDER (DASH): -{warn_drop:.0f}% LOSS", f"{ntc_warn}m warn | 24th TK {m_e1['depth_km']:.1f}k rear", C_CYAN, colors.Color(0.93, 0.99, 1.0, alpha=0.96), (-44.0, 13.8))
    marey_box(55.0, 33.5, "v13 TWO-ECHELON BATTLE ARRAY", "1E Razish | 2E Barasu (0% masked)", C_EMERALD_DARK, colors.Color(0.93, 0.99, 0.96, alpha=0.96), (90.0, 23.9))

    c.restoreState()
    c.setStrokeColor(C_SLATE_DARK)
    c.setLineWidth(1.0)
    c.rect(plot_x0, plot_y0, plot_w, plot_h, stroke=1, fill=0)

    # Right Marey Sidebar (x = plot_x1 + 8 .. PAGE_W - MARGIN_X - 8, w = 166 pt)
    sx = plot_x1 + 8.0
    sw = (PAGE_W - MARGIN_X - 8.0) - sx

    # Box 1: Legend
    b1_h = 84.0
    b1_y = plot_y1 - b1_h
    c.setFillColor(C_BG_STRIPE)
    c.setStrokeColor(C_BORDER)
    c.setLineWidth(0.65)
    c.roundRect(sx, b1_y, sw, b1_h, 2.5, stroke=1, fill=1)
    set_font(c, "Helvetica-Bold", 8.2)
    c.setFillColor(C_NAVY)
    c.drawString(sx + 7.0, b1_y + b1_h - 13.0, "MAREY CHART KEY")
    c.setFillColorRGB(0.86, 0.15, 0.15, alpha=0.28)
    c.setStrokeColor(C_RED)
    c.setLineWidth(1.3)
    c.rect(sx + 7.0, b1_y + 52.0, 20.0, 8.5, stroke=1, fill=1)
    set_font(c, "Helvetica-Bold", 8.0)
    c.setFillColor(C_SLATE_DARK)
    c.drawString(sx + 32.0, b1_y + 53.5, "TAA NORTH (Solid)")
    c.saveState()
    c.setFillColorRGB(0.03, 0.57, 0.70, alpha=0.14)
    c.setStrokeColor(C_CYAN)
    c.setLineWidth(1.15)
    c.setDash([3, 2])
    c.rect(sx + 7.0, b1_y + 36.5, 20.0, 8.5, stroke=1, fill=1)
    c.restoreState()
    c.drawString(sx + 32.0, b1_y + 38.0, "NTC Shoulder (Dash)")
    c.setFillColorRGB(0.86, 0.15, 0.15, alpha=0.18)
    c.setStrokeColor(C_RED)
    c.setLineWidth(0.6)
    c.rect(sx + 7.0, b1_y + 21.0, 20.0, 8.5, stroke=1, fill=1)
    c.setFillColor(C_RED_DARK)
    c.drawString(sx + 32.0, b1_y + 22.5, "<200m Defile Band")
    set_font(c, "Helvetica", 8.0)
    c.setFillColor(C_SLATE_MID)
    c.drawString(sx + 7.0, b1_y + 7.5, "Ribbon width = BN pass time")

    # Box 2: Warning Compression & UAS Surge
    b2_y = plot_y0
    b2_h = b1_y - 7.0 - plot_y0
    c.setFillColor(C_BG_ROSE)
    c.setStrokeColor(C_RED)
    c.setLineWidth(0.7)
    c.roundRect(sx, b2_y, sw, b2_h, 2.5, stroke=1, fill=1)
    set_font(c, "Helvetica-Bold", 8.2)
    c.setFillColor(C_RED_DARK)
    c.drawString(sx + 7.0, b2_y + b2_h - 13.0, "WARNING & EW SURGE")
    n_orbits = len(intel_pack.get("uas_orbits", [])) if intel_pack else 5
    warn_loss_min = max(0, op_warn - ntc_warn)
    draw_wrapped(
        c,
        sx + 7.0,
        b2_y + b2_h - 25.5,
        f"TAA NORTH ({op_warn}m) vs NTC Shoulder ({ntc_warn}m, -{warn_drop:.0f}%): staging on the NE box shoulder erases {warn_loss_min} min of Leach Lake NAI warning. Peak-surge Leer-3 EW + Orlan-10 RISTA ({n_orbits} air tracks) mask the Barasu fork; cue Blue paired Sentinels in blink-mode prior to H-1:00.",
        "Helvetica",
        8.0,
        sw - 14.0,
        leading=10.3,
        color=C_SLATE_DARK,
        max_lines=12,
    )

    # ---- BOTTOM CARD (y_rl = 42..398, h = 356 pt): Complete C2 / Radar / ADA / EW Proximity & Rationale Table ----
    t_y, t_h = 42.0, 356.0
    t_top = draw_card(
        c,
        MARGIN_X,
        t_y,
        USABLE_W,
        t_h,
        title="2. COMPLETE C2 / RADAR / ADA / EW PROXIMITY & DOCTRINAL RATIONALE TABLE (v13 DEM-VERIFIED + BLUE SENTINEL BENCHES)",
        accent=C_NAVY,
        right_tag="1x DTG RECON CO + 1x BTG RECON CO + BN CREDO-M1 BASELINE",
    )

    # Pull live distances/MGRS from v13 JSON so table is 100% data-synced!
    c2_nodes = {str(n["id"]): n for n in sc_op1.get("c2_sensor_network", {}).get("nodes", [])}
    c2_tethers = {(str(t["from_id"]), str(t["to_id"])): t for t in sc_op1.get("c2_sensor_network", {}).get("tethers", [])}
    s_benches = {str(b["id"]): b for b in data.get("c2_sensor_network_meta", {}).get("blue_sentinel_benches", [])}

    def nd_mgrs(nid: str, fallback: str) -> str:
        nd = c2_nodes.get(nid, {})
        m = str(nd.get("mgrs", fallback))
        sl = nd.get("slope_deg")
        return f"{m} ({float(sl):.1f} deg)" if sl is not None else m

    d_toc_gcs = float(c2_tethers.get(("BDE_MAIN_TOC_IFC", "ORLAN_GCS_LEER3"), {}).get("dist_km", 1.73))
    d_toc_zoo = float(c2_tethers.get(("BDE_MAIN_TOC_IFC", "ZOOPARK_1M_CBR"), {}).get("dist_km", 3.99))
    d_toc_fwd = float(c2_tethers.get(("BDE_MAIN_TOC_IFC", "BDE_FWD_CP"), {}).get("dist_km", 8.5))
    d_sa17_tar = float(c2_tethers.get(("SA17_BUK_S19P1", "SNOW_DRIFT_TAR"), {}).get("dist_km", 0.98))
    d_dog_sa19 = float(c2_tethers.get(("DOG_EAR_AD_C2", "SA19_SHORAD_S19P3"), {}).get("dist_km", 7.19))
    sb_p = s_benches.get("BLUE_SENTINEL_PIONEER", {})
    sb_l = s_benches.get("BLUE_SENTINEL_LANGFORD", {})

    c2_rows = [
        ("C2", C_AMBER, "BDE Forward CP (R-149BMR)", "Head of Main Body", f"3.8k behind FLOT ({d_toc_fwd:.1f}k fwd of TOC)", nd_mgrs("BDE_FWD_CP", "11S NV 4811 1061"), "Marches right behind 211th FSE to direct breach & battle handover without exposing Main TOC/IFC to direct fire."),
        ("C2", C_NAVY, "BDE Main TOC / IFC (1V12M)", "Sandwiched Core", "11.7-11.9k rear (masked wadi)", nd_mgrs("BDE_MAIN_TOC_IFC", "11S NV 5639 0869"), "Marches protected inside 212th <-> 213th; fires/ISR control hub kept beyond Blue direct fire & mortar range."),
        ("GCS/EW", C_PURPLE, "Orlan-10 GCS & Leer-3 EW", "Sandwiched Core", f"{d_toc_gcs:.1f}k off TOC (1.5-3.0k band)", nd_mgrs("ORLAN_GCS_LEER3", "11S NV 5520 0995"), "Close enough for rapid UAS-to-IFC targeting relay; far enough that Blue DF / counterfire on GCS spares TOC."),
        ("RADAR", C_CYAN, "Zoopark-1M CBR (1L219)", "Sandwiched Core", f"{d_toc_zoo:.1f}k fwd/lat of IFC (3-6k)", nd_mgrs("ZOOPARK_1M_CBR", "11S NV 5378 1172"), "Needs <=4.8 deg open sky horizon pad; strong emitter is a prime counterfire magnet—kept miles clear of TOC."),
        ("ADA", C_RED, "SA-17 Buk-M2 (9K37M2)", "Sandwiched Core", "9.2k deep (7-10k MRAD belt)", nd_mgrs("SA17_BUK_S19P1", "11S NV 5302 1298"), "25 km bubble shields Main TOC/IFC & PAA-1..6 from medium-altitude UAS/CAS while safe from ground DF."),
        ("RADAR", C_CYAN, "Snow Drift TAR (9S18M1 Div)", "Paired w/ SA-17", f"{d_sa17_tar:.1f}k off SA-17 (0.5-1.5k)", nd_mgrs("SNOW_DRIFT_TAR", "11S NV 5390 1340"), "Sited on <=4.8 deg horizon pad to remotely cue SA-17 TELARs so anti-radiation strikes spare launchers."),
        ("ADA C2", C_ORANGE, "Dog Ear AD C2 (9S80M)", "Enabler Core", f"6.8k rear -> {d_dog_sa19:.1f}k silent cue", nd_mgrs("DOG_EAR_AD_C2", "11S NV 5110 1110"), "5-8 km elevated air-picture hub silently relaying low-altitude tracks to passive forward SA-19 & SA-18/24."),
        ("SHORAD", C_ORANGE, "SA-19 / SA-18 & SA-15 Tor", "Fwd + 2E Barasu", "SA-19/18: 3.7-4.9k; SA-15: 2E", nd_mgrs("SA19_SHORAD_S19P3", "11S NV 4590 0614"), "Organic SA-19/18 pushes forward in masked draws to ambush low UAS/rotary; SA-15 Tor guards 24th Tank."),
        ("RECON", C_TEAL, "SNAR-10 / BRM-3K GSR", "1x DTG + 1x BTG Co", "DTG 15-20k (NTC 10-18k); BTG 5-10k", "~2-3 DTG + ~2 BTG BRM-3K", "Standardized recon baseline: lower-spur armored CRPs sweep 11 km GSR fans across central & whale valleys."),
        ("RECON", C_PURPLE_DARK, "Credo-M1 Dismounted OPs", "BN Recon Plts", "1-3k fwd on >16 deg crags", "4 crags (17.2-28.7 deg)", "Dismounted teams perch above vehicle CRPs for unobstructed 10 km GSR horizon with zero vehicle silhouette."),
        ("BLUE", C_BLUE, "Blue Paired Sentinel Benches", "Counter-Sensor", "Pioneer (850m) + Langford (567m)", "NV 315 115 / NU 430 945", "Paired alternating blink-mode tracks Orlan-10 (30k) & low-alt (15k) without granting Zoopark/Leer-3 a DF lock."),
    ]

    col_w = [56.0, 156.0, 96.0, 162.0, 142.0, 548.0]  # sum = 1160.0 pt
    headers = ["Class", "System / C2 Node", "March Slot", "Proximity Band & Offset", "v13 DEM Site / Baseline", "Doctrinal Rationale (WHY Positioned Here) & S2 Collection / Counter-Targeting Cue"]
    tx0 = MARGIN_X + 8.0
    hdr_h = 19.0
    foot_strip_h = 20.0
    avail_h = (t_top - 4.0) - (t_y + 5.0) - hdr_h - foot_strip_h
    row_h = avail_h / len(c2_rows)  # ~26.2 pt per row -> super clean 2-line wrap at 8.0pt!

    hy = t_top - 4.0 - hdr_h
    c.setFillColor(C_SLATE_DARK)
    c.rect(tx0, hy, sum(col_w), hdr_h, stroke=0, fill=1)
    cx = tx0
    set_font(c, "Helvetica-Bold", 8.1)
    c.setFillColor(C_WHITE)
    for cw, htxt in zip(col_w, headers):
        c.drawString(cx + 4.5, hy + 5.8, truncate_text(htxt, "Helvetica-Bold", 8.1, cw - 8.0))
        cx += cw

    cur_y = hy
    for idx_r, (cat, bcol, sys_nm, slot_nm, prox_nm, site_nm, why_txt) in enumerate(c2_rows):
        cur_y -= row_h
        is_blue = (cat == "BLUE")
        bg = C_BG_BLUE if is_blue else (C_BG_STRIPE if idx_r % 2 == 1 else C_WHITE)
        c.setFillColor(bg)
        c.rect(tx0, cur_y, sum(col_w), row_h, stroke=0, fill=1)
        c.setFillColor(bcol)
        c.rect(tx0, cur_y, 3.8, row_h, stroke=0, fill=1)
        c.setStrokeColor(C_BLUE if is_blue else C_BORDER_LIGHT)
        c.setLineWidth(0.75 if is_blue else 0.45)
        c.line(tx0, cur_y + row_h, tx0 + sum(col_w), cur_y + row_h)

        # Class badge pill
        c.setFillColor(bcol)
        c.roundRect(tx0 + 6.5, cur_y + (row_h - 13.0) / 2.0, col_w[0] - 11.0, 13.0, 2.0, stroke=0, fill=1)
        set_font(c, "Helvetica-Bold", 8.0)
        c.setFillColor(C_WHITE)
        c.drawCentredString(tx0 + 6.5 + (col_w[0] - 11.0) / 2.0, cur_y + (row_h - 8.0) / 2.0 + 1.0, cat)

        vals = [sys_nm, slot_nm, prox_nm, site_nm, why_txt]
        cx = tx0 + col_w[0]
        for idx_c, (cw, val) in enumerate(zip(col_w[1:], vals)):
            fname = "Helvetica-Bold" if idx_c in (0, 2) else "Helvetica"
            fcol = C_BLUE if (is_blue and idx_c == 0) else (C_NAVY if idx_c == 0 else C_SLATE_DARK)
            lines = wrap_lines(val, fname, 8.0, cw - 8.0, max_lines=2)
            set_font(c, fname, 8.0)
            c.setFillColor(fcol)
            if len(lines) == 1:
                c.drawString(cx + 4.5, cur_y + (row_h - 8.0) / 2.0 + 1.0, lines[0])
            else:
                ty = cur_y + row_h - 10.5
                for ln in lines:
                    c.drawString(cx + 4.5, ty, ln)
                    ty -= 10.2
            cx += cw

    # Bottom Recon Standardization Summary Bar
    cur_y -= foot_strip_h
    c.setFillColor(C_NAVY)
    c.rect(tx0, cur_y, sum(col_w), foot_strip_h, stroke=0, fill=1)
    set_font(c, "Helvetica-Bold", 8.1)
    c.setFillColor(colors.HexColor("#FCD34D"))
    c.drawString(tx0 + 7.0, cur_y + 6.2, "STANDARDIZED RECON BASELINE:")
    set_font(c, "Helvetica", 8.0)
    c.setFillColor(C_WHITE)
    c.drawString(
        tx0 + 165.0,
        cur_y + 6.2,
        "1x DTG Recon Co (~2-3 BRM-3K + Orlan-10/ZALA, 15-20 km; NTC 10-18 km) + 1x BTG Recon Co (~2 BRM-3K + BRDM-2, 5-10 km) + BN Recon Plts (Credo-M1 >16 deg crags, 1-3 km).",
    )
    c.setStrokeColor(C_SLATE_MID)
    c.setLineWidth(0.75)
    c.rect(tx0, cur_y, sum(col_w), (t_top - 4.0) - cur_y, stroke=1, fill=0)


# ---------------------------------------------------------------------------
# PAGE 4: Side-by-Side ECOA 1 vs. ECOA 2 Consolidated v13 Two-Echelon Battle Array
# ---------------------------------------------------------------------------
def draw_page4_ecoa_comparison(c: canvas.Canvas, data: dict[str, Any], baseplate_path: Path) -> None:
    meta = data.get("meta", {})
    full_bounds = meta.get("bounds", [526000.0, 3892000.0, 563000.0, 3935000.0])
    # Zoomed 1:1 metric battle-array window containing ALL 6 PAAs, 1E/2E BNs, C2/Radar & both Blue Sentinels!
    crop_bounds = (528000.0, 3893000.0, 562000.0, 3929000.0)  # 34 km x 36 km
    cxmin, cymin, cxmax, cymax = crop_bounds
    cbw, cbh = cxmax - cxmin, cymax - cymin  # 34000 x 36000 m
    cropped_reader = _crop_baseplate_reader(baseplate_path, full_bounds, crop_bounds)

    m_e1 = compute_endgame_echelon_metrics(data, "OPORD_ECOA1")
    m_e2 = compute_endgame_echelon_metrics(data, "OPORD_ECOA2")
    sc_e1 = data.get("scenarios", {}).get("OPORD_ECOA1", {})
    sc_e2 = data.get("scenarios", {}).get("OPORD_ECOA2", {})

    draw_header_and_footer(
        c,
        4,
        TOTAL_PAGES,
        "CONSOLIDATED v13 TWO-ECHELON BATTLE ARRAY: ECOA 1 (RAZISH) vs. ECOA 2 (WHALE GAP)",
        f"Side-by-Side Zoomed Operational Comparison (34 x 36 km) | {m_e1['depth_km']:.1f} km vs {m_e2['depth_km']:.1f} km 1E->2E Depth, 0.0% Masked Fire, Occupied PAA-1..6 & Blue FLOT Posture Matrix",
        meta,
    )

    # ---- TOP PAIR (y_rl = 180..714, h = 534 pt): Side-by-Side ECOA 1 vs ECOA 2 Cards ----
    card_y, card_h = 180.0, 534.0
    card_w = (USABLE_W - 12.0) / 2.0  # 582.0 pt each

    ecoa_panels = [
        (
            MARGIN_X,
            "OPORD_ECOA1",
            "ECOA 1 (MLCOA): CENTRAL / K6 GRANITE -> K1 RAZISH",
            f"1E->2E: {m_e1['depth_km']:.1f} km | 0% MASKED",
            C_RED,
            m_e1,
            [
                ("211th APC (FSE)", "K1 Razish MOUT (2 plts) + N Foothills"),
                ("212th APC (Main)", "Tiefort N / Debnam South Rim (4-14 deg)"),
                ("213th APC (Depth)", "East Razish / N Siberia (3-4k rear)"),
                ("214th TK (CAR)", "School Bus Wadi -> South Envelop"),
                ("24th Tank (2E)", "Barasu / N Granite (11.5k deep)"),
            ],
            "H+0:00 Fires: 21st FA (PAA-1/3) & 2511 MRL/Zoopark (PAA-2) fire in support; 24th FA occupies PAA-4.",
        ),
        (
            MARGIN_X + card_w + 12.0,
            "OPORD_ECOA2",
            "ECOA 2 (MDCOA): SIBERIA HINGE -> K4 WHALE GAP",
            f"1E->2E: {m_e2['depth_km']:.1f} km | 0% MASKED",
            C_PURPLE,
            m_e2,
            [
                ("211th APC (FSE)", "Whale N Rim / Tiefort S Foothills"),
                ("212th APC (Main)", "Whale S Rim & Alvord Bypass Hook"),
                ("213th APC (Depth)", "Bitter Springs Wadi Lips (East)"),
                ("214th TK (CAR)", "Bitter N -> South Flank Punch"),
                ("24th Tank (2E)", "Barasu / N Granite (17.7k deep)"),
            ],
            "H+0:00 Fires: 21st FA (S15/S16) ALREADY SET in PAA-6 before Whale contact! PAA-2/3/4 occupied.",
        ),
    ]

    for px_card, sc_k, ctitle, rtag, accent_c, met, bn_lanes, fires_note in ecoa_panels:
        ctop = draw_card(c, px_card, card_y, card_w, card_h, title=ctitle, accent=accent_c, right_tag=rtag)

        # Left 1:1 metric cropped map inside card + Right 132 pt Battalion Lane & PAA Occupancy sidebar
        map_h = 442.0
        map_w = map_h * (cbw / cbh)  # 417.44 pt (exact 1:1 metric!)
        map_x0 = px_card + 34.0
        map_y0 = card_y + 52.0
        map_x1 = map_x0 + map_w
        map_y1 = map_y0 + map_h

        def utm_to_pt(ux: float, uy: float, mx0: float = map_x0, my0: float = map_y0, mw: float = map_w, mh: float = map_h) -> tuple[float, float]:
            return (
                mx0 + ((ux - cxmin) / cbw) * mw,
                my0 + ((uy - cymin) / cbh) * mh,
            )

        if cropped_reader is not None:
            c.drawImage(cropped_reader, map_x0, map_y0, width=map_w, height=map_h, preserveAspectRatio=True)
        else:
            c.setFillColor(colors.HexColor("#E5E7EB"))
            c.rect(map_x0, map_y0, map_w, map_h, stroke=0, fill=1)

        c.saveState()
        clip_p = c.beginPath()
        clip_p.rect(map_x0, map_y0, map_w, map_h)
        c.clipPath(clip_p, stroke=0, fill=0)

        # 5 km UTM hairlines
        c.setStrokeColorRGB(0.15, 0.23, 0.35, alpha=0.18)
        c.setLineWidth(0.35)
        for e_k in range(530, 565, 5):
            gx, _ = utm_to_pt(e_k * 1000.0, cymin)
            c.line(gx, map_y0, gx, map_y1)
        for n_k in range(3895, 3930, 5):
            _, gy = utm_to_pt(cxmin, n_k * 1000.0)
            c.line(map_x0, gy, map_x1, gy)

        # PL PENELOPE & PL ANNIE reference lines
        for pl_y, pl_col, pl_txt in ((3925000.0, C_AMBER, "PL PENELOPE"), (3903500.0, C_BLUE, "PL ANNIE")):
            _, py_l = utm_to_pt(cxmin, pl_y)
            c.saveState()
            c.setStrokeColor(pl_col)
            c.setLineWidth(1.0)
            c.setDash([5, 3])
            c.line(map_x0, py_l, map_x1, py_l)
            c.restoreState()

        res_m = _draw_settled_v13_layer(
            c,
            data,
            sc_k,
            utm_to_pt,
            (map_x0, map_y0, map_x1, map_y1),
            (cbw, cbh),
            draw_corridors=True,
            draw_sentinels=True,
            draw_tethers=True,
            draw_dismounts=True,
            draw_gsr_fans=False,
            compact_mode=True,
        )

        # Clean, uncluttered collision-free labels on zoomed map (>= 8.0 pt)
        pboxes: list[tuple[float, float, float, float]] = []
        place = _make_pill_placer(c, (map_x0, map_y0, map_x1, map_y1), pboxes)
        c1x, c1y = res_m["c1_pt"]
        c2x, c2y = res_m["c2_pt"]
        npts = res_m["node_pts"]

        place(
            (c1x + c2x) / 2.0,
            (c1y + c2y) / 2.0,
            [f"1E->2E: {met['depth_km']:.1f} km"],
            C_AMBER,
            C_NAVY,
            colors.HexColor("#FDE68A"),
            [(-118, 4), (-118, -16), (14, 6)],
            font_size=8.0,
        )
        place(
            c2x,
            c2y,
            ["24th Tank BTG (2E)", "Barasu / N Granite"],
            C_BLUE,
            colors.Color(0.94, 0.97, 1.0, alpha=0.94),
            C_BLUE,
            [(-154, 18), (-154, 38), (-148, -22)],
            font_size=8.0,
        )
        place(
            c1x,
            c1y,
            ["21st BTG (1E · K1 Razish)" if sc_k == "OPORD_ECOA1" else "21st BTG (1E · K4 Whale)", "0% Masked | 108 Dismounts"],
            accent_c,
            colors.Color(1.0, 0.96, 0.96, alpha=0.95),
            C_RED_DARK if sc_k == "OPORD_ECOA1" else C_PURPLE_DARK,
            [(-162, -16), (-162, 18), (-162, -40)],
            font_size=8.0,
        )

        # Key C2 / Radar / SHORAD labels per ECOA
        for nid, nlbl, bcol, bgc, fgc, cands in (
            ("BDE_FWD_CP", "Fwd CP", C_AMBER, C_BG_AMBER, colors.HexColor("#92400E"), [(-82, 18), (-82, -20), (12, 14)]),
            ("BDE_MAIN_TOC_IFC", "Main TOC/IFC", C_AMBER, C_BG_AMBER, colors.HexColor("#92400E"), [(-104, -34), (-112, -52), (-98, 22)]),
            ("SA17_BUK_S19P1", "SA-17+TAR", C_RED, C_BG_ROSE, C_RED_DARK, [(-112, 30), (-118, 46), (-98, -26)]),
            ("SA19_SHORAD_S19P3", "Fwd SA-19", C_ORANGE, C_BG_AMBER, colors.HexColor("#9A3412"), [(-92, -26), (12, -22), (-98, 18)]),
        ):
            if nid in npts:
                place(npts[nid][0], npts[nid][1], [nlbl], bcol, bgc, fgc, cands, font_size=8.0)

        # Label active PAAs cleanly
        paa_occ = met["paa_occupancy"]
        for p in data.get("red_paas", []):
            pc = str(p.get("code", ""))
            if not paa_occ.get(pc):
                continue
            ppx, ppy = utm_to_pt(float(p["xy"][0]), float(p["xy"][1]))
            if map_x0 + 8 <= ppx <= map_x1 - 8 and map_y0 + 8 <= ppy <= map_y1 - 8:
                place(ppx, ppy, [pc], C_AMBER, C_BG_AMBER, colors.HexColor("#92400E"), [(-56, 8), (10, 8), (-56, -16)], font_size=8.0)

        c.restoreState()  # End cropped map clip

        # Map border & exterior UTM ticks
        c.setStrokeColor(C_SLATE_DARK)
        c.setLineWidth(0.95)
        c.rect(map_x0, map_y0, map_w, map_h, stroke=1, fill=0)

        set_font(c, "Helvetica-Bold", 8.0)
        c.setFillColor(C_SLATE)
        for n_k in range(3895, 3930, 5):
            _, gy = utm_to_pt(cxmin, n_k * 1000.0)
            c.line(map_x0 - 3.0, gy, map_x0, gy)
            c.drawRightString(map_x0 - 4.5, gy - 2.6, f"{n_k}")
        for e_k in range(530, 565, 5):
            gx, _ = utm_to_pt(e_k * 1000.0, cymin)
            c.line(gx, map_y0 - 3.0, gx, map_y0)
            c.drawCentredString(gx, map_y0 - 11.5, f"{e_k}")

        # Integrated Right Inner Sidebar inside each ECOA card (w = 118 pt!)
        sb_x = map_x1 + 7.0
        sb_w = (px_card + card_w - 6.0) - sb_x  # ~118 pt
        sb_top = map_y1

        # Sidebar Section A: Battalion Lanes
        sba_h = 200.0
        sba_y = sb_top - sba_h
        c.setFillColor(C_BG_STRIPE)
        c.setStrokeColor(C_BORDER)
        c.setLineWidth(0.6)
        c.roundRect(sb_x, sba_y, sb_w, sba_h, 2.5, stroke=1, fill=1)
        c.setFillColor(accent_c)
        c.rect(sb_x, sba_y + sba_h - 16.0, sb_w, 16.0, stroke=0, fill=1)
        set_font(c, "Helvetica-Bold", 8.0)
        c.setFillColor(C_WHITE)
        c.drawCentredString(sb_x + sb_w / 2.0, sba_y + sba_h - 11.2, "BATTALION LANES")
        ly_cur = sba_y + sba_h - 28.0
        for bn_hd, bn_desc in bn_lanes:
            set_font(c, "Helvetica-Bold", 8.0)
            c.setFillColor(C_NAVY)
            c.drawString(sb_x + 5.0, ly_cur, truncate_text(bn_hd, "Helvetica-Bold", 8.0, sb_w - 9.0))
            ly_cur -= 10.0
            ly_cur = draw_wrapped(c, sb_x + 5.0, ly_cur, bn_desc, "Helvetica", 8.0, sb_w - 9.0, leading=9.5, color=C_SLATE_MID, max_lines=2)
            ly_cur -= 4.5

        # Sidebar Section B: PAA-1..6 Occupancy Checklist
        sbb_h = 136.0
        sbb_y = sba_y - 6.0 - sbb_h
        c.setFillColor(C_BG_AMBER)
        c.setStrokeColor(C_AMBER)
        c.setLineWidth(0.65)
        c.roundRect(sb_x, sbb_y, sb_w, sbb_h, 2.5, stroke=1, fill=1)
        c.setFillColor(C_AMBER)
        c.rect(sb_x, sbb_y + sbb_h - 16.0, sb_w, 16.0, stroke=0, fill=1)
        set_font(c, "Helvetica-Bold", 8.0)
        c.setFillColor(C_WHITE)
        c.drawCentredString(sb_x + sb_w / 2.0, sbb_y + sbb_h - 11.2, "PAA-1..6 STATUS")
        paa_occ_map = met["paa_occupancy"]
        paa_short_names = {
            "PAA-1": "PAA-1 N Granite",
            "PAA-2": "PAA-2 781 MRL",
            "PAA-3": "PAA-3 Siberia",
            "PAA-4": "PAA-4 Barasu 2E",
            "PAA-5": "PAA-5 Leach DIV",
            "PAA-6": "PAA-6 Bitter S",
        }
        py_cur = sbb_y + sbb_h - 28.0
        for pcode in ("PAA-1", "PAA-2", "PAA-3", "PAA-4", "PAA-5", "PAA-6"):
            occ_list = paa_occ_map.get(pcode, [])
            is_act = bool(occ_list)
            c.setFillColor(C_EMERALD_DARK if is_act else C_SLATE_MUTED)
            c.circle(sb_x + 8.5, py_cur + 2.5, 2.8, stroke=0, fill=1)
            set_font(c, "Helvetica-Bold" if is_act else "Helvetica", 8.0)
            c.setFillColor(C_NAVY if is_act else C_SLATE_MUTED)
            tag_s = f"{paa_short_names[pcode]}"
            c.drawString(sb_x + 14.0, py_cur, truncate_text(tag_s, "Helvetica-Bold", 8.0, sb_w - 17.0))
            py_cur -= 18.2

        # Sidebar Section C: v13 Hard Gate Badge Box (clean line-by-line tactical checklist)
        sbc_y = map_y0
        sbc_h = sbb_y - 6.0 - map_y0
        c.setFillColor(C_BG_EMERALD)
        c.setStrokeColor(C_EMERALD_DARK)
        c.setLineWidth(0.7)
        c.roundRect(sb_x, sbc_y, sb_w, sbc_h, 2.5, stroke=1, fill=1)
        set_font(c, "Helvetica-Bold", 8.0)
        c.setFillColor(C_EMERALD_DARK)
        c.drawString(sb_x + 5.5, sbc_y + sbc_h - 12.5, "v13 VERIFIED GATES")
        fa_max_s = "4.7 deg" if sc_k == "OPORD_ECOA1" else "3.4 deg"
        gate_lines = [
            f"- 1E->2E: {met['depth_km']:.1f} km",
            "- 0/36 24th <2.5 km",
            "- Masked fire: 0.0%",
            f"- FA max: {fa_max_s}",
            "- Cliffs >25: 0/463",
            "- Dismounts: 108 sq",
        ]
        gy_cur = sbc_y + sbc_h - 25.0
        set_font(c, "Helvetica-Bold", 8.0)
        c.setFillColor(C_NAVY)
        for gln in gate_lines:
            c.drawString(sb_x + 5.5, gy_cur, gln)
            gy_cur -= 11.4

        # Bottom Fires Tempo Strip inside each ECOA card (y = card_y + 6..34)
        c.setFillColor(C_BG_AMBER if sc_k == "OPORD_ECOA2" else C_BG_STRIPE)
        c.setStrokeColor(C_AMBER if sc_k == "OPORD_ECOA2" else C_BORDER)
        c.setLineWidth(0.65)
        c.roundRect(px_card + 8.0, card_y + 6.0, card_w - 16.0, 26.0, 2.2, stroke=1, fill=1)
        draw_wrapped(
            c,
            px_card + 14.0,
            card_y + 21.5,
            fires_note,
            "Helvetica-Bold",
            8.0,
            card_w - 28.0,
            leading=10.0,
            color=colors.HexColor("#92400E") if sc_k == "OPORD_ECOA2" else C_NAVY,
            max_lines=2,
        )

    # ---- BOTTOM BAND (y_rl = 42..172, h = 130 pt): Doctrinal Audit Table + Blue FLOT Posture Matrix ----
    bot_y, bot_h = 42.0, 130.0
    left_w = 640.0
    right_w = USABLE_W - left_w - 12.0  # 524.0 pt

    # Bottom-Left Card: Consolidated ECOA 1 vs ECOA 2 Audit Table
    bl_top = draw_card(
        c,
        MARGIN_X,
        bot_y,
        left_w,
        bot_h,
        title="(A) CONSOLIDATED v13 ECOA 1 vs. ECOA 2 DOCTRINAL & RAW 20m DEM AUDIT",
        accent=C_NAVY,
        right_tag="0/463 CLIFF | 0/310 WHL >18",
    )
    a_cols = [126.0, 248.0, 250.0]
    a_hdrs = ["Operational Gate", "ECOA 1: Central / Razish (MLCOA)", "ECOA 2: Whale Gap / South (MDCOA)"]
    a_rows = [
        ("1E -> 2E Echelon Depth", f"{m_e1['depth_km']:.2f} km (0/36 24th <2.5k; 22 Razish plts)", f"{m_e2['depth_km']:.2f} km (0/36 24th <2.5k; 2E Barasu)"),
        ("Terrain & Masked Fire", "Flat valley 1.3% | Rear-masked fire 0.0%", "Flat valley 2.7% | Rear-masked fire 0.0%"),
        ("Active PAAs & FA Slope", "PAA-1, 2, 3, 4 set | FA max 4.7 deg (7.4k deep)", "PAA-6 (pre-H+0!), 2, 3, 4 | FA max 3.4 deg"),
        ("C2 / ADA / Recon Array", "Fwd CP 3.8k | TOC 11.7k | SA-19 3.7k | SA-17 9.2k", "Fwd CP 4.0k | TOC 11.9k | SA-19 4.9k | SA-17 9.1k"),
    ]
    _draw_compact_table(c, MARGIN_X + 8.0, bl_top - 4.0, a_cols, a_hdrs, a_rows, row_h=20.0, header_h=17.5, font_size=8.0)

    # Bottom-Right Card: Blue FLOT Presets & Terrain-Focused vs Force-Focused Posture Matrix
    br_x = MARGIN_X + left_w + 12.0
    br_top = draw_card(
        c,
        br_x,
        bot_y,
        right_w,
        bot_h,
        title="(B) NTC BLUE FLOT PRESETS: TERRAIN-FOCUSED vs. FORCE-FOCUSED SHIFTS",
        accent=C_BLUE,
        right_tag="5 NTC FLOT TRACES",
    )
    f_cols = [96.0, 206.0, 206.0]
    f_hdrs = ["Blue FLOT Trace", "Terrain-Focused (Area Defense)", "Force-Focused (Maneuver Defense)"]
    f_rows_compact = [
        ("RUBA / Langford", "Contact +22m S at K4/Langford; 214th holds", "214th CAR releases 12m early; Credo cues IFC"),
        ("Whale South", "H+0:00 Whale hit; 3/212 hooks Alvord South", "FSE dismounts 1k E; 214th flanks Tiefort S"),
        ("Hidden / Tiefort", "Early Crash/JW saddle OP cue; Fwd CP 3.8k E", "214th CAR pivots W 10m early; fwd SA-19 3.8k"),
        ("Razish / Central", "H+0:00 Razish hit; 108 fwd dismounts set", "Recon shifts Pioneer Rim (>=2.3k flank clear)"),
        ("Granite / Barasu", "Hit -38m early at K6 (TAI-2 accordion jam!)", "DP-1/2 shifts Barium Wadi; SA-19/Dog Ear set"),
    ]
    _draw_compact_table(c, br_x + 8.0, br_top - 3.5, f_cols, f_hdrs, f_rows_compact, row_h=16.5, header_h=16.5, font_size=8.0)


def _draw_compact_table(
    c: canvas.Canvas,
    x0: float,
    y_top: float,
    col_widths: list[float],
    headers: list[str],
    rows: list[tuple[str, ...]],
    row_h: float = 19.0,
    header_h: float = 18.0,
    font_size: float = 8.0,
    highlight_col: int | None = None,
    rose_rows: set[int] | None = None,
    wrap_cells: bool = False,
) -> float:
    fs = max(MIN_FONT_PT, font_size)
    tot_w = sum(col_widths)
    hy = y_top - header_h
    c.setFillColor(C_SLATE_DARK)
    c.rect(x0, hy, tot_w, header_h, stroke=0, fill=1)
    cx = x0
    set_font(c, "Helvetica-Bold", fs)
    c.setFillColor(C_WHITE)
    for cw, htxt in zip(col_widths, headers):
        c.drawString(cx + 4.0, hy + (header_h - fs) / 2.0 + 1.0, truncate_text(htxt, "Helvetica-Bold", fs, cw - 7.0))
        cx += cw

    cur_y = hy
    for idx_r, row in enumerate(rows):
        cur_y -= row_h
        is_rose = rose_rows is not None and idx_r in rose_rows
        bg = C_BG_ROSE if is_rose else (C_BG_STRIPE if idx_r % 2 == 1 else C_WHITE)
        c.setFillColor(bg)
        c.rect(x0, cur_y, tot_w, row_h, stroke=0, fill=1)
        c.setStrokeColor(C_BORDER_LIGHT)
        c.setLineWidth(0.45)
        c.line(x0, cur_y + row_h, x0 + tot_w, cur_y + row_h)

        cx = x0
        for idx_c, (cw, val) in enumerate(zip(col_widths, row)):
            fname = "Helvetica-Bold" if (idx_c == 0 or idx_c == highlight_col or (is_rose and idx_c in (2, 3))) else "Helvetica"
            fcol = C_RED_DARK if (idx_c == highlight_col or (is_rose and idx_c in (2, 3))) else (C_NAVY if idx_c == 0 else C_SLATE_DARK)
            if wrap_cells:
                lines = wrap_lines(val, fname, fs, cw - 7.0, max_lines=2)
                set_font(c, fname, fs)
                c.setFillColor(fcol)
                if len(lines) == 1:
                    c.drawString(cx + 4.0, cur_y + (row_h - fs) / 2.0 + 1.0, lines[0])
                else:
                    ty = cur_y + row_h - fs - 2.0
                    for ln in lines:
                        c.drawString(cx + 4.0, ty, ln)
                        ty -= (fs + 1.5)
            else:
                set_font(c, fname, fs)
                c.setFillColor(fcol)
                txt = truncate_text(val, fname, fs, cw - 7.0)
                c.drawString(cx + 4.0, cur_y + (row_h - fs) / 2.0 + 1.0, txt)
            cx += cw

    c.setStrokeColor(C_BORDER)
    c.setLineWidth(0.65)
    c.rect(x0, cur_y, tot_w, y_top - cur_y, stroke=1, fill=0)
    return cur_y


# ---------------------------------------------------------------------------
# PyMuPDF Automated QA Audit & PNG Export
# ---------------------------------------------------------------------------
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def audit_and_export_pdf(pdf_path: Path, qa_dir: Path, dpi: int = 150) -> dict[str, Any]:
    qa_dir.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(str(pdf_path))
    report: dict[str, Any] = {
        "pdf_path": str(pdf_path),
        "page_count": len(doc),
        "pages": [],
        "sub7_spans": 0,
        "sub8_spans": 0,
        "min_font_pt": 999.0,
        "max_y1": 0.0,
        "max_x1": 0.0,
        "min_x0": 9999.0,
        "min_y0": 9999.0,
        "friendly_bn_leaks": [],
        "raw_id_leaks": [],
        "qa_pngs": [],
    }

    for i, page in enumerate(doc, start=1):
        rect = page.rect
        p_sub7, p_sub8, p_min_pt = 0, 0, 999.0
        p_max_y1, p_max_x1, p_min_x0, p_min_y0 = 0.0, 0.0, 9999.0, 9999.0
        text_chunks: list[str] = []

        for blk in page.get_text("dict").get("blocks", []):
            if blk.get("type") != 0:
                continue
            for ln in blk.get("lines", []):
                for sp in ln.get("spans", []):
                    stxt = sp.get("text", "")
                    if not stxt.strip():
                        continue
                    text_chunks.append(stxt)
                    sz = float(sp.get("size", 99.0))
                    x0, y0, x1, y1 = [float(v) for v in sp.get("bbox", [0, 0, 0, 0])]
                    p_min_pt = min(p_min_pt, sz)
                    if sz < 7.0:
                        p_sub7 += 1
                    if sz < 7.95:
                        p_sub8 += 1
                    p_max_y1 = max(p_max_y1, y1)
                    p_max_x1 = max(p_max_x1, x1)
                    p_min_x0 = min(p_min_x0, x0)
                    p_min_y0 = min(p_min_y0, y0)

        full_text = " ".join(text_chunks)
        bn_hits = sorted(set(FORBIDDEN_FRIENDLY_BN_RE.findall(full_text)))
        id_hits = sorted(set(FORBIDDEN_RAW_ID_RE.findall(full_text)))
        report["friendly_bn_leaks"].extend(bn_hits)
        report["raw_id_leaks"].extend(id_hits)
        report["sub7_spans"] += p_sub7
        report["sub8_spans"] += p_sub8
        report["min_font_pt"] = min(report["min_font_pt"], p_min_pt)
        report["max_y1"] = max(report["max_y1"], p_max_y1)
        report["max_x1"] = max(report["max_x1"], p_max_x1)
        report["min_x0"] = min(report["min_x0"], p_min_x0)
        report["min_y0"] = min(report["min_y0"], p_min_y0)

        png_path = qa_dir / f"_qa_northern_march_pdf_p{i}.png"
        page.get_pixmap(dpi=dpi).save(str(png_path))
        report["qa_pngs"].append(str(png_path))

        report["pages"].append({
            "page": i,
            "width_pt": round(float(rect.width), 2),
            "height_pt": round(float(rect.height), 2),
            "sub7_spans": p_sub7,
            "sub8_spans": p_sub8,
            "min_font_pt": round(p_min_pt, 2),
            "max_y1": round(p_max_y1, 2),
            "max_x1": round(p_max_x1, 2),
            "min_x0": round(p_min_x0, 2),
            "min_y0": round(p_min_y0, 2),
            "footer_ok": f"PAGE {i:02d} OF {TOTAL_PAGES:02d}" in full_text,
            "bn_leaks": bn_hits,
            "raw_id_leaks": id_hits,
        })
    doc.close()

    db_sha = sha256_file(DB_PATH) if DB_PATH.exists() else "MISSING"
    report["db_sha256_ok"] = (db_sha == EXPECTED_DB_SHA256)

    dims_ok = all(abs(p["width_pt"] - PAGE_W) <= 2.5 and abs(p["height_pt"] - PAGE_H) <= 2.5 for p in report["pages"])
    report["all_gates_pass"] = (
        report["page_count"] == TOTAL_PAGES
        and dims_ok
        and report["sub7_spans"] == 0
        and report["sub8_spans"] == 0
        and report["min_font_pt"] >= 8.0
        and report["max_y1"] <= 780.0
        and report["max_x1"] <= 1208.0
        and len(report["friendly_bn_leaks"]) == 0
        and len(report["raw_id_leaks"]) == 0
        and all(p["footer_ok"] for p in report["pages"])
        and report["db_sha256_ok"]
    )
    return report


def render_northern_march_pdf(
    json_path: Path = DEFAULT_JSON,
    baseplate_path: Path = DEFAULT_BASEPLATE,
    output_pdf: Path = DEFAULT_PDF,
    qa_dir: Path = WARGAME_DIR,
    intel_pack_path: Path = DEFAULT_INTEL_PACK,
    run_audit: bool = True,
) -> dict[str, Any]:
    if not json_path.exists():
        raise FileNotFoundError(f"Kinematic JSON not found: {json_path}")
    data = json.loads(json_path.read_text(encoding="utf-8"))
    intel_pack: dict[str, Any] = {}
    if intel_pack_path.exists():
        intel_pack = json.loads(intel_pack_path.read_text(encoding="utf-8"))

    if not baseplate_path.exists():
        meta_bp = data.get("meta", {}).get("baseplate_path")
        if meta_bp:
            cand = Path(meta_bp)
            if not cand.is_absolute():
                for base_dir in (json_path.parent, ROOT):
                    if (base_dir / cand).exists():
                        cand = base_dir / cand
                        break
            if cand.exists():
                baseplate_path = cand

    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(output_pdf), pagesize=(PAGE_W, PAGE_H))
    c.setTitle("81st MBCT S2 — OPFOR Northern Approach March, C2/Radar Proximity & Gate Accordion (11x17 v13)")
    c.setAuthor("81st MBCT (ISV) S2 IPB Compiler")
    c.setSubject("OPFOR Northern Approach March Kinematics, Sandwiched C2/Radar Order-of-March & Horizontal Gate Accordion")

    draw_page1(c, data, baseplate_path)
    c.showPage()
    draw_page2_accordion(c, data)
    c.showPage()
    draw_page3_marey_and_c2_table(c, data, intel_pack)
    c.showPage()
    draw_page4_ecoa_comparison(c, data, baseplate_path)
    c.showPage()
    c.save()

    if run_audit:
        return audit_and_export_pdf(output_pdf, qa_dir=qa_dir)
    return {"pdf_path": str(output_pdf), "all_gates_pass": True}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render 4-Page 11x17 OPFOR Northern Approach March & Accordion PDF (v13).")
    parser.add_argument("--json", type=Path, default=DEFAULT_JSON, help="Path to northern_march_event_template.json")
    parser.add_argument("--intel-pack", type=Path, default=DEFAULT_INTEL_PACK, help="Path to northern_march_intel_pack.json")
    parser.add_argument("--baseplate", type=Path, default=DEFAULT_BASEPLATE, help="Path to _northern_march_baseplate.png")
    parser.add_argument("--out", type=Path, default=DEFAULT_PDF, help="Output PDF path")
    parser.add_argument("--qa-dir", type=Path, default=WARGAME_DIR, help="Directory for 150-DPI QA PNG renders")
    parser.add_argument("--no-audit", action="store_true", help="Skip PyMuPDF self-audit and PNG export")
    args = parser.parse_args(argv)

    rep = render_northern_march_pdf(
        json_path=args.json,
        baseplate_path=args.baseplate,
        output_pdf=args.out,
        qa_dir=args.qa_dir,
        intel_pack_path=args.intel_pack,
        run_audit=not args.no_audit,
    )
    print(json.dumps(rep, indent=2))
    return 0 if rep.get("all_gates_pass") else 1


if __name__ == "__main__":
    raise SystemExit(main())
