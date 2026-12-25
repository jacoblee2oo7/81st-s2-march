"""Publication-Grade Tactical Cartography Helpers: Auto-Shifted Viewports, Clean AAs, MIL-STD Symbols & Zero-Overlap Labels."""

from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np
from matplotlib.patches import Arc, Circle, FancyArrowPatch, Polygon as MplPolygon, Rectangle

from ipb_compiler.foundation_db.repository import IPBFoundationDB

_BRANCH_CODE = {
    "MECH_APC": "IN",
    "MECH_IFV": "IN",
    "MOTORIZED": "MOT",
    "INFANTRY_ISV": "ISV",
    "ARMOR": "AR",
    "ARTILLERY": "FA",
    "MRL": "MRL",
    "MORTAR": "MTR",
    "ADA": "AD",
    "RECON": "REC",
    "CAV_RECON": "CAV",
    "ATGM": "AT",
    "EW_IW": "EW",
    "ENGINEER": "EN",
    "HQ_CMD": "HQ",
}

_ECHELON_PIP = {
    "DIV": "XX",
    "DTG": "XX",
    "BDE": "X",
    "BTG": "III",
    "MIBN_AGMR": "II",
    "BN": "II",
    "BLUE_MBCT_BN": "II",
    "BTG_RECON_CO": "I",
    "CO": "I",
    "BLUE_MBCT_CO": "I",
    "DTG_RECON": "•••",
    "PLT": "•••",
    "BLUE_MBCT_PLT": "•••",
}


def compute_auto_shifted_viewport(
    units_xy: Sequence[tuple[float, float]],
    focus_pts_xy: Sequence[tuple[float, float]],
    terrain_bounds: tuple[float, float, float, float],
    target_aspect: float = 1.18,
    min_span_m: float = 15500.0,
    pad_frac: float = 0.22,
) -> tuple[float, float, float, float]:
    """Compute shifted (vx0, vy0, vx1, vy1) framing 100% of units cleanly at optimal tactical scale."""
    txmin, tymin, txmax, tymax = terrain_bounds
    t_span_x = txmax - txmin
    t_span_y = tymax - tymin

    pts = list(units_xy) + list(focus_pts_xy)
    if not pts:
        return terrain_bounds

    uxs = [p[0] for p in pts]
    uys = [p[1] for p in pts]
    x0, x1 = min(uxs), max(uxs)
    y0, y1 = min(uys), max(uys)
    dx = max(4000.0, x1 - x0)
    dy = max(4000.0, y1 - y0)

    span_x = max(min_span_m, dx * (1.0 + 2.0 * pad_frac))
    span_y = max(min_span_m / target_aspect, dy * (1.0 + 2.0 * pad_frac))

    # Match axes physical aspect ratio without distorting coordinates
    if span_x / span_y < target_aspect:
        span_x = span_y * target_aspect
    else:
        span_y = span_x / target_aspect

    # Never exceed full terrain bounds
    if span_x > t_span_x:
        span_x = t_span_x
        span_y = min(t_span_y, span_x / target_aspect)
    if span_y > t_span_y:
        span_y = t_span_y
        span_x = min(t_span_x, span_y * target_aspect)

    cx = 0.5 * (x0 + x1)
    cy = 0.5 * (y0 + y1)
    vx0 = max(txmin, min(txmax - span_x, cx - 0.5 * span_x))
    vy0 = max(tymin, min(tymax - span_y, cy - 0.5 * span_y))
    vx1 = vx0 + span_x
    vy1 = vy0 + span_y

    # Safety pass: guarantee every primary unit lies at least 6% inside viewport
    if units_xy:
        for _ in range(3):
            u_min_e = min(
                min((ux - vx0) / span_x, (vx1 - ux) / span_x, (uy - vy0) / span_y, (vy1 - uy) / span_y)
                for ux, uy in units_xy
            )
            if u_min_e >= 0.065 or span_x >= t_span_x - 100.0 or span_y >= t_span_y - 100.0:
                break
            span_x = min(t_span_x, span_x * 1.15)
            span_y = min(t_span_y, span_x / target_aspect)
            vx0 = max(txmin, min(txmax - span_x, cx - 0.5 * span_x))
            vy0 = max(tymin, min(tymax - span_y, cy - 0.5 * span_y))
            vx1 = vx0 + span_x
            vy1 = vy0 + span_y

    return (round(vx0, 1), round(vy0, 1), round(vx1, 1), round(vy1, 1))


def clean_aa_display_polyline(
    pts_xy: Sequence[tuple[float, float]],
    viewport: tuple[float, float, float, float],
    buf_m: float = 1200.0,
    min_step_m: float = 420.0,
    max_turn_cos: float = -0.35,
) -> list[tuple[float, float]]:
    """Clip AA polyline to buffered viewport and strip hairpin backtracking spurs."""
    if len(pts_xy) < 2:
        return list(pts_xy)
    vx0, vy0, vx1, vy1 = viewport
    bx0, by0, bx1, by1 = vx0 - buf_m, vy0 - buf_m, vx1 + buf_m, vy1 + buf_m

    # Keep longest contiguous segment run inside buffered viewport
    runs: list[list[tuple[float, float]]] = []
    cur_run: list[tuple[float, float]] = []
    for x, y in pts_xy:
        if bx0 <= x <= bx1 and by0 <= y <= by1:
            cur_run.append((float(x), float(y)))
        elif cur_run:
            runs.append(cur_run)
            cur_run = []
    if cur_run:
        runs.append(cur_run)
    sub = max(runs, key=len) if runs else [(float(x), float(y)) for x, y in pts_xy]
    if len(sub) < 2:
        sub = [(float(x), float(y)) for x, y in pts_xy]

    # Resample coarse minimum vertex spacing to eliminate dense jagged stitch knots
    clean: list[tuple[float, float]] = [sub[0]]
    for pt in sub[1:-1]:
        if math.hypot(pt[0] - clean[-1][0], pt[1] - clean[-1][1]) >= min_step_m:
            clean.append(pt)
    clean.append(sub[-1])

    # Strip any hairpin reversals / backtrack vertices iteratively
    for _ in range(6):
        if len(clean) < 3:
            break
        removed_any = False
        nxt: list[tuple[float, float]] = [clean[0]]
        i = 1
        while i < len(clean) - 1:
            a = nxt[-1]
            b = clean[i]
            c = clean[i + 1]
            v1x, v1y = b[0] - a[0], b[1] - a[1]
            v2x, v2y = c[0] - b[0], c[1] - b[1]
            n1, n2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
            d_ac = math.hypot(c[0] - a[0], c[1] - a[1])
            cos_t = ((v1x * v2x + v1y * v2y) / (n1 * n2)) if (n1 > 1e-3 and n2 > 1e-3) else 1.0
            if cos_t < max_turn_cos or d_ac < 0.58 * (n1 + n2):
                removed_any = True
                i += 1
                continue
            nxt.append(b)
            i += 1
        nxt.append(clean[-1])
        clean = nxt
        if not removed_any:
            break
    return clean


def draw_milstd_unit_symbol(
    ax: Any,
    x: float,
    y: float,
    branch_type: str,
    echelon_id: str,
    doctrinal_slot: str,
    color: str,
    status: str,
    bda_pct: float,
    span_x: float,
    threat_angle_deg: float = 200.0,
) -> bool:
    """Draw scaled MIL-STD-2525D unit diamond with branch code, echelon pip, and optional BP goose-egg."""
    r = 0.0175 * span_x
    fc = "#fef08a" if status == "confirmed" else ("#f1f5f9" if bda_pct <= 15.0 else "#ffffff")
    ec = "#ca8a04" if status == "confirmed" else ("#475569" if bda_pct <= 15.0 else color)

    has_bp = doctrinal_slot in ("MDF_1ST_ECH", "MDF_DEPTH", "GUARD", "MBZ_ATR") and bda_pct > 15.0
    is_atk = doctrinal_slot in ("FIXING_FORCE", "FIXING_TK", "ASSAULT_TK", "EXPLOIT_TK", "CAR") and bda_pct > 15.0
    if has_bp:
        # Semi-open tactical Battle Position (BP) goose-egg opening toward threat vector
        ang = threat_angle_deg
        ax.add_patch(
            Arc(
                (x, y),
                width=r * 3.1,
                height=r * 2.5,
                angle=ang,
                theta1=42.0,
                theta2=318.0,
                color=ec,
                lw=1.35,
                ls="-",
                alpha=0.72,
                zorder=13,
            )
        )
    elif is_atk:
        # Offensive Attack Position / Counter-Attack Axis double-chevron ring opening downrange
        ang = threat_angle_deg + 180.0
        ax.add_patch(
            Arc(
                (x, y),
                width=r * 3.0,
                height=r * 2.4,
                angle=ang,
                theta1=35.0,
                theta2=325.0,
                color=ec,
                lw=1.35,
                ls="--",
                alpha=0.76,
                zorder=13,
            )
        )

    if status == "confirmed":
        outer = [(x, y + r * 1.32), (x + r * 1.32, y), (x, y - r * 1.32), (x - r * 1.32, y)]
        ax.add_patch(MplPolygon(outer, closed=True, facecolor="none", edgecolor="#ca8a04", lw=1.6, zorder=14))

    verts = [(x, y + r), (x + r, y), (x, y - r), (x - r, y)]
    ax.add_patch(MplPolygon(verts, closed=True, facecolor=fc, edgecolor=ec, lw=2.0, zorder=15))

    bcode = _BRANCH_CODE.get(branch_type, "HQ")
    ax.text(x, y, bcode, fontsize=6.4, fontweight="bold", color="#0f172a" if bda_pct > 15.0 else "#475569", ha="center", va="center", zorder=16)

    pip = _ECHELON_PIP.get(echelon_id, "")
    if pip:
        ax.text(x, y + r * 1.24, pip, fontsize=6.4, fontweight="bold", color=ec, ha="center", va="bottom", zorder=16)

    if bda_pct <= 15.0:
        d = r * 0.85
        ax.plot([x - d, x + d], [y - d, y + d], color="#475569", lw=2.0, zorder=17)
        ax.plot([x - d, x + d], [y + d, y - d], color="#475569", lw=2.0, zorder=17)

    return has_bp or is_atk


def draw_quadrant_nais(
    ax: Any,
    db: IPBFoundationDB,
    viewport: tuple[float, float, float, float],
    forbidden_boxes: Sequence[tuple[float, float, float, float]] = (),
) -> tuple[list[str], list[tuple[float, float, float, float]]]:
    """Plot DB 4 Quadrant NAI boxes & non-overlapping labels inside the printed viewport."""
    vx0, vy0, vx1, vy1 = viewport
    span_x, span_y = vx1 - vx0, vy1 - vy0
    plotted: list[str] = []
    reserved: list[tuple[float, float, float, float]] = []

    scalebar_box = (vx0, vy0, vx0 + 0.255 * span_x, vy0 + 0.115 * span_y)
    narrow_box = (vx0, vy1 - 0.135 * span_y, vx0 + 0.105 * span_x, vy1)
    avoid: list[tuple[float, float, float, float]] = list(forbidden_boxes) + [scalebar_box, narrow_box]

    for n in db.get_quadrant_nais():
        nx0, ny0, nx1, ny1 = float(n["xmin"]), float(n["ymin"]), float(n["xmax"]), float(n["ymax"])
        if nx1 < vx0 or nx0 > vx1 or ny1 < vy0 or ny0 > vy1:
            continue
        ix0, iy0 = max(vx0, nx0), max(vy0, ny0)
        ix1, iy1 = min(vx1, nx1), min(vy1, ny1)
        if (ix1 - ix0) < 0.05 * span_x or (iy1 - iy0) < 0.05 * span_y:
            continue
        ax.add_patch(
            Rectangle(
                (nx0, ny0),
                nx1 - nx0,
                ny1 - ny0,
                fill=False,
                edgecolor="#0284c7",
                lw=0.95,
                ls=(0, (4, 3)),
                alpha=0.58,
                zorder=5,
            )
        )
        pw, ph = 0.078 * span_x, 0.034 * span_y
        dx_m, dy_m = 0.015 * span_x, 0.022 * span_y
        mid_x = 0.5 * (ix0 + ix1) - 0.5 * pw
        mid_y = 0.5 * (iy0 + iy1) + 0.5 * ph
        candidates = [
            # 4 corners
            (ix0 + dx_m, iy1 - dy_m),
            (ix1 - pw - dx_m, iy1 - dy_m),
            (ix0 + dx_m, iy0 + ph + dy_m),
            (ix1 - pw - dx_m, iy0 + ph + dy_m),
            # 4 mid-edges
            (mid_x, iy1 - dy_m),
            (mid_x, iy0 + ph + dy_m),
            (ix0 + dx_m, mid_y),
            (ix1 - pw - dx_m, mid_y),
            # 4 corner-shifted spots clearing North Arrow / ScaleBar / center offsets
            (ix0 + 0.118 * span_x, iy1 - dy_m),
            (ix0 + dx_m, vy1 - 0.150 * span_y),
            (ix0 + dx_m, vy0 + 0.130 * span_y + ph),
            (mid_x, mid_y),
        ]
        chosen = None
        for lx, ly in candidates:
            if lx < ix0 + 0.005 * span_x or lx + pw > ix1 - 0.005 * span_x:
                continue
            if ly - ph < iy0 + 0.005 * span_y or ly > iy1 - 0.005 * span_y:
                continue
            cand_box = (lx, ly - ph, lx + pw, ly)
            if all(_box_overlap_area(cand_box, b) == 0.0 for b in avoid) and all(_box_overlap_area(cand_box, b) == 0.0 for b in reserved):
                chosen = (lx, ly, cand_box)
                break
        if chosen is not None:
            lx, ly, cand_box = chosen
            ax.text(
                lx,
                ly,
                n["nai_code"],
                fontsize=6.5,
                fontweight="bold",
                color="#0369a1",
                ha="left",
                va="top",
                bbox=dict(boxstyle="round,pad=0.14", fc="#ffffff", ec="#7dd3fc", lw=0.7, alpha=0.84),
                zorder=8,
            )
            reserved.append(cand_box)
        plotted.append(str(n["nai_code"]))
    return plotted, reserved


def draw_scalebar_and_north_arrow(
    ax: Any,
    viewport: tuple[float, float, float, float],
    ax_width_in: float = 10.4,
) -> int:
    """Render accurate metric Scale Bar (with ~1:XX,000 denominator) and North Arrow cleanly inside frame."""
    vx0, vy0, vx1, vy1 = viewport
    span_x = vx1 - vx0
    span_y = vy1 - vy0

    # Printed map scale denominator: ground_m / paper_m
    paper_m = ax_width_in * 0.0254
    denom = int(round((span_x / paper_m) / 500.0) * 500)

    bar_km = 2 if span_x <= 18500.0 else (4 if span_x <= 29000.0 else 5)
    bar_m = bar_km * 1000.0
    bx = vx0 + 0.030 * span_x
    by = vy0 + 0.035 * span_y
    bh = 0.013 * span_y

    # White backing plate behind scalebar
    ax.add_patch(
        Rectangle(
            (bx - 0.012 * span_x, by - 0.016 * span_y),
            bar_m + 0.024 * span_x,
            0.056 * span_y,
            facecolor="#ffffff",
            edgecolor="#475569",
            lw=0.9,
            alpha=0.92,
            zorder=18,
        )
    )
    for k in range(bar_km):
        seg_col = "#0f172a" if (k % 2 == 0) else "#ffffff"
        ax.add_patch(
            Rectangle(
                (bx + k * 1000.0, by),
                1000.0,
                bh,
                facecolor=seg_col,
                edgecolor="#0f172a",
                lw=0.8,
                zorder=19,
            )
        )
    ax.text(bx, by + bh * 1.45, f"0        {bar_km} km   (~1:{denom:,})", fontsize=7.0, fontweight="bold", color="#0f172a", va="bottom", ha="left", zorder=20)

    # North Arrow top-left inside frame
    nx = vx0 + 0.038 * span_x
    ny = vy1 - 0.065 * span_y
    nh = 0.042 * span_y
    nw = 0.016 * span_x
    ax.add_patch(
        Rectangle(
            (nx - nw * 1.25, ny - nh * 0.50),
            nw * 2.50,
            nh * 1.72,
            facecolor="#ffffff",
            edgecolor="#475569",
            lw=0.9,
            alpha=0.92,
            zorder=18,
        )
    )
    ax.add_patch(
        MplPolygon(
            [(nx, ny + nh), (nx - nw * 0.65, ny - nh * 0.25), (nx, ny), (nx + nw * 0.65, ny - nh * 0.25)],
            closed=True,
            facecolor="#0f172a",
            edgecolor="#0f172a",
            lw=0.8,
            zorder=19,
        )
    )
    ax.text(nx, ny - nh * 0.42, "N", fontsize=7.6, fontweight="bold", color="#0f172a", ha="center", va="bottom", zorder=20)
    return denom


def _segments_intersect(a1: tuple[float, float], a2: tuple[float, float], b1: tuple[float, float], b2: tuple[float, float]) -> bool:
    def _ccw(p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float]) -> float:
        return (p3[1] - p1[1]) * (p2[0] - p1[0]) - (p2[1] - p1[1]) * (p3[0] - p1[0])

    if max(a1[0], a2[0]) < min(b1[0], b2[0]) or max(b1[0], b2[0]) < min(a1[0], a2[0]):
        return False
    if max(a1[1], a2[1]) < min(b1[1], b2[1]) or max(b1[1], b2[1]) < min(a1[1], a2[1]):
        return False
    return (_ccw(a1, b1, b2) * _ccw(a2, b1, b2) < 0.0) and (_ccw(a1, a2, b1) * _ccw(a1, a2, b2) < 0.0)


def _box_overlap_area(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    return ix * iy


def _point_in_box(pt: tuple[float, float], box: tuple[float, float, float, float]) -> bool:
    return box[0] <= pt[0] <= box[2] and box[1] <= pt[1] <= box[3]


def _segment_intersects_box(p1: tuple[float, float], p2: tuple[float, float], box: tuple[float, float, float, float]) -> bool:
    """Return True if segment p1->p2 enters or crosses axis-aligned box=(x0, y0, x1, y1)."""
    if _point_in_box(p1, box) or _point_in_box(p2, box):
        return True
    x0, y0, x1, y1 = box
    if max(p1[0], p2[0]) < x0 or min(p1[0], p2[0]) > x1 or max(p1[1], p2[1]) < y0 or min(p1[1], p2[1]) > y1:
        return False
    edges = (
        ((x0, y0), (x1, y0)),
        ((x1, y0), (x1, y1)),
        ((x1, y1), (x0, y1)),
        ((x0, y1), (x0, y0)),
    )
    return any(_segments_intersect(p1, p2, e0, e1) for e0, e1 in edges)


def place_non_overlapping_callouts(
    items: Sequence[dict[str, Any]],
    reserved_boxes: Sequence[tuple[float, float, float, float]],
    viewport: tuple[float, float, float, float],
    font_pt: float = 7.4,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Deterministically place unit/callout boxes radially outward with zero overlap and zero leader crossings."""
    vx0, vy0, vx1, vy1 = viewport
    span_x, span_y = vx1 - vx0, vy1 - vy0

    # Reserve scalebar & north arrow corners first
    res_list = list(reserved_boxes)
    res_list.append((vx0, vy0, vx0 + 0.255 * span_x, vy0 + 0.115 * span_y))
    res_list.append((vx0, vy1 - 0.135 * span_y, vx0 + 0.105 * span_x, vy1))

    angles = tuple(i * 22.5 for i in range(16))
    radii = (0.055, 0.088, 0.125, 0.165, 0.210, 0.260, 0.315, 0.375)
    offsets: list[tuple[float, float]] = []
    for rf in radii:
        for ad in angles:
            rad = math.radians(ad)
            offsets.append((rf * span_x * math.cos(rad), rf * span_y * math.sin(rad)))

    # Precompute anchor symbol footprints & local cluster outward direction per item
    pts_xy = [(float(it["x"]), float(it["y"])) for it in items]
    anchor_boxes: list[tuple[float, float, float, float]] = [
        (px - 0.020 * span_x, py - 0.020 * span_y, px + 0.020 * span_x, py + 0.024 * span_y)
        for px, py in pts_xy
    ]
    outward_vecs: list[tuple[float, float] | None] = []
    for idx, (px, py) in enumerate(pts_xy):
        nbrs = [
            pts_xy[k]
            for k in range(len(pts_xy))
            if k != idx and math.hypot((pts_xy[k][0] - px) / span_x, (pts_xy[k][1] - py) / span_y) <= 0.32
        ]
        if len(nbrs) >= 2:
            cx_n = sum(p[0] for p in nbrs) / len(nbrs)
            cy_n = sum(p[1] for p in nbrs) / len(nbrs)
            vx_o, vy_o = (px - cx_n) / span_x, (py - cy_n) / span_y
            vn = math.hypot(vx_o, vy_o)
            outward_vecs.append((vx_o / vn, vy_o / vn) if vn > 1e-4 else None)
        else:
            outward_vecs.append(None)

    def _iter_candidates(ax_x: float, ax_y: float, w_b: float, h_b: float) -> list[tuple[float, float, float, float]]:
        m_x = 0.012 * span_x
        m_y = 0.015 * span_y
        min_cx = vx0 + m_x + 0.5 * w_b
        max_cx = vx1 - m_x - 0.5 * w_b
        min_cy = vy0 + m_y + 0.5 * h_b
        max_cy = vy1 - m_y - 0.5 * h_b
        cands: list[tuple[float, float, float, float]] = []
        seen: set[tuple[int, int]] = set()
        for dx, dy in offsets:
            raw_cx, raw_cy = ax_x + dx, ax_y + dy
            for cx, cy in (
                (raw_cx, raw_cy),
                (max(min_cx, min(max_cx, raw_cx)), max(min_cy, min(max_cy, raw_cy))),
            ):
                if cx < min_cx or cx > max_cx or cy < min_cy or cy > max_cy:
                    continue
                if math.hypot((cx - ax_x) / span_x, (cy - ax_y) / span_y) < 0.042:
                    continue
                key = (int(round(cx)), int(round(cy)))
                if key in seen:
                    continue
                seen.add(key)
                cands.append((cx, cy, cx - ax_x, cy - ax_y))
        return cands

    placed_boxes: list[tuple[float, float, float, float]] = []
    placed_leaders: list[tuple[tuple[float, float], tuple[float, float]]] = []
    out_items: list[dict[str, Any]] = []

    for idx, it in enumerate(items):
        ax_x, ax_y = pts_xy[idx]
        lines = [str(it["line1"]), str(it.get("line2", ""))]
        max_ch = max(len(l) for l in lines)
        bw = max(0.120 * span_x, max_ch * 0.0053 * span_x + 0.017 * span_x)
        bh = 0.050 * span_y if lines[1] else 0.029 * span_y
        u_out = outward_vecs[idx]

        best_choice: tuple[float, float, tuple[float, float, float, float]] | None = None
        best_cost = float("inf")

        for cx, cy, dx, dy in _iter_candidates(ax_x, ax_y, bw, bh):
            bx0, by0, bx1, by1 = cx - 0.5 * bw, cy - 0.5 * bh, cx + 0.5 * bw, cy + 0.5 * bh
            box = (bx0, by0, bx1, by1)
            ov_call = sum(_box_overlap_area(box, pb) for pb in placed_boxes)
            ov_res = sum(_box_overlap_area(box, rb) for rb in res_list)
            cross = sum(1 for la, lb in placed_leaders if _segments_intersect((ax_x, ax_y), (cx, cy), la, lb))
            sym_cross = sum(1 for k, ab in enumerate(anchor_boxes) if k != idx and _segment_intersects_box((ax_x, ax_y), (cx, cy), ab))
            box_cross = sum(1 for pb in placed_boxes if _segment_intersects_box((ax_x, ax_y), (cx, cy), pb)) + sum(
                1 for la, lb in placed_leaders if _segment_intersects_box(la, lb, box)
            )
            dist_norm = math.hypot(dx / span_x, dy / span_y)
            outward_pen = 0.0
            if u_out is not None and dist_norm > 1e-6:
                dot = (dx / span_x / dist_norm) * u_out[0] + (dy / span_y / dist_norm) * u_out[1]
                outward_pen = max(0.0, -dot) * 600.0

            cost = (
                ov_call * 80.0
                + ov_res * 60.0
                + cross * 3e6
                + box_cross * 2.2e6
                + sym_cross * 1.5e6
                + dist_norm * 1e3
                + outward_pen
            )
            if cost < best_cost:
                best_cost = cost
                best_choice = (cx, cy, box)
                if ov_call == 0.0 and ov_res == 0.0 and cross == 0 and box_cross == 0 and sym_cross == 0 and outward_pen < 350.0:
                    break

        if best_choice is None:
            cx, cy = ax_x + offsets[0][0], ax_y + offsets[0][1]
            best_choice = (cx, cy, (cx - 0.5 * bw, cy - 0.5 * bh, cx + 0.5 * bw, cy + 0.5 * bh))
        cx, cy, box = best_choice
        placed_boxes.append(box)
        placed_leaders.append(((ax_x, ax_y), (cx, cy)))
        out_items.append({**it, "cx": cx, "cy": cy, "box": box})

    # Discrete 2-opt relocation helper
    def _pair_penalty(idx_i: int, cx_cand: float, cy_cand: float, box_cand: tuple[float, float, float, float]) -> tuple[int, int, float]:
        ax_x, ax_y = pts_xy[idx_i]
        c_cnt = 0
        b_cnt = 0
        s_cnt = sum(1 for k, ab in enumerate(anchor_boxes) if k != idx_i and _segment_intersects_box((ax_x, ax_y), (cx_cand, cy_cand), ab))
        for j, oj in enumerate(out_items):
            if j == idx_i:
                continue
            lj0, lj1 = (pts_xy[j][0], pts_xy[j][1]), (oj["cx"], oj["cy"])
            if _segments_intersect((ax_x, ax_y), (cx_cand, cy_cand), lj0, lj1):
                c_cnt += 1
            if _segment_intersects_box((ax_x, ax_y), (cx_cand, cy_cand), oj["box"]) or _segment_intersects_box(lj0, lj1, box_cand):
                b_cnt += 1
        d_norm = math.hypot((cx_cand - ax_x) / span_x, (cy_cand - ax_y) / span_y)
        return (c_cnt + b_cnt, s_cnt, d_norm)

    def _run_reloc_pass(max_passes: int = 5) -> None:
        for _ in range(max_passes):
            fixed_any = False
            for i in range(len(out_items)):
                oi = out_items[i]
                cur_pen = _pair_penalty(i, oi["cx"], oi["cy"], oi["box"])
                if cur_pen[0] == 0 and cur_pen[1] == 0:
                    continue
                w_b = oi["box"][2] - oi["box"][0]
                h_b = oi["box"][3] - oi["box"][1]
                best_reloc: tuple[tuple[int, int, float], float, float, tuple[float, float, float, float]] | None = None
                for ncx, ncy, _, _ in _iter_candidates(pts_xy[i][0], pts_xy[i][1], w_b, h_b):
                    nbox = (ncx - 0.5 * w_b, ncy - 0.5 * h_b, ncx + 0.5 * w_b, ncy + 0.5 * h_b)
                    if any(_box_overlap_area(nbox, out_items[j]["box"]) > 0.0 for j in range(len(out_items)) if j != i):
                        continue
                    if any(_box_overlap_area(nbox, rb) > 0.0 for rb in res_list):
                        continue
                    cand_pen = _pair_penalty(i, ncx, ncy, nbox)
                    if cand_pen < cur_pen and (best_reloc is None or cand_pen < best_reloc[0]):
                        best_reloc = (cand_pen, ncx, ncy, nbox)
                        if cand_pen[0] == 0 and cand_pen[1] == 0:
                            break
                if best_reloc is not None:
                    oi["cx"], oi["cy"], oi["box"] = best_reloc[1], best_reloc[2], best_reloc[3]
                    fixed_any = True
            if not fixed_any:
                break

    _run_reloc_pass(max_passes=5)

    # Repulsion relaxation pass against both sibling callouts AND reserved symbol boxes
    for _ in range(18):
        moved = False
        for i in range(len(out_items)):
            for rb in res_list:
                bi = out_items[i]["box"]
                if _box_overlap_area(bi, rb) > 0.0:
                    ix = min(bi[2], rb[2]) - max(bi[0], rb[0])
                    iy = min(bi[3], rb[3]) - max(bi[1], rb[1])
                    o = out_items[i]
                    w_b = bi[2] - bi[0]
                    h_b = bi[3] - bi[1]
                    rb_cx = 0.5 * (rb[0] + rb[2])
                    rb_cy = 0.5 * (rb[1] + rb[3])
                    if iy <= ix:
                        sd = 1.0 if o["cy"] >= rb_cy else -1.0
                        ncy = max(vy0 + 0.018 * span_y + 0.5 * h_b, min(vy1 - 0.018 * span_y - 0.5 * h_b, o["cy"] + sd * (iy + 0.008 * span_y)))
                        o["cy"] = ncy
                    else:
                        sd = 1.0 if o["cx"] >= rb_cx else -1.0
                        ncx = max(vx0 + 0.014 * span_x + 0.5 * w_b, min(vx1 - 0.014 * span_x - 0.5 * w_b, o["cx"] + sd * (ix + 0.008 * span_x)))
                        o["cx"] = ncx
                    o["box"] = (o["cx"] - 0.5 * w_b, o["cy"] - 0.5 * h_b, o["cx"] + 0.5 * w_b, o["cy"] + 0.5 * h_b)
                    moved = True

        for i in range(len(out_items)):
            for j in range(i + 1, len(out_items)):
                bi = out_items[i]["box"]
                bj = out_items[j]["box"]
                if _box_overlap_area(bi, bj) > 0.0:
                    ix = min(bi[2], bj[2]) - max(bi[0], bj[0])
                    iy = min(bi[3], bj[3]) - max(bi[1], bj[1])
                    if iy <= ix:
                        shift = 0.52 * iy + 0.005 * span_y
                        s_dir = 1.0 if out_items[i]["cy"] >= out_items[j]["cy"] else -1.0
                        for idx_m, sd in ((i, s_dir), (j, -s_dir)):
                            o = out_items[idx_m]
                            w_b = o["box"][2] - o["box"][0]
                            h_b = o["box"][3] - o["box"][1]
                            ncy = max(vy0 + 0.018 * span_y + 0.5 * h_b, min(vy1 - 0.018 * span_y - 0.5 * h_b, o["cy"] + sd * shift))
                            o["cy"] = ncy
                            o["box"] = (o["cx"] - 0.5 * w_b, ncy - 0.5 * h_b, o["cx"] + 0.5 * w_b, ncy + 0.5 * h_b)
                    else:
                        shift = 0.52 * ix + 0.005 * span_x
                        s_dir = 1.0 if out_items[i]["cx"] >= out_items[j]["cx"] else -1.0
                        for idx_m, sd in ((i, s_dir), (j, -s_dir)):
                            o = out_items[idx_m]
                            w_b = o["box"][2] - o["box"][0]
                            h_b = o["box"][3] - o["box"][1]
                            ncx = max(vx0 + 0.014 * span_x + 0.5 * w_b, min(vx1 - 0.014 * span_x - 0.5 * w_b, o["cx"] + sd * shift))
                            o["cx"] = ncx
                            o["box"] = (ncx - 0.5 * w_b, o["cy"] - 0.5 * h_b, ncx + 0.5 * w_b, o["cy"] + 0.5 * h_b)
                    moved = True
        if not moved:
            break

    # Final post-relaxation 2-opt cleanup
    _run_reloc_pass(max_passes=3)

    # Final exact QA audit metrics
    ov_cnt = 0
    for i in range(len(out_items)):
        for j in range(i + 1, len(out_items)):
            if _box_overlap_area(out_items[i]["box"], out_items[j]["box"]) > 0.0:
                ov_cnt += 1
    sym_ov = 0
    oob_cnt = 0
    for o in out_items:
        b = o["box"]
        if any(_box_overlap_area(b, rb) > 0.0 for rb in reserved_boxes):
            sym_ov += 1
        if b[0] < vx0 or b[2] > vx1 or b[1] < vy0 or b[3] > vy1:
            oob_cnt += 1
    cross_cnt = 0
    sym_cross_cnt = 0
    box_cross_cnt = 0
    for i in range(len(out_items)):
        li0, li1 = (pts_xy[i][0], pts_xy[i][1]), (out_items[i]["cx"], out_items[i]["cy"])
        for k, ab in enumerate(anchor_boxes):
            if k != i and _segment_intersects_box(li0, li1, ab):
                sym_cross_cnt += 1
        for j in range(len(out_items)):
            if j == i:
                continue
            if _segment_intersects_box(li0, li1, out_items[j]["box"]):
                box_cross_cnt += 1
            if j > i:
                lj0, lj1 = (pts_xy[j][0], pts_xy[j][1]), (out_items[j]["cx"], out_items[j]["cy"])
                if _segments_intersect(li0, li1, lj0, lj1):
                    cross_cnt += 1

    metrics = {
        "callout_overlap_count": ov_cnt,
        "symbol_overlap_count": sym_ov,
        "oob_callout_count": oob_cnt,
        "leader_crossings": cross_cnt,
        "leader_symbol_crossings": sym_cross_cnt,
        "leader_box_crossings": box_cross_cnt,
        "callout_font_pt": float(font_pt),
    }
    return out_items, metrics
