"""Step 1 Workbench Extension: Silent Cohort, Platoon, Wadi, Dismount & Breach Physics.

Implements all 10 Step-1 Silent Physics layers (0 new UI checkboxes):
  - #001 Car-Following Convoy Accordion (IDM asymmetric speed-dependent headway)
  - #002 Platoon-Leader Local-Frame Tethering (35% rotated wedge/echelon blend)
  - #003 Wadi-Ford & Culvert Micro-Slowdowns (0.58x throttle + 30% lateral ford pinch)
  - #004 Dismount Ramp-Drop Halt (25 s = 0.42 min stationary ramp-drop before squad fan-out)
  - #005 Berm Jockeying Crawl (5.5 km/h final hull-down military-crest creep, 0.82 <= uBp < 0.996)
  - #014 Continuous Military-Crest Verification (45m rear skyline anti-silhouetting check)
  - #024 Turret-Down (1.9m) vs Hull-Down (2.3m) Micro-IV Exposure percentages
  - #036 High-Angle Mortar/Howitzer Canyon Crest-Clearance (300m DEM raycast along bearing_deg)
  - #044 Doctrinal UAS Airframe Sortie-Rotation (12 alloc / 5-7 op / 3 steady vs 5 surge, 180m shifts)
  - #047 Orlan GCS-to-Drone UHF Link Horizon (8m KamAZ mast to 1200m orbit DEM LOS)
  - #063 UR-77 / IMR-3M / KMT Single-Lane 6m Breach-Mouth Funnel (380m funnel, <=6m lane, 14 km/h)
"""

from __future__ import annotations


STEP1_COHORT_PHYSICS_JS = r"""
(function() {
  "use strict";

  const rootObj = typeof window !== "undefined" ? window : globalThis;

  rootObj.__createStep1CohortPhysics = function __createStep1CohortPhysics(ctx) {
    const C = ctx || {};

    function fallbackSmoothRamp(x, e0, e1) {
      const u = Math.max(0.0, Math.min(1.0, (Number(x) - Number(e0)) / Math.max(1e-6, Number(e1) - Number(e0))));
      return u * u * (3.0 - 2.0 * u);
    }

    function fallbackWrapAnglePi(a) {
      let r = (Number(a) + Math.PI) % (Math.PI * 2.0);
      if (r < 0) r += Math.PI * 2.0;
      return r - Math.PI;
    }

    function fallbackEcoaPosture(ecoa) {
      const s = String(ecoa || "").toUpperCase();
      if (s.indexOf("_DISP") >= 0 || s.indexOf("DISPERSED") >= 0) return "DISPERSED_ATK";
      if (s.indexOf("_INT") >= 0 || s.indexOf("INTEGRATED") >= 0) return "INTEGRATED_ATK";
      if (s.indexOf("_MOB") >= 0 || s.indexOf("MOBILE") >= 0 || s.indexOf("FORCE") >= 0) return "MOBILE";
      return "AREA";
    }

    function fallbackEcoaCorridorBase(ecoa) {
      const s = String(ecoa || "ECOA1").toUpperCase();
      if (s.indexOf("ECOA3") >= 0 || s.indexOf("GRANITE") >= 0 || s.indexOf("NORTH") >= 0) return "ECOA3";
      if (s.indexOf("ECOA2") >= 0 || s.indexOf("WHALE") >= 0 || s.indexOf("SOUTH") >= 0) return "ECOA2";
      return "ECOA1";
    }

    function fallbackSampleTerrain(ux, uy) {
      const tg = C.TG;
      if (!tg || !tg.elev) {
        return { elevM: 760.0, slopeDeg: 3.5, surfIdx: 1, surfLabel: "Desert Pavement", distMsrM: 1200, valid: false };
      }
      const fx = ((Number(ux) - tg.xmin) / Math.max(1.0, tg.xmax - tg.xmin)) * (tg.nx - 1);
      const fy = ((tg.ymax - Number(uy)) / Math.max(1.0, tg.ymax - tg.ymin)) * (tg.ny - 1);
      if (!Number.isFinite(fx) || !Number.isFinite(fy) || fx < 0 || fx > tg.nx - 1 || fy < 0 || fy > tg.ny - 1) {
        return { elevM: 760.0, slopeDeg: 3.5, surfIdx: 1, surfLabel: "Outside Grid", distMsrM: 2500, valid: false };
      }
      const ix0 = Math.floor(fx), iy0 = Math.floor(fy);
      const ix1 = Math.min(tg.nx - 1, ix0 + 1), iy1 = Math.min(tg.ny - 1, iy0 + 1);
      const tx = fx - ix0, ty = fy - iy0, itx = 1.0 - tx, ity = 1.0 - ty;
      const i00 = iy0 * tg.nx + ix0, i10 = iy0 * tg.nx + ix1;
      const i01 = iy1 * tg.nx + ix0, i11 = iy1 * tg.nx + ix1;
      const elevM = (tg.elev[i00] * itx + tg.elev[i10] * tx) * ity + (tg.elev[i01] * itx + tg.elev[i11] * tx) * ty;
      let slopeDeg = 3.5;
      if (tg.slope) {
        slopeDeg = (tg.slope[i00] * itx + tg.slope[i10] * tx) * ity + (tg.slope[i01] * itx + tg.slope[i11] * tx) * ty;
      }
      const nIdx = Math.round(fy) * tg.nx + Math.round(fx);
      const surfIdx = tg.surf ? tg.surf[nIdx] : 1;
      const distMsrM = tg.distMsrM ? tg.distMsrM[nIdx] : 1200;
      return { elevM, slopeDeg, surfIdx, distMsrM, valid: true };
    }

    const smoothRampFn = typeof C.smoothRamp === "function" ? C.smoothRamp : fallbackSmoothRamp;
    const wrapAnglePiFn = typeof C.wrapAnglePi === "function" ? C.wrapAnglePi : fallbackWrapAnglePi;
    const ecoaPostureFn = typeof C.ecoaPosture === "function" ? C.ecoaPosture : fallbackEcoaPosture;
    const ecoaBaseFn = typeof C.ecoaCorridorBase === "function" ? C.ecoaCorridorBase : fallbackEcoaCorridorBase;

    function sampleTerrainSafe(x, y) {
      const fn = typeof C.sampleTerrain === "function" ? C.sampleTerrain : fallbackSampleTerrain;
      const r = fn(Number(x) || 0, Number(y) || 0);
      if (!r || !Number.isFinite(Number(r.elevM))) {
        return { elevM: 760.0, slopeDeg: 3.5, surfIdx: 1, distMsrM: 1200, valid: false };
      }
      return {
        elevM: Number(r.elevM),
        slopeDeg: Number.isFinite(Number(r.slopeDeg)) ? Number(r.slopeDeg) : 3.5,
        surfIdx: Number.isFinite(Number(r.surfIdx)) ? Number(r.surfIdx) : 1,
        distMsrM: Number.isFinite(Number(r.distMsrM)) ? Number(r.distMsrM) : 1200,
        valid: r.valid !== false
      };
    }

    function checkDemLosSafe(x0, y0, x1, y1, hObs, hTgt, stepM) {
      if (typeof C.checkDemLos === "function") {
        const res = C.checkDemLos(x0, y0, x1, y1, hObs, hTgt, stepM);
        if (res && typeof res.clear === "boolean") return res;
      }
      const distM = Math.hypot(x1 - x0, y1 - y0);
      const t0 = sampleTerrainSafe(x0, y0);
      const t1 = sampleTerrainSafe(x1, y1);
      if (!Number.isFinite(distM) || distM < 160.0) {
        return { clear: true, blockDistKm: null, distKm: (distM || 0) / 1000.0, elev0: t0.elevM, elev1: t1.elevM };
      }
      const z0 = t0.elevM + Number(hObs ?? 4.0);
      const z1 = t1.elevM + Number(hTgt ?? 2.5);
      const st = Math.max(4, Math.ceil(distM / Math.max(15.0, Number(stepM || 75.0))));
      for (let i = 1; i < st; i++) {
        const f = i / st;
        const dHere = distM * f;
        if (dHere < 160.0) continue;
        const sx = x0 + (x1 - x0) * f;
        const sy = y0 + (y1 - y0) * f;
        const rayZ = z0 + (z1 - z0) * f - 0.000000078 * dHere * (distM - dHere);
        const terrZ = sampleTerrainSafe(sx, sy).elevM;
        if (terrZ > rayZ + 0.6) {
          return { clear: false, blockDistKm: dHere / 1000.0, distKm: distM / 1000.0, elev0: t0.elevM, elev1: t1.elevM };
        }
      }
      return { clear: true, blockDistKm: null, distKm: distM / 1000.0, elev0: t0.elevM, elev1: t1.elevM };
    }

    function nowMs() {
      if (typeof performance !== "undefined" && performance && typeof performance.now === "function") {
        return performance.now();
      }
      return Date.now();
    }

    function normVec(uxIn, uyIn, fbX, fbY) {
      const rx = Number(uxIn), ry = Number(uyIn);
      if (Number.isFinite(rx) && Number.isFinite(ry)) {
        const L = Math.hypot(rx, ry);
        if (L > 1e-6) return [rx / L, ry / L];
      }
      const dx = Number.isFinite(Number(fbX)) ? Number(fbX) : 1.0;
      const dy = Number.isFinite(Number(fbY)) ? Number(fbY) : 0.0;
      const dL = Math.hypot(dx, dy) || 1.0;
      return [dx / dL, dy / dL];
    }

    // Probe once whether ctx.sampleTerrain matches direct zero-allocation TG bilinear reader
    const canUseDirectTg = (() => {
      const tg = C.TG;
      if (!tg || !tg.elev || !(tg.nx > 1) || !(tg.ny > 1)) return false;
      if (typeof C.sampleTerrain !== "function") return true;
      const mx = 0.5 * (Number(tg.xmin) + Number(tg.xmax));
      const my = 0.5 * (Number(tg.ymin) + Number(tg.ymax));
      const s = C.sampleTerrain(mx, my);
      const fb = fallbackSampleTerrain(mx, my);
      if (!s || !Number.isFinite(Number(s.elevM))) return true;
      return Math.abs(Number(s.elevM) - fb.elevM) < 0.25 && Number(s.surfIdx ?? 1) === fb.surfIdx;
    })();

    function fastTgElev(x, y) {
      const tg = C.TG;
      const nx = tg.nx, ny = tg.ny;
      const fx = ((x - tg.xmin) / (tg.xmax - tg.xmin)) * (nx - 1);
      const fy = ((tg.ymax - y) / (tg.ymax - tg.ymin)) * (ny - 1);
      if (fx < 0 || fx > nx - 1 || fy < 0 || fy > ny - 1) return 760.0;
      const ix0 = fx | 0, iy0 = fy | 0;
      const ix1 = ix0 + 1 < nx ? ix0 + 1 : nx - 1;
      const iy1 = iy0 + 1 < ny ? iy0 + 1 : ny - 1;
      const tx = fx - ix0, ty = fy - iy0, itx = 1.0 - tx, ity = 1.0 - ty;
      const r0 = iy0 * nx, r1 = iy1 * nx;
      const e = tg.elev;
      return (e[r0 + ix0] * itx + e[r0 + ix1] * tx) * ity + (e[r1 + ix0] * itx + e[r1 + ix1] * tx) * ty;
    }

    function fastTgSurfBilinear(x, y, targetClass) {
      const tg = C.TG;
      if (!tg.surf) return 0.0;
      const nx = tg.nx, ny = tg.ny;
      const fx = ((x - tg.xmin) / (tg.xmax - tg.xmin)) * (nx - 1);
      const fy = ((tg.ymax - y) / (tg.ymax - tg.ymin)) * (ny - 1);
      if (fx < 0 || fx > nx - 1 || fy < 0 || fy > ny - 1) return 0.0;
      const ix0 = fx | 0, iy0 = fy | 0;
      const ix1 = ix0 + 1 < nx ? ix0 + 1 : nx - 1;
      const iy1 = iy0 + 1 < ny ? iy0 + 1 : ny - 1;
      const tx = fx - ix0, ty = fy - iy0, itx = 1.0 - tx, ity = 1.0 - ty;
      const r0 = iy0 * nx, r1 = iy1 * nx;
      const s = tg.surf;
      const s00 = s[r0 + ix0] === targetClass ? 1.0 : 0.0;
      const s10 = s[r0 + ix1] === targetClass ? 1.0 : 0.0;
      const s01 = s[r1 + ix0] === targetClass ? 1.0 : 0.0;
      const s11 = s[r1 + ix1] === targetClass ? 1.0 : 0.0;
      return (s00 * itx + s10 * tx) * ity + (s01 * itx + s11 * tx) * ty;
    }

    function readElevFast(x, y) {
      if (canUseDirectTg) return fastTgElev(x, y);
      return sampleTerrainSafe(x, y).elevM;
    }

    function readSurfFracFast(x, y, targetClass) {
      if (canUseDirectTg) return fastTgSurfBilinear(x, y, targetClass);
      const s0 = sampleTerrainSafe(x, y).surfIdx === targetClass ? 1.0 : 0.0;
      const s1 = sampleTerrainSafe(x + 12.0, y).surfIdx === targetClass ? 1.0 : 0.0;
      const s2 = sampleTerrainSafe(x - 12.0, y).surfIdx === targetClass ? 1.0 : 0.0;
      const s3 = sampleTerrainSafe(x, y + 12.0).surfIdx === targetClass ? 1.0 : 0.0;
      const s4 = sampleTerrainSafe(x, y - 12.0).surfIdx === targetClass ? 1.0 : 0.0;
      return s0 * 0.40 + (s1 + s2 + s3 + s4) * 0.15;
    }

    // Internal caches for <1.2 ms/frame execution across 463 vehicles
    const _breachCache = new Map();
    const _bpMicroIvCache = new Map();
    const _paaCrestCache = new Map();
    let _narrowGatesCache = null;
    let _narrowGatesSrcLen = -1;

    const _lastTelemetry = {
      cohort: null,
      dismountSample: null,
      bpPaa: null,
      uas: null
    };

    function clearCaches() {
      _breachCache.clear();
      _bpMicroIvCache.clear();
      _paaCrestCache.clear();
      _narrowGatesCache = null;
      _narrowGatesSrcLen = -1;
    }

    function resolveActiveScenarioKey(scKeyIn) {
      if (scKeyIn && typeof scKeyIn === "string") return scKeyIn;
      if (typeof C.currentScenarioKey === "function") {
        const k = C.currentScenarioKey();
        if (k) return String(k);
      }
      if (C.state && C.state.ecoa) {
        const pref = C.state.originMode === "SCENARIO_OPORD" ? "OPORD" : "NTC";
        return pref + "_" + String(C.state.ecoa);
      }
      const scMap = C.SCENARIOS || (C.DATA && C.DATA.scenarios) || {};
      const keys = Object.keys(scMap);
      return keys.length ? keys[0] : "OPORD_ECOA1";
    }

    function isIntegratedAttackScenario(scKey) {
      if (/_INT$/i.test(String(scKey || "")) || /INTEGRATED/i.test(String(scKey || ""))) return true;
      if (ecoaPostureFn(scKey) === "INTEGRATED_ATK") return true;
      if (C.state && C.state.ecoa && !scKey && ecoaPostureFn(C.state.ecoa) === "INTEGRATED_ATK") return true;
      const scMap = C.SCENARIOS || (C.DATA && C.DATA.scenarios) || {};
      const sc = scMap[scKey];
      const dgPosture = sc && sc.defense_graphics && sc.defense_graphics.posture;
      if (String(dgPosture || "").toUpperCase() === "INTEGRATED_ATK") return true;
      return false;
    }

    function closestPointOnSegments(axPts, p0x, p0y, p1x, p1y) {
      if (!Array.isArray(axPts) || axPts.length < 2) return null;
      const bdx = p1x - p0x, bdy = p1y - p0y;
      const bLen2 = Math.max(1e-6, bdx * bdx + bdy * bdy);
      let bestD = 1e9, bestRes = null;

      for (let i = 0; i < axPts.length - 1; i++) {
        const a = axPts[i], b = axPts[i + 1];
        const ax0 = Number(a[1]), ay0 = Number(a[2]), as0 = Number(a[0] || 0);
        const ax1 = Number(b[1]), ay1 = Number(b[2]), as1 = Number(b[0] || 0);
        if (!Number.isFinite(ax0) || !Number.isFinite(ay0) || !Number.isFinite(ax1) || !Number.isFinite(ay1)) continue;

        // Check exact 2D segment-segment intersection first
        const rX = ax1 - ax0, rY = ay1 - ay0;
        const denom = rX * bdy - rY * bdx;
        if (Math.abs(denom) > 1e-6) {
          const qpx = p0x - ax0, qpy = p0y - ay0;
          const t = (qpx * bdy - qpy * bdx) / denom;
          const u = (qpx * rY - qpy * rX) / denom;
          if (t >= 0.0 && t <= 1.0 && u >= -0.08 && u <= 1.08) {
            const ix = ax0 + t * rX, iy = ay0 + t * rY;
            const rL = Math.hypot(rX, rY) || 1.0;
            return {
              x: ix, y: iy,
              sKm: as0 + t * (as1 - as0),
              tx: rX / rL, ty: rY / rL,
              distM: 0.0
            };
          }
        }

        // Sample segment midpoint & endpoints against obstacle belt segment
        for (let step = 0; step <= 4; step++) {
          const f = step / 4.0;
          const sx = ax0 + rX * f, sy = ay0 + rY * f;
          const uProj = Math.max(0.0, Math.min(1.0, ((sx - p0x) * bdx + (sy - p0y) * bdy) / bLen2));
          const ox = p0x + uProj * bdx, oy = p0y + uProj * bdy;
          const d = Math.hypot(sx - ox, sy - oy);
          if (d < bestD) {
            bestD = d;
            const rL = Math.hypot(rX, rY) || 1.0;
            bestRes = {
              x: sx, y: sy,
              sKm: as0 + f * (as1 - as0),
              tx: rX / rL, ty: rY / rL,
              distM: d
            };
          }
        }
      }
      return bestRes;
    }

    /* Locate active BREACH-1 mouth(s) & cleared 6m lane frame for INTEGRATED_ATK scenarios (#063) */
    function locateActiveBreach(scKeyIn) {
      const scKey = resolveActiveScenarioKey(scKeyIn);
      if (!isIntegratedAttackScenario(scKey)) return null;

      const scMap = C.SCENARIOS || (C.DATA && C.DATA.scenarios) || {};
      const sc = scMap[scKey] || {};
      const dg = sc.defense_graphics || {};
      const obstacles = Array.isArray(dg.obstacles) ? dg.obstacles : [];
      const cacheKey = scKey + "|" + obstacles.length;
      if (_breachCache.has(cacheKey)) return _breachCache.get(cacheKey);

      let breachOb = null;
      for (let i = 0; i < obstacles.length; i++) {
        const ob = obstacles[i];
        if (!ob) continue;
        const kind = String(ob.kind || "").toUpperCase();
        const idLbl = String((ob.id || "") + " " + (ob.label || ""));
        if (kind === "BREACH_LANE" || /BREACH/i.test(idLbl)) {
          breachOb = ob;
          break;
        }
      }

      const mouths = [];
      const axesMap = C.AXES || (C.DATA && C.DATA.axes) || {};
      const spMap = sc.spacing || {};
      const spKeys = Object.keys(spMap);
      const spObj = (C.state && C.state.spacingMode && spMap[C.state.spacingMode])
        ? spMap[C.state.spacingMode]
        : (spKeys.length ? spMap[spKeys[0]] : {});
      const tracks = (spObj && spObj.serial_tracks) || {};

      let beltLenM = 800.0;
      if (breachOb) {
        let p0 = null, p1 = null, mx = null, my = null;
        if (Array.isArray(breachOb.mouth_xy) && breachOb.mouth_xy.length >= 2) {
          mx = Number(breachOb.mouth_xy[0]);
          my = Number(breachOb.mouth_xy[1]);
        } else if (Array.isArray(breachOb.xy) && breachOb.xy.length >= 2) {
          mx = Number(breachOb.xy[0]);
          my = Number(breachOb.xy[1]);
        }
        if (Array.isArray(breachOb.pts_xy) && breachOb.pts_xy.length >= 2) {
          p0 = breachOb.pts_xy[0];
          p1 = breachOb.pts_xy[breachOb.pts_xy.length - 1];
          beltLenM = Math.max(120.0, Math.hypot(Number(p1[0]) - Number(p0[0]), Number(p1[1]) - Number(p0[1])));
          if (mx === null || !Number.isFinite(mx)) {
            mx = 0.5 * (Number(p0[0]) + Number(p1[0]));
            my = 0.5 * (Number(p0[1]) + Number(p1[1]));
          }
        } else if (Array.isArray(breachOb.pts_xy) && breachOb.pts_xy.length === 1) {
          mx = Number(breachOb.pts_xy[0][0]);
          my = Number(breachOb.pts_xy[0][1]);
        }

        if (Number.isFinite(mx) && Number.isFinite(my)) {
          // Cleared lane axis is perpendicular to obstacle belt p0 -> p1 (defaulting Westward assault [-1, 0])
          let laneTx = -1.0, laneTy = 0.0;
          let p0x = mx, p0y = my, bdx = 0.0, bdy = 1.0, bL2 = 1.0;
          if (p0 && p1) {
            p0x = Number(p0[0]);
            p0y = Number(p0[1]);
            bdx = Number(p1[0]) - p0x;
            bdy = Number(p1[1]) - p0y;
            const bL = Math.hypot(bdx, bdy);
            bL2 = Math.max(1e-6, bdx * bdx + bdy * bdy);
            if (bL >= 5.0) {
              const bux = bdx / bL, buy = bdy / bL;
              laneTx = -buy;
              laneTy = bux;
              if (laneTx > 0.15) {
                laneTx = -laneTx;
                laneTy = -laneTy;
              }
            }
          }
          if (Number.isFinite(Number(breachOb.lane_az_deg))) {
            const rad = ((90.0 - Number(breachOb.lane_az_deg)) * Math.PI) / 180.0;
            laneTx = Math.cos(rad);
            laneTy = Math.sin(rad);
          }

          let throatX = mx;
          let throatY = my;
          let throatS = null;

          // If active assault corridor crosses the BREACH-1 obstacle belt, anchor the single unified 6m cleared throat right at that belt crossing!
          if (p0 && p1 && !(Array.isArray(breachOb.mouth_xy) && breachOb.mouth_xy.length >= 2)) {
            const prefUnits = ["S09", "S05", "S04", "S06", "S11", "S43"];
            let leadAxisId = null;
            for (let ui = 0; ui < prefUnits.length; ui++) {
              const tr = tracks[prefUnits[ui]];
              if (tr && tr.axis_id && axesMap[tr.axis_id]) {
                leadAxisId = tr.axis_id;
                break;
              }
            }
            if (!leadAxisId) {
              const tKeys = Object.keys(tracks);
              for (let ti = 0; ti < tKeys.length; ti++) {
                const aid = tracks[tKeys[ti]] && tracks[tKeys[ti]].axis_id;
                if (aid && axesMap[aid]) { leadAxisId = aid; break; }
              }
            }
            if (leadAxisId && axesMap[leadAxisId] && Array.isArray(axesMap[leadAxisId].pts_sxy)) {
              const cross = closestPointOnSegments(
                axesMap[leadAxisId].pts_sxy,
                p0x, p0y,
                Number(p1[0]), Number(p1[1])
              );
              if (cross && cross.distM <= 350.0) {
                const uBelt = Math.max(0.05, Math.min(0.95, ((cross.x - p0x) * bdx + (cross.y - p0y) * bdy) / bL2));
                throatX = p0x + uBelt * bdx;
                throatY = p0y + uBelt * bdy;
                throatS = cross.sKm;
              }
            }
          }

          const isTheaterBelt = beltLenM >= 1500.0;
          const latCaptureHalfM = Math.max(380.0, Math.min(1350.0, beltLenM * 0.56));
          mouths.push({
            id: String(breachOb.id || "OBS_BREACH_1"),
            label: String(breachOb.label || "BREACH-1"),
            bx: throatX,
            by: throatY,
            sKm: throatS,
            laneTx,
            laneTy,
            laneNx: -laneTy,
            laneNy: laneTx,
            latCaptureHalfM,
            approachSpanM: isTheaterBelt ? 1350.0 : 520.0,
            chuteEastM: 95.0,
            chuteWestM: isTheaterBelt ? 285.0 : 105.0,
            exitSpanM: isTheaterBelt ? 740.0 : 380.0
          });
        }
      }

      // Fallback corridor throat near breach s_km if scenario has no explicit BREACH_LANE obstacle
      if (!mouths.length) {
        const tKeys = Object.keys(tracks);
        let leadAxis = null;
        for (let i = 0; i < tKeys.length; i++) {
          const aid = tracks[tKeys[i]] && tracks[tKeys[i]].axis_id;
          if (aid && axesMap[aid] && Array.isArray(axesMap[aid].pts_sxy) && axesMap[aid].pts_sxy.length >= 2) {
            leadAxis = axesMap[aid];
            break;
          }
        }
        if (leadAxis) {
          const pts = leadAxis.pts_sxy;
          const sEnd = Number(pts[pts.length - 1][0] || 40.0);
          let bestIdx = Math.max(1, Math.floor(pts.length * 0.82));
          let minW = 1e9;
          for (let i = 1; i < pts.length; i++) {
            const sHere = Number(pts[i][0] || 0);
            if (sHere >= sEnd * 0.65 && sHere <= sEnd * 0.96) {
              const wHere = Number(pts[i][3] || 400.0);
              if (wHere < minW) {
                minW = wHere;
                bestIdx = i;
              }
            }
          }
          const pt = pts[bestIdx];
          const pPrev = pts[Math.max(0, bestIdx - 1)];
          const uv = normVec(Number(pt[1]) - Number(pPrev[1]), Number(pt[2]) - Number(pPrev[2]), -1.0, 0.0);
          mouths.push({
            id: "CORRIDOR_BREACH_THROAT",
            label: "BREACH-1 Throat",
            bx: Number(pt[1]),
            by: Number(pt[2]),
            sKm: Number(pt[0] || 0),
            laneTx: uv[0],
            laneTy: uv[1],
            laneNx: -uv[1],
            laneNy: uv[0]
          });
        }
      }

      if (!mouths.length) {
        _breachCache.set(cacheKey, null);
        return null;
      }

      const primary = mouths[0];
      const info = {
        id: primary.id,
        label: primary.label,
        x: primary.bx,
        y: primary.by,
        bx: primary.bx,
        by: primary.by,
        laneTx: primary.laneTx,
        laneTy: primary.laneTy,
        laneNx: primary.laneNx,
        laneNy: primary.laneNy,
        laneWidthM: 6.0,
        funnelRadiusM: 380.0,
        latCaptureHalfM: primary.latCaptureHalfM || 380.0,
        transitSpeedKmh: 14.0,
        mouths
      };
      _breachCache.set(cacheKey, info);
      return info;
    }

    function buildNarrowGatesList() {
      const gates = C.GATES || (C.DATA && C.DATA.defile_gates) || [];
      if (_narrowGatesCache !== null && _narrowGatesSrcLen === gates.length) {
        return _narrowGatesCache;
      }
      const out = [];
      for (let i = 0; i < gates.length; i++) {
        const g = gates[i];
        if (!g) continue;
        if (Number(g.width_m || 400) <= 260) {
          const gx = Array.isArray(g.xy) ? Number(g.xy[0]) : Number(g.x);
          const gy = Array.isArray(g.xy) ? Number(g.xy[1]) : Number(g.y);
          if (Number.isFinite(gx) && Number.isFinite(gy)) out.push(gx, gy);
        }
      }
      _narrowGatesCache = out;
      _narrowGatesSrcLen = gates.length;
      return out;
    }

    function isSettledBpPose(v) {
      if (!v) return true;
      const hasUBp = v.uBp !== undefined && v.uBp !== null && Number.isFinite(Number(v.uBp));
      const uBp = hasUBp ? Number(v.uBp) : (v.inBp ? 1.0 : 0.0);
      if (uBp >= 0.996) return true;
      if (v.inBp && uBp >= 0.96) return true;
      return false;
    }

    /* ============================================================================
     * 1. #001 IDM Convoy Accordion + #002 Platoon-Leader Local-Frame Tethering +
     *    #003 Wadi-Ford Slowdowns + #005 Berm Jockeying + #063 6m Breach Funnel
     * ============================================================================ */
    function applyPreKinematicsCohortTargets(flatList, tQuery, scKey, activeVarId) {
      const tStart = nowMs();
      if (!Array.isArray(flatList) || flatList.length === 0) {
        const emptyAudit = {
          cohortProcessed: 0,
          idmBrakingCount: 0,
          platoonTetheredCount: 0,
          wadiFordCount: 0,
          bermCreepCount: 0,
          breachFunnelCount: 0,
          breachActive: false,
          breachMouthXY: null,
          maxBreachLateralSpreadM: 0.0,
          elapsedMs: 0.0
        };
        _lastTelemetry.cohort = emptyAudit;
        return emptyAudit;
      }

      const effScKey = resolveActiveScenarioKey(scKey);
      const narrowGates = buildNarrowGatesList();
      const scMap = C.SCENARIOS || (C.DATA && C.DATA.scenarios) || {};
      const scObj = scMap[effScKey] || {};
      const spMap = scObj.spacing || {};
      const spMode = (C.state && C.state.spacingMode && spMap[C.state.spacingMode])
        ? C.state.spacingMode
        : (Object.keys(spMap)[0] || "standard");
      const serialTracks = (spMap[spMode] && spMap[spMode].serial_tracks) || {};
      const sampleAxisFn = typeof C.sampleAxisAtS === "function" ? C.sampleAxisAtS : null;

      let idmBrakingCount = 0;
      let platoonTetheredCount = 0;
      let wadiFordCount = 0;
      let bermCreepCount = 0;
      let breachFunnelCount = 0;

      const platoonGroups = new Map();
      const platoonList = [];
      const serialGroups = new Map();
      const serialList = [];
      const serialKeys = [];
      const breachCandidates = [];

      // Pass 1: Sanitize finite coordinates, enforce strict settled BP immutability, & apply #005 Berm Creep
      const nFlat = flatList.length;
      for (let i = 0; i < nFlat; i++) {
        const v = flatList[i];
        if (!v) continue;
        const vx = +v.x, vy = +v.y;
        if (!Number.isFinite(vx) || !Number.isFinite(vy)) continue;
        v.x = vx;
        v.y = vy;

        let vux = +v.ux, vuy = +v.uy;
        if (Number.isFinite(vux) && Number.isFinite(vuy)) {
          const uL = Math.hypot(vux, vuy);
          if (uL > 1e-6) {
            if (Math.abs(uL - 1.0) > 1e-4) { vux /= uL; vuy /= uL; }
          } else {
            vux = 1.0; vuy = 0.0;
          }
        } else {
          vux = 1.0; vuy = 0.0;
        }
        v.ux = vux;
        v.uy = vuy;

        // NEVER mutate settled BP poses (uBp >= 0.996 or (inBp && uBp >= 0.96)) -> exact 0.000m shift!
        const hasUBp = v.uBp !== undefined && v.uBp !== null && Number.isFinite(+v.uBp);
        const uBp = hasUBp ? +v.uBp : (v.inBp ? 1.0 : 0.0);
        if (uBp >= 0.996 || (v.inBp && uBp >= 0.96)) {
          continue;
        }

        if (v.subrole !== "OP_MASKED" && !v.isHalted && !v.inPaa && !v.bpIsHide && uBp < 0.955) {
          breachCandidates.push(v);
        }

        // #005 Berm Jockeying Crawl: during final 0.82 <= uBp < 0.996 hull-down run-in, creep at 5.5 km/h
        if (uBp >= 0.82 && uBp < 0.996) {
          if (!v.isHalted) {
            v.bermCreepCapKmh = 5.5;
            if (v.speedKmh !== undefined && Number.isFinite(+v.speedKmh) && +v.speedKmh > 5.5) {
              v.speedKmh = 5.5;
            }
            bermCreepCount += 1;
          }
          // Preserve exact Hermite rear-entry BP geometry for uBp >= 0.82 (except active breach transit < 0.92 handled in Pass 4)
          continue;
        }

        if (v.subrole === "OP_MASKED") continue;

        const uid = v._unitId || v.unitId || "U0";
        const pIdx = (v.pltIdx !== undefined && v.pltIdx !== null) ? (v.pltIdx | 0) : 0;
        const pKey = uid + ":" + pIdx;

        if (v.subrole !== "CO_HQ" && uBp < 0.65 && !v.inPaa && !v.isHalted) {
          let pArr = platoonGroups.get(pKey);
          if (pArr === undefined) {
            pArr = [];
            platoonGroups.set(pKey, pArr);
            platoonList.push(pArr);
          }
          pArr.push(v);
        }

        const sKey = v.laneId !== undefined ? ((v.serialId || uid) + ":" + v.laneId) : (v.serialId || uid);
        let sArr = serialGroups.get(sKey);
        if (sArr === undefined) {
          sArr = [];
          serialGroups.set(sKey, sArr);
          serialList.push(sArr);
          serialKeys.push(sKey);
        }
        sArr.push(v);
      }

      // Pass 2: #002 Platoon-Leader Local-Frame Tethering (gentle 16% blend on wider -46m/+/-48m wedge, same vehPhase only)
      for (let pi = 0; pi < platoonList.length; pi++) {
        const pArr = platoonList[pi];
        if (pArr.length < 2) continue;
        let needSort = false;
        for (let q = 1; q < pArr.length; q++) {
          const prevS = pArr[q - 1].slot !== undefined ? +pArr[q - 1].slot : +(pArr[q - 1].idx ?? pArr[q - 1].vehIdx ?? 0);
          const curS = pArr[q].slot !== undefined ? +pArr[q].slot : +(pArr[q].idx ?? pArr[q].vehIdx ?? 0);
          if (curS < prevS) { needSort = true; break; }
        }
        if (needSort) {
          pArr.sort((a, b) => {
            const sa = a.slot !== undefined ? +a.slot : +(a.idx ?? a.vehIdx ?? 0);
            const sb = b.slot !== undefined ? +b.slot : +(b.idx ?? b.vehIdx ?? 0);
            return sa - sb;
          });
        }
        const lead = pArr[0];
        if (!lead || lead.isNarrow || lead.isHalted || lead.inPaa) continue;
        if (lead.safeW !== undefined && +lead.safeW < 260.0) continue;
        const leadPhase = lead.vehPhase || "DASH";
        if (leadPhase === "OVERWATCH" || leadPhase === "SUPPORT") continue;
        const leadSpd = lead.speedKmh !== undefined ? +lead.speedKmh : 24.0;
        if (Number.isFinite(leadSpd) && leadSpd <= 0.5) continue;

        const lux = lead.ux, luy = lead.uy;
        const lnx = -luy, lny = lux;
        const leadPsi = Math.atan2(luy, lux);
        const uBpL = +(lead.uBp || 0);

        for (let k = 1; k < pArr.length; k++) {
          const v = pArr[k];
          if (v.isNarrow || v.isHalted || v.inPaa) continue;
          if ((v.vehPhase || "DASH") !== leadPhase) continue;
          if (v.safeW !== undefined && +v.safeW < 260.0) continue;
          const vSpd = v.speedKmh !== undefined ? +v.speedKmh : 24.0;
          if (Number.isFinite(vSpd) && vSpd <= 0.5) continue;

          const slot = v.slot !== undefined ? Math.max(1, +v.slot) : k;
          if (slot <= 0) continue;
          const uBpV = +(v.uBp || 0);
          const maxU = uBpL > uBpV ? uBpL : uBpV;
          const wBp = maxU <= 0.48 ? 1.0 : (1.0 - smoothRampFn(maxU, 0.48, 0.65));
          const wSafe = v.safeW !== undefined ? (+v.safeW >= 305.0 ? 1.0 : smoothRampFn(+v.safeW, 255.0, 305.0)) : 1.0;
          const blend = 0.16 * wBp * wSafe;
          if (blend <= 0.004) continue;

          const tier = ((slot + 1) >> 1);
          const side = (slot & 1) === 1 ? 1.0 : -1.0;
          const lonOff = -46.0 * tier;
          const latOff = side * 48.0 * tier;
          const targetX = lead.x + lux * lonOff + lnx * latOff;
          const targetY = lead.y + luy * lonOff + lny * latOff;

          v.x += (targetX - v.x) * blend;
          v.y += (targetY - v.y) * blend;

          const hBlend = Math.min(0.12, blend);
          const vPsi = Math.atan2(v.uy, v.ux);
          const nextPsi = vPsi + wrapAnglePiFn(leadPsi - vPsi) * hBlend;
          v.ux = Math.cos(nextPsi);
          v.uy = Math.sin(nextPsi);
          v.platoonTetherBlend = Math.round(blend * 1000) / 1000;
          platoonTetheredCount += 1;
        }
      }

      // Pass 3: #003 Wadi-Ford & Culvert Micro-Slowdowns (bilinear continuous surf3Frac + smooth concavity ramp; zero lateral jump!)
      for (let si = 0; si < serialList.length; si++) {
        const sArr = serialList[si];
        for (let i = 0; i < sArr.length; i++) {
          const v = sArr[i];
          if (v.isHalted || v.inPaa) continue;
          const vSpd = v.speedKmh !== undefined ? +v.speedKmh : 24.0;
          if (Number.isFinite(vSpd) && vSpd <= 0.2) continue;

          const surf6Frac = readSurfFracFast(v.x, v.y, 6);
          if (surf6Frac >= 0.75) continue; // Graded/Paved MSR prism bridges/culverts bypass wadi bogging

          const surf3Frac = readSurfFracFast(v.x, v.y, 3);
          const z0 = readElevFast(v.x, v.y);
          const hx = v.ux, hy = v.uy;
          const nx = -hy, ny = hx;
          const zF = readElevFast(v.x + hx * 15.0, v.y + hy * 15.0);
          const zB = readElevFast(v.x - hx * 15.0, v.y - hy * 15.0);
          const zL = readElevFast(v.x + nx * 15.0, v.y + ny * 15.0);
          const zR = readElevFast(v.x - nx * 15.0, v.y - ny * 15.0);

          const concAlong = 0.5 * (zF + zB) - z0;
          const concCross = 0.5 * (zL + zR) - z0;
          const concavityM = concAlong > concCross ? concAlong : concCross;

          const wSurf3 = surf3Frac > 0.0 ? smoothRampFn(surf3Frac, 0.02, 0.85) : 0.0;
          const wConcav = concavityM > 1.15 ? smoothRampFn(concavityM, 1.15, 1.65) : 0.0;
          const wRaw = wSurf3 > wConcav ? wSurf3 : wConcav;
          if (wRaw <= 0.01) continue;

          const wOffMsr = 1.0 - smoothRampFn(surf6Frac, 0.25, 0.75);
          const wWadi = wRaw * wOffMsr;
          if (wWadi <= 0.01) continue;

          // Pure smooth longitudinal speed throttle (1.0 -> 0.58 continuous, zero lateral v.x/v.y jump!)
          const fordFactor = 1.0 - 0.42 * wWadi;
          v.wadiFordFactor = Math.round(fordFactor * 10000) / 10000;
          v.inWadiFord = wWadi >= 0.25;
          v.wadiConcavityM = Math.round(concavityM * 100) / 100;
          if (v.speedKmh !== undefined && Number.isFinite(+v.speedKmh) && +v.speedKmh > 0) {
            const origSpd = +v.speedKmh;
            const fullWadiSpd = Math.max(8.5, Math.min(13.2, origSpd * 0.58));
            v.speedKmh = Math.round((origSpd + (fullWadiSpd - origSpd) * wWadi) * 100) / 100;
          }
          if (v.inWadiFord) wadiFordCount += 1;
        }
      }

      // Pass 4: #063 UR-77 / IMR-3M / KMT Single-Lane <=6.0m Hourglass Breach-Mouth Funnel (INTEGRATED_ATK, uBp < 0.955)
      const breachInfo = locateActiveBreach(effScKey);
      let maxBreachLateralSpreadM = 0.0;
      if (breachInfo && Array.isArray(breachInfo.mouths) && breachCandidates.length > 0) {
        const laneHalfW = 2.70; // Total cleared width <= 5.40m (strictly <= 6.0m cleared lane!)
        const touchedBreach = [];

        for (let mi = 0; mi < breachInfo.mouths.length; mi++) {
          const mouth = breachInfo.mouths[mi];
          const bx = mouth.bx, by = mouth.by;
          const approachSpanM = mouth.approachSpanM || 520.0;
          const chuteEastM = mouth.chuteEastM || 95.0;
          const chuteWestM = mouth.chuteWestM || 105.0;
          const exitSpanM = mouth.exitSpanM || 380.0;
          const latFullCapM = mouth.latCaptureHalfM || 380.0;
          const latFadeCapM = latFullCapM + 380.0;
          let minLat = 1e9, maxLat = -1e9;

          for (let ci = 0; ci < breachCandidates.length; ci++) {
            const v = breachCandidates[ci];
            if (v._breachHandled) continue;

            // Orient cleared lane tangent along assault direction (Westward across obstacle belt)
            let lTx = mouth.laneTx, lTy = mouth.laneTy;
            if (v.settledExactX !== undefined && Number.isFinite(+v.settledExactX)) {
              const settledLon = (+v.settledExactX - bx) * lTx + (+v.settledExactY - by) * lTy;
              // Skip East-side reserve/hide units whose final objective does not cross past the breach belt
              if (settledLon < 160.0) continue;
            } else if (v.ux * lTx + v.uy * lTy < -0.15) {
              lTx = -lTx;
              lTy = -lTy;
            }
            const lNx = -lTy, lNy = lTx;

            const dx = v.x - bx, dy = v.y - by;
            const lonM = dx * lTx + dy * lTy;
            if (lonM < -approachSpanM || lonM > exitSpanM) continue;

            const latM = dx * lNx + dy * lNy;
            const absLatM = Math.abs(latM);
            if (absLatM > latFadeCapM) continue;

            // 2D Hourglass funnel weight: gentle approach convergence, full 1.0 lock across [-chuteEastM, +chuteWestM], smooth fan-out to +exitSpanM
            let uLon = 1.0;
            let duLonDLon = 0.0;
            if (lonM < -chuteEastM) {
              const spanIn = approachSpanM - chuteEastM;
              const u = Math.max(0.0, Math.min(1.0, (-lonM - chuteEastM) / spanIn));
              uLon = 1.0 - (u * u * (3.0 - 2.0 * u));
              duLonDLon = (6.0 * u * (1.0 - u)) / spanIn;
            } else if (lonM > chuteWestM) {
              const spanOut = exitSpanM - chuteWestM;
              const u = Math.max(0.0, Math.min(1.0, (lonM - chuteWestM) / spanOut));
              uLon = 1.0 - (u * u * (3.0 - 2.0 * u));
              duLonDLon = -(6.0 * u * (1.0 - u)) / spanOut;
            }
            if (uLon <= 0.002) continue;

            const uLat = absLatM <= latFullCapM ? 1.0 : (1.0 - smoothRampFn(absLatM, latFullCapM, latFadeCapM));
            const uBpV = (v.uBp !== undefined && v.uBp !== null && Number.isFinite(+v.uBp)) ? +v.uBp : 0.0;
            const wBp = uBpV <= 0.90 ? 1.0 : (1.0 - smoothRampFn(uBpV, 0.90, 0.955));
            const uFunnel = uLon * uLat * wBp;
            if (uFunnel <= 0.002) continue;

            const compressedLat = Math.max(-laneHalfW, Math.min(laneHalfW, latM * 0.008));
            const newLatM = latM + (compressedLat - latM) * uFunnel;
            // Smooth longitudinal throat pacing (compresses lonM smoothly toward 0 inside chute so desired target never outruns physical hull!)
            const effLonM = lonM * (1.0 - 0.34 * uFunnel);

            v.x = bx + lTx * effLonM + lNx * newLatM;
            v.y = by + lTy * effLonM + lNy * newLatM;

            // Analytical hourglass streamline tangent so non-holonomic pure-pursuit tracks funnel smoothly without lag
            const dLatDLon = (compressedLat - latM) * uLat * wBp * duLonDLon;
            let sTx = lTx + lNx * dLatDLon;
            let sTy = lTy + lNy * dLatDLon;
            const sLen = Math.hypot(sTx, sTy) || 1.0;
            sTx /= sLen;
            sTy /= sLen;

            const hBlend = Math.min(0.88, 0.35 + 0.58 * uFunnel);
            const vPsi = Math.atan2(v.uy, v.ux);
            const sPsi = Math.atan2(sTy, sTx);
            const fPsi = vPsi + wrapAnglePiFn(sPsi - vPsi) * hBlend;
            v.ux = Math.cos(fPsi);
            v.uy = Math.sin(fPsi);

            // Defer Final BP Run-In shortcut while hull is still converging/transiting through the breach chute
            if (uFunnel >= 0.12 && uBpV < 0.955 && v.settledExactX !== undefined) {
              v.inBp = false;
              if (v.bermCreepCapKmh !== undefined) {
                delete v.bermCreepCapKmh;
              }
            }

            // Apply 14 km/h breach-lane speed cap ONLY once vehicle is inside/aligned with the cleared breach throat (never starving flank convergence!)
            const inClearedThroat = (lonM >= -chuteEastM && lonM <= chuteWestM && Math.abs(newLatM) <= 14.0);
            v.breachFunnelActive = true;
            v.breachFunnelWeight = Math.round(uFunnel * 1000) / 1000;
            if (inClearedThroat) {
              v.breachCapKmh = 14.0;
              if (v.speedKmh === undefined || !Number.isFinite(+v.speedKmh) || +v.speedKmh > 14.0) {
                v.speedKmh = 14.0;
              } else if (uBpV >= 0.82 && +v.speedKmh < 12.0) {
                v.speedKmh = 14.0;
              }
            } else if (v.breachCapKmh !== undefined) {
              delete v.breachCapKmh;
            }

            v._breachHandled = true;
            touchedBreach.push(v);
            breachFunnelCount += 1;

            if (uFunnel >= 0.92 && lonM >= -chuteEastM && lonM <= chuteWestM) {
              if (newLatM < minLat) minLat = newLatM;
              if (newLatM > maxLat) maxLat = newLatM;
            }
          }
          if (maxLat >= minLat) {
            const spread = maxLat - minLat;
            if (spread > maxBreachLateralSpreadM) maxBreachLateralSpreadM = spread;
          }
        }
        for (let ti = 0; ti < touchedBreach.length; ti++) {
          delete touchedBreach[ti]._breachHandled;
        }
      }

      // Pass 5: #001 Car-Following Convoy Accordion (IDM pure smooth longitudinal speed throttle; ZERO array reversal or backward position slam!)
      const nGateCoords = narrowGates.length;
      for (let si = 0; si < serialList.length; si++) {
        const sArr = serialList[si];
        const sLen = sArr.length;
        if (sLen < 2) continue;

        let allHaveIdx = true;
        let alreadySortedIdx = true;
        for (let i = 0; i < sLen; i++) {
          const vi = sArr[i];
          const hasI = vi.idx !== undefined || vi.vehIdx !== undefined;
          if (!hasI) {
            allHaveIdx = false;
            break;
          } else if (i > 0) {
            const pIdxV = +(sArr[i - 1].idx ?? sArr[i - 1].vehIdx);
            const cIdxV = +(vi.idx ?? vi.vehIdx);
            if (cIdxV < pIdxV) alreadySortedIdx = false;
          }
        }
        if (allHaveIdx && !alreadySortedIdx) {
          sArr.sort((a, b) => +(a.idx ?? a.vehIdx) - +(b.idx ?? b.vehIdx));
        }

        for (let i = 1; i < sLen; i++) {
          const v = sArr[i];
          let nearGate = false;
          for (let gi = 0; gi < nGateCoords; gi += 2) {
            const gdx = v.x - narrowGates[gi];
            const gdy = v.y - narrowGates[gi + 1];
            if (Math.abs(gdx) <= 320.0 && Math.abs(gdy) <= 320.0 && (gdx * gdx + gdy * gdy) <= 102400.0) {
              nearGate = true;
              break;
            }
          }
          const vSafeW = (v.safeW !== undefined && Number.isFinite(+v.safeW)) ? +v.safeW : null;
          const isNarrowV = Boolean(v.isNarrow || nearGate || (vSafeW !== null && vSafeW < 260.0));
          const inTransitionW = !isNarrowV && vSafeW !== null && vSafeW < 305.0;
          if (!isNarrowV && !inTransitionW) continue;

          const wNarrow = isNarrowV ? 1.0 : smoothRampFn(305.0 - vSafeW, 0.0, 45.0);
          const rawSpdKmh = Math.max(0.0, Number.isFinite(+v.speedKmh) ? +v.speedKmh : 24.0);
          const speedMps = rawSpdKmh / 3.6;
          const minHeadwayM = 18.0 + speedMps * 1.15;

          // Find closest ahead same-corridor lead hull (lonGapM > 2.0 && lonGapM < minHeadwayM && latSep <= 14.0)
          let lead = null;
          let bestLonGapM = 1e9;
          const jFloor = i - 4 > 0 ? i - 4 : 0;
          for (let j = i - 1; j >= jFloor; j--) {
            const cand = sArr[j];
            if ((cand.ux * v.ux + cand.uy * v.uy) < 0.35) continue;
            const cdx = cand.x - v.x, cdy = cand.y - v.y;
            const lonGapHere = cdx * cand.ux + cdy * cand.uy;
            if (lonGapHere <= 2.0 || lonGapHere >= minHeadwayM) continue;
            const latSep = Math.abs(-cand.uy * cdx + cand.ux * cdy);
            if (latSep <= 14.0 && lonGapHere < bestLonGapM) {
              bestLonGapM = lonGapHere;
              lead = cand;
            }
          }
          if (!lead) continue;

          const lonGapM = bestLonGapM;
          v.idmHeadwayM = Math.round(minHeadwayM * 100) / 100;
          v.idmGapM = Math.round(lonGapM * 100) / 100;

          const leadSpdKmh = Math.max(0.0, Number.isFinite(+lead.speedKmh) ? +lead.speedKmh : rawSpdKmh);
          const gapRatio = Math.max(0.0, Math.min(1.0, lonGapM / Math.max(1.0, minHeadwayM)));
          const selfBrakeKmh = rawSpdKmh * (0.35 + 0.65 * gapRatio * gapRatio);
          const leadFollowKmh = leadSpdKmh * (0.38 + 0.62 * gapRatio * gapRatio);
          const idmTargetKmh = Math.min(selfBrakeKmh, leadFollowKmh);
          const brakedKmh = Math.round(Math.max(0.0, rawSpdKmh + (idmTargetKmh - rawSpdKmh) * wNarrow) * 100) / 100;

          v.speedKmh = brakedKmh;
          v.idmCapKmh = brakedKmh;
          v.idmBraking = true;
          idmBrakingCount += 1;
        }
      }

      const elapsedMs = Number((nowMs() - tStart).toFixed(3));
      const audit = {
        cohortProcessed: flatList.length,
        idmBrakingCount,
        platoonTetheredCount,
        wadiFordCount,
        bermCreepCount,
        breachFunnelCount,
        breachActive: Boolean(breachInfo),
        breachMouthXY: breachInfo ? [breachInfo.bx, breachInfo.by] : null,
        maxBreachLateralSpreadM: Number(maxBreachLateralSpreadM.toFixed(3)),
        elapsedMs
      };
      _lastTelemetry.cohort = audit;
      return audit;
    }

    /* ============================================================================
     * 2. #004 Dismount Ramp-Drop Halt (25 s = 0.42 min stationary carrier halt)
     * ============================================================================ */
    function computeDismountRampProgress(sh, dismountS, instSpeedKmh) {
      if (dismountS === null || dismountS === undefined || !Number.isFinite(Number(dismountS))) {
        return {
          rampHalted: false,
          squadAdvanceFrac: 1.0,
          elapsedSec: null,
          rampDropSec: 25.0,
          rampDropMin: Number((25.0 / 60.0).toFixed(4)),
          haltSpanKm: 0.0
        };
      }
      const shKm = Number.isFinite(Number(sh)) ? Number(sh) : 0.0;
      const dSKm = Number(dismountS);
      const rawSpd = Number(instSpeedKmh);
      // Nominal 25.92 km/h => 25 s corresponds to ~0.180 km of head clock post-arrival
      const effSpdKmh = (Number.isFinite(rawSpd) && rawSpd > 1.0)
        ? Math.max(14.0, Math.min(42.0, rawSpd))
        : 25.92;
      const rampDropSec = 25.0;
      const haltSpanKm = effSpdKmh * (rampDropSec / 3600.0);
      const deltaKm = shKm - dSKm;

      if (deltaKm < 0.0) {
        return {
          rampHalted: false,
          squadAdvanceFrac: 0.0,
          elapsedSec: 0.0,
          rampDropSec,
          rampDropMin: Number((rampDropSec / 60.0).toFixed(4)),
          haltSpanKm: Number(haltSpanKm.toFixed(4))
        };
      }

      const elapsedSec = (deltaKm / Math.max(1e-6, haltSpanKm)) * rampDropSec;
      if (deltaKm < haltSpanKm) {
        const resHalt = {
          rampHalted: true,
          squadAdvanceFrac: 0.0,
          elapsedSec: Number(elapsedSec.toFixed(2)),
          rampDropSec,
          rampDropMin: Number((rampDropSec / 60.0).toFixed(4)),
          haltSpanKm: Number(haltSpanKm.toFixed(4))
        };
        _lastTelemetry.dismountSample = resHalt;
        return resHalt;
      }

      const postRampKm = deltaKm - haltSpanKm;
      const advanceSpanKm = 1.05;
      const squadAdvanceFrac = smoothRampFn(postRampKm, 0.0, advanceSpanKm);
      const resAdv = {
        rampHalted: false,
        squadAdvanceFrac: Number(squadAdvanceFrac.toFixed(4)),
        elapsedSec: Number(elapsedSec.toFixed(2)),
        rampDropSec,
        rampDropMin: Number((rampDropSec / 60.0).toFixed(4)),
        haltSpanKm: Number(haltSpanKm.toFixed(4))
      };
      _lastTelemetry.dismountSample = resAdv;
      return resAdv;
    }

    /* ============================================================================
     * 3. #014 Continuous Military-Crest Verification +
     *    #024 Turret-Down (1.9m) vs Hull-Down (2.3m) Micro-IV Exposure +
     *    #036 High-Angle Mortar/Howitzer Canyon Crest-Clearance
     * ============================================================================ */
    function computeSingleBpMicroIv(cx, cy, azDeg) {
      const zBp = sampleTerrainSafe(cx, cy).elevM;
      const azRad = ((90.0 - azDeg) * Math.PI) / 180.0;
      const fx = Math.cos(azRad), fy = Math.sin(azRad);
      const zBack45 = sampleTerrainSafe(cx - fx * 45.0, cy - fy * 45.0).elevM;
      const zFwd1500 = sampleTerrainSafe(cx + fx * 1500.0, cy + fy * 1500.0).elevM;

      const cacheKey = `${Math.round(cx)}:${Math.round(cy)}:${Math.round(azDeg * 10)}:${zBp.toFixed(2)}:${zBack45.toFixed(2)}`;
      if (_bpMicroIvCache.has(cacheKey)) return _bpMicroIvCache.get(cacheKey);

      // #014 Skyline check 45m behind BP: sightline from enemy valley observer (1500m, +2.2m) over hull crest (+1.8m)
      const zEnemyEye = zFwd1500 + 2.2;
      const zHullTop = zBp + 1.8;
      const zSkyRay45 = zHullTop + ((zHullTop - zEnemyEye) / 1500.0) * 45.0;
      const zFwd45 = sampleTerrainSafe(cx + fx * 45.0, cy + fy * 45.0).elevM;
      const skylineMarginM = zBack45 - zSkyRay45;
      const militaryCrestMasked = Boolean(skylineMarginM >= -0.15 || zBack45 >= zBp + 1.8 || zFwd45 >= zBp + 1.8);

      let recommendedSnapFwdM = 0.0;
      if (!militaryCrestMasked) {
        const fwdDropSlope = Math.max(0.035, (zBp - zFwd45) / 45.0);
        recommendedSnapFwdM = Number(Math.min(65.0, Math.max(8.0, Math.abs(skylineMarginM) / fwdDropSlope)).toFixed(1));
      }

      // #024 Sector horizon raycast across azDeg +/- 45 deg for Turret-Down (hObs=1.9m) vs Hull-Down (hObs=2.3m)
      const nRays = 13;
      const halfSpanRad = (45.0 * Math.PI) / 180.0;
      const dGates = [25, 50, 85, 130, 200, 300, 450, 650, 900, 1200, 1550, 1950, 2400, 2900];
      const hObsTd = 1.9;
      const hObsHd = 2.3;
      const hTgt = 2.2;
      const zObs19 = zBp + hObsTd;
      const zObs23 = zBp + hObsHd;

      let vis19 = 0, vis23 = 0, totalTargets = 0;
      for (let r = 0; r < nRays; r++) {
        const ang = azRad - halfSpanRad + (2.0 * halfSpanRad * r) / (nRays - 1);
        const ca = Math.cos(ang), sa = Math.sin(ang);
        let maxSlope19 = -1e9;
        let maxSlope23 = -1e9;

        for (let gi = 0; gi < dGates.length; gi++) {
          const d = dGates[gi];
          const zT = sampleTerrainSafe(cx + ca * d, cy + sa * d).elevM;
          if (d >= 200) {
            totalTargets += 1;
            const sTgt19 = (zT + hTgt - zObs19) / d;
            const sTgt23 = (zT + hTgt - zObs23) / d;
            if (sTgt19 >= maxSlope19 - 0.00025) vis19 += 1;
            if (sTgt23 >= maxSlope23 - 0.00025) vis23 += 1;
          }
          const sGnd19 = (zT - zObs19) / d;
          const sGnd23 = (zT - zObs23) / d;
          if (sGnd19 > maxSlope19) maxSlope19 = sGnd19;
          if (sGnd23 > maxSlope23) maxSlope23 = sGnd23;
        }
      }

      const denom = Math.max(1, totalTargets);
      const turretDownLosPct = Number(((vis19 / denom) * 100.0).toFixed(1));
      const hullDownLosPct = Number(Math.max(turretDownLosPct, (vis23 / denom) * 100.0).toFixed(1));

      const res = {
        turretDownLosPct,
        hullDownLosPct,
        exposureDeltaPct: Number((hullDownLosPct - turretDownLosPct).toFixed(1)),
        hObsTurretDownM: hObsTd,
        hObsHullDownM: hObsHd,
        militaryCrestMasked,
        rearElevDelta45m: Number((zBack45 - zBp).toFixed(2)),
        skylineMarginM: Number(skylineMarginM.toFixed(2)),
        recommendedSnapFwdM
      };
      _bpMicroIvCache.set(cacheKey, res);
      return res;
    }

    function computeSinglePaaCrestClearance(px, py, bearDeg) {
      const z0 = sampleTerrainSafe(px, py).elevM;
      const bearRad = ((90.0 - bearDeg) * Math.PI) / 180.0;
      const fx = Math.cos(bearRad), fy = Math.sin(bearRad);
      const z300 = sampleTerrainSafe(px + fx * 300.0, py + fy * 300.0).elevM;

      const cacheKey = `${Math.round(px)}:${Math.round(py)}:${Math.round(bearDeg * 10)}:${z0.toFixed(2)}:${z300.toFixed(2)}`;
      if (_paaCrestCache.has(cacheKey)) return _paaCrestCache.get(cacheKey);

      const hTubeM = 1.8;
      const safetyBufferDeg = 2.0;
      let canyonWallSlopeDeg = 0.0;
      let maxTubeMaskDeg = 0.0;
      let peakCrestDistM = 0;
      let peakCrestRiseM = 0.0;

      for (let d = 15; d <= 300; d += 15) {
        const zd = sampleTerrainSafe(px + fx * d, py + fy * d).elevM;
        const rise = zd - z0;
        if (rise > 0.0) {
          const wallDeg = (Math.atan2(rise, d) * 180.0) / Math.PI;
          if (wallDeg > canyonWallSlopeDeg) {
            canyonWallSlopeDeg = wallDeg;
            peakCrestDistM = d;
            peakCrestRiseM = rise;
          }
        }
        const tubeRise = zd - (z0 + hTubeM);
        if (tubeRise > 0.0) {
          const maskDeg = (Math.atan2(tubeRise, d) * 180.0) / Math.PI;
          if (maskDeg > maxTubeMaskDeg) maxTubeMaskDeg = maskDeg;
        }
      }

      const minClearanceQuadDeg = Number((maxTubeMaskDeg + safetyBufferDeg).toFixed(2));
      const highAngleClear = minClearanceQuadDeg <= 44.0;
      const lowRegister2S19Clear = minClearanceQuadDeg <= 22.0;

      const res = {
        bearingDeg: Number(bearDeg.toFixed(1)),
        raycastRangeM: 300,
        canyonWallSlopeDeg: Number(canyonWallSlopeDeg.toFixed(2)),
        minClearanceQuadDeg,
        lowRegister2S19Clear,
        highAngleClear,
        peakCrestDistM,
        peakCrestRiseM: Number(peakCrestRiseM.toFixed(2)),
        recommendedMode: !highAngleClear
          ? "CREST_BLOCKED_REPOSITION"
          : (!lowRegister2S19Clear ? "HIGH_ANGLE_2S12_OR_2S19_HI_REG" : "LOW_AND_HIGH_REGISTER_CLEAR")
      };
      _paaCrestCache.set(cacheKey, res);
      return res;
    }

    function enrichStep1BpAndPaaPhysics(occupiedBps, paaBoxes) {
      const bpArr = Array.isArray(occupiedBps) ? occupiedBps : [];
      let maskedCrestCount = 0;
      let tdSum = 0.0, hdSum = 0.0, bpChecked = 0;

      for (let i = 0; i < bpArr.length; i++) {
        const bp = bpArr[i];
        if (!bp) continue;
        const cx = bp.cx !== undefined ? Number(bp.cx) : (Array.isArray(bp.xy) ? Number(bp.xy[0]) : NaN);
        const cy = bp.cy !== undefined ? Number(bp.cy) : (Array.isArray(bp.xy) ? Number(bp.xy[1]) : NaN);
        if (!Number.isFinite(cx) || !Number.isFinite(cy)) continue;
        const azRaw = bp.azDeg ?? bp.az_deg ?? (bp.meta && bp.meta.az_deg) ?? 250.0;
        const azDeg = Number.isFinite(Number(azRaw)) ? Number(azRaw) : 250.0;

        const microIv = computeSingleBpMicroIv(cx, cy, azDeg);
        bp.step1MicroIv = microIv;
        bpChecked += 1;
        tdSum += microIv.turretDownLosPct;
        hdSum += microIv.hullDownLosPct;
        if (microIv.militaryCrestMasked) maskedCrestCount += 1;

        if (Array.isArray(bp.platoons)) {
          for (let pi = 0; pi < bp.platoons.length; pi++) {
            const plt = bp.platoons[pi];
            if (!plt) continue;
            const pcx = Number(plt.cx), pcy = Number(plt.cy);
            if (!Number.isFinite(pcx) || !Number.isFinite(pcy)) continue;
            const pAz = Number.isFinite(Number(plt.az_deg)) ? Number(plt.az_deg) : azDeg;
            plt.step1MicroIv = computeSingleBpMicroIv(pcx, pcy, pAz);
          }
        }
      }

      const paaList = Array.isArray(paaBoxes)
        ? paaBoxes
        : (paaBoxes && typeof paaBoxes === "object" ? Object.keys(paaBoxes).map((k) => paaBoxes[k]) : []);

      let paaChecked = 0, paaHighAngleClearCount = 0, paaLowRegisterClearCount = 0;
      for (let i = 0; i < paaList.length; i++) {
        const paa = paaList[i];
        if (!paa) continue;
        const px = paa.cx !== undefined ? Number(paa.cx) : (Array.isArray(paa.xy) ? Number(paa.xy[0]) : NaN);
        const py = paa.cy !== undefined ? Number(paa.cy) : (Array.isArray(paa.xy) ? Number(paa.xy[1]) : NaN);
        if (!Number.isFinite(px) || !Number.isFinite(py)) continue;
        const bRaw = paa.bearing_deg ?? paa.bearingDeg ?? paa.az_deg ?? 245.0;
        const bearDeg = Number.isFinite(Number(bRaw)) ? Number(bRaw) : 245.0;

        const cc = computeSinglePaaCrestClearance(px, py, bearDeg);
        paa.crestClearance = cc;
        paaChecked += 1;
        if (cc.highAngleClear) paaHighAngleClearCount += 1;
        if (cc.lowRegister2S19Clear) paaLowRegisterClearCount += 1;
      }

      const summary = {
        bpCount: bpChecked,
        maskedCrestCount,
        avgTurretDownLosPct: bpChecked > 0 ? Number((tdSum / bpChecked).toFixed(1)) : 0.0,
        avgHullDownLosPct: bpChecked > 0 ? Number((hdSum / bpChecked).toFixed(1)) : 0.0,
        paaCount: paaChecked,
        paaHighAngleClearCount,
        paaLowRegisterClearCount
      };
      _lastTelemetry.bpPaa = summary;
      return summary;
    }

    /* ============================================================================
     * 4. #044 Doctrinal UAS Airframe Sortie-Rotation (12 alloc / 5-7 op / 3 vs 5) +
     *    #047 Orlan GCS-to-Drone UHF Link Horizon (8m KamAZ mast -> 1200m orbit)
     * ============================================================================ */
    function extractGcsNodes(c2Nodes, tMin, scKey) {
      let rawItems = [];
      if (Array.isArray(c2Nodes)) {
        rawItems = c2Nodes;
      } else if (c2Nodes && typeof c2Nodes === "object") {
        rawItems = Object.keys(c2Nodes).map((k) => {
          const v = c2Nodes[k];
          if (v && v.node && typeof v.node === "object") {
            return Object.assign({}, v.node, { x: v.x, y: v.y, status: v.status });
          }
          return v;
        });
      }
      if (!rawItems.length) {
        const scMap = C.SCENARIOS || (C.DATA && C.DATA.scenarios) || {};
        const sc = scMap[scKey] || {};
        if (sc.c2_sensor_network && Array.isArray(sc.c2_sensor_network.nodes)) {
          rawItems = sc.c2_sensor_network.nodes;
        }
      }

      const gcsCandidates = [];
      const fallbackC2 = [];
      for (let i = 0; i < rawItems.length; i++) {
        const item = rawItems[i];
        if (!item) continue;
        let nx = item.x !== undefined ? Number(item.x) : (Array.isArray(item.xy) ? Number(item.xy[0]) : NaN);
        let ny = item.y !== undefined ? Number(item.y) : (Array.isArray(item.xy) ? Number(item.xy[1]) : NaN);

        // Interpolate live 10-min march track if node has not deployed yet
        const depT = Number(item.deploy_min ?? -999);
        if (tMin < depT && Array.isArray(item.march_xy_by_10m) && item.march_xy_by_10m.length >= 2) {
          const minT = Number(C.MIN_T ?? -120);
          const gridStart = minT >= -120 ? 0.0 : (item.march_xy_by_10m.length >= 43 ? -240.0 : -180.0);
          const rawI = (tMin - gridStart) / 10.0;
          const i0 = Math.max(0, Math.min(item.march_xy_by_10m.length - 1, Math.floor(rawI)));
          const i1 = Math.max(0, Math.min(item.march_xy_by_10m.length - 1, Math.ceil(rawI)));
          const p0 = item.march_xy_by_10m[i0], p1 = item.march_xy_by_10m[i1];
          if (Array.isArray(p0) && p0.length >= 2) {
            if (Array.isArray(p1) && p1.length >= 2 && i1 > i0) {
              const f = Math.max(0.0, Math.min(1.0, rawI - i0));
              nx = Number(p0[0]) + (Number(p1[0]) - Number(p0[0])) * f;
              ny = Number(p0[1]) + (Number(p1[1]) - Number(p0[1])) * f;
            } else {
              nx = Number(p0[0]);
              ny = Number(p0[1]);
            }
          }
        }
        if (!Number.isFinite(nx) || !Number.isFinite(ny)) continue;

        const cat = String(item.category || "").toUpperCase();
        const tag = String((item.id || "") + " " + (item.short || "") + " " + (item.label || "") + " " + (item.platform || ""));
        const rec = {
          id: String(item.id || ("GCS_" + i)),
          label: String(item.short || item.label || item.id || "Orlan GCS"),
          category: cat || "GCS_EW",
          x: nx,
          y: ny,
          mastHeightM: 8.0
        };
        if (cat === "GCS_EW" || /ORLAN|GCS|LEER|EW/i.test(tag)) {
          gcsCandidates.push(rec);
        } else {
          fallbackC2.push(rec);
        }
      }

      if (gcsCandidates.length) return gcsCandidates;
      if (fallbackC2.length) return fallbackC2;
      return [{ id: "ORLAN_GCS_LEER3", label: "Orlan GCS / EW (KamAZ)", category: "GCS_EW", x: 555465.5, y: 3910253.5, mastHeightM: 8.0 }];
    }

    function resolveRedOrbitTemplates(scKey) {
      const intelOrbs = (C.INTEL && Array.isArray(C.INTEL.uas_orbits))
        ? C.INTEL.uas_orbits
        : ((C.DATA && Array.isArray(C.DATA.uas_orbits)) ? C.DATA.uas_orbits : []);
      const redOrlan = [];
      const redLeer = [];
      for (let i = 0; i < intelOrbs.length; i++) {
        const o = intelOrbs[i];
        if (!o || String(o.faction || "RED").toUpperCase() === "BLUE") continue;
        const nm = String((o.id || "") + " " + (o.platform || "") + " " + (o.name || ""));
        if (/LEER/i.test(nm)) redLeer.push(o);
        else redOrlan.push(o);
      }

      const base = ecoaBaseFn(scKey);
      const defaultCenter = base === "ECOA2"
        ? [545200.0, 3897600.0]
        : (base === "ECOA3" ? [545600.0, 3917600.0] : [546500.0, 3911500.0]);
      const defaultLeerCenter = base === "ECOA2"
        ? [549200.0, 3899200.0]
        : (base === "ECOA3" ? [549400.0, 3916200.0] : [549800.0, 3908400.0]);

      if (!redOrlan.length) {
        redOrlan.push({
          id: "RED_ORLAN10_CENTRAL",
          platform: "Orlan-10",
          center_xy: defaultCenter,
          rx_m: 4200.0,
          ry_m: 1800.0,
          rot_deg: -18.0,
          period_min: 18.0,
          phase_offset: 0.0
        });
      }
      if (!redLeer.length) {
        redLeer.push({
          id: "RED_LEER3_EW",
          platform: "Orlan-10 (Leer-3 EW)",
          center_xy: defaultLeerCenter,
          rx_m: 4600.0,
          ry_m: 2100.0,
          rot_deg: -26.0,
          period_min: 16.0,
          phase_offset: 0.48
        });
      }
      return { redOrlan, redLeer };
    }

    function sampleOrbitPosition(orb, tMin, slotIdx, slotCount) {
      const cxy = Array.isArray(orb.center_xy) && orb.center_xy.length >= 2 ? orb.center_xy : [546500.0, 3911500.0];
      const rx = Math.max(400.0, Number(orb.rx_m || 4200.0)) * (1.0 + (slotIdx % 2) * 0.08);
      const ry = Math.max(300.0, Number(orb.ry_m || 1850.0)) * (1.0 + (slotIdx % 2) * 0.08);
      const rot = (Number(orb.rot_deg || 0.0) * Math.PI) / 180.0;
      const period = Math.max(4.0, Number(orb.period_min || 18.0));
      const slotPhase = (slotIdx / Math.max(1, slotCount)) * Math.PI * 2.0;
      const phase = ((tMin / period) * Math.PI * 2.0) + Number(orb.phase_offset || 0.0) + slotPhase;
      const lx = Math.cos(phase) * rx, ly = Math.sin(phase) * ry;
      const x = Number(cxy[0]) + lx * Math.cos(rot) - ly * Math.sin(rot);
      const y = Number(cxy[1]) + lx * Math.sin(rot) + ly * Math.cos(rot);
      return { x, y, orbitId: String(orb.id || "RED_UAS_ORBIT") };
    }

    function evaluateUasSortieState(tQuery, scKey, c2Nodes) {
      const tMin = Number.isFinite(Number(tQuery)) ? Number(tQuery) : 0.0;
      const effScKey = resolveActiveScenarioKey(scKey);
      const isMob = ecoaPostureFn(effScKey) === "MOBILE" || /_MOB$/i.test(effScKey);

      // Surge windows: PL PENELOPE (48..82), Main Contact / Breach (225..285), Mobile Defense CATK (255..315)
      const inPenelope = (tMin >= 48.0 && tMin <= 82.0);
      const inMainBreach = (tMin >= 225.0 && tMin <= 285.0);
      const inMobileCatk = (tMin >= 255.0 && tMin <= 315.0);
      const isSurge = Boolean(inPenelope || inMainBreach || inMobileCatk);

      let surgePhase = "STEADY_STATE";
      if (inPenelope) surgePhase = "PL_PENELOPE";
      else if (inMobileCatk && (isMob || !inMainBreach)) surgePhase = "MOBILE_DEFENSE_CATK";
      else if (inMainBreach) surgePhase = "MAIN_CONTACT_BREACH";

      const orlan10Count = isSurge ? 3 : 2;
      const leer3Count = isSurge ? 2 : 1;
      const airborneCount = orlan10Count + leer3Count; // 3 steady-state, 5 surge

      // 180-minute relief shift rotation across operational tail pool #01..#07 (out of 12 doctrinal MTOE)
      const tailPool = ["#01", "#02", "#03", "#04", "#05", "#06", "#07"];
      const minBaseT = Number.isFinite(Number(C.MIN_T)) ? Number(C.MIN_T) : -120.0;
      const shiftElapsed = Math.max(0.0, tMin - minBaseT);
      const shiftIndex = Math.floor(shiftElapsed / 180.0);
      const phaseInShiftMin = shiftElapsed - shiftIndex * 180.0;
      const reliefTransition = (shiftIndex > 0 && phaseInShiftMin <= 8.0) || (phaseInShiftMin >= 172.0);

      const rotOffset = ((shiftIndex * 3) % tailPool.length + tailPool.length) % tailPool.length;
      const rotatedPool = [];
      for (let i = 0; i < tailPool.length; i++) {
        rotatedPool.push(tailPool[(rotOffset + i) % tailPool.length]);
      }

      const activeTails = rotatedPool.slice(0, airborneCount);
      const standbyTails = rotatedPool.slice(airborneCount);

      const gcsList = extractGcsNodes(c2Nodes, tMin, effScKey);
      const { redOrlan, redLeer } = resolveRedOrbitTemplates(effScKey);
      const airframes = [];

      for (let i = 0; i < orlan10Count; i++) {
        const orb = redOrlan[i % redOrlan.length];
        const pos = sampleOrbitPosition(orb, tMin, i, orlan10Count);
        airframes.push({
          tailId: activeTails[i],
          callsign: "ORLAN-" + activeTails[i].replace("#", ""),
          platform: "Orlan-10",
          role: "EO/IR RISTA & 2S19 Fires Spotting",
          orbitId: pos.orbitId,
          x: Number(pos.x.toFixed(1)),
          y: Number(pos.y.toFixed(1)),
          altAglM: 1200.0
        });
      }
      for (let j = 0; j < leer3Count; j++) {
        const orb = redLeer[j % redLeer.length];
        const pos = sampleOrbitPosition(orb, tMin, j, leer3Count);
        const tail = activeTails[orlan10Count + j];
        airframes.push({
          tailId: tail,
          callsign: "LEER3-" + tail.replace("#", ""),
          platform: "Leer-3 (Orlan-10 EW)",
          role: "RB-341V Cellular/VHF DF & UHF Relay",
          orbitId: pos.orbitId,
          x: Number(pos.x.toFixed(1)),
          y: Number(pos.y.toFixed(1)),
          altAglM: 1200.0
        });
      }

      // #047 Evaluate DEM UHF Line-of-Sight (hObs=8.0m KamAZ mast -> hTgt=1200.0m airborne orbit)
      let uhfDirectClearCount = 0;
      for (let i = 0; i < airframes.length; i++) {
        const af = airframes[i];
        let bestGcs = gcsList[0];
        let bestDist = 1e12;
        for (let gi = 0; gi < gcsList.length; gi++) {
          const d = Math.hypot(af.x - gcsList[gi].x, af.y - gcsList[gi].y);
          if (d < bestDist) {
            bestDist = d;
            bestGcs = gcsList[gi];
          }
        }
        const los = checkDemLosSafe(bestGcs.x, bestGcs.y, af.x, af.y, 8.0, 1200.0, 90.0);
        const radioHorizonOk = (bestDist / 1000.0) <= 95.0;
        const directClear = Boolean(los.clear && radioHorizonOk);
        if (directClear) uhfDirectClearCount += 1;

        af.gcsId = bestGcs.id;
        af.gcsLabel = bestGcs.label;
        af.gcsX = Number(bestGcs.x.toFixed(1));
        af.gcsY = Number(bestGcs.y.toFixed(1));
        af.gcsDistKm = Number((bestDist / 1000.0).toFixed(2));
        af.hObsM = 8.0;
        af.hTgtM = 1200.0;
        af.directUhfLos = directClear;
        af.blockDistKm = los.blockDistKm !== null && los.blockDistKm !== undefined ? Number(Number(los.blockDistKm).toFixed(2)) : null;
        af.relayLinked = false;
        af.uhfLinkClear = directClear;
      }

      // Check airborne Leer-3 / Orlan relay bridging for any terrain-shadowed forward drone
      let uhfViableCount = 0;
      for (let i = 0; i < airframes.length; i++) {
        const af = airframes[i];
        if (!af.directUhfLos) {
          for (let r = 0; r < airframes.length; r++) {
            if (r === i || !airframes[r].directUhfLos) continue;
            const rel = airframes[r];
            const airLos = checkDemLosSafe(rel.x, rel.y, af.x, af.y, 1200.0, 1200.0, 120.0);
            if (airLos.clear && Math.hypot(rel.x - af.x, rel.y - af.y) <= 45000.0) {
              af.relayLinked = true;
              af.relayViaTail = rel.tailId;
              af.uhfLinkClear = true;
              break;
            }
          }
        }
        if (af.uhfLinkClear) uhfViableCount += 1;
      }

      const res = {
        tMin,
        scKey: effScKey,
        allocatedAirframes: 12,
        operationalAirframes: 7,
        isSurge,
        surgePhase,
        orlan10Count,
        leer3Count,
        airborneCount,
        standbyRefitCount: standbyTails.length,
        shiftIndex,
        shiftDurationMin: 180,
        reliefTransition,
        activeTails,
        standbyTails,
        airframes,
        uhfDirectClearCount,
        uhfViableCount,
        uhfAllLinksViable: uhfViableCount === airframes.length,
        primaryGcs: gcsList[0]
      };
      _lastTelemetry.uas = res;
      return res;
    }

    /* Convenience speed-cap helper for non-holonomic solver integration */
    function applyVehicleStepSpeedCaps(vp, cmdSpeedMps) {
      let spd = Number.isFinite(Number(cmdSpeedMps)) ? Number(cmdSpeedMps) : 0.0;
      if (!vp) return spd;
      if (vp.wadiFordFactor !== undefined && Number.isFinite(Number(vp.wadiFordFactor))) {
        spd *= Number(vp.wadiFordFactor);
      }
      if (vp.idmCapKmh !== undefined && Number.isFinite(Number(vp.idmCapKmh))) {
        spd = Math.min(spd, Number(vp.idmCapKmh) / 3.6);
      }
      if (vp.breachCapKmh !== undefined && Number.isFinite(Number(vp.breachCapKmh))) {
        spd = Math.min(spd, Number(vp.breachCapKmh) / 3.6);
      }
      if (vp.bermCreepCapKmh !== undefined && Number.isFinite(Number(vp.bermCreepCapKmh))) {
        spd = Math.min(spd, Number(vp.bermCreepCapKmh) / 3.6);
      }
      return Math.max(0.0, spd);
    }

    function getStep1Telemetry() {
      return {
        cohort: _lastTelemetry.cohort,
        dismountSample: _lastTelemetry.dismountSample,
        bpPaa: _lastTelemetry.bpPaa,
        uas: _lastTelemetry.uas
      };
    }

    return {
      applyPreKinematicsCohortTargets,
      computeDismountRampProgress,
      enrichStep1BpAndPaaPhysics,
      evaluateUasSortieState,
      applyVehicleStepSpeedCaps,
      locateActiveBreach,
      getStep1Telemetry,
      clearCaches
    };
  };
})();
""".strip()


def get_step1_cohort_physics_js() -> str:
    """Return clean, zero-CDN ES6 browser JS defining window.__createStep1CohortPhysics(ctx)."""
    return STEP1_COHORT_PHYSICS_JS


__all__ = ["STEP1_COHORT_PHYSICS_JS", "get_step1_cohort_physics_js"]
