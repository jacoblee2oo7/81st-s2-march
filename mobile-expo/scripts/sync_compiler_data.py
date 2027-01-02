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
    box-sizing: border-box;
    overflow: hidden;
  }
  html.expo-pass3d-only #expoPass3dFullHost {
    display: flex !important;
  }
  #expoPass3dFullHost .p3d-card {
    flex: 1 1 0% !important;
    min-height: 0 !important;
    max-height: 100% !important;
    height: 100% !important;
    margin: 0 !important;
    background: transparent !important;
    border: none !important;
    padding: 2px !important;
    display: flex !important;
    flex-direction: column !important;
    gap: 4px !important;
    box-sizing: border-box !important;
    overflow: hidden !important;
  }
  #expoPass3dFullHost .p3d-bar {
    flex: 0 0 auto !important;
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
    flex: 1 1 0% !important;
    min-height: 0 !important;
    position: relative !important;
  }
  #expoPass3dFullHost .p3d-canvas,
  #expoPass3dFullHost .p3d-card.study-lg .p3d-canvas {
    position: absolute !important;
    inset: 0 !important;
    width: 100% !important;
    height: 100% !important;
    display: block !important;
  }
  #expoPass3dFullHost .p3d-hint {
    flex: 0 0 auto !important;
  }
  #expoPass3dFullHost .p3d-expand-btn {
    display: none !important;
  }
  html.expo-3d-immersive #expoPass3dFullHost {
    padding: 0 !important;
  }

  /* High-Contrast Smoked Tactical Obsidian Right-Click Context Menu (>= 7:1 over pale desert topo) */
  .ctx-menu,
  #appShell .ctx-menu,
  #appShell[data-ui-theme="vellum"] .ctx-menu,
  #appShell[data-apple-glass="1"] .ctx-menu {
    background: rgba(18, 16, 13, 0.95) !important;
    backdrop-filter: blur(16px) saturate(140%) !important;
    -webkit-backdrop-filter: blur(16px) saturate(140%) !important;
    border: 1px solid rgba(245, 158, 11, 0.42) !important;
    border-radius: 10px !important;
    padding: 6px !important;
    box-shadow: 0 14px 36px rgba(0, 0, 0, 0.62), 0 0 0 1px rgba(255, 255, 255, 0.06) inset !important;
    min-width: 248px !important;
    max-width: 320px !important;
    color: #F5F5F4 !important;
  }
  .ctx-menu .ctx-hdr {
    padding: 7px 10px !important;
    border-bottom: 1px solid rgba(245, 158, 11, 0.24) !important;
    margin-bottom: 4px !important;
    background: rgba(255, 255, 255, 0.035) !important;
    border-radius: 6px 6px 2px 2px !important;
  }
  .ctx-menu .ctx-hdr-title {
    font-size: 13px !important;
    font-weight: 800 !important;
    color: #FFFBEB !important;
    line-height: 1.28 !important;
    letter-spacing: 0.01em !important;
  }
  .ctx-menu .ctx-mgrs-accent {
    color: #F59E0B !important;
    font-family: var(--mono, ui-monospace, Menlo, monospace) !important;
    font-weight: 800 !important;
  }
  .ctx-menu .ctx-hdr-sub {
    font-family: var(--mono, ui-monospace, Menlo, monospace) !important;
    font-size: 11.2px !important;
    font-weight: 600 !important;
    color: #D6D3D1 !important;
    margin-top: 2.5px !important;
    line-height: 1.25 !important;
  }
  .ctx-menu .ctx-item {
    display: flex !important;
    align-items: center !important;
    justify-content: space-between !important;
    gap: 12px !important;
    width: 100% !important;
    background: transparent !important;
    border: 1px solid transparent !important;
    border-radius: 7px !important;
    color: #F5F5F4 !important;
    padding: 6.5px 10px !important;
    font-size: 12.5px !important;
    font-weight: 600 !important;
    line-height: 1.25 !important;
    text-align: left !important;
    cursor: pointer !important;
    transition: background 0.12s ease, border-color 0.12s ease, color 0.12s ease !important;
  }
  .ctx-menu .ctx-item:hover,
  .ctx-menu .ctx-item:focus-visible {
    background: rgba(245, 158, 11, 0.18) !important;
    border-color: rgba(245, 158, 11, 0.36) !important;
    color: #FFFBEB !important;
  }
  .ctx-menu .ctx-hint {
    font-family: var(--mono, ui-monospace, Menlo, monospace) !important;
    font-size: 11px !important;
    font-weight: 700 !important;
    color: #E7E5E4 !important;
    background: rgba(255, 255, 255, 0.08) !important;
    border: 1px solid rgba(255, 255, 255, 0.16) !important;
    border-radius: 5px !important;
    padding: 1.5px 6.5px !important;
    line-height: 1.2 !important;
    flex-shrink: 0 !important;
  }
  .ctx-menu .ctx-item.danger {
    color: #FCA5A5 !important;
  }
  .ctx-menu .ctx-item.danger .ctx-hint {
    color: #FECACA !important;
    background: rgba(239, 68, 68, 0.18) !important;
    border-color: rgba(239, 68, 68, 0.42) !important;
  }
  .ctx-menu .ctx-item.danger:hover,
  .ctx-menu .ctx-item.danger:focus-visible {
    background: rgba(239, 68, 68, 0.22) !important;
    border-color: rgba(239, 68, 68, 0.54) !important;
    color: #FEE2E2 !important;
  }
  .ctx-menu .ctx-item.emerald {
    color: #6EE7B7 !important;
  }
  .ctx-menu .ctx-item.emerald .ctx-hint {
    color: #A7F3D0 !important;
    background: rgba(16, 185, 129, 0.18) !important;
    border-color: rgba(16, 185, 129, 0.42) !important;
  }
  .ctx-menu .ctx-item.emerald:hover,
  .ctx-menu .ctx-item.emerald:focus-visible {
    background: rgba(16, 185, 129, 0.22) !important;
    border-color: rgba(16, 185, 129, 0.54) !important;
    color: #D1FAE5 !important;
  }
  .ctx-menu .ctx-sep {
    height: 1px !important;
    background: rgba(255, 255, 255, 0.12) !important;
    margin: 4px 4px !important;
  }
  html.expo-headless-map .toast {
    background: rgba(18, 16, 13, 0.94) !important;
    color: #FFFBEB !important;
    border: 1px solid rgba(245, 158, 11, 0.45) !important;
    border-radius: 8px !important;
    bottom: calc(var(--expo-bottom-reserve, 180px) + 12px) !important;
  }
</style>
<script>
(function () {
  "use strict";
  if (typeof window !== "undefined" && window.location && window.location.protocol === "blob:") {
    try {
      const _origRep = window.history.replaceState;
      const _origPush = window.history.pushState;
      window.history.replaceState = function (st, ttl, u) {
        try { return _origRep.call(this, st, ttl, u); } catch (_) {}
      };
      window.history.pushState = function (st, ttl, u) {
        try { return _origPush.call(this, st, ttl, u); } catch (_) {}
      };
    } catch (_) {}
  }
  const sp = new URLSearchParams(window.__GFE_QUERY__ || window.location.search || "");
  let mode = (window.__EXPO_INIT_MODE || sp.get("mode") || "map").toLowerCase();
  const initPass = window.__EXPO_INIT_PASS || sp.get("pass") || "PASS_BARIUM";
  const initKt = window.__EXPO_INIT_KT || sp.get("kt") || "K8";
  const initNai = window.__EXPO_INIT_NAI || sp.get("nai") || "QNAI:NAI 204";
  const initRoute = window.__EXPO_INIT_ROUTE || sp.get("route") || "MSR:RTE_EAST_OUTLET_TO_OPFOR_WASH";
  const initActions = Boolean(window.__EXPO_INIT_ACTIONS || sp.get("actions") === "1");
  const initCompact = Boolean(window.__EXPO_INIT_COMPACT || sp.get("compact") === "1");
  const rawInitActor = String(window.__ACTIVE_THREAT_ACTOR__ || sp.get("actor") || "DONOVIA").toUpperCase();
  window.__ACTIVE_THREAT_ACTOR__ = rawInitActor === "OLVANA" ? "OLVANA" : "DONOVIA";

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
  let _lastStandaloneSpec = null;
  let _hostResizeObs = null;

  function attachStandaloneResizeObserver(host) {
    if (!host || typeof ResizeObserver !== "function") return;
    if (_hostResizeObs) {
      try { _hostResizeObs.disconnect(); } catch (_) {}
    }
    _hostResizeObs = new ResizeObserver(() => {
      const ctrl = _activePass3dCtrl || _activeKt3dCtrl || _activeNai3dCtrl || _activeRoute3dCtrl;
      if (ctrl && typeof ctrl.drawNow === "function") {
        requestAnimationFrame(() => ctrl.drawNow());
      }
    });
    _hostResizeObs.observe(host);
  }

  window.__onHiLidarPatchesHydrated = function () {
    if (window.__extPass3d && typeof window.__extPass3d.clear3dMeshCaches === "function") {
      window.__extPass3d.clear3dMeshCaches();
    }
    if (!document.documentElement.classList.contains("expo-pass3d-only") || !_lastStandaloneSpec) return;
    const spec = _lastStandaloneSpec;
    if (spec.kind === "pass") mountStandalonePass3d(spec.id);
    else if (spec.kind === "kt") mountStandaloneKt3d(spec.id, spec.opts);
    else if (spec.kind === "nai") mountStandaloneNai3d(spec.id, spec.opts);
    else if (spec.kind === "route") mountStandaloneRoute3d(spec.id, spec.opts);
  };

  function mountStandalonePass3d(passIdOrName) {
    if (!window.__extPass3d || typeof window.resolvePassProfile !== "function") return;
    _lastStandaloneSpec = { kind: "pass", id: passIdOrName };
    let host = document.getElementById("expoPass3dFullHost");
    if (!host) {
      host = document.createElement("div");
      host.id = "expoPass3dFullHost";
      (document.getElementById("appShell") || document.body).appendChild(host);
    }
    const prof = window.resolvePassProfile(passIdOrName) || window.resolvePassProfile("PASS_BARIUM");
    if (prof) {
      _activeKt3dCtrl = null; _activeNai3dCtrl = null; _activeRoute3dCtrl = null;
      _activePass3dCtrl = window.__extPass3d.mountInteractivePass3dCard(host, prof, { large: true });
      host.querySelectorAll(".p3d-pill").forEach((btn) => {
        if ((btn.textContent || "").trim() === "2D Route") {
          btn.textContent = "2D";
        }
      });
      attachStandaloneResizeObserver(host);
    }
  }

  function mountStandaloneKt3d(ktId, opts) {
    if (!window.__extPass3d || typeof window.resolveKeyTerrain !== "function") return;
    _lastStandaloneSpec = { kind: "kt", id: ktId, opts };
    let host = document.getElementById("expoPass3dFullHost");
    if (!host) {
      host = document.createElement("div");
      host.id = "expoPass3dFullHost";
      (document.getElementById("appShell") || document.body).appendChild(host);
    }
    const kt = window.resolveKeyTerrain(ktId) || window.resolveKeyTerrain("K8");
    if (kt && typeof window.__extPass3d.mountInteractiveKeyTerrain3dCard === "function") {
      _activePass3dCtrl = null; _activeNai3dCtrl = null; _activeRoute3dCtrl = null;
      _activeKt3dCtrl = window.__extPass3d.mountInteractiveKeyTerrain3dCard(
        host,
        kt,
        Object.assign({ large: true }, opts || {})
      );
      attachStandaloneResizeObserver(host);
    }
  }

  function mountStandaloneNai3d(naiKey, opts) {
    if (!window.__extPass3d || typeof window.__extPass3d.mountInteractiveNai3dCard !== "function") return;
    _lastStandaloneSpec = { kind: "nai", id: naiKey, opts };
    let host = document.getElementById("expoPass3dFullHost");
    if (!host) {
      host = document.createElement("div");
      host.id = "expoPass3dFullHost";
      (document.getElementById("appShell") || document.body).appendChild(host);
    }
    _activePass3dCtrl = null; _activeKt3dCtrl = null; _activeRoute3dCtrl = null;
    _activeNai3dCtrl = window.__extPass3d.mountInteractiveNai3dCard(
      host,
      naiKey || "QNAI:NAI 204",
      Object.assign({ large: true, inExpandedModal: true }, opts || {})
    );
    attachStandaloneResizeObserver(host);
  }

  function mountStandaloneRoute3d(routeKey, opts) {
    if (!window.__extPass3d || typeof window.__extPass3d.mountInteractiveRouteOrBowl3dCard !== "function") return;
    _lastStandaloneSpec = { kind: "route", id: routeKey, opts };
    let host = document.getElementById("expoPass3dFullHost");
    if (!host) {
      host = document.createElement("div");
      host.id = "expoPass3dFullHost";
      (document.getElementById("appShell") || document.body).appendChild(host);
    }
    _activePass3dCtrl = null; _activeKt3dCtrl = null; _activeNai3dCtrl = null;
    _activeRoute3dCtrl = window.__extPass3d.mountInteractiveRouteOrBowl3dCard(
      host,
      routeKey || "MSR:RTE_EAST_OUTLET_TO_OPFOR_WASH",
      Object.assign({ large: true, inExpandedModal: true }, opts || {})
    );
    attachStandaloneResizeObserver(host);
  }

  let storyOpen = false;
  let engineSuspended = false;
  let wasPlayingBeforeSuspend = false;

  const OLVANA_BRIDGE_CFG = __OLVANA_BRIDGE_PAYLOAD_JSON__;

  const OLVANA_TEXT_ALIAS_RULES = [
    [/\bTC\s+7-100\.2\b/gi, "ATP 7-100.3"],
    [/\bDisruption[- ]Zone\b/gi, "Frontal Blocking Zone"],
    [/\bMain\s+Battle[- ]Zone\b/gi, "Frontier / Depth Defense Zone"],
    [/\bBattle[- ]Zone\b/gi, "Frontier / Depth Defense Zone"],
    [/\bSupport[- ]Zone\b/gi, "Rear Defense & Firepower Strike Zone"],
    [/\b(?:Three|3)[- ]Zone\b/gi, "Five-Space Multi-Zone"],
    [/<90s\s+scoot|\b90s\s+(?:4-bay\s+)?scoot\b/gi, "<55s scoot"],
    [/SA-22\s+Pantsir(?:-S1)?\s*\/\s*SA-15(?:\s+Tor(?:-M2)?)?/gi, "HQ-17A / PGZ-09"],
    [/SA-22\s+Pantsir(?:-S1)?/gi, "HQ-17A"],
    [/\bPantsir(?:-S1)?\b/gi, "HQ-17A"],
    [/SA-17\s*\/\s*(?:SA-)?22/gi, "HQ-16FE / HQ-17A"],
    [/SA-15\s*\/\s*(?:SA-)?17/gi, "HQ-17A / HQ-16FE"],
    [/SA-15\s*\/\s*(?:SA-)?22/gi, "HQ-17A / PGZ-09"],
    [/SA-19\s*\/\s*(?:SA-)?18/gi, "PGZ-09 / FN-6"],
    [/SA-15(?:\s+Tor(?:-M2)?)?|\bTor-M2?\b|\bTor\s+AD\b|\bTor\/Tunguska\b/gi, "HQ-17A"],
    [/SA-17(?:\s+Buk(?:-M2)?)?|\bBuk(?:-M2)?\b/gi, "HQ-16FE"],
    [/SA-22\b/gi, "HQ-17A"],
    [/2S6M1?\s+Tunguska(?:-M1?)?|\b2S6M?\b|SA-19(?:\s+Tunguska(?:-M1?)?)?|\bTunguska(?:-M1?)?\b/gi, "PGZ-09"],
    [/ZSU-23-4(?:M4)?(?:\s+Shilka)?|\bZSU-23\b|\bShilka\b/gi, "PGZ-09 35mm SPAAG"],
    [/(?:9K333\s+)?Verba\s*\/\s*SA-18(?:\s+MANPADS)?/gi, "FN-6 MANPADS"],
    [/SA-18(?:\s+Igla(?:-S)?)?|SA-24(?:\s+Verba)?|\b(?:9K333\s+)?Verba(?:\s+MANPADS)?\b|\bIgla(?:-S)?(?:\s+MANPADS)?\b/gi, "FN-6"],
    [/9S18M1(?:\s+Kupol)?|\bSnow\s+Drift(?:\s+TAR)?\b|\bKupol(?:\s+radar)?\b/gi, "HQ-16 Acq Radar"],
    [/9S80(?:\s+Dog\s+Ear)?|\bDog\s+Ear(?:\s+AD)?(?:\s+C2)?\b|\bDog\s+Ear\b/gi, "OPAA AD C2"],
    [/2S19M1\s+Msta-S\s*\(152mm\s+SP\)/gi, "PCL-181 / PLZ-05 (155mm SP)"],
    [/2S19(?:M1|M2)?\s+Msta-S/gi, "PCL-181 / PLZ-05"],
    [/2S19(?:M1|M2)?\s*\/\s*BM-21(?:\s+Grad)?/gi, "PCL-181 / PHL-11"],
    [/2S19(?:M1|M2|s)?\b|\bMsta-S\b|\b2S3M?\b/gi, "PCL-181 / PLZ-05"],
    [/2A65(?:\s+Msta-B)?(?:\s+Towed)?(?:\s+152mm)?|\bMsta-B\b|\bD-30\b/gi, "PCL-181 155mm"],
    [/2B11(?:\s+120mm)?|2S12(?:\s+Sani)?(?:\s+120mm)?|2B16(?:\s+Nona-K)?|\b2S9\s+Nona\b/gi, "PLL-05 120mm"],
    [/\b152\s*mm\b/gi, "155mm"],
    [/\bKrasnopol\b/gi, "GP155 Laser"],
    [/BM-21\s+Grad\s*\/\s*9A52(?:-4)?\s+Tornado-S/gi, "PHL-11 / PHL-16"],
    [/BM-21(?:\s+Grad)?|\bTornado-G\b/gi, "PHL-11 / PHL-16"],
    [/9A52(?:-4)?(?:\s+Tornado-S)?|\bTornado-S\b/gi, "PHL-16"],
    [/9A51(?:\s+Prima)?/gi, "PHL-11 / PHL-16"],
    [/\bPrima-1(?:\s+Radar)?\b/gi, "BL-904 / Met Radar"],
    [/\bGrad\b/gi, "PHL-11"],
    [/1L219M?\s+Zoopark-1M?|\bZoopark(?:-1M?)?(?:\s+CBR)?\b/gi, "BL-904 CBR"],
    [/\bSNAR-10M1?\b/gi, "BL-904 / JY-27A"],
    [/9P163(?:-M)?\s*(?:9M133\s+|AT-14\s+)?(?:Kornet|AFT-10)?/gi, "AFT-10"],
    [/9M133\s+AT-14\s+Kornet|AT-14\s+Kornet(?:-EM?)?|AT-14\s+Spriggan/gi, "AFT-10 / HJ-12"],
    [/\bAT-14[A-Z0-9-]*s?\b/gi, "AFT-10 / HJ-12"],
    [/\bKornets?(?:-EM?)?\b/gi, "HJ-12"],
    [/\b(?:9M113M?\s+)?Konkurs(?:-M)?\b|\bAT-5B?\b|\b9K115\s+Metis\b|\bBastion\s+ATGMs?\b/gi, "HJ-12"],
    [/30mm\s+2A72|30mm\s+2A42|\b2A72\b|\b2A42\b/gi, "30mm ZPT-99"],
    [/\b2A70\b/gi, "100mm ZPL-04"],
    [/\b14\.5mm\s+KPVT\b|\bKPVT\b/gi, "12.7mm QJC-88"],
    [/BRM-3K(?:\s+Rys)?\s*\/\s*PRP-4M/gi, "CSK-181 Recon / JRVG-1"],
    [/BRM-3K(?:\s+Rys)?|PRP-4M(?:\s+Argus)?/gi, "CSK-181 Recon"],
    [/1RL133(?:-1)?\s+(?:Credo|Kredo|Tall\s+Mike)(?:-1E|-M1)?|\bPSNR-8\b|\bTall\s+Mike\b/gi, "OPAA GSR"],
    [/\b(?:Credo|Kredo)(?:-1E|-M1)?\b/gi, "OPAA GSR"],
    [/\b(?:BRDM-2|Tigr-M)\b/gi, "CSK-181"],
    [/Orlan-10\s*\/\s*Leer-3/gi, "ASN-209 / CSZ-181 INEW"],
    [/Orlan-(?:10|30)|Forpost(?:-R)?/gi, "ASN-209"],
    [/\bOrlan\b/gi, "ASN-209"],
    [/ZALA\s*\/\s*LANCET(?:-3)?|\bZALA\s+T-16\b|\bLancet(?:-3)?\b/gi, "CH-901"],
    [/\bCH-901\s*\/\s*ZALA\b|\bZALA\s*\/\s*CH-901\b/gi, "CH-901"],
    [/\bZALA\b/gi, "CH-901"],
    [/R-330Zh\s+Zhitel|RB-341V\s+Leer-3|Borisoglebsk-2|RP-377L\s+Lorandit/gi, "CSZ-181 INEW"],
    [/\b(?:R-330[A-Za-z0-9-]*|RB-341V|Leer-3|Zhitel|Borisoglebsk|Lorandit)\b/gi, "CSZ-181 INEW"],
    [/\bR-149(?:BMR|MA1|[A-Za-z0-9-]*)?\b/gi, "CSK-181 C2"],
    [/1V13\s*\/\s*1V14|\b1V1[234]M?\b/gi, "OPAA Digital FDC"],
    [/BAT-2\s*\/\s*(?:GMZ-3|MDK-3)|GMZ-3\s*\/\s*(?:UMZ|TM-62M)/gi, "GSL-130 Breacher / GBL-130 Minelayer"],
    [/UR-77(?:\s+Meteorit)?|\b(?:BAT-2|IMR-3M?|MDK-3|BTM-3|BTM-4M|BMR-3M)\b/gi, "GSL-130 Breacher"],
    [/\b(?:GMZ-3|UMZ|TM-62M?|PTM-3)\b/gi, "GBL-130 Minelayer"],
    [/Mi-8(?:AMTSh)?\s*\/\s*Ka-52/gi, "Z-20 / Z-10"],
    [/\bMi-8(?:AMTSh)?\b/gi, "Z-20"],
    [/\b(?:Ka-52|Mi-24P?|Mi-28N?|Mi-35M?)\b/gi, "Z-10"],
    [/\bKamAZ(?:-5350)?\b|\bUral-4320\b/gi, "SX2190"],
    [/BTR-82A\s*\/\s*BTR-80A|BTR-80A\s*\/\s*BTR-82A/gi, "ZBL-08"],
    [/\bBTR-(?:80|82|90|60|70)[A-Z0-9-]*s?\b/gi, "ZBL-08"],
    [/\bBTRs?\b/gi, "ZBL-08"],
    [/BMP-3M\s*\/\s*BMP-2M?/gi, "ZBD-04A"],
    [/\bBMP-[123][A-Z0-9-]*s?\b|\bBMPs?\b|\bBMD-[1234]M?s?\b|\bMT-LBs?\b/gi, "ZBD-04A"],
    [/T-90[AM]?\s*\/\s*T-72B3M?/gi, "ZTZ-99A / ZTQ-15"],
    [/\bT-(?:90|80|72|64)[A-Z0-9-]*s?\b/gi, "ZTZ-99A / ZTQ-15"],
    [/SHTORA_IR_AEROSOL|\bShtora(?:-1)?\b|\bArena(?:-M)?\b/gi, "JD-3 Laser/APS"],
    [/11th\s+ACR(?!\s*\(OPAA\s+Role\))/gi, "11th ACR (OPAA Role)"],
    [/\bDonovian\s+Ground\s+Forces\b/gi, "Olvana People's Army (OPAA)"],
    [/\bDonovian\b/gi, "Olvanan"],
    [/\bDonovia\b/gi, "Olvana"],
    [/\bDGF\b/g, "OPAA"],
    [/\b2E\s+24TH\s+TK\b/gi, "2E 63RD CAB"],
    [/\b2nd\s+(?:Div\s+)?(?:Recon|REC)(?:\s+BN)?\b|\b2\s+REC\b/gi, "62nd Recon"],
    [/\b211th(?:\s+APC(?:\s+BN)?)?\b/gi, "62-1st Med CAB"],
    [/\b212th(?:\s+APC(?:\s+BN)?)?\b/gi, "62-2nd Hvy CAB"],
    [/\b213th(?:\s+APC(?:\s+BN)?)?\b/gi, "62-3rd Mtn CAB"],
    [/\b214th(?:\s+Tank(?:\s+BN)?)?\b/gi, "62-4th Assault CAB"],
    [/\b241st(?:\s+Tank(?:\s+BN)?)?\b/gi, "63-1st Assault CAB"],
    [/\b242nd(?:\s+Tank(?:\s+BN)?)?\b/gi, "63-2nd Assault CAB"],
    [/\b243rd(?:\s+Tank(?:\s+BN)?)?\b/gi, "63-3rd Hvy CAB"],
    [/\b251st(?:\s+SP)?(?:\s+FA)?(?:\s+BN)?\b|\b251\s+FA\b|\b2511(?:\s+MRL)?(?:\s+Bty)?\b/gi, "62nd PCL/PHL Arty"],
    [/\b1-2\/21(?:\s+FA)?\b/gi, "1-2/62 PCL"],
    [/\b([1-3])\/211\b/gi, "$1/62-1"],
    [/\b([1-3])\/212\b/gi, "$1/62-2"],
    [/\b([1-3])\/213\b/gi, "$1/62-3"],
    [/\b([1-3])\/214(?:\s+TK)?\b/gi, "$1/62-4"],
    [/\b([1-3])\/241(?:\s+TK)?\b/gi, "$1/63-1"],
    [/\b([1-3])\/242(?:\s+TK)?\b/gi, "$1/63-2"],
    [/\b([1-3])\/243(?:\s+TK)?\b/gi, "$1/63-3"],
    [/\b([1-3])\/21(?:\s+FA)?\b/gi, "$1/62 PCL"],
    [/\b21\s+(?=REC|Recon|FA|CSOP|AD|EN|Engr|EW|AT\b|MECH)/gi, "62 "],
    [/\b24\s+(?=REC|Recon|FA|Mech|TK|Tank|AD|SPT)/gi, "63 "],
    [/\b211(?=\s+(?:APC|FSE|Mortar|Mtr|Breach|Main|Feint|Fix|Screen)\b)/gi, "62-1"],
    [/\b212(?=\s+(?:APC|Main|Mortar|Mtr|Breach|Assault|Seam|CATK)\b)/gi, "62-2"],
    [/\b213(?=\s+(?:APC|Depth|Trail|Mortar|Mtr|Flank|Bypass|CATK)\b)/gi, "62-3"],
    [/\b214(?=\s+(?:TK|Tank|CAR|Spearhead|CATK)\b)/gi, "62-4"],
    [/\b241(?=\s+(?:TK|Tank|2E)\b)/gi, "63-1"],
    [/\b242(?=\s+(?:TK|Tank|2E)\b)/gi, "63-2"],
    [/\b243(?=\s+(?:TK|Tank|2E)\b)/gi, "63-3"],
    [/^211$/g, "62-1"],
    [/^212$/g, "62-2"],
    [/^213$/g, "62-3"],
    [/^214$/g, "62-4"],
    [/^241$/g, "63-1"],
    [/^242$/g, "63-2"],
    [/^243$/g, "63-3"],
    [/^24$/g, "63rd"],
    [/\b111th(?:\s+IFV)?\b/gi, "62-2 Heavy CAB"],
    [/\b12th\s+Mtzd\b/gi, "62-3 Light/Mtn CAB"],
    [/\bBTGs\b/g, "CABs"],
    [/\bBTG\b/g, "CAB"],
    [/\bDTG\b/g, "CA-BDE"],
    [/\b(?:21st|24th|111th|12th)\s+(?:MECH\s+APC\s+|MECH\s+IFV\s+|MTZD\s+|Tank\s+|TANK\s+)?CAB\b/gi, "62nd CA-BDE CAB"],
    [/\b21st\b/gi, "62nd"],
    [/\b24th\b/gi, "63rd"],
    [/\b(155mm|120mm|30mm|MANPADS|EW|CBR)\s+\1\b/gi, "$1"],
    [/\b120mm\s+(PLL-05\s+120mm)\b/gi, "$1"],
    [/\b155mm\s+(PCL-181\s+155mm)\b/gi, "$1"],
    [/\b(CAB)\s+\1\b/gi, "$1"],
    [/\b(AFT-10|CH-901|FN-6)\s*\/\s*\1\b/gi, "$1"],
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
  window.__aliasThreatText = aliasThreatTextForActor;

  function deepCloneJson(val) {
    return val === undefined ? undefined : JSON.parse(JSON.stringify(val));
  }

  function replaceObjectInPlace(target, src) {
    if (!target || typeof target !== "object" || !src || typeof src !== "object") return;
    const cloned = deepCloneJson(src);
    Object.keys(target).forEach((k) => {
      if (!Object.prototype.hasOwnProperty.call(cloned, k)) {
        delete target[k];
      }
    });
    Object.assign(target, cloned);
  }

  function syncArrayInPlace(targetArr, items) {
    if (!Array.isArray(targetArr) || !Array.isArray(items)) return;
    const cloned = deepCloneJson(items);
    if (targetArr.length === cloned.length) {
      for (let i = 0; i < cloned.length; i++) {
        if (targetArr[i] && typeof targetArr[i] === "object" && cloned[i] && typeof cloned[i] === "object") {
          replaceObjectInPlace(targetArr[i], cloned[i]);
        } else {
          targetArr[i] = cloned[i];
        }
      }
    } else {
      targetArr.splice(0, targetArr.length, ...cloned);
    }
  }

  function ensureDonoviaBaselineSnapshot() {
    if (window.__DONOVIA_ORIG_SNAPSHOT__) return window.__DONOVIA_ORIG_SNAPSHOT__;
    const dataObj = window.__NORTH_MARCH_DATA__ || {};
    const intelObj = window.__NORTH_MARCH_INTEL__ || {};
    const scenEnvelopes = {};
    const scenCatkAxes = {};
    const scenFireBoxes = {};
    if (dataObj.scenarios && typeof dataObj.scenarios === "object") {
      Object.keys(dataObj.scenarios).forEach((sk) => {
        const dg = dataObj.scenarios[sk] && dataObj.scenarios[sk].defense_graphics;
        if (dg && typeof dg === "object") {
          if (Array.isArray(dg.functional_envelopes)) {
            scenEnvelopes[sk] = deepCloneJson(dg.functional_envelopes);
          }
          if (Array.isArray(dg.catk_axes)) {
            scenCatkAxes[sk] = deepCloneJson(dg.catk_axes);
          }
          if (Array.isArray(dg.fire_boxes)) {
            scenFireBoxes[sk] = deepCloneJson(dg.fire_boxes);
          }
        }
      });
    }
    window.__DONOVIA_ORIG_SNAPSHOT__ = {
      __orig_btg_variants: deepCloneJson(intelObj.btg_variants || {}),
      __orig_variant_terrain_profiles: deepCloneJson(window.__VARIANT_TERRAIN_PROFILES__ || null),
      __orig_sandbox_physics: deepCloneJson(intelObj.sandbox_physics || {}),
      __orig_window_sandbox_phys: deepCloneJson(window.__SANDBOX_PHYSICS__ || intelObj.sandbox_physics || {}),
      __orig_ew_ada_bubbles: deepCloneJson(intelObj.ew_ada_bubbles || []),
      __orig_fires_specs: deepCloneJson(intelObj.fires_specs || []),
      __orig_decision_points: deepCloneJson(intelObj.decision_points || []),
      __orig_uas_orbits: deepCloneJson(intelObj.uas_orbits || []),
      __orig_red_paas: deepCloneJson(dataObj.red_paas || []),
      __orig_intel_red_paas: Array.isArray(intelObj.red_paas) ? deepCloneJson(intelObj.red_paas) : null,
      __orig_scenario_envelopes: scenEnvelopes,
      __orig_scenario_catk_axes: scenCatkAxes,
      __orig_scenario_fire_boxes: scenFireBoxes,
    };
    return window.__DONOVIA_ORIG_SNAPSHOT__;
  }

  function resolveOpaaEnvelopeEntry(scKey, origEnv, envRoleMap) {
    if (!envRoleMap || !origEnv) return null;
    const sk = String(scKey || "").toUpperCase();
    const postureKey = sk.endsWith("_MOB")
      ? "MOBILE_DEFENSE"
      : sk.endsWith("_INT")
        ? "OFFENSE_INTEGRATED"
        : sk.endsWith("_DISP")
          ? "OFFENSE_DISPERSED"
          : "AREA_DEFENSE";
    const byPosture = envRoleMap.byPostureAndId && envRoleMap.byPostureAndId[postureKey];
    const roleKey = (origEnv.role === "MAIN_DEFENSE" && /FLANK|SE2|213/i.test(String(origEnv.id || "") + " " + String(origEnv.label || "")))
      ? "MAIN_DEFENSE_SE"
      : String(origEnv.role || "").toUpperCase();
    const roleDesc = envRoleMap[roleKey] || null;
    const lbl = (byPosture && origEnv.id && byPosture[origEnv.id])
      || (envRoleMap.byEnvelopeId && origEnv.id && envRoleMap.byEnvelopeId[origEnv.id])
      || (roleDesc && roleDesc.label)
      || aliasThreatTextForActor(origEnv.label, "OLVANA");
    return {
      label: lbl,
      spaceId: (roleDesc && roleDesc.spaceId) || null,
      spaceTitle: (roleDesc && roleDesc.spaceTitle) || null,
      systems: (roleDesc && roleDesc.systems) || null,
    };
  }

  function buildOpaaFiresSpec(origFs, firesProfile) {
    const next = deepCloneJson(origFs);
    const fp = firesProfile || {};
    const dwell = Number(fp.scootDwellSec || 55);
    const scootMin = Number(fp.scootIntervalMin || 4);
    const isMrlPrimary = /BM-21|Grad|Prima|MRL/i.test(String(origFs.primary_system || ""));
    const hasMrlSecondary = /BM-21|Grad|Prima|MRL/i.test(String(origFs.secondary_system || ""));
    const is2ndEch = (Array.isArray(origFs.serial_ids) && origFs.serial_ids.indexOf("S42") >= 0)
      || /24FA|24th/i.test(String(origFs.id || "") + " " + String(origFs.unit_label || ""));
    if (isMrlPrimary) {
      next.primary_system = "PHL-11 122mm / PHL-16 370mm MRL";
      next.secondary_system = fp.cbRadarSystem || "BL-904 Phased-Array CBR";
      next.max_range_m = Number(fp.mrlDeepRangeM || 70000.0);
      next.mrl_range_m = Number(fp.mrlDeepRangeM || 70000.0);
    } else if (is2ndEch) {
      next.primary_system = "PLZ-05 / PCL-181 155mm SP";
      next.secondary_system = hasMrlSecondary ? "PHL-16 370mm MRL (70 km)" : "BL-904 Phased-Array CBR";
      next.max_range_m = Number(fp.spHowitzerRangeM || 40000.0);
      next.mrl_range_m = hasMrlSecondary ? Number(fp.mrlDeepRangeM || 70000.0) : 0.0;
    } else {
      next.primary_system = fp.spHowitzerSystem || "PCL-181 / PLZ-05 155mm SP";
      if (hasMrlSecondary) {
        next.secondary_system = fp.mrlStandardSystem || "PHL-11 122mm Modular MRL";
        next.mrl_range_m = Number(fp.mrlStandardRangeM || 40000.0);
      } else if (/Zoopark/i.test(String(origFs.secondary_system || ""))) {
        next.secondary_system = fp.cbRadarSystem || "BL-904 Phased-Array CBR";
      }
      next.max_range_m = Number(fp.spHowitzerRangeM || 40000.0);
    }
    next.scoot_dwell_sec = dwell;
    next.dwell_sec = dwell;
    next.towed_dwell_sec = dwell;
    next.scoot_interval_min = scootMin;
    if (next.label) next.label = aliasThreatTextForActor(origFs.label, "OLVANA");
    if (next.unit_label) next.unit_label = aliasThreatTextForActor(origFs.unit_label, "OLVANA");
    if (next.note) next.note = aliasThreatTextForActor(origFs.note, "OLVANA");
    return next;
  }

  window.__drawOpaaWargameOverlays = function (c, sPx, worldToScreen, cam, viewW, viewH, deferredPills, redPaas) {
    if (!c || window.__ACTIVE_THREAT_ACTOR__ !== "OLVANA") return;
    const we = (OLVANA_BRIDGE_CFG && OLVANA_BRIDGE_CFG.wargameEngine) || null;
    if (!we) return;
    const zoom = Number((cam && cam.zoom) || 1.0);
    const playbooks = we.dispersedPaaPlaybooks || {};
    const paas = Array.isArray(redPaas) ? redPaas : [];

    // 1. Dispersed 3-platoon wadi sub-hide rings (800-1,500 m) inside PAA-1..6
    paas.forEach((paa) => {
      if (!paa || !Array.isArray(paa.xy)) return;
      const pb = playbooks[paa.id];
      if (!pb || !Array.isArray(pb.subHides) || !pb.subHides.length) return;
      const cx = Number(paa.xy[0]);
      const cy = Number(paa.xy[1]);
      const centerSp = worldToScreen(cx, cy);
      if (centerSp[0] < -140 || centerSp[0] > viewW + 140 || centerSp[1] < -140 || centerSp[1] > viewH + 140) return;

      const subPts = pb.subHides.map((sh) => {
        const wx = cx + Number(sh[0] || 0);
        const wy = cy + Number(sh[1] || 0);
        const sp = worldToScreen(wx, wy);
        return { sp, label: String(sh[2] || "") };
      });

      const dispSpanM = Array.isArray(pb.dispersionSpacingM) && pb.dispersionSpacingM.length >= 2
        ? (Number(pb.dispersionSpacingM[0]) + Number(pb.dispersionSpacingM[1])) * 0.5
        : 1050;
      const outerR = Math.max(12, dispSpanM * 0.72 * sPx);

      c.save();
      // Subtle 800-1,500m dispersed PAA perimeter ring
      c.beginPath();
      c.arc(centerSp[0], centerSp[1], outerR, 0, Math.PI * 2);
      c.strokeStyle = "rgba(251, 146, 60, 0.34)";
      c.lineWidth = 1.15;
      c.setLineDash([5, 4]);
      c.stroke();

      // Inter-platoon digital scoot triangle connecting the 3 wadi hides
      if (subPts.length >= 2) {
        c.beginPath();
        subPts.forEach((pt, idx) => {
          if (idx === 0) c.moveTo(pt.sp[0], pt.sp[1]);
          else c.lineTo(pt.sp[0], pt.sp[1]);
        });
        c.closePath();
        c.strokeStyle = "rgba(45, 212, 191, 0.45)";
        c.lineWidth = 1.1;
        c.setLineDash([3, 3]);
        c.stroke();
      }
      c.setLineDash([]);

      // 3 crisp platoon wadi sub-hide rings
      const subRadPx = Math.max(4.5, Math.min(18, 175 * sPx));
      subPts.forEach((pt) => {
        c.beginPath();
        c.arc(pt.sp[0], pt.sp[1], subRadPx, 0, Math.PI * 2);
        c.fillStyle = "rgba(20, 184, 166, 0.16)";
        c.fill();
        c.strokeStyle = "rgba(6, 11, 20, 0.75)";
        c.lineWidth = 2.2;
        c.stroke();
        c.strokeStyle = "#5eead4";
        c.lineWidth = 1.25;
        c.stroke();

        c.beginPath();
        c.arc(pt.sp[0], pt.sp[1], 2.1, 0, Math.PI * 2);
        c.fillStyle = "#ccfbf1";
        c.fill();

        if (zoom >= 2.35 && pt.label && deferredPills && Array.isArray(deferredPills.overlays)) {
          const shortPlt = pt.label.split("(")[0].trim();
          deferredPills.overlays.push({
            ax: pt.sp[0],
            ay: pt.sp[1] - subRadPx - 7,
            txt: `${shortPlt} · 55s`,
            bg: "rgba(19, 78, 74, 0.90)",
            stroke: "#2dd4bf",
            fg: "#ccfbf1",
          });
        }
      });
      c.restore();

      if (zoom >= 1.35 && zoom < 2.35 && deferredPills && Array.isArray(deferredPills.overlays)) {
        const rngKm = Math.round(Number(pb.maxRangeM || 40000) / 1000);
        deferredPills.overlays.push({
          ax: centerSp[0],
          ay: centerSp[1] - outerR - 6,
          txt: `${pb.code || paa.code} · 3-PLT WADI (${rngKm}km · 55s)`,
          bg: "rgba(19, 78, 74, 0.90)",
          stroke: "#2dd4bf",
          fg: "#ccfbf1",
        });
      }
    });

    // 2. AFT-10 (10 km NLOS) reverse-slope defilade pockets & badges
    const pockets = Array.isArray(we.aft10DefiladePockets) ? we.aft10DefiladePockets : [];
    pockets.forEach((pkt) => {
      if (!pkt) return;
      const wx = Number(pkt.x ?? (Array.isArray(pkt.xy) ? pkt.xy[0] : NaN));
      const wy = Number(pkt.y ?? (Array.isArray(pkt.xy) ? pkt.xy[1] : NaN));
      if (!Number.isFinite(wx) || !Number.isFinite(wy)) return;
      const sp = worldToScreen(wx, wy);
      if (sp[0] < -90 || sp[0] > viewW + 90 || sp[1] < -90 || sp[1] > viewH + 90) return;

      const pocketRadPx = Math.max(7.0, Math.min(24.0, 290 * sPx));
      c.save();
      if (zoom >= 1.55) {
        const nlosR = Number(pkt.range_m || 10000) * sPx;
        c.beginPath();
        c.arc(sp[0], sp[1], nlosR, Math.PI * 0.68, Math.PI * 1.32);
        c.strokeStyle = "rgba(251, 113, 133, 0.26)";
        c.lineWidth = 1.15;
        c.setLineDash([6, 5]);
        c.stroke();
        c.setLineDash([]);
      }

      // Reverse-slope defilade pocket ring
      c.beginPath();
      c.arc(sp[0], sp[1], pocketRadPx, 0, Math.PI * 2);
      c.fillStyle = "rgba(244, 63, 94, 0.16)";
      c.fill();
      c.strokeStyle = "rgba(6, 11, 20, 0.78)";
      c.lineWidth = 2.4;
      c.setLineDash([4, 3]);
      c.stroke();
      c.strokeStyle = "#fb7185";
      c.lineWidth = 1.35;
      c.stroke();
      c.setLineDash([]);

      // Crisp diamond NLOS ATGM glyph
      c.translate(sp[0], sp[1]);
      c.rotate(Math.PI / 4);
      c.fillStyle = "#e11d48";
      c.strokeStyle = "#ffe4e6";
      c.lineWidth = 1.2;
      c.fillRect(-4.2, -4.2, 8.4, 8.4);
      c.strokeRect(-4.2, -4.2, 8.4, 8.4);
      c.restore();

      if (zoom >= 1.18 && deferredPills && Array.isArray(deferredPills.overlays)) {
        const cleanTail = String(pkt.label || "").replace(/^AFT-10\s+Pocket\s+\d+\s*·\s*/i, "").trim();
        const badgeTxt = zoom >= 2.05 && cleanTail
          ? `AFT-10 10km NLOS · ${cleanTail}`
          : "AFT-10 · 10km NLOS Defilade";
        deferredPills.overlays.push({
          ax: sp[0],
          ay: sp[1] - pocketRadPx - 8,
          txt: badgeTxt,
          bg: "rgba(136, 19, 55, 0.92)",
          stroke: "#fb7185",
          fg: "#ffe4e6",
        });
      }
    });
  };

  function buildActivePhysicsSummary() {
    const actor = window.__ACTIVE_THREAT_ACTOR__ || "DONOVIA";
    const intelObj = window.__NORTH_MARCH_INTEL__ || {};
    const st = window.__mapEngineCtx && typeof window.__mapEngineCtx.getState === "function"
      ? window.__mapEngineCtx.getState()
      : null;
    const variant = String((st && st.btgVariant) || "MECH_APC_21");
    const variantsMap = (window.__BTG_VARIANTS__ || intelObj.btg_variants || {});
    const vObj = variantsMap[variant] || variantsMap.MECH_APC_21 || {};
    const sbPhys = window.__SANDBOX_PHYSICS__ || intelObj.sandbox_physics || {};
    const bubbles = Array.isArray(intelObj.ew_ada_bubbles) ? intelObj.ew_ada_bubbles : [];
    const ewBub = bubbles.find((b) => b && (b.id === "EW_21_LEER3" || String(b.kind || "").toUpperCase() === "EW")) || null;
    const shutoffVars = (ewBub && Array.isArray(ewBub.shutoff_variants)) ? ewBub.shutoff_variants : [];
    const ewBubbleShutoff = shutoffVars.indexOf(variant) >= 0;
    const ewActive = Boolean(
      vObj.ew_active !== false &&
      Number(vObj.ew_tier ?? 2) > 0 &&
      !ewBubbleShutoff &&
      !(st && st.killEw21)
    );
    return {
      actor,
      variant,
      slopeCapDeg: Number(vObj.slope_cap_deg ?? 18),
      faRangeKm: Number(((Number(vObj.db_if_range_m || 24700)) / 1000).toFixed(1)),
      faDwellSec: Number(vObj.fa_dwell_sec ?? vObj.fa_dwell_s ?? 90),
      breachDelayMin: Number(sbPhys.breach_delay_min ?? 40),
      ewRadiusKm: Number(((Number((ewBub && ewBub.radius_m) || 14000)) / 1000).toFixed(1)),
      ewActive,
      ewKillDrag: Number(sbPhys.ew_kill_c2_drag_factor ?? 0.86),
    };
  }

  function applyThreatActorToMapEngine(rawActor) {
    const actor = String(rawActor || "DONOVIA").toUpperCase() === "OLVANA" ? "OLVANA" : "DONOVIA";
    const snap = ensureDonoviaBaselineSnapshot();
    window.__ACTIVE_THREAT_ACTOR__ = actor;
    const dataObj = window.__NORTH_MARCH_DATA__;
    const intelObj = window.__NORTH_MARCH_INTEL__;
    const studyObj = window.__NORTH_MARCH_STUDY__;
    const aliasMap = (OLVANA_BRIDGE_CFG && OLVANA_BRIDGE_CFG.serialAliases) || {};
    const varMap = (OLVANA_BRIDGE_CFG && OLVANA_BRIDGE_CFG.variantLabels) || {};
    const we = (OLVANA_BRIDGE_CFG && OLVANA_BRIDGE_CFG.wargameEngine) || {};

    function aliasObjectStringFields(obj, fields) {
      if (!obj || typeof obj !== "object") return;
      if (!obj.__orig_fields) {
        obj.__orig_fields = {};
        for (let i = 0; i < fields.length; i++) {
          const fk = fields[i];
          if (typeof obj[fk] === "string") obj.__orig_fields[fk] = obj[fk];
        }
      }
      const orig = obj.__orig_fields;
      const keys = Object.keys(orig);
      for (let i = 0; i < keys.length; i++) {
        const fk = keys[i];
        obj[fk] = actor === "OLVANA" ? aliasThreatTextForActor(orig[fk], "OLVANA") : orig[fk];
      }
    }

    function aliasObjectArrayFields(arr, fields) {
      if (!Array.isArray(arr)) return;
      for (let i = 0; i < arr.length; i++) {
        aliasObjectStringFields(arr[i], fields);
      }
    }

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

    // 1. Units, Red PAAs, Enemy NAIs, and Scenario 5-Space Functional Envelopes
    if (dataObj) {
      aliasUnitArray(dataObj.units);
      if (Array.isArray(dataObj.red_paas) && Array.isArray(snap.__orig_red_paas)) {
        if (actor === "OLVANA") {
          const playbooks = we.dispersedPaaPlaybooks || {};
          const nextPaas = snap.__orig_red_paas.map((origPaa) => {
            const nextP = deepCloneJson(origPaa);
            const pb = origPaa && origPaa.id ? playbooks[origPaa.id] : null;
            if (pb) {
              nextP.name = pb.name || aliasThreatTextForActor(origPaa.name, "OLVANA");
              nextP.unit = pb.unit || aliasThreatTextForActor(origPaa.unit, "OLVANA");
              nextP.systems = pb.systemMix || aliasThreatTextForActor(origPaa.systems, "OLVANA");
              nextP.range_km = Number(((Number(pb.maxRangeM || 40000)) / 1000).toFixed(1));
              nextP.scoot_sec = Number(pb.scootDwellSec || 55);
              nextP.sub_hides = deepCloneJson(pb.subHides || []);
            } else {
              nextP.name = aliasThreatTextForActor(origPaa.name, "OLVANA");
              nextP.unit = aliasThreatTextForActor(origPaa.unit, "OLVANA");
              nextP.systems = aliasThreatTextForActor(origPaa.systems, "OLVANA");
              nextP.range_km = 40.0;
              nextP.scoot_sec = 55;
            }
            return nextP;
          });
          syncArrayInPlace(dataObj.red_paas, nextPaas);
          if (intelObj && Array.isArray(intelObj.red_paas)) {
            syncArrayInPlace(intelObj.red_paas, nextPaas);
          }
        } else {
          syncArrayInPlace(dataObj.red_paas, snap.__orig_red_paas);
          if (intelObj && Array.isArray(intelObj.red_paas) && Array.isArray(snap.__orig_intel_red_paas)) {
            syncArrayInPlace(intelObj.red_paas, snap.__orig_intel_red_paas);
          }
        }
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

      if (dataObj.scenarios && typeof dataObj.scenarios === "object") {
        Object.keys(dataObj.scenarios).forEach((sk) => {
          const scObj = dataObj.scenarios[sk];
          if (!scObj || typeof scObj !== "object") return;
          aliasObjectStringFields(scObj, ["label", "origin_summary"]);
          aliasObjectArrayFields(scObj.enabler_paas, ["name", "label", "unit", "systems", "note"]);
          aliasObjectArrayFields(scObj.recon_ops, ["label", "serial_short", "note"]);

          const c2Net = scObj.c2_sensor_network;
          if (c2Net && typeof c2Net === "object") {
            aliasObjectStringFields(c2Net, ["summary"]);
            if (c2Net.summary && typeof c2Net.summary === "object") {
              aliasObjectStringFields(c2Net.summary, Object.keys(c2Net.summary));
            }
            aliasObjectArrayFields(c2Net.nodes, ["code", "label", "short", "platform", "why_here", "s2_cue"]);
            aliasObjectArrayFields(c2Net.brm3k_gsr_fans, ["label", "system", "note"]);
            aliasObjectArrayFields(c2Net.tethers, ["label", "note"]);
          }

          const accSnap = scObj.accordion_snapshots;
          if (accSnap && typeof accSnap === "object") {
            aliasObjectStringFields(accSnap, ["corridor_label"]);
            aliasObjectArrayFields(accSnap.blocks_meta, ["label", "short"]);
          }

          if (scObj.spacing && typeof scObj.spacing === "object") {
            Object.keys(scObj.spacing).forEach((spMode) => {
              const spEntry = scObj.spacing[spMode];
              if (!spEntry || typeof spEntry !== "object") return;
              aliasObjectArrayFields(spEntry.marey_ribbons, ["bn_name", "role"]);
              const tracks = spEntry.serial_tracks;
              if (tracks && typeof tracks === "object") {
                const trList = Array.isArray(tracks) ? tracks : Object.values(tracks);
                for (let ti = 0; ti < trList.length; ti++) {
                  const tr = trList[ti];
                  if (tr && Array.isArray(tr.bp_platoons)) {
                    aliasObjectArrayFields(tr.bp_platoons, [
                      "label",
                      "voa_element",
                      "voa_task",
                      "voa_purpose",
                      "voa_transition",
                      "task_tag",
                    ]);
                  }
                }
              }
            });
          }

          const dg = scObj.defense_graphics;
          if (!dg || typeof dg !== "object") return;
          if (dg.ea && typeof dg.ea === "object") {
            aliasObjectStringFields(dg.ea, ["label", "note"]);
          }
          aliasObjectArrayFields(dg.fallback_bps, ["label", "note"]);
          aliasObjectArrayFields(dg.obstacles, ["label", "note", "system"]);
          if (dg.voa_drills && typeof dg.voa_drills === "object") {
            Object.keys(dg.voa_drills).forEach((vk) => {
              aliasObjectArrayFields(dg.voa_drills[vk], ["label", "note"]);
            });
          }
          const origEnvs = snap.__orig_scenario_envelopes[sk];
          if (Array.isArray(dg.functional_envelopes) && Array.isArray(origEnvs)) {
            if (actor === "OLVANA") {
              const mappedEnvs = origEnvs.map((oe) => {
                const ne = deepCloneJson(oe);
                const resolved = resolveOpaaEnvelopeEntry(sk, oe, we.envelopeRoleMap);
                if (resolved) {
                  ne.label = resolved.label;
                  if (resolved.spaceId) ne.opaa_space_id = resolved.spaceId;
                  if (resolved.spaceTitle) ne.opaa_space_title = resolved.spaceTitle;
                  if (resolved.systems) ne.opaa_systems = resolved.systems;
                }
                return ne;
              });
              syncArrayInPlace(dg.functional_envelopes, mappedEnvs);
            } else {
              syncArrayInPlace(dg.functional_envelopes, origEnvs);
            }
          }
          const origCatk = snap.__orig_scenario_catk_axes[sk];
          if (Array.isArray(dg.catk_axes) && Array.isArray(origCatk)) {
            if (actor === "OLVANA") {
              syncArrayInPlace(
                dg.catk_axes,
                origCatk.map((ax) => Object.assign({}, deepCloneJson(ax), {
                  label: ax.label ? aliasThreatTextForActor(ax.label, "OLVANA") : ax.label,
                }))
              );
            } else {
              syncArrayInPlace(dg.catk_axes, origCatk);
            }
          }
          const origFb = snap.__orig_scenario_fire_boxes[sk];
          if (Array.isArray(dg.fire_boxes) && Array.isArray(origFb)) {
            if (actor === "OLVANA") {
              syncArrayInPlace(
                dg.fire_boxes,
                origFb.map((fb) => Object.assign({}, deepCloneJson(fb), {
                  label: fb.label ? aliasThreatTextForActor(fb.label, "OLVANA") : fb.label,
                }))
              );
            } else {
              syncArrayInPlace(dg.fire_boxes, origFb);
            }
          }
        });
      }
    }

    if (studyObj && Array.isArray(studyObj.units)) {
      aliasUnitArray(studyObj.units);
    }

    // 2. Mutate INTEL.btg_variants & BTG_VARIANTS in-place (plus VARIANT_TERRAIN_PROFILES + cache clear)
    if (intelObj && intelObj.btg_variants && typeof intelObj.btg_variants === "object") {
      const cabVars = we.cabVariants || {};
      Object.keys(snap.__orig_btg_variants || intelObj.btg_variants).forEach((vk) => {
        const bv = intelObj.btg_variants[vk];
        const origBv = snap.__orig_btg_variants[vk];
        if (!bv || !origBv) return;
        if (actor === "OLVANA" && cabVars[vk]) {
          const merged = Object.assign({}, deepCloneJson(origBv), deepCloneJson(cabVars[vk]));
          if (varMap[vk] && varMap[vk].title && !cabVars[vk].name) merged.name = varMap[vk].title;
          if (varMap[vk] && varMap[vk].shortPill) merged.short = varMap[vk].shortPill;
          replaceObjectInPlace(bv, merged);
          if (window.__BTG_VARIANTS__ && window.__BTG_VARIANTS__[vk] && window.__BTG_VARIANTS__[vk] !== bv) {
            replaceObjectInPlace(window.__BTG_VARIANTS__[vk], merged);
          }
        } else {
          replaceObjectInPlace(bv, origBv);
          if (window.__BTG_VARIANTS__ && window.__BTG_VARIANTS__[vk] && window.__BTG_VARIANTS__[vk] !== bv) {
            replaceObjectInPlace(window.__BTG_VARIANTS__[vk], origBv);
          }
        }
      });
    }

    if (window.__VARIANT_TERRAIN_PROFILES__ && snap.__orig_variant_terrain_profiles) {
      const vtp = window.__VARIANT_TERRAIN_PROFILES__;
      const origVtp = snap.__orig_variant_terrain_profiles;
      if (actor === "OLVANA") {
        if (vtp.MTZD_12 && origVtp.MTZD_12) {
          replaceObjectInPlace(vtp.MTZD_12, Object.assign({}, deepCloneJson(origVtp.MTZD_12), {
            short: "62-3 Mtn CAB",
            marchLatMult: 1.36,
            marchSlopeMax: 32.0,
            marchAvoidBoulder: false,
            dismountSqMult: 1.0,
            dismountClimbCrag: true,
            combatSpreadScale: 1.22,
            sibMinSepM: 350,
            bpClassLabel: "High-Seam Crag Saddle (ZTQ-15 · <=32°)",
            reconClassLabel: "CSK-181 / CH-901 High-Ridge OP",
            faClassLabel: "PCL-181 155mm Truck SPH (55s)",
            terrainDoctrine: "ZTQ-15 mountain light tanks & CSK-181 4x4 infiltrate 18°–32° high rocky shoulders bypassing valley FASCAM with 18 km CSZ-181 INEW & 55s PCL-181 support.",
            isvCounterCue: "62-3 closes the >18° crag refuge — occupy counter-slope keyhole OPs (>=2.5 km standoff) & strike centralized ICP/INEW C2.",
          }));
        }
        if (vtp.MECH_IFV_111 && origVtp.MECH_IFV_111) {
          replaceObjectInPlace(vtp.MECH_IFV_111, Object.assign({}, deepCloneJson(origVtp.MECH_IFV_111), {
            short: "62-2 Hvy CAB",
            marchSlopeMax: 28.0,
          }));
        }
        if (vtp.TANK_24 && origVtp.TANK_24) {
          replaceObjectInPlace(vtp.TANK_24, Object.assign({}, deepCloneJson(origVtp.TANK_24), {
            short: "62-4 Assault CAB",
            marchSlopeMax: 28.0,
          }));
        }
        if (vtp.MECH_APC_21 && origVtp.MECH_APC_21) {
          replaceObjectInPlace(vtp.MECH_APC_21, Object.assign({}, deepCloneJson(origVtp.MECH_APC_21), {
            short: "62-1 Med CAB",
          }));
        }
      } else {
        Object.keys(origVtp).forEach((vk) => {
          if (vtp[vk]) replaceObjectInPlace(vtp[vk], origVtp[vk]);
        });
      }
    }
    if (window.__SCENARIO_VARIANT_CACHE__ && typeof window.__SCENARIO_VARIANT_CACHE__ === "object") {
      Object.keys(window.__SCENARIO_VARIANT_CACHE__).forEach((k) => {
        delete window.__SCENARIO_VARIANT_CACHE__[k];
      });
    }

    // 3. Mutate INTEL.sandbox_physics & window.__SANDBOX_PHYSICS__ (SANDBOX_PHYS) in-place
    if (intelObj && intelObj.sandbox_physics && typeof intelObj.sandbox_physics === "object") {
      if (actor === "OLVANA" && we.sandboxPhysics) {
        const mergedSb = Object.assign({}, deepCloneJson(snap.__orig_sandbox_physics), deepCloneJson(we.sandboxPhysics));
        replaceObjectInPlace(intelObj.sandbox_physics, mergedSb);
        if (window.__SANDBOX_PHYSICS__ && window.__SANDBOX_PHYSICS__ !== intelObj.sandbox_physics) {
          const mergedWinSb = Object.assign({}, deepCloneJson(snap.__orig_window_sandbox_phys), deepCloneJson(we.sandboxPhysics));
          replaceObjectInPlace(window.__SANDBOX_PHYSICS__, mergedWinSb);
        }
      } else {
        replaceObjectInPlace(intelObj.sandbox_physics, snap.__orig_sandbox_physics);
        if (window.__SANDBOX_PHYSICS__ && window.__SANDBOX_PHYSICS__ !== intelObj.sandbox_physics) {
          replaceObjectInPlace(window.__SANDBOX_PHYSICS__, snap.__orig_window_sandbox_phys);
        }
      }
      const stNow = window.__mapEngineCtx && typeof window.__mapEngineCtx.getState === "function"
        ? window.__mapEngineCtx.getState()
        : null;
      if (stNow && Array.isArray(stNow.fascamDrops)) {
        const activeSb = window.__SANDBOX_PHYSICS__ || intelObj.sandbox_physics;
        stNow.fascamDrops.forEach((dr) => {
          if (!dr || typeof dr !== "object") return;
          dr.breachDelayMin = Number(activeSb.breach_delay_min || 40);
          dr.attritionPct = Number(activeSb.dpicm_attrition_pct || 18);
        });
      }
    }

    // 4. Mutate INTEL.ew_ada_bubbles in-place
    if (intelObj && Array.isArray(intelObj.ew_ada_bubbles) && Array.isArray(snap.__orig_ew_ada_bubbles)) {
      if (actor === "OLVANA" && we.ewAdaBubbles) {
        const nextBubbles = snap.__orig_ew_ada_bubbles.map((origBub) => {
          const ov = origBub && origBub.id ? we.ewAdaBubbles[origBub.id] : null;
          return ov ? Object.assign({}, deepCloneJson(origBub), deepCloneJson(ov)) : deepCloneJson(origBub);
        });
        syncArrayInPlace(intelObj.ew_ada_bubbles, nextBubbles);
      } else {
        syncArrayInPlace(intelObj.ew_ada_bubbles, snap.__orig_ew_ada_bubbles);
      }
    }

    // 5. Mutate INTEL.fires_specs in-place
    if (intelObj && Array.isArray(intelObj.fires_specs) && Array.isArray(snap.__orig_fires_specs)) {
      if (actor === "OLVANA") {
        const nextFires = snap.__orig_fires_specs.map((origFs) => buildOpaaFiresSpec(origFs, we.firesProfile));
        syncArrayInPlace(intelObj.fires_specs, nextFires);
      } else {
        syncArrayInPlace(intelObj.fires_specs, snap.__orig_fires_specs);
      }
    }

    // 6. Mutate INTEL.decision_points & INTEL.uas_orbits in-place
    if (intelObj && Array.isArray(intelObj.decision_points) && Array.isArray(snap.__orig_decision_points)) {
      if (actor === "OLVANA" && Array.isArray(we.decisionPoints) && we.decisionPoints.length) {
        syncArrayInPlace(intelObj.decision_points, we.decisionPoints);
      } else {
        syncArrayInPlace(intelObj.decision_points, snap.__orig_decision_points);
      }
    }

    if (intelObj && Array.isArray(intelObj.uas_orbits) && Array.isArray(snap.__orig_uas_orbits)) {
      if (actor === "OLVANA" && we.uasOrbits) {
        const nextOrbits = snap.__orig_uas_orbits.map((origOrb) => {
          const ov = origOrb && origOrb.id ? we.uasOrbits[origOrb.id] : null;
          return ov ? Object.assign({}, deepCloneJson(origOrb), deepCloneJson(ov)) : deepCloneJson(origOrb);
        });
        syncArrayInPlace(intelObj.uas_orbits, nextOrbits);
      } else {
        syncArrayInPlace(intelObj.uas_orbits, snap.__orig_uas_orbits);
      }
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

    if (window.__PILL_TEMPORAL_CACHE__ && typeof window.__PILL_TEMPORAL_CACHE__.clear === "function") {
      window.__PILL_TEMPORAL_CACHE__.clear();
    }

    const stFollow = window.__mapEngineCtx && typeof window.__mapEngineCtx.getState === "function"
      ? window.__mapEngineCtx.getState()
      : null;
    if (stFollow && stFollow.followTarget && typeof stFollow.followTarget === "object") {
      if (stFollow.followTarget.__orig_label === undefined) {
        stFollow.followTarget.__orig_label = String(stFollow.followTarget.label || "");
      }
      const uMatch = (stFollow.followTarget.unitId && dataObj && Array.isArray(dataObj.units))
        ? dataObj.units.find((u) => u.id === stFollow.followTarget.unitId)
        : null;
      if (uMatch && !stFollow.followTarget.pltId) {
        stFollow.followTarget.label = uMatch.short || uMatch.name || "";
      } else if (stFollow.followTarget.__orig_label) {
        stFollow.followTarget.label = actor === "OLVANA"
          ? aliasThreatTextForActor(stFollow.followTarget.__orig_label, "OLVANA")
          : stFollow.followTarget.__orig_label;
      }
    }

    if (typeof window.setMarchMinute === "function") {
      const msNow = typeof window.getMarchState === "function" ? window.getMarchState() : { currentT: 0 };
      window.setMarchMinute(Number(msNow.currentT || 0));
    }
    if (typeof window.updateFollowChip === "function") window.updateFollowChip();
    if (typeof window.renderMareyDiagram === "function") window.renderMareyDiagram();
    if (typeof window.renderReaderBoard === "function") window.renderReaderBoard();
    if (typeof window.render === "function") window.render();
    if (typeof window.draw === "function") window.draw();
    if (window.__mapEngineCtx && typeof window.__mapEngineCtx.requestRender === "function") {
      window.__mapEngineCtx.requestRender();
    }
    if (_activeKt3dCtrl) {
      if (typeof _activeKt3dCtrl.refreshActorAliases === "function") _activeKt3dCtrl.refreshActorAliases();
      if (typeof _activeKt3dCtrl.drawNow === "function") _activeKt3dCtrl.drawNow();
      if (typeof _activeKt3dCtrl.emitVignetteState === "function") _activeKt3dCtrl.emitVignetteState();
    }
    if (_activePass3dCtrl && typeof _activePass3dCtrl.drawNow === "function") _activePass3dCtrl.drawNow();
    if (_activeNai3dCtrl) {
      if (typeof _activeNai3dCtrl.drawNow === "function") _activeNai3dCtrl.drawNow();
      if (typeof _activeNai3dCtrl.emitMetrics === "function") _activeNai3dCtrl.emitMetrics();
    }
    if (_activeRoute3dCtrl && typeof _activeRoute3dCtrl.drawNow === "function") _activeRoute3dCtrl.drawNow();
    emitTelemetry(true);
    return buildActivePhysicsSummary();
  }
  window.applyThreatActorToMapEngine = applyThreatActorToMapEngine;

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
        activePhysicsSummary: buildActivePhysicsSummary(),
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
          if (String(cmd.tool || "") === "cofm") {
            if (typeof window.__toggleCofmMapTool === "function") window.__toggleCofmMapTool(cmd.forceOn);
            emitTelemetry();
            break;
          }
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
        case "SET_COFM_SWATH":
          if (typeof window.__applyCofmSwathFromNative === "function") {
            window.__applyCofmSwathFromNative(cmd);
          }
          break;
        case "CLEAR_COFM_SWATH":
          if (typeof window.__clearCofmMapPoints === "function") {
            window.__clearCofmMapPoints(true);
          }
          break;
        case "CLEAR_MEASURE_AND_SPOT":
          if (typeof window.clearCaliper === "function") window.clearCaliper();
          if (typeof window.clearSpotrep === "function") window.clearSpotrep();
          if (typeof window.clearJavelinPins === "function") window.clearJavelinPins();
          if (cmd.clearCofm && typeof window.__clearCofmMapPoints === "function") window.__clearCofmMapPoints(true);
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
    if (window.__ACTIVE_THREAT_ACTOR__ && window.__ACTIVE_THREAT_ACTOR__ !== "DONOVIA") {
      applyThreatActorToMapEngine(window.__ACTIVE_THREAT_ACTOR__);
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

    postToNative({ type: "ENGINE_READY" });
    emitTelemetry();
    setInterval(emitTelemetry, 220);
  }

  // ==================== COFM 2-POINT [A -> B] 5-LANE x 32-STATION LIDAR SWATH ENGINE ====================
  const _cofmState = {
    origin: null,     // { x, y, mgrs, elevM, slopeDeg, label }
    objective: null,  // { x, y, mgrs, elevM, slopeDeg, label }
    frontageM: 900,
    echelonLabel: "CO (~900m)",
    nextTapSlot: "A",
    lastTransect: null,
  };

  function cofmSample(wx, wy) {
    if (typeof window.sampleTerrain === "function") {
      const r = window.sampleTerrain(Number(wx), Number(wy), true);
      if (r && Number.isFinite(Number(r.elevM))) {
        return {
          elevM: Number(r.elevM),
          slopeDeg: Number(r.slopeDeg || 0),
          surfIdx: Number(r.surfIdx ?? 1),
          distMsrM: Number(r.distMsrM ?? 1500),
        };
      }
    }
    return { elevM: 760, slopeDeg: 4.0, surfIdx: 1, distMsrM: 1500 };
  }

  function cofmFmtMgrs(wx, wy) {
    if (typeof window.utmToMgrs8 === "function") {
      return window.utmToMgrs8(Number(wx), Number(wy));
    }
    const sqE = Math.floor(wx / 100000);
    const sqN = Math.floor(wy / 100000);
    const cL = sqE === 5 ? "N" : "M";
    const rL = sqN === 39 ? "V" : (sqN === 38 ? "U" : "W");
    const e4 = Math.round((wx % 100000) / 10) % 10000;
    const n4 = Math.round((wy % 100000) / 10) % 10000;
    return `11S ${cL}${rL} ${String(e4).padStart(4, "0")} ${String(n4).padStart(4, "0")}`;
  }

  function computeCofmSwathTransect(ptA, ptB, frontageM) {
    if (!ptA || !ptB) return null;
    const ax = Number(ptA.x), ay = Number(ptA.y);
    const bx = Number(ptB.x), by = Number(ptB.y);
    const dx = bx - ax, dy = by - ay;
    const distM = Math.max(20.0, Math.hypot(dx, dy));
    const distKm = Number((distM / 1000.0).toFixed(2));
    const ux = dx / distM, uy = dy / distM;
    // Left-hand perpendicular unit vector across frontage swath
    const px = -uy, py = ux;
    const wM = Math.max(120, Math.min(4500, Number(frontageM || 900)));
    const laneFracs = [-0.5, -0.25, 0.0, 0.25, 0.5];
    const nStations = 32; // 33 sample stations (0..32) x 5 lanes = 165 LiDAR points

    const laneElevs = laneFracs.map(() => new Float32Array(nStations + 1));
    const laneSlopes = laneFracs.map(() => new Float32Array(nStations + 1));
    const laneSurfs = laneFracs.map(() => new Uint8Array(nStations + 1));
    const laneMsr = laneFracs.map(() => new Float32Array(nStations + 1));

    const allSlopes = [];
    let cragHits = 0;
    let openHits = 0;
    let wadiDefiladeHits = 0;
    let msrHits = 0;
    let totalSamples = 0;

    for (let li = 0; li < laneFracs.length; li++) {
      const latOff = laneFracs[li] * wM;
      for (let si = 0; si <= nStations; si++) {
        const f = si / nStations;
        const wx = ax + dx * f + px * latOff;
        const wy = ay + dy * f + py * latOff;
        const smp = cofmSample(wx, wy);
        laneElevs[li][si] = smp.elevM;
        laneSlopes[li][si] = smp.slopeDeg;
        laneSurfs[li][si] = smp.surfIdx;
        laneMsr[li][si] = smp.distMsrM;
        allSlopes.push(smp.slopeDeg);
        if (smp.slopeDeg >= 18.0) cragHits += 1;
        if (smp.slopeDeg < 4.0) openHits += 1;
        if (smp.surfIdx === 6 || smp.distMsrM <= 150) msrHits += 1;
        totalSamples += 1;
      }
    }

    // 5-Lane Bare-Earth LOS Raycast (+2.2m Blue optic -> +2.3m Red target + earth curvature/refraction)
    let clearLanes = 0;
    const stationLosClearCount = new Uint8Array(nStations + 1);
    for (let li = 0; li < laneFracs.length; li++) {
      const zStart = laneElevs[li][0] + 2.2;
      const zEnd = laneElevs[li][nStations] + 2.3;
      let maxAngleRad = -1e9;
      let endBlocked = false;
      for (let si = 0; si <= nStations; si++) {
        if (si === 0) {
          stationLosClearCount[0] += 1;
          continue;
        }
        const dHere = (distM * si) / nStations;
        const curvDrop = 0.000000067 * dHere * dHere;
        const zTargetTop = (laneElevs[li][si] - curvDrop) + (si === nStations ? 2.3 : 0.4);
        const ang = (zTargetTop - zStart) / Math.max(10.0, dHere);
        const zGround = laneElevs[li][si] - curvDrop;
        const groundAng = (zGround - zStart) / Math.max(10.0, dHere);
        if (ang >= maxAngleRad - 0.0004) {
          stationLosClearCount[si] += 1;
        } else if (si === nStations) {
          endBlocked = true;
        }
        if (groundAng > maxAngleRad) {
          maxAngleRad = groundAng;
        }
        // Check micro-defilade / incised wadi pocket along ray connecting zStart -> zEnd
        const rayZ = zStart + (zEnd - zStart) * (si / nStations) - 0.000000067 * dHere * (distM - dHere);
        if (laneSurfs[li][si] === 3 || laneElevs[li][si] < rayZ - 2.2) {
          wadiDefiladeHits += 1;
        }
      }
      if (!endBlocked) clearLanes += 1;
    }

    allSlopes.sort((a, b) => a - b);
    const meanSlope = allSlopes.reduce((acc, v) => acc + v, 0) / Math.max(1, allSlopes.length);
    const p90Idx = Math.min(allSlopes.length - 1, Math.floor(allSlopes.length * 0.9));
    const p90Slope = allSlopes[p90Idx] || meanSlope;

    const centerLi = 2;
    const elevOriginM = Number(laneElevs[centerLi][0].toFixed(1));
    const elevObjM = Number(laneElevs[centerLi][nStations].toFixed(1));
    const deltaElevM = Number((elevOriginM - elevObjM).toFixed(1));

    const profilePts = [];
    for (let si = 0; si <= nStations; si++) {
      let minZ = 1e9, maxZ = -1e9;
      for (let li = 0; li < laneFracs.length; li++) {
        if (laneElevs[li][si] < minZ) minZ = laneElevs[li][si];
        if (laneElevs[li][si] > maxZ) maxZ = laneElevs[li][si];
      }
      profilePts.push([
        Number(((distKm * si) / nStations).toFixed(3)),
        Number(laneElevs[centerLi][si].toFixed(1)),
        Number(laneSlopes[centerLi][si].toFixed(1)),
        Number(minZ.toFixed(1)),
        Number(maxZ.toFixed(1)),
        Number((stationLosClearCount[si] / laneFracs.length).toFixed(2)),
      ]);
    }

    const endpointLosPct = Math.round((clearLanes / laneFracs.length) * 100);
    const swathVisStationPct = Math.round(
      (profilePts.reduce((s, p) => s + p[5], 0) / Math.max(1, profilePts.length)) * 100
    );
    const losClearPct = Math.round(endpointLosPct * 0.65 + swathVisStationPct * 0.35);

    return {
      origin: {
        x: Math.round(ax),
        y: Math.round(ay),
        mgrs: ptA.mgrs || cofmFmtMgrs(ax, ay),
        elevM: elevOriginM,
        slopeDeg: Number(laneSlopes[centerLi][0].toFixed(1)),
        label: ptA.label || "Blue Origin [A]",
      },
      objective: {
        x: Math.round(bx),
        y: Math.round(by),
        mgrs: ptB.mgrs || cofmFmtMgrs(bx, by),
        elevM: elevObjM,
        slopeDeg: Number(laneSlopes[centerLi][nStations].toFixed(1)),
        label: ptB.label || "Red Objective [B]",
      },
      frontageM: Math.round(wM),
      distKm,
      elevOriginM,
      elevObjM,
      deltaElevM,
      meanSlopeDeg: Number(meanSlope.toFixed(1)),
      p90SlopeDeg: Number(p90Slope.toFixed(1)),
      cragPct18: Math.round((cragHits / Math.max(1, totalSamples)) * 100),
      openBasinPct: Math.round((openHits / Math.max(1, totalSamples)) * 100),
      wadiMicroDefiladePct: Math.min(100, Math.round((wadiDefiladeHits / Math.max(1, totalSamples)) * 100)),
      msrPct: Math.round((msrHits / Math.max(1, totalSamples)) * 100),
      losClearPct,
      profilePts,
    };
  }

  function requestMapRedraw() {
    if (window.__mapEngineCtx && typeof window.__mapEngineCtx.requestRender === "function") {
      window.__mapEngineCtx.requestRender();
    }
  }

  window.__emitCofmTransect = function (openModal, fromSync) {
    if (!_cofmState.origin || !_cofmState.objective) {
      postToNative({
        type: "COFM_PIN_STATUS",
        origin: _cofmState.origin,
        objective: _cofmState.objective,
        frontageM: _cofmState.frontageM,
      });
      return null;
    }
    const tr = computeCofmSwathTransect(_cofmState.origin, _cofmState.objective, _cofmState.frontageM);
    _cofmState.lastTransect = tr;
    if (tr) {
      postToNative(Object.assign({
        type: "COFM_TRANSECT",
        openModal: Boolean(openModal),
        fromSync: Boolean(fromSync),
      }, tr));
    }
    return tr;
  };

  window.__setCofmMapPoint = function (slot, wx, wy, openModal) {
    const x = Number(wx), y = Number(wy);
    const smp = cofmSample(x, y);
    const mgrs = cofmFmtMgrs(x, y);
    const pt = {
      x: Math.round(x),
      y: Math.round(y),
      mgrs,
      elevM: Number(smp.elevM.toFixed(1)),
      slopeDeg: Number(smp.slopeDeg.toFixed(1)),
      label: slot === "A" ? `Blue [A] (${mgrs.replace(/^11S\s+/, "")})` : `Red [B] (${mgrs.replace(/^11S\s+/, "")})`,
    };
    if (slot === "A") {
      _cofmState.origin = pt;
      _cofmState.nextTapSlot = "B";
      if (typeof window.showToast === "function") {
        window.showToast(_cofmState.objective
          ? `COFM Blue [A] updated @ ${mgrs}`
          : `COFM Blue Origin [A] set @ ${mgrs} — right-click or tap Red Objective [B]`);
      }
    } else {
      _cofmState.objective = pt;
      _cofmState.nextTapSlot = "A";
      if (typeof window.showToast === "function") {
        window.showToast(`COFM Red Objective [B] set @ ${mgrs}`);
      }
    }
    window.__emitCofmTransect(Boolean(openModal), false);
    requestMapRedraw();
  };

  window.__handleCofmTapWorld = function (wx, wy) {
    const st = window.__mapEngineCtx && typeof window.__mapEngineCtx.getState === "function"
      ? window.__mapEngineCtx.getState()
      : null;
    if (_cofmState.nextTapSlot === "A" || !_cofmState.origin) {
      window.__setCofmMapPoint("A", wx, wy, false);
    } else {
      window.__setCofmMapPoint("B", wx, wy, false);
      if (st) st.activeTool = "pan";
    }
  };

  window.__toggleCofmMapTool = function (forceOn) {
    const st = window.__mapEngineCtx && typeof window.__mapEngineCtx.getState === "function"
      ? window.__mapEngineCtx.getState()
      : null;
    if (!st) return;
    const turnOn = forceOn !== undefined ? Boolean(forceOn) : st.activeTool !== "cofm_ab";
    st.activeTool = turnOn ? "cofm_ab" : "pan";
    if (turnOn) {
      _cofmState.nextTapSlot = "A";
      if (typeof window.showToast === "function") {
        window.showToast("COFM [A→B]: Tap 1 = Blue Origin [A] · Tap 2 = Red Objective [B]");
      }
    }
    requestMapRedraw();
  };

  window.__clearCofmMapPoints = function (silent) {
    _cofmState.origin = null;
    _cofmState.objective = null;
    _cofmState.lastTransect = null;
    _cofmState.nextTapSlot = "A";
    const st = window.__mapEngineCtx && typeof window.__mapEngineCtx.getState === "function"
      ? window.__mapEngineCtx.getState()
      : null;
    if (st && st.activeTool === "cofm_ab") st.activeTool = "pan";
    requestMapRedraw();
    if (!silent) {
      postToNative({ type: "COFM_CLEARED" });
    }
  };

  window.__getCofmContextItems = function () {
    const extra = [];
    if (_cofmState.origin && _cofmState.objective) {
      extra.push({
        label: "COFM: Open 4-Step Calculator [A→B]",
        hint: "Wargame",
        cls: "emerald",
        actionId: "cofm-open-calc",
        onClick: () => window.__emitCofmTransect(true, false),
      });
    }
    if (_cofmState.origin || _cofmState.objective) {
      extra.push({
        label: "COFM: Clear [A→B] Swath",
        hint: "Clear",
        actionId: "cofm-clear-swath",
        onClick: () => window.__clearCofmMapPoints(false),
      });
    }
    return extra;
  };

  window.__applyCofmSwathFromNative = function (cmd) {
    if (cmd.frontageM !== undefined) {
      _cofmState.frontageM = Math.max(120, Math.min(4500, Number(cmd.frontageM || 900)));
    }
    if (cmd.echelonLabel) {
      _cofmState.echelonLabel = String(cmd.echelonLabel);
    }
    if (cmd.origin && Number.isFinite(Number(cmd.origin.x)) && Number.isFinite(Number(cmd.origin.y))) {
      const ox = Number(cmd.origin.x), oy = Number(cmd.origin.y);
      const sA = cofmSample(ox, oy);
      _cofmState.origin = {
        x: Math.round(ox),
        y: Math.round(oy),
        mgrs: cmd.origin.mgrs || cofmFmtMgrs(ox, oy),
        elevM: Number(sA.elevM.toFixed(1)),
        slopeDeg: Number(sA.slopeDeg.toFixed(1)),
        label: cmd.origin.label || "Blue [A]",
      };
    }
    if (cmd.objective && Number.isFinite(Number(cmd.objective.x)) && Number.isFinite(Number(cmd.objective.y))) {
      const bx = Number(cmd.objective.x), by = Number(cmd.objective.y);
      const sB = cofmSample(bx, by);
      _cofmState.objective = {
        x: Math.round(bx),
        y: Math.round(by),
        mgrs: cmd.objective.mgrs || cofmFmtMgrs(bx, by),
        elevM: Number(sB.elevM.toFixed(1)),
        slopeDeg: Number(sB.slopeDeg.toFixed(1)),
        label: cmd.objective.label || "Red [B]",
      };
    }
    if (cmd.flyTo && _cofmState.origin && _cofmState.objective && typeof window.setZoom === "function") {
      const mx = (_cofmState.origin.x + _cofmState.objective.x) * 0.5;
      const my = (_cofmState.origin.y + _cofmState.objective.y) * 0.5;
      const spanM = Math.hypot(_cofmState.objective.x - _cofmState.origin.x, _cofmState.objective.y - _cofmState.origin.y);
      const targetZoom = spanM < 2600 ? 11.5 : spanM < 5500 ? 7.8 : spanM < 11000 ? 4.8 : 2.8;
      window.setZoom(targetZoom, mx, my);
    }
    if (_cofmState.origin && _cofmState.objective) {
      window.__emitCofmTransect(false, true);
    }
    requestMapRedraw();
  };

  function drawCofmPinBadge(c, sx, sy, tag, labelTxt, bgCol, strokeCol) {
    c.save();
    c.beginPath();
    c.arc(sx, sy, 8.5, 0, Math.PI * 2);
    c.fillStyle = bgCol;
    c.fill();
    c.lineWidth = 2.2;
    c.strokeStyle = "#ffffff";
    c.stroke();
    c.font = "800 11px ui-monospace, Menlo, monospace";
    c.textAlign = "center";
    c.textBaseline = "middle";
    c.fillStyle = "#ffffff";
    c.fillText(tag, sx, sy + 0.5);

    if (labelTxt) {
      c.font = "800 11.5px ui-monospace, Menlo, monospace";
      const tw = c.measureText(labelTxt).width;
      const pw = tw + 14;
      const ph = 21;
      const px0 = sx - pw * 0.5;
      const py0 = sy - 33;
      c.fillStyle = "rgba(15, 18, 26, 0.94)";
      c.strokeStyle = strokeCol;
      c.lineWidth = 1.6;
      c.beginPath();
      if (typeof c.roundRect === "function") c.roundRect(px0, py0, pw, ph, 6);
      else c.rect(px0, py0, pw, ph);
      c.fill();
      c.stroke();
      c.fillStyle = "#f8fafc";
      c.fillText(labelTxt, sx, py0 + ph * 0.5 + 0.5);
    }
    c.restore();
  }

  window.__drawCofm2dOverlay = function (c, worldToScreen, sPx, viewW, viewH) {
    if (!c || (!_cofmState.origin && !_cofmState.objective)) return;
    const ptA = _cofmState.origin;
    const ptB = _cofmState.objective;
    c.save();
    if (ptA && ptB) {
      const dx = ptB.x - ptA.x, dy = ptB.y - ptA.y;
      const distM = Math.max(10, Math.hypot(dx, dy));
      const ux = dx / distM, uy = dy / distM;
      const px = -uy, py = ux;
      const halfW = _cofmState.frontageM * 0.5;

      const c1 = worldToScreen(ptA.x + px * halfW, ptA.y + py * halfW);
      const c2 = worldToScreen(ptB.x + px * halfW, ptB.y + py * halfW);
      const c3 = worldToScreen(ptB.x - px * halfW, ptB.y - py * halfW);
      const c4 = worldToScreen(ptA.x - px * halfW, ptA.y - py * halfW);

      const spA = worldToScreen(ptA.x, ptA.y);
      const spB = worldToScreen(ptB.x, ptB.y);

      const grad = c.createLinearGradient(spA[0], spA[1], spB[0], spB[1]);
      grad.addColorStop(0, "rgba(56, 189, 248, 0.20)");
      grad.addColorStop(0.55, "rgba(245, 158, 11, 0.16)");
      grad.addColorStop(1, "rgba(239, 68, 68, 0.22)");

      c.beginPath();
      c.moveTo(c1[0], c1[1]);
      c.lineTo(c2[0], c2[1]);
      c.lineTo(c3[0], c3[1]);
      c.lineTo(c4[0], c4[1]);
      c.closePath();
      c.fillStyle = grad;
      c.fill();
      c.strokeStyle = "rgba(56, 189, 248, 0.82)";
      c.lineWidth = 1.6;
      c.setLineDash([7, 5]);
      c.stroke();

      // 3 interior parallel LiDAR swath sampling lanes (-0.25W, 0, +0.25W)
      [-0.25, 0.25].forEach((lf) => {
        const lA = worldToScreen(ptA.x + px * (_cofmState.frontageM * lf), ptA.y + py * (_cofmState.frontageM * lf));
        const lB = worldToScreen(ptB.x + px * (_cofmState.frontageM * lf), ptB.y + py * (_cofmState.frontageM * lf));
        c.beginPath();
        c.moveTo(lA[0], lA[1]);
        c.lineTo(lB[0], lB[1]);
        c.strokeStyle = "rgba(226, 232, 240, 0.30)";
        c.lineWidth = 1.0;
        c.setLineDash([3, 5]);
        c.stroke();
      });
      c.setLineDash([]);

      // Primary center engagement vector + directional arrowhead
      c.beginPath();
      c.moveTo(spA[0], spA[1]);
      c.lineTo(spB[0], spB[1]);
      c.strokeStyle = "rgba(10, 14, 22, 0.86)";
      c.lineWidth = 4.6;
      c.stroke();

      const lineGrad = c.createLinearGradient(spA[0], spA[1], spB[0], spB[1]);
      lineGrad.addColorStop(0, "#38bdf8");
      lineGrad.addColorStop(1, "#f87171");
      c.beginPath();
      c.moveTo(spA[0], spA[1]);
      c.lineTo(spB[0], spB[1]);
      c.strokeStyle = lineGrad;
      c.lineWidth = 2.6;
      c.stroke();

      const ang = Math.atan2(spB[1] - spA[1], spB[0] - spA[0]);
      const ah = 13;
      const axTip = spB[0] - Math.cos(ang) * 10;
      const ayTip = spB[1] - Math.sin(ang) * 10;
      c.beginPath();
      c.moveTo(axTip, ayTip);
      c.lineTo(axTip - ah * Math.cos(ang - 0.42), ayTip - ah * Math.sin(ang - 0.42));
      c.lineTo(axTip - ah * Math.cos(ang + 0.42), ayTip - ah * Math.sin(ang + 0.42));
      c.closePath();
      c.fillStyle = "#f87171";
      c.fill();

      // Midpoint swath summary badge (drawn above passive map labels, clamped inside viewport)
      const tr = _cofmState.lastTransect;
      if (tr) {
        const mx = (spA[0] + spB[0]) * 0.5;
        const my = (spA[1] + spB[1]) * 0.5;
        const dzSign = tr.deltaElevM >= 0 ? "+" : "";
        const sumTxt =
          viewW && viewW < 480
            ? `COFM ${tr.distKm}km · ΔZ ${dzSign}${Math.round(tr.deltaElevM)}m · ${tr.frontageM}m Swath`
            : `COFM ${tr.distKm}km · ΔZ ${dzSign}${Math.round(tr.deltaElevM)}m · Crag ${tr.cragPct18}% · ${tr.frontageM}m Swath`;
        c.font = "800 11.5px ui-monospace, Menlo, monospace";
        const tw = c.measureText(sumTxt).width + 16;
        const th = 22;
        const boxX = viewW ? Math.max(8, Math.min(viewW - tw - 8, mx - tw * 0.5)) : mx - tw * 0.5;
        const boxY = my - th * 0.5;
        c.fillStyle = "rgba(15, 23, 42, 0.97)";
        c.strokeStyle = "#f59e0b";
        c.lineWidth = 1.6;
        c.beginPath();
        if (typeof c.roundRect === "function") c.roundRect(boxX, boxY, tw, th, 7);
        else c.rect(boxX, boxY, tw, th);
        c.fill();
        c.stroke();
        c.fillStyle = "#fef3c7";
        c.textAlign = "center";
        c.textBaseline = "middle";
        c.fillText(sumTxt, boxX + tw * 0.5, boxY + th * 0.5 + 0.5);
      }
    }
    if (ptA) {
      const spA = worldToScreen(ptA.x, ptA.y);
      drawCofmPinBadge(c, spA[0], spA[1], "A", `BLUE [A] · ${Math.round(ptA.elevM)}m`, "#0284c7", "#38bdf8");
    }
    if (ptB) {
      const spB = worldToScreen(ptB.x, ptB.y);
      drawCofmPinBadge(c, spB[0], spB[1], "B", `RED [B] · ${Math.round(ptB.elevM)}m`, "#dc2626", "#f87171");
    }
    c.restore();
  };

  window.__drawCofm3dOverlay = function (c, sampleZ, projectWorld3d) {
    if (!c || (!_cofmState.origin && !_cofmState.objective)) return;
    const ptA = _cofmState.origin;
    const ptB = _cofmState.objective;
    c.save();
    if (ptA && ptB) {
      const dx = ptB.x - ptA.x, dy = ptB.y - ptA.y;
      const distM = Math.max(10, Math.hypot(dx, dy));
      const ux = dx / distM, uy = dy / distM;
      const px = -uy, py = ux;
      const halfW = _cofmState.frontageM * 0.5;
      const nSeg = 16;
      const leftPts = [], rightPts = [], ctrPts = [];
      for (let i = 0; i <= nSeg; i++) {
        const f = i / nSeg;
        const wx = ptA.x + dx * f, wy = ptA.y + dy * f;
        const pL = projectWorld3d(wx + px * halfW, wy + py * halfW, sampleZ(wx + px * halfW, wy + py * halfW), 6.0);
        const pR = projectWorld3d(wx - px * halfW, wy - py * halfW, sampleZ(wx - px * halfW, wy - py * halfW), 6.0);
        const pC = projectWorld3d(wx, wy, sampleZ(wx, wy), 8.0);
        if (pL) leftPts.push(pL);
        if (pR) rightPts.push(pR);
        if (pC) ctrPts.push(pC);
      }
      if (leftPts.length >= 2 && rightPts.length >= 2) {
        c.beginPath();
        leftPts.forEach((p, idx) => { if (idx === 0) c.moveTo(p[0], p[1]); else c.lineTo(p[0], p[1]); });
        for (let idx = rightPts.length - 1; idx >= 0; idx--) c.lineTo(rightPts[idx][0], rightPts[idx][1]);
        c.closePath();
        c.fillStyle = "rgba(56, 189, 248, 0.20)";
        c.fill();
        c.strokeStyle = "rgba(56, 189, 248, 0.85)";
        c.lineWidth = 1.6;
        c.setLineDash([6, 4]);
        c.stroke();
        c.setLineDash([]);
      }
      if (ctrPts.length >= 2) {
        c.beginPath();
        ctrPts.forEach((p, idx) => { if (idx === 0) c.moveTo(p[0], p[1]); else c.lineTo(p[0], p[1]); });
        c.strokeStyle = "#f59e0b";
        c.lineWidth = 2.8;
        c.stroke();
      }
    }
    if (ptA) {
      const pA = projectWorld3d(ptA.x, ptA.y, sampleZ(ptA.x, ptA.y), 14.0);
      if (pA) drawCofmPinBadge(c, pA[0], pA[1], "A", `BLUE [A] · ${Math.round(ptA.elevM)}m`, "#0284c7", "#38bdf8");
    }
    if (ptB) {
      const pB = projectWorld3d(ptB.x, ptB.y, sampleZ(ptB.x, ptB.y), 14.0);
      if (pB) drawCofmPinBadge(c, pB[0], pB[1], "B", `RED [B] · ${Math.round(ptB.elevM)}m`, "#dc2626", "#f87171");
    }
    c.restore();
  };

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


def build_olvana_bridge_payload(olvana_pack: dict[str, Any]) -> dict[str, Any]:
    doctemps = olvana_pack.get("doctemps") or []
    assert len(doctemps) == 8, f"Expected 8 OPAA doctemps, got {len(doctemps)}"
    for dt in doctemps:
        zones = dt.get("zones") or []
        assert len(zones) == 5, f"Doctemp {dt.get('id')} missing 5 ATP 7-100.3 zones"
    wargame_engine = olvana_pack.get("wargameEngine")
    assert isinstance(wargame_engine, dict) and wargame_engine.get("cabVariants"), "Missing wargameEngine in olvana_pack"
    return {
        "variantLabels": olvana_pack.get("variantLabels") or {},
        "serialAliases": olvana_pack.get("serialAliases") or {},
        "wargameEngine": wargame_engine,
    }


def patch_mobile_html_for_opaa_engine(mob_src: str) -> str:
    """Expose live closure physics handles and remove Donovia-only MTZD_12 hardcodes in headless_map_engine.html."""
    replacements: list[tuple[str, str]] = [
        (
            """      const BTG_VARIANTS = INTEL.btg_variants || {};
      const SANDBOX_PHYS = Object.assign({
        breach_delay_min: 40,
        duration_min: 240,
        dpicm_attrition_pct: 18,
        ew_kill_c2_drag_factor: 0.86
      }, INTEL.sandbox_physics || {});""",
            """      const BTG_VARIANTS = INTEL.btg_variants || {};
      const SANDBOX_PHYS = Object.assign({
        breach_delay_min: 40,
        duration_min: 240,
        dpicm_attrition_pct: 18,
        ew_kill_c2_drag_factor: 0.86
      }, INTEL.sandbox_physics || {});
      window.__BTG_VARIANTS__ = BTG_VARIANTS;
      window.__SANDBOX_PHYSICS__ = SANDBOX_PHYS;""",
        ),
        (
            """      const _scenarioVariantCache = {};""",
            """      const _scenarioVariantCache = {};
      window.__VARIANT_TERRAIN_PROFILES__ = VARIANT_TERRAIN_PROFILES;
      window.__SCENARIO_VARIANT_CACHE__ = _scenarioVariantCache;""",
        ),
        (
            """  function _isEwSuppressed() {
    if (state.killEw21) return true;
    const vId = String(state.btgVariant || "MECH_APC_21").toUpperCase();
    if (vId === "MTZD_12") return true;""",
            """  function _isEwSuppressed() {
    if (state.killEw21) return true;
    const vId = String(state.btgVariant || "MECH_APC_21").toUpperCase();
    const _bvObj = (INTEL && INTEL.btg_variants && !Array.isArray(INTEL.btg_variants)) ? INTEL.btg_variants[vId] : null;
    if (_bvObj) return (_bvObj.ew_active === false || Number(_bvObj.ew_tier ?? 2) === 0);
    if (vId === "MTZD_12" && window.__ACTIVE_THREAT_ACTOR__ !== "OLVANA") return true;""",
        ),
        (
            """  function _drawBadge(c, x, y, text, bg, stroke, fg, alpha = 1.0) {
    if (!c || !text || alpha <= 0.04) return;""",
            """  function _drawBadge(c, x, y, text, bg, stroke, fg, alpha = 1.0) {
    if (!c || !text || alpha <= 0.04) return;
    if (window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function") {
      text = window.__aliasThreatText(text, "OLVANA");
    }""",
        ),
        (
            """    const ewOff = _isEwSuppressed();
    const isMtzd = String(state.btgVariant || "").toUpperCase() === "MTZD_12";""",
            """    const ewOff = _isEwSuppressed();
    const isMtzd = (window.__ACTIVE_THREAT_ACTOR__ !== "OLVANA") && String(state.btgVariant || "").toUpperCase() === "MTZD_12";""",
        ),
        (
            """      if (gx !== null && gy !== null) {
        const hzGnd = computePolarDemHorizon(gx, gy, 14000.0, 6.0, 2.5, { nSpokes: 72 });""",
            """      const _ewRadM = Number((((Array.isArray(INTEL.ew_ada_bubbles) && INTEL.ew_ada_bubbles.find((b) => b && b.id === "EW_21_LEER3")) || {}).radius_m) || 14000.0);
      if (gx !== null && gy !== null) {
        const hzGnd = computePolarDemHorizon(gx, gy, _ewRadM, 6.0, 2.5, { nSpokes: 72 });""",
        ),
        (
            """      if (airX !== null && airY !== null) {
        const hzAir = computePolarDemHorizon(airX, airY, 14000.0, 1200.0, 2.5, { nSpokes: 72, quantM: 250 });""",
            """      if (airX !== null && airY !== null) {
        const hzAir = computePolarDemHorizon(airX, airY, _ewRadM, 1200.0, 2.5, { nSpokes: 72, quantM: 250 });""",
        ),
        (
            """    const ewKilled = Boolean(state.killEw21) || String(state.btgVariant || "") === "MTZD_12";""",
            """    const ewKilled = Boolean(state.killEw21) || (window.__ACTIVE_THREAT_ACTOR__ !== "OLVANA" && String(state.btgVariant || "") === "MTZD_12");""",
        ),
        (
            """      const tContact = getScenarioContactMin(sk);
      const isTowed12 = String(state.btgVariant || "").toUpperCase() === "MTZD_12";""",
            """      const tContact = getScenarioContactMin(sk);
      const isTowed12 = (window.__ACTIVE_THREAT_ACTOR__ !== "OLVANA") && String(state.btgVariant || "").toUpperCase() === "MTZD_12";""",
        ),
        (
            """      const ewKilled = Boolean(state.killEw21);
      const isTowed12 = String(state.btgVariant || "").toUpperCase() === "MTZD_12";""",
            """      const ewKilled = Boolean(state.killEw21);
      const isTowed12 = (window.__ACTIVE_THREAT_ACTOR__ !== "OLVANA") && String(state.btgVariant || "").toUpperCase() === "MTZD_12";""",
        ),
        (
            """      const ewKilled = Boolean(state.killEw21);
      const isMtzd12 = String(state.btgVariant || "").toUpperCase() === "MTZD_12";""",
            """      const ewKilled = Boolean(state.killEw21);
      const isMtzd12 = (window.__ACTIVE_THREAT_ACTOR__ !== "OLVANA") && String(state.btgVariant || "").toUpperCase() === "MTZD_12";""",
        ),
        (
            """      const ewOff = Boolean(state.killEw21) || String(state.btgVariant || "").toUpperCase() === "MTZD_12";""",
            """      const ewOff = Boolean(state.killEw21) || (window.__ACTIVE_THREAT_ACTOR__ !== "OLVANA" && String(state.btgVariant || "").toUpperCase() === "MTZD_12");""",
        ),
        (
            """    const cacheKey = `${scKey}|${state.btgVariant || "MECH_APC_21"}|${shooters.length}|${shooterSig.slice(0, 120)}`;""",
            """    const cacheKey = `${window.__ACTIVE_THREAT_ACTOR__ || "DONOVIA"}|${scKey}|${state.btgVariant || "MECH_APC_21"}|${shooters.length}|${shooterSig.slice(0, 120)}`;""",
        ),
        (
            """    const cacheKey = `${scKey}|${state.btgVariant || "MECH_APC_21"}|${state.killEw21 ? 1 : 0}`;""",
            """    const cacheKey = `${window.__ACTIVE_THREAT_ACTOR__ || "DONOVIA"}|${scKey}|${state.btgVariant || "MECH_APC_21"}|${state.killEw21 ? 1 : 0}`;""",
        ),
        (
            """              const effSpec = activeVarId === "MTZD_12"
                ? Object.assign({}, fSpec, { primary_system: "2A65 Towed 152mm" })
                : fSpec;""",
            """              const effSpec = (activeVarId === "MTZD_12" && window.__ACTIVE_THREAT_ACTOR__ !== "OLVANA")
                ? Object.assign({}, fSpec, { primary_system: "2A65 Towed 152mm" })
                : fSpec;""",
        ),
        (
            """        // 4d. 6 RED PAAs (PAA-1..6) & 8 Enemy Collection NAIs (E-NAI 1-8)
        if (state.layers.redPaaNais && (RED_PAAS.length || RED_ENAIS.length)) {
          drawRedPaasAndEnais(ctx, sPx);
        }""",
            """        // 4d. 6 RED PAAs (PAA-1..6) & 8 Enemy Collection NAIs (E-NAI 1-8)
        if (state.layers.redPaaNais && (RED_PAAS.length || RED_ENAIS.length)) {
          drawRedPaasAndEnais(ctx, sPx);
        }
        if (window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && (state.layers.redPaaNais || state.layers.voaGraphics) && typeof window.__drawOpaaWargameOverlays === "function") {
          window.__drawOpaaWargameOverlays(ctx, sPx, worldToScreen, cam, viewW, viewH, deferredPills, RED_PAAS);
        }""",
        ),
        (
            """    const nominalMin = 3.5;
    const degradedMin = 11.5;""",
            """    const nominalMin = 3.5;
    const _kcShare = (window.__SANDBOX_PHYSICS__ && window.__SANDBOX_PHYSICS__.cmbs_c2_p_share) || null;
    const _kcDelta = (_kcShare && Number.isFinite(Number(_kcShare.red_c2_delay_delta_min))) ? Number(_kcShare.red_c2_delay_delta_min) : 8.0;
    const degradedMin = nominalMin + _kcDelta;""",
        ),
        (
            """    const bm21EtaMin = state.killEw21 ? 11.5 : 3.5;""",
            """    const _c2Share = (window.__SANDBOX_PHYSICS__ && window.__SANDBOX_PHYSICS__.cmbs_c2_p_share) || null;
    const _ewDeltaMin = (_c2Share && Number.isFinite(Number(_c2Share.red_c2_delay_delta_min))) ? Number(_c2Share.red_c2_delay_delta_min) : 8.0;
    const bm21EtaMin = state.killEw21 ? Number((3.5 + _ewDeltaMin).toFixed(1)) : 3.5;""",
        ),
        (
            """        riskLabel: counterfireWarning
          ? `RED Zoopark/ELINT → BM-21 Counterfire Warning (${Math.round(continuousOnMin)}m > 20m X-band; ETA ${bm21EtaMin}m)`
          : (radiating ? `BLINK ACTIVE (${elapsedInSlot.toFixed(0)}/${cycleMin}m · SAFE)` : `DARK / SILENT (Next in ${remainingInSlot.toFixed(0)}m)`),""",
            """        riskLabel: counterfireWarning
          ? ((window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function")
              ? window.__aliasThreatText(`RED Zoopark/ELINT → BM-21 Counterfire Warning (${Math.round(continuousOnMin)}m > 20m X-band; ETA ${bm21EtaMin}m)`, "OLVANA")
              : `RED Zoopark/ELINT → BM-21 Counterfire Warning (${Math.round(continuousOnMin)}m > 20m X-band; ETA ${bm21EtaMin}m)`)
          : (radiating ? `BLINK ACTIVE (${elapsedInSlot.toFixed(0)}/${cycleMin}m · SAFE)` : `DARK / SILENT (Next in ${remainingInSlot.toFixed(0)}m)`),""",
        ),
        (
            """        c.fillText(`${fx.emitterId.replace(/_/g, " ").slice(0, 12)} · CEP ${fx.cepM}m`, sp[0], sp[1] - Math.max(10, ryPx + 5));""",
            """        const _emLbl = (window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function")
          ? window.__aliasThreatText(fx.emitterId.replace(/_/g, " "), "OLVANA").slice(0, 14)
          : fx.emitterId.replace(/_/g, " ").slice(0, 12);
        c.fillText(`${_emLbl} · CEP ${fx.cepM}m`, sp[0], sp[1] - Math.max(10, ryPx + 5));""",
        ),
        (
            """      const tag = sn.counterfireWarning
        ? `⚠ BM-21 WARN (${Math.round(sn.continuousOnMin)}m)`
        : (sn.radiating ? `BLINK ON · ${Math.round(sn.elapsedMin)}/${blink.cycleMin}m` : `DARK · NEXT ${Math.round(sn.remainingMin)}m`);""",
            """      const _rawSnTag = sn.counterfireWarning
        ? `⚠ BM-21 WARN (${Math.round(sn.continuousOnMin)}m)`
        : (sn.radiating ? `BLINK ON · ${Math.round(sn.elapsedMin)}/${blink.cycleMin}m` : `DARK · NEXT ${Math.round(sn.remainingMin)}m`);
      const tag = (window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function")
        ? window.__aliasThreatText(_rawSnTag, "OLVANA")
        : _rawSnTag;""",
        ),
        (
            """        c.fillText(b.degraded ? "LANCET-3 (EW DEGRADED)" : "ZALA / LANCET-3 HK", 0, -hPx * 0.5 - 5);""",
            """        c.fillText(window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" ? (b.degraded ? "CH-901 (INEW DEGRADED)" : "ASN-301 / CH-901 HK") : (b.degraded ? "LANCET-3 (EW DEGRADED)" : "ZALA / LANCET-3 HK"), 0, -hPx * 0.5 - 5);""",
        ),
        (
            """    function placeAndDrawStep4Pill(c, ax, ay, text, opts) {
      const o = opts || {};""",
            """    function placeAndDrawStep4Pill(c, ax, ay, text, opts) {
      if (text && window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function") {
        text = window.__aliasThreatText(text, "OLVANA");
      }
      const o = opts || {};""",
        ),
        (
            """      ctx.fillText(`Δ${dSign}${Math.round(losRay.deltaElevM)}m · ${losRay.wpnTag}`, ix + 6 * dpr, iy + ih - 7 * dpr);""",
            """      const _losWpnTag = (window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function")
        ? window.__aliasThreatText(losRay.wpnTag, "OLVANA")
        : losRay.wpnTag;
      ctx.fillText(`Δ${dSign}${Math.round(losRay.deltaElevM)}m · ${_losWpnTag}`, ix + 6 * dpr, iy + ih - 7 * dpr);""",
        ),
        (
            """      const draw3dPin = (lx, ly, z, txt, bgCol, stemH, borderCol) => {
        if (Math.abs(lx) > halfM * 1.06 || Math.abs(ly) > halfM * 1.06) return;""",
            """      const draw3dPin = (lx, ly, z, txt, bgCol, stemH, borderCol) => {
        if (Math.abs(lx) > halfM * 1.06 || Math.abs(ly) > halfM * 1.06) return;
        if (txt && window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function") {
          txt = window.__aliasThreatText(txt, "OLVANA");
        }""",
        ),
        (
            """    const draw3dPin = (lx, ly, z, txt, bgCol, borderCol, stemH, extraPinProps) => {
      if (Math.abs(lx) > halfM * 1.04 || Math.abs(ly) > halfM * 1.04) return;""",
            """    const draw3dPin = (lx, ly, z, txt, bgCol, borderCol, stemH, extraPinProps) => {
      if (Math.abs(lx) > halfM * 1.04 || Math.abs(ly) > halfM * 1.04) return;
      if (txt && window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function") {
        txt = window.__aliasThreatText(txt, "OLVANA");
      }""",
        ),
        (
            """    const vigBtnsHtml = vigs.map((v, vi) => `<button type="button" class="p3d-vig-btn${vi === 0 ? " active" : ""}" data-kt3d-vig="${vi}">${esc(v.shortPill)}</button>`).join("");""",
            """    const _alKtVig = (s) => (s && window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function") ? window.__aliasThreatText(s, "OLVANA") : s;
    const vigBtnsHtml = vigs.map((v, vi) => `<button type="button" class="p3d-vig-btn${vi === 0 ? " active" : ""}" data-kt3d-vig="${vi}">${esc(_alKtVig(v.shortPill))}</button>`).join("");""",
        ),
        (
            """        vignettes: vigs.map((v, i) => ({ idx: i, shortPill: v.shortPill, hHour: v.hHour, minute: v.minute, coa: v.coa, coaLabel: v.coaLabel, title: v.title, opRole: v.opRole, enemyValue: v.enemyValue, friendlyValue: v.friendlyValue })),
        actors: evals.map((e) => ({ side: e.side, label: e.label, clear: e.clear, distKm: Number(e.distKm.toFixed(2)), deltaElevM: e.deltaElevM })),
      };
      if (vigInline) {
        const isExpoHost = document.documentElement.classList.contains("expo-pass3d-only");
        if (!isExpoHost && viewState.actionsOn && curVig) {
          vigInline.style.display = "flex";
          const chips = evals.map((e) => {
            const cBg = e.side === "BLUE" ? "rgba(3,105,161,0.35)" : "rgba(185,28,28,0.35)";
            const cBrd = e.clear ? (e.side === "BLUE" ? "#38bdf8" : "#34d399") : "#f59e0b";
            return `<span style="padding:2px 6px;border-radius:5px;background:${cBg};border:1px solid ${cBrd};font-family:var(--mono,monospace);font-size:11px;font-weight:800;color:#fff;">${e.side === "BLUE" ? "81st" : "OPFOR"} ${esc(e.label)}: ${e.clear ? `SEES (${e.distKm.toFixed(2)}km)` : "MASKED"}</span>`;
          }).join(" ");
          vigInline.innerHTML = `
            <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;">
              <span style="font-weight:900;color:#fde047;font-size:12px;">${esc(curVig.coaLabel)} &middot; ${esc(curVig.hHour)} &mdash; ${esc(curVig.title)}</span>
              <span style="font-family:var(--mono,monospace);font-size:11px;color:#cbd5e1;">${esc(curVig.opRole)}</span>
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:4px;">${chips}</div>
            <div><strong style="color:#fda4af;">Enemy Seen / Masked:</strong> ${esc(curVig.enemyValue)}</div>
            <div><strong style="color:#7dd3fc;">Friendly Overwatch Value:</strong> ${esc(curVig.friendlyValue)}</div>
          `;""",
            """        vignettes: vigs.map((v, i) => ({ idx: i, shortPill: _alKtVig(v.shortPill), hHour: v.hHour, minute: v.minute, coa: v.coa, coaLabel: _alKtVig(v.coaLabel), title: _alKtVig(v.title), opRole: _alKtVig(v.opRole), enemyValue: _alKtVig(v.enemyValue), friendlyValue: _alKtVig(v.friendlyValue) })),
        actors: evals.map((e) => ({ side: e.side, label: _alKtVig(e.label), clear: e.clear, distKm: Number(e.distKm.toFixed(2)), deltaElevM: e.deltaElevM })),
      };
      if (vigInline) {
        const isExpoHost = document.documentElement.classList.contains("expo-pass3d-only");
        if (!isExpoHost && viewState.actionsOn && curVig) {
          vigInline.style.display = "flex";
          const chips = evals.map((e) => {
            const cBg = e.side === "BLUE" ? "rgba(3,105,161,0.35)" : "rgba(185,28,28,0.35)";
            const cBrd = e.clear ? (e.side === "BLUE" ? "#38bdf8" : "#34d399") : "#f59e0b";
            return `<span style="padding:2px 6px;border-radius:5px;background:${cBg};border:1px solid ${cBrd};font-family:var(--mono,monospace);font-size:11px;font-weight:800;color:#fff;">${e.side === "BLUE" ? "81st" : "OPFOR"} ${esc(_alKtVig(e.label))}: ${e.clear ? `SEES (${e.distKm.toFixed(2)}km)` : "MASKED"}</span>`;
          }).join(" ");
          vigInline.innerHTML = `
            <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;">
              <span style="font-weight:900;color:#fde047;font-size:12px;">${esc(_alKtVig(curVig.coaLabel))} &middot; ${esc(curVig.hHour)} &mdash; ${esc(_alKtVig(curVig.title))}</span>
              <span style="font-family:var(--mono,monospace);font-size:11px;color:#cbd5e1;">${esc(_alKtVig(curVig.opRole))}</span>
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:4px;">${chips}</div>
            <div><strong style="color:#fda4af;">Enemy Seen / Masked:</strong> ${esc(_alKtVig(curVig.enemyValue))}</div>
            <div><strong style="color:#7dd3fc;">Friendly Overwatch Value:</strong> ${esc(_alKtVig(curVig.friendlyValue))}</div>
          `;""",
        ),
        (
            """    return { drawNow, viewState, setActionsMode: applyVignetteSelection, emitVignetteState };""",
            """    const refreshActorAliases = () => {
      card.querySelectorAll("[data-kt3d-vig]").forEach((btn) => {
        const vi = Number(btn.getAttribute("data-kt3d-vig") || 0);
        if (vigs[vi]) btn.textContent = _alKtVig(vigs[vi].shortPill);
      });
    };
    return { drawNow, viewState, setActionsMode: applyVignetteSelection, emitVignetteState, refreshActorAliases };""",
        ),
        (
            """    const draw3dPin = (lx, ly, z, txt, bgCol, borderCol, stemH, extraPinOpts) => {
      if (Math.abs(lx) > halfM * 1.04 || Math.abs(ly) > halfM * 1.04) return;""",
            """    const draw3dPin = (lx, ly, z, txt, bgCol, borderCol, stemH, extraPinOpts) => {
      if (Math.abs(lx) > halfM * 1.04 || Math.abs(ly) > halfM * 1.04) return;
      if (txt && window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function") {
        txt = window.__aliasThreatText(txt, "OLVANA");
      }""",
        ),
        (
            """    const draw3dPin = (lx, ly, z, txt, bgCol, borderCol, stemH) => {
      if (Math.abs(lx) > halfM * 1.02 || Math.abs(ly) > halfM * 1.02) return;""",
            """    const draw3dPin = (lx, ly, z, txt, bgCol, borderCol, stemH) => {
      if (Math.abs(lx) > halfM * 1.02 || Math.abs(ly) > halfM * 1.02) return;
      if (txt && window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function") {
        txt = window.__aliasThreatText(txt, "OLVANA");
      }""",
        ),
        (
            """    function draw3dCalloutPill(sx, sy, stemTopY, text, bg, borderCol, textCol, hitObj, forcePlace) {
      ctx.font = "800 11.5px Menlo, ui-monospace, SFMono-Regular, monospace";""",
            """    function draw3dCalloutPill(sx, sy, stemTopY, text, bg, borderCol, textCol, hitObj, forcePlace) {
      if (!text) return false;
      if (window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function") {
        text = window.__aliasThreatText(text, "OLVANA");
      }
      ctx.font = "800 11.5px Menlo, ui-monospace, SFMono-Regular, monospace";""",
        ),
        (
            """          .replace(/\\bOPORD_ECOA1\\b/g, "OPORD (COA 1A: Razish Area)").replace(/\\bOPORD_ECOA2\\b/g, "OPORD (COA 2A: Whale Area)").replace(/\\bOPORD_ECOA3\\b/g, "OPORD (COA 3A: Granite Area)");
      }""",
            """          .replace(/\\bOPORD_ECOA1\\b/g, "OPORD (COA 1A: Razish Area)").replace(/\\bOPORD_ECOA2\\b/g, "OPORD (COA 2A: Whale Area)").replace(/\\bOPORD_ECOA3\\b/g, "OPORD (COA 3A: Granite Area)");
      }
      const _origCleanDisplay = cleanDisplay;
      cleanDisplay = function (s) {
        const res = _origCleanDisplay(s);
        return (res && window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function")
          ? window.__aliasThreatText(res, "OLVANA")
          : res;
      };""",
        ),
        (
            """          const stTxt = `${spec.tag} #${bNum}${isDugIn ? " · HD" : ""}`;""",
            """          const _rawStTxt = `${spec.tag} #${bNum}${isDugIn ? " · HD" : ""}`;
          const stTxt = (window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function")
            ? window.__aliasThreatText(_rawStTxt, "OLVANA")
            : _rawStTxt;""",
        ),
        (
            """          const sqLbl = ds.settledBelt ? (hasAtgm ? "9-MAN TRENCH + KORNET" : "9-MAN INF TRENCH") : "ASSAULT SQUAD (WEDGE)";""",
            """          const _rawSqLbl = ds.settledBelt ? (hasAtgm ? "9-MAN TRENCH + KORNET" : "9-MAN INF TRENCH") : "ASSAULT SQUAD (WEDGE)";
          const sqLbl = (window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function")
            ? window.__aliasThreatText(_rawSqLbl, "OLVANA")
            : _rawSqLbl;""",
        ),
        (
            """      function drawNtcBoxBadge(c, ux, uy, lines, accentCol, bgCol, fgCol, mapRect) {
        const sp = worldToScreen(ux, uy);""",
            """      function drawNtcBoxBadge(c, ux, uy, lines, accentCol, bgCol, fgCol, mapRect) {
        if (Array.isArray(lines) && window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function") {
          lines = lines.map((s) => window.__aliasThreatText(s, "OLVANA"));
        }
        const sp = worldToScreen(ux, uy);""",
        ),
        (
            """      function drawHaloText(c, txt, x, y, opts) {
        const font = (opts && opts.font) || "800 10.5px ui-monospace, Menlo, monospace";""",
            """      function drawHaloText(c, txt, x, y, opts) {
        if (txt && window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function") {
          txt = window.__aliasThreatText(txt, "OLVANA");
        }
        const font = (opts && opts.font) || "800 10.5px ui-monospace, Menlo, monospace";""",
        ),
        (
            """        function drawPill(ax, ay, txt, bg, stroke, fg, hitObj, opts) {
          if (!txt) return false;
          const pillAlpha = (opts && opts.alpha !== undefined) ? Number(opts.alpha) : 1.0;
          if (pillAlpha < 0.08) return false;
          const haloOnly = Boolean(opts && opts.haloOnly);
          const subTxt = (opts && opts.subTxt) ? String(opts.subTxt) : "";""",
            """        window.__PILL_TEMPORAL_CACHE__ = _pillTemporalCache.map;
        function drawPill(ax, ay, txt, bg, stroke, fg, hitObj, opts) {
          if (!txt) return false;
          if (window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function") {
            txt = window.__aliasThreatText(txt, "OLVANA");
          }
          const pillAlpha = (opts && opts.alpha !== undefined) ? Number(opts.alpha) : 1.0;
          if (pillAlpha < 0.08) return false;
          const haloOnly = Boolean(opts && opts.haloOnly);
          const _rawSubTxt = (opts && opts.subTxt) ? String(opts.subTxt) : "";
          const subTxt = (_rawSubTxt && window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function")
            ? window.__aliasThreatText(_rawSubTxt, "OLVANA")
            : _rawSubTxt;""",
        ),
        (
            """          { y: padT + 89, h: 23, lbl: "2E 24TH TK",   bg: isVelAcc ? "rgba(184, 50, 39, 0.05)" : "rgba(224, 79, 22, 0.05)",  fg: isVelAcc ? "#a62920" : "#e37e72" }""",
            """          { y: padT + 89, h: 23, lbl: window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" ? "2E 63RD CAB" : "2E 24TH TK",   bg: isVelAcc ? "rgba(184, 50, 39, 0.05)" : "rgba(224, 79, 22, 0.05)",  fg: isVelAcc ? "#a62920" : "#e37e72" }""",
        ),
        (
            """          const g = elSvg("g", { style: "cursor:pointer;" });
          g.appendChild(elSvg("title", {}, `${b.label} | ${b.sTail.toFixed(1)}–${b.sHead.toFixed(1)} km (${b.lengthKm.toFixed(1)} km) | ${b.mode} (${b.compRatio.toFixed(1)}×) ${b.gateName ? "@ " + b.gateName : ""}`));
          g.appendChild(elSvg("rect", {
            x: xL.toFixed(1), y: by.toFixed(1), width: bw.toFixed(1), height: bh.toFixed(1),
            rx: 2.5, ry: 2.5, fill: st.fill, "fill-opacity": st.op,
            stroke: isSel ? "#ffffff" : st.stroke, "stroke-width": isSel ? 2.0 : (b.mode === "DEFILE_JAM" ? 1.3 : 0.8),
            "stroke-dasharray": isStaged ? "3,2" : null
          }));
          if (bw >= 30) {
            const tag = (b.mode === "DEFILE_JAM" && bw >= 58)
              ? `${b.short} ${b.compRatio.toFixed(1)}×`
              : (bw >= 52 ? b.short : b.short.split(" ")[0]);""",
            """          const _alAcc = (s) => (s && window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function") ? window.__aliasThreatText(s, "OLVANA") : String(s || "");
          const _bLabel = _alAcc(b.label);
          const _bShort = _alAcc(b.short);
          const g = elSvg("g", { style: "cursor:pointer;" });
          g.appendChild(elSvg("title", {}, `${_bLabel} | ${b.sTail.toFixed(1)}–${b.sHead.toFixed(1)} km (${b.lengthKm.toFixed(1)} km) | ${b.mode} (${b.compRatio.toFixed(1)}×) ${b.gateName ? "@ " + b.gateName : ""}`));
          g.appendChild(elSvg("rect", {
            x: xL.toFixed(1), y: by.toFixed(1), width: bw.toFixed(1), height: bh.toFixed(1),
            rx: 2.5, ry: 2.5, fill: st.fill, "fill-opacity": st.op,
            stroke: isSel ? "#ffffff" : st.stroke, "stroke-width": isSel ? 2.0 : (b.mode === "DEFILE_JAM" ? 1.3 : 0.8),
            "stroke-dasharray": isStaged ? "3,2" : null
          }));
          if (bw >= 30) {
            const _rawTag = (b.mode === "DEFILE_JAM" && bw >= 58)
              ? `${_bShort} ${b.compRatio.toFixed(1)}×`
              : (bw >= 52 ? _bShort : _alAcc(String(b.short || "").split(" ")[0]));
            const tag = _alAcc(_rawTag);""",
        ),
        (
            """        if (sub) {
          sub.textContent = state.bottomStripMode === "accordion"
            ? "TC 7-100.2 Ruck-March Squeeze (2.4× Red) → Bowl Bloom (Amber/Emerald) · Click bar to inspect"
            : "Click or drag chart to scrub · Wheel zoom · [1–4] Docks · [F] Focus";
        }""",
            """        if (sub) {
          sub.textContent = state.bottomStripMode === "accordion"
            ? `${window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" ? "ATP 7-100.3" : "TC 7-100.2"} Ruck-March Squeeze (2.4× Red) → Bowl Bloom (Amber/Emerald) · Click bar to inspect`
            : "Click or drag chart to scrub · Wheel zoom · [1–4] Docks · [F] Focus";
        }""",
        ),
        (
            """      function renderMareyDiagram() {""",
            """      window.renderMareyDiagram = renderMareyDiagram;
      function renderMareyDiagram() {
        const _mSub = document.getElementById("mareySub");
        if (_mSub && state.bottomStripMode === "accordion") {
          _mSub.textContent = `${window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" ? "ATP 7-100.3" : "TC 7-100.2"} Ruck-March Squeeze (2.4× Red) → Bowl Bloom (Amber/Emerald) · Click bar to inspect`;
        }""",
        ),
        (
            """      function updateFollowChip() {""",
            """      window.updateFollowChip = updateFollowChip;
      function updateFollowChip() {""",
        ),
        (
            """        return `${_simMutationEpoch}|${currentScenarioKey()}|${state.spacingMode}|${state.currentT.toFixed(5)}|${state.btgVariant}|${state.echelonScope}|${state.bdaEch1}|${state.bdaEch2}|${state.killEw21 ? 1 : 0}|${state.ghostMode}|${state.activeFlotId || ""}|${state.enemyMissionFocus}|${state.blueSentinelsOn ? 1 : 0}|${fLen}:${fTail}|${oLen}:${oTail}`;""",
            """        return `${window.__ACTIVE_THREAT_ACTOR__ || "DONOVIA"}|${_simMutationEpoch}|${currentScenarioKey()}|${state.spacingMode}|${state.currentT.toFixed(5)}|${state.btgVariant}|${state.echelonScope}|${state.bdaEch1}|${state.bdaEch2}|${state.killEw21 ? 1 : 0}|${state.ghostMode}|${state.activeFlotId || ""}|${state.enemyMissionFocus}|${state.blueSentinelsOn ? 1 : 0}|${fLen}:${fTail}|${oLen}:${oTail}`;""",
        ),
        (
            """      function renderReaderBoard(frameData) {
        const beatIdx = getActiveReaderBeatIdx(state.currentT);""",
            """      window.renderReaderBoard = function (fdOpt) { return renderReaderBoard(fdOpt || lastFrameData || {}); };
      function renderReaderBoard(frameData) {
        frameData = frameData || lastFrameData || {};
        const _alRb = (s) => (s && window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function") ? window.__aliasThreatText(s, "OLVANA") : s;
        const beatIdx = getActiveReaderBeatIdx(state.currentT);""",
        ),
        (
            """        if (elTitle) elTitle.textContent = beatTitle;""",
            """        if (elTitle) elTitle.textContent = _alRb(beatTitle);""",
        ),
        (
            """          elNarr.innerHTML = spotPrefix + beat.narrate(frameData);""",
            """          elNarr.innerHTML = _alRb(spotPrefix + beat.narrate(frameData));""",
        ),
        (
            """          if (state.killEw21) tags.push(`<span class="rb-alert-tag ew">21st EW KILLED</span>`);""",
            """          if (state.killEw21) tags.push(`<span class="rb-alert-tag ew">${window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" ? "CSZ-181 INEW KILLED" : "21st EW KILLED"}</span>`);""",
        ),
        (
            """        const pinKey = `${beatIdx}:${state.readerPinnedPtrIdx}:${ptrSig}`;""",
            """        const pinKey = `${window.__ACTIVE_THREAT_ACTOR__ || "DONOVIA"}:${beatIdx}:${state.readerPinnedPtrIdx}:${ptrSig}`;""",
        ),
        (
            """        ec.fillText(`NAD83 UTM 11S | CENTER: ${utmToMgrs8(cam.cx, cam.cy)} | 1. CALL -> 2. 2m/4m LiDAR -> 3. TC 7-100.2 2D FORMATIONS`, 12, fy + 16);""",
            """        ec.fillText(`NAD83 UTM 11S | CENTER: ${utmToMgrs8(cam.cx, cam.cy)} | 1. CALL -> 2. 2m/4m LiDAR -> 3. ${window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" ? "ATP 7-100.3 FIVE-SPACE" : "TC 7-100.2 2D FORMATIONS"}`, 12, fy + 16);""",
        ),
        # Widescreen 3D Sand-Table aspect clamp (Math.min(W - padSide*2, H * 1.45)) & bottom HUD clearance across all 4 3D renderers
        (
            """    const isTallPortraitFs = H > W * 1.28 && cssH >= 300;
    const padTop = (isTallPortraitFs ? 68 : 18) * dpr, padBot = (isTallPortraitFs ? 28 : 10) * dpr, padSide = 10 * dpr;
    const zoomMult = Math.max(0.65, Math.min(6.0, Number(camState.zoomMult || 1.0)));
    const portraitBoost = (H > W * 1.18) ? Math.min(1.26, Math.pow(H / Math.max(1, W), 0.30)) : 1.0;
    const baseScale = Math.min(
      (W - padSide * 2) / Math.max(160, uMax - uMin),
      (H - padTop - padBot) / Math.max(110, vMax - vMin)
    ) * portraitBoost;""",
            """    const isTallPortraitFs = H > W * 1.28 && cssH >= 300;
    const padTop = (isTallPortraitFs ? 68 : 26) * dpr, padBot = (isTallPortraitFs ? 44 : 42) * dpr, padSide = 10 * dpr;
    const zoomMult = Math.max(0.65, Math.min(6.0, Number(camState.zoomMult || 1.0)));
    const portraitBoost = (H > W * 1.18) ? Math.min(1.26, Math.pow(H / Math.max(1, W), 0.30)) : 1.0;
    const fitW = Math.min(W - padSide * 2, H * 1.45);
    const baseScale = Math.min(
      fitW / Math.max(160, uMax - uMin),
      (H - padTop - padBot) / Math.max(110, vMax - vMin)
    ) * portraitBoost;""",
        ),
        (
            """    const isTallPortraitFs = H > W * 1.28 && cssH >= 300;
    const padTop = (isTallPortraitFs ? 68 : 18) * dpr, padBot = (isTallPortraitFs ? 28 : 10) * dpr, padSide = 10 * dpr;
    const zoomMult = Math.max(0.65, Math.min(6.0, Number(viewState.zoomMult || 1.0)));
    const portraitBoost = (H > W * 1.18) ? Math.min(1.26, Math.pow(H / Math.max(1, W), 0.30)) : 1.0;
    const baseScale = Math.min(
      (W - padSide * 2) / Math.max(200, uMax - uMin),
      (H - padTop - padBot) / Math.max(120, vMax - vMin)
    ) * portraitBoost;
    const scale = baseScale * zoomMult;
    const fLx = Number(viewState.focusLx || 0), fLy = Number(viewState.focusLy || 0);
    const fZ = (fLx !== 0 || fLy !== 0) ? mesh.sampleLocalE(fLx, fLy) : midE;
    const fRx = fLx * cosY - fLy * sinY;
    const fDepth = fLx * sinY + fLy * cosY;
    const baseCx = W * 0.5 - ((uMin + uMax) * 0.5) * baseScale;
    const baseCy = padTop + ((H - padTop - padBot) * 0.5) - ((vMin + vMax) * 0.5) * baseScale;
    const blendF = Math.min(1.0, Math.max(0.0, (zoomMult - 1.0) / 0.65));
    const cxScr = (1 - blendF) * (baseCx - fRx * scale) + blendF * (W * 0.5 - fRx * scale);
    const cyScr = (1 - blendF) * (baseCy + fDepth * sinP * scale) + blendF * (H * 0.50 + fDepth * sinP * scale + (fZ - midE) * exag * cosP * scale);

    const proj = (lx, ly, z) => {
      const rx = lx * cosY - ly * sinY;
      const depth = lx * sinY + ly * cosY;
      return [cxScr + rx * scale, cyScr - depth * sinP * scale - (z - midE) * exag * cosP * scale];
    };

    const vx = new Float32Array(gw * gw);
    const vy = new Float32Array(gw * gw);
    for (let j = 0; j < gw; j++) {
      const ly = -halfM + j * cellM;
      for (let i = 0; i < gw; i++) {
        const lx = -halfM + i * cellM;
        const idx = j * gw + i;
        const rx = lx * cosY - ly * sinY;
        const depth = lx * sinY + ly * cosY;
        vx[idx] = cxScr + rx * scale;
        vy[idx] = cyScr - depth * sinP * scale - (elev[idx] - midE) * exag * cosP * scale;
      }
    }

    const minorStep = (viewState.hdCut || zoomMult >= 2.3) ? 5.0 : 10.0;""",
            """    const isTallPortraitFs = H > W * 1.28 && cssH >= 300;
    const padTop = (isTallPortraitFs ? 68 : 26) * dpr, padBot = (isTallPortraitFs ? 44 : 42) * dpr, padSide = 10 * dpr;
    const zoomMult = Math.max(0.65, Math.min(6.0, Number(viewState.zoomMult || 1.0)));
    const portraitBoost = (H > W * 1.18) ? Math.min(1.26, Math.pow(H / Math.max(1, W), 0.30)) : 1.0;
    const fitW = Math.min(W - padSide * 2, H * 1.45);
    const baseScale = Math.min(
      fitW / Math.max(200, uMax - uMin),
      (H - padTop - padBot) / Math.max(120, vMax - vMin)
    ) * portraitBoost;
    const scale = baseScale * zoomMult;
    const fLx = Number(viewState.focusLx || 0), fLy = Number(viewState.focusLy || 0);
    const fZ = (fLx !== 0 || fLy !== 0) ? mesh.sampleLocalE(fLx, fLy) : midE;
    const fRx = fLx * cosY - fLy * sinY;
    const fDepth = fLx * sinY + fLy * cosY;
    const baseCx = W * 0.5 - ((uMin + uMax) * 0.5) * baseScale;
    const baseCy = padTop + ((H - padTop - padBot) * 0.5) - ((vMin + vMax) * 0.5) * baseScale;
    const blendF = Math.min(1.0, Math.max(0.0, (zoomMult - 1.0) / 0.65));
    const cxScr = (1 - blendF) * (baseCx - fRx * scale) + blendF * (W * 0.5 - fRx * scale);
    const cyScr = (1 - blendF) * (baseCy + fDepth * sinP * scale) + blendF * (H * 0.50 + fDepth * sinP * scale + (fZ - midE) * exag * cosP * scale);

    const proj = (lx, ly, z) => {
      const rx = lx * cosY - ly * sinY;
      const depth = lx * sinY + ly * cosY;
      return [cxScr + rx * scale, cyScr - depth * sinP * scale - (z - midE) * exag * cosP * scale];
    };

    const vx = new Float32Array(gw * gw);
    const vy = new Float32Array(gw * gw);
    for (let j = 0; j < gw; j++) {
      const ly = -halfM + j * cellM;
      for (let i = 0; i < gw; i++) {
        const lx = -halfM + i * cellM;
        const idx = j * gw + i;
        const rx = lx * cosY - ly * sinY;
        const depth = lx * sinY + ly * cosY;
        vx[idx] = cxScr + rx * scale;
        vy[idx] = cyScr - depth * sinP * scale - (elev[idx] - midE) * exag * cosP * scale;
      }
    }

    const minorStep = (viewState.hdCut || zoomMult >= 2.3) ? 5.0 : 10.0;""",
        ),
        (
            """    const isTallPortraitFs = H > W * 1.28 && cssH >= 300;
    const padTop = (isTallPortraitFs ? 68 : 18) * dpr, padBot = (isTallPortraitFs ? 28 : 10) * dpr, padSide = 10 * dpr;
    const zoomMult = Math.max(0.65, Math.min(6.0, Number(viewState.zoomMult || 1.0)));
    const portraitBoost = (H > W * 1.18) ? Math.min(1.26, Math.pow(H / Math.max(1, W), 0.30)) : 1.0;
    const baseScale = Math.min(
      (W - padSide * 2) / Math.max(200, uMax - uMin),
      (H - padTop - padBot) / Math.max(120, vMax - vMin)
    ) * portraitBoost;
    const scale = baseScale * zoomMult;
    const fLx = Number(viewState.focusLx || 0), fLy = Number(viewState.focusLy || 0);
    const fZ = (fLx !== 0 || fLy !== 0) ? mesh.sampleLocalE(fLx, fLy) : midE;
    const fRx = fLx * cosY - fLy * sinY;
    const fDepth = fLx * sinY + fLy * cosY;
    const baseCx = W * 0.5 - ((uMin + uMax) * 0.5) * baseScale;
    const baseCy = padTop + ((H - padTop - padBot) * 0.5) - ((vMin + vMax) * 0.5) * baseScale;
    const blendF = Math.min(1.0, Math.max(0.0, (zoomMult - 1.0) / 0.65));
    const cxScr = (1 - blendF) * (baseCx - fRx * scale) + blendF * (W * 0.5 - fRx * scale);
    const cyScr = (1 - blendF) * (baseCy + fDepth * sinP * scale) + blendF * (H * 0.50 + fDepth * sinP * scale + (fZ - midE) * exag * cosP * scale);

    const proj = (lx, ly, z) => {
      const rx = lx * cosY - ly * sinY;
      const depth = lx * sinY + ly * cosY;
      return [cxScr + rx * scale, cyScr - depth * sinP * scale - (z - midE) * exag * cosP * scale];
    };

    const vx = new Float32Array(gw * gw);
    const vy = new Float32Array(gw * gw);
    for (let j = 0; j < gw; j++) {
      const ly = -halfM + j * cellM;
      for (let i = 0; i < gw; i++) {
        const lx = -halfM + i * cellM;
        const idx = j * gw + i;
        const rx = lx * cosY - ly * sinY;
        const depth = lx * sinY + ly * cosY;
        vx[idx] = cxScr + rx * scale;
        vy[idx] = cyScr - depth * sinP * scale - (elev[idx] - midE) * exag * cosP * scale;
      }
    }

    const minorStep = (viewState.hdCut || zoomMult >= 2.2) ? 5.0 : 10.0;""",
            """    const isTallPortraitFs = H > W * 1.28 && cssH >= 300;
    const padTop = (isTallPortraitFs ? 68 : 26) * dpr, padBot = (isTallPortraitFs ? 44 : 42) * dpr, padSide = 10 * dpr;
    const zoomMult = Math.max(0.65, Math.min(6.0, Number(viewState.zoomMult || 1.0)));
    const portraitBoost = (H > W * 1.18) ? Math.min(1.26, Math.pow(H / Math.max(1, W), 0.30)) : 1.0;
    const fitW = Math.min(W - padSide * 2, H * 1.45);
    const baseScale = Math.min(
      fitW / Math.max(200, uMax - uMin),
      (H - padTop - padBot) / Math.max(120, vMax - vMin)
    ) * portraitBoost;
    const scale = baseScale * zoomMult;
    const fLx = Number(viewState.focusLx || 0), fLy = Number(viewState.focusLy || 0);
    const fZ = (fLx !== 0 || fLy !== 0) ? mesh.sampleLocalE(fLx, fLy) : midE;
    const fRx = fLx * cosY - fLy * sinY;
    const fDepth = fLx * sinY + fLy * cosY;
    const baseCx = W * 0.5 - ((uMin + uMax) * 0.5) * baseScale;
    const baseCy = padTop + ((H - padTop - padBot) * 0.5) - ((vMin + vMax) * 0.5) * baseScale;
    const blendF = Math.min(1.0, Math.max(0.0, (zoomMult - 1.0) / 0.65));
    const cxScr = (1 - blendF) * (baseCx - fRx * scale) + blendF * (W * 0.5 - fRx * scale);
    const cyScr = (1 - blendF) * (baseCy + fDepth * sinP * scale) + blendF * (H * 0.50 + fDepth * sinP * scale + (fZ - midE) * exag * cosP * scale);

    const proj = (lx, ly, z) => {
      const rx = lx * cosY - ly * sinY;
      const depth = lx * sinY + ly * cosY;
      return [cxScr + rx * scale, cyScr - depth * sinP * scale - (z - midE) * exag * cosP * scale];
    };

    const vx = new Float32Array(gw * gw);
    const vy = new Float32Array(gw * gw);
    for (let j = 0; j < gw; j++) {
      const ly = -halfM + j * cellM;
      for (let i = 0; i < gw; i++) {
        const lx = -halfM + i * cellM;
        const idx = j * gw + i;
        const rx = lx * cosY - ly * sinY;
        const depth = lx * sinY + ly * cosY;
        vx[idx] = cxScr + rx * scale;
        vy[idx] = cyScr - depth * sinP * scale - (elev[idx] - midE) * exag * cosP * scale;
      }
    }

    const minorStep = (viewState.hdCut || zoomMult >= 2.2) ? 5.0 : 10.0;""",
        ),
        (
            """    const isTallPortraitFs = H > W * 1.28 && cssH >= 300;
    const padTop = (isTallPortraitFs ? 68 : 18) * dpr, padBot = (isTallPortraitFs ? 28 : 10) * dpr, padSide = 10 * dpr;
    const zoomMult = Math.max(0.65, Math.min(6.0, Number(viewState.zoomMult || 1.0)));
    const portraitBoost = (H > W * 1.18) ? Math.min(1.26, Math.pow(H / Math.max(1, W), 0.30)) : 1.0;
    const baseScale = Math.min((W - padSide * 2) / Math.max(200, uMax - uMin), (H - padTop - padBot) / Math.max(120, vMax - vMin)) * portraitBoost;""",
            """    const isTallPortraitFs = H > W * 1.28 && cssH >= 300;
    const padTop = (isTallPortraitFs ? 68 : 26) * dpr, padBot = (isTallPortraitFs ? 44 : 42) * dpr, padSide = 10 * dpr;
    const zoomMult = Math.max(0.65, Math.min(6.0, Number(viewState.zoomMult || 1.0)));
    const portraitBoost = (H > W * 1.18) ? Math.min(1.26, Math.pow(H / Math.max(1, W), 0.30)) : 1.0;
    const fitW = Math.min(W - padSide * 2, H * 1.45);
    const baseScale = Math.min(fitW / Math.max(200, uMax - uMin), (H - padTop - padBot) / Math.max(120, vMax - vMin)) * portraitBoost;""",
        ),
        # Export clear3dMeshCaches & refresh standalone 3D embeds when high-res LiDAR patches hydrate + clamp DEM perimeter smoothly
        (
            """    mountInteractiveRouteOrBowl3dCard,
    openExpanded3dTheatre,
  };""",
            """    mountInteractiveRouteOrBowl3dCard,
    openExpanded3dTheatre,
    clear3dMeshCaches: function () {
      _geomCache.clear();
      _meshCache.clear();
      _ktMeshCache.clear();
      _naiMeshCache.clear();
      _routeMeshCache.clear();
    },
  };""",
        ),
        (
            """          if (typeof invalidateFineViewportCaches === "function") invalidateFineViewportCaches();
          if (typeof renderFrame === "function") renderFrame();""",
            """          if (typeof invalidateFineViewportCaches === "function") invalidateFineViewportCaches();
          if (typeof window.__onHiLidarPatchesHydrated === "function") window.__onHiLidarPatchesHydrated();
          if (typeof renderFrame === "function") renderFrame();""",
        ),
        (
            """        const fx = ((ux - TG.xmin) / (TG.xmax - TG.xmin)) * (TG.nx - 1);
        const fy = ((TG.ymax - uy) / (TG.ymax - TG.ymin)) * (TG.ny - 1); // north-up
        if (fx < 0 || fx > TG.nx - 1 || fy < 0 || fy > TG.ny - 1) {
          return { elevM: 760, slopeDeg: 4, surfIdx: 1, surfLabel: `Outside ${TG.cellM}m Grid`, dust: 0.22, distMsrM: 2500, valid: false };
        }""",
            """        const rawFx = ((ux - TG.xmin) / (TG.xmax - TG.xmin)) * (TG.nx - 1);
        const rawFy = ((TG.ymax - uy) / (TG.ymax - TG.ymin)) * (TG.ny - 1); // north-up
        const fx = Math.max(0, Math.min(TG.nx - 1, rawFx));
        const fy = Math.max(0, Math.min(TG.ny - 1, rawFy));""",
        ),
        # Smoked Obsidian Right-Click Context Menu: #F59E0B MGRS accent, OLVANA text aliasing, 10px viewport edge clamp & 3D stationary right-click
        (
            """      function openContextMenu(clientX, clientY, title, subtitle, items) {
        const menu = document.getElementById("ctxMenu");
        if (!menu) return;
        menu.innerHTML = "";
        const hdr = document.createElement("div");
        hdr.className = "ctx-hdr";
        hdr.innerHTML =
          `<div class="ctx-hdr-title">${escHtml(title)}</div>` +
          (subtitle ? `<div class="ctx-hdr-sub">${escHtml(subtitle)}</div>` : "");
        menu.appendChild(hdr);

        items.forEach((it) => {
          if (it.sep) {
            const sep = document.createElement("div");
            sep.className = "ctx-sep";
            menu.appendChild(sep);
            return;
          }
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "ctx-item" + (it.cls ? " " + it.cls : "");
          if (it.actionId) btn.dataset.ctxAction = it.actionId;
          btn.innerHTML = `<span>${escHtml(it.label)}</span>` + (it.hint ? `<span class="ctx-hint">${escHtml(it.hint)}</span>` : "");
          btn.addEventListener("click", (ev) => {
            ev.stopPropagation();
            closeContextMenu();
            if (typeof it.onClick === "function") it.onClick();
          });
          menu.appendChild(btn);
        });

        menu.style.display = "block";
        menu.style.left = "0px";
        menu.style.top = "0px";
        const mw = menu.offsetWidth || 230;
        const mh = menu.offsetHeight || 180;
        const x = Math.max(8, Math.min(window.innerWidth - mw - 8, Number(clientX || 0)));
        const y = Math.max(8, Math.min(window.innerHeight - mh - 8, Number(clientY || 0)));
        menu.style.left = x + "px";
        menu.style.top = y + "px";
      }""",
            """      window.__openCanvasContextMenuBridge = function (clientX, clientY, sx, sy) {
        return openCanvasContextMenu(clientX, clientY, sx, sy);
      };
      function openContextMenu(clientX, clientY, title, subtitle, items) {
        const menu = document.getElementById("ctxMenu");
        if (!menu) return;
        const _alCtx = (s) => (s && window.__ACTIVE_THREAT_ACTOR__ === "OLVANA" && typeof window.__aliasThreatText === "function")
          ? window.__aliasThreatText(s, "OLVANA")
          : String(s || "");
        const cleanTitle = _alCtx(title);
        const cleanSub = subtitle ? _alCtx(subtitle) : "";
        const fmtTitleHtml = escHtml(cleanTitle).replace(
          /\\b(11S\\s+[A-Z]{2}\\s+\\d{4}\\s+\\d{4})\\b/g,
          '<span class="ctx-mgrs-accent">$1</span>'
        );
        menu.innerHTML = "";
        const hdr = document.createElement("div");
        hdr.className = "ctx-hdr";
        hdr.innerHTML =
          `<div class="ctx-hdr-title">${fmtTitleHtml}</div>` +
          (cleanSub ? `<div class="ctx-hdr-sub">${escHtml(cleanSub)}</div>` : "");
        menu.appendChild(hdr);

        items.forEach((it) => {
          if (it.sep) {
            const sep = document.createElement("div");
            sep.className = "ctx-sep";
            menu.appendChild(sep);
            return;
          }
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "ctx-item" + (it.cls ? " " + it.cls : "");
          if (it.actionId) btn.dataset.ctxAction = it.actionId;
          const lblTxt = _alCtx(it.label);
          btn.innerHTML = `<span>${escHtml(lblTxt)}</span>` + (it.hint ? `<span class="ctx-hint">${escHtml(it.hint)}</span>` : "");
          btn.addEventListener("click", (ev) => {
            ev.stopPropagation();
            closeContextMenu();
            if (typeof it.onClick === "function") it.onClick();
          });
          menu.appendChild(btn);
        });

        menu.style.display = "block";
        menu.style.left = "0px";
        menu.style.top = "0px";
        const mw = menu.offsetWidth || 256;
        const mh = menu.offsetHeight || 220;
        const isExpoMap = document.documentElement.classList.contains("expo-headless-map");
        let minY = 10;
        let botPad = 10;
        if (isExpoMap) {
          const rootCs = getComputedStyle(document.documentElement);
          const topRes = parseFloat(rootCs.getPropertyValue("--expo-top-reserve")) || 104;
          const botRes = parseFloat(rootCs.getPropertyValue("--expo-bottom-reserve")) || 184;
          if (window.innerHeight - topRes - botRes >= mh + 8) {
            minY = Math.max(10, Math.round(topRes));
            botPad = Math.max(10, Math.round(botRes));
          }
        }
        const maxX = Math.max(10, window.innerWidth - mw - 10);
        const maxY = Math.max(minY, window.innerHeight - mh - botPad);
        const x = Math.max(10, Math.min(maxX, Number(clientX || 0)));
        const y = Math.max(minY, Math.min(maxY, Number(clientY || 0)));
        menu.style.left = x + "px";
        menu.style.top = y + "px";
      }""",
        ),
        (
            """    hudCvs.addEventListener("contextmenu", (ev) => {
      if (st3d.active) ev.preventDefault();
    });""",
            """    hudCvs.addEventListener("contextmenu", (ev) => {
      if (!st3d.active) return;
      ev.preventDefault();
      if ((st3d.mouseDrag && st3d.mouseDrag.moved) || (st3d._lastRightDragMovedAt && performance.now() - st3d._lastRightDragMovedAt < 220)) {
        return;
      }
      if (st3d.mouseDrag && !st3d.mouseDrag.moved) {
        st3d.mouseDrag = null;
      }
      const rect = hudCvs.getBoundingClientRect();
      if (typeof window.__openCanvasContextMenuBridge === "function") {
        window.__openCanvasContextMenuBridge(ev.clientX, ev.clientY, ev.clientX - rect.left, ev.clientY - rect.top);
      }
    });""",
        ),
        (
            """    window.addEventListener("mouseup", () => {
      if (!st3d.active || !st3d.mouseDrag) return;
      const eng = getEng();
      const md = st3d.mouseDrag;
      st3d.mouseDrag = null;""",
            """    window.addEventListener("mouseup", () => {
      if (!st3d.active || !st3d.mouseDrag) return;
      const eng = getEng();
      const md = st3d.mouseDrag;
      if (md.mode === "orbit" && md.moved) {
        st3d._lastRightDragMovedAt = performance.now();
      }
      st3d.mouseDrag = null;""",
        ),
        # COFM 2-Point [A -> B] Context Menu, 2D/3D Tap Picker, Window Helpers & Swath Corridor Overlay
        (
            """          { label: "Drop Enemy SPOTREP Here", hint: "ETA", cls: "danger", actionId: "drop-spotrep-here", onClick: () => setSpotrep({ x: ux, y: uy }) },""",
            """          { label: "COFM: Set Blue Origin [A]", hint: "Blue A", cls: "emerald", actionId: "cofm-set-origin-a", onClick: () => { if (typeof window.__setCofmMapPoint === "function") window.__setCofmMapPoint("A", ux, uy, false); } },
          { label: "COFM: Set Red Objective [B]", hint: "Red B", cls: "danger", actionId: "cofm-set-obj-b", onClick: () => { if (typeof window.__setCofmMapPoint === "function") window.__setCofmMapPoint("B", ux, uy, false); } },
          ...((typeof window.__getCofmContextItems === "function") ? window.__getCofmContextItems() : []),
          { sep: true },
          { label: "Drop Enemy SPOTREP Here", hint: "ETA", cls: "danger", actionId: "drop-spotrep-here", onClick: () => setSpotrep({ x: ux, y: uy }) },""",
        ),
        (
            """      function handleCanvasPrimaryTap(sx, sy, opts) {""",
            """      function handleCanvasPrimaryTap(sx, sy, opts) {
        if (state.activeTool === "cofm_ab" && typeof window.__handleCofmTapWorld === "function") {
          const wCofm = screenToWorld(sx, sy);
          window.__handleCofmTapWorld(wCofm[0], wCofm[1]);
          return true;
        }""",
        ),
        (
            """        if (state.activeTool === "op") {
          dropOpPin(w[0], w[1]);
          state.activeTool = "pan"; updateToolUI();
          return;
        }""",
            """        if (state.activeTool === "cofm_ab" && typeof window.__handleCofmTapWorld === "function") {
          window.__handleCofmTapWorld(w[0], w[1]);
          return;
        }
        if (state.activeTool === "op") {
          dropOpPin(w[0], w[1]);
          state.activeTool = "pan"; updateToolUI();
          return;
        }""",
        ),
        (
            """          // Active placement tools on touch tap
          if (state.activeTool === "op") {""",
            """          // Active placement tools on touch tap
          if (state.activeTool === "cofm_ab" && typeof window.__handleCofmTapWorld === "function") {
            window.__handleCofmTapWorld(w[0], w[1]);
            return;
          }
          if (state.activeTool === "op") {""",
        ),
        (
            """        // 22. #4 Shift+Drag Caliper / LOS Line
        let calResult = null;""",
            """        if (typeof window.__drawCofm2dOverlay === "function") {
          window.__drawCofm2dOverlay(ctx, worldToScreen, pxPerM(), viewW, viewH);
        }

        // 22. #4 Shift+Drag Caliper / LOS Line
        let calResult = null;""",
        ),
        (
            """      }
    }

    ctx.restore();
  }

  // ==================== MULTI-TOUCH (PAN / PINCH / TWIST / TILT) & DESKTOP ORBIT ====================""",
            """      }
    }
    if (typeof window.__drawCofm3dOverlay === "function") {
      window.__drawCofm3dOverlay(ctx, sampleZ, projectWorld3d, W, H);
    }

    ctx.restore();
  }

  // ==================== MULTI-TOUCH (PAN / PINCH / TWIST / TILT) & DESKTOP ORBIT ====================""",
        ),
        (
            """      window.screenToWorld = screenToWorld;""",
            """      window.screenToWorld = screenToWorld;
      window.sampleTerrain = sampleTerrain;
      window.utmToMgrs8 = utmToMgrs8;
      window.showToast = showToast;
      window.setZoom = setZoom;""",
        ),
    ]
    out = mob_src
    for old, new in replacements:
        cnt = out.count(old)
        assert cnt == 1, f"Expected 1 occurrence in mobile HTML patch, found {cnt} for: {old[:80]!r}"
        out = out.replace(old, new, 1)
    return out


def write_cofm_dem_grid_ts(tp: dict[str, Any], out_ts_path: Path) -> None:
    """Emit deterministic 200m (330x330) offline Fort Irwin Bare-Earth LiDAR DEM grid for <1ms TypeScript 5-lane swath sampling."""
    tg = tp["terrain_grid"]
    nx, ny = int(tg["nx"]), int(tg["ny"])
    xmin, ymin, xmax, ymax = [float(v) for v in tg["bounds"]]
    elev_scale = float(tg.get("elev_scale", 0.1))

    def dec(b64_s: str) -> bytes:
        raw = base64.b64decode(b64_s)
        try:
            return zlib.decompress(raw)
        except zlib.error:
            return raw

    elev_dm = np.frombuffer(dec(tg["elev_m_i16_b64"]), dtype="<i2").reshape((ny, nx))
    slp_deg = np.frombuffer(dec(tg["slope_deg_u8_b64"]), dtype=np.uint8).reshape((ny, nx))
    surf_u8 = np.frombuffer(dec(tg["surface_class_u8_b64"]), dtype=np.uint8).reshape((ny, nx))

    step = 2  # 200m grid: 330x330 across 66km x 66km Fort Irwin box
    e_sub = np.round(elev_dm[::step, ::step].astype(np.float32) * (elev_scale * 10.0)).clip(0, 60000).astype("<u2")
    # Preserve sharp >18 deg Fort Irwin crag shoulders across 2x2 100m->200m cells
    s00 = slp_deg[0::step, 0::step].astype(np.uint16)
    s01 = slp_deg[0::step, 1::step].astype(np.uint16)
    s10 = slp_deg[1::step, 0::step].astype(np.uint16)
    s11 = slp_deg[1::step, 1::step].astype(np.uint16)
    s_max = np.maximum(np.maximum(s00, s01), np.maximum(s10, s11))
    s_sub = np.round(s00 * 0.35 + s_max * 0.65).clip(0, 90).astype(np.uint8)
    c_sub = surf_u8[::step, ::step].astype(np.uint8)
    sub_ny, sub_nx = e_sub.shape

    e_b64 = base64.b64encode(e_sub.tobytes()).decode("ascii")
    s_b64 = base64.b64encode(s_sub.tobytes()).decode("ascii")
    c_b64 = base64.b64encode(c_sub.tobytes()).decode("ascii")

    ts_src = f"""// Auto-generated by scripts/sync_compiler_data.py from Stage 1-2 northern_march_terrain_pack.json (read-only).
// 100% offline Bare-Earth Fort Irwin LiDAR 200m grid ({sub_nx}x{sub_ny}) for <1ms 5-lane x 32-station COFM swath raycasting.

export const COFM_DEM_META = {{
  nx: {sub_nx},
  ny: {sub_ny},
  xmin: {xmin},
  ymin: {ymin},
  xmax: {xmax},
  ymax: {ymax},
  elevScale: 0.1,
  slopeScale: 1.0,
}} as const;

const ELEV_U16_B64 = '{e_b64}';
const SLOPE_U8_B64 = '{s_b64}';
const SURF_U8_B64 = '{c_b64}';

const B64_LUT = (() => {{
  const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
  const lut = new Int16Array(128).fill(-1);
  for (let i = 0; i < chars.length; i++) lut[chars.charCodeAt(i)] = i;
  return lut;
}})();

function decodeBase64Bytes(b64: string): Uint8Array {{
  let pad = 0;
  if (b64.endsWith('==')) pad = 2;
  else if (b64.endsWith('=')) pad = 1;
  const outLen = ((b64.length * 3) >> 2) - pad;
  const out = new Uint8Array(outLen);
  let o = 0;
  for (let i = 0; i < b64.length; i += 4) {{
    const c0 = B64_LUT[b64.charCodeAt(i)] ?? 0;
    const c1 = B64_LUT[b64.charCodeAt(i + 1)] ?? 0;
    const c2 = B64_LUT[b64.charCodeAt(i + 2)] ?? 0;
    const c3 = B64_LUT[b64.charCodeAt(i + 3)] ?? 0;
    const triple = (c0 << 18) | (c1 << 12) | (Math.max(0, c2) << 6) | Math.max(0, c3);
    if (o < outLen) out[o++] = (triple >> 16) & 0xff;
    if (o < outLen) out[o++] = (triple >> 8) & 0xff;
    if (o < outLen) out[o++] = triple & 0xff;
  }}
  return out;
}}

let _elevArr: Uint16Array | null = null;
let _slopeArr: Uint8Array | null = null;
let _surfArr: Uint8Array | null = null;

function ensureDecoded(): {{ elev: Uint16Array; slope: Uint8Array; surf: Uint8Array }} {{
  if (!_elevArr || !_slopeArr || !_surfArr) {{
    const eb = decodeBase64Bytes(ELEV_U16_B64);
    _elevArr = new Uint16Array(eb.buffer, eb.byteOffset, eb.byteLength >> 1);
    _slopeArr = decodeBase64Bytes(SLOPE_U8_B64);
    _surfArr = decodeBase64Bytes(SURF_U8_B64);
  }}
  return {{ elev: _elevArr, slope: _slopeArr, surf: _surfArr }};
}}

export interface CofmDemSample {{
  elevM: number;
  slopeDeg: number;
  surfIdx: number;
}}

export function sampleCofmOfflineDem(wx: number, wy: number): CofmDemSample {{
  const {{ elev, slope, surf }} = ensureDecoded();
  const {{ nx, ny, xmin, ymin, xmax, ymax }} = COFM_DEM_META;
  const rawFx = ((wx - xmin) / (xmax - xmin)) * (nx - 1);
  const rawFy = ((ymax - wy) / (ymax - ymin)) * (ny - 1); // north-up
  const fx = Math.max(0, Math.min(nx - 1.0001, rawFx));
  const fy = Math.max(0, Math.min(ny - 1.0001, rawFy));
  const ix0 = Math.floor(fx);
  const iy0 = Math.floor(fy);
  const ix1 = Math.min(nx - 1, ix0 + 1);
  const iy1 = Math.min(ny - 1, iy0 + 1);
  const tx = fx - ix0;
  const ty = fy - iy0;
  const itx = 1 - tx;
  const ity = 1 - ty;

  const i00 = iy0 * nx + ix0;
  const i10 = iy0 * nx + ix1;
  const i01 = iy1 * nx + ix0;
  const i11 = iy1 * nx + ix1;

  const elevDm =
    (elev[i00] * itx + elev[i10] * tx) * ity +
    (elev[i01] * itx + elev[i11] * tx) * ty;
  const slpHd =
    (slope[i00] * itx + slope[i10] * tx) * ity +
    (slope[i01] * itx + slope[i11] * tx) * ty;
  const nIdx = Math.round(fy) * nx + Math.round(fx);

  return {{
    elevM: elevDm * 0.1,
    slopeDeg: slpHd * 1.0,
    surfIdx: surf[nIdx] ?? 1,
  }};
}}
"""
    out_ts_path.write_text(ts_src, encoding="utf-8")


def merge_weg_staging_into_catalogs(
    dgf_raw: list[dict[str, Any]],
    olvana_pack: dict[str, Any],
    olvana_pack_path: Path,
    olvana_ts_path: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Idempotently merge 36 official ODIN WEG GSR/Support vehicles + 4 photo fixes (#605/#610)."""
    staging_path = COMPILER_ROOT / "data" / "weg_gsr_and_support_staging.json"
    assert staging_path.is_file(), f"Missing WEG staging file: {staging_path}"
    stg = json.loads(staging_path.read_text(encoding="utf-8"))
    photo_fixes: dict[str, str] = stg.get("photoFixes") or {}
    stg_donovia: list[dict[str, Any]] = stg.get("donoviaVehicles") or []
    stg_olvana: list[dict[str, Any]] = stg.get("olvanaVehicles") or []

    # 1. Donovia (50 -> 68 systems, 4 photo fixes -> 68/68 real WebP photos)
    dgf_by_id: dict[str, dict[str, Any]] = {}
    dgf_order: list[str] = []
    for v in dgf_raw:
        rec = dict(v)
        vid = str(rec.get("id") or "")
        if vid in photo_fixes and (not rec.get("image_uri") or str(rec.get("image_uri", "")).strip() == ""):
            rec["image_uri"] = photo_fixes[vid]
        elif vid in photo_fixes and not str(rec.get("image_uri", "")).startswith("data:image/webp;base64,"):
            rec["image_uri"] = photo_fixes[vid]
        dgf_by_id[vid] = rec
        dgf_order.append(vid)

    for v in stg_donovia:
        rec = dict(v)
        vid = str(rec["id"])
        if vid not in dgf_by_id:
            dgf_order.append(vid)
        dgf_by_id[vid] = rec

    dgf_merged = sanitize_odin_date_vehicles([dgf_by_id[vid] for vid in dgf_order])
    assert len(dgf_merged) == 68, f"Expected 68 Donovia vehicles, got {len(dgf_merged)}"
    missing_dgf_imgs = [v.get("id") for v in dgf_merged if not str(v.get("image_uri") or "").startswith("data:image/webp;base64,")]
    assert not missing_dgf_imgs, f"Donovia vehicles missing WebP image_uri: {missing_dgf_imgs}"

    # 2. Olvana (35 -> 53 systems, 53/53 real WebP photos, OPFOR before trailing BLUE_81_MBCT reference cards)
    olv_existing = list(olvana_pack.get("vehicles") or [])
    olv_by_id: dict[str, dict[str, Any]] = {}
    olv_opfor_ids: list[str] = []
    olv_blue_ids: list[str] = []
    for v in olv_existing:
        rec = dict(v)
        vid = str(rec["id"])
        if vid in photo_fixes and not str(rec.get("image_uri") or "").startswith("data:image/webp;base64,"):
            rec["image_uri"] = photo_fixes[vid]
        olv_by_id[vid] = rec
        if str(rec.get("faction") or "").upper() == "BLUE" or rec.get("role_group") == "BLUE_81_MBCT":
            olv_blue_ids.append(vid)
        else:
            olv_opfor_ids.append(vid)

    for v in stg_olvana:
        rec = dict(v)
        vid = str(rec["id"])
        if vid not in olv_by_id:
            olv_opfor_ids.append(vid)
        olv_by_id[vid] = rec

    olv_merged = sanitize_odin_date_vehicles([olv_by_id[vid] for vid in (olv_opfor_ids + olv_blue_ids)])
    assert len(olv_merged) == 53, f"Expected 53 Olvana vehicles, got {len(olv_merged)}"
    missing_olv_imgs = [v.get("id") for v in olv_merged if not str(v.get("image_uri") or "").startswith("data:image/webp;base64,")]
    assert not missing_olv_imgs, f"Olvana vehicles missing WebP image_uri: {missing_olv_imgs}"

    updated_olvana_pack = dict(olvana_pack)
    updated_olvana_pack["vehicles"] = olv_merged
    updated_olvana_pack["hardwareCue"] = (
        "ZTZ-99A · ZTQ-15 · ZBD-04A · ZBL-08 · PCL-181 · HQ-17A · JY-17A GSR · WZ-19 · CSZ-181"
    )

    # Persist updated data/odin_date_olvana_opaa_pack.json if changed
    next_olv_json = json.dumps(updated_olvana_pack, indent=2, ensure_ascii=False) + "\n"
    if olvana_pack_path.read_text(encoding="utf-8") != next_olv_json:
        olvana_pack_path.write_text(next_olv_json, encoding="utf-8")

    # Sync FALLBACK_OLVANA_PACK_CORE inside src/data/olvanaOpaaThreatPack.ts
    if olvana_ts_path.is_file():
        ts_text = olvana_ts_path.read_text(encoding="utf-8")
        start_marker = "const FALLBACK_OLVANA_PACK_CORE = ("
        end_marker = ") as unknown as OlvanaOpaaPack;"
        s_idx = ts_text.find(start_marker)
        e_idx = ts_text.find(end_marker)
        assert s_idx > 0 and e_idx > s_idx, "Could not locate FALLBACK_OLVANA_PACK_CORE markers in olvanaOpaaThreatPack.ts"
        core_json_literal = json.dumps(updated_olvana_pack, indent=2, ensure_ascii=False)
        next_ts = (
            ts_text[: s_idx + len(start_marker)]
            + core_json_literal
            + ts_text[e_idx:]
        )
        next_ts = next_ts.replace(
            "fromCatalog.vehicles.length === FALLBACK_OLVANA_PACK_CORE.vehicles.length",
            "fromCatalog.vehicles.length >= FALLBACK_OLVANA_PACK_CORE.vehicles.length",
        )
        if next_ts != ts_text:
            olvana_ts_path.write_text(next_ts, encoding="utf-8")

    return dgf_merged, updated_olvana_pack


def merge_orbat_full_staging_into_catalogs(
    base_orbat_raw: list[dict[str, Any]],
    dgf_vehicles: list[dict[str, Any]],
    olvana_pack: dict[str, Any],
    olvana_pack_path: Path,
    olvana_ts_path: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Idempotently merge complete multi-echelon Companies/Batteries/Troops/HHCs & Specialty Sections ORBAT staging."""
    staging_path = COMPILER_ROOT / "data" / "orbat_full_companies_and_sections_staging.json"
    assert staging_path.is_file(), f"Missing ORBAT staging file: {staging_path}"
    stg = json.loads(staging_path.read_text(encoding="utf-8"))

    blue_units: list[dict[str, Any]] = stg.get("blueOrbatUnits") or []
    olvana_units: list[dict[str, Any]] = stg.get("olvanaOrbatUnits") or []
    donovia_units: list[dict[str, Any]] = stg.get("donoviaOrbatUnits") or []

    expected_keys = [
        "id",
        "parent_id",
        "name",
        "short",
        "faction",
        "echelon",
        "force_id",
        "branch",
        "role",
        "wff",
        "cmd_rel",
        "auth_pct",
        "bda_pct",
        "notes",
        "equipment",
    ]
    higher_echelons = {
        "GA",
        "OSC",
        "DTG",
        "DIV",
        "CA-BDE",
        "BDE",
        "BLUE_MBCT_BDE",
        "CAB",
        "BTG",
        "BN",
        "MIBN_AGMR",
        "DTG_RECON",
        "BLUE_MBCT_BN",
        "SQDN",
    }
    forbidden_rx = re.compile(r"\b(\x43hina|\x43hinese|\x50\x4c\x41|\x52ussia|\x52ussian)\b", flags=re.I)

    def validate_and_normalize_tree(
        raw_tree: list[dict[str, Any]],
        valid_veh_ids: set[str],
        baseline_ids: set[str],
        label: str,
    ) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        by_id: dict[str, dict[str, Any]] = {}
        kids_count: dict[str, int] = {}

        for u in raw_tree:
            rec = {k: u.get(k) for k in expected_keys}
            assert list(u.keys()) == expected_keys, f"{label}: schema key mismatch on {u.get('id')}: {list(u.keys())}"
            uid = str(rec["id"] or "")
            assert uid and uid not in seen_ids, f"{label}: missing or duplicate unit ID {uid!r}"
            seen_ids.add(uid)
            by_id[uid] = rec
            pid = rec["parent_id"]
            if pid is not None:
                kids_count[str(pid)] = kids_count.get(str(pid), 0) + 1

            raw_json = json.dumps(rec, ensure_ascii=False)
            bad_m = forbidden_rx.search(raw_json)
            assert not bad_m, f"{label}: forbidden real-country word {bad_m.group(0)!r} in {uid}"

            for eq_item in rec["equipment"] or []:
                vid = str(eq_item.get("vehicle_id") or "")
                assert vid in valid_veh_ids, f"{label}: broken vehicle_id {vid!r} on {uid}"

            normalized.append(rec)

        missing_base = baseline_ids - seen_ids
        assert not missing_base, f"{label}: missing baseline unit IDs: {sorted(missing_base)}"

        for uid, rec in by_id.items():
            pid = rec["parent_id"]
            if pid is not None:
                assert pid in by_id, f"{label}: orphan parent_id {pid!r} on {uid}"
            cur = pid
            steps = 0
            while cur is not None:
                assert cur != uid, f"{label}: parent cycle detected at {uid}"
                cur = by_id[cur]["parent_id"]
                steps += 1
                assert steps < 24, f"{label}: parent depth overflow at {uid}"
            if rec["echelon"] in higher_echelons:
                assert kids_count.get(uid, 0) > 0, f"{label}: higher formation {uid} ({rec['echelon']}) has 0 children"

        return normalized

    dgf_veh_ids = {str(v["id"]) for v in dgf_vehicles}
    olv_veh_ids = {str(v["id"]) for v in (olvana_pack.get("vehicles") or [])}
    base_dgf_ids = {str(u["id"]) for u in base_orbat_raw}
    base_olv_opfor_ids = {
        str(u["id"])
        for u in (olvana_pack.get("orbatUnits") or [])
        if str(u.get("faction") or "").upper() != "BLUE"
    }

    dgf_orbat_merged = validate_and_normalize_tree(
        donovia_units + blue_units,
        dgf_veh_ids,
        base_dgf_ids,
        "Donovia+Blue ORBAT",
    )
    olv_orbat_merged = validate_and_normalize_tree(
        olvana_units + blue_units,
        olv_veh_ids,
        base_olv_opfor_ids,
        "Olvana+Blue ORBAT",
    )

    updated_olvana_pack = dict(olvana_pack)
    updated_olvana_pack["orbatUnits"] = olv_orbat_merged

    next_olv_json = json.dumps(updated_olvana_pack, indent=2, ensure_ascii=False) + "\n"
    if olvana_pack_path.read_text(encoding="utf-8") != next_olv_json:
        olvana_pack_path.write_text(next_olv_json, encoding="utf-8")

    if olvana_ts_path.is_file():
        ts_text = olvana_ts_path.read_text(encoding="utf-8")
        start_marker = "const FALLBACK_OLVANA_PACK_CORE = ("
        end_marker = ") as unknown as OlvanaOpaaPack;"
        s_idx = ts_text.find(start_marker)
        e_idx = ts_text.find(end_marker)
        assert s_idx > 0 and e_idx > s_idx, "Could not locate FALLBACK_OLVANA_PACK_CORE markers in olvanaOpaaThreatPack.ts"
        core_json_literal = json.dumps(updated_olvana_pack, indent=2, ensure_ascii=False)
        next_ts = (
            ts_text[: s_idx + len(start_marker)]
            + core_json_literal
            + ts_text[e_idx:]
        )
        if next_ts != ts_text:
            olvana_ts_path.write_text(next_ts, encoding="utf-8")

    return dgf_orbat_merged, updated_olvana_pack


def main() -> None:
    verify_db_untouched()
    print("[1/4] Loading Stage 1-2 IPB Compiler packs, ODIN DATE Olvana pack & 36-Vehicle WEG GSR/Support staging ...")
    et = json.loads((REPORTS_DIR / "northern_march_event_template.json").read_text(encoding="utf-8"))
    tp = json.loads((REPORTS_DIR / "northern_march_terrain_pack.json").read_text(encoding="utf-8"))
    sp = json.loads((REPORTS_DIR / "northern_march_study_pack.json").read_text(encoding="utf-8"))
    olvana_pack_path = COMPILER_ROOT / "data" / "odin_date_olvana_opaa_pack.json"
    olvana_pack_raw = json.loads(olvana_pack_path.read_text(encoding="utf-8"))
    olvana_ts_path = EXPO_ROOT / "src" / "data" / "olvanaOpaaThreatPack.ts"

    sample_fn = build_base_terrain_sampler(tp)
    passes = enrich_passes_with_local_xsec(et.get("pass_catalog") or [], sample_fn)
    doors = enrich_routes_with_elev_profile(et.get("northern_entry_doors") or [], sample_fn, is_door=True)
    msrs = enrich_routes_with_elev_profile(sp.get("msr_routes") or [], sample_fn, is_door=False)
    red_paas, red_enais = enrich_red_paas_and_enais(et.get("red_paas") or [], et.get("red_enemy_nais") or [])
    dgf_vehicles, olvana_pack = merge_weg_staging_into_catalogs(
        sp.get("vehicles") or [],
        olvana_pack_raw,
        olvana_pack_path,
        olvana_ts_path,
    )
    orbat_units, olvana_pack = merge_orbat_full_staging_into_catalogs(
        sp.get("orbat_units") or [],
        dgf_vehicles,
        olvana_pack,
        olvana_pack_path,
        olvana_ts_path,
    )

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
            "orbatCount": len(orbat_units),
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
        "orbatUnits": orbat_units,
        "doctemps": sp.get("doctemps") or [],
        "callLessons": sp.get("call_lessons") or [],
        "isvDeltas": sp.get("isv_deltas") or [],
        "olvanaPack": olvana_pack,
    }

    data_dir = EXPO_ROOT / "src" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cat_path = data_dir / "s2OfflineCatalog.json"
    cat_path.write_text(json.dumps(catalog, separators=(",", ":")), encoding="utf-8")
    dem_ts_path = data_dir / "s2CofmDemGrid.ts"
    write_cofm_dem_grid_ts(tp, dem_ts_path)
    print(
        f"[2/4] Wrote {cat_path.relative_to(EXPO_ROOT)} & {dem_ts_path.relative_to(EXPO_ROOT)} "
        f"({cat_path.stat().st_size / 1024:.1f} KB | passes={len(passes)} | nais={len(catalog['quadrantNais'])} | dgfVehicles={len(catalog['vehicles'])} | opaaVehicles={len(olvana_pack.get('vehicles') or [])})"
    )

    print("[3/4] Generating chromeless 120Hz LiDAR Map & 3D Pass Sand-Table engine asset ...")
    mob_src = patch_mobile_html_for_opaa_engine(
        (REPORTS_DIR / "OPFOR_Northern_Approach_March_Mobile.html").read_text(encoding="utf-8")
    )
    idx_body = mob_src.rfind("</body>")
    assert idx_body > 0, "Missing </body> in OPFOR_Northern_Approach_March_Mobile.html"
    bridge_payload_json = json.dumps(
        build_olvana_bridge_payload(olvana_pack),
        separators=(",", ":"),
    )
    injected_bridge = NATIVE_EXPO_BRIDGE_INJECTION.replace("__OLVANA_BRIDGE_PAYLOAD_JSON__", bridge_payload_json)
    headless_html = mob_src[:idx_body] + injected_bridge + "\n" + mob_src[idx_body:]
    eng_dir = EXPO_ROOT / "assets" / "engine"
    eng_dir.mkdir(parents=True, exist_ok=True)
    eng_path = eng_dir / "headless_map_engine.html"
    existing_eng_bytes = eng_path.read_bytes() if eng_path.is_file() else b""
    if (
        b"__cofmUnifiedOverlayV2" in existing_eng_bytes
        and b"__cofmHitBoxes" in existing_eng_bytes
        and b"__s2Kinetic120HzV3" in existing_eng_bytes
        and (
            "__cofmUnifiedOverlayV2" not in headless_html
            or "__cofmHitBoxes" not in headless_html
            or "__s2Kinetic120HzV3" not in headless_html
        )
    ):
        print(
            f"      Preserved existing {eng_path.relative_to(EXPO_ROOT)} with __cofmUnifiedOverlayV2, __cofmHitBoxes & __s2Kinetic120HzV3 "
            f"({len(existing_eng_bytes) / 1048576:.2f} MiB)"
        )
    else:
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
