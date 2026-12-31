"""Auto-Generated MIL-STD-2525D Vector Line-and-Block ORBAT SVG Renderer (DB 2b)."""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

from ipb_compiler.foundation_db.repository import IPBFoundationDB

_FUNC_COLOR = {
    "ACTION": "#dc2626",    # Crimson
    "RESERVE": "#7c3aed",   # Violet
    "ENABLING": "#0369a1",  # Steel Blue
    "C2": "#334155",        # Slate
}

_ECHELON_PIPS = {
    "OSC": "XXXXX",
    "DTG": "XX",
    "BDE": "X",
    "BTG": "X",
    "BLUE_MBCT_BDE": "X",
    "MIBN_AGMR": "||",
    "BLUE_MBCT_BN": "||",
    "BTG_RECON_CO": "|",
    "BLUE_MBCT_CO": "|",
    "DTG_RECON": "||",
    "CO": "|",
    "PLT": "•••",
    "BLUE_MBCT_PLT": "•••",
}

_BRANCH_CODE = {
    "HQ_CMD": "HQ",
    "MECH_APC": "APC",
    "MECH_IFV": "IFV",
    "MOTORIZED": "MOT",
    "ARMOR": "TK",
    "INFANTRY_ISV": "ISV",
    "CAV_RECON": "CAV",
    "RECON": "REC",
    "ARTILLERY": "FA",
    "MRL": "MRL",
    "MORTAR": "MTR",
    "ADA": "AD",
    "ATGM": "AT",
    "ENGINEER": "EN",
    "EW_IW": "EW",
    "UAS": "UAS",
    "CSS": "CSS",
}


def _bda_colors(pct: float | None) -> tuple[str, str]:
    v = 100.0 if pct is None else float(pct)
    if v >= 80.0:
        return "#dcfce7", "#15803d"
    if v >= 60.0:
        return "#fef3c7", "#b45309"
    return "#fee2e2", "#b91c1c"


def _fmt_slant(eq_list: list[dict[str, Any]], max_items: int = 2) -> str:
    if not eq_list:
        return "Org HQ / Support"
    parts: list[str] = []
    for eq in eq_list[:max_items]:
        parts.append(f"{eq['qty_current']}/{eq['qty_authorized']} {eq['short_name']}")
    if len(eq_list) > max_items:
        parts.append(f"+{len(eq_list) - max_items} sys")
    return " | ".join(parts)


def _draw_milstd_symbol(cx: float, cy: float, r: float, echelon_id: str, branch_type: str, stroke_col: str, faction: str) -> str:
    pips = _ECHELON_PIPS.get(echelon_id, "•")
    bcode = _BRANCH_CODE.get(branch_type, "?")
    if faction == "BLUE":
        rw, rh = r * 1.15, r * 0.80
        return (
            f'<rect x="{cx-rw:.1f}" y="{cy-rh:.1f}" width="{2*rw:.1f}" height="{2*rh:.1f}" rx="2" '
            f'fill="#eff6ff" stroke="#1d4ed8" stroke-width="1.9"/>'
            f'<text x="{cx:.1f}" y="{cy-rh-2.5:.1f}" text-anchor="middle" font-size="7.5" font-weight="800" fill="#1d4ed8">{escape(pips)}</text>'
            f'<text x="{cx:.1f}" y="{cy+3.0:.1f}" text-anchor="middle" font-size="7.2" font-weight="800" fill="#0f172a">{escape(bcode)}</text>'
        )
    return (
        f'<polygon points="{cx:.1f},{cy-r:.1f} {cx+r:.1f},{cy:.1f} {cx:.1f},{cy+r:.1f} {cx-r:.1f},{cy:.1f}" '
        f'fill="#fff1f2" stroke="{stroke_col}" stroke-width="1.9"/>'
        f'<text x="{cx:.1f}" y="{cy-r-2.5:.1f}" text-anchor="middle" font-size="7.5" font-weight="800" fill="{stroke_col}">{escape(pips)}</text>'
        f'<text x="{cx:.1f}" y="{cy+3.0:.1f}" text-anchor="middle" font-size="7.4" font-weight="800" fill="#0f172a">{escape(bcode)}</text>'
    )


def _draw_unit_card(
    u: dict[str, Any],
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    is_root: bool = False,
    compact: bool = False,
) -> list[str]:
    fcol = _FUNC_COLOR.get(u["functional_default"], "#334155")
    is_att = u["command_rel"] in ("ATTACHED", "OPCON", "DS")
    dash = ' stroke-dasharray="5 3"' if u["command_rel"] == "ATTACHED" else ""
    bda_val = u.get("computed_slant_pct") if u.get("total_authorized", 0) > 0 else u["current_bda_pct"]
    bda_bg, bda_fg = _bda_colors(bda_val)

    eq_txt = _fmt_slant(u.get("top_equipment", []), max_items=3 if is_root else 2)
    title_max = 48 if is_root else (27 if compact else 29)
    title = u["designation"] if is_root else u["short_label"]
    if len(title) > title_max:
        title = title[: title_max - 2] + ".."
    eq_max = 62 if is_root else (34 if compact else 36)
    if len(eq_txt) > eq_max:
        eq_txt = eq_txt[: eq_max - 2] + ".."

    card_fill = "#ffffff"
    stroke_w = "2.0" if is_root else "1.3"
    badge_txt = f"{int(round(bda_val))}%" if bda_val is not None else "ORG"

    out: list[str] = [
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="5" fill="{card_fill}" stroke="{fcol}" stroke-width="{stroke_w}"{dash}/>',
        f'<rect x="{x:.1f}" y="{y:.1f}" width="6.0" height="{h:.1f}" rx="2" fill="{fcol}"/>',
    ]
    # MIL-STD diamond inside left margin
    dr = 13.0 if is_root else (10.5 if compact else 11.5)
    dcx = x + 24.0
    dcy = y + h * 0.52
    out.append(_draw_milstd_symbol(dcx, dcy, dr, u["echelon_id"], u["branch_type"], fcol, u["faction"]))

    tx = x + 42.0
    if is_root:
        out.append(f'<text x="{tx:.1f}" y="{y+22:.1f}" font-size="13.5" font-weight="800" fill="#0f172a">{escape(title)}</text>')
        out.append(
            f'<text x="{tx:.1f}" y="{y+39:.1f}" font-size="10.0" font-weight="600" fill="#334155">'
            f'{escape(u["functional_default"])} | {escape(u["wff"].replace("_", " "))} | {escape(u["echelon_id"])}</text>'
        )
        out.append(f'<text x="{tx:.1f}" y="{y+56:.1f}" font-size="9.5" font-weight="700" fill="#0f172a">{escape(eq_txt)}</text>')
    else:
        fs_t = "10.0" if compact else "11.0"
        fs_sub = "8.4" if compact else "9.0"
        out.append(f'<text x="{tx:.1f}" y="{y + (16.5 if compact else 19.0):.1f}" font-size="{fs_t}" font-weight="800" fill="#0f172a">{escape(title)}</text>')
        out.append(f'<text x="{tx:.1f}" y="{y + (30.5 if compact else 34.0):.1f}" font-size="{fs_sub}" font-weight="600" fill="#475569">{escape(eq_txt)}</text>')
        if not compact:
            meta = f"{u['functional_default']} • {u['command_rel']}"
            out.append(f'<text x="{tx:.1f}" y="{y + 48.0:.1f}" font-size="8.0" font-weight="700" fill="{fcol}">{escape(meta)}</text>')

    # Top-right BDA % badge + optional [ATT] pill
    bw = 38.0 if compact else 44.0
    bh = 16.0 if compact else 18.0
    bx = x + w - bw - 6.0
    by = y + 5.5
    out.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3" fill="{bda_bg}" stroke="{bda_fg}" stroke-width="0.9"/>')
    out.append(f'<text x="{bx + bw/2:.1f}" y="{by + bh - 4.5:.1f}" text-anchor="middle" font-size="8.5" font-weight="800" fill="{bda_fg}">{escape(badge_txt)}</text>')
    if is_att and not is_root and not compact:
        tag = "ATT" if u["command_rel"] == "ATTACHED" else u["command_rel"]
        ax = bx - 32.0
        out.append(f'<rect x="{ax:.1f}" y="{by:.1f}" width="29" height="{bh:.1f}" rx="3" fill="#fff7ed" stroke="#c2410c" stroke-width="0.8"/>')
        out.append(f'<text x="{ax + 14.5:.1f}" y="{by + bh - 4.5:.1f}" text-anchor="middle" font-size="7.5" font-weight="800" fill="#c2410c">{escape(tag)}</text>')
    return out


def render_orbat_svg(
    db: IPBFoundationDB,
    root_unit_id: str,
    max_depth: int = 2,
    out_path: str | Path | None = None,
) -> str:
    """Render a white-card MIL-STD-2525D Line-and-Block ORBAT SVG directly from DB 2b."""
    rows = db.get_orbat_subtree(root_unit_id, max_depth=max_depth)
    if not rows:
        raise ValueError(f"No ORBAT nodes found for {root_unit_id}")

    root = rows[0]
    children_map: dict[str, list[dict[str, Any]]] = {}
    for r in rows[1:]:
        children_map.setdefault(r["parent_unit_id"], []).append(r)

    d1_nodes = children_map.get(root_unit_id, [])

    # Partition Depth-1 children cleanly into Tier 1 (ACTION / RESERVE) and Tier 2 (ENABLING / C2) if > 6 children
    if len(d1_nodes) > 6:
        tier1 = [n for n in d1_nodes if n["functional_default"] in ("ACTION", "RESERVE")]
        tier2 = [n for n in d1_nodes if n["functional_default"] not in ("ACTION", "RESERVE")]
        if not tier1 or not tier2:
            mid = (len(d1_nodes) + 1) // 2
            tier1, tier2 = d1_nodes[:mid], d1_nodes[mid:]
        tiers = [tier1, tier2]
    else:
        tiers = [d1_nodes] if d1_nodes else []

    max_cols = max((len(t) for t in tiers), default=1)
    col_w = 248.0 if max_cols >= 6 else 264.0
    col_gap = 20.0
    margin_x = 34.0
    total_w = max(1240.0, 2 * margin_x + max_cols * col_w + max(0, max_cols - 1) * col_gap)

    header_h = 68.0
    root_w, root_h = 520.0, 68.0
    root_y = 102.0
    d1_card_h = 56.0
    d2_card_h = 40.0
    d2_gap = 8.0
    d1_to_d2_gap = 16.0
    tier_gap = 46.0

    # Precompute exact Y height of each Tier
    tier_heights: list[float] = []
    for t in tiers:
        max_sub_cnt = max((len(children_map.get(n["unit_id"], [])) for n in t), default=0)
        sub_h = (d1_to_d2_gap + max_sub_cnt * d2_card_h + max(0, max_sub_cnt - 1) * d2_gap) if max_sub_cnt > 0 else 0.0
        tier_heights.append(d1_card_h + sub_h)

    first_tier_y = root_y + root_h + 44.0
    content_bottom = first_tier_y + sum(tier_heights) + max(0, len(tiers) - 1) * tier_gap
    footer_h = 54.0
    total_h = content_bottom + 26.0 + footer_h

    rollup = root.get("top_equipment", [])
    eq_chips = "  |  ".join(f"{e['short_name']}: {e['qty_current']}/{e['qty_authorized']}" for e in rollup[:6])
    overall_slant = root.get("computed_slant_pct") or root["current_bda_pct"]

    is_blue = root["faction"] == "BLUE"
    hdr_accent = "#1d4ed8" if is_blue else "#b91c1c"
    hdr_prefix = "FRIENDLY ORBAT LINE &amp; BLOCK" if is_blue else "ENEMY ORBAT LINE &amp; BLOCK"

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_w:.0f} {total_h:.0f}" '
        f'width="{total_w:.0f}" height="{total_h:.0f}" font-family="Helvetica, Arial, sans-serif">',
        f'<rect x="0" y="0" width="{total_w:.0f}" height="{total_h:.0f}" fill="#ffffff"/>',
        # Light slate header card (never dark heavy block)
        f'<rect x="18" y="14" width="{total_w-36:.0f}" height="{header_h:.0f}" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.4"/>',
        f'<rect x="18" y="14" width="7" height="{header_h:.0f}" rx="2" fill="{hdr_accent}"/>',
        f'<text x="36" y="38" font-size="16" font-weight="800" fill="#0f172a">{hdr_prefix} // {escape(root["designation"].upper())}</text>',
        f'<text x="36" y="58" font-size="11" font-weight="600" fill="#334155">Source: {escape(root["source_ref"])} | Rollup Slant: {overall_slant:.1f}% | Subordinates: {len(rows)-1} | Equipment: {escape(eq_chips)}</text>',
    ]

    # Root card centered
    root_x = (total_w - root_w) / 2.0
    parts.extend(_draw_unit_card(root, root_x, root_y, root_w, root_h, is_root=True))

    # Central spine trunk descending from root
    spine_x = total_w / 2.0
    root_bot_y = root_y + root_h
    if tiers:
        cur_y = first_tier_y
        # Spine runs vertically down left or center cleanly to connect tier buses
        tier_bus_ys: list[float] = []
        for t_idx, t in enumerate(tiers):
            bus_y = cur_y - 20.0
            tier_bus_ys.append(bus_y)
            cur_y += tier_heights[t_idx] + tier_gap

        # If 2 tiers, run trunk slightly off-center (x = 22 px) for Tier 2 so it never crosses Tier 1 cards!
        parts.append(f'<line x1="{spine_x:.1f}" y1="{root_bot_y:.1f}" x2="{spine_x:.1f}" y2="{tier_bus_ys[0]:.1f}" stroke="#475569" stroke-width="2.0"/>')
        if len(tiers) > 1:
            bypass_x = margin_x - 16.0
            parts.append(
                f'<polyline points="{spine_x:.1f},{root_bot_y+10:.1f} {bypass_x:.1f},{root_bot_y+10:.1f} '
                f'{bypass_x:.1f},{tier_bus_ys[1]:.1f} {total_w - margin_x:.1f},{tier_bus_ys[1]:.1f}" '
                f'fill="none" stroke="#64748b" stroke-width="1.8"/>'
            )

        cur_y = first_tier_y
        for t_idx, t in enumerate(tiers):
            tier_w = len(t) * col_w + max(0, len(t) - 1) * col_gap
            start_x = (total_w - tier_w) / 2.0
            bus_y = tier_bus_ys[t_idx]
            tier_title = "TIER 1: ACTION &amp; RESERVE MANEUVER" if (len(tiers) > 1 and t_idx == 0) else (
                "TIER 2: ENABLING FORCES (RECON / FIRES / ADA / ENGR / EW)" if len(tiers) > 1 else "SUBORDINATE FORMATIONS"
            )
            parts.append(
                f'<text x="{start_x:.1f}" y="{bus_y - 6.0:.1f}" font-size="9.5" font-weight="800" fill="#475569">{tier_title}</text>'
            )

            col_centers: list[float] = []
            for c_idx, node in enumerate(t):
                nx = start_x + c_idx * (col_w + col_gap)
                cx = nx + col_w / 2.0
                col_centers.append(cx)
                # Drop connector from bus
                dash = ' stroke-dasharray="5 3"' if node["command_rel"] == "ATTACHED" else ""
                parts.append(f'<line x1="{cx:.1f}" y1="{bus_y:.1f}" x2="{cx:.1f}" y2="{cur_y:.1f}" stroke="#475569" stroke-width="1.6"{dash}/>')
                parts.extend(_draw_unit_card(node, nx, cur_y, col_w, d1_card_h, is_root=False, compact=False))

                # Depth-2 leaves vertical stack
                d2_list = children_map.get(node["unit_id"], [])
                if d2_list:
                    trunk_x = nx + 14.0
                    d1_bot = cur_y + d1_card_h
                    last_mid_y = d1_bot + d1_to_d2_gap + (len(d2_list) - 1) * (d2_card_h + d2_gap) + d2_card_h / 2.0
                    parts.append(f'<line x1="{trunk_x:.1f}" y1="{d1_bot:.1f}" x2="{trunk_x:.1f}" y2="{last_mid_y:.1f}" stroke="#64748b" stroke-width="1.4"/>')
                    sub_x = nx + 24.0
                    sub_w = col_w - 24.0
                    for s_idx, sub in enumerate(d2_list):
                        sy = d1_bot + d1_to_d2_gap + s_idx * (d2_card_h + d2_gap)
                        mid_y = sy + d2_card_h / 2.0
                        sdash = ' stroke-dasharray="4 3"' if sub["command_rel"] == "ATTACHED" else ""
                        parts.append(f'<line x1="{trunk_x:.1f}" y1="{mid_y:.1f}" x2="{sub_x:.1f}" y2="{mid_y:.1f}" stroke="#64748b" stroke-width="1.4"{sdash}/>')
                        parts.extend(_draw_unit_card(sub, sub_x, sy, sub_w, d2_card_h, is_root=False, compact=True))

            # Horizontal bus across columns of this tier
            if len(col_centers) > 1:
                parts.append(
                    f'<line x1="{col_centers[0]:.1f}" y1="{bus_y:.1f}" x2="{col_centers[-1]:.1f}" y2="{bus_y:.1f}" stroke="#475569" stroke-width="1.8"/>'
                )
            cur_y += tier_heights[t_idx] + tier_gap

    # Clean printer-ready bottom legend
    fy = total_h - footer_h + 6.0
    parts.append(f'<rect x="18" y="{fy:.1f}" width="{total_w-36:.0f}" height="34" rx="5" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.1"/>')
    lx = 34.0
    for lbl, col in [("ACTION", "#dc2626"), ("ENABLING", "#0369a1"), ("RESERVE", "#7c3aed"), ("C2", "#334155")]:
        parts.append(f'<rect x="{lx:.1f}" y="{fy+11:.1f}" width="12" height="12" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{lx+17:.1f}" y="{fy+21:.1f}" font-size="9.5" font-weight="700" fill="#1e293b">{lbl}</text>')
        lx += 96.0
    parts.append(f'<text x="{lx+12:.1f}" y="{fy+21:.1f}" font-size="9.5" font-weight="600" fill="#475569">Dashed Border/[ATT] = Attached/OPCON  |  Slant Pills: &gt;=80% Green, 60-79% Amber, &lt;60% Red</text>')
    parts.append(f'<text x="{total_w-32:.0f}" y="{fy+21:.1f}" text-anchor="end" font-size="9.5" font-weight="800" fill="#0f172a">AUTO-GENERATED FROM DB 2b RECURSIVE ROLLUP</text>')
    parts.append("</svg>")

    svg = "\n".join(parts)
    if out_path is not None:
        out_p = Path(out_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(svg)
    return svg


def render_standard_orbat_catalog(out_dir: str | Path | None = None) -> list[Path]:
    root_dir = Path(out_dir) if out_dir else Path(__file__).resolve().parents[2] / "out" / "orbat_svgs"
    targets = [
        ("DIV_2_MECH", 1),
        ("BTG_21_MECH_APC", 2),
        ("BTG_111_MECH_IFV", 2),
        ("BTG_12_MTZD", 2),
        ("BTG_24_TANK", 2),
        ("BDE_81_MBCT", 2),
    ]
    written: list[Path] = []
    with IPBFoundationDB() as db:
        for uid, md in targets:
            out_p = root_dir / f"{uid}.svg"
            render_orbat_svg(db, uid, max_depth=md, out_path=out_p)
            written.append(out_p)
    return written


if __name__ == "__main__":
    paths = render_standard_orbat_catalog()
    for p in paths:
        print(f"Wrote ORBAT SVG: {p}")
