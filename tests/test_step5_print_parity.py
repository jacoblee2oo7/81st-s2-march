"""Step 5 Print-Catalog Doctrinal Reference Parity & Phase-6 Hygiene Tests."""

from __future__ import annotations

import hashlib
import json
import re
import sys
import unittest
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import DEFAULT_DB_PATH
from ipb_compiler.layer8_catalog import (
    CATALOG_OUT_DIR,
    PUBLISHED_PDF_PATH,
    backpage_insights as bi,
)
from ipb_compiler.layer8_catalog.audit_catalog import (
    EXPECTED_PAGES,
    LEGACY_DIR,
    LEGACY_PDFS,
)

EXPECTED_DB_SHA256 = "8ff99cc32dc4fa87c9aa05f94bab34720b32d91f1b90501525b48a613975617a"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


class TestStep5PrintParity(unittest.TestCase):
    """Verify all 10 Step-5 PRINT/DEFER doctrinal callouts & Phase-6 hygiene invariants."""

    def test_backpage_insights_helpers_contain_all_step5_doctrinal_callouts(self) -> None:
        march = json.loads(
            (ROOT / "out" / "wargame_reports" / "northern_march_event_template.json").read_text(
                encoding="utf-8"
            )
        )
        p02_html = bi.render_p02_metrics_guide_html()
        p15_lidar_html = bi.render_p04_lidar_vrm_summary_html({})
        p16_doors_html = bi.render_p10_5doors_bowls_right_html(march)
        p23_t0_html = bi.render_hourly_dedicated_page_html(march, "file:///tmp/x.png", "t0")
        p24_t1_html = bi.render_hourly_dedicated_page_html(march, "file:///tmp/x.png", "t1")
        p25_t2_html = bi.render_hourly_dedicated_page_html(march, "file:///tmp/x.png", "t2")

        # Group 1 (#013, #018, #066): Terrain & Counter-Mobility Factors
        for frag in (p15_lidar_html, p24_t1_html):
            self.assertIn("1.04", frag)
            self.assertIn("0.99", frag)
            self.assertIn("0.74", frag)
            self.assertIn("IMR-3M", frag)
            self.assertIn("MDK-3", frag)
            self.assertIn("25&ndash;45 min/pit", frag)
            self.assertIn("4-min", frag)
            self.assertIn("35&ndash;45 min", frag)
            self.assertIn("AT-ditch", frag)
            self.assertIn("TM-62M", frag)

        # Group 2 (#037, #048, #074, #075): S2 Deception, Aviation & Rear-Area NAI Indicators
        self.assertIn("2S19", p16_doors_html)
        self.assertIn("2 km offset", p16_doors_html)
        self.assertIn("Ka-52", p16_doors_html)
        self.assertIn("Mi-28", p16_doors_html)
        self.assertIn("8&ndash;10 km", p16_doors_html)
        self.assertIn("Ataka", p16_doors_html)
        self.assertIn("Vikhr", p16_doors_html)
        self.assertIn("BREM-1", p16_doors_html)
        self.assertIn("3&ndash;5 km aft", p16_doors_html)
        self.assertIn("BMedP", p16_doors_html)
        self.assertIn("2 km offset", p23_t0_html)
        self.assertIn("Ka-52", p23_t0_html)
        self.assertIn("BREM-1", p25_t2_html)
        self.assertIn("BMedP", p25_t2_html)

        # Group 3 (#055, #085, #087): 81st MBCT (ISV) Survivability & Seam Rules
        self.assertIn("300&ndash;1,000 m", p02_html)
        self.assertIn("fiber", p02_html.lower())
        self.assertIn("&lt;20 s", p02_html)
        self.assertIn("MR-846-A", p02_html)
        self.assertIn("75%", p02_html)
        self.assertIn("Golden Hour", p02_html)
        self.assertIn("CASEVAC", p02_html)
        self.assertIn("300&ndash;1,000 m", p23_t0_html)
        self.assertIn("75%", p25_t2_html)
        self.assertIn("CASEVAC", p25_t2_html)

        # Tag balance, >= 8.0pt CSS floor, zero Auth/Authorized, zero preserveAspectRatio="none"
        for name, frag in (
            ("p02", p02_html),
            ("p15_lidar", p15_lidar_html),
            ("p16_doors", p16_doors_html),
            ("p23_t0", p23_t0_html),
            ("p24_t1", p24_t1_html),
            ("p25_t2", p25_t2_html),
        ):
            self.assertEqual(
                len(re.findall(r"<div[\s>]", frag, re.I)),
                len(re.findall(r"</div>", frag, re.I)),
                msg=f"Unbalanced <div> in {name}",
            )
            self.assertEqual(
                len(re.findall(r"<table[\s>]", frag, re.I)),
                len(re.findall(r"</table>", frag, re.I)),
                msg=f"Unbalanced <table> in {name}",
            )
            self.assertNotRegex(frag, r"\bAuth(?:orized|/Act)?\b", msg=f"Auth leak in {name}")
            self.assertNotIn('preserveAspectRatio="none"', frag)
            pts = [float(x) for x in re.findall(r"font-size:\s*([0-9.]+)\s*pt", frag)]
            if pts:
                self.assertGreaterEqual(min(pts), 8.0, msg=f"Sub-8pt CSS in {name}: {min(pts)}")

    def test_published_pdf_step5_parity_geometry_and_immutability(self) -> None:
        local_pdf = CATALOG_OUT_DIR / "NTC_81st_MBCT_Threat_Template_Catalog_11x17_DB_COMPILED.pdf"
        self.assertTrue(local_pdf.exists(), msg=f"Missing compiled PDF: {local_pdf}")
        self.assertTrue(PUBLISHED_PDF_PATH.exists(), msg=f"Missing published PDF: {PUBLISHED_PDF_PATH}")
        self.assertEqual(_sha256(local_pdf), _sha256(PUBLISHED_PDF_PATH))
        self.assertEqual(_sha256(DEFAULT_DB_PATH), EXPECTED_DB_SHA256)

        for fname in LEGACY_PDFS:
            lp = LEGACY_DIR / fname
            self.assertTrue(lp.exists(), msg=f"Legacy PDF missing: {lp}")
            self.assertGreater(lp.stat().st_size, 1_000_000)

        doc = pymupdf.open(str(PUBLISHED_PDF_PATH))
        try:
            self.assertEqual(len(doc), EXPECTED_PAGES)
            full_text_parts: list[str] = []
            max_y1 = 0.0
            min_rendered_pt = float("inf")
            sub7_spans = 0

            for idx, pg in enumerate(doc, start=1):
                txt = pg.get_text("text")
                full_text_parts.append(txt)
                self.assertIn(f"PAGE {idx:02d} OF {EXPECTED_PAGES}", txt)
                self.assertNotRegex(txt, r"\bAuth(?:orized|/Act)?\b", msg=f"Auth leak on P{idx:02d}")
                blocks = pg.get_text("blocks")
                pg_max_y1 = max((float(b[3]) for b in blocks if str(b[4]).strip()), default=0.0)
                max_y1 = max(max_y1, pg_max_y1)
                self.assertLessEqual(pg_max_y1, 781.5, msg=f"Footer/body clip on P{idx:02d}: {pg_max_y1:.1f}pt")

                for b in pg.get_text("dict").get("blocks", []):
                    for line in b.get("lines", []):
                        for sp in line.get("spans", []):
                            st = str(sp.get("text", "")).strip()
                            if not st:
                                continue
                            sz = float(sp.get("size", 0.0))
                            min_rendered_pt = min(min_rendered_pt, sz)
                            if sz <= 7.0:
                                sub7_spans += 1

            self.assertLessEqual(max_y1, 781.5)
            self.assertGreater(min_rendered_pt, 7.0)
            self.assertEqual(sub7_spans, 0)

            full_text = "\n".join(full_text_parts)
            required_pdf_tokens = (
                "1.04",
                "0.99",
                "0.74",
                "IMR-3M",
                "MDK-3",
                "min/pit",
                "4-min",
                "35",
                "AT-ditch",
                "2 km offset",
                "Ka-52",
                "Mi-28",
                "Ataka",
                "Vikhr",
                "BREM-1",
                "3–5 km aft",
                "BMedP",
                "300–1,000",
                "MR-846-A",
                "75%",
                "Golden Hour",
                "CASEVAC",
            )
            for tok in required_pdf_tokens:
                self.assertIn(tok, full_text, msg=f"Missing Step-5 token {tok!r} in published PDF")
        finally:
            doc.close()


if __name__ == "__main__":
    unittest.main()
