"""
FM 1-02.2 / ATP 3-90.8 Tactical Control Measures & Mission Task Graphics Engine.

Pure-vector, self-contained inline SVG primitives for white-paper L0 DOCTEMPs
and tactical overlays.

Engineering invariants:
- Pure SVG path/polyline/polygon/circle geometry (ZERO <defs>/<marker> IDs,
  eliminating cross-SVG ID collisions when embedded inline in HTML catalogs).
- ZERO preserveAspectRatio="none" anywhere.
- Strict minimum font floor >= 13.2 px (>= 13.5 px on TRP, Phase Line, DP, and
  unboxed map control labels) so 11x17 print scaling (~0.71x) stays >= 9.3 pt.
- Crisp white text halos via paint-order="stroke" for unboxed map typography.
- Compass azimuth convention for facing_deg: 0=North (up), 90=East (right),
  180=South (down), 270=West (left).
"""

from __future__ import annotations

import argparse
import html
import math
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple

Point = Tuple[float, float]

FONT_TACTICAL = "Inter, -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif"
FONT_MONO = "'JetBrains Mono', 'SFMono-Regular', Menlo, Consolas, monospace"

MIN_SVG_FONT_PX = 13.2

# Standard FM 1-02.2 / ATP 3-90.8 white-paper palette (zero UTM-pattern hex codes)
HOSTILE_RED = "#B91C1C"
HOSTILE_RED_DARK = "#991B1B"
FRIENDLY_BLUE = "#1D4ED8"
FRIENDLY_BLUE_DARK = "#1E40AF"
OBSTACLE_GREEN = "#15803D"
OBSTACLE_GREEN_DARK = "#166534"
CONTROL_SLATE = "#1E293B"
PHASE_SLATE = "#334155"


# ---------------------------------------------------------------------------
# Internal vector & typography helpers
# ---------------------------------------------------------------------------

def _esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def _clamp_font(px: float, floor: float = MIN_SVG_FONT_PX) -> float:
    return max(float(px), float(floor))


def _compass_unit(az_deg: float) -> Tuple[float, float]:
    """Return SVG unit vector (dx, dy) for compass bearing (0=N, 90=E, 180=S, 270=W)."""
    rad = math.radians(az_deg)
    return math.sin(rad), -math.cos(rad)


def _norm_readable_angle(deg: float) -> float:
    """Normalize text rotation into (-90, +90] so labels never render upside down."""
    a = ((deg + 180.0) % 360.0) - 180.0
    if a > 90.0:
        a -= 180.0
    elif a <= -90.0:
        a += 180.0
    return a


def _halo_text(
    x: float,
    y: float,
    text: str,
    *,
    fill: str,
    font_size: float = 14.0,
    font_weight: int = 800,
    font_family: str = FONT_TACTICAL,
    anchor: str = "middle",
    baseline: str = "central",
    halo_width: float = 4.2,
    letter_spacing: float = 0.0,
    rotate_deg: Optional[float] = None,
    line_height_mult: float = 1.18,
) -> str:
    """Render crisp unboxed haloed text (supports multi-line '\\n' strings)."""
    if not text or not text.strip():
        return ""
    fs = _clamp_font(font_size)
    lines = [ln for ln in str(text).split("\n") if ln.strip() != ""]
    if not lines:
        return ""

    ls_attr = f' letter-spacing="{letter_spacing:.2f}"' if letter_spacing else ""
    rot_attr = f' transform="rotate({rotate_deg:.1f} {x:.1f} {y:.1f})"' if rotate_deg is not None else ""

    if len(lines) == 1:
        return (
            f'<text x="{x:.1f}" y="{y:.1f}" font-family="{font_family}" '
            f'font-size="{fs:.1f}" font-weight="{font_weight}" fill="{fill}" '
            f'text-anchor="{anchor}" dominant-baseline="{baseline}" '
            f'stroke="#FFFFFF" stroke-width="{halo_width:.1f}" '
            f'paint-order="stroke" stroke-linejoin="round"{ls_attr}{rot_attr}>'
            f'{_esc(lines[0])}</text>'
        )

    step = fs * line_height_mult
    start_y = y - step * (len(lines) - 1) / 2.0
    parts = [
        f'<text x="{x:.1f}" y="{start_y:.1f}" font-family="{font_family}" '
        f'font-size="{fs:.1f}" font-weight="{font_weight}" fill="{fill}" '
        f'text-anchor="{anchor}" dominant-baseline="{baseline}" '
        f'stroke="#FFFFFF" stroke-width="{halo_width:.1f}" '
        f'paint-order="stroke" stroke-linejoin="round"{ls_attr}{rot_attr}>'
    ]
    for idx, ln in enumerate(lines):
        dy = 0.0 if idx == 0 else step
        parts.append(f'<tspan x="{x:.1f}" dy="{dy:.1f}">{_esc(ln)}</tspan>')
    parts.append("</text>")
    return "".join(parts)


def _open_arrowhead_svg(
    tip_x: float,
    tip_y: float,
    ux: float,
    uy: float,
    *,
    color: str,
    length: float = 12.5,
    half_width: float = 7.2,
    stroke_width: float = 2.6,
    white_halo: bool = True,
) -> str:
    """Pure-path FM 1-02.2 open-V arrowhead pointing along unit vector (ux, uy)."""
    nx, ny = -uy, ux
    bx = tip_x - ux * length
    by = tip_y - uy * length
    p1 = (bx + nx * half_width, by + ny * half_width)
    p2 = (bx - nx * half_width, by - ny * half_width)
    pts_str = f"{p1[0]:.1f},{p1[1]:.1f} {tip_x:.1f},{tip_y:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    parts: List[str] = []
    if white_halo:
        parts.append(
            f'<polyline points="{pts_str}" fill="none" stroke="#FFFFFF" '
            f'stroke-width="{stroke_width + 2.4:.1f}" stroke-linecap="round" stroke-linejoin="round"/>'
        )
    parts.append(
        f'<polyline points="{pts_str}" fill="none" stroke="{color}" '
        f'stroke-width="{stroke_width:.1f}" stroke-linecap="round" stroke-linejoin="round"/>'
    )
    return "".join(parts)


def _draw_echelon_vectors(
    cx: float,
    cy: float,
    tangent_deg: float,
    echelon: str,
    *,
    color: str,
    stroke_width: float = 2.6,
    scale: float = 1.0,
) -> Tuple[str, float]:
    """
    Draw pure-vector FM 1-02.2 echelon mark centered at (cx, cy) along a line
    whose tangent direction is tangent_deg (SVG degrees, +x=0, +y=90).

    Bars ('|', '||', '|||') are drawn PERPENDICULAR to the line tangent so they
    interrupt the boundary/perimeter cleanly in any orientation (FM 1-02.2).
    Dots ('...', '•••') are spaced ALONG the line tangent.

    Returns (svg_group, gap_half_length_along_tangent).
    """
    tok = (echelon or "|").strip().upper()
    # Normalize unicode echelon tokens
    tok = tok.replace("I", "|").replace("•", ".").replace("●", ".")
    if tok in ("PLT", "PLATOON"):
        tok = "..."
    elif tok in ("CO", "COMPANY", "BTY", "BATTERY", "TRP"):
        tok = "|"
    elif tok in ("BN", "BATTALION", "SQDN"):
        tok = "||"
    elif tok in ("REGT", "REGIMENT", "GRP"):
        tok = "|||"
    elif tok in ("BDE", "BRIGADE"):
        tok = "X"
    elif tok in ("DIV", "DIVISION"):
        tok = "XX"

    bar_h = 9.0 * scale  # half-height perpendicular to line
    elems: List[str] = []
    gap_half = 10.5 * scale

    if tok in ("|", "||", "|||"):
        n = len(tok)
        spacing = 6.2 * scale
        xs = [(i - (n - 1) / 2.0) * spacing for i in range(n)]
        gap_half = (abs(xs[-1]) if xs else 0.0) + 7.5 * scale
        for x0 in xs:
            elems.append(
                f'<line x1="{x0:.1f}" y1="{-bar_h:.1f}" x2="{x0:.1f}" y2="{bar_h:.1f}" '
                f'stroke="{color}" stroke-width="{stroke_width:.1f}" stroke-linecap="round"/>'
            )
    elif tok in (".", "..", "..."):
        n = len(tok)
        spacing = 7.4 * scale
        r_dot = 2.6 * scale
        xs = [(i - (n - 1) / 2.0) * spacing for i in range(n)]
        gap_half = (abs(xs[-1]) if xs else 0.0) + r_dot + 6.0 * scale
        for x0 in xs:
            elems.append(f'<circle cx="{x0:.1f}" cy="0.0" r="{r_dot:.1f}" fill="{color}"/>')
    elif tok in ("X", "XX", "XXX"):
        n = len(tok)
        arm = 6.0 * scale
        spacing = 12.8 * scale
        xs = [(i - (n - 1) / 2.0) * spacing for i in range(n)]
        gap_half = (abs(xs[-1]) if xs else 0.0) + arm + 6.5 * scale
        for x0 in xs:
            elems.append(
                f'<line x1="{x0 - arm:.1f}" y1="{-arm:.1f}" x2="{x0 + arm:.1f}" y2="{arm:.1f}" '
                f'stroke="{color}" stroke-width="{stroke_width:.1f}" stroke-linecap="round"/>'
            )
            elems.append(
                f'<line x1="{x0 - arm:.1f}" y1="{arm:.1f}" x2="{x0 + arm:.1f}" y2="{-arm:.1f}" '
                f'stroke="{color}" stroke-width="{stroke_width:.1f}" stroke-linecap="round"/>'
            )
    else:
        # Fallback upright text if caller passes custom symbol
        gap_half = max(12.0, len(tok) * 4.5 + 6.0) * scale
        elems.append(
            f'<text x="0" y="0" font-family="{FONT_TACTICAL}" font-size="{_clamp_font(13.5):.1f}" '
            f'font-weight="800" fill="{color}" text-anchor="middle" dominant-baseline="central">'
            f'{_esc(tok)}</text>'
        )

    # White break strip clearing ONLY the underlying border/boundary stroke cleanly
    # (narrow perpendicular height avoids stamping a white box onto tinted BP fills)
    mask_h = 8.0 * scale
    mask = (
        f'<rect x="{-gap_half:.1f}" y="{-mask_h / 2.0:.1f}" '
        f'width="{gap_half * 2.0:.1f}" height="{mask_h:.1f}" '
        f'rx="{mask_h * 0.45:.1f}" fill="#FFFFFF"/>'
    )
    svg = f'<g transform="translate({cx:.1f},{cy:.1f}) rotate({tangent_deg:.1f})">{mask}{"".join(elems)}</g>'
    return svg, gap_half


def _sample_centripetal_catmull_rom(pts: Sequence[Point], samples_per_seg: int = 24) -> List[Point]:
    """Smooth C1 open spline passing through every control point without overshoot loops."""
    pts = [(float(x), float(y)) for x, y in pts]
    if len(pts) < 2:
        return list(pts)
    if len(pts) == 2:
        x0, y0 = pts[0]
        x1, y1 = pts[1]
        n = max(12, samples_per_seg)
        return [(x0 + (x1 - x0) * (i / n), y0 + (y1 - y0) * (i / n)) for i in range(n + 1)]

    # Phantom endpoints reflecting tangent cleanly
    p_start = (2.0 * pts[0][0] - pts[1][0], 2.0 * pts[0][1] - pts[1][1])
    p_end = (2.0 * pts[-1][0] - pts[-2][0], 2.0 * pts[-1][1] - pts[-2][1])
    ext = [p_start] + list(pts) + [p_end]

    def _dist_alpha(a: Point, b: Point, alpha: float = 0.5) -> float:
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        return max(d, 1e-4) ** alpha

    out: List[Point] = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        t0 = 0.0
        t1 = t0 + _dist_alpha(p0, p1)
        t2 = t1 + _dist_alpha(p1, p2)
        t3 = t2 + _dist_alpha(p2, p3)
        seg_n = samples_per_seg
        for j in range(seg_n + (1 if i == len(ext) - 3 else 0)):
            t = t1 + (t2 - t1) * (j / seg_n)

            def _lerp(a: Point, b: Point, ta: float, tb: float) -> Point:
                denom = tb - ta
                if abs(denom) < 1e-6:
                    return a
                w1 = (tb - t) / denom
                w2 = (t - ta) / denom
                return (a[0] * w1 + b[0] * w2, a[1] * w1 + b[1] * w2)

            a1 = _lerp(p0, p1, t0, t1)
            a2 = _lerp(p1, p2, t1, t2)
            a3 = _lerp(p2, p3, t2, t3)
            b1 = _lerp(a1, a2, t0, t2)
            b2 = _lerp(a2, a3, t1, t3)
            c = _lerp(b1, b2, t1, t2)
            out.append(c)
    return out


def _polyline_arc_lengths(pts: Sequence[Point]) -> List[float]:
    lens = [0.0]
    for i in range(1, len(pts)):
        lens.append(lens[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    return lens


def _interp_along_polyline(pts: Sequence[Point], cum: Sequence[float], s: float) -> Tuple[Point, Tuple[float, float]]:
    """Return (point, unit_tangent) at arc-length s along a polyline."""
    if not pts:
        return (0.0, 0.0), (1.0, 0.0)
    if len(pts) == 1:
        return pts[0], (1.0, 0.0)
    total = cum[-1]
    s = max(0.0, min(total, s))
    for i in range(len(pts) - 1):
        if cum[i + 1] >= s or i == len(pts) - 2:
            seg_len = max(cum[i + 1] - cum[i], 1e-6)
            t = (s - cum[i]) / seg_len
            x = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t
            y = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t
            dx = pts[i + 1][0] - pts[i][0]
            dy = pts[i + 1][1] - pts[i][1]
            mag = max(math.hypot(dx, dy), 1e-6)
            return (x, y), (dx / mag, dy / mag)
    return pts[-1], (1.0, 0.0)


def _resample_by_arclength(pts: Sequence[Point], step: float = 4.0) -> List[Point]:
    cum = _polyline_arc_lengths(pts)
    total = cum[-1]
    if total < 1e-3:
        return list(pts)
    n = max(4, int(round(total / step)))
    return [_interp_along_polyline(pts, cum, total * i / n)[0] for i in range(n + 1)]


# ---------------------------------------------------------------------------
# Public API — 1. Smooth Closed Spline
# ---------------------------------------------------------------------------

def smooth_closed_path(pts: Sequence[Point]) -> str:
    """Smooth closed quadratic Bezier loop from polygon vertices."""
    n = len(pts)
    if n < 3:
        return ""
    mids = [
        ((pts[i][0] + pts[(i + 1) % n][0]) / 2.0, (pts[i][1] + pts[(i + 1) % n][1]) / 2.0)
        for i in range(n)
    ]
    d = [f"M {mids[-1][0]:.1f},{mids[-1][1]:.1f}"]
    for i in range(n):
        d.append(f"Q {pts[i][0]:.1f},{pts[i][1]:.1f} {mids[i][0]:.1f},{mids[i][1]:.1f}")
    d.append("Z")
    return " ".join(d)


def _evaluate_closed_quad_contour(pts: Sequence[Point], samples_per_edge: int = 12) -> List[Point]:
    """Dense point list along smooth_closed_path(pts) for analytical boundary anchors."""
    n = len(pts)
    mids = [
        ((pts[i][0] + pts[(i + 1) % n][0]) / 2.0, (pts[i][1] + pts[(i + 1) % n][1]) / 2.0)
        for i in range(n)
    ]
    dense: List[Point] = []
    for i in range(n):
        p0 = mids[(i - 1) % n]
        pc = pts[i]
        p2 = mids[i]
        for k in range(samples_per_edge):
            t = k / samples_per_edge
            u = 1.0 - t
            x = u * u * p0[0] + 2.0 * u * t * pc[0] + t * t * p2[0]
            y = u * u * p0[1] + 2.0 * u * t * pc[1] + t * t * p2[1]
            dense.append((x, y))
    return dense


def _organic_goose_egg_pts(
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    *,
    variant: str = "bp",
    facing_deg: float = 270.0,
) -> List[Point]:
    """
    Generate a 12-vertex organic tactical goose-egg/kidney control polygon
    fitting within roughly (2*rx, 2*ry) centered at (cx, cy).
    """
    fx, fy = _compass_unit(facing_deg)
    # Right-hand perpendicular to facing
    sx, sy = -fy, fx

    pts: List[Point] = []
    n = 12
    for i in range(n):
        # Local angle theta = 0 along enemy-facing vector (fx, fy)
        theta = (2.0 * math.pi * i) / n
        ct = math.cos(theta)
        st = math.sin(theta)

        if variant == "bp":
            # Authentic FM 1-02.2 Battle Position goose-egg:
            # gently straightened enemy-facing front, fuller tactical shoulders,
            # softly tapered rounded rear (ZERO crescent or pinch!).
            r_mod = (
                1.00
                + 0.055 * math.cos(2.0 * theta - 0.15)
                - 0.045 * math.pow(max(0.0, ct), 3.0)  # gentle front flattening
                + 0.035 * math.sin(3.0 * theta) * 0.35
            )
            # Local forward/lateral projections scaled to world ellipse radii
            lx = ct * r_mod
            ly = st * r_mod
            wx = lx * fx + ly * sx
            wy = lx * fy + ly * sy
            pts.append((cx + wx * rx * 1.04, cy + wy * ry * 1.04))
        elif variant == "ea":
            # Authentic irregular tactical kidney polygon for Engagement Area
            ang = theta
            r_mod = (
                0.98
                + 0.11 * math.cos(2.0 * ang + 0.55)
                - 0.09 * math.sin(ang - 0.35)
                + 0.07 * math.sin(3.0 * ang + 0.4)
            )
            pts.append((cx + math.cos(ang) * rx * r_mod, cy + math.sin(ang) * ry * r_mod))
        else:
            # Assembly Area / CAR Coil organic goose-egg
            ang = theta
            r_mod = (
                1.00
                + 0.085 * math.cos(2.0 * ang - 0.45)
                + 0.055 * math.sin(3.0 * ang + 0.9)
                - 0.040 * math.cos(ang + 0.25)
            )
            pts.append((cx + math.cos(ang) * rx * r_mod, cy + math.sin(ang) * ry * r_mod))
    return pts


def _ray_boundary_hit(
    cx: float,
    cy: float,
    ux: float,
    uy: float,
    contour: Sequence[Point],
) -> Tuple[Point, float]:
    """
    Find the boundary point on `contour` closest to the ray from (cx, cy) along
    unit vector (ux, uy), plus the local boundary tangent angle in SVG degrees.
    """
    best_i = 0
    best_score = -1e9
    n = len(contour)
    for i, (px, py) in enumerate(contour):
        vx, vy = px - cx, py - cy
        mag = math.hypot(vx, vy)
        if mag < 1e-6:
            continue
        cos_sim = (vx * ux + vy * uy) / mag
        if cos_sim > best_score:
            best_score = cos_sim
            best_i = i
    prev_p = contour[(best_i - 2) % n]
    next_p = contour[(best_i + 2) % n]
    tx = next_p[0] - prev_p[0]
    ty = next_p[1] - prev_p[1]
    tang_deg = math.degrees(math.atan2(ty, tx))
    return contour[best_i], tang_deg


# ---------------------------------------------------------------------------
# Public API — 2. Battle Position (BP)
# ---------------------------------------------------------------------------

def draw_battle_position(
    cx: float,
    cy: float,
    w: float,
    h: float,
    echelon: str = "|",
    label: str = "",
    facing_deg: float = 270.0,
    prepared: bool = False,
    firing_limits: bool = True,
    stroke: str = HOSTILE_RED,
    fill: str = "rgba(220,38,38,0.05)",
    *,
    firing_range: Optional[float] = None,
    firing_spread_deg: float = 22.0,
    label_offset: Tuple[float, float] = (0.0, 0.0),
) -> str:
    """
    FM 1-02.2 Battle Position (Occupied = solid, Prepared = dashed).

    Renders an enclosed tactical goose-egg polygon with:
    - Echelon ('|', '||', '•••') centered in a clean white break along the
      enemy-facing front perimeter (oriented perpendicular to the border).
    - Optional straight Left & Right Limits of Fire rays projecting outward
      toward the Engagement Area along facing_deg.
    - Unboxed haloed BP label cleanly placed inside open interior space.
    """
    rx = max(w / 2.0, 22.0)
    ry = max(h / 2.0, 22.0)
    poly = _organic_goose_egg_pts(cx, cy, rx, ry, variant="bp", facing_deg=facing_deg)
    d_path = smooth_closed_path(poly)
    contour = _evaluate_closed_quad_contour(poly, samples_per_edge=16)

    fx, fy = _compass_unit(facing_deg)
    front_pt, front_tang_deg = _ray_boundary_hit(cx, cy, fx, fy, contour)

    dash_attr = ' stroke-dasharray="10,6"' if prepared else ""
    parts: List[str] = ['<g class="fm1022-battle-position">']

    # Optional Left & Right Limits of Fire rays projecting from front shoulders
    if firing_limits:
        ray_len = float(firing_range) if firing_range is not None else max(48.0, min(w, h) * 0.72)
        for sign in (-1.0, 1.0):
            shoulder_az = facing_deg + sign * 36.0
            sux, suy = _compass_unit(shoulder_az)
            anchor_pt, _ = _ray_boundary_hit(cx, cy, sux, suy, contour)

            ray_az = facing_deg + sign * firing_spread_deg
            rux, ruy = _compass_unit(ray_az)
            end_x = anchor_pt[0] + rux * ray_len
            end_y = anchor_pt[1] + ruy * ray_len
            ray_dash = ' stroke-dasharray="7,5"' if prepared else ""
            parts.append(
                f'<line x1="{anchor_pt[0]:.1f}" y1="{anchor_pt[1]:.1f}" '
                f'x2="{end_x:.1f}" y2="{end_y:.1f}" stroke="#FFFFFF" '
                f'stroke-width="4.0" stroke-linecap="round"/>'
            )
            parts.append(
                f'<line x1="{anchor_pt[0]:.1f}" y1="{anchor_pt[1]:.1f}" '
                f'x2="{end_x:.1f}" y2="{end_y:.1f}" stroke="{stroke}" '
                f'stroke-width="1.9" stroke-linecap="round"{ray_dash}/>'
            )
            parts.append(
                _open_arrowhead_svg(
                    end_x,
                    end_y,
                    rux,
                    ruy,
                    color=stroke,
                    length=9.5,
                    half_width=5.4,
                    stroke_width=1.9,
                    white_halo=True,
                )
            )

    # Goose-egg BP fill + crisp perimeter
    parts.append(f'<path d="{d_path}" fill="{fill}" stroke="none"/>')
    parts.append(
        f'<path d="{d_path}" fill="none" stroke="#FFFFFF" stroke-width="4.8" '
        f'stroke-linejoin="round"/>'
    )
    parts.append(
        f'<path d="{d_path}" fill="none" stroke="{stroke}" stroke-width="2.5" '
        f'stroke-linejoin="round"{dash_attr}/>'
    )

    # Echelon centered in clean white break along enemy-facing front border
    if echelon and echelon.strip():
        ech_svg, _ = _draw_echelon_vectors(
            front_pt[0],
            front_pt[1],
            front_tang_deg,
            echelon,
            color=stroke,
            stroke_width=2.7,
            scale=1.0,
        )
        parts.append(ech_svg)

    # Clean unboxed BP label slightly biased toward interior away from front break
    if label and label.strip():
        lx = cx - fx * (rx * 0.08) + label_offset[0]
        ly = cy - fy * (ry * 0.08) + label_offset[1]
        parts.append(
            _halo_text(
                lx,
                ly,
                label,
                fill=HOSTILE_RED_DARK if stroke.upper() == HOSTILE_RED else stroke,
                font_size=14.0,
                font_weight=800,
                halo_width=4.4,
                letter_spacing=0.3,
            )
        )

    parts.append("</g>")
    return "\n".join(parts)


def draw_complex_battle_position(
    cx: float,
    cy: float,
    w: float,
    h: float,
    echelon: str = "|",
    label: str = "",
    facing_deg: float = 270.0,
    prepared: bool = False,
    firing_limits: bool = True,
    stroke: str = "#C2410C",
    fill: str = "rgba(234,88,12,0.08)",
    *,
    firing_range: Optional[float] = None,
    firing_spread_deg: float = 20.0,
    exfil_pts: Optional[Sequence[Point]] = None,
    exfil_label: str = "EXFL",
    label_offset: Tuple[float, float] = (0.0, 0.0),
) -> str:
    """
    ODIN VOA 71-CO-8507 / TC 7-100.2 Complex Battle Position (CBP).

    Distinguishes 360-degree off-axis complex-terrain sanctuaries from
    avenue-oriented Simple Battle Positions (SBPs):
    - Irregular fortified perimeter studded with outward defensive spikes.
    - Inner dashed reverse-slope hide / cache ring.
    - Optional wavy dashed EXFL concealed withdrawal lane to sanctuary.
    - Pure SVG geometry (zero <defs> IDs), font floor >= 13.2px.
    """
    rx = max(w / 2.0, 22.0)
    ry = max(h / 2.0, 22.0)
    poly = _organic_goose_egg_pts(cx, cy, rx, ry, variant="bp", facing_deg=facing_deg)
    d_path = smooth_closed_path(poly)
    contour = _evaluate_closed_quad_contour(poly, samples_per_edge=16)

    fx, fy = _compass_unit(facing_deg)
    front_pt, front_tang_deg = _ray_boundary_hit(cx, cy, fx, fy, contour)
    dash_attr = ' stroke-dasharray="9,5"' if prepared else ""
    parts: List[str] = ['<g class="fm1022-complex-battle-position">']

    # Optional wavy dashed EXFL concealed withdrawal route (ODIN 71-CO-8507)
    if exfil_pts and len(exfil_pts) >= 2:
        pts_e = [(float(p[0]), float(p[1])) for p in exfil_pts]
        if len(pts_e) >= 3:
            dense = _sample_centripetal_catmull_rom(pts_e, samples_per_seg=14)
            d_ex = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in dense)
            tx, ty = dense[-1][0] - dense[-2][0], dense[-1][1] - dense[-2][1]
            apex = dense[len(dense) // 2]
        else:
            p0, p1 = pts_e[0], pts_e[-1]
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            L = max(math.hypot(dx, dy), 1.0)
            nx, ny = -dy / L, dx / L
            ctrl = ((p0[0] + p1[0]) * 0.5 + nx * min(16.0, L * 0.22), (p0[1] + p1[1]) * 0.5 + ny * min(16.0, L * 0.22))
            d_ex = f"M {p0[0]:.1f},{p0[1]:.1f} Q {ctrl[0]:.1f},{ctrl[1]:.1f} {p1[0]:.1f},{p1[1]:.1f}"
            tx, ty = p1[0] - ctrl[0], p1[1] - ctrl[1]
            apex = (0.25 * p0[0] + 0.5 * ctrl[0] + 0.25 * p1[0], 0.25 * p0[1] + 0.5 * ctrl[1] + 0.25 * p1[1])
        tm = max(math.hypot(tx, ty), 1e-6)
        parts.append(f'<path d="{d_ex}" fill="none" stroke="#FFFFFF" stroke-width="4.2" stroke-linecap="round"/>')
        parts.append(f'<path d="{d_ex}" fill="none" stroke="{stroke}" stroke-width="2.1" stroke-dasharray="6,4" stroke-linecap="round"/>')
        parts.append(_open_arrowhead_svg(pts_e[-1][0], pts_e[-1][1], tx / tm, ty / tm, color=stroke, length=9.5, half_width=5.2, stroke_width=2.0))
        if exfil_label and exfil_label.strip():
            parts.append(_halo_text(apex[0], apex[1] - 9.0, exfil_label.strip(), fill=stroke, font_size=13.2, font_weight=800, halo_width=4.2))

    # Optional L/R Limits of Fire
    if firing_limits:
        ray_len = float(firing_range) if firing_range is not None else max(42.0, min(w, h) * 0.65)
        for sign in (-1.0, 1.0):
            sux, suy = _compass_unit(facing_deg + sign * 36.0)
            anchor_pt, _ = _ray_boundary_hit(cx, cy, sux, suy, contour)
            rux, ruy = _compass_unit(facing_deg + sign * firing_spread_deg)
            end_x, end_y = anchor_pt[0] + rux * ray_len, anchor_pt[1] + ruy * ray_len
            ray_dash = ' stroke-dasharray="6,4"' if prepared else ""
            parts.append(f'<line x1="{anchor_pt[0]:.1f}" y1="{anchor_pt[1]:.1f}" x2="{end_x:.1f}" y2="{end_y:.1f}" stroke="#FFFFFF" stroke-width="3.8" stroke-linecap="round"/>')
            parts.append(f'<line x1="{anchor_pt[0]:.1f}" y1="{anchor_pt[1]:.1f}" x2="{end_x:.1f}" y2="{end_y:.1f}" stroke="{stroke}" stroke-width="1.8" stroke-linecap="round"{ray_dash}/>')
            parts.append(_open_arrowhead_svg(end_x, end_y, rux, ruy, color=stroke, length=9.0, half_width=5.0, stroke_width=1.8, white_halo=True))

    # Main 360° CBP perimeter
    parts.append(f'<path d="{d_path}" fill="{fill}" stroke="none"/>')
    parts.append(f'<path d="{d_path}" fill="none" stroke="#FFFFFF" stroke-width="4.8" stroke-linejoin="round"/>')
    parts.append(f'<path d="{d_path}" fill="none" stroke="{stroke}" stroke-width="2.6" stroke-linejoin="round"{dash_attr}/>')

    # Outward-facing defensive fortification spikes around full 360° perimeter (skipping front echelon notch)
    n_spikes = 10
    for k in range(n_spikes):
        az_k = (facing_deg + 18.0 + k * (360.0 / n_spikes)) % 360.0
        # Keep clear of front echelon marker (+/- 18 deg)
        diff = ((az_k - facing_deg + 180.0) % 360.0) - 180.0
        if abs(diff) < 16.0:
            continue
        ux, uy = _compass_unit(az_k)
        bp_pt, _ = _ray_boundary_hit(cx, cy, ux, uy, contour)
        tx, ty = -uy, ux
        tip_x, tip_y = bp_pt[0] + ux * 6.8, bp_pt[1] + uy * 6.8
        b1x, b1y = bp_pt[0] + tx * 3.6, bp_pt[1] + ty * 3.6
        b2x, b2y = bp_pt[0] - tx * 3.6, bp_pt[1] - ty * 3.6
        parts.append(
            f'<polygon points="{b1x:.1f},{b1y:.1f} {tip_x:.1f},{tip_y:.1f} {b2x:.1f},{b2y:.1f}" '
            f'fill="{stroke}" stroke="#FFFFFF" stroke-width="1.2" stroke-linejoin="round"/>'
        )

    # Inner dashed reverse-slope hide / cache ring
    parts.append(
        f'<ellipse cx="{cx - fx * rx * 0.14:.1f}" cy="{cy - fy * ry * 0.14:.1f}" '
        f'rx="{rx * 0.44:.1f}" ry="{ry * 0.42:.1f}" fill="none" stroke="{stroke}" '
        f'stroke-width="1.2" stroke-dasharray="3.5,3" opacity="0.62"/>'
    )

    # Echelon marker on front border
    if echelon and echelon.strip():
        ech_svg, _ = _draw_echelon_vectors(front_pt[0], front_pt[1], front_tang_deg, echelon, color=stroke, stroke_width=2.7, scale=1.0)
        parts.append(ech_svg)

    if label and label.strip():
        lx = cx - fx * (rx * 0.08) + label_offset[0]
        ly = cy - fy * (ry * 0.08) + label_offset[1]
        parts.append(_halo_text(lx, ly, label, fill=stroke, font_size=13.6, font_weight=800, halo_width=4.4, letter_spacing=0.25))

    parts.append("</g>")
    return "\n".join(parts)


def draw_wp_withdraw_arrow(
    pts: Sequence[Point],
    label: str = "",
    color: str = "#B45309",
    badge_text: str = "WP",
) -> str:
    """
    ODIN VOA 71-CO-8513 Break Contact — Curved 'WP' (Withdraw Under Pressure) Arrow.
    """
    if len(pts) < 2:
        return ""
    p0 = (float(pts[0][0]), float(pts[0][1]))
    p1 = (float(pts[-1][0]), float(pts[-1][1]))
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy)
    if L < 14.0:
        return ""
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    snx, sny = (nx, ny) if ny <= 0 else (-nx, -ny)
    ctrl = ((p0[0] + p1[0]) * 0.5 + snx * (L * 0.26), (p0[1] + p1[1]) * 0.5 + sny * (L * 0.26))
    d_curve = f"M {p0[0]:.1f},{p0[1]:.1f} Q {ctrl[0]:.1f},{ctrl[1]:.1f} {p1[0]:.1f},{p1[1]:.1f}"
    tx, ty = p1[0] - ctrl[0], p1[1] - ctrl[1]
    tm = max(math.hypot(tx, ty), 1e-6)
    apex_x = 0.25 * p0[0] + 0.50 * ctrl[0] + 0.25 * p1[0]
    apex_y = 0.25 * p0[1] + 0.50 * ctrl[1] + 0.25 * p1[1]

    parts: List[str] = ['<g class="fm1022-voa-wp">']
    parts.append(f'<path d="{d_curve}" fill="none" stroke="#FFFFFF" stroke-width="5.2" stroke-linecap="round"/>')
    parts.append(f'<path d="{d_curve}" fill="none" stroke="{color}" stroke-width="2.6" stroke-dasharray="9,5" stroke-linecap="round"/>')
    parts.append(_open_arrowhead_svg(p1[0], p1[1], tx / tm, ty / tm, color=color, length=12.5, half_width=7.0, stroke_width=2.6))
    # Centered 'WP' oval badge right on the curved arc (font floor >= 13.2px)
    parts.append(
        f'<rect x="{apex_x - 19.0:.1f}" y="{apex_y - 11.0:.1f}" width="38.0" height="22.0" rx="11.0" '
        f'fill="#FFFBEB" stroke="{color}" stroke-width="1.9"/>'
    )
    parts.append(
        f'<text x="{apex_x:.1f}" y="{apex_y + 4.8:.1f}" text-anchor="middle" font-family="{FONT_MONO}" '
        f'font-size="13.2" font-weight="900" fill="{color}">{_esc(badge_text)}</text>'
    )
    if label and label.strip():
        parts.append(_halo_text(apex_x + snx * 22.0, apex_y + sny * 22.0, label.strip(), fill=color, font_size=13.2, font_weight=800, halo_width=4.6))
    parts.append("</g>")
    return "\n".join(parts)


def draw_pel_box(
    cx: float,
    cy: float,
    w: float,
    h: float,
    label: str = "PEL-1",
    color: str = HOSTILE_RED,
) -> str:
    """
    ODIN VOA 71-CO-8506 Counter-Recon — Dashed Rounded Predicted Enemy Location (PEL) Box + Crosshair.
    """
    x0, y0 = cx - w * 0.5, cy - h * 0.5
    arm = max(6.5, min(10.5, min(w, h) * 0.24))
    parts: List[str] = ['<g class="fm1022-voa-pel">']
    parts.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:.1f}" height="{h:.1f}" rx="8.0" fill="rgba(185,28,28,0.06)" stroke="#FFFFFF" stroke-width="4.2"/>')
    parts.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:.1f}" height="{h:.1f}" rx="8.0" fill="none" stroke="{color}" stroke-width="2.0" stroke-dasharray="7,4"/>')
    parts.append(f'<line x1="{cx - arm:.1f}" y1="{cy:.1f}" x2="{cx + arm:.1f}" y2="{cy:.1f}" stroke="{color}" stroke-width="2.0"/>')
    parts.append(f'<line x1="{cx:.1f}" y1="{cy - arm:.1f}" x2="{cx:.1f}" y2="{cy + arm:.1f}" stroke="{color}" stroke-width="2.0"/>')
    if label and label.strip():
        parts.append(_halo_text(cx, y0 - 7.0, label.strip(), fill=HOSTILE_RED_DARK, font_size=13.2, font_weight=800, font_family=FONT_MONO, halo_width=4.4))
    parts.append("</g>")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Public API — 3. Engagement Area (EA)
# ---------------------------------------------------------------------------

def draw_engagement_area(
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    label: str = "EA-1 (ME)",
    stroke: str = HOSTILE_RED,
    dashed: bool = True,
    *,
    fill: str = "rgba(220,38,38,0.08)",
    pts: Optional[Sequence[Point]] = None,
    label_offset: Tuple[float, float] = (0.0, 0.0),
) -> str:
    """
    FM 1-02.2 Engagement Area (EA) — smooth irregular tactical kidney polygon
    with pale crimson tint and clean unboxed haloed label centered in open space.
    """
    poly = list(pts) if pts and len(pts) >= 3 else _organic_goose_egg_pts(cx, cy, rx, ry, variant="ea")
    d_path = smooth_closed_path(poly)
    dash_attr = ' stroke-dasharray="11,6"' if dashed else ""

    if pts and len(pts) >= 3:
        lx = sum(p[0] for p in poly) / len(poly) + label_offset[0]
        ly = sum(p[1] for p in poly) / len(poly) + label_offset[1]
    else:
        lx = cx + label_offset[0]
        ly = cy + label_offset[1]

    parts = [
        '<g class="fm1022-engagement-area">',
        f'<path d="{d_path}" fill="{fill}" stroke="none"/>',
        f'<path d="{d_path}" fill="none" stroke="#FFFFFF" stroke-width="5.0" stroke-linejoin="round"/>',
        f'<path d="{d_path}" fill="none" stroke="{stroke}" stroke-width="2.5" stroke-linejoin="round"{dash_attr}/>',
    ]
    if label and label.strip():
        parts.append(
            _halo_text(
                lx,
                ly,
                label,
                fill=HOSTILE_RED_DARK if stroke.upper() == HOSTILE_RED else stroke,
                font_size=15.5,
                font_weight=900,
                halo_width=4.8,
                letter_spacing=0.45,
            )
        )
    parts.append("</g>")
    return "\n".join(parts)



# ---------------------------------------------------------------------------
# Public API — 4. Target Reference Point (Boxless TRP)
# ---------------------------------------------------------------------------

def draw_trp(
    x: float,
    y: float,
    code: str = "101",
    stroke: str = HOSTILE_RED,
    arm: float = 11.0,
    *,
    quadrant: str = "UR",
) -> str:
    """
    FM 1-02.2 Boxless Target Reference Point (TRP).

    Crisp perpendicular '+' crosshair (NO center circle/donut, NO enclosing box)
    with bold code (>= 13.5px, white halo) cleanly in the upper-right quadrant.
    """
    a = max(float(arm), 8.0)
    parts = [
        '<g class="fm1022-trp">',
        # White outer halo for crosshair legibility over boundaries/contours
        f'<line x1="{x - a:.1f}" y1="{y:.1f}" x2="{x + a:.1f}" y2="{y:.1f}" '
        f'stroke="#FFFFFF" stroke-width="5.2" stroke-linecap="square"/>',
        f'<line x1="{x:.1f}" y1="{y - a:.1f}" x2="{x:.1f}" y2="{y + a:.1f}" '
        f'stroke="#FFFFFF" stroke-width="5.2" stroke-linecap="square"/>',
        # Crisp perpendicular '+' foreground
        f'<line x1="{x - a:.1f}" y1="{y:.1f}" x2="{x + a:.1f}" y2="{y:.1f}" '
        f'stroke="{stroke}" stroke-width="2.6" stroke-linecap="square"/>',
        f'<line x1="{x:.1f}" y1="{y - a:.1f}" x2="{x:.1f}" y2="{y + a:.1f}" '
        f'stroke="{stroke}" stroke-width="2.6" stroke-linecap="square"/>',
    ]
    if code and str(code).strip():
        q = (quadrant or "UR").upper()
        dx = max(6.8, a * 0.52)
        dy = max(6.8, a * 0.52)
        if q == "LR":
            tx, ty, anc, base = x + dx, y + dy + 8.0, "start", "auto"
        elif q == "UL":
            tx, ty, anc, base = x - dx, y - dy, "end", "auto"
        elif q == "LL":
            tx, ty, anc, base = x - dx, y + dy + 8.0, "end", "auto"
        else:
            # Upper-right quadrant placement per FM 1-02.2 Table 2-3
            tx, ty, anc, base = x + dx, y - dy, "start", "auto"
        parts.append(
            _halo_text(
                tx,
                ty,
                str(code).strip(),
                fill=HOSTILE_RED_DARK if stroke.upper() == HOSTILE_RED else stroke,
                font_size=14.0,
                font_weight=800,
                font_family=FONT_MONO,
                anchor=anc,
                baseline=base,
                halo_width=4.2,
                letter_spacing=0.2,
            )
        )
    parts.append("</g>")
    return "\n".join(parts)



# ---------------------------------------------------------------------------
# Public API — 5. Axis of Advance (Hollow Double-Line Tactical Arrows)
# ---------------------------------------------------------------------------

def draw_axis_of_advance(
    pts: Sequence[Point],
    kind: str = "BLUE_MAIN_ATK",
    label: str = "",
    width: float = 20.0,
    *,
    label_fraction: float = 0.48,
) -> str:
    """
    FM 1-02.2 Hollow Double-Line (Open-Shaft) Tactical Axes of Advance.

    Supported `kind` values:
    - BLUE_MAIN_ATK : Cobalt Blue hollow shaft + double-chevron Main Attack head
    - BLUE_SUPP_ATK : Cobalt Blue hollow shaft + single open arrowhead
    - RED_CATK      : Dashed Hostile Red hollow curved shaft + open head + 'CATK'
    - RED_MAIN_ATK  : Hostile Red hollow shaft + double-chevron Main Attack head
    - RED_SUPP_ATK  : Hostile Red hollow shaft + single open arrowhead
    """
    if len(pts) < 2:
        return ""
    k = str(kind or "BLUE_MAIN_ATK").upper().strip()

    is_blue = k.startswith("BLUE")
    is_main = "MAIN" in k
    is_catk = "CATK" in k

    stroke_col = FRIENDLY_BLUE if is_blue else HOSTILE_RED
    text_col = FRIENDLY_BLUE_DARK if is_blue else HOSTILE_RED_DARK
    fill_col = "rgba(29,78,216,0.06)" if is_blue else "rgba(185,28,28,0.06)"
    stroke_w = 2.9 if is_main else 2.5
    dash_attr = ' stroke-dasharray="10,6"' if is_catk else ""

    eff_label = label
    if is_catk and label == "":
        eff_label = "CATK"

    dense = _sample_centripetal_catmull_rom(pts, samples_per_seg=24)
    dense = _resample_by_arclength(dense, step=4.0)
    cum = _polyline_arc_lengths(dense)
    total_len = cum[-1]
    if total_len < 16.0:
        return ""

    hw = max(float(width) / 2.0, 7.0)
    head_mult = 1.78 if is_main else 1.48
    head_len = min(max(width * head_mult, 32.0 if is_main else 25.0), total_len * 0.40)
    wing_hw = hw * (2.15 if is_main else 1.98)
    neck_s = max(total_len - head_len, total_len * 0.45)
    head_len = total_len - neck_s

    tip = dense[-1]
    neck_pt, _ = _interp_along_polyline(dense, cum, neck_s)

    # Align arrowhead smoothly along neck -> tip chord
    hx = tip[0] - neck_pt[0]
    hy = tip[1] - neck_pt[1]
    hmag = max(math.hypot(hx, hy), 1e-6)
    hux, huy = hx / hmag, hy / hmag
    hnx, hny = -huy, hux

    # Collect shaft centerline samples up to neck_s
    shaft_pts: List[Point] = []
    for pt, s in zip(dense, cum):
        if s < neck_s - 1.5:
            shaft_pts.append(pt)
    shaft_pts.append(neck_pt)

    # Build smooth left and right parallel offset rails
    left_rail: List[Point] = []
    right_rail: List[Point] = []
    m = len(shaft_pts)
    for i, p in enumerate(shaft_pts):
        if i == m - 1:
            ux, uy = hux, huy
        elif i == 0:
            dx = shaft_pts[1][0] - shaft_pts[0][0]
            dy = shaft_pts[1][1] - shaft_pts[0][1]
            mg = max(math.hypot(dx, dy), 1e-6)
            ux, uy = dx / mg, dy / mg
        else:
            dx = shaft_pts[i + 1][0] - shaft_pts[i - 1][0]
            dy = shaft_pts[i + 1][1] - shaft_pts[i - 1][1]
            mg = max(math.hypot(dx, dy), 1e-6)
            ux, uy = dx / mg, dy / mg
        nx, ny = -uy, ux
        left_rail.append((p[0] + nx * hw, p[1] + ny * hw))
        right_rail.append((p[0] - nx * hw, p[1] - ny * hw))

    l_neck = (neck_pt[0] + hnx * hw, neck_pt[1] + hny * hw)
    r_neck = (neck_pt[0] - hnx * hw, neck_pt[1] - hny * hw)
    left_rail[-1] = l_neck
    right_rail[-1] = r_neck

    l_wing = (neck_pt[0] + hnx * wing_hw, neck_pt[1] + hny * wing_hw)
    r_wing = (neck_pt[0] - hnx * wing_hw, neck_pt[1] - hny * wing_hw)

    # Full outline path (OPEN tail: starts at left_rail[0], ends at right_rail[0])
    outline_pts = left_rail + [l_wing, tip, r_wing] + list(reversed(right_rail))
    d_open = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in outline_pts)
    d_closed = d_open + " Z"

    parts = [
        f'<g class="fm1022-axis fm1022-axis-{k.lower()}">',
        f'<path d="{d_closed}" fill="{fill_col}" stroke="none"/>',
    ]

    if is_catk:
        # Stroke shaft rails and symmetric arrowhead wings separately from TIP outward
        # so the dashed CATK arrowhead tip is ALWAYS sharp, symmetrical, and never broken!
        d_left_rail = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in left_rail)
        d_right_rail = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in right_rail)
        d_head_l = f"M {tip[0]:.1f},{tip[1]:.1f} L {l_wing[0]:.1f},{l_wing[1]:.1f} L {l_neck[0]:.1f},{l_neck[1]:.1f}"
        d_head_r = f"M {tip[0]:.1f},{tip[1]:.1f} L {r_wing[0]:.1f},{r_wing[1]:.1f} L {r_neck[0]:.1f},{r_neck[1]:.1f}"
        for d_seg in (d_left_rail, d_right_rail):
            parts.append(
                f'<path d="{d_seg}" fill="none" stroke="#FFFFFF" stroke-width="{stroke_w + 2.4:.1f}" '
                f'stroke-linejoin="round" stroke-linecap="butt"/>'
            )
            parts.append(
                f'<path d="{d_seg}" fill="none" stroke="{stroke_col}" stroke-width="{stroke_w:.1f}" '
                f'stroke-linejoin="round" stroke-linecap="butt"{dash_attr}/>'
            )
        for d_hd in (d_head_l, d_head_r):
            parts.append(
                f'<path d="{d_hd}" fill="none" stroke="#FFFFFF" stroke-width="{stroke_w + 2.4:.1f}" '
                f'stroke-linejoin="miter" stroke-miterlimit="3.5" stroke-linecap="round"/>'
            )
            parts.append(
                f'<path d="{d_hd}" fill="none" stroke="{stroke_col}" stroke-width="{stroke_w:.1f}" '
                f'stroke-linejoin="miter" stroke-miterlimit="3.5" stroke-linecap="round" stroke-dasharray="9,5"/>'
            )
    else:
        parts.append(
            f'<path d="{d_open}" fill="none" stroke="#FFFFFF" stroke-width="{stroke_w + 2.4:.1f}" '
            f'stroke-linejoin="miter" stroke-miterlimit="3.5" stroke-linecap="butt"/>'
        )
        parts.append(
            f'<path d="{d_open}" fill="none" stroke="{stroke_col}" stroke-width="{stroke_w:.1f}" '
            f'stroke-linejoin="miter" stroke-miterlimit="3.5" stroke-linecap="butt"/>'
        )

    # Main Attack double-chevron nested cleanly inside the outer arrowhead (FM 1-02.2 Fig 2-20)
    if is_main:
        inner_offset = head_len * 0.40
        inner_tip = (tip[0] - hux * inner_offset, tip[1] - huy * inner_offset)
        # Parallel inner chevron landing cleanly on the wing-shoulder bars
        # with crisp uniform visual band between outer and inner arrowhead slopes
        inner_wing_hw = wing_hw * (1.0 - inner_offset / max(head_len, 1e-6))
        inner_wing_hw = max(inner_wing_hw, hw + 2.0)
        l_in = (neck_pt[0] + hnx * inner_wing_hw, neck_pt[1] + hny * inner_wing_hw)
        r_in = (neck_pt[0] - hnx * inner_wing_hw, neck_pt[1] - hny * inner_wing_hw)
        chev_pts = f"{l_in[0]:.1f},{l_in[1]:.1f} {inner_tip[0]:.1f},{inner_tip[1]:.1f} {r_in[0]:.1f},{r_in[1]:.1f}"
        parts.append(
            f'<polyline points="{chev_pts}" fill="none" stroke="#FFFFFF" '
            f'stroke-width="{stroke_w + 2.0:.1f}" stroke-linejoin="miter" stroke-miterlimit="3.5"/>'
        )
        parts.append(
            f'<polyline points="{chev_pts}" fill="none" stroke="{stroke_col}" '
            f'stroke-width="{stroke_w:.1f}" stroke-linejoin="miter" stroke-miterlimit="3.5"/>'
        )

    # Label neatly dead-centered inside the hollow shaft (never upside down)
    if eff_label and eff_label.strip():
        lbl_s = neck_s * max(0.18, min(0.82, float(label_fraction)))
        lbl_pt, (lux, luy) = _interp_along_polyline(dense, cum, lbl_s)
        rot = _norm_readable_angle(math.degrees(math.atan2(luy, lux)))
        # Optical baseline centering inside the hollow double-line shaft
        rad_rot = math.radians(rot)
        opt_x = lbl_pt[0] - math.sin(rad_rot) * 0.8
        opt_y = lbl_pt[1] + math.cos(rad_rot) * 0.8
        parts.append(
            _halo_text(
                opt_x,
                opt_y,
                eff_label.strip(),
                fill=text_col,
                font_size=13.8,
                font_weight=900,
                halo_width=3.6,
                letter_spacing=0.45,
                rotate_deg=rot,
            )
        )

    parts.append("</g>")
    return "\n".join(parts)



# ---------------------------------------------------------------------------
# Public API — 6. Minefield Strip + Lane / Gap Funnel
# ---------------------------------------------------------------------------

def _draw_horned_mine(cx: float, cy: float, color: str, r: float = 3.8, horn_len: float = 3.1) -> str:
    """Authentic FM 1-02.2 / ATP 3-90.8 horned mine icon (filled circle + 6 crisp horns)."""
    parts = [f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{color}"/>']
    for k in range(6):
        ang = math.radians(k * 60.0 + 30.0)
        x0 = cx + math.cos(ang) * (r - 0.5)
        y0 = cy + math.sin(ang) * (r - 0.5)
        x1 = cx + math.cos(ang) * (r + horn_len)
        y1 = cy + math.sin(ang) * (r + horn_len)
        parts.append(
            f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" '
            f'stroke="{color}" stroke-width="1.5" stroke-linecap="round"/>'
        )
    return "".join(parts)


def draw_minefield_strip(
    x: float,
    y0: float,
    y1: float,
    thickness: float = 22.0,
    lane_y: Optional[float] = None,
    lane_h: float = 34.0,
    label: str = "50m BAIT LANE",
    color: str = OBSTACLE_GREEN,
    *,
    label_side: str = "right",
) -> str:
    """
    FM 1-02.2 / ATP 3-90.8 GREEN Minefield Polygon Strip with horned mine icons
    and optional GREEN Lane / Gap Funnel ('>===<') cutting through the strip.
    """
    y_top = min(float(y0), float(y1))
    y_bot = max(float(y0), float(y1))
    half_t = max(float(thickness) / 2.0, 9.5)
    mine_r = min(3.8, half_t * 0.34)
    horn_len = min(3.0, half_t * 0.27)

    # Determine solid minefield segments (split cleanly when a lane is cut)
    segments: List[Tuple[float, float]] = []
    if lane_y is not None:
        ly = float(lane_y)
        lh = max(float(lane_h), 24.0)
        gap_top = max(y_top, ly - lh / 2.0)
        gap_bot = min(y_bot, ly + lh / 2.0)
        if gap_top - y_top >= 18.0:
            segments.append((y_top, gap_top))
        if y_bot - gap_bot >= 18.0:
            segments.append((gap_bot, y_bot))
    else:
        segments.append((y_top, y_bot))

    parts = ['<g class="fm1022-minefield-strip">']

    for sy0, sy1 in segments:
        sh = sy1 - sy0
        # Enclosed green minefield strip polygon (crisp tactical rectangle with slight bevel)
        parts.append(
            f'<rect x="{x - half_t:.1f}" y="{sy0:.1f}" width="{half_t * 2.0:.1f}" '
            f'height="{sh:.1f}" rx="4.0" fill="rgba(21,128,61,0.09)" stroke="#FFFFFF" '
            f'stroke-width="4.2"/>'
        )
        parts.append(
            f'<rect x="{x - half_t:.1f}" y="{sy0:.1f}" width="{half_t * 2.0:.1f}" '
            f'height="{sh:.1f}" rx="4.0" fill="rgba(21,128,61,0.09)" stroke="{color}" '
            f'stroke-width="2.1"/>'
        )
        # Evenly spaced horned mines inside the strip with generous edge clearance
        pad = max(12.0, mine_r + horn_len + 5.0)
        avail = sh - 2.0 * pad
        if avail <= 4.0:
            mine_ys = [(sy0 + sy1) / 2.0]
        else:
            count = max(2, int(round(avail / 22.0)) + 1)
            mine_ys = [sy0 + pad + avail * (i / (count - 1)) for i in range(count)]
        for my in mine_ys:
            parts.append(_draw_horned_mine(x, my, color, r=mine_r, horn_len=horn_len))

    # Authentic FM 1-02.2 / ATP 3-90.8 GREEN Lane / Gap Funnel ('>===<')
    if lane_y is not None:
        ly = float(lane_y)
        lh = max(float(lane_h), 26.0)
        wall_half = max(6.8, min(lh * 0.22, 8.8))
        neck_x0 = x - half_t - 3.0
        neck_x1 = x + half_t + 3.0
        flare_dx = 12.5
        flare_dy = min(7.5, max(5.0, lh / 2.0 - wall_half - 3.0))

        # Clean white corridor backing through the lane
        corridor_poly = (
            f"{neck_x0 - flare_dx:.1f},{ly - wall_half - flare_dy:.1f} "
            f"{neck_x0:.1f},{ly - wall_half:.1f} "
            f"{neck_x1:.1f},{ly - wall_half:.1f} "
            f"{neck_x1 + flare_dx:.1f},{ly - wall_half - flare_dy:.1f} "
            f"{neck_x1 + flare_dx:.1f},{ly + wall_half + flare_dy:.1f} "
            f"{neck_x1:.1f},{ly + wall_half:.1f} "
            f"{neck_x0:.1f},{ly + wall_half:.1f} "
            f"{neck_x0 - flare_dx:.1f},{ly + wall_half + flare_dy:.1f}"
        )
        parts.append(f'<polygon points="{corridor_poly}" fill="#FFFFFF" stroke="none"/>')

        # Upper and lower flared funnel walls (>===<)
        top_wall = (
            f"{neck_x0 - flare_dx:.1f},{ly - wall_half - flare_dy:.1f} "
            f"{neck_x0:.1f},{ly - wall_half:.1f} "
            f"{neck_x1:.1f},{ly - wall_half:.1f} "
            f"{neck_x1 + flare_dx:.1f},{ly - wall_half - flare_dy:.1f}"
        )
        bot_wall = (
            f"{neck_x0 - flare_dx:.1f},{ly + wall_half + flare_dy:.1f} "
            f"{neck_x0:.1f},{ly + wall_half:.1f} "
            f"{neck_x1:.1f},{ly + wall_half:.1f} "
            f"{neck_x1 + flare_dx:.1f},{ly + wall_half + flare_dy:.1f}"
        )
        for wall in (top_wall, bot_wall):
            parts.append(
                f'<polyline points="{wall}" fill="none" stroke="#FFFFFF" '
                f'stroke-width="4.8" stroke-linecap="round" stroke-linejoin="round"/>'
            )
            parts.append(
                f'<polyline points="{wall}" fill="none" stroke="{color}" '
                f'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>'
            )

        if label and label.strip():
            side = (label_side or "right").lower()
            if side == "left":
                lx = neck_x0 - flare_dx - 8.0
                anchor = "end"
            else:
                lx = neck_x1 + flare_dx + 8.0
                anchor = "start"
            parts.append(
                _halo_text(
                    lx,
                    ly,
                    label.strip(),
                    fill=OBSTACLE_GREEN_DARK if color.upper() == OBSTACLE_GREEN else color,
                    font_size=13.6,
                    font_weight=800,
                    anchor=anchor,
                    halo_width=4.2,
                    letter_spacing=0.25,
                )
            )
    elif label and label.strip():
        mid_y = (y_top + y_bot) / 2.0
        lx = (x - half_t - 10.0) if (label_side or "right").lower() == "left" else (x + half_t + 10.0)
        anchor = "end" if (label_side or "right").lower() == "left" else "start"
        parts.append(
            _halo_text(
                lx,
                mid_y,
                label.strip(),
                fill=OBSTACLE_GREEN_DARK if color.upper() == OBSTACLE_GREEN else color,
                font_size=13.6,
                font_weight=800,
                anchor=anchor,
                halo_width=4.2,
            )
        )

    parts.append("</g>")
    return "\n".join(parts)



# ---------------------------------------------------------------------------
# Public API — 7. Obstacle Effects & Tactical Mission Tasks
# ---------------------------------------------------------------------------

def draw_obstacle_or_task(
    kind: str,
    pts: Sequence[Point],
    label: str = "",
    color: str = OBSTACLE_GREEN,
) -> str:
    """
    Official FM 1-02.2 Obstacle Effects & Tactical Mission Task Graphics.

    Supported `kind` values:
    - DISRUPT        : Perpendicular base spine + 2 staggered arrows (short + long)
    - FIX            : Sharp jagged zigzag terminating in an arrow toward enemy
    - TURN           : 90-degree curved turning arrow with perpendicular base bar
    - BLOCK          : Bold shaft terminating in a perpendicular T-bar stop
    - SCREEN         : Serrated double-ended arrow with centered 'S' in white break
    - GUARD          : Serrated double-ended arrow with centered 'G' in white break
    - BOUND_DISPLACE : Clean curved dashed displacement arrow ('Smoke / Bound E')
    """
    if len(pts) < 2:
        return ""
    k = str(kind or "").upper().strip()
    p0 = (float(pts[0][0]), float(pts[0][1]))
    p1 = (float(pts[-1][0]), float(pts[-1][1]))
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy)
    if L < 10.0:
        return ""
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux  # left perpendicular

    text_col = OBSTACLE_GREEN_DARK if color.upper() == OBSTACLE_GREEN else color
    parts = [f'<g class="fm1022-task fm1022-task-{k.lower()}">']

    if k == "DISRUPT":
        # Vertical/perpendicular base spine at p0 + 2 staggered arrows (short + long)
        spine_half = max(22.0, min(36.0, L * 0.28))
        s_top = (p0[0] + nx * spine_half, p0[1] + ny * spine_half)
        s_bot = (p0[0] - nx * spine_half, p0[1] - ny * spine_half)

        # Base spine
        parts.append(
            f'<line x1="{s_top[0]:.1f}" y1="{s_top[1]:.1f}" x2="{s_bot[0]:.1f}" y2="{s_bot[1]:.1f}" '
            f'stroke="#FFFFFF" stroke-width="5.6" stroke-linecap="round"/>'
        )
        parts.append(
            f'<line x1="{s_top[0]:.1f}" y1="{s_top[1]:.1f}" x2="{s_bot[0]:.1f}" y2="{s_bot[1]:.1f}" '
            f'stroke="{color}" stroke-width="3.2" stroke-linecap="round"/>'
        )

        # Two staggered arrows leaving the spine toward enemy: short (0.62*L) + long (1.0*L)
        shaft_specs = [
            (spine_half * 0.86, L * 0.62),   # upper/left shorter arrow
            (-spine_half * 0.86, L * 1.00),  # lower/right longer arrow
        ]
        for lat_off, slen in shaft_specs:
            a0 = (p0[0] + nx * lat_off, p0[1] + ny * lat_off)
            a1 = (a0[0] + ux * slen, a0[1] + uy * slen)
            parts.append(
                f'<line x1="{a0[0]:.1f}" y1="{a0[1]:.1f}" x2="{a1[0]:.1f}" y2="{a1[1]:.1f}" '
                f'stroke="#FFFFFF" stroke-width="5.2" stroke-linecap="round"/>'
            )
            parts.append(
                f'<line x1="{a0[0]:.1f}" y1="{a0[1]:.1f}" x2="{a1[0]:.1f}" y2="{a1[1]:.1f}" '
                f'stroke="{color}" stroke-width="2.8" stroke-linecap="round"/>'
            )
            parts.append(
                _open_arrowhead_svg(a1[0], a1[1], ux, uy, color=color, length=12.0, half_width=7.0, stroke_width=2.8)
            )

        if label and label.strip():
            # Place label cleanly centered between the two staggered arrows / clear of spine
            lx = p0[0] + ux * (L * 0.42)
            ly = p0[1] + uy * (L * 0.42)
            parts.append(_halo_text(lx, ly, label.strip(), fill=text_col, font_size=13.8, font_weight=900, halo_width=4.4))

    elif k == "FIX":
        # Sharp jagged zigzag line terminating in an arrow pointing toward the enemy
        lead_in = L * 0.14
        lead_out = max(22.0, L * 0.22)
        zz_start = lead_in
        zz_end = max(zz_start + 24.0, L - lead_out)
        zz_len = zz_end - zz_start
        amp = max(9.5, min(15.0, L * 0.12))
        n_peaks = max(4, min(6, int(round(zz_len / 18.0))))

        z_pts: List[Point] = [p0, (p0[0] + ux * zz_start, p0[1] + uy * zz_start)]
        for i in range(n_peaks):
            s_mid = zz_start + zz_len * ((i + 0.5) / n_peaks)
            sign = 1.0 if i % 2 == 0 else -1.0
            z_pts.append((p0[0] + ux * s_mid + nx * amp * sign, p0[1] + uy * s_mid + ny * amp * sign))
        z_pts.append((p0[0] + ux * zz_end, p0[1] + uy * zz_end))
        z_pts.append(p1)

        pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in z_pts)
        parts.append(
            f'<polyline points="{pts_str}" fill="none" stroke="#FFFFFF" '
            f'stroke-width="5.2" stroke-linecap="round" stroke-linejoin="miter" stroke-miterlimit="3"/>'
        )
        parts.append(
            f'<polyline points="{pts_str}" fill="none" stroke="{color}" '
            f'stroke-width="2.8" stroke-linecap="round" stroke-linejoin="miter" stroke-miterlimit="3"/>'
        )
        parts.append(
            _open_arrowhead_svg(p1[0], p1[1], ux, uy, color=color, length=13.0, half_width=7.5, stroke_width=2.8)
        )
        if label and label.strip():
            # Place label cleanly above the zigzag peaks
            mid_x = p0[0] + ux * (L * 0.48)
            mid_y = p0[1] + uy * (L * 0.48)
            # Pick upward-leaning normal so label sits cleanly above horizontal/angled lines
            snx, sny = (nx, ny) if ny <= 0 else (-nx, -ny)
            lx = mid_x + snx * (amp + 15.0)
            ly = mid_y + sny * (amp + 15.0)
            parts.append(_halo_text(lx, ly, label.strip(), fill=text_col, font_size=13.8, font_weight=900, halo_width=4.4))

    elif k == "TURN":
        # 90-degree curved turning arrow with perpendicular base bar at p0
        if len(pts) >= 3:
            corner = (float(pts[1][0]), float(pts[1][1]))
        else:
            # Construct exact 90-degree corner midpoint to produce textbook 90° turn
            mid_x = (p0[0] + p1[0]) / 2.0
            mid_y = (p0[1] + p1[1]) / 2.0
            corner = (mid_x - nx * (L * 0.48), mid_y - ny * (L * 0.48))

        # Initial tangent p0 -> corner for perpendicular base bar
        t0x, t0y = corner[0] - p0[0], corner[1] - p0[1]
        t0m = max(math.hypot(t0x, t0y), 1e-6)
        u0x, u0y = t0x / t0m, t0y / t0m
        n0x, n0y = -u0y, u0x

        # Final tangent corner -> p1 for arrowhead
        t1x, t1y = p1[0] - corner[0], p1[1] - corner[1]
        t1m = max(math.hypot(t1x, t1y), 1e-6)
        u1x, u1y = t1x / t1m, t1y / t1m

        bar_half = max(18.0, min(28.0, L * 0.22))
        b0 = (p0[0] + n0x * bar_half, p0[1] + n0y * bar_half)
        b1 = (p0[0] - n0x * bar_half, p0[1] - n0y * bar_half)

        # Base bar
        parts.append(
            f'<line x1="{b0[0]:.1f}" y1="{b0[1]:.1f}" x2="{b1[0]:.1f}" y2="{b1[1]:.1f}" '
            f'stroke="#FFFFFF" stroke-width="5.6" stroke-linecap="round"/>'
        )
        parts.append(
            f'<line x1="{b0[0]:.1f}" y1="{b0[1]:.1f}" x2="{b1[0]:.1f}" y2="{b1[1]:.1f}" '
            f'stroke="{color}" stroke-width="3.2" stroke-linecap="round"/>'
        )
        # Smooth 90° quadratic Bezier turning arc
        d_turn = f"M {p0[0]:.1f},{p0[1]:.1f} Q {corner[0]:.1f},{corner[1]:.1f} {p1[0]:.1f},{p1[1]:.1f}"
        parts.append(
            f'<path d="{d_turn}" fill="none" stroke="#FFFFFF" stroke-width="5.2" stroke-linecap="round"/>'
        )
        parts.append(
            f'<path d="{d_turn}" fill="none" stroke="{color}" stroke-width="2.9" stroke-linecap="round"/>'
        )
        parts.append(
            _open_arrowhead_svg(p1[0], p1[1], u1x, u1y, color=color, length=13.0, half_width=7.5, stroke_width=2.9)
        )
        if label and label.strip():
            # Apex of quadratic Bezier is at t=0.5: 0.25*p0 + 0.5*corner + 0.25*p1
            apex_x = 0.25 * p0[0] + 0.50 * corner[0] + 0.25 * p1[0]
            apex_y = 0.25 * p0[1] + 0.50 * corner[1] + 0.25 * p1[1]
            # Push label slightly outside the curve bend (toward corner)
            vx, vy = corner[0] - apex_x, corner[1] - apex_y
            vm = max(math.hypot(vx, vy), 1e-6)
            lx = apex_x + (vx / vm) * 25.0
            ly = apex_y + (vy / vm) * 25.0
            parts.append(_halo_text(lx, ly, label.strip(), fill=text_col, font_size=13.8, font_weight=900, halo_width=4.4))

    elif k == "BLOCK":
        # Bold shaft terminating in a perpendicular T-bar stop at p1
        bar_half = max(24.0, min(40.0, L * 0.30))
        t0 = (p1[0] + nx * bar_half, p1[1] + ny * bar_half)
        t1 = (p1[0] - nx * bar_half, p1[1] - ny * bar_half)

        parts.append(
            f'<line x1="{p0[0]:.1f}" y1="{p0[1]:.1f}" x2="{p1[0]:.1f}" y2="{p1[1]:.1f}" '
            f'stroke="#FFFFFF" stroke-width="5.8" stroke-linecap="round"/>'
        )
        parts.append(
            f'<line x1="{t0[0]:.1f}" y1="{t0[1]:.1f}" x2="{t1[0]:.1f}" y2="{t1[1]:.1f}" '
            f'stroke="#FFFFFF" stroke-width="6.4" stroke-linecap="round"/>'
        )
        parts.append(
            f'<line x1="{p0[0]:.1f}" y1="{p0[1]:.1f}" x2="{p1[0]:.1f}" y2="{p1[1]:.1f}" '
            f'stroke="{color}" stroke-width="3.2" stroke-linecap="round"/>'
        )
        parts.append(
            f'<line x1="{t0[0]:.1f}" y1="{t0[1]:.1f}" x2="{t1[0]:.1f}" y2="{t1[1]:.1f}" '
            f'stroke="{color}" stroke-width="3.8" stroke-linecap="round"/>'
        )
        if label and label.strip():
            mid_x = p0[0] + ux * (L * 0.44)
            mid_y = p0[1] + uy * (L * 0.44)
            snx, sny = (nx, ny) if ny <= 0 else (-nx, -ny)
            lx = mid_x + snx * 16.0
            ly = mid_y + sny * 16.0
            parts.append(_halo_text(lx, ly, label.strip(), fill=text_col, font_size=13.8, font_weight=900, halo_width=4.4))

    elif k in ("SCREEN", "GUARD"):
        # Authentic FM 1-02.2 serrated double-ended security arrow with 'S' or 'G' centered in white break
        letter = "S" if k == "SCREEN" else "G"
        gap_half = 17.0
        amp = 8.5 if k == "SCREEN" else 9.2
        sw = 2.6 if k == "SCREEN" else 3.0
        head_lead = 20.0

        mid = ((p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0)
        half_L = L / 2.0

        for direction in (-1.0, 1.0):
            dux, duy = ux * direction, uy * direction
            dnx, dny = -duy, dux
            seg_start = gap_half
            seg_end = max(seg_start + 12.0, half_L - head_lead)
            seg_len = seg_end - seg_start
            n_teeth = max(2, int(round(seg_len / 18.0)))

            arm_pts: List[Point] = [(mid[0] + dux * seg_start, mid[1] + duy * seg_start)]
            for i in range(n_teeth):
                s_peak = seg_start + seg_len * ((i + 0.5) / n_teeth)
                sign = 1.0 if i % 2 == 0 else -1.0
                arm_pts.append((mid[0] + dux * s_peak + dnx * amp * sign, mid[1] + duy * s_peak + dny * amp * sign))
            arm_pts.append((mid[0] + dux * seg_end, mid[1] + duy * seg_end))
            end_pt = (mid[0] + dux * half_L, mid[1] + duy * half_L)
            arm_pts.append(end_pt)

            pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in arm_pts)
            parts.append(
                f'<polyline points="{pts_str}" fill="none" stroke="#FFFFFF" '
                f'stroke-width="{sw + 2.4:.1f}" stroke-linecap="round" stroke-linejoin="miter" stroke-miterlimit="3"/>'
            )
            parts.append(
                f'<polyline points="{pts_str}" fill="none" stroke="{color}" '
                f'stroke-width="{sw:.1f}" stroke-linecap="round" stroke-linejoin="miter" stroke-miterlimit="3"/>'
            )
            parts.append(
                _open_arrowhead_svg(end_pt[0], end_pt[1], dux, duy, color=color, length=12.5, half_width=7.2, stroke_width=sw)
            )

        # Clean white break + bold upright S / G
        parts.append(f'<circle cx="{mid[0]:.1f}" cy="{mid[1]:.1f}" r="13.5" fill="#FFFFFF"/>')
        parts.append(
            _halo_text(
                mid[0],
                mid[1],
                letter,
                fill=text_col,
                font_size=16.5,
                font_weight=900,
                halo_width=3.0,
            )
        )
        if label and label.strip() and label.strip().upper() != letter:
            snx, sny = (nx, ny) if ny <= 0 else (-nx, -ny)
            # If line is nearly vertical, put descriptive label to right
            if abs(uy) > 0.75:
                lx, ly, anc = mid[0] + 22.0, mid[1], "start"
            else:
                lx, ly, anc = mid[0] + snx * (amp + 17.0), mid[1] + sny * (amp + 17.0), "middle"
            parts.append(_halo_text(lx, ly, label.strip(), fill=text_col, font_size=13.5, font_weight=800, anchor=anc, halo_width=4.2))

    elif k == "BOUND_DISPLACE":
        # Clean curved dashed displacement arrow (e.g. 'Smoke / Bound E')
        if len(pts) >= 3:
            dense = _sample_centripetal_catmull_rom(pts, samples_per_seg=20)
            d_curve = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in dense)
            tx = dense[-1][0] - dense[-2][0]
            ty = dense[-1][1] - dense[-2][1]
            tm = max(math.hypot(tx, ty), 1e-6)
            eux, euy = tx / tm, ty / tm
            apex = dense[len(dense) // 2]
            mid_dx = dense[len(dense) // 2 + 1][0] - dense[len(dense) // 2 - 1][0]
            mid_dy = dense[len(dense) // 2 + 1][1] - dense[len(dense) // 2 - 1][1]
            mm = max(math.hypot(mid_dx, mid_dy), 1e-6)
            mnx, mny = -mid_dy / mm, mid_dx / mm
        else:
            # Gentle graceful curve bowing upward by default
            snx, sny = (nx, ny) if ny <= 0 else (-nx, -ny)
            ctrl = ((p0[0] + p1[0]) / 2.0 + snx * (L * 0.24), (p0[1] + p1[1]) / 2.0 + sny * (L * 0.24))
            d_curve = f"M {p0[0]:.1f},{p0[1]:.1f} Q {ctrl[0]:.1f},{ctrl[1]:.1f} {p1[0]:.1f},{p1[1]:.1f}"
            tx, ty = p1[0] - ctrl[0], p1[1] - ctrl[1]
            tm = max(math.hypot(tx, ty), 1e-6)
            eux, euy = tx / tm, ty / tm
            apex = (0.25 * p0[0] + 0.50 * ctrl[0] + 0.25 * p1[0], 0.25 * p0[1] + 0.50 * ctrl[1] + 0.25 * p1[1])
            mnx, mny = snx, sny

        parts.append(
            f'<path d="{d_curve}" fill="none" stroke="#FFFFFF" stroke-width="5.0" stroke-linecap="round"/>'
        )
        parts.append(
            f'<path d="{d_curve}" fill="none" stroke="{color}" stroke-width="2.6" '
            f'stroke-dasharray="9,6" stroke-linecap="round"/>'
        )
        parts.append(
            _open_arrowhead_svg(p1[0], p1[1], eux, euy, color=color, length=12.5, half_width=7.0, stroke_width=2.6)
        )
        if label and label.strip():
            snx, sny = (mnx, mny) if mny <= 0 else (-mnx, -mny)
            lx = apex[0] + snx * 16.0
            ly = apex[1] + sny * 16.0
            parts.append(_halo_text(lx, ly, label.strip(), fill=text_col, font_size=13.6, font_weight=800, halo_width=4.2))
    else:
        raise ValueError(f"Unsupported FM 1-02.2 obstacle/task kind: {kind!r}")

    parts.append("</g>")
    return "\n".join(parts)



# ---------------------------------------------------------------------------
# Public API — 8. Unit Boundary
# ---------------------------------------------------------------------------

def draw_unit_boundary(
    pts: Sequence[Point],
    echelon: str = "||",
    upper_label: str = "212 (ME)",
    lower_label: str = "213 (SE 2)",
    color: str = CONTROL_SLATE,
    *,
    echelon_fraction: float = 0.50,
) -> str:
    """
    FM 1-02.2 Continuous Lateral Unit Boundary with pure-vector echelon ('||', 'X')
    centered in a clean white break and unboxed flanking unit labels above & below.
    """
    if len(pts) < 2:
        return ""
    fpts = [(float(x), float(y)) for x, y in pts]
    cum = _polyline_arc_lengths(fpts)
    total = cum[-1]
    if total < 10.0:
        return ""

    mid_s = total * max(0.15, min(0.85, float(echelon_fraction)))
    mid_pt, (tux, tuy) = _interp_along_polyline(fpts, cum, mid_s)
    tang_deg = math.degrees(math.atan2(tuy, tux))

    # Upward/left normal vs downward/right normal for upper_label / lower_label
    nx, ny = -tuy, tux
    # Ensure 'upper' vector points visually UP (negative y) or LEFT (negative x) for vertical boundaries
    if abs(ny) >= 0.25:
        if ny > 0:
            nx, ny = -nx, -ny
    else:
        if nx > 0:
            nx, ny = -nx, -ny

    pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in fpts)
    parts = [
        '<g class="fm1022-unit-boundary">',
        f'<polyline points="{pts_str}" fill="none" stroke="#FFFFFF" stroke-width="4.8" stroke-linejoin="round"/>',
        f'<polyline points="{pts_str}" fill="none" stroke="{color}" stroke-width="2.3" stroke-linejoin="round"/>',
    ]

    ech_svg, _ = _draw_echelon_vectors(
        mid_pt[0],
        mid_pt[1],
        tang_deg,
        echelon,
        color=color,
        stroke_width=2.6,
        scale=1.05,
    )
    parts.append(ech_svg)

    lbl_off = 20.0
    rot = _norm_readable_angle(tang_deg) if abs(tuy) > 0.15 and abs(tux) > 0.15 else None
    if upper_label and upper_label.strip():
        parts.append(
            _halo_text(
                mid_pt[0] + nx * lbl_off,
                mid_pt[1] + ny * lbl_off,
                upper_label.strip(),
                fill=color,
                font_size=14.0,
                font_weight=800,
                halo_width=4.4,
                rotate_deg=rot,
            )
        )
    if lower_label and lower_label.strip():
        parts.append(
            _halo_text(
                mid_pt[0] - nx * lbl_off,
                mid_pt[1] - ny * lbl_off,
                lower_label.strip(),
                fill=color,
                font_size=14.0,
                font_weight=800,
                halo_width=4.4,
                rotate_deg=rot,
            )
        )

    parts.append("</g>")
    return "\n".join(parts)



# ---------------------------------------------------------------------------
# Public API — 9. Phase Line (PL)
# ---------------------------------------------------------------------------

def draw_phase_line(
    x: float,
    y0: float,
    y1: float,
    name: str = "PL FEBA",
    color: str = PHASE_SLATE,
    dashed: bool = True,
) -> str:
    """
    FM 1-02.2 Vertical Phase Line with unboxed all-caps end labels at top & bottom
    (>= 13.5px bold, kept cleanly inside [y0, y1] to prevent header/footer clips).
    """
    yt = min(float(y0), float(y1))
    yb = max(float(y0), float(y1))
    has_name = bool(name and str(name).strip())
    lbl = str(name).strip().upper() if has_name else ""

    line_y0 = yt + (22.0 if has_name else 0.0)
    line_y1 = yb - (22.0 if has_name else 0.0)
    if line_y1 < line_y0 + 10.0:
        line_y0, line_y1 = yt, yb

    dash_attr = ' stroke-dasharray="11,6"' if dashed else ""
    parts = [
        '<g class="fm1022-phase-line">',
        f'<line x1="{x:.1f}" y1="{line_y0:.1f}" x2="{x:.1f}" y2="{line_y1:.1f}" '
        f'stroke="#FFFFFF" stroke-width="4.4"/>',
        f'<line x1="{x:.1f}" y1="{line_y0:.1f}" x2="{x:.1f}" y2="{line_y1:.1f}" '
        f'stroke="{color}" stroke-width="2.1"{dash_attr}/>',
    ]
    if has_name:
        parts.append(
            _halo_text(
                x,
                yt + 9.5,
                lbl,
                fill=color,
                font_size=14.0,
                font_weight=800,
                halo_width=4.4,
                letter_spacing=0.5,
            )
        )
        parts.append(
            _halo_text(
                x,
                yb - 9.5,
                lbl,
                fill=color,
                font_size=14.0,
                font_weight=800,
                halo_width=4.4,
                letter_spacing=0.5,
            )
        )
    parts.append("</g>")
    return "\n".join(parts)



# ---------------------------------------------------------------------------
# Public API — 10. Decision Point (5-Pointed Star)
# ---------------------------------------------------------------------------

def draw_decision_point(
    cx: float,
    cy: float,
    number: str = "2",
    r: float = 18.0,
    color: str = HOSTILE_RED,
    *,
    show_dp_cue: bool = True,
    cue_pos: str = "bottom",
) -> str:
    """
    FM 1-02.2 5-Pointed Star Decision Point (DP) with crisp bold numeral centered
    inside the star and optional unboxed 'DP' cue beneath (ZERO maroon pill boxes).
    """
    # Ensure comfortable interior belly for >= 14.0px bold numerals
    r_outer = max(float(r), 18.0) * 1.18
    r_inner = r_outer * 0.53

    star_pts: List[Point] = []
    for i in range(10):
        ang = math.radians(-90.0 + i * 36.0)
        rad = r_outer if i % 2 == 0 else r_inner
        star_pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))

    pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in star_pts)
    parts = [
        '<g class="fm1022-decision-point">',
        f'<polygon points="{pts_str}" fill="#FFFFFF" stroke="#FFFFFF" stroke-width="5.0" stroke-linejoin="round"/>',
        f'<polygon points="{pts_str}" fill="#FEF2F2" stroke="{color}" stroke-width="2.4" stroke-linejoin="miter" stroke-miterlimit="3"/>',
        # Optical center of a 5-point star sits ~0.07*r below circumcenter
        _halo_text(
            cx,
            cy + r_outer * 0.08,
            str(number).strip(),
            fill=HOSTILE_RED_DARK if color.upper() == HOSTILE_RED else color,
            font_size=14.5,
            font_weight=900,
            font_family=FONT_MONO,
            halo_width=2.6,
        ),
    ]
    if show_dp_cue and cue_pos != "none":
        cp = (cue_pos or "bottom").lower()
        if cp == "top":
            qx, qy, anc = cx, cy - r_outer - 9.0, "middle"
        elif cp == "right":
            qx, qy, anc = cx + r_outer + 7.0, cy + 1.0, "start"
        elif cp == "left":
            qx, qy, anc = cx - r_outer - 7.0, cy + 1.0, "end"
        else:
            qx, qy, anc = cx, cy + r_outer + 11.5, "middle"
        parts.append(
            _halo_text(
                qx,
                qy,
                f"DP {str(number).strip()}",
                fill=HOSTILE_RED_DARK if color.upper() == HOSTILE_RED else color,
                font_size=13.5,
                font_weight=800,
                anchor=anc,
                halo_width=4.0,
                letter_spacing=0.35,
            )
        )
    parts.append("</g>")
    return "\n".join(parts)



# ---------------------------------------------------------------------------
# Public API — 11. Assembly Area / CAR Coil
# ---------------------------------------------------------------------------

def draw_assembly_area(
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    label: str = "AA / CAR COIL",
    stroke: str = HOSTILE_RED,
    dashed: bool = True,
    *,
    fill: str = "rgba(220,38,38,0.04)",
    pts: Optional[Sequence[Point]] = None,
) -> str:
    """
    FM 1-02.2 Assembly Area / CAR Coil — smooth irregular tactical goose-egg
    polygon with clean unboxed haloed label.
    """
    poly = list(pts) if pts and len(pts) >= 3 else _organic_goose_egg_pts(cx, cy, rx, ry, variant="aa")
    d_path = smooth_closed_path(poly)
    dash_attr = ' stroke-dasharray="10,6"' if dashed else ""

    if pts and len(pts) >= 3:
        lx = sum(p[0] for p in poly) / len(poly)
        ly = sum(p[1] for p in poly) / len(poly)
    else:
        lx, ly = cx, cy

    parts = [
        '<g class="fm1022-assembly-area">',
        f'<path d="{d_path}" fill="{fill}" stroke="none"/>',
        f'<path d="{d_path}" fill="none" stroke="#FFFFFF" stroke-width="4.8" stroke-linejoin="round"/>',
        f'<path d="{d_path}" fill="none" stroke="{stroke}" stroke-width="2.4" stroke-linejoin="round"{dash_attr}/>',
    ]
    if label and label.strip():
        parts.append(
            _halo_text(
                lx,
                ly,
                label,
                fill=HOSTILE_RED_DARK if stroke.upper() == HOSTILE_RED else stroke,
                font_size=14.2,
                font_weight=800,
                halo_width=4.4,
                letter_spacing=0.3,
            )
        )
    parts.append("</g>")
    return "\n".join(parts)



# ---------------------------------------------------------------------------
# Wave 1 400% Zoom FM 1-02.2 Verification Contact Sheet Generator
# ---------------------------------------------------------------------------

def render_fm1022_contact_sheet_svg(out_path: str | Path) -> Path:
    """
    Render a 4x5 (20-cell) high-magnification inspection contact sheet SVG
    showcasing every FM 1-02.2 control measure and tactical mission task graphic.
    """
    W, H = 1800, 1560
    cols, rows = 4, 5
    margin_x = 28.0
    header_h = 84.0
    margin_b = 24.0
    gap = 16.0

    cell_w = (W - 2.0 * margin_x - (cols - 1) * gap) / cols
    cell_h = (H - header_h - margin_b - (rows - 1) * gap) / rows

    def _cell_origin(idx: int) -> Tuple[float, float]:
        r = idx // cols
        c = idx % cols
        return margin_x + c * (cell_w + gap), header_h + r * (cell_h + gap)

    # Each cell spec: (title, subtitle, fn(ox, oy, cw, ch) -> svg)
    def _c01(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_battle_position(
            ox + cw * 0.62,
            oy + ch * 0.56,
            148.0,
            112.0,
            echelon="|",
            label="BP 1",
            facing_deg=270.0,
            prepared=False,
            firing_limits=True,
            firing_range=96.0,
        )

    def _c02(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_battle_position(
            ox + cw * 0.62,
            oy + ch * 0.56,
            152.0,
            116.0,
            echelon="||",
            label="BP 2 (P)",
            facing_deg=270.0,
            prepared=True,
            firing_limits=True,
            firing_range=96.0,
        )

    def _c03(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_engagement_area(
            ox + cw * 0.50,
            oy + ch * 0.56,
            152.0,
            84.0,
            label="EA-1 (ME)",
            dashed=True,
        )

    def _c04(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_assembly_area(
            ox + cw * 0.50,
            oy + ch * 0.56,
            146.0,
            78.0,
            label="AA / CAR COIL",
            dashed=True,
        )

    def _c05(ox: float, oy: float, cw: float, ch: float) -> str:
        return "\n".join([
            draw_trp(ox + cw * 0.28, oy + ch * 0.58, code="101", arm=14.0),
            draw_trp(ox + cw * 0.68, oy + ch * 0.58, code="TRP 204", arm=14.0),
        ])

    def _c06(ox: float, oy: float, cw: float, ch: float) -> str:
        return "\n".join([
            draw_decision_point(ox + cw * 0.32, oy + ch * 0.53, number="1", r=22.0),
            draw_decision_point(ox + cw * 0.68, oy + ch * 0.53, number="2", r=22.0),
        ])

    def _c07(ox: float, oy: float, cw: float, ch: float) -> str:
        return "\n".join([
            draw_phase_line(ox + cw * 0.30, oy + 62.0, oy + ch - 18.0, name="PL FEBA", dashed=True),
            draw_phase_line(ox + cw * 0.70, oy + 62.0, oy + ch - 18.0, name="PL LOA", dashed=False),
        ])

    def _c08(ox: float, oy: float, cw: float, ch: float) -> str:
        return "\n".join([
            draw_unit_boundary(
                [(ox + 34.0, oy + ch * 0.43), (ox + cw - 34.0, oy + ch * 0.43)],
                echelon="||",
                upper_label="212 (ME)",
                lower_label="213 (SE 2)",
            ),
            draw_unit_boundary(
                [(ox + 34.0, oy + ch * 0.78), (ox + cw - 34.0, oy + ch * 0.78)],
                echelon="X",
                upper_label="21st BTG",
                lower_label="24th BTG",
            ),
        ])

    def _c09(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_axis_of_advance(
            [(ox + 36.0, oy + ch * 0.60), (ox + cw - 36.0, oy + ch * 0.60)],
            kind="BLUE_MAIN_ATK",
            label="MAIN ATK",
            width=26.0,
        )

    def _c10(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_axis_of_advance(
            [(ox + 36.0, oy + ch * 0.68), (ox + cw * 0.52, oy + ch * 0.54), (ox + cw - 36.0, oy + ch * 0.54)],
            kind="BLUE_SUPP_ATK",
            label="SUPP ATK",
            width=24.0,
        )

    def _c11(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_axis_of_advance(
            [
                (ox + cw - 44.0, oy + ch * 0.84),
                (ox + cw * 0.56, oy + ch * 0.78),
                (ox + cw * 0.30, oy + ch * 0.62),
                (ox + 44.0, oy + ch * 0.42),
            ],
            kind="RED_CATK",
            label="CATK",
            width=24.0,
        )

    def _c12(ox: float, oy: float, cw: float, ch: float) -> str:
        return "\n".join([
            draw_axis_of_advance(
                [(ox + cw - 36.0, oy + ch * 0.42), (ox + 36.0, oy + ch * 0.42)],
                kind="RED_MAIN_ATK",
                label="RED MAIN",
                width=22.0,
            ),
            draw_axis_of_advance(
                [(ox + cw - 36.0, oy + ch * 0.76), (ox + 48.0, oy + ch * 0.76)],
                kind="RED_SUPP_ATK",
                label="RED SUPP",
                width=20.0,
            ),
        ])

    def _c13(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_minefield_strip(
            ox + cw * 0.34,
            oy + 62.0,
            oy + ch - 18.0,
            thickness=24.0,
            lane_y=oy + ch * 0.58,
            lane_h=38.0,
            label="50m BAIT LANE",
        )

    def _c14(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_obstacle_or_task(
            "DISRUPT",
            [(ox + cw - 68.0, oy + ch * 0.58), (ox + 58.0, oy + ch * 0.58)],
            label="DISRUPT",
        )

    def _c15(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_obstacle_or_task(
            "FIX",
            [(ox + cw - 54.0, oy + ch * 0.62), (ox + 54.0, oy + ch * 0.62)],
            label="FIX",
        )

    def _c16(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_obstacle_or_task(
            "TURN",
            [
                (ox + cw * 0.74, oy + ch * 0.78),
                (ox + cw * 0.74, oy + ch * 0.44),
                (ox + cw * 0.24, oy + ch * 0.44),
            ],
            label="TURN",
        )

    def _c17(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_obstacle_or_task(
            "BLOCK",
            [(ox + cw - 60.0, oy + ch * 0.58), (ox + 72.0, oy + ch * 0.58)],
            label="BLOCK",
        )

    def _c18(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_obstacle_or_task(
            "SCREEN",
            [(ox + cw * 0.34, oy + 68.0), (ox + cw * 0.34, oy + ch - 20.0)],
            label="SEC SCREEN",
            color=HOSTILE_RED,
        )

    def _c19(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_obstacle_or_task(
            "GUARD",
            [(ox + cw * 0.34, oy + 68.0), (ox + cw * 0.34, oy + ch - 20.0)],
            label="FLANK GUARD",
            color=HOSTILE_RED,
        )

    def _c20(ox: float, oy: float, cw: float, ch: float) -> str:
        return draw_obstacle_or_task(
            "BOUND_DISPLACE",
            [(ox + 54.0, oy + ch * 0.66), (ox + cw - 54.0, oy + ch * 0.62)],
            label="Smoke / Bound E",
            color=HOSTILE_RED,
        )

    tiles = [
        ("1. Battle Position (Occupied)", "draw_battle_position · Co (|) · 270 deg · Firing Limits", _c01),
        ("2. Battle Position (Prepared)", "draw_battle_position · Bn (||) · Dashed · Firing Limits", _c02),
        ("3. Engagement Area (EA)", "draw_engagement_area · Irregular Kidney · Unboxed Halo", _c03),
        ("4. Assembly Area / Coil", "draw_assembly_area · Organic Goose-Egg · Dashed", _c04),
        ("5. Target Reference Point", "draw_trp · Boxless '+' Crosshair · Upper-Right Code", _c05),
        ("6. Decision Point (Star)", "draw_decision_point · 5-Point Star · Centered Numeral", _c06),
        ("7. Phase Lines (PL)", "draw_phase_line · All-Caps Top & Bottom End Labels", _c07),
        ("8. Unit Boundaries", "draw_unit_boundary · Echelon Break (|| / X) · Unboxed", _c08),
        ("9. Blue Main Attack Axis", "draw_axis_of_advance · BLUE_MAIN_ATK · Double-Chevron", _c09),
        ("10. Blue Supporting Axis", "draw_axis_of_advance · BLUE_SUPP_ATK · Hollow Open Shaft", _c10),
        ("11. Red Counterattack", "draw_axis_of_advance · RED_CATK · Curved Dashed Hollow", _c11),
        ("12. Red Offensive Axes", "draw_axis_of_advance · RED_MAIN_ATK & RED_SUPP_ATK", _c12),
        ("13. Minefield + Bait Lane", "draw_minefield_strip · Horned Mines + '>===<' Funnel", _c13),
        ("14. Obstacle Effect: DISRUPT", "draw_obstacle_or_task · Base Spine + 2 Staggered Arrows", _c14),
        ("15. Mission Task: FIX", "draw_obstacle_or_task · Sharp Jagged Zigzag + Arrow", _c15),
        ("16. Obstacle Effect: TURN", "draw_obstacle_or_task · 90 deg Curved Arrow + Base Bar", _c16),
        ("17. Obstacle Effect: BLOCK", "draw_obstacle_or_task · Bold Shaft + Perpendicular T-Bar", _c17),
        ("18. Security Task: SCREEN", "draw_obstacle_or_task · Serrated Double-Ended 'S' Arrow", _c18),
        ("19. Security Task: GUARD", "draw_obstacle_or_task · Serrated Double-Ended 'G' Arrow", _c19),
        ("20. Displacement: BOUND", "draw_obstacle_or_task · BOUND_DISPLACE Curved Dashed", _c20),
    ]

    svg_lines: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
        f'width="{W}" height="{H}" preserveAspectRatio="xMidYMid meet">',
        f'<rect x="0" y="0" width="{W}" height="{H}" fill="#FFFFFF"/>',
        # Header band
        f'<rect x="0" y="0" width="{W}" height="68" fill="#0F172A"/>',
        f'<text x="28" y="30" font-family="{FONT_TACTICAL}" font-size="20.0" font-weight="900" '
        f'fill="#FFFFFF" letter-spacing="0.5">'
        f'FM 1-02.2 / ATP 3-90.8 TACTICAL CONTROL MEASURES &amp; MISSION TASKS — 400% ZOOM CONTACT SHEET</text>',
        f'<text x="28" y="52" font-family="{FONT_MONO}" font-size="13.5" font-weight="600" '
        f'fill="#CBD5E1">'
        f'fm1022_graphics.py · Pure Vector Paths · Zero &lt;defs&gt; IDs · min_svg_px &gt;= 13.2px · Unboxed Haloed Cartography</text>',
    ]

    for idx, (title, sub, renderer) in enumerate(tiles):
        ox, oy = _cell_origin(idx)
        svg_lines.append(
            f'<rect x="{ox:.1f}" y="{oy:.1f}" width="{cell_w:.1f}" height="{cell_h:.1f}" '
            f'rx="6" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.4"/>'
        )
        # Subtle tile header strip
        svg_lines.append(
            f'<rect x="{ox + 1.0:.1f}" y="{oy + 1.0:.1f}" width="{cell_w - 2.0:.1f}" height="46.0" '
            f'rx="5" fill="#F8FAFC"/>'
        )
        svg_lines.append(
            f'<line x1="{ox:.1f}" y1="{oy + 47.0:.1f}" x2="{ox + cell_w:.1f}" y2="{oy + 47.0:.1f}" '
            f'stroke="#E2E8F0" stroke-width="1.1"/>'
        )
        svg_lines.append(
            f'<text x="{ox + 12.0:.1f}" y="{oy + 21.0:.1f}" font-family="{FONT_TACTICAL}" '
            f'font-size="14.2" font-weight="800" fill="#0F172A">{_esc(title)}</text>'
        )
        svg_lines.append(
            f'<text x="{ox + 12.0:.1f}" y="{oy + 39.0:.1f}" font-family="{FONT_TACTICAL}" '
            f'font-size="13.2" font-weight="500" fill="#475569">{_esc(sub)}</text>'
        )
        # Faint registration crosshairs in work zone to judge centering cleanly
        cx_cell = ox + cell_w / 2.0
        cy_cell = oy + 47.0 + (cell_h - 47.0) / 2.0
        svg_lines.append(
            f'<line x1="{cx_cell - 8:.1f}" y1="{cy_cell:.1f}" x2="{cx_cell + 8:.1f}" y2="{cy_cell:.1f}" '
            f'stroke="#F1F5F9" stroke-width="1.0"/>'
        )
        svg_lines.append(
            f'<line x1="{cx_cell:.1f}" y1="{cy_cell - 8:.1f}" x2="{cx_cell:.1f}" y2="{cy_cell + 8:.1f}" '
            f'stroke="#F1F5F9" stroke-width="1.0"/>'
        )
        svg_lines.append(renderer(ox, oy, cell_w, cell_h))

    svg_lines.append("</svg>")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(svg_lines), encoding="utf-8")
    return out


__all__ = [
    "FONT_TACTICAL",
    "FONT_MONO",
    "MIN_SVG_FONT_PX",
    "HOSTILE_RED",
    "HOSTILE_RED_DARK",
    "FRIENDLY_BLUE",
    "FRIENDLY_BLUE_DARK",
    "OBSTACLE_GREEN",
    "OBSTACLE_GREEN_DARK",
    "CONTROL_SLATE",
    "PHASE_SLATE",
    "smooth_closed_path",
    "draw_battle_position",
    "draw_engagement_area",
    "draw_trp",
    "draw_axis_of_advance",
    "draw_minefield_strip",
    "draw_obstacle_or_task",
    "draw_unit_boundary",
    "draw_phase_line",
    "draw_decision_point",
    "draw_assembly_area",
    "render_fm1022_contact_sheet_svg",
]


def _main() -> None:
    parser = argparse.ArgumentParser(description="FM 1-02.2 tactical control measures contact sheet renderer.")
    parser.add_argument("--contact-sheet", type=str, required=True, help="Output path for verification contact sheet SVG.")
    args = parser.parse_args()
    out = render_fm1022_contact_sheet_svg(args.contact_sheet)
    print(f"Wrote FM 1-02.2 contact sheet SVG: {out}")


if __name__ == "__main__":
    _main()
