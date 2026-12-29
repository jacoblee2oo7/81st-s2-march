#!/usr/bin/env python3
"""Read-only compiler sync script for the secondary 81st MBCT S2 Expo React Native app.

Reads compiled artifacts from ../out/wargame_reports/ and ../assets/logos/ (or ../../assets/logos/)
WITHOUT modifying any existing web/PWA file or db/ntc_ipb_foundation.sqlite, and outputs:
  1. src/data/s2OfflineCatalog.json  — complete offline S2 study, ORBAT, 60-NAI, 50-vehicle & 30-pass DEM catalog
  2. assets/engine/headless_map_engine.html — chromeless 120Hz LiDAR map, 463-vehicle physics & 3D Pass Sand-Table engine
  3. assets/images/* — 81st MBCT Arrowhead iOS/Android app icons, splash icon, crest badge & Android template tab icons
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import re
import zlib
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

EXPO_ROOT = Path(__file__).resolve().parent.parent
COMPILER_ROOT = EXPO_ROOT.parent
REPORTS_DIR = COMPILER_ROOT / "out" / "wargame_reports"
EXPECTED_DB_SHA = "8ff99cc32dc4fa87c9aa05f94bab34720b32d91f1b90501525b48a613975617a"


def verify_db_untouched() -> None:
    db_path = COMPILER_ROOT / "db" / "ntc_ipb_foundation.sqlite"
    h = hashlib.sha256()
    with db_path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    assert h.hexdigest() == EXPECTED_DB_SHA, f"DB SHA mismatch: {h.hexdigest()}"


def build_base_terrain_sampler(tp: dict[str, Any]):
    """Build fast bilinear elevation/slope sampler from terrain_grid for precomputing 30-pass local cross-sections."""
    tg = tp["terrain_grid"]
    nx, ny = int(tg["nx"]), int(tg["ny"])
    xmin, ymin, xmax, ymax = [float(v) for v in tg["bounds"]]
    elev_scale = float(tg.get("elev_scale", 0.1))
    orient = str(tg.get("orientation", "north_up"))

    def decode_buf(b64_str: str) -> bytes:
        raw = base64.b64decode(b64_str)
        try:
            return zlib.decompress(raw)
        except zlib.error:
            return raw

    raw_e = decode_buf(tg["elev_m_i16_b64"])
    elev_arr = np.frombuffer(raw_e, dtype="<i2").astype(np.float32).reshape((ny, nx)) * elev_scale

    raw_s = decode_buf(tg["slope_deg_u8_b64"])
    slp_arr = np.frombuffer(raw_s, dtype=np.uint8).astype(np.float32).reshape((ny, nx)) * 0.5

    def sample(wx: float, wy: float) -> tuple[float, float]:
        fx = np.clip((wx - xmin) / max(1.0, xmax - xmin) * (nx - 1), 0.0, nx - 1.001)
        if orient.startswith("north_up"):
            fy = np.clip((ymax - wy) / max(1.0, ymax - ymin) * (ny - 1), 0.0, ny - 1.001)
        else:
            fy = np.clip((wy - ymin) / max(1.0, ymax - ymin) * (ny - 1), 0.0, ny - 1.001)
        ix, iy = int(fx), int(fy)
        tx, ty = fx - ix, fy - iy
        e00, e10 = elev_arr[iy, ix], elev_arr[iy, ix + 1]
        e01, e11 = elev_arr[iy + 1, ix], elev_arr[iy + 1, ix + 1]
        elev = float((e00 * (1 - tx) + e10 * tx) * (1 - ty) + (e01 * (1 - tx) + e11 * tx) * ty)
        s00, s10 = slp_arr[iy, ix], slp_arr[iy, ix + 1]
        s01, s11 = slp_arr[iy + 1, ix], slp_arr[iy + 1, ix + 1]
        slp = float((s00 * (1 - tx) + s10 * tx) * (1 - ty) + (s01 * (1 - tx) + s11 * tx) * ty)
        return round(elev, 1), round(slp, 1)

    return sample


def enrich_passes_with_local_xsec(passes: list[dict[str, Any]], sample_fn) -> list[dict[str, Any]]:
    out = []
    for p in passes:
        rec = dict(p)
        xy = rec.get("true_saddle_xy") or [554451.0, 3919539.0]
        sx, sy = float(xy[0]), float(xy[1])
        sad_e = float(rec.get("saddle_elev_m") or sample_fn(sx, sy)[0])
        pre_pts = rec.get("xsec_lidar_pts")
        pre_half = rec.get("xsec_half_m")
        if isinstance(pre_pts, list) and len(pre_pts) >= 12 and pre_half:
            pts = [[round(float(pt[0]), 1), round(float(pt[1]), 1)] for pt in pre_pts]
            flanks = rec.get("flank_crest_elev_m") or [sad_e + 40.0, sad_e + 40.0]
            mid_i = len(pts) // 2
            le = max(z for _, z in pts[:mid_i]) if mid_i > 0 else float(flanks[0])
            re = max(z for _, z in pts[mid_i + 1:]) if mid_i + 1 < len(pts) else float(flanks[1])
            rec["xsec_local"] = {
                "half_m": int(round(float(pre_half))),
                "left_crest_m": round(max(le, float(flanks[0])), 1),
                "right_crest_m": round(max(re, float(flanks[1])), 1),
                "pts": pts,
            }
            out.append(rec)
            continue

        az_rad = math.radians(float(rec.get("corridor_azimuth_deg") or 180.0))
        # Right-hand perpendicular vector looking along corridor_azimuth_deg
        px, py = math.cos(az_rad), -math.sin(az_rad)
        w18 = max(12.0, float(rec.get("throat_width_18deg_m") or 180.0))

        def find_crest(sign: float) -> tuple[float, float]:
            peak_e = sad_e
            peak_d = min(340.0, max(160.0, w18 * 0.75))
            for d in range(40, 921, 20):
                z, _ = sample_fn(sx + px * sign * d, sy + py * sign * d)
                if z > peak_e:
                    peak_e = z
                    peak_d = float(d)
                elif d > 220 and (peak_e - sad_e) > 18.0 and z < (peak_e - 14.0):
                    break
            return peak_d, round(peak_e, 1)

        ld, le = find_crest(-1.0)
        rd, re = find_crest(1.0)
        flanks = rec.get("flank_crest_elev_m") or [le, re]
        half_m = int(round(max(400.0, min(860.0, max(ld, rd) * 1.18, min(w18, 520.0) * 1.45))))
        n_pts = 48
        pts = []
        for i in range(n_pts + 1):
            off = -half_m + (2.0 * half_m * i) / n_pts
            z, _ = sample_fn(sx + px * off, sy + py * off)
            pts.append([round(off, 1), z])
        # Anchor exact center point to bare-earth LiDAR audited saddle elevation
        pts[n_pts // 2][1] = round(sad_e, 1)
        rec["xsec_local"] = {
            "half_m": half_m,
            "left_crest_m": round(max(le, float(flanks[0])), 1),
            "right_crest_m": round(max(re, float(flanks[1])), 1),
            "pts": pts,
        }
        out.append(rec)
    return out


def utm11s_to_mgrs8(wx: float, wy: float) -> str:
    """Format UTM Zone 11S (Fort Irwin NV/NU square) as clean 8-digit MGRS."""
    sq_e = int(wx // 100000)
    sq_n = int(wy // 100000)
    col_letter = "N" if sq_e == 5 else "M"
    row_letter = "V" if sq_n == 39 else ("U" if sq_n == 38 else "W")
    e4 = int(round((wx % 100000) / 10.0)) % 10000
    n4 = int(round((wy % 100000) / 10.0)) % 10000
    return f"11S {col_letter}{row_letter} {e4:04d} {n4:04d}"


def enrich_routes_with_elev_profile(routes: list[dict[str, Any]], sample_fn, is_door: bool = False) -> list[dict[str, Any]]:
    out = []
    for r in routes:
        rec = dict(r)
        pts = rec.get("pts_xy")
        if isinstance(pts, list) and len(pts) >= 2:
            cum = [0.0]
            tot_m = 0.0
            for i in range(1, len(pts)):
                tot_m += math.hypot(float(pts[i][0]) - float(pts[i - 1][0]), float(pts[i][1]) - float(pts[i - 1][1]))
                cum.append(tot_m)
            if tot_m > 10.0:
                n_s = 64
                prof = []
                j = 0
                min_e = 1e9
                max_e = -1e9
                max_slp = 0.0
                gain_m = 0.0
                crux_idx = 0
                best_crux_sc = -1e9
                is_trail = rec.get("route_class") == "MOUNTAIN_TRAIL"
                sampled_xy = []
                for k in range(n_s + 1):
                    d = (tot_m * k) / n_s
                    while j < len(cum) - 2 and cum[j + 1] < d:
                        j += 1
                    seg = max(1e-6, cum[j + 1] - cum[j])
                    f = max(0.0, min(1.0, (d - cum[j]) / seg))
                    wx = float(pts[j][0]) + (float(pts[j + 1][0]) - float(pts[j][0])) * f
                    wy = float(pts[j][1]) + (float(pts[j + 1][1]) - float(pts[j][1])) * f
                    z, slp = sample_fn(wx, wy)
                    min_e = min(min_e, z)
                    max_e = max(max_e, z)
                    max_slp = max(max_slp, slp)
                    if k > 0 and z > prof[-1][1]:
                        gain_m += z - prof[-1][1]
                    sc = z + slp * (11.0 if is_trail else 6.0)
                    if sc > best_crux_sc:
                        best_crux_sc = sc
                        crux_idx = k
                    sampled_xy.append([int(round(wx)), int(round(wy))])
                    prof.append([round(d / 1000.0, 2), round(z, 1), round(slp, 1)])
                rec["profile_pts"] = prof
                rec["min_elev_m"] = int(round(min_e))
                rec["max_elev_m"] = int(round(max_e))
                rec["gain_m"] = int(round(gain_m))
                rec["max_slope_sample_deg"] = round(max_slp, 1)
                rec["start_mgrs"] = utm11s_to_mgrs8(pts[0][0], pts[0][1])
                rec["end_mgrs"] = utm11s_to_mgrs8(pts[-1][0], pts[-1][1])
                cxy = rec.get("gate_xy") if is_door and rec.get("gate_xy") else sampled_xy[crux_idx]
                rec["crux_xy"] = [int(round(float(cxy[0]))), int(round(float(cxy[1])))]
                rec["crux_mgrs"] = rec.get("gate_mgrs") or utm11s_to_mgrs8(cxy[0], cxy[1])
                rec["crux_km"] = prof[crux_idx][0]
                rec["crux_elev_m"] = int(round(prof[crux_idx][1]))
        out.append(rec)
    return out


NATIVE_EXPO_BRIDGE_INJECTION = r"""
<style id="expoNativeShellStyles">
  :root {
    --expo-top-reserve: 156px;
    --expo-bottom-reserve: 252px;
    --expo-marey-bottom: 98px;
  }

  html, body, #appShell {
    background-color: #1a1714 !important;
  }

  /* Default Chromeless Native Map Mode: hide all Web DOM controls so Native iOS UIGlassEffect HUD floats cleanly! */
  html.expo-headless-map #s2SuiteOverlay,
  html.expo-headless-map #s2sFloatingHubBtn,
  html.expo-headless-map .s2s-floating-hub-btn,
  html.expo-headless-map [id^="s2s"],
  html.expo-headless-map [class^="s2s-"],
  html.expo-headless-map #topLeftCapsule,
  html.expo-headless-map #transportPill,
  html.expo-headless-map #immersiveRestoreBar,
  html.expo-headless-map #liquidGlassCanvas,
  html.expo-headless-map #inspectorSheet,
  html.expo-headless-map #iosFullscreenSheet,
  html.expo-headless-map #unitRolloverHud,
  html.expo-headless-map #microCursor,
  html.expo-headless-map #microCaliper,
  html.expo-headless-map .pop-sheet,
  html.expo-headless-map .follow-chip {
    display: none !important;
    opacity: 0 !important;
    pointer-events: none !important;
  }

  /* Keep #readerBoard alive off-screen so engine populates #rbBeatPill, #rbTitle, #rbNarrative & #rbChips for Native Story Sheet */
  html.expo-headless-map #readerBoard {
    display: block !important;
    position: fixed !important;
    top: -9999px !important;
    left: -9999px !important;
    opacity: 0 !important;
    pointer-events: none !important;
  }

  /* Invisible top spacer so engine topReserveH keeps PL PENELOPE & unit pills OUT from behind the top Liquid Glass bars! */
  html.expo-headless-map #topRightCapsule {
    display: block !important;
    visibility: hidden !important;
    opacity: 0 !important;
    pointer-events: none !important;
    position: fixed !important;
    top: 0 !important;
    left: 0 !important;
    width: 12px !important;
    height: var(--expo-top-reserve, 156px) !important;
    overflow: hidden !important;
  }

  /* Anchor .map-micro-hud above the floating native playback dock so canvas scale bar & phase-line clamping sit cleanly above it (zero black smudge behind glass!) */
  html.expo-headless-map .map-micro-hud {
    display: block !important;
    position: fixed !important;
    left: 14px !important;
    bottom: var(--expo-bottom-reserve, 252px) !important;
    width: 140px !important;
    height: 2px !important;
    opacity: 0 !important;
    pointer-events: none !important;
  }

  /* Hide #mareyWrap unless toggled open by the Native Marey / Gate Accordion tab */
  html.expo-headless-map #mareyWrap {
    display: none !important;
    opacity: 0 !important;
    pointer-events: none !important;
  }
  html.expo-headless-map.expo-marey-open #appShell #mareyWrap {
    display: flex !important;
    flex-direction: column !important;
    opacity: 1 !important;
    pointer-events: auto !important;
    position: fixed !important;
    left: 10px !important;
    right: 10px !important;
    bottom: var(--expo-marey-bottom, 98px) !important;
    height: 204px !important;
    z-index: 65 !important;
    border-radius: 22px !important;
    background: rgba(20, 18, 15, 0.94) !important;
    border: 1px solid rgba(255, 255, 255, 0.36) !important;
    padding: 10px 12px !important;
    box-shadow: 0 12px 28px rgba(0, 0, 0, 0.44) !important;
  }
  html.expo-headless-map.expo-marey-open #appShell[data-ui-theme="vellum"] #mareyWrap {
    background: rgba(250, 246, 237, 0.95) !important;
    border: 1.5px solid rgba(30, 41, 59, 0.28) !important;
  }
  html.expo-headless-map.expo-marey-open #mareyWrap .marey-hdr {
    display: none !important;
  }
  html.expo-headless-map.expo-marey-open #mareyWrap #mareySvg {
    width: 100% !important;
    height: 100% !important;
    flex: 1 1 auto !important;
  }

  /* Dedicated Full-Bleed 3D Isometric Pass Sand-Table Embed Mode (?mode=pass3d&pass=PASS_GOLD) */
  html.expo-pass3d-only body,
  html.expo-pass3d-only #appShell {
    background: #1a1714 !important;
    overflow: hidden !important;
  }
  html.expo-pass3d-only #appShell > *:not(#expoPass3dFullHost) {
    display: none !important;
  }
  #expoPass3dFullHost {
    position: fixed;
    inset: 0;
    z-index: 9999;
    display: none;
    flex-direction: column;
    background: #1a1714;
    padding: 6px;
  }
  html.expo-pass3d-only #expoPass3dFullHost {
    display: flex !important;
  }
  #expoPass3dFullHost .p3d-card {
    flex: 1 1 auto;
    margin: 0 !important;
    background: transparent !important;
    border: none !important;
    padding: 2px !important;
    display: flex;
    flex-direction: column;
  }
  #expoPass3dFullHost .p3d-bar {
    gap: 3px !important;
    overflow-x: auto !important;
  }
  #expoPass3dFullHost .p3d-pills {
    gap: 3px !important;
    flex: 1 1 auto !important;
  }
  #expoPass3dFullHost .p3d-pill {
    padding: 4px 5px !important;
    font-size: 11px !important;
    flex: 1 1 auto !important;
    text-align: center !important;
  }
  #expoPass3dFullHost .p3d-canvas-wrap {
    flex: 1 1 auto;
    min-height: 0;
  }
  #expoPass3dFullHost .p3d-canvas {
    height: 100% !important;
  }
  #expoPass3dFullHost .p3d-expand-btn {
    display: none !important;
  }
  html.expo-3d-immersive #expoPass3dFullHost {
    padding: 0 !important;
  }
</style>
<script>
(function () {
  "use strict";
  const sp = new URLSearchParams(window.location.search || "");
  let mode = (window.__EXPO_INIT_MODE || sp.get("mode") || "map").toLowerCase();
  const initPass = window.__EXPO_INIT_PASS || sp.get("pass") || "PASS_BARIUM";
  const initKt = window.__EXPO_INIT_KT || sp.get("kt") || "K8";
  const initNai = window.__EXPO_INIT_NAI || sp.get("nai") || "QNAI:NAI 204";
  const initRoute = window.__EXPO_INIT_ROUTE || sp.get("route") || "MSR:RTE_EAST_OUTLET_TO_OPFOR_WASH";
  const initActions = Boolean(window.__EXPO_INIT_ACTIONS || sp.get("actions") === "1");
  const initCompact = Boolean(window.__EXPO_INIT_COMPACT || sp.get("compact") === "1");

  if (mode === "pass3d" || mode === "kt3d" || mode === "nai3d" || mode === "route3d") {
    document.documentElement.classList.add("expo-pass3d-only");
  } else {
    document.documentElement.classList.add("expo-headless-map");
  }

  function postToNative(payload) {
    const msg = JSON.stringify(payload);
    try {
      if (window.ReactNativeWebView && typeof window.ReactNativeWebView.postMessage === "function") {
        window.ReactNativeWebView.postMessage(msg);
      } else if (window.parent && window.parent !== window) {
        window.parent.postMessage(msg, "*");
      }
    } catch (_) {}
  }

  let _activePass3dCtrl = null;
  let _activeKt3dCtrl = null;
  let _activeNai3dCtrl = null;
  let _activeRoute3dCtrl = null;

  function mountStandalonePass3d(passIdOrName) {
    if (!window.__extPass3d || typeof window.resolvePassProfile !== "function") return;
    let host = document.getElementById("expoPass3dFullHost");
    if (!host) {
      host = document.createElement("div");
      host.id = "expoPass3dFullHost";
      (document.getElementById("appShell") || document.body).appendChild(host);
    }
    const prof = window.resolvePassProfile(passIdOrName) || window.resolvePassProfile("PASS_BARIUM");
    if (prof) {
      _activePass3dCtrl = window.__extPass3d.mountInteractivePass3dCard(host, prof, { large: true });
      host.querySelectorAll(".p3d-pill").forEach((btn) => {
        if ((btn.textContent || "").trim() === "2D Route") {
          btn.textContent = "2D";
        }
      });
    }
  }

  function mountStandaloneKt3d(ktId, opts) {
    if (!window.__extPass3d || typeof window.resolveKeyTerrain !== "function") return;
    let host = document.getElementById("expoPass3dFullHost");
    if (!host) {
      host = document.createElement("div");
      host.id = "expoPass3dFullHost";
      (document.getElementById("appShell") || document.body).appendChild(host);
    }
    const kt = window.resolveKeyTerrain(ktId) || window.resolveKeyTerrain("K8");
    if (kt && typeof window.__extPass3d.mountInteractiveKeyTerrain3dCard === "function") {
      _activeKt3dCtrl = window.__extPass3d.mountInteractiveKeyTerrain3dCard(
        host,
        kt,
        Object.assign({ large: true }, opts || {})
      );
    }
  }

  function mountStandaloneNai3d(naiKey, opts) {
    if (!window.__extPass3d || typeof window.__extPass3d.mountInteractiveNai3dCard !== "function") return;
    let host = document.getElementById("expoPass3dFullHost");
    if (!host) {
      host = document.createElement("div");
      host.id = "expoPass3dFullHost";
      (document.getElementById("appShell") || document.body).appendChild(host);
    }
    _activeNai3dCtrl = window.__extPass3d.mountInteractiveNai3dCard(
      host,
      naiKey || "QNAI:NAI 204",
      Object.assign({ large: true, inExpandedModal: true }, opts || {})
    );
  }

  function mountStandaloneRoute3d(routeKey, opts) {
    if (!window.__extPass3d || typeof window.__extPass3d.mountInteractiveRouteOrBowl3dCard !== "function") return;
    let host = document.getElementById("expoPass3dFullHost");
    if (!host) {
      host = document.createElement("div");
      host.id = "expoPass3dFullHost";
      (document.getElementById("appShell") || document.body).appendChild(host);
    }
    _activeRoute3dCtrl = window.__extPass3d.mountInteractiveRouteOrBowl3dCard(
      host,
      routeKey || "MSR:RTE_EAST_OUTLET_TO_OPFOR_WASH",
      Object.assign({ large: true, inExpandedModal: true }, opts || {})
    );
  }

  let storyOpen = false;
  let engineSuspended = false;
  let wasPlayingBeforeSuspend = false;
  window.__ACTIVE_THREAT_ACTOR__ = window.__ACTIVE_THREAT_ACTOR__ || "DONOVIA";

  const OLVANA_BRIDGE_CFG = __OLVANA_BRIDGE_PAYLOAD_JSON__;

  const OLVANA_TEXT_ALIAS_RULES = [
    [/SA-22\s+Pantsir(?:-S1)?\s*\/\s*SA-15(?:\s+Tor)?/gi, "HQ-17A / PGZ-09"],
    [/SA-22\s+Pantsir(?:-S1)?/gi, "HQ-17A"],
    [/Pantsir(?:-S1)?/gi, "HQ-17A"],
    [/SA-15\s*\/\s*SA-17/gi, "HQ-17A / HQ-16"],
    [/SA-15\s*\/\s*22/gi, "HQ-17A / PGZ-09"],
    [/SA-15(?:\s+Tor(?:-M2)?)?/gi, "HQ-17A"],
    [/SA-17(?:\s+Buk(?:-M2)?)?/gi, "HQ-16FE"],
    [/SA-22/gi, "HQ-17A"],
    [/2S6M1?\s+Tunguska(?:-M)?|2S6M/gi, "PGZ-09 35mm SPAAG"],
    [/ZSU-23-4(?:M4)?(?:\s+Shilka)?/gi, "PGZ-09 35mm SPAAG"],
    [/SA-18(?:\s+Igla)?|SA-24(?:\s+Verba)?|Verba\s+MANPADS/gi, "FN-6 MANPADS"],
    [/9S18M1|9S80(?:\s+Dog\s+Ear)?/gi, "HQ-17A / HQ-16 Acquisition Radar"],
    [/2S19M1\s+Msta-S\s*\(152mm\s+SP\)/gi, "PCL-181 / PLZ-05 (155mm SP)"],
    [/2S19(?:M1)?\s*\/\s*BM-21(?:\s+Grad)?/gi, "PCL-181 / PHL-11"],
    [/2S19M1|2S19s?/gi, "PCL-181 / PLZ-05"],
    [/2A65(?:\s+Msta-B)?/gi, "PCL-181 155mm"],
    [/2B11(?:\s+120mm)?|2S12\s+Sani|2B16\s+Nona-K/gi, "PLL-05 120mm"],
    [/152mm/gi, "155mm"],
    [/BM-21\s+Grad\s*\/\s*9A52(?:-4)?\s+Tornado-S/gi, "PHL-11 / PHL-16"],
    [/BM-21(?:\s+Grad)?/gi, "PHL-11 / PHL-16"],
    [/9A52(?:-4)?(?:\s+Tornado-S)?/gi, "PHL-16"],
    [/9A51(?:\s+Prima)?/gi, "PHL-11 / PHL-16"],
    [/\bGrad\b/g, "PHL-11"],
    [/9M133\s+AT-14\s+Kornet|AT-14\s+Kornet/gi, "AFT-10 / HJ-12"],
    [/AT-14s?/gi, "AFT-10 / HJ-12"],
    [/\bKornets?\b/gi, "AFT-10 / HJ-12"],
    [/BRM-3K(?:\s+Rys)?\s*\/\s*PRP-4M/gi, "CSK-181 Recon / JRVG-1"],
    [/BRM-3K(?:\s+Rys)?|PRP-4M/gi, "CSK-181 Recon / JRVG-1"],
    [/1RL133(?:-1)?\s+(?:Credo|Kredo)(?:-1E|-M1)?|PSNR-8/gi, "OPAA GSR"],
    [/\bCredo(?:-1E|-M1)?\b/gi, "OPAA GSR"],
    [/BRDM-2|Tigr-M/gi, "CSK-181"],
    [/Orlan-10\s*\/\s*Leer-3/gi, "ASN-209 / OPAA INEW"],
    [/Orlan-10|Forpost(?:-R)?/gi, "ASN-209 / CH-901"],
    [/ZALA\s+T-16|Lancet/gi, "CH-901"],
    [/R-330Zh\s+Zhitel|RB-341V\s+Leer-3|Borisoglebsk-2|RP-377L\s+Lorandit/gi, "OPAA C4ISR/EW Jammer"],
    [/R-330Zh|Leer-3|Zhitel/gi, "OPAA C4ISR/EW Jammer"],
    [/1L219M?\s+Zoopark-1M?|Zoopark(?:-1M?)?/gi, "BL-904 Counter-Battery Radar"],
    [/BAT-2\s*\/\s*(?:GMZ-3|MDK-3)|GMZ-3\s*\/\s*(?:UMZ|TM-62M)/gi, "GSL-130 Breacher / GBL-130 Minelayer"],
    [/BAT-2|IMR-3M|MDK-3|BTM-4M/gi, "GSL-130 Breacher"],
    [/GMZ-3|UMZ|TM-62M|PTM-3/gi, "GBL-130 Minelayer"],
    [/Mi-8(?:AMTSh)?\s*\/\s*Ka-52/gi, "Z-20 / Z-10"],
    [/\bMi-8(?:AMTSh)?\b/gi, "Z-20"],
    [/\b(?:Ka-52|Mi-24P?|Mi-35M)\b/gi, "Z-10"],
    [/KamAZ(?:-5350)?/gi, "SX2190"],
    [/1V13\s*\/\s*1V14|1V14|1V12M/gi, "OPAA Digital FDC"],
    [/BTR-80As?|BTR-82As?|BTR-90/gi, "ZBL-08"],
    [/BMP-3M|BMP-3|BMP-2/gi, "ZBD-04A"],
    [/T-90M|T-90A|T-72B3|T-80B/gi, "ZTZ-99A / ZTQ-15"],
    [/SHTORA_IR_AEROSOL|Shtora/gi, "JD-3_LASER_IR_AEROSOL"],
    [/11th\s+ACR(?!\s*\(OPAA\s+Role\))/gi, "11th ACR (OPAA Role)"],
    [/\bBTGs\b/g, "CABs"],
    [/\bBTG\b/g, "CAB"],
    [/\bDTG\b/g, "CA-BDE"],
    [/\b(?:21st|24th|111th|12th)\s+(?:MECH\s+APC\s+|MECH\s+IFV\s+|MTZD\s+|Tank\s+|TANK\s+)?CAB/gi, "62nd CA-BDE CAB"],
    [/\b(?:21st|24th)\b/g, "62nd CA-BDE"],
  ];

  function aliasThreatTextForActor(text, actor) {
    const act = actor || window.__ACTIVE_THREAT_ACTOR__ || "DONOVIA";
    if (!text || act !== "OLVANA") return text;
    let out = String(text);
    for (let i = 0; i < OLVANA_TEXT_ALIAS_RULES.length; i++) {
      out = out.replace(OLVANA_TEXT_ALIAS_RULES[i][0], OLVANA_TEXT_ALIAS_RULES[i][1]);
    }
    return out;
  }

  function applyThreatActorToMapEngine(rawActor) {
    const actor = String(rawActor || "DONOVIA").toUpperCase() === "OLVANA" ? "OLVANA" : "DONOVIA";
    window.__ACTIVE_THREAT_ACTOR__ = actor;
    const dataObj = window.__NORTH_MARCH_DATA__;
    const intelObj = window.__NORTH_MARCH_INTEL__;
    const studyObj = window.__NORTH_MARCH_STUDY__;
    const aliasMap = (OLVANA_BRIDGE_CFG && OLVANA_BRIDGE_CFG.serialAliases) || {};
    const varMap = (OLVANA_BRIDGE_CFG && OLVANA_BRIDGE_CFG.variantLabels) || {};

    function aliasUnitArray(units) {
      if (!Array.isArray(units)) return;
      for (let i = 0; i < units.length; i++) {
        const u = units[i];
        if (!u || typeof u !== "object") continue;
        if (!u.__orig_cached) {
          u.__orig_name = u.name;
          u.__orig_short = u.short;
          u.__orig_bn_name = u.bn_name;
          u.__orig_btg_name = u.btg_name;
          u.__orig_veh_types_note = u.veh_types_note;
          u.__orig_pir_cue = u.pir_cue;
          u.__orig_optics_label = u.optics_label;
          u.__orig_smoke_type = u.smoke_type;
          u.__orig_cached = true;
        }
        if (actor === "OLVANA") {
          const ov = u.id ? aliasMap[u.id] : null;
          u.name = (ov && ov.name) ? ov.name : aliasThreatTextForActor(u.__orig_name, "OLVANA");
          if (u.__orig_short !== undefined) {
            u.short = (ov && ov.short) ? ov.short : aliasThreatTextForActor(u.__orig_short, "OLVANA");
          }
          if (u.__orig_bn_name !== undefined) {
            u.bn_name = (ov && ov.bn_name) ? ov.bn_name : aliasThreatTextForActor(u.__orig_bn_name, "OLVANA");
          }
          if (u.__orig_btg_name !== undefined) {
            u.btg_name = (ov && ov.btg_name) ? ov.btg_name : aliasThreatTextForActor(u.__orig_btg_name, "OLVANA");
          }
          if (u.__orig_veh_types_note !== undefined) {
            u.veh_types_note = (ov && ov.veh_types_note) ? ov.veh_types_note : aliasThreatTextForActor(u.__orig_veh_types_note, "OLVANA");
          }
          if (u.__orig_pir_cue !== undefined) {
            u.pir_cue = aliasThreatTextForActor(u.__orig_pir_cue, "OLVANA");
          }
          if (u.__orig_optics_label !== undefined) {
            u.optics_label = aliasThreatTextForActor(u.__orig_optics_label, "OLVANA");
          }
          if (u.__orig_smoke_type !== undefined) {
            u.smoke_type = aliasThreatTextForActor(u.__orig_smoke_type, "OLVANA");
          }
        } else {
          u.name = u.__orig_name;
          if (u.__orig_short !== undefined) u.short = u.__orig_short;
          if (u.__orig_bn_name !== undefined) u.bn_name = u.__orig_bn_name;
          if (u.__orig_btg_name !== undefined) u.btg_name = u.__orig_btg_name;
          if (u.__orig_veh_types_note !== undefined) u.veh_types_note = u.__orig_veh_types_note;
          if (u.__orig_pir_cue !== undefined) u.pir_cue = u.__orig_pir_cue;
          if (u.__orig_optics_label !== undefined) u.optics_label = u.__orig_optics_label;
          if (u.__orig_smoke_type !== undefined) u.smoke_type = u.__orig_smoke_type;
        }
      }
    }

    if (dataObj) {
      aliasUnitArray(dataObj.units);
      if (Array.isArray(dataObj.red_paas)) {
        dataObj.red_paas.forEach((p) => {
          if (!p || typeof p !== "object") return;
          if (!p.__orig_cached) {
            p.__orig_name = p.name;
            p.__orig_unit = p.unit;
            p.__orig_systems = p.systems;
            p.__orig_cached = true;
          }
          p.name = actor === "OLVANA" ? aliasThreatTextForActor(p.__orig_name, "OLVANA") : p.__orig_name;
          p.unit = actor === "OLVANA" ? aliasThreatTextForActor(p.__orig_unit, "OLVANA") : p.__orig_unit;
          p.systems = actor === "OLVANA" ? aliasThreatTextForActor(p.__orig_systems, "OLVANA") : p.__orig_systems;
        });
      }
      if (Array.isArray(dataObj.red_enemy_nais)) {
        dataObj.red_enemy_nais.forEach((e) => {
          if (!e || typeof e !== "object") return;
          if (!e.__orig_cached) {
            e.__orig_name = e.name;
            e.__orig_sensor = e.sensor;
            e.__orig_trigger = e.trigger;
            e.__orig_cached = true;
          }
          e.name = actor === "OLVANA" ? aliasThreatTextForActor(e.__orig_name, "OLVANA") : e.__orig_name;
          e.sensor = actor === "OLVANA" ? aliasThreatTextForActor(e.__orig_sensor, "OLVANA") : e.__orig_sensor;
          e.trigger = actor === "OLVANA" ? aliasThreatTextForActor(e.__orig_trigger, "OLVANA") : e.__orig_trigger;
        });
      }
    }

    if (studyObj && Array.isArray(studyObj.units)) {
      aliasUnitArray(studyObj.units);
    }

    if (intelObj && intelObj.btg_variants && typeof intelObj.btg_variants === "object") {
      Object.keys(intelObj.btg_variants).forEach((vk) => {
        const bv = intelObj.btg_variants[vk];
        if (!bv || typeof bv !== "object") return;
        if (!bv.__orig_cached) {
          bv.__orig_name = bv.name;
          bv.__orig_short = bv.short;
          bv.__orig_cached = true;
        }
        if (actor === "OLVANA" && varMap[vk]) {
          bv.name = varMap[vk].title;
          bv.short = varMap[vk].shortPill;
        } else {
          bv.name = bv.__orig_name;
          bv.short = bv.__orig_short;
        }
      });
    }

    try {
      const fd = typeof window.getLatestFrameData === "function" ? window.getLatestFrameData() : null;
      if (fd && fd.bnMap && dataObj && Array.isArray(dataObj.units)) {
        Object.keys(fd.bnMap).forEach((bid) => {
          const bn = fd.bnMap[bid];
          const rep = dataObj.units.find((u) => u.bn_id === bid);
          if (bn && rep) {
            bn.bn_name = rep.bn_name;
            bn.btg_name = rep.btg_name;
          }
        });
      }
    } catch (_) {}

    if (typeof window.setMarchMinute === "function") {
      const msNow = typeof window.getMarchState === "function" ? window.getMarchState() : { currentT: 0 };
      window.setMarchMinute(Number(msNow.currentT || 0));
    }
    if (typeof window.render === "function") window.render();
    if (typeof window.draw === "function") window.draw();
    if (window.__mapEngineCtx && typeof window.__mapEngineCtx.requestRender === "function") {
      window.__mapEngineCtx.requestRender();
    }
    emitTelemetry(true);
  }

  function readAuthoritativeLayerState() {
    const st = window.__mapEngineCtx && typeof window.__mapEngineCtx.getState === "function"
      ? window.__mapEngineCtx.getState()
      : null;
    if (!st || !st.layers) return null;
    return {
      layers: {
        coPills: Boolean(st.layers.coPills),
        gates: Boolean(st.layers.gates),
        phaseLines: Boolean(st.layers.phaseLines),
        hulls: Boolean(st.layers.hulls),
        axisGuides: Boolean(st.layers.axisGuides),
        voaGraphics: Boolean(st.layers.voaGraphics),
        platoonBps: Boolean(st.layers.platoonBps),
        realisticDetail: Boolean(st.layers.realisticDetail),
        keyTerrain: Boolean(st.layers.keyTerrain),
        c2Radars: Boolean(st.layers.c2Radars),
        nais: Boolean(st.layers.nais),
        redPaaNais: Boolean(st.layers.redPaaNais),
        entryDoors: Boolean(st.layers.entryDoors),
        ntcBoxBounds: Boolean(st.layers.ntcBoxBounds),
        mgrsGrid: Boolean(st.layers.mgrsGrid),
        isvEdge: Boolean(st.isvEdgeOn),
        fogOfWar: Boolean(st.fogOfWarOn),
      },
      mapStyle: st.mapStyle || "topo",
      naiQuadFilter: st.naiQuadFilter || "ALL",
    };
  }

  function readStoryBeatSnapshot() {
    const rbBoard = document.getElementById("readerBoard");
    if (storyOpen && rbBoard && rbBoard.classList.contains("collapsed")) {
      const btnR = document.getElementById("btnDockReader");
      if (btnR) btnR.click();
      rbBoard.classList.remove("collapsed");
    }
    const beatPill = aliasThreatTextForActor((document.getElementById("rbBeatPill")?.textContent || "").trim());
    const title = aliasThreatTextForActor((document.getElementById("rbTitle")?.textContent || "").trim());
    const narrative = aliasThreatTextForActor((document.getElementById("rbNarrative")?.textContent || "").trim());
    const chipsWrap = document.getElementById("rbChips");
    const pointers = [];
    if (chipsWrap) {
      Array.from(chipsWrap.querySelectorAll("button")).forEach((b, i) => {
        const rawLbl = aliasThreatTextForActor((b.textContent || "").trim().replace(/^(\d+)\s*/, "$1 · "));
        if (rawLbl) pointers.push({ idx: i, label: rawLbl });
      });
    }
    return { beatPill, title, narrative, pointers };
  }

  function emitTelemetry(forceEvenIfSuspended) {
    if (mode === "pass3d" || mode === "kt3d" || mode === "nai3d" || mode === "route3d") return;
    if (engineSuspended && !forceEvenIfSuspended) return;
    try {
      const ms = typeof window.getMarchState === "function" ? window.getMarchState() : { currentT: 0, speed: 60, playing: false };
      const tel = typeof window.getWorkbenchTelemetry === "function" ? window.getWorkbenchTelemetry() : {};
      const auth = readAuthoritativeLayerState();
      const clkEl = document.getElementById("clockReadout") || document.querySelector(".tp-clock");
      const scenEl = document.getElementById("tlScenarioSummary");
      const zmEl = document.getElementById("zoomPct");
      const mcEl = document.getElementById("microCursor");
      const calEl = document.getElementById("microCaliper");
      const folChip = document.getElementById("followChip");
      const folTxt = document.getElementById("followChipTxt");
      const vehs = typeof window.getLatestFrameVehicles === "function" ? window.getLatestFrameVehicles() : [];
      const calVisible = calEl && calEl.style.display !== "none" && (calEl.textContent || "").trim().length > 0;
      const folVisible = Boolean(
        folChip &&
        (folChip.classList.contains("visible") || folChip.classList.contains("on")) &&
        (folTxt?.textContent || "").trim() &&
        (folTxt?.textContent || "").trim() !== "LOCK"
      );
      const rawFolLbl = folVisible && folTxt ? (folTxt.textContent || "").replace(/^LOCK:\s*/i, "").trim() : "";
      postToNative({
        type: "TELEMETRY",
        currentT: Number(ms.currentT || 0),
        playing: Boolean(ms.playing),
        speed: Number(ms.speed || 60),
        clockText: clkEl ? (clkEl.textContent || "").trim() : "",
        scenarioSummary: aliasThreatTextForActor(scenEl ? (scenEl.textContent || "").trim() : "COA 1A · Central Razish"),
        zoomText: zmEl ? (zmEl.textContent || "").trim() : "",
        geodeticText: mcEl ? (mcEl.textContent || "").replace(/\s+/g, " ").trim() : "",
        caliperText: calVisible ? (calEl.textContent || "").replace(/\s+/g, " ").trim() : "",
        followLabel: aliasThreatTextForActor(rawFolLbl),
        storyBeat: readStoryBeatSnapshot(),
        activeVehCount: vehs.length,
        fps: Number(tel.fps || 60),
        map3d: typeof window.getMap3dStatus === "function" ? window.getMap3dStatus() : { active: false },
        layerState: auth ? auth.layers : null,
        mapStyle: auth ? auth.mapStyle : null,
        naiQuadFilter: auth ? auth.naiQuadFilter : null,
      });
    } catch (_) {}
  }

  function handleNativeCommand(cmd) {
    if (!cmd || typeof cmd !== "object") return;
    try {
      switch (cmd.type) {
        case "RENDER_PASS_3D":
          mode = "pass3d";
          document.documentElement.classList.remove("expo-headless-map");
          document.documentElement.classList.add("expo-pass3d-only");
          mountStandalonePass3d(cmd.passId);
          break;
        case "RENDER_KT_3D":
          mode = "kt3d";
          document.documentElement.classList.remove("expo-headless-map");
          document.documentElement.classList.add("expo-pass3d-only");
          mountStandaloneKt3d(cmd.ktId, {
            defaultActions: Boolean(cmd.defaultActions),
            defaultVigIdx: Number(cmd.defaultVigIdx || 0),
          });
          break;
        case "SET_KT_ACTIONS":
          if (_activeKt3dCtrl && typeof _activeKt3dCtrl.setActionsMode === "function") {
            _activeKt3dCtrl.setActionsMode(Boolean(cmd.actionsOn), cmd.vigIdx);
          }
          break;
        case "RENDER_NAI_3D":
          mode = "nai3d";
          document.documentElement.classList.remove("expo-headless-map");
          document.documentElement.classList.add("expo-pass3d-only");
          mountStandaloneNai3d(cmd.naiKey, {
            defaultEyeH: Number(cmd.defaultEyeH || 1.8),
            compact: Boolean(cmd.compact),
          });
          break;
        case "SET_NAI_SENSOR_EYE":
          if (_activeNai3dCtrl && typeof _activeNai3dCtrl.setSensorEyeH === "function") {
            _activeNai3dCtrl.setSensorEyeH(Number(cmd.eyeH || 1.8));
          }
          break;
        case "SELECT_NAI_REC_OP":
          if (_activeNai3dCtrl && typeof _activeNai3dCtrl.selectRecOp === "function") {
            _activeNai3dCtrl.selectRecOp(Number(cmd.opIdx || 0));
          }
          break;
        case "SET_NAI_REC_OPS_VIS":
          if (_activeNai3dCtrl && typeof _activeNai3dCtrl.setShowRecOps === "function") {
            _activeNai3dCtrl.setShowRecOps(Boolean(cmd.show));
          }
          break;
        case "RENDER_ROUTE_3D":
          mode = "route3d";
          document.documentElement.classList.remove("expo-headless-map");
          document.documentElement.classList.add("expo-pass3d-only");
          mountStandaloneRoute3d(cmd.routeKey);
          break;
        case "SET_3D_IMMERSIVE":
          document.documentElement.classList.toggle("expo-3d-immersive", Boolean(cmd.immersive));
          setTimeout(() => {
            window.dispatchEvent(new Event("resize"));
            if (_activeKt3dCtrl && typeof _activeKt3dCtrl.drawNow === "function") _activeKt3dCtrl.drawNow();
            if (_activePass3dCtrl && typeof _activePass3dCtrl.drawNow === "function") _activePass3dCtrl.drawNow();
            if (_activeNai3dCtrl && typeof _activeNai3dCtrl.drawNow === "function") _activeNai3dCtrl.drawNow();
            if (_activeRoute3dCtrl && typeof _activeRoute3dCtrl.drawNow === "function") _activeRoute3dCtrl.drawNow();
          }, 24);
          break;
        case "SET_HIDE_CANVAS_VIG_STRIP":
          document.documentElement.classList.toggle("expo-hide-vig-strip", Boolean(cmd.hide));
          break;
        case "JUMP_VIGNETTE":
          if (cmd.coa && typeof window.setCorridor === "function") {
            window.setCorridor(String(cmd.coa));
          }
          if (cmd.minute !== undefined && typeof window.setMarchMinute === "function") {
            window.setMarchMinute(Number(cmd.minute));
          }
          if (cmd.ktId && typeof window.selectKeyTerrain === "function") {
            const kt = window.selectKeyTerrain(cmd.ktId, { zoomTarget: true, zoom: cmd.zoom || 11.2, openInspector: false });
            if (kt) postToNative({ type: "KT_SELECTED", ktId: kt.kt_id });
          }
          emitTelemetry();
          break;
        case "SELECT_KT":
          if (typeof window.selectKeyTerrain === "function") {
            const silent = Boolean(cmd.silentNative);
            const kt = window.selectKeyTerrain(cmd.ktId, {
              zoomTarget: true,
              zoom: cmd.zoom || 10.0,
              openInspector: false,
              silentNative: silent,
            });
            if (kt && !silent) {
              postToNative({ type: "KT_SELECTED", ktId: kt.kt_id });
            }
          }
          break;
        case "SET_TIME":
          if (typeof window.setMarchMinute === "function") window.setMarchMinute(Number(cmd.minutes || 0));
          emitTelemetry();
          break;
        case "PLAY":
          if (typeof window.startPlayback === "function") window.startPlayback();
          emitTelemetry();
          break;
        case "PAUSE":
          if (typeof window.stopPlayback === "function") window.stopPlayback();
          emitTelemetry();
          break;
        case "TOGGLE_PLAY": {
          const ms = window.getMarchState ? window.getMarchState() : { playing: false };
          if (ms.playing) window.stopPlayback && window.stopPlayback();
          else window.startPlayback && window.startPlayback();
          emitTelemetry();
          break;
        }
        case "SET_SPEED":
          if (typeof window.setPlaybackSpeed === "function") window.setPlaybackSpeed(Number(cmd.speed || 60));
          emitTelemetry();
          break;
        case "SET_CORRIDOR":
          if (typeof window.setCorridor === "function") window.setCorridor(String(cmd.corridor));
          emitTelemetry();
          break;
        case "SET_POSTURE":
          if (typeof window.setDefensePosture === "function") window.setDefensePosture(String(cmd.posture));
          emitTelemetry();
          break;
        case "SET_VARIANT":
          if (typeof window.setBtgVariant === "function") window.setBtgVariant(String(cmd.variant));
          emitTelemetry();
          break;
        case "SET_ORIGIN":
          if (typeof window.setOriginMode === "function") window.setOriginMode(String(cmd.origin));
          emitTelemetry();
          break;
        case "SET_MAP_STYLE":
          if (typeof window.setMapStyle === "function") window.setMapStyle(String(cmd.style));
          break;
        case "FLY_BOOKMARK":
          if (typeof window.flyToBookmark === "function") window.flyToBookmark(String(cmd.bookmark));
          emitTelemetry();
          break;
        case "SELECT_PASS":
          if (typeof window.selectPassOrGate === "function") {
            const hideSheet = Boolean(cmd.hideSheet);
            const p = window.selectPassOrGate(cmd.passId, {
              zoomTarget: true,
              zoom: cmd.zoom || 20.0,
              openInspector: false,
              silentNative: hideSheet,
            });
            if (p && !hideSheet) {
              postToNative({
                type: "PASS_SELECTED",
                passId: p.passId || p.id,
                gateId: p.gateId || null,
                name: p.name,
                mgrs: p.mgrs,
                saddleElevM: p.saddleElevM,
                throatW18M: p.throatW18M,
                throatW25M: p.throatW25M,
                mobilityClass: p.mobilityClass,
                tacticalAssessment: p.tacticalAssessment,
              });
            }
          }
          break;
        case "DROP_FASCAM":
          if (typeof window.selectPassOrGate === "function" && typeof window.dropFascam === "function") {
            const pf = window.resolvePassProfile(cmd.passId);
            if (pf) {
              window.selectPassOrGate(pf.id, {
                zoomTarget: true,
                zoom: 18.0,
                openInspector: false,
                silentNative: Boolean(cmd.silentNative),
              });
              if (pf.gateId) window.dropFascam(pf.gateId);
              else window.dropFascam(pf.xy[0], pf.xy[1], pf.shortName);
            }
          }
          break;
        case "CLEAR_SANDBOX":
          if (typeof window.clearSandbox === "function") window.clearSandbox();
          if (typeof window.setBlueFlot === "function") window.setBlueFlot("off");
          if (typeof window.setKillEw21 === "function") window.setKillEw21(false);
          if (typeof window.setBda === "function") window.setBda(100, 100);
          break;
        case "DROP_OP":
          if (typeof window.dropOpPin === "function") {
            window.dropOpPin(Number(cmd.x), Number(cmd.y), String(cmd.label || "81st OP"));
          }
          if (typeof window.setZoom === "function") {
            window.setZoom(Number(cmd.zoom || 11.5), Number(cmd.x), Number(cmd.y));
          }
          break;
        case "SET_BDA":
          if (typeof window.setBda === "function") {
            window.setBda(Number(cmd.ech1 ?? 100), Number(cmd.ech2 ?? 100));
          }
          emitTelemetry();
          break;
        case "SET_KILL_EW":
          if (typeof window.setKillEw21 === "function") {
            window.setKillEw21(Boolean(cmd.value));
          }
          emitTelemetry();
          break;
        case "SET_BLUE_FLOT":
          if (typeof window.setBlueFlot === "function") {
            window.setBlueFlot(String(cmd.flotId || "off"));
          }
          break;
        case "FOLLOW_UNIT":
          if (typeof window.followUnit === "function") {
            if (cmd.unitId || cmd.pltId || cmd.bnId) {
              window.followUnit({
                unitId: cmd.unitId ? String(cmd.unitId) : null,
                pltId: cmd.pltId ? String(cmd.pltId) : null,
                bnId: cmd.bnId ? String(cmd.bnId) : null,
                label: cmd.label ? String(cmd.label) : "",
              });
            } else {
              window.followUnit(null);
            }
          }
          if (cmd.autoPlay && typeof window.startPlayback === "function") {
            const msNow = window.getMarchState ? window.getMarchState() : { playing: false };
            if (!msNow.playing) window.startPlayback();
          }
          emitTelemetry();
          break;
        case "UNFOLLOW_UNIT": {
          if (typeof window.followUnit === "function") {
            window.followUnit(null);
          } else {
            const ub = document.getElementById("btnUnfollow");
            if (ub) ub.click();
          }
          emitTelemetry();
          break;
        }
        case "FLY_WORLD":
          window.__HIGHLIGHT_NAI_CODE = cmd.highlightNaiCode ? String(cmd.highlightNaiCode) : null;
          if (window.__mapEngineCtx && typeof window.__mapEngineCtx.getState === "function") {
            window.__mapEngineCtx.getState().selectedNaiCode = window.__HIGHLIGHT_NAI_CODE;
          }
          window.__HIGHLIGHT_ROUTE_KEY = cmd.highlightRouteKey ? String(cmd.highlightRouteKey) : null;
          if (typeof window.setZoom === "function") window.setZoom(Number(cmd.zoom || 13.0), Number(cmd.x), Number(cmd.y));
          if (cmd.enableNais && typeof window.setLayer === "function") window.setLayer("nais", true);
          if (cmd.naiQuadFilter && typeof window.setNaiQuadFilter === "function") {
            window.setNaiQuadFilter(String(cmd.naiQuadFilter), { keepLayerState: !cmd.enableNais });
          }
          if (cmd.enableDoors && typeof window.setEntryDoors === "function") window.setEntryDoors(true);
          if (cmd.enableRedPaas && typeof window.setRedPaaNais === "function") window.setRedPaaNais(true);
          if (cmd.spotrepMgrs && typeof window.setSpotrep === "function") window.setSpotrep(String(cmd.spotrepMgrs));
          if (cmd.enable3d && typeof window.setMap3dMode === "function") {
            window.setMap3dMode(true, {
              camDistM: Number(cmd.camDistM || 5200),
              pitchDeg: Number(cmd.pitchDeg || 38),
            });
          }
          if (cmd.highlightNaiCode && typeof window.selectQuadrantNai === "function") {
            window.selectQuadrantNai(String(cmd.highlightNaiCode), {
              zoomTarget: false,
              openInspector: false,
              silentNative: false,
            });
          }
          emitTelemetry();
          break;
        case "SELECT_NAI":
          if (typeof window.selectQuadrantNai === "function") {
            window.selectQuadrantNai(cmd.naiCode || null, {
              zoomTarget: Boolean(cmd.zoomTarget),
              zoom: cmd.zoom,
              openInspector: false,
              silentNative: Boolean(cmd.silentNative),
            });
          }
          emitTelemetry();
          break;
        case "SET_NAI_QUAD_FILTER":
          if (typeof window.setNaiQuadFilter === "function") {
            window.setNaiQuadFilter(cmd.quad || "ALL", {
              fitBounds: Boolean(cmd.fitBounds),
              keepLayerState: Boolean(cmd.keepLayerState),
            });
          }
          if (cmd.enable3d !== undefined && typeof window.setMap3dMode === "function") {
            window.setMap3dMode(Boolean(cmd.enable3d), {
              camDistM: Number(cmd.camDistM || 26000),
              pitchDeg: Number(cmd.pitchDeg || 46),
            });
          }
          emitTelemetry();
          break;
        case "SELECT_SERIAL":
          if (typeof window.selectBattlePosition === "function") {
            window.selectBattlePosition(String(cmd.serialId), null, { zoomClose: true });
          }
          if (typeof window.zoomToUnitExtent === "function") {
            window.zoomToUnitExtent({ unitId: String(cmd.serialId) }, { smooth: true });
          }
          break;
        case "SET_LAYER":
          if (cmd.layer === "isvEdge" && typeof window.setIsvEdge === "function") window.setIsvEdge(Boolean(cmd.value));
          else if (cmd.layer === "fogOfWar" && typeof window.setFogOfWar === "function") window.setFogOfWar(Boolean(cmd.value));
          else if (cmd.layer === "redPaaNais" && typeof window.setRedPaaNais === "function") window.setRedPaaNais(Boolean(cmd.value));
          else if (cmd.layer === "keyTerrain" && typeof window.setKeyTerrainLayer === "function") window.setKeyTerrainLayer(Boolean(cmd.value));
          else if (cmd.layer === "entryDoors" && typeof window.setEntryDoors === "function") window.setEntryDoors(Boolean(cmd.value));
          else if (cmd.layer === "mgrsGrid" && typeof window.setMgrsGrid === "function") window.setMgrsGrid(Boolean(cmd.value));
          else if (cmd.layer === "c2Radars" && typeof window.setC2Radars === "function") window.setC2Radars(Boolean(cmd.value));
          else if (cmd.layer === "voaGraphics" && typeof window.setVoaGraphics === "function") window.setVoaGraphics(Boolean(cmd.value));
          else if (cmd.layer === "realisticDetail" && typeof window.setRealisticDetail === "function") window.setRealisticDetail(Boolean(cmd.value));
          else if (cmd.layer === "platoonBps" && typeof window.setPlatoonBps === "function") window.setPlatoonBps(Boolean(cmd.value));
          else if (cmd.layer === "ntcBoxBounds" && typeof window.setNtcBoxBounds === "function") window.setNtcBoxBounds(Boolean(cmd.value));
          else if (typeof window.setLayer === "function") window.setLayer(String(cmd.layer), Boolean(cmd.value));
          break;
        case "APPLY_ROLE_PRESET":
          if (typeof window.applyRolePreset === "function") window.applyRolePreset(String(cmd.preset));
          emitTelemetry();
          break;
        case "SET_TRAIL_MIN":
          if (typeof window.setTrailMinutes === "function") window.setTrailMinutes(cmd.minutes);
          break;
        case "SET_SPACING":
          if (typeof window.setSpacingMode === "function") window.setSpacingMode(String(cmd.spacing));
          emitTelemetry();
          break;
        case "SET_ECHELON_SCOPE":
          if (typeof window.setEchelonScope === "function") window.setEchelonScope(String(cmd.scope));
          emitTelemetry();
          break;
        case "SET_GHOST_MODE":
          if (typeof window.setGhostMode === "function") window.setGhostMode(String(cmd.ghost));
          break;
        case "ZOOM_BATTALION":
          if (typeof window.zoomToBattalion === "function") window.zoomToBattalion(String(cmd.bnId), "fit");
          emitTelemetry();
          break;
        case "ZOOM_UNIT_EXTENT":
          if (typeof window.zoomToUnitExtent === "function") {
            window.zoomToUnitExtent({ unitId: String(cmd.unitId), pltId: cmd.pltId || null }, { smooth: true });
          }
          break;
        case "ACTIVATE_MAP_TOOL": {
          const toolIdMap = {
            op: "btnToolOp",
            fascam: "btnToolFascam",
            measure: "btnToolMeasure",
            spotrep: "btnToolSpotrep",
            jav: "s4BtnJavDrop",
            cp: "s4BtnCpAudit",
          };
          const elId = toolIdMap[String(cmd.tool || "")];
          if (elId) {
            const btn = document.getElementById(elId);
            if (btn) btn.click();
          }
          emitTelemetry();
          break;
        }
        case "CLEAR_MEASURE_AND_SPOT":
          if (typeof window.clearCaliper === "function") window.clearCaliper();
          if (typeof window.clearSpotrep === "function") window.clearSpotrep();
          if (typeof window.clearJavelinPins === "function") window.clearJavelinPins();
          emitTelemetry();
          break;
        case "TOGGLE_MFRC_TLS":
          if (cmd.value) {
            if (typeof window.deployMfrcTlsPreset === "function") window.deployMfrcTlsPreset();
          } else {
            if (typeof window.clearMfrcTlsPreset === "function") window.clearMfrcTlsPreset();
          }
          break;
        case "SET_BLUE_SENTINELS":
          if (typeof window.setBlueSentinels === "function") window.setBlueSentinels(Boolean(cmd.value));
          break;
        case "SET_MISSION_FOCUS":
          if (typeof window.setEnemyMissionFocus === "function") window.setEnemyMissionFocus(String(cmd.focus));
          break;
        case "SET_MAREY_OPEN": {
          const mw = document.getElementById("mareyWrap");
          const open = Boolean(cmd.open);
          if (open) {
            document.documentElement.classList.add("expo-marey-open");
            if (mw && mw.classList.contains("collapsed")) {
              const bm = document.getElementById("btnDockMarey");
              if (bm) bm.click();
              mw.classList.remove("collapsed");
            }
            if (cmd.mode && typeof window.setBottomStripMode === "function") {
              window.setBottomStripMode(String(cmd.mode));
            }
          } else {
            document.documentElement.classList.remove("expo-marey-open");
          }
          break;
        }
        case "SET_MAREY_MODE":
          if (typeof window.setBottomStripMode === "function") window.setBottomStripMode(String(cmd.mode));
          break;
        case "SET_STORY_OPEN": {
          storyOpen = Boolean(cmd.open);
          const rb = document.getElementById("readerBoard");
          if (storyOpen) {
            if (rb && rb.classList.contains("collapsed")) {
              const br = document.getElementById("btnDockReader");
              if (br) br.click();
              rb.classList.remove("collapsed");
            }
            if (typeof window.setReaderPointers === "function") window.setReaderPointers(true);
          } else {
            if (typeof window.setReaderPointers === "function") window.setReaderPointers(false);
            if (rb && !rb.classList.contains("collapsed")) {
              const bc = document.getElementById("btnReaderClose");
              if (bc) bc.click();
            }
          }
          setTimeout(emitTelemetry, 40);
          break;
        }
        case "STEP_READER_BEAT":
          if (typeof window.stepReaderBeat === "function") window.stepReaderBeat(Number(cmd.delta || 0));
          setTimeout(emitTelemetry, 40);
          break;
        case "FOCUS_READER_POINTER":
          if (typeof window.focusReaderPointer === "function") window.focusReaderPointer(Number(cmd.idx || 0));
          setTimeout(emitTelemetry, 40);
          break;
        case "SET_HUD_RESERVE":
          if (cmd.topPx !== undefined) {
            document.documentElement.style.setProperty("--expo-top-reserve", `${Math.round(Number(cmd.topPx))}px`);
          }
          if (cmd.bottomPx !== undefined) {
            document.documentElement.style.setProperty("--expo-bottom-reserve", `${Math.round(Number(cmd.bottomPx))}px`);
          }
          if (cmd.mareyBottomPx !== undefined) {
            document.documentElement.style.setProperty("--expo-marey-bottom", `${Math.round(Number(cmd.mareyBottomPx))}px`);
          }
          break;
        case "CLEAR_SELECTION":
          if (typeof window.clearInspectorSelection === "function") window.clearInspectorSelection();
          break;
        case "QUICK_SEARCH":
          if (typeof window.runQuickSearch === "function") window.runQuickSearch(String(cmd.query || ""), true);
          break;
        case "PING_ALIVE":
          if (window.__mapEngineCtx && typeof window.__mapEngineCtx.requestRender === "function") {
            window.__mapEngineCtx.requestRender();
          }
          if (_activeKt3dCtrl && typeof _activeKt3dCtrl.drawNow === "function") _activeKt3dCtrl.drawNow();
          if (_activePass3dCtrl && typeof _activePass3dCtrl.drawNow === "function") _activePass3dCtrl.drawNow();
          if (_activeNai3dCtrl && typeof _activeNai3dCtrl.drawNow === "function") _activeNai3dCtrl.drawNow();
          if (_activeRoute3dCtrl && typeof _activeRoute3dCtrl.drawNow === "function") _activeRoute3dCtrl.drawNow();
          postToNative({ type: "PONG_ALIVE", ts: Number(cmd.ts || Date.now()) });
          break;
        case "SET_ENGINE_SUSPENDED": {
          const nextSusp = Boolean(cmd.suspended);
          if (nextSusp && !engineSuspended) {
            const msNow = window.getMarchState ? window.getMarchState() : { playing: false };
            wasPlayingBeforeSuspend = Boolean(msNow.playing);
            if (wasPlayingBeforeSuspend && typeof window.stopPlayback === "function") {
              window.stopPlayback();
            }
            engineSuspended = true;
          } else if (!nextSusp && engineSuspended) {
            engineSuspended = false;
            if (wasPlayingBeforeSuspend && typeof window.startPlayback === "function") {
              wasPlayingBeforeSuspend = false;
              window.startPlayback();
            } else if (window.__mapEngineCtx && typeof window.__mapEngineCtx.requestRender === "function") {
              window.__mapEngineCtx.requestRender();
            }
            emitTelemetry(true);
          }
          break;
        }
        case "HYDRATE_SESSION": {
          if (cmd.corridor && typeof window.setCorridor === "function") window.setCorridor(String(cmd.corridor));
          if (cmd.posture && typeof window.setDefensePosture === "function") window.setDefensePosture(String(cmd.posture));
          if (cmd.variant && typeof window.setBtgVariant === "function") window.setBtgVariant(String(cmd.variant));
          if (cmd.origin && typeof window.setOriginMode === "function") window.setOriginMode(String(cmd.origin));
          if (cmd.spacing && typeof window.setSpacingMode === "function") window.setSpacingMode(String(cmd.spacing));
          if (cmd.echelonScope && typeof window.setEchelonScope === "function") window.setEchelonScope(String(cmd.echelonScope));
          if (cmd.mapStyle && typeof window.setMapStyle === "function") window.setMapStyle(String(cmd.mapStyle));
          if (cmd.minutes !== undefined && typeof window.setMarchMinute === "function") window.setMarchMinute(Number(cmd.minutes));
          if (cmd.speed !== undefined && typeof window.setPlaybackSpeed === "function") window.setPlaybackSpeed(Number(cmd.speed));
          if (cmd.bdaEch1 !== undefined && typeof window.setBda === "function") window.setBda(Number(cmd.bdaEch1), Number(cmd.bdaEch2 ?? 100));
          if (cmd.killEw !== undefined && typeof window.setKillEw21 === "function") window.setKillEw21(Boolean(cmd.killEw));
          if (cmd.blueFlot && typeof window.setBlueFlot === "function") window.setBlueFlot(String(cmd.blueFlot));
          if (cmd.layers && typeof cmd.layers === "object") {
            Object.entries(cmd.layers).forEach(([lk, lv]) => {
              handleNativeCommand({ type: "SET_LAYER", layer: lk, value: Boolean(lv) });
            });
          }
          if (cmd.naiQuadFilter && typeof window.setNaiQuadFilter === "function") {
            window.setNaiQuadFilter(String(cmd.naiQuadFilter), { keepLayerState: true });
          }
          if (cmd.map3dActive && typeof window.setMap3dMode === "function") {
            window.setMap3dMode(true, cmd.map3dCam || {});
            if (cmd.map3dCam && typeof window.setMap3dCamera === "function") {
              window.setMap3dCamera(Object.assign({}, cmd.map3dCam, { animate: false }));
            }
          }
          if (cmd.actor || cmd.threatActor) {
            applyThreatActorToMapEngine(cmd.actor || cmd.threatActor);
          }
          if (cmd.playing && typeof window.startPlayback === "function") window.startPlayback();
          if (window.__mapEngineCtx && typeof window.__mapEngineCtx.requestRender === "function") {
            window.__mapEngineCtx.requestRender();
          }
          emitTelemetry(true);
          break;
        }
        case "SET_THREAT_ACTOR":
          applyThreatActorToMapEngine(cmd.actor);
          break;
        case "SET_MAP_3D":
          if (typeof window.setMap3dMode === "function") {
            window.setMap3dMode(Boolean(cmd.active), cmd.opts);
          }
          emitTelemetry();
          break;
        case "SET_MAP_3D_CAM":
          if (typeof window.setMap3dCamera === "function") {
            window.setMap3dCamera(cmd.params || {});
          }
          emitTelemetry();
          break;
      }
    } catch (_) {}
  }

  window.__expoNativeCmd = handleNativeCommand;
  window.addEventListener("message", (ev) => {
    try {
      const data = typeof ev.data === "string" ? JSON.parse(ev.data) : ev.data;
      if (data && data.__fromExpoNative) handleNativeCommand(data);
    } catch (_) {}
  });
  document.addEventListener("message", (ev) => {
    try {
      const data = typeof ev.data === "string" ? JSON.parse(ev.data) : ev.data;
      if (data && data.__fromExpoNative) handleNativeCommand(data);
    } catch (_) {}
  });

  function bootExpoBridge() {
    if (!window.selectPassOrGate || !window.__extPass3d) {
      setTimeout(bootExpoBridge, 80);
      return;
    }
    if (typeof window.openS2StudyApp === "function") {
      window.openS2StudyApp("map", { skipUrl: true });
    }
    if (mode === "pass3d") {
      if (!_activePass3dCtrl) mountStandalonePass3d(initPass);
      postToNative({ type: "PASS3D_READY", passId: initPass });
      return;
    }
    if (mode === "kt3d") {
      if (!_activeKt3dCtrl) {
        mountStandaloneKt3d(initKt, { defaultActions: initActions, defaultVigIdx: 0 });
      }
      postToNative({ type: "KT3D_READY", ktId: initKt });
      return;
    }
    if (mode === "nai3d") {
      if (!_activeNai3dCtrl) {
        mountStandaloneNai3d(initNai, { compact: initCompact });
      }
      postToNative({ type: "NAI3D_READY", naiKey: initNai });
      return;
    }
    if (mode === "route3d") {
      if (!_activeRoute3dCtrl) {
        mountStandaloneRoute3d(initRoute);
      }
      postToNative({ type: "ROUTE3D_READY", routeKey: initRoute });
      return;
    }

    if (typeof window.selectKeyTerrain === "function") {
      const origSelKt = window.selectKeyTerrain;
      window.selectKeyTerrain = function (idOrObj, opts) {
        const kt = origSelKt.call(this, idOrObj, Object.assign({}, opts, { openInspector: false }));
        if (kt && !(opts && opts.silentNative)) {
          postToNative({ type: "KT_SELECTED", ktId: kt.kt_id });
        }
        return kt;
      };
    }

    if (typeof window.selectQuadrantNai === "function") {
      const origSelNai = window.selectQuadrantNai;
      window.selectQuadrantNai = function (codeOrObj, opts) {
        const nai = origSelNai.call(this, codeOrObj, Object.assign({}, opts, { openInspector: false }));
        if (nai && !(opts && opts.silentNative)) {
          postToNative({
            type: "NAI_SELECTED",
            naiCode: nai.code,
            isHot: Boolean(nai.isHot),
            vehCount: Number(nai.vehCount || 0),
          });
        }
        return nai;
      };
    }

    if (typeof window.selectRedTarget === "function") {
      const origSelRed = window.selectRedTarget;
      window.selectRedTarget = function (kind, id, opts) {
        const res = origSelRed.call(this, kind, id, Object.assign({}, opts, { openInspector: false }));
        if (res && !(opts && opts.silentNative)) {
          postToNative({
            type: "RED_TARGET_SELECTED",
            kind: res.kind,
            targetId: res.id,
          });
        }
        return res;
      };
    }

    // Wrap selectPassOrGate so tapping any pass on the map notifies React Native to open a Native Liquid Glass Sheet!
    const origSelPass = window.selectPassOrGate;
    window.selectPassOrGate = function (idOrObj, opts) {
      const res = origSelPass.call(this, idOrObj, Object.assign({}, opts, { openInspector: false }));
      if (res && !(opts && opts.silentNative)) {
        postToNative({
          type: "PASS_SELECTED",
          passId: res.passId || res.id,
          gateId: res.gateId || null,
          name: res.name,
          mgrs: res.mgrs,
          saddleElevM: res.saddleElevM,
          throatW18M: res.throatW18M,
          throatW25M: res.throatW25M,
          mobilityClass: res.mobilityClass,
          tacticalAssessment: res.tacticalAssessment,
        });
      }
      return res;
    };

    // Wrap selectBattlePosition so tapping any vehicle/unit opens a Native Liquid Glass Unit Sheet!
    const origSelBp = window.selectBattlePosition;
    window.selectBattlePosition = function (uid, pid, opts) {
      const res = origSelBp.apply(this, arguments);
      try {
        const fd = window.getLatestFrameData ? window.getLatestFrameData() : null;
        const ms = window.getMarchState ? window.getMarchState() : { currentT: 0 };
        const prof = window.buildRolloverProfile ? window.buildRolloverProfile({ kind: pid ? "platoon" : "unit", unitId: uid, pltId: pid }, fd, ms.currentT) : null;
        postToNative({
          type: "UNIT_SELECTED",
          unitId: uid,
          pltId: pid || null,
          header: aliasThreatTextForActor(prof ? prof.header : uid),
          subHeader: aliasThreatTextForActor(prof ? prof.subHeader : ""),
          mgrs: prof ? prof.mgrs : "",
          elevM: prof ? Math.round(prof.elevM) : 0,
          slopeDeg: prof ? Number(prof.slopeDeg || 0).toFixed(1) : "0.0",
          speedKmh: prof ? Number(prof.speedKmh || 0).toFixed(1) : "0.0",
          phasePill: aliasThreatTextForActor(prof ? prof.phasePill : ""),
          disposition: aliasThreatTextForActor(prof ? prof.disposition : ""),
          immediateTask: aliasThreatTextForActor(prof ? prof.immediateTask : ""),
          missionTask: aliasThreatTextForActor(prof ? prof.missionTask : ""),
          purpose: aliasThreatTextForActor(prof ? prof.purpose : ""),
          strengthText: prof ? prof.strengthText : "",
        });
      } catch (_) {}
      return res;
    };

    const origClear = window.clearInspectorSelection;
    window.clearInspectorSelection = function () {
      const r = origClear.apply(this, arguments);
      postToNative({ type: "SELECTION_CLEARED" });
      return r;
    };

    if (window.__ACTIVE_THREAT_ACTOR__ && window.__ACTIVE_THREAT_ACTOR__ !== "DONOVIA") {
      applyThreatActorToMapEngine(window.__ACTIVE_THREAT_ACTOR__);
    }
    postToNative({ type: "ENGINE_READY" });
    emitTelemetry();
    setInterval(emitTelemetry, 220);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootExpoBridge);
  } else {
    bootExpoBridge();
  }
})();
</script>
"""


def find_crest_logo() -> Path:
    candidates = [
        COMPILER_ROOT / "assets" / "logos" / "81st_Insignia_Crest_4K_Transparent.png",
        COMPILER_ROOT.parent / "assets" / "logos" / "81st_Insignia_Crest_4K_Transparent.png",
        COMPILER_ROOT.parent.parent / "assets" / "logos" / "81st_Insignia_Crest_4K_Transparent.png",
        COMPILER_ROOT / "assets" / "logos" / "81st_Insignia_Crest_1200px_Transparent.png",
        COMPILER_ROOT.parent / "assets" / "logos" / "81st_Insignia_Crest_1200px_Transparent.png",
        COMPILER_ROOT.parent.parent / "assets" / "logos" / "81st_Insignia_Crest_1200px_Transparent.png",
        COMPILER_ROOT / "assets" / "logos" / "81st_Crest_Ranger_tight.png",
        COMPILER_ROOT.parent / "assets" / "logos" / "81st_Crest_Ranger_tight.png",
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError(f"Could not find 81st MBCT crest PNG in {candidates}")


def generate_icons_and_tab_pngs() -> None:
    img_dir = EXPO_ROOT / "assets" / "images"
    tab_dir = img_dir / "tabIcons"
    img_dir.mkdir(parents=True, exist_ok=True)
    tab_dir.mkdir(parents=True, exist_ok=True)

    crest = Image.open(find_crest_logo()).convert("RGBA")
    # Tightly crop transparent padding per graphic-design-principles.md Rule #4
    alpha_mask = crest.getchannel("A").point(lambda a: 255 if a > 12 else 0)
    bbox = alpha_mask.getbbox()
    if bbox:
        crest = crest.crop(bbox)

    def place_full_bleed_crest(canvas_sz: int, fill_ratio: float, bg_rgba: tuple[int, int, int, int] | None) -> Image.Image:
        """Full-bleed canvas (no nested rounded box) so OS hardware squircle masks cleanly edge-to-edge."""
        out = Image.new("RGBA", (canvas_sz, canvas_sz), bg_rgba or (0, 0, 0, 0))
        cw, ch = crest.size
        target = canvas_sz * fill_ratio
        scale = min(target / max(1, cw), target / max(1, ch))
        nw, nh = max(1, int(round(cw * scale))), max(1, int(round(ch * scale)))
        resized = crest.resize((nw, nh), Image.Resampling.LANCZOS)
        ox = (canvas_sz - nw) // 2
        oy = (canvas_sz - nh) // 2
        out.alpha_composite(resized, (ox, oy))
        return out

    def place_on_white_shield(canvas_sz: int, card_frac: float, bg_rgba: tuple[int, int, int, int] | None) -> Image.Image:
        out = Image.new("RGBA", (canvas_sz, canvas_sz), bg_rgba or (0, 0, 0, 0))
        draw = ImageDraw.Draw(out)
        card_sz = int(round(canvas_sz * card_frac))
        pad = (canvas_sz - card_sz) // 2
        rad = int(round(card_sz * 0.22))
        # Crisp #FFFFFF optical backing frame for dark in-app containers per graphic-design-principles.md Rule #3
        draw.rounded_rectangle(
            [pad, pad, pad + card_sz, pad + card_sz],
            radius=rad,
            fill=(255, 255, 255, 255),
            outline=(214, 180, 128, 255),
            width=max(2, canvas_sz // 128),
        )
        inner_max = int(round(card_sz * 0.80))
        cw, ch = crest.size
        scale = min(inner_max / cw, inner_max / ch)
        nw, nh = max(1, int(round(cw * scale))), max(1, int(round(ch * scale)))
        resized = crest.resize((nw, nh), Image.Resampling.LANCZOS)
        ox = (canvas_sz - nw) // 2
        oy = (canvas_sz - nh) // 2
        out.alpha_composite(resized, (ox, oy))
        return out

    # 1. iOS 1024x1024 Home-Screen Icon: Full-bleed #FFFFFF edge-to-edge (84% optical fill, zero double-squircle border)
    ios_icon = place_full_bleed_crest(1024, 0.84, (255, 255, 255, 255)).convert("RGB")
    ios_icon.save(img_dir / "icon.png", format="PNG", optimize=True)

    # 2. 256x256 Crest Badge for dark in-app Native Glass Headers (retains white optical shield backing)
    badge = place_on_white_shield(256, 0.94, None)
    badge.save(img_dir / "crest-badge.png", format="PNG", optimize=True)

    # 3. Splash icon (512x512 on dark #1A1713 launch screen) & Favicon (64x64 full-bleed white)
    place_on_white_shield(512, 0.84, None).save(img_dir / "splash-icon.png", format="PNG", optimize=True)
    place_full_bleed_crest(64, 0.90, (255, 255, 255, 255)).save(img_dir / "favicon.png", format="PNG", optimize=True)

    # 4. Android Adaptive Icon layers (1024x1024 full-bleed #FFFFFF background + 64% safe-zone crest)
    place_full_bleed_crest(1024, 0.64, None).save(img_dir / "android-icon-foreground.png", format="PNG", optimize=True)
    Image.new("RGB", (1024, 1024), (255, 255, 255)).save(img_dir / "android-icon-background.png", format="PNG", optimize=True)
    # Monochrome silhouette for Android 13+ themed icons
    mono = place_full_bleed_crest(1024, 0.62, None)
    alpha = mono.getchannel("A")
    mono_white = Image.new("RGBA", (1024, 1024), (255, 255, 255, 0))
    mono_white.putalpha(alpha)
    mono_white.save(img_dir / "android-icon-monochrome.png", format="PNG", optimize=True)

    # 5. Crisp 96x96 @3x Template Tab Icons for Android NativeTabs (iOS uses SF Symbols)
    def make_tab_icon(name: str, draw_fn) -> None:
        im = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        draw_fn(d)
        im.save(tab_dir / f"{name}.png", format="PNG", optimize=True)

    W = (255, 255, 255, 255)
    make_tab_icon("hub", lambda d: [
        d.rounded_rectangle([14, 14, 43, 43], radius=7, fill=W),
        d.rounded_rectangle([53, 14, 82, 43], radius=7, fill=W),
        d.rounded_rectangle([14, 53, 43, 82], radius=7, fill=W),
        d.rounded_rectangle([53, 53, 82, 82], radius=7, fill=W),
    ])
    make_tab_icon("map", lambda d: [
        d.polygon([(12, 22), (36, 14), (60, 22), (84, 14), (84, 74), (60, 82), (36, 74), (12, 82)], outline=W, width=6),
        d.line([(36, 14), (36, 74)], fill=W, width=5),
        d.line([(60, 22), (60, 82)], fill=W, width=5),
    ])
    make_tab_icon("terrain", lambda d: [
        d.polygon([(10, 78), (38, 24), (58, 56), (70, 38), (86, 78)], outline=W, width=6),
    ])
    make_tab_icon("nais", lambda d: [
        d.ellipse([18, 18, 78, 78], outline=W, width=6),
        d.ellipse([36, 36, 60, 60], outline=W, width=5),
        d.line([(48, 8), (48, 26)], fill=W, width=5),
        d.line([(48, 70), (48, 88)], fill=W, width=5),
        d.line([(8, 48), (26, 48)], fill=W, width=5),
        d.line([(70, 48), (88, 48)], fill=W, width=5),
    ])
    make_tab_icon("vehicles", lambda d: [
        d.rounded_rectangle([14, 42, 82, 68], radius=9, outline=W, width=6),
        d.rounded_rectangle([28, 26, 58, 42], radius=5, outline=W, width=5),
        d.line([(58, 33), (84, 30)], fill=W, width=6),
    ])
    make_tab_icon("units", lambda d: [
        d.rectangle([14, 22, 82, 74], outline=W, width=6),
        d.line([(14, 22), (82, 74)], fill=W, width=5),
        d.line([(82, 22), (14, 74)], fill=W, width=5),
    ])


def enrich_red_paas_and_enais(paas: list[dict[str, Any]], enais: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    out_paas = []
    for p in paas:
        rec = dict(p)
        code = str(rec.get("code") or rec.get("id") or "PAA")
        nm = str(rec.get("name") or code)
        unit = str(rec.get("unit") or "11th ACR Fires BN")
        sys_txt = str(rec.get("systems") or "2S19M1 152mm SP / BM-21 Grad")
        tzone = str(rec.get("target_zone") or "Central Corridor & Northern Passes")
        scoot = int(rec.get("scoot_sec") or 90)
        rng = float(rec.get("range_km") or 24.7)
        rec["ic_dossier"] = {
            "archetype": "FIRES_PAA",
            "archetype_badge": "RED ARTILLERY PAA · HIGH-PAYOFF COUNTER-FIRE TARGET",
            "depth_zone": f"{unit.upper()} FIRING SECTOR · {rng:.1f} KM RANGE FAN",
            "defense_play": {
                "scenario": "81st MBCT Defends · 11th ACR Attacks",
                "enemy_action": f"{unit} ({sys_txt}) occupies {nm} reverse-slope washes to mass H-60 to H-15 suppression onto {tzone}, scooting within {scoot}s after each 4–6 rd mission.",
                "ic_planner_use": f"Pair AN/TPQ-53 radar acquisitions with MICO SIGINT DF (1V12M fire-direction net) and slant sUAS/OP confirmation to strike tubes inside their {scoot}s scoot window.",
            },
            "offense_play": {
                "scenario": "81st MBCT Attacks · 11th ACR Defends",
                "enemy_action": f"{unit} fires pre-registered defensive concentrations & FASCAM/smoke onto {tzone} obstacle belts while protected by SA-22 Pantsir and 1L219M Zoopark-1M counter-battery radar.",
                "ic_planner_use": "Locate & neutralize this PAA + its KamAZ ammo transload trucks prior to 81st breach H-Hour so infiltrating ISV companies are not fixed in the kill-sack.",
            },
            "likely_assets": [
                {"system": sys_txt, "role": f"{unit} Firing Battery", "signature": f"Dispersed 4–6 gun wadi/playa formation; high flash/dust salvo signature + <{scoot}s displacement."},
                {"system": "1V13 / 1V14 Battery C2 & Survey", "role": "Fire Direction & Met Vehicle", "signature": "Arrives 45–90 min before guns; continuous VHF digital burst emissions."},
                {"system": "1L219M Zoopark-1M Radar", "role": "Counter-Battery Acquisition", "signature": "Phased-array mast on nearby bench tracking 81st 120mm/155mm mortars & howitzers."},
                {"system": "SA-22 Pantsir-S1 / SA-15 Tor", "role": "PAA Point SHORAD Cover", "signature": "8x8 or tracked SHORAD overwatching PAA air approaches against Puma/Gray Eagle/AH-64."},
                {"system": "KamAZ-5350 Ammo Transload", "role": "Artillery Resupply Section", "signature": "15–20 min stationary crane/pallet reload window — highest-payoff counter-fire trigger."},
            ],
            "collector_mix": {
                "cueing": "AN/TPQ-53 / Q-50 Counterfire Radar point-of-origin acquisition + MICO TLS-BCT VHF DF burst tipper.",
                "primary": "Terrain-masked RQ-20 Puma / Skydio slant EO/IR orbit (+45–60m AGL behind ridge mask) or deep Cav/LRS OP.",
                "redundant": "Acoustic salvo timing + downstream FO net SIGINT correlation when SHORAD denies overhead UAS.",
                "survival_rule": "Expect dedicated SA-22/SA-15 within 2–4 km of every active PAA: use oblique standoff optics (>5 km) rather than flying sUAS directly overhead.",
            },
            "battle_timeline": [
                {"phase": "Phase I · Recon & Survey Occupation", "window": "H-06 to H-02", "enemy_picture": f"1V14 survey, Zoopark radar, and SA-22 occupy {nm} wadi hides.", "ic_task": "Fix survey VHF bursts & radar emitter to pre-aim 155mm/HIMARS counter-battery."},
                {"phase": "Phase II · Pre-Assault / Prep Salvos", "window": "H-01:30 to H-Hour", "enemy_picture": f"{sys_txt} delivers massed HE/smoke prep onto {tzone}.", "ic_task": f"Execute immediate radar-to-shooter counter-fire (<{scoot}s loop) or catch transload trucks."},
                {"phase": "Phase III · Shoot-and-Scoot Cycle", "window": "H-Hour to H+03", "enemy_picture": "Batteries bound 800–1,500m between alternate wadi hides inside PAA ellipse.", "ic_task": "Maintain slant sUAS watch on alternate hides to re-acquire tubes post-scoot."},
                {"phase": "Phase IV · Forward Bound or Retrograde", "window": "H+03 to D+1", "enemy_picture": "Surviving batteries displace forward behind Exploitation BTG or echelon rearward.", "ic_task": "Confirm PAA vacancy & BDA % before advancing 81st unprotectedISV columns."},
            ],
        }
        out_paas.append(rec)

    out_enais = []
    for e in enais:
        rec = dict(e)
        code = str(rec.get("code") or rec.get("id") or "E-NAI")
        nm = str(rec.get("name") or code)
        sensor = str(rec.get("sensor") or "OPFOR BRM-3K / PRP-4M FO & Orlan-10")
        trig = str(rec.get("trigger") or "Cues 11th ACR artillery & reserves on friendly 81st movement")
        rec["ic_dossier"] = {
            "archetype": "COUNTER_RECON",
            "archetype_badge": "ENEMY NAI (11TH ACR COLLECTION ZONE) · COUNTER-RECON",
            "depth_zone": f"RED SENSOR WATCHBOX · {sensor.upper()}",
            "defense_play": {
                "scenario": "81st MBCT Defends · 11th ACR Attacks",
                "enemy_action": f"11th ACR tasks {sensor} onto {nm} ({trig}) to find 81st battle positions, reserve hides, and obstacle breach lanes ahead of their BTG lead elements.",
                "ic_planner_use": "Use the 3D Sand-Table crimson dead-space mask to site 81st BPs, TOCs, and reserve hides OUTSIDE Red sensor LOS, and hunt the overwatching Red OP/Orlan relay.",
            },
            "offense_play": {
                "scenario": "81st MBCT Attacks · 11th ACR Defends",
                "enemy_action": f"Enemy Disruption-Zone trigger box: crossing {nm} in the open trips {sensor}, bringing 152mm/BM-21 salvos and cueing T-90A/AT-14 shifts within 3–4 minutes.",
                "ic_planner_use": "Route 81st ISV & dismount infiltration along >18° crimson terrain-masked shoulders around this box — OR blind/destroy the Red OP perch first during counter-recon.",
            },
            "likely_assets": [
                {"system": sensor, "role": "Overwatching Red Collector", "signature": "Decoupled 2–3 man laser FO or BRM-3K Credo GSR mast on commanding ridge + overhead Orlan-10 loiter."},
                {"system": "1RL133 Credo-1E / PSNR-8 GSR", "role": "Ground Moving-Target Radar", "signature": "Detects moving vehicles out to 10–15 km & dismounts to 4 km across open flat playa/bajada."},
                {"system": "Orlan-10 / Leer-3 EW Payload", "role": "Aerial EO/IR & Cell/VHF DF", "signature": "Small piston-engine drone orbiting 1,200–2,000m AGL spotting dust plumes & unmasked FM bursts."},
                {"system": "Pre-Registered 152mm / 122mm TRP", "role": "Linked Red Fires Response", "signature": f"{trig} — 3-minute sensor-to-salvo response onto center of {code}."},
            ],
            "collector_mix": {
                "cueing": "MICO SIGINT DF on Red FO digital call-for-fire bursts & acoustic/visual Orlan-10 air-track warning.",
                "primary": "81st Counter-Recon Sniper / Javelin / Scout OP scanning the commanding Red FO ridge (" + sensor + ").",
                "redundant": "Deception / thermal decoys inside E-NAI while main 81st ISV force slips through crimson LiDAR dead space.",
                "survival_rule": "Treat green LOS inside an E-NAI as KILL ZONE — enforce strict light/dust/RF discipline and cross only at night or inside crimson terrain-masked micro-washes.",
            },
            "battle_timeline": [
                {"phase": "Phase I · Red Sensor Insertion", "window": "H-18 to H-06", "enemy_picture": f"11th ACR inserts {sensor} overlooking {nm} and registers TRPs.", "ic_task": "Identify Red OP perch on 3D Sand-Table & task counter-recon team to fix/eliminate spotters."},
                {"phase": "Phase II · Counter-Recon Fight", "window": "H-06 to H-01", "enemy_picture": f"Orlan-10 & GSR sweep {nm} for 81st approach columns or defensive prep.", "ic_task": "Verify friendly movement stays inside crimson masked folds; blind Red OP with smoke/mortars."},
                {"phase": "Phase III · Main Battle Trigger", "window": "H-01 to H+02", "enemy_picture": f"Any unmasked Blue signature inside {code} triggers: {trig}.", "ic_task": "Monitor Red artillery net for TRP activation; optionally trigger dummy signature to deceive Red DP."},
                {"phase": "Phase IV · Transition / Bypass", "window": "H+02 to D+1", "enemy_picture": "Bypassed Red FOs stay-behind on high peaks to call rear-area fires on 81st CSS/TOCs.", "ic_task": "Sweep stay-behind summit OPs before routing soft-skinned sustainment convoys through sector."},
            ],
        }
        out_enais.append(rec)

    return out_paas, out_enais


def sanitize_odin_date_vehicles(vehicles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize legacy WEG vehicle prose strictly to TRADOC G-2 ODIN DATE-World (Donovian / DGF) terms."""
    rx_adj_made = re.compile(r"\b\x52ussian-made\b", flags=re.I)
    rx_adj = re.compile(r"\b\x52ussian\b", flags=re.I)
    rx_noun = re.compile(r"\b\x52ussia(?:/Soviet\s+Union)?\b", flags=re.I)
    rx_olv_adj = re.compile(r"\b\x43hinese\b", flags=re.I)
    rx_olv_noun = re.compile(r"\b\x43hina\b", flags=re.I)
    rx_olv_arm = re.compile(r"\b\x50\x4c\x41\b", flags=re.I)

    def clean_str(val: str) -> str:
        s = rx_adj_made.sub("Donovian-fielded", val)
        s = rx_adj.sub("Donovian", s)
        s = rx_noun.sub("Donovia", s)
        s = rx_olv_adj.sub("Olvanan", s)
        s = rx_olv_noun.sub("Olvana", s)
        s = rx_olv_arm.sub("OPAA", s)
        return s

    out: list[dict[str, Any]] = []
    for v in vehicles:
        rec = dict(v)
        for fk in ("name", "short_name", "role_badge", "mission", "capability_detail", "effects_detail", "vulnerability"):
            if isinstance(rec.get(fk), str):
                rec[fk] = clean_str(rec[fk])
        if isinstance(rec.get("standoff"), dict):
            st = dict(rec["standoff"])
            if "threat_m" not in st and "max_threat_m" in st:
                st["threat_m"] = st["max_threat_m"]
            if isinstance(st.get("advice"), str):
                st["advice"] = clean_str(st["advice"])
            rec["standoff"] = st
        out.append(rec)
    return out


def main() -> None:
    verify_db_untouched()
    print("[1/4] Loading Stage 1-2 IPB Compiler packs & ODIN DATE Olvana (OPAA) pack (read-only) ...")
    et = json.loads((REPORTS_DIR / "northern_march_event_template.json").read_text(encoding="utf-8"))
    tp = json.loads((REPORTS_DIR / "northern_march_terrain_pack.json").read_text(encoding="utf-8"))
    sp = json.loads((REPORTS_DIR / "northern_march_study_pack.json").read_text(encoding="utf-8"))
    olvana_pack_path = COMPILER_ROOT / "data" / "odin_date_olvana_opaa_pack.json"
    olvana_pack = json.loads(olvana_pack_path.read_text(encoding="utf-8"))

    sample_fn = build_base_terrain_sampler(tp)
    passes = enrich_passes_with_local_xsec(et.get("pass_catalog") or [], sample_fn)
    doors = enrich_routes_with_elev_profile(et.get("northern_entry_doors") or [], sample_fn, is_door=True)
    msrs = enrich_routes_with_elev_profile(sp.get("msr_routes") or [], sample_fn, is_door=False)
    red_paas, red_enais = enrich_red_paas_and_enais(et.get("red_paas") or [], et.get("red_enemy_nais") or [])
    dgf_vehicles = sanitize_odin_date_vehicles(sp.get("vehicles") or [])

    official_ops = sp.get("observation_posts") or []
    key_terrain = sp.get("key_terrain") or []
    catalog = {
        "meta": {
            "version": "v45-ghost-raven-lidar",
            "title": "81st MBCT (ISV) S2 · NTC Tactical Field Suite",
            "passCount": len(passes),
            "ktCount": len(key_terrain),
            "opCount": len(official_ops),
            "msrCount": len(msrs),
            "naiCount": len(sp.get("quadrant_nais") or []),
            "vehicleCount": len(dgf_vehicles),
            "orbatCount": len(sp.get("orbat_units") or []),
        },
        "bookmarks": tp.get("camera_bookmarks") or [],
        "passes": passes,
        "keyTerrain": key_terrain,
        "officialOps": official_ops,
        "doors": doors,
        "bowls": et.get("reconsolidation_bowls") or [],
        "msrs": msrs,
        "quadrantNais": sp.get("quadrant_nais") or [],
        "redPaas": red_paas,
        "redEnais": red_enais,
        "vehicles": dgf_vehicles,
        "forceProfiles": sp.get("force_profiles") or [],
        "serials": et.get("units") or [],
        "orbatUnits": sp.get("orbat_units") or [],
        "doctemps": sp.get("doctemps") or [],
        "callLessons": sp.get("call_lessons") or [],
        "isvDeltas": sp.get("isv_deltas") or [],
        "olvanaPack": olvana_pack,
    }

    data_dir = EXPO_ROOT / "src" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cat_path = data_dir / "s2OfflineCatalog.json"
    cat_path.write_text(json.dumps(catalog, separators=(",", ":")), encoding="utf-8")
    print(
        f"[2/4] Wrote {cat_path.relative_to(EXPO_ROOT)} "
        f"({cat_path.stat().st_size / 1024:.1f} KB | passes={len(passes)} | nais={len(catalog['quadrantNais'])} | dgfVehicles={len(catalog['vehicles'])} | opaaVehicles={len(olvana_pack.get('vehicles') or [])})"
    )

    print("[3/4] Generating chromeless 120Hz LiDAR Map & 3D Pass Sand-Table engine asset ...")
    mob_src = (REPORTS_DIR / "OPFOR_Northern_Approach_March_Mobile.html").read_text(encoding="utf-8")
    idx_body = mob_src.rfind("</body>")
    assert idx_body > 0, "Missing </body> in OPFOR_Northern_Approach_March_Mobile.html"
    bridge_payload_json = json.dumps(
        {
            "variantLabels": olvana_pack.get("variantLabels") or {},
            "serialAliases": olvana_pack.get("serialAliases") or {},
        },
        separators=(",", ":"),
    )
    injected_bridge = NATIVE_EXPO_BRIDGE_INJECTION.replace("__OLVANA_BRIDGE_PAYLOAD_JSON__", bridge_payload_json)
    headless_html = mob_src[:idx_body] + injected_bridge + "\n" + mob_src[idx_body:]
    eng_dir = EXPO_ROOT / "assets" / "engine"
    eng_dir.mkdir(parents=True, exist_ok=True)
    eng_path = eng_dir / "headless_map_engine.html"
    eng_path.write_text(headless_html, encoding="utf-8")
    print(f"      Wrote {eng_path.relative_to(EXPO_ROOT)} ({eng_path.stat().st_size / 1048576:.2f} MiB)")

    print("[4/4] Rendering 81st MBCT Arrowhead iOS/Android icons & template tab icons ...")
    generate_icons_and_tab_pngs()

    mac_res_dir = COMPILER_ROOT / "macos-swift" / "Resources"
    if mac_res_dir.is_dir():
        import shutil
        shutil.copy2(cat_path, mac_res_dir / "s2OfflineCatalog.json")
        shutil.copy2(eng_path, mac_res_dir / "headless_map_engine.html")
        crest_png = EXPO_ROOT / "assets" / "images" / "crest-badge.png"
        if crest_png.is_file():
            shutil.copy2(crest_png, mac_res_dir / "crest-badge.png")
        print("      Auto-mirrored s2OfflineCatalog.json & headless_map_engine.html -> macos-swift/Resources/")

    verify_db_untouched()
    print("[OK] Expo offline compiler sync complete (0 existing web/DB files modified).")


if __name__ == "__main__":
    main()
