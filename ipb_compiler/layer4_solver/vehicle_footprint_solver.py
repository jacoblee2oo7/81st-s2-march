"""Sub-Unit Battle Position & Individual Vehicle Footprint Decomposer (Step 4 Extension).

Decomposes every placed OPFOR unit in UnifiedSITTEMP down into its exact DB ORBAT
subordinate companies, batteries, and platoons, then deploys every individual vehicle
(100% conserved against qty_current) onto slope-feasible Fort Irwin DEM keyholes
while enforcing zero inter-BN vehicle collisions and realistic 3-5 km BN frontages.
"""

from __future__ import annotations

import math
import zlib
from dataclasses import asdict, dataclass
from typing import Any, Sequence

import numpy as np

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.tactics_engine.bp_solver import BPCandidateResult, BPSelectionConfig, LexicographicBPSolver
from ipb_compiler.tactics_engine.los_engine import BresenhamLOSEngine
from ipb_compiler.tactics_engine.micro_iv import (
    LIDAR_GROUP_RECON_DISMOUNT,
    lidar_platform_group_for_branch,
)
from ipb_compiler.tactics_engine.mobility_grid import (
    MobilityClass,
    TileOccupancyGrid,
    mobility_class_for_branch,
)


@dataclass(frozen=True)
class DeployedVehicle:
    vehicle_uid: str
    parent_unit_id: str
    subunit_id: str
    vehicle_id: str
    short_name: str
    veh_class: str  # TANK | APC_IFV | ATGM | ARTY_SP | MRL | MORTAR | ADA | RECON | ENGR | EW_UAS | C2
    x: float
    y: float
    elev_m: float
    slope_deg: float
    az_deg: float
    max_slope_deg: float
    cover_score: float = 0.0
    tile_key: str = ""


@dataclass(frozen=True)
class DeployedSubunitBP:
    subunit_id: str
    parent_unit_id: str
    designation: str
    short_label: str
    echelon_id: str
    branch_type: str
    doctrinal_slot: str
    cx: float
    cy: float
    frontage_m: float
    depth_m: float
    vehicle_count: int
    equipment_summary: str
    hull_xy: list[tuple[float, float]]
    elev_m: float = 0.0
    tpi_m: float = 0.0
    slope_p90_deg: float = 0.0
    ea_los_pct: float = 0.0
    valley_relief_m: float = 0.0
    road_connected_pct: float = 100.0
    cover_score: float = 0.0
    concealment_score: float = 0.0
    fallback_az_deg: float = 0.0
    iv_tier: int = 0
    iv_rear_los_pct: float = 100.0
    hull_down_class: str = "BLIND_DEFILADE"
    javelin_crest: bool = False
    hide_dist_m: float = 0.0
    turret_los_pct: float = 0.0
    hull_los_pct: float = 0.0


@dataclass(frozen=True)
class UnitFootprintSummary:
    unit_id: str
    echelon_id: str
    doctrinal_slot: str
    expected_vehicles: int
    deployed_vehicles: int
    subunit_count: int
    frontage_km: float
    depth_km: float
    min_intra_veh_m: float
    max_veh_slope_deg: float
    hull_xy: list[tuple[float, float]]


@dataclass(frozen=True)
class FootprintAuditResult:
    expected_total: int
    deployed_total: int
    conserved: bool
    min_inter_bn_veh_m: float
    min_intra_veh_m: float
    pct_slope_ok: float
    bad_frontages: list[str]
    colliding_pairs: list[str]
    passed: bool
    detail: str
    max_veh_per_30m_tile: int = 1
    pct_df_subunits_with_los: float = 100.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def vehicle_class_for_id(vehicle_id: str, branch_type: str = "") -> str:
    vid = vehicle_id.upper()
    if vid.startswith(("T_72", "T_80", "T_90")):
        return "TANK"
    if vid.startswith(("BTR_", "BMP_")):
        return "APC_IFV"
    if vid.startswith("ATGM_"):
        return "ATGM"
    if vid.startswith(("SPH_", "HOW_")):
        return "ARTY_SP"
    if vid.startswith("MRL_"):
        return "MRL"
    if vid.startswith("MTR_"):
        return "MORTAR"
    if vid.startswith("ADA_"):
        return "ADA"
    if vid.startswith(("BRDM_", "BRM_", "UAS_")):
        return "RECON"
    if vid.startswith("ENG_"):
        return "ENGR"
    if vid.startswith(("EW_", "CBR_")):
        return "EW_UAS"
    if "KSH" in vid or branch_type == "HQ_CMD":
        return "C2"
    return "APC_IFV"


def _convex_hull_and_pad(pts: Sequence[tuple[float, float]], pad_m: float = 115.0) -> list[tuple[float, float]]:
    """Build smoothed padded hull polygon around (x, y) vehicle points."""
    if not pts:
        return []
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)

    if len(pts) == 1:
        rx = ry = max(145.0, pad_m + 35.0)
        return [
            (round(cx + rx * math.cos(a), 1), round(cy + ry * math.sin(a), 1))
            for a in np.linspace(0.0, 2.0 * math.pi, 13, endpoint=True)
        ]

    if len(pts) == 2:
        p0, p1 = pts[0], pts[1]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        L = math.hypot(dx, dy) or 1.0
        ux, uy = dx / L, dy / L
        nx, ny = -uy, ux
        ring = []
        for deg in range(0, 361, 30):
            r = math.radians(deg)
            c, s = math.cos(r), math.sin(r)
            px = cx + ux * (L * 0.5 + pad_m) * c + nx * (pad_m * 0.92) * s
            py = cy + uy * (L * 0.5 + pad_m) * c + ny * (pad_m * 0.92) * s
            ring.append((round(px, 1), round(py, 1)))
        return ring

    # Andrew's monotone chain convex hull
    uniq = sorted({(round(p[0], 1), round(p[1], 1)) for p in pts})
    if len(uniq) <= 2:
        return _convex_hull_and_pad(uniq, pad_m=pad_m)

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
    hull = lower[:-1] + upper[:-1]
    if len(hull) < 3:
        hull = uniq

    padded: list[tuple[float, float]] = []
    for hx, hy in hull:
        vx, vy = hx - cx, hy - cy
        d = math.hypot(vx, vy)
        if d < 1e-3:
            padded.append((round(hx + pad_m, 1), round(hy, 1)))
        else:
            padded.append((round(hx + pad_m * (vx / d), 1), round(hy + pad_m * (vy / d), 1)))
    if padded and padded[0] != padded[-1]:
        padded.append(padded[0])
    return padded


def _compute_subunit_azimuth(
    scx: float,
    scy: float,
    base_az_deg: float,
    ea_xy: tuple[float, float],
    sub_ea_los: float,
    sub_bt: str,
    is_attack: bool,
    los_eng: BresenhamLOSEngine,
    bounds: tuple[float, float, float, float],
) -> float:
    """Orient direct-fire subunit vehicles toward EA when visible, else highest-LOS open sector."""
    if is_attack:
        return round(float(base_az_deg), 1)
    t_dx, t_dy = float(ea_xy[0]) - float(scx), float(ea_xy[1]) - float(scy)
    ea_az = (90.0 - math.degrees(math.atan2(t_dy, t_dx))) % 360.0 if (t_dx or t_dy) else float(base_az_deg)
    if sub_bt not in ("MECH_APC", "MECH_IFV", "MOTORIZED", "ARMOR", "ATGM", "RECON"):
        return round(float(base_az_deg), 1)
    if sub_ea_los > 0.0:
        return round(ea_az, 1)

    xmin, ymin, xmax, ymax = bounds
    bearings = [i * 22.5 for i in range(16)]
    ranges = (700.0, 1400.0, 2200.0)
    probe_pts: list[list[float]] = []
    for b_deg in bearings:
        rad = math.radians(90.0 - b_deg)
        ux, uy = math.cos(rad), math.sin(rad)
        for rng_m in ranges:
            px = max(xmin + 100.0, min(xmax - 100.0, float(scx) + ux * rng_m))
            py = max(ymin + 100.0, min(ymax - 100.0, float(scy) + uy * rng_m))
            probe_pts.append([px, py])
    los_row = los_eng.symmetric_los_batch(
        [[float(scx), float(scy)]],
        np.asarray(probe_pts, dtype=np.float64),
        obs_h=2.5,
        tgt_h=2.0,
        max_range_m=2600.0,
    )[0].reshape(len(bearings), len(ranges))

    best_az = ea_az
    best_sc = -1.0
    for bi, b_deg in enumerate(bearings):
        mean_los = float(np.mean(los_row[bi]))
        if mean_los <= 0.0:
            continue
        hemi_w = 0.65 + 0.35 * max(0.0, math.cos(math.radians(b_deg - ea_az)))
        sc = mean_los * hemi_w
        if sc > best_sc:
            best_sc = sc
            best_az = b_deg
    return round(float(best_az), 1)


def _split_count_list(total: int, k: int) -> list[int]:
    base = total // k
    rem = total % k
    return [base + (1 if i < rem else 0) for i in range(k)]


def _expand_leaf_subunits(
    parent_u: Any,
    leaves: list[dict[str, Any]],
    bda_state: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Build active sub-unit BP specs matching exact parent qty_current and splitting oversized leaves."""
    if parent_u.unit_id.endswith("_TOC"):
        if parent_u.bda_pct <= 15.0 or parent_u.qty_current <= 0:
            return []
        return [
            {
                "subunit_id": f"{parent_u.unit_id}_NODE",
                "designation": parent_u.designation,
                "short_label": parent_u.short_label,
                "echelon_id": "PLT",
                "branch_type": "HQ_CMD",
                "items": [
                    ("C2_BMP1KSH", "BMP-1KSH", "C2", 1, 18.0),
                    ("C2_BTR80KSH", "BTR-80 KSH", "C2", max(0, int(parent_u.qty_current) - 1), 18.0),
                ],
            }
        ]

    if parent_u.bda_pct <= 15.0 or parent_u.qty_current <= 0:
        return []

    unit_veh_ov = (bda_state or {}).get("unit_vehicle_current", {})
    raw_entries: list[dict[str, Any]] = []
    for lf in leaves:
        l_items: list[list[Any]] = []
        for eq in lf.get("equipment", []):
            vid = str(eq["vehicle_id"])
            qc = int(eq["qty_current"])
            if (lf["unit_id"], vid) in unit_veh_ov:
                qc = max(0, int(unit_veh_ov[(lf["unit_id"], vid)]))
            elif (parent_u.unit_id, vid) in unit_veh_ov and len(leaves) == 1:
                qc = max(0, int(unit_veh_ov[(parent_u.unit_id, vid)]))
            if qc > 0:
                l_items.append([
                    vid,
                    str(eq.get("short_name", vid)),
                    vehicle_class_for_id(vid, str(lf["branch_type"])),
                    qc,
                    float(eq.get("max_slope_deg") or 18.0),
                ])
        if l_items:
            raw_entries.append({
                "subunit_id": str(lf["unit_id"]),
                "designation": str(lf["designation"]),
                "short_label": str(lf["short_label"]),
                "echelon_id": str(lf["echelon_id"]),
                "branch_type": str(lf["branch_type"]),
                "items": l_items,
            })

    # Enforce strict parity against parent_u.qty_current if caller scaled parent BDA directly
    cur_sum = sum(it[3] for sub in raw_entries for it in sub["items"])
    target_sum = int(parent_u.qty_current)
    if cur_sum > 0 and cur_sum != target_sum:
        flat = [(si, ii, raw_entries[si]["items"][ii][3]) for si in range(len(raw_entries)) for ii in range(len(raw_entries[si]["items"]))]
        scale = target_sum / cur_sum
        new_q = [int(math.floor(q * scale)) for _, _, q in flat]
        diff = target_sum - sum(new_q)
        fracs = sorted(range(len(flat)), key=lambda idx: (flat[idx][2] * scale) - new_q[idx], reverse=True)
        for r_i in range(max(0, diff)):
            new_q[fracs[r_i % len(flat)]] += 1
        for idx, (si, ii, _) in enumerate(flat):
            raw_entries[si]["items"][ii][3] = new_q[idx]
        for sub in raw_entries:
            sub["items"] = [it for it in sub["items"] if it[3] > 0]
        raw_entries = [sub for sub in raw_entries if sub["items"]]

    # Split oversized leaf nodes (e.g., BN_24_MECH 44 veh, CO_124_TK 20 tanks, 16-gun FA BNs) into doctrinal Co/Bty BPs
    expanded: list[dict[str, Any]] = []
    for sub in raw_entries:
        tot_v = sum(it[3] for it in sub["items"])
        btype = sub["branch_type"]
        ech = sub["echelon_id"]

        # Artillery / MRL / CBR split: Zoopark separates cleanly; >=10 guns -> 3 firing batteries (<=6 each)
        if btype in ("ARTILLERY", "MRL") and (tot_v >= 9 or any(it[2] == "EW_UAS" for it in sub["items"])):
            cbr_items = [tuple(it) for it in sub["items"] if it[2] == "EW_UAS"]
            gun_items = [list(it) for it in sub["items"] if it[2] != "EW_UAS"]
            gun_tot = sum(it[3] for it in gun_items)
            if gun_tot > 8:
                n_bty = 3 if gun_tot >= 13 else 2
                # Distribute each weapon type across n_bty sub-batteries cleanly
                bty_lists: list[list[tuple[str, str, str, int, float]]] = [[] for _ in range(n_bty)]
                for it in gun_items:
                    for bi, cnt in enumerate(_split_count_list(it[3], n_bty)):
                        if cnt > 0:
                            bty_lists[bi].append((it[0], it[1], it[2], cnt, it[4]))
                for bi, blist in enumerate(bty_lists, start=1):
                    if blist:
                        expanded.append({
                            "subunit_id": f"{sub['subunit_id']}_B{bi}",
                            "designation": f"{sub['designation']} ({bi} Bty)",
                            "short_label": f"{bi}/{sub['short_label']}",
                            "echelon_id": "CO",
                            "branch_type": btype,
                            "items": blist,
                        })
            elif gun_items:
                expanded.append({
                    **sub,
                    "items": [tuple(it) for it in gun_items],
                })
            if cbr_items:
                expanded.append({
                    "subunit_id": f"{sub['subunit_id']}_CBR",
                    "designation": f"{sub['short_label']} CBR Sec",
                    "short_label": f"{sub['short_label']} CBR",
                    "echelon_id": "PLT",
                    "branch_type": "EW_IW",
                    "items": cbr_items,
                })
            continue

        # Maneuver / Tank single leaf >= 18 veh (BN_24_MECH 44 veh, CO_124_TK_MAIN 20 tanks, BN_2_REC 34 veh)
        if btype in ("MECH_APC", "MECH_IFV", "MOTORIZED", "ARMOR", "RECON") and tot_v >= 18:
            n_co = 3 if tot_v >= 28 or (ech in ("MIBN_AGMR", "DTG_RECON") and tot_v >= 18) else 2
            co_lists: list[list[tuple[str, str, str, int, float]]] = [[] for _ in range(n_co)]
            for it in sub["items"]:
                for ci, cnt in enumerate(_split_count_list(it[3], n_co)):
                    if cnt > 0:
                        co_lists[ci].append((it[0], it[1], it[2], cnt, it[4]))
            tag = "Sec" if btype == "RECON" else "Co"
            for ci, clist in enumerate(co_lists, start=1):
                if clist:
                    expanded.append({
                        "subunit_id": f"{sub['subunit_id']}_C{ci}",
                        "designation": f"{sub['designation']} ({ci} {tag})",
                        "short_label": f"{ci}/{sub['short_label']}",
                        "echelon_id": "PLT" if btype == "RECON" else "CO",
                        "branch_type": btype,
                        "items": clist,
                    })
            continue

        # Air defense BN/CO leaf with mixed SA-15/2S6M/Pantsir + SA-18 MANPADS (>= 10 items)
        if btype == "ADA" and tot_v >= 10:
            radar_items = [tuple(it) for it in sub["items"] if it[0] != "ADA_IGLA_SA18"]
            igla_items = [tuple(it) for it in sub["items"] if it[0] == "ADA_IGLA_SA18"]
            if radar_items and igla_items:
                expanded.append({
                    "subunit_id": f"{sub['subunit_id']}_MSLP",
                    "designation": f"{sub['designation']} (SAM/SPAAG)",
                    "short_label": f"{sub['short_label']} SAM",
                    "echelon_id": "PLT",
                    "branch_type": "ADA",
                    "items": radar_items,
                })
                expanded.append({
                    "subunit_id": f"{sub['subunit_id']}_MANP",
                    "designation": f"{sub['designation']} (MANPADS)",
                    "short_label": f"{sub['short_label']} SA-18",
                    "echelon_id": "PLT",
                    "branch_type": "ADA",
                    "items": igla_items,
                })
                continue

        expanded.append({
            **sub,
            "items": [tuple(it) for it in sub["items"]],
        })

    return expanded


def _subunit_layout_offsets(
    parent_u: Any,
    sub_specs: list[dict[str, Any]],
    is_attack: bool,
) -> list[tuple[float, float]]:
    """Return local (lat_m, fwd_m) offset around parent unit centroid for each subordinate BP."""
    n = len(sub_specs)
    if n <= 1:
        return [(0.0, 0.0)] * n

    btype = parent_u.branch_type
    slot = parent_u.doctrinal_slot

    # Separate maneuver Co's, organic mortar, organic AT/EN inside a Maneuver BN
    if btype in ("MECH_APC", "MECH_IFV", "MOTORIZED") and n >= 3:
        man_idx = [i for i, s in enumerate(sub_specs) if s["branch_type"] in ("MECH_APC", "MECH_IFV", "MOTORIZED")]
        mtr_idx = [i for i, s in enumerate(sub_specs) if s["branch_type"] == "MORTAR"]
        at_idx = [i for i, s in enumerate(sub_specs) if s["branch_type"] in ("ATGM", "ENGINEER")]
        other_idx = [i for i in range(n) if i not in man_idx and i not in mtr_idx and i not in at_idx]

        offsets: list[tuple[float, float]] = [(0.0, 0.0)] * n
        if is_attack:
            m_tpl = [(+620.0, +280.0), (-620.0, +200.0), (0.0, -640.0), (+420.0, -760.0)]
        else:
            m_tpl = [(+1050.0, +380.0), (-1050.0, +220.0), (+40.0, -780.0), (-420.0, -860.0)]
        for k, idx in enumerate(man_idx):
            offsets[idx] = m_tpl[k % len(m_tpl)]
        for k, idx in enumerate(mtr_idx):
            offsets[idx] = (-180.0 + k * 280.0, -1080.0 if not is_attack else -820.0)
        for k, idx in enumerate(at_idx):
            offsets[idx] = (+620.0 - k * 350.0, -140.0)
        for k, idx in enumerate(other_idx):
            offsets[idx] = ((k - 0.5) * 450.0, -450.0)
        return offsets

    if btype == "ARMOR":
        if is_attack:
            tpl = [(-580.0, +300.0), (+580.0, +280.0), (0.0, -560.0), (+380.0, -680.0)]
        else:
            tpl = [(-950.0, +320.0), (+950.0, +320.0), (-160.0, -540.0), (+460.0, -700.0)]
        return [tpl[i % len(tpl)] for i in range(n)]

    if btype in ("ARTILLERY", "MRL"):
        bty_tpl = [(-680.0, -220.0), (0.0, +280.0), (+680.0, -220.0), (-420.0, -780.0), (+420.0, -780.0), (0.0, +680.0), (+750.0, +340.0)]
        out = []
        bi = 0
        for s in sub_specs:
            if s["branch_type"] == "EW_IW" or "CBR" in s["subunit_id"]:
                out.append((+520.0, +580.0))
            else:
                out.append(bty_tpl[bi % len(bty_tpl)])
                bi += 1
        return out

    if btype == "ATGM":
        return [((-540.0 if i % 2 == 0 else +540.0), +120.0 - (i // 2) * 380.0) for i in range(n)]

    if btype == "ADA":
        return [((-460.0 + 920.0 * (i / max(1, n - 1))), (+220.0 if i % 2 == 0 else -240.0)) for i in range(n)]

    if slot == "DTG_RECON":
        return [((-760.0 + 1520.0 * (i / max(1, n - 1))), (180.0 if i % 2 == 0 else -240.0)) for i in range(n)]

    if btype == "RECON":
        return [(0.0, +160.0), (+520.0, -280.0), (-520.0, -280.0)][:n]

    # Generic spread
    return [((-420.0 + 840.0 * (i / max(1, n - 1))), -150.0 * (i % 2)) for i in range(n)]


def _ideal_vehicle_offsets(items: Sequence[tuple[str, str, str, int, float]], branch_type: str, is_attack: bool) -> list[tuple[str, str, str, float, float, float]]:
    """Expand subunit equipment items into ordered (veh_id, short_name, veh_class, max_slope, lat_m, fwd_m) slots."""
    flat: list[tuple[str, str, str, float]] = []
    for vid, sname, vcls, qty, mslp in items:
        for _ in range(qty):
            flat.append((vid, sname, vcls, mslp))
    m = len(flat)
    if m == 0:
        return []

    out: list[tuple[str, str, str, float, float, float]] = []
    if branch_type in ("ARTILLERY", "MRL", "MORTAR"):
        # Linear battery firing line perpendicular to target az
        spacing = 72.0 if m <= 8 else 62.0
        half = 0.5 * (m - 1)
        for i, (vid, sname, vcls, mslp) in enumerate(flat):
            lat_off = (i - half) * spacing
            fwd_off = -35.0 if (i % 2 == 1) else 0.0
            out.append((vid, sname, vcls, mslp, lat_off, fwd_off))
        return out

    if branch_type in ("MECH_APC", "MECH_IFV", "MOTORIZED", "ARMOR") and m >= 6:
        # 3-platoon 2-up/1-back Lazy-V Company BP anchored ON the Micro-IV firing lip (+15m forward, -205m hide)
        n_plt = 3 if m >= 7 else 2
        plt_lat = [-330.0, 0.0, +330.0] if (not is_attack and n_plt == 3) else ([-235.0, 0.0, +235.0] if n_plt == 3 else [-210.0, +210.0])
        plt_fwd = [+15.0, -205.0, +15.0] if (not is_attack and n_plt == 3) else ([+80.0, -145.0, +80.0] if n_plt == 3 else [+15.0, -125.0])
        counts = _split_count_list(m, n_plt)
        cursor = 0
        for pi, cnt in enumerate(counts):
            half_p = 0.5 * (cnt - 1)
            for k in range(cnt):
                vid, sname, vcls, mslp = flat[cursor]
                cursor += 1
                v_lat = plt_lat[pi] + (k - half_p) * 82.0
                v_fwd = plt_fwd[pi] + (0.0 if k % 2 == 0 else -65.0)
                out.append((vid, sname, vcls, mslp, v_lat, v_fwd))
        return out

    if branch_type in ("ATGM", "ADA", "ENGINEER", "RECON", "EW_IW"):
        cols = min(4, max(2, int(math.ceil(math.sqrt(m)))))
        step_x = 135.0 if m <= 6 else 105.0
        step_y = 110.0
        for i, (vid, sname, vcls, mslp) in enumerate(flat):
            r, c = divmod(i, cols)
            lat_off = (c - 0.5 * (min(cols, m) - 1)) * step_x
            fwd_off = (0.5 - r) * step_y
            out.append((vid, sname, vcls, mslp, lat_off, fwd_off))
        return out

    # C2 / tiny detachment
    for i, (vid, sname, vcls, mslp) in enumerate(flat):
        out.append((vid, sname, vcls, mslp, (i - 0.5 * (m - 1)) * 120.0, -40.0 * (i % 2)))
    return out


def deploy_subunits_and_vehicles(
    db: IPBFoundationDB,
    terrain: FortIrwinTerrainAdapter,
    units: Sequence[Any],
    axis_pts: Sequence[tuple[float, float]],
    ea_xy: tuple[float, float],
    is_attack: bool,
    bda_state: dict[str, Any] | None = None,
    recon_op_anchors: dict[str, list[tuple[float, float]]] | None = None,
) -> tuple[list[DeployedSubunitBP], list[DeployedVehicle], list[UnitFootprintSummary], FootprintAuditResult]:
    """Deterministically decompose placed units into terrain-fitted sub-unit BPs & contour-hugging vehicles."""
    bounds = terrain.bounds
    xmin, ymin, xmax, ymax = bounds
    gx, gy = terrain.grid_x, terrain.grid_y
    xx, yy = np.meshgrid(gx, gy)
    elev_g = terrain.elev_grid()
    slp_mean = terrain.slope_grid("mean")
    slp_p90_g = terrain.slope_grid("p90")
    tpi_g = terrain.tpi_grid()
    rd_g = terrain.road_dist_grid()
    relief_g = terrain.valley_relief_grid()
    rc_wheel = terrain.road_connected_mask(12.0, mode="p90")
    rc_track = terrain.road_connected_mask(14.5, mode="p90")
    rc_fires = terrain.road_connected_mask(10.5, mode="p90")
    rc_mean13 = terrain.road_connected_mask(13.5, mode="mean")
    rc_mean16 = terrain.road_connected_mask(16.0, mode="mean")
    t_grid = terrain.tactical_grid()
    los_eng = terrain.los_engine()
    occupancy = TileOccupancyGrid(bounds, tile_size_m=30.0, max_combat_per_tile=1, max_total_per_tile=2)
    bp_solver = LexicographicBPSolver(terrain, t_grid, los_eng)
    dx_g = float(gx[1] - gx[0])
    dy_g = float(gy[1] - gy[0])
    ea_tgt_arr = np.array(
        [[ea_xy[0] + dx, ea_xy[1] + dy] for dx in (-600.0, 0.0, 600.0) for dy in (-600.0, 0.0, 600.0)],
        dtype=np.float64,
    )

    def _grid_idx(px: float, py: float) -> tuple[int, int]:
        ix = max(0, min(len(gx) - 1, int(round((px - float(gx[0])) / dx_g))))
        iy = max(0, min(len(gy) - 1, int(round((py - float(gy[0])) / dy_g))))
        return iy, ix

    def _slope_at_xy(px: float, py: float) -> float:
        iy, ix = _grid_idx(px, py)
        return float(slp_mean[iy, ix])

    def _slope_p90_at_xy(px: float, py: float) -> float:
        iy, ix = _grid_idx(px, py)
        return float(slp_p90_g[iy, ix])

    def _contour_basis(scx: float, scy: float, lat: tuple[float, float], fwd: tuple[float, float], sub_btype: str) -> tuple[tuple[float, float], tuple[float, float]]:
        if sub_btype not in ("MECH_APC", "MECH_IFV", "MOTORIZED", "ARMOR", "ATGM"):
            return lat, fwd
        if _slope_at_xy(scx, scy) < 3.0:
            return lat, fwd
        iy, ix = _grid_idx(scx, scy)
        ix0, ix1 = max(0, ix - 1), min(len(gx) - 1, ix + 1)
        iy0, iy1 = max(0, iy - 1), min(len(gy) - 1, iy + 1)
        if ix1 == ix0 or iy1 == iy0:
            return lat, fwd
        dz_dx = (float(elev_g[iy, ix1]) - float(elev_g[iy, ix0])) / ((ix1 - ix0) * dx_g)
        dz_dy = (float(elev_g[iy1, ix]) - float(elev_g[iy0, ix])) / ((iy1 - iy0) * dy_g)
        gn = math.hypot(dz_dx, dz_dy)
        if gn < 1e-4:
            return lat, fwd
        # Contour tangent perpendicular to gradient
        ctx, cty = -dz_dy / gn, dz_dx / gn
        if ctx * lat[0] + cty * lat[1] < 0.0:
            ctx, cty = -ctx, -cty
        blx = 0.70 * ctx + 0.30 * lat[0]
        bly = 0.70 * cty + 0.30 * lat[1]
        bn = math.hypot(blx, bly) or 1.0
        c_lat = (blx / bn, bly / bn)
        c_fwd = (-c_lat[1], c_lat[0])
        if c_fwd[0] * fwd[0] + c_fwd[1] * fwd[1] < 0.0:
            c_fwd = (-c_fwd[0], -c_fwd[1])
        return c_lat, c_fwd

    def _subunit_p90_limit(sub_btype: str, item_slopes: Sequence[float]) -> float:
        if sub_btype in ("MORTAR", "ARTILLERY", "MRL", "ADA"):
            return 8.5
        if sub_btype in ("HQ_CMD", "ENGINEER"):
            return 10.5
        if sub_btype in ("MECH_APC", "MOTORIZED"):
            return 11.0
        if sub_btype in ("MECH_IFV", "ARMOR"):
            return 13.5
        if sub_btype in ("RECON", "EW", "ATGM"):
            return 15.5
        base = min(item_slopes) if item_slopes else 15.0
        return min(15.5, base)

    # Tangent direction lookup along AA
    arr_aa = np.asarray(axis_pts, dtype=np.float64)
    diffs_aa = np.diff(arr_aa, axis=0)

    def _local_basis(ux: float, uy: float) -> tuple[tuple[float, float], tuple[float, float], float]:
        if not is_attack:
            fx, fy = ea_xy[0] - ux, ea_xy[1] - uy
            fn = math.hypot(fx, fy)
            if fn < 500.0 and len(diffs_aa) > 0:
                best = int(np.argmin(np.hypot(arr_aa[:-1, 0] - ux, arr_aa[:-1, 1] - uy)))
                fx, fy = -float(diffs_aa[best, 0]), -float(diffs_aa[best, 1])
                fn = math.hypot(fx, fy) or 1.0
            fwd = (fx / fn, fy / fn)
        else:
            if len(diffs_aa) > 0:
                best = int(np.argmin(np.hypot(arr_aa[:-1, 0] - ux, arr_aa[:-1, 1] - uy)))
                fx, fy = float(diffs_aa[best, 0]), float(diffs_aa[best, 1])
            else:
                fx, fy = -1.0, 0.0
            fn = math.hypot(fx, fy) or 1.0
            fwd = (fx / fn, fy / fn)
        lat = (-fwd[1], fwd[0])
        az_deg = (90.0 - math.degrees(math.atan2(fwd[1], fwd[0]))) % 360.0
        return fwd, lat, round(az_deg, 1)

    subunits_out: list[DeployedSubunitBP] = []
    vehicles_out: list[DeployedVehicle] = []
    summaries_out: list[UnitFootprintSummary] = []

    other_centroids = {u.unit_id: (float(u.x), float(u.y), str(u.echelon_id)) for u in units}
    placed_sub_centers: list[tuple[str, str, float, float]] = []

    expected_total = 0
    for u in units:
        if u.bda_pct > 15.0:
            expected_total += int(u.qty_current)

    man_btypes = {"MECH_APC", "MECH_IFV", "MOTORIZED", "ARMOR"}

    for u in units:
        is_toc = str(u.unit_id).endswith("_TOC")
        leaves = [] if is_toc else db.get_orbat_leaf_elements(u.unit_id)
        sub_specs = _expand_leaf_subunits(u, leaves, bda_state)
        if not sub_specs:
            summaries_out.append(
                UnitFootprintSummary(
                    unit_id=u.unit_id,
                    echelon_id=u.echelon_id,
                    doctrinal_slot=u.doctrinal_slot,
                    expected_vehicles=0 if u.bda_pct <= 15.0 else int(u.qty_current),
                    deployed_vehicles=0,
                    subunit_count=0,
                    frontage_km=0.0,
                    depth_km=0.0,
                    min_intra_veh_m=0.0,
                    max_veh_slope_deg=0.0,
                    hull_xy=[],
                )
            )
            continue

        fwd, lat, az_deg = _local_basis(float(u.x), float(u.y))
        rel_offsets = _subunit_layout_offsets(u, sub_specs, is_attack)
        parent_vehs: list[DeployedVehicle] = []
        sub_count_for_parent = 0
        parent_elev = float(terrain.sample_at(float(u.x), float(u.y))["elev_m"])

        for sub_idx, (sub, (lat_m, fwd_m)) in enumerate(zip(sub_specs, rel_offsets)):
            if recon_op_anchors and recon_op_anchors.get(u.unit_id):
                anchors = recon_op_anchors[u.unit_id]
                raw_cx, raw_cy = anchors[sub_idx % len(anchors)]
            else:
                raw_cx = float(u.x) + lat[0] * lat_m + fwd[0] * fwd_m
                raw_cy = float(u.y) + lat[1] * lat_m + fwd[1] * fwd_m
            raw_cx = max(xmin + 260.0, min(xmax - 260.0, raw_cx))
            raw_cy = max(ymin + 260.0, min(ymax - 260.0, raw_cy))

            sub_bt = str(sub["branch_type"])
            sub_veh_total = sum(int(it[3]) for it in sub["items"])
            item_slopes = [float(it[4]) for it in sub["items"] if float(it[4]) < 30.0]
            sub_lim = _subunit_p90_limit(sub_bt, item_slopes)
            is_indirect = (
                sub_bt in ("MORTAR", "ARTILLERY", "MRL", "EW", "EW_IW", "HQ_CMD")
                or u.doctrinal_slot in ("DS_ARTY", "MRL", "MORTAR", "EW_UAS", "TOC")
            )
            is_man_sub = sub_bt in man_btypes
            is_atgm_lock = u.doctrinal_slot in ("MBZ_ATR", "ATR_OVERWATCH")
            is_small_sensor = (sub_bt in ("RECON", "EW", "EW_IW")) or (sub_bt == "ATGM" and sub_veh_total <= 6)

            # Terrain-driven Company/Battery BP anchor search using 10m-DEM Micro-IV + AB2 Lexicographic Overwatch
            rel_lat_g = (xx - float(u.x)) * lat[0] + (yy - float(u.y)) * lat[1]
            scx, scy = raw_cx, raw_cy
            found_valid = False
            bp_iv_tier = 0
            bp_iv_rear_los = 100.0
            bp_hull_down_class = "BLIND_DEFILADE"
            bp_javelin_crest = False
            bp_hide_dist_m = 0.0
            bp_turret_los_pct = 0.0
            bp_hull_los_pct = 0.0
            sub_mob_cls = mobility_class_for_branch(sub_bt)
            if sub_bt == "ATGM" and sub_lim > 14.0:
                sub_mob_cls = MobilityClass.TRACKED
            sub_lidar_grp = lidar_platform_group_for_branch(sub_bt)
            best_lidar_fallback: BPCandidateResult | None = None
            if recon_op_anchors and recon_op_anchors.get(u.unit_id) and sub_bt == "RECON":
                search_stages = [
                    (360.0, sub_lim, True, False),
                    (700.0, sub_lim + 1.5, True, False),
                    (1150.0, sub_lim + 2.5, False, False),
                ]
            elif is_indirect:
                search_stages = [
                    (1150.0, sub_lim, True, False),
                    (1950.0, sub_lim + 1.5, True, False),
                    (2850.0, sub_lim + 2.5, False, True),
                ]
            else:
                search_stages = [
                    (900.0, sub_lim, True, False),
                    (1450.0, sub_lim + 1.5, True, False),
                    (1750.0, sub_lim + 1.5, False, True),
                    (2100.0, sub_lim + 2.5, False, False),
                ]
            for r_lim, p90_cap, strict_tpi, pull_to_parent in search_stages:
                stage_anchor_x = (0.35 * raw_cx + 0.65 * float(u.x)) if pull_to_parent else raw_cx
                stage_anchor_y = (0.35 * raw_cy + 0.65 * float(u.y)) if pull_to_parent else raw_cy
                ovw_dbl = (not is_indirect and not is_small_sensor and r_lim <= 950.0)
                eff_r = r_lim * (2.0 if ovw_dbl else 1.0) + 120.0
                # Slice strictly to the local search bounding box (~40x40 vs 320x320 -> ~60x faster, bit-identical)
                ix0 = max(0, int(math.floor((stage_anchor_x - eff_r - float(gx[0])) / dx_g)))
                ix1 = min(len(gx), int(math.ceil((stage_anchor_x + eff_r - float(gx[0])) / dx_g)) + 1)
                iy_a = int(math.floor((stage_anchor_y + eff_r - float(gy[0])) / dy_g))
                iy_b = int(math.ceil((stage_anchor_y - eff_r - float(gy[0])) / dy_g))
                iy0 = max(0, min(iy_a, iy_b))
                iy1 = min(len(gy), max(iy_a, iy_b) + 1)
                if ix1 <= ix0 or iy1 <= iy0:
                    continue
                sl = (slice(iy0, iy1), slice(ix0, ix1))
                xx_l = xx[sl]
                yy_l = yy[sl]
                loc_mask = (slp_p90_g[sl] <= p90_cap)
                rel_cap_stage = (
                    70.0 if (is_indirect or sub_bt == "ADA")
                    else (75.0 if sub_bt in ("MECH_APC", "MOTORIZED", "HQ_CMD", "ENGINEER") else 85.0)
                ) + (0.0 if strict_tpi else 12.0)
                if not is_small_sensor:
                    loc_mask &= ((relief_g[sl] <= rel_cap_stage) | (rd_g[sl] <= 200.0))
                    if is_indirect or sub_bt == "ADA":
                        rc_mask = rc_fires if strict_tpi else rc_mean13
                    elif sub_bt in ("MECH_IFV", "ARMOR"):
                        rc_mask = rc_track if strict_tpi else rc_mean16
                    else:
                        rc_mask = rc_wheel if strict_tpi else rc_mean13
                    loc_mask &= rc_mask[sl]

                # Preserve BN flank frontage by preventing left/right maneuver Cos from drifting inward
                if is_man_sub and strict_tpi and abs(lat_m) >= 400.0:
                    if lat_m > 0:
                        loc_mask &= (rel_lat_g[sl] >= 0.72 * lat_m)
                    else:
                        loc_mask &= (rel_lat_g[sl] <= 0.72 * lat_m)
                if is_indirect:
                    tpi_cap = (0.0 if sub_bt == "MORTAR" else 3.0) if strict_tpi else 4.5
                    loc_mask &= (tpi_g[sl] <= tpi_cap)
                elif recon_op_anchors and recon_op_anchors.get(u.unit_id) and sub_bt == "RECON" and strict_tpi:
                    loc_mask &= (tpi_g[sl] >= 2.0)
                elif is_man_sub or sub_bt == "ATGM":
                    loc_mask &= (tpi_g[sl] <= (30.0 if strict_tpi else 34.0))
                if is_atgm_lock:
                    at_lim = 4950.0 if strict_tpi else 5250.0
                    loc_mask &= (((xx_l - ea_xy[0]) ** 2 + (yy_l - ea_xy[1]) ** 2) <= (at_lim * at_lim))

                # Neighbor BN centroid clearance (fast local bbox skip)
                for ouid, (ocx, ocy, oech) in other_centroids.items():
                    if ouid == u.unit_id:
                        continue
                    req_c = 780.0 if (oech == "PLT" or u.echelon_id == "PLT") else 980.0
                    if abs(ocx - stage_anchor_x) > eff_r + req_c or abs(ocy - stage_anchor_y) > eff_r + req_c:
                        continue
                    loc_mask &= (((xx_l - ocx) ** 2 + (yy_l - ocy) ** 2) >= (req_c * req_c))

                # Sibling sub-unit clearance (700m defense maneuver Cos; 500m offense; 440m generic)
                for puid, pbt, sx0, sy0 in placed_sub_centers:
                    if puid == u.unit_id:
                        if is_man_sub and pbt in man_btypes:
                            min_sib = 500.0 if is_attack else 700.0
                        else:
                            min_sib = 440.0
                    else:
                        min_sib = 650.0
                    if abs(sx0 - stage_anchor_x) > eff_r + min_sib or abs(sy0 - stage_anchor_y) > eff_r + min_sib:
                        continue
                    loc_mask &= (((xx_l - sx0) ** 2 + (yy_l - sy0) ** 2) >= (min_sib * min_sib))

                if not np.any(loc_mask):
                    continue
                extra_mask = np.zeros_like(slp_p90_g, dtype=bool)
                extra_mask[sl] = loc_mask

                use_parent_barrier = is_man_sub or (sub_bt == "MORTAR")
                bp_cfg = BPSelectionConfig(
                    search_radius_m=r_lim,
                    overwatch_double_radius=ovw_dbl,
                    min_los_tier_pct=20.0,
                    max_indirect_los_pct=15.0,
                    is_indirect=is_indirect,
                    is_sensor=is_small_sensor,
                    require_road_connected=strict_tpi and not is_small_sensor,
                    max_valley_relief_m=rel_cap_stage,
                    max_range_m=5450.0 if is_atgm_lock else 5200.0,
                    indirect_mask_range_m=12000.0,
                    micro_iv_enabled=True,
                    parent_anchor_xy=(float(u.x), float(u.y)) if use_parent_barrier else None,
                    max_barrier_rise_m=115.0,
                    strict_barrier=bool(use_parent_barrier and (strict_tpi or pull_to_parent)),
                    top_pre_k=88 if (is_indirect or is_atgm_lock or u.doctrinal_slot in ("MDF_1ST_ECH", "GUARD")) else 60,
                    platform_group=sub_lidar_grp,
                )
                bp_res = bp_solver.select_best_bp(
                    anchor_xy=(stage_anchor_x, stage_anchor_y),
                    target_xy_arr=ea_tgt_arr,
                    mobility_class=sub_mob_cls,
                    config=bp_cfg,
                    extra_valid_mask=extra_mask,
                    threat_xy=ea_xy,
                )
                if bp_res is None:
                    continue
                if is_indirect and strict_tpi and bp_res.ea_los_pct > 15.0:
                    continue
                if sub_lidar_grp != LIDAR_GROUP_RECON_DISMOUNT and bp_res.lidar_tier == 0:
                    if best_lidar_fallback is None:
                        best_lidar_fallback = bp_res
                    continue
                scx, scy = bp_res.x, bp_res.y
                bp_iv_tier = int(bp_res.iv_tier)
                bp_iv_rear_los = float(bp_res.iv_rear_los_pct)
                bp_hull_down_class = str(bp_res.hull_down_class)
                bp_javelin_crest = bool(bp_res.javelin_crest)
                bp_hide_dist_m = float(bp_res.hide_dist_m)
                bp_turret_los_pct = float(bp_res.turret_los_pct)
                bp_hull_los_pct = float(bp_res.hull_los_pct)
                found_valid = True
                break

            if not found_valid and best_lidar_fallback is not None:
                scx, scy = best_lidar_fallback.x, best_lidar_fallback.y
                bp_iv_tier = int(best_lidar_fallback.iv_tier)
                bp_iv_rear_los = float(best_lidar_fallback.iv_rear_los_pct)
                bp_hull_down_class = str(best_lidar_fallback.hull_down_class)
                bp_javelin_crest = bool(best_lidar_fallback.javelin_crest)
                bp_hide_dist_m = float(best_lidar_fallback.hide_dist_m)
                bp_turret_los_pct = float(best_lidar_fallback.turret_los_pct)
                bp_hull_los_pct = float(best_lidar_fallback.hull_los_pct)
                found_valid = True

            if not found_valid:
                for ouid, (ocx, ocy, oech) in other_centroids.items():
                    if ouid == u.unit_id:
                        continue
                    d_o = math.hypot(scx - ocx, scy - ocy)
                    if 1.0 < d_o < 780.0:
                        scx = max(xmin + 240.0, min(xmax - 240.0, ocx + (scx - ocx) / d_o * 820.0))
                        scy = max(ymin + 240.0, min(ymax - 240.0, ocy + (scy - ocy) / d_o * 820.0))

            placed_sub_centers.append((u.unit_id, sub_bt, scx, scy))
            sub_ea_los = float(100.0 * np.mean(los_eng.symmetric_los_batch([[scx, scy]], ea_tgt_arr, obs_h=2.5, tgt_h=2.0, max_range_m=5200.0)[0] > 0.0))
            sub_az_deg = _compute_subunit_azimuth(scx, scy, az_deg, ea_xy, sub_ea_los, sub_bt, is_attack, los_eng, bounds)

            # Contour-hugging vehicle basis for hillside BPs
            v_lat_vec, v_fwd_vec = _contour_basis(scx, scy, lat, fwd, sub_bt)

            # Place EVERY individual vehicle inside this subunit BP
            rng = np.random.default_rng(zlib.crc32(f"{u.unit_id}:{sub['subunit_id']}".encode("utf-8")) & 0x7FFFFFFF)
            slots = _ideal_vehicle_offsets(sub["items"], sub["branch_type"], is_attack)
            sub_vehs: list[DeployedVehicle] = []

            v_rel_cap = 70.0 if (is_indirect or sub_bt == "ADA") else (75.0 if sub_bt in ("MECH_APC", "MOTORIZED", "HQ_CMD", "ENGINEER") else 85.0)
            v_rc_relax = rc_mean16 if sub_bt in ("MECH_IFV", "ARMOR") else rc_mean13
            other_veh_xy = [(pv.x, pv.y) for pv in vehicles_out]

            for vi, (vid, sname, vcls, max_slp, v_lat_off, v_fwd_off) in enumerate(slots):
                jitter_lat = float(rng.uniform(-12.0, 12.0))
                jitter_fwd = float(rng.uniform(-12.0, 12.0))
                vx0 = scx + v_lat_vec[0] * (v_lat_off + jitter_lat) + v_fwd_vec[0] * (v_fwd_off + jitter_fwd)
                vy0 = scy + v_lat_vec[1] * (v_lat_off + jitter_lat) + v_fwd_vec[1] * (v_fwd_off + jitter_fwd)
                vx0 = max(xmin + 110.0, min(xmax - 110.0, vx0))
                vy0 = max(ymin + 110.0, min(ymax - 110.0, vy0))

                veh_mob_cls = mobility_class_for_branch(sub_bt, vcls)
                veh_lidar_grp = lidar_platform_group_for_branch(
                    sub_bt, is_dismounted=(veh_mob_cls == MobilityClass.DISMOUNTED_INF),
                )
                fx_v, fy_v, slp_v, cov_v, _ = bp_solver.select_vehicle_position(
                    ideal_xy=(vx0, vy0),
                    target_xy_arr=ea_tgt_arr,
                    mobility_class=veh_mob_cls,
                    max_slope_deg=max_slp,
                    sub_slope_limit_deg=sub_lim,
                    occupancy=occupancy,
                    existing_parent_xy=[(pv.x, pv.y) for pv in parent_vehs],
                    existing_other_xy=other_veh_xy,
                    min_intra_m=48.0,
                    min_inter_bn_m=380.0,
                    is_indirect=is_indirect,
                    is_small_sensor=is_small_sensor,
                    require_road_connected=not is_small_sensor,
                    max_relief_m=v_rel_cap,
                    platform_group=veh_lidar_grp,
                )
                st_v = terrain.sample_at(fx_v, fy_v)
                dv = DeployedVehicle(
                    vehicle_uid=f"{sub['subunit_id']}_V{vi + 1:02d}",
                    parent_unit_id=u.unit_id,
                    subunit_id=sub["subunit_id"],
                    vehicle_id=vid,
                    short_name=sname,
                    veh_class=vcls,
                    x=round(fx_v, 1),
                    y=round(fy_v, 1),
                    elev_m=round(float(st_v["elev_m"]), 1),
                    slope_deg=round(slp_v, 1),
                    az_deg=sub_az_deg,
                    max_slope_deg=max_slp,
                    cover_score=round(cov_v, 3),
                    tile_key=occupancy.tile_tag(fx_v, fy_v),
                )
                sub_vehs.append(dv)
                parent_vehs.append(dv)

            sub_pts = [(v.x, v.y) for v in sub_vehs]
            s_hull = _convex_hull_and_pad(sub_pts, pad_m=95.0)
            lat_projs = [(vx * lat[0] + vy * lat[1]) for vx, vy in sub_pts]
            fwd_projs = [(vx * fwd[0] + vy * fwd[1]) for vx, vy in sub_pts]
            s_front = round(max(lat_projs) - min(lat_projs) + 90.0, 1) if sub_pts else 0.0
            s_depth = round(max(fwd_projs) - min(fwd_projs) + 80.0, 1) if sub_pts else 0.0
            eq_sum = ", ".join(f"{it[3]} {it[1]}" for it in sub["items"][:3])
            sub_cx_fin = round(sum(p[0] for p in sub_pts) / len(sub_pts), 1)
            sub_cy_fin = round(sum(p[1] for p in sub_pts) / len(sub_pts), 1)
            st_sub = terrain.sample_at(scx, scy)
            iy_sub, ix_sub = _grid_idx(scx, scy)
            veh_slp_p90 = round(float(np.percentile([terrain.sample_at(v.x, v.y)["slope_p90_deg"] for v in sub_vehs], 90)), 1) if sub_vehs else 0.0
            veh_tpi_mean = round(float(np.mean([terrain.sample_at(v.x, v.y)["tpi_m"] for v in sub_vehs])), 1) if sub_vehs else float(st_sub["tpi_m"])
            veh_relief_med = round(float(np.median([terrain.sample_at(v.x, v.y)["valley_relief_m"] for v in sub_vehs])), 1) if sub_vehs else float(st_sub["valley_relief_m"])
            veh_rc_pct = round(100.0 * float(np.mean([bool(v_rc_relax[_grid_idx(v.x, v.y)]) for v in sub_vehs])), 1) if sub_vehs else 100.0
            t_dx, t_dy = ea_xy[0] - sub_cx_fin, ea_xy[1] - sub_cy_fin
            threat_bearing = (90.0 - math.degrees(math.atan2(t_dy, t_dx))) % 360.0 if (t_dx or t_dy) else az_deg
            fb_az = round((threat_bearing + 180.0) % 360.0, 1)

            subunits_out.append(
                DeployedSubunitBP(
                    subunit_id=sub["subunit_id"],
                    parent_unit_id=u.unit_id,
                    designation=sub["designation"],
                    short_label=sub["short_label"],
                    echelon_id=sub["echelon_id"],
                    branch_type=sub["branch_type"],
                    doctrinal_slot=u.doctrinal_slot,
                    cx=sub_cx_fin,
                    cy=sub_cy_fin,
                    frontage_m=s_front,
                    depth_m=s_depth,
                    vehicle_count=len(sub_vehs),
                    equipment_summary=eq_sum,
                    hull_xy=s_hull,
                    elev_m=round(float(st_sub["elev_m"]), 1),
                    tpi_m=veh_tpi_mean,
                    slope_p90_deg=veh_slp_p90,
                    ea_los_pct=round(sub_ea_los, 1),
                    valley_relief_m=veh_relief_med,
                    road_connected_pct=veh_rc_pct,
                    cover_score=round(float(t_grid.cover_grid[iy_sub, ix_sub]), 3),
                    concealment_score=round(float(t_grid.concealment_grid[iy_sub, ix_sub]), 3),
                    fallback_az_deg=fb_az,
                    iv_tier=bp_iv_tier,
                    iv_rear_los_pct=bp_iv_rear_los,
                    hull_down_class=bp_hull_down_class,
                    javelin_crest=bp_javelin_crest,
                    hide_dist_m=bp_hide_dist_m,
                    turret_los_pct=bp_turret_los_pct,
                    hull_los_pct=bp_hull_los_pct,
                )
            )
            sub_count_for_parent += 1

        vehicles_out.extend(parent_vehs)
        p_pts = [(v.x, v.y) for v in parent_vehs]
        lat_p = [(px * lat[0] + py * lat[1]) for px, py in p_pts]
        fwd_p = [(px * fwd[0] + py * fwd[1]) for px, py in p_pts]
        p_front_km = round((max(lat_p) - min(lat_p) + 120.0) / 1000.0, 2) if p_pts else 0.0
        p_depth_km = round((max(fwd_p) - min(fwd_p) + 100.0) / 1000.0, 2) if p_pts else 0.0
        min_intra = float("inf")
        for i in range(len(parent_vehs)):
            for j in range(i + 1, len(parent_vehs)):
                min_intra = min(min_intra, math.hypot(parent_vehs[i].x - parent_vehs[j].x, parent_vehs[i].y - parent_vehs[j].y))
        summaries_out.append(
            UnitFootprintSummary(
                unit_id=u.unit_id,
                echelon_id=u.echelon_id,
                doctrinal_slot=u.doctrinal_slot,
                expected_vehicles=int(u.qty_current),
                deployed_vehicles=len(parent_vehs),
                subunit_count=sub_count_for_parent,
                frontage_km=p_front_km,
                depth_km=p_depth_km,
                min_intra_veh_m=round(min_intra if min_intra < 1e8 else 0.0, 1),
                max_veh_slope_deg=round(max((v.slope_deg for v in parent_vehs), default=0.0), 1),
                hull_xy=_convex_hull_and_pad(p_pts, pad_m=125.0),
            )
        )

    # Audit conservation, inter-BN spacing, intra spacing, slope feasibility, and physical BN frontage
    deployed_total = len(vehicles_out)
    conserved = deployed_total == expected_total

    min_inter_bn = float("inf")
    min_intra_all = float("inf")
    colliding: list[str] = []
    if vehicles_out:
        coords = np.asarray([(v.x, v.y) for v in vehicles_out], dtype=np.float64)
        diff = coords[:, None, :] - coords[None, :, :]
        dist_mat = np.hypot(diff[:, :, 0], diff[:, :, 1])
        np.fill_diagonal(dist_mat, np.inf)
        pids = [v.parent_unit_id for v in vehicles_out]
        for i in range(deployed_total):
            for j in range(i + 1, deployed_total):
                d = float(dist_mat[i, j])
                if pids[i] == pids[j]:
                    min_intra_all = min(min_intra_all, d)
                else:
                    min_inter_bn = min(min_inter_bn, d)
                    if d < 350.0 and len(colliding) < 5:
                        colliding.append(f"{vehicles_out[i].vehicle_uid}-{vehicles_out[j].vehicle_uid}({d:.0f}m)")

    slope_ok_cnt = sum(1 for v in vehicles_out if v.slope_deg <= (v.max_slope_deg + 3.0))
    pct_slope_ok = round(100.0 * slope_ok_cnt / max(1, deployed_total), 1)

    maneuver_slots = {"MDF_1ST_ECH", "MDF_DEPTH", "GUARD", "MBZ_DEF_BN", "DISRUPTION", "CONTACT", "SHIELDING", "FIXING_TK", "ASSAULT_TK", "EXPLOIT_TK", "FIXING_FORCE"}
    min_front_req = 1.3 if is_attack else 2.2
    bad_frontages = [
        f"{s.unit_id}({s.frontage_km:.2f}<{min_front_req:.1f}km)"
        for s in summaries_out
        if s.echelon_id in ("MIBN_AGMR", "BN") and s.doctrinal_slot in maneuver_slots and s.deployed_vehicles >= 20 and s.frontage_km < min_front_req
    ]

    min_inter_val = round(min_inter_bn if min_inter_bn < 1e8 else 9999.0, 1)
    min_intra_val = round(min_intra_all if min_intra_all < 1e8 else 9999.0, 1)
    max_combat_stack, max_total_stack = occupancy.max_stacking()
    df_subs = [s for s in subunits_out if s.branch_type in ("MECH_APC", "MECH_IFV", "MOTORIZED", "ARMOR", "ATGM")]
    pct_df_los = round(100.0 * sum(1 for s in df_subs if s.ea_los_pct > 0.0) / max(1, len(df_subs)), 1)
    passed = (
        conserved
        and (min_inter_val >= 350.0)
        and (min_intra_val >= 42.0)
        and (pct_slope_ok >= 98.0)
        and (len(bad_frontages) == 0)
        and (max_combat_stack <= 1)
    )
    detail = (
        f"veh={deployed_total}/{expected_total}, min_inter_bn={min_inter_val:.0f}m, "
        f"min_intra={min_intra_val:.0f}m, slope_ok={pct_slope_ok:.1f}%, stack30m={max_total_stack}, bad_front={bad_frontages}"
    )
    audit = FootprintAuditResult(
        expected_total=expected_total,
        deployed_total=deployed_total,
        conserved=conserved,
        min_inter_bn_veh_m=min_inter_val,
        min_intra_veh_m=min_intra_val,
        pct_slope_ok=pct_slope_ok,
        bad_frontages=bad_frontages,
        colliding_pairs=colliding,
        passed=passed,
        detail=detail,
        max_veh_per_30m_tile=max_total_stack,
        pct_df_subunits_with_los=pct_df_los,
    )
    return subunits_out, vehicles_out, summaries_out, audit
