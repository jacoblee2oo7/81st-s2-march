"""Step 3 Workbench Extension: 81st MBCT (ISV) S2/S3 Edge, MFRC TLS-BCT DF Triangulation,
Paired Sentinel Blink-Mode Scheduler, Mojave Solar/Thermal Crossover, & Fog-of-War.

Strictly zero-CDN ES6 browser module returned via ``get_step3_isv_s2_edge_js()``.
Defines ``window.__createStep3IsvS2Edge = function(ctx) { ... return api; };``

Covers Roadmap Items:
  - #011 81st MBCT (ISV) vs OPFOR Mobility Advantage Delta (18°-26° rocky benches)
  - #012 Incised-Wadi (>1.5m) Defilade Infiltration Network
  - #015 ATGM Tripod Crag-Perch Locator (<=750m of corridors, >=3.5km LOS)
  - #025 Mojave Solar Glare, BMNT/EENT & Thermal Crossover Clock
  - #043 ZALA / Lancet-3 Loitering Hunter-Killer Patrol Boxes
  - #046 Blue Puma / Ghost-X 100m AGL Safe Low-Altitude ISR Corridors
  - #051 81st MFRC TLS-BCT Dismounted 3-Team DF Triangulation (LOB vs CEP Cross-Fix)
  - #053 OPFOR Emitter Duty-Cycle & RF Vulnerability Windows
  - #062 Unguarded Obstacle Seam / Dead-Minefield Finder
  - #073 OPFOR 1E Offensive Culmination & Combat-Power Burn Gauge
  - #081 Paired AN/MPQ-64 Sentinel Blink-Mode Duty-Cycle Scheduler
  - #082 1-Click MFRC Forward Screen + TLS-BCT Laydown Preset
  - #093 S2 "Fog-of-War" Collection View vs Ground Truth Classifier
  - #094 Arrival-Time Isochrone Contours (H+1 .. H+6)
"""

from __future__ import annotations

_STEP3_JS = r"""
window.__createStep3IsvS2Edge = function(ctx) {
  "use strict";

  const C = ctx || {};
  const DATA = C.DATA || {};
  const INTEL = C.INTEL || {};
  const TG = C.TG || null;
  const AXES = C.AXES || {};
  const SCENARIOS = C.SCENARIOS || {};
  const RED_PAAS = Array.isArray(C.RED_PAAS) ? C.RED_PAAS : [];
  const state = C.state || {};
  const cam = C.cam || { zoom: 1.0, cx: 545000, cy: 3910000 };
  const MIN_T = Number.isFinite(Number(C.MIN_T)) ? Number(C.MIN_T) : -120;
  const MAX_T = Number.isFinite(Number(C.MAX_T)) ? Number(C.MAX_T) : 480;
  const XMIN = Number.isFinite(Number(C.XMIN)) ? Number(C.XMIN) : 526000;
  const XMAX = Number.isFinite(Number(C.XMAX)) ? Number(C.XMAX) : 563000;
  const YMIN = Number.isFinite(Number(C.YMIN)) ? Number(C.YMIN) : 3892000;
  const YMAX = Number.isFinite(Number(C.YMAX)) ? Number(C.YMAX) : 3935000;

  const sampleTerrain = typeof C.sampleTerrain === "function"
    ? C.sampleTerrain
    : (() => ({ elevM: 760, slopeDeg: 4.0, surfIdx: 1, surfLabel: "Desert Pavement", distMsrM: 1200, valid: false }));

  const checkDemLos = typeof C.checkDemLos === "function"
    ? C.checkDemLos
    : ((x0, y0, x1, y1) => ({ clear: true, blockDistKm: null, distKm: Math.hypot(x1 - x0, y1 - y0) / 1000, elev0: 760, elev1: 760 }));

  const sampleAxisAtS = typeof C.sampleAxisAtS === "function" ? C.sampleAxisAtS : null;
  const pxPerM = typeof C.pxPerM === "function" ? C.pxPerM : (() => 0.03);
  const worldToScreen = typeof C.worldToScreen === "function" ? C.worldToScreen : ((x, y) => [x, y]);
  const utmToMgrs8 = typeof C.utmToMgrs8 === "function"
    ? C.utmToMgrs8
    : ((x, y) => `11S NV ${String(Math.floor(((Math.round(x) % 100000) + 100000) % 100000 / 10)).padStart(4, "0")} ${String(Math.floor(((Math.round(y) % 100000) + 100000) % 100000 / 10)).padStart(4, "0")}`);
  const fmtClock = typeof C.fmtClock === "function"
    ? C.fmtClock
    : ((t) => {
        const m = Math.round(Number(t || 0));
        const s = m < 0 ? "-" : "+";
        const a = Math.abs(m);
        return `H${s}${Math.floor(a / 60)}:${String(a % 60).padStart(2, "0")}`;
      });
  const cleanDisplay = typeof C.cleanDisplay === "function" ? C.cleanDisplay : ((s) => String(s == null ? "" : s));
  const currentScenarioKey = typeof C.currentScenarioKey === "function"
    ? C.currentScenarioKey
    : (() => String(state.scenarioKey || Object.keys(SCENARIOS)[0] || "OPORD_ECOA1"));
  const ecoaCorridorBase = typeof C.ecoaCorridorBase === "function"
    ? C.ecoaCorridorBase
    : ((ec) => {
        const s = String(ec || "ECOA1").toUpperCase();
        if (s.indexOf("ECOA3") >= 0 || s.indexOf("GRANITE") >= 0) return "ECOA3";
        if (s.indexOf("ECOA2") >= 0 || s.indexOf("WHALE") >= 0) return "ECOA2";
        return "ECOA1";
      });
  const ecoaPosture = typeof C.ecoaPosture === "function"
    ? C.ecoaPosture
    : ((ec) => {
        const s = String(ec || "").toUpperCase();
        if (s.indexOf("_DISP") >= 0) return "DISPERSED_ATK";
        if (s.indexOf("_INT") >= 0) return "INTEGRATED_ATK";
        if (s.indexOf("_MOB") >= 0) return "MOBILE";
        return "AREA";
      });
  const triggerRenderAll = () => { if (typeof C.renderAll === "function") C.renderAll(); };
  const triggerRenderFrame = () => { if (typeof C.renderFrame === "function") C.renderFrame(); };
  const toast = (msg) => { if (typeof C.showToast === "function") C.showToast(msg); };

  // ==================== STEP 3 MODULE STATE ====================
  const step3State = {
    fogOfWarOn: Boolean(state.fogOfWarOn),
    isvEdgeOn: Boolean(state.isvEdgeOn),
    arrivalIsochronesOn: Boolean(state.arrivalIsochronesOn),
    mfrcTlsActive: false,
    mfrcCorridorKey: null,
    mfrcTeams: [],
    sentinelContinuousMode: false,
    sentinelContinuousMinOverride: null
  };

  // Internal caches for <1.5 ms/frame 60-FPS performance
  let _isvAdvCache = null;
  let _isvBenchCanvas = null;
  const _isoCache = new Map();
  const _suasCache = new Map();
  let _fowCacheKey = "";
  let _fowCacheVal = null;
  let _tlsCacheKey = "";
  let _tlsCacheVal = null;

  // Deterministic math helpers
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function angDiffDeg(a, b) {
    const d = (((a - b) % 360) + 540) % 360 - 180;
    return Math.abs(d);
  }
  function bearingDeg(x0, y0, x1, y1) {
    return ((Math.atan2(x1 - x0, y1 - y0) * 180.0) / Math.PI + 360.0) % 360.0;
  }
  function detNoise(seedStr, stepNum) {
    let h = 2166136261;
    const s = String(seedStr || "") + "|" + String(stepNum || 0);
    for (let i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    // Map to [-1, 1]
    return ((h >>> 0) / 2147483647.5) - 1.0;
  }
  function getActiveScenarioObj(scKeyOpt) {
    const k = scKeyOpt || currentScenarioKey();
    return SCENARIOS[k] || SCENARIOS[Object.keys(SCENARIOS)[0]] || {};
  }
  function getSentinelBenches() {
    const meta = (DATA && DATA.c2_sensor_network_meta) || (INTEL && INTEL.c2_sensor_network_meta) || {};
    if (Array.isArray(meta.blue_sentinel_benches) && meta.blue_sentinel_benches.length >= 2) {
      return meta.blue_sentinel_benches;
    }
    return [
      {
        id: "BLUE_SENTINEL_PIONEER",
        label: "Pioneer / Drinkwater S Rim",
        short: "Sentinel NW (Pioneer)",
        xy: [531500.0, 3911500.0],
        mgrs: "11S NV 3150 1150",
        elev_m: 850.3,
        orlan10_detect_km: 30.0,
        low_alt_detect_km: 15.0,
        az_deg: 95,
        fan_half_deg: 65,
        blink_pair_id: "BLUE_SENTINEL_LANGFORD"
      },
      {
        id: "BLUE_SENTINEL_LANGFORD",
        label: "Langford / RUBA N Shoulder",
        short: "Sentinel S (Langford)",
        xy: [543000.0, 3894500.0],
        mgrs: "11S NU 4300 9450",
        elev_m: 566.9,
        orlan10_detect_km: 30.0,
        low_alt_detect_km: 15.0,
        az_deg: 35,
        fan_half_deg: 65,
        blink_pair_id: "BLUE_SENTINEL_PIONEER"
      }
    ];
  }

  // ==================== 1. #011 ISV MOBILITY DELTA + #012 INCISED WADIS + #015 ATGM CRAG PERCHES ====================
  function computeIsvTerrainAdvantage() {
    if (_isvAdvCache) return _isvAdvCache;
    const empty = {
      computed: false,
      benchCellCount: 0,
      benchAreaKm2: 0,
      benchSamples: [],
      wadiCellCount: 0,
      wadiPaths: [],
      atgmPerches: []
    };
    if (!TG || !TG.elev || !TG.nx || !TG.ny) {
      _isvAdvCache = empty;
      return empty;
    }

    const nx = TG.nx, ny = TG.ny;
    const cellM = Number(TG.cellM || 100);
    const xmin = Number(TG.xmin ?? XMIN), xmax = Number(TG.xmax ?? XMAX);
    const ymin = Number(TG.ymin ?? YMIN), ymax = Number(TG.ymax ?? YMAX);
    const dxCell = (xmax - xmin) / Math.max(1, nx - 1);
    const dyCell = (ymax - ymin) / Math.max(1, ny - 1);
    const elev = TG.elev;
    const slope = TG.slope || null;
    const surf = TG.surf || null;
    const distMsr = TG.distMsrM || null;

    const benchMask = new Uint8Array(nx * ny);
    const wadiMask = new Uint8Array(nx * ny);
    const benchSamples = [];
    const perchCandidates = [];
    let benchCellCount = 0;
    let wadiCellCount = 0;

    // Single fast pass over TG (north-up: iy=0 is ymax)
    for (let iy = 2; iy < ny - 2; iy++) {
      const wy = ymax - iy * dyCell;
      const rowOff = iy * nx;
      for (let ix = 2; ix < nx - 2; ix++) {
        const idx = rowOff + ix;
        const z = elev[idx];
        const sIdx = surf ? surf[idx] : 1;
        let slp = 0;
        if (slope) {
          slp = slope[idx];
        } else {
          const dzdx = (elev[idx + 1] - elev[idx - 1]) / (2 * dxCell);
          const dzdy = (elev[idx - nx] - elev[idx + nx]) / (2 * dyCell);
          slp = (Math.atan(Math.hypot(dzdx, dzdy)) * 180.0) / Math.PI;
        }
        const dMsr = distMsr ? distMsr[idx] : 600;
        const wx = xmin + ix * dxCell;

        // #011 ISV / Dismount Javelin GO (18°-26° rocky benches) vs OPFOR BTR-80A <=18° NO-GO
        if (slp >= 18.0 && slp <= 26.0 && sIdx !== 5) {
          benchMask[idx] = 1;
          benchCellCount += 1;
          if ((ix % 3 === 0 && iy % 3 === 0) || benchSamples.length < 24) {
            benchSamples.push({ x: Math.round(wx), y: Math.round(wy), slopeDeg: Math.round(slp * 10) / 10, elevM: Math.round(z) });
          }
        }

        // #012 Incised-Wadi (>1.5m) defilade infiltration cells
        const nAvg = 0.25 * (elev[idx - 1] + elev[idx + 1] + elev[idx - nx] + elev[idx + nx]);
        const concavityM = nAvg - z;
        const isWadi = (sIdx !== 6 && slp <= 18.5 && (sIdx === 3 || concavityM >= 1.5));
        if (isWadi) {
          wadiMask[idx] = 1;
          wadiCellCount += 1;
        }

        // #015 ATGM Tripod Crag-Perch candidates: rocky high-prominence spurs within 750m of corridors
        if (slp >= 12.0 && slp <= 26.0 && sIdx !== 5 && dMsr <= 750) {
          const r2 = 2;
          const ringAvg = 0.25 * (
            elev[(iy - r2) * nx + ix] + elev[(iy + r2) * nx + ix] +
            elev[rowOff + (ix - r2)] + elev[rowOff + (ix + r2)]
          );
          const promM = z - ringAvg;
          if (promM >= 10.0) {
            const bldBoost = sIdx === 4 ? 8.0 : 0.0;
            perchCandidates.push({
              x: wx, y: wy, elevM: z, slopeDeg: slp, prominenceM: promM, distMsrM: dMsr,
              score: promM * 1.6 + bldBoost + Math.min(20, (26.0 - Math.abs(slp - 19.5))) - dMsr * 0.012
            });
          }
        }
      }
    }

    // Extract clean continuous wadi polylines (#012) via greedy chain trace on stride-2 grid
    const wadiVisited = new Uint8Array(nx * ny);
    const wadiPaths = [];
    const dirs = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1]];
    for (let iy = 2; iy < ny - 2; iy += 2) {
      for (let ix = 2; ix < nx - 2; ix += 2) {
        const startIdx = iy * nx + ix;
        if (!wadiMask[startIdx] || wadiVisited[startIdx]) continue;
        const pts = [];
        let cx = ix, cy = iy;
        for (let step = 0; step < 36; step++) {
          const ci = cy * nx + cx;
          wadiVisited[ci] = 1;
          pts.push([Math.round(xmin + cx * dxCell), Math.round(ymax - cy * dyCell)]);
          let bestNext = null;
          let bestElev = 1e9;
          for (let di = 0; di < dirs.length; di++) {
            const nx2 = cx + dirs[di][0], ny2 = cy + dirs[di][1];
            if (nx2 < 2 || nx2 >= nx - 2 || ny2 < 2 || ny2 >= ny - 2) continue;
            const ni = ny2 * nx + nx2;
            if (!wadiMask[ni] || wadiVisited[ni]) continue;
            if (elev[ni] < bestElev) { bestElev = elev[ni]; bestNext = [nx2, ny2]; }
          }
          if (!bestNext) break;
          cx = bestNext[0]; cy = bestNext[1];
        }
        if (pts.length >= 4) {
          wadiPaths.push({
            id: `WADI_${wadiPaths.length + 1}`,
            ptsXY: pts,
            lengthM: Math.round((pts.length - 1) * cellM * 1.15)
          });
          if (wadiPaths.length >= 65) break;
        }
      }
      if (wadiPaths.length >= 65) break;
    }

    // Validate top ATGM Tripod Crag Perches (#015) with >= 3.5 km unobstructed LOS!
    perchCandidates.sort((a, b) => b.score - a.score);
    const atgmPerches = [];
    const testAzList = [0, 45, 90, 135, 180, 225, 270, 315];
    const maxCandidatesToScan = Math.min(perchCandidates.length, 240);
    for (let ci = 0; ci < maxCandidatesToScan && atgmPerches.length < 14; ci++) {
      const cand = perchCandidates[ci];
      let tooClose = false;
      for (let pi = 0; pi < atgmPerches.length; pi++) {
        if (Math.hypot(cand.x - atgmPerches[pi].x, cand.y - atgmPerches[pi].y) < 1100) {
          tooClose = true;
          break;
        }
      }
      if (tooClose) continue;
      let bestLosKm = 0;
      let bestAz = 0;
      for (let ai = 0; ai < testAzList.length; ai++) {
        const az = testAzList[ai];
        const rad = ((90.0 - az) * Math.PI) / 180.0;
        const tx = clamp(cand.x + Math.cos(rad) * 4000, xmin + 200, xmax - 200);
        const ty = clamp(cand.y + Math.sin(rad) * 4000, ymin + 200, ymax - 200);
        const los = checkDemLos(cand.x, cand.y, tx, ty, 1.8, 2.5, 180);
        const clearKm = los.clear ? los.distKm : Number(los.blockDistKm || 0);
        if (clearKm > bestLosKm) {
          bestLosKm = clearKm;
          bestAz = az;
        }
      }
      if (bestLosKm >= 3.5) {
        atgmPerches.push({
          id: `CRAG_PERCH_${atgmPerches.length + 1}`,
          x: Math.round(cand.x),
          y: Math.round(cand.y),
          mgrs: utmToMgrs8(cand.x, cand.y),
          elevM: Math.round(cand.elevM),
          slopeDeg: Math.round(cand.slopeDeg * 10) / 10,
          prominenceM: Math.round(cand.prominenceM * 10) / 10,
          distMsrM: Math.round(cand.distMsrM),
          maxLosKm: Math.round(bestLosKm * 10) / 10,
          bestAzDeg: bestAz,
          label: `ATGM Crag #${atgmPerches.length + 1} (${Math.round(cand.slopeDeg)}° · ${bestLosKm.toFixed(1)}k)`
        });
      }
    }

    // Build fast offscreen raster canvas for 18°-26° ISV Advantage benches when DOM document exists
    if (typeof document !== "undefined" && typeof document.createElement === "function") {
      try {
        const cv = document.createElement("canvas");
        cv.width = nx; cv.height = ny;
        const g = cv.getContext("2d");
        if (g && typeof g.createImageData === "function") {
          const img = g.createImageData(nx, ny);
          const d = img.data;
          for (let i = 0; i < nx * ny; i++) {
            const o = i * 4;
            if (benchMask[i]) {
              // Crisp emerald-teal ISV 18-26° rocky bench advantage tint
              d[o] = 16; d[o + 1] = 185; d[o + 2] = 129; d[o + 3] = 132;
            } else if (wadiMask[i]) {
              // Subtle cyan defilade wash tint
              d[o] = 6; d[o + 1] = 182; d[o + 2] = 212; d[o + 3] = 74;
            }
          }
          g.putImageData(img, 0, 0);
          _isvBenchCanvas = cv;
        }
      } catch (_) {
        _isvBenchCanvas = null;
      }
    }

    const cellAreaKm2 = (dxCell * dyCell) / 1e6;
    _isvAdvCache = {
      computed: true,
      nx, ny, xmin, ymin, xmax, ymax,
      benchCellCount,
      benchAreaKm2: Math.round(benchCellCount * cellAreaKm2 * 100) / 100,
      benchSamples: benchSamples.slice(0, 600),
      wadiCellCount,
      wadiPaths,
      atgmPerches
    };
    return _isvAdvCache;
  }

  // ==================== 2. #025 MOJAVE SOLAR GLARE, BMNT/EENT & THERMAL CROSSOVER ====================
  function evaluateEnvironmentOptics(tQuery) {
    const t = Number.isFinite(Number(tQuery)) ? Number(tQuery) : Number(state.currentT || 0);
    // Doctrinal Fort Irwin dawn step-off: BMNT = H+0:15 (t=15), Sunrise = H+0:40 (t=40)
    const hoursSinceSunrise = (t - 40.0) / 60.0;
    const sunElDeg = clamp(
      hoursSinceSunrise <= 0
        ? hoursSinceSunrise * 14.0
        : Math.sin(clamp(hoursSinceSunrise / 6.8, 0, 1) * (Math.PI * 0.5)) * 64.0,
      -26.0,
      64.0
    );
    const sunAzDeg = clamp(72.0 + clamp((t - 15.0) / 420.0, 0, 1) * 104.0, 68.0, 178.0);

    const isPreBmnt = t < 15.0;
    const isBmntTwilight = t >= 15.0 && t < 35.0;
    const eastGlareActive = t >= 35.0 && t <= 95.0;        // H+0:35 .. H+1:35
    const thermalCrossoverActive = t >= 70.0 && t <= 115.0; // H+1:10 .. H+1:55

    let eoMult = 1.0;
    let flirMult = 0.96;
    let phaseLabel = "DAYLIGHT OPTIMAL";

    if (isPreBmnt) {
      eoMult = 0.42;
      flirMult = 1.08;
      phaseLabel = "PRE-BMNT NIGHT (FLIR/NVG EDGE)";
    } else if (isBmntTwilight) {
      eoMult = 0.72;
      flirMult = 1.02;
      phaseLabel = "BMNT NAUTICAL TWILIGHT";
    } else if (eastGlareActive && thermalCrossoverActive) {
      eoMult = 0.68;
      flirMult = 0.74;
      phaseLabel = "DAWN E-GLARE + THERMAL CROSSOVER";
    } else if (eastGlareActive) {
      eoMult = 0.68;
      flirMult = 0.94;
      phaseLabel = "EAST-LOOKING DAWN SOLAR GLARE";
    } else if (thermalCrossoverActive) {
      eoMult = 0.95;
      flirMult = 0.74;
      phaseLabel = "MORNING THERMAL CROSSOVER";
    } else if (t > 240) {
      eoMult = 1.0;
      flirMult = Math.round((0.94 - Math.min(0.06, ((t - 240) / 240) * 0.06)) * 100) / 100;
      phaseLabel = "MIDDAY DESERT SOLAR LOAD";
    }

    const badgeText = `${phaseLabel} · Sun ${Math.round(sunAzDeg)}°/${Math.round(sunElDeg)}° · EO ${eoMult.toFixed(2)}× · FLIR ${flirMult.toFixed(2)}×`;
    return {
      tMin: Math.round(t * 10) / 10,
      bmntMin: 15,
      phaseLabel,
      sunAzDeg: Math.round(sunAzDeg * 10) / 10,
      sunElDeg: Math.round(sunElDeg * 10) / 10,
      eoMult,
      flirMult,
      eastGlareActive,
      thermalCrossoverActive,
      badgeText
    };
  }

  function directionalEoMult(tQuery, obsToTgtAzDeg) {
    const env = evaluateEnvironmentOptics(tQuery);
    if (!env.eastGlareActive) return env.eoMult;
    const diff = angDiffDeg(obsToTgtAzDeg, env.sunAzDeg);
    return diff <= 42.0 ? env.eoMult : 0.96;
  }

  // ==================== 3. #051 MFRC TLS-BCT DF TRIANGULATION + #053 EMITTER DUTY CYCLES + #082 PRESET ====================
  const MFRC_PRESET_ANCHORS = {
    ECOA1: [
      { id: "TLS_1", label: "MFRC TLS-1 · Tiefort N Spur", short: "TLS-1 (Tiefort N)", xy: [545200, 3902600] },
      { id: "TLS_2", label: "MFRC TLS-2 · Granite S Crag", short: "TLS-2 (Granite S)", xy: [541900, 3913400] },
      { id: "TLS_3", label: "MFRC TLS-3 · Brown/Iron Saddle", short: "TLS-3 (Brown Sdl)", xy: [536800, 3907200] }
    ],
    ECOA2: [
      { id: "TLS_1", label: "MFRC TLS-1 · Tiefort S Rim", short: "TLS-1 (Tiefort S)", xy: [543500, 3902200] },
      { id: "TLS_2", label: "MFRC TLS-2 · Whale W Spur", short: "TLS-2 (Whale W)", xy: [539400, 3896800] },
      { id: "TLS_3", label: "MFRC TLS-3 · Langford N Ridge", short: "TLS-3 (Langford N)", xy: [546200, 3893800] }
    ],
    ECOA3: [
      { id: "TLS_1", label: "MFRC TLS-1 · Granite W Shoulder", short: "TLS-1 (Granite W)", xy: [539200, 3917200] },
      { id: "TLS_2", label: "MFRC TLS-2 · Iron Triangle Crag", short: "TLS-2 (Iron Tri)", xy: [543400, 3912600] },
      { id: "TLS_3", label: "MFRC TLS-3 · Pioneer NE Spur", short: "TLS-3 (Pioneer NE)", xy: [534800, 3913000] }
    ]
  };

  function snapToHighSpur(x0, y0) {
    if (!TG || !TG.elev) {
      const t = sampleTerrain(x0, y0);
      return { x: x0, y: y0, elevM: t.elevM, slopeDeg: t.slopeDeg };
    }
    let bestX = x0, bestY = y0;
    const tBase = sampleTerrain(x0, y0);
    let bestElev = tBase.elevM, bestSlp = tBase.slopeDeg;
    let bestSc = tBase.elevM - (tBase.surfIdx === 5 ? 250 : 0);
    const radii = [150, 350, 550];
    for (let ri = 0; ri < radii.length; ri++) {
      const r = radii[ri];
      for (let ai = 0; ai < 8; ai++) {
        const a = (ai * Math.PI) / 4.0;
        const cx = clamp(x0 + Math.cos(a) * r, XMIN + 300, XMAX - 300);
        const cy = clamp(y0 + Math.sin(a) * r, YMIN + 300, YMAX - 300);
        const t = sampleTerrain(cx, cy);
        if (!t.valid || t.surfIdx === 5 || t.slopeDeg > 26.0) continue;
        const spurBonus = (t.slopeDeg >= 10.0 && t.slopeDeg <= 24.0) ? 28.0 : 0.0;
        const sc = t.elevM + spurBonus - r * 0.04;
        if (sc > bestSc) {
          bestSc = sc; bestX = cx; bestY = cy; bestElev = t.elevM; bestSlp = t.slopeDeg;
        }
      }
    }
    return { x: Math.round(bestX), y: Math.round(bestY), elevM: Math.round(bestElev), slopeDeg: Math.round(bestSlp * 10) / 10 };
  }

  function deployMfrcTlsPreset(opts) {
    const o = opts || {};
    const corr = ecoaCorridorBase(o.ecoa || state.ecoa || currentScenarioKey());
    if (Array.isArray(o.teams) && o.teams.length > 0) {
      step3State.mfrcTeams = o.teams.map((tm, idx) => {
        const x = Number(tm.x ?? (tm.xy && tm.xy[0]) ?? 542000);
        const y = Number(tm.y ?? (tm.xy && tm.xy[1]) ?? 3908000);
        const t = sampleTerrain(x, y);
        return {
          id: String(tm.id || `TLS_${idx + 1}`),
          label: String(tm.label || `MFRC TLS-${idx + 1}`),
          short: String(tm.short || `TLS-${idx + 1}`),
          x, y,
          mgrs: utmToMgrs8(x, y),
          elevM: Math.round(Number(tm.elevM ?? t.elevM ?? 820)),
          slopeDeg: Math.round(Number(tm.slopeDeg ?? t.slopeDeg ?? 14) * 10) / 10,
          active: tm.active !== false,
          radioRangeM: Number(tm.radioRangeM || 28000),
          eoRangeM: Number(tm.eoRangeM || 6000)
        };
      });
    } else {
      const baseList = MFRC_PRESET_ANCHORS[corr] || MFRC_PRESET_ANCHORS.ECOA1;
      const limit = Math.max(1, Math.min(baseList.length, Number(o.teamCount || baseList.length)));
      step3State.mfrcTeams = baseList.slice(0, limit).map((a) => {
        const sn = snapToHighSpur(a.xy[0], a.xy[1]);
        return {
          id: a.id,
          label: a.label,
          short: a.short,
          x: sn.x, y: sn.y,
          mgrs: utmToMgrs8(sn.x, sn.y),
          elevM: sn.elevM,
          slopeDeg: sn.slopeDeg,
          active: true,
          radioRangeM: 28000,
          eoRangeM: 6000
        };
      });
    }
    step3State.mfrcTlsActive = true;
    step3State.mfrcCorridorKey = corr;
    _tlsCacheKey = "";
    _fowCacheKey = "";
    if (!o.silent) {
      toast(`81st MFRC + ${step3State.mfrcTeams.length}x TLS-BCT Teams deployed (${corr})`);
      triggerRenderAll();
    }
    return step3State.mfrcTeams.slice();
  }

  function clearMfrcTlsPreset(opts) {
    step3State.mfrcTlsActive = false;
    step3State.mfrcTeams = [];
    step3State.mfrcCorridorKey = null;
    _tlsCacheKey = "";
    _fowCacheKey = "";
    if (!(opts && opts.silent)) {
      toast("MFRC + TLS-BCT screen cleared");
      triggerRenderAll();
    }
  }

  function evaluateEmitterDutyCycles(tQuery, scKeyOpt, frameData) {
    const t = Number.isFinite(Number(tQuery)) ? Number(tQuery) : Number(state.currentT || 0);
    const scKey = scKeyOpt || currentScenarioKey();
    const scObj = getActiveScenarioObj(scKey);
    const c2Nodes = (scObj && scObj.c2_sensor_network && Array.isArray(scObj.c2_sensor_network.nodes))
      ? scObj.c2_sensor_network.nodes
      : [];
    const byId = {};
    c2Nodes.forEach((n) => { if (n && n.id) byId[n.id] = n; });

    const ewKilled = Boolean(state.killEw21) || String(state.btgVariant || "") === "MTZD_12";
    const inPenelopeWindow = (t >= 45 && t <= 85);
    const inForkWindow = (t >= 125 && t <= 165);
    const inContactCatkWindow = (t >= 220 && t <= 375);

    const resolveUnitXY = (uid, fallbackXY) => {
      if (frameData && frameData.serialSnap && frameData.serialSnap[uid]) {
        const sn = frameData.serialSnap[uid];
        if (sn && sn.active && Array.isArray(sn.vehPts) && sn.vehPts.length) {
          let sx = 0, sy = 0;
          for (let i = 0; i < sn.vehPts.length; i++) { sx += sn.vehPts[i].x; sy += sn.vehPts[i].y; }
          return [sx / sn.vehPts.length, sy / sn.vehPts.length];
        }
      }
      return fallbackXY;
    };

    const specs = [
      {
        id: "BDE_MAIN_TOC_IFC", name: "21st BDE IFC / Main TOC", band: "VHF/UHF C2", unitId: "S20",
        xy: (byId.BDE_MAIN_TOC_IFC && byId.BDE_MAIN_TOC_IFC.xy) || [556390, 3908690],
        isAirborne: false, mastM: 12.0,
        dutyFn: () => {
          if (inContactCatkWindow) return { rfState: "EMITTING_SUSTAINED", burstSec: 65, windowTag: "FIRE DIRECTION SURGE" };
          if (inForkWindow) return { rfState: "BRIEF_BURST", burstSec: 16, windowTag: "BARASU FORK CHECK" };
          const cyc = ((Math.floor(t) % 30) + 30) % 30;
          return cyc < 10 ? { rfState: "BRIEF_BURST", burstSec: 14, windowTag: "PERIODIC C2 POLL" } : { rfState: "SILENT_HIDE", burstSec: 0, windowTag: "EMCON SILENT" };
        }
      },
      {
        id: "BDE_FWD_CP", name: "21st Fwd Jump CP", band: "VHF Command", unitId: "S05",
        xy: (byId.BDE_FWD_CP && byId.BDE_FWD_CP.xy) || [548110, 3910610],
        isAirborne: false, mastM: 8.0,
        dutyFn: () => {
          if (inPenelopeWindow || inContactCatkWindow) return { rfState: "EMITTING_SUSTAINED", burstSec: 48, windowTag: inPenelopeWindow ? "PL PENELOPE RELAY" : "ASSAULT / CATK CMD" };
          if (inForkWindow) return { rfState: "EMITTING_SUSTAINED", burstSec: 32, windowTag: "FORK HANDOVER" };
          const cyc = ((Math.floor(t + 7) % 24) + 24) % 24;
          return cyc < 8 ? { rfState: "BRIEF_BURST", burstSec: 12, windowTag: "BURST CHECK-IN (<20s)" } : { rfState: "SILENT_HIDE", burstSec: 0, windowTag: "EMCON SILENT" };
        }
      },
      {
        id: "ZOOPARK_1M_CBR", name: "Zoopark-1M CBR Radar", band: "S/X-Band Radar", unitId: "S18",
        xy: resolveUnitXY("S18", (byId.ZOOPARK_1M_CBR && byId.ZOOPARK_1M_CBR.xy) || [553817, 3911729]),
        isAirborne: false, mastM: 6.5,
        dutyFn: () => {
          if (inContactCatkWindow || t >= 210) return { rfState: "EMITTING_SUSTAINED", burstSec: 85, windowTag: "COUNTER-BATTERY WATCH" };
          const cyc = ((Math.floor(t) % 40) + 40) % 40;
          return (t >= 110 && cyc < 12) ? { rfState: "BRIEF_BURST", burstSec: 18, windowTag: "RADAR SNAP-LOOK" } : { rfState: "SILENT_HIDE", burstSec: 0, windowTag: "MARCH / SILENT" };
        }
      },
      {
        id: "ORLAN_GCS_LEER3", name: "Orlan-10 GCS Uplink", band: "UHF Telemetry", unitId: "S20",
        xy: resolveUnitXY("S20", (byId.ORLAN_GCS_LEER3 && byId.ORLAN_GCS_LEER3.xy) || [555465, 3910253]),
        isAirborne: false, mastM: 9.0,
        dutyFn: () => {
          if (ewKilled) return { rfState: "SUPPRESSED", burstSec: 0, windowTag: "SUPPRESSED (EW KILL)" };
          if (inPenelopeWindow || inForkWindow || inContactCatkWindow || t >= 60) {
            return { rfState: "EMITTING_SUSTAINED", burstSec: 90, windowTag: "CONTINUOUS UAS UPLINK" };
          }
          return { rfState: "BRIEF_BURST", burstSec: 18, windowTag: "PRE-LAUNCH CHECK" };
        }
      },
      {
        id: "LEER3_AIRBORNE", name: "Leer-3 Airborne EW Relay", band: "VHF/GSM Airborne", unitId: "S20",
        xy: [
          ((byId.ORLAN_GCS_LEER3 && byId.ORLAN_GCS_LEER3.xy && byId.ORLAN_GCS_LEER3.xy[0]) || 549800) - 3200 + Math.cos(t * 0.14) * 2400,
          ((byId.ORLAN_GCS_LEER3 && byId.ORLAN_GCS_LEER3.xy && byId.ORLAN_GCS_LEER3.xy[1]) || 3908400) + Math.sin(t * 0.14) * 1400
        ],
        isAirborne: true, mastM: 1200.0,
        dutyFn: () => {
          if (ewKilled) return { rfState: "SUPPRESSED", burstSec: 0, windowTag: "OFFLINE (EW KILL / T0)" };
          if (inPenelopeWindow || inContactCatkWindow) return { rfState: "EMITTING_SUSTAINED", burstSec: 120, windowTag: "SURGE DF / JAMMING" };
          return t >= 30 ? { rfState: "EMITTING_SUSTAINED", burstSec: 45, windowTag: "STEADY EW ORBIT" } : { rfState: "SILENT_HIDE", burstSec: 0, windowTag: "PRE-SORTIE" };
        }
      }
    ];

    return specs.map((sp) => {
      const d = sp.dutyFn();
      const x = Number(sp.xy[0]), y = Number(sp.xy[1]);
      return {
        id: sp.id,
        name: sp.name,
        band: sp.band,
        unitId: sp.unitId,
        x, y,
        mgrs: utmToMgrs8(x, y),
        isAirborne: sp.isAirborne,
        mastM: sp.mastM,
        rfState: d.rfState,
        burstSec: d.burstSec,
        emitting: d.rfState === "EMITTING_SUSTAINED" || d.rfState === "BRIEF_BURST",
        windowTag: d.windowTag
      };
    });
  }

  function evaluateTlsDfTriangulation(tQuery, frameData, opts) {
    const t = Number.isFinite(Number(tQuery)) ? Number(tQuery) : Number(state.currentT || 0);
    const scKey = (opts && opts.scKey) || currentScenarioKey();
    const teams = (opts && Array.isArray(opts.teams))
      ? opts.teams.filter((tm) => tm.active !== false)
      : (step3State.mfrcTlsActive ? step3State.mfrcTeams.filter((tm) => tm.active !== false) : []);
    const customEmitters = (opts && Array.isArray(opts.emitters)) ? opts.emitters : null;

    const cacheKey = customEmitters || (opts && opts.teams)
      ? ""
      : `${scKey}|${Math.round(t / 2)}|${state.killEw21 ? 1 : 0}|${state.btgVariant}|${teams.map((tm) => `${tm.id}:${Math.round(tm.x)},${Math.round(tm.y)}`).join(";")}`;
    if (cacheKey && cacheKey === _tlsCacheKey && _tlsCacheVal) return _tlsCacheVal;

    const emitters = customEmitters || evaluateEmitterDutyCycles(t, scKey, frameData);
    const lobs = [];
    const fixes = [];
    let targetableCount = 0;
    let lobOnlyCount = 0;

    if (!teams.length) {
      const emptyRes = { active: false, activeTeams: 0, teams: [], emitters, lobs, fixes, targetableCount: 0, lobOnlyCount: 0 };
      if (cacheKey) { _tlsCacheKey = cacheKey; _tlsCacheVal = emptyRes; }
      return emptyRes;
    }

    const tBucket = Math.floor(t / 5);
    for (let ei = 0; ei < emitters.length; ei++) {
      const em = emitters[ei];
      if (!em.emitting) continue;
      const emHits = [];

      for (let ti = 0; ti < teams.length; ti++) {
        const tm = teams[ti];
        const distM = Math.hypot(em.x - tm.x, em.y - tm.y);
        if (distM > (tm.radioRangeM || 28000) || distM < 120) continue;

        // UHF/VHF terrain-grazing LOS (elevated airborne emitters or mast-to-manpack diffraction)
        const hTgt = em.isAirborne ? Number(em.mastM || 1200) : Math.max(8.0, Number(em.mastM || 8.0) + 18.0);
        const los = checkDemLos(tm.x, tm.y, em.x, em.y, 2.2, hTgt, 240);
        const hasSignal = Boolean(los.clear || em.isAirborne || (distM <= 16500 && (!los.blockDistKm || los.blockDistKm * 1000 > distM * 0.72)));
        if (!hasSignal) continue;

        const trueAz = bearingDeg(tm.x, tm.y, em.x, em.y);
        // 3.5 deg nominal manpack RMS (tightens with longer sustained integration windows)
        const rmsDeg = em.rfState === "EMITTING_SUSTAINED" ? (em.isAirborne ? 1.8 : 2.1) : 3.5;
        const measErrDeg = detNoise(`${tm.id}|${em.id}`, tBucket) * rmsDeg * 0.45;
        const measAz = (trueAz + measErrDeg + 360.0) % 360.0;

        const lobObj = {
          teamId: tm.id, teamShort: tm.short,
          emitterId: em.id, emitterName: em.name,
          tx: tm.x, ty: tm.y,
          ex: em.x, ey: em.y,
          distKm: Math.round((distM / 1000) * 100) / 100,
          trueAzDeg: Math.round(trueAz * 10) / 10,
          measAzDeg: Math.round(measAz * 10) / 10,
          rmsDeg
        };
        lobs.push(lobObj);
        emHits.push(lobObj);
      }

      if (emHits.length === 0) continue;

      if (emHits.length === 1) {
        lobOnlyCount += 1;
        fixes.push({
          emitterId: em.id, emitterName: em.name, unitId: em.unitId, band: em.band,
          rfState: em.rfState, windowTag: em.windowTag,
          teamCount: 1,
          fixStatus: "LOB_ONLY",
          statusLabel: "LOB ONLY (No Targetable Grid)",
          targetable: false,
          cutAngleDeg: 0,
          cepM: null,
          semiMajorM: null, semiMinorM: null, rotRad: 0,
          fixX: null, fixY: null, fixMgrs: null,
          trueX: em.x, trueY: em.y
        });
        continue;
      }

      // >= 2 teams: compute best pairwise cut angle & weighted 2D Least-Squares LOB intersection + covariance CEP!
      let bestCutDeg = 0;
      for (let a = 0; a < emHits.length; a++) {
        for (let b = a + 1; b < emHits.length; b++) {
          let diff = Math.abs(emHits[a].measAzDeg - emHits[b].measAzDeg) % 180.0;
          if (diff > 90.0) diff = 180.0 - diff;
          if (diff > bestCutDeg) bestCutDeg = diff;
        }
      }

      // Build normal-equation system H^T W H [dx, dy]^T = H^T W r around emitter neighborhood
      let ixx = 0, ixy = 0, iyy = 0;
      let rhsX = 0, rhsY = 0;
      const rmsBaseRad = (Math.PI / 180.0);
      for (let k = 0; k < emHits.length; k++) {
        const h = emHits[k];
        const azRad = (h.measAzDeg * Math.PI) / 180.0;
        // Unit ray vector u = (sin az, cos az); normal n = (cos az, -sin az)
        const nx = Math.cos(azRad), ny = -Math.sin(azRad);
        const rngM = Math.max(500, h.distKm * 1000);
        // Cross-range 1-sigma positional uncertainty for this LOB (scaled by integration quality)
        const sigmaCrossM = Math.max(22.0, rngM * Math.tan(h.rmsDeg * 0.36 * rmsBaseRad));
        const w = 1.0 / (sigmaCrossM * sigmaCrossM);
        // Line equation: nx * x + ny * y = nx * tx + ny * ty
        const cVal = nx * h.tx + ny * h.ty;
        ixx += w * nx * nx;
        ixy += w * nx * ny;
        iyy += w * ny * ny;
        rhsX += w * nx * cVal;
        rhsY += w * ny * cVal;
      }

      const det = ixx * iyy - ixy * ixy;
      if (bestCutDeg < 22.0 || det <= 1e-18) {
        lobOnlyCount += 1;
        fixes.push({
          emitterId: em.id, emitterName: em.name, unitId: em.unitId, band: em.band,
          rfState: em.rfState, windowTag: em.windowTag,
          teamCount: emHits.length,
          fixStatus: "POOR_GEOMETRY_LOB",
          statusLabel: `POOR CUT (${Math.round(bestCutDeg)}° < 22° · No Fire Grid)`,
          targetable: false,
          cutAngleDeg: Math.round(bestCutDeg * 10) / 10,
          cepM: null,
          semiMajorM: null, semiMinorM: null, rotRad: 0,
          fixX: null, fixY: null, fixMgrs: null,
          trueX: em.x, trueY: em.y
        });
        continue;
      }

      // Solve 2x2 covariance Sigma = I^-1 and fix position
      const covXX = iyy / det;
      const covXY = -ixy / det;
      const covYY = ixx / det;
      const fixX = covXX * rhsX + covXY * rhsY;
      const fixY = covXY * rhsX + covYY * rhsY;

      // Eigenvalues of 2x2 covariance -> semi-major & semi-minor axes (1-sigma -> 50% CEP)
      const tr = covXX + covYY;
      const disc = Math.sqrt(Math.max(0, (covXX - covYY) * (covXX - covYY) + 4 * covXY * covXY));
      const lam1 = Math.max(100, 0.5 * (tr + disc));
      const lam2 = Math.max(64, 0.5 * (tr - disc));
      const sigMajor = Math.sqrt(lam1);
      const sigMinor = Math.sqrt(lam2);
      const rotRad = 0.5 * Math.atan2(2 * covXY, covXX - covYY);
      const cepM = Math.round(0.5887 * (sigMajor + sigMinor));
      const targetable = cepM <= 180;
      if (targetable) targetableCount += 1;

      fixes.push({
        emitterId: em.id, emitterName: em.name, unitId: em.unitId, band: em.band,
        rfState: em.rfState, windowTag: em.windowTag,
        teamCount: emHits.length,
        fixStatus: targetable ? "TARGETABLE_CROSS_FIX" : "COARSE_CROSS_FIX",
        statusLabel: targetable ? `CEP ${cepM}m · 155mm/HIMARS TGT` : `CEP ${cepM}m · COARSE FIX`,
        targetable,
        cutAngleDeg: Math.round(bestCutDeg * 10) / 10,
        cepM,
        semiMajorM: Math.round(sigMajor * 1.5),
        semiMinorM: Math.round(sigMinor * 1.5),
        rotRad,
        fixX: Math.round(fixX),
        fixY: Math.round(fixY),
        fixMgrs: utmToMgrs8(fixX, fixY),
        trueX: em.x, trueY: em.y,
        fixErrorM: Math.round(Math.hypot(fixX - em.x, fixY - em.y))
      });
    }

    const res = {
      active: true,
      activeTeams: teams.length,
      teams,
      emitters,
      lobs,
      fixes,
      targetableCount,
      lobOnlyCount
    };
    if (cacheKey) { _tlsCacheKey = cacheKey; _tlsCacheVal = res; }
    return res;
  }

  // ==================== 4. #081 PAIRED AN/MPQ-64 SENTINEL BLINK-MODE SCHEDULER ====================
  function evaluateSentinelBlinkState(tQuery, opts) {
    const t = Number.isFinite(Number(tQuery)) ? Number(tQuery) : Number(state.currentT || 0);
    const benches = getSentinelBenches();
    const cycleMin = 15.0;
    const forceContinuous = (opts && typeof opts.continuousMode === "boolean")
      ? opts.continuousMode
      : Boolean(step3State.sentinelContinuousMode);
    const overrideContMin = (opts && Number.isFinite(Number(opts.continuousOnMin)))
      ? Number(opts.continuousOnMin)
      : step3State.sentinelContinuousMinOverride;

    const shiftedT = t - MIN_T;
    const rawSlot = Math.floor(shiftedT / cycleMin);
    const activeIdx = ((rawSlot % Math.max(1, benches.length)) + benches.length) % Math.max(1, benches.length);
    const elapsedInSlot = ((shiftedT % cycleMin) + cycleMin) % cycleMin;
    const remainingInSlot = Math.max(0, cycleMin - elapsedInSlot);
    const bm21EtaMin = state.killEw21 ? 11.5 : 3.5;

    let anyWarning = false;
    const sentinels = benches.map((b, idx) => {
      const xy = Array.isArray(b.xy) ? b.xy : [531500, 3911500];
      const radiating = forceContinuous ? true : (idx === activeIdx);
      const continuousOnMin = forceContinuous
        ? (overrideContMin !== null && overrideContMin !== undefined ? Number(overrideContMin) : Math.max(22.0, Math.round((t - MIN_T) * 0.25 + 22.0)))
        : (radiating ? Math.round(elapsedInSlot * 10) / 10 : 0);
      const counterfireWarning = Boolean(radiating && continuousOnMin > 20.0);
      if (counterfireWarning) anyWarning = true;
      return {
        id: b.id,
        label: b.label || b.short || b.id,
        short: b.short || b.label || b.id,
        x: Number(xy[0]),
        y: Number(xy[1]),
        mgrs: b.mgrs || utmToMgrs8(xy[0], xy[1]),
        radiating,
        mode: forceContinuous ? "CONTINUOUS_EXPOSED" : (radiating ? "BLINK_ACTIVE" : "BLINK_DARK"),
        elapsedMin: radiating ? Math.round(elapsedInSlot * 10) / 10 : 0,
        remainingMin: radiating ? Math.round(remainingInSlot * 10) / 10 : Math.round(remainingInSlot * 10) / 10,
        continuousOnMin: Math.round(continuousOnMin * 10) / 10,
        counterfireWarning,
        riskLabel: counterfireWarning
          ? `RED Zoopark/ELINT → BM-21 Counterfire Warning (${Math.round(continuousOnMin)}m > 20m X-band; ETA ${bm21EtaMin}m)`
          : (radiating ? `BLINK ACTIVE (${elapsedInSlot.toFixed(0)}/${cycleMin}m · SAFE)` : `DARK / SILENT (Next in ${remainingInSlot.toFixed(0)}m)`),
        bm21EtaMin,
        orlanDetectKm: Number(b.orlan10_detect_km || 30.0),
        lowAltDetectKm: Number(b.low_alt_detect_km || 15.0)
      };
    });

    return {
      tMin: Math.round(t * 10) / 10,
      cycleMin,
      activeIdx,
      continuousMode: forceContinuous,
      anyWarning,
      sentinels
    };
  }

  // ==================== 5. #043 ZALA / LANCET-3 PATROL BOXES & #046 BLUE PUMA / GHOST-X 100m AGL SAFE CORRIDORS ====================
  function computeSuasAndLancetGeometry(scKeyOpt, frameData) {
    const scKey = scKeyOpt || currentScenarioKey();
    const corr = ecoaCorridorBase(scKey);
    const cacheKey = `${scKey}|${state.btgVariant || "MECH_APC_21"}|${state.killEw21 ? 1 : 0}`;
    if (_suasCache.has(cacheKey)) return _suasCache.get(cacheKey);

    const scObj = getActiveScenarioObj(scKey);
    const c2Nodes = (scObj && scObj.c2_sensor_network && Array.isArray(scObj.c2_sensor_network.nodes))
      ? scObj.c2_sensor_network.nodes : [];

    // Locate active SHORAD threat emitters (SA-15/19/22)
    const shoradNodes = [];
    c2Nodes.forEach((n) => {
      if (!n || !Array.isArray(n.xy)) return;
      const nid = String(n.id || "").toUpperCase();
      if (nid.indexOf("SA19") >= 0 || nid.indexOf("SA15") >= 0 || nid.indexOf("SA22") >= 0 || nid.indexOf("SA17") >= 0) {
        shoradNodes.push({ id: n.id, x: Number(n.xy[0]), y: Number(n.xy[1]), rangeM: nid.indexOf("SA17") >= 0 ? 22000 : 12000 });
      }
    });
    if (!shoradNodes.length) {
      shoradNodes.push({ id: "SA19_FALLBACK", x: 547500, y: 3909500, rangeM: 12000 });
    }

    // #043 ZALA / Lancet-3 Loitering Hunter-Killer Patrol Boxes
    const lancetBoxesByCorr = {
      ECOA1: [
        { id: "LANCET_N", label: "ZALA / Lancet-3 HK (Tiefort-Razish)", cx: 541200, cy: 3908800, wM: 4600, hM: 2800, rotDeg: -14, targetCue: "Pioneer Sentinel / Razish BCT CP" },
        { id: "LANCET_S", label: "ZALA / Lancet-3 HK (Siberia-Langford)", cx: 544800, cy: 3900500, wM: 4400, hM: 2600, rotDeg: 18, targetCue: "Langford Sentinel / 155mm PAAs" }
      ],
      ECOA2: [
        { id: "LANCET_S", label: "ZALA / Lancet-3 HK (Whale-Langford)", cx: 543200, cy: 3897400, wM: 4800, hM: 2800, rotDeg: 12, targetCue: "Langford Sentinel / Whale FLOT" },
        { id: "LANCET_N", label: "ZALA / Lancet-3 HK (Tiefort S)", cx: 545400, cy: 3904200, wM: 4200, hM: 2600, rotDeg: -10, targetCue: "Tiefort OPs / Forward MFRC" }
      ],
      ECOA3: [
        { id: "LANCET_N", label: "ZALA / Lancet-3 HK (Granite-Pioneer)", cx: 538600, cy: 3914800, wM: 4600, hM: 2800, rotDeg: -18, targetCue: "Pioneer Sentinel / Iron Triangle" },
        { id: "LANCET_S", label: "ZALA / Lancet-3 HK (Razish N)", cx: 543600, cy: 3909400, wM: 4200, hM: 2600, rotDeg: 10, targetCue: "Central Corridor OPs" }
      ]
    };
    const lancetBoxes = (lancetBoxesByCorr[corr] || lancetBoxesByCorr.ECOA1).map((b) => Object.assign({}, b, {
      degraded: Boolean(state.killEw21),
      mgrs: utmToMgrs8(b.cx, b.cy)
    }));

    // #046 Blue Puma / Ghost-X 100m AGL Safe Low-Altitude ISR Corridor routed through DEM-masked SHORAD shadows!
    const routeEndpoints = {
      ECOA1: { start: [534000, 3902500], goal: [554800, 3915800], label: "Puma / Ghost-X 100m AGL Safe ISR (Tiefort Shadow → Barasu PAAs)" },
      ECOA2: { start: [536500, 3895000], goal: [554500, 3904500], label: "Puma / Ghost-X 100m AGL Safe ISR (Langford Ridge → Bitter PAAs)" },
      ECOA3: { start: [532800, 3911000], goal: [552500, 3920500], label: "Puma / Ghost-X 100m AGL Safe ISR (Pioneer Shadow → Granite PAAs)" }
    };
    const ep = routeEndpoints[corr] || routeEndpoints.ECOA1;
    const nSegs = 9;
    const vx = ep.goal[0] - ep.start[0], vy = ep.goal[1] - ep.start[1];
    const vLen = Math.hypot(vx, vy) || 1;
    const nx = -vy / vLen, ny = vx / vLen;
    const corridorPts = [];
    let maskedCount = 0;

    for (let i = 0; i <= nSegs; i++) {
      const f = i / nSegs;
      const bx = ep.start[0] + vx * f;
      const by = ep.start[1] + vy * f;
      const offsets = (i === 0 || i === nSegs) ? [0] : [0, -900, 900, -1800, 1800, -2700, 2700];
      let bestPt = { x: bx, y: by, masked: false, riskScore: 999 };
      for (let oi = 0; oi < offsets.length; oi++) {
        const cx = clamp(bx + nx * offsets[oi], XMIN + 400, XMAX - 400);
        const cy = clamp(by + ny * offsets[oi], YMIN + 400, YMAX - 400);
        let exposedHits = 0;
        for (let si = 0; si < shoradNodes.length; si++) {
          const sh = shoradNodes[si];
          const d = Math.hypot(cx - sh.x, cy - sh.y);
          if (d <= sh.rangeM) {
            const los = checkDemLos(sh.x, sh.y, cx, cy, 4.0, 100.0, 260);
            if (los.clear) exposedHits += 1;
          }
        }
        const tLoc = sampleTerrain(cx, cy);
        const riskScore = exposedHits * 50 + Math.abs(offsets[oi]) * 0.008 + (tLoc.elevM - 700) * 0.01;
        if (riskScore < bestPt.riskScore) {
          bestPt = { x: Math.round(cx), y: Math.round(cy), masked: exposedHits === 0, riskScore };
        }
      }
      if (bestPt.masked) maskedCount += 1;
      corridorPts.push(bestPt);
    }

    const shadowCoveragePct = Math.round((maskedCount / corridorPts.length) * 100);
    const estShoradRiskPct = Math.round(Math.max(4, (100 - shadowCoveragePct) * 0.42) * 10) / 10;
    const result = {
      scKey,
      lancetBoxes,
      blueSuasCorridor: {
        id: `BLUE_SUAS_${corr}`,
        label: ep.label,
        aglM: 100,
        pts: corridorPts,
        shadowCoveragePct,
        estShoradRiskPct,
        shoradAbortSafe: estShoradRiskPct < 33.0
      }
    };
    _suasCache.set(cacheKey, result);
    return result;
  }

  // ==================== 6. #062 UNGUARDED OBSTACLE SEAMS & #073 OPFOR 1E CULMINATION GAUGE ====================
  function evaluateCulminationAndSeams(tQuery, frameData) {
    const t = Number.isFinite(Number(tQuery)) ? Number(tQuery) : Number(state.currentT || 0);
    const scKey = currentScenarioKey();
    const scObj = getActiveScenarioObj(scKey);
    const posture = ecoaPosture(state.ecoa || scKey);
    const dg = scObj && scObj.defense_graphics;

    // #062 Unguarded Obstacle Seam / Dead-Minefield Finder
    const unguardedSeams = [];
    const totalObstacleSegments = { checked: 0, guarded: 0, unguarded: 0 };
    const bda1 = Number(state.bdaEch1 ?? 100);
    const activeRedBps = (frameData && Array.isArray(frameData.occupiedBps))
      ? frameData.occupiedBps.filter((bp) => !bp.isAtkPos && !bp.isFa && !bp.isReconOp && bp.isCombatMan)
      : [];

    if (dg && Array.isArray(dg.obstacles)) {
      dg.obstacles.forEach((ob) => {
        if (!Array.isArray(ob.pts_xy) || ob.pts_xy.length < 2) return;
        const pts = ob.pts_xy;
        for (let si = 0; si < pts.length - 1; si++) {
          const p0 = pts[si], p1 = pts[si + 1];
          for (let k = 0; k < 2; k++) {
            const f = k === 0 ? 0.30 : 0.70;
            const mx = Number(p0[0]) + (Number(p1[0]) - Number(p0[0])) * f;
            const my = Number(p0[1]) + (Number(p1[1]) - Number(p0[1])) * f;
            totalObstacleSegments.checked += 1;
            let overwatchCount = 0;
            if (bda1 >= 40) {
              for (let bi = 0; bi < activeRedBps.length; bi++) {
                const bp = activeRedBps[bi];
                if (Math.hypot(bp.cx - mx, bp.cy - my) <= 2600) {
                  const los = checkDemLos(bp.cx, bp.cy, mx, my, 2.4, 1.5, 160);
                  if (los.clear) { overwatchCount += 1; break; }
                }
              }
            }
            if (overwatchCount === 0) {
              totalObstacleSegments.unguarded += 1;
              unguardedSeams.push({
                id: `SEAM_${ob.id}_${si}_${k}`,
                obstacleId: ob.id,
                obstacleLabel: ob.label || ob.kind || "Obstacle",
                x: Math.round(mx),
                y: Math.round(my),
                mgrs: utmToMgrs8(mx, my),
                reason: bda1 < 40 ? `RED BDA ${bda1}% (<40% Overwatch Attrited)` : (activeRedBps.length ? "Terrain-Masked / Dead-Minefield Seam" : "Pre-Occupation Uncovered Belt")
              });
            } else {
              totalObstacleSegments.guarded += 1;
            }
          }
        }
      });
    }

    // #073 OPFOR 1E Offensive Culmination & Combat-Power Burn Gauge
    const isOff = (posture === "INTEGRATED_ATK" || posture === "DISPERSED_ATK");
    const isMob = (posture === "MOBILE");
    const marchHrs = Math.max(0, (t + 60) / 60.0);
    const contactHrs = Math.max(0, (t - 200) / 60.0);
    const fascamCount = Array.isArray(state.fascamDrops) ? state.fascamDrops.length : 0;
    const ewPenalty = state.killEw21 ? 7.0 : 0.0;

    // Combat power burn accelerated in Offensive COAs & under Blue BDA / FASCAM attrition
    const baseBurn = isOff ? (contactHrs * 14.5 + marchHrs * 1.6) : (isMob ? (contactHrs * 8.5 + marchHrs * 1.2) : (contactHrs * 7.0 + marchHrs * 0.8));
    const combatPowerPct = Math.round(clamp(bda1 - baseBurn - fascamCount * 6.5 - ewPenalty * 0.5, 12, 100));
    const fuelPct = Math.round(clamp(100 - marchHrs * (isOff ? 6.8 : 5.2) - contactHrs * 4.5, 18, 100));
    const ammoPct = Math.round(clamp(100 - contactHrs * (isOff ? 22.0 : 12.5) - (t >= 230 ? 8.0 : 0.0), 14, 100));

    const culminating = combatPowerPct <= 55 || ammoPct <= 35;
    const pass2ERecommended = combatPowerPct <= 60 || (isOff && t >= 275);
    const statusLabel = culminating
      ? "1E CULMINATING — PASS 24TH TANK (2E) NOW"
      : (pass2ERecommended ? "1E DEGRADING — PREPARE PL REAR 2E HANDOVER" : "1E COMBAT EFFECTIVE");

    return {
      posture,
      culmination: {
        combatPowerPct,
        fuelPct,
        ammoPct,
        culminating,
        pass2ERecommended,
        statusLabel,
        badgeText: `1E PWR ${combatPowerPct}% · AMMO ${ammoPct}% · FUEL ${fuelPct}%`
      },
      unguardedSeams,
      obstacleStats: totalObstacleSegments
    };
  }

  // ==================== 7. #093 S2 "FOG-OF-WAR" COLLECTION VIEW VS GROUND TRUTH ====================
  function classifyFogOfWarVisibility(frameData, opts) {
    const fd = frameData || {};
    const allVeh = Array.isArray(fd.allVeh) ? fd.allVeh : [];
    const totalVeh = allVeh.length;
    const forceEval = Boolean(opts && opts.forceEvaluate);
    const active = forceEval || Boolean(step3State.fogOfWarOn);

    if (!active) {
      return {
        active: false,
        groundTruth: true,
        totalVeh,
        confirmedCount: totalVeh,
        opticalCount: totalVeh,
        radarCount: 0,
        sigintCount: 0,
        ghostCount: 0,
        pctDetected: totalVeh > 0 ? 100 : 0,
        byVehIndex: [],
        byUnitState: {},
        summaryText: `GROUND TRUTH (${totalVeh}/${totalVeh} · 100%)`
      };
    }

    const t = Number.isFinite(Number(opts && opts.tQuery)) ? Number(opts.tQuery) : Number(state.currentT || 0);
    const scKey = currentScenarioKey();
    const opPins = Array.isArray(state.opPins) ? state.opPins : [];
    const mfrcTeams = step3State.mfrcTlsActive ? step3State.mfrcTeams.filter((tm) => tm.active !== false) : [];
    const sentState = evaluateSentinelBlinkState(t);
    const activeSentinels = state.blueSentinelsOn ? sentState.sentinels.filter((s) => s.radiating) : [];

    const cacheKey = forceEval ? "" : `${scKey}|${Math.round(t / 2)}|${totalVeh}|op:${opPins.length}|mfrc:${mfrcTeams.length}|sent:${state.blueSentinelsOn ? sentState.activeIdx : -1}|ew:${state.killEw21 ? 1 : 0}|bda:${state.bdaEch1},${state.bdaEch2}`;
    if (cacheKey && cacheKey === _fowCacheKey && _fowCacheVal) return _fowCacheVal;

    const env = evaluateEnvironmentOptics(t);
    const tls = evaluateTlsDfTriangulation(t, fd);
    const targetableFixes = (tls && Array.isArray(tls.fixes)) ? tls.fixes.filter((f) => f.targetable) : [];
    const fixedUnitIds = new Set(targetableFixes.map((f) => f.unitId).filter(Boolean));

    // Combine Blue optical observers (OP pins + MFRC dismounted teams)
    const opticalObservers = [];
    opPins.forEach((p) => {
      opticalObservers.push({
        x: Number(p.x), y: Number(p.y),
        maxRangeM: Number((p.viewshed && p.viewshed.maxRangeM) || 6000) * Math.max(env.eoMult, env.flirMult),
        hObs: 4.0
      });
    });
    mfrcTeams.forEach((tm) => {
      opticalObservers.push({
        x: Number(tm.x), y: Number(tm.y),
        maxRangeM: Number(tm.eoRangeM || 6000) * Math.max(env.eoMult, env.flirMult),
        hObs: 2.5
      });
    });

    const byVehIndex = new Array(totalVeh);
    const byUnitState = {};
    let opticalCount = 0, radarCount = 0, sigintCount = 0, ghostCount = 0;

    for (let i = 0; i < totalVeh; i++) {
      const v = allVeh[i];
      let cls = "UNSPOTTED_TEMPLATE_GHOST";
      let alpha = 0.16;

      // 1. Optical / FLIR confirmation (weighted by #025 Mojave solar glare & thermal crossover)
      if (v.spotted) {
        cls = "CONFIRMED_OPTICAL";
        alpha = 1.0;
      } else if (opticalObservers.length) {
        for (let oi = 0; oi < opticalObservers.length; oi++) {
          const obs = opticalObservers[oi];
          const d = Math.hypot(v.x - obs.x, v.y - obs.y);
          if (d > obs.maxRangeM) continue;
          const az = bearingDeg(obs.x, obs.y, v.x, v.y);
          const effR = Number(obs.maxRangeM) * (directionalEoMult(t, az) / Math.max(0.4, Math.max(env.eoMult, env.flirMult)));
          if (d <= Math.max(obs.maxRangeM * 0.85, effR)) {
            if (checkDemLos(obs.x, obs.y, v.x, v.y, obs.hObs, 2.5, 180).clear) {
              cls = "CONFIRMED_OPTICAL";
              alpha = 1.0;
              break;
            }
          }
        }
      }

      // 2. SIGINT DF Cross-Fix (#051)
      if (cls === "UNSPOTTED_TEMPLATE_GHOST" && targetableFixes.length) {
        if (fixedUnitIds.has(v.unitId)) {
          cls = "SIGINT_DF_FIX";
          alpha = 0.92;
        } else {
          for (let fi = 0; fi < targetableFixes.length; fi++) {
            const fx = targetableFixes[fi];
            if (fx.fixX !== null && Math.hypot(v.x - fx.fixX, v.y - fx.fixY) <= 650) {
              cls = "SIGINT_DF_FIX";
              alpha = 0.92;
              break;
            }
          }
        }
      }

      // 3. Active Radiating Paired Sentinel Radar Track (#081)
      if (cls === "UNSPOTTED_TEMPLATE_GHOST" && activeSentinels.length && (Number(v.speedKmh || 0) >= 8 || v.pclass === "FIRES_AD")) {
        for (let si = 0; si < activeSentinels.length; si++) {
          const sn = activeSentinels[si];
          const d = Math.hypot(v.x - sn.x, v.y - sn.y);
          if (d <= sn.lowAltDetectKm * 1000) {
            if (checkDemLos(sn.x, sn.y, v.x, v.y, 6.0, 3.0, 260).clear) {
              cls = "RADAR_TRACK";
              alpha = 0.85;
              break;
            }
          }
        }
      }

      if (cls === "CONFIRMED_OPTICAL") opticalCount += 1;
      else if (cls === "SIGINT_DF_FIX") sigintCount += 1;
      else if (cls === "RADAR_TRACK") radarCount += 1;
      else ghostCount += 1;

      byVehIndex[i] = { cls, alpha, unitId: v.unitId };

      if (!byUnitState[v.unitId] || alpha > byUnitState[v.unitId].alpha) {
        byUnitState[v.unitId] = { cls, alpha };
      }
    }

    const confirmedCount = opticalCount + radarCount + sigintCount;
    const pctDetected = totalVeh > 0 ? Math.round((confirmedCount / totalVeh) * 100) : 0;
    const res = {
      active: true,
      groundTruth: false,
      totalVeh,
      confirmedCount,
      opticalCount,
      radarCount,
      sigintCount,
      ghostCount,
      pctDetected,
      byVehIndex,
      byUnitState,
      envOptics: env,
      summaryText: `FOG OF WAR · ${confirmedCount}/${totalVeh} DETECTED (${pctDetected}% · EO:${opticalCount} DF:${sigintCount} RDR:${radarCount})`
    };
    if (cacheKey) { _fowCacheKey = cacheKey; _fowCacheVal = res; }
    return res;
  }

  // ==================== 8. #094 ARRIVAL-TIME ISOCHRONE CONTOURS (H+1 .. H+6) ====================
  function computeArrivalIsochrones(scKeyOpt, spModeOpt) {
    const scKey = scKeyOpt || currentScenarioKey();
    const spMode = spModeOpt || state.spacingMode || "standard";
    const varId = String(state.btgVariant || "MECH_APC_21");
    const cacheKey = `${scKey}|${spMode}|${varId}`;
    if (_isoCache.has(cacheKey)) return _isoCache.get(cacheKey);

    const scObj = getActiveScenarioObj(scKey);
    const spObj = (scObj && scObj.spacing && (scObj.spacing[spMode] || scObj.spacing.standard)) || {};
    const tracks = spObj.serial_tracks || {};
    const variants = (INTEL && INTEL.btg_variants) || {};
    const spdMult = Number((variants[varId] && variants[varId].speed_mult) || 1.0);
    const dtMin = Number((DATA && DATA.meta && DATA.meta.dt_min) || 2);

    const contours = [];
    const hourColors = ["#38bdf8", "#22d3ee", "#34d399", "#fbbf24", "#fb923c", "#f43f5e"];

    for (let h = 1; h <= 6; h++) {
      const tTarget = h * 60;
      const headPts = [];
      const seenAxis = {};

      Object.keys(tracks).forEach((uid) => {
        const tr = tracks[uid];
        if (!tr || !Array.isArray(tr.s_head_by_t) || !tr.axis_id) return;
        const launchMin = Number(tr.launch_min ?? -120);
        const tEff = tTarget > launchMin ? launchMin + (tTarget - launchMin) * spdMult : tTarget;
        const idx = clamp(Math.round((tEff - MIN_T) / dtMin), 0, tr.s_head_by_t.length - 1);
        const sKm = Number(tr.s_head_by_t[idx]);
        if (!Number.isFinite(sKm) || sKm <= 0.2) return;
        if (!seenAxis[tr.axis_id] || sKm > seenAxis[tr.axis_id]) {
          seenAxis[tr.axis_id] = sKm;
        }
      });

      Object.keys(seenAxis).forEach((axId) => {
        const ax = AXES[axId];
        if (!ax || !Array.isArray(ax.pts_sxy) || ax.pts_sxy.length < 2) return;
        const sKm = seenAxis[axId];
        let pt = null;
        if (sampleAxisAtS) {
          const sObj = sampleAxisAtS(axId, sKm);
          if (sObj && Number.isFinite(sObj.x)) pt = { x: sObj.x, y: sObj.y, ux: sObj.ux || 0, uy: sObj.uy || -1 };
        }
        if (!pt) {
          const arr = ax.pts_sxy;
          let lo = 0;
          for (let i = 0; i < arr.length - 1; i++) {
            if (arr[i][0] <= sKm) lo = i; else break;
          }
          const hi = Math.min(arr.length - 1, lo + 1);
          const span = Math.max(1e-6, arr[hi][0] - arr[lo][0]);
          const f = clamp((sKm - arr[lo][0]) / span, 0, 1);
          const x = arr[lo][1] + (arr[hi][1] - arr[lo][1]) * f;
          const y = arr[lo][2] + (arr[hi][2] - arr[lo][2]) * f;
          const dx = arr[hi][1] - arr[lo][1], dy = arr[hi][2] - arr[lo][2];
          const L = Math.hypot(dx, dy) || 1;
          pt = { x, y, ux: dx / L, uy: dy / L };
        }
        headPts.push(pt);
      });

      let ptsXY = [];
      if (headPts.length >= 2) {
        headPts.sort((a, b) => a.x - b.x);
        // Extend left and right wings gently by 900m for clean transverse contour arc
        const first = headPts[0], last = headPts[headPts.length - 1];
        ptsXY.push([Math.round(first.x - 950), Math.round(first.y + 350)]);
        headPts.forEach((p) => ptsXY.push([Math.round(p.x), Math.round(p.y)]));
        ptsXY.push([Math.round(last.x + 950), Math.round(last.y + 350)]);
      } else if (headPts.length === 1) {
        const p = headPts[0];
        const nx = -p.uy, ny = p.ux;
        const halfW = 2400;
        for (let k = -3; k <= 3; k++) {
          const u = k / 3.0;
          const bow = -Math.pow(u, 2) * 550;
          ptsXY.push([Math.round(p.x + nx * halfW * u + p.ux * bow), Math.round(p.y + ny * halfW * u + p.uy * bow)]);
        }
      } else {
        // Fallback corridor-based synthetic hourly wave if tracks empty
        const corr = ecoaCorridorBase(scKey);
        const cx = corr === "ECOA2" ? 548500 : (corr === "ECOA3" ? 544500 : 546500);
        const yBase = YMAX - 4000 - h * 5200;
        for (let k = -2; k <= 2; k++) {
          ptsXY.push([Math.round(cx + k * 2200), Math.round(clamp(yBase + Math.abs(k) * 450, YMIN + 1500, YMAX - 1500))]);
        }
      }

      const mid = ptsXY[Math.floor(ptsXY.length / 2)];
      contours.push({
        hour: h,
        label: `H+${h}:00`,
        shortLabel: `H+${h}`,
        tMin: tTarget,
        color: hourColors[(h - 1) % hourColors.length],
        ptsXY,
        anchorXY: mid,
        mgrs: utmToMgrs8(mid[0], mid[1]),
        axisCount: headPts.length
      });
    }

    _isoCache.set(cacheKey, contours);
    return contours;
  }

  // ==================== CANVAS RENDER HOOKS (< 1.5 ms/frame total!) ====================
  function drawIsvMobilityEdge(c, frameData) {
    if (!c || !step3State.isvEdgeOn) return;
    const adv = computeIsvTerrainAdvantage();
    if (!adv || !adv.computed) return;

    c.save();
    // 1. Blit pre-rendered 18°-26° ISV Bench & Wadi canvas in 1 GPU call (<0.2 ms!)
    if (_isvBenchCanvas) {
      const tl = worldToScreen(adv.xmin, adv.ymax);
      const br = worldToScreen(adv.xmax, adv.ymin);
      c.globalAlpha = 0.72;
      c.imageSmoothingEnabled = true;
      c.drawImage(_isvBenchCanvas, tl[0], tl[1], br[0] - tl[0], br[1] - tl[1]);
    } else if (adv.benchSamples.length) {
      c.fillStyle = "rgba(16, 185, 129, 0.28)";
      const sz = Math.max(3, 180 * pxPerM());
      for (let i = 0; i < adv.benchSamples.length; i++) {
        const sp = worldToScreen(adv.benchSamples[i].x, adv.benchSamples[i].y);
        c.fillRect(sp[0] - sz * 0.5, sp[1] - sz * 0.5, sz, sz);
      }
    }

    // 2. #012 Incised-Wadi Defilade Infiltration Network channels
    c.globalAlpha = 0.90;
    c.strokeStyle = "#22d3ee";
    c.lineWidth = Math.max(1.2, Math.min(2.6, 1.1 + cam.zoom * 0.3));
    c.setLineDash([5, 4]);
    for (let wi = 0; wi < adv.wadiPaths.length; wi++) {
      const pts = adv.wadiPaths[wi].ptsXY;
      if (!pts || pts.length < 2) continue;
      c.beginPath();
      const s0 = worldToScreen(pts[0][0], pts[0][1]);
      c.moveTo(s0[0], s0[1]);
      for (let pi = 1; pi < pts.length; pi++) {
        const sp = worldToScreen(pts[pi][0], pts[pi][1]);
        c.lineTo(sp[0], sp[1]);
      }
      c.stroke();
    }
    c.setLineDash([]);

    // 3. #015 ATGM Tripod Crag-Perch markers (Javelin / Kornet >= 3.5 km)
    for (let pi = 0; pi < adv.atgmPerches.length; pi++) {
      const p = adv.atgmPerches[pi];
      const sp = worldToScreen(p.x, p.y);
      c.save();
      c.translate(sp[0], sp[1]);
      // Crisp emerald/gold tripod triangle
      c.beginPath();
      c.moveTo(0, -6.5); c.lineTo(5.8, 4.5); c.lineTo(-5.8, 4.5); c.closePath();
      c.fillStyle = "rgba(6, 78, 59, 0.92)";
      c.fill();
      c.strokeStyle = "#34d399";
      c.lineWidth = 1.6;
      c.stroke();
      if (cam.zoom >= 2.2) {
        c.font = "800 8.8px ui-monospace, Menlo, monospace";
        c.fillStyle = "#a7f3d0";
        c.textAlign = "center";
        c.fillText(`ATGM ${p.slopeDeg}°/${p.maxLosKm}k`, 0, -9.5);
      }
      c.restore();
    }
    c.restore();
  }

  function drawTlsDfTriangulation(c, frameData) {
    if (!c || !step3State.mfrcTlsActive || !step3State.mfrcTeams.length) return;
    const t = Number(state.currentT || 0);
    const res = evaluateTlsDfTriangulation(t, frameData);
    const sPx = pxPerM();

    c.save();
    // 1. Draw DF Lines-of-Bearing (LOBs)
    res.lobs.forEach((lob) => {
      const p0 = worldToScreen(lob.tx, lob.ty);
      const p1 = worldToScreen(lob.ex, lob.ey);
      c.beginPath();
      c.moveTo(p0[0], p0[1]);
      c.lineTo(p1[0], p1[1]);
      c.strokeStyle = "rgba(56, 189, 248, 0.52)";
      c.lineWidth = 1.35;
      c.setLineDash([7, 5]);
      c.stroke();
    });
    c.setLineDash([]);

    // 2. Draw Triangulated CEP Cross-Fix Ellipses vs Single-Team LOB Tags
    res.fixes.forEach((fx) => {
      if (fx.fixX !== null && fx.fixY !== null && fx.semiMajorM) {
        const sp = worldToScreen(fx.fixX, fx.fixY);
        const rxPx = Math.max(8, Math.min(48, fx.semiMajorM * sPx));
        const ryPx = Math.max(6, Math.min(36, fx.semiMinorM * sPx));
        c.save();
        c.translate(sp[0], sp[1]);
        c.rotate(-fx.rotRad);
        c.beginPath();
        c.ellipse(0, 0, rxPx, ryPx, 0, 0, Math.PI * 2);
        c.fillStyle = fx.targetable ? "rgba(244, 63, 94, 0.22)" : "rgba(245, 158, 11, 0.18)";
        c.fill();
        c.strokeStyle = fx.targetable ? "#fb7185" : "#fbbf24";
        c.lineWidth = 2.0;
        c.stroke();
        c.restore();

        // Crosshair + concise label
        c.beginPath();
        c.moveTo(sp[0] - 6, sp[1]); c.lineTo(sp[0] + 6, sp[1]);
        c.moveTo(sp[0], sp[1] - 6); c.lineTo(sp[0], sp[1] + 6);
        c.strokeStyle = "#fde047"; c.lineWidth = 1.4; c.stroke();
        c.font = "800 9.2px ui-monospace, Menlo, monospace";
        c.fillStyle = fx.targetable ? "#ffe4e6" : "#fef3c7";
        c.textAlign = "center";
        c.fillText(`${fx.emitterId.replace(/_/g, " ").slice(0, 12)} · CEP ${fx.cepM}m`, sp[0], sp[1] - Math.max(10, ryPx + 5));
      } else if (fx.fixStatus === "LOB_ONLY") {
        const sp = worldToScreen(fx.trueX, fx.trueY);
        c.font = "800 8.8px ui-monospace, Menlo, monospace";
        c.fillStyle = "#7dd3fc";
        c.textAlign = "center";
        c.fillText("LOB ONLY (NO GRID)", sp[0], sp[1] - 10);
      }
    });

    // 3. Draw Dismounted 81st MFRC TLS-BCT Teams
    res.teams.forEach((tm) => {
      const sp = worldToScreen(tm.x, tm.y);
      c.save();
      c.translate(sp[0], sp[1]);
      c.beginPath();
      c.rect(-6, -6, 12, 12);
      c.fillStyle = "rgba(12, 74, 110, 0.95)";
      c.fill();
      c.strokeStyle = "#38bdf8";
      c.lineWidth = 1.8;
      c.stroke();
      // Antenna mast tick
      c.beginPath(); c.moveTo(0, -6); c.lineTo(0, -13); c.moveTo(-4, -10); c.lineTo(4, -10);
      c.strokeStyle = "#7dd3fc"; c.lineWidth = 1.4; c.stroke();
      c.font = "800 9px ui-monospace, Menlo, monospace";
      c.fillStyle = "#e0f2fe";
      c.textAlign = "center";
      c.fillText(tm.short || tm.id, 0, 16);
      c.restore();
    });
    c.restore();
  }

  function drawSentinelBlinkOverlay(c, frameData) {
    if (!c || !state.blueSentinelsOn) return;
    const blink = evaluateSentinelBlinkState(state.currentT);
    c.save();
    blink.sentinels.forEach((sn) => {
      const sp = worldToScreen(sn.x, sn.y);
      c.save();
      c.translate(sp[0], sp[1]);
      c.beginPath();
      c.arc(0, 0, sn.radiating ? 15 : 10, 0, Math.PI * 2);
      if (sn.counterfireWarning) {
        c.fillStyle = "rgba(239, 68, 68, 0.28)";
        c.strokeStyle = "#ef4444";
        c.lineWidth = 2.4;
      } else if (sn.radiating) {
        c.fillStyle = "rgba(56, 189, 248, 0.22)";
        c.strokeStyle = "#38bdf8";
        c.lineWidth = 2.0;
      } else {
        c.fillStyle = "rgba(100, 116, 139, 0.16)";
        c.strokeStyle = "#94a3b8";
        c.lineWidth = 1.3;
        c.setLineDash([4, 3]);
      }
      c.fill();
      c.stroke();
      c.setLineDash([]);
      c.font = "800 9px ui-monospace, Menlo, monospace";
      c.textAlign = "center";
      c.fillStyle = sn.counterfireWarning ? "#fecaca" : (sn.radiating ? "#bae6fd" : "#cbd5e1");
      const tag = sn.counterfireWarning
        ? `⚠ BM-21 WARN (${Math.round(sn.continuousOnMin)}m)`
        : (sn.radiating ? `BLINK ON · ${Math.round(sn.elapsedMin)}/${blink.cycleMin}m` : `DARK · NEXT ${Math.round(sn.remainingMin)}m`);
      c.fillText(tag, 0, -19);
      c.restore();
    });
    c.restore();
  }

  function drawLoiteringAndBlueSuasCorridors(c, frameData) {
    if (!c || !step3State.isvEdgeOn) return;
    const geom = computeSuasAndLancetGeometry(currentScenarioKey(), frameData);
    const sPx = pxPerM();

    c.save();
    // 1. #043 ZALA / Lancet-3 Patrol Boxes
    if (Number(state.currentT || 0) >= 60) {
      geom.lancetBoxes.forEach((b) => {
        const sp = worldToScreen(b.cx, b.cy);
        const wPx = Math.max(26, b.wM * sPx);
        const hPx = Math.max(18, b.hM * sPx);
        c.save();
        c.translate(sp[0], sp[1]);
        c.rotate((b.rotDeg * Math.PI) / 180.0);
        c.fillStyle = b.degraded ? "rgba(148, 163, 184, 0.08)" : "rgba(249, 115, 22, 0.11)";
        c.fillRect(-wPx * 0.5, -hPx * 0.5, wPx, hPx);
        c.strokeStyle = b.degraded ? "#94a3b8" : "#fb923c";
        c.lineWidth = 1.7;
        c.setLineDash([6, 4]);
        c.strokeRect(-wPx * 0.5, -hPx * 0.5, wPx, hPx);
        c.setLineDash([]);
        c.font = "800 8.8px ui-monospace, Menlo, monospace";
        c.fillStyle = b.degraded ? "#cbd5e1" : "#ffedd5";
        c.textAlign = "center";
        c.fillText(b.degraded ? "LANCET-3 (EW DEGRADED)" : "ZALA / LANCET-3 HK", 0, -hPx * 0.5 - 5);
        c.restore();
      });
    }

    // 2. #046 Blue Puma / Ghost-X 100m AGL Safe ISR Corridor
    const cor = geom.blueSuasCorridor;
    if (cor && Array.isArray(cor.pts) && cor.pts.length >= 2) {
      c.beginPath();
      const s0 = worldToScreen(cor.pts[0].x, cor.pts[0].y);
      c.moveTo(s0[0], s0[1]);
      for (let i = 1; i < cor.pts.length; i++) {
        const sp = worldToScreen(cor.pts[i].x, cor.pts[i].y);
        c.lineTo(sp[0], sp[1]);
      }
      c.strokeStyle = "rgba(6, 11, 20, 0.72)";
      c.lineWidth = 4.2;
      c.stroke();
      c.strokeStyle = cor.shoradAbortSafe ? "#38bdf8" : "#fbbf24";
      c.lineWidth = 2.1;
      c.setLineDash([8, 4]);
      c.stroke();
      c.setLineDash([]);

      const mid = cor.pts[Math.floor(cor.pts.length / 2)];
      const msp = worldToScreen(mid.x, mid.y);
      c.font = "800 9px ui-monospace, Menlo, monospace";
      c.fillStyle = "#bae6fd";
      c.textAlign = "center";
      c.fillText(`PUMA/GHOST-X 100m AGL (${cor.shadowCoveragePct}% MASKED)`, msp[0], msp[1] - 9);
    }
    c.restore();
  }

  function drawUnguardedSeams(c, frameData) {
    if (!c || !step3State.isvEdgeOn) return;
    const ev = evaluateCulminationAndSeams(state.currentT, frameData);
    if (!ev.unguardedSeams.length) return;
    c.save();
    ev.unguardedSeams.slice(0, 10).forEach((sm) => {
      const sp = worldToScreen(sm.x, sm.y);
      c.beginPath();
      c.arc(sp[0], sp[1], 8.5, 0, Math.PI * 2);
      c.fillStyle = "rgba(250, 204, 21, 0.24)";
      c.fill();
      c.strokeStyle = "#fde047";
      c.lineWidth = 1.8;
      c.setLineDash([3, 2]);
      c.stroke();
      c.setLineDash([]);
      if (cam.zoom >= 1.6) {
        c.font = "800 8.6px ui-monospace, Menlo, monospace";
        c.fillStyle = "#fef08a";
        c.textAlign = "center";
        c.fillText("OPEN BREACH SEAM", sp[0], sp[1] - 11);
      }
    });
    c.restore();
  }

  function drawArrivalIsochrones(c, frameData) {
    if (!c || !step3State.arrivalIsochronesOn) return;
    const contours = computeArrivalIsochrones(currentScenarioKey(), state.spacingMode);
    c.save();
    contours.forEach((ct) => {
      if (!Array.isArray(ct.ptsXY) || ct.ptsXY.length < 2) return;
      c.beginPath();
      const s0 = worldToScreen(ct.ptsXY[0][0], ct.ptsXY[0][1]);
      c.moveTo(s0[0], s0[1]);
      for (let i = 1; i < ct.ptsXY.length; i++) {
        const sp = worldToScreen(ct.ptsXY[i][0], ct.ptsXY[i][1]);
        c.lineTo(sp[0], sp[1]);
      }
      c.strokeStyle = "rgba(6, 11, 20, 0.65)";
      c.lineWidth = 3.2;
      c.stroke();
      c.strokeStyle = ct.color;
      c.lineWidth = 1.65;
      c.setLineDash([9, 6]);
      c.stroke();
      c.setLineDash([]);

      const ep = worldToScreen(ct.ptsXY[ct.ptsXY.length - 1][0], ct.ptsXY[ct.ptsXY.length - 1][1]);
      c.font = "900 9.4px ui-monospace, Menlo, monospace";
      c.fillStyle = ct.color;
      c.textAlign = "left";
      c.fillText(ct.label, ep[0] + 5, ep[1] + 3);
    });
    c.restore();
  }

  // Master convenience hooks for wb-integrator
  function drawAllStep3Underlays(c, frameData) {
    drawIsvMobilityEdge(c, frameData);
    drawArrivalIsochrones(c, frameData);
    drawLoiteringAndBlueSuasCorridors(c, frameData);
  }
  function drawAllStep3Overlays(c, frameData) {
    drawUnguardedSeams(c, frameData);
    drawSentinelBlinkOverlay(c, frameData);
    drawTlsDfTriangulation(c, frameData);
  }

  // ==================== TOGGLES & UNIFIED TELEMETRY ====================
  function setFogOfWar(flag) {
    step3State.fogOfWarOn = (flag !== undefined) ? Boolean(flag) : !step3State.fogOfWarOn;
    state.fogOfWarOn = step3State.fogOfWarOn;
    _fowCacheKey = "";
    toast(step3State.fogOfWarOn ? "S2 Fog of War ON (Sensor-Confirmed Only)" : "Ground Truth View ON (100% OPFOR Visible)");
    triggerRenderAll();
    return step3State.fogOfWarOn;
  }
  function setIsvEdge(flag) {
    step3State.isvEdgeOn = (flag !== undefined) ? Boolean(flag) : !step3State.isvEdgeOn;
    state.isvEdgeOn = step3State.isvEdgeOn;
    if (step3State.isvEdgeOn) computeIsvTerrainAdvantage();
    toast(step3State.isvEdgeOn ? "81st ISV >18° Edge, Wadis & Safe sUAS ON" : "81st ISV Edge Overlay OFF");
    triggerRenderFrame();
    return step3State.isvEdgeOn;
  }
  function setArrivalIsochrones(flag) {
    step3State.arrivalIsochronesOn = (flag !== undefined) ? Boolean(flag) : !step3State.arrivalIsochronesOn;
    state.arrivalIsochronesOn = step3State.arrivalIsochronesOn;
    toast(step3State.arrivalIsochronesOn ? "OPFOR Arrival Isochrones (H+1..H+6) ON" : "Arrival Isochrones OFF");
    triggerRenderFrame();
    return step3State.arrivalIsochronesOn;
  }
  function setSentinelContinuousMode(flag, overrideMin) {
    step3State.sentinelContinuousMode = Boolean(flag);
    step3State.sentinelContinuousMinOverride = Number.isFinite(Number(overrideMin)) ? Number(overrideMin) : null;
    triggerRenderFrame();
    return step3State.sentinelContinuousMode;
  }

  function getStep3Telemetry(tQuery, frameData) {
    const t = Number.isFinite(Number(tQuery)) ? Number(tQuery) : Number(state.currentT || 0);
    const env = evaluateEnvironmentOptics(t);
    const blink = evaluateSentinelBlinkState(t);
    const tls = evaluateTlsDfTriangulation(t, frameData);
    const culm = evaluateCulminationAndSeams(t, frameData);
    const fow = classifyFogOfWarVisibility(frameData, { tQuery: t });
    const adv = _isvAdvCache || { computed: false, benchAreaKm2: 0, wadiPaths: [], atgmPerches: [] };
    return {
      fogOfWarOn: step3State.fogOfWarOn,
      isvEdgeOn: step3State.isvEdgeOn,
      arrivalIsochronesOn: step3State.arrivalIsochronesOn,
      mfrcTlsActive: step3State.mfrcTlsActive,
      mfrcTeamCount: step3State.mfrcTeams.length,
      envOptics: env,
      sentinelBlink: {
        cycleMin: blink.cycleMin,
        activeId: blink.sentinels[blink.activeIdx] ? blink.sentinels[blink.activeIdx].id : null,
        anyWarning: blink.anyWarning
      },
      tlsDf: {
        activeTeams: tls.activeTeams,
        lobCount: tls.lobs.length,
        targetableCount: tls.targetableCount,
        lobOnlyCount: tls.lobOnlyCount
      },
      culmination: culm.culmination,
      unguardedSeamCount: culm.unguardedSeams.length,
      fow: {
        active: fow.active,
        confirmedCount: fow.confirmedCount,
        totalVeh: fow.totalVeh,
        pctDetected: fow.pctDetected,
        summaryText: fow.summaryText
      },
      isvAdvantage: {
        computed: adv.computed,
        benchAreaKm2: adv.benchAreaKm2 || 0,
        wadiPathCount: Array.isArray(adv.wadiPaths) ? adv.wadiPaths.length : 0,
        atgmPerchCount: Array.isArray(adv.atgmPerches) ? adv.atgmPerches.length : 0
      }
    };
  }

  return {
    state: step3State,
    // Controls
    setFogOfWar,
    setIsvEdge,
    setArrivalIsochrones,
    setSentinelContinuousMode,
    deployMfrcTlsPreset,
    clearMfrcTlsPreset,
    // Evaluators
    computeIsvTerrainAdvantage,
    evaluateEnvironmentOptics,
    directionalEoMult,
    evaluateEmitterDutyCycles,
    evaluateTlsDfTriangulation,
    evaluateSentinelBlinkState,
    computeSuasAndLancetGeometry,
    evaluateCulminationAndSeams,
    classifyFogOfWarVisibility,
    computeArrivalIsochrones,
    getStep3Telemetry,
    // Draw hooks
    drawIsvMobilityEdge,
    drawTlsDfTriangulation,
    drawSentinelBlinkOverlay,
    drawLoiteringAndBlueSuasCorridors,
    drawUnguardedSeams,
    drawArrivalIsochrones,
    drawAllStep3Underlays,
    drawAllStep3Overlays
  };
};
"""


def get_step3_isv_s2_edge_js() -> str:
    """Return zero-CDN ES6 JS defining window.__createStep3IsvS2Edge(ctx)."""
    return _STEP3_JS
