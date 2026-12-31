"""Compiler assembling self-contained zero-CDN offline HTML Workbench from DB + Exports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer7_workbench.data_packer import pack_workbench_data

ROOT = Path(__file__).resolve().parents[2]
ASSETS_DIR = Path(__file__).resolve().with_name("assets")
DEFAULT_WORKBENCH_DIR = ROOT / "out" / "workbench"


def build_workbench(out_dir: str | Path = DEFAULT_WORKBENCH_DIR) -> dict[str, Any]:
    """Pack foundation DB + Phase 1-4 outputs and compile standalone HTML workbench."""
    base = Path(out_dir)
    base.mkdir(parents=True, exist_ok=True)

    terrain = FortIrwinTerrainAdapter("CAMPAIGN_CORE", cell_size_m=100.0)
    with IPBFoundationDB() as db:
        data = pack_workbench_data(db, terrain, base)

    css_text = (ASSETS_DIR / "workbench.css").read_text()
    js_text = (ASSETS_DIR / "workbench.js").read_text()
    html_tpl = (ASSETS_DIR / "index.html").read_text()

    # Prevent </script> injection inside embedded SVG/JSON payloads
    data_json = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")

    compiled_html = (
        html_tpl.replace("/*__WORKBENCH_CSS__*/", css_text)
        .replace("/*__WORKBENCH_DATA__*/", data_json)
        .replace("/*__WORKBENCH_JS__*/", js_text)
    )

    html_path = base / "ntc_81mbct_ipb_workbench.html"
    html_path.write_text(compiled_html, encoding="utf-8")

    return {
        "html": html_path,
        "json": base / "workbench_data.json",
        "hillshade_png": base / "fort_irwin_hillshade_core.png",
        "size_bytes": html_path.stat().st_size,
        "data": data,
    }


if __name__ == "__main__":
    res = build_workbench()
    print(f"Built offline workbench: {res['html']} ({res['size_bytes'] / 1024.0:.1f} KB)")
