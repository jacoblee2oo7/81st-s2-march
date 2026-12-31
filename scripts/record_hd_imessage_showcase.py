#!/usr/bin/env python3
"""Deterministic Frame-Locked 1920x1080 30-FPS Full-HD iMessage Showcase Recorder.

Captures an exact 660-frame (22.0s @ 30.0 FPS) one-take cinematic walkthrough
of the OPFOR Northern Approach March Workbench in headless Chrome at 1920x1080,
encoding an iMessage / QuickTime compatible H.264 High Profile yuv420p MP4
(< 14 MB) with smooth logarithmic zooms, decoded 0.49m sub-meter orthophotos,
and zero-flicker live vehicle & dismount rollover HUD tracking.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import textwrap

CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
FFMPEG_BIN = "/opt/homebrew/bin/ffmpeg"
FFPROBE_BIN = "/opt/homebrew/bin/ffprobe"
DEFAULT_URL = "http://127.0.0.1:8791/OPFOR_Northern_Approach_March_Slider.html"
PRIMARY_OUT_MP4 = "out/wargame_reports/NTC_OPFOR_Workbench_HD_Desert_Clean_Chris_Sison.mp4"
ARTIFACT_OUT_MP4 = "out/qa_artifacts/NTC_OPFOR_Workbench_HD_Desert_Clean_Chris_Sison.mp4"
DEFAULT_STILL_PNG = "out/qa_artifacts/qa_v28_hd_desert_clean_razish_92x.png"


NODE_HD_CAPTURE = textwrap.dedent(
    r"""
    const fs = require("fs");
    const path = require("path");
    const { spawn } = require("child_process");

    const cfg = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
    const TARGET_URL = cfg.url;
    const CHROME_BIN = cfg.chromeBin;
    const CDP_PORT = cfg.cdpPort;
    const FRAME_DIR = cfg.frameDir;
    const USER_DATA_DIR = path.join(cfg.workDir, "chrome_hd_profile");
    fs.rmSync(USER_DATA_DIR, { recursive: true, force: true });
    fs.mkdirSync(USER_DATA_DIR, { recursive: true });
    fs.mkdirSync(FRAME_DIR, { recursive: true });

    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
    const lerp = (a, b, u) => a + (b - a) * u;
    const clamp01 = (u) => Math.max(0, Math.min(1, u));
    const easeInOutCubic = (u) => {
      const t = clamp01(u);
      return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    };
    const logZoom = (z0, z1, u) => Math.exp(lerp(Math.log(z0), Math.log(z1), easeInOutCubic(u)));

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
        this.consoleErrors = [];
        this.pageErrors = [];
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
            } else if (msg.method === "Runtime.exceptionThrown") {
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
      close() { try { this.ws.close(); } catch (_) {} }
    }

    (async () => {
      const chrome = spawn(CHROME_BIN, [
        "--headless",
        "--disable-gpu",
        "--no-sandbox",
        `--remote-debugging-port=${CDP_PORT}`,
        "--remote-allow-origins=*",
        `--user-data-dir=${USER_DATA_DIR}`,
        "--window-size=1920,1080",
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
          width: 1920,
          height: 1080,
          deviceScaleFactor: 1,
          mobile: false,
        });
        await client.send("Page.navigate", { url: TARGET_URL });

        let ready = false;
        for (let i = 0; i < 80; i++) {
          const ok = await client.evalJson(
            `Boolean(window.setZoom && window.setMarchMinute && window.inspectRolloverAtWorld && window.worldToScreen && window.setSoftwareCursorVisible && window.getLatestFrameVehicles && window.getLatestFrameDismounts)`
          );
          if (ok) { ready = true; break; }
          await sleep(250);
        }
        if (!ready) throw new Error("Workbench did not initialize");

        // Configure 1920x1080 HD Clean Desert + Dark Titanium UI showcase state:
        // - Dark Anodized Titanium UI components (capsules, transport pill, scalebar, callout flags, Swiss Spec-Slip)
        // - Light Mojave Desert Topographic vector background (mapStyle = "topo" + shaded relief + 2m/4m/10m contours)
        // - Zero noisy radar/UAS rings, zero artillery/weapon firing fans, zero aerial orthophoto raster blur!
        await client.evalJson(`(async () => {
          if (window.stopPlayback) window.stopPlayback();
          if (window.setUiTheme) window.setUiTheme("titanium");
          if (window.setMapStyle) window.setMapStyle("topo", { userPin: true });
          if (window.closeAllPopovers) window.closeAllPopovers();
          if (window.clearInspectorSelection) window.clearInspectorSelection(true);
          window.setOriginMode("OPORD");
          window.setEcoa("ECOA1");
          window.setBtgVariant("MECH_APC_21");
          window.setLayer("relief", true);
          window.setLayer("autoOrtho", false);
          window.setLayer("lidarVrm", false);
          window.setLayer("lidarBand", false);
          window.setLayer("uasOrbits", false);
          window.setLayer("adaEwDomes", false);
          window.setLayer("faFans", false);
          window.setLayer("c2Radars", false);
          window.setLayer("nais", false);
          window.setLayer("redPaaNais", false);
          window.setLayer("dwellHeatmap", false);
          window.setLayer("s3Seams", false);
          window.setLayer("voaGraphics", false);
          window.setLayer("entryDoors", false);
          window.setLayer("ntcBoxBounds", false);
          window.setLayer("mgrsGrid", false);
          window.setLayer("dustPlumes", false);
          window.setLayer("platoonBps", true);
          window.setLayer("gates", true);
          window.setLayer("hulls", true);
          window.setLayer("coPills", true);
          window.setLayer("phaseLines", true);
          window.setLayer("axisGuides", true);
          window.setLayer("reaVisuals", true);
          if (window.setBlueSentinels) window.setBlueSentinels(false);
          if (window.setFogOfWar) window.setFogOfWar(false);
          if (window.setIsvEdge) window.setIsvEdge(false);
          if (window.setArrivalIsochrones) window.setArrivalIsochrones(false);
          if (window.setRealisticDetail) window.setRealisticDetail(true);
          if (window.setTrailMinutes) window.setTrailMinutes(20);
          if (window.setDockState) {
            window.setDockState({ mareyOpen: false, readerOpen: false });
          }
          await new Promise(r => setTimeout(r, 350));
          return true;
        })()`);
        await sleep(500);

        // Scout exact locked target IDs for Act 1 (Barium Pass) and Act 3/4 (Razish 92x MOUT + Kornet + BTR-80A)
        const scout = await client.evalJson(`(() => {
          // 1. Find best moving vehicle crossing Barium Pass [554451, 3919539] around t=140..146
          window.setMarchMinute(142.0);
          const v142 = window.getLatestFrameVehicles() || [];
          const barCands = v142
            .filter(v => v && Number.isFinite(v.x) && Math.hypot(v.x - 554451, v.y - 3919539) <= 650 && Number(v.speedKmh || 0) > 1.5)
            .sort((a, b) => Math.hypot(a.x - 554451, a.y - 3919539) - Math.hypot(b.x - 554451, b.y - 3919539));
          const bPick = barCands[0] || v142[0];

          // 2. At t=305 (H+5:05), find the sharpest 1/211 (S05) Razish MOUT + 9-Man Trench Kornet + BTR-80A pocket!
          // Prefer S05 plt[2] (3rd Plt 1/211, inside 240 Razish 2.5D MOUT buildings at 543968, 3910251) or S05 plt[0] / S12 plt[1]
          window.setMarchMinute(305.0);
          const v305 = window.getLatestFrameVehicles() || [];
          const d305 = window.getLatestFrameDismounts() || [];
          const s05Plt2 = v305.filter(v => v && v.unitId === "S05" && Math.hypot(v.x - 543968, v.y - 3910251) < 220);
          const s05Plt0 = v305.filter(v => v && v.unitId === "S05" && Math.hypot(v.x - 544235, v.y - 3909773) < 220);
          const s12Plt1 = v305.filter(v => v && v.unitId === "S12" && Math.hypot(v.x - 543328, v.y - 3910324) < 220);

          function pickBestPair(vehGroup, anchorName) {
            let best = null;
            for (const v of vehGroup) {
              for (let di = 0; di < d305.length; di++) {
                const d = d305[di];
                if (!d || !Number.isFinite(d.x)) continue;
                // Prefer dismount squad belonging to same unitId, inside 0.49m Razish ortho
                const sameU = (d.unitId === v.unitId);
                const dist = Math.hypot(d.x - v.x, d.y - v.y);
                const inOrtho = d.x >= 542500 && d.x <= 545200 && d.y >= 3909200 && d.y <= 3911500;
                if (!inOrtho) continue;
                const score = (sameU ? 500 : 0) - Math.abs(dist - 155);
                if (!best || score > best.score) {
                  best = {
                    anchorName,
                    score,
                    dist: Math.round(dist),
                    vehUnitId: v.unitId,
                    vehIdx: v.vehIdx,
                    vx: v.x, vy: v.y,
                    dismIdx: di,
                    dismUnitId: d.unitId,
                    dx: d.x, dy: d.y,
                    midX: (v.x * 0.55 + d.x * 0.45),
                    midY: (v.y * 0.55 + d.y * 0.45),
                  };
                }
              }
            }
            return best;
          }

          const pS05_2 = pickBestPair(s05Plt2, "S05_plt2_RazishMOUT");
          const pS12_1 = pickBestPair(s12Plt1, "S12_plt1_RazishWest");
          const pS05_0 = pickBestPair(s05Plt0, "S05_plt0_RazishSouth");
          const chosen = pS05_2 || pS12_1 || pS05_0;

          return {
            bariumVeh: bPick ? { unitId: bPick.unitId, vehIdx: bPick.vehIdx, x: Math.round(bPick.x), y: Math.round(bPick.y) } : null,
            razishPair: chosen,
            allCandidates: { pS05_2, pS12_1, pS05_0 },
          };
        })()`);

        const bariumKey = scout.bariumVeh;
        const razPair = scout.razishPair;
        if (!bariumKey || !razPair) throw new Error("Failed to scout showcase targets: " + JSON.stringify(scout));

        // Pre-warm kinematics smoothly from t=95 -> t=112 in 0.35-min steps so curved sand ruts & headings are fully populated at Frame 0!
        await client.evalJson(`(() => {
          window.clearRolloverHud();
          window.setSoftwareCursorVisible(false);
          window.setPlaybackSpeed(30);
          window.setZoom(2.5, 550500, 3920500);
          for (let tm = 95.0; tm <= 112.0001; tm += 0.35) {
            window.setMarchMinute(tm);
          }
          return true;
        })()`);

        const TOTAL_FRAMES = 660; // 22.00s @ 30 FPS
        const FPS = 30.0;
        const STILL_FRAME = 474; // 15.8s deep 90x Razish MOUT + BTR-80A + Kornet frame

        // Timeline helper returning { tMin, cx, cy, z, cursorMode } for frame f in 0..659
        // Monotonic time schedule:
        //   Act 1:  0..165  (0.0s..5.5s):  t = 112.0 -> 147.0  (0.212 min/frame)
        //   Act 2: 165..345 (5.5s..11.5s): t = 147.0 -> 252.0  (0.583 min/frame -> split into 2 x 0.29 min sub-steps!)
        //   Act 3: 345..504 (11.5s..16.8s): t = 252.0 -> 305.0 (0.333 min/frame)
        //   Act 4: 504..660 (16.8s..22.0s): t = 305.0 -> 330.0 (0.160 min/frame)
        const BARIUM_X = 554451.0, BARIUM_Y = 3919539.0;
        const BASIN_X = 549500.0, BASIN_Y = 3913800.0;
        const RAZ_THROAT_X = 543950.0, RAZ_THROAT_Y = 3910250.0;
        const RAZ_DEEP_X = razPair.midX, RAZ_DEEP_Y = razPair.midY;

        let prevT = 112.0;
        let curVx = 960, curVy = 540;
        const hudLog = [];

        for (let f = 0; f < TOTAL_FRAMES; f++) {
          const sec = f / FPS;
          let tTarget, cx, cy, z;

          if (f < 165) {
            // Act 1: 0.0s -> 5.5s | Theater (2.5x) -> Barium Pass (20.0x)
            const uAct = f / 165.0;
            tTarget = lerp(112.0, 147.0, uAct);
            if (sec < 0.7) {
              z = 2.5; cx = 550500.0; cy = 3920500.0;
            } else if (sec < 3.1) {
              const uZ = (sec - 0.7) / 2.4;
              const e = easeInOutCubic(uZ);
              z = logZoom(2.5, 20.0, uZ);
              cx = lerp(550500.0, BARIUM_X, e);
              cy = lerp(3920500.0, BARIUM_Y, e);
            } else {
              z = 20.0; cx = BARIUM_X; cy = BARIUM_Y;
            }
          } else if (f < 345) {
            // Act 2: 5.5s -> 11.5s | Barium (20x) -> Barasu/Siberia Basin (6.8x) -> K1 Razish Throat (14.5x)
            const uAct = (f - 165) / 180.0;
            tTarget = lerp(147.0, 252.0, uAct);
            if (sec < 8.2) {
              const u1 = (sec - 5.5) / 2.7;
              const e = easeInOutCubic(u1);
              z = logZoom(20.0, 6.8, u1);
              cx = lerp(BARIUM_X, BASIN_X, e);
              cy = lerp(BARIUM_Y, BASIN_Y, e);
            } else {
              const u2 = (sec - 8.2) / 3.3;
              const e = easeInOutCubic(u2);
              z = logZoom(6.8, 14.5, u2);
              cx = lerp(BASIN_X, RAZ_THROAT_X, e);
              cy = lerp(BASIN_Y, RAZ_THROAT_Y, e);
            }
          } else if (f < 504) {
            // Act 3: 11.5s -> 16.8s | K1 Razish (14.5x) -> Deep 92x Razish 0.49m Ortho + 2.5D MOUT + BTR/Kornet
            const uAct = (f - 345) / 159.0;
            tTarget = lerp(252.0, 305.0, uAct);
            if (sec < 14.8) {
              const u1 = (sec - 11.5) / 3.3;
              const e = easeInOutCubic(u1);
              z = logZoom(14.5, 86.0, u1);
              cx = lerp(RAZ_THROAT_X, RAZ_DEEP_X, e);
              cy = lerp(RAZ_THROAT_Y, RAZ_DEEP_Y, e);
            } else {
              const u2 = (sec - 14.8) / 2.0;
              const e = easeInOutCubic(u2);
              z = logZoom(86.0, 92.0, u2);
              // Gentle micro-drift from carrier side toward Kornet trench side
              cx = lerp(RAZ_DEEP_X + 18, RAZ_DEEP_X - 18, e);
              cy = lerp(RAZ_DEEP_Y + 8, RAZ_DEEP_Y - 8, e);
            }
          } else {
            // Act 4: 16.8s -> 22.0s | Tactical Pullback (92x -> 28x) + 2-Stop Live Rollover Showcase
            const uAct = (f - 504) / 156.0;
            tTarget = lerp(305.0, 330.0, uAct);
            if (sec < 17.8) {
              const u1 = (sec - 16.8) / 1.0;
              const e = easeInOutCubic(u1);
              z = logZoom(92.0, 28.0, u1);
              cx = lerp(RAZ_DEEP_X - 18, RAZ_DEEP_X, e);
              cy = lerp(RAZ_DEEP_Y - 8, RAZ_DEEP_Y, e);
            } else {
              z = 28.0;
              cx = RAZ_DEEP_X;
              cy = RAZ_DEEP_Y;
            }
          }

          // Determine cursor / rollover action for this exact frame
          let cursorAction = "none";
          let cursorGlideFrac = 1.0;
          if (sec >= 3.1 && sec < 5.25) {
            cursorAction = "act1_barium";
            cursorGlideFrac = clamp01((sec - 3.1) / 0.35);
          } else if (sec >= 5.25 && sec < 5.4) {
            cursorAction = "clear";
          } else if (sec >= 17.8 && sec < 19.8) {
            cursorAction = "act4_dismount";
            cursorGlideFrac = clamp01((sec - 17.8) / 0.32);
          } else if (sec >= 19.8) {
            cursorAction = "act4_carrier";
            cursorGlideFrac = clamp01((sec - 19.8) / 0.35);
          }

          // Step simulation monotonically in <= 0.35 min sub-steps + update camera + locked rollover target
          const frameInfo = await client.evalJson(`(() => {
            const tFrom = ${prevT};
            const tTo = ${tTarget};
            const dtTotal = tTo - tFrom;
            const nSteps = Math.max(1, Math.ceil(dtTotal / 0.34));
            for (let s = 1; s <= nSteps; s++) {
              window.setMarchMinute(tFrom + (dtTotal * s) / nSteps);
            }
            if (${f} === 345) window.setLayer("faFans", false);
            window.setZoom(${z}, ${cx}, ${cy});

            const action = ${JSON.stringify(cursorAction)};
            const cv = document.getElementById("mapCanvas");
            const rect = cv.getBoundingClientRect();
            let targetPt = null;
            let lockedHud = null;

            if (action === "clear") {
              window.clearRolloverHud();
              window.setSoftwareCursorVisible(false);
            } else if (action === "act1_barium") {
              window.setSoftwareCursorVisible(true);
              const vehs = window.getLatestFrameVehicles() || [];
              const v = vehs.find(x => x && x.unitId === ${JSON.stringify(bariumKey.unitId)} && x.vehIdx === ${bariumKey.vehIdx})
                || vehs.find(x => x && Math.hypot(x.x - ${BARIUM_X}, x.y - ${BARIUM_Y}) < 400);
              if (v) {
                const sp = window.worldToScreen(v.x, v.y);
                targetPt = { sx: sp[0], sy: sp[1], vx: rect.left + sp[0], vy: rect.top + sp[1], wx: v.x, wy: v.y, preferKind: "vehicle" };
              }
            } else if (action === "act4_dismount") {
              window.setSoftwareCursorVisible(true);
              const disms = window.getLatestFrameDismounts() || [];
              const d = disms[${razPair.dismIdx}] || disms.find(x => x && x.unitId === ${JSON.stringify(razPair.dismUnitId)});
              if (d) {
                const sp = window.worldToScreen(d.x, d.y);
                targetPt = { sx: sp[0], sy: sp[1], vx: rect.left + sp[0], vy: rect.top + sp[1], wx: d.x, wy: d.y, preferKind: "dismount" };
              }
            } else if (action === "act4_carrier") {
              window.setSoftwareCursorVisible(true);
              const vehs = window.getLatestFrameVehicles() || [];
              const v = vehs.find(x => x && x.unitId === ${JSON.stringify(razPair.vehUnitId)} && x.vehIdx === ${razPair.vehIdx});
              if (v) {
                const sp = window.worldToScreen(v.x, v.y);
                targetPt = { sx: sp[0], sy: sp[1], vx: rect.left + sp[0], vy: rect.top + sp[1], wx: v.x, wy: v.y, preferKind: "vehicle" };
              }
            }
            return { targetPt };
          })()`);

          prevT = tTarget;

          // Dispatch smooth software cursor motion + lock exact target rollover once cursor arrives (zero flicker!)
          if (frameInfo && frameInfo.targetPt) {
            const tp = frameInfo.targetPt;
            const g = easeInOutCubic(cursorGlideFrac);
            if (cursorGlideFrac < 0.99) {
              curVx = lerp(curVx, tp.vx, Math.max(0.25, g));
              curVy = lerp(curVy, tp.vy, Math.max(0.25, g));
              await client.send("Input.dispatchMouseEvent", {
                type: "mouseMoved",
                x: Math.round(curVx),
                y: Math.round(curVy),
                buttons: 0,
              });
            } else {
              curVx = tp.vx;
              curVy = tp.vy;
              await client.send("Input.dispatchMouseEvent", {
                type: "mouseMoved",
                x: Math.round(curVx),
                y: Math.round(curVy),
                buttons: 0,
              });
              // Reinforce exact locked entity so adjacent hulls/squads never steal hover during the 2s hold
              const snap = await client.evalJson(`(() => {
                const r = window.inspectRolloverAtWorld(${tp.wx}, ${tp.wy}, { preferKind: ${JSON.stringify(tp.preferKind)} });
                const hud = document.getElementById("unitRolloverHud");
                const wrap = document.querySelector(".map-wrap");
                const hr = hud ? hud.getBoundingClientRect() : null;
                const wr = wrap ? wrap.getBoundingClientRect() : null;
                const clipped = (hr && wr)
                  ? (hr.left < wr.left - 2 || hr.right > wr.right + 2 || hr.top < wr.top - 2 || hr.bottom > wr.bottom + 2)
                  : true;
                return { f: ${f}, action: ${JSON.stringify(cursorAction)}, header: r ? r.header : null, phasePill: r ? r.phasePill : null, clipped };
              })()`);
              if (f === 120 || f === 555 || f === 625) hudLog.push(snap);
            }
          }

          // Capture crisp 1920x1080 JPEG frame (quality=94)
          const shot = await client.send("Page.captureScreenshot", { format: "jpeg", quality: 94 });
          const fname = path.join(FRAME_DIR, `frame_${String(f).padStart(4, "0")}.jpg`);
          fs.writeFileSync(fname, Buffer.from(shot.data, "base64"));

          // Save 1920x1080 lossless PNG still at deep Razish 92x showcase frame
          if (f === STILL_FRAME && cfg.stillPng) {
            const pngShot = await client.send("Page.captureScreenshot", { format: "png" });
            fs.mkdirSync(path.dirname(cfg.stillPng), { recursive: true });
            fs.writeFileSync(cfg.stillPng, Buffer.from(pngShot.data, "base64"));
          }
        }

        fs.writeFileSync(cfg.resultPath, JSON.stringify({
          totalFrames: TOTAL_FRAMES,
          scout,
          hudLog,
          consoleErrors: client.consoleErrors,
          pageErrors: client.pageErrors,
        }, null, 2));
      } finally {
        if (client) client.close();
        chrome.kill("SIGKILL");
      }
    })();
    """
)


def encode_hd_mp4(frame_dir: pathlib.Path, out_mp4: pathlib.Path, crf: int = 19) -> int:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        FFMPEG_BIN,
        "-y",
        "-loglevel",
        "error",
        "-framerate",
        "30",
        "-i",
        str(frame_dir / "frame_%04d.jpg"),
        "-vf",
        "scale=1920:1080:flags=lanczos:in_range=full:out_range=tv,format=yuv420p",
        "-c:v",
        "libx264",
        "-preset",
        "slow",
        "-crf",
        str(crf),
        "-maxrate",
        "4900k",
        "-bufsize",
        "9800k",
        "-pix_fmt",
        "yuv420p",
        "-color_range",
        "tv",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-profile:v",
        "high",
        "-level",
        "4.1",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    return out_mp4.stat().st_size


def probe_mp4(mp4_path: pathlib.Path) -> dict:
    cmd = [
        FFPROBE_BIN,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,codec_name,profile,pix_fmt,r_frame_rate,avg_frame_rate,nb_frames:format=duration,size,bit_rate",
        "-of",
        "json",
        str(mp4_path),
    ]
    out = subprocess.check_output(cmd, text=True)
    return json.loads(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="Record 1920x1080 30-FPS HD iMessage Showcase MP4.")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--out", default=PRIMARY_OUT_MP4)
    parser.add_argument("--artifact-copy", default=ARTIFACT_OUT_MP4)
    parser.add_argument("--still-png", default=DEFAULT_STILL_PNG)
    parser.add_argument("--cdp-port", type=int, default=9368)
    args = parser.parse_args()

    work_dir = pathlib.Path(tempfile.mkdtemp(prefix="hd_imessage_showcase_"))
    try:
        frame_dir = work_dir / "frames"
        js_path = work_dir / "hd_capture.js"
        cfg_path = work_dir / "config.json"
        res_path = work_dir / "result.json"

        js_path.write_text(NODE_HD_CAPTURE, encoding="utf-8")
        cfg_path.write_text(
            json.dumps(
                {
                    "url": args.url,
                    "chromeBin": CHROME_BIN,
                    "cdpPort": args.cdp_port,
                    "workDir": str(work_dir),
                    "frameDir": str(frame_dir),
                    "resultPath": str(res_path),
                    "stillPng": args.still_png,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        subprocess.run(["node", str(js_path), str(cfg_path)], check=True)
        capture_meta = json.loads(res_path.read_text(encoding="utf-8"))

        out_mp4 = pathlib.Path(args.out)
        crf_used = 19
        size_bytes = encode_hd_mp4(frame_dir, out_mp4, crf=crf_used)
        for next_crf in (21, 23, 25):
            if size_bytes <= 13_500_000:
                break
            crf_used = next_crf
            size_bytes = encode_hd_mp4(frame_dir, out_mp4, crf=crf_used)

        if args.artifact_copy:
            art_mp4 = pathlib.Path(args.artifact_copy)
            art_mp4.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(out_mp4, art_mp4)

        ff_meta = probe_mp4(out_mp4)
        print(
            json.dumps(
                {
                    "primary_mp4": str(out_mp4),
                    "artifact_mp4": args.artifact_copy,
                    "still_png": args.still_png,
                    "crf_used": crf_used,
                    "size_bytes": size_bytes,
                    "size_mb": round(size_bytes / (1024 * 1024), 2),
                    "ffprobe": ff_meta,
                    "capture": capture_meta,
                },
                indent=2,
            )
        )
        return 0
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
