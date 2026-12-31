"""Layer 3: Blue Scheme of Maneuver Overlay anchored onto L2 Avenues of Approach."""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from ipb_compiler.contracts import (
    AvenueOfApproach,
    BDEProfile,
    BlueScheme,
    BlueUnitAssignment,
)


def sample_aa_point_and_tangent(
    waypoints_xy: Sequence[tuple[float, float]],
    dist_km: float,
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Return (x, y) and unit tangent vector (ux, uy) at dist_km along AA polyline."""
    arr = np.asarray(waypoints_xy, dtype=np.float64)
    if len(arr) < 2:
        p = (float(arr[0, 0]), float(arr[0, 1]))
        return p, (1.0, 0.0)
    diffs = np.diff(arr, axis=0)
    seg_lens_km = np.hypot(diffs[:, 0], diffs[:, 1]) / 1000.0
    cum_km = np.concatenate([[0.0], np.cumsum(seg_lens_km)])
    target_km = max(0.0, min(float(cum_km[-1]), dist_km))
    idx = int(np.searchsorted(cum_km[1:], target_km, side="right"))
    idx = min(idx, len(diffs) - 1)
    seg_len = max(1e-6, seg_lens_km[idx])
    frac = (target_km - cum_km[idx]) / seg_len
    px = float(arr[idx, 0] + frac * diffs[idx, 0])
    py = float(arr[idx, 1] + frac * diffs[idx, 1])
    norm = math.hypot(float(diffs[idx, 0]), float(diffs[idx, 1])) or 1.0
    ux = float(diffs[idx, 0] / norm)
    uy = float(diffs[idx, 1] / norm)
    return (round(px, 1), round(py, 1)), (ux, uy)


def build_blue_scheme(
    blue_aas: Sequence[AvenueOfApproach],
    blue_profile: BDEProfile,
    main_effort_aa_id: str | None = None,
    ld_km: float = 0.8,
) -> BlueScheme:
    """Assign Blue ISV BNs & MFRC onto ranked Blue AAs and compute FLOT/dismount geometry."""
    if not blue_aas:
        raise ValueError("build_blue_scheme requires at least one Avenue of Approach")

    # Sort N -> S by starting Y so BN-1 is North, BN-2 Center/ME, BN-3 South when 3 AAs exist
    sorted_ns = sorted(blue_aas, key=lambda a: -a.waypoints_xy[0][1])
    if main_effort_aa_id is None:
        # Default Main Effort to center AA if 3 AAs, else rank-1 AA
        me_aa = sorted_ns[1] if len(sorted_ns) >= 3 else min(sorted_ns, key=lambda a: a.rank)
        main_effort_aa_id = me_aa.id

    units: list[BlueUnitAssignment] = []
    flot_pts: list[tuple[float, float]] = []
    obj_pts: list[tuple[float, float]] = []
    dismt_pts: list[tuple[float, float]] = []

    bn_names = ["BN-1 (ISV NORTH)", "BN-2 (ISV MAIN)", "BN-3 (ISV SOUTH)"]
    for i, aa in enumerate(sorted_ns):
        label = bn_names[i] if i < len(bn_names) else f"BN-{i+1} (ISV)"
        if aa.id == main_effort_aa_id and "(ISV MAIN)" not in label:
            label = f"BN-{i+1} (ISV MAIN)"
        is_me = aa.id == main_effort_aa_id
        ld_xy, vec = sample_aa_point_and_tangent(aa.waypoints_xy, ld_km)
        dismt_km = max(ld_km + 1.0, (aa.length_km * 0.42) - (blue_profile.dismount_standoff_m / 1000.0))
        dismt_xy, _ = sample_aa_point_and_tangent(aa.waypoints_xy, dismt_km)
        obj_xy = (round(float(aa.waypoints_xy[-1][0]), 1), round(float(aa.waypoints_xy[-1][1]), 1))

        units.append(
            BlueUnitAssignment(
                id=f"blue_bn_{i+1}",
                label=label,
                aa_id=aa.id,
                unit_type="BN_ME" if is_me else "BN_SE",
                ld_xy=ld_xy,
                dismount_xy=dismt_xy,
                obj_xy=obj_xy,
                approach_vec=vec,
            )
        )
        # FLOT observer belt along LD + first 2.5km lead points
        for s_km in (0.4, ld_km, ld_km + 1.2):
            pt, _ = sample_aa_point_and_tangent(aa.waypoints_xy, s_km)
            flot_pts.append(pt)
        dismt_pts.append(dismt_xy)
        obj_pts.append(obj_xy)

    # MFRC Reconnaissance Squadron pulls forward along seam between N and Main Effort AAs
    me_u = next((u for u in units if u.unit_type == "BN_ME"), units[0])
    mfrc_pt, mfrc_vec = sample_aa_point_and_tangent(
        next(a for a in sorted_ns if a.id == me_u.aa_id).waypoints_xy,
        ld_km + 1.6,
    )
    if len(units) >= 2:
        # Nudge northward halfway toward BN-1 seam for counter-recon flank coverage
        n_u = units[0]
        mfrc_pt = (round(0.5 * (mfrc_pt[0] + n_u.ld_xy[0]) + 600.0, 1), round(0.5 * (mfrc_pt[1] + n_u.ld_xy[1]), 1))
    units.append(
        BlueUnitAssignment(
            id="blue_mfrc",
            label="MFRC (M/81 CAV)",
            aa_id=me_u.aa_id,
            unit_type="MFRC",
            ld_xy=mfrc_pt,
            dismount_xy=mfrc_pt,
            obj_xy=me_u.dismount_xy,
            approach_vec=mfrc_vec,
        )
    )
    flot_pts.append(mfrc_pt)

    # Interpolate vertical segments between consecutive BN LD points so Blue FLOT forms a coherent line
    ld_sorted = sorted([u.ld_xy for u in units if u.unit_type != "MFRC"], key=lambda p: p[1])
    for a, b in zip(ld_sorted[:-1], ld_sorted[1:]):
        for t in (0.25, 0.5, 0.75):
            flot_pts.append((round(a[0] + t * (b[0] - a[0]), 1), round(a[1] + t * (b[1] - a[1]), 1)))

    # Net overall Blue approach vector
    vx = float(np.mean([u.approach_vec[0] for u in units if u.unit_type != "MFRC"]))
    vy = float(np.mean([u.approach_vec[1] for u in units if u.unit_type != "MFRC"]))
    nrm = math.hypot(vx, vy) or 1.0

    return BlueScheme(
        profile=blue_profile,
        aas=tuple(sorted_ns),
        main_effort_aa_id=main_effort_aa_id,
        units=tuple(units),
        flot_points_xy=tuple(flot_pts),
        objective_points_xy=tuple(obj_pts),
        dismount_points_xy=tuple(dismt_pts),
        net_approach_vec=(vx / nrm, vy / nrm),
    )
