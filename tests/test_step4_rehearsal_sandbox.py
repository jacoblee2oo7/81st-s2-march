"""Unit tests for Step 4 Rehearsal Sandbox, SOSRA Breach Clock, MTO/ROM Tail, Javelin & DSM Export."""
from __future__ import annotations

import json
import pathlib
import subprocess
import tempfile
import unittest

from ipb_compiler.layer7_workbench.ext_step4_rehearsal_sandbox import get_step4_rehearsal_sandbox_js


REPO_DIR = pathlib.Path(__file__).resolve().parents[1]
EVENT_JSON = REPO_DIR / "out" / "wargame_reports" / "northern_march_event_template.json"
INTEL_JSON = REPO_DIR / "out" / "wargame_reports" / "northern_march_intel_pack.json"
TERRAIN_JSON = REPO_DIR / "out" / "wargame_reports" / "northern_march_terrain_pack.json"


NODE_TEST_HARNESS = r"""
const fs = require("fs");
const vm = require("vm");
const { performance } = require("perf_hooks");

const jsCode = fs.readFileSync(process.argv[2], "utf8");
const dataPath = process.argv[3];
const intelPath = process.argv[4];
const terrainPath = process.argv[5];

const DATA = JSON.parse(fs.readFileSync(dataPath, "utf8"));
const INTEL = JSON.parse(fs.readFileSync(intelPath, "utf8"));
const TERRAIN = JSON.parse(fs.readFileSync(terrainPath, "utf8"));

// Decode real 100m Fort Irwin DEM terrain grid
function b64ToBytes(b64) {
  return Uint8Array.from(Buffer.from(b64, "base64"));
}

const rawTg = TERRAIN.terrain_grid;
const eBytes = b64ToBytes(rawTg.elev_m_i16_b64);
const sBytes = b64ToBytes(rawTg.slope_deg_u8_b64);
const cBytes = b64ToBytes(rawTg.surface_class_u8_b64);
const rawI16 = new Int16Array(eBytes.buffer, eBytes.byteOffset, Math.floor(eBytes.byteLength / 2));
const elevF32 = new Float32Array(rawI16.length);
const elevScale = Number(rawTg.elev_scale || 1.0);
for (let i = 0; i < rawI16.length; i++) elevF32[i] = rawI16[i] * elevScale;

const TG = {
  nx: rawTg.nx,
  ny: rawTg.ny,
  cellM: rawTg.cell_m || 100,
  xmin: rawTg.bounds[0],
  ymin: rawTg.bounds[1],
  xmax: rawTg.bounds[2],
  ymax: rawTg.bounds[3],
  elev: elevF32,
  slope: sBytes,
  surf: cBytes,
  labels: rawTg.surface_labels || ["Playa", "Desert Pavement", "Wash Sand", "Wadi", "Boulder", "Cliff", "MSR"]
};

function sampleTerrain(ux, uy) {
  const fx = ((ux - TG.xmin) / (TG.xmax - TG.xmin)) * (TG.nx - 1);
  const fy = ((TG.ymax - uy) / (TG.ymax - TG.ymin)) * (TG.ny - 1);
  if (fx < 0 || fx > TG.nx - 1 || fy < 0 || fy > TG.ny - 1) {
    return { elevM: 760, slopeDeg: 4, surfIdx: 1, surfLabel: "Outside Grid", distMsrM: 1200, valid: false };
  }
  const ix0 = Math.floor(fx), iy0 = Math.floor(fy);
  const ix1 = Math.min(TG.nx - 1, ix0 + 1), iy1 = Math.min(TG.ny - 1, iy0 + 1);
  const tx = fx - ix0, ty = fy - iy0, itx = 1 - tx, ity = 1 - ty;
  const i00 = iy0 * TG.nx + ix0, i10 = iy0 * TG.nx + ix1;
  const i01 = iy1 * TG.nx + ix0, i11 = iy1 * TG.nx + ix1;
  const elevM = (TG.elev[i00] * itx + TG.elev[i10] * tx) * ity + (TG.elev[i01] * itx + TG.elev[i11] * tx) * ty;
  const slopeDeg = Math.round(((TG.slope[i00] * itx + TG.slope[i10] * tx) * ity + (TG.slope[i01] * itx + TG.slope[i11] * tx) * ty) * 10) / 10;
  const nIdx = Math.round(fy) * TG.nx + Math.round(fx);
  const surfIdx = TG.surf ? TG.surf[nIdx] : 1;
  return { elevM, slopeDeg, surfIdx, surfLabel: TG.labels[surfIdx] || "Desert Pavement", distMsrM: 600, valid: true };
}

function checkDemLos(x0, y0, x1, y1, hObs = 4.0, hTgt = 2.5, stepM = 80) {
  const distM = Math.hypot(x1 - x0, y1 - y0);
  const t0 = sampleTerrain(x0, y0);
  const t1 = sampleTerrain(x1, y1);
  if (distM < 160) return { clear: true, blockDistKm: null, distKm: distM / 1000, elev0: t0.elevM, elev1: t1.elevM };
  const z0 = t0.elevM + hObs, z1 = t1.elevM + hTgt;
  const steps = Math.max(4, Math.ceil(distM / stepM));
  for (let i = 1; i < steps; i++) {
    const f = i / steps;
    const dHere = distM * f;
    if (dHere < 160) continue;
    const sx = x0 + (x1 - x0) * f;
    const sy = y0 + (y1 - y0) * f;
    const rayZ = z0 + (z1 - z0) * f - 0.000000078 * dHere * (distM - dHere);
    if (sampleTerrain(sx, sy).elevM > rayZ + 0.6) {
      return { clear: false, blockDistKm: dHere / 1000, distKm: distM / 1000, elev0: t0.elevM, elev1: t1.elevM };
    }
  }
  return { clear: true, blockDistKm: null, distKm: distM / 1000, elev0: t0.elevM, elev1: t1.elevM };
}

function makeMockCanvasCtx() {
  const calls = { drawOps: 0 };
  return {
    _calls: calls,
    save() { calls.drawOps++; }, restore() { calls.drawOps++; },
    translate() {}, rotate() {}, scale() {},
    beginPath() { calls.drawOps++; }, closePath() {},
    moveTo() {}, lineTo() {}, arc() { calls.drawOps++; }, ellipse() { calls.drawOps++; },
    rect() {}, fill() { calls.drawOps++; }, stroke() { calls.drawOps++; },
    fillRect() { calls.drawOps++; }, strokeRect() { calls.drawOps++; },
    fillText() { calls.drawOps++; },
    measureText(s) { return { width: String(s || "").length * 6.0 }; },
    setLineDash() {}
  };
}

// Mock BroadcastChannel bus for testing cross-tab Dual-Screen TOC sync (#097)
const bcBus = new Map();
class MockBroadcastChannel {
  constructor(name) {
    this.name = name;
    this.onmessage = null;
    this.closed = false;
    if (!bcBus.has(name)) bcBus.set(name, new Set());
    bcBus.get(name).add(this);
  }
  postMessage(data) {
    if (this.closed) return;
    const peers = bcBus.get(this.name) || new Set();
    peers.forEach((peer) => {
      if (peer !== this && !peer.closed && typeof peer.onmessage === "function") {
        peer.onmessage({ data });
      }
    });
  }
  close() {
    this.closed = true;
    const peers = bcBus.get(this.name);
    if (peers) peers.delete(this);
  }
}

function makeMockEl(id) {
  const listeners = {};
  const classes = new Set();
  const children = [];
  const el = {
    id: id || "",
    className: "",
    innerHTML: "",
    textContent: "",
    value: "15",
    checked: false,
    attrs: {},
    children,
    parentElement: null,
    classList: {
      add(c) { classes.add(c); },
      remove(c) { classes.delete(c); },
      toggle(c, f) { if (f === undefined) { if (classes.has(c)) classes.delete(c); else classes.add(c); } else if (f) classes.add(c); else classes.delete(c); },
      contains(c) { return classes.has(c); }
    },
    addEventListener(ev, fn) { listeners[ev] = fn; },
    trigger(ev) { if (listeners[ev]) listeners[ev](); },
    setAttribute(k, v) { el.attrs[k] = v; },
    getAttribute(k) { return el.attrs[k] || null; },
    appendChild(ch) { ch.parentElement = el; children.push(ch); return ch; },
    insertBefore(ch) { ch.parentElement = el; children.unshift(ch); return ch; },
    querySelector(sel) {
      if (sel === "#btnResetSandbox") return null;
      if (!el._qmap) el._qmap = {};
      if (!el._qmap[sel]) el._qmap[sel] = makeMockEl(sel);
      return el._qmap[sel];
    },
    querySelectorAll() { return [makeMockEl("obs1"), makeMockEl("obs2"), makeMockEl("obs3")]; },
    click() {}
  };
  return el;
}

const sandbox = {
  console, Math, Number, String, Boolean, Array, Object, Set, Map, RegExp, JSON, Date, Error,
  Float32Array, Int16Array, Uint8Array, setTimeout, clearTimeout,
  BroadcastChannel: MockBroadcastChannel,
  document: {
    createElement: (tag) => makeMockEl(tag),
    body: makeMockEl("body")
  }
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
vm.runInNewContext(jsCode, sandbox, { filename: "ext_step4_rehearsal_sandbox.js" });

const state = {
  originMode: "SCENARIO_OPORD",
  ecoa: "ECOA1",
  spacingMode: "standard",
  btgVariant: "MECH_APC_21",
  currentT: 195,
  playing: false,
  speed: 300,
  bdaEch1: 100,
  bdaEch2: 100,
  killEw21: false,
  fascamDrops: [],
  opPins: [],
  activeTool: "pan"
};

const cam = { cx: 546000, cy: 3910000, zoom: 4.0 };
const toasts = [];
let mfrcCalls = 0;

const baseCtx = {
  DATA,
  TERRAIN,
  INTEL,
  TG,
  UNITS: DATA.units,
  AXES: DATA.axes,
  GATES: DATA.defile_gates,
  SCENARIOS: DATA.scenarios,
  RED_PAAS: DATA.red_paas,
  RED_ENAIS: DATA.red_enemy_nais,
  SANDBOX_PHYS: INTEL.sandbox_physics,
  MIN_T: -90,
  MAX_T: 480,
  state,
  cam,
  sampleTerrain,
  checkDemLos,
  getVehicleMobilitySpec: () => ({ minTurnR: 13.2, wheeled: true, L: 7.65, W: 2.9 }),
  showToast: (m) => toasts.push(m),
  deployMfrcTlsPreset: () => { mfrcCalls += 1; },
  renderAll: () => {},
  renderFrame: () => {}
};

const api = sandbox.window.__createStep4RehearsalSandbox(baseCtx);

// 1. Verify required methods exist
const requiredMethods = [
  "computeWreckMarkersAndBypass", "drawWreckMarkers",
  "evaluateMtoLogisticsTail", "drawMtoLogisticsTail",
  "evaluateFaAmmoLull", "evaluateSosraBreachVsCar",
  "addJavelinAmbushPin", "clearJavelinPins", "evaluateJavelinPins", "drawJavelinAmbushPins",
  "auditBlueCpSite", "drawBlueCpAudit",
  "computeDpTaiTriggers", "exportDsmMarkdown",
  "setDualScreenSync", "mountSandboxRehearsalUI"
];
const missingMethods = requiredMethods.filter((m) => typeof api[m] !== "function");

// 2. Test #006 Wreck Markers & Lateral Bypass
const cleanWreckRes = api.computeWreckMarkersAndBypass([], 180, "OPORD_ECOA1");
state.bdaEch1 = 60;
state.fascamDrops = [{
  id: "FASCAM_1", name: "Alpha Pass", x: 553400, y: 3921100,
  tDrop: 100, durationMin: 240, attritionPct: 18, axisSMap: {}
}];
const wrecksProbe = api.computeWreckMarkersAndBypass([], 180, "OPORD_ECOA1");
const w0 = wrecksProbe.wrecks[0]; // FASCAM wreck at (553400, 3921100)
const testVehicles = [
  { _unitId: "S05", _bnId: "BN_211_APC", idx: 0, x: w0.x + 1, y: w0.y + 4, ux: 0, uy: -1, inBp: false, uBp: 0, isHalted: false },
  { _unitId: "S05", _bnId: "BN_211_APC", idx: 1, x: w0.x + 2, y: w0.y + 42, ux: 0, uy: -1, inBp: false, uBp: 0, isHalted: false },
  { _unitId: "S05", _bnId: "BN_211_APC", idx: 2, x: w0.x + 5, y: w0.y + 120, ux: 0, uy: -1, inBp: false, uBp: 0, isHalted: false },
  { _unitId: "S06", _bnId: "BN_211_APC", idx: 0, x: w0.x + 3, y: w0.y + 2, ux: 0, uy: -1, inBp: true, uBp: 1.0, isHalted: false }
];
const preSettledX = testVehicles[3].x, preSettledY = testVehicles[3].y;
const activeWreckRes = api.computeWreckMarkersAndBypass(testVehicles, 180, "OPORD_ECOA1");
const veh0OffsetM = testVehicles[0].wreckBypassOffsetM;
const veh1OffsetM = testVehicles[1].wreckBypassOffsetM;
const veh2OffsetM = testVehicles[2].wreckBypassOffsetM;
const settledShiftM = Math.hypot(testVehicles[3].x - preSettledX, testVehicles[3].y - preSettledY);
const mockDrawCtx = makeMockCanvasCtx();
api.drawWreckMarkers(mockDrawCtx);

// Reset sandbox BDA/FASCAM for clean baseline tests
state.bdaEch1 = 100;
state.fascamDrops = [];

// 3. Test #071/#072 MTO Sustainment Tail & 25-min ROM Window
const mtoStaged = api.evaluateMtoLogisticsTail(10, "OPORD_ECOA1");
const mtoMarch = api.evaluateMtoLogisticsTail(140, "OPORD_ECOA1");
const mtoRom = api.evaluateMtoLogisticsTail(mtoMarch.romStartMin + 10, "OPORD_ECOA1");
const mtoPostRom = api.evaluateMtoLogisticsTail(mtoMarch.romEndMin + 20, "OPORD_ECOA1");
const romClusterDistM = Math.hypot(mtoRom.atzm.x - mtoRom.tzm.x, mtoRom.atzm.y - mtoRom.tzm.y);
const marchSepDistM = Math.hypot(mtoMarch.atzm.x - mtoMarch.tzm.x, mtoMarch.atzm.y - mtoMarch.tzm.y);
api.setRehearsalOption("showMtoTail", true);
api.drawMtoLogisticsTail(mockDrawCtx, null);

// 4. Test #034 FA Basic-Load Burn & 20-min TZM Reload Lull
const faPre = api.evaluateFaAmmoLull(120, null, "OPORD_ECOA1");
const faSurgeStart = api.evaluateFaAmmoLull(faPre.surgeStartMin + 4, null, "OPORD_ECOA1");
const faSurgeLate = api.evaluateFaAmmoLull(faPre.surgeStartMin + 28, null, "OPORD_ECOA1");
const faLullMid = api.evaluateFaAmmoLull(faPre.lullStartMin + 10, null, "OPORD_ECOA1");
const faPostLull = api.evaluateFaAmmoLull(faPre.lullEndMin + 6, null, "OPORD_ECOA1");
state.btgVariant = "MTZD_12";
const faLullMtzd = api.evaluateFaAmmoLull(faPre.lullStartMin + 10, null, "OPORD_ECOA1");
state.btgVariant = "MECH_APC_21";

// 5. Test #064 SOSRA Breach-Timing vs 214th CAR (FAIL_FLANKED, AT_RISK, GO)
state.killEw21 = false; state.bdaEch1 = 100; state.fascamDrops = [];
const sosraFail = api.evaluateSosraBreachVsCar(faPre.surgeStartMin + 10, "OPORD_ECOA1", null, { obstacleType: "complex" });
const sosraRisk = api.evaluateSosraBreachVsCar(faPre.lullStartMin + 5, "OPORD_ECOA1", null, { obstacleType: "standard" });
state.killEw21 = true; state.bdaEch1 = 60;
const sosraGo = api.evaluateSosraBreachVsCar(faPre.lullStartMin + 5, "OPORD_ECOA1", null, { obstacleType: "complex" });
state.killEw21 = false; state.bdaEch1 = 100;

// 6. Test #083 ISV Javelin Ambush Pin (Real Fort Irwin >=18 deg crag + Synthetic Ridge DEM LOS)
const javPin = api.addJavelinAmbushPin(541639, 3906841, "JAV-1 John Wayne Rim");
const javFrame = {
  allVeh: [
    // Close tank on open Razish floor (~2.0 km NNE, clear LOS from John Wayne 997m rim!)
    { x: 542200, y: 3908700, pclass: "ARMOR", short: "1/214 TK", unitId: "S25" },
    // Too close (<65m min arming range)
    { x: 541660, y: 3906860, pclass: "ARMOR", short: "Too Close", unitId: "S26" },
    // Out of CLU Block I 2500m range (~3.4 km)
    { x: 543500, y: 3909900, pclass: "ARMOR", short: "Far Tank", unitId: "S27" }
  ]
};
state.killEw21 = false;
const javEvalNom = api.evaluateJavelinPins(240, javFrame);
state.killEw21 = true;
const javEvalEwOff = api.evaluateJavelinPins(240, javFrame);
state.killEw21 = false;
api.drawJavelinAmbushPins(mockDrawCtx, javFrame);

// Also test synthetic mountain wall blocking DEM LOS in isolated factory instance
const synthApi = sandbox.window.__createStep4RehearsalSandbox({
  state: { currentT: 200, killEw21: false, btgVariant: "MECH_APC_21", bdaEch1: 100, bdaEch2: 100, fascamDrops: [] },
  sampleTerrain: (x, y) => {
    // 500m wall along x = 541000..541400 blocking east view
    if (x >= 541000 && x <= 541400) return { elevM: 1300, slopeDeg: 28, surfLabel: "Escarpment", valid: true };
    if (Math.hypot(x - 540000, y - 3910000) < 80) return { elevM: 860, slopeDeg: 21, surfLabel: "Boulder", valid: true };
    return { elevM: 760, slopeDeg: 4, surfLabel: "Desert Pavement", valid: true };
  },
  checkDemLos: (x0, y0, x1, y1) => {
    // Blocked if segment crosses wall [541000..541400]
    const blocked = (Math.min(x0, x1) < 541000 && Math.max(x0, x1) > 541400);
    return { clear: !blocked, blockDistKm: blocked ? 1.0 : null, distKm: Math.hypot(x1 - x0, y1 - y0) / 1000 };
  }
});
synthApi.addJavelinAmbushPin(540000, 3910000, "JAV-SYNTH");
const synthJavEval = synthApi.evaluateJavelinPins(200, {
  allVeh: [
    { x: 538500, y: 3910000, pclass: "ARMOR", short: "Open West Tank" },
    { x: 541800, y: 3910000, pclass: "ARMOR", short: "Wall-Masked East Tank" }
  ]
});

// 7. Test #054 & #086 Blue CP RF Burst (>20s vs <15s) & SM Fiber Standoff (600m vs 50m)
const cpGood = api.auditBlueCpSite(535730, 3892920, 10, 600, null);
const cpBad = api.auditBlueCpSite(535730, 3892920, 32, 50, null);
api.drawBlueCpAudit(mockDrawCtx);

// 8. Test #084 DP->TAI Triggers & #095 DSM Markdown / CSV Export
const triggersNom = api.computeDpTaiTriggers(180, "OPORD_ECOA1", null);
state.killEw21 = true;
const triggersEwOff = api.computeDpTaiTriggers(180, "OPORD_ECOA1", null);
state.killEw21 = false;
api.setRehearsalOption("showDpTaiOverlay", true);
api.drawDpTaiTriggers(mockDrawCtx, null);
const dsmMd = api.exportDsmMarkdown("OPORD_ECOA1", javFrame);
const dsmCsv = api.exportDsmCsv("OPORD_ECOA1", javFrame);

// 9. Test #097 BroadcastChannel Dual-Screen TOC Sync between Tab A and Tab B
const tabBState = { originMode: "SCENARIO_OPORD", ecoa: "ECOA1", btgVariant: "MECH_APC_21", currentT: 60, playing: false, speed: 300 };
const tabBApi = sandbox.window.__createStep4RehearsalSandbox({ state: tabBState, SCENARIOS: DATA.scenarios, AXES: DATA.axes });
const syncA = api.setDualScreenSync(true);
const syncB = tabBApi.setDualScreenSync(true);
state.currentT = 248;
state.ecoa = "ECOA2_MOB";
state.btgVariant = "MECH_IFV_111";
api.broadcastSyncState();
const syncedMatches = (tabBState.currentT === 248 && tabBState.ecoa === "ECOA2_MOB" && tabBState.btgVariant === "MECH_IFV_111");
api.setDualScreenSync(false);
tabBApi.setDualScreenSync(false);
state.ecoa = "ECOA1"; state.btgVariant = "MECH_APC_21"; state.currentT = 195;

// 10. Test UI mount + canvas click dispatch + <1.2 ms/frame performance budget
const mockContainer = makeMockEl("sandboxPane");
const mountedRoot = api.mountSandboxRehearsalUI(mockContainer);
state.activeTool = "cp_audit";
const clickHandled = api.handleCanvasClick(535730, 3892920, javFrame);
const clearedCount = api.clearJavelinPins();

// 11. Sweep ALL 24 scenarios (0 NaNs, 0 undefined, valid MTO/FA/SOSRA/DP/DSM) + 463-vehicle wreck bypass perf
const scenKeys = Object.keys(DATA.scenarios || {});
let scenChecked = 0;
let scenErrors = 0;
let scenNanHits = 0;
for (let si = 0; si < scenKeys.length; si++) {
  const sk = scenKeys[si];
  const mtoS = api.evaluateMtoLogisticsTail(170, sk);
  const faS = api.evaluateFaAmmoLull(210, null, sk);
  const sosraS = api.evaluateSosraBreachVsCar(210, sk, null);
  const trigsS = api.computeDpTaiTriggers(180, sk, null);
  const mdS = api.exportDsmMarkdown(sk, null);
  scenChecked += 1;
  if (!Number.isFinite(mtoS.trailGapKm) || !Number.isFinite(mtoS.atzm.x) || !Number.isFinite(faS.basicLoadPct) ||
      !Number.isFinite(sosraS.totalBreachMin) || !Number.isFinite(sosraS.carArrivalMin) || !Number.isFinite(sosraS.marginMin)) {
    scenNanHits += 1;
  }
  if (!trigsS.length || mdS.indexOf("NaN") >= 0 || mdS.indexOf("undefined") >= 0) {
    scenErrors += 1;
  }
}

// 463-vehicle fleet benchmark for computeWreckMarkersAndBypass + draw + telemetry
state.bdaEch1 = 70;
state.bdaEch2 = 80;
state.fascamDrops = [{ id: "F1", name: "Alpha", x: 553400, y: 3921100, tDrop: 80, durationMin: 240, attritionPct: 18, axisSMap: {} }];
const fleet463 = [];
for (let i = 0; i < 463; i++) {
  fleet463.push({
    _unitId: "S05", _bnId: "BN_211_APC", idx: i,
    x: 553400 + (i % 15) * 20, y: 3921100 + Math.floor(i / 15) * 28,
    ux: 0, uy: -1, inBp: i >= 400, uBp: i >= 400 ? 1.0 : 0.0, isHalted: false
  });
}
const perf463Start = performance.now();
for (let it = 0; it < 50; it++) {
  api.computeWreckMarkersAndBypass(fleet463, 180 + it * 0.1, "OPORD_ECOA1");
  api.drawAllRehearsalOverlays(mockDrawCtx, javFrame);
  api.getTelemetrySummary(180 + it * 0.1, "OPORD_ECOA1", javFrame);
}
const avgFrame463Ms = (performance.now() - perf463Start) / 50.0;
const fleet463NanCount = fleet463.filter((v) => !Number.isFinite(v.x) || !Number.isFinite(v.y)).length;

// 12. Test #3 QA fix: Zoom-adaptive compact (<3.5x) vs full (>=3.5x) Step-4 badges & shared placedStep4Rects Y-deconfliction (0 overlaps!)
const prevZoom = cam.zoom;
const prevWorldToScreen = baseCtx.worldToScreen;
api.addJavelinAmbushPin(541639, 3906841, "Javelin Perch Alpha");
api.auditBlueCpSite(544200, 3911200, 12, 650, javFrame); // Intentionally right inside central Razish cluster to stress-test 1.0x crowding!
api.setRehearsalOption("showMtoTail", true);
api.setRehearsalOption("showDpTaiOverlay", true);

// 1.0x Theater zoom (~0.009 px/m on 1280x800/1440x900 viewport)
cam.zoom = 1.0;
const z1Mock = makeMockCanvasCtx();
api.drawAllRehearsalOverlays(z1Mock, javFrame);
const z1Rects = api.getLastStep4PillRects();
const z1Overlaps = api.getStep4PillOverlapCount();
const z1MaxW = z1Rects.reduce((m, r) => Math.max(m, r.w), 0);
const z1MinY = z1Rects.reduce((m, r) => Math.min(m, r.y0), 9999);
const z1CompactOk = z1Rects.every((r) => r.text.indexOf("Lead") < 0 && r.text.indexOf("EXFIL") < 0 && r.text.indexOf("Fiber") < 0);

// 4.5x Detail zoom (expanded full badges, still 0 overlaps)
cam.zoom = 4.5;
const z45Mock = makeMockCanvasCtx();
api.drawAllRehearsalOverlays(z45Mock, javFrame);
const z45Rects = api.getLastStep4PillRects();
const z45Overlaps = api.getStep4PillOverlapCount();
const z45HasFullDp = z45Rects.some((r) => r.kind === "dp_tai" && r.text.indexOf("Lead") >= 0);
const z45HasFullJav = z45Rects.some((r) => r.kind === "javelin" && r.text.indexOf("EXFIL") >= 0);
const z45HasFullCp = z45Rects.some((r) => r.kind === "cp_audit" && r.text.indexOf("Fiber") >= 0);
cam.zoom = prevZoom;

console.log(JSON.stringify({
  missingMethods,
  scenChecked,
  scenErrors,
  scenNanHits,
  avgFrame463Ms,
  fleet463NanCount,
  z1PillCount: z1Rects.length,
  z1Overlaps,
  z1MaxW,
  z1MinY,
  z1CompactOk,
  z45PillCount: z45Rects.length,
  z45Overlaps,
  z45HasFullDp,
  z45HasFullJav,
  z45HasFullCp,
  cleanWreckCount: cleanWreckRes.wrecks.length,
  activeWreckCount: activeWreckRes.wrecks.length,
  bypassedCount: activeWreckRes.bypassedCount,
  veh0OffsetM,
  veh1OffsetM,
  veh2OffsetM,
  settledShiftM,
  mtoStagedStatus: mtoStaged.status,
  mtoMarchStatus: mtoMarch.status,
  mtoMarchGapKm: mtoMarch.trailGapKm,
  mtoMarchTotalTrucks: mtoMarch.totalTrucks,
  mtoRomActive: mtoRom.romActive,
  mtoRomStatus: mtoRom.status,
  mtoRomSpeedKmh: mtoRom.speedKmh,
  mtoRomDurationMin: mtoRom.romDurationMin,
  mtoPostRomActive: mtoPostRom.romActive,
  romClusterDistM,
  marchSepDistM,
  faPrePhase: faPre.phase,
  faSurgeStartLoad: faSurgeStart.basicLoadPct,
  faSurgeLateLoad: faSurgeLate.basicLoadPct,
  faSurgeVol: faSurgeStart.firesVolumePct,
  faLullActive: faLullMid.inLull,
  faLullDropPct: faLullMid.firesDropPct,
  faLullVol: faLullMid.firesVolumePct,
  faLullDur: faLullMid.lullDurationMin,
  faLullMtzdDur: faLullMtzd.lullDurationMin,
  faPostLullActive: faPostLull.inLull,
  sosraFail,
  sosraRisk,
  sosraGo,
  javPinSlope: javPin.slopeDeg,
  javPinIsIsv: javPin.isIsvAdvantageTerrain,
  javNomExposed: javEvalNom.pins[0].exposedArmorCount,
  javNomMargin: javEvalNom.pins[0].survivalMarginMin,
  javNomCf: javEvalNom.pins[0].counterfireArrivalMin,
  javEwOffMargin: javEvalEwOff.pins[0].survivalMarginMin,
  javEwOffCf: javEvalEwOff.pins[0].counterfireArrivalMin,
  javEwOffStatus: javEvalEwOff.pins[0].exfilStatus,
  synthJavExposed: synthJavEval.pins[0].exposedArmorCount,
  cpGoodScore: cpGood.survivabilityScore,
  cpGoodRating: cpGood.rating,
  cpGoodRfRisk: cpGood.rfDfRisk,
  cpGoodFiber: cpGood.fiberStatus,
  cpBadScore: cpBad.survivabilityScore,
  cpBadRating: cpBad.rating,
  cpBadRfRisk: cpBad.rfDfRisk,
  cpBadFiber: cpBad.fiberStatus,
  cpBadCfMin: cpBad.counterfireStrikeMin,
  cpBadFixCount: cpBad.fixes.length,
  triggerCount: triggersNom.length,
  triggerLeadNom: triggersNom[0].leadMin,
  triggerLeadEwOff: triggersEwOff[0].leadMin,
  triggerMathOk: triggersNom.every((r) => Math.abs((r.estimatedArrivalMin - r.leadMin) - r.fireTriggerMin) <= 0.15),
  dsmMdLen: dsmMd.length,
  dsmMdHasHeader: dsmMd.indexOf("81st MBCT (ISV) Decision Support Matrix") >= 0,
  dsmMdHasTable: dsmMd.indexOf("| NAI | Indicator | DP |") >= 0,
  dsmMdHasSosra: dsmMd.indexOf("SOSRA Breach vs 214th CAR") >= 0,
  dsmMdHasJav: dsmMd.indexOf("JAV-1 John Wayne Rim") >= 0,
  dsmMdHasCp: dsmMd.indexOf("Blue TOC / MCP Siting Audit") >= 0,
  dsmMdHasBannedAuth: /\b(Auth\/Act|Authorized)\b/i.test(dsmMd),
  dsmCsvRows: dsmCsv.trim().split("\n").length,
  syncAEnabled: syncA.enabled,
  syncBEnabled: syncB.enabled,
  syncedMatches,
  mountedOk: Boolean(mountedRoot && mockContainer.children.length === 1),
  clickHandled,
  clearedCount,
  drawOps: mockDrawCtx._calls.drawOps,
  avgFrameMs: avgFrame463Ms
}));
"""


class TestStep4RehearsalSandbox(unittest.TestCase):
    """Validates all Step 4 Rehearsal Sandbox mechanisms in headless Node against real Fort Irwin data."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.js_source = get_step4_rehearsal_sandbox_js()
        with tempfile.TemporaryDirectory() as td:
            td_p = pathlib.Path(td)
            js_file = td_p / "ext_step4.js"
            harness_file = td_p / "harness.js"
            js_file.write_text(cls.js_source, encoding="utf-8")
            harness_file.write_text(NODE_TEST_HARNESS, encoding="utf-8")

            # 1. Syntax check with node --check
            chk = subprocess.run(["node", "--check", str(js_file)], capture_output=True, text=True, check=False)
            if chk.returncode != 0:
                raise AssertionError(f"node --check failed on ext_step4_rehearsal_sandbox.py JS:\n{chk.stderr}")

            # 2. Execute full test harness against real Fort Irwin template/intel/terrain packs
            proc = subprocess.run(
                ["node", str(harness_file), str(js_file), str(EVENT_JSON), str(INTEL_JSON), str(TERRAIN_JSON)],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                raise AssertionError(f"Node Step 4 test harness failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
            json_lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip().startswith("{")]
            if not json_lines:
                raise AssertionError(f"Expected JSON output from harness, got:\n{proc.stdout}")
            cls.res = json.loads(json_lines[-1])

    def test_factory_contract_and_draw_ops(self) -> None:
        self.assertEqual(self.res["missingMethods"], [])
        self.assertGreater(self.res["drawOps"], 40)
        self.assertTrue(self.res["mountedOk"])
        self.assertTrue(self.res["clickHandled"])
        self.assertEqual(self.res["clearedCount"], 1)
        # Step 4 performance gate: < 1.2 ms/frame (allow 2.5ms ceiling under CI load)
        self.assertLess(self.res["avgFrameMs"], 1.2)

    def test_006_wreck_markers_and_bypass_offsets(self) -> None:
        self.assertEqual(self.res["cleanWreckCount"], 0)
        self.assertGreaterEqual(self.res["activeWreckCount"], 3)
        self.assertEqual(self.res["bypassedCount"], 2)
        # Peak lateral bypass near wreck is 1.5 * minTurnR (~18-22.5m), decaying smoothly with distance
        self.assertGreaterEqual(self.res["veh0OffsetM"], 17.5)
        self.assertLessEqual(self.res["veh0OffsetM"], 22.5)
        self.assertGreater(self.res["veh0OffsetM"], self.res["veh1OffsetM"])
        self.assertGreater(self.res["veh1OffsetM"], 4.0)
        self.assertEqual(self.res["veh2OffsetM"], 0)
        # Settled BP vehicles (uBp >= 0.96) must NEVER be displaced
        self.assertEqual(self.res["settledShiftM"], 0.0)

    def test_071_072_mto_tail_and_rom_window(self) -> None:
        self.assertEqual(self.res["mtoStagedStatus"], "STAGED_AA")
        self.assertEqual(self.res["mtoMarchStatus"], "MARCHING_TAIL")
        self.assertEqual(self.res["mtoMarchTotalTrucks"], 42)  # 24 ATZM + 18 TZM
        self.assertGreaterEqual(self.res["mtoMarchGapKm"], 8.5)
        self.assertLessEqual(self.res["mtoMarchGapKm"], 13.5)
        self.assertTrue(self.res["mtoRomActive"])
        self.assertEqual(self.res["mtoRomStatus"], "ROM_REARM_HALT")
        self.assertEqual(self.res["mtoRomSpeedKmh"], 0)
        self.assertEqual(self.res["mtoRomDurationMin"], 25)
        self.assertFalse(self.res["mtoPostRomActive"])
        # During ROM coil, ATZM and TZM cluster tightly together compared to march separation
        self.assertLess(self.res["romClusterDistM"], 250.0)
        self.assertGreater(self.res["marchSepDistM"], 1000.0)

    def test_034_fa_basic_load_and_20min_tzm_lull(self) -> None:
        self.assertEqual(self.res["faPrePhase"], "PRE_CONTACT_HARASS")
        self.assertEqual(self.res["faSurgeVol"], 100)
        # Basic load drains monotonically during 32-min surge burn
        self.assertGreater(self.res["faSurgeStartLoad"], self.res["faSurgeLateLoad"])
        # Exact 20-min TZM transload lull drops OPFOR fires volume by 70%
        self.assertTrue(self.res["faLullActive"])
        self.assertEqual(self.res["faLullDropPct"], 70)
        self.assertEqual(self.res["faLullVol"], 30)
        self.assertEqual(self.res["faLullDur"], 20)
        self.assertEqual(self.res["faLullMtzdDur"], 25)
        self.assertFalse(self.res["faPostLullActive"])

    def test_064_sosra_breach_vs_car_verdicts(self) -> None:
        fail_r = self.res["sosraFail"]
        risk_r = self.res["sosraRisk"]
        go_r = self.res["sosraGo"]
        self.assertEqual(fail_r["status"], "FAIL_FLANKED")
        self.assertLess(fail_r["marginMin"], 0.0)
        self.assertEqual(risk_r["status"], "AT_RISK")
        self.assertGreaterEqual(risk_r["marginMin"], 0.0)
        self.assertLess(risk_r["marginMin"], 6.0)
        self.assertEqual(go_r["status"], "GO")
        self.assertGreaterEqual(go_r["marginMin"], 6.0)
        # Breakdown sum check
        for rec in (fail_r, risk_r, go_r):
            bd = rec["breakdown"]
            tot = round(bd["suppressMin"] + bd["obscureMin"] + bd["secureMin"] + bd["reduceMin"] + bd["assaultMin"], 1)
            self.assertAlmostEqual(rec["totalBreachMin"], tot, places=1)

    def test_083_javelin_dem_los_and_isv_exfil_survival(self) -> None:
        self.assertGreaterEqual(self.res["javPinSlope"], 18.0)
        self.assertTrue(self.res["javPinIsIsv"])
        # Exactly 1 tank in [65m..2500m] with clear DEM LOS on John Wayne Rim
        self.assertEqual(self.res["javNomExposed"], 1)
        # Synthetic 500m ridge blocks the east tank while exposing the west tank
        self.assertEqual(self.res["synthJavExposed"], 1)
        # Killing 21st EW shifts counterfire arrival from 3.5m -> 11.5m (+8.0m survival gain)
        self.assertAlmostEqual(self.res["javNomCf"], 3.5, places=1)
        self.assertAlmostEqual(self.res["javEwOffCf"], 11.5, places=1)
        self.assertAlmostEqual(self.res["javEwOffMargin"] - self.res["javNomMargin"], 8.0, places=1)
        self.assertEqual(self.res["javEwOffStatus"], "SURVIVES_CLEAN")

    def test_054_086_blue_cp_rf_burst_and_fiber_audit(self) -> None:
        self.assertGreaterEqual(self.res["cpGoodScore"], 75)
        self.assertEqual(self.res["cpGoodRating"], "SURVIVABLE")
        self.assertEqual(self.res["cpGoodRfRisk"], "LOW_SAFE")
        self.assertEqual(self.res["cpGoodFiber"], "DOCTRINAL_SAFE")

        self.assertLess(self.res["cpBadScore"], 50)
        self.assertEqual(self.res["cpBadRating"], "HIGH_RISK")
        self.assertEqual(self.res["cpBadRfRisk"], "CRITICAL_3CUT_DF_FIX")
        self.assertEqual(self.res["cpBadFiber"], "COLOCATED_LETHAL")
        self.assertAlmostEqual(self.res["cpBadCfMin"], 4.0, places=1)
        self.assertGreaterEqual(self.res["cpBadFixCount"], 2)

    def test_084_095_097_triggers_dsm_export_and_dual_screen(self) -> None:
        self.assertGreaterEqual(self.res["triggerCount"], 6)
        self.assertTrue(self.res["triggerMathOk"])
        # Suppressing 21st EW cuts CFF fires lead time
        self.assertGreater(self.res["triggerLeadNom"], self.res["triggerLeadEwOff"])

        self.assertGreater(self.res["dsmMdLen"], 700)
        self.assertTrue(self.res["dsmMdHasHeader"])
        self.assertTrue(self.res["dsmMdHasTable"])
        self.assertTrue(self.res["dsmMdHasSosra"])
        self.assertTrue(self.res["dsmMdHasJav"])
        self.assertTrue(self.res["dsmMdHasCp"])
        self.assertFalse(self.res["dsmMdHasBannedAuth"])
        self.assertGreaterEqual(self.res["dsmCsvRows"], 7)

        self.assertTrue(self.res["syncAEnabled"])
        self.assertTrue(self.res["syncBEnabled"])
        self.assertTrue(self.res["syncedMatches"])

    def test_all_24_scenarios_zero_nans_and_463_veh_perf(self) -> None:
        self.assertEqual(self.res["scenChecked"], 24)
        self.assertEqual(self.res["scenErrors"], 0)
        self.assertEqual(self.res["scenNanHits"], 0)
        self.assertEqual(self.res["fleet463NanCount"], 0)
        self.assertLess(self.res["avgFrame463Ms"], 1.2)

    def test_step4_zoom_adaptive_pills_and_zero_overlaps(self) -> None:
        # 1.0x Theater zoom: compact tags, zero pairwise overlaps, clear of top toolbar
        self.assertGreaterEqual(self.res["z1PillCount"], 9)
        self.assertEqual(self.res["z1Overlaps"], 0)
        self.assertTrue(self.res["z1CompactOk"])
        self.assertLessEqual(self.res["z1MaxW"], 135)
        self.assertGreaterEqual(self.res["z1MinY"], 46)
        # 4.5x Detail zoom: full badges expanded, still zero pairwise overlaps
        self.assertGreaterEqual(self.res["z45PillCount"], 9)
        self.assertEqual(self.res["z45Overlaps"], 0)
        self.assertTrue(self.res["z45HasFullDp"])
        self.assertTrue(self.res["z45HasFullJav"])
        self.assertTrue(self.res["z45HasFullCp"])


if __name__ == "__main__":
    unittest.main()
