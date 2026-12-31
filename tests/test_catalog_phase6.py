"""Unit & Integration Tests for Phase 6 DB-Compiled 52-Page (26 Duplex Sheet) 11x17 Threat Template Catalog."""

from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import DEFAULT_DB_PATH
from ipb_compiler.layer8_catalog import (
    CATALOG_OUT_DIR,
    PUBLISHED_PDF_PATH,
    audit_compiled_catalog,
    build_compiled_catalog,
)
from ipb_compiler.layer8_catalog.audit_catalog import (
    EXPECTED_OVERLAYS,
    LEGACY_DIR,
    LEGACY_PDFS,
    QA_RASTER_PAGES,
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


class TestCatalogPhase6(unittest.TestCase):
    def test_compiled_catalog_dom_fonts_52_pages_and_no_clipping(self) -> None:
        sha_before = _sha256(DEFAULT_DB_PATH)
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            built = build_compiled_catalog(tdir / "cat", publish_pdf_path=None)
            audit = audit_compiled_catalog(
                html_path=built["html"],
                pdf_path=built["pdf"],
                published_pdf_path=None,
                qa_png_dir=tdir / "qa_pages",
                expected_db_sha256=sha_before,
            )
            self.assertTrue(
                audit["all_hard_gates_passed"],
                msg=f"Failed gates: {[g for g in audit['qa_gates'] if not g['passed']]}",
            )
            self.assertEqual(len(audit["qa_gates"]), 8)
            gate_map = {g["gate_id"]: g for g in audit["qa_gates"]}
            self.assertIn("PDF_EXACT_56_TABLOID_PAGES", gate_map)
            self.assertTrue(gate_map["PDF_EXACT_56_TABLOID_PAGES"]["passed"])
            self.assertIn("PDF_RENDERED_FONT_FLOOR_GT_7PT", gate_map)
            self.assertTrue(gate_map["PDF_RENDERED_FONT_FLOOR_GT_7PT"]["passed"])
            self.assertIn("FULL_PAGE_VECTOR_DOCTEMP_FLOOR", gate_map)
            self.assertTrue(gate_map["FULL_PAGE_VECTOR_DOCTEMP_FLOOR"]["passed"])
            self.assertEqual(built["html"].read_text(encoding="utf-8").count('<svg class="tactical-overlay"'), EXPECTED_OVERLAYS)
            self.assertEqual(len(audit["raster_sizes"]), len(QA_RASTER_PAGES))
            self.assertGreater(min(audit["raster_sizes"].values()), 40000)
        self.assertEqual(sha_before, _sha256(DEFAULT_DB_PATH))

    def test_published_pdf_and_legacy_files_preserved(self) -> None:
        local_pdf = CATALOG_OUT_DIR / "NTC_81st_MBCT_Threat_Template_Catalog_11x17_DB_COMPILED.pdf"
        self.assertTrue(local_pdf.exists(), msg="Run scripts/run_phase6_qualification.py first or verify build artifact")
        self.assertTrue(PUBLISHED_PDF_PATH.exists())
        self.assertEqual(_sha256(local_pdf), _sha256(PUBLISHED_PDF_PATH))
        for fname in LEGACY_PDFS:
            lp = LEGACY_DIR / fname
            self.assertTrue(lp.exists(), msg=f"Legacy file missing: {lp}")
            self.assertGreater(lp.stat().st_size, 1_000_000)


if __name__ == "__main__":
    unittest.main()
