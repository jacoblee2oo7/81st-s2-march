"""Layer 4 Constrained Hierarchical DAG Solver compiling L0 Doctrine onto L1-L3 Terrain + Blue Scheme."""

from __future__ import annotations

import math
import time
from typing import Any, Sequence

import numpy as np

from ipb_compiler.contracts import (
    AdaptationPhase,
    AvenueOfApproach,
    AxisContactEvent,
    BlueScheme,
    ContactForm,
    DerivedGraphic,
    DOCTEMPRole,
    EffectiveRuleSet,
    PlacedUnit,
    RoleTrait,
    SolvedSITTEMP,
    TerrainQueryPort,
)
from ipb_compiler.layer3_blue.blue_scheme import sample_aa_point_and_tangent


def _nearest_aa_point_and_tangent(
    x: float,
    y: float,
    aas: Sequence[AvenueOfApproach],
) -> tuple[float, tuple[float, float], AvenueOfApproach]:
    """Find closest Blue AA segment to (x, y) and return (dist_m, unit_tangent_vec, aa)."""
    best_d2 = float("inf")
    best_vec = (1.0, 0.0)
    best_aa = aas[0]
    for aa in aas:
        pts = aa.waypoints_xy
        for p1, p2 in zip(pts[:-1], pts[1:]):
            vx, vy = p2[0] - p1[0], p2[1] - p1[1]
            l2 = vx * vx + vy * vy
            if l2 <= 1e-6:
                continue
            t = max(0.0, min(1.0, ((x - p1[0]) * vx + (y - p1[1]) * vy) / l2))
            qx, qy = p1[0] + t * vx, p1[1] + t * vy
            d2 = (x - qx) ** 2 + (y - qy) ** 2
            if d2 < best_d2:
                best_d2 = d2
                seg_len = math.sqrt(l2)
                best_vec = (vx / seg_len, vy / seg_len)
                best_aa = aa
    return math.sqrt(best_d2), best_vec, best_aa


def _pick_feba_ea_anchor(
    ruleset: EffectiveRuleSet,
    terrain: TerrainQueryPort,
    blue_scheme: BlueScheme,
) -> tuple[float, float, tuple[float, float], float]:
    """Compute (feba_x, pl_handover_x, ea_center_xy, ea_radius_m) anchored to ME AA choke & Key Terrain."""
    xmin, ymin, xmax, ymax = terrain.bounds
    width = xmax - xmin
    me_aa = next((a for a in blue_scheme.aas if a.id == blue_scheme.main_effort_aa_id), blue_scheme.aas[0])

    # Default choke on ME AA or center of corridor
    choke_x, choke_y = (
        me_aa.chokepoints_xy[0]
        if me_aa.chokepoints_xy
        else me_aa.waypoints_xy[len(me_aa.waypoints_xy) // 2]
    )

    dt = ruleset.doctemp
    mods = ruleset.spatial_modifiers
    # In UNADAPTED Day 1 or ABCT legacy, EA leans slightly harder onto valley chokepoint; in ADAPTED_MBCT,
    # Red also balances upstream approach intersection before ISVs turn off valley.
    if dt.subtype == "SECURITY_ZONE":
        # Guard FEBA sits forward in the Security Zone west of main mountain pass (which acts as PL Handover)
        raw_feba = min(choke_x - 3200.0, xmin + width * dt.default_feba_frac)
        feba_x = max(xmin + 5200.0, min(xmax - 7800.0, raw_feba))
        pl_handover_x = feba_x + 3200.0
        # Evaluate Y on ME AA at feba_x - 1000m
        ea_x = max(xmin + 2600.0, feba_x - 1100.0)
        ea_y = float(np.interp(ea_x, [p[0] for p in me_aa.waypoints_xy], [p[1] for p in me_aa.waypoints_xy]))
        # Bias EA slightly toward Blue FLOT if valley legacy weight is strong
        if mods.get("valley_ea_bias", 0.0) < 0.25 and len(blue_scheme.aas) > 0:
            # ADAPTED_MBCT shifts awareness slightly northward toward flanking basin seam
            n_aa = blue_scheme.aas[0]
            ea_y = 0.78 * ea_y + 0.22 * float(n_aa.waypoints_xy[len(n_aa.waypoints_xy) // 2][1])
        ea_radius_m = 1350.0
    else:
        # Battle Zone FEBA sits right behind primary choke / EA, guaranteeing Support Zone depth to East edge
        east_margin = 6200.0 if xmax - xmin >= 16000.0 else width * 0.36
        raw_ea_x = max(xmin + 4600.0, min(xmax - east_margin - 1000.0, choke_x - 700.0))
        ea_x = raw_ea_x
        ea_y = choke_y
        feba_x = min(xmax - east_margin, max(xmin + 5400.0, ea_x + 1100.0))
        pl_handover_x = feba_x + 2800.0
        ea_radius_m = 1450.0

    ea_y = max(ymin + 2000.0, min(ymax - 2000.0, ea_y))
    return round(feba_x, 1), round(pl_handover_x, 1), (round(ea_x, 1), round(ea_y, 1)), ea_radius_m


def _role_slope_limit(role: DOCTEMPRole, ruleset: EffectiveRuleSet) -> float:
    bde = ruleset.bde
    mods = ruleset.spatial_modifiers
    if role.functional_group == "ada" and bde.id.value == "MECH_APC":
        return min(bde.max_slope_deg, float(mods.get("max_flat_slope_for_ada", 12.0)))
    if role.functional_group in ("fires", "mortar", "toc", "ew"):
        lim = min(14.5, bde.max_slope_deg)
        if bde.id.value == "MTZD" and role.functional_group in ("fires", "toc"):
            lim = 12.0
        return lim
    if RoleTrait.RECON_SCREEN in role.traits and role.echelon == "plt" and role.functional_group == "dtg":
        return min(30.0, bde.dismount_slope_deg)
    return bde.max_slope_deg


def solve_sittemp(
    ruleset: EffectiveRuleSet,
    terrain: TerrainQueryPort,
    blue_scheme: BlueScheme,
    red_aas: Sequence[AvenueOfApproach],
    pinned_anchors: dict[str, tuple[float, float]] | None = None,
    run_id: str | None = None,
) -> SolvedSITTEMP:
    """Compile L0 EffectiveRuleSet + L1 Terrain + L2 AAs + L3 Blue Scheme -> L4 SolvedSITTEMP."""
    t0 = time.perf_counter()
    pinned = pinned_anchors or {}
    xmin, ymin, xmax, ymax = terrain.bounds
    width, height = xmax - xmin, ymax - ymin

    gx = terrain.grid_x
    gy = terrain.grid_y
    xx, yy = np.meshgrid(gx, gy)  # (ny, nx)
    elev = terrain.elev_grid()
    slp_p90 = terrain.slope_grid("p90")
    slp_mean = terrain.slope_grid("mean")
    tpi = terrain.tpi_grid()
    road_dist = terrain.road_dist_grid()
    key_pts = terrain.key_terrain_points()

    feba_x, pl_handover_x, ea_center_xy, ea_radius_m = _pick_feba_ea_anchor(ruleset, terrain, blue_scheme)

    # Pre-sample EA targets and Blue AA targets for LOS scoring
    ea_targets = np.array(
        [
            [ea_center_xy[0] + dx, ea_center_xy[1] + dy]
            for dx in (-700.0, 0.0, 700.0)
            for dy in (-700.0, 0.0, 700.0)
        ],
        dtype=np.float64,
    )
    blue_flot_arr = np.asarray(blue_scheme.flot_points_xy, dtype=np.float64)
    # Sample interior points along all Blue AAs (up to FEBA+2km) for approach LOS evaluation
    aa_targets_list: list[tuple[float, float]] = []
    for aa in blue_scheme.aas:
        for p in aa.waypoints_xy:
            if xmin + 400.0 <= p[0] <= feba_x + 2500.0:
                aa_targets_list.append(p)
    aa_targets = np.asarray(aa_targets_list or list(blue_scheme.dismount_points_xy), dtype=np.float64)
    north_aa = blue_scheme.aas[0]

    # Precompute Blue FLOT LOS over whole sector stride-2 (100m, ~21,600 cells) ONCE for blazingly fast C2/EW masking!
    stride = 2
    s_xx = xx[::stride, ::stride]
    s_yy = yy[::stride, ::stride]
    s_cand = np.column_stack([s_xx.ravel(), s_yy.ravel()])
    flot_vis_coarse = terrain.los_mask(blue_flot_arr, s_cand, obs_h=2.5, tgt_h=2.8).any(axis=0).reshape(s_xx.shape)
    # Upsample coarse Blue-FLOT LOS onto 50m grid via nearest repeat + verify exact chosen point with 50m raycast
    flot_vis_50 = np.repeat(np.repeat(flot_vis_coarse, stride, axis=0), stride, axis=1)[: xx.shape[0], : xx.shape[1]]

    placed: list[PlacedUnit] = []
    placed_map: dict[str, PlacedUnit] = {}
    bde = ruleset.bde
    mods = ruleset.spatial_modifiers

    # Precompute distance to nearest Key Terrain
    if key_pts:
        kt_arr = np.asarray([[k.x, k.y] for k in key_pts], dtype=np.float64)
        kt_dist = np.min(np.hypot(xx[:, :, None] - kt_arr[None, None, :, 0], yy[:, :, None] - kt_arr[None, None, :, 1]), axis=2)
    else:
        kt_dist = np.full_like(elev, 3000.0)

    # Distance to Northern flanking AA (used when Enemy Vote expands against ISV turning corridors)
    n_aa_pts = np.asarray(north_aa.waypoints_xy, dtype=np.float64)
    n_aa_dist = np.min(np.hypot(xx[:, :, None] - n_aa_pts[None, None, :, 0], yy[:, :, None] - n_aa_pts[None, None, :, 1]), axis=2)

    # Distance to Blue dismount pockets
    dismt_arr = np.asarray(blue_scheme.dismount_points_xy, dtype=np.float64)
    dismt_dist = np.min(np.hypot(xx[:, :, None] - dismt_arr[None, None, :, 0], yy[:, :, None] - dismt_arr[None, None, :, 1]), axis=2)

    for role in ruleset.doctemp.roles:
        sys_name = bde.systems.get(role.preferred_system_key, role.echelon.upper())
        slope_lim = _role_slope_limit(role, ruleset)

        if role.id in pinned:
            px, py = pinned[role.id]
            px = max(xmin + 400.0, min(xmax - 400.0, float(px)))
            py = max(ymin + 400.0, min(ymax - 400.0, float(py)))
            samp = terrain.sample_at(px, py)
            b_los = float(terrain.los_mask(blue_flot_arr, [[px, py]], obs_h=2.5, tgt_h=2.8).mean() * 100.0)
            e_los = float(terrain.los_mask([[px, py]], ea_targets, obs_h=2.5, tgt_h=2.2).mean() * 100.0)
            _, aa_vec, _ = _nearest_aa_point_and_tangent(px, py, blue_scheme.aas)
            face_az = (math.degrees(math.atan2(-aa_vec[0], -aa_vec[1])) + 360.0) % 360.0
            pu = PlacedUnit(
                role_id=role.id,
                label=role.label,
                echelon=role.echelon,
                functional_group=role.functional_group,
                system=sys_name,
                x=round(px, 1),
                y=round(py, 1),
                elev_m=round(samp["elev_m"], 1),
                slope_mean_deg=round(samp["slope_mean_deg"], 2),
                slope_p90_deg=round(samp["slope_p90_deg"], 2),
                tpi_m=round(samp["tpi_m"], 1),
                road_dist_m=round(samp["road_dist_m"], 1),
                blue_flot_los_pct=round(b_los, 1),
                ea_los_pct=round(e_los, 1),
                hpd90_radius_m=0.0,
                facing_az_deg=round(face_az, 1),
                status="confirmed",
                traits=role.traits,
                contact_forms=role.contact_forms,
                score_breakdown={"pinned_anchor": 1.0},
                rationale="Confirmed S2 spot-report anchor (downstream units re-solved around pin)",
            )
            placed.append(pu)
            placed_map[role.id] = pu
            continue

        # --- Stage A: Vectorized Hard Veto Mask ---
        mask = (
            (xx >= xmin + 420.0)
            & (xx <= xmax - 420.0)
            & (yy >= ymin + 420.0)
            & (yy <= ymax - 420.0)
        )

        # Easting Zone Band
        zb = role.zone_band
        d_scale = ruleset.effective_depth_factor if zb.min_km_from_feba >= 0 else 1.0
        x_lo = max(xmin + 420.0, feba_x + zb.min_km_from_feba * 1000.0 * d_scale)
        x_hi = min(xmax - 420.0, feba_x + zb.max_km_from_feba * 1000.0 * d_scale)
        if RoleTrait.HANDOVER_LOCKED in role.traits and mods.get("hard_veto_forward_atr", True):
            x_lo = max(x_lo, pl_handover_x + 80.0)
            x_hi = max(x_hi, min(xmax - 420.0, x_lo + 2200.0))
        if x_hi - x_lo < 600.0:
            x_lo = max(pl_handover_x + 80.0 if RoleTrait.HANDOVER_LOCKED in role.traits else xmin + 420.0, x_lo - 800.0)
            x_hi = min(xmax - 420.0, x_lo + 1600.0)

        # Lateral Band (+ MBCT Adapted lateral screen widening)
        lat_lo = zb.lateral_min_frac
        lat_hi = zb.lateral_max_frac
        if role.functional_group in ("dfs", "dtg") and RoleTrait.RECON_SCREEN in role.traits:
            lat_hi = min(0.95, lat_hi + float(mods.get("dfs_lateral_expand_frac", 0.0)))
        y_lo = max(ymin + 420.0, ymin + lat_lo * height)
        y_hi = min(ymax - 420.0, ymin + lat_hi * height)

        mask &= (xx >= x_lo) & (xx <= x_hi) & (yy >= y_lo) & (yy <= y_hi)

        # Anti-stacking veto against already placed units
        sep_req = max(620.0, role.min_separation_m)
        for u_prev in placed:
            mask &= ((xx - u_prev.x) ** 2 + (yy - u_prev.y) ** 2) >= (sep_req ** 2)

        # Slope veto
        slope_mask = mask & (slp_p90 <= slope_lim)
        if slope_mask.sum() < 10:
            slope_mask = mask & (slp_mean <= slope_lim)
        mask = slope_mask

        # Road tether veto
        if RoleTrait.ROAD_TETHERED in role.traits and bde.max_road_tether_m is not None:
            rt_mask = mask & (road_dist <= bde.max_road_tether_m)
            if rt_mask.sum() >= 6:
                mask = rt_mask

        # Masked C2 / EW / Mortar / Arty 0% Blue FLOT LOS veto
        if RoleTrait.MASKED_C2_EW in role.traits:
            m_hide = mask & (~flot_vis_50)
            if m_hide.sum() >= 6:
                mask = m_hide

        # Emergency guarantee: if strict intersection has <4 cells, relax lateral band slightly before giving up
        if mask.sum() < 4:
            fallback = (
                (xx >= x_lo)
                & (xx <= x_hi)
                & (yy >= ymin + 450.0)
                & (yy <= ymax - 450.0)
                & (slp_mean <= slope_lim)
            )
            if RoleTrait.HANDOVER_LOCKED in role.traits:
                fallback &= xx >= pl_handover_x + 80.0
            if RoleTrait.ROAD_TETHERED in role.traits and bde.max_road_tether_m is not None:
                fallback &= road_dist <= bde.max_road_tether_m
            if RoleTrait.MASKED_C2_EW in role.traits and (fallback & (~flot_vis_50)).sum() >= 3:
                fallback &= ~flot_vis_50
            for u_prev in placed:
                fallback &= ((xx - u_prev.x) ** 2 + (yy - u_prev.y) ** 2) >= (580.0 ** 2)
            mask = fallback

        cand_r, cand_c = np.where(mask)
        # Subsample evenly if huge for crisp <50ms evaluation
        if len(cand_r) > 650:
            pick = np.linspace(0, len(cand_r) - 1, 650).round().astype(int)
            cand_r, cand_c = cand_r[pick], cand_c[pick]

        cx = xx[cand_r, cand_c]
        cy = yy[cand_r, cand_c]
        cand_xy = np.column_stack([cx, cy])

        # --- Stage B: Multi-Objective Terrain + Doctrine + L0b/L0c Soft Scoring ---
        scores = np.zeros(len(cand_r), dtype=np.float64)
        terms: dict[str, np.ndarray] = {}

        # Gentle terrain & TPI preference
        tpi_vals = tpi[cand_r, cand_c]
        if role.prefer_tpi == "ridge":
            s_tpi = np.clip(tpi_vals / 35.0, -0.5, 1.0)
        elif role.prefer_tpi == "defilade":
            s_tpi = np.clip(-tpi_vals / 35.0, -0.4, 1.0) + float(mods.get("reverse_slope_bonus", 0.0))
        elif role.prefer_tpi == "flat":
            s_tpi = np.clip(1.0 - slp_p90[cand_r, cand_c] / 12.0, 0.0, 1.0)
        else:
            s_tpi = 0.25 * np.clip(1.0 - slp_p90[cand_r, cand_c] / 18.0, 0.0, 1.0)
        terms["tpi_shape"] = 0.65 * s_tpi

        # Exact Blue FLOT visibility penalty/bonus
        flot_vis_exact = terrain.los_mask(blue_flot_arr, cand_xy, obs_h=2.5, tgt_h=2.6).mean(axis=0)
        if RoleTrait.MASKED_C2_EW in role.traits:
            terms["blue_mask"] = 1.8 * (1.0 - flot_vis_exact) + float(mods.get("defilade_bonus", 0.0)) * (1.0 - flot_vis_exact)
        else:
            terms["blue_mask"] = 0.35 * (1.0 - flot_vis_exact)

        # Mission-specific capability terms
        if RoleTrait.DIRECT_FIRE in role.traits or RoleTrait.RECON_SCREEN in role.traits:
            obs_h = 3.2 if RoleTrait.RECON_SCREEN in role.traits else 2.2
            ea_vis = terrain.los_mask(cand_xy, ea_targets, obs_h=obs_h, tgt_h=2.0).mean(axis=1)
            aa_vis = terrain.los_mask(cand_xy, aa_targets, obs_h=obs_h, tgt_h=2.0).mean(axis=1)
            d_ea = np.hypot(cx - ea_center_xy[0], cy - ea_center_xy[1])
            opt_r = 0.55 * bde.df_range_m if role.functional_group in ("mdf", "atr", "dfs") else 0.70 * bde.recon_range_m
            s_rng = np.exp(-0.5 * ((d_ea - opt_r) / max(800.0, 0.40 * opt_r)) ** 2)
            terms["ea_aa_los"] = 1.35 * ea_vis + 0.90 * aa_vis
            terms["range_opt"] = 0.85 * s_rng
            # Key terrain shoulder attraction (CALL_NTC_01)
            d_kt = kt_dist[cand_r, cand_c]
            terms["call_key_shoulder"] = float(mods.get("key_terrain_shoulder_bonus", 0.2)) * np.exp(-0.5 * ((d_kt - 900.0) / 700.0) ** 2)
            # Enemy Vote: in ADAPTED_MBCT, north screen shifts right onto Northern turning basin
            if role.functional_group in ("dfs", "dtg") and RoleTrait.RECON_SCREEN in role.traits and float(mods.get("flank_coverage_bonus", 0.0)) > 0.0:
                d_naa = n_aa_dist[cand_r, cand_c]
                terms["mbct_flank_shift"] = float(mods["flank_coverage_bonus"]) * np.exp(-0.5 * (d_naa / 1200.0) ** 2)

        if RoleTrait.INDIRECT_FIRE in role.traits:
            d_ea = np.hypot(cx - ea_center_xy[0], cy - ea_center_xy[1])
            opt_if = 4600.0 if role.functional_group == "mortar" else min(9800.0, 0.48 * bde.if_range_m)
            terms["if_range"] = 1.25 * np.exp(-0.5 * ((d_ea - opt_if) / 2600.0) ** 2)
            if float(mods.get("dismount_pocket_interdict_bonus", 0.0)) > 0.0:
                d_dismt = dismt_dist[cand_r, cand_c]
                terms["mbct_dismt_cover"] = float(mods["dismount_pocket_interdict_bonus"]) * np.exp(-0.5 * ((d_dismt - 5200.0) / 2500.0) ** 2)

        if RoleTrait.ADA_UMBRELLA in role.traits:
            protected_pts = [
                (u.x, u.y)
                for u in placed
                if u.functional_group in ("mortar", "fires", "toc", "mdf", "atr")
            ] or [ea_center_xy]
            p_arr = np.asarray(protected_pts, dtype=np.float64)
            d_prot = np.hypot(cx[:, None] - p_arr[None, :, 0], cy[:, None] - p_arr[None, :, 1])
            in_ring = (d_prot <= bde.ada_radius_m).mean(axis=1)
            terms["ada_cover"] = 1.45 * in_ring + 0.55 * np.exp(-road_dist[cand_r, cand_c] / 500.0)

        if RoleTrait.BOUNDING_RESERVE in role.traits:
            d_ea = np.hypot(cx - ea_center_xy[0], cy - ea_center_xy[1])
            dash_15m = max(3500.0, 0.25 * bde.offroad_speed_kmh * 1000.0)
            terms["car_dash"] = 1.0 * np.exp(-0.5 * ((d_ea - 0.65 * dash_15m) / 2000.0) ** 2)

        if RoleTrait.ENGINEER_OBSTACLE in role.traits:
            d_ea = np.hypot(cx - ea_center_xy[0], cy - ea_center_xy[1])
            terms["eng_ea_anchor"] = 1.6 * np.exp(-0.5 * ((d_ea - 450.0) / 1100.0) ** 2)

        if role.functional_group in ("ew", "toc") and float(mods.get("flank_ew_uas_bonus", 0.0)) > 0.0:
            # Bias slightly northward in ADAPTED_MBCT to catch flank UAS/dismount trails
            terms["mbct_ew_pivot"] = float(mods["flank_ew_uas_bonus"]) * ((cy - ymin) / height)

        if bde.max_road_tether_m is not None:
            terms["road_pref"] = float(mods.get("apc_road_preference", 0.25)) * np.exp(-road_dist[cand_r, cand_c] / 400.0)

        for v in terms.values():
            scores += v

        best_i = int(np.argmax(scores))
        bx, by = float(cx[best_i]), float(cy[best_i])
        br, bc = int(cand_r[best_i]), int(cand_c[best_i])

        # Compute Bayesian Softmax 90% HPD uncertainty radius around optimal placement
        centered = (scores - scores[best_i]) * 2.5
        w = np.exp(np.clip(centered, -20.0, 0.0))
        w /= max(1e-9, w.sum())
        d_to_best = np.hypot(cx - bx, cy - by)
        order = np.argsort(d_to_best)
        cum_w = np.cumsum(w[order])
        hpd_idx = min(len(order) - 1, int(np.searchsorted(cum_w, 0.90)))
        hpd90 = max(terrain.cell_size_m, float(d_to_best[order[hpd_idx]]))

        b_los_pct = float(flot_vis_exact[best_i] * 100.0)
        e_los_pct = float(terms["ea_aa_los"][best_i] / 2.25 * 100.0) if "ea_aa_los" in terms else float(terrain.los_mask([[bx, by]], ea_targets).mean() * 100.0)
        _, aa_vec, _ = _nearest_aa_point_and_tangent(bx, by, blue_scheme.aas)
        face_az = (math.degrees(math.atan2(-aa_vec[0], -aa_vec[1])) + 360.0) % 360.0

        bd = {k: round(float(arr[best_i]), 3) for k, arr in terms.items()}
        rationale_parts = [f"tpi={tpi[br, bc]:+.0f}m", f"slp90={slp_p90[br, bc]:.1f}deg", f"flot_los={b_los_pct:.0f}%"]
        if bde.max_road_tether_m is not None:
            rationale_parts.append(f"road={road_dist[br, bc]:.0f}m")
        if RoleTrait.HANDOVER_LOCKED in role.traits:
            rationale_parts.append(f"behind_PL_HO(+{(bx-pl_handover_x)/1000:.1f}km)")

        pu = PlacedUnit(
            role_id=role.id,
            label=role.label,
            echelon=role.echelon,
            functional_group=role.functional_group,
            system=sys_name,
            x=round(bx, 1),
            y=round(by, 1),
            elev_m=round(float(elev[br, bc]), 1),
            slope_mean_deg=round(float(slp_mean[br, bc]), 2),
            slope_p90_deg=round(float(slp_p90[br, bc]), 2),
            tpi_m=round(float(tpi[br, bc]), 1),
            road_dist_m=round(float(road_dist[br, bc]), 1),
            blue_flot_los_pct=round(b_los_pct, 1),
            ea_los_pct=round(e_los_pct, 1),
            hpd90_radius_m=round(hpd90, 0),
            facing_az_deg=round(face_az, 1),
            status="templated",
            traits=role.traits,
            contact_forms=role.contact_forms,
            score_breakdown=bd,
            rationale=" | ".join(rationale_parts),
        )
        placed.append(pu)
        placed_map[role.id] = pu

    # --- Stage C: Auto-Derive Seam, Counter-AA Arrows, Bounds, & Obstacle Belt ---
    graphics: list[DerivedGraphic] = []

    # 1. Counter-AA Mission Task Arrows (guaranteed opposite local Blue AA vector)
    arrow_roles = [u for u in placed if u.functional_group in ("dfs", "mdf")][:3]
    task_verbs = ["DISRUPT", "FIX", "BLOCK"]
    for idx, u in enumerate(arrow_roles):
        _, vec, aa = _nearest_aa_point_and_tangent(u.x, u.y, blue_scheme.aas)
        # Start near unit forward edge pointing OPPOSITE local Blue AA tangent (-vec)
        sx = u.x - 180.0 * vec[0]
        sy = u.y - 180.0 * vec[1]
        ex = max(xmin + 350.0, min(xmax - 350.0, sx - 1700.0 * vec[0]))
        ey = max(ymin + 350.0, min(ymax - 350.0, sy - 1700.0 * vec[1]))
        verb = task_verbs[idx % len(task_verbs)]
        graphics.append(
            DerivedGraphic(
                kind="MISSION_TASK",
                label=f"{verb} ({aa.id})",
                pts_xy=((round(sx, 1), round(sy, 1)), (round(ex, 1), round(ey, 1))),
                meta={"verb": verb, "target_aa": aa.id, "opposes_vec": vec},
            )
        )

    # 2. Lateral ENY I Seam between highest & lowest forward combat units
    fwd_units = sorted([u for u in placed if u.functional_group in ("dfs", "mdf", "dtg")], key=lambda u: u.y)
    if len(fwd_units) >= 2:
        low_u, high_u = fwd_units[0], fwd_units[-1]
        seam_y = round(0.5 * (low_u.y + high_u.y), 1)
        seam_x0 = round(max(xmin + 600.0, min(low_u.x, high_u.x) - 1200.0), 1)
        seam_x1 = round(min(xmax - 600.0, max(low_u.x, high_u.x) + 1800.0), 1)
        graphics.append(
            DerivedGraphic(
                kind="ENY_SEAM",
                label="ENY I SEAM (N / S)",
                pts_xy=((seam_x0, seam_y), (0.5 * (seam_x0 + seam_x1), seam_y + 180.0), (seam_x1, seam_y)),
            )
        )

    # 3. Engineered Obstacle Belt with 50m Bait Gap
    obs_x = max(xmin + 1400.0, ea_center_xy[0] + 450.0)
    obs_y0 = max(ymin + 900.0, ea_center_xy[1] - 1100.0)
    obs_y1 = min(ymax - 900.0, ea_center_xy[1] + 1100.0)
    if ruleset.adaptation_phase == AdaptationPhase.ADAPTED_MBCT:
        # Enemy Vote shifts belt toward dismount pocket / upper saddle approach
        obs_y1 = min(ymax - 800.0, obs_y1 + 650.0)
    graphics.append(
        DerivedGraphic(
            kind="OBSTACLE",
            label="AT MINE BELT (50m BAIT GAP)",
            pts_xy=((round(obs_x, 1), round(obs_y0, 1)), (round(obs_x, 1), round(obs_y1, 1))),
            meta={"bait_gap_xy": (round(obs_x, 1), round(0.5 * (obs_y0 + obs_y1), 1))},
        )
    )

    # 4. Handover / Bounding Edges from L0 Doctrinal Edges
    for edge in ruleset.doctemp.edges:
        if edge.relation in ("handover", "overwatch") and edge.src in placed_map and edge.dst in placed_map:
            su, du = placed_map[edge.src], placed_map[edge.dst]
            graphics.append(
                DerivedGraphic(
                    kind="BOUND",
                    label=f"{edge.relation.upper()}: {su.functional_group}->{du.functional_group}",
                    pts_xy=((su.x, su.y), (du.x, du.y)),
                )
            )

    # --- Stage D: Multi-Axis Contact Chain (4B) ---
    contact_chain: list[AxisContactEvent] = []
    obs_pts = next((g.pts_xy for g in graphics if g.kind == "OBSTACLE"), ())
    for aa in blue_scheme.aas:
        seen_pairs: set[tuple[str, str]] = set()
        for km_step in np.arange(0.0, aa.length_km + 0.05, 0.35):
            pt, _ = sample_aa_point_and_tangent(aa.waypoints_xy, float(km_step))
            # Check obstacle encounter
            if len(obs_pts) == 2 and ("OBSTACLE", "obs_belt") not in seen_pairs:
                ox_mid = 0.5 * (obs_pts[0][0] + obs_pts[1][0])
                oy_min, oy_max = min(obs_pts[0][1], obs_pts[1][1]), max(obs_pts[0][1], obs_pts[1][1])
                if abs(pt[0] - ox_mid) <= 550.0 and (oy_min - 350.0) <= pt[1] <= (oy_max + 350.0):
                    seen_pairs.add(("OBSTACLE", "obs_belt"))
                    contact_chain.append(
                        AxisContactEvent(
                            aa_id=aa.id,
                            aa_name=aa.name,
                            km_from_ld=round(float(km_step), 1),
                            contact_form=ContactForm.OBSTACLE,
                            unit_role_id="obs_belt",
                            unit_label="UMZ AT BELT",
                            detail="Hits AT obstacle belt / 50m bait gap",
                        )
                    )
            for u in placed:
                d = math.hypot(pt[0] - u.x, pt[1] - u.y)
                for cf in u.contact_forms:
                    if (cf.value, u.role_id) in seen_pairs:
                        continue
                    thresh = {
                        ContactForm.VISUAL_RECON: bde.recon_range_m,
                        ContactForm.ELECTROMAGNETIC: 0.70 * bde.ew_range_m,
                        ContactForm.DIRECT: bde.df_range_m,
                        ContactForm.INDIRECT: 6800.0 if u.functional_group == "mortar" else min(13500.0, bde.if_range_m),
                        ContactForm.AIR_ADA: bde.ada_radius_m,
                        ContactForm.OBSTACLE: 1100.0,
                    }.get(cf, 3000.0)
                    if d <= thresh:
                        # For VISUAL_RECON and DIRECT check actual LOS before logging contact!
                        if cf in (ContactForm.VISUAL_RECON, ContactForm.DIRECT):
                            if not terrain.los_mask([[u.x, u.y]], [pt], obs_h=2.5, tgt_h=2.2)[0, 0]:
                                continue
                        seen_pairs.add((cf.value, u.role_id))
                        contact_chain.append(
                            AxisContactEvent(
                                aa_id=aa.id,
                                aa_name=aa.name,
                                km_from_ld=round(float(km_step), 1),
                                contact_form=cf,
                                unit_role_id=u.role_id,
                                unit_label=u.label,
                                detail=f"Enters {u.label} ({u.system}) envelope @ d={d/1000:.1f}km",
                            )
                        )

    contact_chain.sort(key=lambda e: (e.aa_id, e.km_from_ld))
    rid = run_id or f"{terrain.sector_id}_{ruleset.doctemp.id}_{ruleset.bde.id.value}_{ruleset.adaptation_phase.value}"
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    return SolvedSITTEMP(
        run_id=rid,
        sector_id=terrain.sector_id,
        bounds=terrain.bounds,
        ruleset=ruleset,
        blue_scheme=blue_scheme,
        red_aas=tuple(red_aas),
        feba_x=feba_x,
        pl_handover_x=pl_handover_x,
        ea_center_xy=ea_center_xy,
        ea_radius_m=ea_radius_m,
        units=tuple(placed),
        graphics=tuple(graphics),
        contact_chain=tuple(contact_chain),
        compile_ms=elapsed_ms,
    )
