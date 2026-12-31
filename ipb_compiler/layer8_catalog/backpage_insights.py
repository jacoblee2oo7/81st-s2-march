"""Plain-English Operational Formatters & 'So What?' Explainers for All 19 Back Pages.

Translates internal solver/WCP telemetry (`0.53x`, `0.00x`, `INDIRECT_FIRES`,
`OPFOR_EDGE`, `MDF_1ST_ECH`, `s=2.0 km`) into clear Infantry TOC language for
BDE/BN commanders and staff without altering underlying JSON/DB schemas.
"""

from __future__ import annotations

import html
import math
import re
from typing import Any

from ipb_compiler.layer8_catalog.catalog_diagrams import milstd_icon_for_unit


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _pillar_map(wg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(p["pillar"]): p for p in wg.get("rcp", {}).get("pillars", [])}


# ---------------------------------------------------------------------------
# Plain-English Display Formatters (Zero Code Tokens / Zero Sub-1.0 Decimals)
# ---------------------------------------------------------------------------
def human_ratio_label(blue_wcp: float, red_wcp: float, ratio: float) -> str:
    bw, rw, r = float(blue_wcp), float(red_wcp), float(ratio)
    if bw <= 0.0 and rw > 0.0:
        return "OPFOR Only"
    if rw <= 0.0 and bw > 0.0:
        return "Blue Only"
    if r >= 1.15:
        return f"Blue {r:.1f} : 1"
    if r <= 0.85 and bw > 0.0:
        return f"OPFOR {rw / bw:.1f} : 1"
    return f"Even ({r:.1f} : 1)"


def human_force_ratio(blue_wcp: float, red_wcp: float, ratio: float) -> str:
    bw, rw, r = float(blue_wcp), float(red_wcp), float(ratio)
    if r >= 1.15:
        return f"Blue {r:.1f} : 1"
    if r <= 0.85 and bw > 0.0:
        return f"OPFOR {rw / bw:.1f} : 1"
    if r < 1.0 and bw > 0.0:
        return f"Near-Even (OPFOR {rw / bw:.1f} : 1)"
    return f"Even ({r:.1f} : 1)"


def human_pillar_name(pillar: str) -> str:
    return {
        "MANEUVER_DF": "Direct Fire & Maneuver",
        "ANTI_ARMOR": "Anti-Armor (Javelin / AT)",
        "INDIRECT_FIRES": "Artillery & Mortars",
        "ISR_UAS": "Recon & Drones (ISR)",
        "ADA_EW_SHIELD": "Air Defense & Jamming",
    }.get(str(pillar), str(pillar).replace("_", " ").title())


def human_edge_badge(adv: str, blue_wcp: float = 1.0) -> tuple[str, str]:
    a = str(adv)
    if a == "BLUE_EDGE":
        return ("BLUE EDGE", "blue")
    if a == "OPFOR_EDGE":
        if float(blue_wcp) <= 0.0:
            return ("OPFOR ONLY", "red")
        return ("OPFOR EDGE", "red")
    return ("EVEN FIGHT", "")


def human_role_name(slot: str) -> str:
    return {
        "EW_UAS": "EW / Jamming",
        "DS_ARTY": "Direct-Support Arty",
        "CAR": "Tank Reserve (CATK)",
        "DTG_RECON": "Div Deep Recon",
        "BTG_RECON": "BTG Recon Screen",
        "ENGR_OBSTACLE": "Obstacle Engineers",
        "BREACH_ENGR": "Breach Engineers",
        "TOC": "BTG Command Post",
        "ATR_OVERWATCH": "ATGM Overwatch",
        "MBZ_ATR": "Handover ATGM",
        "SHORAD": "Air Defense (ADA)",
        "GUARD": "Security Guard",
        "MDF_1ST_ECH": "1st-Echelon Defense",
        "MDF_DEPTH": "Depth Defense",
        "MBZ_DEF_BN": "Main Battle Zone",
        "FIXING_TK": "Fixing Tank",
        "ASSAULT_TK": "Assault Tank",
        "EXPLOIT_TK": "Exploitation Tank",
    }.get(str(slot), str(slot).replace("_", " ").title())


def human_mobility_class(mcls: str) -> str:
    return {
        "DISMOUNT_FOOT": "Foot Dismount",
        "WHEELED_UNARMORED_ISV": "Unarmored ISV",
        "WHEELED_TRUCK_TOWED": "Towed / Truck",
        "TRACKED_HEAVY": "Heavy Tracked",
        "TRACKED_IFV": "Tracked IFV",
        "WHEELED_APC": "8x8 Wheeled APC",
    }.get(str(mcls), str(mcls).replace("_", " ").title())


def human_dp_label(dp_id: str) -> str:
    return {
        "DP-C1_ADAPT_MBCT": "DP-C1 (Enemy Adapts)",
        "DP-C2_BTG21_HASTY_WARN": "DP-C2 (21st BTG Hasty)",
        "DP-C2B_BTG21_CULMINATE_COMMIT_24TK": "DP-C2B (24th Tank CATK)",
        "DP-C3_24TK_CULMINATE_COMMIT_12MTZD": "DP-C3 (12th MTZD Relief)",
        "DP-C4_BLUE_CULMINATION_WARN": "DP-C4 (Blue Culmination)",
        "DP-C5_HVT_NEUTRALIZED": "DP-C5 (HVT Neutralized)",
    }.get(str(dp_id), str(dp_id).replace("_", " "))


def human_aa_label(aa_id: str) -> str:
    return {
        "AA_BLUE_MBCT_VOD_NTURN": "North Turn (VOD)",
        "AA_BLUE_OPT1_CENTRAL": "Central Axis",
        "AA_BLUE_OPT2_WHALE_HOOK": "Whale Hook",
        "AA_BLUE_OPT1_NORTH_GRANITE": "North Granite",
        "AA_BLUE_OPT2_SOUTH_ALVORD": "South Alvord",
        "AA_RED_CENTRAL_SPOILING": "Central CATK",
        "AA_RED_NORTH_GRANITE_REINF": "North Granite Reinf",
    }.get(str(aa_id), str(aa_id).replace("AA_BLUE_", "").replace("AA_RED_", "").replace("_", " ").title())


# ---------------------------------------------------------------------------
# Visual Micro-Bars (Pure Divs — Zero <text>, >7pt Gate Safe)
# ---------------------------------------------------------------------------
def render_exposure_drop_bar_html(valley_pct: float, ridge_pct: float) -> str:
    """Render compact dual horizontal Valley vs Ridge exposure comparison bars."""
    vp = max(1.0, min(100.0, float(valley_pct)))
    rp = max(1.5, min(100.0, float(ridge_pct)))
    return (
        f'<div class="exp-bars" title="Valley {valley_pct:.1f}% vs Ridge {ridge_pct:.1f}%">'
        f'  <div class="exp-track"><div style="width:{vp:.1f}%;height:100%;background:#dc2626;"></div></div>'
        f'  <div class="exp-track"><div style="width:{rp:.1f}%;height:100%;background:#16a34a;"></div></div>'
        f'</div>'
    )


def render_tug_bar_html(blue_wcp: float, red_wcp: float) -> str:
    """Render inline proportional Blue vs OPFOR Warfighting Power bar with 50% centerline."""
    bw = max(0.0, float(blue_wcp))
    rw = max(0.0, float(red_wcp))
    tot = bw + rw
    bp = (100.0 * bw / tot) if tot > 0.0 else 50.0
    rp = 100.0 - bp
    return (
        f'<span class="tug-wrap">'
        f'<span>{bw:.0f} : {rw:.0f}</span>'
        f'<span class="tug-bar">'
        f'<span style="width:{bp:.1f}%;height:100%;background:#2563eb;"></span>'
        f'<span style="width:{rp:.1f}%;height:100%;background:#dc2626;"></span>'
        f'<span class="tug-mid"></span>'
        f'</span>'
        f'</span>'
    )


def render_slant_bar_html(
    pct: float,
    max_val: float = 100.0,
    *,
    suffix: str | None = None,
    decimals: int = 0,
) -> str:
    """Render compact color-coded slant/payoff progress bar beside numeric percentages."""
    v = max(0.0, min(max_val, float(pct)))
    w = 100.0 * v / max(max_val, 1.0)
    col = "#16a34a" if w >= 80.0 else ("#d97706" if w >= 60.0 else "#dc2626")
    sfx = ("%" if max_val == 100.0 else "") if suffix is None else suffix
    return (
        f'<span class="slant-wrap">'
        f'<strong>{float(pct):.{decimals}f}{_esc(sfx)}</strong>'
        f'<span class="slant-bar"><span style="display:block;width:{w:.1f}%;height:100%;background:{col};"></span></span>'
        f'</span>'
    )


def _kc_row_html(step_cls: str, step_lbl: str, target_lbl: str, target_hint: str, effect: str) -> str:
    ico = milstd_icon_for_unit(target_hint, faction="OPFOR", width_px=13, height_px=11, block=False)
    return (
        f"<tr>"
        f"<td><span class='kc-step {step_cls}'>{_esc(step_lbl)}</span></td>"
        f"<td>{ico}<strong>{_esc(target_lbl)}</strong></td>"
        f"<td>{_esc(effect)}</td>"
        f"</tr>"
    )


def human_tai_text(txt: str) -> str:
    return (
        str(txt)
        .replace("TAI_1", "TAI 1")
        .replace("TAI_2", "TAI 2")
        .replace("TAI_3", "TAI 3")
        .replace("TAI_4", "TAI 4")
    )


# ---------------------------------------------------------------------------
# P02: Friendly ORBAT (Bottom Left) + How to Read Catalog Metrics (Right)
# ---------------------------------------------------------------------------
def render_p02_mbct_so_what_html() -> str:
    return """
    <div class="sowhat-box blue" style="margin-top:0.8mm;">
      <div class="sowhat-hdr">81st MBCT (ISV) // HOW WE FIGHT &amp; WIN AT NTC &mdash; THE "SO WHAT?"</div>
      <div class="sowhat-grid-2">
        <div class="sowhat-item">
          <strong>1. Stay Off the Valley Roads (&gt;18&deg; Ridges):</strong> 210 M1301 ISVs have zero armor and 1.2k guns &mdash; they get chewed up on 30mm highway keyholes, so route dismounts over steep &gt;18&deg; escarpments BTRs/tanks cannot climb.
        </div>
        <div class="sowhat-item">
          <strong>2. Own the High-Ground Armor Fight (4.0 km Javelin):</strong> 48 Javelin/TOW teams + 120mm mortars hold up to an <strong>8-to-1 anti-armor edge</strong> whenever scouts dismount cleanly out of enemy sight.
        </div>
        <div class="sowhat-item">
          <strong>3. Artillery Shoot-and-Scoot (+5.3 km vs Dwell):</strong> 18 M777A2s (30 km) out-range all 152mm guns, yet take <strong>90s longer to pack up</strong> than tracked 2S19s &mdash; fire quick 2-rd hip-shoots &amp; kill enemy radar first.
        </div>
        <div class="sowhat-item">
          <strong>4. Zero Organic Air Defense or Jammers:</strong> Because an ISV BDE brings no organic ADA or EW, hide CPs behind ridge masks, keep radios quiet, and kill <strong>enemy EW/drones (#1 HVT)</strong> before crossing LD.
        </div>
      </div>
    </div>
    """


def _compact_disjoint_opfor(raw: str) -> str:
    """Compact disjoint OPFOR BN/enabler assignment cleanly while preserving every Red unit & (CAR)."""
    s = str(raw or "").strip()
    for src, dst in (
        ("214th Tank BN (CAR)", "214th Tank (CAR)"),
        ("124th Tank BN (CAR)", "124th Tank (CAR)"),
        ("125th FA BN (Towed 2A65)", "125th FA (2A65)"),
        ("2nd REC BN (DTG)", "2nd REC"),
        ("1st REC BN (DTG)", "1st REC"),
        ("21st AT BN (ATR)", "21st AT"),
        ("213th APC BN (Depth Reserve)", "213th APC (Depth)"),
        ("241st Tank BN (Lead T-90A Wave)", "241st Tank BN"),
        ("242nd Tank BN (North Follow-On Wave)", "242nd Tank BN"),
        ("243rd Tank BN (Southern Flank Wave)", "243rd Tank BN"),
        ("121st MTZD BN (East Granite Guard)", "121st MTZD BN"),
        ("122nd MTZD BN (West Hasty Flank)", "122nd MTZD BN"),
    ):
        s = s.replace(src, dst)
    if s.count("+") >= 1:
        for src, dst in (
            (" APC BN", " APC"),
            (" MTZD BN", " MTZD"),
            (" Mech BN", " Mech"),
            (" Tank BN", " Tank"),
            (" FA BN", " FA"),
            (" AD BN", " AD"),
            (" AT BN", " AT"),
            (" Engr Co", " Engr"),
            (" Recon Co", " Rec"),
        ):
            s = s.replace(src, dst)
    return re.sub(r"\s+", " ", s).strip()


def _short_opfor_bn_label(raw: str) -> str:
    """Compact OPFOR battalion label cleanly while preserving paired attachments."""
    return _compact_disjoint_opfor(raw)


def _human_bn_rcp_pair(r0: float, r1: float) -> str:
    """Render concise plain-English BN-vs-OPFOR-BN ratio delta consistently in Blue:Red direction."""
    v0, v1 = float(r0), float(r1)
    if abs(v0 - v1) < 0.01:
        return f"{v0:.2f}:1"
    return f"{v0:.2f}&rarr;{v1:.2f}:1"


def _short_corridor_label(raw: str, max_len: int = 34) -> str:
    s = re.sub(r"\s*\([^)]*\)", "", str(raw or "")).strip()
    if "/" in s:
        s = s.split("/")[0].strip()
    for src, dst in (
        ("East Shoulder Bypass", "East"),
        ("West Granite Ridge", "West Granite"),
        ("Firing Positions", "Firing Pos"),
        ("Southern Wadi Envelopment", "South Wadi"),
    ):
        s = s.replace(src, dst)
    if len(s) > max_len:
        s = s[:max_len].rsplit(" ", 1)[0].rstrip(" -/&,")
    return _esc(s).replace("&gt;18 deg", "&gt;18&deg;")


def render_p05_btg_daily_panel_html(c3: dict[str, Any]) -> str:
    """Render Top-Echelon Brigade vs OPFOR BTG Day-by-Day Table + CMBS EW/C2 Arc for Sheet 3 Front (P05)."""
    sched = c3.get("multi_echelon_campaign_schedule") or {}
    days = sched.get("days") or []
    trs: list[str] = []
    for d in days:
        day_c = str(d.get("day_code", ""))
        hwin = str(d.get("hour_window", ""))
        red_btg = str(d.get("red_btg_label", ""))
        b0, b1 = float(d.get("blue_start_slant_pct", 100.0)), float(d.get("blue_end_slant_pct", 100.0))
        r0, r1 = float(d.get("red_start_slant_pct", 100.0)), float(d.get("red_end_slant_pct", 100.0))
        rcp0, rcp1 = float(d.get("brigade_rcp_start", 1.0)), float(d.get("brigade_rcp_end", 1.0))
        ew_s = d.get("ew_status_start") or {}
        ew_e = d.get("ew_status_end") or {}
        t0, t1 = int(ew_s.get("ew_tier", 0)), int(ew_e.get("ew_tier", 0))
        if t0 > 0 and t1 == 0:
            ew_badge = "<span class='tag emerald'>T2&rarr;T0 CLEAR</span>"
            ew_note = "Excalibur &amp; ATAK unlocked"
        elif t1 > 0:
            ew_badge = f"<span class='tag red'>T{t1} JAMMED</span>"
            ew_note = "ATAK 0% | Excalibur locked"
        else:
            ew_badge = "<span class='tag blue'>T0 CLEAR</span>"
            ew_note = "100% ATAK &amp; Excalibur"
        dp_lbl = human_dp_label(str(d.get("primary_dp_id", "")))
        corr_html = _short_corridor_label(str(d.get("dominant_corridor_label", "")), max_len=30)
        n_asgn = len(d.get("red_assigned_unit_ids") or [])
        n_act = len(d.get("red_active_unit_ids") or [])
        cov_s = f" &bull; {n_asgn}/{n_act} Red" if n_act > 0 else ""
        trs.append(
            f"<tr>"
            f"<td style='white-space:nowrap;'><strong>{_esc(day_c)}</strong><br/><span style='color:#475569;'>{_esc(hwin)}</span></td>"
            f"<td><strong>{_esc(red_btg)}</strong><br/><span style='color:#475569;'>{corr_html}{cov_s}</span></td>"
            f"<td style='white-space:nowrap;'>B: <strong>{b0:.0f}&rarr;{b1:.0f}%</strong><br/>R: <strong>{r0:.0f}&rarr;{r1:.0f}%</strong></td>"
            f"<td style='white-space:nowrap;'><strong>{rcp0:.2f}&rarr;{rcp1:.2f}:1</strong></td>"
            f"<td>{ew_badge}<br/><span style='color:#334155;'>{ew_note}</span></td>"
            f"<td><strong>{_esc(dp_lbl)}</strong></td>"
            f"</tr>"
        )
    return f"""
    <div style="display:flex;flex-direction:column;gap:1.1mm;flex:1;min-height:0;">
      <table class="tbl-compact">
        <thead><tr><th>Day</th><th>Opposing BTG &amp; Axis</th><th>Slant (B/R)</th><th>BDE Ratio</th><th>EW / Precision</th><th>Decision Point</th></tr></thead>
        <tbody>{''.join(trs)}</tbody>
      </table>
      <div class="sowhat-box blue" style="margin-top:auto;">
        <div class="sowhat-hdr">100% DISJOINT RED-FORCE PARTITIONING &amp; ROLE-GENERIC SEAM PAIRING (BDE S2)</div>
        <ul class="sowhat-list">
          <li><strong>5 Red Warfighting Slices &amp; Zero Overlap:</strong> Every active OPFOR combat/enabler unit (<strong>11/11</strong> D+0&ndash;D+1, <strong>9/9</strong> D+2, <strong>8/8</strong> D+3) maps to one disjoint Red slice with zero duplicate targeting or double-counted BDA.</li>
          <li><strong>2&times; ISV BN Seam Mass &amp; EW Tier 2&rarr;0:</strong> Converging Fixing + Enveloping ISV BNs across &gt;18&deg; seams creates decisive mass (D+1 <strong>1.39&rarr;3.86:1</strong>, D+2 <strong>1.53&rarr;5.62:1</strong>, D+3 <strong>1.77&rarr;2.85:1</strong>); killing EW unlocks ATAK (<strong>0&rarr;100%</strong>) &amp; <strong>4 m</strong> Excalibur and fractures OPFOR C2 &gt;100 m (<strong>84&rarr;28%</strong>).</li>
        </ul>
      </div>
    </div>
    """


def render_p05_bn_daily_matrix_html(c3: dict[str, Any]) -> str:
    """Render Full-Width Red-First 5-Threat-Slice x 4-Day Campaign Matrix for Sheet 3 Front (P05)."""
    sched = c3.get("multi_echelon_campaign_schedule") or {}
    days = sched.get("days") or []
    red_rows = sched.get("red_system_rows") or [
        "RED_PRIMARY_WALL",
        "RED_ADJACENT_FLANK",
        "RED_DEPTH_AND_CAR",
        "RED_RECON_SCREEN",
        "RED_EW_FIRES_AD",
    ]
    _row_meta = {
        "RED_PRIMARY_WALL": ("Primary Wall / Lead", "211th APC"),
        "RED_ADJACENT_FLANK": ("Adjacent Flank Wall", "213th APC"),
        "RED_DEPTH_AND_CAR": ("Depth & Tank CAR", "214th Tank"),
        "RED_RECON_SCREEN": ("Recon & Counter-Recon", "2nd REC"),
        "RED_EW_FIRES_AD": ("EW / UAS / Fires / AD", "21st FA"),
    }
    _day_short_hdrs = {
        "D+0": "D+0: Whale SecZone (11/11 Red)",
        "D+1": "D+1: Central Main (11/11 Red)",
        "D+2": "D+2: 24th Tank CATK (9/9 Red)",
        "D+3": "D+3: Granite Relief (8/8 Red)",
    }
    day_headers = [
        f"<th>{_esc(_day_short_hdrs.get(str(d.get('day_code', '')), str(d.get('day_title', ''))))}</th>"
        for d in days
    ]

    # Index slices by (red_system_row, day_code)
    slice_map: dict[tuple[str, str], dict[str, Any]] = {}
    row_lbl_map: dict[str, str] = {}
    for d in days:
        dc = str(d.get("day_code", ""))
        for sl in d.get("bn_daily_slices", []):
            rkey = str(sl.get("red_system_row", ""))
            if rkey:
                slice_map[(rkey, dc)] = sl
                if sl.get("red_system_label"):
                    row_lbl_map[rkey] = str(sl["red_system_label"])

    trs: list[str] = []
    for rkey in red_rows:
        def_lbl, icon_hint = _row_meta.get(rkey, (rkey, "211th APC"))
        rlbl = row_lbl_map.get(rkey, def_lbl)
        ico = milstd_icon_for_unit(icon_hint, faction="OPFOR", width_px=15, height_px=13, block=False)
        cells = [f"<td class='bn-unit-col'>{ico}<strong style='color:#7f1d1d;'>{_esc(rlbl)}</strong></td>"]
        for d in days:
            dc = str(d.get("day_code", ""))
            sl = slice_map.get((rkey, dc))
            if not sl:
                cells.append("<td>&mdash;</td>")
                continue
            opp = _compact_disjoint_opfor(str(sl.get("opfor_label", "")))
            if rkey == "RED_PRIMARY_WALL":
                r_tag = "<span class='tag red-seam'>SEAM</span>"
            elif "CAR" in opp.upper():
                r_tag = "<span class='tag red-car'>CAR</span>"
            else:
                r_tag = ""
            cap = str(sl.get("blue_capability_label") or "1x ISV BN").strip()
            s2_note = str(sl.get("s2_generic_effort_note") or "").strip().replace("->", "&rarr;").replace("-> ", "&rarr; ")
            cm0 = sl.get("combined_mass_rcp_start")
            cm1 = sl.get("combined_mass_rcp_end")
            if cm0 is not None and cm1 is not None:
                cm_s = _human_bn_rcp_pair(float(cm0), float(cm1))
                # Compact joint note cleanly without duplicating the ratio
                note_core = re.sub(r"\s*\([^)]*:1\)\s*$", "", str(sl.get("s2_generic_effort_note") or "")).strip()
                mid_html = (
                    f"<span style='color:#1e3a8a;font-weight:800;'>{_esc(cap)}</span> &bull; "
                    f"<strong style='color:#15803d;'>{_esc(note_core)} ({cm_s})</strong>"
                )
            elif s2_note:
                mid_html = (
                    f"<span style='color:#1e3a8a;font-weight:800;'>{_esc(cap)}</span> &bull; "
                    f"<span style='color:#334155;'>{_esc(str(sl.get('s2_generic_effort_note') or '')).replace('-&gt;', '&rarr;')}</span>"
                )
            else:
                mid_html = f"<span style='color:#1e3a8a;font-weight:800;'>Counter: {_esc(cap)}</span>"
            b0, b1 = float(sl.get("blue_start_slant_pct", 100.0)), float(sl.get("blue_end_slant_pct", 100.0))
            r0, r1 = float(sl.get("red_start_slant_pct", 100.0)), float(sl.get("red_end_slant_pct", 100.0))
            rcp_s = _human_bn_rcp_pair(float(sl.get("rcp_ratio_start", 1.0)), float(sl.get("rcp_ratio_end", 1.0)))
            b_sl = f"{b0:.0f}%" if abs(b0 - b1) < 0.5 else f"{b0:.0f}&rarr;{b1:.0f}%"
            r_sl = f"{r0:.0f}%" if abs(r0 - r1) < 0.5 else f"{r0:.0f}&rarr;{r1:.0f}%"
            cells.append(
                f"<td>"
                f"<div class='bn-cell-top'>{r_tag}<strong style='color:#7f1d1d;'>{_esc(opp)}</strong></div>"
                f"<div class='bn-cell-mid'>{mid_html}</div>"
                f"<div class='bn-cell-bot'>R {r_sl} | B {b_sl} | <strong>{rcp_s}</strong></div>"
                f"</td>"
            )
        trs.append("<tr>" + "".join(cells) + "</tr>")

    return f"""
    <table class="tbl-bn-matrix">
      <thead><tr><th>Red Warfighting Slice</th>{''.join(day_headers)}</tr></thead>
      <tbody>{''.join(trs)}</tbody>
    </table>
    """


def render_cmbs_bounding_line_html(wg: dict[str, Any]) -> str:
    """Render concise plain-English Overwatch-Bounding transit & exposure line from cmbs_audit."""
    cmbs = wg.get("cmbs_audit") or {}
    ob = cmbs.get("overwatch_bounding") or {}
    blue_ob = ob.get("blue_bypass_infiltration") or {}
    red_ob = ob.get("red_counterattack_bound") or {}
    adv = blue_ob.get("ADVANCE") or {}
    aslt = blue_ob.get("ASSAULT") or {}
    dash = blue_ob.get("DASH") or {}
    if not adv:
        return ""
    r_dash = red_ob.get("DASH") or {}
    r_note = (
        f" &bull; Red CAR Dash: {float(r_dash.get('transit_min', 25)):.0f}m @ {float(r_dash.get('effective_exposure_pct', 40)):.0f}% DF"
        if r_dash
        else ""
    )
    return (
        f"<li><strong>Overwatch-Bounding Tempo:</strong> "
        f"Advance (10% move/60% overwatch) <strong>{float(adv.get('transit_min', 0)):.0f}m @ {float(adv.get('effective_exposure_pct', 0)):.1f}% DF</strong> | "
        f"Assault (15%/50%) <strong>{float(aslt.get('transit_min', 0)):.0f}m @ {float(aslt.get('effective_exposure_pct', 0)):.1f}%</strong> | "
        f"Dash (100%/0%) {float(dash.get('transit_min', 0)):.0f}m @ {float(dash.get('effective_exposure_pct', 0)):.1f}%{r_note}</li>"
    )


def render_tempo_reaction_line_html(wg: dict[str, Any]) -> str:
    """Render concise plain-English Enemy Reaction Window (t_Blue vs t_Red) line from tempo_intercept_audit."""
    t = wg.get("tempo_intercept_audit") or {}
    if not t:
        return ""
    summary = str(t.get("plain_english_tempo_summary") or "").strip()
    if not summary:
        kh = str(t.get("objective_keyhole_label", "Flank Keyhole"))
        det = float(t.get("detour_ratio", 1.0))
        pd = float(t.get("blue_post_detect_min", 0.0))
        resp = str(t.get("nearest_red_responder_label", "OPFOR Reserve"))
        if t.get("red_impassable_at_objective"):
            summary = f"Seam reaches {kh} ({det:.2f}x detour, {pd:.0f}m post-detect); steep grades block {resp} counter-maneuver."
        else:
            tr = float(t.get("red_intercept_min") or 0.0)
            mg = float(t.get("tempo_margin_min", 0.0))
            summary = f"Seam reaches {kh} ({det:.2f}x detour, {pd:.0f}m post-detect), beating {resp} reaction ({tr:.0f}m) by {mg:+.0f}m."
    verdict = str(t.get("intercept_verdict", ""))
    if verdict == "TEMPO_WIN_IMPASSABLE_TERRAIN":
        v_badge = "<strong style='color:#15803d;'>[RED NO-GO]</strong> "
    elif verdict == "TEMPO_WIN_BEATS_REACTION":
        v_badge = f"<strong style='color:#15803d;'>[+{float(t.get('tempo_margin_min', 0.0)):.0f}m TEMPO WIN]</strong> "
    else:
        v_badge = "<strong style='color:#b45309;'>[FIXING REQ'D]</strong> "
    return (
        f"<li><strong>Enemy Reaction Window (Blue vs Red):</strong> "
        f"{v_badge}{_esc(summary)}</li>"
    )


def render_cmbs_micro_iv_trp_bar_html(miv: dict[str, Any], accent: str = "red") -> str:
    """Render compact 1-line 6-band Micro-IV hull-down / Javelin crest / 50m blind TRP strip for 1:50k backs."""
    if not miv:
        return ""
    hd = int(miv.get("true_hull_down", 0))
    jav = int(miv.get("javelin_crests", 0))
    h15 = int(miv.get("hide_15_40m", 0))
    trp_n = int(miv.get("blind_trp_count", 0))
    trp_r = int(miv.get("trp_radius_m", 50))
    t_los = float(miv.get("avg_hd_turret_los_pct", 0.0))
    h_los = float(miv.get("avg_hd_hull_los_pct", 0.0))
    hd_detail = f" (turret {t_los:.0f}% vs hull {h_los:.0f}% LOS)" if hd > 0 and t_los > 0 else ""
    trp_seg = (
        f" &bull; <strong>{trp_n}&times; {trp_r}m Zero-LOS Blind TRPs</strong> (do not halt static in deadspace)"
        if trp_n > 0
        else " &bull; Offensive tempo (watch blind approach pockets)"
    )
    hd_lbl = "True Hull-Down BP" if hd == 1 else "True Hull-Down BPs"
    jav_lbl = "Dismount Javelin Micro-Crest" if jav == 1 else "Dismount Javelin Micro-Crests"
    hide_lbl = "Tight 15&ndash;40m Turret-Down Hide" if h15 == 1 else "Tight 15&ndash;40m Turret-Down Hides"
    return (
        f"<div class='miv-strip accent-{accent}'>"
        f"<strong>6-BAND MICRO-TERRAIN &amp; BLIND TRPs:</strong> "
        f"<strong>{hd}</strong> {hd_lbl}{hd_detail} &bull; "
        f"<strong>{jav}</strong> {jav_lbl} (0.35m prone / 1.25m CLU) &bull; "
        f"<strong>{h15}</strong> {hide_lbl}{trp_seg}."
        f"</div>"
    )


def render_p02_metrics_guide_html() -> str:
    return """
    <div class="sowhat-box blue" style="margin-top:1.4mm;">
      <div class="sowhat-hdr">HOW TO READ CATALOG NUMBERS &amp; FIELD PHYSICS (PLAIN STAFF KEY)</div>
      <ul class="sowhat-list">
        <li><strong>Brigade + Nested BN Force Balance:</strong> Every fight pairs 81st MBCT against the opposing BTG and nests each maneuver BN against a matched OPFOR BN (zero lone-BN vs whole-BTG mismatches).</li>
        <li><strong>Valley vs Bypass Exposure &amp; Bounding:</strong> Moving off valley roads drops exposure from ~50&ndash;70% to near zero; Advance bounding (10% move / 60% overwatch) cuts simultaneous exposure ~5&times; vs a Dash.</li>
        <li><strong>EW Kill-Chain &amp; Thermal / APS Edge:</strong> Active OPFOR EW locks handheld ATAK (0%) &amp; Excalibur until killed (then fractures OPFOR C2 &gt;100 m); Javelin CLU (4 km) &amp; Ghost-X (8 km) out-see BTR thermals (1.5 km), and passive Javelin top-attack bypasses Arena APS (95%) without tripping LWR smoke.</li>
        <li><strong>Micro-Terrain, 50m Blind TRPs &amp; 33% SHORAD Abort:</strong> True Hull-Down positions hide behind 15&ndash;40 m turret-down lips; pre-registered 50 m TRPs cover blind deadspace; suppress SHORAD below 33% attrition before flying Ghost-X 50 m point-recon.</li>
        <li><strong>RAND Arroyo NTC Empirical Baseline:</strong> Historical NTC-IS &amp; OC/T data show Blue realizes only <strong>38&ndash;41%</strong> of recon reports (67% uncoordinated, <strong>MR-571-A</strong>), only <strong>25%</strong> of companies control direct fires in contact (<strong>MR-846-A</strong>), valley friction diverges from textbook march rates (<strong>RGSD-406</strong>), and OPFOR sUAS drills exploit unpracticed BCT C-UAS (<strong>RR-A2642</strong>).</li>
      </ul>
    </div>
    <div class="sowhat-box emerald" style="margin-top:1.6mm;">
      <div class="sowhat-hdr">81st MBCT (ISV) SURVIVABILITY, FLANK-SEAM &amp; CASEVAC BENCHMARKS</div>
      <ul class="sowhat-list">
        <li><strong>Blue TOC Fiber Standoff &amp; EMCON (300&ndash;1,000m / &lt;20s Burst):</strong> Remote RF antennas <strong>300&ndash;1,000 m</strong> via single-mode fiber from Blue TOC/MCP tents &amp; enforce <strong>&lt;20 s RF bursts</strong> so OPFOR 3-cut HF/VHF DF &amp; BM-21 counterfire strike empty desert around the mast.</li>
        <li><strong>Inter-Battalion Flank-Seam Breakdown Warning (RAND MR-846-A):</strong> NTC data proves <strong>75% of Blue companies suffer direct-fire control breakdown</strong> during flank transitions (only 25% retain control) &mdash; lock explicit fire-control boundaries across Tiefort shoulders &amp; Whale&ndash;Siberia seams.</li>
        <li><strong>Rough-Terrain ISV / FLA Golden-Hour CASEVAC:</strong> Pre-stage AXP transfer points below 18&ndash;26&deg; rocky benches (<strong>20&ndash;35 min</strong> litter-to-ISV hike + <strong>25&ndash;40 min</strong> rough-terrain ISV / FLA run to Role 1 / RUBA inside the <strong>60-min Golden Hour</strong>).</li>
      </ul>
    </div>
    """


# ---------------------------------------------------------------------------
# P04: Mobility Corridors & 60 Quadrant NAIs — Tactical So What?
# ---------------------------------------------------------------------------
def render_p04_btg_variant_matrix_html(db: Any) -> str:
    """Render DB-backed Side-by-Side 4-Enemy-BTG DEM Terrain Adaptation Matrix for Sheet 6 Front (P11)."""
    # Query exact DB geometry norms & vehicle physics (read-only)
    norms = {
        str(r["echelon_id"]): dict(r)
        for r in db.conn.execute("SELECT * FROM echelon_geometry_norms").fetchall()
    }
    v_ids = ("BTR_80A", "BTR_82", "BMP_3M", "T_90M", "SPH_2S19M1", "HOW_2A65", "HOW_M777A2")
    vehs = {vid: (db.get_vehicle(vid) or {}) for vid in v_ids}

    btg_n = norms.get("BTG") or {}
    bn_n = norms.get("MIBN_AGMR") or {}
    def_btg = f"{float(btg_n.get('def_frontage_min_km', 10)):.0f}–{float(btg_n.get('def_frontage_max_km', 15)):.0f} &times; {float(btg_n.get('def_depth_min_km', 25)):.0f}–{float(btg_n.get('def_depth_max_km', 30)):.0f} km"
    def_bn = f"BN {float(bn_n.get('def_frontage_min_km', 3)):.0f}–{float(bn_n.get('def_frontage_max_km', 5)):.0f} &times; {float(bn_n.get('def_depth_min_km', 2.5)):.1f}–{float(bn_n.get('def_depth_max_km', 4)):.0f} km"
    off_btg = f"{float(btg_n.get('off_frontage_min_km', 4)):.0f}–{float(btg_n.get('off_frontage_max_km', 6)):.0f} &times; {float(btg_n.get('off_depth_min_km', 20)):.0f}–{float(btg_n.get('off_depth_max_km', 25)):.0f} km"
    off_bn = f"BN {float(bn_n.get('off_frontage_min_km', 1.5)):.1f}–{float(bn_n.get('off_frontage_max_km', 2.5)):.1f} &times; {float(bn_n.get('off_depth_min_km', 4)):.0f}–{float(bn_n.get('off_depth_max_km', 6)):.0f} km"

    s_btr80 = float((vehs.get("BTR_80A") or {}).get("max_slope_deg", 18.0))
    s_btr82 = float((vehs.get("BTR_82") or {}).get("max_slope_deg", 18.0))
    s_bmp3 = float((vehs.get("BMP_3M") or {}).get("max_slope_deg", 22.0))
    s_t90 = float((vehs.get("T_90M") or {}).get("max_slope_deg", 20.0))

    r_btr80 = float((vehs.get("BTR_80A") or {}).get("df_eff_range_m", 2200.0)) / 1000.0
    r_btr82 = float((vehs.get("BTR_82") or {}).get("df_eff_range_m", 2500.0)) / 1000.0
    r_bmp3 = float((vehs.get("BMP_3M") or {}).get("df_eff_range_m", 4000.0)) / 1000.0
    r_bmp3_at = float((vehs.get("BMP_3M") or {}).get("atgm_range_m", 5500.0)) / 1000.0
    r_t90 = float((vehs.get("T_90M") or {}).get("df_eff_range_m", 3000.0)) / 1000.0
    r_t90_at = float((vehs.get("T_90M") or {}).get("atgm_range_m", 5000.0)) / 1000.0

    d_2s19 = float((vehs.get("SPH_2S19M1") or {}).get("dwell_limber_s", 90.0))
    d_2a65 = float((vehs.get("HOW_2A65") or {}).get("dwell_limber_s", 210.0))
    d_m777 = float((vehs.get("HOW_M777A2") or {}).get("dwell_limber_s", 180.0))
    rng_arty = float((vehs.get("SPH_2S19M1") or {}).get("if_max_range_m", 24700.0)) / 1000.0
    flip_2s19 = int(round(d_2s19 - d_m777))
    flip_2a65 = int(round(d_2a65 - d_m777))

    return f"""
    <h2 style="margin-top:1.5mm;">4-Enemy-BTG DEM Variant Comparison (21st APC vs 111th IFV vs 12th MTZD vs 24th Tank)</h2>
    <table class="tbl-compact">
      <thead>
        <tr>
          <th style="width:15%;">Metric</th>
          <th style="width:21%;">21st MECH APC<br/><span style="font-weight:600;color:#475569;">BTR-80A (Default)</span></th>
          <th style="width:22%;">111th MECH IFV<br/><span style="font-weight:600;color:#475569;">BMP-3M + T-90M</span></th>
          <th style="width:21%;">12th MTZD<br/><span style="font-weight:600;color:#475569;">BTR-82A + Towed</span></th>
          <th style="width:21%;">24th Tank CATK<br/><span style="font-weight:600;color:#475569;">T-90M Heavy Wedge</span></th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><strong>Footprint &amp; Inf</strong><br/><span style="color:#475569;">BTG &middot; Dismount</span></td>
          <td><strong>{def_btg}</strong><br/><span style="color:#475569;">81 Area &middot; 27 Mob (606m)</span></td>
          <td><strong>{def_btg}</strong><br/><span style="color:#475569;">81 Area &middot; 27 Mob (352m)</span></td>
          <td><strong>{def_btg}</strong><br/><span style="color:#475569;">~1 km crag inf (12&ndash;26&deg;)</span></td>
          <td><strong>{off_btg}</strong><br/><span style="color:#475569;">36 Area &amp; 27 Mob sq</span></td>
        </tr>
        <tr>
          <td><strong>DEM Siting</strong><br/><span style="color:#475569;">Slope &amp; Relief</span></td>
          <td><span class="tag amber">&le;{s_btr80:.0f}&deg; Apron</span><br/>606m dism; stalls &gt;18&deg;</td>
          <td><span class="tag red">14&ndash;23&deg; Rim (+50&ndash;77m)</span><br/>352m tight ovw; &gt;25&deg; No-Go</td>
          <td><span class="tag amber">MSR &le;8&deg; (12&deg; Tow)</span><br/>1.35k rear PAAs; BTR &le;{s_btr82:.0f}&deg;</td>
          <td><span class="tag red">+35% Open Crests</span><br/>&le;15&deg; hull-down (&le;{s_t90:.0f}&deg; cap)</td>
        </tr>
        <tr>
          <td><strong>DF &amp; Thermal</strong><br/><span style="color:#475569;">vs 4k Jav &middot; 8k UAS</span></td>
          <td>30mm ({r_btr80:.1f} km)<br/><strong>1.5 km</strong> 1st-gen thermal</td>
          <td>100mm ({r_bmp3:.1f}k) &middot; ATGM ({r_bmp3_at:.1f}k)<br/><strong>2.5 km</strong> thermal</td>
          <td>30mm ({r_btr82:.1f} km)<br/><strong>1.5 km</strong> 1st-gen thermal</td>
          <td>125mm ({r_t90:.1f}k) &middot; ATGM ({r_t90_at:.1f}k)<br/><strong>2.5&ndash;3 km</strong> thermal</td>
        </tr>
        <tr>
          <td><strong>Arty &amp; CF</strong><br/><span style="color:#475569;">vs 30k M777</span></td>
          <td>2S19M1 ({rng_arty:.1f}k, {d_2s19:.0f}s)<br/><strong style="color:#b91c1c;">{flip_2s19}s</strong> Blue scoot</td>
          <td>2S19M1 ({rng_arty:.1f}k, {d_2s19:.0f}s)<br/><strong style="color:#b91c1c;">{flip_2s19}s</strong> Blue scoot</td>
          <td>Towed 2A65 (1.35k rear, {d_2a65:.0f}s)<br/><strong style="color:#15803d;">+{flip_2a65}s Blue CF win</strong></td>
          <td>2S19M1 + Grad ({d_2s19:.0f}s)<br/>H-60 prep fires</td>
        </tr>
        <tr>
          <td><strong>EW &middot; AD &middot; APS</strong><br/><span style="color:#475569;">CMBS Physics</span></td>
          <td>Leer-3 (T2 EW) + SA-18/22<br/>0% APS; 41% UAS pre-SEAD</td>
          <td>Zhitel (T2 EW) + SA-15/2S6M<br/><strong>Arena APS (95% top-atk)</strong></td>
          <td><strong style="color:#15803d;">T0 EW OFF (4m Excal)</strong><br/>11% UAS (&lt;33% abort)</td>
          <td>Borisoglebsk (T1 EW) + 2S6M<br/><strong>Arena APS (95% top-atk)</strong></td>
        </tr>
        <tr>
          <td><strong>Winning Seam</strong><br/><span style="color:#475569;">MBCT Counter</span></td>
          <td><strong>&gt;18&deg; Saddles</strong> + EW kill (T2&rarr;T0) + 4k Javelin</td>
          <td><strong>&gt;25&deg; North Crags</strong> + passive top-attack (95% APS bypass)</td>
          <td><strong>&gt;18&deg; Granite Crest</strong> (0% DF) + <strong>+{flip_2a65}s</strong> CF + 4m Excal</td>
          <td><strong>&gt;18&deg; Javelin Micro-Crests</strong> (95% APS bypass) + K1 RAAM</td>
        </tr>
      </tbody>
    </table>
    """


def render_p04_lidar_vrm_summary_html(lidar_data: dict[str, Any] | None = None) -> str:
    """Render compact 2m/4m Bare-Earth LiDAR Micro-Terrain, VRM Friction & BP Siting block for Sheet 2 Back (P04)."""
    d = lidar_data or {}
    full_cls = ((d.get("surface_class_breakdown") or {}).get("full_box_4m_fused") or {}).get("classes") or {}
    c2_cls = ((d.get("surface_class_breakdown") or {}).get("central_corridor_2m") or {}).get("classes") or {}
    wadi = d.get("wadi_cut_stats") or {}
    braid = d.get("braided_route_validation") or {}
    ew = d.get("earthwork_summary") or {}
    meta = d.get("meta") or {}

    vrm_full = float((full_cls.get("4") or {}).get("pct", 15.65))
    vrm_c2 = float((c2_cls.get("4") or {}).get("pct", 14.67))
    wadi_full = float(wadi.get("full_box_wadi_px_pct", 7.5))
    wadi_c2 = float(wadi.get("central_2m_wadi_px_pct", 9.86))
    wadi_mean = float(wadi.get("wadi_drop_mean_m", 3.93))
    wadi_p95 = float(wadi.get("wadi_drop_p95_m", 8.48))
    scars_n = int(ew.get("cataloged_top_clusters", 86))
    msr_ov = float(braid.get("db_msr_overlap_pct", 97.8))
    mtn_ov = float(braid.get("db_mountain_corridor_overlap_pct", 86.4))
    raven_pct = float(meta.get("raven_4m_valid_pct", 94.44))

    return f"""
    <h2 style="margin-top:1.8mm;">2m/4m Bare-Earth LiDAR Micro-Terrain, VRM Friction &amp; BP Siting</h2>
    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:1.0mm;margin-bottom:1.1mm;">
      <div class="kpi amber" style="padding:0.65mm 1.0mm;"><div class="kpi-lbl">High-VRM Talus</div><div class="kpi-val" style="font-size:9.0pt;">{vrm_full:.1f}% (2.85&times; APC)</div></div>
      <div class="kpi red" style="padding:0.65mm 1.0mm;"><div class="kpi-lbl">&gt;1.2m Wadi Cuts</div><div class="kpi-val" style="font-size:9.0pt;">{wadi_full:.1f}% ({wadi_mean:.1f}m avg)</div></div>
      <div class="kpi" style="padding:0.65mm 1.0mm;"><div class="kpi-lbl">Earthwork Scars</div><div class="kpi-val" style="font-size:9.0pt;">{scars_n} Reused Pads</div></div>
      <div class="kpi emerald" style="padding:0.65mm 1.0mm;"><div class="kpi-lbl">Braided Overlap</div><div class="kpi-val" style="font-size:9.0pt;">{msr_ov:.1f}% / {mtn_ov:.1f}%</div></div>
    </div>
    <table class="tbl-compact">
      <thead>
        <tr>
          <th style="width:24%;">LiDAR Terrain Class</th>
          <th style="width:18%;">Full / 2m Core</th>
          <th style="width:28%;">Mobility &amp; Micro-Cover Effect</th>
          <th style="width:30%;">Catalog BP Micro-Siting Rule</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><strong>High-VRM Boulder / Talus</strong></td>
          <td><span class="tag amber">{vrm_full:.1f}%</span> / {vrm_c2:.1f}%</td>
          <td>2.85&times; wheeled APC drag (CALL-14); dismounts pass</td>
          <td>1:50k BPs steer off boulder fields (0 non-recon VRM traps)</td>
        </tr>
        <tr>
          <td><strong>Incised Wadi Cuts (&gt;1.2m)</strong></td>
          <td><span class="tag red">{wadi_full:.1f}%</span> / {wadi_c2:.1f}%</td>
          <td>{wadi_mean:.1f}m mean / {wadi_p95:.1f}m p95 bank drop</td>
          <td>BPs avoid cut-bank rim traps; wadis hide turret-down</td>
        </tr>
        <tr>
          <td><strong>Post-Backfill Earthworks</strong></td>
          <td><strong>{scars_n} clusters</strong></td>
          <td>0.3&ndash;2.4m bladed rotation berms &amp; pads</td>
          <td>Cue UAS/NAIs to reused hull-down pads &amp; range berms</td>
        </tr>
        <tr>
          <td><strong>PL PENELOPE 4m/10m Seam</strong></td>
          <td><span class="tag emerald">{raven_pct:.1f}% 4m</span></td>
          <td>4m Raven LiDAR drops to 10m USGS north of N 3925</td>
          <td>NTC OPFOR stages south of seam (<strong>see Sheet 4</strong>)</td>
        </tr>
      </tbody>
    </table>
    <div style="margin-top:1.2mm;padding:0.9mm 1.4mm;background:#f8fafc;border:0.8pt solid #94a3b8;border-left:2.6pt solid #0f766e;border-radius:3px;font-size:8.05pt;line-height:1.22;color:#0f172a;">
      <strong>TERRAIN SPEED, DIGGING &amp; COUNTER-MOBILITY BENCHMARKS:</strong>
      <strong>Surface Speed Multipliers:</strong> MSR <strong>1.04&times;</strong> &middot; Desert Pavement <strong>0.99&times;</strong> &middot; Boulder / Playa <strong>0.74&times;</strong> &nbsp;|&nbsp;
      <strong>Hull-Down Digging (IMR-3M / MDK-3):</strong> Caliche / alluvial <strong>25&ndash;45 min/pit</strong>.<br/>
      <strong>Obstacle Breach Impedance:</strong> <strong>4-min</strong> surface-laid scatterable <strong>UMZ</strong> delay vs <strong>35&ndash;45 min</strong> complex dug-in <strong>AT-ditch + wire + TM-62M</strong> belt.
    </div>
    """


def render_p04_saddle_so_what_html() -> str:
    return """
    <div class="sowhat-box emerald" style="margin-top:auto;">
      <div class="sowhat-hdr">4-BTG DEM SITING &amp; NAI "SO WHAT?" &mdash; IDENTIFY THE BTG BEFORE COMMITTING SEAMS</div>
      <ul class="sowhat-list">
        <li><strong>DEM-Verified Siting Split:</strong> 21st APC sits on &le;18&deg; aprons (606m dismounts) &amp; 12th MTZD locks &le;8&deg; MSRs (+1.35k rear 2A65, EW OFF); if NAI 301/302 confirms <strong>111th IFV</strong> (14&ndash;23&deg; rocky rims +50&ndash;77m, 352m ovw) or <strong>24th Tank</strong> (+35% open crests &le;15&deg;), climb <strong>&gt;25&deg; crags</strong> &amp; fire passive top-attack Javelins (95% APS bypass).</li>
        <li><strong>100 km Grid Check (11S NU vs 11S NV):</strong> Double-check grid letters across <code>N 3,900,000m</code> &mdash; southern <strong>400s</strong> (Whale/Nelson) use <code>11S NU</code> while central/north <strong>100s&ndash;300s</strong> (Razish/Granite) use <code>11S NV</code>.</li>
      </ul>
    </div>
    """


# ---------------------------------------------------------------------------
# P06, P10, P12, P16, P20, P22: 3-Column Bottom S2 Execution Bar on Backside
# ---------------------------------------------------------------------------
def render_sittemp_bottom_so_what_html(
    ecoa_id: str,
    wg_obj: dict[str, Any] | None = None,
    accent: str = "red",
) -> str:
    f_df = float(wg_obj["isv_exposure"]["frontal_df_exposure_pct"]) if wg_obj else 67.7
    b_df = float(wg_obj["bypass_audit"]["bypass_df_exposure_pct"]) if wg_obj else 9.7
    adv_df = float((((wg_obj or {}).get("cmbs_audit") or {}).get("overwatch_bounding") or {}).get("blue_bypass_infiltration", {}).get("ADVANCE", {}).get("effective_exposure_pct", b_df))
    cfg: dict[str, tuple[str, str, str]] = {
        "M3_ECOA2_SEC_ZONE_GUARD": (
            "Hold 211th Guard + AT/Engr at K4 Whale behind 50m blind TRPs while BTG Main Body stays hedged north on Siberia/John Wayne (2S19 ranges Whale at 15.9 km; 214th Tank CAR poised for either corridor).",
            "<strong>NAI 405/406</strong> (Guard/OP 1 at Whale) vs <strong>NAI 302/312</strong> (Main Body staying north on Siberia/Razish hinge = standard NTC D+0).",
            f"Pin 211th Guard w/ 1x ISV BN + smoke, take K4 &gt;18&deg; shoulder ({b_df:.1f}% raw / {adv_df:.1f}% Adv), &amp; track 214th Tank hinge counterattack.",
        ),
        "S1_ECOA2_WHALE_ADAPTED": (
            "ECOA 2 Full Southern Commitment: OPFOR pulls whole 21st BTG south of Siberia into Bitter Springs (211th/212th on Whale lips, 50m TRPs, 214th Tank in 13.7 km wadi at 3.9% exp) &mdash; leaving Central Razish lightly screened.",
            "<strong>NAI 312/402/407</strong> (212th/213th shifting south of N 3904 &amp; 214th Tank entering Bitter Springs wadi) confirm ECOA 2 full southern commit.",
            f"Stay off MSR Nelson ({f_df:.1f}% DF), bypass south ({b_df:.1f}% raw / {adv_df:.1f}% Adv), FASCAM Bitter Springs wadi, &amp; exploit lightly screened Central Razish.",
        ),
        "M1_ECOA1_CENTRAL_DAY1": (
            "Funnel unarmored ISVs down MSR Bull Run into 211th/212th BTR-80A hull-down keyholes behind the AT ditch &amp; 50m blind TRPs, then mass 152mm/Grad fires.",
            "<strong>NAI 302/305</strong> (highway-bound BTR keyholes) &amp; <strong>NAI 306</strong> (no Kornet teams on saddles) confirm unadapted Day-1 posture (&lt;17% saddle watch).",
            f"Hold 1 ISV company feint in EA RAZISH, dismount 2 BNs at DML ({b_df:.1f}% raw / {adv_df:.1f}% Advance), walk John Wayne/Barasu ridges, &amp; kill 21st EW to unlock Excalibur.",
        ),
        "M2_ECOA1_CENTRAL_ADAPTED": (
            "Block ridge envelopment w/ Kornet CSOPs on &gt;18&deg; saddles, 50m blind-pocket TRPs, UMZ flank mines, &amp; masked 214th Tank counterattack rolling out of defilade wadi.",
            "<strong>NAI 301/302/306</strong> shift &gt;400m onto ridge shoulders &amp; <strong>NAI 312</strong> catches CATK tank staging; watch for 21st EW/UAS &amp; Pantsir unmasking first.",
            f"Kill 21st EW &amp; SHORAD first (unlocks ATAK, Excalibur, &amp; Ghost-X &lt;33% abort), clear OPs before climbing ({f_df:.1f}%&rarr;{b_df:.1f}% DF; {adv_df:.1f}% Advance), &amp; FASCAM CATK exits.",
        ),
        "L1_111_IFV_CENTRAL": (
            "Hold Razish valley w/ 30x BMP-3M (2.5 km thermal) &amp; 10x T-90M (LWR/Arena APS) keyholes + 50m blind TRPs, hitting exposed ISVs w/ 111th Tank reserve.",
            "<strong>NAI 301/302</strong> (BMP-3Ms dug in hull-down) &amp; <strong>NAI 303</strong> (2-tier 3rd REC screen) confirm heavy tracked IFV baseline demanding rapid Javelin shift.",
            f"Stay off K1 valley floor ({f_df:.1f}% exposed); climb &gt;25&deg; crags ({b_df:.1f}% raw / {adv_df:.1f}% Advance) where passive Javelin top-attack (4 km thermal, 95% APS bypass) wins 8-to-1.",
        ),
        "L3_24_TANK_SPOILING_ATK": (
            "Hammer consolidating Blue companies in 15-min waves: H-60 152mm prep, 241st/24th Mech fixing force, 242nd Tank breach, &amp; 243rd Tank push using LWR/Arena APS.",
            "<strong>NAI 301/304</strong> (24th Recon surge west) &amp; <strong>NAI 210/302</strong> (T-90M wave spacing) trigger DP-C2B branch commit for brigade anti-armor ambush.",
            "Hold &gt;18&deg; Javelin micro-crests &amp; 15&ndash;40m hides, FASCAM K1 exits, kill 24th EW/SHORAD early, &amp; engage T-90Ms w/ fire-and-forget Javelin top-attack (95% APS bypass, zero LWR).",
        ),
        "L2_12_MTZD_GRANITE": (
            "Swap in battered 12th MTZD (72% strength) astride K6 Granite Pass behind a 50m bait gap, 50m blind TRPs, flank mines, &amp; 124th Tank reserve to seal Blue's north hook.",
            "<strong>NAI 101/201/202</strong> (BTR-82A BPs on Granite hills) &amp; <strong>NAI 203/204</strong> (towed 2A65 footprints) confirm 12th MTZD relief &amp; trigger DP-C3 northern push.",
            f"Press Blue's <strong>4-way edge</strong>: Blue 1.4:1 overall, 0.0% ridge DF, zero organic OPFOR EW (100% ATAK/Excalibur &amp; 11% SHORAD), &amp; M777A2 packs up 30s faster than towed 2A65s.",
        ),
    }
    kill_txt, pir_txt, win_txt = cfg.get(ecoa_id, cfg["M1_ECOA1_CENTRAL_DAY1"])
    dml_note = ""
    if wg_obj:
        exp = wg_obj.get("isv_exposure", {})
        byp = wg_obj.get("bypass_audit", {})
        if exp and byp:
            dml_note = f" <span class='mono' style='font-weight:800;color:#0f172a;'>[DML {exp['optimal_dml_mgrs']} | {exp['frontal_df_exposure_pct']:.1f}%&rarr;{byp['bypass_df_exposure_pct']:.1f}% Exp]</span>"
    return f"""
    <div class="sowhat-strip-3 accent-{accent}">
      <div class="sowhat-col"><strong>HOW OPFOR TRIES TO KILL US:</strong> {kill_txt}</div>
      <div class="sowhat-col"><strong>WHAT TO LOOK FOR (PIR / NAI):</strong> {pir_txt}</div>
      <div class="sowhat-col"><strong>HOW WE BEAT THEM:</strong> {win_txt}{dml_note}</div>
    </div>
    """


# ---------------------------------------------------------------------------
# P10 & P12: Upper-Right Card So-What (Fills the Open Area Below Tables!)
# ---------------------------------------------------------------------------
def render_p10_w2_pillar_so_what_html(w2: dict[str, Any]) -> str:
    pm = _pillar_map(w2)
    aa = pm.get("ANTI_ARMOR", {}).get("ratio", 1.82)
    isr = pm.get("ISR_UAS", {}).get("ratio", 2.54)
    idf_p = pm.get("INDIRECT_FIRES", {})
    idf_inv = idf_p.get("red_wcp", 282) / max(idf_p.get("blue_wcp", 151), 1.0)
    exp = w2["isv_exposure"]
    byp = w2["bypass_audit"]
    return f"""
    <div class="sowhat-box amber" style="margin-top:1.4mm;">
      <div class="sowhat-hdr">DAY-1 AUDIT "SO WHAT?" &mdash; PLAIN TAKEAWAY FOR MANEUVER</div>
      <ul class="sowhat-list">
        <li><strong>Don't Drive Down MSR Bull Run ({exp['frontal_df_exposure_pct']:.1f}% Exposed):</strong> Taking thin-skinned ISVs up K1 Valley puts trucks inside 30mm &amp; ATGM crossfire just <strong>{exp['first_df_exposure_s_km']:.1f} km past LD</strong>.</li>
        <li><strong>Take the High Ground Over the Saddles ({byp['bypass_df_exposure_pct']:.1f}% Exposed):</strong> Day-1 highway-bound BTRs leave John Wayne &amp; Barasu &gt;18&deg; saddles open; dismount at <strong>{exp['optimal_dml_mgrs']}</strong> ({exp['dml_to_ea_km']:.1f} km from EA) and walk the ridges almost unseen.</li>
        <li><strong>Our Edge vs Theirs:</strong> Our Javelins (<strong>{aa:.1f}-to-1 edge</strong>) &amp; drones (<strong>{isr:.1f}-to-1</strong>) win from ridge crests, while OPFOR holds nearly <strong>{idf_inv:.1f}-to-1 more artillery</strong> and the <strong>only air defense/jammers</strong> &mdash; kill 21st FA &amp; Leer-3 first.</li>
      </ul>
    </div>
    """


def render_p12_m2_vote_so_what_html(w2: dict[str, Any], w3: dict[str, Any]) -> str:
    f2, b2 = w2["isv_exposure"]["frontal_df_exposure_pct"], w2["bypass_audit"]["bypass_df_exposure_pct"]
    f3, b3 = w3["isv_exposure"]["frontal_df_exposure_pct"], w3["bypass_audit"]["bypass_df_exposure_pct"]
    return f"""
    <div class="sowhat-box amber" style="margin-top:1.0mm;">
      <div class="sowhat-hdr">DAY-2 ADAPTATION "SO WHAT?" (VALLEY {f2:.1f}%&rarr;{f3:.1f}% | RIDGE {b2:.1f}%&rarr;{b3:.1f}%)</div>
      <div style="font-size:8.25pt; line-height:1.18; color:#1e293b;">
        Pulling forward APCs &gt;400m onto flank wadis eases valley saturation slightly (<strong>{f2:.1f}%&rarr;{f3:.1f}%</strong>) so OPFOR can watch the &gt;18&deg; ridge saddles (<strong>{b2:.1f}%&rarr;{b3:.1f}%</strong>). Clear John Wayne/Barasu Kornet OPs &amp; UMZ strips with drones and fires before climbing.
      </div>
    </div>
    """


# ---------------------------------------------------------------------------
# P08: W1 Whale Hook Wargame Left + Right So What?
# ---------------------------------------------------------------------------
def render_p08_w1_so_what_left_html(w1: dict[str, Any]) -> str:
    b_rcp = float(w1["rcp"]["overall_force_ratio"])
    bn_sl = w1.get("bn_shaping_slice") or {}
    bn_r = float(bn_sl.get("force_ratio", 0.92))
    bn_org_r = float(bn_sl.get("organic_bn_only_ratio", 1.71))
    pm = _pillar_map(w1)
    aa_r = float(pm.get("ANTI_ARMOR", {}).get("ratio", 1.82))
    isr_r = float(pm.get("ISR_UAS", {}).get("ratio", 2.54))
    f_df = float(w1["isv_exposure"]["frontal_df_exposure_pct"])
    b_df = float(w1["bypass_audit"]["bypass_df_exposure_pct"])
    dml = str(w1["isv_exposure"]["optimal_dml_mgrs"])
    b_len = float(w1["bypass_audit"]["bypass_length_km"])
    max_slp = float(w1["bypass_audit"].get("max_slope_traversed_deg", 17.5))
    cmbs = w1.get("cmbs_audit") or {}
    adv = ((cmbs.get("overwatch_bounding") or {}).get("blue_bypass_infiltration") or {}).get("ADVANCE") or {}
    adv_df = float(adv.get("effective_exposure_pct", b_df))
    adv_min = float(adv.get("transit_min", 145.0))
    th = (cmbs.get("thermal_standoff") or {}).get("summary") or {}
    red_th_km = float(th.get("red_range_m", 1500.0)) / 1000.0
    jav_th_km = float(th.get("blue_atgm_range_m", 4000.0)) / 1000.0
    uas_th_km = float(th.get("blue_uas_range_m", 8000.0)) / 1000.0
    t_aud = w1.get("tempo_intercept_audit") or {}
    kh_lbl = str(t_aud.get("objective_keyhole_label") or "K4 Whale >18° Shoulder")
    det_r = float(t_aud.get("detour_ratio", 0.56))
    return f"""
    <div class="sowhat-box red" style="margin-top:1.0mm;">
      <div class="sowhat-hdr">WHALE GAP "SO WHAT?" &mdash; BRIGADE PARITY + 1&times; ISV BN SLICE + SOUTH SEAM</div>
      <ul class="sowhat-list">
        <li><strong>Honest Echelon Parity (BDE {b_rcp:.2f}:1 | 1&times; BN {bn_r:.2f}:1):</strong> Full <strong>81st MBCT</strong> fights 21st APC BTG near-even (Blue <strong>{aa_r:.1f}:1</strong> Javelin, <strong>{isr_r:.1f}:1</strong> ISR), while <strong>1&times; ISV BN</strong> matches reinforced 211th Guard TF at <strong>{bn_r:.2f}:1</strong> (<strong>{bn_org_r:.1f}:1</strong> vs organic 211th APC) &mdash; never pit one lone BN against a full BTG.</li>
        <li><strong>High-Tempo Keyhole Seam ({f_df:.1f}%&rarr;{b_df:.1f}% Raw | {adv_df:.1f}% Advance):</strong> Bounding {b_len:.1f} km ({det_r:.2f}&times; frontal, {max_slp:.1f}&deg; max grade) onto <strong>{_esc(kh_lbl)}</strong> beats 214th Tank CAR reaction while dismounts at <strong>{_esc(dml)}</strong> secure flanking ridges.</li>
        <li><strong>Thermal &amp; Top-Attack Edge:</strong> Javelin CLU (<strong>2.5&ndash;{jav_th_km:.0f} km</strong>) &amp; Ghost-X (<strong>6&ndash;{uas_th_km:.0f} km</strong>) out-see 1st-gen BTR-80A thermals (<strong>{red_th_km:.1f} km</strong>) through optical smoke (85%), and passive Javelin top-attack bypasses Arena APS (95%) with zero LWR trigger.</li>
      </ul>
    </div>
    """


def render_p08_w1_killchain_right_html(w1: dict[str, Any]) -> str:
    cmbs = w1.get("cmbs_audit") or {}
    ew = cmbs.get("ew_c2_delta") or {}
    uav = cmbs.get("uav_shorad") or {}
    sh_act = round(100.0 * float((uav.get("blue_point_50m_active_shorad") or {}).get("shorad_attrition_prob", 0.414)))
    sh_post = round(100.0 * float((uav.get("blue_point_50m_post_sead") or {}).get("shorad_attrition_prob", 0.086)))
    p_intact = round(100.0 * float((ew.get("opfor_dispersed_c2_intact") or {}).get("p_share", 0.844)))
    p_jam = round(100.0 * float((ew.get("opfor_dispersed_c2_jammed") or {}).get("p_share", 0.275)))
    r1 = _kc_row_html("kc-1", "1 BLIND", "21st EW/UAS & Pantsir (NAI 405/406)", "21st EW/UAS", f"Unlocks ATAK (0->100%), FBCB2 (40->100%), & Excalibur; drops Ghost-X SHORAD below 33% abort ({sh_act}%->{sh_post}%) & fractures OPFOR C2 >100m ({p_intact}%->{p_jam}%).")
    r2 = _kc_row_html("kc-2", "2 PIN", "211th Guard TF + 50m Blind TRPs", "211th APC", "1x ISV BN fixes 211th+1/214 Tk (0.92:1) w/ smoke; never halt static in deadspace under 50m zero-LOS TRPs.")
    r3 = _kc_row_html("kc-3", "3 TRAP", "21st AT & 214th Tank (PL Handover)", "214th Tank", "FASCAM Bitter Springs CATK wadi & engage T-90M/BTRs w/ passive Javelin top-attack (95% APS bypass, zero LWR).")
    return f"""
    <div class="sowhat-box red" style="margin-top:1.2mm; margin-bottom:1.0mm;">
      <div class="sowhat-hdr">WHALE KILL-CHAIN PRIORITIES (EW / SHORAD &rarr; GUARD &rarr; CATK)</div>
      <table class="tbl">
        <thead><tr><th>Priority</th><th>Target &amp; NAI</th><th>Required Effect &amp; CMBS Payoff ("So What?")</th></tr></thead>
        <tbody>{r1}{r2}{r3}</tbody>
      </table>
    </div>
    """


# ---------------------------------------------------------------------------
# P14: W3 Central Wargame Left + Right So What?
# ---------------------------------------------------------------------------
def render_p14_w3_so_what_left_html(w2: dict[str, Any], w3: dict[str, Any]) -> str:
    cmbs = w3.get("cmbs_audit") or {}
    adv = ((cmbs.get("overwatch_bounding") or {}).get("blue_bypass_infiltration") or {}).get("ADVANCE") or {}
    adv_df = float(adv.get("effective_exposure_pct", w3["bypass_audit"]["bypass_df_exposure_pct"]))
    uav = cmbs.get("uav_shorad") or {}
    sh_act = round(100.0 * float((uav.get("blue_point_50m_active_shorad") or {}).get("shorad_attrition_prob", 0.365)))
    sh_post = round(100.0 * float((uav.get("blue_point_50m_post_sead") or {}).get("shorad_attrition_prob", 0.076)))
    return f"""
    <div class="sowhat-box amber" style="margin-top:1.2mm;">
      <div class="sowhat-hdr">DAY-1 &rarr; DAY-2 SHIFT &amp; CMBS PHYSICS "SO WHAT?"</div>
      <ul class="sowhat-list">
        <li><strong>Flank Bypass Still Wins ({w3['isv_exposure']['frontal_df_exposure_pct']:.1f}%&rarr;{w3['bypass_audit']['bypass_df_exposure_pct']:.1f}% | {adv_df:.1f}% Advance):</strong> DML pushes east to <code>{_esc(w3['isv_exposure']['optimal_dml_mgrs'])}</code>; Advance bounding (10%/60%) trims exposure to <strong>{adv_df:.1f}%</strong> while avoiding 50m blind-pocket TRPs.</li>
        <li><strong>EW &amp; SHORAD Unlock First:</strong> Killing <code>21st EW/UAS</code> restores ATAK (0%&rarr;100%) &amp; Excalibur (45m&rarr;4m CEP) to clear John Wayne OPs while fracturing OPFOR C2 &gt;100m (84%&rarr;28%); SEAD drops Ghost-X attrition below 33% abort ({sh_act}%&rarr;{sh_post}%).</li>
        <li><strong>Top-Attack vs LWR/APS:</strong> Engage 214th T-90Ms w/ passive Javelin top-attack (95% APS bypass, zero LWR) &mdash; lasers trip Shtora IR smoke + 25m reverse (82% break).</li>
      </ul>
    </div>
    """


def render_p14_counterfire_right_html(w3: dict[str, Any]) -> str:
    cf = w3["rcp"]["counterfire"]
    return f"""
    <div class="sowhat-box red" style="margin-top:1.2mm; margin-bottom:1.0mm;">
      <div class="sowhat-hdr">M777A2 (+{cf['range_delta_km']} km) vs 2S19M1 ({abs(cf['dwell_delta_s']):.0f}s FASTER) &amp; EW UNLOCK SOP</div>
      <ul class="sowhat-list">
        <li><strong>Artillery &amp; Radio DF Trap:</strong> M777A2 out-ranges 2S19M1 by {cf['range_delta_km']} km, yet packs up in <strong>180s vs 90s</strong>; active EW locks Excalibur &amp; cues radio DF (1.8%/min) on long transmissions.</li>
        <li><strong>3 Mandatory Rules:</strong> (1) Kill 21st EW &amp; Prima radar first to unlock 4m Excalibur; (2) Fire <strong>2-rd hip-shoots</strong> (~45s) &amp; displace &lt;90s; (3) Disperse gun platoons &gt;1.5 km in wadi masks.</li>
      </ul>
    </div>
    """


# ---------------------------------------------------------------------------
# P18: E2 Step-4b Event Matrix Left + Right So What?
# ---------------------------------------------------------------------------
def render_p18_e2_so_what_left_html(e2: dict[str, Any]) -> str:
    n_cnt = len(e2.get("active_nais", []))
    t_cnt = len(e2.get("tais", []))
    return f"""
    <div class="sowhat-box blue" style="margin-top:1.2mm;">
      <div class="sowhat-hdr">6-COA RECON SYNC "SO WHAT?" &mdash; CALL CORRIDOR &amp; POSTURE IN &le;90 MIN</div>
      <ul class="sowhat-list">
        <li><strong>3 Corridors ({n_cnt} NAIs &rarr; {t_cnt} Kill Boxes):</strong> Focus TLS &amp; Ghost-X on <strong>NAI 306/302</strong> (COA 1A/1B Central K1), <strong>NAI 312/401</strong> (COA 2A/2B Whale K4), &amp; <strong>NAI 101/201</strong> (COA 3A/3B Granite K6) between <code>H-01:30 and H+15m</code>.</li>
        <li><strong>Area vs Maneuver/Mobile Posture:</strong> <strong>Area</strong> locks 81 dismount sq forward (EA CHOKE + PL FEBA + 1.5k TM-62M); <strong>Mobile</strong> drops 27 sq (211th BP-1&rarr;BP-2 delay) while 212th/213th STRIKE POS &amp; 214th CAR coil 5.5&ndash;7.0 km deep for 3 CATK axes across PL HANDOVER into EA STRIKE TRAP.</li>
      </ul>
    </div>
    """


def render_p18_hptl_so_what_right_html(e2: dict[str, Any]) -> str:
    nogo = [t for t in e2.get("time_phase_lines", []) if t.get("status") == "BLOCKED_NO_GO"]
    nogo_mgrs = nogo[0]["mgrs"] if nogo else "NV 497 038"
    return f"""
    <div class="sowhat-box red" style="margin-top:2.2mm;">
      <div class="sowhat-hdr">HPTL &amp; NO-GO WINDOW "SO WHAT?" &mdash; WHERE OPFOR BREAKS FIRST</div>
      <ul class="sowhat-list">
        <li><strong>Why #1 EW/Drones &amp; #2 Artillery Top the List:</strong> Knocking out 21st EW (Zhitel/Leer-3) &amp; 21st FA strips OPFOR of <strong>both</strong> its digital eyes and its nearly 2-to-1 artillery edge, leaving isolated valley keyholes blind.</li>
        <li><strong>Why #3 Tank &amp; #5 Engineers Come Next:</strong> Stopping 214th Tank CATK &amp; 21st Engr UMZ minelayers keeps &gt;18&deg; ridge shoulders open before OPFOR can dynamically drop mines across our flank routes.</li>
        <li><strong>BTR-80A Stall Window ({_esc(nogo_mgrs)}):</strong> Vehicle math proves 8x8 APCs stall on &gt;18&deg; John Wayne grades where M1301 ISVs roll cleanly &mdash; creating a <strong>25–40 min unopposed head start</strong> before OPFOR can shift forces by road.</li>
      </ul>
    </div>
    """


# ---------------------------------------------------------------------------
# P24: W5 Granite Ridge Left + E3 Campaign Branch Right So What?
# ---------------------------------------------------------------------------
def render_p24_w5_so_what_left_html(w5: dict[str, Any]) -> str:
    pm = _pillar_map(w5)
    aa = pm.get("ANTI_ARMOR", {}).get("ratio", 4.85)
    rcp = w5["rcp"]["overall_force_ratio"]
    f_df = w5["isv_exposure"]["frontal_df_exposure_pct"]
    b_df = w5["bypass_audit"]["bypass_df_exposure_pct"]
    cf = w5["rcp"]["counterfire"]
    cmbs = w5.get("cmbs_audit") or {}
    uav_sh = round(100.0 * float(((cmbs.get("uav_shorad") or {}).get("blue_point_50m_active_shorad") or {}).get("shorad_attrition_prob", 0.107)))
    return f"""
    <div class="sowhat-box emerald" style="margin-top:1.2mm;">
      <div class="sowhat-hdr">WHY GRANITE PASS IS BLUE'S BEST FIGHT (4-WAY ADVANTAGE)</div>
      <ul class="sowhat-list">
        <li><strong>1. Blue Overmatch (Blue {rcp:.1f}:1 | {aa:.1f}:1 AT) &amp; {f_df:.1f}%&rarr;{b_df:.1f}% DF:</strong> Battered 12th MTZD (72% slant) cannot match 81st MBCT; Granite flanks keep exposure at <strong>0.0% DF</strong> across Advance, Assault, &amp; Dash while avoiding 50m K6 blind TRPs.</li>
        <li><strong>2. Counterfire Flip (+{cf['range_delta_km']} km | +{cf['dwell_delta_s']:.0f}s Faster):</strong> M777A2 out-ranges AND displaces 30s faster than towed 2A65s (210s dwell).</li>
        <li><strong>3. Zero Organic EW &amp; Low SHORAD ({uav_sh}% &lt; 33% Abort):</strong> Unrestricted ATAK/Excalibur (4m CEP), immediate Ghost-X 50m point-spot (79% detect, 6&ndash;8 km thermal vs 1.5 km BTR-82A), &amp; Javelin top-attack (95% APS bypass) vs 124th Tank CAR.</li>
      </ul>
    </div>
    """


def render_p24_e3_branch_right_html(e3: dict[str, Any]) -> str:
    _ = e3
    return """
    <div class="sowhat-box amber" style="margin-top:2.4mm;">
      <div class="sowhat-hdr">BRANCH PLAYBOOK "SO WHAT?" &mdash; 24th TANK ATTACK vs GRANITE EXPLOITATION</div>
      <ul class="sowhat-list">
        <li><strong>Branch A &mdash; Stop 24th Tank CATK (DP-C2B, ~H+48h):</strong> If NAI 210/302 spots T-90M/BMP-3M columns moving West, <strong>pause ridge moves briefly</strong>, dump RAAM/FASCAM across K1 valley exits, set Javelins on &gt;18&deg; heights, &amp; target 24th AD + lead tank waves w/ HIMARS.</li>
        <li><strong>Branch B &mdash; Smash North Granite (DP-C3, ~H+72h):</strong> Once 24th Tank stalls (&lt;55% strength) or 12th MTZD unmasks at K6 (NAI 101/201), shift Brigade Main Effort north onto <strong>Granite Ridge</strong> to roll up the Division's open right flank.</li>
      </ul>
    </div>
    """


# ---------------------------------------------------------------------------
# P26: 96-Hr Campaign Arc Bottom So What?
# ---------------------------------------------------------------------------
def render_p26_campaign_lessons_html(c3: dict[str, Any]) -> str:
    sched = c3.get("multi_echelon_campaign_schedule") or {}
    days = sched.get("days") or []
    if days:
        d0, d1, d2, d3 = days[0], days[1], days[2], days[3]
        b_sl = float(d3.get("blue_end_slant_pct", 87.7))
        r_sl = float(d3.get("red_end_slant_pct", 53.6))
        d0_byp = float(d0.get("bypass_df_exposure_pct", 10.8))
        d1_byp = float(d1.get("bypass_df_exposure_pct", 0.0))
        d3_byp = float(d3.get("bypass_df_exposure_pct", 0.0))
        return f"""
        <div class="sowhat-box blue" style="margin-top:1.4mm;">
          <div class="sowhat-hdr">96-HR THREAT-FIRST ARC "SO WHAT?" &mdash; KEEPING {b_sl:.1f}% BLUE STRENGTH ALIVE</div>
          <ul class="sowhat-list">
            <li><strong>D+0 (Whale SecZone — 11/11 Red):</strong> Enveloping ISV BN + MBCT Recon exploit the southern Alvord seam ({d0_byp:.1f}% DF) while a Fixing ISV BN pins 212th/214th CAR &amp; DS FA suppresses 21st EW/FA/AD.</li>
            <li><strong>D+1 (Central Main — EW T2&rarr;T0):</strong> 2&times; ISV BNs (Fix + Envelop) converge across &gt;18&deg; saddles (<strong>1.39&rarr;3.86:1</strong>) while a CAR-Block ISV BN ambushes 214th CAR &amp; DS FA kills EW/FA/AD (Red drops to {float(d1.get('red_end_slant_pct', 25.1)):.0f}%).</li>
            <li><strong>D+2 (24th Tank CATK — 9/9 Red):</strong> 2&times; ISV BNs interlock &gt;18&deg; Javelin crossfire (<strong>1.53&rarr;5.62:1</strong>, 95% APS bypass) while a flank ISV BN channels 243rd Tank &amp; DS FA kills 24th EW/AD.</li>
            <li><strong>D+3 (12th MTZD Granite — 8/8 Red):</strong> 2&times; ISV BNs (Fix + Bypass, <strong>1.77&rarr;2.85:1</strong>) envelop Granite ({d3_byp:.1f}% DF) while a CAR-Block ISV BN seals 124th CAR &mdash; finishing <strong>{b_sl:.1f}% Blue vs {r_sl:.1f}% OPFOR</strong>.</li>
          </ul>
        </div>
        """
    prs = c3.get("phase_results", [])
    last = prs[-1] if prs else {}
    b_sl = float(last.get("blue_slant_pct", 87.7))
    r_sl = float(last.get("red_slant_pct", 53.6))
    return f"""
    <div class="sowhat-box blue" style="margin-top:1.4mm;">
      <div class="sowhat-hdr">96-HR ROTATION ARC "SO WHAT?" &mdash; HOW WE KEEP {b_sl:.1f}% BLUE STRENGTH ALIVE</div>
      <ul class="sowhat-list">
        <li><strong>D+0 (Whale Guard Seam):</strong> Skip K4 highway traps; exploit the southern Whale bypass seam with 1&times; ISV BN shaping 211th Guard to strip OPFOR eyes intact.</li>
        <li><strong>D+1 (Central Defense &rarr; Adapts):</strong> Kill 21st EW/FA to unlock Excalibur while 2 BNs walk &gt;18&deg; saddles unseen.</li>
        <li><strong>D+2 (24th Tank Counterattack):</strong> Break T-90M waves from Javelin micro-crests (95% APS bypass) instead of trading punches on open valley floors.</li>
        <li><strong>D+3 (12th MTZD Granite Relief):</strong> Harvest +30s faster artillery pack-up vs towed 2A65 &amp; 0.0% ridge exposure &mdash; ending at <strong>{b_sl:.1f}% Blue vs {r_sl:.1f}% OPFOR</strong>.</li>
      </ul>
    </div>
    """


def _tp_row_html(
    unit: str,
    role_or_loc: str,
    verb: str,
    body: str,
    *,
    faction: str = "OPFOR",
) -> str:
    ico = milstd_icon_for_unit(unit, role=role_or_loc, faction=faction, width_px=13, height_px=11, block=False)
    return (
        f"<tr>"
        f"<td>{ico}<strong>{_esc(unit)}</strong></td>"
        f"<td class='tp-role'>{_esc(role_or_loc)}</td>"
        f"<td><strong class='tp-verb'>{_esc(verb)}</strong> {_esc(body)}</td>"
        f"</tr>"
    )


def render_wargame_task_purpose_html(
    wg_id: str,
    wg: dict[str, Any],
    accent: str = "red",
    *,
    display_title: str | None = None,
) -> str:
    """Render full-width Dual-Side (Blue + OPFOR) Task & Purpose Matrix + 3-Col Strip for 1:100k Wargames."""
    exp = wg["isv_exposure"]
    byp = wg["bypass_audit"]
    dml = str(exp["optimal_dml_mgrs"])
    f_df = float(exp["frontal_df_exposure_pct"])
    b_df = float(byp["bypass_df_exposure_pct"])
    cf = wg["rcp"]["counterfire"]

    _opfor_21_rows = [
        ("2nd REC BN (DTG)", "West Approaches", "DETECT", "Blue columns early IOT cue 21st FA & 211th APC keyholes."),
        ("211th / 212th APC", "1st-Ech Defense", "BLOCK", "valley MSRs & flank saddles IOT canalize lead into EAs."),
        ("213th APC BN", "Depth / Handover", "RETAIN", "PL Handover ridges IOT defeat bypass & protect CATK launch."),
        ("21st AT BN (ATR)", "Handover / Ridge", "DESTROY", "penetrating armor & dismount flanks IOT halt envelopment."),
        ("214th Tank BN (+)", "Reserve (CATK)", "COUNTERATTACK", "covered wadi into flank IOT destroy Blue & restore FEBA."),
        ("21st FA / AD / EW", "Support Zone", "SUPPRESS", "DML & valley EAs while Leer-3 jams MBCT FM/drone links."),
    ]
    _opfor_111_rows = [
        ("3rd REC / 111th Rec", "NAI 303 / Screens", "DETECT", "ISV dismount lines early IOT cue 2S19M1 & IFV ambushes."),
        ("1/111 & 2/111 MRC", "K1 Razish Center", "FIX", "Blue axis w/ 30x BMP-3M 100mm/30mm keyholes IOT block breakout."),
        ("111th TK Co (CAR)", "North Covered Wadi", "COUNTERATTACK", "w/ 10x T-90M into EA Razish IOT destroy lead & restore FEBA."),
        ("111th ATGM / Engr", "Flank Obstacles", "TURN", "ISV dismounts into 152mm TRPs w/ UMZ strips & Kornet OPs."),
        ("111th FA BN (+)", "Siberian Mask", "SUPPRESS", "bypass climbs w/ rapid 90s pack-up 2S19s IOT break momentum."),
        ("111th AD & EW/UAS", "Support Zone", "DENY", "Ghost-X/Switchblade hunters & jam MBCT command nets."),
    ]
    _opfor_12_rows = [
        ("1st REC BN (DTG)", "West Screens", "SCREEN", "Iron Triangle approaches IOT warn battered 12th MTZD relief."),
        ("121st / 122nd MTZD", "K6 Granite Pass", "BLOCK", "Granite choke w/ 72%-slant BTR-82A BPs IOT buy division time."),
        ("123rd MTZD BN", "Granite Depth", "RETAIN", "north exit shoulders IOT prevent full right-flank collapse."),
        ("124th Tank BN", "Echo Valley CAR", "COUNTERATTACK", "against Blue foothill exits IOT seal off Granite penetration."),
        ("125th FA BN (2A65)", "East Valley Mask", "SUPPRESS", "Granite approaches w/ towed 2A65 (24.7 km / 210s dwell) & Grad."),
        ("12th AD & Recon", "NAI 101 / 201", "PROTECT", "survivor maneuver BNs & Granite hills from Raven/Coyote UAS."),
    ]

    adv_df = float((((wg.get("cmbs_audit") or {}).get("overwatch_bounding") or {}).get("blue_bypass_infiltration") or {}).get("ADVANCE", {}).get("effective_exposure_pct", b_df))
    bn_sl = wg.get("bn_shaping_slice") or {}
    bn_r = float(bn_sl.get("force_ratio", 0.92))
    bn_org_r = float(bn_sl.get("organic_bn_only_ratio", 1.71))
    bde_r = float(wg["rcp"]["overall_force_ratio"])
    cfg: dict[str, dict[str, Any]] = {
        "W1_1_204_BN_VS_21APC_WHALE": {
            "blue_hdr": f"81st MBCT ROLE-GENERIC SEAM CAPABILITIES — WHALE SOUTH BYPASS (DML {dml})",
            "opfor_hdr": "OPFOR COMPETING BTG → BN TASK &amp; PURPOSE (21st APC BTG AT K4 WHALE GAP)",
            "blue_unit": "81st MBCT (ISV)",
            "opfor_unit": "21st APC BTG",
            "blue_mission": f"21st APC's K4 security zone saturates MSR Nelson ({f_df:.1f}% DF) while leaving the K4 Whale >18° Shoulder seam open via DML {dml} ({b_df:.1f}% raw; {adv_df:.1f}% Advance; BDE {bde_r:.2f}:1 | 1x ISV BN {bn_r:.2f}:1 vs 211th Guard TF, {bn_org_r:.1f}:1 org).",
            "blue_task": "Enveloping ISV BN + MBCT Recon exploit south seam; DS FA strips EW/FA/AD; Fixing ISV BN pins 212th/214th CAR; Flank ISV BN screens 213th.",
            "blue_purpose": "Preserve 100% disjoint Red-slice coverage (11/11 Red) while unlocking Excalibur/ATAK and avoiding K4 kill sacks.",
            "opfor_mission": "21st APC BTG establishes a K4 Security Zone to disrupt Blue scouts in EA WHALE & trigger 214th Tank CATK behind PL Handover.",
            "strip": (
                "Bait scouts through K4 50m gap &amp; 50m blind-pocket TRPs into EA WHALE crossfire while 21st EW locks Excalibur &amp; 214th Tank stages in Bitter Springs wadi.",
                "<strong>NAI 405/406</strong> (DTG recon, OP 1, &amp; EW/Pantsir) &amp; <strong>NAI 401/312</strong> (50m gap mines &amp; 214th Tank wadi staging).",
                f"Kill 21st EW/SHORAD (unlocks ATAK, Excalibur, &amp; Ghost-X &lt;33% abort), bound south at {adv_df:.1f}% Advance DF via {dml}, &amp; pin 214th CAR w/ Fixing ISV BN.",
            ),
            "blue_rows": [
                ("Enveloping ISV BN", "South Hook Seam", "ENVELOP", f"211th APC + 21st Engr + 21st AT ({bn_r:.2f}:1 TF; {bn_org_r:.1f}:1 org) via south Whale seam & {dml}."),
                ("MBCT Recon Sqdn", "Recon Strip", "SCREEN", "2nd REC + 21st Recon w/ 6-8 km Ghost-X standoff; passes Enveloping BN at DML."),
                ("DS FA BN (155mm)", "Counter-EW / SEAD", "SUPPRESS", "21st EW/UAS + 21st FA + 21st AD to unlock Excalibur & clear Ghost-X orbits."),
                ("Fixing ISV BN", "Central Wall Fix", "FIX", "212th APC + 214th Tank CAR in Central Valley off Whale southern flank."),
                ("Flank / Depth ISV BN", "Depth Screen", "SCREEN", "213th APC depth along VOD & stage follow-on saddle push for D+1."),
                ("BDE EW / Engr", "EW / Mobility", "DEGRADE", "21st Leer-3 emitters & clear flank obstacles IOT protect Advance bounding."),
                ("Forward Sustainment", "DML Sustainment", "SUPPORT", "Javelin/120mm push to south DML IOT sustain brigade Whale-to-Central pivot."),
            ],
            "opfor_rows": _opfor_21_rows,
        },
        "W2_81MBCT_VS_21APC_CENTRAL_DAY1": {
            "blue_hdr": f"81st MBCT ROLE-GENERIC SEAM CAPABILITIES — DAY-1 >18° SADDLES (DML {dml})",
            "opfor_hdr": "OPFOR COMPETING BTG → BN TASK &amp; PURPOSE (DAY-1 VALLEY 21st APC BTG)",
            "blue_unit": "81st MBCT (ISV)",
            "opfor_unit": "21st APC BTG",
            "blue_mission": f"Road-bound Day-1 21st APC saturates K1 Valley ({f_df:.1f}% DF) while leaving >18° saddles <17% watched — dismounting at {dml} cuts exposure to {b_df:.1f}% DF via 2x ISV BN Fix+Envelop & 1x ISV BN CAR-Block.",
            "blue_task": "Fixing ISV BN pins 211th/Engr; Enveloping ISV BN hooks 212th/AT over >18° saddles; CAR-Block ISV BN seals 213th/214th CAR; DS FA kills EW/FA/AD.",
            "blue_purpose": "Exploit Day-1 road-bound OPFOR blindness (<17% saddle watch) with coordinated 2x ISV BN Fix + Envelop mass.",
            "opfor_mission": "21st APC BTG conducts a Day-1 Valley Defense along MSR Bull Run (K1) assuming conventional armored columns.",
            "strip": (
                "Catch highway ISV columns inside 30mm/ATGM keyholes starting 2.0 km past LD, then drop 1.9-to-1 superior 152mm/Grad fires onto stalled trucks.",
                "<strong>NAI 302/305</strong> (highway-tethered BTR keyholes) &amp; <strong>NAI 306</strong> (0% saddle Kornets) confirm Day-1 open ridge flanks.",
                f"Pin north wall w/ Fixing ISV BN, envelop John Wayne/Barasu from {dml} ({b_df:.1f}% DF), block CAR w/ CAR-Block ISV BN, &amp; fire 2-rd M777 hip-shoots.",
            ),
            "blue_rows": [
                ("Enveloping ISV BN", ">18° Saddle Seam", "ENVELOP", "212th APC + 21st AT from " + dml + " via John Wayne/Barasu (2x ISV BN Fix+Envelop)."),
                ("Fixing ISV BN", "North Wall Fix", "FIX", "211th APC + 21st Engr on north K1/CHOD wall to enable >18° saddle envelopment."),
                ("CAR-Block ISV BN", "CAR Ambush", "BLOCK", "213th APC + 214th Tank CAR along flank wadi off saddle breakout seam."),
                ("MBCT Recon Sqdn", "Recon Strip", "SCREEN", "2nd REC + 21st Recon on NAI 303/306/311 ahead of dismount seams."),
                ("DS FA BN (155mm)", "Counter-EW / SEAD", "SUPPRESS", f"21st EW/FA/AD w/ 2-rd hip-shoots (+{cf['range_delta_km']} km range, displace <90s)."),
                ("BDE EW / Engr", "EW / Mobility", "DEGRADE", "21st Leer-3 emitters & clear bypass paths IOT protect FM/drone links."),
                ("Forward Sustainment", "DML Sustainment", "SUPPORT", "Javelin/water resupply behind Crash Hill mask IOT sustain ridge climb."),
            ],
            "opfor_rows": _opfor_21_rows,
        },
        "W3_81MBCT_VS_21APC_CENTRAL_ADAPTED": {
            "blue_hdr": f"81st MBCT ROLE-GENERIC SEAM CAPABILITIES — ADAPTED >18° SADDLES (DML {dml})",
            "opfor_hdr": "OPFOR COMPETING BTG → BN TASK &amp; PURPOSE (ADAPTED >400m SHIFTED BTG)",
            "blue_unit": "81st MBCT (ISV)",
            "opfor_unit": "21st APC BTG",
            "blue_mission": f"Even after 21st APC shifts >400m onto flank wadis, Barasu/John Wayne ridge seams cut exposure {f_df:.1f}%→{b_df:.1f}% DF from {dml}: 2x ISV BN Fix+Envelop (1.39→3.86:1) + CAR-Block ISV BN + DS FA EW Tier 2→0.",
            "blue_task": "DS FA kills 21st EW/FA/AD (EW T2→T0); Fixing ISV BN pins 211th/Engr; Enveloping ISV BN hooks 212th/AT; CAR-Block ISV BN defeats 213th/214th CAR.",
            "blue_purpose": "Defeat OPFOR Day-2 ridge adaptation across 100% disjoint Red slices (11/11) with combined 2x ISV BN Fix + Envelop mass.",
            "opfor_mission": "21st APC BTG shifts >400m onto flank wadis with Kornet CSOPs, scatterable UMZ mines, & covered 214th Tank CATK.",
            "strip": (
                "Push Kornet CSOPs & scatterable UMZ mines >400m onto >18° flank shoulders while masking Leer-3 & 2S19M1 at 0.0% FLOT LOS behind Barasu.",
                "<strong>NAI 301/306</strong> (>400m BTR/Kornet flank shifts &amp; UMZ tracks) &amp; <strong>NAI 312</strong> (214th Tank CATK assembly).",
                f"Kill 21st EW/AD first (T2->T0), converge 2x ISV BNs (Fix + Envelop) from {dml} ({b_df:.1f}% DF), &amp; ambush 214th CAR w/ CAR-Block BN + FASCAM.",
            ),
            "blue_rows": [
                ("Enveloping ISV BN", ">18° Saddle Seam", "ENVELOP", f"212th APC + 21st AT from {dml} once EW T2->T0 (2x ISV BN mass: 1.39->3.86:1)."),
                ("Fixing ISV BN", "North Wall Fix", "FIX", "211th APC + 21st Engr belts on north Razish wall to enable saddle envelopment."),
                ("CAR-Block ISV BN", "CAR Ambush", "AMBUSH", "213th APC + 214th Tank CAR w/ ridge Javelins IOT shield breach seam."),
                ("MBCT Recon Sqdn", "Recon Strip", "CLEAR", "2nd REC + 21st Recon on wadis & watch NAI 210/302 for 24th Tank."),
                ("DS FA BN (155mm)", "Counter-EW / SEAD", "NEUTRALIZE", "21st EW/FA/AD (EW T2->T0 unlocks 4m Excalibur & Ghost-X; <90s scoot)."),
                ("BDE EW / Engr", "Breach / EW", "NEUTRALIZE", "Leer-3 jammers & hand-breach flank UMZ IOT keep ridge tempo high."),
                ("Forward Sustainment", "Covered Trains", "SUSTAIN", "high-ground Class V/water forward IOT sustain multi-BN ridge push."),
            ],
            "opfor_rows": _opfor_21_rows,
        },
        "W4_81MBCT_VS_111IFV_CENTRAL": {
            "blue_hdr": f"81st MBCT ROLE-GENERIC SEAM CAPABILITIES — K8 CHOD >25° CRAGS (DML {dml})",
            "opfor_hdr": "OPFOR COMPETING BTG → BN TASK &amp; PURPOSE (111th BMP-3M + T-90M BTG)",
            "blue_unit": "81st MBCT (ISV)",
            "opfor_unit": "111th IFV BTG",
            "blue_mission": f"111th IFV's 30x BMP-3M climb 18–25° slopes but stall below north-flank K8 CHOD >25° crags — bounding via {dml} cuts DF {f_df:.1f}%→{b_df:.1f}% (0.98x detour; zero K14/K11 canyon traps) and unlocks 8.1:1 Javelin overmatch.",
            "blue_task": "Strip 111th EW/Pantsir umbrella, anchor Javelin SBFs on K8 CHOD >25° north crags, &amp; FASCAM Razish tank exits.",
            "blue_purpose": "Turn BMP-3M/T-90M highway armor into uncontestable >25° keyhole Javelin targets before mobile IFV reserves can intercept.",
            "opfor_mission": "111th Mech BTG defends Central Corridor w/ 30x BMP-3M keyholes, 10x T-90M CATK, & Pantsir/SA-15 air umbrella.",
            "strip": (
                "Interlock 100mm/30mm BMP-3M keyholes across K1 Valley under Pantsir/SA-17 air cover while tracked IFVs climb moderate 18–25° slopes.",
                "<strong>NAI 301/302</strong> (BMP-3M defilade keyholes &amp; Pantsir emissions) &amp; <strong>NAI 303</strong> (3rd REC 2-tier screen).",
                f"Take north-flank K8 CHOD >25° crags via {dml} ({b_df:.1f}% DF, Red IFV No-Go) for 8.1-to-1 Javelin overmatch, blind EW/AD first, &amp; scoot M777s <90s.",
            ),
            "blue_rows": [
                ("Enveloping ISV BN", "K8 CHOD >25° Crags", "DESTROY", f"BMP-3M/T-90M from K8 CHOD >25° north crags ({dml}) IOT enforce 8.1-to-1 AT overmatch."),
                ("CAR-Block ISV BN", "North Overwatch", "ISOLATE", "Siberian north heights IOT trap 111th Tk Co in assembly wadi."),
                ("Fixing ISV BN", "Center Valley Fix", "FIX", "1/111 & 2/111 MRC on Razish floor IOT deny lateral repositioning."),
                ("MBCT Recon Sqdn", "NAI 301 / 303", "DETECT", "3rd REC screen & Pantsir/Zhitel emitters IOT cue Ghost-X/HIMARS."),
                ("DS FA BN (155mm)", "SEAD + Hip-Shoot", "SUPPRESS", f"111th 2S19M1 (+{cf['range_delta_km']} km Blue edge) & seed FASCAM on CAR outlets."),
                ("BDE EW / Engr", "Counter-UMZ/EW", "CLEAR", "flank obstacle strips & maintain drone relay IOT keep Javelins fed."),
                ("Forward Sustainment", "Javelin Push", "RESUPPLY", "Class V (Javelin/120mm) to DML IOT prevent SBF culmination."),
            ],
            "opfor_rows": _opfor_111_rows,
        },
        "W5_81MBCT_VS_12MTZD_GRANITE": {
            "blue_hdr": f"81st MBCT ROLE-GENERIC SEAM CAPABILITIES — GRANITE RIDGE (DML {dml})",
            "opfor_hdr": "OPFOR COMPETING BTG → BN TASK &amp; PURPOSE (12th MTZD RELIEF AT K6 GRANITE)",
            "blue_unit": "81st MBCT (ISV)",
            "opfor_unit": "12th MTZD BTG",
            "blue_mission": f"Battered 12th MTZD (72% slant, 0 organic EW) holds K6 Pass behind a 50m bait gap while >18° Granite Ridge via {dml} stays at {b_df:.1f}% DF (down from {f_df:.1f}%) for a 2x ISV BN Fix+Bypass (1.77→2.85:1).",
            "blue_task": "Out-range &amp; out-scoot towed 125th FA w/ M777A2 (+30s dwell flip), bypass K6 bait gap high, &amp; block 124th Tank CAR.",
            "blue_purpose": "Harvest Blue's triple advantage (1.4:1 WCP, 0.0% ridge exposure, faster counterfire) to unhinge OPFOR's right shoulder.",
            "opfor_mission": "12th Motorized BTG (72% slant) conducts RIP astride K6 Granite Pass behind a 50m bait gap backed by 124th Tank.",
            "strip": (
                "Relief-in-place battered 12th MTZD behind a 50m K6 bait gap & flank mines, then slam northern breach columns w/ 124th Tank reserve.",
                "<strong>NAI 101/201/202</strong> (72%-slant BTR-82A relief BPs on Granite) &amp; <strong>NAI 203/204</strong> (towed 2A65 footprints).",
                f"Press Blue's 3-way edge: 1.4:1 overall WCP, 0.0%-exposed Granite Ridge crest from {dml}, &amp; +30s faster M777A2 counterfire vs 2A65.",
            ),
            "blue_rows": [
                ("Enveloping ISV BN", "East Granite Seam", "BYPASS", f"121st MTZD from {dml} along 0.0%-DF >18° crest (2x ISV BN: 1.77->2.85:1)."),
                ("Fixing ISV BN", "West Granite Fix", "FIX", "122nd MTZD on West Granite Ridge to enable East Pass bypass seam."),
                ("CAR-Block ISV BN", "Echo Valley Block", "BLOCK", "123rd MTZD + 124th Tank CAR at Echo Valley exit IOT shield northern flank."),
                ("MBCT Recon Sqdn", "Recon Strip", "STRIP", "1st REC + 12th Recon OPs on NAI 101/201 IOT open Drinkwater lanes."),
                ("DS FA BN (155mm)", "Counterfire / SEAD", "DESTROY", "towed 125th FA (+30s faster M777A2, EW T0) & 12th AD ahead of bypass."),
                ("BDE EW / Engr", "Breach / Retrans", "SUPPORT", "TV/Granite relays & clear K6 flank mines IOT keep northern tempo."),
                ("Forward Sustainment", "North Iron Axis", "SUSTAIN", "Iron Triangle forward logistics IOT fuel exploitation toward Barasu."),
            ],
            "opfor_rows": _opfor_12_rows,
        },
    }
    c = cfg.get(wg_id, cfg["W2_81MBCT_VS_21APC_CENTRAL_DAY1"])
    b_ico = milstd_icon_for_unit(c["blue_unit"], faction="BLUE", width_px=24, height_px=21, block=True)
    o_ico = milstd_icon_for_unit(c["opfor_unit"], faction="OPFOR", width_px=17, height_px=15, block=False)
    b_rows = "".join(_tp_row_html(u, r, v, t, faction="BLUE") for u, r, v, t in c["blue_rows"])
    o_rows = "".join(_tp_row_html(u, r, v, t, faction="OPFOR") for u, r, v, t in c["opfor_rows"])
    kill_txt, pir_txt, win_txt = c["strip"]
    hdr_txt = _esc(display_title) if display_title else f"{_esc(wg_id)} // THREAT ARRAY &amp; ROLE-GENERIC MBCT SEAM MATRIX"
    return f"""
    <div class="card {accent} tp-card">
      <h2>{hdr_txt}</h2>
      <div class="tp-btg-box tp-btg-flex" style="border-left-color:#1d4ed8;">
        {b_ico}
        <div class="tp-btg-text">
          <div><strong style="color:#1e3a8a;">S2 SEAM ASSESSMENT:</strong> {c['blue_mission']}</div>
          <div><strong style="color:#1e3a8a;">CAPABILITY PAIRING:</strong> {c['blue_task']} &nbsp;|&nbsp; <strong style="color:#1e3a8a;">PAYOFF (IOT):</strong> {c['blue_purpose']}</div>
        </div>
      </div>
      <div class="tp-grid-2">
        <div>
          <div class="tp-subhdr" style="color:#1e3a8a;">{c['blue_hdr']}</div>
          <table class="tbl-tp-wrap">
            <thead><tr><th>MBCT Capability</th><th>Seam / Role</th><th>Counter-Effect &amp; Purpose (FM 3-90 IOT)</th></tr></thead>
            <tbody>{b_rows}</tbody>
          </table>
        </div>
        <div>
          <div class="tp-subhdr" style="color:#991b1b;">{c['opfor_hdr']}</div>
          <div style="font-size:8.05pt;line-height:1.12;color:#7f1d1d;background:#fef2f2;border:0.5pt solid #fecaca;border-left:2.6pt solid #b91c1c;padding:0.45mm 1.1mm;margin-bottom:0.55mm;border-radius:2px;">
            {o_ico}<strong>OPFOR BTG INTENT:</strong> {_esc(c['opfor_mission'])}
          </div>
          <table class="tbl-tp-wrap">
            <thead><tr><th>OPFOR Unit</th><th>Zone / Slot</th><th>Task &amp; Purpose (FM 3-90 IOT)</th></tr></thead>
            <tbody>{o_rows}</tbody>
          </table>
        </div>
      </div>
      <div class="sowhat-strip-3 accent-{accent}">
        <div class="sowhat-col"><strong>HOW OPFOR TRIES TO KILL US:</strong> {kill_txt}</div>
        <div class="sowhat-col"><strong>WHAT TO LOOK FOR (PIR / NAI):</strong> {pir_txt}</div>
        <div class="sowhat-col"><strong>HOW WE BEAT THEM:</strong> {win_txt} <span class='mono' style='font-weight:800;color:#0f172a;'>[DML {_esc(dml)} | {f_df:.1f}%&rarr;{b_df:.1f}%]</span></div>
      </div>
    </div>
    """


def render_eventtemp_task_purpose_html(ev_id: str, ev: dict[str, Any], accent: str = "blue") -> str:
    """Render Competing ECOA + Role-Generic Collection/Seam Counter + 3-Col Bottom Strip on E1/E2/E3 backs."""
    _ = ev
    cfg: dict[str, dict[str, Any]] = {
        "E1_DAY1_VS_ADAPTED_CENTRAL": {
            "hdr_col": "#b45309",
            "ecoas": [
                ("ECOA 1: Day-1 Valley", "21st APC (K1 Floor)", "DEFEND", "MSR Bull Run keyholes from highway BPs (leaving saddles 0–17% watched) IOT destroy Blue vehicles frontally."),
                ("ECOA 2: Adapted Ridge", "21st APC (>400m Flank)", "BLOCK", ">18° flank ridges w/ shifted Kornets, UMZ mines & 214th Tank CATK IOT deny MBCT envelopment."),
            ],
            "blue": [
                ("MBCT Recon Sqdn", "NAI 306 / 311", "DETECT", "2nd REC & whether >18° saddles hold Kornets before H+15m branch call."),
                ("Recon sUAS Plt", "NAI 301 / 312", "CONFIRM", "211th APC >400m flank shifts & 214th Tank CATK staging w/ Ghost-X."),
                ("BDE EW / Engr", "TAI 4 / EW Nets", "LOCATE", "21st EW/Leer-3 & Prima CBR emitters IOT cue immediate HIMARS SEAD."),
                ("DS FA BN (155mm)", "TAI 1, 3, 4", "SUPPRESS", "wadi OPs w/ Excalibur & drop FASCAM across John Wayne/CATK outlets."),
                ("Enveloping ISV BN", "John Wayne Ridge", "ENVELOP", "east past DML once saddles clear IOT roll up Razish south shoulder."),
                ("Fixing ISV BN(s)", "K8 CHOD / K1 Mouth", "FIX", "Razish center lightly IOT hold BTRs in valley while ridges envelop high."),
            ],
            "strip": (
                "Mask whether Kornets & UMZ minelayers already pushed >400m onto John Wayne / Barasu shoulders.",
                "<strong>NAI 306 / 302</strong> vs <strong>NAI 301 / 312</strong> between H-01:30 &amp; H+15m.",
                "Empty saddles -> rapid ridge walk; Kornet shift -> Excalibur OP clear &amp; FASCAM <strong>TAI 1–4</strong>.",
            ),
        },
        "E2_OPT1_CENTRAL_VS_OPT2_WHALE": {
            "hdr_col": "#1d4ed8",
            "ecoas": [
                ("ECOA 1: Central Defense", "21st APC at K1 Razish", "DEFEND", "MSR Bull Run & Barasu approaches w/ 3x APC BNs & 214th Tank CATK IOT defeat Blue central corridor drive."),
                ("ECOA 2: Whale Hook", "21st APC at K4 Whale", "GUARD", "Whale Gap & Bitter Springs shoulders behind PL Handover IOT strip Blue recon & defeat southern hook."),
            ],
            "blue": [
                ("MBCT Recon Sqdn", "NAI 302 / 401", "DETECT", "weight of effort (Central keyholes vs Whale Guard) inside H-01:30–H+15m."),
                ("Recon sUAS Plt", "NAI 306 / 312", "OBSERVE", "saddles & Valley of Death for 214th Tank CATK staging or UMZ drops."),
                ("BDE EW / Engr", "TAI 4 / EAB ELINT", "DEGRADE", "Leer-3/21st FA fire-support net IOT strip OPFOR deep eyes before LD."),
                ("DS FA BN (155mm)", "TAI 1–4", "NEUTRALIZE", "whichever BTG defense unmasks first & seal CAR outlets w/ FASCAM."),
                ("Enveloping ISV BN", "Decisive Ridge Seam", "SEIZE", "dominant flank shoulder (John Wayne or Whale South) along 0–2% DF path."),
                ("Fixing ISV BN(s)", "Valley Choke", "FIX", "opposing valley choke IOT prevent OPFOR shifting reserves between K1 & K4."),
            ],
            "strip": (
                "Commit 21st APC main effort either at Central (K1) or Whale (K4) while hiding Leer-3 & 2S19M1.",
                "<strong>NAI 306 / 302</strong> (Central) vs <strong>NAI 312 / 401</strong> (Whale) in &le;90 min.",
                "Spot BTR NO-GO at John Wayne, call branch switch to S3, &amp; drop FASCAM in <strong>TAI 1–4</strong>.",
            ),
        },
        "E3_CAMPAIGN_DEFENSE_VS_24TK_ATK": {
            "hdr_col": "#b91c1c",
            "ecoas": [
                ("ECOA 1: Whale Defense", "21st APC at K4", "RETAIN", "Whale Gap shoulders & Bitter Springs covered wadi IOT delay Blue south advance through D+2."),
                ("ECOA 2: 24th Tk Attack", "24th Tank at K1", "PENETRATE", "Central Corridor in 15-min T-90M/BMP-3M waves IOT shatter consolidating Blue forces & seize Barasu."),
            ],
            "blue": [
                ("MBCT Recon Sqdn", "NAI 210 / 312", "DETECT", "24th Tank march columns vs 21st APC static BPs IOT trigger DP-C2B early."),
                ("Recon sUAS Plt", "NAI 209 / 302", "TRACK", "T-90M assault spacing & 2S19 H-60 prep fires IOT cue ridge ambushes."),
                ("BDE EW / Engr", "TAI 4 / SEAD", "STRIP", "24th EW & Tunguska SHORAD IOT keep Javelin/HIMARS kill chain open."),
                ("DS FA BN (155mm)", "TAI 1–3 (FASCAM)", "INTERDICT", "K1 defile exits & 24th FA batteries IOT stall heavy tank momentum."),
                ("Ambush ISV BN(s)", ">18° Ridge SBF", "AMBUSH", "T-90M/BMP-3M flank columns w/ Javelins from defilade ridge positions."),
                ("Flank ISV BN", "Granite / K4 Flank", "CONTAIN", "valley floor leakage & hold shoulders until 24th Tank culminates (<55%)."),
            ],
            "strip": (
                "Hold Whale south w/ 21st APC OR launch T-90M/BMP-3M spoiling waves west out of K1.",
                "<strong>NAI 312 / 402</strong> (Whale static) vs <strong>NAI 210 / 302</strong> (T-90M columns &amp; H-60 prep).",
                "Trigger DP-C2B ambush: FASCAM K1 defiles in <strong>TAI 1–3</strong> &amp; stack ridge Javelins.",
            ),
        },
    }
    c = cfg.get(ev_id, cfg["E2_OPT1_CENTRAL_VS_OPT2_WHALE"])
    ecoa_rows = "".join(_tp_row_html(u, r, v, t, faction="OPFOR") for u, r, v, t in c["ecoas"])
    blue_rows = "".join(_tp_row_html(u, r, v, t, faction="BLUE") for u, r, v, t in c["blue"])
    st0, st1, st2 = c["strip"]
    return f"""
    <div class="ev-tp-box" style="border-left-color:{c['hdr_col']};">
      <div class="tt-subhdr" style="color:#991b1b;">COMPETING OPFOR TASK &amp; PURPOSE (ECOA 1 vs ECOA 2)</div>
      <table class="tbl-tp-wrap">
        <thead><tr><th>OPFOR COA</th><th>Focus</th><th>Task &amp; Purpose (FM 3-90 IOT)</th></tr></thead>
        <tbody>{ecoa_rows}</tbody>
      </table>
      <div class="tt-subhdr" style="color:#1e3a8a;margin-top:0.9mm;">81st MBCT ROLE-GENERIC COLLECTION, FIRES &amp; SEAM COUNTERS (NAI &rarr; TAI)</div>
      <table class="tbl-tp-wrap">
        <thead><tr><th>MBCT Capability</th><th>NAIs / TAIs</th><th>Counter-Effect &amp; Purpose (FM 3-90 IOT)</th></tr></thead>
        <tbody>{blue_rows}</tbody>
      </table>
    </div>
    <div class="sowhat-strip-3 accent-{accent}" style="margin-top:auto;">
      <div class="sowhat-col"><strong>WHAT OPFOR IS HIDING:</strong> {st0}</div>
      <div class="sowhat-col"><strong>DECISIVE NAIs (&le;90M):</strong> {st1}</div>
      <div class="sowhat-col"><strong>BRANCH &amp; TAI FIRES:</strong> {st2}</div>
    </div>
    """


def render_p36_campaign_task_purpose_html(c3: dict[str, Any] | None = None) -> str:
    """Render compact 96-Hr Day-by-Day Threat-First OPFOR vs Role-Generic MBCT Seam Summary on P06."""
    sched = (c3 or {}).get("multi_echelon_campaign_schedule") or {}
    days = sched.get("days") or []
    if days:
        _concise_b = {
            "D+0": "Enveloping ISV BN + Recon Sqdn exploit south seam (0.84→0.91:1) while Fixing BN pins 212th/214th CAR & DS FA suppresses EW/FA/AD.",
            "D+1": "2x ISV BNs (Fix + Envelop) converge across >18° saddles (1.39→3.86:1) while CAR-Block BN ambushes 214th CAR & DS FA flips EW T2→T0.",
            "D+2": "2x ISV BNs interlock Javelin crossfire (1.53→5.62:1) while Flank BN channels 243rd Tank & DS FA drops RAAM + kills 24th EW/AD.",
            "D+3": "2x ISV BNs (Fix + Bypass, 1.77→2.85:1) envelop Granite (0% DF) while CAR-Block BN seals 124th CAR & DS FA kills towed 2A65/AD.",
        }
        phases = []
        for d in days:
            dc = str(d.get("day_code", ""))
            hw = str(d.get("hour_window", "")).replace(" to ", "–")
            red_btg = str(d.get("red_btg_label", ""))
            ew_e = d.get("ew_status_end") or {}
            ew_s = d.get("ew_status_start") or {}
            ew_tag = f"EW T{ew_s.get('ew_tier', 0)}→T{ew_e.get('ew_tier', 0)}" if ew_s.get("ew_tier") != ew_e.get("ew_tier") else f"EW T{ew_e.get('ew_tier', 0)}"
            b_core = _concise_b.get(dc, str(d.get("brigade_task_and_purpose", "")).replace(">18 deg", ">18°"))
            b_txt = f"[{ew_tag}] {b_core}"
            r_txt = f"{red_btg} ({float(d.get('red_start_slant_pct', 100)):.0f}→{float(d.get('red_end_slant_pct', 100)):.0f}%): {str(d.get('opfor_reserve_label', ''))}"
            phases.append((f"{dc} ({hw})", red_btg, "81st MBCT", r_txt, b_txt))
    else:
        phases = [
            ("D+0 Whale (H+0–24)", "21st APC", "81st MBCT", "21st APC guards K4 Whale Gap behind AT ditch/50m TRPs; 214th Tank behind PL Handover.", "Enveloping ISV BN + Recon bypass K4 south while DS FA suppresses 21st EW/FA/AD."),
            ("D+1 Central (H+24–48)", "21st APC", "81st MBCT", "21st APC shifts >400m onto wadis w/ Kornets/UMZ to block saddles & regain Central Axis.", "DS FA flips EW T2→T0 to unlock Excalibur while 2x ISV BNs converge across >18° saddles."),
            ("D+2 24th Tk (H+48–72)", "24th Tank", "81st MBCT", "24th Tank spoiling attack W through Central Corridor in 15-min T-90M/BMP-3M waves.", "3x ISV BNs ambush 241st/242nd/243rd Tank BNs w/ top-attack Javelins; DS FA drops RAAM & kills EW."),
            ("D+3 Granite (H+72–96)", "12th MTZD", "81st MBCT", "12th MTZD relief astride K6 Granite Pass (72% slant) w/ 124th Tank reserve.", "2x ISV BNs envelop K6 Granite (0% DF); M777A2 (+30s faster, EW T0) kills towed 2A65."),
        ]
    trs = []
    for p, ru, bu, r, b in phases:
        r_ico = milstd_icon_for_unit(ru, faction="OPFOR", width_px=13, height_px=11, block=False)
        b_ico = milstd_icon_for_unit(bu, faction="BLUE", width_px=13, height_px=11, block=False)
        trs.append(
            f"<tr><td><strong>{_esc(p)}</strong></td>"
            f"<td>{r_ico}{_esc(r)}</td>"
            f"<td>{b_ico}{_esc(b)}</td></tr>"
        )
    return f"""
    <div class="ev-tp-box" style="border-left-color:#1d4ed8;margin-top:1.2mm;">
      <div class="tt-subhdr" style="color:#1e3a8a;">96-HR DAY-BY-DAY OPFOR POSTURE &amp; ROLE-GENERIC MBCT SEAM SUMMARY</div>
      <table class="tbl-tp-wrap wrap-col2">
        <thead><tr><th>Day / Window</th><th>OPFOR BTG Posture &amp; Reserve</th><th>81st MBCT Role-Generic Seam Counter</th></tr></thead>
        <tbody>{''.join(trs)}</tbody>
      </table>
    </div>
    """


# ---------------------------------------------------------------------------
# NEW SHEET BACKS: S1 Whale Adapted, W2 Central Day-1, E1 EventTemp, W4 111th IFV, E3 EventTemp
# ---------------------------------------------------------------------------
def render_s1_whale_shift_so_what_html(w1: dict[str, Any]) -> str:
    f_df = float(w1["isv_exposure"]["frontal_df_exposure_pct"])
    b_df = float(w1["bypass_audit"]["bypass_df_exposure_pct"])
    adv_df = float((((w1.get("cmbs_audit") or {}).get("overwatch_bounding") or {}).get("blue_bypass_infiltration") or {}).get("ADVANCE", {}).get("effective_exposure_pct", b_df))
    dml = str(w1["isv_exposure"]["optimal_dml_mgrs"])
    return f"""
    <div class="sowhat-box red" style="margin-top:1.0mm;">
      <div class="sowhat-hdr">ECOA 2 BRANCH &mdash; FULL SOUTHERN COMMITMENT (ONLY IF OPFOR PULLS SOUTH OF SIBERIA)</div>
      <div style="font-size:8.1pt; line-height:1.15; color:#1e293b;">
        Unlike Sheet 10 (standard Central-Hedged D+0 where BTG Main Body holds Siberia/Razish), <strong>ECOA 2</strong> triggers only if <strong>NAI 312/402</strong> confirms 212th/213th APC &amp; 214th Tank commit south of Siberia into Bitter Springs (<strong>3.9% exp</strong> CATK wadi) &mdash; leaving <strong>Central Razish lightly screened</strong>. Strip southern stay-behind OPs (<strong>Alvord S Crag NU 5092 9444</strong> &amp; <strong>Whale S CRP NU 4836 9648</strong>), FASCAM the wadi mouth, take the <strong>{_esc(dml)}</strong> seam ({f_df:.1f}%&rarr;{b_df:.1f}% raw; <strong>{adv_df:.1f}% Adv</strong>), &amp; exploit north.
      </div>
    </div>
    """


def render_w2_playbook_left_html(w2: dict[str, Any]) -> str:
    pm = _pillar_map(w2)
    aa = float(pm.get("ANTI_ARMOR", {}).get("ratio", 1.82))
    isr = float(pm.get("ISR_UAS", {}).get("ratio", 2.54))
    f_df = float(w2["isv_exposure"]["frontal_df_exposure_pct"])
    b_df = float(w2["bypass_audit"]["bypass_df_exposure_pct"])
    dml = str(w2["isv_exposure"]["optimal_dml_mgrs"])
    cmbs = w2.get("cmbs_audit") or {}
    adv = ((cmbs.get("overwatch_bounding") or {}).get("blue_bypass_infiltration") or {}).get("ADVANCE") or {}
    adv_df = float(adv.get("effective_exposure_pct", b_df))
    th = (cmbs.get("thermal_standoff") or {}).get("summary") or {}
    red_th_km = float(th.get("red_range_m", 1500.0)) / 1000.0
    return f"""
    <div class="sowhat-box amber" style="margin-top:1.2mm;">
      <div class="sowhat-hdr">DAY-1 CENTRAL &amp; CMBS PHYSICS "SO WHAT?"</div>
      <ul class="sowhat-list">
        <li><strong>Unwatched Saddles ({f_df:.1f}%&rarr;{b_df:.1f}% | {adv_df:.1f}% Advance):</strong> Road-bound BTR-80As saturate MSR Bull Run starting {w2['isv_exposure']['first_df_exposure_s_km']:.1f} km past LD; dismount at <strong>{_esc(dml)}</strong> and bound over John Wayne/Barasu ridges almost unseen (avoid halting in 50m blind TRPs).</li>
        <li><strong>Thermal Standoff &amp; Smoke:</strong> Javelin CLU (<strong>2.5&ndash;4.0 km</strong>, 85% optical smoke penetration) &amp; Ghost-X (<strong>6&ndash;8 km</strong>) out-see 1st-gen BTR-80A thermals (<strong>{red_th_km:.1f} km</strong>) while holding <strong>{aa:.1f}:1</strong> AT &amp; <strong>{isr:.1f}:1</strong> ISR overmatch.</li>
        <li><strong>EW Kill Unlocks Precision &amp; Fractures OPFOR:</strong> Killing 21st EW restores ATAK (0%&rarr;100%) &amp; 4m Excalibur while isolating dispersed BTR subunits &gt;100m from HQ (84%&rarr;28% C2).</li>
      </ul>
    </div>
    """


def render_w2_playbook_right_html(w2: dict[str, Any]) -> str:
    cf = w2["rcp"]["counterfire"]
    r1 = _kc_row_html("kc-1", "1 BLIND", "21st EW/UAS & 2nd REC (NAI 303/311)", "21st EW/UAS", "Unlocks ATAK (0->100%), FBCB2 (40->100%), & 4m Excalibur while fracturing OPFOR C2 >100m (84%->28%).")
    r2 = _kc_row_html("kc-2", "2 SILENCE", "21st FA & 2511 Prima Radar (NAI 210)", "21st FA", f"M777A2 (+{cf['range_delta_km']} km edge) displaces {abs(cf['dwell_delta_s']):.0f}s slower than tracked 2S19s — fire 2-rd hip-shoots & kill radar first.")
    r3 = _kc_row_html("kc-3", "3 PIN", "211th/212th APC Keyholes (EA Razish)", "211th APC", "Fixing ISV BN shapes 211th/212th APC while 2 BNs walk John Wayne/Barasu >18° saddles using 4 km Javelin thermal standoff.")
    return f"""
    <div class="sowhat-box amber" style="margin-top:1.2mm; margin-bottom:1.0mm;">
      <div class="sowhat-hdr">DAY-1 CENTRAL KILL-CHAIN ORDER (BDE S2 &rarr; FSO)</div>
      <table class="tbl">
        <thead><tr><th>Priority</th><th>Target &amp; NAI</th><th>Required Effect &amp; CMBS Payoff ("So What?")</th></tr></thead>
        <tbody>{r1}{r2}{r3}</tbody>
      </table>
    </div>
    """


def render_e1_so_what_left_html(e1: dict[str, Any]) -> str:
    n_cnt = len(e1.get("active_nais", []))
    t_cnt = len(e1.get("tais", []))
    return f"""
    <div class="sowhat-box amber" style="margin-top:1.2mm;">
      <div class="sowhat-hdr">ADAPTATION DETECTION "SO WHAT?" &mdash; SPOTTING ENEMY VOTE IN &le;90 MIN</div>
      <ul class="sowhat-list">
        <li><strong>Watch the Saddles First ({n_cnt} NAIs &rarr; {t_cnt} Kill Boxes):</strong> Focus Ghost-X sUAS &amp; TLS on <strong>NAI 306 / 302</strong> (unwatched road-bound BTRs) vs <strong>NAI 301 / 312</strong> (&gt;400m flank shift &amp; CATK tank staging).</li>
        <li><strong>Decision Rule:</strong> Between <code>H-01:30 and H+15m</code>, empty saddles confirm Day-1 open ridges (execute John Wayne walk); early Kornet/UMZ tracks trigger FASCAM + Excalibur OP clearing in <code>TAI 1–4</code>.</li>
      </ul>
    </div>
    """


def render_e1_hptl_so_what_right_html(e1: dict[str, Any]) -> str:
    nogo = [t for t in e1.get("time_phase_lines", []) if t.get("status") == "BLOCKED_NO_GO"]
    nogo_mgrs = nogo[0]["mgrs"] if nogo else "NV 497 038"
    return f"""
    <div class="sowhat-box red" style="margin-top:2.2mm;">
      <div class="sowhat-hdr">HPTL &amp; NO-GO WINDOW "SO WHAT?" &mdash; TIMING THE FLANK SHIFT</div>
      <ul class="sowhat-list">
        <li><strong>Why #1 EW/Drones &amp; #2 Artillery Lead:</strong> Knocking out 21st EW (Leer-3/Orlan) &amp; 21st FA blinds OPFOR before their wadi OPs can cue 2S19M1 fire onto climbing infantry.</li>
        <li><strong>Why #3 Tank &amp; #4 Engineers Come Next:</strong> Interdicting 214th Tank CATK &amp; 21st Engr UMZ minelayers keeps John Wayne/Barasu bypass lanes open through D+2.</li>
        <li><strong>BTR-80A Stall Advantage ({_esc(nogo_mgrs)}):</strong> Wheeled 8x8 APCs stall on &gt;18&deg; grades where ISVs cross cleanly, buying a <strong>25–40 min head start</strong> before OPFOR shifts reserves by road.</li>
      </ul>
    </div>
    """


def render_w4_playbook_left_html(w4: dict[str, Any]) -> str:
    pm = _pillar_map(w4)
    aa = float(pm.get("ANTI_ARMOR", {}).get("ratio", 8.08))
    rcp = float(w4["rcp"]["overall_force_ratio"])
    f_df = float(w4["isv_exposure"]["frontal_df_exposure_pct"])
    b_df = float(w4["bypass_audit"]["bypass_df_exposure_pct"])
    dml = str(w4["isv_exposure"]["optimal_dml_mgrs"])
    cmbs = w4.get("cmbs_audit") or {}
    adv = ((cmbs.get("overwatch_bounding") or {}).get("blue_bypass_infiltration") or {}).get("ADVANCE") or {}
    adv_df = float(adv.get("effective_exposure_pct", b_df))
    th = (cmbs.get("thermal_standoff") or {}).get("summary") or {}
    red_th_km = float(th.get("red_range_m", 2500.0)) / 1000.0
    t_aud = w4.get("tempo_intercept_audit") or {}
    kh_lbl = str(t_aud.get("objective_keyhole_label") or "K8 CHOD >25° Crags")
    det_r = float(t_aud.get("detour_ratio", 0.98))
    return f"""
    <div class="sowhat-box red" style="margin-top:0.9mm;">
      <div class="sowhat-hdr">111th IFV &amp; NORTH-FLANK KEYHOLE "SO WHAT?"</div>
      <ul class="sowhat-list">
        <li><strong>North Flank onto {_esc(kh_lbl)} ({f_df:.1f}%&rarr;{b_df:.1f}% | {det_r:.2f}&times; Detour):</strong> 111th BMP-3Ms perch higher on <strong>14&ndash;23&deg; rocky rims (+50&ndash;77 m elev, 352 m tight overwatch)</strong> vs 21st APC aprons; bound north via <strong>{_esc(dml)}</strong> onto &gt;25&deg; crags where 30x BMP-3M/T-90M cannot climb (<strong>{rcp:.1f}:1</strong> Blue, <strong>{adv_df:.1f}%</strong> Adv DF).</li>
        <li><strong>Passive Javelin vs LWR / Arena APS:</strong> Laser designators trip T-90M/BMP-3M Shtora IR smoke + 25m reverse (82% lock break), and flat AT hits 65% APS intercept; passive <strong>Javelin top-attack</strong> triggers zero LWR &amp; bypasses Arena APS at <strong>95%</strong> (<strong>{aa:.1f}:1</strong> AT edge).</li>
        <li><strong>Thermal Standoff (+1.5 to +5.5 km):</strong> Javelin CLU (4.0 km) &amp; Ghost-X (8.0 km) out-see BMP-3M thermals (<strong>{red_th_km:.1f} km</strong>) cleanly through optical smoke (85%).</li>
      </ul>
    </div>
    """


def render_w4_playbook_right_html(w4: dict[str, Any]) -> str:
    cf = w4["rcp"]["counterfire"]
    cmbs = w4.get("cmbs_audit") or {}
    uav = cmbs.get("uav_shorad") or {}
    sh_act = round(100.0 * float((uav.get("blue_point_50m_active_shorad") or {}).get("shorad_attrition_prob", 0.26)))
    sh_post = round(100.0 * float((uav.get("blue_point_50m_post_sead") or {}).get("shorad_attrition_prob", 0.054)))
    r1 = _kc_row_html("kc-1", "1 STRIP", "111th EW/UAS & Pantsir/SA-17", "111th EW/UAS", f"Unlocks ATAK (0->100%) & 4m Excalibur, fractures OPFOR C2 >100m (84%->28%), & cuts Ghost-X SHORAD risk ({sh_act}%->{sh_post}%).")
    r2 = _kc_row_html("kc-2", "2 COUNTER", "111th 2S19M1 & Radar", "111th FA", f"M777A2 shoots +{cf['range_delta_km']} km farther but packs up {abs(cf['dwell_delta_s']):.0f}s slower — fire quick 2-rd hip-shoots.")
    r3 = _kc_row_html("kc-3", "3 TRAP", "111th T-90M CATK + BMP-3M", "111th TK", "FASCAM Razish exits & destroy T-90M/BMP-3Ms w/ passive Javelin top-attack (95% APS bypass, zero LWR).")
    return f"""
    <div class="sowhat-box red" style="margin-top:1.2mm; margin-bottom:1.0mm;">
      <div class="sowhat-hdr">111th TRACKED IFV DEFEAT SEQUENCE (BDE S2 &rarr; FSO)</div>
      <table class="tbl">
        <thead><tr><th>Priority</th><th>Target &amp; Location</th><th>Required Effect &amp; CMBS Payoff ("So What?")</th></tr></thead>
        <tbody>{r1}{r2}{r3}</tbody>
      </table>
    </div>
    """


def render_e3_so_what_left_html(e3: dict[str, Any]) -> str:
    n_cnt = len(e3.get("active_nais", []))
    t_cnt = len(e3.get("tais", []))
    return f"""
    <div class="sowhat-box red" style="margin-top:1.2mm;">
      <div class="sowhat-hdr">CAMPAIGN BRANCH SYNC "SO WHAT?" &mdash; WHALE DEFENSE vs 24th TANK ATTACK</div>
      <ul class="sowhat-list">
        <li><strong>Catch Tank Columns Early ({n_cnt} NAIs &rarr; {t_cnt} Kill Boxes):</strong> Task TLS &amp; Ghost-X onto <strong>NAI 312 / 402</strong> (21st APC Whale defense) vs <strong>NAI 210 / 302</strong> (24th Tank west-bound spoiling columns &amp; H-60 arty prep).</li>
        <li><strong>Decision Rule:</strong> If heavy armor unmasks before <code>H+15m</code>, pause valley exposure, emplacing 155mm FASCAM across CAR outlets in <code>TAI 1–3</code> and firing ridge Javelin ambushes.</li>
      </ul>
    </div>
    """


def render_e3_hptl_so_what_right_html(e3: dict[str, Any]) -> str:
    nogo = [t for t in e3.get("time_phase_lines", []) if t.get("status") == "BLOCKED_NO_GO"]
    nogo_mgrs = nogo[0]["mgrs"] if nogo else "NV 497 038"
    return f"""
    <div class="sowhat-box amber" style="margin-top:2.2mm;">
      <div class="sowhat-hdr">COUNTER-TANK HPTL &amp; APS "SO WHAT?" &mdash; BREAKING THE SPOILING ATTACK</div>
      <ul class="sowhat-list">
        <li><strong>Blind the Breach Prep (#1 EW &amp; #2 FA):</strong> Killing 24th EW unlocks 4m Excalibur &amp; fractures OPFOR C2 &gt;100m (84%&rarr;28%), breaking 15-min artillery-to-tank wave handoffs.</li>
        <li><strong>Defeat T-90M LWR/Arena APS (#3 CAR):</strong> Fire passive Javelin top-attack from &gt;18&deg; micro-crests (95% APS bypass, zero LWR trigger vs 82% laser smoke break &amp; 65% flat-AT intercept).</li>
        <li><strong>Wheeled Escort Bottleneck ({_esc(nogo_mgrs)}):</strong> Wheeled APCs/support stall on &gt;18&deg; John Wayne grades, stripping infantry cover off advancing T-90Ms.</li>
      </ul>
    </div>
    """


def render_cover_story_flow_html() -> str:
    """Render horizontal 6-Act BN S2/S3 Campaign Progression Flowchart for Cover P01."""
    acts = [
        ("blue", "ACT 0 · PRE-LD", "SH 1–8 (P01–P16)", "DOCTEMPs, 96-Hr, N. March/Marey/Doors (Sh 4–5), T+0&rarr;T+4 (Sh 6–7) &amp; E2 (Sh 8)."),
        ("red", "PH 1 · ECOA 2 / D+0", "SH 9–11 (P17–P22)", "ECOA 2 Whale (W1/S1) &amp; ECOA 1 D+0 Guard Hinge (M3)."),
        ("amber", "PH 2 · ECOA 1 (MLCOA)", "SH 12–16 (P23–P32)", "ECOA 1 Day-1 (W2/M1) &rarr; E1 Trigger &rarr; Day-2 (W3/M2)."),
        ("violet", "PH 3 · ECOA 3 (MDCOA)", "SH 17–18 (P33–P36)", "ECOA 2 vs 3 Trigger (E3) &rarr; 24th Tank CATK (L3)."),
        ("emerald", "PH 4 · ECOA 4 (SEQ)", "SH 19–20 (P37–P40)", "ECOA 4 Sequel: Granite Ridge (W5) &rarr; 12th MTZD (L2)."),
        ("slate dashed", "APPX · ECOA 1-IFV", "SH 21–22 (P41–P44)", "ECOA 1-IFV Variant: 111th BMP-3M Overmatch (W4/L1)."),
    ]
    nodes = []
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
        '  <div class="story-flow-hdr">CHRONOLOGICAL 6-ACT BN S2 / S3 CAMPAIGN PROGRESSION (HOW TO READ THIS BOOK SHEET-BY-SHEET)</div>'
        f'  <div class="story-flow-row">{"".join(nodes)}</div>'
        '</div>'
    )


def render_m3_guard_audit_html(w1: dict[str, Any], s_m3: dict[str, Any]) -> str:
    """Render Top-Right Security Zone Audit + Bypass Proof for M3 Whale Guard Back Page."""
    f_df = float(w1["isv_exposure"]["frontal_df_exposure_pct"])
    b_df = float(w1["bypass_audit"]["bypass_df_exposure_pct"])
    adv_df = float((((w1.get("cmbs_audit") or {}).get("overwatch_bounding") or {}).get("blue_bypass_infiltration") or {}).get("ADVANCE", {}).get("effective_exposure_pct", b_df))
    dml = str(w1["isv_exposure"]["optimal_dml_mgrs"])
    b_len = float(w1["bypass_audit"]["bypass_length_km"])
    bn_sl = w1.get("bn_shaping_slice") or {}
    bn_r = float(bn_sl.get("force_ratio", 0.92))
    bn_org = float(bn_sl.get("organic_bn_only_ratio", 1.71))
    layers = [
        ("1. Deep Eye", "2nd REC + Stay-Behind", "Langford Rim 755m crag (NU 4044 9696, 5/5 LOS) & Alvord S (NU 5092 9444) spot Blue LD <30m."),
        ("2. Whale Guard", "211th APC (+Engr & AT)", "Delay at K4 Whale Gap fwd of AT ditch & 50m blind TRPs (stays south of N 3900)."),
        ("3. Central Hinge", "212th/213th APC + FA/TOC", "Hedged north on Siberia/John Wayne/Razish (N 3906–3911); 2S19 ranges Whale at 15.9 km."),
        ("4. Dual-Axis CAR", "214th Tank (+) (N 3906)", "Poised on Barasu Hinge (12.4 km covered axis, 16.3% exp) to hit Razish OR Whale."),
    ]
    l_rows = "".join(
        f"<tr><td><strong>{_esc(l)}</strong></td><td>{_esc(u)}</td><td>{_esc(e)}</td></tr>"
        for l, u, e in layers
    )
    return f"""
    <div style="display:flex;flex-direction:column;gap:0.9mm;flex:1;min-height:0;">
      <div class="kpi-strip" style="grid-template-columns:1fr 1fr;">
        <div class="kpi red"><div class="kpi-lbl">K4 Whale Frontal Risk</div><div class="kpi-val">{f_df:.1f}% EXPOSED</div></div>
        <div class="kpi emerald"><div class="kpi-lbl">K4 &gt;18&deg; Seam ({_esc(dml)})</div><div class="kpi-val">{b_df:.1f}% ({adv_df:.1f}% Adv)</div></div>
      </div>
      <table class="tbl-compact">
        <thead><tr><th>Security Layer</th><th>Assigned OPFOR Element</th><th>Most Common NTC D+0 Picture (Central-Hedged)</th></tr></thead>
        <tbody>{l_rows}</tbody>
      </table>
      <div class="sowhat-box red" style="margin-top:auto;">
        <div class="sowhat-hdr">MOST COMMON NTC D+0 PICTURE &mdash; WHALE GUARD + CENTRAL HINGE ({bn_r:.2f}:1 | {bn_org:.1f}:1 ORG)</div>
        <ul class="sowhat-list">
          <li><strong>Why Main Body Stays North:</strong> Blackhorse holds 212th/213th/214th/FA/TOC north of Bitter Springs on <strong>Siberia / John Wayne</strong> so it protects K1 Razish while 2S19M1 still fires into Whale (15.9 km).</li>
          <li><strong>Exploit K4 Seam ({b_len:.1f} km):</strong> Strip <strong>Langford Rim crag (NU 4044 9696)</strong> under darkness first, then 1&times; ISV BN fixes 211th via <code>{_esc(dml)}</code> ({adv_df:.1f}% Adv) before 214th pivots south; if NAI 312/402 spots Main Body south, flip to <strong>Sheet 11 (ECOA 2)</strong>.</li>
        </ul>
      </div>
    </div>
    """


def render_l1_ifv_overmatch_right_html(w4: dict[str, Any]) -> str:
    """Render Top-Right Force Ratio & Crag Javelin Audit for Appendix A2 (111th BMP-3M Close Fight)."""
    f_df = float(w4["isv_exposure"]["frontal_df_exposure_pct"])
    b_df = float(w4["bypass_audit"]["bypass_df_exposure_pct"])
    adv_df = float((((w4.get("cmbs_audit") or {}).get("overwatch_bounding") or {}).get("blue_bypass_infiltration") or {}).get("ADVANCE", {}).get("effective_exposure_pct", b_df))
    dml = str(w4["isv_exposure"]["optimal_dml_mgrs"])
    rcp = float(w4["rcp"]["overall_force_ratio"])
    pm = _pillar_map(w4)
    aa = float(pm.get("ANTI_ARMOR", {}).get("ratio", 8.1))
    cf = w4["rcp"]["counterfire"]
    p_rows = []
    for p in w4["rcp"]["pillars"]:
        lbl_badge, cls = human_edge_badge(p["advantage"], p["blue_wcp"])
        bal = human_ratio_label(p["blue_wcp"], p["red_wcp"], p["ratio"])
        pname = human_pillar_name(p["pillar"])
        p_rows.append(
            f"<tr><td><strong>{_esc(pname)}</strong></td>"
            f"<td>{render_tug_bar_html(p['blue_wcp'], p['red_wcp'])}</td>"
            f"<td><strong>{_esc(bal)}</strong></td>"
            f"<td><span class='tag {cls}'>{_esc(lbl_badge)}</span></td></tr>"
        )
    return f"""
    <div style="display:flex;flex-direction:column;gap:0.9mm;flex:1;min-height:0;">
      <div class="kpi-strip" style="grid-template-columns:1fr 1fr;">
        <div class="kpi"><div class="kpi-lbl">MBCT vs 111th IFV Overall</div><div class="kpi-val">Blue {rcp:.1f} : 1 ({aa:.1f} : 1 AT)</div></div>
        <div class="kpi emerald"><div class="kpi-lbl">K1 Floor vs &gt;25&deg; Crags</div><div class="kpi-val">{f_df:.1f}% &rarr; {b_df:.1f}% ({adv_df:.1f}% Adv)</div></div>
      </div>
      <table class="tbl-compact">
        <thead><tr><th>Warfighting Area</th><th>Blue : Red</th><th>Balance</th><th>Edge</th></tr></thead>
        <tbody>{''.join(p_rows)}</tbody>
      </table>
      <div class="sowhat-box amber" style="margin-top:auto;">
        <div class="sowhat-hdr">BMP-3M CLOSE-FIGHT &amp; APS "SO WHAT?" &mdash; KILL FROM &gt;25&deg; CRAGS</div>
        <ul class="sowhat-list">
          <li><strong>Top-Attack Javelins ({aa:.1f}:1 AT):</strong> 111th climbs <strong>14&ndash;23&deg; rocky rims (+50&ndash;77 m, 352 m overwatch)</strong>; ascend at <code>{_esc(dml)}</code> onto &gt;25&deg; crags where passive Javelins (4 km vs 2.5 km thermal) bypass Arena APS (95%) with zero LWR trigger.</li>
          <li><strong>Strip EW/Pantsir + Hip-Shoot:</strong> Kill Zhitel/Pantsir to unlock 4m Excalibur &amp; keep Ghost-X below 33% abort; displace M777A2 &lt;90s vs tracked 2S19s.</li>
        </ul>
      </div>
    </div>
    """


# ---------------------------------------------------------------------------
# P07 & P08 (Sheet 4): Northern Approach March Event Template (Far North -> Barasu)
# ---------------------------------------------------------------------------
def _fmt_h_min(val: Any) -> str:
    if val is None:
        return "&mdash;"
    try:
        fv = float(val)
        if not math.isfinite(fv):
            return "&mdash;"
    except (TypeError, ValueError):
        return "&mdash;"
    sign = "-" if fv < 0 else "+"
    aval = int(round(abs(fv)))
    hh, mm = divmod(aval, 60)
    return f"H{sign}{hh}:{mm:02d}"


def _march_h0_stat(march_data: dict[str, Any], sc_key: str = "NTC_ECOA1") -> dict[str, Any]:
    """Return Main Contact column_stats_by_t row for scenario (samples razish_or_whale_contact_min under H+0:00 = FSE LD)."""
    meta = march_data.get("meta") or {}
    sc = (march_data.get("scenarios") or {}).get(sc_key) or {}
    sp = (sc.get("spacing") or {}).get("standard") or {}
    cs = sp.get("column_stats_by_t") or []
    if not isinstance(cs, list) or not cs:
        return {}
    t_range = meta.get("t_min_range") or [-120, 480]
    t0_start = float(t_range[0])
    dt = float(meta.get("dt_min") or 2.0)
    c_min = float(sc.get("razish_or_whale_contact_min", 246.0 if "OPORD" in sc_key else 160.0) or 246.0)
    idx = max(0, min(len(cs) - 1, int(round((c_min - t0_start) / max(1.0, dt)))))
    return cs[idx] if isinstance(cs[idx], dict) else {}


def _march_peak_depth_km(march_data: dict[str, Any], sc_key: str) -> float:
    sp = (((march_data.get("scenarios") or {}).get(sc_key) or {}).get("spacing") or {}).get("standard") or {}
    cs = sp.get("column_stats_by_t") or []
    vals = [float(r.get("active_btg_stretch_km", 0.0) or 0.0) for r in cs if isinstance(r, dict)]
    return max(vals) if vals else (38.5 if "NTC" in sc_key else 54.6)


def render_p07_northern_march_right_html(march_data: dict[str, Any]) -> str:
    """Render Sheet 8 Front (P15) Right Column: TAA NORTH vs NTC Shoulder, 6-COA REA Stack & Defile Gates."""
    meta = march_data.get("meta") or {}
    scenarios = march_data.get("scenarios") or {}
    sc_ntc1 = scenarios.get("NTC_ECOA1") or {}
    sc_ntc2 = scenarios.get("NTC_ECOA2") or {}
    sc_ntc3 = scenarios.get("NTC_ECOA3") or {}
    sc_op1 = scenarios.get("OPORD_ECOA1") or {}
    sc_op1m = scenarios.get("OPORD_ECOA1_MOB") or {}
    sc_op2 = scenarios.get("OPORD_ECOA2") or {}
    sc_op3 = scenarios.get("OPORD_ECOA3") or {}

    op_warn = int(round(float(sc_op1.get("warning_lead_min", 244.0))))
    ntc_warn = int(round(float(sc_ntc1.get("warning_lead_min", 64.0))))
    warn_drop = int(round((1.0 - ntc_warn / max(1, op_warn)) * 100.0))
    ntc_fork = _fmt_h_min(sc_ntc1.get("barasu_fork_min", 48.0))
    op_fork = _fmt_h_min(sc_op1.get("barasu_fork_min", 136.0))
    ntc_c1 = _fmt_h_min(sc_ntc1.get("razish_or_whale_contact_min", 162.0))
    ntc_c2 = _fmt_h_min(sc_ntc2.get("razish_or_whale_contact_min", 138.0))
    ntc_c3 = _fmt_h_min(sc_ntc3.get("razish_or_whale_contact_min", 94.0))
    op_c1 = _fmt_h_min(sc_op1.get("razish_or_whale_contact_min", 248.0))
    op_c2 = _fmt_h_min(sc_op2.get("razish_or_whale_contact_min", 258.0))
    op_c3 = _fmt_h_min(sc_op3.get("razish_or_whale_contact_min", 138.0))
    ntc_peak = _march_peak_depth_km(march_data, "NTC_ECOA1")
    op_peak = _march_peak_depth_km(march_data, "OPORD_ECOA1")

    h0 = _march_h0_stat(march_data, "OPORD_ECOA1")
    h0_ntc = _march_h0_stat(march_data, "NTC_ECOA1")
    st_area = _march_stat_at_t(march_data, 320, "OPORD_ECOA1")
    st_mob = _march_stat_at_t(march_data, 320, "OPORD_ECOA1_MOB")
    tot_sys = int(meta.get("total_vehicles", 463))
    tot_gveh = int(meta.get("total_ground_vehicles", 414))
    lead_fr = float(h0.get("active_frontage_km", 3.4) or 3.4)
    act_dep = float(st_area.get("active_btg_stretch_km", h0.get("active_btg_stretch_km", 22.9)) or 22.9)
    inter_gap = float(st_area.get("main_to_2ech_km", h0.get("main_to_2ech_km", 11.8)) or 11.8)
    ntc_gap = float(h0_ntc.get("main_to_2ech_km", 11.8) or 11.8)
    dism_area = int(round(float(st_area.get("dismounted_squads", 81) or 81)))
    dism_mob = int(round(float(st_mob.get("dismounted_squads", 27) or 27)))
    rec_w = float(st_area.get("recon_spread_km", h0.get("recon_spread_km", 10.1)) or 10.1)
    n_ops = len(sc_op1.get("recon_ops") or []) or 7

    # Sum exact live DB counts into 5 clean echelon buckets
    units = march_data.get("units") or []
    buckets = {
        "RECON": [0, 0],
        "FSE_211": [0, 0],
        "MAIN_21": [0, 0],
        "CAR_214": [0, 0],
        "BTG_24": [0, 0],
    }
    for u in units:
        bid = str(u.get("bn_id", "")).upper()
        btg = str(u.get("btg_id", "")).upper()
        vc = int(u.get("veh_count", 0))
        gc = int(u["ground_veh_count"]) if u.get("ground_veh_count") is not None else vc
        if bid in ("BN_2_REC", "CO_21_REC"):
            k = "RECON"
        elif bid in ("BN_211_APC", "CO_21_EN_AT"):
            k = "FSE_211"
        elif bid == "BN_214_TK":
            k = "CAR_214"
        elif btg == "BTG_24_TANK" or bid.startswith("BN_24"):
            k = "BTG_24"
        else:
            k = "MAIN_21"
        buckets[k][0] += vc
        buckets[k][1] += gc

    ech_rows = [
        ("2nd REC BN + 21st Recon Co", f"{buckets['RECON'][0]} ({buckets['RECON'][1]}g)", f"{rec_w:.1f} km Foothill Fan ({n_ops} OPs, 20m DEM LOS/TPI)", "ADV 10/60 Bounding Screen"),
        ("211th APC BN + 21st Engr/AT", f"{buckets['FSE_211'][0]} ({buckets['FSE_211'][1]}g)", f"Area: {dism_area} sq EA CHOKE | Mob: {dism_mob} sq BP-1&rarr;BP-2", "PL FEBA + 1.5k TM-62M / UMZ"),
        ("212th/213th APC + FA/AD/EW", f"{buckets['MAIN_21'][0]} ({buckets['MAIN_21'][1]}g)", "Area: Hold | Mob: STRIKE POS 5.5&ndash;7k + Fwd SA-19", "92 DEM FA Bays &le;4.09&deg; (0 Det)"),
        ("214th Tank BN (CAR)", f"{buckets['CAR_214'][0]} ({buckets['CAR_214'][1]}g)", "School Bus / Bitter / Granite E Strike Coil", "CAR +28m Area / +14m Mob"),
        ("24th Tank BTG (2nd Echelon)", f"{buckets['BTG_24'][0]} ({buckets['BTG_24'][1]}g)", "0 2E rear dism &middot; 0 overshoots (Barasu/Granite)", f"DASH ({inter_gap:.1f}k E1 / 17.6k E2)"),
    ]
    ech_trs = "".join(
        f"<tr><td style='white-space:nowrap;'><strong>{_esc(n)}</strong></td>"
        f"<td style='white-space:nowrap;'>{sv}</td><td>{fp}</td><td>{reg}</td></tr>"
        for n, sv, fp, reg in ech_rows
    )

    # Defile Gates table (7 live gates from JSON using TAA NORTH / OPORD_ECOA1 timings)
    gates = march_data.get("defile_gates") or []
    gate_trs = []
    for g in gates[:7]:
        gname = str(g.get("name", g.get("short", "Gate"))).replace(" (200m)", "")
        mgrs = str(g.get("mgrs", "--"))
        wm = int(round(float(g.get("width_m", 400.0))))
        comp = float(g.get("compression_ratio", 1.0) or 1.0)
        st_map = g.get("scenario_timings") or {}
        tm = st_map.get("OPORD_ECOA1") or st_map.get("NTC_ECOA1") or {}
        if tm.get("head_t") is None and "WHALE" in gname.upper():
            tm = st_map.get("OPORD_ECOA2") or st_map.get("NTC_ECOA2") or {}
        ht = _fmt_h_min(tm.get("head_t"))
        tt = _fmt_h_min(tm.get("tail_t"))
        bnp = tm.get("bn_pass_min")
        bnp_s = f"{int(round(float(bnp)))} min" if isinstance(bnp, (int, float)) and math.isfinite(float(bnp)) else "&mdash;"
        is_tight = wm <= 220
        if is_tight:
            cue = "<span class='tag red'>HPTL / TAI Squeeze</span>"
            row_bg = " style='background:#fef2f2;'"
            w_tag = f"<strong style='color:#991b1b;'>{wm}m</strong>"
            c_tag = f"<strong style='color:#991b1b;'>{comp:.1f}&times;</strong>"
        elif "BARASU" in gname.upper() or "SIBERIA" in gname.upper():
            cue = "<span class='tag amber'>COA 1/2/3 Fork</span>"
            row_bg = ""
            w_tag = f"{wm}m"
            c_tag = f"{comp:.1f}&times;"
        else:
            cue = "<span class='tag blue'>Main Contact</span>"
            row_bg = ""
            w_tag = f"{wm}m"
            c_tag = f"{comp:.1f}&times;"
        gate_trs.append(
            f"<tr{row_bg}><td style='white-space:nowrap;'><strong>{_esc(gname)}</strong></td>"
            f"<td class='mono' style='white-space:nowrap;'>{_esc(mgrs)}</td>"
            f"<td>{w_tag}</td><td>{c_tag}</td>"
            f"<td class='mono' style='white-space:nowrap;'>{ht}&rarr;{tt}</td>"
            f"<td style='white-space:nowrap;'>{bnp_s}</td><td>{cue}</td></tr>"
        )

    return f"""
    <div style="display:flex;flex-direction:column;gap:1.4mm;height:100%;min-height:0;">
      <div class="card-shaded amber" style="flex-shrink:0;padding:1.2mm 1.7mm;">
        <h2>1. TAA NORTH (11S NV 435 341) vs. NTC Shoulder AA (&minus;{warn_drop}% Warning &middot; 6-COA Matrix)</h2>
        <table class="tbl-compact">
          <thead>
            <tr><th style="width:20%;">Timeline / Metric</th><th style="width:30%;">TAA NORTH (11S NV 435 341)</th><th style="width:28%;">NTC Shoulder AA (Game-ism)</th><th style="width:22%;">S2 Operational Delta</th></tr>
          </thead>
          <tbody>
            <tr><td><strong>Staging / Route</strong></td><td>TAA NORTH &rarr; Leach Lake &rarr; Gap</td><td>Alpha/Barasu East Box Shoulder</td><td><strong style="color:#991b1b;">Skips PL PENELOPE Gap</strong></td></tr>
            <tr><td><strong>Warning Lead</strong></td><td><strong>{op_warn} min</strong> (K1) &middot; 254m (K4) &middot; 134m (K6)</td><td><strong>{ntc_warn} min</strong> (K1) &middot; 22m (K4) &middot; 15m (K6)</td><td><span class="tag red">&minus;{warn_drop}% Reaction Window</span></td></tr>
            <tr><td><strong>Barasu Fork</strong></td><td>{op_fork} (K1/K6) &middot; H+2:02 (K4)</td><td>{ntc_fork} (K1) &middot; H+0:18 (K6)</td><td>Call COA 1A/1B, 2A/2B, 3A/3B</td></tr>
            <tr><td><strong>Main Contact</strong></td><td>{op_c1} (K1) &middot; {op_c2} (K4) &middot; {op_c3} (K6)</td><td>{ntc_c1} (K1) &middot; {ntc_c2} (K4) &middot; {ntc_c3} (K6)</td><td>Mobile triggers 3&ndash;8m faster</td></tr>
            <tr><td><strong>Peak / 2E Gap</strong></td><td>{op_peak:.1f} km ({inter_gap:.1f}k E1 &middot; 17.6k E2)</td><td>{ntc_peak:.1f} km ({ntc_gap:.1f}k gap)</td><td>0 overshoots &middot; 0 2E dism</td></tr>
          </tbody>
        </table>
      </div>

      <div class="card red" style="flex-shrink:0;padding:1.2mm 1.7mm;">
        <h2>2. Main Contact ({op_c1} Post-LD) Live 2D REA Stack ({tot_sys} Sys, {tot_gveh}g | Area vs Mobile)</h2>
        <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:1.0mm;margin-bottom:1.0mm;">
          <div class="kpi emerald" style="padding:0.6mm 1.0mm;"><div class="kpi-lbl">Lead Frontage</div><div class="kpi-val" style="font-size:9.6pt;">{lead_fr:.1f} km</div></div>
          <div class="kpi red" style="padding:0.6mm 1.0mm;"><div class="kpi-lbl">Settled Depth</div><div class="kpi-val" style="font-size:9.6pt;">{act_dep:.1f} km</div></div>
          <div class="kpi amber" style="padding:0.6mm 1.0mm;"><div class="kpi-lbl">1E&rarr;2E Gap</div><div class="kpi-val" style="font-size:9.6pt;">{inter_gap:.1f} km (0 ovr)</div></div>
          <div class="kpi" style="padding:0.6mm 1.0mm;"><div class="kpi-lbl">Area / Mob Dism</div><div class="kpi-val" style="font-size:9.6pt;">{dism_area} Area &middot; {dism_mob} Mob</div></div>
        </div>
        <table class="tbl-compact">
          <thead>
            <tr><th style="width:26%;">OPFOR Echelon Stack</th><th style="width:12%;">Sys (Veh)</th><th style="width:33%;">Area vs Mobile Physical Footprint</th><th style="width:29%;">REA / Posture Signature</th></tr>
          </thead>
          <tbody>{ech_trs}</tbody>
        </table>
      </div>

      <div class="card" style="flex-shrink:0;padding:1.2mm 1.7mm;">
        <h2>3. &lt;200m Defile Bottlenecks &amp; Accordion Compression Gates (24m Safe Gap Floor)</h2>
        <table class="tbl-compact">
          <thead>
            <tr><th>Defile / Gate</th><th>MGRS (NAD83)</th><th>Width</th><th>Comp.</th><th>TAA Head&rarr;Tail</th><th>BN Pass</th><th>Fires / S2 Cue</th></tr>
          </thead>
          <tbody>{''.join(gate_trs)}</tbody>
        </table>
      </div>

      <div class="card-shaded blue" style="flex-shrink:0;padding:1.15mm 1.7mm;">
        <h2>4. Off-Axis Enabler PAAs (&le;4.09&deg;), CAR Coil &amp; 6-COA Posture Matrix</h2>
        <table class="tbl-compact">
          <thead>
            <tr><th style="width:24%;">Off-Axis Site / Unit</th><th style="width:27%;">DEM-Flat Pocket (92 Bays &le;4.09&deg;)</th><th style="width:23%;">v22.1 Peel / Trigger Window</th><th style="width:26%;">S2 Counter-Fires / NAI Cue</th></tr>
          </thead>
          <tbody>
            <tr><td><strong>21st / 251st FA BN</strong></td><td>PAA-5 Leach &rarr; PAA-1/2/3 (Re-ech Mob)</td><td>Bnd 1 H+1:04; Bnd 2 H+2:34&ndash;3:12 / 4:32</td><td>92 DEM bays &le;4.09&deg; (0 det); 90s scoot</td></tr>
            <tr><td><strong>21st AD &amp; EW Umbrella</strong></td><td>E Range / Siberia (+Fwd SA-19 &amp; Fwd CP)</td><td>Masked H+3:18&ndash;3:20 (Mob H+2:58)</td><td>SA-17/Leer-3 hide; strip pre-UAS</td></tr>
            <tr><td><strong>214th Tank BN (CAR)</strong></td><td>School Bus / Bitter / Granite E Coils</td><td>+28m Area (H+4:33) &middot; +14m Mob (H+4:19)</td><td>3 CATK axes across PL HANDOVER (Mob)</td></tr>
            <tr><td><strong>24th FA / AD (2nd Ech)</strong></td><td>Barasu South PAA-4 &amp; AD Hides</td><td>PAA-4 H+4:50 Area &middot; H+4:38 Mob</td><td>12&times; 2S19 + 4&times; Grad; cue NAI-1/4</td></tr>
          </tbody>
        </table>
        <div style="margin-top:0.75mm;font-size:8.0pt;line-height:1.16;color:#1e293b;">
          <strong>6-COA Matrix (3 Corridors &times; 2 Postures):</strong> <strong>COA 1A/1B</strong> (K1 Razish) &middot; <strong>COA 2A/2B</strong> (K4 Whale) &middot; <strong>COA 3A/3B</strong> (K6 Granite). <strong>Area:</strong> {dism_area} sq, EA CHOKE + PL FEBA + 1.5k TM-62M. <strong>Mobile:</strong> {dism_mob} sq 211th delay (BP-1&rarr;BP-2) + 212th/213th STRIKE POS &amp; 214th CAR (5.5&ndash;7.0k deep) converging via 3 CATK axes across PL HANDOVER into EA STRIKE TRAP + UMZ turning.
        </div>
      </div>

      <div class="sowhat-box amber" style="margin-top:auto;">
        <div class="sowhat-hdr">TAA NORTH (11S NV 435 341) &rarr; PL PENELOPE GAP vs. NTC SHOULDER (&minus;{warn_drop}% WARNING)</div>
        <ul class="sowhat-list">
          <li><strong>PL PENELOPE Central Gap (N 3925):</strong> Columns uncoil from 14 DEM-flat pads (&le;5.3&deg;) in <strong>TAA NORTH (11S NV 435 341)</strong> through Leach Lake &amp; the 1.6&deg; Central Gap, yielding <strong>{op_warn}m</strong> (K1), <strong>254m</strong> (K4), or <strong>134m</strong> (K6 Granite) NAI warning.</li>
          <li><strong>NTC Shoulder AA Game-ism (&minus;{warn_drop}% Warning):</strong> Live NTC staging east on Alpha/Barasu collapses K1 warning <strong>{op_warn}m &rarr; {ntc_warn}m</strong> (Hit {ntc_c1} vs {op_c1}; K6 {ntc_c3}) &mdash; pre-position UAS/TLS over Alpha/Bravo &amp; Barasu before H+0:30.</li>
        </ul>
      </div>
    </div>
    """


def render_p08_northern_march_back_html(
    march_data: dict[str, Any],
    rulers_uri: str,
) -> str:
    """Render Sheet 4 Back (P08): Dedicated Large Column Rulers (~40%) + Big-Font 10-Row BN Timing Matrix & Barasu Fork."""
    meta = march_data.get("meta") or {}
    units = march_data.get("units") or []
    sc_op1 = (march_data.get("scenarios") or {}).get("OPORD_ECOA1") or {}
    sc_op2 = (march_data.get("scenarios") or {}).get("OPORD_ECOA2") or {}
    sc_ntc1 = (march_data.get("scenarios") or {}).get("NTC_ECOA1") or {}
    sp1 = (sc_op1.get("spacing") or {}).get("standard") or {}
    sp2 = (sc_op2.get("spacing") or {}).get("standard") or {}
    bn_t1 = sp1.get("bn_gate_timings") or {}
    bn_t2 = sp2.get("bn_gate_timings") or {}
    h0 = _march_h0_stat(march_data, "OPORD_ECOA1")
    h0_e2 = _march_h0_stat(march_data, "OPORD_ECOA2")

    op_warn = int(round(float(sc_op1.get("warning_lead_min", 156.0))))
    ntc_warn = int(round(float(sc_ntc1.get("warning_lead_min", 44.0))))
    warn_drop = int(round((1.0 - ntc_warn / max(1, op_warn)) * 100.0))

    tot_sys = int(meta.get("total_vehicles", 463))
    tot_gveh = int(meta.get("total_ground_vehicles", 414))
    n_serials = int(meta.get("serial_count", len(units)))
    lead_fr = float(h0.get("active_frontage_km", 4.2) or 4.2)
    inter_gap = float(h0.get("main_to_2ech_km", 14.1) or 14.1)
    dism_e1 = int(round(float(h0.get("dismounted_squads", 36) or 36)))
    dism_e2 = int(round(float(h0_e2.get("dismounted_squads", 45) or 45)))
    rec_w = float(h0.get("recon_spread_km", 7.8) or 7.8)
    n_ops = len(sc_op1.get("recon_ops") or []) or 7

    # 10 Disjoint Battalion/Echelon rows summing to exact 463 systems / 414 ground vehicles
    bn_groups: list[tuple[str, str, tuple[str, ...], str, str, str]] = [
        ("2nd REC BN (DTG)", "ADV 10/60 Fan", ("BN_2_REC",), "#0d9488", "1.9&times; (24m)", "4-layer foothill screen (BRM-3K thermal, Shtora IR) + masked CHOD / Crash / John Wayne OPs"),
        ("21st Recon Co & CSOP", "ADV 10/60 Fan", ("CO_21_REC",), "#0f766e", "1.9&times; (24m)", f"{rec_w:.1f} km Whale/Tiefort foothill screen (0 Bitter flat); lead BRDM-2 zero-smoke 95m reverse"),
        ("211th APC BN (FSE Lead)", "ASLT &rarr; Dismount", ("BN_211_APC",), "#dc2626", "1.9&times; (24m)", f"Hull-down BTR-80A carriers launch {dism_e1} INF/ATGM squads 500&ndash;900m forward into K1 Razish"),
        ("21st Engr & AT Reserve", "ASLT 15/50 Spt", ("CO_21_EN_AT",), "#b91c1c", "2.0&times; (24m)", "UMZ minelayers &amp; IMR-3M breachers + Kornet ATR anchoring Whale/Siberia flank"),
        ("212th APC BN (Main)", "ASLT &rarr; Dismount", ("BN_212_APC",), "#ea580c", "2.4&times; (24m)", "3 parallel Co pockets bounding via Granite into Razish / Bitter Springs w/ HC smoke TacAI"),
        ("21st FA & AD / EW Umbrella", "DASH &rarr; PAA Scoot", ("BN_21_FA", "BN_21_AD_EW"), "#d97706", "2.4&times; (24m)", "2S19M1 peels into N Granite / 781 Bowl PAAs (90s 4-bay scoot); SA-17/Leer-3 hide on E Range"),
        ("213th APC BN (Depth)", "ASLT 15/50", ("BN_213_APC",), "#e11d48", "2.4&times; (24m)", "Depth BTR-80A BN fanning 3 Co pockets across Barasu Basin &rarr; East Range / K1"),
        ("214th Tank BN (CAR)", "CAR Coil &rarr; Wedge", ("BN_214_TK",), "#7c3aed", "2.4&times; (24m)", "Coils off-axis in School Bus draw; LWR/Shtora IR auto-pop &amp; 25m reverse; surges H+28m"),
        ("24th Tank Maneuver (241/242/243)", "TAA &rarr; DASH 100/0", ("BN_241_TK", "BN_242_TK", "BN_243_TK"), "#1d4ed8", "2.4&times; (24m)", f"Coiled at 11S NV 435 341; pours south via PL PENELOPE Gap trailing {inter_gap:.1f} km behind 21st"),
        ("24th Mech + FA / AD / EN", "TAA &rarr; PAA / Dash", ("BN_24_MECH", "BN_24_SPT"), "#4338ca", "1.9&times; (24m)", "24th Mech reinforces Barasu; 24th 2S19M1/Grad &amp; SA-15 peel into Barasu South PAAs"),
    ]

    def _first_valid_t(bids: tuple[str, ...], tmap: dict[str, Any], field: str) -> str:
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
        t_ab = _first_valid_t(bids, bn_t1, "alpha_bravo")
        t_bar = _first_valid_t(bids, bn_t1, "barasu")
        t_gs = _first_valid_t(bids, bn_t1, "granite_siberia")
        c1 = _first_valid_t(bids, bn_t1, "contact")
        c2 = _first_valid_t(bids, bn_t2, "contact")
        t_rw = f"{c1} / {c2}" if (c1 != "—" or c2 != "—") else "—"
        sv_txt = f"{scnt} ({gcnt}g)" if scnt != gcnt else f"{scnt}"
        bn_trs.append(
            f"<tr>"
            f"<td style='white-space:nowrap;border-left:3pt solid {col};font-size:9.2pt;padding:0.9mm 1.5mm;'><strong>{_esc(lbl)}</strong></td>"
            f"<td style='white-space:nowrap;font-size:9.1pt;padding:0.9mm 1.4mm;'>{fmode}</td>"
            f"<td style='white-space:nowrap;text-align:center;font-size:9.2pt;padding:0.9mm 1.3mm;'><strong>{sv_txt}</strong></td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:9.1pt;padding:0.9mm 1.3mm;'>{l_std:.1f} / {l_disp:.1f}</td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:9.1pt;padding:0.9mm 1.3mm;'>{_esc(t_ab)}</td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:9.1pt;padding:0.9mm 1.3mm;'>{_esc(t_bar)}</td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:9.1pt;padding:0.9mm 1.3mm;'>{_esc(t_gs)}</td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:9.1pt;padding:0.9mm 1.3mm;'>{_esc(t_rw)}</td>"
            f"<td style='white-space:nowrap;text-align:center;color:#991b1b;font-weight:800;font-size:9.1pt;padding:0.9mm 1.3mm;'>{comp_s}</td>"
            f"<td style='font-size:9.1pt;padding:0.9mm 1.5mm;'>{pir_s}</td>"
            f"</tr>"
        )

    fork_rows = [
        ("NAI-1: Alpha/Bravo &amp; Barasu", "211th/212th APC + bridging turn SW onto MSR Granite (K6)", "Main APC/Engr bypass Granite &amp; turn S/SE toward Siberia", "25&ndash;35 min pre-K1"),
        ("NAI-2: Siberia Hinge &amp; E Range", "Recon screen only; 214th TK CAR coiled in School Bus draw", "&gt;30 APC/Tank + 214th wide wedge (1.5&ndash;2.2k) commit S", "18&ndash;25 min pre-K4"),
        ("NAI-3: 21st FA &amp; EW/AD PAAs", "FA peels into N Granite / 781 Bowl PAAs (6&ndash;10 km rear)", "FA peels into Bitter Springs / S Siberia covering Whale", "20&ndash;30 min pre-FSE"),
        ("NAI-4: 24th Tank Follow-On", f"Uncoils TAA NORTH; trails {inter_gap:.1f} km behind 21st via Gap", "Shifts east trail behind Siberia Hinge for Whale south", "35&ndash;55 min pre-2Ech"),
    ]
    fork_trs = "".join(
        f"<tr><td style='font-size:9.4pt;padding:1.05mm 1.6mm;'><strong>{n}</strong></td>"
        f"<td style='font-size:9.4pt;padding:1.05mm 1.6mm;'>{e1}</td>"
        f"<td style='font-size:9.4pt;padding:1.05mm 1.6mm;'>{e2}</td>"
        f"<td style='white-space:nowrap;font-weight:800;color:#6d28d9;font-size:9.4pt;padding:1.05mm 1.6mm;'>{ld}</td></tr>"
        for n, e1, e2, ld in fork_rows
    )

    return f"""
    <div style="display:flex;flex-direction:column;gap:2.0mm;height:100%;min-height:0;">
      <div class="card amber" style="height:95mm;flex-shrink:0;padding:1.4mm 1.8mm;">
        <h2 style="font-size:10.0pt;">True-Scale Horizontal Column Rulers &mdash; Dispersed (65.5 km) vs. Standard (38.9 km) vs. Defile Jam (14.7 km) [{tot_sys} Sys / {tot_gveh} Ground Veh]</h2>
        <div class="img-frame" style="padding:0.35mm;"><img src="{rulers_uri}" alt="True-Scale Horizontal Column Rulers"/></div>
      </div>

      <div class="card" style="flex:1;min-height:0;padding:1.4mm 1.8mm;overflow:hidden;">
        <h2 style="font-size:9.8pt;">10-Row Battalion &amp; Echelon March Timing Reference Matrix (TAA NORTH 11S NV 435 341 &mdash; {n_serials} DB Serials | {tot_sys} Sys / {tot_gveh} Ground Veh)</h2>
        <table class="tbl" style="font-size:9.2pt;">
          <thead>
            <tr>
              <th style="font-size:9.0pt;padding:1.0mm 1.5mm;">Battalion / Echelon</th>
              <th style="font-size:9.0pt;padding:1.0mm 1.4mm;">REA Posture</th>
              <th style="font-size:9.0pt;padding:1.0mm 1.3mm;text-align:center;">Sys (Veh)</th>
              <th style="font-size:9.0pt;padding:1.0mm 1.3mm;text-align:center;">Len Std/Disp</th>
              <th style="font-size:9.0pt;padding:1.0mm 1.3mm;text-align:center;">Alpha/Bravo</th>
              <th style="font-size:9.0pt;padding:1.0mm 1.3mm;text-align:center;">Barasu Fork</th>
              <th style="font-size:9.0pt;padding:1.0mm 1.3mm;text-align:center;">Granite/Sib.</th>
              <th style="font-size:9.0pt;padding:1.0mm 1.3mm;text-align:center;">Razish / Whale</th>
              <th style="font-size:9.0pt;padding:1.0mm 1.3mm;text-align:center;">Defile Comp.</th>
              <th style="font-size:9.0pt;padding:1.0mm 1.5mm;">PIR / NAI &amp; REA Collection Cue</th>
            </tr>
          </thead>
          <tbody>
            {''.join(bn_trs)}
            <tr style="background:#0f172a;color:#ffffff;font-weight:800;">
              <td colspan="2" style="color:#ffffff;border-color:#334155;font-size:9.2pt;padding:1.0mm 1.5mm;">TOTAL STACK ({n_serials} DB SERIALS)</td>
              <td style="text-align:center;color:#fde68a;border-color:#334155;font-size:9.2pt;padding:1.0mm 1.3mm;">{tot_sys} ({tot_gveh}g)</td>
              <td colspan="7" style="color:#e2e8f0;border-color:#334155;font-size:9.2pt;padding:1.0mm 1.5mm;">0.1 &rarr; {lead_fr:.1f} km Frontage &nbsp;|&nbsp; {op_warn}m TAA vs {ntc_warn}m NTC (&minus;{warn_drop}%) &nbsp;|&nbsp; {inter_gap:.1f} km 2Ech Gap &nbsp;|&nbsp; {dism_e1}&ndash;{dism_e2} Dismounts &nbsp;|&nbsp; {n_ops} Masked OPs &amp; 7 PAAs</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="card-shaded violet" style="flex-shrink:0;padding:1.3mm 1.8mm;">
        <h2 style="font-size:9.8pt;">Barasu / Siberia ECOA Fork Indicators &mdash; Distinguishing ECOA 1 (Central MLCOA) vs. ECOA 2 (Whale Southern Branch)</h2>
        <table class="tbl" style="font-size:9.4pt;">
          <thead>
            <tr>
              <th style="width:20%;font-size:9.2pt;padding:1.0mm 1.6mm;">Collection NAI</th>
              <th style="width:32%;font-size:9.2pt;padding:1.0mm 1.6mm;">ECOA 1: Central Corridor / Granite (MLCOA)</th>
              <th style="width:33%;font-size:9.2pt;padding:1.0mm 1.6mm;">ECOA 2: Whale Gap / Southern Branch</th>
              <th style="width:15%;font-size:9.2pt;padding:1.0mm 1.6mm;">S2 Decision Lead</th>
            </tr>
          </thead>
          <tbody>{fork_trs}</tbody>
        </table>
      </div>
    </div>
    """


# ---------------------------------------------------------------------------
# P09 (Sheet 5 Front): Dedicated Full-Page Dual-Scenario Marey Diagram (H-6:00 -> H+4:00)
# ---------------------------------------------------------------------------
def render_p09_dual_marey_full_html(
    march_data: dict[str, Any],
    marey_uri: str,
) -> str:
    """Render Sheet 9 Back (P18): Dedicated Full-Page Dual Marey (~72%) + Big 10.5-11.5pt 3-Column Execution Strip."""
    scenarios = march_data.get("scenarios") or {}
    sc_op1 = scenarios.get("OPORD_ECOA1") or {}
    sc_ntc1 = scenarios.get("NTC_ECOA1") or {}
    st_area = _march_stat_at_t(march_data, 320, "OPORD_ECOA1")
    st_mob = _march_stat_at_t(march_data, 320, "OPORD_ECOA1_MOB")

    op_warn = int(round(float(sc_op1.get("warning_lead_min", 244.0))))
    ntc_warn = int(round(float(sc_ntc1.get("warning_lead_min", 64.0))))
    warn_drop = int(round((1.0 - ntc_warn / max(1, op_warn)) * 100.0))
    inter_gap = float(st_area.get("main_to_2ech_km", 11.8) or 11.8)
    dism_area = int(round(float(st_area.get("dismounted_squads", 81) or 81)))
    dism_mob = int(round(float(st_mob.get("dismounted_squads", 27) or 27)))
    rec_w = float(st_area.get("recon_spread_km", 10.1) or 10.1)
    n_ops = len(sc_op1.get("recon_ops") or []) or 7

    return f"""
    <div style="display:flex;flex-direction:column;gap:2.2mm;height:100%;min-height:0;">
      <div class="card red" style="flex:1;min-height:0;padding:1.4mm 1.8mm;">
        <h2 style="font-size:10.5pt;">Dual-Scenario Marey Time-Space Diagram (H&minus;2:00 &rarr; H+8:00 | H+0:00 = 211th FSE LD) &mdash; Solid: TAA NORTH ({op_warn}m) vs. Dashed: NTC ({ntc_warn}m, &minus;{warn_drop}%)</h2>
        <div class="img-frame" style="padding:0.35mm;"><img src="{marey_uri}" alt="Dedicated Full-Page Dual-Scenario Marey Diagram"/></div>
      </div>

      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:2.2mm;height:62mm;flex-shrink:0;">
        <div class="card-shaded amber" style="padding:2.0mm 2.6mm;display:flex;flex-direction:column;justify-content:space-between;">
          <h2 style="font-size:10.6pt;margin-bottom:1.2mm;color:#92400e;">1. DEFILE ACCORDION SQUEEZE (1.9&ndash;2.4&times;)</h2>
          <div style="font-size:10.8pt;line-height:1.34;color:#0f172a;">
            <strong>Single-File Choke Dwell:</strong> Wide 3-company pre-battle pockets collapse to a <strong>24 m safe floor</strong> (9.2&ndash;9.5 km/h) inside <strong>Granite Gap, Alpha/Bravo &amp; K4 Whale</strong> &mdash; peaking at <strong>92&ndash;128 vehicles jammed</strong> across <strong>T+1&ndash;T+3</strong>.
          </div>
          <div style="margin-top:1.2mm;padding:1.1mm 1.8mm;background:#fffbeb;border:0.9pt solid #d97706;border-radius:3px;font-size:10.3pt;line-height:1.26;color:#78350f;">
            <strong>Fires Action:</strong> Drop <strong>4-hr FASCAM / DPICM</strong> on K6 Granite or Alpha Pass to clamp 21st APC upstream for a <strong>40 min breach halt</strong>.
          </div>
        </div>

        <div class="card-shaded blue" style="padding:2.0mm 2.6mm;display:flex;flex-direction:column;justify-content:space-between;">
          <h2 style="font-size:10.6pt;margin-bottom:1.2mm;color:#1e3a8a;">2. INTER-BTG {inter_gap:.1f} KM DEEP FIRES WINDOW</h2>
          <div style="font-size:10.8pt;line-height:1.34;color:#0f172a;">
            <strong>3-Corridor TAA vs. NTC Reality:</strong> TAA NORTH yields <strong>{op_warn}m</strong> (K1), <strong>254m</strong> (K4), or <strong>134m</strong> (K6 Granite) warning vs. <strong>{ntc_warn}m (&minus;{warn_drop}%)</strong> from NTC East Shoulder &mdash; <strong>0 overshoots</strong>, <strong>0 2E dism</strong>.
          </div>
          <div style="margin-top:1.2mm;padding:1.1mm 1.8mm;background:#eff6ff;border:0.9pt solid #2563eb;border-radius:3px;font-size:10.3pt;line-height:1.26;color:#1e3a8a;">
            <strong>Interdiction Trigger:</strong> Exploit the <strong>{inter_gap:.1f}k E1 / 17.6k E2 / 9.1k E3 gap</strong> to hit <strong>PL PENELOPE</strong> &amp; Barasu exits before 24th Tank enters K1.
          </div>
        </div>

        <div class="card-shaded red" style="padding:2.0mm 2.6mm;display:flex;flex-direction:column;justify-content:space-between;">
          <h2 style="font-size:10.6pt;margin-bottom:1.2mm;color:#991b1b;">3. 6-COA POSTURE &amp; FLIP-TO-SHEET-8 E2 TRIGGER</h2>
          <div style="font-size:10.8pt;line-height:1.34;color:#0f172a;">
            <strong>Area vs Mobile Battle Rhythm:</strong> <strong>{rec_w:.1f} km</strong> recon ({n_ops} OPs), <strong>{dism_area} Area / {dism_mob} Mob dismounts</strong> &amp; <strong>92 DEM FA bays (&le;4.09&deg;)</strong>; Mobile coils 212th/213th/214th 5.5&ndash;7k deep for <strong>3 CATK axes</strong> (+14m CAR vs +28m Area).
          </div>
          <div style="margin-top:1.2mm;padding:1.1mm 1.8mm;background:#fef2f2;border:0.9pt solid #dc2626;border-radius:3px;font-size:10.3pt;line-height:1.26;color:#7f1d1d;">
            <strong>6-COA Pivot (18&ndash;25m):</strong> Call K1/K4/K6 corridor &amp; PL FEBA vs PL HANDOVER posture &rarr; flip to <strong>Sheets 6&ndash;7 (T+0&rarr;T+4)</strong> &amp; <strong>Sheet 8 (E2)</strong>.
          </div>
        </div>
      </div>
    </div>
    """


# ---------------------------------------------------------------------------
# P10 (Sheet 5 Back): 5 Northern Entry Doors, 4 Bowls, 6 Red PAAs & 8 E-NAIs
# ---------------------------------------------------------------------------
def render_p10_5doors_bowls_right_html(march_data: dict[str, Any]) -> str:
    """Render Sheet 5 Back (P10) Right Column: 5-Door Platform Matrix, 4 Bowls & 3-Ring IC, 6 Red PAAs & 8 E-NAIs (>=8.6-9.5pt)."""
    doors = march_data.get("northern_entry_doors") or []
    bowls = march_data.get("reconsolidation_bowls") or []
    red_paas = march_data.get("red_paas") or []
    red_enais = march_data.get("red_enemy_nais") or []

    def _suit_pill(raw: Any) -> str:
        s = str(raw or "GOOD").upper()
        if s == "PRIMARY":
            return "<span class='tag emerald' style='font-size:8.4pt;'>PRIMARY</span>"
        if s == "PREFERRED":
            return "<span class='tag emerald' style='font-size:8.4pt;'>PREFERRED</span>"
        if s == "UNIQUE_BYPASS":
            return "<span class='tag violet' style='font-size:8.4pt;'>TRACKED BYPASS</span>"
        if s == "CHOKED":
            return "<span class='tag red' style='font-size:8.4pt;'>CHOKED</span>"
        if s in ("TIGHT", "RESTRICTED"):
            return f"<span class='tag amber' style='font-size:8.4pt;'>{_esc(s)}</span>"
        return "<span class='tag blue' style='font-size:8.4pt;'>GOOD</span>"

    door_trs = []
    for d in doors:
        smap = d.get("suitability") or {}
        d_short = str(d.get("short_name") or f"D{d.get('door_num', '')}")
        mgrs = str(d.get("gate_mgrs") or "--")
        mx = float(d.get("max_slope_deg", 0.0) or 0.0)
        p90 = float(d.get("p90_slope_deg", 0.0) or 0.0)
        ln = float(d.get("length_km", 0.0) or 0.0)
        cue = (
            _esc(str(d.get("s2_cue") or ""))
            .replace("&lt;=", "&le;")
            .replace("&gt;=", "&ge;")
            .replace(" deg", "&deg;")
        )
        door_trs.append(
            f"<tr>"
            f"<td style='white-space:nowrap;font-size:8.4pt;padding:0.55mm 0.9mm;'><strong>{_esc(d_short)}</strong><br/><span class='mono' style='font-size:8.2pt;color:#475569;'>{_esc(mgrs)}</span></td>"
            f"<td class='mono' style='white-space:nowrap;text-align:center;font-size:8.3pt;padding:0.55mm 0.8mm;'><strong>{mx:.1f}&deg;</strong> / {p90:.1f}&deg;<br/>{ln:.0f} km</td>"
            f"<td style='text-align:center;padding:0.55mm 0.6mm;'>{_suit_pill(smap.get('mtzd'))}</td>"
            f"<td style='text-align:center;padding:0.55mm 0.6mm;'>{_suit_pill(smap.get('apc'))}</td>"
            f"<td style='text-align:center;padding:0.55mm 0.6mm;'>{_suit_pill(smap.get('ifv'))}</td>"
            f"<td style='font-size:8.3pt;line-height:1.13;padding:0.55mm 0.9mm;'>{cue}</td>"
            f"</tr>"
        )

    bowl_trs = []
    for b in bowls:
        bname = str(b.get("short_name") or b.get("name") or "Bowl")
        mgrs = str(b.get("mgrs") or "--")
        wlbl = str(b.get("width_label") or "--")
        slp = float(b.get("slope_med_deg", 0.0) or 0.0)
        role = str(b.get("echelon_role") or "")
        bowl_trs.append(
            f"<tr>"
            f"<td style='white-space:nowrap;font-size:8.5pt;padding:0.5mm 0.9mm;'><strong>{_esc(bname)}</strong></td>"
            f"<td class='mono' style='white-space:nowrap;font-size:8.4pt;padding:0.5mm 0.9mm;'>{_esc(mgrs)}</td>"
            f"<td style='white-space:nowrap;font-size:8.4pt;padding:0.5mm 0.9mm;'>{_esc(wlbl)} ({slp:.1f}&deg;)</td>"
            f"<td style='font-size:8.4pt;padding:0.5mm 0.9mm;'>{_esc(role)}</td>"
            f"</tr>"
        )

    paa_trs = []
    for p in red_paas[:6]:
        code = str(p.get("code") or "PAA")
        unit_s = str(p.get("unit") or "")
        sys_s = str(p.get("systems") or "").replace("152mm SP", "2S19").replace("122mm MRL", "Grad")
        mgrs = str(p.get("mgrs") or "--").replace("11S ", "")
        slp = float(p.get("slope_deg", 0.0) or 0.0)
        rng_k = float(p.get("range_km", 24.7) or 24.7)
        tgt = str(p.get("target_zone") or "")
        paa_trs.append(
            f"<tr>"
            f"<td style='white-space:nowrap;font-size:8.3pt;padding:0.52mm 0.75mm;'><strong style='color:#991b1b;'>{_esc(code)}</strong></td>"
            f"<td style='font-size:8.2pt;line-height:1.12;padding:0.52mm 0.75mm;'><strong>{_esc(unit_s)}</strong><br/><span style='color:#475569;'>{_esc(sys_s)} &middot; {rng_k:.0f}k</span></td>"
            f"<td class='mono' style='white-space:nowrap;font-size:8.2pt;padding:0.52mm 0.75mm;'><strong>{_esc(mgrs)}</strong><br/><span style='color:#475569;'>{slp:.1f}&deg; &middot; 90s</span></td>"
            f"<td style='font-size:8.2pt;line-height:1.12;padding:0.52mm 0.75mm;'>{_esc(tgt)}</td>"
            f"</tr>"
        )

    enai_trs = []
    for e in red_enais[:10]:
        sc = str(e.get("short_code") or e.get("code") or "E")
        nm = str(e.get("name") or "").split("·", 1)[-1].strip()
        emgrs = str(e.get("mgrs") or "--").replace("11S ", "")
        eslp = e.get("slope_deg")
        slp_tag = f" ({float(eslp):.0f}&deg;)" if eslp is not None else ""
        sens = str(e.get("sensor") or "")
        trig = str(e.get("trigger") or "")
        enai_trs.append(
            f"<tr>"
            f"<td style='white-space:nowrap;font-size:8.2pt;padding:0.42mm 0.65mm;'><strong style='color:#9d174d;'>{_esc(sc)}</strong></td>"
            f"<td style='font-size:8.2pt;line-height:1.10;padding:0.42mm 0.65mm;'><strong>{_esc(nm)}</strong><br/><span class='mono' style='font-size:8.1pt;color:#475569;'>{_esc(emgrs)}{slp_tag}</span></td>"
            f"<td style='font-size:8.1pt;line-height:1.10;padding:0.42mm 0.65mm;'>{_esc(sens)}</td>"
            f"<td style='font-size:8.1pt;line-height:1.10;padding:0.42mm 0.65mm;'>{_esc(trig)}</td>"
            f"</tr>"
        )

    return f"""
    <div style="display:flex;flex-direction:column;gap:0.95mm;height:100%;min-height:0;">
      <div class="card emerald" style="flex-shrink:0;padding:0.85mm 1.3mm;">
        <h2 style="font-size:9.1pt;margin-bottom:0.5mm;">1. Five Northern Entry Doors by Platform Type (Live 20m/200m DEM Slope Suitability)</h2>
        <table class="tbl-compact" style="font-size:8.3pt;">
          <thead>
            <tr>
              <th style="width:16%;font-size:8.3pt;">Door &amp; MGRS</th>
              <th style="width:11%;text-align:center;font-size:8.3pt;">Max / P90&deg;</th>
              <th style="width:11%;text-align:center;font-size:8.3pt;">12th MTZD</th>
              <th style="width:11%;text-align:center;font-size:8.3pt;">21st APC</th>
              <th style="width:14%;text-align:center;font-size:8.3pt;">111th/24th</th>
              <th style="width:37%;font-size:8.3pt;">S2 Mobility &amp; Collection Cue</th>
            </tr>
          </thead>
          <tbody>{''.join(door_trs)}</tbody>
        </table>
      </div>

      <div class="card-shaded blue" style="flex-shrink:0;padding:0.8mm 1.3mm;">
        <h2 style="font-size:9.1pt;margin-bottom:0.45mm;">2. Four Reconsolidation Bowls &amp; 3-Ring Northern IC Horizon (0&ndash;25 / 25&ndash;65 / 65&ndash;125 km)</h2>
        <table class="tbl-compact" style="font-size:8.4pt;">
          <thead>
            <tr><th style="width:22%;font-size:8.3pt;">Reconsolidation Bowl</th><th style="width:19%;font-size:8.3pt;">Center MGRS</th><th style="width:24%;font-size:8.3pt;">Width (Med Slope)</th><th style="width:35%;font-size:8.3pt;">OPFOR Echelon Role</th></tr>
          </thead>
          <tbody>{''.join(bowl_trs)}</tbody>
        </table>
        <div style="margin-top:0.5mm;font-size:8.3pt;line-height:1.16;color:#0f172a;">
          <strong>3-Ring IC:</strong> <strong>Ring 1 (0&ndash;25k):</strong> Ghost-X/OPs lock Barasu &amp; Iron &middot; <strong>Ring 2 (25&ndash;65k):</strong> Gray Eagle watches Leach, Silurian &amp; Goldstone &middot; <strong>Ring 3 (65&ndash;125k):</strong> EAB cues 24th Tk/111th IFV departure.
        </div>
      </div>

      <div class="card red" style="flex:1;min-height:0;padding:0.85mm 1.3mm;display:flex;flex-direction:column;">
        <h2 style="font-size:9.1pt;margin-bottom:0.45mm;">3. Enemy PAAs (PAA-1..6 &middot; 92 DEM Bays &le;4.09&deg;) &amp; Red Collection NAIs (E-NAI 1..10) &mdash; Full 8-Digit MGRS</h2>
        <div style="display:grid;grid-template-columns:0.93fr 1.07fr;gap:1.2mm;flex:1;min-height:0;">
          <div style="display:flex;flex-direction:column;gap:0.8mm;">
            <table class="tbl-compact" style="font-size:8.2pt;">
              <thead>
                <tr><th style="font-size:8.2pt;">PAA</th><th style="font-size:8.2pt;">Unit (Systems)</th><th style="font-size:8.2pt;">MGRS (Slp)</th><th style="font-size:8.2pt;">Target Zone</th></tr>
              </thead>
              <tbody>{''.join(paa_trs)}</tbody>
            </table>
            <div style="padding:0.8mm 1.1mm;background:#fef2f2;border:0.75pt solid #fca5a5;border-radius:3px;font-size:8.1pt;line-height:1.16;color:#7f1d1d;">
              <strong>PAA Counterfire &amp; Box Fence Reality:</strong> All 6 PAAs sit &le;4.0&deg; flat, clear of RUBA &amp; Leach Lake UXO (<span class="mono">N 3933.4k</span>). Hit <strong>PAA-1/2/3/6</strong> inside their <strong>90s scoot window</strong> during the <strong>T+1</strong> defile squeeze; watch <strong>E-NAI 9/10</strong> flank gates before 24th FA rolls into <strong>PAA-4</strong>.
            </div>
          </div>
          <div>
            <table class="tbl-compact" style="font-size:8.2pt;">
              <thead>
                <tr><th style="font-size:8.2pt;">ID</th><th style="font-size:8.2pt;">Watched Blue Terrain &amp; MGRS</th><th style="font-size:8.2pt;">Sensor</th><th style="font-size:8.2pt;">OPFOR Trigger</th></tr>
              </thead>
              <tbody>{''.join(enai_trs)}</tbody>
            </table>
          </div>
        </div>
        <div style="margin-top:0.75mm;padding:0.7mm 1.1mm;background:#f5f3ff;border:0.75pt solid #c4b5fd;border-left:2.4pt solid #6d28d9;border-radius:3px;font-size:8.05pt;line-height:1.18;color:#1e1b4b;flex-shrink:0;">
          <strong>S2 DECEPTION, ATTACK AVIATION &amp; REAR-AREA NAI INDICATORS:</strong> <strong>Nomadic 2S19:</strong> Roving decoy platoon fires pre-H-Hour registration <strong>2 km offset</strong> from main PAA &middot; <strong>Ka-52 / Mi-28 Aviation:</strong> NOE pop-up lanes w/ <strong>8&ndash;10 km Ataka / Vikhr</strong> standoff.<br/>
          <strong>Rear-Area Templates:</strong> <strong>BREM-1</strong> forward recovery/maintenance collection pockets sit <strong>3&ndash;5 km aft</strong> of 1E BNs &middot; <strong>BMedP</strong> Brigade Medical Dressing Station rear-area indicator (protected non-target).
        </div>
      </div>

      <div class="sowhat-box amber" style="flex-shrink:0;margin-top:auto;padding:0.8mm 1.4mm;">
        <div class="sowhat-hdr" style="font-size:8.8pt;">S2 COMMANDER BRIEF RULE &mdash; 4-BTG DEM DOORS &amp; 10 RED NAIs COUNTER-RECON</div>
        <ul class="sowhat-list" style="font-size:8.4pt;line-height:1.18;">
          <li><strong>4-BTG Doors:</strong> <strong>12th MTZD</strong> (&le;8&deg; MSR, 12&deg; towed) locks Doors 1/4/5; <strong>21st APC</strong> (&le;18&deg;) uses Doors 2/4/5; <strong>111th IFV / 24th Tank</strong> unlock <strong>Door 3 Avawatz BYPASS</strong>.</li>
          <li><strong>Counter-Recon &amp; Fires:</strong> All <strong>E-NAI 1&ndash;10</strong> verified off cliffs &amp; clear of RUBA; strip <strong>E1&ndash;E5</strong> &amp; <strong>E9/E10</strong> flank OPs before Blue shifts, then counterfire <strong>PAA-1..6</strong> during T+1 squeeze.</li>
        </ul>
      </div>
    </div>
    """


# ---------------------------------------------------------------------------
# P11-P14 (Sheets 6-7): 4 Dedicated Full-Page Hourly Event Templates (T+0, T+1, T+2, T+3/+4)
# ---------------------------------------------------------------------------
def _march_stat_at_t(march_data: dict[str, Any], t_min: int, sc_key: str = "OPORD_ECOA1") -> dict[str, Any]:
    meta = march_data.get("meta") or {}
    t0_range = int((meta.get("t_min_range") or [-360, 240])[0])
    dt = int(meta.get("dt_min") or 2)
    sc = (march_data.get("scenarios") or {}).get(sc_key) or {}
    cs = ((sc.get("spacing") or {}).get("standard") or {}).get("column_stats_by_t") or []
    if not cs:
        return {}
    idx = max(0, min(len(cs) - 1, int(round((t_min - t0_range) / max(1, dt)))))
    return cs[idx]


def render_hourly_dedicated_page_html(
    march_data: dict[str, Any],
    plate_uri: str,
    phase_key: str,
) -> str:
    """Render Dedicated Full-Page Hourly Event Template (P19 T+0, P20 T+1, P21 T+3, P22 T+4) w/ Big >=10.0-12.5pt S2 Playbook."""
    meta = march_data.get("meta") or {}
    tot_sys = int(meta.get("total_vehicles", 463))
    scenarios = march_data.get("scenarios") or {}
    sc_op1 = scenarios.get("OPORD_ECOA1") or {}
    sc_op1m = scenarios.get("OPORD_ECOA1_MOB") or {}
    sc_op2 = scenarios.get("OPORD_ECOA2") or {}
    sc_op3 = scenarios.get("OPORD_ECOA3") or {}
    op_warn = int(round(float(sc_op1.get("warning_lead_min", 244.0))))
    op_c1 = _fmt_h_min(sc_op1.get("razish_or_whale_contact_min", 248.0))
    op_c1_mob = _fmt_h_min(sc_op1m.get("razish_or_whale_contact_min", 244.8))
    op_c2 = _fmt_h_min(sc_op2.get("razish_or_whale_contact_min", 258.0))
    op_c3 = _fmt_h_min(sc_op3.get("razish_or_whale_contact_min", 138.0))
    op_fork = _fmt_h_min(sc_op1.get("barasu_fork_min", 136.0))
    n_ops = len(sc_op1.get("recon_ops") or []) or 7

    t_map = {"t0": 60, "t1": 120, "t2": 260, "t3": 320}
    st = _march_stat_at_t(march_data, t_map[phase_key], "OPORD_ECOA1")
    st_mob = _march_stat_at_t(march_data, t_map[phase_key], "OPORD_ECOA1_MOB")
    act_v = int(round(float(st.get("active_vehicles", 290) or 290)))
    stg_v = max(0, tot_sys - act_v)
    fr_km = float(st.get("active_frontage_km", 1.0) or 1.0)
    jam_v = int(round(float(st.get("defile_jammed_veh", 0) or 0)))
    gap_2e = float(st.get("main_to_2ech_km", 0.0) or 0.0)
    dism_sq = int(round(float(st.get("dismounted_squads", 0) or 0)))
    dism_mob = int(round(float(st_mob.get("dismounted_squads", 27) or 27)))
    bnd_p = int(round(float(st.get("bounding_pct", 0) or 0)))
    ovw_p = int(round(float(st.get("overwatch_pct", 0) or 0)))
    rec_w = float(st.get("recon_spread_km", 10.1) or 10.1)

    configs: dict[str, dict[str, Any]] = {
        "t0": {
            "accent": "blue",
            "border_hex": "#1d4ed8",
            "clock_banner": "TRIGGER: 3-CORRIDOR PL PENELOPE (H+0:48&ndash;1:00 POST-LD) &nbsp;|&nbsp; T+0 = ____L &rarr; T+1 = ____L | T+2 = ____L | T+3 = ____L | T+4 = ____L",
            "clock_sop": f"Live Dual Clock (<strong>H+0:00 = 211th FSE LD</strong> &middot; RAND 12&ndash;15 km/h net): Write local time in <strong>T+0 (H+1:00)</strong> when 211th/212th cross <strong>PL PENELOPE (N 3925)</strong> ({op_warn}m K1 warning; Hit {op_c1} K1, {op_c2} K4, {op_c3} K6) &mdash; add +1/+2/+3/+4 hrs across Pages 19&ndash;22.",
            "map_hdr": "T+0 (H+1:00 POST-LD) PURE TACTICAL MAP &mdash; 3-CORRIDOR PL PENELOPE CROSSING (10.6k) &amp; PAA-5 OVERWATCH",
            "kpis": [
                ("Active / Staged Veh", f"{act_v} Act &middot; {stg_v} Stg", "blue"),
                ("BN Front &middot; 3-Axis Split", f"{fr_km:.1f}k &middot; 10.6k Fan", "emerald"),
                ("Defile Jam &middot; 2Ech", f"{jam_v}v &middot; Coiled TAA", "amber"),
                ("REA Bound &middot; Overwatch", f"{bnd_p}% Bnd &middot; {ovw_p}% Ovw", "red"),
            ],
            "sight_pic": (
                f"<strong>3-CORRIDOR MULTI-AXIS ENTRY (10.6 km SPLIT):</strong> <strong>211th APC FSE</strong> (LD H+0:00 &rarr; Center Alpha/Bravo) &amp; <strong>212th APC</strong> (West Granite Gap, 4.4 km W) lead <strong>{act_v} active systems</strong> across PL PENELOPE at <strong>12&ndash;15 km/h RAND tempo</strong> while <strong>251st FA (Bound 1)</strong> drops trails in <strong>PAA-5 Leach Lake (NV 455 276, H+1:04; 92 DEM bays &le;4.09&deg;)</strong>. "
                f"<strong>24th Tank BTG ({stg_v} vehicles)</strong> stays coiled in <strong>TAA NORTH</strong>; pre-LD recon holds a <strong>{rec_w:.1f} km screen</strong> plus <strong>Langford 755m &amp; Alvord S</strong> crag OPs."
            ),
            "tracker": [
                ("2nd REC / 21st Recon", "CHOD / John Wayne / Langford 755m / Alvord S", "ADV 10/60 Fan", "Strip Langford Rim crag first"),
                ("211th FSE &amp; 212th APC", "Crossing PL PENELOPE (West + Center Gaps)", "ADV (12 km/h)", f"Stamp T+0 (Hit {op_c1} K1 / {op_c3} K6)"),
                ("251st FA (Bound-1 PAA)", "LAID in PAA-5 Leach Lake (NV 455 276, H+1:04)", "OVERWATCH HOT", "Covers all 3 northern passes"),
                ("21st FA / AD / EW", "Trailing behind 211th/212th (Far-East Door 3)", "SANDWICHED", "Cue ELINT on Leer-3 / SA-17"),
                ("214th CAR &amp; 24th Tank", "24th Tank coiled in AA TAA NORTH", "PRE-LD COIL", "Gray Eagle watches TAA uncoil"),
            ],
            "triggers": [
                f"<strong>START TOC CLOCK (T+0 = ____L, {op_warn}m K1 LEAD):</strong> Broadcast T+0 net-wide at PL PENELOPE (H+0:48&ndash;1:00 post-LD); RAND desert friction holds columns to 12&ndash;15 km/h, setting peak FASCAM at T+1 (H+2:00) &amp; K6 Granite early contact at {op_c3}.",
                "<strong>WATCH ALL 3 CORRIDORS (6-COA MATRIX):</strong> Task UAS across <strong>Granite Gap (COA 3 K6), Alpha/Bravo (COA 1 K1) &amp; Barasu North (COA 2 K4)</strong> &mdash; OPFOR splits 10.6k wide to mask Area vs Mobile posture.",
                "<strong>COUNTERFIRE PAA-5 &amp; STRIP CRAGS:</strong> Spot 251st FA Bound-1 bays at Leach Lake South Rim (NV 455 276, &le;4.09&deg;) and strip Langford Rim (NU 4044 9696) before crossing PL Maria.",
            ],
            "recap": (
                "<div style='margin-top:auto;padding:1.2mm 1.8mm;background:#0f172a;color:#f8fafc;border-radius:4px;border:1pt solid #1d4ed8;font-size:9.3pt;line-height:1.24;'>"
                "<strong style='color:#93c5fd;'>S2 DECEPTION, AVIATION &amp; TOC EMCON WATCH:</strong> "
                "Ignore nomadic roving <strong>2S19</strong> decoy registrations (<strong>2 km offset</strong> pre-H-Hour); cue Sentinel blink for <strong>Ka-52 / Mi-28</strong> NOE pop-ups (<strong>8&ndash;10 km Ataka / Vikhr</strong> standoff) &amp; hold Blue TOC <strong>300&ndash;1,000 m SM fiber</strong> standoff + <strong>&lt;20 s RF bursts</strong>."
                "</div>"
            ),
        },
        "t1": {
            "accent": "amber",
            "border_hex": "#d97706",
            "clock_banner": "T+1 CHECKPOINT (+60 MIN) = ______L &nbsp;|&nbsp; H+2:00 POST-LD &lt;200m DEFILE SQUEEZE (9.4 km/h), BARASU FORK &amp; PAA LEAPFROG",
            "clock_sop": f"T+0 = ______L + 60 min (<strong>H+2:00 Post-LD</strong>) &rarr; <strong>PEAK FIRES &amp; FASCAM WINDOW:</strong> Columns squeeze at 9.2&ndash;9.5 km/h through Granite, Alpha &amp; Bravo while lead companies bloom into Barasu Bowl ({op_fork} fork); 251st FA leaps out of PAA-5 (H+2:10) as 21st FA occupies PAA-1..3 (H+2:34&ndash;3:12).",
            "map_hdr": f"T+1 (H+2:00 POST-LD | +60 MIN) PURE TACTICAL MAP &mdash; DEFILE SQUEEZE ({jam_v}v) &amp; BARASU 6-COA FORK",
            "kpis": [
                ("Active / Staged Veh", f"{act_v} Act &middot; {stg_v} Stg", "amber"),
                ("BN Frontage", f"{fr_km:.1f} km Un-Bunch", "blue"),
                ("Defile Jam &middot; 2Ech Gap", f"{jam_v}v Jam &middot; {gap_2e:.1f} km", "red"),
                ("REA Bound &middot; Overwatch", f"{bnd_p}% Bnd &middot; {ovw_p}% Ovw", "emerald"),
            ],
            "sight_pic": (
                f"<strong>MULTI-PASS ACCORDION SQUEEZE (H+2:00):</strong> <strong>{jam_v} OPFOR vehicles</strong> compress single-file at <strong>9.2&ndash;9.5 km/h</strong> inside <strong>Granite Gap, Alpha &amp; Bravo</strong> while lead 211th/212th elements spread into Pre-Battle lanes at <strong>Barasu Bowl ({op_fork} fork; K4 H+2:02)</strong> &amp; <strong>K6 Granite (COA 3 contact {op_c3})</strong>. "
                f"<strong>251st FA</strong> begins Bound-1&rarr;Bound-2 leapfrog out of <strong>PAA-5 (H+2:10)</strong> as <strong>1-2/21 FA, 2511 MRL &amp; 3/21 FA</strong> occupy <strong>PAA-1..3 (H+2:34&ndash;3:12, &le;4.09&deg;)</strong>."
            ),
            "tracker": [
                ("2nd REC / 21st Recon", "Razish / Siberia / Langford 755m / Alvord S", "ADV 10/60", "Confirm corridor &amp; posture"),
                ("211th &amp; 212th APC", f"Alpha/Bravo &amp; Granite &rarr; Barasu ({op_fork})", f"DEFILE ({jam_v}v)", "DROP 4-HR FASCAM / DPICM"),
                ("213th APC &amp; 214th CAR", "Center/East &rarr; Barasu / Strike Draw", "ADV (12 km/h)", "Call Area vs Mobile 5.5&ndash;7k coil"),
                ("21st / 251st FA &amp; AD", "PAA-5 H+2:10 leap &rarr; PAA-1..3 (H+2:34&ndash;3:12)", "2-BOUND PAA", "Catch 251st FA in transit!"),
                ("24th Tank BTG (2E)", "Breaking AA TAA NORTH coil (2 axes)", "UNCOIL / ADV", "Interdict PL PENELOPE Gaps"),
            ],
            "triggers": [
                "<strong>PRIME FIRES &amp; FASCAM WINDOW:</strong> Drop <strong>4-hr FASCAM</strong> on <strong>K6 Granite (NV 472 183)</strong> or <strong>Alpha/Bravo (NV 528 220)</strong> while columns crawl at 9.4 km/h &mdash; imposes 40+ min breach halt.",
                f"<strong>CALL 6-COA CORRIDOR &amp; POSTURE AT BARASU ({op_fork}):</strong> Lock <strong>COA 1 (K1)</strong>, <strong>COA 2 (K4 Whale, Sheets 13&ndash;15)</strong>, or <strong>COA 3 (K6 Granite {op_c3})</strong>; 212th/213th coiling 5.5&ndash;7k deep + Fwd SA-19/BDE Fwd CP signals <strong>Mobile Defense</strong>.",
                "<strong>CATCH LEAPFROGGING ARTILLERY:</strong> 251st FA displaces PAA-5 (H+2:10) &rarr; PAA-3 (H+4:32 Area / H+4:20 Mob) while 21st FA &amp; 2511 MRL occupy PAA-1..3 (H+2:34&ndash;3:12; re-echeloned in Mobile).",
            ],
            "recap": (
                "<div style='margin-top:auto;padding:1.2mm 1.8mm;background:#0f172a;color:#f8fafc;border-radius:4px;border:1pt solid #d97706;font-size:9.3pt;line-height:1.24;'>"
                "<strong style='color:#fde68a;'>TERRAIN SPEED, DIGGING &amp; BREACH BENCHMARKS:</strong> "
                "Surface multipliers (<strong>MSR 1.04&times; &middot; Desert Pavement 0.99&times; &middot; Boulder/Playa 0.74&times;</strong>) &middot; <strong>IMR-3M / MDK-3</strong> caliche/alluvial hull-down dig <strong>25&ndash;45 min/pit</strong> &middot; breach impedance <strong>4-min</strong> scatterable <strong>UMZ</strong> vs <strong>35&ndash;45 min</strong> complex <strong>AT-ditch + wire + TM-62M</strong>."
                "</div>"
            ),
        },
        "t2": {
            "accent": "red",
            "border_hex": "#dc2626",
            "clock_banner": f"T+3 CHECKPOINT (+200 MIN) = ______L &nbsp;|&nbsp; H+4:20 POST-LD CONTACT ({op_c1} AREA / {op_c1_mob} MOB), {dism_sq} AREA &middot; {dism_mob} MOB DISMOUNTS",
            "clock_sop": f"T+0 = ______L + 3h20m (<strong>H+4:20 Post-LD</strong>) &rarr; <strong>CLOSE FIGHT &amp; 6-COA SPLIT:</strong> All {tot_sys} sys active; Area locks <strong>{dism_sq} dismounts</strong> on PL FEBA ({op_c1}, CAR +28m H+4:33) while Mobile delays w/ <strong>{dism_mob} sq</strong> (211th BP-1&rarr;BP-2) &amp; triggers <strong>3 CATK axes (+14m H+4:19)</strong>.",
            "map_hdr": f"T+3 (H+4:20 POST-LD | +200 MIN) PURE TACTICAL MAP &mdash; CONTACT ({op_c1}), {dism_sq} AREA / {dism_mob} MOB DISMOUNTS",
            "kpis": [
                ("Active / Staged Veh", f"{act_v} Act &middot; {stg_v} Stg", "red"),
                ("Lead Assault Frontage", f"{fr_km:.1f} km Wide", "amber"),
                ("Defile &middot; 2nd-Ech Gap", f"{jam_v}v &middot; {gap_2e:.1f} km", "blue"),
                ("Area / Mob Dismounts", f"{dism_sq} Area &middot; {dism_mob} Mob", "emerald"),
            ],
            "sight_pic": (
                f"<strong>MAIN CONTACT AT K1 RAZISH ({op_c1} AREA / {op_c1_mob} MOB):</strong> In <strong>Area Defense</strong>, 211th/212th/213th hold a <strong>{fr_km:.1f} km frontage</strong> pushing <strong>{dism_sq} dismount squads</strong> (0 2E rear) behind 1.5k TM-62M on PL FEBA (<strong>EA CHOKE</strong>). "
                f"In <strong>Mobile Defense</strong>, 211th fixes w/ <strong>{dism_mob} sq</strong> (BP-1&rarr;BP-2 + UMZ turning) while <strong>212th/213th STRIKE POS</strong> &amp; <strong>214th CAR</strong> coil 5.5&ndash;7.0 km deep to slam across <strong>PL HANDOVER</strong> into <strong>EA STRIKE TRAP</strong> (+14m H+4:19 vs +28m H+4:33 Area)."
            ),
            "tracker": [
                ("211th APC (FSE / Fix)", "K1 Razish / K4 Whale / K6 Granite", f"AREA {dism_sq} / MOB {dism_mob}", "Area: Hold; Mob: BP-1&rarr;BP-2 delay"),
                ("212th / 213th APC", "Area: Main | Mob: STRIKE POS 5.5&ndash;7k deep", "HOLD / CATK", "FASCAM 3 CATK axes across PL HO"),
                ("21st / 251st FA &amp; EW", "PAA-1..3 hot (92 DEM bays &le;4.09&deg;) + Fwd SA-19", "PAA SCOOT / EW", "KILL 21st EW (Tier-2&rarr;0)"),
                ("214th Tank BN (CAR)", "School Bus / Bitter / Granite E Strike Coil", "CAR COIL", "SEAL EXIT: H+4:19 Mob / H+4:33 Area"),
                ("24th Tank BTG (2E)", f"Northern passes ({gap_2e:.1f}k trail; 0 overshoots)", "2-AXIS ADV", "Cue Gray Eagle / Deep Fires"),
            ],
            "triggers": [
                "<strong>KILL 21st EW / AD HIDES FIRST:</strong> Destroying 21st EW (East Ridge) collapses EW <strong>Tier-2 &rarr; Tier-0</strong>, restoring ATAK/FBCB2 &amp; 4 m Excalibur while blinding OPFOR subunits &gt;100 m from HQ.",
                "<strong>SEAL 214th CAR &amp; 3 CATK AXES EARLY:</strong> Emplace scatterable mines &amp; ATGM overwatch BEFORE <strong>H+4:19 (+14m Mobile)</strong> or <strong>H+4:33 (+28m Area)</strong> when 214th CAR &amp; 212th/213th converge across PL HANDOVER into EA STRIKE TRAP.",
                "<strong>FIGHT FROM &gt;18&deg; SADDLES:</strong> Keep ISVs off valley floors (52%+ DF) &mdash; climb John Wayne / Barasu / CHOD saddles where passive Javelin top-attack bypasses LWR/Arena APS (95%).",
            ],
            "recap": (
                "<div style='margin-top:auto;padding:1.2mm 1.8mm;background:#0f172a;color:#f8fafc;border-radius:4px;border:1pt solid #dc2626;font-size:9.3pt;line-height:1.24;'>"
                "<strong style='color:#fca5a5;'>REAR-AREA NAIs, FLANK SEAMS &amp; CASEVAC:</strong> "
                "Track <strong>BREM-1</strong> maintenance pockets (<strong>3&ndash;5 km aft</strong>) &amp; <strong>BMedP</strong> rear template (non-target) &middot; RAND <strong>MR-846-A</strong> warns <strong>75%</strong> of Blue companies suffer flank-seam direct-fire breakdown &middot; pre-stage rough-terrain <strong>ISV / FLA</strong> Golden-Hour <strong>CASEVAC</strong> relays."
                "</div>"
            ),
        },
        "t3": {
            "accent": "violet",
            "border_hex": "#7c3aed",
            "clock_banner": "T+4 CHECKPOINT (+260 MIN) = ______L &nbsp;|&nbsp; H+5:20 POST-LD 214th CAR SURGE, 24th TANK DEPTH &amp; PAA-4 SET",
            "clock_sop": "T+0 = ______L + 4h20m (<strong>H+5:20 Post-LD</strong>) &rarr; <strong>EXPLOITATION &amp; ANTI-ARMOR COMMITMENT:</strong> 214th CAR &amp; Mobile Strike forces surge into EA while 24th Tank BTG (140v, 0 rear dism, 0 overshoots) sets across Barasu/Granite with 24th FA in PAA-4 (H+4:50 Area / H+4:38 Mob).",
            "map_hdr": "T+4 (H+5:20 POST-LD | +260 MIN) PURE TACTICAL MAP &mdash; 214th CAR SURGE &amp; 24th TANK (PAA-4 SET)",
            "kpis": [
                ("Active / 24th Tk Push", f"{act_v} Act &middot; 140v 2E", "violet"),
                ("Main Battle Frontage", f"{fr_km:.1f} km Wide", "red"),
                ("2nd-Ech Closure Gap", f"{gap_2e:.1f} km (0 ovr)", "amber"),
                ("Area / Mob Dismounts", f"{dism_sq} Area &middot; {dism_mob} Mob", "emerald"),
            ],
            "sight_pic": (
                f"<strong>TWO-ECHELON ARMORED SURGE (H+5:20):</strong> <strong>214th Tank CAR</strong> breaks out of its strike coil (+28m Area / +14m Mobile alongside 212th/213th CATK) while <strong>{dism_sq} Area / {dism_mob} Mob dismounts</strong> hold forward (<strong>0 2E rear dismounts</strong>). "
                f"<strong>24th Tank BTG (140v, +35% open-crest wedges)</strong> sets attack positions <strong>{gap_2e:.1f} km deep</strong> (17.6k E2 / 9.1k E3, <strong>0 overshoots</strong>) with <strong>24th FA in PAA-4 (NV 572 148, H+4:50 Area / H+4:38 Mob)</strong>."
            ),
            "tracker": [
                ("211th / 212th / 213th", "K1 Razish / EA Siberia / K4 / K6", f"AREA {dism_sq} / MOB {dism_mob}", "Fix 21st; defeat 3 CATK axes"),
                ("214th Tank BN (CAR)", "Surging from School Bus / Bitter / Granite E", "CAR STRIKE", "Stack Javelins on strike flank"),
                ("241st/242nd/243rd Tk", "2E ATK POS Barasu S &amp; N Granite (0 ovr)", "2E EXPLOIT", "FASCAM Barasu/Granite exits"),
                ("24th FA / AD (2E)", "SET PAA-4 (H+4:50 Area / H+4:38 Mob; &le;4.09&deg;)", "PAA-4 HOT", "Counterfire PAA-4 w/ Excalibur"),
                ("12th MTZD (Sequel)", "D+3 K6 Granite (&le;8&deg; MSR, 1.35k rear 2A65)", "EW OFF (72%)", "Exploit post-CATK (Sh 23&ndash;24)"),
            ],
            "triggers": [
                "<strong>FLIP TO SHEETS 21&ndash;22 (ECOA 3 24th TANK MDCOA):</strong> Commit Brigade Anti-Armor reserves &amp; FASCAM Barasu/Granite exits to canalize 241st/242nd/243rd Tank (+35% wide open-crest wedges) into K1/K8 Javelin kill zones (95% APS bypass).",
                "<strong>COUNTERFIRE PAA-4 IMMEDIATELY:</strong> M777A2 (+5.3 km Excalibur edge) strikes 24th FA in PAA-4 (set H+4:50 Area / H+4:38 Mob; 92 DEM bays &le;4.09&deg;) before 24th Tank commits out of Barasu; displace &lt;90s vs tracked 2S19M1.",
            ],
            "recap": (
                "<div style='margin-top:auto;padding:1.3mm 2.0mm;background:#0f172a;color:#f8fafc;border-radius:4px;border:1pt solid #7c3aed;font-size:10.0pt;line-height:1.25;'>"
                "<strong style='color:#fde68a;'>DUAL CLOCK &amp; 6-COA RECAP (H+0:00 = 211th FSE LD):</strong> "
                f"<strong>T+0 (H+1:00, P19):</strong> 3-Gap + PAA-5 (H+1:04) &rarr; <strong>T+1 (H+2:00, P20):</strong> Defiles + Barasu ({op_fork}) &rarr; <strong>T+3 (H+4:20, P21):</strong> {dism_sq} Area &middot; {dism_mob} Mob Dism + PAA-1..3 &rarr; <strong>T+4 (H+5:20, P22):</strong> CAR (+28m/+14m) &amp; 24th Tk ({gap_2e:.1f}k, PAA-4 H+4:50)."
                "</div>"
            ),
        },
    }

    cfg = configs[phase_key]
    kpi_html = "".join(
        f"<div class='kpi {kc}' style='padding:1.4mm 2.0mm;'>"
        f"<div class='kpi-lbl' style='font-size:9.8pt;'>{kl}</div>"
        f"<div class='kpi-val' style='font-size:13.2pt;margin-top:0.5mm;'>{kv}</div>"
        f"</div>"
        for kl, kv, kc in cfg["kpis"]
    )
    trk_rows = "".join(
        f"<tr>"
        f"<td style='white-space:nowrap;font-size:10.2pt;padding:1.15mm 1.5mm;'><strong>{e}</strong></td>"
        f"<td style='font-size:10.2pt;padding:1.15mm 1.5mm;'>{loc}</td>"
        f"<td style='white-space:nowrap;font-size:10.0pt;padding:1.15mm 1.4mm;font-weight:800;color:#1e3a8a;'>{pos}</td>"
        f"<td style='font-size:10.2pt;padding:1.15mm 1.5mm;font-weight:700;color:#991b1b;'>{act}</td>"
        f"</tr>"
        for e, loc, pos, act in cfg["tracker"]
    )
    trig_lis = "".join(
        f"<li style='margin-bottom:1.2mm;'>{t}</li>" for t in cfg["triggers"]
    )

    return f"""
    <div style="display:flex;flex-direction:column;gap:1.8mm;height:100%;min-height:0;">
      <div style="flex-shrink:0;background:#0f172a;color:#ffffff;border:1.5pt solid {cfg['border_hex']};border-radius:4px;padding:1.5mm 2.6mm;display:flex;flex-direction:column;gap:0.55mm;">
        <div class="mono" style="font-size:11.6pt;font-weight:900;letter-spacing:0.025em;color:#fde68a;">
          {cfg['clock_banner']}
        </div>
        <div style="font-size:10.0pt;color:#e2e8f0;line-height:1.22;">
          {cfg['clock_sop']}
        </div>
      </div>

      <div style="display:grid;grid-template-columns:1.18fr 1.0fr;gap:2.2mm;flex:1;min-height:0;">
        <div class="card {cfg['accent']}" style="padding:1.3mm 1.6mm;">
          <h2 style="font-size:10.0pt;">{cfg['map_hdr']}</h2>
          <div class="img-frame" style="padding:0.35mm;background:#f8fafc;">
            <img src="{plate_uri}" alt="{_esc(phase_key)} Full-Page Tactical Map"/>
          </div>
        </div>

        <div style="display:flex;flex-direction:column;gap:1.8mm;height:100%;min-height:0;">
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:1.6mm;flex-shrink:0;">
            {kpi_html}
          </div>

          <div class="card {cfg['accent']}" style="flex-shrink:0;padding:1.6mm 2.2mm;">
            <h2 style="font-size:10.4pt;margin-bottom:1.0mm;">S2 SIGHT PICTURE &mdash; WHAT UAS, TLS &amp; OPs SEE NOW</h2>
            <div style="font-size:11.0pt;line-height:1.33;color:#0f172a;">
              {cfg['sight_pic']}
            </div>
          </div>

          <div class="card-shaded {cfg['accent']}" style="flex-shrink:0;padding:1.5mm 2.0mm;">
            <h2 style="font-size:10.3pt;margin-bottom:0.9mm;">ECHELON-BY-ECHELON POSITION &amp; COLLECTION TRACKER</h2>
            <table class="tbl" style="font-size:10.2pt;">
              <thead>
                <tr>
                  <th style="font-size:10.0pt;padding:1.1mm 1.5mm;">OPFOR Echelon</th>
                  <th style="font-size:10.0pt;padding:1.1mm 1.5mm;">Live Location / Sector</th>
                  <th style="font-size:10.0pt;padding:1.1mm 1.4mm;">Posture</th>
                  <th style="font-size:10.0pt;padding:1.1mm 1.5mm;">S2 / Fires Action</th>
                </tr>
              </thead>
              <tbody>{trk_rows}</tbody>
            </table>
          </div>

          <div class="card red" style="flex:1;min-height:0;padding:1.6mm 2.2mm;display:flex;flex-direction:column;">
            <h2 style="font-size:10.4pt;margin-bottom:1.1mm;color:#991b1b;">BN / BDE TOC DECISION TRIGGERS &amp; IMMEDIATE FIRES / ISR ACTIONS</h2>
            <ul style="margin:0 0 1.0mm 4.2mm;padding:0;font-size:10.8pt;line-height:1.32;color:#0f172a;">
              {trig_lis}
            </ul>
            {cfg['recap']}
          </div>
        </div>
      </div>
    </div>
    """
