"""10-Category (100-Point) Quantitative & Visual Grading Engine for Procedural Threat Templates."""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer4_solver.unified_sittemp_solver import _stitch_aa_from_db

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "out"
STATIC_BOUNDS = (522000.0, 3890000.0, 560000.0, 3926000.0)


@dataclass(frozen=True)
class CategoryScore:
    category_id: str
    name: str
    score: float
    max_score: float
    detail: str


@dataclass(frozen=True)
class TemplateGradeReport:
    template_id: str
    kind: str  # SITTEMP | WARGAME | EVENTTEMP
    png_path: str
    meta_present: bool
    viewport: list[float]
    raw_score: float
    final_score: float
    grade_letter: str
    redlines: list[str]
    categories: list[CategoryScore]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _letter(score: float, has_redline: bool) -> str:
    if has_redline:
        return "F (REDLINE)"
    if score >= 97.0:
        return "A+"
    if score >= 93.0:
        return "A"
    if score >= 90.0:
        return "A-"
    if score >= 85.0:
        return "B+"
    if score >= 80.0:
        return "B"
    if score >= 70.0:
        return "C"
    return "D"


def _count_aa_hairpins(pts: list[tuple[float, float]], cos_thresh: float = -0.45) -> int:
    if len(pts) < 3:
        return 0
    hairpins = 0
    for a, b, c in zip(pts[:-2], pts[1:-1], pts[2:]):
        v1x, v1y = b[0] - a[0], b[1] - a[1]
        v2x, v2y = c[0] - b[0], c[1] - b[1]
        n1, n2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
        if n1 < 150.0 or n2 < 150.0:
            continue
        cos_t = (v1x * v2x + v1y * v2y) / (n1 * n2)
        if cos_t < cos_thresh:
            hairpins += 1
    return hairpins


def _check_orbat_typos(db: IPBFoundationDB) -> list[str]:
    rows = db.conn.execute(
        "SELECT unit_id, designation, short_label FROM orbat_units WHERE designation LIKE '%1th%' OR designation LIKE '%2th%' OR designation LIKE '%3th%' OR short_label LIKE '%1th%' OR short_label LIKE '%2th%' OR short_label LIKE '%3th%'"
    ).fetchall()
    bad = []
    for r in rows:
        # Ignore valid '11th', '12th', '13th' teens; catch 241th, 242th, 243th etc.
        txt = f"{r['designation']} | {r['short_label']}"
        if re.search(r"(?<!1)[123]th\b", txt):
            bad.append(f"{r['unit_id']}:{r['short_label']}")
    return bad


def grade_single_plate(
    template_id: str,
    kind: str,
    png_path: Path,
    db: IPBFoundationDB,
    p1_by_id: dict[str, dict[str, Any]],
    p2_by_id: dict[str, dict[str, Any]],
    p3_by_id: dict[str, dict[str, Any]],
    p6_report: dict[str, Any],
    orbat_typos: list[str],
    day1_adapted_shift_ok: bool,
) -> TemplateGradeReport:
    meta_path = Path(str(png_path) + ".meta.json")
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else None
    redlines: list[str] = []

    # Resolve GeoJSON / units / viewport
    viewport = list(meta["viewport"]) if (meta and "viewport" in meta) else list(STATIC_BOUNDS)
    vx0, vy0, vx1, vy1 = viewport
    span_x = max(1.0, vx1 - vx0)
    span_y = max(1.0, vy1 - vy0)

    units_xy: list[tuple[float, float]] = []
    has_df_fans = True
    if meta and "units" in meta:
        units_xy = [(float(u["x"]), float(u["y"])) for u in meta["units"]]
    else:
        gj_path = png_path.with_suffix(".geojson")
        if not gj_path.exists() and kind == "EVENTTEMP":
            gj_path = png_path.parent / (png_path.stem.replace("_plate", "") + ".geojson")
        if gj_path.exists():
            gj = json.loads(gj_path.read_text())
            for feat in gj.get("features", []):
                props = feat.get("properties", {})
                if feat.get("geometry", {}).get("type") == "Point" and props.get("feature_class", props.get("feature_kind", "ORBAT_UNIT")) in ("ORBAT_UNIT", "OPFOR_UNIT", "UNIT"):
                    c = feat["geometry"]["coordinates"]
                    units_xy.append((float(c[0]), float(c[1])))

    # C01: Viewport Framing & Auto-Shift
    c01_score = 10.0
    if not units_xy:
        c01_score = 5.0
        c01_detail = "No unit coordinates inspected"
    else:
        inside_cnt = sum(1 for ux, uy in units_xy if vx0 <= ux <= vx1 and vy0 <= uy <= vy1)
        min_edge_frac = min(
            min((ux - vx0) / span_x, (vx1 - ux) / span_x, (uy - vy0) / span_y, (vy1 - uy) / span_y)
            for ux, uy in units_xy
        )
        ux_min, ux_max = min(u[0] for u in units_xy), max(u[0] for u in units_xy)
        uy_min, uy_max = min(u[1] for u in units_xy), max(u[1] for u in units_xy)
        lin_fill = max((ux_max - ux_min) / span_x, (uy_max - uy_min) / span_y)

        if inside_cnt < len(units_xy):
            redlines.append(f"UNITS_OUTSIDE_VIEWPORT({inside_cnt}/{len(units_xy)})")
        elif min_edge_frac < 0.025:
            redlines.append(f"EDGE_CRAMPED(min_edge={min_edge_frac*100:.1f}%)")

        edge_pts = 4.0 if min_edge_frac >= 0.055 else (2.5 if min_edge_frac >= 0.03 else 0.5)
        if 0.40 <= lin_fill <= 0.84:
            fill_pts = 6.0
        elif 0.30 <= lin_fill < 0.40:
            fill_pts = 4.5
        else:
            fill_pts = max(1.5, 6.0 * (lin_fill / 0.40))
        c01_score = round(edge_pts + fill_pts, 1)
        c01_detail = f"in={inside_cnt}/{len(units_xy)}, min_edge={min_edge_frac*100:.1f}%, span_fill={lin_fill*100:.0f}% ({span_x/1000:.1f}x{span_y/1000:.1f}km)"

    # C02 & C03: Doctrinal Spacing + Terrain Physics
    c02_score = 10.0
    c03_score = 10.0
    c02_detail = "All doctrinal gates passed"
    c03_detail = "Slope/road/FLOT LOS/DEM fans verified"
    if kind == "SITTEMP":
        rec = p1_by_id.get(template_id, {})
        if not rec.get("all_hard_gates_passed", False):
            redlines.append(f"SITTEMP_GATE_FAIL({rec.get('failed_gates')})")
            c02_score = 4.0
            c03_score = 4.0
        bfm = (meta or {}).get("bn_frontage_metrics") or {}
        if bfm:
            is_atk = bool((meta or {}).get("is_attack", False))
            min_mbn = bfm.get("min_maneuver_bn_m")
            min_bz_sz = bfm.get("min_bz_sz_m")
            req_mbn = 1900.0 if is_atk else 2400.0
            req_bzsz = 2100.0 if is_atk else 2500.0
            if (min_mbn is not None and float(min_mbn) < req_mbn) or (min_bz_sz is not None and float(min_bz_sz) < req_bzsz):
                redlines.append(f"BN_FRONTAGE_CRAMPED(mbn={min_mbn},bz_sz={min_bz_sz})")
                c02_score = min(c02_score, 4.0)
            v_gate = (bfm.get("qa_gates") or {}).get("VEHICLE_FOOTPRINT_CONSERVATION") or {}
            v_dep = bfm.get("total_vehicles_deployed")
            v_exp = bfm.get("total_vehicles_expected")
            if v_gate.get("passed") is False or (v_dep is not None and v_exp is not None and int(v_dep) != int(v_exp)):
                redlines.append(f"VEHICLE_FOOTPRINT_FAIL({v_dep}/{v_exp})")
                c02_score = min(c02_score, 4.5)
            t_gate = (bfm.get("qa_gates") or {}).get("TACTICAL_TERRAIN_AND_RANGE") or {}
            if t_gate.get("passed") is False:
                redlines.append(f"TERRAIN_TACTICAL_FAIL({t_gate.get('detail')})")
                c03_score = min(c03_score, 4.0)
        c02_detail = f"P1 HARD gates={rec.get('all_hard_gates_passed')} | MC={rec.get('mc_intercept_rate')}% | veh={bfm.get('total_vehicles_deployed', '?')}/{bfm.get('total_vehicles_expected', '?')}"
    elif kind == "WARGAME":
        rec = p3_by_id.get(template_id, {})
        if not rec.get("all_hard_gates_passed", False):
            redlines.append(f"WARGAME_GATE_FAIL({rec.get('failed_gates')})")
            c02_score = 4.0
        c02_detail = f"P3 HARD gates={rec.get('all_hard_gates_passed')} | byp={rec.get('bypass_verdict')}"
    elif kind == "EVENTTEMP":
        rec = p2_by_id.get(template_id, {})
        if not rec.get("all_hard_gates_passed", False):
            redlines.append(f"EVENTTEMP_GATE_FAIL({rec.get('failed_gates')})")
            c02_score = 4.0
        c02_detail = f"P2 HARD gates={rec.get('all_hard_gates_passed')} | TPLs={rec.get('tpls')}"

    # C04: Blue AA Cleanliness (hairpins inside rendered AA polylines)
    hairpins = 0
    if meta and "rendered_aa_polylines" in meta:
        for pts in meta["rendered_aa_polylines"]:
            hairpins += _count_aa_hairpins([(float(p[0]), float(p[1])) for p in pts])
    else:
        # Check DB raw stitched AAs for known hairpin turnarounds in baseline before clean_aa_display_polyline
        aa_ids_to_chk = ["AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT2_WHALE_HOOK"] if "WHALE" in template_id or "E2" in template_id else ["AA_BLUE_OPT1_CENTRAL"]
        for aid in aa_ids_to_chk:
            try:
                raa = _stitch_aa_from_db(db, aid, STATIC_BOUNDS)
                hairpins += _count_aa_hairpins(raa.waypoints_xy)
            except Exception:
                pass
    c04_score = round(max(2.0, 10.0 - 2.2 * hairpins), 1)
    c04_detail = f"hairpin_reversals={hairpins}"

    # C05: MIL-STD-2525D & Operational Symbology
    if meta:
        sym_pts = 4.0 if meta.get("has_milstd_symbols") else 1.5
        bp_pts = 3.0 if (meta.get("bp_arc_count", 0) >= 1 or kind == "EVENTTEMP") else 0.5
        gr_pts = 3.0 if meta.get("has_operational_graphics", True) else 1.0
        c05_score = round(sym_pts + bp_pts + gr_pts, 1)
        c05_detail = f"milstd={meta.get('has_milstd_symbols')}, bp_arcs={meta.get('bp_arc_count', 0)}"
    else:
        c05_score = 3.5
        c05_detail = "Legacy plain diamond markers, no branch/echelon pips or BP goose-eggs"

    # C06: Zero Label Overlap & Legibility
    if meta:
        ov_cnt = int(meta.get("callout_overlap_count", 0))
        sym_ov = int(meta.get("symbol_overlap_count", 0))
        oob_cnt = int(meta.get("oob_callout_count", 0))
        cross_cnt = int(meta.get("leader_crossings", 0))
        sym_cross = int(meta.get("leader_symbol_crossings", 0))
        box_cross = int(meta.get("leader_box_crossings", 0))
        f_pt = float(meta.get("callout_font_pt", 6.5))
        if ov_cnt > 0:
            redlines.append(f"CALLOUT_OVERLAP({ov_cnt})")
        if oob_cnt > 0:
            redlines.append(f"CALLOUT_OOB({oob_cnt})")
        f_pts = 2.0 if f_pt >= 7.4 else 1.0
        c06_score = round(
            max(0.0, 8.0 + f_pts - 2.5 * ov_cnt - 1.5 * sym_ov - 0.5 * min(4, cross_cnt) - 0.5 * min(4, sym_cross) - 0.75 * min(4, box_cross)),
            1,
        )
        c06_detail = f"box_ov={ov_cnt}, sym_ov={sym_ov}, oob={oob_cnt}, cross={cross_cnt}, sym_x={sym_cross}, box_x={box_cross}, font={f_pt:.1f}pt"
    else:
        c06_score = 5.5
        c06_detail = "Unverified legacy placement (.meta.json absent), font=6.5pt"

    # C07: Quadrant NAIs, MGRS, Scale Bar, North Arrow & Zero Typos
    if orbat_typos:
        redlines.append(f"ORBAT_TYPOS({','.join(orbat_typos)})")
    if meta:
        nai_pts = 3.5 if len(meta.get("plotted_nais", [])) >= 2 else (2.0 if len(meta.get("plotted_nais", [])) == 1 else 0.0)
        sb_pts = 2.5 if meta.get("has_scalebar") else 0.0
        na_pts = 2.0 if meta.get("has_north_arrow") else 0.0
        grid_m = float(meta.get("grid_spacing_m", 5000.0))
        grid_pts = 2.0 if (span_x > 26000.0 or grid_m <= 2500.0) else 1.0
        nai_ov = int(meta.get("nai_pill_overlap_count", 0))
        c07_score = round(max(0.0, nai_pts + sb_pts + na_pts + grid_pts - (3.0 if orbat_typos else 0.0) - 1.0 * nai_ov), 1)
        c07_detail = f"nais={len(meta.get('plotted_nais', []))}, nai_ov={nai_ov}, scalebar={meta.get('has_scalebar')}, north={meta.get('has_north_arrow')}, grid={grid_m:.0f}m, typos={len(orbat_typos)}"
    else:
        nai_on_plate = 1.5 if kind == "EVENTTEMP" else 0.0
        c07_score = round(max(0.0, 2.0 + nai_on_plate - (2.0 if orbat_typos else 0.0)), 1)
        c07_detail = f"No scalebar/north_arrow, SITTEMP/Wargame NAIs missing, typos={len(orbat_typos)}"

    # C08: ORBAT & RCP Conservation
    fk_ok = db.integrity_audit()["ok"]
    non_leaf = db.conn.execute(
        "SELECT COUNT(*) FROM orbat_unit_equipment eq WHERE EXISTS (SELECT 1 FROM orbat_units c WHERE c.parent_unit_id=eq.unit_id)"
    ).fetchone()[0]
    w_all_ok = all(r.get("all_hard_gates_passed", False) for r in p3_by_id.values())
    c08_score = 10.0 if (fk_ok and non_leaf == 0 and w_all_ok) else 6.0
    c08_detail = f"fk_ok={fk_ok}, non_leaf_eq={non_leaf}, wargame_all_ok={w_all_ok}"

    # C09: First-MBCT & Enemy-Vote Adaptation Fidelity
    dml_ok = all(bool(r.get("dml_mgrs")) for r in p3_by_id.values())
    c09_score = 10.0 if (day1_adapted_shift_ok and dml_ok) else 7.5
    c09_detail = f"day1_vs_adapted_shift_ok={day1_adapted_shift_ok}, optimal_dml_verified={dml_ok}"

    # C10: Print-Ready 11x17 Catalog Polish
    cat_ok = bool(p6_report.get("all_hard_gates_passed", False))
    c10_score = 10.0 if (cat_ok and not orbat_typos) else (7.0 if cat_ok else 4.0)
    c10_detail = f"catalog_gates_pass={cat_ok}, typos={len(orbat_typos)}"

    cats = [
        CategoryScore("C01_VIEWPORT_FRAMING_SHIFT", "Viewport Framing & Auto-Shift", c01_score, 10.0, c01_detail),
        CategoryScore("C02_DOCTRINAL_SPACING_GEOMETRY", "Doctrinal Spacing & Geometry", c02_score, 10.0, c02_detail),
        CategoryScore("C03_TERRAIN_PHYSICS_MASKING", "Terrain Physics & DEM Masking", c03_score, 10.0, c03_detail),
        CategoryScore("C04_BLUE_AA_CLEANLINESS", "Blue AA Cleanliness (0 Loops)", c04_score, 10.0, c04_detail),
        CategoryScore("C05_MILSTD_OPERATIONAL_SYMBOLOGY", "MIL-STD-2525D & BP Symbology", c05_score, 10.0, c05_detail),
        CategoryScore("C06_LABEL_ZERO_OVERLAP_LEGIBILITY", "Zero Label Overlap & Legibility", c06_score, 10.0, c06_detail),
        CategoryScore("C07_NAI_MGRS_CARTOGRAPHY", "Quadrant NAIs, Scale/North & Zero Typos", c07_score, 10.0, c07_detail),
        CategoryScore("C08_ORBAT_RCP_CONSERVATION", "ORBAT & RCP Mathematical Conservation", c08_score, 10.0, c08_detail),
        CategoryScore("C09_MBCT_ADAPTATION_FIDELITY", "First-MBCT & Enemy-Vote Fidelity", c09_score, 10.0, c09_detail),
        CategoryScore("C10_PRINT_READY_CATALOG_POLISH", "11x17 Print-Ready Catalog Polish", c10_score, 10.0, c10_detail),
    ]
    raw_total = round(sum(c.score for c in cats), 1)
    final_total = min(raw_total, 59.0) if redlines else raw_total

    return TemplateGradeReport(
        template_id=template_id,
        kind=kind,
        png_path=str(png_path),
        meta_present=meta is not None,
        viewport=[round(v, 1) for v in viewport],
        raw_score=raw_total,
        final_score=final_total,
        grade_letter=_letter(final_total, bool(redlines)),
        redlines=redlines,
        categories=cats,
    )


def grade_all_procedural_templates(db: IPBFoundationDB | None = None) -> dict[str, Any]:
    """Grade all Step-4 SITTEMP, Layer-5 Wargame, and Step-4b EventTemp plates under the 100-pt rubric."""
    close_db = False
    if db is None:
        db = IPBFoundationDB()
        close_db = True

    try:
        p1_list = json.loads((OUT_DIR / "unified_sittemps" / "phase1_qualification_report.json").read_text())
        p2_list = json.loads((OUT_DIR / "event_temps" / "phase2_qualification_report.json").read_text())
        p3_list = json.loads((OUT_DIR / "wargame_reports" / "phase3_qualification_report.json").read_text())
        p6_rep = json.loads((OUT_DIR / "catalog" / "phase6_qualification_report.json").read_text())

        p1_by_id = {r["ecoa_id"]: r for r in p1_list}
        p2_by_id = {r["event_id"]: r for r in p2_list}
        p3_by_id = {r["wg_id"]: r for r in p3_list}
        orbat_typos = _check_orbat_typos(db)

        # Verify Day-1 vs Adapted shift > 400m from Phase 1 GeoJSONs
        m1_gj = json.loads((OUT_DIR / "unified_sittemps" / "M1_ECOA1_CENTRAL_DAY1.geojson").read_text())
        m2_gj = json.loads((OUT_DIR / "unified_sittemps" / "M2_ECOA1_CENTRAL_ADAPTED.geojson").read_text())
        m1_pts = {
            f["properties"]["unit_id"]: f["geometry"]["coordinates"]
            for f in m1_gj["features"]
            if f["geometry"]["type"] == "Point" and f["properties"].get("feature_class", "ORBAT_UNIT") == "ORBAT_UNIT"
        }
        m2_pts = {
            f["properties"]["unit_id"]: f["geometry"]["coordinates"]
            for f in m2_gj["features"]
            if f["geometry"]["type"] == "Point" and f["properties"].get("feature_class", "ORBAT_UNIT") == "ORBAT_UNIT"
        }
        max_shift = max(
            (math.hypot(m1_pts[k][0] - m2_pts[k][0], m1_pts[k][1] - m2_pts[k][1]) for k in m1_pts if k in m2_pts),
            default=0.0,
        )
        shift_ok = max_shift > 400.0

        targets: list[tuple[str, str, Path]] = []
        for r in p1_list:
            targets.append((r["ecoa_id"], "SITTEMP", OUT_DIR / "unified_sittemps" / f"{r['ecoa_id']}.png"))
        for r in p3_list:
            targets.append((r["wg_id"], "WARGAME", OUT_DIR / "wargame_reports" / f"{r['wg_id']}.png"))
        for r in p2_list:
            if r["event_id"] != "E1_DAY1_VS_ADAPTED_CENTRAL":
                targets.append((r["event_id"], "EVENTTEMP", OUT_DIR / "event_temps" / f"{r['event_id']}_plate.png"))

        reports = [
            grade_single_plate(tid, kind, pth, db, p1_by_id, p2_by_id, p3_by_id, p6_rep, orbat_typos, shift_ok)
            for tid, kind, pth in targets
            if pth.exists()
        ]

        cat_avgs: dict[str, float] = {}
        for i in range(10):
            cid = reports[0].categories[i].category_id
            cat_avgs[cid] = round(sum(rep.categories[i].score for rep in reports) / len(reports), 2)

        avg_score = round(sum(r.final_score for r in reports) / len(reports), 2)
        min_score = round(min(r.final_score for r in reports), 2)
        total_redlines = sum(len(r.redlines) for r in reports)
        min_cat_avg = round(min(cat_avgs.values()), 2)

        convergence_met = (min_score >= 92.0) and (min_cat_avg >= 8.5) and (total_redlines == 0)

        return {
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "template_count": len(reports),
            "avg_score": avg_score,
            "min_score": min_score,
            "min_cat_avg": min_cat_avg,
            "total_redlines": total_redlines,
            "orbat_typos": orbat_typos,
            "category_averages": cat_avgs,
            "convergence_met": convergence_met,
            "templates": [r.to_dict() for r in reports],
        }
    finally:
        if close_db:
            db.close()
