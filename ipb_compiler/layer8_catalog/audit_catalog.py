"""Automated double-check-qa + pymupdf 52-Page (26 Duplex Sheet) 11x17 Catalog Auditor."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import pymupdf

from ipb_compiler.foundation_db.repository import DEFAULT_DB_PATH

LEGACY_DIR = Path(__import__("os").environ.get("NTC_CATALOG_LEGACY_DIR", "data/legacy_catalog"))
LEGACY_PDFS = (
    "81st_MBCT_NTC_1to50k_Threat_Catalog_MECH_APC_11x17.pdf",
    "81st_MBCT_NTC_1to50k_Threat_Catalog_MECH_IFV_11x17.pdf",
    "81st_MBCT_NTC_1to50k_Threat_Catalog_MTZD_11x17.pdf",
    "81st_MBCT_NTC_1to50k_Threat_Catalog_TANK_11x17.pdf",
)

EXPECTED_PAGES = 56
EXPECTED_OVERLAYS = 15

QA_RASTER_PAGES: tuple[tuple[int, str], ...] = (
    (1, "catalog_p01_cover.png"),
    (3, "catalog_p03_doctemp_oom_front.png"),
    (4, "catalog_p04_doctemp_oom_back.png"),
    (5, "catalog_p05_doctemp_area_def_front.png"),
    (6, "catalog_p06_doctemp_area_def_back.png"),
    (7, "catalog_p07_doctemp_seczone_front.png"),
    (8, "catalog_p08_doctemp_seczone_back.png"),
    (9, "catalog_p09_doctemp_maneuver_def_front.png"),
    (10, "catalog_p10_doctemp_maneuver_def_back.png"),
    (11, "catalog_p11_doctemp_integrated_atk_front.png"),
    (12, "catalog_p12_doctemp_integrated_atk_back.png"),
    (13, "catalog_p13_doctemp_dispersed_atk_front.png"),
    (14, "catalog_p14_doctemp_dispersed_atk_back.png"),
    (15, "catalog_p15_mobility_lidar.png"),
    (16, "catalog_p16_5doors_bowls.png"),
    (19, "catalog_p19_north_march_map.png"),
    (20, "catalog_p20_column_rulers_matrix.png"),
    (21, "catalog_p21_gate_accordion_strip.png"),
    (22, "catalog_p22_dual_marey_full.png"),
    (23, "catalog_p23_tpl_t0_full.png"),
    (24, "catalog_p24_tpl_t1_full.png"),
    (25, "catalog_p25_tpl_t2_full.png"),
    (26, "catalog_p26_tpl_t3_full.png"),
    (27, "catalog_p27_e2_100k.png"),
    (31, "catalog_p31_m3_50k.png"),
    (33, "catalog_p33_s1_50k.png"),
    (35, "catalog_p35_w2_100k.png"),
    (39, "catalog_p39_e1_100k.png"),
    (41, "catalog_p41_w3_100k.png"),
    (43, "catalog_p43_m2_50k.png"),
    (44, "catalog_p44_m2_playbook.png"),
    (45, "catalog_p45_e3_100k.png"),
    (49, "catalog_p49_w5_100k.png"),
    (53, "catalog_p53_w4_100k.png"),
    (55, "catalog_p55_l1_50k.png"),
    (56, "catalog_p56_l1_playbook.png"),
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def audit_compiled_catalog(
    html_path: str | Path,
    pdf_path: str | Path,
    published_pdf_path: str | Path | None = None,
    qa_png_dir: str | Path | None = None,
    expected_db_sha256: str | None = None,
) -> dict[str, Any]:
    """Run all 8 HARD Phase 6 QA gates on compiled 11x17 catalog HTML and PDF."""
    hp = Path(html_path)
    pp = Path(pdf_path)
    html_text = hp.read_text(encoding="utf-8")

    gates: list[dict[str, Any]] = []

    # 1. HTML_DOM_AND_ASSET_CLEAN
    open_divs = len(re.findall(r"<div[\s>]", html_text, re.IGNORECASE))
    close_divs = len(re.findall(r"</div>", html_text, re.IGNORECASE))
    open_tbls = len(re.findall(r"<table[\s>]", html_text, re.IGNORECASE))
    close_tbls = len(re.findall(r"</table>", html_text, re.IGNORECASE))
    section_pages = len(re.findall(r'<section class="catalog-page\b', html_text))
    has_par_none = ('preserveAspectRatio="none"' in html_text) or ("preserveAspectRatio='none'" in html_text)
    file_uris = re.findall(r'src="(file://[^"]+)"', html_text)
    missing_assets = [u for u in file_uris if not Path(unquote(urlparse(u).path)).exists()]
    overlay_cnt = len(re.findall(r'<svg class="tactical-overlay"', html_text))
    ok_dom = (
        open_divs == close_divs
        and open_tbls == close_tbls
        and section_pages == EXPECTED_PAGES
        and overlay_cnt == EXPECTED_OVERLAYS
        and (not has_par_none)
        and len(missing_assets) == 0
    )
    gates.append({
        "gate_id": "HTML_DOM_AND_ASSET_CLEAN",
        "passed": ok_dom,
        "metric": f"divs={open_divs}/{close_divs}, tbls={open_tbls}/{close_tbls}, pages={section_pages}, overlays={overlay_cnt}, missing={len(missing_assets)}",
    })

    # 2. CSS_FONT_FLOOR_GE_8PT
    style_m = re.search(r"<style>(.*?)</style>", html_text, flags=re.DOTALL)
    css_block = style_m.group(1) if style_m else ""
    pt_vals = [float(x) for x in re.findall(r"font-size:\s*([0-9.]+)\s*pt", css_block)]
    px_vals = [float(x) for x in re.findall(r"font-size:\s*([0-9.]+)\s*px", css_block)]
    min_pt = min(pt_vals) if pt_vals else 9.0
    min_px = min(px_vals) if px_vals else 12.0
    ok_font = (min_pt >= 8.0) and (min_px >= 11.0)
    gates.append({
        "gate_id": "CSS_FONT_FLOOR_GE_8PT",
        "passed": ok_font,
        "metric": f"min_pt={min_pt:.1f}pt, min_px={min_px:.1f}px",
    })

    # 3. PDF_EXACT_44_TABLOID_PAGES & 4. ZERO_FOOTER_CLIPPING_AND_BLANK_PAGES
    doc = pymupdf.open(str(pp))
    try:
        n_pages = len(doc)
        bad_dims: list[str] = []
        clipped_or_blank: list[str] = []
        max_y1_seen = 0.0
        min_rendered_pt = float("inf")
        sub7_count = 0
        worst_sample = "none"
        for idx, page in enumerate(doc, start=1):
            rect = page.rect
            if abs(rect.width - 1224.0) > 2.5 or abs(rect.height - 792.0) > 2.5:
                bad_dims.append(f"p{idx}:{rect.width:.1f}x{rect.height:.1f}")
            blocks = page.get_text("blocks")
            txt = page.get_text("text")
            if not blocks or f"PAGE {idx:02d} OF {n_pages}" not in txt:
                clipped_or_blank.append(f"p{idx}_missing_footer_or_text")
            else:
                pg_max_y1 = max(float(b[3]) for b in blocks if str(b[4]).strip())
                max_y1_seen = max(max_y1_seen, pg_max_y1)
                if pg_max_y1 > 784.0:
                    clipped_or_blank.append(f"p{idx}_y1={pg_max_y1:.1f}")
            pdict = page.get_text("dict")
            for b in pdict.get("blocks", []):
                for line in b.get("lines", []):
                    for sp in line.get("spans", []):
                        st = str(sp.get("text", "")).strip()
                        if not st:
                            continue
                        sz = float(sp.get("size", 0.0))
                        if sz < min_rendered_pt:
                            min_rendered_pt = sz
                            worst_sample = f"P{idx:02d}:{sz:.2f}pt:{st[:24]!r}"
                        if sz <= 7.0:
                            sub7_count += 1

        if min_rendered_pt == float("inf"):
            min_rendered_pt = 0.0

        ok_dims = n_pages == EXPECTED_PAGES and len(bad_dims) == 0
        ok_footer = n_pages == EXPECTED_PAGES and len(clipped_or_blank) == 0
        gates.append({
            "gate_id": f"PDF_EXACT_{EXPECTED_PAGES}_TABLOID_PAGES",
            "passed": ok_dims,
            "metric": f"pages={n_pages}, bad_dims={bad_dims}",
        })
        gates.append({
            "gate_id": "ZERO_FOOTER_CLIPPING_AND_BLANK_PAGES",
            "passed": ok_footer,
            "metric": f"max_y1={max_y1_seen:.1f}pt/792pt, issues={clipped_or_blank}",
        })
        gates.append({
            "gate_id": "PDF_RENDERED_FONT_FLOOR_GT_7PT",
            "passed": (min_rendered_pt > 7.0 and sub7_count == 0),
            "metric": f"min_rendered_pt={min_rendered_pt:.2f}pt, sub7_spans={sub7_count}, worst={worst_sample}",
        })

        # 6. FULL_PAGE_VECTOR_DOCTEMP_FLOOR (Laminated Fronts P03/P05/P07/P09/P11/P13 + ORBAT Backs P04/P06/P08/P10/P12/P14)
        doctemp_front_pages = (3, 5, 7, 9, 11, 13)
        doctemp_back_pages = (4, 6, 8, 10, 12, 14)
        dt_audit: dict[str, dict[str, Any]] = {}
        dt_fail_reasons: list[str] = []
        dt_summaries: list[str] = []
        for pno in range(3, 15):
            if pno > n_pages:
                dt_fail_reasons.append(f"P{pno:02d}_missing")
                continue
            is_front = pno in doctemp_front_pages
            pg = doc[pno - 1]
            pdict = pg.get_text("dict")
            blocks = pg.get_text("blocks")
            pg_max_y1 = max((float(b[3]) for b in blocks if str(b[4]).strip()), default=0.0)
            span_cnt = 0
            svg_span_cnt = 0
            pg_min_pt = float("inf")
            svg_min_pt = float("inf")
            pg_worst = ""
            for b in pdict.get("blocks", []):
                for line in b.get("lines", []):
                    for sp in line.get("spans", []):
                        st = str(sp.get("text", "")).strip()
                        if not st:
                            continue
                        span_cnt += 1
                        sz = float(sp.get("size", 0.0))
                        y0 = float((sp.get("bbox") or (0.0, 0.0, 0.0, 0.0))[1])
                        if 52.0 <= y0 <= 742.0:
                            svg_span_cnt += 1
                            if sz < svg_min_pt:
                                svg_min_pt = sz
                        if sz < pg_min_pt:
                            pg_min_pt = sz
                            pg_worst = st[:24]
            if pg_min_pt == float("inf"):
                pg_min_pt = 0.0
            if svg_min_pt == float("inf"):
                svg_min_pt = 0.0
            large_raster_cnt = 0
            for img_info in pg.get_images(full=True):
                xref = img_info[0]
                for ir in pg.get_image_rects(xref):
                    if float(ir.width) > 400.0:
                        large_raster_cnt += 1
            if is_front:
                pg_ok = (
                    (span_cnt >= 40)
                    and (svg_span_cnt >= 40)
                    and (large_raster_cnt == 0)
                    and (pg_min_pt >= 8.0)
                    and (svg_min_pt >= 9.0)
                    and (pg_max_y1 <= 781.5)
                )
                dt_summaries.append(f"P{pno:02d}[F]:{svg_span_cnt}svg/{svg_min_pt:.2f}pt/r={large_raster_cnt}")
            else:
                pg_ok = (
                    (span_cnt >= 100)
                    and (large_raster_cnt == 0)
                    and (pg_min_pt >= 8.0)
                    and (pg_max_y1 <= 781.5)
                )
                dt_summaries.append(f"P{pno:02d}[B]:{span_cnt}sp/{pg_min_pt:.2f}pt/y1={pg_max_y1:.1f}")
            dt_audit[f"P{pno:02d}"] = {
                "role": "FRONT" if is_front else "BACK",
                "spans": span_cnt,
                "svg_spans": svg_span_cnt,
                "large_rasters": large_raster_cnt,
                "min_pt": round(pg_min_pt, 2),
                "svg_min_pt": round(svg_min_pt, 2),
                "max_y1": round(pg_max_y1, 1),
                "worst_text": pg_worst,
                "passed": pg_ok,
            }
            if not pg_ok:
                dt_fail_reasons.append(
                    f"P{pno:02d}({'F' if is_front else 'B'},spans={span_cnt},svg={svg_span_cnt},min={pg_min_pt:.2f}pt,svg_min={svg_min_pt:.2f}pt,y1={pg_max_y1:.1f},r={large_raster_cnt},worst={pg_worst!r})"
                )
        gates.append({
            "gate_id": "FULL_PAGE_VECTOR_DOCTEMP_FLOOR",
            "passed": len(dt_fail_reasons) == 0,
            "metric": "; ".join(dt_summaries) + (f" | FAIL={dt_fail_reasons}" if dt_fail_reasons else ""),
        })

        # 7. OPTICAL_PAGE_RASTER_COMPLETE
        raster_dir = Path(qa_png_dir) if qa_png_dir else (pp.parent / "qa_pages")
        raster_dir.mkdir(parents=True, exist_ok=True)
        raster_files: dict[str, str] = {}
        raster_sizes: dict[str, int] = {}
        for pno, fname in QA_RASTER_PAGES:
            if pno <= n_pages:
                pix = doc[pno - 1].get_pixmap(dpi=120, alpha=False)
                out_png = raster_dir / fname
                pix.save(str(out_png))
                raster_files[fname] = str(out_png)
                raster_sizes[fname] = out_png.stat().st_size
        ok_raster = len(raster_sizes) == len(QA_RASTER_PAGES) and all(sz > 40000 for sz in raster_sizes.values())
    finally:
        doc.close()

    # 5. DB_PARITY_AND_NON_DESTRUCTIVE_PUBLISH
    cur_db_sha = _sha256(DEFAULT_DB_PATH)
    pdf_sha = _sha256(pp)
    pub_ok = True
    if published_pdf_path is not None:
        pub_p = Path(published_pdf_path)
        pub_ok = pub_p.exists() and (_sha256(pub_p) == pdf_sha)
    legacy_intact = all((LEGACY_DIR / name).exists() for name in LEGACY_PDFS)
    sha_ok = (expected_db_sha256 is None) or (cur_db_sha == expected_db_sha256)
    ok_pub = pub_ok and legacy_intact and sha_ok
    gates.append({
        "gate_id": "DB_PARITY_AND_NON_DESTRUCTIVE_PUBLISH",
        "passed": ok_pub,
        "metric": f"pub_match={pub_ok}, legacy_4_intact={legacy_intact}, db_sha_unchanged={sha_ok}",
    })

    gates.append({
        "gate_id": "OPTICAL_PAGE_RASTER_COMPLETE",
        "passed": ok_raster,
        "metric": f"rasters={len(raster_sizes)}/{len(QA_RASTER_PAGES)}, min_kb={min(raster_sizes.values()) // 1024 if raster_sizes else 0}",
    })

    return {
        "all_hard_gates_passed": all(g["passed"] for g in gates),
        "qa_gates": gates,
        "doctemp_vector_audit": dt_audit,
        "pdf_size_bytes": pp.stat().st_size,
        "pdf_sha256": pdf_sha,
        "foundation_db_sha256": cur_db_sha,
        "raster_files": raster_files,
        "raster_sizes": raster_sizes,
    }
