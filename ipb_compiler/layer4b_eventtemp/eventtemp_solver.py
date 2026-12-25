"""IPB Step-4b EventTempSolver: ECOA Divergence NAIs, DB2/DB3 Math TPLs, TAIs, HPTL & DSM."""

from __future__ import annotations

import json
import math
import time
from dataclasses import asdict, dataclass
from typing import Any, Sequence

import numpy as np

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer4_solver.unified_sittemp_solver import (
    PlacedOrbatUnit,
    UnifiedSITTEMP,
    _orient_and_stitch,
    _resample_polyline,
    _sample_polyline_s_n,
)


def utm11n_to_mgrs(x: float, y: float, digits: int = 8) -> str:
    """Convert Fort Irwin UTM Zone 11N coordinates (EPSG:26911) to MGRS (11S NU/NV)."""
    sq = "NV" if y >= 3900000.0 else "NU"
    e_rem = x % 100000.0
    n_rem = y % 100000.0
    if digits == 6:
        e3 = int(round(e_rem / 100.0)) % 1000
        n3 = int(round(n_rem / 100.0)) % 1000
        return f"{sq} {e3:03d} {n3:03d}"
    e4 = int(round(e_rem / 10.0)) % 10000
    n4 = int(round(n_rem / 10.0)) % 10000
    return f"11S {sq} {e4:04d} {n4:04d}"


def mgrs_to_utm11n(mgrs_str: str) -> tuple[float, float]:
    """Convert Fort Irwin MGRS string (e.g. '11S NV 4320 0650' or 'NV 432 065') to UTM 11N (x, y)."""
    raw = "".join(mgrs_str.strip().upper().split())
    if raw.startswith("11S"):
        raw = raw[3:]
    if len(raw) < 8 or not raw[:2].isalpha():
        raise ValueError(f"Invalid Fort Irwin MGRS grid string: {mgrs_str!r}")
    sq = raw[:2]
    digits = raw[2:]
    if not digits.isdigit() or len(digits) not in (6, 8, 10):
        raise ValueError(f"Expected 6, 8, or 10 MGRS digits in {mgrs_str!r}")
    if sq == "NV":
        y_base = 3900000.0
    elif sq == "NU":
        y_base = 3800000.0
    else:
        raise ValueError(f"Unsupported Fort Irwin MGRS 100km square {sq!r} (expected NU or NV)")
    x_base = 500000.0
    half = len(digits) // 2
    scale = {3: 100.0, 4: 10.0, 5: 1.0}[half]
    e_val = int(digits[:half])
    n_val = int(digits[half:])
    return round(x_base + (e_val + 0.5) * scale if half == 3 else x_base + e_val * scale, 1), round(
        y_base + (n_val + 0.5) * scale if half == 3 else y_base + n_val * scale, 1
    )


@dataclass(frozen=True)
class TimePhaseLine:
    tpl_id: str
    label: str
    aa_id: str
    faction: str
    vehicle_id: str
    vehicle_short: str
    minutes_from_h0: float
    dist_km_from_start: float
    xy: tuple[float, float]
    mgrs: str
    pts_xy: list[tuple[float, float]]
    corridor_mc_id: str
    status: str  # ADVANCING | BLOCKED_NO_GO
    effective_speed_kmh: float
    defile_compression_min: float


@dataclass(frozen=True)
class ActiveNAI:
    nai_id: int
    nai_code: str
    name: str
    quadrant: str
    bounds_xy: tuple[float, float, float, float]
    cx: float
    cy: float
    mgrs: str
    ecoa1_units: list[str]
    ecoa2_units: list[str]
    ecoa1_indicator: str
    ecoa2_indicator: str
    discrimination_type: str  # CONFIRM_ECOA1 | CONFIRM_ECOA2 | SHARED_DECISIVE | DAY1_VS_ADAPTED
    priority_score: float
    pir_ref: str
    collection_window: str
    recommended_asset: str


@dataclass(frozen=True)
class TargetedAreaOfInterest:
    tai_id: str
    label: str
    xy: tuple[float, float]
    mgrs: str
    radius_m: float
    linked_nai_codes: list[str]
    linked_dp: str
    target_units: list[str]
    engagement_effect: str
    fires_asset: str
    trigger_window: str


@dataclass(frozen=True)
class HptlEntry:
    rank: int
    unit_id: str
    short_label: str
    echelon: str
    equipment_summary: str
    qty_current: int
    qty_authorized: int
    bda_pct: float
    hvt_score: float
    payoff_score: float
    ecoa1_mgrs: str
    ecoa2_mgrs: str
    tss_window: str
    attack_guidance: str
    preferred_system: str
    fires_battle_drill: str


@dataclass(frozen=True)
class DsmEntry:
    dp_id: str
    enemy_decision: str
    associated_nais: list[str]
    trigger_window: str
    indicators_ecoa1: str
    indicators_ecoa2: str
    friendly_action: str
    linked_tai: str
    pir_ref: str


@dataclass(frozen=True)
class EventQAGate:
    gate_id: str
    passed: bool
    severity: str
    metric: str
    detail: str


@dataclass(frozen=True)
class CompiledEventTemp:
    event_id: str
    ecoa1_id: str
    ecoa2_id: str
    sector_id: str
    bounds: tuple[float, float, float, float]
    ecoa1_main_aa_id: str
    ecoa2_main_aa_id: str
    tpl_axes_evaluated: list[tuple[str, str]]
    active_nais: list[ActiveNAI]
    time_phase_lines: list[TimePhaseLine]
    tais: list[TargetedAreaOfInterest]
    hptl: list[HptlEntry]
    dsm: list[DsmEntry]
    qa_gates: list[EventQAGate]
    all_hard_gates_passed: bool
    solve_ms: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _compute_aa_tpls(
    db: IPBFoundationDB,
    aa_id: str,
    vehicle_id: str,
    target_minutes: Sequence[float] = (15.0, 30.0, 45.0, 60.0, 75.0),
) -> list[TimePhaseLine]:
    """Walk stitched DB3 segments using exact DB2/DB3 speed & defile compression to compute TPLs."""
    prof = db.get_avenue_full_profile(aa_id)
    aa = prof["avenue"]
    seq = prof["corridor_sequence"]
    veh = db.get_vehicle(vehicle_id)
    veh_short = veh["short_name"]

    raw_segs = [json.loads(s["geometry_json"]) for s in seq]
    segs = [[(float(c[0]), float(c[1])) for c in sg] for sg in raw_segs if len(sg) >= 2]
    stitched = _orient_and_stitch(segs, aa["direction"])
    full_poly = _resample_polyline(stitched, step_m=200.0)

    # Compute ordered sub-segment slices matching seq[k] so distance tracks stitched polyline
    seg_records: list[dict[str, Any]] = []
    cum_s_km = 0.0
    # Estimate each segment's proportional arc share from DB3 length_km normalized onto stitched polyline length
    arr = np.asarray(full_poly, dtype=np.float64)
    total_poly_km = float(np.sum(np.hypot(np.diff(arr[:, 0]), np.diff(arr[:, 1]))) / 1000.0)
    raw_len_sum = sum(max(0.2, float(s["length_km"])) for s in seq) or 1.0
    scale = total_poly_km / raw_len_sum

    for s in seq:
        tr = db.get_corridor_trafficability(s["mc_id"], vehicle_id)
        seg_km = max(0.2, float(s["length_km"]) * scale)
        rating = tr["trafficability_rating"] if tr else "GO"
        eff_spd = float(tr["effective_speed_kmh"]) if tr else 35.0
        comp_min = float(tr["bn_defile_compression_min"]) if tr else 10.0
        base_t = float(tr["transit_time_min"]) if tr else 10.0
        defile_delay = max(0.0, 0.25 * (comp_min - base_t)) if s["segment_role"] == "KEY_CHOKE" else 0.0
        seg_min = (seg_km / max(2.0, eff_spd)) * 60.0 + defile_delay if rating != "NO_GO" and eff_spd > 0 else 999.0
        seg_records.append(
            {
                "mc_id": s["mc_id"],
                "mc_name": tr["mc_name"] if tr else s["name"],
                "s_start": cum_s_km,
                "s_end": cum_s_km + seg_km,
                "seg_km": seg_km,
                "rating": rating,
                "eff_spd": eff_spd,
                "seg_min": seg_min,
                "comp_min": comp_min,
            }
        )
        cum_s_km += seg_km

    out: list[TimePhaseLine] = []
    t_clock = 0.0
    target_idx = 0

    for seg in seg_records:
        if seg["rating"] == "NO_GO" or seg["eff_spd"] <= 0.0:
            pt, vec = _sample_polyline_s_n(full_poly, seg["s_start"], 0.0)
            nx, ny = -vec[1], vec[0]
            bar = [
                (round(pt[0] - nx * 1200.0, 1), round(pt[1] - ny * 1200.0, 1)),
                (round(pt[0] + nx * 1200.0, 1), round(pt[1] + ny * 1200.0, 1)),
            ]
            short_mc = seg["mc_name"].split(" Corridor")[0][:20]
            out.append(
                TimePhaseLine(
                    tpl_id=f"TPL_{aa_id}_{vehicle_id}_NOGO",
                    label=f"{veh_short} NO-GO ({short_mc})",
                    aa_id=aa_id,
                    faction=aa["faction"],
                    vehicle_id=vehicle_id,
                    vehicle_short=veh_short,
                    minutes_from_h0=round(t_clock, 1),
                    dist_km_from_start=round(seg["s_start"], 2),
                    xy=pt,
                    mgrs=utm11n_to_mgrs(pt[0], pt[1], digits=6),
                    pts_xy=bar,
                    corridor_mc_id=seg["mc_id"],
                    status="BLOCKED_NO_GO",
                    effective_speed_kmh=0.0,
                    defile_compression_min=round(seg["comp_min"], 1),
                )
            )
            break

        t_end = t_clock + seg["seg_min"]
        while target_idx < len(target_minutes) and target_minutes[target_idx] <= t_end:
            tm = float(target_minutes[target_idx])
            frac = max(0.0, min(1.0, (tm - t_clock) / max(1e-6, seg["seg_min"])))
            dist_km = seg["s_start"] + frac * seg["seg_km"]
            pt, vec = _sample_polyline_s_n(full_poly, dist_km, 0.0)
            nx, ny = -vec[1], vec[0]
            bar = [
                (round(pt[0] - nx * 1100.0, 1), round(pt[1] - ny * 1100.0, 1)),
                (round(pt[0] + nx * 1100.0, 1), round(pt[1] + ny * 1100.0, 1)),
            ]
            out.append(
                TimePhaseLine(
                    tpl_id=f"TPL_{aa_id}_{vehicle_id}_H{int(tm):02d}",
                    label=f"TPL {veh_short} H+{int(tm)}m",
                    aa_id=aa_id,
                    faction=aa["faction"],
                    vehicle_id=vehicle_id,
                    vehicle_short=veh_short,
                    minutes_from_h0=tm,
                    dist_km_from_start=round(dist_km, 2),
                    xy=pt,
                    mgrs=utm11n_to_mgrs(pt[0], pt[1], digits=6),
                    pts_xy=bar,
                    corridor_mc_id=seg["mc_id"],
                    status="ADVANCING",
                    effective_speed_kmh=round(seg["eff_spd"], 1),
                    defile_compression_min=round(seg["comp_min"], 1),
                )
            )
            target_idx += 1
        t_clock = t_end

    return out


def _unit_inside_box(u: PlacedOrbatUnit, bx: tuple[float, float, float, float], pad_m: float = 1200.0) -> bool:
    return (bx[0] - pad_m) <= u.x <= (bx[2] + pad_m) and (bx[1] - pad_m) <= u.y <= (bx[3] + pad_m)


def _polyline_crosses_box(pts: Sequence[tuple[float, float]], bx: tuple[float, float, float, float], pad_m: float = 900.0) -> bool:
    x0, y0, x1, y1 = bx[0] - pad_m, bx[1] - pad_m, bx[2] + pad_m, bx[3] + pad_m
    return any(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 for p in pts)


def _select_active_nais(
    db: IPBFoundationDB,
    ecoa1: UnifiedSITTEMP,
    ecoa2: UnifiedSITTEMP,
    tpls: Sequence[TimePhaseLine],
) -> list[ActiveNAI]:
    bounds = ecoa1.bounds
    xmin, ymin, xmax, ymax = bounds
    all_nais = db.get_quadrant_nais(bounds=(xmin + 800, ymin + 800, xmax - 800, ymax - 800))

    e1_by_id = {u.unit_id: u for u in ecoa1.units}
    e2_by_id = {u.unit_id: u for u in ecoa2.units}
    e1_me = next((a for a in ecoa1.reconstructed_aas if a.aa_id == ecoa1.main_effort_aa_id), ecoa1.reconstructed_aas[0])
    e2_me = next((a for a in ecoa2.reconstructed_aas if a.aa_id == ecoa2.main_effort_aa_id), ecoa2.reconstructed_aas[0])
    same_aa = ecoa1.main_effort_aa_id == ecoa2.main_effort_aa_id

    scored_candidates: list[dict[str, Any]] = []
    for q in all_nais:
        bx = (float(q["xmin"]), float(q["ymin"]), float(q["xmax"]), float(q["ymax"]))
        cx, cy = float(q["cx"]), float(q["cy"])
        u1_hits = [u for u in ecoa1.units if _unit_inside_box(u, bx, pad_m=1250.0)]
        u2_hits = [u for u in ecoa2.units if _unit_inside_box(u, bx, pad_m=1250.0)]
        u1_ids = {u.unit_id for u in u1_hits}
        u2_ids = {u.unit_id for u in u2_hits}

        only1 = u1_ids - u2_ids
        only2 = u2_ids - u1_ids
        both = u1_ids & u2_ids
        # Positional shift inside same box also counts as discriminator (tighter when comparing same AA)
        shift_thresh_m = 350.0 if same_aa else 950.0
        shifted_both = [
            uid for uid in both
            if math.hypot(e1_by_id[uid].x - e2_by_id[uid].x, e1_by_id[uid].y - e2_by_id[uid].y) >= shift_thresh_m
        ]

        aa1_hit = _polyline_crosses_box(e1_me.waypoints_xy, bx, pad_m=1000.0) and (
            same_aa or not _polyline_crosses_box(e2_me.waypoints_xy, bx, pad_m=1000.0)
        )
        aa2_hit = _polyline_crosses_box(e2_me.waypoints_xy, bx, pad_m=1000.0) and (
            same_aa or not _polyline_crosses_box(e1_me.waypoints_xy, bx, pad_m=1000.0)
        )

        # Classify discrimination role
        if (only1 and not only2) or (not same_aa and aa1_hit and not aa2_hit and len(only1) >= len(only2)):
            dtype = "CONFIRM_ECOA1"
        elif (only2 and not only1) or (not same_aa and aa2_hit and not aa1_hit and len(only2) >= len(only1)):
            dtype = "CONFIRM_ECOA2"
        elif len(only1) > len(only2) + 1 or (aa1_hit and not aa2_hit):
            dtype = "CONFIRM_ECOA1"
        elif len(only2) > len(only1) + 1 or (aa2_hit and not aa1_hit):
            dtype = "CONFIRM_ECOA2"
        elif only1 or only2 or shifted_both:
            dtype = "DAY1_VS_ADAPTED" if same_aa else ("CONFIRM_ECOA1" if len(only1) >= len(only2) else "CONFIRM_ECOA2")
        elif both or q["nearest_kt_id"]:
            dtype = "SHARED_DECISIVE"
        else:
            continue

        hvt_max = max([u.hvt_score for u in (u1_hits + u2_hits)], default=55.0)
        disc_bonus = 24.0 * (len(only1) + len(only2)) + 12.0 * len(shifted_both)
        if not same_aa and (aa1_hit ^ aa2_hit):
            disc_bonus += 22.0
        kt_bonus = 10.0 if q["nearest_kt_id"] else 0.0
        score = round(disc_bonus + 0.45 * hvt_max + kt_bonus + 4.0 * len(both), 1)

        # Nearest TPL window & asset recommendation
        near_tpl = min(tpls, key=lambda t: math.hypot(t.xy[0] - cx, t.xy[1] - cy), default=None)
        if near_tpl and math.hypot(near_tpl.xy[0] - cx, near_tpl.xy[1] - cy) <= 4500.0:
            t_m = int(round(near_tpl.minutes_from_h0))
            col_win = f"H+{max(0, t_m-10):02d}m to H+{t_m+15:02d}m"
        else:
            col_win = q["ltiov"] or "H-02:00 to H+00:30"

        all_u = u1_hits + u2_hits
        if any(u.branch_type == "EW_IW" for u in all_u):
            asset = "TLS EW/DF + sUAS"
        elif any(u.branch_type == "ADA" for u in all_u):
            asset = "EAB ELINT / SEAD Cue"
        elif any(u.branch_type in ("ARTILLERY", "MRL") for u in all_u):
            asset = "AN/TPQ-53 + Ghost-X"
        elif any(u.branch_type == "ARMOR" for u in all_u):
            asset = "EAB GMTI / MFRC"
        else:
            asset = "MFRC / sUAS Ghost-X"

        e1_lbls = [u.short_label for u in u1_hits]
        e2_lbls = [u.short_label for u in u2_hits]
        ind1 = (", ".join(e1_lbls[:2]) + (f" (+{len(e1_lbls)-2})" if len(e1_lbls) > 2 else "")) if e1_lbls else (
            f"AA ingress ({ecoa1.main_effort_aa_id.replace('AA_','')})" if aa1_hit else "Null / Screen only"
        )
        ind2 = (", ".join(e2_lbls[:2]) + (f" (+{len(e2_lbls)-2})" if len(e2_lbls) > 2 else "")) if e2_lbls else (
            f"AA ingress ({ecoa2.main_effort_aa_id.replace('AA_','')})" if aa2_hit else "Null / Unoccupied"
        )

        scored_candidates.append(
            {
                "nai": ActiveNAI(
                    nai_id=int(q["nai_id"]),
                    nai_code=q["nai_code"],
                    name=q["name"],
                    quadrant=q["quadrant"],
                    bounds_xy=bx,
                    cx=cx,
                    cy=cy,
                    mgrs=q["mgrs_ctr"] or utm11n_to_mgrs(cx, cy, digits=6),
                    ecoa1_units=e1_lbls,
                    ecoa2_units=e2_lbls,
                    ecoa1_indicator=ind1,
                    ecoa2_indicator=ind2,
                    discrimination_type=dtype,
                    priority_score=score,
                    pir_ref=q["pir_ref"] or "PIR 1",
                    collection_window=col_win,
                    recommended_asset=asset,
                ),
                "has_diff": (len(only1) > 0 or len(only2) > 0 or len(shifted_both) > 0),
                "only1_cnt": len(only1),
                "only2_cnt": len(only2),
            }
        )

    scored_candidates.sort(key=lambda c: -c["nai"].priority_score)

    selected: list[ActiveNAI] = []
    sel_ids: set[int] = set()

    def _can_pick(cand: ActiveNAI, min_sep_m: float = 2200.0) -> bool:
        if cand.nai_id in sel_ids:
            return False
        return all(math.hypot(cand.cx - s.cx, cand.cy - s.cy) >= min_sep_m for s in selected)

    # Guarantee >=2 CONFIRM_ECOA1 and >=2 CONFIRM_ECOA2 discriminators first
    for target_dt in ("CONFIRM_ECOA1", "CONFIRM_ECOA2"):
        cnt = 0
        for rec in scored_candidates:
            if rec["nai"].discrimination_type == target_dt and _can_pick(rec["nai"], 1800.0):
                selected.append(rec["nai"])
                sel_ids.add(rec["nai"].nai_id)
                cnt += 1
                if cnt >= 3:
                    break
        # Fallback: reclassify neutral/delta discriminator without stealing opposite native ECOA hits
        if cnt < 2:
            opposite_dt = "CONFIRM_ECOA2" if target_dt == "CONFIRM_ECOA1" else "CONFIRM_ECOA1"
            for rec in scored_candidates:
                if rec["nai"].nai_id in sel_ids or rec["nai"].discrimination_type == opposite_dt:
                    continue
                if (rec["has_diff"] or same_aa) and _can_pick(rec["nai"], 1600.0):
                    n0 = rec["nai"]
                    retagged = ActiveNAI(**{**asdict(n0), "discrimination_type": target_dt})
                    selected.append(retagged)
                    sel_ids.add(n0.nai_id)
                    cnt += 1
                    if cnt >= 2:
                        break

    # Fill remaining high-value slots up to 10 total active NAIs
    for rec in scored_candidates:
        if len(selected) >= 10:
            break
        if _can_pick(rec["nai"], 2100.0):
            selected.append(rec["nai"])
            sel_ids.add(rec["nai"].nai_id)

    selected.sort(key=lambda n: -n.priority_score)
    return selected


def solve_eventtemp(
    db: IPBFoundationDB,
    ecoa1: UnifiedSITTEMP,
    ecoa2: UnifiedSITTEMP,
    event_id: str,
    extra_tpl_axes: Sequence[tuple[str, str]] | None = None,
) -> CompiledEventTemp:
    """Synthesize IPB Step-4b Event Template (NAIs, TPLs, TAIs, HPTL, DSM) from two UnifiedSITTEMPs."""
    t0 = time.perf_counter()

    # 1. Build math-driven Time-Phase Lines across Blue ISV, Blue/Red APC & Red Armor axes
    tpl_axes: list[tuple[str, str]] = [
        (ecoa1.main_effort_aa_id, "M1301_ISV"),
        (ecoa1.main_effort_aa_id, "BTR_80A"),
    ]
    if ecoa2.main_effort_aa_id != ecoa1.main_effort_aa_id:
        tpl_axes.append((ecoa2.main_effort_aa_id, "M1301_ISV"))
        tpl_axes.append((ecoa2.main_effort_aa_id, "BTR_80A"))
    if extra_tpl_axes:
        for ax in extra_tpl_axes:
            if ax not in tpl_axes:
                tpl_axes.append(ax)

    all_tpls: list[TimePhaseLine] = []
    for aa_id, vid in tpl_axes:
        all_tpls.extend(_compute_aa_tpls(db, aa_id, vid))

    # 2. Identify Discriminating Active Quadrant NAIs
    active_nais = _select_active_nais(db, ecoa1, ecoa2, all_tpls)

    def _nearest_nais(xy: tuple[float, float], k: int = 2) -> list[str]:
        ranked = sorted(active_nais, key=lambda n: math.hypot(n.cx - xy[0], n.cy - xy[1]))
        return [n.nai_code for n in ranked[:k]] if ranked else []

    # 3. Place Targeted Areas of Interest (TAIs) linked to Active NAIs & Fires Battle Drills
    tais: list[TargetedAreaOfInterest] = []
    e1_ea = ecoa1.ea_center_xy
    tais.append(
        TargetedAreaOfInterest(
            tai_id="TAI_1",
            label="TAI 1 (EA / Primary Choke)",
            xy=e1_ea,
            mgrs=utm11n_to_mgrs(e1_ea[0], e1_ea[1], digits=8),
            radius_m=1500.0,
            linked_nai_codes=_nearest_nais(e1_ea, 2),
            linked_dp="DP 1",
            target_units=[u.short_label for u in ecoa1.units if u.doctrinal_slot in ("MDF_1ST_ECH", "ENGR_OBSTACLE", "GUARD")][:3],
            engagement_effect="DESTROY",
            fires_asset="2-146 FA 155mm HE-VT / FASCAM",
            trigger_window="H+15m to H+45m",
        )
    )
    e2_ea = ecoa2.ea_center_xy
    if math.hypot(e2_ea[0] - e1_ea[0], e2_ea[1] - e1_ea[1]) >= 2200.0:
        tais.append(
            TargetedAreaOfInterest(
                tai_id="TAI_2",
                label="TAI 2 (Divergent AA Choke)",
                xy=e2_ea,
                mgrs=utm11n_to_mgrs(e2_ea[0], e2_ea[1], digits=8),
                radius_m=1450.0,
                linked_nai_codes=_nearest_nais(e2_ea, 2),
                linked_dp="DP 2",
                target_units=[u.short_label for u in ecoa2.units if u.doctrinal_slot in ("MDF_1ST_ECH", "GUARD", "FIXING_TK")][:3],
                engagement_effect="DISRUPT",
                fires_asset="M1301 Javelin SBF + BN 120mm",
                trigger_window="H+20m to H+55m",
            )
        )
    car_u = next((u for u in ecoa1.units + ecoa2.units if u.doctrinal_slot in ("CAR", "EXPLOIT_TK", "MBZ_ATR")), None)
    if car_u:
        c_xy = (car_u.x, car_u.y)
        tais.append(
            TargetedAreaOfInterest(
                tai_id="TAI_3",
                label="TAI 3 (CAR / Armor Reserve)",
                xy=c_xy,
                mgrs=utm11n_to_mgrs(c_xy[0], c_xy[1], digits=8),
                radius_m=1600.0,
                linked_nai_codes=_nearest_nais(c_xy, 2),
                linked_dp="DP 3",
                target_units=[car_u.short_label],
                engagement_effect="INTERDICT",
                fires_asset="DIVARTY HIMARS + 155mm FASCAM",
                trigger_window="H+45m to H+75m",
            )
        )
    fires_u = next((u for u in sorted(ecoa1.units, key=lambda x: -x.hvt_score) if u.branch_type in ("ARTILLERY", "EW_IW", "ADA")), None)
    if fires_u:
        f_xy = (fires_u.x, fires_u.y)
        tais.append(
            TargetedAreaOfInterest(
                tai_id="TAI_4",
                label=f"TAI 4 ({fires_u.short_label} HPT)",
                xy=f_xy,
                mgrs=utm11n_to_mgrs(f_xy[0], f_xy[1], digits=8),
                radius_m=1400.0,
                linked_nai_codes=_nearest_nais(f_xy, 2),
                linked_dp="DP 4",
                target_units=[fires_u.short_label],
                engagement_effect="NEUTRALIZE",
                fires_asset="AN/TPQ-53 Counterfire + SEAD",
                trigger_window="H-01:00 to H+01:30",
            )
        )

    # 4. Build ORBAT-grounded High-Payoff Target List (HPTL Top 7)
    e1_map = {u.unit_id: u for u in ecoa1.units}
    e2_map = {u.unit_id: u for u in ecoa2.units}
    hptl_cands: list[tuple[float, PlacedOrbatUnit]] = []
    seen_hpt: set[str] = set()
    for u in sorted(ecoa1.units + ecoa2.units, key=lambda x: -x.hvt_score):
        if u.unit_id in seen_hpt:
            continue
        # Only ground real DB 2b units (strip synthetic TOC suffix when querying DB)
        real_id = u.unit_id[:-4] if u.unit_id.endswith("_TOC") else u.unit_id
        try:
            db.get_orbat_unit(real_id)
        except KeyError:
            continue
        seen_hpt.add(u.unit_id)
        payoff = round(u.hvt_score * (1.06 if (u.unit_id in e1_map and u.unit_id in e2_map) else 0.96), 1)
        hptl_cands.append((payoff, u))

    hptl_cands.sort(key=lambda x: -x[0])
    hptl: list[HptlEntry] = []
    for rank_i, (payoff, u) in enumerate(hptl_cands[:7], 1):
        u1 = e1_map.get(u.unit_id)
        u2 = e2_map.get(u.unit_id)
        if u.hvt_score >= 82.0:
            guid, sys_p, fbd = "DESTROY", "DIVARTY HIMARS / 155mm Excalibur", "FBD-02"
        elif u.hvt_score >= 73.0:
            guid, sys_p, fbd = "NEUTRALIZE", "2-146 FA (155mm) + JAAT", "FBD-07"
        else:
            guid, sys_p, fbd = "SUPPRESS", "155mm HE-VT + BN 120mm Mortar", "FBD-03"
        hptl.append(
            HptlEntry(
                rank=rank_i,
                unit_id=u.unit_id[:-4] if u.unit_id.endswith("_TOC") else u.unit_id,
                short_label=u.short_label,
                echelon=u.echelon_id,
                equipment_summary=u.equipment_summary,
                qty_current=u.qty_current,
                qty_authorized=u.qty_authorized,
                bda_pct=u.bda_pct,
                hvt_score=u.hvt_score,
                payoff_score=payoff,
                ecoa1_mgrs=utm11n_to_mgrs(u1.x, u1.y, digits=6) if u1 else "N/A",
                ecoa2_mgrs=utm11n_to_mgrs(u2.x, u2.y, digits=6) if u2 else "N/A",
                tss_window="H-01:00 to H+01:00" if u.branch_type in ("RECON", "EW_IW") else "H+15m to H+60m",
                attack_guidance=guid,
                preferred_system=sys_p,
                fires_battle_drill=fbd,
            )
        )

    # 5. Synthesize Decision Support Matrix (DSM) tying NAIs -> Indicators -> TPL Window -> TAIs
    n_e1 = [n.nai_code for n in active_nais if n.discrimination_type == "CONFIRM_ECOA1"][:2]
    n_e2 = [n.nai_code for n in active_nais if n.discrimination_type == "CONFIRM_ECOA2"][:2]
    n_sh = [n.nai_code for n in active_nais if n.discrimination_type in ("SHARED_DECISIVE", "DAY1_VS_ADAPTED")][:2]
    tai1_id = tais[0].tai_id if tais else "TAI_1"
    tai2_id = tais[1].tai_id if len(tais) > 1 else tai1_id
    tai3_id = tais[2].tai_id if len(tais) > 2 else tai1_id
    tai4_id = tais[-1].tai_id if tais else tai1_id

    dsm: list[DsmEntry] = [
        DsmEntry(
            dp_id="DP 1",
            enemy_decision=f"Confirm OPFOR weight of effort: {ecoa1.ecoa_id} vs {ecoa2.ecoa_id}",
            associated_nais=(n_e1 + n_e2)[:3] or [n.nai_code for n in active_nais[:2]],
            trigger_window="H-01:30 to H+15m",
            indicators_ecoa1=f"Forward recon/obstacles massed along {ecoa1.main_effort_aa_id.replace('AA_','')}",
            indicators_ecoa2=f"Shift to {ecoa2.main_effort_aa_id.replace('AA_','')} ({ecoa2.anchor_kt_id})",
            friendly_action="Commit MFRC screen & weight Main Effort ISV BN onto exposed flank AA",
            linked_tai=tai1_id,
            pir_ref="PIR 1, PIR 2",
        ),
        DsmEntry(
            dp_id="DP 2",
            enemy_decision="Determine whether OPFOR has adapted to 81st MBCT ISV >18 deg flank saddles",
            associated_nais=(n_e2 + n_sh)[:3] or [n.nai_code for n in active_nais[:2]],
            trigger_window="H+15m to H+45m",
            indicators_ecoa1="CSOPs/BTRs clustered <=1.2km off MSR valley floors; saddles open",
            indicators_ecoa2="Kornet/UMZ teams pushed into asymmetric wadis & high saddles",
            friendly_action="If unadapted -> execute VOD/John Wayne bypass; if adapted -> 155mm suppression",
            linked_tai=tai2_id,
            pir_ref="PIR 2, PIR 5",
        ),
        DsmEntry(
            dp_id="DP 3",
            enemy_decision="Commit Armor Counterattack Reserve (CAR) or Exploitation BTG",
            associated_nais=tais[2].linked_nai_codes if len(tais) > 2 else [n.nai_code for n in active_nais[:2]],
            trigger_window="H+45m to H+75m",
            indicators_ecoa1="T-90A/M columns depart Support Zone >15km/h toward EA",
            indicators_ecoa2="Reserve stages laterally behind PL Handover for blocking maneuver",
            friendly_action="Emplace 155mm FASCAM across CAR outlet + cue Javelin SBF ambush",
            linked_tai=tai3_id,
            pir_ref="PIR 3, DP 3",
        ),
        DsmEntry(
            dp_id="DP 4",
            enemy_decision="Unmask 152mm RFC Artillery, SA-15/22 IADS & Zhitel EW emitters",
            associated_nais=tais[-1].linked_nai_codes if tais else [n.nai_code for n in active_nais[:2]],
            trigger_window="H+00m to H+60m",
            indicators_ecoa1="AN/TPQ-53 radar acquisition + TLS DF bearings in Support Zone",
            indicators_ecoa2="90s shoot-and-scoot between masked reverse-slope wadis",
            friendly_action="Execute immediate FBD-02 SEAD & Counterfire before sUAS wave launches",
            linked_tai=tai4_id,
            pir_ref="PIR 4, HPT 1",
        ),
    ]

    # 6. Evaluate 6 HARD Step-4b QA Gates
    qa_gates: list[EventQAGate] = []
    c1 = sum(1 for n in active_nais if n.discrimination_type == "CONFIRM_ECOA1")
    c2 = sum(1 for n in active_nais if n.discrimination_type == "CONFIRM_ECOA2")
    qa_gates.append(
        EventQAGate(
            "NAI_DISCRIMINATION_COVERAGE",
            c1 >= 2 and c2 >= 2,
            "HARD",
            f"E1={c1}, E2={c2}, Total={len(active_nais)}",
            "Balanced ECOA1/ECOA2 Quadrant NAIs" if (c1 >= 2 and c2 >= 2) else "Insufficient ECOA discrimination NAIs",
        )
    )

    # TPL monotonicity
    mono_bad = []
    grouped_tpls: dict[tuple[str, str], list[TimePhaseLine]] = {}
    for t in all_tpls:
        grouped_tpls.setdefault((t.aa_id, t.vehicle_id), []).append(t)
    for k, grp in grouped_tpls.items():
        adv = [g for g in grp if g.status == "ADVANCING"]
        for a, b in zip(adv[:-1], adv[1:]):
            if b.dist_km_from_start <= a.dist_km_from_start or b.minutes_from_h0 <= a.minutes_from_h0:
                mono_bad.append(f"{k[0]}/{k[1]}")
    qa_gates.append(
        EventQAGate(
            "TPL_MONOTONICITY",
            len(mono_bad) == 0 and len(all_tpls) >= 4,
            "HARD",
            f"tpls={len(all_tpls)} axes={len(grouped_tpls)}",
            "All TPL distances strictly increase with time" if not mono_bad else f"Non-monotonic: {mono_bad}",
        )
    )

    # TPL ISV Asymmetry verified if AA_BLUE_MBCT_VOD_NTURN evaluated
    vod_isv = [t for t in all_tpls if t.aa_id == "AA_BLUE_MBCT_VOD_NTURN" and t.vehicle_id == "M1301_ISV" and t.status == "ADVANCING"]
    vod_apc_nogo = [t for t in all_tpls if t.aa_id == "AA_BLUE_MBCT_VOD_NTURN" and t.vehicle_id == "BTR_80A" and t.status == "BLOCKED_NO_GO"]
    asym_ok = True if "AA_BLUE_MBCT_VOD_NTURN" not in {k[0] for k in grouped_tpls} else (len(vod_isv) >= 2 and len(vod_apc_nogo) >= 1)
    qa_gates.append(
        EventQAGate(
            "TPL_ISV_ASYMMETRY_VERIFIED",
            asym_ok,
            "HARD",
            f"VOD_ISV={len(vod_isv)}, APC_NOGO={len(vod_apc_nogo)}" if "AA_BLUE_MBCT_VOD_NTURN" in {k[0] for k in grouped_tpls} else "N/A (no VOD axis)",
            "ISV bypasses while BTR-80A halts at JW Pass" if asym_ok else "Failed to flag ISV vs APC VOD split",
        )
    )

    active_codes = {n.nai_code for n in active_nais}
    tai_bad = [t.tai_id for t in tais if not t.linked_nai_codes or not all(nc in active_codes for nc in t.linked_nai_codes)]
    qa_gates.append(
        EventQAGate(
            "TAI_NAI_LINKAGE",
            len(tais) >= 3 and len(tai_bad) == 0,
            "HARD",
            f"tais={len(tais)}",
            "Every TAI cleanly linked to active Quadrant NAIs" if not tai_bad else f"Unlinked TAIs: {tai_bad}",
        )
    )

    payoffs = [h.payoff_score for h in hptl]
    hptl_ok = len(hptl) >= 5 and payoffs == sorted(payoffs, reverse=True) and all(h.qty_authorized >= h.qty_current for h in hptl)
    qa_gates.append(
        EventQAGate(
            "HPTL_ORBAT_GROUNDED",
            hptl_ok,
            "HARD",
            f"hptl={len(hptl)}",
            "Sorted ORBAT-backed HPTL with real slants" if hptl_ok else "HPTL ordering or ORBAT mismatch",
        )
    )

    dsm_ok = len(dsm) >= 3 and all(bool(d.associated_nais and d.linked_tai and d.friendly_action) for d in dsm)
    qa_gates.append(
        EventQAGate(
            "DSM_COMPLETENESS",
            dsm_ok,
            "HARD",
            f"dps={len(dsm)}",
            "Complete NAI->TPL->TAI->Action Decision Matrix" if dsm_ok else "Incomplete DSM row",
        )
    )

    all_hard = all(g.passed for g in qa_gates)
    solve_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    return CompiledEventTemp(
        event_id=event_id,
        ecoa1_id=ecoa1.ecoa_id,
        ecoa2_id=ecoa2.ecoa_id,
        sector_id=ecoa1.sector_id,
        bounds=ecoa1.bounds,
        ecoa1_main_aa_id=ecoa1.main_effort_aa_id,
        ecoa2_main_aa_id=ecoa2.main_effort_aa_id,
        tpl_axes_evaluated=tpl_axes,
        active_nais=active_nais,
        time_phase_lines=all_tpls,
        tais=tais,
        hptl=hptl,
        dsm=dsm,
        qa_gates=qa_gates,
        all_hard_gates_passed=all_hard,
        solve_ms=solve_ms,
    )
