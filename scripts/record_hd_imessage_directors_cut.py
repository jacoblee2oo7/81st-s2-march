#!/usr/bin/env python3
"""4K-Retina Virtual-Camera 1920x1080 30-FPS Director's Cut Showcase Recorder.

Captures a calm, unhurried 900-frame (30.0s @ 30.0 FPS) 5-Act walkthrough of the
v28 OPFOR Northern Approach March Workbench (Dark Anodized Titanium UI over
Clean Mojave Desert Topographic Vector Relief, zero radar/fire-fan/ortho clutter):
  - Act 1 (0.0s - 7.5s):  Desert Theater -> 1.85x Retina Lens Zoom onto Top-Left
                          12-COA & 4-BTG Variant Popover (live map shifting beside it).
  - Act 2 (7.5s - 15.0s): Map dive to 66x Barium Pass (18x BTR-80A 8x8 hulls) ->
                          1.85x Retina Lens Zoom onto Bottom Transport Pill &
                          Dark Titanium Speed Menu clicking `2x Tactical`.
  - Act 3 (15.0s - 22.5s): Unhurried 68x canyon pass tracking of BTR-80A convoy at
                          slowed convoy pace + 3.8s `DEFILE SQUEEZE` Swiss Spec-Slip
                          hold -> smooth glide across Siberia toward K1 Razish.
  - Act 4 (22.5s - 26.5s): Unhurried 86x 2x-speed close-up over 2.5D Razish MOUT
                          compounds, AT ditches, 9-man trenches & hull-down BTR-80As.
  - Act 5 (26.5s - 30.0s): Calm 28x tactical pullback + 2.7s steady Swiss Spec-Slip
                          hold on hull-down BTR-80A CBP IV-3 & forward dismount belt.

Sharded across 4 parallel Chrome CDP workers (deviceScaleFactor=2, lossless
compositor sub-viewport scaling -> exact 1920x1080 frames) and encoded to an
iMessage / QuickTime ready H.264 High Profile yuv420p MP4 (< 14 MB).
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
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
PRIMARY_OUT_MP4 = "out/wargame_reports/NTC_OPFOR_Workbench_HD_Directors_Cut_Chris_Sison.mp4"
ARTIFACT_OUT_MP4 = "out/qa_artifacts/NTC_OPFOR_Workbench_HD_Directors_Cut_Chris_Sison.mp4"
DEFAULT_STILL_PNG = "out/qa_artifacts/qa_v28_directors_cut_barium_2x_closeup.png"


NODE_SHARD_WORKER = textwrap.dedent(
    r"""
    const fs = require("fs");
    const path = require("path");
    const { spawn } = require("child_process");

    const cfg = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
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
        await sleep(150);
      }
      throw new Error("Timed out waiting for Chrome CDP on port " + port);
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

    // Pure deterministic frame planner for f in 0..899 (30.00s @ 30.0 FPS)
    function planFrame(f, scout) {
      const FPS = 30.0;
      const sec = f / FPS;

      // Key world coordinates
      const TH_X = 549600.0, TH_Y = 3915000.0;
      // Shift map center slightly west in world coords (= shifts corridors right on screen!) so active OPFOR columns & Razish/Whale appear cleanly in x=420..1160 right beside #popScenario!
      const POP_MAP_X = 537500.0, POP_MAP_Y = 3914500.0;
      // Barium Pass canyon convoy (S05/S06/S07 18x BTR-80A hulls at t=103.8..105.0)
      const BAR_X = 554418.0, BAR_Y = 3919665.0;
      // During Act 2 bottom-pill lens zoom (y=480..1080), shift map cy slightly north so canyon convoy renders at screen y ~ 650 (right above #popSpeedMenu!)
      const BAR_PILL_X = 554365.0, BAR_PILL_Y = 3919825.0;
      const BAR_THROAT_X = 554442.0, BAR_THROAT_Y = 3919565.0;
      const BASIN_X = 548800.0, BASIN_Y = 3913400.0;
      const RAZ_X = scout.razishPair.midX, RAZ_Y = scout.razishPair.midY;

      let tMin = 94.0;
      let cx = TH_X, cy = TH_Y, z = 2.05;
      let clipW = 1920.0, clipX = 0.0, clipY = 0.0;

      let ecoa = "ECOA1";
      let variant = "MECH_APC_21";
      let popScenarioOpen = false;
      let speedMenuOpen = false;
      let speedVal = 30;
      let uiTargetSel = null;
      let clickPulse = 0.0;
      let worldHover = null; // { kind: "barium_veh" | "razish_carrier", glide: 0..1 }

      if (sec < 7.5) {
        // ==================== ACT 1 (0.0s - 7.5s): THEATER -> 12-COA & 4-BTG POPOVER CLOSE-UP ====================
        // Gentle slow advance t = 94.0 -> 101.5 across 7.5s
        tMin = lerp(94.0, 101.5, sec / 7.5);

        if (sec < 1.15) {
          clipW = 1920.0; clipX = 0.0; clipY = 0.0;
          cx = TH_X; cy = TH_Y; z = 2.05;
        } else if (sec < 2.05) {
          const u = easeInOutCubic((sec - 1.15) / 0.90);
          clipW = lerp(1920.0, 1160.0, u);
          clipX = 0.0; clipY = 0.0;
          cx = lerp(TH_X, POP_MAP_X, u);
          cy = lerp(TH_Y, POP_MAP_Y, u);
          z = lerp(2.05, 1.58, u);
          uiTargetSel = "#btnPopScenario";
        } else if (sec < 6.45) {
          clipW = 1160.0; clipX = 0.0; clipY = 0.0;
          cx = POP_MAP_X; cy = POP_MAP_Y; z = 1.58;
          popScenarioOpen = true;

          if (sec < 2.85) {
            uiTargetSel = sec < 2.35 ? "#btnPopScenario" : '[data-corridor="ECOA2"]';
            if (sec < 2.32) clickPulse = 1.0 - clamp01((sec - 2.05) / 0.27);
          } else if (sec < 3.55) {
            ecoa = "ECOA2"; // Southern K4 Whale (Area)
            uiTargetSel = sec < 3.15 ? '[data-corridor="ECOA2"]' : '[data-posture="MOBILE"]';
            if (sec < 3.12) clickPulse = 1.0 - clamp01((sec - 2.85) / 0.27);
          } else if (sec < 4.35) {
            ecoa = "ECOA2_MOB"; // Southern K4 Whale (Mobile Defense)
            uiTargetSel = sec < 3.85 ? '[data-posture="MOBILE"]' : '[data-variant="TANK_24"]';
            if (sec < 3.82) clickPulse = 1.0 - clamp01((sec - 3.55) / 0.27);
          } else if (sec < 5.15) {
            ecoa = "ECOA2_MOB";
            variant = "TANK_24"; // 24th Tank BTG (T-90M)
            uiTargetSel = sec < 4.65 ? '[data-variant="TANK_24"]' : '[data-variant="MECH_IFV_111"]';
            if (sec < 4.62) clickPulse = 1.0 - clamp01((sec - 4.35) / 0.27);
          } else if (sec < 5.85) {
            ecoa = "ECOA2_MOB";
            variant = "MECH_IFV_111"; // 111th Mech IFV (BMP-3M)
            uiTargetSel = sec < 5.45 ? '[data-variant="MECH_IFV_111"]' : '[data-corridor="ECOA1"]';
            if (sec < 5.42) clickPulse = 1.0 - clamp01((sec - 5.15) / 0.27);
          } else {
            ecoa = "ECOA1"; // Return cleanly to COA 1A Central Razish + 21st APC
            variant = "MECH_APC_21";
            uiTargetSel = '[data-corridor="ECOA1"]';
            if (sec < 6.12) clickPulse = 1.0 - clamp01((sec - 5.85) / 0.27);
          }
        } else {
          // 6.45s - 7.50s: Close popover & smoothly widen virtual lens back to 1920x1080
          popScenarioOpen = false;
          const u = easeInOutCubic((sec - 6.45) / 1.05);
          clipW = lerp(1160.0, 1920.0, u);
          clipX = 0.0; clipY = 0.0;
          cx = lerp(POP_MAP_X, TH_X, u);
          cy = lerp(POP_MAP_Y, TH_Y, u);
          z = lerp(1.58, 2.05, u);
        }

      } else if (sec < 15.0) {
        // ==================== ACT 2 (7.5s - 15.0s): DIVE TO 64x BARIUM PASS -> 2x SPEED PILL CLOSE-UP ====================
        if (sec < 10.2) {
          // 7.5s - 10.2s: Calm 2.7s logarithmic dive from 2.05x theater -> 64x Barium Pass armored convoy
          const u = (sec - 7.5) / 2.7;
          const e = easeInOutCubic(u);
          z = logZoom(2.05, 64.0, u);
          cx = lerp(TH_X, BAR_X, e);
          cy = lerp(TH_Y, BAR_Y, e);
          tMin = lerp(101.5, 103.85, e);
          speedVal = 30;
        } else if (sec < 11.15) {
          // 10.2s - 11.15s: Smooth 1.85x Retina lens push-in onto bottom Transport Pill + Barium Pass BTR-80A hulls right above it!
          const u = easeInOutCubic((sec - 10.2) / 0.95);
          clipW = lerp(1920.0, 1040.0, u);
          const clipH = clipW * (1080.0 / 1920.0);
          clipX = lerp(0.0, (1920.0 - 1040.0) * 0.5, u);
          clipY = lerp(0.0, 1080.0 - clipH, u);
          z = 64.0;
          cx = lerp(BAR_X, BAR_PILL_X, u);
          cy = lerp(BAR_Y, BAR_PILL_Y, u);
          tMin = lerp(103.85, 104.12, (sec - 10.2) / 0.95);
          speedVal = 30;
          uiTargetSel = "#btnSpeedPill";
        } else if (sec < 14.05) {
          // 11.15s - 14.05s: Held at 1.85x Retina magnification: open 30x menu -> click 2x Tactical -> watch convoy slow smoothly!
          clipW = 1040.0;
          const clipH = clipW * (1080.0 / 1920.0);
          clipX = (1920.0 - 1040.0) * 0.5;
          clipY = 1080.0 - clipH;
          z = 64.0;
          cx = BAR_PILL_X; cy = BAR_PILL_Y;

          if (sec < 12.75) {
            speedMenuOpen = true;
            speedVal = 30;
            tMin = lerp(104.12, 104.42, (sec - 11.15) / 1.60); // Still 30x pace before click
            uiTargetSel = sec < 11.65 ? "#btnSpeedPill" : '[data-speed-opt="2"]';
            if (sec < 11.42) clickPulse = 1.0 - clamp01((sec - 11.15) / 0.27);
          } else {
            // 12.75s: Clicked `2x Tactical`! Menu closes at 13.05s; vehicles immediately drop to calm slowed convoy crawl!
            speedVal = 2;
            speedMenuOpen = (sec < 13.02);
            tMin = lerp(104.42, 104.53, (sec - 12.75) / 1.30); // Slowed ~5x/2x crawl (~16 px/sec hull glide!)
            uiTargetSel = sec < 13.15 ? (speedMenuOpen ? '[data-speed-opt="2"]' : "#btnSpeedPill") : null;
            if (sec < 13.02) clickPulse = 1.0 - clamp01((sec - 12.75) / 0.27);
          }
        } else {
          // 14.05s - 15.00s: Widen virtual lens smoothly back to full 1920x1080 while staying at 66x inside Barium Pass
          const u = easeInOutCubic((sec - 14.05) / 0.95);
          clipW = lerp(1040.0, 1920.0, u);
          const clipH = clipW * (1080.0 / 1920.0);
          clipX = lerp((1920.0 - 1040.0) * 0.5, 0.0, u);
          clipY = lerp(1080.0 - (1040.0 * 1080.0 / 1920.0), 0.0, u);
          z = lerp(64.0, 68.0, u);
          cx = lerp(BAR_PILL_X, BAR_THROAT_X, u);
          cy = lerp(BAR_PILL_Y, BAR_THROAT_Y, u);
          speedVal = 2;
          tMin = lerp(104.53, 104.61, (sec - 14.05) / 0.95);
        }

      } else if (sec < 22.5) {
        // ==================== ACT 3 (15.0s - 22.5s): SLOWED 68x PASS TRACKING & SPEC-SLIP -> GLIDE TO RAZISH ====================
        speedVal = 2;
        if (sec < 19.4) {
          // 4.4s unhurried 68x tracking of 18x BTR-80A hulls steering single-file through Barium Pass throat!
          const u = (sec - 15.0) / 4.4;
          z = 68.0;
          cx = lerp(BAR_THROAT_X, BAR_THROAT_X + 18.0, u);
          cy = lerp(BAR_THROAT_Y, BAR_THROAT_Y - 42.0, u);
          tMin = lerp(104.61, 105.02, u); // ~18 px/sec silky single-file convoy motion!
          if (sec >= 15.35 && sec < 19.15) {
            worldHover = { kind: "barium_veh", glide: clamp01((sec - 15.35) / 0.40) };
          }
        } else {
          // 19.4s - 22.5s: Calm 3.1s corridor pullback & glide from Barium Pass across Siberia into K1 Razish approach
          speedVal = 30;
          const u = (sec - 19.4) / 3.1;
          const e = easeInOutCubic(u);
          z = logZoom(68.0, 11.5, u);
          cx = lerp(BAR_THROAT_X + 18.0, BASIN_X * 0.35 + RAZ_X * 0.65, e);
          cy = lerp(BAR_THROAT_Y - 42.0, BASIN_Y * 0.35 + RAZ_Y * 0.65, e);
          tMin = lerp(105.02, 248.0, e);
        }

      } else {
        // ==================== ACT 4 & 5 (22.5s - 30.0s): 86x RAZISH 2.5D MOUT @ 2x -> 28x SWISS SPEC-SLIP ====================
        if (sec < 24.4) {
          speedVal = 10;
          const u = (sec - 22.5) / 1.9;
          const e = easeInOutCubic(u);
          z = logZoom(11.5, 86.0, u);
          cx = lerp(BASIN_X * 0.35 + RAZ_X * 0.65, RAZ_X + 14.0, e);
          cy = lerp(BASIN_Y * 0.35 + RAZ_Y * 0.65, RAZ_Y + 6.0, e);
          tMin = lerp(248.0, 305.0, e);
        } else if (sec < 26.5) {
          // 2.1s calm 2x real-time drift over 2.5D Razish MOUT buildings, trenches & hull-down BTR-80As
          speedVal = 2;
          const u = (sec - 24.4) / 2.1;
          const e = easeInOutCubic(u);
          z = 86.0;
          cx = lerp(RAZ_X + 14.0, RAZ_X - 14.0, e);
          cy = lerp(RAZ_Y + 6.0, RAZ_Y - 6.0, e);
          tMin = lerp(305.0, 305.07, u); // True 2x real-time!
        } else if (sec < 27.45) {
          speedVal = 2;
          const u = (sec - 26.5) / 0.95;
          const e = easeInOutCubic(u);
          z = logZoom(86.0, 28.0, u);
          cx = lerp(RAZ_X - 14.0, RAZ_X, e);
          cy = lerp(RAZ_Y - 6.0, RAZ_Y, e);
          tMin = lerp(305.07, 305.10, u);
        } else {
          // 27.45s - 30.00s: Steady 2.55s dark Titanium Swiss Spec-Slip hold on hull-down BTR-80A CBP IV-3
          speedVal = 2;
          z = 28.0;
          cx = RAZ_X; cy = RAZ_Y;
          tMin = lerp(305.10, 305.19, (sec - 27.45) / 2.55);
          worldHover = { kind: "razish_carrier", glide: clamp01((sec - 27.45) / 0.38) };
        }
      }

      const clipH = clipW * (1080.0 / 1920.0);
      clipX = Math.max(0.0, Math.min(1920.0 - clipW, clipX));
      clipY = Math.max(0.0, Math.min(1080.0 - clipH, clipY));

      return {
        f, sec, tMin, cx, cy, z,
        clip: { x: clipX, y: clipY, width: clipW, height: clipH, scale: 960.0 / clipW },
        ecoa, variant, popScenarioOpen, speedMenuOpen, speedVal,
        uiTargetSel, clickPulse, worldHover,
      };
    }

    (async () => {
      const userDataDir = path.join(cfg.workDir, `chrome_profile_${cfg.shardIdx}`);
      fs.rmSync(userDataDir, { recursive: true, force: true });
      fs.mkdirSync(userDataDir, { recursive: true });
      fs.mkdirSync(cfg.frameDir, { recursive: true });

      const chrome = spawn(cfg.chromeBin, [
        "--headless",
        "--disable-gpu",
        "--no-sandbox",
        `--remote-debugging-port=${cfg.cdpPort}`,
        "--remote-allow-origins=*",
        `--user-data-dir=${userDataDir}`,
        "--window-size=1920,1080",
        "about:blank",
      ], { stdio: ["ignore", "pipe", "pipe"] });
      chrome.stdout.on("data", () => {});
      chrome.stderr.on("data", () => {});

      let client;
      try {
        const pageTarget = await waitForCdp(cfg.cdpPort);
        client = new CdpClient(pageTarget.webSocketDebuggerUrl);
        await client.connect();
        await client.send("Page.enable");
        await client.send("Runtime.enable");
        // True 4K Retina 3840x2160 backing store (deviceScaleFactor = 2) for lossless 1.85x UI & terrain close-ups!
        await client.send("Emulation.setDeviceMetricsOverride", {
          width: 1920,
          height: 1080,
          deviceScaleFactor: 2,
          mobile: false,
        });
        await client.send("Page.navigate", { url: cfg.url });

        let ready = false;
        for (let i = 0; i < 80; i++) {
          const ok = await client.evalJson(
            `Boolean(window.setZoom && window.setMarchMinute && window.setMapStyle && window.setSpeedMenuOpen && window.inspectRolloverAtWorld && window.getLatestFrameVehicles)`
          );
          if (ok) { ready = true; break; }
          await sleep(200);
        }
        if (!ready) throw new Error("Workbench did not initialize in shard " + cfg.shardIdx);

        // Configure Clean Mojave Desert Topographic vector background + Dark Anodized Titanium UI + High-Z Demo Cursor Overlay
        await client.evalJson(`(async () => {
          if (window.stopPlayback) window.stopPlayback();
          window.setUiTheme("titanium");
          window.setMapStyle("topo", { userPin: true });
          window.closeAllPopovers();
          if (window.clearInspectorSelection) window.clearInspectorSelection(true);
          window.setOriginMode("OPORD");
          window.setEcoa("ECOA1");
          window.setBtgVariant("MECH_APC_21");

          const offLayers = [
            "autoOrtho", "lidarVrm", "lidarBand", "uasOrbits", "adaEwDomes", "faFans",
            "c2Radars", "nais", "redPaaNais", "dwellHeatmap", "s3Seams", "voaGraphics",
            "entryDoors", "ntcBoxBounds", "mgrsGrid", "dustPlumes"
          ];
          offLayers.forEach(k => window.setLayer(k, false));
          const onLayers = ["relief", "platoonBps", "gates", "hulls", "coPills", "phaseLines", "axisGuides", "reaVisuals"];
          onLayers.forEach(k => window.setLayer(k, true));
          if (window.setBlueSentinels) window.setBlueSentinels(false);
          if (window.setFogOfWar) window.setFogOfWar(false);
          if (window.setIsvEdge) window.setIsvEdge(false);
          if (window.setArrivalIsochrones) window.setArrivalIsochrones(false);
          if (window.setRealisticDetail) window.setRealisticDetail(true);
          if (window.setTrailMinutes) window.setTrailMinutes(18);
          if (window.setDockState) window.setDockState({ mareyOpen: false, readerOpen: false });
          window.setSoftwareCursorVisible(false);

          // Set Play button to active live-playback look & suppress setup toasts
          const bp = document.getElementById("btnPlay");
          if (bp) { bp.textContent = "❚❚ Pause"; bp.classList.add("playing"); }
          const tst = document.getElementById("toast");
          if (tst) { tst.classList.remove("show"); tst.style.display = "none"; }

          // Inject crisp high-z-index vector pointer + click ripple so UI popover clicks are 100% visible!
          let cur = document.getElementById("demoCursorOverlay");
          if (!cur) {
            cur = document.createElement("div");
            cur.id = "demoCursorOverlay";
            cur.style.cssText = "position:fixed;left:0;top:0;width:0;height:0;z-index:99999;pointer-events:none;display:none;";
            cur.innerHTML =
              '<div id="demoClickRing" style="position:absolute;left:-14px;top:-14px;width:28px;height:28px;border-radius:50%;border:2.2px solid #e04f16;opacity:0;transform:scale(0.5);"></div>' +
              '<svg width="24" height="24" viewBox="0 0 24 24" preserveAspectRatio="xMidYMid meet" style="position:absolute;left:-2px;top:-2px;filter:drop-shadow(0 2px 4px rgba(0,0,0,0.55));">' +
                '<path d="M3 2L10.2 20.2L13.1 13.4L19.8 10.6L3 2Z" fill="#141413" stroke="#ffffff" stroke-width="1.8" stroke-linejoin="round"/>' +
              '</svg>';
            document.body.appendChild(cur);
          }
          await new Promise(r => setTimeout(r, 200));
          return true;
        })()`);

        const scout = cfg.scout;
        const firstPlan = planFrame(cfg.startFrame, scout);

        // Pre-warm vehicle kinematics & sand ruts smoothly over [tMin - 14 .. tMin]
        const warmStartT = Math.max(-85.0, firstPlan.tMin - 14.0);
        await client.evalJson(`(() => {
          window.setEcoa(${JSON.stringify(firstPlan.ecoa)});
          window.setBtgVariant(${JSON.stringify(firstPlan.variant)});
          window.setPlaybackSpeed(${firstPlan.speedVal});
          for (let tm = ${warmStartT}; tm <= ${firstPlan.tMin}; tm += 0.34) {
            window.setMarchMinute(tm);
          }
          window.setMarchMinute(${firstPlan.tMin});
          return true;
        })()`);

        let prevT = firstPlan.tMin;
        let prevEcoa = firstPlan.ecoa;
        let prevVar = firstPlan.variant;
        let prevSpeed = firstPlan.speedVal;
        let curX = 320, curY = 180;
        let curInit = false;
        const hudLog = [];

        for (let f = cfg.startFrame; f <= cfg.endFrame; f++) {
          const P = planFrame(f, scout);

          const domRes = await client.evalJson(`(() => {
            if (${JSON.stringify(P.ecoa)} !== ${JSON.stringify(prevEcoa)}) {
              window.setEcoa(${JSON.stringify(P.ecoa)});
            }
            if (${JSON.stringify(P.variant)} !== ${JSON.stringify(prevVar)}) {
              window.setBtgVariant(${JSON.stringify(P.variant)});
            }
            if (${P.speedVal} !== ${prevSpeed}) {
              window.setPlaybackSpeed(${P.speedVal});
            }

            // Keep Play button visually in active live-playback mode
            const bp = document.getElementById("btnPlay");
            if (bp && !bp.classList.contains("playing")) {
              bp.textContent = "❚❚ Pause";
              bp.classList.add("playing");
            }

            // Popover states
            const popScen = document.getElementById("popScenario");
            const isScenOpen = popScen && popScen.classList.contains("open");
            if (${P.popScenarioOpen} && !isScenOpen) window.openPopover("popScenario");
            else if (!${P.popScenarioOpen} && isScenOpen) window.closeAllPopovers(true);

            const popSpd = document.getElementById("popSpeedMenu");
            const isSpdOpen = popSpd && popSpd.classList.contains("open");
            if (${P.speedMenuOpen} !== Boolean(isSpdOpen)) window.setSpeedMenuOpen(${P.speedMenuOpen});

            // Monotonic <= 0.34-min sub-steps
            const tFrom = ${prevT};
            const tTo = ${P.tMin};
            const dt = tTo - tFrom;
            if (Math.abs(dt) > 1e-6) {
              const nSteps = Math.max(1, Math.ceil(Math.abs(dt) / 0.34));
              for (let s = 1; s <= nSteps; s++) {
                window.setMarchMinute(tFrom + (dt * s) / nSteps);
              }
            } else {
              window.setMarchMinute(tTo);
            }
            window.setZoom(${P.z}, ${P.cx}, ${P.cy});

            // Clear hover highlight classes
            document.querySelectorAll(".speed-opt.is-hover").forEach(el => el.classList.remove("is-hover"));

            // Resolve cursor target (DOM button OR moving/deployed world vehicle)
            let target = null;
            const uiSel = ${JSON.stringify(P.uiTargetSel)};
            const wHover = ${JSON.stringify(P.worldHover)};

            if (uiSel) {
              window.clearRolloverHud();
              const el = document.querySelector(uiSel);
              if (el) {
                if (el.classList.contains("speed-opt")) el.classList.add("is-hover");
                const r = el.getBoundingClientRect();
                target = { x: r.left + r.width * 0.52, y: r.top + r.height * 0.54, mode: "ui" };
              }
            } else if (wHover) {
              const cv = document.getElementById("mapCanvas");
              const rect = cv.getBoundingClientRect();
              const vehs = window.getLatestFrameVehicles() || [];
              let v = null;
              if (wHover.kind === "barium_veh") {
                v = vehs.find(x => x && x.unitId === ${JSON.stringify(scout.bariumVeh.unitId)} && x.vehIdx === ${scout.bariumVeh.vehIdx})
                  || vehs.find(x => x && Math.hypot(x.x - 554442, x.y - 3919565) < 180);
              } else if (wHover.kind === "razish_carrier") {
                v = vehs.find(x => x && x.unitId === ${JSON.stringify(scout.razishPair.vehUnitId)} && x.vehIdx === ${scout.razishPair.vehIdx});
              }
              if (v) {
                const sp = window.worldToScreen(v.x, v.y);
                target = { x: rect.left + sp[0], y: rect.top + sp[1], wx: v.x, wy: v.y, mode: "world", glide: wHover.glide };
              }
            } else {
              window.clearRolloverHud();
            }
            return { target };
          })()`);

          prevT = P.tMin;
          prevEcoa = P.ecoa;
          prevVar = P.variant;
          prevSpeed = P.speedVal;

          // Update smooth high-z-index vector cursor & rollover HUD
          if (domRes && domRes.target) {
            const tgt = domRes.target;
            if (!curInit) { curX = tgt.x - 36; curY = tgt.y + 28; curInit = true; }
            const alpha = tgt.mode === "world" ? Math.max(0.28, easeInOutCubic(tgt.glide)) : 0.34;
            curX = lerp(curX, tgt.x, alpha);
            curY = lerp(curY, tgt.y, alpha);

            const snap = await client.evalJson(`(() => {
              const cur = document.getElementById("demoCursorOverlay");
              const ring = document.getElementById("demoClickRing");
              if (cur) {
                cur.style.display = "block";
                cur.style.transform = "translate3d(${curX.toFixed(1)}px, ${curY.toFixed(1)}px, 0)";
              }
              if (ring) {
                const cp = ${P.clickPulse.toFixed(3)};
                if (cp > 0.02) {
                  ring.style.opacity = String(Math.min(1, cp * 1.15));
                  ring.style.transform = "scale(" + (1.45 - 0.85 * cp).toFixed(2) + ")";
                } else {
                  ring.style.opacity = "0";
                }
              }
              if (${JSON.stringify(tgt.mode)} === "world" && ${tgt.glide || 0} >= 0.85) {
                const r = window.inspectRolloverAtWorld(${tgt.wx || 0}, ${tgt.wy || 0}, { preferKind: "vehicle" });
                const hud = document.getElementById("unitRolloverHud");
                const wrap = document.querySelector(".map-wrap");
                const hr = hud ? hud.getBoundingClientRect() : null;
                const wr = wrap ? wrap.getBoundingClientRect() : null;
                const clipped = (hr && wr)
                  ? (hr.left < wr.left - 2 || hr.right > wr.right + 2 || hr.top < wr.top - 2 || hr.bottom > wr.bottom + 2)
                  : true;
                return { header: r ? r.header : null, phasePill: r ? r.phasePill : null, clipped };
              }
              return null;
            })()`);
            if (snap && (f === 510 || f === 860)) hudLog.push(Object.assign({ f }, snap));
          } else {
            curInit = false;
            await client.evalJson(`(() => {
              const cur = document.getElementById("demoCursorOverlay");
              if (cur) cur.style.display = "none";
              return true;
            })()`);
          }

          const shot = await client.send("Page.captureScreenshot", {
            format: "jpeg",
            quality: 93,
            clip: P.clip,
          });
          const fname = path.join(cfg.frameDir, `frame_${String(f).padStart(4, "0")}.jpg`);
          fs.writeFileSync(fname, Buffer.from(shot.data, "base64"));

          if (cfg.stillFrames && cfg.stillFrames[String(f)]) {
            const pngShot = await client.send("Page.captureScreenshot", {
              format: "png",
              clip: P.clip,
            });
            const outPng = cfg.stillFrames[String(f)];
            fs.mkdirSync(path.dirname(outPng), { recursive: true });
            fs.writeFileSync(outPng, Buffer.from(pngShot.data, "base64"));
          }
        }

        fs.writeFileSync(cfg.resultPath, JSON.stringify({
          shardIdx: cfg.shardIdx,
          startFrame: cfg.startFrame,
          endFrame: cfg.endFrame,
          hudLog,
          consoleErrors: client.consoleErrors,
          pageErrors: client.pageErrors,
        }, null, 2));
      } finally {
        if (client) client.close();
        chrome.kill("SIGKILL");
        process.exit(0);
      }
    })();
    """
)


NODE_SCOUT = textwrap.dedent(
    r"""
    const fs = require("fs");
    const path = require("path");
    const { spawn } = require("child_process");
    const cfg = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

    (async () => {
      const prof = path.join(cfg.workDir, "chrome_scout");
      fs.mkdirSync(prof, { recursive: true });
      const ch = spawn(cfg.chromeBin, [
        "--headless", "--disable-gpu", "--no-sandbox",
        `--remote-debugging-port=${cfg.cdpPort}`, "--remote-allow-origins=*",
        `--user-data-dir=${prof}`, "--window-size=1920,1080", "about:blank"
      ]);
      try {
        let page = null;
        for (let i = 0; i < 50; i++) {
          try {
            const r = await fetch(`http://127.0.0.1:${cfg.cdpPort}/json/list`);
            if (r.ok) { const l = await r.json(); page = l.find(t => t.type === "page" && t.webSocketDebuggerUrl); if (page) break; }
          } catch (_) {}
          await sleep(150);
        }
        const ws = new WebSocket(page.webSocketDebuggerUrl);
        let id = 0; const pend = new Map();
        await new Promise((res, rej) => {
          ws.addEventListener("open", res); ws.addEventListener("error", rej);
          ws.addEventListener("message", ev => { const m = JSON.parse(ev.data); if (m.id && pend.has(m.id)) { const p = pend.get(m.id); pend.delete(m.id); m.error ? p.rej(new Error(JSON.stringify(m.error))) : p.res(m.result); } });
        });
        const send = (method, params = {}) => new Promise((res, rej) => { const k = ++id; pend.set(k, { res, rej }); ws.send(JSON.stringify({ id: k, method, params })); });
        await send("Page.enable"); await send("Runtime.enable");
        await send("Page.navigate", { url: cfg.url });
        for (let i = 0; i < 60; i++) {
          const r = await send("Runtime.evaluate", { expression: "Boolean(window.getLatestFrameVehicles && window.getLatestFrameDismounts)", returnByValue: true });
          if (r.result && r.result.value) break;
          await sleep(150);
        }
        const res = await send("Runtime.evaluate", {
          expression: `(() => {
            window.setOriginMode("OPORD"); window.setEcoa("ECOA1"); window.setBtgVariant("MECH_APC_21");
            // 1. Pick lead/mid BTR-80A inside Barium Pass throat at t=104.75
            window.setMarchMinute(104.75);
            const v104 = window.getLatestFrameVehicles() || [];
            const barCands = v104
              .filter(v => v && Number.isFinite(v.x) && Math.hypot(v.x - 554442, v.y - 3919565) <= 130 && Number(v.speedKmh || 0) > 2.0)
              .sort((a, b) => Math.hypot(a.x - 554442, a.y - 3919565) - Math.hypot(b.x - 554442, b.y - 3919565));
            const bPick = barCands[0] || v104.find(v => v && /^S0[567]$/.test(v.unitId)) || v104[0];

            // 2. Pick sharpest S05 Razish MOUT + BTR-80A + 9-Man Trench pocket at t=305.0
            window.setMarchMinute(305.0);
            const v305 = window.getLatestFrameVehicles() || [];
            const d305 = window.getLatestFrameDismounts() || [];
            const s05Plt2 = v305.filter(v => v && v.unitId === "S05" && Math.hypot(v.x - 543968, v.y - 3910251) < 220);
            let best = null;
            for (const v of s05Plt2) {
              for (let di = 0; di < d305.length; di++) {
                const d = d305[di];
                if (!d || !Number.isFinite(d.x)) continue;
                const dist = Math.hypot(d.x - v.x, d.y - v.y);
                const score = (d.unitId === v.unitId ? 500 : 0) - Math.abs(dist - 155);
                if (!best || score > best.score) {
                  best = {
                    vehUnitId: v.unitId, vehIdx: v.vehIdx, vx: v.x, vy: v.y,
                    dismIdx: di, dismUnitId: d.unitId, dx: d.x, dy: d.y,
                    midX: v.x * 0.55 + d.x * 0.45, midY: v.y * 0.55 + d.y * 0.45,
                  };
                }
              }
            }
            return {
              bariumVeh: { unitId: bPick.unitId, vehIdx: bPick.vehIdx, x: Math.round(bPick.x), y: Math.round(bPick.y) },
              razishPair: best,
            };
          })()`,
          returnByValue: true,
        });
        fs.writeFileSync(cfg.scoutPath, JSON.stringify(res.result.value, null, 2));
        ws.close();
      } finally {
        ch.kill("SIGKILL");
        process.exit(0);
      }
    })();
    """
)


def encode_hd_mp4(frame_dir: pathlib.Path, out_mp4: pathlib.Path, crf: int = 20) -> int:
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
        "3550k",
        "-bufsize",
        "7100k",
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
    return json.loads(subprocess.check_output(cmd, text=True))


def main() -> int:
    parser = argparse.ArgumentParser(description="Record 4K-Retina 1080p 30s Director's Cut MP4.")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--out", default=PRIMARY_OUT_MP4)
    parser.add_argument("--artifact-copy", default=ARTIFACT_OUT_MP4)
    parser.add_argument("--still-png", default=DEFAULT_STILL_PNG)
    parser.add_argument("--base-port", type=int, default=9460)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--preview-only", action="store_true", help="Render 3 diagnostic PNG keyframes only")
    args = parser.parse_args()

    work_dir = pathlib.Path(tempfile.mkdtemp(prefix="hd_directors_cut_"))
    try:
        frame_dir = work_dir / "frames"
        scout_js = work_dir / "scout.js"
        worker_js = work_dir / "worker.js"
        scout_cfg = work_dir / "scout_cfg.json"
        scout_out = work_dir / "scout_out.json"

        scout_js.write_text(NODE_SCOUT, encoding="utf-8")
        worker_js.write_text(NODE_SHARD_WORKER, encoding="utf-8")
        scout_cfg.write_text(
            json.dumps({
                "url": args.url,
                "chromeBin": CHROME_BIN,
                "cdpPort": args.base_port,
                "workDir": str(work_dir),
                "scoutPath": str(scout_out),
            }),
            encoding="utf-8",
        )
        subprocess.run(["node", str(scout_js), str(scout_cfg)], check=True)
        scout = json.loads(scout_out.read_text(encoding="utf-8"))

        if args.preview_only:
            art_scratch = pathlib.Path("out/qa_artifacts/scratch")
            stills = {
                "135": str(art_scratch / "dc_preview_act1_coa_pop.png"),
                "370": str(art_scratch / "dc_preview_act2_speed2x_barium.png"),
                "510": str(art_scratch / "dc_preview_act3_barium_68x_hud.png"),
            }
            for idx, f_num in enumerate([135, 370, 510]):
                cpath = work_dir / f"prev_{idx}.json"
                rpath = work_dir / f"prev_res_{idx}.json"
                cpath.write_text(json.dumps({
                    "shardIdx": idx,
                    "startFrame": f_num,
                    "endFrame": f_num,
                    "url": args.url,
                    "chromeBin": CHROME_BIN,
                    "cdpPort": args.base_port + 1 + idx,
                    "workDir": str(work_dir),
                    "frameDir": str(frame_dir),
                    "resultPath": str(rpath),
                    "scout": scout,
                    "stillFrames": stills,
                }))
                subprocess.run(["node", str(worker_js), str(cpath)], check=True)
            print(json.dumps({"preview_stills": stills, "scout": scout}, indent=2))
            return 0

        total_frames = 900  # 30.00s @ 30 FPS
        n_workers = max(1, min(8, args.workers))
        chunk = total_frames // n_workers
        shards = []
        still_map = {"370": args.still_png} if args.still_png else {}
        for w in range(n_workers):
            s_f = w * chunk
            e_f = (total_frames - 1) if w == n_workers - 1 else ((w + 1) * chunk - 1)
            cpath = work_dir / f"shard_{w}.json"
            rpath = work_dir / f"shard_res_{w}.json"
            cpath.write_text(
                json.dumps({
                    "shardIdx": w,
                    "startFrame": s_f,
                    "endFrame": e_f,
                    "url": args.url,
                    "chromeBin": CHROME_BIN,
                    "cdpPort": args.base_port + 10 + w,
                    "workDir": str(work_dir),
                    "frameDir": str(frame_dir),
                    "resultPath": str(rpath),
                    "scout": scout,
                    "stillFrames": still_map,
                }),
                encoding="utf-8",
            )
            shards.append((w, cpath, rpath))

        def _run_shard(item):
            w, cpath, rpath = item
            subprocess.run(["node", str(worker_js), str(cpath)], check=True)
            return json.loads(rpath.read_text(encoding="utf-8"))

        shard_results = []
        with ThreadPoolExecutor(max_workers=n_workers) as pool:
            futs = [pool.submit(_run_shard, sh) for sh in shards]
            for fut in as_completed(futs):
                shard_results.append(fut.result())
        shard_results.sort(key=lambda x: x["shardIdx"])

        out_mp4 = pathlib.Path(args.out)
        crf_used = 20
        size_bytes = encode_hd_mp4(frame_dir, out_mp4, crf=crf_used)
        for next_crf in (22, 24, 26):
            if size_bytes <= 13_600_000:
                break
            crf_used = next_crf
            size_bytes = encode_hd_mp4(frame_dir, out_mp4, crf=crf_used)

        if args.artifact_copy:
            art_mp4 = pathlib.Path(args.artifact_copy)
            art_mp4.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(out_mp4, art_mp4)

        ff_meta = probe_mp4(out_mp4)
        print(
            json.dumps({
                "primary_mp4": str(out_mp4),
                "artifact_mp4": args.artifact_copy,
                "still_png": args.still_png,
                "crf_used": crf_used,
                "size_bytes": size_bytes,
                "size_mb": round(size_bytes / (1024 * 1024), 2),
                "ffprobe": ff_meta,
                "scout": scout,
                "shards": shard_results,
            }, indent=2)
        )
        return 0
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
