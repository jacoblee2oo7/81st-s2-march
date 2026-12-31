"""Terrain-Anchored FM 1-02.2 & CALL NTC Doctrinal Countermobility & Minefield Planner.

Replaces unrealistic straight theater-wide obstacle lines with terrain-clipped,
interlocked Engagement Area minefield belts (Fixing belts w/ CALL_04 50m bait gap,
Flank Turning minefield + TURN effect, Choke-mouth AT Ditch, and Day-1 vs Adapted
MBCT `(P) UMZ` scatterable minefields).
"""

from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np

from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.tactics_engine.los_engine import BresenhamLOSEngine


def _polyline_s_tangent(
    axis_pts: Sequence[tuple[float, float]],
    ref_xy: tuple[float, float],
) -> tuple[float, float, tuple[float, float], tuple[float, float]]:
    """Return `(s_km, tot_km, fwd_unit, left_unit)` along `axis_pts` nearest `ref_xy`."""
    arr = np.asarray(axis_pts, dtype=np.float64)
    if len(arr) < 2:
        return 0.0, 0.0, (1.0, 0.0), (0.0, 1.0)
    diffs = np.diff(arr, axis=0)
    lens_km = np.hypot(diffs[:, 0], diffs[:, 1]) / 1000.0
    cum_km = np.concatenate([[0.0], np.cumsum(lens_km)])
    tot_km = float(cum_km[-1])

    best_s = 0.0
    best_d = float("inf")
    rx, ry = float(ref_xy[0]), float(ref_xy[1])
    for i, ((ax, ay), (bx, by)) in enumerate(zip(arr[:-1], arr[1:])):
        vx, vy = bx - ax, by - ay
        v2 = vx * vx + vy * vy
        t = 0.0 if v2 < 1e-6 else max(0.0, min(1.0, ((rx - ax) * vx + (ry - ay) * vy) / v2))
        px, py = ax + t * vx, ay + t * vy
        d = math.hypot(px - rx, py - ry)
        if d < best_d:
            best_d = d
            best_s = float(cum_km[i] + t * lens_km[i])

    # Smoothed tangent over [best_s - 0.9 km, best_s + 0.9 km]
    sa = max(0.0, best_s - 0.9)
    sb = min(tot_km, best_s + 0.9)
    if sb - sa < 0.4:
        sa, sb = 0.0, tot_km

    def _pt_at(sk: float) -> tuple[float, float]:
        sk_c = max(0.0, min(tot_km, sk))
        idx = int(np.searchsorted(cum_km, sk_c, side="right")) - 1
        idx = max(0, min(len(diffs) - 1, idx))
        lk = float(lens_km[idx])
        frac = 0.0 if lk < 1e-6 else (sk_c - float(cum_km[idx])) / lk
        return (float(arr[idx, 0] + frac * diffs[idx, 0]), float(arr[idx, 1] + frac * diffs[idx, 1]))

    pa, pb = _pt_at(sa), _pt_at(sb)
    tx, ty = pb[0] - pa[0], pb[1] - pa[1]
    tn = math.hypot(tx, ty) or 1.0
    fwd = (tx / tn, ty / tn)
    left = (-fwd[1], fwd[0])
    return best_s, tot_km, fwd, left


def _sample_at_s(axis_pts: Sequence[tuple[float, float]], s_km: float) -> tuple[float, float]:
    arr = np.asarray(axis_pts, dtype=np.float64)
    diffs = np.diff(arr, axis=0)
    lens_km = np.hypot(diffs[:, 0], diffs[:, 1]) / 1000.0
    cum_km = np.concatenate([[0.0], np.cumsum(lens_km)])
    tot_km = float(cum_km[-1])
    sk_c = max(0.0, min(tot_km, float(s_km)))
    idx = int(np.searchsorted(cum_km, sk_c, side="right")) - 1
    idx = max(0, min(len(diffs) - 1, idx))
    lk = float(lens_km[idx])
    frac = 0.0 if lk < 1e-6 else (sk_c - float(cum_km[idx])) / lk
    return (round(float(arr[idx, 0] + frac * diffs[idx, 0]), 1), round(float(arr[idx, 1] + frac * diffs[idx, 1]), 1))


def _poly_centroid(coords: Sequence[Sequence[float]]) -> tuple[float, float]:
    pts = list(coords[:-1]) if len(coords) > 3 and coords[0] == coords[-1] else list(coords)
    if not pts:
        return (0.0, 0.0)
    return (
        sum(float(c[0]) for c in pts) / len(pts),
        sum(float(c[1]) for c in pts) / len(pts),
    )


def _belt_polygon_from_span(
    cx: float,
    cy: float,
    axis_u: tuple[float, float],
    depth_u: tuple[float, float],
    u0: float,
    u1: float,
    depth_m: float,
) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """Build closed belt polygon and 2-point centerline spine between offsets `[u0, u1]`."""
    hd = 0.5 * float(depth_m)
    ax, ay = axis_u
    dx, dy = depth_u
    p0x, p0y = cx + ax * u0, cy + ay * u0
    p1x, p1y = cx + ax * u1, cy + ay * u1
    ring = [
        (round(p0x - dx * hd, 1), round(p0y - dy * hd, 1)),
        (round(p1x - dx * hd, 1), round(p1y - dy * hd, 1)),
        (round(p1x + dx * hd, 1), round(p1y + dy * hd, 1)),
        (round(p0x + dx * hd, 1), round(p0y + dy * hd, 1)),
        (round(p0x - dx * hd, 1), round(p0y - dy * hd, 1)),
    ]
    spine = [(round(p0x, 1), round(p0y, 1)), (round(p1x, 1), round(p1y, 1))]
    return ring, spine


def plan_doctrinal_obstacle_system(
    ea_xy: tuple[float, float],
    ea_ring_xy: Sequence[tuple[float, float]],
    axis_pts: Sequence[tuple[float, float]],
    anchor_xy: tuple[float, float],
    feba_s_km: float,
    handover_s_km: float | None,
    placed_units: Sequence[Any],
    subunits: Sequence[Any],
    terrain: FortIrwinTerrainAdapter,
    los_eng: BresenhamLOSEngine,
    doctemp_id: str,
    adaptation_phase: str,
    is_attack: bool,
    engr_unit_id: str = "CO_21_EN",
) -> dict[str, Any]:
    """Plan GO-terrain-clipped, interlocked countermobility belts, bait gap, AT ditch, and `(P) UMZ`."""
    xmin, ymin, xmax, ymax = terrain.bounds
    is_adapted = str(adaptation_phase).upper().startswith("ADAPTED")

    # Combine entity centroids that obstacles must NEVER overlap
    unit_block_pts: list[tuple[float, float, float]] = []
    for u in placed_units:
        if getattr(u, "doctrinal_slot", "") in ("DTG_RECON", "BTG_RECON"):
            unit_block_pts.append((float(u.x), float(u.y), 190.0))
        else:
            unit_block_pts.append((float(u.x), float(u.y), 230.0))
    for su in subunits:
        if getattr(su, "doctrinal_slot", "") not in ("DTG_RECON", "BTG_RECON"):
            unit_block_pts.append((float(su.cx), float(su.cy), 205.0))

    fwd_shooters = [
        (float(u.x), float(u.y)) for u in placed_units
        if getattr(u, "doctrinal_slot", "") in ("MDF_1ST_ECH", "GUARD", "MBZ_ATR", "ATR_OVERWATCH", "FIXING_TK")
        and getattr(u, "bda_pct", 100.0) > 15.0
    ]
    sh_arr = np.asarray(fwd_shooters, dtype=np.float64) if fwd_shooters else np.empty((0, 2), dtype=np.float64)

    ea_cen = _poly_centroid(ea_ring_xy) if len(ea_ring_xy) >= 3 else (float(ea_xy[0]), float(ea_xy[1]))
    ea_s_km, tot_km, fwd_v, left_v = _polyline_s_tangent(axis_pts, ea_cen)
    ea_rel = float(terrain.sample_at(ea_cen[0], ea_cen[1])["valley_relief_m"])
    rel_floor_cap = max(50.0, ea_rel + 32.0)

    def _cell_go(px: float, py: float, max_slp: float, max_rel: float, clr_scale: float = 1.0) -> bool:
        if not (xmin + 260.0 <= px <= xmax - 260.0 and ymin + 260.0 <= py <= ymax - 260.0):
            return False
        st = terrain.sample_at(px, py)
        if st["slope_p90_deg"] > max_slp or st["valley_relief_m"] > max_rel or st["tpi_m"] > 14.0:
            return False
        for bx, by, r_clr in unit_block_pts:
            if math.hypot(px - bx, py - by) < r_clr * clr_scale:
                return False
        return True

    def _clip_belt_to_go_floor(
        cx: float,
        cy: float,
        axis_u: tuple[float, float],
        depth_u: tuple[float, float],
        u_min: float,
        u_max: float,
        desired_len_m: float,
        depth_m: float = 135.0,
        anchor_bias_u: float = 0.0,
        min_len_m: float = 210.0,
    ) -> dict[str, Any] | None:
        """Scan GO cross-section cells and clip a belt cleanly to corridor rock walls."""
        hd = 0.45 * depth_m
        step = 35.0
        us = np.arange(u_min, u_max + 0.5 * step, step)
        if len(us) < 4:
            return None

        best_run: tuple[float, float] | None = None
        for max_slp, max_rel, clr_sc in ((12.8, rel_floor_cap, 1.0), (13.4, rel_floor_cap + 10.0, 0.85)):
            valid_flags = []
            for u in us:
                px, py = cx + axis_u[0] * u, cy + axis_u[1] * u
                ok = (
                    _cell_go(px, py, max_slp, max_rel, clr_sc)
                    and _cell_go(px - depth_u[0] * hd, py - depth_u[1] * hd, max_slp + 0.4, max_rel + 4.0, clr_sc)
                    and _cell_go(px + depth_u[0] * hd, py + depth_u[1] * hd, max_slp + 0.4, max_rel + 4.0, clr_sc)
                )
                valid_flags.append(ok)

            # Extract contiguous True runs >= min_len_m
            runs: list[tuple[float, float]] = []
            cur_start: float | None = None
            cur_end: float | None = None
            for u, ok in zip(us, valid_flags):
                if ok:
                    if cur_start is None:
                        cur_start = float(u)
                    cur_end = float(u)
                else:
                    if cur_start is not None and cur_end is not None and (cur_end - cur_start) >= min_len_m:
                        runs.append((cur_start, cur_end))
                    cur_start, cur_end = None, None
            if cur_start is not None and cur_end is not None and (cur_end - cur_start) >= min_len_m:
                runs.append((cur_start, cur_end))

            if runs:
                # Choose run closest to `anchor_bias_u`
                runs.sort(key=lambda ab: min(abs(ab[0] - anchor_bias_u), abs(ab[1] - anchor_bias_u), 0.0 if ab[0] <= anchor_bias_u <= ab[1] else 9999.0))
                ra, rb = runs[0]
                span = rb - ra
                if span > desired_len_m:
                    # Trim run closest to `anchor_bias_u` so belt stays a realistic 280-600m strip
                    if abs(anchor_bias_u - ra) <= abs(rb - anchor_bias_u) * 0.4:
                        rb = ra + desired_len_m
                    elif abs(rb - anchor_bias_u) <= abs(anchor_bias_u - ra) * 0.4:
                        ra = rb - desired_len_m
                    else:
                        mid = max(ra + 0.5 * desired_len_m, min(rb - 0.5 * desired_len_m, anchor_bias_u))
                        ra, rb = mid - 0.5 * desired_len_m, mid + 0.5 * desired_len_m
                best_run = (ra, rb)
                break

        if best_run is None:
            return None

        ra, rb = best_run
        ring, spine = _belt_polygon_from_span(cx, cy, axis_u, depth_u, ra, rb, depth_m)
        mid_pt = (0.5 * (spine[0][0] + spine[1][0]), 0.5 * (spine[0][1] + spine[1][1]))
        slps = [terrain.sample_at(pt[0], pt[1])["slope_p90_deg"] for pt in ring[:-1]]
        fire_pct = 0.0
        if len(sh_arr) > 0:
            lm = los_eng.symmetric_los_batch(np.asarray([mid_pt], dtype=np.float64), sh_arr, obs_h=2.0, tgt_h=2.5, max_range_m=5200.0)[0]
            fire_pct = round(100.0 * float(np.mean(lm > 0.0)), 1)
        return {
            "ring": ring,
            "spine": spine,
            "mid": mid_pt,
            "length_m": round(abs(rb - ra), 1),
            "mean_slope_p90": round(float(np.mean(slps)), 1),
            "fire_cov_pct": fire_pct,
        }

    graphics_out: list[dict[str, Any]] = []
    emplaced_spines: list[list[tuple[float, float]]] = []

    # ------------------------------------------------------------------
    # OFFENSIVE SCENARIO (e.g. L3 24th Tank Spoiling Attack): ONLY 1 flank guard scatterable UMZ
    # ------------------------------------------------------------------
    if is_attack:
        flank_cx = ea_cen[0] + left_v[0] * 1050.0 - fwd_v[0] * 350.0
        flank_cy = ea_cen[1] + left_v[1] * 1050.0 - fwd_v[1] * 350.0
        # Slight diagonal orientation protecting open flank
        ax_f = (0.88 * fwd_v[0] - 0.47 * left_v[0], 0.88 * fwd_v[1] - 0.47 * left_v[1])
        dp_f = (-ax_f[1], ax_f[0])
        b_flank = _clip_belt_to_go_floor(flank_cx, flank_cy, ax_f, dp_f, -260.0, 260.0, desired_len_m=420.0, depth_m=125.0)
        if b_flank is None:
            flank_cx = ea_cen[0] - left_v[0] * 1050.0 - fwd_v[0] * 350.0
            flank_cy = ea_cen[1] - left_v[1] * 1050.0 - fwd_v[1] * 350.0
            b_flank = _clip_belt_to_go_floor(flank_cx, flank_cy, ax_f, dp_f, -260.0, 260.0, desired_len_m=420.0, depth_m=125.0)
        if b_flank is not None:
            graphics_out.append({
                "kind": "MINEFIELD_SCAT",
                "label": "(P) UMZ FLANK",
                "pts_xy": b_flank["ring"],
                "meta": {"unit_id": engr_unit_id, "planned": True, "length_m": b_flank["length_m"], "fire_cov_pct": b_flank["fire_cov_pct"]},
            })
        return {
            "graphics": graphics_out,
            "emplaced_spines": emplaced_spines,
            "summary": {
                "fix_belts": 0, "turn_belts": 0, "at_ditch": 0, "scat_belts": len(graphics_out),
                "has_bait_gap": False, "mean_fire_cov_pct": graphics_out[0]["meta"]["fire_cov_pct"] if graphics_out else 0.0,
            },
        }

    # ------------------------------------------------------------------
    # DEFENSIVE SCENARIOS: Interlocked Fixing Belts + 50m Bait Gap + Turning Belt + AT Ditch + (P) UMZ
    # ------------------------------------------------------------------
    # 1. MINEFIELD_FIX: Paired GO-clipped belts across EA mid/exit with a deliberate 65m CALL_04 bait gap
    fix_cx = ea_cen[0] + fwd_v[0] * 260.0
    fix_cy = ea_cen[1] + fwd_v[1] * 260.0
    if not _cell_go(fix_cx, fix_cy, 13.5, 52.0, 0.8):
        fix_cx, fix_cy = ea_cen[0], ea_cen[1]

    b_left = _clip_belt_to_go_floor(
        fix_cx, fix_cy, left_v, fwd_v, u_min=-640.0, u_max=-35.0, desired_len_m=430.0, depth_m=135.0, anchor_bias_u=-35.0,
    )
    b_right = _clip_belt_to_go_floor(
        fix_cx, fix_cy, left_v, fwd_v, u_min=35.0, u_max=640.0, desired_len_m=430.0, depth_m=135.0, anchor_bias_u=35.0,
    )
    # Fallback centered split inside corridor if one wing is squeezed by terrain
    if b_left is None:
        b_left = _clip_belt_to_go_floor(
            ea_cen[0], ea_cen[1], left_v, fwd_v, u_min=-520.0, u_max=-35.0, desired_len_m=320.0, depth_m=125.0, anchor_bias_u=-35.0,
        )
    if b_right is None:
        b_right = _clip_belt_to_go_floor(
            ea_cen[0], ea_cen[1], left_v, fwd_v, u_min=35.0, u_max=520.0, desired_len_m=320.0, depth_m=125.0, anchor_bias_u=35.0,
        )

    fix_cnt = 0
    fire_samples: list[float] = []
    for idx_f, b_f in enumerate((b_left, b_right), start=1):
        if b_f is not None:
            fix_cnt += 1
            fire_samples.append(b_f["fire_cov_pct"])
            emplaced_spines.append(b_f["spine"])
            graphics_out.append({
                "kind": "MINEFIELD_FIX",
                "label": f"AT FIX {idx_f}",
                "pts_xy": b_f["ring"],
                "meta": {"unit_id": engr_unit_id, "length_m": b_f["length_m"], "fire_cov_pct": b_f["fire_cov_pct"]},
            })

    # CALL_04 Bait Gap marker aligned between left & right fixing belts
    gap_pt = (round(fix_cx, 1), round(fix_cy, 1))
    gap_p0 = (round(gap_pt[0] - fwd_v[0] * 140.0, 1), round(gap_pt[1] - fwd_v[1] * 140.0, 1))
    gap_p1 = (round(gap_pt[0] + fwd_v[0] * 140.0, 1), round(gap_pt[1] + fwd_v[1] * 140.0, 1))
    graphics_out.append({
        "kind": "OBSTACLE_LANE",
        "label": "50m GAP",
        "pts_xy": [gap_p0, gap_p1],
        "meta": {"kind": "BAIT_GAP", "unit_id": engr_unit_id, "center_xy": list(gap_pt)},
    })

    # 2. MINEFIELD_TURN: Diagonal flank turning minefield near EA entry + FM 1-02.2 TURN arrow
    turn_belt: dict[str, Any] | None = None
    turn_sgn_used = 1.0
    for sgn in (1.0, -1.0):
        tcx = ea_cen[0] - fwd_v[0] * 480.0 + left_v[0] * (sgn * 820.0)
        tcy = ea_cen[1] - fwd_v[1] * 480.0 + left_v[1] * (sgn * 820.0)
        ang = math.radians(32.0 * sgn)
        ax_t = (left_v[0] * math.cos(ang) - left_v[1] * math.sin(ang), left_v[0] * math.sin(ang) + left_v[1] * math.cos(ang))
        dp_t = (-ax_t[1], ax_t[0])
        cand_t = _clip_belt_to_go_floor(tcx, tcy, ax_t, dp_t, u_min=-360.0, u_max=360.0, desired_len_m=460.0, depth_m=130.0)
        if cand_t is not None:
            turn_belt = cand_t
            turn_sgn_used = sgn
            break
    if turn_belt is None:
        # Closer shoulder fallback
        for sgn in (1.0, -1.0):
            tcx = ea_cen[0] - fwd_v[0] * 300.0 + left_v[0] * (sgn * 560.0)
            tcy = ea_cen[1] - fwd_v[1] * 300.0 + left_v[1] * (sgn * 560.0)
            cand_t = _clip_belt_to_go_floor(tcx, tcy, fwd_v, left_v, u_min=-260.0, u_max=260.0, desired_len_m=380.0, depth_m=120.0)
            if cand_t is not None:
                turn_belt = cand_t
                turn_sgn_used = sgn
                break
    if turn_belt is not None:
        fire_samples.append(turn_belt["fire_cov_pct"])
        emplaced_spines.append(turn_belt["spine"])
        graphics_out.append({
            "kind": "MINEFIELD_TURN",
            "label": "AT TURN",
            "pts_xy": turn_belt["ring"],
            "meta": {"unit_id": engr_unit_id, "length_m": turn_belt["length_m"], "fire_cov_pct": turn_belt["fire_cov_pct"]},
        })
        tm = turn_belt["mid"]
        elbow = (
            round(0.55 * tm[0] + 0.45 * ea_cen[0] + fwd_v[0] * 180.0, 1),
            round(0.55 * tm[1] + 0.45 * ea_cen[1] + fwd_v[1] * 180.0, 1),
        )
        end_ea = (
            round(ea_cen[0] - left_v[0] * (turn_sgn_used * 180.0), 1),
            round(ea_cen[1] - left_v[1] * (turn_sgn_used * 180.0), 1),
        )
        graphics_out.append({
            "kind": "OBSTACLE_EFFECT",
            "label": "TURN",
            "pts_xy": [(round(tm[0], 1), round(tm[1], 1)), elbow, end_ea],
            "meta": {"kind": "TURN", "unit_id": engr_unit_id},
        })

    # 3. AT_DITCH: Choke-mouth linear earthwork anchored tightly to canyon walls between EA & FEBA
    ditch_base_s = 0.45 * ea_s_km + 0.55 * feba_s_km
    best_ditch: dict[str, Any] | None = None
    for ds_off in (0.0, -0.35, 0.35, -0.7, 0.7, -1.05, 1.05, 1.4):
        sk = max(1.0, min(tot_km - 1.0, ditch_base_s + ds_off))
        d_pt = _sample_at_s(axis_pts, sk)
        _, _, f_d, l_d = _polyline_s_tangent(axis_pts, d_pt)
        cand_d = _clip_belt_to_go_floor(
            d_pt[0], d_pt[1], l_d, f_d, u_min=-620.0, u_max=620.0, desired_len_m=540.0, depth_m=24.0, anchor_bias_u=0.0, min_len_m=140.0,
        )
        if cand_d is not None:
            if best_ditch is None or cand_d["length_m"] < best_ditch["length_m"]:
                best_ditch = cand_d
            if 180.0 <= cand_d["length_m"] <= 540.0:
                best_ditch = cand_d
                break
    if best_ditch is not None:
        fire_samples.append(best_ditch["fire_cov_pct"])
        emplaced_spines.append(best_ditch["spine"])
        graphics_out.append({
            "kind": "AT_DITCH",
            "label": "AT DITCH",
            "pts_xy": best_ditch["spine"],
            "meta": {"unit_id": engr_unit_id, "length_m": best_ditch["length_m"], "fire_cov_pct": best_ditch["fire_cov_pct"]},
        })

    # 4. MINEFIELD_SCAT ((P) UMZ): CALL_15 Day-1 valley reseal vs D02/D05/D11 Adapted flank-wadi shifts
    scat_cnt = 0
    if is_adapted:
        # Strip A: flank wadi / >18 deg shoulder mouth blocking bypass; Strip B: EA outlet reseal
        scat_specs = [
            (ea_cen[0] + left_v[0] * 920.0 + fwd_v[0] * 140.0, ea_cen[1] + left_v[1] * 920.0 + fwd_v[1] * 140.0, 0.82, 0.57, "(P) UMZ FLK"),
            (ea_cen[0] - left_v[0] * 620.0 + fwd_v[0] * 540.0, ea_cen[1] - left_v[1] * 620.0 + fwd_v[1] * 540.0, 0.35, 0.94, "(P) UMZ RESEAL"),
        ]
        for sx, sy, c_a, s_a, slbl in scat_specs:
            ax_s = (left_v[0] * c_a - left_v[1] * s_a, left_v[0] * s_a + left_v[1] * c_a)
            dp_s = (-ax_s[1], ax_s[0])
            b_sc = _clip_belt_to_go_floor(sx, sy, ax_s, dp_s, u_min=-340.0, u_max=340.0, desired_len_m=420.0, depth_m=120.0)
            if b_sc is not None:
                scat_cnt += 1
                graphics_out.append({
                    "kind": "MINEFIELD_SCAT",
                    "label": slbl,
                    "pts_xy": b_sc["ring"],
                    "meta": {"unit_id": engr_unit_id, "planned": True, "length_m": b_sc["length_m"], "fire_cov_pct": b_sc["fire_cov_pct"]},
                })
    # Day-1 (or fallback if strict adapted shoulder scan missed) -> 1 corridor reseal behind bait gap
    if not is_adapted or scat_cnt == 0:
        sx = fix_cx + fwd_v[0] * 340.0
        sy = fix_cy + fwd_v[1] * 340.0
        b_sc = _clip_belt_to_go_floor(sx, sy, left_v, fwd_v, u_min=-280.0, u_max=280.0, desired_len_m=380.0, depth_m=120.0)
        if b_sc is not None:
            scat_cnt += 1
            graphics_out.append({
                "kind": "MINEFIELD_SCAT",
                "label": "(P) UMZ",
                "pts_xy": b_sc["ring"],
                "meta": {"unit_id": engr_unit_id, "planned": True, "length_m": b_sc["length_m"], "fire_cov_pct": b_sc["fire_cov_pct"]},
            })

    return {
        "graphics": graphics_out,
        "emplaced_spines": emplaced_spines,
        "summary": {
            "fix_belts": fix_cnt,
            "turn_belts": 1 if turn_belt is not None else 0,
            "at_ditch": 1 if best_ditch is not None else 0,
            "scat_belts": scat_cnt,
            "has_bait_gap": True,
            "mean_fire_cov_pct": round(float(np.mean(fire_samples)), 1) if fire_samples else 0.0,
        },
    }
