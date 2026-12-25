"""AB2-derived Dual-Mode (FAST / COVERED) A* Pathfinder and Reactive Survival SOP Engine.

Adapted from static REA inspection of ArmoredBrigade2.exe:
  - 0x4f3380: Route leg subdivision <= 3200.0 internal units (2000 m)
  - 0x5a83b0: 3x3 adjacent cover-seeking shift strictly exceeding current cover + 50% smoke screen
  - 0x5a7d30: 180-deg opposite-bearing fallback evasion vector + 5x5 passable repositioning
  - 0x5abbf0: 10-trial Monte Carlo recon infiltration requiring 0% enemy symmetric LOS
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Any, Sequence

import numpy as np

from ipb_compiler.tactics_engine.los_engine import BresenhamLOSEngine
from ipb_compiler.tactics_engine.mobility_grid import (
    _SLOPE_P90_LIMITS_DEG,
    DegradationState,
    MobilityClass,
    TacticalTerrainGrid,
    TileOccupancyGrid,
)

if TYPE_CHECKING:
    from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter

_DIAG = 1.41421


class PathMode(str, Enum):
    """AB2 movement routing regimes (FAST vs COVERED PATH)."""

    FAST = "FAST"
    COVERED = "COVERED"


@dataclass(frozen=True)
class PlannedRoute:
    """Computed route telemetry across the DEM with subdivided legs <= 2000 m."""

    mode: PathMode
    waypoints_xy: list[tuple[float, float]]
    total_length_m: float
    exposed_fraction: float
    mean_cover: float
    transit_min: float


def subdivide_route(pts_xy: list[tuple[float, float]], max_leg_m: float = 2000.0) -> list[tuple[float, float]]:
    """Split segments longer than max_leg_m (AB2 0x4f3380 3200-unit = 2000 m subdivision)."""
    if len(pts_xy) < 2:
        return list(pts_xy)
    out: list[tuple[float, float]] = [(round(float(pts_xy[0][0]), 1), round(float(pts_xy[0][1]), 1))]
    for (x0, y0), (x1, y1) in zip(pts_xy[:-1], pts_xy[1:]):
        dx, dy = float(x1) - float(x0), float(y1) - float(y0)
        d = math.hypot(dx, dy)
        if d < 1e-3:
            continue
        n = max(1, int(math.ceil(d / float(max_leg_m))))
        for k in range(1, n + 1):
            t = k / float(n)
            out.append((round(float(x0) + t * dx, 1), round(float(y0) + t * dy, 1)))
    return out


class DualModePathfinder:
    """Bounded 8-connected A* pathfinder implementing AB2 FAST vs COVERED movement modes."""

    def __init__(
        self,
        terrain: FortIrwinTerrainAdapter,
        grid: TacticalTerrainGrid,
        los: BresenhamLOSEngine,
    ) -> None:
        self._terrain = terrain
        self._grid = grid
        self._los = los
        self._slp_p90 = terrain.slope_grid("p90")
        self._road_dist = terrain.road_dist_grid()
        self._ny, self._nx = self._slp_p90.shape
        self._cs = float(terrain.cell_size_m)
        self._gx = terrain.grid_x
        self._gy = terrain.grid_y

    def _compute_threat_exposure_patch(
        self,
        r0: int,
        r1: int,
        c0: int,
        c1: int,
        threat_xy: tuple[float, float],
    ) -> np.ndarray:
        """Compute [0..1] enemy symmetric LOS exposure on the cropped bounding box."""
        rows = np.arange(r0, r1 + 1)
        cols = np.arange(c0, c1 + 1)
        rr, cc = np.meshgrid(rows, cols, indexing="ij")
        # Coarse 2x stride when bbox is large to keep < 8ms, then bilinearly or nearest-fill
        stride = 2 if (r1 - r0) * (c1 - c0) > 2500 else 1
        pts_xy = np.column_stack([
            self._gx[cc[::stride, ::stride].ravel()],
            self._gy[rr[::stride, ::stride].ravel()],
        ])
        los_vals = self._los.symmetric_los_batch(
            pts_xy,
            [threat_xy],
            obs_h=2.5,
            tgt_h=2.5,
            max_range_m=5500.0,
        )[:, 0]
        exp_coarse = (los_vals > 0.0).astype(np.float32).reshape(cc[::stride, ::stride].shape)
        if stride == 1:
            return exp_coarse
        full = np.repeat(np.repeat(exp_coarse, stride, axis=0), stride, axis=1)
        return full[: (r1 - r0 + 1), : (c1 - c0 + 1)]

    def find_route(
        self,
        start_xy: tuple[float, float],
        goal_xy: tuple[float, float],
        mobility_class: MobilityClass,
        mode: PathMode = PathMode.FAST,
        threat_xy: tuple[float, float] | None = None,
        degradation: DegradationState = DegradationState.NOMINAL,
        base_speed_kmh: float = 35.0,
        obstacle_polylines: Sequence[Sequence[tuple[float, float]]] | None = None,
    ) -> PlannedRoute:
        """Solve A* path from start_xy to goal_xy across padded bounding window."""
        sr_a, sc_a = self._terrain.xy_to_rc(float(start_xy[0]), float(start_xy[1]))
        gr_a, gc_a = self._terrain.xy_to_rc(float(goal_xy[0]), float(goal_xy[1]))
        sr, sc, gr, gc = int(sr_a), int(sc_a), int(gr_a), int(gc_a)

        pad_cells = max(15, int(round(3500.0 / self._cs)))
        r_min = max(0, min(sr, gr) - pad_cells)
        r_max = min(self._ny - 1, max(sr, gr) + pad_cells)
        c_min = max(0, min(sc, gc) - pad_cells)
        c_max = min(self._nx - 1, max(sc, gc) + pad_cells)

        slp_sub = self._slp_p90[r_min : r_max + 1, c_min : c_max + 1]
        road_sub = self._road_dist[r_min : r_max + 1, c_min : c_max + 1]
        cov_sub = self._grid.cover_grid[r_min : r_max + 1, c_min : c_max + 1]
        con_sub = self._grid.concealment_grid[r_min : r_max + 1, c_min : c_max + 1]

        slope_lim = _SLOPE_P90_LIMITS_DEG[mobility_class] * (0.85 if degradation == DegradationState.DEGRADED_1 else (0.70 if degradation == DegradationState.DEGRADED_2 else 1.0))
        # Soft impassable barrier on cliffs unless start/goal sit directly on one
        blocked = (slp_sub > max(slope_lim, 18.5)) & (slp_sub > 20.0)
        sr_l, sc_l = sr - r_min, sc - c_min
        gr_l, gc_l = gr - r_min, gc - c_min
        blocked[sr_l, sc_l] = False
        blocked[gr_l, gc_l] = False

        if threat_xy is not None:
            exp_sub = self._compute_threat_exposure_patch(r_min, r_max, c_min, c_max, threat_xy)
        else:
            exp_sub = np.zeros_like(slp_sub, dtype=np.float32)

        slp_pen = np.clip((slp_sub - 3.0) / 10.0, 0.0, 2.5)
        if mode == PathMode.FAST:
            cell_cost = np.where(
                blocked,
                1e5,
                (1.0 - 0.50 * np.exp(-road_sub / 250.0) + 0.45 * slp_pen),
            )
            min_cell_cost = 0.45
        else:
            cell_cost = np.where(
                blocked,
                1e5,
                np.maximum(
                    0.35,
                    1.0 + 1.85 * exp_sub - 0.50 * cov_sub - 0.40 * con_sub + 0.30 * slp_pen,
                ),
            )
            if obstacle_polylines:
                sub_gx = self._gx[c_min : c_max + 1]
                sub_gy = self._gy[r_min : r_max + 1]
                sxx, syy = np.meshgrid(sub_gx, sub_gy)
                obs_hit = np.zeros_like(sxx, dtype=bool)
                thresh_sq = 160.0 * 160.0
                for poly in obstacle_polylines:
                    if len(poly) < 2:
                        continue
                    for (ax_o, ay_o), (bx_o, by_o) in zip(poly[:-1], poly[1:]):
                        vx_o, vy_o = float(bx_o) - float(ax_o), float(by_o) - float(ay_o)
                        vlen_sq = vx_o * vx_o + vy_o * vy_o
                        if vlen_sq < 1e-6:
                            continue
                        t_proj = np.clip(((sxx - float(ax_o)) * vx_o + (syy - float(ay_o)) * vy_o) / vlen_sq, 0.0, 1.0)
                        dx_o = (float(ax_o) + t_proj * vx_o) - sxx
                        dy_o = (float(ay_o) + t_proj * vy_o) - syy
                        obs_hit |= (dx_o * dx_o + dy_o * dy_o) <= thresh_sq
                cell_cost = np.where(blocked, 1e5, cell_cost + np.where(obs_hit, 4.0, 0.0))
            min_cell_cost = 0.35

        cell_cost = np.where(slp_sub > slope_lim, cell_cost * 3.0, cell_cost)

        h_cells, w_cells = cell_cost.shape
        start_node = (sr_l, sc_l)
        goal_node = (gr_l, gc_l)

        neighbors = (
            (-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
            (-1, -1, _DIAG), (-1, 1, _DIAG), (1, -1, _DIAG), (1, 1, _DIAG),
        )

        def _heur(r: int, c: int) -> float:
            dr = abs(r - gr_l)
            dc = abs(c - gc_l)
            octile = max(dr, dc) + (_DIAG - 1.0) * min(dr, dc)
            return octile * min_cell_cost

        open_heap: list[tuple[float, float, tuple[int, int]]] = [(_heur(sr_l, sc_l), 0.0, start_node)]
        g_score: dict[tuple[int, int], float] = {start_node: 0.0}
        came_from: dict[tuple[int, int], tuple[int, int]] = {}
        closed: set[tuple[int, int]] = set()
        found = False

        while open_heap:
            _, cur_g, cur = heapq.heappop(open_heap)
            if cur in closed:
                continue
            if cur == goal_node:
                found = True
                break
            closed.add(cur)
            cr, cc = cur
            for dr, dc, step_w in neighbors:
                nr, nc = cr + dr, cc + dc
                if not (0 <= nr < h_cells and 0 <= nc < w_cells):
                    continue
                nxt = (nr, nc)
                if nxt in closed:
                    continue
                tent_g = cur_g + step_w * float(cell_cost[nr, nc])
                if tent_g < g_score.get(nxt, float("inf")):
                    g_score[nxt] = tent_g
                    came_from[nxt] = cur
                    heapq.heappush(open_heap, (tent_g + _heur(nr, nc), tent_g, nxt))

        if not found:
            pts = subdivide_route([start_xy, goal_xy], max_leg_m=2000.0)
            tot_m = math.hypot(goal_xy[0] - start_xy[0], goal_xy[1] - start_xy[1])
            return PlannedRoute(
                mode=mode,
                waypoints_xy=pts,
                total_length_m=round(tot_m, 1),
                exposed_fraction=float(exp_sub.mean()),
                mean_cover=float(cov_sub.mean()),
                transit_min=round((tot_m / 1000.0) / max(1.0, base_speed_kmh * degradation.factor) * 60.0, 1),
            )

        path_rc: list[tuple[int, int]] = []
        node = goal_node
        while node in came_from:
            path_rc.append(node)
            node = came_from[node]
        path_rc.append(start_node)
        path_rc.reverse()

        # Thin dense collinear steps while preserving turns, then subdivide strictly <= 2000 m legs
        raw_pts: list[tuple[float, float]] = [(float(start_xy[0]), float(start_xy[1]))]
        prev_dir: tuple[int, int] | None = None
        for idx in range(1, len(path_rc) - 1):
            r_cur, c_cur = path_rc[idx]
            r_prv, c_prv = path_rc[idx - 1]
            cur_dir = (r_cur - r_prv, c_cur - c_prv)
            px = float(self._gx[c_min + c_cur])
            py = float(self._gy[r_min + r_cur])
            if cur_dir != prev_dir or math.hypot(px - raw_pts[-1][0], py - raw_pts[-1][1]) >= 450.0:
                raw_pts.append((round(px, 1), round(py, 1)))
                prev_dir = cur_dir
        raw_pts.append((float(goal_xy[0]), float(goal_xy[1])))

        pts = subdivide_route(raw_pts, max_leg_m=2000.0)
        tot_m = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts[:-1], pts[1:]))
        cov_vals = [float(cov_sub[r, c]) for r, c in path_rc]
        exp_vals = [float(exp_sub[r, c]) for r, c in path_rc]
        eff_kmh = max(1.0, float(base_speed_kmh) * degradation.factor)

        return PlannedRoute(
            mode=mode,
            waypoints_xy=pts,
            total_length_m=round(tot_m, 1),
            exposed_fraction=round(sum(exp_vals) / max(1, len(exp_vals)), 3),
            mean_cover=round(sum(cov_vals) / max(1, len(cov_vals)), 3),
            transit_min=round((tot_m / 1000.0) / eff_kmh * 60.0, 1),
        )


class ReactiveSOPEngine:
    """Implements AB2 reactive survival SOPs: 3x3 seek-cover, 180-deg fallback evasion, recon infiltration."""

    def __init__(
        self,
        terrain: FortIrwinTerrainAdapter,
        grid: TacticalTerrainGrid,
        los: BresenhamLOSEngine,
        pathfinder: DualModePathfinder,
    ) -> None:
        self._terrain = terrain
        self._grid = grid
        self._los = los
        self._pf = pathfinder
        self._ny, self._nx = grid.cover_grid.shape
        self._gx = terrain.grid_x
        self._gy = terrain.grid_y

    def seek_cover_shift(
        self,
        unit_xy: tuple[float, float],
        mobility_class: MobilityClass,
        occupancy: TileOccupancyGrid | None = None,
        has_smoke: bool = True,
    ) -> dict[str, Any]:
        """3x3 adjacent cover shift strictly exceeding current cell cover (AB2 0x5a83b0)."""
        r0_a, c0_a = self._terrain.xy_to_rc(float(unit_xy[0]), float(unit_xy[1]))
        r0, c0 = int(r0_a), int(c0_a)
        cur_cov = float(self._grid.cover_grid[r0, c0])
        pass_mask = self._grid.passable_mask(mobility_class, require_road_connected=False)

        best_cov = cur_cov
        best_xy = (float(unit_xy[0]), float(unit_xy[1]))
        shifted = False

        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                rr, cc = r0 + dr, c0 + dc
                if not (0 <= rr < self._ny and 0 <= cc < self._nx):
                    continue
                if not bool(pass_mask[rr, cc]):
                    continue
                nx, ny = float(self._gx[cc]), float(self._gy[rr])
                if occupancy is not None and not occupancy.can_place(nx, ny, allow_xy=unit_xy):
                    continue
                cov_n = float(self._grid.cover_grid[rr, cc])
                if cov_n > best_cov + 1e-4:
                    best_cov = cov_n
                    best_xy = (round(nx, 1), round(ny, 1))
                    shifted = True

        return {
            "shifted": shifted,
            "from_xy": (round(float(unit_xy[0]), 1), round(float(unit_xy[1]), 1)),
            "to_xy": best_xy,
            "from_cover": round(cur_cov, 3),
            "to_cover": round(best_cov, 3),
            "smoke_pop_prob": 0.50 if (shifted and has_smoke) else 0.0,
        }

    def fallback_evasion_plan(
        self,
        unit_xy: tuple[float, float],
        threat_xy: tuple[float, float],
        mobility_class: MobilityClass,
        rear_bp_xy: tuple[float, float] | None = None,
        fallback_dist_m: float = 180.0,
    ) -> dict[str, Any]:
        """Compute (threat_bearing + 180) % 360 fallback azimuth + bounded displacement & covered withdrawal (0x5a7d30)."""
        ux, uy = float(unit_xy[0]), float(unit_xy[1])
        tx, ty = float(threat_xy[0]), float(threat_xy[1])
        dx, dy = tx - ux, ty - uy
        threat_az = (90.0 - math.degrees(math.atan2(dy, dx))) % 360.0 if (dx != 0.0 or dy != 0.0) else 270.0
        evade_az = (threat_az + 180.0) % 360.0

        xmin, ymin, xmax, ymax = self._terrain.bounds
        evade_rad = math.radians(90.0 - evade_az)
        raw_x = max(xmin + 100.0, min(xmax - 100.0, ux + math.cos(evade_rad) * float(fallback_dist_m)))
        raw_y = max(ymin + 100.0, min(ymax - 100.0, uy + math.sin(evade_rad) * float(fallback_dist_m)))

        # Snap to passable tile in 5x5 window around projected point preserving evasion direction
        r_p, c_p = self._terrain.xy_to_rc(raw_x, raw_y)
        pass_mask = self._grid.passable_mask(mobility_class, require_road_connected=False)
        best_xy = (round(raw_x, 1), round(raw_y, 1))
        best_sc = -1e9
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                rr, cc = int(r_p) + dr, int(c_p) + dc
                if not (0 <= rr < self._ny and 0 <= cc < self._nx) or not bool(pass_mask[rr, cc]):
                    continue
                px, py = float(self._gx[cc]), float(self._gy[rr])
                d_to = math.hypot(px - raw_x, py - raw_y)
                sc = float(self._grid.cover_grid[rr, cc]) - 0.002 * d_to
                if sc > best_sc:
                    best_sc = sc
                    best_xy = (round(px, 1), round(py, 1))

        route = None
        if rear_bp_xy is not None:
            route = self._pf.find_route(unit_xy, rear_bp_xy, mobility_class, mode=PathMode.COVERED, threat_xy=threat_xy)

        return {
            "threat_az_deg": round(threat_az, 1),
            "evade_az_deg": round(evade_az, 1),
            "evade_xy": best_xy,
            "covered_route": route,
        }

    def plan_recon_infiltration(
        self,
        search_bounds: tuple[float, float, float, float],
        enemy_xy_arr: Any,
        mobility_class: MobilityClass = MobilityClass.WHEELED,
        n_trials: int = 10,
        rng_seed: int = 42,
    ) -> dict[str, Any]:
        """N-trial Monte Carlo infiltration probe requiring 0% symmetric enemy LOS (AB2 0x5abbf0)."""
        bx0, by0, bx1, by1 = search_bounds
        gx, gy = self._gx, self._gy
        xx, yy = np.meshgrid(gx, gy)
        pass_mask = self._grid.passable_mask(mobility_class, require_road_connected=False)
        valid_mask = pass_mask & (xx >= bx0) & (xx <= bx1) & (yy >= by0) & (yy <= by1)
        idx = np.argwhere(valid_mask)
        if len(idx) == 0:
            return {"infiltrated": False, "x": None, "y": None, "trials": 0, "enemy_los_pct": 100.0}

        rng = np.random.default_rng(rng_seed)
        picks = rng.choice(len(idx), size=min(int(n_trials), len(idx)), replace=False)
        cand_xy = np.column_stack([gx[idx[picks, 1]], gy[idx[picks, 0]]])
        enemies = np.atleast_2d(np.asarray(enemy_xy_arr, dtype=np.float64))

        if len(enemies) == 0:
            return {
                "infiltrated": True,
                "x": round(float(cand_xy[0, 0]), 1),
                "y": round(float(cand_xy[0, 1]), 1),
                "trials": 1,
                "enemy_los_pct": 0.0,
            }

        los_mat = self._los.symmetric_los_batch(enemies, cand_xy, obs_h=2.5, tgt_h=2.0, max_range_m=4500.0)
        max_enemy_los = np.max(los_mat, axis=0)
        for t_i in range(len(cand_xy)):
            if float(max_enemy_los[t_i]) <= 0.0:
                return {
                    "infiltrated": True,
                    "x": round(float(cand_xy[t_i, 0]), 1),
                    "y": round(float(cand_xy[t_i, 1]), 1),
                    "trials": t_i + 1,
                    "enemy_los_pct": 0.0,
                }

        best_fallback = int(np.argmin(max_enemy_los))
        return {
            "infiltrated": False,
            "x": round(float(cand_xy[best_fallback, 0]), 1),
            "y": round(float(cand_xy[best_fallback, 1]), 1),
            "trials": len(cand_xy),
            "enemy_los_pct": round(float(max_enemy_los[best_fallback]), 1),
        }
