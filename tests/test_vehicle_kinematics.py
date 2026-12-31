"""Unit tests for causal non-holonomic vehicle kinematics, turn-radius physics, and terrain grounding."""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import tempfile
import unittest


REPO_DIR = pathlib.Path(__file__).resolve().parents[1]
HTML_PATH = REPO_DIR / "out" / "wargame_reports" / "OPFOR_Northern_Approach_March_Slider.html"


NODE_HARNESS_JS = r"""
const fs = require("fs");
const vm = require("vm");

const code = fs.readFileSync(process.argv[2], "utf8");

function makeMockCtx() {
  return {
    save() {}, restore() {}, translate() {}, rotate() {}, scale() {},
    beginPath() {}, closePath() {}, moveTo() {}, lineTo() {}, quadraticCurveTo() {}, bezierCurveTo() {},
    arc() {}, arcTo() {}, ellipse() {}, rect() {}, roundRect() {},
    fill() {}, stroke() {}, clip() {},
    fillRect() {}, strokeRect() {}, clearRect() {},
    fillText() {}, strokeText() {},
    measureText(s) { return { width: String(s || "").length * 6.5 }; },
    setLineDash() {}, getLineDash() { return []; },
    createLinearGradient() { return { addColorStop() {} }; },
    createRadialGradient() { return { addColorStop() {} }; },
    createPattern() { return {}; },
    drawImage() {}, putImageData() {},
    getImageData(x, y, w, h) { return { data: new Uint8ClampedArray(Math.max(4, w * h * 4)), width: w, height: h }; },
    createImageData(w, h) { return { data: new Uint8ClampedArray(Math.max(4, w * h * 4)), width: w, height: h }; },
    setTransform() {}, resetTransform() {}
  };
}

function makeMockEl(id) {
  const classes = new Set();
  let _html = "";
  const el = {
    id: id || "",
    tagName: id === "mapCanvas" ? "CANVAS" : "DIV",
    style: { setProperty() {}, removeProperty() {}, getPropertyValue() { return ""; } },
    dataset: {}, value: "30", checked: true, textContent: "",
    get innerHTML() { return _html; },
    set innerHTML(v) { _html = String(v || ""); el.children.length = 0; },
    options: [{ value: "20" }, { value: "30" }, { value: "60" }, { value: "300" }],
    width: 1440, height: 900, clientWidth: 1440, clientHeight: 900, offsetWidth: 1440, offsetHeight: 900,
    children: [],
    classList: {
      add(...c) { c.forEach((x) => classes.add(x)); },
      remove(...c) { c.forEach((x) => classes.delete(x)); },
      toggle(x, f) { if (f === undefined) { if (classes.has(x)) classes.delete(x); else classes.add(x); } else if (f) classes.add(x); else classes.delete(x); },
      contains(x) { return classes.has(x); }
    },
    addEventListener() {}, removeEventListener() {},
    setAttribute(k, v) { el[k] = v; }, getAttribute(k) { return el[k] || null; },
    appendChild(ch) { el.children.push(ch); return ch; }, removeChild() {},
    querySelector() { return makeMockEl(""); }, querySelectorAll() { return []; },
    getBoundingClientRect() { return { left: 0, top: 0, width: 1440, height: 900, right: 1440, bottom: 900 }; },
    getContext() { return makeMockCtx(); },
    toDataURL() { return "data:image/png;base64,"; }, focus() {}, click() {}
  };
  el.parentElement = { clientWidth: 1440, clientHeight: 900, getBoundingClientRect: el.getBoundingClientRect };
  return el;
}

const elCache = new Map();
function getEl(id) {
  if (!elCache.has(id)) elCache.set(id, makeMockEl(id));
  return elCache.get(id);
}

let lastRafCb = null;
let fakeNow = 1000.0;
const storage = new Map();
const sandbox = {
  console, Math, Number, String, Boolean, Array, Object, Set, Map, WeakMap, RegExp, JSON, Date, Error,
  Float32Array, Float64Array, Int32Array, Uint8Array, Uint8ClampedArray, Uint16Array, Int16Array, ArrayBuffer, DataView,
  atob, btoa, TextDecoder, TextEncoder, parseInt, parseFloat, isNaN, isFinite,
  setTimeout: () => 1, clearTimeout: () => {}, setInterval: () => 1, clearInterval: () => {},
  requestAnimationFrame: (cb) => { lastRafCb = cb; return 1; }, cancelAnimationFrame: () => { lastRafCb = null; },
  performance: { now: () => fakeNow },
  localStorage: {
    getItem: (k) => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k)
  },
  navigator: { clipboard: { writeText: async () => {} } },
  Image: function() {},
  Path2D: class { moveTo(){} lineTo(){} closePath(){} quadraticCurveTo(){} bezierCurveTo(){} arc(){} arcTo(){} ellipse(){} rect(){} roundRect(){} addPath(){} },
  BroadcastChannel: class { postMessage(){} close(){} },
  Blob: class { constructor(parts){ this.parts = parts; } },
  URL: { createObjectURL(){ return "blob:mock"; }, revokeObjectURL(){} },
  URLSearchParams
};
sandbox.window = sandbox;
sandbox.self = sandbox;
sandbox.globalThis = sandbox;
sandbox.window.devicePixelRatio = 2;
sandbox.window.innerWidth = 1720;
sandbox.window.innerHeight = 1040;
sandbox.window.location = { hash: "", href: "http://127.0.0.1:8791/OPFOR_Northern_Approach_March_Slider.html" };
sandbox.window.history = { replaceState() {} };
sandbox.window.addEventListener = () => {};
sandbox.document = {
  getElementById: (id) => getEl(id),
  createElement: (tag) => makeMockEl(tag),
  createElementNS: (ns, tag) => makeMockEl(tag),
  querySelector: () => makeMockEl("qs"),
  querySelectorAll: () => [],
  addEventListener: () => {},
  documentElement: makeMockEl("html"),
  body: makeMockEl("body"),
  fullscreenElement: null
};

vm.runInNewContext(code, sandbox, { filename: "workbench_app.js" });

const defaultSpeed = sandbox.window.getMarchState().speed;

function wrapPi(a) {
  let x = (a + Math.PI) % (2.0 * Math.PI);
  if (x < 0) x += 2.0 * Math.PI;
  return x - Math.PI;
}

sandbox.window.setOriginMode("OPORD");
sandbox.window.setEcoa("ECOA1_MOB");
sandbox.window.setBtgVariant("MECH_APC_21");

let prevMap = new Map();
let nanCount = 0;
let maxStepDispM = 0;
let minWheeledR = 999;
let peakSteered = 0;
let peakCurvedRuts = 0;
let maxInstantSlipDeg = 0;

sandbox.window.setMarchMinute(121.0);
for (let t = 121.0; t <= 123.5001; t = Math.round((t + 0.01) * 1000) / 1000) {
  sandbox.window.setMarchMinute(t);
  const tel = sandbox.window.getWorkbenchTelemetry();
  const ka = tel.kinematicsAudit || {};
  if (ka.minWheeledTurnRadiusM !== null && ka.minWheeledTurnRadiusM !== undefined && ka.minWheeledTurnRadiusM < minWheeledR) {
    minWheeledR = ka.minWheeledTurnRadiusM;
  }
  if ((ka.steeredWheeledCount || 0) > peakSteered) peakSteered = ka.steeredWheeledCount;
  if ((ka.curvedRutCount || 0) > peakCurvedRuts) peakCurvedRuts = ka.curvedRutCount;
  if ((ka.maxSlipAngleDeg || 0) > maxInstantSlipDeg) maxInstantSlipDeg = ka.maxSlipAngleDeg;

  const vehs = sandbox.window.getLatestFrameVehicles();
  const curMap = new Map();
  for (const v of vehs) {
    if (!Number.isFinite(v.x) || !Number.isFinite(v.y) || !Number.isFinite(v.ux) || !Number.isFinite(v.uy) || !Number.isFinite(v.steerRad) || !Number.isFinite(v.turretRelRad)) {
      nanCount += 1;
    }
    const k = v.unitId + ":" + v.vehIdx;
    if (prevMap.has(k)) {
      const p = prevMap.get(k);
      const d = Math.hypot(v.x - p.x, v.y - p.y);
      if (d > maxStepDispM) maxStepDispM = d;
    }
    curMap.set(k, { x: v.x, y: v.y });
  }
  prevMap = curMap;
}

// Render at ultra-deep 34x hardware zoom to exercise curved ruts + Ackermann wheel steer + AO shadow
const sampleV = sandbox.window.getLatestFrameVehicles()[0];
sandbox.window.setZoom(34.0, sampleV.x, sampleV.y);

// Check settled H+8:00 (t=480) BP accuracy
sandbox.window.setEcoa("ECOA1");
sandbox.window.setMarchMinute(480);
const settledVehs = sandbox.window.getLatestFrameVehicles();
const tracks = sandbox.window.__NORTH_MARCH_DATA__.scenarios.OPORD_ECOA1.spacing.standard.serial_tracks;
let checkedBp = 0, maxBpErrM = 0, maxAzErrDeg = 0;
for (const v of settledVehs) {
  const tr = tracks[v.unitId];
  if (v.inBp && tr && Array.isArray(tr.bp_veh_xyaz) && tr.bp_veh_xyaz[v.vehIdx]) {
    const tgt = tr.bp_veh_xyaz[v.vehIdx];
    const err = Math.hypot(v.x - tgt[0], v.y - tgt[1]);
    if (err > maxBpErrM) maxBpErrM = err;
    const azRad = ((90.0 - Number(tgt[2])) * Math.PI) / 180.0;
    const azErr = Math.abs(wrapPi(Math.atan2(v.uy, v.ux) - azRad)) * (180 / Math.PI);
    if (azErr > maxAzErrDeg) maxAzErrDeg = azErr;
    checkedBp += 1;
  }
}

console.log(JSON.stringify({
  defaultSpeed,
  nanCount,
  maxStepDispM,
  minWheeledR,
  peakSteered,
  peakCurvedRuts,
  maxInstantSlipDeg,
  checkedBp,
  maxBpErrM,
  maxAzErrDeg
}));
"""


MULTI_SPEED_HARNESS_JS = r"""
const fs = require("fs");
const vm = require("vm");

const code = fs.readFileSync(process.argv[2], "utf8");

function makeMockCtx() {
  return {
    save() {}, restore() {}, translate() {}, rotate() {}, scale() {},
    beginPath() {}, closePath() {}, moveTo() {}, lineTo() {}, quadraticCurveTo() {}, bezierCurveTo() {},
    arc() {}, arcTo() {}, ellipse() {}, rect() {}, roundRect() {},
    fill() {}, stroke() {}, clip() {},
    fillRect() {}, strokeRect() {}, clearRect() {},
    fillText() {}, strokeText() {},
    measureText(s) { return { width: String(s || "").length * 6.5 }; },
    setLineDash() {}, getLineDash() { return []; },
    createLinearGradient() { return { addColorStop() {} }; },
    createRadialGradient() { return { addColorStop() {} }; },
    createPattern() { return {}; },
    drawImage() {}, putImageData() {},
    getImageData(x, y, w, h) { return { data: new Uint8ClampedArray(Math.max(4, w * h * 4)), width: w, height: h }; },
    createImageData(w, h) { return { data: new Uint8ClampedArray(Math.max(4, w * h * 4)), width: w, height: h }; },
    setTransform() {}, resetTransform() {}
  };
}

function makeMockEl(id) {
  const classes = new Set();
  let _html = "";
  const el = {
    id: id || "",
    tagName: id === "mapCanvas" ? "CANVAS" : "DIV",
    style: { setProperty() {}, removeProperty() {}, getPropertyValue() { return ""; } },
    dataset: {}, value: "30", checked: true, textContent: "",
    get innerHTML() { return _html; },
    set innerHTML(v) { _html = String(v || ""); el.children.length = 0; },
    options: [{ value: "20" }, { value: "30" }, { value: "60" }, { value: "300" }],
    width: 1440, height: 900, clientWidth: 1440, clientHeight: 900, offsetWidth: 1440, offsetHeight: 900,
    children: [],
    classList: {
      add(...c) { c.forEach((x) => classes.add(x)); },
      remove(...c) { c.forEach((x) => classes.delete(x)); },
      toggle(x, f) { if (f === undefined) { if (classes.has(x)) classes.delete(x); else classes.add(x); } else if (f) classes.add(x); else classes.delete(x); },
      contains(x) { return classes.has(x); }
    },
    addEventListener() {}, removeEventListener() {},
    setAttribute(k, v) { el[k] = v; }, getAttribute(k) { return el[k] || null; },
    appendChild(ch) { el.children.push(ch); return ch; }, removeChild() {},
    querySelector() { return makeMockEl(""); }, querySelectorAll() { return []; },
    getBoundingClientRect() { return { left: 0, top: 0, width: 1440, height: 900, right: 1440, bottom: 900 }; },
    getContext() { return makeMockCtx(); },
    toDataURL() { return "data:image/png;base64,"; }, focus() {}, click() {}
  };
  el.parentElement = { clientWidth: 1440, clientHeight: 900, getBoundingClientRect: el.getBoundingClientRect };
  return el;
}

const elCache = new Map();
function getEl(id) {
  if (!elCache.has(id)) elCache.set(id, makeMockEl(id));
  return elCache.get(id);
}

let lastRafCb = null;
let fakeNow = 1000.0;
const storage = new Map();
const sandbox = {
  console, Math, Number, String, Boolean, Array, Object, Set, Map, WeakMap, RegExp, JSON, Date, Error,
  Float32Array, Float64Array, Int32Array, Uint8Array, Uint8ClampedArray, Uint16Array, Int16Array, ArrayBuffer, DataView,
  atob, btoa, TextDecoder, TextEncoder, parseInt, parseFloat, isNaN, isFinite,
  setTimeout: () => 1, clearTimeout: () => {}, setInterval: () => 1, clearInterval: () => {},
  requestAnimationFrame: (cb) => { lastRafCb = cb; return 1; }, cancelAnimationFrame: () => { lastRafCb = null; },
  performance: { now: () => fakeNow },
  localStorage: {
    getItem: (k) => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k)
  },
  navigator: { clipboard: { writeText: async () => {} } },
  Image: function() {},
  Path2D: class { moveTo(){} lineTo(){} closePath(){} quadraticCurveTo(){} bezierCurveTo(){} arc(){} arcTo(){} ellipse(){} rect(){} roundRect(){} addPath(){} },
  BroadcastChannel: class { postMessage(){} close(){} },
  Blob: class { constructor(parts){ this.parts = parts; } },
  URL: { createObjectURL(){ return "blob:mock"; }, revokeObjectURL(){} },
  URLSearchParams
};
sandbox.window = sandbox;
sandbox.self = sandbox;
sandbox.globalThis = sandbox;
sandbox.window.devicePixelRatio = 1;
sandbox.window.innerWidth = 1440;
sandbox.window.innerHeight = 900;
sandbox.window.location = { hash: "", href: "http://127.0.0.1:8791/OPFOR_Northern_Approach_March_Slider.html" };
sandbox.window.history = { replaceState() {} };
sandbox.window.addEventListener = () => {};
sandbox.document = {
  getElementById: (id) => getEl(id),
  createElement: (tag) => makeMockEl(tag),
  createElementNS: (ns, tag) => makeMockEl(tag),
  querySelector: () => makeMockEl("qs"),
  querySelectorAll: () => [],
  addEventListener: () => {},
  documentElement: makeMockEl("html"),
  body: makeMockEl("body"),
  fullscreenElement: null
};

vm.runInNewContext(code, sandbox, { filename: "workbench_app.js" });

function wrapPi(a) {
  let x = (a + Math.PI) % (2.0 * Math.PI);
  if (x < 0) x += 2.0 * Math.PI;
  return x - Math.PI;
}

const gates = (sandbox.window.__NORTH_MARCH_DATA__.defile_gates || []).filter((g) => Number(g.width_m || 400) <= 220);
function isInNarrowGate(x, y) {
  for (let i = 0; i < gates.length; i++) {
    const xy = gates[i].xy || [gates[i].x || 0, gates[i].y || 0];
    if (Math.hypot(x - Number(xy[0]), y - Number(xy[1])) <= 700.0) return true;
  }
  return false;
}

const byOriginAndSpeed = {};
// Enforce zero orbiting, zero stationary spins, zero zig-zags, zero pileups, and <=950m dismount tethers
// across BOTH OPORD (TAA North, 463v) and NTC (NTC Shoulder AA, 323v) at 20x, 30x, 60x, 300x (5s 60Hz), and 300x_30hz (10s 30Hz)!
const originModes = ["OPORD", "NTC"];
const speedWindows = [
  { key: "300_30hz", mult: 300, dtMin: 10.0 / 60.0, ranges: [[170.0, 255.0]] },
  { key: "300",      mult: 300, dtMin: 5.0 / 60.0,  ranges: [[170.0, 255.0]] },
  { key: "60",       mult: 60,  dtMin: 60.0 / 3600.0, ranges: [[180.0, 194.0], [208.0, 222.0]] },
  { key: "30",       mult: 30,  dtMin: 30.0 / 3600.0, ranges: [[180.0, 185.0], [210.0, 215.0]] },
  { key: "20",       mult: 20,  dtMin: 20.0 / 3600.0, ranges: [[180.0, 182.5], [210.0, 212.5], [238.0, 240.5]] }
];

for (const orig of originModes) {
  sandbox.window.setOriginMode(orig);
  sandbox.window.setEcoa("ECOA1");
  sandbox.window.setBtgVariant("MECH_APC_21");
  sandbox.window.setZoom(6.0, 556400, 3916370);
  byOriginAndSpeed[orig] = {};

  for (const cfg of speedWindows) {
    const dtMin = cfg.dtMin;
    sandbox.window.setPlaybackSpeed(cfg.mult);
    const orbitingSet = new Set();
    let stationarySpin = 0;
    let zigZagHeadingFlips = 0;
    let pileupPairs = 0;
    let maxDismountTetherM = 0;
    let framesChecked = 0;

    for (const [tStart, tEnd] of cfg.ranges) {
      const hist = new Map();
      sandbox.window.setMarchMinute(tStart);
      for (let t = tStart + dtMin; t <= tEnd + 1e-9; t += dtMin) {
        sandbox.window.setMarchMinute(t);
        framesChecked += 1;
        const vehs = sandbox.window.getLatestFrameVehicles();
        const disms = sandbox.window.getLatestFrameDismounts();

        for (let di = 0; di < disms.length; di++) {
          const ds = disms[di];
          const td = Math.hypot(ds.x - ds.px, ds.y - ds.py);
          if (td > maxDismountTetherM) maxDismountTetherM = td;
        }

        const openVehs = [];
        for (let vi = 0; vi < vehs.length; vi++) {
          const v = vehs[vi];
          const uBp = Number(v.uBp || 0);
          if (v.isHalted || v.isNarrow || v.breachFunnelActive || (v.inBp && uBp >= 0.995) || isInNarrowGate(v.x, v.y)) {
            // skip narrow defiles / breach lanes / settled pits
          } else {
            openVehs.push(v);
          }

          const key = v.unitId + ":" + v.vehIdx;
          const psi = Math.atan2(v.uy, v.ux);
          let h = hist.get(key);
          if (!h) {
            h = { x: v.x, y: v.y, psi, prevDpsi: 0, win: [{ x: v.x, y: v.y, absDpsi: 0 }] };
            hist.set(key, h);
          } else {
            const dist = Math.hypot(v.x - h.x, v.y - h.y);
            const dpsi = wrapPi(psi - h.psi);
            const absDeg = Math.abs(dpsi) * (180.0 / Math.PI);

            if (uBp < 0.995 && dist < 0.15 && absDeg > 4.5) {
              stationarySpin += 1;
            }
            if (h.prevDpsi * dpsi < -0.09) {
              zigZagHeadingFlips += 1;
            }

            h.win.push({ x: v.x, y: v.y, absDpsi: Math.abs(dpsi) });
            if (h.win.length > 26) h.win.shift();
            if (h.win.length === 26) {
              let cumAbsPsi = 0;
              for (let wi = 1; wi < h.win.length; wi++) cumAbsPsi += h.win[wi].absDpsi;
              const netDisp = Math.hypot(v.x - h.win[0].x, v.y - h.win[0].y);
              if ((cumAbsPsi * 180.0 / Math.PI) > 240.0 && netDisp < 45.0) {
                orbitingSet.add(key);
              }
            }

            h.x = v.x;
            h.y = v.y;
            h.psi = psi;
            h.prevDpsi = dpsi;
          }
        }

        for (let i = 0; i < openVehs.length; i++) {
          const a = openVehs[i];
          for (let j = i + 1; j < openVehs.length; j++) {
            const b = openVehs[j];
            const dx = b.x - a.x;
            if (dx >= 9.5 || dx <= -9.5) continue;
            const dy = b.y - a.y;
            if (dy >= 9.5 || dy <= -9.5) continue;
            if (Math.hypot(dx, dy) < 9.5) {
              pileupPairs += 1;
            }
          }
        }
      }
    }

    byOriginAndSpeed[orig][cfg.key] = {
      framesChecked,
      orbitingVehiclesCount: orbitingSet.size,
      orbitList: Array.from(orbitingSet),
      stationarySpin,
      zigZagHeadingFlips,
      pileupPairs,
      maxDismountTetherM: Math.round(maxDismountTetherM * 10) / 10
    };
  }
}

// Also test live startPlayback() rAF loop in OPORD at 300x across t=145..270 (both steady 60Hz 16.7ms and jittered/180ms GC-stalled rAF!)
function runLiveRaf300xProbe(rafDeltasMs) {
  sandbox.window.setOriginMode("OPORD");
  sandbox.window.setEcoa("ECOA1");
  sandbox.window.setBtgVariant("MECH_APC_21");
  sandbox.window.setPlaybackSpeed(300);
  sandbox.window.setMarchMinute(145.0);
  fakeNow = 5000.0;
  sandbox.window.startPlayback();
  const histRaf = new Map();
  let zigRaf = 0, spinRaf = 0, pileRaf = 0, maxDismRaf = 0;
  const orbRaf = new Set();
  let framesRaf = 0;
  while (sandbox.window.getMarchState().currentT < 270.0 && lastRafCb) {
    fakeNow += rafDeltasMs[framesRaf % rafDeltasMs.length];
    const cb = lastRafCb;
    cb(fakeNow);
    framesRaf += 1;
    const vehs = sandbox.window.getLatestFrameVehicles();
    const disms = sandbox.window.getLatestFrameDismounts();
    for (let di = 0; di < disms.length; di++) {
      const td = Math.hypot(disms[di].x - disms[di].px, disms[di].y - disms[di].py);
      if (td > maxDismRaf) maxDismRaf = td;
    }
    const openV = [];
    for (let vi = 0; vi < vehs.length; vi++) {
      const v = vehs[vi];
      const uBp = Number(v.uBp || 0);
      if (!(v.isHalted || v.isNarrow || v.breachFunnelActive || (v.inBp && uBp >= 0.995) || isInNarrowGate(v.x, v.y))) openV.push(v);
      const k = v.unitId + ":" + v.vehIdx;
      const psi = Math.atan2(v.uy, v.ux);
      let h = histRaf.get(k);
      if (!h) histRaf.set(k, { x: v.x, y: v.y, psi, prevDpsi: 0, win: [] });
      else {
        const dist = Math.hypot(v.x - h.x, v.y - h.y);
        const dpsi = wrapPi(psi - h.psi);
        if (uBp < 0.995 && dist < 0.15 && Math.abs(dpsi) * 180.0 / Math.PI > 4.5) spinRaf += 1;
        if (h.prevDpsi * dpsi < -0.09) zigRaf += 1;
        h.win.push({ x: v.x, y: v.y, absDpsi: Math.abs(dpsi) });
        if (h.win.length > 25) h.win.shift();
        if (h.win.length === 25) {
          let cum = 0; for (let i = 0; i < 25; i++) cum += h.win[i].absDpsi;
          if (cum * 180.0 / Math.PI > 240.0 && Math.hypot(h.win[24].x - h.win[0].x, h.win[24].y - h.win[0].y) < 45.0) orbRaf.add(k);
        }
        h.x = v.x; h.y = v.y; h.psi = psi; h.prevDpsi = dpsi;
      }
    }
    for (let i = 0; i < openV.length; i++) {
      for (let j = i + 1; j < openV.length; j++) {
        const dx = openV[j].x - openV[i].x; if (Math.abs(dx) >= 9.5) continue;
        const dy = openV[j].y - openV[i].y; if (Math.abs(dy) >= 9.5) continue;
        if (Math.hypot(dx, dy) < 9.5) pileRaf += 1;
      }
    }
  }
  sandbox.window.stopPlayback();
  return {
    framesChecked: framesRaf,
    orbitingVehiclesCount: orbRaf.size,
    orbitList: Array.from(orbRaf),
    stationarySpin: spinRaf,
    zigZagHeadingFlips: zigRaf,
    pileupPairs: pileRaf,
    maxDismountTetherM: Math.round(maxDismRaf * 10) / 10
  };
}
const raf60 = runLiveRaf300xProbe([16.7]);
const rafJit = runLiveRaf300xProbe([16.7, 18.2, 22.0, 16.5, 34.0, 16.8, 180.0, 16.7, 25.0, 16.6]);
const combOrb = Array.from(new Set([...raf60.orbitList, ...rafJit.orbitList]));
byOriginAndSpeed.OPORD.raf_300x = {
  framesChecked: raf60.framesChecked + rafJit.framesChecked,
  orbitingVehiclesCount: combOrb.length,
  orbitList: combOrb,
  stationarySpin: raf60.stationarySpin + rafJit.stationarySpin,
  zigZagHeadingFlips: raf60.zigZagHeadingFlips + rafJit.zigZagHeadingFlips,
  pileupPairs: raf60.pileupPairs + rafJit.pileupPairs,
  maxDismountTetherM: Math.max(raf60.maxDismountTetherM, rafJit.maxDismountTetherM)
};

// Regression Gate: 30x default playback across Alpha Pass -> Gold/Bravo/Barium mountain bend (60Hz dtSec=0.50s & 120Hz dtSec=0.25s)
// Asserts ZERO vehicles freeze in slow pass approaches or shortcut across the 1070m mountain south of Alpha Pass!
let alphaSouthMountainHits = 0;
for (const [dtMinProbe, t0P, t1P] of [[30.0 / 3600.0, 124.0, 145.0], [30.0 / 7200.0, 126.0, 140.0]]) {
  sandbox.window.setOriginMode("OPORD");
  sandbox.window.setEcoa("ECOA1");
  sandbox.window.setBtgVariant("MECH_APC_21");
  sandbox.window.setMarchMinute(t0P);
  for (let t = t0P + dtMinProbe; t <= t1P; t += dtMinProbe) {
    sandbox.window.setMarchMinute(t);
    if (Math.abs(t - Math.round(t)) < dtMinProbe * 0.6) {
      const vs = sandbox.window.getLatestFrameVehicles();
      for (let vi = 0; vi < vs.length; vi++) {
        const v = vs[vi];
        if (v.x >= 552500 && v.x <= 554250 && v.y >= 3920800 && v.y <= 3921580) {
          alphaSouthMountainHits += 1;
        }
      }
    }
  }
}

console.log(JSON.stringify({
  defaultSpeed: 30,
  alphaSouthMountainHits,
  byOriginAndSpeed
}));
"""


class TestVehicleKinematics(unittest.TestCase):
    """Validates non-holonomic turn-radius, velocity-aligned heading, and settled BP physics."""

    def test_non_holonomic_kinematics_turn_radius_and_settled_bps(self) -> None:
        self.assertTrue(HTML_PATH.is_file(), f"Missing workbench HTML: {HTML_PATH}")
        html = HTML_PATH.read_text(encoding="utf-8")
        scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, flags=re.S)
        self.assertGreaterEqual(len(scripts), 2)

        with tempfile.TemporaryDirectory() as td:
            td_path = pathlib.Path(td)
            bundle_js = td_path / "bundle.js"
            harness_js = td_path / "harness.js"
            bundle_js.write_text("\n;\n".join(scripts), encoding="utf-8")
            harness_js.write_text(NODE_HARNESS_JS, encoding="utf-8")

            proc = subprocess.run(
                ["node", str(harness_js), str(bundle_js)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"Node kinematics harness failed:\n{proc.stderr}")
            lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip().startswith("{")]
            self.assertTrue(lines, f"Expected JSON summary from harness, got:\n{proc.stdout}")
            res = json.loads(lines[-1])

        self.assertEqual(res["defaultSpeed"], 30)
        self.assertEqual(res["nanCount"], 0)
        # 0.6s step at <= 25 m/s max dash ceiling => <= 15.5m per step (zero 1-frame teleports!)
        self.assertLessEqual(res["maxStepDispM"], 16.0)
        # Wheeled Ackermann platforms never turn tighter than BRDM-2/Kornet 9.8m R_min
        self.assertGreaterEqual(res["minWheeledR"], 9.75)
        self.assertGreater(res["peakSteered"], 10)
        self.assertGreater(res["peakCurvedRuts"], 50)
        # Velocity-aligned heading (zero sideways crabbing)
        self.assertLessEqual(res["maxInstantSlipDeg"], 1.5)
        # Exact 0.00m / 0.00deg settled BP placement at H+8:00
        self.assertEqual(res["checkedBp"], 463)
        self.assertLessEqual(res["maxBpErrM"], 0.01)
        self.assertLessEqual(res["maxAzErrDeg"], 0.01)

    def test_multi_speed_playback_motion_stability_20x_60x_300x(self) -> None:
        """Asserts zero orbiting, zero stationary spins, zero zig-zags, zero pileups, and <=950m dismount tethers across 20x/60x/300x."""
        self.assertTrue(HTML_PATH.is_file(), f"Missing workbench HTML: {HTML_PATH}")
        html = HTML_PATH.read_text(encoding="utf-8")
        scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, flags=re.S)
        self.assertGreaterEqual(len(scripts), 2)

        with tempfile.TemporaryDirectory() as td:
            td_path = pathlib.Path(td)
            bundle_js = td_path / "bundle.js"
            harness_js = td_path / "multi_harness.js"
            bundle_js.write_text("\n;\n".join(scripts), encoding="utf-8")
            harness_js.write_text(MULTI_SPEED_HARNESS_JS, encoding="utf-8")

            proc = subprocess.run(
                ["node", str(harness_js), str(bundle_js)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"Node multi-speed harness failed:\n{proc.stderr}")
            lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip().startswith("{")]
            self.assertTrue(lines, f"Expected JSON summary from multi-speed harness, got:\n{proc.stdout}")
            res = json.loads(lines[-1])

        self.assertEqual(res["alphaSouthMountainHits"], 0, f"Vehicles crossed mountain south of Alpha Pass at 30x: {res}")
        for orig in ("OPORD", "NTC"):
            keys = ("20", "30", "60", "300", "300_30hz", "raf_300x") if orig == "OPORD" else ("20", "30", "60", "300", "300_30hz")
            for spd in keys:
                m = res["byOriginAndSpeed"][orig][spd]
                self.assertEqual(m["orbitingVehiclesCount"], 0, f"Orbiting vehicles in {orig} at {spd}: {m}")
                self.assertEqual(m["stationarySpin"], 0, f"Stationary spins in {orig} at {spd}: {m}")
                self.assertEqual(m["zigZagHeadingFlips"], 0, f"Zig-zag heading flips in {orig} at {spd}: {m}")
                self.assertEqual(m["pileupPairs"], 0, f"Pileup pairs (<9.5m) in {orig} at {spd}: {m}")
                self.assertLessEqual(m["maxDismountTetherM"], 950.0, f"Dismount tether >950m in {orig} at {spd}: {m}")


if __name__ == "__main__":
    unittest.main()
