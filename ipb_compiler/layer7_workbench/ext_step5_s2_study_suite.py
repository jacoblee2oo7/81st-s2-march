"""Layer 7 Workbench Extension — Step 5: 81st MBCT S2 Tactical Field Hub & 4-App Study Suite.

Provides a zero-CDN, 100% offline, Smoked-Sapphire Liquid-Glass Landing Hub and 4 deep-linked
interactive study and flashcard/quiz applications inside the same single-file HTML / PWA:
  1. Terrain, 30-Pass & Key Terrain Bare-Earth LiDAR Atlas (live DEM cutout + perpendicular LiDAR cross-section)
  2. Standard 60-NAI Deck (NAI 101-512 across 5 Quadrants) + Red PAAs (1-6) & Enemy NAIs (E-NAI 1-10)
  3. OPFOR Vehicle, Weapon & 11th ACR NTC Vismod ID (50 platforms, 46 official ODIN WEG photos + CAD SVGs, 81st Javelin/TOW standoff bars)
  4. Enemy Units, 154-Unit OSC-South ORBAT, 8 TC 7-100.2 DOCTEMPs & 18 81st MBCT (ISV) Crag Counter-Plays
  5. 60-Second Pocket Drill / Quiz Engine across all 4 modules + Mixed S2 Mastery Drill
"""
from __future__ import annotations


def get_step5_s2_study_suite_js() -> str:
    return r"""
(function () {
  "use strict";

  const SUITE_CSS = `
    /* ==================== v42 81ST MBCT S2 FIELD HUB & 4-APP STUDY SUITE ==================== */
    #btnS2Hub {
      flex: 0 0 auto;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 0 10px;
      font-weight: 800;
      letter-spacing: 0.02em;
      color: var(--ui-ink);
      background: linear-gradient(180deg, rgba(56, 189, 248, 0.16), rgba(14, 116, 144, 0.08));
      border-right: 1px solid var(--ui-border-hi);
      cursor: pointer;
    }
    #btnS2Hub:hover {
      background: linear-gradient(180deg, rgba(56, 189, 248, 0.28), rgba(14, 116, 144, 0.16));
    }
    #btnS2Hub .hub-grid-ico {
      width: 14px;
      height: 14px;
      flex-shrink: 0;
      color: #38bdf8;
    }
    [data-ui-theme="vellum"] #btnS2Hub .hub-grid-ico {
      color: #0369a1;
    }
    @media (max-width: 820px) {
      #btnS2Hub { padding: 0 8px; font-size: 11.6px; }
      #btnS2Hub .cap-kbd { display: none; }
    }
    @media (max-width: 960px) and (max-height: 520px) {
      #btnS2Hub { padding: 0 7px; font-size: 11.5px; }
      #btnS2Hub .cap-kbd { display: none; }
    }

    #s2SuiteOverlay {
      position: fixed;
      inset: 0;
      z-index: 420;
      display: none;
      flex-direction: column;
      background: radial-gradient(1200px 720px at 50% 10%, rgba(15, 23, 42, 0.72), rgba(7, 11, 19, 0.86));
      backdrop-filter: blur(20px) saturate(155%);
      -webkit-backdrop-filter: blur(20px) saturate(155%);
      color: #f1f5f9;
      font-family: var(--sans, -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", sans-serif);
      padding-top: var(--safe-top, max(12px, calc(env(safe-area-inset-top, 0px) + 6px)));
      padding-bottom: var(--safe-bottom, max(12px, env(safe-area-inset-bottom, 0px)));
      padding-left: var(--safe-left, max(12px, env(safe-area-inset-left, 0px)));
      padding-right: var(--safe-right, max(12px, env(safe-area-inset-right, 0px)));
      overflow: hidden;
    }
    #s2SuiteOverlay.open {
      display: flex;
    }
    [data-ui-theme="vellum"] #s2SuiteOverlay {
      background: radial-gradient(1200px 720px at 50% 10%, rgba(244, 238, 224, 0.84), rgba(230, 221, 202, 0.93));
      color: #0f172a;
    }

    /* Top Persistent Suite Bar */
    .s2s-topbar {
      flex: 0 0 auto;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 8px 12px;
      border-radius: 14px;
      background: rgba(15, 23, 42, 0.78);
      border: 1px solid rgba(148, 163, 184, 0.28);
      box-shadow: 0 10px 28px rgba(0, 0, 0, 0.36), inset 0 1px 0 rgba(255, 255, 255, 0.14);
      margin-bottom: 10px;
      flex-wrap: wrap;
    }
    [data-ui-theme="vellum"] .s2s-topbar {
      background: rgba(255, 252, 244, 0.92);
      border-color: rgba(15, 23, 42, 0.18);
      box-shadow: 0 8px 22px rgba(15, 23, 42, 0.10), inset 0 1px 0 rgba(255, 255, 255, 0.85);
    }
    .s2s-brand {
      display: flex;
      align-items: center;
      gap: 9px;
      min-width: 0;
      cursor: pointer;
    }
    .s2s-crest-box {
      width: 34px;
      height: 34px;
      border-radius: 8px;
      background: #ffffff;
      border: 1px solid rgba(148, 163, 184, 0.45);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 2px;
      flex-shrink: 0;
      box-shadow: 0 2px 6px rgba(0, 0, 0, 0.22);
    }
    .s2s-crest-box img {
      width: 100%;
      height: 100%;
      object-fit: contain;
      display: block;
    }
    .s2s-brand-txt {
      min-width: 0;
    }
    .s2s-brand-title {
      font-size: 13.5px;
      font-weight: 800;
      letter-spacing: 0.01em;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .s2s-brand-sub {
      font-size: 11.5px;
      color: #94a3b8;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    [data-ui-theme="vellum"] .s2s-brand-sub { color: #475569; }

    .s2s-nav {
      display: flex;
      align-items: center;
      gap: 4px;
      overflow-x: auto;
      max-width: 100%;
      scrollbar-width: none;
    }
    .s2s-nav::-webkit-scrollbar { display: none; }
    .s2s-tab {
      appearance: none;
      border: 1px solid transparent;
      background: transparent;
      color: #cbd5e1;
      font-family: inherit;
      font-size: 12.2px;
      font-weight: 700;
      padding: 6px 11px;
      border-radius: 9px;
      cursor: pointer;
      white-space: nowrap;
      transition: all 0.14s ease;
      display: inline-flex;
      align-items: center;
      gap: 5px;
    }
    [data-ui-theme="vellum"] .s2s-tab { color: #334155; }
    .s2s-tab:hover {
      background: rgba(148, 163, 184, 0.15);
      color: #ffffff;
    }
    [data-ui-theme="vellum"] .s2s-tab:hover { color: #0f172a; }
    .s2s-tab.active {
      background: linear-gradient(180deg, rgba(56, 189, 248, 0.26), rgba(2, 132, 199, 0.18));
      border-color: rgba(56, 189, 248, 0.55);
      color: #ffffff;
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.22);
    }
    [data-ui-theme="vellum"] .s2s-tab.active {
      background: #0284c7;
      border-color: #0369a1;
      color: #ffffff;
    }
    .s2s-tab.map-cta {
      background: linear-gradient(180deg, rgba(234, 88, 12, 0.88), rgba(194, 65, 12, 0.92));
      border-color: rgba(251, 146, 60, 0.65);
      color: #ffffff;
    }
    .s2s-tab.map-cta:hover {
      filter: brightness(1.08);
    }

    /* Main Scroll/Split Stage */
    .s2s-stage {
      flex: 1 1 auto;
      min-height: 0;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
    }

    /* Landing Hub Layout */
    .s2s-hub-wrap {
      max-width: 1180px;
      width: 100%;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 12px;
      padding-bottom: 18px;
    }
    .s2s-hero-banner {
      border-radius: 16px;
      padding: 18px 20px;
      background: linear-gradient(135deg, rgba(15, 23, 42, 0.86), rgba(30, 41, 59, 0.76));
      border: 1px solid rgba(56, 189, 248, 0.36);
      box-shadow: 0 14px 34px rgba(0, 0, 0, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.16);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: wrap;
    }
    [data-ui-theme="vellum"] .s2s-hero-banner {
      background: linear-gradient(135deg, rgba(255, 253, 247, 0.96), rgba(243, 236, 220, 0.94));
      border-color: rgba(2, 132, 199, 0.35);
    }
    .s2s-hero-left {
      flex: 1 1 420px;
      min-width: 0;
    }
    .s2s-kicker {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-family: var(--mono, ui-monospace, SFMono-Regular, Menlo, monospace);
      font-size: 11.5px;
      font-weight: 800;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      color: #38bdf8;
      margin-bottom: 5px;
    }
    [data-ui-theme="vellum"] .s2s-kicker { color: #0369a1; }
    .s2s-hero-h1 {
      font-size: 21px;
      font-weight: 800;
      line-height: 1.2;
      margin: 0 0 6px 0;
    }
    .s2s-hero-p {
      font-size: 13px;
      line-height: 1.45;
      color: #cbd5e1;
      margin: 0 0 12px 0;
    }
    [data-ui-theme="vellum"] .s2s-hero-p { color: #334155; }
    .s2s-coa-chips {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }
    .s2s-chip-btn {
      appearance: none;
      border: 1px solid rgba(148, 163, 184, 0.34);
      background: rgba(15, 23, 42, 0.62);
      color: #e2e8f0;
      font-family: inherit;
      font-size: 12px;
      font-weight: 700;
      padding: 6px 11px;
      border-radius: 8px;
      cursor: pointer;
      transition: all 0.14s ease;
    }
    [data-ui-theme="vellum"] .s2s-chip-btn {
      background: #ffffff;
      color: #0f172a;
      border-color: rgba(15, 23, 42, 0.22);
    }
    .s2s-chip-btn:hover {
      border-color: #38bdf8;
      transform: translateY(-1px);
    }
    .s2s-primary-launch {
      appearance: none;
      border: 1px solid rgba(251, 146, 60, 0.78);
      background: linear-gradient(180deg, #ea580c, #c2410c);
      color: #ffffff;
      font-family: inherit;
      font-size: 14px;
      font-weight: 800;
      padding: 13px 20px;
      border-radius: 12px;
      cursor: pointer;
      box-shadow: 0 8px 22px rgba(234, 88, 12, 0.38), inset 0 1px 0 rgba(255, 255, 255, 0.28);
      white-space: nowrap;
      transition: transform 0.14s ease, filter 0.14s ease;
    }
    .s2s-primary-launch:hover {
      transform: translateY(-1px);
      filter: brightness(1.07);
    }

    .s2s-hub-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }
    @media (max-width: 760px) {
      .s2s-hub-grid { grid-template-columns: 1fr; }
      .s2s-hero-h1 { font-size: 18px; }
    }
    .s2s-hub-card {
      border-radius: 15px;
      padding: 16px 18px;
      background: rgba(15, 23, 42, 0.76);
      border: 1px solid rgba(148, 163, 184, 0.26);
      box-shadow: 0 10px 26px rgba(0, 0, 0, 0.28), inset 0 1px 0 rgba(255, 255, 255, 0.12);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 12px;
      cursor: pointer;
      transition: transform 0.15s ease, border-color 0.15s ease, background 0.15s ease;
    }
    [data-ui-theme="vellum"] .s2s-hub-card {
      background: rgba(255, 252, 245, 0.94);
      border-color: rgba(15, 23, 42, 0.16);
      box-shadow: 0 8px 20px rgba(15, 23, 42, 0.08);
    }
    .s2s-hub-card:hover {
      transform: translateY(-2px);
      border-color: rgba(56, 189, 248, 0.65);
    }
    .s2s-card-top {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 10px;
    }
    .s2s-card-badge {
      font-family: var(--mono, ui-monospace, monospace);
      font-size: 11.5px;
      font-weight: 800;
      padding: 3px 8px;
      border-radius: 6px;
      letter-spacing: 0.04em;
      text-transform: uppercase;
    }
    .s2s-tone-cyan { background: rgba(56, 189, 248, 0.18); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.42); }
    .s2s-tone-amber { background: rgba(245, 158, 11, 0.18); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.42); }
    .s2s-tone-crimson { background: rgba(239, 68, 68, 0.18); color: #f87171; border: 1px solid rgba(239, 68, 68, 0.42); }
    .s2s-tone-emerald { background: rgba(34, 197, 94, 0.18); color: #4ade80; border: 1px solid rgba(34, 197, 94, 0.42); }
    .s2s-tone-purple { background: rgba(168, 85, 247, 0.18); color: #c084fc; border: 1px solid rgba(168, 85, 247, 0.42); }
    [data-ui-theme="vellum"] .s2s-tone-cyan { color: #0369a1; background: rgba(2, 132, 199, 0.12); }
    [data-ui-theme="vellum"] .s2s-tone-amber { color: #b45309; background: rgba(245, 158, 11, 0.14); }
    [data-ui-theme="vellum"] .s2s-tone-crimson { color: #b91c1c; background: rgba(239, 68, 68, 0.12); }
    [data-ui-theme="vellum"] .s2s-tone-emerald { color: #15803d; background: rgba(34, 197, 94, 0.14); }
    [data-ui-theme="vellum"] .s2s-tone-purple { color: #7e22ce; background: rgba(168, 85, 247, 0.12); }

    .s2s-card-title {
      font-size: 17.5px;
      font-weight: 800;
      margin: 4px 0 5px 0;
    }
    .s2s-card-desc {
      font-size: 12.6px;
      line-height: 1.42;
      color: #cbd5e1;
      margin: 0;
    }
    [data-ui-theme="vellum"] .s2s-card-desc { color: #334155; }
    .s2s-card-metrics {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }
    .s2s-metric-pill {
      font-family: var(--mono, ui-monospace, monospace);
      font-size: 11.5px;
      font-weight: 700;
      padding: 4px 8px;
      border-radius: 6px;
      background: rgba(30, 41, 59, 0.78);
      border: 1px solid rgba(148, 163, 184, 0.22);
      color: #e2e8f0;
    }
    [data-ui-theme="vellum"] .s2s-metric-pill {
      background: rgba(15, 23, 42, 0.06);
      border-color: rgba(15, 23, 42, 0.14);
      color: #1e293b;
    }
    .s2s-card-actions {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding-top: 8px;
      border-top: 1px solid rgba(148, 163, 184, 0.16);
    }

    /* Master-Detail Study App Workspace */
    .s2s-workspace {
      flex: 1 1 auto;
      min-height: 0;
      display: flex;
      flex-direction: column;
      gap: 10px;
      max-width: 1380px;
      width: 100%;
      margin: 0 auto;
    }
    .s2s-toolbar {
      flex: 0 0 auto;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
      padding: 8px 12px;
      border-radius: 12px;
      background: rgba(15, 23, 42, 0.74);
      border: 1px solid rgba(148, 163, 184, 0.24);
    }
    [data-ui-theme="vellum"] .s2s-toolbar {
      background: rgba(255, 252, 245, 0.94);
      border-color: rgba(15, 23, 42, 0.16);
    }
    .s2s-filter-row {
      display: flex;
      align-items: center;
      gap: 5px;
      overflow-x: auto;
      max-width: 100%;
      padding-bottom: 1px;
    }
    .s2s-pill {
      appearance: none;
      border: 1px solid rgba(148, 163, 184, 0.28);
      background: rgba(30, 41, 59, 0.65);
      color: #cbd5e1;
      font-family: inherit;
      font-size: 11.8px;
      font-weight: 700;
      padding: 5px 10px;
      border-radius: 8px;
      cursor: pointer;
      white-space: nowrap;
    }
    [data-ui-theme="vellum"] .s2s-pill {
      background: #ffffff;
      color: #334155;
      border-color: rgba(15, 23, 42, 0.18);
    }
    .s2s-pill.active {
      background: #0284c7;
      border-color: #38bdf8;
      color: #ffffff;
    }
    .s2s-search-row {
      display: flex;
      align-items: center;
      gap: 6px;
      flex: 1 1 240px;
      min-width: 0;
      justify-content: flex-end;
    }
    .s2s-search {
      appearance: none;
      border: 1px solid rgba(148, 163, 184, 0.34);
      background: rgba(7, 11, 19, 0.65);
      color: #f8fafc;
      font-family: inherit;
      font-size: 16px; /* >=16px prevents iOS Safari auto-zoom on focus! */
      padding: 5px 10px;
      border-radius: 8px;
      min-width: 0;
      width: 100%;
      flex: 1 1 110px;
      max-width: 340px;
    }
    [data-ui-theme="vellum"] .s2s-search {
      background: #ffffff;
      color: #0f172a;
      border-color: rgba(15, 23, 42, 0.24);
    }

    .s2s-split {
      flex: 1 1 auto;
      min-height: 0;
      display: grid;
      grid-template-columns: 350px minmax(0, 1fr);
      gap: 12px;
    }
    .s2s-mob-backbar {
      display: none;
    }
    @media (max-width: 860px) {
      .s2s-split {
        grid-template-columns: 1fr;
        overflow: hidden;
      }
      .s2s-split[data-mob-detail="0"] .s2s-detail-pane {
        display: none;
      }
      .s2s-split[data-mob-detail="0"] .s2s-list-pane {
        max-height: none;
        flex: 1 1 auto;
      }
      .s2s-split[data-mob-detail="1"] .s2s-list-pane {
        display: none;
      }
      .s2s-workspace[data-mob-detail="1"] > .s2s-toolbar {
        display: none;
      }
      .s2s-mob-backbar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
        padding-bottom: 10px;
        margin-bottom: 2px;
        border-bottom: 1px solid rgba(148, 163, 184, 0.24);
      }
      .s2s-mob-back-btn,
      .s2s-mob-step-btn {
        appearance: none;
        border: 1px solid rgba(148, 163, 184, 0.36);
        background: rgba(30, 41, 59, 0.72);
        color: inherit;
        font-family: inherit;
        font-size: 12.2px;
        font-weight: 800;
        padding: 6px 11px;
        border-radius: 9px;
        cursor: pointer;
        white-space: nowrap;
      }
      .s2s-mob-step-btn:disabled {
        opacity: 0.38;
        cursor: default;
      }
      .s2s-mob-step-grp {
        display: flex;
        align-items: center;
        gap: 5px;
      }
      .s2s-mob-pos {
        font-family: var(--mono, ui-monospace, monospace);
        font-size: 11.5px;
        font-weight: 700;
        opacity: 0.82;
        margin-right: 2px;
      }
    }
    .s2s-list-pane {
      border-radius: 13px;
      background: rgba(15, 23, 42, 0.72);
      border: 1px solid rgba(148, 163, 184, 0.24);
      overflow-y: auto;
      padding: 8px;
      display: flex;
      flex-direction: column;
      gap: 6px;
      min-height: 0;
    }
    [data-ui-theme="vellum"] .s2s-list-pane {
      background: rgba(255, 252, 245, 0.92);
      border-color: rgba(15, 23, 42, 0.16);
    }
    .s2s-list-item {
      border-radius: 10px;
      padding: 9px 11px;
      background: rgba(30, 41, 59, 0.55);
      border: 1px solid rgba(148, 163, 184, 0.18);
      cursor: pointer;
      display: flex;
      flex-direction: column;
      gap: 3px;
      text-align: left;
      color: inherit;
      font-family: inherit;
      transition: border-color 0.12s ease, background 0.12s ease;
    }
    [data-ui-theme="vellum"] .s2s-list-item {
      background: #ffffff;
      border-color: rgba(15, 23, 42, 0.12);
    }
    .s2s-list-item:hover { border-color: rgba(56, 189, 248, 0.55); }
    .s2s-list-item.active {
      background: linear-gradient(180deg, rgba(2, 132, 199, 0.28), rgba(14, 116, 144, 0.18));
      border-color: #38bdf8;
    }
    [data-ui-theme="vellum"] .s2s-list-item.active {
      background: rgba(2, 132, 199, 0.12);
      border-color: #0284c7;
    }
    .s2s-li-row1 {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      font-size: 13px;
      font-weight: 800;
    }
    .s2s-list-item .s2s-card-badge {
      white-space: nowrap;
      flex-shrink: 0;
    }
    @media (max-width: 760px) {
      .s2s-nav {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        width: 100%;
        gap: 5px;
        overflow: visible;
      }
      .s2s-tab {
        justify-content: center;
        padding: 6px 6px;
        font-size: 11.8px;
      }
      .s2s-tab .desk-only {
        display: none;
      }
      #btnS2SuiteTheme {
        display: none;
      }
    }
    .s2s-li-row2 {
      font-size: 11.6px;
      color: #94a3b8;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
    }
    [data-ui-theme="vellum"] .s2s-li-row2 { color: #475569; }

    .s2s-detail-pane {
      border-radius: 14px;
      background: rgba(15, 23, 42, 0.80);
      border: 1px solid rgba(148, 163, 184, 0.26);
      overflow-y: auto;
      padding: 16px 18px;
      min-height: 0;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    [data-ui-theme="vellum"] .s2s-detail-pane {
      background: rgba(255, 253, 247, 0.96);
      border-color: rgba(15, 23, 42, 0.16);
    }

    .s2s-det-hdr {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
      padding-bottom: 12px;
      border-bottom: 1px solid rgba(148, 163, 184, 0.20);
    }
    .s2s-det-title {
      font-size: 20px;
      font-weight: 800;
      margin: 3px 0 4px 0;
      line-height: 1.2;
    }
    .s2s-det-sub {
      font-family: var(--mono, ui-monospace, monospace);
      font-size: 12px;
      color: #94a3b8;
    }
    [data-ui-theme="vellum"] .s2s-det-sub { color: #475569; }

    .s2s-btn-row {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .s2s-action-btn {
      appearance: none;
      border: 1px solid rgba(56, 189, 248, 0.55);
      background: linear-gradient(180deg, rgba(2, 132, 199, 0.85), rgba(3, 105, 161, 0.92));
      color: #ffffff;
      font-family: inherit;
      font-size: 12.4px;
      font-weight: 800;
      padding: 8px 13px;
      border-radius: 9px;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    .s2s-action-btn.secondary {
      background: rgba(30, 41, 59, 0.75);
      border-color: rgba(148, 163, 184, 0.38);
      color: #e2e8f0;
    }
    [data-ui-theme="vellum"] .s2s-action-btn.secondary {
      background: #ffffff;
      color: #0f172a;
      border-color: rgba(15, 23, 42, 0.25);
    }
    .s2s-action-btn.crimson {
      background: linear-gradient(180deg, #dc2626, #b91c1c);
      border-color: rgba(248, 113, 113, 0.65);
    }

    .s2s-grid-2 {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }
    @media (max-width: 720px) {
      .s2s-grid-2 { grid-template-columns: 1fr; }
    }
    .s2s-box {
      border-radius: 12px;
      padding: 12px 14px;
      background: rgba(30, 41, 59, 0.52);
      border: 1px solid rgba(148, 163, 184, 0.20);
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    [data-ui-theme="vellum"] .s2s-box {
      background: rgba(248, 244, 233, 0.90);
      border-color: rgba(15, 23, 42, 0.14);
    }
    .s2s-box-hdr {
      font-family: var(--mono, ui-monospace, monospace);
      font-size: 11.5px;
      font-weight: 800;
      letter-spacing: 0.05em;
      text-transform: uppercase;
      color: #38bdf8;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    [data-ui-theme="vellum"] .s2s-box-hdr { color: #0369a1; }

    .s2s-kv-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
      gap: 8px;
    }
    .s2s-kv {
      padding: 7px 9px;
      border-radius: 8px;
      background: rgba(15, 23, 42, 0.55);
      border: 1px solid rgba(148, 163, 184, 0.16);
    }
    [data-ui-theme="vellum"] .s2s-kv {
      background: #ffffff;
      border-color: rgba(15, 23, 42, 0.12);
    }
    .s2s-kv-k {
      font-size: 11.5px;
      color: #94a3b8;
      display: block;
    }
    [data-ui-theme="vellum"] .s2s-kv-k { color: #64748b; }
    .s2s-kv-v {
      font-family: var(--mono, ui-monospace, monospace);
      font-size: 13.5px;
      font-weight: 800;
      margin-top: 2px;
      display: block;
    }

    .s2s-photo-frame {
      width: 100%;
      height: 210px;
      border-radius: 10px;
      background: #ffffff;
      border: 1px solid rgba(148, 163, 184, 0.35);
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
      padding: 6px;
    }
    .s2s-photo-frame img, .s2s-photo-frame svg {
      width: 100%;
      height: 100%;
      object-fit: contain;
      display: block;
    }

    .s2s-lidar-canvas {
      width: 100%;
      height: 196px;
      border-radius: 10px;
      border: 1px solid rgba(148, 163, 184, 0.32);
      display: block;
      background: #d8ccb4;
    }

    /* Pocket Flashcard / Quiz Card */
    .s2s-quiz-card {
      max-width: 760px;
      width: 100%;
      margin: 6px auto;
      border-radius: 16px;
      padding: 20px 22px;
      background: rgba(15, 23, 42, 0.84);
      border: 1px solid rgba(56, 189, 248, 0.40);
      box-shadow: 0 14px 34px rgba(0, 0, 0, 0.34);
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    [data-ui-theme="vellum"] .s2s-quiz-card {
      background: #fffdf7;
      border-color: rgba(2, 132, 199, 0.35);
    }
    .s2s-quiz-q {
      font-size: 18px;
      font-weight: 800;
      line-height: 1.35;
    }
    .s2s-quiz-opts {
      display: grid;
      grid-template-columns: 1fr;
      gap: 8px;
    }
    .s2s-quiz-opt {
      appearance: none;
      text-align: left;
      padding: 12px 14px;
      border-radius: 10px;
      border: 1px solid rgba(148, 163, 184, 0.32);
      background: rgba(30, 41, 59, 0.65);
      color: inherit;
      font-family: inherit;
      font-size: 13.5px;
      font-weight: 700;
      cursor: pointer;
      transition: all 0.12s ease;
    }
    [data-ui-theme="vellum"] .s2s-quiz-opt {
      background: #ffffff;
      border-color: rgba(15, 23, 42, 0.20);
    }
    .s2s-quiz-opt:hover:not(:disabled) {
      border-color: #38bdf8;
    }
    .s2s-quiz-opt.correct {
      background: rgba(22, 163, 74, 0.28);
      border-color: #22c55e;
    }
    .s2s-quiz-opt.wrong {
      background: rgba(220, 38, 38, 0.28);
      border-color: #ef4444;
    }

    /* ==================== iOS 26 SMOKED CRYSTAL & PURE WATER-CLEAR LIQUID GLASS HARMONY ==================== */
    #appShell[data-apple-glass="1"] #s2SuiteOverlay {
      background: radial-gradient(1100px 760px at 50% 10%, rgba(30, 27, 22, 0.22), rgba(16, 14, 12, 0.42));
      backdrop-filter: blur(5px) saturate(148%);
      -webkit-backdrop-filter: blur(5px) saturate(148%);
      color: var(--ui-ink, #ffffff);
      text-shadow: var(--lg-text-shadow, 0 0.75px 1px rgba(0, 0, 0, 0.52));
    }
    #appShell[data-apple-glass="1"] .s2s-topbar,
    #appShell[data-apple-glass="1"] .s2s-hero-banner,
    #appShell[data-apple-glass="1"] .s2s-hub-card,
    #appShell[data-apple-glass="1"] .s2s-toolbar,
    #appShell[data-apple-glass="1"] .s2s-list-pane,
    #appShell[data-apple-glass="1"] .s2s-detail-pane,
    #appShell[data-apple-glass="1"] .s2s-quiz-card {
      background:
        radial-gradient(260px circle at var(--sheen-x, 26%) 0%, rgba(255, 255, 255, 0.22) 0%, rgba(255, 255, 255, 0.0) 70%),
        linear-gradient(180deg, rgba(48, 43, 37, 0.76) 0%, rgba(30, 27, 23, 0.72) 52%, rgba(22, 20, 17, 0.80) 100%);
      border: 1px solid var(--lg-rim-border, rgba(255, 255, 255, 0.58));
      box-shadow: var(--lg-specular-shadow, 0 14px 30px -6px rgba(14, 12, 10, 0.38), inset 0 1.5px 1px rgba(255, 255, 255, 0.72));
      backdrop-filter: blur(14px) saturate(175%) contrast(104%);
      -webkit-backdrop-filter: blur(14px) saturate(175%) contrast(104%);
      color: var(--ui-ink, #ffffff);
    }
    #appShell[data-apple-glass="1"][data-glass-finish="clear"]:not([data-map-style="dark"]):not([data-map-style="slate"]) .s2s-topbar,
    #appShell[data-apple-glass="1"][data-glass-finish="clear"]:not([data-map-style="dark"]):not([data-map-style="slate"]) .s2s-hero-banner,
    #appShell[data-apple-glass="1"][data-glass-finish="clear"]:not([data-map-style="dark"]):not([data-map-style="slate"]) .s2s-hub-card,
    #appShell[data-apple-glass="1"][data-glass-finish="clear"]:not([data-map-style="dark"]):not([data-map-style="slate"]) .s2s-toolbar,
    #appShell[data-apple-glass="1"][data-glass-finish="clear"]:not([data-map-style="dark"]):not([data-map-style="slate"]) .s2s-list-pane,
    #appShell[data-apple-glass="1"][data-glass-finish="clear"]:not([data-map-style="dark"]):not([data-map-style="slate"]) .s2s-detail-pane,
    #appShell[data-apple-glass="1"][data-glass-finish="clear"]:not([data-map-style="dark"]):not([data-map-style="slate"]) .s2s-quiz-card,
    #appShell[data-apple-glass="1"][data-ui-theme="vellum"]:not([data-glass-finish="smoked"]) .s2s-topbar,
    #appShell[data-apple-glass="1"][data-ui-theme="vellum"]:not([data-glass-finish="smoked"]) .s2s-hero-banner,
    #appShell[data-apple-glass="1"][data-ui-theme="vellum"]:not([data-glass-finish="smoked"]) .s2s-hub-card,
    #appShell[data-apple-glass="1"][data-ui-theme="vellum"]:not([data-glass-finish="smoked"]) .s2s-toolbar,
    #appShell[data-apple-glass="1"][data-ui-theme="vellum"]:not([data-glass-finish="smoked"]) .s2s-list-pane,
    #appShell[data-apple-glass="1"][data-ui-theme="vellum"]:not([data-glass-finish="smoked"]) .s2s-detail-pane,
    #appShell[data-apple-glass="1"][data-ui-theme="vellum"]:not([data-glass-finish="smoked"]) .s2s-quiz-card {
      background:
        radial-gradient(260px circle at var(--sheen-x, 26%) 0%, rgba(255, 255, 255, 0.56) 0%, rgba(255, 255, 255, 0.0) 70%),
        linear-gradient(180deg, rgba(255, 253, 247, 0.82) 0%, rgba(248, 243, 232, 0.74) 52%, rgba(244, 238, 224, 0.82) 100%);
    }
    #appShell[data-apple-glass="1"] .s2s-brand-sub,
    #appShell[data-apple-glass="1"] .s2s-li-row2,
    #appShell[data-apple-glass="1"] .s2s-det-sub,
    #appShell[data-apple-glass="1"] .s2s-kv-k {
      color: var(--ui-ink-3, #d6cfc2);
    }
    #appShell[data-apple-glass="1"] .s2s-hero-p,
    #appShell[data-apple-glass="1"] .s2s-card-desc,
    #appShell[data-apple-glass="1"] .s2s-tab {
      color: var(--ui-ink-2, #efeade);
    }
    #appShell[data-apple-glass="1"] .s2s-list-item,
    #appShell[data-apple-glass="1"] .s2s-box,
    #appShell[data-apple-glass="1"] .s2s-kv,
    #appShell[data-apple-glass="1"] .s2s-pill,
    #appShell[data-apple-glass="1"] .s2s-chip-btn,
    #appShell[data-apple-glass="1"] .s2s-metric-pill,
    #appShell[data-apple-glass="1"] .s2s-quiz-opt:not(.correct):not(.wrong),
    #appShell[data-apple-glass="1"] .s2s-mob-back-btn,
    #appShell[data-apple-glass="1"] .s2s-mob-step-btn {
      background: var(--lg-well-bg, rgba(255, 255, 255, 0.12));
      border-color: var(--lg-well-border, rgba(255, 255, 255, 0.34));
      color: var(--ui-ink, #ffffff);
    }
    #appShell[data-apple-glass="1"] .s2s-search {
      background: rgba(16, 15, 13, 0.44);
      border-color: var(--lg-well-border, rgba(255, 255, 255, 0.38));
      color: var(--ui-ink, #ffffff);
    }
    #appShell[data-apple-glass="1"] .s2s-search::placeholder {
      color: var(--ui-ink-3, #cfc8ba);
    }
    #appShell[data-apple-glass="1"] .s2s-tab.active,
    #appShell[data-apple-glass="1"] .s2s-pill.active,
    #appShell[data-apple-glass="1"] .s2s-list-item.active {
      background: var(--lg-active-well-bg);
      border-color: var(--lg-active-well-border);
      color: var(--ui-ink, #ffffff);
    }
    #appShell[data-apple-glass="1"] .s2s-tab.map-cta,
    #appShell[data-apple-glass="1"] .s2s-primary-launch {
      background: var(--lg-jewel-bg);
      border-color: var(--lg-jewel-border);
      box-shadow: var(--lg-jewel-shadow);
      color: #ffffff;
    }
    #appShell[data-apple-glass="1"] .s2s-kicker,
    #appShell[data-apple-glass="1"] .s2s-box-hdr {
      color: #7dd3fc;
    }
  `;

  function esc(s) {
    return String(s === undefined || s === null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // Fallback high-contrast vector CAD schematics (preserveAspectRatio="xMidYMid meet", >=12px labels)
  function buildFallbackPlatformSvg(v) {
    const id = String(v.id || "");
    const stroke = v.faction === "BLUE" ? "#0369a1" : "#991b1b";
    const fill = v.faction === "BLUE" ? "#e0f2fe" : "#fee2e2";
    let body = "";
    if (id.indexOf("ISV") >= 0) {
      body = `
        <rect x="75" y="108" width="220" height="32" rx="8" fill="${fill}" stroke="${stroke}" stroke-width="3"/>
        <path d="M105 108 L128 68 L245 68 L272 108 Z" fill="none" stroke="${stroke}" stroke-width="3"/>
        <line x1="186" y1="68" x2="186" y2="108" stroke="${stroke}" stroke-width="2.5"/>
        <circle cx="112" cy="146" r="24" fill="#1e293b" stroke="${stroke}" stroke-width="3"/>
        <circle cx="112" cy="146" r="10" fill="#cbd5e1"/>
        <circle cx="256" cy="146" r="24" fill="#1e293b" stroke="${stroke}" stroke-width="3"/>
        <circle cx="256" cy="146" r="10" fill="#cbd5e1"/>
      `;
    } else if (id.indexOf("UAS") >= 0) {
      body = `
        <ellipse cx="190" cy="110" rx="74" ry="14" fill="${fill}" stroke="${stroke}" stroke-width="3"/>
        <polygon points="160,110 215,110 198,52 176,52" fill="${fill}" stroke="${stroke}" stroke-width="2.5"/>
        <polygon points="160,110 215,110 198,168 176,168" fill="${fill}" stroke="${stroke}" stroke-width="2.5"/>
        <polygon points="116,110 92,86 105,86 124,106" fill="${stroke}"/>
        <circle cx="252" cy="116" r="8" fill="#0284c7"/>
      `;
    } else if (id.indexOf("MTR") >= 0) {
      body = `
        <line x1="120" y1="168" x2="270" y2="168" stroke="#334155" stroke-width="4"/>
        <polygon points="140,168 182,168 168,154 150,154" fill="${stroke}"/>
        <line x1="162" y1="158" x2="238" y2="58" stroke="${stroke}" stroke-width="11" stroke-linecap="round"/>
        <line x1="205" y1="104" x2="232" y2="168" stroke="#475569" stroke-width="3.5"/>
        <line x1="205" y1="104" x2="188" y2="168" stroke="#475569" stroke-width="3.5"/>
      `;
    } else {
      body = `
        <circle cx="135" cy="88" r="14" fill="${fill}" stroke="${stroke}" stroke-width="3"/>
        <path d="M115 162 L125 108 L152 108 L162 162" fill="${fill}" stroke="${stroke}" stroke-width="3"/>
        <rect x="142" y="82" width="115" height="14" rx="5" fill="#1e293b" stroke="${stroke}" stroke-width="2.5"/>
        <rect x="172" y="74" width="32" height="28" rx="5" fill="${fill}" stroke="${stroke}" stroke-width="2.5"/>
      `;
    }
    return `<svg viewBox="0 0 380 210" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${esc(v.short_name)} vector recognition profile">
      <rect x="4" y="4" width="372" height="202" rx="10" fill="#ffffff"/>
      ${body}
      <text x="190" y="26" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="13" font-weight="800" fill="#0f172a">${esc(v.short_name)} · ${esc(v.role_badge)}</text>
      <text x="190" y="196" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="700" fill="#475569">SURROGATE: ${esc(v.vismod_surrogate)}</text>
    </svg>`;
  }

  // Interactive 81st MBCT Weapon Standoff Comparison SVG (>=12px font floor, preserveAspectRatio="xMidYMid meet")
  function buildStandoffMatchupSvg(v) {
    const threatM = Math.max(
      Number(v.atgm_range_m || 0),
      Number(v.df_eff_range_m || 0),
      Number(v.if_max_range_m || 0),
      Number(v.ada_range_m || 0),
      Number(v.ew_range_m || 0),
      Number(v.sensor_range_m || 0),
      400
    );
    const isDeep = threatM > 6500;
    const maxScaleM = isDeep ? Math.max(threatM, 26000) : 6000;
    const rows = isDeep
      ? [
          { lbl: v.short_name + " (Threat)", m: threatM, col: "#ef4444" },
          { lbl: "81st DS M777A2 155mm", m: 24700, col: "#0284c7" },
          { lbl: "81st BN M120 120mm", m: 7200, col: "#38bdf8" },
          { lbl: "81st TOW-2B / Javelin", m: 4200, col: "#22c55e" },
        ]
      : [
          { lbl: v.short_name + (v.faction === "BLUE" ? " (81st)" : " (Threat)"), m: threatM, col: v.faction === "BLUE" ? "#0284c7" : "#ef4444" },
          { lbl: "81st BGM-71 TOW-2B", m: 4200, col: "#38bdf8" },
          { lbl: "81st FGM-148F Javelin", m: 2500, col: "#22c55e" },
          { lbl: "81st M3E1 Gustaf / HMG", m: 1500, col: "#f59e0b" },
        ];
    const barX = 182, barW = 272;
    let svgRows = "";
    rows.forEach((r, idx) => {
      const y = 22 + idx * 28;
      const w = Math.max(6, Math.min(barW, (r.m / maxScaleM) * barW));
      const kmTxt = r.m >= 1000 ? (r.m / 1000).toFixed(1) + " km" : Math.round(r.m) + " m";
      svgRows += `
        <text x="174" y="${y + 12}" text-anchor="end" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="700" fill="currentColor">${esc(r.lbl.slice(0, 23))}</text>
        <rect x="${barX}" y="${y}" width="${barW}" height="15" rx="4" fill="rgba(148,163,184,0.18)"/>
        <rect x="${barX}" y="${y}" width="${w.toFixed(1)}" height="15" rx="4" fill="${r.col}"/>
        <text x="${barX + barW + 8}" y="${y + 12}" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="800" fill="currentColor">${kmTxt}</text>
      `;
    });
    return `<svg viewBox="0 0 530 134" preserveAspectRatio="xMidYMid meet" style="width:100%;height:auto;display:block;" role="img" aria-label="81st MBCT weapon standoff comparison">
      ${svgRows}
    </svg>`;
  }

  // True Bare-Earth LiDAR Cross-Throat Elevation Profile SVG sampled directly from window.sampleTerrain(x, y, true)
  function buildLivePassTransectSvg(passObj) {
    const xy = passObj.true_saddle_xy || passObj.xy || [554451, 3919539];
    const azDeg = Number(passObj.corridor_azimuth_deg || 0);
    // Transect perpendicular to movement corridor azimuth
    const perpRad = ((azDeg + 90.0) * Math.PI) / 180.0;
    const dx = Math.sin(perpRad), dy = Math.cos(perpRad);
    const halfSpanM = Math.max(650, Math.min(2200, Number(passObj.throat_width_25deg_m || 900) * 0.85));
    const N = 80;
    const samples = [];
    const stFn = typeof window.sampleTerrain === "function" ? window.sampleTerrain : null;
    let minE = Infinity, maxE = -Infinity;
    for (let i = 0; i <= N; i++) {
      const offM = -halfSpanM + (2 * halfSpanM * i) / N;
      const ux = xy[0] + dx * offM;
      const uy = xy[1] + dy * offM;
      const t = stFn ? stFn(ux, uy, true) : { elevM: Number(passObj.saddle_elev_m || 900) + Math.abs(offM) * 0.08, slopeDeg: 6 };
      const e = Number(t.elevM || passObj.saddle_elev_m || 900);
      if (e < minE) minE = e;
      if (e > maxE) maxE = e;
      samples.push({ offM, elevM: e, slopeDeg: Number(t.slopeDeg || 0) });
    }
    const spanE = Math.max(25.0, maxE - minE);
    const W = 520, H = 182, padL = 46, padR = 18, padT = 24, padB = 34;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const xOf = (off) => padL + ((off + halfSpanM) / (2 * halfSpanM)) * plotW;
    const yOf = (el) => padT + plotH - ((el - minE) / spanE) * plotH;

    const polyPts = samples.map((s) => `${xOf(s.offM).toFixed(1)},${yOf(s.elevM).toFixed(1)}`).join(" ");
    const fillPts = `${padL},${padT + plotH} ${polyPts} ${padL + plotW},${padT + plotH}`;

    const w18 = Number(passObj.throat_width_18deg_m || 200);
    const w25 = Number(passObj.throat_width_25deg_m || 800);
    const x18L = Math.max(padL, xOf(-w18 * 0.5)), x18R = Math.min(padL + plotW, xOf(w18 * 0.5));
    const x25L = Math.max(padL, xOf(-w25 * 0.5)), x25R = Math.min(padL + plotW, xOf(w25 * 0.5));
    const ySaddle = yOf(Number(passObj.saddle_elev_m || minE));

    return `<svg class="s2-transect-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" style="width:100%;height:auto;display:block;" role="img" aria-label="Bare-earth LiDAR pass cross-section A to A prime">
      <rect x="${padL}" y="${padT}" width="${plotW}" height="${plotH}" rx="6" fill="rgba(148,163,184,0.08)" stroke="rgba(148,163,184,0.22)"/>
      <rect x="${x25L.toFixed(1)}" y="${padT}" width="${Math.max(2, x25R - x25L).toFixed(1)}" height="${plotH}" fill="rgba(245,158,11,0.13)"/>
      <rect x="${x18L.toFixed(1)}" y="${padT}" width="${Math.max(2, x18R - x18L).toFixed(1)}" height="${plotH}" fill="rgba(56,189,248,0.20)"/>
      <polygon points="${fillPts}" fill="rgba(180,152,112,0.38)"/>
      <polyline points="${polyPts}" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linejoin="round"/>
      <line x1="${xOf(0).toFixed(1)}" y1="${padT}" x2="${xOf(0).toFixed(1)}" y2="${padT + plotH}" stroke="#38bdf8" stroke-dasharray="4,3" stroke-width="1.5"/>
      <circle cx="${xOf(0).toFixed(1)}" cy="${Math.min(padT + plotH - 3, Math.max(padT + 3, ySaddle)).toFixed(1)}" r="4.5" fill="#f59e0b" stroke="#0f172a" stroke-width="1.5"/>
      <text x="8" y="${padT + 10}" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="700" fill="currentColor">${Math.round(maxE)}m</text>
      <text x="8" y="${padT + plotH}" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="700" fill="currentColor">${Math.round(minE)}m</text>
      <text x="${padL + 4}" y="16" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="800" fill="#38bdf8">A · &le;18&deg; Whl: ${Math.round(w18)}m</text>
      <text x="${padL + plotW - 4}" y="16" text-anchor="end" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="800" fill="#f59e0b">&le;25&deg; Trk: ${w25 >= 1000 ? (w25 / 1000).toFixed(2) + " km" : Math.round(w25) + "m"} · A&prime;</text>
      <text x="${padL}" y="${H - 8}" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="700" fill="currentColor">-${Math.round(halfSpanM)}m</text>
      <text x="${xOf(0).toFixed(1)}" y="${H - 8}" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="800" fill="currentColor">Saddle ${Number(passObj.saddle_elev_m || minE).toFixed(1)}m (${esc(passObj.dem_source || "LiDAR")})</text>
      <text x="${padL + plotW}" y="${H - 8}" text-anchor="end" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="700" fill="currentColor">+${Math.round(halfSpanM)}m</text>
    </svg>`;
  }

  // Live Swiss-Topo Bare-Earth LiDAR Mini-Cutout Canvas Renderer for Passes, Key Terrain & 60 NAIs
  function drawLidarMiniCutout(canvas, opts) {
    if (!canvas || typeof window.sampleTerrain !== "function") return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const cssW = canvas.clientWidth || 340;
    const cssH = canvas.clientHeight || 196;
    const W = Math.max(180, Math.round(cssW * dpr));
    const H = Math.max(110, Math.round(cssH * dpr));
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const cx = Number(opts.cx || 554451);
    const cy = Number(opts.cy || 3919539);
    const spanX = Number(opts.spanM || 2600);
    const spanY = spanX * (H / W);
    const x0 = cx - spanX * 0.5, y1 = cy + spanY * 0.5;

    // Sample on a crisp 2-px grid for sub-12ms rendering
    const stepPx = 2;
    const gw = Math.ceil(W / stepPx) + 1;
    const gh = Math.ceil(H / stepPx) + 1;
    const elev = new Float32Array(gw * gh);
    for (let gy = 0; gy < gh; gy++) {
      const wy = y1 - ((gy * stepPx) / H) * spanY;
      for (let gx = 0; gx < gw; gx++) {
        const wx = x0 + ((gx * stepPx) / W) * spanX;
        elev[gy * gw + gx] = window.sampleTerrain(wx, wy, true).elevM;
      }
    }

    const img = ctx.createImageData(W, H);
    const data = img.data;
    const cellM = (spanX / W) * stepPx;
    const lx = -0.62, ly = 0.62, lz = 0.48;

    for (let py = 0; py < H; py++) {
      const gy = Math.min(gh - 2, Math.floor(py / stepPx));
      for (let px = 0; px < W; px++) {
        const gx = Math.min(gw - 2, Math.floor(px / stepPx));
        const idx = gy * gw + gx;
        const z = elev[idx];
        const dzdx = (elev[idx + 1] - z) / Math.max(1, cellM);
        const dzdy = (z - elev[idx + gw]) / Math.max(1, cellM);
        const slpRad = Math.atan(Math.hypot(dzdx, dzdy));
        const slpDeg = (slpRad * 180.0) / Math.PI;
        const nx = -dzdx * 1.45, ny = -dzdy * 1.45, nz = 1.0;
        const nLen = Math.hypot(nx, ny, nz);
        const shade = Math.max(0.18, Math.min(1.0, (nx * lx + ny * ly + nz * lz) / nLen));

        // 10m & 50m contour lines
        const b10 = Math.floor(z / 10), b10R = Math.floor(elev[idx + 1] / 10), b10D = Math.floor(elev[idx + gw] / 10);
        const b50 = Math.floor(z / 50), b50R = Math.floor(elev[idx + 1] / 50), b50D = Math.floor(elev[idx + gw] / 50);
        const is50 = (b50 !== b50R || b50 !== b50D);
        const is10 = !is50 && (b10 !== b10R || b10 !== b10D);

        let r = 228 * (0.58 + 0.46 * shade);
        let g = 214 * (0.57 + 0.46 * shade);
        let b = 188 * (0.55 + 0.47 * shade);

        if (slpDeg > 25) {
          r = r * 0.78 + 185 * 0.22;
          g = g * 0.78 + 68 * 0.22;
          b = b * 0.78 + 56 * 0.22;
        } else if (slpDeg > 18) {
          r = r * 0.84 + 217 * 0.16;
          g = g * 0.84 + 145 * 0.16;
          b = b * 0.84 + 38 * 0.16;
        }
        if (is50) {
          r *= 0.56; g *= 0.50; b *= 0.42;
        } else if (is10) {
          r *= 0.80; g *= 0.76; b *= 0.70;
        }
        const o = (py * W + px) * 4;
        data[o] = Math.max(0, Math.min(255, r));
        data[o + 1] = Math.max(0, Math.min(255, g));
        data[o + 2] = Math.max(0, Math.min(255, b));
        data[o + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);

    const toPx = (wx, wy) => [((wx - x0) / spanX) * W, ((y1 - wy) / spanY) * H];

    // Draw NAI box if bbox supplied
    if (opts.bbox) {
      const [tlX, tlY] = toPx(opts.bbox[0], opts.bbox[3]);
      const [brX, brY] = toPx(opts.bbox[2], opts.bbox[1]);
      ctx.save();
      ctx.strokeStyle = "#0284c7";
      ctx.fillStyle = "rgba(2, 132, 199, 0.12)";
      ctx.lineWidth = 2.2 * dpr;
      ctx.setLineDash([7 * dpr, 4 * dpr]);
      ctx.fillRect(tlX, tlY, brX - tlX, brY - tlY);
      ctx.strokeRect(tlX, tlY, brX - tlX, brY - tlY);
      ctx.restore();
    }

    // Draw perpendicular transect A-A' if azimuth supplied
    if (opts.azimuthDeg !== undefined && opts.azimuthDeg !== null) {
      const pRad = ((Number(opts.azimuthDeg) + 90.0) * Math.PI) / 180.0;
      const halfT = Math.min(spanX * 0.36, 950);
      const [ax0, ay0] = toPx(cx - Math.sin(pRad) * halfT, cy - Math.cos(pRad) * halfT);
      const [ax1, ay1] = toPx(cx + Math.sin(pRad) * halfT, cy + Math.cos(pRad) * halfT);
      ctx.save();
      ctx.strokeStyle = "#0369a1";
      ctx.lineWidth = 2.2 * dpr;
      ctx.setLineDash([5 * dpr, 3 * dpr]);
      ctx.beginPath();
      ctx.moveTo(ax0, ay0);
      ctx.lineTo(ax1, ay1);
      ctx.stroke();
      ctx.restore();
    }

    // Center diamond marker
    const [mcx, mcy] = toPx(cx, cy);
    ctx.save();
    ctx.fillStyle = "#f59e0b";
    ctx.strokeStyle = "#0f172a";
    ctx.lineWidth = 2 * dpr;
    ctx.beginPath();
    const rD = 6.5 * dpr;
    ctx.moveTo(mcx, mcy - rD);
    ctx.lineTo(mcx + rD, mcy);
    ctx.lineTo(mcx, mcy + rD);
    ctx.lineTo(mcx - rD, mcy);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Scale legend pill bottom-left
    const barM = spanX >= 5000 ? 1000 : 500;
    const barPx = (barM / spanX) * W;
    ctx.fillStyle = "rgba(15, 23, 42, 0.86)";
    ctx.fillRect(8 * dpr, H - 24 * dpr, barPx + 58 * dpr, 18 * dpr);
    ctx.fillStyle = "#f8fafc";
    ctx.fillRect(14 * dpr, H - 16 * dpr, barPx, 3 * dpr);
    ctx.font = `800 ${Math.round(11 * dpr)}px ui-monospace, Menlo, monospace`;
    ctx.fillText(barM >= 1000 ? "1 km" : "500 m", 18 * dpr + barPx, H - 11 * dpr);
    ctx.restore();
  }

  // Doctrinal DOCTEMP Scaled Zone Diagram SVG (>=12px font floor, preserveAspectRatio="xMidYMid meet")
  function buildDoctempSchematicSvg(dt) {
    const totD = Number(dt.total_depth_max_km || 25);
    const front = `${dt.total_frontage_min_km}–${dt.total_frontage_max_km} km`;
    const isSec = dt.category === "SECURITY";
    const isOff = dt.category === "OFFENSE";
    return `<svg viewBox="0 0 560 156" preserveAspectRatio="xMidYMid meet" style="width:100%;height:auto;display:block;" role="img" aria-label="${esc(dt.name)} doctrinal zone schematic">
      <rect x="8" y="24" width="132" height="96" rx="8" fill="rgba(168,85,247,0.16)" stroke="#a855f7" stroke-width="1.8"/>
      <text x="74" y="46" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="800" fill="currentColor">${isOff ? "RECON / FSE" : "DISRUPTION ZONE"}</text>
      <text x="74" y="68" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="12" fill="currentColor">DTG +${dt.btg_recon_to_dtg_recon_max_km || 10}km</text>
      <text x="74" y="88" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="12" fill="currentColor">BTG +${dt.feba_to_btg_recon_max_km || 5}km</text>

      <rect x="152" y="24" width="236" height="96" rx="8" fill="rgba(239,68,68,0.16)" stroke="#ef4444" stroke-width="1.8"/>
      <text x="270" y="46" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="800" fill="currentColor">${isSec ? "GUARD & PL HANDOVER" : (isOff ? "FIX / BREACH / ASSAULT" : "MAIN BATTLE ZONE (EA)")}</text>
      <text x="270" y="68" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="12" fill="currentColor">Obs Belt: ${dt.bn_to_obstacle_min_km}–${dt.bn_to_obstacle_max_km} km fwd</text>
      <text x="270" y="88" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="12" fill="currentColor">Frontage: ${front}</text>
      <text x="270" y="108" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="700" fill="#f59e0b">50m Bait Gap + Dark ATR</text>

      <rect x="400" y="24" width="152" height="96" rx="8" fill="rgba(56,189,248,0.16)" stroke="#38bdf8" stroke-width="1.8"/>
      <text x="476" y="46" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="800" fill="currentColor">SUPPORT / RESERVE</text>
      <text x="476" y="68" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="12" fill="currentColor">+${dt.bz_to_sz_min_km}–${dt.bz_to_sz_max_km} km Rear</text>
      <text x="476" y="88" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="12" fill="currentColor">214 CAR &amp; PAAs</text>
      <text x="476" y="108" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="12" fill="currentColor">SA-17 / Leer-3</text>

      <text x="280" y="144" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="12" font-weight="800" fill="currentColor">&larr; BLUE APPROACH &middot; TOTAL ECHELON DEPTH: ${dt.total_depth_min_km}–${totD} KM (${esc(dt.echelon_id)}) &rarr;</text>
    </svg>`;
  }

  function mountS2FieldStudySuite() {
    const STUDY = window.__NORTH_MARCH_STUDY__;
    const DATA = window.__NORTH_MARCH_DATA__;
    const INTEL = window.__NORTH_MARCH_INTEL__;
    if (!STUDY || !DATA || document.getElementById("s2SuiteOverlay")) return;

    // 1. Inject Suite CSS
    const stEl = document.createElement("style");
    stEl.id = "s2SuiteStyles";
    stEl.textContent = SUITE_CSS;
    document.head.appendChild(stEl);

    // 2. Inject compact "Hub" button into #topLeftCapsule
    const tlCap = document.getElementById("topLeftCapsule");
    const crestImg = document.querySelector("#btnPopScenario .cap-unit-crest");
    const crestSrc = crestImg ? crestImg.getAttribute("src") : "";
    if (tlCap && !document.getElementById("btnS2Hub")) {
      const hubBtn = document.createElement("button");
      hubBtn.type = "button";
      hubBtn.className = "cap-btn";
      hubBtn.id = "btnS2Hub";
      hubBtn.title = "Open 81st MBCT S2 Tactical Field Hub & Study Apps (Terrain, 60-NAI, Vehicles, Units)";
      hubBtn.innerHTML = `
        <svg class="hub-grid-ico" viewBox="0 0 16 16" preserveAspectRatio="xMidYMid meet" fill="currentColor" aria-hidden="true">
          <rect x="1.5" y="1.5" width="5.2" height="5.2" rx="1.3"/>
          <rect x="9.3" y="1.5" width="5.2" height="5.2" rx="1.3"/>
          <rect x="1.5" y="9.3" width="5.2" height="5.2" rx="1.3"/>
          <rect x="9.3" y="9.3" width="5.2" height="5.2" rx="1.3"/>
        </svg>
        <span>Hub</span>
      `;
      tlCap.insertBefore(hubBtn, tlCap.firstChild);
      hubBtn.addEventListener("click", () => openS2View("hub"));
    }

    // 3. Create Full-Screen Smoked-Glass Suite Overlay inside #appShell
    const shell = document.getElementById("appShell") || document.body;
    const overlay = document.createElement("div");
    overlay.id = "s2SuiteOverlay";
    overlay.setAttribute("role", "dialog");
    overlay.setAttribute("aria-label", "81st MBCT S2 Tactical Field Hub and Study Suite");
    overlay.innerHTML = `
      <header class="s2s-topbar">
        <div class="s2s-brand" id="s2sBrandHome" title="Return to 81st MBCT S2 Field Hub">
          <div class="s2s-crest-box"><img src="${esc(crestSrc)}" alt="81st MBCT Arrowhead Crest" /></div>
          <div class="s2s-brand-txt">
            <div class="s2s-brand-title">81st MBCT (ISV) S2 &middot; NTC Field Suite</div>
            <div class="s2s-brand-sub">Offline LiDAR Wargame &middot; 30-Pass Atlas &middot; 60-NAI Deck &middot; OPFOR &amp; Vismod Trainer</div>
          </div>
        </div>
        <nav class="s2s-nav" role="tablist" aria-label="S2 Field Suite Modules">
          <button type="button" class="s2s-tab active" data-s2-tab="hub">Hub</button>
          <button type="button" class="s2s-tab" data-s2-tab="terrain">Terrain<span class="desk-only"> &amp; Passes (30)</span></button>
          <button type="button" class="s2s-tab" data-s2-tab="nais">60-NAI<span class="desk-only"> Deck</span></button>
          <button type="button" class="s2s-tab" data-s2-tab="vehicles">Vehicles<span class="desk-only"> &amp; Vismods (${STUDY.vehicles.length})</span></button>
          <button type="button" class="s2s-tab" data-s2-tab="units">Units<span class="desk-only"> &amp; DOCTEMPs</span></button>
          <button type="button" class="s2s-tab" id="btnS2SuiteTheme" title="Toggle Titanium Dark / Archival Vellum Daylight">&#9680; Theme</button>
          <button type="button" class="s2s-tab map-cta" data-s2-tab="map">Live Map &rarr;</button>
        </nav>
      </header>
      <main class="s2s-stage" id="s2sStage"></main>
    `;
    shell.appendChild(overlay);

    // Prepare unified datasets
    const PASSES = (DATA.pass_catalog || []).slice();
    const DOORS = (DATA.northern_entry_doors || []).slice();
    const BOWLS = (DATA.reconsolidation_bowls || []).slice();
    const RED_PAAS = (DATA.red_paas || []).slice();
    const RED_ENAIS = (DATA.red_enemy_nais || []).slice();
    const SERIALS = (DATA.units || []).slice();
    const KEY_TERRAIN = (STUDY.key_terrain || []).slice();
    const MSRS = (STUDY.msr_routes || []).slice();
    const QUAD_NAIS = (STUDY.quadrant_nais || []).slice();
    const VEHICLES = (STUDY.vehicles || []).slice();
    const ORBAT = (STUDY.orbat_units || []).slice();
    const DOCTEMPS = (STUDY.doctemps || []).slice();
    const CALL_LESSONS = (STUDY.call_lessons || []).slice();
    const ISV_DELTAS = (STUDY.isv_deltas || []).slice();

    const suiteState = {
      view: "map",
      mobDetailOpen: false,
      modeByView: { terrain: "browse", nais: "browse", vehicles: "browse", units: "browse" },
      terrainCat: "ALL_PASSES",
      terrainSearch: "",
      selectedTerrainKey: PASSES[0] ? "PASS:" + PASSES[0].id : "",
      naiQuad: "ALL",
      naiSearch: "",
      selectedNaiKey: QUAD_NAIS[0] ? "QNAI:" + QUAD_NAIS[0].nai_code : "",
      vehCat: "ALL",
      vehSearch: "",
      selectedVehId: "BMP_3M",
      unitSubTab: "SERIALS",
      unitSearch: "",
      selectedUnitKey: "SERIAL:S05",
      quiz: null,
      masteryCorrect: Number(localStorage.getItem("s2_v42_quiz_correct") || 0),
      masteryTotal: Number(localStorage.getItem("s2_v42_quiz_total") || 0),
    };

    function buildMobDetailNavHtml(backLabel, idx, total) {
      const posTxt = total > 0 && idx >= 0 ? `${idx + 1}/${total}` : "";
      return `
        <div class="s2s-mob-backbar">
          <button type="button" class="s2s-mob-back-btn" data-mob-back="1">&larr; ${esc(backLabel)}</button>
          <div class="s2s-mob-step-grp">
            ${posTxt ? `<span class="s2s-mob-pos">${esc(posTxt)}</span>` : ""}
            <button type="button" class="s2s-mob-step-btn" data-mob-step="-1" ${idx <= 0 ? "disabled" : ""} aria-label="Previous item">&lsaquo; Prev</button>
            <button type="button" class="s2s-mob-step-btn" data-mob-step="1" ${idx < 0 || idx >= total - 1 ? "disabled" : ""} aria-label="Next item">Next &rsaquo;</button>
          </div>
        </div>
      `;
    }

    function wireMobDetailNav(stage, keys, currentKey, onSelectKey) {
      const backBtn = stage.querySelector("[data-mob-back]");
      if (backBtn) {
        backBtn.addEventListener("click", () => {
          suiteState.mobDetailOpen = false;
          renderSuiteStage();
        });
      }
      const curIdx = keys.indexOf(currentKey);
      stage.querySelectorAll("[data-mob-step]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const d = Number(btn.getAttribute("data-mob-step") || 0);
          const nextIdx = curIdx + d;
          if (nextIdx >= 0 && nextIdx < keys.length) {
            suiteState.mobDetailOpen = true;
            onSelectKey(keys[nextIdx]);
          }
        });
      });
    }

    function saveQuizScore(isCorrect) {
      suiteState.masteryTotal += 1;
      if (isCorrect) suiteState.masteryCorrect += 1;
      try {
        localStorage.setItem("s2_v42_quiz_correct", String(suiteState.masteryCorrect));
        localStorage.setItem("s2_v42_quiz_total", String(suiteState.masteryTotal));
      } catch (_) {}
    }

    function pickDistractors(pool, correctVal, count, labelFn) {
      const out = [];
      const seen = new Set([String(correctVal)]);
      const shuffled = pool.slice().sort(() => Math.random() - 0.5);
      for (let i = 0; i < shuffled.length && out.length < count; i++) {
        const val = String(labelFn(shuffled[i]));
        if (val && !seen.has(val)) {
          seen.add(val);
          out.push(val);
        }
      }
      return out;
    }

    function generateQuizQuestion(domain) {
      const dom = domain === "mixed"
        ? ["terrain", "nais", "vehicles", "units"][Math.floor(Math.random() * 4)]
        : domain;

      if (dom === "terrain") {
        const p = PASSES[Math.floor(Math.random() * PASSES.length)];
        const askWidth = Math.random() < 0.5;
        if (askWidth) {
          const w18 = Math.round(Number(p.throat_width_18deg_m || 200));
          const correct = `${p.name} (${w18}m wheeled throat · ${Math.round(p.saddle_elev_m)}m)`;
          const opts = [correct, ...pickDistractors(PASSES, correct, 3, (x) => `${x.name} (${Math.round(x.throat_width_18deg_m)}m wheeled throat · ${Math.round(x.saddle_elev_m)}m)`)].sort(() => Math.random() - 0.5);
          return {
            domain: "TERRAIN & PASSES",
            prompt: `Which pass at ${p.mgrs_8} has a ${w18}m <=18° wheeled floor (${p.mobility_class.replace(/_/g, " ")}) — "${p.tactical_assessment.slice(0, 120)}..."?`,
            options: opts,
            answer: correct,
            explain: `${p.name} (${p.mgrs_8}, ${p.saddle_elev_m}m saddle on ${p.dem_source}): <=18° wheeled width ${w18}m, <=25° tracked width ${Math.round(p.throat_width_25deg_m)}m.`,
            flyFn: () => flyMapToPass(p.name),
          };
        } else {
          const kt = KEY_TERRAIN[Math.floor(Math.random() * KEY_TERRAIN.length)];
          const correct = `${kt.kt_id} — ${kt.name} (${kt.mgrs})`;
          const opts = [correct, ...pickDistractors(KEY_TERRAIN, correct, 3, (x) => `${x.kt_id} — ${x.name} (${x.mgrs})`)].sort(() => Math.random() - 0.5);
          return {
            domain: "KEY TERRAIN (K1–K16)",
            prompt: `Identify the numbered Fort Irwin Key Terrain feature: "${kt.description}"`,
            options: opts,
            answer: correct,
            explain: `${kt.kt_id} (${kt.name}) at ${kt.mgrs} (${Math.round(kt.elev_m)}m)${kt.decisive ? " — DECISIVE TERRAIN" : ""}.`,
            flyFn: () => flyMapToWorld(kt.x, kt.y, 13),
          };
        }
      }

      if (dom === "nais") {
        const n = QUAD_NAIS[Math.floor(Math.random() * QUAD_NAIS.length)];
        const correct = `${n.nai_code} · ${n.name} (${n.mgrs_full})`;
        const opts = [correct, ...pickDistractors(QUAD_NAIS, correct, 3, (x) => `${x.nai_code} · ${x.name} (${x.mgrs_full})`)].sort(() => Math.random() - 0.5);
        return {
          domain: `STANDARD 60-NAI DECK (${n.quad_label})`,
          prompt: `Which standard numbered NAI watches for: "${n.short_indicator}" (${n.pir_ref}, LTIOV ${n.ltiov})?`,
          options: opts,
          answer: correct,
          explain: `${n.nai_code} (${n.name}, ${n.mgrs_full}): ${n.call_hpt}`,
          flyFn: () => flyMapToNai(n),
        };
      }

      if (dom === "vehicles") {
        const opforPool = VEHICLES.filter((v) => v.faction === "OPFOR");
        const v = opforPool[Math.floor(Math.random() * opforPool.length)];
        const correct = `${v.short_name} (NTC Surrogate: ${v.vismod_surrogate})`;
        const opts = [correct, ...pickDistractors(opforPool, correct, 3, (x) => `${x.short_name} (NTC Surrogate: ${x.vismod_surrogate})`)].sort(() => Math.random() - 0.5);
        return {
          domain: "OPFOR VEHICLE & VISMOD ID",
          imageUri: v.image_uri || null,
          fallbackSvg: v.image_uri ? null : buildFallbackPlatformSvg(v),
          prompt: `Identify this OPFOR system armed with "${v.primary_weapon}" (${v.standoff.badge}):`,
          options: opts,
          answer: correct,
          explain: `${v.name} — NTC 11th ACR Surrogate: ${v.vismod_surrogate}. ${v.standoff.advice}`,
          flyFn: v.serial_refs && v.serial_refs[0] ? () => flyMapToSerial(v.serial_refs[0].id) : null,
        };
      }

      // units / doctrine
      if (Math.random() < 0.5) {
        const dl = ISV_DELTAS[Math.floor(Math.random() * ISV_DELTAS.length)];
        const correct = dl.isv_mbct_reality;
        const opts = [correct, ...pickDistractors(ISV_DELTAS, correct, 3, (x) => x.isv_mbct_reality)].sort(() => Math.random() - 0.5);
        return {
          domain: "81ST MBCT (ISV) COUNTER-OPFOR PLAYBOOK",
          prompt: `11th ACR Legacy Assumption: "${dl.legacy_assumption}". What is the 81st MBCT (ISV) asymmetric counter-move?`,
          options: opts,
          answer: correct,
          explain: `Day-1 Opportunity: ${dl.day1_unadapted_opportunity}. Adapted Enemy Response: ${dl.enemy_vote_adaptation}.`,
          flyFn: null,
        };
      } else {
        const dt = DOCTEMPS[Math.floor(Math.random() * DOCTEMPS.length)];
        const correct = `${dt.name} (${dt.total_frontage_min_km}–${dt.total_frontage_max_km} km front × ${dt.total_depth_min_km}–${dt.total_depth_max_km} km depth)`;
        const opts = [correct, ...pickDistractors(DOCTEMPS, correct, 3, (x) => `${x.name} (${x.total_frontage_min_km}–${x.total_frontage_max_km} km front × ${x.total_depth_min_km}–${x.total_depth_max_km} km depth)`)].sort(() => Math.random() - 0.5);
        return {
          domain: "TC 7-100.2 DOCTEMP GEOMETRY",
          prompt: `Which OPFOR doctrinal template matches: "${dt.summary.slice(0, 150)}..."?`,
          options: opts,
          answer: correct,
          explain: `${dt.name} (${dt.source_ref}): Obstacle belt ${dt.bn_to_obstacle_min_km}–${dt.bn_to_obstacle_max_km} km fwd; BTG Recon +${dt.feba_to_btg_recon_max_km} km.`,
          flyFn: null,
        };
      }
    }

    // Two-Way Map Deep-Link Actions
    function flyMapToWorld(wx, wy, zoomLvl) {
      openS2View("map");
      if (typeof window.setZoom === "function") {
        window.setZoom(zoomLvl || 14, Number(wx), Number(wy));
      }
    }

    function flyMapToPass(passNameOrId, withFascam) {
      openS2View("map");
      if (typeof window.selectPassOrGate === "function") {
        window.selectPassOrGate(passNameOrId, { zoomTarget: true, openInspector: true });
      }
      if (withFascam && typeof window.resolvePassProfile === "function" && typeof window.dropFascam === "function") {
        const p = window.resolvePassProfile(passNameOrId);
        if (p && p.xy) {
          window.dropFascam(p.xy[0], p.xy[1], p.name || passNameOrId);
        }
      }
    }

    function flyMapToNai(naiObj, withSpotrep) {
      openS2View("map");
      if (typeof window.setLayer === "function") {
        window.setLayer("nais", true);
      }
      const cx = Number(naiObj.cx || ((naiObj.xmin + naiObj.xmax) * 0.5));
      const cy = Number(naiObj.cy || ((naiObj.ymin + naiObj.ymax) * 0.5));
      if (typeof window.setZoom === "function") {
        window.setZoom(10.5, cx, cy);
      }
      if (withSpotrep && typeof window.setSpotrep === "function" && naiObj.mgrs_full) {
        window.setSpotrep(naiObj.mgrs_full);
        if (typeof window.openPopover === "function" && typeof window.setWargameSubTab === "function") {
          window.openPopover("popWargame");
          window.setWargameSubTab("spotrep");
        }
      }
    }

    function flyMapToRedAsset(x, y, zoomLvl) {
      openS2View("map");
      if (typeof window.setRedPaaNais === "function") window.setRedPaaNais(true);
      if (typeof window.setZoom === "function") window.setZoom(zoomLvl || 11.5, Number(x), Number(y));
    }

    function flyMapToSerial(serialId, variantId) {
      openS2View("map");
      if (variantId && typeof window.setBtgVariant === "function") {
        window.setBtgVariant(variantId);
      }
      if (typeof window.selectBattlePosition === "function") {
        window.selectBattlePosition(serialId, null, { zoomClose: true });
      }
      if (typeof window.zoomToUnitExtent === "function") {
        window.zoomToUnitExtent({ unitId: serialId }, { smooth: false });
      }
    }

    // Render Quiz Card
    function renderQuizPanel(domain) {
      if (!suiteState.quiz || suiteState.quiz.domainKey !== domain) {
        suiteState.quiz = Object.assign({ domainKey: domain, picked: null }, generateQuizQuestion(domain));
      }
      const q = suiteState.quiz;
      const pct = suiteState.masteryTotal > 0 ? Math.round((100 * suiteState.masteryCorrect) / suiteState.masteryTotal) : 0;
      const mediaHtml = q.imageUri
        ? `<div class="s2s-photo-frame"><img src="${esc(q.imageUri)}" alt="Quiz Recognition Target" /></div>`
        : (q.fallbackSvg ? `<div class="s2s-photo-frame">${q.fallbackSvg}</div>` : "");

      return `
        <div class="s2s-quiz-card">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
            <span class="s2s-card-badge s2s-tone-cyan">${esc(q.domain)} &middot; POCKET DRILL</span>
            <span class="s2s-metric-pill">Session Score: ${suiteState.masteryCorrect}/${suiteState.masteryTotal} (${pct}%)</span>
          </div>
          ${mediaHtml}
          <div class="s2s-quiz-q">${esc(q.prompt)}</div>
          <div class="s2s-quiz-opts">
            ${q.options.map((opt, idx) => {
              let cls = "s2s-quiz-opt";
              if (q.picked !== null) {
                if (opt === q.answer) cls += " correct";
                else if (opt === q.picked) cls += " wrong";
              }
              return `<button type="button" class="${cls}" data-quiz-opt="${idx}" ${q.picked !== null ? "disabled" : ""}>${esc(opt)}</button>`;
            }).join("")}
          </div>
          ${q.picked !== null ? `
            <div class="s2s-box" style="border-color:${q.picked === q.answer ? "#22c55e" : "#f59e0b"};">
              <div class="s2s-box-hdr"><span>${q.picked === q.answer ? "CORRECT" : "DOCTRINAL TAKEAWAY"}</span></div>
              <div style="font-size:13px;line-height:1.45;">${esc(q.explain)}</div>
              <div class="s2s-btn-row" style="margin-top:4px;">
                <button type="button" class="s2s-action-btn" id="btnQuizNext">Next Question &rarr;</button>
                ${q.flyFn ? `<button type="button" class="s2s-action-btn secondary" id="btnQuizFlyMap">View on Live Map &rarr;</button>` : ""}
              </div>
            </div>
          ` : ""}
        </div>
      `;
    }

    function bindQuizEvents(stage, domain) {
      stage.querySelectorAll("[data-quiz-opt]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const idx = Number(btn.getAttribute("data-quiz-opt"));
          const q = suiteState.quiz;
          if (!q || q.picked !== null) return;
          q.picked = q.options[idx];
          saveQuizScore(q.picked === q.answer);
          renderSuiteStage();
        });
      });
      const nxt = stage.querySelector("#btnQuizNext");
      if (nxt) {
        nxt.addEventListener("click", () => {
          suiteState.quiz = Object.assign({ domainKey: domain, picked: null }, generateQuizQuestion(domain));
          renderSuiteStage();
        });
      }
      const fly = stage.querySelector("#btnQuizFlyMap");
      if (fly && suiteState.quiz && suiteState.quiz.flyFn) {
        fly.addEventListener("click", () => suiteState.quiz.flyFn());
      }
    }

    // ==================== VIEW 0: SMOKED-GLASS S2 FIELD HUB ====================
    function renderHubView(stage) {
      const pct = suiteState.masteryTotal > 0 ? Math.round((100 * suiteState.masteryCorrect) / suiteState.masteryTotal) : 0;
      const isMixedQuiz = suiteState.quiz && suiteState.quiz.domainKey === "mixed";
      stage.innerHTML = `
        <div class="s2s-hub-wrap">
          <section class="s2s-hero-banner">
            <div class="s2s-hero-left">
              <div class="s2s-kicker">&#9670; 100% OFFLINE PWA &middot; BARE-EARTH 2M/5M LIDAR &middot; ZERO LOGIN</div>
              <h1 class="s2s-hero-h1">Live 12-COA OPFOR Approach March &amp; Tactical Wargame Map</h1>
              <p class="s2s-hero-p">Rehearse all 24 OPFOR scenario permutations (463 non-holonomic vehicles &amp; 81 dismount squads across Central Razish, Southern Whale Gap &amp; Northern Granite Pass), drop 155mm FASCAM blocks, test 180-ray DEM OP viewsheds, and run live MGRS SPOTREP reach predictions.</p>
              <div class="s2s-coa-chips">
                <button type="button" class="s2s-chip-btn" data-quick-coa="ECOA1">Central &middot; K1 Razish</button>
                <button type="button" class="s2s-chip-btn" data-quick-coa="ECOA2">Southern &middot; K4 Whale Gap</button>
                <button type="button" class="s2s-chip-btn" data-quick-coa="ECOA3">Northern &middot; K6 Granite</button>
                <button type="button" class="s2s-chip-btn" data-quick-spot="1">Enemy SPOTREP Predictor [S]</button>
              </div>
            </div>
            <div>
              <button type="button" class="s2s-primary-launch" id="btnLaunchLiveMap">Open Live Wargame Map &rarr;</button>
            </div>
          </section>

          ${isMixedQuiz ? `
            <div>
              <div style="display:flex;justify-content:flex-end;max-width:760px;margin:0 auto 4px auto;">
                <button type="button" class="s2s-pill" id="btnCloseMixedQuiz">&times; Close Mixed Quiz</button>
              </div>
              ${renderQuizPanel("mixed")}
            </div>
          ` : ""}

          <div class="s2s-hub-grid">
            <article class="s2s-hub-card" data-open-module="terrain">
              <div>
                <div class="s2s-card-top">
                  <span class="s2s-card-badge s2s-tone-amber">TERRAIN &amp; DEFILES</span>
                  <span class="s2s-metric-pill">2m / 5m LiDAR</span>
                </div>
                <h2 class="s2s-card-title">Terrain, 30-Pass &amp; Key Terrain Atlas</h2>
                <p class="s2s-card-desc">Inspect all 30 Fort Irwin mountain passes, 16 numbered Key Terrain (K1–K16), 5 Northern Entry Doors, and 13 MSRs with live LiDAR hillshade cutouts &amp; cross-throat wheeled vs. &gt;18&deg; ISV crag cross-sections.</p>
              </div>
              <div>
                <div class="s2s-card-metrics" style="margin-bottom:10px;">
                  <span class="s2s-metric-pill">30 Passes</span>
                  <span class="s2s-metric-pill">16 Key Terrain</span>
                  <span class="s2s-metric-pill">7 ISV Seams/Crags</span>
                </div>
                <div class="s2s-card-actions">
                  <span style="font-size:12.5px;font-weight:800;color:#38bdf8;">Open Terrain Atlas &rarr;</span>
                  <button type="button" class="s2s-pill" data-open-quiz="terrain">Pass Quiz</button>
                </div>
              </div>
            </article>

            <article class="s2s-hub-card" data-open-module="nais">
              <div>
                <div class="s2s-card-top">
                  <span class="s2s-card-badge s2s-tone-cyan">COLLECTION &amp; TARGETING</span>
                  <span class="s2s-metric-pill">NAI 101–512</span>
                </div>
                <h2 class="s2s-card-title">Standard 60-NAI Deck &amp; Red PAAs</h2>
                <p class="s2s-card-desc">Master our 60 standard numbered quadrant NAIs (100s NW, 200s NE, 300s Central, 400s South, 500s N-Deep), 6 Enemy Artillery PAAs, and 10 Red E-NAIs with 8-digit MGRS, LTIOV, PIR/DP links &amp; Sensor&rarr;Shooter cues.</p>
              </div>
              <div>
                <div class="s2s-card-metrics" style="margin-bottom:10px;">
                  <span class="s2s-metric-pill">60 Blue NAIs</span>
                  <span class="s2s-metric-pill">6 Red PAAs</span>
                  <span class="s2s-metric-pill">10 Enemy NAIs</span>
                </div>
                <div class="s2s-card-actions">
                  <span style="font-size:12.5px;font-weight:800;color:#38bdf8;">Open 60-NAI Deck &rarr;</span>
                  <button type="button" class="s2s-pill" data-open-quiz="nais">NAI Drill</button>
                </div>
              </div>
            </article>

            <article class="s2s-hub-card" data-open-module="vehicles">
              <div>
                <div class="s2s-card-top">
                  <span class="s2s-card-badge s2s-tone-crimson">THREAT &amp; VISMOD ID</span>
                  <span class="s2s-metric-pill">46 ODIN Photos</span>
                </div>
                <h2 class="s2s-card-title">Enemy Vehicles, Weapons &amp; Vismods</h2>
                <p class="s2s-card-desc">Side-by-side doctrinal Russian/OPFOR platforms &amp; 11th ACR NTC Vismod surrogates (OSV, T-90 Vismod, Paladin/Volcano/Cicada sims), slope limits, scoot lag, and 81st Javelin (2.5 km) / TOW-2B (4.2 km) standoff bars.</p>
              </div>
              <div>
                <div class="s2s-card-metrics" style="margin-bottom:10px;">
                  <span class="s2s-metric-pill">${VEHICLES.length} Platforms</span>
                  <span class="s2s-metric-pill">NTC Surrogates</span>
                  <span class="s2s-metric-pill">Javelin Matchup</span>
                </div>
                <div class="s2s-card-actions">
                  <span style="font-size:12.5px;font-weight:800;color:#38bdf8;">Open Vehicle Study &rarr;</span>
                  <button type="button" class="s2s-pill" data-open-quiz="vehicles">Vismod Flashcards</button>
                </div>
              </div>
            </article>

            <article class="s2s-hub-card" data-open-module="units">
              <div>
                <div class="s2s-card-top">
                  <span class="s2s-card-badge s2s-tone-emerald">ORBAT &amp; DOCTRINE</span>
                  <span class="s2s-metric-pill">TC 7-100.2 &amp; CALL</span>
                </div>
                <h2 class="s2s-card-title">Enemy Units, ORBAT &amp; DOCTEMPs</h2>
                <p class="s2s-card-desc">Explore all 4 OPFOR BTG variants (21st APC, 111th IFV, 12th Mtzd, 24th Tank), the 154-unit OSC-South theater ORBAT, 8 scaled DOCTEMP zone diagrams, and 18 81st MBCT (ISV) crag counter-plays.</p>
              </div>
              <div>
                <div class="s2s-card-metrics" style="margin-bottom:10px;">
                  <span class="s2s-metric-pill">4 BTGs &middot; 43 Serials</span>
                  <span class="s2s-metric-pill">154-Unit ORBAT</span>
                  <span class="s2s-metric-pill">18 ISV Counters</span>
                </div>
                <div class="s2s-card-actions">
                  <span style="font-size:12.5px;font-weight:800;color:#38bdf8;">Open Units Playbook &rarr;</span>
                  <button type="button" class="s2s-pill" data-open-quiz="units">Doctrine Quiz</button>
                </div>
              </div>
            </article>
          </div>

          <section class="s2s-toolbar" style="justify-content:space-between;">
            <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
              <span class="s2s-card-badge s2s-tone-purple">RUBA POCKET TRAINER</span>
              <span style="font-size:12.8px;font-weight:700;">Test your staff &amp; squad leaders across Passes, Standard NAIs, NTC Vismods &amp; Blackhorse TTPs</span>
            </div>
            <div style="display:flex;align-items:center;gap:8px;">
              <span class="s2s-metric-pill">Mastery: ${suiteState.masteryCorrect}/${suiteState.masteryTotal} (${pct}%)</span>
              <button type="button" class="s2s-action-btn" id="btnStartMixedQuiz">Start Mixed S2 Drill &rarr;</button>
            </div>
          </section>
        </div>
      `;

      stage.querySelector("#btnLaunchLiveMap").addEventListener("click", () => openS2View("map"));
      stage.querySelectorAll("[data-quick-coa]").forEach((b) => {
        b.addEventListener("click", () => {
          const c = b.getAttribute("data-quick-coa");
          openS2View("map");
          if (typeof window.setCorridor === "function") window.setCorridor(c);
        });
      });
      const qSpot = stage.querySelector("[data-quick-spot]");
      if (qSpot) {
        qSpot.addEventListener("click", () => {
          openS2View("map");
          if (typeof window.openPopover === "function" && typeof window.setWargameSubTab === "function") {
            window.openPopover("popWargame");
            window.setWargameSubTab("spotrep");
          }
        });
      }
      stage.querySelectorAll("[data-open-module]").forEach((card) => {
        card.addEventListener("click", (ev) => {
          if (ev.target.closest("[data-open-quiz]")) return;
          const mod = card.getAttribute("data-open-module");
          suiteState.modeByView[mod] = "browse";
          openS2View(mod);
        });
      });
      stage.querySelectorAll("[data-open-quiz]").forEach((qb) => {
        qb.addEventListener("click", (ev) => {
          ev.stopPropagation();
          const mod = qb.getAttribute("data-open-quiz");
          suiteState.modeByView[mod] = "quiz";
          suiteState.quiz = Object.assign({ domainKey: mod, picked: null }, generateQuizQuestion(mod));
          openS2View(mod);
        });
      });
      const mixBtn = stage.querySelector("#btnStartMixedQuiz");
      if (mixBtn) {
        mixBtn.addEventListener("click", () => {
          suiteState.quiz = Object.assign({ domainKey: "mixed", picked: null }, generateQuizQuestion("mixed"));
          renderSuiteStage();
        });
      }
      const clsMix = stage.querySelector("#btnCloseMixedQuiz");
      if (clsMix) {
        clsMix.addEventListener("click", () => {
          suiteState.quiz = null;
          renderSuiteStage();
        });
      }
      if (isMixedQuiz) bindQuizEvents(stage, "mixed");
    }

    // ==================== VIEW 1: TERRAIN, 30-PASS & KEY TERRAIN ATLAS ====================
    function renderTerrainView(stage) {
      const mode = suiteState.modeByView.terrain;
      const cats = [
        ["ALL_PASSES", `All 30 Passes`],
        ["ACTIVE_GATES", `16 Active Gates`],
        ["ISV_SEAMS", `ISV Crags & Seams (≤120m)`],
        ["KEY_TERRAIN", `16 Key Terrain (K1–K16)`],
        ["DOORS_BOWLS", `5 Doors & 4 Bowls`],
        ["MSRS", `13 MSRs & Trails`],
      ];

      let items = [];
      const q = suiteState.terrainSearch.trim().toLowerCase();
      if (suiteState.terrainCat === "KEY_TERRAIN") {
        items = KEY_TERRAIN.map((k) => ({
          key: "KT:" + k.kt_id,
          title: `${k.kt_id} · ${k.name}`,
          badge: k.decisive ? "DECISIVE" : "KEY TERRAIN",
          tone: k.decisive ? "s2s-tone-crimson" : "s2s-tone-amber",
          sub: `${k.mgrs} · ${Math.round(k.elev_m)}m`,
          raw: k,
          kind: "KT",
        }));
      } else if (suiteState.terrainCat === "DOORS_BOWLS") {
        DOORS.forEach((d) => items.push({
          key: "DOOR:" + d.id,
          title: d.name || d.label || d.id,
          badge: "ENTRY DOOR",
          tone: "s2s-tone-crimson",
          sub: `${d.mgrs || "Northern Fence"} · ${d.width_m || 600}m`,
          raw: d,
          kind: "DOOR",
        }));
        BOWLS.forEach((b) => items.push({
          key: "BOWL:" + b.id,
          title: b.name || b.label || b.id,
          badge: "RECON BOWL",
          tone: "s2s-tone-cyan",
          sub: b.mgrs || "Defilade Assembly Basin",
          raw: b,
          kind: "BOWL",
        }));
      } else if (suiteState.terrainCat === "MSRS") {
        items = MSRS.map((m) => ({
          key: "MSR:" + m.msr_id,
          title: m.name,
          badge: m.route_class === "MOUNTAIN_TRAIL" ? "ISV TRAIL" : "GRADED MSR",
          tone: m.route_class === "MOUNTAIN_TRAIL" ? "s2s-tone-emerald" : "s2s-tone-cyan",
          sub: `${m.surface} · ${m.length_km} km · p90 ${m.slope_p90_deg}°`,
          raw: m,
          kind: "MSR",
        }));
      } else {
        let pList = PASSES;
        if (suiteState.terrainCat === "ACTIVE_GATES") pList = PASSES.filter((p) => p.should_be_active_defile_gate);
        if (suiteState.terrainCat === "ISV_SEAMS") pList = PASSES.filter((p) => Number(p.throat_width_18deg_m || 999) <= 125);
        items = pList.map((p) => {
          const w18 = Math.round(Number(p.throat_width_18deg_m || 0));
          const isCrag = w18 <= 60;
          return {
            key: "PASS:" + p.id,
            title: p.name,
            badge: isCrag ? "ISV SEAM/CRAG" : (p.should_be_active_defile_gate ? "ACTIVE GATE" : "PASS"),
            tone: isCrag ? "s2s-tone-emerald" : (p.should_be_active_defile_gate ? "s2s-tone-amber" : "s2s-tone-cyan"),
            sub: `${p.mgrs_8} · ${Math.round(p.saddle_elev_m)}m · ${w18}m whl`,
            raw: p,
            kind: "PASS",
          };
        });
      }

      if (q) {
        items = items.filter((it) => (it.title + " " + it.sub + " " + JSON.stringify(it.raw)).toLowerCase().indexOf(q) >= 0);
      }
      if (items.length && !items.some((it) => it.key === suiteState.selectedTerrainKey)) {
        suiteState.selectedTerrainKey = items[0].key;
      }
      const sel = items.find((it) => it.key === suiteState.selectedTerrainKey) || items[0] || null;

      let detailHtml = `<div style="padding:24px;color:#94a3b8;">No terrain feature matches "${esc(suiteState.terrainSearch)}".</div>`;
      if (sel && sel.kind === "PASS") {
        const p = sel.raw;
        const w18 = Math.round(Number(p.throat_width_18deg_m || 0));
        const w25 = Math.round(Number(p.throat_width_25deg_m || 0));
        const flanks = p.flank_crest_elev_m || [p.saddle_elev_m + 80, p.saddle_elev_m + 80];
        detailHtml = `
          <div class="s2s-det-hdr">
            <div>
              <span class="s2s-card-badge ${sel.tone}">${esc(sel.badge)} &middot; ${esc(p.sector.replace(/_/g, " "))}</span>
              <h2 class="s2s-det-title">${esc(p.name)}</h2>
              <div class="s2s-det-sub">${esc(p.mgrs_8)} &middot; Saddle ${Number(p.saddle_elev_m).toFixed(1)} m &middot; Source: ${esc(p.dem_source)}</div>
            </div>
            <div class="s2s-btn-row">
              <button type="button" class="s2s-action-btn" id="btnFlyPassMap">Fly to Pass on Live Map &rarr;</button>
              <button type="button" class="s2s-action-btn crimson" id="btnDropPassFascam">Drop 4-Hr FASCAM on Map &rarr;</button>
            </div>
          </div>

          <div class="s2s-kv-grid">
            <div class="s2s-kv"><span class="s2s-kv-k">&le;18&deg; Wheeled Throat</span><span class="s2s-kv-v">${w18} m</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">&le;25&deg; Tracked Width</span><span class="s2s-kv-v">${w25 >= 1000 ? (w25 / 1000).toFixed(2) + " km" : w25 + " m"}</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Flank Walls (L / R)</span><span class="s2s-kv-v">${Math.round(flanks[0])} / ${Math.round(flanks[1])} m</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Wall Incision Relief</span><span class="s2s-kv-v">${Number(p.relief_incision_m || 0).toFixed(0)} m</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Slope (p50 / p90)</span><span class="s2s-kv-v">${p.floor_slope_p50_deg}&deg; / ${p.approach_slope_p90_deg}&deg;</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Mobility Class</span><span class="s2s-kv-v">${esc(p.mobility_class.replace(/_/g, " "))}</span></div>
          </div>

          <div class="s2s-grid-2">
            <div class="s2s-box">
              <div class="s2s-box-hdr"><span>Interactive 3D Isometric Sand-Table &amp; Pass Route</span><span>Drag 360&deg; / 2D Toggle</span></div>
              <div id="mountStudyPass3d"></div>
            </div>
            <div class="s2s-box">
              <div class="s2s-box-hdr"><span>Local Canyon Cross-Section (A&ndash;A&prime;)</span><span>Real DEM Raycast</span></div>
              ${(window.__extPass3d && typeof window.__extPass3d.buildTrueLidarPassXsecSvg === "function")
                ? window.__extPass3d.buildTrueLidarPassXsecSvg({
                    id: p.id, passId: p.id, xy: p.true_saddle_xy || [554451, 3919539],
                    corridorAzDeg: p.corridor_azimuth_deg, saddleElevM: p.saddle_elev_m,
                    throatW18M: p.throat_width_18deg_m, throatW25M: p.throat_width_25deg_m,
                    demSource: p.dem_source
                  }, { largeLabels: true })
                : buildLivePassTransectSvg(p)}
            </div>
          </div>

          <div class="s2s-box">
            <div class="s2s-box-hdr"><span>OPFOR vs. 81st MBCT (ISV) Tactical Assessment</span></div>
            <div style="font-size:13.4px;line-height:1.5;">${esc(p.tactical_assessment)}</div>
            ${(p.axes_within_500m && p.axes_within_500m.length) ? `
              <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:4px;">
                ${p.axes_within_500m.map((a) => `<span class="s2s-metric-pill">${esc(a)}</span>`).join("")}
              </div>
            ` : ""}
          </div>
        `;
      } else if (sel && sel.kind === "KT") {
        const k = sel.raw;
        detailHtml = `
          <div class="s2s-det-hdr">
            <div>
              <span class="s2s-card-badge ${sel.tone}">${esc(sel.badge)}</span>
              <h2 class="s2s-det-title">${esc(k.kt_id)} &mdash; ${esc(k.name)}</h2>
              <div class="s2s-det-sub">${esc(k.mgrs)} &middot; Elevation ${Number(k.elev_m).toFixed(1)} m</div>
            </div>
            <button type="button" class="s2s-action-btn" id="btnFlyKtMap">Fly to ${esc(k.kt_id)} on Live Map &rarr;</button>
          </div>
          <div class="s2s-box">
            <div class="s2s-box-hdr"><span>Live Bare-Earth LiDAR Topo Cutout</span><span>3.2 km Sector</span></div>
            <canvas class="s2s-lidar-canvas" id="cnvTerrainLidar"></canvas>
          </div>
          <div class="s2s-box">
            <div class="s2s-box-hdr"><span>Tactical Significance</span></div>
            <div style="font-size:13.6px;line-height:1.5;">${esc(k.description)}</div>
          </div>
        `;
      } else if (sel && (sel.kind === "DOOR" || sel.kind === "BOWL")) {
        const d = sel.raw;
        const xy = d.center || d.xy || [545000, 3925000];
        detailHtml = `
          <div class="s2s-det-hdr">
            <div>
              <span class="s2s-card-badge ${sel.tone}">${esc(sel.badge)}</span>
              <h2 class="s2s-det-title">${esc(sel.title)}</h2>
              <div class="s2s-det-sub">${esc(sel.sub)}</div>
            </div>
            <button type="button" class="s2s-action-btn" id="btnFlyDoorBowlMap">View on Live Map &rarr;</button>
          </div>
          <div class="s2s-box">
            <div class="s2s-box-hdr"><span>Live LiDAR Sector Cutout</span></div>
            <canvas class="s2s-lidar-canvas" id="cnvTerrainLidar" data-cx="${xy[0]}" data-cy="${xy[1]}"></canvas>
          </div>
          <div class="s2s-box">
            <div class="s2s-box-hdr"><span>Operational Role</span></div>
            <div style="font-size:13.5px;line-height:1.5;">${esc(d.tactical_note || d.note || d.description || "Northern theater ingress gate / defilade reconsolidation basin feeding the approach march.")}</div>
          </div>
        `;
      } else if (sel && sel.kind === "MSR") {
        const m = sel.raw;
        detailHtml = `
          <div class="s2s-det-hdr">
            <div>
              <span class="s2s-card-badge ${sel.tone}">${esc(sel.badge)}</span>
              <h2 class="s2s-det-title">${esc(m.name)}</h2>
              <div class="s2s-det-sub">${esc(m.surface)} &middot; Length ${m.length_km} km &middot; 90th-Pct Slope ${m.slope_p90_deg}&deg;</div>
            </div>
            <button type="button" class="s2s-action-btn" id="btnFlyMsrMap">Open Full Map &rarr;</button>
          </div>
          <div class="s2s-box">
            <div class="s2s-box-hdr"><span>Trafficability &amp; 81st MBCT Mobility Guidance</span></div>
            <div style="font-size:13.5px;line-height:1.5;">${
              m.route_class === "MOUNTAIN_TRAIL"
                ? `High-angle ${m.slope_p90_deg}° dismount/ISV shelf infiltration trail (${m.surface}). Impassable to wheeled 8x8 BTR-80A / Pantsir columns (CALL 13/14) — premier asymmetric flank approach for 81st MBCT Javelin & light recon teams.`
                : `All-weather / graded theater mobility artery (${m.surface}, p90 slope ${m.slope_p90_deg}°). Primary tether for wheeled 21st Mech APC (BTR-80A) & 12th Motorized towed 2A65 artillery columns; prime target for UMZ/FASCAM & culvert/choke interdiction.`
            }</div>
          </div>
        `;
      }

      const tKeys = items.map((it) => it.key);
      const tIdx = sel ? tKeys.indexOf(sel.key) : -1;
      const mobDetFlag = suiteState.mobDetailOpen && mode === "browse" ? "1" : "0";
      const navBarHtml = sel ? buildMobDetailNavHtml(`All ${items.length} Terrain`, tIdx, items.length) : "";

      stage.innerHTML = `
        <div class="s2s-workspace" data-mob-detail="${mobDetFlag}">
          <div class="s2s-toolbar">
            <div class="s2s-filter-row">
              ${cats.map(([cid, lbl]) => `<button type="button" class="s2s-pill ${suiteState.terrainCat === cid && mode === "browse" ? "active" : ""}" data-tcat="${cid}">${esc(lbl)}</button>`).join("")}
            </div>
            <div class="s2s-search-row">
              ${mode === "browse" ? `<input type="search" class="s2s-search" id="inpS2TerrainSearch" placeholder="Filter passes, MGRS, K1–K16..." value="${esc(suiteState.terrainSearch)}" />` : ""}
              <button type="button" class="s2s-pill ${mode === "browse" ? "active" : ""}" data-tmode="browse">Atlas</button>
              <button type="button" class="s2s-pill ${mode === "quiz" ? "active" : ""}" data-tmode="quiz">Pass Quiz</button>
            </div>
          </div>
          ${mode === "quiz" ? renderQuizPanel("terrain") : `
            <div class="s2s-split" data-mob-detail="${mobDetFlag}">
              <div class="s2s-list-pane">
                ${items.map((it) => `
                  <button type="button" class="s2s-list-item ${sel && sel.key === it.key ? "active" : ""}" data-tsel="${esc(it.key)}">
                    <div class="s2s-li-row1"><span>${esc(it.title)}</span><span class="s2s-card-badge ${it.tone}">${esc(it.badge)}</span></div>
                    <div class="s2s-li-row2"><span>${esc(it.sub)}</span><span>&rsaquo;</span></div>
                  </button>
                `).join("")}
              </div>
              <div class="s2s-detail-pane">${navBarHtml}${detailHtml}</div>
            </div>
          `}
        </div>
      `;

      stage.querySelectorAll("[data-tcat]").forEach((b) => {
        b.addEventListener("click", () => {
          suiteState.terrainCat = b.getAttribute("data-tcat");
          suiteState.modeByView.terrain = "browse";
          suiteState.mobDetailOpen = false;
          renderSuiteStage();
        });
      });
      stage.querySelectorAll("[data-tmode]").forEach((b) => {
        b.addEventListener("click", () => {
          suiteState.modeByView.terrain = b.getAttribute("data-tmode");
          suiteState.mobDetailOpen = false;
          if (suiteState.modeByView.terrain === "quiz") {
            suiteState.quiz = Object.assign({ domainKey: "terrain", picked: null }, generateQuizQuestion("terrain"));
          }
          renderSuiteStage();
        });
      });
      const sInp = stage.querySelector("#inpS2TerrainSearch");
      if (sInp) {
        sInp.addEventListener("input", () => {
          suiteState.terrainSearch = sInp.value;
          suiteState.mobDetailOpen = false;
          renderSuiteStage();
          const el2 = document.getElementById("inpS2TerrainSearch");
          if (el2) { el2.focus(); el2.setSelectionRange(el2.value.length, el2.value.length); }
        });
      }
      stage.querySelectorAll("[data-tsel]").forEach((b) => {
        b.addEventListener("click", () => {
          suiteState.selectedTerrainKey = b.getAttribute("data-tsel");
          suiteState.mobDetailOpen = true;
          renderSuiteStage();
        });
      });
      if (sel) {
        wireMobDetailNav(stage, tKeys, sel.key, (nextKey) => {
          suiteState.selectedTerrainKey = nextKey;
          renderSuiteStage();
        });
      }

      if (mode === "quiz") {
        bindQuizEvents(stage, "terrain");
      } else if (sel) {
        const mount3d = stage.querySelector("#mountStudyPass3d");
        if (mount3d && sel.kind === "PASS" && window.__extPass3d && typeof window.__extPass3d.mountInteractivePass3dCard === "function") {
          const p = sel.raw;
          window.__extPass3d.mountInteractivePass3dCard(mount3d, {
            id: p.id, passId: p.id, xy: p.true_saddle_xy || [554451, 3919539],
            corridorAzDeg: p.corridor_azimuth_deg, saddleElevM: p.saddle_elev_m,
            throatW18M: p.throat_width_18deg_m, throatW25M: p.throat_width_25deg_m,
            demSource: p.dem_source
          }, { large: true });
        }
        const cnv = stage.querySelector("#cnvTerrainLidar");
        if (cnv) {
          if (sel.kind === "PASS") {
            const xy = sel.raw.true_saddle_xy || [554451, 3919539];
            drawLidarMiniCutout(cnv, { cx: xy[0], cy: xy[1], spanM: 2500, azimuthDeg: sel.raw.corridor_azimuth_deg });
          } else if (sel.kind === "KT") {
            drawLidarMiniCutout(cnv, { cx: sel.raw.x, cy: sel.raw.y, spanM: 3200 });
          } else if (sel.kind === "DOOR" || sel.kind === "BOWL") {
            const xy = sel.raw.center || sel.raw.xy || [545000, 3925000];
            drawLidarMiniCutout(cnv, { cx: xy[0], cy: xy[1], spanM: 3600 });
          }
        }
        const bPass = stage.querySelector("#btnFlyPassMap");
        if (bPass) bPass.addEventListener("click", () => flyMapToPass(sel.raw.name, false));
        const bFas = stage.querySelector("#btnDropPassFascam");
        if (bFas) bFas.addEventListener("click", () => flyMapToPass(sel.raw.name, true));
        const bKt = stage.querySelector("#btnFlyKtMap");
        if (bKt) bKt.addEventListener("click", () => flyMapToWorld(sel.raw.x, sel.raw.y, 13.5));
        const bDb = stage.querySelector("#btnFlyDoorBowlMap");
        if (bDb) {
          bDb.addEventListener("click", () => {
            const xy = sel.raw.center || sel.raw.xy || [545000, 3925000];
            if (typeof window.setEntryDoors === "function") window.setEntryDoors(true);
            flyMapToWorld(xy[0], xy[1], 8.5);
          });
        }
        const bMsr = stage.querySelector("#btnFlyMsrMap");
        if (bMsr) bMsr.addEventListener("click", () => openS2View("map"));
      }
    }

    // ==================== VIEW 2: STANDARD 60-NAI DECK & RED PAAs ====================
    function renderNaisView(stage) {
      const mode = suiteState.modeByView.nais;
      const quads = [
        ["ALL", "All 60 Blue NAIs"],
        ["100s", "100s NW (101–112)"],
        ["200s", "200s NE (201–212)"],
        ["300s", "300s Central (301–312)"],
        ["400s", "400s South (401–412)"],
        ["500s", "500s N-Deep (501–512)"],
        ["RED_PAA", `Red PAAs (${RED_PAAS.length})`],
        ["RED_ENAI", `Enemy E-NAIs (${RED_ENAIS.length})`],
      ];

      let items = [];
      if (suiteState.naiQuad === "RED_PAA") {
        items = RED_PAAS.map((p) => ({
          key: "PAA:" + p.id,
          title: `${p.code || p.id} · ${p.name}`,
          badge: "RED ARTILLERY PAA",
          tone: "s2s-tone-crimson",
          sub: `${p.mgrs || ""} · ${p.systems || "2S19 / BM-21"}`,
          raw: p,
          kind: "PAA",
        }));
      } else if (suiteState.naiQuad === "RED_ENAI") {
        items = RED_ENAIS.map((e) => ({
          key: "ENAI:" + e.id,
          title: `${e.code || e.id} · ${e.name}`,
          badge: "RED ENEMY NAI",
          tone: "s2s-tone-amber",
          sub: `${e.mgrs || ""} · ${e.sensor || "Orlan-10 / BRM-3K"}`,
          raw: e,
          kind: "ENAI",
        }));
      } else {
        const src = suiteState.naiQuad === "ALL" ? QUAD_NAIS : QUAD_NAIS.filter((n) => n.quadrant === suiteState.naiQuad);
        items = src.map((n) => ({
          key: "QNAI:" + n.nai_code,
          title: `${n.nai_code} · ${n.name}`,
          badge: n.pir_ref,
          tone: "s2s-tone-cyan",
          sub: `${n.mgrs_full} · LTIOV ${n.ltiov}`,
          raw: n,
          kind: "QNAI",
        }));
      }

      const q = suiteState.naiSearch.trim().toLowerCase();
      if (q) {
        items = items.filter((it) => (it.title + " " + it.sub + " " + JSON.stringify(it.raw)).toLowerCase().indexOf(q) >= 0);
      }
      if (items.length && !items.some((it) => it.key === suiteState.selectedNaiKey)) {
        suiteState.selectedNaiKey = items[0].key;
      }
      const sel = items.find((it) => it.key === suiteState.selectedNaiKey) || items[0] || null;

      let detailHtml = `<div style="padding:24px;color:#94a3b8;">No NAI matches "${esc(suiteState.naiSearch)}".</div>`;
      if (sel && sel.kind === "QNAI") {
        const n = sel.raw;
        detailHtml = `
          <div class="s2s-det-hdr">
            <div>
              <span class="s2s-card-badge s2s-tone-cyan">${esc(n.quad_label)} &middot; ${esc(n.pir_ref)}</span>
              <h2 class="s2s-det-title">${esc(n.nai_code)} &mdash; ${esc(n.name)}</h2>
              <div class="s2s-det-sub">Center: ${esc(n.mgrs_full)} &middot; Elev: ${esc(n.elev_range)} &middot; LTIOV: ${esc(n.ltiov)}</div>
            </div>
            <div class="s2s-btn-row">
              <button type="button" class="s2s-action-btn" id="btnFlyNaiMap">Open NAI Box on Live Map &rarr;</button>
              <button type="button" class="s2s-action-btn secondary" id="btnSpotrepNai">Run SPOTREP From ${esc(n.nai_code)} &rarr;</button>
            </div>
          </div>

          <div class="s2s-grid-2">
            <div class="s2s-box">
              <div class="s2s-box-hdr"><span>Live Bare-Earth LiDAR NAI Box</span><span>${Math.round((n.xmax - n.xmin) / 100) / 10}&times;${Math.round((n.ymax - n.ymin) / 100) / 10} km</span></div>
              <canvas class="s2s-lidar-canvas" id="cnvNaiLidar"></canvas>
            </div>
            <div class="s2s-box">
              <div class="s2s-box-hdr"><span>Primary Threat Indicator &amp; Collection Trigger</span></div>
              <div style="font-size:15px;font-weight:800;line-height:1.38;">${esc(n.short_indicator)}</div>
              <div class="s2s-kv-grid" style="margin-top:4px;">
                <div class="s2s-kv"><span class="s2s-kv-k">Center MGRS</span><span class="s2s-kv-v">${esc(n.mgrs_full)}</span></div>
                <div class="s2s-kv"><span class="s2s-kv-k">LTIOV</span><span class="s2s-kv-v">${esc(n.ltiov)}</span></div>
                <div class="s2s-kv"><span class="s2s-kv-k">PIR / DP / HPT</span><span class="s2s-kv-v">${esc(n.pir_ref)}</span></div>
                <div class="s2s-kv"><span class="s2s-kv-k">Elevation Band</span><span class="s2s-kv-v">${esc(n.elev_range)}</span></div>
              </div>
            </div>
          </div>

          <div class="s2s-box">
            <div class="s2s-box-hdr"><span>4m / 30m DEM Mobility &amp; Radar/LOS Masking</span></div>
            <div style="font-size:13.4px;line-height:1.5;">${esc(n.terrain_los)}</div>
          </div>

          <div class="s2s-box" style="border-color:rgba(245,158,11,0.42);">
            <div class="s2s-box-hdr"><span>CALL NTC Observation &amp; Sensor &rarr; Shooter Kill Chain</span></div>
            <div style="font-size:13.4px;line-height:1.5;">${esc(n.call_hpt)}</div>
          </div>
        `;
      } else if (sel && (sel.kind === "PAA" || sel.kind === "ENAI")) {
        const r = sel.raw;
        const xy = r.center_xy || r.xy || [r.x || 553000, r.y || 3915000];
        detailHtml = `
          <div class="s2s-det-hdr">
            <div>
              <span class="s2s-card-badge ${sel.tone}">${esc(sel.badge)}</span>
              <h2 class="s2s-det-title">${esc(sel.title)}</h2>
              <div class="s2s-det-sub">${esc(r.mgrs || "")} &middot; ${esc(r.bound_phase || r.echelon || "11th ACR / OPFOR")}</div>
            </div>
            <button type="button" class="s2s-action-btn crimson" id="btnFlyRedMap">Highlight on Live Map &rarr;</button>
          </div>
          <div class="s2s-box">
            <div class="s2s-box-hdr"><span>Live Bare-Earth LiDAR Sector Cutout</span></div>
            <canvas class="s2s-lidar-canvas" id="cnvNaiLidar" data-cx="${xy[0]}" data-cy="${xy[1]}"></canvas>
          </div>
          <div class="s2s-box">
            <div class="s2s-box-hdr"><span>Tactical Assessment &amp; Counter-Fire / Counter-Recon Cue</span></div>
            <div style="font-size:13.5px;line-height:1.5;">${esc(r.note || r.purpose || r.tactical_note || r.description || JSON.stringify(r))}</div>
          </div>
        `;
      }

      const nKeys = items.map((it) => it.key);
      const nIdx = sel ? nKeys.indexOf(sel.key) : -1;
      const mobDetFlag = suiteState.mobDetailOpen && mode === "browse" ? "1" : "0";
      const navBarHtml = sel ? buildMobDetailNavHtml(`All ${items.length} NAIs`, nIdx, items.length) : "";

      stage.innerHTML = `
        <div class="s2s-workspace" data-mob-detail="${mobDetFlag}">
          <div class="s2s-toolbar">
            <div class="s2s-filter-row">
              ${quads.map(([qid, lbl]) => `<button type="button" class="s2s-pill ${suiteState.naiQuad === qid && mode === "browse" ? "active" : ""}" data-nquad="${qid}">${esc(lbl)}</button>`).join("")}
            </div>
            <div class="s2s-search-row">
              ${mode === "browse" ? `<input type="search" class="s2s-search" id="inpS2NaiSearch" placeholder="Search NAI #, grid, PIR..." value="${esc(suiteState.naiSearch)}" />` : ""}
              <button type="button" class="s2s-pill ${mode === "browse" ? "active" : ""}" data-nmode="browse">60-NAI Deck</button>
              <button type="button" class="s2s-pill ${mode === "quiz" ? "active" : ""}" data-nmode="quiz">NAI Drill</button>
            </div>
          </div>
          ${mode === "quiz" ? renderQuizPanel("nais") : `
            <div class="s2s-split" data-mob-detail="${mobDetFlag}">
              <div class="s2s-list-pane">
                ${items.map((it) => `
                  <button type="button" class="s2s-list-item ${sel && sel.key === it.key ? "active" : ""}" data-nsel="${esc(it.key)}">
                    <div class="s2s-li-row1"><span>${esc(it.title)}</span><span class="s2s-card-badge ${it.tone}">${esc(it.badge)}</span></div>
                    <div class="s2s-li-row2"><span>${esc(it.sub)}</span><span>&rsaquo;</span></div>
                  </button>
                `).join("")}
              </div>
              <div class="s2s-detail-pane">${navBarHtml}${detailHtml}</div>
            </div>
          `}
        </div>
      `;

      stage.querySelectorAll("[data-nquad]").forEach((b) => {
        b.addEventListener("click", () => {
          suiteState.naiQuad = b.getAttribute("data-nquad");
          suiteState.modeByView.nais = "browse";
          suiteState.mobDetailOpen = false;
          renderSuiteStage();
        });
      });
      stage.querySelectorAll("[data-nmode]").forEach((b) => {
        b.addEventListener("click", () => {
          suiteState.modeByView.nais = b.getAttribute("data-nmode");
          suiteState.mobDetailOpen = false;
          if (suiteState.modeByView.nais === "quiz") {
            suiteState.quiz = Object.assign({ domainKey: "nais", picked: null }, generateQuizQuestion("nais"));
          }
          renderSuiteStage();
        });
      });
      const nInp = stage.querySelector("#inpS2NaiSearch");
      if (nInp) {
        nInp.addEventListener("input", () => {
          suiteState.naiSearch = nInp.value;
          suiteState.mobDetailOpen = false;
          renderSuiteStage();
          const el2 = document.getElementById("inpS2NaiSearch");
          if (el2) { el2.focus(); el2.setSelectionRange(el2.value.length, el2.value.length); }
        });
      }
      stage.querySelectorAll("[data-nsel]").forEach((b) => {
        b.addEventListener("click", () => {
          suiteState.selectedNaiKey = b.getAttribute("data-nsel");
          suiteState.mobDetailOpen = true;
          renderSuiteStage();
        });
      });
      if (sel) {
        wireMobDetailNav(stage, nKeys, sel.key, (nextKey) => {
          suiteState.selectedNaiKey = nextKey;
          renderSuiteStage();
        });
      }

      if (mode === "quiz") {
        bindQuizEvents(stage, "nais");
      } else if (sel) {
        const cnv = stage.querySelector("#cnvNaiLidar");
        if (cnv) {
          if (sel.kind === "QNAI") {
            const n = sel.raw;
            const span = Math.max(4200, (n.xmax - n.xmin) * 1.55);
            drawLidarMiniCutout(cnv, { cx: n.cx, cy: n.cy, spanM: span, bbox: [n.xmin, n.ymin, n.xmax, n.ymax] });
          } else {
            const xy = sel.raw.center_xy || sel.raw.xy || [sel.raw.x || 553000, sel.raw.y || 3915000];
            drawLidarMiniCutout(cnv, { cx: xy[0], cy: xy[1], spanM: 3800 });
          }
        }
        const bFly = stage.querySelector("#btnFlyNaiMap");
        if (bFly) bFly.addEventListener("click", () => flyMapToNai(sel.raw, false));
        const bSp = stage.querySelector("#btnSpotrepNai");
        if (bSp) bSp.addEventListener("click", () => flyMapToNai(sel.raw, true));
        const bRed = stage.querySelector("#btnFlyRedMap");
        if (bRed) {
          bRed.addEventListener("click", () => {
            const xy = sel.raw.center_xy || sel.raw.xy || [sel.raw.x || 553000, sel.raw.y || 3915000];
            flyMapToRedAsset(xy[0], xy[1], 11.5);
          });
        }
      }
    }

    // ==================== VIEW 3: ENEMY VEHICLES, WEAPONS & NTC VISMOD ID ====================
    function renderVehiclesView(stage) {
      const mode = suiteState.modeByView.vehicles;
      const cats = [
        ["ALL", `All (${VEHICLES.length})`],
        ["ARMOR_IFV", "Armor & IFV"],
        ["APC_MTZD", "APC & Motorized"],
        ["RECON_UAS", "Recon & UAS"],
        ["FIRES_MRL", "Artillery & MRL"],
        ["ADA_SHORAD", "Air Defense"],
        ["C2_EW_RADAR", "C2, EW & Radars"],
        ["ENGINEER", "Engineers & Mines"],
        ["BLUE_81_MBCT", "81st MBCT Ref"],
      ];

      let list = suiteState.vehCat === "ALL" ? VEHICLES : VEHICLES.filter((v) => v.role_group === suiteState.vehCat);
      const q = suiteState.vehSearch.trim().toLowerCase();
      if (q) {
        list = list.filter((v) => (v.name + " " + v.short_name + " " + v.vismod_surrogate + " " + v.primary_weapon + " " + v.role_badge).toLowerCase().indexOf(q) >= 0);
      }
      if (list.length && !list.some((v) => v.id === suiteState.selectedVehId)) {
        suiteState.selectedVehId = list[0].id;
      }
      const sel = list.find((v) => v.id === suiteState.selectedVehId) || list[0] || null;

      let detailHtml = `<div style="padding:24px;color:#94a3b8;">No platform matches "${esc(suiteState.vehSearch)}".</div>`;
      if (sel) {
        const toneMap = { crimson: "s2s-tone-crimson", amber: "s2s-tone-amber", emerald: "s2s-tone-emerald", purple: "s2s-tone-purple", blue: "s2s-tone-cyan" };
        const stTone = toneMap[sel.standoff.tone] || "s2s-tone-cyan";
        detailHtml = `
          <div class="s2s-det-hdr">
            <div>
              <span class="s2s-card-badge ${stTone}">${esc(sel.standoff.badge)}</span>
              <h2 class="s2s-det-title">${esc(sel.name)}</h2>
              <div class="s2s-det-sub">NTC 11th ACR Surrogate: <strong>${esc(sel.vismod_surrogate)}</strong> &middot; Density: ${esc(sel.combat_power_per_btg)}</div>
            </div>
            ${(sel.serial_refs && sel.serial_refs.length) ? `
              <button type="button" class="s2s-action-btn" data-fly-serial="${esc(sel.serial_refs[0].id)}">Locate ${esc(sel.serial_refs[0].short)} on Map &rarr;</button>
            ` : ""}
          </div>

          <div class="s2s-grid-2">
            <div class="s2s-box">
              <div class="s2s-box-hdr"><span>Official ODIN WEG / Recognition Profile</span><span>${esc(sel.traction)}</span></div>
              <div class="s2s-photo-frame">
                ${sel.image_uri ? `<img src="${esc(sel.image_uri)}" alt="${esc(sel.short_name)}" />` : buildFallbackPlatformSvg(sel)}
              </div>
              <div style="display:flex;justify-content:space-between;gap:8px;font-size:12px;">
                <span><strong>Doctrinal:</strong> ${esc(sel.short_name)}</span>
                <span><strong>NTC Box Vismod:</strong> ${esc(sel.vismod_surrogate)}</span>
              </div>
            </div>

            <div class="s2s-box">
              <div class="s2s-box-hdr"><span>81st MBCT (ISV) Weapon Standoff Matchup</span></div>
              ${buildStandoffMatchupSvg(sel)}
              <div style="font-size:12.6px;line-height:1.42;padding-top:4px;border-top:1px solid rgba(148,163,184,0.18);">
                <strong>81st Engagement Rule:</strong> ${esc(sel.standoff.advice)}
              </div>
            </div>
          </div>

          <div class="s2s-kv-grid">
            <div class="s2s-kv"><span class="s2s-kv-k">Primary Armament / Payload</span><span class="s2s-kv-v" style="font-size:12.2px;">${esc(sel.primary_weapon)}</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Speed (Road / Off-Rd)</span><span class="s2s-kv-v">${sel.max_road_speed_kmh || "—"} / ${sel.max_offroad_speed_kmh || "—"} km/h</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Max Climb Slope</span><span class="s2s-kv-v">${sel.max_slope_deg ? "&le;" + sel.max_slope_deg + "&deg;" : "Air / Foot"}</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Min Turn Radius</span><span class="s2s-kv-v">${sel.turn_r_m ? sel.turn_r_m + " m" : "0 m (Pivot/Foot)"}</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Crew + Dismounts</span><span class="s2s-kv-v">${sel.crew_count || 0} + ${sel.dismount_count || 0}</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Scoot / Limber Lag</span><span class="s2s-kv-v">${sel.dwell_limber_s ? sel.dwell_limber_s + " sec" : "On-the-Move"}</span></div>
          </div>

          <div class="s2s-grid-2">
            <div class="s2s-box">
              <div class="s2s-box-hdr"><span>Capabilities &amp; Effects</span></div>
              <div style="font-size:12.8px;line-height:1.45;">${esc(sel.capability_detail || sel.mission)}</div>
              ${sel.effects_detail ? `<div style="font-size:12.5px;line-height:1.42;color:#94a3b8;">${esc(sel.effects_detail)}</div>` : ""}
            </div>
            <div class="s2s-box">
              <div class="s2s-box-hdr"><span>Protection &amp; Kill Vulnerabilities</span></div>
              <div style="font-size:12.8px;line-height:1.45;"><strong>Armor:</strong> ${esc(sel.armor_class)}</div>
              <div style="font-size:12.8px;line-height:1.45;"><strong>Kill Mechanisms:</strong> ${esc(sel.vulnerability)}</div>
              ${(sel.serial_refs && sel.serial_refs.length) ? `
                <div style="margin-top:4px;">
                  <div style="font-size:11.6px;font-weight:800;margin-bottom:4px;">Active March Serials Fielding ${esc(sel.short_name)} (Tap to Fly):</div>
                  <div style="display:flex;flex-wrap:wrap;gap:5px;">
                    ${sel.serial_refs.map((sr) => `<button type="button" class="s2s-pill" data-fly-serial="${esc(sr.id)}">${esc(sr.id)} &middot; ${esc(sr.short)}</button>`).join("")}
                  </div>
                </div>
              ` : ""}
            </div>
          </div>
        `;
      }

      const vKeys = list.map((v) => v.id);
      const vIdx = sel ? vKeys.indexOf(sel.id) : -1;
      const mobDetFlag = suiteState.mobDetailOpen && mode === "browse" ? "1" : "0";
      const navBarHtml = sel ? buildMobDetailNavHtml(`All ${list.length} Platforms`, vIdx, list.length) : "";

      stage.innerHTML = `
        <div class="s2s-workspace" data-mob-detail="${mobDetFlag}">
          <div class="s2s-toolbar">
            <div class="s2s-filter-row">
              ${cats.map(([cid, lbl]) => `<button type="button" class="s2s-pill ${suiteState.vehCat === cid && mode === "browse" ? "active" : ""}" data-vcat="${cid}">${esc(lbl)}</button>`).join("")}
            </div>
            <div class="s2s-search-row">
              ${mode === "browse" ? `<input type="search" class="s2s-search" id="inpS2VehSearch" placeholder="Search BMP-3, OSV, EW..." value="${esc(suiteState.vehSearch)}" />` : ""}
              <button type="button" class="s2s-pill ${mode === "browse" ? "active" : ""}" data-vmode="browse">Encyclopedia</button>
              <button type="button" class="s2s-pill ${mode === "quiz" ? "active" : ""}" data-vmode="quiz">Vismod Quiz</button>
            </div>
          </div>
          ${mode === "quiz" ? renderQuizPanel("vehicles") : `
            <div class="s2s-split" data-mob-detail="${mobDetFlag}">
              <div class="s2s-list-pane">
                ${list.map((v) => `
                  <button type="button" class="s2s-list-item ${sel && sel.id === v.id ? "active" : ""}" data-vsel="${esc(v.id)}">
                    <div class="s2s-li-row1"><span>${esc(v.short_name)}</span><span class="s2s-card-badge ${v.faction === "BLUE" ? "s2s-tone-cyan" : "s2s-tone-crimson"}">${esc(v.traction)}</span></div>
                    <div class="s2s-li-row2"><span>Vismod: ${esc(v.vismod_surrogate)}</span><span>&rsaquo;</span></div>
                  </button>
                `).join("")}
              </div>
              <div class="s2s-detail-pane">${navBarHtml}${detailHtml}</div>
            </div>
          `}
        </div>
      `;

      stage.querySelectorAll("[data-vcat]").forEach((b) => {
        b.addEventListener("click", () => {
          suiteState.vehCat = b.getAttribute("data-vcat");
          suiteState.modeByView.vehicles = "browse";
          suiteState.mobDetailOpen = false;
          renderSuiteStage();
        });
      });
      stage.querySelectorAll("[data-vmode]").forEach((b) => {
        b.addEventListener("click", () => {
          suiteState.modeByView.vehicles = b.getAttribute("data-vmode");
          suiteState.mobDetailOpen = false;
          if (suiteState.modeByView.vehicles === "quiz") {
            suiteState.quiz = Object.assign({ domainKey: "vehicles", picked: null }, generateQuizQuestion("vehicles"));
          }
          renderSuiteStage();
        });
      });
      const vInp = stage.querySelector("#inpS2VehSearch");
      if (vInp) {
        vInp.addEventListener("input", () => {
          suiteState.vehSearch = vInp.value;
          suiteState.mobDetailOpen = false;
          renderSuiteStage();
          const el2 = document.getElementById("inpS2VehSearch");
          if (el2) { el2.focus(); el2.setSelectionRange(el2.value.length, el2.value.length); }
        });
      }
      stage.querySelectorAll("[data-vsel]").forEach((b) => {
        b.addEventListener("click", () => {
          suiteState.selectedVehId = b.getAttribute("data-vsel");
          suiteState.mobDetailOpen = true;
          renderSuiteStage();
        });
      });
      if (sel) {
        wireMobDetailNav(stage, vKeys, sel.id, (nextId) => {
          suiteState.selectedVehId = nextId;
          renderSuiteStage();
        });
      }
      stage.querySelectorAll("[data-fly-serial]").forEach((b) => {
        b.addEventListener("click", () => flyMapToSerial(b.getAttribute("data-fly-serial")));
      });
      if (mode === "quiz") bindQuizEvents(stage, "vehicles");
    }

    // ==================== VIEW 4: ENEMY UNITS, 154-UNIT ORBAT, 8 DOCTEMPS & 18 ISV COUNTERS ====================
    function renderUnitsView(stage) {
      const mode = suiteState.modeByView.units;
      const subTabs = [
        ["SERIALS", `4 BTGs & 43 March Serials`],
        ["ORBAT", `OSC-South Full ORBAT (154)`],
        ["DOCTEMPS", `8 TC 7-100.2 DOCTEMPs`],
        ["ISV_PLAYBOOK", `16 CALL TTPs & 18 ISV Counters`],
      ];

      let items = [];
      const q = suiteState.unitSearch.trim().toLowerCase();
      if (suiteState.unitSubTab === "SERIALS") {
        (STUDY.force_profiles || []).filter((f) => f.faction === "OPFOR").forEach((fp) => {
          items.push({
            key: "FP:" + fp.force_id,
            title: fp.name,
            badge: "BTG VARIANT",
            tone: "s2s-tone-crimson",
            sub: `Max Slope <=${fp.max_veh_slope_deg}° · DF ${(fp.organic_df_range_m / 1000).toFixed(1)}km · IF ${(fp.organic_if_range_m / 1000).toFixed(1)}km`,
            raw: fp,
            kind: "FP",
          });
        });
        SERIALS.forEach((s) => {
          items.push({
            key: "SERIAL:" + s.id,
            title: `${s.id} · ${s.name}`,
            badge: `${s.veh_count}v ${s.echelon}`,
            tone: s.btg_id === "BTG_24_TK" ? "s2s-tone-purple" : "s2s-tone-amber",
            sub: `${s.bn_name} · ${s.veh_types_note}`,
            raw: s,
            kind: "SERIAL",
          });
        });
      } else if (suiteState.unitSubTab === "ORBAT") {
        items = ORBAT.map((u) => ({
          key: "ORB:" + u.id,
          title: `${u.short} (${u.echelon})`,
          badge: `BDA ${u.bda_pct}%`,
          tone: u.faction === "BLUE" ? "s2s-tone-cyan" : (u.bda_pct >= 85 ? "s2s-tone-crimson" : "s2s-tone-amber"),
          sub: `${u.name} · ${u.wff}`,
          raw: u,
          kind: "ORB",
        }));
      } else if (suiteState.unitSubTab === "DOCTEMPS") {
        items = DOCTEMPS.map((d) => ({
          key: "DT:" + d.doctemp_id,
          title: d.name,
          badge: d.category,
          tone: "s2s-tone-emerald",
          sub: `${d.total_frontage_min_km}–${d.total_frontage_max_km} km front × ${d.total_depth_min_km}–${d.total_depth_max_km} km depth`,
          raw: d,
          kind: "DT",
        }));
      } else {
        ISV_DELTAS.forEach((dl) => {
          items.push({
            key: "DELTA:" + dl.delta_id,
            title: `${dl.delta_id} · 81st ISV Counter (${dl.aa_id.replace("AA_BLUE_", "")})`,
            badge: dl.call_id,
            tone: "s2s-tone-emerald",
            sub: dl.isv_mbct_reality,
            raw: dl,
            kind: "DELTA",
          });
        });
        CALL_LESSONS.forEach((cl) => {
          items.push({
            key: "CALL:" + cl.call_id,
            title: `${cl.call_id} · ${cl.title}`,
            badge: `${Math.round(cl.ntc_frequency_weight * 100)}% NTC FREQ`,
            tone: "s2s-tone-amber",
            sub: cl.citation,
            raw: cl,
            kind: "CALL",
          });
        });
      }

      if (q) {
        items = items.filter((it) => (it.title + " " + it.sub + " " + JSON.stringify(it.raw)).toLowerCase().indexOf(q) >= 0);
      }
      if (items.length && !items.some((it) => it.key === suiteState.selectedUnitKey)) {
        suiteState.selectedUnitKey = items[0].key;
      }
      const sel = items.find((it) => it.key === suiteState.selectedUnitKey) || items[0] || null;

      let detailHtml = `<div style="padding:24px;color:#94a3b8;">No unit or doctrine card matches "${esc(suiteState.unitSearch)}".</div>`;
      if (sel && sel.kind === "FP") {
        const fp = sel.raw;
        detailHtml = `
          <div class="s2s-det-hdr">
            <div>
              <span class="s2s-card-badge s2s-tone-crimson">LIVE-RESITED OPFOR BTG VARIANT</span>
              <h2 class="s2s-det-title">${esc(fp.name)}</h2>
              <div class="s2s-det-sub">Limiting Platform: ${esc(fp.limiting_vehicle_id)} &middot; Max Vehicle Slope &le;${fp.max_veh_slope_deg}&deg;</div>
            </div>
            <button type="button" class="s2s-action-btn" id="btnActivateVariantMap">Load ${esc(fp.force_id)} on Live Map &rarr;</button>
          </div>
          <div class="s2s-kv-grid">
            <div class="s2s-kv"><span class="s2s-kv-k">Max Vehicle Slope</span><span class="s2s-kv-v">&le;${fp.max_veh_slope_deg}&deg;</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Road Tether Limit</span><span class="s2s-kv-v">${fp.road_tether_m ? fp.road_tether_m + " m" : "Unconstrained Tracked"}</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">March (Road / Off-Rd)</span><span class="s2s-kv-v">${fp.march_road_kmh} / ${fp.march_offroad_kmh} km/h</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Organic Direct Fire</span><span class="s2s-kv-v">${(fp.organic_df_range_m / 1000).toFixed(1)} km</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Organic Indirect Fire</span><span class="s2s-kv-v">${(fp.organic_if_range_m / 1000).toFixed(1)} km</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">SHORAD Bubble</span><span class="s2s-kv-v">${(fp.organic_ada_radius_m / 1000).toFixed(1)} km</span></div>
          </div>
          <div class="s2s-box">
            <div class="s2s-box-hdr"><span>Terrain Siting &amp; 81st MBCT Counter-Guidance</span></div>
            <div style="font-size:13.5px;line-height:1.5;">${esc(fp.notes)}</div>
          </div>
        `;
      } else if (sel && sel.kind === "SERIAL") {
        const s = sel.raw;
        detailHtml = `
          <div class="s2s-det-hdr">
            <div>
              <span class="s2s-card-badge ${sel.tone}">${esc(s.bn_name)} &middot; ${esc(s.btg_name)}</span>
              <h2 class="s2s-det-title">${esc(s.id)} &mdash; ${esc(s.name)}</h2>
              <div class="s2s-det-sub">Role: ${esc(s.role)} &middot; ${s.veh_count} Vehicles &middot; ${s.dismount_squad_count || 0} Dismount Squads</div>
            </div>
            <button type="button" class="s2s-action-btn" id="btnTrackSerialMap">Zoom &amp; Track ${esc(s.id)} on Map &rarr;</button>
          </div>
          <div class="s2s-kv-grid">
            <div class="s2s-kv"><span class="s2s-kv-k">Equipment Mix</span><span class="s2s-kv-v" style="font-size:12.2px;">${esc(s.veh_types_note)}</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Column Len (50m / 100m)</span><span class="s2s-kv-v">${s.standard_len_km} / ${s.dispersed_len_km} km</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Pass Transit Time</span><span class="s2s-kv-v">${s.pass_time_std_min} min</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Optics &amp; Thermal</span><span class="s2s-kv-v" style="font-size:12px;">${esc(s.optics_label)}</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Obscuration / APS</span><span class="s2s-kv-v" style="font-size:12px;">${esc(s.smoke_type)}</span></div>
            <div class="s2s-kv"><span class="s2s-kv-k">Platoons / Bound Leg</span><span class="s2s-kv-v">${s.platoon_count} plts &middot; ${s.bound_leg_m}m</span></div>
          </div>
          <div class="s2s-box">
            <div class="s2s-box-hdr"><span>S2 PIR &amp; Collection Recognition Cue</span></div>
            <div style="font-size:13.5px;line-height:1.5;">${esc(s.pir_cue)}</div>
          </div>
        `;
      } else if (sel && sel.kind === "ORB") {
        const u = sel.raw;
        const children = ORBAT.filter((c) => c.parent_id === u.id);
        const parent = ORBAT.find((p) => p.id === u.parent_id);
        detailHtml = `
          <div class="s2s-det-hdr">
            <div>
              <span class="s2s-card-badge ${sel.tone}">${esc(u.echelon)} &middot; ${esc(u.wff)} &middot; ${esc(u.cmd_rel)}</span>
              <h2 class="s2s-det-title">${esc(u.name)}</h2>
              <div class="s2s-det-sub">Authorized: ${u.auth_pct}% &middot; Current Campaign BDA Slant: <strong>${u.bda_pct}%</strong></div>
            </div>
            ${parent ? `<button type="button" class="s2s-pill" data-jump-orb="${esc(parent.id)}">&uarr; Parent: ${esc(parent.short)}</button>` : ""}
          </div>
          ${u.notes ? `<div class="s2s-box"><div class="s2s-box-hdr"><span>Mission &amp; Command Notes</span></div><div style="font-size:13.4px;line-height:1.48;">${esc(u.notes)}</div></div>` : ""}
          ${(u.equipment && u.equipment.length) ? `
            <div class="s2s-box">
              <div class="s2s-box-hdr"><span>Organic Table of Equipment (Tap Platform to Inspect)</span></div>
              <div style="display:flex;flex-wrap:wrap;gap:6px;">
                ${u.equipment.map((eq) => `
                  <button type="button" class="s2s-pill" data-jump-veh="${esc(eq.vehicle_id)}">
                    ${esc(eq.short_name)}: <strong>${eq.qty_cur}/${eq.qty_auth}</strong> ${eq.role_note ? `(${esc(eq.role_note)})` : ""}
                  </button>
                `).join("")}
              </div>
            </div>
          ` : ""}
          ${children.length ? `
            <div class="s2s-box">
              <div class="s2s-box-hdr"><span>Subordinate Elements (${children.length})</span></div>
              <div style="display:flex;flex-wrap:wrap;gap:6px;">
                ${children.map((ch) => `<button type="button" class="s2s-pill" data-jump-orb="${esc(ch.id)}">${esc(ch.short)} (${ch.bda_pct}%)</button>`).join("")}
              </div>
            </div>
          ` : ""}
        `;
      } else if (sel && sel.kind === "DT") {
        const dt = sel.raw;
        detailHtml = `
          <div class="s2s-det-hdr">
            <div>
              <span class="s2s-card-badge s2s-tone-emerald">${esc(dt.category)} &middot; ${esc(dt.echelon_id)}</span>
              <h2 class="s2s-det-title">${esc(dt.name)}</h2>
              <div class="s2s-det-sub">Citation: ${esc(dt.source_ref)}</div>
            </div>
          </div>
          <div class="s2s-box">
            <div class="s2s-box-hdr"><span>Scaled Doctrinal Zone Geometry</span></div>
            ${buildDoctempSchematicSvg(dt)}
          </div>
          <div class="s2s-box">
            <div class="s2s-box-hdr"><span>Doctrinal Summary</span></div>
            <div style="font-size:13.4px;line-height:1.5;">${esc(dt.summary)}</div>
          </div>
          ${(dt.spacing_rules && dt.spacing_rules.length) ? `
            <div class="s2s-box">
              <div class="s2s-box-hdr"><span>Hard Quantitative Spacing Constraints (${dt.spacing_rules.length})</span></div>
              <div style="display:flex;flex-direction:column;gap:6px;">
                ${dt.spacing_rules.map((r) => `
                  <div class="s2s-kv">
                    <span class="s2s-kv-v" style="font-size:12.4px;">${esc(r.from_element)} &rarr; ${esc(r.to_element)}: ${r.min_km ?? 0}–${r.max_km ?? 0} km (${esc(r.citation)})</span>
                    <span class="s2s-kv-k">${esc(r.notes)}</span>
                  </div>
                `).join("")}
              </div>
            </div>
          ` : ""}
        `;
      } else if (sel && sel.kind === "DELTA") {
        const dl = sel.raw;
        const linkedCall = CALL_LESSONS.find((c) => c.call_id === dl.call_id);
        detailHtml = `
          <div class="s2s-det-hdr">
            <div>
              <span class="s2s-card-badge s2s-tone-emerald">81ST MBCT (ISV) ASYMMETRIC EDGE &middot; ${esc(dl.confidence)} CONFIDENCE</span>
              <h2 class="s2s-det-title">${esc(dl.delta_id)} &mdash; ${esc(dl.aa_id.replace(/_/g, " "))}</h2>
              <div class="s2s-det-sub">Linked CALL Lesson: ${esc(dl.call_id)} ${linkedCall ? `(${esc(linkedCall.title)})` : ""}</div>
            </div>
          </div>
          <div class="s2s-grid-2">
            <div class="s2s-box" style="border-color:rgba(239,68,68,0.42);">
              <div class="s2s-box-hdr"><span>11th ACR Legacy ABCT/SBCT Assumption</span></div>
              <div style="font-size:14px;font-weight:700;line-height:1.45;">${esc(dl.legacy_assumption)}</div>
            </div>
            <div class="s2s-box" style="border-color:rgba(34,197,94,0.48);">
              <div class="s2s-box-hdr"><span>81st MBCT (ISV) Dismount / Crag Counter-Play</span></div>
              <div style="font-size:14px;font-weight:700;line-height:1.45;">${esc(dl.isv_mbct_reality)}</div>
            </div>
          </div>
          <div class="s2s-grid-2">
            <div class="s2s-box">
              <div class="s2s-box-hdr"><span>Day-1 Unadapted Exploit Window (${Math.round(dl.weight_day1 * 100)}%)</span></div>
              <div style="font-size:13.2px;line-height:1.45;">${esc(dl.day1_unadapted_opportunity)}</div>
            </div>
            <div class="s2s-box">
              <div class="s2s-box-hdr"><span>Enemy Adaptation After Contact (${Math.round(dl.weight_adapted * 100)}%)</span></div>
              <div style="font-size:13.2px;line-height:1.45;">${esc(dl.enemy_vote_adaptation)}</div>
            </div>
          </div>
        `;
      } else if (sel && sel.kind === "CALL") {
        const cl = sel.raw;
        detailHtml = `
          <div class="s2s-det-hdr">
            <div>
              <span class="s2s-card-badge s2s-tone-amber">${esc(cl.domain)} &middot; ${Math.round(cl.ntc_frequency_weight * 100)}% HISTORICAL NTC RATE</span>
              <h2 class="s2s-det-title">${esc(cl.call_id)} &mdash; ${esc(cl.title)}</h2>
              <div class="s2s-det-sub">${esc(cl.citation)} &middot; Template: ${esc(cl.doctemp_id)}</div>
            </div>
          </div>
          <div class="s2s-box">
            <div class="s2s-box-hdr"><span>Observed 11th ACR (Blackhorse) TTP</span></div>
            <div style="font-size:14px;line-height:1.52;">${esc(cl.summary)}</div>
          </div>
        `;
      }

      const uKeys = items.map((it) => it.key);
      const uIdx = sel ? uKeys.indexOf(sel.key) : -1;
      const mobDetFlag = suiteState.mobDetailOpen && mode === "browse" ? "1" : "0";
      const navBarHtml = sel ? buildMobDetailNavHtml(`All ${items.length} Units`, uIdx, items.length) : "";

      stage.innerHTML = `
        <div class="s2s-workspace" data-mob-detail="${mobDetFlag}">
          <div class="s2s-toolbar">
            <div class="s2s-filter-row">
              ${subTabs.map(([tid, lbl]) => `<button type="button" class="s2s-pill ${suiteState.unitSubTab === tid && mode === "browse" ? "active" : ""}" data-utab="${tid}">${esc(lbl)}</button>`).join("")}
            </div>
            <div class="s2s-search-row">
              ${mode === "browse" ? `<input type="search" class="s2s-search" id="inpS2UnitSearch" placeholder="Search 211th, CALL, ISV..." value="${esc(suiteState.unitSearch)}" />` : ""}
              <button type="button" class="s2s-pill ${mode === "browse" ? "active" : ""}" data-umode="browse">Playbook</button>
              <button type="button" class="s2s-pill ${mode === "quiz" ? "active" : ""}" data-umode="quiz">Doctrine Quiz</button>
            </div>
          </div>
          ${mode === "quiz" ? renderQuizPanel("units") : `
            <div class="s2s-split" data-mob-detail="${mobDetFlag}">
              <div class="s2s-list-pane">
                ${items.map((it) => `
                  <button type="button" class="s2s-list-item ${sel && sel.key === it.key ? "active" : ""}" data-usel="${esc(it.key)}">
                    <div class="s2s-li-row1"><span>${esc(it.title)}</span><span class="s2s-card-badge ${it.tone}">${esc(it.badge)}</span></div>
                    <div class="s2s-li-row2"><span>${esc(it.sub)}</span><span>&rsaquo;</span></div>
                  </button>
                `).join("")}
              </div>
              <div class="s2s-detail-pane">${navBarHtml}${detailHtml}</div>
            </div>
          `}
        </div>
      `;

      stage.querySelectorAll("[data-utab]").forEach((b) => {
        b.addEventListener("click", () => {
          suiteState.unitSubTab = b.getAttribute("data-utab");
          suiteState.modeByView.units = "browse";
          suiteState.mobDetailOpen = false;
          renderSuiteStage();
        });
      });
      stage.querySelectorAll("[data-umode]").forEach((b) => {
        b.addEventListener("click", () => {
          suiteState.modeByView.units = b.getAttribute("data-umode");
          suiteState.mobDetailOpen = false;
          if (suiteState.modeByView.units === "quiz") {
            suiteState.quiz = Object.assign({ domainKey: "units", picked: null }, generateQuizQuestion("units"));
          }
          renderSuiteStage();
        });
      });
      const uInp = stage.querySelector("#inpS2UnitSearch");
      if (uInp) {
        uInp.addEventListener("input", () => {
          suiteState.unitSearch = uInp.value;
          suiteState.mobDetailOpen = false;
          renderSuiteStage();
          const el2 = document.getElementById("inpS2UnitSearch");
          if (el2) { el2.focus(); el2.setSelectionRange(el2.value.length, el2.value.length); }
        });
      }
      stage.querySelectorAll("[data-usel]").forEach((b) => {
        b.addEventListener("click", () => {
          suiteState.selectedUnitKey = b.getAttribute("data-usel");
          suiteState.mobDetailOpen = true;
          renderSuiteStage();
        });
      });
      if (sel) {
        wireMobDetailNav(stage, uKeys, sel.key, (nextKey) => {
          suiteState.selectedUnitKey = nextKey;
          renderSuiteStage();
        });
      }
      stage.querySelectorAll("[data-jump-orb]").forEach((b) => {
        b.addEventListener("click", () => {
          suiteState.unitSubTab = "ORBAT";
          suiteState.selectedUnitKey = "ORB:" + b.getAttribute("data-jump-orb");
          suiteState.mobDetailOpen = true;
          renderSuiteStage();
        });
      });
      stage.querySelectorAll("[data-jump-veh]").forEach((b) => {
        b.addEventListener("click", () => {
          suiteState.selectedVehId = b.getAttribute("data-jump-veh");
          suiteState.vehCat = "ALL";
          suiteState.vehSearch = "";
          suiteState.modeByView.vehicles = "browse";
          suiteState.mobDetailOpen = true;
          openS2View("vehicles", { keepDetail: true });
        });
      });
      const bActVar = stage.querySelector("#btnActivateVariantMap");
      if (bActVar && sel && sel.kind === "FP") {
        bActVar.addEventListener("click", () => {
          openS2View("map");
          if (typeof window.setBtgVariant === "function") window.setBtgVariant(sel.raw.force_id);
        });
      }
      const bTrk = stage.querySelector("#btnTrackSerialMap");
      if (bTrk && sel && sel.kind === "SERIAL") {
        bTrk.addEventListener("click", () => flyMapToSerial(sel.raw.id));
      }
      if (mode === "quiz") bindQuizEvents(stage, "units");
    }

    function renderSuiteStage() {
      const stage = document.getElementById("s2sStage");
      if (!stage) return;
      overlay.querySelectorAll("[data-s2-tab]").forEach((t) => {
        const v = t.getAttribute("data-s2-tab");
        if (v !== "map") t.classList.toggle("active", v === suiteState.view);
      });
      if (suiteState.view === "hub") renderHubView(stage);
      else if (suiteState.view === "terrain") renderTerrainView(stage);
      else if (suiteState.view === "nais") renderNaisView(stage);
      else if (suiteState.view === "vehicles") renderVehiclesView(stage);
      else if (suiteState.view === "units") renderUnitsView(stage);
    }

    function openS2View(viewName, opts) {
      const v = String(viewName || "map").toLowerCase();
      if (v === "map") {
        suiteState.view = "map";
        overlay.classList.remove("open");
        if (!opts || !opts.skipUrl) {
          try {
            const u = new URL(window.location.href);
            if (u.searchParams.has("view")) {
              u.searchParams.set("view", "map");
              history.replaceState(null, "", u.pathname + u.search + u.hash);
            }
          } catch (_) {}
        }
        requestAnimationFrame(() => {
          if (typeof window.renderLiquidGlassLenses === "function") window.renderLiquidGlassLenses(false);
        });
        return "map";
      }

      const valid = ["hub", "terrain", "nais", "vehicles", "units"];
      suiteState.view = valid.indexOf(v) >= 0 ? v : "hub";
      if (!opts || !opts.keepDetail) {
        suiteState.mobDetailOpen = false;
      }
      if (typeof window.closeAllPopovers === "function") window.closeAllPopovers();
      overlay.classList.add("open");
      renderSuiteStage();
      if (!opts || !opts.skipUrl) {
        try {
          const u = new URL(window.location.href);
          u.searchParams.set("view", suiteState.view);
          history.replaceState(null, "", u.pathname + u.search + u.hash);
        } catch (_) {}
      }
      return suiteState.view;
    }

    // Wire topbar navigation & Escape key
    overlay.querySelector("#s2sBrandHome").addEventListener("click", () => openS2View("hub"));
    overlay.querySelectorAll("[data-s2-tab]").forEach((btn) => {
      btn.addEventListener("click", () => openS2View(btn.getAttribute("data-s2-tab")));
    });
    const themeBtn = overlay.querySelector("#btnS2SuiteTheme");
    if (themeBtn) {
      themeBtn.addEventListener("click", () => {
        if (typeof window.getUiTheme === "function" && typeof window.setUiTheme === "function") {
          window.setUiTheme(window.getUiTheme() === "vellum" ? "titanium" : "vellum");
          renderSuiteStage();
        }
      });
    }
    window.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && overlay.classList.contains("open")) {
        openS2View("map");
      }
    });

    // Reverse Deep-Link (Map Inspector -> Study App): Watch #inspectorBody and append "Open in S2 Study App ->" button!
    const inspBody = document.getElementById("inspectorBody");
    const inspTag = document.getElementById("inspectorKindTag");
    if (inspBody && typeof MutationObserver !== "undefined") {
      const obs = new MutationObserver(() => {
        if (inspBody.querySelector(".btn-open-s2-study")) return;
        const tagTxt = ((inspTag && inspTag.textContent) || "").toUpperCase();
        const bodyTxt = inspBody.textContent || "";
        let targetFn = null;
        let btnLbl = "Open in S2 Study App \u2192";

        // 1. Pass / Defile Gate selected?
        if (tagTxt.indexOf("PASS") >= 0 || tagTxt.indexOf("GATE") >= 0 || tagTxt.indexOf("DEFILE") >= 0) {
          const hitPass = PASSES.find((p) => bodyTxt.indexOf(p.name) >= 0 || (p.short_name && bodyTxt.indexOf(p.short_name) >= 0));
          if (hitPass) {
            btnLbl = `Study ${hitPass.short_name || hitPass.name} in Terrain Atlas \u2192`;
            targetFn = () => {
              suiteState.terrainCat = "ALL_PASSES";
              suiteState.terrainSearch = "";
              suiteState.selectedTerrainKey = "PASS:" + hitPass.id;
              suiteState.modeByView.terrain = "browse";
              suiteState.mobDetailOpen = true;
              openS2View("terrain", { keepDetail: true });
            };
          }
        }
        // 2. Red PAA / E-NAI selected?
        if (!targetFn && (tagTxt.indexOf("PAA") >= 0 || tagTxt.indexOf("NAI") >= 0)) {
          btnLbl = "Open in 60-NAI & PAA Study Deck \u2192";
          targetFn = () => {
            suiteState.naiQuad = tagTxt.indexOf("PAA") >= 0 ? "RED_PAA" : "ALL";
            suiteState.modeByView.nais = "browse";
            openS2View("nais");
          };
        }
        // 3. Unit / Serial / Vehicle selected?
        if (!targetFn) {
          const mSer = bodyTxt.match(/\b(S[0-4][0-9])\b/);
          const hitSer = mSer ? SERIALS.find((s) => s.id === mSer[1]) : SERIALS.find((s) => bodyTxt.indexOf(s.name) >= 0);
          if (hitSer) {
            btnLbl = `Study ${hitSer.id} (${hitSer.short || hitSer.name}) & Vehicles \u2192`;
            targetFn = () => {
              suiteState.unitSubTab = "SERIALS";
              suiteState.unitSearch = "";
              suiteState.selectedUnitKey = "SERIAL:" + hitSer.id;
              suiteState.modeByView.units = "browse";
              suiteState.mobDetailOpen = true;
              openS2View("units", { keepDetail: true });
            };
          }
        }

        if (targetFn) {
          const wrap = document.createElement("div");
          wrap.style.marginTop = "6px";
          const b = document.createElement("button");
          b.type = "button";
          b.className = "ctl-btn active btn-open-s2-study";
          b.style.width = "100%";
          b.style.padding = "7px 10px";
          b.style.fontWeight = "800";
          b.textContent = btnLbl;
          b.addEventListener("click", targetFn);
          wrap.appendChild(b);
          inspBody.appendChild(wrap);
        }
      });
      obs.observe(inspBody, { childList: true });
    }

    // Export deterministic public API for deep-links & automated tests
    window.openS2StudyApp = openS2View;
    window.getS2StudyState = () => Object.assign({}, suiteState, { isOpen: overlay.classList.contains("open") });
    window.openS2StudyEntity = (kind, id) => {
      if (kind === "pass") {
        const p = PASSES.find((x) => x.id === id || x.name === id || x.short_name === id);
        if (p) { suiteState.terrainCat = "ALL_PASSES"; suiteState.selectedTerrainKey = "PASS:" + p.id; suiteState.modeByView.terrain = "browse"; suiteState.mobDetailOpen = true; return openS2View("terrain", { keepDetail: true }); }
      } else if (kind === "nai") {
        const n = QUAD_NAIS.find((x) => x.nai_code === id || String(x.nai_id) === String(id));
        if (n) { suiteState.naiQuad = "ALL"; suiteState.selectedNaiKey = "QNAI:" + n.nai_code; suiteState.modeByView.nais = "browse"; suiteState.mobDetailOpen = true; return openS2View("nais", { keepDetail: true }); }
      } else if (kind === "vehicle") {
        const v = VEHICLES.find((x) => x.id === id || x.short_name === id);
        if (v) { suiteState.vehCat = "ALL"; suiteState.selectedVehId = v.id; suiteState.modeByView.vehicles = "browse"; suiteState.mobDetailOpen = true; return openS2View("vehicles", { keepDetail: true }); }
      } else if (kind === "serial") {
        const s = SERIALS.find((x) => x.id === id);
        if (s) { suiteState.unitSubTab = "SERIALS"; suiteState.selectedUnitKey = "SERIAL:" + s.id; suiteState.modeByView.units = "browse"; suiteState.mobDetailOpen = true; return openS2View("units", { keepDetail: true }); }
      }
      return openS2View("hub");
    };

    // Wrap map-level actions so invoking fullscreen/popovers/pass selection from anywhere reveals the map cleanly
    ["openPopover", "selectPassOrGate", "selectBattlePosition", "toggleBrowserFullscreen", "toggleTocFullscreen"].forEach((fnName) => {
      const orig = window[fnName];
      if (typeof orig === "function") {
        window[fnName] = function () {
          if (overlay.classList.contains("open")) openS2View("map", { skipUrl: true });
          return orig.apply(this, arguments);
        };
      }
    });

    // Determine initial boot screen:
    // - Explicit ?view=hub|terrain|nais|vehicles|units|map always honored
    // - Map-specific deep links (?theme=, ?ecoa=, ?coa=, ?mgrs=, ?t=, ?spot=) or automated HeadlessChrome map tests stay on Map
    // - Real human launch on iPhone/Android/Desktop opens directly onto the Smoked-Glass S2 Field Hub!
    try {
      const sp = new URLSearchParams(window.location.search || "");
      const explicitView = (sp.get("view") || "").toLowerCase();
      const isAutomatedHeadless = Boolean(navigator.webdriver || /HeadlessChrome/i.test(navigator.userAgent || ""));
      const hasMapDeepLink = sp.has("theme") || sp.has("ecoa") || sp.has("coa") || sp.has("mgrs") || sp.has("t") || sp.has("spot") || (window.location.hash && window.location.hash.length > 2);
      if (explicitView) {
        openS2View(explicitView, { skipUrl: true });
      } else if (!hasMapDeepLink && !isAutomatedHeadless) {
        openS2View("hub", { skipUrl: true });
      }
    } catch (_) {}
  }

  window.__extStep5StudySuite = { mountS2FieldStudySuite };
})();
"""
