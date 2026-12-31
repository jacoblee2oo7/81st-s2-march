"""Pure Unclipped Vector SVG Renderer for IPB Step-3 CompiledThreatTemp."""

from __future__ import annotations

from html import escape
from pathlib import Path

from ipb_compiler.layer3_threattemp.threattemp_solver import CompiledThreatTemp, ThreatTempElement

_FUNC_COLOR = {
    "ACTION": "#dc2626",
    "RESERVE": "#7c3aed",
    "ENABLING": "#0369a1",
    "C2": "#1e293b",
}

_ECH_PIPS = {
    "OSC": "XXXXX",
    "DTG": "XX",
    "BDE": "X",
    "BTG": "X",
    "MIBN_AGMR": "||",
    "BTG_RECON_CO": "|",
    "DTG_RECON": "||",
    "CO": "|",
    "PLT": "•••",
}

_BRANCH_CODE = {
    "HQ_CMD": "HQ",
    "MECH_APC": "APC",
    "MECH_IFV": "IFV",
    "MOTORIZED": "MOT",
    "ARMOR": "TK",
    "RECON": "REC",
    "ARTILLERY": "FA",
    "MRL": "MRL",
    "MORTAR": "MTR",
    "ADA": "AD",
    "ATGM": "AT",
    "ENGINEER": "EN",
    "EW_IW": "EW",
    "UAS": "UAS",
}

_CONTACT_COLOR = {
    "VISUAL_RECON": ("VIS", "#d97706"),
    "ELECTROMAGNETIC": ("EW", "#7c3aed"),
    "OBSTACLE": ("OBS", "#15803d"),
    "INDIRECT": ("IF", "#b91c1c"),
    "DIRECT": ("DF", "#dc2626"),
    "AIR_ADA": ("ADA", "#0369a1"),
}


def _range_badge(el: ThreatTempElement) -> str:
    if el.branch_type == "RECON" and el.max_df_range_m > 0:
        return f"DF {el.max_df_range_m/1000:.1f}k | Slp {el.limiting_slope_deg:.0f}d"
    if el.branch_type == "EW_IW" and el.max_ew_range_m > 0:
        return f"EW {el.max_ew_range_m/1000:.0f}k | 0% LOS"
    if el.max_if_range_m > 0:
        return f"IF {el.max_if_range_m/1000:.1f}k | Slp {el.limiting_slope_deg:.0f}d"
    if el.max_ada_range_m > 0:
        return f"ADA {el.max_ada_range_m/1000:.0f}k | Slp {el.limiting_slope_deg:.0f}d"
    if el.max_df_range_m > 0:
        return f"DF {el.max_df_range_m/1000:.1f}k | Slp {el.limiting_slope_deg:.0f}d"
    return f"Slp {el.limiting_slope_deg:.0f}d"


def render_threattemp_svg(tt: CompiledThreatTemp, out_path: str | Path | None = None) -> str:
    """Render a white-card 1400x860 IPB Step-3 THREATTEMP SVG with full unclipped spacing."""
    w, h = 1400.0, 860.0
    x0, y0, box_w, box_h = 34.0, 102.0, 840.0, 520.0
    km_min, km_max = -19.5, 11.5

    def km_to_x(km: float) -> float:
        return x0 + ((km - km_min) / (km_max - km_min)) * box_w

    # Initial element pixel coordinates
    el_pos: dict[str, tuple[float, float]] = {}
    for el in tt.elements:
        cx = max(x0 + 68.0, min(x0 + box_w - 68.0, km_to_x(el.x_km_from_feba)))
        cy = y0 + 82.0 + (1.0 - el.lateral_frac) * (box_h - 132.0)
        el_pos[el.unit_id] = (round(cx, 1), round(cy, 1))

    # Exact greedy box-relaxation: zero overlap across 138x82 px bounding box
    min_dx, min_dy = 138.0, 82.0
    y_lo, y_hi = y0 + 78.0, y0 + box_h - 76.0
    x_lo, x_hi = x0 + 72.0, x0 + box_w - 72.0
    eids = [e.unit_id for e in tt.elements]
    for _ in range(90):
        moved = False
        for i in range(len(eids)):
            for j in range(i + 1, len(eids)):
                x1, y1 = el_pos[eids[i]]
                x2, y2 = el_pos[eids[j]]
                dx, dy = x2 - x1, y2 - y1
                ox = min_dx - abs(dx)
                oy = min_dy - abs(dy)
                if ox > 0.0 and oy > 0.0:
                    moved = True
                    # Push along whichever axis separates cleanly with minimal doctrinal drift
                    if oy <= ox * 0.72:
                        step_y = 0.5 * oy + 1.0
                        sgn_y = 1.0 if dy >= 0 else -1.0
                        ny1 = max(y_lo, min(y_hi, y1 - sgn_y * step_y))
                        ny2 = max(y_lo, min(y_hi, y2 + sgn_y * step_y))
                        # If clamped vertically, spill gently into X
                        step_x = 0.0 if abs(ny2 - ny1) >= min_dy - 1.0 else (0.25 * ox + 2.0)
                        sgn_x = 1.0 if dx >= 0 else -1.0
                        nx1 = max(x_lo, min(x_hi, x1 - sgn_x * step_x))
                        nx2 = max(x_lo, min(x_hi, x2 + sgn_x * step_x))
                    else:
                        step_x = 0.5 * ox + 1.0
                        sgn_x = 1.0 if dx >= 0 else -1.0
                        nx1 = max(x_lo, min(x_hi, x1 - sgn_x * step_x))
                        nx2 = max(x_lo, min(x_hi, x2 + sgn_x * step_x))
                        ny1, ny2 = y1, y2
                    el_pos[eids[i]] = (round(nx1, 1), round(ny1, 1))
                    el_pos[eids[j]] = (round(nx2, 1), round(ny2, 1))
        if not moved:
            break

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}" '
        f'width="{w:.0f}" height="{h:.0f}" font-family="Helvetica, Arial, sans-serif">',
        "<defs>",
        '  <marker id="arr-blue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 9 5 L 0 9 z" fill="#1d4ed8"/></marker>',
        '  <marker id="arr-dim" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M 0 1 L 9 5 L 0 9 z" fill="#334155"/></marker>',
        "</defs>",
        f'<rect x="0" y="0" width="{w:.0f}" height="{h:.0f}" fill="#ffffff"/>',
        # Light slate header
        f'<rect x="18" y="14" width="{w-36:.0f}" height="72" rx="6" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.4"/>',
        '<rect x="18" y="14" width="7" height="72" rx="2" fill="#b91c1c"/>',
        f'<text x="36" y="38" font-size="16" font-weight="800" fill="#0f172a">IPB STEP 3 THREAT TEMPLATE (TERRAIN-FREE) // {escape(tt.root_designation.upper())}</text>',
        f'<text x="36" y="57" font-size="11.2" font-weight="700" fill="#b91c1c">{escape(tt.doctemp_name)} | Prep: {tt.prep_state} | Combat Slant: {tt.combat_slant_pct:.1f}% | Enemy Vote: {tt.adaptation_phase}</text>',
        f'<text x="36" y="74" font-size="10.0" font-weight="600" fill="#475569">Unclipped Geometry (DB 1): Depth {tt.effective_depth_km:.1f} km | Frontage {tt.effective_frontage_km:.1f} km | 1st BN-&gt;Obs {tt.bn_to_obstacle_km:.2f} km | Obs-&gt;BTG Rec {tt.obs_to_btg_recon_km:.1f} km | BTG-&gt;DTG Rec {tt.btg_to_dtg_recon_km:.1f} km</text>',
        # Spatial grid frame
        f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{box_w:.1f}" height="{box_h:.1f}" rx="4" fill="#ffffff" stroke="#94a3b8" stroke-width="1.4"/>',
    ]

    # Doctrinal zone bands
    if tt.subtype == "SECURITY_ZONE":
        zones = [("DTG RECON", -19.5, -6.5, "#fefce8", "#a16207"), ("SCREEN (S)", -6.5, -0.5, "#fffbeb", "#d97706"), ("GUARD (G)", -0.5, 3.2, "#fef2f2", "#dc2626"), ("MBZ HANDOVER & FIRES", 3.2, 11.5, "#f5f3ff", "#7c3aed")]
    elif "ATTACK" in tt.subtype:
        zones = [("SECURITY (8505/06)", -19.5, -5.5, "#fefce8", "#a16207"), ("FIXING (8514)", -5.5, 1.8, "#fffbeb", "#d97706"), ("ASSAULT (8501)", 1.8, 5.2, "#fef2f2", "#dc2626"), ("SUPPORT / FIRES / RES", 5.2, 11.5, "#f5f3ff", "#7c3aed")]
    else:
        zones = [("DTG RECON", -19.5, -8.5, "#fefce8", "#a16207"), ("DISRUPTION ZONE", -8.5, -0.5, "#fffbeb", "#d97706"), ("BATTLE ZONE", -0.5, 3.5, "#fef2f2", "#dc2626"), ("SUPPORT ZONE", 3.5, 11.5, "#f5f3ff", "#7c3aed")]

    for zlbl, z1, z2, bg, fg in zones:
        zx1, zx2 = km_to_x(z1), km_to_x(z2)
        parts.append(f'<rect x="{zx1:.1f}" y="{y0:.1f}" width="{zx2-zx1:.1f}" height="{box_h:.1f}" fill="{bg}" opacity="0.72"/>')
        parts.append(f'<text x="{(zx1+zx2)/2:.1f}" y="{y0+16:.1f}" text-anchor="middle" font-size="9.5" font-weight="800" fill="{fg}">{escape(zlbl)}</text>')

    # Vertical 2 km reference grid
    for km in range(-18, 12, 2):
        gx = km_to_x(float(km))
        parts.append(f'<line x1="{gx:.1f}" y1="{y0+22:.1f}" x2="{gx:.1f}" y2="{y0+box_h:.1f}" stroke="#cbd5e1" stroke-width="0.9" stroke-dasharray="4 4"/>')
        parts.append(f'<text x="{gx:.1f}" y="{y0+box_h+14:.1f}" text-anchor="middle" font-size="8.8" font-weight="600" fill="#475569">{km:+d} km</text>')

    # Top dimension brackets showing Ghost Book spacing (DTG<->BTG 10km, BTG<->OBS 5km, OBS<->1st BN 1.5-2km)
    dtg_el = next((e for e in tt.elements if e.doctrinal_slot == "DTG_RECON"), None)
    btg_el = next((e for e in tt.elements if e.doctrinal_slot == "BTG_RECON"), None)
    if dtg_el and btg_el:
        x_d, x_b = km_to_x(dtg_el.x_km_from_feba), km_to_x(btg_el.x_km_from_feba)
        by = y0 + 34.0
        parts.append(f'<line x1="{x_d:.1f}" y1="{by:.1f}" x2="{x_b:.1f}" y2="{by:.1f}" stroke="#334155" stroke-width="1.4" marker-start="url(#arr-dim)" marker-end="url(#arr-dim)"/>')
        parts.append(f'<rect x="{(x_d+x_b)/2 - 58:.1f}" y="{by-9:.1f}" width="116" height="15" rx="3" fill="#ffffff" stroke="#cbd5e1" stroke-width="0.8"/>')
        parts.append(f'<text x="{(x_d+x_b)/2:.1f}" y="{by+2:.1f}" text-anchor="middle" font-size="8.2" font-weight="800" fill="#0f172a">{abs(btg_el.x_km_from_feba - dtg_el.x_km_from_feba):.0f} km (DTG-BTG REC)</text>')
    if btg_el and tt.subtype == "SECURITY_ZONE":
        x_b, x_g = km_to_x(btg_el.x_km_from_feba), km_to_x(0.0)
        by = y0 + 34.0
        parts.append(f'<line x1="{x_b:.1f}" y1="{by:.1f}" x2="{x_g:.1f}" y2="{by:.1f}" stroke="#334155" stroke-width="1.4" marker-start="url(#arr-dim)" marker-end="url(#arr-dim)"/>')
        parts.append(f'<rect x="{(x_b+x_g)/2 - 48:.1f}" y="{by-9:.1f}" width="96" height="15" rx="3" fill="#ffffff" stroke="#cbd5e1" stroke-width="0.8"/>')
        parts.append(f'<text x="{(x_b+x_g)/2:.1f}" y="{by+2:.1f}" text-anchor="middle" font-size="8.0" font-weight="800" fill="#0f172a">{abs(btg_el.x_km_from_feba):.1f} km (SCRN)</text>')
    elif btg_el and tt.bn_to_obstacle_km > 0:
        x_b, x_o = km_to_x(btg_el.x_km_from_feba), km_to_x(-tt.bn_to_obstacle_km)
        by = y0 + 34.0
        span_km = abs(btg_el.x_km_from_feba - (-tt.bn_to_obstacle_km))
        parts.append(f'<line x1="{x_b:.1f}" y1="{by:.1f}" x2="{x_o:.1f}" y2="{by:.1f}" stroke="#334155" stroke-width="1.4" marker-start="url(#arr-dim)" marker-end="url(#arr-dim)"/>')
        parts.append(f'<rect x="{(x_b+x_o)/2 - 46:.1f}" y="{by-9:.1f}" width="92" height="15" rx="3" fill="#ffffff" stroke="#cbd5e1" stroke-width="0.8"/>')
        parts.append(f'<text x="{(x_b+x_o)/2:.1f}" y="{by+2:.1f}" text-anchor="middle" font-size="8.0" font-weight="800" fill="#0f172a">{span_km:.1f} km (OBS)</text>')

    # Obstacle belt zigzag line in Defense / Security templates
    if "DEFENSE" in tt.subtype or tt.subtype == "SECURITY_ZONE":
        ox = km_to_x(-tt.bn_to_obstacle_km if tt.bn_to_obstacle_km > 0 else -1.5)
        zig = " ".join(
            f"{ox + (6.0 if k % 2 == 0 else -6.0):.1f},{y0 + 54.0 + k * 24.0:.1f}"
            for k in range(int((box_h - 86.0) / 24.0))
        )
        parts.append(f'<polyline points="{zig}" fill="none" stroke="#15803d" stroke-width="2.0" opacity="0.85"/>')

    # PL FEBA / CONTACT vertical dashed line
    fx = km_to_x(0.0)
    parts.append(f'<line x1="{fx:.1f}" y1="{y0+20:.1f}" x2="{fx:.1f}" y2="{y0+box_h:.1f}" stroke="#b91c1c" stroke-width="2.0" stroke-dasharray="7 4"/>')
    parts.append(f'<rect x="{fx-62:.1f}" y="{y0+box_h-22:.1f}" width="124" height="17" rx="3" fill="#b91c1c"/>')
    parts.append(f'<text x="{fx:.1f}" y="{y0+box_h-10:.1f}" text-anchor="middle" font-size="8.2" font-weight="800" fill="#ffffff">PL FEBA / CONTACT</text>')

    # PL HANDOVER vertical line
    if tt.pl_handover_km is not None:
        hx = km_to_x(tt.pl_handover_km)
        parts.append(f'<line x1="{hx:.1f}" y1="{y0+20:.1f}" x2="{hx:.1f}" y2="{y0+box_h:.1f}" stroke="#7c3aed" stroke-width="2.0" stroke-dasharray="6 3"/>')
        parts.append(f'<rect x="{hx-58:.1f}" y="{y0+26:.1f}" width="116" height="17" rx="3" fill="#7c3aed"/>')
        parts.append(f'<text x="{hx:.1f}" y="{y0+38:.1f}" text-anchor="middle" font-size="8.5" font-weight="800" fill="#ffffff">PL HANDOVER (+{tt.pl_handover_km:.1f}k)</text>')

    # Blue attack direction arrows (W->E)
    for ay in (y0 + box_h * 0.34, y0 + box_h * 0.72):
        parts.append(f'<line x1="{x0+8:.1f}" y1="{ay:.1f}" x2="{x0+74:.1f}" y2="{ay:.1f}" stroke="#1d4ed8" stroke-width="2.8" marker-end="url(#arr-blue)"/>')
    parts.append(f'<text x="{x0+10:.1f}" y="{y0+box_h*0.34-8:.1f}" font-size="8.8" font-weight="800" fill="#1d4ed8">BLUE AA (W-&gt;E)</text>')

    # Draw ORBAT Tactical Elements (Diamond + White Spec Card)
    for el in tt.elements:
        ex, ey = el_pos[el.unit_id]
        col = _FUNC_COLOR.get(el.functional_role, "#b91c1c")
        d = 12.5
        pips = _ECH_PIPS.get(el.echelon_id, "•")
        bcode = _BRANCH_CODE.get(el.branch_type, "?")
        parts.append(f'<polygon points="{ex:.1f},{ey-d:.1f} {ex+d:.1f},{ey:.1f} {ex:.1f},{ey+d:.1f} {ex-d:.1f},{ey:.1f}" fill="#ffffff" stroke="{col}" stroke-width="2.1"/>')
        parts.append(f'<text x="{ex:.1f}" y="{ey-d-2.5:.1f}" text-anchor="middle" font-size="8.0" font-weight="800" fill="{col}">{escape(pips)}</text>')
        parts.append(f'<text x="{ex:.1f}" y="{ey+3.2:.1f}" text-anchor="middle" font-size="7.6" font-weight="800" fill="#0f172a">{escape(bcode)}</text>')

        cw, ch = 124.0, 34.0
        parts.append(f'<rect x="{ex-cw/2:.1f}" y="{ey+d+3:.1f}" width="{cw:.1f}" height="{ch:.1f}" rx="3" fill="#ffffff" stroke="#cbd5e1" stroke-width="0.9"/>')
        lbl = el.short_label if len(el.short_label) <= 22 else el.short_label[:20] + ".."
        parts.append(f'<text x="{ex:.1f}" y="{ey+d+14:.1f}" text-anchor="middle" font-size="8.0" font-weight="800" fill="#0f172a">{escape(lbl)}</text>')
        parts.append(f'<text x="{ex:.1f}" y="{ey+d+25:.1f}" text-anchor="middle" font-size="7.1" font-weight="700" fill="{col}">{escape(_range_badge(el))}</text>')
        parts.append(f'<text x="{ex:.1f}" y="{ey+d+34:.1f}" text-anchor="middle" font-size="6.8" fill="#475569">{escape(el.equipment_summary[:24])}</text>')

    # Bottom Contact-Layer Timeline Ribbon (aligned with -19.5..+11.5 km axis!)
    ry = 656.0
    rh = 186.0
    parts.append(f'<rect x="{x0:.1f}" y="{ry:.1f}" width="{box_w:.1f}" height="{rh:.1f}" rx="5" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.2"/>')
    parts.append(f'<text x="{x0+12:.1f}" y="{ry+18:.1f}" font-size="10.5" font-weight="800" fill="#0f172a">FORMS OF CONTACT TIMELINE &amp; DECISION SUPPORT BRANCHES (DB 1)</text>')
    for idx, cl in enumerate(tt.contact_layers[:6]):
        c1 = max(km_min + 0.5, float(cl["typical_km_from_feba_min"]))
        c2 = min(km_max - 0.5, float(cl["typical_km_from_feba_max"]))
        cx1, cx2 = km_to_x(c1), km_to_x(max(c1 + 0.6, c2))
        bar_w = max(24.0, cx2 - cx1)
        by = ry + 26.0 + idx * 17.5
        tag, bcol = _CONTACT_COLOR.get(cl["contact_form"], ("FC", "#475569"))
        parts.append(f'<rect x="{cx1:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="13.5" rx="3" fill="{bcol}" opacity="0.90"/>')
        parts.append(f'<text x="{cx1 + bar_w/2:.1f}" y="{by+9.8:.1f}" text-anchor="middle" font-size="7.3" font-weight="800" fill="#ffffff">{tag}</text>')
        lbl_txt = f"{cl['primary_actor']} ({c1:+.1f} to {c2:+.1f} km)"
        if len(lbl_txt) > 42:
            lbl_txt = lbl_txt[:39] + "..."
        lbl_x = cx1 + bar_w + 6.0
        anchor = "start"
        if lbl_x + 210.0 > x0 + box_w - 8.0:
            lbl_x = cx1 - 6.0
            anchor = "end"
        parts.append(f'<text x="{lbl_x:.1f}" y="{by+10.0:.1f}" text-anchor="{anchor}" font-size="8.0" font-weight="700" fill="#0f172a">{escape(lbl_txt)}</text>')

    # DSM Triggers at bottom of timeline card
    dsm_y = ry + 138.0
    for idx, dsm in enumerate(tt.dsm_rules[:2]):
        txt = f"{dsm['dp_label']}: IF {dsm['trigger_condition']} -> {dsm['branch_action']}"
        if len(txt) > 108:
            txt = txt[:105] + "..."
        parts.append(f'<text x="{x0+12:.1f}" y="{dsm_y + idx*17.0:.1f}" font-size="8.7" font-weight="700" fill="#991b1b">{escape(txt)}</text>')

    # Right Panel: (1) Functional Breakout, (2) Top HVTs, (3) 6 WfFs Task & Purpose
    px = 890.0
    pw = w - px - 18.0
    parts.append(f'<rect x="{px:.1f}" y="{y0:.1f}" width="{pw:.1f}" height="740" rx="5" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.3"/>')
    cy = y0 + 20.0
    parts.append(f'<text x="{px+12:.1f}" y="{cy:.1f}" font-size="11.2" font-weight="800" fill="#0f172a">1. ODIN VOA FUNCTIONAL TASK-ORG (71-CO-8501 / 8516)</text>')
    cy += 16.0
    for frole in ("ACTION", "ENABLING", "RESERVE", "C2"):
        fcol = _FUNC_COLOR[frole]
        items_s = ", ".join(tt.functional_breakout.get(frole, [])[:4]) or "None"
        if len(tt.functional_breakout.get(frole, [])) > 4:
            items_s += f" (+{len(tt.functional_breakout[frole])-4})"
        if len(items_s) > 64:
            items_s = items_s[:61] + "..."
        parts.append(f'<text x="{px+14:.1f}" y="{cy:.1f}" font-size="8.6" font-weight="800" fill="{fcol}">{frole}: <tspan font-weight="600" fill="#334155">{escape(items_s)}</tspan></text>')
        cy += 14.5

    cy += 8.0
    parts.append(f'<text x="{px+12:.1f}" y="{cy:.1f}" font-size="11.2" font-weight="800" fill="#0f172a">2. PRIORITIZED HIGH-VALUE TARGETS (TOP 6 HVTs)</text>')
    cy += 16.0
    for idx, hvt in enumerate(tt.hvt_list[:6], 1):
        line = f"HVT {idx} [{hvt.hvt_score:.0f}] {hvt.short_label}: {hvt.hvt_rationale}"
        if len(line) > 76:
            line = line[:73] + "..."
        parts.append(f'<text x="{px+14:.1f}" y="{cy:.1f}" font-size="8.2" font-weight="700" fill="#991b1b">{escape(line)}</text>')
        cy += 13.5

    cy += 10.0
    parts.append(f'<text x="{px+12:.1f}" y="{cy:.1f}" font-size="11.2" font-weight="800" fill="#0f172a">3. TASK &amp; PURPOSE BY WARFIGHTING FUNCTION</text>')
    cy += 17.0
    for witem in tt.wff_matrix:
        parts.append(f'<text x="{px+14:.1f}" y="{cy:.1f}" font-size="8.8" font-weight="800" fill="#0369a1">{escape(witem.wff.replace("_", " "))}</text>')
        cy += 12.0
        t_s = f"T: {witem.task}"
        p_s = f"P: {witem.purpose}"
        a_s = f"MBCT: {witem.mbct_adaptation_note}"
        for ln, col in [(t_s, "#0f172a"), (p_s, "#334155"), (a_s, "#7c3aed")]:
            if len(ln) > 77:
                ln = ln[:74] + "..."
            parts.append(f'<text x="{px+18:.1f}" y="{cy:.1f}" font-size="8.0" fill="{col}">{escape(ln)}</text>')
            cy += 11.5
        cy += 5.0

    # Footer
    parts.append(f'<text x="34" y="{h-10:.1f}" font-size="9.5" font-weight="700" fill="#475569">ATP 2-01.3 STEP 3 THREAT TEMPLATE — DERIVED STRICTLY FROM DB1 + DB2 + ORBAT (PRECEDES STEP 4 SITTEMP)</text>')
    parts.append(f'<text x="{w-20:.1f}" y="{h-10:.1f}" text-anchor="end" font-size="9.5" font-weight="700" fill="#15803d">ZERO UTM COUPLING // READY FOR STEP-4 SITTEMP SOLVER</text>')
    parts.append("</svg>")

    svg = "\n".join(parts)
    if out_path is not None:
        out_p = Path(out_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(svg)
    return svg
