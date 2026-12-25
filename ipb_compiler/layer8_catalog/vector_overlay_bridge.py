"""DB-to-Vector SVG overlay compilers bridging IPB_COMPILER outputs onto 1:50k / 1:100k baseplates."""

from __future__ import annotations

import importlib.util
import json
import math
import re
from pathlib import Path
from typing import Any, Sequence

from shapely.geometry import Polygon as ShapelyPolygon
from shapely.ops import unary_union

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer4_solver.tactical_cartography import clean_aa_display_polyline
from ipb_compiler.layer4b_eventtemp.eventtemp_solver import utm11n_to_mgrs
from ipb_compiler.layer8_catalog.catalog_diagrams import clean_active_qty as _clean_active_qty
from ipb_compiler.layer8_catalog.protractor_baseplates import get_gis_layers
from ipb_compiler.tactics_engine.micro_iv import compute_op_viewshed_wedge_10m

_OSYM_PATH = Path(__import__("os").environ.get("NTC_CATALOG_LEGACY_DIR", "data/legacy_catalog")) / "operational_symbols.py"
_spec = importlib.util.spec_from_file_location("_legacy_operational_symbols", _OSYM_PATH)
assert _spec is not None and _spec.loader is not None
_osym = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_osym)

BRANCH_TO_MIL2525: dict[str, str] = {
    "ADA": "ada",
    "ARMOR": "tank",
    "ARTILLERY": "arty",
    "ATGM": "atgm",
    "CAV_RECON": "recon",
    "CSS": "css",
    "ENGINEER": "eng",
    "EW_IW": "ew",
    "HQ_CMD": "toc",
    "INFANTRY_ISV": "isv",
    "MECH_APC": "mech_apc",
    "MECH_IFV": "mech_ifv",
    "MORTAR": "mortar",
    "MOTORIZED": "mtzd",
    "MRL": "mrl",
    "RECON": "recon",
    "UAS": "uas",
}

ECHELON_TO_MIL2525: dict[str, str] = {
    "BDE": "bde",
    "BLUE_MBCT_BDE": "bde",
    "BLUE_MBCT_BN": "bn",
    "BLUE_MBCT_CO": "co",
    "BLUE_MBCT_PLT": "plt",
    "BTG": "btg",
    "BTG_RECON_CO": "co",
    "CO": "co",
    "DTG": "div",
    "DTG_RECON": "bn",
    "MIBN_AGMR": "bn",
    "OSC": "div",
    "PLT": "plt",
}


def utm_to_svg_win(e: float, n: float, window: dict[str, Any]) -> tuple[float, float]:
    """Project UTM 11N coordinates onto 1800x1200 overlay coordinates matching exact protractor window."""
    scale_m_per_unit = float(window["width_m"]) / 1800.0
    x = (float(e) - float(window["xmin"])) / scale_m_per_unit
    y = (float(window["ymax"]) - float(n)) / scale_m_per_unit
    return x, y


def _in_window(e: float, n: float, window: dict[str, Any], pad_m: float = 0.0) -> bool:
    return (
        float(window["xmin"]) + pad_m <= e <= float(window["xmax"]) - pad_m
        and float(window["ymin"]) + pad_m <= n <= float(window["ymax"]) - pad_m
    )


def _poly_svg_path(pts: Sequence[tuple[float, float]]) -> str:
    if not pts:
        return ""
    return " ".join(f"{'M' if i == 0 else 'L'} {p[0]:.1f},{p[1]:.1f}" for i, p in enumerate(pts)) + " Z"


def _pts_svg_attr(pts: Sequence[tuple[float, float]]) -> str:
    return " ".join(f"{p[0]:.1f},{p[1]:.1f}" for p in pts)


def _shapely_geom_to_svg_path(geom: Any, window: dict[str, Any]) -> str:
    """Convert Shapely Polygon/MultiPolygon into an evenodd SVG path with holes."""
    if geom is None or geom.is_empty:
        return ""
    gtype = getattr(geom, "geom_type", "")
    if gtype == "Polygon":
        polys = [geom]
    elif gtype == "MultiPolygon":
        polys = list(geom.geoms)
    elif gtype == "GeometryCollection":
        polys = [g for g in geom.geoms if getattr(g, "geom_type", "") == "Polygon"]
    else:
        return ""
    segs: list[str] = []
    for poly in polys:
        ext = [utm_to_svg_win(c[0], c[1], window) for c in poly.exterior.coords]
        if len(ext) >= 3:
            segs.append(_poly_svg_path(ext))
        for interior in poly.interiors:
            hole = [utm_to_svg_win(c[0], c[1], window) for c in interior.coords]
            if len(hole) >= 3:
                segs.append(_poly_svg_path(hole))
    return " ".join(segs)


def _dissolved_df_fans_svg(df_fans: Sequence[dict[str, Any]], window: dict[str, Any], dash: str = "7,4") -> str:
    """Render dissolved 1x DF footprint union and 2x+ interlocking overlap without messy seams."""
    polys: list[ShapelyPolygon] = []
    raw_parts: list[str] = []
    for feat in df_fans:
        ring = (feat.get("geometry") or {}).get("coordinates", [[]])[0]
        if len(ring) >= 3:
            pts = [utm_to_svg_win(c[0], c[1], window) for c in ring]
            raw_parts.append(
                f'<path d="{_poly_svg_path(pts)}" fill="rgba(220,38,38,0.08)" stroke="#b91c1c" '
                f'stroke-width="1.3" stroke-dasharray="6,4" stroke-opacity="0.50"/>'
            )
            try:
                sp = ShapelyPolygon([(float(c[0]), float(c[1])) for c in ring])
                if not sp.is_valid:
                    sp = sp.buffer(0)
                if not sp.is_empty and sp.area > 1.0:
                    polys.append(sp)
            except Exception:
                pass
    if not polys:
        return "\n".join(raw_parts)
    try:
        u1 = unary_union(polys)
        overlaps = [
            a.intersection(b)
            for i, a in enumerate(polys)
            for b in polys[i + 1 :]
            if a.intersects(b)
        ]
        u2 = unary_union([o for o in overlaps if not o.is_empty]) if overlaps else None
        d1 = _shapely_geom_to_svg_path(u1, window)
        d2 = _shapely_geom_to_svg_path(u2, window) if u2 is not None else ""
        if not d1:
            return "\n".join(raw_parts)
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        out = [
            f'<path d="{d1}" fill="rgba(220,38,38,0.075)" fill-rule="evenodd" '
            f'stroke="#b91c1c" stroke-width="1.4"{dash_attr} stroke-opacity="0.58"/>'
        ]
        if d2:
            out.append(
                f'<path d="{d2}" fill="rgba(185,28,28,0.075)" fill-rule="evenodd" stroke="none"/>'
            )
        return "\n".join(out)
    except Exception:
        return "\n".join(raw_parts)


def _compact_sub_label(raw: str) -> str:
    """Cleanly normalize subunit short labels without corrupting ordinals or DB keys."""
    s = str(raw or "").strip()
    explicit = {
        "1/124th TK Cos": "1/124 Tk",
        "2/124th TK Cos": "2/124 Tk",
        "3/124th TK Cos": "3/124 Tk",
        "1411 TK Co [Att]": "1411 Tk",
        "2411 TK Co (CAR)": "2411 Tk",
        "2511 Prima/Radar CBR": "Prima CBR",
        "2511 Prima/Radar": "Prima MRL",
        "2 DIV AT Co [Att]": "2 Div AT",
        "21st AT Co (ATR)": "21 AT Co",
    }
    if s in explicit:
        return explicit[s]
    s = s.replace(" [Att]", "").replace(" [DS]", "").replace(" (CAR)", "").replace(" BN", "")
    s = s.replace(" TK Cos", " Tk").replace("th TK Cos", " Tk")
    s = s.replace(" APC Co", "").replace(" Tank Co", "").replace(" MTZD Co", "").replace(" TK Co", " Tk")
    s = s.replace("Mortar Bty", "Mtr").replace("AT/EN Plt", "AT/EN").replace("SHORAD / SA-22 SA-18", "SA-22/18")
    s = s.replace("SA-17 Buk Bty", "SA-17").replace("Prima/Radar CBR", "Prima CBR").replace("Prima/Radar", "Prima MRL")
    return s.strip()[:14]


def _smart_short_name(text: str, max_len: int = 24) -> str:
    """Shorten geographic names cleanly at word boundaries without mid-word chopping."""
    s = " ".join(str(text or "").split())
    if len(s) <= max_len:
        return s
    for full, abbr in (
        ("Foothills", "Fthls"),
        ("Mountains", "Mtns"),
        ("Mountain", "Mtn"),
        ("Valley", "Vly"),
        ("Ridge", "Rdg"),
    ):
        s = s.replace(full, abbr)
        if len(s) <= max_len:
            return s
    cut = s[:max_len]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" &,/-")


def _load_orbat_meta(db: IPBFoundationDB) -> dict[str, dict[str, str]]:
    rows = db.conn.execute(
        "SELECT unit_id, designation, short_label, branch_type, echelon_id FROM orbat_units"
    ).fetchall()
    return {
        str(r["unit_id"]): {
            "designation": str(r["designation"]),
            "short_label": str(r["short_label"]),
            "branch_type": str(r["branch_type"]),
            "echelon_id": str(r["echelon_id"]),
        }
        for r in rows
    }


def _enforce_min_svg_font(svg: str, min_px: float = 12.8) -> str:
    """Guarantee every SVG font-size stays at or above min_px (12.8px = 7.26pt on 1:50k/1:100k plates)."""
    def _bump(m: re.Match[str]) -> str:
        val = float(m.group(1))
        if val < min_px:
            return f'font-size="{min_px:.1f}"'
        return m.group(0)

    return re.sub(r'font-size="([0-9.]+)"', _bump, svg)


def _draw_callout_arrow(
    ax: float,
    ay: float,
    box: tuple[float, float, float, float],
    stroke_col: str = "#334155",
    standoff: float = 22.0,
    sw: float = 1.5,
) -> str:
    """Draw a white-haloed leader line + crisp arrowhead from label box edge to anchor boundary."""
    x0, y0, x1, y1 = box
    ex = min(max(ax, x0), x1)
    ey = min(max(ay, y0), y1)
    # Attach to horizontal center side when displaced diagonally so leader exits cleanly
    cx_b, cy_b = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    if abs(cx_b - ax) > 0.5 * (x1 - x0) + 14.0 and abs(cy_b - ay) > 12.0:
        ex = x0 if cx_b > ax else x1
        ey = cy_b

    dx, dy = ax - ex, ay - ey
    dist = math.hypot(dx, dy)
    if dist < 6.0:
        return ""
    ux, uy = dx / dist, dy / dist
    use_standoff = min(standoff, max(4.0, 0.38 * dist))
    if dist <= use_standoff + 5.0:
        return ""
    tx = ax - ux * use_standoff
    ty = ay - uy * use_standoff

    if abs(cx_b - ax) > 0.5 * (x1 - x0) + 16.0 and abs(cy_b - ay) > 16.0:
        mx = ex + (tx - ex) * 0.42
        pts_str = f"{ex:.1f},{ey:.1f} {mx:.1f},{ey:.1f} {tx:.1f},{ty:.1f}"
        sdx, sdy = tx - mx, ty - ey
    else:
        pts_str = f"{ex:.1f},{ey:.1f} {tx:.1f},{ty:.1f}"
        sdx, sdy = tx - ex, ty - ey

    sln = math.hypot(sdx, sdy) or 1.0
    sux, suy = sdx / sln, sdy / sln
    snx, sny = -suy, sux
    arr_len = 6.8 + sw * 0.8
    arr_hw = 2.8 + sw * 0.4
    b1x, b1y = tx - sux * arr_len + snx * arr_hw, ty - suy * arr_len + sny * arr_hw
    b2x, b2y = tx - sux * arr_len - snx * arr_hw, ty - suy * arr_len - sny * arr_hw
    tri_pts = f"{tx:.1f},{ty:.1f} {b1x:.1f},{b1y:.1f} {b2x:.1f},{b2y:.1f}"
    return "\n".join([
        f'<polyline points="{pts_str}" fill="none" stroke="rgba(255,255,255,0.92)" stroke-width="{sw + 2.2:.1f}" stroke-linecap="round" stroke-linejoin="round"/>',
        f'<polyline points="{pts_str}" fill="none" stroke="{stroke_col}" stroke-width="{sw:.1f}" stroke-linecap="round" stroke-linejoin="round"/>',
        f'<polygon points="{tri_pts}" fill="{stroke_col}" stroke="#ffffff" stroke-width="0.7" stroke-linejoin="round"/>',
    ])


def _reserve_base_elements(placer: Any, window: dict[str, Any], sym_scale: float = 1.0) -> None:
    """Reserve lower-left 100mm scale bar collar, corner grid stamps, and K1-K16 spot markers."""
    placer.reserve(0, 1105, 610, 1200)  # Lower-left 100mm scale bar
    placer.reserve(8, 8, 118, 42)       # Top-left 11S corner stamp
    placer.reserve(1660, 1152, 1794, 1194)  # Bottom-right 11S corner stamp

    gis = get_gis_layers()
    pad_x = 92.0 * sym_scale
    pad_y_top = 36.0 * sym_scale
    pad_y_bot = 24.0 * sym_scale
    for feat in gis["kt"]["features"]:
        if (feat.get("geometry") or {}).get("type") != "Point":
            continue
        ke, kn = float(feat["geometry"]["coordinates"][0]), float(feat["geometry"]["coordinates"][1])
        if _in_window(ke, kn, window, pad_m=250.0):
            kx, ky = utm_to_svg_win(ke, kn, window)
            placer.reserve(kx - pad_x, ky - pad_y_top, kx + pad_x, ky + pad_y_bot)

    for feat in gis.get("names", {}).get("features", []):
        if (feat.get("geometry") or {}).get("type") != "Point":
            continue
        ne, nn = float(feat["geometry"]["coordinates"][0]), float(feat["geometry"]["coordinates"][1])
        if _in_window(ne, nn, window, pad_m=200.0):
            nx_s, ny_s = utm_to_svg_win(ne, nn, window)
            placer.reserve(nx_s - 58.0 * sym_scale, ny_s - 16.0 * sym_scale, nx_s + 58.0 * sym_scale, ny_s + 16.0 * sym_scale)


def _corner_stamps_svg(window: dict[str, Any]) -> str:
    ymax = int(window["ymax"])
    ymin = int(window["ymin"])
    top_zone = "11S NV" if ymax >= 3900000 else "11S NU"
    bot_zone = "11S NU" if ymin < 3900000 else "11S NV"
    br_label = bot_zone if top_zone == bot_zone else f"{bot_zone} (N<00)"
    br_w = 106 if top_zone == bot_zone else 148
    br_x = 1800 - br_w - 10
    return (
        '<g id="nga-corner-stamps">'
        '<rect x="10" y="10" width="106" height="28" rx="3" fill="rgba(255,255,255,0.94)" stroke="#0369a1" stroke-width="1.5"/>'
        f'<text x="63" y="29.0" font-family="JetBrains Mono, Menlo, monospace" font-size="13.8" font-weight="900" fill="#0c4a6e" text-anchor="middle">{_osym.esc(top_zone)}</text>'
        f'<rect x="{br_x}" y="1162" width="{br_w}" height="28" rx="3" fill="rgba(255,255,255,0.94)" stroke="#0369a1" stroke-width="1.5"/>'
        f'<text x="{br_x + br_w / 2.0:.1f}" y="1181.0" font-family="JetBrains Mono, Menlo, monospace" font-size="13.8" font-weight="900" fill="#0c4a6e" text-anchor="middle">{_osym.esc(br_label)}</text>'
        "</g>"
    )


def _draw_quadrant_nai_boxes(
    db: IPBFoundationDB,
    window: dict[str, Any],
    active_ids: set[str] | None = None,
) -> tuple[list[str], list[tuple[str, float, float, float, float, bool]]]:
    """Draw dashed DB 4 Quadrant NAI boundaries first and return label candidates for post-unit placement."""
    parts: list[str] = ['<g id="quadrant-nais-layer">']
    xmin, xmax = float(window["xmin"]), float(window["xmax"])
    ymin, ymax = float(window["ymin"]), float(window["ymax"])
    label_spots: list[tuple[str, float, float, float, float, bool]] = []

    for n in db.get_quadrant_nais():
        ncode = str(n["nai_code"])
        nx0, ny0, nx1, ny1 = float(n["xmin"]), float(n["ymin"]), float(n["xmax"]), float(n["ymax"])
        if nx1 < xmin or nx0 > xmax or ny1 < ymin or ny0 > ymax:
            continue
        x0, y1 = utm_to_svg_win(nx0, ny0, window)
        x1, y0 = utm_to_svg_win(nx1, ny1, window)
        is_act = active_ids is not None and ncode in active_ids
        col = "#0284c7" if not is_act else "#0369a1"
        sw = 2.0 if is_act else 1.0
        op = "0.78" if is_act else "0.32"
        parts.append(
            f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{max(1.0, x1-x0):.1f}" height="{max(1.0, y1-y0):.1f}" '
            f'fill="{"rgba(2,132,199,0.06)" if is_act else "none"}" stroke="{col}" stroke-width="{sw}" '
            f'stroke-dasharray="9,6" stroke-opacity="{op}"/>'
        )
        cx0, cy0 = max(14.0, x0), max(14.0, y0)
        cx1, cy1 = min(1786.0, x1), min(1186.0, y1)
        if (cx1 - cx0) >= 85.0 and (cy1 - cy0) >= 65.0:
            label_spots.append((ncode, cx0, cy0, cx1, cy1, is_act))
    parts.append("</g>")
    return parts, label_spots


def _place_quadrant_nai_labels(
    label_spots: Sequence[tuple[str, float, float, float, float, bool]],
    placer: Any,
) -> list[str]:
    """Place Quadrant NAI code tags AFTER unit diamonds and HUD pills are reserved so ZERO tags collide."""
    parts: list[str] = ['<g id="quadrant-nai-tags-layer">']
    bw, bh = 86.0, 24.0
    for ncode, cx0, cy0, cx1, cy1, is_act in label_spots:
        cand_boxes = [
            (cx0 + 10.0, cy0 + 10.0),
            (cx1 - bw - 10.0, cy0 + 10.0),
            (cx0 + 10.0, cy1 - bh - 10.0),
            (cx1 - bw - 10.0, cy1 - bh - 10.0),
            (0.5 * (cx0 + cx1 - bw), cy0 + 10.0),
            (0.5 * (cx0 + cx1 - bw), cy1 - bh - 10.0),
            (cx0 + 10.0, 0.5 * (cy0 + cy1 - bh)),
            (cx1 - bw - 10.0, 0.5 * (cy0 + cy1 - bh)),
        ]
        for bx0, by0 in cand_boxes:
            box = (bx0, by0, bx0 + bw, by0 + bh)
            if not placer.overlaps(box, pad=6.0):
                placer.reserve(*box)
                cx_t, cy_t = bx0 + bw * 0.5, by0 + bh * 0.5
                parts.append(
                    f'<rect x="{bx0:.1f}" y="{by0:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3" '
                    f'fill="{"#e0f2fe" if is_act else "rgba(255,255,255,0.92)"}" stroke="#0284c7" stroke-width="{"1.5" if is_act else "1.1"}"/>'
                    f'<text x="{cx_t:.1f}" y="{cy_t + 4.5:.1f}" font-family="JetBrains Mono, Menlo, monospace" '
                    f'font-size="13.2" font-weight="900" fill="#0369a1" text-anchor="middle">{_osym.esc(ncode)}</text>'
                )
                break
    parts.append("</g>")
    return parts


def _draw_off_map_pill(
    e: float,
    n: float,
    label: str,
    sub: str,
    window: dict[str, Any],
    placer: Any,
    border_col: str = "#dc2626",
) -> str:
    """Draw a border-edge off-map arrow indicator and pill for deep DTG / artillery assets outside 1:50k bounds."""
    cx_w = 0.5 * (float(window["xmin"]) + float(window["xmax"]))
    cy_w = 0.5 * (float(window["ymin"]) + float(window["ymax"]))
    de, dn = float(e) - cx_w, float(n) - cy_w
    dist_km = math.hypot(
        max(0.0, float(window["xmin"]) - e, e - float(window["xmax"])),
        max(0.0, float(window["ymin"]) - n, n - float(window["ymax"])),
    ) / 1000.0

    # Compass direction from window
    ang_deg = math.degrees(math.atan2(dn, de))
    if -22.5 <= ang_deg < 22.5:
        compass = "E"
    elif 22.5 <= ang_deg < 67.5:
        compass = "NE"
    elif 67.5 <= ang_deg < 112.5:
        compass = "N"
    elif 112.5 <= ang_deg < 157.5:
        compass = "NW"
    elif ang_deg >= 157.5 or ang_deg < -157.5:
        compass = "W"
    elif -157.5 <= ang_deg < -112.5:
        compass = "SW"
    elif -112.5 <= ang_deg < -67.5:
        compass = "S"
    else:
        compass = "SE"

    # Intersect ray from SVG center (900, 600) with inner border [26..1774] x [44..1090]
    tx, ty = utm_to_svg_win(e, n, window)
    vx, vy = tx - 900.0, ty - 600.0
    ts = []
    if abs(vx) > 1e-3:
        ts.append(((28.0 if vx < 0 else 1772.0) - 900.0) / vx)
    if abs(vy) > 1e-3:
        ts.append(((48.0 if vy < 0 else 1090.0) - 600.0) / vy)
    t_edge = min(t for t in ts if t > 0) if ts else 1.0
    ex = min(1768.0, max(28.0, 900.0 + vx * t_edge))
    ey = min(1090.0, max(48.0, 600.0 + vy * t_edge))

    # Avoid scalebar collar in bottom-left
    if ex < 640.0 and ey > 1050.0:
        ey = 1045.0

    vn = math.hypot(vx, vy) or 1.0
    ux, uy = vx / vn, vy / vn
    bx0, by0 = ex - ux * 28.0, ey - uy * 28.0
    arr = (
        f'<line x1="{bx0:.1f}" y1="{by0:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="#ffffff" stroke-width="5.6" stroke-linecap="round"/>'
        f'<line x1="{bx0:.1f}" y1="{by0:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="{border_col}" stroke-width="3.2" marker-end="url(#arr-red)"/>'
    )
    line1 = f"OFF-MAP [{compass} {dist_km:.1f}km]: {label}"
    line2 = sub[:34] if sub else ""
    lines = [line1, line2] if line2 else [line1]
    bw, bh = _osym.pill_dims(lines, font_size=14.0, sub_font_size=13.0)
    inward_x = bx0 + (-ux * (bw * 0.55 + 16.0))
    inward_y = by0 + (-uy * (bh * 0.65 + 14.0))
    cands = [
        (inward_x, inward_y),
        (inward_x, inward_y - 46.0),
        (inward_x, inward_y + 46.0),
        (min(1760.0 - bw * 0.5, max(40.0 + bw * 0.5, ex + (-120.0 if ex > 900 else 120.0))), ey),
    ]
    pill = placer.place_pill(
        ex,
        ey,
        bw,
        bh,
        cands,
        border_col,
        "#991b1b",
        "rgba(254,242,242,0.95)",
        lines,
        font_size=14.0,
        sub_font_size=13.0,
        sub_col="#475569",
    )
    return arr + "\n" + pill


def _unit_display_parts(props: dict[str, Any], orbat_meta: dict[str, dict[str, str]]) -> tuple[str, str, str, str]:
    uid = str(props.get("unit_id", ""))
    meta = orbat_meta.get(uid, {})
    utype = BRANCH_TO_MIL2525.get(meta.get("branch_type", ""), "mech_apc")
    ech = ECHELON_TO_MIL2525.get(meta.get("echelon_id", str(props.get("echelon", ""))), "bn")
    short_lbl = meta.get("short_label") or str(props.get("short_label") or uid)
    eq = _clean_active_qty(str(props.get("equipment", "")).split(",")[0].strip())
    bda = float(props.get("bda_pct", 100.0))
    sub = f"{eq} | {bda:.0f}%" if eq else f"{bda:.0f}%"
    return utype, ech, short_lbl, sub


def _render_vehicle_glyph_svg(
    vx: float,
    vy: float,
    vcls: str,
    az_deg: float,
    col: str = "#991b1b",
    scale: float = 1.0,
) -> str:
    """Render a crisp rotated individual vehicle / weapon micro-glyph in 1800x1200 SVG coords."""
    rot = float(az_deg) - 90.0  # 0 deg = facing East in local glyph coords; Az 0=N -> -90 deg
    s = float(scale)
    if vcls == "TANK":
        inner = (
            f'<rect x="{-4.0*s:.2f}" y="{-2.5*s:.2f}" width="{8.0*s:.2f}" height="{5.0*s:.2f}" rx="{0.9*s:.2f}" '
            f'fill="{col}" stroke="#ffffff" stroke-width="{0.9*s:.2f}"/>'
            f'<circle cx="0" cy="0" r="{1.5*s:.2f}" fill="#ffffff"/>'
            f'<line x1="0" y1="0" x2="{6.4*s:.2f}" y2="0" stroke="{col}" stroke-width="{1.6*s:.2f}" stroke-linecap="round"/>'
        )
    elif vcls == "APC_IFV":
        inner = (
            f'<rect x="{-3.5*s:.2f}" y="{-2.1*s:.2f}" width="{7.0*s:.2f}" height="{4.2*s:.2f}" rx="{1.1*s:.2f}" '
            f'fill="{col}" stroke="#ffffff" stroke-width="{0.85*s:.2f}"/>'
            f'<line x1="{0.5*s:.2f}" y1="0" x2="{4.8*s:.2f}" y2="0" stroke="#ffffff" stroke-width="{1.1*s:.2f}" stroke-linecap="round"/>'
        )
    elif vcls == "ATGM":
        inner = (
            f'<polygon points="{4.4*s:.2f},0 {-3.0*s:.2f},{-3.0*s:.2f} {-1.2*s:.2f},0 {-3.0*s:.2f},{3.0*s:.2f}" '
            f'fill="#7c3aed" stroke="#ffffff" stroke-width="{0.85*s:.2f}"/>'
        )
    elif vcls in ("ARTY_SP", "MRL"):
        bar = f'<line x1="0" y1="{-1.1*s:.2f}" x2="{6.2*s:.2f}" y2="{-1.1*s:.2f}" stroke="{col}" stroke-width="{1.3*s:.2f}"/><line x1="0" y1="{1.1*s:.2f}" x2="{6.2*s:.2f}" y2="{1.1*s:.2f}" stroke="{col}" stroke-width="{1.3*s:.2f}"/>' if vcls == "MRL" else f'<line x1="0" y1="0" x2="{6.6*s:.2f}" y2="0" stroke="{col}" stroke-width="{1.5*s:.2f}" stroke-linecap="round"/>'
        inner = (
            f'<rect x="{-3.2*s:.2f}" y="{-2.4*s:.2f}" width="{6.4*s:.2f}" height="{4.8*s:.2f}" rx="{0.6*s:.2f}" '
            f'fill="{col}" stroke="#ffffff" stroke-width="{0.85*s:.2f}"/>'
            f'{bar}'
        )
    elif vcls == "MORTAR":
        inner = (
            f'<circle cx="0" cy="0" r="{2.7*s:.2f}" fill="{col}" stroke="#ffffff" stroke-width="{0.85*s:.2f}"/>'
            f'<line x1="0" y1="0" x2="{4.4*s:.2f}" y2="0" stroke="#ffffff" stroke-width="{1.1*s:.2f}"/>'
        )
    elif vcls == "ADA":
        inner = (
            f'<path d="M {-3.2*s:.2f},{2.2*s:.2f} A {3.2*s:.2f},{3.8*s:.2f} 0 1,1 {3.2*s:.2f},{2.2*s:.2f} Z" '
            f'fill="#0369a1" stroke="#ffffff" stroke-width="{0.85*s:.2f}"/>'
        )
    elif vcls == "RECON":
        inner = (
            f'<polygon points="{4.2*s:.2f},0 0,{-2.6*s:.2f} {-3.8*s:.2f},0 0,{2.6*s:.2f}" '
            f'fill="#b91c1c" stroke="#ffffff" stroke-width="{0.85*s:.2f}"/>'
        )
    elif vcls in ("EW_UAS", "C2"):
        fill_c = "#1e293b" if vcls == "C2" else "#0f766e"
        inner = (
            f'<rect x="{-2.8*s:.2f}" y="{-2.8*s:.2f}" width="{5.6*s:.2f}" height="{5.6*s:.2f}" rx="{0.8*s:.2f}" '
            f'fill="{fill_c}" stroke="#ffffff" stroke-width="{0.9*s:.2f}"/>'
        )
    else:  # ENGR / default
        inner = (
            f'<polygon points="{-3.2*s:.2f},{-2.4*s:.2f} {3.2*s:.2f},{-2.4*s:.2f} {3.2*s:.2f},{2.4*s:.2f} {-3.2*s:.2f},{2.4*s:.2f}" '
            f'fill="#15803d" stroke="#ffffff" stroke-width="{0.85*s:.2f}"/>'
        )
    return f'<g transform="translate({vx:.1f},{vy:.1f}) rotate({rot:.1f})">{inner}</g>'


def _build_legend_html(keys: Sequence[tuple[str, str, str]]) -> list[dict[str, str]]:
    out = []
    for k, lbl, inner in keys:
        svg = (
            f'<svg width="34" height="17" viewBox="0 0 36 18" preserveAspectRatio="xMidYMid meet" '
            f'style="flex-shrink:0; display:block;">{inner}</svg>'
        )
        out.append({"key": k, "label": lbl, "svg_icon": svg})
    return out


_WIN_1TO50_PROXY: dict[str, float] = {
    "xmin": 0.0,
    "xmax": 18000.0,
    "ymin": 0.0,
    "ymax": 12000.0,
    "width_m": 18000.0,
}


def _to_osym_pts(utm_pts: Sequence[Sequence[float]], window: dict[str, Any]) -> list[tuple[float, float]]:
    """Project arbitrary UTM window coordinates into _osym 1800x1200 logical space without scale distortion."""
    out: list[tuple[float, float]] = []
    for pt in utm_pts:
        sx, sy = utm_to_svg_win(float(pt[0]), float(pt[1]), window)
        out.append((sx * 10.0, (1200.0 - sy) * 10.0))
    return out


def _focused_df_fans_svg(
    df_fans: Sequence[dict[str, Any]],
    units_gj: Sequence[dict[str, Any]],
    window: dict[str, Any],
    ea_target_utm: tuple[float, float] | None,
    half_angle_deg: float = 52.0,
) -> str:
    """Option A DF visualization: forward-engaged shooters clipped to +/-52 deg sectors into EA (1x subtle wash + 2x+ interlocking halo)."""
    from shapely.geometry import MultiPolygon as ShpMultiPolygon, Polygon as ShpPolygon
    from shapely.ops import unary_union

    shooter_info: dict[str, tuple[float, float, str]] = {}
    allowed_slots = {"GUARD", "MDF_1ST_ECH", "MBZ_ATR", "ATR_OVERWATCH", "FIXING_TK", "ASSAULT_TK"}
    for uf in units_gj:
        p = uf.get("properties") or {}
        uid = str(p.get("unit_id", ""))
        slot = str(p.get("doctrinal_slot", ""))
        if uid and slot in allowed_slots:
            c = (uf.get("geometry") or {}).get("coordinates", [])
            if len(c) >= 2:
                shooter_info[uid] = (float(c[0]), float(c[1]), slot)

    def _to_svg_rings(geom: Any) -> list[list[tuple[float, float]]]:
        rings: list[list[tuple[float, float]]] = []
        geoms_it = list(geom.geoms) if isinstance(geom, ShpMultiPolygon) else [geom]
        for gg in geoms_it:
            if getattr(gg, "is_empty", True) or gg.geom_type != "Polygon":
                continue
            ext = [(float(x), float(y)) for x, y in gg.exterior.coords]
            if len(ext) >= 4:
                rings.append(ext)
        return rings

    clipped_svg_polys: list[ShpPolygon] = []
    half_rad = math.radians(half_angle_deg)
    for feat in df_fans:
        uid = str((feat.get("properties") or {}).get("unit_id", ""))
        if uid not in shooter_info:
            continue
        ring = (feat.get("geometry") or {}).get("coordinates", [[]])[0]
        if len(ring) < 4:
            continue
        try:
            fan_utm = ShpPolygon([(float(c[0]), float(c[1])) for c in ring]).buffer(0)
            if fan_utm.is_empty or fan_utm.area < 1e4:
                continue
            if ea_target_utm is not None:
                ux, uy, _ = shooter_info[uid]
                ang0 = math.atan2(ea_target_utm[1] - uy, ea_target_utm[0] - ux)
                r_w = 6400.0
                wedge_pts = [(ux, uy)] + [
                    (ux + r_w * math.cos(a), uy + r_w * math.sin(a))
                    for a in [ang0 - half_rad + (2.0 * half_rad * k / 18.0) for k in range(19)]
                ] + [(ux, uy)]
                wedge = ShpPolygon(wedge_pts).buffer(0)
                fan_utm = fan_utm.intersection(wedge)
            if fan_utm.is_empty:
                continue
            sub_geoms = list(fan_utm.geoms) if isinstance(fan_utm, ShpMultiPolygon) else [fan_utm]
            for sg in sub_geoms:
                if sg.geom_type != "Polygon" or sg.area < 2e4:
                    continue
                s_pts = [utm_to_svg_win(float(x), float(y), window) for x, y in sg.exterior.coords]
                sp = ShpPolygon(s_pts).buffer(0)
                if not sp.is_empty and sp.area > 35.0:
                    clipped_svg_polys.append(sp)
        except Exception:
            continue

    if not clipped_svg_polys:
        return ""

    svg_parts: list[str] = []
    try:
        u1 = unary_union(clipped_svg_polys).simplify(2.4, preserve_topology=True)
        for ext in _to_svg_rings(u1):
            d_p = _poly_svg_path(ext)
            svg_parts.append(
                f'<path d="{d_p}" fill="rgba(220,38,38,0.035)" stroke="#b91c1c" '
                f'stroke-width="0.9" stroke-dasharray="6,4" stroke-opacity="0.28"/>'
            )
        inter_pieces = [
            clipped_svg_polys[i].intersection(clipped_svg_polys[j])
            for i in range(len(clipped_svg_polys))
            for j in range(i + 1, len(clipped_svg_polys))
        ]
        inter_pieces = [gp for gp in inter_pieces if not gp.is_empty and gp.area > 45.0]
        if inter_pieces:
            u2 = unary_union(inter_pieces).simplify(2.4, preserve_topology=True)
            for ext in _to_svg_rings(u2):
                d_p = _poly_svg_path(ext)
                svg_parts.append(
                    f'<path d="{d_p}" fill="rgba(185,28,28,0.10)" stroke="#991b1b" '
                    f'stroke-width="1.1" stroke-dasharray="4,3" stroke-opacity="0.48"/>'
                )
    except Exception:
        return ""
    return "\n".join(svg_parts)


def _functional_slot_accent(slot: str) -> str:
    """Map doctrinal slot to sleek functional category stripe color."""
    if slot in ("CAR", "MBZ_ATR", "ATR_OVERWATCH", "EXPLOIT_TK"):
        return "#7c3aed"
    if slot in ("DS_ARTY", "SHORAD", "MRL", "MORTAR"):
        return "#b45309"
    if slot in ("BTG_RECON", "DTG_RECON", "ENGR_OBSTACLE", "BREACH_ENGR", "EW_UAS", "TOC"):
        return "#334155"
    return "#dc2626"


def _place_clean_unit_pill(
    placer: Any,
    ax: float,
    ay: float,
    lines: Sequence[str],
    accent_col: str,
    is_confirmed: bool,
    candidates: Sequence[tuple[float, float]],
) -> str:
    """Render a compact left-aligned unit card with functional accent bar via LabelPlacer."""
    title = str(lines[0]) if lines else ""
    sub = str(lines[1]) if len(lines) > 1 else ""
    bw = max(122.0, max(len(title) * 8.5, len(sub) * 7.4) + 22.0)
    bh = 39.0 if sub else 24.0

    chosen = None
    for cx, cy in candidates:
        cx_c, cy_c, box = placer._clamp_box(cx, cy, bw, bh)
        if not placer.overlaps(box, pad=5.0):
            chosen = (cx_c, cy_c, box)
            break

    if chosen is None:
        for r in (78.0, 118.0, 162.0, 212.0, 268.0, 328.0, 392.0):
            ring_hits = []
            for k in range(16):
                ang = math.radians(k * 22.5)
                cx_c, cy_c, box = placer._clamp_box(
                    ax + r * math.cos(ang),
                    ay + r * math.sin(ang),
                    bw,
                    bh,
                )
                if not placer.overlaps(box, pad=4.0):
                    ring_hits.append((math.hypot(cx_c - ax, cy_c - ay), cx_c, cy_c, box))
            if ring_hits:
                ring_hits.sort(key=lambda t: t[0])
                _, cx_c, cy_c, box = ring_hits[0]
                chosen = (cx_c, cy_c, box)
                break

    if chosen is None:
        best_sc = float("inf")
        for cx, cy in candidates:
            cx_c, cy_c, box = placer._clamp_box(cx, cy, bw, bh)
            sc = placer._overlap_area(box) + 0.05 * math.hypot(cx_c - ax, cy_c - ay)
            if sc < best_sc:
                best_sc = sc
                chosen = (cx_c, cy_c, box)

    cx_c, cy_c, box = chosen
    placer.reserve(*box)
    x0, y0, x1, y1 = box
    leader_svg = ""
    if not (x0 - 2.0 <= ax <= x1 + 2.0 and y0 - 2.0 <= ay <= y1 + 2.0):
        leader_svg = _draw_callout_arrow(ax, ay, box, stroke_col="#334155", standoff=23.0, sw=1.6)

    bg_col = "rgba(254,249,195,0.96)" if is_confirmed else "rgba(255,255,255,0.94)"
    border_c = "#ca8a04" if is_confirmed else "#94a3b8"
    border_w = "1.4" if is_confirmed else "1.0"
    sub_svg = (
        f'<text x="{x0 + 10.0:.1f}" y="{y0 + 31.8:.1f}" font-family="Inter, Arial, sans-serif" '
        f'font-size="13.0" font-weight="600" fill="#475569">{_osym.esc(sub)}</text>'
        if sub
        else ""
    )
    pill_svg = (
        f'<g class="unit-callout">'
        f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3" '
        f'fill="{bg_col}" stroke="{border_c}" stroke-width="{border_w}"/>'
        f'<rect x="{x0:.1f}" y="{y0:.1f}" width="4.5" height="{bh:.1f}" rx="1.5" fill="{accent_col}"/>'
        f'<text x="{x0 + 10.0:.1f}" y="{y0 + 15.8:.1f}" font-family="Inter, Arial, sans-serif" '
        f'font-size="14.5" font-weight="800" fill="#0f172a">{_osym.esc(title)}</text>'
        f'{sub_svg}</g>'
    )
    if getattr(placer, "defer", False):
        if leader_svg:
            placer.deferred_leaders.append(leader_svg)
        placer.deferred_pills.append(pill_svg)
        return ""
    return (leader_svg + "\n" + pill_svg).strip()


def _render_minefield_svg(feat: dict[str, Any], window: dict[str, Any], placer: Any) -> str:
    """Render FM 1-02.2 AT minefield polygon with 2 staggered AT mine rows (solid vs planned (P) UMZ)."""
    from shapely.geometry import Point as ShpPoint, Polygon as ShpPolygon

    props = feat.get("properties") or {}
    fc = str(props.get("feature_class", "MINEFIELD_FIX"))
    ring = (feat.get("geometry") or {}).get("coordinates", [[]])[0]
    if len(ring) < 4:
        return ""
    if not any(_in_window(float(c[0]), float(c[1]), window, pad_m=300.0) for c in ring):
        return ""
    pts = [utm_to_svg_win(float(c[0]), float(c[1]), window) for c in ring[:-1]]
    if len(pts) < 4:
        return ""

    is_scat = fc == "MINEFIELD_SCAT"
    d_poly = _poly_svg_path(pts + [pts[0]])
    fill_c = "rgba(22,163,74,0.05)" if is_scat else "rgba(22,163,74,0.09)"
    dash_a = ' stroke-dasharray="5,3.5"' if is_scat else ""
    out: list[str] = [
        f'<path d="{d_poly}" fill="{fill_c}" stroke="#ffffff" stroke-width="2.8" stroke-opacity="0.78"{dash_a}/>',
        f'<path d="{d_poly}" fill="none" stroke="#15803d" stroke-width="1.6"{dash_a}/>',
    ]

    # Stamp 2 staggered rows of FM 1-02.2 AT mine circles inside the rectangle along its spine
    p0x, p0y = 0.5 * (pts[0][0] + pts[3][0]), 0.5 * (pts[0][1] + pts[3][1])
    p1x, p1y = 0.5 * (pts[1][0] + pts[2][0]), 0.5 * (pts[1][1] + pts[2][1])
    dx, dy = p1x - p0x, p1y - p0y
    L = math.hypot(dx, dy)
    D = math.hypot(pts[3][0] - pts[0][0], pts[3][1] - pts[0][1])
    if L >= 8.0 and D >= 4.0:
        ux, uy = dx / L, dy / L
        nx, ny = -uy, ux
        shp = ShpPolygon(pts).buffer(0.5)
        n_steps = max(3, int(L // 11.5))
        lat_off = min(4.5, 0.23 * D)
        for row_i, sgn in enumerate((-1.0, 1.0)):
            for k in range(n_steps):
                t = (k + (0.65 if row_i == 1 else 0.35)) / n_steps
                if t <= 0.06 or t >= 0.94:
                    continue
                mx = p0x + dx * t + nx * (sgn * lat_off)
                my = p0y + dy * t + ny * (sgn * lat_off)
                if not shp.is_empty and not shp.contains(ShpPoint(mx, my)):
                    continue
                if is_scat:
                    out.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="2.1" fill="#ffffff" stroke="#15803d" stroke-width="1.15"/>')
                else:
                    out.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="2.0" fill="#15803d" stroke="#ffffff" stroke-width="0.45"/>')

    if is_scat:
        cx_m = sum(p[0] for p in pts) / len(pts)
        cy_m = sum(p[1] for p in pts) / len(pts)
        lbl = "(P) UMZ"
        out.append(
            placer.place_halo(
                cx_m, cy_m,
                [(cx_m, cy_m - 18.0), (cx_m, cy_m + 20.0), (cx_m + 38.0, cy_m), (cx_m - 38.0, cy_m)],
                [lbl], fill="#15803d", font_size=13.2, use_leader=True, leader_col="#15803d",
            )
        )
    return "\n".join(out)


def _render_at_ditch_svg(coords: Sequence[Sequence[float]], window: dict[str, Any]) -> str:
    """Render FM 1-02.2 Anti-Tank Ditch line with filled green sawtooth triangles facing approach."""
    if len(coords) < 2:
        return ""
    if not any(_in_window(float(c[0]), float(c[1]), window, pad_m=300.0) for c in coords):
        return ""
    spts = [utm_to_svg_win(float(c[0]), float(c[1]), window) for c in coords]
    pstr = _pts_svg_attr(spts)
    out: list[str] = [
        f'<polyline points="{pstr}" fill="none" stroke="#ffffff" stroke-width="4.2" stroke-linecap="round" stroke-opacity="0.85"/>',
        f'<polyline points="{pstr}" fill="none" stroke="#15803d" stroke-width="2.0" stroke-linecap="round"/>',
    ]
    for (x0, y0), (x1, y1) in zip(spts[:-1], spts[1:]):
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy)
        if L < 10.0:
            continue
        ux, uy = dx / L, dy / L
        nx, ny = -uy, ux
        n_teeth = max(2, int(L // 12.5))
        for k in range(n_teeth):
            t = (k + 0.5) / n_teeth
            cx, cy = x0 + dx * t, y0 + dy * t
            b0x, b0y = cx - ux * 4.5, cy - uy * 4.5
            b1x, b1y = cx + ux * 4.5, cy + uy * 4.5
            apex_x, apex_y = cx + nx * 6.5, cy + ny * 6.5
            out.append(
                f'<polygon points="{b0x:.1f},{b0y:.1f} {b1x:.1f},{b1y:.1f} {apex_x:.1f},{apex_y:.1f}" '
                f'fill="#15803d" stroke="#ffffff" stroke-width="0.6"/>'
            )
    return "\n".join(out)


def _render_obstacle_lane_svg(feat: dict[str, Any], window: dict[str, Any], placer: Any) -> str:
    """Render FM 1-02.2 funnel gap/lane brackets (`50m` bait gap or friendly CATK `LANE`)."""
    props = feat.get("properties") or {}
    coords = (feat.get("geometry") or {}).get("coordinates", [])
    if len(coords) < 2:
        return ""
    if not any(_in_window(float(c[0]), float(c[1]), window, pad_m=200.0) for c in coords):
        return ""
    spts = [utm_to_svg_win(float(c[0]), float(c[1]), window) for c in coords]
    x0, y0 = spts[0]
    x1, y1 = spts[-1]
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    hl = min(13.0, max(8.0, 0.45 * L))
    sep = 7.2
    out: list[str] = []
    for sgn in (-1.0, 1.0):
        bx0, by0 = mx - ux * hl + nx * (sgn * sep), my - uy * hl + ny * (sgn * sep)
        bx1, by1 = mx + ux * hl + nx * (sgn * sep), my + uy * hl + ny * (sgn * sep)
        f0x, f0y = bx0 - ux * 3.5 + nx * (sgn * 3.5), by0 - uy * 3.5 + ny * (sgn * 3.5)
        f1x, f1y = bx1 + ux * 3.5 + nx * (sgn * 3.5), by1 + uy * 3.5 + ny * (sgn * 3.5)
        pts_l = f"{f0x:.1f},{f0y:.1f} {bx0:.1f},{by0:.1f} {bx1:.1f},{by1:.1f} {f1x:.1f},{f1y:.1f}"
        out.append(f'<polyline points="{pts_l}" fill="none" stroke="#ffffff" stroke-width="3.8" stroke-linecap="round"/>')
        out.append(f'<polyline points="{pts_l}" fill="none" stroke="#15803d" stroke-width="1.9" stroke-linecap="round"/>')
    kind = str(props.get("kind", "BAIT_GAP")).upper()
    lbl = "50m GAP" if kind == "BAIT_GAP" else "LANE"
    out.append(
        placer.place_halo(
            mx, my,
            [(mx, my + 22.0), (mx, my - 22.0), (mx + 34.0, my), (mx - 34.0, my)],
            [lbl], fill="#15803d", font_size=13.2, use_leader=True, leader_col="#15803d",
        )
    )
    return "\n".join(out)


def _render_obstacle_turn_svg(coords: Sequence[Sequence[float]], window: dict[str, Any], placer: Any) -> str:
    """Render sleek curved FM 1-02.2 green TURN obstacle effect arrow."""
    if len(coords) < 2:
        return ""
    if not any(_in_window(float(c[0]), float(c[1]), window, pad_m=300.0) for c in coords):
        return ""
    spts = [utm_to_svg_win(float(c[0]), float(c[1]), window) for c in coords]
    if len(spts) >= 3:
        d_turn = f"M {spts[0][0]:.1f},{spts[0][1]:.1f} Q {spts[1][0]:.1f},{spts[1][1]:.1f} {spts[-1][0]:.1f},{spts[-1][1]:.1f}"
    else:
        d_turn = f"M {spts[0][0]:.1f},{spts[0][1]:.1f} L {spts[-1][0]:.1f},{spts[-1][1]:.1f}"
    tx, ty = spts[-1]
    px, py = spts[-2]
    dx, dy = tx - px, ty - py
    ln = math.hypot(dx, dy) or 1.0
    ux, uy = dx / ln, dy / ln
    nx, ny = -uy, ux
    tip_pts = f"{tx:.1f},{ty:.1f} {tx - ux * 11 + nx * 5.5:.1f},{ty - uy * 11 + ny * 5.5:.1f} {tx - ux * 11 - nx * 5.5:.1f},{ty - uy * 11 - ny * 5.5:.1f}"
    mid = spts[1] if len(spts) >= 3 else (0.5 * (spts[0][0] + spts[-1][0]), 0.5 * (spts[0][1] + spts[-1][1]))
    out = [
        f'<path d="{d_turn}" fill="none" stroke="#ffffff" stroke-width="4.8" stroke-linecap="round" stroke-opacity="0.88"/>',
        f'<path d="{d_turn}" fill="none" stroke="#15803d" stroke-width="2.5" stroke-linecap="round"/>',
        f'<polygon points="{tip_pts}" fill="#15803d" stroke="#ffffff" stroke-width="1.0"/>',
        placer.place_halo(
            mid[0], mid[1],
            [(mid[0], mid[1] - 20.0), (mid[0], mid[1] + 20.0), (mid[0] + 32.0, mid[1])],
            ["TURN"], fill="#15803d", font_size=13.2, use_leader=True, leader_col="#15803d",
        ),
    ]
    return "\n".join(out)


def _render_op_viewshed_fans_svg(
    op_markers: Sequence[dict[str, Any]],
    aa_polys: Sequence[Sequence[Sequence[float]]],
    threat_az_deg: float,
    window: dict[str, Any],
) -> tuple[str, bool]:
    """Render 10m-DEM terrain-clipped optical observation wedges from placed OPFOR Recon OPs."""
    parts: list[str] = ['<g id="op-viewshed-fans-layer">']
    rendered_any = False
    for feat in op_markers:
        coords = (feat.get("geometry") or {}).get("coordinates", [])
        if len(coords) < 2:
            continue
        oe, on = float(coords[0]), float(coords[1])
        if not (
            float(window["xmin"]) - 1400.0 <= oe <= float(window["xmax"]) + 1400.0
            and float(window["ymin"]) - 1400.0 <= on <= float(window["ymax"]) + 1400.0
        ):
            continue
        # Aim toward incoming Blue AA segment upstream of the OP, blended with threat_az_deg
        aim_az = float(threat_az_deg)
        if aa_polys and len(aa_polys[0]) >= 2:
            me_pts = aa_polys[0]
            # Pick a point on Main Effort AA ~2 km upstream of closest approach
            dists = [math.hypot(float(p[0]) - oe, float(p[1]) - on) for p in me_pts]
            best_i = int(min(range(len(dists)), key=lambda i: dists[i]))
            up_i = max(0, best_i - max(1, len(me_pts) // 6))
            dx_a = float(me_pts[up_i][0]) - oe
            dy_a = float(me_pts[up_i][1]) - on
            if math.hypot(dx_a, dy_a) > 350.0:
                aa_az = (90.0 - math.degrees(math.atan2(dy_a, dx_a))) % 360.0
                # Shortest-arc 60/40 blend between AA target azimuth and general threat azimuth
                diff = ((aa_az - threat_az_deg + 540.0) % 360.0) - 180.0
                aim_az = (threat_az_deg + 0.60 * diff) % 360.0

        wedge_utm = compute_op_viewshed_wedge_10m(
            (oe, on), aim_az, half_angle_deg=58.0, max_range_m=3900.0, obs_h=2.0, tgt_h=2.0, n_rays=54, n_steps=72,
        )
        if len(wedge_utm) < 5:
            continue
        spts = [utm_to_svg_win(p[0], p[1], window) for p in wedge_utm]
        d_str = _poly_svg_path(spts)
        parts.append(
            f'<path d="{d_str}" fill="rgba(217,119,6,0.12)" stroke="#b45309" '
            f'stroke-width="1.35" stroke-dasharray="5,3" stroke-opacity="0.72" stroke-linejoin="round"/>'
        )
        # Crisp flank optical ray borders back to OP origin
        ox_s, oy_s = spts[0]
        fl_x, fl_y = spts[1]
        fr_x, fr_y = spts[-2]
        parts.append(
            f'<line x1="{ox_s:.1f}" y1="{oy_s:.1f}" x2="{fl_x:.1f}" y2="{fl_y:.1f}" '
            f'stroke="#b45309" stroke-width="1.05" stroke-opacity="0.58"/>'
        )
        parts.append(
            f'<line x1="{ox_s:.1f}" y1="{oy_s:.1f}" x2="{fr_x:.1f}" y2="{fr_y:.1f}" '
            f'stroke="#b45309" stroke-width="1.05" stroke-opacity="0.58"/>'
        )
        rendered_any = True
    parts.append("</g>")
    return ("\n".join(parts) if rendered_any else ""), rendered_any


def _render_suas_orbit_svg(
    units_gj: Sequence[dict[str, Any]],
    ea_target_utm: tuple[float, float] | None,
    me_vec: tuple[float, float],
    window: dict[str, Any],
    placer: Any,
) -> tuple[str, bool]:
    """Render an airborne OPFOR Orlan-10 / sUAS patrol racetrack orbit when EW/UAS is active."""
    if ea_target_utm is None:
        return "", False
    ew_gcs_utm: tuple[float, float] | None = None
    has_active_uas = False
    for feat in units_gj:
        p = feat.get("properties") or {}
        if float(p.get("bda_pct", 100.0)) <= 15.0:
            continue
        eq = str(p.get("equipment", "")).upper()
        slot = str(p.get("doctrinal_slot", "")).upper()
        lbl = str(p.get("short_label", "")).upper()
        if "ORLAN" in eq or slot == "EW_UAS" or "EW/UAS" in lbl:
            has_active_uas = True
            if slot == "EW_UAS" or "EW/UAS" in lbl:
                coords = (feat.get("geometry") or {}).get("coordinates", [])
                if len(coords) >= 2 and _in_window(float(coords[0]), float(coords[1]), window, pad_m=150.0):
                    ew_gcs_utm = (float(coords[0]), float(coords[1]))
    if not has_active_uas:
        return "", False

    # Position the airborne orbit slightly forward & flank-offset from EA so it doesn't crowd minefields/TRPs
    ax, ay = float(me_vec[0]), float(me_vec[1])
    an = math.hypot(ax, ay) or 1.0
    ax, ay = ax / an, ay / an
    px_perp, py_perp = -ay, ax
    # Prefer northern offset unless too close to top border
    xmin, xmax = float(window["xmin"]), float(window["xmax"])
    ymin, ymax = float(window["ymin"]), float(window["ymax"])
    cand_centers = [
        (ea_target_utm[0] - 1150.0 * ax + 1450.0 * px_perp, ea_target_utm[1] - 1150.0 * ay + 1450.0 * py_perp),
        (ea_target_utm[0] - 1150.0 * ax - 1450.0 * px_perp, ea_target_utm[1] - 1150.0 * ay - 1450.0 * py_perp),
    ]
    def _margin_score(pt: tuple[float, float]) -> float:
        return min(pt[0] - xmin, xmax - pt[0], pt[1] - ymin, ymax - pt[1])
    oc_e, oc_n = max(cand_centers, key=_margin_score)
    oc_e = max(xmin + 2400.0, min(xmax - 2400.0, oc_e))
    oc_n = max(ymin + 1700.0, min(ymax - 1700.0, oc_n))

    # Build smooth racetrack stadium points in UTM (length ~3.2 km, width ~1.15 km)
    half_straight = 1020.0
    r_turn = 560.0
    stadium_utm: list[tuple[float, float]] = []
    # Right turn semicircle (+half_straight)
    for k in range(13):
        ang = -math.pi * 0.5 + math.pi * (k / 12.0)
        lx = half_straight + r_turn * math.cos(ang)
        ly = r_turn * math.sin(ang)
        stadium_utm.append((oc_e + lx * ax + ly * px_perp, oc_n + lx * ay + ly * py_perp))
    # Left turn semicircle (-half_straight)
    for k in range(13):
        ang = math.pi * 0.5 + math.pi * (k / 12.0)
        lx = -half_straight + r_turn * math.cos(ang)
        ly = r_turn * math.sin(ang)
        stadium_utm.append((oc_e + lx * ax + ly * px_perp, oc_n + lx * ay + ly * py_perp))

    spts = [utm_to_svg_win(p[0], p[1], window) for p in stadium_utm]
    d_orb = _poly_svg_path(spts)

    parts: list[str] = ['<g id="suas-orbit-layer">']
    # Optional subtle datalink tether from active EW/UAS GCS to closest stadium vertex
    if ew_gcs_utm is not None:
        gx_s, gy_s = utm_to_svg_win(ew_gcs_utm[0], ew_gcs_utm[1], window)
        near_pt = min(spts, key=lambda pt: math.hypot(pt[0] - gx_s, pt[1] - gy_s))
        parts.append(
            f'<line x1="{gx_s:.1f}" y1="{gy_s:.1f}" x2="{near_pt[0]:.1f}" y2="{near_pt[1]:.1f}" '
            f'stroke="#4338ca" stroke-width="1.15" stroke-dasharray="3,5" stroke-opacity="0.42"/>'
        )
    parts.append(
        f'<path d="{d_orb}" fill="rgba(79,70,229,0.045)" stroke="#ffffff" '
        f'stroke-width="4.2" stroke-dasharray="9,5" stroke-opacity="0.78"/>'
    )
    parts.append(
        f'<path d="{d_orb}" fill="none" stroke="#4338ca" '
        f'stroke-width="2.0" stroke-dasharray="9,5" stroke-opacity="0.86"/>'
    )

    # Fixed-wing Orlan-10 UAV glyph on the top straight leg + directional chevron on opposite leg
    top_u = (oc_e + r_turn * px_perp, oc_n + r_turn * py_perp)
    bot_u = (oc_e - r_turn * px_perp, oc_n - r_turn * py_perp)
    tx_s, ty_s = utm_to_svg_win(top_u[0], top_u[1], window)
    bx_s, by_s = utm_to_svg_win(bot_u[0], bot_u[1], window)
    # Screen heading for +ax (svg y is inverted relative to UTM N)
    hdg_deg = math.degrees(math.atan2(-ay, ax))
    # Top leg travels along -ax (counter-clockwise in math -> clockwise/leftward); orient UAV along track
    uav_deg = (hdg_deg + 180.0) % 360.0
    parts.append(
        f'<g transform="translate({tx_s:.1f},{ty_s:.1f}) rotate({uav_deg:.1f})">'
        '<path d="M 11,0 L 3,-2 L -2,-11 L -5,-11 L -2,-2 L -9,-1.5 L -12,-5 L -14,-5 L -11,0 '
        'L -14,5 L -12,5 L -9,1.5 L -2,2 L -5,11 L -2,11 L 3,2 Z" '
        'fill="#312e81" stroke="#ffffff" stroke-width="2.4" paint-order="stroke" stroke-linejoin="round"/>'
        '</g>'
    )
    # Opposite-leg directional chevron
    parts.append(
        f'<g transform="translate({bx_s:.1f},{by_s:.1f}) rotate({hdg_deg:.1f})">'
        '<polygon points="7,0 -4,-4.5 -2,0 -4,4.5" fill="#4338ca" stroke="#ffffff" stroke-width="1.4" paint-order="stroke"/>'
        '</g>'
    )
    placer.reserve(tx_s - 15.0, ty_s - 14.0, tx_s + 15.0, ty_s + 14.0)

    # Collision-free orbit HUD pill (>7.5pt printed via 13.2 SVG px)
    oc_sx, oc_sy = utm_to_svg_win(oc_e, oc_n, window)
    pill_lines = ["ORLAN-10 sUAS ORBIT", "Ground Defilade Exposed"]
    pw, ph = _osym.pill_dims(pill_lines, font_size=13.0)
    parts.append(
        placer.place_pill(
            tx_s, ty_s, pw, ph,
            [
                (tx_s, ty_s - 28.0),
                (oc_sx, oc_sy),
                (tx_s + 86.0, ty_s - 22.0),
                (tx_s - 86.0, ty_s - 22.0),
                (bx_s, by_s + 28.0),
            ],
            "#4338ca", "#312e81", "rgba(255,255,255,0.94)", pill_lines, font_size=13.0,
        )
    )
    parts.append("</g>")
    return "\n".join(parts), True


def summarize_sittemp_micro_iv_and_trps(geojson_path: str | Path) -> dict[str, Any]:
    """Summarize CMx2 v4.0 6-band Micro-IV hull-down, Javelin crests, hide pockets, and 50m blind TRPs."""
    gj = json.loads(Path(geojson_path).read_text(encoding="utf-8"))
    total_bps = 0
    true_hd = 0
    jav_crests = 0
    hide_15_40 = 0
    hide_60_120 = 0
    exposed_fwd = 0
    hd_turret_vals: list[float] = []
    hd_hull_vals: list[float] = []
    trp_count = 0
    blind_trp_count = 0
    trp_radius_m = 50
    max_trp_los = 0.0

    for feat in gj.get("features", []):
        p = feat.get("properties") or {}
        fc = str(p.get("feature_class", ""))
        if fc == "SUBUNIT_BP":
            total_bps += 1
            hd_cls = str(p.get("hull_down_class") or "")
            hdist = float(p.get("hide_dist_m") or 0.0)
            if hd_cls == "TRUE_HULL_DOWN":
                true_hd += 1
                hd_turret_vals.append(float(p.get("turret_los_pct") or 0.0))
                hd_hull_vals.append(float(p.get("hull_los_pct") or 0.0))
            elif hd_cls == "EXPOSED_FORWARD_SLOPE":
                exposed_fwd += 1
            if bool(p.get("javelin_crest", False)) or hd_cls == "DISMOUNT_JAVELIN_CREST":
                jav_crests += 1
            if (10.0 <= hdist <= 45.0) or hd_cls == "TURRET_DOWN_HIDE_15_40M":
                hide_15_40 += 1
            elif hdist > 45.0 or hd_cls == "TURRET_DOWN_HIDE_60_120M":
                hide_60_120 += 1
        elif fc == "TRP":
            trp_count += 1
            if p.get("trp_radius_m") is not None:
                trp_radius_m = int(round(float(p["trp_radius_m"])))
            if bool(p.get("zero_los_blind_pocket", False)):
                blind_trp_count += 1
                max_trp_los = max(max_trp_los, float(p.get("defender_los_pct") or 0.0))

    avg_t_los = round(sum(hd_turret_vals) / len(hd_turret_vals), 1) if hd_turret_vals else 0.0
    avg_h_los = round(sum(hd_hull_vals) / len(hd_hull_vals), 1) if hd_hull_vals else 0.0
    return {
        "total_bps": total_bps,
        "true_hull_down": true_hd,
        "javelin_crests": jav_crests,
        "hide_15_40m": hide_15_40,
        "hide_60_120m": hide_60_120,
        "exposed_forward": exposed_fwd,
        "avg_hd_turret_los_pct": avg_t_los,
        "avg_hd_hull_los_pct": avg_h_los,
        "trp_count": trp_count,
        "blind_trp_count": blind_trp_count,
        "trp_radius_m": trp_radius_m,
        "max_blind_trp_los_pct": round(max_trp_los, 1),
    }


def compile_sittemp_overlay_svg(
    ecoa_id: str,
    geojson_path: Path,
    meta_path: Path,
    db: IPBFoundationDB,
    window: dict[str, Any],
    sym_size: float = 20.5,
) -> tuple[str, list[dict[str, str]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Compile a crisp FM 1-02.2 tactical vector SVG overlay for a 1:50,000 SITTEMP sheet."""
    gj = json.loads(geojson_path.read_text(encoding="utf-8"))
    plate_meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    orbat_meta = _load_orbat_meta(db)

    placer = _osym.LabelPlacer(width=1800, height=1200, margin=14, defer=True)
    _reserve_base_elements(placer, window, sym_scale=1.0)

    parts: list[str] = [_osym.svg_defs(), _corner_stamps_svg(window), '<g clip-path="url(#map-viewport-clip)">']

    # Separate GeoJSON features cleanly
    units_gj = []
    df_fans = []
    ada_fans = []
    ea_polys = []
    minefields = []
    at_ditches = []
    obs_lanes = []
    obs_effects = []
    subsequent_bps = []
    op_markers = []
    trp_markers = []
    bn_footprints = []
    subunit_bps = []
    indiv_vehicles = []
    lines_by_cls: dict[str, list[dict[str, Any]]] = {}
    for feat in gj.get("features", []):
        p = feat.get("properties") or {}
        fc = str(p.get("feature_class", ""))
        if fc == "ORBAT_UNIT":
            units_gj.append(feat)
        elif fc == "MASKED_DF_FAN":
            df_fans.append(feat)
        elif fc == "MASKED_ADA_FAN":
            ada_fans.append(feat)
        elif fc == "EA":
            ea_polys.append(feat)
        elif fc in ("MINEFIELD_FIX", "MINEFIELD_TURN", "MINEFIELD_SCAT"):
            minefields.append(feat)
        elif fc == "AT_DITCH":
            at_ditches.append(feat)
        elif fc == "OBSTACLE_LANE":
            obs_lanes.append(feat)
        elif fc == "OBSTACLE_EFFECT":
            obs_effects.append(feat)
        elif fc == "SUBSEQUENT_BP":
            subsequent_bps.append(feat)
        elif fc == "OP_MARKER":
            op_markers.append(feat)
        elif fc == "TRP":
            trp_markers.append(feat)
        elif fc == "BN_FOOTPRINT":
            bn_footprints.append(feat)
        elif fc == "SUBUNIT_BP":
            subunit_bps.append(feat)
        elif fc == "INDIVIDUAL_VEHICLE":
            indiv_vehicles.append(feat)
        else:
            lines_by_cls.setdefault(fc, []).append(feat)

    # Determine primary EA UTM center for focused directional DF sector clipping
    ea_target_utm: tuple[float, float] | None = None
    if ea_polys:
        p_ea = ea_polys[0].get("properties") or {}
        cen_u = p_ea.get("center_xy")
        if isinstance(cen_u, (list, tuple)) and len(cen_u) >= 2:
            ea_target_utm = (float(cen_u[0]), float(cen_u[1]))
        else:
            ring_u = (ea_polys[0].get("geometry") or {}).get("coordinates", [[]])[0]
            if len(ring_u) >= 3:
                ea_target_utm = (
                    sum(float(c[0]) for c in ring_u[:-1]) / max(1, len(ring_u) - 1),
                    sum(float(c[1]) for c in ring_u[:-1]) / max(1, len(ring_u) - 1),
                )

    u_frontages_km: dict[str, float] = {
        str((f.get("properties") or {}).get("unit_id", "")): float((f.get("properties") or {}).get("frontage_km", 0.0))
        for f in bn_footprints
    }

    # 1. Focused Directional DF Sectors (1x subtle wash + 2x+ interlocking zone) & ADA Umbrella
    parts.append('<g id="fans-layer">')
    for feat in ada_fans:
        ring = (feat.get("geometry") or {}).get("coordinates", [[]])[0]
        if len(ring) >= 3:
            pts = [utm_to_svg_win(c[0], c[1], window) for c in ring]
            parts.append(f'<path d="{_poly_svg_path(pts)}" fill="rgba(2,132,199,0.05)" stroke="#0284c7" stroke-width="1.3" stroke-dasharray="8,5" stroke-opacity="0.55"/>')
    if df_fans:
        parts.append(_focused_df_fans_svg(df_fans, units_gj, window, ea_target_utm))
    parts.append("</g>")

    # 2. Quadrant NAI dashed grid rectangles (tags placed after unit/pill reservations)
    nai_box_parts, nai_label_spots = _draw_quadrant_nai_boxes(db, window)
    parts.extend(nai_box_parts)

    # 3. Engagement Area (Smooth Terrain-Shaped EA Kill Zone)
    has_ea = False
    ea_center_svg: tuple[float, float] | None = None
    for feat in ea_polys:
        p_ea = feat.get("properties") or {}
        ring = (feat.get("geometry") or {}).get("coordinates", [[]])[0]
        if len(ring) >= 3:
            has_ea = True
            pts = [utm_to_svg_win(c[0], c[1], window) for c in ring]
            base_pts = pts[:-1] if len(pts) > 3 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1.0 else pts
            d_path = _osym.smooth_closed_path(base_pts) if len(base_pts) >= 4 else _poly_svg_path(pts)
            parts.append(f'<path d="{d_path}" fill="url(#ea-hatch)" fill-opacity="0.72" stroke="#ffffff" stroke-width="3.8" stroke-opacity="0.88"/>')
            parts.append(f'<path d="{d_path}" fill="none" stroke="#b45309" stroke-width="2.2" stroke-dasharray="9,5"/>')
            cen_u = p_ea.get("center_xy")
            if isinstance(cen_u, (list, tuple)) and len(cen_u) >= 2:
                cx_ea, cy_ea = utm_to_svg_win(float(cen_u[0]), float(cen_u[1]), window)
            else:
                cx_ea = sum(p[0] for p in base_pts) / max(1, len(base_pts))
                cy_ea = sum(p[1] for p in base_pts) / max(1, len(base_pts))
            ea_center_svg = (cx_ea, cy_ea)
            ea_lbl = str(p_ea.get("label") or "EA")
            parts.append(
                f'<text x="{cx_ea:.1f}" y="{cy_ea+5.5:.1f}" font-family="JetBrains Mono, monospace" font-size="16.0" font-weight="900" '
                f'fill="#92400e" stroke="#ffffff" stroke-width="4.6" paint-order="stroke" text-anchor="middle">{_osym.esc(ea_lbl)}</text>'
            )
            hw_ea = max(38.0, len(ea_lbl) * 5.6 + 10.0)
            placer.reserve(cx_ea - hw_ea, cy_ea - 18, cx_ea + hw_ea, cy_ea + 18)

    # 4. Cleaned Blue Main Effort AA corridors
    aa_polys = plate_meta.get("rendered_aa_polylines", [])
    me_vec = (-1.0, 0.0)
    has_blue_aa = False
    for idx_aa, poly in enumerate(aa_polys):
        if len(poly) < 2:
            continue
        has_blue_aa = True
        spts = [utm_to_svg_win(p[0], p[1], window) for p in poly]
        if idx_aa == 0:
            dx_a, dy_a = poly[-1][0] - poly[-2][0], poly[-1][1] - poly[-2][1]
            na = math.hypot(dx_a, dy_a) or 1.0
            me_vec = (dx_a / na, dy_a / na)
        pstr = _pts_svg_attr(spts)
        sw = 3.8 if idx_aa == 0 else 2.2
        op = "0.78" if idx_aa == 0 else "0.48"
        parts.append(f'<polyline points="{pstr}" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="{sw+2.0:.1f}" stroke-opacity="{op}"/>')
        parts.append(
            f'<polyline points="{pstr}" fill="none" stroke="#0284c7" stroke-width="{sw:.1f}" '
            f'{"stroke-dasharray=\"12,5\"" if idx_aa > 0 else ""} stroke-opacity="{op}" marker-end="url(#arr-blu)"/>'
        )
    threat_az_deg = (90.0 - math.degrees(math.atan2(-me_vec[1], -me_vec[0]))) % 360.0

    # 4a. 10m-DEM Terrain-Masked Recon OP Observation Wedges (placed below units/control graphics)
    has_op_fan = False
    if op_markers:
        op_fans_svg, has_op_fan = _render_op_viewshed_fans_svg(op_markers, aa_polys, threat_az_deg, window)
        if op_fans_svg:
            parts.append(op_fans_svg)

    # 4b. Pre-reserve ALL on-map unit diamonds BEFORE Control Lines/Tasks/BPs so labels never cover unit diamonds
    on_map_units: list[tuple[dict[str, Any], float, float]] = []
    off_map_units: list[dict[str, Any]] = []
    unit_table_rows: list[dict[str, Any]] = []
    unit_slot_map: dict[str, str] = {}

    for feat in units_gj:
        p = feat.get("properties") or {}
        uid_s = str(p.get("unit_id", ""))
        slot_s = str(p.get("doctrinal_slot", ""))
        unit_slot_map[uid_s] = slot_s
        ue, un = float(feat["geometry"]["coordinates"][0]), float(feat["geometry"]["coordinates"][1])
        utype, ech, short_lbl, sub = _unit_display_parts(p, orbat_meta)
        mgrs = utm11n_to_mgrs(ue, un)
        unit_table_rows.append({
            "unit_id": uid_s,
            "short_label": short_lbl,
            "role": slot_s,
            "frontage_km": u_frontages_km.get(uid_s, 0.0),
            "equipment": _clean_active_qty(str(p.get("equipment", ""))),
            "bda_pct": float(p.get("bda_pct", 100.0)),
            "hvt_score": float(p.get("hvt_score", 50.0)),
            "status": str(p.get("status", "templated")),
            "mgrs": mgrs,
            "on_map": _in_window(ue, un, window, pad_m=220.0),
        })
        if _in_window(ue, un, window, pad_m=220.0):
            ux, uy = utm_to_svg_win(ue, un, window)
            on_map_units.append((feat, ux, uy))
            placer.reserve(ux - 28.0, uy - 34.0, ux + 28.0, uy + 28.0)
        else:
            off_map_units.append({"props": p, "e": ue, "n": un, "label": short_lbl, "sub": sub, "mgrs": mgrs})

    # 5. Operational Control Lines (PL_FEBA, PL_HANDOVER, OBSTACLE_BELT, SEAM, MISSION_TASK, CATK)
    has_catk = False
    has_cov_catk = False
    has_obst = False
    for fc, feats in lines_by_cls.items():
        if fc == "MISSION_TASK":
            allowed_mt_slots = {"GUARD", "MDF_1ST_ECH", "MBZ_ATR", "FIXING_TK", "ASSAULT_TK"}
            mt_filtered = [
                f for f in feats
                if unit_slot_map.get(str((f.get("properties") or {}).get("unit_id", "")), "") in allowed_mt_slots
            ]
            if ea_target_utm is not None:
                mt_filtered.sort(
                    key=lambda f: math.hypot(
                        float(((f.get("geometry") or {}).get("coordinates") or [[0, 0]])[0][0]) - ea_target_utm[0],
                        float(((f.get("geometry") or {}).get("coordinates") or [[0, 0]])[0][1]) - ea_target_utm[1],
                    )
                )
            feats = mt_filtered[:3]
        for feat in feats:
            coords = (feat.get("geometry") or {}).get("coordinates", [])
            if len(coords) < 2:
                continue
            spts = [utm_to_svg_win(c[0], c[1], window) for c in coords]
            pstr = _pts_svg_attr(spts)
            lbl = str((feat.get("properties") or {}).get("label") or fc)
            if fc == "PL_FEBA":
                parts.append(f'<polyline points="{pstr}" fill="none" stroke="#ffffff" stroke-width="6.4" stroke-dasharray="14,6"/>')
                parts.append(f'<polyline points="{pstr}" fill="none" stroke="#b91c1c" stroke-width="3.2" stroke-dasharray="14,6"/>')
                mid = spts[min(len(spts) - 1, max(0, int(0.8 * (len(spts) - 1))))]
                w_b, h_b = _osym.pill_dims([lbl], font_size=14.2)
                parts.append(
                    placer.place_pill(
                        mid[0], mid[1], w_b, h_b,
                        [(mid[0], mid[1] - 28), (mid[0], mid[1] + 28), (spts[0][0], spts[0][1] - 26)],
                        "#b91c1c", "#991b1b", "rgba(255,255,255,0.94)", [lbl], font_size=14.2,
                    )
                )
            elif fc == "PL_HANDOVER":
                parts.append(f'<polyline points="{pstr}" fill="none" stroke="#ffffff" stroke-width="5.6" stroke-dasharray="12,5,3,5"/>')
                parts.append(f'<polyline points="{pstr}" fill="none" stroke="#0f766e" stroke-width="2.8" stroke-dasharray="12,5,3,5"/>')
                mid = spts[0]
                w_b, h_b = _osym.pill_dims([lbl], font_size=14.2)
                parts.append(
                    placer.place_pill(
                        mid[0], mid[1], w_b, h_b,
                        [(mid[0], mid[1] + 28), (mid[0], mid[1] - 28), (spts[-1][0], spts[-1][1] - 26)],
                        "#0f766e", "#115e59", "rgba(255,255,255,0.94)", [lbl], font_size=14.2,
                    )
                )
            elif fc == "OBSTACLE_BELT":
                has_obst = True
                parts.append(f'<polyline points="{pstr}" fill="none" stroke="#ffffff" stroke-width="5.6" stroke-linecap="round"/>')
                parts.append(f'<polyline points="{pstr}" fill="none" stroke="#15803d" stroke-width="3.2" stroke-dasharray="8,4"/>')
            elif fc == "SEAM":
                parts.append(f'<polyline points="{pstr}" fill="none" stroke="#334155" stroke-width="1.8" stroke-dasharray="6,4,1.5,4"/>')
            elif fc == "SCREEN_LINE":
                if any(_in_window(float(c[0]), float(c[1]), window, pad_m=600.0) for c in coords):
                    parts.append(
                        _enforce_min_svg_font(
                            _osym.draw_control_line(
                                {"kind": "SCREEN", "pts": _to_osym_pts(coords, window), "label": "SCREEN"},
                                _WIN_1TO50_PROXY,
                                placer,
                            ),
                            13.8,
                        )
                    )
            elif fc == "RETROGRADE_BOUND":
                if any(_in_window(float(c[0]), float(c[1]), window, pad_m=500.0) for c in coords):
                    props_rb = feat.get("properties") or {}
                    ow = props_rb.get("overwatch_from")
                    rb_dict: dict[str, Any] = {
                        "kind": "RETROGRADE_BOUND",
                        "pts": _to_osym_pts(coords, window),
                        "label": "",
                    }
                    if isinstance(ow, (list, tuple)) and len(ow) >= 2:
                        rb_dict["overwatch_from"] = _to_osym_pts([ow], window)[0]
                    parts.append(_enforce_min_svg_font(_osym.draw_bounding_move(rb_dict, _WIN_1TO50_PROXY, placer), 13.8))
            elif fc == "MISSION_TASK":
                props_mt = feat.get("properties") or {}
                tkind = str(props_mt.get("task_kind") or "BLOCK").upper()
                if any(_in_window(float(c[0]), float(c[1]), window, pad_m=500.0) for c in coords):
                    parts.append(
                        _enforce_min_svg_font(
                            _osym.draw_mission_task(
                                {"kind": tkind, "pts": _to_osym_pts(coords, window), "label": tkind},
                                _WIN_1TO50_PROXY,
                                placer,
                            ),
                            13.8,
                        )
                    )
            elif fc == "COUNTERATTACK_AXIS":
                has_catk = True
                props_catk = feat.get("properties") or {}
                cov_pts = props_catk.get("ab2_covered_waypoints_xy")
                if isinstance(cov_pts, list) and len(cov_pts) >= 2:
                    scov = [utm_to_svg_win(c[0], c[1], window) for c in cov_pts]
                    if ea_center_svg is not None and len(scov) >= 2:
                        end_d_ea = math.hypot(scov[-1][0] - ea_center_svg[0], scov[-1][1] - ea_center_svg[1])
                        seg_dx = scov[-1][0] - scov[-2][0]
                        seg_dy = scov[-1][1] - scov[-2][1]
                        seg_len = math.hypot(seg_dx, seg_dy)
                        if end_d_ea <= 35.0 and seg_len >= 40.0:
                            trim = 24.0 / seg_len
                            scov[-1] = (scov[-1][0] - trim * seg_dx, scov[-1][1] - trim * seg_dy)
                    pstr_cov = _pts_svg_attr(scov)
                    parts.append(f'<polyline points="{pstr_cov}" fill="none" stroke="#ffffff" stroke-width="5.8" stroke-dasharray="10,4"/>')
                    parts.append(f'<polyline points="{pstr_cov}" fill="none" stroke="#7c3aed" stroke-width="3.0" stroke-dasharray="10,4" marker-end="url(#arr-pur)"/>')
                    has_cov_catk = True
                    lane_xy = props_catk.get("obstacle_lane_xy")
                    if isinstance(lane_xy, (list, tuple)) and len(lane_xy) >= 2:
                        gx_l, gy_l = utm_to_svg_win(float(lane_xy[0]), float(lane_xy[1]), window)
                        parts.append(
                            f'<g transform="translate({gx_l:.1f},{gy_l:.1f})">'
                            '<rect x="-11" y="-9" width="22" height="18" rx="2" fill="rgba(255,255,255,0.92)" stroke="#15803d" stroke-width="1.6"/>'
                            '<line x1="-8" y1="-6" x2="-8" y2="6" stroke="#15803d" stroke-width="2.0"/>'
                            '<line x1="8" y1="-6" x2="8" y2="6" stroke="#15803d" stroke-width="2.0"/>'
                            '</g>'
                        )
                        parts.append(
                            placer.place_halo(
                                gx_l, gy_l,
                                [(gx_l, gy_l + 24.0), (gx_l, gy_l - 22.0), (gx_l + 32.0, gy_l), (gx_l - 32.0, gy_l)],
                                ["GAP"], fill="#15803d", font_size=13.2, use_leader=True, leader_col="#15803d",
                            )
                        )
                    exp_frac = props_catk.get("ab2_covered_exposed_frac")
                    fast_frac = props_catk.get("ab2_fast_exposed_frac")
                    if exp_frac is not None:
                        mid_c = scov[len(scov) // 2]
                        if 60.0 <= mid_c[0] <= 1740.0 and 60.0 <= mid_c[1] <= 1140.0:
                            cov_pct = round(100.0 * float(exp_frac))
                            if fast_frac is not None and abs(float(fast_frac) - float(exp_frac)) >= 0.03:
                                cov_lbl = f"CATK COV {cov_pct}% vs {round(100.0 * float(fast_frac))}% exp"
                            else:
                                cov_lbl = f"CATK COV {cov_pct}% exp"
                            w_c, h_c = _osym.pill_dims([cov_lbl], font_size=13.2)
                            parts.append(
                                placer.place_pill(
                                    mid_c[0], mid_c[1], w_c, h_c,
                                    [(mid_c[0], mid_c[1] - 26), (mid_c[0], mid_c[1] + 26), (mid_c[0] + 74, mid_c[1] - 18), (mid_c[0] - 74, mid_c[1] + 18)],
                                    "#7c3aed", "#5b21b6", "rgba(255,255,255,0.94)", [cov_lbl], font_size=13.2,
                                )
                            )
                else:
                    parts.append(f'<polyline points="{pstr}" fill="none" stroke="#ffffff" stroke-width="5.0" stroke-dasharray="10,4"/>')
                    parts.append(f'<polyline points="{pstr}" fill="none" stroke="#7c3aed" stroke-width="2.8" stroke-dasharray="10,4" marker-end="url(#arr-pur)"/>')

    # 5b. Doctrinal Countermobility Layer (AT Ditches, Emplaced Minefields, (P) UMZ, Lanes, TURN Effect)
    if minefields or at_ditches or obs_lanes or obs_effects:
        has_obst = True
        parts.append('<g id="minefields-layer">')
        for feat in at_ditches:
            coords = (feat.get("geometry") or {}).get("coordinates", [])
            parts.append(_render_at_ditch_svg(coords, window))
        for feat in minefields:
            parts.append(_render_minefield_svg(feat, window, placer))
        for feat in obs_lanes:
            parts.append(_render_obstacle_lane_svg(feat, window, placer))
        for feat in obs_effects:
            coords = (feat.get("geometry") or {}).get("coordinates", [])
            parts.append(_render_obstacle_turn_svg(coords, window, placer))
        parts.append("</g>")

    # 6b. True BN Frontage Envelopes, Terrain-Fitted Sub-Unit Co/Bty BPs, and Individual Vehicles
    has_real_subunits = len(subunit_bps) > 0
    has_vehicles = len(indiv_vehicles) > 0
    has_bp = has_real_subunits

    if bn_footprints:
        parts.append('<g id="bn-footprints-layer">')
        for feat in bn_footprints:
            p = feat.get("properties") or {}
            ring = (feat.get("geometry") or {}).get("coordinates", [[]])[0]
            if len(ring) >= 4:
                pts = [utm_to_svg_win(c[0], c[1], window) for c in ring[:-1]]
                slot_f = str(p.get("doctrinal_slot", ""))
                col_f = "#7c3aed" if slot_f in ("CAR", "MBZ_ATR", "ATR_OVERWATCH", "EXPLOIT_TK") else "#991b1b"
                d_env = _osym.smooth_closed_path([(pt[0], pt[1]) for pt in pts])
                if has_real_subunits:
                    parts.append(
                        f'<path d="{d_env}" fill="none" stroke="{col_f}" '
                        f'stroke-width="1.0" stroke-dasharray="4,5" stroke-opacity="0.24"/>'
                    )
                else:
                    parts.append(
                        f'<path d="{d_env}" fill="rgba(220,38,38,0.025)" stroke="{col_f}" '
                        f'stroke-width="1.6" stroke-dasharray="10,6" stroke-opacity="0.55"/>'
                    )
        parts.append("</g>")

    op_marker_pts_utm = [
        (float(c[0]), float(c[1]))
        for f_op in op_markers
        for c in [(f_op.get("geometry") or {}).get("coordinates", [])]
        if len(c) >= 2
    ]

    deferred_sub_labels: list[tuple[float, float, float, float, float, float, str, str]] = []
    has_micro_iv_cue = False
    has_jav_crest_cue = False
    if subunit_bps:
        sub_counts: dict[str, int] = {}
        for feat in subunit_bps:
            puid = str((feat.get("properties") or {}).get("parent_unit_id", ""))
            sub_counts[puid] = sub_counts.get(puid, 0) + 1

        parts.append('<g id="subunit-bps-layer">')
        for feat in subunit_bps:
            p = feat.get("properties") or {}
            ring = (feat.get("geometry") or {}).get("coordinates", [[]])[0]
            if len(ring) >= 4:
                pts = [utm_to_svg_win(c[0], c[1], window) for c in ring[:-1]]
                slot_s = str(p.get("doctrinal_slot", ""))
                br_s = str(p.get("branch_type", ""))
                col_s = "#7c3aed" if slot_s in ("CAR", "MBZ_ATR", "ATR_OVERWATCH", "EXPLOIT_TK") else "#dc2626"
                d_sub = _osym.smooth_closed_path([(pt[0], pt[1]) for pt in pts])
                cx_s = sum(pt[0] for pt in pts) / len(pts)
                cy_s = sum(pt[1] for pt in pts) / len(pts)

                # CMx2 v4.0 6-band Micro-IV cues: tight 15-40m turret-down hide pockets, True Hull-Down lip, Javelin crests
                iv_t = int(p.get("iv_tier", 0) or 0)
                hd_cls = str(p.get("hull_down_class") or "")
                hide_dist_m = float(p.get("hide_dist_m") or 0.0)
                slope_p90_bp = float(p.get("slope_p90_deg") or 0.0)
                conceal_bp = float(p.get("concealment_score") or 0.0)
                is_jav_crest = bool(p.get("javelin_crest", False)) or (hd_cls == "DISMOUNT_JAVELIN_CREST")
                is_tight_hide = (10.0 <= hide_dist_m <= 45.0) or (hd_cls == "TURRET_DOWN_HIDE_15_40M")
                is_deep_hide = (hide_dist_m > 45.0) or (hd_cls == "TURRET_DOWN_HIDE_60_120M")
                is_true_hd = hd_cls == "TRUE_HULL_DOWN"
                is_complex_terrain_bp = (slope_p90_bp >= 11.5) or (slot_s == "MDF_DEPTH" and conceal_bp >= 0.65)
                is_df_bp = br_s not in ("ARTILLERY", "MRL", "MORTAR", "EW", "EW_IW", "HQ_CMD", "ADA")

                if is_df_bp and (is_tight_hide or is_deep_hide or iv_t >= 2):
                    fb_rad = math.radians(90.0 - float(p.get("fallback_az_deg", 0.0) or 0.0))
                    if is_tight_hide:
                        has_micro_iv_cue = True
                        sh_d = 5.4
                        sh_fill = "rgba(15,23,42,0.22)"
                        sh_stroke = "rgba(15,23,42,0.56)"
                        sh_sw = "1.05"
                    else:
                        sh_d = 7.6 if (is_deep_hide or iv_t >= 3) else 5.2
                        sh_fill = "rgba(15,23,42,0.13)"
                        sh_stroke = "rgba(15,23,42,0.32)"
                        sh_sw = "0.9"
                    sh_dx = math.cos(fb_rad) * sh_d
                    sh_dy = -math.sin(fb_rad) * sh_d
                    sh_pts = [(pt[0] + sh_dx, pt[1] + sh_dy) for pt in pts]
                    d_sh = _osym.smooth_closed_path(sh_pts)
                    parts.append(
                        f'<path d="{d_sh}" fill="{sh_fill}" '
                        f'stroke="{sh_stroke}" stroke-width="{sh_sw}" stroke-dasharray="3,2"/>'
                    )

                if is_df_bp and is_jav_crest:
                    has_jav_crest_cue = True
                    exp_pts = []
                    for pt in pts:
                        vx, vy = pt[0] - cx_s, pt[1] - cy_s
                        vn = math.hypot(vx, vy) or 1.0
                        exp_pts.append((pt[0] + (vx / vn) * 2.8, pt[1] + (vy / vn) * 2.8))
                    d_jav = _osym.smooth_closed_path(exp_pts)
                    parts.append(
                        f'<path d="{d_jav}" fill="none" stroke="#0f766e" '
                        f'stroke-width="1.35" stroke-dasharray="4,2.5" stroke-opacity="0.86"/>'
                    )

                if is_df_bp and is_true_hd:
                    has_micro_iv_cue = True
                    parts.append(
                        f'<path d="{d_sub}" fill="url(#bp-hatch)" fill-opacity="0.62" '
                        f'stroke="#7f1d1d" stroke-width="2.15" stroke-opacity="0.92"/>'
                    )
                    # Subtle pure-path firing-lip crest chevron facing opposite fallback azimuth (zero <text>)
                    fire_rad = math.radians(90.0 - ((float(p.get("fallback_az_deg", 0.0) or 0.0) + 180.0) % 360.0))
                    fx_u, fy_u = math.cos(fire_rad), -math.sin(fire_rad)
                    rx_p = max(math.hypot(pt[0] - cx_s, pt[1] - cy_s) for pt in pts) * 0.72
                    lip_x, lip_y = cx_s + fx_u * rx_p, cy_s + fy_u * rx_p
                    px_u, py_u = -fy_u, fx_u
                    c_pts = (
                        f"{lip_x - fx_u * 3.0 - px_u * 4.2:.1f},{lip_y - fy_u * 3.0 - py_u * 4.2:.1f} "
                        f"{lip_x + fx_u * 2.2:.1f},{lip_y + fy_u * 2.2:.1f} "
                        f"{lip_x - fx_u * 3.0 + px_u * 4.2:.1f},{lip_y - fy_u * 3.0 + py_u * 4.2:.1f}"
                    )
                    parts.append(
                        f'<polyline points="{c_pts}" fill="none" stroke="#ffffff" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>'
                        f'<polyline points="{c_pts}" fill="none" stroke="#7f1d1d" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"/>'
                    )
                elif is_df_bp and (is_tight_hide or is_deep_hide or iv_t >= 2 or is_complex_terrain_bp):
                    # ODIN VOA 71-CO-8507 Complex Battle Position (CBP): 360° off-axis spiked perimeter + subtle masked EXFL spur (zero text clutter)
                    has_micro_iv_cue = True
                    cbp_col = "#c2410c" if col_s == "#dc2626" else col_s
                    parts.append(
                        f'<path d="{d_sub}" fill="url(#bp-hatch)" fill-opacity="0.58" '
                        f'stroke="{cbp_col}" stroke-width="1.85" stroke-opacity="0.90"/>'
                    )
                    # Outward fortification spikes on perimeter vertices (every 2nd vertex)
                    n_p = len(pts)
                    step_v = max(1, n_p // 6)
                    for k_v in range(0, n_p, step_v):
                        vx, vy = pts[k_v][0] - cx_s, pts[k_v][1] - cy_s
                        vn = math.hypot(vx, vy) or 1.0
                        ux_v, uy_v = vx / vn, vy / vn
                        tx_v, ty_v = -uy_v, ux_v
                        bx, by = pts[k_v][0], pts[k_v][1]
                        sp_pts = (
                            f"{bx + tx_v * 2.2:.1f},{by + ty_v * 2.2:.1f} "
                            f"{bx + ux_v * 4.8:.1f},{by + uy_v * 4.8:.1f} "
                            f"{bx - tx_v * 2.2:.1f},{by - ty_v * 2.2:.1f}"
                        )
                        parts.append(f'<polygon points="{sp_pts}" fill="{cbp_col}" stroke="#ffffff" stroke-width="0.7"/>')
                    # Subtle rear EXFL spur along fallback azimuth
                    fb_rad_e = math.radians(90.0 - float(p.get("fallback_az_deg", 0.0) or 0.0))
                    rx_e = max(math.hypot(pt[0] - cx_s, pt[1] - cy_s) for pt in pts)
                    ex0, ey0 = cx_s + math.cos(fb_rad_e) * rx_e, cy_s - math.sin(fb_rad_e) * rx_e
                    ex1, ey1 = ex0 + math.cos(fb_rad_e) * 12.0, ey0 - math.sin(fb_rad_e) * 12.0
                    parts.append(
                        f'<line x1="{ex0:.1f}" y1="{ey0:.1f}" x2="{ex1:.1f}" y2="{ey1:.1f}" '
                        f'stroke="{cbp_col}" stroke-width="1.25" stroke-dasharray="3,2" stroke-opacity="0.80"/>'
                    )
                else:
                    parts.append(
                        f'<path d="{d_sub}" fill="url(#bp-hatch)" fill-opacity="0.55" '
                        f'stroke="{col_s}" stroke-width="1.7" stroke-opacity="0.82"/>'
                    )
                puid = str(p.get("parent_unit_id", ""))
                slbl = _compact_sub_label(str(p.get("short_label", "")))
                pts_u = [(float(c[0]), float(c[1])) for c in ring[:-1]]
                sub_cu = (sum(c[0] for c in pts_u) / len(pts_u), sum(c[1] for c in pts_u) / len(pts_u))
                near_op = (
                    str(p.get("branch_type", "")) == "RECON"
                    and any(math.hypot(sub_cu[0] - ox, sub_cu[1] - oy) < 420.0 for ox, oy in op_marker_pts_utm)
                )
                if (
                    sub_counts.get(puid, 0) >= 2
                    and slbl
                    and str(p.get("echelon", "")) in ("CO", "PLT")
                    and not near_op
                    and _in_window(sub_cu[0], sub_cu[1], window, pad_m=200.0)
                ):
                    min_x = min(pt[0] for pt in pts)
                    max_x = max(pt[0] for pt in pts)
                    min_y = min(pt[1] for pt in pts)
                    max_y = max(pt[1] for pt in pts)
                    deferred_sub_labels.append((cx_s, cy_s, min_x, max_x, min_y, max_y, slbl, col_s))
        parts.append("</g>")

    if indiv_vehicles:
        parts.append('<g id="individual-vehicles-layer">')
        for feat in indiv_vehicles:
            p = feat.get("properties") or {}
            ve, vn = float(feat["geometry"]["coordinates"][0]), float(feat["geometry"]["coordinates"][1])
            if not _in_window(ve, vn, window, pad_m=60.0):
                continue
            vx, vy = utm_to_svg_win(ve, vn, window)
            vcls = str(p.get("veh_class", "APC_IFV"))
            az = float(p.get("az_deg", 270.0))
            pslot = unit_slot_map.get(str(p.get("parent_unit_id", "")), "")
            vcol = "#7c3aed" if pslot in ("CAR", "MBZ_ATR", "ATR_OVERWATCH", "EXPLOIT_TK") else "#b91c1c"
            parts.append(_render_vehicle_glyph_svg(vx, vy, vcls, az, col=vcol, scale=1.0))
        parts.append("</g>")

    # Prepared (P) Subsequent Battle Positions (behind occupied forward BPs)
    if subsequent_bps:
        parts.append('<g id="subsequent-bps-layer">')
        for feat in subsequent_bps:
            p_sb = feat.get("properties") or {}
            ring = (feat.get("geometry") or {}).get("coordinates", [[]])[0]
            if len(ring) >= 4 and any(_in_window(float(c[0]), float(c[1]), window, pad_m=400.0) for c in ring):
                has_bp = True
                parts.append(
                    _enforce_min_svg_font(
                        _osym.draw_battle_position(
                            {
                                "pts": _to_osym_pts(ring[:-1], window),
                                "status": "prepared",
                                "orientation_deg": float(p_sb.get("orientation_deg", threat_az_deg)),
                                "label": str(p_sb.get("label") or "(P) BP"),
                            },
                            _WIN_1TO50_PROXY,
                            placer,
                        ),
                        13.8,
                    )
                )
        parts.append("</g>")

    # 7. FM 1-02.2 Battle Positions (fallback if GeoJSON lacks real SUBUNIT_BP) + Parent MIL-STD-2525D Diamonds
    if not has_real_subunits:
        for feat, ux, uy in on_map_units:
            p = feat.get("properties") or {}
            slot = str(p.get("doctrinal_slot", ""))
            bda = float(p.get("bda_pct", 100.0))
            if slot in ("MDF_1ST_ECH", "MDF_DEPTH", "GUARD", "MBZ_ATR") and bda > 15.0:
                has_bp = True
                ring_svg = [(ux + 54.0 * math.cos(math.radians(k * 30.0)), uy + 44.0 * math.sin(math.radians(k * 30.0))) for k in range(12)]
                _, _, ks = _osym._bp_kidney_polygon(ring_svg, threat_az_deg)
                d_bp = _osym.smooth_closed_path([(pt[0], pt[1]) for pt in ks])
                is_occ = str(p.get("status", "")).lower() == "confirmed" or slot in ("MDF_1ST_ECH", "GUARD")
                dash_bp = "" if is_occ else ' stroke-dasharray="9,5"'
                parts.append(f'<path d="{d_bp}" fill="url(#bp-hatch)" stroke="#0f172a" stroke-width="3.6"{dash_bp} stroke-opacity="0.72"/>')
                parts.append(f'<path d="{d_bp}" fill="none" stroke="#dc2626" stroke-width="2.1"{dash_bp}/>')
            elif slot in ("FIXING_FORCE", "FIXING_TK", "ASSAULT_TK", "EXPLOIT_TK", "CAR") and bda > 15.0:
                has_bp = True
                parts.append(f'<circle cx="{ux:.1f}" cy="{uy:.1f}" r="36.0" fill="rgba(220,38,38,0.06)" stroke="#dc2626" stroke-width="2.0" stroke-dasharray="8,4"/>')

    # Render unit glyphs sorted lower priority first, then callouts HVT-first radially outward
    for feat, ux, uy in on_map_units:
        p = feat.get("properties") or {}
        utype, ech, _, _ = _unit_display_parts(p, orbat_meta)
        status = str(p.get("status", "templated"))
        fill_u = "#fef08a" if status == "confirmed" else "#fee2e2"
        stroke_u = "#ca8a04" if status == "confirmed" else "#dc2626"
        parts.append(_enforce_min_svg_font(_osym.mil2525_symbol_svg(ux, uy, utype, echelon=ech, size=sym_size, status=status, fill=fill_u, stroke=stroke_u), 12.8))

    for feat, ux, uy in sorted(on_map_units, key=lambda item: -float((item[0].get("properties") or {}).get("hvt_score", 0.0))):
        p = feat.get("properties") or {}
        _, _, short_lbl, sub = _unit_display_parts(p, orbat_meta)
        status = str(p.get("status", "templated"))
        is_conf = status == "confirmed"
        conf_tag = f"{short_lbl} [CONF]" if is_conf else short_lbl
        lines = [conf_tag, sub]
        bw = max(122.0, max(len(conf_tag) * 8.5, len(sub) * 7.4) + 22.0)
        cands = [
            (ux, uy + 56), (ux, uy - 58),
            (ux + bw * 0.5 + 42, uy), (ux - bw * 0.5 - 42, uy),
            (ux + bw * 0.5 + 32, uy + 48), (ux - bw * 0.5 - 32, uy + 48),
            (ux + bw * 0.5 + 32, uy - 50), (ux - bw * 0.5 - 50 + 18, uy - 50),
            (ux, uy + 92), (ux, uy - 92),
        ]
        accent_col = _functional_slot_accent(str(p.get("doctrinal_slot", "")))
        parts.append(
            _place_clean_unit_pill(
                placer, ux, uy, lines, accent_col, is_conf, cands,
            )
        )

    # 8. Off-Map Deep Reconnaissance & Central-Hinge Edge Arrows (for 1:50,000 plates)
    north_off = [u for u in off_map_units if float(u["n"]) > float(window["ymax"])]
    other_off = [u for u in off_map_units if float(u["n"]) <= float(window["ymax"])]
    for omu in other_off:
        parts.append(_draw_off_map_pill(omu["e"], omu["n"], omu["label"], omu["sub"], window, placer))
    if len(north_off) >= 3:
        maneuver_n = [
            u for u in north_off
            if any(k in str(u["label"]).upper() for k in ("APC", "TANK", "MTZD", "MRC", "TK"))
        ]
        support_n = [u for u in north_off if u not in maneuver_n]
        for grp, grp_title, grp_sub in (
            (
                maneuver_n,
                "CENTRAL HINGE MAIN BODY",
                "212th/213th APC + 214th Tk (K1)",
            ),
            (
                support_n,
                "BTG SUPPORT ZONE (0% LOS)",
                "21st FA + AD + EW + TOC (Siberia)",
            ),
        ):
            if not grp:
                continue
            avg_e = sum(float(u["e"]) for u in grp) / len(grp)
            avg_n = sum(float(u["n"]) for u in grp) / len(grp)
            parts.append(_draw_off_map_pill(avg_e, avg_n, grp_title, grp_sub, window, placer))
    else:
        for omu in north_off:
            parts.append(_draw_off_map_pill(omu["e"], omu["n"], omu["label"], omu["sub"], window, placer))

    # 8b. Recon Observation Posts (FM 1-02.2 Hostile OP Triangles: OP 1, OP 2) & TRPs (TRP 101..103)
    has_op_trp = False
    op_parts: list[str] = ['<g id="op-markers-layer">']
    for feat in op_markers:
        p_op = feat.get("properties") or {}
        coords = (feat.get("geometry") or {}).get("coordinates", [])
        if len(coords) >= 2 and _in_window(float(coords[0]), float(coords[1]), window, pad_m=150.0):
            has_op_trp = True
            px, py = utm_to_svg_win(float(coords[0]), float(coords[1]), window)
            tri_pts = f"{px:.1f},{py - 13.0:.1f} {px + 12.0:.1f},{py + 9.0:.1f} {px - 12.0:.1f},{py + 9.0:.1f}"
            op_parts.append(f'<polygon points="{tri_pts}" fill="#ffffff" stroke="#ffffff" stroke-width="4.2" stroke-linejoin="round"/>')
            op_parts.append(f'<polygon points="{tri_pts}" fill="#ffffff" stroke="#b91c1c" stroke-width="2.4" stroke-linejoin="round"/>')
            op_parts.append(f'<circle cx="{px:.1f}" cy="{py + 2.0:.1f}" r="2.4" fill="#991b1b"/>')
            placer.reserve(px - 14.0, py - 15.0, px + 14.0, py + 11.0)
            op_lbl = str(p_op.get("label") or "OP")
            op_parts.append(
                placer.place_halo(
                    px, py,
                    [(px, py + 24.0), (px, py - 24.0), (px + 38.0, py + 4.0), (px - 38.0, py + 4.0)],
                    [op_lbl],
                    fill="#991b1b",
                    font_size=13.8,
                    use_leader=True,
                    leader_col="#991b1b",
                )
            )
    # 8b-2. CALL_01 / 4m-LiDAR-Verified Southern Corridor Stay-Behind Credo-M1 Crag OPs & Flanking CRPs
    # Automatically rendered inside Southern/Whale 1:50k windows (M3 Whale Guard P27 & S1 ECOA 2 P29)
    southern_call_ops: list[tuple[float, float, str, str, float, bool]] = [
        (540440.0, 3896960.0, "SB OP Langford Rim (755m)", "28° Credo-M1 · 5/5 LOS", 215.0, True),
        (550920.0, 3894440.0, "SB OP Alvord S (579m)", "17° Credo-M1 · NAI 407", 210.0, True),
        (548360.0, 3896480.0, "CRP Whale S (NAI 408)", "BRM-3K · 11km GSR", 230.0, False),
    ]
    for ox_u, oy_u, o_lbl, o_sub, o_az, is_crag in southern_call_ops:
        if not _in_window(ox_u, oy_u, window, pad_m=-300.0):
            continue
        # On M3 (P27) skip Whale S CRP if inside 1.8km of 211th main BPs to keep EA Whale crystal clear
        if not is_crag and abs(window["xmin"] - 536000.0) < 1200.0:
            continue
        has_op_trp = True
        px, py = utm_to_svg_win(ox_u, oy_u, window)
        # Subtle purple GSR / thermal observation fan arc (1.6 km visual wedge @ 1:50k)
        rad_px = 135.0 if is_crag else 115.0
        a1 = math.radians(o_az - 38.0 - 90.0)
        a2 = math.radians(o_az + 38.0 - 90.0)
        x1, y1 = px + rad_px * math.cos(a1), py + rad_px * math.sin(a1)
        x2, y2 = px + rad_px * math.cos(a2), py + rad_px * math.sin(a2)
        fan_col = "#7e22ce" if is_crag else "#991b1b"
        fan_fill = "rgba(126,34,206,0.10)" if is_crag else "rgba(185,28,28,0.08)"
        op_parts.append(
            f'<path d="M {px:.1f},{py:.1f} L {x1:.1f},{y1:.1f} A {rad_px:.1f},{rad_px:.1f} 0 0,1 {x2:.1f},{y2:.1f} Z" '
            f'fill="{fan_fill}" stroke="{fan_col}" stroke-width="1.35" stroke-dasharray="5.0,3.5" stroke-opacity="0.78"/>'
        )
        tri_pts = f"{px:.1f},{py - 13.5:.1f} {px + 12.5:.1f},{py + 9.5:.1f} {px - 12.5:.1f},{py + 9.5:.1f}"
        op_parts.append(f'<polygon points="{tri_pts}" fill="#ffffff" stroke="#ffffff" stroke-width="4.4" stroke-linejoin="round"/>')
        op_parts.append(f'<polygon points="{tri_pts}" fill="#faf5ff" stroke="{fan_col}" stroke-width="2.5" stroke-linejoin="round"/>')
        op_parts.append(f'<circle cx="{px:.1f}" cy="{py + 2.0:.1f}" r="2.5" fill="{fan_col}"/>')
        placer.reserve(px - 15.0, py - 15.5, px + 15.0, py + 11.5)
        op_parts.append(
            placer.place_halo(
                px, py,
                [(px, py - 28.0), (px, py + 28.0), (px + 72.0, py - 14.0), (px - 72.0, py - 14.0), (px + 72.0, py + 18.0)],
                [o_lbl, o_sub],
                fill=fan_col,
                font_size=13.4,
                use_leader=True,
                leader_col=fan_col,
            )
        )
    op_parts.append("</g>")
    parts.extend(op_parts)
    has_blind_trp = False
    for feat in trp_markers:
        p_tr = feat.get("properties") or {}
        coords = (feat.get("geometry") or {}).get("coordinates", [])
        if len(coords) >= 2 and _in_window(float(coords[0]), float(coords[1]), window, pad_m=150.0):
            has_op_trp = True
            trp_lbl = str(p_tr.get("label") or "TRP")
            is_blind = bool(p_tr.get("zero_los_blind_pocket", False))
            trp_r_m = int(round(float(p_tr.get("trp_radius_m") or 50.0)))
            tx_s, ty_s = utm_to_svg_win(float(coords[0]), float(coords[1]), window)
            if is_blind:
                has_blind_trp = True
                parts.append(
                    f'<circle cx="{tx_s:.1f}" cy="{ty_s:.1f}" r="16.5" fill="rgba(180,83,9,0.14)" '
                    f'stroke="#ffffff" stroke-width="3.2" stroke-opacity="0.82"/>'
                    f'<circle cx="{tx_s:.1f}" cy="{ty_s:.1f}" r="16.5" fill="none" '
                    f'stroke="#92400e" stroke-width="1.65" stroke-dasharray="4.0,2.4"/>'
                    f'<circle cx="{tx_s:.1f}" cy="{ty_s:.1f}" r="9.5" fill="rgba(255,255,255,0.92)" stroke="#0f172a" stroke-width="1.8"/>'
                    f'<line x1="{tx_s - 13.0:.1f}" y1="{ty_s:.1f}" x2="{tx_s + 13.0:.1f}" y2="{ty_s:.1f}" stroke="#dc2626" stroke-width="2.0"/>'
                    f'<line x1="{tx_s:.1f}" y1="{ty_s - 13.0:.1f}" x2="{tx_s:.1f}" y2="{ty_s + 13.0:.1f}" stroke="#dc2626" stroke-width="2.0"/>'
                )
                placer.reserve(tx_s - 17.5, ty_s - 17.5, tx_s + 17.5, ty_s + 17.5)
                parts.append(
                    placer.place_halo(
                        tx_s, ty_s,
                        [(tx_s, ty_s + 26.0), (tx_s, ty_s - 25.0), (tx_s + 54.0, ty_s + 4.0), (tx_s - 54.0, ty_s + 4.0)],
                        [f"{trp_lbl} ({trp_r_m}m)"],
                        fill="#991b1b",
                        font_size=13.4,
                        use_leader=True,
                        leader_col="#92400e",
                    )
                )
            else:
                parts.append(
                    _enforce_min_svg_font(
                        _osym.draw_point_marker(
                            {"kind": "TRP", "pos": _to_osym_pts([coords], window)[0], "label": trp_lbl},
                            _WIN_1TO50_PROXY,
                            placer,
                        ),
                        13.5,
                    )
                )

    # 8c. Deferred Company/Battery BP labels at 12.8 SVG px (7.26pt printed) with collision-free callout arrows
    for cx_s, cy_s, min_x, max_x, min_y, max_y, slbl, col_s in deferred_sub_labels:
        tw = max(44.0, len(slbl) * 7.9 + 6.0)
        th = 17.0
        cands_sub = [
            (cx_s, min_y - 10.0),
            (cx_s, max_y + 12.0),
            (min_x - tw * 0.5 - 8.0, cy_s),
            (max_x + tw * 0.5 + 8.0, cy_s),
            (cx_s, cy_s),
        ]
        chosen_sub = None
        for tx_c, ty_c in cands_sub:
            if not (28.0 + tw * 0.5 <= tx_c <= 1772.0 - tw * 0.5 and 28.0 + th * 0.5 <= ty_c <= 1168.0 - th * 0.5):
                continue
            mbox = (tx_c - tw * 0.5, ty_c - th * 0.5, tx_c + tw * 0.5, ty_c + th * 0.5)
            if not placer.overlaps(mbox, pad=3.5):
                chosen_sub = (tx_c, ty_c, mbox)
                break
        if chosen_sub is None:
            for rad in (46.0, 76.0, 110.0, 148.0, 190.0, 236.0):
                hits = []
                for k in range(16):
                    ang = math.radians(k * 22.5)
                    tx_c = cx_s + rad * math.cos(ang)
                    ty_c = cy_s + rad * math.sin(ang)
                    if not (28.0 + tw * 0.5 <= tx_c <= 1772.0 - tw * 0.5 and 28.0 + th * 0.5 <= ty_c <= 1168.0 - th * 0.5):
                        continue
                    mbox = (tx_c - tw * 0.5, ty_c - th * 0.5, tx_c + tw * 0.5, ty_c + th * 0.5)
                    if not placer.overlaps(mbox, pad=3.5):
                        hits.append((math.hypot(tx_c - cx_s, ty_c - cy_s), tx_c, ty_c, mbox))
                if hits:
                    hits.sort(key=lambda t: t[0])
                    _, tx_c, ty_c, mbox = hits[0]
                    chosen_sub = (tx_c, ty_c, mbox)
                    break
        if chosen_sub is None:
            best_sc = float("inf")
            for rad in (24.0, 56.0, 96.0, 140.0):
                for k in range(12):
                    ang = math.radians(k * 30.0)
                    tx_c, ty_c, mbox = placer._clamp_box(cx_s + rad * math.cos(ang), cy_s + rad * math.sin(ang), tw, th)
                    sc = placer._overlap_area(mbox) * 100.0 + math.hypot(tx_c - cx_s, ty_c - cy_s)
                    if sc < best_sc:
                        best_sc = sc
                        chosen_sub = (tx_c, ty_c, mbox)
        tx_c, ty_c, mbox = chosen_sub
        placer.reserve(*mbox)
        outside_bp = not (min_x - 4.0 <= tx_c <= max_x + 4.0 and min_y - 4.0 <= ty_c <= max_y + 4.0)
        if outside_bp and math.hypot(tx_c - cx_s, ty_c - cy_s) > 22.0:
            arr_svg = _draw_callout_arrow(cx_s, cy_s, mbox, stroke_col=col_s, standoff=10.0, sw=1.25)
            if arr_svg:
                placer.deferred_leaders.append(arr_svg)
        placer.deferred_pills.append(
            f'<text x="{tx_c:.1f}" y="{ty_c + 4.4:.1f}" font-family="JetBrains Mono, Menlo, monospace" '
            f'font-size="12.8" font-weight="800" fill="{col_s}" stroke="#ffffff" stroke-width="4.2" '
            f'paint-order="stroke" text-anchor="middle">{_osym.esc(slbl)}</text>'
        )

    # 8d. Airborne OPFOR Orlan-10 sUAS Patrol Orbit (signals ground dead space is exposed until EW/UAS suppressed)
    suas_svg, has_suas_orbit = _render_suas_orbit_svg(units_gj, ea_target_utm, me_vec, window, placer)
    if suas_svg:
        parts.append(suas_svg)

    # 9. Quadrant NAI code tags AFTER unit/callout placement so ZERO tags overlap units
    parts.extend(_place_quadrant_nai_labels(nai_label_spots, placer))

    parts.append("</g>")
    parts.append('<g id="hud-pills-top-layer">')
    parts.append(placer.flush_pills())
    parts.append("</g>")

    # Build exact collar symbology legend matching rendered content
    leg_specs: list[tuple[str, str, str]] = [
        ("hostile", "OPFOR Unit (Confirmed/Templ)", '<polygon points="10,3 17,9 10,15 3,9" fill="#fee2e2" stroke="#dc2626" stroke-width="1.5"/><polygon points="26,3 33,9 26,15 19,9" fill="#fee2e2" stroke="#ca8a04" stroke-width="1.5" stroke-dasharray="2.5,1.5"/>'),
    ]
    if has_bp:
        if has_micro_iv_cue or has_jav_crest_cue:
            leg_specs.append((
                "bp",
                "SBP (Ave HD) / CBP (8507) / Jav",
                '<rect x="2" y="4" width="11" height="9" rx="3" fill="rgba(220,38,38,0.16)" stroke="#7f1d1d" stroke-width="1.5"/>'
                '<rect x="16" y="4" width="11" height="9" rx="3" fill="rgba(234,88,12,0.16)" stroke="#c2410c" stroke-width="1.4"/>'
                '<polygon points="20,4 21.5,1 23,4" fill="#c2410c"/>'
                '<polygon points="20,13 21.5,16 23,13" fill="#c2410c"/>'
                '<rect x="29" y="4" width="6" height="9" rx="2" fill="none" stroke="#0f766e" stroke-width="1.2" stroke-dasharray="2,1.5"/>',
            ))
        else:
            leg_specs.append(("bp", "Battle Pos: Occ / (P) Prep", '<path d="M 4,4 L 22,2 L 32,9 L 22,16 L 4,14 Z" fill="rgba(220,38,38,0.14)" stroke="#dc2626" stroke-width="1.4"/><rect x="2" y="2" width="32" height="14" rx="4" fill="none" stroke="#991b1b" stroke-width="1.0" stroke-dasharray="3,2"/>'))
    if has_vehicles:
        leg_specs.append(("veh", "Vehicles (Tank / APC / SP / AT)", '<rect x="3" y="6" width="6" height="4" fill="#b91c1c" stroke="#ffffff" stroke-width="0.6"/><line x1="6" y1="8" x2="12" y2="8" stroke="#b91c1c" stroke-width="1.3"/><rect x="15" y="6.5" width="5" height="3.2" rx="1" fill="#b91c1c"/><polygon points="29,8 24,5 24,11" fill="#7c3aed"/>'))
    if has_ea:
        leg_specs.append(("ea", "Engagement Area (EA)", '<polygon points="4,3 32,3 32,15 4,15" fill="rgba(245,158,11,0.22)" stroke="#0f172a" stroke-width="1.4"/><line x1="6" y1="14" x2="18" y2="4" stroke="#f59e0b" stroke-width="1.5"/>'))
    if has_blue_aa:
        leg_specs.append(("aa", "Main Effort Blue AA", '<line x1="3" y1="9" x2="27" y2="9" stroke="#0284c7" stroke-width="2.4"/><polygon points="33,9 25,5 25,13" fill="#0284c7"/>'))
    leg_specs.append(("feba", "PL FEBA / Handover Line", '<line x1="3" y1="6" x2="33" y2="6" stroke="#b91c1c" stroke-width="2.0" stroke-dasharray="5,2"/><line x1="3" y1="13" x2="33" y2="13" stroke="#0f766e" stroke-width="1.8" stroke-dasharray="5,2,1.5,2"/>'))
    if has_obst:
        leg_specs.append(("obst", "AT Minefield / (P) UMZ / Ditch", '<rect x="2" y="3" width="14" height="12" fill="rgba(22,163,74,0.14)" stroke="#15803d" stroke-width="1.3"/><circle cx="6" cy="7" r="1.4" fill="#15803d"/><circle cx="12" cy="7" r="1.4" fill="#15803d"/><circle cx="9" cy="11" r="1.4" fill="#15803d"/><rect x="19" y="3" width="15" height="6" fill="rgba(22,163,74,0.06)" stroke="#15803d" stroke-width="1.1" stroke-dasharray="2.5,1.5"/><line x1="19" y1="14" x2="34" y2="14" stroke="#15803d" stroke-width="1.4"/><polygon points="21,14 25,14 23,10" fill="#15803d"/><polygon points="28,14 32,14 30,10" fill="#15803d"/>'))
    if has_catk:
        leg_specs.append(("catk", "Covered Counterattack Route" if has_cov_catk else "Counterattack Axis", '<line x1="4" y1="9" x2="27" y2="9" stroke="#7c3aed" stroke-width="2.2" stroke-dasharray="5,2"/><polygon points="33,9 25,5 25,13" fill="#7c3aed"/>'))
    if has_op_trp:
        trp_lbl_leg = "OP Fan / 50m Blind-Pocket TRP" if has_blind_trp else "OP + 10m-DEM Fan / Screen / TRP"
        trp_ring_ico = (
            '<circle cx="27" cy="9" r="6.2" fill="rgba(180,83,9,0.15)" stroke="#92400e" stroke-width="1.1" stroke-dasharray="2.2,1.5"/>'
            if has_blind_trp
            else ""
        )
        if has_op_fan:
            leg_specs.append((
                "op_trp",
                trp_lbl_leg,
                '<path d="M 10,13 L 3,3 L 17,3 Z" fill="rgba(217,119,6,0.20)" stroke="#b45309" stroke-width="1.0" stroke-dasharray="2.5,1.5"/>'
                '<polygon points="10,7 14,14 6,14" fill="#ffffff" stroke="#b91c1c" stroke-width="1.4"/>'
                f'{trp_ring_ico}'
                '<line x1="22" y1="9" x2="32" y2="9" stroke="#0f172a" stroke-width="1.4"/>'
                '<line x1="27" y1="4" x2="27" y2="14" stroke="#0f172a" stroke-width="1.4"/>',
            ))
        else:
            leg_specs.append(("op_trp", "OP / 50m Blind TRP" if has_blind_trp else "OP / -S- Screen / TRP", f'<polygon points="10,4 16,14 4,14" fill="#ffffff" stroke="#b91c1c" stroke-width="1.5"/>{trp_ring_ico}<line x1="22" y1="9" x2="32" y2="9" stroke="#0f172a" stroke-width="1.5"/><line x1="27" y1="4" x2="27" y2="14" stroke="#0f172a" stroke-width="1.5"/>'))
    elif off_map_units:
        leg_specs.append(("offmap", "Off-Map Deep Recon Arrow", '<rect x="3" y="4" width="21" height="10" rx="2" fill="#fef2f2" stroke="#dc2626" stroke-width="1.4"/><line x1="25" y1="9" x2="33" y2="9" stroke="#dc2626" stroke-width="2.0"/>'))
    if has_suas_orbit:
        leg_specs.append((
            "suas",
            "Orlan-10 sUAS Orbit (Overhead ISR)",
            '<rect x="3" y="4" width="30" height="10" rx="5" fill="rgba(79,70,229,0.08)" stroke="#4338ca" stroke-width="1.4" stroke-dasharray="3.5,2"/>'
            '<path d="M 22,4 L 18,2.5 L 15,0.5 L 14,0.5 L 15.5,3.2 L 13,4 L 15.5,4.8 L 14,7.5 L 15,7.5 L 18,5.5 Z" fill="#312e81"/>',
        ))
    leg_specs.append(("nai", "Quadrant NAI Box (DB4)", '<rect x="4" y="4" width="28" height="10" fill="none" stroke="#0284c7" stroke-width="1.5" stroke-dasharray="4,2"/>'))

    unit_table_rows.sort(key=lambda r: -r["hvt_score"])
    return _enforce_min_svg_font("\n".join(parts), 12.8), _build_legend_html(leg_specs), off_map_units, unit_table_rows


def _render_wargame_bypass_seam_callout_svg(
    wg_id: str,
    wg_json: dict[str, Any],
    bspts: Sequence[tuple[float, float]],
    placer: Any,
) -> list[str]:
    """Render the Dominant Flank Keyhole Overwatch diamond + single S2 Bypass Seam & Tempo pill."""
    if len(bspts) < 2:
        return []
    wid = str(wg_id).upper()
    wk = wid.split("_")[0]
    f_df = float(wg_json.get("isv_exposure", {}).get("frontal_df_exposure_pct", 0.0))
    b_df = float(wg_json.get("bypass_audit", {}).get("bypass_df_exposure_pct", 0.0))
    max_slp = float(wg_json.get("bypass_audit", {}).get("max_slope_traversed_deg", 18.0))
    tempo = wg_json.get("tempo_intercept_audit") or {}
    kh_lbl = str(tempo.get("objective_keyhole_label") or "").strip()
    verdict = str(tempo.get("intercept_verdict") or "")
    margin = float(tempo.get("tempo_margin_min", 0.0))

    # Crisp keyhole terminator marker (blue diamond with white halo + inner overwatch dot)
    kx, ky = bspts[-1]
    kh_pts = f"{kx:.1f},{ky - 13.5:.1f} {kx + 13.5:.1f},{ky:.1f} {kx:.1f},{ky + 13.5:.1f} {kx - 13.5:.1f},{ky:.1f}"
    keyhole_svg = (
        f'<polygon points="{kh_pts}" fill="rgba(255,255,255,0.92)" stroke="#ffffff" stroke-width="4.6" stroke-linejoin="round"/>'
        f'<polygon points="{kh_pts}" fill="#dbeafe" stroke="#1d4ed8" stroke-width="2.4" stroke-linejoin="round"/>'
        f'<circle cx="{kx:.1f}" cy="{ky:.1f}" r="3.4" fill="#1d4ed8"/>'
    )
    placer.reserve(kx - 17.0, ky - 17.0, kx + 17.0, ky + 17.0)

    # Compact Tempo vs Red Reaction tag on the single blue S2 Seam Pill
    if verdict == "TEMPO_WIN_IMPASSABLE_TERRAIN":
        slope_cut = ">25°" if (max_slp >= 24.5 or ">25" in kh_lbl) else ">18°"
        tempo_tag = f"{slope_cut} Red No-Go"
    elif verdict == "TEMPO_WIN_BEATS_REACTION":
        tempo_tag = f"Beats CAR +{margin:.0f}m"
    elif verdict == "FIXING_REQUIRED_FOR_TEMPO":
        tempo_tag = "Fix Req'd for Tempo"
    else:
        tempo_tag = f"{float(tempo.get('detour_ratio', 1.0)):.2f}x Detour"

    kh_short = (
        kh_lbl.replace("Shoulder", "Shdr")
        .replace("West Granite", "W. Granite")
        .replace("East Granite", "E. Granite")
        .strip()
    )
    if kh_short:
        hdr_line = f"ISV SEAM: {kh_short.upper()}"
    else:
        hdr_line = {
            "W1": "ISV SOUTH SEAM: K4 >18° SHDR",
            "W2": "ISV SEAM: JOHN WAYNE >25°",
            "W3": "ISV SEAM: JOHN WAYNE >25°",
            "W4": "ISV NORTH SEAM: K8 CHOD >25°",
            "W5": "ISV SEAM: W. GRANITE >25°",
        }.get(wk, "ISV >18° BYPASS SEAM")
    seam_lines = [hdr_line, f"DF {f_df:.1f}%→{b_df:.1f}% · {tempo_tag}"]

    # Anchor near keyhole / outer seam flank in open terrain strictly clear of terrain & OPFOR labels
    frac_map = {"W1": 0.72, "W2": 0.62, "W3": 0.68, "W4": 0.56, "W5": 0.60}
    frac = frac_map.get(wk, 0.62)
    mx, my = bspts[min(len(bspts) - 1, max(1, int(len(bspts) * frac)))]
    bw, bh = _osym.pill_dims(seam_lines, font_size=13.4, sub_font_size=12.8)
    if wk == "W4":
        # Anchor cleanly north-west of K8 CHOD >25° Crags in open desert above NAI 309 / west of Brown Mtn
        seam_cands = [
            (mx - 10.0, my - 66.0),
            (kx - bw * 0.5 - 32.0, ky - 42.0),
            (mx - bw * 0.5 - 26.0, my - 40.0),
            (mx, my + 68.0),
        ]
    elif wk == "W3":
        seam_cands = [
            (mx - 6.0, my + 74.0),
            (mx + bw * 0.5 + 24.0, my + 56.0),
            (mx - 18.0, my + 92.0),
            (mx, my - 64.0),
        ]
    elif wk == "W1":
        seam_cands = [
            (mx + 14.0, my + 66.0),
            (kx - bw * 0.5 - 28.0, ky - 44.0),
            (mx + bw * 0.5 + 26.0, my + 38.0),
            (mx, my - 62.0),
        ]
    elif wk == "W2":
        seam_cands = [
            (mx - 62.0, my + 74.0),
            (mx - 74.0, my + 58.0),
            (mx - 20.0, my + 124.0),
            (mx, my - 64.0),
        ]
    else:
        seam_cands = [
            (mx + (24.0 if wk == "W5" else 0.0), my + 68.0),
            (mx + bw * 0.5 + 30.0, my + 38.0),
            (mx - bw * 0.5 - 30.0, my + 38.0),
            (mx, my - 64.0),
            (mx + bw * 0.5 + 34.0, my - 34.0),
        ]
    return [
        '<g id="wg-bypass-seam-callout-layer">',
        keyhole_svg,
        placer.place_pill(
            mx, my, bw, bh,
            seam_cands,
            "#1d4ed8", "#1e3a8a", "rgba(239,246,255,0.96)", seam_lines,
            font_size=13.4, sub_font_size=12.8, sub_col="#1d4ed8",
        ),
        "</g>",
    ]


def compile_wargame_overlay_svg(
    wg_id: str,
    wg_json: dict[str, Any],
    sittemp_gj_path: Path,
    meta_path: Path,
    db: IPBFoundationDB,
    window: dict[str, Any],
    sym_size: float = 17.0,
) -> tuple[str, list[dict[str, str]], list[dict[str, Any]]]:
    """Compile a 1:100,000 full-depth vector SVG overlay (OPFOR + Frontal AA + Bypass Route + Optimal DML)."""
    gj = json.loads(sittemp_gj_path.read_text(encoding="utf-8"))
    plate_meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    orbat_meta = _load_orbat_meta(db)

    placer = _osym.LabelPlacer(width=1800, height=1200, margin=14, defer=True)
    _reserve_base_elements(placer, window, sym_scale=0.80)

    parts: list[str] = [_osym.svg_defs(), _corner_stamps_svg(window), '<g clip-path="url(#map-viewport-clip)">']

    # Dissolved red DF fans
    parts.append('<g id="wg-fans-layer">')
    wg_df_fans = [f for f in gj.get("features", []) if (f.get("properties") or {}).get("feature_class") == "MASKED_DF_FAN"]
    if wg_df_fans:
        parts.append(_dissolved_df_fans_svg(wg_df_fans, window, dash=""))
    parts.append("</g>")

    wg_nai_parts, wg_nai_spots = _draw_quadrant_nai_boxes(db, window)
    parts.extend(wg_nai_parts)

    # Control lines, Minefields & Frontal Blue AA
    for feat in gj.get("features", []):
        fc = str((feat.get("properties") or {}).get("feature_class", ""))
        geom = feat.get("geometry") or {}
        if fc in ("MINEFIELD_FIX", "MINEFIELD_TURN", "MINEFIELD_SCAT"):
            ring = (geom.get("coordinates") or [[]])[0]
            if len(ring) >= 4:
                spts_m = [utm_to_svg_win(c[0], c[1], window) for c in ring]
                dash_s = ' stroke-dasharray="5,3"' if fc == "MINEFIELD_SCAT" else ""
                parts.append(f'<path d="{_poly_svg_path(spts_m)}" fill="rgba(22,163,74,0.16)" stroke="#15803d" stroke-width="1.4"{dash_s}/>')
            continue
        coords = geom.get("coordinates", [])
        if len(coords) < 2:
            continue
        if fc == "PL_FEBA":
            pstr = _pts_svg_attr([utm_to_svg_win(c[0], c[1], window) for c in coords])
            parts.append(f'<polyline points="{pstr}" fill="none" stroke="#b91c1c" stroke-width="2.4" stroke-dasharray="10,5"/>')
        elif fc == "PL_HANDOVER":
            pstr = _pts_svg_attr([utm_to_svg_win(c[0], c[1], window) for c in coords])
            parts.append(f'<polyline points="{pstr}" fill="none" stroke="#0f766e" stroke-width="2.0" stroke-dasharray="9,4,2,4"/>')
        elif fc == "AT_DITCH":
            pstr = _pts_svg_attr([utm_to_svg_win(c[0], c[1], window) for c in coords])
            parts.append(f'<polyline points="{pstr}" fill="none" stroke="#15803d" stroke-width="2.0"/>')

    aa_polys = plate_meta.get("rendered_aa_polylines", [])
    if aa_polys:
        spts = [utm_to_svg_win(p[0], p[1], window) for p in aa_polys[0]]
        parts.append(
            f'<polyline points="{_pts_svg_attr(spts)}" fill="none" stroke="#475569" stroke-width="2.8" '
            'stroke-dasharray="9,5" stroke-opacity="0.88" marker-end="url(#arr-blk)"/>'
        )

    # Dijkstra Blue Bypass Route + >18 deg Dismount Saddle Segments
    byp = wg_json["bypass_audit"]
    bp_pts = byp.get("bypass_path_xy", [])
    bspts: list[tuple[float, float]] = []
    if len(bp_pts) >= 2:
        bspts = [utm_to_svg_win(p[0], p[1], window) for p in bp_pts]
        bpstr = _pts_svg_attr(bspts)
        parts.append(f'<polyline points="{bpstr}" fill="none" stroke="rgba(255,255,255,0.92)" stroke-width="6.8" stroke-linecap="round" stroke-linejoin="round"/>')
        parts.append(f'<polyline points="{bpstr}" fill="none" stroke="#1d4ed8" stroke-width="4.0" stroke-linecap="round" stroke-linejoin="round" marker-end="url(#arr-blu)"/>')

    dm_pts = byp.get("dismount_segments_xy", [])
    for dp in dm_pts[::2]:
        dx, dy = utm_to_svg_win(dp[0], dp[1], window)
        parts.append(f'<circle cx="{dx:.1f}" cy="{dy:.1f}" r="4.0" fill="#15803d" stroke="#ffffff" stroke-width="1.0"/>')

    # OPFOR True-Scale Sub-Unit BPs, Vehicle Micro-Dots & Parent Icons (1:100,000)
    parts.append('<g id="wg-footprints-layer">')
    for feat in gj.get("features", []):
        p = feat.get("properties") or {}
        fc = str(p.get("feature_class", ""))
        if fc == "SUBUNIT_BP":
            ring = (feat.get("geometry") or {}).get("coordinates", [[]])[0]
            if len(ring) >= 4:
                pts = [utm_to_svg_win(c[0], c[1], window) for c in ring[:-1]]
                d_sub = _osym.smooth_closed_path([(pt[0], pt[1]) for pt in pts])
                parts.append(f'<path d="{d_sub}" fill="rgba(220,38,38,0.06)" stroke="#dc2626" stroke-width="1.15" stroke-opacity="0.65"/>')
        elif fc == "BN_FOOTPRINT":
            ring = (feat.get("geometry") or {}).get("coordinates", [[]])[0]
            if len(ring) >= 4:
                pts = [utm_to_svg_win(c[0], c[1], window) for c in ring[:-1]]
                d_env = _osym.smooth_closed_path([(pt[0], pt[1]) for pt in pts])
                parts.append(f'<path d="{d_env}" fill="none" stroke="#991b1b" stroke-width="1.0" stroke-dasharray="6,4" stroke-opacity="0.45"/>')
        elif fc == "INDIVIDUAL_VEHICLE":
            ve, vn = float(feat["geometry"]["coordinates"][0]), float(feat["geometry"]["coordinates"][1])
            if _in_window(ve, vn, window, pad_m=40.0):
                vx, vy = utm_to_svg_win(ve, vn, window)
                parts.append(f'<circle cx="{vx:.1f}" cy="{vy:.1f}" r="1.9" fill="#b91c1c" fill-opacity="0.72" stroke="#ffffff" stroke-width="0.45"/>')
    parts.append("</g>")

    units_gj = [f for f in gj.get("features", []) if (f.get("properties") or {}).get("feature_class") == "ORBAT_UNIT"]
    unit_rows: list[dict[str, Any]] = []
    for feat in units_gj:
        p = feat.get("properties") or {}
        ue, un = float(feat["geometry"]["coordinates"][0]), float(feat["geometry"]["coordinates"][1])
        ux, uy = utm_to_svg_win(ue, un, window)
        placer.reserve(ux - 21.0, uy - 24.0, ux + 21.0, uy + 19.0)
        utype, ech, short_lbl, sub = _unit_display_parts(p, orbat_meta)
        unit_rows.append({
            "unit_id": str(p.get("unit_id", "")),
            "short_label": short_lbl,
            "role": str(p.get("doctrinal_slot", "")),
            "equipment": _clean_active_qty(str(p.get("equipment", ""))),
            "bda_pct": float(p.get("bda_pct", 100.0)),
            "hvt_score": float(p.get("hvt_score", 50.0)),
            "status": str(p.get("status", "templated")),
            "mgrs": utm11n_to_mgrs(ue, un),
            "ux": ux,
            "uy": uy,
        })
        status = str(p.get("status", "templated"))
        parts.append(
            _enforce_min_svg_font(
                _osym.mil2525_symbol_svg(
                    ux, uy, utype, echelon=ech, size=sym_size, status=status,
                    fill="#fef08a" if status == "confirmed" else "#fee2e2",
                    stroke="#ca8a04" if status == "confirmed" else "#dc2626",
                ),
                12.8,
            )
        )

    # DML Gold Star & 1st DF Contact Red X
    exp = wg_json["isv_exposure"]
    dml_e, dml_n = exp["optimal_dml_xy"]
    dx_s, dy_s = utm_to_svg_win(dml_e, dml_n, window)
    star_pts = []
    for k in range(10):
        r = 16.0 if k % 2 == 0 else 7.0
        ang = math.radians(-90 + k * 36)
        star_pts.append((dx_s + r * math.cos(ang), dy_s + r * math.sin(ang)))
    parts.append(f'<polygon points="{_pts_svg_attr(star_pts)}" fill="#eab308" stroke="#0f172a" stroke-width="2.0"/>')
    placer.reserve(dx_s - 20, dy_s - 20, dx_s + 20, dy_s + 20)

    fexp = exp.get("first_df_exposure_xy")
    if fexp:
        fx, fy = utm_to_svg_win(fexp[0], fexp[1], window)
        parts.append(
            f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="11.0" fill="#ffffff" stroke="#dc2626" stroke-width="2.0"/>'
            f'<line x1="{fx-6:.1f}" y1="{fy-6:.1f}" x2="{fx+6:.1f}" y2="{fy+6:.1f}" stroke="#dc2626" stroke-width="3.0"/>'
            f'<line x1="{fx-6:.1f}" y1="{fy+6:.1f}" x2="{fx+6:.1f}" y2="{fy-6:.1f}" stroke="#dc2626" stroke-width="3.0"/>'
        )
        placer.reserve(fx - 16, fy - 16, fx + 16, fy + 16)

    # HUD Callouts: DML + 1st DF Contact + Key OPFOR Units
    dml_lines = ["OPTIMAL ISV DML (0% DF)", f"{exp['optimal_dml_mgrs']} | {exp['dml_to_ea_km']:.1f}km EA"]
    bw, bh = _osym.pill_dims(dml_lines, font_size=14.2, sub_font_size=13.0)
    parts.append(
        placer.place_pill(
            dx_s, dy_s, bw, bh,
            [(dx_s, dy_s - 52), (dx_s - bw * 0.5 - 34, dy_s), (dx_s + bw * 0.5 + 34, dy_s), (dx_s, dy_s + 52)],
            "#ca8a04", "#92400e", "rgba(254,252,232,0.96)", dml_lines, font_size=14.2, sub_font_size=13.0, sub_col="#0f172a",
        )
    )
    if fexp:
        fx, fy = utm_to_svg_win(fexp[0], fexp[1], window)
        flines = ["1ST DF CONTACT", f"s={exp['first_df_exposure_s_km']:.1f}km ({exp['frontal_df_exposure_pct']:.0f}% front)"]
        bw, bh = _osym.pill_dims(flines, font_size=14.2, sub_font_size=13.0)
        parts.append(
            placer.place_pill(
                fx, fy, bw, bh,
                [(fx + bw * 0.5 + 34, fy + 22), (fx, fy + 52), (fx, fy - 52), (fx - bw * 0.5 - 34, fy)],
                "#dc2626", "#991b1b", "rgba(255,241,242,0.96)", flines, font_size=14.2, sub_font_size=13.0, sub_col="#7f1d1d",
            )
        )

    for ur in sorted(unit_rows, key=lambda r: -r["hvt_score"]):
        if ur["hvt_score"] >= 70.0 or ur["role"] in ("MDF_1ST_ECH", "GUARD", "CAR", "DTG_RECON"):
            ux, uy = ur["ux"], ur["uy"]
            ulines = [ur["short_label"], f"{ur['bda_pct']:.0f}% | HVT {ur['hvt_score']:.0f}"]
            bw, bh = _osym.pill_dims(ulines, font_size=14.2, sub_font_size=13.0)
            parts.append(
                placer.place_pill(
                    ux, uy, bw, bh,
                    [(ux, uy - 48), (ux, uy + 48), (ux + bw * 0.5 + 32, uy), (ux - bw * 0.5 - 32, uy)],
                    "#dc2626", "#7f1d1d", "rgba(255,255,255,0.94)", ulines, font_size=14.2, sub_font_size=13.0, sub_col="#475569",
                )
            )

    # Single S2 Terrain Vulnerability / ISV Bypass Seam Callout (strictly S2 IPB lane — zero named Blue CONOP overlays)
    parts.extend(_render_wargame_bypass_seam_callout_svg(wg_id, wg_json, bspts, placer))

    parts.extend(_place_quadrant_nai_labels(wg_nai_spots, placer))

    parts.append("</g>")
    parts.append('<g id="hud-pills-top-layer">')
    parts.append(placer.flush_pills())
    parts.append("</g>")

    leg = _build_legend_html([
        ("bypass", "ISV Bypass Seam (Red Gap)", '<line x1="3" y1="9" x2="27" y2="9" stroke="#1d4ed8" stroke-width="2.8"/><polygon points="33,9 25,5 25,13" fill="#1d4ed8"/>'),
        ("keyhole", "Flank Keyhole Overwatch", '<polygon points="18,3 25,9 18,15 11,9" fill="#dbeafe" stroke="#1d4ed8" stroke-width="1.8"/><circle cx="18" cy="9" r="2.2" fill="#1d4ed8"/>'),
        ("front", "Frontal Avenue of Approach", '<line x1="3" y1="9" x2="29" y2="9" stroke="#475569" stroke-width="2.2" stroke-dasharray="5,3"/>'),
        ("dismount", ">18° Ridge Dismount", '<circle cx="10" cy="9" r="3.2" fill="#15803d"/><circle cx="18" cy="9" r="3.2" fill="#15803d"/><circle cx="26" cy="9" r="3.2" fill="#15803d"/>'),
        ("dml", "Optimal ISV DML (0% DF)", '<polygon points="18,2 21,7 26,7 22,10 23,15 18,12 13,15 14,10 10,7 15,7" fill="#eab308" stroke="#0f172a" stroke-width="1.0"/>'),
        ("df", "Red Masked DF Fans", '<path d="M 5,14 L 18,4 L 31,14 Z" fill="rgba(220,38,38,0.22)" stroke="#b91c1c" stroke-width="1.4"/>'),
        ("opfor", "OPFOR Unit Positions", '<polygon points="18,3 25,9 18,15 11,9" fill="#fee2e2" stroke="#dc2626" stroke-width="1.5"/>'),
    ])
    _ = wg_id
    return _enforce_min_svg_font("\n".join(parts), 12.8), leg, sorted(unit_rows, key=lambda r: -r["hvt_score"])


def compile_eventtemp_overlay_svg(
    ev_id: str,
    ev_json: dict[str, Any],
    ecoa1_gj_path: Path,
    ecoa2_gj_path: Path,
    meta_path: Path,
    db: IPBFoundationDB,
    window: dict[str, Any],
    sym_size: float = 16.0,
) -> tuple[str, list[dict[str, str]]]:
    """Compile a 1:100,000 vector SVG overlay for Step-4b EventTemp (ECOA1 vs ECOA2 + Active NAIs + TPLs + TAIs)."""
    g1 = json.loads(ecoa1_gj_path.read_text(encoding="utf-8"))
    g2 = json.loads(ecoa2_gj_path.read_text(encoding="utf-8"))
    plate_meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    orbat_meta = _load_orbat_meta(db)

    placer = _osym.LabelPlacer(width=1800, height=1200, margin=14, defer=True)
    _reserve_base_elements(placer, window, sym_scale=0.80)

    ev_defs = (
        '<defs>'
        '<pattern id="ev-alt-hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        '<line x1="0" y1="0" x2="0" y2="7" stroke="#7c3aed" stroke-width="1.5" stroke-opacity="0.45"/>'
        '</pattern>'
        '<filter id="ev-lift-shadow" x="-35%" y="-35%" width="170%" height="170%">'
        '<feDropShadow dx="1.6" dy="2.4" stdDeviation="1.8" flood-color="#0f172a" flood-opacity="0.34"/>'
        '</filter>'
        '</defs>'
    )
    is_temporal = "DAY1_VS_ADAPTED" in str(ev_id).upper()
    parts: list[str] = [_osym.svg_defs(), ev_defs, _corner_stamps_svg(window), '<g clip-path="url(#map-viewport-clip)">']

    # ECOA 1 vs ECOA 2 Main AAs
    for idx_aa, poly in enumerate(plate_meta.get("rendered_aa_polylines", [])):
        if len(poly) < 2:
            continue
        spts = [utm_to_svg_win(p[0], p[1], window) for p in poly]
        if is_temporal:
            col = "#64748b" if idx_aa == 0 else "#7c3aed"
            dash = ' stroke-dasharray="6,5"' if idx_aa == 0 else ""
            op_aa = ' stroke-opacity="0.55"' if idx_aa == 0 else ' stroke-opacity="0.95"'
        else:
            col = "#1d4ed8" if idx_aa == 0 else "#7c3aed"
            dash = "" if idx_aa == 0 else ' stroke-dasharray="11,5"'
            op_aa = ' stroke-opacity="0.95"' if idx_aa == 0 else ' stroke-opacity="0.72"'
        parts.append(f'<polyline points="{_pts_svg_attr(spts)}" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="5.2"{dash}/>')
        parts.append(f'<polyline points="{_pts_svg_attr(spts)}" fill="none" stroke="{col}" stroke-width="3.0"{dash}{op_aa} marker-end="url(#{"arr-blu" if idx_aa==0 else "arr-pur"})"/>')

    # Discriminating Active Quadrant NAI boxes
    disc_col = {
        "CONFIRM_ECOA1": "#1d4ed8",
        "CONFIRM_ECOA2": "#7c3aed",
        "SHARED_DECISIVE": "#b45309",
        "DAY1_VS_ADAPTED": "#0f766e",
    }
    for n in ev_json.get("active_nais", []):
        b = n["bounds_xy"]
        x0, y1 = utm_to_svg_win(b[0], b[1], window)
        x1, y0 = utm_to_svg_win(b[2], b[3], window)
        col = disc_col.get(str(n.get("discrimination_type", "")), "#b45309")
        parts.append(
            f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{max(1.0, x1-x0):.1f}" height="{max(1.0, y1-y0):.1f}" '
            f'fill="{col}" fill-opacity="0.09" stroke="{col}" stroke-width="2.2" stroke-dasharray="8,5"/>'
        )

    # Sub-unit footprints: Temporal (faded ghost Day-1 -> active Day-2) vs Competing Branch (solid ECOA1 vs hatched blueprint ECOA2)
    parts.append('<g id="ev-footprints-layer">')
    for idx_g, gj_obj in enumerate((g1, g2)):
        for feat in gj_obj.get("features", []):
            p = feat.get("properties") or {}
            if str(p.get("feature_class", "")) == "SUBUNIT_BP":
                ring = (feat.get("geometry") or {}).get("coordinates", [[]])[0]
                if len(ring) >= 4:
                    pts = [utm_to_svg_win(c[0], c[1], window) for c in ring[:-1]]
                    d_sub = _osym.smooth_closed_path([(pt[0], pt[1]) for pt in pts])
                    if is_temporal:
                        if idx_g == 0:
                            parts.append(f'<path d="{d_sub}" fill="#64748b" fill-opacity="0.04" stroke="#64748b" stroke-width="0.9" stroke-dasharray="3,2.5" stroke-opacity="0.34"/>')
                        else:
                            parts.append(f'<path d="{d_sub}" fill="#7c3aed" fill-opacity="0.09" stroke="#6d28d9" stroke-width="1.2" stroke-opacity="0.72"/>')
                    else:
                        if idx_g == 0:
                            parts.append(f'<path d="{d_sub}" fill="#1d4ed8" fill-opacity="0.09" stroke="#1d4ed8" stroke-width="1.15" stroke-opacity="0.70"/>')
                        else:
                            parts.append(f'<path d="{d_sub}" fill="url(#ev-alt-hatch)" fill-opacity="0.75" stroke="#7c3aed" stroke-width="1.15" stroke-dasharray="5,3" stroke-opacity="0.68"/>')
    parts.append("</g>")

    # Pair units across g1 / g2 by unit_id to eliminate artificial duplicate offsets
    u1_map: dict[str, dict[str, Any]] = {}
    u2_map: dict[str, dict[str, Any]] = {}
    for feat in g1.get("features", []):
        p = feat.get("properties") or {}
        if str(p.get("feature_class", "")) == "ORBAT_UNIT":
            u1_map[str(p.get("unit_id", id(feat)))] = feat
    for feat in g2.get("features", []):
        p = feat.get("properties") or {}
        if str(p.get("feature_class", "")) == "ORBAT_UNIT":
            u2_map[str(p.get("unit_id", id(feat)))] = feat

    all_uids = list(dict.fromkeys(list(u1_map.keys()) + list(u2_map.keys())))
    parts.append('<g id="ev-units-motion-layer">')
    for uid in all_uids:
        f1 = u1_map.get(uid)
        f2 = u2_map.get(uid)
        if f1 is not None and f2 is not None:
            e1_u, n1_u = float(f1["geometry"]["coordinates"][0]), float(f1["geometry"]["coordinates"][1])
            e2_u, n2_u = float(f2["geometry"]["coordinates"][0]), float(f2["geometry"]["coordinates"][1])
            shift_m = math.hypot(e2_u - e1_u, n2_u - n1_u)
            if shift_m < 160.0:
                # Same unit in same location in both COAs: draw ONCE (no fake 140m double-ghost)
                ux, uy = utm_to_svg_win(0.5 * (e1_u + e2_u), 0.5 * (n1_u + n2_u), window)
                placer.reserve(ux - 18.0, uy - 21.0, ux + 18.0, uy + 18.0)
                p = f2.get("properties") or {}
                utype, ech, _, _ = _unit_display_parts(p, orbat_meta)
                sym_s = _enforce_min_svg_font(
                    _osym.mil2525_symbol_svg(ux, uy, utype, echelon=ech, size=sym_size, status=str(p.get("status", "templated")), fill="#f1f5f9", stroke="#334155"),
                    12.8,
                )
                parts.append(f'<g filter="url(#ev-lift-shadow)">{sym_s}</g>')
                continue

            x1, y1 = utm_to_svg_win(e1_u, n1_u, window)
            x2, y2 = utm_to_svg_win(e2_u, n2_u, window)
            p1, p2 = f1.get("properties") or {}, f2.get("properties") or {}
            ut1, ech1, _, _ = _unit_display_parts(p1, orbat_meta)
            ut2, ech2, _, _ = _unit_display_parts(p2, orbat_meta)

            if is_temporal:
                # 1) Motion wake + curved dashed trajectory from faded Day-1 ghost -> active Day-2 adapted
                dx_s, dy_s = x2 - x1, y2 - y1
                L_s = math.hypot(dx_s, dy_s) or 1.0
                nx_s, ny_s = -dy_s / L_s, dx_s / L_s
                bow = min(28.0, 0.20 * L_s)
                mx, my = 0.5 * (x1 + x2) + nx_s * bow, 0.5 * (y1 + y2) + ny_s * bow
                # Tapered translucent motion wake polygon
                ux_s, uy_s = dx_s / L_s, dy_s / L_s
                wake_pts = (
                    f"{x1 + nx_s * 3.0:.1f},{y1 + ny_s * 3.0:.1f} "
                    f"{mx + nx_s * 7.5:.1f},{my + ny_s * 7.5:.1f} "
                    f"{x2 - ux_s * 16.0 + nx_s * 9.0:.1f},{y2 - uy_s * 16.0 + ny_s * 9.0:.1f} "
                    f"{x2 - ux_s * 16.0 - nx_s * 9.0:.1f},{y2 - uy_s * 16.0 - ny_s * 9.0:.1f} "
                    f"{mx - nx_s * 5.0:.1f},{my - ny_s * 5.0:.1f} "
                    f"{x1 - nx_s * 3.0:.1f},{y1 - ny_s * 3.0:.1f}"
                )
                ex_end = x2 - ux_s * 17.5
                ey_end = y2 - uy_s * 17.5
                parts.append(f'<polygon points="{wake_pts}" fill="rgba(124,58,237,0.16)" stroke="none"/>')
                parts.append(f'<path d="M {x1:.1f},{y1:.1f} Q {mx:.1f},{my:.1f} {ex_end:.1f},{ey_end:.1f}" fill="none" stroke="#ffffff" stroke-width="4.2" stroke-opacity="0.88" stroke-dasharray="6,4"/>')
                parts.append(f'<path d="M {x1:.1f},{y1:.1f} Q {mx:.1f},{my:.1f} {ex_end:.1f},{ey_end:.1f}" fill="none" stroke="#6d28d9" stroke-width="2.4" stroke-dasharray="6,4" marker-end="url(#arr-pur)"/>')
                if shift_m >= 380.0 and 50.0 <= mx <= 1750.0 and 50.0 <= my <= 1150.0:
                    sh_lbl = f"+{shift_m / 1000.0:.1f}k" if shift_m >= 1000.0 else f"+{int(round(shift_m / 10.0) * 10)}m"
                    parts.append(
                        placer.place_halo(
                            mx, my,
                            [(mx, my - 14.0), (mx, my + 16.0), (mx + 22.0, my), (mx - 22.0, my)],
                            [sh_lbl], fill="#5b21b6", font_size=13.2, use_leader=False,
                        )
                    )
                # 2) Stale Day-1 Ghost (faded slate-blue, no shadow)
                placer.reserve(x1 - 15.0, y1 - 17.0, x1 + 15.0, y1 + 15.0)
                sym1 = _enforce_min_svg_font(
                    _osym.mil2525_symbol_svg(x1, y1, ut1, echelon=ech1, size=sym_size * 0.92, status="templated", fill="rgba(226,232,240,0.45)", stroke="#475569"),
                    12.8,
                )
                parts.append(f'<g opacity="0.38">{sym1}</g>')
                # 3) Active Day-2 Adapted (100% opacity + lift shadow)
                placer.reserve(x2 - 18.0, y2 - 21.0, x2 + 18.0, y2 + 18.0)
                sym2 = _enforce_min_svg_font(
                    _osym.mil2525_symbol_svg(x2, y2, ut2, echelon=ech2, size=sym_size * 1.04, status=str(p2.get("status", "templated")), fill="#ede9fe", stroke="#6d28d9"),
                    12.8,
                )
                parts.append(f'<g filter="url(#ev-lift-shadow)">{sym2}</g>')
            else:
                # Competing Either/Or Branches: ECOA 1 solid lifted vs ECOA 2 translucent blueprint ghost
                placer.reserve(x1 - 18.0, y1 - 21.0, x1 + 18.0, y1 + 18.0)
                sym1 = _enforce_min_svg_font(
                    _osym.mil2525_symbol_svg(x1, y1, ut1, echelon=ech1, size=sym_size, status=str(p1.get("status", "templated")), fill="#dbeafe", stroke="#1d4ed8"),
                    12.8,
                )
                parts.append(f'<g filter="url(#ev-lift-shadow)">{sym1}</g>')
                placer.reserve(x2 - 17.0, y2 - 19.0, x2 + 17.0, y2 + 17.0)
                sym2 = _enforce_min_svg_font(
                    _osym.mil2525_symbol_svg(x2, y2, ut2, echelon=ech2, size=sym_size * 0.96, status="templated", fill="rgba(245,243,255,0.48)", stroke="#7c3aed"),
                    12.8,
                )
                parts.append(f'<g opacity="0.54">{sym2}</g>')
        elif f1 is not None:
            e1_u, n1_u = float(f1["geometry"]["coordinates"][0]), float(f1["geometry"]["coordinates"][1])
            x1, y1 = utm_to_svg_win(e1_u, n1_u, window)
            p1 = f1.get("properties") or {}
            ut1, ech1, _, _ = _unit_display_parts(p1, orbat_meta)
            placer.reserve(x1 - 18.0, y1 - 21.0, x1 + 18.0, y1 + 18.0)
            if is_temporal:
                sym1 = _enforce_min_svg_font(_osym.mil2525_symbol_svg(x1, y1, ut1, echelon=ech1, size=sym_size * 0.92, status="templated", fill="rgba(226,232,240,0.45)", stroke="#475569"), 12.8)
                parts.append(f'<g opacity="0.38">{sym1}</g>')
            else:
                sym1 = _enforce_min_svg_font(_osym.mil2525_symbol_svg(x1, y1, ut1, echelon=ech1, size=sym_size, status=str(p1.get("status", "templated")), fill="#dbeafe", stroke="#1d4ed8"), 12.8)
                parts.append(f'<g filter="url(#ev-lift-shadow)">{sym1}</g>')
        elif f2 is not None:
            e2_u, n2_u = float(f2["geometry"]["coordinates"][0]), float(f2["geometry"]["coordinates"][1])
            x2, y2 = utm_to_svg_win(e2_u, n2_u, window)
            p2 = f2.get("properties") or {}
            ut2, ech2, _, _ = _unit_display_parts(p2, orbat_meta)
            placer.reserve(x2 - 18.0, y2 - 21.0, x2 + 18.0, y2 + 18.0)
            if is_temporal:
                sym2 = _enforce_min_svg_font(_osym.mil2525_symbol_svg(x2, y2, ut2, echelon=ech2, size=sym_size * 1.04, status=str(p2.get("status", "templated")), fill="#ede9fe", stroke="#6d28d9"), 12.8)
                parts.append(f'<g filter="url(#ev-lift-shadow)">{sym2}</g>')
            else:
                sym2 = _enforce_min_svg_font(_osym.mil2525_symbol_svg(x2, y2, ut2, echelon=ech2, size=sym_size * 0.96, status="templated", fill="rgba(245,243,255,0.48)", stroke="#7c3aed"), 12.8)
                parts.append(f'<g opacity="0.54">{sym2}</g>')
    parts.append("</g>")

    # TAIs (red dashed circles)
    for tai in ev_json.get("tais", []):
        tx, ty = utm_to_svg_win(tai["xy"][0], tai["xy"][1], window)
        r_svg = float(tai["radius_m"]) / (float(window["width_m"]) / 1800.0)
        parts.append(f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="{r_svg:.1f}" fill="rgba(220,38,38,0.12)" stroke="#991b1b" stroke-width="2.4" stroke-dasharray="8,5"/>')
        placer.reserve(tx - 16, ty - 16, tx + 16, ty + 16)

    # Time-Phase Lines (ISV & BLOCKED_NO_GO)
    tpl_specs = []
    tpl_cnt = 0
    for t in ev_json.get("time_phase_lines", []):
        vid = str(t.get("vehicle_id", ""))
        st = str(t.get("status", ""))
        if vid not in ("M1301_ISV", "T_90M") and st != "BLOCKED_NO_GO":
            continue
        pts = t.get("pts_xy", [])
        if len(pts) < 2:
            continue
        is_blk = st == "BLOCKED_NO_GO"
        col = "#dc2626" if is_blk else ("#0284c7" if t.get("faction") == "BLUE" else "#b91c1c")
        spts = [utm_to_svg_win(p[0], p[1], window) for p in pts]
        parts.append(
            f'<polyline points="{_pts_svg_attr(spts)}" fill="none" stroke="{col}" '
            f'stroke-width="{"3.2" if is_blk else "2.4"}" {"stroke-dasharray=\"5,3\"" if is_blk else ""}/>'
        )
        if is_blk or (int(round(float(t.get("minutes_from_h0", 0)))) in (15, 30, 45) and tpl_cnt < 5):
            px, py = utm_to_svg_win(t["xy"][0], t["xy"][1], window)
            lbl = f"STOP {t['vehicle_short']}: NO-GO" if is_blk else f"{t['vehicle_short']} H+{int(round(float(t['minutes_from_h0'])))}m"
            tpl_specs.append((px, py, lbl, col, is_blk))
            tpl_cnt += 1

    # Place TAI pills (highest priority), Active NAI pills, and key TPL pills via LabelPlacer
    for tai in ev_json.get("tais", []):
        tx, ty = utm_to_svg_win(tai["xy"][0], tai["xy"][1], window)
        tai_lbl = str(tai["tai_id"]).replace("TAI_", "TAI ")
        fa_raw = str(tai.get("fires_asset", "")).strip()
        asset_lbl = "DS FA" if fa_raw.startswith("2-146") else (fa_raw.split()[0] if fa_raw else "Fires")
        lines = [f"{tai_lbl} ({tai['linked_dp']})", f"{tai['engagement_effect']}: {asset_lbl}"]
        bw, bh = _osym.pill_dims(lines, font_size=14.2, sub_font_size=13.0)
        parts.append(
            placer.place_pill(
                tx, ty, bw, bh,
                [(tx, ty - 56), (tx, ty + 56), (tx + bw * 0.5 + 34, ty), (tx - bw * 0.5 - 34, ty)],
                "#991b1b", "#991b1b", "rgba(255,241,242,0.96)", lines, font_size=14.2, sub_font_size=13.0, sub_col="#7f1d1d",
            )
        )

    for n in ev_json.get("active_nais", []):
        cx, cy = utm_to_svg_win(n["cx"], n["cy"], window)
        d_short = str(n.get("discrimination_type", "")).replace("CONFIRM_", "").replace("SHARED_DECISIVE", "SHARED").replace("DAY1_VS_ADAPTED", "DELTA")
        col = disc_col.get(str(n.get("discrimination_type", "")), "#b45309")
        lines = [f"{n['nai_code']} [{d_short}]", _smart_short_name(str(n.get("name", "")), max_len=24)]
        bw, bh = _osym.pill_dims(lines, font_size=13.8, sub_font_size=13.0)
        parts.append(
            placer.place_pill(
                cx, cy, bw, bh,
                [(cx, cy - 38), (cx, cy + 38), (cx + bw * 0.5 + 28, cy), (cx - bw * 0.5 - 28, cy)],
                col, "#0f172a", "rgba(255,255,255,0.94)", lines, font_size=13.8, sub_font_size=13.0, sub_col=col,
            )
        )

    for px, py, lbl, col, is_blk in tpl_specs:
        bw, bh = _osym.pill_dims([lbl], font_size=13.5)
        bg = "rgba(220,38,38,0.95)" if is_blk else "rgba(255,255,255,0.94)"
        tc = "#ffffff" if is_blk else col
        parts.append(
            placer.place_pill(
                px, py, bw, bh,
                [(px, py - 28), (px, py + 28), (px + bw * 0.5 + 24, py), (px - bw * 0.5 - 24, py)],
                col, tc, bg, [lbl], font_size=13.5,
            )
        )

    parts.append("</g>")
    parts.append('<g id="hud-pills-top-layer">')
    parts.append(placer.flush_pills())
    parts.append("</g>")

    if is_temporal:
        leg = _build_legend_html([
            ("e1", "Day-1 Ghost (Stale Baseline)", '<polygon points="18,3 25,9 18,15 11,9" fill="rgba(226,232,240,0.45)" stroke="#475569" stroke-width="1.4" stroke-dasharray="2,2" opacity="0.55"/>'),
            ("e2", "Day-2 Active + Shift Trail", '<line x1="2" y1="9" x2="14" y2="9" stroke="#6d28d9" stroke-width="2.0" stroke-dasharray="3,2"/><polygon points="24,3 31,9 24,15 17,9" fill="#ede9fe" stroke="#6d28d9" stroke-width="1.7"/>'),
            ("tpl", "ISV TPL vs BTR NO-GO", '<line x1="3" y1="6" x2="33" y2="6" stroke="#0284c7" stroke-width="2.0"/><line x1="3" y1="13" x2="33" y2="13" stroke="#dc2626" stroke-width="2.2" stroke-dasharray="3,2"/>'),
            ("tai", "TAI Kill Box (Fires)", '<circle cx="18" cy="9" r="6" fill="rgba(220,38,38,0.18)" stroke="#991b1b" stroke-width="1.6" stroke-dasharray="3,2"/>'),
        ])
    else:
        leg = _build_legend_html([
            ("e1", "ECOA 1 (Solid / Most Likely)", '<polygon points="18,3 25,9 18,15 11,9" fill="#dbeafe" stroke="#1d4ed8" stroke-width="1.7"/>'),
            ("e2", "ECOA 2 (Hatched Ghost / Branch)", '<polygon points="18,3 25,9 18,15 11,9" fill="rgba(245,243,255,0.45)" stroke="#7c3aed" stroke-width="1.5" stroke-dasharray="3,2" opacity="0.68"/>'),
            ("tpl", "ISV TPL vs BTR NO-GO", '<line x1="3" y1="6" x2="33" y2="6" stroke="#0284c7" stroke-width="2.0"/><line x1="3" y1="13" x2="33" y2="13" stroke="#dc2626" stroke-width="2.2" stroke-dasharray="3,2"/>'),
            ("tai", "TAI Kill Box (Fires)", '<circle cx="18" cy="9" r="6" fill="rgba(220,38,38,0.18)" stroke="#991b1b" stroke-width="1.6" stroke-dasharray="3,2"/>'),
        ])
    _ = ev_id
    return _enforce_min_svg_font("\n".join(parts), 12.8), leg
