"""Layer 7 Workbench Extension — DEM-Traced Pass Route, Corridor Envelope & Interactive 3D Isometric Sand-Table.

Provides `window.__extPass3d` for BOTH the Live Wargame Map (`#mapCanvas` + `#inspectorSheet`)
and the S2 Tactical Field Suite (`Terrain & 30-Pass LiDAR Atlas`):
  1. `computePassRouteGeometry(prof)`: Snaps to surveyed Fort Irwin GIS tracks (`msrs` / `roads_minor`)
     or traces a bare-earth LiDAR valley-thalweg spline (`Ingress -> Saddle -> Debouch`, ~2.4 km)
     and raycasts perpendicular local `<=18 deg` wheeled & `<=25 deg` tracked canyon walls + tight local
     `A-A'` saddle cross-section (`+/-450..880 m`, preventing multi-km neighboring-basin blowouts).
  2. `drawMapPassCorridor(ctx, prof, worldToScreen, zoom, state)`: Illuminates the selected pass's
     traversable `<=18 deg` corridor envelope, dashed canyon walls, `A-A'` transect, and directional
     `INGRESS -> Saddle -> DEBOUCH` route arrows directly on the 2D live map.
  3. `buildTrueLidarPassXsecSvg(prof, opts)`: 97-sample real-DEM local canyon cross-section SVG
     (`class="pass-xsec-svg"`, `preserveAspectRatio="xMidYMid meet"`).
  4. `mountInteractivePass3dCard(container, prof, opts)`: Zero-WebGL-context-bloat 60-FPS orthographic
     3D Isometric Cutaway Terrain Block ("Digital Sand Table") with geological bedrock cutaway skirts,
     draped 10m/50m contours, `<=18 deg` / `>18 deg` ISV crag tint, 3D route ribbon, 1-finger drag-to-orbit,
     and 1-tap `[3D Iso] [Approach] [81st Ovw] [2D Route]` + `[Crags]` controls.
"""
from __future__ import annotations


def get_step5_pass_terrain_3d_js() -> str:
    return r"""
(function () {
  "use strict";

  const PASS3D_CSS = `
    .p3d-card {
      border-radius: 11px;
      background: rgba(15, 23, 42, 0.58);
      border: 1px solid rgba(148, 163, 184, 0.28);
      padding: 7px 8px 8px 8px;
      margin: 5px 0 6px 0;
      display: flex;
      flex-direction: column;
      gap: 6px;
      user-select: none;
      -webkit-user-select: none;
    }
    [data-ui-theme="vellum"] .p3d-card {
      background: rgba(250, 246, 236, 0.94);
      border-color: rgba(15, 23, 42, 0.18);
    }
    #appShell[data-apple-glass="1"] .p3d-card {
      background: var(--lg-well-bg, rgba(28, 25, 21, 0.48));
      border-color: var(--lg-well-border, rgba(255, 255, 255, 0.36));
    }
    .p3d-bar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 3px;
      flex-wrap: nowrap;
      overflow-x: auto;
      scrollbar-width: none;
    }
    .p3d-bar::-webkit-scrollbar { display: none; }
    .p3d-pills {
      display: flex;
      align-items: center;
      gap: 3px;
      flex-wrap: nowrap;
    }
    .p3d-pill {
      appearance: none;
      border: 1px solid rgba(148, 163, 184, 0.34);
      background: rgba(30, 41, 59, 0.72);
      color: #e2e8f0;
      font-family: var(--mono, ui-monospace, SFMono-Regular, Menlo, monospace);
      font-size: 11px;
      font-weight: 800;
      padding: 4px 6.5px;
      border-radius: 6px;
      cursor: pointer;
      line-height: 1.15;
      white-space: nowrap;
      transition: all 0.12s ease;
    }
    [data-ui-theme="vellum"] .p3d-pill {
      background: #ffffff;
      color: #1e293b;
      border-color: rgba(15, 23, 42, 0.22);
    }
    #appShell[data-apple-glass="1"] .p3d-pill {
      background: rgba(20, 18, 15, 0.46);
      border-color: rgba(255, 255, 255, 0.32);
      color: var(--ui-ink, #ffffff);
    }
    .p3d-pill.active {
      background: linear-gradient(180deg, #ea580c, #c2410c) !important;
      border-color: rgba(253, 186, 116, 0.85) !important;
      color: #ffffff !important;
    }
    .p3d-pill.crag-on {
      background: rgba(16, 185, 129, 0.28) !important;
      border-color: rgba(52, 211, 153, 0.80) !important;
      color: #ecfdf5 !important;
    }
    [data-ui-theme="vellum"] .p3d-pill.crag-on {
      color: #065f46 !important;
    }
    .p3d-canvas-wrap {
      position: relative;
      width: 100%;
      border-radius: 8px;
      overflow: hidden;
      border: 1px solid rgba(148, 163, 184, 0.28);
      background: #1c1916;
      touch-action: none;
      cursor: grab;
    }
    .p3d-canvas-wrap:active {
      cursor: grabbing;
    }
    .p3d-canvas {
      width: 100%;
      height: 176px;
      display: block;
    }
    .p3d-card.study-lg .p3d-canvas {
      height: 248px;
    }
    .p3d-hint {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      font-family: var(--mono, ui-monospace, Menlo, monospace);
      font-size: 11px;
      color: rgba(226, 232, 240, 0.84);
      flex-wrap: wrap;
    }
    [data-ui-theme="vellum"] .p3d-hint {
      color: #475569;
    }
    #appShell[data-apple-glass="1"] .p3d-hint {
      color: var(--ui-ink-2, #ebe5d8);
    }
    .p3d-legend-dot {
      display: inline-block;
      width: 8px;
      height: 8px;
      border-radius: 2px;
      margin-right: 3px;
      vertical-align: -1px;
    }
  `;

  let _cssInjected = false;
  function ensureCss() {
    if (_cssInjected || typeof document === "undefined") return;
    if (!document.getElementById("extPass3dStyles")) {
      const st = document.createElement("style");
      st.id = "extPass3dStyles";
      st.textContent = PASS3D_CSS;
      document.head.appendChild(st);
    }
    _cssInjected = true;
  }

  function esc(s) {
    return String(s === undefined || s === null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function samp(wx, wy) {
    if (typeof window !== "undefined" && typeof window.sampleTerrain === "function") {
      return window.sampleTerrain(wx, wy, true);
    }
    return { elevM: 900, slopeDeg: 4 };
  }

  function wrapAngleRad(a) {
    let r = a;
    while (r > Math.PI) r -= Math.PI * 2;
    while (r < -Math.PI) r += Math.PI * 2;
    return r;
  }

  const _geomCache = new Map();
  const _meshCache = new Map();

  // Extract surveyed road polylines from __NORTH_MARCH_TERRAIN__.vector_map once
  let _cachedRoadPolys = null;
  function getSurveyedRoadPolys() {
    if (_cachedRoadPolys) return _cachedRoadPolys;
    const out = [];
    const tp = (typeof window !== "undefined" && window.__NORTH_MARCH_TERRAIN__) || null;
    const vm = tp && tp.vector_map;
    if (!vm) return out;
    const addList = (arr, isMajor) => {
      if (!Array.isArray(arr)) return;
      for (let i = 0; i < arr.length; i++) {
        const item = arr[i];
        const pts = Array.isArray(item) ? item : (item && Array.isArray(item.pts) ? item.pts : null);
        if (pts && pts.length >= 2 && Array.isArray(pts[0])) {
          out.push({ pts, isMajor });
        }
      }
    };
    addList(vm.msrs, true);
    addList(vm.roads_minor, false);
    _cachedRoadPolys = out;
    return out;
  }

  // Trace bare-earth LiDAR valley-thalweg leg from (sx, sy) along initAzRad (compass rad: 0=N, pi/2=E)
  function traceValleyLeg(sx, sy, initAzRad, maxDistM, saddleElevM) {
    const stepM = 36.0;
    const nSteps = Math.round(maxDistM / stepM);
    const pts = [];
    let cx = sx, cy = sy, curAz = initAzRad;
    const maxTurnStep = (34.0 * Math.PI) / 180.0;
    const maxDriftFromCorridor = (66.0 * Math.PI) / 180.0;

    for (let st = 0; st < nSteps; st++) {
      let bestCost = 1e18;
      let bestAz = curAz;
      for (let k = -6; k <= 6; k++) {
        const delta = (k / 6.0) * maxTurnStep;
        const candAz = curAz + delta;
        const drift = wrapAngleRad(candAz - initAzRad);
        if (Math.abs(drift) > maxDriftFromCorridor) continue;

        const ux = Math.sin(candAz), uy = Math.cos(candAz);
        const px = Math.cos(candAz), py = -Math.sin(candAz); // right-hand perpendicular

        const x1 = cx + ux * stepM, y1 = cy + uy * stepM;
        const x2 = cx + ux * (stepM * 2.2), y2 = cy + uy * (stepM * 2.2);
        const t1 = samp(x1, y1);
        const t2 = samp(x2, y2);
        const tL = samp(x1 - px * 32.0, y1 - py * 32.0);
        const tR = samp(x1 + px * 32.0, y1 + py * 32.0);

        const slp1 = Number(t1.slopeDeg || 0);
        const slp2 = Number(t2.slopeDeg || 0);
        const z1 = Number(t1.elevM || saddleElevM);
        const z2 = Number(t2.elevM || saddleElevM);
        // Positive concavity = flanking ground is higher than center -> natural valley/wadi channel!
        const valleyConcavity = Math.max(-18.0, Math.min(28.0, ((Number(tL.elevM || z1) + Number(tR.elevM || z1)) * 0.5) - z1));
        const wallPenalty = Math.max(0.0, slp1 - 17.5) * 18.0 + Math.max(0.0, slp2 - 19.0) * 10.0;
        // Prefer staying at or below saddle elevation (descending out of the pass into approach/debouch basins)
        const climbPenalty = Math.max(0.0, z1 - saddleElevM - 6.0) * 3.4 + (z1 - saddleElevM) * 0.85 + (z2 - saddleElevM) * 0.55;

        const cost = climbPenalty + slp1 * 3.5 + slp2 * 2.1 + wallPenalty - valleyConcavity * 0.55
          + Math.abs(delta) * 5.0 + Math.abs(drift) * 2.4;
        if (cost < bestCost) {
          bestCost = cost;
          bestAz = candAz;
        }
      }
      curAz = bestAz;
      cx += Math.sin(curAz) * stepM;
      cy += Math.cos(curAz) * stepM;
      pts.push([cx, cy]);
    }
    return pts;
  }

  // Try matching a surveyed Fort Irwin GIS road/track passing right through the saddle
  function extractSurveyedPassPolyline(sx, sy, azRad, halfLenM) {
    const roads = getSurveyedRoadPolys();
    const dirX = Math.sin(azRad), dirY = Math.cos(azRad);
    let bestMatch = null;
    let bestScore = 95.0; // must pass within <=85m of saddle

    for (let r = 0; r < roads.length; r++) {
      const pts = roads[r].pts;
      for (let i = 0; i < pts.length - 1; i++) {
        const ax = Number(pts[i][0]), ay = Number(pts[i][1]);
        const bx = Number(pts[i + 1][0]), by = Number(pts[i + 1][1]);
        const dx = bx - ax, dy = by - ay;
        const segLen2 = dx * dx + dy * dy;
        if (segLen2 < 1.0) continue;
        const t = Math.max(0.0, Math.min(1.0, ((sx - ax) * dx + (sy - ay) * dy) / segLen2));
        const qx = ax + dx * t, qy = ay + dy * t;
        const dist = Math.hypot(sx - qx, sy - qy);
        if (dist > 85.0) continue;

        const segLen = Math.sqrt(segLen2);
        const dot = (dx * dirX + dy * dirY) / segLen; // cos of angle between road & corridor azimuth
        if (Math.abs(dot) < 0.62) continue; // > ~51 deg off corridor azimuth -> cross-trail, ignore

        const score = dist - (roads[r].isMajor ? 14.0 : 0.0) - Math.abs(dot) * 12.0;
        if (score < bestScore) {
          bestScore = score;
          bestMatch = { pts, segIdx: i, t, orientSign: dot >= 0 ? 1 : -1, isMajor: roads[r].isMajor };
        }
      }
    }
    if (!bestMatch) return null;

    // Orient polyline along corridorAzDeg and slice +/- halfLenM around saddle projection
    const rawPts = bestMatch.orientSign > 0 ? bestMatch.pts.slice() : bestMatch.pts.slice().reverse();
    let bestIdx = 0, bestD = 1e18;
    for (let i = 0; i < rawPts.length; i++) {
      const d = Math.hypot(Number(rawPts[i][0]) - sx, Number(rawPts[i][1]) - sy);
      if (d < bestD) { bestD = d; bestIdx = i; }
    }

    const back = [];
    let accB = 0;
    for (let i = bestIdx; i > 0 && accB < halfLenM; i--) {
      const x0 = Number(rawPts[i][0]), y0 = Number(rawPts[i][1]);
      const x1 = Number(rawPts[i - 1][0]), y1 = Number(rawPts[i - 1][1]);
      const d = Math.hypot(x1 - x0, y1 - y0);
      if (accB + d > halfLenM && d > 1) {
        const f = (halfLenM - accB) / d;
        back.push([x0 + (x1 - x0) * f, y0 + (y1 - y0) * f]);
        accB = halfLenM;
        break;
      }
      back.push([x1, y1]);
      accB += d;
    }

    const fwd = [];
    let accF = 0;
    for (let i = bestIdx; i < rawPts.length - 1 && accF < halfLenM; i++) {
      const x0 = Number(rawPts[i][0]), y0 = Number(rawPts[i][1]);
      const x1 = Number(rawPts[i + 1][0]), y1 = Number(rawPts[i + 1][1]);
      const d = Math.hypot(x1 - x0, y1 - y0);
      if (accF + d > halfLenM && d > 1) {
        const f = (halfLenM - accF) / d;
        fwd.push([x0 + (x1 - x0) * f, y0 + (y1 - y0) * f]);
        accF = halfLenM;
        break;
      }
      fwd.push([x1, y1]);
      accF += d;
    }

    // Extend seamlessly via DEM valley-thalweg if surveyed segment ended short of halfLenM
    if (accB < halfLenM - 120) {
      const tipB = back.length ? back[back.length - 1] : [Number(rawPts[bestIdx][0]), Number(rawPts[bestIdx][1])];
      const extB = traceValleyLeg(tipB[0], tipB[1], azRad + Math.PI, halfLenM - accB, samp(sx, sy).elevM);
      for (let k = 0; k < extB.length; k++) back.push(extB[k]);
    }
    if (accF < halfLenM - 120) {
      const tipF = fwd.length ? fwd[fwd.length - 1] : [Number(rawPts[bestIdx][0]), Number(rawPts[bestIdx][1])];
      const extF = traceValleyLeg(tipF[0], tipF[1], azRad, halfLenM - accF, samp(sx, sy).elevM);
      for (let k = 0; k < extF.length; k++) fwd.push(extF[k]);
    }

    const joined = back.reverse().concat([[Number(rawPts[bestIdx][0]), Number(rawPts[bestIdx][1])]], fwd);
    return joined.length >= 4 ? joined : null;
  }

  // Resample polyline to uniform stepM spacing
  function resampleUniform(pts, stepM) {
    if (!pts || pts.length < 2) return pts || [];
    const cum = [0];
    for (let i = 1; i < pts.length; i++) {
      cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
    }
    const total = cum[cum.length - 1];
    if (total < stepM) return pts.slice();
    const n = Math.max(4, Math.round(total / stepM));
    const out = [];
    let j = 0;
    for (let k = 0; k <= n; k++) {
      const targetS = (total * k) / n;
      while (j < cum.length - 2 && cum[j + 1] < targetS) j++;
      const seg = Math.max(1e-6, cum[j + 1] - cum[j]);
      const f = Math.max(0, Math.min(1, (targetS - cum[j]) / seg));
      out.push([
        pts[j][0] + (pts[j + 1][0] - pts[j][0]) * f,
        pts[j][1] + (pts[j + 1][1] - pts[j][1]) * f,
      ]);
    }
    return out;
  }

  function computePassRouteGeometry(prof) {
    if (!prof || !prof.xy) return null;
    const key = String(prof.id || prof.passId || prof.gateId || (prof.xy[0] + "," + prof.xy[1]));
    if (_geomCache.has(key)) return _geomCache.get(key);

    const sx = Number(prof.xy[0]), sy = Number(prof.xy[1]);
    const azDeg = Number(prof.corridorAzDeg !== undefined ? prof.corridorAzDeg : (prof.corridor_azimuth_deg || 180));
    const azRad = (azDeg * Math.PI) / 180.0;
    const saddleElevM = Number(prof.saddleElevM !== undefined ? prof.saddleElevM : (prof.saddle_elev_m || samp(sx, sy).elevM));
    const w18Cat = Math.max(12, Number(prof.throatW18M !== undefined ? prof.throatW18M : (prof.throat_width_18deg_m || 180)));
    const w25Cat = Math.max(w18Cat, Number(prof.throatW25M !== undefined ? prof.throatW25M : (prof.throat_width_25deg_m || 480)));
    const halfRouteM = 1220.0;

    let rawPoly = extractSurveyedPassPolyline(sx, sy, azRad, halfRouteM);
    const routeSource = rawPoly ? "Surveyed GIS Pass Track" : "LiDAR Thalweg Route";
    if (!rawPoly) {
      const backLeg = traceValleyLeg(sx, sy, azRad + Math.PI, halfRouteM, saddleElevM);
      const fwdLeg = traceValleyLeg(sx, sy, azRad, halfRouteM, saddleElevM);
      rawPoly = backLeg.reverse().concat([[sx, sy]], fwdLeg);
    }

    let poly = resampleUniform(rawPoly, 38.0);
    // Find index closest to true saddle so we keep saddle pinned while lightly smoothing
    let sadIdx = Math.floor(poly.length / 2), bestSadD = 1e18;
    for (let i = 0; i < poly.length; i++) {
      const d = Math.hypot(poly[i][0] - sx, poly[i][1] - sy);
      if (d < bestSadD) { bestSadD = d; sadIdx = i; }
    }
    for (let pass = 0; pass < 3; pass++) {
      const next = poly.map((p) => [p[0], p[1]]);
      for (let i = 1; i < poly.length - 1; i++) {
        const w = (i === sadIdx) ? 0.12 : 0.28;
        next[i][0] = poly[i][0] * (1 - 2 * w) + (poly[i - 1][0] + poly[i + 1][0]) * w;
        next[i][1] = poly[i][1] * (1 - 2 * w) + (poly[i - 1][1] + poly[i + 1][1]) * w;
      }
      poly = next;
    }

    // Build stations with tangents, normals, and DEM-raycasted left/right <=18 deg & <=25 deg canyon walls
    const stations = [];
    let cumS = 0;
    for (let i = 0; i < poly.length; i++) {
      if (i > 0) cumS += Math.hypot(poly[i][0] - poly[i - 1][0], poly[i][1] - poly[i - 1][1]);
      const i0 = Math.max(0, i - 1), i1 = Math.min(poly.length - 1, i + 1);
      let tx = poly[i1][0] - poly[i0][0], ty = poly[i1][1] - poly[i0][1];
      const tLen = Math.hypot(tx, ty) || 1.0;
      tx /= tLen; ty /= tLen;
      // Right-hand perpendicular vector looking forward from Ingress -> Debouch: (ty, -tx)
      // Left-hand perpendicular vector looking forward: (-ty, tx)
      const rx = ty, ry = -tx;
      const tCenter = samp(poly[i][0], poly[i][1]);
      const zC = Number(tCenter.elevM || saddleElevM);

      const maxRayM = Math.min(460.0, Math.max(110.0, Math.min(w18Cat, 560.0) * 0.92 + 120.0));
      const castSide = (dirSign) => {
        let d18 = maxRayM, d25 = maxRayM;
        let hit18 = false, hit25 = false;
        for (let d = 14.0; d <= maxRayM; d += 14.0) {
          const wx = poly[i][0] + rx * dirSign * d;
          const wy = poly[i][1] + ry * dirSign * d;
          const ts = samp(wx, wy);
          const slp = Number(ts.slopeDeg || 0);
          const dz = Number(ts.elevM || zC) - zC;
          if (!hit18 && (slp > 18.2 || dz > 18.0)) {
            d18 = Math.max(10.0, d - 7.0);
            hit18 = true;
          }
          if (!hit25 && (slp > 25.2 || dz > 40.0)) {
            d25 = Math.max(d18, d - 7.0);
            hit25 = true;
            break;
          }
        }
        return { d18, d25 };
      };
      const leftW = castSide(-1.0);
      const rightW = castSide(1.0);
      stations.push({
        x: poly[i][0], y: poly[i][1], s: cumS,
        elevM: zC, slopeDeg: Number(tCenter.slopeDeg || 0),
        tx, ty, rx, ry,
        w18L: leftW.d18, w18R: rightW.d18,
        w25L: leftW.d25, w25R: rightW.d25,
      });
    }

    // Smooth wall widths along route so corridor envelope has clean, organic mountain-wall contours
    for (let pass = 0; pass < 2; pass++) {
      const cL = stations.map((s) => s.w18L), cR = stations.map((s) => s.w18R);
      for (let i = 1; i < stations.length - 1; i++) {
        stations[i].w18L = cL[i] * 0.5 + (cL[i - 1] + cL[i + 1]) * 0.25;
        stations[i].w18R = cR[i] * 0.5 + (cR[i - 1] + cR[i + 1]) * 0.25;
      }
    }

    // True Local Canyon Cross-Section A (Left) -> A' (Right) perpendicular to saddle tangent!
    const sadSt = stations[sadIdx] || {
      x: sx, y: sy, rx: Math.cos(azRad), ry: -Math.sin(azRad), tx: Math.sin(azRad), ty: Math.cos(azRad),
    };
    const px = sadSt.rx, py = sadSt.ry; // -offM = Left (A), +offM = Right (A')

    // Locate immediate local flanking ridge crests (140m .. 920m from saddle) so wide basins never blow out to +/-2.1 km!
    const findLocalCrest = (dirSign) => {
      let peakE = saddleElevM;
      let peakD = Math.min(340, Math.max(160, w18Cat * 0.75));
      for (let d = 40; d <= 920; d += 16) {
        const z = Number(samp(sx + px * dirSign * d, sy + py * dirSign * d).elevM || saddleElevM);
        if (z > peakE) {
          peakE = z;
          peakD = d;
        } else if (d > 220 && peakE - saddleElevM > 18.0 && z < peakE - 14.0) {
          // Passed over the immediate flanking ridge crest and started descending into the next basin! Stop here!
          break;
        }
      }
      return { distM: peakD, elevM: peakE };
    };
    const leftCrest = findLocalCrest(-1.0);
    const rightCrest = findLocalCrest(1.0);
    const xsecHalfM = Math.round(
      Math.max(400.0, Math.min(880.0, Math.max(leftCrest.distM, rightCrest.distM) * 1.18, Math.min(w18Cat, 520.0) * 1.45))
    );

    const N_XSEC = 96;
    const xsecSamples = [];
    let minXE = Infinity, maxXE = -Infinity;
    for (let i = 0; i <= N_XSEC; i++) {
      const offM = -xsecHalfM + (2.0 * xsecHalfM * i) / N_XSEC;
      const wx = sx + px * offM, wy = sy + py * offM;
      const ts = samp(wx, wy);
      const e = Number(ts.elevM || saddleElevM);
      if (e < minXE) minXE = e;
      if (e > maxXE) maxXE = e;
      xsecSamples.push({ offM, wx, wy, elevM: e, slopeDeg: Number(ts.slopeDeg || 0) });
    }

    // Connected traversable floor around offM = 0 within the local canyon window
    const midIdx = Math.round(N_XSEC / 2);
    let i18L = midIdx, i18R = midIdx, i25L = midIdx, i25R = midIdx;
    while (i18L > 0 && xsecSamples[i18L - 1].slopeDeg <= 18.4 && xsecSamples[i18L - 1].elevM - saddleElevM <= 22.0) i18L--;
    while (i18R < N_XSEC && xsecSamples[i18R + 1].slopeDeg <= 18.4 && xsecSamples[i18R + 1].elevM - saddleElevM <= 22.0) i18R++;
    while (i25L > 0 && xsecSamples[i25L - 1].slopeDeg <= 25.4 && xsecSamples[i25L - 1].elevM - saddleElevM <= 48.0) i25L--;
    while (i25R < N_XSEC && xsecSamples[i25R + 1].slopeDeg <= 25.4 && xsecSamples[i25R + 1].elevM - saddleElevM <= 48.0) i25R++;

    const geom = {
      key,
      sx, sy, azDeg, azRad, saddleElevM,
      w18Cat, w25Cat,
      routeSource,
      stations,
      sadIdx,
      totalLenM: cumS,
      perpX: px, perpY: py,
      leftCrest, rightCrest,
      xsecHalfM,
      xsecSamples,
      xsecMinE: minXE,
      xsecMaxE: maxXE,
      local18Span: [
        Math.min(-Math.min(w18Cat * 0.5, xsecHalfM * 0.72), xsecSamples[i18L].offM),
        Math.max(Math.min(w18Cat * 0.5, xsecHalfM * 0.72), xsecSamples[i18R].offM),
      ],
      local25Span: [
        Math.min(xsecSamples[i18L].offM, xsecSamples[i25L].offM),
        Math.max(xsecSamples[i18R].offM, xsecSamples[i25R].offM),
      ],
    };
    _geomCache.set(key, geom);
    return geom;
  }

  // ==================== 1. LIVE 2D MAP PASS ROUTE & CORRIDOR HIGHLIGHTER ====================
  function drawMapPassCorridor(ctx, prof, worldToScreen, zoom, state) {
    if (!ctx || !prof || typeof worldToScreen !== "function") return;
    const geom = computePassRouteGeometry(prof);
    if (!geom || geom.stations.length < 4) return;
    const sts = geom.stations;
    const isLight = !state || state.mapStyle === "topo";

    ctx.save();

    // 1. Shaded <=18 deg Wheeled Traversable Corridor Envelope
    ctx.beginPath();
    for (let i = 0; i < sts.length; i++) {
      const s = sts[i];
      const p = worldToScreen(s.x - s.rx * s.w18L, s.y - s.ry * s.w18L);
      if (i === 0) ctx.moveTo(p[0], p[1]);
      else ctx.lineTo(p[0], p[1]);
    }
    for (let i = sts.length - 1; i >= 0; i--) {
      const s = sts[i];
      const p = worldToScreen(s.x + s.rx * s.w18R, s.y + s.ry * s.w18R);
      ctx.lineTo(p[0], p[1]);
    }
    ctx.closePath();
    ctx.fillStyle = isLight ? "rgba(245, 158, 11, 0.20)" : "rgba(250, 204, 21, 0.19)";
    ctx.fill();

    // Left & Right <=18 deg Canyon-Wall Limit Lines
    const strokeWallSide = (sign, keyProp) => {
      ctx.beginPath();
      for (let i = 0; i < sts.length; i++) {
        const s = sts[i];
        const w = s[keyProp];
        const p = worldToScreen(s.x + s.rx * sign * w, s.y + s.ry * sign * w);
        if (i === 0) ctx.moveTo(p[0], p[1]);
        else ctx.lineTo(p[0], p[1]);
      }
      ctx.setLineDash([6, 4]);
      ctx.lineWidth = 1.8;
      ctx.strokeStyle = isLight ? "rgba(180, 83, 9, 0.82)" : "rgba(251, 191, 36, 0.82)";
      ctx.stroke();
      ctx.setLineDash([]);
    };
    strokeWallSide(-1.0, "w18L");
    strokeWallSide(1.0, "w18R");

    // 2. Perpendicular A -- A' Saddle Transect Line across exact +/-xsecHalfM endpoints (matching 3D/2D/X-Sec 1:1!)
    if (zoom >= 7.0) {
      const aL = worldToScreen(geom.sx - geom.perpX * geom.xsecHalfM, geom.sy - geom.perpY * geom.xsecHalfM);
      const aR = worldToScreen(geom.sx + geom.perpX * geom.xsecHalfM, geom.sy + geom.perpY * geom.xsecHalfM);
      ctx.beginPath();
      ctx.moveTo(aL[0], aL[1]);
      ctx.lineTo(aR[0], aR[1]);
      ctx.setLineDash([4, 3]);
      ctx.lineWidth = 2.2;
      ctx.strokeStyle = isLight ? "#0369a1" : "#38bdf8";
      ctx.stroke();
      ctx.setLineDash([]);

      const drawEndDot = (pt, lbl) => {
        ctx.fillStyle = isLight ? "#0369a1" : "#0284c7";
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.arc(pt[0], pt[1], 7.5, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        ctx.font = "800 9.5px ui-monospace, Menlo, monospace";
        ctx.fillStyle = "#ffffff";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(lbl, pt[0], pt[1] + 0.5);
      };
      drawEndDot(aL, "A");
      drawEndDot(aR, "A'");
    }

    // 3. Cased Pass Route Centerline (Ingress -> Saddle -> Debouch)
    const scrPts = sts.map((s) => worldToScreen(s.x, s.y));
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.beginPath();
    for (let i = 0; i < scrPts.length; i++) {
      if (i === 0) ctx.moveTo(scrPts[i][0], scrPts[i][1]);
      else ctx.lineTo(scrPts[i][0], scrPts[i][1]);
    }
    ctx.strokeStyle = "rgba(15, 23, 42, 0.90)";
    ctx.lineWidth = 6.2;
    ctx.stroke();
    ctx.strokeStyle = isLight ? "#ea580c" : "#fde047";
    ctx.lineWidth = 3.2;
    ctx.stroke();

    // 4. Directional Flow Chevrons (➤) along Pass Route
    const stepIdx = Math.max(5, Math.round(sts.length / 7));
    for (let i = stepIdx; i < scrPts.length - 3; i += stepIdx) {
      const p0 = scrPts[i - 1], p1 = scrPts[i + 1];
      const dx = p1[0] - p0[0], dy = p1[1] - p0[1];
      if (Math.hypot(dx, dy) < 8) continue;
      const ang = Math.atan2(dy, dx);
      ctx.save();
      ctx.translate(scrPts[i][0], scrPts[i][1]);
      ctx.rotate(ang);
      ctx.beginPath();
      ctx.moveTo(6.2, 0);
      ctx.lineTo(-4.8, -4.6);
      ctx.lineTo(-2.4, 0);
      ctx.lineTo(-4.8, 4.6);
      ctx.closePath();
      ctx.fillStyle = "#fde047";
      ctx.strokeStyle = "#0f172a";
      ctx.lineWidth = 1.6;
      ctx.stroke();
      ctx.fill();
      ctx.restore();
    }

    // 5. INGRESS & DEBOUCH Endpoint Callout Badges
    if (zoom >= 6.0) {
      const drawEndpointBadge = (pt, txt, bgCol) => {
        ctx.font = "800 9.5px ui-monospace, Menlo, monospace";
        const w = Math.ceil(ctx.measureText(txt).width + 12);
        const h = 16;
        const bx = Math.round(pt[0] - w * 0.5);
        const by = Math.round(pt[1] - h * 0.5);
        ctx.fillStyle = bgCol;
        ctx.strokeStyle = "#fde047";
        ctx.lineWidth = 1.3;
        ctx.beginPath();
        if (ctx.roundRect) ctx.roundRect(bx, by, w, h, 4);
        else ctx.rect(bx, by, w, h);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#ffffff";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(txt, bx + w * 0.5, by + h * 0.5 + 0.5);
      };
      drawEndpointBadge(scrPts[0], "INGRESS", "rgba(15, 23, 42, 0.92)");
      drawEndpointBadge(scrPts[scrPts.length - 1], "DEBOUCH", "rgba(154, 52, 18, 0.94)");
    }

    ctx.restore();
  }

  // ==================== 2. TRUE BARE-EARTH LIDAR LOCAL CANYON CROSS-SECTION SVG ====================
  function buildTrueLidarPassXsecSvg(prof, opts) {
    const geom = computePassRouteGeometry(prof);
    if (!geom) return "";
    const large = Boolean(opts && opts.largeLabels);
    const W = large ? 520 : 420;
    const H = large ? 178 : 126;
    const padL = large ? 46 : 42;
    const padR = large ? 18 : 16;
    const padT = large ? 22 : 17;
    const padB = large ? 28 : 20;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const halfM = geom.xsecHalfM;
    const minE = geom.xsecMinE;
    const maxE = Math.max(minE + 24.0, geom.xsecMaxE);
    const spanE = maxE - minE;
    const xOf = (off) => padL + ((off + halfM) / (2.0 * halfM)) * plotW;
    const yOf = (el) => padT + plotH - ((el - minE) / spanE) * plotH;

    const polyPts = geom.xsecSamples.map((s) => `${xOf(s.offM).toFixed(1)},${yOf(s.elevM).toFixed(1)}`).join(" ");
    const fillPts = `${padL},${padT + plotH} ${polyPts} ${padL + plotW},${padT + plotH}`;

    const x18L = Math.max(padL, xOf(geom.local18Span[0]));
    const x18R = Math.min(padL + plotW, xOf(geom.local18Span[1]));
    const x25L = Math.max(padL, xOf(geom.local25Span[0]));
    const x25R = Math.min(padL + plotW, xOf(geom.local25Span[1]));
    const ySad = Math.min(padT + plotH - 3, Math.max(padT + 3, yOf(geom.saddleElevM)));

    const fSm = large ? 12 : 11;
    const fmtW = (m) => (m >= 1000 ? (m / 1000).toFixed(2) + "km" : Math.round(m) + "m");
    const lCrestE = Math.round(geom.leftCrest.elevM);
    const rCrestE = Math.round(geom.rightCrest.elevM);

    return (
      `<svg class="pass-xsec-svg s2-transect-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" style="width:100%;height:auto;display:block;" role="img" aria-label="Bare-earth LiDAR local canyon saddle cross-section">` +
        `<rect x="${padL}" y="${padT}" width="${plotW}" height="${plotH}" rx="5" fill="rgba(148,163,184,0.09)" stroke="rgba(148,163,184,0.24)"/>` +
        `<rect x="${x25L.toFixed(1)}" y="${padT}" width="${Math.max(2, x25R - x25L).toFixed(1)}" height="${plotH}" fill="rgba(245,158,11,0.15)"/>` +
        `<rect x="${x18L.toFixed(1)}" y="${padT}" width="${Math.max(2, x18R - x18L).toFixed(1)}" height="${plotH}" fill="rgba(56,189,248,0.24)"/>` +
        `<polygon points="${fillPts}" fill="rgba(166,142,106,0.44)"/>` +
        `<polyline points="${polyPts}" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"/>` +
        `<line x1="${xOf(0).toFixed(1)}" y1="${padT}" x2="${xOf(0).toFixed(1)}" y2="${padT + plotH}" stroke="#38bdf8" stroke-dasharray="4,3" stroke-width="1.5"/>` +
        `<circle cx="${xOf(0).toFixed(1)}" cy="${ySad.toFixed(1)}" r="4.2" fill="#f59e0b" stroke="#0f172a" stroke-width="1.4"/>` +
        `<text x="${padL - 4}" y="${padT + 10}" text-anchor="end" font-family="ui-monospace, Menlo, monospace" font-size="${fSm}" font-weight="700" fill="currentColor">${Math.round(maxE)}m</text>` +
        `<text x="${padL - 4}" y="${padT + plotH}" text-anchor="end" font-family="ui-monospace, Menlo, monospace" font-size="${fSm}" font-weight="700" fill="currentColor">${Math.round(minE)}m</text>` +
        `<text x="${padL + 2}" y="${padT - 5}" font-family="ui-monospace, Menlo, monospace" font-size="${fSm}" font-weight="800" fill="#38bdf8">A (${lCrestE}m) &middot; &le;18&deg; ${esc(fmtW(geom.w18Cat))}</text>` +
        `<text x="${padL + plotW - 2}" y="${padT - 5}" text-anchor="end" font-family="ui-monospace, Menlo, monospace" font-size="${fSm}" font-weight="800" fill="#fbbf24">&le;25&deg; ${esc(fmtW(geom.w25Cat))} &middot; A&prime; (${rCrestE}m)</text>` +
        `<text x="${padL}" y="${H - 5}" font-family="ui-monospace, Menlo, monospace" font-size="${fSm}" font-weight="700" fill="currentColor">-${halfM}m</text>` +
        `<text x="${xOf(0).toFixed(1)}" y="${H - 5}" text-anchor="middle" font-family="ui-monospace, Menlo, monospace" font-size="${fSm}" font-weight="800" fill="currentColor">Floor ${geom.saddleElevM.toFixed(0)}m</text>` +
        `<text x="${padL + plotW}" y="${H - 5}" text-anchor="end" font-family="ui-monospace, Menlo, monospace" font-size="${fSm}" font-weight="700" fill="currentColor">+${halfM}m</text>` +
      `</svg>`
    );
  }

  // ==================== 3. CACHED 88x88 SMOOTH BARE-EARTH LIDAR 3D BLOCK MESH ====================
  function getPassMesh(prof) {
    const geom = computePassRouteGeometry(prof);
    if (!geom) return null;
    if (_meshCache.has(geom.key)) return _meshCache.get(geom.key);

    const N = 84; // 85 x 85 vertices (~26m smooth sculpted micro-facets, <3.8ms Painter's draw!)
    const spanM = 2200.0;
    const halfM = spanM * 0.5;
    const cellM = spanM / N;
    const gw = N + 1;
    const elev = new Float32Array(gw * gw);
    const slope = new Float32Array(gw * gw);
    const normX = new Float32Array(gw * gw);
    const normY = new Float32Array(gw * gw);
    let minE = Infinity, maxE = -Infinity;

    for (let j = 0; j < gw; j++) {
      const ly = -halfM + j * cellM; // South -> North
      for (let i = 0; i < gw; i++) {
        const lx = -halfM + i * cellM; // West -> East
        const ts = samp(geom.sx + lx, geom.sy + ly);
        const e = Number(ts.elevM || geom.saddleElevM);
        if (e < minE) minE = e;
        if (e > maxE) maxE = e;
        elev[j * gw + i] = e;
        slope[j * gw + i] = Number(ts.slopeDeg || 0);
      }
    }

    // Central-difference smooth vertex gradients so 3D ridges look like silky sculpted relief (zero stair-stepping!)
    for (let j = 0; j < gw; j++) {
      const j0 = Math.max(0, j - 1), j1 = Math.min(N, j + 1);
      const dyM = Math.max(cellM, (j1 - j0) * cellM);
      for (let i = 0; i < gw; i++) {
        const i0 = Math.max(0, i - 1), i1 = Math.min(N, i + 1);
        const dxM = Math.max(cellM, (i1 - i0) * cellM);
        const idx = j * gw + i;
        normX[idx] = (elev[j * gw + i1] - elev[j * gw + i0]) / dxM;
        normY[idx] = (elev[j1 * gw + i] - elev[j0 * gw + i]) / dyM;
      }
    }

    const mesh = { geom, N, gw, spanM, halfM, cellM, elev, slope, normX, normY, minE, maxE };
    _meshCache.set(geom.key, mesh);
    return mesh;
  }

  // ==================== 4. 2D ROUTE-ANNOTATED BARE-EARTH LIDAR CUTOUT RENDERER ====================
  function draw2dPassRouteCutout(canvas, mesh, showCrags) {
    const geom = mesh.geom;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const cssW = canvas.clientWidth || 340;
    const cssH = canvas.clientHeight || 176;
    const W = Math.max(200, Math.round(cssW * dpr));
    const H = Math.max(120, Math.round(cssH * dpr));
    if (canvas.width !== W || canvas.height !== H) {
      canvas.width = W; canvas.height = H;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const spanX = 2400.0;
    const spanY = spanX * (H / W);
    const x0 = geom.sx - spanX * 0.5, y1 = geom.sy + spanY * 0.5;
    const stepPx = 2;
    const gw = Math.ceil(W / stepPx) + 1;
    const gh = Math.ceil(H / stepPx) + 1;
    const elG = new Float32Array(gw * gh);
    const slG = new Float32Array(gw * gh);
    for (let gy = 0; gy < gh; gy++) {
      const wy = y1 - ((gy * stepPx) / H) * spanY;
      for (let gx = 0; gx < gw; gx++) {
        const wx = x0 + ((gx * stepPx) / W) * spanX;
        const ts = samp(wx, wy);
        elG[gy * gw + gx] = Number(ts.elevM || geom.saddleElevM);
        slG[gy * gw + gx] = Number(ts.slopeDeg || 0);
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
        const z = elG[idx];
        const dzdx = (elG[idx + 1] - z) / Math.max(1, cellM);
        const dzdy = (z - elG[idx + gw]) / Math.max(1, cellM);
        const slpDeg = slG[idx];
        const nx = -dzdx * 1.5, ny = -dzdy * 1.5, nz = 1.0;
        const nLen = Math.hypot(nx, ny, nz);
        const shade = Math.max(0.20, Math.min(1.0, (nx * lx + ny * ly + nz * lz) / nLen));

        const b10 = Math.floor(z / 10), b10R = Math.floor(elG[idx + 1] / 10), b10D = Math.floor(elG[idx + gw] / 10);
        const b50 = Math.floor(z / 50), b50R = Math.floor(elG[idx + 1] / 50), b50D = Math.floor(elG[idx + gw] / 50);
        const is50 = (b50 !== b50R || b50 !== b50D);
        const is10 = !is50 && (b10 !== b10R || b10 !== b10D);

        let r = 228 * (0.58 + 0.46 * shade);
        let g = 214 * (0.57 + 0.46 * shade);
        let b = 188 * (0.55 + 0.47 * shade);

        if (showCrags) {
          if (slpDeg > 26) { r = r * 0.62 + 185 * 0.38; g = g * 0.62 + 52 * 0.38; b = b * 0.62 + 48 * 0.38; }
          else if (slpDeg > 18) { r = r * 0.58 + 22 * 0.42; g = g * 0.58 + 163 * 0.42; b = b * 0.58 + 74 * 0.42; }
        } else {
          if (slpDeg > 25) { r = r * 0.78 + 185 * 0.22; g = g * 0.78 + 68 * 0.22; b = b * 0.78 + 56 * 0.22; }
          else if (slpDeg > 18) { r = r * 0.84 + 217 * 0.16; g = g * 0.84 + 145 * 0.16; b = b * 0.84 + 38 * 0.16; }
        }
        if (is50) { r *= 0.54; g *= 0.48; b *= 0.40; }
        else if (is10) { r *= 0.80; g *= 0.76; b *= 0.70; }

        const o = (py * W + px) * 4;
        data[o] = Math.max(0, Math.min(255, r));
        data[o + 1] = Math.max(0, Math.min(255, g));
        data[o + 2] = Math.max(0, Math.min(255, b));
        data[o + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);

    const toPx = (wx, wy) => [((wx - x0) / spanX) * W, ((y1 - wy) / spanY) * H];
    const sts = geom.stations;

    // 1. Shaded <=18 deg corridor envelope + dashed walls
    ctx.save();
    ctx.beginPath();
    for (let i = 0; i < sts.length; i++) {
      const s = sts[i];
      const p = toPx(s.x - s.rx * s.w18L, s.y - s.ry * s.w18L);
      if (i === 0) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]);
    }
    for (let i = sts.length - 1; i >= 0; i--) {
      const s = sts[i];
      const p = toPx(s.x + s.rx * s.w18R, s.y + s.ry * s.w18R);
      ctx.lineTo(p[0], p[1]);
    }
    ctx.closePath();
    ctx.fillStyle = "rgba(245, 158, 11, 0.23)";
    ctx.fill();
    ctx.setLineDash([5 * dpr, 3.5 * dpr]);
    ctx.strokeStyle = "rgba(180, 83, 9, 0.85)";
    ctx.lineWidth = 1.6 * dpr;
    ctx.stroke();
    ctx.setLineDash([]);

    // 2. Perpendicular A -- A' Transect across exact +/-xsecHalfM
    const dAL = Math.min(spanX * 0.44, geom.xsecHalfM);
    const aL = toPx(geom.sx - geom.perpX * dAL, geom.sy - geom.perpY * dAL);
    const aR = toPx(geom.sx + geom.perpX * dAL, geom.sy + geom.perpY * dAL);
    ctx.beginPath();
    ctx.moveTo(aL[0], aL[1]);
    ctx.lineTo(aR[0], aR[1]);
    ctx.setLineDash([4 * dpr, 3 * dpr]);
    ctx.strokeStyle = "#0284c7";
    ctx.lineWidth = 2.1 * dpr;
    ctx.stroke();
    ctx.setLineDash([]);

    // 3. Bold Cased Pass Route + Directional Chevrons
    const rPts = sts.map((s) => toPx(s.x, s.y));
    ctx.beginPath();
    for (let i = 0; i < rPts.length; i++) {
      if (i === 0) ctx.moveTo(rPts[i][0], rPts[i][1]); else ctx.lineTo(rPts[i][0], rPts[i][1]);
    }
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    ctx.strokeStyle = "#0f172a"; ctx.lineWidth = 5.0 * dpr; ctx.stroke();
    ctx.strokeStyle = "#ea580c"; ctx.lineWidth = 2.7 * dpr; ctx.stroke();

    const stepI = Math.max(5, Math.round(rPts.length / 6));
    for (let i = stepI; i < rPts.length - 3; i += stepI) {
      const dx = rPts[i + 1][0] - rPts[i - 1][0], dy = rPts[i + 1][1] - rPts[i - 1][1];
      if (Math.hypot(dx, dy) < 5 * dpr) continue;
      ctx.save();
      ctx.translate(rPts[i][0], rPts[i][1]);
      ctx.rotate(Math.atan2(dy, dx));
      ctx.beginPath();
      ctx.moveTo(5.2 * dpr, 0);
      ctx.lineTo(-4.0 * dpr, -3.8 * dpr);
      ctx.lineTo(-1.8 * dpr, 0);
      ctx.lineTo(-4.0 * dpr, 3.8 * dpr);
      ctx.closePath();
      ctx.fillStyle = "#fde047";
      ctx.strokeStyle = "#0f172a";
      ctx.lineWidth = 1.3 * dpr;
      ctx.stroke();
      ctx.fill();
      ctx.restore();
    }

    // Center Saddle Diamond + A / A' Pills + INGRESS / DEBOUCH Pills
    const [mcx, mcy] = toPx(geom.sx, geom.sy);
    const rD = 6 * dpr;
    ctx.fillStyle = "#f59e0b"; ctx.strokeStyle = "#0f172a"; ctx.lineWidth = 1.8 * dpr;
    ctx.beginPath();
    ctx.moveTo(mcx, mcy - rD); ctx.lineTo(mcx + rD, mcy); ctx.lineTo(mcx, mcy + rD); ctx.lineTo(mcx - rD, mcy);
    ctx.closePath(); ctx.fill(); ctx.stroke();

    const drawMiniTag = (pxT, pyT, txt, bg) => {
      const cxT = Math.max(30 * dpr, Math.min(W - 30 * dpr, pxT));
      const cyT = Math.max(12 * dpr, Math.min(H - 28 * dpr, pyT));
      ctx.font = `800 ${Math.round(9.5 * dpr)}px ui-monospace, Menlo, monospace`;
      const tw = ctx.measureText(txt).width + 9 * dpr;
      const th = 14 * dpr;
      ctx.fillStyle = bg;
      ctx.fillRect(cxT - tw * 0.5, cyT - th * 0.5, tw, th);
      ctx.strokeStyle = "rgba(255,255,255,0.75)";
      ctx.lineWidth = 1 * dpr;
      ctx.strokeRect(cxT - tw * 0.5, cyT - th * 0.5, tw, th);
      ctx.fillStyle = "#ffffff";
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(txt, cxT, cyT + 0.5 * dpr);
    };
    drawMiniTag(aL[0], aL[1], `A ${Math.round(geom.leftCrest.elevM)}m`, "rgba(3, 105, 161, 0.92)");
    drawMiniTag(aR[0], aR[1], `A' ${Math.round(geom.rightCrest.elevM)}m`, "rgba(3, 105, 161, 0.92)");
    drawMiniTag(rPts[4][0], rPts[4][1], "INGRESS", "rgba(15, 23, 42, 0.90)");
    drawMiniTag(rPts[rPts.length - 5][0], rPts[rPts.length - 5][1], "DEBOUCH", "rgba(154, 52, 18, 0.92)");

    // Scale Bar + N↑ Badge
    const barPx = (500.0 / spanX) * W;
    ctx.fillStyle = "rgba(15, 23, 42, 0.88)";
    ctx.fillRect(8 * dpr, H - 23 * dpr, barPx + 52 * dpr, 17 * dpr);
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(13 * dpr, H - 15 * dpr, barPx, 2.5 * dpr);
    ctx.font = `800 ${Math.round(10 * dpr)}px ui-monospace, Menlo, monospace`;
    ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";
    ctx.fillText("500 m", 17 * dpr + barPx, H - 11 * dpr);

    drawMiniTag(W - 24 * dpr, 14 * dpr, "N \u2191", "rgba(15, 23, 42, 0.88)");
    ctx.restore();
  }

  // ==================== 5. EDUARD IMHOF 3D ISOMETRIC CUTAWAY SAND-TABLE RENDERER ====================
  function draw3dIsometricSandTable(canvas, mesh, camState) {
    const geom = mesh.geom;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const cssW = canvas.clientWidth || 340;
    const cssH = canvas.clientHeight || 176;
    const W = Math.max(200, Math.round(cssW * dpr));
    const H = Math.max(120, Math.round(cssH * dpr));
    if (canvas.width !== W || canvas.height !== H) {
      canvas.width = W; canvas.height = H;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    // Warm smoked-titanium studio backdrop gradient
    const bgGrad = ctx.createLinearGradient(0, 0, 0, H);
    bgGrad.addColorStop(0, "#26221d");
    bgGrad.addColorStop(1, "#171411");
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, W, H);

    const yaw = camState.yawRad;
    const pitch = Math.max(0.34, Math.min(1.30, camState.pitchRad));
    const exag = camState.exag || 1.85;
    const showCrags = Boolean(camState.showCrags);

    const cosY = Math.cos(yaw), sinY = Math.sin(yaw);
    const sinP = Math.sin(pitch), cosP = Math.cos(pitch);

    const reliefSpan = Math.max(65.0, mesh.maxE - mesh.minE);
    const baseSlabE = mesh.minE - Math.max(28.0, reliefSpan * 0.24);
    const midE = (mesh.minE + mesh.maxE) * 0.5;

    const N = mesh.N, gw = mesh.gw, halfM = mesh.halfM, cellM = mesh.cellM;
    const elev = mesh.elev, slope = mesh.slope, normX = mesh.normX, normY = mesh.normY;

    // Tightly auto-fit the 3D block's exact projected 8-corner envelope to 92% of W and 86% of H (zero dead margins!)
    let uMin = Infinity, uMax = -Infinity, vMin = Infinity, vMax = -Infinity;
    const cornersZ = [baseSlabE, mesh.maxE + 18.0];
    const cornersXY = [[-halfM, -halfM], [halfM, -halfM], [-halfM, halfM], [halfM, halfM]];
    for (let c = 0; c < 4; c++) {
      const lx = cornersXY[c][0], ly = cornersXY[c][1];
      const rx = lx * cosY - ly * sinY;
      const depth = lx * sinY + ly * cosY;
      if (rx < uMin) uMin = rx;
      if (rx > uMax) uMax = rx;
      for (let kz = 0; kz < 2; kz++) {
        const vUnit = -depth * sinP - (cornersZ[kz] - midE) * exag * cosP;
        if (vUnit < vMin) vMin = vUnit;
        if (vUnit > vMax) vMax = vUnit;
      }
    }
    const padTop = 20 * dpr, padBot = 10 * dpr, padSide = 12 * dpr;
    const scale = Math.min(
      (W - padSide * 2) / Math.max(200, uMax - uMin),
      (H - padTop - padBot) / Math.max(120, vMax - vMin)
    );
    const cxScr = W * 0.5 - ((uMin + uMax) * 0.5) * scale;
    const cyScr = padTop + ((H - padTop - padBot) * 0.5) - ((vMin + vMax) * 0.5) * scale;

    const proj = (lx, ly, z) => {
      const rx = lx * cosY - ly * sinY;
      const depth = lx * sinY + ly * cosY;
      return [
        cxScr + rx * scale,
        cyScr - depth * sinP * scale - (z - midE) * exag * cosP * scale,
      ];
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

    const iStart = sinY >= 0 ? N - 1 : 0;
    const iEnd = sinY >= 0 ? -1 : N;
    const iStep = sinY >= 0 ? -1 : 1;
    const jStart = cosY >= 0 ? N - 1 : 0;
    const jEnd = cosY >= 0 ? -1 : N;
    const jStep = cosY >= 0 ? -1 : 1;

    const sunX = -0.58, sunY = 0.56, sunZ = 0.59;

    for (let j = jStart; j !== jEnd; j += jStep) {
      for (let i = iStart; i !== iEnd; i += iStep) {
        const i00 = j * gw + i;
        const i10 = i00 + 1;
        const i01 = i00 + gw;
        const i11 = i01 + 1;

        const z00 = elev[i00], z10 = elev[i10], z01 = elev[i01], z11 = elev[i11];
        const gxAvg = (normX[i00] + normX[i10] + normX[i01] + normX[i11]) * 0.25;
        const gyAvg = (normY[i00] + normY[i10] + normY[i01] + normY[i11]) * 0.25;
        const nx = -gxAvg * 1.72, ny = -gyAvg * 1.72, nz = 1.0;
        const nLen = Math.hypot(nx, ny, nz);
        const shade = Math.max(0.22, Math.min(1.0, (nx * sunX + ny * sunY + nz * sunZ) / nLen));

        const slpAvg = (slope[i00] + slope[i10] + slope[i01] + slope[i11]) * 0.25;
        const zLo = Math.min(z00, z10, z01, z11), zHi = Math.max(z00, z10, z01, z11);
        const is50 = Math.floor(zLo / 50) !== Math.floor(zHi / 50);
        const is10 = !is50 && (Math.floor(zLo / 10) !== Math.floor(zHi / 10));

        let r = 228 * (0.50 + 0.52 * shade);
        let g = 212 * (0.49 + 0.52 * shade);
        let b = 184 * (0.47 + 0.53 * shade);

        if (showCrags) {
          if (slpAvg > 26.5) {
            r = r * 0.54 + 214 * 0.46; g = g * 0.54 + 58 * 0.46; b = b * 0.54 + 48 * 0.46;
          } else if (slpAvg > 18.2) {
            r = r * 0.50 + 34 * 0.50; g = g * 0.50 + 197 * 0.50; b = b * 0.50 + 94 * 0.50;
          } else if (slpAvg <= 12.0) {
            r = r * 0.85 + 56 * 0.15; g = g * 0.85 + 189 * 0.15; b = b * 0.85 + 248 * 0.15;
          }
        } else {
          if (slpAvg > 25.0) {
            r = r * 0.74 + 185 * 0.26; g = g * 0.74 + 72 * 0.26; b = b * 0.74 + 56 * 0.26;
          } else if (slpAvg > 18.0) {
            r = r * 0.82 + 212 * 0.18; g = g * 0.82 + 142 * 0.18; b = b * 0.82 + 44 * 0.18;
          }
        }

        if (is50) {
          r *= 0.62; g *= 0.56; b *= 0.48;
        } else if (is10) {
          r *= 0.87; g *= 0.83; b *= 0.77;
        }

        const col = `rgb(${Math.max(0, Math.min(255, r | 0))},${Math.max(0, Math.min(255, g | 0))},${Math.max(0, Math.min(255, b | 0))})`;
        ctx.fillStyle = col;
        ctx.strokeStyle = col;
        ctx.lineWidth = 0.7;
        ctx.beginPath();
        ctx.moveTo(vx[i00], vy[i00]);
        ctx.lineTo(vx[i10], vy[i10]);
        ctx.lineTo(vx[i11], vy[i11]);
        ctx.lineTo(vx[i01], vy[i01]);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
      }
    }

    // 2. Solid Geological Cutaway Bedrock Side-Walls (along the 2 camera-facing edges!)
    const drawCutawaySkirt = (isXFixed, fixedIdx, shadeTone) => {
      ctx.fillStyle = shadeTone;
      ctx.strokeStyle = "rgba(255, 248, 232, 0.22)";
      ctx.lineWidth = 1.0 * dpr;
      ctx.beginPath();
      for (let k = 0; k <= N; k++) {
        const idx = isXFixed ? (k * gw + fixedIdx) : (fixedIdx * gw + k);
        if (k === 0) ctx.moveTo(vx[idx], vy[idx]);
        else ctx.lineTo(vx[idx], vy[idx]);
      }
      for (let k = N; k >= 0; k--) {
        const lx = -halfM + (isXFixed ? fixedIdx : k) * cellM;
        const ly = -halfM + (isXFixed ? k : fixedIdx) * cellM;
        const bp = proj(lx, ly, baseSlabE);
        ctx.lineTo(bp[0], bp[1]);
      }
      ctx.closePath();
      ctx.fill();
      ctx.stroke();

      // Subtle 50m geological elevation strata ticks along the cutaway face
      const eStart = Math.ceil(baseSlabE / 50) * 50;
      ctx.save();
      ctx.setLineDash([3 * dpr, 3 * dpr]);
      ctx.strokeStyle = "rgba(255, 245, 224, 0.16)";
      ctx.lineWidth = 0.9 * dpr;
      for (let ez = eStart; ez < mesh.maxE; ez += 50) {
        ctx.beginPath();
        let started = false;
        for (let k = 0; k <= N; k += 2) {
          const idx = isXFixed ? (k * gw + fixedIdx) : (fixedIdx * gw + k);
          if (elev[idx] >= ez) {
            const lx = -halfM + (isXFixed ? fixedIdx : k) * cellM;
            const ly = -halfM + (isXFixed ? k : fixedIdx) * cellM;
            const sp = proj(lx, ly, ez);
            if (!started) { ctx.moveTo(sp[0], sp[1]); started = true; }
            else ctx.lineTo(sp[0], sp[1]);
          } else {
            started = false;
          }
        }
        ctx.stroke();
      }
      ctx.restore();
    };
    // Front-facing X edge: if sinY >= 0, camera looks toward +X, so lx = -halfM (i=0) is closest!
    drawCutawaySkirt(true, sinY >= 0 ? 0 : N, "#332c24");
    // Front-facing Y edge: if cosY >= 0, camera looks toward +Y, so ly = -halfM (j=0) is closest!
    drawCutawaySkirt(false, cosY >= 0 ? 0 : N, "#26211b");

    // 3. Draped 3D <=18 deg Mobility Corridor Carpet + Pass Route Ribbon + Directional Chevrons
    const clipSts = geom.stations.filter(
      (s) => Math.abs(s.x - geom.sx) <= halfM * 1.03 && Math.abs(s.y - geom.sy) <= halfM * 1.03
    );
    if (clipSts.length >= 3) {
      ctx.save();
      ctx.beginPath();
      for (let i = 0; i < clipSts.length; i++) {
        const s = clipSts[i];
        const wx = s.x - s.rx * Math.min(s.w18L, 260), wy = s.y - s.ry * Math.min(s.w18L, 260);
        const wz = Number(samp(wx, wy).elevM || s.elevM) + 2.5;
        const p = proj(wx - geom.sx, wy - geom.sy, wz);
        if (i === 0) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]);
      }
      for (let i = clipSts.length - 1; i >= 0; i--) {
        const s = clipSts[i];
        const wx = s.x + s.rx * Math.min(s.w18R, 260), wy = s.y + s.ry * Math.min(s.w18R, 260);
        const wz = Number(samp(wx, wy).elevM || s.elevM) + 2.5;
        const p = proj(wx - geom.sx, wy - geom.sy, wz);
        ctx.lineTo(p[0], p[1]);
      }
      ctx.closePath();
      ctx.fillStyle = "rgba(250, 204, 21, 0.24)";
      ctx.fill();
      ctx.setLineDash([4 * dpr, 3 * dpr]);
      ctx.strokeStyle = "rgba(245, 158, 11, 0.85)";
      ctx.lineWidth = 1.4 * dpr;
      ctx.stroke();
      ctx.setLineDash([]);

      // Draped 3D A -- A' Saddle Slice Line right over both flanking ridges!
      ctx.beginPath();
      let firstXsec = true;
      for (let i = 0; i < geom.xsecSamples.length; i += 2) {
        const xs = geom.xsecSamples[i];
        if (Math.abs(xs.wx - geom.sx) > halfM || Math.abs(xs.wy - geom.sy) > halfM) continue;
        const p = proj(xs.wx - geom.sx, xs.wy - geom.sy, xs.elevM + 3.0);
        if (firstXsec) { ctx.moveTo(p[0], p[1]); firstXsec = false; } else ctx.lineTo(p[0], p[1]);
      }
      ctx.setLineDash([4 * dpr, 3 * dpr]);
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 2.0 * dpr;
      ctx.stroke();
      ctx.setLineDash([]);

      // Draped 3D Route Centerline + Flow Chevrons
      const r3d = clipSts.map((s) => proj(s.x - geom.sx, s.y - geom.sy, s.elevM + 3.5));
      ctx.beginPath();
      for (let i = 0; i < r3d.length; i++) {
        if (i === 0) ctx.moveTo(r3d[i][0], r3d[i][1]); else ctx.lineTo(r3d[i][0], r3d[i][1]);
      }
      ctx.lineCap = "round"; ctx.lineJoin = "round";
      ctx.strokeStyle = "#0f172a"; ctx.lineWidth = 5.0 * dpr; ctx.stroke();
      ctx.strokeStyle = "#ea580c"; ctx.lineWidth = 2.6 * dpr; ctx.stroke();

      const stepI = Math.max(4, Math.round(r3d.length / 6));
      for (let i = stepI; i < r3d.length - 2; i += stepI) {
        const dx = r3d[i + 1][0] - r3d[i - 1][0], dy = r3d[i + 1][1] - r3d[i - 1][1];
        if (Math.hypot(dx, dy) < 5 * dpr) continue;
        ctx.save();
        ctx.translate(r3d[i][0], r3d[i][1]);
        ctx.rotate(Math.atan2(dy, dx));
        ctx.beginPath();
        ctx.moveTo(5.0 * dpr, 0);
        ctx.lineTo(-4.0 * dpr, -3.6 * dpr);
        ctx.lineTo(-1.8 * dpr, 0);
        ctx.lineTo(-4.0 * dpr, 3.6 * dpr);
        ctx.closePath();
        ctx.fillStyle = "#fde047";
        ctx.strokeStyle = "#0f172a";
        ctx.lineWidth = 1.2 * dpr;
        ctx.stroke(); ctx.fill();
        ctx.restore();
      }
      ctx.restore();

      // 4. Collision-Free 3D Callout Pins (Saddle placed first, then INGRESS, DEBOUCH, A & A' nudged so zero badges ever overlap!)
      const placedPins = [];
      const draw3dPin = (lx, ly, z, txt, bgCol, stemH) => {
        const pGround = proj(lx, ly, z);
        ctx.font = `800 ${Math.round(9.5 * dpr)}px ui-monospace, Menlo, monospace`;
        const tw = ctx.measureText(txt).width + 9 * dpr;
        const th = 14 * dpr;
        const basePx = Math.max(tw * 0.5 + 6 * dpr, Math.min(W - tw * 0.5 - 6 * dpr, pGround[0]));
        const basePy = Math.max(th * 0.5 + 4 * dpr, Math.min(H - th * 0.5 - 4 * dpr, pGround[1] - stemH * dpr));

        const candidates = [
          [0, 0], [0, -17 * dpr], [0, 17 * dpr],
          [-26 * dpr, -12 * dpr], [26 * dpr, -12 * dpr],
          [-34 * dpr, 8 * dpr], [34 * dpr, 8 * dpr],
          [0, -32 * dpr], [-44 * dpr, -20 * dpr], [44 * dpr, -20 * dpr],
        ];
        let px = basePx, py = basePy;
        for (let ci = 0; ci < candidates.length; ci++) {
          const cxT = Math.max(tw * 0.5 + 5 * dpr, Math.min(W - tw * 0.5 - 5 * dpr, basePx + candidates[ci][0]));
          const cyT = Math.max(th * 0.5 + 4 * dpr, Math.min(H - th * 0.5 - 4 * dpr, basePy + candidates[ci][1]));
          const x0 = cxT - tw * 0.5 - 3 * dpr, x1 = cxT + tw * 0.5 + 3 * dpr;
          const y0 = cyT - th * 0.5 - 2 * dpr, y1 = cyT + th * 0.5 + 2 * dpr;
          let hit = false;
          for (let pi = 0; pi < placedPins.length; pi++) {
            const b = placedPins[pi];
            if (!(x1 <= b[0] || x0 >= b[2] || y1 <= b[1] || y0 >= b[3])) { hit = true; break; }
          }
          if (!hit) { px = cxT; py = cyT; break; }
        }
        placedPins.push([px - tw * 0.5, py - th * 0.5, px + tw * 0.5, py + th * 0.5]);

        ctx.save();
        ctx.strokeStyle = "rgba(255,255,255,0.78)";
        ctx.lineWidth = 1.15 * dpr;
        ctx.beginPath();
        ctx.moveTo(pGround[0], pGround[1]);
        ctx.lineTo(px, py);
        ctx.stroke();

        ctx.font = `800 ${Math.round(9.5 * dpr)}px ui-monospace, Menlo, monospace`;
        ctx.fillStyle = bgCol;
        ctx.fillRect(px - tw * 0.5, py - th * 0.5, tw, th);
        ctx.strokeStyle = "rgba(255,255,255,0.85)";
        ctx.lineWidth = 1.0 * dpr;
        ctx.strokeRect(px - tw * 0.5, py - th * 0.5, tw, th);
        ctx.fillStyle = "#ffffff";
        ctx.textAlign = "center"; ctx.textBaseline = "middle";
        ctx.fillText(txt, px, py + 0.5 * dpr);
        ctx.restore();
      };

      const sIn = clipSts[1], sOut = clipSts[clipSts.length - 2];
      const dLC = Math.min(halfM * 0.88, Math.max(geom.leftCrest.distM, geom.xsecHalfM * 0.65));
      const dRC = Math.min(halfM * 0.88, Math.max(geom.rightCrest.distM, geom.xsecHalfM * 0.65));
      draw3dPin(0, 0, geom.saddleElevM, `${Math.round(geom.saddleElevM)}m Saddle`, "rgba(180, 83, 9, 0.96)", 20);
      draw3dPin(sIn.x - geom.sx, sIn.y - geom.sy, sIn.elevM, "INGRESS", "rgba(15, 23, 42, 0.92)", 14);
      draw3dPin(sOut.x - geom.sx, sOut.y - geom.sy, sOut.elevM, "DEBOUCH", "rgba(154, 52, 18, 0.94)", 14);
      draw3dPin(-geom.perpX * dLC, -geom.perpY * dLC, geom.leftCrest.elevM, `A ${Math.round(geom.leftCrest.elevM)}m`, "rgba(3, 105, 161, 0.92)", 15);
      draw3dPin(geom.perpX * dRC, geom.perpY * dRC, geom.rightCrest.elevM, `A' ${Math.round(geom.rightCrest.elevM)}m`, "rgba(3, 105, 161, 0.92)", 15);
    }

    // 5. Rotating 3D North Compass Rose in Top-Right Corner
    const cX = W - 24 * dpr, cY = 22 * dpr, cR = 12 * dpr;
    // Project unit North vector (lx=0, ly=1): rx = -sinY, depth = cosY
    const nDx = -sinY * cR;
    const nDy = -cosY * Math.max(0.45, sinP) * cR;
    ctx.save();
    ctx.fillStyle = "rgba(15, 23, 42, 0.82)";
    ctx.strokeStyle = "rgba(255, 255, 255, 0.35)";
    ctx.lineWidth = 1 * dpr;
    ctx.beginPath(); ctx.arc(cX, cY, cR + 4 * dpr, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.strokeStyle = "#ef4444";
    ctx.lineWidth = 2.0 * dpr;
    ctx.beginPath(); ctx.moveTo(cX, cY); ctx.lineTo(cX + nDx, cY + nDy); ctx.stroke();
    ctx.font = `800 ${Math.round(9 * dpr)}px ui-monospace, Menlo, monospace`;
    ctx.fillStyle = "#ffffff";
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText("N", cX + nDx * 1.15, cY + nDy * 1.15);
    ctx.restore();
  }

  // ==================== 6. MOUNTABLE INTERACTIVE 3D/2D PASS PREVIEW CARD ====================
  function mountInteractivePass3dCard(containerEl, prof, opts) {
    ensureCss();
    if (!containerEl || !prof) return null;
    const mesh = getPassMesh(prof);
    if (!mesh) return null;
    const geom = mesh.geom;
    const isStudyLg = Boolean(opts && opts.large);

    // Default 3D Iso angle: oriented generally North-up (az + 180 - 36 deg) so INGRESS (North) is at back-top & DEBOUCH flows forward-down matching the 2D map!
    const isoYaw = wrapAngleRad(geom.azRad + Math.PI - (36.0 * Math.PI) / 180.0);
    const viewState = {
      mode: "iso", // iso | approach | overwatch | map2d
      yawRad: isoYaw,
      pitchRad: (36.0 * Math.PI) / 180.0,
      exag: 1.85,
      showCrags: false,
    };

    const card = document.createElement("div");
    card.className = "p3d-card" + (isStudyLg ? " study-lg" : "");
    card.innerHTML = `
      <div class="p3d-bar">
        <div class="p3d-pills">
          <button type="button" class="p3d-pill active" data-p3d-mode="iso">3D Iso</button>
          <button type="button" class="p3d-pill" data-p3d-mode="approach">Approach</button>
          <button type="button" class="p3d-pill" data-p3d-mode="overwatch">Overwatch</button>
          <button type="button" class="p3d-pill" data-p3d-mode="map2d">2D Route</button>
        </div>
        <button type="button" class="p3d-pill" data-p3d-crags="1" title="Highlight >18° 81st MBCT ISV / Javelin Crag Shoulders">Crags</button>
      </div>
      <div class="p3d-canvas-wrap">
        <canvas class="p3d-canvas"></canvas>
      </div>
      <div class="p3d-hint">
        <span class="p3d-drag-tip">Drag 3D block to orbit 360&deg; &middot; ${esc(geom.routeSource)}</span>
        <span><i class="p3d-legend-dot" style="background:#ea580c;"></i>Route <i class="p3d-legend-dot" style="background:#f59e0b;margin-left:4px;"></i>&le;18&deg; Whl <i class="p3d-legend-dot" style="background:#38bdf8;margin-left:4px;"></i>A&ndash;A&prime;</span>
      </div>
    `;
    containerEl.innerHTML = "";
    containerEl.appendChild(card);

    const canvas = card.querySelector(".p3d-canvas");
    const wrap = card.querySelector(".p3d-canvas-wrap");
    const tipEl = card.querySelector(".p3d-drag-tip");

    let rafPending = false;
    const drawNow = () => {
      rafPending = false;
      if (viewState.mode === "map2d") {
        draw2dPassRouteCutout(canvas, mesh, viewState.showCrags);
      } else {
        draw3dIsometricSandTable(canvas, mesh, viewState);
      }
    };
    const scheduleDraw = () => {
      if (!rafPending) {
        rafPending = true;
        requestAnimationFrame(drawNow);
      }
    };

    const syncButtons = () => {
      card.querySelectorAll("[data-p3d-mode]").forEach((b) => {
        b.classList.toggle("active", b.getAttribute("data-p3d-mode") === viewState.mode);
      });
      const cb = card.querySelector("[data-p3d-crags]");
      if (cb) cb.classList.toggle("crag-on", viewState.showCrags);
      if (tipEl) {
        tipEl.textContent = viewState.mode === "map2d"
          ? `2.4 km Bare-Earth LiDAR Cutout · ${geom.routeSource}`
          : `Drag 3D block to orbit 360° · ${geom.routeSource}`;
      }
    };

    card.querySelectorAll("[data-p3d-mode]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const m = btn.getAttribute("data-p3d-mode");
        viewState.mode = m;
        if (m === "iso") {
          viewState.yawRad = isoYaw;
          viewState.pitchRad = (38.0 * Math.PI) / 180.0;
        } else if (m === "approach") {
          viewState.yawRad = geom.azRad;
          viewState.pitchRad = (25.0 * Math.PI) / 180.0;
        } else if (m === "overwatch") {
          viewState.yawRad = geom.azRad + Math.PI;
          viewState.pitchRad = (29.0 * Math.PI) / 180.0;
        }
        syncButtons();
        scheduleDraw();
      });
    });

    const cragBtn = card.querySelector("[data-p3d-crags]");
    if (cragBtn) {
      cragBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        viewState.showCrags = !viewState.showCrags;
        syncButtons();
        scheduleDraw();
      });
    }

    // 1-Finger Touch / Pointer Drag-to-Orbit (stops propagation so bottom sheet never dismisses while orbiting!)
    let dragging = false, lastX = 0, lastY = 0;
    const stopSheetBubble = (ev) => { ev.stopPropagation(); };
    wrap.addEventListener("touchstart", stopSheetBubble, { passive: true });
    wrap.addEventListener("touchmove", stopSheetBubble, { passive: true });

    wrap.addEventListener("pointerdown", (ev) => {
      ev.stopPropagation();
      if (viewState.mode === "map2d") return;
      dragging = true;
      lastX = ev.clientX;
      lastY = ev.clientY;
      try { wrap.setPointerCapture(ev.pointerId); } catch (_) {}
    });
    wrap.addEventListener("pointermove", (ev) => {
      if (!dragging) return;
      ev.stopPropagation();
      const dx = ev.clientX - lastX;
      const dy = ev.clientY - lastY;
      lastX = ev.clientX;
      lastY = ev.clientY;
      viewState.yawRad = wrapAngleRad(viewState.yawRad - dx * 0.013);
      viewState.pitchRad = Math.max(0.34, Math.min(1.30, viewState.pitchRad + dy * 0.009));
      scheduleDraw();
    });
    const endDrag = (ev) => {
      if (!dragging) return;
      ev.stopPropagation();
      dragging = false;
    };
    wrap.addEventListener("pointerup", endDrag);
    wrap.addEventListener("pointercancel", endDrag);

    requestAnimationFrame(drawNow);
    return { drawNow, viewState, geom };
  }

  window.__extPass3d = {
    computePassRouteGeometry,
    drawMapPassCorridor,
    buildTrueLidarPassXsecSvg,
    mountInteractivePass3dCard,
  };
})();
"""
