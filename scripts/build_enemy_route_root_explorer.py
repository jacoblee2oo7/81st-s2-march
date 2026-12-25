#!/usr/bin/env python3
"""Build Zero-CDN Interactive OPFOR Enemy Route 'Root System' Explorer HTML.

Consumes:
  - out/wargame_reports/composite_enemy_route_root_system.json
  - out/wargame_reports/_enemy_root_baseplate.png

Produces:
  - out/wargame_reports/composite_enemy_route_root_explorer.html

Strict guarantees:
  - 100% self-contained single HTML file (zero external CDN URLs, inline base64 baseplate)
  - Zero preserveAspectRatio="none" (uses preserveAspectRatio="xMidYMid meet" everywhere)
  - 100% Option 1 S2-lane purity (zero named friendly maneuver BNs, zero raw compiler IDs)
  - Never modifies db/ntc_ipb_foundation.sqlite or any locked catalog PDF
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
DEFAULT_JSON_PATH = REPORTS_DIR / "composite_enemy_route_root_system.json"
DEFAULT_OUT_HTML = REPORTS_DIR / "composite_enemy_route_root_explorer.html"

# Map SVG coordinate space matching exact 38x36 km CAMPAIGN_CORE aspect ratio (19:18)
SVG_W = 1140
SVG_H = 1080


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _load_baseplate_data_uri(json_path: Path, data: dict[str, Any]) -> str:
    meta = data.get("meta") or {}
    rel_bp = str(meta.get("baseplate_path") or "_enemy_root_baseplate.png")
    candidates = [
        Path(rel_bp),
        json_path.parent / rel_bp,
        REPORTS_DIR / "_enemy_root_baseplate.png",
    ]
    bp_path = next((p for p in candidates if p.is_file()), None)
    if bp_path is None:
        raise FileNotFoundError(
            f"Baseplate PNG not found for enemy root explorer. Checked: {[str(c) for c in candidates]}"
        )
    raw_b64 = base64.b64encode(bp_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{raw_b64}"


def _prepare_embedded_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Keep all required fields clean, compact, and JSON-safe for inline browser execution."""
    meta = dict(data.get("meta") or {})
    bounds = meta.get("bounds") or [522000, 3890000, 560000, 3926000]
    meta["bounds"] = [float(b) for b in bounds]
    meta["max_t_min"] = float(meta.get("max_t_min") or 90.0)

    # Compact coordinates to 1m integer precision for smooth, lightweight rendering
    def _round_xy(pt: list[Any]) -> list[int]:
        return [int(round(float(pt[0]))), int(round(float(pt[1])))]

    def _round_xyt(pt: list[Any]) -> list[Any]:
        return [int(round(float(pt[0]))), int(round(float(pt[1]))), round(float(pt[2]), 1)]

    routes_out = []
    max_route_t = 0.0
    for r in data.get("routes") or []:
        pts = [_round_xyt(p) for p in (r.get("pts_xyt") or []) if len(p) >= 3]
        if pts:
            max_route_t = max(max_route_t, float(pts[-1][2]))
        rc = dict(r)
        rc["pts_xyt"] = pts
        rc["length_km"] = round(float(r.get("length_km", 0.0)), 1)
        rc["transit_min"] = round(float(r.get("transit_min", 0.0)), 1)
        rc["max_slope_deg"] = round(float(r.get("max_slope_deg", 0.0)), 1)
        rc["road_pct"] = round(float(r.get("road_pct", 0.0)), 1)
        rc["cover_score"] = round(float(r.get("cover_score", 0.0)), 2)
        rc["chokepoints_hit"] = [str(c) for c in (r.get("chokepoints_hit") or [])]
        routes_out.append(rc)

    if max_route_t > 0:
        meta["max_t_min"] = max(float(meta["max_t_min"]), round(max_route_t + 0.4, 0))

    flow_out = []
    for fe in data.get("flow_edges") or []:
        if isinstance(fe, dict):
            fpts = [_round_xy(p) for p in (fe.get("pts") or []) if len(p) >= 2]
            if len(fpts) >= 2:
                flow_out.append({
                    "pts": fpts,
                    "flow": int(fe.get("flow", 1)),
                    "family": str(fe.get("family", "TRACKED_FAST")),
                    "min_t": round(float(fe.get("min_t", 0.0)), 1),
                })
        elif isinstance(fe, (list, tuple)) and len(fe) >= 7:
            flow_out.append({
                "pts": [_round_xy([fe[0], fe[1]]), _round_xy([fe[2], fe[3]])],
                "flow": int(fe[4]),
                "family": str(fe[5]),
                "min_t": round(float(fe[6]), 1),
            })

    iso_in = data.get("isochrones") or {}
    contours_out: dict[str, list[list[list[int]]]] = {}
    for k, segs in (iso_in.get("contours") or {}).items():
        clean_segs = []
        for seg in segs or []:
            cseg = [_round_xy(p) for p in seg if len(p) >= 2]
            if len(cseg) >= 2:
                clean_segs.append(cseg)
        contours_out[str(k)] = clean_segs

    return {
        "meta": meta,
        "families": data.get("families") or [],
        "origin_hubs": data.get("origin_hubs") or [],
        "landmarks": data.get("landmarks") or [],
        "chokepoints": data.get("chokepoints") or [],
        "wheeled_cutoff_insights": data.get("wheeled_cutoff_insights") or [],
        "flow_edges": flow_out,
        "isochrones": {
            "levels_min": iso_in.get("levels_min") or [15, 30, 45, 60, 75],
            "contours": contours_out,
        },
        "routes": routes_out,
    }


def _safe_inline_json(obj: Any) -> str:
    """Serialize JSON safely for embedding inside an HTML <script> tag."""
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")


def build_explorer_html(
    json_path: Path = DEFAULT_JSON_PATH,
    out_html_path: Path = DEFAULT_OUT_HTML,
) -> dict[str, Any]:
    """Generate the self-contained zero-CDN OPFOR Enemy Route Root-System Explorer HTML."""
    raw_data = json.loads(json_path.read_text(encoding="utf-8"))
    baseplate_uri = _load_baseplate_data_uri(json_path, raw_data)
    payload = _prepare_embedded_payload(raw_data)
    meta = payload["meta"]
    def _clean_typo(s: str) -> str:
        return s.replace("<=", "≤").replace(" deg", "°")

    title_str = _clean_typo(str(meta.get("title") or 'OPFOR Enemy Route "Root System" Explorer — Fort Irwin NTC'))
    subtitle_str = _clean_typo(str(
        meta.get("subtitle")
        or "Flow-Weighted Dendritic Threat Network | 5 Mobility Families | Interactive Obstacle-Denial & Root-Growth Playback"
    ))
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
      font-size: 12.5px;
      line-height: 1.35;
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
      gap: 12px;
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
      border-radius: 6px;
      background: rgba(239, 68, 68, 0.14);
      border: 1px solid rgba(239, 68, 68, 0.45);
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .brand-title {
      font-size: 14px;
      font-weight: 800;
      letter-spacing: 0.3px;
      color: var(--text-0);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .brand-sub {
      font-size: 11px;
      color: var(--text-2);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .hud-pills {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-shrink: 0;
    }
    .hud-pill {
      background: var(--bg-2);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 4px 9px;
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      line-height: 1.15;
    }
    .hud-pill-lbl {
      font-size: 9.5px;
      text-transform: uppercase;
      letter-spacing: 0.4px;
      color: var(--text-2);
      font-weight: 700;
    }
    .hud-pill-val {
      font-family: var(--mono);
      font-size: 12.5px;
      font-weight: 800;
      color: var(--text-0);
    }
    .hud-pill.severed-hi {
      border-color: rgba(239, 68, 68, 0.65);
      background: rgba(127, 29, 29, 0.35);
    }
    .hud-pill.severed-hi .hud-pill-val { color: #fca5a5; }
    .hud-pill.clock .hud-pill-val { color: var(--accent); }
    .class-badge {
      background: rgba(34, 197, 94, 0.14);
      border: 1px solid rgba(34, 197, 94, 0.45);
      color: #86efac;
      font-family: var(--mono);
      font-size: 10.5px;
      font-weight: 800;
      padding: 5px 8px;
      border-radius: 5px;
      letter-spacing: 0.4px;
    }

    /* Main 3-Column Workspace */
    .workspace {
      flex: 1;
      min-height: 0;
      display: grid;
      grid-template-columns: 300px 1fr 340px;
      overflow: hidden;
    }
    .panel {
      background: var(--bg-1);
      display: flex;
      flex-direction: column;
      min-height: 0;
      overflow-y: auto;
      scrollbar-width: thin;
      scrollbar-color: var(--border-hi) var(--bg-1);
    }
    .panel-left { border-right: 1px solid var(--border); padding: 10px 11px; gap: 10px; }
    .panel-right { border-left: 1px solid var(--border); padding: 10px 11px; gap: 10px; }

    .sec-card {
      background: var(--bg-2);
      border: 1px solid var(--border);
      border-radius: 7px;
      padding: 8px 9px;
      flex-shrink: 0;
    }
    .sec-hdr {
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 10.5px;
      font-weight: 800;
      letter-spacing: 0.55px;
      text-transform: uppercase;
      color: var(--accent);
      margin-bottom: 7px;
    }
    .sec-hdr .hint {
      font-size: 10px;
      font-weight: 600;
      color: var(--text-2);
      text-transform: none;
      letter-spacing: 0;
    }

    /* Mode Segmented Buttons */
    .mode-grid {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 4px;
    }
    .mode-btn {
      background: var(--bg-1);
      border: 1px solid var(--border);
      color: var(--text-1);
      border-radius: 5px;
      padding: 6px 4px;
      font-size: 10.5px;
      font-weight: 700;
      cursor: pointer;
      text-align: center;
      transition: all 0.14s ease;
    }
    .mode-btn:hover { border-color: var(--border-hi); color: var(--text-0); }
    .mode-btn.active {
      background: rgba(56, 189, 248, 0.16);
      border-color: var(--accent);
      color: #e0f2fe;
      box-shadow: 0 0 0 1px rgba(56, 189, 248, 0.25) inset;
    }

    /* Family Pills */
    .fam-list { display: flex; flex-direction: column; gap: 5px; }
    .fam-btn {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 7px;
      width: 100%;
      background: var(--bg-1);
      border: 1px solid var(--border);
      border-radius: 5px;
      padding: 5px 8px;
      cursor: pointer;
      color: var(--text-0);
      font-size: 11.5px;
      text-align: left;
      transition: all 0.14s ease;
    }
    .fam-btn:hover { border-color: var(--border-hi); }
    .fam-btn.off { opacity: 0.42; background: #090f1a; }
    .fam-left { display: flex; align-items: center; gap: 7px; min-width: 0; }
    .fam-swatch {
      width: 10px;
      height: 10px;
      border-radius: 3px;
      flex-shrink: 0;
      box-shadow: 0 0 6px currentColor;
    }
    .fam-name { font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .fam-meta { font-family: var(--mono); font-size: 10.5px; color: var(--text-2); flex-shrink: 0; }

    /* Hub Filter Chips */
    .hub-grid {
      display: flex;
      flex-wrap: wrap;
      gap: 4px;
    }
    .hub-chip {
      background: var(--bg-1);
      border: 1px solid var(--border);
      color: var(--text-1);
      border-radius: 5px;
      padding: 4px 7px;
      font-size: 10.5px;
      font-weight: 700;
      cursor: pointer;
      transition: all 0.12s ease;
    }
    .hub-chip:hover { border-color: var(--border-hi); color: var(--text-0); }
    .hub-chip.active {
      background: rgba(245, 158, 11, 0.16);
      border-color: var(--amber);
      color: #fef3c7;
    }

    /* Layer Checkboxes */
    .layer-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 5px;
    }
    .layer-toggle {
      display: flex;
      align-items: center;
      gap: 6px;
      background: var(--bg-1);
      border: 1px solid var(--border);
      border-radius: 5px;
      padding: 4px 7px;
      font-size: 10.8px;
      color: var(--text-1);
      cursor: pointer;
      user-select: none;
    }
    .layer-toggle input { accent-color: var(--accent); margin: 0; cursor: pointer; }
    .layer-toggle:hover { border-color: var(--border-hi); color: var(--text-0); }

    /* Chokepoint Denial List */
    .btn-mini {
      background: rgba(239, 68, 68, 0.14);
      border: 1px solid rgba(239, 68, 68, 0.45);
      color: #fca5a5;
      border-radius: 4px;
      padding: 2px 7px;
      font-size: 10px;
      font-weight: 700;
      cursor: pointer;
    }
    .btn-mini:hover { background: rgba(239, 68, 68, 0.28); color: #ffffff; }
    .btn-mini.neutral {
      background: var(--bg-3);
      border-color: var(--border-hi);
      color: var(--text-1);
    }
    .cp-list {
      display: flex;
      flex-direction: column;
      gap: 4px;
      max-height: 255px;
      overflow-y: auto;
      padding-right: 2px;
    }
    .cp-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      background: var(--bg-1);
      border: 1px solid var(--border);
      border-radius: 5px;
      padding: 5px 7px;
      cursor: pointer;
      transition: all 0.12s ease;
    }
    .cp-row:hover { border-color: var(--border-hi); background: #132036; }
    .cp-row.denied {
      background: rgba(127, 29, 29, 0.35);
      border-color: rgba(239, 68, 68, 0.72);
    }
    .cp-row-left { display: flex; align-items: center; gap: 6px; min-width: 0; }
    .cp-badge {
      font-family: var(--mono);
      font-size: 9.5px;
      font-weight: 800;
      padding: 1px 5px;
      border-radius: 3px;
      flex-shrink: 0;
    }
    .cp-badge.open { background: rgba(34, 197, 94, 0.16); color: #86efac; border: 1px solid rgba(34, 197, 94, 0.4); }
    .cp-badge.denied { background: rgba(239, 68, 68, 0.25); color: #fecaca; border: 1px solid rgba(239, 68, 68, 0.7); }
    .cp-title { font-size: 11.2px; font-weight: 700; color: var(--text-0); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .cp-sub { font-family: var(--mono); font-size: 9.8px; color: var(--text-2); }
    .cp-pct { font-family: var(--mono); font-size: 11px; font-weight: 800; color: var(--amber); flex-shrink: 0; }
    .cp-row.denied .cp-pct { color: #fca5a5; }

    /* Center Map Stage */
    .map-stage {
      background: var(--bg-0);
      display: flex;
      flex-direction: column;
      min-width: 0;
      min-height: 0;
      position: relative;
      overflow: hidden;
    }
    .impact-bar {
      min-height: 34px;
      flex-shrink: 0;
      background: rgba(15, 23, 42, 0.92);
      border-bottom: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 4px 12px;
      gap: 10px;
      font-size: 11.5px;
    }
    .impact-metrics {
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }
    .impact-chip { font-family: var(--mono); font-weight: 700; color: var(--text-1); }
    .impact-chip strong { color: var(--text-0); }
    .impact-chip.warn strong { color: #fca5a5; }
    .impact-chip.good strong { color: #86efac; }
    .impact-bypass { color: var(--text-2); font-size: 11px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 440px; }
    .impact-bypass strong { color: #fde68a; }

    .svg-wrap {
      flex: 1;
      min-height: 0;
      width: 100%;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 6px 8px;
      overflow: hidden;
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
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.55);
    }

    /* Playback Footer */
    .playback-bar {
      height: 50px;
      flex-shrink: 0;
      background: rgba(11, 18, 32, 0.96);
      border-top: 1px solid var(--border);
      display: flex;
      align-items: center;
      padding: 0 12px;
      gap: 10px;
    }
    .play-btn {
      background: rgba(56, 189, 248, 0.16);
      border: 1px solid var(--accent);
      color: #e0f2fe;
      border-radius: 5px;
      padding: 5px 11px;
      font-size: 11.5px;
      font-weight: 800;
      cursor: pointer;
      white-space: nowrap;
    }
    .play-btn:hover { background: rgba(56, 189, 248, 0.28); }
    .play-btn.playing { background: rgba(239, 68, 68, 0.22); border-color: var(--crimson); color: #fecaca; }
    .speed-btn {
      background: var(--bg-2);
      border: 1px solid var(--border);
      color: var(--text-1);
      border-radius: 5px;
      padding: 5px 8px;
      font-family: var(--mono);
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
    }
    .speed-btn.active { border-color: var(--accent); color: var(--accent); }
    .slider-wrap {
      flex: 1;
      display: flex;
      align-items: center;
      gap: 8px;
      min-width: 160px;
    }
    #timeSlider {
      flex: 1;
      accent-color: var(--accent);
      cursor: pointer;
      height: 6px;
    }
    .time-readout {
      font-family: var(--mono);
      font-size: 12.5px;
      font-weight: 800;
      color: var(--accent);
      min-width: 72px;
      text-align: right;
    }
    .preset-jumps {
      display: flex;
      align-items: center;
      gap: 4px;
    }
    .jump-btn {
      background: var(--bg-2);
      border: 1px solid var(--border);
      color: var(--text-2);
      border-radius: 4px;
      padding: 3px 6px;
      font-family: var(--mono);
      font-size: 10px;
      font-weight: 700;
      cursor: pointer;
    }
    .jump-btn:hover { border-color: var(--border-hi); color: var(--text-0); }

    /* Right Inspector & Route List */
    .insp-title { font-size: 13px; font-weight: 800; color: var(--text-0); margin-bottom: 4px; }
    .insp-badges { display: flex; flex-wrap: wrap; gap: 5px; margin-bottom: 7px; }
    .tag-pill {
      font-family: var(--mono);
      font-size: 10px;
      font-weight: 800;
      padding: 2px 6px;
      border-radius: 4px;
      border: 1px solid var(--border-hi);
      background: var(--bg-1);
      color: var(--text-1);
    }
    .kpi-grid-4 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 5px;
      margin-bottom: 7px;
    }
    .kpi-box {
      background: var(--bg-1);
      border: 1px solid var(--border);
      border-radius: 5px;
      padding: 5px 7px;
    }
    .kpi-box-lbl { font-size: 9.5px; text-transform: uppercase; color: var(--text-2); font-weight: 700; }
    .kpi-box-val { font-family: var(--mono); font-size: 12.5px; font-weight: 800; color: var(--text-0); margin-top: 1px; }
    .insp-note {
      background: rgba(15, 23, 42, 0.85);
      border: 1px solid var(--border);
      border-left: 3px solid var(--accent);
      border-radius: 4px;
      padding: 6px 8px;
      font-size: 11.2px;
      color: var(--text-1);
      line-height: 1.38;
    }
    .insp-list {
      margin: 5px 0 0 0;
      padding-left: 15px;
      color: var(--text-1);
      font-size: 11px;
    }
    .insp-list li { margin-bottom: 4px; }
    .insp-list strong { color: var(--text-0); }

    /* Family Survival Bars */
    .surv-row {
      display: grid;
      grid-template-columns: 110px 1fr 56px;
      align-items: center;
      gap: 6px;
      margin-bottom: 5px;
      font-size: 10.8px;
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
      max-height: 290px;
      overflow-y: auto;
      padding-right: 2px;
    }
    .route-item {
      background: var(--bg-1);
      border: 1px solid var(--border);
      border-left: 3px solid var(--crimson);
      border-radius: 5px;
      padding: 5px 7px;
      cursor: pointer;
      transition: all 0.12s ease;
    }
    .route-item:hover { border-color: var(--border-hi); background: #132036; }
    .route-item.selected {
      background: rgba(56, 189, 248, 0.14);
      border-color: var(--accent);
    }
    .route-item.severed { opacity: 0.45; }
    .route-item-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 6px;
      font-size: 11px;
      font-weight: 700;
      color: var(--text-0);
    }
    .route-item-bot {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-family: var(--mono);
      font-size: 9.7px;
      color: var(--text-2);
      margin-top: 2px;
    }
    .route-item-bot > span:first-child {
      white-space: nowrap;
      flex-shrink: 0;
    }
    .route-item-bot > span:last-child {
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      text-align: right;
    }

    /* SVG Interactive Styling */
    .route-hit { cursor: pointer; fill: none; stroke: transparent; stroke-width: 11; }
    .cp-node { cursor: pointer; }
    .cp-node:hover .cp-ring { stroke-width: 3.4; }
    .svg-label-halo {
      paint-order: stroke;
      stroke: #060b14;
      stroke-width: 3.6px;
      stroke-linejoin: round;
    }
    @keyframes pulseTip {
      0% { opacity: 0.95; }
      50% { opacity: 0.42; }
      100% { opacity: 0.95; }
    }
    .vanguard-halo { animation: pulseTip 1.4s ease-in-out infinite; }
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
      const MAX_T = Math.max(60, Math.ceil(Number((DATA.meta && DATA.meta.max_t_min) || 90)));

      const DEFAULT_FAM_COLORS = {
        TRACKED_FAST: "#ef4444",
        WHEELED_APC: "#f59e0b",
        CATK_COVERED: "#ec4899",
        RECON_WADI: "#a855f7",
        LATERAL_HINGE: "#14b8a6"
      };

      const familyById = {};
      (DATA.families || []).forEach((f) => {
        familyById[f.id] = Object.assign({ color: DEFAULT_FAM_COLORS[f.id] || "#ef4444" }, f);
      });
      Object.keys(DEFAULT_FAM_COLORS).forEach((fid) => {
        if (!familyById[fid]) {
          familyById[fid] = { id: fid, label: fid, short: fid, color: DEFAULT_FAM_COLORS[fid], slope_cap_deg: 25 };
        }
      });

      const hubById = {};
      (DATA.origin_hubs || []).forEach((h) => { hubById[h.id] = h; });

      const cpById = {};
      (DATA.chokepoints || []).forEach((c) => { cpById[c.id] = c; });

      const allRoutes = DATA.routes || [];
      const sortedChokepoints = (DATA.chokepoints || []).slice().sort((a, b) => (b.route_pct || 0) - (a.route_pct || 0));

      const state = {
        renderMode: "root",            // "root" | "routes" | "cutoff"
        activeFamilies: new Set((DATA.families || []).map((f) => f.id)),
        originFilter: "ALL",
        layers: {
          relief: true,
          trunks: true,
          isochrones: true,
          chokepoints: true,
          landmarks: true
        },
        deniedCps: new Set(),
        selectedRouteId: null,
        selectedCpId: null,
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
          .replace(/\bdeg\b/g, "°")
          .replace(/(\d)\s+°/g, "$1°");
      }

      function isFamilyVisibleInMode(famId) {
        if (!state.activeFamilies.has(famId)) return false;
        if (state.renderMode === "cutoff") {
          return famId === "TRACKED_FAST" || famId === "WHEELED_APC";
        }
        return true;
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

      function sliceRouteAtTime(r, tLimit) {
        const pts = r.pts_xyt || [];
        if (pts.length === 0) return { svgPts: [], tip: null, done: true };
        if (tLimit >= MAX_T - 0.05 || tLimit >= Number(pts[pts.length - 1][2])) {
          const allSvg = pts.map((p) => utmToSvg(p[0], p[1]));
          return { svgPts: allSvg, tip: allSvg[allSvg.length - 1], done: true };
        }
        const out = [];
        for (let i = 0; i < pts.length; i++) {
          const p = pts[i];
          const ptT = Number(p[2]);
          if (ptT <= tLimit) {
            out.push(utmToSvg(p[0], p[1]));
          } else {
            if (i === 0) return { svgPts: [], tip: null, done: false };
            const prev = pts[i - 1];
            const t0 = Number(prev[2]);
            const dt = Math.max(1e-4, ptT - t0);
            const frac = Math.max(0, Math.min(1, (tLimit - t0) / dt));
            const ix = Number(prev[0]) + (Number(p[0]) - Number(prev[0])) * frac;
            const iy = Number(prev[1]) + (Number(p[1]) - Number(prev[1])) * frac;
            const tipPt = utmToSvg(ix, iy);
            out.push(tipPt);
            return { svgPts: out, tip: tipPt, done: false };
          }
        }
        return { svgPts: out, tip: out.length ? out[out.length - 1] : null, done: true };
      }

      function ptsToAttr(svgPts) {
        let s = "";
        for (let i = 0; i < svgPts.length; i++) {
          if (i > 0) s += " ";
          s += svgPts[i][0].toFixed(1) + "," + svgPts[i][1].toFixed(1);
        }
        return s;
      }

      function computeDynamicFlowTrunks(activeSurvivingRoutes) {
        const edgeMap = new Map();
        const tLim = state.currentT;
        for (let ri = 0; ri < activeSurvivingRoutes.length; ri++) {
          const r = activeSurvivingRoutes[ri];
          const pts = r.pts_xyt || [];
          const fam = r.family;
          for (let i = 1; i < pts.length; i++) {
            const p0 = pts[i - 1];
            const p1 = pts[i];
            if (Number(p0[2]) > tLim) break;
            let x1 = Number(p1[0]);
            let y1 = Number(p1[1]);
            const t0 = Number(p0[2]);
            const t1 = Number(p1[2]);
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
                famCounts: {}
              };
              edgeMap.set(key, rec);
            }
            rec.flow += 1;
            rec.famCounts[fam] = (rec.famCounts[fam] || 0) + 1;
          }
        }
        const out = [];
        edgeMap.forEach((rec) => {
          let domFam = "TRACKED_FAST";
          let bestC = -1;
          Object.keys(rec.famCounts).forEach((fk) => {
            if (rec.famCounts[fk] > bestC) {
              bestC = rec.famCounts[fk];
              domFam = fk;
            }
          });
          out.push({ a: rec.a, b: rec.b, flow: rec.flow, family: domFam });
        });
        out.sort((u, v) => u.flow - v.flow);
        return out;
      }

      /* Static Grid + Scalebar + North Arrow */
      function buildMapChrome() {
        const g = document.getElementById("layer-chrome");
        g.innerHTML = "";
        // Subtle 5km UTM ticks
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
          fill: "rgba(6,11,20,0.82)", stroke: "rgba(148,163,184,0.35)", "stroke-width": 1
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

        // Crisp North Arrow (top-right inside map)
        const nx = SVG_W - 28;
        const ny = 34;
        g.appendChild(el("circle", {
          cx: nx, cy: ny, r: 17, fill: "rgba(6,11,20,0.82)",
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

        // Compact Terrain Mask & Interaction Key Strip (top-center inside map)
        const keyTxt = "TERRAIN: Amber 18-25° Tracked-Only · Coral >25° Armor Wall · Cyan Dashed H+15..75m · Click Crown to Deny";
        const kw = 656;
        const kx = (SVG_W - kw) * 0.5;
        g.appendChild(el("rect", {
          x: kx.toFixed(1), y: 20, width: kw, height: 19, rx: 4,
          fill: "rgba(6,11,20,0.82)", stroke: "rgba(148,163,184,0.34)", "stroke-width": 0.9
        }));
        g.appendChild(el("text", {
          x: (SVG_W * 0.5).toFixed(1), y: 32.8, fill: "#e2e8f0", "font-size": 9.8,
          "font-family": "ui-monospace, Menlo, monospace", "font-weight": 700,
          "text-anchor": "middle"
        }, keyTxt));
      }

      /* Render Isochrones */
      function renderIsochrones() {
        const g = document.getElementById("layer-isochrones");
        g.innerHTML = "";
        if (!state.layers.isochrones) return;
        const contours = (DATA.isochrones && DATA.isochrones.contours) || {};
        const colors = { "15": "#38bdf8", "30": "#22d3ee", "45": "#a5f3fc", "60": "#94a3b8", "75": "#64748b" };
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
              "stroke-width": 1.3,
              "stroke-dasharray": "6,4",
              "stroke-opacity": 0.55
            }));
            if (!labelPlaced && spts.length >= 4) {
              const mid = spts[Math.floor(spts.length * 0.35)];
              if (mid[0] > 70 && mid[0] < SVG_W - 70 && mid[1] > 54 && mid[1] < SVG_H - 54) {
                g.appendChild(el("rect", {
                  x: (mid[0] - 21).toFixed(1), y: (mid[1] - 9).toFixed(1),
                  width: 42, height: 15, rx: 3,
                  fill: "rgba(6,11,20,0.82)", stroke: col, "stroke-width": 0.9
                }));
                g.appendChild(el("text", {
                  x: mid[0].toFixed(1), y: (mid[1] + 2).toFixed(1),
                  fill: col, "font-size": 9.5, "font-family": "ui-monospace, Menlo, monospace",
                  "font-weight": 800, "text-anchor": "middle"
                }, "H+" + lvl + "m"));
                labelPlaced = true;
              }
            }
          });
        });
      }

      /* Render Landmarks + Origin Hubs */
      function renderLandmarksAndHubs() {
        const gLm = document.getElementById("layer-landmarks");
        gLm.innerHTML = "";
        if (state.layers.landmarks) {
          const avoidPts = [];
          if (state.layers.chokepoints) {
            (DATA.chokepoints || []).forEach((c) => avoidPts.push(c.xy));
          }
          (DATA.origin_hubs || []).forEach((h) => avoidPts.push(h.xy));
          (DATA.landmarks || []).forEach((lm) => {
            const tooClose = avoidPts.some((ap) => Math.hypot(lm.xy[0] - ap[0], lm.xy[1] - ap[1]) < 1650);
            if (tooClose) return;
            const pt = utmToSvg(lm.xy[0], lm.xy[1]);
            if (pt[0] < 14 || pt[0] > SVG_W - 14 || pt[1] < 44 || pt[1] > SVG_H - 36) return;
            gLm.appendChild(el("circle", {
              cx: pt[0].toFixed(1), cy: pt[1].toFixed(1), r: 2.3,
              fill: "#e2e8f0", stroke: "#060b14", "stroke-width": 1.0, "fill-opacity": 0.90
            }));
            gLm.appendChild(el("text", {
              x: (pt[0] + 5).toFixed(1), y: (pt[1] + 3).toFixed(1),
              fill: "#f1f5f9", "font-size": 9.8, "font-weight": 700,
              "fill-opacity": 0.90, class: "svg-label-halo"
            }, lm.name));
          });
        }

        const gHub = document.getElementById("layer-hubs");
        gHub.innerHTML = "";
        const hubLabelOffsets = {
          HUB_NE: [-8, -22, "end"],
          HUB_EC: [-10, -20, "end"],
          HUB_SE: [-10, -20, "end"],
          HUB_HINGE: [-14, -18, "end"]
        };
        (DATA.origin_hubs || []).forEach((hub) => {
          const pt = utmToSvg(hub.xy[0], hub.xy[1]);
          const active = state.originFilter === "ALL" || state.originFilter === hub.id;
          const grp = el("g", { opacity: active ? 1.0 : 0.3, style: "cursor:pointer;" });
          grp.addEventListener("click", () => {
            state.originFilter = (state.originFilter === hub.id) ? "ALL" : hub.id;
            renderAll();
          });
          const d = 10;
          const pts = `${pt[0]},${pt[1] - d} ${pt[0] + d},${pt[1]} ${pt[0]},${pt[1] + d} ${pt[0] - d},${pt[1]}`;
          grp.appendChild(el("polygon", {
            points: pts, fill: "#991b1b", stroke: "#fecaca", "stroke-width": 2.2
          }));
          grp.appendChild(el("circle", { cx: pt[0], cy: pt[1], r: 3.1, fill: "#ffffff" }));
          const off = hubLabelOffsets[hub.id] || [-10, -18, "end"];
          const txt = "ORIGIN: " + (hub.short || hub.name);
          const pw = Math.max(92, txt.length * 5.8 + 12);
          const ph = 16;
          const px = Math.max(8, Math.min(SVG_W - pw - 8, off[2] === "end" ? (pt[0] + off[0] - pw) : (pt[0] + off[0])));
          const py = Math.max(44, Math.min(SVG_H - ph - 38, pt[1] + off[1] - ph * 0.5));
          grp.appendChild(el("rect", {
            x: px.toFixed(1), y: py.toFixed(1), width: pw.toFixed(1), height: ph, rx: 3,
            fill: "rgba(127,29,29,0.92)", stroke: "#fca5a5", "stroke-width": 1.0
          }));
          grp.appendChild(el("text", {
            x: (px + pw * 0.5).toFixed(1), y: (py + 11.2).toFixed(1),
            fill: "#fff1f2", "font-size": 9.3, "font-family": "ui-monospace, Menlo, monospace",
            "font-weight": 800, "text-anchor": "middle"
          }, txt));
          gHub.appendChild(grp);
        });
      }

      /* Render Wheeled vs Tracked Cutoff Insights (shares placedBoxes with chokepoints -> zero overlaps!) */
      function renderCutoffInsights(sharedPlaced) {
        const g = document.getElementById("layer-cutoffs");
        g.innerHTML = "";
        if (state.renderMode !== "cutoff") return;
        const placed = Array.isArray(sharedPlaced) ? sharedPlaced.slice() : [];
        (DATA.wheeled_cutoff_insights || []).forEach((ci, idx) => {
          const pt = utmToSvg(ci.xy[0], ci.xy[1]);
          placed.push([pt[0] - 14, pt[1] - 14, pt[0] + 14, pt[1] + 14]);
        });
        (DATA.wheeled_cutoff_insights || []).forEach((ci, idx) => {
          const pt = utmToSvg(ci.xy[0], ci.xy[1]);
          g.appendChild(el("circle", {
            cx: pt[0].toFixed(1), cy: pt[1].toFixed(1), r: 12,
            fill: "rgba(245,158,11,0.28)", stroke: "#fbbf24", "stroke-width": 2.2,
            "stroke-dasharray": "3,2"
          }));
          g.appendChild(el("text", {
            x: pt[0].toFixed(1), y: (pt[1] + 3.5).toFixed(1),
            fill: "#fef3c7", "font-size": 9.5, "font-family": "ui-monospace, Menlo, monospace",
            "font-weight": 900, "text-anchor": "middle", class: "svg-label-halo"
          }, Math.round(ci.max_slope_deg) + "°"));

          const shortName = String(ci.pass_name || "").replace(" (Razish->Miami)", "");
          const lbl = `${shortName} (${Number(ci.max_slope_deg).toFixed(0)}° | +${Number(ci.wheeled_detour_km).toFixed(1)} km BTR)`;
          const bw = Math.max(132, lbl.length * 5.75 + 14);
          const bh = 18;
          const cands = [
            [pt[0] + 18, pt[1] - bh * 0.5],
            [pt[0] - bw - 18, pt[1] - bh * 0.5],
            [pt[0] - bw * 0.5, pt[1] - 36],
            [pt[0] - bw * 0.5, pt[1] + 24],
            [pt[0] + 18, pt[1] + 22],
            [pt[0] - bw - 18, pt[1] + 22],
            [pt[0] + 18, pt[1] - 38],
            [pt[0] - bw - 18, pt[1] - 38],
            [pt[0] + 22, pt[1] + 44],
            [pt[0] - bw - 22, pt[1] - 58],
            [pt[0] - bw * 0.5, pt[1] + 52],
            [pt[0] - bw * 0.5, pt[1] - 62]
          ];
          // Custom uncluttered preferences for tight NTC central/northern passes
          if (idx === 0) cands.unshift([pt[0] + 22, pt[1] + 24]);        // John Wayne Interior Pivot -> SE
          if (idx === 1) cands.unshift([pt[0] - bw - 22, pt[1] - 30]);   // John Wayne Saddle -> NW
          if (idx === 5) cands.unshift([pt[0] + 24, pt[1] - 10]);        // Granite-Razish Bench -> East

          let chosen = null;
          for (let i = 0; i < cands.length; i++) {
            const bx = Math.max(8, Math.min(SVG_W - bw - 8, cands[i][0]));
            const by = Math.max(46, Math.min(SVG_H - bh - 40, cands[i][1]));
            let hit = false;
            for (let j = 0; j < placed.length; j++) {
              const b = placed[j];
              if (bx < b[2] + 5 && bx + bw + 5 > b[0] && by < b[3] + 4 && by + bh + 4 > b[1]) {
                hit = true;
                break;
              }
            }
            if (!hit) {
              chosen = [bx, by];
              break;
            }
          }
          if (!chosen) {
            chosen = [Math.max(8, Math.min(SVG_W - bw - 8, cands[0][0])), Math.max(46, Math.min(SVG_H - bh - 40, cands[0][1]))];
          }
          placed.push([chosen[0], chosen[1], chosen[0] + bw, chosen[1] + bh]);

          const cxBox = chosen[0] + bw * 0.5;
          const cyBox = chosen[1] + bh * 0.5;
          g.appendChild(el("line", {
            x1: pt[0].toFixed(1), y1: pt[1].toFixed(1),
            x2: cxBox.toFixed(1), y2: cyBox.toFixed(1),
            stroke: "#fbbf24", "stroke-width": 1.2, "stroke-dasharray": "2,2", "stroke-opacity": 0.85
          }));
          g.appendChild(el("rect", {
            x: chosen[0].toFixed(1), y: chosen[1].toFixed(1), width: bw.toFixed(1), height: bh, rx: 4,
            fill: "rgba(15,23,42,0.96)", stroke: "#f59e0b", "stroke-width": 1.3
          }));
          g.appendChild(el("text", {
            x: cxBox.toFixed(1), y: (chosen[1] + 12.2).toFixed(1),
            fill: "#fde68a", "font-size": 9.6, "font-family": "ui-monospace, Menlo, monospace",
            "font-weight": 800, "text-anchor": "middle"
          }, lbl));
        });
      }

      /* Render Botanical Root Trunks + Individual Routes + Animated Vanguard Tips */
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

        // 1. Faint pre-aggregated static root skeleton bed (only in Organic Root Tree mode with no denials)
        if (state.layers.trunks && state.renderMode === "root" && state.deniedCps.size === 0 && state.originFilter === "ALL" && state.activeFamilies.size === (DATA.families || []).length) {
          const tLim = state.currentT;
          (DATA.flow_edges || []).forEach((fe) => {
            if (Number(fe.min_t || 0) > tLim) return;
            const spts = (fe.pts || []).map((p) => utmToSvg(p[0], p[1]));
            if (spts.length < 2) return;
            const col = (familyById[fe.family] || {}).color || "#ef4444";
            const w = Math.min(12.0, 1.4 + 1.55 * Math.sqrt(Math.max(1, Number(fe.flow || 1))));
            gTrunks.appendChild(el("polyline", {
              points: ptsToAttr(spts),
              fill: "none",
              stroke: col,
              "stroke-width": (w + 3.2).toFixed(1),
              "stroke-linecap": "round",
              "stroke-linejoin": "round",
              "stroke-opacity": 0.14
            }));
          });
        }

        // 2. Dynamic flow-weighted botanical trunks computed live from surviving active routes
        if (state.layers.trunks && state.renderMode !== "routes") {
          const dynEdges = computeDynamicFlowTrunks(surviving);
          const trunkScale = state.renderMode === "root" ? 1.0 : 0.78;
          dynEdges.forEach((e) => {
            const col = (familyById[e.family] || {}).color || "#ef4444";
            const wCore = Math.min(11.5, (1.1 + 1.55 * Math.sqrt(e.flow)) * trunkScale);
            if (e.flow >= 2) {
              gTrunks.appendChild(el("line", {
                x1: e.a[0].toFixed(1), y1: e.a[1].toFixed(1),
                x2: e.b[0].toFixed(1), y2: e.b[1].toFixed(1),
                stroke: "#020617",
                "stroke-width": (wCore + 3.0).toFixed(1),
                "stroke-linecap": "round",
                "stroke-opacity": 0.65
              }));
              gTrunks.appendChild(el("line", {
                x1: e.a[0].toFixed(1), y1: e.a[1].toFixed(1),
                x2: e.b[0].toFixed(1), y2: e.b[1].toFixed(1),
                stroke: col,
                "stroke-width": (wCore + 4.4).toFixed(1),
                "stroke-linecap": "round",
                "stroke-opacity": 0.20
              }));
            }
            gTrunks.appendChild(el("line", {
              x1: e.a[0].toFixed(1), y1: e.a[1].toFixed(1),
              x2: e.b[0].toFixed(1), y2: e.b[1].toFixed(1),
              stroke: col,
              "stroke-width": wCore.toFixed(1),
              "stroke-linecap": "round",
              "stroke-opacity": e.flow >= 3 ? 0.90 : 0.62
            }));
          });
        }

        // 3. Severed routes rendered cleanly as dim dotted ghosts so surviving bypasses stand out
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
            "stroke-opacity": isSel ? 0.85 : 0.24
          }));
        });

        // 4. Surviving routes (crisp filaments + wide clickable hit-targets)
        const baseOpacity = state.renderMode === "root" ? 0.42 : (state.renderMode === "cutoff" ? 0.82 : 0.84);
        const baseWidth = state.renderMode === "root" ? 1.45 : (state.renderMode === "cutoff" ? 2.4 : 2.1);

        surviving.forEach((r) => {
          const sl = sliceRouteAtTime(r, state.currentT);
          if (sl.svgPts.length < 2) return;
          const col = (familyById[r.family] || {}).color || "#ef4444";
          const isSel = state.selectedRouteId === r.id || state.hoveredRouteId === r.id;
          const dash = r.family === "RECON_WADI" ? "4,3" : (r.family === "LATERAL_HINGE" ? "7,3" : "");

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

          // Wide transparent hit target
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
            renderAll();
          });
          gRoutes.appendChild(hit);

          // Animated vanguard tip when advancing (< full time) or selected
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

      /* Render Interactive Chokepoint Crowns & Bifurcation Forks */
      function renderChokepoints() {
        const g = document.getElementById("layer-chokepoints");
        g.innerHTML = "";
        if (!state.layers.chokepoints) return;

        // Pre-seed placedBoxes with all chokepoint markers + origin hub badges so pills NEVER collide
        const placedBoxes = [];
        sortedChokepoints.forEach((cp) => {
          const p = utmToSvg(cp.xy[0], cp.xy[1]);
          const r = Math.max(8.5, Math.min(16.0, 7.5 + Number(cp.route_pct || 0) * 0.16)) + 3;
          placedBoxes.push([p[0] - r, p[1] - r, p[0] + r, p[1] + r]);
        });
        (DATA.origin_hubs || []).forEach((hub) => {
          const p = utmToSvg(hub.xy[0], hub.xy[1]);
          placedBoxes.push([p[0] - 13, p[1] - 13, p[0] + 13, p[1] + 13]);
          const txt = "ORIGIN: " + (hub.short || hub.name);
          const pw = Math.max(92, txt.length * 5.8 + 12);
          const px = Math.max(8, Math.min(SVG_W - pw - 8, p[0] - 10 - pw));
          const py = Math.max(44, Math.min(SVG_H - 54, p[1] - 28));
          placedBoxes.push([px, py, px + pw, py + 16]);
        });

        function placeLabelBox(cx, cy, w, h, cands) {
          for (let i = 0; i < cands.length; i++) {
            const lx = Math.max(8, Math.min(SVG_W - w - 8, cands[i][0]));
            const ly = Math.max(44, Math.min(SVG_H - h - 38, cands[i][1]));
            let hit = false;
            for (let j = 0; j < placedBoxes.length; j++) {
              const b = placedBoxes[j];
              if (lx < b[2] + 4 && lx + w + 4 > b[0] && ly < b[3] + 3 && ly + h + 3 > b[1]) {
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
          const fy = Math.max(44, Math.min(SVG_H - h - 38, cands[0][1]));
          placedBoxes.push([fx, fy, fx + w, fy + h]);
          return [fx, fy];
        }

        // Preferred uncluttered quadrants per Fort Irwin pass
        const prefDir = {
          CP_RAZISH: "TR",
          CP_SIBERIA: "BR",
          CP_GRANITE: "TL",
          CP_WHALE: "BL",
          CP_BITTER: "TR",
          CP_CRASH: "BR",
          CP_JOHN_WAYNE: "BL",
          CP_IRON: "BR",
          CP_3CORNERS: "TL",
          CP_ALVORD: "R"
        };

        sortedChokepoints.forEach((cp) => {
          const pt = utmToSvg(cp.xy[0], cp.xy[1]);
          const denied = state.deniedCps.has(cp.id);
          const selected = state.selectedCpId === cp.id;
          const rOuter = Math.max(8.5, Math.min(16.0, 7.5 + Number(cp.route_pct || 0) * 0.16));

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

          const tagTxt = denied
            ? `✕ ${cp.short || cp.name} [DENIED]`
            : `${cp.short || cp.name} (${Math.round(Number(cp.route_pct || 0))}%)`;
          const lw = Math.max(76, tagTxt.length * 6.0 + 12);
          const lh = 17;
          const candByDir = {
            R:  [pt[0] + rOuter + 7, pt[1] - lh * 0.5],
            L:  [pt[0] - lw - rOuter - 7, pt[1] - lh * 0.5],
            TR: [pt[0] + rOuter + 7, pt[1] - rOuter - lh + 2],
            TL: [pt[0] - lw - rOuter - 7, pt[1] - rOuter - lh + 2],
            BR: [pt[0] + rOuter + 7, pt[1] + rOuter - 2],
            BL: [pt[0] - lw - rOuter - 7, pt[1] + rOuter - 2],
            T:  [pt[0] - lw * 0.5, pt[1] - rOuter - lh - 6],
            B:  [pt[0] - lw * 0.5, pt[1] + rOuter + 6]
          };
          const order = ["R", "L", "TR", "TL", "BR", "BL", "T", "B"];
          const pref = prefDir[cp.id];
          const orderedDirs = pref ? [pref].concat(order.filter((d) => d !== pref)) : order;
          const pos = placeLabelBox(pt[0], pt[1], lw, lh, orderedDirs.map((d) => candByDir[d]));

          // Crisp leader line connecting pill edge to chokepoint crown
          const bxMid = pos[0] + lw * 0.5;
          const byMid = pos[1] + lh * 0.5;
          grp.appendChild(el("line", {
            x1: pt[0].toFixed(1), y1: pt[1].toFixed(1),
            x2: bxMid.toFixed(1), y2: byMid.toFixed(1),
            stroke: denied ? "#ef4444" : (cp.kind === "FORK" ? "#38bdf8" : "#f59e0b"),
            "stroke-width": 1.1, "stroke-opacity": 0.72
          }));

          if (denied) {
            grp.appendChild(el("circle", {
              cx: pt[0].toFixed(1), cy: pt[1].toFixed(1), r: (rOuter + 8).toFixed(1),
              fill: "rgba(239,68,68,0.18)", stroke: "#ef4444", "stroke-width": 1.6,
              "stroke-dasharray": "4,3"
            }));
          }

          grp.appendChild(el("circle", {
            cx: pt[0].toFixed(1), cy: pt[1].toFixed(1), r: rOuter.toFixed(1),
            class: "cp-ring",
            fill: denied ? "rgba(153,27,27,0.94)" : (selected ? "rgba(14,116,144,0.94)" : "rgba(11,18,32,0.92)"),
            stroke: denied ? "#fca5a5" : (cp.kind === "FORK" ? "#38bdf8" : "#fbbf24"),
            "stroke-width": selected ? 3.0 : 2.2
          }));

          if (denied) {
            const d = rOuter * 0.48;
            grp.appendChild(el("line", {
              x1: (pt[0] - d).toFixed(1), y1: (pt[1] - d).toFixed(1),
              x2: (pt[0] + d).toFixed(1), y2: (pt[1] + d).toFixed(1),
              stroke: "#ffffff", "stroke-width": 2.6, "stroke-linecap": "round"
            }));
            grp.appendChild(el("line", {
              x1: (pt[0] - d).toFixed(1), y1: (pt[1] + d).toFixed(1),
              x2: (pt[0] + d).toFixed(1), y2: (pt[1] - d).toFixed(1),
              stroke: "#ffffff", "stroke-width": 2.6, "stroke-linecap": "round"
            }));
          } else {
            grp.appendChild(el("text", {
              x: pt[0].toFixed(1), y: (pt[1] + 3.2).toFixed(1),
              fill: "#f8fafc", "font-size": 9.2, "font-family": "ui-monospace, Menlo, monospace",
              "font-weight": 900, "text-anchor": "middle"
            }, Math.round(Number(cp.route_pct || 0)) + "%"));
          }

          grp.appendChild(el("rect", {
            x: pos[0].toFixed(1), y: pos[1].toFixed(1), width: lw.toFixed(1), height: lh, rx: 3.5,
            fill: denied ? "rgba(127,29,29,0.96)" : "rgba(6,11,20,0.92)",
            stroke: denied ? "#ef4444" : (cp.kind === "FORK" ? "#38bdf8" : "#f59e0b"),
            "stroke-width": 1.15
          }));
          grp.appendChild(el("text", {
            x: (pos[0] + lw * 0.5).toFixed(1), y: (pos[1] + 11.8).toFixed(1),
            fill: denied ? "#fecaca" : "#f8fafc", "font-size": 9.8,
            "font-family": "ui-monospace, Menlo, monospace", "font-weight": 800,
            "text-anchor": "middle"
          }, tagTxt));

          g.appendChild(grp);
        });
        return placedBoxes;
      }

      /* UI Controls + HUD Metrics + Inspector */
      function renderSidebarControls() {
        // Mode buttons
        document.querySelectorAll(".mode-btn").forEach((b) => {
          b.classList.toggle("active", b.dataset.mode === state.renderMode);
        });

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
          btn.innerHTML =
            `<span class="fam-left">` +
            `  <span class="fam-swatch" style="background:${escHtml(f.color)};color:${escHtml(f.color)};"></span>` +
            `  <span class="fam-name">${escHtml(f.short || f.label)}</span>` +
            `</span>` +
            `<span class="fam-meta">&le;${Number(f.slope_cap_deg || 25)}&deg; &middot; ${aliveF}/${totalF}</span>`;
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

        // Chokepoint denial matrix
        const cpEl = document.getElementById("chokepointList");
        cpEl.innerHTML = "";
        sortedChokepoints.forEach((cp) => {
          const denied = state.deniedCps.has(cp.id);
          const row = document.createElement("div");
          row.className = "cp-row" + (denied ? " denied" : "");
          row.dataset.chokepointId = cp.id;
          row.dataset.chokepointName = cp.short || cp.name;
          row.innerHTML =
            `<div class="cp-row-left">` +
            `  <span class="cp-badge ${denied ? "denied" : "open"}">${denied ? "✕ DENIED" : "OPEN"}</span>` +
            `  <div style="min-width:0;">` +
            `    <div class="cp-title">${escHtml(cp.short || cp.name)}</div>` +
            `    <div class="cp-sub">${escHtml(cp.mgrs || "")} &middot; H+${Math.round(Number(cp.earliest_min || 0))}m</div>` +
            `  </div>` +
            `</div>` +
            `<span class="cp-pct">${Number(cp.route_pct || 0).toFixed(0)}%</span>`;
          row.addEventListener("click", () => toggleChokepoint(cp.id));
          cpEl.appendChild(row);
        });
      }

      function renderHudMetrics() {
        const matched = allRoutes.filter(routeMatchesFilter);
        const total = matched.length;
        const surviving = matched.filter((r) => !isRouteSevered(r));
        const sevCount = total - surviving.length;
        const sevPct = total > 0 ? Math.round((100.0 * sevCount) / total) : 0;

        document.getElementById("hudActive").textContent = `${surviving.length} / ${total}`;
        document.getElementById("hudSevered").textContent = `${sevPct}%`;
        document.getElementById("hudDenied").textContent = String(state.deniedCps.size);
        document.getElementById("hudClock").textContent = `H+${Math.round(state.currentT)}m`;
        document.getElementById("pillSevered").classList.toggle("severed-hi", sevCount > 0);

        document.getElementById("impActive").textContent = `${surviving.length} / ${total}`;
        document.getElementById("impSevered").textContent = `${sevPct}% (${sevCount} severed)`;

        // Identify dominant surviving corridor bypasses
        const cpSurvCounts = {};
        surviving.forEach((r) => {
          (r.chokepoints_hit || []).forEach((cid) => {
            if (!state.deniedCps.has(cid)) cpSurvCounts[cid] = (cpSurvCounts[cid] || 0) + 1;
          });
        });
        const topSurv = Object.keys(cpSurvCounts)
          .sort((a, b) => cpSurvCounts[b] - cpSurvCounts[a])
          .slice(0, 3)
          .map((cid) => (cpById[cid] ? (cpById[cid].short || cpById[cid].name) : cid));

        const bypassText = surviving.length === 0
          ? "All visible OPFOR corridors severed!"
          : (topSurv.length > 0 ? topSurv.join(" · ") : "Unconstrained flanks / wadi tendrils");
        document.getElementById("impBypass").textContent = bypassText;
        document.getElementById("btnClearImpact").style.display = state.deniedCps.size > 0 ? "inline-block" : "none";

        // Family survival bars
        const survEl = document.getElementById("familySurvivalBars");
        survEl.innerHTML = "";
        (DATA.families || []).forEach((f) => {
          const fTotal = matched.filter((r) => r.family === f.id).length;
          const fAlive = surviving.filter((r) => r.family === f.id).length;
          const pct = fTotal > 0 ? (100.0 * fAlive) / fTotal : 0;
          const row = document.createElement("div");
          row.className = "surv-row";
          row.innerHTML =
            `<span style="color:#cbd5e1;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escHtml(f.short || f.label)}</span>` +
            `<div class="surv-bar-bg"><div class="surv-bar-fill" style="width:${pct.toFixed(1)}%;background:${escHtml(f.color)};"></div></div>` +
            `<span style="font-family:var(--mono);text-align:right;color:${fAlive < fTotal ? "#fca5a5" : "#94a3b8"};">${fAlive}/${fTotal}</span>`;
          survEl.appendChild(row);
        });
      }

      function renderInspector() {
        const box = document.getElementById("inspectorBody");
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
            box.innerHTML =
              `<div class="insp-title">${escHtml(r.name)}</div>` +
              `<div class="insp-badges">` +
              `  <span class="tag-pill" style="border-color:${escHtml(fam.color)};color:${escHtml(fam.color)};">${escHtml(fam.short || r.family)}</span>` +
              `  <span class="tag-pill">${escHtml(cleanDisplay(r.ecoa_relevance || "Multi-ECOA"))}</span>` +
              `  <span class="tag-pill" style="color:${sev ? "#fca5a5" : "#86efac"};border-color:${sev ? "#ef4444" : "#22c55e"};">${sev ? "SEVERED BY OBSTACLE" : "OPEN CORRIDOR"}</span>` +
              `</div>` +
              `<div class="kpi-grid-4">` +
              `  <div class="kpi-box"><div class="kpi-box-lbl">Length / Transit</div><div class="kpi-box-val">${r.length_km} km &middot; H+${Math.round(r.transit_min)}m</div></div>` +
              `  <div class="kpi-box"><div class="kpi-box-lbl">Max Slope / Road</div><div class="kpi-box-val">${r.max_slope_deg}&deg; &middot; ${Math.round(r.road_pct)}% MSR</div></div>` +
              `  <div class="kpi-box"><div class="kpi-box-lbl">Origin Hub</div><div class="kpi-box-val" style="font-size:11px;">${escHtml(hub.short || r.origin_id)}</div></div>` +
              `  <div class="kpi-box"><div class="kpi-box-lbl">Cover Score</div><div class="kpi-box-val">${Math.round(r.cover_score * 100)}% Wadis</div></div>` +
              `</div>` +
              `<div class="insp-note"><strong>Target:</strong> ${escHtml(r.target_name)}<br/><strong>Chokepoints:</strong> ${escHtml(hitNames.join(" → ") || "None (open flank)")}<br/><strong>S2 Takeaway:</strong> ${escHtml(cleanDisplay(r.tactical_note || ""))}</div>`;
            return;
          }
        }

        if (state.selectedCpId && cpById[state.selectedCpId]) {
          const cp = cpById[state.selectedCpId];
          const denied = state.deniedCps.has(cp.id);
          const kindLabel = cp.kind === "BOTH" ? "CHOKE + FORK" : (cp.kind === "FORK" ? "BIFURCATION FORK" : "CHOKEPOINT");
          box.innerHTML =
            `<div class="insp-title">${escHtml(cp.name)}</div>` +
            `<div class="insp-badges">` +
            `  <span class="tag-pill">${escHtml(cp.mgrs || "")}</span>` +
            `  <span class="tag-pill">${escHtml(kindLabel)}</span>` +
            `  <span class="tag-pill" style="color:${denied ? "#fca5a5" : "#86efac"};border-color:${denied ? "#ef4444" : "#22c55e"};">${denied ? "DENIED / OBSTACLE" : "OPEN"}</span>` +
            `</div>` +
            `<div class="kpi-grid-4">` +
            `  <div class="kpi-box"><div class="kpi-box-lbl">Enemy Routes Hit</div><div class="kpi-box-val">${cp.route_count} (${Number(cp.route_pct).toFixed(1)}%)</div></div>` +
            `  <div class="kpi-box"><div class="kpi-box-lbl">Earliest Arrival</div><div class="kpi-box-val">H+${Math.round(Number(cp.earliest_min || 0))} min</div></div>` +
            `  <div class="kpi-box"><div class="kpi-box-lbl">Tracked / Wheeled</div><div class="kpi-box-val">${cp.tracked || 0} Trk &middot; ${cp.wheeled || 0} Whl</div></div>` +
            `  <div class="kpi-box"><div class="kpi-box-lbl">CATK / Recon / Lat</div><div class="kpi-box-val">${cp.catk || 0} / ${cp.recon || 0} / ${cp.lateral || 0}</div></div>` +
            `</div>` +
            `<div class="insp-note"><strong>S2 Chokepoint Leverage:</strong> ${escHtml(cp.s2_takeaway || "High-leverage pass controlling multi-echelon enemy approaches.")}</div>`;
          return;
        }

        // Default Theater Synthesis
        const top3 = sortedChokepoints.slice(0, 3).map((c) => `<strong>${escHtml(c.short || c.name)}</strong> (${Number(c.route_pct).toFixed(0)}%)`).join(", ");
        const cutoffs = (DATA.wheeled_cutoff_insights || []).slice(0, 2);
        const cutoffHtml = cutoffs.map((c) => `<li><strong>${escHtml(cleanDisplay(c.pass_name))} (${Number(c.max_slope_deg).toFixed(0)}&deg;):</strong> ${escHtml(cleanDisplay(c.note))}</li>`).join("");
        const metaNotes = (DATA.meta && DATA.meta.model_notes)
          ? cleanDisplay(DATA.meta.model_notes)
          : "200m Fort Irwin DEM Dijkstra paths across 5 OPFOR mobility families (≤18° wheeled, ≤25° tracked, ≤28° recon).";
        box.innerHTML =
          `<div class="insp-title">Reading the OPFOR Root System</div>` +
          `<div class="insp-note">Click any <strong>Chokepoint Crown</strong> on the map (or left list) to emplace an obstacle and watch severed routes dim while surviving bypass roots illuminate. Click any <strong>Root Branch</strong> to inspect its terrain &amp; tempo profile.</div>` +
          `<ul class="insp-list">` +
          `  <li><strong>Top Chokepoint Crowns:</strong> ${top3 || "NTC central passes"}</li>` +
          `  <li><strong>Physics Grounding:</strong> ${escHtml(metaNotes)}</li>` +
          `  ${cutoffHtml}` +
          `</ul>`;
      }

      function renderRouteBrowser() {
        const listEl = document.getElementById("routeBrowser");
        listEl.innerHTML = "";
        const matched = allRoutes.filter(routeMatchesFilter);
        matched.sort((a, b) => Number(isRouteSevered(a)) - Number(isRouteSevered(b)) || a.transit_min - b.transit_min);
        document.getElementById("routeCountBadge").textContent = `${matched.length} routes`;
        matched.forEach((r) => {
          const fam = familyById[r.family] || {};
          const sev = isRouteSevered(r);
          const item = document.createElement("div");
          item.className = "route-item" + (state.selectedRouteId === r.id ? " selected" : "") + (sev ? " severed" : "");
          item.style.borderLeftColor = fam.color || "#ef4444";
          item.innerHTML =
            `<div class="route-item-top">` +
            `  <span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${sev ? "✕ " : ""}${escHtml(r.name)}</span>` +
            `  <span style="font-family:var(--mono);font-size:10px;color:${sev ? "#fca5a5" : "#38bdf8"};">H+${Math.round(r.transit_min)}m</span>` +
            `</div>` +
            `<div class="route-item-bot">` +
            `  <span>${escHtml(fam.short || r.family)} &middot; ${r.length_km} km</span>` +
            `  <span>${r.max_slope_deg}&deg; max &middot; ${escHtml(cleanDisplay(r.ecoa_relevance || ""))}</span>` +
            `</div>`;
          item.addEventListener("click", () => {
            state.selectedRouteId = (state.selectedRouteId === r.id) ? null : r.id;
            state.selectedCpId = null;
            renderAll();
          });
          listEl.appendChild(item);
        });
      }

      function renderAll() {
        document.getElementById("baseplateImg").setAttribute("opacity", state.layers.relief ? "0.95" : "0.06");
        renderIsochrones();
        renderRoutesAndTrunks();
        renderLandmarksAndHubs();
        const placedBoxes = renderChokepoints() || [];
        renderCutoffInsights(placedBoxes);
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
        renderAll();
      }

      function resetObstacles() {
        state.deniedCps.clear();
        renderAll();
      }

      function setPlaybackMinute(t) {
        state.currentT = Math.max(0, Math.min(MAX_T, Number(t)));
        document.getElementById("timeSlider").value = String(Math.round(state.currentT));
        document.getElementById("timeReadout").textContent = `H+${Math.round(state.currentT)} min`;
        document.getElementById("hudClock").textContent = `H+${Math.round(state.currentT)}m`;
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
        if (state.currentT >= MAX_T - 0.5) state.currentT = 0;
        state.playing = true;
        state.lastTs = performance.now();
        const btn = document.getElementById("btnPlay");
        btn.textContent = "⏸ Pause";
        btn.classList.add("playing");
        function tick(now) {
          if (!state.playing) return;
          const dtSec = Math.min(0.1, (now - state.lastTs) / 1000.0);
          state.lastTs = now;
          const rateMinPerSec = 9.0 * state.speed;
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

      // Bind static controls
      document.querySelectorAll(".mode-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.renderMode = btn.dataset.mode;
          renderAll();
        });
      });

      ["relief", "trunks", "isochrones", "chokepoints", "landmarks"].forEach((k) => {
        const cb = document.getElementById("chk-" + k);
        if (cb) {
          cb.checked = state.layers[k];
          cb.addEventListener("change", () => {
            state.layers[k] = cb.checked;
            renderAll();
          });
        }
      });

      document.getElementById("btnResetObstacles").addEventListener("click", resetObstacles);
      document.getElementById("btnClearImpact").addEventListener("click", resetObstacles);

      const slider = document.getElementById("timeSlider");
      slider.max = String(MAX_T);
      slider.value = String(MAX_T);
      document.getElementById("timeReadout").textContent = `H+${MAX_T} min`;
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
        if (state.selectedRouteId || state.selectedCpId) {
          state.selectedRouteId = null;
          state.selectedCpId = null;
          renderAll();
        }
      });

      // Optional URL hash deep-link hydration (#mode=cutoff&deny=CP_RAZISH,CP_WHALE&t=35&route=R01)
      function applyHashState() {
        const raw = (window.location.hash || "").replace(/^#/, "");
        if (!raw) return;
        const params = new URLSearchParams(raw);
        const m = params.get("mode");
        if (m === "root" || m === "routes" || m === "cutoff") state.renderMode = m;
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
          state.currentT = Math.max(0, Math.min(MAX_T, Number(tStr)));
          slider.value = String(Math.round(state.currentT));
          document.getElementById("timeReadout").textContent = `H+${Math.round(state.currentT)} min`;
        }
        const rid = params.get("route");
        if (rid && allRoutes.some((r) => r.id === rid)) {
          state.selectedRouteId = rid;
          state.selectedCpId = null;
        }
      }

      // Expose clean programmatic hooks for inspection & QA automation
      window.toggleChokepoint = toggleChokepoint;
      window.resetObstacles = resetObstacles;
      window.setPlaybackMinute = setPlaybackMinute;
      window.setRenderMode = function (mode) {
        state.renderMode = mode;
        renderAll();
      };

      buildMapChrome();
      applyHashState();
      renderAll();
    })();
    """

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
        <div class="hud-pill"><span class="hud-pill-lbl">Active Routes</span><span class="hud-pill-val" id="hudActive">-- / --</span></div>
        <div class="hud-pill" id="pillSevered"><span class="hud-pill-lbl">Severed</span><span class="hud-pill-val" id="hudSevered">0%</span></div>
        <div class="hud-pill"><span class="hud-pill-lbl">Denied Chokes</span><span class="hud-pill-val" id="hudDenied">0</span></div>
        <div class="hud-pill clock"><span class="hud-pill-lbl">Growth Clock</span><span class="hud-pill-val" id="hudClock">H+{int(round(meta['max_t_min']))}m</span></div>
        <div class="class-badge">S2 IPB // UNCLASSIFIED</div>
      </div>
    </header>

    <div class="workspace">
      <aside class="panel panel-left">
        <div class="sec-card">
          <div class="sec-hdr"><span>View Mode</span><span class="hint">3 views</span></div>
          <div class="mode-grid">
            <button class="mode-btn active" data-mode="root">Organic Root</button>
            <button class="mode-btn" data-mode="routes">Routes</button>
            <button class="mode-btn" data-mode="cutoff">18° vs 25°</button>
          </div>
        </div>

        <div class="sec-card">
          <div class="sec-hdr"><span>OPFOR Route Families</span><span class="hint">Toggle</span></div>
          <div class="fam-list" id="familyList"></div>
        </div>

        <div class="sec-card">
          <div class="sec-hdr"><span>Origin Staging Hub</span><span class="hint">Filter</span></div>
          <div class="hub-grid" id="hubList"></div>
        </div>

        <div class="sec-card">
          <div class="sec-hdr"><span>Map Layers</span></div>
          <div class="layer-grid">
            <label class="layer-toggle"><input type="checkbox" id="chk-relief" checked />10m Relief</label>
            <label class="layer-toggle"><input type="checkbox" id="chk-trunks" checked />Flow Trunks</label>
            <label class="layer-toggle"><input type="checkbox" id="chk-isochrones" checked />Isochrones</label>
            <label class="layer-toggle"><input type="checkbox" id="chk-chokepoints" checked />Chokepoints</label>
            <label class="layer-toggle" style="grid-column:span 2;"><input type="checkbox" id="chk-landmarks" checked />Fort Irwin Key Terrain Landmarks</label>
          </div>
        </div>

        <div class="sec-card" style="flex:1;display:flex;flex-direction:column;min-height:180px;">
          <div class="sec-hdr">
            <span>Obstacle / Deny Chokes</span>
            <button class="btn-mini" id="btnResetObstacles">Reset All</button>
          </div>
          <div class="cp-list" id="chokepointList"></div>
        </div>
      </aside>

      <main class="map-stage">
        <div class="impact-bar">
          <div class="impact-metrics">
            <span class="impact-chip good">Active Routes: <strong id="impActive">--</strong></span>
            <span class="impact-chip warn">Severed: <strong id="impSevered">0%</strong></span>
            <span class="impact-bypass">Remaining Red Corridor Bypass: <strong id="impBypass">--</strong></span>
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
            <rect x="0" y="0" width="{SVG_W}" height="{SVG_H}" fill="url(#mapVignette)" pointer-events="none"/>
            <g id="layer-isochrones"></g>
            <g id="layer-trunks"></g>
            <g id="layer-routes"></g>
            <g id="layer-tips"></g>
            <g id="layer-landmarks"></g>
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
            <input type="range" id="timeSlider" min="0" max="{int(round(meta['max_t_min']))}" value="{int(round(meta['max_t_min']))}" step="1" />
            <span class="time-readout" id="timeReadout">H+{int(round(meta['max_t_min']))} min</span>
          </div>
          <div class="preset-jumps">
            <button class="jump-btn" data-t="15">H+15</button>
            <button class="jump-btn" data-t="30">H+30</button>
            <button class="jump-btn" data-t="45">H+45</button>
            <button class="jump-btn" data-t="60">H+60</button>
            <button class="jump-btn" data-t="MAX">Full</button>
          </div>
        </div>
      </main>

      <aside class="panel panel-right">
        <div class="sec-card">
          <div class="sec-hdr"><span>S2 Route &amp; Chokepoint Inspector</span></div>
          <div id="inspectorBody"></div>
        </div>

        <div class="sec-card">
          <div class="sec-hdr"><span>Surviving Routes by Family</span><span class="hint">Live</span></div>
          <div id="familySurvivalBars"></div>
        </div>

        <div class="sec-card" style="flex:1;display:flex;flex-direction:column;min-height:180px;">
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

    # Hygiene self-audit before writing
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
        "flow_edges": len(payload["flow_edges"]),
    }


def main() -> int:
    json_p = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_JSON_PATH
    out_p = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUT_HTML
    res = build_explorer_html(json_p, out_p)
    print(
        f"[OK] Built Zero-CDN Enemy Root Explorer: {res['html_path']} "
        f"({res['bytes'] / 1024:.1f} KB | routes={res['routes']} | chokes={res['chokepoints']} | flow_edges={res['flow_edges']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
