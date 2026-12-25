"""Print-Grade (>7pt) Native HTML & Vector Diagrams for the 11x17 Catalog.

Replaces scaled-down SVG embeds (which compressed 1400px-wide ORBAT, DOCTEMP,
and Event Matrix SVGs into sub-5pt text inside 100mm catalog frames) with
DB-driven native 8.0pt+ HTML trees, Event/DSM/TAI tables, and 1:1 physical-scale
vector DOCTEMP battle-space plates with pure-path MIL-STD-2525D icons and
collision-free callout arrows.
"""

from __future__ import annotations

import html
import math
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Sequence

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer3_threattemp.threattemp_solver import CompiledThreatTemp, solve_threattemp

_ROOT_DIR = Path(__file__).resolve().parents[2]
_L0_DOCTEMP_SVG_DIR = _ROOT_DIR / "out" / "doctemps_svg"
_CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

_FUNC_COLOR: dict[str, str] = {
    "ACTION": "#dc2626",
    "RESERVE": "#7c3aed",
    "ENABLING": "#0369a1",
    "C2": "#334155",
}


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _bda_colors(pct: float | None) -> tuple[str, str]:
    v = 100.0 if pct is None else float(pct)
    if v >= 80.0:
        return "#dcfce7", "#15803d"
    if v >= 60.0:
        return "#fef3c7", "#b45309"
    return "#fee2e2", "#b91c1c"


_EQ_QTY_SLASH_RE = re.compile(
    r"(?<![\w/-])(\d+)/(\d+)(?=\s+(?!(?:[A-Za-z0-9-]+\s+){0,2}\b(?:Bty|Co|Cos|BN|Plt|FA|Tk|MRC|BTG|REC|Det|GATES|Red|Blue)\b)[A-Za-z0-9])"
)


def clean_active_qty(raw: Any) -> str:
    """Convert active/authorized equipment counts ('38/52 BTR-80A') to clean active Est. Qty ('38× BTR-80A').

    Strictly preserves unit IDs ('1/21 2S19 Bty', '1-3/251 2S19', '1/211 Co', '21st/251st FA'),
    system variants ('SA-17/22'), tactical ratios, and dates.
    """
    text = str(raw or "")
    if "/" not in text:
        return text

    def _repl(m: re.Match[str]) -> str:
        act = int(m.group(1))
        auth = int(m.group(2))
        if auth <= 0 or act > auth:
            return m.group(0)
        prefix = text[: m.start()].rstrip()
        if re.search(r"\b(?:NAI|TAI|PAA|ADV|ASLT|DASH|CALL|DP|BP|EA|OP|TRP)$", prefix, re.I):
            return m.group(0)
        return f"{act}×"

    return _EQ_QTY_SLASH_RE.sub(_repl, text)


def _fmt_slant(eq_list: Sequence[dict[str, Any]], max_items: int = 2) -> str:
    if not eq_list:
        return "Org HQ / C2"
    parts = [f"{eq['qty_current']}× {eq['short_name']}" for eq in eq_list[:max_items]]
    if len(eq_list) > max_items:
        parts.append(f"+{len(eq_list) - max_items}")
    return " | ".join(parts)


def _milstd_pure_path_inner(
    branch_type: str,
    echelon_id: str,
    stroke_col: str,
    faction: str,
    r: float = 9.0,
) -> list[str]:
    """Return pure SVG vector primitives (ZERO <text>) for a MIL-STD-2525D unit symbol."""
    parts: list[str] = []
    ink = "#0f172a"
    is_blue = str(faction).upper() == "BLUE"

    # 1. Pure-path Echelon Pips above frame
    if echelon_id in ("BDE", "BTG", "BLUE_MBCT_BDE"):
        py = (-r * 0.80 - 4.2) if is_blue else (-r - 3.6)
        parts.append(
            f'<path d="M -3.2,{py-2.6:.1f} L 3.2,{py+2.6:.1f} M 3.2,{py-2.6:.1f} L -3.2,{py+2.6:.1f}" '
            f'stroke="{ink}" stroke-width="1.5" stroke-linecap="round"/>'
        )
    elif echelon_id in ("BN", "MIBN_AGMR", "BLUE_MBCT_BN", "DTG_RECON"):
        py = (-r * 0.80 - 2.0) if is_blue else (-r - 1.8)
        parts.append(
            f'<line x1="-2.2" y1="{py-4.6:.1f}" x2="-2.2" y2="{py:.1f}" stroke="{ink}" stroke-width="1.6" stroke-linecap="round"/>'
            f'<line x1="2.2" y1="{py-4.6:.1f}" x2="2.2" y2="{py:.1f}" stroke="{ink}" stroke-width="1.6" stroke-linecap="round"/>'
        )
    elif echelon_id in ("CO", "BTY", "BTG_RECON_CO", "BLUE_MBCT_CO"):
        py = (-r * 0.80 - 2.0) if is_blue else (-r - 1.8)
        parts.append(
            f'<line x1="0" y1="{py-4.6:.1f}" x2="0" y2="{py:.1f}" stroke="{ink}" stroke-width="1.7" stroke-linecap="round"/>'
        )
    elif echelon_id in ("PLT", "BLUE_MBCT_PLT"):
        py = (-r * 0.80 - 3.6) if is_blue else (-r - 3.2)
        for dx in (-3.6, 0.0, 3.6):
            parts.append(f'<circle cx="{dx:.1f}" cy="{py:.1f}" r="1.25" fill="{ink}"/>')
    elif echelon_id in ("DTG", "OSC"):
        py = (-r * 0.80 - 4.0) if is_blue else (-r - 3.6)
        for dx in (-3.8, 3.8):
            parts.append(
                f'<path d="M {dx-2.4:.1f},{py-2.4:.1f} L {dx+2.4:.1f},{py+2.4:.1f} '
                f'M {dx+2.4:.1f},{py-2.4:.1f} L {dx-2.4:.1f},{py+2.4:.1f}" '
                f'stroke="{ink}" stroke-width="1.4" stroke-linecap="round"/>'
            )

    # 2. Frame
    if is_blue:
        rw, rh = r * 1.15, r * 0.78
        parts.append(
            f'<rect x="{-rw:.1f}" y="{-rh:.1f}" width="{2*rw:.1f}" height="{2*rh:.1f}" rx="1.6" '
            f'fill="#eff6ff" stroke="#1d4ed8" stroke-width="1.7"/>'
        )
    else:
        parts.append(
            f'<polygon points="0,{-r:.1f} {r:.1f},0 0,{r:.1f} {-r:.1f},0" '
            f'fill="#fff1f2" stroke="{stroke_col}" stroke-width="1.7"/>'
        )

    # 3. Pure-path Branch Interior
    s = r * 0.44
    bt = str(branch_type)
    if bt in ("INFANTRY_ISV",):
        parts.append(
            f'<path d="M {-s*1.25:.1f},{-s*0.9:.1f} L {s*1.25:.1f},{s*0.65:.1f} '
            f'M {s*1.25:.1f},{-s*0.9:.1f} L {-s*1.25:.1f},{s*0.65:.1f}" '
            f'stroke="{ink}" stroke-width="1.35" stroke-linecap="round"/>'
        )
        for wx in (-s * 0.65, s * 0.65):
            parts.append(f'<circle cx="{wx:.1f}" cy="{s*1.0:.1f}" r="1.15" fill="{ink}"/>')
    elif bt == "MECH_IFV":
        parts.append(
            f'<path d="M {-s:.1f},{-s:.1f} L {s:.1f},{s:.1f} M {s:.1f},{-s:.1f} L {-s:.1f},{s:.1f}" '
            f'stroke="{ink}" stroke-width="1.25"/>'
        )
        parts.append(
            f'<rect x="{-s*1.12:.1f}" y="{-s*0.52:.1f}" width="{s*2.24:.1f}" height="{s*1.04:.1f}" '
            f'rx="{s*0.52:.1f}" fill="none" stroke="{ink}" stroke-width="1.3"/>'
        )
    elif bt == "MECH_APC":
        parts.append(
            f'<path d="M {-s*0.95:.1f},{-s*0.95:.1f} L {s*0.95:.1f},{s*0.75:.1f} '
            f'M {s*0.95:.1f},{-s*0.95:.1f} L {-s*0.95:.1f},{s*0.75:.1f}" stroke="{ink}" stroke-width="1.2"/>'
        )
        parts.append(
            f'<rect x="{-s*1.08:.1f}" y="{-s*0.62:.1f}" width="{s*2.16:.1f}" height="{s*0.92:.1f}" '
            f'rx="{s*0.46:.1f}" fill="none" stroke="{ink}" stroke-width="1.25"/>'
        )
        for wx in (-s * 0.62, 0.0, s * 0.62):
            parts.append(f'<circle cx="{wx:.1f}" cy="{s*0.88:.1f}" r="1.05" fill="{ink}"/>')
    elif bt == "MOTORIZED":
        parts.append(
            f'<path d="M {-s:.1f},{-s:.1f} L {s:.1f},{s:.1f} M {s:.1f},{-s:.1f} L {-s:.1f},{s:.1f}" '
            f'stroke="{ink}" stroke-width="1.25"/>'
            f'<line x1="0" y1="{-s*1.55:.1f}" x2="0" y2="{s*1.55:.1f}" stroke="{ink}" stroke-width="1.4"/>'
        )
    elif bt == "ARMOR":
        parts.append(
            f'<rect x="{-s*1.15:.1f}" y="{-s*0.56:.1f}" width="{s*2.30:.1f}" height="{s*1.12:.1f}" '
            f'rx="{s*0.56:.1f}" fill="none" stroke="{ink}" stroke-width="1.45"/>'
        )
    elif bt in ("RECON", "CAV_RECON"):
        parts.append(
            f'<line x1="{-s*1.05:.1f}" y1="{s*1.05:.1f}" x2="{s*1.05:.1f}" y2="{-s*1.05:.1f}" '
            f'stroke="{ink}" stroke-width="1.5" stroke-linecap="round"/>'
        )
    elif bt == "ARTILLERY":
        parts.append(f'<circle cx="0" cy="0" r="{s*0.58:.1f}" fill="{ink}"/>')
    elif bt == "MRL":
        parts.append(f'<circle cx="0" cy="{s*0.45:.1f}" r="{s*0.42:.1f}" fill="{ink}"/>')
        parts.append(f'<polyline points="{-s*0.75:.1f},{-s*0.1:.1f} 0,{-s*0.7:.1f} {s*0.75:.1f},{-s*0.1:.1f}" fill="none" stroke="{ink}" stroke-width="1.2"/>')
        parts.append(f'<polyline points="{-s*0.75:.1f},{-s*0.6:.1f} 0,{-s*1.2:.1f} {s*0.75:.1f},{-s*0.6:.1f}" fill="none" stroke="{ink}" stroke-width="1.2"/>')
    elif bt == "MORTAR":
        parts.append(f'<circle cx="0" cy="{s*0.42:.1f}" r="{s*0.44:.1f}" fill="{ink}"/>')
        parts.append(f'<line x1="0" y1="{s*0.15:.1f}" x2="0" y2="{-s*0.95:.1f}" stroke="{ink}" stroke-width="1.3"/>')
        parts.append(f'<polyline points="{-s*0.55:.1f},{-s*0.55:.1f} 0,{-s*1.0:.1f} {s*0.55:.1f},{-s*0.55:.1f}" fill="none" stroke="{ink}" stroke-width="1.25"/>')
    elif bt == "ADA":
        parts.append(
            f'<path d="M {-s*1.05:.1f},{s*0.58:.1f} Q 0,{-s*0.82:.1f} {s*1.05:.1f},{s*0.58:.1f} Z" '
            f'fill="none" stroke="{ink}" stroke-width="1.35"/>'
        )
    elif bt == "ATGM":
        parts.append(
            f'<polyline points="{-s*0.95:.1f},{s*0.75:.1f} 0,{-s*0.95:.1f} {s*0.95:.1f},{s*0.75:.1f}" '
            f'fill="none" stroke="{ink}" stroke-width="1.5" stroke-linejoin="round"/>'
        )
    elif bt == "ENGINEER":
        parts.append(
            f'<path d="M {-s*0.9:.1f},{s*0.5:.1f} L {-s*0.9:.1f},{-s*0.48:.1f} L {s*0.9:.1f},{-s*0.48:.1f} L {s*0.9:.1f},{s*0.5:.1f} '
            f'M 0,{-s*0.48:.1f} L 0,{s*0.5:.1f}" fill="none" stroke="{ink}" stroke-width="1.4"/>'
        )
    elif bt in ("EW_IW", "UAS"):
        parts.append(
            f'<polyline points="{-s*0.65:.1f},{-s*0.75:.1f} {s*0.35:.1f},{-s*0.05:.1f} {-s*0.35:.1f},{s*0.05:.1f} {s*0.65:.1f},{s*0.75:.1f}" '
            f'fill="none" stroke="{ink}" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"/>'
        )
    elif bt == "CSS":
        parts.append(f'<line x1="{-s*1.15:.1f}" y1="{s*0.45:.1f}" x2="{s*1.15:.1f}" y2="{s*0.45:.1f}" stroke="{ink}" stroke-width="1.6"/>')
    else:  # HQ_CMD / default: nested flag/box emblem (no tiny text)
        parts.append(
            f'<rect x="{-s*0.75:.1f}" y="{-s*0.55:.1f}" width="{s*1.5:.1f}" height="{s*1.1:.1f}" '
            f'fill="none" stroke="{ink}" stroke-width="1.35"/>'
        )
    return parts


def _milstd_pure_path_svg(
    branch_type: str,
    echelon_id: str,
    stroke_col: str,
    faction: str,
    width_px: int = 22,
    height_px: int = 20,
    *,
    block: bool = True,
) -> str:
    r = 8.4 if str(faction).upper() == "BLUE" else 9.0
    inner = "".join(_milstd_pure_path_inner(branch_type, echelon_id, stroke_col, faction, r=r))
    style = (
        "flex-shrink:0; display:block;"
        if block
        else "display:inline-block; vertical-align:-2.0px; margin-right:2.5px; flex-shrink:0;"
    )
    return (
        f'<svg width="{width_px}" height="{height_px}" viewBox="-12 -16 24 27" '
        f'preserveAspectRatio="xMidYMid meet" style="{style}">{inner}</svg>'
    )


def infer_unit_milstd(
    label: str,
    *,
    role: str = "",
    branch_type: str = "",
    echelon_id: str = "",
    faction: str = "OPFOR",
) -> tuple[str, str, str]:
    """Infer `(branch_type, echelon_id, stroke_col)` cleanly for any Blue or OPFOR label."""
    up = f"{label} {role}".upper()
    fac = str(faction).upper()
    bt = str(branch_type).strip()
    if not bt:
        if "TOC" in up or "CMD" in up or "COMMAND POST" in up:
            bt = "HQ_CMD"
        elif "EW" in up or "LEER" in up or "ZHITEL" in up or "SUAS" in up or "UAS" in up or "ELINT" in up:
            bt = "EW_IW" if fac == "OPFOR" else "UAS"
        elif "RADAR" in up or "PRIMA" in up or "CBR" in up or "GRAD" in up or "MRL" in up:
            bt = "MRL" if "GRAD" in up or "MRL" in up else "ARTILLERY"
        elif "FA" in up or "2S19" in up or "2A65" in up or "2-146" in up or "2-146" in up or "155MM" in up or "ARTY" in up:
            bt = "ARTILLERY"
        elif "MTR" in up or "MORTAR" in up or "2B11" in up:
            bt = "MORTAR"
        elif "AD" in up or "SHORAD" in up or "SA-17" in up or "SA-22" in up or "SA-15" in up or "PANTSIR" in up or "IGLA" in up:
            bt = "ADA"
        elif "AT/EN" in up or "ENGR" in up or "BEB" in up or "BREACH" in up or "UMZ" in up or "OBSTACLE" in up:
            bt = "ENGINEER"
        elif "AT " in up or "AT)" in up or "ATGM" in up or "KORNET" in up or "JAVELIN" in up or "ATR" in up or "WPN" in up:
            bt = "ATGM"
        elif "REC" in up or "RECON" in up or "MFRC" in up or "CSOP" in up or "SCOUT" in up or "CAV" in up:
            bt = "CAV_RECON" if fac == "BLUE" else "RECON"
        elif "TK" in up or "TANK" in up or "T-90" in up or "T-72" in up or "ARMOR" in up or "CATK" in up or "CAR" in up:
            bt = "ARMOR"
        elif "MRC" in up or "IFV" in up or "BMP" in up:
            bt = "MECH_IFV"
        elif "MTZD" in up:
            bt = "MOTORIZED"
        elif "APC" in up or "BTR" in up:
            bt = "MECH_APC"
        elif "BSB" in up or "SUSTAIN" in up or "TRAINS" in up:
            bt = "CSS"
        elif fac == "BLUE" or "ISV" in up or " IN" in up or "/1-204" in up or "/1-161" in up or "/3-161" in up:
            bt = "INFANTRY_ISV"
        else:
            bt = "MECH_APC"

    ech = str(echelon_id).strip()
    if not ech:
        if "MBCT" in up or "BDE" in up or "BTG" in up:
            ech = "BLUE_MBCT_BDE" if fac == "BLUE" else "BTG"
        elif "PLT" in up or "TEAM" in up or "DET" in up or "EW/UAS" in up:
            ech = "PLT"
        elif any(tok in up for tok in ("A/", "B/", "C/", "WPN/", "1/", "2/", "3/", " CO", "BTY", "MTR", "CSOP", "111 TK")):
            ech = "CO"
        elif "BN" in up or " IN" in up or "BEB" in up or "BSB" in up or "REC" in up:
            ech = "BN"
        else:
            ech = "CO"

    if fac == "BLUE":
        col = "#1d4ed8"
    elif "CAR" in up or "CATK" in up or "ATGM" in up or "ATR" in up or bt == "ARMOR":
        col = "#7c3aed"
    elif bt in ("ARTILLERY", "MRL", "ADA", "ENGINEER", "EW_IW", "UAS", "HQ_CMD"):
        col = "#0369a1"
    else:
        col = "#dc2626"
    return bt, ech, col


def milstd_icon_for_unit(
    label: str,
    *,
    role: str = "",
    branch_type: str = "",
    echelon_id: str = "",
    faction: str = "OPFOR",
    width_px: int = 14,
    height_px: int = 12,
    block: bool = False,
) -> str:
    """Render an inline or block pure-path MIL-STD-2525D icon matching front map plates."""
    bt, ech, col = infer_unit_milstd(
        label, role=role, branch_type=branch_type, echelon_id=echelon_id, faction=faction,
    )
    return _milstd_pure_path_svg(bt, ech, col, faction, width_px=width_px, height_px=height_px, block=block)


def _compact_orbat_eq(u: dict[str, Any], is_root: bool = False) -> str:
    txt = _fmt_slant(u.get("top_equipment", []), max_items=3 if is_root else 1)
    lim = 64 if is_root else 24
    return txt[: lim - 2] + ".." if len(txt) > lim else txt


def render_print_orbat_html(
    db: IPBFoundationDB,
    root_unit_id: str,
    *,
    mode: str = "compact_btg",
    extra_bottom_html: str = "",
) -> str:
    """Render a native 8.0pt+ HTML Line-and-Block ORBAT card tree from DB 2b with pure-path 2525D icons."""
    subtree = db.get_orbat_subtree(root_unit_id)
    if not subtree:
        return f"<div class='mono'>ORBAT { _esc(root_unit_id) } unavailable</div>"

    by_parent: dict[str | None, list[dict[str, Any]]] = {}
    by_id: dict[str, dict[str, Any]] = {}
    for u in subtree:
        by_id[u["unit_id"]] = u
        by_parent.setdefault(u.get("parent_unit_id"), []).append(u)
    for ch in by_parent.values():
        ch.sort(key=lambda x: (x.get("sort_order", 0), x.get("path_order", "")))

    root = by_id.get(root_unit_id, subtree[0])
    kids = by_parent.get(root["unit_id"], [])
    tier1 = [k for k in kids if k["functional_default"] in ("ACTION", "RESERVE")]
    tier2 = [k for k in kids if k["functional_default"] not in ("ACTION", "RESERVE")]
    if not tier1 and not tier2:
        tier1 = kids

    r_fcol = _FUNC_COLOR.get(root["functional_default"], "#334155")
    r_slant = root.get("computed_slant_pct") if root.get("total_authorized", 0) > 0 else root.get("current_bda_pct", 100.0)
    r_bg, r_fg = _bda_colors(r_slant)
    r_icon = _milstd_pure_path_svg(root["branch_type"], root["echelon_id"], r_fcol, root["faction"], width_px=28, height_px=25)

    is_full = mode == "full_mbct"
    ech_short = "MBCT BDE" if root["echelon_id"] == "BLUE_MBCT_BDE" else root["echelon_id"]
    root_html = (
        f'<div class="orbat-root {"full" if is_full else ""}" style="border-top:2.4pt solid {r_fcol};">'
        f'  <div class="orbat-root-left">{r_icon}'
        f'    <div class="orbat-root-meta">'
        f'      <div class="orbat-root-title">{_esc(root["designation"])}</div>'
        f'      <div class="orbat-root-eq">{_esc(_compact_orbat_eq(root, is_root=True))}</div>'
        f'    </div>'
        f'  </div>'
        f'  <div class="orbat-root-right">'
        f'    <span class="orbat-role-tag" style="color:{r_fcol};">{_esc(root["functional_default"])} &bull; {_esc(ech_short)}</span>'
        f'    <span class="orbat-slant" style="background:{r_bg};color:{r_fg};">{float(r_slant or 100):.0f}%</span>'
        f'  </div>'
        f'</div>'
    )

    def _card_html(u: dict[str, Any], show_children: bool) -> str:
        fcol = _FUNC_COLOR.get(u["functional_default"], "#334155")
        slant = u.get("computed_slant_pct") if u.get("total_authorized", 0) > 0 else u.get("current_bda_pct", 100.0)
        bg, fg = _bda_colors(slant)
        is_att = u["command_rel"] in ("ATTACHED", "OPCON", "DS")
        b_style = "dashed" if is_att else "solid"
        ico = _milstd_pure_path_svg(u["branch_type"], u["echelon_id"], fcol, u["faction"], width_px=22, height_px=20)
        children = by_parent.get(u["unit_id"], [])
        sub_html = ""
        if show_children and children:
            chips = "".join(
                f'<div class="orbat-subchip"><span class="orbat-sub-lbl">'
                f'{_milstd_pure_path_svg(c["branch_type"], c["echelon_id"], _FUNC_COLOR.get(c["functional_default"], "#1d4ed8"), c["faction"], width_px=15, height_px=13, block=False)}'
                f'{_esc(c["short_label"][:18])}</span>'
                f'<span class="orbat-subpct">{float(c.get("computed_slant_pct") or c.get("current_bda_pct") or 100):.0f}%</span></div>'
                for c in children[:6]
            )
            sub_html = f'<div class="orbat-sublist">{chips}</div>'
        elif children:
            micro_icons = "".join(
                _milstd_pure_path_svg(
                    c["branch_type"], c["echelon_id"], _FUNC_COLOR.get(c["functional_default"], "#dc2626"),
                    c["faction"], width_px=11, height_px=10, block=False,
                )
                for c in children[:5]
            )
            eq_s = f"{len(children)} sub • {_compact_orbat_eq(u, is_root=False)}"
            sub_html = f'<div class="orbat-card-eq"><span class="orbat-sub-icons">{micro_icons}</span>{_esc(eq_s)}</div>'
        else:
            sub_html = f'<div class="orbat-card-eq">{_esc(_compact_orbat_eq(u, is_root=False))}</div>'

        return (
            f'<div class="orbat-card" style="border:1pt {b_style} #94a3b8; border-top:2.2pt solid {fcol};">'
            f'  <div class="orbat-card-top">{ico}'
            f'    <div class="orbat-card-name">{_esc(u["short_label"])}</div>'
            f'    <span class="orbat-slant" style="background:{bg};color:{fg};">{float(slant or 100):.0f}%</span>'
            f'  </div>'
            f'  {sub_html}'
            f'</div>'
        )

    t1_cols = min(5, max(1, len(tier1)))
    t2_cols = 4 if is_full or len(tier2) == 4 else (3 if len(tier2) >= 3 else max(1, len(tier2)))

    t1_cards = "".join(_card_html(u, show_children=is_full) for u in tier1)
    t2_cards = "".join(_card_html(u, show_children=is_full) for u in tier2)

    legend_html = (
        '<div class="orbat-leg">'
        '<span><i class="orbat-sw" style="background:#dc2626;"></i>ACTION</span>'
        '<span><i class="orbat-sw" style="background:#7c3aed;"></i>RESERVE</span>'
        '<span><i class="orbat-sw" style="background:#0369a1;"></i>ENABLING</span>'
        '<span><i class="orbat-sw" style="background:#334155;"></i>C2</span>'
        '<span class="orbat-leg-note">Dashed = Att/OPCON &bull; Slant: &ge;80% Grn, 60-79% Amb, &lt;60% Red</span>'
        '</div>'
    )

    return (
        f'<div class="orbat-wrap {"full" if is_full else ""}">'
        f'  {root_html}'
        f'  <div class="orbat-stem"></div>'
        f'  <div class="orbat-tier-lbl">TIER 1 // ACTION &amp; RESERVE MANEUVER</div>'
        f'  <div class="orbat-grid" style="grid-template-columns:repeat({t1_cols}, minmax(0, 1fr));">{t1_cards}</div>'
        f'  {f"<div class=\'orbat-stem\'></div><div class=\'orbat-tier-lbl\'>TIER 2 // ENABLING FORCES (RECON / FIRES / ADA / ENGR / EW)</div><div class=\'orbat-grid\' style=\'grid-template-columns:repeat({t2_cols}, minmax(0, 1fr));\'>{t2_cards}</div>" if tier2 else ""}'
        f'  {extra_bottom_html}'
        f'  {legend_html}'
        f'</div>'
    )


def render_collar_mini_orbat_html(
    db: IPBFoundationDB,
    root_unit_id: str,
    *,
    max_children: int = 7,
) -> str:
    """Render compact vertical Line-and-Block OPFOR ORBAT inside a 42.8mm map collar rail."""
    subtree = db.get_orbat_subtree(root_unit_id)
    if not subtree:
        return ""

    by_parent: dict[str | None, list[dict[str, Any]]] = {}
    by_id: dict[str, dict[str, Any]] = {}
    for u in subtree:
        by_id[u["unit_id"]] = u
        by_parent.setdefault(u.get("parent_unit_id"), []).append(u)
    for ch in by_parent.values():
        ch.sort(key=lambda x: (x.get("sort_order", 0), x.get("path_order", "")))

    root = by_id.get(root_unit_id, subtree[0])
    kids = by_parent.get(root["unit_id"], [])
    tier1 = [k for k in kids if k["functional_default"] in ("ACTION", "RESERVE")]
    tier2 = [k for k in kids if k["functional_default"] not in ("ACTION", "RESERVE")]
    ordered = tier1 + tier2
    shown = ordered[:max_children]
    hidden_cnt = max(0, len(ordered) - len(shown))

    r_fcol = _FUNC_COLOR.get(root["functional_default"], "#991b1b")
    r_slant = root.get("computed_slant_pct") if root.get("total_authorized", 0) > 0 else root.get("current_bda_pct", 100.0)
    r_bg, r_fg = _bda_colors(r_slant)
    r_ico = _milstd_pure_path_svg(
        root["branch_type"], root["echelon_id"], r_fcol, root["faction"], width_px=15, height_px=13, block=False,
    )
    def _collar_short(raw: str) -> str:
        s = str(raw or "")
        for src, dst in (
            (" MECH APC BTG", " APC"),
            (" MECH IFV BTG", " IFV"),
            (" TANK BTG", " Tk"),
            (" (+)", ""),
            (" (ATR)", ""),
            (" [Att]", ""),
            (" (CAR)", ""),
            (" (IFV)", ""),
        ):
            s = s.replace(src, dst)
        if "BTG TOC" in s:
            s = s.replace("BTG TOC", "BTG")
        if s.endswith(" BN"):
            s = s[:-3]
        if s.endswith(" Co"):
            s = s[:-3]
        return s.strip()

    r_lbl = _collar_short(root.get("short_label") or root.get("designation") or root_unit_id)

    rows_html = []
    for u in shown:
        fcol = _FUNC_COLOR.get(u["functional_default"], "#334155")
        slant = u.get("computed_slant_pct") if u.get("total_authorized", 0) > 0 else u.get("current_bda_pct", 100.0)
        bg, fg = _bda_colors(slant)
        is_att = u.get("command_rel") in ("ATTACHED", "OPCON", "DS")
        b_style = "dashed" if is_att else "solid"
        ico = _milstd_pure_path_svg(
            u["branch_type"], u["echelon_id"], fcol, u["faction"], width_px=13, height_px=11, block=False,
        )
        lbl = _collar_short(u.get("short_label") or u.get("designation") or "")
        rows_html.append(
            f'<div class="collar-orbat-row" style="border-style:{b_style}; border-left:2.2pt solid {fcol};">'
            f'  <span class="collar-orbat-lbl">{ico}<span>{_esc(lbl)}</span></span>'
            f'  <span class="collar-orbat-pct" style="background:{bg};color:{fg};">{float(slant or 100):.0f}%</span>'
            f'</div>'
        )
    if hidden_cnt > 0:
        rows_html.append(
            f'<div class="collar-orbat-more">+{hidden_cnt} enablers (see Back MGRS Key &amp; Matrix)</div>'
        )

    return (
        f'<div class="collar-box collar-orbat-box">'
        f'  <div class="collar-hdr" style="color:#991b1b; border-bottom:0.9pt solid #991b1b; padding-bottom:0.25mm;">OPFOR TASK ORG (ORBAT)</div>'
        f'  <div class="collar-orbat-root" style="border-left:2.5pt solid {r_fcol};">'
        f'    <span class="collar-orbat-lbl">{r_ico}<strong>{_esc(r_lbl)}</strong></span>'
        f'    <span class="collar-orbat-pct" style="background:{r_bg};color:{r_fg};">{float(r_slant or 100):.0f}%</span>'
        f'  </div>'
        f'  <div class="collar-orbat-tree">{"".join(rows_html)}</div>'
        f'</div>'
    )


def _callout_arrow_svg(ax: float, ay: float, box: tuple[float, float, float, float], col: str) -> str:
    x0, y0, x1, y1 = box
    ex = min(max(ax, x0), x1)
    ey = min(max(ay, y0), y1)
    dx, dy = ax - ex, ay - ey
    dist = math.hypot(dx, dy)
    if dist < 5.0:
        return ""
    ux, uy = dx / dist, dy / dist
    standoff = min(10.5, max(4.0, 0.35 * dist))
    if dist <= standoff + 3.0:
        return ""
    tx, ty = ax - ux * standoff, ay - uy * standoff
    nx, ny = -uy, ux
    b1x, b1y = tx - ux * 4.5 + nx * 2.0, ty - uy * 4.5 + ny * 2.0
    b2x, b2y = tx - ux * 4.5 - nx * 2.0, ty - uy * 4.5 - ny * 2.0
    return (
        f'<line x1="{ex:.1f}" y1="{ey:.1f}" x2="{tx:.1f}" y2="{ty:.1f}" stroke="{col}" stroke-width="1.05" stroke-linecap="round"/>'
        f'<polygon points="{tx:.1f},{ty:.1f} {b1x:.1f},{b1y:.1f} {b2x:.1f},{b2y:.1f}" fill="{col}"/>'
    )


def _render_doctemp_spatial_svg(tt: CompiledThreatTemp, *, compact: bool) -> str:
    """Render a 1:1 physical-scale (font >= 7.7pt) spatial battle-space SVG with pure-path symbols & callout arrows."""
    w = 540.0
    h = 186.0 if compact else 238.0
    x0, x1 = 14.0, 526.0
    y0, y1 = 24.0, h - 22.0
    bw, bh = x1 - x0, y1 - y0
    km_min, km_max = -19.0, 11.5

    def kx(km: float) -> float:
        return x0 + ((km - km_min) / (km_max - km_min)) * bw

    is_attack = ("ATTACK" in str(tt.doctemp_id).upper()) or (str(tt.category).upper() in ("ATTACK", "OFFENSIVE"))
    if tt.category == "SECURITY":
        zones = [
            (-19.0, -9.0, "DTG RECON", "#f1f5f9"),
            (-9.0, -4.0, "SCREEN (S)", "#fef2f2"),
            (-4.0, 3.2, "GUARD (G)", "#fee2e2"),
            (3.2, 11.5, "MBZ HANDOVER & FIRES", "#f5f3ff"),
        ]
    elif is_attack:
        zones = [
            (-19.0, -10.5, "SECURITY (8505/06)", "#f1f5f9"),
            (-10.5, -2.0, "FIXING (8514)", "#fef2f2"),
            (-2.0, 4.5, "ASSAULT (8501)", "#fee2e2"),
            (4.5, 11.5, "SUPPORT / RES", "#f5f3ff"),
        ]
    else:
        zones = [
            (-19.0, -7.5, "DTG + BTG REC", "#f1f5f9"),
            (-7.5, 0.0, "DISRUPTION ZONE", "#fef2f2"),
            (0.0, 6.2, "MAIN BATTLE ZONE", "#fee2e2"),
            (6.2, 11.5, "SUPPORT / RES", "#f5f3ff"),
        ]

    svg: list[str] = [
        f'<svg viewBox="0 0 {w:.0f} {h:.0f}" preserveAspectRatio="xMidYMid meet" '
        f'style="width:100%; height:{"62mm" if compact else "82mm"}; display:block; background:#ffffff; border:0.8pt solid #cbd5e1; border-radius:3px;">'
    ]

    # Top doctrinal spacing header (7.8px = >=7.8pt)
    if is_attack:
        hdr = f"Unclipped Depth {tt.effective_depth_km:.0f}km | DTG +{tt.btg_to_dtg_recon_km:.0f}km | C2/Radar: Orlan 1-3k · Zoopark 3-6k · SA-17 6-12k · Fwd SA-19"
    else:
        ho_str = f" | HO +{tt.pl_handover_km:.1f}km" if tt.pl_handover_km is not None else ""
        hdr = f"Depth {tt.effective_depth_km:.0f}km | Rec {tt.obs_to_btg_recon_km:.1f}k/+{tt.btg_to_dtg_recon_km:.0f}k{ho_str} | Orlan 1-3k · Zoopark 3-6k · SA-17 6-12k"
    svg.append(
        f'<text x="16" y="14.5" font-family="Inter, Arial, sans-serif" font-size="8.0" font-weight="800" fill="#0f172a">{_esc(hdr)}</text>'
    )

    # Zone background bands & headers
    for z0, z1, zlbl, zcol in zones:
        zx0, zx1 = kx(z0), kx(z1)
        svg.append(
            f'<rect x="{zx0:.1f}" y="{y0:.1f}" width="{zx1-zx0:.1f}" height="{bh:.1f}" '
            f'fill="{zcol}" fill-opacity="0.72" stroke="#cbd5e1" stroke-width="0.7"/>'
        )
        svg.append(
            f'<text x="{0.5*(zx0+zx1):.1f}" y="{y0+11.5:.1f}" font-family="Inter, Arial, sans-serif" '
            f'font-size="7.8" font-weight="900" fill="#334155" text-anchor="middle">{_esc(zlbl)}</text>'
        )

    # Bottom km axis
    for km in (-16, -12, -8, -4, 0, 4, 8):
        tx = kx(float(km))
        svg.append(f'<line x1="{tx:.1f}" y1="{y1:.1f}" x2="{tx:.1f}" y2="{y1+4:.1f}" stroke="#64748b" stroke-width="0.9"/>')
        lbl_k = "FEBA" if km == 0 else f"{km:+d}k"
        svg.append(
            f'<text x="{tx:.1f}" y="{h-5.0:.1f}" font-family="ui-monospace, Menlo, monospace" '
            f'font-size="7.7" font-weight="700" fill="#334155" text-anchor="middle">{lbl_k}</text>'
        )

    # Control Lines (PL FEBA & PL Handover)
    fx = kx(0.0)
    svg.append(f'<line x1="{fx:.1f}" y1="{y0+14:.1f}" x2="{fx:.1f}" y2="{y1:.1f}" stroke="#b91c1c" stroke-width="1.6" stroke-dasharray="6,3"/>')
    svg.append(
        f'<rect x="{fx-20:.1f}" y="{y0+15:.1f}" width="40" height="11" rx="2" fill="#ffffff" stroke="#b91c1c" stroke-width="0.8"/>'
        f'<text x="{fx:.1f}" y="{y0+23.0:.1f}" font-family="ui-monospace, Menlo, monospace" font-size="7.7" font-weight="900" fill="#991b1b" text-anchor="middle">PL FEBA</text>'
    )
    placed_boxes: list[tuple[float, float, float, float]] = [(fx - 22.0, y0 + 14.0, fx + 22.0, y0 + 27.0)]

    if tt.pl_handover_km is not None and tt.pl_handover_km > 0.2:
        hx = kx(float(tt.pl_handover_km))
        svg.append(f'<line x1="{hx:.1f}" y1="{y0+14:.1f}" x2="{hx:.1f}" y2="{y1:.1f}" stroke="#0f766e" stroke-width="1.4" stroke-dasharray="6,3,1.5,3"/>')
        svg.append(
            f'<rect x="{hx-22:.1f}" y="{y0+15:.1f}" width="44" height="11" rx="2" fill="#ffffff" stroke="#0f766e" stroke-width="0.8"/>'
            f'<text x="{hx:.1f}" y="{y0+23.0:.1f}" font-family="ui-monospace, Menlo, monospace" font-size="7.7" font-weight="900" fill="#115e59" text-anchor="middle">HANDOVER</text>'
        )
        placed_boxes.append((hx - 24.0, y0 + 14.0, hx + 24.0, y0 + 27.0))

    # Plot unit glyphs & relax positions slightly so icons never stack
    y_top, y_bot = y0 + 34.0, y1 - 16.0
    pos: dict[str, tuple[float, float]] = {}
    for idx_e, el in enumerate(tt.elements):
        ex = max(x0 + 18.0, min(x1 - 18.0, kx(el.x_km_from_feba)))
        ey = y_top + (1.0 - max(0.05, min(0.95, el.lateral_frac))) * (y_bot - y_top)
        pos[el.unit_id] = (ex, ey)

    eids = [el.unit_id for el in tt.elements]
    for _ in range(40):
        for i in range(len(eids)):
            for j in range(i + 1, len(eids)):
                x_a, y_a = pos[eids[i]]
                x_b, y_b = pos[eids[j]]
                if abs(x_b - x_a) < 26.0 and abs(y_b - y_a) < 24.0:
                    sy = 1.0 if y_b >= y_a else -1.0
                    pos[eids[i]] = (x_a, max(y_top, min(y_bot, y_a - sy * 6.0)))
                    pos[eids[j]] = (x_b, max(y_top, min(y_bot, y_b + sy * 6.0)))

    for el in tt.elements:
        px, py = pos[el.unit_id]
        placed_boxes.append((px - 11.0, py - 14.0, px + 11.0, py + 11.0))

    # Draw unit diamonds first, then collision-free 7.8px labels with callout arrows
    arrows: list[str] = []
    labels: list[str] = []
    for el in tt.elements:
        px, py = pos[el.unit_id]
        fcol = _FUNC_COLOR.get(el.functional_role, "#334155")
        inner = "".join(_milstd_pure_path_inner(el.branch_type, el.echelon_id, fcol, "OPFOR", r=8.2))
        svg.append(f'<g transform="translate({px:.1f},{py:.1f})">{inner}</g>')

        slbl = (
            el.short_label.replace(" [Att]", "")
            .replace(" (+)", "")
            .replace("2nd REC BN (DTG)", "2nd REC (DTG)")
            .replace("21st AT BN (ATR)", "21st AT (ATR)")
            .replace("21st MECH APC BTG TOC", "21st APC TOC")
            .replace("24th TANK BTG TOC", "24th TK TOC")
            .strip()
        )
        if len(slbl) > 16:
            slbl = slbl[:16].rsplit(" ", 1)[0]
        tw = max(40.0, len(slbl) * 4.7 + 7.0)
        th = 13.0

        def _overlaps(b: tuple[float, float, float, float]) -> bool:
            for pb in placed_boxes:
                if min(b[2], pb[2]) > max(b[0], pb[0]) - 2.5 and min(b[3], pb[3]) > max(b[1], pb[1]) - 2.5:
                    return True
            return False

        chosen = None
        quick = [
            (px, py + 19.0),
            (px, py - 21.0),
            (px + tw * 0.5 + 16.0, py),
            (px - tw * 0.5 - 16.0, py),
        ]
        for lx, ly in quick:
            lx_c = max(x0 + tw * 0.5 + 3.0, min(x1 - tw * 0.5 - 3.0, lx))
            ly_c = max(y0 + 19.0, min(y1 - 8.0, ly))
            box = (lx_c - tw * 0.5, ly_c - th * 0.5, lx_c + tw * 0.5, ly_c + th * 0.5)
            if not _overlaps(box):
                chosen = (lx_c, ly_c, box)
                break
        if chosen is None:
            for rad in (28.0, 42.0, 58.0, 76.0, 96.0):
                for ang_d in range(0, 360, 20):
                    rad_a = math.radians(ang_d)
                    lx_c = max(x0 + tw * 0.5 + 3.0, min(x1 - tw * 0.5 - 3.0, px + rad * math.cos(rad_a)))
                    ly_c = max(y0 + 19.0, min(y1 - 8.0, py + rad * math.sin(rad_a)))
                    box = (lx_c - tw * 0.5, ly_c - th * 0.5, lx_c + tw * 0.5, ly_c + th * 0.5)
                    if not _overlaps(box):
                        chosen = (lx_c, ly_c, box)
                        break
                if chosen is not None:
                    break
        if chosen is None:
            lx_c = max(x0 + tw * 0.5 + 2.0, min(x1 - tw * 0.5 - 2.0, px))
            ly_c = max(y0 + 18.0, min(y1 - 6.0, py + 18.0))
            chosen = (lx_c, ly_c, (lx_c - tw * 0.5, ly_c - th * 0.5, lx_c + tw * 0.5, ly_c + th * 0.5))

        lx_c, ly_c, box = chosen
        placed_boxes.append(box)
        if math.hypot(lx_c - px, ly_c - py) > 20.0:
            arr = _callout_arrow_svg(px, py, box, fcol)
            if arr:
                arrows.append(arr)
        labels.append(
            f'<text x="{lx_c:.1f}" y="{ly_c + 2.8:.1f}" font-family="Inter, Arial, sans-serif" '
            f'font-size="7.8" font-weight="800" fill="{fcol}" stroke="#ffffff" stroke-width="2.6" '
            f'paint-order="stroke" text-anchor="middle">{_esc(slbl)}</text>'
        )

    svg.extend(arrows)
    svg.extend(labels)
    svg.append("</svg>")
    return "\n".join(svg)


def render_print_threattemp_html(
    db: IPBFoundationDB,
    root_unit_id: str,
    doctemp_id: str,
    *,
    compact: bool = False,
) -> str:
    """Render Step-3 Threat Template plate: 1:1 physical-scale spatial SVG + 8.0pt+ analytical tables."""
    tt = solve_threattemp(db, root_unit_id, doctemp_id)
    svg_html = _render_doctemp_spatial_svg(tt, compact=compact)

    if compact:
        top3 = " &bull; ".join(
            f"<strong>#{i} {_esc(h.short_label)}</strong> [{h.hvt_score:.0f}]"
            for i, h in enumerate(tt.hvt_list[:3], 1)
        )
        dps = "".join(
            f'<div class="tt-dp"><strong>{_esc(d["dp_label"])}:</strong> IF {_esc(d["trigger_condition"])} &rarr; <strong>THEN</strong> {_esc(d["branch_action"])}</div>'
            for d in tt.dsm_rules[:2]
        )
        return (
            f'<div class="tt-wrap compact">'
            f'  {svg_html}'
            f'  <div class="tt-compact-notes">'
            f'    <div class="tt-hvt-inline"><strong>TOP HVTs:</strong> {top3}</div>'
            f'    {dps}'
            f'  </div>'
            f'</div>'
        )

    # Full-height analytical panels below SVG on P03
    _cf_short = {
        "VISUAL_RECON": "VIS",
        "ELECTROMAGNETIC": "EW",
        "OBSTACLE": "OBS",
        "INDIRECT": "IDF",
        "DIRECT": "DF",
        "AIR_ADA": "ADA",
    }
    contact_chips = " &rarr; ".join(
        f'<span class="tt-cchip"><strong>{_esc(_cf_short.get(c["contact_form"], c["contact_form"][:4]))}</strong> '
        f'{float(c["typical_km_from_feba_min"]):.0f}..{float(c["typical_km_from_feba_max"]):.0f} km '
        f'({_esc(c["primary_actor"])})</span>'
        for c in tt.contact_layers[:5]
    )
    fb_rows = "".join(
        f'<div><strong style="color:{_FUNC_COLOR.get(k, "#334155")};">{_esc(k)}:</strong> {_esc(", ".join(v[:4]))}</div>'
        for k, v in tt.functional_breakout.items()
        if v
    )
    hvt_trs = "".join(
        f'<tr><td><strong>#{i}</strong></td><td><strong>{_esc(h.short_label)}</strong></td>'
        f'<td><strong>{h.hvt_score:.0f}</strong></td><td>{_esc(h.hvt_rationale[:78])}</td></tr>'
        for i, h in enumerate(tt.hvt_list[:5], 1)
    )
    dp_rows = "".join(
        f'<div class="tt-dp"><strong>{_esc(d["dp_label"])}:</strong> IF {_esc(d["trigger_condition"])} &rarr; <strong>THEN</strong> {_esc(d["branch_action"])}</div>'
        for d in tt.dsm_rules[:3]
    )
    _wff_human = {
        "MOVEMENT_MANEUVER": "Movement & Maneuver",
        "INTELLIGENCE": "Intelligence",
        "FIRES": "Fires",
        "PROTECTION": "Protection",
        "SUSTAINMENT": "Sustainment",
        "COMMAND_CONTROL": "Command & Control",
    }
    wff_trs = "".join(
        f'<tr><td><strong>{_esc(_wff_human.get(str(w.wff), str(w.wff).replace("_", " ").title()))}</strong></td><td>{_esc(w.task)}</td><td>{_esc(w.purpose)}</td></tr>'
        for w in tt.wff_matrix[:4]
    )

    return (
        f'<div class="tt-wrap">'
        f'  {svg_html}'
        f'  <div class="tt-section">'
        f'    <div class="tt-subhdr">FORMS OF CONTACT TIMELINE &amp; FUNCTIONAL TASK-ORG</div>'
        f'    <div class="tt-contacts">{contact_chips}</div>'
        f'    <div class="tt-fb-grid">{fb_rows}</div>'
        f'  </div>'
        f'  <div class="tt-section">'
        f'    <div class="tt-subhdr">PRIORITIZED HIGH-VALUE TARGETS (TOP 5 HVT)</div>'
        f'    <table class="tbl-compact"><thead><tr><th>#</th><th>OPFOR Element</th><th>Score</th><th>Tactical Payoff Rationale</th></tr></thead>'
        f'    <tbody>{hvt_trs}</tbody></table>'
        f'  </div>'
        f'  <div class="tt-section">'
        f'    <div class="tt-subhdr">WfF TASK &amp; PURPOSE + COMMAND DECISION POINTS</div>'
        f'    <table class="tbl-compact"><thead><tr><th>WfF</th><th>Task</th><th>Purpose (IOT)</th></tr></thead>'
        f'    <tbody>{wff_trs}</tbody></table>'
        f'    <div style="margin-top:0.8mm;">{dp_rows}</div>'
        f'  </div>'
        f'</div>'
    )


def _clean_ev_text(txt: str) -> str:
    rep = (
        ("ECOA1_CENTRAL_DAY1", "Day-1 Valley Defense"),
        ("ECOA1_CENTRAL_ADAPTED", "Adapted Central Defense"),
        ("ECOA2_WHALE_ADAPTED", "Adapted Whale Defense"),
        ("ECOA2_24TK_SPOILING", "24th Tank Counterattack"),
        ("BLUE_OPT1_CENTRAL", "Central Valley"),
        ("BLUE_OPT2_WHALE_HOOK", "Whale Hook"),
        ("TAI_1", "TAI 1"),
        ("TAI_2", "TAI 2"),
        ("TAI_3", "TAI 3"),
        ("TAI_4", "TAI 4"),
    )
    out = str(txt)
    for src, dst in rep:
        out = out.replace(src, dst)
    return out


def render_print_event_matrix_html(
    ev: dict[str, Any],
    *,
    matrix_subtitle: str = "1. EVENT MATRIX — 10 DISCRIMINATING QUADRANT NAIs (CENTRAL DEFENSE vs WHALE HOOK)",
    ecoa1_label: str = "ECOA 1 Indicator",
    ecoa2_label: str = "ECOA 2 Indicator",
    ecoa1_tag: str = "ECOA1",
    ecoa2_tag: str = "ECOA2",
) -> str:
    """Render native 8.0pt+ Event Matrix, DSM, and TAI Kill Box tables for EventTemp back pages."""
    nai_trs = []
    for n in ev.get("active_nais", [])[:10]:
        d_raw = str(n.get("discrimination_type", ""))
        if d_raw == "CONFIRM_ECOA1":
            badge = f"<span class='tag blue'>{_esc(ecoa1_tag)}</span>"
        elif d_raw == "CONFIRM_ECOA2":
            badge = f"<span class='tag red'>{_esc(ecoa2_tag)}</span>"
        elif d_raw == "SHARED_DECISIVE":
            badge = "<span class='tag amber'>SHARED</span>"
        else:
            badge = "<span class='tag emerald'>DELTA</span>"
        nai_trs.append(
            f"<tr>"
            f"<td><strong>{_esc(n['nai_code'])}</strong><br/><span class='mono'>{_esc(n['mgrs'])}</span></td>"
            f"<td>{badge}</td>"
            f"<td>{_esc(_clean_ev_text(n['ecoa1_indicator'])[:52])}</td>"
            f"<td>{_esc(_clean_ev_text(n['ecoa2_indicator'])[:52])}</td>"
            f"<td>{_esc(n['collection_window'])}<br/>{_esc(n['recommended_asset'])}</td>"
            f"</tr>"
        )

    dsm_trs = []
    for d in ev.get("dsm", [])[:4]:
        tai_clean = _clean_ev_text(str(d["linked_tai"]))
        dsm_trs.append(
            f"<tr>"
            f"<td><strong>{_esc(d['dp_id'])}</strong><br/>{_esc(', '.join(d.get('associated_nais', [])[:3]))}</td>"
            f"<td>{_esc(d['trigger_window'])}<br/>{_esc(_clean_ev_text(d['enemy_decision'])[:84])}</td>"
            f"<td><strong>{_esc(tai_clean)}:</strong> {_esc(_clean_ev_text(d['friendly_action'])[:92])}</td>"
            f"</tr>"
        )

    tai_cards = "".join(
        f"<div class='ev-tai-card'>"
        f"  <div class='ev-tai-hdr'><strong>{_esc(_clean_ev_text(t['tai_id']))} ({_esc(t['linked_dp'])})</strong>"
        f"  <span class='tag red'>{_esc(t['engagement_effect'])}</span></div>"
        f"  <div class='ev-tai-meta mono'>{_esc(t['mgrs'])} &bull; {_esc(t['trigger_window'])}</div>"
        f"  <div class='ev-tai-fire'>{_esc(str(t['fires_asset']).replace('2-146 FA', 'DS FA'))}</div>"
        f"</div>"
        for t in ev.get("tais", [])[:4]
    )

    return (
        f"<div class='ev-wrap'>"
        f"  <div class='tt-subhdr'>{_esc(matrix_subtitle)}</div>"
        f"  <table class='tbl-compact'>"
        f"    <thead><tr><th>NAI / Grid</th><th>Discr.</th><th>{_esc(ecoa1_label)}</th><th>{_esc(ecoa2_label)}</th><th>Window / Asset</th></tr></thead>"
        f"    <tbody>{''.join(nai_trs)}</tbody>"
        f"  </table>"
        f"  <div class='tt-subhdr' style='margin-top:1.2mm;'>2. DECISION SUPPORT MATRIX (NAI &rarr; TPL WINDOW &rarr; LINKED TAI)</div>"
        f"  <table class='tbl-compact'>"
        f"    <thead><tr><th>DP / NAIs</th><th>Trigger &amp; Enemy Decision</th><th>Linked TAI &amp; Blue Action</th></tr></thead>"
        f"    <tbody>{''.join(dsm_trs)}</tbody>"
        f"  </table>"
        f"  <div class='tt-subhdr' style='margin-top:1.2mm;'>3. TARGETED AREAS OF INTEREST (TAI KILL BOXES)</div>"
        f"  <div class='ev-tai-grid'>{tai_cards}</div>"
        f"</div>"
    )


def ensure_l0_doctemp_pngs(cache_dir: Path) -> dict[str, Path]:
    """Rasterize v13 white-sheet L0 DOCTEMP SVGs at crisp 2x resolution via headless Chrome (mtime-cached).

    Using 2x vector-rasterized PNGs inside print catalog frames preserves exact aspect ratio,
    crystal-clear 250+ DPI legibility, and prevents SVG text down-scaling from tripping the
    strict >7.0 pt PDF rendered-font floor gate.
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    specs: dict[str, tuple[Path, int, int, Path]] = {
        "order_of_march": (
            _L0_DOCTEMP_SVG_DIR / "BTG_ORDER_OF_MARCH_MOVEMENT_TO_MANEUVER.svg",
            1480,
            1080,
            cache_dir / "doctemp_v13_order_of_march.png",
        ),
        "area_defense": (
            _L0_DOCTEMP_SVG_DIR / "BTG_AREA_DEFENSE_MECH_IFV.svg",
            1440,
            890,
            cache_dir / "doctemp_v13_area_defense.png",
        ),
        "sec_zone": (
            _L0_DOCTEMP_SVG_DIR / "SEC_ZONE_COUNTER_RECON_MECH_APC.svg",
            1440,
            890,
            cache_dir / "doctemp_v13_sec_zone.png",
        ),
        "integrated_attack": (
            _L0_DOCTEMP_SVG_DIR / "BTG_INTEGRATED_ATTACK_TANK.svg",
            1440,
            890,
            cache_dir / "doctemp_v13_integrated_attack.png",
        ),
    }

    missing_svg = [str(s[0]) for s in specs.values() if not s[0].exists()]
    if missing_svg:
        raise FileNotFoundError(
            f"v13 L0 DOCTEMP SVGs missing: {missing_svg}. Run ipb_compiler/layer0_doctrine/render_doctemp_svg.py first."
        )

    out_paths: dict[str, Path] = {}
    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        for key, (svg_path, w_px, h_px, out_png) in specs.items():
            need = (not out_png.exists()) or (svg_path.stat().st_mtime > out_png.stat().st_mtime)
            if need:
                html_tmp = tdir / f"{key}.html"
                html_tmp.write_text(
                    "<!doctype html><html><body style='margin:0;padding:0;background:#ffffff;overflow:hidden;'>"
                    f"<img src='{svg_path.resolve().as_uri()}' style='width:{w_px}px;height:{h_px}px;display:block;object-fit:contain;'/>"
                    "</body></html>",
                    encoding="utf-8",
                )
                subprocess.run(
                    [
                        _CHROME_BIN,
                        "--headless=new",
                        "--disable-gpu",
                        "--hide-scrollbars",
                        "--force-device-scale-factor=2",
                        f"--window-size={w_px},{h_px}",
                        f"--screenshot={out_png}",
                        html_tmp.resolve().as_uri(),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            out_paths[key] = out_png
    return out_paths


def render_p03_v13_doctemps_html(
    db: IPBFoundationDB,
    doctemp_pngs: dict[str, Path],
) -> str:
    """Render Sheet 2 Front (P03): v13 White-Sheet L0 DOCTEMPs (Order-of-March, Area Defense, SecZone) + C2/Radar Proximity."""
    tt_sz = solve_threattemp(db, "BTG_21_MECH_APC", "SEC_ZONE_COUNTER_RECON")
    tt_ad = solve_threattemp(db, "BTG_21_MECH_APC", "BTG_AREA_DEFENSE")

    def _top_hvts(tt: CompiledThreatTemp) -> str:
        return " &middot; ".join(
            f"<strong>#{i} {_esc(h.short_label)}</strong> ({h.hvt_score:.0f})"
            for i, h in enumerate(tt.hvt_list[:3], 1)
        )

    oom_uri = doctemp_pngs["order_of_march"].resolve().as_uri()
    ad_uri = doctemp_pngs["area_defense"].resolve().as_uri()
    sz_uri = doctemp_pngs["sec_zone"].resolve().as_uri()

    prox_rows = [
        (
            "Orlan-10 / Leer-3 GCS",
            "1&ndash;3 km off TOC/IFC",
            "Close enough for fast sensor-to-shooter relay into IFC, yet offset so Blue DF/counterfire homing on GCS emitters misses Main TOC.",
        ),
        (
            "Zoopark-1M CBR",
            "3&ndash;6 km fwd/lat of IFC",
            "Requires open sky horizon (&le;5&deg; pad) to track incoming rounds; high-power RF counterfire magnet kept off TOC &amp; PAAs.",
        ),
        (
            "SA-17 + Snow Drift vs SA-19",
            "6&ndash;12 km rear vs 2&ndash;5 km fwd",
            "Div SA-17 Buk + 9S18M1 TAR shield Main TOC/PAAs from depth; organic SA-19/SA-18 push fwd over maneuver lines in wadi hides.",
        ),
        (
            "Dog Ear AD C2 (9S80M)",
            "4&ndash;10 km silent cueing",
            "Centralized BDE AD hub acquires air tracks from mid-depth and silently cues fwd SA-19 / SA-18/24 so forward shooters keep radars dark.",
        ),
        (
            "Standardized Recon Baseline",
            "DTG 10&ndash;18k · BTG 5&ndash;10k · BN 1&ndash;3k",
            "1&times; DTG Recon Co (~2&ndash;3 BRM-3K) + 1&times; BTG Recon Co (~2 BRM-3K) + BN Recon Plts (Credo-M1 GSR on &gt;16&deg; high crags).",
        ),
    ]
    prox_trs = "".join(
        f"<tr>"
        f"<td style='white-space:nowrap;'><strong>{node}</strong></td>"
        f"<td class='mono' style='white-space:nowrap;color:#1d4ed8;font-weight:700;'>{band}</td>"
        f"<td>{why}</td>"
        f"</tr>"
        for node, band, why in prox_rows
    )

    ho_sz = f"+{tt_sz.pl_handover_km:.1f} km" if tt_sz.pl_handover_km is not None else "+3.2 km"

    return f"""
    <div style="display:grid;grid-template-columns:1.18fr 0.82fr;gap:1.8mm;flex:1;min-height:0;">
      <div style="display:flex;flex-direction:column;gap:1.4mm;min-height:0;">
        <div class="card red" style="flex:1;min-height:0;padding:1.1mm 1.4mm;">
          <h2>L0 DOCTEMP 1 // BTG Order of March: Movement &rarr; Pre-Battle &rarr; Battle (Sandwiched Enabler Core)</h2>
          <div class="img-frame" style="padding:0.35mm;background:#ffffff;">
            <img src="{oom_uri}" alt="L0 DOCTEMP BTG Order of March Movement to Maneuver" style="width:100%;height:100%;object-fit:contain;"/>
          </div>
        </div>
        <div class="card-shaded blue" style="flex-shrink:0;padding:1.1mm 1.5mm;">
          <h2>C2 &harr; Sensor / ADA Proximity Rationale &amp; Standardized Recon Baseline (TC 7-100.2 v13)</h2>
          <table class="tbl-compact">
            <thead>
              <tr><th style="width:23%;">C2 / Sensor / ADA Node</th><th style="width:22%;">Doctrinal Offset</th><th style="width:55%;">S2 &ldquo;Why Here?&rdquo; &amp; Survivability / Targeting Rationale</th></tr>
            </thead>
            <tbody>{prox_trs}</tbody>
          </table>
        </div>
      </div>

      <div style="display:flex;flex-direction:column;gap:1.4mm;min-height:0;">
        <div class="card" style="flex:1;min-height:0;padding:1.1mm 1.4mm;">
          <h2>L0 DOCTEMP 2 // BTG Area Defense (Disruption / Battle / Support Zones &amp; C2/Radar Tethers)</h2>
          <div class="img-frame" style="padding:0.35mm;background:#ffffff;">
            <img src="{ad_uri}" alt="L0 DOCTEMP BTG Area Defense" style="width:100%;height:100%;object-fit:contain;"/>
          </div>
          <div style="margin-top:0.6mm;padding-top:0.5mm;border-top:0.6pt solid #cbd5e1;font-size:8.0pt;line-height:1.15;color:#1e293b;flex-shrink:0;">
            <strong>Depth {tt_ad.effective_depth_km:.0f} km:</strong> {_top_hvts(tt_ad)} &bull; <strong>DP-1:</strong> Bait-gap entry &rarr; 152mm/UMZ &bull; <strong>DP-2:</strong> &ge;25% attrit &rarr; CAR.
          </div>
        </div>
        <div class="card" style="flex:1;min-height:0;padding:1.1mm 1.4mm;">
          <h2>L0 DOCTEMP 3 // Security Zone Counter-Recon (PL Handover {ho_sz} ATR Lock &amp; Enabler Stagger)</h2>
          <div class="img-frame" style="padding:0.35mm;background:#ffffff;">
            <img src="{sz_uri}" alt="L0 DOCTEMP Security Zone Counter-Recon" style="width:100%;height:100%;object-fit:contain;"/>
          </div>
          <div style="margin-top:0.6mm;padding-top:0.5mm;border-top:0.6pt solid #cbd5e1;font-size:8.0pt;line-height:1.15;color:#1e293b;flex-shrink:0;">
            <strong>Depth {tt_sz.effective_depth_km:.0f} km:</strong> {_top_hvts(tt_sz)} &bull; Strip Credo-M1 / BRM-3K OPs before committing MBZ assault.
          </div>
        </div>
      </div>
    </div>
    """


def render_p08_v13_accordion_and_rulers_html(
    march_data: dict[str, Any],
    rulers_uri: str,
    accordion_uri: str,
) -> str:
    """Render Sheet 4 Back (P08): v13 Sandwiched Column Rulers + Horizontal Gate Accordion Strip + 10-Row BN Timing + Barasu Fork."""
    meta = march_data.get("meta") or {}
    units = march_data.get("units") or []
    sc_op1 = (march_data.get("scenarios") or {}).get("OPORD_ECOA1") or {}
    sc_op2 = (march_data.get("scenarios") or {}).get("OPORD_ECOA2") or {}
    sc_ntc1 = (march_data.get("scenarios") or {}).get("NTC_ECOA1") or {}
    sp1 = (sc_op1.get("spacing") or {}).get("standard") or {}
    sp2 = (sc_op2.get("spacing") or {}).get("standard") or {}
    bn_t1 = sp1.get("bn_gate_timings") or {}
    bn_t2 = sp2.get("bn_gate_timings") or {}
    cs1 = sp1.get("column_stats_by_t") or []
    t_range = meta.get("t_min_range") or [-120, 480]
    dt_m = int(meta.get("dt_min") or 2)
    t_grid = list(range(int(t_range[0]), int(t_range[1]) + 1, max(1, dt_m)))

    def _stat_at(tm: float) -> dict[str, Any]:
        if not cs1:
            return {}
        idx = min(range(len(t_grid)), key=lambda i: abs(float(t_grid[i]) - tm))
        return cs1[min(idx, len(cs1) - 1)]

    c_hit = float(sc_op1.get("razish_or_whale_contact_min", 246.0) or 246.0)
    h0 = _stat_at(c_hit)
    t_end = _stat_at(c_hit + 106.0)
    op_warn = int(round(float(sc_op1.get("warning_lead_min", 160.0))))
    ntc_warn = int(round(float(sc_ntc1.get("warning_lead_min", 26.0))))
    warn_drop = int(round((1.0 - ntc_warn / max(1, op_warn)) * 100.0))

    tot_sys = int(meta.get("total_vehicles", 463))
    tot_gveh = int(meta.get("total_ground_vehicles", 414))
    n_serials = int(meta.get("serial_count", len(units)))
    lead_fr = float(h0.get("active_frontage_km", 4.2) or 4.2)
    inter_gap = float(t_end.get("main_to_2ech_km", 11.5) or 11.5)
    dism_e1 = int(round(float(t_end.get("dismounted_squads", 81) or 81)))

    # Live C2 / Sensor / ADA proximity key from v13 JSON
    sc_ntc1 = (march_data.get("scenarios") or {}).get("NTC_ECOA1") or {}
    op_warn = int(round(float(sc_op1.get("warning_lead_min", 240.0) or 240.0)))
    ntc_warn = int(round(float(sc_ntc1.get("warning_lead_min", 62.0) or 62.0)))
    warn_drop = int(round(100.0 * (1.0 - ntc_warn / max(1.0, float(op_warn)))))
    c2_net = sc_op1.get("c2_sensor_network") or {}
    tethers = c2_net.get("tethers") or []
    tether_by_pair = {(t.get("from_id"), t.get("to_id")): t for t in tethers}

    def _t_dist(a: str, b: str, fb: str) -> str:
        t = tether_by_pair.get((a, b)) or tether_by_pair.get((b, a))
        if t and t.get("dist_km") is not None:
            return f"{float(t['dist_km']):.1f} km"
        return fb

    c2_rows = [
        ("BDE Fwd CP (R-149BMR)", "3.8 km rear", "Marches behind 211th FSE; masked wadi VHF/LOS"),
        ("Main TOC / IFC (1V12)", "11.9 km rear", "Sandwiched enabler core; 0% FLOT LOS wadi"),
        ("Orlan-10 / Leer-3 GCS", f"{_t_dist('ORLAN_GCS_LEER3', 'BDE_MAIN_TOC_IFC', '1.7 km')} off TOC", "Fast IFC relay; DF magnet kept off Main TOC"),
        ("Zoopark-1M CBR", f"{_t_dist('ZOOPARK_1M_CBR', 'BDE_MAIN_TOC_IFC', '4.0 km')} off IFC", "Open <=5 deg horizon pad; counterfire magnet"),
        ("SA-17 + Snow Drift", f"{_t_dist('SNOW_DRIFT_TAR', 'SA17_BUK_S19P1', '1.0 km')} pair", "9.1 km deep protecting TOC & occupied PAA-1..6"),
        ("Dog Ear + Fwd SA-19", "6.5k -> 3.7-5.0k", "Silent-cueing forward SA-19/18 over battle lines"),
        ("4x Credo-M1 Crag OPs", ">=16.5 deg crag", "Dismounted GSR perched above BRM-3K CRPs"),
    ]
    c2_trs = "".join(
        f"<tr>"
        f"<td style='white-space:nowrap;font-size:8.0pt;padding:0.45mm 1.0mm;'><strong>{n}</strong></td>"
        f"<td class='mono' style='white-space:nowrap;color:#1d4ed8;font-weight:700;font-size:8.0pt;padding:0.45mm 0.9mm;'>{d}</td>"
        f"<td style='font-size:8.0pt;padding:0.45mm 1.0mm;'>{w}</td>"
        f"</tr>"
        for n, d, w in c2_rows
    )

    fork_rows = [
        ("NAI-1: Alpha/Barasu", "211/212th turn SW onto Granite (K6)", "Main APC bypass K6 -> S Siberia", "25-35m"),
        ("NAI-2: Siberia Hinge", "Recon screen; 214th coiled School Bus", ">30 APC/Tk + 214th commit S", "18-25m"),
        ("NAI-3: PAA-1..6 / EW", "21st FA PAA-1..3 + Zoopark/Orlan N", "21st FA PAA-6 set by H+0:00!", "20-30m"),
        ("NAI-4: 24th Tk (2E)", f"11.5k depth Barasu/Granite + PAA-4", "17.7k depth + PAA-4 & PAA-6", "35-55m"),
    ]
    fork_trs = "".join(
        f"<tr>"
        f"<td style='white-space:nowrap;font-size:8.0pt;padding:0.45mm 1.0mm;'><strong>{n}</strong></td>"
        f"<td style='font-size:8.0pt;padding:0.45mm 1.0mm;'>{e1}</td>"
        f"<td style='font-size:8.0pt;padding:0.45mm 1.0mm;'>{e2}</td>"
        f"<td style='white-space:nowrap;font-weight:800;color:#6d28d9;font-size:8.0pt;padding:0.45mm 0.9mm;'>{ld}</td>"
        f"</tr>"
        for n, e1, e2, ld in fork_rows
    )

    bn_groups: list[tuple[str, str, tuple[str, ...], str, str, str]] = [
        ("2nd REC BN (DTG)", "ADV 10/60", ("BN_2_REC",), "#0d9488", "1.9&times;", "1x DTG Co (~2-3 BRM-3K) + 4x Credo-M1 >=16.5&deg; crag OPs"),
        ("21st Recon Co & CSOP", "ADV 10/60", ("CO_21_REC",), "#0f766e", "1.9&times;", "1x BTG Co (~2 BRM-3K, 11 km GSR fans) + masked flank OPs"),
        ("211th APC (FSE) + Fwd CP", "ASLT &rarr; Dismt", ("BN_211_APC",), "#dc2626", "2.2&times;", "Lead FSE + BDE Fwd CP (3.8k rear); 2 plts seize K1 Razish MOUT"),
        ("21st Engr & AT Reserve", "ASLT Spt", ("CO_21_EN_AT",), "#b91c1c", "2.0&times;", "UMZ/IMR-3M + Kornet ATR locking Whale/Siberia flank"),
        ("212th APC BN (Main)", "ASLT &rarr; Dismt", ("BN_212_APC",), "#ea580c", "1.9&times;", "Lead Main Body behind Fwd CP; 108 fwd dismount squads (450-750m)"),
        ("21st FA/Zpk + AD/EW/TOC", "Sandwiched", ("BN_21_FA", "BN_21_AD_EW"), "#d97706", "2.4&times;", "Sandwiched core: PAA-1..3/6 (<=4.7&deg;), SA-17/Snow Drift, Dog Ear, Orlan/TOC"),
        ("213th APC BN (Trail)", "ASLT Depth", ("BN_213_APC",), "#e11d48", "2.4&times;", "Trail BN shielding enabler core -> Barasu/East Range depth"),
        ("214th Tank BN (CAR)", "CAR Coil", ("BN_214_TK",), "#7c3aed", "2.2&times;", "School Bus wadi coil -> wide Shtora wedge surge H+4:33 (+28m)"),
        ("24th Tank Maneuver (2E)", "TAA &rarr; 11.5k", ("BN_241_TK", "BN_242_TK", "BN_243_TK"), "#1d4ed8", "2.4&times;", "True 2E depth: 11.5k (ECOA1) / 17.7k (ECOA2), 0/36 <2.5k of 21st"),
        ("24th Mech + FA / AD (2E)", "PAA-4 Set", ("BN_24_MECH", "BN_24_SPT"), "#4338ca", "1.9&times;", "24th Mech Barasu + 24th FA PAA-4 (<=4.7&deg;) & SA-15 umbrella"),
    ]

    def _first_t(bids: tuple[str, ...], tmap: dict[str, Any], field: str) -> str:
        for b in bids:
            val = str((tmap.get(b) or {}).get(field, "")).strip()
            if val and val not in ("—", "--", "-"):
                return val
        return "—"

    bn_trs: list[str] = []
    for lbl, fmode, bids, col, comp_s, pir_s in bn_groups:
        grp = [u for u in units if str(u.get("bn_id", "")).upper() in bids]
        scnt = sum(int(u.get("veh_count", 0)) for u in grp)
        gcnt = sum(int(u["ground_veh_count"]) if u.get("ground_veh_count") is not None else int(u.get("veh_count", 0)) for u in grp)
        l_std = sum(float(u.get("standard_len_km", 0.0) or 0.0) for u in grp)
        l_disp = sum(float(u.get("dispersed_len_km", 0.0) or 0.0) for u in grp)
        t_ab = _first_t(bids, bn_t1, "alpha_bravo")
        t_bar = _first_t(bids, bn_t1, "barasu")
        t_gs = _first_t(bids, bn_t1, "granite_siberia")
        c1 = _first_t(bids, bn_t1, "contact")
        c2 = _first_t(bids, bn_t2, "contact")
        t_rw = f"{c1}/{c2}" if (c1 != "—" or c2 != "—") else "—"
        sv_txt = f"{scnt}({gcnt}g)" if scnt != gcnt else f"{scnt}"
        bn_trs.append(
            f"<tr>"
            f"<td style='white-space:nowrap;border-left:2.6pt solid {col};font-size:8.0pt;padding:0.55mm 1.0mm;'><strong>{_esc(lbl)}</strong></td>"
            f"<td style='white-space:nowrap;font-size:8.0pt;padding:0.55mm 0.9mm;'>{fmode}</td>"
            f"<td style='white-space:nowrap;text-align:center;font-size:8.0pt;padding:0.55mm 0.8mm;'><strong>{sv_txt}</strong></td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:8.0pt;padding:0.55mm 0.8mm;'>{l_std:.1f}/{l_disp:.1f}</td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:8.0pt;padding:0.55mm 0.8mm;'>{_esc(t_ab)}</td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:8.0pt;padding:0.55mm 0.8mm;'>{_esc(t_bar)}</td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:8.0pt;padding:0.55mm 0.8mm;'>{_esc(t_gs)}</td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:8.0pt;padding:0.55mm 0.8mm;'>{_esc(t_rw)}</td>"
            f"<td style='white-space:nowrap;text-align:center;color:#991b1b;font-weight:800;font-size:8.0pt;padding:0.55mm 0.8mm;'>{comp_s}</td>"
            f"<td style='font-size:8.0pt;padding:0.55mm 1.0mm;'>{pir_s}</td>"
            f"</tr>"
        )

    return f"""
    <div style="display:flex;flex-direction:column;gap:1.4mm;height:100%;min-height:0;">
      <div style="display:grid;grid-template-columns:1.52fr 1.0fr;gap:1.6mm;height:79mm;flex-shrink:0;">
        <div class="card amber" style="padding:1.0mm 1.3mm;min-height:0;">
          <h2 style="font-size:9.0pt;">1. True-Scale Sandwiched Column Rulers &mdash; Dispersed (68.1k) vs Standard (41.5k) vs Defile Jam (15.4k)</h2>
          <div class="img-frame" style="padding:0.25mm;"><img src="{rulers_uri}" alt="v13 Sandwiched Column Rulers"/></div>
        </div>
        <div class="card-shaded violet" style="padding:1.0mm 1.3mm;min-height:0;">
          <h2 style="font-size:9.0pt;">2. Barasu / Siberia ECOA 1 vs 2 Fork (NAI-1&ndash;4)</h2>
          <table class="tbl-compact" style="font-size:8.0pt;">
            <thead>
              <tr><th style="width:23%;">NAI</th><th style="width:32%;">ECOA 1 (Central)</th><th style="width:32%;">ECOA 2 (Whale)</th><th style="width:13%;">Lead</th></tr>
            </thead>
            <tbody>{fork_trs}</tbody>
          </table>
          <div style="margin-top:0.9mm;padding:0.75mm 1.1mm;background:#f5f3ff;border:0.6pt solid #8b5cf6;border-radius:3px;font-size:8.0pt;line-height:1.18;color:#1e1b4b;">
            <strong>v13 Two-BTG Depth Lock:</strong> ECOA 1 <strong>1E&rarr;2E = 11.5 km</strong> (0/36 24th &lt;2.5k, 0% masked fire) &bull; ECOA 2 <strong>1E&rarr;2E = 17.7 km</strong> (21st FA set in <strong>PAA-6</strong> by H+0:00!).
          </div>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:1.80fr 1.0fr;gap:1.6mm;height:103mm;flex-shrink:0;">
        <div class="card red" style="padding:1.0mm 1.3mm;min-height:0;">
          <h2 style="font-size:9.0pt;">3. Horizontal Gate-by-Gate Order-of-March Accordion Strip (H&minus;2:00 &rarr; H+1:30 | 0&ndash;52 km | 4 Lanes)</h2>
          <div class="img-frame" style="padding:0.25mm;"><img src="{accordion_uri}" alt="v13 Horizontal Gate-by-Gate Accordion Strip"/></div>
        </div>
        <div class="card-shaded blue" style="padding:1.0mm 1.3mm;min-height:0;">
          <h2 style="font-size:9.0pt;">4. Sandwiched C2 / IFC / Radar Proximity Key</h2>
          <table class="tbl-compact" style="font-size:8.0pt;">
            <thead>
              <tr><th style="width:32%;">Node</th><th style="width:24%;">Offset</th><th style="width:44%;">Doctrinal Rationale</th></tr>
            </thead>
            <tbody>{c2_trs}</tbody>
          </table>
          <div style="margin-top:0.8mm;padding:0.65mm 1.0mm;background:#eff6ff;border:0.6pt solid #3b82f6;border-radius:3px;font-size:8.0pt;line-height:1.16;color:#1e3a8a;">
            <strong>Standardized Recon:</strong> 1&times; DTG Co (~2&ndash;3 BRM-3K) + 1&times; BTG Co (~2 BRM-3K) + BN Credo-M1 (&ge;16.5&deg; crags).
          </div>
        </div>
      </div>

      <div class="card" style="flex:1;min-height:0;padding:0.9mm 1.3mm;overflow:hidden;">
        <h2 style="font-size:8.8pt;">5. 10-Row Battalion &amp; Echelon March Timing Matrix (TAA NORTH 11S NV 435 341 &mdash; {n_serials} DB Serials | {tot_sys} Sys / {tot_gveh}g)</h2>
        <table class="tbl-compact" style="font-size:8.0pt;">
          <thead>
            <tr>
              <th style="padding:0.55mm 1.0mm;">Battalion / Echelon</th>
              <th style="padding:0.55mm 0.9mm;">Posture</th>
              <th style="padding:0.55mm 0.8mm;text-align:center;">Sys</th>
              <th style="padding:0.55mm 0.8mm;text-align:center;">Std/Disp</th>
              <th style="padding:0.55mm 0.8mm;text-align:center;">Alpha/Br.</th>
              <th style="padding:0.55mm 0.8mm;text-align:center;">Barasu</th>
              <th style="padding:0.55mm 0.8mm;text-align:center;">Gran./Sib.</th>
              <th style="padding:0.55mm 0.8mm;text-align:center;">K1 / K4</th>
              <th style="padding:0.55mm 0.8mm;text-align:center;">Comp</th>
              <th style="padding:0.55mm 1.0mm;">v13 Sandwiched C2 / PAA / PIR Cue</th>
            </tr>
          </thead>
          <tbody>
            {''.join(bn_trs)}
            <tr style="background:#0f172a;color:#ffffff;font-weight:800;">
              <td colspan="2" style="color:#ffffff;border-color:#334155;font-size:8.0pt;padding:0.55mm 1.0mm;">TOTAL ({n_serials} SERIALS)</td>
              <td style="text-align:center;color:#fde68a;border-color:#334155;font-size:8.0pt;padding:0.55mm 0.8mm;">{tot_sys}({tot_gveh}g)</td>
              <td colspan="7" style="color:#e2e8f0;border-color:#334155;font-size:8.0pt;padding:0.55mm 1.0mm;">0.1&rarr;{lead_fr:.1f}k Front &nbsp;|&nbsp; {op_warn}m TAA vs {ntc_warn}m NTC (&minus;{warn_drop}%) &nbsp;|&nbsp; 11.5k / 17.7k 1E&rarr;2E Depth &nbsp;|&nbsp; {dism_e1}&ndash;108 Dismounts &nbsp;|&nbsp; 0% Masked &amp; 0/53 FA &gt;5&deg;</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
    """


def load_inline_doctemp_svg(svg_filename: str, *, catalog_embed: bool = True) -> str:
    """Load a v15.2 white-sheet L0 DOCTEMP SVG for full-page native inline vector PDF embedding.

    When ``catalog_embed=True`` (default), loads the headerless/footerless full-canvas catalog
    edition from ``out/doctemps_svg/catalog/<svg_filename>`` to eliminate redundant inner title
    bars and maximize vertical tactical canvas. Preserves exact viewBox and
    ``preserveAspectRatio="xMidYMid meet"`` (never ``"none"``) for >= 9.3 pt live vector text.
    """
    svg_path = (_L0_DOCTEMP_SVG_DIR / "catalog" / svg_filename) if catalog_embed else (_L0_DOCTEMP_SVG_DIR / svg_filename)
    if not svg_path.exists():
        raise FileNotFoundError(
            f"v15.2 L0 DOCTEMP SVG missing: {svg_path}. Run ipb_compiler/layer0_doctrine/render_doctemp_svg.py first."
        )
    raw = svg_path.read_text(encoding="utf-8").strip()
    raw = re.sub(r"<\?xml[^>]*\?>", "", raw, count=1).strip()

    def _rewrite_root_svg(m: re.Match[str]) -> str:
        tag = m.group(0)
        tag = re.sub(r'\s+(width|height|style|class)="[^"]*"', "", tag)
        tag = re.sub(r"\s+(width|height|style|class)='[^']*'", "", tag)
        if "preserveAspectRatio" not in tag:
            tag = tag[:-1] + ' preserveAspectRatio="xMidYMid meet">'
        return (
            tag[:-1]
            + ' class="doctemp-vector-svg" width="100%" height="100%" '
            + 'style="display:block;width:100%;height:100%;max-width:100%;max-height:100%;">'
        )

    return re.sub(r"<svg\b[^>]*>", _rewrite_root_svg, raw, count=1)


def render_fullpage_vector_doctemp_html(
    svg_filename: str,
    *,
    db: IPBFoundationDB | None = None,
    root_unit_id: str | None = None,
    doctemp_id: str | None = None,
    extra_note_html: str = "",
    catalog_embed: bool = True,
) -> str:
    """Render a dedicated full-page 11x17 native inline vector L0 DOCTEMP sheet (P03, P04, P05, P06)."""
    inline_svg = load_inline_doctemp_svg(svg_filename, catalog_embed=catalog_embed)
    strip_parts: list[str] = []
    if db is not None and root_unit_id and doctemp_id:
        tt = solve_threattemp(db, root_unit_id, doctemp_id)
        top_hvts = " &middot; ".join(
            f"<strong>#{i} {_esc(h.short_label)}</strong> ({h.hvt_score:.0f})"
            for i, h in enumerate(tt.hvt_list[:3], 1)
        )
        ho_part = f" &bull; <strong>PL Handover:</strong> +{tt.pl_handover_km:.1f} km ATR Lock" if tt.pl_handover_km else ""
        strip_parts.append(
            f"<strong>DB1 Spacing:</strong> Depth {tt.effective_depth_km:.0f} km (BTG Rec {tt.obs_to_btg_recon_km:.1f}k / DTG +{tt.btg_to_dtg_recon_km:.0f}k){ho_part} "
            f"&bull; <strong>Top HVTs:</strong> {top_hvts}"
        )
    if extra_note_html:
        strip_parts.append(extra_note_html)

    footer_strip = ""
    if strip_parts:
        footer_strip = (
            '<div style="flex-shrink:0;margin-top:0.8mm;padding:1.0mm 2.2mm;'
            'background:#f8fafc;border:0.8pt solid #cbd5e1;border-left:3pt solid #1e3a8a;'
            'border-radius:3px;font-size:8.6pt;line-height:1.22;color:#0f172a;">'
            + " &nbsp;|&nbsp; ".join(strip_parts)
            + "</div>"
        )

    return f"""
    <div style="display:flex;flex-direction:column;flex:1;min-height:0;height:100%;">
      <div style="flex:1;min-height:0;width:100%;display:flex;align-items:center;justify-content:center;background:#ffffff;border:0.8pt solid #cbd5e1;border-radius:4px;padding:0.3mm;overflow:hidden;">
        {inline_svg}
      </div>
      {footer_strip}
    </div>
    """


def render_cover_story_flow_52p_html() -> str:
    """Render horizontal 6-Act BN S2/S3 Campaign Progression Flowchart for Cover P01 (28 Sheets / 56 Pages)."""
    acts = [
        ("blue", "ACT 0 · PRE-LD", "SH 1–14 (P01–P28)", "6 Laminated 2-Sided L0 DOCTEMPs (Def+Off), LiDAR/Doors, 96-Hr, 12-COA March/Accordion/Marey, T+0&rarr;T+4 &amp; E2."),
        ("red", "PH 1 · ECOA 2 / D+0", "SH 15–17 (P29–P34)", "ECOA 2 Whale (W1/S1) &amp; ECOA 1 D+0 Guard Hinge (M3)."),
        ("amber", "PH 2 · ECOA 1 (MLCOA)", "SH 18–22 (P35–P44)", "ECOA 1 Day-1 (W2/M1) &rarr; E1 Trigger &rarr; Day-2 (W3/M2)."),
        ("violet", "PH 3 · ECOA 3 (MDCOA)", "SH 23–24 (P45–P48)", "ECOA 2 vs 3 Trigger (E3) &rarr; 24th Tank CATK (L3)."),
        ("emerald", "PH 4 · ECOA 4 (SEQ)", "SH 25–26 (P49–P52)", "ECOA 4 Sequel: Granite Ridge (W5) &rarr; 12th MTZD (L2)."),
        ("slate dashed", "APPX · ECOA 1-IFV", "SH 27–28 (P53–P56)", "ECOA 1-IFV Variant: 111th BMP-3M Overmatch (W4/L1)."),
    ]
    nodes: list[str] = []
    for i, (cls, ttl, sheets, desc) in enumerate(acts):
        sep = ""
        if i == 5:
            sep = '<div class="story-arrow branch">&#8600; ALT</div>'
        elif i > 0:
            sep = '<div class="story-arrow">&rarr;</div>'
        nodes.append(
            f"{sep}"
            f'<div class="story-node {cls}">'
            f'  <div class="story-node-top"><strong>{ttl}</strong><span>{sheets}</span></div>'
            f'  <div class="story-node-desc">{desc}</div>'
            f'</div>'
        )
    return (
        '<div class="story-flow-card">'
        '  <div class="story-flow-hdr">CHRONOLOGICAL 6-ACT BN S2 / S3 CAMPAIGN PROGRESSION (HOW TO READ THIS 28-SHEET / 56-PAGE BOOK)</div>'
        f'  <div class="story-flow-row">{"".join(nodes)}</div>'
        '</div>'
    )


def render_cover_story_flow_48p_html() -> str:
    """Backward-compatible alias delegating to the 52-page (26-sheet) cover flow."""
    return render_cover_story_flow_52p_html()


def render_p12_v14_column_rulers_html(
    march_data: dict[str, Any],
    rulers_uri: str,
) -> str:
    """Render Sheet 6 Back (P12): Dedicated Full-Width Sandwiched Column Rulers (9.00pt eff) + 10-Row BN Timing + Barasu Fork."""
    meta = march_data.get("meta") or {}
    units = march_data.get("units") or []
    sc_op1 = (march_data.get("scenarios") or {}).get("OPORD_ECOA1") or {}
    sc_op2 = (march_data.get("scenarios") or {}).get("OPORD_ECOA2") or {}
    sc_ntc1 = (march_data.get("scenarios") or {}).get("NTC_ECOA1") or {}
    sp1 = (sc_op1.get("spacing") or {}).get("standard") or {}
    sp2 = (sc_op2.get("spacing") or {}).get("standard") or {}
    bn_t1 = sp1.get("bn_gate_timings") or {}
    bn_t2 = sp2.get("bn_gate_timings") or {}
    cs1 = sp1.get("column_stats_by_t") or []
    t_range = meta.get("t_min_range") or [-120, 480]
    dt_m = int(meta.get("dt_min") or 2)
    t_grid = list(range(int(t_range[0]), int(t_range[1]) + 1, max(1, dt_m)))

    def _stat_at(tm: float) -> dict[str, Any]:
        if not cs1:
            return {}
        idx = min(range(len(t_grid)), key=lambda i: abs(float(t_grid[i]) - tm))
        return cs1[min(idx, len(cs1) - 1)]

    c_hit = float(sc_op1.get("razish_or_whale_contact_min", 246.0) or 246.0)
    h0 = _stat_at(c_hit)
    t_end = _stat_at(c_hit + 106.0)
    op_warn = int(round(float(sc_op1.get("warning_lead_min", 160.0))))
    ntc_warn = int(round(float(sc_ntc1.get("warning_lead_min", 26.0))))
    warn_drop = int(round((1.0 - ntc_warn / max(1, op_warn)) * 100.0))

    tot_sys = int(meta.get("total_vehicles", 463))
    tot_gveh = int(meta.get("total_ground_vehicles", 414))
    n_serials = int(meta.get("serial_count", len(units)))
    lead_fr = float(h0.get("active_frontage_km", 4.2) or 4.2)
    dism_e1 = int(round(float(t_end.get("dismounted_squads", 81) or 81)))

    bn_groups: list[tuple[str, str, tuple[str, ...], str, str, str]] = [
        ("2nd REC BN (DTG)", "ADV 10/60", ("BN_2_REC",), "#0d9488", "1.9&times;", "1x DTG Co (~2-3 BRM-3K) + 4x Credo-M1 >=16.5&deg; crag OPs"),
        ("21st Recon Co & CSOP", "ADV 10/60", ("CO_21_REC",), "#0f766e", "1.9&times;", "1x BTG Co (~2 BRM-3K, 11 km GSR fans) + masked flank OPs"),
        ("211th APC (FSE) + Fwd CP", "ASLT &rarr; Dismt", ("BN_211_APC",), "#dc2626", "2.2&times;", "Lead FSE + BDE Fwd CP (3.8k rear); 2 plts seize K1 Razish MOUT"),
        ("21st Engr & AT Reserve", "ASLT Spt", ("CO_21_EN_AT",), "#b91c1c", "2.0&times;", "UMZ/IMR-3M + Kornet ATR locking Whale/Siberia flank"),
        ("212th APC BN (Main)", "ASLT &rarr; Dismt", ("BN_212_APC",), "#ea580c", "1.9&times;", "Lead Main Body behind Fwd CP; 108 fwd dismount squads (450-750m)"),
        ("21st FA/Zpk + AD/EW/TOC", "Sandwiched", ("BN_21_FA", "BN_21_AD_EW"), "#d97706", "2.4&times;", "Sandwiched core: PAA-1..3/6 (<=4.7&deg;), SA-17/Snow Drift, Dog Ear, Orlan/TOC"),
        ("213th APC BN (Trail)", "ASLT Depth", ("BN_213_APC",), "#e11d48", "2.4&times;", "Trail BN shielding enabler core -> Barasu/East Range depth"),
        ("214th Tank BN (CAR)", "CAR Coil", ("BN_214_TK",), "#7c3aed", "2.2&times;", "School Bus wadi coil -> wide Shtora wedge surge H+4:33 (+28m)"),
        ("24th Tank Maneuver (2E)", "TAA &rarr; 11.5k", ("BN_241_TK", "BN_242_TK", "BN_243_TK"), "#1d4ed8", "2.4&times;", "True 2E depth: 11.5k (ECOA1) / 17.7k (ECOA2), 0/36 <2.5k of 21st"),
        ("24th Mech + FA / AD (2E)", "PAA-4 Set", ("BN_24_MECH", "BN_24_SPT"), "#4338ca", "1.9&times;", "24th Mech Barasu + 24th FA PAA-4 (<=4.7&deg;) & SA-15 umbrella"),
    ]

    def _first_t(bids: tuple[str, ...], tmap: dict[str, Any], field: str) -> str:
        for b in bids:
            val = str((tmap.get(b) or {}).get(field, "")).strip()
            if val and val not in ("—", "--", "-"):
                return val
        return "—"

    bn_trs: list[str] = []
    for lbl, fmode, bids, col, comp_s, pir_s in bn_groups:
        grp = [u for u in units if str(u.get("bn_id", "")).upper() in bids]
        scnt = sum(int(u.get("veh_count", 0)) for u in grp)
        gcnt = sum(int(u["ground_veh_count"]) if u.get("ground_veh_count") is not None else int(u.get("veh_count", 0)) for u in grp)
        l_std = sum(float(u.get("standard_len_km", 0.0) or 0.0) for u in grp)
        l_disp = sum(float(u.get("dispersed_len_km", 0.0) or 0.0) for u in grp)
        t_ab = _first_t(bids, bn_t1, "alpha_bravo")
        t_bar = _first_t(bids, bn_t1, "barasu")
        t_gs = _first_t(bids, bn_t1, "granite_siberia")
        c1 = _first_t(bids, bn_t1, "contact")
        c2 = _first_t(bids, bn_t2, "contact")
        t_rw = f"{c1}/{c2}" if (c1 != "—" or c2 != "—") else "—"
        sv_txt = f"{scnt}({gcnt}g)" if scnt != gcnt else f"{scnt}"
        bn_trs.append(
            f"<tr>"
            f"<td style='white-space:nowrap;border-left:2.8pt solid {col};font-size:8.4pt;padding:0.42mm 1.1mm;'><strong>{_esc(lbl)}</strong></td>"
            f"<td style='white-space:nowrap;font-size:8.3pt;padding:0.42mm 1.0mm;'>{fmode}</td>"
            f"<td style='white-space:nowrap;text-align:center;font-size:8.4pt;padding:0.42mm 0.9mm;'><strong>{sv_txt}</strong></td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:8.3pt;padding:0.42mm 0.9mm;'>{l_std:.1f}/{l_disp:.1f}</td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:8.3pt;padding:0.42mm 0.9mm;'>{_esc(t_ab)}</td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:8.3pt;padding:0.42mm 0.9mm;'>{_esc(t_bar)}</td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:8.3pt;padding:0.42mm 0.9mm;'>{_esc(t_gs)}</td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:8.3pt;padding:0.42mm 0.9mm;'>{_esc(t_rw)}</td>"
            f"<td style='white-space:nowrap;text-align:center;color:#991b1b;font-weight:800;font-size:8.3pt;padding:0.42mm 0.9mm;'>{comp_s}</td>"
            f"<td style='font-size:8.3pt;padding:0.42mm 1.1mm;'>{pir_s}</td>"
            f"</tr>"
        )

    fork_rows = [
        ("NAI-1: Alpha/Bravo &amp; Barasu", "211th/212th APC + Engr turn SW onto MSR Granite (K6)", "Main APC/Engr bypass K6 Granite &amp; turn S/SE toward Siberia", "25&ndash;35 min"),
        ("NAI-2: Siberia Hinge &amp; E Range", "Recon screen only; 214th TK CAR coiled in School Bus draw", "&gt;30 APC/Tank + 214th wide wedge commit S toward Whale", "18&ndash;25 min"),
        ("NAI-3: 21st FA &amp; PAA-1..6", "21st FA occupies PAA-1..3 + Zoopark/Orlan/TOC north", "21st FA ALREADY set inside PAA-6 at H+4:12 Whale contact!", "20&ndash;30 min"),
        ("NAI-4: 24th Tank Follow-On", "11.5 km true 2E depth across Barasu/Granite + PAA-4", "17.7 km true 2E depth behind Siberia + PAA-4 &amp; PAA-6", "35&ndash;55 min"),
    ]
    fork_trs = "".join(
        f"<tr>"
        f"<td style='white-space:nowrap;font-size:8.5pt;padding:0.48mm 1.2mm;'><strong>{n}</strong></td>"
        f"<td style='font-size:8.5pt;padding:0.48mm 1.2mm;'>{e1}</td>"
        f"<td style='font-size:8.5pt;padding:0.48mm 1.2mm;'>{e2}</td>"
        f"<td style='white-space:nowrap;font-weight:800;color:#6d28d9;font-size:8.5pt;padding:0.48mm 1.1mm;'>{ld}</td>"
        f"</tr>"
        for n, e1, e2, ld in fork_rows
    )

    return f"""
    <div style="display:flex;flex-direction:column;gap:1.4mm;height:100%;min-height:0;">
      <div class="card amber" style="height:128mm;flex-shrink:0;padding:0.8mm 1.1mm;">
        <h2 style="font-size:9.6pt;">1. Full-Width Sandwiched Column Rulers &mdash; Dispersed (68.1 km) vs Standard (41.5 km) vs Defile Jam (15.4 km) [1:1 250-DPI, 9.0 pt Floor]</h2>
        <div class="img-frame" style="padding:0.15mm;"><img src="{rulers_uri}" alt="v14 Full-Width Sandwiched Column Rulers"/></div>
      </div>

      <div class="card" style="flex:1;min-height:0;padding:0.9mm 1.3mm;overflow:hidden;">
        <h2 style="font-size:9.2pt;">2. 10-Row Battalion &amp; Echelon March Timing Reference Matrix (TAA NORTH 11S NV 435 341 &mdash; {n_serials} DB Serials | {tot_sys} Sys / {tot_gveh}g)</h2>
        <table class="tbl-compact" style="font-size:8.3pt;">
          <thead>
            <tr>
              <th style="padding:0.5mm 1.1mm;">Battalion / Echelon</th>
              <th style="padding:0.5mm 1.0mm;">Posture</th>
              <th style="padding:0.5mm 0.9mm;text-align:center;">Sys</th>
              <th style="padding:0.5mm 0.9mm;text-align:center;">Std/Disp</th>
              <th style="padding:0.5mm 0.9mm;text-align:center;">Alpha/Br.</th>
              <th style="padding:0.5mm 0.9mm;text-align:center;">Barasu</th>
              <th style="padding:0.5mm 0.9mm;text-align:center;">Gran./Sib.</th>
              <th style="padding:0.5mm 0.9mm;text-align:center;">K1 / K4</th>
              <th style="padding:0.5mm 0.9mm;text-align:center;">Comp</th>
              <th style="padding:0.5mm 1.1mm;">v14 Sandwiched C2 / PAA / PIR Cue</th>
            </tr>
          </thead>
          <tbody>
            {''.join(bn_trs)}
            <tr style="background:#0f172a;color:#ffffff;font-weight:800;">
              <td colspan="2" style="color:#ffffff;border-color:#334155;font-size:8.4pt;padding:0.5mm 1.1mm;">TOTAL ({n_serials} SERIALS)</td>
              <td style="text-align:center;color:#fde68a;border-color:#334155;font-size:8.4pt;padding:0.5mm 0.9mm;">{tot_sys}({tot_gveh}g)</td>
              <td colspan="7" style="color:#e2e8f0;border-color:#334155;font-size:8.4pt;padding:0.5mm 1.1mm;">0.1&rarr;{lead_fr:.1f}k Front &nbsp;|&nbsp; {op_warn}m TAA vs {ntc_warn}m NTC (&minus;{warn_drop}%) &nbsp;|&nbsp; 11.5k / 17.7k 1E&rarr;2E Depth &nbsp;|&nbsp; {dism_e1}&ndash;108 Dismounts &nbsp;|&nbsp; 0% Masked &amp; 0/53 FA &gt;5&deg;</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="card-shaded violet" style="flex-shrink:0;padding:0.9mm 1.3mm;">
        <h2 style="font-size:9.2pt;">3. Barasu / Siberia ECOA 1 vs ECOA 2 Decision Fork Indicators (NAI-1&ndash;4)</h2>
        <table class="tbl-compact" style="font-size:8.5pt;">
          <thead>
            <tr><th style="width:20%;">Collection NAI</th><th style="width:34%;">ECOA 1: Central Corridor / Granite (MLCOA)</th><th style="width:34%;">ECOA 2: Whale Gap / Southern Branch</th><th style="width:12%;">S2 Lead</th></tr>
          </thead>
          <tbody>{fork_trs}</tbody>
        </table>
      </div>
    </div>
    """


def render_p13_v14_gate_accordion_html(
    march_data: dict[str, Any],
    accordion_uri: str,
) -> str:
    """Render Sheet 7 Front (P13): Dedicated Full-Width Gate-by-Gate Accordion Strip (9.20pt eff) + Complete C2/Radar Proximity Rationale."""
    sc_op1 = (march_data.get("scenarios") or {}).get("OPORD_ECOA1") or {}
    sc_ntc1 = (march_data.get("scenarios") or {}).get("NTC_ECOA1") or {}
    op_warn = int(round(float(sc_op1.get("warning_lead_min", 240.0) or 240.0)))
    ntc_warn = int(round(float(sc_ntc1.get("warning_lead_min", 62.0) or 62.0)))
    warn_drop = int(round(100.0 * (1.0 - ntc_warn / max(1.0, float(op_warn)))))
    c2_net = sc_op1.get("c2_sensor_network") or {}
    tethers = c2_net.get("tethers") or []
    tether_by_pair = {(t.get("from_id"), t.get("to_id")): t for t in tethers}

    def _t_dist(a: str, b: str, fb: str) -> str:
        t = tether_by_pair.get((a, b)) or tether_by_pair.get((b, a))
        if t and t.get("dist_km") is not None:
            return f"{float(t['dist_km']):.1f} km"
        return fb

    c2_rows = [
        ("BDE Fwd CP (R-149BMR)", "3.8 km rear", "Marches directly behind 211th FSE at Head of Main Body; deploys in masked wadi for forward VHF/LOS battle control."),
        ("BDE Main TOC / IFC (1V12)", "11.9 km rear", "Marches inside Sandwiched Enabler Core between 212th &amp; 213th BNs; locks 0% FLOT LOS wadi hide at depth."),
        ("Orlan-10 / Leer-3 GCS", f"{_t_dist('ORLAN_GCS_LEER3', 'BDE_MAIN_TOC_IFC', '1.7 km')} off TOC", "Close enough for rapid sensor-to-shooter relay into IFC, yet offset so Blue DF/counterfire homing on RF emitters misses Main TOC."),
        ("Zoopark-1M CBR Radar", f"{_t_dist('ZOOPARK_1M_CBR', 'BDE_MAIN_TOC_IFC', '4.0 km')} off IFC", "Requires open sky horizon (&le;5&deg; pad) to track incoming 155mm rounds; high-power RF counterfire magnet offset from TOC &amp; PAAs."),
        ("SA-17 Buk + Snow Drift TAR", f"{_t_dist('SNOW_DRIFT_TAR', 'SA17_BUK_S19P1', '1.0 km')} pair", "9.1 km deep Div umbrella protecting Main TOC/IFC &amp; occupied PAA-1..6 from Gray Eagle / deep fires."),
        ("Dog Ear C2 + Fwd SA-19", "6.5k &rarr; 3.7&ndash;5.0k", "Centralized 9S80M acquires air tracks from mid-depth and silently cues forward SA-19 / SA-18 so maneuver SHORAD keeps radars dark."),
        ("6&times; Credo-M1 Crag OPs", "&ge;16.5&deg; crags", "Dismounted GSR teams perched on steep crags (incl. Langford 755m &amp; Alvord S) above lower-spur BRM-3K CRPs (11 km GSR fans) to cue early fires."),
    ]
    c2_trs = "".join(
        f"<tr>"
        f"<td style='white-space:nowrap;font-size:8.4pt;padding:0.42mm 1.1mm;'><strong>{n}</strong></td>"
        f"<td class='mono' style='white-space:nowrap;color:#1d4ed8;font-weight:700;font-size:8.4pt;padding:0.42mm 1.0mm;'>{d}</td>"
        f"<td style='font-size:8.4pt;padding:0.42mm 1.1mm;'>{w}</td>"
        f"</tr>"
        for n, d, w in c2_rows
    )

    return f"""
    <div style="display:flex;flex-direction:column;gap:1.4mm;height:100%;min-height:0;">
      <div class="card red" style="height:171mm;flex-shrink:0;padding:0.8mm 1.1mm;">
        <h2 style="font-size:9.8pt;">1. Full-Width Horizontal Gate-by-Gate Order-of-March Accordion Strip (H+1:00 &rarr; H+5:30 | H+0:00 = 211th FSE LD | 0&ndash;52 km, 9.2 pt Floor)</h2>
        <div class="img-frame" style="padding:0.15mm;"><img src="{accordion_uri}" alt="v14 Full-Width Horizontal Gate-by-Gate Accordion Strip"/></div>
      </div>

      <div style="display:grid;grid-template-columns:1.55fr 1.0fr;gap:1.6mm;flex:1;min-height:0;">
        <div class="card-shaded blue" style="padding:0.9mm 1.3mm;overflow:hidden;">
          <h2 style="font-size:9.2pt;">2. Sandwiched C2 &harr; Sensor / Radar / ADA Proximity &amp; &ldquo;Why Here?&rdquo; Rationale</h2>
          <table class="tbl-compact" style="font-size:8.4pt;">
            <thead>
              <tr><th style="width:24%;">C2 / Sensor / ADA Node</th><th style="width:15%;">Offset</th><th style="width:61%;">S2 Survivability, Horizon &amp; Targeting Rationale</th></tr>
            </thead>
            <tbody>{c2_trs}</tbody>
          </table>
        </div>

        <div class="card-shaded amber" style="padding:0.9mm 1.3mm;display:flex;flex-direction:column;justify-content:space-between;">
          <div>
            <h2 style="font-size:9.2pt;">3. Standardized Recon Baseline &amp; Accordion Execution Rules</h2>
            <ul class="callout-list" style="font-size:8.6pt;line-height:1.26;">
              <li><strong>Standardized Recon Assumption:</strong> 1&times; DTG Recon Co (~2&ndash;3 BRM-3K, 10&ndash;18k fwd) + 1&times; BTG Recon Co (~2 BRM-3K, 5&ndash;10k) + BN Recon Plts (Credo-M1 on &ge;16.5&deg; crags).</li>
              <li><strong>Ruck-March Squeeze (H+2:00 / T+1):</strong> 9 blocks compress <strong>2.2&ndash;2.8&times;</strong> single-file at <strong>9.2&ndash;9.5 km/h</strong> inside &lt;200 m throats at <strong>Granite, Alpha &amp; Bravo</strong> &mdash; sandwiching <strong>Fwd CP, Main TOC/IFC, Orlan GCS &amp; SA-17</strong> inside the prime <strong>FASCAM / DPICM</strong> kill window.</li>
              <li><strong>Early Bowl Bloom &amp; 2-Bound PAAs:</strong> Units spread across 3 Leach Lake gaps (10.6k) and immediately bloom inside <strong>Barasu Bowl</strong> while <strong>251st FA</strong> leapfrogs <strong>PAA-5 &rarr; PAA-3</strong> and <strong>24th FA</strong> sets <strong>PAA-4</strong> (<strong>10.5 km ECOA 1 / 17+ km ECOA 2</strong> true 1E&rarr;2E depth).</li>
            </ul>
          </div>
          <div style="margin-top:0.8mm;padding:0.8mm 1.2mm;background:#0f172a;color:#f8fafc;border-radius:3px;font-size:8.4pt;line-height:1.2;">
            <strong style="color:#fde68a;">FLIP TO SHEET 9 BACK (P18):</strong> Full-Page Dual-Scenario Marey ({op_warn}m TAA vs {ntc_warn}m NTC, &minus;{warn_drop}%) &rarr; <strong>Sheets 10&ndash;11 (P19&ndash;P22):</strong> T+0&rarr;T+4 Clock.
          </div>
        </div>
      </div>
    </div>
    """
