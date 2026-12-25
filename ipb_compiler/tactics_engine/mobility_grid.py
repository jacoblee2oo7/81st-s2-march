"""AB2-derived 4-layer mobility masks, slope vetoes, cover/concealment grids, and 30 m tile occupancy.

Adapted from static REA inspection of ArmoredBrigade2.exe:
  - 0x68f390: 4-mode passability evaluation grid check
  - 0x5afa50 / 0x638e60: per-tile boolean impassable Slope veto (+0xbc)
  - 0x68fed0: strict per-tile occupancy / stacking cap (< 3 total elements, 1 combat element)
  - 0x5a83b0 / 0x5b2d30: 0.75x / 0.50x degraded mobility states & cover (+0x23f4) vs concealment (+0x27f0)
"""

from __future__ import annotations

import math
from enum import Enum
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter


class MobilityClass(str, Enum):
    """Four-layer terrain passability classification matching AB2 units.xml & 0x68f390."""

    WHEELED = "WHEELED"
    TRACKED = "TRACKED"
    DISMOUNTED_INF = "DISMOUNTED_INF"
    AMPHIBIOUS = "AMPHIBIOUS"


class DegradationState(str, Enum):
    """Degraded off-road mobility multipliers (0x5a83b0, 0x5b2d30, 0x68f390 callers)."""

    NOMINAL = "NOMINAL"
    DEGRADED_1 = "DEGRADED_1"
    DEGRADED_2 = "DEGRADED_2"

    @property
    def factor(self) -> float:
        return _DEGRADATION_FACTORS[self]


_DEGRADATION_FACTORS: dict[DegradationState, float] = {
    DegradationState.NOMINAL: 1.0,
    DegradationState.DEGRADED_1: 0.75,
    DegradationState.DEGRADED_2: 0.50,
}

_SLOPE_P90_LIMITS_DEG: dict[MobilityClass, float] = {
    MobilityClass.WHEELED: 13.5,
    MobilityClass.TRACKED: 17.5,
    MobilityClass.DISMOUNTED_INF: 32.0,
    MobilityClass.AMPHIBIOUS: 14.5,
}

_DEGRADATION_SLOPE_TOLERANCE: dict[DegradationState, float] = {
    DegradationState.NOMINAL: 1.0,
    DegradationState.DEGRADED_1: 0.85,
    DegradationState.DEGRADED_2: 0.70,
}


def mobility_class_for_branch(branch_type: str, veh_class: str = "") -> MobilityClass:
    """Map IPB branch_type / vehicle class deterministically onto the 4 AB2 mobility classes."""
    vc = veh_class.upper()
    bt = branch_type.upper()
    if vc == "TANK" or bt in ("ARMOR", "MECH_IFV"):
        return MobilityClass.TRACKED
    if vc in ("INFANTRY", "DISMOUNT") or bt == "INFANTRY":
        return MobilityClass.DISMOUNTED_INF
    if vc in ("AMPHIB", "AMPHIBIOUS"):
        return MobilityClass.AMPHIBIOUS
    if vc in ("ARTY_SP", "MRL") and bt in ("ARTILLERY", "MRL"):
        return MobilityClass.TRACKED
    return MobilityClass.WHEELED


def effective_mobility(base_mobility: float, state: DegradationState = DegradationState.NOMINAL) -> float:
    """Apply AB2 1.0 / 0.75 / 0.50 mobility degradation multiplier."""
    return float(base_mobility) * state.factor


class TacticalTerrainGrid:
    """Precomputed 4-class passability, impassable-slope, cover, concealment, and defilade grids."""

    def __init__(self, terrain: FortIrwinTerrainAdapter) -> None:
        self._terrain = terrain
        self._elev = terrain.elev_grid().astype(np.float32)
        self._slp_mean = terrain.slope_grid("mean").astype(np.float32)
        self._slp_p90 = terrain.slope_grid("p90").astype(np.float32)
        self._tpi = terrain.tpi_grid().astype(np.float32)
        self._playa = terrain.playa_mask().astype(bool)
        self._relief = terrain.valley_relief_grid().astype(np.float32)
        self._road_dist = terrain.road_dist_grid().astype(np.float32)

        # Global hard cliff veto (AB2 map+0xbc impassable Slope equivalent for vehicles)
        self.global_vehicle_cliff_mask: np.ndarray = (self._slp_p90 > 20.0) | (self._slp_mean > 16.5)
        self.impassable_slope_mask: dict[MobilityClass, np.ndarray] = {
            mc: (self._slp_p90 > lim) for mc, lim in _SLOPE_P90_LIMITS_DEG.items()
        }

        # Precompute gradients for fast directional reverse-slope defilade queries
        cs = float(terrain.cell_size_m)
        # Note row y decreases downward (+y is north), so invert row derivative for +north component
        d_row, d_col = np.gradient(self._elev, cs, cs)
        self._grad_x = d_col.astype(np.float32)
        self._grad_y = (-d_row).astype(np.float32)

        self.cover_grid: np.ndarray = self._compute_cover_grid()
        self.concealment_grid: np.ndarray = self._compute_concealment_grid()
        self._passable_cache: dict[tuple[MobilityClass, DegradationState, bool], np.ndarray] = {}

    def _compute_cover_grid(self) -> np.ndarray:
        """Hard cover score in [0, 1] (AB2 terrain_defs+0x23f4): micro-relief draws/shoulders, zero on playas/cliffs."""
        slp = self._slp_mean
        tpi = self._tpi
        # Micro-terrain slope shoulder / gully bank curve peaking around 3-9 deg
        slp_score = np.clip((slp - 1.2) / 5.5, 0.0, 1.0) * np.clip((16.5 - slp) / 7.5, 0.0, 1.0)
        # Incised draws / saddles / moderate ridges provide fighting positions
        tpi_band = np.clip(1.0 - np.abs(tpi - 1.5) / 22.0, 0.0, 1.0)
        wash_bonus = np.where((tpi >= -14.0) & (tpi <= -1.5) & (slp >= 1.5) & (slp <= 11.0), 0.25, 0.0)
        relief_ok = np.clip((85.0 - self._relief) / 35.0, 0.0, 1.0)
        raw = (0.55 * slp_score + 0.30 * tpi_band + wash_bonus) * relief_ok
        raw = np.where(self._playa | (self._slp_p90 > 18.0), 0.0, raw)
        return np.clip(raw, 0.0, 1.0).astype(np.float32)

    def _compute_concealment_grid(self) -> np.ndarray:
        """Visual concealment score in [0, 1] (AB2 terrain_defs+0x27f0): wadis/negative-TPI & broken scrub, zero on playas."""
        tpi = self._tpi
        slp = self._slp_mean
        draw_conc = np.clip((-tpi) / 14.0, 0.0, 1.0)
        broken_conc = np.clip((slp - 2.0) / 8.0, 0.0, 0.85) * np.clip((18.0 - slp) / 8.0, 0.0, 1.0)
        road_dust = np.where(self._road_dist <= 90.0, 0.15, 0.0)
        raw = np.maximum(0.75 * draw_conc, 0.65 * broken_conc) - road_dust
        raw = np.where(self._playa | (self._slp_p90 > 20.0), 0.0, raw)
        return np.clip(raw, 0.0, 1.0).astype(np.float32)

    def passable_mask(
        self,
        mob_class: MobilityClass,
        state: DegradationState = DegradationState.NOMINAL,
        require_road_connected: bool = True,
    ) -> np.ndarray:
        """Return boolean passability mask matching AB2 4-class mobility + degradation + slope veto."""
        key = (mob_class, state, bool(require_road_connected))
        cached = self._passable_cache.get(key)
        if cached is not None:
            return cached

        base_lim = _SLOPE_P90_LIMITS_DEG[mob_class]
        tol = _DEGRADATION_SLOPE_TOLERANCE[state]
        eff_lim = base_lim * tol
        mask = self._slp_p90 <= eff_lim

        if mob_class != MobilityClass.DISMOUNTED_INF:
            mask &= ~self.global_vehicle_cliff_mask
            if require_road_connected:
                rc_lim = min(eff_lim, 16.0)
                mask &= self._terrain.road_connected_mask(rc_lim, mode="p90")

        self._passable_cache[key] = mask
        return mask

    def defilade_bonus_grid(self, threat_xy: tuple[float, float]) -> np.ndarray:
        """Score [0, 1] for reverse-slope orientation relative to threat_xy (AB2 0x5ac780 defilade proxy)."""
        gx, gy = self._terrain.grid_x, self._terrain.grid_y
        xx, yy = np.meshgrid(gx, gy)
        vx = float(threat_xy[0]) - xx
        vy = float(threat_xy[1]) - yy
        vn = np.maximum(1.0, np.hypot(vx, vy))
        ux, uy = vx / vn, vy / vn

        gnorm = np.hypot(self._grad_x, self._grad_y)
        # Positive when terrain slopes DOWN toward threat? Wait: elevation decreases away from ridge crest;
        # on the reverse slope behind a crest, gradient points UPWARD toward the ridge (same direction as threat!).
        # Wait: dot(grad_uphill, dir_to_threat) > 0 means rising crest is BETWEEN observer and threat -> reverse slope!
        dot_toward_threat = (self._grad_x * ux + self._grad_y * uy) / np.maximum(1e-4, gnorm)
        reverse_align = np.clip(dot_toward_threat, 0.0, 1.0)
        gentle_slope = np.clip((self._slp_mean - 1.5) / 4.5, 0.0, 1.0) * np.clip((14.0 - self._slp_mean) / 6.0, 0.0, 1.0)
        not_peak = np.clip((16.0 - self._tpi) / 14.0, 0.0, 1.0)
        return np.clip(reverse_align * gentle_slope * not_peak, 0.0, 1.0).astype(np.float32)


class TileOccupancyGrid:
    """Enforces AB2 30 m tile occupancy limits (max 1 combat vehicle, < 3 total elements per cell)."""

    def __init__(
        self,
        bounds: tuple[float, float, float, float],
        tile_size_m: float = 30.0,
        max_combat_per_tile: int = 1,
        max_total_per_tile: int = 2,
    ) -> None:
        self._xmin, self._ymin, self._xmax, self._ymax = bounds
        self._tile_size_m = float(tile_size_m)
        self._max_combat = int(max_combat_per_tile)
        self._max_total = int(max_total_per_tile)
        self._combat_counts: dict[tuple[int, int], int] = {}
        self._total_counts: dict[tuple[int, int], int] = {}

    def cell_key(self, x: float, y: float) -> tuple[int, int]:
        cx = int(math.floor((float(x) - self._xmin) / self._tile_size_m))
        cy = int(math.floor((float(y) - self._ymin) / self._tile_size_m))
        return (cx, cy)

    def tile_tag(self, x: float, y: float) -> str:
        cx, cy = self.cell_key(x, y)
        return f"T{cx}_{cy}"

    def can_place(
        self,
        x: float,
        y: float,
        is_combat: bool = True,
        allow_xy: tuple[float, float] | None = None,
    ) -> bool:
        key = self.cell_key(x, y)
        if allow_xy is not None and self.cell_key(*allow_xy) == key:
            return True
        if self._total_counts.get(key, 0) >= self._max_total:
            return False
        if is_combat and self._combat_counts.get(key, 0) >= self._max_combat:
            return False
        return True

    def reserve(self, x: float, y: float, is_combat: bool = True) -> tuple[int, int]:
        key = self.cell_key(x, y)
        self._total_counts[key] = self._total_counts.get(key, 0) + 1
        if is_combat:
            self._combat_counts[key] = self._combat_counts.get(key, 0) + 1
        return key

    def max_stacking(self) -> tuple[int, int]:
        """Return (max_combat_per_tile, max_total_per_tile) observed."""
        max_c = max(self._combat_counts.values(), default=0)
        max_t = max(self._total_counts.values(), default=0)
        return max_c, max_t
