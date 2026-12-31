"""Unified Step-3 -> Step-4 Full-Theater Constrained SITTEMP Solver.

Bridges DB 1-4 (Doctemps, ODIN WEG + Recursive ORBAT, 60x50km MCs, DB4 AAs + CALL/MBCT Deltas)
and Step-3 CompiledThreatTemp directly onto the Fort Irwin DEM via TerrainQueryPort.
"""

from __future__ import annotations

import math
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Sequence

import numpy as np

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer3_threattemp import CompiledThreatTemp, ThreatTempElement, solve_threattemp
from ipb_compiler.layer4_solver.vehicle_footprint_solver import (
    DeployedSubunitBP,
    DeployedVehicle,
    UnitFootprintSummary,
    deploy_subunits_and_vehicles,
)
from ipb_compiler.tactics_engine.micro_iv import (
    LIDAR_GROUP_RECON_DISMOUNT,
    evaluate_indirect_mask_10m,
    evaluate_lidar_siting_batch,
    lidar_platform_group_for_branch,
    mountain_barrier_mask_10m,
)
from ipb_compiler.tactics_engine.mobility_grid import mobility_class_for_branch
from ipb_compiler.tactics_engine.obstacle_planner import plan_doctrinal_obstacle_system
from ipb_compiler.tactics_engine.pathing_and_sop import DualModePathfinder, PathMode
from ipb_compiler.tactics_engine.spotting_and_setup import (
    _dist_to_polyline,
    compute_subsequent_bp_and_trps,
    compute_terrain_shaped_ea,
    place_concealed_recon_ops,
)


@dataclass(frozen=True)
class ReconstructedAA:
    aa_id: str
    name: str
    faction: str
    length_km: float
    isv_transit_min: float
    apc_transit_min: float
    waypoints_xy: list[tuple[float, float]]
    choke_xy: tuple[float, float]


@dataclass(frozen=True)
class PlacedOrbatUnit:
    unit_id: str
    designation: str
    short_label: str
    echelon_id: str
    branch_type: str
    functional_role: str
    doctrinal_slot: str
    wff: str
    equipment_summary: str
    qty_current: int
    qty_authorized: int
    bda_pct: float
    hvt_score: float
    x: float
    y: float
    elev_m: float
    slope_p90_deg: float
    slope_mean_deg: float
    tpi_m: float
    road_dist_m: float
    ea_los_pct: float
    blue_flot_los_pct: float
    aa_s_km: float
    hpd90_radius_m: float
    status: str  # templated | confirmed
    score_breakdown: dict[str, float]
    df_fan_xy: list[tuple[float, float]]
    ada_fan_xy: list[tuple[float, float]]


@dataclass(frozen=True)
class UnifiedGraphic:
    kind: str  # PL_FEBA | PL_HANDOVER | OBSTACLE_BELT | EA | MISSION_TASK | SEAM | COUNTERATTACK_AXIS
    label: str
    pts_xy: list[tuple[float, float]]
    meta: dict[str, Any]


@dataclass(frozen=True)
class UnifiedQAGate:
    gate_id: str
    passed: bool
    severity: str  # HARD | ADVISORY
    metric: str
    detail: str


@dataclass(frozen=True)
class UnifiedSITTEMP:
    run_id: str
    ecoa_id: str
    sector_id: str
    bounds: tuple[float, float, float, float]
    root_unit_id: str
    root_designation: str
    doctemp_id: str
    doctemp_name: str
    subtype: str
    prep_state: str
    adaptation_phase: str
    combat_slant_pct: float
    blue_aa_ids: list[str]
    main_effort_aa_id: str
    anchor_kt_id: str
    feba_s_km: float
    handover_s_km: float | None
    ea_center_xy: tuple[float, float]
    ea_radius_m: float
    reconstructed_aas: list[ReconstructedAA]
    units: list[PlacedOrbatUnit]
    graphics: list[UnifiedGraphic]
    qa_gates: list[UnifiedQAGate]
    all_hard_gates_passed: bool
    mc_intercept_rate: float
    uncovered_isv_corridors: list[dict[str, Any]]
    solve_ms: float
    subunits: list[DeployedSubunitBP] = field(default_factory=list)
    vehicles: list[DeployedVehicle] = field(default_factory=list)
    footprint_summaries: list[UnitFootprintSummary] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _resample_polyline(pts: Sequence[tuple[float, float]], step_m: float = 250.0) -> list[tuple[float, float]]:
    if len(pts) < 2:
        return list(pts)
    out: list[tuple[float, float]] = [pts[0]]
    for p1, p2 in zip(pts[:-1], pts[1:]):
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        d = math.hypot(dx, dy)
        if d < 1e-3:
            continue
        n = max(1, int(math.ceil(d / step_m)))
        for k in range(1, n + 1):
            t = k / n
            nx, ny = p1[0] + t * dx, p1[1] + t * dy
            if math.hypot(nx - out[-1][0], ny - out[-1][1]) >= 80.0:
                out.append((round(nx, 1), round(ny, 1)))
    if out[-1] != pts[-1]:
        out.append((round(pts[-1][0], 1), round(pts[-1][1], 1)))
    return out


def _macro_aa_vec(direction: str) -> tuple[float, float]:
    d = direction.upper()
    if d.startswith("E->W") or d == "W" or d.startswith("NE->SW"):
        vx, vy = -0.95, -0.31
    elif d.startswith("SW->NE"):
        vx, vy = 0.707, 0.707
    elif d.startswith("SW->E->N"):
        vx, vy = 0.78, 0.62
    elif d.startswith("W->E"):
        vx, vy = 0.82, 0.57
    else:
        vx, vy = 0.85, 0.52
    nrm = math.hypot(vx, vy) or 1.0
    return vx / nrm, vy / nrm


def _orient_and_stitch(segs: list[list[tuple[float, float]]], direction: str) -> list[tuple[float, float]]:
    if not segs:
        return []
    gx, gy = _macro_aa_vec(direction)
    oriented: list[list[tuple[float, float]]] = []
    for sg in segs:
        if len(sg) < 2:
            continue
        dp = (sg[-1][0] - sg[0][0]) * gx + (sg[-1][1] - sg[0][1]) * gy
        oriented.append(list(sg) if dp >= 0.0 else list(reversed(sg)))
    if not oriented:
        return []
    if len(oriented) == 1:
        return oriented[0]

    stitched: list[tuple[float, float]] = list(oriented[0])
    for sg in oriented[1:]:
        tail = stitched[-1]
        tail_prog = tail[0] * gx + tail[1] * gy
        sg_progs = [p[0] * gx + p[1] * gy for p in sg]
        # Skip parallel basin overlaps that lie wholly behind current tail
        if max(sg_progs) < tail_prog - 350.0:
            continue
        start_i = 0
        while start_i < len(sg) - 1 and sg_progs[start_i] < tail_prog - 250.0:
            start_i += 1
        sub = list(sg[start_i:])
        if stitched and math.hypot(sub[0][0] - tail[0], sub[0][1] - tail[1]) < 150.0:
            sub = sub[1:]
        stitched.extend(sub)

    # Iterative hairpin scrubber so tangent/normal vectors never reverse 180 deg
    for _ in range(6):
        if len(stitched) < 3:
            break
        removed = False
        nxt: list[tuple[float, float]] = [stitched[0]]
        i = 1
        while i < len(stitched) - 1:
            a, b, c = nxt[-1], stitched[i], stitched[i + 1]
            v1x, v1y = b[0] - a[0], b[1] - a[1]
            v2x, v2y = c[0] - b[0], c[1] - b[1]
            n1, n2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
            if n1 > 80.0 and n2 > 80.0 and (v1x * v2x + v1y * v2y) / (n1 * n2) < -0.25:
                removed = True
                i += 1
                continue
            nxt.append(b)
            i += 1
        nxt.append(stitched[-1])
        stitched = nxt
        if not removed:
            break
    return stitched


def _stitch_aa_from_db(db: IPBFoundationDB, aa_id: str, bounds: tuple[float, float, float, float]) -> ReconstructedAA:
    import json

    prof = db.get_avenue_full_profile(aa_id)
    aa = prof["avenue"]
    seq = prof["corridor_sequence"]
    raw_segs = [json.loads(s["geometry_json"]) for s in seq]
    segs = [[(float(c[0]), float(c[1])) for c in sg] for sg in raw_segs if len(sg) >= 2]
    stitched = _orient_and_stitch(segs, aa["direction"])

    xmin, ymin, xmax, ymax = bounds
    clipped = [p for p in stitched if (xmin - 800.0) <= p[0] <= (xmax + 800.0) and (ymin - 800.0) <= p[1] <= (ymax + 800.0)]
    if len(clipped) < 2:
        clipped = stitched
    pts = _resample_polyline(clipped, step_m=250.0)
    # Post-resample hairpin scrubber eliminates any short reverse kink introduced at segment boundaries
    for _ in range(4):
        if len(pts) < 3:
            break
        removed = False
        nxt_pts: list[tuple[float, float]] = [pts[0]]
        i = 1
        while i < len(pts) - 1:
            a, b, c = nxt_pts[-1], pts[i], pts[i + 1]
            v1x, v1y = b[0] - a[0], b[1] - a[1]
            v2x, v2y = c[0] - b[0], c[1] - b[1]
            n1, n2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
            if n1 > 80.0 and n2 > 80.0 and (v1x * v2x + v1y * v2y) / (n1 * n2) < -0.25:
                removed = True
                i += 1
                continue
            nxt_pts.append(b)
            i += 1
        nxt_pts.append(pts[-1])
        pts = nxt_pts
        if not removed:
            break

    # Identify primary choke centroid inside segment sequence
    choke_seg = next((s for s in seq if s["segment_role"] == "KEY_CHOKE"), seq[len(seq) // 2])
    c_pts = json.loads(choke_seg["geometry_json"])
    choke_xy = (round(float(np.mean([p[0] for p in c_pts])), 1), round(float(np.mean([p[1] for p in c_pts])), 1))

    return ReconstructedAA(
        aa_id=aa_id,
        name=aa["name"],
        faction=aa["faction"],
        length_km=float(aa["total_length_km"]),
        isv_transit_min=float(aa["isv_transit_min"]),
        apc_transit_min=float(aa["apc_transit_min"]),
        waypoints_xy=pts,
        choke_xy=choke_xy,
    )


def _polyline_base_xy(arr: np.ndarray, cum_km: np.ndarray, diffs: np.ndarray, s_km: float) -> tuple[float, float]:
    tot_km = float(cum_km[-1])
    if s_km <= 0.0:
        # Smooth entry chord over first ~3 km so local vertex kinks do not skew extrusion
        s_end = min(tot_km, 3.0)
        p0 = _polyline_base_xy(arr, cum_km, diffs, 0.0) if s_km < 0.0 else (float(arr[0, 0]), float(arr[0, 1]))
        if s_km == 0.0:
            return p0
        idx_e = min(int(np.searchsorted(cum_km[1:], s_end, side="right")), len(diffs) - 1)
        fr_e = (s_end - float(cum_km[idx_e])) / max(1e-6, float(cum_km[idx_e + 1] - cum_km[idx_e]))
        pe = (float(arr[idx_e, 0] + fr_e * diffs[idx_e, 0]), float(arr[idx_e, 1] + fr_e * diffs[idx_e, 1]))
        vx, vy = pe[0] - float(arr[0, 0]), pe[1] - float(arr[0, 1])
        vn = math.hypot(vx, vy) or 1.0
        return float(arr[0, 0] + (vx / vn) * s_km * 1000.0), float(arr[0, 1] + (vy / vn) * s_km * 1000.0)
    if s_km > tot_km:
        s_start = max(0.0, tot_km - 3.0)
        ps = _polyline_base_xy(arr, cum_km, diffs, s_start)
        vx, vy = float(arr[-1, 0]) - ps[0], float(arr[-1, 1]) - ps[1]
        vn = math.hypot(vx, vy) or 1.0
        return float(arr[-1, 0] + (vx / vn) * (s_km - tot_km) * 1000.0), float(arr[-1, 1] + (vy / vn) * (s_km - tot_km) * 1000.0)
    idx = min(int(np.searchsorted(cum_km[1:], s_km, side="right")), len(diffs) - 1)
    seg_l = max(1e-6, float(cum_km[idx + 1] - cum_km[idx]))
    frac = (s_km - float(cum_km[idx])) / seg_l
    return float(arr[idx, 0] + frac * diffs[idx, 0]), float(arr[idx, 1] + frac * diffs[idx, 1])


def _sample_polyline_s_n(
    pts: Sequence[tuple[float, float]],
    s_km: float,
    n_km: float = 0.0,
    bounds: tuple[float, float, float, float] | None = None,
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Sample point & smoothed 3km-chord unit tangent at s_km, offset by left-normal n_km."""
    arr = np.asarray(pts, dtype=np.float64)
    diffs = np.diff(arr, axis=0)
    lens_km = np.hypot(diffs[:, 0], diffs[:, 1]) / 1000.0
    cum_km = np.concatenate([[0.0], np.cumsum(lens_km)])
    tot_km = float(cum_km[-1])

    bx, by = _polyline_base_xy(arr, cum_km, diffs, s_km)

    # Smoothed chord tangent across [s-1.5km, s+1.5km] prevents local road bends from flipping frontage 90 deg
    if s_km <= 0.0:
        sa, sb = 0.0, min(tot_km, 3.0)
    elif s_km >= tot_km:
        sa, sb = max(0.0, tot_km - 3.0), tot_km
    else:
        sa, sb = max(0.0, s_km - 1.5), min(tot_km, s_km + 1.5)
        if sb - sa < 0.8:
            sa, sb = max(0.0, tot_km - 2.5), tot_km
    pa = _polyline_base_xy(arr, cum_km, diffs, sa)
    pb = _polyline_base_xy(arr, cum_km, diffs, sb)
    nrm = math.hypot(pb[0] - pa[0], pb[1] - pa[1]) or 1.0
    ux, uy = (pb[0] - pa[0]) / nrm, (pb[1] - pa[1]) / nrm

    # Left normal (-uy, ux)
    px = bx + (-uy) * (n_km * 1000.0)
    py = by + ux * (n_km * 1000.0)
    if bounds is not None:
        xmin, ymin, xmax, ymax = bounds
        px = max(xmin + 650.0, min(xmax - 650.0, px))
        py = max(ymin + 650.0, min(ymax - 650.0, py))
    return (round(px, 1), round(py, 1)), (ux, uy)


_MANEUVER_SLOTS = {
    "MDF_1ST_ECH", "MDF_DEPTH", "GUARD", "MBZ_DEF_BN",
    "DISRUPTION", "CONTACT", "SHIELDING",
    "FIXING_TK", "ASSAULT_TK", "EXPLOIT_TK", "FIXING_FORCE",
}
_SUPPORT_SLOTS = {"DS_ARTY", "MRL", "TOC", "EW_UAS"}
_BN_LIKE_ECH = {"MIBN_AGMR", "BN", "BTG"}


def _required_pair_separation_m(
    slot_a: str,
    ech_a: str,
    slot_b: str,
    ech_b: str,
    is_attack: bool,
    echelon_norms: dict[str, dict[str, Any]],
) -> float:
    """Return doctrinal minimum center-to-center separation (m) from DB echelon_geometry_norms."""
    a_man_bn = (slot_a in _MANEUVER_SLOTS) and (ech_a in ("MIBN_AGMR", "BN"))
    b_man_bn = (slot_b in _MANEUVER_SLOTS) and (ech_b in ("MIBN_AGMR", "BN"))
    a_man_co = (slot_a in _MANEUVER_SLOTS) and (ech_a == "CO")
    b_man_co = (slot_b in _MANEUVER_SLOTS) and (ech_b == "CO")
    a_sup = slot_a in _SUPPORT_SLOTS
    b_sup = slot_b in _SUPPORT_SLOTS
    bn_norm = echelon_norms.get("MIBN_AGMR", {})
    co_norm = echelon_norms.get("CO", {})
    bn_front_m = max(3000.0, float(bn_norm.get("def_frontage_min_km") or 3.0) * 1000.0)
    bn_depth_m = max(2500.0, float(bn_norm.get("def_depth_min_km") or 2.5) * 1000.0)
    co_front_m = max(1250.0, float(co_norm.get("def_frontage_min_km") or 1.0) * 1000.0)

    if a_man_bn and b_man_bn:
        if not is_attack:
            if {slot_a, slot_b} == {"GUARD", "MBZ_DEF_BN"}:
                return 3200.0
            if slot_a == slot_b and slot_a in ("MDF_1ST_ECH", "MBZ_DEF_BN"):
                return bn_front_m
            return bn_depth_m
        return 2000.0 if slot_a == slot_b else 2200.0

    if (a_man_bn and b_sup) or (b_man_bn and a_sup):
        man_slot = slot_a if a_man_bn else slot_b
        if not is_attack:
            return 3000.0
        return 3200.0 if man_slot in ("FIXING_TK", "FIXING_FORCE") else 2200.0

    if (a_man_bn and slot_b == "CAR") or (b_man_bn and slot_a == "CAR"):
        return 2600.0

    if (a_man_bn and slot_b in ("MBZ_ATR", "ATR_OVERWATCH", "SHORAD")) or (
        b_man_bn and slot_a in ("MBZ_ATR", "ATR_OVERWATCH", "SHORAD")
    ):
        return 2000.0

    if (ech_a in _BN_LIKE_ECH) and (ech_b in _BN_LIKE_ECH):
        return 1800.0

    if a_man_co and b_man_co:
        return max(1250.0, co_front_m)

    if (a_man_co and (slot_b in ("DS_ARTY", "TOC", "CAR") or ech_b in _BN_LIKE_ECH)) or (
        b_man_co and (slot_a in ("DS_ARTY", "TOC", "CAR") or ech_a in _BN_LIKE_ECH)
    ):
        return 2500.0

    if ("EW_UAS" in (slot_a, slot_b)) and (
        (ech_a in _BN_LIKE_ECH) or (ech_b in _BN_LIKE_ECH) or (slot_a in _SUPPORT_SLOTS) or (slot_b in _SUPPORT_SLOTS)
    ):
        return 1200.0

    if (slot_a in ("ENGR_OBSTACLE", "BREACH_ENGR", "MORTAR")) or (
        slot_b in ("ENGR_OBSTACLE", "BREACH_ENGR", "MORTAR")
    ):
        return 1100.0

    return 950.0 if ("PLT" in (ech_a, ech_b)) else 1200.0


def _batch_project_s_km(pts: Sequence[tuple[float, float]], xy_arr: np.ndarray) -> np.ndarray:
    """Vectorized projection of (N, 2) UTM coordinates onto AA polyline arc-length s (km)."""
    if len(xy_arr) == 0:
        return np.empty(0, dtype=np.float64)
    arr = np.asarray(pts, dtype=np.float64)
    diffs = np.diff(arr, axis=0)
    l2 = diffs[:, 0] ** 2 + diffs[:, 1] ** 2
    valid = l2 > 1e-6
    diffs = diffs[valid]
    a0 = arr[:-1][valid]
    l2 = l2[valid]
    lens_m = np.sqrt(l2)
    cum_km = np.concatenate([[0.0], np.cumsum(lens_m) / 1000.0])[:-1]

    # (N, M)
    dx = xy_arr[:, 0:1] - a0[:, 0][None, :]
    dy = xy_arr[:, 1:2] - a0[:, 1][None, :]
    t = np.clip((dx * diffs[:, 0][None, :] + dy * diffs[:, 1][None, :]) / l2[None, :], 0.0, 1.0)
    qx = a0[:, 0][None, :] + t * diffs[:, 0][None, :]
    qy = a0[:, 1][None, :] + t * diffs[:, 1][None, :]
    d2 = (xy_arr[:, 0:1] - qx) ** 2 + (xy_arr[:, 1:2] - qy) ** 2
    best_m = np.argmin(d2, axis=1)
    idx_n = np.arange(len(xy_arr))
    return cum_km[best_m] + (t[idx_n, best_m] * lens_m[best_m]) / 1000.0


def _project_point_s_km(pts: Sequence[tuple[float, float]], xy: tuple[float, float]) -> tuple[float, float, tuple[float, float]]:
    """Project (x, y) onto polyline returning (closest_s_km, lateral_dist_m, tangent_vec)."""
    arr = np.asarray(pts, dtype=np.float64)
    diffs = np.diff(arr, axis=0)
    lens_m = np.hypot(diffs[:, 0], diffs[:, 1])
    cum_km = np.concatenate([[0.0], np.cumsum(lens_m) / 1000.0])

    best_d2 = float("inf")
    best_s = 0.0
    best_vec = (1.0, 0.0)
    x, y = xy
    for i in range(len(diffs)):
        vx, vy = float(diffs[i, 0]), float(diffs[i, 1])
        l2 = vx * vx + vy * vy
        if l2 < 1e-6:
            continue
        t = max(0.0, min(1.0, ((x - arr[i, 0]) * vx + (y - arr[i, 1]) * vy) / l2))
        qx, qy = float(arr[i, 0]) + t * vx, float(arr[i, 1]) + t * vy
        d2 = (x - qx) ** 2 + (y - qy) ** 2
        if d2 < best_d2:
            best_d2 = d2
            seg_len = math.sqrt(l2)
            best_vec = (vx / seg_len, vy / seg_len)
            best_s = float(cum_km[i]) + (t * seg_len) / 1000.0
    return best_s, math.sqrt(best_d2), best_vec


def _nearest_aa_vec(x: float, y: float, aas: Sequence[ReconstructedAA]) -> tuple[float, tuple[float, float]]:
    best_d = float("inf")
    best_v = (1.0, 0.0)
    for aa in aas:
        _, d, v = _project_point_s_km(aa.waypoints_xy, (x, y))
        if d < best_d:
            best_d = d
            best_v = v
    return best_d, best_v


def solve_unified_sittemp(
    db: IPBFoundationDB,
    terrain: FortIrwinTerrainAdapter,
    root_unit_id: str,
    doctemp_id: str,
    blue_aa_ids: Sequence[str],
    main_effort_aa_id: str,
    ecoa_id: str,
    anchor_kt_id: str | None = None,
    prep_state: str = "DELIBERATE",
    adaptation_phase: str = "ADAPTED_MBCT",
    pinned_anchors: dict[str, tuple[float, float]] | None = None,
    opfor_attack_aa_id: str | None = None,
    bda_state: dict[str, Any] | None = None,
    reanchor_feba_to_pins: bool = False,
) -> UnifiedSITTEMP:
    """Compile Step-3 CompiledThreatTemp + DB 3/4 onto Fort Irwin DEM -> Step-4 UnifiedSITTEMP."""
    t0 = time.perf_counter()
    pinned = pinned_anchors or {}
    bounds = terrain.bounds
    xmin, ymin, xmax, ymax = bounds

    tt: CompiledThreatTemp = solve_threattemp(
        db,
        root_unit_id=root_unit_id,
        doctemp_id=doctemp_id,
        prep_state=prep_state,
        adaptation_phase=adaptation_phase,
        include_dtg_recon=True,
        bda_state=bda_state,
    )

    blue_aas = [_stitch_aa_from_db(db, aid, bounds) for aid in blue_aa_ids]
    me_aa = next((a for a in blue_aas if a.aa_id == main_effort_aa_id), blue_aas[0])

    is_attack = tt.category == "OFFENSE"
    if is_attack and opfor_attack_aa_id:
        axis_aa = _stitch_aa_from_db(db, opfor_attack_aa_id, bounds)
    else:
        axis_aa = me_aa

    # Determine anchor choke projection along active axis AA
    kt_map = {k.designator: k for k in terrain.key_terrain_points()}
    if anchor_kt_id and anchor_kt_id in kt_map:
        kt = kt_map[anchor_kt_id]
        anchor_xy = (kt.x, kt.y)
        kt_id_used = anchor_kt_id
    else:
        anchor_xy = axis_aa.choke_xy
        kt_id_used = anchor_kt_id or "CHOKE"

    choke_s_km, _, _ = _project_point_s_km(axis_aa.waypoints_xy, anchor_xy)
    tot_axis_km = _project_point_s_km(axis_aa.waypoints_xy, axis_aa.waypoints_xy[-1])[0]

    # Grids (loaded prior to EA choke snap so EA never lands on a cliff/mountain massif)
    gx, gy = terrain.grid_x, terrain.grid_y
    xx, yy = np.meshgrid(gx, gy)
    elev = terrain.elev_grid()
    slp_p90 = terrain.slope_grid("p90")
    slp_mean = terrain.slope_grid("mean")
    tpi = terrain.tpi_grid()
    road_dist = terrain.road_dist_grid()
    valley_relief = terrain.valley_relief_grid()
    rc_wheel = terrain.road_connected_mask(12.0, mode="p90")
    rc_track = terrain.road_connected_mask(14.5, mode="p90")
    rc_fires = terrain.road_connected_mask(10.5, mode="p90")
    rc_mean13 = terrain.road_connected_mask(13.5, mode="mean")
    rc_mean16 = terrain.road_connected_mask(16.0, mode="mean")
    t_grid = terrain.tactical_grid()
    los_eng = terrain.los_engine()
    pathfinder = DualModePathfinder(terrain, t_grid, los_eng)

    def _snap_ea_to_trafficable_choke(nom_xy: tuple[float, float], ref_feba_s: float) -> tuple[float, float]:
        st_ea = terrain.sample_at(*nom_xy)
        if st_ea["slope_p90_deg"] <= 8.5 and st_ea["tpi_m"] <= 8.0 and st_ea["slope_mean_deg"] <= 6.5:
            return nom_xy
        # Search trafficable road/valley cells near choke & forward of FEBA (never behind FEBA or atop peaks)
        feba_xy_tmp, _ = _sample_polyline_s_n(axis_aa.waypoints_xy, ref_feba_s, 0.0, bounds)
        near_m = (
            (np.hypot(xx - nom_xy[0], yy - nom_xy[1]) <= 3200.0)
            & (np.hypot(xx - anchor_xy[0], yy - anchor_xy[1]) <= 2800.0)
            & (slp_mean <= 7.5)
            & (slp_p90 <= 9.5)
            & (tpi <= 4.0)
            & (road_dist <= 450.0)
        )
        idxs = np.argwhere(near_m)
        if len(idxs) > 0:
            c_xy_n = np.column_stack([gx[idxs[:, 1]], gy[idxs[:, 0]]])
            s_arr = _batch_project_s_km(axis_aa.waypoints_xy, c_xy_n)
            fwd_mask = s_arr <= (ref_feba_s - 0.6) if not is_attack else s_arr >= (ref_feba_s + 0.6)
            sub_idx = idxs[fwd_mask] if np.any(fwd_mask) else idxs
            sub_xy = c_xy_n[fwd_mask] if np.any(fwd_mask) else c_xy_n
            d_nom = np.hypot(sub_xy[:, 0] - nom_xy[0], sub_xy[:, 1] - nom_xy[1]) / 1000.0
            d_feba = np.hypot(sub_xy[:, 0] - feba_xy_tmp[0], sub_xy[:, 1] - feba_xy_tmp[1]) / 1000.0
            sc_arr = slp_p90[sub_idx[:, 0], sub_idx[:, 1]] + 0.008 * road_dist[sub_idx[:, 0], sub_idx[:, 1]] + 0.5 * d_nom + 0.8 * np.maximum(0.0, 1.4 - d_feba)
            bi = sub_idx[int(np.argmin(sc_arr))]
            return (round(float(gx[bi[1]]), 1), round(float(gy[bi[0]]), 1))
        st_ak = terrain.sample_at(*anchor_xy)
        if st_ak["slope_mean_deg"] <= 8.0 and st_ak["tpi_m"] <= 5.0:
            return (round(anchor_xy[0], 1), round(anchor_xy[1], 1))
        return nom_xy

    if tt.subtype == "SECURITY_ZONE":
        # Anchor PL_HANDOVER at the pass mouth, Guard FEBA 3.2-3.5 km forward (west/SW)
        handover_s_km: float | None = min(tot_axis_km - 6.0, max(7.0, choke_s_km))
        feba_s_km = float(handover_s_km) - float(tt.pl_handover_km or 3.2)
        ea_xy, _ = _sample_polyline_s_n(axis_aa.waypoints_xy, feba_s_km - 1.2, 0.0, bounds)
        ea_xy = _snap_ea_to_trafficable_choke(ea_xy, feba_s_km)
        ea_radius_m = 1350.0
    elif is_attack:
        # Attack LD near mid-axis (east of anchor choke), assaulting forward (+s toward Blue)
        feba_s_km = max(10.5, min(tot_axis_km - 10.0, choke_s_km - 1.5))
        handover_s_km = None
        ea_xy, _ = _sample_polyline_s_n(axis_aa.waypoints_xy, feba_s_km + 2.0, 0.0, bounds)
        ea_xy = _snap_ea_to_trafficable_choke(ea_xy, feba_s_km)
        ea_radius_m = 1550.0
    else:
        # Area / Maneuver Defense: 1st-echelon FEBA ~1.0 km behind choke while keeping rear corridor near Barasu roads
        feba_s_km = min(tot_axis_km - 5.0, max(10.0, choke_s_km + 1.1))
        handover_s_km = feba_s_km + float(tt.pl_handover_km or 3.2)
        ea_xy, _ = _sample_polyline_s_n(axis_aa.waypoints_xy, feba_s_km - 1.5, 0.0, bounds)
        ea_xy = _snap_ea_to_trafficable_choke(ea_xy, feba_s_km)
        ea_radius_m = 1550.0

    if reanchor_feba_to_pins and pinned:
        feba_pin_s: list[float] = []
        for el_pin in tt.elements:
            if el_pin.unit_id in pinned and el_pin.doctrinal_slot in ("MDF_1ST_ECH", "GUARD", "FIXING_TK"):
                p_xy = (float(pinned[el_pin.unit_id][0]), float(pinned[el_pin.unit_id][1]))
                sp_pin, _, _ = _project_point_s_km(axis_aa.waypoints_xy, p_xy)
                feba_pin_s.append(sp_pin)
        if feba_pin_s:
            feba_s_km = min(max(9.5, tot_axis_km - 5.0), max(9.0, float(np.mean(feba_pin_s))))
            if is_attack:
                handover_s_km = None
                ea_xy, _ = _sample_polyline_s_n(axis_aa.waypoints_xy, feba_s_km + 2.0, 0.0, bounds)
            elif tt.subtype == "SECURITY_ZONE":
                handover_s_km = min(tot_axis_km - 4.0, feba_s_km + float(tt.pl_handover_km or 3.2))
                ea_xy, _ = _sample_polyline_s_n(axis_aa.waypoints_xy, feba_s_km - 1.2, 0.0, bounds)
            else:
                handover_s_km = min(tot_axis_km - 4.0, feba_s_km + float(tt.pl_handover_km or 3.2))
                ea_xy, _ = _sample_polyline_s_n(axis_aa.waypoints_xy, feba_s_km - 1.5, 0.0, bounds)
            ea_xy = _snap_ea_to_trafficable_choke(ea_xy, feba_s_km)

    # Blue FLOT sample observers along start of each Blue AA
    blue_flot_pts: list[tuple[float, float]] = []
    for aa in blue_aas:
        for sk in (0.6, 1.8, 3.0):
            pt, _ = _sample_polyline_s_n(aa.waypoints_xy, sk, 0.0, bounds)
            blue_flot_pts.append(pt)
    blue_flot_arr = np.asarray(blue_flot_pts, dtype=np.float64)

    # EA and AA targets for LOS scoring
    ea_targets = np.array(
        [[ea_xy[0] + dx, ea_xy[1] + dy] for dx in (-700.0, 0.0, 700.0) for dy in (-700.0, 0.0, 700.0)],
        dtype=np.float64,
    )
    # ISV-asymmetric corridors inside bounds from DB 3
    asym_rows = [
        r for r in db.get_isv_asymmetric_corridors()
    ]
    asym_targets_list: list[tuple[float, float]] = []
    asym_meta: list[dict[str, Any]] = []
    import json
    for r in asym_rows:
        pts_mc = db.conn.execute("SELECT geometry_json FROM mobility_corridors WHERE mc_id=?", (r["mc_id"],)).fetchone()
        if not pts_mc:
            continue
        coords = [(float(c[0]), float(c[1])) for c in json.loads(pts_mc[0])]
        inside = [c for c in coords if (xmin + 800) <= c[0] <= (xmax - 800) and (ymin + 800) <= c[1] <= (ymax - 800)]
        if inside:
            asym_meta.append({"mc_id": r["mc_id"], "name": r["name"], "pts": inside[::max(1, len(inside)//5)]})
            asym_targets_list.extend(inside[::max(1, len(inside)//4)])
    asym_arr = np.asarray(asym_targets_list, dtype=np.float64) if asym_targets_list else np.empty((0, 2), dtype=np.float64)

    # Placement dependency order
    feba_pt_ref, _ = _sample_polyline_s_n(axis_aa.waypoints_xy, feba_s_km, 0.0, bounds)
    slot_order = {
        "MDF_1ST_ECH": 0, "GUARD": 0, "FIXING_TK": 0, "FIXING_FORCE": 0, "DISRUPTION": 0, "CONTACT": 0,
        "MDF_DEPTH": 1, "ASSAULT_TK": 1, "SHIELDING": 1,
        "ENGR_OBSTACLE": 2, "BREACH_ENGR": 2,
        "BTG_RECON": 3,
        "DTG_RECON": 4,
        "MBZ_ATR": 5, "ATR_OVERWATCH": 5,
        "CAR": 6, "EXPLOIT_TK": 6, "MBZ_DEF_BN": 6, "RESERVE_SUPPORT": 6,
        "MORTAR": 7, "SHORAD": 8, "DS_ARTY": 9, "MRL": 9, "EW_UAS": 10, "TOC": 11,
    }
    echelon_norms = db.get_echelon_norms() if hasattr(db, "get_echelon_norms") else {}
    ordered_els = sorted(
        tt.elements,
        key=lambda e: (0 if e.unit_id in pinned else 1, slot_order.get(e.doctrinal_slot, 8), e.unit_id),
    )

    placed_units: list[PlacedOrbatUnit] = []
    is_adapted = adaptation_phase == "ADAPTED_MBCT"

    # Realistic NTC Central-Hedged Security Zone: when SEC_ZONE_COUNTER_RECON anchors at K4 Whale
    # on a full-theater sector, hold the BTG Main Body north of Bitter Springs on the
    # Siberia / John Wayne / South Razish Central Hinge (N 3905-3911, E 544-554) while keeping
    # DTG/BTG Recon, 211th Guard, Engineer, and AT Handover forward at K4 Whale Gap.
    is_central_hedged_sz = (
        (not is_attack)
        and tt.subtype == "SECURITY_ZONE"
        and kt_id_used == "K4"
        and (ymax >= 3913000.0)
        and (xmax >= 555000.0)
    )
    central_hinge_slots = {
        "MBZ_DEF_BN", "MDF_DEPTH", "CAR", "SHORAD", "DS_ARTY", "MRL", "EW_UAS", "TOC",
    }

    for el in ordered_els:
        if el.unit_id in pinned:
            px, py = float(pinned[el.unit_id][0]), float(pinned[el.unit_id][1])
            st = terrain.sample_at(px, py)
            ea_los = float(100.0 * np.mean(terrain.los_mask([[px, py]], ea_targets)[0]))
            fl_los = float(100.0 * np.mean(terrain.los_mask([[px, py]], blue_flot_arr)[0]))
            s_proj, _, _ = _project_point_s_km(axis_aa.waypoints_xy, (px, py))
            can_df = el.max_df_range_m >= 1500.0 and el.doctrinal_slot != "TOC" and el.bda_pct > 15.0
            can_ada = el.max_ada_range_m >= 4000.0 and el.bda_pct > 15.0
            df_fan = terrain.compute_masked_range_polygon(px, py, min(el.max_df_range_m, 5500.0), n_rays=60) if can_df else []
            ada_fan = terrain.compute_masked_range_polygon(px, py, min(el.max_ada_range_m, 15000.0), obs_h_m=4.0, tgt_h_m=150.0, n_rays=60, is_rf=True) if can_ada else []
            placed_units.append(
                PlacedOrbatUnit(
                    unit_id=el.unit_id, designation=el.designation, short_label=el.short_label,
                    echelon_id=el.echelon_id, branch_type=el.branch_type, functional_role=el.functional_role,
                    doctrinal_slot=el.doctrinal_slot, wff=el.wff, equipment_summary=el.equipment_summary,
                    qty_current=el.qty_current, qty_authorized=el.qty_authorized, bda_pct=el.bda_pct,
                    hvt_score=el.hvt_score, x=round(px, 1), y=round(py, 1),
                    elev_m=round(st["elev_m"], 1), slope_p90_deg=round(st["slope_p90_deg"], 1),
                    slope_mean_deg=round(st["slope_mean_deg"], 1), tpi_m=round(st["tpi_m"], 1),
                    road_dist_m=round(st["road_dist_m"], 1), ea_los_pct=round(ea_los, 1),
                    blue_flot_los_pct=round(fl_los, 1), aa_s_km=round(s_proj, 2),
                    hpd90_radius_m=0.0, status="confirmed", score_breakdown={"confirmed": 1.0},
                    df_fan_xy=df_fan, ada_fan_xy=ada_fan,
                )
            )
            continue

        # Target curvilinear position
        s_sign = -1.0 if is_attack else 1.0
        s_tgt = feba_s_km + s_sign * el.x_km_from_feba
        lat_span = tt.effective_frontage_km * (
            (0.96 if is_adapted else 0.78) if el.doctrinal_slot in ("BTG_RECON", "MDF_DEPTH", "ATR_OVERWATCH", "MDF_1ST_ECH", "MBZ_DEF_BN")
            else (0.82 if el.doctrinal_slot != "DTG_RECON" else 0.85)
        )
        n_tgt = (el.lateral_frac - 0.5) * lat_span
        if el.doctrinal_slot in ("DTG_RECON", "BTG_RECON") and is_adapted and abs(n_tgt) < 0.8:
            # In ADAPTED_MBCT, bias recon laterally toward asymmetric seams while keeping longitudinal depth
            n_tgt = 0.85 if el.doctrinal_slot == "DTG_RECON" else -0.85
        elif is_adapted and el.doctrinal_slot in ("MDF_DEPTH", "ATR_OVERWATCH"):
            # Day-2 Adapted MBCT shifts central depth/ATR onto >18 deg flank shoulders/saddles
            if abs(n_tgt) < 0.45:
                n_tgt = 0.72 if el.doctrinal_slot == "ATR_OVERWATCH" else -0.65
        elif not is_adapted and el.doctrinal_slot in ("MDF_1ST_ECH", "MDF_DEPTH", "BTG_RECON", "ATR_OVERWATCH"):
            # Unadapted Day-1 pulls tighter onto main valley highway while retaining >= 3.0km BN spacing
            n_tgt *= 0.72

        (tx, ty), _ = _sample_polyline_s_n(axis_aa.waypoints_xy, s_tgt, n_tgt, bounds)
        use_central_hinge = is_central_hedged_sz and (el.doctrinal_slot in central_hinge_slots)
        if use_central_hinge:
            if el.doctrinal_slot == "MBZ_DEF_BN":
                # Northern hinge guards K1 Razish / MSR Steel; southern hinge guards John Wayne / Barasu
                tx, ty = (545500.0, 3910400.0) if el.lateral_frac >= 0.5 else (549600.0, 3910000.0)
            elif el.doctrinal_slot == "MDF_DEPTH":
                tx, ty = (549600.0, 3910000.0)
            elif el.doctrinal_slot == "CAR":
                # Siberia North / Barasu Hinge: positioned to counterattack either Razish or Whale Gap
                tx, ty = (550200.0, 3906000.0)
            elif el.doctrinal_slot == "SHORAD":
                tx, ty = (547500.0, 3911000.0)
            elif el.doctrinal_slot in ("DS_ARTY", "MRL"):
                # 2S19 (24 km range) ranges both 211th Guard at Whale (~16 km) & K1 Razish (~9 km)
                tx, ty = (553000.0, 3909000.0)
            elif el.doctrinal_slot == "EW_UAS":
                tx, ty = (553800.0, 3907400.0)
            elif el.doctrinal_slot == "TOC":
                tx, ty = (552800.0, 3911000.0)
        if el.doctrinal_slot == "ENGR_OBSTACLE":
            obs_s_ref = (
                (handover_s_km - 1.2)
                if (tt.subtype == "SECURITY_ZONE" and handover_s_km is not None)
                else (feba_s_km - s_sign * abs(tt.bn_to_obstacle_km))
            )
            if is_adapted and len(asym_arr) > 0:
                nearest_a = asym_arr[int(np.argmin(np.hypot(asym_arr[:, 0] - ea_xy[0], asym_arr[:, 1] - ea_xy[1])))]
                p_obs, _ = _sample_polyline_s_n(axis_aa.waypoints_xy, obs_s_ref, 0.0, bounds)
                tx = round(0.75 * p_obs[0] + 0.25 * float(nearest_a[0]), 1)
                ty = round(0.75 * p_obs[1] + 0.25 * float(nearest_a[1]), 1)
            else:
                tx, ty = _sample_polyline_s_n(axis_aa.waypoints_xy, obs_s_ref, 0.0, bounds)[0]

        requires_mask = el.doctrinal_slot in ("TOC", "EW_UAS", "DS_ARTY", "MRL", "MORTAR")
        requires_ho = el.doctrinal_slot == "MBZ_ATR" and handover_s_km is not None
        requires_atgm_range = (el.doctrinal_slot in ("MBZ_ATR", "ATR_OVERWATCH")) and (el.max_df_range_m >= 2500.0)
        requires_sz_rear = (not is_attack) and (el.doctrinal_slot in ("DS_ARTY", "MRL", "EW_UAS", "TOC", "CAR"))
        sz_min_s_km = feba_s_km + (4.8 if tt.subtype == "SECURITY_ZONE" else 3.8)
        if el.doctrinal_slot == "CAR" and handover_s_km is not None:
            sz_min_s_km = max(sz_min_s_km, handover_s_km + 0.8)
        use_road_tether = (el.road_tether_m is not None) and (el.doctrinal_slot not in ("DTG_RECON", "BTG_RECON", "ENGR_OBSTACLE"))

        is_sensor_shooter_exempt = (
            el.doctrinal_slot in ("DTG_RECON", "BTG_RECON", "EW_UAS", "MBZ_ATR", "ATR_OVERWATCH")
            or el.branch_type in ("RECON", "EW")
        )
        is_wheeled_man = el.branch_type in ("MECH_APC", "MOTORIZED")
        is_tracked_man = el.branch_type in ("MECH_IFV", "ARMOR")
        is_fires_ada_c2 = (
            el.branch_type in ("ARTILLERY", "MORTAR", "MRL", "ADA", "HQ_CMD", "ENGINEER")
            or el.doctrinal_slot in ("DS_ARTY", "MRL", "MORTAR", "SHORAD", "TOC", "ENGR_OBSTACLE")
        )

        el_lidar_grp = lidar_platform_group_for_branch(el.branch_type, el.doctrinal_slot)
        chosen: tuple[float, float, float, float, float, dict[str, float]] | None = None
        lidar_fallback_chosen: tuple[float, float, float, float, float, dict[str, float]] | None = None
        for radius_m, relax_step in [(1900.0, 0), (3400.0, 1), (5200.0, 2), (7000.0, 3)]:
            dist_to_tgt = np.hypot(xx - tx, yy - ty)
            mask = (
                (dist_to_tgt <= radius_m)
                & (xx >= xmin + 520.0) & (xx <= xmax - 520.0)
                & (yy >= ymin + 520.0) & (yy <= ymax - 520.0)
            )
            if use_central_hinge:
                # Hold Central-Hedged BTG Main Body north of Bitter Springs (Siberia / John Wayne / Razish)
                mask &= (yy >= 3904500.0) & (yy <= 3911600.0) & (xx >= 543800.0) & (xx <= 554500.0)
            # CALL terrain maneuverability: slope, massif relief veto, & road-connected climb egress
            if is_sensor_shooter_exempt:
                if relax_step == 0:
                    mask &= (slp_p90 <= min(16.5, el.limiting_slope_deg))
                else:
                    p90_cap = min(18.5, el.limiting_slope_deg + (2.0 if relax_step == 1 else 3.5))
                    mask &= (slp_mean <= el.limiting_slope_deg) & (slp_p90 <= p90_cap)
            elif is_wheeled_man:
                p90_cap = 10.5 if relax_step == 0 else (12.0 if relax_step == 1 else (13.5 if relax_step == 2 else 14.5))
                rel_cap = 75.0 if relax_step < 2 else (85.0 if relax_step == 2 else 95.0)
                mask &= (slp_p90 <= p90_cap) & ((valley_relief <= rel_cap) | (road_dist <= 200.0))
                mask &= (rc_wheel if relax_step < 2 else rc_mean13)
            elif is_tracked_man:
                p90_cap = 13.5 if relax_step == 0 else (15.0 if relax_step == 1 else 16.0)
                rel_cap = 85.0 if relax_step < 2 else (95.0 if relax_step == 2 else 105.0)
                mask &= (slp_p90 <= p90_cap) & ((valley_relief <= rel_cap) | (road_dist <= 200.0))
                mask &= (rc_track if relax_step < 2 else rc_mean16)
            elif is_fires_ada_c2:
                p90_cap = 8.5 if relax_step == 0 else (10.5 if relax_step == 1 else 12.5)
                rel_cap = 70.0 if relax_step < 2 else (82.0 if relax_step == 2 else 92.0)
                mask &= (slp_p90 <= p90_cap) & ((valley_relief <= rel_cap) | (road_dist <= 200.0))
                mask &= (rc_fires if relax_step < 2 else rc_mean13)
            else:
                if relax_step == 0:
                    mask &= (slp_p90 <= el.limiting_slope_deg)
                else:
                    mask &= (slp_mean <= el.limiting_slope_deg)

            if (not is_attack) and (not is_sensor_shooter_exempt) and (
                el.doctrinal_slot in ("MDF_1ST_ECH", "MDF_DEPTH", "GUARD", "MBZ_DEF_BN")
            ):
                mask &= (tpi <= (28.0 if relax_step < 3 else 34.0))

            # Weapon-range lock on ATGM overwatch so it covers the primary EA
            if requires_atgm_range:
                max_at_r = (0.88 if relax_step < 2 else 0.92) * el.max_df_range_m
                mask &= (np.hypot(xx - ea_xy[0], yy - ea_xy[1]) <= max_at_r)
            # Road tether (CALL_14) with flat valley/Bitter Springs hardpack allowance
            if use_road_tether and el.road_tether_m is not None:
                lim_rd = el.road_tether_m if relax_step < 2 else (el.road_tether_m + 350.0 if relax_step == 2 else el.road_tether_m + 600.0)
                mask &= (
                    (road_dist <= lim_rd)
                    | ((valley_relief <= 35.0) & (slp_p90 <= 6.5) & rc_wheel & (road_dist <= max(lim_rd, 1900.0)))
                )
            # Hard DB-driven echelon / BN frontage / BZ-SZ separation against every placed unit
            for pu in placed_units:
                req_sep_m = _required_pair_separation_m(
                    el.doctrinal_slot, el.echelon_id, pu.doctrinal_slot, pu.echelon_id, is_attack, echelon_norms
                )
                d_prev = np.hypot(xx - pu.x, yy - pu.y)
                mask &= (d_prev >= req_sep_m)

            cand_idx = np.argwhere(mask)
            if len(cand_idx) == 0:
                continue

            # Apply arc-length depth locks BEFORE selecting top candidates so valid rear cells are preserved
            c_xy_all = np.column_stack([gx[cand_idx[:, 1]], gy[cand_idx[:, 0]]])
            if requires_ho and handover_s_km is not None:
                s_all = _batch_project_s_km(axis_aa.waypoints_xy, c_xy_all)
                keep_ho = np.where(s_all >= handover_s_km)[0] if not is_attack else np.where(s_all <= handover_s_km)[0]
                if len(keep_ho) == 0:
                    continue
                cand_idx = cand_idx[keep_ho]
                c_xy_all = c_xy_all[keep_ho]

            if requires_sz_rear:
                s_all = _batch_project_s_km(axis_aa.waypoints_xy, c_xy_all)
                keep_sz = np.where(s_all >= sz_min_s_km)[0]
                if len(keep_sz) == 0:
                    continue
                cand_idx = cand_idx[keep_sz]
                c_xy_all = c_xy_all[keep_sz]

            # Prevent 1st-echelon & AT overwatch BNs from anchoring across a >140m mountain massif from the EA
            if (not is_attack) and el.doctrinal_slot in ("MDF_1ST_ECH", "GUARD", "ATR_OVERWATCH", "MBZ_ATR") and len(c_xy_all) > 0:
                ea_side = mountain_barrier_mask_10m(ea_xy, c_xy_all, max_rise_m=140.0)
                if np.any(ea_side):
                    cand_idx = cand_idx[ea_side]
                    c_xy_all = c_xy_all[ea_side]

            # Prioritize top candidates by (TPI ridge affinity - target distance - LiDAR roughness) so firm keyholes/IV masks survive
            pre_cap = 220 if requires_mask else 180
            if len(cand_idx) > pre_cap:
                pre_tpi = tpi[cand_idx[:, 0], cand_idx[:, 1]]
                pre_d = np.hypot(c_xy_all[:, 0] - tx, c_xy_all[:, 1] - ty) / 1000.0
                pre_lidar = evaluate_lidar_siting_batch(c_xy_all, platform_group=el_lidar_grp)
                pre_lidar_pen = 0.45 * np.minimum(pre_lidar["lidar_penalty"].astype(np.float64), 15.0)
                if requires_mask:
                    pre_sc = -0.65 * pre_d + 0.05 * np.maximum(0.0, -pre_tpi) - pre_lidar_pen
                else:
                    pre_sc = -0.80 * pre_d + 0.08 * np.clip(pre_tpi, -5.0, 22.0) - pre_lidar_pen
                top_k_idx = np.argsort(pre_sc)[::-1][:pre_cap]
                cand_idx = cand_idx[top_k_idx]
                c_xy = c_xy_all[top_k_idx]
            else:
                c_xy = c_xy_all

            # Maintain recon ahead of FEBA / BTG recon along axis projection
            if el.doctrinal_slot == "BTG_RECON":
                keep_rec = []
                for k_i in range(len(c_xy)):
                    cx_k, cy_k = float(c_xy[k_i, 0]), float(c_xy[k_i, 1])
                    d_fb = math.hypot(cx_k - feba_pt_ref[0], cy_k - feba_pt_ref[1])
                    if d_fb >= 3150.0:
                        keep_rec.append(k_i)
                if not keep_rec:
                    continue
                cand_idx = cand_idx[keep_rec]
                c_xy = c_xy[keep_rec]

            if el.doctrinal_slot == "DTG_RECON":
                u_btg_placed = next((pu for pu in placed_units if pu.doctrinal_slot == "BTG_RECON"), None)
                if u_btg_placed is not None:
                    keep_dtg = [
                        k_i
                        for k_i in range(len(c_xy))
                        if math.hypot(float(c_xy[k_i, 0]) - u_btg_placed.x, float(c_xy[k_i, 1]) - u_btg_placed.y) >= 5700.0
                    ]
                    if not keep_dtg:
                        continue
                    cand_idx = cand_idx[keep_dtg]
                    c_xy = c_xy[keep_dtg]

            # Vectorized LOS vs FLOT & EA
            flot_los_mat = terrain.los_mask(c_xy, blue_flot_arr, obs_h=3.0 if el.branch_type == "ADA" else 2.0, tgt_h=2.0)
            flot_los_pct = 100.0 * np.mean(flot_los_mat, axis=1)

            if requires_mask:
                m_ok = np.where(flot_los_pct <= 5.0)[0]
                if len(m_ok) == 0:
                    continue
                cand_idx = cand_idx[m_ok]
                c_xy = c_xy[m_ok]
                flot_los_pct = flot_los_pct[m_ok]

            ea_los_mat = los_eng.symmetric_los_batch(c_xy, ea_targets, obs_h=2.5, tgt_h=2.0, max_range_m=5200.0)
            ea_los_pct = np.mean(ea_los_mat, axis=1)

            asym_los_pct = np.zeros(len(c_xy), dtype=np.float64)
            asym_prox = np.zeros(len(c_xy), dtype=np.float64)
            if len(asym_arr) > 0:
                am = los_eng.symmetric_los_batch(c_xy, asym_arr, obs_h=2.5, tgt_h=2.0, max_range_m=7500.0)
                asym_los_pct = np.mean(am, axis=1)
                d_as_min = np.min(
                    np.hypot(c_xy[:, 0:1] - asym_arr[None, :, 0], c_xy[:, 1:2] - asym_arr[None, :, 1]),
                    axis=1,
                )
                asym_prox = np.clip(1.0 - d_as_min / 9000.0, 0.0, 1.0)

            c_tpi = tpi[cand_idx[:, 0], cand_idx[:, 1]]
            c_slp_m = slp_mean[cand_idx[:, 0], cand_idx[:, 1]]
            c_rel = valley_relief[cand_idx[:, 0], cand_idx[:, 1]]
            c_cov = t_grid.cover_grid[cand_idx[:, 0], cand_idx[:, 1]]
            c_conc = t_grid.concealment_grid[cand_idx[:, 0], cand_idx[:, 1]]
            c_dist = np.hypot(c_xy[:, 0] - tx, c_xy[:, 1] - ty) / 1000.0
            lidar_info = evaluate_lidar_siting_batch(c_xy, platform_group=el_lidar_grp)
            c_lidar_pen = lidar_info["lidar_penalty"].astype(np.float64)
            c_scar_bon = lidar_info["scar_tie_bonus"].astype(np.float64)
            c_lidar_tier = lidar_info["lidar_tier"]

            # Multi-criteria doctrinal score with keyhole bonus, cover, LiDAR micro-terrain & AB2 lexicographic LOS tier gate
            if requires_mask:
                ind10 = evaluate_indirect_mask_10m(c_xy, ea_targets, max_range_m=12000.0)
                if relax_step == 0 and float(np.min(ind10)) > 15.0:
                    continue
                scores = (
                    1.0
                    - 0.40 * c_dist
                    - 0.45 * (flot_los_pct / 100.0)
                    - 2.40 * (ind10 / 100.0)
                    + 0.25 * c_cov
                    + 0.18 * np.clip((-c_tpi) / 25.0, -0.3, 0.5)
                    - c_lidar_pen
                    + c_scar_bon
                )
                if np.any(ind10 <= 15.0):
                    scores = np.where(ind10 > 15.0, scores - 50.0, scores)
            else:
                if requires_atgm_range and relax_step == 0 and float(np.max(ea_los_pct)) < 20.0:
                    continue
                if is_sensor_shooter_exempt:
                    keyhole_bonus = np.where(
                        (c_tpi >= 3.0) & (c_tpi <= 26.0) & (c_slp_m >= 3.0) & (c_slp_m <= 12.0),
                        1.25,
                        np.where((c_tpi >= 1.5) & (c_tpi <= 28.0), 0.45, -0.05 * np.abs(c_tpi - 8.0) / 10.0),
                    )
                    massif_pen = np.zeros_like(c_rel)
                else:
                    keyhole_bonus = np.where(
                        (c_tpi >= 2.0) & (c_tpi <= 18.0) & (c_slp_m >= 2.0) & (c_slp_m <= 8.5) & (c_rel <= 65.0),
                        1.25,
                        np.where((c_tpi >= 0.5) & (c_tpi <= 20.0) & (c_rel <= 75.0), 0.35, -0.05 * np.abs(c_tpi - 6.0) / 10.0),
                    )
                    massif_pen = 0.025 * np.maximum(0.0, c_rel - 50.0)
                flat_pan_pen = np.where(
                    (c_tpi < 0.0) & (c_slp_m < 2.2) & (el.doctrinal_slot in ("MDF_1ST_ECH", "MDF_DEPTH", "GUARD", "MBZ_DEF_BN")),
                    0.55,
                    0.0,
                )
                df_overwatch_slots = ("MDF_1ST_ECH", "GUARD", "MBZ_ATR", "ATR_OVERWATCH", "FIXING_TK")
                if el.doctrinal_slot in df_overwatch_slots:
                    ea_w = 2.10 if el.doctrinal_slot in ("MBZ_ATR", "ATR_OVERWATCH") else 1.85
                elif el.doctrinal_slot == "BTG_RECON":
                    ea_w = 0.95
                elif el.doctrinal_slot in ("MDF_DEPTH", "MBZ_DEF_BN"):
                    ea_w = 0.35
                elif el.doctrinal_slot in ("CAR", "SHORAD"):
                    ea_w = 0.10
                else:
                    ea_w = 0.0
                asym_w = (
                    2.15 if (is_adapted and el.doctrinal_slot in ("MBZ_ATR", "ATR_OVERWATCH"))
                    else (1.65 if (is_adapted and el.doctrinal_slot in ("BTG_RECON", "DTG_RECON", "MDF_DEPTH", "MDF_1ST_ECH")) else 0.0)
                )
                c_rd = road_dist[cand_idx[:, 0], cand_idx[:, 1]]
                day1_road_pull = (
                    1.15 * np.minimum(c_rd / 1000.0, 2.0)
                    if ((not is_adapted) and el.doctrinal_slot in ("MDF_1ST_ECH", "MDF_DEPTH", "ATR_OVERWATCH"))
                    else 0.0
                )
                asym_prox_bonus = (
                    1.10 * asym_prox
                    if (is_adapted and el.doctrinal_slot in ("MDF_1ST_ECH", "MDF_DEPTH", "ATR_OVERWATCH", "MBZ_ATR"))
                    else 0.0
                )
                valley_bias = 0.45 if not is_adapted else 0.0
                recon_cover_bonus = 0.0
                if el.doctrinal_slot in ("BTG_RECON", "DTG_RECON"):
                    d_aa_pts, _ = _dist_to_polyline(c_xy[:, 0], c_xy[:, 1], axis_aa.waypoints_xy)
                    aa_corridor_pen = np.where(d_aa_pts < 750.0, 1.40, 0.0)
                    recon_pan_pen = np.where((c_tpi < 2.0) & (c_slp_m < 3.0), 1.35, 0.0)
                    recon_cover_bonus = (
                        0.55 * c_cov
                        + 0.75 * c_conc
                        - 0.85 * (flot_los_pct / 100.0)
                        - aa_corridor_pen
                        - recon_pan_pen
                    )
                scores = (
                    -0.85 * c_dist
                    + ea_w * (ea_los_pct / 100.0)
                    + asym_w * (asym_los_pct / 100.0)
                    + asym_prox_bonus
                    - valley_bias * (c_dist * 0.25)
                    - day1_road_pull
                    + keyhole_bonus
                    + 0.30 * c_cov
                    + recon_cover_bonus
                    - flat_pan_pen
                    - massif_pen
                    - c_lidar_pen
                    + c_scar_bon
                )
                # Strict lexicographic LOS tier gate for direct-fire / overwatch units (AB2 0x5b2d30)
                if el.doctrinal_slot in df_overwatch_slots and np.any(ea_los_pct >= 20.0):
                    scores = np.where(ea_los_pct <= 0.0, scores - 100.0, scores)

            best_k = int(np.argmax(scores))
            bx, by = float(c_xy[best_k, 0]), float(c_xy[best_k, 1])
            # 90% HPD radius from top 12% candidates
            order = np.argsort(scores)[::-1]
            top_n = max(3, int(math.ceil(0.12 * len(order))))
            top_pts = c_xy[order[:top_n]]
            hpd90 = float(np.percentile(np.hypot(top_pts[:, 0] - bx, top_pts[:, 1] - by), 90))
            hpd90 = max(220.0, min(1400.0, hpd90))

            s_bk = {
                "dist_pen": round(float(-0.85 * c_dist[best_k]), 3),
                "ea_los": round(float(ea_los_pct[best_k]), 1),
                "flot_los": round(float(flot_los_pct[best_k]), 1),
                "asym_los": round(float(asym_los_pct[best_k]), 1),
                "lidar_tier": int(c_lidar_tier[best_k]),
            }
            cand_choice = (bx, by, float(ea_los_pct[best_k]), float(flot_los_pct[best_k]), hpd90, s_bk)
            if el_lidar_grp != LIDAR_GROUP_RECON_DISMOUNT and relax_step < 2 and int(c_lidar_tier[best_k]) == 0:
                if lidar_fallback_chosen is None:
                    lidar_fallback_chosen = cand_choice
                continue
            chosen = cand_choice
            break

        if chosen is None and lidar_fallback_chosen is not None:
            chosen = lidar_fallback_chosen

        if chosen is None:
            # Safe fallback strictly inside bounds and slope-feasible
            st_fb = terrain.sample_at(tx, ty)
            chosen = (tx, ty, 0.0, 0.0, 500.0, {"fallback": 1.0})

        ux, uy, ea_los, fl_los, hpd90, s_bk = chosen
        st = terrain.sample_at(ux, uy)
        s_proj, _, _ = _project_point_s_km(axis_aa.waypoints_xy, (ux, uy))

        df_fan = (
            terrain.compute_masked_range_polygon(ux, uy, min(el.max_df_range_m, 5500.0), obs_h_m=2.5, tgt_h_m=2.0, n_rays=60)
            if (el.max_df_range_m >= 1800.0 and el.doctrinal_slot != "TOC" and el.bda_pct > 15.0)
            else []
        )
        ada_fan = (
            terrain.compute_masked_range_polygon(ux, uy, min(el.max_ada_range_m, 15000.0), obs_h_m=4.5, tgt_h_m=150.0, n_rays=60, is_rf=True)
            if (el.max_ada_range_m >= 4000.0 and el.bda_pct > 15.0)
            else []
        )

        placed_units.append(
            PlacedOrbatUnit(
                unit_id=el.unit_id,
                designation=el.designation,
                short_label=el.short_label,
                echelon_id=el.echelon_id,
                branch_type=el.branch_type,
                functional_role=el.functional_role,
                doctrinal_slot=el.doctrinal_slot,
                wff=el.wff,
                equipment_summary=el.equipment_summary,
                qty_current=el.qty_current,
                qty_authorized=el.qty_authorized,
                bda_pct=el.bda_pct,
                hvt_score=el.hvt_score,
                x=round(ux, 1),
                y=round(uy, 1),
                elev_m=round(st["elev_m"], 1),
                slope_p90_deg=round(st["slope_p90_deg"], 1),
                slope_mean_deg=round(st["slope_mean_deg"], 1),
                tpi_m=round(st["tpi_m"], 1),
                road_dist_m=round(st["road_dist_m"], 1),
                ea_los_pct=round(ea_los, 1),
                blue_flot_los_pct=round(fl_los, 1),
                aa_s_km=round(s_proj, 2),
                hpd90_radius_m=round(hpd90, 1),
                status="templated",
                score_breakdown=s_bk,
                df_fan_xy=df_fan,
                ada_fan_xy=ada_fan,
            )
        )

    # Derived Tactical Graphics (Curvilinear Phase Lines, Obstacle Belt, EA, Mission Arrows, CATK Axis, Seams)
    graphics: list[UnifiedGraphic] = []
    feba_pts = [_sample_polyline_s_n(axis_aa.waypoints_xy, feba_s_km, n_km, bounds)[0] for n_km in (-5.5, -2.7, 0.0, 2.7, 5.5)]
    graphics.append(UnifiedGraphic("PL_FEBA", "PL FEBA / LD" if is_attack else "PL FEBA", feba_pts, {}))

    if handover_s_km is not None:
        ho_pts = [_sample_polyline_s_n(axis_aa.waypoints_xy, handover_s_km, n_km, bounds)[0] for n_km in (-5.5, -2.5, 0.0, 2.5, 5.5)]
        graphics.append(UnifiedGraphic("PL_HANDOVER", "PL HANDOVER", ho_pts, {}))

    ea_circle = [
        (round(ea_xy[0] + ea_radius_m * math.cos(a), 1), round(ea_xy[1] + ea_radius_m * math.sin(a), 1))
        for a in np.linspace(0.0, 2.0 * math.pi, 36, endpoint=True)
    ]
    graphics.append(UnifiedGraphic("EA", "Primary EA", ea_circle, {"radius_m": ea_radius_m}))

    for u in placed_units:
        if u.doctrinal_slot in ("MDF_1ST_ECH", "GUARD", "MBZ_ATR", "FIXING_TK", "ASSAULT_TK"):
            ref_aas = [axis_aa] if is_attack else blue_aas
            _, aa_vec = _nearest_aa_vec(u.x, u.y, ref_aas)
            dx_ea, dy_ea = ea_xy[0] - u.x, ea_xy[1] - u.y
            nrm_ea = math.hypot(dx_ea, dy_ea) or 1.0
            vx, vy = dx_ea / nrm_ea, dy_ea / nrm_ea
            if is_attack:
                if (vx * aa_vec[0] + vy * aa_vec[1]) <= 0.05:
                    vx, vy = aa_vec[0], aa_vec[1]
            else:
                if (vx * aa_vec[0] + vy * aa_vec[1]) >= -0.05:
                    vx, vy = -aa_vec[0], -aa_vec[1]
            p0 = (round(u.x + vx * 300.0, 1), round(u.y + vy * 300.0, 1))
            p1 = (round(u.x + vx * 1450.0, 1), round(u.y + vy * 1450.0, 1))
            task_kind = (
                "BLOCK" if u.doctrinal_slot in ("MBZ_ATR", "ATR_OVERWATCH")
                else ("FIX" if u.doctrinal_slot in ("FIXING_TK", "MDF_1ST_ECH") else "DISRUPT")
            )
            graphics.append(
                UnifiedGraphic(
                    "MISSION_TASK",
                    f"{task_kind} {u.short_label}",
                    [p0, p1],
                    {"unit_id": u.unit_id, "task_kind": task_kind},
                )
            )

    # Seams between adjacent 1st-echelon maneuver units
    m_front = [u for u in placed_units if u.doctrinal_slot in ("MDF_1ST_ECH", "MDF_DEPTH", "GUARD", "FIXING_TK")]
    for a, b in zip(m_front[:-1], m_front[1:]):
        mx, my = 0.5 * (a.x + b.x), 0.5 * (a.y + b.y)
        nx, ny = -(b.y - a.y), (b.x - a.x)
        nn = math.hypot(nx, ny) or 1.0
        nx, ny = nx / nn * 1300.0, ny / nn * 1300.0
        graphics.append(UnifiedGraphic("SEAM", f"Seam {a.short_label}/{b.short_label}", [(round(mx - nx, 1), round(my - ny, 1)), (round(mx + nx, 1), round(my + ny, 1))], {}))

    # 8 HARD QA Gates
    qa_gates: list[UnifiedQAGate] = []
    el_by_id = {e.unit_id: e for e in tt.elements}

    # 1. INSET_500M
    bad_in = [u.unit_id for u in placed_units if min(u.x - xmin, xmax - u.x, u.y - ymin, ymax - u.y) < 480.0]
    min_in = min(min(u.x - xmin, xmax - u.x, u.y - ymin, ymax - u.y) for u in placed_units)
    qa_gates.append(UnifiedQAGate("INSET_500M", len(bad_in) == 0, "HARD", f"min={min_in:.0f}m", "OK" if not bad_in else f"Violators: {bad_in}"))

    # 2. ANTI_STACK
    min_pair = float("inf")
    st_bad = []
    for i in range(len(placed_units)):
        for j in range(i + 1, len(placed_units)):
            d = math.hypot(placed_units[i].x - placed_units[j].x, placed_units[i].y - placed_units[j].y)
            min_pair = min(min_pair, d)
            req = 480.0 if ("PLT" in (placed_units[i].echelon_id, placed_units[j].echelon_id)) else 580.0
            if d < req:
                st_bad.append(f"{placed_units[i].unit_id}-{placed_units[j].unit_id}({d:.0f}m)")
    qa_gates.append(UnifiedQAGate("ANTI_STACK", len(st_bad) == 0, "HARD", f"min_pair={min_pair:.0f}m", "OK" if not st_bad else f"Stacked: {st_bad}"))

    # 3. SLOPE_ENVELOPE
    slp_bad = []
    max_s90 = 0.0
    for u in placed_units:
        if u.status == "confirmed":
            continue
        lim = el_by_id[u.unit_id].limiting_slope_deg
        max_s90 = max(max_s90, u.slope_p90_deg)
        if u.slope_p90_deg > lim + 0.5 and u.slope_mean_deg > lim + 0.5:
            slp_bad.append(f"{u.unit_id}({u.slope_mean_deg:.1f}>{lim:.1f})")
    qa_gates.append(UnifiedQAGate("SLOPE_ENVELOPE", len(slp_bad) == 0, "HARD", f"max_p90={max_s90:.1f}d", "OK" if not slp_bad else f"Steep: {slp_bad}"))

    # 4. ROAD_TETHER (CALL_14 with flat valley/Bitter Springs hardpack allowance matching solver mask)
    rd_bad = []
    max_rd = 0.0
    for u in placed_units:
        if u.status == "confirmed":
            continue
        rt = el_by_id[u.unit_id].road_tether_m
        if rt is not None and u.doctrinal_slot not in ("DTG_RECON", "BTG_RECON", "ENGR_OBSTACLE"):
            max_rd = max(max_rd, u.road_dist_m)
            st_u_rd = terrain.sample_at(u.x, u.y)
            r_u, c_u = terrain.xy_to_rc(u.x, u.y)
            flat_hardpack = (
                st_u_rd["valley_relief_m"] <= 35.0
                and u.slope_p90_deg <= 6.5
                and bool(rc_wheel[int(r_u), int(c_u)])
            )
            allow_rd = max(rt + 380.0, 1920.0) if flat_hardpack else (rt + 380.0)
            if u.road_dist_m > allow_rd:
                rd_bad.append(f"{u.unit_id}({u.road_dist_m:.0f}>{allow_rd:.0f})")
    qa_gates.append(UnifiedQAGate("ROAD_TETHER", len(rd_bad) == 0, "HARD", f"max_rd={max_rd:.0f}m", "OK" if not rd_bad else f"Untethered: {rd_bad}"))

    # 5. HANDOVER_LOCK
    ho_bad = []
    if handover_s_km is not None:
        for u in placed_units:
            if u.status == "confirmed":
                continue
            if u.doctrinal_slot == "MBZ_ATR":
                if (not is_attack and u.aa_s_km < handover_s_km - 0.15) or (is_attack and u.aa_s_km > handover_s_km + 0.15):
                    ho_bad.append(f"{u.unit_id}(s={u.aa_s_km:.1f})")
    qa_gates.append(UnifiedQAGate("HANDOVER_LOCK", len(ho_bad) == 0, "HARD", f"PL_HO={handover_s_km or 0:.1f}k", "OK" if not ho_bad else f"Violators: {ho_bad}"))

    # 6. C2_EW_MASKING
    mask_bad = [
        f"{u.unit_id}({u.blue_flot_los_pct:.0f}%)"
        for u in placed_units
        if u.status != "confirmed" and u.doctrinal_slot in ("TOC", "EW_UAS", "DS_ARTY", "MRL", "MORTAR") and u.blue_flot_los_pct > 5.0
    ]
    max_fl = max(
        [u.blue_flot_los_pct for u in placed_units if u.status != "confirmed" and u.doctrinal_slot in ("TOC", "EW_UAS", "DS_ARTY", "MRL", "MORTAR")],
        default=0.0,
    )
    qa_gates.append(UnifiedQAGate("C2_EW_MASKING", len(mask_bad) == 0, "HARD", f"max_flot_los={max_fl:.1f}%", "OK" if not mask_bad else f"Exposed: {mask_bad}"))

    # 7. COUNTER_AA_ARROWS
    arr_bad = []
    worst_dot = -1.0
    for g in graphics:
        if g.kind == "MISSION_TASK" and len(g.pts_xy) >= 2:
            vx, vy = g.pts_xy[1][0] - g.pts_xy[0][0], g.pts_xy[1][1] - g.pts_xy[0][1]
            vn = math.hypot(vx, vy) or 1.0
            vx, vy = vx / vn, vy / vn
            ref_aas = [axis_aa] if is_attack else blue_aas
            _, aa_v = _nearest_aa_vec(g.pts_xy[0][0], g.pts_xy[0][1], ref_aas)
            # For defense, Red fire/CATK opposes Blue AA (dot < 0); for Red Attack, Red fires align Westward vs Blue Defense
            dp = vx * aa_v[0] + vy * aa_v[1]
            chk = -dp if is_attack else dp
            worst_dot = max(worst_dot, chk)
            if chk >= 0.0:
                arr_bad.append(f"{g.label}(dot={chk:.2f})")
    qa_gates.append(UnifiedQAGate("COUNTER_AA_ARROWS", len(arr_bad) == 0, "HARD", f"worst_dot={worst_dot:.2f}", "OK" if not arr_bad else f"Aligned: {arr_bad}"))

    # 8. UNCLIPPED_RECON_DEPTH
    u_btg = next((u for u in placed_units if u.doctrinal_slot == "BTG_RECON"), None)
    u_dtg = next((u for u in placed_units if u.doctrinal_slot == "DTG_RECON"), None)
    feba_pt, _ = _sample_polyline_s_n(axis_aa.waypoints_xy, feba_s_km, 0.0, bounds)
    d_feba_btg = math.hypot(u_btg.x - feba_pt[0], u_btg.y - feba_pt[1]) / 1000.0 if u_btg else 0.0
    d_btg_dtg = math.hypot(u_dtg.x - u_btg.x, u_dtg.y - u_btg.y) / 1000.0 if (u_dtg and u_btg) else 0.0
    rec_ok = (d_feba_btg >= 3.0) and (d_btg_dtg >= 5.5)
    qa_gates.append(UnifiedQAGate("UNCLIPPED_RECON_DEPTH", rec_ok, "HARD", f"BTG={d_feba_btg:.1f}k | DTG+{d_btg_dtg:.1f}k", "OK" if rec_ok else "Clipped recon depth"))

    # 9. BN_FRONTAGE_SEPARATION
    bn_sep_bad = []
    min_man_bn = float("inf")
    min_bz_sz = float("inf")
    for i in range(len(placed_units)):
        for j in range(i + 1, len(placed_units)):
            ua, ub = placed_units[i], placed_units[j]
            req = _required_pair_separation_m(
                ua.doctrinal_slot, ua.echelon_id, ub.doctrinal_slot, ub.echelon_id, is_attack, echelon_norms
            )
            d = math.hypot(ua.x - ub.x, ua.y - ub.y)
            a_mbn = (ua.doctrinal_slot in _MANEUVER_SLOTS) and (ua.echelon_id in ("MIBN_AGMR", "BN"))
            b_mbn = (ub.doctrinal_slot in _MANEUVER_SLOTS) and (ub.echelon_id in ("MIBN_AGMR", "BN"))
            if a_mbn and b_mbn:
                min_man_bn = min(min_man_bn, d)
            if (a_mbn and ub.doctrinal_slot in _SUPPORT_SLOTS) or (b_mbn and ua.doctrinal_slot in _SUPPORT_SLOTS):
                min_bz_sz = min(min_bz_sz, d)
            if d < req - 50.0 and not (ua.status == "confirmed" and ub.status == "confirmed"):
                bn_sep_bad.append(f"{ua.unit_id}-{ub.unit_id}({d:.0f}<{req:.0f})")
    bn_metric = (
        f"man_bn={min_man_bn:.0f}m" if min_man_bn < 1e8 else "man_bn=n/a"
    ) + (f" | bz_sz={min_bz_sz:.0f}m" if min_bz_sz < 1e8 else "")
    qa_gates.append(
        UnifiedQAGate(
            "BN_FRONTAGE_SEPARATION",
            len(bn_sep_bad) == 0,
            "HARD",
            bn_metric,
            "OK" if not bn_sep_bad else f"Cramped: {bn_sep_bad[:4]}",
        )
    )

    # 10. VEHICLE_FOOTPRINT_CONSERVATION (Sub-unit BPs & exact qty_current vehicles)
    recon_op_anchors: dict[str, list[tuple[float, float]]] = {}
    recon_ops_payload: dict[str, Any] | None = None
    u_rec_btg = next((u for u in placed_units if u.doctrinal_slot == "BTG_RECON" and u.bda_pct > 15.0), None)
    if u_rec_btg is not None and not is_attack:
        recon_ops_payload = place_concealed_recon_ops(
            anchor_xy=(u_rec_btg.x, u_rec_btg.y),
            axis_pts=axis_aa.waypoints_xy,
            blue_flot_arr=blue_flot_arr,
            ea_xy=ea_xy,
            terrain=terrain,
            t_grid=t_grid,
            los_eng=los_eng,
            n_ops=2,
        )
        if recon_ops_payload.get("ops"):
            recon_op_anchors[u_rec_btg.unit_id] = [
                (float(op["x"]), float(op["y"])) for op in recon_ops_payload["ops"]
            ]

    subunits, vehicles, footprint_summaries, fp_audit = deploy_subunits_and_vehicles(
        db=db,
        terrain=terrain,
        units=placed_units,
        axis_pts=axis_aa.waypoints_xy,
        ea_xy=ea_xy,
        is_attack=is_attack,
        bda_state=bda_state,
        recon_op_anchors=recon_op_anchors or None,
    )
    qa_gates.append(
        UnifiedQAGate(
            "VEHICLE_FOOTPRINT_CONSERVATION",
            fp_audit.passed,
            "HARD",
            f"veh={fp_audit.deployed_total}/{fp_audit.expected_total} | inter={fp_audit.min_inter_bn_veh_m:.0f}m",
            fp_audit.detail,
        )
    )

    # Terrain-shaped Engagement Area + Flank Recon OPs / Screen Line + Prepared (P) Subsequent BPs & TRPs
    unit_slot_lookup = {u.unit_id: u.doctrinal_slot for u in placed_units}
    fwd_bp_hulls = [
        s.hull_xy for s in subunits
        if unit_slot_lookup.get(s.parent_unit_id, s.doctrinal_slot) in ("MDF_1ST_ECH", "GUARD", "MBZ_ATR", "ATR_OVERWATCH")
        and len(s.hull_xy) >= 3
    ]
    fwd_shooters = [
        (u.x, u.y) for u in placed_units
        if u.doctrinal_slot in ("MDF_1ST_ECH", "GUARD", "MBZ_ATR", "ATR_OVERWATCH", "FIXING_TK") and u.bda_pct > 15.0
    ]
    shaped_ea_ring, shaped_ea_cen = compute_terrain_shaped_ea(
        ea_xy=ea_xy,
        ea_radius_m=ea_radius_m,
        axis_pts=axis_aa.waypoints_xy,
        forward_shooter_xy=fwd_shooters,
        defender_bp_hulls=fwd_bp_hulls,
        terrain=terrain,
        los_eng=los_eng,
    )
    ea_short_names = {"K4": "WHALE", "K1": "RAZISH", "K6": "GRANITE"}
    ea_name = f"EA {ea_short_names.get(kt_id_used, kt_id_used)}"
    graphics = [g for g in graphics if g.kind != "EA"]
    graphics.append(
        UnifiedGraphic(
            "EA",
            ea_name,
            shaped_ea_ring,
            {"radius_m": ea_radius_m, "center_xy": list(shaped_ea_cen), "terrain_shaped": True},
        )
    )
    # Terrain-anchored doctrinal obstacle & minefield architecture (MINEFIELD_FIX/TURN/SCAT, AT_DITCH, OBSTACLE_LANE, TURN)
    obs_el = next((u for u in placed_units if u.doctrinal_slot in ("ENGR_OBSTACLE", "BREACH_ENGR")), None)
    obs_plan = plan_doctrinal_obstacle_system(
        ea_xy=ea_xy,
        ea_ring_xy=shaped_ea_ring,
        axis_pts=axis_aa.waypoints_xy,
        anchor_xy=anchor_xy,
        feba_s_km=feba_s_km,
        handover_s_km=handover_s_km,
        placed_units=placed_units,
        subunits=subunits,
        terrain=terrain,
        los_eng=los_eng,
        doctemp_id=tt.doctemp_id,
        adaptation_phase=adaptation_phase,
        is_attack=is_attack,
        engr_unit_id=obs_el.unit_id if obs_el else "CO_21_EN",
    )
    obs_polylines: list[list[tuple[float, float]]] = obs_plan.get("emplaced_spines", [])
    for og in obs_plan.get("graphics", []):
        graphics.append(UnifiedGraphic(og["kind"], og["label"], og["pts_xy"], og["meta"]))

    car_u = next((u for u in placed_units if u.doctrinal_slot in ("CAR", "EXPLOIT_TK")), None)
    if car_u:
        mid_x, mid_y = 0.5 * (car_u.x + ea_xy[0]), 0.5 * (car_u.y + ea_xy[1])
        catk_meta: dict[str, Any] = {"unit_id": car_u.unit_id}
        in_b = (
            xmin <= car_u.x <= xmax and ymin <= car_u.y <= ymax
            and xmin <= ea_xy[0] <= xmax and ymin <= ea_xy[1] <= ymax
        )
        if in_b:
            car_mob = mobility_class_for_branch(car_u.branch_type)
            r_fast = pathfinder.find_route((car_u.x, car_u.y), ea_xy, car_mob, mode=PathMode.FAST, threat_xy=ea_xy)
            r_cov = pathfinder.find_route(
                (car_u.x, car_u.y),
                ea_xy,
                car_mob,
                mode=PathMode.COVERED,
                threat_xy=ea_xy,
                obstacle_polylines=obs_polylines,
            )
            lane_xy: list[float] | None = None
            for ob_poly in obs_polylines:
                for p1, p2 in zip(r_cov.waypoints_xy[:-1], r_cov.waypoints_xy[1:]):
                    for q1, q2 in zip(ob_poly[:-1], ob_poly[1:]):
                        denom = (p1[0] - p2[0]) * (q1[1] - q2[1]) - (p1[1] - p2[1]) * (q1[0] - q2[0])
                        if abs(denom) < 1e-6:
                            continue
                        t_u = ((p1[0] - q1[0]) * (q1[1] - q2[1]) - (p1[1] - q1[1]) * (q1[0] - q2[0])) / denom
                        u_v = -((p1[0] - p2[0]) * (p1[1] - q1[1]) - (p1[1] - p2[1]) * (p1[0] - q1[0])) / denom
                        if 0.0 <= t_u <= 1.0 and 0.0 <= u_v <= 1.0:
                            lane_xy = [
                                round(p1[0] + t_u * (p2[0] - p1[0]), 1),
                                round(p1[1] + t_u * (p2[1] - p1[1]), 1),
                            ]
                            break
                    if lane_xy is not None:
                        break
                if lane_xy is not None:
                    break
            catk_meta.update({
                "ab2_fast_length_m": r_fast.total_length_m,
                "ab2_fast_exposed_frac": r_fast.exposed_fraction,
                "ab2_fast_transit_min": r_fast.transit_min,
                "ab2_covered_length_m": r_cov.total_length_m,
                "ab2_covered_exposed_frac": r_cov.exposed_fraction,
                "ab2_covered_mean_cover": r_cov.mean_cover,
                "ab2_covered_transit_min": r_cov.transit_min,
                "ab2_covered_waypoints_xy": r_cov.waypoints_xy,
            })
            if lane_xy is not None:
                catk_meta["obstacle_lane_xy"] = lane_xy
                lx_c, ly_c = float(lane_xy[0]), float(lane_xy[1])
                graphics.append(
                    UnifiedGraphic(
                        "OBSTACLE_LANE",
                        "LANE",
                        [(round(lx_c, 1), round(ly_c - 80.0, 1)), (round(lx_c, 1), round(ly_c + 80.0, 1))],
                        {"kind": "FRIENDLY_LANE", "center_xy": [lx_c, ly_c]},
                    )
                )
        graphics.append(UnifiedGraphic("COUNTERATTACK_AXIS", "CATK / Exploit Axis", [(car_u.x, car_u.y), (round(mid_x, 1), round(mid_y, 1)), ea_xy], catk_meta))
    if recon_ops_payload:
        for op in recon_ops_payload.get("ops", []):
            graphics.append(
                UnifiedGraphic(
                    "OP_MARKER",
                    str(op["label"]),
                    [(float(op["x"]), float(op["y"]))],
                    {"role": str(op["label"]), "tpi_m": float(op["tpi_m"]), "exposure": float(op["exposure"])},
                )
            )
        scr_pts = recon_ops_payload.get("screen_line") or []
        if len(scr_pts) >= 2:
            graphics.append(
                UnifiedGraphic(
                    "SCREEN_LINE",
                    "SCREEN",
                    [(float(p[0]), float(p[1])) for p in scr_pts],
                    {"kind": "SCREEN"},
                )
            )
    if not is_attack:
        sub_trps = compute_subsequent_bp_and_trps(
            placed_units=placed_units,
            ea_ring_xy=shaped_ea_ring,
            ea_center_xy=shaped_ea_cen,
            axis_pts=axis_aa.waypoints_xy,
            terrain=terrain,
            t_grid=t_grid,
            los_eng=los_eng,
            subunits=subunits,
        )
        for t in sub_trps.get("trps", []):
            graphics.append(
                UnifiedGraphic(
                    "TRP",
                    str(t["label"]),
                    [(float(t["x"]), float(t["y"]))],
                    {"pos": [float(t["x"]), float(t["y"])]},
                )
            )
        for sbp in sub_trps.get("subsequent_bps", []):
            graphics.append(
                UnifiedGraphic(
                    "SUBSEQUENT_BP",
                    str(sbp["label"]),
                    [(float(p[0]), float(p[1])) for p in sbp["pts_xy"]],
                    {"orientation_deg": float(sbp["orientation_deg"]), "status": "prepared"},
                )
            )
        for rb in sub_trps.get("retro_bounds", []):
            rb_meta: dict[str, Any] = {"kind": "RETROGRADE_BOUND"}
            if rb.get("overwatch_from"):
                rb_meta["overwatch_from"] = [float(rb["overwatch_from"][0]), float(rb["overwatch_from"][1])]
            graphics.append(
                UnifiedGraphic(
                    "RETROGRADE_BOUND",
                    str(rb["label"]),
                    [(float(p[0]), float(p[1])) for p in rb["pts_xy"]],
                    rb_meta,
                )
            )

    # 11. TACTICAL_TERRAIN_AND_RANGE (EA trafficable valley, ATGM range lock, zero cliffs/summits, mortar defilade)
    st_ea_chk = terrain.sample_at(*ea_xy)
    terr_bad: list[str] = []
    if st_ea_chk["slope_mean_deg"] > 9.0 or st_ea_chk["tpi_m"] > 12.0:
        terr_bad.append(f"ea({st_ea_chk['slope_mean_deg']:.1f}d,tpi={st_ea_chk['tpi_m']:+.0f})")
    unit_status_map = {u.unit_id: u.status for u in placed_units}
    for u in placed_units:
        if u.status != "confirmed" and u.doctrinal_slot in ("MBZ_ATR", "ATR_OVERWATCH"):
            el_u = el_by_id[u.unit_id]
            if el_u.max_df_range_m >= 2500.0:
                d_ea_u = math.hypot(u.x - ea_xy[0], u.y - ea_xy[1])
                if d_ea_u > 0.92 * el_u.max_df_range_m:
                    terr_bad.append(f"at_rng:{u.unit_id}({d_ea_u:.0f}m)")
    max_man_slp = 0.0
    max_rel = 0.0
    max_mtr_tpi = -99.0
    for sub in subunits:
        if unit_status_map.get(sub.parent_unit_id) == "confirmed":
            continue
        is_small_sensor = (sub.branch_type in ("RECON", "EW")) or (sub.branch_type == "ATGM" and sub.vehicle_count <= 6)
        if is_small_sensor:
            continue
        sub_rd = terrain.sample_at(sub.cx, sub.cy)["road_dist_m"]
        rel_v = float(getattr(sub, "valley_relief_m", 0.0))
        rc_v = float(getattr(sub, "road_connected_pct", 100.0))
        if sub.branch_type in ("MORTAR", "ARTILLERY", "MRL"):
            max_rel = max(max_rel, rel_v)
            if sub.slope_p90_deg > 11.5:
                terr_bad.append(f"cliff:{sub.subunit_id}({sub.slope_p90_deg:.1f}d)")
            if rel_v > 85.0 and sub_rd > 220.0:
                terr_bad.append(f"massif:{sub.subunit_id}(+{rel_v:.0f}m)")
            if rc_v < 80.0:
                terr_bad.append(f"noegress:{sub.subunit_id}({rc_v:.0f}%)")
            if sub.branch_type == "MORTAR":
                max_mtr_tpi = max(max_mtr_tpi, sub.tpi_m)
                if sub.tpi_m > 5.0:
                    terr_bad.append(f"mtr:{sub.subunit_id}(tpi={sub.tpi_m:+.1f})")
        elif sub.branch_type in ("MECH_APC", "MOTORIZED"):
            max_man_slp = max(max_man_slp, sub.slope_p90_deg)
            max_rel = max(max_rel, rel_v)
            if sub.slope_p90_deg > 14.0:
                terr_bad.append(f"cliff:{sub.subunit_id}({sub.slope_p90_deg:.1f}d)")
            if rel_v > 90.0 and sub_rd > 220.0:
                terr_bad.append(f"massif:{sub.subunit_id}(+{rel_v:.0f}m)")
            if sub.tpi_m > 34.0:
                terr_bad.append(f"peak:{sub.subunit_id}(tpi={sub.tpi_m:.0f})")
            if rc_v < 80.0:
                terr_bad.append(f"noegress:{sub.subunit_id}({rc_v:.0f}%)")
        elif sub.branch_type in ("MECH_IFV", "ARMOR"):
            max_man_slp = max(max_man_slp, sub.slope_p90_deg)
            max_rel = max(max_rel, rel_v)
            if sub.slope_p90_deg > 16.0:
                terr_bad.append(f"cliff:{sub.subunit_id}({sub.slope_p90_deg:.1f}d)")
            if rel_v > 100.0 and sub_rd > 220.0:
                terr_bad.append(f"massif:{sub.subunit_id}(+{rel_v:.0f}m)")
            if sub.tpi_m > 34.0:
                terr_bad.append(f"peak:{sub.subunit_id}(tpi={sub.tpi_m:.0f})")
            if rc_v < 80.0:
                terr_bad.append(f"noegress:{sub.subunit_id}({rc_v:.0f}%)")
    mtr_txt = f"{max_mtr_tpi:+.1f}" if max_mtr_tpi > -90.0 else "n/a"
    qa_gates.append(
        UnifiedQAGate(
            "TACTICAL_TERRAIN_AND_RANGE",
            len(terr_bad) == 0,
            "HARD",
            f"ea={st_ea_chk['slope_mean_deg']:.1f}d | max_man={max_man_slp:.1f}d | max_rel=+{max_rel:.0f}m | mtr_tpi={mtr_txt}",
            "OK" if not terr_bad else f"Bad: {terr_bad[:4]}",
        )
    )

    # Advisory ISV Asymmetric Bypass Audit
    uncovered: list[dict[str, Any]] = []
    df_observers = [u for u in placed_units if u.df_fan_xy]
    for am in asym_meta:
        best_cov = 0.0
        for u in df_observers:
            el_m = el_by_id[u.unit_id]
            cov = terrain.masked_coverage_fraction_along_polyline((u.x, u.y), am["pts"], min(el_m.max_df_range_m, 5500.0))
            best_cov = max(best_cov, cov)
        if best_cov < 0.25:
            uncovered.append({"mc_id": am["mc_id"], "name": am["name"], "max_red_cov": round(best_cov, 2)})

    # 20-trial Monte Carlo Jitter around EA interception
    rng = np.random.default_rng(42)
    interceptions = 0
    trials = 20
    front_watchers = [u for u in placed_units if u.doctrinal_slot in ("MDF_1ST_ECH", "MDF_DEPTH", "GUARD", "MBZ_ATR", "BTG_RECON", "FIXING_TK")]
    if front_watchers:
        pts_w = np.asarray([(u.x, u.y) for u in front_watchers], dtype=np.float64)
        for _ in range(trials):
            jx = rng.normal(ea_xy[0], 450.0, size=1)[0]
            jy = rng.normal(ea_xy[1], 450.0, size=1)[0]
            los_j = terrain.los_mask(pts_w, [[jx, jy]])[:, 0]
            dists_j = np.hypot(pts_w[:, 0] - jx, pts_w[:, 1] - jy)
            if np.any(los_j & (dists_j <= 5500.0)):
                interceptions += 1
    mc_rate = round(100.0 * interceptions / trials, 1)

    all_hard = all(g.passed for g in qa_gates if g.severity == "HARD")
    solve_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    return UnifiedSITTEMP(
        run_id=f"{root_unit_id}__{doctemp_id}__{ecoa_id}__{adaptation_phase}",
        ecoa_id=ecoa_id,
        sector_id=terrain.sector_id,
        bounds=bounds,
        root_unit_id=root_unit_id,
        root_designation=tt.root_designation,
        doctemp_id=doctemp_id,
        doctemp_name=tt.doctemp_name,
        subtype=tt.subtype,
        prep_state=prep_state,
        adaptation_phase=adaptation_phase,
        combat_slant_pct=tt.combat_slant_pct,
        blue_aa_ids=list(blue_aa_ids),
        main_effort_aa_id=main_effort_aa_id,
        anchor_kt_id=kt_id_used,
        feba_s_km=round(feba_s_km, 2),
        handover_s_km=round(handover_s_km, 2) if handover_s_km is not None else None,
        ea_center_xy=ea_xy,
        ea_radius_m=ea_radius_m,
        reconstructed_aas=blue_aas if not is_attack else blue_aas + [axis_aa],
        units=placed_units,
        graphics=graphics,
        qa_gates=qa_gates,
        all_hard_gates_passed=all_hard,
        mc_intercept_rate=mc_rate,
        uncovered_isv_corridors=uncovered,
        solve_ms=solve_ms,
        subunits=subunits,
        vehicles=vehicles,
        footprint_summaries=footprint_summaries,
    )
