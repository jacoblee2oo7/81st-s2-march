"""IPB Step-3 ThreatTempSolver: Strictly Terrain-Free (DB 1 + DB 2 + ORBAT -> CompiledThreatTemp).

Implements ATP 2-01.3 Step 3 (Evaluate the Threat) & 81st SBCT Battle Book S32-33 workflow:
  1. Line-and-Block ORBAT -> Subordinate Force/Element Breakdown
  2. Functional Task-Org Breakout (ACTION / ENABLING / RESERVE / C2)
  3. Unclipped Doctrinal Spacing & Battlefield Geometry (DB 1)
  4. Weapon/Sensor/Mobility Envelopes (DB 2 ODIN WEG) & HVT Ranking
  5. Task & Purpose by Warfighting Function (6 WfFs) + MBCT Adaptation Deltas
Zero terrain adapters, DEM grids, or UTM coordinates are ever imported here.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ipb_compiler.foundation_db.repository import IPBFoundationDB


@dataclass(frozen=True)
class ThreatTempElement:
    unit_id: str
    designation: str
    short_label: str
    echelon_id: str
    branch_type: str
    command_rel: str
    functional_role: str   # ACTION | ENABLING | RESERVE | C2
    doctrinal_slot: str    # DTG_RECON | BTG_RECON | GUARD | MDF_1ST_ECH | ...
    zone_name: str
    wff: str
    x_km_from_feba: float  # Negative = forward toward Blue, Positive = rear/OPFOR depth
    lateral_frac: float    # 0.12 (South) .. 0.88 (North)
    task: str
    purpose: str
    equipment_summary: str
    qty_current: int
    qty_authorized: int
    bda_pct: float
    max_df_range_m: float
    max_if_range_m: float
    max_ada_range_m: float
    max_ew_range_m: float
    limiting_slope_deg: float
    road_tether_m: float | None
    hvt_score: float
    hvt_rationale: str


@dataclass(frozen=True)
class WffTaskPurpose:
    wff: str
    elements: list[str]
    task: str
    purpose: str
    mbct_adaptation_note: str


@dataclass(frozen=True)
class CompiledThreatTemp:
    root_unit_id: str
    root_designation: str
    doctemp_id: str
    doctemp_name: str
    category: str
    subtype: str
    prep_state: str
    adaptation_phase: str
    effective_frontage_km: float
    effective_depth_km: float
    bn_to_obstacle_km: float
    obs_to_btg_recon_km: float
    btg_to_dtg_recon_km: float
    bz_to_sz_km: float
    pl_handover_km: float | None
    combat_slant_pct: float
    elements: list[ThreatTempElement]
    functional_breakout: dict[str, list[str]]
    wff_matrix: list[WffTaskPurpose]
    hvt_list: list[ThreatTempElement]
    contact_layers: list[dict[str, Any]]
    dsm_rules: list[dict[str, Any]]
    spacing_rules: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _summarize_unit_capabilities(eq_rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not eq_rows:
        return {
            "summary": "C2 / Command Node",
            "qty_current": 1,
            "qty_authorized": 1,
            "max_df_range_m": 0.0,
            "max_if_range_m": 0.0,
            "max_ada_range_m": 0.0,
            "max_ew_range_m": 0.0,
            "limiting_slope_deg": 20.0,
            "road_tether_m": None,
            "veh_ids": set(),
        }
    parts = [f"{r['qty_current']}/{r['qty_authorized']} {r['short_name']}" for r in eq_rows[:3]]
    if len(eq_rows) > 3:
        parts.append(f"+{len(eq_rows) - 3}")
    cur = sum(int(r["qty_current"]) for r in eq_rows)
    auth = sum(int(r["qty_authorized"]) for r in eq_rows)
    df_max = max(max(float(r.get("df_eff_range_m") or 0.0), float(r.get("atgm_range_m") or 0.0)) for r in eq_rows)
    if_max = max(float(r.get("if_max_range_m") or 0.0) for r in eq_rows)
    ada_max = max(float(r.get("ada_range_m") or 0.0) for r in eq_rows)
    ew_max = max(float(r.get("ew_range_m") or 0.0) for r in eq_rows)
    slopes = [float(r["max_slope_deg"]) for r in eq_rows if r.get("max_slope_deg") is not None]
    tethers = [float(r["road_tether_m"]) for r in eq_rows if r.get("road_tether_m") is not None]
    return {
        "summary": ", ".join(parts),
        "qty_current": cur,
        "qty_authorized": auth,
        "max_df_range_m": df_max,
        "max_if_range_m": if_max,
        "max_ada_range_m": ada_max,
        "max_ew_range_m": ew_max,
        "limiting_slope_deg": min(slopes) if slopes else 18.0,
        "road_tether_m": min(tethers) if tethers else None,
        "veh_ids": {r["vehicle_id"] for r in eq_rows},
    }


def _slot_base_hvt(slot: str, branch: str, cap: dict[str, Any]) -> tuple[float, str]:
    veh_ids = cap["veh_ids"]
    if slot == "DTG_RECON":
        return 83.0, "Irreplaceable DTG deep eyes (-10 to -17km) cueing all fires"
    if slot == "BTG_RECON":
        return 75.0, "Forward screen (-5 to -7km) stripping Blue MFRC before obstacle"
    if "CBR_ZOOPARK1" in veh_ids or branch in ("ARTILLERY", "MRL"):
        return 92.0, "High-payoff 24.7km SP fires / 1L219M counter-battery radar"
    if branch == "ADA" or cap["max_ada_range_m"] >= 10000.0:
        return 89.0, "Div/BTG IADS umbrella (SA-15/17/22) denying Blue sUAS & RW"
    if branch == "EW_IW":
        return 86.0, "Zhitel/Leer-3 C2, GPS & sUAS downlink disruption node"
    if slot in ("CAR", "EXPLOIT_TK"):
        return 84.0, "Heavy Tank Counterattack / Exploitation Reserve deciding DP2/DP3"
    if slot in ("MBZ_ATR", "GUARD") or branch == "ATGM":
        return 76.0, "5.5km Kornet anti-armor lock / pass overwatch anchor"
    if branch == "ENGINEER":
        return 71.0, "UMZ rapid scatterable mining & IMR complex obstacle emplacement"
    if branch == "MORTAR":
        return 66.0, "120mm immediate smoke & dismount suppression across passes"
    if slot == "TOC":
        return 79.0, "BTG Tactical Command Post coordinating handover & fire support"
    return 62.0, "Primary maneuver battle position holding corridor frontage"


def _assign_role_placement(
    idx_in_bucket: int,
    bucket_count: int,
    branch_type: str,
    functional_default: str,
    subtype: str,
    depth_scale: float,
    x_obs_km: float,
    x_btg_rec_km: float,
    x_dtg_rec_km: float,
    pl_handover_km: float | None,
) -> tuple[str, str, str, float, float, str, str]:
    """Return (functional_role, slot, zone_name, x_km, lat_frac, task, purpose)."""
    spread_lat = 0.50 if bucket_count <= 1 else (0.20 + 0.60 * (idx_in_bucket / (bucket_count - 1)))

    if branch_type == "RECON":
        if subtype == "SECURITY_ZONE":
            return (
                "ENABLING", "BTG_RECON", "FORWARD SCREEN (S)", x_btg_rec_km, 0.52,
                "Screen forward of PL Contact to strip Blue MFRC & recon",
                "Deny Blue ground observation of Guard & MBZ handover",
            )
        if subtype in ("INTEGRATED_ATTACK", "DISPERSED_ATTACK"):
            return (
                "ENABLING", "BTG_RECON", "RECON BELT", x_btg_rec_km, 0.48,
                "Infiltrate 2-4h post-DTG Recon along AoAs to locate Blue BPs",
                "Guide Fixing Force to bypass gaps & cue H-60 prep fires",
            )
        return (
            "ENABLING", "BTG_RECON", "DISRUPTION ZONE", x_btg_rec_km, 0.50,
            "Establish LP/OP & CSOP screen 5km ahead of obstacle belt",
            "Force early Blue deployment & cue 152mm/120mm disruption fires",
        )

    if branch_type == "ENGINEER":
        if subtype in ("INTEGRATED_ATTACK", "DISPERSED_ATTACK"):
            return (
                "ENABLING", "BREACH_ENGR", "ASSAULT / BREACH", round(2.5 * depth_scale, 2), 0.45,
                "Execute in-stride obstacle breaching (IMR-3M) & flank UMZ denial",
                "Maintain Assault/Exploitation tempo through Blue obstacles",
            )
        return (
            "ENABLING", "ENGR_OBSTACLE", "DISRUPTION / OBSTACLE BELT", x_obs_km, 0.50,
            "Emplace 1.5-2.0km complex AT mine/ditch belt ahead of 1st BN",
            "Canalize Blue columns into EA under 152mm & Kornet fires",
        )

    if branch_type in ("ARTILLERY", "MRL"):
        zone = "EXPLOIT & SUPPORT" if "ATTACK" in subtype else "SUPPORT ZONE"
        slot = "MRL" if branch_type == "MRL" else "DS_ARTY"
        base_x = 9.2 if subtype == "SECURITY_ZONE" else (8.4 if "ATTACK" in subtype else 7.8)
        x_km = round((base_x + idx_in_bucket * 1.0) * depth_scale, 2)
        lat = 0.26 if idx_in_bucket % 2 == 0 else 0.74
        if "ATTACK" in subtype and idx_in_bucket == 0:
            lat = 0.24
        return (
            "ENABLING", slot, zone, x_km, lat,
            "Deliver 24.7km counter-battery, FASCAM, & EA suppression salvos",
            "Disrupt Blue breach/maneuver & cover Guard/Contact disengagement",
        )

    if branch_type == "MORTAR":
        x_km = round(1.8 * depth_scale, 2)
        return (
            "ENABLING", "MORTAR", "BATTLE ZONE", x_km, 0.44,
            "Provide responsive 120mm HE/smoke on pass mouths & dismount pockets",
            "Suppress Blue Javelin overwatch & screen friendly displacement",
        )

    if branch_type == "ADA":
        zone = "EXPLOIT & SUPPORT" if "ATTACK" in subtype else "SUPPORT ZONE"
        if subtype == "SECURITY_ZONE":
            ax, alat = 7.2, 0.56
        elif "ATTACK" in subtype:
            ax, alat = 6.2, 0.76
        else:
            ax, alat = 5.8, 0.74
        return (
            "ENABLING", "SHORAD", zone, round(ax * depth_scale, 2), alat,
            "Maintain overlapping SA-15/17/22 IADS dome from Battle to Rear Zone",
            "Deny Blue Ghost-X/UAS ISR & Rotary Wing JAAT strikes",
        )

    if branch_type == "EW_IW":
        zone = "RECON / SUPPORT" if "ATTACK" in subtype else "SUPPORT ZONE"
        ew_x = 10.4 if subtype == "SECURITY_ZONE" else 9.0
        ew_lat = 0.18 if subtype == "SECURITY_ZONE" else 0.20
        return (
            "ENABLING", "EW_UAS", zone, round(ew_x * depth_scale, 2), ew_lat,
            "Conduct GPS/VHF DF, sUAS C2 jamming & Orlan-10 deep spotting",
            "Sever Blue BDE-to-BN digital C2 & blind drone fires cueing",
        )

    if branch_type == "ATGM":
        if subtype == "SECURITY_ZONE":
            hx = pl_handover_km if pl_handover_km is not None else 3.2
            return (
                "RESERVE", "MBZ_ATR", "MBZ HANDOVER OVERWATCH", round(hx + 0.8, 2), 0.34,
                "Maintain stand-off anti-armor kill sack strictly behind PL Handover",
                "Destroy pursuing Blue elements after Guard breaks contact",
            )
        return (
            "RESERVE", "ATR_OVERWATCH", "BATTLE / HANDOVER", round(2.5 * depth_scale, 2), 0.24,
            "Cover inter-BN Lazy-W seams with 5.5km Kornet overwatch",
            "Seal corridor flanks & block ISV ridge/wadi bypasses",
        )

    if functional_default == "RESERVE" or branch_type == "ARMOR":
        if subtype in ("INTEGRATED_ATTACK", "DISPERSED_ATTACK"):
            # Tank BNs in 24th Tank BTG split across Fixing -> Assault -> Exploitation
            wave_slots = [
                ("FIXING_TK", "FIXING ECHELON", 0.4, 0.26, "Fix lead Blue BPs with long-range 125mm direct fire"),
                ("ASSAULT_TK", "ASSAULT ECHELON", 3.6, 0.52, "Penetrate weakened Blue BP (+15m behind Fixing)"),
                ("EXPLOIT_TK", "EXPLOITATION ECHELON", 6.8, 0.36, "Exploit penetration toward deep BDE objective (+30m)"),
            ]
            wslot, wzone, wx, wlat, wtask = wave_slots[min(idx_in_bucket, 2)]
            frole = "RESERVE" if idx_in_bucket >= 2 else "ACTION"
            return (
                frole, wslot, wzone, round(wx * depth_scale, 2), wlat,
                wtask, "Achieve decisive armored momentum across deep objectives",
            )
        car_x = 8.2 if subtype == "SECURITY_ZONE" else 7.4
        car_lat = 0.80 if subtype == "SECURITY_ZONE" else 0.78
        return (
            "RESERVE", "CAR", "SUPPORT ZONE", round(car_x * depth_scale, 2), car_lat,
            "Stage Counterattack Reserve (CAR) along protected lateral axis",
            "Counter-penetrate or strike exposed Blue flanks upon DP2/DP3 trigger",
        )

    # Default MANEUVER units (MECH_APC, MECH_IFV, MOTORIZED)
    if subtype == "SECURITY_ZONE":
        if idx_in_bucket == 0:
            return (
                "ACTION", "GUARD", "GUARD ZONE (G)", 0.0, 0.48,
                "Fight Guard Battle Position forward of PL Handover to strip Blue CAV/BN",
                "Prevent Blue penetration of Main Battle Zone prior to handover",
            )
        mbz_x = 4.6 if idx_in_bucket == 1 else (6.2 + max(0, idx_in_bucket - 2) * 1.4)
        mbz_lat = 0.72 if idx_in_bucket == 1 else (0.24 if idx_in_bucket == 2 else spread_lat)
        return (
            "RESERVE" if idx_in_bucket >= 2 else "ACTION",
            "MBZ_DEF_BN", "MBZ HANDOVER / REAR", round(mbz_x * depth_scale, 2),
            mbz_lat,
            "Occupy subsequent/handover Battle Positions behind Security Zone",
            "Conduct Passage of Lines for Guard & lock Blue outside MBZ",
        )

    if subtype == "MANEUVER_DEFENSE":
        bounds = [
            ("DISRUPTION", "DISRUPTION FORCE", -1.2),
            ("CONTACT", "CONTACT FORCE", 0.0),
            ("SHIELDING", "SHIELDING FORCE", 5.2),
        ]
        bslot, bzone, bx = bounds[min(idx_in_bucket, 2)]
        return (
            "ACTION", bslot, bzone, round(bx * depth_scale, 2), spread_lat,
            "Engage at maximum effective range then bound rearward 5-7km on smoke cue",
            "Trade space for time while preserving combat power into Support Zone",
        )

    if subtype in ("INTEGRATED_ATTACK", "DISPERSED_ATTACK"):
        atk_lat = 0.74 if (bucket_count == 1 and idx_in_bucket == 0) else spread_lat
        return (
            "ACTION", "FIXING_FORCE", "FIXING / ASSAULT", round((1.2 + idx_in_bucket * 2.6) * depth_scale, 2),
            atk_lat,
            "Advance along parallel AoAs (2-5km lateral) to fix Blue security & flanks",
            "Isolate Blue Battle Zone for armored Assault/Exploitation follow-through",
        )

    # Standard BTG_AREA_DEFENSE: Lazy-W stagger spanning ~5 km laterally & 3.0 km depth
    stagger_x = [0.0, 1.2, 3.0]
    x_km = round(stagger_x[min(idx_in_bucket, 2)] * depth_scale, 2)
    lat = [0.76, 0.22, 0.50][idx_in_bucket % 3] if bucket_count >= 2 else 0.50
    return (
        "ACTION",
        "MDF_1ST_ECH" if idx_in_bucket < 2 else "MDF_DEPTH",
        "BATTLE ZONE",
        x_km,
        lat,
        "Defend interlocked Lazy-W Battle Positions blocking corridor ingress",
        "Fix & destroy Blue assault formations inside primary Engagement Area",
    )


def solve_threattemp(
    db: IPBFoundationDB,
    root_unit_id: str,
    doctemp_id: str,
    prep_state: str = "DELIBERATE",
    adaptation_phase: str = "ADAPTED_MBCT",
    include_dtg_recon: bool = True,
    bda_state: dict[str, Any] | None = None,
) -> CompiledThreatTemp:
    """Compile an unclipped, terrain-free IPB Step-3 Threat Template from DB 1 + DB 2 + ORBAT."""
    if prep_state not in ("DELIBERATE", "HASTY"):
        raise ValueError(f"Unsupported prep_state: {prep_state}")

    root_unit = db.get_orbat_unit(root_unit_id)
    subtree = db.get_orbat_subtree(root_unit_id, max_depth=1)
    d1 = db.get_doctemp_spacing(doctemp_id)
    tpl = d1["template"]

    unit_slant_ov = (bda_state or {}).get("unit_slant_pct", {})
    unit_veh_ov = (bda_state or {}).get("unit_vehicle_current", {})
    root_slant_ov = (bda_state or {}).get("root_slant_pct", {})

    def _override_eq(uid: str, eq_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not unit_veh_ov:
            return eq_rows
        out_eq: list[dict[str, Any]] = []
        for r in eq_rows:
            rc = dict(r)
            key = (uid, rc["vehicle_id"])
            if key in unit_veh_ov:
                rc["qty_current"] = max(0, int(unit_veh_ov[key]))
            out_eq.append(rc)
        return out_eq

    slant_pct = float(
        root_slant_ov.get(
            root_unit_id,
            unit_slant_ov.get(
                root_unit_id,
                root_unit.get("computed_slant_pct") or root_unit.get("current_bda_pct") or 100.0,
            ),
        )
    )
    depth_scale = 1.0 if prep_state == "DELIBERATE" else float(tpl["hasty_depth_scale"])
    front_scale = (1.0 if prep_state == "DELIBERATE" else float(tpl["hasty_frontage_scale"])) * max(
        0.65, min(1.0, slant_pct / 100.0)
    )

    eff_frontage_km = round(0.5 * (float(tpl["total_frontage_min_km"]) + float(tpl["total_frontage_max_km"])) * front_scale, 2)
    eff_depth_km = round(0.5 * (float(tpl["total_depth_min_km"]) + float(tpl["total_depth_max_km"])) * depth_scale, 2)

    bn_to_obs = round(0.5 * (float(tpl["bn_to_obstacle_min_km"] or 0.0) + float(tpl["bn_to_obstacle_max_km"] or 0.0)) * depth_scale, 2)
    obs_to_btg = round(0.5 * (float(tpl["feba_to_btg_recon_min_km"] or 0.0) + float(tpl["feba_to_btg_recon_max_km"] or 0.0)) * depth_scale, 2)
    btg_to_dtg = round(0.5 * (float(tpl["btg_recon_to_dtg_recon_min_km"] or 0.0) + float(tpl["btg_recon_to_dtg_recon_max_km"] or 0.0)) * depth_scale, 2)
    bz_to_sz = round(0.5 * (float(tpl["bz_to_sz_min_km"] or 3.0) + float(tpl["bz_to_sz_max_km"] or 5.0)) * depth_scale, 2)

    subtype = tpl["subtype"]
    if subtype == "AREA_DEFENSE":
        x_obs_km = -bn_to_obs
        x_btg_rec_km = round(-(float(tpl["bn_to_obstacle_max_km"]) + obs_to_btg) * depth_scale, 2)
        x_dtg_rec_km = round(x_btg_rec_km - btg_to_dtg, 2)
        pl_handover_km: float | None = round(3.2 * depth_scale, 2)
    elif subtype == "SECURITY_ZONE":
        x_obs_km = round(-1.2 * depth_scale, 2)
        x_btg_rec_km = round(-4.5 * depth_scale, 2)
        x_dtg_rec_km = round(-12.0 * depth_scale, 2)
        pl_handover_km = round(3.2 * depth_scale, 2)
    elif subtype in ("INTEGRATED_ATTACK", "DISPERSED_ATTACK"):
        x_obs_km = round(-1.0 * depth_scale, 2)
        x_btg_rec_km = round(-4.0 * depth_scale, 2)
        x_dtg_rec_km = round(x_btg_rec_km - max(12.0, btg_to_dtg * 0.65), 2)
        pl_handover_km = None
    else:  # MANEUVER_DEFENSE or RECON_ATTACK
        x_obs_km = round(-1.8 * depth_scale, 2)
        x_btg_rec_km = round(-6.5 * depth_scale, 2)
        x_dtg_rec_km = round(x_btg_rec_km - btg_to_dtg, 2)
        pl_handover_km = round(4.0 * depth_scale, 2)

    # Child units of root
    children = subtree[1:] if len(subtree) > 1 else [root_unit]

    # Bucket counts so Lazy-W / multi-axis elements distribute laterally
    maneuver_branches = ("MECH_APC", "MECH_IFV", "MOTORIZED")
    armor_children = [c for c in children if c["branch_type"] == "ARMOR"]
    maneuver_children = [c for c in children if c["branch_type"] in maneuver_branches]
    fires_children = [c for c in children if c["branch_type"] in ("ARTILLERY", "MRL")]

    raw_elements: list[ThreatTempElement] = []

    # Attach DTG Recon from parent division if enabled
    if include_dtg_recon:
        dtg_rec = db.get_dtg_recon_for_unit(root_unit_id)
        if dtg_rec:
            dtg_uid = dtg_rec["unit_id"]
            dtg_eq = _override_eq(dtg_uid, dtg_rec.get("top_equipment", []))
            dtg_cap = _summarize_unit_capabilities(dtg_eq)
            if dtg_uid in unit_slant_ov:
                dtg_bda = float(unit_slant_ov[dtg_uid])
            elif bda_state and dtg_cap["qty_authorized"] > 0:
                dtg_bda = round(100.0 * dtg_cap["qty_current"] / max(1, dtg_cap["qty_authorized"]), 1)
            else:
                dtg_bda = float(dtg_rec.get("computed_slant_pct") or dtg_rec["current_bda_pct"])
            base_score, hvt_rat = _slot_base_hvt("DTG_RECON", dtg_rec["branch_type"], dtg_cap)
            if dtg_bda <= 15.0:
                base_score *= 0.15
                hvt_rat = f"[DESTROYED {dtg_bda:.0f}%] {hvt_rat}"
            raw_elements.append(
                ThreatTempElement(
                    unit_id=dtg_uid,
                    designation=dtg_rec["designation"],
                    short_label=dtg_rec["short_label"],
                    echelon_id=dtg_rec["echelon_id"],
                    branch_type=dtg_rec["branch_type"],
                    command_rel="OPCON",
                    functional_role="ENABLING",
                    doctrinal_slot="DTG_RECON",
                    zone_name="DTG DEEP RECON" if "ATTACK" in subtype else "DISRUPTION / DEEP",
                    wff="INTELLIGENCE",
                    x_km_from_feba=x_dtg_rec_km,
                    lateral_frac=0.52,
                    task="Infiltrate deep terrain 10km ahead of BTG Recon to cue long-range fires",
                    purpose="Detect Blue TAA departure & Main Effort axis 6-12h before FEBA contact",
                    equipment_summary=dtg_cap["summary"],
                    qty_current=dtg_cap["qty_current"],
                    qty_authorized=dtg_cap["qty_authorized"],
                    bda_pct=dtg_bda,
                    max_df_range_m=dtg_cap["max_df_range_m"],
                    max_if_range_m=dtg_cap["max_if_range_m"],
                    max_ada_range_m=dtg_cap["max_ada_range_m"],
                    max_ew_range_m=dtg_cap["max_ew_range_m"],
                    limiting_slope_deg=dtg_cap["limiting_slope_deg"],
                    road_tether_m=dtg_cap["road_tether_m"],
                    hvt_score=round(base_score * (0.4 + 0.6 * dtg_bda / 100.0), 1),
                    hvt_rationale=hvt_rat,
                )
            )

    for ch in children:
        btype = ch["branch_type"]
        if btype in maneuver_branches:
            b_idx, b_cnt = maneuver_children.index(ch), len(maneuver_children)
        elif btype == "ARMOR":
            b_idx, b_cnt = armor_children.index(ch), len(armor_children)
        elif btype in ("ARTILLERY", "MRL"):
            b_idx, b_cnt = fires_children.index(ch), len(fires_children)
        else:
            b_idx, b_cnt = 0, 1

        frole, slot, zone, x_km, lat_f, task, purpose = _assign_role_placement(
            b_idx, b_cnt, btype, ch["functional_default"], subtype, depth_scale,
            x_obs_km, x_btg_rec_km, x_dtg_rec_km, pl_handover_km
        )
        ch_uid = ch["unit_id"]
        ch_eq = _override_eq(ch_uid, ch.get("top_equipment", []))
        cap = _summarize_unit_capabilities(ch_eq)
        if ch_uid in unit_slant_ov:
            bda = float(unit_slant_ov[ch_uid])
        elif bda_state and cap["qty_authorized"] > 0:
            bda = round(100.0 * cap["qty_current"] / max(1, cap["qty_authorized"]), 1)
        else:
            bda = float(ch.get("computed_slant_pct") or ch["current_bda_pct"])
        base_score, hvt_rat = _slot_base_hvt(slot, btype, cap)
        if bda <= 15.0:
            base_score *= 0.15
            hvt_rat = f"[DESTROYED {bda:.0f}%] {hvt_rat}"
        score = round(base_score * (0.4 + 0.6 * min(100.0, bda) / 100.0), 1)
        raw_elements.append(
            ThreatTempElement(
                unit_id=ch["unit_id"],
                designation=ch["designation"],
                short_label=ch["short_label"],
                echelon_id=ch["echelon_id"],
                branch_type=btype,
                command_rel=ch["command_rel"],
                functional_role=frole,
                doctrinal_slot=slot,
                zone_name=zone,
                wff=ch["wff"],
                x_km_from_feba=x_km,
                lateral_frac=round(lat_f, 2),
                task=task,
                purpose=purpose,
                equipment_summary=cap["summary"],
                qty_current=cap["qty_current"],
                qty_authorized=cap["qty_authorized"],
                bda_pct=bda,
                max_df_range_m=cap["max_df_range_m"],
                max_if_range_m=cap["max_if_range_m"],
                max_ada_range_m=cap["max_ada_range_m"],
                max_ew_range_m=cap["max_ew_range_m"],
                limiting_slope_deg=cap["limiting_slope_deg"],
                road_tether_m=cap["road_tether_m"],
                hvt_score=score,
                hvt_rationale=hvt_rat,
            )
        )

    # Always include parent BTG/DTG Tactical TOC as explicit C2 node in Support Zone
    toc_base = 10.6 if subtype == "SECURITY_ZONE" else (9.6 if "ATTACK" in subtype else 9.2)
    toc_lat = 0.58 if subtype == "SECURITY_ZONE" else (0.62 if "ATTACK" in subtype else 0.56)
    toc_x = round(toc_base * depth_scale, 2)
    raw_elements.append(
        ThreatTempElement(
            unit_id=f"{root_unit_id}_TOC",
            designation=f"{root_unit['short_label']} Main / Tactical TOC",
            short_label=f"{root_unit['short_label']} TOC",
            echelon_id=root_unit["echelon_id"],
            branch_type="HQ_CMD",
            command_rel="ORGANIC",
            functional_role="C2",
            doctrinal_slot="TOC",
            zone_name="SUPPORT ZONE",
            wff="COMMAND_CONTROL",
            x_km_from_feba=toc_x,
            lateral_frac=toc_lat,
            task="Synchronize Battle Zone handover, CAR/ATR commitment & DIVARTY fires",
            purpose="Preserve OPFOR decision cycle inside terrain-masked Support Zone",
            equipment_summary="BMP-1KSH / BTR-80 KSH",
            qty_current=2,
            qty_authorized=2,
            bda_pct=slant_pct,
            max_df_range_m=0.0,
            max_if_range_m=0.0,
            max_ada_range_m=0.0,
            max_ew_range_m=0.0,
            limiting_slope_deg=18.0,
            road_tether_m=1200.0,
            hvt_score=round(79.0 * (0.4 + 0.6 * slant_pct / 100.0), 1),
            hvt_rationale="BTG Tactical C2 nexus synchronizing DP1-DP3 branches",
        )
    )

    elements = sorted(raw_elements, key=lambda e: (e.x_km_from_feba, -e.lateral_frac))

    # Functional Task-Org Breakout (ACTION / ENABLING / RESERVE / C2)
    breakout: dict[str, list[str]] = {"ACTION": [], "ENABLING": [], "RESERVE": [], "C2": []}
    for e in elements:
        breakout[e.functional_role].append(f"{e.short_label} ({e.qty_current}/{e.qty_authorized})")

    # Synthesize Task & Purpose across all 6 Warfighting Functions
    wff_defs = [
        (
            "INTELLIGENCE",
            "Establish 2-tier DTG (-10km ahead) + BTG Recon screen to locate Blue Main Effort",
            "Eliminate operational surprise & cue deep 152mm/MRL salvos prior to FEBA",
            "Adapted MBCT: deploy extra flank CSOPs on >18 deg saddles against ISV foot bypass",
        ),
        (
            "MOVEMENT_MANEUVER",
            "Fix Blue forward formations across staggered BPs/Guard & strike flanks with CAR/ATR",
            "Canalize Blue columns into EA while holding decisive reserve behind PL Handover",
            "Day-1 legacy valley EAs fail vs ISVs bypassing ridges; expand lateral keyhole BPs",
        ),
        (
            "FIRES",
            "Mass 152mm SP/MRL & 120mm mortars on choke exits, AT obstacles & break-contact cues",
            "Attrit unarmored M1301 ISVs at dismount pockets (2.5km short of FEBA) & suppress Javelins",
            "Prioritize HE-VT airburst over ISV dismount staging flats & wadi junctions",
        ),
        (
            "PROTECTION",
            "Integrate 1.5-2km complex obstacles with SA-15/17/22 IADS & dug-in survivability",
            "Deny Blue mobility, Ghost-X sUAS target cueing & RW attack aviation",
            "Shift UMZ dynamic minefields to flank wadis once ISVs dismount off MSRs",
        ),
        (
            "COMMAND_CONTROL",
            "Mask TOC & Zhitel/Leer-3 EW emitters in zero-FLOT-LOS Support Zone pockets",
            "Maintain unbroken C2 while degrading Blue BDE-to-BN digital/GPS links",
            "Rotate EW frequency sweeps to disrupt Blue MFRC autonomous sUAS swarms",
        ),
        (
            "SUSTAINMENT",
            "Pre-stock 2nd-echelon 152mm ammo & class III/V caches along protected lateral ASRs",
            "Sustain multi-day BTG combat slant before 1 MTZD DIV relief (D+3/D+4)",
            "Protect rear MSR resupply columns from Blue dismounted Javelin stay-behind ambush",
        ),
    ]
    wff_matrix: list[WffTaskPurpose] = []
    for wkey, wtask, wpurp, wad in wff_defs:
        matched = [e.short_label for e in elements if e.wff == wkey]
        if wkey == "SUSTAINMENT" and not matched:
            matched = [f"{root_unit['short_label']} CSS / Trains (+10km Rear)"]
        wff_matrix.append(
            WffTaskPurpose(
                wff=wkey,
                elements=matched,
                task=wtask,
                purpose=wpurp,
                mbct_adaptation_note=wad,
            )
        )

    hvt_list = sorted(elements, key=lambda e: e.hvt_score, reverse=True)[:6]

    return CompiledThreatTemp(
        root_unit_id=root_unit_id,
        root_designation=root_unit["designation"],
        doctemp_id=doctemp_id,
        doctemp_name=tpl["name"],
        category=tpl["category"],
        subtype=subtype,
        prep_state=prep_state,
        adaptation_phase=adaptation_phase,
        effective_frontage_km=eff_frontage_km,
        effective_depth_km=eff_depth_km,
        bn_to_obstacle_km=bn_to_obs,
        obs_to_btg_recon_km=obs_to_btg,
        btg_to_dtg_recon_km=btg_to_dtg,
        bz_to_sz_km=bz_to_sz,
        pl_handover_km=pl_handover_km,
        combat_slant_pct=slant_pct,
        elements=elements,
        functional_breakout=breakout,
        wff_matrix=wff_matrix,
        hvt_list=hvt_list,
        contact_layers=d1["contact_layers"],
        dsm_rules=d1["dsm_rules"],
        spacing_rules=d1["spacing_rules"],
    )


def build_standard_threattemp_catalog(out_dir: str | Path | None = None) -> list[tuple[Path, Path]]:
    from ipb_compiler.layer3_threattemp.render_threattemp_svg import render_threattemp_svg

    base = Path(out_dir) if out_dir else Path(__file__).resolve().parents[2] / "out"
    json_dir = base / "threattemps_json"
    svg_dir = base / "threattemps_svg"
    json_dir.mkdir(parents=True, exist_ok=True)
    svg_dir.mkdir(parents=True, exist_ok=True)

    runs = [
        ("BTG_21_MECH_APC", "BTG_AREA_DEFENSE", "DELIBERATE", "ADAPTED_MBCT"),
        ("BTG_21_MECH_APC", "SEC_ZONE_COUNTER_RECON", "DELIBERATE", "ADAPTED_MBCT"),
        ("BTG_111_MECH_IFV", "BTG_AREA_DEFENSE", "DELIBERATE", "ADAPTED_MBCT"),
        ("BTG_24_TANK", "BTG_INTEGRATED_ATTACK", "DELIBERATE", "ADAPTED_MBCT"),
    ]
    outputs: list[tuple[Path, Path]] = []
    with IPBFoundationDB() as db:
        for uid, dtid, prep, adapt in runs:
            tt = solve_threattemp(db, uid, dtid, prep_state=prep, adaptation_phase=adapt)
            stem = f"{uid}__{dtid}"
            jp = json_dir / f"{stem}.json"
            sp = svg_dir / f"{stem}.svg"
            jp.write_text(json.dumps(tt.to_dict(), indent=2))
            render_threattemp_svg(tt, out_path=sp)
            outputs.append((jp, sp))
    return outputs


if __name__ == "__main__":
    for jp, sp in build_standard_threattemp_catalog():
        print(f"Wrote THREATTEMP: {jp} | {sp}")
