"""Vectorized 10m Master DEM Micro-IV (Intervisibility) 6-Band Hull-Down & Defilade Evaluator.

Loads Fort Irwin's 10m Master DEM once per process (~60-500 ms) and evaluates high-resolution
Combat Mission: Black Sea (CMx2 v4.0, FUN_007614a0) 6-band Micro-IV crest geometry in < 1.5 ms
per candidate batch using pure float32 index-space NumPy:
  - 6 vertical height bands: 0.35 m (prone), 1.25 m (kneeling Javelin CLU / lower hull),
    1.60 m (upper hull deck), 2.10 m (low turret), 2.55 m (high turret), 25.0 m (sUAS hover)
  - Fine near-crest ray sampling (<= 25 m step over the first 350 m from firing lip, coarser beyond)
  - Turret-down hide pocket checks at BOTH 15-40 m AND 60-120 m behind the firing lip
  - Direct classification: TRUE_HULL_DOWN, TURRET_DOWN_HIDE_15_40M, DISMOUNT_JAVELIN_CREST,
    TURRET_DOWN_HIDE_60_120M, CREST_NON_SKYLINED, EXPOSED_FORWARD_SLOPE, BLIND_DEFILADE
  - Long-range 12 km indirect-fire / C2 / EW optical defilade masking
  - Mountain massif barrier guard preventing flank BPs from jumping across ridgelines
  - Blind micro-IV deadspace pocket evaluator for 50 m pre-registered zero-LOS TRPs
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import rasterio

MASTER_DEM_10M_PATH = Path(__import__("os").environ.get("FORT_IRWIN_GIS_DIR", "data/fort_irwin_gis")) / "NTC_Expanded_Master_DEM_50k.tif"
_REPO_ROOT = Path(__file__).resolve().parents[2]
LIDAR_GRIDS_200M_PATH = _REPO_ROOT / "out" / "wargame_reports" / "lidar_microterrain_200m_grids.npz"
LIDAR_ANOMALIES_JSON_PATH = _REPO_ROOT / "out" / "wargame_reports" / "lidar_microterrain_anomalies.json"

# Combat Mission: Black Sea (CMx2 v4.0, FUN_007614a0) 6-Band Vertical Observation Slicer
CMX2_VERTICAL_BANDS_M: tuple[float, ...] = (0.35, 1.25, 1.60, 2.10, 2.55, 25.0)
CMX2_BAND_LABELS: tuple[str, ...] = (
    "PRONE_0_35M",
    "KNEELING_CLU_1_25M",
    "HULL_1_60M",
    "TURRET_LOW_2_10M",
    "TURRET_HIGH_2_55M",
    "UAS_LOITER_25_0M",
)

# Fine near-crest sampling (max step 25 m over the first 350 m from the firing lip)
CMX2_NEAR_CREST_DISTS_M: tuple[float, ...] = (
    15.0, 35.0, 60.0, 85.0, 110.0, 135.0, 160.0, 185.0,
    210.0, 235.0, 260.0, 285.0, 310.0, 335.0, 350.0,
)
_NEAR_CREST_DISTS_F32 = np.asarray(CMX2_NEAR_CREST_DISTS_M, dtype=np.float32)

CMX2_NEAR_HIDE_DISTS_M: tuple[float, ...] = (15.0, 20.0, 30.0, 40.0)
CMX2_FAR_HIDE_DISTS_M: tuple[float, ...] = (60.0, 120.0)

HULL_DOWN_TRUE = "TRUE_HULL_DOWN"
HULL_DOWN_TURRET_HIDE_15_40M = "TURRET_DOWN_HIDE_15_40M"
HULL_DOWN_JAVELIN_CREST = "DISMOUNT_JAVELIN_CREST"
HULL_DOWN_TURRET_HIDE_60_120M = "TURRET_DOWN_HIDE_60_120M"
HULL_DOWN_CREST = "CREST_NON_SKYLINED"
HULL_DOWN_EXPOSED = "EXPOSED_FORWARD_SLOPE"
HULL_DOWN_BLIND = "BLIND_DEFILADE"

_DEM10_CACHE: dict[str, Any] | None = None
_LIDAR_200M_CACHE: dict[str, Any] | None = None
_LIDAR_200M_MISSING: bool = False

LIDAR_GROUP_WHEELED_SUPPORT = "WHEELED_SUPPORT"
LIDAR_GROUP_TRACKED_COMBAT = "TRACKED_COMBAT"
LIDAR_GROUP_RECON_DISMOUNT = "RECON_DISMOUNT"


def get_lidar_microterrain_cache(*, reload: bool = False) -> dict[str, Any] | None:
    """Load and cache 2m/4m Bare-Earth LiDAR 200m micro-terrain grids + 86 earthwork scars once per process.

    Returns None safely if artifacts are absent (zero-I/O no-op inside solver loops).
    """
    global _LIDAR_200M_CACHE, _LIDAR_200M_MISSING
    if not reload:
        if _LIDAR_200M_CACHE is not None:
            return _LIDAR_200M_CACHE
        if _LIDAR_200M_MISSING:
            return None
    if not LIDAR_GRIDS_200M_PATH.exists():
        _LIDAR_200M_MISSING = True
        return None

    with np.load(LIDAR_GRIDS_200M_PATH) as z:
        bounds = np.asarray(z["bounds"], dtype=np.float64)  # [xmin, ymin, xmax, ymax]
        cell_size = float(z["cell_size_m"])
        surface_class = np.asarray(z["surface_class"], dtype=np.int32)
        vrm_p90 = np.asarray(z["vrm_p90"], dtype=np.float32)
        wadi_cut_frac = np.asarray(z["wadi_cut_frac"], dtype=np.float32)
        wadi_max_drop_m = np.asarray(z["wadi_max_drop_m"], dtype=np.float32)
        earthwork_density = (
            np.asarray(z["earthwork_density"], dtype=np.float32)
            if "earthwork_density" in z
            else np.zeros_like(vrm_p90, dtype=np.float32)
        )

    scar_xy = np.empty((0, 2), dtype=np.float64)
    if LIDAR_ANOMALIES_JSON_PATH.exists():
        try:
            payload = json.loads(LIDAR_ANOMALIES_JSON_PATH.read_text(encoding="utf-8"))
            anoms = payload.get("earthwork_anomalies", [])
            if anoms:
                scar_xy = np.asarray([[float(a["x"]), float(a["y"])] for a in anoms], dtype=np.float64)
        except Exception:
            scar_xy = np.empty((0, 2), dtype=np.float64)

    ny, nx = surface_class.shape
    _LIDAR_200M_CACHE = {
        "xmin": float(bounds[0]),
        "ymin": float(bounds[1]),
        "xmax": float(bounds[2]),
        "ymax": float(bounds[3]),
        "cell_size_m": cell_size,
        "inv_cs": 1.0 / cell_size,
        "ny": int(ny),
        "nx": int(nx),
        "surface_class": surface_class,
        "vrm_p90": vrm_p90,
        "wadi_cut_frac": wadi_cut_frac,
        "wadi_max_drop_m": wadi_max_drop_m,
        "earthwork_density": earthwork_density,
        "scar_xy": scar_xy,
    }
    _LIDAR_200M_MISSING = False
    return _LIDAR_200M_CACHE


def lidar_platform_group_for_branch(
    branch_type: str | None = None,
    doctrinal_slot: str | None = None,
    *,
    is_dismounted: bool = False,
) -> str:
    """Map unit branch / doctrinal slot into LiDAR roughness trafficability tier group."""
    bt = str(branch_type or "").upper()
    slot = str(doctrinal_slot or "").upper()
    if is_dismounted or bt == "RECON" or slot in ("DTG_RECON", "BTG_RECON"):
        return LIDAR_GROUP_RECON_DISMOUNT
    if bt in ("ARMOR", "MECH_IFV"):
        return LIDAR_GROUP_TRACKED_COMBAT
    return LIDAR_GROUP_WHEELED_SUPPORT


def lidar_tier_at_xy(
    x: float,
    y: float,
    platform_group: str = LIDAR_GROUP_WHEELED_SUPPORT,
    lidar_cache: dict[str, Any] | None = None,
) -> int:
    """O(1) scalar LiDAR micro-terrain trafficability tier lookup (2=firm, 1=caution, 0=hazard)."""
    cache = lidar_cache if lidar_cache is not None else get_lidar_microterrain_cache()
    if cache is None:
        return 2
    if not (cache["xmin"] <= x <= cache["xmax"] and cache["ymin"] <= y <= cache["ymax"]):
        return 2
    col = int(math.floor((x - cache["xmin"]) * cache["inv_cs"]))
    row = int(math.floor((cache["ymax"] - y) * cache["inv_cs"]))
    if col < 0:
        col = 0
    elif col >= cache["nx"]:
        col = cache["nx"] - 1
    if row < 0:
        row = 0
    elif row >= cache["ny"]:
        row = cache["ny"] - 1

    sc = int(cache["surface_class"][row, col])
    vrm = float(cache["vrm_p90"][row, col])
    wf = float(cache["wadi_cut_frac"][row, col])
    wd = float(cache["wadi_max_drop_m"][row, col])

    if platform_group == LIDAR_GROUP_RECON_DISMOUNT:
        return 1 if (sc == 5 and vrm > 0.012) else 2
    if platform_group == LIDAR_GROUP_TRACKED_COMBAT:
        if sc == 5 or vrm > 0.0055 or (wd > 3.5 and wf > 0.15):
            return 0
        if sc == 4 or vrm > 0.0032 or (wd > 2.4 and wf > 0.08):
            return 1
        return 2
    # WHEELED_SUPPORT (APC, BTR, MTZD, ATGM, AT, FA, MRL, MORTAR, ADA, EW, TOC, ENGR)
    if sc == 5 or sc == 4 or vrm > 0.0032 or (wd > 2.4 and wf > 0.08):
        return 0
    if sc == 3 or vrm > 0.0024 or (wd > 1.8 and wf > 0.05):
        return 1
    return 2


def evaluate_lidar_siting_batch(
    xy_arr: np.ndarray,
    *,
    platform_group: str = LIDAR_GROUP_WHEELED_SUPPORT,
    scar_radius_m: float = 400.0,
    lidar_cache: dict[str, Any] | None = None,
) -> dict[str, np.ndarray]:
    """Vectorized 2m/4m LiDAR VRM boulder roughness, incised-wadi cut-bank & persistent-scar evaluator.

    Returns dict of arrays of shape (N,):
      - surface_class: int32 (0=Playa, 1=DesertPvmt, 2=WashSand, 3=WadiCut, 4=BoulderVRM, 5=Escarp>25, 6=GradedMSR)
      - vrm_p90: float32 Sappington VRM 90th percentile
      - wadi_cut_frac: float32 fraction of cell in >1.2 m incised wadi cut-banks
      - wadi_max_drop_m: float32 peak local arroyo drop-off (m)
      - near_scar_400m: bool whether candidate sits within `scar_radius_m` of an NTC persistent earthwork scar
      - lidar_tier: int32 (2=firm ground, 1=mild caution, 0=BoulderVRM/Escarp>25/severe arroyo hazard)
      - lidar_penalty: float32 continuous penalty for macro-solver scoring
      - scar_tie_bonus: float32 soft +0.06 tie-breaker on firm/caution ground near persistent scars
    """
    pts = np.atleast_2d(np.asarray(xy_arr, dtype=np.float64))
    n = pts.shape[0]
    if n == 0:
        return {
            "surface_class": np.zeros(0, dtype=np.int32),
            "vrm_p90": np.zeros(0, dtype=np.float32),
            "wadi_cut_frac": np.zeros(0, dtype=np.float32),
            "wadi_max_drop_m": np.zeros(0, dtype=np.float32),
            "near_scar_400m": np.zeros(0, dtype=bool),
            "lidar_tier": np.zeros(0, dtype=np.int32),
            "lidar_penalty": np.zeros(0, dtype=np.float32),
            "scar_tie_bonus": np.zeros(0, dtype=np.float32),
        }

    cache = lidar_cache if lidar_cache is not None else get_lidar_microterrain_cache()
    if cache is None:
        return {
            "surface_class": np.ones(n, dtype=np.int32),
            "vrm_p90": np.zeros(n, dtype=np.float32),
            "wadi_cut_frac": np.zeros(n, dtype=np.float32),
            "wadi_max_drop_m": np.zeros(n, dtype=np.float32),
            "near_scar_400m": np.zeros(n, dtype=bool),
            "lidar_tier": np.full(n, 2, dtype=np.int32),
            "lidar_penalty": np.zeros(n, dtype=np.float32),
            "scar_tie_bonus": np.zeros(n, dtype=np.float32),
        }

    xs = pts[:, 0]
    ys = pts[:, 1]
    in_bounds = (
        (xs >= cache["xmin"]) & (xs <= cache["xmax"])
        & (ys >= cache["ymin"]) & (ys <= cache["ymax"])
    )
    cols = np.clip(np.floor((xs - cache["xmin"]) * cache["inv_cs"]).astype(np.int32), 0, cache["nx"] - 1)
    rows = np.clip(np.floor((cache["ymax"] - ys) * cache["inv_cs"]).astype(np.int32), 0, cache["ny"] - 1)

    sc = np.where(in_bounds, cache["surface_class"][rows, cols], np.int32(1)).astype(np.int32)
    vrm = np.where(in_bounds, cache["vrm_p90"][rows, cols], np.float32(0.0)).astype(np.float32)
    wf = np.where(in_bounds, cache["wadi_cut_frac"][rows, cols], np.float32(0.0)).astype(np.float32)
    wd = np.where(in_bounds, cache["wadi_max_drop_m"][rows, cols], np.float32(0.0)).astype(np.float32)

    lidar_tier = np.full(n, 2, dtype=np.int32)
    lidar_pen = np.zeros(n, dtype=np.float32)

    if platform_group == LIDAR_GROUP_RECON_DISMOUNT:
        # Recon & dismounts exploit rocky VRM cover & wadi draws; lightly penalize extreme cliffs only
        cliff = in_bounds & (sc == 5) & (vrm > np.float32(0.012))
        lidar_tier = np.where(cliff, np.int32(1), np.int32(2))
        lidar_pen = np.where(cliff, np.float32(2.0), np.float32(0.0))
    elif platform_group == LIDAR_GROUP_TRACKED_COMBAT:
        escarp = in_bounds & (sc == 5)
        high_boulder = in_bounds & (vrm > np.float32(0.0055))
        deep_wadi = in_bounds & (wd > np.float32(3.5)) & (wf > np.float32(0.15))
        mod_hazard = in_bounds & ((sc == 4) | (vrm > np.float32(0.0032)) | ((wd > np.float32(2.4)) & (wf > np.float32(0.08))))
        severe = escarp | high_boulder | deep_wadi

        lidar_tier = np.where(mod_hazard, np.int32(1), np.int32(2))
        lidar_tier = np.where(severe, np.int32(0), lidar_tier)

        lidar_pen = np.where(mod_hazard, np.float32(4.5), np.float32(0.0))
        lidar_pen = np.where(deep_wadi, np.maximum(lidar_pen, np.float32(10.0)), lidar_pen)
        lidar_pen = np.where(high_boulder, np.maximum(lidar_pen, np.float32(14.0)), lidar_pen)
        lidar_pen = np.where(escarp, np.maximum(lidar_pen, np.float32(25.0)), lidar_pen)
    else:
        # WHEELED_SUPPORT: strict avoidance of BoulderVRM, Escarp>25, vrm>0.0032, & >2.4m incised arroyos
        escarp = in_bounds & (sc == 5)
        boulder = in_bounds & ((sc == 4) | (vrm > np.float32(0.0032)))
        deep_wadi = in_bounds & (wd > np.float32(2.4)) & (wf > np.float32(0.08))
        mild = in_bounds & ((sc == 3) | (vrm > np.float32(0.0024)) | ((wd > np.float32(1.8)) & (wf > np.float32(0.05))))
        severe = escarp | boulder | deep_wadi

        lidar_tier = np.where(mild, np.int32(1), np.int32(2))
        lidar_tier = np.where(severe, np.int32(0), lidar_tier)

        lidar_pen = np.where(mild, np.float32(1.5), np.float32(0.0))
        lidar_pen = np.where(deep_wadi, np.maximum(lidar_pen, np.float32(10.0)), lidar_pen)
        lidar_pen = np.where(boulder, np.maximum(lidar_pen, np.float32(14.0)), lidar_pen)
        lidar_pen = np.where(escarp, np.maximum(lidar_pen, np.float32(25.0)), lidar_pen)

    scar_xy = cache["scar_xy"]
    near_scar = np.zeros(n, dtype=bool)
    if scar_xy.shape[0] > 0 and scar_radius_m > 0.0:
        r2 = float(scar_radius_m) * float(scar_radius_m)
        dx = xs[:, None] - scar_xy[None, :, 0]
        dy = ys[:, None] - scar_xy[None, :, 1]
        near_scar = np.any((dx * dx + dy * dy) <= r2, axis=1)

    if platform_group == LIDAR_GROUP_RECON_DISMOUNT:
        scar_bonus = np.zeros(n, dtype=np.float32)
    else:
        scar_bonus = np.where(near_scar & (lidar_tier >= 1), np.float32(0.06), np.float32(0.0))

    return {
        "surface_class": sc,
        "vrm_p90": vrm,
        "wadi_cut_frac": wf,
        "wadi_max_drop_m": wd,
        "near_scar_400m": near_scar,
        "lidar_tier": lidar_tier.astype(np.int32),
        "lidar_penalty": lidar_pen.astype(np.float32),
        "scar_tie_bonus": scar_bonus.astype(np.float32),
    }


def get_master_10m_dem() -> dict[str, Any] | None:
    """Load and cache the 10m Master DEM array + affine transform once per process."""
    global _DEM10_CACHE
    if _DEM10_CACHE is not None:
        return _DEM10_CACHE
    if not MASTER_DEM_10M_PATH.exists():
        return None
    with rasterio.open(MASTER_DEM_10M_PATH) as src:
        dem = src.read(1).astype(np.float32)
        tr = src.transform
        h, w = dem.shape
        _DEM10_CACHE = {
            "dem": dem,
            "x0": float(tr.c),
            "dx": float(tr.a),
            "y0": float(tr.f),
            "dy": float(tr.e),  # negative (~ -10.0)
            "h": int(h),
            "w": int(w),
        }
    return _DEM10_CACHE


def _sample_dem_vec(cache: dict[str, Any], xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """Fast vectorized nearest-cell lookup on the 10m DEM."""
    cols = np.rint((xs - cache["x0"]) / cache["dx"]).astype(np.int32)
    rows = np.rint((ys - cache["y0"]) / cache["dy"]).astype(np.int32)
    np.clip(cols, 0, cache["w"] - 1, out=cols)
    np.clip(rows, 0, cache["h"] - 1, out=rows)
    return cache["dem"][rows, cols]


def _ray_min_clear_h_10m_batch(
    cache: dict[str, Any],
    obs_xy: np.ndarray,
    tgt_xy: np.ndarray,
    *,
    tgt_h: float = 2.0,
    max_range_m: float = 5200.0,
    n_far_steps: int = 13,
    eps_m: float = 0.15,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute vectorized float32 minimum clearing observer height (m) per ray on the 10m DEM.

    Uses hybrid ray sampling: fine <= 25 m steps over the first 350 m from the firing lip
    (to resolve micro-IV crests, hull-down berms, and Javelin lips) plus coarser far-field
    steps from 350 m out to 0.97 * range.

    Because any observer height h clears the terrain iff h >= h_req, all 6 CMx2 vertical bands
    are evaluated simultaneously in a single DEM gather pass.
    """
    obs = np.atleast_2d(np.asarray(obs_xy, dtype=np.float64))
    tgt = np.atleast_2d(np.asarray(tgt_xy, dtype=np.float64))
    n_o = obs.shape[0]
    n_t = tgt.shape[0]
    if n_o == 0 or n_t == 0:
        return np.zeros((n_o, n_t), dtype=bool), np.zeros((n_o, n_t), dtype=np.float32)

    dx_m = (tgt[None, :, 0] - obs[:, None, 0]).astype(np.float32)
    dy_m = (tgt[None, :, 1] - obs[:, None, 1]).astype(np.float32)
    dist_m = np.hypot(dx_m, dy_m)
    in_range = dist_m <= np.float32(max_range_m)
    if not np.any(in_range):
        return in_range, np.full((n_o, n_t), np.float32(1e6), dtype=np.float32)

    x0, inv_dx = float(cache["x0"]), 1.0 / float(cache["dx"])
    y0, inv_dy = float(cache["y0"]), 1.0 / float(cache["dy"])
    w_m1, h_m1 = cache["w"] - 1, cache["h"] - 1
    dem = cache["dem"]

    oc = ((obs[:, 0] - x0) * inv_dx).astype(np.float32)
    orow = ((obs[:, 1] - y0) * inv_dy).astype(np.float32)
    tc = ((tgt[:, 0] - x0) * inv_dx).astype(np.float32)
    trow = ((tgt[:, 1] - y0) * inv_dy).astype(np.float32)

    z_obs0 = dem[
        np.clip(np.rint(orow).astype(np.int32), 0, h_m1),
        np.clip(np.rint(oc).astype(np.int32), 0, w_m1),
    ][:, None]
    z_tgt = dem[
        np.clip(np.rint(trow).astype(np.int32), 0, h_m1),
        np.clip(np.rint(tc).astype(np.int32), 0, w_m1),
    ][None, :] + np.float32(tgt_h)

    dist_safe = np.maximum(dist_m, np.float32(1.0))

    # 1. Near-crest steps (15..350 m, max step 25 m)
    t_near = _NEAR_CREST_DISTS_F32[None, None, :] / dist_safe[:, :, None]
    near_valid = t_near < np.float32(0.97)
    t_near_c = np.minimum(t_near, np.float32(0.97))

    # 2. Far-field steps (350 m -> 0.97 * D)
    t_far_start = np.minimum(np.float32(350.0) / dist_safe, np.float32(0.97))
    far_u = np.linspace(0.08, 1.0, max(2, int(n_far_steps)), dtype=np.float32)
    t_far = t_far_start[:, :, None] + (np.float32(0.97) - t_far_start[:, :, None]) * far_u[None, None, :]
    far_valid = (dist_m[:, :, None] > np.float32(360.0)) & (t_far < np.float32(0.975))

    ts = np.concatenate([t_near_c, t_far], axis=2)
    step_valid = np.concatenate([near_valid, far_valid], axis=2)

    dc = tc[None, :] - oc[:, None]
    dr = trow[None, :] - orow[:, None]
    cols = np.rint(oc[:, None, None] + dc[:, :, None] * ts).astype(np.int32)
    rows = np.rint(orow[:, None, None] + dr[:, :, None] * ts).astype(np.int32)
    np.clip(cols, 0, w_m1, out=cols)
    np.clip(rows, 0, h_m1, out=rows)
    z_terr = dem[rows, cols]

    # Exact algebraic inversion of z_terr <= (z_obs0 + obs_h)*(1 - t) + z_tgt*t + eps_m
    one_minus_t = np.maximum(np.float32(1.0) - ts, np.float32(0.02))
    z_base = z_obs0[:, :, None] * one_minus_t + z_tgt[:, :, None] * ts
    req_step = (z_terr - z_base - np.float32(eps_m)) / one_minus_t
    req_step = np.where(step_valid, req_step, np.float32(-1e6))
    h_req = np.max(req_step, axis=2)
    return in_range, h_req


def _ray_los_10m_batch(
    cache: dict[str, Any],
    obs_xy: np.ndarray,
    tgt_xy: np.ndarray,
    *,
    obs_h: float = 2.3,
    tgt_h: float = 2.0,
    max_range_m: float = 5200.0,
    n_steps: int = 26,
) -> np.ndarray:
    """Vectorized 10m-DEM LOS visibility matrix (N_obs x N_tgt) returning bools."""
    n_far = max(10, int(n_steps) - len(CMX2_NEAR_CREST_DISTS_M))
    in_range, h_req = _ray_min_clear_h_10m_batch(
        cache,
        obs_xy,
        tgt_xy,
        tgt_h=tgt_h,
        max_range_m=max_range_m,
        n_far_steps=n_far,
        eps_m=0.15,
    )
    return in_range & (np.float32(obs_h) >= h_req)


def slice_6band_los_10m(
    obs_xy: np.ndarray,
    tgt_xy: np.ndarray,
    *,
    tgt_h: float = 2.0,
    max_range_m: float = 5200.0,
    bands_m: Sequence[float] = CMX2_VERTICAL_BANDS_M,
    dem_cache: dict[str, Any] | None = None,
) -> np.ndarray:
    """Evaluate CMx2 v4.0 6-band vertical visibility tensor (N_obs x N_tgt x N_bands) on 10m DEM."""
    obs = np.atleast_2d(np.asarray(obs_xy, dtype=np.float64))
    tgt = np.atleast_2d(np.asarray(tgt_xy, dtype=np.float64))
    bands = np.asarray(bands_m, dtype=np.float32)
    cache = dem_cache if dem_cache is not None else get_master_10m_dem()
    if cache is None or obs.shape[0] == 0 or tgt.shape[0] == 0 or bands.size == 0:
        return np.zeros((obs.shape[0], tgt.shape[0], bands.size), dtype=bool)

    in_range, h_req = _ray_min_clear_h_10m_batch(
        cache,
        obs,
        tgt,
        tgt_h=tgt_h,
        max_range_m=max_range_m,
        n_far_steps=13,
        eps_m=0.15,
    )
    return in_range[:, :, None] & (bands[None, None, :] >= h_req[:, :, None])


def evaluate_micro_iv_batch(
    c_xy: np.ndarray,
    target_xy_arr: np.ndarray,
    *,
    obs_h: float = 2.3,
    tgt_h: float = 2.0,
    max_range_m: float = 5200.0,
    rear_dists: tuple[float, ...] = CMX2_FAR_HIDE_DISTS_M,
    near_hide_dists: tuple[float, ...] = CMX2_NEAR_HIDE_DISTS_M,
    dem_cache: dict[str, Any] | None = None,
) -> dict[str, np.ndarray]:
    """Evaluate CMx2 v4.0 6-band 10m-DEM Micro-IV hull-down & hide-pocket geometry for N candidates.

    Evaluates all 6 CMx2 vertical height bands (0.35, 1.25, 1.60, 2.10, 2.55, 25.0 m) in a single
    vectorized float32 pass with <= 25 m near-crest ray sampling over the first 350 m, plus
    batched rear turret-down hide-pocket checks at both 15-40 m and 60-120 m behind the firing lip.

    Returns dict of arrays of shape (N,) (plus `band_los_10m` of shape (N, 6)):
      - ea_los_10m: % of targets visible at 2.10-2.55 m turret band (backward-compatible)
      - rear_los_10m: min % of targets visible at 2.55 m across rear hide pockets (15-40m & 60-120m)
      - dz_rear_m: elevation delta 80 m behind firing lip (positive = forward-slope sky-lining)
      - iv_tier: int tier [0=blind, 1=exposed fwd slope, 2=non-skylined/Javelin crest, 3=Micro-IV/hull-down]
      - hull_down_class: str classification (TRUE_HULL_DOWN, TURRET_DOWN_HIDE_15_40M,
        DISMOUNT_JAVELIN_CREST, TURRET_DOWN_HIDE_60_120M, CREST_NON_SKYLINED,
        EXPOSED_FORWARD_SLOPE, BLIND_DEFILADE)
      - javelin_crest: bool (0.35 m prone masked while 1.25 m kneeling CLU clears EA >= 20%)
      - hide_dist_m: shortest pullback distance (m) masking 2.55 m turret (15-40m or 60-120m; 0.0 if none)
      - turret_los_pct: 2.10-2.55 m turret visibility %
      - hull_los_pct: 1.25-1.60 m hull visibility %
      - band_los_10m: float32 (N, 6) visibility % across CMX2_VERTICAL_BANDS_M
      - prone_los_pct, kneeling_los_pct, uas_los_pct, near_hide_los_10m, far_hide_los_10m
    """
    pts = np.atleast_2d(np.asarray(c_xy, dtype=np.float64))
    n = pts.shape[0]
    cache = dem_cache if dem_cache is not None else get_master_10m_dem()
    if cache is None or n == 0 or len(target_xy_arr) == 0:
        return {
            "ea_los_10m": np.zeros(n, dtype=np.float32),
            "rear_los_10m": np.zeros(n, dtype=np.float32),
            "dz_rear_m": np.zeros(n, dtype=np.float32),
            "iv_tier": np.zeros(n, dtype=np.int32),
            "hull_down_class": np.full(n, HULL_DOWN_BLIND, dtype="<U28"),
            "javelin_crest": np.zeros(n, dtype=bool),
            "hide_dist_m": np.zeros(n, dtype=np.float32),
            "turret_los_pct": np.zeros(n, dtype=np.float32),
            "hull_los_pct": np.zeros(n, dtype=np.float32),
            "prone_los_pct": np.zeros(n, dtype=np.float32),
            "kneeling_los_pct": np.zeros(n, dtype=np.float32),
            "uas_los_pct": np.zeros(n, dtype=np.float32),
            "near_hide_los_10m": np.full(n, 100.0, dtype=np.float32),
            "far_hide_los_10m": np.full(n, 100.0, dtype=np.float32),
            "band_los_10m": np.zeros((n, len(CMX2_VERTICAL_BANDS_M)), dtype=np.float32),
        }

    tgts = np.atleast_2d(np.asarray(target_xy_arr, dtype=np.float64))
    # Subsample up to 5 spread EA targets (centroid + 4 outer corners) for blazing speed (<1.5 ms)
    if tgts.shape[0] > 5:
        idx = np.linspace(0, tgts.shape[0] - 1, 5, dtype=np.int32)
        tgts_sub = tgts[idx]
    else:
        tgts_sub = tgts

    ea_cx = float(np.mean(tgts[:, 0]))
    ea_cy = float(np.mean(tgts[:, 1]))
    vx = ea_cx - pts[:, 0]
    vy = ea_cy - pts[:, 1]
    vnorm = np.maximum(1.0, np.hypot(vx, vy))
    ux = vx / vnorm
    uy = vy / vnorm

    # Single-pass 6-band firing-lip LOS on 10m DEM (0.35, 1.25, 1.60, 2.10, 2.55, 25.0 m)
    vis_6 = slice_6band_los_10m(
        pts,
        tgts_sub,
        tgt_h=tgt_h,
        max_range_m=max_range_m,
        bands_m=CMX2_VERTICAL_BANDS_M,
        dem_cache=cache,
    )
    band_los_10m = (100.0 * np.mean(vis_6, axis=1)).astype(np.float32)  # (N, 6)

    prone_los_pct = band_los_10m[:, 0]       # 0.35 m
    kneeling_los_pct = band_los_10m[:, 1]    # 1.25 m
    low_hull_los_pct = band_los_10m[:, 2]    # 1.60 m
    turret_low_los_pct = band_los_10m[:, 3]  # 2.10 m
    turret_high_los_pct = band_los_10m[:, 4] # 2.55 m
    uas_los_pct = band_los_10m[:, 5]         # 25.0 m

    # Aggregate 2.10-2.55 m turret band & 1.25-1.60 m hull band
    turret_los_pct = np.maximum(turret_low_los_pct, turret_high_los_pct).astype(np.float32)
    hull_los_pct = (0.5 * (kneeling_los_pct + low_hull_los_pct)).astype(np.float32)
    ea_los_10m = turret_los_pct

    # Batched turret-down hide-pocket checks at BOTH 15-40 m AND 60-120 m behind the firing lip
    near_dists = tuple(float(d) for d in near_hide_dists)
    far_dists = tuple(float(d) for d in rear_dists)
    all_dists = near_dists + far_dists
    n_near = len(near_dists)
    n_all = len(all_dists)

    near_hide_los = np.full(n, 100.0, dtype=np.float32)
    far_hide_los = np.full(n, 100.0, dtype=np.float32)
    rear_los_min = np.full(n, 100.0, dtype=np.float32)
    hide_dist_m = np.zeros(n, dtype=np.float32)
    has_hide_15_40m = np.zeros(n, dtype=bool)
    has_hide_60_120m = np.zeros(n, dtype=bool)

    strong_idx = np.where(turret_los_pct >= 20.0)[0]
    if len(strong_idx) > 0 and n_all > 0:
        s_pts = pts[strong_idx]
        s_ux = ux[strong_idx]
        s_uy = uy[strong_idx]
        d_arr = np.asarray(all_dists, dtype=np.float64)
        # Stack all (M_strong x n_all) rear probe coordinates for a single vectorized DEM pass
        rx = s_pts[:, 0:1] - s_ux[:, None] * d_arr[None, :]
        ry = s_pts[:, 1:2] - s_uy[:, None] * d_arr[None, :]
        r_pts_flat = np.column_stack([rx.ravel(), ry.ravel()])
        max_rd = max(all_dists)
        in_rng_r, h_req_r = _ray_min_clear_h_10m_batch(
            cache,
            r_pts_flat,
            tgts_sub,
            tgt_h=tgt_h,
            max_range_m=max_range_m + max_rd + 200.0,
            n_far_steps=11,
            eps_m=0.15,
        )
        # Evaluate 2.55 m high turret band visibility at every pullback distance
        vis_r255 = in_rng_r & (np.float32(2.55) >= h_req_r)
        r_pct_mat = (100.0 * np.mean(vis_r255, axis=1)).astype(np.float32).reshape(len(strong_idx), n_all)

        s_turret = turret_los_pct[strong_idx][:, None]
        masked_mat = (r_pct_mat <= np.float32(15.0)) | ((s_turret - r_pct_mat) >= np.float32(35.0))

        if n_near > 0:
            near_min = np.min(r_pct_mat[:, :n_near], axis=1)
            near_hide_los[strong_idx] = near_min
            has_hide_15_40m[strong_idx] = np.any(masked_mat[:, :n_near], axis=1)
        if n_all > n_near:
            far_min = np.min(r_pct_mat[:, n_near:], axis=1)
            far_hide_los[strong_idx] = far_min
            has_hide_60_120m[strong_idx] = np.any(masked_mat[:, n_near:], axis=1)

        rear_los_min[strong_idx] = np.min(r_pct_mat, axis=1)

        # Shortest pullback distance (m) that masks the 2.55 m turret
        any_masked = np.any(masked_mat, axis=1)
        first_idx = np.argmax(masked_mat, axis=1)
        d_f32 = np.asarray(all_dists, dtype=np.float32)
        hide_dist_m[strong_idx] = np.where(any_masked, d_f32[first_idx], np.float32(0.0))

    z_lip = _sample_dem_vec(cache, pts[:, 0], pts[:, 1])
    z_r80 = _sample_dem_vec(cache, pts[:, 0] - 80.0 * ux, pts[:, 1] - 80.0 * uy)
    dz_rear_m = (z_r80 - z_lip).astype(np.float32)

    # 6-band micro-crest & hull-down classification
    strong_turret = turret_los_pct >= np.float32(20.0)
    is_true_hull_down = strong_turret & (
        (hull_los_pct <= np.float32(15.0))
        | ((turret_los_pct - hull_los_pct) >= np.float32(30.0))
    )
    javelin_crest = (kneeling_los_pct >= np.float32(20.0)) & (
        (prone_los_pct <= np.float32(15.0))
        | ((kneeling_los_pct - prone_los_pct) >= np.float32(30.0))
    )
    has_los = (turret_los_pct > np.float32(0.0)) | (kneeling_los_pct > np.float32(0.0))
    is_non_sky = strong_turret & (dz_rear_m <= np.float32(1.0))

    hull_down_class = np.full(n, HULL_DOWN_BLIND, dtype="<U28")
    hull_down_class = np.where(has_los, HULL_DOWN_EXPOSED, hull_down_class)
    hull_down_class = np.where(is_non_sky, HULL_DOWN_CREST, hull_down_class)
    hull_down_class = np.where(has_hide_60_120m, HULL_DOWN_TURRET_HIDE_60_120M, hull_down_class)
    hull_down_class = np.where(javelin_crest, HULL_DOWN_JAVELIN_CREST, hull_down_class)
    hull_down_class = np.where(has_hide_15_40m, HULL_DOWN_TURRET_HIDE_15_40M, hull_down_class)
    hull_down_class = np.where(is_true_hull_down, HULL_DOWN_TRUE, hull_down_class)

    # Backward-compatible iv_tier (0..3):
    # 3 = True Micro-IV Crest (TRUE_HULL_DOWN, TURRET_DOWN_HIDE_15_40M, or TURRET_DOWN_HIDE_60_120M)
    # 2 = Non-skylined crest/shoulder or DISMOUNT_JAVELIN_CREST
    # 1 = Sees EA (>0%) but exposed forward slope or flat pan
    # 0 = Blind (0% 10m LOS to EA)
    is_iv_crest = is_true_hull_down | has_hide_15_40m | has_hide_60_120m
    iv_tier = np.zeros(n, dtype=np.int32)
    iv_tier = np.where(has_los, 1, iv_tier)
    iv_tier = np.where(is_non_sky | javelin_crest, 2, iv_tier)
    iv_tier = np.where(is_iv_crest, 3, iv_tier)

    return {
        "ea_los_10m": ea_los_10m,
        "rear_los_10m": rear_los_min,
        "dz_rear_m": dz_rear_m,
        "iv_tier": iv_tier.astype(np.int32),
        "hull_down_class": hull_down_class,
        "javelin_crest": javelin_crest.astype(bool),
        "hide_dist_m": hide_dist_m,
        "turret_los_pct": turret_los_pct,
        "hull_los_pct": hull_los_pct,
        "prone_los_pct": prone_los_pct,
        "kneeling_los_pct": kneeling_los_pct,
        "uas_los_pct": uas_los_pct,
        "near_hide_los_10m": near_hide_los,
        "far_hide_los_10m": far_hide_los,
        "band_los_10m": band_los_10m,
    }


def evaluate_defender_los_to_points_10m(
    observer_xy: np.ndarray,
    cand_xy: np.ndarray,
    *,
    obs_h: float = 2.55,
    tgt_h: float = 2.0,
    max_range_m: float = 5200.0,
    dem_cache: dict[str, Any] | None = None,
) -> np.ndarray:
    """Return % of defenders (`observer_xy`) having 10m-DEM LOS to each candidate point (`cand_xy`).

    Used by pre-registered 50 m zero-LOS TRP placement to locate blind micro-IV deadspace pockets
    along the approach into the EA where forward defending turrets (2.55 m) are masked.
    """
    obs = np.atleast_2d(np.asarray(observer_xy, dtype=np.float64))
    cands = np.atleast_2d(np.asarray(cand_xy, dtype=np.float64))
    n_c = cands.shape[0]
    cache = dem_cache if dem_cache is not None else get_master_10m_dem()
    if cache is None or n_c == 0 or obs.shape[0] == 0:
        return np.zeros(n_c, dtype=np.float32)

    in_range, h_req = _ray_min_clear_h_10m_batch(
        cache,
        obs,
        cands,
        tgt_h=tgt_h,
        max_range_m=max_range_m,
        n_far_steps=13,
        eps_m=0.15,
    )
    vis = in_range & (np.float32(obs_h) >= h_req)  # (N_obs, N_cand)
    return (100.0 * np.mean(vis, axis=0)).astype(np.float32)


def evaluate_indirect_mask_10m(
    c_xy: np.ndarray,
    target_xy_arr: np.ndarray,
    *,
    obs_h: float = 2.8,
    tgt_h: float = 2.2,
    max_range_m: float = 12000.0,
) -> np.ndarray:
    """Evaluate 10m-DEM long-range (12 km) optical exposure % for indirect fires, mortars, EW, and TOC."""
    pts = np.atleast_2d(np.asarray(c_xy, dtype=np.float64))
    n = pts.shape[0]
    cache = get_master_10m_dem()
    if cache is None or n == 0 or len(target_xy_arr) == 0:
        return np.zeros(n, dtype=np.float32)

    tgts = np.atleast_2d(np.asarray(target_xy_arr, dtype=np.float64))
    if tgts.shape[0] > 5:
        idx = np.linspace(0, tgts.shape[0] - 1, 5, dtype=np.int32)
        tgts_sub = tgts[idx]
    else:
        tgts_sub = tgts

    los_mat = _ray_los_10m_batch(
        cache, pts, tgts_sub, obs_h=obs_h, tgt_h=tgt_h, max_range_m=max_range_m, n_steps=32,
    )
    return (100.0 * np.mean(los_mat, axis=1)).astype(np.float32)


def mountain_barrier_mask_10m(
    anchor_xy: tuple[float, float],
    c_xy: np.ndarray,
    *,
    max_rise_m: float = 125.0,
    n_steps: int = 12,
) -> np.ndarray:
    """Return bool array (True = NO impassable ridge barrier between anchor_xy and candidate c_xy)."""
    pts = np.atleast_2d(np.asarray(c_xy, dtype=np.float64))
    n = pts.shape[0]
    cache = get_master_10m_dem()
    if cache is None or n == 0:
        return np.ones(n, dtype=bool)

    x0, inv_dx = float(cache["x0"]), 1.0 / float(cache["dx"])
    y0, inv_dy = float(cache["y0"]), 1.0 / float(cache["dy"])
    w_m1, h_m1 = cache["w"] - 1, cache["h"] - 1
    dem = cache["dem"]

    ac = np.float32((float(anchor_xy[0]) - x0) * inv_dx)
    ar = np.float32((float(anchor_xy[1]) - y0) * inv_dy)
    cc = ((pts[:, 0] - x0) * inv_dx).astype(np.float32)
    cr = ((pts[:, 1] - y0) * inv_dy).astype(np.float32)

    z_a = dem[int(np.clip(round(float(ar)), 0, h_m1)), int(np.clip(round(float(ac)), 0, w_m1))]
    z_c = dem[np.clip(np.rint(cr).astype(np.int32), 0, h_m1), np.clip(np.rint(cc).astype(np.int32), 0, w_m1)]
    z_hi = np.maximum(z_a, z_c)

    ts = np.linspace(0.08, 0.92, int(n_steps), dtype=np.float32)
    cols = np.rint(ac + (cc[:, None] - ac) * ts[None, :]).astype(np.int32)
    rows = np.rint(ar + (cr[:, None] - ar) * ts[None, :]).astype(np.int32)
    np.clip(cols, 0, w_m1, out=cols)
    np.clip(rows, 0, h_m1, out=rows)
    peak_rise = np.max(dem[rows, cols], axis=1) - z_hi
    return peak_rise <= np.float32(max_rise_m)


def compute_op_viewshed_wedge_10m(
    op_xy: tuple[float, float],
    aim_az_deg: float,
    *,
    half_angle_deg: float = 62.0,
    max_range_m: float = 4000.0,
    obs_h: float = 2.0,
    tgt_h: float = 2.0,
    n_rays: int = 56,
    n_steps: int = 78,
) -> list[tuple[float, float]]:
    """Compute a 10m-DEM terrain-clipped optical observation wedge polygon (UTM coords) from a Recon OP.

    Traces `n_rays` bearings across `[aim_az_deg - half_angle_deg, aim_az_deg + half_angle_deg]` and
    clips each ray at the first sustained 10m-DEM horizon crest that blocks a `tgt_h` vehicle,
    returning a closed UTM polygon starting/ending at `op_xy`.
    """
    ox, oy = float(op_xy[0]), float(op_xy[1])
    cache = get_master_10m_dem()
    angles_deg = np.linspace(aim_az_deg - half_angle_deg, aim_az_deg + half_angle_deg, int(n_rays), dtype=np.float64)
    # Compass azimuth (0=N, 90=E) -> math unit vector
    rads = np.radians(angles_deg)
    ux = np.sin(rads)
    uy = np.cos(rads)

    if cache is None:
        pts = [(ox, oy)] + [(ox + ux[i] * max_range_m, oy + uy[i] * max_range_m) for i in range(len(angles_deg))] + [(ox, oy)]
        return pts

    x0, inv_dx = float(cache["x0"]), 1.0 / float(cache["dx"])
    y0, inv_dy = float(cache["y0"]), 1.0 / float(cache["dy"])
    w_m1, h_m1 = cache["w"] - 1, cache["h"] - 1
    dem = cache["dem"]

    oc = int(np.clip(round((ox - x0) * inv_dx), 0, w_m1))
    orow = int(np.clip(round((oy - y0) * inv_dy), 0, h_m1))
    z_obs = float(dem[orow, oc]) + float(obs_h)

    dists = np.linspace(80.0, float(max_range_m), int(n_steps), dtype=np.float32)
    xs = ox + ux[:, None] * dists[None, :]
    ys = oy + uy[:, None] * dists[None, :]
    cols = np.clip(np.rint((xs - x0) * inv_dx).astype(np.int32), 0, w_m1)
    rows = np.clip(np.rint((ys - y0) * inv_dy).astype(np.int32), 0, h_m1)
    z_prof = dem[rows, cols]

    # Running horizon tangent angle along each ray
    tan_terr = (z_prof - np.float32(z_obs)) / dists[None, :]
    tan_tgt = (z_prof + np.float32(tgt_h) - np.float32(z_obs)) / dists[None, :]
    # Exclusive prefix maximum of terrain tangent prior to each step
    run_max = np.maximum.accumulate(tan_terr, axis=1)
    prev_max = np.concatenate([np.full((n_rays, 1), -1e9, dtype=np.float32), run_max[:, :-1]], axis=1)
    vis = tan_tgt >= (prev_max - np.float32(1e-4))

    # Contiguous optical wedge radius: walk outward until 3 consecutive occluded steps (~150m behind ridge)
    out_pts: list[tuple[float, float]] = [(ox, oy)]
    for ri in range(n_rays):
        v_row = vis[ri]
        last_vis_idx = 0
        consec_blocked = 0
        for si in range(n_steps):
            if v_row[si]:
                last_vis_idx = si
                consec_blocked = 0
            else:
                consec_blocked += 1
                if consec_blocked >= 3 and si >= 3:
                    break
        r_m = float(dists[last_vis_idx]) if (last_vis_idx > 0 or v_row[0]) else 120.0
        out_pts.append((round(ox + float(ux[ri]) * r_m, 1), round(oy + float(uy[ri]) * r_m, 1)))
    out_pts.append((ox, oy))
    return out_pts
