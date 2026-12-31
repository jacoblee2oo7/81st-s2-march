"""Blue 81st MBCT (ISV) vs OPFOR Wargame: RCP Correlation, ISV DML Exposure & Dijkstra Bypass Audit."""

from __future__ import annotations

import math
import time
from dataclasses import asdict, dataclass
from typing import Any, Sequence

import numpy as np
from matplotlib.path import Path as MplPath
from rasterio.features import rasterize
from rasterio.transform import Affine
from scipy.ndimage import uniform_filter
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.unified_sittemp_solver import (
    UnifiedSITTEMP,
    _sample_polyline_s_n,
)
from ipb_compiler.layer4b_eventtemp.eventtemp_solver import utm11n_to_mgrs
from ipb_compiler.tactics_engine.cmbs_physics import (
    build_cmbs_wargame_audit,
    compute_rea_reaction_parameters,
)
from ipb_compiler.tactics_engine.mobility_grid import MobilityClass, _SLOPE_P90_LIMITS_DEG

# Transparent WCP scoring weights per system (value, WfF pillar)
_WCP_WEIGHTS: dict[str, tuple[float, str]] = {
    # Blue 81st MBCT
    "M1301_ISV": (1.2, "MANEUVER_DF"),
    "MBCT_DISMOUNT_INF": (2.2, "MANEUVER_DF"),
    "ATGM_JAVELIN": (5.5, "ANTI_ARMOR"),
    "ATGM_TOW": (4.5, "ANTI_ARMOR"),
    "HOW_M777A2": (6.5, "INDIRECT_FIRES"),
    "MTR_M120": (2.8, "INDIRECT_FIRES"),
    "BLUE_UAS_GHOSTX": (4.0, "ISR_UAS"),
    # OPFOR
    "T_90M": (8.5, "MANEUVER_DF"),
    "T_90A": (7.5, "MANEUVER_DF"),
    "T_72B3": (6.5, "MANEUVER_DF"),
    "BMP_3M": (5.2, "MANEUVER_DF"),
    "BMP_2": (3.6, "MANEUVER_DF"),
    "BTR_80A": (3.0, "MANEUVER_DF"),
    "BTR_82": (3.2, "MANEUVER_DF"),
    "ATGM_KORNET": (6.0, "ANTI_ARMOR"),
    "BRDM_2": (2.0, "ANTI_ARMOR"),
    "SPH_2S19M1": (7.0, "INDIRECT_FIRES"),
    "HOW_2A65": (4.5, "INDIRECT_FIRES"),
    "MRL_9A51": (6.2, "INDIRECT_FIRES"),
    "MRL_BM21": (5.5, "INDIRECT_FIRES"),
    "MTR_2B11": (2.5, "INDIRECT_FIRES"),
    "MTR_2B16": (2.6, "INDIRECT_FIRES"),
    "BRM_3K": (4.2, "ISR_UAS"),
    "UAS_ORLAN10": (4.0, "ISR_UAS"),
    "UAS_ZALA": (3.2, "ISR_UAS"),
    "CBR_ZOOPARK1": (7.5, "ISR_UAS"),
    "ADA_PANTSIR_S1": (7.5, "ADA_EW_SHIELD"),
    "ADA_TOR_SA15": (7.0, "ADA_EW_SHIELD"),
    "ADA_BUK_SA17": (8.0, "ADA_EW_SHIELD"),
    "ADA_2S6M": (5.5, "ADA_EW_SHIELD"),
    "ADA_IGLA_SA18": (2.2, "ADA_EW_SHIELD"),
    "EW_ZHITEL": (7.0, "ADA_EW_SHIELD"),
    "EW_LEER3": (5.5, "ADA_EW_SHIELD"),
    "EW_BORISOGLEBSK2": (6.5, "ADA_EW_SHIELD"),
    "ENG_UMZ": (4.0, "ADA_EW_SHIELD"),
    "ENG_IMR3M": (3.5, "ADA_EW_SHIELD"),
}


@dataclass(frozen=True)
class PillarForceRatio:
    pillar: str
    blue_wcp: float
    red_wcp: float
    ratio: float
    advantage: str


@dataclass(frozen=True)
class CounterfireDuel:
    blue_system: str
    blue_range_km: float
    blue_dwell_s: float
    red_system: str
    red_range_km: float
    red_dwell_s: float
    range_delta_km: float
    dwell_delta_s: float
    verdict: str


@dataclass(frozen=True)
class RcpCorrelationResult:
    blue_unit_id: str
    blue_designation: str
    red_unit_id: str
    red_designation: str
    blue_total_wcp: float
    red_total_wcp: float
    overall_force_ratio: float
    doctrinal_assessment: str
    pillars: list[PillarForceRatio]
    counterfire: CounterfireDuel


@dataclass(frozen=True)
class IsvExposureResult:
    aa_id: str
    aa_length_km: float
    frontal_df_exposure_pct: float
    frontal_ada_exposure_pct: float
    first_df_exposure_s_km: float | None
    first_df_exposure_xy: tuple[float, float] | None
    optimal_dml_xy: tuple[float, float]
    optimal_dml_mgrs: str
    dml_df_fan_count: int
    dml_to_ea_km: float
    risk_level: str


@dataclass(frozen=True)
class BnShapingSliceResult:
    slice_label: str
    blue_unit_id: str
    blue_designation: str
    red_unit_ids: list[str]
    red_designation: str
    blue_total_wcp: float
    red_total_wcp: float
    force_ratio: float
    doctrinal_assessment: str
    pillars: list[PillarForceRatio]
    organic_bn_only_red_unit_id: str
    organic_bn_only_red_wcp: float
    organic_bn_only_ratio: float
    tactical_summary: str


@dataclass(frozen=True)
class BypassAuditResult:
    start_xy: tuple[float, float]
    objective_xy: tuple[float, float]
    bypass_path_xy: list[tuple[float, float]]
    mounted_segments_xy: list[tuple[float, float]]
    dismount_segments_xy: list[tuple[float, float]]
    bypass_length_km: float
    bypass_transit_min: float
    bypass_df_exposure_pct: float
    max_slope_traversed_deg: float
    uses_asymmetric_ridge: bool
    verdict: str  # CLEAN_BYPASS_FOUND | CONTESTED_FLANK | SEALED_BY_DEFENSE
    bypass_flank_direction: str = "SOUTH_FLANK"  # SOUTH_FLANK | NORTH_FLANK | CENTER_DIRECT
    max_corridor_deviation_km: float = 0.0
    corridor_aligned: bool = True
    detour_ratio: float = 1.0
    objective_keyhole_mgrs: str = ""
    objective_keyhole_label: str = ""
    intercept_verdict: str = "TEMPO_WIN_IMPASSABLE_TERRAIN"
    tempo_margin_min: float = 99.0
    red_impassable_at_objective: bool = True


@dataclass(frozen=True)
class WargameQAGate:
    gate_id: str
    passed: bool
    severity: str
    metric: str
    detail: str


@dataclass(frozen=True)
class WargameReport:
    wargame_id: str
    sittemp_run_id: str
    ecoa_id: str
    adaptation_phase: str
    rcp: RcpCorrelationResult
    isv_exposure: IsvExposureResult
    bypass_audit: BypassAuditResult
    qa_gates: list[WargameQAGate]
    all_hard_gates_passed: bool
    solve_ms: float
    bn_shaping_slice: BnShapingSliceResult | None = None
    cmbs_audit: dict[str, Any] | None = None
    tempo_intercept_audit: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compute_rcp_correlation(
    db: IPBFoundationDB,
    blue_unit_id: str,
    red_unit_id: str,
    bda_state: dict[str, Any] | None = None,
) -> RcpCorrelationResult:
    blue_u = db.get_orbat_unit(blue_unit_id)
    red_u = db.get_orbat_unit(red_unit_id)
    blue_eq = db.get_orbat_equipment_rollup(blue_unit_id)
    red_eq = db.get_orbat_equipment_rollup(red_unit_id)
    unit_veh_ov = (bda_state or {}).get("unit_vehicle_current", {})

    pillar_order = ["MANEUVER_DF", "ANTI_ARMOR", "INDIRECT_FIRES", "ISR_UAS", "ADA_EW_SHIELD"]
    b_p = {p: 0.0 for p in pillar_order}
    r_p = {p: 0.0 for p in pillar_order}

    for row in blue_eq:
        w, pil = _WCP_WEIGHTS.get(row["vehicle_id"], (1.5, "MANEUVER_DF"))
        qty = float(unit_veh_ov.get((blue_unit_id, row["vehicle_id"]), row["qty_current"]))
        b_p[pil] += w * max(0.0, qty)
    for row in red_eq:
        w, pil = _WCP_WEIGHTS.get(row["vehicle_id"], (1.5, "MANEUVER_DF"))
        qty = float(unit_veh_ov.get((red_unit_id, row["vehicle_id"]), row["qty_current"]))
        r_p[pil] += w * max(0.0, qty)

    b_tot = round(sum(b_p.values()), 1)
    r_tot = round(sum(r_p.values()), 1)
    ratio = round(b_tot / max(1.0, r_tot), 2)
    if ratio >= 3.0:
        assess = "FAVORABLE_ATTACK (>=3:1)"
    elif ratio >= 1.5:
        assess = "MARGINAL_NEEDS_BYPASS (1.5-3:1)"
    else:
        assess = "UNFAVORABLE_FRONTAL (<1.5:1 — BYPASS MANDATORY)"

    pillars: list[PillarForceRatio] = []
    for p in pillar_order:
        bv, rv = round(b_p[p], 1), round(r_p[p], 1)
        pr = round(bv / max(1.0, rv), 2) if (bv > 0 or rv > 0) else 1.0
        adv = "BLUE_EDGE" if pr >= 1.25 else ("PARITY" if pr >= 0.8 else "OPFOR_EDGE")
        pillars.append(PillarForceRatio(p, bv, rv, pr, adv))

    # Counterfire Dwell Duel (DB 2 vehicles)
    b_arty_v = db.get_vehicle("HOW_M777A2")
    red_tube = next(
        (row for row in red_eq if row["vehicle_id"] in ("SPH_2S19M1", "HOW_2A65")),
        None,
    )
    red_vid = red_tube["vehicle_id"] if red_tube else "SPH_2S19M1"
    r_arty_v = db.get_vehicle(red_vid)
    b_rng = float(b_arty_v["if_max_range_m"] or 30000.0) / 1000.0
    r_rng = float(r_arty_v["if_max_range_m"] or 24700.0) / 1000.0
    b_dw = float(b_arty_v["dwell_limber_s"] or 180.0)
    r_dw = float(r_arty_v["dwell_limber_s"] or 90.0)
    rng_d = round(b_rng - r_rng, 1)
    dw_d = round(r_dw - b_dw, 1)  # Positive = Red is slower to scoot (Blue advantage!)
    if dw_d >= 0.0 and rng_d >= 0.0:
        cf_verdict = "BLUE_DECISIVE_OVERMATCH_VS_TOWED"
    elif rng_d > 0.0 and dw_d < 0.0:
        cf_verdict = "BLUE_RANGE_EDGE_RED_MOBILITY_EDGE"
    else:
        cf_verdict = "CONTESTED_COUNTERFIRE"

    cf = CounterfireDuel(
        blue_system=b_arty_v["short_name"],
        blue_range_km=b_rng,
        blue_dwell_s=b_dw,
        red_system=r_arty_v["short_name"],
        red_range_km=r_rng,
        red_dwell_s=r_dw,
        range_delta_km=rng_d,
        dwell_delta_s=dw_d,
        verdict=cf_verdict,
    )

    return RcpCorrelationResult(
        blue_unit_id=blue_unit_id,
        blue_designation=blue_u["designation"],
        red_unit_id=red_unit_id,
        red_designation=red_u["designation"],
        blue_total_wcp=b_tot,
        red_total_wcp=r_tot,
        overall_force_ratio=ratio,
        doctrinal_assessment=assess,
        pillars=pillars,
        counterfire=cf,
    )


def compute_bn_shaping_slice(
    db: IPBFoundationDB,
    blue_unit_id: str,
    red_unit_ids: Sequence[str],
    slice_label: str = "BN_SHAPING_SLICE",
    red_designation_override: str | None = None,
    tactical_summary: str = "",
    bda_state: dict[str, Any] | None = None,
) -> BnShapingSliceResult:
    """Compute nested BN-on-BN (or BN-vs-OPFOR Task Force) combat power parity from DB ORBAT rollups."""
    blue_u = db.get_orbat_unit(blue_unit_id)
    blue_eq = db.get_orbat_equipment_rollup(blue_unit_id)
    unit_veh_ov = (bda_state or {}).get("unit_vehicle_current", {})

    r_ids = [str(uid) for uid in red_unit_ids]
    if not r_ids:
        raise ValueError("red_unit_ids must contain at least one OPFOR unit_id")

    pillar_order = ["MANEUVER_DF", "ANTI_ARMOR", "INDIRECT_FIRES", "ISR_UAS", "ADA_EW_SHIELD"]
    b_p = {p: 0.0 for p in pillar_order}
    r_p = {p: 0.0 for p in pillar_order}

    for row in blue_eq:
        w, pil = _WCP_WEIGHTS.get(row["vehicle_id"], (1.5, "MANEUVER_DF"))
        qty = float(unit_veh_ov.get((blue_unit_id, row["vehicle_id"]), row["qty_current"]))
        b_p[pil] += w * max(0.0, qty)

    red_desigs: list[str] = []
    organic_wcp = 0.0
    for idx_r, ruid in enumerate(r_ids):
        ru = db.get_orbat_unit(ruid)
        red_desigs.append(ru["designation"])
        req = db.get_orbat_equipment_rollup(ruid)
        u_wcp = 0.0
        for row in req:
            w, pil = _WCP_WEIGHTS.get(row["vehicle_id"], (1.5, "MANEUVER_DF"))
            qty = float(unit_veh_ov.get((ruid, row["vehicle_id"]), row["qty_current"]))
            val = w * max(0.0, qty)
            r_p[pil] += val
            u_wcp += val
        if idx_r == 0:
            organic_wcp = round(u_wcp, 1)

    b_tot = round(sum(b_p.values()), 1)
    r_tot = round(sum(r_p.values()), 1)
    ratio = round(b_tot / max(1.0, r_tot), 2)
    org_ratio = round(b_tot / max(1.0, organic_wcp), 2)

    if ratio >= 3.0:
        assess = "FAVORABLE_ATTACK (>=3:1)"
    elif ratio >= 1.5:
        assess = "MARGINAL_NEEDS_BYPASS (1.5-3:1)"
    elif ratio >= 0.85:
        assess = "PARITY_FLANK_DECISIVE (0.85-1.5:1 — FIX & ENVELOP)"
    else:
        assess = "UNFAVORABLE_FRONTAL (<0.85:1 — BYPASS MANDATORY)"

    pillars: list[PillarForceRatio] = []
    for p in pillar_order:
        bv, rv = round(b_p[p], 1), round(r_p[p], 1)
        pr = round(bv / max(1.0, rv), 2) if (bv > 0 or rv > 0) else 1.0
        adv = "BLUE_EDGE" if pr >= 1.25 else ("PARITY" if pr >= 0.8 else "OPFOR_EDGE")
        pillars.append(PillarForceRatio(p, bv, rv, pr, adv))

    red_desig = red_designation_override or " + ".join(red_desigs)
    summary = tactical_summary or (
        f"{blue_u['designation']} engages {red_desig} at {ratio:.2f}:1 task-force parity "
        f"({org_ratio:.2f}:1 against organic lead battalion alone)."
    )

    return BnShapingSliceResult(
        slice_label=slice_label,
        blue_unit_id=blue_unit_id,
        blue_designation=blue_u["designation"],
        red_unit_ids=r_ids,
        red_designation=red_desig,
        blue_total_wcp=b_tot,
        red_total_wcp=r_tot,
        force_ratio=ratio,
        doctrinal_assessment=assess,
        pillars=pillars,
        organic_bn_only_red_unit_id=r_ids[0],
        organic_bn_only_red_wcp=organic_wcp,
        organic_bn_only_ratio=org_ratio,
        tactical_summary=summary,
    )


def _infer_default_bn_shaping_slice_spec(sittemp: UnifiedSITTEMP) -> dict[str, Any] | None:
    """Select the doctrinal matched BN-on-BN shaping slice for the opposing BTG and corridor."""
    ruid = sittemp.root_unit_id
    me_aa = sittemp.main_effort_aa_id
    if ruid == "BTG_21_MECH_APC" and ("WHALE" in me_aa or "WHALE" in sittemp.ecoa_id):
        return {
            "slice_label": "WHALE_SECURITY_ZONE_GUARD_BN_SLICE",
            "blue_unit_id": "BN_1_204_IN",
            "red_unit_ids": ["BN_211_APC", "CO_1_214_TK", "CO_21_REC"],
            "red_designation_override": "211th APC BN + 1/214 Tank Co (DS) + 21st Recon Co (Whale Security Zone Guard)",
            "tactical_summary": (
                "1-204 IN (ISV) fixes and envelops the Whale Security Zone Guard (211th APC BN reinforced by "
                "1/214 Tank Co and 21st Recon Co) on the southern flank while 1-161 IN, 3-161 IN, MFRC, and "
                "2-146 FA shape the rest of 21st APC BTG."
            ),
        }
    if ruid == "BTG_21_MECH_APC":
        return {
            "slice_label": "CENTRAL_CORRIDOR_LEAD_BN_SLICE",
            "blue_unit_id": "BN_1_161_IN",
            "red_unit_ids": ["BN_212_APC", "CO_2_214_TK"],
            "red_designation_override": "212th APC BN + 2/214 Tank Co (DS) (Central Corridor 1st Echelon)",
            "tactical_summary": (
                "1-161 IN (ISV) maneuvers across >18 deg ridge saddles against 212th APC BN (+2/214 Tank Co DS) "
                "while 1-204 IN and 3-161 IN fix and isolate adjacent 211th/213th APC battalions."
            ),
        }
    if ruid == "BTG_111_MECH_IFV":
        return {
            "slice_label": "CENTRAL_IFV_FORWARD_SLICE",
            "blue_unit_id": "BN_1_204_IN",
            "red_unit_ids": ["CO_1_111_MRC", "CO_2_111_MRC", "CO_3_111_MRC", "CO_111_TK_CAR"],
            "red_designation_override": "111th Motorized Rifle Companies (1/2/3 BMP-3M) + 111th Tank Co CAR",
            "tactical_summary": (
                "1-204 IN (ISV) exploits Javelin top-attack thermal standoff from steep >18 deg ridges against "
                "111th BTG forward BMP-3M companies and attached T-90M reserve."
            ),
        }
    if ruid == "BTG_12_MTZD":
        return {
            "slice_label": "GRANITE_PASS_LEAD_BN_SLICE",
            "blue_unit_id": "BN_3_161_IN",
            "red_unit_ids": ["BN_121_MTZD", "CO_12_REC"],
            "red_designation_override": "121st Motorized BN + 12th Recon Co (Granite Pass Choke)",
            "tactical_summary": (
                "3-161 IN (ISV) bypasses 121st Motorized BN and 12th Recon screens at Granite Pass while "
                "2-146 FA exploits decisive dwell overmatch against towed 2A65 artillery."
            ),
        }
    if ruid == "BTG_24_TANK":
        return {
            "slice_label": "CENTRAL_SPOILING_CATK_BN_SLICE",
            "blue_unit_id": "BN_1_204_IN",
            "red_unit_ids": ["BN_241_TK", "CO_24_REC"],
            "red_designation_override": "241st Tank BN + 24th Tank Recon Co (Lead Spoiling Echelon)",
            "tactical_summary": (
                "1-204 IN (ISV) anchors reverse-slope Javelin ambushes along central ridge crests to strip "
                "241st Tank BN reconnaissance and blunt the armored spoiling attack."
            ),
        }
    return None


def _count_fan_hits(pts_xy: np.ndarray, fans: list[list[tuple[float, float]]]) -> np.ndarray:
    hits = np.zeros(len(pts_xy), dtype=int)
    for fan in fans:
        if len(fan) < 4:
            continue
        p = MplPath(np.asarray(fan, dtype=np.float64))
        hits += p.contains_points(pts_xy).astype(int)
    return hits


def analyze_isv_dismount_exposure(sittemp: UnifiedSITTEMP) -> IsvExposureResult:
    me_aa = next((a for a in sittemp.reconstructed_aas if a.aa_id == sittemp.main_effort_aa_id), sittemp.reconstructed_aas[0])
    arr = np.asarray(me_aa.waypoints_xy, dtype=np.float64)
    diffs = np.diff(arr, axis=0)
    cum_km = np.concatenate([[0.0], np.cumsum(np.hypot(diffs[:, 0], diffs[:, 1])) / 1000.0])

    # Walk from Blue LD to FEBA (or end of AA)
    end_s = min(float(cum_km[-1]), max(4.0, sittemp.feba_s_km + 0.5))
    s_vals = np.arange(0.25, end_s, 0.25)
    pts = np.array([_sample_polyline_s_n(me_aa.waypoints_xy, float(sv), 0.0, sittemp.bounds)[0] for sv in s_vals], dtype=np.float64)

    df_fans = [u.df_fan_xy for u in sittemp.units if len(u.df_fan_xy) >= 4]
    ada_fans = [u.ada_fan_xy for u in sittemp.units if len(u.ada_fan_xy) >= 4]

    df_hits = _count_fan_hits(pts, df_fans)
    ada_hits = _count_fan_hits(pts, ada_fans)

    df_pct = round(100.0 * float(np.mean(df_hits > 0)), 1)
    ada_pct = round(100.0 * float(np.mean(ada_hits > 0)), 1)

    first_idx = next((i for i, h in enumerate(df_hits) if h > 0), None)
    if first_idx is not None:
        first_s = round(float(s_vals[first_idx]), 2)
        first_xy = (round(float(pts[first_idx, 0]), 1), round(float(pts[first_idx, 1]), 1))
    else:
        first_s = None
        first_xy = None

    # Optimal DML: farthest forward point on approach with 0 Red DF fan hits before EA - 2.5km
    target_idx_max = len(s_vals) - 1
    for i, sv in enumerate(s_vals):
        d_ea = math.hypot(pts[i, 0] - sittemp.ea_center_xy[0], pts[i, 1] - sittemp.ea_center_xy[1])
        if d_ea < 2400.0 and i > 0:
            target_idx_max = i - 1
            break

    safe_indices = [i for i in range(target_idx_max + 1) if df_hits[i] == 0]
    if safe_indices:
        best_i = safe_indices[-1]
        dml_xy = (round(float(pts[best_i, 0]), 1), round(float(pts[best_i, 1]), 1))
        dml_hits = 0
    else:
        # Lateral check off start LD if LD lies at edge of a long-range DF fan
        dml_xy = (round(float(pts[0, 0]), 1), round(float(pts[0, 1]), 1))
        dml_hits = int(df_hits[0])
        for n_off in (-2.5, 2.5, -4.0, 4.0, -5.5, 5.5):
            cand, _ = _sample_polyline_s_n(me_aa.waypoints_xy, 0.8, n_off, sittemp.bounds)
            if int(_count_fan_hits(np.array([cand]), df_fans)[0]) == 0:
                dml_xy = cand
                dml_hits = 0
                break

    dml_to_ea = round(math.hypot(dml_xy[0] - sittemp.ea_center_xy[0], dml_xy[1] - sittemp.ea_center_xy[1]) / 1000.0, 2)
    if df_pct >= 55.0:
        risk = "CRITICAL"
    elif df_pct >= 35.0:
        risk = "HIGH"
    elif df_pct >= 15.0:
        risk = "MODERATE"
    else:
        risk = "LOW"

    return IsvExposureResult(
        aa_id=me_aa.aa_id,
        aa_length_km=round(end_s, 2),
        frontal_df_exposure_pct=df_pct,
        frontal_ada_exposure_pct=ada_pct,
        first_df_exposure_s_km=first_s,
        first_df_exposure_xy=first_xy,
        optimal_dml_xy=dml_xy,
        optimal_dml_mgrs=utm11n_to_mgrs(dml_xy[0], dml_xy[1], digits=8),
        dml_df_fan_count=dml_hits,
        dml_to_ea_km=dml_to_ea,
        risk_level=risk,
    )


_COARSE_TERRAIN_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}


def _build_sparse_grid_graph(passable: np.ndarray, min_per_m: np.ndarray, cs_m: float) -> csr_matrix:
    """Build vectorized 8-neighbor sparse cost graph in minutes."""
    ny, nx = passable.shape
    rows_l: list[np.ndarray] = []
    cols_l: list[np.ndarray] = []
    wts_l: list[np.ndarray] = []
    n_nodes = ny * nx

    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1), (0, -1), (-1, 0), (-1, -1), (-1, 1)):
        r0 = max(0, -dr)
        r1 = min(ny, ny - dr)
        c0 = max(0, -dc)
        c1 = min(nx, nx - dc)
        nr0, nr1 = r0 + dr, r1 + dr
        nc0, nc1 = c0 + dc, c1 + dc

        valid = passable[r0:r1, c0:c1] & passable[nr0:nr1, nc0:nc1]
        rr, cc = np.nonzero(valid)
        if len(rr) == 0:
            continue
        u_r, u_c = r0 + rr, c0 + cc
        v_r, v_c = u_r + dr, u_c + dc
        dist_m = cs_m * (math.sqrt(2.0) if (dr != 0 and dc != 0) else 1.0)
        w = 0.5 * (min_per_m[u_r, u_c] + min_per_m[v_r, v_c]) * dist_m

        rows_l.append(u_r * nx + u_c)
        cols_l.append(v_r * nx + v_c)
        wts_l.append(w)

    return csr_matrix(
        (np.concatenate(wts_l), (np.concatenate(rows_l), np.concatenate(cols_l))),
        shape=(n_nodes, n_nodes),
    )


def _get_coarse_terrain_bundle(terrain: FortIrwinTerrainAdapter) -> dict[str, Any]:
    """Cache 200m coarse terrain layers and REA-grounded Red/Blue mobility graphs for <35ms solves."""
    cs_coarse = 200.0
    key = (terrain.bounds, float(terrain.cell_size_m), terrain.elev_grid().shape, cs_coarse)
    cached = _COARSE_TERRAIN_CACHE.get(key)
    if cached is not None:
        return cached

    step = max(1, int(round(cs_coarse / terrain.cell_size_m)))
    slp = terrain.slope_grid("mean")[::step, ::step].astype(np.float64)
    slp_p90 = terrain.slope_grid("p90")[::step, ::step].astype(np.float64)
    tpi = terrain.tpi_grid()[::step, ::step].astype(np.float64)
    gx_c = terrain.grid_x[::step]
    gy_c = terrain.grid_y[::step]
    ny, nx = slp.shape
    xx_c, yy_c = np.meshgrid(gx_c, gy_c)
    xmin, _, _, ymax = terrain.bounds
    tf = Affine(cs_coarse, 0.0, xmin, 0.0, -cs_coarse, ymax)

    # AB2 + CMBS REA mobility parameters (baseline nominal posture speeds)
    rea_base = compute_rea_reaction_parameters(ew_alive=True, toc_alive=True)

    # Red wheeled (BTR-80A / BTR-82): AB2 offroad_mob=70, p90<=13.5 nominal, degraded 0.75/0.50, impassable >18 deg
    wh_p90_lim = _SLOPE_P90_LIMITS_DEG[MobilityClass.WHEELED]
    red_wh_pass = slp <= rea_base.red_wheeled_max_slope_deg
    red_wh_spd = np.where(
        slp_p90 <= wh_p90_lim,
        rea_base.red_wheeled_nominal_kmh,
        np.where(slp <= 15.0, rea_base.red_wheeled_degraded_1_kmh, rea_base.red_wheeled_degraded_2_kmh),
    )
    red_wh_g = _build_sparse_grid_graph(red_wh_pass, 60.0 / (red_wh_spd * 1000.0), cs_coarse)

    # Red tracked (BMP-3M / T-90M / T-90A): AB2 offroad_mob=85, p90<=17.5 nominal, degraded 0.75/0.50, impassable >25 deg
    tr_p90_lim = _SLOPE_P90_LIMITS_DEG[MobilityClass.TRACKED]
    red_tr_pass = slp <= rea_base.red_tracked_max_slope_deg
    red_tr_spd = np.where(
        slp_p90 <= tr_p90_lim,
        rea_base.red_tracked_nominal_kmh,
        np.where(slp <= 20.0, rea_base.red_tracked_degraded_1_kmh, rea_base.red_tracked_degraded_2_kmh),
    )
    red_tr_g = _build_sparse_grid_graph(red_tr_pass, 60.0 / (red_tr_spd * 1000.0), cs_coarse)

    # Blue ISV+Dismount (CMBS ASSAULT mounted 23.1 km/h on <=18 deg, dismounted ridge 5.2 / crag 4.2 km/h)
    blue_pass = slp <= 34.5
    blue_spd_kmh = np.where(
        slp <= 18.0,
        rea_base.blue_mounted_speed_kmh,
        np.where(slp <= 25.0, rea_base.blue_ridge_speed_kmh, rea_base.blue_crag_speed_kmh),
    )
    blue_base_g = _build_sparse_grid_graph(blue_pass, 60.0 / (blue_spd_kmh * 1000.0), cs_coarse)

    # Steep-walled box-canyon / defile floor mask (flat <=14 deg surrounded by >=25% steep >18 deg walls)
    steep_frac = uniform_filter((slp > 18.0).astype(np.float64), size=7)
    defile_mask = (slp <= 14.0) & (steep_frac >= 0.25)

    bundle = {
        "cs_coarse": cs_coarse,
        "slp": slp,
        "slp_p90": slp_p90,
        "tpi": tpi,
        "gx_c": gx_c,
        "gy_c": gy_c,
        "ny": ny,
        "nx": nx,
        "xx_c": xx_c,
        "yy_c": yy_c,
        "tf": tf,
        "red_wh_pass": red_wh_pass,
        "red_wh_g": red_wh_g,
        "red_tr_pass": red_tr_pass,
        "red_tr_g": red_tr_g,
        "blue_pass": blue_pass,
        "blue_spd_kmh": blue_spd_kmh,
        "blue_base_g": blue_base_g,
        "defile_mask": defile_mask,
        "kts": terrain.key_terrain_points(),
    }
    if len(_COARSE_TERRAIN_CACHE) > 4:
        _COARSE_TERRAIN_CACHE.clear()
    _COARSE_TERRAIN_CACHE[key] = bundle
    return bundle


def _clean_red_unit_label(short_label: str, doctrinal_slot: str = "") -> str:
    """Return concise plain-English OPFOR responder label without raw tags."""
    lbl = str(short_label).replace(" [Att]", "").replace(" (+)", "").strip()
    if doctrinal_slot == "CAR" and "(CAR)" not in lbl:
        lbl = f"{lbl} (CAR)"
    return lbl


def _format_keyhole_label(
    obj_xy: tuple[float, float],
    slp_deg: float,
    kts: Sequence[Any],
    ea_xy: tuple[float, float],
) -> str:
    """Build concise Fort Irwin terrain keyhole name (<=24 chars) from nearest Key Terrain and slope band."""
    ox, oy = obj_xy
    kt = min(kts, key=lambda k: math.hypot(float(k.x) - ox, float(k.y) - oy))
    if kt.designator == "K8":
        return "K8 CHOD >25° Crags" if slp_deg > 25.0 else ("K8 CHOD >18° Shoulder" if slp_deg > 18.0 else "K8 CHOD North Flank")
    if kt.designator == "K14":
        return "John Wayne >25° Saddle" if slp_deg > 25.0 else ("John Wayne >18° Saddle" if slp_deg > 18.0 else "Tiefort Flank Apron")
    if kt.designator == "K4":
        return "K4 Whale >25° Crags" if slp_deg > 25.0 else ("K4 Whale >18° Shoulder" if slp_deg > 18.0 else "South Whale Apron")
    if kt.designator == "K9" and ox > 542000.0 and oy > 3915000.0:
        return "West Granite >25° Ridge" if slp_deg > 25.0 else "West Granite >18° Ridge"
    if kt.designator == "K6":
        return "East Granite >25° Ridge" if slp_deg > 25.0 else "East Granite >18° Ridge"
    base = f"{kt.designator} {kt.name.split()[0]}"
    if slp_deg > 25.0:
        return f"{base} >25° Ridge"
    if slp_deg > 18.0:
        return f"{base} >18° Ridge"
    return f"{base} Flank Apron"


def run_dynamic_bypass_and_tempo_audit(
    terrain: FortIrwinTerrainAdapter,
    sittemp: UnifiedSITTEMP,
    optimal_dml_xy: tuple[float, float] | None = None,
    frontal_aa_km: float | None = None,
) -> tuple[BypassAuditResult, dict[str, Any]]:
    """AB2+CMBS REA-grounded dynamic Red reaction-time intercept & Dominant Flank Keyhole solver."""
    b = _get_coarse_terrain_bundle(terrain)
    cs_coarse: float = b["cs_coarse"]
    slp: np.ndarray = b["slp"]
    slp_p90: np.ndarray = b["slp_p90"]
    tpi: np.ndarray = b["tpi"]
    gx_c: np.ndarray = b["gx_c"]
    gy_c: np.ndarray = b["gy_c"]
    ny: int = b["ny"]
    nx: int = b["nx"]
    xx_c: np.ndarray = b["xx_c"]
    yy_c: np.ndarray = b["yy_c"]
    tf: Affine = b["tf"]
    red_wh_pass: np.ndarray = b["red_wh_pass"]
    red_wh_g: csr_matrix = b["red_wh_g"]
    red_tr_pass: np.ndarray = b["red_tr_pass"]
    red_tr_g: csr_matrix = b["red_tr_g"]
    blue_pass: np.ndarray = b["blue_pass"]
    blue_spd_kmh: np.ndarray = b["blue_spd_kmh"]
    blue_base_g: csr_matrix = b["blue_base_g"]
    defile_mask: np.ndarray = b["defile_mask"]
    kts = b["kts"]
    n_nodes = ny * nx

    df_shapes = [({"type": "Polygon", "coordinates": [u.df_fan_xy]}, 1) for u in sittemp.units if len(u.df_fan_xy) >= 4]
    df_mask = (
        rasterize(df_shapes, out_shape=(ny, nx), transform=tf, fill=0, all_touched=True, dtype=np.uint8).astype(bool)
        if df_shapes
        else np.zeros((ny, nx), dtype=bool)
    )

    obs_shapes = []
    for g in sittemp.graphics:
        if g.kind in ("MINEFIELD_FIX", "MINEFIELD_TURN", "MINEFIELD_SCAT") and len(g.pts_xy) >= 4:
            obs_shapes.append(({"type": "Polygon", "coordinates": [g.pts_xy]}, 1))
        elif g.kind in ("OBSTACLE_BELT", "AT_DITCH") and len(g.pts_xy) >= 2:
            obs_shapes.append(({"type": "LineString", "coordinates": g.pts_xy}, 1))
    obs_mask = (
        rasterize(obs_shapes, out_shape=(ny, nx), transform=tf, fill=0, all_touched=True, dtype=np.uint8).astype(bool)
        if obs_shapes
        else np.zeros((ny, nx), dtype=bool)
    )

    me_aa = next((a for a in sittemp.reconstructed_aas if a.aa_id == sittemp.main_effort_aa_id), sittemp.reconstructed_aas[0])
    start_xy, _ = _sample_polyline_s_n(me_aa.waypoints_xy, 0.8, 0.0, sittemp.bounds)
    ea_x, ea_y = float(sittemp.ea_center_xy[0]), float(sittemp.ea_center_xy[1])

    # Local AA approach tangent near EA (handles curved AAs like Whale cleanly)
    arr_aa = np.asarray(me_aa.waypoints_xy, dtype=np.float64)
    if len(arr_aa) >= 2:
        idx_ea = int(np.argmin(np.hypot(arr_aa[:, 0] - ea_x, arr_aa[:, 1] - ea_y)))
        p_back = arr_aa[max(0, idx_ea - 4)]
        p_fwd = arr_aa[min(len(arr_aa) - 1, idx_ea + 2)]
        vx, vy = float(p_fwd[0] - p_back[0]), float(p_fwd[1] - p_back[1])
        vn = math.hypot(vx, vy) or 1.0
        ux_aa, uy_aa = vx / vn, vy / vn
    else:
        ux_aa, uy_aa = 1.0, 0.0

    along_ea = (xx_c - ea_x) * ux_aa + (yy_c - ea_y) * uy_aa
    cross_ea = np.abs(-(xx_c - ea_x) * uy_aa + (yy_c - ea_y) * ux_aa)

    # 1. AB2 + CMBS REA-Grounded Red Reaction-Time Intercept Field
    ew_alive = any(u.bda_pct > 25.0 for u in sittemp.units if u.doctrinal_slot == "EW_UAS" or "EW" in u.unit_id.upper())
    toc_alive = any(u.bda_pct > 25.0 for u in sittemp.units if u.doctrinal_slot == "TOC")
    rea = compute_rea_reaction_parameters(
        ew_alive=ew_alive,
        toc_alive=toc_alive,
        red_recon_platform="BRM_3K",
        uas_platform="UAS_ORLAN10",
        blue_posture="ASSAULT",
        red_posture="DASH",
    )

    wh_srcs: list[int] = []
    wh_map: dict[int, Any] = {}
    tr_srcs: list[int] = []
    tr_map: dict[int, Any] = {}
    mobile_units: list[Any] = []
    prox_units: list[Any] = []

    for u in sittemp.units:
        if u.bda_pct <= 25.0:
            continue
        if u.doctrinal_slot in (
            "CAR", "MDF_DEPTH", "MDF_1ST_ECH", "ATR_OVERWATCH", "MBZ_ATR",
            "GUARD", "FIXING_TK", "ASSAULT_ECH", "BREACH_TK", "BTG_RECON",
        ):
            prox_units.append(u)
        if u.doctrinal_slot not in (
            "CAR", "MDF_DEPTH", "MDF_1ST_ECH", "ATR_OVERWATCH", "MBZ_ATR",
            "GUARD", "FIXING_TK", "ASSAULT_ECH", "BREACH_TK",
        ):
            continue
        mobile_units.append(u)
        uid_u, lbl_u = u.unit_id.upper(), u.short_label.upper()
        is_tr = (
            u.doctrinal_slot == "CAR"
            or "TK" in uid_u
            or "TANK" in lbl_u
            or "IFV" in lbl_u
            or "111" in uid_u
            or "BMP" in lbl_u
            or "24" in sittemp.root_unit_id
        )
        pm = red_tr_pass if is_tr else red_wh_pass
        idx_u = int(np.argmin(np.where(pm, (xx_c - u.x) ** 2 + (yy_c - u.y) ** 2, 1e15)))
        if is_tr:
            tr_srcs.append(idx_u)
            tr_map[idx_u] = u
        else:
            wh_srcs.append(idx_u)
            wh_map[idx_u] = u

    t_red_wh = np.full(n_nodes, np.inf, dtype=np.float64)
    s_wh_arr = np.full(n_nodes, -1, dtype=np.int32)
    t_red_tr = np.full(n_nodes, np.inf, dtype=np.float64)
    s_tr_arr = np.full(n_nodes, -1, dtype=np.int32)
    if wh_srcs:
        d_wh, _, s_wh_arr = dijkstra(red_wh_g, directed=False, indices=wh_srcs, min_only=True, return_predecessors=True)
        t_red_wh = d_wh + rea.red_c2_delay_min
    if tr_srcs:
        d_tr, _, s_tr_arr = dijkstra(red_tr_g, directed=False, indices=tr_srcs, min_only=True, return_predecessors=True)
        t_red_tr = d_tr + rea.red_c2_delay_min
    use_tr = t_red_tr <= t_red_wh
    t_red = np.where(use_tr, t_red_tr, t_red_wh)
    t_red_2d = t_red.reshape(ny, nx)

    def _responder_at_node(node_idx: int) -> Any | None:
        if not np.isfinite(t_red[node_idx]):
            return None
        if use_tr[node_idx] and int(s_tr_arr[node_idx]) in tr_map:
            return tr_map[int(s_tr_arr[node_idx])]
        if int(s_wh_arr[node_idx]) in wh_map:
            return wh_map[int(s_wh_arr[node_idx])]
        return None

    # 2. OPFOR Sensor / Early-Detection Horizon (CMBS 10-tier optics + masked recon fans + Orlan-10 watch)
    recon_mask = np.zeros((ny, nx), dtype=bool)
    recon_fans = [
        ({"type": "Polygon", "coordinates": [u.df_fan_xy]}, 1)
        for u in sittemp.units
        if u.bda_pct > 25.0 and u.doctrinal_slot in ("DTG_RECON", "BTG_RECON") and len(u.df_fan_xy) >= 4
    ]
    if recon_fans:
        recon_mask |= rasterize(recon_fans, out_shape=(ny, nx), transform=tf, fill=0, all_touched=True, dtype=np.uint8).astype(bool)
    # Close tactical recon screen bubble grounded in AB2 reveal radius (4x 300m LOS reveal = 1200m)
    close_screen_m = float(rea.rea_basis["ab2_reveal_los_m"]) * 4.0
    for u in sittemp.units:
        if u.bda_pct > 25.0 and u.doctrinal_slot in ("DTG_RECON", "BTG_RECON"):
            recon_mask |= ((xx_c - u.x) ** 2 + (yy_c - u.y) ** 2) <= (close_screen_m ** 2)
    if ew_alive:
        # Active Orlan-10 (6km EO/IR optic) watches open ground (<=10 deg) within half-optic radius of EA
        orlan_watch_m = rea.red_uas_detect_range_m * 0.55
        recon_mask |= (((xx_c - ea_x) ** 2 + (yy_c - ea_y) ** 2) <= (orlan_watch_m ** 2)) & (slp <= 10.0)

    s_idx = int(np.argmin(np.where(blue_pass, (xx_c - start_xy[0]) ** 2 + (yy_c - start_xy[1]) ** 2, 1e15)))
    t_blue_approx = dijkstra(blue_base_g, directed=True, indices=s_idx).reshape(ny, nx)
    d_start_2d = np.hypot(xx_c - start_xy[0], yy_c - start_xy[1])
    d_ea_2d = np.hypot(xx_c - ea_x, yy_c - ea_y)
    d_st_ea = max(2000.0, math.hypot(ea_x - start_xy[0], ea_y - start_xy[1]))

    fwd_det_zone = (recon_mask | (d_ea_2d <= 7500.0)) & (d_ea_2d <= 9000.0) & np.isfinite(t_blue_approx)
    t_first_det_est = float(np.percentile(t_blue_approx[fwd_det_zone], 15)) if np.any(fwd_det_zone) else 20.0
    t_blue_safe = np.where(np.isfinite(t_blue_approx), t_blue_approx, 1e6)
    t_blue_post_est = np.maximum(0.0, t_blue_safe - t_first_det_est)

    # 3. Time-Space Cost Field (DF + Obs + Red Reaction Intercept + Canalization/Box-Canyon + Detour/Corridor)
    if len(arr_aa) >= 2:
        aa_diffs = np.diff(arr_aa, axis=0)
        aa_cum_km = np.concatenate([[0.0], np.cumsum(np.hypot(aa_diffs[:, 0], aa_diffs[:, 1])) / 1000.0])
        aa_sub = arr_aa[aa_cum_km <= max(6.0, sittemp.feba_s_km + 3.5)]
        if len(aa_sub) < 2:
            aa_sub = arr_aa
        aa_sub = aa_sub[:: max(1, len(aa_sub) // 32)]
        d_aa = np.min(
            np.hypot(xx_c[:, :, None] - aa_sub[None, None, :, 0], yy_c[:, :, None] - aa_sub[None, None, :, 1]),
            axis=2,
        )
    else:
        d_aa = np.zeros_like(slp, dtype=np.float64)

    t_red_finite = np.isfinite(t_red_2d)
    t_red_safe = np.where(t_red_finite, t_red_2d, 1e6)
    margin_est = t_red_safe - t_blue_post_est
    in_red_react_zone = (along_ea >= -5000.0) | (d_ea_2d <= 7500.0)
    red_beats_blue = in_red_react_zone & t_red_finite & (margin_est <= 0.0)
    red_close = in_red_react_zone & t_red_finite & (margin_est > 0.0) & (margin_est < 8.0)
    intercept_pen = np.where(
        red_beats_blue,
        24.0 * (1.0 + np.clip((-margin_est) / 10.0, 0.0, 4.0)),
        np.where(red_close, 5.0 * (1.0 - np.clip(margin_est, 0.0, 8.0) / 8.0), 0.0),
    )

    if prox_units:
        p_xy = np.array([[u.x, u.y] for u in prox_units], dtype=np.float64)
        d_min_prox = np.min(
            np.hypot(xx_c[:, :, None] - p_xy[None, None, :, 0], yy_c[:, :, None] - p_xy[None, None, :, 1]),
            axis=2,
        )
    else:
        d_min_prox = np.full((ny, nx), 9999.0)
    prox_frac = np.clip(1.0 - d_min_prox / 2200.0, 0.0, 1.0)
    canal_pen = prox_frac * np.where(defile_mask, 48.0, 20.0)
    canyon_trap_pen = np.where(defile_mask & (d_min_prox < 3500.0), 16.0 * (1.0 - d_min_prox / 3500.0), 0.0)

    ellipse_ratio = (d_start_2d + d_ea_2d) / d_st_ea
    detour_pen = np.where(ellipse_ratio > 1.30, 14.0 * np.maximum(0.0, ellipse_ratio - 1.30) ** 1.5, 0.0)
    corridor_pen = np.where(d_aa > 5800.0, 10.0 * ((d_aa - 5800.0) / 1000.0 + 1.0), 0.0)

    blue_min_per_m = 60.0 / (blue_spd_kmh * 1000.0)
    cell_penalty = blue_min_per_m * (
        1.0
        + np.where(df_mask, 55.0, 0.0)
        + np.where(obs_mask, 16.0, 0.0)
        + intercept_pen
        + canal_pen
        + canyon_trap_pen
        + detour_pen
        + corridor_pen
    )

    blue_g = _build_sparse_grid_graph(blue_pass, cell_penalty, cs_coarse)
    dist_blue, preds = dijkstra(blue_g, directed=True, indices=s_idx, return_predecessors=True)
    dist_blue_2d = dist_blue.reshape(ny, nx)

    # 4. Dominant Flank Keyhole / DML Overwatch Objective (1.8-4.4 km standoff of EA, NEVER driving to rear FA/TOC!)
    is_whale_aa = "WHALE" in me_aa.aa_id.upper()
    is_ifv_or_tk = ("111" in sittemp.root_unit_id) or ("24" in sittemp.root_unit_id)
    asym_thresh = 25.0 if is_ifv_or_tk else 18.0

    rear_units = [u for u in sittemp.units if u.doctrinal_slot in ("DS_ARTY", "TOC", "EW_UAS")]
    if rear_units:
        r_xy = np.array([[u.x, u.y] for u in rear_units], dtype=np.float64)
        d_rear = np.min(
            np.hypot(xx_c[:, :, None] - r_xy[None, None, :, 0], yy_c[:, :, None] - r_xy[None, None, :, 1]),
            axis=2,
        )
    else:
        d_rear = np.full((ny, nx), 9999.0)

    if optimal_dml_xy is not None:
        d_dml = np.hypot(xx_c - float(optimal_dml_xy[0]), yy_c - float(optimal_dml_xy[1]))
        dml_bonus = 24.0 * np.exp(-((d_dml / 3200.0) ** 2))
    else:
        dml_bonus = np.zeros_like(slp, dtype=np.float64)

    flank_off = np.maximum(cross_ea, d_aa)
    keyhole_pool = (
        blue_pass
        & (~df_mask)
        & np.isfinite(dist_blue_2d)
        & (d_ea_2d >= 1800.0)
        & (d_ea_2d <= 4400.0)
        & (d_min_prox >= 2100.0)
        & (d_rear >= 2200.0)
        & (flank_off >= 1000.0)
        & (along_ea >= -4000.0)
        & (along_ea <= 2600.0)
    )
    if is_whale_aa:
        ws = keyhole_pool & (yy_c <= ea_y + 200.0)
        if np.any(ws):
            keyhole_pool = ws
    if not np.any(keyhole_pool):
        keyhole_pool = (
            blue_pass
            & (~df_mask)
            & np.isfinite(dist_blue_2d)
            & (d_ea_2d >= 1600.0)
            & (d_ea_2d <= 4800.0)
            & (d_min_prox >= 1500.0)
        )
    if not np.any(keyhole_pool):
        keyhole_pool = blue_pass & (~df_mask) & np.isfinite(dist_blue_2d) & (d_ea_2d >= 1400.0) & (d_ea_2d <= 5500.0)
    if not np.any(keyhole_pool):
        keyhole_pool = blue_pass & np.isfinite(dist_blue_2d)

    red_impass_obj = ~t_red_finite
    tempo_adv = np.where(red_impass_obj, 42.0, np.clip(margin_est, -30.0, 28.0))
    steep_bonus = np.where(slp > asym_thresh, 26.0, np.where(slp > 18.0, 16.0, np.where(slp_p90 > 18.0, 6.0, 0.0)))
    kh_score = np.where(
        keyhole_pool,
        tempo_adv * 1.1
        + steep_bonus
        + np.clip(tpi, -15.0, 60.0) * 0.40
        + dml_bonus
        - dist_blue_2d * 1.15
        - t_blue_safe * 0.55,
        -1e12,
    )
    e_idx = int(np.argmax(kh_score))

    path_nodes: list[int] = []
    cur = e_idx
    while cur != -9999 and cur != s_idx and len(path_nodes) < n_nodes:
        path_nodes.append(cur)
        cur = int(preds[cur])
    path_nodes.append(s_idx)
    path_nodes.reverse()

    path_xy: list[tuple[float, float]] = []
    mounted_pts: list[tuple[float, float]] = []
    dismount_pts: list[tuple[float, float]] = []
    slp_vals: list[float] = []
    df_hits = 0
    transit_min = 0.0
    first_det_min: float | None = None
    tot_km = 0.0

    for k, idx in enumerate(path_nodes):
        r, c = divmod(idx, nx)
        px, py = round(float(gx_c[c]), 1), round(float(gy_c[r]), 1)
        path_xy.append((px, py))
        s_deg = float(slp[r, c])
        slp_vals.append(s_deg)
        if df_mask[r, c]:
            df_hits += 1
        if s_deg <= 18.0:
            mounted_pts.append((px, py))
        else:
            dismount_pts.append((px, py))
        if k > 0:
            step_km = math.hypot(px - path_xy[k - 1][0], py - path_xy[k - 1][1]) / 1000.0
            tot_km += step_km
            spd = float(blue_spd_kmh[r, c])
            transit_min += (step_km / spd) * 60.0
        if k >= 3 and first_det_min is None and (recon_mask[r, c] or df_mask[r, c] or d_ea_2d[r, c] <= 7500.0):
            first_det_min = transit_min

    df_pct = round(100.0 * df_hits / max(1, len(path_nodes)), 1)
    max_s = round(max(slp_vals, default=0.0), 1)
    uses_asym = max_s > 18.0
    if df_pct < 12.0:
        verdict = "CLEAN_BYPASS_FOUND"
    elif df_pct < 30.0:
        verdict = "CONTESTED_FLANK"
    else:
        verdict = "SEALED_BY_DEFENSE"

    # Honest corridor-alignment, flank-direction & tempo-intercept telemetry
    obj_r, obj_c = divmod(e_idx, nx)
    obj_xy = (round(float(gx_c[obj_c]), 1), round(float(gy_c[obj_r]), 1))
    obj_slp = float(slp[obj_r, obj_c])
    obj_mgrs = utm11n_to_mgrs(obj_xy[0], obj_xy[1], digits=8)
    obj_label = _format_keyhole_label(obj_xy, obj_slp, kts, (ea_x, ea_y))

    ref_frontal_km = max(1.0, float(frontal_aa_km) if frontal_aa_km is not None else max(sittemp.feba_s_km, d_st_ea / 1000.0))
    detour_ratio = round(tot_km / ref_frontal_km, 2)
    post_det_min = round(transit_min - (first_det_min if first_det_min is not None else transit_min * 0.65), 1)

    t_red_obj = float(t_red[e_idx])
    red_impass = not np.isfinite(t_red_obj)
    resp_u = _responder_at_node(e_idx)
    if resp_u is None and mobile_units:
        # Find fastest mobile Red responder reaching the foot of the crag (<=1.6 km of objective)
        near_ring = ((xx_c - obj_xy[0]) ** 2 + (yy_c - obj_xy[1]) ** 2) <= (1600.0 ** 2)
        ring_ok = near_ring & t_red_finite
        if np.any(ring_ok):
            best_ring_node = int(np.argmin(np.where(ring_ok, t_red_2d, 1e12)))
            resp_u = _responder_at_node(best_ring_node)
        if resp_u is None:
            resp_u = min(mobile_units, key=lambda u: math.hypot(u.x - obj_xy[0], u.y - obj_xy[1]))

    resp_id = str(resp_u.unit_id) if resp_u is not None else "NONE"
    resp_label = _clean_red_unit_label(resp_u.short_label, resp_u.doctrinal_slot) if resp_u is not None else "OPFOR Reserve"

    if red_impass:
        red_intercept_min: float | None = None
        tempo_margin_min = 99.0
        intercept_verdict = "TEMPO_WIN_IMPASSABLE_TERRAIN"
        slope_wall = "25°" if obj_slp > 25.0 else "18°"
        plain_summary = (
            f"ISV flank seam reaches {obj_label} ({obj_mgrs}) in {transit_min:.0f} min "
            f"({post_det_min:.0f} min post-detection, {detour_ratio:.2f}x frontal distance); "
            f">{slope_wall} slopes block {resp_label} counter-maneuver."
        )
    else:
        red_intercept_min = round(t_red_obj, 1)
        tempo_margin_min = round(red_intercept_min - post_det_min, 1)
        if tempo_margin_min >= 2.0:
            intercept_verdict = "TEMPO_WIN_BEATS_REACTION"
            extra_wall = " while >18° slopes exclude wheeled APCs" if obj_slp > 18.0 else ""
            plain_summary = (
                f"ISV flank seam reaches {obj_label} ({obj_mgrs}) in {transit_min:.0f} min "
                f"({post_det_min:.0f} min post-detection, {detour_ratio:.2f}x frontal distance), "
                f"beating {resp_label} reaction ({red_intercept_min:.0f} min) by +{tempo_margin_min:.0f} min{extra_wall}."
            )
        else:
            intercept_verdict = "FIXING_REQUIRED_FOR_TEMPO"
            plain_summary = (
                f"Flank seam reaches {obj_label} ({obj_mgrs}) in {post_det_min:.0f} min post-detection vs "
                f"{resp_label} {red_intercept_min:.0f} min reaction ({tempo_margin_min:+.0f} min margin); "
                f"counter-recon and fixing fires are required to pin the reserve before committing."
            )

    max_dev_km = round(
        max((float(d_aa[idx // nx, idx % nx]) for idx in path_nodes), default=0.0) / 1000.0,
        2,
    )
    near_ea_ys = [py for px, py in path_xy if abs(px - ea_x) <= 4500.0]
    if near_ea_ys:
        delta_y = float(np.mean(near_ea_ys)) - ea_y
    else:
        delta_y = obj_xy[1] - ea_y
    if delta_y < -150.0 or (is_whale_aa and obj_xy[1] <= ea_y):
        flank_dir = "SOUTH_FLANK"
    elif delta_y > 150.0:
        flank_dir = "NORTH_FLANK"
    else:
        flank_dir = "CENTER_DIRECT"

    max_y = max((py for _, py in path_xy), default=ea_y)
    corr_aligned = (max_dev_km <= 8.5) and ((not is_whale_aa) or (max_y <= 3904000.0))

    byp_res = BypassAuditResult(
        start_xy=(round(float(gx_c[s_idx % nx]), 1), round(float(gy_c[s_idx // nx]), 1)),
        objective_xy=obj_xy,
        bypass_path_xy=path_xy,
        mounted_segments_xy=mounted_pts,
        dismount_segments_xy=dismount_pts,
        bypass_length_km=round(tot_km, 2),
        bypass_transit_min=round(transit_min, 1),
        bypass_df_exposure_pct=df_pct,
        max_slope_traversed_deg=max_s,
        uses_asymmetric_ridge=uses_asym,
        verdict=verdict,
        bypass_flank_direction=flank_dir,
        max_corridor_deviation_km=max_dev_km,
        corridor_aligned=corr_aligned,
        detour_ratio=detour_ratio,
        objective_keyhole_mgrs=obj_mgrs,
        objective_keyhole_label=obj_label,
        intercept_verdict=intercept_verdict,
        tempo_margin_min=tempo_margin_min,
        red_impassable_at_objective=red_impass,
    )

    tempo_audit: dict[str, Any] = {
        "blue_transit_min": round(transit_min, 1),
        "blue_post_detect_min": post_det_min,
        "detour_ratio": detour_ratio,
        "nearest_red_responder_id": resp_id,
        "nearest_red_responder_label": resp_label,
        "red_c2_delay_min": rea.red_c2_delay_min,
        "red_p_share": rea.red_p_share,
        "red_optics_detect_range_m": rea.red_optics_detect_range_m,
        "red_uas_detect_range_m": rea.red_uas_detect_range_m,
        "blue_bounding_posture": rea.blue_bounding_posture,
        "red_response_posture": rea.red_response_posture,
        "red_intercept_min": red_intercept_min,
        "red_impassable_at_objective": red_impass,
        "tempo_margin_min": tempo_margin_min,
        "intercept_verdict": intercept_verdict,
        "objective_keyhole_mgrs": obj_mgrs,
        "objective_keyhole_label": obj_label,
        "plain_english_tempo_summary": plain_summary,
        "rea_basis": rea.rea_basis,
    }
    return byp_res, tempo_audit


def run_asymmetric_bypass_redteam(
    terrain: FortIrwinTerrainAdapter,
    sittemp: UnifiedSITTEMP,
) -> BypassAuditResult:
    """Fast vectorized 200m scipy csgraph Dijkstra routing Blue ISV+Dismount (<=34 deg) vs Red DF & reaction field."""
    byp, _ = run_dynamic_bypass_and_tempo_audit(terrain, sittemp)
    return byp


def run_wargame_analysis(
    db: IPBFoundationDB,
    terrain: FortIrwinTerrainAdapter,
    sittemp: UnifiedSITTEMP,
    blue_unit_id: str = "BDE_81_MBCT",
    wargame_id: str | None = None,
    bda_state: dict[str, Any] | None = None,
    bn_shaping_slice_spec: dict[str, Any] | None = None,
) -> WargameReport:
    """Run complete Phase 3 Blue-vs-Red Wargame: RCP + BN Shaping Slice + CMBS v4.0 + Dynamic Tempo Intercept + 6 QA Gates."""
    t0 = time.perf_counter()
    rcp = compute_rcp_correlation(db, blue_unit_id, sittemp.root_unit_id, bda_state=bda_state)
    exp = analyze_isv_dismount_exposure(sittemp)
    byp, tempo_audit = run_dynamic_bypass_and_tempo_audit(
        terrain,
        sittemp,
        optimal_dml_xy=exp.optimal_dml_xy,
        frontal_aa_km=exp.aa_length_km,
    )

    # Nested BN-on-BN Shaping Slice (eliminates lone-BN-vs-whole-BTG distortion while keeping BDE-on-BTG primary)
    slice_spec = bn_shaping_slice_spec if bn_shaping_slice_spec is not None else _infer_default_bn_shaping_slice_spec(sittemp)
    bn_slice: BnShapingSliceResult | None = None
    if slice_spec:
        bn_slice = compute_bn_shaping_slice(
            db,
            blue_unit_id=slice_spec["blue_unit_id"],
            red_unit_ids=slice_spec["red_unit_ids"],
            slice_label=slice_spec.get("slice_label", "BN_SHAPING_SLICE"),
            red_designation_override=slice_spec.get("red_designation_override"),
            tactical_summary=slice_spec.get("tactical_summary", ""),
            bda_state=bda_state,
        )

    # Check if optimal DML ended up inside a long-range fan because LD started exposed;
    # if so, snap DML onto earliest 0% DF cell along bypass path!
    if exp.dml_df_fan_count > 0 and byp.bypass_path_xy:
        df_fans = [u.df_fan_xy for u in sittemp.units if len(u.df_fan_xy) >= 4]
        bp_arr = np.asarray(byp.bypass_path_xy, dtype=np.float64)
        bhits = _count_fan_hits(bp_arr, df_fans)
        safe_b = np.where(bhits == 0)[0]
        if len(safe_b) > 0:
            bi = int(safe_b[min(len(safe_b) - 1, max(0, len(safe_b) // 3))])
            n_dml = (round(float(bp_arr[bi, 0]), 1), round(float(bp_arr[bi, 1]), 1))
            exp = IsvExposureResult(
                aa_id=exp.aa_id,
                aa_length_km=exp.aa_length_km,
                frontal_df_exposure_pct=exp.frontal_df_exposure_pct,
                frontal_ada_exposure_pct=exp.frontal_ada_exposure_pct,
                first_df_exposure_s_km=exp.first_df_exposure_s_km,
                first_df_exposure_xy=exp.first_df_exposure_xy,
                optimal_dml_xy=n_dml,
                optimal_dml_mgrs=utm11n_to_mgrs(n_dml[0], n_dml[1], digits=8),
                dml_df_fan_count=0,
                dml_to_ea_km=round(math.hypot(n_dml[0] - sittemp.ea_center_xy[0], n_dml[1] - sittemp.ea_center_xy[1]) / 1000.0, 2),
                risk_level=exp.risk_level,
            )

    # CMx2 v4.0 Physics Audit (pass unconstrained DASH transit time so ASSAULT row matches blue_transit_min!)
    ew_units = [u for u in sittemp.units if u.doctrinal_slot == "EW_UAS" or "EW" in u.unit_id.upper()]
    ew_unit_alive = any(u.bda_pct > 25.0 for u in ew_units)
    dash_transit_min = round(byp.bypass_transit_min * 0.55, 1) if byp.bypass_transit_min > 0.0 else 0.0
    cmbs_audit = build_cmbs_wargame_audit(
        red_unit_id=sittemp.root_unit_id,
        bypass_length_km=byp.bypass_length_km,
        bypass_transit_min=dash_transit_min,
        bypass_df_exposure_pct=byp.bypass_df_exposure_pct,
        frontal_df_exposure_pct=exp.frontal_df_exposure_pct,
        frontal_ada_exposure_pct=exp.frontal_ada_exposure_pct,
        active_ew_tier=2,
    )
    cmbs_audit["live_ew_unit_alive"] = ew_unit_alive
    cmbs_audit["live_ew_tier"] = 2 if ew_unit_alive else (1 if not ew_units else 0)

    # 6 HARD Phase-3 Wargame QA Gates
    gates: list[WargameQAGate] = []
    bde_roll = {r["vehicle_id"]: r["qty_authorized"] for r in db.get_orbat_equipment_rollup("BDE_81_MBCT")}
    non_leaf = db.conn.execute(
        "SELECT COUNT(*) FROM orbat_unit_equipment eq WHERE EXISTS (SELECT 1 FROM orbat_units c WHERE c.parent_unit_id = eq.unit_id)"
    ).fetchone()[0]
    parity_ok = (
        bde_roll.get("M1301_ISV") == 210
        and bde_roll.get("ATGM_JAVELIN") == 48
        and bde_roll.get("HOW_M777A2") == 18
        and bde_roll.get("MTR_M120") == 12
        and bde_roll.get("BLUE_UAS_GHOSTX") == 24
        and non_leaf == 0
    )
    gates.append(WargameQAGate("BLUE_ORBAT_PARITY", parity_ok, "HARD", f"ISV={bde_roll.get('M1301_ISV')}, JAV={bde_roll.get('ATGM_JAVELIN')}", "Exact 81st MBCT parity & 0 double-counting"))

    rcp_ok = rcp.blue_total_wcp > 0 and rcp.red_total_wcp > 0 and len(rcp.pillars) == 5 and all(p.ratio >= 0 for p in rcp.pillars)
    gates.append(WargameQAGate("RCP_FORCE_RATIO_FINITE", rcp_ok, "HARD", f"ratio={rcp.overall_force_ratio}:1", rcp.doctrinal_assessment))

    dml_ok = exp.dml_df_fan_count == 0
    gates.append(WargameQAGate("DML_ZERO_DF_EXPOSURE", dml_ok, "HARD", f"hits={exp.dml_df_fan_count}, {exp.optimal_dml_mgrs[-9:]}", "Optimal DML shielded from DF fans"))

    byp_ok = len(byp.bypass_path_xy) >= 4 and byp.max_slope_traversed_deg <= 34.5 and byp.corridor_aligned
    gates.append(WargameQAGate("BYPASS_PATH_VALID", byp_ok, "HARD", f"len={byp.bypass_length_km}km, {byp.detour_ratio:.2f}x", f"{byp.verdict} ({byp.intercept_verdict})"))

    mono_ok = byp.bypass_df_exposure_pct <= exp.frontal_df_exposure_pct + 0.1
    gates.append(WargameQAGate("BYPASS_EXPOSURE_MONOTONIC", mono_ok, "HARD", f"byp={byp.bypass_df_exposure_pct}% <= front={exp.frontal_df_exposure_pct}%", "Bypass avoids or matches frontal exposure"))

    cf = rcp.counterfire
    cf_ok = (cf.range_delta_km > 0) and (
        (cf.red_system == "2A65 Towed" and cf.dwell_delta_s > 0 and cf.verdict == "BLUE_DECISIVE_OVERMATCH_VS_TOWED")
        or (cf.red_system != "2A65 Towed" and cf.dwell_delta_s < 0)
    )
    gates.append(WargameQAGate("COUNTERFIRE_DUEL_PHYSICS", cf_ok, "HARD", f"dRng={cf.range_delta_km:+.1f}k, dDwl={cf.dwell_delta_s:+.0f}s", cf.verdict))

    all_hard = all(g.passed for g in gates)
    solve_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    wg_id = wargame_id or f"{blue_unit_id}_VS_{sittemp.run_id}"

    return WargameReport(
        wargame_id=wg_id,
        sittemp_run_id=sittemp.run_id,
        ecoa_id=sittemp.ecoa_id,
        adaptation_phase=sittemp.adaptation_phase,
        rcp=rcp,
        isv_exposure=exp,
        bypass_audit=byp,
        qa_gates=gates,
        all_hard_gates_passed=all_hard,
        solve_ms=solve_ms,
        bn_shaping_slice=bn_slice,
        cmbs_audit=cmbs_audit,
        tempo_intercept_audit=tempo_audit,
    )
