"""AB2-derived Lexicographic Battle Position (BP) Overwatch & Vehicle Placement Solver.

Adapted from static REA inspection of ArmoredBrigade2.exe:
  - 0x5b2d30: Strict 6-level lexicographic priority cascade (LOS > 0 -> vantage -> cover
    -> concealment -> defilade -> anchor proximity) with overwatch 2x radius expansion
  - 0x7150a0: Bounded micro-repositioning maximizing symmetric LOS to target
  - 0x5a0180: Slope veto during initial combat element placement
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Sequence

import numpy as np

from ipb_compiler.tactics_engine.los_engine import BresenhamLOSEngine
from ipb_compiler.tactics_engine.micro_iv import (
    LIDAR_GROUP_RECON_DISMOUNT,
    LIDAR_GROUP_TRACKED_COMBAT,
    LIDAR_GROUP_WHEELED_SUPPORT,
    evaluate_indirect_mask_10m,
    evaluate_lidar_siting_batch,
    evaluate_micro_iv_batch,
    get_lidar_microterrain_cache,
    lidar_tier_at_xy,
    mountain_barrier_mask_10m,
)
from ipb_compiler.tactics_engine.mobility_grid import (
    _SLOPE_P90_LIMITS_DEG,
    DegradationState,
    MobilityClass,
    TacticalTerrainGrid,
    TileOccupancyGrid,
)

if TYPE_CHECKING:
    from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter


@dataclass(frozen=True)
class BPSelectionConfig:
    """Configuration for Lexicographic Battle Position search (0x5b2d30)."""

    search_radius_m: float = 900.0
    overwatch_double_radius: bool = True
    min_los_tier_pct: float = 35.0
    max_indirect_los_pct: float = 15.0
    is_indirect: bool = False
    is_sensor: bool = False
    require_road_connected: bool = True
    max_valley_relief_m: float = 75.0
    obs_h_m: float = 2.5
    tgt_h_m: float = 2.0
    max_range_m: float = 4500.0
    indirect_mask_range_m: float = 12000.0
    micro_iv_enabled: bool = True
    parent_anchor_xy: tuple[float, float] | None = None
    max_barrier_rise_m: float = 125.0
    strict_barrier: bool = False
    top_pre_k: int = 64
    degradation: DegradationState = DegradationState.NOMINAL
    platform_group: str = ""


@dataclass(frozen=True)
class BPCandidateResult:
    """Winning Battle Position candidate with decoupled telemetry."""

    x: float
    y: float
    ea_los_pct: float
    cover_score: float
    concealment_score: float
    defilade_score: float
    vantage_tier: int
    dist_from_anchor_m: float
    tier_tuple: tuple[Any, ...]
    iv_tier: int = 0
    iv_rear_los_pct: float = 100.0
    hull_down_class: str = "BLIND_DEFILADE"
    javelin_crest: bool = False
    hide_dist_m: float = 0.0
    turret_los_pct: float = 0.0
    hull_los_pct: float = 0.0
    lidar_tier: int = 2
    lidar_surface_class: int = 1


def _resolve_lidar_platform_group(
    platform_group: str,
    mobility_class: MobilityClass,
    is_indirect: bool,
    is_sensor: bool,
) -> str:
    if platform_group:
        return platform_group
    if is_indirect:
        return LIDAR_GROUP_WHEELED_SUPPORT
    if mobility_class == MobilityClass.DISMOUNTED_INF:
        return LIDAR_GROUP_RECON_DISMOUNT
    if is_sensor and mobility_class == MobilityClass.WHEELED:
        return LIDAR_GROUP_RECON_DISMOUNT
    if mobility_class == MobilityClass.TRACKED:
        return LIDAR_GROUP_TRACKED_COMBAT
    return LIDAR_GROUP_WHEELED_SUPPORT


class LexicographicBPSolver:
    """Solves subunit Battle Positions and individual vehicle slots via AB2's lexicographic priority."""

    def __init__(
        self,
        terrain: FortIrwinTerrainAdapter,
        grid: TacticalTerrainGrid,
        los: BresenhamLOSEngine,
    ) -> None:
        self._terrain = terrain
        self._grid = grid
        self._los = los
        self._gx = terrain.grid_x
        self._gy = terrain.grid_y
        self._xx, self._yy = np.meshgrid(self._gx, self._gy)
        self._slp_mean = terrain.slope_grid("mean")
        self._slp_p90 = terrain.slope_grid("p90")
        self._tpi = terrain.tpi_grid()
        self._relief = terrain.valley_relief_grid()
        self._road_dist = terrain.road_dist_grid()
        self._defilade_cache: dict[tuple[int, int], np.ndarray] = {}

    def _get_defilade_grid(self, threat_xy: tuple[float, float]) -> np.ndarray:
        key = (int(round(threat_xy[0] / 50.0)), int(round(threat_xy[1] / 50.0)))
        cached = self._defilade_cache.get(key)
        if cached is None:
            cached = self._grid.defilade_bonus_grid(threat_xy)
            self._defilade_cache[key] = cached
        return cached

    def select_best_bp(
        self,
        anchor_xy: tuple[float, float],
        target_xy_arr: Any,
        mobility_class: MobilityClass,
        config: BPSelectionConfig = BPSelectionConfig(),
        extra_valid_mask: np.ndarray | None = None,
        occupancy: TileOccupancyGrid | None = None,
        threat_xy: tuple[float, float] | None = None,
    ) -> BPCandidateResult | None:
        """Select optimal Battle Position around anchor_xy using AB2 6-level lexicographic ranking."""
        ax, ay = float(anchor_xy[0]), float(anchor_xy[1])
        xmin, ymin, xmax, ymax = self._terrain.bounds
        eff_radius = float(config.search_radius_m) * (
            2.0 if (config.overwatch_double_radius and not config.is_indirect) else 1.0
        )

        dist_field = np.hypot(self._xx - ax, self._yy - ay)
        mask = (
            (dist_field <= eff_radius)
            & (self._xx >= xmin + 240.0)
            & (self._xx <= xmax - 240.0)
            & (self._yy >= ymin + 240.0)
            & (self._yy <= ymax - 240.0)
        )
        mask &= self._grid.passable_mask(
            mobility_class,
            state=config.degradation,
            require_road_connected=config.require_road_connected and not config.is_sensor,
        )
        if not config.is_sensor:
            mask &= (self._relief <= float(config.max_valley_relief_m)) | (self._road_dist <= 200.0)
        if extra_valid_mask is not None:
            mask &= extra_valid_mask

        c_idx = np.argwhere(mask)
        if len(c_idx) == 0:
            return None

        if occupancy is not None:
            keep = [
                k for k in range(len(c_idx))
                if occupancy.can_place(
                    float(self._gx[c_idx[k, 1]]),
                    float(self._gy[c_idx[k, 0]]),
                    is_combat=not config.is_indirect,
                )
            ]
            if not keep:
                return None
            c_idx = c_idx[keep]

        c_xy = np.column_stack([self._gx[c_idx[:, 1]], self._gy[c_idx[:, 0]]])
        # Guard against flank BPs jumping across impassable mountain massifs away from BN HQ
        if config.parent_anchor_xy is not None and not config.is_sensor and len(c_xy) > 0:
            no_barrier = mountain_barrier_mask_10m(
                config.parent_anchor_xy, c_xy, max_rise_m=config.max_barrier_rise_m,
            )
            if np.any(no_barrier):
                c_idx = c_idx[no_barrier]
                c_xy = c_xy[no_barrier]
            elif config.strict_barrier:
                return None

        tgts = np.atleast_2d(np.asarray(target_xy_arr, dtype=np.float64))
        if threat_xy is None and len(tgts) > 0:
            threat_xy = (float(np.mean(tgts[:, 0])), float(np.mean(tgts[:, 1])))
        if threat_xy is not None:
            def_grid = self._get_defilade_grid(threat_xy)
            c_def = def_grid[c_idx[:, 0], c_idx[:, 1]]
        else:
            c_def = np.zeros(len(c_idx), dtype=np.float32)

        c_dist = np.hypot(c_xy[:, 0] - ax, c_xy[:, 1] - ay)
        c_cover = self._grid.cover_grid[c_idx[:, 0], c_idx[:, 1]]
        c_conc = self._grid.concealment_grid[c_idx[:, 0], c_idx[:, 1]]
        c_tpi = self._tpi[c_idx[:, 0], c_idx[:, 1]]
        c_slp_m = self._slp_mean[c_idx[:, 0], c_idx[:, 1]]
        c_rel = self._relief[c_idx[:, 0], c_idx[:, 1]]

        eff_lidar_group = _resolve_lidar_platform_group(
            config.platform_group, mobility_class, config.is_indirect, config.is_sensor,
        )
        lidar_info = evaluate_lidar_siting_batch(c_xy, platform_group=eff_lidar_group)
        c_lidar_tier = lidar_info["lidar_tier"]
        c_lidar_sc = lidar_info["surface_class"]
        c_lidar_pen = lidar_info["lidar_penalty"]
        c_scar_bonus = lidar_info["scar_tie_bonus"]

        # Pre-trim preserving reverse-slope / defilade IV crest & LiDAR-firm shelves before LOS batch
        if len(c_idx) > int(config.top_pre_k):
            lidar_pre_pen = 0.85 * np.minimum(c_lidar_pen, np.float32(15.0))
            if config.is_indirect:
                pre_sc = (
                    -0.55 * (c_dist / 1000.0)
                    + 0.10 * np.clip(-c_tpi, 0.0, 24.0)
                    + 0.65 * c_def
                    + 0.50 * c_cover
                    - 0.15 * c_slp_m
                    - lidar_pre_pen
                    + c_scar_bonus
                )
            else:
                v_bonus = np.where((c_tpi >= 1.5) & (c_tpi <= 18.0) & (c_slp_m >= 1.8) & (c_slp_m <= 9.5), 0.85, 0.0)
                pre_sc = (
                    -0.48 * (c_dist / 1000.0)
                    + v_bonus
                    + 0.90 * c_def
                    + 0.55 * c_cover
                    + 0.30 * c_conc
                    - lidar_pre_pen
                    + c_scar_bonus
                )
            top_i = np.argsort(pre_sc)[::-1][: int(config.top_pre_k)]
            c_idx = c_idx[top_i]
            c_xy = c_xy[top_i]
            c_dist = c_dist[top_i]
            c_cover = c_cover[top_i]
            c_conc = c_conc[top_i]
            c_def = c_def[top_i]
            c_tpi = c_tpi[top_i]
            c_slp_m = c_slp_m[top_i]
            c_rel = c_rel[top_i]
            c_lidar_tier = c_lidar_tier[top_i]
            c_lidar_sc = c_lidar_sc[top_i]
            c_scar_bonus = c_scar_bonus[top_i]

        los_mat = self._los.symmetric_los_batch(
            c_xy,
            tgts,
            obs_h=config.obs_h_m,
            tgt_h=config.tgt_h_m,
            max_range_m=config.max_range_m,
        )
        ea_los = np.mean(los_mat, axis=1)

        n_cand = len(c_xy)
        if config.micro_iv_enabled and n_cand > 0 and len(tgts) > 0:
            if config.is_indirect:
                ind_los_10m = evaluate_indirect_mask_10m(
                    c_xy, tgts, obs_h=max(config.obs_h_m, 2.8), tgt_h=max(config.tgt_h_m, 2.0),
                    max_range_m=config.indirect_mask_range_m,
                )
                iv_tiers = np.zeros(n_cand, dtype=np.int32)
                iv_rear_los = ind_los_10m
                hd_classes = np.where(ind_los_10m <= 5.0, "BLIND_DEFILADE", "EXPOSED_FORWARD_SLOPE")
                jav_crests = np.zeros(n_cand, dtype=bool)
                hide_dists = np.zeros(n_cand, dtype=np.float32)
                turret_los_arr = ind_los_10m
                hull_los_arr = ind_los_10m
                ea_los_eff = np.maximum(ea_los, ind_los_10m)
            else:
                iv_info = evaluate_micro_iv_batch(
                    c_xy, tgts, obs_h=config.obs_h_m, tgt_h=config.tgt_h_m, max_range_m=config.max_range_m,
                )
                iv_tiers = iv_info["iv_tier"]
                iv_rear_los = iv_info["rear_los_10m"]
                hd_classes = iv_info["hull_down_class"]
                jav_crests = iv_info["javelin_crest"]
                hide_dists = iv_info["hide_dist_m"]
                turret_los_arr = iv_info["turret_los_pct"]
                hull_los_arr = iv_info["hull_los_pct"]
                ea_los_eff = np.maximum(ea_los, iv_info["ea_los_10m"])
        else:
            iv_tiers = np.zeros(n_cand, dtype=np.int32)
            iv_rear_los = np.full(n_cand, 100.0, dtype=np.float32)
            hd_classes = np.full(n_cand, "BLIND_DEFILADE", dtype="<U28")
            jav_crests = np.zeros(n_cand, dtype=bool)
            hide_dists = np.zeros(n_cand, dtype=np.float32)
            turret_los_arr = ea_los.astype(np.float32)
            hull_los_arr = ea_los.astype(np.float32)
            ea_los_eff = ea_los

        best_k = 0
        best_tuple: tuple[Any, ...] = (-999,)
        best_vantage = 0

        for k in range(len(c_idx)):
            los_v = float(ea_los_eff[k])
            cov_v = float(c_cover[k])
            con_v = float(c_conc[k])
            def_v = float(c_def[k])
            tpi_v = float(c_tpi[k])
            slp_v = float(c_slp_m[k])
            rel_v = float(c_rel[k])
            dist_v = float(c_dist[k])
            iv_t = int(iv_tiers[k])
            hd_cls_k = str(hd_classes[k])
            lidar_t = int(c_lidar_tier[k])
            scar_b = float(c_scar_bonus[k])

            if config.is_sensor:
                is_keyhole = (2.0 <= tpi_v <= 24.0) and (2.5 <= slp_v <= 12.0)
                is_shoulder = (0.0 <= tpi_v <= 26.0)
            else:
                is_keyhole = (2.0 <= tpi_v <= 18.0) and (2.0 <= slp_v <= 8.5) and (rel_v <= 65.0)
                is_shoulder = (0.0 <= tpi_v <= 22.0) and (rel_v <= 75.0)
            vantage_tier = 2 if is_keyhole else (1 if is_shoulder else 0)

            cov_b = round(cov_v, 1)
            con_b = round(con_v, 1)
            def_flag = int(def_v >= 0.45)

            if config.is_indirect:
                masked_tier = 2 if los_v <= 5.0 else (1 if los_v <= float(config.max_indirect_los_pct) else 0)
                neg_tpi_b = round(float(np.clip(-tpi_v / 10.0, -1.0, 2.5)), 1)
                tier = (masked_tier, lidar_t, def_flag, cov_b, con_b, neg_tpi_b, -dist_v + 1200.0 * scar_b)
            else:
                if los_v >= float(config.min_los_tier_pct):
                    los_tier = 2
                elif los_v > 0.0:
                    los_tier = 1
                else:
                    los_tier = 0
                # Elevate 6-band TRUE_HULL_DOWN & 15-40m turret-down hide pockets inside equal iv_tier
                hd_sub = (
                    2 if hd_cls_k == "TRUE_HULL_DOWN"
                    else (1 if hd_cls_k in ("TURRET_DOWN_HIDE_15_40M", "DISMOUNT_JAVELIN_CREST") else 0)
                )
                lidar_safe = 1 if lidar_t >= 1 else 0
                tier = (
                    los_tier,
                    lidar_safe,
                    iv_t,
                    lidar_t,
                    hd_sub,
                    vantage_tier,
                    def_flag,
                    cov_b,
                    con_b,
                    -dist_v + 1200.0 * scar_b,
                )

            if tier > best_tuple:
                best_tuple = tier
                best_k = k
                best_vantage = vantage_tier

        return BPCandidateResult(
            x=round(float(c_xy[best_k, 0]), 1),
            y=round(float(c_xy[best_k, 1]), 1),
            ea_los_pct=round(float(ea_los_eff[best_k]), 1),
            cover_score=round(float(c_cover[best_k]), 3),
            concealment_score=round(float(c_conc[best_k]), 3),
            defilade_score=round(float(c_def[best_k]), 3),
            vantage_tier=best_vantage,
            dist_from_anchor_m=round(float(c_dist[best_k]), 1),
            tier_tuple=best_tuple,
            iv_tier=int(iv_tiers[best_k]),
            iv_rear_los_pct=round(float(iv_rear_los[best_k]), 1),
            hull_down_class=str(hd_classes[best_k]),
            javelin_crest=bool(jav_crests[best_k]),
            hide_dist_m=round(float(hide_dists[best_k]), 1),
            turret_los_pct=round(float(turret_los_arr[best_k]), 1),
            hull_los_pct=round(float(hull_los_arr[best_k]), 1),
            lidar_tier=int(c_lidar_tier[best_k]),
            lidar_surface_class=int(c_lidar_sc[best_k]),
        )

    def select_vehicle_position(
        self,
        ideal_xy: tuple[float, float],
        target_xy_arr: Any,
        mobility_class: MobilityClass,
        max_slope_deg: float,
        sub_slope_limit_deg: float,
        occupancy: TileOccupancyGrid,
        existing_parent_xy: Sequence[tuple[float, float]],
        existing_other_xy: Sequence[tuple[float, float]],
        min_intra_m: float = 48.0,
        min_inter_bn_m: float = 380.0,
        is_indirect: bool = False,
        is_small_sensor: bool = False,
        require_road_connected: bool = True,
        max_relief_m: float = 75.0,
        platform_group: str = "",
    ) -> tuple[float, float, float, float, float]:
        """Place individual vehicle without cliff fallbacks, enforcing 30m tile cap, spacing & LiDAR VRM safety.

        Returns (x, y, slope_mean_deg, cover_score, ea_los_pct).
        """
        xmin, ymin, xmax, ymax = self._terrain.bounds
        vx0 = max(xmin + 105.0, min(xmax - 105.0, float(ideal_xy[0])))
        vy0 = max(ymin + 105.0, min(ymax - 105.0, float(ideal_xy[1])))
        eff_lidar_group = _resolve_lidar_platform_group(
            platform_group, mobility_class, is_indirect, is_small_sensor,
        )
        lidar_cache = get_lidar_microterrain_cache()
        strict_lidar = (eff_lidar_group != LIDAR_GROUP_RECON_DISMOUNT) and (lidar_cache is not None)

        parent_arr = np.asarray(existing_parent_xy, dtype=np.float64) if existing_parent_xy else np.empty((0, 2))
        other_arr = np.asarray(existing_other_xy, dtype=np.float64) if existing_other_xy else np.empty((0, 2))

        rc_strict = self._grid.passable_mask(
            mobility_class,
            state=DegradationState.NOMINAL,
            require_road_connected=require_road_connected and not is_small_sensor,
        )
        rc_relax = self._grid.passable_mask(
            mobility_class,
            state=DegradationState.NOMINAL,
            require_road_connected=False,
        )

        # AB2 hard slope limit per class (never allow 45 deg cliffs for ground vehicles)
        class_hard_cap = _SLOPE_P90_LIMITS_DEG[mobility_class]
        p90_strict = min(float(max_slope_deg), float(sub_slope_limit_deg)) + 1.0
        p90_relax = min(class_hard_cap, min(float(max_slope_deg), float(sub_slope_limit_deg)) + 2.5)
        p90_final = max(p90_relax, class_hard_cap if mobility_class != MobilityClass.DISMOUNTED_INF else 30.0)

        radii_base = (0.0, 55.0, 110.0, 175.0, 250.0, 340.0, 440.0, 540.0)
        radii_wide = (0.0, 55.0, 110.0, 175.0, 250.0, 340.0, 440.0, 540.0, 660.0, 780.0, 920.0)
        radii_emerg = (0.0, 110.0, 250.0, 440.0, 660.0, 920.0, 1180.0)

        # Stage definitions: (radii, p90_cap, mean_cap, relief_cap, pass_mask, check_relief, enforce_lidar_safe)
        stage1_mean_cap = float(sub_slope_limit_deg) if is_small_sensor else min(float(sub_slope_limit_deg), 11.5)
        stages = [
            (radii_base, p90_strict, stage1_mean_cap, max_relief_m, rc_strict, not is_small_sensor, strict_lidar),
            (radii_wide, p90_relax, float(sub_slope_limit_deg) + 2.5, max_relief_m + 12.0, rc_relax, not is_small_sensor, strict_lidar),
            (radii_emerg, p90_final, p90_final, max_relief_m + 25.0, rc_relax, False, False),
        ]

        ny, nx = self._slp_p90.shape
        dx_g = float(self._gx[1] - self._gx[0])
        dy_g = float(self._gy[1] - self._gy[0])
        is_combat = not is_indirect

        def _fits_spacing(cx: float, cy: float) -> bool:
            if not occupancy.can_place(cx, cy, is_combat=is_combat):
                return False
            if len(other_arr) > 0:
                d_other = np.hypot(other_arr[:, 0] - cx, other_arr[:, 1] - cy)
                if np.any(d_other < min_inter_bn_m):
                    return False
            if len(parent_arr) > 0:
                d_par = np.hypot(parent_arr[:, 0] - cx, parent_arr[:, 1] - cy)
                if np.any(d_par < min_intra_m):
                    return False
            return True

        angles = [math.radians(a * 30.0) for a in range(12)]
        tgts = np.atleast_2d(np.asarray(target_xy_arr, dtype=np.float64)) if target_xy_arr is not None else None

        for radii, p90_cap, mean_cap, rel_cap, pass_mask, chk_rel, enf_lidar in stages:
            for rad in radii:
                pts_ring = [(vx0, vy0)] if rad == 0.0 else [
                    (
                        max(xmin + 100.0, min(xmax - 100.0, vx0 + rad * math.cos(ang))),
                        max(ymin + 100.0, min(ymax - 100.0, vy0 + rad * math.sin(ang))),
                    )
                    for ang in angles
                ]
                valid_ring: list[tuple[float, float, float, float, float, int]] = []
                for cx_v, cy_v in pts_ring:
                    ix = max(0, min(nx - 1, int(round((cx_v - float(self._gx[0])) / dx_g))))
                    iy = max(0, min(ny - 1, int(round((cy_v - float(self._gy[0])) / dy_g))))
                    slp_m = float(self._slp_mean[iy, ix])
                    slp_p90 = float(self._slp_p90[iy, ix])
                    if slp_p90 > p90_cap or slp_m > mean_cap:
                        continue
                    if self._grid.global_vehicle_cliff_mask[iy, ix] and mobility_class != MobilityClass.DISMOUNTED_INF:
                        continue
                    if not bool(pass_mask[iy, ix]):
                        continue
                    if chk_rel and float(self._relief[iy, ix]) > rel_cap and float(self._road_dist[iy, ix]) > 200.0:
                        continue
                    lt_v = lidar_tier_at_xy(cx_v, cy_v, eff_lidar_group, lidar_cache)
                    if enf_lidar and lt_v == 0:
                        continue
                    if not _fits_spacing(cx_v, cy_v):
                        continue
                    valid_ring.append((
                        cx_v,
                        cy_v,
                        slp_m,
                        float(self._grid.cover_grid[iy, ix]),
                        float(self._grid.concealment_grid[iy, ix]),
                        lt_v,
                    ))

                if valid_ring:
                    if len(valid_ring) == 1 or tgts is None or len(tgts) == 0:
                        los_vals = [0.0] * len(valid_ring)
                    else:
                        cand_xy = np.asarray([(v[0], v[1]) for v in valid_ring], dtype=np.float64)
                        los_mat = self._los.symmetric_los_batch(cand_xy, tgts, obs_h=2.5, tgt_h=2.0, max_range_m=4500.0)
                        los_vals = [float(x) for x in np.mean(los_mat, axis=1)]

                    best_i = 0
                    best_key: tuple[Any, ...] = (-999,)
                    for i, (cx_v, cy_v, _, cov_v, con_v, lt_v) in enumerate(valid_ring):
                        lv = los_vals[i]
                        los_ok = (1 if lv <= 15.0 else 0) if is_indirect else (1 if lv > 0.0 else 0)
                        d_ideal = math.hypot(cx_v - vx0, cy_v - vy0)
                        lidar_safe_v = 1 if lt_v >= 1 else 0
                        key = (lidar_safe_v, los_ok, lt_v, round(cov_v, 1), round(con_v, 1), -d_ideal)
                        if key > best_key:
                            best_key = key
                            best_i = i

                    win = valid_ring[best_i]
                    occupancy.reserve(win[0], win[1], is_combat=is_combat)
                    return win[0], win[1], win[2], win[3], round(los_vals[best_i], 1)

        # Last-resort emergency search inside bounded radius <= 2200m strictly keeping slope <= class_hard_cap & occupancy
        slp_ok_mask = (self._slp_p90 <= p90_final) & ~self._grid.global_vehicle_cliff_mask
        idx_e = np.argwhere(slp_ok_mask & (np.hypot(self._xx - vx0, self._yy - vy0) <= 2200.0))
        if len(idx_e) > 0:
            pts_e = np.column_stack([self._gx[idx_e[:, 1]], self._gy[idx_e[:, 0]]])
            dists_e = np.hypot(pts_e[:, 0] - vx0, pts_e[:, 1] - vy0)
            lt_e = evaluate_lidar_siting_batch(pts_e, platform_group=eff_lidar_group, lidar_cache=lidar_cache)["lidar_tier"]
            order_e = np.lexsort((dists_e, -lt_e))
            for k in order_e:
                cx_v, cy_v = float(pts_e[k, 0]), float(pts_e[k, 1])
                if _fits_spacing(cx_v, cy_v):
                    ri, ci = int(idx_e[k, 0]), int(idx_e[k, 1])
                    occupancy.reserve(cx_v, cy_v, is_combat=is_combat)
                    return (
                        cx_v,
                        cy_v,
                        float(self._slp_mean[ri, ci]),
                        float(self._grid.cover_grid[ri, ci]),
                        0.0,
                    )

        # Absolute fallback if sector is degenerate
        iy0, ix0 = self._terrain.xy_to_rc(vx0, vy0)
        occupancy.reserve(vx0, vy0, is_combat=is_combat)
        return vx0, vy0, float(self._slp_mean[int(iy0), int(ix0)]), float(self._grid.cover_grid[int(iy0), int(ix0)]), 0.0
