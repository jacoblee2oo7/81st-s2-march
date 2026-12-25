#!/usr/bin/env python3
"""Reusable Chrome CDP Screencast -> FFmpeg H.264 MP4 Video QAQC Recorder.

Drives real headless Google Chrome (1280x800) against the live OPFOR Northern
Approach March Workbench via CDP Page.startScreencast while clicking the real
#btnPlay button (startPlayback()), then encodes smooth real-time-paced H.264
MP4 clips via ffmpeg so QA reviewers can watch true temporal motion directly.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import textwrap

CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
FFMPEG_BIN = "/opt/homebrew/bin/ffmpeg"
DEFAULT_URL = "http://127.0.0.1:8791/OPFOR_Northern_Approach_March_Slider.html"
DEFAULT_OUT_DIR = "out/qa_artifacts/qaqc_recordings"

DEFAULT_CLIPS = [
    {
        "id": "clip1_theater_300x",
        "ecoa": "ECOA1",
        "originMode": "OPORD",
        "cx": 546500,
        "cy": 3913000,
        "zoom": 2.3,
        "speed": 300,
        "tStart": 35.0,
        "durationSec": 9.0,
        "label": "Theater 2.3x @ 300x (t=35 -> ~280)",
    },
    {
        "id": "clip2_barasu_6x_300x",
        "ecoa": "ECOA1",
        "originMode": "OPORD",
        "cx": 556400,
        "cy": 3916370,
        "zoom": 6.0,
        "speed": 300,
        "tStart": 155.0,
        "durationSec": 8.5,
        "label": "Barasu Basin 6.0x @ 300x (t=155 -> ~245)",
    },
    {
        "id": "clip3_barasu_6x_30x",
        "ecoa": "ECOA1",
        "originMode": "OPORD",
        "cx": 556400,
        "cy": 3916370,
        "zoom": 6.0,
        "speed": 30,
        "tStart": 198.0,
        "durationSec": 10.0,
        "label": "Barasu Basin 6.0x @ 30x default (t=198 -> ~203)",
    },
    {
        "id": "clip4_canyon_bend_28x_30x",
        "ecoa": "ECOA1",
        "originMode": "OPORD",
        "cx": 550587,
        "cy": 3919410,
        "zoom": 28.0,
        "speed": 30,
        "tStart": 124.8,
        "durationSec": 10.0,
        "label": "212th Canyon Wadi Bend 28x @ 30x (t=124.8 -> ~129.8)",
    },
    {
        "id": "clip5_razish_bp_occupy_18x_60x",
        "ecoa": "ECOA1",
        "originMode": "OPORD",
        "cx": 544400,
        "cy": 3910200,
        "zoom": 18.0,
        "speed": 60,
        "tStart": 236.0,
        "durationSec": 10.0,
        "label": "K1 Razish BP Run-in & Dismount 18x @ 60x (t=236 -> ~246)",
    },
    {
        "id": "clip6_integrated_breach_22x_60x",
        "ecoa": "ECOA1_INT",
        "originMode": "OPORD",
        "autoBreach": True,
        "cx": 538400,
        "cy": 3906810,
        "zoom": 22.0,
        "speed": 60,
        "tStart": 244.0,
        "durationSec": 10.0,
        "label": "OPORD_ECOA1_INT BREACH-1 Throat 22x @ 60x",
    },
    {
        "id": "clip7_barasu_h329_6x_300x",
        "ecoa": "ECOA1",
        "originMode": "OPORD",
        "cx": 556400,
        "cy": 3916370,
        "zoom": 6.0,
        "speed": 300,
        "tStart": 196.0,
        "durationSec": 9.0,
        "label": "Barasu Basin H+3:29 Window 6.0x @ 300x (t=196 -> ~241)",
    },
    {
        "id": "clip8_barium_pass_28x_60x",
        "ecoa": "ECOA1",
        "originMode": "OPORD",
        "cx": 554451,
        "cy": 3919539,
        "zoom": 28.0,
        "speed": 60,
        "tStart": 128.0,
        "autoPeakGate": "GATE_BARIUM",
        "peakRange": [110, 175],
        "durationSec": 9.0,
        "screenshotOut": "out/qa_artifacts/qa_v25_barium_pass_911m.png",
        "label": "Barium Pass 911m Saddle 28x @ 60x (OPORD ECOA1)",
    },
    {
        "id": "clip9_bravo_canyon_18x_60x",
        "ecoa": "ECOA2",
        "originMode": "OPORD",
        "cx": 553618,
        "cy": 3920413,
        "zoom": 18.0,
        "speed": 60,
        "tStart": 110.0,
        "autoPeakGate": "GATE_BRAVO",
        "peakRange": [84, 170],
        "selectPassId": "GATE_BRAVO",
        "durationSec": 9.0,
        "label": "Bravo Pass Canyon 18x @ 60x + Inspector Pass Profile (OPORD ECOA2)",
    },
    {
        "id": "clip10_kbar_granite_13x_60x",
        "ecoa": "ECOA3",
        "originMode": "OPORD",
        "cx": 550400,
        "cy": 3918950,
        "zoom": 13.0,
        "speed": 60,
        "tStart": 106.0,
        "autoPeakGate": "GATE_KBAR",
        "peakRange": [92, 175],
        "enableIsvEdge": True,
        "durationSec": 9.0,
        "label": "K-Bar Cut + Patton Gorge 13x @ 60x + 81st ISV Edge (OPORD ECOA3)",
    },
    {
        "id": "clip11_whale_2m_14x_60x",
        "ecoa": "ECOA2",
        "originMode": "OPORD",
        "cx": 547142,
        "cy": 3898750,
        "zoom": 14.0,
        "speed": 60,
        "tStart": 252.0,
        "autoPeakGate": "GATE_WHALE",
        "peakRange": [248, 330],
        "selectPassId": "GATE_WHALE",
        "durationSec": 9.0,
        "label": "K4 Whale Gap 2.0m LiDAR Dual-Channel 14x @ 60x + Inspector (OPORD ECOA2)",
    },
    {
        "id": "clip12_rollover_march_defile_bounding",
        "ecoa": "ECOA1",
        "originMode": "OPORD",
        "cx": 554451,
        "cy": 3919539,
        "zoom": 22.0,
        "speed": 30,
        "tStart": 144.0,
        "durationSec": 10.0,
        "rolloverMode": "march_defile_bounding",
        "screenshotOut": "out/qa_artifacts/qa_v26_rollover_hud_live.png",
        "label": "Live Rollover HUD: Barium Defile (22x) + Barasu/Siberia Bounding (10x)",
    },
    {
        "id": "clip13_rollover_contact_bps_dismounts",
        "ecoa": "ECOA1",
        "originMode": "OPORD",
        "cx": 543200,
        "cy": 3910400,
        "zoom": 13.5,
        "speed": 30,
        "tStart": 260.0,
        "durationSec": 10.5,
        "rolloverMode": "contact_bps_dismounts",
        "label": "Live Rollover HUD: Razish Dismounts -> 1/211 CBP -> Mortar/Hide -> 214th CAR",
    },
]


NODE_CDP_RECORDER = textwrap.dedent(
    r"""
    const fs = require("fs");
    const path = require("path");
    const { spawn } = require("child_process");

    const cfgPath = process.argv[2];
    const cfg = JSON.parse(fs.readFileSync(cfgPath, "utf8"));
    const TARGET_URL = cfg.url;
    const CHROME_BIN = cfg.chromeBin;
    const CDP_PORT = cfg.cdpPort;
    const WORK_DIR = cfg.workDir;
    const USER_DATA_DIR = path.join(WORK_DIR, "chrome_profile");
    fs.rmSync(USER_DATA_DIR, { recursive: true, force: true });
    fs.mkdirSync(USER_DATA_DIR, { recursive: true });

    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

    async function waitForCdp(port, timeoutMs = 25000) {
      const t0 = Date.now();
      while (Date.now() - t0 < timeoutMs) {
        try {
          const r = await fetch(`http://127.0.0.1:${port}/json/list`);
          if (r.ok) {
            const list = await r.json();
            const page = list.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
            if (page) return page;
          }
        } catch (_) {}
        await sleep(200);
      }
      throw new Error("Timed out waiting for Chrome CDP");
    }

    class CdpClient {
      constructor(wsUrl) {
        this.ws = new WebSocket(wsUrl);
        this.id = 0;
        this.pending = new Map();
        this.listeners = new Map();
        this.consoleErrors = [];
        this.pageErrors = [];
      }
      on(method, fn) {
        if (!this.listeners.has(method)) this.listeners.set(method, []);
        this.listeners.get(method).push(fn);
      }
      off(method, fn) {
        const arr = this.listeners.get(method);
        if (!arr) return;
        const idx = arr.indexOf(fn);
        if (idx >= 0) arr.splice(idx, 1);
      }
      connect() {
        return new Promise((resolve, reject) => {
          this.ws.addEventListener("open", resolve);
          this.ws.addEventListener("error", reject);
          this.ws.addEventListener("message", (ev) => {
            const msg = JSON.parse(ev.data);
            if (msg.id && this.pending.has(msg.id)) {
              const { resolve, reject } = this.pending.get(msg.id);
              this.pending.delete(msg.id);
              if (msg.error) reject(new Error(JSON.stringify(msg.error)));
              else resolve(msg.result);
            } else if (msg.method) {
              if (msg.method === "Runtime.exceptionThrown") {
                this.pageErrors.push(
                  msg.params?.exceptionDetails?.exception?.description ||
                  msg.params?.exceptionDetails?.text ||
                  "Runtime exception"
                );
              } else if (msg.method === "Runtime.consoleAPICalled" && msg.params?.type === "error") {
                this.consoleErrors.push(
                  (msg.params.args || []).map((a) => a.value ?? a.description ?? "").join(" ")
                );
              }
              const arr = this.listeners.get(msg.method);
              if (arr) {
                for (const fn of arr) fn(msg.params);
              }
            }
          });
        });
      }
      send(method, params = {}) {
        return new Promise((resolve, reject) => {
          const id = ++this.id;
          this.pending.set(id, { resolve, reject });
          this.ws.send(JSON.stringify({ id, method, params }));
        });
      }
      async evalJson(expr) {
        const res = await this.send("Runtime.evaluate", {
          expression: `(async () => { const __v = await (${expr}); return JSON.stringify(__v); })()`,
          awaitPromise: true,
          returnByValue: true,
        });
        if (res.exceptionDetails) {
          throw new Error(res.exceptionDetails.exception?.description || res.exceptionDetails.text);
        }
        return res.result?.value ? JSON.parse(res.result.value) : null;
      }
      close() {
        try { this.ws.close(); } catch (_) {}
      }
    }

    (async () => {
      const chrome = spawn(CHROME_BIN, [
        "--headless",
        "--disable-gpu",
        "--no-sandbox",
        `--remote-debugging-port=${CDP_PORT}`,
        "--remote-allow-origins=*",
        `--user-data-dir=${USER_DATA_DIR}`,
        "--window-size=1280,800",
        "about:blank",
      ], { stdio: ["ignore", "pipe", "pipe"] });
      chrome.stdout.on("data", () => {});
      chrome.stderr.on("data", () => {});

      let client;
      try {
        const pageTarget = await waitForCdp(CDP_PORT);
        client = new CdpClient(pageTarget.webSocketDebuggerUrl);
        await client.connect();
        await client.send("Page.enable");
        await client.send("Runtime.enable");
        await client.send("Emulation.setDeviceMetricsOverride", {
          width: 1280,
          height: 800,
          deviceScaleFactor: 1,
          mobile: false,
        });
        await client.send("Page.navigate", { url: TARGET_URL });

        let ready = false;
        for (let i = 0; i < 80; i++) {
          const ok = await client.evalJson(
            `Boolean(window.getWorkbenchTelemetry && window.setZoom && window.setMarchMinute && window.getLatestFrameVehicles && document.getElementById('btnPlay'))`
          );
          if (ok) { ready = true; break; }
          await sleep(250);
        }
        if (!ready) throw new Error("Workbench did not finish booting");
        await sleep(600);

        // Install temporal motion + pill-jitter sampler inside page context
        await client.evalJson(`(() => {
          function wrapPi(a){ let r=(a+Math.PI)%(2*Math.PI); if(r<0)r+=2*Math.PI; return r-Math.PI; }
          window.__qaInstallClipProbe = function() {
            const hist = new Map();
            const stats = {
              rafSamples: 0,
              orbitSet: new Set(),
              stationarySpin: 0,
              zigZagHeadingFlips: 0,
              maxDismountTetherM: 0,
              maxFrameMs: 0,
              sumFrameMs: 0,
              maxPillOverlaps: 0,
              active: true,
            };
            function sample() {
              if (!stats.active) return;
              stats.rafSamples += 1;
              const tel = window.getWorkbenchTelemetry ? window.getWorkbenchTelemetry() : {};
              if (Number.isFinite(tel.frameRenderMs)) {
                stats.maxFrameMs = Math.max(stats.maxFrameMs, tel.frameRenderMs);
                stats.sumFrameMs += tel.frameRenderMs;
              }
              stats.maxPillOverlaps = Math.max(stats.maxPillOverlaps, tel.pillOverlapCount || 0);
              const disms = window.getLatestFrameDismounts ? window.getLatestFrameDismounts() : [];
              for (const d of disms) {
                if (d && Number.isFinite(d.x) && Number.isFinite(d.px)) {
                  const td = Math.hypot(d.x - d.px, d.y - d.py);
                  if (td > stats.maxDismountTetherM) stats.maxDismountTetherM = td;
                }
              }
              const vehs = window.getLatestFrameVehicles ? window.getLatestFrameVehicles() : [];
              for (const v of vehs) {
                if (!v || !Number.isFinite(v.x)) continue;
                const id = v.unitId + ":" + v.vehIdx;
                const psi = Math.atan2(v.uy || 0, v.ux || 1);
                const uBp = Number(v.uBp || 0);
                const rec = hist.get(id);
                if (rec) {
                  const dist = Math.hypot(v.x - rec.x, v.y - rec.y);
                  const dpsi = wrapPi(psi - rec.psi);
                  if (uBp < 0.995 && dist < 0.15 && Math.abs(dpsi) * 180 / Math.PI > 4.5) stats.stationarySpin += 1;
                  if (rec.prevDpsi * dpsi < -0.09) stats.zigZagHeadingFlips += 1;
                  rec.win.push({ x: v.x, y: v.y, adpsi: Math.abs(dpsi) });
                  if (rec.win.length > 25) rec.win.shift();
                  if (rec.win.length === 25) {
                    let c = 0;
                    for (let k = 0; k < 25; k++) c += rec.win[k].adpsi;
                    const netM = Math.hypot(rec.win[24].x - rec.win[0].x, rec.win[24].y - rec.win[0].y);
                    if (c * 180 / Math.PI > 240 && netM < 45) stats.orbitSet.add(id);
                  }
                  rec.prevDpsi = dpsi; rec.x = v.x; rec.y = v.y; rec.psi = psi;
                } else {
                  hist.set(id, { x: v.x, y: v.y, psi, prevDpsi: 0, win: [] });
                }
              }
              requestAnimationFrame(sample);
            }
            window.__qaStopClipProbe = function() {
              stats.active = false;
              return {
                rafSamples: stats.rafSamples,
                orbitingVehiclesCount: stats.orbitSet.size,
                stationarySpin: stats.stationarySpin,
                zigZagHeadingFlips: stats.zigZagHeadingFlips,
                maxDismountTetherM: Number(stats.maxDismountTetherM.toFixed(1)),
                avgFrameMs: stats.rafSamples ? Number((stats.sumFrameMs / stats.rafSamples).toFixed(2)) : 0,
                maxFrameMs: Number(stats.maxFrameMs.toFixed(2)),
                maxPillOverlaps: stats.maxPillOverlaps,
              };
            };
            requestAnimationFrame(sample);
            return true;
          };
          return true;
        })()`);

        const results = [];

        for (const clip of cfg.clips) {
          const clipDir = path.join(WORK_DIR, clip.id);
          fs.rmSync(clipDir, { recursive: true, force: true });
          fs.mkdirSync(clipDir, { recursive: true });

          // Configure scenario, camera, speed, and starting minute
          const setupInfo = await client.evalJson(`(() => {
            if (window.stopPlayback) window.stopPlayback();
            if (window.setOriginMode) window.setOriginMode(${JSON.stringify(clip.originMode || "OPORD")});
            if (window.setEcoa) window.setEcoa(${JSON.stringify(clip.ecoa || "ECOA1")});
            if (window.setBtgVariant) window.setBtgVariant("MECH_APC_21");
            if (window.setIsvEdge) window.setIsvEdge(${Boolean(clip.enableIsvEdge)});
            if (window.selectPassOrGate) window.selectPassOrGate(null);
            if (window.clearRolloverHud) window.clearRolloverHud();
            if (window.setSoftwareCursorVisible) window.setSoftwareCursorVisible(${Boolean(clip.rolloverMode)});

            let cx = ${Number(clip.cx)};
            let cy = ${Number(clip.cy)};
            let tStart = ${Number(clip.tStart)};

            if (${Boolean(clip.autoBreach)}) {
              const bInfo = window.__extStep1 && window.__extStep1.locateActiveBreach
                ? window.__extStep1.locateActiveBreach("OPORD_ECOA1_INT")
                : null;
              if (bInfo && Number.isFinite(bInfo.x) && Number.isFinite(bInfo.y)) {
                cx = bInfo.x;
                cy = bInfo.y;
              } else if (bInfo && Number.isFinite(bInfo.bx) && Number.isFinite(bInfo.by)) {
                cx = bInfo.bx;
                cy = bInfo.by;
              }
              // Sweep t=200..285 to find peak active assault breach-chute funneling
              let bestT = tStart, bestScore = -1;
              for (let tm = 204; tm <= 282; tm += 2) {
                window.setMarchMinute(tm);
                const tel = window.getWorkbenchTelemetry ? window.getWorkbenchTelemetry() : {};
                const fc = Number(tel.step1?.cohort?.breachFunnelCount || 0);
                if (fc > bestScore) { bestScore = fc; bestT = tm; }
              }
              if (bestScore > 0) {
                tStart = Math.max(200, bestT - 3.5);
              }
            } else if (${JSON.stringify(clip.autoPeakGate || "")}) {
              const gId = ${JSON.stringify(clip.autoPeakGate || "")};
              const gates = window.__NORTH_MARCH_DATA__?.defile_gates || [];
              const gObj = gates.find((g) => g.id === gId);
              const gx = gObj && Array.isArray(gObj.xy) ? Number(gObj.xy[0]) : cx;
              const gy = gObj && Array.isArray(gObj.xy) ? Number(gObj.xy[1]) : cy;
              const rng = ${JSON.stringify(clip.peakRange || [80, 300])};
              let bestT = tStart, bestCnt = -1;
              for (let tm = rng[0]; tm <= rng[1]; tm += 2) {
                window.setMarchMinute(tm);
                const vehs = window.getLatestFrameVehicles() || [];
                let cnt = 0;
                for (const v of vehs) {
                  if (!v || !Number.isFinite(v.x)) continue;
                  if (Math.hypot(v.x - gx, v.y - gy) <= 320 && Number(v.speedKmh || 0) > 1.2) cnt += 1;
                }
                if (cnt > bestCnt) { bestCnt = cnt; bestT = tm; }
              }
              if (bestCnt > 0) {
                tStart = Math.max(rng[0], bestT - 3.5);
              }
            }

            window.setPlaybackSpeed(${Number(clip.speed)});
            window.setMarchMinute(tStart);
            window.setZoom(${Number(clip.zoom)}, cx, cy);
            if (${JSON.stringify(clip.selectPassId || "")} && window.selectPassOrGate) {
              if (window.setDockState) window.setDockState("right", true);
              window.selectPassOrGate(${JSON.stringify(clip.selectPassId || "")}, { noZoom: true });
            }
            const inspText = (document.getElementById("inspectorBody")?.innerText || "").slice(0, 320);
            return { cx, cy, tStart, speed: window.getMarchState().speed, ecoa: window.getMarchState().ecoa || ${JSON.stringify(clip.ecoa || "ECOA1")}, inspSample: inspText };
          })()`);

          await sleep(300);

          const frames = [];
          const errStartConsole = client.consoleErrors.length;
          const errStartPage = client.pageErrors.length;

          const onFrame = (params) => {
            const idx = frames.length;
            const fname = `f_${String(idx).padStart(5, "0")}.jpg`;
            fs.writeFileSync(path.join(clipDir, fname), Buffer.from(params.data, "base64"));
            const ts = (params.metadata && Number.isFinite(params.metadata.timestamp))
              ? params.metadata.timestamp
              : (Date.now() / 1000.0);
            frames.push({ file: fname, ts });
            client.send("Page.screencastFrameAck", { sessionId: params.sessionId }).catch(() => {});
          };
          client.on("Page.screencastFrame", onFrame);

          await client.send("Page.startScreencast", {
            format: "jpeg",
            quality: 88,
            maxWidth: 1280,
            maxHeight: 800,
            everyNthFrame: 1,
          });

          // Start probe and click the REAL #btnPlay button!
          await client.evalJson(`(() => {
            window.__qaInstallClipProbe();
            const btn = document.getElementById("btnPlay");
            if (!btn) throw new Error("#btnPlay not found");
            btn.click();
            return true;
          })()`);

          const durMs = Math.round(Number(clip.durationSec) * 1000);
          let rolloverAudit = [];
          if (clip.rolloverMode) {
            // Helper to query live canvas-to-viewport coordinate of a target matching predicate
            async function findTargetViewportPt(mode, stepName) {
              return await client.evalJson(`(() => {
                const cv = document.getElementById("mapCanvas");
                const rect = cv.getBoundingClientRect();
                const inCanvas = (sp) => sp && Number.isFinite(sp[0]) && sp[0] > 40 && sp[0] < rect.width - 40 && sp[1] > 40 && sp[1] < rect.height - 40;
                const toVp = (wx, wy) => {
                  const sp = window.worldToScreen(wx, wy);
                  return { sx: sp[0], sy: sp[1], vx: rect.left + sp[0], vy: rect.top + sp[1], wx, wy, inView: inCanvas(sp) };
                };
                const vehs = window.getLatestFrameVehicles ? window.getLatestFrameVehicles() : [];
                const disms = window.getLatestFrameDismounts ? window.getLatestFrameDismounts() : [];
                const modeStr = ${JSON.stringify(clip.rolloverMode)};
                const stepStr = ${JSON.stringify(stepName)};

                if (stepStr === "barium_lead_veh") {
                  const cand = vehs.filter(v => v && Number.isFinite(v.x) && Math.hypot(v.x - 554451, v.y - 3919539) < 750 && Number(v.speedKmh || 0) > 1.0);
                  cand.sort((a, b) => Math.hypot(a.x - 554451, a.y - 3919539) - Math.hypot(b.x - 554451, b.y - 3919539));
                  if (cand[0]) return toVp(cand[0].x, cand[0].y);
                } else if (stepStr === "barium_trail_veh") {
                  const cand = vehs.filter(v => v && Number.isFinite(v.x) && Math.hypot(v.x - 554451, v.y - 3919539) < 1100 && Number(v.speedKmh || 0) > 1.0);
                  cand.sort((a, b) => Math.hypot(a.x - 554451, a.y - 3919539) - Math.hypot(b.x - 554451, b.y - 3919539));
                  const pick = cand[Math.min(cand.length - 1, 5)] || cand[0];
                  if (pick) return toVp(pick.x, pick.y);
                } else if (stepStr === "barasu_bound_plt") {
                  const cand = vehs.filter(v => v && Number.isFinite(v.x) && /^S(?:11|12|13|21|22|23)$/.test(v.unitId) && Number(v.uBp || 0) < 0.85);
                  const visible = cand.map(v => ({ v, p: toVp(v.x, v.y) })).filter(o => o.p.inView);
                  if (visible[0]) return visible[0].p;
                  if (cand[0]) return toVp(cand[0].x, cand[0].y);
                } else if (stepStr === "barasu_fa_car") {
                  const cand = vehs.filter(v => v && Number.isFinite(v.x) && /^S(?:15|16|17|18|25|26|27|21|22|23)$/.test(v.unitId));
                  const visible = cand.map(v => ({ v, p: toVp(v.x, v.y) })).filter(o => o.p.inView);
                  if (visible[0]) return visible[0].p;
                  const pick = cand.find(v => /^S(?:15|16|17|25|26)$/.test(v.unitId)) || cand[0];
                  if (pick) {
                    window.setZoom(10.0, pick.x, pick.y);
                    return toVp(pick.x, pick.y);
                  }
                } else if (stepStr === "razish_dismount") {
                  const visible = disms.filter(d => d && Number.isFinite(d.x)).map(d => ({ d, p: toVp(d.x, d.y) })).filter(o => o.p.inView);
                  if (visible[0]) return visible[0].p;
                  if (disms[0]) return toVp(disms[0].x, disms[0].y);
                } else if (stepStr === "razish_211_cbp") {
                  const cand = vehs.filter(v => v && /^S0[56]$/.test(v.unitId));
                  const visible = cand.map(v => ({ v, p: toVp(v.x, v.y) })).filter(o => o.p.inView);
                  if (visible[0]) return visible[0].p;
                  if (cand[0]) return toVp(cand[0].x, cand[0].y);
                } else if (stepStr === "razish_mortar_hide") {
                  const cand = vehs.filter(v => v && v.unitId === "S08");
                  const visible = cand.map(v => ({ v, p: toVp(v.x, v.y) })).filter(o => o.p.inView);
                  if (visible[0]) return visible[0].p;
                  if (cand[0]) {
                    window.setZoom(13.5, cand[0].x, cand[0].y);
                    return toVp(cand[0].x, cand[0].y);
                  }
                } else if (stepStr === "razish_214_car") {
                  const cand = vehs.filter(v => v && /^S2[5678]$/.test(v.unitId));
                  if (cand[0]) {
                    const p0 = toVp(cand[0].x, cand[0].y);
                    if (!p0.inView) {
                      window.setZoom(13.5, cand[0].x, cand[0].y);
                      return toVp(cand[0].x, cand[0].y);
                    }
                    return p0;
                  }
                }
                return null;
              })()`);
            }

            let curVx = 640, curVy = 360;
            async function glideAndDwell(stepName, glideMs, dwellMs, captureShot) {
              const firstPt = await findTargetViewportPt(clip.rolloverMode, stepName);
              if (!firstPt) return;
              // Smoothly glide cursor over glideMs in 10 steps
              const steps = 10;
              const startX = curVx, startY = curVy;
              for (let k = 1; k <= steps; k++) {
                const frac = k / steps;
                curVx = startX + (firstPt.vx - startX) * frac;
                curVy = startY + (firstPt.vy - startY) * frac;
                await client.send("Input.dispatchMouseEvent", {
                  type: "mouseMoved",
                  x: Math.round(curVx),
                  y: Math.round(curVy),
                  buttons: 0,
                });
                await sleep(Math.max(18, Math.round(glideMs / steps)));
              }
              // Track live moving target across dwellMs
              const tDwell0 = Date.now();
              let shotTaken = false;
              let lastSnap = null;
              while (Date.now() - tDwell0 < dwellMs) {
                const livePt = await findTargetViewportPt(clip.rolloverMode, stepName);
                if (livePt && livePt.inView) {
                  curVx = livePt.vx;
                  curVy = livePt.vy;
                  await client.send("Input.dispatchMouseEvent", {
                    type: "mouseMoved",
                    x: Math.round(curVx),
                    y: Math.round(curVy),
                    buttons: 0,
                  });
                }
                if (!shotTaken && captureShot && Date.now() - tDwell0 >= Math.round(dwellMs * 0.45)) {
                  const shot = await client.send("Page.captureScreenshot", { format: "png" });
                  fs.mkdirSync(path.dirname(clip.screenshotOut), { recursive: true });
                  fs.writeFileSync(clip.screenshotOut, Buffer.from(shot.data, "base64"));
                  shotTaken = true;
                }
                if (!lastSnap && Date.now() - tDwell0 >= Math.round(dwellMs * 0.5)) {
                  lastSnap = await client.evalJson(`(() => {
                    const hr = window.getHoveredRollover ? window.getHoveredRollover() : null;
                    const hud = document.getElementById("unitRolloverHud");
                    const wrap = document.querySelector(".map-wrap");
                    const hrRect = hud ? hud.getBoundingClientRect() : null;
                    const wrRect = wrap ? wrap.getBoundingClientRect() : null;
                    const cs = hud ? getComputedStyle(hud) : null;
                    const isVis = Boolean(hud && cs && cs.display !== "none" && cs.visibility !== "hidden" && parseFloat(cs.opacity || "1") > 0.1 && hrRect && hrRect.width > 80 && hrRect.height > 40);
                    const clipped = (hrRect && wrRect)
                      ? (hrRect.left < wrRect.left - 2 || hrRect.right > wrRect.right + 2 || hrRect.top < wrRect.top - 2 || hrRect.bottom > wrRect.bottom + 2)
                      : true;
                    return {
                      step: ${JSON.stringify(stepName)},
                      hudVisible: isVis,
                      hudClipped: clipped,
                      kind: hr ? hr.kind : null,
                      header: hr ? hr.header : null,
                      phasePill: hr ? hr.phasePill : null,
                      hasDisp: Boolean(hr && hr.disposition && hr.disposition.length > 5),
                      hasTask: Boolean(hr && hr.immediateTask && hr.immediateTask.length > 5),
                      hasMission: Boolean(hr && hr.missionTask && hr.missionTask.length > 5),
                      hasPurpose: Boolean(hr && hr.purpose && hr.purpose.length > 5),
                      hasDest: Boolean(hr && hr.destination),
                      mgrs: hr ? hr.mgrs : null,
                    };
                  })()`);
                }
                await sleep(90);
              }
              if (lastSnap) rolloverAudit.push(lastSnap);
            }

            if (clip.rolloverMode === "march_defile_bounding") {
              await glideAndDwell("barium_lead_veh", 320, 2100, false);
              await glideAndDwell("barium_trail_veh", 360, 1900, false);
              // Transition live to Barasu / Siberia Pre-Battle Bounding (10x @ 60x)
              await client.evalJson(`(() => {
                window.setPlaybackSpeed(60);
                window.setMarchMinute(206.0);
                const vehs = window.getLatestFrameVehicles ? window.getLatestFrameVehicles() : [];
                const target = vehs.find(v => v && /^S(?:21|22|23|12|13)$/.test(v.unitId) && Number(v.uBp || 0) < 0.85);
                const bx = target ? target.x : 554500;
                const by = target ? target.y : 3913500;
                window.setZoom(10.0, bx, by);
                if (window.__qaStopClipProbe) window.__qaStopClipProbe();
                if (window.__qaInstallClipProbe) window.__qaInstallClipProbe();
                return true;
              })()`);
              await sleep(220);
              await glideAndDwell("barasu_bound_plt", 360, 2400, Boolean(clip.screenshotOut));
              await glideAndDwell("barasu_fa_car", 360, 2100, false);
            } else if (clip.rolloverMode === "contact_bps_dismounts") {
              await glideAndDwell("razish_dismount", 320, 2300, false);
              await glideAndDwell("razish_211_cbp", 360, 2300, false);
              await glideAndDwell("razish_mortar_hide", 360, 2300, false);
              await glideAndDwell("razish_214_car", 360, 2300, false);
            }
          } else if (clip.screenshotOut) {
            await sleep(Math.round(durMs * 0.5));
            const shot = await client.send("Page.captureScreenshot", { format: "png" });
            fs.mkdirSync(path.dirname(clip.screenshotOut), { recursive: true });
            fs.writeFileSync(clip.screenshotOut, Buffer.from(shot.data, "base64"));
            await sleep(Math.max(100, durMs - Math.round(durMs * 0.5)));
          } else {
            await sleep(durMs);
          }

          // Stop playback via real #btnPlay click and collect probe metrics
          const endInfo = await client.evalJson(`(() => {
            const btn = document.getElementById("btnPlay");
            const msBefore = window.getMarchState();
            if (msBefore.playing && btn) btn.click();
            const probe = window.__qaStopClipProbe ? window.__qaStopClipProbe() : {};
            const msAfter = window.getMarchState();
            return { endT: Number(msAfter.currentT.toFixed(2)), playingAfter: msAfter.playing, probe };
          })()`);

          await sleep(180);
          await client.send("Page.stopScreencast");
          client.off("Page.screencastFrame", onFrame);

          // Write ffmpeg concat file with real per-frame durations
          const concatLines = [];
          for (let i = 0; i < frames.length; i++) {
            const fPath = path.join(clipDir, frames[i].file);
            let dt = (i + 1 < frames.length) ? (frames[i + 1].ts - frames[i].ts) : (1.0 / 30.0);
            if (!Number.isFinite(dt) || dt < 0.008) dt = 1.0 / 60.0;
            if (dt > 0.35) dt = 0.35;
            concatLines.push(`file '${fPath.replace(/'/g, "'\\''")}'`);
            concatLines.push(`duration ${dt.toFixed(6)}`);
          }
          if (frames.length > 0) {
            const lastPath = path.join(clipDir, frames[frames.length - 1].file);
            concatLines.push(`file '${lastPath.replace(/'/g, "'\\''")}'`);
          }
          const concatFile = path.join(clipDir, "frames.txt");
          fs.writeFileSync(concatFile, concatLines.join("\n") + "\n");

          const wallSpanSec = frames.length >= 2
            ? Number((frames[frames.length - 1].ts - frames[0].ts).toFixed(2))
            : 0;

          results.push({
            id: clip.id,
            label: clip.label,
            concatFile,
            frameCount: frames.length,
            wallSpanSec,
            effectiveFps: wallSpanSec > 0 ? Number((frames.length / wallSpanSec).toFixed(1)) : 0,
            setupInfo,
            endT: endInfo.endT,
            probe: endInfo.probe,
            rolloverAudit,
            consoleErrors: client.consoleErrors.slice(errStartConsole),
            pageErrors: client.pageErrors.slice(errStartPage),
          });
        }

        fs.writeFileSync(cfg.resultPath, JSON.stringify({ results }, null, 2));
      } finally {
        if (client) client.close();
        chrome.kill("SIGKILL");
      }
    })();
    """
)


def encode_mp4(concat_file: str, out_mp4: pathlib.Path) -> int:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        FFMPEG_BIN,
        "-y",
        "-loglevel",
        "error",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        concat_file,
        "-r",
        "30",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "fast",
        "-crf",
        "22",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    return out_mp4.stat().st_size


def main() -> int:
    parser = argparse.ArgumentParser(description="Record Chrome CDP screencast MP4 clips for Workbench QAQC.")
    parser.add_argument("--url", default=DEFAULT_URL, help="Workbench HTTP URL")
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR, help="Output directory for MP4 files")
    parser.add_argument("--clips", nargs="*", help="Optional subset of clip IDs to record")
    parser.add_argument("--cdp-port", type=int, default=9361, help="Chrome remote debugging port")
    args = parser.parse_args()

    if not pathlib.Path(CHROME_BIN).exists():
        print(f"ERROR: Chrome not found at {CHROME_BIN}", file=sys.stderr)
        return 1
    if not pathlib.Path(FFMPEG_BIN).exists():
        print(f"ERROR: ffmpeg not found at {FFMPEG_BIN}", file=sys.stderr)
        return 1

    clips = DEFAULT_CLIPS
    if args.clips:
        wanted = set(args.clips)
        clips = [c for c in DEFAULT_CLIPS if c["id"] in wanted]
        if not clips:
            print(f"ERROR: No matching clip IDs in {wanted}", file=sys.stderr)
            return 1

    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    work_dir = pathlib.Path(tempfile.mkdtemp(prefix="wb_qaqc_rec_"))
    try:
        js_path = work_dir / "cdp_recorder.js"
        cfg_path = work_dir / "config.json"
        res_path = work_dir / "results.json"
        js_path.write_text(NODE_CDP_RECORDER, encoding="utf-8")
        cfg_path.write_text(
            json.dumps(
                {
                    "url": args.url,
                    "chromeBin": CHROME_BIN,
                    "cdpPort": args.cdp_port,
                    "workDir": str(work_dir),
                    "resultPath": str(res_path),
                    "clips": clips,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        subprocess.run(["node", str(js_path), str(cfg_path)], check=True)
        raw = json.loads(res_path.read_text(encoding="utf-8"))

        summary = []
        for item in raw["results"]:
            out_mp4 = out_dir / f"{item['id']}.mp4"
            if item["frameCount"] < 5:
                raise RuntimeError(f"Clip {item['id']} captured too few frames: {item['frameCount']}")
            mp4_bytes = encode_mp4(item["concatFile"], out_mp4)
            entry = {
                "id": item["id"],
                "mp4": str(out_mp4),
                "bytes": mp4_bytes,
                "frames": item["frameCount"],
                "wallSpanSec": item["wallSpanSec"],
                "effectiveFps": item["effectiveFps"],
                "tStart": item["setupInfo"]["tStart"],
                "endT": item["endT"],
                "cx": item["setupInfo"]["cx"],
                "cy": item["setupInfo"]["cy"],
                "speed": item["setupInfo"].get("speed"),
                "ecoa": item["setupInfo"].get("ecoa", ""),
                "inspSample": item["setupInfo"].get("inspSample", ""),
                "rolloverAudit": item.get("rolloverAudit", []),
                "probe": item["probe"],
                "consoleErrors": item["consoleErrors"],
                "pageErrors": item["pageErrors"],
            }
            summary.append(entry)

        summary_path = out_dir / "qaqc_recording_summary.json"
        summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(json.dumps(summary, indent=2))
        return 0
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
