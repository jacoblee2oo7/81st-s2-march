"""Step 2 Workbench Extension — 3D DEM-Masked Envelopes, 5 Role Presets & 4-Tier Semantic Zoom.

Implements Sprint v24 Step 2 deliverables from the 100-Layer Logic-Frame Roadmap:
  - #091: 5 Role-Based 1-Click Layer Presets (Clean Brief, S2 ISR, S3 Maneuver, FSO Fires, EW/ADA)
  - #092: 4-Tier Semantic Zoom Decluttering (Theater <3x, Brigade 3-10x, Company 10-35x, Hardware >35x)
  - #041/#045/#052/#056: 3D DEM-Masked SHORAD (50m/500m AGL), SA-18/24 Crag Domes, Airborne Leer-3 vs
    Ground R-330Zh Jamming, and Zhitel 25km GNSS-Denial Hatched Cone
  - #042: Orlan-10 / ZALA EO/IR Slant-Range DEM Ground Footprints with Reverse-Slope Shadow Shading
  - #021/#022/#023: Hover/Selected Platoon LiDAR Direct-Fire Fans + EA Crossfire (>=3) & Dead-Space (0-LOS)
  - #031/#032/#035: Kill-Chain Latency (3.5m vs 11.5m), Orlan-30 Krasnopol Laser Cones & BM-21 600x600m Sheaves
  - #033/#057: Zoopark-1M Minimum-Quadrant DEM Horizon & C2 Failover Re-Routing (Fwd CP -> Main TOC)
  - #061/#065: Doctrinal Obstacle Intent Tags (DISRUPT/TURN/FIX/BLOCK + Overwatch Check) & UMZ Reseal Progress

Exposes `get_step2_dem_envelopes_js() -> str` defining `window.__createStep2DemEnvelopes(ctx)`.
All heavy DEM raycasts are Map-cached by quantized scenario/variant/emitter/BP keys (<1.5 ms/frame).
"""

from __future__ import annotations

_STEP2_DEM_ENVELOPES_JS = r"""
/* ==================== STEP 2: 3D DEM-MASKED ENVELOPES, ROLE PRESETS & SEMANTIC ZOOM ==================== */
window.__createStep2DemEnvelopes = function (ctx) {
  "use strict";
  const c0 = ctx || {};
  const DATA = c0.DATA || {};
  const INTEL = c0.INTEL || {};
  const TG = c0.TG || null;
  const UNITS = Array.isArray(c0.UNITS) ? c0.UNITS : [];
  const UNIT_BY_ID = c0.UNIT_BY_ID || {};
  const GATES = Array.isArray(c0.GATES) ? c0.GATES : [];
  const SCENARIOS = c0.SCENARIOS || {};
  const state = c0.state || { layers: {}, currentT: 60, killEw21: false, btgVariant: "MECH_APC_21", bdaEch1: 100 };
  const cam = c0.cam || { cx: 546000, cy: 3910000, zoom: 1.0 };

  const XMIN = Number(c0.XMIN ?? (TG ? TG.xmin : 526000));
  const XMAX = Number(c0.XMAX ?? (TG ? TG.xmax : 563000));
  const YMIN = Number(c0.YMIN ?? (TG ? TG.ymin : 3892000));
  const YMAX = Number(c0.YMAX ?? (TG ? TG.ymax : 3935000));

  const sampleTerrain = typeof c0.sampleTerrain === "function"
    ? c0.sampleTerrain
    : function () { return { elevM: 760, slopeDeg: 4, surfIdx: 1, distMsrM: 1200, valid: false }; };

  const checkDemLos = typeof c0.checkDemLos === "function"
    ? c0.checkDemLos
    : function (x0, y0, x1, y1, hObs = 4.0, hTgt = 2.5, stepM = 80) {
        const distM = Math.hypot(x1 - x0, y1 - y0);
        const t0 = sampleTerrain(x0, y0);
        const t1 = sampleTerrain(x1, y1);
        if (distM < 120) return { clear: true, blockDistKm: null, distKm: distM / 1000, elev0: t0.elevM, elev1: t1.elevM };
        const z0 = t0.elevM + hObs;
        const z1 = t1.elevM + hTgt;
        const steps = Math.max(4, Math.ceil(distM / stepM));
        for (let i = 1; i < steps; i++) {
          const f = i / steps;
          const dHere = distM * f;
          if (dHere < 120) continue;
          const sx = x0 + (x1 - x0) * f;
          const sy = y0 + (y1 - y0) * f;
          const rayZ = z0 + (z1 - z0) * f - 7.8e-8 * dHere * (distM - dHere);
          const terrZ = sampleTerrain(sx, sy).elevM;
          if (terrZ > rayZ + 0.6) {
            return { clear: false, blockDistKm: dHere / 1000, distKm: distM / 1000, elev0: t0.elevM, elev1: t1.elevM };
          }
        }
        return { clear: true, blockDistKm: null, distKm: distM / 1000, elev0: t0.elevM, elev1: t1.elevM };
      };

  const pxPerM = typeof c0.pxPerM === "function" ? c0.pxPerM : function () { return 0.025 * (cam.zoom || 1.0); };
  const worldToScreen = typeof c0.worldToScreen === "function"
    ? c0.worldToScreen
    : function (ux, uy) {
        const s = pxPerM();
        return [400 + (ux - (cam.cx || 546000)) * s, 300 - (uy - (cam.cy || 3910000)) * s];
      };
  const cleanDisplay = typeof c0.cleanDisplay === "function" ? c0.cleanDisplay : function (s) { return String(s || ""); };
  const smoothRamp = typeof c0.smoothRamp === "function"
    ? c0.smoothRamp
    : function (x, e0, e1) {
        if (e1 === e0) return x >= e1 ? 1 : 0;
        const t = Math.max(0, Math.min(1, (x - e0) / (e1 - e0)));
        return t * t * (3 - 2 * t);
      };
  const currentScenarioKey = typeof c0.currentScenarioKey === "function"
    ? c0.currentScenarioKey
    : function () {
        const ks = Object.keys(SCENARIOS);
        return state.scenarioKey || (ks.length ? ks[0] : "OPORD_ECOA1");
      };
  const ecoaPosture = typeof c0.ecoaPosture === "function"
    ? c0.ecoaPosture
    : function (k) { return String(k || currentScenarioKey()).toUpperCase().indexOf("_MOB") >= 0 ? "MOBILE" : "AREA"; };
  const ecoaCorridorBase = typeof c0.ecoaCorridorBase === "function"
    ? c0.ecoaCorridorBase
    : function (k) {
        const s = String(k || currentScenarioKey()).toUpperCase();
        if (s.indexOf("ECOA3") >= 0 || s.indexOf("GRANITE") >= 0) return "ECOA3";
        if (s.indexOf("ECOA2") >= 0 || s.indexOf("WHALE") >= 0) return "ECOA2";
        return "ECOA1";
      };
  const renderAll = typeof c0.renderAll === "function" ? c0.renderAll : function () {};
  const renderFrame = typeof c0.renderFrame === "function" ? c0.renderFrame : function () {};
  const showToast = typeof c0.showToast === "function" ? c0.showToast : function () {};

  const EARTH_CURV_K = 7.8e-8; // 1 / (2 * R_eff) with 4/3 RF refraction factor
  const DEG2RAD = Math.PI / 180.0;
  const TWO_PI = Math.PI * 2.0;

  /* -------------------- CACHES (<1.5 ms/frame guaranteed) -------------------- */
  const horizonCache = new Map();
  const orlanCache = new Map();
  const weaponFanCache = new Map();
  const eaIntervisCache = new Map();
  const zooparkCache = new Map();
  const obstacleCache = new Map();

  function _trimCache(mapObj, maxSize) {
    if (mapObj.size <= maxSize) return;
    const dropN = Math.ceil(maxSize * 0.25);
    let i = 0;
    for (const k of mapObj.keys()) {
      mapObj.delete(k);
      if (++i >= dropN) break;
    }
  }

  function clearCaches() {
    horizonCache.clear();
    orlanCache.clear();
    weaponFanCache.clear();
    eaIntervisCache.clear();
    zooparkCache.clear();
    obstacleCache.clear();
  }

  function getCacheStats() {
    return {
      horizon: horizonCache.size,
      orlan: orlanCache.size,
      weaponFan: weaponFanCache.size,
      eaIntervis: eaIntervisCache.size,
      zoopark: zooparkCache.size,
      obstacle: obstacleCache.size
    };
  }

  /* Fast direct elevation sampler on TG Float32Array (falls back to sampleTerrain cleanly) */
  function _fastElev(ux, uy) {
    if (TG && TG.elev && TG.nx > 1 && TG.ny > 1) {
      const fx = ((ux - TG.xmin) / (TG.xmax - TG.xmin)) * (TG.nx - 1);
      const fy = ((TG.ymax - uy) / (TG.ymax - TG.ymin)) * (TG.ny - 1);
      if (fx >= 0 && fx <= TG.nx - 1 && fy >= 0 && fy <= TG.ny - 1) {
        const ix0 = fx | 0;
        const iy0 = fy | 0;
        const ix1 = ix0 < TG.nx - 1 ? ix0 + 1 : ix0;
        const iy1 = iy0 < TG.ny - 1 ? iy0 + 1 : iy0;
        const tx = fx - ix0;
        const ty = fy - iy0;
        const itx = 1 - tx;
        const ity = 1 - ty;
        const r0 = iy0 * TG.nx;
        const r1 = iy1 * TG.nx;
        return (TG.elev[r0 + ix0] * itx + TG.elev[r0 + ix1] * tx) * ity
             + (TG.elev[r1 + ix0] * itx + TG.elev[r1 + ix1] * tx) * ty;
      }
    }
    const t = sampleTerrain(ux, uy);
    return Number(t && Number.isFinite(t.elevM) ? t.elevM : 760);
  }

  function _azToMathRad(azDeg) {
    // Compass azimuth (0=N, 90=E) -> world math angle (0=+E, pi/2=+N)
    return ((90.0 - Number(azDeg || 0)) * DEG2RAD);
  }

  function _pointInPoly(px, py, poly) {
    if (!Array.isArray(poly) || poly.length < 3) return false;
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const xi = Number(poly[i][0]), yi = Number(poly[i][1]);
      const xj = Number(poly[j][0]), yj = Number(poly[j][1]);
      const intersect = ((yi > py) !== (yj > py)) && (px < ((xj - xi) * (py - yi)) / ((yj - yi) || 1e-9) + xi);
      if (intersect) inside = !inside;
    }
    return inside;
  }

  function _drawBadge(c, x, y, text, bg, stroke, fg, alpha = 1.0) {
    if (!c || !text || alpha <= 0.04) return;
    c.save();
    c.globalAlpha = Math.max(0, Math.min(1, alpha));
    c.font = "700 9.5px ui-monospace, SFMono-Regular, Menlo, monospace";
    const m = c.measureText(text);
    const padX = 5;
    const w = Math.max(24, (m && Number.isFinite(m.width) ? m.width : text.length * 5.8) + padX * 2);
    const h = 15;
    const rx = x - w * 0.5;
    const ry = y - h * 0.5;
    c.beginPath();
    c.rect(rx, ry, w, h);
    c.fillStyle = bg || "rgba(15, 23, 42, 0.88)";
    c.fill();
    c.strokeStyle = stroke || "#94a3b8";
    c.lineWidth = 1.0;
    c.stroke();
    c.fillStyle = fg || "#f8fafc";
    c.textAlign = "center";
    c.textBaseline = "middle";
    c.fillText(text, x, y + 0.5);
    c.restore();
  }

  function _clipToBox(x, y) {
    return [
      Math.max(XMIN - 1500, Math.min(XMAX + 1500, x)),
      Math.max(YMIN - 1500, Math.min(YMAX + 1500, y))
    ];
  }

  function _isEwSuppressed() {
    if (state.killEw21) return true;
    const vId = String(state.btgVariant || "MECH_APC_21").toUpperCase();
    if (vId === "MTZD_12") return true;
    const variants = Array.isArray(INTEL.btg_variants) ? INTEL.btg_variants : [];
    for (let i = 0; i < variants.length; i++) {
      if (String(variants[i].id || "").toUpperCase() === vId) {
        if (variants[i].ew_active === false || Number(variants[i].ew_tier ?? 2) === 0) return true;
      }
    }
    return false;
  }

  /* ==================== 1. #091 — 5 ROLE-BASED 1-CLICK LAYER PRESETS ==================== */
  const ROLE_PRESETS = {
    clean: {
      id: "clean",
      label: "Clean Brief",
      short: "Clean",
      desc: "Decluttered commander overview: terrain relief, maneuver hulls, BPs, VOA graphics & phase lines.",
      blueSentinelsOn: false,
      layers: {
        relief: true, autoOrtho: false, lidarVrm: false, dustPlumes: true, dwellHeatmap: false,
        nais: false, uasOrbits: false, adaEwDomes: false, faFans: false, s3Seams: false,
        phaseLines: true, gates: true, hulls: true, axisGuides: true, coPills: true,
        lidarBand: true, reaVisuals: false, mgrsGrid: false, ntcBoxBounds: false,
        entryDoors: false, redPaaNais: false, c2Radars: false, platoonBps: true,
        voaGraphics: true, realisticDetail: true
      }
    },
    s2_isr: {
      id: "s2_isr",
      label: "S2 ISR",
      short: "S2 ISR",
      desc: "Collection & IPB view: NAIs, Red PAAs, Orlan DEM footprints, C2/Radars, Dwell Heatmap & Blue Sentinels.",
      blueSentinelsOn: true,
      layers: {
        relief: true, autoOrtho: false, lidarVrm: false, dustPlumes: true, dwellHeatmap: true,
        nais: true, uasOrbits: true, adaEwDomes: false, faFans: false, s3Seams: false,
        phaseLines: true, gates: true, hulls: true, axisGuides: true, coPills: true,
        lidarBand: true, reaVisuals: true, mgrsGrid: true, ntcBoxBounds: false,
        entryDoors: true, redPaaNais: true, c2Radars: true, platoonBps: true,
        voaGraphics: true, realisticDetail: true
      }
    },
    s3_maneuver: {
      id: "s3_maneuver",
      label: "S3 Maneuver",
      short: "S3 Mvr",
      desc: "Maneuver & terrain fight: EA crossfire/dead-space, S3 seams, LiDAR VRM micro-terrain, obstacles & BPs.",
      blueSentinelsOn: false,
      layers: {
        relief: true, autoOrtho: false, lidarVrm: true, dustPlumes: true, dwellHeatmap: false,
        nais: false, uasOrbits: false, adaEwDomes: false, faFans: false, s3Seams: true,
        phaseLines: true, gates: true, hulls: true, axisGuides: true, coPills: true,
        lidarBand: true, reaVisuals: true, mgrsGrid: true, ntcBoxBounds: false,
        entryDoors: true, redPaaNais: false, c2Radars: false, platoonBps: true,
        voaGraphics: true, realisticDetail: true
      }
    },
    fso_fires: {
      id: "fso_fires",
      label: "FSO Fires",
      short: "FSO Fires",
      desc: "Indirect fires & counterfire: 2S19/BM-21 choke sheaves, Zoopark horizon, Krasnopol cones, PAAs & NAIs.",
      blueSentinelsOn: true,
      layers: {
        relief: true, autoOrtho: false, lidarVrm: false, dustPlumes: false, dwellHeatmap: false,
        nais: true, uasOrbits: true, adaEwDomes: false, faFans: true, s3Seams: false,
        phaseLines: true, gates: true, hulls: true, axisGuides: false, coPills: true,
        lidarBand: true, reaVisuals: false, mgrsGrid: true, ntcBoxBounds: false,
        entryDoors: false, redPaaNais: true, c2Radars: true, platoonBps: true,
        voaGraphics: true, realisticDetail: true
      }
    },
    ew_ada: {
      id: "ew_ada",
      label: "EW / ADA",
      short: "EW / ADA",
      desc: "3D DEM-masked SHORAD (50m/500m AGL), SA-18 crag domes, Leer-3 vs R-330Zh jamming, Zhitel GNSS & C2 failover.",
      blueSentinelsOn: true,
      layers: {
        relief: true, autoOrtho: false, lidarVrm: false, dustPlumes: false, dwellHeatmap: false,
        nais: false, uasOrbits: true, adaEwDomes: true, faFans: false, s3Seams: false,
        phaseLines: true, gates: true, hulls: true, axisGuides: false, coPills: true,
        lidarBand: true, reaVisuals: false, mgrsGrid: true, ntcBoxBounds: false,
        entryDoors: false, redPaaNais: false, c2Radars: true, platoonBps: false,
        voaGraphics: false, realisticDetail: true
      }
    }
  };

  const ROLE_PRESET_ORDER = ["clean", "s2_isr", "s3_maneuver", "fso_fires", "ew_ada"];

  function applyRolePreset(presetId, opts) {
    const id = String(presetId || "").toLowerCase();
    const spec = ROLE_PRESETS[id];
    if (!spec) {
      return { ok: false, presetId: id, error: "Unknown role preset: " + id };
    }
    if (!state.layers || typeof state.layers !== "object") state.layers = {};
    const keys = Object.keys(spec.layers);
    for (let i = 0; i < keys.length; i++) {
      state.layers[keys[i]] = Boolean(spec.layers[keys[i]]);
    }
    state.blueSentinelsOn = Boolean(spec.blueSentinelsOn);
    state.activeRolePreset = spec.id;
    const silent = Boolean(opts && opts.silent);
    if (!silent) {
      showToast(`Role Preset: ${spec.label}`);
      renderAll();
    }
    return {
      ok: true,
      presetId: spec.id,
      label: spec.label,
      blueSentinelsOn: state.blueSentinelsOn,
      appliedLayers: Object.assign({}, spec.layers)
    };
  }

  function getActiveRolePreset() {
    return state.activeRolePreset || null;
  }

  /* ==================== 2. #092 — 4-TIER SEMANTIC ZOOM DECLUTTERING ==================== */
  function getSemanticZoomAlphas(zoom) {
    const z = Math.max(0.5, Number(zoom || cam.zoom || 1.0));
    let tier = "THEATER";
    let tierIndex = 1;
    if (z >= 35.0) { tier = "HARDWARE"; tierIndex = 4; }
    else if (z >= 10.0) { tier = "COMPANY"; tierIndex = 3; }
    else if (z >= 3.0) { tier = "BRIGADE"; tierIndex = 2; }

    // Monotonic smooth alpha curves preventing symbol/label collisions at every scale:
    // - bnMacroAlpha:    1.0 in Theater (<3x) -> smoothly fades to 0.0 by 14x (monotonically non-increasing)
    // - coPillAlpha:     smooth bell peak 1.0 in Brigade (3-10x), 0.0 in deep Theater (<1.8x) & Hardware (>35x)
    // - pltPillAlpha:    0.0 in Theater -> fades in smoothly 4.5..10.0x -> 1.0 in Company/Hardware (monotonically non-decreasing)
    // - microLabelAlpha: 0.0 below 8x -> fades in 8.0..28.0x -> 1.0 in Hardware (monotonically non-decreasing)
    // - vehDetailAlpha:  0.0 below 5x -> fades in 5.0..35.0x -> 1.0 in Hardware (monotonically non-decreasing)
    const bnMacroAlpha = Number((1.0 - smoothRamp(z, 3.0, 14.0)).toFixed(4));
    const coIn = smoothRamp(z, 1.8, 3.2);
    const coOut = 1.0 - smoothRamp(z, 11.0, 35.0);
    const coPillAlpha = Number((coIn * coOut).toFixed(4));
    const pltPillAlpha = Number(smoothRamp(z, 4.5, 10.0).toFixed(4));
    const microLabelAlpha = Number(smoothRamp(z, 8.0, 28.0).toFixed(4));
    const vehDetailAlpha = Number(smoothRamp(z, 5.0, 35.0).toFixed(4));

    return {
      tier,
      tierIndex,
      zoom: z,
      bnMacroAlpha,
      coPillAlpha,
      pltPillAlpha,
      microLabelAlpha,
      vehDetailAlpha
    };
  }

  /* ==================== 3. POLAR 72-SPOKE 3D DEM HORIZON ENGINE ==================== */
  function computePolarDemHorizon(ox, oy, maxRangeM, hObsM = 4.5, hTgtAglM = 50.0, opts) {
    const o = opts || {};
    const nSpokes = Math.max(12, Math.min(180, Number(o.nSpokes || 72)));
    const startAzDeg = o.startAzDeg !== undefined ? Number(o.startAzDeg) : null;
    const endAzDeg = o.endAzDeg !== undefined ? Number(o.endAzDeg) : null;
    const isSector = (startAzDeg !== null && endAzDeg !== null);
    const rangeM = Math.max(400, Number(maxRangeM || 12000));
    const quantM = Number(o.quantM || 150);
    const qx = Math.round(ox / quantM) * quantM;
    const qy = Math.round(oy / quantM) * quantM;
    const cacheKey = `${qx}|${qy}|${Math.round(rangeM)}|${Math.round(hObsM * 10)}|${Math.round(hTgtAglM * 10)}|${nSpokes}|${isSector ? `${Math.round(startAzDeg)}:${Math.round(endAzDeg)}` : "360"}`;
    const cached = horizonCache.get(cacheKey);
    if (cached) return cached;

    const elev0 = _fastElev(ox, oy);
    const zObs = elev0 + hObsM;
    const nSteps = Math.max(12, Math.min(64, Number(o.nSteps || Math.round(rangeM / Math.max(120, rangeM / 48)))));
    const stepM = rangeM / nSteps;
    const nearGraceM = Math.max(160, Math.min(300, stepM * 1.1));

    const spokes = [];
    const outerPoly = [];
    let visAreaAcc = 0;
    let maxAreaAcc = 0;
    let sumReachM = 0;

    for (let k = 0; k < nSpokes; k++) {
      let mathAng;
      if (isSector) {
        const frac = nSpokes > 1 ? k / (nSpokes - 1) : 0.5;
        const az = startAzDeg + (endAzDeg - startAzDeg) * frac;
        mathAng = _azToMathRad(az);
      } else {
        mathAng = (k / nSpokes) * TWO_PI;
      }
      const ca = Math.cos(mathAng);
      const sa = Math.sin(mathAng);
      let maxTerrSlope = -1e9;
      let firstBlockDistM = rangeM;
      let blockedOnce = false;
      let maxVisDistM = stepM;
      const visSpans = [];
      const shadowSpans = [];
      let vStart = 0;
      let sStart = null;

      for (let s = 1; s <= nSteps; s++) {
        const d = s * stepM;
        const px = ox + ca * d;
        const py = oy + sa * d;
        const zTerr = _fastElev(px, py);
        const curvDrop = EARTH_CURV_K * d * d;
        const terrSlope = (zTerr - curvDrop - zObs) / d;
        const tgtSlope = (zTerr + hTgtAglM - curvDrop - zObs) / d;
        const visible = d <= nearGraceM ? true : (tgtSlope >= maxTerrSlope - 0.00035);

        const rPrev = d - stepM;
        const ringArea = d * d - rPrev * rPrev;
        maxAreaAcc += ringArea;

        if (visible) {
          visAreaAcc += ringArea;
          maxVisDistM = d;
          if (vStart === null) vStart = rPrev;
          if (sStart !== null) {
            shadowSpans.push([sStart, rPrev]);
            sStart = null;
          }
        } else {
          if (!blockedOnce) {
            blockedOnce = true;
            firstBlockDistM = rPrev;
          }
          if (vStart !== null) {
            visSpans.push([vStart, rPrev]);
            vStart = null;
          }
          if (sStart === null) sStart = rPrev;
        }
        if (terrSlope > maxTerrSlope) maxTerrSlope = terrSlope;
      }
      if (vStart !== null) visSpans.push([vStart, rangeM]);
      if (sStart !== null) shadowSpans.push([sStart, rangeM]);

      // Outer contiguous envelope radius: firstBlockDistM preserves crisp mountain-ridge cutouts!
      const envR = blockedOnce ? Math.max(nearGraceM, firstBlockDistM) : rangeM;
      sumReachM += envR;
      const pt = _clipToBox(ox + ca * envR, oy + sa * envR);
      outerPoly.push(pt);
      spokes.push({
        ang: mathAng,
        ca,
        sa,
        envR,
        firstBlockDistM,
        maxVisDistM,
        visSpans,
        shadowSpans
      });
    }

    const visFraction = maxAreaAcc > 0 ? visAreaAcc / maxAreaAcc : 1.0;
    const shadowFraction = Math.max(0, Math.min(1, 1.0 - visFraction));
    const result = {
      ox, oy, elev0, rangeM, hObsM, hTgtAglM, nSpokes, isSector,
      spokes,
      outerPoly,
      visFraction: Number(visFraction.toFixed(4)),
      shadowFraction: Number(shadowFraction.toFixed(4)),
      meanReachM: Math.round(sumReachM / Math.max(1, nSpokes))
    };
    horizonCache.set(cacheKey, result);
    _trimCache(horizonCache, 180);
    return result;
  }

  function _drawHorizonPolygon(c, hz, fillStyle, strokeStyle, lineWidth, dashArr) {
    if (!c || !hz || !hz.outerPoly || hz.outerPoly.length < 3) return;
    c.save();
    c.beginPath();
    if (hz.isSector) {
      const oS = worldToScreen(hz.ox, hz.oy);
      c.moveTo(oS[0], oS[1]);
      for (let i = 0; i < hz.outerPoly.length; i++) {
        const p = worldToScreen(hz.outerPoly[i][0], hz.outerPoly[i][1]);
        c.lineTo(p[0], p[1]);
      }
      c.closePath();
    } else {
      for (let i = 0; i < hz.outerPoly.length; i++) {
        const p = worldToScreen(hz.outerPoly[i][0], hz.outerPoly[i][1]);
        if (i === 0) c.moveTo(p[0], p[1]); else c.lineTo(p[0], p[1]);
      }
      c.closePath();
    }
    if (fillStyle) {
      c.fillStyle = fillStyle;
      c.fill();
    }
    if (strokeStyle) {
      c.strokeStyle = strokeStyle;
      c.lineWidth = lineWidth || 1.3;
      if (dashArr && dashArr.length) c.setLineDash(dashArr);
      c.stroke();
      c.setLineDash([]);
    }
    c.restore();
  }

  function _drawShadowWedges(c, hz, sPx, fillStyle, maxWedges = 72) {
    if (!c || !hz || !hz.spokes || !hz.spokes.length) return;
    const oS = worldToScreen(hz.ox, hz.oy);
    const spokeGap = hz.spokes.length >= 2
      ? Math.abs(hz.spokes[1].ang - hz.spokes[0].ang)
      : (TWO_PI / Math.max(12, hz.nSpokes));
    const halfStep = Math.min(Math.PI / 6, spokeGap * 0.5) + 0.004;
    c.save();
    c.fillStyle = fillStyle || "rgba(34, 211, 238, 0.10)";
    const stride = Math.max(1, Math.floor(hz.spokes.length / maxWedges));
    for (let i = 0; i < hz.spokes.length; i += stride) {
      const spk = hz.spokes[i];
      if (!spk.shadowSpans || !spk.shadowSpans.length) continue;
      const cAng = -spk.ang;
      for (let j = 0; j < spk.shadowSpans.length; j++) {
        const r0 = spk.shadowSpans[j][0] * sPx;
        const r1 = spk.shadowSpans[j][1] * sPx;
        if (r1 - r0 < 1.5) continue;
        c.beginPath();
        c.arc(oS[0], oS[1], r1, cAng - halfStep, cAng + halfStep);
        c.arc(oS[0], oS[1], r0, cAng + halfStep, cAng - halfStep, true);
        c.closePath();
        c.fill();
      }
    }
    c.restore();
  }

  /* Helper: resolve C2/sensor node position (live synced serial centroid if active, else scenario node xy) */
  function _getScenarioC2Nodes(scKey, frameData) {
    const sc = SCENARIOS[scKey] || {};
    const c2 = sc.c2_sensor_network || {};
    const nodes = Array.isArray(c2.nodes) ? c2.nodes : [];
    const out = {};
    for (let i = 0; i < nodes.length; i++) {
      const n = nodes[i];
      if (!n || !n.id) continue;
      let x = Array.isArray(n.xy) ? Number(n.xy[0]) : null;
      let y = Array.isArray(n.xy) ? Number(n.xy[1]) : null;
      if (frameData && frameData.serialSnap && n.synced_serial_id) {
        const sn = frameData.serialSnap[n.synced_serial_id];
        if (sn && sn.active && Array.isArray(sn.vehPts) && sn.vehPts.length) {
          // If node belongs to a specific platoon (e.g., SA17_BUK_S19P1 -> P1, SA18 -> P2, SA19 -> P3) use matching platoon!
          const mPlt = /_S\d+P(\d+)$/i.exec(String(n.id));
          if (mPlt && Array.isArray(sn.bpPlts)) {
            const pIdx = Math.max(0, parseInt(mPlt[1], 10) - 1);
            if (sn.bpPlts[pIdx]) {
              x = Number(sn.bpPlts[pIdx].cx);
              y = Number(sn.bpPlts[pIdx].cy);
            }
          }
        }
      }
      if (x !== null && y !== null) {
        out[n.id] = Object.assign({}, n, { x, y });
      }
    }
    return out;
  }

  function _serialCentroid(frameData, sid) {
    if (!frameData || !frameData.serialSnap) return null;
    const sn = frameData.serialSnap[sid];
    if (!sn || !sn.active || !Array.isArray(sn.vehPts) || !sn.vehPts.length) return null;
    let sx = 0, sy = 0;
    for (let i = 0; i < sn.vehPts.length; i++) {
      sx += Number(sn.vehPts[i].x);
      sy += Number(sn.vehPts[i].y);
    }
    return [sx / sn.vehPts.length, sy / sn.vehPts.length];
  }

  function _evalOrbitPos(orb, tMin) {
    const cxy = orb.center_xy || [546500, 3911500];
    const rx = Number(orb.rx_m || 4000);
    const ry = Number(orb.ry_m || 1800);
    const rot = Number(orb.rot_deg || 0) * DEG2RAD;
    const period = Math.max(4, Number(orb.period_min || 18));
    const phase = ((Number(tMin || 0) / period) * TWO_PI) + Number(orb.phase_offset || 0);
    const lx = Math.cos(phase) * rx;
    const ly = Math.sin(phase) * ry;
    const ux = Number(cxy[0]) + lx * Math.cos(rot) - ly * Math.sin(rot);
    const uy = Number(cxy[1]) + lx * Math.sin(rot) + ly * Math.cos(rot);
    return [ux, uy];
  }

  /* ==================== 4. #041 / #045 / #052 / #056 — 3D DEM ADA & EW ENVELOPES ==================== */
  function drawDemAdaEwEnvelopes(c, frameData) {
    const out = { shoradCount: 0, manpadsCount: 0, ewCount: 0, gnssConeDrawn: false, horizons: [] };
    if (!state.layers || !state.layers.adaEwDomes) return out;
    const scKey = currentScenarioKey();
    const sPx = pxPerM();
    const zA = getSemanticZoomAlphas(cam.zoom);
    const c2Nodes = _getScenarioC2Nodes(scKey, frameData);
    const ewOff = _isEwSuppressed();
    const isMtzd = String(state.btgVariant || "").toUpperCase() === "MTZD_12";

    // A. #041 — 3D DEM-Masked SHORAD / MRAD Horizons (50m AGL sUAS vs 500m AGL MALE/rotary)
    const adaEmitters = [];
    if (!isMtzd) {
      if (c2Nodes.SA17_BUK_S19P1) {
        adaEmitters.push({ id: "SA17_BUK", label: "SA-17 Buk (32k)", x: c2Nodes.SA17_BUK_S19P1.x, y: c2Nodes.SA17_BUK_S19P1.y, rangeM: 28000, col: "#ef4444", hObs: 6.0 });
      }
      if (c2Nodes.SA19_SHORAD_S19P3) {
        adaEmitters.push({ id: "SA19_TUNG", label: "SA-19 / SA-22 (8k)", x: c2Nodes.SA19_SHORAD_S19P3.x, y: c2Nodes.SA19_SHORAD_S19P3.y, rangeM: 8000, col: "#fb923c", hObs: 4.5 });
      }
      const s19c = _serialCentroid(frameData, "S19");
      if (s19c && !adaEmitters.length) {
        adaEmitters.push({ id: "SA22_PANTSIR", label: "SA-22 Pantsir (20k)", x: s19c[0], y: s19c[1], rangeM: 20000, col: "#f97316", hObs: 5.0 });
      } else if (c2Nodes.DOG_EAR_AD_C2) {
        adaEmitters.push({ id: "SA22_PANTSIR", label: "SA-22 Pantsir (12k)", x: c2Nodes.DOG_EAR_AD_C2.x, y: c2Nodes.DOG_EAR_AD_C2.y, rangeM: 12000, col: "#f97316", hObs: 5.0 });
      }
      const s43c = _serialCentroid(frameData, "S43");
      if (s43c) {
        adaEmitters.push({ id: "SA15_TOR_24", label: "24th SA-15 Tor (12k)", x: s43c[0], y: s43c[1], rangeM: 12000, col: "#fb7185", hObs: 4.5 });
      }
      // Fallback to INTEL.ew_ada_bubbles if C2 nodes/serials not yet populated
      if (!adaEmitters.length && Array.isArray(INTEL.ew_ada_bubbles)) {
        for (let bi = 0; bi < INTEL.ew_ada_bubbles.length; bi++) {
          const b = INTEL.ew_ada_bubbles[bi];
          if (String(b.kind || "").toUpperCase() !== "ADA") continue;
          if (!Array.isArray(b.fallback_xy)) continue;
          adaEmitters.push({
            id: b.id || `ADA_${bi}`,
            label: b.system || b.label || "SHORAD",
            x: Number(b.fallback_xy[0]),
            y: Number(b.fallback_xy[1]),
            rangeM: Math.min(32000, Number(b.radius_m || 12000)),
            col: b.color || "#ef4444",
            hObs: 4.5
          });
        }
      }
    }

    for (let i = 0; i < adaEmitters.length; i++) {
      const em = adaEmitters[i];
      const hz500 = computePolarDemHorizon(em.x, em.y, em.rangeM, em.hObs, 500.0, { nSpokes: 72 });
      const hz150 = computePolarDemHorizon(em.x, em.y, em.rangeM, em.hObs, 150.0, { nSpokes: 72 });
      const hz50 = computePolarDemHorizon(em.x, em.y, em.rangeM, em.hObs, 50.0, { nSpokes: 72 });
      out.shoradCount += 1;
      out.horizons.push({
        id: em.id,
        kind: "SHORAD",
        shadow50Pct: Math.round(hz50.shadowFraction * 100),
        shadow150Pct: Math.round(hz150.shadowFraction * 100),
        shadow500Pct: Math.round(hz500.shadowFraction * 100)
      });

      if (c) {
        // 500m AGL outer MALE/rotary engagement envelope (dashed)
        _drawHorizonPolygon(c, hz500, "rgba(239, 68, 68, 0.045)", em.col, 1.25, [7, 5]);
        // 150m AGL mid low-rotary contour (subtle dotted line)
        _drawHorizonPolygon(c, hz150, null, "rgba(251, 146, 60, 0.55)", 1.0, [2, 4]);
        // 50m AGL inner sUAS engagement envelope (solid clipped by ridges!)
        _drawHorizonPolygon(c, hz50, "rgba(239, 68, 68, 0.11)", em.col, 1.65, null);
        // Subtle cyan radar-shadow cutout corridors for low-AGL sUAS survival
        if (hz50.shadowFraction >= 0.06) {
          _drawShadowWedges(c, hz50, sPx, "rgba(34, 211, 238, 0.085)", 72);
        }
        const sp = worldToScreen(em.x, em.y);
        _drawBadge(
          c,
          sp[0],
          sp[1] - 16,
          `${em.label} · 50m MASK ${Math.round(hz50.shadowFraction * 100)}%`,
          "rgba(127, 29, 29, 0.88)",
          em.col,
          "#fecaca",
          Math.max(0.55, zA.bnMacroAlpha + zA.coPillAlpha * 0.7)
        );
      }
    }

    // B. #045 — Dismounted SA-18/24 MANPADS 5 km Crag Ambush Domes (always present, even in MTZD_12!)
    const manpadsSites = [];
    if (c2Nodes.SA18_MANPADS_S19P2) {
      manpadsSites.push({ id: "SA18_FWD", label: "SA-18/24 Crag (5k)", x: c2Nodes.SA18_MANPADS_S19P2.x, y: c2Nodes.SA18_MANPADS_S19P2.y });
    }
    if (frameData && Array.isArray(frameData.occupiedBps)) {
      for (let i = 0; i < frameData.occupiedBps.length; i++) {
        const bp = frameData.occupiedBps[i];
        if (bp.unitId === "S04" && Array.isArray(bp.platoons) && bp.platoons.length) {
          manpadsSites.push({ id: "SA18_CSOP", label: "CSOP SA-24 Crag (5k)", x: bp.platoons[0].cx, y: bp.platoons[0].cy });
          break;
        }
      }
    }
    for (let i = 0; i < manpadsSites.length; i++) {
      const mp = manpadsSites[i];
      const hzMp = computePolarDemHorizon(mp.x, mp.y, 5000.0, 2.0, 150.0, { nSpokes: 72 });
      out.manpadsCount += 1;
      out.horizons.push({ id: mp.id, kind: "MANPADS", shadowPct: Math.round(hzMp.shadowFraction * 100) });
      if (c) {
        _drawHorizonPolygon(c, hzMp, "rgba(245, 158, 11, 0.11)", "#f59e0b", 1.35, [3, 3]);
        const sp = worldToScreen(mp.x, mp.y);
        _drawBadge(c, sp[0], sp[1] - 12, mp.label, "rgba(120, 53, 15, 0.88)", "#f59e0b", "#fef3c7", Math.max(0.45, zA.coPillAlpha + zA.pltPillAlpha * 0.7));
      }
    }

    // C. #052 — Terrain-Masked Airborne Leer-3 (1200m AGL) vs Ground R-330Zh (6m mast) Jammer Envelopes
    // D. #056 — R-330Zh Zhitel 25km GNSS/GPS-Denial Hatched Cone
    if (!ewOff) {
      const gndNode = c2Nodes.ORLAN_GCS_LEER3 || null;
      const s20c = _serialCentroid(frameData, "S20");
      const gx = gndNode ? gndNode.x : (s20c ? s20c[0] : null);
      const gy = gndNode ? gndNode.y : (s20c ? s20c[1] : null);
      const ewAz = gndNode ? Number(gndNode.az_deg || 255) : 255;

      // Ground R-330Zh (6m mast, 14 km — terrain-blocked by ridges!)
      if (gx !== null && gy !== null) {
        const hzGnd = computePolarDemHorizon(gx, gy, 14000.0, 6.0, 2.5, { nSpokes: 72 });
        out.ewCount += 1;
        out.horizons.push({ id: "EW_R330ZH_GND", kind: "EW_GROUND", shadowPct: Math.round(hzGnd.shadowFraction * 100) });
        if (c) {
          _drawHorizonPolygon(c, hzGnd, "rgba(147, 51, 234, 0.11)", "#a855f7", 1.5, [6, 4]);
        }

        // #056 — R-330Zh Zhitel 25 km GNSS/GPS-Denial Hatched Cone (az +/- 42 deg)
        const hzGnss = computePolarDemHorizon(gx, gy, 25000.0, 6.0, 120.0, {
          nSpokes: 36,
          startAzDeg: ewAz - 42,
          endAzDeg: ewAz + 42
        });
        out.gnssConeDrawn = true;
        out.horizons.push({ id: "EW_ZHITEL_GNSS_25K", kind: "GNSS_CONE", shadowPct: Math.round(hzGnss.shadowFraction * 100) });
        if (c) {
          _drawHorizonPolygon(c, hzGnss, "rgba(192, 132, 252, 0.08)", "#c084fc", 1.4, [10, 4]);
          // Crisp diagonal hatch lines inside GNSS denial wedge
          c.save();
          const oS = worldToScreen(gx, gy);
          c.beginPath();
          c.moveTo(oS[0], oS[1]);
          for (let i = 0; i < hzGnss.outerPoly.length; i++) {
            const pt = worldToScreen(hzGnss.outerPoly[i][0], hzGnss.outerPoly[i][1]);
            c.lineTo(pt[0], pt[1]);
          }
          c.closePath();
          c.clip();
          const rMaxPx = 25000 * sPx;
          c.strokeStyle = "rgba(192, 132, 252, 0.28)";
          c.lineWidth = 1.0;
          const hatchStep = Math.max(10, Math.min(24, rMaxPx / 18));
          c.beginPath();
          for (let h = -rMaxPx; h <= rMaxPx; h += hatchStep) {
            c.moveTo(oS[0] - rMaxPx + h, oS[1] - rMaxPx);
            c.lineTo(oS[0] + h, oS[1] + rMaxPx);
          }
          c.stroke();
          c.restore();

          const midRad = _azToMathRad(ewAz);
          const lblPt = worldToScreen(gx + Math.cos(midRad) * 14500, gy + Math.sin(midRad) * 14500);
          _drawBadge(c, lblPt[0], lblPt[1], "ZHITEL 25k GNSS DENIAL", "rgba(59, 7, 100, 0.88)", "#c084fc", "#f3e8ff", Math.max(0.55, zA.bnMacroAlpha + zA.coPillAlpha * 0.6));
        }
      }

      // Airborne Leer-3 (1200m AGL, 14 km — penetrates canyon shadows!)
      let airX = gx, airY = gy;
      const orbits = Array.isArray(INTEL.uas_orbits) ? INTEL.uas_orbits : [];
      for (let i = 0; i < orbits.length; i++) {
        if (/LEER/i.test(String(orbits[i].id || orbits[i].platform || ""))) {
          const p = _evalOrbitPos(orbits[i], state.currentT);
          airX = p[0]; airY = p[1];
          break;
        }
      }
      if (airX !== null && airY !== null) {
        const hzAir = computePolarDemHorizon(airX, airY, 14000.0, 1200.0, 2.5, { nSpokes: 72, quantM: 250 });
        out.ewCount += 1;
        out.horizons.push({ id: "EW_LEER3_AIR_1200M", kind: "EW_AIRBORNE", shadowPct: Math.round(hzAir.shadowFraction * 100) });
        if (c) {
          _drawHorizonPolygon(c, hzAir, "rgba(217, 70, 239, 0.06)", "#e879f9", 1.5, [2, 3]);
          const spA = worldToScreen(airX, airY);
          _drawBadge(
            c,
            spA[0],
            spA[1] + 16,
            `LEER-3 AIR (1.2k AGL) · ${Math.round((1 - hzAir.shadowFraction) * 100)}% COV`,
            "rgba(74, 4, 78, 0.88)",
            "#e879f9",
            "#fae8ff",
            Math.max(0.5, zA.bnMacroAlpha + zA.coPillAlpha * 0.7)
          );
        }
      }
    }

    return out;
  }

  /* ==================== 5. #042 — ORLAN-10 EO/IR SLANT-RANGE DEM GROUND FOOTPRINTS ==================== */
  function computeOrlanFootprint(ux, uy, radiusM = 4200.0, altAglM = 1200.0) {
    const qx = Math.round(ux / 200) * 200;
    const qy = Math.round(uy / 200) * 200;
    const key = `${qx}|${qy}|${Math.round(radiusM)}|${Math.round(altAglM)}`;
    const cached = orlanCache.get(key);
    if (cached) return cached;

    const hz = computePolarDemHorizon(ux, uy, radiusM, altAglM, 2.0, { nSpokes: 36, nSteps: 28, quantM: 200 });
    orlanCache.set(key, hz);
    _trimCache(orlanCache, 120);
    return hz;
  }

  function drawOrlanGroundFootprints(c, frameData) {
    const out = { drawn: 0, footprints: [] };
    if (!state.layers || !state.layers.uasOrbits) return out;
    const orbits = Array.isArray(INTEL.uas_orbits) ? INTEL.uas_orbits : [];
    const sPx = pxPerM();
    const zA = getSemanticZoomAlphas(cam.zoom);

    for (let i = 0; i < orbits.length; i++) {
      const orb = orbits[i];
      if (String(orb.faction || "").toUpperCase() === "BLUE") continue;
      const isLeer = /LEER/i.test(String(orb.id || orb.platform || ""));
      if (isLeer && _isEwSuppressed()) continue;
      const pos = _evalOrbitPos(orb, state.currentT);
      const isZala = /ZALA/i.test(String(orb.id || orb.platform || ""));
      const slantR = isZala ? 3600.0 : 4400.0;
      const fp = computeOrlanFootprint(pos[0], pos[1], slantR, 1200.0);
      out.drawn += 1;
      out.footprints.push({
        id: orb.id,
        x: Math.round(pos[0]),
        y: Math.round(pos[1]),
        slantRangeM: slantR,
        visiblePct: Math.round(fp.visFraction * 100),
        shadowPct: Math.round(fp.shadowFraction * 100)
      });

      if (c) {
        _drawHorizonPolygon(c, fp, "rgba(244, 63, 94, 0.085)", "rgba(251, 113, 133, 0.72)", 1.2, [5, 3]);
        // Shade reverse-slope shadows hidden from the drone's current orbital angle
        if (fp.shadowFraction > 0.03) {
          _drawShadowWedges(c, fp, sPx, "rgba(30, 41, 59, 0.34)", 36);
        }
        if (zA.coPillAlpha + zA.pltPillAlpha > 0.25) {
          const sp = worldToScreen(pos[0], pos[1]);
          _drawBadge(
            c,
            sp[0],
            sp[1] + 15,
            `${isZala ? "ZALA" : "ORLAN"} EO ${(slantR / 1000).toFixed(1)}k · ${Math.round(fp.shadowFraction * 100)}% SHDW`,
            "rgba(136, 19, 55, 0.85)",
            "#fb7185",
            "#ffe4e6",
            Math.max(0.45, zA.coPillAlpha)
          );
        }
      }
    }
    return out;
  }

  /* ==================== 6. #021 / #022 / #023 — DIRECT-FIRE FANS & EA INTERVISIBILITY ==================== */
  function _weaponSpecForPlatoon(plt, unit) {
    const u = unit || UNIT_BY_ID[plt.unitId] || {};
    const shortS = String(u.short || plt.label || "").toUpperCase();
    const pcls = String(u.platform_class || "").toUpperCase();
    const frole = String(u.formation_role || "").toUpperCase();
    const vId = String(state.btgVariant || "MECH_APC_21").toUpperCase();

    if (frole === "ENGR_AT" || /\bAT\b|KORNET|ATGM/i.test(shortS) || plt.unitId === "S10") {
      return { weapon: "Kornet ATGM", rangeM: 5500, halfArcDeg: 38, color: "#f59e0b", fill: "rgba(245, 158, 11, 0.16)" };
    }
    if (pcls === "ARMOR" || frole === "CAR_WEDGE" || /\bTK\b|TANK|T-90/i.test(shortS) || vId === "TANK_24") {
      return { weapon: "125mm APFSDS", rangeM: 3000, halfArcDeg: 45, color: "#ef4444", fill: "rgba(239, 68, 68, 0.16)", secondaryRangeM: 5000 };
    }
    if (vId === "MECH_IFV_111" || pcls === "MECH_IFV") {
      return { weapon: "30mm / 100mm ATGM", rangeM: 2400, halfArcDeg: 48, color: "#f97316", fill: "rgba(249, 115, 22, 0.16)", secondaryRangeM: 4000 };
    }
    return { weapon: "30mm 2A72", rangeM: 2000, halfArcDeg: 48, color: "#38bdf8", fill: "rgba(56, 189, 248, 0.16)" };
  }

  function computePlatoonWeaponFan(plt) {
    if (!plt || !Number.isFinite(Number(plt.cx)) || !Number.isFinite(Number(plt.cy))) return null;
    const cx = Number(plt.cx);
    const cy = Number(plt.cy);
    const azDeg = Number(plt.az_deg ?? plt.azDeg ?? 250);
    const spec = _weaponSpecForPlatoon(plt, UNIT_BY_ID[plt.unitId]);
    const key = `${plt.plt_id || plt.unitId || "P"}|${Math.round(cx / 40)}|${Math.round(cy / 40)}|${Math.round(azDeg)}|${spec.rangeM}`;
    const cached = weaponFanCache.get(key);
    if (cached) return cached;

    const hz = computePolarDemHorizon(cx, cy, spec.rangeM, 2.3, 2.0, {
      nSpokes: 37,
      nSteps: 30,
      startAzDeg: azDeg - spec.halfArcDeg,
      endAzDeg: azDeg + spec.halfArcDeg,
      quantM: 40
    });
    const fan = { pltId: plt.plt_id || plt.unitId, spec, azDeg, horizon: hz };
    weaponFanCache.set(key, fan);
    _trimCache(weaponFanCache, 160);
    return fan;
  }

  function computeEaIntervisibility(scKey, frameData) {
    const sc = SCENARIOS[scKey] || {};
    const dg = sc.defense_graphics || {};
    const ea = dg.ea || null;
    if (!ea) return null;
    const poly = Array.isArray(ea.polygon_xy) && ea.polygon_xy.length >= 3
      ? ea.polygon_xy
      : [
          [Number(ea.cx) - 1800, Number(ea.cy) - 1400],
          [Number(ea.cx) + 1800, Number(ea.cy) - 1400],
          [Number(ea.cx) + 1800, Number(ea.cy) + 1400],
          [Number(ea.cx) - 1800, Number(ea.cy) + 1400]
        ];

    // Collect settled direct-fire platoons within 5.5 km of EA centroid
    const shooters = [];
    const bps = (frameData && Array.isArray(frameData.occupiedBps)) ? frameData.occupiedBps : [];
    const eaCx = Number(ea.cx ?? ((poly[0][0] + poly[2][0]) * 0.5));
    const eaCy = Number(ea.cy ?? ((poly[0][1] + poly[2][1]) * 0.5));
    for (let i = 0; i < bps.length; i++) {
      const bp = bps[i];
      if (bp.isFa || bp.isReconOp || bp.isHide) continue;
      if (!bp.isCombatMan && bp.unitId !== "S10") continue;
      const plts = Array.isArray(bp.platoons) ? bp.platoons : [];
      for (let j = 0; j < plts.length; j++) {
        const p = plts[j];
        const d = Math.hypot(Number(p.cx) - eaCx, Number(p.cy) - eaCy);
        if (d <= 6200) {
          const ws = _weaponSpecForPlatoon(p, UNIT_BY_ID[bp.unitId]);
          shooters.push({ cx: Number(p.cx), cy: Number(p.cy), rangeM: Math.max(ws.rangeM, ws.secondaryRangeM || 0), azDeg: Number(p.az_deg ?? bp.azDeg ?? 250) });
        }
      }
    }

    const shooterSig = shooters.map((s) => `${Math.round(s.cx / 100)}:${Math.round(s.cy / 100)}`).join(",");
    const cacheKey = `${scKey}|${state.btgVariant || "MECH_APC_21"}|${shooters.length}|${shooterSig.slice(0, 120)}`;
    const cached = eaIntervisCache.get(cacheKey);
    if (cached) return cached;

    let minX = 1e9, maxX = -1e9, minY = 1e9, maxY = -1e9;
    for (let i = 0; i < poly.length; i++) {
      if (poly[i][0] < minX) minX = poly[i][0];
      if (poly[i][0] > maxX) maxX = poly[i][0];
      if (poly[i][1] < minY) minY = poly[i][1];
      if (poly[i][1] > maxY) maxY = poly[i][1];
    }
    const cellM = 200; // crisp 200m tactical grid (~120 cells inside a 3.5x2.5km EA -> <1.2ms once cached)
    const crossfireCells = [];
    const deadSpaceCells = [];
    let totalCells = 0;
    let maxOverlap = 0;

    for (let gx = minX + cellM * 0.5; gx < maxX; gx += cellM) {
      for (let gy = minY + cellM * 0.5; gy < maxY; gy += cellM) {
        if (!_pointInPoly(gx, gy, poly)) continue;
        totalCells += 1;
        let guns = 0;
        for (let k = 0; k < shooters.length; k++) {
          const sh = shooters[k];
          const d = Math.hypot(gx - sh.cx, gy - sh.cy);
          if (d > sh.rangeM) continue;
          const los = checkDemLos(sh.cx, sh.cy, gx, gy, 2.3, 2.0, 120);
          if (los.clear) guns += 1;
        }
        if (guns > maxOverlap) maxOverlap = guns;
        if (guns >= 3) crossfireCells.push([gx, gy, guns]);
        else if (guns === 0) deadSpaceCells.push([gx, gy, 0]);
      }
    }

    const res = {
      eaId: ea.id || "EA",
      eaLabel: ea.label || "EA",
      eaCx, eaCy, cellM, totalCells,
      shooterCount: shooters.length,
      maxOverlap,
      crossfireCells,
      deadSpaceCells,
      crossfirePct: totalCells > 0 ? Math.round((100 * crossfireCells.length) / totalCells) : 0,
      deadSpacePct: totalCells > 0 ? Math.round((100 * deadSpaceCells.length) / totalCells) : 0
    };
    eaIntervisCache.set(cacheKey, res);
    _trimCache(eaIntervisCache, 32);
    return res;
  }

  function _resolveTargetPlatoons(frameData, hoveredOrSelectedBp) {
    const out = [];
    if (hoveredOrSelectedBp && typeof hoveredOrSelectedBp === "object") {
      if (Array.isArray(hoveredOrSelectedBp.platoons) && hoveredOrSelectedBp.platoons.length) {
        return hoveredOrSelectedBp.platoons;
      }
      if (Number.isFinite(Number(hoveredOrSelectedBp.cx)) && Number.isFinite(Number(hoveredOrSelectedBp.cy))) {
        return [hoveredOrSelectedBp];
      }
    }
    const selPlt = state.selectedBpPltId || null;
    const selUnit = state.selectedBpUnitId || null;
    if (!selPlt && !selUnit) return out;
    const bps = (frameData && Array.isArray(frameData.occupiedBps)) ? frameData.occupiedBps : [];
    for (let i = 0; i < bps.length; i++) {
      const bp = bps[i];
      const plts = Array.isArray(bp.platoons) ? bp.platoons : [];
      if (selPlt) {
        for (let j = 0; j < plts.length; j++) {
          if (plts[j].plt_id === selPlt) return [plts[j]];
        }
      }
      if (selUnit && bp.unitId === selUnit) {
        return plts.length ? plts : [{ plt_id: bp.unitId, unitId: bp.unitId, cx: bp.cx, cy: bp.cy, az_deg: bp.azDeg, label: bp.short }];
      }
    }
    return out;
  }

  function drawDirectFireAndEaIntervisibility(c, frameData, hoveredOrSelectedBp) {
    const scKey = currentScenarioKey();
    const sPx = pxPerM();
    const zA = getSemanticZoomAlphas(cam.zoom);
    const result = { weaponFansDrawn: 0, eaIntervis: null, fans: [] };

    // 1. #022 (EA Crossfire >=3 guns) & #023 (EA Dead-Space 0-LOS)
    const showEa = Boolean(state.layers && (state.layers.s3Seams || (state.layers.platoonBps && state.layers.voaGraphics)));
    if (showEa && frameData && Array.isArray(frameData.occupiedBps) && frameData.occupiedBps.length > 0) {
      const eaIv = computeEaIntervisibility(scKey, frameData);
      result.eaIntervis = eaIv;
      if (c && eaIv && eaIv.shooterCount > 0) {
        const halfPx = eaIv.cellM * 0.48 * sPx;
        if (halfPx >= 1.5) {
          // Crossfire >=3 Platoons (crimson-amber kill pockets)
          c.save();
          for (let i = 0; i < eaIv.crossfireCells.length; i++) {
            const cell = eaIv.crossfireCells[i];
            const sp = worldToScreen(cell[0], cell[1]);
            const intensity = Math.min(0.36, 0.14 + (cell[2] - 2) * 0.05);
            c.fillStyle = `rgba(239, 68, 68, ${intensity.toFixed(3)})`;
            c.fillRect(sp[0] - halfPx, sp[1] - halfPx, halfPx * 2, halfPx * 2);
          }
          // Dead-Space 0-LOS Blind Pockets (emerald-teal covered floor)
          for (let i = 0; i < eaIv.deadSpaceCells.length; i++) {
            const cell = eaIv.deadSpaceCells[i];
            const sp = worldToScreen(cell[0], cell[1]);
            c.fillStyle = "rgba(16, 185, 129, 0.22)";
            c.fillRect(sp[0] - halfPx, sp[1] - halfPx, halfPx * 2, halfPx * 2);
            c.strokeStyle = "rgba(52, 211, 153, 0.55)";
            c.lineWidth = 0.8;
            c.strokeRect(sp[0] - halfPx, sp[1] - halfPx, halfPx * 2, halfPx * 2);
          }
          c.restore();

          if (cam.zoom >= 2.2) {
            const eaSp = worldToScreen(eaIv.eaCx, eaIv.eaCy);
            _drawBadge(
              c,
              eaSp[0],
              eaSp[1] + 20,
              `EA CROSSFIRE >=3: ${eaIv.crossfirePct}% · DEADSPACE: ${eaIv.deadSpacePct}%`,
              "rgba(15, 23, 42, 0.88)",
              "#f87171",
              "#fef2f2",
              Math.max(0.55, zA.coPillAlpha + zA.pltPillAlpha * 0.7)
            );
          }
        }
      }
    }

    // 2. #021 Hover/Selected Platoon LiDAR-Clipped Direct-Fire Weapon Fans (0 idle clutter!)
    const targetPlts = _resolveTargetPlatoons(frameData, hoveredOrSelectedBp);
    for (let i = 0; i < targetPlts.length; i++) {
      const fan = computePlatoonWeaponFan(targetPlts[i]);
      if (!fan) continue;
      result.weaponFansDrawn += 1;
      result.fans.push({
        pltId: fan.pltId,
        weapon: fan.spec.weapon,
        rangeM: fan.spec.rangeM,
        shadowPct: Math.round(fan.horizon.shadowFraction * 100),
        meanReachM: fan.horizon.meanReachM
      });
      if (c) {
        _drawHorizonPolygon(c, fan.horizon, fan.spec.fill, fan.spec.color, 1.8, null);
        // Draw range tick arcs (every 1000 m) inside sector
        const oS = worldToScreen(fan.horizon.ox, fan.horizon.oy);
        const startCanvas = -_azToMathRad(fan.azDeg - fan.spec.halfArcDeg);
        const endCanvas = -_azToMathRad(fan.azDeg + fan.spec.halfArcDeg);
        c.save();
        c.strokeStyle = fan.spec.color;
        c.globalAlpha = 0.45;
        c.lineWidth = 0.9;
        c.setLineDash([3, 3]);
        for (let r = 1000; r < fan.spec.rangeM; r += 1000) {
          c.beginPath();
          c.arc(oS[0], oS[1], r * sPx, startCanvas, endCanvas);
          c.stroke();
        }
        c.setLineDash([]);
        c.restore();

        const midR = _azToMathRad(fan.azDeg);
        const lblW = worldToScreen(
          fan.horizon.ox + Math.cos(midR) * Math.min(fan.horizon.meanReachM * 0.72, fan.spec.rangeM * 0.65),
          fan.horizon.oy + Math.sin(midR) * Math.min(fan.horizon.meanReachM * 0.72, fan.spec.rangeM * 0.65)
        );
        _drawBadge(
          c,
          lblW[0],
          lblW[1],
          `${fan.spec.weapon} (${(fan.spec.rangeM / 1000).toFixed(1)}k) · MASK ${Math.round(fan.horizon.shadowFraction * 100)}%`,
          "rgba(15, 23, 42, 0.92)",
          fan.spec.color,
          "#f8fafc",
          0.95
        );
      }
    }

    return result;
  }

  /* ==================== 7. #031 / #032 / #035 — FIRES KILL-CHAIN, KRASNOPOL & BM-21 SHEAVES ==================== */
  function getKillChainTelemetry(frameData) {
    const ewDegraded = _isEwSuppressed();
    const bdaPenalty = Number(state.bdaEch1 ?? 100) < 60 ? 2.5 : 0.0;
    const nominalMin = 3.5;
    const degradedMin = 11.5;
    const latencyMin = Number(((ewDegraded ? degradedMin : nominalMin) + bdaPenalty).toFixed(1));
    const status = ewDegraded ? "DEGRADED_C2" : "NOMINAL_RFC";
    const scKey = currentScenarioKey();
    const sc = SCENARIOS[scKey] || {};
    const dg = sc.defense_graphics || {};
    const gradSheafCount = (dg && dg.ea) ? 2 : 1;
    const krasnopolActive = !ewDegraded && Boolean(state.layers && (state.layers.faFans || state.layers.uasOrbits));

    return {
      latencyMin,
      nominalMin,
      degradedMin,
      deltaMin: Number((latencyMin - nominalMin).toFixed(1)),
      ewDegraded,
      status,
      color: ewDegraded ? "#22c55e" : "#ef4444",
      krasnopolActive,
      gradSheafCount,
      badgeText: ewDegraded
        ? `RFC KILL-CHAIN: ${latencyMin.toFixed(1)}m DEGRADED (+${(latencyMin - nominalMin).toFixed(1)}m Blue Survivability)`
        : `RFC KILL-CHAIN: ${latencyMin.toFixed(1)}m LIVE (Orlan-30 -> IFC -> 2S19M1)`
    };
  }

  function _getGradChokeBoxes(scKey) {
    const sc = SCENARIOS[scKey] || {};
    const dg = sc.defense_graphics || {};
    const corr = ecoaCorridorBase(scKey);
    const boxes = [];
    if (dg.ea && Number.isFinite(Number(dg.ea.cx))) {
      boxes.push({ id: "GRAD_EA", label: "BM-21 600×600m EA SHEAF", cx: Number(dg.ea.cx), cy: Number(dg.ea.cy), rotDeg: -18 });
    }
    const chokeTargets = corr === "ECOA2"
      ? [{ id: "GRAD_K4", label: "BM-21 600×600m K4 WHALE", cx: 545800, cy: 3898600, rotDeg: -22 }]
      : corr === "ECOA3"
      ? [{ id: "GRAD_K6", label: "BM-21 600×600m K6 GRANITE", cx: 546600, cy: 3917200, rotDeg: -32 }]
      : [{ id: "GRAD_K1", label: "BM-21 600×600m K1 RAZISH", cx: 543400, cy: 3909500, rotDeg: -20 }];
    for (let i = 0; i < chokeTargets.length; i++) {
      // Avoid duplicate if right on top of EA center
      if (boxes.length && Math.hypot(boxes[0].cx - chokeTargets[i].cx, boxes[0].cy - chokeTargets[i].cy) < 750) continue;
      boxes.push(chokeTargets[i]);
    }
    return boxes;
  }

  function drawFiresKillChainOverlays(c, frameData) {
    const kc = getKillChainTelemetry(frameData);
    const out = { telemetry: kc, gradSheavesDrawn: 0, krasnopolConesDrawn: 0 };
    if (!state.layers || (!state.layers.faFans && !state.layers.uasOrbits)) return out;
    const scKey = currentScenarioKey();
    const sPx = pxPerM();
    const zA = getSemanticZoomAlphas(cam.zoom);

    // A. #035 — BM-21 Grad 600m x 600m Pre-Registered Choke Saturation Sheaves
    if (state.layers.faFans) {
      const sheaves = _getGradChokeBoxes(scKey);
      for (let i = 0; i < sheaves.length; i++) {
        const sh = sheaves[i];
        out.gradSheavesDrawn += 1;
        if (c) {
          const sp = worldToScreen(sh.cx, sh.cy);
          const sidePx = 600.0 * sPx;
          c.save();
          c.translate(sp[0], sp[1]);
          c.rotate(-sh.rotDeg * DEG2RAD);
          c.fillStyle = "rgba(249, 115, 22, 0.14)";
          c.fillRect(-sidePx * 0.5, -sidePx * 0.5, sidePx, sidePx);
          c.strokeStyle = "#f97316";
          c.lineWidth = 1.45;
          c.setLineDash([5, 3]);
          c.strokeRect(-sidePx * 0.5, -sidePx * 0.5, sidePx, sidePx);
          c.setLineDash([]);
          // Crosshatch saturation grid (3x3 rocket impact cells)
          c.strokeStyle = "rgba(251, 146, 60, 0.42)";
          c.lineWidth = 0.8;
          c.beginPath();
          for (let g = -1; g <= 1; g += 2) {
            const o = (sidePx / 6) * g;
            c.moveTo(o, -sidePx * 0.5); c.lineTo(o, sidePx * 0.5);
            c.moveTo(-sidePx * 0.5, o); c.lineTo(sidePx * 0.5, o);
          }
          c.stroke();
          c.restore();
          _drawBadge(
            c,
            sp[0],
            sp[1] - Math.max(12, sidePx * 0.5 + 8),
            sh.label,
            "rgba(124, 45, 18, 0.90)",
            "#fb923c",
            "#ffedd5",
            Math.max(0.55, zA.coPillAlpha + zA.pltPillAlpha * 0.7)
          );
        }
      }
    }

    // B. #032 — Orlan-30 Krasnopol Laser-Designation Cones
    if (kc.krasnopolActive) {
      const orbits = Array.isArray(INTEL.uas_orbits) ? INTEL.uas_orbits : [];
      const sc = SCENARIOS[scKey] || {};
      const ea = (sc.defense_graphics && sc.defense_graphics.ea) || null;
      const tgtX = (state.opPins && state.opPins.length) ? Number(state.opPins[0].x) : (ea ? Number(ea.cx) : 542000);
      const tgtY = (state.opPins && state.opPins.length) ? Number(state.opPins[0].y) : (ea ? Number(ea.cy) : 3909500);

      for (let i = 0; i < orbits.length; i++) {
        const orb = orbits[i];
        if (String(orb.faction || "").toUpperCase() === "BLUE") continue;
        if (/LEER/i.test(String(orb.id || orb.platform || ""))) continue;
        const pos = _evalOrbitPos(orb, state.currentT);
        const dist = Math.hypot(tgtX - pos[0], tgtY - pos[1]);
        if (dist > 14000 && orbits.length > 1) continue;
        const los = checkDemLos(pos[0], pos[1], tgtX, tgtY, 1200.0, 2.0, 140);
        out.krasnopolConesDrawn += 1;
        if (c) {
          const p0 = worldToScreen(pos[0], pos[1]);
          const p1 = worldToScreen(tgtX, tgtY);
          const dx = p1[0] - p0[0], dy = p1[1] - p0[1];
          const len = Math.hypot(dx, dy) || 1;
          const nx = -dy / len, ny = dx / len;
          const halfSpread = Math.min(22, Math.max(7, len * 0.12));
          c.save();
          c.beginPath();
          c.moveTo(p0[0], p0[1]);
          c.lineTo(p1[0] + nx * halfSpread, p1[1] + ny * halfSpread);
          c.lineTo(p1[0] - nx * halfSpread, p1[1] - ny * halfSpread);
          c.closePath();
          c.fillStyle = los.clear ? "rgba(250, 204, 21, 0.16)" : "rgba(148, 163, 184, 0.10)";
          c.fill();
          c.strokeStyle = los.clear ? "#facc15" : "#94a3b8";
          c.lineWidth = 1.25;
          if (!los.clear) c.setLineDash([4, 4]);
          c.stroke();
          c.setLineDash([]);
          // Target laser spot reticle
          c.beginPath();
          c.arc(p1[0], p1[1], 6, 0, TWO_PI);
          c.strokeStyle = los.clear ? "#facc15" : "#94a3b8";
          c.lineWidth = 1.4;
          c.stroke();
          c.restore();
          _drawBadge(
            c,
            p1[0],
            p1[1] + 14,
            los.clear ? `KRASNOPOL LASER · ${kc.latencyMin.toFixed(1)}m RFC` : "KRASNOPOL LASER MASKED",
            "rgba(66, 32, 6, 0.90)",
            "#facc15",
            "#fef9c3",
            Math.max(0.55, zA.coPillAlpha + zA.pltPillAlpha * 0.7)
          );
        }
        break; // primary designating Orlan-30 per frame
      }
    }

    return out;
  }

  /* ==================== 8. #033 / #057 — ZOOPARK-1M HORIZON & C2 FAILOVER RE-ROUTING ==================== */
  function computeZooparkHorizon(ox, oy, azDeg = 255, maxRangeM = 20000.0) {
    const key = `${Math.round(ox / 150)}|${Math.round(oy / 150)}|${Math.round(azDeg)}|${Math.round(maxRangeM)}`;
    const cached = zooparkCache.get(key);
    if (cached) return cached;

    // Minimum-quadrant-elevation trajectory visibility (180m AGL low-angle 155mm/120mm early-arc crest)
    const hz = computePolarDemHorizon(ox, oy, maxRangeM, 4.0, 180.0, {
      nSpokes: 37,
      nSteps: 40,
      startAzDeg: azDeg - 45,
      endAzDeg: azDeg + 45,
      quantM: 150
    });
    zooparkCache.set(key, hz);
    _trimCache(zooparkCache, 64);
    return hz;
  }

  function drawC2AndZooparkHorizon(c, frameData) {
    const out = { zooparkDrawn: false, zooparkShadowPct: 0, failoverActive: false };
    if (!state.layers || !state.layers.c2Radars) return out;
    const scKey = currentScenarioKey();
    const sPx = pxPerM();
    const zA = getSemanticZoomAlphas(cam.zoom);
    const c2Nodes = _getScenarioC2Nodes(scKey, frameData);

    // A. #033 — Zoopark-1M Counter-Battery Minimum-Quadrant DEM Horizon
    const zoo = c2Nodes.ZOOPARK_1M_CBR || null;
    const s18c = _serialCentroid(frameData, "S18");
    const zx = zoo ? zoo.x : (s18c ? s18c[0] : null);
    const zy = zoo ? zoo.y : (s18c ? s18c[1] : null);
    const zAz = zoo ? Number(zoo.az_deg || 255) : 255;

    if (zx !== null && zy !== null) {
      const hz = computeZooparkHorizon(zx, zy, zAz, 20000.0);
      out.zooparkDrawn = true;
      out.zooparkShadowPct = Math.round(hz.shadowFraction * 100);
      if (c) {
        _drawHorizonPolygon(c, hz, "rgba(14, 165, 233, 0.085)", "#38bdf8", 1.5, [6, 4]);
        if (hz.shadowFraction > 0.04) {
          _drawShadowWedges(c, hz, sPx, "rgba(16, 185, 129, 0.14)", 37);
        }
        const sp = worldToScreen(zx, zy);
        _drawBadge(
          c,
          sp[0],
          sp[1] - 18,
          `ZOOPARK-1M CBR · BLUE MASKED ${out.zooparkShadowPct}%`,
          "rgba(12, 74, 110, 0.90)",
          "#38bdf8",
          "#e0f2fe",
          Math.max(0.55, zA.bnMacroAlpha + zA.coPillAlpha * 0.7)
        );
      }
    }

    // B. #057 — C2 Tether Failover Re-Routing (Fwd CP -> Main TOC dashed failover when killEw21 active)
    const failover = Boolean(state.killEw21 || Number(state.bdaEch1 ?? 100) < 60);
    out.failoverActive = failover;
    const fwdCp = c2Nodes.BDE_FWD_CP || null;
    const mainToc = c2Nodes.BDE_MAIN_TOC_IFC || null;
    const orlanGcs = c2Nodes.ORLAN_GCS_LEER3 || null;

    if (failover && fwdCp && mainToc && c) {
      const pFwd = worldToScreen(fwdCp.x, fwdCp.y);
      const pToc = worldToScreen(mainToc.x, mainToc.y);
      const mx = (pFwd[0] + pToc[0]) * 0.5;
      const my = (pFwd[1] + pToc[1]) * 0.5 - 26;
      c.save();
      // Dashed amber curved failover link from Fwd CP directly back to Main TOC
      c.beginPath();
      c.moveTo(pFwd[0], pFwd[1]);
      c.quadraticCurveTo(mx, my, pToc[0], pToc[1]);
      c.strokeStyle = "#f59e0b";
      c.lineWidth = 2.2;
      c.setLineDash([7, 5]);
      c.stroke();
      c.setLineDash([]);

      // Strike-through suppressed Leer-3 / Orlan GCS relay link
      if (orlanGcs) {
        const pGcs = worldToScreen(orlanGcs.x, orlanGcs.y);
        c.beginPath();
        c.moveTo(pGcs[0] - 8, pGcs[1] - 8); c.lineTo(pGcs[0] + 8, pGcs[1] + 8);
        c.moveTo(pGcs[0] + 8, pGcs[1] - 8); c.lineTo(pGcs[0] - 8, pGcs[1] + 8);
        c.strokeStyle = "#ef4444";
        c.lineWidth = 2.2;
        c.stroke();
      }
      c.restore();

      _drawBadge(
        c,
        mx,
        my - 4,
        "C2 FAILOVER -> MAIN TOC (+8.0m LAG)",
        "rgba(120, 53, 15, 0.92)",
        "#f59e0b",
        "#fef3c7",
        0.95
      );
    }

    return out;
  }

  /* ==================== 9. #061 / #065 — OBSTACLE INTENT TAGS & UMZ RESEAL PROGRESS ==================== */
  function _classifyObstacleIntent(obs, frontageM) {
    const kind = String(obs.kind || "").toUpperCase();
    const lbl = String(obs.label || "").toUpperCase();
    if (kind === "TURNING_UMZ" || /TURN|UMZ/.test(lbl)) {
      return { intent: "TURN", doctrinalM: 500, tag: `TURN ${Math.max(500, Math.round(frontageM))}m (UMZ)` };
    }
    if (/BLOCK/.test(lbl) || frontageM >= 800) {
      return { intent: "BLOCK", doctrinalM: 800, tag: `BLOCK ${Math.round(frontageM)}m+` };
    }
    if (/FIX|BAIT/.test(lbl) || frontageM >= 400) {
      return { intent: "FIX", doctrinalM: 400, tag: `FIX ${Math.round(frontageM)}m` };
    }
    return { intent: "DISRUPT", doctrinalM: 250, tag: `DISRUPT ${Math.round(frontageM)}m` };
  }

  function evaluateObstacleOverwatch(scKey, frameData) {
    const sc = SCENARIOS[scKey] || {};
    const dg = sc.defense_graphics || {};
    const obsList = Array.isArray(dg.obstacles) ? dg.obstacles : [];
    const bps = (frameData && Array.isArray(frameData.occupiedBps)) ? frameData.occupiedBps : [];
    const bdaOk = Number(state.bdaEch1 ?? 100) >= 40;
    const tNow = Number(state.currentT ?? 60);
    const tContact = Number(sc.t_contact_est_min ?? 240);

    const out = [];
    for (let i = 0; i < obsList.length; i++) {
      const obs = obsList[i];
      const pts = Array.isArray(obs.pts_xy) ? obs.pts_xy : [];
      if (pts.length < 2) continue;
      let lenM = 0;
      for (let k = 0; k < pts.length - 1; k++) {
        lenM += Math.hypot(pts[k + 1][0] - pts[k][0], pts[k + 1][1] - pts[k][1]);
      }
      const midX = (Number(pts[0][0]) + Number(pts[pts.length - 1][0])) * 0.5;
      const midY = (Number(pts[0][1]) + Number(pts[pts.length - 1][1])) * 0.5;
      const cls = _classifyObstacleIntent(obs, lenM);

      // Check direct-fire overwatch from settled OPFOR combat/AT platoons within 3.2 km
      let overwatchVerified = false;
      let overwatchUnit = null;
      const cacheKey = `${scKey}|${obs.id || i}|${bps.length}|${bdaOk ? 1 : 0}`;
      const cachedOw = obstacleCache.get(cacheKey);
      if (cachedOw) {
        overwatchVerified = cachedOw.overwatchVerified;
        overwatchUnit = cachedOw.overwatchUnit;
      } else if (bdaOk) {
        for (let bi = 0; bi < bps.length && !overwatchVerified; bi++) {
          const bp = bps[bi];
          if (bp.isFa || bp.isReconOp || bp.isHide) continue;
          const plts = Array.isArray(bp.platoons) ? bp.platoons : [{ cx: bp.cx, cy: bp.cy }];
          for (let pi = 0; pi < plts.length; pi++) {
            const d = Math.hypot(Number(plts[pi].cx) - midX, Number(plts[pi].cy) - midY);
            if (d <= 3500) {
              const los = checkDemLos(Number(plts[pi].cx), Number(plts[pi].cy), midX, midY, 2.3, 1.8, 120);
              if (los.clear) {
                overwatchVerified = true;
                overwatchUnit = bp.short || bp.unitId;
                break;
              }
            }
          }
        }
        obstacleCache.set(cacheKey, { overwatchVerified, overwatchUnit });
        _trimCache(obstacleCache, 64);
      }

      // #065 UMZ Scatterable-Mine Reseal progress (0.0 -> 1.0 over 24 min window anchored on Engr arrival)
      const isUmz = String(obs.kind || "").toUpperCase() === "TURNING_UMZ" || /UMZ/i.test(String(obs.label || ""));
      let resealProgress = 1.0;
      if (isUmz) {
        const tStart = Math.max(0, tContact - 12.0 + i * 8.0);
        const durMin = 24.0;
        resealProgress = Math.max(0.0, Math.min(1.0, (tNow - tStart) / durMin));
      }

      out.push({
        id: obs.id || `OBS_${i + 1}`,
        kind: obs.kind || "MINE_BELT",
        pts,
        midX,
        midY,
        frontageM: Math.round(lenM),
        intent: cls.intent,
        tag: cls.tag,
        overwatchVerified,
        overwatchUnit,
        isUmz,
        resealProgress: Number(resealProgress.toFixed(3))
      });
    }
    return out;
  }

  function drawObstacleIntentAndUmzReseal(c, frameData) {
    const out = { count: 0, umzActiveCount: 0, obstacles: [] };
    if (!state.layers || !state.layers.voaGraphics) return out;
    const scKey = currentScenarioKey();
    const zA = getSemanticZoomAlphas(cam.zoom);
    const items = evaluateObstacleOverwatch(scKey, frameData);
    out.obstacles = items;
    out.count = items.length;

    for (let i = 0; i < items.length; i++) {
      const ob = items[i];
      if (ob.isUmz) out.umzActiveCount += 1;
      if (!c) continue;

      const p0 = worldToScreen(ob.pts[0][0], ob.pts[0][1]);
      const p1 = worldToScreen(ob.pts[ob.pts.length - 1][0], ob.pts[ob.pts.length - 1][1]);
      const midS = worldToScreen(ob.midX, ob.midY);

      if (ob.isUmz) {
        const prog = ob.resealProgress;
        const hx = p0[0] + (p1[0] - p0[0]) * prog;
        const hy = p0[1] + (p1[1] - p0[1]) * prog;
        c.save();
        // Unlaid planned portion (faint dashed)
        if (prog < 1.0) {
          c.beginPath();
          c.moveTo(hx, hy); c.lineTo(p1[0], p1[1]);
          c.strokeStyle = "rgba(16, 185, 129, 0.35)";
          c.lineWidth = 2.0;
          c.setLineDash([4, 5]);
          c.stroke();
          c.setLineDash([]);
        }
        // Active laid UMZ mine strip (solid emerald)
        if (prog > 0.02) {
          c.beginPath();
          c.moveTo(p0[0], p0[1]); c.lineTo(hx, hy);
          c.strokeStyle = "#10b981";
          c.lineWidth = 3.2;
          c.stroke();
          // Pulsing dispenser head while actively laying
          if (prog < 0.99) {
            c.beginPath();
            c.arc(hx, hy, 5.5, 0, TWO_PI);
            c.fillStyle = "#34d399";
            c.fill();
            c.strokeStyle = "#064e3b";
            c.lineWidth = 1.4;
            c.stroke();
          }
        }
        c.restore();
      }

      const owTag = ob.overwatchVerified ? "OW ✓" : "NO OW";
      const umzPct = ob.isUmz ? ` · UMZ ${Math.round(ob.resealProgress * 100)}%` : "";
      _drawBadge(
        c,
        midS[0],
        midS[1] - 12,
        `${ob.tag} · ${owTag}${umzPct}`,
        ob.overwatchVerified ? "rgba(6, 78, 59, 0.90)" : "rgba(127, 29, 29, 0.90)",
        ob.overwatchVerified ? "#34d399" : "#f87171",
        ob.overwatchVerified ? "#d1fae5" : "#fee2e2",
        Math.max(0.55, zA.coPillAlpha + zA.pltPillAlpha * 0.8)
      );
    }

    return out;
  }

  /* ==================== 10. OPTIONAL 1-LINE PRESET BAR UI HELPER ==================== */
  function mountRolePresetBar(containerEl) {
    if (!containerEl || typeof containerEl.innerHTML === "undefined") return false;
    const html = ROLE_PRESET_ORDER.map((id) => {
      const p = ROLE_PRESETS[id];
      const active = state.activeRolePreset === id ? " active" : "";
      return `<button type="button" class="step2-preset-btn${active}" data-preset="${p.id}" title="${cleanDisplay(p.desc)}">${cleanDisplay(p.label)}</button>`;
    }).join("");
    containerEl.innerHTML = `<div class="step2-preset-bar" style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:6px;">${html}</div>`;
    if (typeof containerEl.addEventListener === "function") {
      containerEl.addEventListener("click", (ev) => {
        const btn = ev && ev.target && typeof ev.target.closest === "function" ? ev.target.closest("[data-preset]") : null;
        if (!btn) return;
        applyRolePreset(btn.getAttribute("data-preset"));
      });
    }
    return true;
  }

  return {
    version: "step2_v24",
    ROLE_PRESETS,
    ROLE_PRESET_ORDER,
    applyRolePreset,
    getActiveRolePreset,
    getSemanticZoomAlphas,
    computePolarDemHorizon,
    drawDemAdaEwEnvelopes,
    computeOrlanFootprint,
    drawOrlanGroundFootprints,
    computePlatoonWeaponFan,
    computeEaIntervisibility,
    drawDirectFireAndEaIntervisibility,
    getKillChainTelemetry,
    drawFiresKillChainOverlays,
    computeZooparkHorizon,
    drawC2AndZooparkHorizon,
    evaluateObstacleOverwatch,
    drawObstacleIntentAndUmzReseal,
    mountRolePresetBar,
    clearCaches,
    getCacheStats
  };
};
"""


def get_step2_dem_envelopes_js() -> str:
    """Return zero-CDN ES6 JS defining `window.__createStep2DemEnvelopes(ctx)`."""
    return _STEP2_DEM_ENVELOPES_JS
