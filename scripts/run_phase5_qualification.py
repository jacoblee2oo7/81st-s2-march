#!/usr/bin/env python3
"""Phase 5 Qualification: Offline HTML/JS/SVG Bundle, Live Server API, MGRS Parity & Headless Chrome Optical QA."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import DEFAULT_DB_PATH
from ipb_compiler.layer4b_eventtemp.eventtemp_solver import utm11n_to_mgrs
from ipb_compiler.layer7_workbench.build_workbench import DEFAULT_WORKBENCH_DIR, build_workbench
from scripts.run_workbench_server import create_workbench_server

NODE_BIN = "/opt/homebrew/bin/node"
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _http_json(url: str, method: str = "GET", payload: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=15) as resp:
        return int(resp.status), json.loads(resp.read().decode("utf-8"))


def main() -> int:
    t0 = time.perf_counter()
    sha_before = _sha256(DEFAULT_DB_PATH)

    out_dir = DEFAULT_WORKBENCH_DIR
    pilot_dir = Path("out/qa_artifacts/ipb_pilot")
    pilot_dir.mkdir(parents=True, exist_ok=True)

    built = build_workbench(out_dir)
    html_path: Path = built["html"]
    html_text = html_path.read_text(encoding="utf-8")
    data = built["data"]
    size_mb = round(built["size_bytes"] / (1024.0 * 1024.0), 2)

    gates: list[dict[str, Any]] = []

    # 1. BUNDLE_SELF_CONTAINED
    ext_cdn = re.findall(r"""<(?:script|link|img)[^>]*(?:src|href)=["']https?://""", html_text, flags=re.IGNORECASE)
    par_none = "preserveAspectRatio=\"none\"" in html_text or "preserveAspectRatio='none'" in html_text
    ok_bundle = len(ext_cdn) == 0 and (not par_none) and built["size_bytes"] < 6 * 1024 * 1024
    gates.append({
        "gate_id": "BUNDLE_SELF_CONTAINED",
        "passed": ok_bundle,
        "metric": f"{size_mb:.2f} MB | cdn={len(ext_cdn)} | par_none={par_none}",
    })

    # 2. JS_SYNTAX_CLEAN
    js_path = ROOT / "ipb_compiler" / "layer7_workbench" / "assets" / "workbench.js"
    chk = subprocess.run([NODE_BIN, "--check", str(js_path)], capture_output=True, text=True)
    ok_js = chk.returncode == 0
    gates.append({
        "gate_id": "JS_SYNTAX_CLEAN",
        "passed": ok_js,
        "metric": f"node --check rc={chk.returncode}",
    })

    # 3. DATA_PARITY_WITH_DB
    ok_parity = (
        len(data.get("quadrant_nais", [])) == 60
        and len(data.get("asym_corridors", [])) == 5
        and len(data.get("campaign", {}).get("phase_results", [])) == 4
        and len(data.get("event_temps", {})) >= 3
        and len(data.get("orbat_svgs", {})) == 6
        and len(data.get("threattemp_svgs", {})) == 4
        and len(data.get("vehicles", [])) == 40
    )
    gates.append({
        "gate_id": "DATA_PARITY_WITH_DB",
        "passed": ok_parity,
        "metric": f"nais={len(data.get('quadrant_nais', []))}, phases={len(data.get('campaign', {}).get('phase_results', []))}, veh={len(data.get('vehicles', []))}, orbat={len(data.get('orbat_svgs', {}))}",
    })

    # 4. COORD_MGRS_PARITY_JS_VS_PY
    coords = [(543800.0, 3895600.0), (543200.0, 3907500.0), (546000.0, 3919800.0)]
    node_script = (
        f"require({json.dumps(str(js_path))}); "
        f"const pts = {json.dumps(coords)}; "
        "const out = pts.map(([x,y]) => [IPB_UTILS.utm11nToMgrs(x,y,8), IPB_UTILS.utm11nToMgrs(x,y,6)]); "
        "console.log(JSON.stringify(out));"
    )
    n_res = subprocess.run([NODE_BIN, "-e", node_script], check=True, capture_output=True, text=True)
    js_mgrs = json.loads(n_res.stdout)
    py_mgrs = [[utm11n_to_mgrs(x, y, 8), utm11n_to_mgrs(x, y, 6)] for x, y in coords]
    ok_mgrs = js_mgrs == py_mgrs
    gates.append({
        "gate_id": "COORD_MGRS_PARITY_JS_VS_PY",
        "passed": ok_mgrs,
        "metric": f"pairs={len(coords)} | match={ok_mgrs}",
    })

    # 5. LIVE_SERVER_API_ROUNDTRIP
    with tempfile.TemporaryDirectory() as tmp:
        tmp_db = Path(tmp) / "live_state.sqlite"
        srv = create_workbench_server("127.0.0.1", 0, tmp_db, "LIVE_P5_QUAL", html_path=html_path)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base_url = f"http://127.0.0.1:{srv.server_port}"
            st_h, h_json = _http_json(f"{base_url}/api/health")
            st_s, s_json = _http_json(f"{base_url}/api/state")
            st_p, p_json = _http_json(
                f"{base_url}/api/pin-sighting",
                method="POST",
                payload={"hour_h": 10.0, "unit_id": "BN_211_APC", "x": 543800.0, "y": 3895600.0},
            )
            st_b, b_json = _http_json(
                f"{base_url}/api/log-bda",
                method="POST",
                payload={"hour_h": 12.0, "unit_id": "BN_211_APC", "attrition_pct": 90.0},
            )
            st_a, a_json = _http_json(
                f"{base_url}/api/advance",
                method="POST",
                payload={"hour_h": 24.0},
            )
            ok_live = (
                st_h == 200 and h_json.get("mode") == "live"
                and st_s == 200 and "phase_result" in s_json
                and st_p == 200 and p_json["diff"]["pinned_unit_shift_m"] is not None
                and st_b == 200 and "BN_211_APC" in b_json["diff"]["df_fans_removed"]
                and st_a == 200 and a_json["phase_result"]["phase_idx"] == 1
            )
        finally:
            srv.shutdown()
            srv.server_close()

    gates.append({
        "gate_id": "LIVE_SERVER_API_ROUNDTRIP",
        "passed": ok_live,
        "metric": f"health/state/pin/bda/advance=200 | phase->1",
    })

    # 6. OPTICAL_SCREENSHOT_RENDER_VALID (5 Chrome headless views)
    shots = [
        ("workbench_map_P1_light.png", "view=map&phase=1&theme=light"),
        ("workbench_map_P3_dark.png", "view=map&phase=3&theme=dark"),
        ("workbench_eventtemp_E2.png", "view=eventtemp&ecoa=E2&theme=light"),
        ("workbench_wargame_rcp.png", "view=wargame&wg=W5_81MBCT_VS_12MTZD_GRANITE&theme=light"),
        ("workbench_orbat_blue.png", "view=orbat&orbat=BDE_81_MBCT&theme=light"),
    ]
    shot_sizes: dict[str, int] = {}
    for fname, qs in shots:
        shot_out = out_dir / fname
        cmd = [
            CHROME_BIN,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--window-size=1600,1000",
            "--virtual-time-budget=2000",
            f"--screenshot={shot_out}",
            f"file://{html_path}?{qs}",
        ]
        cp = subprocess.run(cmd, capture_output=True, text=True)
        sz = shot_out.stat().st_size if shot_out.exists() else 0
        shot_sizes[fname] = sz
        if cp.returncode == 0 and sz > 40000:
            shutil.copy2(shot_out, pilot_dir / fname)

    ok_shots = len(shot_sizes) == 5 and all(sz > 40000 for sz in shot_sizes.values())
    gates.append({
        "gate_id": "OPTICAL_SCREENSHOT_RENDER_VALID",
        "passed": ok_shots,
        "metric": f"shots={len(shot_sizes)}, min_kb={min(shot_sizes.values()) // 1024}",
    })

    sha_after = _sha256(DEFAULT_DB_PATH)
    if sha_before != sha_after:
        raise RuntimeError(f"Foundation DB mutated: {sha_before} -> {sha_after}")

    all_pass = all(g["passed"] for g in gates)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    report = {
        "all_hard_gates_passed": all_pass,
        "bundle_path": str(html_path),
        "bundle_size_bytes": built["size_bytes"],
        "foundation_db_sha256": sha_after,
        "screenshots": shot_sizes,
        "qa_gates": gates,
        "total_ms": elapsed_ms,
    }
    (out_dir / "phase5_qualification_report.json").write_text(json.dumps(report, indent=2))

    for g in gates:
        print(f"[{'PASS' if g['passed'] else 'FAIL'}] {g['gate_id']:32s} | {g['metric']}")
    print(f"Workbench Bundle: {html_path} ({size_mb:.2f} MB) | Total {elapsed_ms:.0f} ms | Foundation SHA unchanged: {sha_after[:16]}...")
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
