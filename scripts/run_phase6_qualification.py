#!/usr/bin/env python3
"""Phase 6 Qualification: Compile 52-Page (26 Duplex Sheet) 11x17 Catalog PDF from Verified DB & Audit Visually/Logically."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import time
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


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    t0 = time.perf_counter()
    sha_before = _sha256(DEFAULT_DB_PATH)

    built = build_compiled_catalog(CATALOG_OUT_DIR, publish_pdf_path=PUBLISHED_PDF_PATH)
    audit = audit_compiled_catalog(
        html_path=built["html"],
        pdf_path=built["pdf"],
        published_pdf_path=built["published_pdf"],
        qa_png_dir=CATALOG_OUT_DIR / "qa_pages",
        expected_db_sha256=sha_before,
    )

    pilot_dir = Path("out/qa_artifacts/ipb_pilot")
    pilot_dir.mkdir(parents=True, exist_ok=True)
    for fname, src_p in audit["raster_files"].items():
        shutil.copy2(src_p, pilot_dir / fname)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    report = {
        "all_hard_gates_passed": audit["all_hard_gates_passed"],
        "compiled_pdf": str(built["pdf"]),
        "published_pdf": str(built["published_pdf"]),
        "pdf_size_mb": round(audit["pdf_size_bytes"] / (1024.0 * 1024.0), 2),
        "pdf_sha256": audit["pdf_sha256"],
        "foundation_db_sha256": audit["foundation_db_sha256"],
        "qa_gates": audit["qa_gates"],
        "raster_sizes": audit["raster_sizes"],
        "total_ms": elapsed_ms,
    }
    (CATALOG_OUT_DIR / "phase6_qualification_report.json").write_text(json.dumps(report, indent=2))

    for g in audit["qa_gates"]:
        print(f"[{'PASS' if g['passed'] else 'FAIL'}] {g['gate_id']:36s} | {g['metric']}")
    print(
        f"Catalog PDF: {built['published_pdf']} ({report['pdf_size_mb']:.2f} MB) | "
        f"Total {elapsed_ms:.0f} ms | Foundation SHA unchanged: {sha_before[:16]}..."
    )
    return 0 if audit["all_hard_gates_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
