"""AB2-derived Bidirectional 2D+3D Bresenham LOS, Altitude Sweep & Fire-Arc Engine.

Adapted from static REA inspection of ArmoredBrigade2.exe:
  - 0x5ff690: Two-stage 2D tile march (sqrt(2) diagonal scaling) + 3D elevation Bresenham ray from 100.0 budget
  - 0x600580 / 0x6006f0: Symmetric A->B and B->A average with 4000 m cap & range attenuation
  - 0x600ce0 / 0x5ae5e0: 4-tier LOS band classification (NO_LOS / <1% / 1..50% / >50%)
  - 0x5b86c0: Altitude sweep (8..50 m up to 8000 m) returning minimum clearing mast/UAS altitude
  - 0x5acfe0: [0..180 deg] normalized wraparound fire-arc containment check
"""

from __future__ import annotations

import math
from enum import Enum
from typing import TYPE_CHECKING, Any

import numpy as np

if TYPE_CHECKING:
    from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter

R_EFF_OPTICAL = (4.0 / 3.0) * 6371000.0
R_EFF_RF = 1.5 * 6371000.0
_DIAG_SCALE = 1.41421


class LOSBand(str, Enum):
    """Four UI/tactical LOS clarity bands recovered from 0x600ce0 / 0x5ae5e0."""

    NO_LOS = "NO_LOS"
    LT_1PCT = "LT_1PCT"
    PARTIAL = "PARTIAL"
    CLEAR = "CLEAR"


def classify_los(los_pct: float) -> LOSBand:
    """Map continuous [0, 100] LOS percentage to AB2's 4 bands."""
    if los_pct <= 0.0:
        return LOSBand.NO_LOS
    if los_pct < 1.0:
        return LOSBand.LT_1PCT
    if los_pct <= 50.0:
        return LOSBand.PARTIAL
    return LOSBand.CLEAR


def in_fire_arc(
    unit_xy: tuple[float, float],
    unit_az_deg: float,
    target_xy: tuple[float, float],
    primary_half_arc_deg: float,
    secondary_half_arc_deg: float = 0.0,
) -> bool:
    """Check whether target_xy lies within unit primary (or secondary) fire arc using [0..180] wraparound (0x5acfe0)."""
    dx = float(target_xy[0]) - float(unit_xy[0])
    dy = float(target_xy[1]) - float(unit_xy[1])
    if dx == 0.0 and dy == 0.0:
        return True
    tgt_az = (90.0 - math.degrees(math.atan2(dy, dx))) % 360.0
    diff = abs(tgt_az - (float(unit_az_deg) % 360.0))
    if diff > 180.0:
        diff = 360.0 - diff
    if diff <= float(primary_half_arc_deg):
        return True
    return secondary_half_arc_deg > 0.0 and diff <= float(secondary_half_arc_deg)


class BresenhamLOSEngine:
    """Symmetric 2D+3D Bresenham raymarcher & altitude sweep engine over FortIrwinTerrainAdapter."""

    def __init__(self, terrain: FortIrwinTerrainAdapter) -> None:
        self._terrain = terrain
        self._elev = terrain.elev_grid().astype(np.float64)
        self._slp = terrain.slope_grid("mean").astype(np.float64)
        self._tpi = terrain.tpi_grid().astype(np.float64)
        self._ny, self._nx = self._elev.shape
        self._cs = float(terrain.cell_size_m)
        # Scrub/wash micro-clutter attenuation per cell step (0 in flat desert, light in incised scrub washes)
        self._clutter_atten = np.where(
            (self._tpi < -3.0) & (self._slp >= 1.5),
            2.2 * (self._cs / 50.0),
            0.0,
        ).astype(np.float64)

    def _raymarch_cells(
        self,
        r0: int,
        c0: int,
        obs_h: float,
        r1: int,
        c1: int,
        tgt_h: float,
        attenuation_grid: np.ndarray | None = None,
        canopy_h_m: float = 1.5,
        is_rf: bool = False,
    ) -> float:
        """Exact integer 2D Bresenham walk + 3D elevation/canopy test from 100.0 initial LOS budget (0x5ff690)."""
        if r0 == r1 and c0 == c1:
            return 100.0
        dr = abs(r1 - r0)
        dc = abs(c1 - c0)
        sr = 1 if r0 < r1 else -1
        sc = 1 if c0 < c1 else -1

        steps: list[tuple[int, int, bool]] = []
        r, c = r0, c0
        if dc >= dr:
            err = dc // 2
            for _ in range(dc):
                diag = False
                c += sc
                err += dr
                if err >= dc:
                    err -= dc
                    r += sr
                    diag = True
                steps.append((r, c, diag))
        else:
            err = dr // 2
            for _ in range(dr):
                diag = False
                r += sr
                err += dc
                if err >= dr:
                    err -= dr
                    c += sc
                    diag = True
                steps.append((r, c, diag))

        n = len(steps)
        if n <= 1:
            return 100.0

        z0 = self._elev[r0, c0] + float(obs_h)
        z1 = self._elev[r1, c1] + float(tgt_h)
        dist_tot = math.hypot((c1 - c0) * self._cs, (r1 - r0) * self._cs)
        r_eff = R_EFF_RF if is_rf else R_EFF_OPTICAL
        rf_clear = 8.0 if is_rf else 0.0
        atten_arr = attenuation_grid if attenuation_grid is not None else self._clutter_atten

        los_budget = 100.0
        for idx in range(n - 1):
            rr, cc, diag = steps[idx]
            if not (0 <= rr < self._ny and 0 <= cc < self._nx):
                return 0.0
            t = (idx + 1) / float(n)
            d1 = t * dist_tot
            d2 = (1.0 - t) * dist_tot
            curv = (d1 * d2) / (2.0 * r_eff)
            z_ray = z0 + t * (z1 - z0) - curv - rf_clear
            z_ground = self._elev[rr, cc]
            if z_ray <= z_ground:
                return 0.0
            if z_ray <= z_ground + canopy_h_m:
                step_atten = float(atten_arr[rr, cc]) * (_DIAG_SCALE if diag else 1.0)
                los_budget -= step_atten
                if los_budget <= 0.0:
                    return 0.0
        return float(max(0.0, los_budget))

    def symmetric_los_pct(
        self,
        obs_xy: tuple[float, float],
        tgt_xy: tuple[float, float],
        obs_h: float = 2.5,
        tgt_h: float = 2.0,
        max_range_m: float = 4000.0,
        range_decay_per_km: float = 4.0,
        is_rf: bool = False,
    ) -> float:
        """Exact symmetric 0.5*(LOS_AB + LOS_BA) using AB2 2D Bresenham walk and range attenuation."""
        dx = float(tgt_xy[0]) - float(obs_xy[0])
        dy = float(tgt_xy[1]) - float(obs_xy[1])
        dist_m = math.hypot(dx, dy)
        if dist_m > float(max_range_m):
            return 0.0
        r0, c0 = self._terrain.xy_to_rc(float(obs_xy[0]), float(obs_xy[1]))
        r1, c1 = self._terrain.xy_to_rc(float(tgt_xy[0]), float(tgt_xy[1]))
        ri0, ci0, ri1, ci1 = int(r0), int(c0), int(r1), int(c1)

        ab = self._raymarch_cells(ri0, ci0, obs_h, ri1, ci1, tgt_h, is_rf=is_rf)
        ba = self._raymarch_cells(ri1, ci1, tgt_h, ri0, ci0, obs_h, is_rf=is_rf)
        avg = 0.5 * (ab + ba)
        if avg <= 0.0:
            return 0.0
        decayed = avg - float(range_decay_per_km) * (dist_m / 1000.0)
        return float(max(0.0, min(100.0, decayed)))

    def symmetric_los_batch(
        self,
        observers_xy: Any,
        targets_xy: Any,
        obs_h: float = 2.5,
        tgt_h: float = 2.0,
        max_range_m: float = 4000.0,
        range_decay_per_km: float = 4.0,
        canopy_h_m: float = 1.5,
        is_rf: bool = False,
    ) -> np.ndarray:
        """Vectorized symmetric LOS matrix (n_obs, n_tgt) in [0, 100] with exact cell-step density & curvature."""
        obs = np.atleast_2d(np.asarray(observers_xy, dtype=np.float64))
        tgts = np.atleast_2d(np.asarray(targets_xy, dtype=np.float64))
        n_obs, n_tgt = len(obs), len(tgts)
        if n_obs == 0 or n_tgt == 0:
            return np.zeros((n_obs, n_tgt), dtype=np.float32)

        xmin, _, _, ymax = self._terrain.bounds
        cs = self._cs
        r_eff = R_EFF_RF if is_rf else R_EFF_OPTICAL
        rf_clear = 8.0 if is_rf else 0.0

        orow, ocol = self._terrain.xy_to_rc(obs[:, 0], obs[:, 1])
        trow, tcol = self._terrain.xy_to_rc(tgts[:, 0], tgts[:, 1])
        z_obs = self._elev[orow, ocol] + float(obs_h)
        z_tgt = self._elev[trow, tcol] + float(tgt_h)

        # Guarantee at least ~1 sample per grid cell along rays up to max_range_m
        n_steps = max(12, min(96, int(math.ceil(float(max_range_m) / max(25.0, cs)))))
        ts_fwd = np.linspace(1.0 / (n_steps + 1), n_steps / (n_steps + 1), n_steps, dtype=np.float64)
        # Reversed parameter vector samples complementary cell roundings for A->B vs B->A symmetry
        ts_rev = 1.0 - ts_fwd

        out = np.zeros((n_obs, n_tgt), dtype=np.float32)
        batch = max(1, min(n_obs, 18000 // max(1, n_tgt)))
        for s in range(0, n_obs, batch):
            e = min(n_obs, s + batch)
            ox = obs[s:e, 0][:, None, None]
            oy = obs[s:e, 1][:, None, None]
            tx = tgts[:, 0][None, :, None]
            ty = tgts[:, 1][None, :, None]
            dx = tx - ox
            dy = ty - oy
            dist_tot = np.hypot(dx[:, :, 0], dy[:, :, 0])[:, :, None]

            zo = z_obs[s:e][:, None, None]
            zt = z_tgt[None, :, None]

            def _eval_dir(ts_vec: np.ndarray, sx: np.ndarray, sy: np.ndarray, dvx: np.ndarray, dvy: np.ndarray, zs: np.ndarray, ze: np.ndarray) -> np.ndarray:
                px = sx + ts_vec[None, None, :] * dvx
                py = sy + ts_vec[None, None, :] * dvy
                cols = np.clip(np.round((px - (xmin + 0.5 * cs)) / cs).astype(int), 0, self._nx - 1)
                rows = np.clip(np.round(((ymax - 0.5 * cs) - py) / cs).astype(int), 0, self._ny - 1)
                z_ter = self._elev[rows, cols]
                att = self._clutter_atten[rows, cols]
                d1 = ts_vec[None, None, :] * dist_tot
                d2 = (1.0 - ts_vec[None, None, :]) * dist_tot
                curv = (d1 * d2) / (2.0 * r_eff)
                z_ray = zs + ts_vec[None, None, :] * (ze - zs) - curv - rf_clear
                earth_block = np.any(z_ter >= z_ray, axis=2)
                canopy_hit = (z_ray > z_ter) & (z_ray <= z_ter + canopy_h_m)
                canopy_loss = np.sum(np.where(canopy_hit, att, 0.0), axis=2)
                score = np.where(earth_block, 0.0, np.maximum(0.0, 100.0 - canopy_loss))
                return score

            ab = _eval_dir(ts_fwd, ox, oy, dx, dy, zo, zt)
            ba = _eval_dir(ts_rev, tx, ty, -dx, -dy, zt, zo)
            sym = 0.5 * (ab + ba)
            d_mat = dist_tot[:, :, 0]
            in_rng = d_mat <= float(max_range_m)
            decayed = np.clip(sym - float(range_decay_per_km) * (d_mat / 1000.0), 0.0, 100.0)
            out[s:e, :] = np.where(in_rng & (sym > 0.0), decayed, 0.0).astype(np.float32)

        return out

    def min_clearing_altitude_m(
        self,
        obs_xy: tuple[float, float],
        tgt_xy: tuple[float, float],
        tgt_h: float = 2.0,
        min_alt_m: float = 8.0,
        max_alt_m: float = 50.0,
        step_m: float = 2.0,
        max_range_m: float = 8000.0,
        is_rf: bool = False,
    ) -> float | None:
        """Sweep observer mast/UAS altitude 8..50 m up to 8000 m returning minimum clearing height (0x5b86c0)."""
        dist_m = math.hypot(float(tgt_xy[0]) - float(obs_xy[0]), float(tgt_xy[1]) - float(obs_xy[1]))
        if dist_m > float(max_range_m):
            return None
        alt = float(min_alt_m)
        while alt <= float(max_alt_m) + 1e-6:
            los_val = self.symmetric_los_pct(
                obs_xy,
                tgt_xy,
                obs_h=alt,
                tgt_h=tgt_h,
                max_range_m=max_range_m,
                range_decay_per_km=2.0,
                is_rf=is_rf,
            )
            if los_val > 0.0:
                return round(alt, 1)
            alt += float(step_m)
        return None
