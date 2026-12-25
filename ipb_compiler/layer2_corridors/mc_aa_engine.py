"""Layer 2 Dual-Graph Trafficability, Mobility Corridors (MCs), and Ranked Avenues of Approach (AAs)."""

from __future__ import annotations

import math
from typing import Sequence

import networkx as nx
import numpy as np
from scipy.ndimage import distance_transform_edt, label, maximum_filter

from ipb_compiler.contracts import (
    AvenueOfApproach,
    BDEProfile,
    MobilityCorridor,
    TerrainQueryPort,
)


def classify_trafficability(
    terrain: TerrainQueryPort,
    profile: BDEProfile,
    allow_dismount: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """Classify 50m cells into GO(2)/SLOW_GO(1)/NO_GO(0) and compute continuous traversal cost."""
    slp = terrain.slope_grid("p90").astype(np.float64)
    road_dist = terrain.road_dist_grid().astype(np.float64)
    playa = terrain.playa_mask()
    tpi = terrain.tpi_grid().astype(np.float64)

    veh_lim = float(profile.max_slope_deg)
    upper_lim = float(profile.dismount_slope_deg) if allow_dismount else min(veh_lim + 5.0, veh_lim * 1.28)

    traff = np.zeros_like(slp, dtype=np.uint8)
    traff[(slp > veh_lim) & (slp <= upper_lim)] = 1
    traff[slp <= veh_lim] = 2

    # Base slope penalty: steep hills are expensive; gentle valleys are cheap
    cost = 1.0 + 0.08 * np.maximum(0.0, slp - 4.0) ** 1.6
    # Slow-go surcharge
    cost = np.where(traff == 1, cost * (2.2 if allow_dismount else 4.0), cost)
    # Near-cliff wall barrier
    cost = np.where(traff == 0, 1e6, cost)

    # Road speed affinity (stronger for road-tethered wheeled forces)
    road_w = 0.55 if profile.max_road_tether_m is not None else 0.18
    cost = cost * (1.0 - road_w * np.exp(-road_dist / 250.0))

    # For unarmored ISVs, wide open playas have zero concealment so slight micro-defilade / shoulder bias
    if profile.id.value == "BLUE_MBCT_ISV":
        cost = np.where(playa, cost * 1.18, cost)
        # Mild concealment bonus in gentle negative-TPI washes
        cost = np.where((traff == 2) & (tpi < -4.0), cost * 0.90, cost)

    return traff, np.maximum(0.25, cost).astype(np.float32)


def extract_mobility_corridors(
    terrain: TerrainQueryPort,
    profile: BDEProfile,
    allow_dismount: bool = False,
) -> list[MobilityCorridor]:
    """Identify BN MCs (>=1.5km), CO MCs (0.5-1.5km), and Chokepoints from EDT width."""
    traff, _ = classify_trafficability(terrain, profile, allow_dismount=allow_dismount)
    slp = terrain.slope_grid("p90")
    cs = terrain.cell_size_m
    gx = terrain.grid_x
    gy = terrain.grid_y

    navigable = traff >= 1
    half_w_m = distance_transform_edt(navigable) * cs
    full_w_m = 2.0 * half_w_m

    corridors: list[MobilityCorridor] = []
    labels_arr, n_comp = label(traff == 2, structure=np.ones((3, 3), dtype=int))
    cell_km2 = (cs * cs) / 1e6

    for comp_id in range(1, n_comp + 1):
        mask = labels_arr == comp_id
        n_px = int(mask.sum())
        area_km2 = n_px * cell_km2
        if area_km2 < 0.25:
            continue
        max_w = float(full_w_m[mask].max())
        min_w = float(np.percentile(full_w_m[mask], 10))
        if max_w >= 1500.0 and area_km2 >= 0.8:
            c_cls = "BN_MC"
        elif max_w >= 500.0:
            c_cls = "CO_MC"
        else:
            continue

        rs, cs_idx = np.where(mask)
        # Weight centroid slightly toward wide interior
        cx = float(gx[cs_idx].mean())
        cy = float(gy[rs].mean())
        corridors.append(
            MobilityCorridor(
                id=f"MC_{len(corridors)+1:02d}",
                corridor_class=c_cls,
                centroid_xy=(cx, cy),
                area_km2=round(area_km2, 2),
                min_width_m=round(min_w, 1),
                max_width_m=round(max_w, 1),
                mean_slope_deg=round(float(slp[mask].mean()), 2),
                p90_slope_deg=round(float(np.percentile(slp[mask], 90)), 2),
            )
        )

    # Detect topographic chokepoints: navigable cells pinched below 1400m flanked by steep high ground
    tpi = terrain.tpi_grid()
    flank_steep = maximum_filter((~navigable).astype(np.uint8), size=15) > 0
    pinch_mask = navigable & flank_steep & (full_w_m >= 180.0) & (full_w_m <= 1650.0) & (tpi < 40.0)
    # Exclude sector border margins
    ny, nx = navigable.shape
    pinch_mask[:12, :] = False
    pinch_mask[-12:, :] = False
    pinch_mask[:, :20] = False
    pinch_mask[:, -20:] = False

    p_labels, n_p = label(pinch_mask, structure=np.ones((3, 3), dtype=int))
    for pid in range(1, n_p + 1):
        m = p_labels == pid
        if m.sum() < 8:
            continue
        rs, cs_idx = np.where(m)
        w_vals = full_w_m[rs, cs_idx]
        idx_min = int(np.argmin(w_vals))
        cx = float(gx[cs_idx[idx_min]])
        cy = float(gy[rs[idx_min]])
        corridors.append(
            MobilityCorridor(
                id=f"CHOKE_{len(corridors)+1:02d}",
                corridor_class="CHOKEPOINT",
                centroid_xy=(cx, cy),
                area_km2=round(float(m.sum()) * cell_km2, 2),
                min_width_m=round(float(w_vals.min()), 1),
                max_width_m=round(float(w_vals.max()), 1),
                mean_slope_deg=round(float(slp[m].mean()), 2),
                p90_slope_deg=round(float(np.percentile(slp[m], 90)), 2),
            )
        )

    # Sort BN/CO by area desc, then Chokes
    corridors.sort(key=lambda c: (c.corridor_class == "CHOKEPOINT", -c.area_km2))
    return corridors


def _smooth_polyline(pts: list[tuple[float, float]], iters: int = 2) -> list[tuple[float, float]]:
    if len(pts) <= 3:
        return pts
    arr = np.asarray(pts, dtype=np.float64)
    for _ in range(iters):
        nxt = arr.copy()
        nxt[1:-1] = 0.25 * arr[:-2] + 0.50 * arr[1:-1] + 0.25 * arr[2:]
        arr = nxt
    return [(round(float(x), 1), round(float(y), 1)) for x, y in arr]


def _resample_polyline(pts: list[tuple[float, float]], max_pts: int = 18) -> tuple[tuple[float, float], ...]:
    if len(pts) <= max_pts:
        return tuple((round(x, 1), round(y, 1)) for x, y in pts)
    idxs = np.linspace(0, len(pts) - 1, max_pts).round().astype(int)
    return tuple((round(pts[i][0], 1), round(pts[i][1], 1)) for i in idxs)


def consolidate_avenues_of_approach(
    terrain: TerrainQueryPort,
    profile: BDEProfile,
    corridor_specs: Sequence[tuple[str, tuple[float, float], tuple[float, float]]],
    repulsion_m: float = 2400.0,
    allow_dismount: bool = False,
) -> list[AvenueOfApproach]:
    """Stitch ranked Avenues of Approach across the weighted L1-L2 MC graph.

    corridor_specs: sequence of (aa_name, start_xy, goal_xy).
    Uses a 150m super-grid (stride 3 of 50m cells) 8-connected Dijkstra graph with
    iterative spatial repulsion so adjacent BNs consolidate distinct parallel corridors.
    """
    traff, cost_50 = classify_trafficability(terrain, profile, allow_dismount=allow_dismount)
    slp_50 = terrain.slope_grid("p90")
    road_50 = terrain.road_dist_grid()
    playa_50 = terrain.playa_mask()
    navigable_50 = traff >= 1
    full_w_50 = 2.0 * distance_transform_edt(navigable_50) * terrain.cell_size_m

    stride = 3
    cs_coarse = terrain.cell_size_m * stride  # 150m
    gx_c = terrain.grid_x[::stride]
    gy_c = terrain.grid_y[::stride]
    cost_c = cost_50[::stride, ::stride].astype(np.float64).copy()
    traff_c = traff[::stride, ::stride]
    ny_c, nx_c = cost_c.shape

    xx_c, yy_c = np.meshgrid(gx_c, gy_c)

    def _nearest_navigable(x: float, y: float) -> tuple[int, int]:
        d2 = (xx_c - x) ** 2 + (yy_c - y) ** 2 + np.where(traff_c == 0, 1e14, 0.0)
        flat = int(np.argmin(d2))
        return flat // nx_c, flat % nx_c

    def _build_graph(eff_cost: np.ndarray) -> nx.Graph:
        g = nx.Graph()
        # Add 8-connected edges between non-cliff cells
        dirs = [
            (-1, 0, cs_coarse),
            (1, 0, cs_coarse),
            (0, -1, cs_coarse),
            (0, 1, cs_coarse),
            (-1, -1, cs_coarse * math.sqrt(2.0)),
            (-1, 1, cs_coarse * math.sqrt(2.0)),
            (1, -1, cs_coarse * math.sqrt(2.0)),
            (1, 1, cs_coarse * math.sqrt(2.0)),
        ]
        rows_valid, cols_valid = np.where(traff_c >= 0)
        # Skip NO_GO cells unless needed for emergency bridge (huge cost already prevents normal traversal)
        for r in range(ny_c):
            for c in range(nx_c):
                c1 = eff_cost[r, c]
                if traff_c[r, c] == 0:
                    continue
                u = (r, c)
                for dr, dc, step_m in dirs:
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < ny_c and 0 <= nc < nx_c and traff_c[nr, nc] > 0:
                        if (dr > 0) or (dr == 0 and dc > 0):
                            w = step_m * 0.5 * (c1 + eff_cost[nr, nc])
                            g.add_edge(u, (nr, nc), weight=float(w))
        return g

    eff_cost = cost_c.copy()
    raw_aas: list[AvenueOfApproach] = []

    for idx, (aa_name, start_xy, goal_xy) in enumerate(corridor_specs):
        graph = _build_graph(eff_cost)
        sr, sc = _nearest_navigable(*start_xy)
        gr, gc = _nearest_navigable(*goal_xy)
        try:
            node_path = nx.shortest_path(graph, source=(sr, sc), target=(gr, gc), weight="weight")
        except nx.NetworkXNoPath:
            # Straight fallback only if disconnected by perimeter cliffs
            node_path = [(sr, sc), (gr, gc)]

        pts = [(float(gx_c[c]), float(gy_c[r])) for r, c in node_path]
        pts[0] = (float(start_xy[0]), float(start_xy[1]))
        pts[-1] = (float(goal_xy[0]), float(goal_xy[1]))
        pts = _smooth_polyline(pts, iters=2)
        waypoints = _resample_polyline(pts, max_pts=18)

        # Evaluate physical metrics along exact 50m cells under smoothed path
        segs = np.diff(np.asarray(waypoints), axis=0)
        length_km = float(np.hypot(segs[:, 0], segs[:, 1]).sum() / 1000.0)

        xmin, _, _, ymax = terrain.bounds
        p_arr = np.asarray(pts)
        cols50 = np.clip(np.round((p_arr[:, 0] - (xmin + 0.5 * terrain.cell_size_m)) / terrain.cell_size_m).astype(int), 0, terrain.grid_x.size - 1)
        rows50 = np.clip(np.round(((ymax - 0.5 * terrain.cell_size_m) - p_arr[:, 1]) / terrain.cell_size_m).astype(int), 0, terrain.grid_y.size - 1)

        slp_vals = slp_50[rows50, cols50]
        w_vals = full_w_50[rows50, cols50]
        road_vals = road_50[rows50, cols50]
        playa_vals = playa_50[rows50, cols50]
        cost_vals = cost_50[rows50, cols50]

        # Chokepoints = local minima of width along interior 20%..80% below 2200m
        chokes: list[tuple[float, float]] = []
        n_w = len(w_vals)
        i0, i1 = max(2, int(0.18 * n_w)), min(n_w - 2, int(0.86 * n_w))
        if i1 > i0:
            sub_idx = i0 + int(np.argmin(w_vals[i0:i1]))
            chokes.append((round(float(p_arr[sub_idx, 0]), 1), round(float(p_arr[sub_idx, 1]), 1)))

        conceal = float(1.0 - 0.5 * np.mean(playa_vals))
        road_frac = float(np.mean(road_vals <= 450.0))

        raw_aas.append(
            AvenueOfApproach(
                id=f"AA_{idx+1}",
                name=aa_name,
                force_id=profile.id,
                rank=idx + 1,
                waypoints_xy=waypoints,
                length_km=round(length_km, 2),
                mean_cost=round(float(np.mean(cost_vals)), 3),
                slope_p90_deg=round(float(np.percentile(slp_vals, 90)), 2),
                min_width_m=round(float(np.min(w_vals)), 1),
                concealment_score=round(conceal, 2),
                chokepoints_xy=tuple(chokes),
                road_overlap_frac=round(road_frac, 2),
            )
        )

        # Apply spatial repulsion along interior 15%..85% so next AA finds a distinct corridor
        if len(node_path) > 4:
            lo = max(1, int(0.15 * len(node_path)))
            hi = min(len(node_path) - 1, int(0.85 * len(node_path)))
            rep_pts = np.asarray([(gx_c[c], gy_c[r]) for r, c in node_path[lo:hi]])
            # Vectorized squared distance to rep_pts
            d2_min = np.min(
                (xx_c[:, :, None] - rep_pts[None, None, :, 0]) ** 2
                + (yy_c[:, :, None] - rep_pts[None, None, :, 1]) ** 2,
                axis=2,
            )
            rep_factor = 1.0 + 3.2 * np.exp(-0.5 * d2_min / (repulsion_m ** 2))
            eff_cost = eff_cost * rep_factor

    # Rank AAs by composite feasibility (lower mean_cost * (1 + 0.04*slope_p90)) while preserving stable id
    scored = sorted(raw_aas, key=lambda a: (a.mean_cost + 0.03 * a.slope_p90_deg))
    rank_map = {a.id: r + 1 for r, a in enumerate(scored)}
    return [
        AvenueOfApproach(
            id=a.id,
            name=a.name,
            force_id=a.force_id,
            rank=rank_map[a.id],
            waypoints_xy=a.waypoints_xy,
            length_km=a.length_km,
            mean_cost=a.mean_cost,
            slope_p90_deg=a.slope_p90_deg,
            min_width_m=a.min_width_m,
            concealment_score=a.concealment_score,
            chokepoints_xy=a.chokepoints_xy,
            road_overlap_frac=a.road_overlap_frac,
        )
        for a in raw_aas
    ]
