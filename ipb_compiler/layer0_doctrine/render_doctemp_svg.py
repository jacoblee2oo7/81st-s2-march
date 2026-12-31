"""Pure Vector White-Sheet SVG Renderer for Layer-0 DOCTEMPs & 3-Stage Order-of-March (Zero Terrain).

Sprint v15 Two-Layer Doctrinal Vector Edition:
- Layer A (Unit Symbology): 100% official MIL-STD-2525D (`milsymbol` v3.0.6 compiled 20-digit SIDCs)
  via `milstd2525d_library.render_2525d_symbol` — uniform Hostile Red affiliation (#C81E1E / #FEE2E2),
  genuine HQ extended flagpole staffs (`BDE_HQ_FWD`, `BDE_HQ_MAIN`, `BN_HQ_MECH`, `BN_HQ_ARMOR`),
  zero hand-coded symbol approximations, zero text inside unit icons.
- Layer B (Tactical Control Measures & Mission Tasks): 100% authentic FM 1-02.2 / ATP 3-90.8 pure-vector
  graphics via `fm1022_graphics.py` — enclosed BP goose-eggs w/ front echelon break + Limits of Fire,
  irregular EA kidneys, boxless '+' TRPs, hollow double-line Blue/Red Main & Supporting Axes and curved
  dashed CATK, green horned-minefield strips + '>===<' bait lane funnels, DISRUPT/FIX/TURN/BLOCK/SCREEN/
  GUARD/BOUND_DISPLACE graphics, continuous '--- || ---' lateral boundaries, all-caps Phase Lines,
  5-point star Decision Points, and organic Assembly Area / CAR Coils.
- Print & Embedding Invariants:
  - 11x17 landscape-matched viewBoxes (1660x964 for P03 Order-of-March; 1620x936 for P04-P06 & Attack)
  - Strict >= 13.2px SVG font floor (>= 9.3 pt printed at full-page 11x17)
  - Globally unique <defs> IDs per SVG, 0 preserveAspectRatio="none", 0 '...' truncation ellipses
  - Crisp unboxed haloed cartography (paint-order="stroke"), zero PowerPoint battalion UI cards
"""

from __future__ import annotations

import json
import math
import re
import textwrap
from html import escape
from pathlib import Path
from typing import Any

from ipb_compiler.contracts import (
    AdaptationPhase,
    ContactForm,
    DOCTEMPRole,
    EffectiveRuleSet,
    ForceProfileId,
    PrepState,
    RoleTrait,
)
from ipb_compiler.layer0_doctrine.fm1022_graphics import (
    HOSTILE_RED,
    HOSTILE_RED_DARK,
    OBSTACLE_GREEN,
    draw_assembly_area,
    draw_axis_of_advance,
    draw_battle_position,
    draw_complex_battle_position,
    draw_decision_point,
    draw_engagement_area,
    draw_minefield_strip,
    draw_obstacle_or_task,
    draw_pel_box,
    draw_phase_line,
    draw_trp,
    draw_unit_boundary,
    draw_wp_withdraw_arrow,
)
from ipb_compiler.layer0_doctrine.milstd2525d_library import (
    get_symbol_metrics,
    get_symbol_spec,
    render_2525d_symbol,
)

DATA_DIR = Path(__file__).resolve().parent / "data"

_FONT_STACK = "-apple-system, BlinkMacSystemFont, 'Inter', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
_MONO_STACK = "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"

_CONTACT_BADGE: dict[ContactForm, tuple[str, str]] = {
    ContactForm.VISUAL_RECON: ("V", "#b45309"),
    ContactForm.ELECTROMAGNETIC: ("EW", "#7c3aed"),
    ContactForm.OBSTACLE: ("OB", "#15803d"),
    ContactForm.INDIRECT: ("IF", "#b91c1c"),
    ContactForm.DIRECT: ("DF", "#dc2626"),
    ContactForm.AIR_ADA: ("AD", "#0369a1"),
    ContactForm.URBAN_CIVIL: ("UR", "#475569"),
    ContactForm.CBRN: ("CB", "#a16207"),
}

_CONTACT_DISPLAY: dict[ContactForm, str] = {
    ContactForm.VISUAL_RECON: "Visual Recon",
    ContactForm.ELECTROMAGNETIC: "Electromagnetic",
    ContactForm.OBSTACLE: "Obstacle",
    ContactForm.INDIRECT: "Indirect",
    ContactForm.DIRECT: "Direct",
    ContactForm.AIR_ADA: "Air / ADA",
    ContactForm.URBAN_CIVIL: "Urban / Civil",
    ContactForm.CBRN: "CBRN",
}

_DEFAULT_C2_ARCHITECTURE: dict[str, Any] = {
    "recon_baseline": "1x DTG Recon Co (~2-3 BRM-3K) + 1x BTG Recon Co (~2 BRM-3K) + BN Recon Plts (Credo-M1)",
    "role_display_overrides": {},
    "enabler_nodes": [
        {
            "id": "e_zoopark",
            "label": "ZOOPARK-1M CBR",
            "sys": "3-6 km fwd/lat of IFC",
            "echelon": "plt",
            "functional_group": "radar",
            "contact_forms": ["ELECTROMAGNETIC", "INDIRECT"],
            "km_plot": 6.4,
            "lat_plot": 0.84,
        },
        {
            "id": "e_dog_ear",
            "label": "DOG EAR (BDE AD C2)",
            "sys": "9S80M (4-10 km silent cue)",
            "echelon": "plt",
            "functional_group": "ada",
            "contact_forms": ["AIR_ADA", "ELECTROMAGNETIC"],
            "km_plot": 6.4,
            "lat_plot": 0.16,
        },
        {
            "id": "e_sa17_sd",
            "label": "SA-17 / SNOW DRIFT (DIV)",
            "sys": "Buk-M2 + 9S18M1 (6-12 km)",
            "echelon": "bty",
            "functional_group": "ada_div",
            "contact_forms": ["AIR_ADA"],
            "km_plot": 10.6,
            "lat_plot": 0.16,
        },
    ],
    "proximity_tethers": [],
    "why_notes": [
        {
            "tag": "ORLAN GCS <-> TOC/IFC (1-3 km)",
            "color": "#7c3aed",
            "text": "Fast targeting relay into IFC while keeping GCS RF signature off Main TOC.",
        },
        {
            "tag": "ZOOPARK-1M <-> IFC (3-6 km)",
            "color": "#0369a1",
            "text": "Open sky horizon (<=5 deg) for ballistic tracking; counterfire magnet offset from TOC/PAAs.",
        },
        {
            "tag": "SA-17/SNOW DRIFT (6-12 km) vs SA-19 (1-5 km)",
            "color": "#0284c7",
            "text": "Div Buk+TAR shields rear TOC/PAAs while organic SA-19 pushes forward with maneuver.",
        },
        {
            "tag": "DOG EAR (4-10 km) + CREDO-M1/BRM-3K",
            "color": "#0e7490",
            "text": "Dog Ear silently cues forward SA-19/18/24; Credo-M1 crag OPs & BRM-3K screen forward.",
        },
    ],
}

_UNIT_ID_HUMANIZER: dict[str, str] = {
    "u1_dtg_op": "DTG Recon",
    "u1_dtg_rec": "DTG Recon",
    "u2_csop": "CSOP Screen",
    "u2_n_screen": "N. Corridor Screen",
    "u2_ambush_bp1": "BP-1 Delay Co",
    "u2_crp_fd": "Forward Det (FD)",
    "u2_feint_south": "Feint Det (S)",
    "u3_disrupt": "Disruption Co",
    "u3_guard": "Guard Co",
    "u3_bound_bp2": "BP-2 Bound Co",
    "u3_fixing": "Fixing Force",
    "u3_det_north": "Bypass Det (N)",
    "u4_eng_belt": "MOD Engineer",
    "u4_rear_guard": "Rear Alt BP",
    "u4_atr_defile": "ATGM Overwatch",
    "u4_assault": "Assault Force",
    "u4_det_center": "Assault Det (C)",
    "u5_mdf_north": "MDF North",
    "u5_atr_handover": "MBZ ATGM",
    "u5_spoiling_car": "Spoiling CATK",
    "u5_exploit": "Exploitation Force",
    "u5_reserve": "Mobile Reserve",
    "u6_mdf_south": "MDF South",
    "u6_mortar": "120mm Mortars",
    "u7_atr": "ATGM Overwatch",
    "u8_car": "TK Co CAR",
    "u12_arty": "152mm FA Bn",
}


def _humanize_dp_text(text: str, roles: tuple[DOCTEMPRole, ...]) -> str:
    """Replace any internal compiler role ID (u[0-9]+_[a-z0-9_]+) with crisp tactical prose."""
    cleaned = re.sub(r"\s*\(\s*u\d+_[a-z0-9_]+\s*\)", "", text)
    role_map = {r.id: _UNIT_ID_HUMANIZER.get(r.id, r.label.title()) for r in roles}

    def _sub(m: re.Match[str]) -> str:
        tok = m.group(0)
        return _UNIT_ID_HUMANIZER.get(tok, role_map.get(tok, tok.replace("_", " ").title()))

    return re.sub(r"\bu\d+_[a-z0-9_]+\b", _sub, cleaned)


def _slugify(raw: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", raw.lower()).strip("_")


def _wrap_lines_clean(text: str, width: int, max_lines: int = 4) -> list[str]:
    """Word-wrap text cleanly WITHOUT emitting '...' truncation ellipses."""
    words = text.strip().split()
    lines = textwrap.wrap(" ".join(words), width=width, break_long_words=False, break_on_hyphens=False)
    if len(lines) <= max_lines:
        return lines
    # Gently widen wrap budget so complete clause fits without ellipses
    for w_try in range(width + 2, width + 18, 2):
        lines2 = textwrap.wrap(" ".join(words), width=w_try, break_long_words=False, break_on_hyphens=False)
        if len(lines2) <= max_lines:
            return lines2
    return lines[:max_lines]


def _halo_text(
    x: float,
    y: float,
    text: str,
    *,
    fill: str = "#0f172a",
    font_size: float = 13.6,
    font_weight: int = 800,
    anchor: str = "middle",
    mono: bool = False,
    halo_w: float = 4.2,
    letter_spacing: float = 0.0,
) -> str:
    """Crisp unboxed map typography with white paint-order outer halo (strict >= 13.2px)."""
    if not text or not text.strip():
        return ""
    fs = max(13.2, float(font_size))
    fam = _MONO_STACK if mono else _FONT_STACK
    ls = f' letter-spacing="{letter_spacing:.2f}"' if letter_spacing else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" '
        f'font-family="{fam}" font-size="{fs:.1f}" font-weight="{font_weight}" '
        f'fill="{fill}" stroke="#ffffff" stroke-width="{halo_w:.1f}" '
        f'paint-order="stroke" stroke-linejoin="round"{ls}>{escape(text)}</text>'
    )


def _draw_unit_with_halo_label(
    parts: list[str],
    symbol_key: str,
    cx: float,
    cy: float,
    title: str,
    sub: str = "",
    *,
    size_px: float = 36.0,
    dashed: bool = False,
    label_pos: str = "auto",
    title_col: str = "#0f172a",
    sub_col: str = "#334155",
    dx_label: float = 0.0,
    dy_label: float = 0.0,
    title_fs: float = 13.6,
    sub_fs: float = 13.2,
    prefix: str = "",
) -> None:
    """Render an official MIL-STD-2525D unit symbol + unboxed white-haloed label.

    For HQ symbols (`is_hq=True`), `label_pos="auto"` automatically places the text
    cleanly to the RIGHT of the diamond/flagpole staff so the extended HQ flagpole
    never pierces the text.
    """
    parts.append(
        render_2525d_symbol(
            symbol_key,
            cx,
            cy,
            size_px=size_px,
            unique_prefix=prefix,
            dashed=dashed,
        )
    )
    if not title and not sub:
        return

    spec = get_symbol_spec(symbol_key)
    met = get_symbol_metrics(symbol_key, size_px=size_px)
    pos = label_pos.lower().strip()
    if pos == "auto":
        pos = "right" if spec["is_hq"] else "bottom"

    if pos == "right":
        lx = cx + met["frame_half_w"] + 7.5 + dx_label
        ly = cy + (0.0 if not sub else -5.5) + dy_label
        anc = "start"
    elif pos == "left":
        lx = cx - met["frame_half_w"] - 7.5 + dx_label
        ly = cy + (0.0 if not sub else -5.5) + dy_label
        anc = "end"
    elif pos == "top":
        lx = cx + dx_label
        ly = cy + met["dy0"] - (20.0 if sub else 6.0) + dy_label
        anc = "middle"
    elif pos == "below_right_staff":
        # Cleanly tucked right of the descending left-edge HQ flagpole staff
        lx = cx - met["frame_half_w"] + 10.0 + dx_label
        ly = cy + met["frame_half_h"] + 15.5 + dy_label
        anc = "start"
    else:  # "bottom"
        lx = cx + dx_label
        ly = cy + met["frame_half_h"] + 16.0 + dy_label
        anc = "middle"

    if title:
        parts.append(_halo_text(lx, ly, title, fill=title_col, font_size=title_fs, font_weight=800, anchor=anc))
    if sub:
        parts.append(
            _halo_text(lx, ly + sub_fs + 3.0, sub, fill=sub_col, font_size=sub_fs, font_weight=600, anchor=anc, halo_w=3.8)
        )


def _resolve_2525d_key(
    node_id: str,
    label: str,
    functional_group: str,
    echelon: str,
    preferred_system_key: str = "",
    force_profile: ForceProfileId | None = None,
) -> str:
    """Map any DOCTEMP role or enabler node to its exact verified MIL-STD-2525D SIDC key."""
    nid = node_id.lower()
    lbl = label.upper()
    fg = functional_group.lower()
    ech = echelon.lower().strip()
    sk = preferred_system_key.lower()

    # Exact high-value enabler & HQ mappings first
    if "ZOOPARK" in lbl or nid == "e_zoopark" or fg == "radar":
        return "RADAR_CBR_PLT"
    if "DOG EAR" in lbl or nid == "e_dog_ear":
        return "RADAR_AD_PLT"
    if "CREDO" in lbl and ("GSR" in lbl or "CRAG" in lbl or nid == "u2_n_screen"):
        return "RADAR_GSR_SQD"
    if "SA-17" in lbl or "SNOW DRIFT" in lbl or nid == "e_sa17_sd" or fg == "ada_div":
        return "ADA_SAM_BTY"
    if "SA-19" in lbl or fg == "ada":
        return "ADA_SHORAD_BTY" if ech in ("bty", "co") else "ADA_SHORAD_PLT"
    if "ORLAN" in lbl or "LEER" in lbl or fg == "ew":
        return "EW_CO" if ech == "co" else "EW_PLT"
    if "FWD CP" in lbl or "FORWARD CP" in lbl:
        return "BDE_HQ_FWD"
    if "TOC" in lbl or "IFC" in lbl or fg == "toc":
        return "BDE_HQ_MAIN"
    if "MRL" in lbl or "BM-21" in lbl:
        return "MRL_BN" if ech == "bn" else "MRL_BTY"
    if "MTR" in lbl or "MORTAR" in lbl or fg == "mortar":
        return "MORTAR_PLT" if ech == "plt" else "MORTAR_BTY"
    if fg == "fires" or "FA " in lbl or "ARTY" in lbl or "FIRE GROUP" in lbl or "PAA" in lbl:
        return "FA_BN" if ech in ("bn", "btg") else "FA_BTY"
    if fg == "eng" or "ENGR" in lbl or "MOD" in lbl:
        return "ENGINEER_PLT" if ech == "plt" else "ENGINEER_CO"
    if fg == "atr" or "ATGM" in lbl or "KORNET" in lbl:
        return "ATGM_CO" if ech == "co" else "ATGM_PLT"
    if fg == "dtg" or "BRM-3K" in lbl or "RECON" in lbl or sk == "recon":
        if "BRM-3K" in lbl or "DTG" in lbl or "BTG REC" in lbl:
            return "ARMOR_RECON_BN" if ech == "bn" else "ARMOR_RECON_CO"
        return "RECON_CO" if ech == "co" else "RECON_PLT"
    if fg == "car" or "TANK" in lbl or "TK" in lbl or "ARMOR" in lbl or sk == "tank":
        if force_profile == ForceProfileId.MTZD and "TANK" not in lbl and sk != "tank":
            return "MOTORIZED_INF_CO"
        return "ARMOR_BN" if ech in ("bn", "btg") else "ARMOR_CO"

    # Maneuver infantry variants by force profile & echelon
    if force_profile == ForceProfileId.MTZD:
        return "MOTORIZED_INF_BN" if ech in ("bn", "btg") else "MOTORIZED_INF_CO"
    if force_profile == ForceProfileId.MECH_APC:
        return "MECH_APC_BN" if ech in ("bn", "btg") else "MECH_APC_CO"
    if ech == "plt":
        return "MECH_INF_PLT"
    return "MECH_INF_BN" if ech in ("bn", "btg") else "MECH_INF_CO"


def _load_c2_arch_for_doctemp(doctemp_id: str) -> dict[str, Any]:
    """Load optional v13/v14 c2_sensor_ada_architecture metadata from the DOCTEMP JSON."""
    doctemps_dir = DATA_DIR / "doctemps"
    if doctemps_dir.exists():
        for p in sorted(doctemps_dir.glob("*.json")):
            try:
                raw = json.loads(p.read_text())
            except Exception:
                continue
            if raw.get("id") == doctemp_id and isinstance(raw.get("c2_sensor_ada_architecture"), dict):
                return raw["c2_sensor_ada_architecture"]
    return _DEFAULT_C2_ARCHITECTURE


def _estimate_label_width(title: str, sub: str) -> float:
    w_title = len(title) * 8.1 + 14.0
    w_sub = len(sub) * 7.2 + 14.0
    return float(max(134, min(232, int(round(max(w_title, w_sub))))))


def _resolve_node_boxes(
    nodes: list[dict[str, Any]],
    keepouts: list[tuple[float, float, float, float]],
    x0: float,
    y0: float,
    box_w: float,
    box_h: float,
    *,
    size_px: float = 36.0,
) -> dict[str, tuple[float, float]]:
    """Deterministic AABB repulsion solver sized to exact MIL-STD-2525D metrics + halo labels."""
    pos: dict[str, list[float]] = {n["id"]: [float(n["x"]), float(n["y"])] for n in nodes}
    meta: dict[str, dict[str, Any]] = {n["id"]: n for n in nodes}

    def _bbox(nid: str, x: float, y: float) -> tuple[float, float, float, float]:
        n = meta[nid]
        sym_key = n["sym_key"]
        spec = get_symbol_spec(sym_key)
        m = get_symbol_metrics(sym_key, size_px=size_px)
        lw = n["label_w"]
        if spec["is_hq"]:
            # HQ flagpole drops left; unboxed label sits cleanly below-right of staff
            x1 = x + m["dx0"] - 4.0
            y1 = y + m["dy0"] - 4.0
            x2 = max(x + m["dx1"] + 6.0, x - m["frame_half_w"] + 10.0 + lw)
            y2 = max(y + m["dy1"] + 4.0, y + m["frame_half_h"] + 42.0)
            return (x1, y1, x2, y2)
        hw = max(lw * 0.5, m["frame_half_w"] + 4.0)
        badge_reach = m["frame_half_w"] + 5.0 + 31.0 * min(2, len(n["contact_forms"]))
        right_ext = max(hw, badge_reach)
        return (x - hw - 4.0, y + m["dy0"] - 4.0, x + right_ext + 4.0, y + m["frame_half_h"] + 44.0)

    def _clamp(nid: str, x: float, y: float) -> tuple[float, float]:
        bx1, by1, bx2, by2 = _bbox(nid, x, y)
        dx_l = x - bx1
        dx_r = bx2 - x
        dy_t = y - by1
        dy_b = by2 - y
        cx = max(x0 + dx_l + 6.0, min(x0 + box_w - dx_r - 6.0, x))
        cy = max(y0 + dy_t + 36.0, min(y0 + box_h - dy_b - 10.0, y))
        return cx, cy

    ids = [n["id"] for n in nodes]
    for nid in ids:
        cx, cy = _clamp(nid, pos[nid][0], pos[nid][1])
        pos[nid] = [cx, cy]

    for _ in range(160):
        moved = False
        for nid in ids:
            nx1, ny1, nx2, ny2 = _bbox(nid, pos[nid][0], pos[nid][1])
            for kx1, ky1, kx2, ky2 in keepouts:
                ox = min(nx2, kx2) - max(nx1, kx1)
                oy = min(ny2, ky2) - max(ny1, ky1)
                if ox > 0.0 and oy > 0.0:
                    moved = True
                    kcx, kcy = 0.5 * (kx1 + kx2), 0.5 * (ky1 + ky2)
                    if oy <= ox:
                        sgn = 1.0 if pos[nid][1] >= kcy else -1.0
                        pos[nid][1] += sgn * (oy + 6.0)
                    else:
                        sgn = 1.0 if pos[nid][0] >= kcx else -1.0
                        pos[nid][0] += sgn * (ox + 6.0)
                    pos[nid][0], pos[nid][1] = _clamp(nid, pos[nid][0], pos[nid][1])
                    nx1, ny1, nx2, ny2 = _bbox(nid, pos[nid][0], pos[nid][1])

        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = ids[i], ids[j]
                ax1, ay1, ax2, ay2 = _bbox(a, pos[a][0], pos[a][1])
                bx1, by1, bx2, by2 = _bbox(b, pos[b][0], pos[b][1])
                ox = min(ax2, bx2) - max(ax1, bx1)
                oy = min(ay2, by2) - max(ay1, by1)
                if ox > -5.0 and oy > -6.0:
                    moved = True
                    if oy <= ox * 1.25:
                        dy = pos[b][1] - pos[a][1]
                        sgn = 1.0 if dy >= 0 else -1.0
                        shift = (oy + 9.0) * 0.52
                        pos[a][1] -= sgn * shift
                        pos[b][1] += sgn * shift
                    else:
                        dx = pos[b][0] - pos[a][0]
                        sgn = 1.0 if dx >= 0 else -1.0
                        shift = (ox + 9.0) * 0.52
                        pos[a][0] -= sgn * shift
                        pos[b][0] += sgn * shift
                    pos[a][0], pos[a][1] = _clamp(a, pos[a][0], pos[a][1])
                    pos[b][0], pos[b][1] = _clamp(b, pos[b][0], pos[b][1])

        if not moved:
            break

    return {nid: (round(xy[0], 1), round(xy[1], 1)) for nid, xy in pos.items()}


def _air_uav_orbit_graphic(
    cx: float,
    cy: float,
    title: str,
    sub: str = "",
    *,
    rx: float = 60.0,
    ry: float = 19.0,
    size_px: float = 27.0,
    prefix: str = "",
) -> str:
    """Airborne Hostile Air UAV orbit using authentic MIL-STD-2525D Air-domain UAV_AIR_HOSTILE frame.

    The 2-line purple callout is anchored cleanly BELOW the dashed orbit oval (`cy + ry + 14.5`)
    so the dashed orbit stroke never intersects any label glyph.
    """
    parts = [
        '<g class="fm1022-uav-air-orbit">',
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="#f5f3ff" fill-opacity="0.58" '
        f'stroke="#7c3aed" stroke-width="1.9" stroke-dasharray="6 4"/>',
        render_2525d_symbol("UAV_AIR_HOSTILE", cx, cy + 1.5, size_px=size_px, unique_prefix=prefix),
        _halo_text(cx, cy + ry + 14.5, title, fill="#5b21b6", font_size=13.2, font_weight=800, halo_w=4.0),
    ]
    if sub:
        parts.append(_halo_text(cx, cy + ry + 29.0, sub, fill="#6d28d9", font_size=13.2, font_weight=600, halo_w=3.8))
    parts.append("</g>")
    return "\n".join(parts)


def _draw_true_km_grid_and_calipers(
    parts: list[str],
    *,
    grid_x0: float,
    grid_y0: float,
    km_x_min: int,
    km_x_max: int,
    km_y_max: int,
    px_per_km: float,
    left_caliper_label: str,
    right_caliper_label: str,
    sz_y1_km: float,
    sz_y2_km: float,
    skip_x_kms: tuple[int, ...] = (0,),
) -> None:
    """Render true 1:1 square-kilometer cartographic grid, E-W & N-S km rulers, and vertical Frontage Calipers."""
    grid_w = (km_x_max - km_x_min) * px_per_km
    grid_h = km_y_max * px_per_km
    grid_x1 = grid_x0 + grid_w
    grid_y1 = grid_y0 + grid_h

    # 1. Faint 1 km minor & 2 km major gridlines (100% square 1x1 km cells behind all tactical graphics!)
    parts.append('<g class="true-1to1-km-grid">')
    for x_km in range(km_x_min, km_x_max + 1):
        gx = grid_x0 + (x_km - km_x_min) * px_per_km
        if x_km not in (km_x_min, km_x_max) and x_km not in skip_x_kms:
            is_maj = (x_km % 2 == 0)
            if is_maj:
                parts.append(
                    f'<line x1="{gx:.1f}" y1="{grid_y0:.1f}" x2="{gx:.1f}" y2="{grid_y1:.1f}" '
                    f'stroke="#94a3b8" stroke-width="0.95" stroke-opacity="0.42" stroke-dasharray="4 4"/>'
                )
            else:
                parts.append(
                    f'<line x1="{gx:.1f}" y1="{grid_y0:.1f}" x2="{gx:.1f}" y2="{grid_y1:.1f}" '
                    f'stroke="#cbd5e1" stroke-width="0.7" stroke-opacity="0.46"/>'
                )
        if x_km % 2 == 0:
            anc = "start" if x_km == km_x_min else ("end" if x_km == km_x_max else "middle")
            tx = gx + 2.0 if x_km == km_x_min else (gx - 2.0 if x_km == km_x_max else gx)
            lbl = f"{x_km:+d} km" if x_km in (km_x_min, 0, km_x_max) else f"{x_km:+d}k"
            parts.append(
                f'<text x="{tx:.1f}" y="{grid_y1+20.5:.1f}" text-anchor="{anc}" font-family="{_MONO_STACK}" '
                f'font-size="13.2" font-weight="{"800" if x_km==0 else "700"}" '
                f'fill="{"#b91c1c" if x_km==0 else "#475569"}">{lbl}</text>'
            )

    for y_km in range(0, km_y_max + 1):
        gy = grid_y0 + y_km * px_per_km
        if 0 < y_km < km_y_max:
            is_maj = (y_km % 2 == 0)
            if is_maj:
                parts.append(
                    f'<line x1="{grid_x0:.1f}" y1="{gy:.1f}" x2="{grid_x1:.1f}" y2="{gy:.1f}" '
                    f'stroke="#94a3b8" stroke-width="0.95" stroke-opacity="0.42" stroke-dasharray="4 4"/>'
                )
            else:
                parts.append(
                    f'<line x1="{grid_x0:.1f}" y1="{gy:.1f}" x2="{grid_x1:.1f}" y2="{gy:.1f}" '
                    f'stroke="#cbd5e1" stroke-width="0.7" stroke-opacity="0.46"/>'
                )
        if y_km % 2 == 0:
            # Crisp N-S km tick & label cleanly in the left ruler gutter
            parts.append(f'<line x1="{grid_x0-5:.1f}" y1="{gy:.1f}" x2="{grid_x0:.1f}" y2="{gy:.1f}" stroke="#64748b" stroke-width="1.2"/>')
            parts.append(
                f'<text x="{grid_x0-8:.1f}" y="{gy+4.4:.1f}" text-anchor="end" font-family="{_MONO_STACK}" '
                f'font-size="13.2" font-weight="700" fill="#475569">{y_km}k</text>'
            )
    parts.append("</g>")

    # 2. Left Vertical Frontage Caliper (DZ / BZ outer frontage across full N-S span)
    lx_c = 15.0
    cy_l = 0.5 * (grid_y0 + grid_y1)
    l_ko_h = min(grid_h - 48.0, len(left_caliper_label) * 8.1 + 18.0)
    parts.append('<g class="frontage-caliper-left">')
    parts.append(f'<line x1="{lx_c-5:.1f}" y1="{grid_y0:.1f}" x2="{lx_c+6:.1f}" y2="{grid_y0:.1f}" stroke="#475569" stroke-width="1.6"/>')
    parts.append(f'<line x1="{lx_c-5:.1f}" y1="{grid_y1:.1f}" x2="{lx_c+6:.1f}" y2="{grid_y1:.1f}" stroke="#475569" stroke-width="1.6"/>')
    parts.append(f'<line x1="{lx_c:.1f}" y1="{grid_y0+4:.1f}" x2="{lx_c:.1f}" y2="{grid_y1-4:.1f}" stroke="#64748b" stroke-width="1.5" stroke-dasharray="5 3"/>')
    parts.append(f'<polygon points="{lx_c:.1f},{grid_y0+1:.1f} {lx_c-4:.1f},{grid_y0+10:.1f} {lx_c+4:.1f},{grid_y0+10:.1f}" fill="#475569"/>')
    parts.append(f'<polygon points="{lx_c:.1f},{grid_y1-1:.1f} {lx_c-4:.1f},{grid_y1-10:.1f} {lx_c+4:.1f},{grid_y1-10:.1f}" fill="#475569"/>')
    parts.append(f'<rect x="{lx_c-8.0:.1f}" y="{cy_l-l_ko_h*0.5:.1f}" width="16.0" height="{l_ko_h:.1f}" rx="2" fill="#FFFFFF"/>')
    parts.append(
        f'<text x="{lx_c+4.5:.1f}" y="{cy_l:.1f}" transform="rotate(-90 {lx_c+4.5:.1f} {cy_l:.1f})" '
        f'text-anchor="middle" font-family="{_MONO_STACK}" font-size="13.2" font-weight="800" '
        f'fill="#334155" stroke="#FFFFFF" stroke-width="5" stroke-linejoin="round" paint-order="stroke">{escape(left_caliper_label)}</text>'
    )
    parts.append("</g>")

    # 3. Right Vertical Tapered SZ Frontage Caliper (visibly inset to exact SZ Core km span!)
    rx_c = grid_x1 + 28.0
    ry1 = grid_y0 + sz_y1_km * px_per_km
    ry2 = grid_y0 + sz_y2_km * px_per_km
    cy_r = 0.5 * (ry1 + ry2)
    r_ko_h = min((ry2 - ry1) - 44.0, len(right_caliper_label) * 8.1 + 18.0)
    parts.append('<g class="frontage-caliper-right">')
    parts.append(f'<line x1="{rx_c-7:.1f}" y1="{ry1:.1f}" x2="{rx_c+6:.1f}" y2="{ry1:.1f}" stroke="#0284c7" stroke-width="1.7"/>')
    parts.append(f'<line x1="{rx_c-7:.1f}" y1="{ry2:.1f}" x2="{rx_c+6:.1f}" y2="{ry2:.1f}" stroke="#0284c7" stroke-width="1.7"/>')
    parts.append(f'<line x1="{rx_c:.1f}" y1="{ry1+4:.1f}" x2="{rx_c:.1f}" y2="{ry2-4:.1f}" stroke="#0284c7" stroke-width="1.6" stroke-dasharray="5 3"/>')
    parts.append(f'<polygon points="{rx_c:.1f},{ry1+1:.1f} {rx_c-4:.1f},{ry1+10:.1f} {rx_c+4:.1f},{ry1+10:.1f}" fill="#0284c7"/>')
    parts.append(f'<polygon points="{rx_c:.1f},{ry2-1:.1f} {rx_c-4:.1f},{ry2-10:.1f} {rx_c+4:.1f},{ry2-10:.1f}" fill="#0284c7"/>')
    parts.append(f'<rect x="{rx_c-8.0:.1f}" y="{cy_r-r_ko_h*0.5:.1f}" width="16.0" height="{r_ko_h:.1f}" rx="2" fill="#FFFFFF"/>')
    parts.append(
        f'<text x="{rx_c+4.5:.1f}" y="{cy_r:.1f}" transform="rotate(-90 {rx_c+4.5:.1f} {cy_r:.1f})" '
        f'text-anchor="middle" font-family="{_MONO_STACK}" font-size="13.2" font-weight="800" '
        f'fill="#0369a1" stroke="#FFFFFF" stroke-width="5" stroke-linejoin="round" paint-order="stroke">{escape(right_caliper_label)}</text>'
    )
    parts.append("</g>")


def _draw_fullbleed_bottom_legend_bar(
    parts: list[str],
    *,
    x0: float = 56.0,
    y_bar: float = 890.0,
    bar_w: float = 1508.0,
    slug: str = "dt",
    mode: str = "DEFENSE",
) -> None:
    """Sleek single-row FM 1-02.2 bottom control legend strip + 1:1 km grid scale badge for Sprint v16.1 Front Cards."""
    bar_h = 38.0
    cy = y_bar + bar_h * 0.5
    ty = cy + 4.8
    parts.append(
        f'<rect x="{x0:.1f}" y="{y_bar:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" rx="5" '
        f'fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.4"/>'
    )
    badge_w = 160.0
    parts.append(
        f'<path d="M {x0+5:.1f},{y_bar:.1f} H {x0+badge_w:.1f} V {y_bar+bar_h:.1f} H {x0+5:.1f} '
        f'Q {x0:.1f},{y_bar+bar_h:.1f} {x0:.1f},{y_bar+bar_h-5:.1f} V {y_bar+5:.1f} '
        f'Q {x0:.1f},{y_bar:.1f} {x0+5:.1f},{y_bar:.1f} Z" fill="#1e293b"/>'
    )
    parts.append(
        f'<text x="{x0+badge_w*0.5:.1f}" y="{ty:.1f}" text-anchor="middle" '
        f'font-size="13.2" font-weight="800" fill="#ffffff">FM 1-02.2 LEGEND</text>'
    )

    # Right bookend: 1:1 True Square-Kilometer Grid Scale Badge
    rb_w = 238.0
    rb_x = x0 + bar_w - rb_w
    parts.append(
        f'<path d="M {rb_x:.1f},{y_bar:.1f} H {x0+bar_w-5:.1f} Q {x0+bar_w:.1f},{y_bar:.1f} {x0+bar_w:.1f},{y_bar+5:.1f} '
        f'V {y_bar+bar_h-5:.1f} Q {x0+bar_w:.1f},{y_bar+bar_h:.1f} {x0+bar_w-5:.1f},{y_bar+bar_h:.1f} '
        f'H {rb_x:.1f} Z" fill="#0f172a"/>'
    )
    parts.append(
        f'<text x="{rb_x+rb_w*0.5:.1f}" y="{ty:.1f}" text-anchor="middle" font-family="{_MONO_STACK}" '
        f'font-size="13.2" font-weight="800" fill="#e2e8f0">1:1 GRID · 1 SQ = 1x1 KM</text>'
    )

    if mode == "SECZONE":
        lx = x0 + 172.0
        parts.append(
            f'<polyline points="{lx:.1f},{cy+5:.1f} {lx+6:.1f},{cy-5:.1f} {lx+12:.1f},{cy+5:.1f} '
            f'{lx+18:.1f},{cy-5:.1f} {lx+24:.1f},{cy+5:.1f}" fill="none" stroke="#b91c1c" stroke-width="2.0"/>'
        )
        parts.append(f'<text x="{lx+30:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">Screen/Guard</text>')

        lx = x0 + 308.0
        parts.append(f'<ellipse cx="{lx+15:.1f}" cy="{cy:.1f}" rx="9.5" ry="6.2" fill="rgba(234,88,12,0.10)" stroke="#c2410c" stroke-width="1.7" stroke-dasharray="4 2"/>')
        parts.append(f'<polygon points="{lx+13:.1f},{cy-6.2:.1f} {lx+15:.1f},{cy-10.2:.1f} {lx+17:.1f},{cy-6.2:.1f}" fill="#c2410c"/>')
        parts.append(f'<polygon points="{lx+13:.1f},{cy+6.2:.1f} {lx+15:.1f},{cy+10.2:.1f} {lx+17:.1f},{cy+6.2:.1f}" fill="#c2410c"/>')
        parts.append(f'<text x="{lx+29:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">Alt CBP</text>')

        lx = x0 + 408.0
        parts.append(f'<rect x="{lx:.1f}" y="{cy-6.5:.1f}" width="20" height="13" rx="3" fill="rgba(185,28,28,0.08)" stroke="#b91c1c" stroke-width="1.5" stroke-dasharray="3 2"/>')
        parts.append(f'<line x1="{lx+6:.1f}" y1="{cy:.1f}" x2="{lx+14:.1f}" y2="{cy:.1f}" stroke="#b91c1c" stroke-width="1.5"/>')
        parts.append(f'<line x1="{lx+10:.1f}" y1="{cy-4:.1f}" x2="{lx+10:.1f}" y2="{cy+4:.1f}" stroke="#b91c1c" stroke-width="1.5"/>')
        parts.append(f'<text x="{lx+25:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">PEL (8506)</text>')

        lx = x0 + 528.0
        parts.append(f'<rect x="{lx:.1f}" y="{cy-6:.1f}" width="22" height="12" rx="2" fill="rgba(21,128,61,0.12)" stroke="#15803d" stroke-width="1.5"/>')
        parts.append(f'<circle cx="{lx+6:.1f}" cy="{cy:.1f}" r="2.5" fill="#15803d"/><circle cx="{lx+16:.1f}" cy="{cy:.1f}" r="2.5" fill="#15803d"/>')
        parts.append(f'<text x="{lx+27:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">UMZ (800m)</text>')

        lx = x0 + 654.0
        parts.append(f'<rect x="{lx:.1f}" y="{cy-7.5:.1f}" width="24" height="15" rx="7.5" fill="#fffbeb" stroke="#b45309" stroke-width="1.5"/>')
        parts.append(f'<text x="{lx+12:.1f}" y="{cy+4.2:.1f}" text-anchor="middle" font-size="13.2" font-weight="900" fill="#b45309">WP</text>')
        parts.append(f'<text x="{lx+29:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">8513</text>')

        lx = x0 + 738.0
        parts.append(render_2525d_symbol("UAV_AIR_HOSTILE", lx + 10.0, cy, size_px=15.0, unique_prefix=f"{slug}_leguav"))
        parts.append(f'<text x="{lx+25:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">Air UAV + RFC</text>')

        lx = x0 + 894.0
        parts.append(f'<text x="{lx:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="800" fill="#475569">CONTACT:</text>')
        cx_chip = lx + 72.0
        for cf in (ContactForm.VISUAL_RECON, ContactForm.DIRECT, ContactForm.INDIRECT, ContactForm.ELECTROMAGNETIC, ContactForm.AIR_ADA, ContactForm.OBSTACLE):
            badge, bcol = _CONTACT_BADGE[cf]
            parts.append(f'<rect x="{cx_chip:.1f}" y="{cy-9.5:.1f}" width="29" height="19" rx="3" fill="{bcol}"/>')
            parts.append(f'<text x="{cx_chip+14.5:.1f}" y="{cy+4.5:.1f}" text-anchor="middle" font-size="13.2" font-weight="800" fill="#ffffff">{badge}</text>')
            cx_chip += 32.0
        return

    if mode == "OFFENSE":
        lx = x0 + 170.0
        parts.append(
            f'<path d="M {lx:.1f},{cy-3.5:.1f} L {lx+16:.1f},{cy-3.5:.1f} L {lx+16:.1f},{cy-6.5:.1f} '
            f'L {lx+26:.1f},{cy:.1f} L {lx+16:.1f},{cy+6.5:.1f} L {lx+16:.1f},{cy+3.5:.1f} L {lx:.1f},{cy+3.5:.1f} Z" '
            f'fill="rgba(185,28,28,0.14)" stroke="#b91c1c" stroke-width="1.6"/>'
        )
        parts.append(f'<text x="{lx+31:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">Main / Supp Axis</text>')

        lx = x0 + 356.0
        parts.append(f'<ellipse cx="{lx+12:.1f}" cy="{cy:.1f}" rx="11.0" ry="6.2" fill="rgba(185,28,28,0.10)" stroke="#b91c1c" stroke-width="1.8"/>')
        parts.append(f'<text x="{lx+28:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">OBJ + PL LOA</text>')

        lx = x0 + 506.0
        parts.append(f'<line x1="{lx:.1f}" y1="{cy-5.5:.1f}" x2="{lx+20:.1f}" y2="{cy-5.5:.1f}" stroke="#b45309" stroke-width="2.0"/>')
        parts.append(f'<line x1="{lx:.1f}" y1="{cy+5.5:.1f}" x2="{lx+20:.1f}" y2="{cy+5.5:.1f}" stroke="#b45309" stroke-width="2.0"/>')
        parts.append(f'<line x1="{lx:.1f}" y1="{cy-5.5:.1f}" x2="{lx-4:.1f}" y2="{cy-8.5:.1f}" stroke="#b45309" stroke-width="1.8"/>')
        parts.append(f'<line x1="{lx:.1f}" y1="{cy+5.5:.1f}" x2="{lx-4:.1f}" y2="{cy+8.5:.1f}" stroke="#b45309" stroke-width="1.8"/>')
        parts.append(f'<text x="{lx+26:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">Breach (8503)</text>')

        lx = x0 + 662.0
        parts.append(
            f'<polyline points="{lx:.1f},{cy:.1f} {lx+6:.1f},{cy-4.5:.1f} {lx+11:.1f},{cy+4.5:.1f} {lx+17:.1f},{cy:.1f} {lx+23:.1f},{cy:.1f}" '
            f'fill="none" stroke="#b91c1c" stroke-width="1.9"/>'
        )
        parts.append(f'<text x="{lx+28:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">FIX / FEINT (8515)</text>')

        lx = x0 + 848.0
        parts.append(f'<ellipse cx="{lx+10:.1f}" cy="{cy:.1f}" rx="9.0" ry="5.8" fill="none" stroke="#991b1b" stroke-width="1.6" stroke-dasharray="4 2"/>')
        parts.append(f'<text x="{lx+24:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">Exploit Coil + DP</text>')

        lx = x0 + 1018.0
        parts.append(f'<line x1="{lx:.1f}" y1="{cy:.1f}" x2="{lx+12:.1f}" y2="{cy:.1f}" stroke="#b91c1c" stroke-width="2.0"/>')
        parts.append(f'<line x1="{lx+6:.1f}" y1="{cy-6:.1f}" x2="{lx+6:.1f}" y2="{cy+6:.1f}" stroke="#b91c1c" stroke-width="2.0"/>')
        parts.append(f'<text x="{lx+17:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">TRP</text>')

        lx = x0 + 1094.0
        parts.append(render_2525d_symbol("UAV_AIR_HOSTILE", lx + 10.0, cy, size_px=15.0, unique_prefix=f"{slug}_leguav"))
        parts.append(f'<text x="{lx+26:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">Air UAV + RFC</text>')
        return

    # DEFENSE mode (P05 Area Defense & P09 Maneuver Defense — FM 1-02.2 + ODIN VOA SBP/CBP/WP)
    lx = x0 + 170.0
    parts.append(f'<ellipse cx="{lx+14:.1f}" cy="{cy:.1f}" rx="8.5" ry="5.8" fill="rgba(220,38,38,0.06)" stroke="#b91c1c" stroke-width="1.6"/>')
    parts.append(f'<line x1="{lx+6:.1f}" y1="{cy-4:.1f}" x2="{lx:.1f}" y2="{cy-6.5:.1f}" stroke="#b91c1c" stroke-width="1.4"/>')
    parts.append(f'<line x1="{lx+6:.1f}" y1="{cy+4:.1f}" x2="{lx:.1f}" y2="{cy+6.5:.1f}" stroke="#b91c1c" stroke-width="1.4"/>')
    parts.append(f'<text x="{lx+26:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">SBP</text>')

    lx = x0 + 242.0
    parts.append(f'<ellipse cx="{lx+11:.1f}" cy="{cy:.1f}" rx="8.5" ry="5.8" fill="rgba(234,88,12,0.10)" stroke="#c2410c" stroke-width="1.6"/>')
    parts.append(f'<polygon points="{lx+9:.1f},{cy-5.8:.1f} {lx+11:.1f},{cy-9.8:.1f} {lx+13:.1f},{cy-5.8:.1f}" fill="#c2410c"/>')
    parts.append(f'<polygon points="{lx+9:.1f},{cy+5.8:.1f} {lx+11:.1f},{cy+9.8:.1f} {lx+13:.1f},{cy+5.8:.1f}" fill="#c2410c"/>')
    parts.append(f'<text x="{lx+24:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">CBP (8507)</text>')

    lx = x0 + 362.0
    parts.append(f'<line x1="{lx:.1f}" y1="{cy:.1f}" x2="{lx+13:.1f}" y2="{cy:.1f}" stroke="#b91c1c" stroke-width="2.1"/>')
    parts.append(f'<line x1="{lx+6.5:.1f}" y1="{cy-6.5:.1f}" x2="{lx+6.5:.1f}" y2="{cy+6.5:.1f}" stroke="#b91c1c" stroke-width="2.1"/>')
    parts.append(f'<text x="{lx+18:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">TRP</text>')

    lx = x0 + 426.0
    parts.append(f'<rect x="{lx:.1f}" y="{cy-6:.1f}" width="22" height="12" rx="2" fill="rgba(21,128,61,0.12)" stroke="#15803d" stroke-width="1.5"/>')
    parts.append(f'<circle cx="{lx+6:.1f}" cy="{cy:.1f}" r="2.4" fill="#15803d"/><circle cx="{lx+16:.1f}" cy="{cy:.1f}" r="2.4" fill="#15803d"/>')
    parts.append(f'<text x="{lx+27:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">UMZ / TM-62M</text>')

    lx = x0 + 572.0
    parts.append(f'<rect x="{lx:.1f}" y="{cy-7.5:.1f}" width="24" height="15" rx="7.5" fill="#fffbeb" stroke="#b45309" stroke-width="1.5"/>')
    parts.append(f'<text x="{lx+12:.1f}" y="{cy+4.2:.1f}" text-anchor="middle" font-size="13.2" font-weight="900" fill="#b45309">WP</text>')
    parts.append(f'<text x="{lx+29:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">8513</text>')

    lx = x0 + 654.0
    parts.append(
        f'<path d="M {lx:.1f},{cy-3:.1f} L {lx+15:.1f},{cy-3:.1f} L {lx+15:.1f},{cy-6:.1f} '
        f'L {lx+24:.1f},{cy:.1f} L {lx+15:.1f},{cy+6:.1f} L {lx+15:.1f},{cy+3:.1f} L {lx:.1f},{cy+3:.1f}" '
        f'fill="none" stroke="#b91c1c" stroke-width="1.5" stroke-dasharray="4 2"/>'
    )
    parts.append(f'<text x="{lx+29:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">CATK + DP</text>')

    lx = x0 + 772.0
    parts.append(f'<line x1="{lx:.1f}" y1="{cy:.1f}" x2="{lx+17:.1f}" y2="{cy:.1f}" stroke="#15803d" stroke-width="2.1"/>')
    parts.append(f'<line x1="{lx+17:.1f}" y1="{cy-6:.1f}" x2="{lx+17:.1f}" y2="{cy+6:.1f}" stroke="#15803d" stroke-width="2.3"/>')
    parts.append(f'<text x="{lx+23:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">FIX/TURN/BLOCK/DISRUPT</text>')

    lx = x0 + 1094.0
    parts.append(render_2525d_symbol("UAV_AIR_HOSTILE", lx + 10.0, cy, size_px=15.0, unique_prefix=f"{slug}_leguav"))
    parts.append(f'<text x="{lx+26:.1f}" y="{ty:.1f}" font-size="13.2" font-weight="700" fill="#1e293b">Air UAV + RFC</text>')


def _render_multi_bn_defense_fullbleed_1to1_svg(
    ruleset: EffectiveRuleSet,
    mode: str,
    out_path: str | Path | None = None,
) -> str:
    """Render Sprint v16.1 TRUE 1:1 Square-Kilometer Full-Bleed Front Card (`P05` Area Defense / `P09` Maneuver Defense).

    Exact 1:1 Metric Grid:
    - E-W Depth: `-12 km` to `+14 km` (`26 km` @ `58.0 px/km` = `1,508 px`, `x = 56..1564`)
    - N-S Frontage: `0 km` to `14 km` (`14 km` @ `58.0 px/km` = `812 px`, `y = 36..848`)
    - Every grid square is literally `58.0 x 58.0 px` = `1.000 x 1.000 km`.
    - Discrete avenue-blocking minefield panels (`3x 600m x 80m UMZ` in DZ, `1.5k x 100m TM-62M` + `50m BAIT LANE` on P05,
      `600m x 80m UMZ RESEAL` on P09) are drawn to true grid scale, and all C2/Radar/ADA Euclidean offsets are grid-verified!
    """
    is_maneuver = mode == "MANEUVER"
    dt = ruleset.doctemp
    bde = ruleset.bde

    slug = f"dt_{_slugify(dt.id)}_{_slugify(bde.id.value)}"
    m_red = f"{slug}_arrow_red"
    m_teal = f"{slug}_arrow_teal"
    m_sky = f"{slug}_arrow_sky"
    m_vio = f"{slug}_arrow_violet"

    w, h = 1620, 936
    px_per_km = 58.0
    km_x_min, km_x_max = -12, 14
    km_y_max = 14
    grid_x0 = 56.0
    grid_y0 = 36.0
    grid_w = (km_x_max - km_x_min) * px_per_km  # 1508.0
    grid_h = km_y_max * px_per_km               # 812.0
    y_frame0 = 6.0
    frame_h = (grid_y0 - y_frame0) + grid_h     # 842.0 (y = 6..848)

    def gx(x_km: float) -> float:
        return grid_x0 + (x_km - km_x_min) * px_per_km

    def gy(y_km: float) -> float:
        return grid_y0 + y_km * px_per_km

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'preserveAspectRatio="xMidYMid meet" style="font-family: {_FONT_STACK}; background:#ffffff;">',
        "<defs>",
        f'  <marker id="{m_red}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto-start-reverse"><path d="M 0 1 L 9 5 L 0 9 z" fill="#b91c1c"/></marker>',
        f'  <marker id="{m_teal}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#0e7490"/></marker>',
        f'  <marker id="{m_sky}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#0284c7"/></marker>',
        f'  <marker id="{m_vio}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#7c3aed"/></marker>',
        "</defs>",
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="#ffffff"/>',
        f'<rect x="{grid_x0:.1f}" y="{y_frame0:.1f}" width="{grid_w:.1f}" height="{frame_h:.1f}" rx="5" fill="#ffffff" stroke="#94a3b8" stroke-width="1.6"/>',
    ]

    # 3 Doctrinal Functional Zone Washes + Frontage x Depth Headers
    bz_hdr = "DELAY / BATTLE ZONE (BZ: 10-12 km FRONT × 7 km DEEP)" if is_maneuver else "BATTLE ZONE (BZ: 10-12 km FRONT × 6-7 km DEEP)"
    z_defs = [
        ("DISRUPTION ZONE (DZ: 12-15 km FRONT × 10-12 km DEEP)", -12.0, 0.0, "#fffbeb", "#92400e", 14.0),
        (bz_hdr, 0.0, 7.0, "#fef2f2", "#991b1b", 13.5),
        ("SUPPORT ZONE (SZ: 8-10 km FRONT × 7-10 km DEEP)", 7.0, 14.0, "#f5f3ff", "#5b21b6", 13.4),
    ]
    for zlabel, z1, z2, bg, fg, zfs in z_defs:
        zx1, zx2 = gx(z1), gx(z2)
        parts.append(f'<rect x="{zx1:.1f}" y="{y_frame0:.1f}" width="{zx2-zx1:.1f}" height="{frame_h:.1f}" fill="{bg}" opacity="0.38"/>')
        parts.append(_halo_text((zx1 + zx2) * 0.5, y_frame0 + 20.5, zlabel, fill=fg, font_size=zfs, font_weight=800, halo_w=4.0))
    # Subtle header divider at y = 0 km (grid_y0)
    parts.append(f'<line x1="{grid_x0:.1f}" y1="{grid_y0:.1f}" x2="{grid_x0+grid_w:.1f}" y2="{grid_y0:.1f}" stroke="#cbd5e1" stroke-width="1.1"/>')

    # True 1:1 Square-Kilometer Grid + N-S / E-W km Rulers + Left/Right Vertical Frontage Calipers
    sz_y1_km, sz_y2_km = 1.9, 11.9  # EXACT 10.0 km tapered Support Zone Core inside 14 km DZ flanks!
    _draw_true_km_grid_and_calipers(
        parts,
        grid_x0=grid_x0,
        grid_y0=grid_y0,
        km_x_min=km_x_min,
        km_x_max=km_x_max,
        km_y_max=km_y_max,
        px_per_km=px_per_km,
        left_caliper_label="S  <---  DZ FRONT: 12-15 KM  |  BZ: 10-12 KM  --->  N",
        right_caliper_label="SZ CORE: 8-10 KM FRONT (TAPERED)",
        sz_y1_km=sz_y1_km,
        sz_y2_km=sz_y2_km,
        skip_x_kms=(0, 7),
    )

    # Tapered Support Zone Core / Div ADA Umbrella Halo (x = +10.45..+13.85 km, y = 1.9..11.9 km = EXACT 10.0 km tall!)
    parts.append(
        f'<rect x="{gx(10.45):.1f}" y="{gy(sz_y1_km):.1f}" width="{gx(13.85)-gx(10.45):.1f}" height="{gy(sz_y2_km)-gy(sz_y1_km):.1f}" rx="12" '
        f'fill="#e0f2fe" fill-opacity="0.24" stroke="#0284c7" stroke-width="1.4" stroke-dasharray="6 4"/>'
    )

    # =========================================================================
    # FM 1-02.2 PHASE LINES
    # =========================================================================
    pl_top = grid_y0 + 2.0
    pl_bot = grid_y0 + grid_h - 4.0
    parts.append(draw_phase_line(gx(0.0), pl_top, pl_bot, name="PL FEBA", color="#991B1B", dashed=True))
    if is_maneuver:
        parts.append(draw_phase_line(gx(2.3), pl_top, pl_bot, name="PL DELAY 1", color="#92400E", dashed=True))
        parts.append(draw_phase_line(gx(4.6), pl_top, pl_bot, name="PL HANDOVER", color="#5B21B6", dashed=True))
        parts.append(draw_phase_line(gx(7.0), pl_top, pl_bot, name="PL FINAL", color="#334155", dashed=True))
    else:
        parts.append(draw_phase_line(gx(7.0), pl_top, pl_bot, name="PL HANDOVER", color="#475569", dashed=True))

    # =========================================================================
    # SECTOR TITLES WITH EXPLICIT SUB-SECTOR FRONTAGES (4.8 + 1.5 + 5.0 = 11.3 km BZ!)
    # =========================================================================
    parts.append(_halo_text(gx(-2.6), gy(0.65), "SE 1 // 211th DZ BN (12-15 km Front)", fill="#92400e", font_size=13.8, font_weight=800, halo_w=4.6))
    if is_maneuver:
        parts.append(_halo_text(gx(1.15), gy(0.68), "ME // 212th BN", fill="#991b1b", font_size=13.5, font_weight=900, halo_w=5.0))
        parts.append(_halo_text(gx(1.15), gy(1.00), "(4-5 km Front)", fill="#991b1b", font_size=13.2, font_weight=700, halo_w=4.6))
        parts.append(_halo_text(gx(1.90), gy(7.84), "SE 2 // 213th BN", fill="#334155", font_size=13.3, font_weight=800, halo_w=5.2))
        parts.append(_halo_text(gx(1.90), gy(8.10), "(4.5-5.5k Front)", fill="#334155", font_size=13.2, font_weight=700, halo_w=4.8))
    else:
        parts.append(_halo_text(gx(3.15), gy(0.62), "ME // 212th MECH BN (4-5 km Front)", fill="#991b1b", font_size=13.8, font_weight=900, halo_w=5.0))
        parts.append(_halo_text(gx(0.20), gy(7.82), "SE 2 // 213th BN", fill="#334155", font_size=13.4, font_weight=800, anchor="start", halo_w=5.2))
        parts.append(_halo_text(gx(0.20), gy(8.10), "(4.5-5.5k Front)", fill="#334155", font_size=13.2, font_weight=700, anchor="start", halo_w=4.8))

    # Lateral Unit Boundary (y = 7.00 km) + explicit "1-1.5k Seam" callout cleanly below BLOCK T-bar
    seam_y_km = 7.00
    seam_y = gy(seam_y_km)
    car_x_km, car_y_km = 5.72, seam_y_km
    car_cx, car_cy = gx(car_x_km), gy(car_y_km)
    car_rx, car_ry = 69.0, 66.0
    parts.append(
        draw_unit_boundary(
            [(gx(0.0) + 4.0, seam_y), (car_cx - car_rx - 6.0, seam_y)],
            echelon="||",
            upper_label="212 (ME)",
            lower_label="213 (SE 2)",
            color="#1E293B",
            echelon_fraction=0.22 if is_maneuver else 0.16,
        )
    )
    parts.append(draw_obstacle_or_task("BLOCK", [(gx(2.70), seam_y), (gx(1.70), seam_y)], label="BLOCK", color=OBSTACLE_GREEN))
    parts.append(_halo_text(gx(1.82), gy(7.49 if not is_maneuver else 7.46), "1-1.5k Seam", fill="#166534", font_size=13.2, font_weight=800, anchor="start", mono=False, halo_w=5.2))

    # =========================================================================
    # HOLLOW DOUBLE-LINE BLUE APPROACH AXES (West of Screen S at x = -6.5 km)
    # =========================================================================
    parts.append(draw_axis_of_advance([(gx(-11.8), gy(4.20)), (gx(-7.05), gy(4.20))], kind="BLUE_MAIN_ATK", label="BLUE ME (AA 1)", width=25.0, label_fraction=0.45))
    parts.append(draw_axis_of_advance([(gx(-11.8), gy(7.00)), (gx(-7.05), gy(7.00))], kind="BLUE_SUPP_ATK", label="SEAM PROBE", width=21.0, label_fraction=0.45))
    parts.append(draw_axis_of_advance([(gx(-11.8), gy(10.60)), (gx(-7.05), gy(10.60))], kind="BLUE_SUPP_ATK", label="BLUE SEC (AA 3)", width=21.0, label_fraction=0.45))

    # =========================================================================
    # DISRUPTION ZONE: SCREEN (S) + 3x DISCRETE TRUE-SCALE 600m x 80m UMZ PANELS!
    # =========================================================================
    parts.append(draw_obstacle_or_task("SCREEN", [(gx(-6.50), gy(0.85)), (gx(-6.50), gy(13.35))], label="", color=HOSTILE_RED))

    # 3 Realistic Discrete Avenue-Blocking UMZ Panels (~0.70 km = 40.6px tall each, strictly across the 3 AAs!)
    mf_x_km = -5.00
    dz_panels = [
        (3.85, 4.55, "600m×80m UMZ"),
        (6.65, 7.35, "600m UMZ"),
        (10.25, 10.95, "600m UMZ"),
    ]
    for py1, py2, plbl in dz_panels:
        parts.append(draw_minefield_strip(gx(mf_x_km), gy(py1), gy(py2), thickness=19.0, lane_y=None, label="", color=OBSTACLE_GREEN))
        parts.append(_halo_text(gx(mf_x_km) + 4.0, gy(py1) - 10.0, plbl, fill="#166534", font_size=13.2, font_weight=800, halo_w=4.4))

    parts.append(draw_obstacle_or_task("FIX", [(gx(-3.0), gy(3.20)), (gx(-4.65), gy(3.20))], label="FIX (8514)", color=OBSTACLE_GREEN))
    parts.append(draw_obstacle_or_task("DISRUPT", [(gx(-0.75), gy(6.95)), (gx(-4.50), gy(6.95))], label="DISRUPT (8510)", color=OBSTACLE_GREEN))
    parts.append(draw_wp_withdraw_arrow([(gx(-1.15), gy(2.00)), (gx(0.32), gy(2.00))], label="", color="#b45309"))
    parts.append(draw_wp_withdraw_arrow([(gx(-1.15), gy(10.60)), (gx(0.32), gy(10.60))], label="", color="#b45309"))

    # =========================================================================
    # AA / CAR COIL + MODE-SPECIFIC BATTLE ZONE CONTROL MEASURES (TRUE 1:1 KM!)
    # =========================================================================
    parts.append(draw_assembly_area(car_cx, car_cy + 4.0, car_rx, car_ry, label="", stroke="#991B1B", dashed=True))
    parts.append(_halo_text(car_cx + 14.0, car_cy - car_ry - 4.0, "AA / CAR COIL", fill="#991b1b", font_size=13.2, font_weight=800, halo_w=5.0))

    if not is_maneuver:
        # --- P05 AREA DEFENSE: TRUE 1.5k x 100m TM-62M + 50m BAIT LANE AT x = +0.55 km ---
        parts.append(
            draw_minefield_strip(
                gx(0.55),
                gy(3.25),
                gy(4.95),
                thickness=18.0,
                lane_y=gy(4.10),
                lane_h=34.0,
                label="",
                color=OBSTACLE_GREEN,
            )
        )
        parts.append(_halo_text(gx(0.14), gy(5.26), "50m BAIT", fill="#166534", font_size=13.2, font_weight=800, anchor="start", halo_w=4.4))
        parts.append(_halo_text(gx(0.14), gy(5.54), "1.5k TM-62M", fill="#166534", font_size=13.2, font_weight=700, anchor="start", halo_w=4.4))

        parts.append(draw_obstacle_or_task("TURN", [(gx(0.45), gy(2.85)), (gx(1.05), gy(2.85)), (gx(1.25), gy(3.45))], label="TURN", color=OBSTACLE_GREEN))

        # EA-1 (ME) & EA-2 (SE 2)
        parts.append(draw_engagement_area(gx(2.25), gy(4.10), 68.0, 44.0, label="EA-1 (ME)", stroke=HOSTILE_RED, dashed=True, label_offset=(0.0, -15.0)))
        parts.append(draw_engagement_area(gx(2.25), gy(10.50), 66.0, 42.0, label="EA-2 (SE 2)", stroke=HOSTILE_RED, dashed=True, label_offset=(0.0, -14.0)))

        # Enclosed FM 1-02.2 SBP (avenue-oriented) + ODIN 71-CO-8507 CBP (off-axis depth/flank 360° spiked + EXFL)
        bp_w, bp_h = 90.0, 68.0
        parts.append(draw_battle_position(gx(2.05), gy(2.15), bp_w, bp_h, echelon="|", label="", facing_deg=182.0, prepared=False, firing_limits=True, firing_range=38.0, firing_spread_deg=18.0))
        parts.append(draw_battle_position(gx(2.42), gy(5.70), bp_w, bp_h, echelon="|", label="", facing_deg=358.0, prepared=False, firing_limits=True, firing_range=36.0, firing_spread_deg=18.0))
        parts.append(draw_complex_battle_position(gx(4.10), gy(4.05), bp_w, bp_h, echelon="|", label="", facing_deg=270.0, prepared=False, firing_limits=True, firing_range=40.0, firing_spread_deg=17.0, exfil_pts=[(gx(4.88), gy(4.05)), (gx(5.32), gy(3.78))], exfil_label=""))

        parts.append(draw_battle_position(gx(2.28), gy(9.05), bp_w, bp_h, echelon="|", label="", facing_deg=182.0, prepared=False, firing_limits=True, firing_range=34.0, firing_spread_deg=18.0))
        parts.append(draw_battle_position(gx(2.28), gy(12.20), bp_w, bp_h, echelon="|", label="", facing_deg=358.0, prepared=False, firing_limits=True, firing_range=34.0, firing_spread_deg=18.0))
        parts.append(draw_complex_battle_position(gx(4.10), gy(10.50), bp_w, bp_h, echelon="|", label="", facing_deg=270.0, prepared=False, firing_limits=True, firing_range=38.0, firing_spread_deg=17.0, exfil_pts=[(gx(4.88), gy(10.50)), (gx(5.36), gy(10.85))], exfil_label=""))

        parts.append(draw_trp(gx(1.60), gy(4.35), code="101", stroke=HOSTILE_RED, arm=10.5))
        parts.append(draw_trp(gx(2.50), gy(4.35), code="102", stroke=HOSTILE_RED, arm=10.5))
        parts.append(draw_trp(gx(2.15), gy(10.75), code="103", stroke=HOSTILE_RED, arm=10.5))

        parts.append(draw_axis_of_advance([(gx(5.05), gy(6.25)), (gx(4.35), gy(5.60)), (gx(3.65), gy(5.05)), (gx(3.05), gy(4.65))], kind="RED_CATK", label="CATK", width=21.0, label_fraction=0.54))
        parts.append(draw_axis_of_advance([(gx(5.05), gy(7.75)), (gx(4.40), gy(8.60)), (gx(3.75), gy(9.35)), (gx(3.10), gy(9.90))], kind="RED_CATK", label="CATK B", width=21.0, label_fraction=0.46))

        # Indirect-Fire arcs: 21st FA (12.2, 2.55) -> TRP 101 | 2511 MRL (12.2, 4.55) -> TRP 103
        parts.append(f'<path d="M {gx(11.7):.1f},{gy(2.45):.1f} Q {gx(6.2):.1f},{gy(0.75):.1f} {gx(1.70):.1f},{gy(4.20):.1f}" fill="none" stroke="#9a3412" stroke-width="1.6" stroke-dasharray="6 4" marker-end="url(#{m_red})" opacity="0.52"/>')
        parts.append(f'<path d="M {gx(11.7):.1f},{gy(4.65):.1f} Q {gx(7.8):.1f},{gy(6.2):.1f} {gx(2.26):.1f},{gy(10.60):.1f}" fill="none" stroke="#9a3412" stroke-width="1.5" stroke-dasharray="6 4" marker-end="url(#{m_red})" opacity="0.42"/>')
    else:
        # --- P09 MANEUVER DEFENSE: TRUE 600m x 80m UMZ RESEAL + TIERED DELAY BPs ---
        parts.append(draw_minefield_strip(gx(3.02), gy(3.98), gy(4.68), thickness=18.0, lane_y=None, label="", color=OBSTACLE_GREEN))
        parts.append(_halo_text(gx(3.30), gy(4.24), "600m×80m", fill="#166534", font_size=13.2, font_weight=800, anchor="start", halo_w=4.6))
        parts.append(_halo_text(gx(3.30), gy(4.52), "UMZ RESEAL", fill="#166534", font_size=13.2, font_weight=800, anchor="start", halo_w=4.6))

        parts.append(draw_engagement_area(gx(1.48), gy(4.65), 64.0, 38.0, label="EA-1 (DELAY)", stroke=HOSTILE_RED, dashed=True, label_offset=(0.0, -13.0)))
        parts.append(draw_engagement_area(gx(2.30), gy(11.20), 64.0, 38.0, label="EA-2 (DELAY)", stroke=HOSTILE_RED, dashed=True, label_offset=(0.0, -13.0)))

        bp_w_m, bp_h_m = 86.0, 68.0
        parts.append(draw_battle_position(gx(1.15), gy(2.75), bp_w_m, bp_h_m, echelon="|", label="", facing_deg=205.0, prepared=False, firing_limits=True, firing_range=36.0, firing_spread_deg=18.0))
        parts.append(draw_complex_battle_position(gx(3.45), gy(2.75), bp_w_m, bp_h_m, echelon="|", label="", facing_deg=242.0, prepared=True, firing_limits=True, firing_range=34.0, firing_spread_deg=16.0))
        parts.append(draw_battle_position(gx(1.22), gy(9.45), bp_w_m, bp_h_m, echelon="|", label="", facing_deg=205.0, prepared=False, firing_limits=True, firing_range=36.0, firing_spread_deg=18.0))
        parts.append(draw_complex_battle_position(gx(3.45), gy(9.45), bp_w_m, bp_h_m, echelon="|", label="", facing_deg=242.0, prepared=True, firing_limits=True, firing_range=34.0, firing_spread_deg=16.0))

        parts.append(draw_wp_withdraw_arrow([(gx(1.65), gy(1.98)), (gx(2.95), gy(1.98))], label="", color="#b45309"))
        parts.append(_halo_text(gx(2.32), gy(1.34), "WP · Smoke / Bound E", fill="#b45309", font_size=13.2, font_weight=800, halo_w=5.0))
        parts.append(draw_wp_withdraw_arrow([(gx(1.75), gy(8.88)), (gx(2.98), gy(8.88))], label="", color="#b45309"))
        parts.append(_halo_text(gx(2.58), gy(8.38), "WP · Smoke E", fill="#b45309", font_size=13.2, font_weight=800, halo_w=5.0))

        parts.append(draw_trp(gx(0.95), gy(4.90), code="201", stroke=HOSTILE_RED, arm=10.0))
        parts.append(draw_trp(gx(1.90), gy(4.90), code="202", stroke=HOSTILE_RED, arm=10.0))
        parts.append(draw_trp(gx(2.15), gy(11.40), code="203", stroke=HOSTILE_RED, arm=10.0))

        parts.append(draw_axis_of_advance([(gx(5.05), gy(6.25)), (gx(4.50), gy(5.70)), (gx(4.00), gy(5.30)), (gx(3.55), gy(5.05))], kind="RED_CATK", label="CATK", width=21.0, label_fraction=0.54))
        parts.append(draw_axis_of_advance([(gx(5.05), gy(7.75)), (gx(4.45), gy(8.80)), (gx(3.92), gy(9.82)), (gx(3.35), gy(10.82))], kind="RED_CATK", label="CATK B", width=21.0, label_fraction=0.46))

        parts.append(f'<path d="M {gx(11.7):.1f},{gy(2.45):.1f} Q {gx(5.8):.1f},{gy(0.85):.1f} {gx(1.05):.1f},{gy(4.78):.1f}" fill="none" stroke="#9a3412" stroke-width="1.6" stroke-dasharray="6 4" marker-end="url(#{m_red})" opacity="0.52"/>')
        parts.append(f'<path d="M {gx(11.7):.1f},{gy(4.65):.1f} Q {gx(7.8):.1f},{gy(6.3):.1f} {gx(2.26):.1f},{gy(11.25):.1f}" fill="none" stroke="#9a3412" stroke-width="1.5" stroke-dasharray="6 4" marker-end="url(#{m_red})" opacity="0.42"/>')

    # =========================================================================
    # 3x AIRBORNE HOSTILE AIR UAV ORBITS + SUPPORT ZONE TETHERS (GRID-VERIFIED!)
    # =========================================================================
    uav1_x, uav1_y = gx(-9.50), gy(2.75)
    uav2_x, uav2_y = gx(-9.50), gy(5.50)
    uav3_x = gx(5.65 if is_maneuver else 3.92)
    uav3_y = gy(2.90 if is_maneuver else 1.75)
    uav3_rx = 48.0 if is_maneuver else 48.0
    uav3_title = "Orlan #2 / ZALA"

    # Exact grid coordinates for Support Zone nodes (Euclidean offsets verified!):
    # - Zoopark-1M (8.50, 3.20) <-> TOC (11.80, 6.60) = 4.74 km (3-6 km band!)
    # - Orlan GCS  (9.40, 7.60) <-> TOC (11.80, 6.60) = 2.60 km (1-3 km band!)
    # - Dog Ear    (8.50, 11.50) -> Fwd SA-19 (5.20, 12.35) = 3.41 km cue!
    zoo_x, zoo_y = gx(8.50), gy(3.20)
    gcs_x, gcs_y = gx(9.40), gy(7.60)
    dog_x, dog_y = gx(8.50), gy(11.50)
    fa_x, fa_y = gx(12.20), gy(2.55)
    mrl_x, mrl_y = gx(12.20), gy(4.55)
    toc_x, toc_y = gx(11.80), gy(6.60)
    sa17_x, sa17_y = gx(12.20), gy(8.95)
    css_x, css_y = gx(12.20), gy(10.85)
    sa19_bz_x, sa19_bz_y = gx(5.65 if is_maneuver else 5.40), gy(12.40)

    # Dotted Purple Recce-Fire Loop (RFC) from airborne UAVs -> Orlan GCS -> TOC/IFC -> 21st FA
    parts.append(f'<path d="M {uav2_x+64:.1f},{uav2_y+4:.1f} Q {gx(0.5):.1f},{gy(6.5):.1f} {gcs_x-28:.1f},{gcs_y+2:.1f}" fill="none" stroke="#7c3aed" stroke-width="1.8" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.68"/>')
    parts.append(f'<path d="M {uav3_x+uav3_rx:.1f},{uav3_y:.1f} Q {gx(8.2):.1f},{gy(1.75):.1f} {fa_x-28:.1f},{fa_y:.1f}" fill="none" stroke="#7c3aed" stroke-width="1.9" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.80"/>')
    parts.append(f'<path d="M {uav3_x+30:.1f},{uav3_y+20:.1f} Q {gx(7.6):.1f},{gy(5.2):.1f} {gcs_x-22:.1f},{gcs_y-22:.1f}" fill="none" stroke="#7c3aed" stroke-width="1.7" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.64"/>')

    parts.append(_air_uav_orbit_graphic(uav1_x, uav1_y, "Orlan-10 #1 (RISTA)", "Watches AA 1", rx=66.0, ry=19.5, size_px=28.0, prefix=f"{slug}_uav1"))
    parts.append(_air_uav_orbit_graphic(uav2_x, uav2_y, "Leer-3 EW/DF", "Hunts TOC / Comms", rx=64.0, ry=19.5, size_px=28.0, prefix=f"{slug}_uav2"))
    parts.append(_air_uav_orbit_graphic(uav3_x, uav3_y, uav3_title, "Fires RFC · EA-1", rx=uav3_rx, ry=19.0, size_px=28.0, prefix=f"{slug}_uav3"))

    # Support Zone C2 / Radar / ADA Proximity Tethers (True Euclidean Paths!)
    parts.append(f'<line x1="{gcs_x+24:.1f}" y1="{gcs_y-12:.1f}" x2="{toc_x-24:.1f}" y2="{toc_y+14:.1f}" stroke="#7c3aed" stroke-width="2.1" stroke-dasharray="6 3"/>')
    parts.append(f'<path d="M {toc_x-6:.1f},{toc_y-30:.1f} Q {gx(11.15):.1f},{gy(4.4):.1f} {fa_x-22:.1f},{fa_y+28:.1f}" fill="none" stroke="#7c3aed" stroke-width="2.0" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.84"/>')
    parts.append(f'<line x1="{zoo_x+22:.1f}" y1="{zoo_y+24:.1f}" x2="{toc_x-22:.1f}" y2="{toc_y-18:.1f}" stroke="#0369a1" stroke-width="2.0" stroke-dasharray="6 3"/>')
    parts.append(f'<line x1="{sa17_x-6:.1f}" y1="{sa17_y-30:.1f}" x2="{toc_x+16:.1f}" y2="{toc_y+46:.1f}" stroke="#0284c7" stroke-width="2.1" stroke-dasharray="6 3" marker-end="url(#{m_sky})"/>')
    parts.append(f'<path d="M {sa17_x+28:.1f},{sa17_y-10:.1f} Q {gx(13.65):.1f},{gy(5.6):.1f} {fa_x+28:.1f},{fa_y+16:.1f}" fill="none" stroke="#0284c7" stroke-width="2.0" stroke-dasharray="6 3" marker-end="url(#{m_sky})"/>')
    parts.append(f'<line x1="{dog_x-28:.1f}" y1="{dog_y+8:.1f}" x2="{sa19_bz_x+32:.1f}" y2="{sa19_bz_y-4:.1f}" stroke="#0e7490" stroke-width="2.1" stroke-dasharray="6 3" marker-end="url(#{m_teal})"/>')

    # Subtle forward SHORAD umbrella arcs
    parts.append(f'<path d="M {gx(-2.5):.1f},{gy(11.9):.1f} Q {gx(-3.6):.1f},{gy(10.8):.1f} {gx(-3.4):.1f},{gy(9.2):.1f}" fill="none" stroke="#0284c7" stroke-width="1.8" stroke-dasharray="5 4" opacity="0.54"/>')
    parts.append(f'<path d="M {sa19_bz_x - 24.0:.1f},{gy(11.8):.1f} Q {sa19_bz_x - 52.0:.1f},{gy(10.6):.1f} {sa19_bz_x - 46.0:.1f},{gy(9.2):.1f}" fill="none" stroke="#0284c7" stroke-width="1.8" stroke-dasharray="5 4" opacity="0.54"/>')

    # =========================================================================
    # PLOT ALL OFFICIAL MIL-STD-2525D ICONS AT GRID-VERIFIED (x_km, y_km)
    # =========================================================================
    tfs, sfs = 13.8, 13.2

    # --- DISRUPTION ZONE (-12..0 km) ---
    _draw_unit_with_halo_label(parts, "ARMOR_RECON_CO", gx(-10.8), gy(1.25), "1x DTG RECON", "2-3x BRM-3K (-11k)", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_dtg")
    _draw_unit_with_halo_label(parts, "RADAR_GSR_SQD", gx(-8.0), gy(1.25), "CREDO-M1 (N)", "2-3x GSR/BN", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_gsrn")
    _draw_unit_with_halo_label(parts, "ARMOR_RECON_CO", gx(-8.4), gy(8.80), "1x BTG RECON CO", "2x BRM-3K (-8k)", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_btg")
    _draw_unit_with_halo_label(parts, "RADAR_GSR_SQD", gx(-8.2), gy(12.45), "CREDO-M1 (S)", "2-3x GSR/BN", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_gsrs")

    _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(-2.2), gy(2.00), "1/211 Co (Fix N)", "10x APC · ATGM", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_1_211")
    _draw_unit_with_halo_label(parts, "BN_HQ_MECH", gx(-3.1), gy(4.80), "211th BN HQ", "SE 1 DZ BN", size_px=30.0, label_pos="right", title_col="#991b1b", dx_label=-2.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_211hq")
    _draw_unit_with_halo_label(parts, "MORTAR_BTY", gx(-2.2), gy(8.60), "120mm MTR", "6x 2S12", size_px=33.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_211mtr")
    _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(-2.2), gy(10.60), "2/211 Co (Fix S)", "10x APC · ATGM", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_2_211")
    _draw_unit_with_halo_label(parts, "ADA_SHORAD_PLT", gx(-2.2), gy(12.45), "FWD SA-19 (DZ)", "4-6x SHORAD · 2-5k", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_dzsa19")

    # --- BATTLE ZONE (0..+7 km) ---
    if not is_maneuver:
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(2.05), gy(2.22), "", "", size_px=31.0, prefix=f"{slug}_1_212")
        parts.append(_halo_text(gx(2.05), gy(1.38), "1/212 SBP", fill="#991b1b", font_size=13.5, font_weight=800, halo_w=4.4))

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(2.42), gy(5.77), "", "", size_px=31.0, prefix=f"{slug}_2_212")
        parts.append(_halo_text(gx(2.42), gy(6.48), "2/212 SBP", fill="#991b1b", font_size=13.5, font_weight=800, halo_w=4.4))

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(4.10), gy(4.12), "", "", size_px=31.0, prefix=f"{slug}_3_212")
        parts.append(_halo_text(gx(4.15), gy(4.86), "3/212 CBP", fill="#c2410c", font_size=13.5, font_weight=800, halo_w=4.4))

        _draw_unit_with_halo_label(parts, "BN_HQ_MECH", gx(5.35), gy(3.20), "212th BN HQ", "", size_px=29.0, label_pos="below_right_staff", title_col="#991b1b", dx_label=-4.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_212hq")
        _draw_unit_with_halo_label(parts, "MORTAR_BTY", gx(5.85), gy(4.60), "120mm MTR", "6x 2S12", size_px=31.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_212mtr")

        _draw_unit_with_halo_label(parts, "ENGINEER_CO", gx(0.75), gy(9.05), "MOD ENGR", "2x UMZ", size_px=31.0, label_pos="bottom", title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_modeng")
        _draw_unit_with_halo_label(parts, "ATGM_PLT", gx(3.88), gy(6.95), "ATR ATGM", "6-9x Kornet", size_px=31.0, label_pos="bottom", dy_label=-2.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_atr")

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(2.28), gy(9.12), "", "", size_px=31.0, prefix=f"{slug}_1_213")
        parts.append(_halo_text(gx(2.28), gy(8.36), "1/213 SBP", fill="#334155", font_size=13.5, font_weight=800, halo_w=4.4))

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(2.28), gy(12.27), "", "", size_px=31.0, prefix=f"{slug}_2_213")
        parts.append(_halo_text(gx(2.28), gy(13.02), "2/213 SBP", fill="#334155", font_size=13.5, font_weight=800, halo_w=4.4))

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(4.10), gy(10.57), "", "", size_px=31.0, prefix=f"{slug}_3_213")
        parts.append(_halo_text(gx(4.15), gy(9.72), "3/213 CBP", fill="#c2410c", font_size=13.5, font_weight=800, halo_w=4.6))

        _draw_unit_with_halo_label(parts, "BN_HQ_MECH", gx(5.45), gy(9.20), "213th BN HQ", "", size_px=29.0, label_pos="below_right_staff", title_col="#334155", dx_label=-4.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_213hq")
        _draw_unit_with_halo_label(parts, "MORTAR_BTY", gx(3.85), gy(12.35), "120mm MTR", "6x 2S12", size_px=31.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_213mtr")
    else:
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(1.15), gy(2.82), "", "", size_px=31.0, dashed=False, prefix=f"{slug}_bp1a")
        parts.append(_halo_text(gx(1.15), gy(3.55), "BP-1A SBP (1/212)", fill="#991b1b", font_size=13.2, font_weight=800, halo_w=4.6))

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(3.45), gy(2.82), "", "", size_px=31.0, dashed=True, prefix=f"{slug}_bp2a")
        parts.append(_halo_text(gx(3.48), gy(3.58), "BP-2A CBP (2/212)", fill="#c2410c", font_size=13.2, font_weight=800, halo_w=4.8))

        _draw_unit_with_halo_label(parts, "MORTAR_BTY", gx(0.75), gy(5.85), "120mm MTR", "6x 2S12", size_px=31.0, label_pos="right", title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_212mtr")
        _draw_unit_with_halo_label(parts, "BN_HQ_MECH", gx(5.40), gy(4.85), "212th BN HQ", "", size_px=29.0, label_pos="below_right_staff", title_col="#991b1b", dx_label=-4.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_212hq")

        _draw_unit_with_halo_label(parts, "ENGINEER_CO", gx(0.45), gy(7.84), "MOD ENGR", "2x UMZ", size_px=27.0, label_pos="bottom", title_fs=13.2, sub_fs=13.2, prefix=f"{slug}_modeng")
        _draw_unit_with_halo_label(parts, "ATGM_PLT", gx(3.88), gy(6.95), "ATR ATGM", "6-9x Kornet", size_px=31.0, label_pos="bottom", dy_label=-2.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_atr")

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(1.22), gy(9.52), "", "", size_px=31.0, dashed=False, prefix=f"{slug}_bp1b")
        parts.append(_halo_text(gx(1.22), gy(10.26), "BP-1B SBP (1/213)", fill="#334155", font_size=13.2, font_weight=800, halo_w=4.6))

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(3.45), gy(9.52), "", "", size_px=31.0, dashed=True, prefix=f"{slug}_bp2b")
        parts.append(_halo_text(gx(3.48), gy(10.28), "BP-2B CBP (2/213)", fill="#c2410c", font_size=13.2, font_weight=800, halo_w=4.8))

        _draw_unit_with_halo_label(parts, "MORTAR_BTY", gx(0.95), gy(12.35), "120mm MTR", "6x 2S12", size_px=31.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_213mtr")
        _draw_unit_with_halo_label(parts, "BN_HQ_MECH", gx(3.32), gy(12.22), "213th BN HQ", "", size_px=29.0, label_pos="below_right_staff", title_col="#334155", dx_label=-14.0, dy_label=-1.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_213hq")

    # Shared BZ Depth Nodes: BDE FWD CP (5.35 km), 214th Tank CAR (5.72 km), DP 2 Star, FWD SA-19
    _draw_unit_with_halo_label(parts, "BDE_HQ_FWD", gx(5.35), gy(1.50), "BDE FWD CP", "R-149BMR", size_px=29.0, label_pos="below_right_staff", title_col="#991b1b", dx_label=-4.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_bdefwd")
    _draw_unit_with_halo_label(parts, "ARMOR_BN", car_cx, car_cy - 18.0, "214th TK BN", "31x MBT · CAR", size_px=34.0, title_col="#991b1b", dy_label=-3.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_214car")
    parts.append(draw_decision_point(gx(4.36), gy(6.16), number="2", r=17.0, color=HOSTILE_RED, cue_pos="left"))

    sa19_sub = "4-6x · Bound E" if is_maneuver else "4-6x · 2-5k"
    _draw_unit_with_halo_label(parts, "ADA_SHORAD_PLT", sa19_bz_x, sa19_bz_y, "FWD SA-19", sa19_sub, size_px=33.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_bzsa19")

    # --- SUPPORT ZONE (+7..+14 km, Tapered 10.0 km Core) ---
    _draw_unit_with_halo_label(parts, "RADAR_CBR_PLT", zoo_x, zoo_y, "ZOOPARK-1M CBR", "1-2x 1L219 · 3-6k", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_zoo")
    _draw_unit_with_halo_label(parts, "EW_PLT", gcs_x, gcs_y, "ORLAN / LEER-3 GCS", "2x KamAZ · 3-5 Air", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_gcs")
    _draw_unit_with_halo_label(parts, "RADAR_AD_PLT", dog_x, dog_y, "DOG EAR AD C2", "1x 9S80M (4-10k)", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_dog")

    _draw_unit_with_halo_label(parts, "FA_BN", fa_x, fa_y, "21st FA BN", "18x 2S19/2A65 · 90s", size_px=35.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_fa")
    _draw_unit_with_halo_label(parts, "MRL_BTY", mrl_x, mrl_y, "2511 MRL BTY", "6-18x BM-21", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_mrl")
    _draw_unit_with_halo_label(parts, "BDE_HQ_MAIN", toc_x, toc_y, "BDE MAIN TOC", "IFC / 1V12", size_px=30.0, label_pos="below_right_staff", title_col="#991b1b", dx_label=-4.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_toc")
    _draw_unit_with_halo_label(parts, "ADA_SAM_BTY", sa17_x, sa17_y, "SA-17 + TAR", "2-3x TELAR + 1x TAR", size_px=35.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_sa17")
    _draw_unit_with_halo_label(parts, "CSS_BN", css_x, css_y, "BTG CSS / BSB", "Ammo/Fuel (12-14k)", size_px=33.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_css")

    # Clean Unboxed Haloed Proximity & RFC Callouts (showing exact grid-verified bands + crisp 5px white CAD knock-out!)
    callouts = [
        (gx(8.85), gy(1.05), "POF -> ME EA-1", "#9a3412"),
        (gx(9.80), gy(5.18), "4.7 km (3-6k)", "#0369a1"),
        (gx(9.50), gy(6.50), "2.6 km (1-3k)", "#7c3aed"),
        (gx(10.45), gy(4.28), "RFC LOOP", "#7c3aed"),
        (gx(12.20), gy(7.90), "SHIELD", "#0284c7"),
        (gx(13.25), gy(5.75), "ADA COV", "#0284c7"),
        (gx(7.15), gy(11.65), "SILENT CUE", "#0e7490"),
    ]
    for cx, cy, txt, col in callouts:
        parts.append(_halo_text(cx, cy, txt, fill=col, font_size=13.2, font_weight=800, mono=True, halo_w=5.0))

    # Sleek Single-Row Bottom Legend Bar + 1:1 Grid Scale Bookend
    _draw_fullbleed_bottom_legend_bar(parts, x0=grid_x0, y_bar=890.0, bar_w=grid_w, slug=slug, mode="DEFENSE")
    parts.append("</svg>")

    svg = "\n".join(parts)
    if out_path is not None:
        out_p = Path(out_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(svg)
    return svg


def _render_multi_bn_offense_fullbleed_1to1_svg(
    ruleset: EffectiveRuleSet,
    mode: str,
    out_path: str | Path | None = None,
) -> str:
    """Render TRUE 1:1 Square-Kilometer Full-Bleed Offensive Front Cards (`P11` Integrated Attack / `P13` Dispersed Attack).

    Exact 1:1 Metric Grid:
    - E-W Depth: `-12 km` (West / Deep OBJ) to `+14 km` (East / Fire Group & 2E Follow) (`26 km` @ `58.0 px/km` = `1,508 px`)
    - N-S Frontage: `0 km` to `14 km` (`14 km` @ `58.0 px/km` = `812 px`)
    - Every grid square is literally `58.0 x 58.0 px` = `1.000 x 1.000 km`, >=13.2px SVG text (>=9.5pt printed).
    """
    is_dispersed = mode == "DISPERSED"
    dt = ruleset.doctemp
    bde = ruleset.bde

    slug = f"dt_{_slugify(dt.id)}_{_slugify(bde.id.value)}"
    m_red = f"{slug}_arrow_red"
    m_teal = f"{slug}_arrow_teal"
    m_sky = f"{slug}_arrow_sky"
    m_vio = f"{slug}_arrow_violet"

    w, h = 1620, 936
    px_per_km = 58.0
    km_x_min, km_x_max = -12, 14
    km_y_max = 14
    grid_x0 = 56.0
    grid_y0 = 36.0
    grid_w = (km_x_max - km_x_min) * px_per_km  # 1508.0
    grid_h = km_y_max * px_per_km               # 812.0
    y_frame0 = 6.0
    frame_h = (grid_y0 - y_frame0) + grid_h     # 842.0

    def gx(x_km: float) -> float:
        return grid_x0 + (x_km - km_x_min) * px_per_km

    def gy(y_km: float) -> float:
        return grid_y0 + y_km * px_per_km

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'preserveAspectRatio="xMidYMid meet" style="font-family: {_FONT_STACK}; background:#ffffff;">',
        "<defs>",
        f'  <marker id="{m_red}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto-start-reverse"><path d="M 0 1 L 9 5 L 0 9 z" fill="#b91c1c"/></marker>',
        f'  <marker id="{m_teal}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#0e7490"/></marker>',
        f'  <marker id="{m_sky}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#0284c7"/></marker>',
        f'  <marker id="{m_vio}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#7c3aed"/></marker>',
        "</defs>",
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="#ffffff"/>',
        f'<rect x="{grid_x0:.1f}" y="{y_frame0:.1f}" width="{grid_w:.1f}" height="{frame_h:.1f}" rx="5" fill="#ffffff" stroke="#94a3b8" stroke-width="1.6"/>',
    ]

    # 3 Doctrinal Offensive Zone Washes
    mid_hdr = (
        "3-AXIS SEAM INFIL, FEINT & BYPASS ZONE (11-14 km WIDE × 10 km)"
        if is_dispersed
        else "MASSED BREACH & ASSAULT ZONE (4.5-6.5 km BREACH × 10 km)"
    )
    z_defs = [
        ("DEEP RECON & OBJECTIVE ZONE (-12..-4 km)", -12.0, -4.0, "#fffbeb", "#92400e", 13.8),
        (mid_hdr, -4.0, 6.0, "#fef2f2", "#991b1b", 13.5),
        ("FWD FIRE GROUP, C2 & 2E FOLLOW (+6..+14 km)", 6.0, 14.0, "#f5f3ff", "#5b21b6", 13.4),
    ]
    for zlabel, z1, z2, bg, fg, zfs in z_defs:
        zx1, zx2 = gx(z1), gx(z2)
        parts.append(f'<rect x="{zx1:.1f}" y="{y_frame0:.1f}" width="{zx2-zx1:.1f}" height="{frame_h:.1f}" fill="{bg}" opacity="0.38"/>')
        parts.append(_halo_text((zx1 + zx2) * 0.5, y_frame0 + 20.5, zlabel, fill=fg, font_size=zfs, font_weight=800, halo_w=4.0))
    parts.append(f'<line x1="{grid_x0:.1f}" y1="{grid_y0:.1f}" x2="{grid_x0+grid_w:.1f}" y2="{grid_y0:.1f}" stroke="#cbd5e1" stroke-width="1.1"/>')

    sz_y1_km, sz_y2_km = 1.9, 11.9
    left_cal = (
        "S  <---  DISPERSED 3-AXIS FRONT: 11-14 KM  --->  N"
        if is_dispersed
        else "S  <---  BREACH CORRIDOR: 4.5-6.5 KM  |  SCREEN: 12 KM  --->  N"
    )
    _draw_true_km_grid_and_calipers(
        parts,
        grid_x0=grid_x0,
        grid_y0=grid_y0,
        km_x_min=km_x_min,
        km_x_max=km_x_max,
        km_y_max=km_y_max,
        px_per_km=px_per_km,
        left_caliper_label=left_cal,
        right_caliper_label="FIRE GROUP & C2 CORE: 8-10 KM",
        sz_y1_km=sz_y1_km,
        sz_y2_km=sz_y2_km,
        skip_x_kms=(-4, 3, 6),
    )

    # Div/BDE ADA Umbrella Halo in Support Zone (+10.45..+13.85 km)
    parts.append(
        f'<rect x="{gx(10.45):.1f}" y="{gy(sz_y1_km):.1f}" width="{gx(13.85)-gx(10.45):.1f}" height="{gy(sz_y2_km)-gy(sz_y1_km):.1f}" rx="12" '
        f'fill="#e0f2fe" fill-opacity="0.24" stroke="#0284c7" stroke-width="1.4" stroke-dasharray="6 4"/>'
    )

    # Phase Lines (East-to-West OPFOR Attack: PL LD/LC -> PL BREACH or PL SEAM -> PL OBJ / LOA)
    pl_top = grid_y0 + 2.0
    pl_bot = grid_y0 + grid_h - 4.0
    parts.append(draw_phase_line(gx(3.0), pl_top, pl_bot, name="PL LD / LC", color="#991B1B", dashed=True))
    parts.append(
        draw_phase_line(
            gx(-1.6),
            pl_top,
            pl_bot,
            name="PL SEAM / INFIL" if is_dispersed else "PL BREACH / SBF",
            color="#92400E",
            dashed=True,
        )
    )
    parts.append(
        draw_phase_line(
            gx(-10.5),
            pl_top,
            pl_bot,
            name="PL CONVERGE / LOA" if is_dispersed else "PL LOA / OBJ",
            color="#1E293B",
            dashed=True,
        )
    )
    parts.append(draw_phase_line(gx(6.0), pl_top, pl_bot, name="PL FIRE GRP", color="#5B21B6", dashed=True))

    tfs, sfs = 13.8, 13.2

    if not is_dispersed:
        # =====================================================================
        # P11 MULTI-BN INTEGRATED ATTACK (MASSED FIX -> BREACH-1 -> EXPLOIT)
        # =====================================================================
        # Western Objective (OBJ 1)
        obj_cx, obj_cy = gx(-7.95), gy(5.35)
        parts.append(
            f'<ellipse cx="{obj_cx:.1f}" cy="{obj_cy:.1f}" rx="98" ry="64" '
            f'fill="rgba(185,28,28,0.09)" stroke="#b91c1c" stroke-width="2.4"/>'
        )
        parts.append(_halo_text(obj_cx, obj_cy - 10.0, "OBJ 1 (RUPTURE)", fill="#991b1b", font_size=14.2, font_weight=900, halo_w=4.8))
        parts.append(_halo_text(obj_cx, obj_cy + 11.0, "214th Spearhead (+16m)", fill="#7f1d1d", font_size=13.2, font_weight=800, halo_w=4.4))

        # Blue Defensive Belt & FM 1-02.2 BREACH-1 Funnel Graphic at x = -2.10 km
        bx_belt = gx(-2.10)
        parts.append(f'<rect x="{bx_belt-9:.1f}" y="{gy(2.75):.1f}" width="18" height="{gy(4.55)-gy(2.75):.1f}" rx="2" fill="rgba(2,132,199,0.14)" stroke="#0284c7" stroke-width="1.8" stroke-dasharray="5 3"/>')
        parts.append(f'<rect x="{bx_belt-9:.1f}" y="{gy(6.25):.1f}" width="18" height="{gy(8.05)-gy(6.25):.1f}" rx="2" fill="rgba(2,132,199,0.14)" stroke="#0284c7" stroke-width="1.8" stroke-dasharray="5 3"/>')
        # Flared UR-77 / IMR-3M Breach Lane Rails across y = 4.75..6.05 km
        for ry_k, sgn in ((4.75, -1.0), (6.05, 1.0)):
            ry_p = gy(ry_k)
            parts.append(f'<line x1="{gx(-2.85):.1f}" y1="{ry_p:.1f}" x2="{gx(-1.35):.1f}" y2="{ry_p:.1f}" stroke="#b45309" stroke-width="2.7"/>')
            parts.append(f'<line x1="{gx(-1.35):.1f}" y1="{ry_p:.1f}" x2="{gx(-1.12):.1f}" y2="{ry_p + sgn*11:.1f}" stroke="#b45309" stroke-width="2.4"/>')
            parts.append(f'<line x1="{gx(-2.85):.1f}" y1="{ry_p:.1f}" x2="{gx(-3.08):.1f}" y2="{ry_p + sgn*11:.1f}" stroke="#b45309" stroke-width="2.4"/>')
        parts.append(_halo_text(gx(-3.35), gy(2.42), "BLUE BELT + BREACH-1 (UR-77)", fill="#0369a1", font_size=13.4, font_weight=800, halo_w=4.8))

        # Sector & Wave Headers
        parts.append(_halo_text(gx(0.65), gy(0.62), "SE 1 // 211th FIXING & SBF BN (54 Sq Breach+Fix)", fill="#92400e", font_size=13.8, font_weight=800, halo_w=4.8))
        parts.append(_halo_text(gx(0.95), gy(3.62), "ME // 212th MAIN ASSAULT (4.5-6.5k)", fill="#991b1b", font_size=13.8, font_weight=900, halo_w=5.0))
        parts.append(_halo_text(gx(4.05), gy(9.80), "SE 2 // 213th FOLLOW & SUPPORT", fill="#334155", font_size=13.5, font_weight=800, halo_w=4.8))

        # Offensive Axes of Advance (Solid RED_MAIN_ATK & RED_SUPP_ATK) + FIX Tasks + TRPs
        parts.append(
            draw_axis_of_advance(
                [(gx(2.75), gy(5.42)), (gx(-2.10), gy(5.42)), (gx(-6.15), gy(5.32))],
                kind="RED_MAIN_ATK",
                label="MAIN ASSAULT (212th)",
                width=24.0,
                label_fraction=0.76,
            )
        )
        parts.append(
            draw_axis_of_advance(
                [(gx(4.05), gy(7.45)), (gx(1.05), gy(6.40)), (gx(-2.10), gy(5.72)), (gx(-6.15), gy(5.68))],
                kind="RED_MAIN_ATK",
                label="214th EXPLOIT (+16m)",
                width=21.0,
                label_fraction=0.38,
            )
        )
        parts.append(
            draw_axis_of_advance(
                [(gx(3.55), gy(11.05)), (gx(0.20), gy(10.45)), (gx(-2.80), gy(9.55))],
                kind="RED_SUPP_ATK",
                label="FOLLOW & SPT (213th)",
                width=19.0,
                label_fraction=0.56,
            )
        )
        parts.append(draw_obstacle_or_task("FIX", [(gx(-0.35), gy(3.20)), (gx(-1.85), gy(3.45))], label="FIX (8514)", color=HOSTILE_RED))
        parts.append(draw_obstacle_or_task("FIX", [(gx(-0.35), gy(7.55)), (gx(-1.85), gy(7.20))], label="FIX (8514)", color=HOSTILE_RED))
        parts.append(draw_trp(gx(-2.60), gy(3.80), code="101", stroke=HOSTILE_RED, arm=10.5))
        parts.append(draw_trp(gx(-2.60), gy(6.85), code="102", stroke=HOSTILE_RED, arm=10.5))
        parts.append(draw_trp(gx(-6.80), gy(4.15), code="103", stroke=HOSTILE_RED, arm=10.5))

        # 214th Tank Exploitation Spearhead Assembly Coil + DP 1 Star
        exp_cx, exp_cy = gx(4.85), gy(7.60)
        parts.append(draw_assembly_area(exp_cx, exp_cy + 4.0, 68.0, 62.0, label="", stroke="#991B1B", dashed=True))
        parts.append(_halo_text(exp_cx, exp_cy - 64.0, "EXPLOIT COIL (+16m)", fill="#991b1b", font_size=13.2, font_weight=800, halo_w=4.8))
        parts.append(draw_decision_point(gx(2.75), gy(6.28), number="1", r=16.5, color=HOSTILE_RED, cue_pos="top"))

        # Indirect-Fire Preparation & Rolling Barrage Arcs from 21st FA & 2511 MRL
        parts.append(f'<path d="M {gx(11.7):.1f},{gy(2.45):.1f} Q {gx(5.0):.1f},{gy(0.75):.1f} {gx(-2.40):.1f},{gy(3.65):.1f}" fill="none" stroke="#9a3412" stroke-width="1.6" stroke-dasharray="6 4" marker-end="url(#{m_red})" opacity="0.52"/>')
        parts.append(f'<path d="M {gx(11.7):.1f},{gy(4.55):.1f} Q {gx(3.8):.1f},{gy(2.15):.1f} {gx(-6.65):.1f},{gy(4.15):.1f}" fill="none" stroke="#9a3412" stroke-width="1.5" stroke-dasharray="6 4" marker-end="url(#{m_red})" opacity="0.44"/>')

        # Unit Symbols: 211th Fixing/SBF, 212th Main Assault, Engr/AT, 213th Follow & Spt, 214th Exploit
        _draw_unit_with_halo_label(parts, "ATGM_PLT", gx(-0.45), gy(1.30), "AT OVERWATCH", "6-9x Kornet", size_px=31.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_ato")
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(1.15), gy(2.25), "1/211 SBF (N)", "10x APC · 9 Sq", size_px=33.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_1_211")
        _draw_unit_with_halo_label(parts, "BN_HQ_MECH", gx(2.55), gy(2.05), "211th BN HQ", "", size_px=29.0, label_pos="below_right_staff", title_col="#92400e", dx_label=-4.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_211hq")

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(-0.75), gy(4.25), "1/212 Breach", "10x APC · 9 Sq", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_1_212")
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(0.95), gy(4.25), "2/212 Assault", "10x APC · 9 Sq", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_2_212")
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(2.55), gy(4.25), "3/212 Widen", "10x APC · 9 Sq", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_3_212")
        _draw_unit_with_halo_label(parts, "BN_HQ_MECH", gx(3.90), gy(3.55), "212th BN HQ", "", size_px=29.0, label_pos="below_right_staff", title_col="#991b1b", dx_label=-4.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_212hq")
        _draw_unit_with_halo_label(parts, "MORTAR_BTY", gx(4.15), gy(5.15), "120mm MTR", "6x 2S12", size_px=31.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_212mtr")

        _draw_unit_with_halo_label(parts, "ENGINEER_CO", gx(0.45), gy(6.85), "BREACH ENGR", "UR-77 / IMR-3M", size_px=31.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_breng")
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(-0.15), gy(8.45), "2/211 SBF (S)", "10x APC · 9 Sq", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_2_211")
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(1.75), gy(8.45), "3/211 Flank", "10x APC · 9 Sq", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_3_211")
        _draw_unit_with_halo_label(parts, "MORTAR_BTY", gx(3.65), gy(8.45), "120mm MTR", "6x 2S12 Smoke", size_px=31.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_211mtr")

        _draw_unit_with_halo_label(parts, "MECH_APC_BN", gx(3.75), gy(11.45), "213th MECH BN", "30x APC · F&S", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_213bn")
        _draw_unit_with_halo_label(parts, "ARMOR_BN", exp_cx, exp_cy - 16.0, "214th TK BN", "31x MBT · Spearhead", size_px=35.0, title_col="#991b1b", dy_label=-2.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_214exp")

    else:
        # =====================================================================
        # P13 MULTI-BN DISPERSED ATTACK (3-AXIS SEAM INFIL, FEINT & BYPASS)
        # =====================================================================
        obj_cx, obj_cy = gx(-8.25), gy(6.35)
        parts.append(
            f'<ellipse cx="{obj_cx:.1f}" cy="{obj_cy:.1f}" rx="102" ry="72" '
            f'fill="rgba(185,28,28,0.09)" stroke="#b91c1c" stroke-width="2.4" stroke-dasharray="9 4"/>'
        )
        parts.append(_halo_text(obj_cx, obj_cy - 11.0, "OBJ 1 (CONVERGE)", fill="#991b1b", font_size=14.2, font_weight=900, halo_w=4.8))
        parts.append(_halo_text(obj_cx, obj_cy + 11.0, "3-Axis + 214th (+18m)", fill="#7f1d1d", font_size=13.2, font_weight=800, halo_w=4.4))

        # Two Isolated Blue Strongpoints BYPASSED cleanly via Open Seams!
        for sp_y_km, sp_lbl in ((4.35, "BLUE SP-1 (BYPASSED)"), (9.20, "BLUE SP-2 (PINNED)")):
            parts.append(
                f'<ellipse cx="{gx(-2.65):.1f}" cy="{gy(sp_y_km):.1f}" rx="54" ry="26" '
                f'fill="rgba(2,132,199,0.12)" stroke="#0284c7" stroke-width="1.8" stroke-dasharray="5 3"/>'
            )
            parts.append(_halo_text(gx(-2.65), gy(sp_y_km) + 4.0, sp_lbl, fill="#0369a1", font_size=13.2, font_weight=800, halo_w=4.4))

        # 3 Separated Axis Headers (11-14 km wide!)
        parts.append(_halo_text(gx(0.90), gy(0.62), "AXIS NORTH // 213th FLANK BYPASS DET (100% Mounted)", fill="#334155", font_size=13.6, font_weight=800, halo_w=4.8))
        parts.append(_halo_text(gx(1.05), gy(6.02), "AXIS CENTER // ME 212th SEAM INFIL DET (100% Mounted)", fill="#991b1b", font_size=13.8, font_weight=900, halo_w=5.0))
        parts.append(_halo_text(gx(0.95), gy(10.02), "AXIS SOUTH // SE 1 211th FEINT & FIX DET (27 Sq)", fill="#92400e", font_size=13.6, font_weight=800, halo_w=4.8))

        # 3 Parallel Multi-Corridor Offensive Vectors + 214th Convergence Vector
        parts.append(
            draw_axis_of_advance(
                [(gx(3.20), gy(1.42)), (gx(-3.60), gy(1.42)), (gx(-6.60), gy(5.30))],
                kind="RED_SUPP_ATK",
                label="N FLANK BYPASS (213th)",
                width=19.0,
                label_fraction=0.58,
            )
        )
        parts.append(
            draw_axis_of_advance(
                [(gx(3.20), gy(6.58)), (gx(-2.60), gy(6.52)), (gx(-6.40), gy(6.42))],
                kind="RED_MAIN_ATK",
                label="SEAM INFIL (212th ME)",
                width=23.0,
                label_fraction=0.72,
            )
        )
        parts.append(
            draw_axis_of_advance(
                [(gx(2.55), gy(10.82)), (gx(-1.25), gy(10.35))],
                kind="RED_CATK",
                label="FEINT (8515)",
                width=18.0,
                label_fraction=0.50,
            )
        )
        parts.append(
            draw_axis_of_advance(
                [(gx(3.95), gy(4.85)), (gx(0.60), gy(5.30)), (gx(-3.80), gy(5.78)), (gx(-6.45), gy(6.02))],
                kind="RED_MAIN_ATK",
                label="214th CONVERGE (+18m)",
                width=19.5,
                label_fraction=0.58,
            )
        )
        parts.append(draw_obstacle_or_task("FIX", [(gx(-1.25), gy(9.65)), (gx(-2.15), gy(9.35))], label="FIX (8514)", color=HOSTILE_RED))
        parts.append(draw_trp(gx(-2.65), gy(8.55), code="201", stroke=HOSTILE_RED, arm=10.0))
        parts.append(draw_trp(gx(-7.25), gy(5.35), code="202", stroke=HOSTILE_RED, arm=10.0))

        # 214th Tank Mobile Exploitation Reserve Coil + DP 1 Star
        exp_cx, exp_cy = gx(4.85), gy(4.45)
        parts.append(draw_assembly_area(exp_cx, exp_cy + 4.0, 68.0, 60.0, label="", stroke="#991B1B", dashed=True))
        parts.append(_halo_text(exp_cx, exp_cy - 62.0, "MOBILE RES (+18m)", fill="#991b1b", font_size=13.2, font_weight=800, halo_w=4.8))
        parts.append(draw_decision_point(gx(3.20), gy(4.15), number="1", r=16.5, color=HOSTILE_RED, cue_pos="top"))

        parts.append(f'<path d="M {gx(11.7):.1f},{gy(2.45):.1f} Q {gx(4.8):.1f},{gy(0.75):.1f} {gx(-7.15):.1f},{gy(5.30):.1f}" fill="none" stroke="#9a3412" stroke-width="1.6" stroke-dasharray="6 4" marker-end="url(#{m_red})" opacity="0.50"/>')
        parts.append(f'<path d="M {gx(11.7):.1f},{gy(4.55):.1f} Q {gx(5.2):.1f},{gy(7.6):.1f} {gx(-2.55):.1f},{gy(8.55):.1f}" fill="none" stroke="#9a3412" stroke-width="1.5" stroke-dasharray="6 4" marker-end="url(#{m_red})" opacity="0.44"/>')

        # Axis North: 213th Flank Bypass Detachment (100% Mounted, cleanly below y=1.42 shaft)
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(-1.45), gy(2.22), "1/213 Bypass", "10x APC · Mtd", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_1_213")
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(0.55), gy(2.22), "2/213 Sweep", "10x APC · Mtd", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_2_213")
        _draw_unit_with_halo_label(parts, "BN_HQ_MECH", gx(2.35), gy(2.12), "213th BN HQ", "", size_px=29.0, label_pos="below_right_staff", title_col="#334155", dx_label=-4.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_213hq")

        # Axis Center: 212th Seam Infiltration Detachment (100% Mounted, cleanly below y=6.58 shaft) + Engr/AT
        _draw_unit_with_halo_label(parts, "ATGM_PLT", gx(0.35), gy(3.65), "SEAM ATGM", "6-9x Kornet", size_px=31.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_sat")
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(-1.25), gy(7.35), "1/212 Seam", "10x APC · Mtd", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_1_212")
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(0.75), gy(7.35), "2/212 Thrust", "10x APC · Mtd", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_2_212")
        _draw_unit_with_halo_label(parts, "BN_HQ_MECH", gx(2.55), gy(7.25), "212th BN HQ", "", size_px=29.0, label_pos="below_right_staff", title_col="#991b1b", dx_label=-4.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_212hq")
        _draw_unit_with_halo_label(parts, "ENGINEER_CO", gx(2.35), gy(8.80), "MOBILITY ENGR", "IMR-3M / UMZ", size_px=31.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_meng")

        # Axis South: 211th Feint / Fixing Detachment (27 Dismount Squads, cleanly below y=10.82 shaft)
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(-0.85), gy(11.65), "1/211 Feint", "10x APC · 9 Sq", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_1_211")
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", gx(0.95), gy(11.65), "2/211 Fix", "10x APC · 9 Sq", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_2_211")
        _draw_unit_with_halo_label(parts, "BN_HQ_MECH", gx(2.45), gy(11.55), "211th BN HQ", "", size_px=29.0, label_pos="below_right_staff", title_col="#92400e", dx_label=-4.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_211hq")
        _draw_unit_with_halo_label(parts, "MORTAR_BTY", gx(3.75), gy(12.55), "120mm MTR", "6x 2S12 Smoke", size_px=30.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_211mtr")

        _draw_unit_with_halo_label(parts, "ARMOR_BN", exp_cx, exp_cy - 15.0, "214th TK BN", "31x MBT · Exploit", size_px=35.0, title_col="#991b1b", dy_label=-2.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_214exp")

    # =========================================================================
    # DEEP RECON SCREEN (-11.2..-5.5 km) + 3x AIRBORNE UAV ORBITS + SUPPORT ZONE
    # =========================================================================
    _draw_unit_with_halo_label(parts, "ARMOR_RECON_CO", gx(-10.8), gy(1.30), "1x DTG RECON", "2-3x BRM-3K (-11k)", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_dtg")
    _draw_unit_with_halo_label(parts, "RADAR_GSR_SQD", gx(-8.2), gy(1.30), "CREDO-M1 (N)", "Deep OBJ OP", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_gsrn")
    _draw_unit_with_halo_label(parts, "ARMOR_RECON_CO", gx(-5.6 if not is_dispersed else -6.45), gy(2.45 if not is_dispersed else 2.40), "1x BTG RECON", "2x BRM-3K · Seam", size_px=33.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_btg")
    _draw_unit_with_halo_label(parts, "RADAR_GSR_SQD", gx(-9.2), gy(12.45), "CREDO-M1 (S)", "Reserve Watch", size_px=32.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_gsrs")

    uav1_x, uav1_y = gx(-10.1), gy(3.25)
    uav2_x, uav2_y = gx(-10.0), gy(9.85)
    uav3_x, uav3_y = gx(-4.65), gy(8.35 if not is_dispersed else 11.45)

    zoo_x, zoo_y = gx(8.50), gy(3.20)
    gcs_x, gcs_y = gx(9.40), gy(7.60)
    dog_x, dog_y = gx(8.50), gy(11.50)
    fa_x, fa_y = gx(12.20), gy(2.55)
    mrl_x, mrl_y = gx(12.20), gy(4.55)
    toc_x, toc_y = gx(11.80), gy(6.60)
    sa17_x, sa17_y = gx(12.20), gy(8.95)
    tk24_x, tk24_y = gx(12.20), gy(11.15)
    sa19_bz_x, sa19_bz_y = gx(5.40), gy(12.50)

    parts.append(f'<path d="M {uav2_x+64:.1f},{uav2_y-4:.1f} Q {gx(0.2):.1f},{gy(8.6):.1f} {gcs_x-28:.1f},{gcs_y+2:.1f}" fill="none" stroke="#7c3aed" stroke-width="1.8" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.68"/>')
    parts.append(f'<path d="M {uav1_x+64:.1f},{uav1_y:.1f} Q {gx(2.2):.1f},{gy(1.25):.1f} {fa_x-28:.1f},{fa_y:.1f}" fill="none" stroke="#7c3aed" stroke-width="1.9" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.78"/>')

    parts.append(_air_uav_orbit_graphic(uav1_x, uav1_y, "Orlan-10 #1 (RISTA)", "OBJ / Reserve Watch", rx=64.0, ry=19.0, size_px=28.0, prefix=f"{slug}_uav1"))
    parts.append(_air_uav_orbit_graphic(uav2_x, uav2_y, "Leer-3 EW/DF", "Fixes Blue TOC / Q-53", rx=64.0, ry=19.0, size_px=28.0, prefix=f"{slug}_uav2"))
    parts.append(_air_uav_orbit_graphic(uav3_x, uav3_y, "Orlan #2 / ZALA", "Breach / Seam RFC", rx=52.0, ry=18.5, size_px=28.0, prefix=f"{slug}_uav3"))

    # Forward C2 & Escort SHORAD
    _draw_unit_with_halo_label(parts, "BDE_HQ_FWD", gx(5.15), gy(1.50), "BDE FWD CP", "R-149BMR (Fwd)", size_px=29.0, label_pos="below_right_staff", title_col="#991b1b", dx_label=-4.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_bdefwd")
    _draw_unit_with_halo_label(parts, "ADA_SHORAD_PLT", sa19_bz_x, sa19_bz_y, "FWD SA-19", "4-6x · Escort", size_px=33.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_bzsa19")

    # Support Zone Tethers + Nodes (including 24th Tank 2nd-Echelon Follow & Assume!)
    parts.append(f'<line x1="{gcs_x+24:.1f}" y1="{gcs_y-12:.1f}" x2="{toc_x-24:.1f}" y2="{toc_y+14:.1f}" stroke="#7c3aed" stroke-width="2.1" stroke-dasharray="6 3"/>')
    parts.append(f'<path d="M {toc_x-6:.1f},{toc_y-30:.1f} Q {gx(11.15):.1f},{gy(4.4):.1f} {fa_x-22:.1f},{fa_y+28:.1f}" fill="none" stroke="#7c3aed" stroke-width="2.0" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.84"/>')
    parts.append(f'<line x1="{zoo_x+22:.1f}" y1="{zoo_y+24:.1f}" x2="{toc_x-22:.1f}" y2="{toc_y-18:.1f}" stroke="#0369a1" stroke-width="2.0" stroke-dasharray="6 3"/>')
    parts.append(f'<line x1="{sa17_x-6:.1f}" y1="{sa17_y-30:.1f}" x2="{toc_x+16:.1f}" y2="{toc_y+46:.1f}" stroke="#0284c7" stroke-width="2.1" stroke-dasharray="6 3" marker-end="url(#{m_sky})"/>')
    parts.append(f'<path d="M {sa17_x+28:.1f},{sa17_y-10:.1f} Q {gx(13.65):.1f},{gy(5.6):.1f} {fa_x+28:.1f},{fa_y+16:.1f}" fill="none" stroke="#0284c7" stroke-width="2.0" stroke-dasharray="6 3" marker-end="url(#{m_sky})"/>')
    parts.append(f'<line x1="{dog_x-28:.1f}" y1="{dog_y+8:.1f}" x2="{sa19_bz_x+32:.1f}" y2="{sa19_bz_y-4:.1f}" stroke="#0e7490" stroke-width="2.1" stroke-dasharray="6 3" marker-end="url(#{m_teal})"/>')

    _draw_unit_with_halo_label(parts, "RADAR_CBR_PLT", zoo_x, zoo_y, "ZOOPARK-1M CBR", "1-2x · Counter-Q53", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_zoo")
    _draw_unit_with_halo_label(parts, "EW_PLT", gcs_x, gcs_y, "ORLAN / LEER-3 GCS", "2x KamAZ · 3-5 Air", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_gcs")
    _draw_unit_with_halo_label(parts, "RADAR_AD_PLT", dog_x, dog_y, "DOG EAR AD C2", "1x 9S80M (4-10k)", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_dog")

    _draw_unit_with_halo_label(parts, "FA_BN", fa_x, fa_y, "21st FA GRP", "18x 2S19 · Fwd PAA", size_px=35.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_fa")
    _draw_unit_with_halo_label(parts, "MRL_BTY", mrl_x, mrl_y, "2511 MRL BTY", "6-18x Prima / Grad", size_px=34.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_mrl")
    _draw_unit_with_halo_label(parts, "BDE_HQ_MAIN", toc_x, toc_y, "BDE MAIN TOC", "IFC / 1V12 (Fwd)", size_px=30.0, label_pos="below_right_staff", title_col="#991b1b", dx_label=-4.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_toc")
    _draw_unit_with_halo_label(parts, "ADA_SAM_BTY", sa17_x, sa17_y, "SA-17 + TAR", "2-3x TELAR + 1x TAR", size_px=35.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_sa17")
    _draw_unit_with_halo_label(parts, "ARMOR_BN", tk24_x, tk24_y, "24th TK BTG (2E)", "Follow & Assume", size_px=34.0, title_col="#7f1d1d", title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_24tk2e")

    callouts = [
        (gx(8.85), gy(1.05), "PREP -> BREACH / OBJ", "#9a3412"),
        (gx(9.80), gy(5.18), "4.7 km (3-6k)", "#0369a1"),
        (gx(9.50), gy(6.50), "2.6 km (1-3k)", "#7c3aed"),
        (gx(10.45), gy(4.28), "RFC LOOP", "#7c3aed"),
        (gx(12.20), gy(7.90), "SHIELD", "#0284c7"),
        (gx(13.25), gy(5.75), "ADA COV", "#0284c7"),
        (gx(7.05), gy(11.65), "SILENT CUE", "#0e7490"),
    ]
    for cx, cy, txt, col in callouts:
        parts.append(_halo_text(cx, cy, txt, fill=col, font_size=13.2, font_weight=800, mono=True, halo_w=5.0))

    _draw_fullbleed_bottom_legend_bar(parts, x0=grid_x0, y_bar=890.0, bar_w=grid_w, slug=slug, mode="OFFENSE")
    parts.append("</svg>")

    svg = "\n".join(parts)
    if out_path is not None:
        out_p = Path(out_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(svg)
    return svg


# =============================================================================
# STAR SHOWPIECES: P05 BTG AREA DEFENSE & P09 BTG MANEUVER DEFENSE (1620x936)
# =============================================================================

def _render_multi_bn_defense_svg(
    ruleset: EffectiveRuleSet,
    mode: str,
    out_path: str | Path | None = None,
    *,
    catalog_embed: bool = False,
) -> str:
    """Render Sprint v16.1 full-page 11x17 (1620x936) Multi-BN Area Defense (P05) or Maneuver Defense (P09).

    - `catalog_embed=True`: delegates to `_render_multi_bn_defense_fullbleed_1to1_svg` with true 1:1
      square-km grid (`58 px/km`), discrete realistic minefield panels, and vertical Frontage Calipers.
    - `catalog_embed=False`: standalone 1-page print preserving self-contained header, right sidebar,
      footer strip, and synced discrete realistic DZ minefield panels.
    """
    if catalog_embed:
        return _render_multi_bn_defense_fullbleed_1to1_svg(ruleset, mode, out_path=out_path)
    is_maneuver = mode == "MANEUVER"
    dt = ruleset.doctemp
    bde = ruleset.bde

    slug = f"dt_{_slugify(dt.id)}_{_slugify(bde.id.value)}"
    m_red = f"{slug}_arrow_red"
    m_teal = f"{slug}_arrow_teal"
    m_sky = f"{slug}_arrow_sky"
    m_vio = f"{slug}_arrow_violet"

    w, h = 1620, 936
    if catalog_embed:
        x0, y0, box_w, box_h = 18.0, 6.0, 1584.0, 856.0
    else:
        x0, y0, box_w, box_h = 18.0, 78.0, 1228.0, 804.0

    # Linear coordinate mappers:
    # - Standalone (catalog_embed=False): sx(x) == x, sy(y) == y identically.
    # - Full-bleed Catalog Front (catalog_embed=True): expands +29.0% horizontally across 1,584px and +6.5% vertically!
    def sx(x_ref: float) -> float:
        return x0 + ((x_ref - 18.0) / 1228.0) * box_w

    def sy(y_ref: float) -> float:
        return y0 + ((y_ref - 78.0) / 804.0) * box_h

    # Scale helpers for print-table full-bleed icons & typography
    def ico(sz: float) -> float:
        return round(sz + 4.5, 1) if catalog_embed else sz

    def hq_ico(sz: float) -> float:
        return round(sz + 3.5, 1) if catalog_embed else sz

    tfs = 14.2 if catalog_embed else 13.6
    sfs = 13.5 if catalog_embed else 13.2

    # Piecewise-linear horizontal mapping:
    # DZ (-12..0 km) | BZ (0..+7 km) | SZ (+7..+14 km)
    dz_end = sx(466.0)
    bz_end = sx(918.0)

    def km_to_x(km: float) -> float:
        if km <= 0.0:
            return x0 + ((km + 12.0) / 12.0) * (dz_end - x0)
        if km <= 7.0:
            return dz_end + (km / 7.0) * (bz_end - dz_end)
        return bz_end + ((km - 7.0) / 7.0) * (x0 + box_w - bz_end)

    fx = dz_end
    sz_x = bz_end

    title_txt = (
        "L0 DOCTEMP // BTG MANEUVER DEFENSE — MULTI-BN SEQUENTIAL DELAY (ME / SE / CAR)"
        if is_maneuver
        else "L0 DOCTEMP // BTG AREA DEFENSE — MULTI-BATTALION LAYDOWN (ME / SE / CAR)"
    )
    sub_txt = (
        "Reinforced Mech BTG (NTC Primary: 21st APC [BTR-80A+T-90A] / Variant: 111th IFV [BMP-3M+T-90M]) | TC 7-100.2 Ch.4 | MIL-STD-2525D & FM 1-02.2"
    )

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'preserveAspectRatio="xMidYMid meet" style="font-family: {_FONT_STACK}; background:#ffffff;">',
        "<defs>",
        f'  <marker id="{m_red}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto-start-reverse"><path d="M 0 1 L 9 5 L 0 9 z" fill="#b91c1c"/></marker>',
        f'  <marker id="{m_teal}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#0e7490"/></marker>',
        f'  <marker id="{m_sky}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#0284c7"/></marker>',
        f'  <marker id="{m_vio}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#7c3aed"/></marker>',
        "</defs>",
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="#ffffff"/>',
    ]
    if not catalog_embed:
        parts.extend(
            [
                f'<rect x="14" y="10" width="{w-28}" height="58" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.5"/>',
                '<rect x="14" y="10" width="7" height="58" rx="2" fill="#b91c1c"/>',
                f'<text x="32" y="35" font-size="20.0" font-weight="800" fill="#0f172a">{escape(title_txt)}</text>',
                f'<text x="32" y="57" font-size="13.4" font-weight="600" fill="#334155">{escape(sub_txt)}</text>',
                f'<rect x="{w-312}" y="19" width="150" height="27" rx="4" fill="#1e293b"/>',
                f'<text x="{w-237}" y="37.5" text-anchor="middle" font-size="13.2" font-weight="800" fill="#ffffff">L0 WHITE-SHEET</text>',
                f'<rect x="{w-154}" y="19" width="130" height="27" rx="4" fill="#15803d"/>',
                f'<text x="{w-89}" y="37.5" text-anchor="middle" font-size="13.2" font-weight="800" fill="#ffffff">UNCLASSIFIED</text>',
            ]
        )
    parts.append(
        f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{box_w:.1f}" height="{box_h:.1f}" rx="5" fill="#ffffff" stroke="#94a3b8" stroke-width="1.6"/>'
    )

    # 3 Subtle Doctrinal Zone Washes (Synced Frontage x Depth headers for standalone!)
    bz_title = "DELAY / BZ (10-12k FRONT × 7k DEEP)" if is_maneuver else "BATTLE ZONE (10-12k FRONT × 7k DEEP)"
    z_defs = [
        ("DISRUPTION ZONE (12-15k FRONT × 12k DEEP)", -12.0, 0.0, "#fffbeb", "#92400e"),
        (bz_title, 0.0, 7.0, "#fef2f2", "#991b1b"),
        ("SUPPORT ZONE (8-10k × 7-10k)", 7.0, 14.0, "#f5f3ff", "#5b21b6"),
    ]
    z_fs = 14.6 if catalog_embed else 13.8
    for zlabel, z1, z2, bg, fg in z_defs:
        zx1, zx2 = km_to_x(z1), km_to_x(z2)
        parts.append(f'<rect x="{zx1:.1f}" y="{y0:.1f}" width="{zx2-zx1:.1f}" height="{box_h:.1f}" fill="{bg}" opacity="0.40"/>')
        parts.append(_halo_text((zx1 + zx2) * 0.5, y0 + 20.5, zlabel, fill=fg, font_size=z_fs, font_weight=800, halo_w=4.0))

    # Faint 2km vertical reference gridlines + crisp bottom km ruler (-12 to +14 km)
    for km in range(-12, 15, 2):
        gx = km_to_x(float(km))
        if km not in (-12, 0, 14):
            parts.append(
                f'<line x1="{gx:.1f}" y1="{y0+28:.1f}" x2="{gx:.1f}" y2="{y0+box_h:.1f}" stroke="#e2e8f0" stroke-width="1" stroke-dasharray="4 4"/>'
            )
        anc = "start" if km == -12 else ("end" if km == 14 else "middle")
        tx = gx + 3.0 if km == -12 else (gx - 3.0 if km == 14 else gx)
        km_lbl = f"{km:+d} km" if (catalog_embed or km in (-12, 0, 14)) else f"{km:+d}k"
        parts.append(
            f'<text x="{tx:.1f}" y="{y0+box_h+20:.1f}" text-anchor="{anc}" font-family="{_MONO_STACK}" '
            f'font-size="13.2" font-weight="{"800" if km==0 else "700"}" fill="{"#b91c1c" if km==0 else "#475569"}">{km_lbl}</text>'
        )

    # Support Zone subtle Div ADA umbrella halo (SA-17/Snow Drift + TOC + FA)
    parts.append(
        f'<rect x="{km_to_x(10.35):.1f}" y="{y0+32:.1f}" width="{km_to_x(13.88)-km_to_x(10.35):.1f}" height="{box_h-42:.1f}" rx="12" '
        f'fill="#e0f2fe" fill-opacity="0.22" stroke="#0284c7" stroke-width="1.3" stroke-dasharray="6 4"/>'
    )

    # =========================================================================
    # FM 1-02.2 PHASE LINES (ALL-CAPS TOP & BOTTOM END LABELS, ZERO PILL BOXES)
    # =========================================================================
    pl_top = y0 + 28.0
    pl_bot = y0 + box_h - 6.0
    parts.append(draw_phase_line(fx, pl_top, pl_bot, name="PL FEBA", color="#991B1B", dashed=True))
    if is_maneuver:
        pl_delay1_x = km_to_x(2.15)
        pl_handover_x = km_to_x(4.25)
        parts.append(draw_phase_line(pl_delay1_x, pl_top, pl_bot, name="PL DELAY 1", color="#92400E", dashed=True))
        parts.append(draw_phase_line(pl_handover_x, pl_top, pl_bot, name="PL HANDOVER", color="#5B21B6", dashed=True))
        parts.append(draw_phase_line(sz_x, pl_top, pl_bot, name="PL FINAL", color="#334155", dashed=True))
    else:
        parts.append(draw_phase_line(sz_x, pl_top, pl_bot, name="PL HANDOVER", color="#475569", dashed=True))

    # =========================================================================
    # UNBOXED FM 1-02.2 SECTOR TITLES & CONTINUOUS LATERAL UNIT BOUNDARY (--||--)
    # =========================================================================
    sec_fs = 14.4 if catalog_embed else 13.6
    parts.append(_halo_text(sx(370.0), sy(124.0), "SE 1 // 211th DZ", fill="#92400e", font_size=sec_fs, font_weight=800))
    if is_maneuver:
        if catalog_embed:
            # Centered cleanly inside [PL FEBA .. PL DELAY 1] (zero crossing of PL DELAY 1 dashed line!)
            parts.append(_halo_text(sx(536.0), sy(130.0), "ME // 212th BN (DELAY)", fill="#991b1b", font_size=sec_fs, font_weight=900, halo_w=5.5, letter_spacing=0.15))
            parts.append(_halo_text(sx(654.0), sy(564.0), "SE 2 // 213th FLANK BN (DELAY)", fill="#334155", font_size=sec_fs, font_weight=800, halo_w=5.5, letter_spacing=0.15))
        else:
            parts.append(_halo_text(sx(672.0), sy(134.0), "ME // 212th MECH BN (DELAY)", fill="#991b1b", font_size=sec_fs, font_weight=900, halo_w=5.2, letter_spacing=0.2))
            parts.append(_halo_text(sx(654.0), sy(564.0), "SE 2 // 213th FLANK BN (DELAY)", fill="#334155", font_size=sec_fs, font_weight=800, halo_w=5.2, letter_spacing=0.15))
    else:
        parts.append(_halo_text(sx(684.0), sy(118.0), "MAIN EFFORT (ME) // 212th MECH BN", fill="#991b1b", font_size=sec_fs + 0.2, font_weight=900, letter_spacing=0.25))
        parts.append(_halo_text(sx(620.0), sy(560.0), "SE 2 // 213th FLANK BN", fill="#334155", font_size=sec_fs, font_weight=800, letter_spacing=0.2))

    # Continuous FM 1-02.2 Lateral Unit Boundary separating 212 (ME) & 213 (SE 2), stopping cleanly at AA / CAR COIL rim
    seam_y = sy(496.0)
    parts.append(
        draw_unit_boundary(
            [(fx + 4.0, seam_y), (sx(784.0), seam_y)],
            echelon="||",
            upper_label="212 (ME)",
            lower_label="213 (SE 2)",
            color="#1E293B",
            echelon_fraction=0.20,
        )
    )

    # =========================================================================
    # HOLLOW DOUBLE-LINE BLUE APPROACH AXES (FM 1-02.2)
    # =========================================================================
    aa_w_me = 26.0 if catalog_embed else 23.0
    aa_w_sec = 21.0 if catalog_embed else 19.0
    parts.append(
        draw_axis_of_advance(
            [(sx(24.0), sy(326.0)), (sx(226.0), sy(326.0))],
            kind="BLUE_MAIN_ATK",
            label="BLUE ME (AA 1)",
            width=aa_w_me,
            label_fraction=0.46,
        )
    )
    parts.append(
        draw_axis_of_advance(
            [(sx(24.0), sy(496.0)), (sx(226.0), sy(496.0))],
            kind="BLUE_SUPP_ATK",
            label="SEAM PROBE",
            width=aa_w_sec,
            label_fraction=0.45,
        )
    )
    parts.append(
        draw_axis_of_advance(
            [(sx(24.0), sy(706.0)), (sx(226.0), sy(706.0))],
            kind="BLUE_SUPP_ATK",
            label="BLUE SEC (AA 3)",
            width=aa_w_sec,
            label_fraction=0.45,
        )
    )

    # =========================================================================
    # DISRUPTION ZONE (DZ) FM 1-02.2 CONTROL MEASURES (SCREEN, MINEBELT, FIX, DISRUPT)
    # =========================================================================
    parts.append(
        draw_obstacle_or_task(
            "SCREEN",
            [(sx(250.0), sy(146.0)), (sx(250.0), sy(840.0))],
            label="",
            color=HOSTILE_RED,
        )
    )
    # 3 Realistic Discrete Avenue-Blocking 600m UMZ Panels (synced with v16.1 catalog!)
    for py1, py2, plbl in [(302.0, 362.0, "600m×80m UMZ"), (466.0, 526.0, "600m UMZ"), (676.0, 736.0, "600m UMZ")]:
        parts.append(
            draw_minefield_strip(
                sx(292.0),
                sy(py1),
                sy(py2),
                thickness=18.0,
                lane_y=None,
                label="",
                color=OBSTACLE_GREEN,
            )
        )
        parts.append(_halo_text(sx(296.0), sy(py1 - 12.0), plbl, fill="#166534", font_size=13.2, font_weight=800))

    parts.append(
        draw_obstacle_or_task(
            "FIX",
            [(sx(362.0), sy(266.0)), (sx(306.0), sy(266.0))],
            label="FIX",
            color=OBSTACLE_GREEN,
        )
    )
    parts.append(
        draw_obstacle_or_task(
            "DISRUPT",
            [(sx(444.0), sy(478.0)), (sx(316.0), sy(478.0))],
            label="DISRUPT",
            color=OBSTACLE_GREEN,
        )
    )

    # Dashed handover displacement arrows across PL FEBA
    parts.append(draw_obstacle_or_task("BOUND_DISPLACE", [(sx(434.0), sy(184.0)), (sx(476.0), sy(184.0))], label="", color="#b45309"))
    parts.append(draw_obstacle_or_task("BOUND_DISPLACE", [(sx(434.0), sy(678.0)), (sx(476.0), sy(678.0))], label="", color="#b45309"))

    # =========================================================================
    # MODE-SPECIFIC BATTLE ZONE FM 1-02.2 CONTROL MEASURES
    # =========================================================================
    car_cx, car_cy = sx(852.0), seam_y
    car_rx = 80.0 if catalog_embed else 62.0
    car_ry = 65.0 if catalog_embed else 58.0
    parts.append(
        draw_assembly_area(
            car_cx,
            car_cy + 4.0,
            car_rx,
            car_ry,
            label="",
            stroke="#991B1B",
            dashed=True,
        )
    )
    parts.append(_halo_text(car_cx + 12.0, car_cy - car_ry - 3.0, "AA / CAR COIL", fill="#991b1b", font_size=13.6 if catalog_embed else 13.2, font_weight=800))

    # Green BLOCK T-bar locking the inter-BN seam
    parts.append(
        draw_obstacle_or_task(
            "BLOCK",
            [(sx(648.0), seam_y), (sx(586.0), seam_y)],
            label="BLOCK",
            color=OBSTACLE_GREEN,
        )
    )

    catk_w = 25.0 if catalog_embed else 22.0
    trp_arm = 12.0 if catalog_embed else 10.5

    if not is_maneuver:
        # --- P05 AREA DEFENSE ---
        parts.append(
            draw_minefield_strip(
                sx(494.0),
                sy(224.0),
                sy(380.0),
                thickness=20.0 if catalog_embed else 18.0,
                lane_y=sy(302.0),
                lane_h=46.0 if catalog_embed else 44.0,
                label="",
                color=OBSTACLE_GREEN,
            )
        )
        parts.append(_halo_text(sx(496.0), sy(398.0), "50m BAIT", fill="#166534", font_size=13.5 if catalog_embed else 13.2, font_weight=800, anchor="middle"))
        parts.append(_halo_text(sx(496.0), sy(414.0), "LANE", fill="#166534", font_size=13.5 if catalog_embed else 13.2, font_weight=800, anchor="middle"))

        parts.append(
            draw_obstacle_or_task(
                "TURN",
                [(sx(488.0), sy(206.0)), (sx(528.0), sy(206.0)), (sx(540.0), sy(252.0))],
                label="TURN",
                color=OBSTACLE_GREEN,
            )
        )

        # Irregular Organic Crimson Engagement Areas
        parts.append(
            draw_engagement_area(
                sx(606.0),
                sy(302.0),
                90.0 if catalog_embed else 72.0,
                53.0 if catalog_embed else 50.0,
                label="EA-1 (ME)",
                stroke=HOSTILE_RED,
                dashed=True,
                label_offset=(0.0, -17.0),
            )
        )
        parts.append(
            draw_engagement_area(
                sx(602.0),
                sy(722.0),
                86.0 if catalog_embed else 68.0,
                49.0 if catalog_embed else 46.0,
                label="EA-2 (SE 2)",
                stroke=HOSTILE_RED,
                dashed=True,
                label_offset=(0.0, -15.0),
            )
        )

        # Enclosed FM 1-02.2 Battle Position Goose-Eggs cradling right-sized Co icons
        bp_w = 116.0 if catalog_embed else 96.0
        bp_h = 82.0 if catalog_embed else 75.0
        fr_n = 48.0 if catalog_embed else 42.0
        fr_d = 54.0 if catalog_embed else 46.0
        parts.append(draw_battle_position(sx(602.0), sy(188.0), bp_w, bp_h, echelon="|", label="", facing_deg=182.0, prepared=False, firing_limits=True, firing_range=fr_n, firing_spread_deg=18.0))
        parts.append(draw_battle_position(sx(602.0), sy(412.0), bp_w, bp_h, echelon="|", label="", facing_deg=358.0, prepared=False, firing_limits=True, firing_range=fr_n - 2.0, firing_spread_deg=18.0))
        parts.append(draw_battle_position(sx(752.0), sy(298.0), bp_w, bp_h, echelon="|", label="", facing_deg=270.0, prepared=False, firing_limits=True, firing_range=fr_d, firing_spread_deg=17.0))

        parts.append(draw_battle_position(sx(602.0), sy(628.0), bp_w, bp_h, echelon="|", label="", facing_deg=182.0, prepared=False, firing_limits=True, firing_range=fr_n - 6.0, firing_spread_deg=18.0))
        parts.append(draw_battle_position(sx(602.0), sy(818.0), bp_w, bp_h, echelon="|", label="", facing_deg=358.0, prepared=False, firing_limits=True, firing_range=fr_n - 6.0, firing_spread_deg=18.0))
        parts.append(draw_battle_position(sx(748.0), sy(722.0), bp_w, bp_h, echelon="|", label="", facing_deg=270.0, prepared=False, firing_limits=True, firing_range=fr_d - 2.0, firing_spread_deg=17.0))

        # Boxless '+' TRPs inside EA-1 & EA-2
        parts.append(draw_trp(sx(560.0), sy(320.0), code="101", stroke=HOSTILE_RED, arm=trp_arm))
        parts.append(draw_trp(sx(620.0), sy(320.0), code="102", stroke=HOSTILE_RED, arm=trp_arm))
        parts.append(draw_trp(sx(594.0), sy(738.0), code="103", stroke=HOSTILE_RED, arm=trp_arm))

        # Curved Hollow Double-Line Dashed RED_CATK Axes
        parts.append(
            draw_axis_of_advance(
                [(sx(808.0), sy(450.0)), (sx(766.0), sy(410.0)), (sx(714.0), sy(372.0)), (sx(664.0), sy(342.0))],
                kind="RED_CATK",
                label="CATK",
                width=catk_w,
                label_fraction=0.56,
            )
        )
        parts.append(
            draw_axis_of_advance(
                [(sx(808.0), sy(544.0)), (sx(772.0), sy(592.0)), (sx(722.0), sy(642.0)), (sx(666.0), sy(684.0))],
                kind="RED_CATK",
                label="CATK B",
                width=catk_w,
                label_fraction=0.46,
            )
        )

        # Indirect-Fire arcs from 21st FA BN & 2511 MRL -> TRP 101 / TRP 103
        parts.append(f'<path d="M {sx(1122):.1f},{sy(148):.1f} Q {sx(842):.1f},{sy(84):.1f} {sx(566):.1f},{sy(310):.1f}" fill="none" stroke="#9a3412" stroke-width="1.7" stroke-dasharray="6 4" marker-end="url(#{m_red})" opacity="0.52"/>')
        parts.append(f'<path d="M {sx(1122):.1f},{sy(292):.1f} Q {sx(912):.1f},{sy(360):.1f} {sx(602):.1f},{sy(728):.1f}" fill="none" stroke="#9a3412" stroke-width="1.6" stroke-dasharray="6 4" marker-end="url(#{m_red})" opacity="0.42"/>')

    else:
        # --- P09 MANEUVER DEFENSE ---
        umz_x = sx(640.0)
        parts.append(
            draw_minefield_strip(
                umz_x,
                sy(288.0),
                sy(368.0),
                thickness=19.0 if catalog_embed else 17.0,
                lane_y=None,
                label="",
                color=OBSTACLE_GREEN,
            )
        )
        parts.append(_halo_text(umz_x, sy(386.0), "UMZ RESEAL", fill="#166534", font_size=13.5 if catalog_embed else 13.2, font_weight=800))

        parts.append(
            draw_engagement_area(
                sx(554.0),
                sy(328.0),
                86.0 if catalog_embed else 68.0,
                44.0 if catalog_embed else 40.0,
                label="EA-1 (DELAY)",
                stroke=HOSTILE_RED,
                dashed=True,
                label_offset=(0.0, -15.0),
            )
        )
        parts.append(
            draw_engagement_area(
                sx(596.0),
                sy(738.0),
                86.0 if catalog_embed else 68.0,
                44.0 if catalog_embed else 40.0,
                label="EA-2 (DELAY)",
                stroke=HOSTILE_RED,
                dashed=True,
                label_offset=(0.0, -15.0),
            )
        )

        # Tiered Sequential Enclosed BPs (Occupied -> Prepared Dashed)
        bp_w_m = 112.0 if catalog_embed else 92.0
        bp_h_m = 80.0 if catalog_embed else 74.0
        fr_m = 44.0 if catalog_embed else 38.0
        parts.append(draw_battle_position(sx(534.0), sy(226.0), bp_w_m, bp_h_m, echelon="|", label="", facing_deg=205.0, prepared=False, firing_limits=True, firing_range=fr_m, firing_spread_deg=18.0))
        parts.append(draw_battle_position(sx(666.0), sy(226.0), bp_w_m, bp_h_m, echelon="|", label="", facing_deg=242.0 if catalog_embed else 225.0, prepared=True, firing_limits=True, firing_range=36.0 if catalog_embed else (fr_m + 2.0), firing_spread_deg=16.0 if catalog_embed else 18.0))
        parts.append(draw_battle_position(sx(534.0), sy(642.0), bp_w_m, bp_h_m, echelon="|", label="", facing_deg=205.0, prepared=False, firing_limits=True, firing_range=fr_m, firing_spread_deg=18.0))
        parts.append(draw_battle_position(sx(666.0), sy(642.0), bp_w_m, bp_h_m, echelon="|", label="", facing_deg=242.0 if catalog_embed else 225.0, prepared=True, firing_limits=True, firing_range=36.0 if catalog_embed else (fr_m + 2.0), firing_spread_deg=16.0 if catalog_embed else 18.0))

        parts.append(draw_obstacle_or_task("BOUND_DISPLACE", [(sx(566.0), sy(186.0)), (sx(632.0), sy(186.0))], label="Smoke / Bound E", color="#b45309"))
        parts.append(draw_obstacle_or_task("BOUND_DISPLACE", [(sx(566.0), sy(600.0)), (sx(632.0), sy(600.0))], label="Smoke / Bound E", color="#b45309"))

        parts.append(draw_trp(sx(516.0), sy(346.0), code="201", stroke=HOSTILE_RED, arm=trp_arm))
        parts.append(draw_trp(sx(578.0), sy(346.0), code="202", stroke=HOSTILE_RED, arm=trp_arm))
        parts.append(draw_trp(sx(586.0), sy(752.0), code="203", stroke=HOSTILE_RED, arm=trp_arm))

        parts.append(
            draw_axis_of_advance(
                [(sx(808.0), sy(450.0)), (sx(768.0), sy(408.0)), (sx(718.0), sy(372.0)), (sx(664.0), sy(346.0))],
                kind="RED_CATK",
                label="CATK",
                width=catk_w,
                label_fraction=0.56,
            )
        )
        parts.append(
            draw_axis_of_advance(
                [(sx(808.0), sy(544.0)), (sx(772.0), sy(602.0)), (sx(726.0), sy(664.0)), (sx(668.0), sy(716.0 if catalog_embed else 706.0))],
                kind="RED_CATK",
                label="CATK B",
                width=catk_w,
                label_fraction=0.46,
            )
        )

        parts.append(f'<path d="M {sx(1122):.1f},{sy(148):.1f} Q {sx(824):.1f},{sy(88):.1f} {sx(524):.1f},{sy(336):.1f}" fill="none" stroke="#9a3412" stroke-width="1.7" stroke-dasharray="6 4" marker-end="url(#{m_red})" opacity="0.52"/>')
        parts.append(f'<path d="M {sx(1122):.1f},{sy(292):.1f} Q {sx(912):.1f},{sy(364):.1f} {sx(594):.1f},{sy(742):.1f}" fill="none" stroke="#9a3412" stroke-width="1.6" stroke-dasharray="6 4" marker-end="url(#{m_red})" opacity="0.42"/>')

    # =========================================================================
    # 3x AIRBORNE HOSTILE AIR UAV ORBITS (UAV_AIR_HOSTILE) + SUPPORT ZONE TETHERS
    # =========================================================================
    uav_sz = 31.0 if catalog_embed else 27.0
    uav_ry = 21.0 if catalog_embed else 19.0
    # 1. Orlan-10 #1 (RISTA) deep DZ (-10.5 km, North) watching BLUE ME (AA 1)
    uav1_x, uav1_y = sx(132.0), sy(236.0)
    # 2. Leer-3 EW/DF (Orlan) mid-DZ (-8.5 km, Center) hunting Blue TOC/comms
    uav2_x, uav2_y = sx(134.0), sy(400.0)
    # 3. Orlan-10 #2 / ZALA (Fires) over Battle Zone / EA-1 closing the RFC Loop!
    uav3_x = sx(794.0 if is_maneuver else 720.0)
    uav3_y = sy(232.0) if is_maneuver else sy(166.0)
    uav3_rx = (60.0 if catalog_embed else 48.0) if is_maneuver else (70.0 if catalog_embed else 58.0)
    uav3_title = "Orlan #2 / ZALA" if (is_maneuver and not catalog_embed) else "Orlan-10 #2 / ZALA"

    uav1_rx = 74.0 if catalog_embed else 62.0
    uav2_rx = 72.0 if catalog_embed else 60.0

    # Dotted Purple Recce-Fire Loop (RFC) from airborne UAVs -> Orlan GCS -> TOC/IFC -> 21st FA & 2511 MRL
    parts.append(
        f'<path d="M {uav2_x+uav2_rx:.1f},{uav2_y+4:.1f} Q {sx(548):.1f},{sy(446):.1f} {sx(956):.1f},{sy(516):.1f}" fill="none" stroke="#7c3aed" stroke-width="1.9" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.68"/>'
    )
    parts.append(
        f'<path d="M {uav3_x+uav3_rx:.1f},{uav3_y:.1f} Q {sx(948):.1f},{sy(156):.1f} {sx(1122):.1f},{sy(152):.1f}" fill="none" stroke="#7c3aed" stroke-width="2.0" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.80"/>'
    )
    parts.append(
        f'<path d="M {uav3_x+38:.1f},{uav3_y+22:.1f} Q {sx(892):.1f},{sy(358):.1f} {sx(964):.1f},{sy(496):.1f}" fill="none" stroke="#7c3aed" stroke-width="1.8" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.64"/>'
    )

    parts.append(_air_uav_orbit_graphic(uav1_x, uav1_y, "Orlan-10 #1 (RISTA)", "Watches AA 1", rx=uav1_rx, ry=uav_ry, size_px=uav_sz, prefix=f"{slug}_uav1"))
    parts.append(_air_uav_orbit_graphic(uav2_x, uav2_y, "Leer-3 EW/DF", "Hunts TOC / Comms", rx=uav2_rx, ry=uav_ry, size_px=uav_sz, prefix=f"{slug}_uav2"))
    parts.append(_air_uav_orbit_graphic(uav3_x, uav3_y, uav3_title, "Fires RFC · EA-1", rx=uav3_rx, ry=uav_ry - 0.5, size_px=uav_sz, prefix=f"{slug}_uav3"))

    # Support Zone C2 / Radar / ADA Proximity Tethers
    parts.append(f'<line x1="{sx(1016):.1f}" y1="{sy(510):.1f}" x2="{sx(1114):.1f}" y2="{sy(476):.1f}" stroke="#7c3aed" stroke-width="2.2" stroke-dasharray="6 3"/>')
    parts.append(f'<path d="M {sx(1118):.1f},{sy(434):.1f} Q {sx(1086):.1f},{sy(306):.1f} {sx(1126):.1f},{sy(184):.1f}" fill="none" stroke="#7c3aed" stroke-width="2.1" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.84"/>')
    parts.append(f'<line x1="{sx(1008):.1f}" y1="{sy(238):.1f}" x2="{sx(1116):.1f}" y2="{sy(438):.1f}" stroke="#0369a1" stroke-width="2.1" stroke-dasharray="6 3"/>')
    parts.append(f'<line x1="{sx(1154):.1f}" y1="{sy(608):.1f}" x2="{sx(1154):.1f}" y2="{sy(544):.1f}" stroke="#0284c7" stroke-width="2.2" stroke-dasharray="6 3" marker-end="url(#{m_sky})"/>')
    parts.append(f'<path d="M {sx(1184):.1f},{sy(642):.1f} Q {sx(1240):.1f},{sy(400):.1f} {sx(1184):.1f},{sy(166):.1f}" fill="none" stroke="#0284c7" stroke-width="2.1" stroke-dasharray="6 3" marker-end="url(#{m_sky})"/>')
    parts.append(f'<line x1="{sx(958):.1f}" y1="{sy(786):.1f}" x2="{sx(888):.1f}" y2="{sy(794):.1f}" stroke="#0e7490" stroke-width="2.2" stroke-dasharray="6 3" marker-end="url(#{m_teal})"/>')

    # Subtle forward SHORAD umbrella arcs
    parts.append(f'<path d="M {sx(384):.1f},{sy(764):.1f} Q {sx(320):.1f},{sy(700):.1f} {sx(326):.1f},{sy(590):.1f}" fill="none" stroke="#0284c7" stroke-width="1.9" stroke-dasharray="5 4" opacity="0.54"/>')
    parts.append(f'<path d="M {sx(830):.1f},{sy(770):.1f} Q {sx(778):.1f},{sy(688):.1f} {sx(784):.1f},{sy(598):.1f}" fill="none" stroke="#0284c7" stroke-width="1.9" stroke-dasharray="5 4" opacity="0.54"/>')

    # =========================================================================
    # PLOT ALL OFFICIAL MIL-STD-2525D ICONS (36-38px full-bleed / 31-34px standalone)
    # =========================================================================
    # --- DISRUPTION ZONE: RECON + BILATERAL CREDO-M1 CRAG OPs (N & S) ---
    _draw_unit_with_halo_label(parts, "ARMOR_RECON_CO", sx(76), sy(150), "1x DTG RECON", "2-3x BRM-3K (-11k)", size_px=ico(33.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_dtg")
    _draw_unit_with_halo_label(parts, "RADAR_GSR_SQD", sx(190), sy(152), "CREDO-M1 (N)", "2-3x GSR/BN", size_px=ico(30.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_gsrn")
    _draw_unit_with_halo_label(parts, "ARMOR_RECON_CO", sx(128), sy(594), "1x BTG RECON CO", "2x BRM-3K · -8k", size_px=ico(33.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_btg")
    _draw_unit_with_halo_label(parts, "RADAR_GSR_SQD", sx(132), sy(794), "CREDO-M1 (S)", "2-3x GSR/BN", size_px=ico(31.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_gsrs")

    # --- SE 1 // 211th DZ MECH BN ---
    _draw_unit_with_halo_label(parts, "MECH_APC_CO", sx(394), sy(180), "1/211 Co (Fix N)", "10x APC · ATGM", size_px=ico(33.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_1_211")
    _draw_unit_with_halo_label(parts, "BN_HQ_MECH", sx(358), sy(346), "211th BN HQ", "SE 1 DZ BN", size_px=hq_ico(29.0), label_pos="right", title_col="#991b1b", dx_label=-2.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_211hq")
    _draw_unit_with_halo_label(parts, "MORTAR_BTY", sx(394), sy(560), "120mm MTR", "6x 2S12", size_px=ico(32.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_211mtr")
    _draw_unit_with_halo_label(parts, "MECH_APC_CO", sx(394), sy(676), "2/211 Co (Fix S)", "10x APC · ATGM", size_px=ico(33.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_2_211")
    _draw_unit_with_halo_label(parts, "ADA_SHORAD_PLT", sx(394), sy(794), "FWD SA-19 (DZ)", "4-6x SHORAD · 2-5k", size_px=ico(33.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_dzsa19")

    # --- BATTLE ZONE: ME (212th), SEAM, SE 2 (213th), SE 3 CAR (214th) ---
    bp_lbl_fs = 14.0 if catalog_embed else 13.4
    if not is_maneuver:
        # North: ME // 212th Mech BN — Co icons cradled cleanly inside BP goose-eggs
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", sx(602), sy(193), "", "", size_px=ico(31.0), prefix=f"{slug}_1_212")
        parts.append(_halo_text(sx(602.0), sy(140.0), "1/212 Co BP", fill="#991b1b", font_size=bp_lbl_fs, font_weight=800))

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", sx(602), sy(417), "", "", size_px=ico(31.0), prefix=f"{slug}_2_212")
        parts.append(_halo_text(sx(602.0), sy(464.0), "2/212 Co BP", fill="#991b1b", font_size=bp_lbl_fs, font_weight=800))

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", sx(752), sy(303), "", "", size_px=ico(31.0), prefix=f"{slug}_3_212")
        parts.append(_halo_text(sx(762.0), sy(354.0), "3/212 Depth", fill="#991b1b", font_size=bp_lbl_fs, font_weight=800))

        # 212th BN HQ & 120mm MTR cleanly stacked in BZ east depth
        _draw_unit_with_halo_label(parts, "BN_HQ_MECH", sx(834), sy(248), "212th BN HQ", "", size_px=hq_ico(29.0), label_pos="below_right_staff", title_col="#991b1b", dx_label=-4.0, dy_label=0.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_212hq")
        _draw_unit_with_halo_label(parts, "MORTAR_BTY", sx(850), sy(346), "120mm MTR", "6x 2S12", size_px=ico(31.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_212mtr")

        # Inter-BN Seam Lock: MOD ENGR + ATR ATGM
        _draw_unit_with_halo_label(parts, "ENGINEER_CO", sx(506), sy(566), "MOD ENGR", "", size_px=ico(32.0), label_pos="bottom", title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_modeng")
        _draw_unit_with_halo_label(parts, "ATGM_PLT", sx(690), sy(492), "ATR ATGM", "6-9x Kornet", size_px=ico(32.0), label_pos="bottom", dy_label=-2.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_atr")

        # South: SE 2 // 213th Mech BN
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", sx(602), sy(633), "", "", size_px=ico(31.0), prefix=f"{slug}_1_213")
        parts.append(_halo_text(sx(602.0), sy(580.0), "1/213 Co BP", fill="#334155", font_size=bp_lbl_fs, font_weight=800))

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", sx(602), sy(823), "", "", size_px=ico(31.0), prefix=f"{slug}_2_213")
        parts.append(_halo_text(sx(602.0), sy(868.0), "2/213 Co BP", fill="#334155", font_size=bp_lbl_fs, font_weight=800))

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", sx(748), sy(727), "", "", size_px=ico(31.0), prefix=f"{slug}_3_213")
        if catalog_embed:
            parts.append(_halo_text(sx(756.0), sy(670.0), "3/213 Flank", fill="#334155", font_size=bp_lbl_fs, font_weight=800, halo_w=4.6))
        else:
            parts.append(_halo_text(sx(748.0), sy(774.0), "3/213 Flank", fill="#334155", font_size=bp_lbl_fs, font_weight=800))

        _draw_unit_with_halo_label(parts, "BN_HQ_MECH", sx(834), sy(624), "213th BN HQ", "", size_px=hq_ico(29.0), label_pos="below_right_staff", title_col="#334155", dx_label=-4.0, dy_label=0.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_213hq")
        _draw_unit_with_halo_label(parts, "MORTAR_BTY", sx(742 if catalog_embed else 732), sy(812 if catalog_embed else 806), "120mm MTR", "6x 2S12", size_px=ico(31.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_213mtr")
    else:
        # P09 MANEUVER DEFENSE — Occupied BP-1A/1B + Prepared Dashed BP-2A/2B
        _draw_unit_with_halo_label(parts, "MECH_APC_CO", sx(534), sy(231), "", "", size_px=ico(31.0), dashed=False, prefix=f"{slug}_bp1a")
        parts.append(_halo_text(sx(534.0), sy(279.0 if catalog_embed else 278.0), "BP-1A (1/212)", fill="#991b1b", font_size=bp_lbl_fs, font_weight=800, halo_w=4.8))

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", sx(666), sy(231), "", "", size_px=ico(31.0), dashed=True, prefix=f"{slug}_bp2a")
        parts.append(_halo_text(sx(670.0 if catalog_embed else 666.0), sy(282.0 if catalog_embed else 278.0), "BP-2A (2/212)", fill="#991b1b", font_size=bp_lbl_fs, font_weight=800, halo_w=5.0))

        _draw_unit_with_halo_label(parts, "MORTAR_BTY", sx(506), sy(424), "120mm MTR", "6x 2S12", size_px=ico(31.0), label_pos="right", title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_212mtr")
        _draw_unit_with_halo_label(parts, "BN_HQ_MECH", sx(834), sy(348), "212th BN HQ", "", size_px=hq_ico(29.0), label_pos="below_right_staff", title_col="#991b1b", dx_label=-4.0, dy_label=0.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_212hq")

        _draw_unit_with_halo_label(parts, "ENGINEER_CO", sx(506), sy(566), "MOD ENGR", "", size_px=ico(32.0), label_pos="bottom", title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_modeng")
        _draw_unit_with_halo_label(parts, "ATGM_PLT", sx(690), sy(492), "ATR ATGM", "6-9x Kornet", size_px=ico(32.0), label_pos="bottom", dy_label=-2.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_atr")

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", sx(534), sy(647), "", "", size_px=ico(31.0), dashed=False, prefix=f"{slug}_bp1b")
        parts.append(_halo_text(sx(534.0), sy(696.0 if catalog_embed else 694.0), "BP-1B (1/213)", fill="#334155", font_size=bp_lbl_fs, font_weight=800, halo_w=4.8))

        _draw_unit_with_halo_label(parts, "MECH_APC_CO", sx(666), sy(647), "", "", size_px=ico(31.0), dashed=True, prefix=f"{slug}_bp2b")
        parts.append(_halo_text(sx(668.0 if catalog_embed else 666.0), sy(698.0 if catalog_embed else 694.0), "BP-2B (2/213)", fill="#334155", font_size=bp_lbl_fs, font_weight=800, halo_w=5.0))

        _draw_unit_with_halo_label(parts, "MORTAR_BTY", sx(520), sy(794), "120mm MTR", "6x 2S12", size_px=ico(31.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_213mtr")
        _draw_unit_with_halo_label(parts, "BN_HQ_MECH", sx(648), sy(796), "213th BN HQ", "", size_px=hq_ico(29.0), label_pos="right", title_col="#334155", dx_label=-2.0, dy_label=-2.0, title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_213hq")

    # Shared BZ Depth Nodes: BDE FWD CP, 214th Tank CAR, DP 2 Star, FWD SA-19
    _draw_unit_with_halo_label(
        parts,
        "BDE_HQ_FWD",
        sx(834),
        sy(152),
        "BDE FWD CP",
        "R-149BMR",
        size_px=hq_ico(29.0),
        label_pos="below_right_staff",
        title_col="#991b1b",
        dx_label=-4.0,
        dy_label=0.0,
        title_fs=tfs,
        sub_fs=sfs,
        prefix=f"{slug}_bdefwd",
    )
    _draw_unit_with_halo_label(
        parts,
        "ARMOR_BN",
        car_cx,
        car_cy - (11.0 if catalog_embed else 14.0),
        "214th TK BN",
        "31x MBT · CAR",
        size_px=ico(34.0),
        title_col="#991b1b",
        dy_label=-2.0,
        title_fs=tfs,
        sub_fs=sfs,
        prefix=f"{slug}_214car",
    )
    parts.append(draw_decision_point(sx(758.0), sy(450.0), number="2", r=19.5 if catalog_embed else 17.5, color=HOSTILE_RED, cue_pos="left"))

    sa19_sub = "4-6x · Bound E" if is_maneuver else "4-6x SHORAD · 2-5k"
    _draw_unit_with_halo_label(parts, "ADA_SHORAD_PLT", sx(856), sy(794), "FWD SA-19", sa19_sub, size_px=ico(33.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_bzsa19")

    # --- SUPPORT ZONE: RIGHT-SIZED PRINTABLE ICONS + REAL ASSET QUANTITIES ---
    _draw_unit_with_halo_label(parts, "RADAR_CBR_PLT", sx(988), sy(214), "ZOOPARK-1M CBR", "1-2x 1L219 · 3-6k", size_px=ico(33.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_zoo")
    _draw_unit_with_halo_label(parts, "EW_PLT", sx(988), sy(518), "ORLAN / LEER-3 GCS", "2x KamAZ · 3-5 Air", size_px=ico(33.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_gcs")
    _draw_unit_with_halo_label(parts, "RADAR_AD_PLT", sx(988), sy(784), "DOG EAR AD C2", "1x 9S80M (4-10k)", size_px=ico(33.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_dog")

    _draw_unit_with_halo_label(parts, "FA_BN", sx(1154), sy(152), "21st FA BN", "18x 2S19/2A65 · 90s", size_px=ico(34.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_fa")
    _draw_unit_with_halo_label(parts, "MRL_BTY", sx(1154), sy(296), "2511 MRL BTY", "6-18x BM-21", size_px=ico(33.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_mrl")
    _draw_unit_with_halo_label(
        parts,
        "BDE_HQ_MAIN",
        sx(1144),
        sy(466),
        "BDE MAIN TOC",
        "IFC / 1V12",
        size_px=hq_ico(30.0),
        label_pos="below_right_staff",
        title_col="#991b1b",
        dx_label=-4.0,
        dy_label=0.0,
        title_fs=tfs,
        sub_fs=sfs,
        prefix=f"{slug}_toc",
    )
    _draw_unit_with_halo_label(parts, "ADA_SAM_BTY", sx(1154), sy(652), "SA-17 + TAR", "2-3x TELAR + 1x TAR", size_px=ico(34.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_sa17")
    _draw_unit_with_halo_label(parts, "CSS_BN", sx(1154), sy(796), "BTG CSS / BSB", "Ammo/Fuel (12-14k)", size_px=ico(33.0), title_fs=tfs, sub_fs=sfs, prefix=f"{slug}_css")

    # =========================================================================
    # CLEAN UNBOXED HALOED PROXIMITY & RFC CALLOUTS IN WHITESPACE
    # =========================================================================
    callouts = [
        (sx(1038.0), sy(126.0), "POF -> ME EA-1", "#9a3412"),
        (sx(1056.0), sy(346.0), "3-6 km", "#0369a1"),
        (sx(1062.0), sy(480.0), "1-3 km", "#7c3aed"),
        (sx(1096.0), sy(380.0), "RFC LOOP", "#7c3aed"),
        (sx(1154.0), sy(578.0), "SHIELD", "#0284c7"),
        (sx(1208.0), sy(392.0), "ADA COV", "#0284c7"),
        (sx(922.0), sy(766.0), "SILENT CUE", "#0e7490"),
    ]
    c_fs = 13.6 if catalog_embed else 13.2
    for cx, cy, txt, col in callouts:
        parts.append(_halo_text(cx, cy, txt, fill=col, font_size=c_fs, font_weight=800, mono=True, halo_w=4.2))

    if catalog_embed:
        # Sprint v16 Front Card: sleek single-row FM 1-02.2 bottom control legend (sidebar moved to Back Card!)
        _draw_fullbleed_bottom_legend_bar(parts, x0=x0, y_bar=892.0, bar_w=box_w, slug=slug, mode="DEFENSE")
    else:
        # =========================================================================
        # STANDALONE ONLY: RIGHT DOCTRINAL SIDEBAR (5 SECTIONS) + FOOTER STRIP
        # =========================================================================
        px = 1258.0
        pw_panel = w - px - 14.0  # 348 px
        parts.append(f'<rect x="{px:.1f}" y="{y0:.1f}" width="{pw_panel:.1f}" height="{box_h:.1f}" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.5"/>')

        sp = 1.00
        cur_y = y0 + 23.0 * sp
        parts.append(f'<text x="{px+12:.1f}" y="{cur_y:.1f}" font-size="14.2" font-weight="800" fill="#0f172a">1. MULTI-BN TASK ORG (ME / SE)</text>')
        cur_y += 18.5 * sp
        if is_maneuver:
            bn_rows = [
                ("ME // Mech BN (212th)", "#b91c1c", "Delays BP-1A->2A; trades space for time."),
                ("SE 1 // DZ Mech BN (211th)", "#b45309", "Strips recon & disrupts in DZ (-12..0k)."),
                ("SE 2 // Flank BN (213th)", "#334155", "Delays S corridor (BP-1B->2B, EA-2)."),
                ("SE 3 // Tank CAR (214th)", "#991b1b", "31x MBT coiled; Spoiling CATK A/B."),
                ("FA BN (21st) + MRL Bty", "#6d28d9", "18x 152mm + MRL; 90s scoot & smoke."),
            ]
        else:
            bn_rows = [
                ("ME // Mech BN (212th)", "#b91c1c", "Defends N corridor; destroys Blue in EA-1."),
                ("SE 1 // DZ Mech BN (211th)", "#b45309", "Disrupts & strips recon in DZ (-12..0k)."),
                ("SE 2 // Flank BN (213th)", "#334155", "Anchors S flank (EA-2); blocks bypass."),
                ("SE 3 // Tank CAR (214th)", "#991b1b", "31x MBT coiled; CATK Axis A/B on DP 2."),
                ("FA BN (21st) + MRL Bty", "#6d28d9", "18x 152mm + MRL; TOC/IFC, Radars & ADA."),
            ]
        for btitle, bcol, bdesc in bn_rows:
            parts.append(f'<rect x="{px+12:.1f}" y="{cur_y-13:.1f}" width="4" height="31" rx="1.5" fill="{bcol}"/>')
            parts.append(f'<text x="{px+21:.1f}" y="{cur_y:.1f}" font-size="13.2" font-weight="800" fill="{bcol}">{escape(btitle)}</text>')
            cur_y += 15.6 * sp
            parts.append(f'<text x="{px+21:.1f}" y="{cur_y:.1f}" font-size="13.2" fill="#334155">{escape(bdesc)}</text>')
            cur_y += 20.0 * sp

        cur_y += 2.0 * sp
        parts.append(f'<line x1="{px+10:.1f}" y1="{cur_y-11:.1f}" x2="{px+pw_panel-10:.1f}" y2="{cur_y-11:.1f}" stroke="#cbd5e1" stroke-width="1.1"/>')
        parts.append(f'<text x="{px+12:.1f}" y="{cur_y+4:.1f}" font-size="14.2" font-weight="800" fill="#0f172a">2. BDE ENVELOPE &amp; QUANTITIES</text>')
        cur_y += 20.5 * sp
        for s in [
            "Frontage: 10-15 km | Depth: 25-30 km",
            "10x APC/IFV/Co · 31x MBT · 18x 152mm",
            "3-5x Orlan/Leer-3 Air (8-12 BDE)",
            "Recon: 1x DTG + 1x BTG + 2-3x Credo/BN",
        ]:
            parts.append(f'<text x="{px+14:.1f}" y="{cur_y:.1f}" font-size="13.2" fill="#334155">• {escape(s)}</text>')
            cur_y += 17.5 * sp

        cur_y += 4.0 * sp
        parts.append(f'<line x1="{px+10:.1f}" y1="{cur_y-11:.1f}" x2="{px+pw_panel-10:.1f}" y2="{cur_y-11:.1f}" stroke="#cbd5e1" stroke-width="1.1"/>')
        parts.append(f'<text x="{px+12:.1f}" y="{cur_y+4:.1f}" font-size="14.2" font-weight="800" fill="#0f172a">3. CALL + MBCT VOTE DELTAS</text>')
        cur_y += 20.5 * sp
        call_bullets = [
            ("[1.14x] 90s RFC Shoot & Scoot", "#0369a1"),
            ("[0.85x] UMZ Scatterable Reseal" if is_maneuver else "[0.85x] 50m Obstacle Bait Lane", "#0369a1"),
            ("[1.12x] 0% FLOT-LOS EW / TOC", "#7c3aed"),
            ("[1.00x] ATR Locked Behind Handover", "#0369a1"),
            ("[0.90x] Reverse-Slope Shoulder BPs", "#0369a1"),
        ]
        for ctxt, ccol in call_bullets:
            parts.append(f'<text x="{px+14:.1f}" y="{cur_y:.1f}" font-size="13.2" font-weight="700" fill="{ccol}">{escape(ctxt)}</text>')
            cur_y += 17.3 * sp

        cur_y += 4.0 * sp
        parts.append(f'<line x1="{px+10:.1f}" y1="{cur_y-11:.1f}" x2="{px+pw_panel-10:.1f}" y2="{cur_y-11:.1f}" stroke="#cbd5e1" stroke-width="1.1"/>')
        parts.append(f'<text x="{px+12:.1f}" y="{cur_y+4:.1f}" font-size="14.2" font-weight="800" fill="#0f172a">4. DECISION SUPPORT BRANCHES</text>')
        cur_y += 20.5 * sp
        if is_maneuver:
            dp_lines = [
                ("DP 1: Blue hits TRP 201 / 20% loss", "-> Pop 120mm smoke; BP-1 bounds to BP-2"),
                ("DP 2: Blue enters defile behind Handover", "-> Launch 214th CAR Spoiling CATK A/B"),
            ]
        else:
            dp_lines = [
                ("DP 1: Blue enters EA-1 / 50m bait lane", "-> Mass 21st FA + MRL; reseal w/ UMZ"),
                ("DP 2: Blue stalls >=25% or hits seam", "-> Commit 214th CAR on Axis A or B"),
            ]
        for dcond, dact in dp_lines:
            parts.append(f'<text x="{px+14:.1f}" y="{cur_y:.1f}" font-size="13.2" font-weight="800" fill="#991b1b">{escape(dcond)}</text>')
            cur_y += 16.8 * sp
            parts.append(f'<text x="{px+18:.1f}" y="{cur_y:.1f}" font-size="13.2" fill="#334155">{escape(dact)}</text>')
            cur_y += 19.2 * sp

        # Section 5: Authentic FM 1-02.2 Tactical Control Measures Legend
        cur_y += 2.0 * sp
        parts.append(f'<line x1="{px+10:.1f}" y1="{cur_y-11:.1f}" x2="{px+pw_panel-10:.1f}" y2="{cur_y-11:.1f}" stroke="#cbd5e1" stroke-width="1.1"/>')
        parts.append(f'<text x="{px+12:.1f}" y="{cur_y+4:.1f}" font-size="14.2" font-weight="800" fill="#0f172a">5. FM 1-02.2 CONTROL LEGEND</text>')
        cur_y += 21.5 * sp

        lx = px + 14.0
        row_step = 21.0 * sp
        parts.append(f'<ellipse cx="{lx+20:.1f}" cy="{cur_y-4:.1f}" rx="10" ry="6.5" fill="rgba(220,38,38,0.06)" stroke="#b91c1c" stroke-width="1.7"/>')
        parts.append(f'<line x1="{lx+12:.1f}" y1="{cur_y-8:.1f}" x2="{lx+2:.1f}" y2="{cur_y-11:.1f}" stroke="#b91c1c" stroke-width="1.4"/>')
        parts.append(f'<line x1="{lx+12:.1f}" y1="{cur_y:.1f}" x2="{lx+2:.1f}" y2="{cur_y+3:.1f}" stroke="#b91c1c" stroke-width="1.4"/>')
        parts.append(f'<text x="{lx+38:.1f}" y="{cur_y:.1f}" font-size="13.2" font-weight="600" fill="#1e293b">Enclosed BP + Limits of Fire</text>')
        cur_y += row_step
        parts.append(f'<line x1="{lx+8:.1f}" y1="{cur_y-4:.1f}" x2="{lx+22:.1f}" y2="{cur_y-4:.1f}" stroke="#b91c1c" stroke-width="2.1"/>')
        parts.append(f'<line x1="{lx+15:.1f}" y1="{cur_y-11:.1f}" x2="{lx+15:.1f}" y2="{cur_y+3:.1f}" stroke="#b91c1c" stroke-width="2.1"/>')
        parts.append(f'<text x="{lx+38:.1f}" y="{cur_y:.1f}" font-size="13.2" font-weight="600" fill="#1e293b">Boxless TRP (+) Crosshair</text>')
        cur_y += row_step
        parts.append(f'<rect x="{lx+3:.1f}" y="{cur_y-10:.1f}" width="24" height="12" rx="2" fill="rgba(21,128,61,0.12)" stroke="#15803d" stroke-width="1.5"/>')
        parts.append(f'<circle cx="{lx+10:.1f}" cy="{cur_y-4:.1f}" r="2.6" fill="#15803d"/><circle cx="{lx+20:.1f}" cy="{cur_y-4:.1f}" r="2.6" fill="#15803d"/>')
        parts.append(f'<text x="{lx+38:.1f}" y="{cur_y:.1f}" font-size="13.2" font-weight="600" fill="#1e293b">Horned Minefield + Lane</text>')
        cur_y += row_step
        parts.append(f'<path d="M {lx+2:.1f},{cur_y-7:.1f} L {lx+18:.1f},{cur_y-7:.1f} L {lx+18:.1f},{cur_y-10:.1f} L {lx+27:.1f},{cur_y-4:.1f} L {lx+18:.1f},{cur_y+2:.1f} L {lx+18:.1f},{cur_y-1:.1f} L {lx+2:.1f},{cur_y-1:.1f}" fill="none" stroke="#b91c1c" stroke-width="1.5" stroke-dasharray="4 2"/>')
        parts.append(f'<text x="{lx+38:.1f}" y="{cur_y:.1f}" font-size="13.2" font-weight="600" fill="#1e293b">Hollow CATK + 5-Pt Star DP</text>')
        cur_y += row_step
        parts.append(f'<line x1="{lx+2:.1f}" y1="{cur_y-4:.1f}" x2="{lx+10:.1f}" y2="{cur_y-4:.1f}" stroke="#1e293b" stroke-width="1.9"/>')
        parts.append(f'<line x1="{lx+13:.1f}" y1="{cur_y-9:.1f}" x2="{lx+13:.1f}" y2="{cur_y+1:.1f}" stroke="#1e293b" stroke-width="1.9"/>')
        parts.append(f'<line x1="{lx+17:.1f}" y1="{cur_y-9:.1f}" x2="{lx+17:.1f}" y2="{cur_y+1:.1f}" stroke="#1e293b" stroke-width="1.9"/>')
        parts.append(f'<line x1="{lx+20:.1f}" y1="{cur_y-4:.1f}" x2="{lx+28:.1f}" y2="{cur_y-4:.1f}" stroke="#1e293b" stroke-width="1.9"/>')
        parts.append(f'<text x="{lx+38:.1f}" y="{cur_y:.1f}" font-size="13.2" font-weight="600" fill="#1e293b">--- || --- Unit Boundary</text>')
        cur_y += row_step
        parts.append(f'<line x1="{lx+3:.1f}" y1="{cur_y-4:.1f}" x2="{lx+22:.1f}" y2="{cur_y-4:.1f}" stroke="#15803d" stroke-width="2.1"/>')
        parts.append(f'<line x1="{lx+22:.1f}" y1="{cur_y-10:.1f}" x2="{lx+22:.1f}" y2="{cur_y+2:.1f}" stroke="#15803d" stroke-width="2.3"/>')
        parts.append(f'<text x="{lx+38:.1f}" y="{cur_y:.1f}" font-size="13.2" font-weight="600" fill="#1e293b">DISRUPT / FIX / TURN / BLOCK</text>')
        cur_y += row_step
        parts.append(render_2525d_symbol("UAV_AIR_HOSTILE", lx + 15.0, cur_y - 4.0, size_px=15.0, unique_prefix=f"{slug}_leguav"))
        parts.append(f'<text x="{lx+38:.1f}" y="{cur_y:.1f}" font-size="13.2" font-weight="600" fill="#1e293b">Hostile Air UAV + RFC Loop</text>')

        foot_mode = "MANEUVER DEFENSE (SEQUENTIAL DELAY)" if is_maneuver else "AREA DEFENSE (MULTI-BATTALION)"
        parts.append(
            f'<text x="18" y="{h-11}" font-size="13.2" font-weight="700" fill="#475569">PURE L0 DOCTRINAL TEMPLATE — ZERO TERRAIN / ZERO COORDINATES | BTG {foot_mode} (TC 7-100.2 / FM 1-02.2)</text>'
        )
        parts.append(
            f'<text x="{w-14}" y="{h-11}" text-anchor="end" font-size="13.2" font-weight="700" fill="#15803d">UNCLASSIFIED // MIL-STD-2525D &amp; FM 1-02.2 ENGINE v16</text>'
        )
    parts.append("</svg>")

    svg = "\n".join(parts)
    if out_path is not None:
        out_p = Path(out_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(svg)
    return svg


def _render_btg_area_defense_multi_bn_svg(
    ruleset: EffectiveRuleSet,
    out_path: str | Path | None = None,
    *,
    catalog_embed: bool = False,
) -> str:
    """Render full-page 11x17 (1620x936) Multi-BN BTG Area Defense L0 DOCTEMP (v15.2)."""
    return _render_multi_bn_defense_svg(ruleset, mode="AREA", out_path=out_path, catalog_embed=catalog_embed)


def _render_btg_maneuver_defense_multi_bn_svg(
    ruleset: EffectiveRuleSet,
    out_path: str | Path | None = None,
    *,
    catalog_embed: bool = False,
) -> str:
    """Render full-page 11x17 (1620x936) Multi-BN BTG Maneuver Defense L0 DOCTEMP (v15.2)."""
    return _render_multi_bn_defense_svg(ruleset, mode="MANEUVER", out_path=out_path, catalog_embed=catalog_embed)


def _render_seczone_fullbleed_catalog_svg(
    ruleset: EffectiveRuleSet,
    out_path: str | Path | None = None,
) -> str:
    """Render Sprint v16.1 TRUE 1:1 Square-Kilometer Full-Bleed Security Zone Front Card (`P07`).

    Exact 1:1 Metric Grid:
    - E-W Depth: `-10 km` to `+14 km` (`24 km` @ `62.5 px/km` = `1,500 px`, `x = 60..1560`)
    - N-S Frontage: `0 km` to `13 km` (`13 km` @ `62.5 px/km` = `812.5 px`, `y = 36..848.5`)
    - Discrete `800m x 80m UMZ / TM-62M` panel (~`0.90 km` = `56.2 px`) strictly blocks `BLUE ME (AA 2)`.
    - All C2 / Radar / ADA Euclidean offsets are grid-verified (`Zoopark <-> TOC = 4.84 km`, `Orlan GCS <-> TOC = 2.69 km`).
    """
    dt = ruleset.doctemp
    bde = ruleset.bde

    slug = f"dt_{_slugify(dt.id)}_{_slugify(bde.id.value)}"
    m_red = f"{slug}_arrow_red"
    m_teal = f"{slug}_arrow_teal"
    m_sky = f"{slug}_arrow_sky"
    m_vio = f"{slug}_arrow_violet"

    w, h = 1620, 936
    px_per_km = 62.5
    km_x_min, km_x_max = -10, 14
    km_y_max = 13
    grid_x0 = 60.0
    grid_y0 = 36.0
    grid_w = (km_x_max - km_x_min) * px_per_km  # 1500.0
    grid_h = km_y_max * px_per_km               # 812.5
    y_frame0 = 6.0
    frame_h = (grid_y0 - y_frame0) + grid_h     # 842.5 (y = 6..848.5)

    def gx(x_km: float) -> float:
        return grid_x0 + (x_km - km_x_min) * px_per_km

    def gy(y_km: float) -> float:
        return grid_y0 + y_km * px_per_km

    fx = gx(0.0)   # PL FEBA (685.0)
    hx = gx(4.0)   # PL HANDOVER (ATR LOCK) (935.0)

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'preserveAspectRatio="xMidYMid meet" style="font-family: {_FONT_STACK}; background:#ffffff;">',
        "<defs>",
        f'  <marker id="{m_red}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.4" markerHeight="6.4" orient="auto-start-reverse"><path d="M 0 1 L 9 5 L 0 9 z" fill="#b91c1c"/></marker>',
        f'  <marker id="{m_teal}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.4" markerHeight="6.4" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#0e7490"/></marker>',
        f'  <marker id="{m_sky}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.4" markerHeight="6.4" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#0284c7"/></marker>',
        f'  <marker id="{m_vio}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.4" markerHeight="6.4" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#7c3aed"/></marker>',
        "</defs>",
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="#ffffff"/>',
        f'<rect x="{grid_x0:.1f}" y="{y_frame0:.1f}" width="{grid_w:.1f}" height="{frame_h:.1f}" rx="5" fill="#ffffff" stroke="#94a3b8" stroke-width="1.6"/>',
    ]

    # 3 Doctrinal Functional Zone Washes + Frontage x Depth Headers
    z_defs = [
        ("FORWARD SCREEN (S: 12-16 km FRONT × 10 km DEEP)", -10.0, 0.0, "#fffbeb", "#92400e", 14.0),
        ("GUARD (G: 10-12k × 4k)", 0.0, 4.0, "#fef2f2", "#991b1b", 13.4),
        ("MBZ HANDOVER & SZ (8-10 km FRONT × 10 km DEEP)", 4.0, 14.0, "#f5f3ff", "#5b21b6", 14.0),
    ]
    for zlabel, z1, z2, bg, fg, zfs in z_defs:
        zx1, zx2 = gx(z1), gx(z2)
        parts.append(f'<rect x="{zx1:.1f}" y="{y_frame0:.1f}" width="{zx2-zx1:.1f}" height="{frame_h:.1f}" fill="{bg}" opacity="0.40"/>')
        parts.append(_halo_text((zx1 + zx2) * 0.5, y_frame0 + 20.5, zlabel, fill=fg, font_size=zfs, font_weight=800, halo_w=4.0))
    parts.append(f'<line x1="{grid_x0:.1f}" y1="{grid_y0:.1f}" x2="{grid_x0+grid_w:.1f}" y2="{grid_y0:.1f}" stroke="#cbd5e1" stroke-width="1.1"/>')

    # True 1:1 Square-Kilometer Grid + N-S / E-W km Rulers + Left/Right Vertical Frontage Calipers
    sz_y1_km, sz_y2_km = 1.6, 11.6  # EXACT 10.0 km tapered Support Zone Core inside 13 km Screen flanks!
    _draw_true_km_grid_and_calipers(
        parts,
        grid_x0=grid_x0,
        grid_y0=grid_y0,
        km_x_min=km_x_min,
        km_x_max=km_x_max,
        km_y_max=km_y_max,
        px_per_km=px_per_km,
        left_caliper_label="S  <---  SCREEN: 12-16 KM  |  GUARD: 10-12 KM  --->  N",
        right_caliper_label="SZ CORE: 8-10 KM FRONT (TAPERED)",
        sz_y1_km=sz_y1_km,
        sz_y2_km=sz_y2_km,
        skip_x_kms=(0, 4),
    )

    # Rear Div ADA Umbrella / Tapered SZ Core Halo (+10.35..+13.85 km, y = 1.6..11.6 km = EXACT 10.0 km!)
    parts.append(
        f'<rect x="{gx(10.35):.1f}" y="{gy(sz_y1_km):.1f}" width="{gx(13.85)-gx(10.35):.1f}" height="{gy(sz_y2_km)-gy(sz_y1_km):.1f}" rx="12" '
        f'fill="#e0f2fe" fill-opacity="0.24" stroke="#0284c7" stroke-width="1.4" stroke-dasharray="6 4"/>'
    )

    # FM 1-02.2 Phase Lines (PL FEBA & PL HANDOVER (ATR LOCK))
    pl_top = grid_y0 + 2.0
    pl_bot = grid_y0 + grid_h - 4.0
    parts.append(draw_phase_line(fx, pl_top, pl_bot, name="PL FEBA", color="#991B1B", dashed=True))
    parts.append(draw_phase_line(hx, pl_top, pl_bot, name="PL HANDOVER (ATR LOCK)", color="#5B21B6", dashed=True))

    # Hollow Double-Line Blue Approach Axes (West of Screen S at x = -5.0 km)
    scr_x = gx(-5.0)
    grd_x = gx(0.40)
    parts.append(draw_axis_of_advance([(gx(-9.85), gy(4.50)), (scr_x - 28.0, gy(4.50))], kind="BLUE_SUPP_ATK", label="BLUE REC (AA 1)", width=22.0, label_fraction=0.45))
    parts.append(draw_axis_of_advance([(gx(-9.85), gy(8.60)), (scr_x - 24.0, gy(8.60))], kind="BLUE_MAIN_ATK", label="BLUE ME (AA 2)", width=26.0, label_fraction=0.45))

    # FM 1-02.2 Serrated SCREEN (S) & GUARD (G) Lines
    parts.append(draw_obstacle_or_task("SCREEN", [(scr_x, gy(0.85)), (scr_x, gy(12.25))], label="", color=HOSTILE_RED))
    parts.append(draw_obstacle_or_task("GUARD", [(grd_x, gy(0.85)), (grd_x, gy(12.25))], label="", color=HOSTILE_RED))

    # Discrete TRUE-SCALE 800m x 80m UMZ / TM-62M Panel strictly blocking BLUE ME (AA 2)!
    # (~0.90 km = 56.2 px tall on the 1:1 grid, leaving open unmined flank cleanly below y=9.8 km!)
    mf_x = gx(-0.80)
    parts.append(draw_minefield_strip(mf_x, gy(8.15), gy(9.05), thickness=20.0, lane_y=None, label="", color=OBSTACLE_GREEN))
    parts.append(_halo_text(gx(-0.98), gy(9.48), "800m×80m", fill="#166534", font_size=13.2, font_weight=800, halo_w=4.4))
    parts.append(_halo_text(gx(-0.98), gy(9.78), "UMZ / TM-62M", fill="#166534", font_size=13.2, font_weight=700, halo_w=4.4))

    # ODIN VOA 71-CO-8506 Counter-Recon Predicted Enemy Locations (PEL-1 / PEL-2) ahead of Screen/Guard
    parts.append(draw_pel_box(gx(-5.95), gy(4.50), 74.0, 44.0, label="PEL-1 (8506)", color=HOSTILE_RED))
    parts.append(draw_pel_box(gx(-5.95), gy(8.60), 74.0, 44.0, label="PEL-2 (8506)", color=HOSTILE_RED))

    trp_x, trp_y = gx(-3.90), gy(7.55)
    parts.append(draw_trp(trp_x, trp_y, code="101", stroke=HOSTILE_RED, arm=11.5))
    parts.append(draw_decision_point(gx(2.20), gy(1.55), number="1", r=18.5, color=HOSTILE_RED, cue_pos="top"))

    rg_x, rg_y = gx(2.20), gy(8.15)
    parts.append(
        draw_complex_battle_position(
            rg_x, rg_y - 2.0, 122.0, 78.0, echelon="|", label="", facing_deg=270.0, prepared=True, firing_limits=True, firing_range=44.0
        )
    )
    gd_x, gd_y = gx(-3.20), gy(8.75)
    parts.append(
        draw_wp_withdraw_arrow(
            [(gd_x + 44.0, gy(7.65)), (rg_x - 66.0, gy(7.65))],
            label="",
            color="#b45309",
        )
    )
    parts.append(_halo_text(gx(-1.75), gy(6.88), "WP (8513) · Smoke E", fill="#b45309", font_size=13.2, font_weight=800, halo_w=5.0))

    # Exact Grid-Verified Coordinates for Rear Support Hub:
    # - Zoopark-1M (8.40, 2.70) <-> BDE Main TOC (11.40, 6.50) = hypot(3.0, 3.8) = 4.84 km (3-6 km band!)
    # - Orlan GCS  (8.90, 7.50) <-> BDE Main TOC (11.40, 6.50) = hypot(2.5, 1.0) = 2.69 km (1-3 km band!)
    fa_x, fa_y = gx(12.20), gy(2.60)
    uav1_x, uav1_y = gx(-2.60), gy(4.40)
    uav2_x, uav2_y = gx(-7.65), gy(6.35)
    uav3_x, uav3_y = gx(2.20), gy(4.30)
    gcs_x, gcs_y = gx(8.90), gy(7.50)
    toc_x, toc_y = gx(11.40), gy(6.50)
    zoo_x, zoo_y = gx(8.40), gy(2.70)
    dog_x, dog_y = gx(7.60), gy(11.25)
    sa17_x, sa17_y = gx(12.20), gy(10.35)
    sa19_x, sa19_y = gx(2.20), gy(11.25)

    # Indirect-Fire Arc: 152mm FA Bty -> TRP 101
    parts.append(
        f'<path d="M {fa_x-32:.1f},{fa_y-4:.1f} Q {gx(4.2):.1f},{gy(0.75):.1f} {trp_x+12:.1f},{trp_y-14:.1f}" '
        f'fill="none" stroke="#9a3412" stroke-width="1.8" stroke-dasharray="6 4" marker-end="url(#{m_red})" opacity="0.52"/>'
    )

    # Dotted Purple RFC Loops from Airborne UAVs -> Orlan/Leer-3 GCS -> BDE Main TOC/IFC -> 152mm FA Bty
    parts.append(
        f'<path d="M {uav2_x+66:.1f},{uav2_y+4:.1f} Q {gx(0.8):.1f},{gy(6.7):.1f} {gcs_x-32:.1f},{gcs_y+2:.1f}" '
        f'fill="none" stroke="#7c3aed" stroke-width="1.8" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.62"/>'
    )
    parts.append(
        f'<path d="M {uav3_x+64:.1f},{uav3_y+4:.1f} Q {gx(6.0):.1f},{gy(5.4):.1f} {gcs_x-26:.1f},{gcs_y-14:.1f}" '
        f'fill="none" stroke="#7c3aed" stroke-width="1.9" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.78"/>'
    )
    parts.append(
        f'<path d="M {uav3_x+62:.1f},{uav3_y-8:.1f} Q {gx(8.2):.1f},{gy(2.9):.1f} {fa_x-34:.1f},{fa_y+6:.1f}" '
        f'fill="none" stroke="#7c3aed" stroke-width="1.9" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.74"/>'
    )

    parts.append(_air_uav_orbit_graphic(uav1_x, uav1_y, "Orlan-10 #1 (RISTA)", "Screens Blue Rec", rx=70.0, ry=20.0, size_px=29.0, prefix=f"{slug}_uav1"))
    parts.append(_air_uav_orbit_graphic(uav2_x, uav2_y, "Leer-3 EW/DF", "Hunts Rec / TOC", rx=66.0, ry=20.0, size_px=29.0, prefix=f"{slug}_uav2"))
    parts.append(_air_uav_orbit_graphic(uav3_x, uav3_y, "Orlan-10 #2 / ZALA", "Guard / Handover RFC", rx=64.0, ry=20.0, size_px=29.0, prefix=f"{slug}_uav3"))

    # C2 / Radar / ADA Proximity Tethers (True Euclidean Paths!)
    parts.append(f'<line x1="{gcs_x+28:.1f}" y1="{gcs_y-14:.1f}" x2="{toc_x-26:.1f}" y2="{toc_y+14:.1f}" stroke="#7c3aed" stroke-width="2.2" stroke-dasharray="6 3"/>')
    parts.append(f'<path d="M {toc_x+8:.1f},{toc_y-32:.1f} Q {gx(11.5):.1f},{gy(4.5):.1f} {fa_x-20:.1f},{fa_y+34:.1f}" fill="none" stroke="#7c3aed" stroke-width="2.1" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.82"/>')
    parts.append(f'<line x1="{zoo_x+22:.1f}" y1="{zoo_y+30:.1f}" x2="{toc_x-20:.1f}" y2="{toc_y-20:.1f}" stroke="#0369a1" stroke-width="2.1" stroke-dasharray="6 3"/>')
    parts.append(f'<line x1="{sa17_x-12:.1f}" y1="{sa17_y-34:.1f}" x2="{toc_x+20:.1f}" y2="{toc_y+54:.1f}" stroke="#0284c7" stroke-width="2.2" stroke-dasharray="6 3" marker-end="url(#{m_sky})"/>')
    parts.append(f'<path d="M {sa17_x+30:.1f},{sa17_y-12:.1f} Q {gx(13.65):.1f},{gy(6.5):.1f} {fa_x+32:.1f},{fa_y+18:.1f}" fill="none" stroke="#0284c7" stroke-width="2.1" stroke-dasharray="6 3" marker-end="url(#{m_sky})"/>')
    parts.append(f'<line x1="{dog_x-32:.1f}" y1="{dog_y+2:.1f}" x2="{sa19_x+40:.1f}" y2="{sa19_y:.1f}" stroke="#0e7490" stroke-width="2.2" stroke-dasharray="6 3" marker-end="url(#{m_teal})"/>')

    # Subtle forward SHORAD umbrella arc over Guard Zone
    parts.append(f'<path d="M {sa19_x-24:.1f},{sa19_y-32:.1f} Q {gx(0.90):.1f},{gy(9.6):.1f} {gx(1.10):.1f},{gy(7.5):.1f}" fill="none" stroke="#0284c7" stroke-width="1.9" stroke-dasharray="5 4" opacity="0.54"/>')

    def _plot_sec_unit(
        sym_key: str,
        cx: float,
        cy: float,
        title: str,
        sub: str,
        cfs: list[ContactForm],
        *,
        size_px: float = 36.0,
        dashed: bool = False,
        label_pos: str = "bottom",
        title_col: str = "#0f172a",
        dy_label: float = 0.0,
        tag: str = "",
    ) -> None:
        _draw_unit_with_halo_label(
            parts,
            sym_key,
            cx,
            cy,
            title,
            sub,
            size_px=size_px,
            dashed=dashed,
            label_pos=label_pos,
            title_col=title_col,
            dy_label=dy_label,
            title_fs=14.0,
            sub_fs=13.4,
            prefix=f"{slug}_{tag}",
        )
        m = get_symbol_metrics(sym_key, size_px=size_px)
        bx = cx + m["frame_half_w"] + 6.0
        for cf in cfs[:2]:
            badge, bcol = _CONTACT_BADGE[cf]
            parts.append(f'<rect x="{bx:.1f}" y="{cy-9.5:.1f}" width="29" height="19" rx="3" fill="{bcol}"/>')
            parts.append(
                f'<text x="{bx+14.5:.1f}" y="{cy+4.5:.1f}" text-anchor="middle" font-size="13.2" font-weight="800" fill="#ffffff">{badge}</text>'
            )
            bx += 32.0

    # --- FORWARD SCREEN (-10..0 km) ---
    _plot_sec_unit("ARMOR_RECON_CO", gx(-8.15), gy(1.80), "1x DTG RECON CO", "2-3x BRM-3K (10-18k)", [ContactForm.VISUAL_RECON, ContactForm.ELECTROMAGNETIC], size_px=36.0, tag="dtg")
    _plot_sec_unit("RADAR_GSR_SQD", gx(-8.00), gy(11.35), "CREDO-M1 (S)", "2-3x GSR/BN · S Crag", [ContactForm.VISUAL_RECON, ContactForm.ELECTROMAGNETIC], size_px=34.0, tag="gsrs")
    _plot_sec_unit("ARMOR_RECON_CO", gx(-3.40), gy(1.80), "1x BTG RECON CO", "2x BRM-3K · 5-10k", [ContactForm.VISUAL_RECON, ContactForm.DIRECT], size_px=36.0, tag="btg")
    _plot_sec_unit("RADAR_GSR_SQD", gx(-1.25), gy(1.80), "CREDO-M1 (N)", "2-3x GSR/BN", [ContactForm.VISUAL_RECON], size_px=34.0, tag="gsrn")
    _plot_sec_unit("MECH_APC_CO", gd_x, gd_y, "COUNTER-RECON GUARD", "10x BTR-80A (30mm)", [ContactForm.DIRECT, ContactForm.OBSTACLE], size_px=36.0, tag="guard")

    # --- GUARD ZONE (0..+4 km) ---
    _plot_sec_unit("MECH_APC_CO", rg_x, rg_y + 2.0, "REAR BOUND ALT BP", "BRDM-2 / APC Plt", [ContactForm.DIRECT], size_px=34.0, dashed=True, dy_label=20.0, tag="rearguard")
    _plot_sec_unit("ADA_SHORAD_PLT", sa19_x, sa19_y, "FWD SA-19 SHORAD", "4-6x SA-19/18 (2-5k)", [ContactForm.AIR_ADA], size_px=36.0, tag="sa19")

    # --- MBZ HANDOVER & SUPPORT ZONE (+4..+14 km) ---
    _plot_sec_unit("ATGM_PLT", gx(5.75), gy(3.65), "MBZ HANDOVER ATGM", "6-9x Kornet · ATR Lock", [ContactForm.DIRECT], size_px=36.0, tag="atr")
    _plot_sec_unit("MORTAR_BTY", gx(5.75), gy(7.45), "120mm MTR (DEFILADE)", "6x 2S12 (Smoke / Illum)", [ContactForm.INDIRECT], size_px=35.0, tag="mtr")
    _plot_sec_unit("RADAR_CBR_PLT", zoo_x, zoo_y, "ZOOPARK-1M CBR", "1-2x 1L219 · 3-6k", [ContactForm.ELECTROMAGNETIC, ContactForm.INDIRECT], size_px=36.0, tag="zoo")
    _plot_sec_unit("EW_PLT", gcs_x, gcs_y, "ORLAN-10 / LEER-3 GCS", "2x KamAZ · 1-3k off TOC", [ContactForm.ELECTROMAGNETIC], size_px=36.0, tag="gcs")
    _plot_sec_unit("RADAR_AD_PLT", dog_x, dog_y, "DOG EAR (BDE AD C2)", "1x 9S80M (4-10k)", [ContactForm.AIR_ADA, ContactForm.ELECTROMAGNETIC], size_px=36.0, tag="dog")

    _plot_sec_unit("FA_BN", fa_x, fa_y, "152mm FA BTY (DS PAA)", "18x 2S19/2A65 · 90s", [ContactForm.INDIRECT], size_px=37.0, tag="fa")
    _plot_sec_unit(
        "BDE_HQ_MAIN",
        toc_x,
        toc_y,
        "BDE MAIN TOC / IFC",
        "R-149BMR / 1V12 (8-12k)",
        [ContactForm.ELECTROMAGNETIC],
        size_px=32.0,
        label_pos="below_right_staff",
        title_col="#991b1b",
        tag="toc",
    )
    _plot_sec_unit("ADA_SAM_BTY", sa17_x, sa17_y, "SA-17 / SNOW DRIFT (DIV)", "2-3x TELAR + 1x TAR", [ContactForm.AIR_ADA], size_px=37.0, tag="sa17")

    # Clean Unboxed Haloed Proximity & RFC Callouts (Grid-Verified Offsets + 5px CAD knock-out!)
    callouts = [
        (gx(5.45), gy(1.05), "POF -> TRP 101", "#9a3412"),
        (gx(9.65), gy(4.60), "4.8 km (3-6k)", "#0369a1"),
        (gx(10.12), gy(6.62), "2.7 km (1-3k)", "#7c3aed"),
        (gx(11.58), gy(4.65), "RFC LOOP", "#7c3aed"),
        (gx(11.90), gy(8.85), "SHIELD", "#0284c7"),
        (gx(13.25), gy(6.40), "ADA COV", "#0284c7"),
        (gx(4.95), gy(10.95), "SILENT CUE", "#0e7490"),
    ]
    for cx, cy, txt, col in callouts:
        parts.append(_halo_text(cx, cy, txt, fill=col, font_size=13.4, font_weight=800, mono=True, halo_w=5.0))

    # Sleek Single-Row Bottom Legend Bar + 1:1 Grid Scale Bookend
    _draw_fullbleed_bottom_legend_bar(parts, x0=grid_x0, y_bar=890.0, bar_w=grid_w, slug=slug, mode="SECZONE")
    parts.append("</svg>")

    svg = "\n".join(parts)
    if out_path is not None:
        out_p = Path(out_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(svg)
    return svg


# =============================================================================
# GENERAL DOCTEMP RENDERER: STANDALONE P07 SEC ZONE + ATTACK DOCTEMPs
# =============================================================================

def render_doctemp_svg(
    ruleset: EffectiveRuleSet,
    out_path: str | Path | None = None,
    *,
    catalog_embed: bool = False,
) -> str:
    """Render a full-page 11x17-matched (1620x936) Sprint v16 L0 DOCTEMP SVG."""
    if ruleset.doctemp.id == "BTG_AREA_DEFENSE":
        return _render_btg_area_defense_multi_bn_svg(ruleset, out_path=out_path, catalog_embed=catalog_embed)
    if ruleset.doctemp.id == "BTG_MANEUVER_DEFENSE":
        return _render_btg_maneuver_defense_multi_bn_svg(ruleset, out_path=out_path, catalog_embed=catalog_embed)
    if catalog_embed and ruleset.doctemp.id == "BTG_INTEGRATED_ATTACK":
        return _render_multi_bn_offense_fullbleed_1to1_svg(ruleset, mode="INTEGRATED", out_path=out_path)
    if catalog_embed and ruleset.doctemp.id == "BTG_DISPERSED_ATTACK":
        return _render_multi_bn_offense_fullbleed_1to1_svg(ruleset, mode="DISPERSED", out_path=out_path)
    if catalog_embed and ruleset.doctemp.subtype == "SECURITY_ZONE":
        return _render_seczone_fullbleed_catalog_svg(ruleset, out_path=out_path)

    dt = ruleset.doctemp
    bde = ruleset.bde
    arch = _load_c2_arch_for_doctemp(dt.id)
    overrides: dict[str, dict[str, Any]] = arch.get("role_display_overrides", {})

    slug = f"dt_{_slugify(dt.id)}_{_slugify(bde.id.value)}"
    m_red = f"{slug}_arrow_red"
    m_teal = f"{slug}_arrow_teal"
    m_sky = f"{slug}_arrow_sky"
    m_vio = f"{slug}_arrow_violet"

    w, h = 1620, 936
    if catalog_embed:
        x0, y0, box_w, box_h = 26.0, 6.0, 1084.0, 726.0
    else:
        x0, y0, box_w, box_h = 26.0, 80.0, 1084.0, 588.0
    km_min, km_max = -8.5, 12.5
    sym_size = 33.0

    def km_to_x(km: float) -> float:
        return x0 + ((km - km_min) / (km_max - km_min)) * box_w

    def lat_to_y(lat: float) -> float:
        return y0 + 42.0 + (1.0 - lat) * (box_h - 82.0)

    nodes: list[dict[str, Any]] = []
    buckets: dict[int, list[DOCTEMPRole]] = {}
    for r in dt.roles:
        mid_km = 0.5 * (r.zone_band.min_km_from_feba + r.zone_band.max_km_from_feba)
        buckets.setdefault(int(round(mid_km / 2.2)), []).append(r)

    # Visual layout refinements (keeps JSON doctrine files untouched while guaranteeing zero overlaps)
    _layout_nudges: dict[str, dict[str, dict[str, Any]]] = {
        "SEC_ZONE_COUNTER_RECON": {
            "u3_guard": {"km_plot": -2.15, "lat_plot": 0.34},
            "u7_ada": {"km_plot": 1.75, "lat_plot": 0.14, "sys": "SA-19 / SA-18 (2-5k)"},
            "u9_toc": {"km_plot": 9.30, "lat_plot": 0.54},
        },
        "BTG_INTEGRATED_ATTACK": {
            "u8_toc": {"km_plot": 9.30, "lat_plot": 0.54},
        },
        "BTG_DISPERSED_ATTACK": {
            "u3_det_north": {"km_plot": 0.75, "lat_plot": 0.85},
            "u4_det_center": {"km_plot": 2.55, "lat_plot": 0.48},
            "u5_reserve": {"km_plot": 5.20, "lat_plot": 0.60},
            "u8_toc": {"km_plot": 9.30, "lat_plot": 0.56},
        },
    }
    dt_nudges = _layout_nudges.get(dt.id, {})

    for r in dt.roles:
        ov = dict(overrides.get(r.id, {}))
        if r.id in dt_nudges:
            ov.update(dt_nudges[r.id])
        if "km_plot" in ov and "lat_plot" in ov:
            px = km_to_x(float(ov["km_plot"]))
            py = lat_to_y(float(ov["lat_plot"]))
        else:
            zb = r.zone_band
            mid_km = 0.5 * (zb.min_km_from_feba + zb.max_km_from_feba) * (
                ruleset.effective_depth_factor if zb.min_km_from_feba >= 0 else 1.0
            )
            mid_km = max(km_min + 0.9, min(km_max - 1.1, mid_km))
            px = km_to_x(mid_km)
            grp = buckets[int(round(0.5 * (zb.min_km_from_feba + zb.max_km_from_feba) / 2.2))]
            idx = grp.index(r)
            lat_mid = 0.5 * (zb.lateral_min_frac + zb.lateral_max_frac)
            if len(grp) > 1:
                spread = min(0.30, max(0.14, (zb.lateral_max_frac - zb.lateral_min_frac) * 0.65))
                lat_mid = max(0.12, min(0.88, lat_mid + ((idx / (len(grp) - 1)) - 0.5) * spread))
            py = lat_to_y(lat_mid)

        label = str(ov.get("label", r.label))[:28]
        sys_txt = str(ov.get("sys", bde.systems.get(r.preferred_system_key, r.echelon.upper())))[:28]
        sym_key = _resolve_2525d_key(r.id, label, r.functional_group, r.echelon, r.preferred_system_key, bde.id)
        nodes.append(
            {
                "id": r.id,
                "label": label,
                "sys": sys_txt,
                "echelon": r.echelon,
                "functional_group": r.functional_group,
                "sym_key": sym_key,
                "contact_forms": list(r.contact_forms),
                "x": px,
                "y": py,
                "label_w": _estimate_label_width(label, sys_txt),
                "is_enabler_overlay": False,
            }
        )

    for en in arch.get("enabler_nodes", []):
        label = str(en["label"])[:28]
        sys_txt = str(en["sys"])[:28]
        cfs = [ContactForm(c) for c in en.get("contact_forms", [])]
        fg = en.get("functional_group", "ada")
        ech = en.get("echelon", "plt")
        sym_key = _resolve_2525d_key(en["id"], label, fg, ech, "", bde.id)
        nodes.append(
            {
                "id": en["id"],
                "label": label,
                "sys": sys_txt,
                "echelon": ech,
                "functional_group": fg,
                "sym_key": sym_key,
                "contact_forms": cfs,
                "x": km_to_x(float(en["km_plot"])),
                "y": lat_to_y(float(en["lat_plot"])),
                "label_w": _estimate_label_width(label, sys_txt),
                "is_enabler_overlay": True,
            }
        )

    fx = km_to_x(0.0)
    hx = km_to_x(3.2)
    has_handover = any(RoleTrait.HANDOVER_LOCKED in r.traits for r in dt.roles)
    is_sec = dt.subtype == "SECURITY_ZONE"
    is_offense = dt.category == "OFFENSE"

    aa1_y = y0 + box_h * 0.44
    aa2_y = y0 + box_h * 0.68
    keepouts: list[tuple[float, float, float, float]] = [
        (x0, y0, x0 + box_w, y0 + 52.0),  # Zone headers + top Phase Line end labels
        (x0, y0 + box_h - 32.0, x0 + box_w, y0 + box_h),  # Bottom Phase Line end labels
    ]
    if is_sec:
        keepouts.append((x0 + 4.0, aa1_y - 26.0, x0 + 188.0, aa1_y + 26.0))
        keepouts.append((x0 + 4.0, aa2_y - 26.0, x0 + 188.0, aa2_y + 26.0))
        # Protect SCREEN (S) at -4.6k and GUARD (G) at +0.32k
        keepouts.append((km_to_x(-4.6) - 18.0, y0 + 116.0, km_to_x(-4.6) + 18.0, y0 + box_h - 56.0))
        keepouts.append((km_to_x(0.32) - 18.0, y0 + 116.0, km_to_x(0.32) + 18.0, y0 + box_h - 56.0))
        # Protect 2x Airborne Hostile Air UAV orbits on P05 (Orlan-10 #1 RISTA + Leer-3 / Orlan #2)
        p05_uav1 = (km_to_x(-2.60), y0 + box_h * 0.40)
        p05_uav2 = (km_to_x(1.75), y0 + box_h * 0.36)
        keepouts.append((p05_uav1[0] - 66.0, p05_uav1[1] - 26.0, p05_uav1[0] + 66.0, p05_uav1[1] + 54.0))
        keepouts.append((p05_uav2[0] - 58.0, p05_uav2[1] - 26.0, p05_uav2[0] + 58.0, p05_uav2[1] + 54.0))
    else:
        # Protect Red Main / Supporting offensive hollow axes cleanly
        if dt.id == "BTG_DISPERSED_ATTACK":
            keepouts.append((km_to_x(-4.6), y0 + box_h * 0.10, km_to_x(-0.4), y0 + box_h * 0.20))
            keepouts.append((x0 + 18.0, y0 + box_h * 0.47, km_to_x(0.80), y0 + box_h * 0.58))
            keepouts.append((x0 + 18.0, y0 + box_h * 0.67, km_to_x(-1.0), y0 + box_h * 0.77))
            keepouts.append((km_to_x(2.8) - 26.0, y0 + 96.0, km_to_x(3.6) + 26.0, y0 + 178.0))
        else:
            keepouts.append((x0 + 18.0, y0 + box_h * 0.30, km_to_x(0.6), y0 + box_h * 0.39))
            keepouts.append((x0 + 18.0, y0 + box_h * 0.67, km_to_x(0.5), y0 + box_h * 0.77))
            keepouts.append((km_to_x(3.2) - 26.0, y0 + 96.0, km_to_x(4.1) + 26.0, y0 + 178.0))

    node_pos = _resolve_node_boxes(nodes, keepouts, x0, y0, box_w, box_h, size_px=sym_size)

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'preserveAspectRatio="xMidYMid meet" style="font-family: {_FONT_STACK}; background:#ffffff;">',
        "<defs>",
        f'  <marker id="{m_red}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 9 5 L 0 9 z" fill="#b91c1c"/></marker>',
        f'  <marker id="{m_teal}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#0e7490"/></marker>',
        f'  <marker id="{m_sky}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#0284c7"/></marker>',
        f'  <marker id="{m_vio}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#7c3aed"/></marker>',
        "</defs>",
        # White paper base & optional standalone Header card
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="#ffffff"/>',
    ]
    if not catalog_embed:
        parts.extend(
            [
                f'<rect x="14" y="10" width="{w-28}" height="60" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.5"/>',
                '<rect x="14" y="10" width="7" height="60" rx="2" fill="#b91c1c"/>',
                f'<text x="32" y="36" font-size="20.5" font-weight="800" fill="#0f172a">L0 DOCTEMP // {escape(dt.name.upper())}</text>',
                f'<text x="32" y="59" font-size="13.8" font-weight="600" fill="#334155">{escape(bde.label)} | Ref: {escape(dt.doctrine_ref)} | Prep: {ruleset.prep_state.value.title()} | CE: {ruleset.combat_eff_pct}% | MIL-STD-2525D &amp; FM 1-02.2</text>',
                f'<rect x="{w-312}" y="20" width="150" height="27" rx="4" fill="#1e293b"/>',
                f'<text x="{w-237}" y="38.5" text-anchor="middle" font-size="13.2" font-weight="800" fill="#ffffff">L0 WHITE-SHEET</text>',
                f'<rect x="{w-154}" y="20" width="130" height="27" rx="4" fill="#15803d"/>',
                f'<text x="{w-89}" y="38.5" text-anchor="middle" font-size="13.2" font-weight="800" fill="#ffffff">UNCLASSIFIED</text>',
            ]
        )
    parts.append(f'<rect x="{x0}" y="{y0}" width="{box_w}" height="{box_h}" rx="5" fill="#ffffff" stroke="#94a3b8" stroke-width="1.6"/>')

    # Functional zones shading
    if is_sec:
        z_defs = [
            ("FORWARD SCREEN (S)", -8.5, 0.0, "#fffbeb", "#92400e"),
            ("GUARD ZONE (G)", 0.0, 3.2, "#fef2f2", "#991b1b"),
            ("MBZ HANDOVER / C2, RADARS & FIRES (6-12 KM)", 3.2, 12.5, "#f5f3ff", "#5b21b6"),
        ]
    elif is_offense:
        z_defs = [
            ("RECON BELT (BRM-3K / CREDO-M1)", -8.5, -1.0, "#fffbeb", "#92400e"),
            ("FIXING / ASSAULT", -1.0, 3.8, "#fef2f2", "#991b1b"),
            ("EXPLOIT, C2 / IFC, RADARS & ADA (6-12 KM)", 3.8, 12.5, "#f5f3ff", "#5b21b6"),
        ]
    else:
        z_defs = [
            ("DISRUPTION ZONE (DZ)", -8.5, 0.0, "#fffbeb", "#92400e"),
            ("BATTLE ZONE (BZ)", 0.0, 4.5, "#fef2f2", "#991b1b"),
            ("SUPPORT ZONE: C2 / IFC, RADARS & DIV ADA (6-12 KM)", 4.5, 12.5, "#f5f3ff", "#5b21b6"),
        ]

    for zlabel, z1, z2, bg, fg in z_defs:
        zx1, zx2 = km_to_x(z1), km_to_x(z2)
        parts.append(f'<rect x="{zx1:.1f}" y="{y0}" width="{zx2-zx1:.1f}" height="{box_h}" fill="{bg}" opacity="0.44"/>')
        lbl_x = (zx1 + zx2) * 0.5
        if has_handover and z1 <= 3.2 <= z2 and abs(lbl_x - hx) < 72:
            lbl_x = zx1 + (hx - zx1) * 0.5
        parts.append(_halo_text(lbl_x, y0 + 21.0, zlabel, fill=fg, font_size=13.6, font_weight=800, halo_w=3.8))

    # Subtle rear ADA umbrella halo around SA-17/Snow Drift + TOC + FA (8.5..12.35 km)
    ada_x1, ada_x2 = km_to_x(8.5), km_to_x(12.35)
    parts.append(
        f'<rect x="{ada_x1:.1f}" y="{y0+32:.1f}" width="{ada_x2-ada_x1:.1f}" height="{box_h-42:.1f}" rx="12" '
        f'fill="#e0f2fe" fill-opacity="0.24" stroke="#0284c7" stroke-width="1.3" stroke-dasharray="6 4"/>'
    )

    # Vertical 2km reference grid lines + bottom ruler
    for km in range(-8, 13, 2):
        gx = km_to_x(float(km))
        if km != 0:
            parts.append(
                f'<line x1="{gx:.1f}" y1="{y0+28}" x2="{gx:.1f}" y2="{y0+box_h}" stroke="#e2e8f0" stroke-width="1" stroke-dasharray="4 4"/>'
            )
        parts.append(
            f'<text x="{gx:.1f}" y="{y0+box_h+19:.1f}" text-anchor="middle" font-family="{_MONO_STACK}" font-size="13.2" font-weight="700" fill="#475569">{km:+d} km</text>'
        )

    # =========================================================================
    # AUTHENTIC FM 1-02.2 CONTROL MEASURES PER DOCTEMP TYPE
    # =========================================================================
    pl_top = y0 + 28.0
    pl_bot = y0 + box_h - 6.0
    if is_offense:
        parts.append(draw_phase_line(fx, pl_top, pl_bot, name="PL LD / LC", color="#991B1B", dashed=True))
    else:
        parts.append(draw_phase_line(fx, pl_top, pl_bot, name="PL FEBA", color="#991B1B", dashed=True))
    if has_handover:
        parts.append(draw_phase_line(hx, pl_top, pl_bot, name="PL HANDOVER (ATR LOCK)", color="#5B21B6", dashed=True))

    if is_sec:
        # P05 SECURITY ZONE: Hollow Blue Approach Axes + FM 1-02.2 SCREEN (S) + GUARD (G) + Minebelt + TRP + DP
        parts.append(draw_axis_of_advance([(x0 + 10.0, aa1_y), (x0 + 184.0, aa1_y)], kind="BLUE_SUPP_ATK", label="BLUE REC", width=19.0))
        parts.append(draw_axis_of_advance([(x0 + 10.0, aa2_y), (x0 + 188.0, aa2_y)], kind="BLUE_MAIN_ATK", label="BLUE ME", width=22.0))

        # Serrated FM 1-02.2 SCREEN (S) line at -4.6 km & GUARD (G) line at +0.32 km
        scr_x = km_to_x(-4.6)
        grd_x = km_to_x(0.32)
        parts.append(draw_obstacle_or_task("SCREEN", [(scr_x, y0 + 116.0), (scr_x, y0 + box_h - 56.0)], label="", color=HOSTILE_RED))
        parts.append(draw_obstacle_or_task("GUARD", [(grd_x, y0 + 116.0), (grd_x, y0 + box_h - 56.0)], label="", color=HOSTILE_RED))

        # Green Horned Minefield Strip + Prepared Rear Alt BP + Displacement arrow
        if "u3_guard" in node_pos and "u4_rear_guard" in node_pos:
            rgx, rgy = node_pos["u4_rear_guard"]
            parts.append(
                draw_battle_position(
                    rgx, rgy - 2.0, 82.0, 62.0, echelon="|", label="", facing_deg=270.0, prepared=True, firing_limits=True, firing_range=36.0
                )
            )
            gx_u, gy_u = node_pos["u3_guard"]
            parts.append(draw_obstacle_or_task("BOUND_DISPLACE", [(gx_u + 46.0, gy_u - 18.0), (rgx - 46.0, rgy - 14.0)], label="", color="#b45309"))

        parts.append(draw_minefield_strip(km_to_x(-0.45), y0 + box_h * 0.56, y0 + box_h * 0.74, thickness=16.0, lane_y=None, label="", color=OBSTACLE_GREEN))
        parts.append(draw_trp(km_to_x(-3.55), y0 + box_h * 0.56, code="101", stroke=HOSTILE_RED, arm=10.0))
        parts.append(draw_decision_point(km_to_x(1.90), y0 + box_h * 0.21, number="1", r=16.5, color=HOSTILE_RED, cue_pos="top"))

        # 2x Airborne Hostile Air UAV Orbits (UAV_AIR_HOSTILE) on P05 Security Zone + dotted RFC Loop to GCS!
        u1x, u1y = p05_uav1
        u2x, u2y = p05_uav2
        if "u8_ew_uas" in node_pos:
            gx_ew, gy_ew = node_pos["u8_ew_uas"]
            parts.append(
                f'<path d="M {u2x+50:.1f},{u2y+6:.1f} Q {(u2x+gx_ew)*0.5:.1f},{gy_ew-22:.1f} {gx_ew-24:.1f},{gy_ew:.1f}" '
                f'fill="none" stroke="#7c3aed" stroke-width="1.8" stroke-dasharray="2 5" marker-end="url(#{m_vio})" opacity="0.78"/>'
            )
        parts.append(_air_uav_orbit_graphic(u1x, u1y, "Orlan-10 #1 (RISTA)", "Screens Blue Rec", rx=58.0, ry=18.0, size_px=26.0, prefix=f"{slug}_p05uav1"))
        parts.append(_air_uav_orbit_graphic(u2x, u2y, "Leer-3 / Orlan #2", "EW / Handover RFC", rx=50.0, ry=18.0, size_px=26.0, prefix=f"{slug}_p05uav2"))

    elif is_offense:
        # OFFENSE DOCTEMPs (Integrated Attack Tank & Dispersed Attack Mtzd):
        # Authentic Hostile Red Hollow Double-Line RED_MAIN_ATK (double-chevron!) & RED_SUPP_ATK
        is_dispersed = dt.id == "BTG_DISPERSED_ATTACK"
        y_main = y0 + box_h * 0.34
        y_supp = y0 + box_h * 0.72
        if is_dispersed:
            parts.append(
                draw_axis_of_advance(
                    [(km_to_x(0.75), y0 + box_h * 0.53), (km_to_x(-2.4), y0 + box_h * 0.51), (x0 + 24.0, y0 + box_h * 0.48)],
                    kind="RED_MAIN_ATK",
                    label="ASSAULT (ME)",
                    width=24.0,
                    label_fraction=0.50,
                )
            )
            parts.append(
                draw_axis_of_advance(
                    [(km_to_x(-0.3), y0 + box_h * 0.14), (km_to_x(-2.4), y0 + box_h * 0.14), (km_to_x(-4.6), y0 + box_h * 0.14)],
                    kind="RED_SUPP_ATK",
                    label="BYPASS (N)",
                    width=19.0,
                    label_fraction=0.44,
                )
            )
            parts.append(
                draw_axis_of_advance(
                    [(km_to_x(-1.4), y_supp), (x0 + 38.0, y_supp)],
                    kind="RED_SUPP_ATK",
                    label="FEINT (S)",
                    width=19.0,
                    label_fraction=0.48,
                )
            )
            if "u5_reserve" in node_pos:
                rx_r, ry_r = node_pos["u5_reserve"]
                parts.append(draw_assembly_area(rx_r, ry_r + 13.0, 98.0, 58.0, label="", stroke=HOSTILE_RED, dashed=True))
            if "u2_feint_south" in node_pos:
                fx_u, fy_u = node_pos["u2_feint_south"]
                parts.append(draw_obstacle_or_task("FIX", [(fx_u - 36.0, fy_u), (fx_u - 118.0, fy_u)], label="FIX", color=HOSTILE_RED))
            parts.append(draw_trp(km_to_x(-4.3), y0 + box_h * 0.59, code="101", stroke=HOSTILE_RED, arm=10.0))
            parts.append(draw_decision_point(km_to_x(3.2), y0 + 128.0, number="1", r=16.5, color=HOSTILE_RED, cue_pos="bottom"))
        else:
            # Integrated Attack Tank: Bold RED_MAIN_ATK + RED_SUPP_ATK + FIX + AA/Exploit Coil + DP 1
            parts.append(
                draw_axis_of_advance(
                    [(km_to_x(0.6), y_main), (km_to_x(-2.8), y_main), (x0 + 24.0, y_main)],
                    kind="RED_MAIN_ATK",
                    label="MAIN ATK (TANK)",
                    width=24.0,
                    label_fraction=0.46,
                )
            )
            parts.append(
                draw_axis_of_advance(
                    [(km_to_x(0.45), y_supp), (x0 + 38.0, y_supp)],
                    kind="RED_SUPP_ATK",
                    label="FIXING AXIS",
                    width=19.0,
                    label_fraction=0.48,
                )
            )
            if "u3_fixing" in node_pos:
                fx_u, fy_u = node_pos["u3_fixing"]
                parts.append(draw_obstacle_or_task("FIX", [(fx_u - 38.0, fy_u), (fx_u - 112.0, fy_u)], label="FIX", color=HOSTILE_RED))
            if "u5_exploit" in node_pos:
                ex_x, ex_y = node_pos["u5_exploit"]
                parts.append(draw_assembly_area(ex_x, ex_y + 13.0, 96.0, 58.0, label="", stroke=HOSTILE_RED, dashed=True))
            parts.append(draw_trp(km_to_x(-4.3), y0 + box_h * 0.52, code="101", stroke=HOSTILE_RED, arm=10.0))
            parts.append(draw_decision_point(km_to_x(3.65), y0 + 128.0, number="1", r=16.5, color=HOSTILE_RED, cue_pos="bottom"))

    # Doctrinal Graph Edges (subtle supporting linkages)
    for edge in dt.edges:
        if edge.src in node_pos and edge.dst in node_pos:
            sx, sy = node_pos[edge.src]
            dx, dy = node_pos[edge.dst]
            dash = ' stroke-dasharray="5 3"' if edge.relation in ("overwatch", "screen_for") else ""
            col = "#0369a1" if edge.relation == "protect" else "#b91c1c"
            parts.append(
                f'<line x1="{sx}" y1="{sy}" x2="{dx}" y2="{dy}" stroke="{col}" stroke-width="1.6"{dash} marker-end="url(#{m_red})" opacity="0.45"/>'
            )

    # C2 / Sensor / ADA Proximity Tethers
    tether_specs: list[tuple[float, float, float, float, str, str, bool]] = []
    for teth in arch.get("proximity_tethers", []):
        s_id, d_id = teth["src"], teth["dst"]
        if s_id in node_pos and d_id in node_pos:
            sx, sy = node_pos[s_id]
            dx, dy = node_pos[d_id]
            tcol = teth.get("color", "#7c3aed")
            tlbl = str(teth.get("label", ""))
            marker = f"url(#{m_teal})" if "CUE" in tlbl else (f"url(#{m_sky})" if tcol == "#0284c7" else "")
            m_attr = f' marker-end="{marker}"' if marker else ""
            if "ADA COV" in tlbl:
                ctrl_x = min(x0 + box_w - 16.0, max(sx, dx) + 114.0)
                ctrl_y = 0.5 * (sy + dy)
                parts.append(
                    f'<path d="M {sx:.1f},{sy:.1f} Q {ctrl_x:.1f},{ctrl_y:.1f} {dx:.1f},{dy:.1f}" '
                    f'fill="none" stroke="{tcol}" stroke-width="2.1" stroke-dasharray="6 3"{m_attr} opacity="0.86"/>'
                )
                t_b = 0.68
                bx = (1 - t_b) ** 2 * sx + 2 * (1 - t_b) * t_b * ctrl_x + t_b ** 2 * dx
                by = (1 - t_b) ** 2 * sy + 2 * (1 - t_b) * t_b * ctrl_y + t_b ** 2 * dy
                tether_specs.append((bx, by, sx, sy, tlbl, tcol, True))
            else:
                parts.append(
                    f'<line x1="{sx}" y1="{sy}" x2="{dx}" y2="{dy}" stroke="{tcol}" stroke-width="2.1" stroke-dasharray="6 3"{m_attr} opacity="0.86"/>'
                )
                tether_specs.append((sx, sy, dx, dy, tlbl, tcol, False))

    # Draw Nodes — 100% Official MIL-STD-2525D Hostile Red Icons + Unboxed Haloed Typography!
    node_boxes: list[tuple[float, float, float, float]] = []
    for n in nodes:
        rx, ry = node_pos[n["id"]]
        sym_key = n["sym_key"]
        spec = get_symbol_spec(sym_key)
        m = get_symbol_metrics(sym_key, size_px=sym_size)
        is_hq = spec["is_hq"]

        sym_sz = 29.0 if is_hq else sym_size
        m = get_symbol_metrics(sym_key, size_px=sym_sz)

        node_dy_lbl = 14.0 if (is_sec and n["id"] == "u4_rear_guard") else 0.0
        _draw_unit_with_halo_label(
            parts,
            sym_key,
            rx,
            ry,
            n["label"],
            n["sys"],
            size_px=sym_sz,
            label_pos="below_right_staff" if is_hq else "bottom",
            title_col="#991b1b" if is_hq else "#0f172a",
            sub_col="#334155",
            dy_label=node_dy_lbl,
            prefix=f"{slug}_{n['id']}",
        )

        # Contact form badges cleanly to the right of diamond (>= 13.2px text)
        bx = rx + m["frame_half_w"] + 5.0
        for cf in n["contact_forms"][:2]:
            badge, bcol = _CONTACT_BADGE[cf]
            bw = 28.0
            parts.append(f'<rect x="{bx:.1f}" y="{ry-9.5:.1f}" width="{bw:.1f}" height="19" rx="3" fill="{bcol}"/>')
            parts.append(
                f'<text x="{bx+bw*0.5:.1f}" y="{ry+4.5:.1f}" text-anchor="middle" font-size="13.2" font-weight="800" fill="#ffffff">{badge}</text>'
            )
            bx += bw + 3.0

        lw = n["label_w"]
        if is_hq:
            node_boxes.append((rx + m["dx0"] - 4.0, ry + m["dy0"] - 4.0, max(rx + m["dx1"] + 6.0, rx - m["frame_half_w"] + 10.0 + lw), max(ry + m["dy1"] + 4.0, ry + m["frame_half_h"] + 40.0)))
        else:
            hw = max(lw * 0.5, m["frame_half_w"] + 4.0)
            badge_reach = m["frame_half_w"] + 5.0 + 31.0 * min(2, len(n["contact_forms"]))
            node_boxes.append((rx - hw - 4.0, ry + m["dy0"] - 4.0, rx + max(hw, badge_reach) + 4.0, ry + m["frame_half_h"] + 40.0))

    # Place Unboxed Haloed Proximity Tether Labels avoiding every node, badge, keepout & previous label
    placed_boxes: list[tuple[float, float, float, float]] = list(node_boxes) + list(keepouts)

    def _overlap_area(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
        ox = min(a[2], b[2]) - max(a[0], b[0])
        oy = min(a[3], b[3]) - max(a[1], b[1])
        return max(0.0, ox) * max(0.0, oy)

    for p1x, p1y, p2x, p2y, tlbl, tcol, is_pt in tether_specs:
        if not tlbl:
            continue
        pw = max(64.0, len(tlbl) * 8.4 + 12.0)
        ph = 20.0
        if is_pt:
            anchors = [(p1x, p1y)]
        else:
            anchors = [
                (p1x + (p2x - p1x) * frac, p1y + (p2y - p1y) * frac)
                for frac in (0.50, 0.42, 0.58, 0.34, 0.66, 0.25, 0.75)
            ]
        raw_offsets = [(ox, oy) for ox in range(-120, 121, 16) for oy in range(-84, 85, 14)]
        raw_offsets.sort(key=lambda d: d[0] * d[0] + d[1] * d[1])
        best_x, best_y, best_pen = anchors[0][0], anchors[0][1], 1e18
        found_clean = False
        for ax, ay in anchors:
            for ox, oy in raw_offsets:
                tx = max(x0 + pw * 0.5 + 6.0, min(x0 + box_w - pw * 0.5 - 6.0, ax + ox))
                ty = max(y0 + 52.0, min(y0 + box_h - 36.0, ay + oy))
                tb = (tx - pw * 0.5 - 3.0, ty - ph * 0.5 - 3.0, tx + pw * 0.5 + 3.0, ty + ph * 0.5 + 3.0)
                pen = sum(_overlap_area(tb, b) for b in placed_boxes)
                dist_pen = ((tx - anchors[0][0]) ** 2 + (ty - anchors[0][1]) ** 2) * 1e-4
                if pen == 0.0:
                    best_x, best_y = tx, ty
                    found_clean = True
                    break
                if pen + dist_pen < best_pen:
                    best_pen = pen + dist_pen
                    best_x, best_y = tx, ty
            if found_clean:
                break
        placed_boxes.append((best_x - pw * 0.5 - 3.0, best_y - ph * 0.5 - 3.0, best_x + pw * 0.5 + 3.0, best_y + ph * 0.5 + 3.0))
        parts.append(_halo_text(best_x, best_y + 4.0, tlbl, fill=tcol, font_size=13.2, font_weight=800, mono=True, halo_w=4.4))

    # =========================================================================
    # RIGHT DOCTRINE / BDE / CALL-MBCT / DSM / LEGEND PANEL (ZERO '...' ELLIPSES!)
    # =========================================================================
    px = 1124.0
    pw_panel = w - px - 14.0  # 482 px
    parts.append(f'<rect x="{px:.1f}" y="{y0:.1f}" width="{pw_panel:.1f}" height="{box_h:.1f}" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.5"/>')
    spr = 1.22 if catalog_embed else 1.00
    cur_y = y0 + 24.0 * spr
    parts.append(f'<text x="{px+14:.1f}" y="{cur_y:.1f}" font-size="14.4" font-weight="800" fill="#0f172a">1. BDE ENVELOPE &amp; RECON BASELINE</text>')
    cur_y += 20.0 * spr
    specs = [
        f"Frontage Norm: {ruleset.effective_frontage_km} km (CE {ruleset.combat_eff_pct}%)",
        f"Max Veh Slope: {bde.max_slope_deg:.0f} deg (Dismt {bde.dismount_slope_deg:.0f} deg)",
        f"Road Tether: {str(int(bde.max_road_tether_m)) + ' m' if bde.max_road_tether_m else 'Untethered Tracked'}",
        f"DF / IF / ADA: {bde.df_range_m/1000:.1f} / {bde.if_range_m/1000:.0f} / {bde.ada_radius_m/1000:.1f} km",
        "Recon: 1x DTG + 1x BTG + 2-3x Credo/BN + 2-3 Air UAV",
    ]
    for s in specs:
        parts.append(f'<text x="{px+16:.1f}" y="{cur_y:.1f}" font-size="13.2" fill="#334155">• {escape(s)}</text>')
        cur_y += 18.2 * spr

    cur_y += 8.0 * spr
    parts.append(f'<line x1="{px+12:.1f}" y1="{cur_y-13:.1f}" x2="{px+pw_panel-12:.1f}" y2="{cur_y-13:.1f}" stroke="#e2e8f0" stroke-width="1.1"/>')
    parts.append(f'<text x="{px+14:.1f}" y="{cur_y+2:.1f}" font-size="14.4" font-weight="800" fill="#0f172a">2. CALL (L0b) + MBCT VOTE (L0c)</text>')
    cur_y += 20.0 * spr
    for rec in ruleset.rule_records[:5]:
        st_col = "#b91c1c" if "DIVERGENCE" in rec.status else ("#7c3aed" if "COUNTER" in rec.status else "#0369a1")
        # Clean concise title without '...' ellipses
        clean_title = rec.title.split(" — ")[0].split(" (")[0].strip()
        if len(clean_title) > 46:
            clean_title = " ".join(clean_title[:46].split(" ")[:-1]).rstrip(" ,;:-")
        line = f"[{rec.effective_weight:.2f}x] {clean_title}"
        parts.append(f'<text x="{px+16:.1f}" y="{cur_y:.1f}" font-size="13.2" font-weight="700" fill="{st_col}">{escape(line)}</text>')
        cur_y += 18.0 * spr

    cur_y += 8.0 * spr
    parts.append(f'<line x1="{px+12:.1f}" y1="{cur_y-13:.1f}" x2="{px+pw_panel-12:.1f}" y2="{cur_y-13:.1f}" stroke="#e2e8f0" stroke-width="1.1"/>')
    parts.append(f'<text x="{px+14:.1f}" y="{cur_y+2:.1f}" font-size="14.4" font-weight="800" fill="#0f172a">3. DECISION SUPPORT BRANCHES</text>')
    cur_y += 20.0 * spr
    for dsm in dt.dsm_triggers[:2]:
        cond_h = _humanize_dp_text(dsm.condition, dt.roles)
        act_h = _humanize_dp_text(dsm.branch_action, dt.roles)
        c_lines = _wrap_lines_clean(f"{dsm.dp_id}: {cond_h}", width=52, max_lines=2)
        for cl in c_lines:
            parts.append(f'<text x="{px+16:.1f}" y="{cur_y:.1f}" font-size="13.2" font-weight="800" fill="#991b1b">{escape(cl)}</text>')
            cur_y += 16.8 * spr
        a_lines = _wrap_lines_clean(f"-> {act_h}", width=54, max_lines=2)
        for al in a_lines:
            parts.append(f'<text x="{px+20:.1f}" y="{cur_y:.1f}" font-size="13.2" fill="#334155">{escape(al)}</text>')
            cur_y += 16.8 * spr
        cur_y += 4.5 * spr

    cur_y += 6.0 * spr
    parts.append(f'<line x1="{px+12:.1f}" y1="{cur_y-12:.1f}" x2="{px+pw_panel-12:.1f}" y2="{cur_y-12:.1f}" stroke="#e2e8f0" stroke-width="1.1"/>')
    parts.append(f'<text x="{px+14:.1f}" y="{cur_y+3:.1f}" font-size="14.4" font-weight="800" fill="#0f172a">4. FORMS OF CONTACT LEGEND</text>')
    cur_y += 23.0 * spr
    lx = px + 16.0
    for idx, (cf, (badge, bcol)) in enumerate(_CONTACT_BADGE.items()):
        bx = lx + (idx % 2) * 224.0
        by = cur_y + (idx // 2) * (24.5 * spr)
        if by > y0 + box_h - 8.0:
            break
        parts.append(f'<rect x="{bx:.1f}" y="{by-14.0:.1f}" width="31" height="19.0" rx="3" fill="{bcol}"/>')
        parts.append(f'<text x="{bx+15.5:.1f}" y="{by-0.2:.1f}" text-anchor="middle" font-size="13.2" font-weight="800" fill="#ffffff">{badge}</text>')
        parts.append(f'<text x="{bx+38:.1f}" y="{by-0.2:.1f}" font-size="13.2" font-weight="600" fill="#334155">{escape(_CONTACT_DISPLAY[cf])}</text>')

    # Bottom Full-Width C2 / Sensor / ADA Proximity & "WHY" Rationale Strip
    wy = 760.0 if catalog_embed else 696.0
    wh = 168.0 if catalog_embed else 208.0
    ww = w - 40.0
    parts.append(f'<rect x="26" y="{wy:.1f}" width="{ww:.1f}" height="{wh:.1f}" rx="6" fill="#f8fafc" stroke="#94a3b8" stroke-width="1.5"/>')
    parts.append(f'<path d="M 32,{wy:.1f} H {26+ww-6:.1f} Q {26+ww:.1f},{wy:.1f} {26+ww:.1f},{wy+6:.1f} V {wy+30:.1f} H 26 V {wy+6:.1f} Q 26,{wy:.1f} 32,{wy:.1f} Z" fill="#1e293b"/>')
    parts.append(
        f'<text x="40" y="{wy+20.5:.1f}" font-size="14.4" font-weight="800" fill="#ffffff">C2 &lt;-&gt; SENSOR / ADA PROXIMITY &amp; &quot;WHY&quot; ANNOTATIONS (DOCTRINAL SPACING — ZERO TERRAIN)</text>'
    )
    parts.append(
        f'<text x="{26+ww-14:.1f}" y="{wy+20.5:.1f}" text-anchor="end" font-size="13.2" font-weight="700" fill="#cbd5e1">RECON: 1x DTG Co + 1x BTG Co + BN Credo-M1</text>'
    )

    why_notes = arch.get("why_notes", _DEFAULT_C2_ARCHITECTURE["why_notes"])[:4]
    n_why = max(1, len(why_notes))
    gap = 12.0
    cw_why = (ww - 24.0 - gap * (n_why - 1)) / n_why
    for idx, note in enumerate(why_notes):
        cx = 38.0 + idx * (cw_why + gap)
        cy = wy + 40.0
        ch = wh - 50.0
        ncol = note.get("color", "#0369a1")
        parts.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cw_why:.1f}" height="{ch:.1f}" rx="5" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.3"/>')
        parts.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="6" height="{ch:.1f}" rx="2" fill="{ncol}"/>')
        title_lines = _wrap_lines_clean(str(note["tag"]), width=36, max_lines=2)
        ty = cy + 22.0
        for tl in title_lines:
            parts.append(f'<text x="{cx+15:.1f}" y="{ty:.1f}" font-size="14.0" font-weight="800" fill="{ncol}">{escape(tl)}</text>')
            ty += 18.0
        body_lines = _wrap_lines_clean(str(note["text"]), width=42, max_lines=5)
        ty += 6.0
        for bl in body_lines:
            parts.append(f'<text x="{cx+15:.1f}" y="{ty:.1f}" font-size="13.5" fill="#334155">{escape(bl)}</text>')
            ty += 18.5

    if not catalog_embed:
        parts.append(
            f'<text x="26" y="{h-12}" font-size="13.2" font-weight="700" fill="#475569">PURE L0 DOCTRINAL TEMPLATE — ZERO TERRAIN / ZERO COORDINATES | COMPILES TO ANY AO VIA L1-L4</text>'
        )
        parts.append(
            f'<text x="{w-16}" y="{h-12}" text-anchor="end" font-size="13.2" font-weight="700" fill="#15803d">UNCLASSIFIED // MIL-STD-2525D &amp; FM 1-02.2 ENGINE v15.2</text>'
        )
    parts.append("</svg>")

    svg = "\n".join(parts)
    if out_path is not None:
        out_p = Path(out_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(svg)
    return svg


# =============================================================================
# P03: 3-STAGE ORDER OF MARCH (MOVEMENT -> PRE-BATTLE -> BATTLE FORMATION)
# =============================================================================

def render_order_of_march_svg(
    spec_path: str | Path | None = None,
    out_path: str | Path | None = None,
    *,
    catalog_embed: bool = False,
) -> str:
    """Render full-page 11x17-matched (1660x964) 3-Stage Order-of-March L0 DOCTEMP SVG (v15.2 MIL-STD-2525D)."""
    if spec_path is None:
        spec_path = DATA_DIR / "doctemps" / "movement" / "btg_order_of_march_movement_to_maneuver.json"
    spec = json.loads(Path(spec_path).read_text())

    slug = "dt_oom"
    a_red = f"{slug}_arr_red"
    a_vio = f"{slug}_arr_violet"
    a_teal = f"{slug}_arr_teal"
    a_sl = f"{slug}_arr_slate"
    p_gap = f"{slug}_gap_hatch"

    w, h = 1660, 964
    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'preserveAspectRatio="xMidYMid meet" style="font-family: {_FONT_STACK}; background:#ffffff;">',
        "<defs>",
        f'  <marker id="{a_red}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#b91c1c"/></marker>',
        f'  <marker id="{a_vio}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#6d28d9"/></marker>',
        f'  <marker id="{a_teal}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#0e7490"/></marker>',
        f'  <marker id="{a_sl}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 9 5 L 0 9 z" fill="#475569"/></marker>',
        f'  <pattern id="{p_gap}" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        '<line x1="0" y1="0" x2="0" y2="10" stroke="#94a3b8" stroke-width="2.2" opacity="0.45"/></pattern>',
        "</defs>",
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="#ffffff"/>',
    ]
    if not catalog_embed:
        parts.extend(
            [
                f'<rect x="14" y="8" width="{w-28}" height="54" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.5"/>',
                '<rect x="14" y="8" width="7" height="54" rx="2" fill="#b91c1c"/>',
                '<text x="32" y="32" font-size="21.0" font-weight="800" fill="#0f172a">L0 DOCTEMP // BTG ORDER OF MARCH: MOVEMENT -&gt; PRE-BATTLE -&gt; BATTLE FORMATION</text>',
                f'<text x="32" y="53" font-size="13.8" font-weight="600" fill="#334155">{escape(spec["doctrine_ref"])} | White-Sheet 3-Stage True-Scale Schematic (0 Coordinates) | Official MIL-STD-2525D &amp; FM 1-02.2</text>',
                f'<rect x="{w-346}" y="17" width="186" height="27" rx="4" fill="#991b1b"/>',
                f'<text x="{w-253}" y="35.5" text-anchor="middle" font-size="13.5" font-weight="800" fill="#ffffff">3-STAGE TRUE-SCALE</text>',
                f'<rect x="{w-152}" y="17" width="130" height="27" rx="4" fill="#15803d"/>',
                f'<text x="{w-87}" y="35.5" text-anchor="middle" font-size="13.5" font-weight="800" fill="#ffffff">UNCLASSIFIED</text>',
            ]
        )

    ob_y = 6.0 if catalog_embed else 66.0
    ob_h = 26.0 if catalog_embed else 24.0
    parts.extend(
        [
            f'<rect x="14" y="{ob_y:.1f}" width="{w-28}" height="{ob_h:.1f}" rx="4" fill="#fef2f2" stroke="#fecaca" stroke-width="1.1"/>',
            f'<text x="26" y="{ob_y+18:.1f}" font-size="13.5" font-weight="800" fill="#b91c1c">&lt;-- FORWARD / ADVANCE (CONTACT)</text>',
            f'<text x="{w*0.5+18:.1f}" y="{ob_y+18:.1f}" text-anchor="middle" font-size="13.5" font-weight="700" fill="#334155">RECON BASELINE: 1x DTG Recon Co (~2-3 BRM-3K) + 1x BTG Recon Co (~2 BRM-3K) + BN Recon Plts (Credo-M1)</text>',
            f'<text x="{w-26}" y="{ob_y+18:.1f}" text-anchor="end" font-size="13.5" font-weight="800" fill="#475569">REAR / 2ND ECHELON --&gt;</text>',
        ]
    )

    # =========================================================================
    # STAGE 1: DOCTRINAL MARCH COLUMN (MOVEMENT)
    # =========================================================================
    # In catalog_embed=True (Sprint v16 Front Card), bottom WHY prose band moves to Back Card P04,
    # reclaiming ~176 px vertically so Stages 1, 2, and 3 breathe with spacious icons & tethers!
    s1_y, s1_h = (40.0, 314.0) if catalog_embed else (94.0, 252.0)
    s1_x0, s1_x1 = 44.0, 1616.0
    s1_km_min, s1_km_max = -20.0, 40.0

    def s1_x(km: float) -> float:
        return s1_x0 + ((km - s1_km_min) / (s1_km_max - s1_km_min)) * (s1_x1 - s1_x0)

    parts.append(f'<rect x="14" y="{s1_y:.1f}" width="{w-28}" height="{s1_h:.1f}" rx="6" fill="#ffffff" stroke="#94a3b8" stroke-width="1.5"/>')
    parts.append(f'<path d="M 20,{s1_y:.1f} H {w-20} Q {w-14},{s1_y:.1f} {w-14},{s1_y+6:.1f} V {s1_y+27:.1f} H 14 V {s1_y+6:.1f} Q 14,{s1_y:.1f} 20,{s1_y:.1f} Z" fill="#991b1b"/>')
    parts.append(
        f'<text x="26" y="{s1_y+19:.1f}" font-size="14.5" font-weight="800" fill="#ffffff">STAGE 1 // DOCTRINAL MARCH COLUMN (MOVEMENT) — SINGLE-ROUTE COLUMN WITH SANDWICHED ENABLER CORE</text>'
    )
    parts.append(
        f'<text x="{w-26}" y="{s1_y+19:.1f}" text-anchor="end" font-family="{_MONO_STACK}" font-size="13.5" font-weight="700" fill="#fee2e2">SCALE: -20 FWD TO +40 KM (0 = FSE)</text>'
    )

    axis_y = s1_y + (166.0 if catalog_embed else 128.0)
    for km in range(-20, 41, 5):
        gx = s1_x(float(km))
        is_zero = km == 0
        parts.append(
            f'<line x1="{gx:.1f}" y1="{s1_y+28:.1f}" x2="{gx:.1f}" y2="{s1_y+s1_h-22:.1f}" '
            f'stroke="{"#b91c1c" if is_zero else "#e2e8f0"}" stroke-width="{"1.8" if is_zero else "1.0"}" stroke-dasharray="4 4"/>'
        )
        lbl = "0 (FSE)" if is_zero else f"{km:+d} km"
        parts.append(
            f'<text x="{gx:.1f}" y="{s1_y+s1_h-6:.1f}" text-anchor="middle" font-family="{_MONO_STACK}" '
            f'font-size="13.5" font-weight="{"800" if is_zero else "600"}" fill="{"#b91c1c" if is_zero else "#64748b"}">{lbl}</text>'
        )

    # Movement Spine
    parts.append(f'<rect x="{s1_x(-19.5):.1f}" y="{axis_y-6:.1f}" width="{s1_x(39.8)-s1_x(-19.5):.1f}" height="12" rx="6" fill="#f1f5f9" stroke="#cbd5e1" stroke-width="1"/>')
    parts.append(
        f'<line x1="{s1_x(-18.6):.1f}" y1="{axis_y:.1f}" x2="{s1_x(-19.8):.1f}" y2="{axis_y:.1f}" stroke="#b91c1c" stroke-width="3.2" marker-end="url(#{a_red})"/>'
    )

    s1_blocks = [
        ("dtg_recon", -18.5, -16.2, "#b45309", "#fef3c7", "DTG"),
        ("btg_recon", -9.5, -7.2, "#d97706", "#fef3c7", "BTG"),
        ("bn_recon", -3.0, -1.2, "#c2410c", "#ffedd5", "BN"),
        ("fse_adv_guard", 0.0, 3.8, "#dc2626", "#fee2e2", "FSE 211"),
        ("head_main_body", 6.5, 10.5, "#991b1b", "#fecaca", "FWD+212"),
        ("enabler_core", 10.7, 16.5, "#6d28d9", "#ede9fe", "ENABLER CORE"),
        ("trail_bn_car", 16.8, 21.8, "#b91c1c", "#fee2e2", "213+CAR+CSS"),
        ("inter_btg_gap", 21.8, 33.8, "#64748b", f"url(#{p_gap})", "10-15 km INTER-BTG GAP"),
        ("second_echelon_24tk", 33.8, 39.2, "#7f1d1d", "#fecaca", "24th TK BTG"),
    ]
    block_mid_x: dict[str, float] = {}
    for bid, ks, ke, col, fill, short in s1_blocks:
        bx1, bx2 = s1_x(ks), s1_x(ke)
        bw = bx2 - bx1
        block_mid_x[bid] = 0.5 * (bx1 + bx2)
        bh = (30.0 if catalog_embed else 26.0) if bid != "enabler_core" else (34.0 if catalog_embed else 30.0)
        sw = "2.4" if bid == "enabler_core" else ("1.6" if bid != "inter_btg_gap" else "1.4")
        dash = ' stroke-dasharray="5 3"' if bid == "inter_btg_gap" else ""
        parts.append(
            f'<rect x="{bx1:.1f}" y="{axis_y - bh*0.5:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="4" '
            f'fill="{fill}" stroke="{col}" stroke-width="{sw}"{dash}/>'
        )
        if bid == "inter_btg_gap":
            parts.append(
                f'<line x1="{bx1+8:.1f}" y1="{axis_y:.1f}" x2="{bx2-8:.1f}" y2="{axis_y:.1f}" '
                f'stroke="#475569" stroke-width="1.9" marker-start="url(#{a_sl})" marker-end="url(#{a_sl})"/>'
            )
            parts.append(
                f'<rect x="{block_mid_x[bid]-112:.1f}" y="{axis_y-11:.1f}" width="224" height="22" rx="4" fill="#ffffff" stroke="#64748b" stroke-width="1.3"/>'
            )
            parts.append(
                f'<text x="{block_mid_x[bid]:.1f}" y="{axis_y+4.8:.1f}" text-anchor="middle" font-size="13.5" font-weight="800" fill="#334155">{short}</text>'
            )
        elif bw >= 92.0:
            parts.append(
                f'<text x="{block_mid_x[bid]:.1f}" y="{axis_y+4.8:.1f}" text-anchor="middle" font-size="13.5" font-weight="800" fill="{col}">{short}</text>'
            )

    # Upper track callout cards — supports 1 or 2 side-by-side official MIL-STD-2525D icons!
    upper_cards = [
        ("dtg_recon", 22.0, 300.0, "1x DTG Recon Co", "~2-3 BRM-3K", "15-20k fwd (NTC 10-18k)", ("ARMOR_RECON_CO",), "#b91c1c"),
        ("bn_recon", 312.0, 562.0, "BN Recon Plts", "Credo-M1 GSR", "1-3 km fwd (high crags)", ("RADAR_GSR_SQD",), "#b91c1c"),
        ("head_main_body", 574.0, 916.0, "Head of Main Body", "BDE Fwd CP [R-149BMR]", "+ Lead Mech BN (212th)", ("BDE_HQ_FWD", "MECH_APC_BN"), "#991b1b"),
        ("trail_bn_car", 928.0, 1286.0, "Trail BN + CAR + CSS", "213th Mech + 214th Tank", "+ Sustainment (rear guard)", ("MECH_APC_BN", "ARMOR_BN"), "#b91c1c"),
        ("second_echelon_24tk", 1298.0, 1638.0, "2nd-Echelon 24th Tank BTG", "T-90M / BMP-3M Heavy BTG", "Follow-on behind 10-15k gap", ("ARMOR_BDE",), "#7f1d1d"),
    ]
    uc_ch = 80.0 if catalog_embed else 70.0
    uc_y = s1_y + (38.0 if catalog_embed else 32.0)
    for bid, x1, x2, l1, l2, l3, sym_keys, col in upper_cards:
        cw = x2 - x1
        cy = uc_y
        ch = uc_ch
        tx = block_mid_x[bid]
        anchor_x = max(x1 + 26.0, min(x2 - 26.0, tx))
        parts.append(
            f'<path d="M {anchor_x:.1f},{cy+ch:.1f} L {anchor_x:.1f},{axis_y-22:.1f} L {tx:.1f},{axis_y-16:.1f}" '
            f'fill="none" stroke="{col}" stroke-width="1.8"/>'
        )
        parts.append(f'<circle cx="{tx:.1f}" cy="{axis_y-15:.1f}" r="3.4" fill="{col}"/>')
        parts.append(f'<rect x="{x1:.1f}" y="{cy:.1f}" width="{cw:.1f}" height="{ch:.1f}" rx="5" fill="#ffffff" stroke="{col}" stroke-width="1.5"/>')
        if len(sym_keys) == 1:
            sk = sym_keys[0]
            is_hq = get_symbol_spec(sk)["is_hq"]
            sz_s1 = (23.0 if is_hq else 31.0) if catalog_embed else (20.5 if is_hq else 28.0)
            sym_y = cy + ((32.5 if is_hq else 46.0) if catalog_embed else (29.0 if is_hq else 40.5))
            parts.append(render_2525d_symbol(sk, x1 + (33.0 if catalog_embed else 30.0), sym_y, size_px=sz_s1, unique_prefix=f"{slug}_{bid}"))
            text_x = x1 + (64.0 if catalog_embed else 58.0)
        else:
            cur_edge = x1 + 9.0
            for idx_k, sk in enumerate(sym_keys):
                is_hq = get_symbol_spec(sk)["is_hq"]
                sz_k = (22.5 if is_hq else 28.5) if catalog_embed else (20.5 if is_hq else 26.0)
                met_k = get_symbol_metrics(sk, size_px=sz_k)
                sym_cx = cur_edge + abs(met_k["dx0"])
                sym_y = cy + ((32.5 if is_hq else 46.0) if catalog_embed else (29.0 if is_hq else 40.5))
                parts.append(render_2525d_symbol(sk, sym_cx, sym_y, size_px=sz_k, unique_prefix=f"{slug}_{bid}_{idx_k}"))
                cur_edge = sym_cx + met_k["dx1"] + 5.0
            text_x = cur_edge + 5.0
        dy1, dy2, dy3 = (23.5, 46.0, 68.0) if catalog_embed else (20.5, 40.0, 59.5)
        parts.append(f'<text x="{text_x:.1f}" y="{cy+dy1:.1f}" font-size="{14.2 if catalog_embed else 13.8:.1f}" font-weight="800" fill="#0f172a">{escape(l1)}</text>')
        parts.append(f'<text x="{text_x:.1f}" y="{cy+dy2:.1f}" font-size="{13.8 if catalog_embed else 13.5:.1f}" font-weight="700" fill="{col}">{escape(l2)}</text>')
        parts.append(f'<text x="{text_x:.1f}" y="{cy+dy3:.1f}" font-size="13.5" fill="#475569">{escape(l3)}</text>')

    # Lower track callout cards
    lower_cards = [
        ("btg_recon", 112.0, 388.0, "1x BTG Recon Co", "~2 BRM-3K | 5-10 km fwd", "Screens ahead of FSE", "ARMOR_RECON_CO", "#b91c1c"),
        ("fse_adv_guard", 402.0, 758.0, "Advance Guard / FSE (3-10 km)", "211th+Engr+SA-19+2S19 Bty", "Fixes contact & clears passes", "MECH_APC_BN", "#dc2626"),
    ]
    lc_y = axis_y + (34.0 if catalog_embed else 26.0)
    lc_ch = 80.0 if catalog_embed else 70.0
    for bid, x1, x2, l1, l2, l3, sym_key, col in lower_cards:
        cw = x2 - x1
        cy = lc_y
        ch = lc_ch
        tx = block_mid_x[bid]
        anchor_x = max(x1 + 26.0, min(x2 - 26.0, tx))
        parts.append(
            f'<path d="M {anchor_x:.1f},{cy:.1f} L {anchor_x:.1f},{axis_y+21:.1f} L {tx:.1f},{axis_y+16:.1f}" '
            f'fill="none" stroke="{col}" stroke-width="1.8"/>'
        )
        parts.append(f'<circle cx="{tx:.1f}" cy="{axis_y+15:.1f}" r="3.4" fill="{col}"/>')
        parts.append(f'<rect x="{x1:.1f}" y="{cy:.1f}" width="{cw:.1f}" height="{ch:.1f}" rx="5" fill="#ffffff" stroke="{col}" stroke-width="1.5"/>')
        parts.append(render_2525d_symbol(sym_key, x1 + (33.0 if catalog_embed else 30.0), cy + (46.0 if catalog_embed else 40.5), size_px=31.0 if catalog_embed else 28.0, unique_prefix=f"{slug}_{bid}"))
        lx_txt = x1 + (64.0 if catalog_embed else 58.0)
        dy1, dy2, dy3 = (23.5, 46.0, 68.0) if catalog_embed else (20.5, 40.0, 59.5)
        parts.append(f'<text x="{lx_txt:.1f}" y="{cy+dy1:.1f}" font-size="{14.2 if catalog_embed else 13.8:.1f}" font-weight="800" fill="#0f172a">{escape(l1)}</text>')
        parts.append(f'<text x="{lx_txt:.1f}" y="{cy+dy2:.1f}" font-size="{13.8 if catalog_embed else 13.5:.1f}" font-weight="700" fill="{col}">{escape(l2)}</text>')
        parts.append(f'<text x="{lx_txt:.1f}" y="{cy+dy3:.1f}" font-size="13.5" fill="#475569">{escape(l3)}</text>')

    # Expanded SANDWICHED ENABLER CORE callout box (x=772..1388, w=616px)
    ec_x1, ec_x2 = 772.0, 1388.0
    ec_y = axis_y + (31.0 if catalog_embed else 23.0)
    ec_h = 84.0 if catalog_embed else 74.0
    core_bx1, core_bx2 = s1_x(10.7), s1_x(16.5)
    parts.append(
        f'<polygon points="{core_bx1:.1f},{axis_y+17:.1f} {core_bx2:.1f},{axis_y+17:.1f} {ec_x2-18:.1f},{ec_y:.1f} {ec_x1+18:.1f},{ec_y:.1f}" '
        f'fill="#ede9fe" opacity="0.72" stroke="#7c3aed" stroke-width="1.1" stroke-dasharray="4 3"/>'
    )
    parts.append(f'<rect x="{ec_x1:.1f}" y="{ec_y:.1f}" width="{ec_x2-ec_x1:.1f}" height="{ec_h:.1f}" rx="6" fill="#ffffff" stroke="#6d28d9" stroke-width="2.1"/>')
    parts.append(f'<path d="M {ec_x1+6:.1f},{ec_y:.1f} H {ec_x2-6:.1f} Q {ec_x2:.1f},{ec_y:.1f} {ec_x2:.1f},{ec_y+6:.1f} V {ec_y+24:.1f} H {ec_x1:.1f} V {ec_y+6:.1f} Q {ec_x1:.1f},{ec_y:.1f} {ec_x1+6:.1f},{ec_y:.1f} Z" fill="#6d28d9"/>')
    parts.append(
        f'<text x="{(ec_x1+ec_x2)*0.5:.1f}" y="{ec_y+17.0:.1f}" text-anchor="middle" font-size="13.6" font-weight="800" fill="#ffffff">SANDWICHED ENABLER CORE (SHIELDED BETWEEN LEAD 212th &amp; TRAIL 213th)</text>'
    )
    core_pills = [
        ("21st FA (2S19/2A65)", "#9a3412"),
        ("Zoopark-1M CBR", "#0369a1"),
        ("SA-17 / Snow Drift TAR", "#0284c7"),
        ("Dog Ear AD C2", "#0e7490"),
        ("Leer-3 / Orlan-10 GCS", "#7c3aed"),
        ("BDE Main TOC / IFC", "#1e293b"),
    ]
    pill_w = 194.0
    pill_h = 23.0 if catalog_embed else 20.0
    pill_step = 26.5 if catalog_embed else 22.5
    for idx, (pname, pcol) in enumerate(core_pills):
        col_i = idx % 3
        row_i = idx // 3
        px_i = ec_x1 + 10.0 + col_i * (pill_w + 7.0)
        py_i = ec_y + (29.5 if catalog_embed else 27.0) + row_i * pill_step
        parts.append(f'<rect x="{px_i:.1f}" y="{py_i:.1f}" width="{pill_w:.1f}" height="{pill_h:.1f}" rx="3" fill="#f8fafc" stroke="{pcol}" stroke-width="1.2"/>')
        parts.append(f'<rect x="{px_i:.1f}" y="{py_i:.1f}" width="4" height="{pill_h:.1f}" rx="1" fill="{pcol}"/>')
        parts.append(f'<text x="{px_i+9:.1f}" y="{py_i+(16.0 if catalog_embed else 14.5):.1f}" font-size="13.5" font-weight="700" fill="#0f172a">{escape(pname)}</text>')

    # Gap rationale mini-card
    gx1, gx2 = 1402.0, 1638.0
    parts.append(f'<rect x="{gx1:.1f}" y="{lc_y:.1f}" width="{gx2-gx1:.1f}" height="{lc_ch:.1f}" rx="5" fill="#f8fafc" stroke="#64748b" stroke-width="1.4" stroke-dasharray="5 3"/>')
    parts.append(f'<text x="{gx1+12:.1f}" y="{lc_y+(24.0 if catalog_embed else 20.0):.1f}" font-size="14.0" font-weight="800" fill="#334155">10-15 km Inter-BTG Gap</text>')
    parts.append(f'<text x="{gx1+12:.1f}" y="{lc_y+(46.0 if catalog_embed else 39.0):.1f}" font-size="13.5" fill="#475569">Prevents dual-BTG mass</text>')
    parts.append(f'<text x="{gx1+12:.1f}" y="{lc_y+(66.0 if catalog_embed else 57.0):.1f}" font-size="13.5" fill="#475569">fires &amp; defile pile-up.</text>')

    # =========================================================================
    # SHARED SCALE FOR STAGE 2 & STAGE 3: 0 km (PL CONTACT) -> 15 km REAR
    # =========================================================================
    t_x0, t_x1 = 56.0, 1618.0
    t_km_min, t_km_max = 0.0, 15.0

    def t_x(km: float) -> float:
        return t_x0 + ((km - t_km_min) / (t_km_max - t_km_min)) * (t_x1 - t_x0)

    card_h_s23 = 52.0 if catalog_embed else 41.0

    def _draw_tactical_card(
        cx: float,
        cy: float,
        title: str,
        sub: str,
        sym_key: str,
        accent_col: str,
        w_box: float = 262.0,
        h_box: float = card_h_s23,
        bg: str = "#ffffff",
        tag: str = "",
    ) -> tuple[float, float]:
        x1 = cx - w_box * 0.5
        y1 = cy - h_box * 0.5
        parts.append(f'<rect x="{x1:.1f}" y="{y1:.1f}" width="{w_box:.1f}" height="{h_box:.1f}" rx="5" fill="{bg}" stroke="{accent_col}" stroke-width="1.5"/>')
        is_hq = get_symbol_spec(sym_key)["is_hq"]
        if h_box >= 50.0:
            # Spacious Sprint v16 Front Card (h_box=52px): larger crisp icons with generous padding
            sz = 15.6 if is_hq else 21.5
            sy_i = (cy - 4.7) if is_hq else (cy + 4.2)
            parts.append(render_2525d_symbol(sym_key, x1 + 26.0, sy_i, size_px=sz, unique_prefix=f"{slug}_{tag}"))
            parts.append(f'<text x="{x1+52:.1f}" y="{y1+21.5:.1f}" font-size="14.2" font-weight="800" fill="#0f172a">{escape(title)}</text>')
            parts.append(f'<text x="{x1+52:.1f}" y="{y1+41.5:.1f}" font-size="13.6" font-weight="600" fill="{accent_col}">{escape(sub)}</text>')
        else:
            # Compact standalone card (h_box=41px)
            sz = 12.4 if is_hq else 17.2
            sy_i = (cy - 3.7) if is_hq else (cy + 3.4)
            parts.append(render_2525d_symbol(sym_key, x1 + 22.0, sy_i, size_px=sz, unique_prefix=f"{slug}_{tag}"))
            parts.append(f'<text x="{x1+43:.1f}" y="{y1+17.0:.1f}" font-size="13.6" font-weight="800" fill="#0f172a">{escape(title)}</text>')
            parts.append(f'<text x="{x1+43:.1f}" y="{y1+34.5:.1f}" font-size="13.5" font-weight="600" fill="{accent_col}">{escape(sub)}</text>')
        return cx, cy

    # =========================================================================
    # STAGE 2: PRE-BATTLE FORMATION (4-6 KM FROM CONTACT)
    # =========================================================================
    s2_y, s2_h = (364.0, 294.0) if catalog_embed else (352.0, 212.0)
    parts.append(f'<rect x="14" y="{s2_y:.1f}" width="{w-28}" height="{s2_h:.1f}" rx="6" fill="#ffffff" stroke="#94a3b8" stroke-width="1.5"/>')
    parts.append(f'<path d="M 20,{s2_y:.1f} H {w-20} Q {w-14},{s2_y:.1f} {w-14},{s2_y+6:.1f} V {s2_y+27:.1f} H 14 V {s2_y+6:.1f} Q 14,{s2_y:.1f} 20,{s2_y:.1f} Z" fill="#b45309"/>')
    parts.append(
        f'<text x="26" y="{s2_y+19:.1f}" font-size="14.5" font-weight="800" fill="#ffffff">STAGE 2 // PRE-BATTLE FORMATION (4-6 KM FROM CONTACT) — 2-3 PARALLEL CO COLUMNS (~3x SHORTER DEPTH)</text>'
    )
    parts.append(
        f'<text x="{w-26}" y="{s2_y+19:.1f}" text-anchor="end" font-family="{_MONO_STACK}" font-size="13.5" font-weight="700" fill="#fef3c7">TRUE-SCALE ZOOM: 0 TO 15 KM</text>'
    )

    parts.append(f'<rect x="{t_x(4.0):.1f}" y="{s2_y+27:.1f}" width="{t_x(6.0)-t_x(4.0):.1f}" height="{s2_h-49:.1f}" fill="#fef3c7" opacity="0.58"/>')
    parts.append(f'<text x="{t_x(5.0):.1f}" y="{s2_y+45:.1f}" text-anchor="middle" font-size="{14.0 if catalog_embed else 13.5:.1f}" font-weight="800" fill="#b45309">4-6 KM SPLIT (~3x SHORTER)</text>')
    parts.append(f'<rect x="{t_x(6.5):.1f}" y="{s2_y+27:.1f}" width="{t_x(14.8)-t_x(6.5):.1f}" height="{s2_h-49:.1f}" fill="#f5f3ff" opacity="0.58"/>')
    parts.append(f'<text x="{t_x(10.65):.1f}" y="{s2_y+45:.1f}" text-anchor="middle" font-size="{14.0 if catalog_embed else 13.5:.1f}" font-weight="800" fill="#6d28d9">ENABLERS PEEL OFF INTO MASKED HIDES (6-12 KM REAR)</text>')

    for km in range(0, 16):
        gx = t_x(float(km))
        if km == 0:
            parts.append(f'<line x1="{gx:.1f}" y1="{s2_y+27:.1f}" x2="{gx:.1f}" y2="{s2_y+s2_h-22:.1f}" stroke="#b91c1c" stroke-width="2.6" stroke-dasharray="7 4"/>')
        else:
            parts.append(f'<line x1="{gx:.1f}" y1="{s2_y+27:.1f}" x2="{gx:.1f}" y2="{s2_y+s2_h-22:.1f}" stroke="#e2e8f0" stroke-width="1" stroke-dasharray="3 4"/>')
        if km in (0, 2, 4, 6, 8, 10, 12, 14, 15):
            anc = "start" if km == 0 else "middle"
            tx_lbl = 22.0 if km == 0 else gx
            parts.append(
                f'<text x="{tx_lbl:.1f}" y="{s2_y+s2_h-6:.1f}" text-anchor="{anc}" font-family="{_MONO_STACK}" '
                f'font-size="13.5" font-weight="{"800" if km==0 else "600"}" fill="{"#b91c1c" if km==0 else "#64748b"}">{"0 (CONTACT)" if km==0 else f"{km} km"}</text>'
            )

    if catalog_embed:
        r2_top, r2_mid, r2_bot = s2_y + 84.0, s2_y + 150.0, s2_y + 216.0
    else:
        r2_top, r2_mid, r2_bot = s2_y + 68.0, s2_y + 114.0, s2_y + 160.0

    # Branching split arrows -> 3 parallel company columns
    split_x = t_x(6.50)
    for ry in (r2_top, r2_mid, r2_bot):
        parts.append(
            f'<path d="M {split_x:.1f},{r2_mid:.1f} C {split_x-28:.1f},{r2_mid:.1f} {t_x(5.78)+20:.1f},{ry:.1f} {t_x(5.76):.1f},{ry:.1f}" '
            f'fill="none" stroke="#dc2626" stroke-width="2.4" marker-end="url(#{a_red})"/>'
        )
    # Peel-off curves -> rear masked hides
    for tgt_x, tgt_y in [(t_x(8.18)-132, r2_top), (t_x(8.18)-132, r2_bot), (t_x(8.18)-132, r2_mid)]:
        parts.append(
            f'<path d="M {t_x(6.60):.1f},{r2_mid:.1f} Q {(t_x(6.60)+tgt_x)*0.5:.1f},{tgt_y:.1f} {tgt_x-4:.1f},{tgt_y:.1f}" '
            f'fill="none" stroke="#7c3aed" stroke-width="1.7" stroke-dasharray="5 3" marker-end="url(#{a_vio})" opacity="0.72"/>'
        )

    # Forward elements (km 1.75)
    _draw_tactical_card(t_x(1.75), r2_top, "BN Recon (Credo-M1)", "1-3k crags + BRM-3K", "RADAR_GSR_SQD", "#b91c1c", w_box=274 if catalog_embed else 264, h_box=card_h_s23, tag="s2_rec")
    _draw_tactical_card(t_x(1.75), r2_mid, "FSE (211th) Fixing", "2-4k opens lat lanes", "MECH_APC_CO", "#b91c1c", w_box=274 if catalog_embed else 264, h_box=card_h_s23, tag="s2_fse")
    _draw_tactical_card(t_x(1.75), r2_bot, "Fwd SA-19 SHORAD", "2-5k mobile umbrella", "ADA_SHORAD_PLT", "#b91c1c", w_box=274 if catalog_embed else 264, h_box=card_h_s23, tag="s2_sa19")

    # 3 Parallel Company Columns (km 4.55)
    _draw_tactical_card(t_x(4.55), r2_top, "Parallel Co Col 1 (N)", "211th / 212th Flank Co", "MECH_APC_CO", "#b91c1c", w_box=256 if catalog_embed else 248, h_box=card_h_s23, bg="#fff1f2", tag="s2_c1")
    _draw_tactical_card(t_x(4.55), r2_mid, "Parallel Co Col 2 (ME)", "212th Main Effort Co", "MECH_APC_CO", "#b91c1c", w_box=256 if catalog_embed else 248, h_box=card_h_s23, bg="#fff1f2", tag="s2_c2")
    _draw_tactical_card(t_x(4.55), r2_bot, "Parallel Co Col 3 (S)", "213th Trail/Flank Co", "MECH_APC_CO", "#b91c1c", w_box=256 if catalog_embed else 248, h_box=card_h_s23, bg="#fff1f2", tag="s2_c3")

    # Tethers between Mid-Rear (8.18) & Deep-Rear (12.82)
    parts.append(f'<line x1="{t_x(8.18):.1f}" y1="{r2_mid:.1f}" x2="{t_x(12.82):.1f}" y2="{r2_mid:.1f}" stroke="#7c3aed" stroke-width="2.2" stroke-dasharray="6 3"/>')
    parts.append(_halo_text(t_x(10.35), r2_mid + 4.5, "1-3 km", fill="#7c3aed", font_size=13.6, font_weight=800, mono=True, halo_w=4.4))

    parts.append(f'<line x1="{t_x(8.18):.1f}" y1="{r2_top:.1f}" x2="{t_x(12.82):.1f}" y2="{r2_mid:.1f}" stroke="#0369a1" stroke-width="2.0" stroke-dasharray="6 3"/>')
    parts.append(_halo_text(t_x(10.35), r2_top + (26.0 if catalog_embed else 18.0), "3-6 km", fill="#0369a1", font_size=13.6, font_weight=800, mono=True, halo_w=4.4))

    # Dog Ear silent cue routed cleanly below Parallel Co Col 3
    cue_lane_y = s2_y + (260.0 if catalog_embed else 187.0)
    bot_drop = card_h_s23 * 0.5
    parts.append(
        f'<path d="M {t_x(8.18):.1f},{r2_bot+bot_drop:.1f} L {t_x(8.18):.1f},{cue_lane_y:.1f} L {t_x(1.75):.1f},{cue_lane_y:.1f} L {t_x(1.75):.1f},{r2_bot+bot_drop+2:.1f}" '
        f'fill="none" stroke="#0e7490" stroke-width="2.1" stroke-dasharray="6 3" marker-end="url(#{a_teal})"/>'
    )
    parts.append(_halo_text(t_x(6.95), cue_lane_y + 4.0, "SILENT CUE", fill="#0e7490", font_size=13.6, font_weight=800, mono=True, halo_w=4.4))

    _draw_tactical_card(t_x(8.18), r2_top, "Zoopark-1M CBR", "3-6k fwd/lat of IFC", "RADAR_CBR_PLT", "#b91c1c", w_box=266 if catalog_embed else 258, h_box=card_h_s23, bg="#f8fafc", tag="s2_zoo")
    _draw_tactical_card(t_x(8.18), r2_mid, "Orlan-10 / Leer-3 GCS", "Peels 1-3k off TOC", "EW_PLT", "#b91c1c", w_box=266 if catalog_embed else 258, h_box=card_h_s23, bg="#f8fafc", tag="s2_gcs")
    _draw_tactical_card(t_x(8.18), r2_bot, "Dog Ear AD C2", "4-10k cues SA-19/18", "RADAR_AD_PLT", "#b91c1c", w_box=266 if catalog_embed else 258, h_box=card_h_s23, bg="#f8fafc", tag="s2_dog")

    _draw_tactical_card(t_x(12.82), r2_top, "21st FA PAAs (Masked)", "7-11k defilade hides", "FA_BN", "#b91c1c", w_box=296 if catalog_embed else 286, h_box=card_h_s23, bg="#fff7ed", tag="s2_fa")
    _draw_tactical_card(t_x(12.82), r2_mid, "BDE Main TOC / IFC", "8-12k masked wadi", "BDE_HQ_MAIN", "#991b1b", w_box=296 if catalog_embed else 286, h_box=card_h_s23, bg="#f8fafc", tag="s2_toc")
    _draw_tactical_card(t_x(12.82), r2_bot, "SA-17 + Snow Drift TAR", "6-12k shields TOC/PAAs", "ADA_SAM_BTY", "#b91c1c", w_box=296 if catalog_embed else 286, h_box=card_h_s23, bg="#f0f9ff", tag="s2_sa17")

    # =========================================================================
    # STAGE 3: BATTLE FORMATION (1-2 KM FROM CONTACT)
    # =========================================================================
    s3_y, s3_h = (668.0, 288.0) if catalog_embed else (570.0, 202.0)
    parts.append(f'<rect x="14" y="{s3_y:.1f}" width="{w-28}" height="{s3_h:.1f}" rx="6" fill="#ffffff" stroke="#94a3b8" stroke-width="1.5"/>')
    parts.append(f'<path d="M 20,{s3_y:.1f} H {w-20} Q {w-14},{s3_y:.1f} {w-14},{s3_y+6:.1f} V {s3_y+27:.1f} H 14 V {s3_y+6:.1f} Q 14,{s3_y:.1f} 20,{s3_y:.1f} Z" fill="#15803d"/>')
    parts.append(
        f'<text x="26" y="{s3_y+19:.1f}" font-size="14.5" font-weight="800" fill="#ffffff">STAGE 3 // BATTLE FORMATION (1-2 KM FROM CONTACT) — ABREAST PLT LINES, DISMOUNTS (450-750 M), FWD SA-19 &amp; CAR</text>'
    )
    parts.append(
        f'<text x="{w-26}" y="{s3_y+19:.1f}" text-anchor="end" font-family="{_MONO_STACK}" font-size="13.5" font-weight="700" fill="#dcfce7">ALIGNED SCALE: 0 TO 15 KM</text>'
    )

    parts.append(f'<rect x="{t_x(0.45):.1f}" y="{s3_y+27:.1f}" width="{t_x(0.75)-t_x(0.45):.1f}" height="{s3_h-49:.1f}" fill="#bbf7d0" opacity="0.72"/>')
    parts.append(f'<rect x="{t_x(1.0):.1f}" y="{s3_y+27:.1f}" width="{t_x(2.2)-t_x(1.0):.1f}" height="{s3_h-49:.1f}" fill="#fee2e2" opacity="0.58"/>')
    parts.append(f'<rect x="{t_x(6.5):.1f}" y="{s3_y+27:.1f}" width="{t_x(14.8)-t_x(6.5):.1f}" height="{s3_h-49:.1f}" fill="#f5f3ff" opacity="0.54"/>')

    parts.append(f'<text x="{t_x(1.5):.1f}" y="{s3_y+45:.1f}" text-anchor="middle" font-size="{14.0 if catalog_embed else 13.5:.1f}" font-weight="800" fill="#15803d">450-750m DISMT | 1-2km PLTS</text>')
    parts.append(f'<text x="{t_x(4.6):.1f}" y="{s3_y+45:.1f}" text-anchor="middle" font-size="{14.0 if catalog_embed else 13.5:.1f}" font-weight="800" fill="#991b1b">FWD SA-19 (2-5km) &amp; FLANK CAR</text>')
    parts.append(f'<text x="{t_x(10.65):.1f}" y="{s3_y+45:.1f}" text-anchor="middle" font-size="{14.0 if catalog_embed else 13.5:.1f}" font-weight="800" fill="#6d28d9">LOCKED MASKED HIDES: C2 / IFC, RADARS, FA &amp; DIV ADA (6-12 KM)</text>')

    for km in range(0, 16):
        gx = t_x(float(km))
        if km == 0:
            parts.append(f'<line x1="{gx:.1f}" y1="{s3_y+27:.1f}" x2="{gx:.1f}" y2="{s3_y+s3_h-22:.1f}" stroke="#b91c1c" stroke-width="2.6" stroke-dasharray="7 4"/>')
        else:
            parts.append(f'<line x1="{gx:.1f}" y1="{s3_y+27:.1f}" x2="{gx:.1f}" y2="{s3_y+s3_h-22:.1f}" stroke="#e2e8f0" stroke-width="1" stroke-dasharray="3 4"/>')
        if km in (0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 14, 15):
            anc = "start" if km == 0 else "middle"
            tx_lbl = 22.0 if km == 0 else gx
            parts.append(
                f'<text x="{tx_lbl:.1f}" y="{s3_y+s3_h-6:.1f}" text-anchor="{anc}" font-family="{_MONO_STACK}" '
                f'font-size="13.5" font-weight="{"800" if km==0 else "600"}" fill="{"#b91c1c" if km==0 else "#64748b"}">{"0 (CONTACT)" if km==0 else f"{km} km"}</text>'
            )

    if catalog_embed:
        r3_top, r3_mid, r3_bot = s3_y + 92.0, s3_y + 158.0, s3_y + 224.0
    else:
        r3_top, r3_mid, r3_bot = s3_y + 72.0, s3_y + 116.0, s3_y + 160.0

    for idx_r, (ry, lbl) in enumerate([(r3_top, "Plt Line (N)"), (r3_mid, "Plt Line (C)"), (r3_bot, "Plt Line (S)")]):
        dx_d = t_x(0.60)
        px_p = t_x(1.62)
        parts.append(f'<line x1="{dx_d-20:.1f}" y1="{ry:.1f}" x2="{t_x(0.08):.1f}" y2="{ry:.1f}" stroke="#b91c1c" stroke-width="2.1" marker-end="url(#{a_red})"/>')
        parts.append(f'<line x1="{px_p-22:.1f}" y1="{ry:.1f}" x2="{dx_d+20:.1f}" y2="{ry:.1f}" stroke="#b91c1c" stroke-width="1.8" stroke-dasharray="3 2"/>')
        parts.append(render_2525d_symbol("INF_PLT", dx_d, ry + 2.5, size_px=31.0 if catalog_embed else 26.0, unique_prefix=f"{slug}_dismt{idx_r}"))
        parts.append(render_2525d_symbol("MECH_INF_PLT", px_p, ry + 2.5, size_px=33.0 if catalog_embed else 28.0, unique_prefix=f"{slug}_plt{idx_r}"))
        parts.append(_halo_text(px_p + (32.0 if catalog_embed else 28.0), ry + 4.5, lbl, fill="#991b1b", font_size=14.0 if catalog_embed else 13.5, font_weight=800, anchor="start", halo_w=4.0))

    # Forward SA-19 ADA arc + Coiled Flank 214th CAR dashed commitment arrow
    parts.append(
        f'<path d="M {t_x(4.4):.1f},{r3_bot-28:.1f} Q {t_x(2.85):.1f},{r3_mid:.1f} {t_x(3.10):.1f},{r3_top-18:.1f}" '
        f'fill="none" stroke="#0284c7" stroke-width="2.2" stroke-dasharray="6 4" opacity="0.65"/>'
    )
    parts.append(
        draw_axis_of_advance(
            [(t_x(3.40), r3_top - 12.0), (t_x(2.90), s3_y + (62.0 if catalog_embed else 53.0)), (t_x(2.38), r3_top - 18.0)],
            kind="RED_CATK",
            label=" ",
            width=13.5 if catalog_embed else 12.0,
        )
    )
    _draw_tactical_card(t_x(4.72), r3_top, "Coiled Flank 214th CAR", "3-6k defilade CATK", "ARMOR_CO", "#991b1b", w_box=278 if catalog_embed else 270, h_box=card_h_s23, bg="#fff1f2", tag="s3_car")
    _draw_tactical_card(t_x(4.72), r3_mid, "BDE Fwd CP (R-149BMR)", "3-5k + Credo flanks", "BDE_HQ_FWD", "#991b1b", w_box=278 if catalog_embed else 270, h_box=card_h_s23, bg="#f8fafc", tag="s3_fwd")
    _draw_tactical_card(t_x(4.72), r3_bot, "Fwd Organic SA-19", "2-5k shields assault", "ADA_SHORAD_PLT", "#b91c1c", w_box=278 if catalog_embed else 270, h_box=card_h_s23, bg="#f0f9ff", tag="s3_sa19")

    # Stage 3 Rear Enablers & proximity tethers
    parts.append(f'<line x1="{t_x(8.18):.1f}" y1="{r3_mid:.1f}" x2="{t_x(12.82):.1f}" y2="{r3_mid:.1f}" stroke="#7c3aed" stroke-width="2.2" stroke-dasharray="6 3"/>')
    parts.append(_halo_text(t_x(10.35), r3_mid + 4.5, "1-3 km", fill="#7c3aed", font_size=13.6, font_weight=800, mono=True, halo_w=4.4))

    parts.append(f'<line x1="{t_x(8.18):.1f}" y1="{r3_top:.1f}" x2="{t_x(12.82):.1f}" y2="{r3_mid:.1f}" stroke="#0369a1" stroke-width="2.0" stroke-dasharray="6 3"/>')
    parts.append(_halo_text(t_x(10.35), r3_top + (26.0 if catalog_embed else 18.0), "3-6 km", fill="#0369a1", font_size=13.6, font_weight=800, mono=True, halo_w=4.4))

    parts.append(f'<line x1="{t_x(8.18)-(133 if catalog_embed else 129):.1f}" y1="{r3_bot:.1f}" x2="{t_x(4.72)+(142 if catalog_embed else 138):.1f}" y2="{r3_bot:.1f}" stroke="#0e7490" stroke-width="2.1" stroke-dasharray="6 3" marker-end="url(#{a_teal})"/>')
    parts.append(_halo_text(t_x(6.48), r3_bot + 4.5, "CUE", fill="#0e7490", font_size=13.6, font_weight=800, mono=True, halo_w=4.4))

    _draw_tactical_card(t_x(8.18), r3_top, "Zoopark-1M CBR", "3-6k fwd/lat of IFC", "RADAR_CBR_PLT", "#b91c1c", w_box=266 if catalog_embed else 258, h_box=card_h_s23, bg="#f8fafc", tag="s3_zoo")
    _draw_tactical_card(t_x(8.18), r3_mid, "Orlan-10 / Leer-3 GCS", "1-3 km off TOC/IFC", "EW_PLT", "#b91c1c", w_box=266 if catalog_embed else 258, h_box=card_h_s23, bg="#f8fafc", tag="s3_gcs")
    _draw_tactical_card(t_x(8.18), r3_bot, "Dog Ear AD C2", "4-10 km silent cue", "RADAR_AD_PLT", "#b91c1c", w_box=266 if catalog_embed else 258, h_box=card_h_s23, bg="#f8fafc", tag="s3_dog")

    _draw_tactical_card(t_x(12.82), r3_top, "21st FA PAAs", "7-12k shoot-and-scoot", "FA_BN", "#b91c1c", w_box=296 if catalog_embed else 286, h_box=card_h_s23, bg="#fff7ed", tag="s3_fa")
    _draw_tactical_card(t_x(12.82), r3_mid, "BDE Main TOC / IFC", "8-12k masked wadi", "BDE_HQ_MAIN", "#991b1b", w_box=296 if catalog_embed else 286, h_box=card_h_s23, bg="#f8fafc", tag="s3_toc")
    _draw_tactical_card(t_x(12.82), r3_bot, "SA-17 + Snow Drift TAR", "6-12k shields TOC/PAAs", "ADA_SAM_BTY", "#b91c1c", w_box=296 if catalog_embed else 286, h_box=card_h_s23, bg="#f0f9ff", tag="s3_sa17")

    if not catalog_embed:
        # =====================================================================
        # STANDALONE ONLY: BOTTOM C2 <-> SENSOR / ADA PROXIMITY & WHY + FOOTER
        # (In Sprint v16 2-sided TOC Cards, this moves to Back Card P04!)
        # =====================================================================
        cy_box, ch_box = 778.0, 164.0
        parts.append(f'<rect x="14" y="{cy_box:.1f}" width="{w-28}" height="{ch_box:.1f}" rx="6" fill="#f8fafc" stroke="#94a3b8" stroke-width="1.5"/>')
        parts.append(f'<path d="M 20,{cy_box:.1f} H {w-20} Q {w-14},{cy_box:.1f} {w-14},{cy_box+6:.1f} V {cy_box+27:.1f} H 14 V {cy_box+6:.1f} Q 14,{cy_box:.1f} 20,{cy_box:.1f} Z" fill="#1e293b"/>')
        parts.append(
            f'<text x="26" y="{cy_box+19:.1f}" font-size="14.4" font-weight="800" fill="#ffffff">C2 &lt;-&gt; SENSOR / ADA PROXIMITY &amp; WHY (DOCTRINAL SPACING &amp; SURVIVABILITY RATIONALE)</text>'
        )
        parts.append(
            f'<text x="{w-26}" y="{cy_box+19:.1f}" text-anchor="end" font-size="13.5" font-weight="700" fill="#cbd5e1">TC 7-100.2 / 11th ACR NTC STANDARDIZED ENABLER DOCTRINE</text>'
        )

        rationale_concise = [
            ("(a)", "Orlan GCS <-> TOC/IFC", "#7c3aed", "Offset 1-3 km: fast targeting relay into IFC while keeping Blue DF/counterfire off Main TOC."),
            ("(b)", "Zoopark-1M <-> IFC", "#0369a1", "Offset 3-6 km fwd/lat: open sky horizon (<=5 deg); counterfire magnet kept away from IFC/PAAs."),
            ("(c)", "SA-17/TAR vs SA-19", "#0284c7", "SA-17 + Snow Drift stay 6-12 km rear shielding TOC/PAAs; SA-19 (2-5 km) & Credo-M1 push fwd."),
            ("(d)", "Dog Ear AD C2 (4-10km)", "#0e7490", "Acquires air tracks at mid-depth and silently cues fwd SA-19 & SA-18/24 so shooters stay dark."),
            ("(e)", "Std Recon Baseline", "#b45309", "1x DTG Co (~2-3 BRM-3K, 15-20k/NTC 10-18k) + 1x BTG Co (~2 BRM-3K, 5-10k) + BN Credo-M1."),
        ]
        n_cards = len(rationale_concise)
        gap = 10.0
        inner_w = (w - 28.0) - 20.0
        card_w = (inner_w - gap * (n_cards - 1)) / n_cards
        card_y = cy_box + 34.0
        card_h = ch_box - 42.0

        for idx, (code, title, icol, why) in enumerate(rationale_concise):
            cx = 24.0 + idx * (card_w + gap)
            parts.append(f'<rect x="{cx:.1f}" y="{card_y:.1f}" width="{card_w:.1f}" height="{card_h:.1f}" rx="5" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.3"/>')
            parts.append(f'<rect x="{cx:.1f}" y="{card_y:.1f}" width="{card_w:.1f}" height="4.5" rx="2" fill="{icol}"/>')
            parts.append(f'<rect x="{cx+9:.1f}" y="{card_y+11:.1f}" width="32" height="21" rx="3" fill="{icol}"/>')
            parts.append(f'<text x="{cx+25:.1f}" y="{card_y+26:.1f}" text-anchor="middle" font-size="13.5" font-weight="800" fill="#ffffff">{escape(code)}</text>')
            parts.append(f'<text x="{cx+47:.1f}" y="{card_y+26.5:.1f}" font-size="13.8" font-weight="800" fill="#0f172a">{escape(title)}</text>')
            body_lines = _wrap_lines_clean(why, width=37, max_lines=4)
            by = card_y + 49.0
            for bl in body_lines:
                parts.append(f'<text x="{cx+10:.1f}" y="{by:.1f}" font-size="13.5" fill="#334155">{escape(bl)}</text>')
                by += 18.2

        parts.append(
            f'<text x="16" y="{h-7}" font-size="13.5" font-weight="700" fill="#475569">PURE L0 DOCTRINAL TEMPLATE — ZERO TERRAIN / ZERO COORDINATES | COMPILES TO ANY AO VIA L1-L4</text>'
        )
        parts.append(
            f'<text x="{w-16}" y="{h-7}" text-anchor="end" font-size="13.5" font-weight="700" fill="#15803d">UNCLASSIFIED // MIL-STD-2525D &amp; FM 1-02.2 ENGINE v16</text>'
        )
    parts.append("</svg>")

    svg = "\n".join(parts)
    if out_path is not None:
        out_p = Path(out_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(svg)
    return svg


def render_all_l0_doctemps(out_dir: str | Path | None = None) -> list[Path]:
    """Generate all 6 standalone L0 DOCTEMP SVGs + headerless catalog embeds in `catalog/`."""
    from ipb_compiler.layer0_doctrine.registry import DoctrineRegistry, compose_ruleset

    if out_dir is None:
        out_dir = Path(__file__).resolve().parents[2] / "out" / "doctemps_svg"
    out_p = Path(out_dir)
    cat_p = out_p / "catalog"
    out_p.mkdir(parents=True, exist_ok=True)
    cat_p.mkdir(parents=True, exist_ok=True)

    registry = DoctrineRegistry()
    showcase = [
        ("SEC_ZONE_COUNTER_RECON", ForceProfileId.MECH_APC, AdaptationPhase.ADAPTED_MBCT),
        ("BTG_AREA_DEFENSE", ForceProfileId.MECH_IFV, AdaptationPhase.ADAPTED_MBCT),
        ("BTG_MANEUVER_DEFENSE", ForceProfileId.MECH_IFV, AdaptationPhase.ADAPTED_MBCT),
        ("BTG_INTEGRATED_ATTACK", ForceProfileId.TANK, AdaptationPhase.ADAPTED_MBCT),
        ("BTG_DISPERSED_ATTACK", ForceProfileId.MTZD, AdaptationPhase.ADAPTED_MBCT),
    ]
    written: list[Path] = []
    for dt_id, bde_id, phase in showcase:
        rs = compose_ruleset(
            registry,
            dt_id,
            bde_id,
            prep_state=PrepState.DELIBERATE,
            combat_eff_pct=100,
            adaptation_phase=phase,
        )
        sp = out_p / f"{dt_id}_{bde_id.value}.svg"
        render_doctemp_svg(rs, sp, catalog_embed=False)
        written.append(sp)
        cp = cat_p / f"{dt_id}_{bde_id.value}.svg"
        render_doctemp_svg(rs, cp, catalog_embed=True)
        written.append(cp)

    oom_path = out_p / "BTG_ORDER_OF_MARCH_MOVEMENT_TO_MANEUVER.svg"
    render_order_of_march_svg(out_path=oom_path, catalog_embed=False)
    written.append(oom_path)
    oom_cat = cat_p / "BTG_ORDER_OF_MARCH_MOVEMENT_TO_MANEUVER.svg"
    render_order_of_march_svg(out_path=oom_cat, catalog_embed=True)
    written.append(oom_cat)
    return written


if __name__ == "__main__":
    paths = render_all_l0_doctemps()
    for p in paths:
        print(f"Wrote {p} ({p.stat().st_size:,} bytes)")
