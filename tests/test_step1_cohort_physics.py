"""Unit tests for Step 1 Silent Cohort, Platoon, Wadi, Dismount, BP/PAA & UAS Physics."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import tempfile
import unittest

from ipb_compiler.layer7_workbench.ext_step1_cohort_physics import get_step1_cohort_physics_js


REPO_DIR = pathlib.Path(__file__).resolve().parents[1]
HTML_PATH = REPO_DIR / "out" / "wargame_reports" / "OPFOR_Northern_Approach_March_Slider.html"


SYNTHETIC_NODE_TEST_JS = r"""
const fs = require("fs");
const vm = require("vm");

const extCode = fs.readFileSync(process.argv[2], "utf8");
const sandbox = {
  console, Math, Number, String, Boolean, Array, Object, Set, Map, WeakMap, RegExp, JSON, Date, Error,
  Float32Array, Float64Array, Int16Array, Uint8Array, Uint16Array,
  performance: { now: () => Number(process.hrtime.bigint()) / 1e6 },
  parseInt, parseFloat, isNaN, isFinite
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
vm.runInNewContext(extCode, sandbox, { filename: "ext_step1_cohort_physics.js" });

if (typeof sandbox.window.__createStep1CohortPhysics !== "function") {
  throw new Error("window.__createStep1CohortPhysics was not defined");
}

function assert(cond, msg) {
  if (!cond) throw new Error("ASSERTION FAILED: " + msg);
}

function checkFiniteVehicle(v, tag) {
  for (const k of ["x", "y", "ux", "uy"]) {
    if (!Number.isFinite(v[k])) throw new Error(`Non-finite ${k} in ${tag}: ${JSON.stringify(v)}`);
  }
  if (v.speedKmh !== undefined && !Number.isFinite(v.speedKmh)) {
    throw new Error(`Non-finite speedKmh in ${tag}: ${v.speedKmh}`);
  }
}

// Build synthetic 120x120 DEM grid (cellM = 20m -> 2400m x 2400m) with:
//   - Incised 2.4m-deep desert wadi channel running N-S around x = 510000 (surfIdx = 3 & concavity > 1.2m)
//   - Paved MSR strip along y = 3902200 (surfIdx = 6)
//   - Ridge crest at x = 510600 (+45m high) for BP military-crest & berm micro-IV testing
//   - Steep box-canyon wall (+65m rise in 45m) vs gentle bowl for PAA crest-clearance testing
//   - Tall 900m mountain obstacle at x = 511200 for UHF GCS-to-Orlan LOS horizon testing
const nx = 120, ny = 120, cellM = 20.0;
const xmin = 509600.0, ymin = 3900000.0;
const xmax = xmin + (nx - 1) * cellM;
const ymax = ymin + (ny - 1) * cellM;
const elev = new Float32Array(nx * ny);
const surf = new Uint8Array(nx * ny);
const slope = new Uint8Array(nx * ny);

for (let iy = 0; iy < ny; iy++) {
  const wy = ymax - iy * cellM;
  for (let ix = 0; ix < nx; ix++) {
    const wx = xmin + ix * cellM;
    const idx = iy * nx + ix;
    let z = 750.0;
    let sClass = 1; // Desert Pavement

    // Incised wadi channel at x = 510000 (+/- 22m)
    const dWadi = Math.abs(wx - 510000.0);
    if (dWadi < 24.0) {
      z -= 2.6 * Math.cos((dWadi / 24.0) * (Math.PI * 0.5));
      if (dWadi <= 16.0) sClass = 3;
    }

    // Military ridge running N-S with topological peak at x = 510645 (height 790m), sloping down West toward x = 510400
    const dRidge = wx - 510645.0;
    if (Math.abs(dRidge) < 260.0) {
      z += 40.0 * Math.exp(-(dRidge * dRidge) / (2.0 * 95.0 * 95.0));
    }

    // Steep cliff wall east of x = 511500, y in [3900400, 3900900]
    if (wy >= 3900400 && wy <= 3900900 && wx >= 511530 && wx <= 511700) {
      z += 75.0 * Math.min(1.0, (wx - 511530.0) / 35.0);
    }

    // Paved MSR strip along y = 3902200
    if (Math.abs(wy - 3902200.0) <= 15.0) {
      sClass = 6;
      z = 750.0;
    }

    elev[idx] = z;
    surf[idx] = sClass;
    slope[idx] = 4;
  }
}

const state = {
  originMode: "SCENARIO_OPORD",
  ecoa: "ECOA1",
  spacingMode: "standard",
  btgVariant: "MECH_APC_21"
};

const SCENARIOS = {
  OPORD_ECOA1: {
    defense_graphics: { posture: "AREA", obstacles: [] },
    c2_sensor_network: {
      nodes: [
        { id: "ORLAN_GCS_LEER3", category: "GCS_EW", short: "Orlan GCS", xy: [509800.0, 3901000.0] }
      ]
    }
  },
  OPORD_ECOA1_INT: {
    defense_graphics: {
      posture: "INTEGRATED_ATK",
      obstacles: [
        {
          id: "OBS_BREACH_1",
          kind: "BREACH_LANE",
          label: "BREACH-1 · UR-77 / IMR-3M",
          pts_xy: [[510300.0, 3901600.0], [510300.0, 3900800.0]]
        }
      ]
    },
    c2_sensor_network: {
      nodes: [
        { id: "ORLAN_GCS_LEER3", category: "GCS_EW", short: "Orlan GCS", xy: [509800.0, 3901000.0] }
      ]
    }
  },
  OPORD_ECOA1_MOB: {
    defense_graphics: { posture: "MOBILE", obstacles: [] },
    c2_sensor_network: {
      nodes: [
        { id: "ORLAN_GCS_LEER3", category: "GCS_EW", short: "Orlan GCS", xy: [509800.0, 3901000.0] }
      ]
    }
  }
};

const INTEL = {
  uas_orbits: [
    {
      id: "RED_ORLAN10_CENTRAL",
      faction: "RED",
      platform: "Orlan-10",
      center_xy: [510900.0, 3901200.0],
      rx_m: 600.0,
      ry_m: 350.0,
      rot_deg: -12.0,
      period_min: 18.0,
      phase_offset: 0.0
    },
    {
      id: "RED_LEER3_EW",
      faction: "RED",
      platform: "Orlan-10 (Leer-3 EW)",
      center_xy: [510500.0, 3901100.0],
      rx_m: 650.0,
      ry_m: 400.0,
      rot_deg: -20.0,
      period_min: 16.0,
      phase_offset: 0.4
    }
  ]
};

const ctx = {
  DATA: { scenarios: SCENARIOS },
  TERRAIN: {},
  INTEL,
  TG: { nx, ny, cellM, xmin, ymin, xmax, ymax, elev, surf, slope },
  UNITS: [],
  UNIT_BY_ID: {},
  AXES: {},
  GATES: [],
  SCENARIOS,
  RED_PAAS: [],
  RED_ENAIS: [],
  FSPEC: {},
  REA_SPEC: {},
  SANDBOX_PHYS: {},
  VEH_SPECS: {},
  MIN_T: -120,
  MAX_T: 480,
  XMIN: xmin, XMAX: xmax, YMIN: ymin, YMAX: ymax,
  state,
  cam: { zoom: 4.0 }
};

const api = sandbox.window.__createStep1CohortPhysics(ctx);

// ---- TEST 1: #001 Car-Following Convoy Accordion (IDM) — Pure Longitudinal Speed Throttle (0m Backward Target Slam!) + Settled BP Immutability ----
{
  const settledPose = {
    _unitId: "S04", idx: 9, pltIdx: 2,
    x: 510600.1234, y: 3901111.5678, ux: -1.0, uy: 0.0,
    speedKmh: 0.0, isNarrow: true, inBp: true, uBp: 0.998
  };
  const settled97 = {
    _unitId: "S04", idx: 8, pltIdx: 2,
    x: 510610.5000, y: 3901125.2500, ux: -1.0, uy: 0.0,
    speedKmh: 2.0, isNarrow: true, inBp: true, uBp: 0.970
  };
  const convoy = [
    { _unitId: "S01", idx: 0, pltIdx: 0, x: 510200.0, y: 3901500.0, ux: 1.0, uy: 0.0, speedKmh: 14.0, isNarrow: true, uBp: 0.0 },
    { _unitId: "S01", idx: 1, pltIdx: 0, x: 510188.0, y: 3901500.0, ux: 1.0, uy: 0.0, speedKmh: 36.0, isNarrow: true, uBp: 0.0 },
    { _unitId: "S01", idx: 2, pltIdx: 0, x: 510176.0, y: 3901500.0, ux: 1.0, uy: 0.0, speedKmh: 36.0, isNarrow: true, uBp: 0.0 },
    // Leapfrogged bounding platoon member ahead of idx=0 must NEVER trigger sArr.reverse() or backward target slams!
    { _unitId: "S01", idx: 3, pltIdx: 1, x: 510260.0, y: 3901500.0, ux: 1.0, uy: 0.0, speedKmh: 32.0, isNarrow: true, uBp: 0.0 },
    settled97,
    settledPose
  ];
  const origXY = convoy.map((v) => [v.x, v.y]);
  const audit1 = api.applyPreKinematicsCohortTargets(convoy, 90.0, "OPORD_ECOA1", "MECH_APC_21");
  convoy.forEach((v, i) => checkFiniteVehicle(v, "IDM_" + i));

  // ZERO backward target displacement across all narrow IDM convoy members!
  for (let i = 0; i < 4; i++) {
    const disp = Math.hypot(convoy[i].x - origXY[i][0], convoy[i].y - origXY[i][1]);
    assert(disp === 0.0, `IDM Pass 5 must NEVER displace desired (x,y) targets; veh ${i} shifted by ${disp}m`);
  }
  // Expected headway for 36 km/h (10 m/s) = 18 + 10 * 1.15 = 29.5m; trailing hulls at 12m gap smoothly throttle speed & idmCapKmh
  assert(Math.abs(convoy[1].idmHeadwayM - 29.5) < 0.05, `Expected minHeadwayM=29.5m, got ${convoy[1].idmHeadwayM}`);
  assert(convoy[1].speedKmh < 14.0 && convoy[1].idmCapKmh === convoy[1].speedKmh, "Trailing IDM hull 1 must brake smoothly with idmCapKmh");
  assert(convoy[2].speedKmh < convoy[1].speedKmh, "Accordion braking wave must slow 3rd hull below 2nd hull");
  assert(api.applyVehicleStepSpeedCaps(convoy[1], 10.0) <= convoy[1].idmCapKmh / 3.6 + 1e-6, "applyVehicleStepSpeedCaps must enforce idmCapKmh");
  assert(audit1.idmBrakingCount >= 2, "Expected >=2 IDM braking hulls");

  // Settled BP poses (uBp >= 0.996 and inBp && uBp >= 0.96) must have exact 0.000m shift!
  const shift998 = Math.hypot(settledPose.x - 510600.1234, settledPose.y - 3901111.5678);
  const shift970 = Math.hypot(settled97.x - 510610.5000, settled97.y - 3901125.2500);
  assert(shift998 === 0.0, `Settled uBp>=0.996 shifted by ${shift998}m`);
  assert(shift970 === 0.0, `Settled inBp && uBp>=0.96 shifted by ${shift970}m`);
}

// ---- TEST 2: #002 Platoon-Leader Local-Frame Tethering (16% blend on -46/+/-48m wedge, same vehPhase only, <=0.12 heading blend) ----
{
  // Platoon leader has turned North (0, 1) while wingmen 1 & 2 share BOUNDING phase, and wingman 3 is in OVERWATCH (must NOT tether!)
  const plt = [
    { _unitId: "S05", idx: 0, pltIdx: 0, slot: 0, vehPhase: "BOUNDING", x: 510800.0, y: 3901400.0, ux: 0.0, uy: 1.0, speedKmh: 26.0, isNarrow: false, safeW: 480.0, uBp: 0.1 },
    { _unitId: "S05", idx: 1, pltIdx: 0, slot: 1, vehPhase: "BOUNDING", x: 510740.0, y: 3901400.0, ux: 1.0, uy: 0.0, speedKmh: 26.0, isNarrow: false, safeW: 480.0, uBp: 0.1 },
    { _unitId: "S05", idx: 2, pltIdx: 0, slot: 2, vehPhase: "BOUNDING", x: 510690.0, y: 3901400.0, ux: 1.0, uy: 0.0, speedKmh: 26.0, isNarrow: false, safeW: 480.0, uBp: 0.1 },
    { _unitId: "S05", idx: 3, pltIdx: 0, slot: 3, vehPhase: "OVERWATCH", x: 510640.0, y: 3901400.0, ux: 1.0, uy: 0.0, speedKmh: 26.0, isNarrow: false, safeW: 480.0, uBp: 0.1 }
  ];
  const origY2 = plt[2].y, origX2 = plt[2].x;
  const origX3 = plt[3].x, origY3 = plt[3].y;
  const audit2 = api.applyPreKinematicsCohortTargets(plt, 95.0, "OPORD_ECOA1", "MECH_APC_21");
  plt.forEach((v, i) => checkFiniteVehicle(v, "PLT_" + i));
  assert(audit2.platoonTetheredCount === 2, `Expected only 2 same-phase wingmen tethered, got ${audit2.platoonTetheredCount}`);
  // Leader faces +Y (lux=0, luy=1, lnx=-1, lny=0): slot 2 target is (lead.x + 48, lead.y - 46) => x moves East (+), y moves South (-) by 16%
  assert(plt[2].x > origX2 + 20.0 && plt[2].y < origY2 - 6.5, "Wingman 2 did not wheel gently toward leader local -46/+48 wedge frame");
  // Max 0.12 heading blend from 0 rad toward +pi/2 rad => angle <= 0.12 * pi/2 = 0.1885 rad (no abrupt heading snap!)
  const newPsi2 = Math.atan2(plt[2].uy, plt[2].ux);
  assert(newPsi2 > 0.10 && newPsi2 <= 0.20, `Expected gentle <=0.12 heading blend, got psi=${newPsi2}`);
  // Mismatched OVERWATCH wingman must not be yanked!
  assert(plt[3].x === origX3 && plt[3].y === origY3, "Mismatched vehPhase wingman must NOT be tethered");
}

// ---- TEST 3: #003 Wadi-Ford Bilinear Continuous Slowdown (0.58x inside wash, 0.000m lateral jump across grid edges, MSR immunity) ----
{
  const wadiCrossers = [
    { _unitId: "S06", idx: 0, pltIdx: 0, x: 510000.0, y: 3901340.0, ux: 1.0, uy: 0.0, speedKmh: 22.0, isNarrow: true, uBp: 0.0 },
    // Vehicle on paved MSR (surfIdx === 6 at y = 3902200) crossing x = 510000 must NOT get wadi slowdown
    { _unitId: "S07", idx: 0, pltIdx: 0, x: 510000.0, y: 3902200.0, ux: 1.0, uy: 0.0, speedKmh: 38.0, isNarrow: false, uBp: 0.0 }
  ];
  api.applyPreKinematicsCohortTargets(wadiCrossers, 100.0, "OPORD_ECOA1", "MECH_APC_21");
  assert(wadiCrossers[0].wadiFordFactor === 0.58, `Expected wadiFordFactor=0.58 at wash center, got ${wadiCrossers[0].wadiFordFactor}`);
  assert(wadiCrossers[0].speedKmh >= 8.5 && wadiCrossers[0].speedKmh <= 13.5, `Expected throttled wadi speed ~9-13 km/h, got ${wadiCrossers[0].speedKmh}`);
  // ZERO lateral or longitudinal position jump across wadi cell!
  assert(wadiCrossers[0].x === 510000.0 && wadiCrossers[0].y === 3901340.0, "Wadi ford must apply ZERO lateral (x,y) displacement");
  assert(wadiCrossers[1].wadiFordFactor === undefined, "Paved MSR vehicle must bypass wadiFordFactor");

  // Sweep meter-by-meter across the wadi cell boundary (x = 509960 .. 510040) verifying 0 lateral jumps & C0-smooth factor transitions!
  let prevFactor = 1.0;
  for (let wx = 509960.0; wx <= 510040.0; wx += 2.0) {
    const probe = [{ _unitId: "SWEEP", idx: 0, x: wx, y: 3901340.0, ux: 1.0, uy: 0.0, speedKmh: 24.0, isNarrow: true }];
    api.applyPreKinematicsCohortTargets(probe, 100.0, "OPORD_ECOA1", "MECH_APC_21");
    assert(probe[0].x === wx && probe[0].y === 3901340.0, `Wadi boundary sweep displaced vehicle at x=${wx}`);
    const fHere = probe[0].wadiFordFactor !== undefined ? probe[0].wadiFordFactor : 1.0;
    assert(Math.abs(fHere - prevFactor) <= 0.12, `Discontinuous wadiFordFactor jump ${prevFactor} -> ${fHere} at x=${wx}`);
    prevFactor = fHere;
  }
}

// ---- TEST 4: #005 Berm Jockeying Crawl (0.82 <= uBp < 0.996 -> 5.5 km/h) ----
{
  const bermList = [
    { _unitId: "S08", idx: 0, x: 510500.0, y: 3901100.0, ux: -1.0, uy: 0.0, speedKmh: 16.0, inBp: true, uBp: 0.88 },
    { _unitId: "S08", idx: 1, x: 510510.0, y: 3901120.0, ux: -1.0, uy: 0.0, speedKmh: 0.0, inBp: true, uBp: 0.997 }
  ];
  api.applyPreKinematicsCohortTargets(bermList, 250.0, "OPORD_ECOA1", "MECH_APC_21");
  assert(bermList[0].bermCreepCapKmh === 5.5, "Expected bermCreepCapKmh=5.5 during 0.82 <= uBp < 0.996");
  assert(bermList[0].speedKmh <= 5.5, "Expected berm speed capped at <= 5.5 km/h");
  assert(bermList[1].bermCreepCapKmh === undefined, "Settled uBp >= 0.996 must remain untouched");
}

// ---- TEST 5: #063 UR-77 / IMR-3M Single-Lane <=6.0m Hourglass Breach-Mouth Funnel (wide +-350m swath & uBp=0.88 late wave!) ----
{
  state.ecoa = "ECOA1_INT";
  // Breach mouth is midpoint of [[510300, 3901600], [510300, 3900800]] => (510300, 3901200)
  const bDesc = api.locateActiveBreach("OPORD_ECOA1_INT");
  assert(bDesc && bDesc.x === 510300.0 && bDesc.y === 3901200.0, "locateActiveBreach must expose x,y & bx,by");
  const assaultCo = [
    // Wide 700m company/battalion swath (+360m to -350m along obstacle belt) including uBp=0.87 late-wave 214th/211th hulls!
    { _unitId: "S05", idx: 0, pltIdx: 0, x: 510315.0, y: 3901560.0, settledExactX: 509200.0, settledExactY: 3901500.0, ux: -1.0, uy: 0.0, speedKmh: 28.0, isNarrow: false, inBp: true, uBp: 0.84 },
    { _unitId: "S05", idx: 1, pltIdx: 0, x: 510320.0, y: 3901340.0, settledExactX: 509200.0, settledExactY: 3901300.0, ux: -1.0, uy: 0.0, speedKmh: 28.0, isNarrow: false, inBp: false, uBp: 0.45 },
    { _unitId: "S26", idx: 2, pltIdx: 1, x: 510325.0, y: 3901010.0, settledExactX: 509100.0, settledExactY: 3901100.0, ux: -1.0, uy: 0.0, speedKmh: 28.0, isNarrow: false, inBp: true, uBp: 0.88 },
    { _unitId: "S09", idx: 3, pltIdx: 1, x: 510330.0, y: 3900850.0, settledExactX: 509400.0, settledExactY: 3900900.0, ux: -1.0, uy: 0.0, speedKmh: 28.0, isNarrow: false, inBp: true, uBp: 0.86 },
    // Far vehicle (>380m past breach on West exit) should remain unfunneled / fanned out
    { _unitId: "S05", idx: 4, pltIdx: 2, x: 509800.0, y: 3901420.0, ux: -1.0, uy: 0.0, speedKmh: 28.0, isNarrow: false, uBp: 0.0 },
    // East-side WADI_HIDE reserve whose settledExactX (510600) does NOT cross West of breach (510300) must NOT be sucked into breach!
    { _unitId: "S14", idx: 5, pltIdx: 0, x: 510340.0, y: 3901380.0, settledExactX: 510650.0, settledExactY: 3901380.0, ux: -1.0, uy: 0.0, speedKmh: 12.0, inBp: true, uBp: 0.78 }
  ];

  const auditB = api.applyPreKinematicsCohortTargets(assaultCo, 274.0, "OPORD_ECOA1_INT", "MECH_APC_21");
  assaultCo.slice(0, 4).forEach((v, i) => checkFiniteVehicle(v, "BREACH_" + i));
  const ys = assaultCo.slice(0, 4).map((v) => v.y);
  const lateralSpreadM = Math.max(...ys) - Math.min(...ys);
  assert(auditB.breachActive === true && auditB.breachFunnelCount === 4, `Expected 4 funneled vehicles across 710m swath + uBp=0.88, got ${auditB.breachFunnelCount}`);
  assert(lateralSpreadM <= 6.0, `Expected breach lateral spread <= 6.0m across wide wave, got ${lateralSpreadM}`);
  assert(assaultCo[0].speedKmh <= 14.01 && assaultCo[2].speedKmh <= 14.01, `Expected 14 km/h breach transit cap, got ${assaultCo[0].speedKmh}`);
  assert(assaultCo[0].inBp === false && assaultCo[2].inBp === false, "Active breach transit with uBp < 0.92 must defer Final BP Run-In shortcut");
  assert(Math.abs(assaultCo[4].y - 3901420.0) < 1.0, "Vehicle >380m past breach must stay fanned out");
  assert(Math.abs(assaultCo[5].y - 3901380.0) < 1.0, "East-side non-crossing reserve must not be pulled into breach");
  state.ecoa = "ECOA1";
}

// ---- TEST 6: #004 Dismount Ramp-Drop Halt (25s = 0.42 min) Monotonicity ----
{
  const dismountS = 40.0;
  const spdKmh = 25.92; // 25s => exact 0.180 km halt window
  const sValues = [39.5, 40.0, 40.06, 40.12, 40.17, 40.22, 40.50, 40.85, 41.30];
  let prevFrac = -1.0;
  const states = sValues.map((sh) => {
    const r = api.computeDismountRampProgress(sh, dismountS, spdKmh);
    assert(Number.isFinite(r.squadAdvanceFrac), "Non-finite squadAdvanceFrac");
    assert(r.squadAdvanceFrac >= prevFrac - 1e-9, `Non-monotonic squadAdvanceFrac: ${r.squadAdvanceFrac} < ${prevFrac}`);
    prevFrac = r.squadAdvanceFrac;
    return r;
  });
  // Pre-arrival (39.5): not halted, frac = 0
  assert(states[0].rampHalted === false && states[0].squadAdvanceFrac === 0.0, "Pre-arrival must have frac=0, rampHalted=false");
  // During initial 25s (40.0 .. 40.17 < 40.18): rampHalted=true, squadAdvanceFrac=0
  assert(states[1].rampHalted === true && states[1].squadAdvanceFrac === 0.0, "At t=0s arrival must halt ramp");
  assert(states[3].rampHalted === true && states[3].squadAdvanceFrac === 0.0, "Mid-25s ramp drop must delay squadAdvanceFrac=0");
  assert(states[4].rampHalted === true && states[4].squadAdvanceFrac === 0.0, "At ~23.6s ramp drop must still hold");
  // Post-25s (40.22 .. 41.30): rampHalted=false, smooth 0 -> 1 ramp
  assert(states[5].rampHalted === false && states[5].squadAdvanceFrac > 0.0, "Post-25s squads must begin advancing");
  assert(states[8].squadAdvanceFrac === 1.0, "Full advance must reach 1.0");
}

// ---- TEST 7: #014 Military-Crest Verification + #024 Turret-Down vs Hull-Down + #036 PAA Crest Clearance ----
{
  const occupiedBps = [
    // Forward military crest at x = 510590 looking West (az=270): topological ridge peak (510645) sits 55m behind it -> MASKED!
    { unitId: "S04", cx: 510590.0, cy: 3901200.0, azDeg: 270.0 },
    // Topological summit at x = 510645 looking West (az=270): terrain 45m behind (510690) drops away -> UNMASKED (silhouetted)!
    { unitId: "S05", cx: 510645.0, cy: 3901200.0, azDeg: 270.0 }
  ];
  const paaBoxes = [
    // Open desert bowl firing West (270 deg) -> clears both low-register 2S19 and high-angle 2S12
    { id: "PAA_OPEN", cx: 510200.0, cy: 3900600.0, bearing_deg: 270.0 },
    // Base of steep +75m box-canyon cliff 30m East, firing East (90 deg) -> blocked (>44 deg quadrant!)
    { id: "PAA_CLIFF", cx: 511515.0, cy: 3900650.0, bearing_deg: 90.0 }
  ];
  const bpPaaSummary = api.enrichStep1BpAndPaaPhysics(occupiedBps, paaBoxes);
  assert(occupiedBps[0].step1MicroIv.militaryCrestMasked === true, "Forward military crest BP should be masked by rear ridge");
  assert(occupiedBps[1].step1MicroIv.militaryCrestMasked === false, "Topological ridge-peak BP should fail 45m skyline check");
  for (const bp of occupiedBps) {
    const iv = bp.step1MicroIv;
    assert(Number.isFinite(iv.turretDownLosPct) && Number.isFinite(iv.hullDownLosPct), "Non-finite BP LOS pct");
    assert(iv.hullDownLosPct >= iv.turretDownLosPct, "Hull-down (2.3m) LOS must be >= Turret-down (1.9m) LOS");
  }
  assert(paaBoxes[0].crestClearance.highAngleClear === true, "Open PAA must clear high-angle 44 deg gate");
  assert(paaBoxes[1].crestClearance.highAngleClear === false, "Cliff-blocked PAA must fail highAngleClear <= 44 deg");
  assert(paaBoxes[1].crestClearance.minClearanceQuadDeg > 44.0, "Cliff PAA minClearanceQuadDeg should exceed 44 deg");
  assert(bpPaaSummary.bpCount === 2 && bpPaaSummary.paaCount === 2, "Summary counts mismatch");
}

// ---- TEST 8: #044 Doctrinal UAS Sortie-Rotation (3 steady -> 5 surge, 180m shifts) + #047 UHF Link Horizon ----
{
  const steady0 = api.evaluateUasSortieState(20.0, "OPORD_ECOA1", null);
  const surgePenelope = api.evaluateUasSortieState(65.0, "OPORD_ECOA1", null);
  const steadyMid = api.evaluateUasSortieState(140.0, "OPORD_ECOA1", null);
  const surgeBreach = api.evaluateUasSortieState(250.0, "OPORD_ECOA1_INT", null);
  const surgeMobCatk = api.evaluateUasSortieState(295.0, "OPORD_ECOA1_MOB", null);
  const steadyLate = api.evaluateUasSortieState(380.0, "OPORD_ECOA1", null);

  assert(steady0.allocatedAirframes === 12 && steady0.operationalAirframes === 7, "Expected 12 alloc / 7 op UAS pool");
  assert(steady0.airborneCount === 3 && steady0.orlan10Count === 2 && steady0.leer3Count === 1, "Expected 2 Orlan + 1 Leer steady");
  assert(surgePenelope.airborneCount === 5 && surgePenelope.orlan10Count === 3 && surgePenelope.leer3Count === 2, "Expected 3+2 surge at PL PENELOPE");
  assert(steadyMid.airborneCount === 3, "Expected 3 steady mid-march");
  assert(surgeBreach.airborneCount === 5, "Expected 5 surge during Main Contact / Breach");
  assert(surgeMobCatk.airborneCount === 5, "Expected 5 surge during Mobile Defense CATK");
  assert(steadyLate.airborneCount === 3, "Expected 3 steady post-surge");
  // 180-min shift rotation changes active tail IDs (#01..#07)
  assert(steady0.activeTails[0] !== steadyMid.activeTails[0], "180-min relief shift must rotate airframe tail IDs");
  assert(surgeBreach.airframes.every((a) => /^#0[1-7]$/.test(a.tailId) && typeof a.directUhfLos === "boolean"), "Airframe tail / UHF LOS fields invalid");
  assert(surgeBreach.uhfDirectClearCount === 5, "Unobstructed synthetic valley should give 5/5 direct 8m->1200m UHF LOS");
}

// ---- TEST 9: Custom sampleTerrain Concavity Wadi (#003), 2.1m Berm TD<HD (#024), Dict PAA (#036) & Mountain UHF Block (#047) ----
{
  // Custom terrain: flat 800m desert EXCEPT:
  //   1) Concave wash along y = 1000 (surfIdx = 1, 1.8m incision over 15m -> concavity > 1.2m!)
  //   2) 2.12m tank berm at x = 1975 (25m West of BP at x = 2000) -> blocks 1.9m turret-down onto flat 800m plain, cleared by 2.3m hull-down!
  //   3) +32m moderate canyon ridge 75m West of PAA_MED (lowRegister=false, highAngle=true)
  //   4) +420m sharp mountain wall at x = 5200 right next to GCS at (5000, 5000) blocking direct 8m->1200m UHF LOS to forward drone at (9000, 5000) while overhead relay at (5050, 5000) has clear LOS!
  function customTerrain(x, y) {
    let z = 800.0;
    const dyWash = Math.abs(y - 1000.0);
    if (dyWash < 15.0) {
      z -= 1.85 * (1.0 - dyWash / 15.0);
    }
    if (Math.abs(y - 2000.0) < 200.0 && Math.abs(x - 1975.0) <= 8.0) {
      z = 802.12;
    }
    if (Math.abs(y - 3000.0) < 100.0 && x >= 2910.0 && x <= 2940.0) {
      z = 832.0;
    }
    if (Math.abs(x - 5220.0) <= 45.0 && Math.abs(y - 5000.0) < 2500.0) {
      z = 1260.0;
    }
    return { elevM: z, slopeDeg: 4.0, surfIdx: 1, distMsrM: 900, valid: true };
  }

  const apiCustom = sandbox.window.__createStep1CohortPhysics({
    sampleTerrain: customTerrain,
    INTEL: {
      uas_orbits: [
        { id: "FWD_ORLAN", faction: "RED", platform: "Orlan-10", center_xy: [9000.0, 5000.0], rx_m: 10.0, ry_m: 10.0, period_min: 20.0, phase_offset: 0.0 },
        { id: "OVERHEAD_LEER", faction: "RED", platform: "Leer-3", center_xy: [5020.0, 5000.0], rx_m: 10.0, ry_m: 10.0, period_min: 20.0, phase_offset: 0.0 }
      ]
    },
    SCENARIOS: { OPORD_ECOA1: {} },
    state: { originMode: "SCENARIO_OPORD", ecoa: "ECOA1" }
  });

  // 9a: Concavity-only wadi detection (surfIdx = 1, concavity = 1.85m >= 1.65m -> smooth wWadi=1.0 -> wadiFordFactor=0.58, 0m lateral shift)
  const washVeh = [
    { _unitId: "S10", idx: 0, x: 1500.0, y: 1000.0, ux: 1.0, uy: 0.0, speedKmh: 20.0, isNarrow: true }
  ];
  apiCustom.applyPreKinematicsCohortTargets(washVeh, 50.0, "OPORD_ECOA1", "MECH_APC_21");
  assert(washVeh[0].wadiFordFactor === 0.58, `Concavity >= 1.65m with surfIdx=1 must trigger wadiFordFactor=0.58, got ${washVeh[0].wadiFordFactor}`);
  assert(washVeh[0].x === 1500.0 && washVeh[0].y === 1000.0, "Concavity wadi must apply zero lateral displacement");

  // 9b: 2.12m berm 25m ahead of BP -> Hull-Down (2.3m) strictly exceeds Turret-Down (1.9m) LOS!
  const bermBp = [{ unitId: "S04", cx: 2000.0, cy: 2000.0, azDeg: 270.0 }];
  const paaDict = {
    PAA_MED: { id: "PAA_MED", cx: 3000.0, cy: 3000.0, bearing_deg: 270.0 }
  };
  apiCustom.enrichStep1BpAndPaaPhysics(bermBp, paaDict);
  assert(
    bermBp[0].step1MicroIv.hullDownLosPct > bermBp[0].step1MicroIv.turretDownLosPct + 15.0,
    `Expected Hull-Down (2.3m) >> Turret-Down (1.9m) behind 2.12m berm, got HD=${bermBp[0].step1MicroIv.hullDownLosPct} vs TD=${bermBp[0].step1MicroIv.turretDownLosPct}`
  );
  // 9c: Moderate wadi wall (+32m at 75m -> ~24.2 deg min quad): blocks low-register 2S19, clears high-angle 2S12 (<=44 deg)
  assert(paaDict.PAA_MED.crestClearance.lowRegister2S19Clear === false, "32m ridge at 75m should block 2S19 low-register");
  assert(paaDict.PAA_MED.crestClearance.highAngleClear === true, "32m ridge at 75m should pass high-angle mortar <=44 deg");

  // 9d: Tall peak at x=5220 blocks direct 8m->1200m UHF LOS from GCS (5000,5000) to forward Orlan (9000,5000), bridged by overhead Leer-3 relay!
  const c2Dict = {
    ORLAN_GCS_LEER3: { x: 5000.0, y: 5000.0, status: "DEPLOYED", node: { id: "ORLAN_GCS_LEER3", category: "GCS_EW", short: "Orlan GCS" } }
  };
  const uasBlocked = apiCustom.evaluateUasSortieState(10.0, "OPORD_ECOA1", c2Dict);
  const fwdOrlan = uasBlocked.airframes.find((a) => a.platform === "Orlan-10");
  assert(fwdOrlan.directUhfLos === false, "Mountain ridge should block direct 8m->1200m UHF LOS");
  assert(fwdOrlan.relayLinked === true && fwdOrlan.uhfLinkClear === true, "Overhead Leer-3 relay at 1200m AGL should bridge blocked UHF link");
}

console.log(JSON.stringify({ ok: true, syntheticTestsPassed: 9 }));
"""


LIVE_TERRAIN_BENCHMARK_JS = r"""
const fs = require("fs");
const vm = require("vm");

const dataCode = fs.readFileSync(process.argv[2], "utf8");
const extCode = fs.readFileSync(process.argv[3], "utf8");

const sandbox = {
  console, Math, Number, String, Boolean, Array, Object, Set, Map, WeakMap, RegExp, JSON, Date, Error,
  Float32Array, Float64Array, Int32Array, Uint8Array, Uint8ClampedArray, Uint16Array, Int16Array, ArrayBuffer, DataView,
  atob, btoa, TextDecoder, TextEncoder, parseInt, parseFloat, isNaN, isFinite,
  performance: { now: () => Number(process.hrtime.bigint()) / 1e6 }
};
sandbox.window = sandbox;
sandbox.self = sandbox;
sandbox.globalThis = sandbox;

vm.runInNewContext(dataCode, sandbox, { filename: "live_data.js" });
vm.runInNewContext(extCode, sandbox, { filename: "ext_step1_cohort_physics.js" });

const DATA = sandbox.window.__NORTH_MARCH_DATA__;
const TERRAIN = sandbox.window.__NORTH_MARCH_TERRAIN__;
const INTEL = sandbox.window.__NORTH_MARCH_INTEL__;

function b64ToBytes(b64) {
  const bin = atob(b64);
  const arr = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
  return arr;
}

const raw = TERRAIN.terrain_grid;
const eBytes = b64ToBytes(raw.elev_m_i16_b64);
const sBytes = b64ToBytes(raw.slope_deg_u8_b64);
const cBytes = b64ToBytes(raw.surface_class_u8_b64);
const rawI16 = new Int16Array(eBytes.buffer, eBytes.byteOffset, Math.floor(eBytes.byteLength / 2));
const elevScale = Number(raw.elev_scale || 1.0);
const elevF32 = new Float32Array(rawI16.length);
for (let i = 0; i < rawI16.length; i++) elevF32[i] = rawI16[i] * elevScale;
const b = raw.bounds;
const TG = {
  nx: Number(raw.nx), ny: Number(raw.ny), cellM: Number(raw.cell_m),
  xmin: Number(b[0]), ymin: Number(b[1]), xmax: Number(b[2]), ymax: Number(b[3]),
  elev: elevF32, slope: sBytes, surf: cBytes
};

const state = { originMode: "SCENARIO_OPORD", ecoa: "ECOA1_INT", spacingMode: "standard", btgVariant: "MECH_APC_21" };
const api = sandbox.window.__createStep1CohortPhysics({
  DATA, TERRAIN, INTEL, TG,
  UNITS: DATA.units, AXES: DATA.axes, GATES: DATA.defile_gates,
  SCENARIOS: DATA.scenarios, RED_PAAS: DATA.red_paas, RED_ENAIS: DATA.red_enemy_nais,
  MIN_T: -120, MAX_T: 480,
  XMIN: TG.xmin, XMAX: TG.xmax, YMIN: TG.ymin, YMAX: TG.ymax,
  state, cam: { zoom: 3.5 }
});

// Construct realistic 463-vehicle active cohort snapshot + settled H+8:00 snapshot from real OPORD_ECOA1_INT & OPORD_ECOA1 tracks
const tracksInt = DATA.scenarios.OPORD_ECOA1_INT.spacing.standard.serial_tracks;
const tracksArea = DATA.scenarios.OPORD_ECOA1.spacing.standard.serial_tracks;

const active463 = [];
const settled463 = [];
for (const u of DATA.units) {
  const cnt = Number(u.veh_count || 1);
  const trA = tracksArea[u.id] || {};
  const bpVehs = Array.isArray(trA.bp_veh_xyaz) ? trA.bp_veh_xyaz : [];
  for (let k = 0; k < cnt; k++) {
    const bv = bpVehs[Math.min(k, Math.max(0, bpVehs.length - 1))] || [545000 + k * 30, 3910000, 250];
    const azRad = ((90.0 - Number(bv[2] || 250)) * Math.PI) / 180.0;
    active463.push({
      _unitId: u.id, _bnId: u.bn_id || u.id, idx: k, pltIdx: Math.min(2, Math.floor((k * 3) / Math.max(1, cnt))),
      x: Number(bv[0]) + 1800.0 - k * 24.0,
      y: Number(bv[1]) + ((k % 3) - 1) * 32.0,
      ux: Math.cos(azRad), uy: Math.sin(azRad),
      speedKmh: 26.0, isNarrow: (k % 5 === 0), safeW: (k % 5 === 0) ? 210.0 : 480.0,
      inBp: false, uBp: 0.0
    });
    settled463.push({
      _unitId: u.id, _bnId: u.bn_id || u.id, idx: k, pltIdx: Math.min(2, Math.floor((k * 3) / Math.max(1, cnt))),
      x: Number(bv[0]), y: Number(bv[1]),
      origX: Number(bv[0]), origY: Number(bv[1]),
      ux: Math.cos(azRad), uy: Math.sin(azRad),
      speedKmh: 0.0, isNarrow: false, inBp: true, uBp: 0.999
    });
  }
}

// Warm-up + 40-frame benchmark for 463 vehicles on real Fort Irwin DEM
api.applyPreKinematicsCohortTargets(active463, 240.0, "OPORD_ECOA1_INT", "MECH_APC_21");
const t0 = sandbox.performance.now();
const nFrames = 40;
for (let f = 0; f < nFrames; f++) {
  api.applyPreKinematicsCohortTargets(active463, 220.0 + f * 0.5, "OPORD_ECOA1_INT", "MECH_APC_21");
}
const avgCohortMs = (sandbox.performance.now() - t0) / nFrames;

let nanCount = 0;
for (const v of active463) {
  if (!Number.isFinite(v.x) || !Number.isFinite(v.y) || !Number.isFinite(v.ux) || !Number.isFinite(v.uy) || !Number.isFinite(v.speedKmh)) {
    nanCount += 1;
  }
}

// Verify exact 0.000m shift on all 463 settled BP vehicles
api.applyPreKinematicsCohortTargets(settled463, 480.0, "OPORD_ECOA1", "MECH_APC_21");
let maxSettledShiftM = 0.0;
for (const sv of settled463) {
  const d = Math.hypot(sv.x - sv.origX, sv.y - sv.origY);
  if (d > maxSettledShiftM) maxSettledShiftM = d;
}

// Verify real RED_PAAS & live UAS UHF links against Fort Irwin DEM
const paasCopy = (DATA.red_paas || []).map((p) => Object.assign({ bearing_deg: 245.0 }, p));
const sampleBps = DATA.units.slice(0, 12).map((u) => {
  const tr = tracksArea[u.id] || {};
  const bv = (tr.bp_veh_xyaz && tr.bp_veh_xyaz[0]) || [546000, 3910000, 250];
  return { unitId: u.id, cx: Number(bv[0]), cy: Number(bv[1]), azDeg: Number(bv[2] || 250) };
});
const bpPaaLive = api.enrichStep1BpAndPaaPhysics(sampleBps, paasCopy);
const uasSteady = api.evaluateUasSortieState(120.0, "OPORD_ECOA1", null);
const uasSurge = api.evaluateUasSortieState(255.0, "OPORD_ECOA1_INT", null);

console.log(JSON.stringify({
  vehCount: active463.length,
  avgCohortMs: Number(avgCohortMs.toFixed(4)),
  nanCount,
  maxSettledShiftM,
  bpCount: bpPaaLive.bpCount,
  paaCount: bpPaaLive.paaCount,
  uasSteadyCount: uasSteady.airborneCount,
  uasSurgeCount: uasSurge.airborneCount,
  uhfViableCount: uasSurge.uhfViableCount
}));
"""


class TestStep1CohortPhysics(unittest.TestCase):
    """Validates Step-1 silent cohort, platoon, wadi, dismount, BP/PAA, breach, and UAS physics."""

    def test_js_syntax_node_check(self) -> None:
        js_src = get_step1_cohort_physics_js()
        self.assertIn("__createStep1CohortPhysics", js_src)
        self.assertNotIn("</script>", js_src.lower())

        with tempfile.TemporaryDirectory() as td:
            js_file = pathlib.Path(td) / "ext_step1_cohort_physics.js"
            js_file.write_text(js_src, encoding="utf-8")
            proc = subprocess.run(
                ["node", "--check", str(js_file)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"node --check failed:\n{proc.stderr}")

    def test_all_10_step1_mechanisms_synthetic_dem(self) -> None:
        js_src = get_step1_cohort_physics_js()
        with tempfile.TemporaryDirectory() as td:
            td_path = pathlib.Path(td)
            ext_js = td_path / "ext_step1.js"
            harness_js = td_path / "synthetic_test.js"
            ext_js.write_text(js_src, encoding="utf-8")
            harness_js.write_text(SYNTHETIC_NODE_TEST_JS, encoding="utf-8")

            proc = subprocess.run(
                ["node", str(harness_js), str(ext_js)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"Synthetic Step-1 physics harness failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )
            res = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertTrue(res["ok"])
            self.assertEqual(res["syntheticTestsPassed"], 9)

    def test_real_fort_irwin_dem_463_vehicles_speed_and_zero_bp_shift(self) -> None:
        self.assertTrue(HTML_PATH.is_file(), f"Missing workbench HTML fixture: {HTML_PATH}")
        html = HTML_PATH.read_text(encoding="utf-8")
        data_scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, flags=re.S)
        self.assertGreaterEqual(len(data_scripts), 1)
        # First script block holds __NORTH_MARCH_DATA__, __NORTH_MARCH_TERRAIN__, __NORTH_MARCH_INTEL__
        data_payload_js = data_scripts[0]
        js_src = get_step1_cohort_physics_js()

        with tempfile.TemporaryDirectory() as td:
            td_path = pathlib.Path(td)
            data_js = td_path / "live_data.js"
            ext_js = td_path / "ext_step1.js"
            bench_js = td_path / "bench.js"
            data_js.write_text(data_payload_js, encoding="utf-8")
            ext_js.write_text(js_src, encoding="utf-8")
            bench_js.write_text(LIVE_TERRAIN_BENCHMARK_JS, encoding="utf-8")

            proc = subprocess.run(
                ["node", str(bench_js), str(data_js), str(ext_js)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"Live DEM Step-1 benchmark failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )
            res = json.loads(proc.stdout.strip().splitlines()[-1])

        self.assertEqual(res["vehCount"], 463)
        self.assertEqual(res["nanCount"], 0)
        self.assertEqual(res["maxSettledShiftM"], 0.0)
        self.assertLess(res["avgCohortMs"], 1.2, f"Expected <1.2 ms/frame for 463 vehicles, got {res['avgCohortMs']} ms")
        self.assertEqual(res["uasSteadyCount"], 3)
        self.assertEqual(res["uasSurgeCount"], 5)
        self.assertGreaterEqual(res["paaCount"], 6)
        self.assertEqual(res["bpCount"], 12)


if __name__ == "__main__":
    unittest.main()
