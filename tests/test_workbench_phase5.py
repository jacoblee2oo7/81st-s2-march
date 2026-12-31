"""Unit & Integration Tests for Phase 5 Offline HTML/JS/SVG Workbench & Live API Server."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ipb_compiler.foundation_db.repository import DEFAULT_DB_PATH
from ipb_compiler.layer4b_eventtemp.eventtemp_solver import utm11n_to_mgrs
from ipb_compiler.layer7_workbench import build_workbench
from scripts.run_workbench_server import create_workbench_server

NODE_BIN = "/opt/homebrew/bin/node"
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _http_json(url: str, method: str = "GET", payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=15) as resp:
        return int(resp.status), json.loads(resp.read().decode("utf-8"))


class TestWorkbenchPhase5(unittest.TestCase):
    def test_bundle_zero_cdn_and_strict_aspect_ratio(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = build_workbench(Path(tmp) / "wb")
            html = res["html"].read_text(encoding="utf-8")
            self.assertLess(res["size_bytes"], 6 * 1024 * 1024)
            ext_cdn = re.findall(r"""<(?:script|link|img)[^>]*(?:src|href)=["']https?://""", html, flags=re.IGNORECASE)
            self.assertEqual(ext_cdn, [])
            self.assertNotIn('preserveAspectRatio="none"', html)
            self.assertNotIn("preserveAspectRatio='none'", html)
            self.assertIn('preserveAspectRatio="xMidYMid meet"', html)
            data = res["data"]
            self.assertEqual(len(data["quadrant_nais"]), 60)
            self.assertEqual(len(data["orbat_svgs"]), 6)
            self.assertEqual(len(data["threattemp_svgs"]), 4)
            self.assertEqual(len(data["vehicles"]), 40)

    def test_js_syntax_mgrs_parity_and_rcp_delta(self) -> None:
        js_path = ROOT / "ipb_compiler" / "layer7_workbench" / "assets" / "workbench.js"
        chk = subprocess.run([NODE_BIN, "--check", str(js_path)], capture_output=True, text=True)
        self.assertEqual(chk.returncode, 0, msg=chk.stderr)

        coords = [(543800.0, 3895600.0), (543200.0, 3907500.0), (546000.0, 3919800.0)]
        py_vals = [[utm11n_to_mgrs(x, y, 8), utm11n_to_mgrs(x, y, 6)] for x, y in coords]
        node_cmd = (
            f"require({json.dumps(str(js_path))}); "
            f"const c = {json.dumps(coords)}; "
            "const m = c.map(([x,y]) => [IPB_UTILS.utm11nToMgrs(x,y,8), IPB_UTILS.utm11nToMgrs(x,y,6)]); "
            "const simPhase = {red_slant_pct: 100, blue_slant_pct: 100, "
            "wargame: {rcp: {blue_total_wcp: 1054, red_total_wcp: 1252}}, "
            "sittemp: {units: [{unit_id:'U1', bda_pct:100, df_fan_xy:[[0,0],[1,0],[1,1],[0,0]]}, {unit_id:'U2', bda_pct:100, df_fan_xy:[[0,0],[1,0],[1,1],[0,0]]}]}}; "
            "const d = IPB_UTILS.computeLiveRcpDelta(simPhase, {U1: 0}); "
            "console.log(JSON.stringify({m, d}));"
        )
        out = subprocess.run([NODE_BIN, "-e", node_cmd], check=True, capture_output=True, text=True)
        parsed = json.loads(out.stdout)
        self.assertEqual(parsed["m"], py_vals)
        self.assertEqual(parsed["d"]["redSlantPct"], 50.0)
        self.assertEqual(parsed["d"]["activeDfFans"], 1)
        self.assertGreater(parsed["d"]["rcpRatio"], 1.5)

    def test_live_http_server_roundtrip_and_db_immutability(self) -> None:
        sha_before = _sha256(DEFAULT_DB_PATH)
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            built = build_workbench(tdir / "wb")
            srv = create_workbench_server("127.0.0.1", 0, tdir / "state.sqlite", "UNIT_WB", html_path=built["html"])
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                base = f"http://127.0.0.1:{srv.server_port}"
                st_h, h_j = _http_json(f"{base}/api/health")
                self.assertEqual(st_h, 200)
                self.assertEqual(h_j["mode"], "live")
                self.assertTrue(h_j["foundation_db_ok"])

                st_s, s_j = _http_json(f"{base}/api/state")
                self.assertEqual(st_s, 200)
                self.assertEqual(s_j["phase_result"]["phase_idx"], 0)

                st_p, p_j = _http_json(
                    f"{base}/api/pin-sighting",
                    method="POST",
                    payload={"hour_h": 11.0, "unit_id": "BN_211_APC", "x": 543800.0, "y": 3895600.0},
                )
                self.assertEqual(st_p, 200)
                self.assertIsNotNone(p_j["diff"]["pinned_unit_shift_m"])

                st_b, b_j = _http_json(
                    f"{base}/api/log-bda",
                    method="POST",
                    payload={"hour_h": 14.0, "unit_id": "BN_211_APC", "attrition_pct": 92.0},
                )
                self.assertEqual(st_b, 200)
                self.assertIn("BN_211_APC", b_j["diff"]["df_fans_removed"])

                st_a, a_j = _http_json(f"{base}/api/advance", method="POST", payload={"hour_h": 24.0})
                self.assertEqual(st_a, 200)
                self.assertEqual(a_j["phase_result"]["phase_idx"], 1)
                self.assertEqual(a_j["phase_result"]["adaptation_phase"], "ADAPTED_MBCT")
            finally:
                srv.shutdown()
                srv.server_close()

        self.assertEqual(sha_before, _sha256(DEFAULT_DB_PATH))

    def test_chrome_headless_renders_workbench_nonblank(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            built = build_workbench(tdir / "wb")
            shot = tdir / "smoke.png"
            cp = subprocess.run(
                [
                    CHROME_BIN,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--window-size=1440,900",
                    "--virtual-time-budget=2000",
                    f"--screenshot={shot}",
                    f"file://{built['html']}?view=map&phase=1&theme=light",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(cp.returncode, 0, msg=cp.stderr)
            self.assertTrue(shot.exists())
            self.assertGreater(shot.stat().st_size, 40000)

    def test_v26_live_rollover_hud_all_phases_and_unit_classes(self) -> None:
        """Verify Sprint v26 rollover Task/Purpose/Disposition HUD across all 5 phases & 7 unit classes."""
        slider_html = ROOT / "out" / "wargame_reports" / "OPFOR_Northern_Approach_March_Slider.html"
        self.assertTrue(slider_html.exists(), f"Compiled workbench missing: {slider_html}")
        sha_before = _sha256(DEFAULT_DB_PATH)

        node_script = r"""
const fs = require("fs");
const path = require("path");
const http = require("http");
const { spawn } = require("child_process");

const HTML_PATH = process.argv[2];
const CHROME_BIN = process.argv[3];
const TMP_DIR = process.argv[4];
const CDP_PORT = 9370 + Math.floor(Math.random() * 120);
const USER_DATA_DIR = path.join(TMP_DIR, "chrome_rollover_test");
fs.mkdirSync(USER_DATA_DIR, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function startServer() {
  return new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
      fs.createReadStream(HTML_PATH).pipe(res);
    });
    srv.listen(0, "127.0.0.1", () => resolve({ srv, port: srv.address().port }));
  });
}

(async () => {
  const { srv, port } = await startServer();
  const TARGET_URL = `http://127.0.0.1:${port}/OPFOR_Northern_Approach_March_Slider.html`;
  const chrome = spawn(CHROME_BIN, [
    "--headless", "--disable-gpu", "--no-sandbox",
    `--remote-debugging-port=${CDP_PORT}`, "--remote-allow-origins=*",
    `--user-data-dir=${USER_DATA_DIR}`, "--window-size=1280,800", "about:blank"
  ], { stdio: ["ignore", "pipe", "pipe"] });
  chrome.stdout.on("data", () => {});
  chrome.stderr.on("data", () => {});

  let ws;
  const consoleErrors = [];
  const pageErrors = [];
  try {
    let page = null;
    for (let i = 0; i < 60; i++) {
      try {
        const r = await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`);
        if (r.ok) {
          const list = await r.json();
          page = list.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
          if (page) break;
        }
      } catch (_) {}
      await sleep(200);
    }
    if (!page) throw new Error("Chrome CDP timeout");

    ws = new WebSocket(page.webSocketDebuggerUrl);
    let cid = 0;
    const pend = new Map();
    await new Promise((resolve, reject) => {
      ws.addEventListener("open", resolve);
      ws.addEventListener("error", reject);
      ws.addEventListener("message", (ev) => {
        const m = JSON.parse(ev.data);
        if (m.id && pend.has(m.id)) {
          const p = pend.get(m.id);
          pend.delete(m.id);
          if (m.error) p.reject(new Error(JSON.stringify(m.error)));
          else p.resolve(m.result);
        } else if (m.method === "Runtime.exceptionThrown") {
          pageErrors.push(m.params?.exceptionDetails?.exception?.description || m.params?.exceptionDetails?.text || "err");
        } else if (m.method === "Runtime.consoleAPICalled" && m.params?.type === "error") {
          consoleErrors.push((m.params.args || []).map((a) => a.value ?? a.description ?? "").join(" "));
        }
      });
    });

    const send = (method, params = {}) => new Promise((resolve, reject) => {
      const id = ++cid;
      pend.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });
    const evalJson = async (expr) => {
      const r = await send("Runtime.evaluate", {
        expression: `(async () => { const __v = await (${expr}); return JSON.stringify(__v); })()`,
        awaitPromise: true, returnByValue: true,
      });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
      return r.result?.value ? JSON.parse(r.result.value) : null;
    };

    await send("Page.enable");
    await send("Runtime.enable");
    await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
    await send("Page.navigate", { url: TARGET_URL });

    for (let i = 0; i < 80; i++) {
      const ok = await evalJson(`Boolean(window.inspectRolloverAtWorld && window.getLatestFrameVehicles && window.getLatestFrameStagedVehicles && window.getLatestFrameDismounts && window.getLatestFramePeeledOps)`);
      if (ok) break;
      await sleep(250);
    }
    await sleep(350);

    const results = await evalJson(`(() => {
      function checkHud() {
        const hud = document.getElementById("unitRolloverHud");
        const wrap = document.querySelector(".map-wrap");
        if (!hud || !wrap) return { visible: false, clipped: true };
        const cs = getComputedStyle(hud);
        const hr = hud.getBoundingClientRect();
        const wr = wrap.getBoundingClientRect();
        const visible = cs.display !== "none" && cs.visibility !== "hidden" && parseFloat(cs.opacity || "1") > 0.1 && hr.width > 100 && hr.height > 50;
        const clipped = (hr.left < wr.left - 2 || hr.right > wr.right + 2 || hr.top < wr.top - 2 || hr.bottom > wr.bottom + 2);
        return { visible, clipped, w: Math.round(hr.width), h: Math.round(hr.height) };
      }

      function probeWorld(label, tMin, zoom, wx, wy, opts) {
        window.setMarchMinute(tMin);
        window.setZoom(zoom, wx, wy);
        const r = window.inspectRolloverAtWorld(wx, wy, opts || {});
        const hud = checkHud();
        return {
          label, tMin, zoom,
          ok: Boolean(r && r.disposition && r.immediateTask && r.missionTask && r.purpose && r.mgrs && r.header && r.phasePill && hud.visible && !hud.clipped),
          hud,
          kind: r ? r.kind : null,
          unitId: r ? r.unitId : null,
          header: r ? r.header : null,
          phaseCode: r ? r.phaseCode : null,
          phasePill: r ? r.phasePill : null,
          mgrs: r ? r.mgrs : null,
          hasDisp: Boolean(r && r.disposition && r.disposition.trim().length > 5),
          hasImm: Boolean(r && r.immediateTask && r.immediateTask.trim().length > 5),
          hasMis: Boolean(r && r.missionTask && r.missionTask.trim().length > 5),
          hasPurp: Boolean(r && r.purpose && r.purpose.trim().length > 5),
          hasDest: Boolean(r && r.destination),
        };
      }

      window.setOriginMode("OPORD");
      window.setEcoa("ECOA1");
      window.setBtgVariant("MECH_APC_21");
      const out = {};

      // Phase 1: Pre-LD Staging (t=-60, stagedVehicles in TAA North)
      window.setMarchMinute(-60);
      const staged = window.getLatestFrameStagedVehicles() || [];
      const stgVeh = staged.find(v => v && v.unitId === "S11") || staged[0];
      out.phase1_preld_staging = stgVeh ? probeWorld("Pre-LD Staging", -60, 14, stgVeh.x, stgVeh.y) : { ok: false, err: "no staged veh" };

      // Phase 2: Approach March (t=45, S05 Maneuver Vehicle + Moving Platoon)
      window.setMarchMinute(45);
      const v45 = window.getLatestFrameVehicles() || [];
      const marchVeh = v45.find(v => v && v.unitId === "S05") || v45[0];
      out.phase2_approach_march_veh = marchVeh ? probeWorld("Approach March Vehicle", 45, 16, marchVeh.x, marchVeh.y, { preferKind: "vehicle" }) : { ok: false };
      out.phase2_moving_platoon = marchVeh ? probeWorld("Moving Platoon", 45, 6, marchVeh.x, marchVeh.y, { preferKind: "platoon" }) : { ok: false };

      // Phase 3: Defile Squeeze (t=144, vehicle inside Barium Pass throat)
      window.setMarchMinute(144);
      const v144 = window.getLatestFrameVehicles() || [];
      const defVeh = v144.filter(v => v && Math.hypot(v.x - 554451, v.y - 3919539) < 700)
        .sort((a, b) => Math.hypot(a.x - 554451, a.y - 3919539) - Math.hypot(b.x - 554451, b.y - 3919539))[0];
      out.phase3_defile_squeeze = defVeh ? probeWorld("Defile Squeeze", 144, 22, defVeh.x, defVeh.y, { preferKind: "vehicle" }) : { ok: false };

      // Phase 4: Pre-Battle Bounding (t=208, bounding maneuver vehicle)
      window.setMarchMinute(208);
      const v208 = window.getLatestFrameVehicles() || [];
      const bndVeh = v208.find(v => v && /^S(?:11|12|21|22)$/.test(v.unitId) && Number(v.uBp || 0) < 0.85) || v208[0];
      out.phase4_prebattle_bounding = bndVeh ? probeWorld("Pre-Battle Bounding", 208, 12, bndVeh.x, bndVeh.y, { preferKind: "vehicle" }) : { ok: false };

      // Phase 5: Endgame BP / PAA / Strike / Dismount / Recon OP / AD-EW / 24th Tank 2E (t=360)
      window.setMarchMinute(360);
      const v360 = window.getLatestFrameVehicles() || [];
      const disms = window.getLatestFrameDismounts() || [];
      const ops = window.getLatestFramePeeledOps() || [];

      const bpVeh = v360.find(v => v && v.unitId === "S05");
      const dismSq = disms[0];
      const reconOp = ops[0] || v360.find(v => v && /^S0[1234]$/.test(v.unitId));
      const faVeh = v360.find(v => v && /^S1[5678]$/.test(v.unitId));
      const adEwVeh = v360.find(v => v && /^S(?:19|20)$/.test(v.unitId));
      const tk2eVeh = v360.find(v => v && /^S3[0123]$/.test(v.unitId));

      out.phase5_maneuver_bp_veh = bpVeh ? probeWorld("Endgame Maneuver BP", 360, 16, bpVeh.x, bpVeh.y, { preferKind: "vehicle" }) : { ok: false };
      out.class_dismount_squad = dismSq ? probeWorld("Dismount Squad", 360, 18, dismSq.x, dismSq.y, { preferKind: "dismount" }) : { ok: false };
      out.class_recon_op = reconOp ? probeWorld("Recon OP", 360, 18, reconOp.x, reconOp.y, { preferKind: "op" }) : { ok: false };
      out.class_artillery_paa = faVeh ? probeWorld("Artillery PAA", 360, 16, faVeh.x, faVeh.y, { preferKind: "paa" }) : { ok: false };
      out.class_ad_ew_section = adEwVeh ? probeWorld("AD/EW Section", 360, 16, adEwVeh.x, adEwVeh.y) : { ok: false };
      out.class_24th_tank_2e = tk2eVeh ? probeWorld("24th Tank 2E", 360, 14, tk2eVeh.x, tk2eVeh.y) : { ok: false };

      return out;
    })()`);

    // Also verify real CDP mouseMoved triggers #unitRolloverHud cleanly
    const mousePt = await evalJson(`(() => {
      window.setMarchMinute(360);
      const bpVeh = (window.getLatestFrameVehicles() || []).find(v => v && v.unitId === "S05");
      window.setZoom(16, bpVeh.x, bpVeh.y);
      const sp = window.worldToScreen(bpVeh.x, bpVeh.y);
      const rect = document.getElementById("mapCanvas").getBoundingClientRect();
      return { vx: Math.round(rect.left + sp[0]), vy: Math.round(rect.top + sp[1]) };
    })()`);
    await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: mousePt.vx, y: mousePt.vy, buttons: 0 });
    await sleep(150);
    const mouseRes = await evalJson(`(() => {
      const hr = window.getHoveredRollover ? window.getHoveredRollover() : null;
      const hud = document.getElementById("unitRolloverHud");
      const cs = hud ? getComputedStyle(hud) : null;
      const r = hud ? hud.getBoundingClientRect() : null;
      return {
        visible: Boolean(hud && cs && cs.display !== "none" && parseFloat(cs.opacity || "1") > 0.1 && r && r.width > 100),
        header: hr ? hr.header : null,
        hasPurpose: Boolean(hr && hr.purpose && hr.purpose.length > 5),
      };
    })()`);

    console.log(JSON.stringify({ results, mouseRes, consoleErrors, pageErrors }, null, 2));
  } finally {
    if (ws) try { ws.close(); } catch (_) {}
    chrome.kill("SIGKILL");
    srv.close();
  }
})();
"""
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            js_file = tdir / "rollover_test.js"
            js_file.write_text(node_script, encoding="utf-8")
            cp = subprocess.run(
                [NODE_BIN, str(js_file), str(slider_html), CHROME_BIN, str(tdir)],
                capture_output=True,
                text=True,
                timeout=90,
            )
            self.assertEqual(cp.returncode, 0, msg=f"CDP rollover test failed:\n{cp.stderr}\n{cp.stdout}")
            data = json.loads(cp.stdout)
            self.assertEqual(data["consoleErrors"], [], msg=f"Console errors: {data['consoleErrors']}")
            self.assertEqual(data["pageErrors"], [], msg=f"Page errors: {data['pageErrors']}")
            self.assertTrue(data["mouseRes"]["visible"], msg=f"mousemove HUD not visible: {data['mouseRes']}")
            self.assertTrue(data["mouseRes"]["hasPurpose"], msg=f"mousemove missing purpose: {data['mouseRes']}")

            for key, entry in data["results"].items():
                self.assertTrue(entry.get("ok"), msg=f"Rollover check failed for {key}: {entry}")
                self.assertTrue(entry.get("hasDisp"), msg=f"Empty disposition on {key}: {entry}")
                self.assertTrue(entry.get("hasImm"), msg=f"Empty immediateTask on {key}: {entry}")
                self.assertTrue(entry.get("hasMis"), msg=f"Empty missionTask on {key}: {entry}")
                self.assertTrue(entry.get("hasPurp"), msg=f"Empty purpose on {key}: {entry}")
                self.assertTrue(entry.get("mgrs"), msg=f"Missing MGRS on {key}: {entry}")

            # Verify phase-specific labels & destination intent vector on en-route phases
            self.assertIn("STAGING", (data["results"]["phase1_preld_staging"]["phasePill"] or "").upper())
            self.assertIn("DEFILE", (data["results"]["phase3_defile_squeeze"]["phasePill"] or "").upper())
            self.assertTrue(data["results"]["phase4_prebattle_bounding"]["hasDest"])
            self.assertEqual(data["results"]["class_dismount_squad"]["kind"], "dismount")

        self.assertEqual(sha_before, _sha256(DEFAULT_DB_PATH))

    def test_v28_minimalist_field_instrument_ui(self) -> None:
        """Verify Sprint v28 Minimalist Full-Bleed Field Instrument UI, Titanium/Vellum themes, Search, LiDAR SVG & Hover Suppression."""
        slider_html = ROOT / "out" / "wargame_reports" / "OPFOR_Northern_Approach_March_Slider.html"
        self.assertTrue(slider_html.exists(), f"Compiled workbench missing: {slider_html}")
        sha_before = _sha256(DEFAULT_DB_PATH)

        raw_html = slider_html.read_text(encoding="utf-8")
        ext_cdn = re.findall(r"""<(?:script|link|img)[^>]*(?:src|href)=["']https?://""", raw_html, flags=re.IGNORECASE)
        self.assertEqual(ext_cdn, [], f"External CDN detected: {ext_cdn}")
        self.assertNotIn('preserveAspectRatio="none"', raw_html)
        self.assertNotIn("preserveAspectRatio='none'", raw_html)
        style_match = re.search(r"<style>(.*?)</style>", raw_html, flags=re.DOTALL | re.IGNORECASE)
        self.assertIsNotNone(style_match)
        css_txt = (style_match.group(1) if style_match else "").lower()
        self.assertNotIn("#0b1220", css_txt, "Cold Tailwind blue-slate #0b1220 found in v28 CSS")
        self.assertNotIn("#1e293b", css_txt, "Cold Tailwind blue-slate #1e293b found in v28 CSS")

        node_script = r"""
const fs = require("fs");
const path = require("path");
const http = require("http");
const { spawn } = require("child_process");

const HTML_PATH = process.argv[2];
const CHROME_BIN = process.argv[3];
const TMP_DIR = process.argv[4];
const CDP_PORT = 9500 + Math.floor(Math.random() * 120);
const USER_DATA_DIR = path.join(TMP_DIR, "chrome_v28_ui_test");
fs.mkdirSync(USER_DATA_DIR, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function startServer() {
  return new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
      fs.createReadStream(HTML_PATH).pipe(res);
    });
    srv.listen(0, "127.0.0.1", () => resolve({ srv, port: srv.address().port }));
  });
}

(async () => {
  const { srv, port } = await startServer();
  const BASE_URL = `http://127.0.0.1:${port}/OPFOR_Northern_Approach_March_Slider.html`;
  const chrome = spawn(CHROME_BIN, [
    "--headless", "--disable-gpu", "--no-sandbox",
    `--remote-debugging-port=${CDP_PORT}`, "--remote-allow-origins=*",
    `--user-data-dir=${USER_DATA_DIR}`, "--window-size=1440,900", "about:blank"
  ], { stdio: ["ignore", "pipe", "pipe"] });
  chrome.stdout.on("data", () => {});
  chrome.stderr.on("data", () => {});

  let ws;
  const consoleErrors = [];
  const pageErrors = [];
  try {
    let page = null;
    for (let i = 0; i < 60; i++) {
      try {
        const r = await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`);
        if (r.ok) {
          const list = await r.json();
          page = list.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
          if (page) break;
        }
      } catch (_) {}
      await sleep(200);
    }
    if (!page) throw new Error("Chrome CDP timeout");

    ws = new WebSocket(page.webSocketDebuggerUrl);
    let cid = 0;
    const pend = new Map();
    await new Promise((resolve, reject) => {
      ws.addEventListener("open", resolve);
      ws.addEventListener("error", reject);
      ws.addEventListener("message", (ev) => {
        const m = JSON.parse(ev.data);
        if (m.id && pend.has(m.id)) {
          const p = pend.get(m.id);
          pend.delete(m.id);
          if (m.error) p.reject(new Error(JSON.stringify(m.error)));
          else p.resolve(m.result);
        } else if (m.method === "Runtime.exceptionThrown") {
          pageErrors.push(m.params?.exceptionDetails?.exception?.description || m.params?.exceptionDetails?.text || "err");
        } else if (m.method === "Runtime.consoleAPICalled" && m.params?.type === "error") {
          consoleErrors.push((m.params.args || []).map((a) => a.value ?? a.description ?? "").join(" "));
        }
      });
    });

    const send = (method, params = {}) => new Promise((resolve, reject) => {
      const id = ++cid;
      pend.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });
    const evalJson = async (expr) => {
      const r = await send("Runtime.evaluate", {
        expression: `(async () => { const __v = await (${expr}); return JSON.stringify(__v); })()`,
        awaitPromise: true, returnByValue: true,
      });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
      return r.result?.value ? JSON.parse(r.result.value) : null;
    };

    await send("Page.enable");
    await send("Runtime.enable");
    await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await send("Page.navigate", { url: BASE_URL });

    for (let i = 0; i < 80; i++) {
      const ok = await evalJson(`Boolean(window.setUiTheme && window.runQuickSearch && window.selectPassOrGate && window.resolveEffectiveDetailLevel)`);
      if (ok) break;
      await sleep(250);
    }
    await sleep(350);

    const check = await evalJson(`(() => {
      const vw = window.innerWidth, vh = window.innerHeight;
      const cnv = document.getElementById("mapCanvas").getBoundingClientRect();
      const openPops = document.querySelectorAll(".pop-sheet.open").length;
      const insp = document.getElementById("inspectorSheet");
      const marey = document.getElementById("mareyWrap");
      const reader = document.getElementById("readerBoard");

      const chromeIds = ["topLeftCapsule", "topRightCapsule", "transportPill", "microCursor"];
      let chromeArea = 0;
      chromeIds.forEach((id) => {
        const el = document.getElementById(id);
        if (el) {
          const r = el.getBoundingClientRect();
          chromeArea += Math.max(0, r.width) * Math.max(0, r.height);
        }
      });
      const unobstructedPct = 100.0 * (1.0 - chromeArea / (vw * vh));

      // Semantic zoom tiers in Auto mode
      const z1 = window.resolveEffectiveDetailLevel(1.0);
      const z3 = window.resolveEffectiveDetailLevel(3.5);
      const z8 = window.resolveEffectiveDetailLevel(8.0);

      // Theme toggle Titanium -> Vellum -> Titanium
      const initialTheme = window.getUiTheme();
      const shellAttr0 = document.getElementById("appShell").getAttribute("data-ui-theme");
      window.setUiTheme("vellum");
      const vellumTheme = window.getUiTheme();
      const shellAttrVellum = document.getElementById("appShell").getAttribute("data-ui-theme");
      const vellumMapActive = document.querySelector('[data-mapstyle="topo"]').classList.contains("active");
      window.setUiTheme("titanium");
      const backTitanium = window.getUiTheme();
      const darkMapActive = document.querySelector('[data-mapstyle="dark"]').classList.contains("active");

      // 2-Line Scenario Popover & progressive disclosure
      window.openPopover("popScenario");
      const popScenOpen = document.getElementById("popScenario").classList.contains("open");
      const card2Count = document.querySelectorAll("#popScenario .card-2line").length;
      const advClosedByDefault = !document.querySelector("#popScenario details.adv-details").open;
      document.querySelector('[data-corridor="ECOA2"]').click();
      document.querySelector('[data-variant="MECH_IFV_111"]').click();
      const summaryAfterClick = document.getElementById("tlScenarioSummary").textContent;
      window.closeAllPopovers();

      // Quick search: Pass, Unit, MGRS
      const qPass = window.runQuickSearch("Barium", false);
      const qUnit = window.runQuickSearch("211", false);
      const qMgrs = window.runQuickSearch("11S NV 4450 1350", true);

      // Pass LiDAR Cross-Section SVG in Contextual Inspector
      window.selectPassOrGate("Barium Pass", { zoomTarget: true, openInspector: true });
      const inspOpenPass = insp.classList.contains("open");
      const svgBarium = insp.querySelector("svg.pass-xsec-svg");
      const svgBariumOk = Boolean(svgBarium && svgBarium.getAttribute("preserveAspectRatio") === "xMidYMid meet" && svgBarium.getBoundingClientRect().width > 180);
      window.selectPassOrGate("K4 Whale", { zoomTarget: true, openInspector: true });
      const whaleTxt = insp.textContent || "";
      const hasWhaleFin = whaleTxt.indexOf("Fin") >= 0;

      // Hover suppression when unit is locked in #inspectorSheet + 2-column Swiss Spec-Slip on non-locked unit
      window.setEcoa("ECOA1");
      window.setBtgVariant("MECH_APC_21");
      window.setMarchMinute(360);
      const vehs = window.getLatestFrameVehicles() || [];
      const s05 = vehs.find(v => v && v.unitId === "S05");
      const s11 = vehs.find(v => v && v.unitId === "S11" && Math.hypot(v.x - s05.x, v.y - s05.y) > 250) || vehs.find(v => v && v.unitId !== "S05");
      window.selectBattlePosition("S05", null);
      const inspOpenUnit = insp.classList.contains("open");
      window.setZoom(16, s05.x, s05.y);
      window.inspectRolloverAtWorld(s05.x, s05.y, { preferKind: "vehicle" });
      const hudEl = document.getElementById("unitRolloverHud");
      const suppressedOnLocked = (getComputedStyle(hudEl).display === "none");

      window.setZoom(16, s11.x, s11.y);
      window.inspectRolloverAtWorld(s11.x, s11.y, { preferKind: "vehicle" });
      const shownOnOther = (getComputedStyle(hudEl).display === "block");
      const specKeys = hudEl.querySelectorAll(".urh-grid .urh-k").length;
      const specVals = hudEl.querySelectorAll(".urh-grid .urh-v").length;

      window.clearInspectorSelection();
      const inspClosedAfterClear = !insp.classList.contains("open");
      window.setZoom(16, s05.x, s05.y);
      window.inspectRolloverAtWorld(s05.x, s05.y, { preferKind: "vehicle" });
      const shownAfterUnlock = (getComputedStyle(hudEl).display === "block");

      return {
        fullBleedCanvas: (Math.round(cnv.width) === 1440 && Math.round(cnv.height) === 900),
        openPops,
        inspHiddenOnLoad: !insp.classList.contains("open") ? false : true, // checked via initial snapshot below
        mareyCollapsedOnLoad: marey.classList.contains("collapsed"),
        readerCollapsedOnLoad: reader.classList.contains("collapsed"),
        unobstructedPct: Number(unobstructedPct.toFixed(2)),
        semanticTiers: [z1, z3, z8],
        initialTheme, shellAttr0, vellumTheme, shellAttrVellum, vellumMapActive, backTitanium, darkMapActive,
        popScenOpen, card2Count, advClosedByDefault, summaryAfterClick,
        qPassCount: qPass.length,
        qPassTop: qPass[0] ? qPass[0].title : "",
        qUnitCount: qUnit.length,
        qMgrsKind: qMgrs[0] ? qMgrs[0].kind : "",
        inspOpenPass, svgBariumOk, hasWhaleFin,
        inspOpenUnit, suppressedOnLocked, shownOnOther, specKeys, specVals, inspClosedAfterClear, shownAfterUnlock,
        pillOverlaps: (window.getWorkbenchTelemetry().pillOverlapCount || 0)
      };
    })()`);

    // Verify ?theme=vellum query param boots directly into Archival Vellum daylight mode with zero open sheets
    await send("Page.navigate", { url: BASE_URL + "?theme=vellum" });
    await sleep(600);
    const urlThemeCheck = await evalJson(`({
      uiTheme: window.getUiTheme(),
      shellAttr: document.getElementById("appShell").getAttribute("data-ui-theme"),
      inspOpenOnLoad: document.getElementById("inspectorSheet").classList.contains("open"),
      openPopsOnLoad: document.querySelectorAll(".pop-sheet.open").length
    })`);

    console.log(JSON.stringify({ check, urlThemeCheck, consoleErrors, pageErrors }, null, 2));
  } finally {
    if (ws) try { ws.close(); } catch (_) {}
    chrome.kill("SIGKILL");
    srv.close();
  }
})();
"""
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            js_file = tdir / "v28_ui_test.js"
            js_file.write_text(node_script, encoding="utf-8")
            cp = subprocess.run(
                [NODE_BIN, str(js_file), str(slider_html), CHROME_BIN, str(tdir)],
                capture_output=True,
                text=True,
                timeout=90,
            )
            self.assertEqual(cp.returncode, 0, msg=f"CDP v28 UI test failed:\n{cp.stderr}\n{cp.stdout}")
            out = json.loads(cp.stdout)
            self.assertEqual(out["consoleErrors"], [], msg=f"Console errors: {out['consoleErrors']}")
            self.assertEqual(out["pageErrors"], [], msg=f"Page errors: {out['pageErrors']}")

            chk = out["check"]
            self.assertTrue(chk["fullBleedCanvas"])
            self.assertEqual(chk["openPops"], 0)
            self.assertTrue(chk["mareyCollapsedOnLoad"])
            self.assertTrue(chk["readerCollapsedOnLoad"])
            self.assertGreaterEqual(chk["unobstructedPct"], 90.0)
            self.assertEqual(chk["semanticTiers"], ["battalions", "companies", "vehicles"])

            self.assertEqual(chk["initialTheme"], "titanium")
            self.assertEqual(chk["shellAttr0"], "titanium")
            self.assertEqual(chk["vellumTheme"], "vellum")
            self.assertEqual(chk["shellAttrVellum"], "vellum")
            self.assertTrue(chk["vellumMapActive"])
            self.assertEqual(chk["backTitanium"], "titanium")
            self.assertTrue(chk["darkMapActive"])

            self.assertTrue(chk["popScenOpen"])
            self.assertGreaterEqual(chk["card2Count"], 11)
            self.assertTrue(chk["advClosedByDefault"])
            self.assertIn("COA 2A", chk["summaryAfterClick"])
            self.assertIn("111th", chk["summaryAfterClick"])

            self.assertGreaterEqual(chk["qPassCount"], 1)
            self.assertIn("Barium", chk["qPassTop"])
            self.assertGreaterEqual(chk["qUnitCount"], 1)
            self.assertEqual(chk["qMgrsKind"], "mgrs")

            self.assertTrue(chk["inspOpenPass"])
            self.assertTrue(chk["svgBariumOk"])
            self.assertTrue(chk["hasWhaleFin"])

            self.assertTrue(chk["inspOpenUnit"])
            self.assertTrue(chk["suppressedOnLocked"])
            self.assertTrue(chk["shownOnOther"])
            self.assertEqual(chk["specKeys"], 4)
            self.assertEqual(chk["specVals"], 4)
            self.assertTrue(chk["inspClosedAfterClear"])
            self.assertTrue(chk["shownAfterUnlock"])
            self.assertEqual(chk["pillOverlaps"], 0)

            url_chk = out["urlThemeCheck"]
            self.assertEqual(url_chk["uiTheme"], "vellum")
            self.assertEqual(url_chk["shellAttr"], "vellum")
            self.assertFalse(url_chk["inspOpenOnLoad"])
            self.assertEqual(url_chk["openPopsOnLoad"], 0)

        self.assertEqual(sha_before, _sha256(DEFAULT_DB_PATH))

    def test_v29_mobile_touch_and_bottom_sheets(self) -> None:
        """Verify Sprint v29 Mobile Field Edition (~11 MB gzip), Portrait/Landscape zero-overlap HUD, Multi-Touch Pinch/Pan/Tap & Bottom-Sheet Swipe-Dismiss."""
        slider_html = ROOT / "out" / "wargame_reports" / "OPFOR_Northern_Approach_March_Slider.html"
        mobile_html = ROOT / "out" / "wargame_reports" / "OPFOR_Northern_Approach_March_Mobile.html"
        self.assertTrue(slider_html.exists(), f"Desktop workbench missing: {slider_html}")
        self.assertTrue(mobile_html.exists(), f"Mobile Field Edition missing: {mobile_html}")
        sha_before = _sha256(DEFAULT_DB_PATH)

        mob_bytes = mobile_html.stat().st_size
        self.assertLess(mob_bytes, 15 * 1024 * 1024, f"Mobile HTML expected <15 MB, got {mob_bytes}")
        self.assertGreater(mob_bytes, 5 * 1024 * 1024, f"Mobile HTML unexpectedly tiny: {mob_bytes}")

        raw_mob = mobile_html.read_text(encoding="utf-8")
        ext_cdn = re.findall(r"""<(?:script|link|img)[^>]*(?:src|href)=["']https?://""", raw_mob, flags=re.IGNORECASE)
        self.assertEqual(ext_cdn, [], f"External CDN detected in mobile HTML: {ext_cdn}")
        self.assertNotIn('preserveAspectRatio="none"', raw_mob)
        self.assertNotIn("preserveAspectRatio='none'", raw_mob)
        self.assertIn('DecompressionStream("gzip")', raw_mob)
        self.assertIn("viewport-fit=cover", raw_mob)
        self.assertIn("apple-mobile-web-app-capable", raw_mob)
        self.assertIn('<link rel="apple-touch-icon" sizes="180x180" href="data:image/png;base64,', raw_mob)
        self.assertNotIn('rel="apple-touch-icon" href="data:image/svg', raw_mob)

        # Verify installable iPhone Home-Screen PWA directory & 81st MBCT Arrowhead PNG icons
        pwa_dir = ROOT / "out" / "wargame_reports" / "pwa"
        pwa_zip = ROOT / "out" / "wargame_reports" / "OPFOR_Northern_Approach_March_iPhone_PWA_81MBCT.zip"
        self.assertTrue(pwa_dir.is_dir(), f"Missing PWA bundle directory: {pwa_dir}")
        self.assertTrue(pwa_zip.is_file(), f"Missing PWA zip archive: {pwa_zip}")
        for req_f in ["index.html", "manifest.webmanifest", "sw.js", "apple-touch-icon.png", "icon-192.png", "icon-512.png", "icon-maskable-512.png", "favicon-32.png"]:
            self.assertTrue((pwa_dir / req_f).is_file(), f"Missing PWA asset: {req_f}")
        from PIL import Image
        with Image.open(pwa_dir / "apple-touch-icon.png") as ic180:
            self.assertEqual(ic180.size, (180, 180))
            self.assertEqual(ic180.mode, "RGB")
            # Corner pixel must be pure #FFFFFF opaque backing per graphic-design-principles.md Rule #3
            self.assertEqual(ic180.getpixel((0, 0)), (255, 255, 255))
        mf_data = json.loads((pwa_dir / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual(mf_data["short_name"], "81st S2")
        self.assertEqual(mf_data["display"], "standalone")
        self.assertEqual(len(mf_data["icons"]), 4)
        pwa_html = (pwa_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="./manifest.webmanifest"', pwa_html)
        self.assertIn('href="./apple-touch-icon.png"', pwa_html)
        self.assertIn('serviceWorker.register("./sw.js"', pwa_html)

        node_script = r"""
const fs = require("fs");
const path = require("path");
const http = require("http");
const { spawn } = require("child_process");

const HTML_PATH = process.argv[2];
const CHROME_BIN = process.argv[3];
const TMP_DIR = process.argv[4];
const CDP_PORT = 9700 + Math.floor(Math.random() * 120);
const USER_DATA_DIR = path.join(TMP_DIR, "chrome_v29_mobile_test");
fs.mkdirSync(USER_DATA_DIR, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function startServer() {
  return new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
      fs.createReadStream(HTML_PATH).pipe(res);
    });
    srv.listen(0, "127.0.0.1", () => resolve({ srv, port: srv.address().port }));
  });
}

(async () => {
  const { srv, port } = await startServer();
  const BASE_URL = `http://127.0.0.1:${port}/OPFOR_Northern_Approach_March_Mobile.html`;
  const chrome = spawn(CHROME_BIN, [
    "--headless=new", "--disable-gpu", "--no-sandbox",
    `--remote-debugging-port=${CDP_PORT}`, "--remote-allow-origins=*",
    `--user-data-dir=${USER_DATA_DIR}`, "--window-size=390,844", "about:blank"
  ], { stdio: ["ignore", "pipe", "pipe"] });
  chrome.stdout.on("data", () => {});
  chrome.stderr.on("data", () => {});

  let ws;
  const consoleErrors = [];
  const pageErrors = [];
  try {
    let page = null;
    for (let i = 0; i < 60; i++) {
      try {
        const r = await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`);
        if (r.ok) {
          const list = await r.json();
          page = list.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
          if (page) break;
        }
      } catch (_) {}
      await sleep(150);
    }
    if (!page) throw new Error("Chrome CDP timeout");

    ws = new WebSocket(page.webSocketDebuggerUrl);
    let cid = 0;
    const pend = new Map();
    await new Promise((resolve, reject) => {
      ws.addEventListener("open", resolve);
      ws.addEventListener("error", reject);
      ws.addEventListener("message", (ev) => {
        const m = JSON.parse(ev.data);
        if (m.id && pend.has(m.id)) {
          const p = pend.get(m.id);
          pend.delete(m.id);
          if (m.error) p.reject(new Error(JSON.stringify(m.error)));
          else p.resolve(m.result);
        } else if (m.method === "Runtime.exceptionThrown") {
          pageErrors.push(m.params?.exceptionDetails?.exception?.description || m.params?.exceptionDetails?.text || "err");
        } else if (m.method === "Runtime.consoleAPICalled" && m.params?.type === "error") {
          consoleErrors.push((m.params.args || []).map((a) => a.value ?? a.description ?? "").join(" "));
        }
      });
    });

    const send = (method, params = {}) => new Promise((resolve, reject) => {
      const id = ++cid;
      pend.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });
    const evalJson = async (expr) => {
      const r = await send("Runtime.evaluate", {
        expression: `(async () => { const __v = await (${expr}); return JSON.stringify(__v); })()`,
        awaitPromise: true, returnByValue: true,
      });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
      return r.result?.value ? JSON.parse(r.result.value) : null;
    };

    await send("Page.enable");
    await send("Runtime.enable");
    await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
    await send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
    await send("Page.navigate", { url: BASE_URL });

    for (let i = 0; i < 80; i++) {
      const ok = await evalJson(`Boolean(window.__NORTH_MARCH_DATA__ && window.isMobileViewport && window.selectPassOrGate)`);
      if (ok) break;
      await sleep(150);
    }
    await sleep(300);

    // 1. Portrait 390x844 geometry & mobile clean field boot audit
    await evalJson(`window.openPopover("popScenario")`);
    await sleep(240); // Let 190ms mobileSheetUp slide-in animation settle
    const portraitBoot = await evalJson(`(() => {
      const ov = (a, b) => !(a.right <= b.left + 1 || a.left >= b.right - 1 || a.bottom <= b.top + 1 || a.top >= b.bottom - 1);
      const tl = document.getElementById("topLeftCapsule").getBoundingClientRect();
      const tr = document.getElementById("topRightCapsule").getBoundingClientRect();
      const tp = document.getElementById("transportPill").getBoundingClientRect();
      const mc = document.getElementById("microCursor").getBoundingClientRect();
      const cnv = document.getElementById("mapCanvas").getBoundingClientRect();
      const zoomTxt = parseFloat((document.getElementById("zoomPct").textContent || "1").replace(/[^0-9.]/g, ""));
      const cardRect = document.querySelector("#popScenario .card-2line").getBoundingClientRect();
      const popRect = document.getElementById("popScenario").getBoundingClientRect();
      window.openPopover("popSearch");
      const inpFs = getComputedStyle(document.getElementById("inpQuickSearch")).fontSize;
      window.closeAllPopovers();
      return {
        isMobEdition: Boolean(window.__MOBILE_FIELD_EDITION__),
        isMobViewport: window.isMobileViewport(),
        uiTheme: window.getUiTheme(),
        topoActive: document.querySelector('[data-mapstyle="topo"]').classList.contains("active"),
        uasOff: !document.getElementById("chk-uasOrbits").checked,
        canvasFullBleed: Math.round(cnv.width) === 390 && Math.round(cnv.height) === 844,
        touchAction: getComputedStyle(document.getElementById("mapCanvas")).touchAction,
        bootZoom: zoomTxt,
        capsuleOverlap: ov(tl, tr),
        transportMicroOverlap: ov(tp, mc),
        tlFitsWidth: tl.right <= 390.5 && tl.left >= -0.5,
        tpFitsWidth: tp.right <= 390.5 && tp.left >= -0.5,
        cardHeight: Math.round(cardRect.height),
        popAnchoredBottom: Math.round(popRect.bottom) === 844 && Math.round(popRect.width) === 390,
        searchInputFontSize: inpFs
      };
    })()`);

    // 2. Real CDP 2-Finger Pinch-to-Zoom on #mapCanvas
    const z0 = await evalJson(`parseFloat((document.getElementById("zoomPct").textContent || "1").replace(/[^0-9.]/g, ""))`);
    await send("Input.dispatchTouchEvent", {
      type: "touchStart",
      touchPoints: [
        { x: 145, y: 410, radiusX: 12, radiusY: 12, id: 1 },
        { x: 245, y: 410, radiusX: 12, radiusY: 12, id: 2 }
      ]
    });
    for (let step = 1; step <= 5; step++) {
      await send("Input.dispatchTouchEvent", {
        type: "touchMove",
        touchPoints: [
          { x: 145 - step * 16, y: 410 - step * 8, radiusX: 12, radiusY: 12, id: 1 },
          { x: 245 + step * 16, y: 410 + step * 8, radiusX: 12, radiusY: 12, id: 2 }
        ]
      });
      await sleep(20);
    }
    await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    await sleep(120);
    const zAfterPinch = await evalJson(`parseFloat((document.getElementById("zoomPct").textContent || "1").replace(/[^0-9.]/g, ""))`);

    // 3. Real CDP 1-Finger Pan on #mapCanvas
    const wBeforePan = await evalJson(`window.screenToWorld(195, 420)`);
    await send("Input.dispatchTouchEvent", {
      type: "touchStart",
      touchPoints: [{ x: 195, y: 420, radiusX: 12, radiusY: 12, id: 3 }]
    });
    for (let step = 1; step <= 4; step++) {
      await send("Input.dispatchTouchEvent", {
        type: "touchMove",
        touchPoints: [{ x: 195 + step * 22, y: 420 + step * 15, radiusX: 12, radiusY: 12, id: 3 }]
      });
      await sleep(20);
    }
    await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    await sleep(100);
    const wAfterPan = await evalJson(`window.screenToWorld(195, 420)`);
    const panShiftM = Math.hypot(wAfterPan[0] - wBeforePan[0], wAfterPan[1] - wBeforePan[1]);

    // 4. Touch Tap on Barium Pass -> Opens Half-Height Mobile Bottom-Sheet Inspector -> Swipe-Down Header Dismisses
    const bariumScreen = await evalJson(`(() => {
      const p = window.resolvePassProfile("Barium Pass");
      window.setZoom(12, p.xy[0], p.xy[1]);
      const sp = window.worldToScreen(p.xy[0], p.xy[1]);
      return { x: Math.round(sp[0]), y: Math.round(sp[1]) };
    })()`);
    await send("Input.dispatchTouchEvent", {
      type: "touchStart",
      touchPoints: [{ x: bariumScreen.x, y: bariumScreen.y, radiusX: 14, radiusY: 14, id: 4 }]
    });
    await sleep(40);
    await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    await sleep(260); // Let 190ms mobileSheetUp slide-in animation finish cleanly

    const inspSheetState = await evalJson(`(() => {
      const insp = document.getElementById("inspectorSheet");
      const r = insp.getBoundingClientRect();
      const hdr = insp.querySelector(".insp-sheet-hdr").getBoundingClientRect();
      const svg = insp.querySelector("svg.pass-xsec-svg");
      return {
        open: insp.classList.contains("open"),
        bottom: Math.round(r.bottom),
        width: Math.round(r.width),
        height: Math.round(r.height),
        hasSvg: Boolean(svg && svg.getAttribute("preserveAspectRatio") === "xMidYMid meet"),
        hdrCx: Math.round(hdr.left + hdr.width * 0.4),
        hdrCy: Math.round(hdr.top + hdr.height * 0.5)
      };
    })()`);

    // Swipe down on .insp-sheet-hdr to dismiss bottom sheet
    await send("Input.dispatchTouchEvent", {
      type: "touchStart",
      touchPoints: [{ x: inspSheetState.hdrCx, y: inspSheetState.hdrCy, radiusX: 12, radiusY: 12, id: 5 }]
    });
    for (let step = 1; step <= 4; step++) {
      await send("Input.dispatchTouchEvent", {
        type: "touchMove",
        touchPoints: [{ x: inspSheetState.hdrCx, y: inspSheetState.hdrCy + step * 22, radiusX: 12, radiusY: 12, id: 5 }]
      });
      await sleep(20);
    }
    await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    await sleep(150);
    const inspClosedAfterSwipe = await evalJson(`!document.getElementById("inspectorSheet").classList.contains("open")`);

        // 5. Rotate to 844x390 Landscape and verify zero capsule/transport collision & concise summary
    await send("Page.navigate", { url: BASE_URL });
    await sleep(450);
    await send("Emulation.setDeviceMetricsOverride", { width: 844, height: 390, deviceScaleFactor: 2, mobile: true });
    await sleep(250);
    const landscapeState = await evalJson(`(() => {
      const ov = (a, b) => !(a.right <= b.left + 1 || a.left >= b.right - 1 || a.bottom <= b.top + 1 || a.top >= b.bottom - 1);
      const tl = document.getElementById("topLeftCapsule").getBoundingClientRect();
      const tr = document.getElementById("topRightCapsule").getBoundingClientRect();
      const tp = document.getElementById("transportPill").getBoundingClientRect();
      const mc = document.getElementById("microCursor").getBoundingClientRect();
      const jtDisp = getComputedStyle(document.querySelector(".jump-ticks")).display;
      const sumTxt = document.getElementById("tlScenarioSummary").textContent || "";
      const zLand = parseFloat((document.getElementById("zoomPct").textContent || "1").replace(/[^0-9.]/g, ""));
      return {
        capsuleOverlap: ov(tl, tr),
        transportMicroOverlap: ov(tp, mc),
        jumpTicksHidden: jtDisp === "none",
        summaryLen: sumTxt.length,
        summaryTxt: sumTxt,
        landscapeZoom: zLand
      };
    })()`);

    // 6. iPhone Safari / Microsoft Edge Fullscreen Button, Camera Island Edge-to-Edge Mode & 100% Clean Map Restore
    await send("Emulation.setUserAgentOverride", {
      userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 EdgiOS/131.0.2903.92 Mobile/15E148 Safari/605.1.15"
    });
    await send("Page.addScriptToEvaluateOnNewDocument", {
      source: `Object.defineProperty(document, "fullscreenEnabled", { get: () => false }); delete Element.prototype.requestFullscreen; delete Element.prototype.webkitRequestFullscreen;`
    });
    await send("Emulation.setDeviceMetricsOverride", { width: 393, height: 852, deviceScaleFactor: 2, mobile: true });
    await send("Page.navigate", { url: BASE_URL });
    await sleep(450);

    const fsFlow = await evalJson(`(async () => {
      const sl = (ms) => new Promise((r) => setTimeout(r, ms));
      const fsBtn = document.getElementById("btnTopFullscreen");
      const fsRect = fsBtn.getBoundingClientRect();
      const metaTc = document.getElementById("metaThemeColor").getAttribute("content");
      const hasManifest = Boolean(document.querySelector('link[rel="manifest"]'));
      fsBtn.click();
      await sl(240);
      const shell = document.getElementById("appShell");
      const focusOn = shell.classList.contains("focus-mode");
      const iosSheet = document.getElementById("iosFullscreenSheet");
      const iosSheetOpen = iosSheet.classList.contains("open");
      const step1Txt = document.getElementById("iosFsStep1Text").textContent || "";
      const restoreBarRect = document.getElementById("immersiveRestoreBar").getBoundingClientRect();

      document.getElementById("btnIosFsClean100").click();
      await sl(100);
      const clean100On = shell.classList.contains("immersive-clean");
      const tpOpacity = parseFloat(getComputedStyle(document.getElementById("transportPill")).opacity || "1");

      document.getElementById("btnExitImmersive").click();
      await sl(100);
      const restoredOk = !shell.classList.contains("focus-mode") && !shell.classList.contains("immersive-clean") && !iosSheet.classList.contains("open");

      return {
        btnVisible: fsRect.width >= 38 && fsRect.height >= 38,
        metaThemeColor: metaTc,
        hasManifest,
        focusOn,
        iosSheetOpen,
        mentionsEdgeAndIsland: step1Txt.indexOf("Microsoft Edge") >= 0 && step1Txt.indexOf("Camera Island") >= 0,
        restoreBarVisible: restoreBarRect.width > 120 && restoreBarRect.height >= 34,
        clean100On,
        tpHiddenInClean100: tpOpacity < 0.05,
        restoredOk
      };
    })()`);

    console.log(JSON.stringify({
      portraitBoot, z0, zAfterPinch, panShiftM, inspSheetState, inspClosedAfterSwipe, landscapeState, fsFlow,
      consoleErrors, pageErrors
    }, null, 2));
  } finally {
    if (ws) try { ws.close(); } catch (_) {}
    chrome.kill("SIGKILL");
    srv.close();
    process.exit(0);
  }
})();
"""
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            js_file = tdir / "v29_mobile_test.js"
            js_file.write_text(node_script, encoding="utf-8")
            cp = subprocess.run(
                [NODE_BIN, str(js_file), str(mobile_html), CHROME_BIN, str(tdir)],
                capture_output=True,
                text=True,
                timeout=90,
            )
            self.assertEqual(cp.returncode, 0, msg=f"CDP v29 mobile test failed:\n{cp.stderr}\n{cp.stdout}")
            out = json.loads(cp.stdout)
            self.assertEqual(out["consoleErrors"], [], msg=f"Console errors: {out['consoleErrors']}")
            self.assertEqual(out["pageErrors"], [], msg=f"Page errors: {out['pageErrors']}")

            pb = out["portraitBoot"]
            self.assertTrue(pb["isMobEdition"])
            self.assertTrue(pb["isMobViewport"])
            self.assertEqual(pb["uiTheme"], "titanium")
            self.assertTrue(pb["topoActive"])
            self.assertTrue(pb["uasOff"])
            self.assertTrue(pb["canvasFullBleed"])
            self.assertEqual(pb["touchAction"], "none")
            self.assertGreaterEqual(pb["bootZoom"], 2.0)
            self.assertFalse(pb["capsuleOverlap"])
            self.assertFalse(pb["transportMicroOverlap"])
            self.assertTrue(pb["tlFitsWidth"])
            self.assertTrue(pb["tpFitsWidth"])
            self.assertGreaterEqual(pb["cardHeight"], 42)
            self.assertTrue(pb["popAnchoredBottom"])
            self.assertEqual(pb["searchInputFontSize"], "16px")

            self.assertGreater(out["zAfterPinch"], out["z0"] * 1.45)
            self.assertGreater(out["panShiftM"], 150.0)

            ins = out["inspSheetState"]
            self.assertTrue(ins["open"])
            self.assertEqual(ins["bottom"], 844)
            self.assertEqual(ins["width"], 390)
            self.assertLessEqual(ins["height"], 425)
            self.assertTrue(ins["hasSvg"])
            self.assertTrue(out["inspClosedAfterSwipe"])

            ls = out["landscapeState"]
            self.assertFalse(ls["capsuleOverlap"])
            self.assertFalse(ls["transportMicroOverlap"])
            self.assertTrue(ls["jumpTicksHidden"])
            self.assertLessEqual(ls["summaryLen"], 44)
            self.assertGreaterEqual(ls["landscapeZoom"], 2.0)

            fs = out["fsFlow"]
            self.assertTrue(fs["btnVisible"])
            self.assertEqual(fs["metaThemeColor"], "#e8e0cd")
            self.assertTrue(fs["hasManifest"])
            self.assertTrue(fs["focusOn"])
            self.assertTrue(fs["iosSheetOpen"])
            self.assertTrue(fs["mentionsEdgeAndIsland"])
            self.assertTrue(fs["restoreBarVisible"])
            self.assertTrue(fs["clean100On"])
            self.assertTrue(fs["tpHiddenInClean100"])
            self.assertTrue(fs["restoredOk"])

        self.assertEqual(sha_before, _sha256(DEFAULT_DB_PATH))

    def test_v42_s2_field_hub_and_4_study_apps(self) -> None:
        """Verify Sprint v42 S2 Field Hub, 30-Pass LiDAR Atlas, 60-NAI Deck, 50-Platform Vismod ID, 154-Unit ORBAT, Quiz & 2-Way Map Links."""
        study_pack_p = ROOT / "out" / "wargame_reports" / "northern_march_study_pack.json"
        slider_html = ROOT / "out" / "wargame_reports" / "OPFOR_Northern_Approach_March_Slider.html"
        self.assertTrue(study_pack_p.is_file(), f"Missing study pack: {study_pack_p}")
        sp = json.loads(study_pack_p.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(sp["vehicles"]), 45)
        self.assertEqual(len(sp["quadrant_nais"]), 60)
        self.assertEqual(len(sp["key_terrain"]), 16)
        self.assertEqual(len(sp["orbat_units"]), 154)
        self.assertEqual(len(sp["doctemps"]), 8)
        self.assertEqual(len(sp["call_lessons"]), 16)
        self.assertEqual(len(sp["isv_deltas"]), 18)

        raw_html = slider_html.read_text(encoding="utf-8")
        self.assertIn("window.__NORTH_MARCH_STUDY__", raw_html)
        self.assertIn("mountS2FieldStudySuite", raw_html)


if __name__ == "__main__":
    unittest.main()
