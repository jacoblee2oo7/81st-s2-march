"""Phase 6 DB-Compiled 52-Page (26 Duplex Sheet) 11x17 Hybrid 1:50k/1:100k Printable Catalog."""

from __future__ import annotations

import hashlib
import html
import json
import math
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import pymupdf

from ipb_compiler.foundation_db.repository import DEFAULT_DB_PATH, IPBFoundationDB
from ipb_compiler.layer8_catalog.backpage_insights import (
    _fmt_h_min,
    _march_stat_at_t,
    human_aa_label,
    human_dp_label,
    human_edge_badge,
    human_force_ratio,
    human_mobility_class,
    human_pillar_name,
    human_ratio_label,
    human_role_name,
    human_tai_text,
    render_cmbs_bounding_line_html,
    render_cmbs_micro_iv_trp_bar_html,
    render_e1_hptl_so_what_right_html,
    render_e1_so_what_left_html,
    render_e3_hptl_so_what_right_html,
    render_e3_so_what_left_html,
    render_eventtemp_task_purpose_html,
    render_exposure_drop_bar_html,
    render_hourly_dedicated_page_html,
    render_l1_ifv_overmatch_right_html,
    render_m3_guard_audit_html,
    render_p02_mbct_so_what_html,
    render_p02_metrics_guide_html,
    render_p04_btg_variant_matrix_html,
    render_p04_lidar_vrm_summary_html,
    render_p04_saddle_so_what_html,
    render_p05_bn_daily_matrix_html,
    render_p05_btg_daily_panel_html,
    render_p07_northern_march_right_html,
    render_p08_w1_killchain_right_html,
    render_p08_w1_so_what_left_html,
    render_p09_dual_marey_full_html,
    render_p10_5doors_bowls_right_html,
    render_p10_w2_pillar_so_what_html,
    render_p12_m2_vote_so_what_html,
    render_p14_counterfire_right_html,
    render_p14_w3_so_what_left_html,
    render_p18_e2_so_what_left_html,
    render_p18_hptl_so_what_right_html,
    render_p24_e3_branch_right_html,
    render_p24_w5_so_what_left_html,
    render_p26_campaign_lessons_html,
    render_p36_campaign_task_purpose_html,
    render_s1_whale_shift_so_what_html,
    render_sittemp_bottom_so_what_html,
    render_slant_bar_html,
    render_tempo_reaction_line_html,
    render_tug_bar_html,
    render_w2_playbook_left_html,
    render_w2_playbook_right_html,
    render_w4_playbook_left_html,
    render_w4_playbook_right_html,
    render_wargame_task_purpose_html,
)
from ipb_compiler.layer8_catalog.catalog_diagrams import (
    clean_active_qty as _clean_active_qty,
    milstd_icon_for_unit,
    render_collar_mini_orbat_html,
    render_cover_story_flow_52p_html,
    render_fullpage_vector_doctemp_html,
    render_p12_v14_column_rulers_html,
    render_p13_v14_gate_accordion_html,
    render_print_event_matrix_html,
    render_print_orbat_html,
    render_print_threattemp_html,
)
from ipb_compiler.layer8_catalog.doctemp_backcards import (
    DOCTEMP_BACKCARD_CSS,
    render_p04_back_order_of_march,
    render_p06_back_area_defense,
    render_p08_back_seczone,
    render_p10_back_maneuver_defense,
    render_p12_back_integrated_attack,
    render_p14_back_dispersed_attack,
)
from ipb_compiler.layer8_catalog.protractor_baseplates import (
    LOCATOR_BOUNDS,
    compute_snapped_protractor_window,
    render_ntc_locator_baseplate,
    render_protractor_baseplate,
)
from ipb_compiler.layer8_catalog.task_purpose_engine import build_company_task_purpose_html
from ipb_compiler.layer8_catalog.vector_overlay_bridge import (
    compile_eventtemp_overlay_svg,
    compile_sittemp_overlay_svg,
    compile_wargame_overlay_svg,
    summarize_sittemp_micro_iv_and_trps,
)

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "out"
CATALOG_OUT_DIR = OUT_DIR / "catalog"
BASEPLATES_CACHE_DIR = CATALOG_OUT_DIR / "baseplates"
PUBLISHED_PDF_PATH = (
    Path(__import__("os").environ.get("NTC_CATALOG_LEGACY_DIR", "data/legacy_catalog"))
    / "NTC_81st_MBCT_Threat_Template_Catalog_11x17_DB_COMPILED.pdf"
)
LEGACY_ASSETS_DIR = Path(__import__("os").environ.get("NTC_CATALOG_LEGACY_DIR", "data/legacy_catalog")) / "assets"
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _img_uri(img_path: Path) -> str:
    if not img_path.exists():
        raise FileNotFoundError(f"Catalog asset missing: {img_path}")
    return img_path.resolve().as_uri()


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _embed_svg(svg_path: Path, max_h_mm: float | None = None) -> str:
    raw = svg_path.read_text(encoding="utf-8")
    raw = raw.replace('preserveAspectRatio="none"', 'preserveAspectRatio="xMidYMid meet"')
    raw = re.sub(r"<\?xml[^?]*\?>\s*", "", raw)

    def _fix_svg_tag(m: re.Match[str]) -> str:
        tag = m.group(0)
        tag = re.sub(r'\swidth="[^"]*"', "", tag)
        tag = re.sub(r'\sheight="[^"]*"', "", tag)
        if "preserveAspectRatio=" not in tag:
            tag = tag[:-1] + ' preserveAspectRatio="xMidYMid meet">'
        style_h = f" max-height:{max_h_mm}mm;" if max_h_mm else ""
        return tag[:-1] + f' width="100%" height="100%" style="display:block;{style_h}">'

    return re.sub(r"<svg\b[^>]*>", _fix_svg_tag, raw, count=1)


def _ensure_northern_march_plates() -> dict[str, Path]:
    """Crop ultra-crisp 250-DPI PNG plates from the Northern Approach March PDF for Sheet 4 (P07-P08)."""
    src_pdf = OUT_DIR / "wargame_reports" / "OPFOR_Northern_Approach_March_Event_Template_11x17.pdf"
    if not src_pdf.exists():
        raise FileNotFoundError(
            f"Northern Approach March source PDF missing: {src_pdf}. "
            "Run scripts/render_northern_march_pdf.py first."
        )
    BASEPLATES_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    specs: dict[str, tuple[int, pymupdf.Rect, Path]] = {
        "map": (0, pymupdf.Rect(25.5, 97.5, 596.5, 748.5), BASEPLATES_CACHE_DIR / "p07_northern_march_map.png"),
        "rulers": (1, pymupdf.Rect(25.5, 98.0, 1198.5, 316.5), BASEPLATES_CACHE_DIR / "p08_column_rulers.png"),
        "marey": (1, pymupdf.Rect(25.5, 349.0, 1060.0, 748.5), BASEPLATES_CACHE_DIR / "p08_dual_marey.png"),
    }
    src_mtime = src_pdf.stat().st_mtime
    need_render = any((not p.exists()) or (src_mtime > p.stat().st_mtime) for _, _, p in specs.values())
    if need_render:
        doc = pymupdf.open(str(src_pdf))
        try:
            for _, (pno, clip, out_png) in specs.items():
                pix = doc[pno].get_pixmap(dpi=250, clip=clip, alpha=False)
                pix.save(str(out_png))
        finally:
            doc.close()
    return {k: v[2] for k, v in specs.items()}


def _remap_v14_sheet_refs(html_str: str, mode: str) -> str:
    """Sync legacy 44-page sheet/page cross-references emitted by shared insight helpers to the 56-page (28-sheet) v17 index."""
    out = str(html_str)
    if mode == "p07_lidar":
        out = out.replace("see Sheet 4", "see Sheet 10")
    elif mode == "p08_doors":
        out = out.replace("(Sheet 6 Back)", "(Sheet 12 Back)")
    elif mode == "p14_marey":
        out = (
            out.replace("FLIP-TO-SHEET-8", "FLIP-TO-SHEET-14")
            .replace("Sheets 6&ndash;7 (T+0&rarr;T+4)", "Sheets 12&ndash;13 (T+0&rarr;T+4)")
            .replace("Sheet 8 (E2)", "Sheet 14 (E2)")
        )
    elif mode == "hourly":
        for src, dst in (
            ("Pages 12&ndash;14", "Pages 24&ndash;26"),
            ("(Page 12)", "(Page 24)"),
            ("SHEETS 17&ndash;18", "SHEETS 23&ndash;24"),
            ("Sheets 17&ndash;18", "Sheets 23&ndash;24"),
            ("Sheets 12&ndash;16", "Sheets 18&ndash;22"),
            ("Sheets 8 &amp; 11", "Sheets 14 &amp; 17"),
            ("Sh 19&ndash;20", "Sh 25&ndash;26"),
            ("Sh 17&ndash;18", "Sh 23&ndash;24"),
            ("Sh 8 (E2)", "Sh 14 (E2)"),
            ("T+3/+4 (P14)", "T+3/+4 (P26)"),
            ("T+2 (P13)", "T+2 (P25)"),
            ("T+1 (P12)", "T+1 (P24)"),
            ("T+0 (P11)", "T+0 (P23)"),
        ):
            out = out.replace(src, dst)
    elif mode == "m3_guard":
        out = out.replace("Sheet 11 (ECOA 2)", "Sheet 17 (ECOA 2)")
    elif mode == "s1_whale":
        out = out.replace("Unlike Sheet 10", "Unlike Sheet 16")
    elif mode == "p16_rulers":
        for src, dst in (
            ("Dispersed (68.1 km) vs Standard (41.5 km)", "Dispersed (67.7 km) vs Standard (42.2 km)"),
            ("108 fwd dismount squads (450-750m)", "81 Area &middot; 27 Mob &middot; 54 Int Atk &middot; 27 Disp Atk dism"),
            ("PAA-1..3/6 (<=4.7&deg;)", "PAA-1..3/6 (DEM bays &le;4.09&deg;, 0 det)"),
            ("School Bus wadi coil -> wide Shtora wedge surge H+4:33 (+28m)", "CAR +28m Area &middot; +14m Mob &middot; Spearhead +16m Int / +18m Disp"),
            ("True 2E depth: 11.5k (ECOA1) / 17.7k (ECOA2), 0/36 <2.5k of 21st", "True 2E depth: 11.8k E1, 17.6k E2, 9.1k E3 (0 overshoots, 0 2E dism)"),
            ("PAA-4 (<=4.7&deg;)", "PAA-4 (H+4:50 Area &middot; H+4:38 Mob, &le;4.09&deg;)"),
            ("v14 Sandwiched C2 / PAA / PIR Cue", "v23 Sandwiched C2, PAA &amp; 12-COA Cue"),
            ("3. Barasu / Siberia ECOA 1 vs ECOA 2 Decision Fork Indicators (NAI-1&ndash;4)", "3. Barasu / Siberia 12-COA Fork Indicators (3 Corridors &times; Area / Mobile / Integrated Atk / Dispersed Atk)"),
            ("211th/212th APC + Engr turn SW onto MSR Granite (K6)", "211th/212th hold K1/K6 (Def) or push West to Debnam/Drinkwater (Integrated Breach vs Dispersed 3-Axis)"),
            ("21st FA ALREADY set inside PAA-6 at H+4:12 Whale contact!", "21st FA set inside PAA-6 (Def) or displaced fwd behind K4 Whale to range Langford/RUBA N (Offense)"),
            ("11.5 km true 2E depth across Barasu/Granite + PAA-4", "11.8k E1 &middot; 9.1k E3 depth + PAA-4 (24th Tank stages fwd in Offense for Follow &amp; Assume)"),
            ("17.7 km true 2E depth behind Siberia + PAA-4 &amp; PAA-6", "17.6k E2 depth behind Siberia + PAA-4 &amp; PAA-6 (DEM FA bays &le;4.09&deg;)"),
        ):
            out = out.replace(src, dst)
        out = re.sub(
            r"11\.5k / 17\.7k 1E&rarr;2E Depth &nbsp;\|&nbsp; \d+&ndash;108 Dismounts &nbsp;\|&nbsp; 0% Masked &amp; 0/53 FA &gt;5&deg;",
            "12-COA Matrix (Area/Mob/Int/Disp) &nbsp;|&nbsp; 81/27/54/27 Dism &nbsp;|&nbsp; 0 Overshoots &amp; DEM FA &le;4.09&deg;",
            out,
        )
    elif mode == "p17_accordion":
        for src, dst in (
            ("10.5 km ECOA 1 / 17+ km ECOA 2", "11.8 km E1 &middot; 17.6 km E2 &middot; 9.1 km E3 (0 overshoots, 92 FA &le;4.09&deg;)"),
            ("and <strong>24th FA</strong> sets <strong>PAA-4</strong>", "and <strong>24th FA</strong> sets <strong>PAA-4</strong> (H+4:50 Area &middot; H+4:38 Mob)"),
        ):
            out = out.replace(src, dst)
    return out


def _ensure_sheet5_plates() -> dict[str, Path]:
    """Verify all 9 ultra-crisp 250-DPI dedicated v14 Act 0 plates (P08 Doors, P11 Map, P12 Rulers, P13 Accordion, P14 Marey, P15-P18 T+0..T+3)."""
    wdir = OUT_DIR / "wargame_reports"
    plates = {
        "p07_map": wdir / "_plate_p07_northern_march_v13.png",
        "rulers_large": wdir / "_plate_column_rulers_large.png",
        "accordion": wdir / "_plate_gate_accordion_v13.png",
        "marey_full": wdir / "_plate_dual_marey_fullpage.png",
        "doors": wdir / "_plate_5doors_bowls.png",
        "t0_full": wdir / "_plate_tpl_t0_full.png",
        "t1_full": wdir / "_plate_tpl_t1_full.png",
        "t2_full": wdir / "_plate_tpl_t2_full.png",
        "t3_full": wdir / "_plate_tpl_t3_full.png",
    }
    missing = [str(p) for p in plates.values() if not p.exists()]
    if missing:
        raise FileNotFoundError(
            f"Dedicated v13 Act 0 plates missing: {missing}. Run scripts/render_northern_march_hourly_and_doors_plates.py first."
        )
    return plates


_CATALOG_CSS = """
@page {
  size: 17in 11in;
  margin: 0;
}
* {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}
html, body {
  background: #ffffff;
  color: #0f172a;
  font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  font-size: 9.0pt;
  line-height: 1.28;
  -webkit-print-color-adjust: exact !important;
  print-color-adjust: exact !important;
}
.catalog-page {
  width: 431.8mm;
  height: 279.0mm;
  background: #ffffff;
  position: relative;
  overflow: hidden;
  page-break-after: always;
  break-after: page;
  padding: 3.6mm 6.0mm 8.2mm 6.0mm;
  display: flex;
  flex-direction: column;
  gap: 1.4mm;
}
.catalog-page.page-even {
  padding: 3.6mm 10.5mm 8.2mm 3.5mm;
}
.catalog-page.page-odd {
  padding: 3.6mm 3.5mm 8.2mm 10.5mm;
}
.catalog-page:last-child {
  page-break-after: auto;
  break-after: auto;
}
.page-header {
  height: 14.0mm;
  background: #f8fafc;
  color: #0f172a;
  border: 0.8pt solid #cbd5e1;
  border-left: 4.5pt solid #1d4ed8;
  border-bottom: 2.0pt solid #1d4ed8;
  border-radius: 3px;
  padding: 0.45mm 2.6mm;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  flex-shrink: 0;
  gap: 0.4mm;
}
.page-header.accent-red { border-left-color: #b91c1c; border-bottom-color: #b91c1c; }
.page-header.accent-amber { border-left-color: #b45309; border-bottom-color: #b45309; }
.page-header.accent-emerald { border-left-color: #15803d; border-bottom-color: #15803d; }
.page-header.accent-violet { border-left-color: #6d28d9; border-bottom-color: #6d28d9; }
.page-header.accent-slate { border-left-color: #334155; border-bottom-color: #334155; }
.hdr-tier1 {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 2.0mm;
  min-width: 0;
}
.hdr-tier2 {
  display: flex;
  align-items: center;
  gap: 2.0mm;
  border-top: 0.6pt solid #cbd5e1;
  padding-top: 0.35mm;
  min-width: 0;
}
.story-steps {
  display: flex;
  align-items: center;
  gap: 0.7mm;
  flex-shrink: 0;
}
.story-pill {
  padding: 0.2mm 1.1mm;
  border-radius: 2px;
  border: 0.6pt solid #cbd5e1;
  background: #ffffff;
  color: #64748b;
  font-size: 8.1pt;
  font-weight: 800;
  line-height: 1.05;
  white-space: nowrap;
}
.story-pill.past {
  background: #e2e8f0;
  border-color: #94a3b8;
  color: #334155;
}
.story-pill.dashed { border-style: dashed; }
.story-pill.active {
  color: #ffffff;
  border-color: transparent;
}
.story-pill.active.blue { background: #1d4ed8; }
.story-pill.active.red { background: #b91c1c; }
.story-pill.active.amber { background: #b45309; }
.story-pill.active.violet { background: #6d28d9; }
.story-pill.active.emerald { background: #15803d; }
.story-pill.active.slate { background: #334155; }
.story-beat {
  font-size: 8.1pt;
  font-weight: 700;
  color: #1e293b;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
  flex: 1;
}
.story-beat-lbl {
  font-weight: 900;
  color: #0f172a;
  margin-right: 0.8mm;
}
.hdr-left {
  display: flex;
  align-items: center;
  gap: 2.2mm;
  min-width: 0;
  flex: 1;
}
.logo-frame {
  height: 7.4mm;
  background: #ffffff;
  border-radius: 2.5px;
  padding: 0.3mm 0.9mm;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.logo-frame img.logo-patch {
  height: 6.0mm;
  width: auto;
  object-fit: contain;
  display: block;
}
.logo-frame img.logo-ranger {
  height: 7.0mm;
  width: auto;
  object-fit: contain;
  display: block;
}
.hdr-titles {
  display: flex;
  flex-direction: column;
  line-height: 1.12;
  min-width: 0;
}
.hdr-eyebrow {
  font-size: 8.1pt;
  font-weight: 800;
  letter-spacing: 0.3px;
  color: #475569;
  text-transform: uppercase;
  white-space: nowrap;
}
.hdr-main {
  font-size: 9.8pt;
  font-weight: 900;
  color: #0f172a;
  letter-spacing: 0.1px;
  white-space: nowrap;
}
.hdr-right {
  display: flex;
  align-items: center;
  gap: 1.2mm;
  flex-shrink: 0;
}
.badge-pill {
  padding: 0.5mm 1.4mm;
  border-radius: 3px;
  font-size: 8.1pt;
  font-weight: 800;
  letter-spacing: 0.2px;
  text-transform: uppercase;
  white-space: nowrap;
}
.badge-unclass { background: #f0fdf4; color: #166534; border: 1pt solid #16a34a; }
.badge-scale { background: #f0f9ff; color: #0c4a6e; border: 1pt solid #0284c7; font-family: ui-monospace, Menlo, monospace; }
.badge-atlas { background: #fffbeb; color: #92400e; border: 1pt solid #d97706; font-family: ui-monospace, Menlo, monospace; }
.badge-scenario { background: #eff6ff; color: #1e3a8a; border: 1.2pt solid #1d4ed8; font-weight: 900; }
.badge-scenario.red { background: #fef2f2; color: #991b1b; border-color: #b91c1c; }
.badge-scenario.amber { background: #fffbeb; color: #92400e; border-color: #b45309; }
.badge-scenario.emerald { background: #f0fdf4; color: #166534; border-color: #15803d; }
.badge-scenario.violet { background: #f5f3ff; color: #5b21b6; border-color: #6d28d9; }
.badge-scenario.slate { background: #f1f5f9; color: #1e293b; border-color: #475569; }

.page-footer {
  position: absolute;
  left: 6.0mm;
  right: 6.0mm;
  bottom: 3.0mm;
  height: 5.0mm;
  border-top: 1pt solid #cbd5e1;
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 8.2pt;
  font-weight: 700;
  color: #475569;
  padding-top: 0.5mm;
}
.page-even .page-footer { left: 3.5mm; right: 10.5mm; }
.page-odd .page-footer { left: 10.5mm; right: 3.5mm; }

/* Protractor Full-Bleed Map Spread (417.8mm usable width = 5.0 + 360.0 + 4.0 + 48.8) */
.plate-spread-row {
  display: flex;
  align-items: flex-start;
  width: 417.8mm;
  height: 249.0mm;
  flex-shrink: 0;
}
.plate-map-block {
  width: 369.0mm;
  height: 249.0mm;
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
}
.mgrs-easting-row {
  margin-left: 5.0mm;
  width: 360.0mm;
  height: 4.5mm;
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-family: ui-monospace, Menlo, monospace;
  font-size: 8.3pt;
  font-weight: 800;
  color: #0f172a;
}
.plate-mid-row {
  display: flex;
  align-items: stretch;
  height: 240.0mm;
  width: 369.0mm;
}
.mgrs-northing-left {
  width: 5.0mm;
  height: 240.0mm;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  align-items: flex-end;
  padding-right: 0.65mm;
  font-family: ui-monospace, Menlo, monospace;
  font-size: 8.3pt;
  font-weight: 800;
  color: #0f172a;
}
.mgrs-northing-right {
  width: 4.0mm;
  height: 240.0mm;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  align-items: flex-start;
  padding-left: 0.55mm;
  font-family: ui-monospace, Menlo, monospace;
  font-size: 8.3pt;
  font-weight: 800;
  color: #0f172a;
}
.map-frame-protractor {
  width: 360.0mm;
  height: 240.0mm;
  position: relative;
  border: 1.4pt solid #0f172a;
  overflow: hidden;
  background: #f1f5f9;
  flex-shrink: 0;
}
.map-frame-protractor img.baseplate {
  position: absolute;
  top: 0;
  left: 0;
  width: 360.0mm;
  height: 240.0mm;
  object-fit: contain;
  display: block;
}
.map-frame-protractor svg.tactical-overlay {
  position: absolute;
  top: 0;
  left: 0;
  width: 360.0mm;
  height: 240.0mm;
  display: block;
}
.lower-left-collar-scale {
  position: absolute;
  left: 2.0mm;
  bottom: 2.0mm;
  background: rgba(255, 255, 255, 0.94);
  border: 1.1pt solid #0f172a;
  border-radius: 3px;
  padding: 1.0mm 2.0mm;
  display: flex;
  flex-direction: column;
  gap: 0.45mm;
  z-index: 20;
}
.scale-labels-100mm {
  width: 100.0mm;
  display: flex;
  justify-content: space-between;
  font-family: ui-monospace, Menlo, monospace;
  font-size: 8.3pt;
  font-weight: 800;
  color: #0f172a;
}
.right-collar-rail {
  width: 48.8mm;
  height: 249.0mm;
  padding-left: 1.5mm;
  display: flex;
  flex-direction: column;
  gap: 1.0mm;
  flex-shrink: 0;
  overflow: hidden;
}
.locator-frame {
  position: relative;
  width: 100%;
  aspect-ratio: 47 / 42;
  border: 0.8pt solid #64748b;
  border-radius: 2.5px;
  overflow: hidden;
  background: #f1f5f9;
}
.locator-frame img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: contain;
  display: block;
}
.locator-frame svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  display: block;
}
.collar-box {
  background: #ffffff;
  border: 0.9pt solid #94a3b8;
  border-radius: 3px;
  padding: 1.1mm 1.5mm;
  font-size: 8.1pt;
  line-height: 1.16;
}
.collar-box-accent {
  background: #f8fafc;
  color: #0f172a;
  border: 0.9pt solid #94a3b8;
  border-radius: 3px;
  padding: 1.1mm 1.5mm;
  font-size: 8.1pt;
  line-height: 1.16;
}
.collar-hdr {
  font-size: 8.1pt;
  font-weight: 900;
  text-transform: uppercase;
  letter-spacing: 0.2px;
  margin-bottom: 0.5mm;
}
.collar-orbat-box {
  flex: 1;
  min-height: 0;
  overflow: hidden;
  padding: 0.85mm 1.25mm;
  display: flex;
  flex-direction: column;
  gap: 0.45mm;
}
.collar-orbat-root {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.6mm;
  background: #fef2f2;
  border: 0.6pt solid #fca5a5;
  border-radius: 2px;
  padding: 0.35mm 0.7mm;
  font-size: 8.0pt;
  line-height: 1.05;
  flex-shrink: 0;
}
.collar-orbat-tree {
  display: flex;
  flex-direction: column;
  gap: 0.35mm;
  border-left: 1.3pt solid #94a3b8;
  margin-left: 1.2mm;
  padding-left: 1.1mm;
  min-height: 0;
}
.collar-orbat-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5mm;
  background: #f8fafc;
  border: 0.5pt solid #cbd5e1;
  border-radius: 2px;
  padding: 0.25mm 0.65mm;
  font-size: 8.0pt;
  font-weight: 700;
  color: #0f172a;
  line-height: 1.05;
}
.collar-orbat-lbl {
  display: inline-flex;
  align-items: center;
  gap: 0.55mm;
  min-width: 0;
  flex: 1;
  overflow: hidden;
}
.collar-orbat-lbl span, .collar-orbat-lbl strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.collar-orbat-pct {
  font-size: 8.0pt;
  font-weight: 900;
  padding: 0.08mm 0.65mm;
  border-radius: 2px;
  flex-shrink: 0;
}
.collar-orbat-more {
  font-size: 8.0pt;
  font-weight: 700;
  color: #475569;
  font-style: italic;
  line-height: 1.08;
}
.story-flow-card {
  background: #f8fafc;
  border: 0.9pt solid #cbd5e1;
  border-left: 3.8pt solid #1d4ed8;
  border-radius: 3.5px;
  padding: 1.0mm 1.8mm;
  flex-shrink: 0;
}
.story-flow-hdr {
  font-size: 8.1pt;
  font-weight: 900;
  color: #0f172a;
  letter-spacing: 0.2px;
  margin-bottom: 0.7mm;
}
.story-flow-row {
  display: flex;
  align-items: stretch;
  gap: 0.7mm;
}
.story-node {
  flex: 1;
  min-width: 0;
  background: #ffffff;
  border: 0.75pt solid #94a3b8;
  border-top: 2.4pt solid #1d4ed8;
  border-radius: 3px;
  padding: 0.7mm 1.1mm;
  display: flex;
  flex-direction: column;
  gap: 0.25mm;
}
.story-node.red { border-top-color: #b91c1c; }
.story-node.amber { border-top-color: #b45309; }
.story-node.violet { border-top-color: #6d28d9; }
.story-node.emerald { border-top-color: #15803d; }
.story-node.slate { border-top-color: #475569; background: #f1f5f9; }
.story-node.dashed { border-style: dashed; border-top-style: solid; }
.story-node-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.8mm;
  font-size: 8.1pt;
  color: #0f172a;
  line-height: 1.08;
}
.story-node-top span {
  font-size: 8.0pt;
  font-weight: 800;
  color: #475569;
  white-space: nowrap;
}
.story-node-desc {
  font-size: 8.0pt;
  color: #334155;
  line-height: 1.12;
}
.story-arrow {
  display: flex;
  align-items: center;
  font-size: 9.0pt;
  font-weight: 900;
  color: #475569;
  flex-shrink: 0;
}
.story-arrow.branch {
  font-size: 8.0pt;
  color: #475569;
  padding: 0 0.3mm;
}

/* Executive & Playbook Layouts */
.body-flex {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 2.0mm;
  overflow: hidden;
}
.grid-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 2.6mm;
  flex: 1;
  min-height: 0;
}
.grid-side-wide {
  display: grid;
  grid-template-columns: 1.24fr 1fr;
  gap: 2.6mm;
  flex: 1;
  min-height: 0;
}
.grid-map-side {
  display: grid;
  grid-template-columns: 1.48fr 1fr;
  gap: 2.6mm;
  flex: 1;
  min-height: 0;
}
.playbook-grid {
  display: grid;
  grid-template-columns: 1.04fr 0.96fr;
  gap: 2.6mm;
  flex: 1;
  min-height: 0;
}
.playbook-col {
  display: flex;
  flex-direction: column;
  gap: 1.6mm;
  min-height: 0;
}
.card {
  background: #ffffff;
  border: 0.9pt solid #cbd5e1;
  border-radius: 4px;
  padding: 1.8mm 2.3mm;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.card-shaded {
  background: #f8fafc;
  border: 0.9pt solid #cbd5e1;
  border-radius: 4px;
  padding: 1.8mm 2.3mm;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.card h2, .card-shaded h2, .playbook-title {
  margin: 0 0 1.2mm 0;
  font-size: 9.3pt;
  font-weight: 900;
  text-transform: uppercase;
  letter-spacing: 0.25px;
  color: #0f172a;
  border-bottom: 1.4pt solid #1d4ed8;
  padding-bottom: 0.45mm;
  flex-shrink: 0;
}
.card.red h2, .card-shaded.red h2 { border-bottom-color: #b91c1c; }
.card.emerald h2, .card-shaded.emerald h2 { border-bottom-color: #15803d; }
.card.amber h2, .card-shaded.amber h2 { border-bottom-color: #b45309; }
.card.violet h2, .card-shaded.violet h2 { border-bottom-color: #6d28d9; }
.card.slate h2, .card-shaded.slate h2 { border-bottom-color: #334155; }
table.tbl {
  width: 100%;
  border-collapse: collapse;
  font-size: 8.8pt;
  line-height: 1.24;
}
table.tbl th, table.tbl td {
  border-bottom: 0.6pt solid #cbd5e1;
  padding: 0.78mm 1.2mm;
  text-align: left;
  vertical-align: top;
}
table.tbl th {
  background: #e2e8f0;
  font-size: 8.4pt;
  font-weight: 900;
  text-transform: uppercase;
  color: #0f172a;
  border-top: 0.8pt solid #94a3b8;
  border-bottom: 1.2pt solid #64748b;
}
table.tbl tr:nth-child(even) td { background: #f8fafc; }
.kpi-strip {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 2.2mm;
  flex-shrink: 0;
}
.kpi {
  background: #f8fafc;
  border: 0.9pt solid #cbd5e1;
  border-left: 3.5pt solid #1d4ed8;
  border-radius: 3px;
  padding: 1.2mm 2.0mm;
}
.kpi.red { border-left-color: #b91c1c; }
.kpi.emerald { border-left-color: #15803d; }
.kpi.amber { border-left-color: #b45309; }
.kpi-lbl { font-size: 8.3pt; font-weight: 800; text-transform: uppercase; color: #475569; }
.kpi-val { font-size: 12.2pt; font-weight: 900; color: #0f172a; }
.tag {
  display: inline-block;
  font-size: 8.3pt;
  font-weight: 800;
  padding: 0.3mm 1.2mm;
  border-radius: 2.5px;
  border: 0.8pt solid #94a3b8;
  background: #f8fafc;
}
.tag.blue { border-color: #1d4ed8; color: #1d4ed8; background: #eff6ff; }
.tag.red-seam { border-color: #991b1b; color: #ffffff; background: #b91c1c; padding: 0.1mm 0.8mm; margin-right: 0.65mm; font-size: 8.0pt; font-weight: 900; }
.tag.red-car { border-color: #b45309; color: #92400e; background: #fef3c7; padding: 0.1mm 0.7mm; margin-right: 0.65mm; font-size: 8.0pt; font-weight: 800; }
.tag.red { border-color: #b91c1c; color: #b91c1c; background: #fef2f2; }
.tag.emerald { border-color: #15803d; color: #15803d; background: #f0fdf4; }
.tag.amber { border-color: #b45309; color: #b45309; background: #fffbeb; }
.mono { font-family: ui-monospace, Menlo, monospace; font-size: 8.4pt; }
.callout-list {
  margin: 0;
  padding-left: 4.2mm;
  font-size: 8.8pt;
  line-height: 1.28;
}
.callout-list li { margin-bottom: 0.85mm; }
.svg-frame {
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  background: #ffffff;
}
.svg-frame svg { width: 100%; height: 100%; max-width: 100%; max-height: 100%; display: block; }
.img-frame {
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  background: #ffffff;
  border: 0.8pt solid #e2e8f0;
  border-radius: 3px;
}
.img-frame img { width: 100%; height: 100%; object-fit: contain; display: block; }
.isv-alert-box {
  background: #fef2f2;
  border: 1.2pt solid #dc2626;
  border-left: 4.5pt solid #b91c1c;
  border-radius: 4px;
  padding: 1.3mm 2.0mm;
  margin-top: auto;
  flex-shrink: 0;
}
/* 2-Tier Backside Stack + Company/Battery Task & Purpose Execution Matrix */
.back-stack {
  display: flex;
  flex-direction: column;
  gap: 2.0mm;
  flex: 1;
  min-height: 0;
}
.back-top-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 2.4mm;
  height: 95mm;
  flex-shrink: 0;
  min-height: 0;
}
.back-top-wide {
  display: grid;
  grid-template-columns: 1.24fr 1fr;
  gap: 2.4mm;
  height: 95mm;
  flex-shrink: 0;
  min-height: 0;
}
.back-top-row > .card, .back-top-row > .card-shaded,
.back-top-wide > .card, .back-top-wide > .card-shaded {
  height: 100%;
  overflow: hidden;
  padding: 1.2mm 1.9mm;
}
.back-top-wg {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 2.4mm;
  height: 120mm;
  flex-shrink: 0;
  min-height: 0;
}
.back-top-wg > .card, .back-top-wg > .card-shaded {
  height: 100%;
  overflow: hidden;
  padding: 1.2mm 1.8mm;
}
.back-top-wg .sowhat-box {
  margin-top: 1.0mm !important;
  margin-bottom: 0.8mm !important;
  padding: 1.0mm 1.5mm;
  font-size: 8.2pt;
  line-height: 1.16;
}
.back-top-wg .sowhat-list {
  font-size: 8.15pt;
  line-height: 1.16;
}
.back-top-wg .sowhat-list li { margin-bottom: 0.32mm; }
.back-top-wg .isv-alert-box {
  margin-top: 0.8mm;
  padding: 0.85mm 1.5mm;
  font-size: 8.15pt;
  line-height: 1.15;
}
.back-top-wg .callout-list {
  font-size: 8.2pt;
  line-height: 1.14;
}
.back-top-wg table.tbl th, .back-top-wg table.tbl td {
  padding: 0.45mm 0.9mm;
  font-size: 8.15pt;
  line-height: 1.12;
}
table.tbl-tp-wrap {
  width: 100%;
  border-collapse: collapse;
  font-size: 8.1pt;
  line-height: 1.11;
}
table.tbl-tp-wrap th, table.tbl-tp-wrap td {
  border-bottom: 0.45pt solid #cbd5e1;
  padding: 0.30mm 0.70mm;
  text-align: left;
  vertical-align: top;
  white-space: normal;
}
table.tbl-tp-wrap td:first-child, table.tbl-tp-wrap td:nth-child(2) {
  white-space: nowrap;
}
table.tbl-tp-wrap.wrap-col2 td:nth-child(2) {
  white-space: normal;
  width: 44%;
}
table.tbl-tp-wrap.wrap-col2 td:nth-child(3) {
  width: 40%;
}
table.tbl-tp-wrap th {
  background: #e2e8f0;
  font-size: 8.05pt;
  font-weight: 900;
  text-transform: uppercase;
  color: #0f172a;
  border-top: 0.7pt solid #94a3b8;
  border-bottom: 1.0pt solid #64748b;
}
table.tbl-tp-wrap tr:nth-child(even) td { background: #f8fafc; }
.ev-tp-box {
  margin-top: 1.4mm;
  padding: 1.2mm 1.8mm;
  border: 0.8pt solid #cbd5e1;
  border-left: 3.6pt solid #1d4ed8;
  border-radius: 3.5px;
  background: #ffffff;
  flex-shrink: 0;
}
table.tbl-compact {
  width: 100%;
  border-collapse: collapse;
  font-size: 8.2pt;
  line-height: 1.09;
}
table.tbl-compact th, table.tbl-compact td {
  border-bottom: 0.5pt solid #cbd5e1;
  padding: 0.28mm 0.80mm;
  text-align: left;
  vertical-align: top;
}
table.tbl-compact th {
  background: #e2e8f0;
  font-size: 8.2pt;
  font-weight: 900;
  text-transform: uppercase;
  color: #0f172a;
  border-top: 0.7pt solid #94a3b8;
  border-bottom: 1.0pt solid #64748b;
}
table.tbl-compact tr:nth-child(even) td { background: #f8fafc; }
.tp-card {
  flex: 1;
  min-height: 0;
  padding: 1.2mm 1.9mm;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.tp-btg-box {
  font-size: 8.3pt;
  line-height: 1.15;
  color: #0f172a;
  background: #f8fafc;
  border: 0.6pt solid #cbd5e1;
  border-left: 3.6pt solid #991b1b;
  border-radius: 3px;
  padding: 0.7mm 1.6mm;
  margin-bottom: 0.9mm;
  flex-shrink: 0;
}
.tp-intent {
  font-size: 8.3pt;
  font-weight: 700;
  color: #0f172a;
  background: #f8fafc;
  border-left: 3.2pt solid #334155;
  padding: 0.8mm 1.8mm;
  margin-bottom: 1.2mm;
  flex-shrink: 0;
}
.tp-grid-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 2.4mm;
  flex: 1;
  min-height: 0;
  align-items: start;
}
.tp-subhdr {
  font-size: 8.2pt;
  font-weight: 900;
  text-transform: uppercase;
  letter-spacing: 0.2px;
  color: #334155;
  margin-bottom: 0.4mm;
}
table.tbl-tp {
  width: 100%;
  border-collapse: collapse;
  font-size: 8.2pt;
  line-height: 1.09;
}
table.tbl-tp th, table.tbl-tp td {
  border-bottom: 0.45pt solid #cbd5e1;
  padding: 0.24mm 0.70mm;
  text-align: left;
  vertical-align: middle;
  white-space: nowrap;
}
table.tbl-tp th {
  background: #e2e8f0;
  font-size: 8.2pt;
  font-weight: 900;
  text-transform: uppercase;
  color: #0f172a;
  border-top: 0.7pt solid #94a3b8;
  border-bottom: 1.0pt solid #64748b;
}
table.tbl-tp tr.tp-bn-row td {
  background: #e2e8f0;
  font-size: 8.2pt;
  line-height: 1.10;
  padding: 0.34mm 0.75mm;
  border-top: 0.85pt solid #64748b;
  border-bottom: 0.55pt solid #94a3b8;
  color: #0f172a;
  white-space: normal;
}
.tp-bn-name { color: #0f172a; font-weight: 900; }
.tp-bn-grid { font-size: 8.2pt; font-weight: 800; color: #1e293b; }
table.tbl-tp tr.tp-co-row:nth-child(even) td { background: #f8fafc; }
.tp-co-indent { padding-left: 2.2mm !important; }
table.tbl-tp tr:nth-child(even) td { background: #f8fafc; }
.tp-sub { color: #0f172a; }
.tp-qty { font-size: 8.1pt; font-weight: 600; color: #64748b; }
.tp-grid { font-size: 8.1pt; color: #334155; }
.tp-role { font-size: 8.1pt; font-weight: 700; color: #475569; }
.tp-verb { color: #991b1b; font-weight: 900; }
/* S2 Operational So-What Boxes & Execution Strips */
.sowhat-box {
  background: #f8fafc;
  border: 0.8pt solid #cbd5e1;
  border-left: 3.6pt solid #1d4ed8;
  border-radius: 3.5px;
  padding: 1.4mm 2.0mm;
  font-size: 8.6pt;
  line-height: 1.24;
  color: #0f172a;
  flex-shrink: 0;
}
.sowhat-box.red { border-left-color: #b91c1c; background: #fffafb; }
.sowhat-box.amber { border-left-color: #b45309; background: #fffdf5; }
.sowhat-box.emerald { border-left-color: #15803d; background: #f7fdf9; }
.sowhat-box.violet { border-left-color: #6d28d9; background: #faf5ff; }
.sowhat-box.blue { border-left-color: #1d4ed8; background: #f8fbff; }
.sowhat-hdr {
  font-size: 8.5pt;
  font-weight: 900;
  text-transform: uppercase;
  letter-spacing: 0.25px;
  color: #0f172a;
  margin-bottom: 0.7mm;
}
.sowhat-grid-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1.0mm 2.0mm;
}
.sowhat-item {
  font-size: 8.4pt;
  line-height: 1.20;
  color: #1e293b;
}
.sowhat-list {
  margin: 0;
  padding-left: 3.8mm;
  font-size: 8.5pt;
  line-height: 1.22;
}
.sowhat-list li { margin-bottom: 0.55mm; }
.sowhat-strip-3 {
  margin-top: auto;
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 1.6mm;
  background: #f8fafc;
  border: 0.7pt solid #cbd5e1;
  border-left: 3.6pt solid #991b1b;
  border-radius: 3px;
  padding: 0.85mm 1.5mm;
  flex-shrink: 0;
}
.sowhat-strip-3.accent-amber { border-left-color: #b45309; background: #fffdf5; }
.sowhat-strip-3.accent-emerald { border-left-color: #15803d; background: #f7fdf9; }
.sowhat-strip-3.accent-violet { border-left-color: #6d28d9; background: #faf5ff; }
.sowhat-strip-3.accent-blue { border-left-color: #1d4ed8; background: #f8fbff; }
.tp-btg-flex {
  display: flex;
  align-items: center;
  gap: 1.8mm;
}
.tp-btg-text { flex: 1; min-width: 0; }
.orbat-sub-lbl {
  display: inline-flex;
  align-items: center;
  gap: 0.7mm;
  min-width: 0;
}
.orbat-sub-icons {
  display: inline-flex;
  align-items: center;
  gap: 0.3mm;
  vertical-align: middle;
  margin-right: 0.9mm;
}
.tug-wrap {
  display: inline-flex;
  align-items: center;
  gap: 1.1mm;
  white-space: nowrap;
}
.tug-bar {
  width: 12.5mm;
  height: 1.65mm;
  border-radius: 1.5px;
  overflow: hidden;
  display: flex;
  background: #e2e8f0;
  border: 0.4pt solid #94a3b8;
  position: relative;
  flex-shrink: 0;
}
.tug-mid {
  position: absolute;
  left: 50%;
  top: 0;
  bottom: 0;
  width: 0.5pt;
  background: #ffffff;
}
.exp-bars {
  display: flex;
  flex-direction: column;
  gap: 0.45mm;
  margin-top: 0.55mm;
}
.exp-track {
  height: 1.35mm;
  width: 100%;
  background: #e2e8f0;
  border-radius: 1.5px;
  overflow: hidden;
}
.slant-wrap {
  display: inline-flex;
  align-items: center;
  gap: 0.9mm;
  white-space: nowrap;
}
.slant-bar {
  width: 5.5mm;
  height: 1.3mm;
  background: #e2e8f0;
  border-radius: 1px;
  overflow: hidden;
  display: inline-block;
  vertical-align: middle;
}
.kc-step {
  display: inline-block;
  padding: 0.25mm 1.0mm;
  border-radius: 2.5px;
  font-size: 8.0pt;
  font-weight: 900;
  color: #ffffff;
  white-space: nowrap;
}
.kc-1 { background: #b91c1c; }
.kc-2 { background: #b45309; }
.kc-3 { background: #1d4ed8; }
.sowhat-col {
  font-size: 8.2pt;
  line-height: 1.14;
  color: #1e293b;
}
/* Print-Grade (>=8pt) Native ORBAT, ThreatTemp, and Event Matrix Panels */
.diag-fill {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.orbat-wrap {
  display: flex;
  flex-direction: column;
  gap: 0.7mm;
  flex: 1;
  min-height: 0;
}
.orbat-wrap.full { gap: 1.4mm; }
.orbat-root {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 2.0mm;
  background: #f8fafc;
  border: 0.9pt solid #94a3b8;
  border-radius: 3px;
  padding: 0.8mm 1.5mm;
  flex-shrink: 0;
}
.orbat-root.full { padding: 1.4mm 2.2mm; }
.orbat-root-left { display: flex; align-items: center; gap: 1.6mm; min-width: 0; }
.orbat-root-meta { min-width: 0; }
.orbat-root-title { font-size: 8.8pt; font-weight: 900; color: #0f172a; line-height: 1.1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.orbat-root.full .orbat-root-title { font-size: 9.8pt; }
.orbat-root-eq { font-size: 8.2pt; color: #334155; font-weight: 600; line-height: 1.12; }
.orbat-root-right { display: flex; align-items: center; gap: 1.4mm; flex-shrink: 0; }
.orbat-role-tag { font-size: 8.1pt; font-weight: 900; letter-spacing: 0.2px; }
.orbat-slant {
  font-size: 8.1pt;
  font-weight: 900;
  padding: 0.25mm 1.1mm;
  border-radius: 2.5px;
  flex-shrink: 0;
}
.orbat-stem {
  height: 1.4mm;
  width: 64%;
  margin: 0 auto;
  border-top: 1.1pt solid #64748b;
  border-left: 1.1pt solid #64748b;
  border-right: 1.1pt solid #64748b;
  flex-shrink: 0;
}
.orbat-wrap.full .orbat-stem { height: 2.2mm; }
.orbat-tier-lbl {
  font-size: 8.0pt;
  font-weight: 900;
  color: #475569;
  letter-spacing: 0.2px;
  line-height: 1.05;
  flex-shrink: 0;
}
.orbat-grid {
  display: grid;
  gap: 1.1mm;
  flex-shrink: 0;
}
.orbat-wrap.full .orbat-grid { gap: 1.8mm; }
.orbat-card {
  background: #ffffff;
  border-radius: 3px;
  padding: 0.65mm 1.0mm;
  display: flex;
  flex-direction: column;
  gap: 0.45mm;
  min-width: 0;
}
.orbat-wrap.full .orbat-card { padding: 1.2mm 1.5mm; gap: 0.9mm; }
.orbat-card-top {
  display: flex;
  align-items: center;
  gap: 1.0mm;
  min-width: 0;
}
.orbat-card-name {
  font-size: 8.2pt;
  font-weight: 900;
  color: #0f172a;
  line-height: 1.06;
  flex: 1;
  min-width: 0;
  white-space: normal;
  word-break: break-word;
}
.orbat-wrap.full .orbat-card-name { font-size: 8.8pt; }
.orbat-card-eq {
  font-size: 8.2pt;
  color: #475569;
  line-height: 1.08;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.orbat-sublist {
  display: flex;
  flex-direction: column;
  gap: 0.45mm;
  border-top: 0.6pt solid #e2e8f0;
  padding-top: 0.5mm;
}
.orbat-subchip {
  display: flex;
  justify-content: space-between;
  align-items: center;
  background: #f8fafc;
  border: 0.5pt solid #cbd5e1;
  border-radius: 2px;
  padding: 0.28mm 0.85mm;
  font-size: 8.4pt;
  font-weight: 700;
  color: #0f172a;
  line-height: 1.12;
}
.orbat-subpct { font-size: 8.3pt; font-weight: 800; color: #15803d; }
.orbat-leg {
  margin-top: auto;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2.0mm;
  padding: 0.55mm 1.2mm;
  background: #f8fafc;
  border: 0.6pt solid #cbd5e1;
  border-radius: 2.5px;
  font-size: 8.0pt;
  font-weight: 800;
  color: #334155;
  flex-shrink: 0;
}
.orbat-sw { display: inline-block; width: 2.2mm; height: 2.2mm; border-radius: 1.5px; margin-right: 0.7mm; vertical-align: middle; }
.orbat-leg-note { margin-left: auto; font-size: 8.0pt; font-weight: 600; color: #475569; }
.tt-wrap {
  display: flex;
  flex-direction: column;
  gap: 1.3mm;
  flex: 1;
  min-height: 0;
}
.tt-wrap.compact { gap: 0.8mm; }
.tt-section {
  background: #f8fafc;
  border: 0.7pt solid #cbd5e1;
  border-radius: 3px;
  padding: 1.0mm 1.5mm;
  flex-shrink: 0;
}
.tt-subhdr {
  font-size: 8.0pt;
  font-weight: 900;
  color: #0f172a;
  text-transform: uppercase;
  letter-spacing: 0.2px;
  border-bottom: 0.8pt solid #94a3b8;
  padding-bottom: 0.35mm;
  margin-bottom: 0.55mm;
}
.tt-contacts {
  display: flex;
  flex-wrap: wrap;
  gap: 1.0mm;
  font-size: 8.0pt;
  line-height: 1.15;
  margin-bottom: 0.7mm;
}
.tt-cchip {
  background: #ffffff;
  border: 0.6pt solid #cbd5e1;
  border-radius: 2.5px;
  padding: 0.3mm 1.0mm;
  font-size: 8.0pt;
}
.tt-fb-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.6mm 2.0mm;
  font-size: 8.0pt;
  line-height: 1.15;
}
.tt-compact-notes {
  background: #f8fafc;
  border: 0.7pt solid #cbd5e1;
  border-radius: 3px;
  padding: 0.75mm 1.3mm;
  font-size: 8.0pt;
  line-height: 1.12;
  flex: 1;
  min-height: 0;
}
.tt-hvt-inline { font-size: 8.0pt; margin-bottom: 0.35mm; color: #0f172a; }
.tt-dp { font-size: 8.0pt; line-height: 1.14; color: #1e293b; margin-top: 0.3mm; }
.ev-wrap { display: flex; flex-direction: column; gap: 0.9mm; flex: 1; min-height: 0; }
.ev-tai-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 1.3mm; }
.ev-tai-card {
  background: #fef2f2;
  border: 0.8pt solid #fca5a5;
  border-left: 3pt solid #991b1b;
  border-radius: 3px;
  padding: 0.9mm 1.4mm;
  font-size: 8.0pt;
  line-height: 1.14;
}
.ev-tai-hdr { display: flex; justify-content: space-between; align-items: center; font-size: 8.1pt; color: #0f172a; }
.ev-tai-meta { font-size: 8.0pt; font-weight: 700; color: #334155; }
.ev-tai-fire { font-size: 8.0pt; color: #7f1d1d; font-weight: 700; }
/* Multi-Echelon BTG + Nested BN Campaign Matrix (P05) & 6-Band Micro-IV Strip */
.p05-top-grid {
  display: grid;
  grid-template-columns: 1.06fr 1.0fr;
  gap: 2.2mm;
  height: 126mm;
  flex-shrink: 0;
  min-height: 0;
}
.p05-top-grid > .card, .p05-top-grid > .card-shaded {
  height: 100%;
  overflow: hidden;
  padding: 1.2mm 1.8mm;
}
table.tbl-bn-matrix {
  width: 100%;
  border-collapse: collapse;
  font-size: 8.05pt;
  line-height: 1.12;
}
table.tbl-bn-matrix th, table.tbl-bn-matrix td {
  border: 0.5pt solid #cbd5e1;
  padding: 0.65mm 1.05mm;
  vertical-align: top;
  text-align: left;
}
table.tbl-bn-matrix th {
  background: #e2e8f0;
  font-size: 8.1pt;
  font-weight: 900;
  text-transform: uppercase;
  color: #0f172a;
  border-bottom: 1.1pt solid #64748b;
}
table.tbl-bn-matrix tr:nth-child(even) td { background: #f8fafc; }
.bn-unit-col {
  white-space: nowrap;
  width: 12.5%;
  background: #eff6ff !important;
  font-size: 8.2pt;
  vertical-align: middle !important;
}
.bn-cell-top { font-size: 8.1pt; color: #0f172a; line-height: 1.12; margin-bottom: 0.25mm; }
.bn-cell-mid { font-size: 8.0pt; color: #334155; line-height: 1.10; margin-bottom: 0.25mm; }
.bn-cell-bot { font-size: 8.0pt; color: #1e293b; font-family: ui-monospace, Menlo, monospace; line-height: 1.08; }
.miv-strip {
  background: #f0fdfa;
  border: 0.7pt solid #99f6e4;
  border-left: 3.4pt solid #0f766e;
  border-radius: 3px;
  padding: 0.50mm 1.35mm;
  font-size: 8.05pt;
  line-height: 1.14;
  color: #0f172a;
  margin-top: 0.55mm;
  margin-bottom: 0.50mm;
  flex-shrink: 0;
}
.miv-strip.accent-red { border-left-color: #b91c1c; }
.miv-strip.accent-amber { border-left-color: #b45309; }
.miv-strip.accent-emerald { border-left-color: #15803d; }
.miv-strip.accent-violet { border-left-color: #6d28d9; }
.miv-strip.accent-slate { border-left-color: #334155; }
"""


_CAMPAIGN_ACTS: tuple[tuple[str, str], ...] = (
    ("ACT 0 PRE-LD", "blue"),
    ("PH 1 WHALE", "red"),
    ("PH 2 CENTRAL", "amber"),
    ("PH 3 24th TK", "violet"),
    ("PH 4 GRANITE", "emerald"),
    ("APPX IFV", "slate"),
)


def _render_header(
    accent: str,
    eyebrow: str,
    main_title: str,
    badges: Sequence[tuple[str, str]],
    patch_uri: str,
    ranger_uri: str,
    *,
    act_idx: int = 0,
    story_beat: str = "",
) -> str:
    b_html = "\n".join(f'<span class="badge-pill {cls}">{_esc(txt)}</span>' for txt, cls in badges)
    pills = []
    for idx, (lbl, act_col) in enumerate(_CAMPAIGN_ACTS):
        cls_parts = ["story-pill"]
        if idx == 5:
            cls_parts.append("dashed")
        if idx == act_idx:
            cls_parts.extend(["active", act_col])
        elif idx < act_idx and act_idx < 5:
            cls_parts.append("past")
        pills.append(f'<span class="{" ".join(cls_parts)}">{_esc(lbl)}</span>')
    beat_txt = _esc(story_beat or main_title)
    return f"""
<header class="page-header accent-{accent}">
  <div class="hdr-tier1">
    <div class="hdr-left">
      <div class="logo-frame"><img class="logo-patch" src="{patch_uri}" alt="81st Patch"></div>
      <div class="logo-frame"><img class="logo-ranger" src="{ranger_uri}" alt="81st Crest"></div>
      <div class="hdr-titles">
        <span class="hdr-eyebrow">{_esc(eyebrow)}</span>
        <span class="hdr-main">{_esc(main_title)}</span>
      </div>
    </div>
    <div class="hdr-right">{b_html}</div>
  </div>
  <div class="hdr-tier2">
    <div class="story-steps">{''.join(pills)}</div>
    <div class="story-beat"><span class="story-beat-lbl">STORY:</span>{beat_txt}</div>
  </div>
</header>
"""


def _render_footer(left_text: str, center_text: str, page_num: int, total_pages: int) -> str:
    mid = f"\n  <span>{_esc(center_text)}</span>" if center_text else ""
    return f"""
<footer class="page-footer">
  <span>{_esc(left_text)}</span>{mid}
  <span>PAGE {page_num:02d} OF {total_pages}</span>
</footer>
"""


def _render_scale_bar_collar(scale_denom: int) -> str:
    if scale_denom == 50000:
        lbls = ("0", "1 km", "2 km", "3 km", "4 km", "5 km (100.0mm)")
    else:
        lbls = ("0", "2 km", "4 km", "6 km", "8 km", "10 km (100.0mm)")
    spans = "".join(f"<span>{l}</span>" for l in lbls)
    return f"""
<div class="lower-left-collar-scale">
  <svg width="100.0mm" height="3.2mm" viewBox="0 0 100 3.2" preserveAspectRatio="xMidYMid meet" style="display:block;">
    <rect x="0" y="0" width="20" height="3.2" fill="#dc2626" stroke="#0f172a" stroke-width="0.3"/>
    <rect x="20" y="0" width="20" height="3.2" fill="#ffffff" stroke="#0f172a" stroke-width="0.3"/>
    <rect x="40" y="0" width="20" height="3.2" fill="#dc2626" stroke="#0f172a" stroke-width="0.3"/>
    <rect x="60" y="0" width="20" height="3.2" fill="#ffffff" stroke="#0f172a" stroke-width="0.3"/>
    <rect x="80" y="0" width="20" height="3.2" fill="#dc2626" stroke="#0f172a" stroke-width="0.3"/>
  </svg>
  <div class="scale-labels-100mm">{spans}</div>
</div>
"""


def _render_window_locator_svg(window: dict[str, Any], locator_uri: str | None = None) -> str:
    """Render Fort Irwin DEM shaded-relief NTC box inset highlighting exact snapped 1:50k/1:100k window."""
    l_xmin, l_xmax, l_ymin, l_ymax = LOCATOR_BOUNDS
    vw = (l_xmax - l_xmin) / 100.0  # 470
    vh = (l_ymax - l_ymin) / 100.0  # 420
    x = (float(window["xmin"]) - l_xmin) / 100.0
    y = (l_ymax - float(window["ymax"])) / 100.0
    w = (float(window["xmax"]) - float(window["xmin"])) / 100.0
    h = (float(window["ymax"]) - float(window["ymin"])) / 100.0
    col = "#dc2626" if window["scale_denom"] == 50000 else "#1d4ed8"
    fill = "rgba(220,38,38,0.09)" if window["scale_denom"] == 50000 else "rgba(29,78,216,0.08)"
    uri = locator_uri or _img_uri(render_ntc_locator_baseplate(BASEPLATES_CACHE_DIR / "ntc_box_locator_base.jpg"))
    mask_d = f"M0,0 H{vw:.1f} V{vh:.1f} H0 Z M{x:.1f},{y:.1f} H{x+w:.1f} V{y+h:.1f} H{x:.1f} Z"
    return f"""
<div class="locator-frame">
  <img src="{uri}" alt="NTC Box Relief Locator">
  <svg viewBox="0 0 {vw:.0f} {vh:.0f}" preserveAspectRatio="xMidYMid meet">
    <path d="{mask_d}" fill="rgba(15,23,42,0.24)" fill-rule="evenodd"/>
    <rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{fill}" stroke="#ffffff" stroke-width="8.0"/>
    <rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="none" stroke="{col}" stroke-width="4.6"/>
  </svg>
</div>
"""


def _render_protractor_map_page(
    *,
    page_num: int,
    total_pages: int,
    accent: str,
    eyebrow: str,
    title: str,
    scenario_badge: str,
    footer_left: str,
    window: dict[str, Any],
    baseplate_jpg: Path,
    svg_inner: str,
    legend_items: Sequence[dict[str, str]],
    blue_dir: str,
    opfor_dir: str,
    orientation_note: str,
    has_viewshed: bool,
    patch_uri: str,
    ranger_uri: str,
    act_idx: int = 0,
    story_beat: str = "",
    collar_orbat_html: str = "",
) -> str:
    parity = "page-even" if page_num % 2 == 0 else "page-odd"
    scale_denom = int(window["scale_denom"])
    scale_badge = "1:50,000" if scale_denom == 50000 else "1:100,000"
    tick_step = int(window["tick_step_m"])

    e_ticks = "".join(f"<span>{(e // 1000) % 100:02d}</span>" for e in range(int(window["xmin"]), int(window["xmax"]) + 1, tick_step))
    n_ticks = "".join(f"<span>{(n // 1000) % 100:02d}</span>" for n in range(int(window["ymax"]), int(window["ymin"]) - 1, -tick_step))

    legend_rows_html = "".join(
        f'<div style="display:flex; align-items:center; gap:0.85mm; font-size:8.05pt; line-height:1.08;">'
        f'{it["svg_icon"]}<span style="color:#0f172a; font-weight:700;">{_esc(it["label"])}</span></div>'
        for it in legend_items
    )
    sc_cls = f"badge-scenario {accent}" if accent in ("red", "amber", "emerald", "violet", "slate") else "badge-scenario"
    sym_flex = "flex:none; display:flex; flex-direction:column; gap:0.45mm;" if collar_orbat_html else "flex:1; display:flex; flex-direction:column; justify-content:space-between; min-height:0;"

    return f"""
<section class="catalog-page {parity}">
  {_render_header(accent, eyebrow, title, [(scenario_badge, sc_cls), (scale_badge, "badge-scale"), ("UNCLASSIFIED // TRAINING USE", "badge-unclass")], patch_uri, ranger_uri, act_idx=act_idx, story_beat=story_beat)}
  <div class="plate-spread-row">
    <div class="plate-map-block">
      <div class="mgrs-easting-row">{e_ticks}</div>
      <div class="plate-mid-row">
        <div class="mgrs-northing-left">{n_ticks}</div>
        <div class="map-frame-protractor">
          <img class="baseplate" src="{_img_uri(baseplate_jpg)}" alt="{_esc(title)}">
          <svg class="tactical-overlay" viewBox="0 0 1800 1200" preserveAspectRatio="xMidYMid meet">
            {svg_inner}
          </svg>
          {_render_scale_bar_collar(scale_denom)}
        </div>
        <div class="mgrs-northing-right">{n_ticks}</div>
      </div>
      <div class="mgrs-easting-row">{e_ticks}</div>
    </div>

    <div class="right-collar-rail">
      <div class="collar-box-accent" style="padding:0; border:0; background:transparent;">
        {_render_window_locator_svg(window)}
      </div>

      <div class="collar-box" style="{sym_flex}">
        <div>
          <div class="collar-hdr" style="color:#991b1b; border-bottom:1pt solid #991b1b; padding-bottom:0.25mm;">PLATE SYMBOLOGY</div>
          <div style="display:flex; flex-direction:column; gap:0.35mm;">{legend_rows_html}</div>
        </div>
        <div style="border-top:0.8pt solid #cbd5e1; padding-top:0.45mm; display:flex; flex-direction:column; gap:0.35mm; font-size:8.05pt;">
          <div style="display:flex; align-items:center; gap:0.9mm;">
            <span style="display:inline-block;width:5.8mm;height:2.2mm;background:#fef3c7;border:0.7pt solid #d97706;flex-shrink:0;"></span>
            <span><strong>18&ndash;25&deg;:</strong> Tracked Only</span>
          </div>
          <div style="display:flex; align-items:center; gap:0.9mm;">
            <span style="display:inline-block;width:5.8mm;height:2.2mm;background:#fee2e2;border:0.7pt solid #b91c1c;flex-shrink:0;"></span>
            <span><strong>&gt;25&deg;:</strong> Dismount Only</span>
          </div>
        </div>
      </div>

      {collar_orbat_html}

      <div class="collar-box" style="display:flex; align-items:center; gap:1.4mm; padding:0.75mm 1.2mm; margin-top:auto; flex-shrink:0;">
        <svg width="32" height="38" viewBox="0 0 38 44" preserveAspectRatio="xMidYMid meet" style="flex-shrink:0;">
          <line x1="19" y1="40" x2="19" y2="6" stroke="#0f172a" stroke-width="2.4"/>
          <polygon points="19,2 13,12 25,12" fill="#0f172a"/>
          <line x1="19" y1="40" x2="29" y2="12" stroke="#0284c7" stroke-width="1.8" stroke-dasharray="3,2"/>
          <text x="8" y="30" font-family="ui-monospace, Menlo, monospace" font-size="12.5" font-weight="900" fill="#0f172a" text-anchor="middle">G</text>
          <text x="31" y="30" font-family="ui-monospace, Menlo, monospace" font-size="12.5" font-weight="900" fill="#0284c7" text-anchor="middle">M</text>
        </svg>
        <div class="mono" style="font-size:8.05pt; line-height:1.12; color:#0f172a;">
          <strong style="color:#92400e;">G-M 11.5&deg;E</strong>
        </div>
      </div>
    </div>
  </div>
  {_render_footer(footer_left, "", page_num, total_pages)}
</section>
"""


def _render_standard_page(
    *,
    page_num: int,
    total_pages: int,
    accent: str,
    eyebrow: str,
    title: str,
    badges: Sequence[tuple[str, str]],
    footer_left: str,
    body_html: str,
    patch_uri: str,
    ranger_uri: str,
    act_idx: int = 0,
    story_beat: str = "",
) -> str:
    parity = "page-even" if page_num % 2 == 0 else "page-odd"
    return f"""
<section class="catalog-page {parity}">
  {_render_header(accent, eyebrow, title, badges, patch_uri, ranger_uri, act_idx=act_idx, story_beat=story_beat)}
  <div class="body-flex">{body_html}</div>
  {_render_footer(footer_left, "UNCLASSIFIED // FOR TRAINING USE ONLY", page_num, total_pages)}
</section>
"""


def _core_sittemp_pts(ecoa_id: str) -> list[tuple[float, float]]:
    gj = _load_json(OUT_DIR / "unified_sittemps" / f"{ecoa_id}.geojson")
    pts: list[tuple[float, float]] = []
    ea_pt: tuple[float, float] | None = None
    # For M3 Central-Hedged Security Zone, frame 1:50k tightly on K4 Whale Guard; Main Body north of N 3904 shows via north OFF-MAP hinge arrows
    m3_guard_only = ecoa_id == "M3_ECOA2_SEC_ZONE_GUARD"
    for f in gj.get("features", []):
        p = f.get("properties") or {}
        if p.get("feature_class") == "ORBAT_UNIT":
            slot = str(p.get("doctrinal_slot", ""))
            if slot == "DTG_RECON":
                continue
            if m3_guard_only and slot not in ("GUARD", "BTG_RECON", "ENGR_OBSTACLE", "MBZ_ATR"):
                continue
            c = f["geometry"]["coordinates"]
            pts.append((float(c[0]), float(c[1])))
        elif p.get("feature_class") == "EA":
            ring = f["geometry"]["coordinates"][0]
            if ring:
                ea_pt = (sum(pt[0] for pt in ring) / len(ring), sum(pt[1] for pt in ring) / len(ring))
    if ea_pt:
        pts.append(ea_pt)
    return pts


def _full_wargame_pts(ecoa_id: str, wg: dict[str, Any]) -> list[tuple[float, float]]:
    gj = _load_json(OUT_DIR / "unified_sittemps" / f"{ecoa_id}.geojson")
    pts: list[tuple[float, float]] = []
    for f in gj.get("features", []):
        p = f.get("properties") or {}
        if p.get("feature_class") == "ORBAT_UNIT":
            c = f["geometry"]["coordinates"]
            pts.append((float(c[0]), float(c[1])))
    exp = wg["isv_exposure"]
    pts.append((float(exp["optimal_dml_xy"][0]), float(exp["optimal_dml_xy"][1])))
    if exp.get("first_df_exposure_xy"):
        pts.append((float(exp["first_df_exposure_xy"][0]), float(exp["first_df_exposure_xy"][1])))
    bpts = wg["bypass_audit"].get("bypass_path_xy", [])
    if bpts:
        pts.extend((float(p[0]), float(p[1])) for p in bpts[:: max(1, len(bpts) // 5)])
    return pts


_ECOA_FILE_ALIASES: dict[str, str] = {
    "ECOA2_24TK_SPOILING": "L3_24_TANK_SPOILING_ATK.geojson",
    "ECOA1_CENTRAL_DAY1": "M1_ECOA1_CENTRAL_DAY1.geojson",
    "ECOA1_CENTRAL_ADAPTED": "M2_ECOA1_CENTRAL_ADAPTED.geojson",
    "ECOA2_WHALE_ADAPTED": "S1_ECOA2_WHALE_ADAPTED.geojson",
}


def _resolve_sittemp_geojson(ecoa_id: str) -> Path:
    alias = _ECOA_FILE_ALIASES.get(ecoa_id)
    if alias:
        aliased = OUT_DIR / "unified_sittemps" / alias
        if aliased.exists():
            return aliased
    exact = OUT_DIR / "unified_sittemps" / f"{ecoa_id}.geojson"
    if exact.exists():
        return exact
    matches = sorted((OUT_DIR / "unified_sittemps").glob(f"*_{ecoa_id}.geojson"))
    if matches:
        return matches[0]
    raise FileNotFoundError(f"GeoJSON not found for {ecoa_id}")


def _full_eventtemp_pts(ev: dict[str, Any]) -> list[tuple[float, float]]:
    g1 = _load_json(_resolve_sittemp_geojson(ev["ecoa1_id"]))
    g2 = _load_json(_resolve_sittemp_geojson(ev["ecoa2_id"]))
    pts: list[tuple[float, float]] = []
    for g in (g1, g2):
        for f in g.get("features", []):
            if (f.get("properties") or {}).get("feature_class") == "ORBAT_UNIT":
                c = f["geometry"]["coordinates"]
                pts.append((float(c[0]), float(c[1])))
    for t in ev.get("tais", []):
        pts.append((float(t["xy"][0]), float(t["xy"][1])))
    return pts


def _trim_equipment_items(raw: Any, max_len: int) -> str:
    """Keep complete comma-separated equipment entries within max_len (zero mid-word or trailing-comma chops)."""
    text = " ".join(_clean_active_qty(raw).split())
    if len(text) <= max_len:
        return text.rstrip(",; ")
    items = [p.strip() for p in text.split(",") if p.strip()]
    if not items:
        return ""
    kept: list[str] = []
    for it in items:
        cand = ", ".join(kept + [it])
        if len(cand) <= max_len:
            kept.append(it)
        else:
            break
    if kept:
        return ", ".join(kept)
    first = items[0]
    if len(first) <= max_len:
        return first
    cut = first[:max_len]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;/-")


def _unit_mgrs_table_html(unit_rows: Sequence[dict[str, Any]], max_rows: int = 12, compact: bool = False) -> str:
    trs = []
    for r in unit_rows[:max_rows]:
        st = r["status"]
        tag_cls = "amber" if st == "confirmed" else "red"
        loc = r["mgrs"] if r.get("on_map", True) else f"{r['mgrs']} [OFF-MAP]"
        fr_km = float(r.get("frontage_km") or 0.0)
        role_clean = human_role_name(str(r["role"]))
        role_txt = f"{role_clean} ({fr_km:.1f}k)" if fr_km >= 0.4 else role_clean
        eq_txt = _trim_equipment_items(r["equipment"], 28 if compact else 34)
        u_ico = milstd_icon_for_unit(
            str(r["short_label"]), role=str(r["role"]), faction="OPFOR", width_px=12, height_px=10, block=False,
        )
        trs.append(
            f"<tr>"
            f"<td style='white-space:nowrap;'>{u_ico}<strong>{_esc(r['short_label'])}</strong></td>"
            f"<td><span class='tag {tag_cls}'>{_esc(st.upper()[:4])}</span></td>"
            f"<td>{_esc(role_txt)}</td>"
            f"<td>{_esc(eq_txt)}</td>"
            f"<td>{render_slant_bar_html(r['bda_pct'])}</td>"
            f"<td class='mono'>{_esc(loc)}</td>"
            f"</tr>"
        )
    tbl_cls = "tbl-compact" if compact else "tbl"
    return f"""
    <table class="{tbl_cls}">
      <thead><tr><th>OPFOR Unit</th><th>Conf</th><th>Role</th><th>Equipment (Est. Qty)</th><th>Slant</th><th>MGRS Grid</th></tr></thead>
      <tbody>{''.join(trs)}</tbody>
    </table>
    """


def _rcp_table_html(wg: dict[str, Any]) -> str:
    trs = []
    for p in wg["rcp"]["pillars"]:
        adv = p["advantage"]
        lbl_badge, cls = human_edge_badge(adv, p["blue_wcp"])
        bal = human_ratio_label(p["blue_wcp"], p["red_wcp"], p["ratio"])
        pname = human_pillar_name(p["pillar"])
        trs.append(
            f"<tr><td><strong>{_esc(pname)}</strong></td><td>{render_tug_bar_html(p['blue_wcp'], p['red_wcp'])}</td>"
            f"<td><strong>{_esc(bal)}</strong></td><td><span class='tag {cls}'>{_esc(lbl_badge)}</span></td></tr>"
        )
    return f"""
    <table class="tbl">
      <thead><tr><th>Warfighting Area</th><th>Blue : Red</th><th>Force Balance</th><th>Edge</th></tr></thead>
      <tbody>{''.join(trs)}</tbody>
    </table>
    """


def _eventtemp_back_body_html(
    ev: dict[str, Any],
    diag_matrix: str,
    left_so_what_html: str,
    right_so_what_html: str,
    nogo_lead_text: str,
    ev_tp_html: str = "",
) -> str:
    """Render shared native Step-4b Event Matrix + HPTL back-page layout."""
    no_go_tpls = [t for t in ev["time_phase_lines"] if t["status"] == "BLOCKED_NO_GO"]
    nogo_mgrs = no_go_tpls[0]["mgrs"] if no_go_tpls else "NV 497 038"
    hptl_rows = "".join(
        f"<tr><td>{milstd_icon_for_unit(h['short_label'], faction='OPFOR', width_px=13, height_px=11, block=False)}"
        f"<strong>#{h['rank']} {_esc(h['short_label'])}</strong><br/>{_esc(_clean_active_qty(h['equipment_summary']))}</td>"
        f"<td>{render_slant_bar_html(h['payoff_score'])}</td>"
        f"<td>{_esc(h['attack_guidance'])} ({_esc(str(h['preferred_system']).replace('2-146 FA', 'DS FA'))})</td></tr>"
        for h in ev["hptl"][:6]
    )
    return f"""
    <div class="grid-side-wide">
      <div class="card">
        <h2>Vector Event Matrix &amp; Decision Support Matrix (DSM)</h2>
        <div class="diag-fill">{diag_matrix}</div>
        {left_so_what_html}
      </div>
      <div class="card-shaded">
        <h2>Asymmetric Trafficability Finding &amp; Top 6 HPTL Targets</h2>
        <div style="padding:1.2mm 1.8mm;border:1.2pt solid #b91c1c;border-radius:4px;background:#fef2f2;margin-bottom:1.2mm;font-size:8.4pt;">
          <strong>Why ISVs Win Terrain Tempo:</strong> {len(no_go_tpls)} {nogo_lead_text} (<strong>IMPASSABLE NO-GO</strong> at John Wayne Pass <span class="mono">{_esc(nogo_mgrs)}</span>) while <strong>M1301 ISV</strong> climbs the defile cleanly.
        </div>
        <table class="tbl-compact">
          <thead><tr><th>Rank / Target</th><th>Payoff</th><th>Attack Guidance &amp; Preferred System</th></tr></thead>
          <tbody>{hptl_rows}</tbody>
        </table>
        {right_so_what_html}
        {ev_tp_html}
      </div>
    </div>
    """


def build_compiled_catalog(
    out_dir: str | Path = CATALOG_OUT_DIR,
    publish_pdf_path: str | Path | None = PUBLISHED_PDF_PATH,
) -> dict[str, Any]:
    """Compile the 52-page (26-duplex-sheet) DB-backed 11x17 Hybrid 1:50k/1:100k NTC Threat Template Catalog."""
    out_base = Path(out_dir)
    out_base.mkdir(parents=True, exist_ok=True)
    BASEPLATES_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    patch_uri = _img_uri(LEGACY_ASSETS_DIR / "81st_ABCT_Unit_Insignia.svg")
    ranger_uri = _img_uri(LEGACY_ASSETS_DIR / "81st_Ranger_logo.svg")
    db_sha = _sha256(DEFAULT_DB_PATH)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%MZ")

    with IPBFoundationDB() as db:
        audit = db.integrity_audit()
        recon_standoffs = db.get_recon_standoffs()
        asym_corridors = db.get_isv_asymmetric_corridors()
        call_deltas = db.get_call_vs_mbct_matrix()
        nais = db.get_quadrant_nais()
        vehicles = [
            dict(r)
            for r in db.conn.execute(
                """SELECT vehicle_id, short_name, faction, category, mobility_class,
                          max_slope_deg, road_tether_m, df_eff_range_m, atgm_range_m,
                          if_max_range_m, ada_range_m, dwell_limber_s, primary_weapon
                   FROM vehicles
                   WHERE vehicle_id IN ('M1301_ISV','HOW_M777A2','ATGM_JAVELIN','T_90M','BMP_3M','BTR_80A','SPH_2S19M1','HOW_2A65','ADA_PANTSIR_S1','ATGM_KORNET')
                   ORDER BY faction, category, vehicle_id"""
            ).fetchall()
        ]

        # Preload verified Phase 1-4 JSONs
        p1_list = _load_json(OUT_DIR / "unified_sittemps" / "phase1_qualification_report.json")
        p1_by_id = {r["ecoa_id"]: r for r in p1_list}
        w1 = _load_json(OUT_DIR / "wargame_reports" / "W1_1_204_BN_VS_21APC_WHALE.json")
        w2 = _load_json(OUT_DIR / "wargame_reports" / "W2_81MBCT_VS_21APC_CENTRAL_DAY1.json")
        w3 = _load_json(OUT_DIR / "wargame_reports" / "W3_81MBCT_VS_21APC_CENTRAL_ADAPTED.json")
        w4 = _load_json(OUT_DIR / "wargame_reports" / "W4_81MBCT_VS_111IFV_CENTRAL.json")
        w5 = _load_json(OUT_DIR / "wargame_reports" / "W5_81MBCT_VS_12MTZD_GRANITE.json")
        e1 = _load_json(OUT_DIR / "event_temps" / "E1_DAY1_VS_ADAPTED_CENTRAL.json")
        e2 = _load_json(OUT_DIR / "event_temps" / "E2_OPT1_CENTRAL_VS_OPT2_WHALE.json")
        e3 = _load_json(OUT_DIR / "event_temps" / "E3_CAMPAIGN_DEFENSE_VS_24TK_ATK.json")
        c3 = _load_json(OUT_DIR / "campaign_reports" / "C3_FULL_96HR_NTC_CAMPAIGN_ARC.json")
        lidar_path = OUT_DIR / "wargame_reports" / "lidar_microterrain_anomalies.json"
        lidar_microterrain = _load_json(lidar_path) if lidar_path.exists() else {}
        north_march = _load_json(OUT_DIR / "wargame_reports" / "northern_march_event_template.json")
        s5_plates = _ensure_sheet5_plates()

        # Helper builders for 1:50k SITTEMP and 1:100k Wargame/EventTemp overlays + baseplates
        _sittemp_cfg = {
            "M3_ECOA2_SEC_ZONE_GUARD": ("SEC_ZONE_COUNTER_RECON", "ADAPTED_MBCT", "red", w1, "WHALE GAP SECURITY ZONE // NESTED BTG -> BN -> CO/BTY TASK & PURPOSE MATRIX (* OFF-MAP 1:50k)"),
            "S1_ECOA2_WHALE_ADAPTED": ("BTG_AREA_DEFENSE", "ADAPTED_MBCT", "red", w1, "WHALE ADAPTED MAIN DEFENSE // NESTED BTG -> BN -> CO/BTY TASK & PURPOSE MATRIX (* OFF-MAP 1:50k)"),
            "M1_ECOA1_CENTRAL_DAY1": ("BTG_AREA_DEFENSE", "UNADAPTED_DAY1", "amber", w2, "DAY-1 CENTRAL UNADAPTED // NESTED BTG -> BN -> CO/BTY TASK & PURPOSE MATRIX (* OFF-MAP 1:50k)"),
            "M2_ECOA1_CENTRAL_ADAPTED": ("BTG_AREA_DEFENSE", "ADAPTED_MBCT", "amber", w3, "DAY-2 CENTRAL ADAPTED // NESTED BTG -> BN -> CO/BTY TASK & PURPOSE MATRIX (* OFF-MAP 1:50k)"),
            "L3_24_TANK_SPOILING_ATK": ("BTG_INTEGRATED_ATTACK", "ADAPTED_MBCT", "violet", None, "24th TANK SPOILING ATTACK // NESTED BTG -> BN -> CO/BTY TASK & PURPOSE MATRIX (* OFF-MAP 1:50k)"),
            "L2_12_MTZD_GRANITE": ("BTG_AREA_DEFENSE", "ADAPTED_MBCT", "emerald", w5, "12th MOTORIZED RELIEF (GRANITE PASS) // NESTED BTG -> BN -> CO/BTY TASK & PURPOSE MATRIX (* OFF-MAP 1:50k)"),
            "L1_111_IFV_CENTRAL": ("BTG_AREA_DEFENSE", "ADAPTED_MBCT", "slate", w4, "APPENDIX A: 111th TRACKED IFV // NESTED BTG -> BN -> CO/BTY TASK & PURPOSE MATRIX (* OFF-MAP 1:50k)"),
        }
        _wg_tp_titles = {
            "W1_1_204_BN_VS_21APC_WHALE": "WHALE GAP DEFENSE & SOUTH BYPASS SEAM (21st APC BTG vs 81st MBCT) // THREAT & CAPABILITY MATRIX",
            "W2_81MBCT_VS_21APC_CENTRAL_DAY1": "DAY-1 CENTRAL DEFENSE & >18° SADDLE SEAM (21st APC vs 81st MBCT) // THREAT & CAPABILITY MATRIX",
            "W3_81MBCT_VS_21APC_CENTRAL_ADAPTED": "DAY-2 ADAPTED DEFENSE & >18° SADDLE SEAM (21st APC vs 81st MBCT) // THREAT & CAPABILITY MATRIX",
            "W5_81MBCT_VS_12MTZD_GRANITE": "GRANITE PASS RELIEF & >18° RIDGE SEAM (12th MTZD vs 81st MBCT) // THREAT & CAPABILITY MATRIX",
            "W4_81MBCT_VS_111IFV_CENTRAL": "APPENDIX A TRACKED IFV & >25° CRAGS SEAM (111th IFV vs 81st MBCT) // THREAT & CAPABILITY MATRIX",
        }

        def _prep_sittemp(ecoa_id: str, viewshed_ops: Sequence[str]) -> dict[str, Any]:
            gj_p = OUT_DIR / "unified_sittemps" / f"{ecoa_id}.geojson"
            meta_p = OUT_DIR / "unified_sittemps" / f"{ecoa_id}.png.meta.json"
            win = compute_snapped_protractor_window(_core_sittemp_pts(ecoa_id), 50000)
            jpg_p = render_protractor_baseplate(win, BASEPLATES_CACHE_DIR / f"{ecoa_id}_50k.jpg", viewshed_ops=viewshed_ops)
            svg_in, leg, off_map, urows = compile_sittemp_overlay_svg(ecoa_id, gj_p, meta_p, db, win)
            miv_summary = summarize_sittemp_micro_iv_and_trps(gj_p)
            dt_id, ad_ph, acc, wg_ref, tp_title = _sittemp_cfg.get(
                ecoa_id, ("BTG_AREA_DEFENSE", "ADAPTED_MBCT", "red", None, None),
            )
            so_what = render_sittemp_bottom_so_what_html(ecoa_id, wg_ref, accent=acc)
            miv_bar = render_cmbs_micro_iv_trp_bar_html(miv_summary, accent=acc)
            tp_html = build_company_task_purpose_html(
                ecoa_id, gj_p, db, win, dt_id, ad_ph, accent=acc, so_what_html=so_what,
                display_title=tp_title, micro_iv_bar_html=miv_bar,
            )
            return {
                "ecoa_id": ecoa_id, "gj_path": gj_p, "tp_html": tp_html, "miv": miv_summary,
                "win": win, "jpg": jpg_p, "svg": svg_in, "leg": leg,
                "off_map": off_map, "urows": urows, "rep": p1_by_id[ecoa_id],
            }

        def _prep_wargame(wg_id: str, ecoa_id: str, wg_obj: dict[str, Any]) -> dict[str, Any]:
            gj_p = OUT_DIR / "unified_sittemps" / f"{ecoa_id}.geojson"
            meta_p = OUT_DIR / "wargame_reports" / f"{wg_id}.png.meta.json"
            win = compute_snapped_protractor_window(_full_wargame_pts(ecoa_id, wg_obj), 100000)
            jpg_p = render_protractor_baseplate(win, BASEPLATES_CACHE_DIR / f"{wg_id}_100k.jpg", viewshed_ops=())
            svg_in, leg, urows = compile_wargame_overlay_svg(wg_id, wg_obj, gj_p, meta_p, db, win)
            return {"win": win, "jpg": jpg_p, "svg": svg_in, "leg": leg, "urows": urows, "wg": wg_obj}

        def _prep_eventtemp(ev_id: str, ev_obj: dict[str, Any]) -> dict[str, Any]:
            g1_p = _resolve_sittemp_geojson(ev_obj["ecoa1_id"])
            g2_p = _resolve_sittemp_geojson(ev_obj["ecoa2_id"])
            meta_p = OUT_DIR / "event_temps" / f"{ev_id}_plate.png.meta.json"
            win = compute_snapped_protractor_window(_full_eventtemp_pts(ev_obj), 100000)
            jpg_p = render_protractor_baseplate(win, BASEPLATES_CACHE_DIR / f"{ev_id}_100k.jpg", viewshed_ops=())
            svg_in, leg = compile_eventtemp_overlay_svg(ev_id, ev_obj, g1_p, g2_p, meta_p, db, win)
            return {"win": win, "jpg": jpg_p, "svg": svg_in, "leg": leg, "ev": ev_obj}

        s_m3 = _prep_sittemp("M3_ECOA2_SEC_ZONE_GUARD", ())
        s_s1 = _prep_sittemp("S1_ECOA2_WHALE_ADAPTED", ())
        s_m1 = _prep_sittemp("M1_ECOA1_CENTRAL_DAY1", ())
        s_m2 = _prep_sittemp("M2_ECOA1_CENTRAL_ADAPTED", ())
        s_l1 = _prep_sittemp("L1_111_IFV_CENTRAL", ())
        s_l3 = _prep_sittemp("L3_24_TANK_SPOILING_ATK", ())
        s_l2 = _prep_sittemp("L2_12_MTZD_GRANITE", ())

        s_w1 = _prep_wargame("W1_1_204_BN_VS_21APC_WHALE", "S1_ECOA2_WHALE_ADAPTED", w1)
        s_w2 = _prep_wargame("W2_81MBCT_VS_21APC_CENTRAL_DAY1", "M1_ECOA1_CENTRAL_DAY1", w2)
        s_w3 = _prep_wargame("W3_81MBCT_VS_21APC_CENTRAL_ADAPTED", "M2_ECOA1_CENTRAL_ADAPTED", w3)
        s_w4 = _prep_wargame("W4_81MBCT_VS_111IFV_CENTRAL", "L1_111_IFV_CENTRAL", w4)
        s_w5 = _prep_wargame("W5_81MBCT_VS_12MTZD_GRANITE", "L2_12_MTZD_GRANITE", w5)
        s_e1 = _prep_eventtemp("E1_DAY1_VS_ADAPTED_CENTRAL", e1)
        s_e2 = _prep_eventtemp("E2_OPT1_CENTRAL_VS_OPT2_WHALE", e2)
        s_e3 = _prep_eventtemp("E3_CAMPAIGN_DEFENSE_VS_24TK_ATK", e3)

        collar_21 = render_collar_mini_orbat_html(db, "BTG_21_MECH_APC", max_children=12)
        collar_24 = render_collar_mini_orbat_html(db, "BTG_24_TANK", max_children=12)
        collar_12 = render_collar_mini_orbat_html(db, "BTG_12_MTZD", max_children=12)
        collar_111 = render_collar_mini_orbat_html(db, "BTG_111_MECH_IFV", max_children=12)

        diag_blue_orbat = render_print_orbat_html(
            db, "BDE_81_MBCT", mode="full_mbct", extra_bottom_html=render_p02_mbct_so_what_html(),
        )
        p03_oom_front = render_fullpage_vector_doctemp_html("BTG_ORDER_OF_MARCH_MOVEMENT_TO_MANEUVER.svg")
        p04_oom_back = render_p04_back_order_of_march(db)
        p05_ad_front = render_fullpage_vector_doctemp_html("BTG_AREA_DEFENSE_MECH_IFV.svg")
        p06_ad_back = render_p06_back_area_defense(db)
        p07_sz_front = render_fullpage_vector_doctemp_html("SEC_ZONE_COUNTER_RECON_MECH_APC.svg")
        p08_sz_back = render_p08_back_seczone(db)
        p09_md_front = render_fullpage_vector_doctemp_html("BTG_MANEUVER_DEFENSE_MECH_IFV.svg")
        p10_md_back = render_p10_back_maneuver_defense(db)
        p11_ia_front = render_fullpage_vector_doctemp_html("BTG_INTEGRATED_ATTACK_TANK.svg")
        p12_ia_back = render_p12_back_integrated_attack(db)
        p13_da_front = render_fullpage_vector_doctemp_html("BTG_DISPERSED_ATTACK_MTZD.svg")
        p14_da_back = render_p14_back_dispersed_attack(db)
        diag_tt_ia = render_print_threattemp_html(db, "BTG_24_TANK", "BTG_INTEGRATED_ATTACK", compact=True)
        diag_e1_matrix = render_print_event_matrix_html(
            e1,
            matrix_subtitle="1. EVENT MATRIX — 10 DISCRIMINATING QUADRANT NAIs (DAY-1 VALLEY vs ADAPTED RIDGE)",
            ecoa1_label="Day-1 Valley",
            ecoa2_label="Adapted Ridge",
            ecoa1_tag="DAY-1",
            ecoa2_tag="ADAPTED",
        )
        diag_e2_matrix = render_print_event_matrix_html(
            e2,
            matrix_subtitle="1. EVENT MATRIX — 10 DISCRIMINATING QUADRANT NAIs (CENTRAL DEFENSE vs WHALE HOOK)",
            ecoa1_label="Central Defense",
            ecoa2_label="Whale Hook",
            ecoa1_tag="CENTRAL",
            ecoa2_tag="WHALE",
        )
        diag_e3_matrix = render_print_event_matrix_html(
            e3,
            matrix_subtitle="1. EVENT MATRIX — 10 DISCRIMINATING QUADRANT NAIs (WHALE DEFENSE vs 24th TANK ATTACK)",
            ecoa1_label="Whale Defense",
            ecoa2_label="24th Tank Attack",
            ecoa1_tag="DEFENSE",
            ecoa2_tag="24TK ATK",
        )
        p04_btg_matrix_html = render_p04_btg_variant_matrix_html(db)

    total_pages = 56
    pages: list[str] = []

    # ==================================================================
    # ACT 0: PRE-LD BASELINE, 6 LAMINATED 2-SIDED L0 DOCTEMPs (Sh 2-7), LiDAR/DOORS (Sh 8), 96-HR (Sh 9), 12-COA MARCH/RULERS/ACCORDION/MAREY (Sh 10-11), T+0->T+4 (Sh 12-13) & E2 (Sh 14)
    # ==================================================================
    _nm_sc_op1 = (north_march.get("scenarios") or {}).get("OPORD_ECOA1") or {}
    _nm_sc_op1m = (north_march.get("scenarios") or {}).get("OPORD_ECOA1_MOB") or {}
    _nm_sc_ntc1 = (north_march.get("scenarios") or {}).get("NTC_ECOA1") or {}
    _nm_op_warn = int(round(float(_nm_sc_op1.get("warning_lead_min", 244.0))))
    _nm_ntc_warn = int(round(float(_nm_sc_ntc1.get("warning_lead_min", 64.0))))
    _nm_warn_drop = int(round((1.0 - _nm_ntc_warn / max(1, _nm_op_warn)) * 100.0))
    _nm_op_c1 = _fmt_h_min(_nm_sc_op1.get("razish_or_whale_contact_min", 248.0))
    _nm_ntc_c1 = _fmt_h_min(_nm_sc_ntc1.get("razish_or_whale_contact_min", 162.0))
    _nm_op_fork = _fmt_h_min(_nm_sc_op1.get("barasu_fork_min", 136.0))
    _nm_t2_st = _march_stat_at_t(north_march, 260, "OPORD_ECOA1")
    _nm_t3_st = _march_stat_at_t(north_march, 320, "OPORD_ECOA1")
    _nm_t3_mob = _march_stat_at_t(north_march, 320, "OPORD_ECOA1_MOB")
    _nm_dism_area = int(round(float(_nm_t3_st.get("dismounted_squads", 81) or 81)))
    _nm_dism_mob = int(round(float(_nm_t3_mob.get("dismounted_squads", 27) or 27)))
    _nm_t2_gap = float(_nm_t2_st.get("main_to_2ech_km", 11.5) or 11.5)
    _nm_t3_gap = float(_nm_t3_st.get("main_to_2ech_km", 11.8) or 11.8)
    _nm_dism = _nm_dism_area
    _nm_rec_w = float(_nm_t3_st.get("recon_spread_km", 10.1) or 10.1)

    sheet_rows = [
        ("Sh 1 (P01-P02)", "ACT 0: Campaign Cover & Force Math", "6-Act 56p Story Index & DB Standoffs | 81st MBCT ORBAT, ODIN WEG & CALL"),
        ("Sh 2 (P03-P04)", "ACT 0: L0 Card #1 — Order of March", "Full-Bleed 3-Stage Order of March (Front) | Line-and-Block ORBAT, 6-Blk & WHY (Back)"),
        ("Sh 3 (P05-P06)", "ACT 0: L0 Card #2 — Area Defense", "Full-Bleed Multi-BN Area Def & 3x UAV (Front) | 10-Unit ORBAT, T&P, CALL & DPs (Back)"),
        ("Sh 4 (P07-P08)", "ACT 0: L0 Card #3 — Security Zone", "Full-Bleed Counter-Recon Screen/Guard (Front) | 8-Unit ORBAT, Zone T&P & Handover DPs"),
        ("Sh 5 (P09-P10)", "ACT 0: L0 Card #4 — Maneuver Def", "Full-Bleed Sequential Delay & CATK (Front) | 10-Unit ORBAT, Area vs Maneuver S2 Key"),
        ("Sh 6 (P11-P12)", "ACT 0: L0 Card #5 — Integrated Atk", "Full-Bleed Massed Breach & 214th Spearhead (Front) | 10-Unit ORBAT, Breach Wave T&P & DPs"),
        ("Sh 7 (P13-P14)", "ACT 0: L0 Card #6 — Dispersed Atk", "Full-Bleed 3-Axis Seam Infil & Bypass (Front) | 10-Unit ORBAT, Int vs Dispersed S2 Key"),
        ("Sh 8 (P15-P16)", "ACT 0: Terrain LiDAR & 5 Doors", "60x50k Mobility Atlas, LiDAR VRM & 4-BTG | 5 Entry Doors, 6 PAAs, 10 E-NAIs & Sentinels"),
        ("Sh 9 (P17-P18)", "ACT 0: 96-Hr Multi-Echelon Arc", "BTG Day-by-Day & Nested BN Campaign Matrix | Strength Decay, EW Tier & DPs"),
        ("Sh 10 (P19-P20)", "ACT 0: 12-COA March & Rulers", f"TAA NORTH 12-COA Map ({_nm_op_warn}m->{_nm_ntc_warn}m, -{_nm_warn_drop}%) | Full-Width Column Rulers & BN Matrix"),
        ("Sh 11 (P21-P22)", "ACT 0: Gate Accordion & Marey", "Full-Width Gate Accordion Strip + C2/Radar Why | Full-Page Dual Marey w/ Fwd CP & TOC"),
        ("Sh 12 (P23-P24)", "ACT 0: Dedicated T+0 & T+1 Plates", "Full-Page T+0 PL PENELOPE Clock Start | Full-Page T+1 <200m Sandwiched Squeeze"),
        ("Sh 13 (P25-P26)", "ACT 0: Dedicated T+3 & T+4 Plates", f"Full-Page T+3 Contact ({_nm_dism_area} Area · {_nm_dism_mob} Mob) | Full-Page T+4 {_nm_t3_gap:.1f}k 2E Depth & PAA-4"),
        ("Sh 14 (P27-P28)", "ACT 0: ECOA 1 vs ECOA 2 (1:100k)", "Central MLCOA vs Whale Branch EventMap | 10-NAI Trigger Matrix, HPTL & T&P"),
        ("Sh 15 (P29-P30)", "PH 1.1 · ECOA 2 (Whale, 1:100k)", "ECOA 2 Branch: 21st APC Whale Array & South Seam (BDE 0.84:1 | 1x BN 0.92:1)"),
        ("Sh 16 (P31-P32)", "PH 1.2 · ECOA 1 (MLCOA) D+0 (50k)", "Standard NTC D+0: 211th Guard at K4 + BTG Main Body North on Siberia/K1 Hinge"),
        ("Sh 17 (P33-P34)", "PH 1.3 · ECOA 2 (Whale, 1:50k)", "ECOA 2 Full Southern Commit: Whole 21st BTG South of Siberia (Razish Light)"),
        ("Sh 18 (P35-P36)", "PH 2.1 · ECOA 1 (MLCOA) Day-1", "ECOA 1 Unadapted Central Overview (1:100k) | Open-Saddle Playbook & Balance"),
        ("Sh 19 (P37-P38)", "PH 2.2 · ECOA 1 (MLCOA) Day-1", "ECOA 1 K1 Highway Keyholes (1:50k) + Collar ORBAT | MGRS Key & 3-Ech T&P"),
        ("Sh 20 (P39-P40)", "PH 2.3 · ECOA 1 Day-1 -> Day-2", "Shift Detection EventMap (1:100k) | >400m Flank Shift Matrix, DSM & HPTL"),
        ("Sh 21 (P41-P42)", "PH 2.4 · ECOA 1 (MLCOA) Day-2", "ECOA 1 Adapted Central Overview (1:100k) | Day-1 vs Day-2 & Counterfire Duel"),
        ("Sh 22 (P43-P44)", "PH 2.5 · ECOA 1 (MLCOA) Day-2", "ECOA 1 Shifted Wadi BPs (1:50k) + Collar ORBAT | >400m Vote Deltas & T&P"),
        ("Sh 23 (P45-P46)", "PH 3.1 · ECOA 2 vs ECOA 3 (100k)", "Whale vs 24th Tank MDCOA Trigger EventMap | Tank Trigger DSM, HPTL & T&P"),
        ("Sh 24 (P47-P48)", "PH 3.2 · ECOA 3 (MDCOA) 24th Tk", "24th Tank T-90M/BMP-3M Spoiling Attack (1:50k) | MGRS Key & Attack DOCTEMP"),
        ("Sh 25 (P49-P50)", "PH 4.1 · ECOA 4 (Sequel) Granite", "12th MTZD Granite >18° Ridge Seam (1:100k) | Triple Edge, Tank DSM & T&P"),
        ("Sh 26 (P51-P52)", "PH 4.2 · ECOA 4 (Sequel) Granite", "K6 Granite Pass Relief (1:50k) + Collar ORBAT | M777A2 vs 2A65 +30s CF Flip"),
        ("Sh 27 (P53-P54)", "APPX · ECOA 1-IFV (Variant, 100k)", "If Tracked IFV: 111th BMP-3M/T-90M North K8 CHOD Crags Seam (8.1:1 Javelin)"),
        ("Sh 28 (P55-P56)", "APPX · ECOA 1-IFV (Variant, 50k)", "111th BMP-3M Valley BPs + Collar ORBAT | MGRS Key, Overmatch Audit & T&P"),
    ]
    _doctemp_human = {
        "SEC_ZONE_COUNTER_RECON": "Security Zone Counter-Recon",
        "BTG_AREA_DEFENSE": "BTG Area Defense",
        "BTG_MANEUVER_DEFENSE": "BTG Maneuver Defense",
        "BTG_DISPERSED_ATTACK": "BTG Dispersed Attack",
        "BTG_INTEGRATED_ATTACK": "BTG Integrated Attack",
        "MIBN_RECON_ATTACK": "MIBN Recon Attack",
        "BTG_RECON_COMPANY": "BTG Recon Company",
        "DTG_RECON_DETACHMENT": "DTG Recon Detachment",
    }
    p01_body = f"""
    <div class="kpi-strip">
      <div class="kpi"><div class="kpi-lbl">Foundation DB SHA-256</div><div class="kpi-val mono">{db_sha[:16]}...</div></div>
      <div class="kpi emerald"><div class="kpi-lbl">Protractor Hybrid Scale</div><div class="kpi-val">1:50k (BP) &amp; 1:100k (Bypass)</div></div>
      <div class="kpi red"><div class="kpi-lbl">ORBAT &amp; Vehicles</div><div class="kpi-val">{audit['table_counts']['orbat_units']} Units / {audit['table_counts']['vehicles']} Veh</div></div>
      <div class="kpi amber"><div class="kpi-lbl">Terrain &amp; Collection</div><div class="kpi-val">{audit['table_counts']['mobility_corridors']} MCs / {audit['table_counts']['quadrant_nais']} NAIs</div></div>
    </div>
    {render_cover_story_flow_52p_html()}
    <div class="grid-2">
      <div class="card" style="padding:0.85mm 1.5mm;">
        <h2 style="margin-bottom:0.45mm;">Chronological 28-Sheet (56-Page) Duplex Campaign Book Index</h2>
        <table class="tbl-compact" style="line-height:1.10;font-size:8.0pt;">
          <thead><tr><th style="padding:0.25mm 0.75mm;">Sheet / Pages</th><th style="padding:0.25mm 0.75mm;">Campaign Act / Beat</th><th style="padding:0.25mm 0.75mm;">Protractor Map / DOCTEMP (Front) &amp; ORBAT / S2 Playbook (Back)</th></tr></thead>
          <tbody>
            {''.join(f"<tr><td style='white-space:nowrap;padding:0.15mm 0.75mm;'><strong>{_esc(s)}</strong></td><td style='white-space:nowrap;padding:0.15mm 0.75mm;'>{_esc(f)}</td><td style='padding:0.15mm 0.75mm;'>{_esc(d)}</td></tr>" for s, f, d in sheet_rows)}
          </tbody>
        </table>
      </div>
      <div class="card-shaded">
        <h2>DB 1 // Unclipped Doctrinal Recon &amp; Zone Standoff Table</h2>
        <table class="tbl">
          <thead><tr><th>DOCTEMP</th><th>BN-Obs</th><th>FEBA-BTG Rec</th><th>BTG-DTG Rec</th><th>Depth</th></tr></thead>
          <tbody>
            {''.join(f"<tr><td><strong>{_esc(_doctemp_human.get(r['doctemp_id'], str(r['doctemp_id']).replace('_', ' ').title()))}</strong> <span class='tag blue'>{_esc(r['category'])}</span></td><td>{_esc(r['bn_to_obs_km'])} km</td><td>{_esc(r['feba_to_btg_recon_km'])} km</td><td>{_esc(r['btg_to_dtg_recon_km'])} km</td><td><strong>{_esc(r['total_depth_km'])} km</strong></td></tr>" for r in recon_standoffs)}
          </tbody>
        </table>
        <div style="margin-top:2mm; padding:2mm 2.6mm; border:1pt solid #1d4ed8; border-radius:4px; background:#eff6ff; font-size:8.4pt;">
          <strong>How to Use This Campaign Book on 11&times;17 Duplex Print:</strong><br>
          &bull; <strong>6 Laminated 2-Sided L0 DOCTEMP TOC Cards (Sheets 2&ndash;7):</strong> Order of March, Area Defense, Security Zone, Maneuver Defense, <strong>Integrated Attack</strong> &amp; <strong>Dispersed Attack</strong> &mdash; pure 1:1 km vector template (Front, &ge;9.3 pt) + DB-verified Line-and-Block ORBAT, T&amp;P &amp; S2 Discriminators (Back).<br>
          &bull; <strong>Read Straight Front-to-Back (Act 0 &rarr; Phase 4):</strong> Every operational act moves from <strong>1:100k Decision / Bypass Overview</strong> (36&times;24 km) straight into the <strong>1:50k Close Fight</strong> (18&times;12 km).<br>
          &bull; Compiled from <code>ntc_ipb_foundation.sqlite</code> (FK errors: {len(audit['fk_errors'])} | {now_str}).
        </div>
        <div class="sowhat-box blue" style="margin-top:2.0mm;">
          <div class="sowhat-hdr">QUICK JUMP BY BN S2 / S3 QUESTION</div>
          <ul class="sowhat-list">
            <li><strong>6 Laminated 2-Sided Vector L0 DOCTEMP Cards (Def + Integrated &amp; Dispersed Atk)?</strong> &rarr; <strong>Sheets 2–7 (P03–P14)</strong></li>
            <li><strong>LiDAR VRM, 5 Entry Doors/PAAs, 96-Hr Arc, 12-COA March, Rulers, Accordion, Marey &amp; T+0&rarr;T+4?</strong> &rarr; <strong>Sheets 8–13 (P15–P26)</strong></li>
            <li><strong>ECOA 1 (Central MLCOA) vs ECOA 2 (Whale Branch) at D-0?</strong> &rarr; <strong>Sheet 14 (P27–P28)</strong></li>
            <li><strong>ECOA 1 D+0 Whale Guard Hinge vs ECOA 2 Full Southern Commit?</strong> &rarr; <strong>Sheets 15–17 (P29–P34)</strong></li>
            <li><strong>ECOA 1 (MLCOA): Has 21st APC shifted Day-1 &rarr; Day-2 (&gt;400m)?</strong> &rarr; <strong>Sheets 18–22 (P35–P44)</strong></li>
            <li><strong>ECOA 3 (24th Tank MDCOA), ECOA 4 (Granite) or ECOA 1-IFV?</strong> &rarr; <strong>Sheets 23–28 (P45–P56)</strong></li>
          </ul>
        </div>
      </div>
    </div>
    """
    pages.append(_render_standard_page(
        page_num=1, total_pages=total_pages, accent="blue", act_idx=0,
        story_beat="Sheet 1 opens the 28-sheet (56-page) BN S2/S3 campaign book from 6 laminated 2-sided vector DOCTEMP cards (Defense + Offense) through Phase 4 Granite Pass.",
        eyebrow="SHEET 1 FRONT // ACT 0: 81st MBCT (ISV) CAMPAIGN THREAT TEMPLATE BOOK",
        title="FIRST-MBCT NTC CAMPAIGN THREAT BOOK (CHRONOLOGICAL 6-ACT S2/S3 EDITION)",
        badges=[("28 DUPLEX SHEETS | 11x17", "badge-scenario"), ("1:50,000 + 1:100,000", "badge-scale"), ("UNCLASSIFIED // TRAINING", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // DB-COMPILED CAMPAIGN BOOK",
        body_html=p01_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P02: Friendly ORBAT + ODIN WEG + CALL Deltas
    p02_body = f"""
    <div class="grid-side-wide">
      <div class="card">
        <h2>Friendly ORBAT Tree // 81st MBCT (ISV) &mdash; Zero Double-Counting</h2>
        <div class="diag-fill">{diag_blue_orbat}</div>
      </div>
      <div class="card-shaded">
        <h2>DB 2 ODIN WEG Key Comparison (Blue ISV vs OPFOR)</h2>
        <table class="tbl">
          <thead><tr><th>Platform</th><th>Class / Slope</th><th>DF / ATGM</th><th>IF / ADA (Dwell)</th></tr></thead>
          <tbody>
            {''.join(f"<tr><td><span class='tag {'blue' if v['faction']=='BLUE' else 'red'}'>{_esc(v['short_name'])}</span></td><td>{_esc(human_mobility_class(v['mobility_class']))} / {v['max_slope_deg']}&deg;</td><td>{v['df_eff_range_m'] or 0:.0f}m / {v['atgm_range_m'] or 0:.0f}m</td><td>{v['if_max_range_m'] or 0:.0f}m / {v['ada_range_m'] or 0:.0f}m ({v['dwell_limber_s'] or '-'}s)</td></tr>" for v in vehicles)}
          </tbody>
        </table>
        <h2 style="margin-top:2mm;">DB 4 CALL vs First-MBCT Adaptation Highlights</h2>
        <ul class="callout-list">
          {''.join(f"<li><strong>{_esc(human_aa_label(c['aa_id']))} ({_esc(c['call_id'].replace('_', ' '))}):</strong> {_esc(c['day1_unadapted_opportunity'])} <em>Enemy Vote:</em> {_esc(c['enemy_vote_adaptation'])}</li>" for c in call_deltas[:4])}
        </ul>
        {render_p02_metrics_guide_html()}
      </div>
    </div>
    """
    pages.append(_render_standard_page(
        page_num=2, total_pages=total_pages, accent="blue", act_idx=0,
        story_beat="Baseline friendly ISV weights-of-metal and CALL vs MBCT slope asymmetry before 4 laminated 2-sided OPFOR L0 DOCTEMP cards (Sh 2-5).",
        eyebrow="BACK OF SHEET 1 // ACT 0: FRIENDLY TASK-ORG, ODIN WEG PHYSICS & CALL",
        title="81st MBCT (ISV) FRIENDLY ORBAT, VEHICLE PHYSICS & CALL DELTAS",
        badges=[("FLIP TO → SH 2–7 (6 L0 DOCTEMPs)", "badge-atlas"), ("210 ISV | 48 JAV | 18 M777A2", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // FRIENDLY ORBAT & ODIN WEG",
        body_html=p02_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P03-P04 (Sh 2) — LAMINATED CARD #1: ORDER OF MARCH (Front Full-Bleed Vector / Back Line-and-Block ORBAT, 6-Block Matrix & (a)-(e) WHY)
    pages.append(_render_standard_page(
        page_num=3, total_pages=total_pages, accent="slate", act_idx=0,
        story_beat="White-sheet TC 7-100.2 (0 Coords) — Reinforced Mech BTG (21st APC / 111th IFV): full-bleed 3-Stage Order of March w/ dual-BN cards & 24th Tank BTG (X).",
        eyebrow="SHEET 2 FRONT // ACT 0: LAMINATED CARD #1 — REINFORCED MECH BTG (21st APC / 111th IFV) | TC 7-100.2 (0 COORDS)",
        title="L0 DOCTEMP 1 // BTG ORDER OF MARCH — MOVEMENT → PRE-BATTLE → BATTLE FORMATION",
        badges=[("FLIP TO → BACK: LINE-AND-BLOCK ORBAT & WHY", "badge-atlas"), ("2525D + FM 1-02.2 | >=9.3pt", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // v16 LAMINATED CARD #1 FRONT — ORDER OF MARCH",
        body_html=p03_oom_front, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))
    pages.append(_render_standard_page(
        page_num=4, total_pages=total_pages, accent="slate", act_idx=0,
        story_beat="DB-verified March Column Line-and-Block ORBAT (21st APC + 2nd REC + 24th Tank 2E), 6-Block Sandwiched Spacing Matrix & C2/Radar/ADA WHY cards.",
        eyebrow="BACK OF SHEET 2 // ACT 0: LAMINATED CARD #1 BACK — MARCH ORBAT, 6-BLOCK MATRIX & C2 PROXIMITY WHY",
        title="L0 DOCTEMP 1 BACK // MARCH COLUMN ENEMY ORBAT, SPACING MATRIX & C2 / ADA RATIONALE",
        badges=[("FLIP TO → SH 3 (AREA DEFENSE)", "badge-atlas"), ("DB-VERIFIED ORBAT", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // v16 LAMINATED CARD #1 BACK — ORDER OF MARCH ORBAT & WHY",
        body_html=p04_oom_back, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P05-P06 (Sh 3) — LAMINATED CARD #2: MULTI-BN AREA DEFENSE (Front Full-Bleed Vector / Back 10-Unit ORBAT, T&P, CALL & DPs)
    pages.append(_render_standard_page(
        page_num=5, total_pages=total_pages, accent="slate", act_idx=0,
        story_beat="Reinforced Mech BTG (21st APC / 111th IFV): full-bleed Multi-BN Area Defense w/ 3x Air UAVs, bilateral Credo-M1, BPs + Limits of Fire, + TRPs 101-103 & CATK.",
        eyebrow="SHEET 3 FRONT // ACT 0: LAMINATED CARD #2 — REINFORCED MECH BTG (21st APC / 111th IFV) | TC 7-100.2 (0 COORDS)",
        title="L0 DOCTEMP 2 // MULTI-BN BTG AREA DEFENSE — ME / SE / CAR, 3× AIR UAV & TRPs 101–103",
        badges=[("FLIP TO → BACK: ENEMY ORBAT & T&P", "badge-atlas"), ("2525D + FM 1-02.2 | >=9.3pt", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // v16 LAMINATED CARD #2 FRONT — MULTI-BN AREA DEFENSE",
        body_html=p05_ad_front, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))
    pages.append(_render_standard_page(
        page_num=6, total_pages=total_pages, accent="slate", act_idx=0,
        story_beat="DB-verified 10-Unit Multi-BN Area Defense ORBAT (+111th IFV delta), 8-row Battalion T&P Matrix, CALL/MBCT Vote Deltas, Top 5 HVTs & DP 1/DP 2 triggers.",
        eyebrow="BACK OF SHEET 3 // ACT 0: LAMINATED CARD #2 BACK — MULTI-BN ENEMY ORBAT, T&P MATRIX, CALL & DPs",
        title="L0 DOCTEMP 2 BACK // AREA DEFENSE LINE-AND-BLOCK ORBAT, TASK & PURPOSE, CALL & DPs",
        badges=[("FLIP TO → SH 4 (SECURITY ZONE)", "badge-atlas"), ("DB-VERIFIED ORBAT", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // v16 LAMINATED CARD #2 BACK — AREA DEFENSE ORBAT & T&P",
        body_html=p06_ad_back, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P07-P08 (Sh 4) — LAMINATED CARD #3: SECURITY ZONE COUNTER-RECON (Front Full-Bleed Vector / Back 8-Unit ORBAT, Zone T&P & Handover DPs)
    pages.append(_render_standard_page(
        page_num=7, total_pages=total_pages, accent="slate", act_idx=0,
        story_beat="Reinforced Mech BTG (21st APC / 111th IFV): full-bleed Security Zone Counter-Recon w/ Screen (S) & Guard (G), 3x Air UAVs, Credo-M1 & PL Handover ATR.",
        eyebrow="SHEET 4 FRONT // ACT 0: LAMINATED CARD #3 — REINFORCED MECH BTG (21st APC / 111th IFV) | TC 7-100.2 Ch.5 (0 COORDS)",
        title="L0 DOCTEMP 3 // SECURITY ZONE COUNTER-RECON — SCREEN / GUARD, 3× AIR UAV & HANDOVER",
        badges=[("FLIP TO → BACK: COUNTER-RECON ORBAT & DPs", "badge-atlas"), ("2525D + FM 1-02.2 | >=9.3pt", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // v16 LAMINATED CARD #3 FRONT — SECURITY ZONE COUNTER-RECON",
        body_html=p07_sz_front, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))
    pages.append(_render_standard_page(
        page_num=8, total_pages=total_pages, accent="slate", act_idx=0,
        story_beat="DB-verified 8-Unit Security Zone & Counter-Recon ORBAT (w/ Hostile Air UAVs), 6-layer Zone T&P Matrix, CALL Recon Baseline & DP 1/DP 2 Handover triggers.",
        eyebrow="BACK OF SHEET 4 // ACT 0: LAMINATED CARD #3 BACK — COUNTER-RECON ORBAT, ZONE T&P & HANDOVER DPs",
        title="L0 DOCTEMP 3 BACK // SECURITY ZONE LINE-AND-BLOCK ORBAT, ZONE T&P & HANDOVER DPs",
        badges=[("FLIP TO → SH 5 (MANEUVER DEFENSE)", "badge-atlas"), ("DB-VERIFIED ORBAT", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // v16 LAMINATED CARD #3 BACK — SECURITY ZONE ORBAT & DPs",
        body_html=p08_sz_back, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P09-P10 (Sh 5) — LAMINATED CARD #4: MULTI-BN MANEUVER DEFENSE (Front Full-Bleed Vector / Back Delay ORBAT, T&P & Area vs Maneuver S2 Discriminator)
    pages.append(_render_standard_page(
        page_num=9, total_pages=total_pages, accent="slate", act_idx=0,
        story_beat="Reinforced Mech BTG (21st APC / 111th IFV): full-bleed Multi-BN Sequential Delay w/ 3x Air UAVs, bilateral Credo-M1, BP-1->BP-2 Smoke/Bound E & CATK.",
        eyebrow="SHEET 5 FRONT // ACT 0: LAMINATED CARD #4 — REINFORCED MECH BTG (21st APC / 111th IFV) | TC 7-100.2 (0 COORDS)",
        title="L0 DOCTEMP 4 // MULTI-BN MANEUVER DEFENSE — PL DELAY / HANDOVER, 3× AIR UAV & CATK",
        badges=[("FLIP TO → BACK: DELAY ORBAT & S2 DISCRIMINATOR", "badge-atlas"), ("2525D + FM 1-02.2 | >=9.3pt", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // v16 LAMINATED CARD #4 FRONT — MULTI-BN MANEUVER DEFENSE",
        body_html=p09_md_front, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))
    pages.append(_render_standard_page(
        page_num=10, total_pages=total_pages, accent="slate", act_idx=0,
        story_beat="DB-verified 10-Unit Delay Force ORBAT, Sequential Delay T&P Matrix, Area vs. Maneuver Defense 7-row S2 Indicators Table & DP 1/DP 2 delay triggers.",
        eyebrow="BACK OF SHEET 5 // ACT 0: LAMINATED CARD #4 BACK — DELAY ORBAT, AREA vs MANEUVER S2 DISCRIMINATOR & DPs",
        title="L0 DOCTEMP 4 BACK // MANEUVER DEFENSE ORBAT, AREA vs MANEUVER S2 INDICATORS & DPs",
        badges=[("FLIP TO → SH 6 (INTEGRATED ATTACK)", "badge-atlas"), ("DB-VERIFIED ORBAT", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // v17 LAMINATED CARD #4 BACK — DELAY ORBAT & S2 DISCRIMINATOR",
        body_html=p10_md_back, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P11-P12 (Sh 6) — LAMINATED CARD #5: MULTI-BN INTEGRATED ATTACK (Front Full-Bleed Vector / Back Breach Wave ORBAT, T&P, CALL & DPs)
    pages.append(_render_standard_page(
        page_num=11, total_pages=total_pages, accent="red", act_idx=0,
        story_beat="Reinforced Mech BTG (21st APC / 111th IFV + 24th Tank 2E): full-bleed Multi-BN Integrated Attack w/ 211th SBF, BREACH-1 (UR-77), 212th Main Assault, 214th Spearhead (+16m) & 213th F&S.",
        eyebrow="SHEET 6 FRONT // ACT 0: LAMINATED CARD #5 — REINFORCED MECH BTG (21st APC / 111th IFV) | TC 7-100.2 Ch.3 (0 COORDS)",
        title="L0 DOCTEMP 5 // MULTI-BN INTEGRATED ATTACK — FIX · BREACH-1 (UR-77) · 214th SPEARHEAD & FOLLOW-SPT",
        badges=[("FLIP TO → BACK: BREACH ORBAT & WAVE T&P", "badge-atlas"), ("2525D + FM 1-02.2 | >=9.3pt", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // v17 LAMINATED CARD #5 FRONT — MULTI-BN INTEGRATED ATTACK",
        body_html=p11_ia_front, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))
    pages.append(_render_standard_page(
        page_num=12, total_pages=total_pages, accent="red", act_idx=0,
        story_beat="DB-verified 10-Unit Breach & Exploitation ORBAT (+111th IFV delta), 7-wave Breach T&P Matrix (54 dismount sq), CALL Offensive Deltas, Top 5 Counter-Breach HVTs & DP 1/DP 2.",
        eyebrow="BACK OF SHEET 6 // ACT 0: LAMINATED CARD #5 BACK — BREACH ORBAT, 7-WAVE T&P MATRIX, CALL & DPs",
        title="L0 DOCTEMP 5 BACK // INTEGRATED ATTACK ORBAT, BREACH WAVE T&P, COUNTER-BREACH HVTs & DPs",
        badges=[("FLIP TO → SH 7 (DISPERSED ATTACK)", "badge-atlas"), ("DB-VERIFIED ORBAT", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // v17 LAMINATED CARD #5 BACK — INTEGRATED ATTACK ORBAT & DPs",
        body_html=p12_ia_back, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P13-P14 (Sh 7) — LAMINATED CARD #6: MULTI-BN DISPERSED ATTACK (Front Full-Bleed Vector / Back 3-Axis ORBAT & Integrated vs Dispersed S2 Table)
    pages.append(_render_standard_page(
        page_num=13, total_pages=total_pages, accent="violet", act_idx=0,
        story_beat="Reinforced Mech BTG (21st APC / 111th IFV): full-bleed Multi-BN Dispersed Attack across 11-14 km 3-axis front (211th South Feint + 212th Center Seam + 213th North Bypass -> 214th OBJ 1).",
        eyebrow="SHEET 7 FRONT // ACT 0: LAMINATED CARD #6 — REINFORCED MECH BTG (21st APC / 111th IFV) | TC 7-100.2 Ch.3 (0 COORDS)",
        title="L0 DOCTEMP 6 // MULTI-BN DISPERSED ATTACK — 3-AXIS FEINT (8515), SEAM INFIL, FLANK BYPASS & CONVERGENCE",
        badges=[("FLIP TO → BACK: 3-AXIS ORBAT & S2 DISCRIMINATOR", "badge-atlas"), ("2525D + FM 1-02.2 | >=9.3pt", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // v17 LAMINATED CARD #6 FRONT — MULTI-BN DISPERSED ATTACK",
        body_html=p13_da_front, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))
    pages.append(_render_standard_page(
        page_num=14, total_pages=total_pages, accent="violet", act_idx=0,
        story_beat="DB-verified 10-Unit Multi-Axis Detachment ORBAT, 3-Axis T&P Matrix (27 Feint sq + 3 Mounted BNs), Integrated vs. Dispersed Attack 7-Row S2 Discriminator Table & DP 1/DP 2.",
        eyebrow="BACK OF SHEET 7 // ACT 0: LAMINATED CARD #6 BACK — MULTI-AXIS ORBAT, INT vs DISPERSED S2 TABLE & DPs",
        title="L0 DOCTEMP 6 BACK // DISPERSED ATTACK ORBAT, INTEGRATED vs DISPERSED S2 INDICATORS & DPs",
        badges=[("FLIP TO → SH 8 (TERRAIN & 5 DOORS)", "badge-atlas"), ("DB-VERIFIED ORBAT", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // v17 LAMINATED CARD #6 BACK — DISPERSED ATTACK & S2 DISCRIMINATOR",
        body_html=p14_da_back, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P15-P16 (Sh 8): Full-Theater Mobility Atlas + LiDAR VRM (P15) & 5 Northern Entry Doors / Bowls / Red PAAs / E-NAIs / Sentinels (P16)
    quad_counts: dict[str, int] = {}
    for n in nais:
        quad_counts[n["quadrant"]] = quad_counts.get(n["quadrant"], 0) + 1
    p11_lidar_body = f"""
    <div class="grid-map-side">
      <div class="card emerald">
        <h2>DB 3 &amp; DB 4 Full-Theater 60x50 km Mobility Corridors &amp; Avenues</h2>
        <div class="img-frame"><img src="{_img_uri(OUT_DIR / 'ntc_theater_mc_aa_atlas.png')}" alt="Theater Mobility Atlas"/></div>
      </div>
      <div class="card-shaded emerald">
        <h2>5 ISV-Asymmetric Ridges (&gt;18&deg; PASS vs BTR/BMP NO-GO) &amp; 60 NAIs</h2>
        <table class="tbl-compact">
          <thead><tr><th>Ridge / Saddle Corridor</th><th>Slope p90</th><th>Min Width</th></tr></thead>
          <tbody>
            {''.join(f"<tr><td><strong>{_esc(m['name'])}</strong></td><td><span class='tag emerald'>{m['slope_p90_deg']:.1f}&deg;</span></td><td>{m['min_width_m']:.0f} m</td></tr>" for m in asym_corridors)}
          </tbody>
        </table>
        <div style="display:grid;grid-template-columns:repeat(5,1fr);gap:1.0mm;margin-top:1.3mm;margin-bottom:0.6mm;">
          {''.join(f"<div class='kpi' style='padding:0.7mm 1.0mm;'><div class='kpi-lbl'>{_esc(q)}</div><div class='kpi-val' style='font-size:9.0pt;'>{cnt} NAIs</div></div>" for q, cnt in sorted(quad_counts.items()))}
        </div>
        {p04_btg_matrix_html}
        {_remap_v14_sheet_refs(render_p04_lidar_vrm_summary_html(lidar_microterrain), 'p07_lidar')}
        {render_p04_saddle_so_what_html()}
      </div>
    </div>
    """
    pages.append(_render_standard_page(
        page_num=15, total_pages=total_pages, accent="emerald", act_idx=0,
        story_beat="Maps the 60x50 km NTC box (>18 deg ISV ridges, 60 NAIs), 4-Enemy-BTG DEM terrain adaptation & 2m/4m LiDAR VRM micro-terrain siting physics.",
        eyebrow="SHEET 8 FRONT // ACT 0: TERRAIN PHYSICS, 2m/4m LiDAR VRM & 4-BTG DEM VARIANT MATRIX",
        title="NTC MOBILITY CORRIDORS, 2m/4m LiDAR VRM & 4-ENEMY-BTG DEM COMPARISON",
        badges=[("32 MCs | 8 AAs | 60 NAIs", "badge-scale"), ("4-BTG DEM | LiDAR VRM", "badge-scenario emerald"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // MOBILITY CORRIDOR ATLAS & 4-BTG DEM VRM",
        body_html=p11_lidar_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))
    p12_doors_body = f"""
    <div style="display:grid;grid-template-columns:0.81fr 1.19fr;gap:1.6mm;flex:1;min-height:0;">
      <div class="card emerald" style="padding:1.0mm 1.2mm;">
        <h2 style="font-size:9.2pt;">5 Entry Doors, 4 Bowls, 6 Red PAAs, 10 E-NAIs &amp; Paired Sentinel Benches (37&times;43 km)</h2>
        <div class="img-frame" style="padding:0.35mm;"><img src="{_img_uri(s5_plates['doors'])}" alt="5 Northern Entry Doors, 4 Bowls, 6 Red PAAs, 10 E-NAIs and Sentinel Benches"/></div>
        <div style="margin-top:0.75mm;padding-top:0.65mm;border-top:0.7pt solid #cbd5e1;font-size:8.3pt;line-height:1.15;color:#334155;flex-shrink:0;">
          <strong>Live Terrain Gate Key:</strong> Doors 1&ndash;5 DEM-scored (<strong>8&deg;/12&deg;/18&deg;/25&deg;</strong>) &bull; All <strong>92 DEM FA bays</strong> verified &le;4.09&deg; &bull; <strong>E-NAI 1&ndash;10</strong> cleared off cliffs/RUBA &bull; <strong>Sentinel Benches</strong>: Pioneer Rim (NV 3150 1150) &amp; Langford (NU 4300 9450).
        </div>
      </div>
      {_remap_v14_sheet_refs(render_p10_5doors_bowls_right_html(north_march), 'p08_doors')}
    </div>
    """
    pages.append(_render_standard_page(
        page_num=16, total_pages=total_pages, accent="emerald", act_idx=0,
        story_beat="4-BTG DEM siting (8/12/18/25 deg) splits 5 doors; 6 Red PAAs (92 bays <=4.09 deg) & 10 DEM-audited Red NAIs (E1-E10) w/ full 8-digit MGRS paired w/ Sentinel benches.",
        eyebrow="BACK OF SHEET 8 // ACT 0: 5 NORTHERN ENTRY DOORS, 4 BOWLS, 6 RED PAAs, 10 E-NAIs & SENTINEL BENCHES",
        title="NORTHERN ENTRY DOORS, ENEMY PAAs (PAA-1..6) & RED NAIs (E-NAI 1..10) — MGRS DIRECTORY",
        badges=[("FLIP TO → SH 9 (96-HR ARC) / SH 10 (N. MARCH)", "badge-atlas"), ("6 PAAs | 10 E-NAIs | MGRS", "badge-scenario emerald"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // 5 DOORS, RED PAAs & 10 E-NAI MGRS DIRECTORY",
        body_html=p12_doors_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P17-P18 (Sh 9): 96-Hr Multi-Echelon BTG + Nested BN Day-by-Day Campaign View
    p13_c3_body = f"""
    <div class="back-stack">
      <div class="p05-top-grid">
        <div class="card">
          <h2>96-Hr Visual Campaign Storyboard (D+0 Whale &rarr; D+1 Central &rarr; D+2 24th Tk &rarr; D+3 Granite)</h2>
          <div class="img-frame"><img src="{_img_uri(OUT_DIR / 'campaign_reports' / 'campaign_C3_96hr_storyboard.png')}" alt="96-Hr Campaign Storyboard"/></div>
        </div>
        <div class="card-shaded">
          <h2>Top-Echelon Brigade vs OPFOR BTG Day-by-Day Rollup &amp; EW Tier Arc</h2>
          {render_p05_btg_daily_panel_html(c3)}
        </div>
      </div>
      <div class="card" style="flex:1;min-height:0;padding:1.2mm 1.8mm;overflow:hidden;">
        <h2>Red-First Multi-Echelon Threat Slice Matrix (5 OPFOR Warfighting Slices &mdash; 100% Disjoint Coverage &amp; Role-Generic MBCT Seams)</h2>
        {render_p05_bn_daily_matrix_html(c3)}
      </div>
    </div>
    """
    pages.append(_render_standard_page(
        page_num=17, total_pages=total_pages, accent="blue", act_idx=0,
        story_beat="Tracks all 5 disjoint OPFOR warfighting slices day-by-day (D+0 to D+3) paired with role-generic MBCT seam capabilities and BDA carryover.",
        eyebrow="SHEET 9 FRONT // ACT 0: THREAT-FIRST MULTI-ECHELON CAMPAIGN & SEAM MATRIX",
        title="96-HR MULTI-ECHELON THREAT CAMPAIGN — OPFOR BTG SLICES & ROLE-GENERIC SEAMS",
        badges=[("7/7 CAMPAIGN GATES PASS", "badge-scenario"), ("D+0 TO D+3 PARITY", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // MULTI-ECHELON 96-HR CAMPAIGN",
        body_html=p13_c3_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    final_pr = c3["phase_results"][-1]
    sched_days = (c3.get("multi_echelon_campaign_schedule") or {}).get("days") or []
    final_blue_slant = float(sched_days[-1]["blue_end_slant_pct"]) if sched_days else float(final_pr["blue_slant_pct"])
    wb_path = OUT_DIR / "workbench" / "ntc_81mbct_ipb_workbench.html"
    wb_mb_str = f"{wb_path.stat().st_size / (1024 * 1024):.2f} MB" if wb_path.exists() else "zero-CDN bundle"
    def _clean_dp_action(raw_act: str) -> str:
        s = str(raw_act)
        for src, dst in (
            ("0.78x depth, 0.88x frontage", "~22% tighter depth / 12% tighter frontage"),
            ("ADAPTED_MBCT", "Adapted MBCT"),
            ("P0_D0_SEC_ZONE", "D+0 Whale Security Zone"),
            ("P1_D1_MAIN_DEFENSE", "D+1 Central Main Defense"),
            ("P2_D2_TANK_CATK", "D+2 24th Tank CATK"),
            ("P3_D3_MTZD_RELIEF", "D+3 12th MTZD Relief"),
            ("BTG_21_MECH_APC", "21st APC BTG"),
            ("BTG_24_TANK", "24th Tank BTG"),
            ("BTG_12_MTZD", "12th MTZD BTG"),
        ):
            s = s.replace(src, dst)
        return s

    p14_c3_body = f"""
    <div class="grid-map-side">
      <div class="card">
        <h2>96-Hr BN BDA Carryover, EW Tier Transitions &amp; Direct-Fire Exposure Chart</h2>
        <div class="img-frame"><img src="{_img_uri(OUT_DIR / 'campaign_reports' / 'campaign_C3_96hr_analytics.png')}" alt="96-Hr Analytics Chart"/></div>
      </div>
      <div class="card-shaded">
        <h2>Campaign Decision Points (DP-C1 to DP-C5) &amp; Live S2 CLI</h2>
        <table class="tbl">
          <thead><tr><th>DP Trigger</th><th>Status @ H+86h</th><th>Doctrinal Action / Threshold</th></tr></thead>
          <tbody>
            {''.join(f"<tr><td><strong>{_esc(human_dp_label(d['dp_id']))}</strong></td><td><span class='tag {'amber' if d['triggered'] else ''}'>{'TRIGGERED' if d['triggered'] else 'STANDBY'}</span></td><td>{_esc(_clean_dp_action(d['recommended_action']))}</td></tr>" for d in final_pr['decision_points'])}
          </tbody>
        </table>
        <h2 style="margin-top:1.5mm;">S2 TOC Live Re-Compile Commands &amp; Offline Workbench</h2>
        <ul class="callout-list">
          <li><strong>Offline TOC UI:</strong> Open <code>out/workbench/ntc_81mbct_ipb_workbench.html</code> ({_esc(wb_mb_str)}, zero-CDN).</li>
          <li><strong>Live Server:</strong> <code class="mono">python3 scripts/run_workbench_server.py --port 8765</code></li>
          <li><strong>Log BDA:</strong> <code class="mono">python3 scripts/ipb_campaign_cli.py log-bda --campaign-id C3 --hour 36 --unit BN_211_APC --attrition-pct 90</code></li>
          <li><strong>Pin MGRS:</strong> <code class="mono">python3 scripts/ipb_campaign_cli.py pin-sighting --campaign-id C3 --hour 54 --unit BN_241_TK --mgrs "11S NV 4620 0880"</code></li>
        </ul>
        {render_p26_campaign_lessons_html(c3)}
        {render_p36_campaign_task_purpose_html(c3)}
      </div>
    </div>
    """
    pages.append(_render_standard_page(
        page_num=18, total_pages=total_pages, accent="blue", act_idx=0,
        story_beat="Sets day-by-day BDA thresholds, EW Tier 2->0 precision unlocks, & multi-echelon T&P before Northern March (Sh 12-13) & D-0 plate (Sh 14).",
        eyebrow="BACK OF SHEET 9 // ACT 0: 96-HR ANALYTICS, DPs & MULTI-ECHELON T&P",
        title="96-HR SLANT CARRYOVER, DECISION POINTS & LIVE S2 WORKBENCH SOP",
        badges=[("FLIP TO → SH 12–13 (N. MARCH) / SH 14 (E2)", "badge-atlas"), (f"FINAL CUMULATIVE BLUE {final_blue_slant:.1f}%", "badge-scenario"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // LIVE WORKBENCH RUNBOOK",
        body_html=p14_c3_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P19-P20 (Sh 10): ACT 0 Northern Approach Overview Map (P19) & Dedicated Full-Width Sandwiched Column Rulers + 10-Row BN Matrix (P20)
    p15_march_body = f"""
    <div style="display:grid;grid-template-columns:0.95fr 1.05fr;gap:2.0mm;flex:1;min-height:0;">
      <div class="card red" style="padding:1.2mm 1.5mm;">
        <h2>Northern Approach Map (37&times;43 km | TAA NORTH &rarr; 12-COA Array: {_nm_t3_gap:.1f}k 2E Depth &amp; C2/Radar Network)</h2>
        <div class="img-frame" style="padding:0.4mm;"><img src="{_img_uri(s5_plates['p07_map'])}" alt="OPFOR Northern Approach March 2D Event Map"/></div>
      </div>
      {render_p07_northern_march_right_html(north_march)}
    </div>
    """
    pages.append(_render_standard_page(
        page_num=19, total_pages=total_pages, accent="red", act_idx=0,
        story_beat=f"TAA NORTH (11S NV 435 341) gives {_nm_op_warn}m warning vs {_nm_ntc_warn}m NTC Shoulder (-{_nm_warn_drop}%); 12-COA (3 corridors x Area/Mobile/Int/Disp), 92 FA bays <=4.09 deg & {_nm_t3_gap:.1f}k 2E depth.",
        eyebrow="SHEET 10 FRONT // ACT 0: NORTHERN APPROACH MARCH EVENT TEMPLATE (TAA NORTH 11S NV 435 341 → 12-COA MATRIX)",
        title="OPFOR NORTHERN APPROACH MARCH — 12-COA POSTURE, C2 / RADAR & WARNING LOSS",
        badges=[(f"ACT 0 · TAA NORTH | -{_nm_warn_drop}% WARN", "badge-scenario red"), (f"{_nm_t3_gap:.1f}k 2E | 12-COA", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // NORTHERN APPROACH MARCH EVENT TEMPLATE",
        body_html=p15_march_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))
    pages.append(_render_standard_page(
        page_num=20, total_pages=total_pages, accent="amber", act_idx=0,
        story_beat=f"Dedicated full-width 1:1 Sandwiched Column Rulers (67.7k / 42.2k / 15.4k), 10-Row BN Matrix ({_nm_dism_area} Area · {_nm_dism_mob} Mob dism) & 12-COA Barasu Fork.",
        eyebrow="BACK OF SHEET 10 // ACT 0: DEDICATED FULL-WIDTH SANDWICHED COLUMN RULERS & 10-ROW BN TIMING MATRIX",
        title="NORTHERN MARCH KINEMATICS — FULL-WIDTH SANDWICHED COLUMN RULERS & BN TIMING",
        badges=[("FLIP TO → SH 11 (ACCORDION / MAREY)", "badge-atlas"), ("67.7k / 42.2k / 15.4k | 1:1", "badge-scenario amber"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // FULL-WIDTH SANDWICHED COLUMN RULERS & BN MATRIX",
        body_html=_remap_v14_sheet_refs(
            render_p12_v14_column_rulers_html(north_march, _img_uri(s5_plates["rulers_large"])),
            "p16_rulers",
        ),
        patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P21-P22 (Sh 11): Dedicated Full-Width Gate-by-Gate Accordion Strip (P21) & Dedicated Full-Page Dual-Scenario Marey (P22)
    pages.append(_render_standard_page(
        page_num=21, total_pages=total_pages, accent="red", act_idx=0,
        story_beat="Dedicated full-width 1:1 Horizontal Gate-by-Gate Accordion Strip (H+1:00->H+5:30, H+0:00 = 211th FSE LD, 92 FA bays <=4.09 deg) + C2/Radar/ADA rationale.",
        eyebrow="SHEET 11 FRONT // ACT 0: DEDICATED FULL-WIDTH HORIZONTAL GATE-BY-GATE ACCORDION STRIP (H+0:00 = FSE LD)",
        title="GATE-BY-GATE ORDER-OF-MARCH ACCORDION STRIP — SANDWICHED C2 / RADAR / ADA WHY",
        badges=[("ACT 0 · FULL-WIDTH ACCORDION", "badge-scenario red"), ("H+1:00 → H+5:30 | LD=H+0", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // FULL-WIDTH HORIZONTAL GATE ACCORDION STRIP",
        body_html=_remap_v14_sheet_refs(
            render_p13_v14_gate_accordion_html(north_march, _img_uri(s5_plates["accordion"])),
            "p17_accordion",
        ),
        patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))
    pages.append(_render_standard_page(
        page_num=22, total_pages=total_pages, accent="red", act_idx=0,
        story_beat=f"Dedicated Dual Marey (H+0:00 = 211th FSE LD) contrasting TAA NORTH ({_nm_op_warn}m, Hit {_nm_op_c1}) vs NTC Shoulder ({_nm_ntc_warn}m, Hit {_nm_ntc_c1}, -{_nm_warn_drop}%) across 12-COA postures.",
        eyebrow="BACK OF SHEET 11 // ACT 0: DEDICATED FULL-PAGE DUAL-SCENARIO MAREY DIAGRAM (H-2:00 → H+8:00 | H+0:00 = FSE LD)",
        title="NORTHERN APPROACH DUAL-SCENARIO MAREY DIAGRAM — TAA NORTH vs NTC SHOULDER",
        badges=[("FLIP TO → SH 14–13 (T+0→T+4) / SH 14 (E2)", "badge-atlas"), (f"{_nm_op_warn}m TAA vs {_nm_ntc_warn}m NTC (-{_nm_warn_drop}%)", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // DEDICATED DUAL-SCENARIO MAREY DIAGRAM",
        body_html=_remap_v14_sheet_refs(
            render_p09_dual_marey_full_html(north_march, _img_uri(s5_plates["marey_full"])),
            "p14_marey",
        ),
        patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P23-P24 (Sh 12) & P25-P26 (Sh 13): 4 Dedicated Full-Page Hourly Event Templates (T+0->T+4 | H+0:00 = 211th FSE LD!)
    pages.append(_render_standard_page(
        page_num=23, total_pages=total_pages, accent="blue", act_idx=0,
        story_beat=f"T+0 Clock Start (H+1:00 Post-LD, RAND 12-15 km/h): 211th & 212th cross PL PENELOPE across 3 gaps (10.6k split) under PAA-5 (H+1:04); Hit {_nm_op_c1} K1 / H+2:18 K6.",
        eyebrow="SHEET 12 FRONT // ACT 0: DEDICATED HOURLY EVENT PLATE — T+0 (H+1:00 POST-LD) 3-GAP PL PENELOPE CROSSING",
        title="T+0 (H+1:00 POST-LD) EXECUTION PLATE — 3-CORRIDOR PL PENELOPE CROSSING & PAA-5 OVERWATCH",
        badges=[("ACT 0 · T+0 CLOCK START", "badge-scenario"), ("10.6k 3-GAP | PAA-5 H+1:04", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // DEDICATED T+0 HOURLY EVENT PLATE (H+0:00 = FSE LD)",
        body_html=_remap_v14_sheet_refs(render_hourly_dedicated_page_html(north_march, _img_uri(s5_plates["t0_full"]), "t0"), "hourly"),
        patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))
    pages.append(_render_standard_page(
        page_num=24, total_pages=total_pages, accent="amber", act_idx=0,
        story_beat=f"T+1 (+60m / H+2:00 Post-LD): Peak FASCAM Window — 9.4 km/h squeeze in Granite/Alpha/Bravo into Barasu 12-COA Fork ({_nm_op_fork}) as 251st FA leaps PAA-5 (H+2:10).",
        eyebrow="BACK OF SHEET 12 // ACT 0: DEDICATED HOURLY EVENT PLATE — T+1 (H+2:00 POST-LD | +60 MIN) DEFILE SQUEEZE",
        title="T+1 (H+2:00 POST-LD | +60 MIN) EXECUTION PLATE — <200m DEFILE SQUEEZE, BARASU 12-COA FORK & PAA LEAPFROG",
        badges=[("FLIP TO → SH 13 (T+3/T+4) / SH 14 (E2)", "badge-atlas"), (f"T+1 · BARASU FORK {_nm_op_fork}", "badge-scenario amber"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // DEDICATED T+1 DEFILE FASCAM & BASIN SPREAD PLATE",
        body_html=_remap_v14_sheet_refs(render_hourly_dedicated_page_html(north_march, _img_uri(s5_plates["t1_full"]), "t1"), "hourly"),
        patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))
    pages.append(_render_standard_page(
        page_num=25, total_pages=total_pages, accent="red", act_idx=0,
        story_beat=f"T+3 (+200m / H+4:20 Post-LD): All 463 sys active — Hit {_nm_op_c1} ({_nm_dism_area} Area · {_nm_dism_mob} Mob dismounts, 0 2E rear), PAA-1..3 hot (<=4.09 deg), CAR +28m Area / +14m Mob.",
        eyebrow="SHEET 13 FRONT // ACT 0: DEDICATED HOURLY EVENT PLATE — T+3 (H+4:20 POST-LD | +200 MIN) MAIN CONTACT",
        title=f"T+3 (H+4:20 POST-LD | +200 MIN) EXECUTION PLATE — CONTACT ({_nm_op_c1}), {_nm_dism_area} AREA · {_nm_dism_mob} MOB DISMOUNTS",
        badges=[(f"ACT 0 · T+3 (HIT {_nm_op_c1})", "badge-scenario red"), (f"{_nm_dism_area} AREA · {_nm_dism_mob} MOB DISM", "badge-scale"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // DEDICATED T+3 MAIN CONTACT PLATE",
        body_html=_remap_v14_sheet_refs(render_hourly_dedicated_page_html(north_march, _img_uri(s5_plates["t2_full"]), "t2"), "hourly"),
        patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))
    pages.append(_render_standard_page(
        page_num=26, total_pages=total_pages, accent="violet", act_idx=0,
        story_beat=f"T+4 (+260m / H+5:20 Post-LD): True Two-BTG Depth ({_nm_t3_gap:.1f}k E1, 17.6k E2, 9.1k E3; 0 overshoots) — 214th CAR surges while 24th FA sets PAA-4 (H+4:50 Area / H+4:38 Mob).",
        eyebrow="BACK OF SHEET 13 // ACT 0: DEDICATED HOURLY EVENT PLATE — T+4 (H+5:20 POST-LD | +260 MIN) 2nd ECHELON",
        title="T+4 (H+5:20 POST-LD | +260 MIN) EXECUTION PLATE — 214th CAR SURGE, 24th TANK DEPTH & PAA-4 SET",
        badges=[("FLIP TO → SH 14 (E2 D-0) / SH 25–24 (24TK)", "badge-atlas"), (f"1E->2E {_nm_t3_gap:.1f}k | PAA-4 H+4:50", "badge-scenario violet"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // DEDICATED T+4 2nd-ECHELON PLATE",
        body_html=_remap_v14_sheet_refs(render_hourly_dedicated_page_html(north_march, _img_uri(s5_plates["t3_full"]), "t3"), "hourly"),
        patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P27-P28 (Sh 14): E2 D-0 Branch Decision: Central Valley vs Whale Gap
    pages.append(_render_protractor_map_page(
        page_num=27, total_pages=total_pages, accent="blue", act_idx=0,
        story_beat="D-0 Collection Question: Has 21st APC committed its main effort in Central Valley, Whale Gap, or Granite — and in Area or Mobile posture?",
        eyebrow="SHEET 14 FRONT // ACT 0: D-0 EVENT TEMPLATE — ECOA 1 (MLCOA) vs ECOA 2 (1:100,000)",
        title="D-0 BRANCH DECISION — ECOA 1 CENTRAL (MLCOA) vs ECOA 2 WHALE BRANCH",
        scenario_badge="ECOA 1 vs ECOA 2 | 6/6 GATES",
        footer_left="HQ 81st MBCT (ISV) S2 // D-0 CENTRAL vs WHALE EVENT PLATE (1:100,000)",
        window=s_e2["win"], baseplate_jpg=s_e2["jpg"], svg_inner=s_e2["svg"], legend_items=s_e2["leg"],
        blue_dir="Central Axis vs Whale Hook", opfor_dir="10 NAIs | 27 TPLs | 4 TAIs",
        orientation_note="BTR-80A NO-GO vs M1301 ISV GO Proven",
        has_viewshed=False, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_21,
    ))
    pages.append(_render_standard_page(
        page_num=28, total_pages=total_pages, accent="blue", act_idx=0,
        story_beat="12-COA Sync in <=90 min: NAI 306/302 (K1), 312/401 (K4), 101/201 (K6) + Area (81 sq PL FEBA) vs Mobile (27 sq delay + 3 CATK axes across PL HANDOVER).",
        eyebrow="BACK OF SHEET 14 // ACT 0: ECOA 1 vs ECOA 2 EVENT MATRIX, DSM & HPTL",
        title="ECOA 1 CENTRAL (MLCOA) vs ECOA 2 WHALE — EVENT MATRIX & HPTL",
        badges=[("FLIP TO → SH 15 (ECOA 2) / SH 18 (ECOA 1)", "badge-atlas"), ("ECOA 1 vs ECOA 2", "badge-scenario"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // D-0 EVENT MATRIX",
        body_html=_eventtemp_back_body_html(
            e2, diag_e2_matrix, render_p18_e2_so_what_left_html(e2), render_p18_hptl_so_what_right_html(e2),
            "BTR-80A route segment blocked",
            ev_tp_html=render_eventtemp_task_purpose_html("E2_OPT1_CENTRAL_VS_OPT2_WHALE", e2, accent="blue"),
        ),
        patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # ==================================================================
    # PHASE 1: WHALE GAP OPENING FIGHT (SHEETS 15-17 // P29-P34)
    # ==================================================================
    w1_bn = w1.get("bn_shaping_slice") or {}
    w1_bn_r = float(w1_bn.get("force_ratio", 0.92))
    w1_bn_org = float(w1_bn.get("organic_bn_only_ratio", 1.71))
    w1_adv = (((w1.get("cmbs_audit") or {}).get("overwatch_bounding") or {}).get("blue_bypass_infiltration") or {}).get("ADVANCE") or {}
    w1_adv_df = float(w1_adv.get("effective_exposure_pct", w1["bypass_audit"]["bypass_df_exposure_pct"]))
    w1_slp = float(w1["bypass_audit"].get("max_slope_traversed_deg", 17.5))
    w1_kh = str((w1.get("tempo_intercept_audit") or {}).get("objective_keyhole_label", "K4 Whale >18° Shoulder"))
    w1_det = float((w1.get("tempo_intercept_audit") or {}).get("detour_ratio", 0.56))
    pages.append(_render_protractor_map_page(
        page_num=29, total_pages=total_pages, accent="red", act_idx=1,
        story_beat=f"Phase 1 (Big Picture): 21st APC saturates MSR Nelson ({w1['isv_exposure']['frontal_df_exposure_pct']:.1f}% DF) while {w1_kh} seam cuts DF to {w1['bypass_audit']['bypass_df_exposure_pct']:.1f}% ({w1_det:.2f}x detour).",
        eyebrow="SHEET 15 FRONT // PHASE 1.1 · ECOA 2 BRANCH: WHALE DEFENSE & SOUTH SEAM (1:100,000)",
        title="ECOA 2 BRANCH // WHALE GAP DEFENSE & SOUTHERN BYPASS SEAM (21st APC)",
        scenario_badge="ECOA 2 (WHALE) | 6/6 GATES",
        footer_left="HQ 81st MBCT (ISV) S2 // PH 1.1 WHALE GAP OVERVIEW (1:100,000)",
        window=s_w1["win"], baseplate_jpg=s_w1["jpg"], svg_inner=s_w1["svg"], legend_items=s_w1["leg"],
        blue_dir=f"{w1_kh} ({w1_det:.2f}x)", opfor_dir="Guard Zone K4 + Indirect",
        orientation_note=f"BDE {w1['rcp']['overall_force_ratio']:.2f}:1 | 1x BN {w1_bn_r:.2f}:1 | DF {w1['isv_exposure']['frontal_df_exposure_pct']:.1f}%->{w1['bypass_audit']['bypass_df_exposure_pct']:.1f}%",
        has_viewshed=False, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_21,
    ))
    p10_w1_body = f"""
    <div class="back-stack">
      <div class="back-top-wg">
        <div class="card red">
          <h2>Whale Gap Force Balance (21st APC BTG vs 81st MBCT &amp; 1&times; ISV BN Slice)</h2>
          <div class="kpi-strip" style="grid-template-columns:1fr 1fr;margin-bottom:0.8mm;">
            <div class="kpi"><div class="kpi-lbl">BDE vs BTG | 1&times; ISV BN vs 211th Guard</div><div class="kpi-val" style="font-size:10.4pt;">BDE {w1['rcp']['overall_force_ratio']:.2f}:1 | BN {w1_bn_r:.2f}:1 ({w1_bn_org:.1f}:1 org)</div></div>
            <div class="kpi emerald"><div class="kpi-lbl">Valley &rarr; South Seam ({w1_adv_df:.1f}% Adv)</div><div class="kpi-val" style="font-size:10.8pt;">{w1['isv_exposure']['frontal_df_exposure_pct']:.1f}% &rarr; {w1['bypass_audit']['bypass_df_exposure_pct']:.1f}% DF</div>{render_exposure_drop_bar_html(w1['isv_exposure']['frontal_df_exposure_pct'], w1['bypass_audit']['bypass_df_exposure_pct'])}</div>
          </div>
          {_rcp_table_html(w1)}
          <ul class="callout-list" style="margin-top:0.5mm;">
            <li><strong>DML (0% DF):</strong> <span class="mono">{_esc(w1['isv_exposure']['optimal_dml_mgrs'])}</span> ({w1['isv_exposure']['dml_to_ea_km']:.1f} km W) &bull; <strong>Keyhole:</strong> {_esc(w1_kh)} ({w1['bypass_audit']['bypass_length_km']:.1f} km, {w1_det:.2f}&times;)</li>
            {render_cmbs_bounding_line_html(w1)}
            {render_tempo_reaction_line_html(w1)}
          </ul>
          {render_p08_w1_so_what_left_html(w1)}
        </div>
        <div class="card-shaded red">
          <h2>Whale Key OPFOR Targets &amp; BDE S2 Dismount Seam Playbook</h2>
          {_unit_mgrs_table_html(s_w1['urows'], max_rows=7, compact=True)}
          {render_p08_w1_killchain_right_html(w1)}
          <div class="isv-alert-box">
            <strong style="color:#991b1b;">BDE S2 SEAM TAKEAWAY (D+0):</strong> Enveloping ISV BN + MBCT Recon exploit the <strong>{_esc(w1_kh)}</strong> seam ({w1_adv_df:.1f}% Advance DF, {w1_det:.2f}&times; detour) against 211th Guard/Engr/AT while a Fixing ISV BN pins 212th/214th CAR and DS FA strips 21st EW/FA/AD to unlock Excalibur &amp; Ghost-X.
          </div>
        </div>
      </div>
      {render_wargame_task_purpose_html('W1_1_204_BN_VS_21APC_WHALE', w1, accent='red', display_title=_wg_tp_titles['W1_1_204_BN_VS_21APC_WHALE'])}
    </div>
    """
    pages.append(_render_standard_page(
        page_num=30, total_pages=total_pages, accent="red", act_idx=1,
        story_beat="BDE-on-BTG parity (0.84:1) & 1x ISV BN vs 211th Guard (0.92:1 reinf / 1.7:1 org) expose K4's southern seam before Sheet 16 close fight.",
        eyebrow="BACK OF SHEET 15 // PHASE 1.1 · ECOA 2 BRANCH: FORCE BALANCE & SEAM PLAYBOOK",
        title="ECOA 2 BRANCH // 21st APC AT WHALE GAP — FORCE PARITY & SOUTH SEAM",
        badges=[("FLIP TO → SH 16 (ECOA 1 D+0) / SH 17 (ECOA 2)", "badge-atlas"), (f"DML {_esc(w1['isv_exposure']['optimal_dml_mgrs'])}", "badge-scale"), ("ECOA 2 (WHALE)", "badge-scenario red")],
        footer_left="HQ 81st MBCT (ISV) S2 // PH 1.1 WHALE PLAYBOOK",
        body_html=p10_w1_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P31-P32 (Sh 16): M3 Central-Hedged Whale Gap Security Zone (Most Common NTC D+0 Picture, 1:50k Close Fight)
    pages.append(_render_protractor_map_page(
        page_num=31, total_pages=total_pages, accent="red", act_idx=1,
        story_beat="Most Common NTC D+0 Picture: 211th Guard delays at K4 Whale while BTG Main Body (212th/213th/214th/FA/TOC) holds the Siberia/K1 Central Hinge.",
        eyebrow="SHEET 16 FRONT // PHASE 1.2 · ECOA 1 (MLCOA) — D+0 CENTRAL-HEDGED SECURITY ZONE (1:50k)",
        title="ECOA 1 (MLCOA) // D+0 WHALE GUARD (MAIN BODY ON SIBERIA/K1 HINGE)",
        scenario_badge="ECOA 1 (MLCOA) · D+0",
        footer_left="HQ 81st MBCT (ISV) S2 // PH 1.2 CENTRAL-HEDGED WHALE GUARD (1:50,000)",
        window=s_m3["win"], baseplate_jpg=s_m3["jpg"], svg_inner=s_m3["svg"], legend_items=s_m3["leg"],
        blue_dir="K4 Whale >18° Shoulder", opfor_dir="Guard at K4 | Main Body N (Siberia/K1)",
        orientation_note=f"MC Intercept {s_m3['rep']['mc_intercept_rate']:.0f}% | Central Hinge North: {len(s_m3['off_map'])} Off-Map",
        has_viewshed=True, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_21,
    ))
    p12_m3_body = f"""
    <div class="back-stack">
      <div class="back-top-row">
        <div class="card red">
          <h2>Central-Hedged Security Zone Units &amp; MGRS ({len(s_m3['off_map'])} Off-Map on Siberia/K1 Hinge)</h2>
          {_unit_mgrs_table_html(s_m3['urows'], max_rows=12, compact=True)}
        </div>
        <div class="card-shaded red">
          <h2>Most Common NTC D+0 Audit: Whale Guard vs Siberia/K1 Central Hinge</h2>
          {_remap_v14_sheet_refs(render_m3_guard_audit_html(w1, s_m3), 'm3_guard')}
        </div>
      </div>
      {s_m3['tp_html']}
    </div>
    """
    pages.append(_render_standard_page(
        page_num=32, total_pages=total_pages, accent="red", act_idx=1,
        story_beat="6-digit MGRS key separating forward K4 Whale Guard from the Siberia/K1 Central Hinge Main Body (flip to Sh 17 only if ECOA 2 commits south).",
        eyebrow="BACK OF SHEET 16 // PHASE 1.2 · ECOA 1 (MLCOA) — D+0 CENTRAL-HEDGED GUARD KEY & T&P",
        title="ECOA 1 (MLCOA) // D+0 CENTRAL-HEDGED WHALE SECURITY ZONE & HINGE AUDIT",
        badges=[("FLIP TO → SH 15 (ECOA 2) / SH 17 (ECOA 2)", "badge-atlas"), ("ECOA 1 (MLCOA) · D+0", "badge-scenario red"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // PH 1.2 WHALE GUARD PLAYBOOK",
        body_html=p12_m3_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P33-P34 (Sh 17): S1 ECOA 2 Branch — Full Southern Commitment South of Siberia (1:50k Close Fight Branch)
    pages.append(_render_protractor_map_page(
        page_num=33, total_pages=total_pages, accent="red", act_idx=1,
        story_beat="ECOA 2 Branch ONLY: if NAI 312/402 confirms whole 21st BTG drops south of Siberia into Bitter Springs, Central Razish is left lightly screened.",
        eyebrow="SHEET 17 FRONT // PHASE 1.3 · ECOA 2 BRANCH: FULL SOUTHERN COMMITMENT (1:50,000)",
        title="ECOA 2 BRANCH // FULL 21st BTG COMMITTED SOUTH OF SIBERIA AT K4",
        scenario_badge="ECOA 2 (WHALE) | 8/8 GATES",
        footer_left="HQ 81st MBCT (ISV) S2 // PH 1.3 ECOA 2 FULL SOUTHERN COMMIT (1:50,000)",
        window=s_s1["win"], baseplate_jpg=s_s1["jpg"], svg_inner=s_s1["svg"], legend_items=s_s1["leg"],
        blue_dir="Whale South Seam + Central Exploit", opfor_dir="Full BTG South of Siberia (Razish Light)",
        orientation_note=f"MC Intercept {s_s1['rep']['mc_intercept_rate']:.0f}% | Off-Map: {len(s_s1['off_map'])}",
        has_viewshed=True, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_21,
    ))
    p14_s1_body = f"""
    <div class="back-stack">
      <div class="back-top-row">
        <div class="card red">
          <h2>ECOA 2 Full Southern Commitment Units &amp; MGRS ({len(s_s1['off_map'])} Off-Map)</h2>
          {_unit_mgrs_table_html(s_s1['urows'], max_rows=12, compact=True)}
        </div>
        <div class="card-shaded red">
          <h2>ECOA 2 Branch Trigger (NAI 312/402) &amp; Bitter Springs CATK Wadi</h2>
          <div class="kpi-strip" style="grid-template-columns:1fr 1fr;margin-bottom:1.2mm;">
            <div class="kpi emerald"><div class="kpi-lbl">214th Tank CATK Masking</div><div class="kpi-val">74.2% &rarr; 3.9% Exp</div>{render_exposure_drop_bar_html(74.2, 3.9)}</div>
            <div class="kpi red"><div class="kpi-lbl">ECOA 2 Southern Lock</div><div class="kpi-val">{s_s1['rep']['mc_intercept_rate']:.0f}% | Razish Light</div></div>
          </div>
          {_remap_v14_sheet_refs(render_s1_whale_shift_so_what_html(w1), 's1_whale')}
          <div class="isv-alert-box" style="margin-top:1.2mm;padding:0.9mm 1.5mm;font-size:8.2pt;">
            <strong style="color:#991b1b;">ECOA 2 EXPLOIT CUE (S2&rarr;CDR):</strong> If NAI 312/402 confirms 212th/213th south of Siberia, FASCAM the 13.7 km Bitter Springs wadi (3.9% exp), hold south via <span class="mono">{_esc(w1['isv_exposure']['optimal_dml_mgrs'])}</span>, &amp; exploit lightly screened Central Razish.
          </div>
        </div>
      </div>
      {s_s1['tp_html']}
    </div>
    """
    pages.append(_render_standard_page(
        page_num=34, total_pages=total_pages, accent="red", act_idx=1,
        story_beat="ECOA 2 Branch Playbook: FASCAM Bitter Springs wadi to trap 214th Tank while exploiting the lightly screened Central Corridor (Sh 18).",
        eyebrow="BACK OF SHEET 17 // PHASE 1.3 · ECOA 2 BRANCH: FULL SOUTHERN COMMIT & CENTRAL EXPLOIT",
        title="ECOA 2 BRANCH // FULL SOUTHERN COMMITMENT — BITTER SPRINGS CATK",
        badges=[("FLIP TO → SH 16 (ECOA 1 D+0) / SH 18 (ECOA 1)", "badge-atlas"), ("ECOA 2 (WHALE)", "badge-scenario red"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // PH 1.3 ECOA 2 PLAYBOOK",
        body_html=p14_s1_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # ==================================================================
    # PHASE 2: CENTRAL CORRIDOR & ENEMY ADAPTATION (SHEETS 18-22 // P35-P44)
    # ==================================================================
    pages.append(_render_protractor_map_page(
        page_num=35, total_pages=total_pages, accent="amber", act_idx=2,
        story_beat=f"Phase 2.1 (Big Picture): Road-bound Day-1 21st APC saturates K1 Valley ({w2['isv_exposure']['frontal_df_exposure_pct']:.1f}% DF) but leaves >18 deg saddles at {w2['bypass_audit']['bypass_df_exposure_pct']:.1f}% DF.",
        eyebrow="SHEET 18 FRONT // PHASE 2.1 · ECOA 1 (MLCOA): DAY-1 CENTRAL OVERVIEW (1:100,000)",
        title="ECOA 1 (MLCOA) // DAY-1 CENTRAL OVERVIEW — OPEN-SADDLE SEAM vs 21st APC",
        scenario_badge="ECOA 1 (MLCOA) · DAY 1",
        footer_left="HQ 81st MBCT (ISV) S2 // PH 2.1 DAY-1 CENTRAL WARGAME (1:100,000)",
        window=s_w2["win"], baseplate_jpg=s_w2["jpg"], svg_inner=s_w2["svg"], legend_items=s_w2["leg"],
        blue_dir="John Wayne Saddle Bypass", opfor_dir="Road-Bound 21st APC (K1)",
        orientation_note=f"{human_force_ratio(w2['rcp']['blue_total_wcp'], w2['rcp']['red_total_wcp'], w2['rcp']['overall_force_ratio'])} | DF {w2['isv_exposure']['frontal_df_exposure_pct']}%->{w2['bypass_audit']['bypass_df_exposure_pct']}%",
        has_viewshed=False, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_21,
    ))
    p16_w2_body = f"""
    <div class="back-stack">
      <div class="back-top-wg">
        <div class="card amber">
          <h2>Day-1 Central 5-Pillar Force Balance (81st MBCT vs 21st APC BTG)</h2>
          <div class="kpi-strip" style="grid-template-columns:1fr 1fr;margin-bottom:1.2mm;">
            <div class="kpi red"><div class="kpi-lbl">Overall Force Balance</div><div class="kpi-val">{_esc(human_force_ratio(w2['rcp']['blue_total_wcp'], w2['rcp']['red_total_wcp'], w2['rcp']['overall_force_ratio']))}</div></div>
            <div class="kpi emerald"><div class="kpi-lbl">Valley &rarr; Ridge Exposure</div><div class="kpi-val">{w2['isv_exposure']['frontal_df_exposure_pct']}% &rarr; {w2['bypass_audit']['bypass_df_exposure_pct']}% DF</div>{render_exposure_drop_bar_html(w2['isv_exposure']['frontal_df_exposure_pct'], w2['bypass_audit']['bypass_df_exposure_pct'])}</div>
          </div>
          {_rcp_table_html(w2)}
          <ul class="callout-list" style="margin-top:0.5mm;">
            <li><strong>Optimal DML (0% DF):</strong> <span class="mono">{_esc(w2['isv_exposure']['optimal_dml_mgrs'])}</span> ({w2['isv_exposure']['dml_to_ea_km']:.1f} km) &bull; <strong>Keyhole:</strong> {_esc((w2.get('tempo_intercept_audit') or {}).get('objective_keyhole_label', 'John Wayne >25° Saddle'))} ({w2['bypass_audit']['bypass_length_km']:.1f} km, {float((w2.get('tempo_intercept_audit') or {}).get('detour_ratio', 0.63)):.2f}&times;)</li>
            {render_cmbs_bounding_line_html(w2)}
            {render_tempo_reaction_line_html(w2)}
          </ul>
          {render_w2_playbook_left_html(w2)}
        </div>
        <div class="card-shaded amber">
          <h2>Day-1 Central Targets &amp; Open-Saddle Playbook</h2>
          {_unit_mgrs_table_html(s_w2['urows'], max_rows=7, compact=True)}
          {render_w2_playbook_right_html(w2)}
          <div class="isv-alert-box">
            <strong style="color:#991b1b;">DAY-1 S2 TAKEAWAY:</strong> Highway BTR-80As watch only 0–17% of saddles; dismounting at <span class="mono">{_esc(w2['isv_exposure']['optimal_dml_mgrs'])}</span> cuts exposure {w2['isv_exposure']['frontal_df_exposure_pct']:.1f}%&rarr;{w2['bypass_audit']['bypass_df_exposure_pct']:.1f}%. Kill 21st EW first to unlock Excalibur &amp; fracture OPFOR C2 &gt;100m.
          </div>
        </div>
      </div>
      {render_wargame_task_purpose_html('W2_81MBCT_VS_21APC_CENTRAL_DAY1', w2, accent='amber', display_title=_wg_tp_titles['W2_81MBCT_VS_21APC_CENTRAL_DAY1'])}
    </div>
    """
    pages.append(_render_standard_page(
        page_num=36, total_pages=total_pages, accent="amber", act_idx=2,
        story_beat="Exploits BTR-80A road tethering over John Wayne/Barasu ridges; zooms into Day-1 close BPs on Sheet 19.",
        eyebrow="BACK OF SHEET 18 // PHASE 2.1 · ECOA 1 (MLCOA): DAY-1 BALANCE & SADDLE PLAYBOOK",
        title="ECOA 1 (MLCOA) // DAY-1 21st APC BTG — UNADAPTED BYPASS ANALYTICS",
        badges=[("FLIP TO → SH 19 (M1) / SH 20 (E1)", "badge-atlas"), (f"DML {_esc(w2['isv_exposure']['optimal_dml_mgrs'])}", "badge-scale"), ("ECOA 1 (MLCOA) · DAY 1", "badge-scenario amber")],
        footer_left="HQ 81st MBCT (ISV) S2 // PH 2.1 DAY-1 PLAYBOOK",
        body_html=p16_w2_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P37-P38 (Sh 19): M1 Central Day-1 Close Fight (1:50k)
    pages.append(_render_protractor_map_page(
        page_num=37, total_pages=total_pages, accent="amber", act_idx=2,
        story_beat="Zoom 1:50k into K1 Razish: highway-tethered BTR-80As stack valley keyholes while saddles stay open.",
        eyebrow="SHEET 19 FRONT // PHASE 2.2 · ECOA 1 (MLCOA): DAY-1 CLOSE FIGHT AT RAZISH (1:50k)",
        title="ECOA 1 (MLCOA) // DAY-1 CLOSE FIGHT — HIGHWAY-TETHERED KEYHOLES (K1)",
        scenario_badge="ECOA 1 (MLCOA) · DAY 1",
        footer_left="HQ 81st MBCT (ISV) S2 // PH 2.2 DAY-1 CENTRAL DEFENSE (1:50,000)",
        window=s_m1["win"], baseplate_jpg=s_m1["jpg"], svg_inner=s_m1["svg"], legend_items=s_m1["leg"],
        blue_dir="Central Axis (W->E)", opfor_dir="Legacy Valley EA (K1)",
        orientation_note=f"MC Intercept {s_m1['rep']['mc_intercept_rate']:.0f}% | Off-Map: {len(s_m1['off_map'])}",
        has_viewshed=True, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_21,
    ))
    p18_m1_body = f"""
    <div class="back-stack">
      <div class="back-top-row">
        <div class="card amber">
          <h2>Day-1 Central Placed Units &amp; MGRS ({len(s_m1['off_map'])} Off-Map)</h2>
          {_unit_mgrs_table_html(s_m1['urows'], max_rows=12, compact=True)}
        </div>
        <div class="card-shaded amber">
          <h2>Day-1 Valley Vulnerability Audit (CALL Baseline vs First-MBCT)</h2>
          <div class="kpi-strip" style="grid-template-columns:1fr 1fr;margin-bottom:1.2mm;">
            <div class="kpi red"><div class="kpi-lbl">Frontal AA DF Risk</div><div class="kpi-val">{w2['isv_exposure']['frontal_df_exposure_pct']}% EXPOSED</div></div>
            <div class="kpi emerald"><div class="kpi-lbl">Saddle Bypass DF</div><div class="kpi-val">{w2['bypass_audit']['bypass_df_exposure_pct']}% DF</div>{render_exposure_drop_bar_html(w2['isv_exposure']['frontal_df_exposure_pct'], w2['bypass_audit']['bypass_df_exposure_pct'])}</div>
          </div>
          {_rcp_table_html(w2)}
          {render_p10_w2_pillar_so_what_html(w2)}
        </div>
      </div>
      {s_m1['tp_html']}
    </div>
    """
    pages.append(_render_standard_page(
        page_num=38, total_pages=total_pages, accent="amber", act_idx=2,
        story_beat="Provides every Day-1 keyhole MGRS grid before Sheet 20 checks whether OPFOR shifted >400m onto ridges.",
        eyebrow="BACK OF SHEET 19 // PHASE 2.2 · ECOA 1 (MLCOA): DAY-1 MGRS KEY & VALLEY AUDIT",
        title="ECOA 1 (MLCOA) // DAY-1 UNADAPTED BASELINE — VALLEY EXPOSURE AUDIT",
        badges=[("FLIP TO → SH 18 (W2) / SH 20 (E1)", "badge-atlas"), ("ECOA 1 (MLCOA) · DAY 1", "badge-scenario amber"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // PH 2.2 DAY-1 PLAYBOOK",
        body_html=p18_m1_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P39-P40 (Sh 20): E1 Shift Detection Trigger (Day-1 vs Adapted)
    pages.append(_render_protractor_map_page(
        page_num=39, total_pages=total_pages, accent="amber", act_idx=2,
        story_beat="S2 Adaptation Trigger: Enemy gets a vote — detect >400m Kornet & UMZ flank shifts onto John Wayne saddles.",
        eyebrow="SHEET 20 FRONT // PHASE 2.3 · ECOA 1 TRIGGER: DAY-1 → DAY-2 SHIFT (1:100,000)",
        title="ECOA 1 TRIGGER // DETECTING >400m FLANK ADAPTATION ON CENTRAL AXIS",
        scenario_badge="ECOA 1: DAY-1 → DAY-2",
        footer_left="HQ 81st MBCT (ISV) S2 // PH 2.3 ADAPTATION EVENT PLATE (1:100,000)",
        window=s_e1["win"], baseplate_jpg=s_e1["jpg"], svg_inner=s_e1["svg"], legend_items=s_e1["leg"],
        blue_dir="Day-1 Open vs Day-2 Shifted", opfor_dir=f"{len(e1['active_nais'])} NAIs | {len(e1['time_phase_lines'])} TPLs | {len(e1['tais'])} TAIs",
        orientation_note="Detects >400m Ridge Shift",
        has_viewshed=False, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_21,
    ))
    pages.append(_render_standard_page(
        page_num=40, total_pages=total_pages, accent="amber", act_idx=2,
        story_beat="Ghost-X/TLS checks NAI 301/306 for >400m shifts; Excalibur clears wadi OPs before MBCT executes Day-2 bypass (Sh 21).",
        eyebrow="BACK OF SHEET 20 // PHASE 2.3 · ECOA 1 TRIGGER: ADAPTATION EVENT MATRIX & HPTL",
        title="ECOA 1: DAY-1 → DAY-2 ADAPTED EVENT MATRIX, DSM & HPTL",
        badges=[("FLIP TO → SH 20–19 (DAY-1) / SH 23–22 (DAY-2)", "badge-atlas"), ("ECOA 1: DAY-1 → DAY-2", "badge-scenario amber"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // PH 2.3 SHIFT EVENT MATRIX",
        body_html=_eventtemp_back_body_html(
            e1, diag_e1_matrix, render_e1_so_what_left_html(e1), render_e1_hptl_so_what_right_html(e1),
            "BTR-80A route segment blocked",
            ev_tp_html=render_eventtemp_task_purpose_html("E1_DAY1_VS_ADAPTED_CENTRAL", e1, accent="amber"),
        ),
        patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P41-P42 (Sh 21): W3 Day-2 Adapted Overview & Counterfire Duel (1:100k)
    pages.append(_render_protractor_map_page(
        page_num=41, total_pages=total_pages, accent="amber", act_idx=2,
        story_beat=f"Phase 2.4 (Big Picture): Even after 21st APC shifts onto flank wadis, Barasu ridge walk cuts DF from {w3['isv_exposure']['frontal_df_exposure_pct']:.1f}% to {w3['bypass_audit']['bypass_df_exposure_pct']:.1f}%.",
        eyebrow="SHEET 21 FRONT // PHASE 2.4 · ECOA 1 (MLCOA): DAY-2 ADAPTED OVERVIEW (1:100,000)",
        title="ECOA 1 (MLCOA) // DAY-2 ADAPTED OVERVIEW — CENTRAL SEAM & COUNTERFIRE",
        scenario_badge="ECOA 1 (MLCOA) · DAY 2",
        footer_left="HQ 81st MBCT (ISV) S2 // PH 2.4 DAY-2 CENTRAL BYPASS (1:100,000)",
        window=s_w3["win"], baseplate_jpg=s_w3["jpg"], svg_inner=s_w3["svg"], legend_items=s_w3["leg"],
        blue_dir="South Saddle Envelopment", opfor_dir="Adapted 21st APC BTG",
        orientation_note=f"{human_force_ratio(w3['rcp']['blue_total_wcp'], w3['rcp']['red_total_wcp'], w3['rcp']['overall_force_ratio'])} | DF {w3['isv_exposure']['frontal_df_exposure_pct']}%->{w3['bypass_audit']['bypass_df_exposure_pct']}%",
        has_viewshed=False, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_21,
    ))
    cf3 = w3["rcp"]["counterfire"]
    p22_w3_body = f"""
    <div class="back-stack">
      <div class="back-top-wg">
        <div class="card amber">
          <h2>Day-1 vs Day-2 Comparison &amp; 5-Pillar Force Balance</h2>
          <table class="tbl">
            <thead><tr><th>Metric</th><th>Day-1 Unadapted</th><th>Day-2 Adapted</th></tr></thead>
            <tbody>
              <tr><td><strong>Overall Force Balance</strong></td><td>{_esc(human_force_ratio(w2['rcp']['blue_total_wcp'], w2['rcp']['red_total_wcp'], w2['rcp']['overall_force_ratio']))}</td><td>{_esc(human_force_ratio(w3['rcp']['blue_total_wcp'], w3['rcp']['red_total_wcp'], w3['rcp']['overall_force_ratio']))}</td></tr>
              <tr><td><strong>Valley &rarr; Bypass DF</strong></td><td>{w2['isv_exposure']['frontal_df_exposure_pct']}% &rarr; <span class="tag emerald">{w2['bypass_audit']['bypass_df_exposure_pct']}%</span></td><td>{w3['isv_exposure']['frontal_df_exposure_pct']}% &rarr; <span class="tag emerald">{w3['bypass_audit']['bypass_df_exposure_pct']}%</span></td></tr>
              <tr><td><strong>Optimal DML / Bypass</strong></td><td class="mono">{_esc(w2['isv_exposure']['optimal_dml_mgrs'])} ({w2['bypass_audit']['bypass_length_km']} km)</td><td class="mono">{_esc(w3['isv_exposure']['optimal_dml_mgrs'])} ({w3['bypass_audit']['bypass_length_km']} km)</td></tr>
            </tbody>
          </table>
          <h2 style="margin-top:0.9mm;">5-Pillar Force Balance (Day-2 Adapted)</h2>
          {_rcp_table_html(w3)}
          <ul class="callout-list" style="margin-top:0.45mm;">
            {render_cmbs_bounding_line_html(w3)}
            {render_tempo_reaction_line_html(w3)}
          </ul>
          {render_p14_w3_so_what_left_html(w2, w3)}
        </div>
        <div class="card-shaded amber">
          <h2>Counterfire Duel &amp; Adapted Unit Summary</h2>
          <div class="kpi-strip" style="grid-template-columns:1fr 1fr;margin-bottom:0.9mm;">
            <div class="kpi blue"><div class="kpi-lbl">Range Delta</div><div class="kpi-val">+{cf3['range_delta_km']} km Blue</div></div>
            <div class="kpi red"><div class="kpi-lbl">Dwell vs SP Arty</div><div class="kpi-val">{cf3['dwell_delta_s']:.0f}s Slow vs 2S19</div></div>
          </div>
          {_unit_mgrs_table_html(s_w3['urows'], max_rows=7, compact=True)}
          {render_p14_counterfire_right_html(w3)}
          <div class="isv-alert-box">
            <strong style="color:#991b1b;">COUNTERFIRE &amp; EW REALITY:</strong> M777A2 (+{cf3['range_delta_km']} km edge) packs up {abs(cf3['dwell_delta_s']):.0f}s slower vs 2S19M1 &mdash; kill 21st EW &amp; Prima radar first to unlock 4m Excalibur &amp; drop Ghost-X SHORAD below 33% abort.
          </div>
        </div>
      </div>
      {render_wargame_task_purpose_html('W3_81MBCT_VS_21APC_CENTRAL_ADAPTED', w3, accent='amber', display_title=_wg_tp_titles['W3_81MBCT_VS_21APC_CENTRAL_ADAPTED'])}
    </div>
    """
    pages.append(_render_standard_page(
        page_num=42, total_pages=total_pages, accent="amber", act_idx=2,
        story_beat="Enforces M777A2 <90s hip-shoots vs tracked 2S19M1 before zooming into adapted wadi close positions on Sheet 22.",
        eyebrow="BACK OF SHEET 21 // PHASE 2.4 · ECOA 1 (MLCOA): DAY-2 BYPASS & COUNTERFIRE DUEL",
        title="ECOA 1 (MLCOA) // ADAPTED 21st APC BTG — BYPASS & COUNTERFIRE PLAYBOOK",
        badges=[("FLIP TO → SH 20 (E1) / SH 22 (M2)", "badge-atlas"), ("ECOA 1 (MLCOA) · DAY 2", "badge-scenario amber"), (f"+{cf3['range_delta_km']}KM CF EDGE", "badge-scale")],
        footer_left="HQ 81st MBCT (ISV) S2 // PH 2.4 DAY-2 PLAYBOOK",
        body_html=p22_w3_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P43-P44 (Sh 22): M2 Central Day-2 Close Fight (1:50k)
    pages.append(_render_protractor_map_page(
        page_num=43, total_pages=total_pages, accent="amber", act_idx=2,
        story_beat="Zoom 1:50k into Day-2 adapted positions: CSOP Kornets and UMZ push >400m onto wadis while 2S19/EW stay 0% LOS.",
        eyebrow="SHEET 22 FRONT // PHASE 2.5 · ECOA 1 (MLCOA): DAY-2 ADAPTED CLOSE BPs (1:50k)",
        title="ECOA 1 (MLCOA) // DAY-2 CLOSE FIGHT — SHIFTED FLANK WADIS & CSOPs (K1)",
        scenario_badge="ECOA 1 (MLCOA) · DAY 2",
        footer_left="HQ 81st MBCT (ISV) S2 // PH 2.5 ADAPTED CENTRAL DEFENSE (1:50,000)",
        window=s_m2["win"], baseplate_jpg=s_m2["jpg"], svg_inner=s_m2["svg"], legend_items=s_m2["leg"],
        blue_dir="Central + Ridge Saddles", opfor_dir="Adapted Flank Wadi CSOPs",
        orientation_note=f"MC Intercept {s_m2['rep']['mc_intercept_rate']:.0f}% | >400m Shift Verified",
        has_viewshed=True, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_21,
    ))
    p24_m2_body = f"""
    <div class="back-stack">
      <div class="back-top-row">
        <div class="card amber">
          <h2>Day-2 Adapted Placed Units &amp; MGRS ({len(s_m2['off_map'])} Off-Map)</h2>
          {_unit_mgrs_table_html(s_m2['urows'], max_rows=12, compact=True)}
        </div>
        <div class="card-shaded amber">
          <h2>Day-1 &rarr; Day-2 Shift Deltas &amp; Top 5 HVTs</h2>
          <ul class="callout-list" style="font-size:8.1pt;line-height:1.12;margin-bottom:1.0mm;">
            <li><strong>Flank Shift Gate:</strong> {render_slant_bar_html(420, 600, suffix='m Min Shift')} &mdash; Kornet/UMZ contest &gt;18&deg; saddles (MC 95%&rarr;45%); 2S19M1 &amp; Leer-3 hold <strong>0.0% FLOT LOS</strong>.</li>
          </ul>
          <table class="tbl-compact">
            <thead><tr><th>Rank / Unit</th><th>HVT</th><th>Slant</th><th>Equipment (Est. Qty)</th></tr></thead>
            <tbody>
              {''.join(f"<tr><td>{milstd_icon_for_unit(r['short_label'], role=r['role'], faction='OPFOR', width_px=12, height_px=10, block=False)}<strong>#{i} {_esc(r['short_label'])}</strong></td><td>{r['hvt_score']:.0f}</td><td>{render_slant_bar_html(r['bda_pct'])}</td><td>{_esc(_trim_equipment_items(r['equipment'], 32))}</td></tr>" for i, r in enumerate(s_m2['urows'][:5], 1))}
            </tbody>
          </table>
          {render_p12_m2_vote_so_what_html(w2, w3)}
          <div class="isv-alert-box" style="padding:0.9mm 1.5mm;font-size:8.2pt;">
            <strong style="color:#991b1b;">COUNTER-SCHEME (S2&rarr;CDR):</strong> Pin Razish w/ 1 ISV Co, slip 2 BNs via Barasu/John Wayne saddles (Day-2 bypass cuts DF {w3['isv_exposure']['frontal_df_exposure_pct']:.1f}%&rarr;{w3['bypass_audit']['bypass_df_exposure_pct']:.1f}%, DML <span class="mono">{_esc(w3['isv_exposure']['optimal_dml_mgrs'])}</span>).
          </div>
        </div>
      </div>
      {s_m2['tp_html']}
    </div>
    """
    pages.append(_render_standard_page(
        page_num=44, total_pages=total_pages, accent="amber", act_idx=2,
        story_beat="Collapsing 21st APC in Central Corridor forces OPFOR Division Reserve commitment: Phase 3 24th Tank CATK (Sh 23).",
        eyebrow="BACK OF SHEET 22 // PHASE 2.5 · ECOA 1 (MLCOA): DAY-2 UNIT KEY & VOTE DELTAS",
        title="ECOA 1 (MLCOA) // DAY-2 ADAPTED DEFENSE — FLANK SHIFT & HVT MATRIX",
        badges=[("FLIP TO → SH 21 (W3) / SH 23 (ECOA 3)", "badge-atlas"), ("ECOA 1 (MLCOA) · DAY 2", "badge-scenario amber"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // PH 2.5 DAY-2 PLAYBOOK",
        body_html=p24_m2_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # ==================================================================
    # PHASE 3: 24th TANK COUNTERATTACK (SHEETS 23-24 // P45-P48)
    # ==================================================================
    pages.append(_render_protractor_map_page(
        page_num=45, total_pages=total_pages, accent="violet", act_idx=3,
        story_beat="S2 Trigger (DP-C2B): Distinguish static 21st Whale retention from 24th Tank west-bound T-90M spoiling columns.",
        eyebrow="SHEET 23 FRONT // PHASE 3.1 · TRIGGER: ECOA 2 WHALE vs ECOA 3 TANK CATK (1:100k)",
        title="ECOA 2 vs ECOA 3 TRIGGER // WHALE DEFENSE vs 24th TANK SPOILING ATTACK",
        scenario_badge="ECOA 2 vs ECOA 3",
        footer_left="HQ 81st MBCT (ISV) S2 // PH 3.1 COUNTER-TANK EVENT PLATE (1:100,000)",
        window=s_e3["win"], baseplate_jpg=s_e3["jpg"], svg_inner=s_e3["svg"], legend_items=s_e3["leg"],
        blue_dir="Whale Def vs 24th Tank CATK", opfor_dir=f"{len(e3['active_nais'])} NAIs | {len(e3['time_phase_lines'])} TPLs | {len(e3['tais'])} TAIs",
        orientation_note="Triggers DP-C2B Tank Ambush",
        has_viewshed=False, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_24,
    ))
    pages.append(_render_standard_page(
        page_num=46, total_pages=total_pages, accent="violet", act_idx=3,
        story_beat="If NAI 210/302 spots T-90Ms before H+15m, FASCAM K1 defiles in TAI 1-3 and stack Javelins for Sheet 24 close fight.",
        eyebrow="BACK OF SHEET 23 // PHASE 3.1 · ECOA 2 vs ECOA 3: EVENT MATRIX, DSM & HPTL",
        title="ECOA 2 WHALE vs ECOA 3 24th TANK ATTACK — EVENT MATRIX & HPTL",
        badges=[("FLIP TO → SH 24 (ECOA 3) / SH 25 (ECOA 4)", "badge-atlas"), ("ECOA 2 vs ECOA 3", "badge-scenario violet"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // PH 3.1 TANK EVENT MATRIX",
        body_html=_eventtemp_back_body_html(
            e3, diag_e3_matrix, render_e3_so_what_left_html(e3), render_e3_hptl_so_what_right_html(e3),
            "BTR-80A escort route blocked",
            ev_tp_html=render_eventtemp_task_purpose_html("E3_CAMPAIGN_DEFENSE_VS_24TK_ATK", e3, accent="violet"),
        ),
        patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P47-P48 (Sh 24): L3 24th Tank Integrated Spoiling Attack (1:50k Close Fight)
    pages.append(_render_protractor_map_page(
        page_num=47, total_pages=total_pages, accent="violet", act_idx=3,
        story_beat="Zoom 1:50k into K1 Razish: 24th Tank launches fixing, assault & exploitation T-90M/BMP-3M echelons west.",
        eyebrow="SHEET 24 FRONT // PHASE 3.2 · ECOA 3 (MDCOA): 24th TANK SPOILING ATTACK (1:50k)",
        title="ECOA 3 (MDCOA) // 24th TANK INTEGRATED SPOILING ATTACK AT CENTRAL AXIS",
        scenario_badge="ECOA 3 (MDCOA) · 24th TK",
        footer_left="HQ 81st MBCT (ISV) S2 // PH 3.2 24th TANK ATTACK (1:50,000)",
        window=s_l3["win"], baseplate_jpg=s_l3["jpg"], svg_inner=s_l3["svg"], legend_items=s_l3["leg"],
        blue_dir="Central Consolidation Defense", opfor_dir="E->W T-90M Fixing/Assault",
        orientation_note=f"MC Intercept {s_l3['rep']['mc_intercept_rate']:.0f}% | Off-Map: {len(s_l3['off_map'])}",
        has_viewshed=True, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_24,
    ))
    p28_l3_body = f"""
    <div class="back-stack">
      <div class="back-top-row" style="height:102mm;">
        <div class="card violet">
          <h2>24th Tank Spoiling Attack Placed Units &amp; MGRS ({len(s_l3['off_map'])} Off-Map)</h2>
          {_unit_mgrs_table_html(s_l3['urows'], max_rows=12, compact=True)}
        </div>
        <div class="card violet">
          <h2>Integrated Attack DOCTEMP // Echeloned Fixing, Assault &amp; Breach</h2>
          <div class="diag-fill">{diag_tt_ia}</div>
        </div>
      </div>
      {s_l3['tp_html']}
    </div>
    """
    pages.append(_render_standard_page(
        page_num=48, total_pages=total_pages, accent="violet", act_idx=3,
        story_beat="Now carries full 24th Tank MGRS grids alongside offensive echelonment; culmination triggers Phase 4 Granite (Sh 25).",
        eyebrow="BACK OF SHEET 24 // PHASE 3.2 · ECOA 3 (MDCOA): 24th TANK MGRS KEY & DOCTEMP",
        title="ECOA 3 (MDCOA) // 24th TANK SPOILING ATTACK — MGRS KEY & DOCTEMP",
        badges=[("FLIP TO → SH 23 (E3) / SH 25 (ECOA 4)", "badge-atlas"), ("ECOA 3 (MDCOA) · 24th TK", "badge-scenario violet"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // PH 3.2 24th TANK PLAYBOOK",
        body_html=p28_l3_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # ==================================================================
    # PHASE 4: GRANITE PASS EXPLOITATION (SHEETS 25-26 // P49-P52)
    # ==================================================================
    pages.append(_render_protractor_map_page(
        page_num=49, total_pages=total_pages, accent="emerald", act_idx=4,
        story_beat=f"Phase 4.1 (Big Picture): Sequel 12th MTZD (72% slant) holds K6 Granite Pass; MBCT envelops >18 deg ridge ({w5['isv_exposure']['frontal_df_exposure_pct']:.1f}% -> {w5['bypass_audit']['bypass_df_exposure_pct']:.1f}% DF).",
        eyebrow="SHEET 25 FRONT // PHASE 4.1 · ECOA 4 (SEQUEL): GRANITE >18° RIDGE SEAM (1:100k)",
        title="ECOA 4 (SEQUEL) // GRANITE RIDGE SEAM — 81st MBCT vs 12th MTZD RELIEF",
        scenario_badge="ECOA 4 (SEQUEL) · GRANITE",
        footer_left="HQ 81st MBCT (ISV) S2 // PH 4.1 GRANITE RIDGE BYPASS (1:100,000)",
        window=s_w5["win"], baseplate_jpg=s_w5["jpg"], svg_inner=s_w5["svg"], legend_items=s_w5["leg"],
        blue_dir=">18 deg Granite Saddle", opfor_dir="12th MTZD Relief (K6)",
        orientation_note=f"Blue {w5['rcp']['overall_force_ratio']:.1f}:1 | DF {w5['isv_exposure']['frontal_df_exposure_pct']}%->{w5['bypass_audit']['bypass_df_exposure_pct']}%",
        has_viewshed=False, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_12,
    ))
    p30_w5_body = f"""
    <div class="back-stack">
      <div class="back-top-wg">
        <div class="card emerald">
          <h2>Granite 5-Pillar Force Balance &amp; Ridge Bypass Telemetry</h2>
          {_rcp_table_html(w5)}
          <ul class="callout-list" style="margin-top:0.5mm;">
            <li><strong>Exposure Cut:</strong> {w5['isv_exposure']['frontal_df_exposure_pct']:.1f}% &rarr; <strong>{w5['bypass_audit']['bypass_df_exposure_pct']:.1f}% DF</strong> &bull; <strong>Keyhole:</strong> {_esc((w5.get('tempo_intercept_audit') or {}).get('objective_keyhole_label', 'West Granite >25° Ridge'))} ({w5['bypass_audit']['bypass_length_km']:.1f} km, {float((w5.get('tempo_intercept_audit') or {}).get('detour_ratio', 0.60)):.2f}&times;)</li>
            {render_cmbs_bounding_line_html(w5)}
            {render_tempo_reaction_line_html(w5)}
          </ul>
          {render_p24_w5_so_what_left_html(w5)}
        </div>
        <div class="card-shaded emerald">
          <h2>Granite Exploitation Branch DSM // Handling Remaining Tank Reserves</h2>
          <table class="tbl">
            <thead><tr><th>DP</th><th>Confirmed Trigger / Window</th><th>Linked TAI &amp; Blue Action</th></tr></thead>
            <tbody>
              {''.join(f"<tr><td style='white-space:nowrap;'><strong>{_esc(d['dp_id'])}</strong></td><td>{_esc(d['enemy_decision'].replace('ECOA2_WHALE_ADAPTED', 'Whale Hook (Adapted)').replace('ECOA2_24TK_SPOILING', '24th Tank CATK'))} ({_esc(d['trigger_window'])})</td><td><strong>{_esc(human_tai_text(d['linked_tai']))}:</strong> {_esc(d['friendly_action'])}</td></tr>" for d in e3['dsm'])}
            </tbody>
          </table>
          {render_p24_e3_branch_right_html(e3)}
        </div>
      </div>
      {render_wargame_task_purpose_html('W5_81MBCT_VS_12MTZD_GRANITE', w5, accent='emerald', display_title=_wg_tp_titles['W5_81MBCT_VS_12MTZD_GRANITE'])}
    </div>
    """
    pages.append(_render_standard_page(
        page_num=50, total_pages=total_pages, accent="emerald", act_idx=4,
        story_beat="Highlights Blue's triple Granite advantage (1.4:1 WCP, 0.0% DF ridge, +30s artillery flip) before 1:50k close fight (Sh 26).",
        eyebrow="BACK OF SHEET 25 // PHASE 4.1 · ECOA 4 (SEQUEL): GRANITE AUDIT & TANK DSM",
        title="ECOA 4 (SEQUEL) // GRANITE >18° INFILTRATION & COUNTER-TANK DSM",
        badges=[("FLIP TO → SH 23 (E3) / SH 26 (L2)", "badge-atlas"), ("ECOA 4 (SEQUEL) · GRANITE", "badge-scenario emerald"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // PH 4.1 GRANITE PLAYBOOK",
        body_html=p30_w5_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P51-P52 (Sh 26): L2 12th MTZD Relief Close Fight (1:50k)
    pages.append(_render_protractor_map_page(
        page_num=51, total_pages=total_pages, accent="emerald", act_idx=4,
        story_beat="Zoom 1:50k into K6 Granite Pass: battered 72%-slant 12th MTZD sets astride the pass with towed 2A65 guns.",
        eyebrow="SHEET 26 FRONT // PHASE 4.2 · ECOA 4 (SEQUEL): 12th MTZD AT GRANITE PASS (1:50k)",
        title="ECOA 4 (SEQUEL) // 12th MOTORIZED RELIEF AT NORTH GRANITE PASS (K6)",
        scenario_badge="ECOA 4 (SEQUEL) · GRANITE",
        footer_left="HQ 81st MBCT (ISV) S2 // PH 4.2 GRANITE PASS DEFENSE (1:50,000)",
        window=s_l2["win"], baseplate_jpg=s_l2["jpg"], svg_inner=s_l2["svg"], legend_items=s_l2["leg"],
        blue_dir="North Granite Axis (SW->NE)", opfor_dir="Granite Relief Defense (K6)",
        orientation_note=f"MC Intercept {s_l2['rep']['mc_intercept_rate']:.0f}% | Off-Map: {len(s_l2['off_map'])}",
        has_viewshed=True, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_12,
    ))
    cf5 = w5["rcp"]["counterfire"]
    p32_l2_body = f"""
    <div class="back-stack">
      <div class="back-top-row">
        <div class="card emerald">
          <h2>12th Motorized Relief Placed Units &amp; MGRS ({len(s_l2['off_map'])} Off-Map)</h2>
          {_unit_mgrs_table_html(s_l2['urows'], max_rows=12, compact=True)}
        </div>
        <div class="card-shaded emerald">
          <h2>M777A2 vs 2A65 Counterfire Dominance Flip &amp; Granite Edge</h2>
          <div class="kpi-strip" style="grid-template-columns:1fr 1fr;margin-bottom:1.1mm;">
            <div class="kpi emerald"><div class="kpi-lbl">Range Overmatch</div><div class="kpi-val">+{cf5['range_delta_km']} km M777A2</div></div>
            <div class="kpi emerald"><div class="kpi-lbl">Dwell Flip vs 2A65</div><div class="kpi-val">+{cf5['dwell_delta_s']:.0f}s Faster Blue</div></div>
          </div>
          <table class="tbl-compact">
            <thead><tr><th>Fires / Terrain Metric</th><th>Blue (M777A2 / ISV)</th><th>12th MTZD (2A65 / BTR-82A)</th><th>Advantage</th></tr></thead>
            <tbody>
              <tr><td><strong>Max Indirect Reach</strong></td><td>30.0 km (Excalibur)</td><td>24.7 km (2A65 Msta-B)</td><td><span class="tag blue">BLUE +{cf5['range_delta_km']} KM</span></td></tr>
              <tr><td><strong>Pack-Up &amp; DEM Siting</strong></td><td>180s (Towed) &middot; &gt;18&deg; Ridge</td><td>210s (1.35k rear PAAs) &middot; &le;8&deg; MSR</td><td><span class="tag emerald">BLUE +{cf5['dwell_delta_s']:.0f}S</span></td></tr>
              <tr><td><strong>Granite Ridge Exposure</strong></td><td>{w5['bypass_audit']['bypass_df_exposure_pct']:.1f}% DF (&gt;18&deg; crest)</td><td>{w5['isv_exposure']['frontal_df_exposure_pct']:.1f}% K6 pass (~1k crag inf)</td><td><span class="tag emerald">0% DF CREST</span></td></tr>
              <tr><td><strong>Unit Combat &amp; EW Edge</strong></td><td>~88% Slant | 100% ATAK/Excalibur</td><td>~72% Relief | T0 EW OFF / 11% AD</td><td><span class="tag blue">BLUE 1.4 : 1</span></td></tr>
            </tbody>
          </table>
          <div class="isv-alert-box" style="border-color:#15803d;background:#f0fdf4;padding:0.9mm 1.5mm;font-size:8.2pt;">
            <strong style="color:#166534;">BLUE COUNTERFIRE, DEM &amp; EW EDGE:</strong> 12th MTZD locks onto &le;8&deg; MSRs w/ 1.35 km rear towed 2A65 PAAs (210s lag), ~1 km crag infantry &amp; T0 EW OFF (4m Excalibur unlocked, 11% SHORAD &lt;33% abort); 2&times; ISV BNs envelop Granite Ridge at 0.0% DF.
          </div>
        </div>
      </div>
      {s_l2['tp_html']}
    </div>
    """
    pages.append(_render_standard_page(
        page_num=52, total_pages=total_pages, accent="emerald", act_idx=4,
        story_beat="Closes the main 96-hour campaign story at Granite Pass victory; Sheets 27-28 cover the alternate tracked IFV COA.",
        eyebrow="BACK OF SHEET 26 // PHASE 4.2 · ECOA 4 (SEQUEL): 12th MTZD KEY & COUNTERFIRE",
        title="ECOA 4 (SEQUEL) // 12th MTZD GRANITE RELIEF — MGRS KEY & CF FLIP",
        badges=[("FLIP TO → SH 25 (W5) / SH 27 (ECOA 1-IFV)", "badge-atlas"), ("ECOA 4 (SEQUEL) · GRANITE", "badge-scenario emerald"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // PH 4.2 GRANITE PLAYBOOK",
        body_html=p32_l2_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # ==================================================================
    # APPENDIX A: ALTERNATE TRACKED IFV COA (SHEETS 27-28 // P53-P56)
    # ==================================================================
    w4_kh = str((w4.get("tempo_intercept_audit") or {}).get("objective_keyhole_label", "K8 CHOD >25° Crags"))
    w4_det = float((w4.get("tempo_intercept_audit") or {}).get("detour_ratio", 0.98))
    pages.append(_render_protractor_map_page(
        page_num=53, total_pages=total_pages, accent="slate", act_idx=5,
        story_beat=f"Appendix Branch (If Tracked IFV): 111th BMP-3Ms saturate K1 ({w4['isv_exposure']['frontal_df_exposure_pct']:.1f}% DF), while north-flank {w4_kh} ({w4_det:.2f}x) cuts DF to {w4['bypass_audit']['bypass_df_exposure_pct']:.1f}% at 8.1:1 Javelin.",
        eyebrow="SHEET 27 FRONT // APPENDIX A.1 · ECOA 1-IFV (VARIANT): TRACKED IFV OVERVIEW (1:100k)",
        title="ECOA 1-IFV (VARIANT) // IF TRACKED IFV — 81st MBCT vs 111th BMP-3M/T-90M",
        scenario_badge="ECOA 1-IFV (VARIANT)",
        footer_left="HQ 81st MBCT (ISV) S2 // APPX A.1 111th IFV WARGAME (1:100,000)",
        window=s_w4["win"], baseplate_jpg=s_w4["jpg"], svg_inner=s_w4["svg"], legend_items=s_w4["leg"],
        blue_dir=f"{w4_kh} ({w4_det:.2f}x)", opfor_dir="111th BMP-3M + T-90M (K1)",
        orientation_note=f"Blue {w4['rcp']['overall_force_ratio']:.1f}:1 | DF {w4['isv_exposure']['frontal_df_exposure_pct']}%->{w4['bypass_audit']['bypass_df_exposure_pct']}%",
        has_viewshed=False, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_111,
    ))
    p34_w4_body = f"""
    <div class="back-stack">
      <div class="back-top-wg">
        <div class="card slate">
          <h2>Appendix A 5-Pillar Force Balance (81st MBCT vs 111th Tracked IFV BTG)</h2>
          <div class="kpi-strip" style="grid-template-columns:1fr 1fr;margin-bottom:0.8mm;">
            <div class="kpi blue"><div class="kpi-lbl">Overall Force Balance</div><div class="kpi-val">{_esc(human_force_ratio(w4['rcp']['blue_total_wcp'], w4['rcp']['red_total_wcp'], w4['rcp']['overall_force_ratio']))}</div></div>
            <div class="kpi emerald"><div class="kpi-lbl">Valley &rarr; North Crags DF</div><div class="kpi-val">{w4['isv_exposure']['frontal_df_exposure_pct']}% &rarr; {w4['bypass_audit']['bypass_df_exposure_pct']}% DF</div>{render_exposure_drop_bar_html(w4['isv_exposure']['frontal_df_exposure_pct'], w4['bypass_audit']['bypass_df_exposure_pct'])}</div>
          </div>
          {_rcp_table_html(w4)}
          <ul class="callout-list" style="margin-top:0.5mm;">
            <li><strong>Optimal DML (0% DF):</strong> <span class="mono">{_esc(w4['isv_exposure']['optimal_dml_mgrs'])}</span> ({w4['isv_exposure']['dml_to_ea_km']:.1f} km W) &bull; <strong>Keyhole:</strong> {_esc(w4_kh)} ({w4['bypass_audit']['bypass_length_km']:.1f} km, {w4_det:.2f}&times;)</li>
            {render_cmbs_bounding_line_html(w4)}
            {render_tempo_reaction_line_html(w4)}
          </ul>
          {render_w4_playbook_left_html(w4)}
        </div>
        <div class="card-shaded slate">
          <h2>Appendix A Key 111th IFV Targets &amp; Anti-Armor Playbook</h2>
          {_unit_mgrs_table_html(s_w4['urows'], max_rows=7, compact=True)}
          {render_w4_playbook_right_html(w4)}
          <div class="isv-alert-box">
            <strong style="color:#991b1b;">111th IFV DEM TAKEAWAY:</strong> 111th perches on <strong>14&ndash;23&deg; rocky rims (+50&ndash;77 m, 352 m tight overwatch)</strong>; skip K1 floor ({w4['isv_exposure']['frontal_df_exposure_pct']:.1f}% DF) &amp; take north-flank <strong>{_esc(w4_kh)}</strong> via <span class="mono">{_esc(w4['isv_exposure']['optimal_dml_mgrs'])}</span> ({w4_det:.2f}&times;, &gt;25&deg; Red No-Go) for 8.1:1 passive Javelin top-attack (95% APS bypass).
          </div>
        </div>
      </div>
      {render_wargame_task_purpose_html('W4_81MBCT_VS_111IFV_CENTRAL', w4, accent='slate', display_title=_wg_tp_titles['W4_81MBCT_VS_111IFV_CENTRAL'])}
    </div>
    """
    pages.append(_render_standard_page(
        page_num=54, total_pages=total_pages, accent="slate", act_idx=5,
        story_beat=f"North-flank {w4_kh} ({w4_det:.2f}x detour, Red IFV No-Go) avoids southern defile traps before Sheet 28 close BPs.",
        eyebrow="BACK OF SHEET 27 // APPENDIX A.1 · ECOA 1-IFV (VARIANT): 111th IFV PLAYBOOK",
        title="ECOA 1-IFV (VARIANT) // 81st MBCT vs 111th TRACKED IFV — JAVELIN EDGE",
        badges=[("FLIP TO → SH 28 (L1 CLOSE BPs)", "badge-atlas"), (f"DML {_esc(w4['isv_exposure']['optimal_dml_mgrs'])}", "badge-scale"), ("ECOA 1-IFV (VARIANT)", "badge-scenario slate")],
        footer_left="HQ 81st MBCT (ISV) S2 // APPX A.1 111th IFV PLAYBOOK",
        body_html=p34_w4_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    # P55-P56 (Sh 28): L1 111th IFV Close Fight (1:50k)
    pages.append(_render_protractor_map_page(
        page_num=55, total_pages=total_pages, accent="slate", act_idx=5,
        story_beat="Final Plate (1:50k Close Fight): 111th BMP-3M companies interlock central keyholes while >25 deg crags stay open to Javelins.",
        eyebrow="SHEET 28 FRONT // APPENDIX A.2 · ECOA 1-IFV (VARIANT): 111th BMP-3M CLOSE (1:50k)",
        title="ECOA 1-IFV (VARIANT) // 111th MECH (BMP-3M + T-90M) CLOSE AT RAZISH",
        scenario_badge="ECOA 1-IFV (VARIANT)",
        footer_left="HQ 81st MBCT (ISV) S2 // APPX A.2 111th IFV CLOSE FIGHT (1:50,000)",
        window=s_l1["win"], baseplate_jpg=s_l1["jpg"], svg_inner=s_l1["svg"], legend_items=s_l1["leg"],
        blue_dir="Central Axis (W->E)", opfor_dir="111th BMP-3M Keyholes",
        orientation_note=f"MC Intercept {s_l1['rep']['mc_intercept_rate']:.0f}% | Off-Map: {len(s_l1['off_map'])}",
        has_viewshed=True, patch_uri=patch_uri, ranger_uri=ranger_uri,
        collar_orbat_html=collar_111,
    ))
    p36_l1_body = f"""
    <div class="back-stack">
      <div class="back-top-row">
        <div class="card slate">
          <h2>111th Tracked IFV Placed Units &amp; MGRS ({len(s_l1['off_map'])} Off-Map)</h2>
          {_unit_mgrs_table_html(s_l1['urows'], max_rows=12, compact=True)}
        </div>
        <div class="card-shaded slate">
          <h2>111th IFV Overmatch &amp; Crag Javelin Audit</h2>
          {render_l1_ifv_overmatch_right_html(w4)}
        </div>
      </div>
      {s_l1['tp_html']}
    </div>
    """
    pages.append(_render_standard_page(
        page_num=56, total_pages=total_pages, accent="slate", act_idx=5,
        story_beat="Closes the 56-page Battle Book with 111th BMP-3M DEM siting (14-23 deg rims +50-77m, 352m ovw), MGRS grids & >25 deg Javelin top-attack (95% APS bypass).",
        eyebrow="BACK OF SHEET 28 // APPENDIX A.2 · ECOA 1-IFV (VARIANT): 111th UNIT KEY & AUDIT",
        title="ECOA 1-IFV (VARIANT) // 111th TRACKED IFV — MGRS KEY & OVERMATCH MATRIX",
        badges=[("FLIP TO → SH 27 (W4) / SH 1 (COVER)", "badge-atlas"), ("ECOA 1-IFV (VARIANT)", "badge-scenario slate"), ("UNCLASSIFIED", "badge-unclass")],
        footer_left="HQ 81st MBCT (ISV) S2 // APPX A.2 111th IFV PLAYBOOK",
        body_html=p36_l1_body, patch_uri=patch_uri, ranger_uri=ranger_uri,
    ))

    doc_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>81st MBCT (ISV) // NTC Protractor Threat Template Catalog 11x17 (DB-Compiled)</title>
  <style>
{_CATALOG_CSS}
{DOCTEMP_BACKCARD_CSS}
  </style>
</head>
<body>
  {''.join(pages)}
</body>
</html>
"""
    html_path = out_base / "NTC_81st_MBCT_Threat_Template_Catalog_11x17_DB_COMPILED.html"
    pdf_path = out_base / "NTC_81st_MBCT_Threat_Template_Catalog_11x17_DB_COMPILED.pdf"
    html_path.write_text(doc_html, encoding="utf-8")

    cmd = [
        CHROME_BIN,
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}",
        html_path.resolve().as_uri(),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not pdf_path.exists():
        raise RuntimeError(f"Chrome PDF build failed (rc={proc.returncode}): {proc.stderr}")

    pub_path: Path | None = None
    if publish_pdf_path is not None:
        pub_path = Path(publish_pdf_path)
        pub_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pdf_path, pub_path)

    return {
        "html": html_path,
        "pdf": pdf_path,
        "published_pdf": pub_path,
        "foundation_db_sha256": db_sha,
    }


if __name__ == "__main__":
    res = build_compiled_catalog()
    print(f"Compiled Catalog PDF: {res['pdf']} | Published: {res['published_pdf']}")
