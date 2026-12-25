#!/usr/bin/env python3
"""Build Zero-CDN Interactive OPFOR Enemy Route 'Root System' v2 Explorer HTML.

Consumes:
  - out/wargame_reports/composite_enemy_route_root_system_v2.json
  - out/wargame_reports/_enemy_root_baseplate_v2.png
  - out/wargame_reports/_lidar_surface_overlay_v2.png

Produces:
  - out/wargame_reports/composite_enemy_route_root_explorer_v2.html

Strict guarantees:
  - 100% self-contained single HTML file (zero external CDN URLs, inline base64 baseplate + LiDAR overlay)
  - Zero preserveAspectRatio="none" (uses preserveAspectRatio="xMidYMid meet" everywhere)
  - 100% Option 1 S2-lane purity (zero named friendly maneuver BNs, zero raw compiler IDs in visible UI)
  - Never modifies db/ntc_ipb_foundation.sqlite, v1 files, or any locked catalog PDF
"""

from __future__ import annotations

import base64
import html
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT_DIR / "out" / "wargame_reports"
DEFAULT_JSON_PATH = REPORTS_DIR / "composite_enemy_route_root_system_v2.json"
DEFAULT_OUT_HTML = REPORTS_DIR / "composite_enemy_route_root_explorer_v2.html"

# Map SVG coordinate space matching exact 38x36 km CAMPAIGN_CORE aspect ratio (19:18)
SVG_W = 1140
SVG_H = 1080

DEFAULT_CP_WEIGHTS = {
    "TRACKED_FAST": 4.0,
    "WHEELED_APC": 3.0,
    "CATK_COVERED": 2.5,
    "LATERAL_HINGE": 2.0,
    "RECON_WADI": 0.5,
}

DEFAULT_LAUNCH_MIN = {
    "RECON_WADI": -60.0,
    "TRACKED_FAST": 0.0,
    "WHEELED_APC": 0.0,
    "CATK_COVERED": 35.0,
    "LATERAL_HINGE": 45.0,
}


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _clean_typo(s: str) -> str:
    out = (
        str(s)
        .replace("<->", "↔")
        .replace("->", " → ")
        .replace("<=", "≤")
        .replace(">=", "≥")
    )
    out = re.sub(r"\bdeg\b", "°", out)
    out = re.sub(r"(\d)\s+°", r"\1°", out)
    return out


def _load_png_data_uri(
    json_path: Path,
    candidates_rel: list[str],
    fallback_name: str,
    required: bool = True,
) -> str:
    checked: list[Path] = []
    for rel in candidates_rel:
        if not rel:
            continue
        p = Path(rel)
        checked.extend([p, json_path.parent / rel, REPORTS_DIR / Path(rel).name])
    checked.extend([json_path.parent / fallback_name, REPORTS_DIR / fallback_name])
    found = next((c for c in checked if c.is_file()), None)
    if found is None:
        if required:
            raise FileNotFoundError(
                f"Required raster PNG '{fallback_name}' not found. Checked: {[str(c) for c in checked[:6]]}"
            )
        return ""
    raw_b64 = base64.b64encode(found.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{raw_b64}"


def _prepare_embedded_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Normalize and compact v2 JSON payload safely for inline offline browser execution."""
    meta = dict(data.get("meta") or {})
    bounds = meta.get("bounds") or [522000.0, 3890000.0, 560000.0, 3926000.0]
    meta["bounds"] = [float(b) for b in bounds]

    phased = dict(data.get("phased_clock") or {})
    min_t = float(phased.get("min_min", phased.get("min_t_min", meta.get("min_t_min", -60.0))))
    max_t = float(phased.get("max_min", phased.get("max_t_min", meta.get("max_t_min", 120.0))))

    def _round_xy(pt: list[Any]) -> list[int]:
        return [int(round(float(pt[0]))), int(round(float(pt[1])))]

    def _round_xyt(pt: list[Any]) -> list[Any]:
        return [int(round(float(pt[0]))), int(round(float(pt[1]))), round(float(pt[2]), 1)]

    # Normalize families
    families_out = []
    fam_weights: dict[str, float] = dict(DEFAULT_CP_WEIGHTS)
    for f in data.get("families") or []:
        fc = dict(f)
        fid = str(fc.get("id", "TRACKED_FAST"))
        w = float(fc.get("combat_power_weight", fc.get("cp_weight", DEFAULT_CP_WEIGHTS.get(fid, 1.0))))
        fam_weights[fid] = w
        fc["combat_power_weight"] = round(w, 2)
        fc["launch_min"] = round(float(fc.get("launch_min", DEFAULT_LAUNCH_MIN.get(fid, 0.0))), 1)
        families_out.append(fc)

    # Normalize routes
    routes_out = []
    obs_min_t = min_t
    obs_max_t = max_t
    for r in data.get("routes") or []:
        pts = [_round_xyt(p) for p in (r.get("pts_xyt") or []) if len(p) >= 3]
        if pts:
            obs_min_t = min(obs_min_t, float(pts[0][2]))
            obs_max_t = max(obs_max_t, float(pts[-1][2]))
        rc = dict(r)
        fid = str(rc.get("family", "TRACKED_FAST"))
        launch = float(rc.get("launch_min", pts[0][2] if pts else DEFAULT_LAUNCH_MIN.get(fid, 0.0)))
        lead_arr = float(rc.get("lead_arrival_min", pts[-1][2] if pts else (launch + float(rc.get("transit_min", 0.0)))))
        elapsed = float(rc.get("elapsed_min", rc.get("transit_min", max(0.0, lead_arr - launch))))
        dwell = float(rc.get("bn_defile_dwell_min", rc.get("defile_dwell_min", 0.0)))
        bn_clear = float(rc.get("bn_clear_min", lead_arr + dwell))
        rc["pts_xyt"] = pts
        if r.get("pts_xyt_night"):
            pts_n = [_round_xyt(p) for p in (r.get("pts_xyt_night") or []) if len(p) >= 3]
            if pts_n:
                rc["pts_xyt_night"] = pts_n
        rc["launch_min"] = round(launch, 1)
        rc["lead_arrival_min"] = round(lead_arr, 1)
        rc["elapsed_min"] = round(elapsed, 1)
        rc["transit_min"] = round(elapsed, 1)
        rc["bn_defile_dwell_min"] = round(dwell, 1)
        rc["bn_clear_min"] = round(bn_clear, 1)
        rc["length_km"] = round(float(rc.get("length_km", 0.0)), 1)
        rc["max_slope_deg"] = round(float(rc.get("max_slope_deg", 0.0)), 1)
        rc["true_msr_pct"] = round(float(rc.get("true_msr_pct", rc.get("road_pct", 0.0))), 1)
        rc["road_pct"] = rc["true_msr_pct"]
        rc["braided_scar_pct"] = round(float(rc.get("braided_scar_pct", 0.0)), 1)
        rc["wadi_cut_km"] = round(float(rc.get("wadi_cut_km", 0.0)), 2)
        rc["cover_score"] = round(float(rc.get("cover_score", 0.0)), 2)
        rc["vrm_exposure_km"] = round(float(rc.get("vrm_exposure_km", 0.0)), 2)
        rc["day_playa_km"] = round(float(rc.get("day_playa_km", 0.0)), 2)
        rc["day_playa_risk"] = str(rc.get("day_playa_risk") or ("HIGH" if rc["day_playa_km"] >= 2.0 else ("MOD" if rc["day_playa_km"] >= 0.7 else "LOW"))).upper()
        rc["night_shortcut_km"] = round(float(rc.get("night_shortcut_km", 0.0)), 2)
        rc["night_time_saved_min"] = round(float(rc.get("night_time_saved_min", 0.0)), 1)
        rc["combat_power_weight"] = round(float(rc.get("combat_power_weight", fam_weights.get(fid, 1.0))), 2)
        rc["chokepoints_hit"] = [str(c) for c in (rc.get("chokepoints_hit") or [])]
        routes_out.append(rc)

    min_t = min(-60.0, float(int(obs_min_t // 5) * 5))
    max_t = max(120.0, float(int((obs_max_t + 4.9) // 5) * 5))
    meta["min_t_min"] = min_t
    meta["max_t_min"] = max_t
    phased["min_min"] = min_t
    phased["max_min"] = max_t

    # Normalize chokepoints
    total_cp = sum(float(r["combat_power_weight"]) for r in routes_out) or 1.0
    chokepoints_out = []
    for cp in data.get("chokepoints") or []:
        cpc = dict(cp)
        cid = str(cpc.get("id", ""))
        if "xy" not in cpc and "x" in cpc and "y" in cpc:
            cpc["xy"] = [float(cpc["x"]), float(cpc["y"])]
        hit_routes = [r for r in routes_out if cid in (r.get("chokepoints_hit") or [])]
        cp_sum = sum(float(r["combat_power_weight"]) for r in hit_routes)
        cpc["combat_power_pct"] = round(
            float(cpc.get("combat_power_pct", (100.0 * cp_sum / total_cp) if hit_routes else 0.0)),
            1,
        )
        cpc["route_count"] = int(cpc.get("route_count", len(hit_routes)))
        cpc["route_pct"] = round(
            float(cpc.get("route_pct", (100.0 * len(hit_routes) / max(1, len(routes_out))))),
            1,
        )
        cpc["bn_defile_dwell_min"] = round(
            float(cpc.get("bn_defile_dwell_min", cpc.get("defile_dwell_min", 0.0))),
            1,
        )
        cpc["min_width_m"] = int(round(float(cpc.get("min_width_m", cpc.get("width_m", 0)))))
        cpc["is_narrow_defile"] = bool(cpc.get("is_narrow_defile", cpc["bn_defile_dwell_min"] > 0))
        cpc["earthwork_scars_nearby"] = int(cpc.get("earthwork_scars_nearby", 0))
        chokepoints_out.append(cpc)

    # Normalize persistent earthwork scars
    scars_out = []
    for idx, sc in enumerate(data.get("earthwork_scars") or [], start=1):
        scc = dict(sc)
        if "xy" in scc and isinstance(scc["xy"], (list, tuple)) and len(scc["xy"]) >= 2:
            sx, sy = float(scc["xy"][0]), float(scc["xy"][1])
        else:
            sx, sy = float(scc.get("x", 0.0)), float(scc.get("y", 0.0))
        scc["id"] = str(scc.get("id") or f"EW{idx:02d}")
        scc["label"] = str(scc.get("label") or scc.get("likely_type") or "Persistent Berm / Scrape Scar")
        scc["xy"] = [int(round(sx)), int(round(sy))]
        scc["area_m2"] = round(float(scc.get("area_m2", 0.0)), 0)
        scc["peak_berm_m"] = round(float(scc.get("peak_berm_m", 0.0)), 2)
        scc["pit_depth_m"] = round(float(scc.get("pit_depth_m", 0.0)), 2)
        scc["base_slope_deg"] = round(float(scc.get("base_slope_deg", 0.0)), 1)
        scc["confidence"] = round(float(scc.get("confidence", 0.75)), 2)
        scc["likely_type"] = str(scc.get("likely_type") or "Persistent Berm / Scrape Scar")
        scc["sector"] = str(scc.get("sector") or "NTC Box")
        scc["mgrs"] = str(scc.get("mgrs") or "")
        scc["nearest_cp_id"] = str(scc.get("nearest_cp_id") or "")
        scc["post_backfill_note"] = str(scc.get("post_backfill_note") or "")
        scars_out.append(scc)

    # Normalize defile accordion zones
    defiles_out = []
    for dz in data.get("defile_accordion_zones") or []:
        dzc = dict(dz)
        if "xy" not in dzc and "x" in dzc and "y" in dzc:
            dzc["xy"] = [float(dzc["x"]), float(dzc["y"])]
        if "xy" in dzc and len(dzc["xy"]) >= 2:
            dzc["xy"] = _round_xy(dzc["xy"])
            dzc["bn_defile_dwell_min"] = round(
                float(dzc.get("bn_defile_dwell_min", dzc.get("dwell_min", 20.0))),
                1,
            )
            dzc["width_m"] = int(round(float(dzc.get("width_m", 200))))
            defiles_out.append(dzc)
    if not defiles_out:
        for cp in chokepoints_out:
            if float(cp.get("bn_defile_dwell_min", 0.0)) > 0:
                defiles_out.append({
                    "id": cp["id"],
                    "name": cp.get("short") or cp.get("name") or cp["id"],
                    "xy": _round_xy(cp["xy"]),
                    "width_m": int(round(float(cp.get("width_m", 200)))),
                    "bn_defile_dwell_min": float(cp["bn_defile_dwell_min"]),
                })

    # Normalize flow_edges
    flow_out = []
    for fe in data.get("flow_edges") or []:
        if isinstance(fe, dict):
            fpts = [_round_xy(p) for p in (fe.get("pts") or []) if len(p) >= 2]
            if len(fpts) >= 2:
                fid = str(fe.get("family", "TRACKED_FAST"))
                fl = int(fe.get("flow", 1))
                cpw = float(fe.get("combat_power", fe.get("cp_weight", fl * fam_weights.get(fid, 1.0))))
                flow_out.append({
                    "pts": fpts,
                    "flow": fl,
                    "cp": round(cpw, 1),
                    "family": fid,
                    "min_t": round(float(fe.get("min_t", 0.0)), 1),
                })

    # Normalize isochrone contours only (skip large 95x90 raw numeric grids for lean HTML)
    iso_in = data.get("isochrones") or {}
    contours_out: dict[str, list[list[list[int]]]] = {}
    for k, segs in (iso_in.get("contours") or {}).items():
        clean_segs = []
        for seg in segs or []:
            cseg = [_round_xy(p) for p in seg if len(p) >= 2]
            if len(cseg) >= 2:
                clean_segs.append(cseg)
        if clean_segs:
            contours_out[str(k)] = clean_segs

    return {
        "meta": meta,
        "phased_clock": phased,
        "families": families_out,
        "origin_hubs": data.get("origin_hubs") or [],
        "landmarks": data.get("landmarks") or [],
        "chokepoints": chokepoints_out,
        "defile_accordion_zones": defiles_out,
        "earthwork_scars": scars_out,
        "lidar_surface_stats": data.get("lidar_surface_stats") or {},
        "v1_vs_v2_deltas": data.get("v1_vs_v2_deltas") or {},
        "wheeled_cutoff_insights": data.get("wheeled_cutoff_insights") or [],
        "flow_edges": flow_out,
        "isochrones": {
            "levels_min": iso_in.get("levels_min") or [15, 30, 45, 60, 75, 90],
            "contours": contours_out,
        },
        "routes": routes_out,
    }


def _safe_inline_json(obj: Any) -> str:
    """Serialize JSON safely for embedding inside an HTML <script> tag."""
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")


def build_explorer_v2_html(
    json_path: Path = DEFAULT_JSON_PATH,
    out_html_path: Path = DEFAULT_OUT_HTML,
) -> dict[str, Any]:
    """Generate the self-contained zero-CDN OPFOR Root System v2 Explorer HTML."""
    raw_data = json.loads(json_path.read_text(encoding="utf-8"))
    meta_raw = raw_data.get("meta") or {}
    baseplate_uri = _load_png_data_uri(
        json_path,
        [str(meta_raw.get("baseplate_path") or "")],
        "_enemy_root_baseplate_v2.png",
        required=True,
    )
    lidar_overlay_uri = _load_png_data_uri(
        json_path,
        [str(meta_raw.get("lidar_overlay_path") or meta_raw.get("surface_overlay_path") or "")],
        "_lidar_surface_overlay_v2.png",
        required=False,
    )

    payload = _prepare_embedded_payload(raw_data)
    meta = payload["meta"]
    min_t_int = int(round(float(meta["min_t_min"])))
    max_t_int = int(round(float(meta["max_t_min"])))

    title_str = _clean_typo(
        str(meta.get("title") or 'Fort Irwin OPFOR Enemy Route "Root System" v2 — LiDAR + CALL Calibrated')
    )
    subtitle_str = _clean_typo(
        str(
            meta.get("subtitle")
            or "2m/4m Bare-Earth LiDAR Micro-Terrain · VRM & Wadi Cut-Banks · Persistent Earthwork Scars · Phased CALL Echelon Clocks (H-60m to H+120m)"
        )
    )
    payload_js = _safe_inline_json(payload)

    css_block = """
    :root {
      --bg-0: #060b14;
      --bg-1: #0b1220;
      --bg-2: #111827;
      --bg-3: #1e293b;
      --border: #243247;
      --border-hi: #3b5170;
      --text-0: #f8fafc;
      --text-1: #cbd5e1;
      --text-2: #94a3b8;
      --accent: #38bdf8;
      --crimson: #ef4444;
      --amber: #f59e0b;
      --magenta: #ec4899;
      --violet: #a855f7;
      --teal: #14b8a6;
      --emerald: #22c55e;
      --mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
      --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    }
    * { box-sizing: border-box; }
    html, body {
      margin: 0;
      padding: 0;
      width: 100%;
      height: 100%;
      background: var(--bg-0);
      color: var(--text-0);
      font-family: var(--sans);
      font-size: 12.2px;
      line-height: 1.34;
      overflow: hidden;
    }
    .app-shell {
      display: flex;
      flex-direction: column;
      width: 100vw;
      height: 100vh;
    }
    /* Top Header */
    .topbar {
      height: 54px;
      flex-shrink: 0;
      background: linear-gradient(180deg, #111c30 0%, #0b1220 100%);
      border-bottom: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 14px;
      gap: 10px;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 10px;
      min-width: 0;
    }
    .brand-icon {
      width: 32px;
      height: 32px;
      border-radius: 7px;
      background: radial-gradient(circle at 30% 30%, #991b1b, #450a0a);
      border: 1px solid rgba(248, 113, 113, 0.55);
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      box-shadow: 0 0 12px rgba(239, 68, 68, 0.28);
    }
    .brand-title {
      font-size: 14.5px;
      font-weight: 800;
      letter-spacing: 0.02em;
      color: var(--text-0);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .brand-sub {
      font-size: 10.6px;
      color: var(--text-2);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .hud-pills {
      display: flex;
      align-items: center;
      gap: 7px;
      flex-shrink: 0;
    }
    .hud-pill {
      background: rgba(15, 23, 42, 0.9);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 4px 8px;
      display: flex;
      flex-direction: column;
      align-items: center;
      min-width: 78px;
    }
    .hud-pill-lbl {
      font-size: 8.8px;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--text-2);
      font-weight: 700;
      white-space: nowrap;
    }
    .hud-pill-val {
      font-family: var(--mono);
      font-size: 12.6px;
      font-weight: 800;
      color: var(--text-0);
    }
    .hud-pill.severed-hi {
      border-color: rgba(239, 68, 68, 0.72);
      background: rgba(127, 29, 29, 0.38);
    }
    .hud-pill.severed-hi .hud-pill-val { color: #fca5a5; }
    .hud-pill.clock .hud-pill-val { color: var(--accent); }
    .light-toggle {
      display: flex;
      background: var(--bg-1);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 2px;
      gap: 2px;
    }
    .light-btn {
      background: transparent;
      border: 1px solid transparent;
      color: var(--text-2);
      border-radius: 4px;
      padding: 4px 8px;
      font-size: 10.4px;
      font-weight: 800;
      cursor: pointer;
      white-space: nowrap;
    }
    .light-btn.active.day {
      background: rgba(245, 158, 11, 0.22);
      border-color: var(--amber);
      color: #fde68a;
    }
    .light-btn.active.night {
      background: rgba(56, 189, 248, 0.22);
      border-color: var(--accent);
      color: #bae6fd;
    }
    .class-badge {
      background: rgba(16, 185, 129, 0.14);
      border: 1px solid rgba(16, 185, 129, 0.45);
      color: #6ee7b7;
      font-family: var(--mono);
      font-size: 10px;
      font-weight: 800;
      letter-spacing: 0.06em;
      padding: 4px 8px;
      border-radius: 5px;
      white-space: nowrap;
    }

    /* Main 3-Column Workspace */
    .workspace {
      flex: 1;
      min-height: 0;
      display: grid;
      grid-template-columns: 300px 1fr 336px;
      overflow: hidden;
    }
    .panel {
      background: var(--bg-1);
      border-right: 1px solid var(--border);
      display: flex;
      flex-direction: column;
      min-height: 0;
      overflow-y: auto;
      padding: 9px;
      gap: 8px;
    }
    .panel-right {
      border-right: none;
      border-left: 1px solid var(--border);
    }
    .panel::-webkit-scrollbar { width: 6px; }
    .panel::-webkit-scrollbar-thumb { background: #29384e; border-radius: 4px; }

    .sec-card {
      background: rgba(17, 24, 39, 0.85);
      border: 1px solid var(--border);
      border-radius: 7px;
      padding: 7px 8px;
    }
    .sec-hdr {
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 10.2px;
      font-weight: 800;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      color: var(--accent);
      margin-bottom: 6px;
    }
    .sec-hdr .hint {
      font-size: 9.4px;
      color: var(--text-2);
      font-weight: 600;
      text-transform: none;
      letter-spacing: 0;
    }

    /* Mode Selector (2x2 Grid for 4 v2 modes) */
    .mode-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 4px;
    }
    .mode-btn {
      background: var(--bg-1);
      border: 1px solid var(--border);
      color: var(--text-1);
      border-radius: 5px;
      padding: 5px 5px;
      font-size: 10.6px;
      font-weight: 700;
      cursor: pointer;
      text-align: center;
      white-space: nowrap;
    }
    .mode-btn:hover { border-color: var(--border-hi); color: var(--text-0); }
    .mode-btn.active {
      background: rgba(56, 189, 248, 0.18);
      border-color: var(--accent);
      color: #ffffff;
      box-shadow: inset 0 0 0 1px rgba(56, 189, 248, 0.35);
    }
    .mode-btn[data-mode="lidar"].active {
      background: rgba(20, 184, 166, 0.22);
      border-color: var(--teal);
      color: #ccfbf1;
    }

    /* Family Toggles */
    .fam-list { display: flex; flex-direction: column; gap: 3.5px; }
    .fam-btn {
      display: flex;
      align-items: center;
      justify-content: space-between;
      background: var(--bg-1);
      border: 1px solid var(--border);
      border-radius: 5px;
      padding: 4.5px 7px;
      cursor: pointer;
      color: var(--text-0);
      transition: all 0.12s ease;
    }
    .fam-btn:hover { border-color: var(--border-hi); }
    .fam-btn.off { opacity: 0.38; filter: grayscale(0.5); }
    .fam-left { display: flex; align-items: center; gap: 6px; min-width: 0; }
    .fam-swatch {
      width: 9px;
      height: 9px;
      border-radius: 2.5px;
      flex-shrink: 0;
      box-shadow: 0 0 6px currentColor;
    }
    .fam-name {
      font-size: 11px;
      font-weight: 700;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .fam-meta {
      font-family: var(--mono);
      font-size: 9.5px;
      color: var(--text-2);
      flex-shrink: 0;
    }

    /* Origin Hub Pills */
    .hub-grid { display: flex; flex-wrap: wrap; gap: 4px; }
    .hub-chip {
      background: var(--bg-1);
      border: 1px solid var(--border);
      color: var(--text-1);
      border-radius: 4px;
      padding: 3.5px 6px;
      font-size: 10px;
      font-weight: 700;
      cursor: pointer;
    }
    .hub-chip:hover { border-color: var(--border-hi); color: var(--text-0); }
    .hub-chip.active {
      background: rgba(245, 158, 11, 0.2);
      border-color: var(--amber);
      color: #fde68a;
    }

    /* Layer Toggles */
    .layer-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 4px 6px;
    }
    .layer-toggle {
      display: flex;
      align-items: center;
      gap: 5px;
      font-size: 10.5px;
      color: var(--text-1);
      cursor: pointer;
      user-select: none;
    }
    .layer-toggle input { accent-color: var(--accent); cursor: pointer; margin: 0; }

    /* Chokepoint Denial List */
    .cp-list {
      display: flex;
      flex-direction: column;
      gap: 3.5px;
      max-height: 255px;
      overflow-y: auto;
      padding-right: 2px;
    }
    .cp-list::-webkit-scrollbar, .route-list::-webkit-scrollbar { width: 5px; }
    .cp-list::-webkit-scrollbar-thumb, .route-list::-webkit-scrollbar-thumb { background: #334155; border-radius: 3px; }
    .cp-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      background: var(--bg-1);
      border: 1px solid var(--border);
      border-radius: 5px;
      padding: 4.5px 6px;
      cursor: pointer;
      transition: all 0.12s ease;
    }
    .cp-row:hover { border-color: var(--border-hi); }
    .cp-row.denied {
      background: rgba(127, 29, 29, 0.36);
      border-color: rgba(239, 68, 68, 0.72);
    }
    .cp-row-left { display: flex; align-items: center; gap: 6px; min-width: 0; }
    .cp-badge {
      font-family: var(--mono);
      font-size: 8.8px;
      font-weight: 800;
      padding: 2px 4.5px;
      border-radius: 3px;
      flex-shrink: 0;
    }
    .cp-badge.open { background: rgba(34, 197, 94, 0.16); color: #86efac; border: 1px solid rgba(34, 197, 94, 0.4); }
    .cp-badge.denied { background: rgba(239, 68, 68, 0.28); color: #fecaca; border: 1px solid rgba(239, 68, 68, 0.65); }
    .cp-title {
      font-size: 10.8px;
      font-weight: 700;
      color: var(--text-0);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .cp-sub { font-family: var(--mono); font-size: 9px; color: var(--text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .cp-metrics {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      flex-shrink: 0;
    }
    .cp-pct {
      font-family: var(--mono);
      font-size: 10.4px;
      font-weight: 800;
      color: #fbbf24;
      line-height: 1.1;
    }
    .cp-rt-pct {
      font-family: var(--mono);
      font-size: 8.6px;
      color: var(--text-2);
    }
    .btn-mini {
      background: rgba(239, 68, 68, 0.16);
      border: 1px solid rgba(239, 68, 68, 0.45);
      color: #fca5a5;
      border-radius: 4px;
      padding: 2px 7px;
      font-size: 9.8px;
      font-weight: 700;
      cursor: pointer;
    }
    .btn-mini:hover { background: rgba(239, 68, 68, 0.28); color: #ffffff; }

    /* Center Map Stage */
    .map-stage {
      position: relative;
      display: flex;
      flex-direction: column;
      min-width: 0;
      min-height: 0;
      background: #050911;
    }
    .impact-bar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 5px 12px;
      background: rgba(11, 18, 32, 0.96);
      border-bottom: 1px solid var(--border);
      font-size: 11px;
      min-height: 31px;
      flex-shrink: 0;
    }
    .impact-metrics { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; min-width: 0; }
    .impact-chip { font-family: var(--mono); font-weight: 700; font-size: 10.8px; white-space: nowrap; }
    .impact-chip.good strong { color: #4ade80; }
    .impact-chip.warn strong { color: #f87171; }
    .impact-chip.scar strong { color: #2dd4bf; }
    .impact-bypass { color: var(--text-2); font-size: 10.6px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .impact-bypass strong { color: #fde68a; }

    .svg-wrap {
      flex: 1;
      min-height: 0;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 5px 8px;
      position: relative;
    }
    #rootMapSvg {
      width: 100%;
      height: 100%;
      max-width: 100%;
      max-height: 100%;
      display: block;
      border: 1px solid var(--border);
      border-radius: 6px;
      background: #070d18;
      box-shadow: 0 8px 28px rgba(0, 0, 0, 0.55);
    }

    /* Playback Bar */
    .playback-bar {
      height: 46px;
      flex-shrink: 0;
      background: var(--bg-1);
      border-top: 1px solid var(--border);
      display: flex;
      align-items: center;
      gap: 7px;
      padding: 0 11px;
    }
    .play-btn {
      background: linear-gradient(180deg, #0284c7, #0369a1);
      border: 1px solid #38bdf8;
      color: #ffffff;
      border-radius: 5px;
      padding: 5px 10px;
      font-size: 10.8px;
      font-weight: 800;
      cursor: pointer;
      min-width: 96px;
      white-space: nowrap;
    }
    .play-btn.playing { background: linear-gradient(180deg, #b91c1c, #991b1b); border-color: #f87171; }
    .speed-btn, .jump-btn {
      background: var(--bg-2);
      border: 1px solid var(--border);
      color: var(--text-1);
      border-radius: 4px;
      padding: 4px 6.5px;
      font-family: var(--mono);
      font-size: 10px;
      font-weight: 700;
      cursor: pointer;
      white-space: nowrap;
    }
    .speed-btn:hover, .jump-btn:hover { border-color: var(--border-hi); color: var(--text-0); }
    .speed-btn.active { border-color: var(--accent); color: var(--accent); }
    .slider-wrap { flex: 1; display: flex; align-items: center; gap: 7px; min-width: 110px; }
    #timeSlider {
      flex: 1;
      accent-color: var(--accent);
      cursor: pointer;
      height: 5px;
    }
    .time-readout {
      font-family: var(--mono);
      font-size: 11.4px;
      font-weight: 800;
      color: var(--accent);
      min-width: 68px;
      text-align: right;
      white-space: nowrap;
    }
    .phase-pill {
      font-family: var(--mono);
      font-size: 9.2px;
      font-weight: 800;
      padding: 2.5px 6px;
      border-radius: 4px;
      background: rgba(56, 189, 248, 0.14);
      border: 1px solid rgba(56, 189, 248, 0.35);
      color: #bae6fd;
      white-space: nowrap;
    }
    .preset-jumps { display: flex; gap: 3px; flex-shrink: 0; }

    /* Right Inspector */
    .insp-title {
      font-size: 12.6px;
      font-weight: 800;
      color: var(--text-0);
      margin-bottom: 4px;
    }
    .insp-badges { display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 6px; }
    .tag-pill {
      font-family: var(--mono);
      font-size: 9.4px;
      font-weight: 800;
      padding: 2px 5.5px;
      border-radius: 4px;
      border: 1px solid var(--border-hi);
      background: rgba(30, 41, 59, 0.75);
      color: var(--text-1);
    }
    .kpi-grid-4 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 4.5px;
      margin-bottom: 6px;
    }
    .kpi-box {
      background: var(--bg-1);
      border: 1px solid var(--border);
      border-radius: 5px;
      padding: 4.5px 6.5px;
    }
    .kpi-box-lbl { font-size: 9px; text-transform: uppercase; color: var(--text-2); font-weight: 700; }
    .kpi-box-val { font-family: var(--mono); font-size: 11.6px; font-weight: 800; color: var(--text-0); margin-top: 1px; }
    .insp-note {
      background: rgba(15, 23, 42, 0.85);
      border: 1px solid var(--border);
      border-left: 3px solid var(--accent);
      border-radius: 4px;
      padding: 5.5px 7.5px;
      font-size: 10.8px;
      color: var(--text-1);
      line-height: 1.36;
    }
    .insp-note.scar-note { border-left-color: var(--teal); }
    .insp-list {
      margin: 5px 0 0 0;
      padding-left: 14px;
      color: var(--text-1);
      font-size: 10.6px;
    }
    .insp-list li { margin-bottom: 3.5px; }
    .insp-list strong { color: var(--text-0); }

    /* Family Survival Bars */
    .surv-row {
      display: grid;
      grid-template-columns: 98px 1fr 78px;
      align-items: center;
      gap: 6px;
      margin-bottom: 4.5px;
      font-size: 10.5px;
    }
    .surv-bar-bg {
      height: 7px;
      background: #1e293b;
      border-radius: 4px;
      overflow: hidden;
    }
    .surv-bar-fill { height: 100%; border-radius: 4px; transition: width 0.2s ease; }

    /* Route Browser */
    .route-list {
      display: flex;
      flex-direction: column;
      gap: 4px;
      max-height: 270px;
      overflow-y: auto;
      padding-right: 2px;
    }
    .route-item {
      background: var(--bg-1);
      border: 1px solid var(--border);
      border-left: 3px solid var(--crimson);
      border-radius: 5px;
      padding: 4.5px 7px;
      cursor: pointer;
      transition: all 0.12s ease;
    }
    .route-item:hover { border-color: var(--border-hi); background: #132036; }
    .route-item.selected {
      background: rgba(56, 189, 248, 0.14);
      border-color: var(--accent);
    }
    .route-item.severed { opacity: 0.42; }
    .route-item-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 6px;
      font-size: 10.8px;
      font-weight: 700;
      color: var(--text-0);
    }
    .route-item-bot {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-family: var(--mono);
      font-size: 9.5px;
      color: var(--text-2);
      margin-top: 2px;
    }
    .route-item-bot > span:first-child { white-space: nowrap; flex-shrink: 0; }
    .route-item-bot > span:last-child { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; text-align: right; }

    /* SVG Interactive Styling */
    .route-hit { cursor: pointer; fill: none; stroke: transparent; stroke-width: 11; }
    .cp-node { cursor: pointer; }
    .cp-node:hover .cp-ring { stroke-width: 3.4; }
    .scar-node { cursor: pointer; }
    .scar-node:hover .scar-shape { stroke: #ffffff; stroke-width: 2.2; }
    .svg-label-halo {
      paint-order: stroke;
      stroke: #060b14;
      stroke-width: 3.6px;
      stroke-linejoin: round;
    }
    @keyframes pulseTip {
      0% { opacity: 0.95; }
      50% { opacity: 0.36; }
      100% { opacity: 0.95; }
    }
    @keyframes pulseDwell {
      0% { stroke-opacity: 0.85; }
      50% { stroke-opacity: 0.25; }
      100% { stroke-opacity: 0.85; }
    }
    .vanguard-halo { animation: pulseTip 1.4s ease-in-out infinite; }
    .dwell-halo { animation: pulseDwell 2.1s ease-in-out infinite; }
    """

    js_block = r"""
    (function () {
      "use strict";
      const DATA = window.ENEMY_ROOT_DATA;
      const SVG_W = 1140;
      const SVG_H = 1080;
      const SVG_NS = document.getElementById("rootMapSvg").namespaceURI;

      const bounds = (DATA.meta && DATA.meta.bounds) || [522000, 3890000, 560000, 3926000];
      const XMIN = Number(bounds[0]);
      const YMIN = Number(bounds[1]);
      const XMAX = Number(bounds[2]);
      const YMAX = Number(bounds[3]);
      const MIN_T = Math.min(-60, Math.floor(Number((DATA.meta && DATA.meta.min_t_min) ?? -60)));
      const MAX_T = Math.max(120, Math.ceil(Number((DATA.meta && DATA.meta.max_t_min) ?? 120)));

      const DEFAULT_FAM_COLORS = {
        TRACKED_FAST: "#dc2626",
        WHEELED_APC: "#f59e0b",
        CATK_COVERED: "#ec4899",
        RECON_WADI: "#a855f7",
        LATERAL_HINGE: "#14b8a6"
      };
      const DEFAULT_CP_WEIGHTS = {
        TRACKED_FAST: 4.0,
        WHEELED_APC: 3.0,
        CATK_COVERED: 2.5,
        LATERAL_HINGE: 2.0,
        RECON_WADI: 0.5
      };

      const familyById = {};
      (DATA.families || []).forEach((f) => {
        familyById[f.id] = Object.assign({
          color: DEFAULT_FAM_COLORS[f.id] || "#ef4444",
          combat_power_weight: DEFAULT_CP_WEIGHTS[f.id] || 1.0
        }, f);
      });
      Object.keys(DEFAULT_FAM_COLORS).forEach((fid) => {
        if (!familyById[fid]) {
          familyById[fid] = {
            id: fid,
            label: fid,
            short: fid,
            color: DEFAULT_FAM_COLORS[fid],
            slope_cap_deg: 25,
            combat_power_weight: DEFAULT_CP_WEIGHTS[fid] || 1.0,
            launch_min: 0
          };
        }
      });

      const hubById = {};
      (DATA.origin_hubs || []).forEach((h) => { hubById[h.id] = h; });

      const cpById = {};
      (DATA.chokepoints || []).forEach((c) => { cpById[c.id] = c; });

      const scarById = {};
      (DATA.earthwork_scars || []).forEach((s) => { scarById[s.id] = s; });

      const allRoutes = DATA.routes || [];
      const sortedChokepoints = (DATA.chokepoints || [])
        .slice()
        .sort((a, b) => (Number(b.combat_power_pct || 0) - Number(a.combat_power_pct || 0)) || (Number(b.route_pct || 0) - Number(a.route_pct || 0)));

      const state = {
        renderMode: "root",       // "root" | "routes" | "cutoff" | "lidar"
        lightingMode: "day",      // "day" | "night"
        activeFamilies: new Set((DATA.families || []).map((f) => f.id)),
        originFilter: "ALL",
        layers: {
          relief: true,
          lidarOverlay: false,
          trunks: true,
          isochrones: true,
          chokepoints: true,
          scars: true,
          landmarks: true
        },
        deniedCps: new Set(),
        selectedRouteId: null,
        selectedCpId: null,
        selectedScarId: null,
        hoveredRouteId: null,
        currentT: MAX_T,
        playing: false,
        speed: 1,
        rafId: null,
        lastTs: 0
      };

      function utmToSvg(x, y) {
        const sx = ((Number(x) - XMIN) / (XMAX - XMIN)) * SVG_W;
        const sy = (1.0 - (Number(y) - YMIN) / (YMAX - YMIN)) * SVG_H;
        return [sx, sy];
      }

      function el(tag, attrs, text) {
        const node = document.createElementNS(SVG_NS, tag);
        if (attrs) {
          Object.keys(attrs).forEach((k) => {
            if (attrs[k] !== undefined && attrs[k] !== null) {
              node.setAttribute(k, String(attrs[k]));
            }
          });
        }
        if (text !== undefined && text !== null) node.textContent = String(text);
        return node;
      }

      function escHtml(s) {
        return String(s == null ? "" : s)
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;");
      }

      function cleanDisplay(s) {
        return String(s == null ? "" : s)
          .replace(/<->/g, "↔")
          .replace(/->/g, " → ")
          .replace(/<=/g, "≤")
          .replace(/>=/g, "≥")
          .replace(/\bdeg\b/g, "°")
          .replace(/(\d)\s+°/g, "$1°");
      }

      function fmtHMin(tVal, suffix) {
        const v = Math.round(Number(tVal || 0));
        const sfx = suffix === undefined ? "m" : suffix;
        if (v < 0) return `H-${Math.abs(v)}${sfx}`;
        if (v === 0) return `H+00${sfx}`;
        return `H+${v}${sfx}`;
      }

      function clockPhaseLabel(tVal) {
        const v = Number(tVal);
        if (v < 0) return "Recon Pre-LD";
        if (v < 35) return "1st Echelon";
        if (v < 45) return "Tank CAR Spring";
        if (v < MAX_T - 0.5) return "2nd Echelon";
        return "Full Tree";
      }

      function routeWeight(r) {
        return Number(r.combat_power_weight || (familyById[r.family] && familyById[r.family].combat_power_weight) || 1.0);
      }

      function isFamilyVisibleInMode(famId) {
        if (state.renderMode === "cutoff") {
          return famId === "TRACKED_FAST" || famId === "WHEELED_APC";
        }
        return state.activeFamilies.has(famId);
      }

      function routeMatchesFilter(r) {
        if (!isFamilyVisibleInMode(r.family)) return false;
        if (state.originFilter !== "ALL" && r.origin_id !== state.originFilter) return false;
        return true;
      }

      function isRouteSevered(r) {
        if (state.deniedCps.size === 0) return false;
        const hits = r.chokepoints_hit || [];
        for (let i = 0; i < hits.length; i++) {
          if (state.deniedCps.has(hits[i])) return true;
        }
        return false;
      }

      function activeRoutePts(route) {
        if (state.lightingMode === "night" && Array.isArray(route.pts_xyt_night) && route.pts_xyt_night.length >= 2) {
          return route.pts_xyt_night;
        }
        return route.pts_xyt || [];
      }

      function effectivePointTime(ptT, route) {
        if (state.lightingMode === "night" && !Array.isArray(route.pts_xyt_night) && Number(route.night_time_saved_min || 0) > 0) {
          const launch = Number(route.launch_min || 0);
          const lead = Number(route.lead_arrival_min || launch + 1);
          const span = Math.max(1.0, lead - launch);
          const frac = Math.max(0.0, Math.min(1.0, (Number(ptT) - launch) / span));
          return Number(ptT) - frac * Number(route.night_time_saved_min || 0);
        }
        return Number(ptT);
      }

      function sliceRouteAtTime(route, tLimit) {
        const pts = activeRoutePts(route);
        if (pts.length === 0) return { svgPts: [], tip: null, started: false };
        const tStart = effectivePointTime(pts[0][2], route);
        if (tLimit < tStart) return { svgPts: [], tip: null, started: false };
        const svgPts = [];
        let tip = null;
        for (let i = 0; i < pts.length; i++) {
          const x = Number(pts[i][0]);
          const y = Number(pts[i][1]);
          const t = effectivePointTime(pts[i][2], route);
          if (t <= tLimit) {
            const p = utmToSvg(x, y);
            svgPts.push(p);
            tip = p;
          } else {
            if (i > 0) {
              const px = Number(pts[i - 1][0]);
              const py = Number(pts[i - 1][1]);
              const pt = effectivePointTime(pts[i - 1][2], route);
              const denom = Math.max(1e-4, t - pt);
              const frac = Math.max(0.0, Math.min(1.0, (tLimit - pt) / denom));
              const ix = px + (x - px) * frac;
              const iy = py + (y - py) * frac;
              const ip = utmToSvg(ix, iy);
              svgPts.push(ip);
              tip = ip;
            }
            break;
          }
        }
        return { svgPts, tip, started: true };
      }

      function ptsToAttr(svgPts) {
        let s = "";
        for (let i = 0; i < svgPts.length; i++) {
          if (i > 0) s += " ";
          s += svgPts[i][0].toFixed(1) + "," + svgPts[i][1].toFixed(1);
        }
        return s;
      }

      function computeDynamicCPTrunks(activeSurvivingRoutes) {
        const edgeMap = new Map();
        const tLim = state.currentT;
        for (let ri = 0; ri < activeSurvivingRoutes.length; ri++) {
          const r = activeSurvivingRoutes[ri];
          const pts = activeRoutePts(r);
          if (pts.length < 2) continue;
          const fam = r.family;
          const w = routeWeight(r);
          for (let i = 1; i < pts.length; i++) {
            const p0 = pts[i - 1];
            const p1 = pts[i];
            const t0 = effectivePointTime(p0[2], r);
            const t1 = effectivePointTime(p1[2], r);
            if (t0 > tLim) break;
            let x1 = Number(p1[0]);
            let y1 = Number(p1[1]);
            if (t1 > tLim) {
              const frac = Math.max(0, Math.min(1, (tLim - t0) / Math.max(1e-4, t1 - t0)));
              x1 = Number(p0[0]) + (x1 - Number(p0[0])) * frac;
              y1 = Number(p0[1]) + (y1 - Number(p0[1])) * frac;
            }
            const k0 = Math.round(Number(p0[0]) / 200) + "," + Math.round(Number(p0[1]) / 200);
            const k1 = Math.round(x1 / 200) + "," + Math.round(y1 / 200);
            if (k0 === k1) continue;
            const key = k0 < k1 ? (k0 + "|" + k1) : (k1 + "|" + k0);
            let rec = edgeMap.get(key);
            if (!rec) {
              rec = {
                a: utmToSvg(p0[0], p0[1]),
                b: utmToSvg(x1, y1),
                flow: 0,
                cp: 0,
                famCP: {}
              };
              edgeMap.set(key, rec);
            }
            rec.flow += 1;
            rec.cp += w;
            rec.famCP[fam] = (rec.famCP[fam] || 0) + w;
          }
        }
        const out = [];
        edgeMap.forEach((rec) => {
          let domFam = "TRACKED_FAST";
          let bestCP = -1;
          Object.keys(rec.famCP).forEach((fk) => {
            if (rec.famCP[fk] > bestCP) {
              bestCP = rec.famCP[fk];
              domFam = fk;
            }
          });
          out.push({ a: rec.a, b: rec.b, flow: rec.flow, cp: rec.cp, family: domFam });
        });
        out.sort((u, v) => u.cp - v.cp);
        return out;
      }

      /* Static Grid + Scalebar + North Arrow + Terrain Mask Legend Strip */
      function buildMapChrome() {
        const g = document.getElementById("layer-chrome");
        g.innerHTML = "";
        for (let e = Math.ceil(XMIN / 5000) * 5000; e <= XMAX; e += 5000) {
          const pTop = utmToSvg(e, YMAX);
          const pBot = utmToSvg(e, YMIN);
          g.appendChild(el("line", {
            x1: pTop[0].toFixed(1), y1: 0, x2: pBot[0].toFixed(1), y2: SVG_H,
            stroke: "rgba(148,163,184,0.14)", "stroke-width": 1
          }));
          if (pTop[0] > 35 && pTop[0] < SVG_W - 35) {
            g.appendChild(el("text", {
              x: pTop[0].toFixed(1), y: 15, fill: "#94a3b8", "font-size": 10.5,
              "font-family": "ui-monospace, Menlo, monospace", "font-weight": 700,
              "text-anchor": "middle", class: "svg-label-halo"
            }, String(Math.round(e / 1000)) + "E"));
          }
        }
        for (let n = Math.ceil(YMIN / 5000) * 5000; n <= YMAX; n += 5000) {
          const pL = utmToSvg(XMIN, n);
          const pR = utmToSvg(XMAX, n);
          g.appendChild(el("line", {
            x1: 0, y1: pL[1].toFixed(1), x2: SVG_W, y2: pR[1].toFixed(1),
            stroke: "rgba(148,163,184,0.14)", "stroke-width": 1
          }));
          if (pL[1] > 28 && pL[1] < SVG_H - 35) {
            g.appendChild(el("text", {
              x: 8, y: (pL[1] - 4).toFixed(1), fill: "#94a3b8", "font-size": 10.5,
              "font-family": "ui-monospace, Menlo, monospace", "font-weight": 700,
              class: "svg-label-halo"
            }, String(Math.round(n / 1000)) + "N"));
          }
        }

        // Crisp 5 km Scale Bar (bottom-left)
        const pxPerKm = SVG_W / ((XMAX - XMIN) / 1000.0);
        const barW = 5.0 * pxPerKm;
        const bx = 22;
        const by = SVG_H - 30;
        g.appendChild(el("rect", {
          x: bx - 8, y: by - 18, width: barW + 58, height: 32, rx: 5,
          fill: "rgba(6,11,20,0.86)", stroke: "rgba(148,163,184,0.35)", "stroke-width": 1
        }));
        for (let k = 0; k < 5; k++) {
          g.appendChild(el("rect", {
            x: (bx + k * pxPerKm).toFixed(1), y: by,
            width: pxPerKm.toFixed(1), height: 6,
            fill: k % 2 === 0 ? "#e2e8f0" : "#334155",
            stroke: "#94a3b8", "stroke-width": 0.8
          }));
        }
        g.appendChild(el("text", {
          x: bx, y: by - 5, fill: "#e2e8f0", "font-size": 10,
          "font-family": "ui-monospace, Menlo, monospace", "font-weight": 800
        }, "0"));
        g.appendChild(el("text", {
          x: (bx + barW).toFixed(1), y: by - 5, fill: "#e2e8f0", "font-size": 10,
          "font-family": "ui-monospace, Menlo, monospace", "font-weight": 800,
          "text-anchor": "middle"
        }, "5 km"));
        g.appendChild(el("text", {
          x: (bx + barW + 28).toFixed(1), y: by + 6, fill: "#94a3b8", "font-size": 9.5,
          "font-family": "ui-monospace, Menlo, monospace", "font-weight": 700
        }, "11S"));

        // North Arrow (top-right inside map)
        const nx = SVG_W - 28;
        const ny = 34;
        g.appendChild(el("circle", {
          cx: nx, cy: ny, r: 17, fill: "rgba(6,11,20,0.86)",
          stroke: "rgba(148,163,184,0.35)", "stroke-width": 1
        }));
        g.appendChild(el("polygon", {
          points: `${nx},${ny - 11} ${nx + 5},${ny + 5} ${nx},${ny + 1} ${nx - 5},${ny + 5}`,
          fill: "#38bdf8"
        }));
        g.appendChild(el("text", {
          x: nx, y: ny + 14, fill: "#e2e8f0", "font-size": 8.5,
          "font-family": "ui-monospace, Menlo, monospace", "font-weight": 900,
          "text-anchor": "middle"
        }, "N"));

        // Dynamic top-center legend bar placeholder updated per renderMode
        g.appendChild(el("rect", {
          id: "mapKeyRect",
          x: 196, y: 20, width: 748, height: 19, rx: 4,
          fill: "rgba(6,11,20,0.86)", stroke: "rgba(148,163,184,0.34)", "stroke-width": 0.9
        }));
        g.appendChild(el("text", {
          id: "mapKeyText",
          x: (SVG_W * 0.5).toFixed(1), y: 32.8, fill: "#e2e8f0", "font-size": 9.6,
          "font-family": "ui-monospace, Menlo, monospace", "font-weight": 700,
          "text-anchor": "middle"
        }, ""));
      }

      function updateMapKeyStrip() {
        const txtNode = document.getElementById("mapKeyText");
        if (!txtNode) return;
        if (state.renderMode === "lidar") {
          txtNode.textContent = "LIDAR OVERLAY: Orange High-VRM Boulders · Cyan >1.2m Wadi Cuts · Lime-Gold Braided Trails · Sky-Blue Playas · ▲ Click Scar";
        } else if (state.renderMode === "cutoff") {
          txtNode.textContent = "18° + VRM CUTOFF: Tracked (≤25°) vs Wheeled APC (≤18° + VRM/Wadi Avoid) · Amber Badges = Measured BTR Detours";
        } else {
          const lightTag = state.lightingMode === "night" ? "NIGHT: Cyan Glow = Open-Playa Night Shortcuts Active" : "DAYLIGHT: Gold Dashed = Open-Playa Exposure Risk";
          txtNode.textContent = `CP-WEIGHTED ROOTS · Amber Ring = <400m BN Defile Dwell · ${lightTag}`;
        }
      }

      /* Render Isochrones */
      function renderIsochrones() {
        const g = document.getElementById("layer-isochrones");
        g.innerHTML = "";
        if (!state.layers.isochrones) return;
        const contours = (DATA.isochrones && DATA.isochrones.contours) || {};
        const colors = {
          "-30": "#c084fc", "0": "#38bdf8", "15": "#38bdf8",
          "30": "#22d3ee", "45": "#a5f3fc", "60": "#94a3b8",
          "75": "#64748b", "90": "#475569"
        };
        Object.keys(contours).forEach((lvl) => {
          const lvlNum = Number(lvl);
          if (lvlNum > state.currentT + 0.5) return;
          const segs = contours[lvl] || [];
          const col = colors[lvl] || "#38bdf8";
          let labelPlaced = false;
          segs.forEach((seg) => {
            if (seg.length < 2) return;
            const spts = seg.map((p) => utmToSvg(p[0], p[1]));
            g.appendChild(el("polyline", {
              points: ptsToAttr(spts),
              fill: "none",
              stroke: col,
              "stroke-width": 1.25,
              "stroke-dasharray": "6,4",
              "stroke-opacity": state.renderMode === "lidar" ? 0.34 : 0.54
            }));
            if (!labelPlaced && spts.length >= 4) {
              const mid = spts[Math.floor(spts.length * 0.35)];
              if (mid[0] > 70 && mid[0] < SVG_W - 70 && mid[1] > 56 && mid[1] < SVG_H - 54) {
                g.appendChild(el("rect", {
                  x: (mid[0] - 22).toFixed(1), y: (mid[1] - 9).toFixed(1),
                  width: 44, height: 15, rx: 3,
                  fill: "rgba(6,11,20,0.84)", stroke: col, "stroke-width": 0.9
                }));
                g.appendChild(el("text", {
                  x: mid[0].toFixed(1), y: (mid[1] + 2).toFixed(1),
                  fill: col, "font-size": 9.3, "font-family": "ui-monospace, Menlo, monospace",
                  "font-weight": 800, "text-anchor": "middle"
                }, fmtHMin(lvlNum, "m")));
                labelPlaced = true;
              }
            }
          });
        });
      }

      /* Shared Origin Hub label box helper (used by both Hub renderer & Chokepoint collision avoidance) */
      function computeHubBox(hub) {
        const pt = utmToSvg(hub.xy[0], hub.xy[1]);
        const hubLabelOffsets = {
          HUB_NE: [-8, -22, "end"],
          HUB_EC: [-4, -22, "end"],
          HUB_SE: [-10, -20, "end"],
          HUB_HINGE: [-56, -34, "center"]
        };
        const off = hubLabelOffsets[hub.id] || [-10, -18, "end"];
        const txt = (hub.id === "HUB_HINGE" ? "HUB: " : "ORIGIN: ") + (hub.short || hub.name);
        const pw = Math.max(92, txt.length * 5.7 + 12);
        const ph = 15.5;
        let rawX = pt[0] + off[0];
        if (off[2] === "end") rawX = pt[0] + off[0] - pw;
        else if (off[2] === "center") rawX = pt[0] + off[0] - pw * 0.5;
        const px = Math.max(8, Math.min(SVG_W - pw - 8, rawX));
        const py = Math.max(46, Math.min(SVG_H - ph - 38, pt[1] + off[1] - ph * 0.5));
        return { pt, txt, px, py, pw, ph };
      }

      /* Render Origin Hubs */
      function renderOriginHubs() {
        const gHub = document.getElementById("layer-hubs");
        gHub.innerHTML = "";
        (DATA.origin_hubs || []).forEach((hub) => {
          const hb = computeHubBox(hub);
          const pt = hb.pt;
          const active = state.originFilter === "ALL" || state.originFilter === hub.id;
          const grp = el("g", { opacity: active ? 1.0 : 0.3, style: "cursor:pointer;" });
          grp.addEventListener("click", (ev) => {
            ev.stopPropagation();
            state.originFilter = (state.originFilter === hub.id) ? "ALL" : hub.id;
            renderAll();
          });
          grp.appendChild(el("line", {
            x1: pt[0].toFixed(1), y1: pt[1].toFixed(1),
            x2: (hb.px + hb.pw * 0.5).toFixed(1), y2: (hb.py + hb.ph * 0.5).toFixed(1),
            stroke: "#fca5a5", "stroke-width": 1.0, "stroke-opacity": 0.72
          }));
          const d = 9.5;
          const pts = `${pt[0]},${pt[1] - d} ${pt[0] + d},${pt[1]} ${pt[0]},${pt[1] + d} ${pt[0] - d},${pt[1]}`;
          grp.appendChild(el("polygon", {
            points: pts, fill: "#991b1b", stroke: "#fecaca", "stroke-width": 2.1
          }));
          grp.appendChild(el("circle", { cx: pt[0], cy: pt[1], r: 2.9, fill: "#ffffff" }));
          grp.appendChild(el("rect", {
            x: hb.px.toFixed(1), y: hb.py.toFixed(1), width: hb.pw.toFixed(1), height: hb.ph, rx: 3,
            fill: "rgba(127,29,29,0.92)", stroke: "#fca5a5", "stroke-width": 1.0
          }));
          grp.appendChild(el("text", {
            x: (hb.px + hb.pw * 0.5).toFixed(1), y: (hb.py + 10.9).toFixed(1),
            fill: "#fff1f2", "font-size": 9.1, "font-family": "ui-monospace, Menlo, monospace",
            "font-weight": 800, "text-anchor": "middle"
          }, hb.txt));
          gHub.appendChild(grp);
        });
      }

      /* Render Landmarks avoiding all Chokepoint, Hub, and Cutoff pill boxes */
      function renderLandmarks(occupiedBoxes) {
        const gLm = document.getElementById("layer-landmarks");
        gLm.innerHTML = "";
        if (!state.layers.landmarks) return;
        const boxes = Array.isArray(occupiedBoxes) ? occupiedBoxes : [];
        const avoidPts = [];
        if (state.layers.chokepoints) {
          (DATA.chokepoints || []).forEach((c) => avoidPts.push(c.xy));
        }
        (DATA.origin_hubs || []).forEach((h) => avoidPts.push(h.xy));
        (DATA.landmarks || []).forEach((lm) => {
          const tooClose = avoidPts.some((ap) => Math.hypot(lm.xy[0] - ap[0], lm.xy[1] - ap[1]) < 1550);
          if (tooClose) return;
          const pt = utmToSvg(lm.xy[0], lm.xy[1]);
          if (pt[0] < 14 || pt[0] > SVG_W - 14 || pt[1] < 48 || pt[1] > SVG_H - 36) return;
          const lw = Math.max(40, String(lm.name || "").length * 5.6 + 8);
          const lx0 = pt[0] + 4;
          const ly0 = pt[1] - 7;
          const lx1 = lx0 + lw;
          const ly1 = pt[1] + 5;
          const collides = boxes.some((b) => lx0 < b[2] + 3 && lx1 + 3 > b[0] && ly0 < b[3] + 2 && ly1 + 2 > b[1]);
          if (collides) return;
          gLm.appendChild(el("circle", {
            cx: pt[0].toFixed(1), cy: pt[1].toFixed(1), r: 2.2,
            fill: "#e2e8f0", stroke: "#060b14", "stroke-width": 1.0, "fill-opacity": 0.88
          }));
          gLm.appendChild(el("text", {
            x: (pt[0] + 5).toFixed(1), y: (pt[1] + 3).toFixed(1),
            fill: "#f1f5f9", "font-size": 9.5, "font-weight": 700,
            "fill-opacity": 0.88, class: "svg-label-halo"
          }, lm.name));
        });
      }

      /* Render Persistent Earthwork / Berm / Scrape Scar Markers (clickable!) */
      function renderEarthworkScars() {
        const g = document.getElementById("layer-scars");
        g.innerHTML = "";
        const showScars = state.layers.scars || state.renderMode === "lidar";
        if (!showScars) return;

        const isLidarMode = state.renderMode === "lidar";
        const scars = DATA.earthwork_scars || [];
        scars.forEach((sc) => {
          const pt = utmToSvg(sc.xy[0], sc.xy[1]);
          if (pt[0] < 6 || pt[0] > SVG_W - 6 || pt[1] < 44 || pt[1] > SVG_H - 36) return;
          const isSel = state.selectedScarId === sc.id;
          const typ = String(sc.likely_type || "").toLowerCase();
          let fillCol = "#2dd4bf"; // Persistent Berm / Scrape Scar (teal)
          if (typ.indexOf("ditch") >= 0 || typ.indexOf("cut") >= 0) fillCol = "#f43f5e"; // Linear Ditch / Cut Scar
          else if (typ.indexOf("pad") >= 0 || typ.indexOf("range") >= 0) fillCol = "#facc15"; // Improved Pad / Range Berm

          const sz = isSel ? 7.2 : (isLidarMode ? 5.2 : 3.5);
          const op = isSel ? 1.0 : (isLidarMode ? 0.94 : 0.62);
          const grp = el("g", {
            class: "scar-node",
            "data-scar-id": sc.id,
            opacity: op
          });
          grp.addEventListener("click", (ev) => {
            ev.stopPropagation();
            state.selectedScarId = (state.selectedScarId === sc.id) ? null : sc.id;
            state.selectedCpId = null;
            state.selectedRouteId = null;
            renderAll();
          });

          if (isSel) {
            grp.appendChild(el("circle", {
              cx: pt[0].toFixed(1), cy: pt[1].toFixed(1), r: 12.5,
              fill: "rgba(45,212,191,0.22)", stroke: "#5eead4", "stroke-width": 1.6,
              "stroke-dasharray": "3,2"
            }));
          }

          const tri = `${pt[0].toFixed(1)},${(pt[1] - sz).toFixed(1)} ${(pt[0] + sz * 0.92).toFixed(1)},${(pt[1] + sz * 0.78).toFixed(1)} ${(pt[0] - sz * 0.92).toFixed(1)},${(pt[1] + sz * 0.78).toFixed(1)}`;
          grp.appendChild(el("polygon", {
            points: tri,
            class: "scar-shape",
            fill: fillCol,
            stroke: isSel ? "#ffffff" : "#060b14",
            "stroke-width": isSel ? 1.8 : 1.0
          }));
          g.appendChild(grp);
        });
      }

      /* Render Combat-Power Weighted Botanical Root Trunks + Individual Routes + Animated Vanguard Tips */
      function renderRoutesAndTrunks() {
        const gTrunks = document.getElementById("layer-trunks");
        const gRoutes = document.getElementById("layer-routes");
        const gTips = document.getElementById("layer-tips");
        gTrunks.innerHTML = "";
        gRoutes.innerHTML = "";
        gTips.innerHTML = "";

        const matched = allRoutes.filter(routeMatchesFilter);
        const surviving = [];
        const severed = [];
        matched.forEach((r) => {
          if (isRouteSevered(r)) severed.push(r);
          else surviving.push(r);
        });

        const lidarDim = state.renderMode === "lidar" ? 0.52 : 1.0;

        // 1. Dynamic Combat-Power weighted botanical trunks computed live from surviving active routes
        if (state.layers.trunks && state.renderMode !== "routes") {
          const dynEdges = computeDynamicCPTrunks(surviving);
          const trunkScale = state.renderMode === "root" ? 1.0 : (state.renderMode === "lidar" ? 0.72 : 0.80);
          dynEdges.forEach((e) => {
            const col = (familyById[e.family] || {}).color || "#dc2626";
            const wCore = Math.min(12.2, (0.95 + 1.12 * Math.sqrt(Math.max(0.5, e.cp))) * trunkScale);
            if (e.cp >= 3.0) {
              gTrunks.appendChild(el("line", {
                x1: e.a[0].toFixed(1), y1: e.a[1].toFixed(1),
                x2: e.b[0].toFixed(1), y2: e.b[1].toFixed(1),
                stroke: "#020617",
                "stroke-width": (wCore + 2.8).toFixed(1),
                "stroke-linecap": "round",
                "stroke-opacity": (0.64 * lidarDim).toFixed(2)
              }));
              gTrunks.appendChild(el("line", {
                x1: e.a[0].toFixed(1), y1: e.a[1].toFixed(1),
                x2: e.b[0].toFixed(1), y2: e.b[1].toFixed(1),
                stroke: col,
                "stroke-width": (wCore + 4.4).toFixed(1),
                "stroke-linecap": "round",
                "stroke-opacity": (0.18 * lidarDim).toFixed(2)
              }));
            }
            gTrunks.appendChild(el("line", {
              x1: e.a[0].toFixed(1), y1: e.a[1].toFixed(1),
              x2: e.b[0].toFixed(1), y2: e.b[1].toFixed(1),
              stroke: col,
              "stroke-width": wCore.toFixed(1),
              "stroke-linecap": "round",
              "stroke-opacity": ((e.cp >= 5.0 ? 0.92 : 0.66) * lidarDim).toFixed(2)
            }));
          });
        }

        // 2. Severed routes rendered cleanly as dim dotted ghosts
        severed.forEach((r) => {
          const sl = sliceRouteAtTime(r, state.currentT);
          if (sl.svgPts.length < 2) return;
          const isSel = state.selectedRouteId === r.id || state.hoveredRouteId === r.id;
          gRoutes.appendChild(el("polyline", {
            points: ptsToAttr(sl.svgPts),
            fill: "none",
            stroke: isSel ? "#fca5a5" : "#475569",
            "stroke-width": isSel ? 2.6 : 1.15,
            "stroke-dasharray": "4,4",
            "stroke-opacity": isSel ? 0.85 : 0.25
          }));
        });

        // 3. Surviving routes + CALL_08 Daylight/Night playa exposure highlight + clickable hit targets
        const baseOpacity = (state.renderMode === "root" ? 0.42 : (state.renderMode === "lidar" ? 0.34 : 0.82));
        const baseWidth = state.renderMode === "root" ? 1.4 : (state.renderMode === "cutoff" ? 2.3 : 2.0);

        surviving.forEach((r) => {
          const sl = sliceRouteAtTime(r, state.currentT);
          if (!sl.started || sl.svgPts.length < 2) return;
          const col = (familyById[r.family] || {}).color || "#dc2626";
          const isSel = state.selectedRouteId === r.id || state.hoveredRouteId === r.id;
          const isHighPlaya = r.day_playa_risk === "HIGH";
          const dash = r.family === "RECON_WADI" ? "4,3" : (r.family === "LATERAL_HINGE" ? "7,3" : "");

          // CALL_08 Daylight Open-Playa Exposure Warning Casing vs Night Playa Speedup Glow
          const hasNightReroute = Array.isArray(r.pts_xyt_night) && r.pts_xyt_night.length >= 2;
          const showPlayaCue = (state.lightingMode === "day" && (isHighPlaya || (r.day_playa_risk === "MOD" && hasNightReroute)))
            || (state.lightingMode === "night" && (hasNightReroute || isHighPlaya));
          if (showPlayaCue && state.renderMode !== "lidar") {
            gRoutes.appendChild(el("polyline", {
              points: ptsToAttr(sl.svgPts),
              fill: "none",
              stroke: state.lightingMode === "day" ? "#facc15" : "#38bdf8",
              "stroke-width": isSel ? 6.6 : (isHighPlaya || state.lightingMode === "night" ? 4.4 : 3.2),
              "stroke-dasharray": state.lightingMode === "day" ? "5,5" : "none",
              "stroke-linecap": "round",
              "stroke-linejoin": "round",
              "stroke-opacity": state.lightingMode === "day" ? (isHighPlaya ? 0.62 : 0.40) : 0.56
            }));
          }

          if (isSel) {
            gRoutes.appendChild(el("polyline", {
              points: ptsToAttr(sl.svgPts),
              fill: "none",
              stroke: "#ffffff",
              "stroke-width": 6.4,
              "stroke-linecap": "round",
              "stroke-linejoin": "round",
              "stroke-opacity": 0.92
            }));
          }

          gRoutes.appendChild(el("polyline", {
            points: ptsToAttr(sl.svgPts),
            fill: "none",
            stroke: col,
            "stroke-width": isSel ? 3.8 : baseWidth,
            "stroke-dasharray": dash || null,
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
            "stroke-opacity": isSel ? 1.0 : baseOpacity
          }));

          const hit = el("polyline", {
            points: ptsToAttr(sl.svgPts),
            class: "route-hit",
            "data-route-id": r.id
          });
          hit.addEventListener("mouseenter", () => {
            state.hoveredRouteId = r.id;
            renderRoutesAndTrunks();
            renderInspector();
          });
          hit.addEventListener("mouseleave", () => {
            if (state.hoveredRouteId === r.id) {
              state.hoveredRouteId = null;
              renderRoutesAndTrunks();
              renderInspector();
            }
          });
          hit.addEventListener("click", (ev) => {
            ev.stopPropagation();
            state.selectedRouteId = (state.selectedRouteId === r.id) ? null : r.id;
            state.selectedCpId = null;
            state.selectedScarId = null;
            renderAll();
          });
          gRoutes.appendChild(hit);

          // Animated vanguard tip during phased playback (< full time) or when selected
          if (sl.tip && (state.currentT < MAX_T - 0.1 || isSel)) {
            gTips.appendChild(el("circle", {
              cx: sl.tip[0].toFixed(1), cy: sl.tip[1].toFixed(1),
              r: isSel ? 7.5 : 5.2,
              fill: col, "fill-opacity": 0.34, class: "vanguard-halo"
            }));
            gTips.appendChild(el("circle", {
              cx: sl.tip[0].toFixed(1), cy: sl.tip[1].toFixed(1),
              r: isSel ? 3.8 : 2.6,
              fill: "#ffffff", stroke: col, "stroke-width": 1.6
            }));
          }
        });
      }

      /* Render 14 CALL Chokepoint Crowns + Pulsing BN Defile Accordion Dwell Halos */
      function renderChokepoints() {
        const g = document.getElementById("layer-chokepoints");
        g.innerHTML = "";
        if (!state.layers.chokepoints) return [];

        const placedBoxes = [];
        sortedChokepoints.forEach((cp) => {
          const p = utmToSvg(cp.xy[0], cp.xy[1]);
          const r = Math.max(8.2, Math.min(15.5, 7.2 + Number(cp.combat_power_pct || cp.route_pct || 0) * 0.14)) + 3;
          placedBoxes.push([p[0] - r, p[1] - r, p[0] + r, p[1] + r]);
        });
        (DATA.origin_hubs || []).forEach((hub) => {
          const hb = computeHubBox(hub);
          placedBoxes.push([hb.pt[0] - 12, hb.pt[1] - 12, hb.pt[0] + 12, hb.pt[1] + 12]);
          placedBoxes.push([hb.px, hb.py, hb.px + hb.pw, hb.py + hb.ph]);
        });

        function placeLabelBox(cx, cy, w, h, cands) {
          for (let i = 0; i < cands.length; i++) {
            const lx = Math.max(8, Math.min(SVG_W - w - 8, cands[i][0]));
            const ly = Math.max(46, Math.min(SVG_H - h - 38, cands[i][1]));
            let hit = false;
            for (let j = 0; j < placedBoxes.length; j++) {
              const b = placedBoxes[j];
              if (lx < b[2] + 3 && lx + w + 3 > b[0] && ly < b[3] + 2.5 && ly + h + 2.5 > b[1]) {
                hit = true;
                break;
              }
            }
            if (!hit) {
              placedBoxes.push([lx, ly, lx + w, ly + h]);
              return [lx, ly];
            }
          }
          const fx = Math.max(8, Math.min(SVG_W - w - 8, cands[0][0]));
          const fy = Math.max(46, Math.min(SVG_H - h - 38, cands[0][1]));
          placedBoxes.push([fx, fy, fx + w, fy + h]);
          return [fx, fy];
        }

        // Preferred uncluttered quadrants for all 14 CALL Fort Irwin passes
        const prefDir = {
          CP_RAZISH: "TR",
          CP_SIBERIA: "TR",
          CP_GRANITE: "TL",
          CP_WHALE: "BL",
          CP_BITTER: "TR",
          CP_CRASH: "BL",
          CP_JOHN_WAYNE: "BL",
          CP_IRON: "BR",
          CP_3CORNERS: "TL",
          CP_ALVORD: "R",
          CP_ALPHA_BRAVO: "TL",
          CP_CLINT_EASTWOOD: "L",
          CP_SCHOOL_BUS: "BL",
          CP_PORTA_POTTI: "B"
        };

        sortedChokepoints.forEach((cp) => {
          const pt = utmToSvg(cp.xy[0], cp.xy[1]);
          const denied = state.deniedCps.has(cp.id);
          const selected = state.selectedCpId === cp.id;
          const cpPct = Math.round(Number(cp.combat_power_pct ?? cp.route_pct ?? 0));
          const dwell = Math.round(Number(cp.bn_defile_dwell_min || 0));
          const rOuter = Math.max(8.2, Math.min(15.5, 7.2 + cpPct * 0.14));

          const grp = el("g", {
            class: "cp-node",
            "data-chokepoint-id": cp.id,
            "data-chokepoint-name": cp.short || cp.name
          });
          grp.addEventListener("click", (ev) => {
            ev.stopPropagation();
            toggleChokepoint(cp.id);
          });
          grp.addEventListener("mouseenter", () => {
            state.selectedCpId = cp.id;
            renderInspector();
          });

          const shortLbl = cp.short || cp.name;
          const tagTxt = denied
            ? `✕ ${shortLbl} [DENIED]`
            : (dwell > 0 ? `${shortLbl} (${cpPct}% CP · +${dwell}m)` : `${shortLbl} (${cpPct}% CP)`);
          const lw = Math.max(76, tagTxt.length * 5.65 + 11);
          const lh = 16.5;
          const candByDir = {
            R:  [pt[0] + rOuter + 7, pt[1] - lh * 0.5],
            L:  [pt[0] - lw - rOuter - 7, pt[1] - lh * 0.5],
            TR: [pt[0] + rOuter + 7, pt[1] - rOuter - lh + 1],
            TL: [pt[0] - lw - rOuter - 7, pt[1] - rOuter - lh + 1],
            BR: [pt[0] + rOuter + 7, pt[1] + rOuter - 1],
            BL: [pt[0] - lw - rOuter - 7, pt[1] + rOuter - 1],
            T:  [pt[0] - lw * 0.5, pt[1] - rOuter - lh - 6],
            B:  [pt[0] - lw * 0.5, pt[1] + rOuter + 6],
            TR2:[pt[0] + rOuter + 14, pt[1] - rOuter - lh - 18],
            TL2:[pt[0] - lw - rOuter - 14, pt[1] - rOuter - lh - 18],
            BR2:[pt[0] + rOuter + 14, pt[1] + rOuter + 18],
            BL2:[pt[0] - lw - rOuter - 14, pt[1] + rOuter + 18]
          };
          const order = ["R", "L", "TR", "TL", "BR", "BL", "T", "B", "TR2", "TL2", "BR2", "BL2"];
          const pref = prefDir[cp.id];
          const orderedDirs = pref ? [pref].concat(order.filter((d) => d !== pref)) : order;
          const pos = placeLabelBox(pt[0], pt[1], lw, lh, orderedDirs.map((d) => candByDir[d]));

          // Crisp leader line
          const bxMid = pos[0] + lw * 0.5;
          const byMid = pos[1] + lh * 0.5;
          grp.appendChild(el("line", {
            x1: pt[0].toFixed(1), y1: pt[1].toFixed(1),
            x2: bxMid.toFixed(1), y2: byMid.toFixed(1),
            stroke: denied ? "#ef4444" : (cp.kind === "FORK" ? "#38bdf8" : "#f59e0b"),
            "stroke-width": 1.05, "stroke-opacity": 0.72
          }));

          // CALL_09 Pulsing Amber BN Defile Accordion Dwell Halo on <400m narrow passes
          if (dwell > 0 && !denied) {
            grp.appendChild(el("circle", {
              cx: pt[0].toFixed(1), cy: pt[1].toFixed(1), r: (rOuter + 5.5).toFixed(1),
              fill: "none", stroke: "#f59e0b", "stroke-width": 1.7,
              "stroke-dasharray": "4,3", class: "dwell-halo"
            }));
          }

          if (denied) {
            grp.appendChild(el("circle", {
              cx: pt[0].toFixed(1), cy: pt[1].toFixed(1), r: (rOuter + 7.5).toFixed(1),
              fill: "rgba(239,68,68,0.18)", stroke: "#ef4444", "stroke-width": 1.6,
              "stroke-dasharray": "4,3"
            }));
          }

          grp.appendChild(el("circle", {
            cx: pt[0].toFixed(1), cy: pt[1].toFixed(1), r: rOuter.toFixed(1),
            class: "cp-ring",
            fill: denied ? "rgba(153,27,27,0.95)" : (selected ? "rgba(14,116,144,0.95)" : "rgba(11,18,32,0.93)"),
            stroke: denied ? "#fca5a5" : (cp.kind === "FORK" ? "#38bdf8" : "#fbbf24"),
            "stroke-width": selected ? 2.9 : 2.1
          }));

          if (denied) {
            const d = rOuter * 0.48;
            grp.appendChild(el("line", {
              x1: (pt[0] - d).toFixed(1), y1: (pt[1] - d).toFixed(1),
              x2: (pt[0] + d).toFixed(1), y2: (pt[1] + d).toFixed(1),
              stroke: "#ffffff", "stroke-width": 2.5, "stroke-linecap": "round"
            }));
            grp.appendChild(el("line", {
              x1: (pt[0] - d).toFixed(1), y1: (pt[1] + d).toFixed(1),
              x2: (pt[0] + d).toFixed(1), y2: (pt[1] - d).toFixed(1),
              stroke: "#ffffff", "stroke-width": 2.5, "stroke-linecap": "round"
            }));
          } else {
            grp.appendChild(el("text", {
              x: pt[0].toFixed(1), y: (pt[1] + 3.1).toFixed(1),
              fill: "#f8fafc", "font-size": 8.8, "font-family": "ui-monospace, Menlo, monospace",
              "font-weight": 900, "text-anchor": "middle"
            }, cpPct + "%"));
          }

          grp.appendChild(el("rect", {
            x: pos[0].toFixed(1), y: pos[1].toFixed(1), width: lw.toFixed(1), height: lh, rx: 3.5,
            fill: denied ? "rgba(127,29,29,0.96)" : "rgba(6,11,20,0.92)",
            stroke: denied ? "#ef4444" : (cp.kind === "FORK" ? "#38bdf8" : "#f59e0b"),
            "stroke-width": 1.1
          }));
          grp.appendChild(el("text", {
            x: (pos[0] + lw * 0.5).toFixed(1), y: (pos[1] + 11.4).toFixed(1),
            fill: denied ? "#fecaca" : "#f8fafc", "font-size": 9.3,
            "font-family": "ui-monospace, Menlo, monospace", "font-weight": 800,
            "text-anchor": "middle"
          }, tagTxt));

          g.appendChild(grp);
        });
        return placedBoxes;
      }

      /* Render 18° + VRM Cutoff Insights (shares placedBoxes with chokepoints -> zero overlaps!) */
      function renderCutoffInsights(sharedPlaced) {
        const g = document.getElementById("layer-cutoffs");
        g.innerHTML = "";
        const placed = Array.isArray(sharedPlaced) ? sharedPlaced.slice() : [];
        if (state.renderMode !== "cutoff") return placed;
        (DATA.wheeled_cutoff_insights || []).forEach((ci) => {
          const pt = utmToSvg(ci.xy[0], ci.xy[1]);
          placed.push([pt[0] - 14, pt[1] - 14, pt[0] + 14, pt[1] + 14]);
        });
        (DATA.wheeled_cutoff_insights || []).forEach((ci) => {
          const pt = utmToSvg(ci.xy[0], ci.xy[1]);
          g.appendChild(el("circle", {
            cx: pt[0].toFixed(1), cy: pt[1].toFixed(1), r: 11.5,
            fill: "rgba(245,158,11,0.28)", stroke: "#fbbf24", "stroke-width": 2.1,
            "stroke-dasharray": "3,2"
          }));
          g.appendChild(el("text", {
            x: pt[0].toFixed(1), y: (pt[1] + 3.4).toFixed(1),
            fill: "#fef3c7", "font-size": 9.2, "font-family": "ui-monospace, Menlo, monospace",
            "font-weight": 900, "text-anchor": "middle", class: "svg-label-halo"
          }, Math.round(ci.max_slope_deg) + "°"));

          const shortName = cleanDisplay(String(ci.pass_name || "")).replace(/\s*\([^)]*\)/g, "");
          const causeRaw = String(ci.cause || "").toUpperCase();
          const causeBit = causeRaw === "BOULDER_VRM"
            ? "VRM Boulder"
            : (causeRaw === "WADI_CUT" ? "Wadi Cut" : `${Number(ci.max_slope_deg).toFixed(0)}°`);
          const lbl = `${shortName} (${causeBit} | +${Number(ci.wheeled_detour_km).toFixed(1)} km BTR)`;
          const bw = Math.max(128, lbl.length * 5.65 + 14);
          const bh = 17.5;
          const cands = [
            [pt[0] + 20, pt[1] - bh * 0.5],
            [pt[0] - bw - 20, pt[1] - bh * 0.5],
            [pt[0] - bw * 0.5, pt[1] - 38],
            [pt[0] - bw * 0.5, pt[1] + 26],
            [pt[0] + 20, pt[1] + 26],
            [pt[0] - bw - 20, pt[1] + 26],
            [pt[0] + 20, pt[1] - 42],
            [pt[0] - bw - 20, pt[1] - 42],
            [pt[0] + 24, pt[1] + 52],
            [pt[0] - bw - 24, pt[1] - 60],
            [pt[0] - bw * 0.5, pt[1] + 56],
            [pt[0] - bw * 0.5, pt[1] - 66]
          ];
          const pLow = shortName.toLowerCase();
          if (pLow.indexOf("saddle") >= 0) cands.unshift([pt[0] - bw - 18, pt[1] - 42], [pt[0] + 22, pt[1] - 58], [pt[0] - bw * 0.5, pt[1] - 66]);
          if (pLow.indexOf("interior") >= 0) cands.unshift([pt[0] - bw - 24, pt[1] + 22], [pt[0] - bw - 24, pt[1] + 44]);
          if (pLow.indexOf("granite-razish") >= 0) cands.unshift([pt[0] + 24, pt[1] - 10]);

          let chosen = null;
          let bestPenalty = Infinity;
          for (let i = 0; i < cands.length; i++) {
            const bx = Math.max(8, Math.min(SVG_W - bw - 8, cands[i][0]));
            const by = Math.max(46, Math.min(SVG_H - bh - 40, cands[i][1]));
            let pen = 0;
            for (let j = 0; j < placed.length; j++) {
              const b = placed[j];
              const ox = Math.min(bx + bw + 5, b[2]) - Math.max(bx - 5, b[0]);
              const oy = Math.min(by + bh + 4, b[3]) - Math.max(by - 4, b[1]);
              if (ox > 0 && oy > 0) pen += ox * oy;
            }
            if (pen === 0) {
              chosen = [bx, by];
              break;
            }
            if (pen < bestPenalty) {
              bestPenalty = pen;
              chosen = [bx, by];
            }
          }
          placed.push([chosen[0], chosen[1], chosen[0] + bw, chosen[1] + bh]);

          const cxBox = chosen[0] + bw * 0.5;
          const cyBox = chosen[1] + bh * 0.5;
          g.appendChild(el("line", {
            x1: pt[0].toFixed(1), y1: pt[1].toFixed(1),
            x2: cxBox.toFixed(1), y2: cyBox.toFixed(1),
            stroke: "#fbbf24", "stroke-width": 1.15, "stroke-dasharray": "2,2", "stroke-opacity": 0.85
          }));
          g.appendChild(el("rect", {
            x: chosen[0].toFixed(1), y: chosen[1].toFixed(1), width: bw.toFixed(1), height: bh, rx: 4,
            fill: "rgba(15,23,42,0.96)", stroke: "#f59e0b", "stroke-width": 1.25
          }));
          g.appendChild(el("text", {
            x: cxBox.toFixed(1), y: (chosen[1] + 12.0).toFixed(1),
            fill: "#fde68a", "font-size": 9.4, "font-family": "ui-monospace, Menlo, monospace",
            "font-weight": 800, "text-anchor": "middle"
          }, lbl));
        });
        return placed;
      }

      /* Sidebar Controls + Live HUD Metrics + 4-Context Inspector + Route Browser */
      function renderSidebarControls() {
        document.querySelectorAll(".mode-btn").forEach((b) => {
          b.classList.toggle("active", b.dataset.mode === state.renderMode);
        });
        document.querySelectorAll(".light-btn").forEach((b) => {
          b.classList.toggle("active", b.dataset.light === state.lightingMode);
        });
        const chkLidar = document.getElementById("chk-lidarOverlay");
        if (chkLidar) {
          chkLidar.checked = state.layers.lidarOverlay || state.renderMode === "lidar" || state.renderMode === "cutoff";
        }

        // Families
        const famEl = document.getElementById("familyList");
        famEl.innerHTML = "";
        (DATA.families || []).forEach((f) => {
          const totalF = allRoutes.filter((r) => r.family === f.id && (state.originFilter === "ALL" || r.origin_id === state.originFilter)).length;
          const aliveF = allRoutes.filter((r) => r.family === f.id && (state.originFilter === "ALL" || r.origin_id === state.originFilter) && !isRouteSevered(r)).length;
          const isOn = isFamilyVisibleInMode(f.id);
          const btn = document.createElement("button");
          btn.className = "fam-btn" + (isOn ? "" : " off");
          btn.dataset.familyId = f.id;
          const wLbl = Number(f.combat_power_weight || 1).toFixed(1) + "×";
          const lLbl = fmtHMin(f.launch_min || 0, "");
          btn.innerHTML =
            `<span class="fam-left">` +
            `  <span class="fam-swatch" style="background:${escHtml(f.color)};color:${escHtml(f.color)};"></span>` +
            `  <span class="fam-name">${escHtml(f.short || f.label)}</span>` +
            `</span>` +
            `<span class="fam-meta">${wLbl} &middot; ${lLbl} &middot; ${aliveF}/${totalF}</span>`;
          btn.addEventListener("click", () => {
            if (state.renderMode === "cutoff") state.renderMode = "root";
            if (state.activeFamilies.has(f.id)) state.activeFamilies.delete(f.id);
            else state.activeFamilies.add(f.id);
            renderAll();
          });
          famEl.appendChild(btn);
        });

        // Origin hubs
        const hubEl = document.getElementById("hubList");
        hubEl.innerHTML = "";
        const hubsAll = [{ id: "ALL", short: "All Origins" }].concat(DATA.origin_hubs || []);
        hubsAll.forEach((h) => {
          const chip = document.createElement("button");
          chip.className = "hub-chip" + (state.originFilter === h.id ? " active" : "");
          chip.textContent = h.short || h.name;
          chip.addEventListener("click", () => {
            state.originFilter = h.id;
            renderAll();
          });
          hubEl.appendChild(chip);
        });

        // 14 CALL Chokepoint denial matrix
        const cpEl = document.getElementById("chokepointList");
        cpEl.innerHTML = "";
        sortedChokepoints.forEach((cp) => {
          const denied = state.deniedCps.has(cp.id);
          const dwell = Math.round(Number(cp.bn_defile_dwell_min || 0));
          const dwellTxt = dwell > 0 ? ` · +${dwell}m BN` : "";
          const row = document.createElement("div");
          row.className = "cp-row" + (denied ? " denied" : "");
          row.dataset.chokepointId = cp.id;
          row.dataset.chokepointName = cp.short || cp.name;
          const shortMgrs = String(cp.mgrs || "").replace(/^11S\s+/, "");
          row.innerHTML =
            `<div class="cp-row-left">` +
            `  <span class="cp-badge ${denied ? "denied" : "open"}">${denied ? "✕ DENIED" : "OPEN"}</span>` +
            `  <div style="min-width:0;">` +
            `    <div class="cp-title">${escHtml(cp.short || cp.name)}</div>` +
            `    <div class="cp-sub">${escHtml(shortMgrs)} &middot; ${fmtHMin(cp.earliest_min || 0, "m")}${dwellTxt}</div>` +
            `  </div>` +
            `</div>` +
            `<div class="cp-metrics">` +
            `  <span class="cp-pct">${Number(cp.combat_power_pct ?? cp.route_pct ?? 0).toFixed(0)}% CP</span>` +
            `  <span class="cp-rt-pct">${Number(cp.route_pct || 0).toFixed(0)}% rts</span>` +
            `</div>`;
          row.addEventListener("click", () => toggleChokepoint(cp.id));
          cpEl.appendChild(row);
        });
      }

      function renderHudMetrics() {
        const matched = allRoutes.filter(routeMatchesFilter);
        const total = matched.length;
        const surviving = matched.filter((r) => !isRouteSevered(r));
        const sevCount = total - surviving.length;
        const sevRoutePct = total > 0 ? Math.round((100.0 * sevCount) / total) : 0;

        const totalCP = matched.reduce((acc, r) => acc + routeWeight(r), 0);
        const survCP = surviving.reduce((acc, r) => acc + routeWeight(r), 0);
        const sevCPPct = totalCP > 0 ? Math.round((100.0 * (totalCP - survCP)) / totalCP) : 0;

        document.getElementById("hudActive").textContent = `${surviving.length} / ${total}`;
        document.getElementById("hudSeveredCP").textContent = `${sevCPPct}%`;
        document.getElementById("hudDenied").textContent = String(state.deniedCps.size);
        document.getElementById("hudClock").textContent = fmtHMin(state.currentT, "m");
        document.getElementById("pillSevered").classList.toggle("severed-hi", sevCount > 0);
        document.getElementById("phasePill").textContent = clockPhaseLabel(state.currentT);

        document.getElementById("impActive").textContent = `${surviving.length} / ${total}`;
        document.getElementById("impSeveredCP").textContent = `${sevCPPct}% CP (${sevCount} rts / ${sevRoutePct}%)`;

        // Count persistent earthwork scars near denied chokepoints (or total)
        let nearbyScars = 0;
        if (state.deniedCps.size > 0) {
          state.deniedCps.forEach((cid) => {
            if (cpById[cid]) nearbyScars += Number(cpById[cid].earthwork_scars_nearby || 0);
          });
          document.getElementById("impScars").textContent = `${nearbyScars} near denied`;
        } else {
          document.getElementById("impScars").textContent = `${(DATA.earthwork_scars || []).length} mapped`;
        }

        // Dominant surviving corridor bypasses weighted by combat power
        const cpSurvPower = {};
        surviving.forEach((r) => {
          const w = routeWeight(r);
          (r.chokepoints_hit || []).forEach((cid) => {
            if (!state.deniedCps.has(cid)) cpSurvPower[cid] = (cpSurvPower[cid] || 0) + w;
          });
        });
        const topSurv = Object.keys(cpSurvPower)
          .sort((a, b) => cpSurvPower[b] - cpSurvPower[a])
          .slice(0, 3)
          .map((cid) => (cpById[cid] ? (cpById[cid].short || cpById[cid].name) : cid));

        const bypassText = surviving.length === 0
          ? "All visible OPFOR corridors severed!"
          : (topSurv.length > 0 ? topSurv.join(" · ") : "Unconstrained wadi tendrils / open flanks");
        document.getElementById("impBypass").textContent = bypassText;
        document.getElementById("btnClearImpact").style.display = state.deniedCps.size > 0 ? "inline-block" : "none";

        // Family survival bars
        const survEl = document.getElementById("familySurvivalBars");
        survEl.innerHTML = "";
        (DATA.families || []).forEach((f) => {
          const fAll = matched.filter((r) => r.family === f.id);
          const fAlive = surviving.filter((r) => r.family === f.id);
          const fTotal = fAll.length;
          const pct = fTotal > 0 ? (100.0 * fAlive.length) / fTotal : 0;
          const fCP = fAlive.reduce((acc, r) => acc + routeWeight(r), 0);
          const row = document.createElement("div");
          row.className = "surv-row";
          row.innerHTML =
            `<span style="color:#cbd5e1;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escHtml(f.short || f.label)}</span>` +
            `<div class="surv-bar-bg"><div class="surv-bar-fill" style="width:${pct.toFixed(1)}%;background:${escHtml(f.color)};"></div></div>` +
            `<span style="font-family:var(--mono);text-align:right;font-size:9.8px;color:${fAlive.length < fTotal ? "#fca5a5" : "#94a3b8"};">${fAlive.length}/${fTotal} (${fCP.toFixed(0)}cp)</span>`;
          survEl.appendChild(row);
        });
      }

      function renderInspector() {
        const box = document.getElementById("inspectorBody");

        // 1. Hovered or Selected Route
        const activeRid = state.hoveredRouteId || state.selectedRouteId;
        if (activeRid) {
          const r = allRoutes.find((x) => x.id === activeRid);
          if (r) {
            const fam = familyById[r.family] || {};
            const hub = hubById[r.origin_id] || {};
            const sev = isRouteSevered(r);
            const hitNames = (r.chokepoints_hit || []).map((cid) => {
              const nm = cpById[cid] ? (cpById[cid].short || cpById[cid].name) : cid;
              return state.deniedCps.has(cid) ? `✕ ${nm}` : nm;
            });
            const nightSave = state.lightingMode === "night" ? Number(r.night_time_saved_min || 0) : 0;
            const adjArr = Number(r.lead_arrival_min || 0) - nightSave;
            const playaCol = r.day_playa_risk === "HIGH" ? "#fbbf24" : (r.day_playa_risk === "MOD" ? "#38bdf8" : "#86efac");
            box.innerHTML =
              `<div class="insp-title">${escHtml(r.name)}</div>` +
              `<div class="insp-badges">` +
              `  <span class="tag-pill" style="border-color:${escHtml(fam.color)};color:${escHtml(fam.color)};">${escHtml(fam.short || r.family)} (${routeWeight(r).toFixed(1)}× CP)</span>` +
              `  <span class="tag-pill" style="color:${sev ? "#fca5a5" : "#86efac"};border-color:${sev ? "#ef4444" : "#22c55e"};">${sev ? "SEVERED" : "OPEN"}</span>` +
              `  <span class="tag-pill" style="color:${playaCol};border-color:${playaCol};">PLAYA ${escHtml(r.day_playa_risk)}</span>` +
              `</div>` +
              `<div class="kpi-grid-4">` +
              `  <div class="kpi-box"><div class="kpi-box-lbl">Phased Clock</div><div class="kpi-box-val">${fmtHMin(r.launch_min)} → ${fmtHMin(adjArr)}</div></div>` +
              `  <div class="kpi-box"><div class="kpi-box-lbl">BN Clear / Dwell</div><div class="kpi-box-val">${fmtHMin(r.bn_clear_min - nightSave)} (+${Math.round(r.bn_defile_dwell_min)}m)</div></div>` +
              `  <div class="kpi-box"><div class="kpi-box-lbl">Slope / True MSR</div><div class="kpi-box-val">${r.max_slope_deg}&deg; &middot; ${Math.round(r.true_msr_pct ?? r.road_pct ?? 0)}% MSR</div></div>` +
              `  <div class="kpi-box"><div class="kpi-box-lbl">VRM / Playa Exp</div><div class="kpi-box-val">${r.vrm_exposure_km}k / ${r.day_playa_km}k</div></div>` +
              `</div>` +
              `<div class="insp-note"><strong>Origin → Target:</strong> ${escHtml(hub.short || r.origin_id)} → ${escHtml(r.target_name)} (${r.length_km} km${nightSave > 0 ? `, -${nightSave}m Night` : ""})<br/><strong>LiDAR Micro-Terrain:</strong> ${Math.round(Number(r.braided_scar_pct || 0))}% braided pass scar &middot; ${Number(r.wadi_cut_km || 0).toFixed(1)} km wadi cut<br/><strong>Chokepoints:</strong> ${escHtml(hitNames.join(" → ") || "Open flank / wadi")}<br/><strong>S2 Takeaway:</strong> ${escHtml(cleanDisplay(r.tactical_note || ""))}</div>`;
            return;
          }
        }

        // 2. Selected Persistent Earthwork Scar
        if (state.selectedScarId && scarById[state.selectedScarId]) {
          const sc = scarById[state.selectedScarId];
          const nearCp = sc.nearest_cp_id && cpById[sc.nearest_cp_id] ? (cpById[sc.nearest_cp_id].short || cpById[sc.nearest_cp_id].name) : "";
          const backfillTxt = sc.post_backfill_note
            ? cleanDisplay(sc.post_backfill_note)
            : "Engineers blade and backfill most dug-in pits between rotations; 2m/4m bare-earth LiDAR resolves persistent 0.25–0.8 m post-backfill scrape scars, reused hull-down pads, and range berms that signal historically favored OPFOR firing/obstacle positions—not guaranteed open trenches.";
          box.innerHTML =
            `<div class="insp-title">${escHtml(cleanDisplay(sc.label || sc.likely_type))}</div>` +
            `<div class="insp-badges">` +
            `  <span class="tag-pill" style="color:#5eead4;border-color:#14b8a6;">${escHtml(sc.mgrs || "Fort Irwin NTC")}</span>` +
            `  <span class="tag-pill">${escHtml(sc.sector)}</span>` +
            (nearCp ? `  <span class="tag-pill">Near ${escHtml(nearCp)}</span>` : "") +
            `  <span class="tag-pill">CONF ${Math.round(Number(sc.confidence || 0) * 100)}%</span>` +
            `</div>` +
            `<div class="kpi-grid-4">` +
            `  <div class="kpi-box"><div class="kpi-box-lbl">Footprint Area</div><div class="kpi-box-val">${Math.round(Number(sc.area_m2 || 0))} m&sup2;</div></div>` +
            `  <div class="kpi-box"><div class="kpi-box-lbl">Peak Berm Relief</div><div class="kpi-box-val">+${Number(sc.peak_berm_m || 0).toFixed(2)} m</div></div>` +
            `  <div class="kpi-box"><div class="kpi-box-lbl">Cut / Pit Depth</div><div class="kpi-box-val">-${Math.abs(Number(sc.pit_depth_m || 0)).toFixed(2)} m</div></div>` +
            `  <div class="kpi-box"><div class="kpi-box-lbl">Base Terrain Slope</div><div class="kpi-box-val">${Number(sc.base_slope_deg || 0).toFixed(1)}&deg;</div></div>` +
            `</div>` +
            `<div class="insp-note scar-note"><strong>NTC Post-Backfill Science:</strong> ${escHtml(backfillTxt)}</div>`;
          return;
        }

        // 3. Selected CALL Chokepoint
        if (state.selectedCpId && cpById[state.selectedCpId]) {
          const cp = cpById[state.selectedCpId];
          const denied = state.deniedCps.has(cp.id);
          const kindLabel = cp.kind === "BOTH" ? "CHOKE + FORK" : (cp.kind === "FORK" ? "BIFURCATION FORK" : "CHOKEPOINT");
          const dwell = Math.round(Number(cp.bn_defile_dwell_min || 0));
          const widthBadge = Number(cp.min_width_m || 0) > 0 ? `${Math.round(Number(cp.min_width_m))} m Defile` : "";
          box.innerHTML =
            `<div class="insp-title">${escHtml(cp.name)}</div>` +
            `<div class="insp-badges">` +
            `  <span class="tag-pill">${escHtml(cp.mgrs || "")}</span>` +
            `  <span class="tag-pill">${escHtml(kindLabel)}</span>` +
            (widthBadge ? `  <span class="tag-pill" style="color:#fde68a;border-color:#f59e0b;">${escHtml(widthBadge)}</span>` : "") +
            `  <span class="tag-pill" style="color:${denied ? "#fca5a5" : "#86efac"};border-color:${denied ? "#ef4444" : "#22c55e"};">${denied ? "DENIED / OBSTACLE" : "OPEN"}</span>` +
            `</div>` +
            `<div class="kpi-grid-4">` +
            `  <div class="kpi-box"><div class="kpi-box-lbl">Combat Power / Rts</div><div class="kpi-box-val">${Number(cp.combat_power_pct ?? 0).toFixed(1)}% CP (${cp.route_count})</div></div>` +
            `  <div class="kpi-box"><div class="kpi-box-lbl">Lead / BN Dwell</div><div class="kpi-box-val">${fmtHMin(cp.earliest_min || 0)} &middot; ${dwell > 0 ? ("+" + dwell + "m") : "Open"}</div></div>` +
            `  <div class="kpi-box"><div class="kpi-box-lbl">Trk / Whl / CATK</div><div class="kpi-box-val">${cp.tracked || 0} / ${cp.wheeled || 0} / ${cp.catk || 0}</div></div>` +
            `  <div class="kpi-box"><div class="kpi-box-lbl">Nearby LiDAR Scars</div><div class="kpi-box-val">${cp.earthwork_scars_nearby || 0} clusters</div></div>` +
            `</div>` +
            `<div class="insp-note"><strong>S2 Obstacle Leverage:</strong> ${escHtml(cleanDisplay(cp.obstacle_leverage_note || cp.s2_takeaway || "High-leverage NTC pass controlling multi-echelon OPFOR corridors."))}</div>`;
          return;
        }

        // 4. Default Theater Synthesis
        const top3 = sortedChokepoints.slice(0, 3).map((c) => `<strong>${escHtml(c.short || c.name)}</strong> (${Number(c.combat_power_pct ?? c.route_pct ?? 0).toFixed(0)}% CP)`).join(", ");
        const deltas = DATA.v1_vs_v2_deltas || {};
        const scarCount = (DATA.earthwork_scars || []).length;
        const v1Msr = deltas.recon_msr_overlap_v1_pct ?? deltas.recon_road_pct_v1;
        const v2Msr = deltas.recon_msr_overlap_v2_pct ?? deltas.recon_road_pct_v2;
        const reconMsrNote = v2Msr !== undefined
          ? `Recon graded-MSR overlap cut from ${Number(v1Msr || 80.6).toFixed(1)}% (v1) → <strong>${Number(v2Msr).toFixed(1)}%</strong> (v2).`
          : "Recon tendrils strictly avoid true graded MSRs while exploiting incised >1.2 m wadi cut-banks.";
        const playaReroutes = Number(deltas.day_playa_reroutes || 0);
        const top3Deny = deltas.cp_weighted_top3_denial_pct !== undefined
          ? ` Denying top 3 passes severs <strong>${Number(deltas.cp_weighted_top3_denial_pct).toFixed(0)}% CP</strong>.`
          : "";
        const lidarNote = `2m/4m bare-earth LiDAR VRM boulder friction (+${Number(deltas.avg_wheeled_length_delta_km || 3.6).toFixed(1)} km avg BTR detour), >1.2 m wadi cut-banks, braided pass scars, and <strong>${scarCount}</strong> persistent post-backfill earthwork clusters.`;
        box.innerHTML =
          `<div class="insp-title">Reading Root System v2 (LiDAR + CALL)</div>` +
          `<div class="insp-note">Click any <strong>Chokepoint Crown</strong> to emplace an obstacle and measure Combat Power severed, switch to <strong>LiDAR &amp; Earthworks</strong> to inspect persistent micro-relief scars, or toggle <strong>Day / Night</strong> (${playaReroutes} open-playa reroutes).</div>` +
          `<ul class="insp-list">` +
          `  <li><strong>Top Combat-Power Passes:</strong> ${top3 || "NTC central passes"}.${top3Deny}</li>` +
          `  <li><strong>LiDAR Micro-Terrain:</strong> ${lidarNote}</li>` +
          `  <li><strong>CALL Calibration:</strong> ${reconMsrNote} Phased clock runs <strong>H-60m → H+120m</strong> with &lt;400 m BN defile dwell halos.</li>` +
          `</ul>`;
      }

      function renderRouteBrowser() {
        const listEl = document.getElementById("routeBrowser");
        listEl.innerHTML = "";
        const matched = allRoutes.filter(routeMatchesFilter);
        matched.sort((a, b) => Number(isRouteSevered(a)) - Number(isRouteSevered(b)) || Number(a.lead_arrival_min) - Number(b.lead_arrival_min));
        document.getElementById("routeCountBadge").textContent = `${matched.length} routes`;
        matched.forEach((r) => {
          const fam = familyById[r.family] || {};
          const sev = isRouteSevered(r);
          const nightSave = state.lightingMode === "night" ? Number(r.night_time_saved_min || 0) : 0;
          const adjArr = Number(r.lead_arrival_min || 0) - nightSave;
          const item = document.createElement("div");
          item.className = "route-item" + (state.selectedRouteId === r.id ? " selected" : "") + (sev ? " severed" : "");
          item.style.borderLeftColor = fam.color || "#dc2626";
          item.innerHTML =
            `<div class="route-item-top">` +
            `  <span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${sev ? "✕ " : ""}${escHtml(r.name)}</span>` +
            `  <span style="font-family:var(--mono);font-size:9.8px;color:${sev ? "#fca5a5" : "#38bdf8"};flex-shrink:0;">${fmtHMin(adjArr, "m")}</span>` +
            `</div>` +
            `<div class="route-item-bot">` +
            `  <span>${escHtml(fam.short || r.family)} &middot; ${r.length_km} km</span>` +
            `  <span>${r.max_slope_deg}&deg; &middot; ${Math.round(r.road_pct)}% MSR &middot; ${escHtml(cleanDisplay(r.ecoa_relevance || ""))}</span>` +
            `</div>`;
          item.addEventListener("click", () => {
            state.selectedRouteId = (state.selectedRouteId === r.id) ? null : r.id;
            state.selectedCpId = null;
            state.selectedScarId = null;
            renderAll();
          });
          listEl.appendChild(item);
        });
      }

      function renderAll() {
        document.getElementById("baseplateImg").setAttribute("opacity", state.layers.relief ? "0.95" : "0.06");
        const lidarImg = document.getElementById("lidarOverlayImg");
        if (lidarImg) {
          let lo = 0.0;
          if (state.renderMode === "lidar") lo = 0.80;
          else if (state.renderMode === "cutoff") lo = 0.48;
          else if (state.layers.lidarOverlay) lo = 0.62;
          lidarImg.setAttribute("opacity", lo.toFixed(2));
        }
        updateMapKeyStrip();
        renderIsochrones();
        renderRoutesAndTrunks();
        renderOriginHubs();
        renderEarthworkScars();
        const placedBoxes = renderChokepoints() || [];
        const allBoxes = renderCutoffInsights(placedBoxes) || placedBoxes;
        renderLandmarks(allBoxes);
        renderSidebarControls();
        renderHudMetrics();
        renderInspector();
        renderRouteBrowser();
      }

      function toggleChokepoint(cpId) {
        if (!cpById[cpId]) return;
        if (state.deniedCps.has(cpId)) state.deniedCps.delete(cpId);
        else state.deniedCps.add(cpId);
        state.selectedCpId = cpId;
        state.selectedRouteId = null;
        state.selectedScarId = null;
        renderAll();
      }

      function resetObstacles() {
        state.deniedCps.clear();
        renderAll();
      }

      function setPlaybackMinute(t) {
        state.currentT = Math.max(MIN_T, Math.min(MAX_T, Number(t)));
        document.getElementById("timeSlider").value = String(Math.round(state.currentT));
        document.getElementById("timeReadout").textContent = fmtHMin(state.currentT, " min");
        document.getElementById("hudClock").textContent = fmtHMin(state.currentT, "m");
        document.getElementById("phasePill").textContent = clockPhaseLabel(state.currentT);
        renderIsochrones();
        renderRoutesAndTrunks();
      }

      function stopPlayback() {
        state.playing = false;
        if (state.rafId) cancelAnimationFrame(state.rafId);
        state.rafId = null;
        const btn = document.getElementById("btnPlay");
        btn.textContent = "▶ Play Growth";
        btn.classList.remove("playing");
      }

      function startPlayback() {
        if (state.currentT >= MAX_T - 0.5) state.currentT = MIN_T;
        state.playing = true;
        state.lastTs = performance.now();
        const btn = document.getElementById("btnPlay");
        btn.textContent = "⏸ Pause";
        btn.classList.add("playing");
        function tick(now) {
          if (!state.playing) return;
          const dtSec = Math.min(0.1, (now - state.lastTs) / 1000.0);
          state.lastTs = now;
          const rateMinPerSec = 14.0 * state.speed;
          const nextT = state.currentT + dtSec * rateMinPerSec;
          if (nextT >= MAX_T) {
            setPlaybackMinute(MAX_T);
            stopPlayback();
            return;
          }
          setPlaybackMinute(nextT);
          state.rafId = requestAnimationFrame(tick);
        }
        state.rafId = requestAnimationFrame(tick);
      }

      function setRenderMode(mode) {
        if (mode !== "root" && mode !== "routes" && mode !== "cutoff" && mode !== "lidar") return;
        state.renderMode = mode;
        renderAll();
      }

      function setLightingMode(light) {
        if (light !== "day" && light !== "night") return;
        state.lightingMode = light;
        renderAll();
      }

      // Bind static controls
      document.querySelectorAll(".mode-btn").forEach((btn) => {
        btn.addEventListener("click", () => setRenderMode(btn.dataset.mode));
      });
      document.querySelectorAll(".light-btn").forEach((btn) => {
        btn.addEventListener("click", () => setLightingMode(btn.dataset.light));
      });

      ["relief", "lidarOverlay", "trunks", "isochrones", "chokepoints", "scars", "landmarks"].forEach((k) => {
        const cb = document.getElementById("chk-" + k);
        if (cb) {
          cb.checked = state.layers[k];
          cb.addEventListener("change", () => {
            state.layers[k] = cb.checked;
            if (k === "lidarOverlay" && !cb.checked && state.renderMode === "lidar") {
              state.renderMode = "root";
            }
            renderAll();
          });
        }
      });

      document.getElementById("btnResetObstacles").addEventListener("click", resetObstacles);
      document.getElementById("btnClearImpact").addEventListener("click", resetObstacles);

      const slider = document.getElementById("timeSlider");
      slider.min = String(MIN_T);
      slider.max = String(MAX_T);
      slider.value = String(MAX_T);
      document.getElementById("timeReadout").textContent = fmtHMin(MAX_T, " min");
      slider.addEventListener("input", () => {
        stopPlayback();
        setPlaybackMinute(Number(slider.value));
      });

      document.getElementById("btnPlay").addEventListener("click", () => {
        if (state.playing) stopPlayback();
        else startPlayback();
      });

      document.getElementById("btnResetTime").addEventListener("click", () => {
        stopPlayback();
        setPlaybackMinute(MAX_T);
      });

      document.getElementById("btnSpeed").addEventListener("click", (ev) => {
        state.speed = state.speed === 1 ? 2 : 1;
        ev.currentTarget.textContent = state.speed + "×";
        ev.currentTarget.classList.toggle("active", state.speed === 2);
      });

      document.querySelectorAll(".jump-btn").forEach((b) => {
        b.addEventListener("click", () => {
          stopPlayback();
          const tVal = b.dataset.t === "MAX" ? MAX_T : Number(b.dataset.t);
          setPlaybackMinute(tVal);
        });
      });

      document.getElementById("rootMapSvg").addEventListener("click", () => {
        if (state.selectedRouteId || state.selectedCpId || state.selectedScarId) {
          state.selectedRouteId = null;
          state.selectedCpId = null;
          state.selectedScarId = null;
          renderAll();
        }
      });

      // URL hash deep-link hydration (#mode=lidar&deny=CP_RAZISH,CP_WHALE&t=15&light=night&route=R01&scar=EW01)
      function applyHashState() {
        const raw = (window.location.hash || "").replace(/^#/, "");
        if (!raw) return;
        const params = new URLSearchParams(raw);
        const m = params.get("mode");
        if (m === "root" || m === "routes" || m === "cutoff" || m === "lidar") state.renderMode = m;
        const lt = params.get("light");
        if (lt === "day" || lt === "night") state.lightingMode = lt;
        const deny = params.get("deny");
        if (deny) {
          deny.split(",").forEach((cid) => {
            const c = cid.trim();
            if (cpById[c]) {
              state.deniedCps.add(c);
              state.selectedCpId = c;
            }
          });
        }
        const tStr = params.get("t");
        if (tStr !== null && tStr !== "" && !Number.isNaN(Number(tStr))) {
          state.currentT = Math.max(MIN_T, Math.min(MAX_T, Number(tStr)));
          slider.value = String(Math.round(state.currentT));
          document.getElementById("timeReadout").textContent = fmtHMin(state.currentT, " min");
        }
        const rid = params.get("route");
        if (rid && allRoutes.some((r) => r.id === rid)) {
          state.selectedRouteId = rid;
          state.selectedCpId = null;
          state.selectedScarId = null;
        }
        const sid = params.get("scar");
        if (sid && scarById[sid]) {
          state.selectedScarId = sid;
          state.selectedCpId = null;
          state.selectedRouteId = null;
        }
      }

      // Programmatic QA & automation hooks
      window.setRenderMode = setRenderMode;
      window.setLightingMode = setLightingMode;
      window.toggleChokepoint = toggleChokepoint;
      window.resetObstacles = resetObstacles;
      window.setPlaybackMinute = setPlaybackMinute;
      window.selectScar = function (sid) {
        if (scarById[sid]) {
          state.selectedScarId = sid;
          state.selectedCpId = null;
          state.selectedRouteId = null;
          renderAll();
        }
      };
      window.selectRoute = function (rid) {
        if (allRoutes.some((r) => r.id === rid)) {
          state.selectedRouteId = rid;
          state.selectedCpId = null;
          state.selectedScarId = null;
          renderAll();
        }
      };

      buildMapChrome();
      applyHashState();
      renderAll();
    })();
    """

    lidar_img_tag = (
        f'<image id="lidarOverlayImg" href="{lidar_overlay_uri}" x="0" y="0" width="{SVG_W}" height="{SVG_H}" '
        f'preserveAspectRatio="xMidYMid meet" opacity="0.00" pointer-events="none"/>'
        if lidar_overlay_uri
        else ""
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{_esc(title_str)}</title>
  <style>{css_block}</style>
</head>
<body>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand">
        <div class="brand-icon">
          <svg width="20" height="20" viewBox="0 0 24 24" preserveAspectRatio="xMidYMid meet" fill="none">
            <path d="M21 12H15M15 12L9 6H3M15 12L10 12H4M15 12L9 18H3" stroke="#ef4444" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
            <circle cx="21" cy="12" r="2.2" fill="#fca5a5"/>
          </svg>
        </div>
        <div style="min-width:0;">
          <div class="brand-title">{_esc(title_str)}</div>
          <div class="brand-sub">{_esc(subtitle_str)}</div>
        </div>
      </div>
      <div class="hud-pills">
        <div class="light-toggle" title="CALL_08 Open-Playa Exposure Mode">
          <button class="light-btn day" data-light="day">☀ Daylight</button>
          <button class="light-btn night" data-light="night">☾ Night</button>
        </div>
        <div class="hud-pill"><span class="hud-pill-lbl">Active Routes</span><span class="hud-pill-val" id="hudActive">-- / --</span></div>
        <div class="hud-pill" id="pillSevered"><span class="hud-pill-lbl">CP Severed</span><span class="hud-pill-val" id="hudSeveredCP">0%</span></div>
        <div class="hud-pill"><span class="hud-pill-lbl">Denied Chokes</span><span class="hud-pill-val" id="hudDenied">0</span></div>
        <div class="hud-pill clock"><span class="hud-pill-lbl">Phased Clock</span><span class="hud-pill-val" id="hudClock">H+{max_t_int}m</span></div>
        <div class="class-badge">S2 IPB v2 // UNCLASS</div>
      </div>
    </header>

    <div class="workspace">
      <aside class="panel panel-left">
        <div class="sec-card">
          <div class="sec-hdr"><span>View Mode</span><span class="hint">4 views</span></div>
          <div class="mode-grid">
            <button class="mode-btn" data-mode="root">Organic Root</button>
            <button class="mode-btn" data-mode="routes">Routes</button>
            <button class="mode-btn" data-mode="cutoff">18° + VRM Cutoff</button>
            <button class="mode-btn" data-mode="lidar">LiDAR &amp; Earthworks</button>
          </div>
        </div>

        <div class="sec-card">
          <div class="sec-hdr"><span>OPFOR Route Families</span><span class="hint">CP · LD · Live</span></div>
          <div class="fam-list" id="familyList"></div>
        </div>

        <div class="sec-card">
          <div class="sec-hdr"><span>Origin Staging Hub</span><span class="hint">Filter</span></div>
          <div class="hub-grid" id="hubList"></div>
        </div>

        <div class="sec-card">
          <div class="sec-hdr"><span>Map &amp; LiDAR Layers</span></div>
          <div class="layer-grid">
            <label class="layer-toggle"><input type="checkbox" id="chk-relief" checked />4m Relief</label>
            <label class="layer-toggle"><input type="checkbox" id="chk-lidarOverlay" />LiDAR Surface</label>
            <label class="layer-toggle"><input type="checkbox" id="chk-trunks" checked />CP Trunks</label>
            <label class="layer-toggle"><input type="checkbox" id="chk-isochrones" checked />Isochrones</label>
            <label class="layer-toggle"><input type="checkbox" id="chk-chokepoints" checked />14 Chokes</label>
            <label class="layer-toggle"><input type="checkbox" id="chk-scars" checked />Earthworks</label>
            <label class="layer-toggle" style="grid-column:span 2;"><input type="checkbox" id="chk-landmarks" checked />Fort Irwin Key Terrain Landmarks</label>
          </div>
        </div>

        <div class="sec-card" style="flex:1;display:flex;flex-direction:column;min-height:175px;">
          <div class="sec-hdr">
            <span>14 CALL Chokes (Click Deny)</span>
            <button class="btn-mini" id="btnResetObstacles">Reset</button>
          </div>
          <div class="cp-list" id="chokepointList"></div>
        </div>
      </aside>

      <main class="map-stage">
        <div class="impact-bar">
          <div class="impact-metrics">
            <span class="impact-chip good">Active: <strong id="impActive">--</strong></span>
            <span class="impact-chip warn">Severed: <strong id="impSeveredCP">0% CP</strong></span>
            <span class="impact-chip scar">Scars: <strong id="impScars">--</strong></span>
            <span class="impact-bypass">Bypass: <strong id="impBypass">--</strong></span>
          </div>
          <button class="btn-mini" id="btnClearImpact" style="display:none;">Clear Obstacles</button>
        </div>

        <div class="svg-wrap">
          <svg id="rootMapSvg" viewBox="0 0 {SVG_W} {SVG_H}" preserveAspectRatio="xMidYMid meet">
            <defs>
              <radialGradient id="mapVignette" cx="50%" cy="50%" r="65%">
                <stop offset="68%" stop-color="#060b14" stop-opacity="0.02"/>
                <stop offset="100%" stop-color="#060b14" stop-opacity="0.22"/>
              </radialGradient>
            </defs>
            <rect x="0" y="0" width="{SVG_W}" height="{SVG_H}" fill="#070d18"/>
            <image id="baseplateImg" href="{baseplate_uri}" x="0" y="0" width="{SVG_W}" height="{SVG_H}" preserveAspectRatio="xMidYMid meet" opacity="0.95"/>
            {lidar_img_tag}
            <rect x="0" y="0" width="{SVG_W}" height="{SVG_H}" fill="url(#mapVignette)" pointer-events="none"/>
            <g id="layer-isochrones"></g>
            <g id="layer-trunks"></g>
            <g id="layer-routes"></g>
            <g id="layer-tips"></g>
            <g id="layer-landmarks"></g>
            <g id="layer-scars"></g>
            <g id="layer-hubs"></g>
            <g id="layer-chokepoints"></g>
            <g id="layer-cutoffs"></g>
            <g id="layer-chrome" pointer-events="none"></g>
          </svg>
        </div>

        <div class="playback-bar">
          <button class="play-btn" id="btnPlay">▶ Play Growth</button>
          <button class="speed-btn" id="btnSpeed">1×</button>
          <button class="speed-btn" id="btnResetTime">↺ Full</button>
          <div class="slider-wrap">
            <input type="range" id="timeSlider" min="{min_t_int}" max="{max_t_int}" value="{max_t_int}" step="1" />
            <span class="time-readout" id="timeReadout">H+{max_t_int} min</span>
          </div>
          <span class="phase-pill" id="phasePill">Full Tree</span>
          <div class="preset-jumps">
            <button class="jump-btn" data-t="-60">H-60</button>
            <button class="jump-btn" data-t="0">H+00</button>
            <button class="jump-btn" data-t="15">H+15</button>
            <button class="jump-btn" data-t="35">H+35</button>
            <button class="jump-btn" data-t="60">H+60</button>
            <button class="jump-btn" data-t="MAX">Full</button>
          </div>
        </div>
      </main>

      <aside class="panel panel-right">
        <div class="sec-card">
          <div class="sec-hdr"><span>S2 Route, Choke &amp; Scar Inspector</span></div>
          <div id="inspectorBody"></div>
        </div>

        <div class="sec-card">
          <div class="sec-hdr"><span>Surviving Combat Power by Family</span><span class="hint">Live</span></div>
          <div id="familySurvivalBars"></div>
        </div>

        <div class="sec-card" style="flex:1;display:flex;flex-direction:column;min-height:175px;">
          <div class="sec-hdr"><span>Active OPFOR Branches</span><span class="hint" id="routeCountBadge">0 routes</span></div>
          <div class="route-list" id="routeBrowser"></div>
        </div>
      </aside>
    </div>
  </div>

  <script>window.ENEMY_ROOT_DATA = {payload_js};</script>
  <script>{js_block}</script>
</body>
</html>
"""

    # Strict self-audit before writing
    assert 'preserveAspectRatio="none"' not in html_doc, "Found forbidden preserveAspectRatio='none'"
    ext_urls = re.findall(r"https?://", html_doc)
    assert len(ext_urls) == 0, f"Found external CDN URLs: {ext_urls[:5]}"
    bn_pat = re.compile(r"\b(1-204|1-161|3-161|1-82\s*CAV|2-146\s*FA|898th|181st)\b", re.IGNORECASE)
    bn_hits = bn_pat.findall(html_doc)
    assert len(bn_hits) == 0, f"Found named friendly unit leaks: {bn_hits[:5]}"

    # Validate JS syntax with node --check
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
        tf.write(js_block)
        tmp_js = Path(tf.name)
    try:
        proc = subprocess.run(["node", "--check", str(tmp_js)], capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"JS syntax check failed:\n{proc.stderr}")
    finally:
        tmp_js.unlink(missing_ok=True)

    out_html_path.parent.mkdir(parents=True, exist_ok=True)
    out_html_path.write_text(html_doc, encoding="utf-8")
    return {
        "html_path": str(out_html_path),
        "bytes": len(html_doc.encode("utf-8")),
        "routes": len(payload["routes"]),
        "chokepoints": len(payload["chokepoints"]),
        "scars": len(payload["earthwork_scars"]),
        "flow_edges": len(payload["flow_edges"]),
        "has_lidar_overlay": bool(lidar_overlay_uri),
    }


def main() -> int:
    json_p = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_JSON_PATH
    out_p = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUT_HTML
    res = build_explorer_v2_html(json_p, out_p)
    print(
        f"[OK] Built Zero-CDN Enemy Root v2 Explorer: {res['html_path']} "
        f"({res['bytes'] / 1024:.1f} KB | routes={res['routes']} | chokes={res['chokepoints']} "
        f"| scars={res['scars']} | flow_edges={res['flow_edges']} | lidar_overlay={res['has_lidar_overlay']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
