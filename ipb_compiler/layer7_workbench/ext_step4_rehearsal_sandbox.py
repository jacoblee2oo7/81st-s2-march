"""Step 4 Rehearsal Sandbox, SOSRA Breach Clock, MTO/ROM Tail, ISV Javelin Ambush & DSM Export.

Zero-CDN ES6 browser extension module for the OPFOR Northern Approach March Workbench.
Exposes ``get_step4_rehearsal_sandbox_js() -> str`` defining
``window.__createStep4RehearsalSandbox = function(ctx) { ... return api; };``.

Covers Sprint v24 Step 4 layers:
  - #006 Destroyed/Halted Wreck Markers & 1.5x R_min Lateral Bypass Offset
  - #034 OPFOR FA Basic-Load Expenditure & 20-min TZM Reload Lull Windows
  - #054 Blue TOC >20s RF Burst Counter-DF Risk Gauge
  - #064 Blue SOSRA Breach-Timing Calculator vs 214th CAR Counterattack
  - #071 Brigade MTO Soft-Skinned Fuel (ATZM) & Ammo (TZM) Sustainment Tail
  - #072 Tactical ROM (Refuel-on-the-Move / Rearm) 25-min Vulnerability Coils
  - #083 81st MBCT ISV Company High-Angle Javelin Ambush Pins (DEM-LOS & Exfil)
  - #084 DP-to-TAI Fires Trigger Clock (155mm / HIMARS TOF & Lead Time)
  - #086 Blue TOC / MCP Siting Survivability Auditor (300-1,000m SM Fiber)
  - #095 1-Click Decision Support Matrix (DSM) Markdown / CSV Exporter
  - #097 Zero-Server BroadcastChannel Dual-Screen TOC Wall Sync
"""
from __future__ import annotations


_STEP4_REHEARSAL_SANDBOX_JS = r"""
(function () {
  "use strict";

  const CHANNEL_NAME = "ntc_opfor_march_toc_v24";

  function clamp(v, lo, hi) {
    const n = Number(v);
    if (!Number.isFinite(n)) return lo;
    return Math.max(lo, Math.min(hi, n));
  }

  function round1(v) {
    return Math.round(Number(v || 0) * 10) / 10;
  }

  function round2(v) {
    return Math.round(Number(v || 0) * 100) / 100;
  }

  function hash01(seedA, seedB, seedC) {
    const s = Math.sin(seedA * 12.9898 + seedB * 78.233 + seedC * 37.719) * 43758.5453;
    return s - Math.floor(s);
  }

  function fallbackUtmToMgrs8(ux, uy) {
    const e = Math.round(Number(ux || 0));
    const n = Math.round(Number(uy || 0));
    const rowLetters = "ABCDEFGHJKLMNPQRSTUV";
    const colLetters = "JKLMNPQR";
    const rowIdx = ((Math.floor(n / 100000) % 20) + 20) % 20;
    const colIdx = clamp(Math.floor(e / 100000) - 1, 0, 7);
    const sq = colLetters[colIdx] + rowLetters[rowIdx];
    const e4 = String(Math.floor((((e % 100000) + 100000) % 100000) / 10)).padStart(4, "0");
    const n4 = String(Math.floor((((n % 100000) + 100000) % 100000) / 10)).padStart(4, "0");
    return `11S ${sq} ${e4} ${n4}`;
  }

  function fallbackFmtClock(tMin) {
    const m = Math.round(Number(tMin || 0));
    const sign = m < 0 ? "-" : "+";
    const absM = Math.abs(m);
    return `H${sign}${Math.floor(absM / 60)}:${String(absM % 60).padStart(2, "0")}`;
  }

  function fallbackSmoothRamp(x) {
    const u = clamp(x, 0, 1);
    return u * u * (3 - 2 * u);
  }

  function escHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function escCsv(s) {
    const t = String(s == null ? "" : s);
    if (/[",\r\n]/.test(t)) return `"${t.replace(/"/g, '""')}"`;
    return t;
  }

  // Verified Fort Irwin >=18 deg high-angle crag presets & reverse-slope CP defaults per corridor
  const CORRIDOR_DEFAULTS = {
    ECOA1: {
      javX: 541639, javY: 3906841, javLabel: "JAV-1 John Wayne Rim",
      cpX: 535730, cpY: 3892920, cpLabel: "81st BDE MCP (South Wash)",
      eaX: 541060, eaY: 3910900, corridorName: "Central K1 Razish"
    },
    ECOA2: {
      javX: 544243, javY: 3898027, javLabel: "JAV-1 Whale North Rim",
      cpX: 535730, cpY: 3892920, cpLabel: "81st BDE MCP (Langford S)",
      eaX: 545380, eaY: 3897920, corridorName: "Southern K4 Whale"
    },
    ECOA3: {
      javX: 546847, javY: 3919560, javLabel: "JAV-1 Granite North Crag",
      cpX: 536400, cpY: 3902200, cpLabel: "81st BDE MCP (Bicycle W)",
      eaX: 545050, eaY: 3915850, corridorName: "Northern K6 Granite"
    }
  };

  window.__createStep4RehearsalSandbox = function createStep4RehearsalSandbox(rawCtx) {
    const ctx = rawCtx || {};
    const DATA = ctx.DATA || {};
    const INTEL = ctx.INTEL || {};
    const TG = ctx.TG || null;
    const UNITS = Array.isArray(ctx.UNITS) ? ctx.UNITS : (Array.isArray(DATA.units) ? DATA.units : []);
    const UNIT_BY_ID = ctx.UNIT_BY_ID || (() => {
      const m = {};
      UNITS.forEach((u) => { if (u && u.id) m[u.id] = u; });
      return m;
    })();
    const AXES = ctx.AXES || DATA.axes || {};
    const GATES = Array.isArray(ctx.GATES) ? ctx.GATES : (Array.isArray(DATA.defile_gates) ? DATA.defile_gates : []);
    const SCENARIOS = ctx.SCENARIOS || DATA.scenarios || {};
    const RED_PAAS = Array.isArray(ctx.RED_PAAS) ? ctx.RED_PAAS : (Array.isArray(DATA.red_paas) ? DATA.red_paas : (INTEL.red_paas || []));
    const SANDBOX_PHYS = ctx.SANDBOX_PHYS || INTEL.sandbox_physics || { breach_delay_min: 40, duration_min: 240, dpicm_attrition_pct: 18 };
    const VEH_SPECS = ctx.VEH_SPECS || {};
    const MIN_T = Number.isFinite(Number(ctx.MIN_T)) ? Number(ctx.MIN_T) : -90;
    const MAX_T = Number.isFinite(Number(ctx.MAX_T)) ? Number(ctx.MAX_T) : 480;
    const DT_MIN = Number((DATA.meta && DATA.meta.dt_min) || 2);
    const state = ctx.state || {
      originMode: "SCENARIO_OPORD",
      ecoa: "ECOA1",
      spacingMode: "standard",
      btgVariant: "MECH_APC_21",
      currentT: 60,
      playing: false,
      speed: 300,
      bdaEch1: 100,
      bdaEch2: 100,
      killEw21: false,
      fascamDrops: [],
      opPins: [],
      activeTool: "pan"
    };
    const cam = ctx.cam || { cx: 548000, cy: 3910000, zoom: 1.0 };

    const sampleTerrain = typeof ctx.sampleTerrain === "function"
      ? ctx.sampleTerrain
      : () => ({ elevM: 760, slopeDeg: 4.0, surfIdx: 1, surfLabel: "Desert Pavement", distMsrM: 800, valid: false });

    const checkDemLos = typeof ctx.checkDemLos === "function"
      ? ctx.checkDemLos
      : (x0, y0, x1, y1) => ({ clear: true, blockDistKm: null, distKm: Math.hypot(x1 - x0, y1 - y0) / 1000, elev0: 760, elev1: 760 });

    const sampleAxisAtS = typeof ctx.sampleAxisAtS === "function"
      ? ctx.sampleAxisAtS
      : (axisId, sKm) => {
          const ax = AXES[axisId];
          if (!ax || !Array.isArray(ax.pts_sxy) || !ax.pts_sxy.length) return null;
          const pts = ax.pts_sxy;
          if (pts.length === 1 || sKm <= pts[0][0]) {
            const p0 = pts[0], p1 = pts[Math.min(1, pts.length - 1)];
            const dx = p1[1] - p0[1], dy = p1[2] - p0[2], L = Math.hypot(dx, dy) || 1;
            return { x: p0[1], y: p0[2], ux: dx / L, uy: dy / L, width_m: p0[3] || 400 };
          }
          const last = pts[pts.length - 1];
          if (sKm >= last[0]) {
            const pP = pts[pts.length - 2];
            const dx = last[1] - pP[1], dy = last[2] - pP[2], L = Math.hypot(dx, dy) || 1;
            return { x: last[1], y: last[2], ux: dx / L, uy: dy / L, width_m: last[3] || 400 };
          }
          let lo = 0, hi = pts.length - 1;
          while (lo + 1 < hi) {
            const mid = (lo + hi) >> 1;
            if (pts[mid][0] <= sKm) lo = mid; else hi = mid;
          }
          const a = pts[lo], b = pts[hi];
          const f = clamp((sKm - a[0]) / Math.max(1e-5, b[0] - a[0]), 0, 1);
          const dx = b[1] - a[1], dy = b[2] - a[2], L = Math.hypot(dx, dy) || 1;
          return {
            x: a[1] + dx * f,
            y: a[2] + dy * f,
            ux: dx / L,
            uy: dy / L,
            width_m: (a[3] || 400) + ((b[3] || 400) - (a[3] || 400)) * f
          };
        };

    const pxPerM = typeof ctx.pxPerM === "function" ? ctx.pxPerM : () => 0.02 * (cam.zoom || 1);
    const worldToScreen = typeof ctx.worldToScreen === "function"
      ? ctx.worldToScreen
      : (ux, uy) => [400 + (ux - cam.cx) * pxPerM(), 300 - (uy - cam.cy) * pxPerM()];
    const utmToMgrs8 = typeof ctx.utmToMgrs8 === "function" ? ctx.utmToMgrs8 : fallbackUtmToMgrs8;
    const fmtClock = typeof ctx.fmtClock === "function" ? ctx.fmtClock : fallbackFmtClock;
    const cleanDisplay = typeof ctx.cleanDisplay === "function" ? ctx.cleanDisplay : (s) => String(s == null ? "" : s);
    const smoothRamp = typeof ctx.smoothRamp === "function" ? ctx.smoothRamp : fallbackSmoothRamp;
    const getVehicleMobilitySpec = typeof ctx.getVehicleMobilitySpec === "function"
      ? ctx.getVehicleMobilitySpec
      : () => ({ minTurnR: 13.0, wheeled: true, L: 7.4, W: 2.9 });

    const ecoaCorridorBase = typeof ctx.ecoaCorridorBase === "function"
      ? ctx.ecoaCorridorBase
      : (ecoa) => {
          const s = String(ecoa || state.ecoa || "ECOA1").toUpperCase();
          if (s.indexOf("ECOA3") >= 0 || s.indexOf("GRANITE") >= 0) return "ECOA3";
          if (s.indexOf("ECOA2") >= 0 || s.indexOf("WHALE") >= 0) return "ECOA2";
          return "ECOA1";
        };

    const ecoaPosture = typeof ctx.ecoaPosture === "function"
      ? ctx.ecoaPosture
      : (ecoa) => {
          const s = String(ecoa || state.ecoa || "").toUpperCase();
          if (s.indexOf("_DISP") >= 0) return "DISPERSED_ATK";
          if (s.indexOf("_INT") >= 0) return "INTEGRATED_ATK";
          if (s.indexOf("_MOB") >= 0) return "MOBILE";
          return "AREA";
        };

    const currentScenarioKey = typeof ctx.currentScenarioKey === "function"
      ? ctx.currentScenarioKey
      : () => {
          const pref = state.originMode === "NTC_BOX_REALITY" ? "NTC" : "OPORD";
          const k = `${pref}_${state.ecoa || "ECOA1"}`;
          if (SCENARIOS[k]) return k;
          const ks = Object.keys(SCENARIOS);
          return ks.length ? ks[0] : k;
        };

    const isSecondEchelon = typeof ctx.isSecondEchelon === "function"
      ? ctx.isSecondEchelon
      : (u) => {
          if (!u) return false;
          const b = String(u.bn_id || "").toUpperCase();
          const g = String(u.btg_id || "").toUpperCase();
          return b.indexOf("24") >= 0 || g.indexOf("24") >= 0;
        };

    const renderAll = typeof ctx.renderAll === "function" ? ctx.renderAll : () => {};
    const renderFrame = typeof ctx.renderFrame === "function" ? ctx.renderFrame : () => {};
    const showToast = typeof ctx.showToast === "function" ? ctx.showToast : () => {};

    /* ==================== INTERNAL STEP-4 REHEARSAL STATE ==================== */
    const rs = {
      showMtoTail: false,
      showDpTaiOverlay: false,
      sosraObstacleType: "auto",       // auto | complex | standard | scatterable
      sosraReductionAsset: "miclic_plow", // abv_dual | miclic_plow | hand_breach
      sosraSmokeOn: true,
      javVariant: "CLU_BLOCK_I",       // CLU_BLOCK_I (2500m) | LWCLU (4000m)
      cpBurstSec: 15,
      cpFiberStandoffM: 600,
      dualScreenEnabled: false,
      javelinPins: [],
      lastCpAudit: null,
      lastWreckResult: { wrecks: [], bypassedCount: 0, maxBypassOffsetM: 0, scKey: "", tQuery: 0 },
      lastMtoState: null,
      lastFaLull: null,
      lastSosra: null,
      lastDpTriggers: [],
      uiMounted: false,
      uiRefs: {}
    };

    const _tabId = "TOC_" + Math.floor(hash01(Date.now() % 9973, 17, 31) * 1e6);
    let _bc = null;
    let _applyingRemoteSync = false;
    let _placedStep4Rects = [];
    let _inBatchOverlayDraw = false;

    function _step4RectsOverlap(a, b, pad) {
      const p = pad === undefined ? 2 : pad;
      return (a.x0 - p) < b.x1 && (a.x1 + p) > b.x0 && (a.y0 - p) < b.y1 && (a.y1 + p) > b.y0;
    }

    function getLastStep4PillRects() {
      return _placedStep4Rects.map((r) => ({ x: r.x, y: r.y, w: r.w, h: r.h, x0: r.x0, y0: r.y0, x1: r.x1, y1: r.y1, text: r.text, kind: r.kind }));
    }

    function getStep4PillOverlapCount() {
      let overlaps = 0;
      for (let i = 0; i < _placedStep4Rects.length; i++) {
        for (let j = i + 1; j < _placedStep4Rects.length; j++) {
          if (_step4RectsOverlap(_placedStep4Rects[i], _placedStep4Rects[j], 0)) overlaps += 1;
        }
      }
      return overlaps;
    }

    function placeAndDrawStep4Pill(c, ax, ay, text, opts) {
      const o = opts || {};
      const compact = Boolean(o.compact);
      const font = o.font || (compact ? "700 9px -apple-system, BlinkMacSystemFont, sans-serif" : "700 9.5px -apple-system, BlinkMacSystemFont, sans-serif");
      c.font = font;
      const padX = compact ? 4 : 5;
      const h = compact ? 14 : 16;
      const tw = Math.ceil(c.measureText(text).width);
      const w = tw + padX * 2;
      const minY = 46; // Keep below map toolbar at top
      const minX = 6;
      const stepY = h + 3;

      const rightX = Math.max(minX, ax + 10);
      const leftX = Math.max(minX, ax - w - 10);
      const centerX = Math.max(minX, ax - w * 0.5);
      const baseTopY = Math.max(minY, ay - h - 3);
      const baseMidY = Math.max(minY, ay - h * 0.5);

      const candidates = [];
      const addCand = (cx, cy) => {
        const rx = Math.max(minX, Math.round(cx));
        const ry = Math.max(minY, Math.round(cy));
        candidates.push({ x: rx, y: ry, w, h, x0: rx, y0: ry, x1: rx + w, y1: ry + h });
      };

      if (o.preferCenterAbove) {
        addCand(centerX, ay - h - 8);
        addCand(rightX, baseMidY);
        addCand(leftX, baseMidY);
      } else if (o.preferLeft) {
        addCand(leftX, baseTopY);
        addCand(leftX, baseMidY);
        addCand(rightX, baseTopY);
        addCand(rightX, baseMidY);
      } else {
        addCand(rightX, baseTopY);
        addCand(rightX, baseMidY);
        addCand(leftX, baseTopY);
        addCand(leftX, baseMidY);
      }

      // Vertical Y-deconfliction fan (alternating down/up on right, then left, then centered)
      for (let k = 1; k <= 14; k++) {
        addCand(rightX, baseMidY + k * stepY);
        addCand(rightX, baseMidY - k * stepY);
        addCand(leftX, baseMidY + k * stepY);
        addCand(leftX, baseMidY - k * stepY);
      }
      for (let k = 1; k <= 10; k++) {
        addCand(centerX, ay + 12 + k * stepY);
        addCand(centerX, ay - h - 10 - k * stepY);
      }

      let chosen = null;
      let bestCost = Infinity;
      for (let i = 0; i < candidates.length; i++) {
        const cand = candidates[i];
        let hit = false;
        for (let j = 0; j < _placedStep4Rects.length; j++) {
          if (_step4RectsOverlap(cand, _placedStep4Rects[j], 2)) {
            hit = true;
            break;
          }
        }
        if (!hit) {
          chosen = cand;
          break;
        }
        const dist = Math.hypot((cand.x0 + cand.w * 0.5) - ax, (cand.y0 + cand.h * 0.5) - ay);
        if (dist < bestCost) { bestCost = dist; chosen = cand; }
      }

      if (!chosen) chosen = candidates[0];

      // Draw subtle leader line if pill shifted significantly from map anchor
      const nearX = clamp(ax, chosen.x0, chosen.x1);
      const nearY = clamp(ay, chosen.y0, chosen.y1);
      if (Math.hypot(nearX - ax, nearY - ay) > 12) {
        c.save();
        c.beginPath();
        c.moveTo(ax, ay);
        c.lineTo(nearX, nearY);
        c.strokeStyle = o.stroke || "#94a3b8";
        c.lineWidth = 1.0;
        c.setLineDash([2, 2]);
        c.stroke();
        c.setLineDash([]);
        c.restore();
      }

      c.fillStyle = o.bg || "rgba(15, 23, 42, 0.90)";
      c.strokeStyle = o.stroke || "#38bdf8";
      c.lineWidth = o.lineWidth || 1.1;
      c.fillRect(chosen.x0, chosen.y0, chosen.w, chosen.h);
      c.strokeRect(chosen.x0, chosen.y0, chosen.w, chosen.h);
      c.fillStyle = o.fg || "#f8fafc";
      c.fillText(text, chosen.x0 + padX, chosen.y0 + (compact ? 10 : 11.5));

      const rec = Object.assign({ text, kind: o.kind || "step4" }, chosen);
      _placedStep4Rects.push(rec);
      return rec;
    }

    function resolveScKey(scKey) {
      return scKey || currentScenarioKey();
    }

    function getScenarioObj(scKey) {
      const k = resolveScKey(scKey);
      return SCENARIOS[k] || {};
    }

    function getSpacingTracks(scKey) {
      const sc = getScenarioObj(scKey);
      const spMap = sc.spacing || {};
      const sp = spMap[state.spacingMode || "standard"] || spMap.standard || Object.values(spMap)[0] || {};
      return sp.serial_tracks || {};
    }

    function interpTrackS(arr, tQuery) {
      if (!Array.isArray(arr) || !arr.length) return -1;
      const idxF = (Number(tQuery) - MIN_T) / Math.max(0.5, DT_MIN);
      if (idxF <= 0) return Number(arr[0]);
      if (idxF >= arr.length - 1) return Number(arr[arr.length - 1]);
      const i0 = Math.floor(idxF);
      const i1 = Math.min(arr.length - 1, i0 + 1);
      const v0 = Number(arr[i0]);
      const v1 = Number(arr[i1]);
      if (v0 < 0 && v1 < 0) return -1;
      if (v0 < 0) return v1;
      if (v1 < 0) return v0;
      return v0 + (idxF - i0) * (v1 - v0);
    }

    function getAxisLengthKm(axisId) {
      const ax = AXES[axisId];
      if (!ax || !Array.isArray(ax.pts_sxy) || !ax.pts_sxy.length) return 38.0;
      return Number(ax.pts_sxy[ax.pts_sxy.length - 1][0]) || 38.0;
    }

    function pickPrimaryCorridorAxis(scKey, prefer2E) {
      const tracks = getSpacingTracks(scKey);
      const candidateIds = prefer2E
        ? ["S30", "S31", "S36", "S29", "S33"]
        : ["S05", "S11", "S06", "S12", "S25"];
      for (let i = 0; i < candidateIds.length; i++) {
        const tr = tracks[candidateIds[i]];
        if (tr && tr.axis_id && AXES[tr.axis_id]) {
          return { axisId: tr.axis_id, track: tr, serialId: candidateIds[i] };
        }
      }
      const trKeys = Object.keys(tracks);
      for (let i = 0; i < trKeys.length; i++) {
        const tr = tracks[trKeys[i]];
        if (tr && tr.axis_id && AXES[tr.axis_id]) {
          return { axisId: tr.axis_id, track: tr, serialId: trKeys[i] };
        }
      }
      const axKeys = Object.keys(AXES);
      const base = ecoaCorridorBase(scKey || state.ecoa);
      const pref = String(scKey || "").indexOf("NTC_") === 0 ? "NTC_" : "OPORD_";
      const wanted = base === "ECOA2" ? "BARIUM" : (base === "ECOA3" ? "ALPHA" : "BRAVO");
      const matched = axKeys.find((k) => k.indexOf(pref) === 0 && k.indexOf(wanted) >= 0) || axKeys[0] || null;
      return { axisId: matched, track: null, serialId: null };
    }

    function getScenarioContactMin(scKey) {
      const sc = getScenarioObj(scKey);
      const c = Number(sc.t_contact_est_min ?? sc.razish_or_whale_contact_min);
      if (Number.isFinite(c) && c > 20) return c;
      const isNtc = String(scKey || "").indexOf("NTC_") === 0 || state.originMode === "NTC_BOX_REALITY";
      return isNtc ? 162.0 : 244.8;
    }

    function getBreachOrEaXY(scKey) {
      const sc = getScenarioObj(scKey);
      const dg = sc.defense_graphics || {};
      if (Array.isArray(dg.obstacles) && dg.obstacles.length) {
        const ob = dg.obstacles[0];
        if (Array.isArray(ob.pts_xy) && ob.pts_xy.length) {
          let sx = 0, sy = 0;
          ob.pts_xy.forEach((p) => { sx += Number(p[0]); sy += Number(p[1]); });
          return [sx / ob.pts_xy.length, sy / ob.pts_xy.length];
        }
      }
      if (dg.ea && Number.isFinite(Number(dg.ea.cx)) && Number.isFinite(Number(dg.ea.cy))) {
        return [Number(dg.ea.cx), Number(dg.ea.cy)];
      }
      const dflt = CORRIDOR_DEFAULTS[ecoaCorridorBase(scKey || state.ecoa)] || CORRIDOR_DEFAULTS.ECOA1;
      return [dflt.eaX, dflt.eaY];
    }

    /* ==================== 1. #006 WRECK MARKERS & LATERAL BYPASS OFFSET ==================== */
    function buildDeterministicWrecks(flatList, tQuery, scKey) {
      const wrecks = [];
      const bda1 = clamp(state.bdaEch1 ?? 100, 0, 100);
      const bda2 = clamp(state.bdaEch2 ?? 100, 0, 100);
      const activeFascams = (Array.isArray(state.fascamDrops) ? state.fascamDrops : []).filter((dr) => {
        const dur = Number(dr.durationMin || SANDBOX_PHYS.duration_min || 240);
        return tQuery >= Number(dr.tDrop || 0) && tQuery <= Number(dr.tDrop || 0) + dur;
      });

      if (bda1 >= 100 && bda2 >= 100 && activeFascams.length === 0) {
        return wrecks;
      }

      // 1A. FASCAM / DPICM deterministic wrecks anchored at drop axis/zone
      activeFascams.forEach((dr, fi) => {
        const attrPct = clamp(dr.attritionPct || SANDBOX_PHYS.dpicm_attrition_pct || 18, 5, 60);
        const nDropWrecks = attrPct >= 25 ? 4 : (attrPct >= 15 ? 3 : 2);
        const axMap = dr.axisSMap || {};
        const axIds = Object.keys(axMap).filter((aid) => Boolean(AXES[aid]));
        for (let k = 0; k < nDropWrecks; k++) {
          let wx = Number(dr.x || 0);
          let wy = Number(dr.y || 0);
          let ux = 0.0, uy = -1.0;
          if (axIds.length) {
            const aid = axIds[k % axIds.length];
            const sBase = Number(axMap[aid] || 0);
            const sOff = (k - (nDropWrecks - 1) * 0.5) * 0.055;
            const samp = sampleAxisAtS(aid, Math.max(0.2, sBase + sOff));
            if (samp) {
              const latOff = (hash01(fi + 1, k + 3, 11) - 0.5) * 14.0;
              wx = samp.x - samp.uy * latOff;
              wy = samp.y + samp.ux * latOff;
              ux = samp.ux;
              uy = samp.uy;
            }
          } else {
            const ang = (k / Math.max(1, nDropWrecks)) * Math.PI * 2 + fi * 0.7;
            const r = k === 0 ? 0 : 28 + k * 14;
            wx += Math.cos(ang) * r;
            wy += Math.sin(ang) * r;
          }
          wrecks.push({
            id: `WRK_FASCAM_${fi + 1}_${k + 1}`,
            x: round1(wx),
            y: round1(wy),
            ux: round2(ux),
            uy: round2(uy),
            cause: "FASCAM_DPICM",
            label: `${dr.name || "FASCAM"} Wreck`,
            echelon: 1,
            smoking: true,
            tCreated: Number(dr.tDrop || 0),
            mgrs: utmToMgrs8(wx, wy)
          });
        }
      });

      // 1B. BDA Echelon 1 / 2 deterministic wrecks anchored along active corridor strike zones
      const addBdaWrecks = (bdaPct, echelonNum) => {
        if (bdaPct >= 100) return;
        const lossFrac = (100 - bdaPct) / 100;
        const nWrecks = clamp(Math.round(lossFrac * 8), 2, 6);
        const primary = pickPrimaryCorridorAxis(scKey, echelonNum === 2);

        if (primary.axisId && AXES[primary.axisId]) {
          const axLen = getAxisLengthKm(primary.axisId);
          const sLead = primary.track && Array.isArray(primary.track.s_head_by_t)
            ? interpTrackS(primary.track.s_head_by_t, tQuery)
            : axLen * 0.75;
          const maxReach = sLead > 0.5 ? Math.min(axLen - 0.8, sLead) : axLen * 0.65;
          for (let k = 0; k < nWrecks; k++) {
            const frac = 0.24 + (k / Math.max(1, nWrecks)) * 0.62;
            const sW = clamp(axLen * frac, 1.2, axLen - 1.0);
            if (sLead > 0 && sW > maxReach + 0.5) continue;
            const samp = sampleAxisAtS(primary.axisId, sW);
            if (!samp) continue;
            const latJit = (hash01(echelonNum * 13, k + 1, 29) - 0.5) * 10.0;
            const wx = samp.x - samp.uy * latJit;
            const wy = samp.y + samp.ux * latJit;
            wrecks.push({
              id: `WRK_BDA_E${echelonNum}_${k + 1}`,
              x: round1(wx),
              y: round1(wy),
              ux: round2(samp.ux),
              uy: round2(samp.uy),
              cause: echelonNum === 1 ? "BDA_ECH1" : "BDA_ECH2",
              label: echelonNum === 1 ? "1E Knocked-Out AFV" : "2E Knocked-Out MBT",
              echelon: echelonNum,
              smoking: true,
              sKm: round2(sW),
              mgrs: utmToMgrs8(wx, wy)
            });
          }
        } else if (Array.isArray(flatList) && flatList.length > 0) {
          // Deterministic fallback when called with synthetic flatList and no corridor axes
          const eligible = flatList.filter((v) => !(v.inBp && (v.uBp === undefined || v.uBp >= 0.96)));
          const stride = Math.max(1, Math.floor(eligible.length / nWrecks));
          for (let k = 0; k < nWrecks && k * stride < eligible.length; k++) {
            const ref = eligible[k * stride];
            const hUx = Number.isFinite(ref.ux) ? ref.ux : 0;
            const hUy = Number.isFinite(ref.uy) ? ref.uy : -1;
            // Place wreck 18m ahead on lane so trailing moving vehicles encounter it deterministically
            const wx = Number(ref.x) + hUx * 18.0;
            const wy = Number(ref.y) + hUy * 18.0;
            wrecks.push({
              id: `WRK_BDA_E${echelonNum}_${k + 1}`,
              x: round1(wx),
              y: round1(wy),
              ux: round2(hUx),
              uy: round2(hUy),
              cause: echelonNum === 1 ? "BDA_ECH1" : "BDA_ECH2",
              label: echelonNum === 1 ? "1E Knocked-Out AFV" : "2E Knocked-Out MBT",
              echelon: echelonNum,
              smoking: true,
              mgrs: utmToMgrs8(wx, wy)
            });
          }
        }
      };

      addBdaWrecks(bda1, 1);
      addBdaWrecks(bda2, 2);
      return wrecks.slice(0, 14);
    }

    function computeWreckMarkersAndBypass(flatList, tQuery, scKey) {
      const sk = resolveScKey(scKey);
      const t = Number.isFinite(Number(tQuery)) ? Number(tQuery) : Number(state.currentT || 0);
      const wrecks = buildDeterministicWrecks(flatList, t, sk);
      let bypassedCount = 0;
      let maxBypassOffsetM = 0;

      if (wrecks.length > 0 && Array.isArray(flatList) && flatList.length > 0) {
        const BYPASS_RADIUS_M = 65.0;
        for (let i = 0; i < flatList.length; i++) {
          const v = flatList[i];
          if (!v || !Number.isFinite(v.x) || !Number.isFinite(v.y)) continue;
          // NEVER displace settled BP vehicles (uBp >= 0.96) or halted vehicles
          if (v.isHalted || (v.inBp && (v.uBp === undefined || v.uBp >= 0.96))) {
            v.wreckBypassOffsetM = 0;
            continue;
          }
          let nearW = null;
          let nearD = BYPASS_RADIUS_M;
          for (let wi = 0; wi < wrecks.length; wi++) {
            const w = wrecks[wi];
            const d = Math.hypot(v.x - w.x, v.y - w.y);
            if (d < nearD) {
              nearD = d;
              nearW = w;
            }
          }
          if (!nearW) {
            v.wreckBypassOffsetM = 0;
            continue;
          }

          const spec = getVehicleMobilitySpec(v._unitId || v.unitId, v._bnId || v.bnId, v.idx ?? v.vehIdx ?? 0, state.btgVariant) || {};
          const minTurnR = Math.max(8.5, Number(spec.minTurnR || 13.0));
          // Exact 1.5 * minTurnR (~18-22.5m) lateral bypass clearance
          const peakOffsetM = clamp(1.5 * minTurnR, 18.0, 22.5);
          const prox = clamp(1.0 - nearD / BYPASS_RADIUS_M, 0, 1);
          const bell = smoothRamp(prox);
          const shiftM = peakOffsetM * (0.28 + 0.72 * bell);

          let ux = Number.isFinite(v.ux) ? v.ux : nearW.ux;
          let uy = Number.isFinite(v.uy) ? v.uy : nearW.uy;
          const uL = Math.hypot(ux, uy) || 1.0;
          ux /= uL;
          uy /= uL;
          // Right-hand perpendicular normal
          const nx = -uy;
          const ny = ux;
          const relLat = (v.x - nearW.x) * nx + (v.y - nearW.y) * ny;
          let side = relLat < -1.5 ? -1 : 1;

          // Cliff check on TG: flip bypass side if chosen shoulder exceeds 22 deg slope
          if (TG && TG.elev) {
            const tPref = sampleTerrain(v.x + side * nx * shiftM, v.y + side * ny * shiftM);
            const tAlt = sampleTerrain(v.x - side * nx * shiftM, v.y - side * ny * shiftM);
            if (tPref.valid && tPref.slopeDeg > 22.0 && (!tAlt.valid || tAlt.slopeDeg < tPref.slopeDeg)) {
              side = -side;
            }
          }

          v.x += side * nx * shiftM;
          v.y += side * ny * shiftM;
          v.wreckBypassOffsetM = round2(shiftM);
          v.wreckBypassSide = side;
          v.wreckBypassId = nearW.id;
          bypassedCount += 1;
          if (shiftM > maxBypassOffsetM) maxBypassOffsetM = shiftM;
        }
      }

      const res = {
        wrecks,
        bypassedCount,
        maxBypassOffsetM: round2(maxBypassOffsetM),
        scKey: sk,
        tQuery: t
      };
      rs.lastWreckResult = res;
      return res;
    }

    function drawWreckMarkers(c) {
      if (!c) return;
      const wrecks = (rs.lastWreckResult && rs.lastWreckResult.wrecks) || [];
      if (!wrecks.length) return;
      const ppm = pxPerM();
      const z = cam.zoom || 1.0;
      const tAnim = Number(state.currentT || 0);

      c.save();
      for (let i = 0; i < wrecks.length; i++) {
        const w = wrecks[i];
        const pt = worldToScreen(w.x, w.y);
        const sx = pt[0], sy = pt[1];

        // Bypass clearance caution ring at >= 3.5x zoom
        if (z >= 3.5) {
          c.save();
          c.beginPath();
          c.setLineDash([4, 4]);
          c.arc(sx, sy, Math.max(10, 65.0 * ppm), 0, Math.PI * 2);
          c.strokeStyle = "rgba(251, 146, 60, 0.36)";
          c.lineWidth = 1.0;
          c.stroke();
          c.restore();
        }

        // Drifting dark charcoal smoke puffs downwind (NE -> SW Mojave wind drift)
        for (let p = 3; p >= 1; p--) {
          const drift = ((tAnim * 0.7 + i * 1.9 + p * 2.1) % 6.0) / 6.0;
          const px = sx - (4 + p * 5.5 + drift * 6);
          const py = sy - (3 + p * 4.5 + drift * 5);
          const pr = Math.max(3.0, (2.4 + p * 2.2) * Math.min(2.2, 0.75 + z * 0.08));
          c.beginPath();
          c.arc(px, py, pr, 0, Math.PI * 2);
          c.fillStyle = `rgba(30, 41, 59, ${(0.52 - p * 0.11).toFixed(2)})`;
          c.fill();
        }

        // Charred dark hull silhouette
        const ang = Math.atan2(-(w.uy || -1), w.ux || 0);
        const hL = Math.max(6.5, Math.min(18, 7.4 * ppm));
        const hW = Math.max(3.4, Math.min(9, 3.2 * ppm));
        c.save();
        c.translate(sx, sy);
        c.rotate(ang);
        c.fillStyle = "#1e293b";
        c.strokeStyle = "#f97316";
        c.lineWidth = 1.25;
        c.fillRect(-hL * 0.5, -hW * 0.5, hL, hW);
        c.strokeRect(-hL * 0.5, -hW * 0.5, hL, hW);
        // Burning hull flame core
        c.beginPath();
        c.arc(0, 0, Math.max(2.1, hW * 0.42), 0, Math.PI * 2);
        c.fillStyle = "#fb923c";
        c.fill();
        c.beginPath();
        c.arc(0, 0, Math.max(1.1, hW * 0.22), 0, Math.PI * 2);
        c.fillStyle = "#fef08a";
        c.fill();
        c.restore();

        if (z >= 6.0) {
          c.font = "700 9.5px ui-monospace, Menlo, monospace";
          c.fillStyle = "#fed7aa";
          c.fillText("WRECK", sx + 8, sy - 6);
        }
      }
      c.restore();
    }

    /* ==================== 2. #071 MTO FUEL/AMMO TAIL & #072 ROM COILS ==================== */
    function evaluateMtoLogisticsTail(tQuery, scKey) {
      const sk = resolveScKey(scKey);
      const t = Number.isFinite(Number(tQuery)) ? Number(tQuery) : Number(state.currentT || 0);
      const sc = getScenarioObj(sk);
      const primary = pickPrimaryCorridorAxis(sk, false);
      const axisId = primary.axisId;
      const axLen = axisId ? getAxisLengthKm(axisId) : 38.0;
      const tContact = getScenarioContactMin(sk);
      const fseLd = Number(sc.fse_ld_min ?? 0);
      const mtoLdMin = fseLd + 24;

      // Doctrinal 25-min stationary ROM / REARM halt right prior to Breach / 2E Commitment
      const romDurationMin = 25;
      const romStartMin = Math.max(fseLd + 68, Math.round(tContact - 55));
      const romEndMin = romStartMin + romDurationMin;
      const romActive = t >= romStartMin && t <= romEndMin;

      // Lead 1E distance along axis
      let sLeadKm = 0;
      if (primary.track && Array.isArray(primary.track.s_head_by_t)) {
        const sRaw = interpTrackS(primary.track.s_head_by_t, t);
        if (sRaw >= 0) sLeadKm = sRaw;
      } else {
        const frac = clamp((t - fseLd) / Math.max(30, tContact - fseLd), 0, 1);
        sLeadKm = frac * Math.max(18, axLen - 2.0);
      }

      // Freeze MTO progression smoothly during the 25-min stationary ROM coil
      let sLeadEff = sLeadKm;
      if (romActive && primary.track && Array.isArray(primary.track.s_head_by_t)) {
        const sRomSnap = interpTrackS(primary.track.s_head_by_t, romStartMin);
        if (sRomSnap >= 0) sLeadEff = sRomSnap;
      } else if (romActive) {
        sLeadEff = clamp((romStartMin - fseLd) / Math.max(30, tContact - fseLd), 0, 1) * Math.max(18, axLen - 2.0);
      }

      // MTO trails 9-13 km behind 1st Echelon (ATZM Fuel @ -9.8 km, TZM Ammo @ -11.8 km)
      const desiredFuelTrailKm = 9.8;
      const desiredAmmoTrailKm = 11.8;
      const sFuelKm = t < mtoLdMin ? 0.3 : clamp(sLeadEff - desiredFuelTrailKm, 0.4, Math.max(1.5, axLen - 9.0));
      const sAmmoKm = t < mtoLdMin ? 0.1 : clamp(sLeadEff - desiredAmmoTrailKm, 0.2, Math.max(1.0, sFuelKm - 1.4));
      const actualTrailGapKm = round2(Math.max(0, sLeadKm - sFuelKm));

      const bdaScale = clamp(state.bdaEch1 ?? 100, 0, 100) / 100;
      const atzmCount = bdaScale <= 0 ? 0 : Math.max(1, Math.round(24 * bdaScale));
      const tzmCount = bdaScale <= 0 ? 0 : Math.max(1, Math.round(18 * bdaScale));

      const dflt = CORRIDOR_DEFAULTS[ecoaCorridorBase(sk || state.ecoa)] || CORRIDOR_DEFAULTS.ECOA1;
      const fuelSamp = (axisId && sampleAxisAtS(axisId, sFuelKm)) || { x: dflt.eaX + 9000, y: dflt.eaY + 7000, ux: -0.6, uy: -0.8 };
      const ammoSamp = (axisId && sampleAxisAtS(axisId, sAmmoKm)) || { x: fuelSamp.x + 1600, y: fuelSamp.y + 1200, ux: -0.6, uy: -0.8 };
      const leadSamp = (axisId && sampleAxisAtS(axisId, Math.max(0.5, sLeadKm))) || { x: dflt.eaX, y: dflt.eaY, ux: -0.6, uy: -0.8 };

      // During ROM halt, TZM pulls forward alongside ATZM into a tight 280m x 180m clustered off-MSR coil!
      const romCx = fuelSamp.x - fuelSamp.uy * 140.0;
      const romCy = fuelSamp.y + fuelSamp.ux * 140.0;
      const atzmX = romActive ? romCx - fuelSamp.ux * 55 : fuelSamp.x;
      const atzmY = romActive ? romCy - fuelSamp.uy * 55 : fuelSamp.y;
      const tzmX = romActive ? romCx + fuelSamp.ux * 65 : ammoSamp.x;
      const tzmY = romActive ? romCy + fuelSamp.uy * 65 : ammoSamp.y;

      // Build deterministic truck positions for canvas rendering
      const trucks = [];
      const nDrawFuel = Math.min(atzmCount, 12);
      const nDrawAmmo = Math.min(tzmCount, 9);
      for (let i = 0; i < nDrawFuel; i++) {
        if (romActive) {
          const ang = (i / Math.max(1, nDrawFuel)) * Math.PI * 2;
          trucks.push({
            kind: "ATZM_FUEL",
            x: round1(atzmX + Math.cos(ang) * 95),
            y: round1(atzmY + Math.sin(ang) * 65),
            ux: fuelSamp.ux, uy: fuelSamp.uy
          });
        } else {
          const sPos = Math.max(0.1, sFuelKm - i * 0.085);
          const sp = (axisId && sampleAxisAtS(axisId, sPos)) || fuelSamp;
          trucks.push({ kind: "ATZM_FUEL", x: round1(sp.x), y: round1(sp.y), ux: sp.ux, uy: sp.uy });
        }
      }
      for (let i = 0; i < nDrawAmmo; i++) {
        if (romActive) {
          const ang = (i / Math.max(1, nDrawAmmo)) * Math.PI * 2 + 0.4;
          trucks.push({
            kind: "TZM_AMMO",
            x: round1(tzmX + Math.cos(ang) * 85),
            y: round1(tzmY + Math.sin(ang) * 60),
            ux: ammoSamp.ux, uy: ammoSamp.uy
          });
        } else {
          const sPos = Math.max(0.05, sAmmoKm - i * 0.095);
          const sp = (axisId && sampleAxisAtS(axisId, sPos)) || ammoSamp;
          trucks.push({ kind: "TZM_AMMO", x: round1(sp.x), y: round1(sp.y), ux: sp.ux, uy: sp.uy });
        }
      }

      let status = "MARCHING_TAIL";
      let speedKmh = 18.5;
      let vulnerabilityLevel = "MODERATE_SOFT_SKINNED";
      let windowLabel = `MTO Tail ${actualTrailGapKm.toFixed(1)} km aft of 1E`;

      if (t < mtoLdMin) {
        status = "STAGED_AA";
        speedKmh = 0;
        vulnerabilityLevel = "LOW_TAA_DISPERSED";
        windowLabel = `MTO Staged in TAA (LD ${fmtClock(mtoLdMin)})`;
      } else if (romActive) {
        status = "ROM_REARM_HALT";
        speedKmh = 0;
        vulnerabilityLevel = "HIGH_PAYOFF_DEEP_STRIKE";
        windowLabel = `ROM / REARM HALT (${Math.ceil(romEndMin - t)}m left) — HIGH-PAYOFF DEEP STRIKE WINDOW`;
      } else if (t > romEndMin && sLeadKm >= axLen - 2.0) {
        status = "BSA_ESTABLISHED";
        speedKmh = 0;
        vulnerabilityLevel = "ELEVATED_BSA_CLUSTER";
        windowLabel = "MTO Brigade Support Area Established";
      }

      const mto = {
        scKey: sk,
        tQuery: t,
        axisId,
        status,
        romActive,
        speedKmh,
        romStartMin,
        romEndMin,
        romDurationMin,
        romWindowClock: `${fmtClock(romStartMin)}–${fmtClock(romEndMin)}`,
        romRemainingMin: romActive ? round1(romEndMin - t) : 0,
        minutesToRom: t < romStartMin ? round1(romStartMin - t) : 0,
        trailGapKm: actualTrailGapKm,
        targetTrailBandKm: [9.0, 13.0],
        vulnerabilityLevel,
        windowLabel,
        totalTrucks: atzmCount + tzmCount,
        atzm: {
          label: "24x ATZM-10 KamAZ Fuelers",
          count: atzmCount,
          nominalCount: 24,
          sKm: round2(sFuelKm),
          x: round1(atzmX),
          y: round1(atzmY),
          mgrs: utmToMgrs8(atzmX, atzmY)
        },
        tzm: {
          label: "18x TZM Ammo Transloaders",
          count: tzmCount,
          nominalCount: 18,
          sKm: round2(sAmmoKm),
          x: round1(tzmX),
          y: round1(tzmY),
          mgrs: utmToMgrs8(tzmX, tzmY)
        },
        romCoil: {
          x: round1(romCx),
          y: round1(romCy),
          radXM: 280,
          radYM: 180,
          mgrs: utmToMgrs8(romCx, romCy)
        },
        leadAnchor: { x: round1(leadSamp.x), y: round1(leadSamp.y), sKm: round2(sLeadKm) },
        trucks
      };
      rs.lastMtoState = mto;
      return mto;
    }

    function drawMtoLogisticsTail(c, frameData) {
      if (!c || !rs.showMtoTail) return;
      const sk = resolveScKey();
      const t = Number(state.currentT || 0);
      const mto = evaluateMtoLogisticsTail(t, sk);
      if (!mto || mto.totalTrucks <= 0) return;

      const ppm = pxPerM();
      const pFuel = worldToScreen(mto.atzm.x, mto.atzm.y);
      const pAmmo = worldToScreen(mto.tzm.x, mto.tzm.y);
      const e1Center = (frameData && Array.isArray(frameData.ech1Centroid))
        ? frameData.ech1Centroid
        : [mto.leadAnchor.x, mto.leadAnchor.y];
      const pLead = worldToScreen(e1Center[0], e1Center[1]);

      c.save();
      // Dashed amber sustainment tether from MTO tail -> 1E maneuver force
      c.beginPath();
      c.setLineDash([7, 5]);
      c.moveTo(pAmmo[0], pAmmo[1]);
      c.lineTo(pFuel[0], pFuel[1]);
      c.lineTo(pLead[0], pLead[1]);
      c.strokeStyle = mto.romActive ? "rgba(249, 115, 22, 0.82)" : "rgba(245, 158, 11, 0.55)";
      c.lineWidth = mto.romActive ? 2.0 : 1.4;
      c.stroke();
      c.setLineDash([]);

      // Draw stationary ROM / REARM high-payoff vulnerability coil when active
      if (mto.romActive) {
        const pRom = worldToScreen(mto.romCoil.x, mto.romCoil.y);
        const rx = Math.max(18, mto.romCoil.radXM * ppm);
        const ry = Math.max(12, mto.romCoil.radYM * ppm);
        c.beginPath();
        c.ellipse(pRom[0], pRom[1], rx, ry, 0, 0, Math.PI * 2);
        c.fillStyle = "rgba(239, 68, 68, 0.22)";
        c.fill();
        c.lineWidth = 2.0;
        c.strokeStyle = "#f97316";
        c.setLineDash([5, 3]);
        c.stroke();
        c.setLineDash([]);
      }

      // Draw individual soft-skinned ATZM & TZM markers
      for (let i = 0; i < mto.trucks.length; i++) {
        const tr = mto.trucks[i];
        const tp = worldToScreen(tr.x, tr.y);
        const isFuel = tr.kind === "ATZM_FUEL";
        c.fillStyle = isFuel ? "#f59e0b" : "#fb7185";
        c.strokeStyle = "#0b1220";
        c.lineWidth = 1.0;
        c.fillRect(tp[0] - 3, tp[1] - 2.2, 6, 4.4);
        c.strokeRect(tp[0] - 3, tp[1] - 2.2, 6, 4.4);
      }

      // Zoom-adaptive deconflicted MTO pill tag
      const compact = (cam.zoom || 1.0) < 3.5;
      const pillTxt = compact
        ? (mto.romActive ? "MTO ROM HPT" : `MTO ${mto.trailGapKm.toFixed(1)}k`)
        : (mto.romActive
            ? `MTO ROM HALT · ${mto.atzm.count} ATZM + ${mto.tzm.count} TZM · HPT DEEP STRIKE`
            : `MTO TAIL (${mto.trailGapKm.toFixed(1)}k aft) · ${mto.atzm.count} ATZM · ${mto.tzm.count} TZM`);
      if (!_inBatchOverlayDraw) _placedStep4Rects = [];
      placeAndDrawStep4Pill(c, pFuel[0], pFuel[1], pillTxt, {
        compact,
        kind: "mto",
        preferCenterAbove: true,
        bg: mto.romActive ? "rgba(127, 29, 29, 0.92)" : "rgba(15, 23, 42, 0.88)",
        stroke: mto.romActive ? "#fb923c" : "#f59e0b",
        fg: mto.romActive ? "#fef08a" : "#fde68a",
        lineWidth: 1.2
      });
      c.restore();
    }

    /* ==================== 3. #034 OPFOR FA BASIC-LOAD & 20-MIN TZM RELOAD LULL ==================== */
    function evaluateFaAmmoLull(tQuery, frameData, scKeyOpt) {
      const sk = resolveScKey(scKeyOpt);
      const t = Number.isFinite(Number(tQuery)) ? Number(tQuery) : Number(state.currentT || 0);
      const tContact = getScenarioContactMin(sk);
      const isTowed12 = String(state.btgVariant || "").toUpperCase() === "MTZD_12";
      const ewKilled = Boolean(state.killEw21);
      const bdaMult = clamp(state.bdaEch1 ?? 100, 0, 100) / 100;

      const surgeDurationMin = 32;
      const lullDurationMin = isTowed12 ? 25 : 20;
      const cycleLenMin = surgeDurationMin + lullDurationMin; // 52 min (or 57 min for towed 2A65)
      const surgeStartMin = Math.round(tContact - 18);
      const firstLullStartMin = surgeStartMin + surgeDurationMin;
      const firstLullEndMin = firstLullStartMin + lullDurationMin;

      let phase = "PRE_CONTACT_HARASS";
      let inLull = false;
      let firesVolumePct = 25;
      let firesDropPct = 0;
      let basicLoadPct = 100;
      let cycleNum = 0;
      let activeLullStart = firstLullStartMin;
      let activeLullEnd = firstLullEndMin;
      let minutesToNextLull = Math.max(0, firstLullStartMin - t);
      let lullRemainingMin = 0;

      if (t < surgeStartMin) {
        phase = "PRE_CONTACT_HARASS";
        const preFrac = clamp((t - Math.max(0, surgeStartMin - 90)) / 90, 0, 1);
        basicLoadPct = Math.round(100 - preFrac * 10);
        firesVolumePct = t < 45 ? 10 : 25;
      } else {
        const elapsed = t - surgeStartMin;
        cycleNum = Math.floor(elapsed / cycleLenMin) + 1;
        const posInCycle = elapsed % cycleLenMin;
        activeLullStart = surgeStartMin + (cycleNum - 1) * cycleLenMin + surgeDurationMin;
        activeLullEnd = activeLullStart + lullDurationMin;

        if (posInCycle < surgeDurationMin) {
          phase = cycleNum === 1 ? "SURGE_PREP_BURN" : "SUSTAINED_FIRE_CYCLE";
          const burnFrac = posInCycle / surgeDurationMin;
          basicLoadPct = Math.round(90 - burnFrac * 72); // drains 90% -> 18%
          firesVolumePct = cycleNum === 1 ? 100 : 80;
          minutesToNextLull = round1(surgeDurationMin - posInCycle);
        } else {
          phase = "TZM_TRANSLOAD_LULL";
          inLull = true;
          const reloadFrac = (posInCycle - surgeDurationMin) / lullDurationMin;
          basicLoadPct = Math.round(18 + reloadFrac * 68); // reloads 18% -> 86%
          firesDropPct = 70;
          firesVolumePct = 30; // 70% drop during forced TZM transload!
          lullRemainingMin = round1(lullDurationMin - (posInCycle - surgeDurationMin));
          minutesToNextLull = 0;
        }
      }

      // Modulate effective fires volume by BDA, towed 2A65 lag, and EW/IFC disruption
      let effFiresPct = firesVolumePct * bdaMult;
      if (isTowed12 && !inLull) effFiresPct *= 0.85;
      if (ewKilled) effFiresPct *= 0.80;
      effFiresPct = Math.round(clamp(effFiresPct, 0, 100));

      const killChainLatencyMin = ewKilled ? 11.5 : (isTowed12 ? 7.5 : 3.5);
      const activePaasCount = frameData && frameData.paaBoxes
        ? Object.keys(frameData.paaBoxes).length
        : RED_PAAS.length;

      let blueBreachCue = `WAIT — OPFOR Surge Fires Active (Lull in ${Math.ceil(minutesToNextLull)}m @ ${fmtClock(activeLullStart)})`;
      if (inLull) {
        blueBreachCue = `OPEN — OPFOR FA -${firesDropPct}% TZM Reload Lull (${Math.ceil(lullRemainingMin)}m left) — Ideal SOSRA Breach Window`;
      } else if (t < surgeStartMin) {
        blueBreachCue = `PREP — OPFOR Surge starts ${fmtClock(surgeStartMin)}; First ${lullDurationMin}m TZM Lull @ ${fmtClock(firstLullStartMin)}`;
      }

      const res = {
        scKey: sk,
        tQuery: t,
        phase,
        inLull,
        cycleNum,
        firesVolumePct: Math.round(firesVolumePct),
        effectiveFiresVolumePct: effFiresPct,
        firesDropPct,
        basicLoadPct: clamp(basicLoadPct, 0, 100),
        surgeStartMin,
        surgeDurationMin,
        lullStartMin: activeLullStart,
        lullEndMin: activeLullEnd,
        lullDurationMin,
        minutesToNextLull: round1(minutesToNextLull),
        lullRemainingMin: round1(lullRemainingMin),
        nextLullClock: fmtClock(activeLullStart),
        lullWindowClock: `${fmtClock(activeLullStart)}–${fmtClock(activeLullEnd)}`,
        killChainLatencyMin,
        activePaasCount,
        blueBreachCue
      };
      rs.lastFaLull = res;
      return res;
    }

    /* ==================== 4. #064 BLUE SOSRA BREACH-TIMING VS 214TH CAR ==================== */
    function evaluateSosraBreachVsCar(tQuery, scKey, frameData, opts) {
      const sk = resolveScKey(scKey);
      const t = Number.isFinite(Number(tQuery)) ? Number(tQuery) : Number(state.currentT || 0);
      const o = opts || {};
      const posture = ecoaPosture(sk || state.ecoa);
      const faLull = evaluateFaAmmoLull(t, frameData, sk);
      const ewKilled = Boolean(state.killEw21);
      const bda1 = clamp(state.bdaEch1 ?? 100, 0, 100);
      const varId = String(state.btgVariant || "MECH_APC_21").toUpperCase();

      let obstacleType = String(o.obstacleType || rs.sosraObstacleType || "auto").toLowerCase();
      if (obstacleType === "auto") {
        obstacleType = posture === "MOBILE" ? "scatterable" : "complex";
      }
      const reductionAsset = String(o.reductionAsset || rs.sosraReductionAsset || "miclic_plow").toLowerCase();
      const smokeOn = o.smokeOn !== undefined ? Boolean(o.smokeOn) : Boolean(rs.sosraSmokeOn);

      // 5 Doctrinal SOSRA Stages (ATP 3-90.4)
      let suppressMin = 6.0;
      if (faLull.inLull) suppressMin -= 2.0;
      if (ewKilled) suppressMin -= 1.0;
      if (bda1 < 75) suppressMin -= 1.0;
      suppressMin = round1(clamp(suppressMin, 3.0, 10.0));

      const obscureMin = round1(smokeOn ? 4.0 : 7.0);

      let secureMin = 8.0 * (0.62 + 0.38 * (bda1 / 100));
      if (faLull.inLull) secureMin -= 1.5;
      secureMin = round1(clamp(secureMin, 4.5, 10.0));

      let baseReduce = obstacleType === "scatterable" ? 14.0 : (obstacleType === "standard" ? 18.0 : 26.0);
      const assetMult = reductionAsset === "abv_dual" ? 0.82 : (reductionAsset === "hand_breach" ? 1.45 : 1.0);
      let reduceMin = baseReduce * assetMult;
      if (faLull.inLull) reduceMin -= 3.0;
      if (ewKilled) reduceMin -= 1.5;
      reduceMin = round1(clamp(reduceMin, 10.0, 38.0));

      let assaultMin = 10.0;
      if (faLull.inLull) assaultMin -= 1.5;
      if (bda1 <= 65) assaultMin -= 2.0;
      assaultMin = round1(clamp(assaultMin, 6.0, 14.0));

      const totalBreachMin = round1(suppressMin + obscureMin + secureMin + reduceMin + assaultMin);

      // Compute OPFOR 214th Tank BN (CAR) Counterattack Arrival Clock
      let baseCarMin = posture === "MOBILE" ? 26.0 : (posture === "AREA" ? 42.0 : 38.0);
      const breachXy = getBreachOrEaXY(sk);

      // If live 214th Tank BN vehicles exist in frameData, modulate CAR travel time by real distance
      if (frameData && Array.isArray(frameData.allVeh) && frameData.allVeh.length) {
        let sx = 0, sy = 0, n214 = 0;
        for (let i = 0; i < frameData.allVeh.length; i++) {
          const v = frameData.allVeh[i];
          if (v.bnId === "BN_214_TK") { sx += v.x; sy += v.y; n214 += 1; }
        }
        if (n214 > 0) {
          const distKm = Math.hypot((sx / n214) - breachXy[0], (sy / n214) - breachXy[1]) / 1000.0;
          const reactLagMin = posture === "MOBILE" ? 14.0 : 24.0;
          const sprintMin = clamp((distKm / 26.0) * 60.0, 4.0, 36.0);
          baseCarMin = 0.55 * baseCarMin + 0.45 * (reactLagMin + sprintMin);
        }
      }

      let carArrivalMin = baseCarMin;
      if (ewKilled) carArrivalMin += 12.0;                       // C2/IFC disruption delays CAR release
      if (bda1 < 85) carArrivalMin += (100 - bda1) * 0.22;       // 1E attrition / reorg drag
      if (varId === "MTZD_12") carArrivalMin += 8.0;
      else if (varId === "TANK_24") carArrivalMin -= 5.0;

      // Active FASCAM within 6.5 km of breach/CAR interdicts CAR axis
      const activeFascams = (Array.isArray(state.fascamDrops) ? state.fascamDrops : []).filter((dr) => {
        const dur = Number(dr.durationMin || 240);
        return t >= Number(dr.tDrop || 0) && t <= Number(dr.tDrop || 0) + dur &&
          Math.hypot(Number(dr.x) - breachXy[0], Number(dr.y) - breachXy[1]) <= 6500;
      });
      if (activeFascams.length > 0) {
        carArrivalMin += 22.0;
      }
      carArrivalMin = round1(clamp(carArrivalMin, 14.0, 95.0));

      const marginMin = round1(carArrivalMin - totalBreachMin);
      let status = "GO";
      let recommendation = "Breach completes cleanly before 214th CAR reaches flank; assault force consolidates far side.";
      if (marginMin < 0) {
        status = "FAIL_FLANKED";
        recommendation = `FLANKED (${Math.abs(marginMin)}m late): Time breach for ${faLull.nextLullClock} TZM FA lull, kill 21st EW, or drop FASCAM on CAR axis!`;
      } else if (marginMin < 6.0) {
        status = "AT_RISK";
        recommendation = `Razor-thin +${marginMin}m margin: Use obscuration smoke + pre-planned FASCAM/155mm on 214th CAR coil.`;
      }

      const res = {
        scKey: sk,
        tQuery: t,
        posture,
        obstacleType,
        reductionAsset,
        smokeOn,
        totalBreachMin,
        carArrivalMin,
        marginMin,
        status,
        faLullActive: faLull.inLull,
        killEw21: ewKilled,
        bdaEch1: bda1,
        fascamBlockingCar: activeFascams.length > 0,
        breakdown: {
          suppressMin,
          obscureMin,
          secureMin,
          reduceMin,
          assaultMin
        },
        recommendation
      };
      rs.lastSosra = res;
      return res;
    }

    /* ==================== 5. #083 81ST MBCT ISV HIGH-ANGLE JAVELIN AMBUSH PINS ==================== */
    function computeJavelinSectorAndExfil(ox, oy, variant) {
      const maxRangeM = variant === "LWCLU" ? 4000 : 2500;
      const minRangeM = 65;
      const hObs = 1.6;
      const hTgt = 2.4;
      const tObs = sampleTerrain(ox, oy);
      const zObs = tObs.elevM + hObs;

      // 48-ray DEM viewshed polygon cached once per pin
      const nRays = 48;
      const stepM = 125;
      const nSteps = Math.floor(maxRangeM / stepM);
      const poly = [];
      let clearRays = 0;

      for (let r = 0; r < nRays; r++) {
        const ang = (r / nRays) * Math.PI * 2;
        const ca = Math.cos(ang), sa = Math.sin(ang);
        let maxSlope = -1e9;
        let visDist = minRangeM;
        for (let s = 1; s <= nSteps; s++) {
          const d = s * stepM;
          const px = ox + ca * d;
          const py = oy + sa * d;
          const tPt = sampleTerrain(px, py);
          const zG = tPt.elevM;
          const slopeG = (zG - zObs) / d;
          const slopeT = (zG + hTgt - zObs) / d;
          if (d <= 160 || slopeT >= maxSlope - 0.0005) {
            visDist = d;
          }
          if (slopeG > maxSlope) maxSlope = slopeG;
        }
        if (visDist >= maxRangeM * 0.45) clearRays += 1;
        poly.push([round1(ox + ca * visDist), round1(oy + sa * visDist), visDist]);
      }

      // Scan 16 bearings at 350m radius to find best reverse-slope concealed ISV mount-up hide
      const eaXy = getBreachOrEaXY(resolveScKey());
      const hikeDistM = 350;
      let bestHide = { x: ox, y: oy - hikeDistM, elevM: tObs.elevM - 10, slopeDeg: 8, masked: true, score: -1e9 };
      for (let i = 0; i < 16; i++) {
        const ang = (i / 16) * Math.PI * 2;
        const hx = ox + Math.cos(ang) * hikeDistM;
        const hy = oy + Math.sin(ang) * hikeDistM;
        const th = sampleTerrain(hx, hy);
        const losToEa = checkDemLos(hx, hy, eaXy[0], eaXy[1], 2.0, 2.5, 180);
        const masked = !losToEa.clear;
        const elevDrop = tObs.elevM - th.elevM; // positive = downhill reverse-slope hide
        const trafficable = th.slopeDeg <= 24.0;
        // Prefer masked reverse-slope pockets that are ISV-trafficable (<=24 deg) & lower than firing crest
        const score = (masked ? 50 : 0) + (trafficable ? 30 : -40) + clamp(elevDrop, -20, 45) * 0.9 - Math.max(0, th.slopeDeg - 16) * 1.4;
        if (score > bestHide.score) {
          bestHide = {
            x: round1(hx),
            y: round1(hy),
            elevM: round1(th.elevM),
            slopeDeg: round1(th.slopeDeg),
            elevDropM: round1(elevDrop),
            masked,
            trafficable,
            mgrs: utmToMgrs8(hx, hy),
            score
          };
        }
      }

      return {
        minRangeM,
        maxRangeM,
        elevM: round1(tObs.elevM),
        slopeDeg: round1(tObs.slopeDeg),
        surfLabel: tObs.surfLabel,
        isIsvAdvantageTerrain: tObs.slopeDeg >= 18.0,
        coveragePct: Math.round((clearRays / nRays) * 100),
        sectorPoly: poly,
        hikeDistM,
        isvHide: bestHide
      };
    }

    function addJavelinAmbushPin(x, y, label, opts) {
      const ux = Number(x);
      const uy = Number(y);
      if (!Number.isFinite(ux) || !Number.isFinite(uy)) return null;
      const o = opts || {};
      const variant = String(o.variant || rs.javVariant || "CLU_BLOCK_I").toUpperCase();
      const idx = rs.javelinPins.length + 1;
      const geom = computeJavelinSectorAndExfil(ux, uy, variant);

      const pin = {
        id: `JAV_${idx}`,
        label: cleanDisplay(label || `ISV JAV-${idx}`),
        variant,
        x: round1(ux),
        y: round1(uy),
        mgrs: utmToMgrs8(ux, uy),
        minRangeM: geom.minRangeM,
        maxRangeM: geom.maxRangeM,
        elevM: geom.elevM,
        slopeDeg: geom.slopeDeg,
        surfLabel: geom.surfLabel,
        isIsvAdvantageTerrain: geom.isIsvAdvantageTerrain,
        coveragePct: geom.coveragePct,
        sectorPoly: geom.sectorPoly,
        hikeDistM: geom.hikeDistM,
        isvHide: geom.isvHide,
        topAttackBypassPct: 95,
        exposedRedTotal: 0,
        exposedArmorCount: 0,
        exposedUnits: [],
        nearestTargetM: null,
        displacementMin: 0,
        counterfireArrivalMin: 3.5,
        survivalMarginMin: 0,
        exfilStatus: "SURVIVES_CLEAN"
      };
      rs.javelinPins.push(pin);
      return pin;
    }

    function clearJavelinPins() {
      const prev = rs.javelinPins.length;
      rs.javelinPins = [];
      return prev;
    }

    function evaluateJavelinPins(tQuery, frameData) {
      const t = Number.isFinite(Number(tQuery)) ? Number(tQuery) : Number(state.currentT || 0);
      const allVeh = (frameData && Array.isArray(frameData.allVeh)) ? frameData.allVeh : [];
      const ewKilled = Boolean(state.killEw21);
      const isTowed12 = String(state.btgVariant || "").toUpperCase() === "MTZD_12";
      // Nominal 2S19 counterfire 3.5 min vs 11.5 min EW-degraded (7.5 min towed 2A65)
      const counterfireArrivalMin = ewKilled ? 11.5 : (isTowed12 ? 7.5 : 3.5);

      let totalExposedArmor = 0;
      const evaluated = rs.javelinPins.map((pin) => {
        let exposedRed = 0;
        let exposedArmor = 0;
        let nearestM = Infinity;
        const unitSet = new Set();

        for (let i = 0; i < allVeh.length; i++) {
          const v = allVeh[i];
          if (!v || !Number.isFinite(v.x) || !Number.isFinite(v.y)) continue;
          const dist = Math.hypot(v.x - pin.x, v.y - pin.y);
          if (dist < pin.minRangeM || dist > pin.maxRangeM) continue;
          const los = checkDemLos(pin.x, pin.y, v.x, v.y, 1.6, 2.4, 95);
          if (los.clear) {
            exposedRed += 1;
            const pc = String(v.pclass || "").toUpperCase();
            if (pc !== "LOG" && pc !== "C2") exposedArmor += 1;
            if (dist < nearestM) nearestM = dist;
            unitSet.add(v.short || v.unitId || "OPFOR");
          }
        }

        // Reverse-slope 350m hike to concealed ISV mount-up + dash clear of 152mm burst radius
        const engageMin = 0.50; // 30s CLU lock + fire-and-forget break
        const isGoodRevSlope = Boolean(pin.isvHide && pin.isvHide.masked && pin.isvHide.elevDropM >= 8);
        const hikeSpeedMps = isGoodRevSlope ? 2.45 : (pin.isvHide && pin.isvHide.masked ? 1.95 : 1.65);
        const hikeMin = (pin.hikeDistM / hikeSpeedMps) / 60.0;
        const mountDashMin = 0.45;
        const displacementMin = round2(engageMin + hikeMin + mountDashMin);
        const survivalMarginMin = round2(counterfireArrivalMin - displacementMin);
        const exfilStatus = survivalMarginMin >= 1.5
          ? "SURVIVES_CLEAN"
          : (survivalMarginMin >= 0.0 ? "RAZOR_MARGIN" : "COUNTERFIRE_RISK");

        pin.exposedRedTotal = exposedRed;
        pin.exposedArmorCount = exposedArmor;
        pin.exposedUnits = Array.from(unitSet).slice(0, 6);
        pin.nearestTargetM = Number.isFinite(nearestM) ? Math.round(nearestM) : null;
        pin.counterfireArrivalMin = counterfireArrivalMin;
        pin.displacementMin = displacementMin;
        pin.survivalMarginMin = survivalMarginMin;
        pin.exfilStatus = exfilStatus;
        totalExposedArmor += exposedArmor;

        return {
          id: pin.id,
          label: pin.label,
          variant: pin.variant,
          x: pin.x,
          y: pin.y,
          mgrs: pin.mgrs,
          elevM: pin.elevM,
          slopeDeg: pin.slopeDeg,
          isIsvAdvantageTerrain: pin.isIsvAdvantageTerrain,
          minRangeM: pin.minRangeM,
          maxRangeM: pin.maxRangeM,
          exposedRedTotal: exposedRed,
          exposedArmorCount: exposedArmor,
          exposedUnits: pin.exposedUnits,
          nearestTargetM: pin.nearestTargetM,
          topAttackBypassPct: pin.topAttackBypassPct,
          hikeDistM: pin.hikeDistM,
          isvHide: pin.isvHide,
          displacementMin,
          counterfireArrivalMin,
          survivalMarginMin,
          exfilStatus,
          tQuery: t
        };
      });

      return {
        pins: evaluated,
        pinCount: evaluated.length,
        totalExposedArmor,
        counterfireArrivalMin
      };
    }

    function drawJavelinAmbushPins(c, frameData) {
      if (!c || !rs.javelinPins.length) return;
      evaluateJavelinPins(state.currentT, frameData);
      const z = cam.zoom || 1.0;

      c.save();
      for (let i = 0; i < rs.javelinPins.length; i++) {
        const pin = rs.javelinPins[i];
        const pOrigin = worldToScreen(pin.x, pin.y);

        // 1. DEM-clipped Javelin engagement sector polygon
        if (Array.isArray(pin.sectorPoly) && pin.sectorPoly.length >= 3) {
          c.beginPath();
          for (let k = 0; k < pin.sectorPoly.length; k++) {
            const sp = worldToScreen(pin.sectorPoly[k][0], pin.sectorPoly[k][1]);
            if (k === 0) c.moveTo(sp[0], sp[1]);
            else c.lineTo(sp[0], sp[1]);
          }
          c.closePath();
          c.fillStyle = pin.isIsvAdvantageTerrain
            ? "rgba(20, 184, 166, 0.14)"
            : "rgba(245, 158, 11, 0.12)";
          c.fill();
          c.strokeStyle = pin.isIsvAdvantageTerrain ? "rgba(45, 212, 191, 0.72)" : "rgba(251, 191, 36, 0.72)";
          c.lineWidth = 1.3;
          c.setLineDash([5, 3]);
          c.stroke();
          c.setLineDash([]);
        }

        // 2. Dashed reverse-slope 350m hike route to concealed ISV mount-up point
        if (pin.isvHide) {
          const pHide = worldToScreen(pin.isvHide.x, pin.isvHide.y);
          c.beginPath();
          c.setLineDash([4, 3]);
          c.moveTo(pOrigin[0], pOrigin[1]);
          c.lineTo(pHide[0], pHide[1]);
          c.strokeStyle = pin.exfilStatus === "COUNTERFIRE_RISK" ? "#ef4444" : "#38bdf8";
          c.lineWidth = 1.8;
          c.stroke();
          c.setLineDash([]);

          // ISV mount-up chevron marker
          c.fillStyle = "#0ea5e9";
          c.strokeStyle = "#f8fafc";
          c.lineWidth = 1.2;
          c.fillRect(pHide[0] - 4.5, pHide[1] - 3.5, 9, 7);
          c.strokeRect(pHide[0] - 4.5, pHide[1] - 3.5, 9, 7);
          if (z >= 3.5) {
            c.font = "700 9px ui-monospace, Menlo, monospace";
            c.fillStyle = "#bae6fd";
            c.fillText("ISV HIDE 350m", pHide[0] + 7, pHide[1] + 3);
          }
        }

        // 3. Blue Infantry ATGM Diamond Icon
        const r = 7;
        c.beginPath();
        c.moveTo(pOrigin[0], pOrigin[1] - r);
        c.lineTo(pOrigin[0] + r, pOrigin[1]);
        c.lineTo(pOrigin[0], pOrigin[1] + r);
        c.lineTo(pOrigin[0] - r, pOrigin[1]);
        c.closePath();
        c.fillStyle = "#0284c7";
        c.fill();
        c.strokeStyle = "#5eead4";
        c.lineWidth = 1.6;
        c.stroke();

        // Zoom-adaptive deconflicted status badge
        const compact = z < 3.5;
        const sign = pin.survivalMarginMin >= 0 ? "+" : "";
        const txt = compact
          ? `JAV-${i + 1} ${Math.round(pin.slopeDeg)}° · ${pin.exposedArmorCount}R`
          : `${pin.label} (${pin.slopeDeg}°) · ${pin.exposedArmorCount} Red · ${sign}${pin.survivalMarginMin.toFixed(1)}m EXFIL`;
        if (!_inBatchOverlayDraw && i === 0) _placedStep4Rects = [];
        placeAndDrawStep4Pill(c, pOrigin[0], pOrigin[1], txt, {
          compact,
          kind: "javelin",
          preferLeft: true,
          bg: "rgba(7, 20, 38, 0.90)",
          stroke: pin.exfilStatus === "COUNTERFIRE_RISK" ? "#ef4444" : "#14b8a6",
          fg: pin.exfilStatus === "COUNTERFIRE_RISK" ? "#fca5a5" : "#99f6e4",
          lineWidth: 1.1
        });
      }
      c.restore();
    }

    /* ==================== 6. #054 BLUE TOC >20s RF BURST & #086 CP SURVIVABILITY AUDITOR ==================== */
    function getLiveRedOrlanPositions(tQuery) {
      const orbits = Array.isArray(INTEL.uas_orbits) ? INTEL.uas_orbits : [];
      const out = [];
      for (let i = 0; i < orbits.length; i++) {
        const ob = orbits[i];
        if (!ob || String(ob.faction || "RED").toUpperCase() !== "RED" || !Array.isArray(ob.center_xy)) continue;
        const period = Math.max(4, Number(ob.period_min || 16));
        const theta = ((tQuery / period) + Number(ob.phase_offset || 0)) * Math.PI * 2;
        const rot = (Number(ob.rot_deg || 0) * Math.PI) / 180;
        const lx = Math.cos(theta) * Number(ob.rx_m || 3500);
        const ly = Math.sin(theta) * Number(ob.ry_m || 1600);
        const ox = Number(ob.center_xy[0]) + lx * Math.cos(rot) - ly * Math.sin(rot);
        const oy = Number(ob.center_xy[1]) + lx * Math.sin(rot) + ly * Math.cos(rot);
        out.push({
          id: ob.id || `UAS_${i}`,
          name: ob.name || ob.platform || "Orlan-10",
          isLeer3: /leer/i.test(String(ob.platform || ob.name || "")),
          x: ox,
          y: oy,
          aglM: 1200,
          thermalRangeM: Number(ob.thermal_range_m || 6000)
        });
      }
      return out;
    }

    function auditBlueCpSite(x, y, burstSecIn, fiberStandoffMIn, frameData) {
      const ux = Number(x);
      const uy = Number(y);
      const burstSec = clamp(burstSecIn !== undefined ? burstSecIn : rs.cpBurstSec, 1, 120);
      const fiberStandoffM = clamp(fiberStandoffMIn !== undefined ? fiberStandoffMIn : rs.cpFiberStandoffM, 0, 2000);
      const t = Number(state.currentT || 0);
      const ewKilled = Boolean(state.killEw21);
      const isMtzd12 = String(state.btgVariant || "").toUpperCase() === "MTZD_12";
      const ewOff = ewKilled || isMtzd12;

      const tSite = sampleTerrain(ux, uy);
      const fixes = [];

      // 1. #054 RF Burst Counter-DF Risk Gauge (<15s safe vs >20s 3-cut Red HF/VHF DF fix!)
      let rfDfRisk = "LOW_SAFE";
      let dfFixProbPct = Math.round(burstSec * 1.1);
      let dfPenalty = 0;
      let counterfireStrikeMin = null;
      if (burstSec > 20) {
        rfDfRisk = ewOff ? "ELEVATED_EW_DEGRADED" : "CRITICAL_3CUT_DF_FIX";
        dfFixProbPct = ewOff ? clamp(Math.round(28 + (burstSec - 20) * 1.0), 25, 60) : clamp(Math.round(64 + (burstSec - 20) * 1.6), 64, 96);
        dfPenalty = ewOff ? 12 : 34;
        counterfireStrikeMin = ewOff ? 11.5 : 4.0;
        fixes.push(`Cut RF burst from ${Math.round(burstSec)}s to ≤15s (EMCON): >20s enables 3-cut Red HF/VHF DF fix → BM-21 salvo in ${counterfireStrikeMin}m.`);
      } else if (burstSec > 15) {
        rfDfRisk = "ELEVATED";
        dfFixProbPct = Math.round(24 + (burstSec - 15) * 6.0);
        dfPenalty = ewOff ? 5 : 13;
        fixes.push(`Tighten RF transmissions from ${Math.round(burstSec)}s to <15s burst to prevent Red DF lob convergence.`);
      }

      // 2. #055 / #086 Single-Mode Fiber Antenna Standoff (300-1,000m doctrinal sweet spot)
      let fiberStatus = "DOCTRINAL_SAFE";
      let fiberPenalty = 0;
      let fiberBonus = 0;
      if (fiberStandoffM < 150) {
        fiberStatus = "COLOCATED_LETHAL";
        fiberPenalty = 32;
        fixes.push(`Remote RF antennas 300–1,000 m via single-mode fiber (currently ${Math.round(fiberStandoffM)} m — counterfire hits TOC tents directly!).`);
      } else if (fiberStandoffM < 300) {
        fiberStatus = "MARGINAL_SHEAF_RISK";
        fiberPenalty = 16;
        fixes.push(`Extend SM fiber remoting from ${Math.round(fiberStandoffM)} m to ≥300 m (outside 250 m BM-21 rocket sheaf lethal radius).`);
      } else if (fiberStandoffM <= 1000) {
        fiberStatus = "DOCTRINAL_SAFE";
        fiberBonus = burstSec > 20 ? 12 : 6;
      } else {
        fiberStatus = "EXTENDED_FIBER_REEL";
        fiberPenalty = 2;
        fiberBonus = 8;
      }

      // Compute optimal remoted mast coordinate fiberStandoffM away (slightly upslope/offset NE/E)
      const mastAz = 0.85;
      const mastX = round1(ux + Math.cos(mastAz) * fiberStandoffM);
      const mastY = round1(uy + Math.sin(mastAz) * fiberStandoffM);

      // 3. Live Orlan-10 EO/IR LOS & Leer-3 DF LOB Threat Check
      const orlans = getLiveRedOrlanPositions(t);
      const threatLobs = [];
      let orlanSpotted = false;
      let leer3LobCount = 0;
      let minOrlanKm = 99.0;

      for (let i = 0; i < orlans.length; i++) {
        const ob = orlans[i];
        const distM = Math.hypot(ob.x - ux, ob.y - uy);
        const distKm = distM / 1000.0;
        if (distKm < minOrlanKm) minOrlanKm = distKm;
        if (!ewOff && distM <= ob.thermalRangeM + 1500) {
          const los = checkDemLos(ob.x, ob.y, ux, uy, ob.aglM, 4.0, 220);
          if (los.clear) {
            orlanSpotted = true;
            threatLobs.push({ fromX: round1(ob.x), fromY: round1(ob.y), label: ob.name, kind: "ORLAN_EO", distKm: round1(distKm) });
          }
        }
        if (!ewOff && ob.isLeer3 && distM <= 22000) {
          leer3LobCount += 1;
          threatLobs.push({ fromX: round1(ob.x), fromY: round1(ob.y), label: "Leer-3 Airborne DF", kind: "LEER3_DF", distKm: round1(distKm) });
        }
      }

      // Check scenario C2 EW/GCS node (S20 Leer-3 ground station)
      const sc = getScenarioObj(resolveScKey());
      const c2Nodes = (sc.c2_sensor_network && Array.isArray(sc.c2_sensor_network.nodes)) ? sc.c2_sensor_network.nodes : [];
      for (let i = 0; i < c2Nodes.length; i++) {
        const cn = c2Nodes[i];
        if (!cn || !Array.isArray(cn.xy)) continue;
        if (/ew|leer|gcs/i.test(String(cn.category || cn.id || cn.label || ""))) {
          const d = Math.hypot(Number(cn.xy[0]) - ux, Number(cn.xy[1]) - uy);
          if (!ewOff && d <= 18000) {
            leer3LobCount += 1;
            threatLobs.push({ fromX: round1(cn.xy[0]), fromY: round1(cn.xy[1]), label: cn.short || "21st EW DF", kind: "EW_DF", distKm: round1(d / 1000) });
          }
        }
      }

      let orlanPenalty = 0;
      if (orlanSpotted) {
        orlanPenalty = 18;
        fixes.push("Site inside active Orlan-10 EO/IR orbit LOS — add ULCANS multispectral netting + break vehicle silhouettes under wadi bank.");
      }
      let leer3Penalty = 0;
      if (leer3LobCount > 0 && burstSec > 15) {
        leer3Penalty = Math.min(14, leer3LobCount * 7);
      }

      // 4. OPFOR BM-21 (20.4 km) & 2S19M1 (24.7 km) Indirect-Fire Range Check
      const paaList = [];
      if (frameData && frameData.paaBoxes) {
        Object.values(frameData.paaBoxes).forEach((pb) => {
          if (pb && Number.isFinite(pb.cx) && Number.isFinite(pb.cy)) paaList.push({ x: pb.cx, y: pb.cy, name: pb.name || pb.id });
        });
      }
      if (!paaList.length) {
        RED_PAAS.forEach((rp) => {
          if (rp && Array.isArray(rp.xy)) paaList.push({ x: Number(rp.xy[0]), y: Number(rp.xy[1]), name: rp.name || rp.id });
        });
      }
      let minPaaKm = 99.0;
      let nearestPaaName = "None";
      for (let i = 0; i < paaList.length; i++) {
        const dk = Math.hypot(paaList[i].x - ux, paaList[i].y - uy) / 1000.0;
        if (dk < minPaaKm) { minPaaKm = dk; nearestPaaName = paaList[i].name; }
      }
      const inBm21Range = minPaaKm <= 20.4;
      const in2s19Range = minPaaKm <= 24.7;
      let artyPenalty = 0;
      if (inBm21Range) {
        artyPenalty = 16;
        fixes.push(`Within BM-21 Grad 20.4 km range of ${nearestPaaName} (${minPaaKm.toFixed(1)} km) — jump CP every 4–6 hrs or displace south >21 km.`);
      } else if (in2s19Range) {
        artyPenalty = 8;
        fixes.push(`Inside 2S19M1 24.7 km max range of ${nearestPaaName} (${minPaaKm.toFixed(1)} km) — verify overhead berm & split Main/TAC CPs.`);
      }

      // 5. Local Terrain Slope & Northern Ridge Masking Check
      let slopePenalty = 0;
      if (tSite.slopeDeg > 12.0) {
        slopePenalty = 15;
        fixes.push(`Terrain slope ${tSite.slopeDeg}° too steep for TOC tents/generators — shift to ≤6° flat wash floor with 4×4 cribbing.`);
      } else if (tSite.slopeDeg > 6.5) {
        slopePenalty = 6;
        fixes.push(`Slope ${tSite.slopeDeg}° requires extra generator/shelter leveling cribbing.`);
      }

      // Check northern ridge shielding (2.5 km toward enemy approach)
      const eaXy = getBreachOrEaXY(resolveScKey());
      const losToEnemy = checkDemLos(ux, uy, eaXy[0], eaXy[1], 5.0, 3.0, 200);
      const terrainMasked = !losToEnemy.clear;
      const maskBonus = terrainMasked ? 6 : 0;
      if (!terrainMasked) {
        fixes.push("Direct optical/VHF line-of-sight open toward enemy corridor — tuck CP behind reverse-slope ridge.");
      }

      const rawScore = 100 - dfPenalty - fiberPenalty - orlanPenalty - leer3Penalty - artyPenalty - slopePenalty + fiberBonus + maskBonus;
      const survivabilityScore = Math.round(clamp(rawScore, 0, 100));
      const rating = survivabilityScore >= 75 ? "SURVIVABLE" : (survivabilityScore >= 50 ? "DEGRADED" : "HIGH_RISK");
      if (!fixes.length) {
        fixes.push("Doctrinal TOC siting verified: <15s burst EMCON, 300–1,000m SM fiber standoff, and masked terrain.");
      }

      const audit = {
        x: round1(ux),
        y: round1(uy),
        mgrs: utmToMgrs8(ux, uy),
        elevM: round1(tSite.elevM),
        slopeDeg: round1(tSite.slopeDeg),
        surfLabel: tSite.surfLabel,
        burstSec: round1(burstSec),
        fiberStandoffM: Math.round(fiberStandoffM),
        mastX,
        mastY,
        mastMgrs: utmToMgrs8(mastX, mastY),
        rfDfRisk,
        dfFixProbPct,
        counterfireStrikeMin,
        fiberStatus,
        orlanSpotted,
        minOrlanKm: round1(minOrlanKm),
        leer3LobCount,
        inBm21Range,
        in2s19Range,
        minPaaKm: round1(minPaaKm),
        nearestPaaName,
        terrainMasked,
        survivabilityScore,
        rating,
        threatLobs,
        fixes
      };
      rs.lastCpAudit = audit;
      return audit;
    }

    function drawBlueCpAudit(c) {
      if (!c || !rs.lastCpAudit) return;
      const a = rs.lastCpAudit;
      const pCp = worldToScreen(a.x, a.y);
      const pMast = worldToScreen(a.mastX, a.mastY);
      const ppm = pxPerM();

      c.save();
      // Threat LOB dashed lines from Orlan / Leer-3
      for (let i = 0; i < a.threatLobs.length; i++) {
        const lob = a.threatLobs[i];
        const pFrom = worldToScreen(lob.fromX, lob.fromY);
        c.beginPath();
        c.setLineDash([6, 4]);
        c.moveTo(pFrom[0], pFrom[1]);
        c.lineTo(pMast[0], pMast[1]);
        c.strokeStyle = lob.kind === "ORLAN_EO" ? "rgba(239, 68, 68, 0.55)" : "rgba(192, 132, 252, 0.58)";
        c.lineWidth = 1.3;
        c.stroke();
      }
      c.setLineDash([]);

      // BM-21 250m lethal dispersion ring around radiating mast
      if (a.burstSec > 20 || a.fiberStandoffM < 300) {
        c.beginPath();
        c.arc(pMast[0], pMast[1], Math.max(12, 250 * ppm), 0, Math.PI * 2);
        c.fillStyle = "rgba(239, 68, 68, 0.14)";
        c.fill();
        c.strokeStyle = "rgba(248, 113, 113, 0.7)";
        c.lineWidth = 1.1;
        c.setLineDash([3, 3]);
        c.stroke();
        c.setLineDash([]);
      }

      // Single-Mode Fiber Cable connecting Blue TOC compound -> Remoted RF Mast
      if (a.fiberStandoffM >= 20) {
        c.beginPath();
        c.setLineDash([4, 2]);
        c.moveTo(pCp[0], pCp[1]);
        c.lineTo(pMast[0], pMast[1]);
        c.strokeStyle = a.fiberStatus === "DOCTRINAL_SAFE" ? "#22d3ee" : "#f59e0b";
        c.lineWidth = 2.0;
        c.stroke();
        c.setLineDash([]);

        // Remoted RF Mast triangle
        c.beginPath();
        c.moveTo(pMast[0], pMast[1] - 6);
        c.lineTo(pMast[0] + 5, pMast[1] + 4);
        c.lineTo(pMast[0] - 5, pMast[1] + 4);
        c.closePath();
        c.fillStyle = "#22d3ee";
        c.fill();
        c.strokeStyle = "#0b1220";
        c.lineWidth = 1.0;
        c.stroke();
      }

      // Blue TOC / MCP NATO Rectangle Icon
      const col = a.rating === "SURVIVABLE" ? "#22c55e" : (a.rating === "DEGRADED" ? "#f59e0b" : "#ef4444");
      c.fillStyle = "#0369a1";
      c.strokeStyle = col;
      c.lineWidth = 2.0;
      c.fillRect(pCp[0] - 9, pCp[1] - 6, 18, 12);
      c.strokeRect(pCp[0] - 9, pCp[1] - 6, 18, 12);
      // Command flag staff
      c.beginPath();
      c.moveTo(pCp[0] - 9, pCp[1] + 6);
      c.lineTo(pCp[0] - 9, pCp[1] + 15);
      c.stroke();

      // Zoom-adaptive deconflicted Survivability Score Pill
      const compact = (cam.zoom || 1.0) < 3.5;
      const pill = compact
        ? `CP ${a.survivabilityScore}/100`
        : `BLUE CP ${a.survivabilityScore}/100 (${a.rating}) · ${a.burstSec}s RF · ${a.fiberStandoffM}m Fiber`;
      if (!_inBatchOverlayDraw) _placedStep4Rects = [];
      placeAndDrawStep4Pill(c, pCp[0], pCp[1], pill, {
        compact,
        kind: "cp_audit",
        bg: "rgba(8, 18, 34, 0.92)",
        stroke: col,
        fg: "#f8fafc",
        lineWidth: 1.2
      });
      c.restore();
    }

    /* ==================== 7. #084 DP-TO-TAI FIRES TRIGGER CLOCK & #095 DSM EXPORT ==================== */
    function computeDpTaiTriggers(tQuery, scKey, frameData) {
      const sk = resolveScKey(scKey);
      const t = Number.isFinite(Number(tQuery)) ? Number(tQuery) : Number(state.currentT || 0);
      const sc = getScenarioObj(sk);
      const ewOff = Boolean(state.killEw21) || String(state.btgVariant || "").toUpperCase() === "MTZD_12";
      const dps = Array.isArray(INTEL.decision_points) ? INTEL.decision_points : [];
      const tais = (INTEL.s3_handoff_overlay && Array.isArray(INTEL.s3_handoff_overlay.tais)) ? INTEL.s3_handoff_overlay.tais : [];
      const tContact = getScenarioContactMin(sk);
      const tFork = Number(sc.barasu_fork_min ?? (tContact * 0.48));
      const mto = evaluateMtoLogisticsTail(t, sk);
      const faLull = evaluateFaAmmoLull(t, frameData, sk);

      // Lead times = digital CFF processing + Time-of-Flight (degraded by Tier-2 EW unless suppressed)
      const lead155Min = ewOff ? 3.4 : 5.6;   // 51s TOF + 2.5m CFF (+2.2m Tier-2 EW CFF lag)
      const leadHimarsMin = ewOff ? 4.4 : 5.9; // 85s TOF + 3.0m CFF (+1.5m EW lag)

      const gateById = {};
      GATES.forEach((g) => { if (g && g.id) gateById[g.id] = g; });

      const rows = [];
      const makeRow = (dpId, dpLabel, naiCodes, indicator, taiId, taiName, taiMgrs, xy, weapon, tofSec, leadMin, estArrMin, action) => {
        const trigMin = round1(estArrMin - leadMin);
        const delta = round1(trigMin - t);
        const status = Math.abs(delta) <= 8.0
          ? "IMMINENT_FIRE"
          : (delta > 8.0 ? "ARMED_UPCOMING" : "PASSED");
        return {
          dpId,
          dpLabel: cleanDisplay(dpLabel),
          naiCodes,
          indicator: cleanDisplay(indicator),
          taiId,
          taiName: cleanDisplay(taiName),
          taiMgrs,
          xy,
          weaponSystem: weapon,
          tofSec,
          leadMin: round1(leadMin),
          estimatedArrivalMin: round1(estArrMin),
          fireTriggerMin: trigMin,
          arrivalClock: fmtClock(estArrMin),
          triggerClock: fmtClock(trigMin),
          deltaToNowMin: delta,
          status,
          bctAction: cleanDisplay(action)
        };
      };

      // Map Intel DPs -> TAIs with live scenario gate head_t timings across LiDAR-snapped defile gates
      const dpTaiPairs = [
        { dpId: "DP-1", taiId: "TAI-1", gateIds: ["GATE_BARIUM", "GATE_BRAVO", "GATE_ALPHA"], fallbackArr: tFork - 16, weapon: "155mm DPICM / FASCAM", tofSec: 51, lead: lead155Min },
        { dpId: "DP-2", taiId: "TAI-2", gateIds: ["GATE_KBAR", "GATE_GRANITE", "GATE_SIBERIA"], fallbackArr: tFork + 28, weapon: "155mm FASCAM + Excalibur", tofSec: 54, lead: lead155Min },
        { dpId: "DP-3", taiId: "TAI-3", gateIds: ["GATE_BARASU", "GATE_GRANITE_GAP"], fallbackArr: tFork + 42, weapon: "HIMARS GMLRS (M30A1)", tofSec: 85, lead: leadHimarsMin },
        { dpId: "DP-4", taiId: "TAI-4", gateIds: ["GATE_WHALE", "GATE_RAZISH", "GATE_DEBNAM"], fallbackArr: tContact - 14, weapon: "155mm FASCAM + Javelin Team", tofSec: 52, lead: lead155Min }
      ];

      for (let i = 0; i < dpTaiPairs.length; i++) {
        const pair = dpTaiPairs[i];
        const dp = dps.find((d) => d.id === pair.dpId) || {};
        const tai = tais.find((x) => x.id === pair.taiId) || {};
        let gt = null;
        let estArr = NaN;
        for (let gi = 0; gi < pair.gateIds.length; gi++) {
          const cand = gateById[pair.gateIds[gi]];
          if (!cand) continue;
          if (!gt) gt = cand;
          const st = cand.scenario_timings && cand.scenario_timings[sk];
          if (st && st.head_t !== null && st.head_t !== undefined && Number.isFinite(Number(st.head_t)) && Number(st.head_t) > 0) {
            gt = cand;
            estArr = Number(st.head_t);
            break;
          }
        }
        gt = gt || {};
        if (!Number.isFinite(estArr) || estArr <= 0) estArr = pair.fallbackArr;

        const xy = Array.isArray(gt.xy) ? gt.xy : (Array.isArray(tai.center_xy) ? tai.center_xy : (Array.isArray(dp.xy) ? dp.xy : [548000, 3915000]));
        const naiList = Array.isArray(dp.linked_nais) && dp.linked_nais.length ? dp.linked_nais.join(", ") : `NAI ${201 + i * 2}`;
        const activeTaiName = gt.short && pair.taiId === "TAI-1"
          ? `TAI-1 ${gt.short} Saddle`
          : (tai.name || `${pair.taiId} Interdiction Box`);
        rows.push(makeRow(
          pair.dpId,
          dp.label || `${pair.dpId} Corridor Gate`,
          naiList,
          dp.trigger_rule || tai.trigger_cue || "Lead OPFOR mechanized column enters pass throat.",
          pair.taiId,
          activeTaiName,
          gt.mgrs || tai.mgrs || utmToMgrs8(xy[0], xy[1]),
          [round1(xy[0]), round1(xy[1])],
          pair.weapon,
          pair.tofSec,
          pair.lead,
          estArr,
          tai.role_generic_effect || dp.s2_action || "Execute pre-planned interdiction fires & shift maneuver reserve."
        ));
      }

      // Add Step-4 Deep-Strike ROM TAI (#072) & FA TZM Lull Breach DP (#034)
      rows.push(makeRow(
        "DP-5",
        "DP-5 MTO ROM Deep Strike",
        "NAI 208, MSR Rear",
        `24 ATZM fuelers + 18 TZM ammo trucks halt for 25m ROM coil (${mto.romWindowClock}).`,
        "TAI-ROM",
        "TAI-ROM MTO Refuel Coil",
        mto.romCoil.mgrs,
        [mto.romCoil.x, mto.romCoil.y],
        "HIMARS GMLRS (M30A1)",
        85,
        leadHimarsMin,
        mto.romStartMin + 4,
        "Engage stationary soft-skinned MTO ROM coil; starves 24th Tank 2E fuel & 2S19 resupply."
      ));

      const breachXy = getBreachOrEaXY(sk);
      rows.push(makeRow(
        "DP-6",
        "DP-6 FA TZM Lull / SOSRA Go",
        "Echo / Barasu PAAs",
        `OPFOR FA finishes 32m surge burn; 20m TZM transload drops Red fires -70% (${faLull.lullWindowClock}).`,
        "TAI-BREACH",
        "TAI-BREACH Counterfire & Obscure",
        utmToMgrs8(breachXy[0], breachXy[1]),
        [round1(breachXy[0]), round1(breachXy[1])],
        "155mm Smoke + Counter-Battery",
        48,
        lead155Min,
        faLull.lullStartMin,
        "Commit Blue SOSRA breach team under smoke while OPFOR FA transloads; isolate 214th CAR axis."
      ));

      rows.sort((a, b) => a.fireTriggerMin - b.fireTriggerMin);
      rs.lastDpTriggers = rows;
      return rows;
    }

    function drawDpTaiTriggers(c, frameData) {
      if (!c || !rs.showDpTaiOverlay) return;
      const rows = computeDpTaiTriggers(state.currentT, resolveScKey(), frameData);
      if (!rows.length) return;
      const compact = (cam.zoom || 1.0) < 3.5;
      if (!_inBatchOverlayDraw) _placedStep4Rects = [];

      c.save();
      for (let i = 0; i < rows.length; i++) {
        const r = rows[i];
        const pt = worldToScreen(r.xy[0], r.xy[1]);
        const isHot = r.status === "IMMINENT_FIRE";
        const col = isHot ? "#ef4444" : (r.status === "ARMED_UPCOMING" ? "#f59e0b" : "#64748b");

        c.beginPath();
        c.arc(pt[0], pt[1], isHot ? 10 : 6, 0, Math.PI * 2);
        c.strokeStyle = col;
        c.lineWidth = isHot ? 2.0 : 1.3;
        c.setLineDash([4, 3]);
        c.stroke();
        c.setLineDash([]);

        const shortTai = String(r.taiId || "").replace("TAI-BREACH", "BRCH").replace("TAI-ROM", "ROM");
        const tag = compact
          ? `${r.dpId}→${shortTai} ${r.triggerClock}`
          : `${r.dpId}→${r.taiId} · FIRE ${r.triggerClock} (Lead ${r.leadMin}m)`;
        placeAndDrawStep4Pill(c, pt[0], pt[1], tag, {
          compact,
          kind: "dp_tai",
          font: compact ? "700 9px ui-monospace, Menlo, monospace" : "700 9.5px ui-monospace, Menlo, monospace",
          bg: isHot ? "rgba(127, 29, 29, 0.92)" : "rgba(15, 23, 42, 0.88)",
          stroke: col,
          fg: isHot ? "#fef08a" : "#e2e8f0",
          lineWidth: 1.1
        });
      }
      c.restore();
    }

    function exportDsmMarkdown(scKey, frameData) {
      const sk = resolveScKey(scKey);
      const t = Number(state.currentT || 0);
      const sc = getScenarioObj(sk);
      const triggers = computeDpTaiTriggers(t, sk, frameData);
      const sosra = evaluateSosraBreachVsCar(t, sk, frameData);
      const faLull = evaluateFaAmmoLull(t, frameData, sk);
      const mto = evaluateMtoLogisticsTail(t, sk);
      const javEval = evaluateJavelinPins(t, frameData);

      const lines = [
        `# 81st MBCT (ISV) Decision Support Matrix (DSM) — ${cleanDisplay(sc.label || sk)}`,
        "",
        `- **Scenario:** \`${sk}\` (${ecoaCorridorBase(sk)} · ${ecoaPosture(sk)})`,
        `- **OPFOR Variant:** \`${state.btgVariant || "MECH_APC_21"}\` · **H-Clock Snapshot:** \`${fmtClock(t)}\``,
        `- **Sandbox Conditions:** 1E BDA \`${state.bdaEch1 ?? 100}%\` · 2E BDA \`${state.bdaEch2 ?? 100}%\` · 21st EW Suppressed: \`${state.killEw21 ? "YES" : "NO"}\` · Active FASCAMs: \`${(state.fascamDrops || []).length}\``,
        `- **SOSRA Breach vs 214th CAR:** **${sosra.status}** (Breach \`${sosra.totalBreachMin}m\` vs CAR \`${sosra.carArrivalMin}m\`, Margin \`${sosra.marginMin >= 0 ? "+" : ""}${sosra.marginMin}m\`)`,
        `- **OPFOR FA Reload Lull:** ${faLull.phase} · Window \`${faLull.lullWindowClock}\` (\`${faLull.blueBreachCue}\`)`,
        `- **MTO ROM Deep-Strike Window:** \`${mto.romWindowClock}\` @ \`${mto.romCoil.mgrs}\` (${mto.atzm.count} ATZM fuelers + ${mto.tzm.count} TZM ammo trucks)`,
        "",
        "## Execution & Fires Trigger Matrix",
        "",
        "| NAI | Indicator | DP | H-Clock Fire Trigger (TOF / Lead) | TAI & MGRS | Fires Asset | 81st MBCT Action |",
        "| :--- | :--- | :---: | :--- | :--- | :--- | :--- |"
      ];

      triggers.forEach((r) => {
        const trigStr = `**${r.triggerClock}** (Arr ${r.arrivalClock}, Lead ${r.leadMin}m / ${r.tofSec}s TOF) [${r.status}]`;
        lines.push(`| ${r.naiCodes} | ${r.indicator} | ${r.dpId} | ${trigStr} | ${r.taiId} (${r.taiMgrs}) | ${r.weaponSystem} | ${r.bctAction} |`);
      });

      if (javEval.pinCount > 0) {
        lines.push("", "## Active 81st ISV Javelin Ambush Teams", "");
        lines.push("| Pin | Grid & Slope | Range | Exposed Red Armor | Exfil vs Counterfire |");
        lines.push("| :--- | :--- | :---: | :---: | :--- |");
        javEval.pins.forEach((p) => {
          lines.push(`| ${p.label} | ${p.mgrs} (${p.slopeDeg}°) | ${p.minRangeM}–${p.maxRangeM}m | ${p.exposedArmorCount} AFV | ${p.displacementMin}m hike/mount vs ${p.counterfireArrivalMin}m CF (${p.exfilStatus}) |`);
        });
      }

      if (rs.lastCpAudit) {
        const a = rs.lastCpAudit;
        lines.push("", "## Blue TOC / MCP Siting Audit", "");
        lines.push(`- **Grid:** \`${a.mgrs}\` (${a.elevM}m, ${a.slopeDeg}°) · **Score:** **${a.survivabilityScore} of 100 (${a.rating})**`);
        lines.push(`- **EMCON & Fiber:** RF Burst \`${a.burstSec}s\` (${a.rfDfRisk}) · SM Fiber Standoff \`${a.fiberStandoffM}m\` (${a.fiberStatus})`);
        lines.push(`- **Mitigations:** ${a.fixes.join(" | ")}`);
      }

      return lines.join("\n") + "\n";
    }

    function exportDsmCsv(scKey, frameData) {
      const sk = resolveScKey(scKey);
      const triggers = computeDpTaiTriggers(Number(state.currentT || 0), sk, frameData);
      const hdr = ["NAI", "Indicator", "DP", "Fire_Trigger_HClock", "Arrival_HClock", "Lead_Min", "TOF_Sec", "Status", "TAI", "MGRS", "Fires_Asset", "BCT_Action"];
      const out = [hdr.map(escCsv).join(",")];
      triggers.forEach((r) => {
        out.push([
          r.naiCodes, r.indicator, r.dpId, r.triggerClock, r.arrivalClock,
          r.leadMin, r.tofSec, r.status, r.taiId, r.taiMgrs, r.weaponSystem, r.bctAction
        ].map(escCsv).join(","));
      });
      return out.join("\n") + "\n";
    }

    function downloadTextFile(filename, content, mime) {
      try {
        if (typeof Blob === "undefined" || typeof URL === "undefined" || typeof document === "undefined") return false;
        const blob = new Blob([content], { type: mime || "text/plain;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        if (document.body && typeof document.body.appendChild === "function") {
          document.body.appendChild(a);
          if (typeof a.click === "function") a.click();
          if (typeof document.body.removeChild === "function") document.body.removeChild(a);
        }
        setTimeout(() => { try { URL.revokeObjectURL(url); } catch (_) {} }, 1000);
        return true;
      } catch (_) {
        return false;
      }
    }

    /* ==================== 8. #097 ZERO-SERVER BROADCASTCHANNEL DUAL-SCREEN SYNC ==================== */
    function broadcastSyncState() {
      if (!rs.dualScreenEnabled || !_bc || _applyingRemoteSync) return false;
      try {
        _bc.postMessage({
          type: "TOC_WALL_SYNC",
          senderId: _tabId,
          ts: Date.now(),
          payload: {
            currentT: Number(state.currentT || 0),
            originMode: state.originMode,
            ecoa: state.ecoa,
            btgVariant: state.btgVariant,
            playing: Boolean(state.playing),
            speed: Number(state.speed || 300)
          }
        });
        return true;
      } catch (_) {
        return false;
      }
    }

    function applyRemoteSyncPayload(p) {
      if (!p || typeof p !== "object") return;
      _applyingRemoteSync = true;
      try {
        let changed = false;
        if (p.originMode && p.originMode !== state.originMode) {
          state.originMode = p.originMode;
          changed = true;
        }
        if (p.ecoa && p.ecoa !== state.ecoa) {
          state.ecoa = p.ecoa;
          changed = true;
        }
        if (p.btgVariant && p.btgVariant !== state.btgVariant) {
          state.btgVariant = p.btgVariant;
          changed = true;
        }
        if (Number.isFinite(Number(p.speed)) && Number(p.speed) !== Number(state.speed)) {
          state.speed = Number(p.speed);
          changed = true;
        }
        if (typeof p.playing === "boolean" && p.playing !== Boolean(state.playing)) {
          state.playing = p.playing;
          changed = true;
        }
        if (Number.isFinite(Number(p.currentT)) && Math.abs(Number(p.currentT) - Number(state.currentT)) > 0.02) {
          state.currentT = clamp(Number(p.currentT), MIN_T, MAX_T);
          changed = true;
        }
        if (changed) {
          if (typeof ctx.onRemoteSyncApplied === "function") ctx.onRemoteSyncApplied(p);
          else renderAll();
        }
      } finally {
        _applyingRemoteSync = false;
      }
    }

    function setDualScreenSync(enabled) {
      const want = Boolean(enabled);
      rs.dualScreenEnabled = want;
      const supported = typeof BroadcastChannel !== "undefined";

      if (!want) {
        if (_bc) {
          try { _bc.close(); } catch (_) {}
          _bc = null;
        }
        return { enabled: false, supported, channelName: CHANNEL_NAME };
      }

      if (supported && !_bc) {
        try {
          _bc = new BroadcastChannel(CHANNEL_NAME);
          _bc.onmessage = (ev) => {
            const msg = ev && ev.data;
            if (!msg || msg.type !== "TOC_WALL_SYNC" || msg.senderId === _tabId) return;
            applyRemoteSyncPayload(msg.payload);
          };
          broadcastSyncState();
        } catch (_) {
          _bc = null;
        }
      }
      return { enabled: Boolean(_bc || (want && !supported)), supported, activeChannel: Boolean(_bc), channelName: CHANNEL_NAME };
    }

    /* ==================== 9. CANVAS CLICK HANDLER & COMPACT SANDBOX UI MOUNT ==================== */
    function handleCanvasClick(wx, wy, frameData) {
      if (state.activeTool === "javelin") {
        const pin = addJavelinAmbushPin(wx, wy, null, { variant: rs.javVariant });
        evaluateJavelinPins(state.currentT, frameData);
        state.activeTool = "pan";
        if (typeof ctx.updateToolUI === "function") ctx.updateToolUI();
        renderAll();
        if (pin) {
          showToast(`${pin.label} (${pin.slopeDeg}°) @ ${pin.mgrs} — ${pin.exposedArmorCount} Red armor in LOS, ${pin.exfilStatus}`);
        }
        return true;
      }
      if (state.activeTool === "cp_audit") {
        const audit = auditBlueCpSite(wx, wy, rs.cpBurstSec, rs.cpFiberStandoffM, frameData);
        state.activeTool = "pan";
        if (typeof ctx.updateToolUI === "function") ctx.updateToolUI();
        renderAll();
        showToast(`Blue CP Audit @ ${audit.mgrs}: ${audit.survivabilityScore}/100 (${audit.rating})`);
        return true;
      }
      return false;
    }

    function resetRehearsalSandbox() {
      rs.javelinPins = [];
      rs.lastCpAudit = null;
      rs.showMtoTail = false;
      rs.showDpTaiOverlay = false;
      rs.lastWreckResult = { wrecks: [], bypassedCount: 0, maxBypassOffsetM: 0, scKey: "", tQuery: 0 };
      if (rs.uiRefs.chkMto) rs.uiRefs.chkMto.checked = false;
      if (rs.uiRefs.chkDpTai) rs.uiRefs.chkDpTai.checked = false;
      updateSandboxRehearsalUI();
    }

    function drawAllRehearsalOverlays(c, frameData) {
      if (!c) return;
      _placedStep4Rects = [];
      _inBatchOverlayDraw = true;
      try {
        drawWreckMarkers(c);
        drawBlueCpAudit(c);
        drawJavelinAmbushPins(c, frameData);
        drawMtoLogisticsTail(c, frameData);
        drawDpTaiTriggers(c, frameData);
      } finally {
        _inBatchOverlayDraw = false;
      }
    }

    function updateSandboxRehearsalUI(frameData) {
      if (!rs.uiMounted) return;
      const sk = resolveScKey();
      const t = Number(state.currentT || 0);
      const sosra = evaluateSosraBreachVsCar(t, sk, frameData);
      const faLull = evaluateFaAmmoLull(t, frameData, sk);
      const mto = evaluateMtoLogisticsTail(t, sk);
      const triggers = computeDpTaiTriggers(t, sk, frameData);
      const javEval = evaluateJavelinPins(t, frameData);

      if (rs.uiRefs.sosraBadge) {
        const col = sosra.status === "GO" ? "#4ade80" : (sosra.status === "AT_RISK" ? "#fbbf24" : "#f87171");
        const sign = sosra.marginMin >= 0 ? "+" : "";
        const bd = sosra.breakdown;
        rs.uiRefs.sosraBadge.innerHTML =
          `<span style="color:${col};font-weight:800;">${sosra.status} (${sign}${sosra.marginMin}m)</span> ` +
          `· Breach <strong>${sosra.totalBreachMin}m</strong> vs CAR <strong>${sosra.carArrivalMin}m</strong><br/>` +
          `<span style="opacity:0.86;">S ${bd.suppressMin} + O ${bd.obscureMin} + S ${bd.secureMin} + R ${bd.reduceMin} + A ${bd.assaultMin} min</span>`;
      }
      if (rs.uiRefs.faLullNote) {
        const lCol = faLull.inLull ? "#4ade80" : "#fde68a";
        rs.uiRefs.faLullNote.innerHTML =
          `<span style="color:${lCol};font-weight:700;">${faLull.inLull ? "FA LULL OPEN (-70%)" : faLull.phase.replace(/_/g, " ")}</span> · ` +
          `Ammo <strong>${faLull.basicLoadPct}%</strong> · Next Lull <strong>${faLull.lullWindowClock}</strong>`;
      }
      if (rs.uiRefs.mtoNote) {
        const mCol = mto.romActive ? "#fb923c" : "#cbd5e1";
        rs.uiRefs.mtoNote.innerHTML =
          `<span style="color:${mCol};font-weight:700;">${mto.romActive ? "ROM HALT ACTIVE (HPT!)" : mto.status.replace(/_/g, " ")}</span> · ` +
          `${mto.atzm.count} ATZM + ${mto.tzm.count} TZM · ROM <strong>${mto.romWindowClock}</strong>`;
      }
      if (rs.uiRefs.dpTaiNote) {
        const nextTrig = triggers.find((r) => r.status !== "PASSED") || triggers[triggers.length - 1];
        rs.uiRefs.dpTaiNote.textContent = nextTrig
          ? `Next: ${nextTrig.dpId}→${nextTrig.taiId} @ ${nextTrig.triggerClock} (${nextTrig.weaponSystem})`
          : "All DP→TAI triggers evaluated.";
      }
      if (rs.uiRefs.javNote) {
        rs.uiRefs.javNote.textContent = javEval.pinCount > 0
          ? `${javEval.pinCount} Javelin team(s) · ${javEval.totalExposedArmor} Red armor in LOS · CF ${javEval.counterfireArrivalMin}m`
          : "Click Drop Javelin then map (or Quick Crag) for >18° DEM-LOS & 350m ISV exfil.";
      }
      if (rs.uiRefs.cpNote) {
        if (rs.lastCpAudit) {
          const a = rs.lastCpAudit;
          const cCol = a.rating === "SURVIVABLE" ? "#4ade80" : (a.rating === "DEGRADED" ? "#fbbf24" : "#f87171");
          rs.uiRefs.cpNote.innerHTML =
            `<span style="color:${cCol};font-weight:800;">CP ${a.survivabilityScore}/100 (${a.rating})</span> @ ${a.mgrs} · ` +
            `${a.burstSec}s RF · ${a.fiberStandoffM}m Fiber<br/><span style="opacity:0.86;">${escHtml(a.fixes[0] || "")}</span>`;
        } else {
          rs.uiRefs.cpNote.textContent = `Set burst (${rs.cpBurstSec}s) & SM fiber (${rs.cpFiberStandoffM}m), then click Audit Blue CP.`;
        }
      }
    }

    function mountSandboxRehearsalUI(containerEl) {
      if (!containerEl || typeof document === "undefined") return null;

      // Avoid double mounting into same container
      if (rs.uiRefs.root && rs.uiRefs.root.parentElement === containerEl) {
        updateSandboxRehearsalUI();
        return rs.uiRefs.root;
      }

      const root = document.createElement("div");
      root.className = "step4-rehearsal-wrap";
      root.id = "step4RehearsalWrap";
      root.innerHTML = `
        <div class="sec-card">
          <div class="sec-hdr"><span>81st MBCT Rehearsal &amp; Siting</span><span class="hint">Step 4</span></div>
          <div class="btn-grid-2" style="margin-bottom:4px;">
            <button class="ctl-btn violet" id="s4BtnMfrcTls" title="Deploy 3-team dismounted MFRC + TLS-BCT DF screen">MFRC + TLS-BCT</button>
            <button class="ctl-btn emerald" id="s4BtnJavDrop" title="Click map to emplace ISV High-Angle Javelin ambush (or drop on corridor crag)">Drop ISV Javelin</button>
            <button class="ctl-btn amber" id="s4BtnCpAudit" title="Click map to audit candidate Blue TOC / MCP site">Audit Blue CP Site</button>
            <button class="ctl-btn" id="s4BtnJavQuick" title="Instant Javelin crag ambush + Blue CP audit on active corridor">Quick Crag + CP</button>
          </div>
          <div class="range-row">
            <div class="range-row-hdr"><span>Blue TOC RF Burst (EMCON ≤15s)</span><strong id="s4LblBurst">${rs.cpBurstSec}s</strong></div>
            <input type="range" id="s4RngBurst" min="5" max="45" value="${rs.cpBurstSec}" step="1" />
          </div>
          <div class="range-row">
            <div class="range-row-hdr"><span>SM Fiber Antenna Standoff</span><strong id="s4LblFiber">${rs.cpFiberStandoffM}m</strong></div>
            <input type="range" id="s4RngFiber" min="0" max="1000" value="${rs.cpFiberStandoffM}" step="50" />
          </div>
          <div class="insp-note" id="s4JavNote" style="margin-top:3px;"></div>
          <div class="insp-note" id="s4CpNote" style="margin-top:3px;"></div>
        </div>

        <div class="sec-card">
          <div class="sec-hdr"><span>SOSRA Breach vs 214th CAR &amp; FA Lull</span><span class="hint">ATP 3-90.4</span></div>
          <div class="btn-grid-3" style="margin-bottom:4px;">
            <button class="ctl-btn active" data-s4-obs="auto">Auto Obs</button>
            <button class="ctl-btn" data-s4-obs="complex">Complex</button>
            <button class="ctl-btn" data-s4-obs="scatterable">UMZ Fast</button>
          </div>
          <div class="insp-note" id="s4SosraBadge"></div>
          <div class="insp-note" id="s4FaLullNote" style="margin-top:3px;"></div>
        </div>

        <div class="sec-card">
          <div class="sec-hdr"><span>MTO Tail, DP→TAI &amp; TOC Exports</span><span class="hint">Zero-CDN</span></div>
          <label class="layer-toggle span2" style="margin-bottom:3px;">
            <input type="checkbox" id="s4ChkMto" />Show MTO Fuel/Ammo &amp; ROM Tail (24 ATZM + 18 TZM)
          </label>
          <div class="insp-note" id="s4MtoNote" style="margin-bottom:4px;"></div>
          <label class="layer-toggle span2" style="margin-bottom:3px;">
            <input type="checkbox" id="s4ChkDpTai" />DP→TAI Fires Trigger Clocks (155mm / HIMARS)
          </label>
          <div class="insp-note" id="s4DpTaiNote" style="margin-bottom:5px;"></div>
          <div class="btn-grid-2" style="margin-bottom:4px;">
            <button class="ctl-btn emerald" id="s4BtnExportDsm">Export DSM (.md)</button>
            <button class="ctl-btn" id="s4BtnExportCsv">Export DSM (.csv)</button>
          </div>
          <label class="layer-toggle span2" style="margin-top:2px;color:#7dd3fc;">
            <input type="checkbox" id="s4ChkDualSync" />Dual-Screen TOC Wall Sync (BroadcastChannel)
          </label>
        </div>
      `;

      // Insert cleanly before the Reset button if present, otherwise append
      const resetBtn = typeof containerEl.querySelector === "function" ? containerEl.querySelector("#btnResetSandbox") : null;
      if (resetBtn && resetBtn.parentElement === containerEl && typeof containerEl.insertBefore === "function") {
        containerEl.insertBefore(root, resetBtn);
      } else if (typeof containerEl.appendChild === "function") {
        containerEl.appendChild(root);
      }

      const q = (sel) => (typeof root.querySelector === "function" ? root.querySelector(sel) : null);
      rs.uiRefs = {
        root,
        btnMfrcTls: q("#s4BtnMfrcTls"),
        btnJavDrop: q("#s4BtnJavDrop"),
        btnCpAudit: q("#s4BtnCpAudit"),
        btnJavQuick: q("#s4BtnJavQuick"),
        rngBurst: q("#s4RngBurst"),
        lblBurst: q("#s4LblBurst"),
        rngFiber: q("#s4RngFiber"),
        lblFiber: q("#s4LblFiber"),
        javNote: q("#s4JavNote"),
        cpNote: q("#s4CpNote"),
        sosraBadge: q("#s4SosraBadge"),
        faLullNote: q("#s4FaLullNote"),
        chkMto: q("#s4ChkMto"),
        mtoNote: q("#s4MtoNote"),
        chkDpTai: q("#s4ChkDpTai"),
        dpTaiNote: q("#s4DpTaiNote"),
        btnExportDsm: q("#s4BtnExportDsm"),
        btnExportCsv: q("#s4BtnExportCsv"),
        chkDualSync: q("#s4ChkDualSync")
      };

      const bind = (el, ev, fn) => { if (el && typeof el.addEventListener === "function") el.addEventListener(ev, fn); };

      bind(rs.uiRefs.btnMfrcTls, "click", () => {
        if (typeof ctx.deployMfrcTlsPreset === "function") {
          ctx.deployMfrcTlsPreset();
        } else if (typeof window !== "undefined" && window.extStep3 && typeof window.extStep3.deployMfrcTlsPreset === "function") {
          window.extStep3.deployMfrcTlsPreset();
        } else {
          showToast("MFRC + TLS-BCT 3-Team Screen requires Step 3 module hook.");
        }
      });

      bind(rs.uiRefs.btnJavDrop, "click", () => {
        state.activeTool = "javelin";
        if (typeof ctx.updateToolUI === "function") ctx.updateToolUI();
        showToast("Click any >=18° ridge on map to emplace ISV Javelin Ambush Pin");
      });

      bind(rs.uiRefs.btnCpAudit, "click", () => {
        state.activeTool = "cp_audit";
        if (typeof ctx.updateToolUI === "function") ctx.updateToolUI();
        showToast("Click candidate TOC / MCP site on map to audit survivability");
      });

      bind(rs.uiRefs.btnJavQuick, "click", () => {
        const dflt = CORRIDOR_DEFAULTS[ecoaCorridorBase(resolveScKey())] || CORRIDOR_DEFAULTS.ECOA1;
        const fd = typeof ctx.getLatestFrameData === "function" ? ctx.getLatestFrameData() : null;
        addJavelinAmbushPin(dflt.javX, dflt.javY, dflt.javLabel);
        evaluateJavelinPins(state.currentT, fd);
        const a = auditBlueCpSite(dflt.cpX, dflt.cpY, rs.cpBurstSec, rs.cpFiberStandoffM, fd);
        renderAll();
        updateSandboxRehearsalUI(fd);
        showToast(`Dropped ${dflt.javLabel} + Audited CP (${a.survivabilityScore}/100)`);
      });

      bind(rs.uiRefs.rngBurst, "input", () => {
        rs.cpBurstSec = Number(rs.uiRefs.rngBurst.value || 15);
        if (rs.uiRefs.lblBurst) rs.uiRefs.lblBurst.textContent = `${rs.cpBurstSec}s`;
        if (rs.lastCpAudit) {
          const fd = typeof ctx.getLatestFrameData === "function" ? ctx.getLatestFrameData() : null;
          auditBlueCpSite(rs.lastCpAudit.x, rs.lastCpAudit.y, rs.cpBurstSec, rs.cpFiberStandoffM, fd);
          renderFrame();
          updateSandboxRehearsalUI(fd);
        }
      });

      bind(rs.uiRefs.rngFiber, "input", () => {
        rs.cpFiberStandoffM = Number(rs.uiRefs.rngFiber.value || 600);
        if (rs.uiRefs.lblFiber) rs.uiRefs.lblFiber.textContent = `${rs.cpFiberStandoffM}m`;
        if (rs.lastCpAudit) {
          const fd = typeof ctx.getLatestFrameData === "function" ? ctx.getLatestFrameData() : null;
          auditBlueCpSite(rs.lastCpAudit.x, rs.lastCpAudit.y, rs.cpBurstSec, rs.cpFiberStandoffM, fd);
          renderFrame();
          updateSandboxRehearsalUI(fd);
        }
      });

      const obsBtns = typeof root.querySelectorAll === "function" ? root.querySelectorAll("[data-s4-obs]") : [];
      for (let i = 0; i < obsBtns.length; i++) {
        const b = obsBtns[i];
        bind(b, "click", () => {
          rs.sosraObstacleType = b.getAttribute("data-s4-obs") || "auto";
          for (let j = 0; j < obsBtns.length; j++) {
            if (obsBtns[j].classList) obsBtns[j].classList.toggle("active", obsBtns[j] === b);
          }
          const fd = typeof ctx.getLatestFrameData === "function" ? ctx.getLatestFrameData() : null;
          updateSandboxRehearsalUI(fd);
        });
      }

      bind(rs.uiRefs.chkMto, "change", () => {
        rs.showMtoTail = Boolean(rs.uiRefs.chkMto.checked);
        renderFrame();
        updateSandboxRehearsalUI();
      });

      bind(rs.uiRefs.chkDpTai, "change", () => {
        rs.showDpTaiOverlay = Boolean(rs.uiRefs.chkDpTai.checked);
        renderFrame();
        updateSandboxRehearsalUI();
      });

      bind(rs.uiRefs.btnExportDsm, "click", () => {
        const sk = resolveScKey();
        const fd = typeof ctx.getLatestFrameData === "function" ? ctx.getLatestFrameData() : null;
        const md = exportDsmMarkdown(sk, fd);
        const dlOk = downloadTextFile(`81st_MBCT_DSM_${sk}.md`, md, "text/markdown;charset=utf-8");
        if (!dlOk && typeof navigator !== "undefined" && navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(md).catch(() => {});
        }
        showToast(`Exported 81st MBCT DSM Markdown (${sk})`);
      });

      bind(rs.uiRefs.btnExportCsv, "click", () => {
        const sk = resolveScKey();
        const fd = typeof ctx.getLatestFrameData === "function" ? ctx.getLatestFrameData() : null;
        const csv = exportDsmCsv(sk, fd);
        downloadTextFile(`81st_MBCT_DSM_${sk}.csv`, csv, "text/csv;charset=utf-8");
        showToast(`Exported 81st MBCT DSM CSV (${sk})`);
      });

      bind(rs.uiRefs.chkDualSync, "change", () => {
        const res = setDualScreenSync(Boolean(rs.uiRefs.chkDualSync.checked));
        showToast(res.enabled
          ? `Dual-Screen TOC Sync ON (${CHANNEL_NAME})`
          : "Dual-Screen TOC Sync OFF");
      });

      rs.uiMounted = true;
      updateSandboxRehearsalUI();
      return root;
    }

    function getTelemetrySummary(tQuery, scKey, frameData) {
      const sk = resolveScKey(scKey);
      const t = Number.isFinite(Number(tQuery)) ? Number(tQuery) : Number(state.currentT || 0);
      const mto = evaluateMtoLogisticsTail(t, sk);
      const faLull = evaluateFaAmmoLull(t, frameData, sk);
      const sosra = evaluateSosraBreachVsCar(t, sk, frameData);
      const jav = evaluateJavelinPins(t, frameData);
      const triggers = computeDpTaiTriggers(t, sk, frameData);

      return {
        wreckCount: (rs.lastWreckResult && rs.lastWreckResult.wrecks.length) || 0,
        wreckBypassedCount: (rs.lastWreckResult && rs.lastWreckResult.bypassedCount) || 0,
        mtoStatus: mto.status,
        mtoRomActive: mto.romActive,
        mtoTrailGapKm: mto.trailGapKm,
        faLullActive: faLull.inLull,
        faFiresVolumePct: faLull.effectiveFiresVolumePct,
        faBasicLoadPct: faLull.basicLoadPct,
        sosraStatus: sosra.status,
        sosraMarginMin: sosra.marginMin,
        sosraTotalBreachMin: sosra.totalBreachMin,
        carArrivalMin: sosra.carArrivalMin,
        javelinPinCount: jav.pinCount,
        javelinExposedArmor: jav.totalExposedArmor,
        cpAuditScore: rs.lastCpAudit ? rs.lastCpAudit.survivabilityScore : null,
        cpAuditRating: rs.lastCpAudit ? rs.lastCpAudit.rating : null,
        dpTaiTriggerCount: triggers.length,
        dualScreenEnabled: rs.dualScreenEnabled,
        showMtoTail: rs.showMtoTail,
        showDpTaiOverlay: rs.showDpTaiOverlay,
        step4PillCount: _placedStep4Rects.length,
        step4PillOverlapCount: getStep4PillOverlapCount()
      };
    }

    function setRehearsalOption(key, val) {
      if (key in rs) {
        rs[key] = val;
        if (key === "showMtoTail" && rs.uiRefs.chkMto) rs.uiRefs.chkMto.checked = Boolean(val);
        if (key === "showDpTaiOverlay" && rs.uiRefs.chkDpTai) rs.uiRefs.chkDpTai.checked = Boolean(val);
      }
      return rs[key];
    }

    function getRehearsalState() {
      return {
        showMtoTail: rs.showMtoTail,
        showDpTaiOverlay: rs.showDpTaiOverlay,
        sosraObstacleType: rs.sosraObstacleType,
        sosraReductionAsset: rs.sosraReductionAsset,
        sosraSmokeOn: rs.sosraSmokeOn,
        javVariant: rs.javVariant,
        cpBurstSec: rs.cpBurstSec,
        cpFiberStandoffM: rs.cpFiberStandoffM,
        dualScreenEnabled: rs.dualScreenEnabled,
        javelinPinCount: rs.javelinPins.length,
        hasCpAudit: Boolean(rs.lastCpAudit)
      };
    }

    return {
      // Required Step 4 Contract Methods (#006, #034, #054, #064, #071, #072, #083, #084, #086, #095, #097)
      computeWreckMarkersAndBypass,
      drawWreckMarkers,
      evaluateMtoLogisticsTail,
      drawMtoLogisticsTail,
      evaluateFaAmmoLull,
      evaluateSosraBreachVsCar,
      addJavelinAmbushPin,
      clearJavelinPins,
      evaluateJavelinPins,
      drawJavelinAmbushPins,
      auditBlueCpSite,
      drawBlueCpAudit,
      computeDpTaiTriggers,
      exportDsmMarkdown,
      setDualScreenSync,
      mountSandboxRehearsalUI,
      // Integrator Convenience Hooks
      exportDsmCsv,
      drawDpTaiTriggers,
      drawAllRehearsalOverlays,
      updateSandboxRehearsalUI,
      handleCanvasClick,
      resetRehearsalSandbox,
      broadcastSyncState,
      getTelemetrySummary,
      getLastStep4PillRects,
      getStep4PillOverlapCount,
      setRehearsalOption,
      getRehearsalState,
      CHANNEL_NAME
    };
  };
})();
"""


def get_step4_rehearsal_sandbox_js() -> str:
    """Return the zero-CDN ES6 browser JS factory for Step 4 Rehearsal Sandbox & Logistics."""
    return _STEP4_REHEARSAL_SANDBOX_JS
