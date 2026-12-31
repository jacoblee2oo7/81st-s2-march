"""Data-Driven Company & Battery Task and Purpose Matrix Engine for Catalog Backsides.

Reads each Scenario's verified GeoJSON (`SUBUNIT_BP`, `ORBAT_UNIT`, `EA`, `COUNTERATTACK_AXIS`)
along with Quadrant NAIs from `IPBFoundationDB` to synthesize authentic FM 3-90 / TC 7-100.2
company- and battery-level Task & Purpose tables tailored to terrain, flank geometry,
adaptation phase (`UNADAPTED_DAY1` vs `ADAPTED_MBCT`), and doctrinal slot.
"""

from __future__ import annotations

import html
import json
import math
import re
from pathlib import Path
from typing import Any, Sequence

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer4b_eventtemp.eventtemp_solver import utm11n_to_mgrs
from ipb_compiler.layer8_catalog.catalog_diagrams import milstd_icon_for_unit
from ipb_compiler.layer8_catalog.vector_overlay_bridge import _compact_sub_label


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _poly_centroid(coords: Sequence[Sequence[float]]) -> tuple[float, float]:
    pts = list(coords[:-1]) if len(coords) > 3 and coords[0] == coords[-1] else list(coords)
    if not pts:
        return (0.0, 0.0)
    return (
        sum(float(c[0]) for c in pts) / len(pts),
        sum(float(c[1]) for c in pts) / len(pts),
    )


def _nearest_nai(x: float, y: float, nais: Sequence[dict[str, Any]]) -> str:
    best_code = "NAI"
    best_d = float("inf")
    for n in nais:
        nx0, ny0, nx1, ny1 = float(n["xmin"]), float(n["ymin"]), float(n["xmax"]), float(n["ymax"])
        if nx0 <= x <= nx1 and ny0 <= y <= ny1:
            return str(n["nai_code"])
        cx, cy = 0.5 * (nx0 + nx1), 0.5 * (ny0 + ny1)
        d = math.hypot(x - cx, y - cy)
        if d < best_d:
            best_d = d
            best_code = str(n["nai_code"])
    return best_code


def _flank_sector(
    sx: float,
    sy: float,
    ea_xy: tuple[float, float],
    bn_xy: tuple[float, float] | None = None,
) -> str:
    dx, dy = sx - ea_xy[0], sy - ea_xy[1]
    if abs(dy) > max(450.0, 0.65 * abs(dx)):
        return "north flank" if dy > 0 else "south flank"
    if bn_xy is not None:
        if sy - bn_xy[1] > 350.0:
            return "north flank"
        if sy - bn_xy[1] < -350.0:
            return "south flank"
    return "center corridor"


def _ord_index(sub_id: str, lbl: str) -> int:
    for ch in (lbl.split("/")[0], sub_id):
        for c in str(ch):
            if c.isdigit():
                return int(c)
    return 1


def _build_single_task_purpose(
    row: dict[str, Any],
    ea_name: str,
    doctemp_id: str,
    adaptation_phase: str,
    catk_cov_pct: int | None,
    has_sub_bp: bool,
    obs_counts: dict[str, int] | None = None,
) -> tuple[str, str, str]:
    """Return `(badge_role, verb, body_text)` concise enough to fit on 1 table line."""
    slot = str(row["slot"])
    bt = str(row["branch_type"])
    nai = str(row["nai"])
    flank = str(row["flank"])
    ord_i = int(row["ord"])
    is_adapted = "ADAPTED" in str(adaptation_phase).upper()
    is_attack = doctemp_id == "BTG_INTEGRATED_ATTACK"
    is_seczone = doctemp_id == "SEC_ZONE_COUNTER_RECON"
    ea_los = float(row.get("ea_los_pct", 0.0))

    # Action Maneuver Companies
    if bt in ("MECH_APC", "MECH_IFV", "MOTORIZED", "ARMOR") and slot in (
        "GUARD", "MDF_1ST_ECH", "MDF_DEPTH", "MBZ_DEF_BN", "CAR", "FIXING_TK", "ASSAULT_TK", "EXPLOIT_TK",
    ):
        if is_attack:
            if slot == "FIXING_TK":
                if bt == "ARMOR":
                    v = "FIX" if ord_i != 2 else "SUPPRESS"
                    return ("Fix Echelon", v, f"Blue guard along {nai} {flank} IOT prevent repositioning")
                v = "SUPPORT BY FIRE" if ord_i == 1 else "FIX"
                return ("Fix Escort", v, f"Blue ISV strongpoints in {nai} IOT mask {ea_name} tank breach")
            if slot == "ASSAULT_TK":
                v = "PENETRATE" if ord_i == 1 else ("SEIZE" if ord_i == 2 else "CLEAR")
                return ("Assault Echelon", v, f"{ea_name} ridge shoulders IOT open Central breach lane")
            if slot == "EXPLOIT_TK":
                v = "EXPLOIT" if ord_i != 3 else "FOLLOW & ASSUME"
                return ("Exploit Echelon", v, f"{nai} west behind Assault Tk IOT seize Barasu/K1 exit")

        if slot == "GUARD":
            if ord_i == 1:
                return ("Guard Keyhole", "DISRUPT", f"Blue lead at {ea_name} entry IOT force premature dismount")
            if ord_i == 2:
                tgt = f"{nai} {flank}; prep (P) BP 1A" if has_sub_bp else f"{nai} {flank}"
                return ("Guard Flank", "DELAY", f"along {tgt} IOT gain time for MBZ handover")
            return ("Guard Choke", "FIX", f"lead ISV co at {ea_name} defile IOT enable ATGM & arty")

        if slot == "MDF_1ST_ECH":
            if is_adapted:
                if ord_i == 1:
                    return ("Keyhole Co", "FIX", f"Blue lead in {ea_name} center IOT hold in 1x/2x DF sector")
                if ord_i == 2:
                    return ("Flank Wadi", "BLOCK", f">18 deg ISV bypass along {flank} ({nai}) IOT deny envelopment")
                return ("Corridor Flank", "DESTROY", f"dismounts crossing {nai} {flank} IOT protect BN seam")
            if ord_i == 1:
                return ("Valley Defense", "DEFEND", f"BP blocking MSR in {ea_name} IOT destroy Blue armor lead")
            return ("EA Shoulder", "FIX", f"Blue axis on {flank} ({nai}) IOT mass 1st-ech DF into {ea_name}")

        if slot in ("MDF_DEPTH", "MBZ_DEF_BN"):
            if ord_i == 1:
                return ("Depth / Handover", "BLOCK", f"{nai} exit along PL Handover IOT defeat guard bypass")
            if ord_i == 2:
                return ("Depth Keyhole", "RETAIN", f"{flank} ridge in {nai} IOT anchor 2nd-echelon fires")
            return ("BN Counter-Pen", "CONTAIN", f"infiltration in {nai} IOT preserve CATK launch corridor")

        if slot == "CAR":
            cov_s = f" ({catk_cov_pct}% exp)" if catk_cov_pct is not None else ""
            if "2411" in row["label"] or "1411" in row["label"] or ord_i == 4:
                return ("Reserve Guard", "SCREEN", f"CAR assembly at {nai} IOT protect tank CATK flank")
            if ord_i == 1:
                return ("CAR Lead Co", "COUNTERATTACK", f"via covered route{cov_s} into {ea_name} IOT destroy Blue")
            return ("CAR Follow Co", "DESTROY", f"Blue lead in {ea_name} behind lead tk IOT restore FEBA")

    # Anti-Tank Reserve & Overwatch
    if slot in ("MBZ_ATR", "ATR_OVERWATCH"):
        v = "BLOCK" if is_seczone else "DESTROY"
        is_att = ("ATT" in row["subunit_id"].upper()) or ("DIV" in row["full_label"].upper())
        if is_att:
            return ("ATR Overwatch", "ISOLATE", f"{nai} >18 deg flank saddles IOT deny ISV bypass")
        return ("ATR Choke", v, f"{ea_name} choke & PL Handover IOT defeat armored punch")

    # Forward / Attached AT-EN Platoons inside maneuver BNs
    if bt == "ATGM":
        return ("BN AT/EN Team", "DESTROY", f"lead vehicles in {nai} IOT cover {row['parent_short']} obstacle")

    # Recon / CSOP
    if bt == "RECON":
        if slot == "DTG_RECON":
            return ("DTG Screen", "RECON", f"west approaches (off-map {nai}) IOT ID Blue main effort")
        if "CSOP" in row["subunit_id"].upper():
            return ("CSOP Ambush", "DISRUPT", f"Blue scouts from {flank} saddle IOT mask guard keyhole")
        return ("BTG OP Screen", "SCREEN", f"{nai} from flank OP spurs IOT cue fires & handover")

    # Indirect Fires (SP Arty, Grad, Mortar, Radar)
    if bt in ("ARTILLERY", "MRL"):
        up_lbl = row["label"].upper()
        if "PRIMA" in up_lbl or "CBR" in up_lbl or "RADAR" in up_lbl:
            return ("Counterfire", "CUE", f"Blue M777A2 / mortar origins IOT suppress w/ 2S19/Grad")
        if "GRAD" in up_lbl or ord_i == 3:
            return ("MRL / Deep", "NEUTRALIZE", f"Blue dismount AA & DML in {nai} IOT disrupt assault")
        if "251" in up_lbl:
            return ("Div Arty Gp", "SUPPRESS", f"50m blind TRP 101-103 in {ea_name} from 0%-LOS mask IOT mass FFE")
        return ("DS 2S19 Bty", "SUPPRESS", f"{ea_name} (50m blind TRP 101-103) from {nai} mask IOT fix Blue lead")

    if bt == "MORTAR":
        return ("BN 120mm Mtr", "OBSCURE/FIX", f"Blue dismounts at {ea_name} from defilade IOT isolate BPs")

    # Air Defense
    if bt == "ADA":
        up_lbl = row["label"].upper()
        if "SA-17" in up_lbl or "BUK" in up_lbl:
            return ("Med SAM", "DEFEND", f"BTG fires & CAR at {nai} IOT deny Blue CAS / UAS")
        return ("SHORAD", "PROTECT", f"1st-echelon BPs in {nai} IOT defeat Raven/Coyote UAS")

    # Engineer & EW
    if bt == "ENGINEER":
        oc = obs_counts or {}
        if is_attack or slot == "BREACH_ENGR":
            umz_s = " + flank (P) UMZ" if oc.get("scat", 0) > 0 else ""
            return ("Assault Engr", "BREACH", f"Blue obstacles at {ea_name}{umz_s} IOT pass Assault Tk")
        umz_s = f" + {oc.get('scat', 1)}x (P) UMZ" if oc.get("scat", 0) > 0 else ""
        return ("Engr Obstacle", "EMPLACE", f"AT belt (50m gap) & ditch{umz_s} IOT turn/fix Blue in {ea_name}")

    if bt in ("EW", "EW_IW"):
        up_fl = str(row.get("full_label", row["label"])).upper()
        if "CBR" in up_fl or "RADAR" in up_fl or "PRIMA" in up_fl:
            return ("Counterfire", "CUE", "Blue M777A2 / mortar origins IOT suppress w/ fires")
        return ("EW / UAS Det", "DEGRADE", "Blue ATAK, FBCB2 & Excalibur GPS IOT desynchronize breach")

    return ("BTG Support", "SUPPORT", f"{ea_name} defense from {nai} defilade IOT sustain tempo")


def extract_company_task_purpose_rows(
    geojson_path: str | Path,
    db: IPBFoundationDB,
    window: dict[str, Any],
    doctemp_id: str,
    adaptation_phase: str,
) -> dict[str, Any]:
    """Extract grounded company/battery rows split cleanly into Maneuver vs Support columns."""
    gj = json.loads(Path(geojson_path).read_text(encoding="utf-8"))
    nais = db.get_quadrant_nais()
    xmin, xmax = float(window["xmin"]), float(window["xmax"])
    ymin, ymax = float(window["ymin"]), float(window["ymax"])

    ea_xy = (0.5 * (xmin + xmax), 0.5 * (ymin + ymax))
    ea_name = "EA"
    bn_coords: dict[str, tuple[float, float]] = {}
    bn_short: dict[str, str] = {}
    catk_cov_pct: int | None = None
    has_sub_bp = False
    obs_counts: dict[str, int] = {"fix": 0, "turn": 0, "ditch": 0, "scat": 0}
    raw_subs: list[dict[str, Any]] = []

    for feat in gj.get("features", []):
        p = feat.get("properties") or {}
        fc = str(p.get("feature_class", ""))
        if fc == "MINEFIELD_FIX":
            obs_counts["fix"] += 1
        elif fc == "MINEFIELD_TURN":
            obs_counts["turn"] += 1
        elif fc == "AT_DITCH":
            obs_counts["ditch"] += 1
        elif fc == "MINEFIELD_SCAT":
            obs_counts["scat"] += 1
        elif fc == "EA":
            ea_name = str(p.get("label") or "EA")
            cen = p.get("center_xy")
            if isinstance(cen, (list, tuple)) and len(cen) >= 2:
                ea_xy = (float(cen[0]), float(cen[1]))
            else:
                ring = (feat.get("geometry") or {}).get("coordinates", [[]])[0]
                if len(ring) >= 3:
                    ea_xy = _poly_centroid(ring)
        elif fc == "ORBAT_UNIT":
            c = (feat.get("geometry") or {}).get("coordinates", [])
            uid = str(p.get("unit_id", ""))
            if uid and len(c) >= 2:
                bn_coords[uid] = (float(c[0]), float(c[1]))
                bn_short[uid] = str(p.get("short_label", uid))
        elif fc == "COUNTERATTACK_AXIS":
            ev = p.get("ab2_covered_exposed_frac")
            if ev is not None:
                catk_cov_pct = round(100.0 * float(ev))
        elif fc == "SUBSEQUENT_BP":
            has_sub_bp = True
        elif fc == "SUBUNIT_BP":
            if str(p.get("doctrinal_slot", "")) == "TOC" or str(p.get("branch_type", "")) == "HQ_CMD":
                continue
            ring = (feat.get("geometry") or {}).get("coordinates", [[]])[0]
            cx, cy = _poly_centroid(ring)
            puid = str(p.get("parent_unit_id", ""))
            lbl = str(p.get("short_label", p.get("subunit_id", "")))
            raw_subs.append({
                "subunit_id": str(p.get("subunit_id", "")),
                "parent_unit_id": puid,
                "parent_short": bn_short.get(puid, puid),
                "label": _compact_sub_label(lbl.replace("AD Bty ", "AD ").replace("FA BN (+) ", "FA ").replace("FA (+) ", "FA "))[:16],
                "full_label": lbl,
                "echelon": str(p.get("echelon", "CO")),
                "branch_type": str(p.get("branch_type", "")),
                "slot": str(p.get("doctrinal_slot", "")),
                "veh": int(p.get("vehicle_count", 0)),
                "eq": str(p.get("equipment", "")),
                "ea_los_pct": float(p.get("ea_los_pct", 0.0)),
                "cx": cx,
                "cy": cy,
                "on_map": (xmin <= cx <= xmax and ymin <= cy <= ymax),
                "mgrs6": utm11n_to_mgrs(cx, cy, digits=6),
                "nai": _nearest_nai(cx, cy, nais),
                "flank": _flank_sector(cx, cy, ea_xy, bn_coords.get(puid)),
                "ord": _ord_index(str(p.get("subunit_id", "")), lbl),
            })

    # Refresh parent_short after single pass
    for r in raw_subs:
        r["parent_short"] = bn_short.get(r["parent_unit_id"], r["parent_unit_id"])
        r["flank"] = _flank_sector(r["cx"], r["cy"], ea_xy, bn_coords.get(r["parent_unit_id"]))

    # Consolidate repetitive detachments ONLY when > 26 non-TOC subunits (so 40-subunit APC BTG prints 15+15 clean rows)
    rows = raw_subs
    if len(raw_subs) > 26:
        consolidated: list[dict[str, Any]] = []
        groups: dict[str, list[dict[str, Any]]] = {}
        for r in raw_subs:
            sid = r["subunit_id"]
            puid = r["parent_unit_id"]
            lbl_u = r["full_label"].upper()
            gkey: str | None = None
            if puid == "BN_2_REC":
                gkey = "DTG_REC_GRP"
            elif "251 FA" in lbl_u:
                gkey = "FA_251_GRP"
            elif "PRIMA" in lbl_u or "RADAR" in lbl_u or "CBR" in lbl_u:
                gkey = "RADAR_GRP"
            elif puid in ("BN_212_APC", "BN_213_APC") and r["branch_type"] in ("MORTAR", "ATGM"):
                gkey = f"{puid}_SUP"
            elif puid == "BN_21_AD":
                gkey = "AD_GRP"
            if gkey:
                groups.setdefault(gkey, []).append(r)
            else:
                consolidated.append(r)

        def _merge_grp(gitems: list[dict[str, Any]], new_lbl: str, pref_bt: str | None = None) -> dict[str, Any]:
            base = dict(gitems[0])
            base["label"] = new_lbl
            base["veh"] = sum(int(x["veh"]) for x in gitems)
            if pref_bt:
                base["branch_type"] = pref_bt
            base["mgrs6"] = gitems[0]["mgrs6"]
            base["on_map"] = any(x["on_map"] for x in gitems)
            return base

        if "DTG_REC_GRP" in groups:
            consolidated.append(_merge_grp(groups["DTG_REC_GRP"], "1-3/2nd REC [DTG]", "RECON"))
        if "FA_251_GRP" in groups:
            consolidated.append(_merge_grp(groups["FA_251_GRP"], "1-3/251 2S19 [Att]", "ARTILLERY"))
        if "RADAR_GRP" in groups:
            consolidated.append(_merge_grp(groups["RADAR_GRP"], "2511 Prima / CBR", "ARTILLERY"))
        if "AD_GRP" in groups:
            consolidated.append(_merge_grp(groups["AD_GRP"], "21st AD (SA-17/22)", "ADA"))
        for pkey in ("BN_212_APC_SUP", "BN_213_APC_SUP"):
            if pkey in groups:
                bn_num = "212" if "212" in pkey else "213"
                consolidated.append(_merge_grp(groups[pkey], f"{bn_num} Mtr & AT/EN", "MORTAR"))
        rows = consolidated

    maneuver_slots = {"GUARD", "MDF_1ST_ECH", "MDF_DEPTH", "MBZ_DEF_BN", "CAR", "FIXING_TK", "ASSAULT_TK", "EXPLOIT_TK", "MBZ_ATR", "ATR_OVERWATCH"}
    maneuver_rows: list[dict[str, Any]] = []
    support_rows: list[dict[str, Any]] = []

    def _slot_order(r: dict[str, Any]) -> tuple[int, str, int]:
        pri = {
            "GUARD": 0, "FIXING_TK": 0, "MDF_1ST_ECH": 1, "ASSAULT_TK": 1,
            "MDF_DEPTH": 2, "MBZ_DEF_BN": 2, "EXPLOIT_TK": 2,
            "MBZ_ATR": 3, "ATR_OVERWATCH": 3, "CAR": 4,
            "BTG_RECON": 0, "DTG_RECON": 1, "ENGR_OBSTACLE": 2, "BREACH_ENGR": 2,
            "MORTAR": 3, "DS_ARTY": 4, "SHORAD": 5, "EW_UAS": 6,
        }.get(r["slot"], 9)
        return (pri, r["parent_unit_id"], r["ord"])

    for r in sorted(rows, key=_slot_order):
        role_tag, verb, body = _build_single_task_purpose(
            r, ea_name=ea_name, doctemp_id=doctemp_id,
            adaptation_phase=adaptation_phase, catk_cov_pct=catk_cov_pct,
            has_sub_bp=has_sub_bp, obs_counts=obs_counts,
        )
        grid_txt = r["mgrs6"] if r["on_map"] else f"{r['mgrs6']}*"
        p_xy = bn_coords.get(r["parent_unit_id"])
        p_mgrs = utm11n_to_mgrs(p_xy[0], p_xy[1], digits=6) if p_xy else grid_txt
        entry = {
            "subunit_id": r["subunit_id"],
            "parent_unit_id": r["parent_unit_id"],
            "parent_short": r["parent_short"],
            "parent_mgrs6": p_mgrs,
            "label": r["label"],
            "full_label": r["full_label"],
            "echelon": r["echelon"],
            "veh": r["veh"],
            "mgrs6": grid_txt,
            "nai": r["nai"],
            "role_tag": role_tag,
            "verb": verb,
            "body": body,
            "slot": r["slot"],
            "branch_type": r["branch_type"],
        }
        is_man = (
            r["slot"] in maneuver_slots
            and r["branch_type"] in ("MECH_APC", "MECH_IFV", "MOTORIZED", "ARMOR", "ATGM")
            and "AT/EN" not in r["full_label"].upper()
        )
        if is_man:
            maneuver_rows.append(entry)
        else:
            support_rows.append(entry)

    btg_info = _build_btg_mission(
        ea_name=ea_name,
        doctemp_id=doctemp_id,
        adaptation_phase=adaptation_phase,
        bn_short=bn_short,
        catk_cov_pct=catk_cov_pct,
    )
    maneuver_groups = _group_rows_by_bn(
        maneuver_rows, is_maneuver=True, ea_name=ea_name, doctemp_id=doctemp_id,
        adaptation_phase=adaptation_phase, catk_cov_pct=catk_cov_pct, obs_counts=obs_counts,
    )
    support_groups = _group_rows_by_bn(
        support_rows, is_maneuver=False, ea_name=ea_name, doctemp_id=doctemp_id,
        adaptation_phase=adaptation_phase, catk_cov_pct=catk_cov_pct, obs_counts=obs_counts,
    )

    return {
        "ea_name": ea_name,
        "intent": btg_info["mission"],
        "btg_mission": btg_info["mission"],
        "btg_task": btg_info["task"],
        "btg_purpose": btg_info["purpose"],
        "maneuver_rows": maneuver_rows,
        "support_rows": support_rows,
        "maneuver_groups": maneuver_groups,
        "support_groups": support_groups,
    }


def _build_btg_mission(
    ea_name: str,
    doctemp_id: str,
    adaptation_phase: str,
    bn_short: dict[str, str],
    catk_cov_pct: int | None,
) -> dict[str, str]:
    """Synthesize FM 5-0 BTG Mission Statement + explicit BTG Task & Purpose."""
    is_adapted = str(adaptation_phase).upper().startswith("ADAPTED")
    all_lbls = " ".join(bn_short.values()).upper()
    if "111" in all_lbls:
        btg_who = "111th Mech (IFV) BTG"
    elif re.search(r"\b12TH\b|\b121ST\b", all_lbls):
        btg_who = "12th Motorized (APC) BTG"
    elif re.search(r"\b24TH\b|\b241ST\b", all_lbls):
        btg_who = "24th Tank BTG"
    else:
        btg_who = "21st Mech (APC) BTG"

    if doctemp_id == "BTG_INTEGRATED_ATTACK":
        return {
            "mission": f"O/O D+2, {btg_who} conducts a spoiling attack W through Central Corridor to penetrate & destroy 81st MBCT at {ea_name} IOT seize Barasu & disrupt momentum.",
            "task": f"Fix Blue guard west of {ea_name} w/ 241st Tk, penetrate Central Corridor w/ 242nd Tk Assault Bn, & exploit west w/ 243rd Tk.",
            "purpose": f"Restore Division initiative & deny 81st MBCT consolidation east of K1 Razish.",
        }
    if doctemp_id == "SEC_ZONE_COUNTER_RECON":
        cov_s = f" ({catk_cov_pct}% exp)" if catk_cov_pct is not None else ""
        return {
            "mission": f"NLT D+1 0600, {btg_who} establishes a Security Zone astride K4 Whale Gap to disrupt & canalize 81st MBCT in {ea_name} IOT preserve Div MBZ & enable CATK.",
            "task": f"Screen NAI 401/406 from flank OPs, delay Blue lead in {ea_name} w/ 211th Guard + AT/EN belts, & launch covered 214th Tk CATK{cov_s}.",
            "purpose": f"Prevent premature MBZ penetration & strip Blue recon/mobility before main battle handover.",
        }
    if "111" in btg_who:
        return {
            "mission": f"NLT D+1 0600, {btg_who} defends Central Corridor (K1 Razish) w/ BMP-3M keyholes to block & destroy Blue lead in {ea_name} IOT retain Siberian Ridge.",
            "task": f"Interlock 100mm/30mm DF keyholes & AT/UMZ belts across {ea_name}; hold 111th Tk/AT Reserve for counterpenetration.",
            "purpose": f"Deny 81st MBCT corridor breakout through Razish & Barasu approaches.",
        }
    if "12TH" in btg_who.upper():
        return {
            "mission": f"NLT D+3 0600, {btg_who} conducts RIP & Area Defense astride K6 Granite Pass to block Blue envelopment in {ea_name} IOT protect Div north flank.",
            "task": f"Anchor 121st/122nd MTZD BNs on Granite shoulders behind 50m bait gap & UMZ, backed by 124th Tk CAR.",
            "purpose": f"Contain northern >18 deg ISV infiltration & preserve Division right shoulder.",
        }
    if is_adapted and "WHALE" in ea_name.upper():
        cov_s = f" ({catk_cov_pct}% exp)" if catk_cov_pct is not None else ""
        return {
            "mission": f"NLT D+2 0600, {btg_who} conducts an Adapted Area Defense across K4 Whale Gap & south >18 deg shoulders to defeat 81st MBCT envelopment in {ea_name} IOT retain Bitter Springs corridor.",
            "task": f"Anchor 211th/212th APC on Whale flank ridges behind AT belts & (P) BP 1A/2A, lock PL HANDOVER w/ 21st AT, & launch covered 214th Tk CATK{cov_s}.",
            "purpose": "Seal Whale Gap & southern ridge saddles against ISV bypass and preserve Division southern shoulder.",
        }
    if is_adapted:
        return {
            "mission": f"NLT D+2 0600, {btg_who} conducts an Adapted Area Defense across K1 Razish & >18 deg wadis to defeat 81st MBCT dismounted envelopment in {ea_name} IOT retain Central Corridor.",
            "task": f"Expand flank wadi keyholes & CSOPs, interlock 2x DF + (P) UMZ + 2S19 fires on {ea_name}, & counterattack along covered wadi.",
            "purpose": f"Neutralize ISV off-road asymmetry & deny Razish/Barasu chokepoint seizure.",
        }
    return {
        "mission": f"NLT D+1 0600, {btg_who} conducts a Valley Area Defense along MSR Bull Run (K1) to destroy Blue columns in {ea_name} IOT retain Razish & Barasu approaches.",
        "task": f"Fix lead armor on highway keyholes & AT belts in {ea_name}, mass 2S19/Grad on TRP 101-103, & launch 214th Tk CAR.",
        "purpose": f"Hold Central Corridor chokepoints assuming conventional armored approach.",
    }


def _build_bn_mission(
    gid: str,
    g_name: str,
    g_mgrs: str,
    rows: Sequence[dict[str, Any]],
    ea_name: str,
    doctemp_id: str,
    adaptation_phase: str,
    catk_cov_pct: int | None,
    obs_counts: dict[str, int],
) -> str:
    """Synthesize a crisp 1-line FM 5-0 BN/Group Mission Statement nesting subordinate companies."""
    is_adapted = str(adaptation_phase).upper().startswith("ADAPTED")
    is_atk = doctemp_id == "BTG_INTEGRATED_ATTACK"
    slots = {r["slot"] for r in rows}
    nais = sorted({r["nai"] for r in rows if r["nai"]})
    nai_str = "/".join(nais[:2]) if nais else "AO"

    if gid == "G_REC":
        return f"Establish flank OP screen across {nai_str} to DETECT & DISRUPT Blue recon IOT prevent surprise & cue BTG fires."
    if gid == "G_BN_SUP":
        return f"Employ BN 120mm mortars & AT/EN teams from defilade in {nai_str} IOT obscure, fix & destroy Blue breach in {ea_name}."
    if gid == "G_FA":
        return f"Emplace SP/towed batteries behind 0%-FLOT-LOS masks ({nai_str}) to SUPPRESS 50m blind TRPs & COUNTERFIRE IOT break assault."
    if gid == "G_AD":
        return f"Integrate SA-17/SA-22/SHORAD umbrella over {nai_str} IOT force Blue Ghost-X UAS above 33% abort cutoff."
    if gid == "G_ENG_EW":
        if is_atk:
            return f"Breach Blue obstacles at {ea_name}, guard flank w/ (P) UMZ & JAM ATAK/Excalibur IOT preserve assault tank momentum."
        umz_s = f"{obs_counts.get('scat', 1)}x (P) UMZ" if obs_counts.get("scat", 0) > 0 else "(P) UMZ"
        return f"Emplace AT belt (50m gap), AT ditch & {umz_s} fwd of {nai_str}; JAM ATAK/Excalibur IOT turn & trap lead in {ea_name}."

    # Maneuver Battalions
    if is_atk:
        if "FIXING_TK" in slots and "ARMOR" in {r["branch_type"] for r in rows}:
            return f"Fix Blue guard west of {ea_name} ({nai_str}) by fire & maneuver IOT prevent Blue reserve repositioning."
        if "FIXING_TK" in slots:
            return f"Conduct SBF & fix Blue ISV strongpoints in {nai_str} IOT mask 242nd Tank assault breach."
        if "ASSAULT_TK" in slots:
            return f"O/O, PENETRATE & SEIZE {ea_name} ridge shoulders ({nai_str}) IOT open Central breach lane for exploitation."
        if "EXPLOIT_TK" in slots:
            return f"O/O, EXPLOIT west behind Assault Bn through {nai_str} IOT seize Barasu/K1 exit & destroy rear CSS."

    if "GUARD" in slots:
        return f"NLT D+1 0600, GUARD {ea_name} ({nai_str}) to DISRUPT & DELAY Blue lead & hand over behind PL HANDOVER IOT protect MBZ."
    if "MBZ_ATR" in slots or "ATR_OVERWATCH" in slots:
        return f"Overwatch {ea_name} choke & >18 deg flank saddles ({nai_str}) to BLOCK armored punch IOT enable MBZ retention & CATK."
    if "CAR" in slots or gid == "G_111_RES":
        cov_s = f" ({catk_cov_pct}% exp)" if catk_cov_pct is not None else ""
        return f"O/O, COUNTERATTACK along covered wadi{cov_s} into {ea_name} IOT destroy penetrated Blue lead & restore FEBA."
    if "MDF_DEPTH" in slots or "MBZ_DEF_BN" in slots:
        return f"Defend depth BPs along PL HANDOVER ({nai_str}) to BLOCK bypass & RETAIN keyholes IOT anchor BTG defense."
    # MDF_1ST_ECH (M1, M2, L1, L2, S1)
    if is_adapted:
        return f"NLT FEBA, DEFEND {ea_name} ({nai_str}) w/ >18 deg flank-wadi keyholes IOT fix Blue lead & deny ISV ridge bypass."
    return f"NLT FEBA, DEFEND {ea_name} ({nai_str}) w/ valley keyholes IOT block MSR advance & defeat Blue lead armor."


def _group_rows_by_bn(
    rows: Sequence[dict[str, Any]],
    is_maneuver: bool,
    ea_name: str,
    doctemp_id: str,
    adaptation_phase: str,
    catk_cov_pct: int | None,
    obs_counts: dict[str, int],
) -> list[dict[str, Any]]:
    """Group company/battery rows under logical BN command headers with BN Mission Statements."""
    groups_map: dict[str, dict[str, Any]] = {}
    order_keys: list[str] = []

    for r in rows:
        puid = str(r["parent_unit_id"])
        bt = str(r["branch_type"])
        slot = str(r["slot"])
        if is_maneuver:
            if puid.startswith("CO_") and slot in ("MDF_1ST_ECH", "MDF_DEPTH"):
                gid, gname = "G_111_MAN", "111th IFV Maneuver Gp (1st Ech / Depth)"
            elif puid in ("CO_111_TK_CAR", "PLT_111_ATGM"):
                gid, gname = "G_111_RES", "111th Tank / AT Reserve"
            else:
                gid = puid
                gname = str(r["parent_short"] or puid)
        else:
            full_u = str(r.get("full_label", r["label"])).upper()
            if bt == "RECON":
                gid = "G_REC"
                gname = "Recon & Security BNs (DTG / BTG)"
            elif bt in ("ARTILLERY", "MRL") or "CBR" in full_u or "RADAR" in full_u or "PRIMA" in full_u:
                gid = "G_FA"
                gname = str(r["parent_short"] or "FA BN (+)")
            elif bt in ("MORTAR", "ATGM"):
                gid = "G_BN_SUP"
                gname = "Maneuver BN Mortars & AT/EN"
            elif bt == "ADA":
                gid = "G_AD"
                gname = str(r["parent_short"] or "AD BN (+)")
            else:
                gid = "G_ENG_EW"
                gname = "Engineer & EW Enablers"

        if gid not in groups_map:
            order_keys.append(gid)
            groups_map[gid] = {
                "group_id": gid,
                "name": gname,
                "mgrs6": r["parent_mgrs6"],
                "rows": [],
            }
        groups_map[gid]["rows"].append(r)

    out: list[dict[str, Any]] = []
    for gid in order_keys:
        g = groups_map[gid]
        g["mission"] = _build_bn_mission(
            gid=gid,
            g_name=g["name"],
            g_mgrs=g["mgrs6"],
            rows=g["rows"],
            ea_name=ea_name,
            doctemp_id=doctemp_id,
            adaptation_phase=adaptation_phase,
            catk_cov_pct=catk_cov_pct,
            obs_counts=obs_counts,
        )
        out.append(g)
    return out


def _render_tp_grouped_table(title: str, groups: Sequence[dict[str, Any]]) -> str:
    trs: list[str] = []
    for g in groups:
        first_r = g["rows"][0] if g["rows"] else {}
        bn_ico = milstd_icon_for_unit(
            str(g["name"]),
            branch_type=str(first_r.get("branch_type", "")),
            echelon_id="BN",
            role=str(first_r.get("slot", "")),
            faction="OPFOR",
            width_px=15,
            height_px=13,
            block=False,
        )
        trs.append(
            f"<tr class='tp-bn-row'>"
            f"<td colspan='3'>{bn_ico}<strong class='tp-bn-name'>{_esc(g['name'])}</strong> "
            f"<span class='mono tp-bn-grid'>[{_esc(g['mgrs6'])}]</span>: "
            f"{_esc(g['mission'])}</td>"
            f"</tr>"
        )
        for r in g["rows"]:
            co_ico = milstd_icon_for_unit(
                str(r["full_label"]),
                branch_type=str(r.get("branch_type", "")),
                echelon_id=str(r.get("echelon", "CO")),
                role=str(r.get("slot", "")),
                faction="OPFOR",
                width_px=12,
                height_px=11,
                block=False,
            )
            tp_html = f"<strong class='tp-verb'>{_esc(r['verb'])}</strong> {_esc(r['body'])}"
            trs.append(
                f"<tr class='tp-co-row'>"
                f"<td class='tp-sub tp-co-indent'>&rdsh; {co_ico}<strong>{_esc(r['label'])}</strong> <span class='tp-qty'>({r['veh']})</span></td>"
                f"<td class='mono tp-grid'>{_esc(r['mgrs6'])}</td>"
                f"<td>{tp_html}</td>"
                f"</tr>"
            )
    return f"""
    <div>
      <div class="tp-subhdr">{_esc(title)}</div>
      <table class="tbl-tp">
        <thead><tr><th>BN Mission &rarr; Co / Bty (Veh)</th><th>6-Dig Grid</th><th>Task &amp; Purpose (FM 3-90 IOT)</th></tr></thead>
        <tbody>{''.join(trs)}</tbody>
      </table>
    </div>
    """


def build_company_task_purpose_html(
    ecoa_id: str,
    geojson_path: str | Path,
    db: IPBFoundationDB,
    window: dict[str, Any],
    doctemp_id: str,
    adaptation_phase: str,
    accent: str = "red",
    so_what_html: str = "",
    *,
    display_title: str | None = None,
    micro_iv_bar_html: str = "",
) -> str:
    """Render full-width 3-echelon (BTG -> BN -> CO/BTY) Task & Purpose execution matrix."""
    data = extract_company_task_purpose_rows(geojson_path, db, window, doctemp_id, adaptation_phase)
    up_e = str(ecoa_id).upper()
    btg_bt = "MECH_IFV" if "111" in up_e else ("MOTORIZED" if "12_MTZD" in up_e else ("ARMOR" if "24_TANK" in up_e else "MECH_APC"))
    btg_ico = milstd_icon_for_unit(ecoa_id, branch_type=btg_bt, echelon_id="BTG", faction="OPFOR", width_px=24, height_px=21, block=True)
    man_tbl = _render_tp_grouped_table(
        f"Maneuver & Anti-Tank Battalions / Companies ({len(data['maneuver_rows'])} Co)",
        data["maneuver_groups"],
    )
    sup_tbl = _render_tp_grouped_table(
        f"Recon, Fires, ADA, Engineer & EW Battalions / Batteries ({len(data['support_rows'])} Sub)",
        data["support_groups"],
    )
    hdr_title = _esc(display_title) if display_title else f"{_esc(ecoa_id)} // Nested 3-Echelon BTG &rarr; BN &rarr; Co/Bty Mission, Task &amp; Purpose Matrix (* Off-Map 1:50k)"
    return f"""
    <div class="card {accent} tp-card">
      <h2>{hdr_title}</h2>
      <div class="tp-btg-box tp-btg-flex">
        {btg_ico}
        <div class="tp-btg-text">
          <div><strong>BTG MISSION (5-W):</strong> {_esc(data['btg_mission'])}</div>
          <div><strong>BTG TASK:</strong> {_esc(data['btg_task'])} &nbsp;|&nbsp; <strong>PURPOSE (IOT):</strong> {_esc(data['btg_purpose'])}</div>
        </div>
      </div>
      <div class="tp-grid-2">
        {man_tbl}
        {sup_tbl}
      </div>
      {micro_iv_bar_html}
      {so_what_html}
    </div>
    """
