"""Unit tests for Sprint v24 Step 3 Workbench Extension (ext_step3_isv_s2_edge.py).

Executes get_step3_isv_s2_edge_js() directly inside Node.js against realistic
Fort Irwin synthetic DEM ridges/wadis and validates all 14 Step-3 mechanisms
(#011, #012, #015, #025, #043, #046, #051, #053, #062, #073, #081, #082, #093, #094).
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest

from ipb_compiler.layer7_workbench.ext_step3_isv_s2_edge import get_step3_isv_s2_edge_js


def _run_node_harness(js_body: str) -> dict:
    """Run Step 3 factory + test harness inside node and return parsed JSON output."""
    module_js = get_step3_isv_s2_edge_js()
    full_script = f"""
const window = {{}};
{module_js}

// Build realistic 60x60 synthetic 100m DEM (6km x 6km centered on Razish/Tiefort)
// Includes:
//   - Flat central valley around x=545000..547500 (elev 720m)
//   - Rocky ridge along x=542000..544000 peaking at 1120m w/ 20-24 deg rocky benches & prominent ATGM crag spur
//   - Incised dry wadi (>4m deep concavity, surfIdx=3) running north-south along x=545800
//   - Eastern mountain barrier ridge at x=549000..550000 (elev 1280m) that blocks SHORAD & optical LOS
function buildSyntheticContext() {{
  const nx = 80, ny = 80, cellM = 100;
  const xmin = 536000, xmax = 543900 + 8100; // 536000..552000 (step 200m)
  const ymin = 3900000, ymax = 3916000;
  const dx = (xmax - xmin) / (nx - 1);
  const dy = (ymax - ymin) / (ny - 1);
  const elev = new Float32Array(nx * ny);
  const slope = new Float32Array(nx * ny);
  const surf = new Uint8Array(nx * ny);
  const distMsrM = new Uint16Array(nx * ny);

  for (let iy = 0; iy < ny; iy++) {{
    const wy = ymax - iy * dy;
    for (let ix = 0; ix < nx; ix++) {{
      const wx = xmin + ix * dx;
      const idx = iy * nx + ix;
      let z = 720.0;
      let sIdx = 1; // Desert Pavement
      let slp = 3.0;

      // 1. Western rocky ridge with 20-24 deg ISV benches & prominent ATGM crag spur near (543800, 3908400), <=600m from MSR (544400)
      const dWestRidge = Math.abs(wx - 542000);
      if (dWestRidge < 1200) {{
        const profile = Math.cos((dWestRidge / 1200) * Math.PI * 0.5);
        z += 220.0 * profile;
        slp = dWestRidge > 250 && dWestRidge < 950 ? 21.5 : 14.0;
        sIdx = 4; // Boulder / Talus
      }}
      // Prominent ATGM boulder spur peak overlooking open central corridor (600m west of MSR)
      const dSpur = Math.hypot(wx - 543800, wy - 3908400);
      if (dSpur < 420) {{
        z += 75.0 * (1.0 - dSpur / 420);
        slp = 19.5;
        sIdx = 4;
      }}

      // 2. Incised desert wash / wadi running along x = 545600
      const dWadi = Math.abs(wx - 545600);
      if (dWadi < 260) {{
        z -= 5.0 * (1.0 - dWadi / 260);
        slp = 6.5;
        sIdx = 3; // Incised Wadi (>1.2m)
      }}

      // 3. Tall eastern mountain barrier ridge at x = 549200 (blocks optical & 100m AGL SHORAD LOS!)
      const dEastWall = Math.abs(wx - 549200);
      if (dEastWall < 900) {{
        z += 560.0 * Math.cos((dEastWall / 900) * Math.PI * 0.5);
        slp = 24.0;
        sIdx = 4;
      }}

      elev[idx] = z;
      slope[idx] = slp;
      surf[idx] = sIdx;
      // MSR runs down central valley x = 544400
      distMsrM[idx] = Math.min(25000, Math.round(Math.abs(wx - 544400)));
    }}
  }}

  const TG = {{ nx, ny, cellM, xmin, ymin, xmax, ymax, elev, slope, surf, distMsrM, labels: ["Playa", "Pavement", "Wash", "Wadi", "Boulder", "Cliff", "MSR"], dustFactor: [1, 0.2, 0.8, 0.4, 0.14, 0.08, 0.58] }};

  function sampleTerrain(ux, uy) {{
    const fx = ((ux - TG.xmin) / (TG.xmax - TG.xmin)) * (TG.nx - 1);
    const fy = ((TG.ymax - uy) / (TG.ymax - TG.ymin)) * (TG.ny - 1);
    if (fx < 0 || fx > TG.nx - 1 || fy < 0 || fy > TG.ny - 1) {{
      return {{ elevM: 720, slopeDeg: 3, surfIdx: 1, surfLabel: "Outside", distMsrM: 2500, valid: false }};
    }}
    const ix0 = Math.floor(fx), iy0 = Math.floor(fy);
    const ix1 = Math.min(TG.nx - 1, ix0 + 1), iy1 = Math.min(TG.ny - 1, iy0 + 1);
    const tx = fx - ix0, ty = fy - iy0, itx = 1 - tx, ity = 1 - ty;
    const i00 = iy0 * TG.nx + ix0, i10 = iy0 * TG.nx + ix1;
    const i01 = iy1 * TG.nx + ix0, i11 = iy1 * TG.nx + ix1;
    const elevM = (TG.elev[i00] * itx + TG.elev[i10] * tx) * ity + (TG.elev[i01] * itx + TG.elev[i11] * tx) * ty;
    const slopeDeg = Math.round(((TG.slope[i00] * itx + TG.slope[i10] * tx) * ity + (TG.slope[i01] * itx + TG.slope[i11] * tx) * ty) * 10) / 10;
    const nIdx = Math.round(fy) * TG.nx + Math.round(fx);
    return {{ elevM, slopeDeg, surfIdx: TG.surf[nIdx], surfLabel: TG.labels[TG.surf[nIdx]], distMsrM: TG.distMsrM[nIdx], valid: true }};
  }}

  function checkDemLos(x0, y0, x1, y1, hObs = 4.0, hTgt = 2.5, stepM = 100) {{
    const d = Math.hypot(x1 - x0, y1 - y0);
    const t0 = sampleTerrain(x0, y0), t1 = sampleTerrain(x1, y1);
    if (d < 160) return {{ clear: true, blockDistKm: null, distKm: d / 1000, elev0: t0.elevM, elev1: t1.elevM }};
    const z0 = t0.elevM + hObs, z1 = t1.elevM + hTgt;
    const steps = Math.max(4, Math.ceil(d / stepM));
    for (let i = 1; i < steps; i++) {{
      const f = i / steps;
      const dh = d * f;
      if (dh < 160) continue;
      const sx = x0 + (x1 - x0) * f, sy = y0 + (y1 - y0) * f;
      const rayZ = z0 + (z1 - z0) * f;
      const tz = sampleTerrain(sx, sy).elevM;
      if (tz > rayZ + 0.6) return {{ clear: false, blockDistKm: dh / 1000, distKm: d / 1000, elev0: t0.elevM, elev1: t1.elevM }};
    }}
    return {{ clear: true, blockDistKm: null, distKm: d / 1000, elev0: t0.elevM, elev1: t1.elevM }};
  }}

  const state = {{
    currentT: 240,
    ecoa: "ECOA1",
    spacingMode: "standard",
    btgVariant: "MECH_APC_21",
    killEw21: false,
    bdaEch1: 100,
    bdaEch2: 100,
    blueSentinelsOn: true,
    opPins: [],
    fascamDrops: [],
    fogOfWarOn: false,
    isvEdgeOn: false,
    arrivalIsochronesOn: false
  }};

  const AXES = {{
    OPORD_AXIS_ALPHA_CENTRAL: {{
      length_km: 14.0,
      pts_sxy: [
        [0, 544400, 3915000],
        [4, 544400, 3911000],
        [8, 544400, 3907000],
        [14, 544400, 3901000]
      ]
    }}
  }};

  // 301 steps from -120..480 (dt=2)
  const sHead = [];
  for (let i = 0; i <= 300; i++) {{
    const tm = -120 + i * 2;
    sHead.push(tm < 0 ? 0.0 : Math.min(13.5, (tm / 360) * 13.5));
  }}

  const SCENARIOS = {{
    OPORD_ECOA1: {{
      c2_sensor_network: {{
        nodes: [
          {{ id: "BDE_MAIN_TOC_IFC", xy: [547200, 3908500] }},
          {{ id: "BDE_FWD_CP", xy: [545400, 3909600] }},
          {{ id: "ZOOPARK_1M_CBR", xy: [546800, 3910400] }},
          {{ id: "ORLAN_GCS_LEER3", xy: [546500, 3907800] }},
          {{ id: "SA19_SHORAD_S19P3", xy: [550800, 3908500] }}
        ]
      }},
      defense_graphics: {{
        posture: "AREA",
        obstacles: [
          {{ id: "OBS_1", kind: "MINE_BELT", label: "TM-62M BELT", pts_xy: [[543800, 3907500], [546200, 3907500]] }},
          {{ id: "OBS_MASKED", kind: "MINE_BELT", label: "MASKED BELT", pts_xy: [[550600, 3904000], [551400, 3904000]] }}
        ]
      }},
      spacing: {{
        standard: {{
          serial_tracks: {{
            S05: {{ axis_id: "OPORD_AXIS_ALPHA_CENTRAL", launch_min: 0, s_head_by_t: sHead }}
          }}
        }}
      }}
    }},
    OPORD_ECOA1_INT: {{
      c2_sensor_network: {{ nodes: [{{ id: "BDE_FWD_CP", xy: [545400, 3909600] }}] }},
      defense_graphics: {{ posture: "INTEGRATED_ATK", obstacles: [] }},
      spacing: {{ standard: {{ serial_tracks: {{ S05: {{ axis_id: "OPORD_AXIS_ALPHA_CENTRAL", launch_min: 0, s_head_by_t: sHead }} }} }} }}
    }}
  }};

  const DATA = {{
    meta: {{ dt_min: 2, t_min_range: [-120, 480] }},
    c2_sensor_network_meta: {{
      blue_sentinel_benches: [
        {{ id: "BLUE_SENTINEL_PIONEER", label: "Pioneer / Drinkwater S Rim", short: "Sentinel NW", xy: [538200, 3911500], orlan10_detect_km: 30, low_alt_detect_km: 15 }},
        {{ id: "BLUE_SENTINEL_LANGFORD", label: "Langford / RUBA N Shoulder", short: "Sentinel S", xy: [543000, 3901500], orlan10_detect_km: 30, low_alt_detect_km: 15 }}
      ]
    }}
  }};

  const ctx = {{
    DATA, INTEL: {{ btg_variants: {{ MECH_APC_21: {{ speed_mult: 1.0 }} }} }},
    TG, AXES, SCENARIOS, RED_PAAS: [],
    MIN_T: -120, MAX_T: 480, XMIN: xmin, XMAX: xmax, YMIN: ymin, YMAX: ymax,
    state, cam: {{ zoom: 2.5, cx: 544000, cy: 3908000 }},
    sampleTerrain, checkDemLos,
    pxPerM: () => 0.04,
    worldToScreen: (x, y) => [(x - xmin) * 0.04, (ymax - y) * 0.04],
    currentScenarioKey: () => state.ecoa === "ECOA1_INT" ? "OPORD_ECOA1_INT" : "OPORD_ECOA1",
    renderAll: () => {{}}, renderFrame: () => {{}}, showToast: () => {{}}
  }};
  return ctx;
}}

function makeMockCanvas2D() {{
  const stats = {{ calls: 0, strokes: 0, fills: 0, texts: 0, nanArgs: [] }};
  const checkArgs = (name, args) => {{
    stats.calls += 1;
    for (let i = 0; i < args.length; i++) {{
      if (typeof args[i] === "number" && !Number.isFinite(args[i])) {{
        stats.nanArgs.push(`${{name}}[${{i}}]=${{args[i]}}`);
      }}
    }}
  }};
  const c = {{
    globalAlpha: 1, strokeStyle: "", fillStyle: "", lineWidth: 1, font: "", textAlign: "left",
    save() {{ stats.calls += 1; }},
    restore() {{ stats.calls += 1; }},
    translate(x, y) {{ checkArgs("translate", [x, y]); }},
    rotate(a) {{ checkArgs("rotate", [a]); }},
    beginPath() {{ stats.calls += 1; }},
    closePath() {{ stats.calls += 1; }},
    moveTo(x, y) {{ checkArgs("moveTo", [x, y]); }},
    lineTo(x, y) {{ checkArgs("lineTo", [x, y]); }},
    rect(x, y, w, h) {{ checkArgs("rect", [x, y, w, h]); }},
    fillRect(x, y, w, h) {{ checkArgs("fillRect", [x, y, w, h]); stats.fills += 1; }},
    strokeRect(x, y, w, h) {{ checkArgs("strokeRect", [x, y, w, h]); stats.strokes += 1; }},
    arc(x, y, r, s, e) {{ checkArgs("arc", [x, y, r, s, e]); }},
    ellipse(x, y, rx, ry, rot, s, e) {{ checkArgs("ellipse", [x, y, rx, ry, rot, s, e]); }},
    setLineDash() {{ stats.calls += 1; }},
    stroke() {{ stats.strokes += 1; }},
    fill() {{ stats.fills += 1; }},
    fillText(txt, x, y) {{ checkArgs("fillText", [x, y]); stats.texts += 1; }},
    drawImage() {{ stats.calls += 1; }}
  }};
  return {{ c, stats }};
}}

{js_body}
"""
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as tf:
        tf.write(full_script)
        tmp_path = tf.name
    try:
        res = subprocess.run(["node", tmp_path], capture_output=True, text=True, timeout=30)
        if res.returncode != 0:
            raise AssertionError(f"Node harness failed (rc={res.returncode}):\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}")
        return json.loads(res.stdout.strip())
    finally:
        os.unlink(tmp_path)


class TestStep3IsvS2Edge(unittest.TestCase):
    def test_js_syntax_node_check_and_zero_cdn(self) -> None:
        js = get_step3_isv_s2_edge_js()
        self.assertIn("window.__createStep3IsvS2Edge", js)
        self.assertNotIn("http://", js)
        self.assertNotIn("https://", js)
        self.assertNotIn('preserveAspectRatio="none"', js)
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as tf:
            tf.write(js)
            tmp_path = tf.name
        try:
            res = subprocess.run(["node", "--check", tmp_path], capture_output=True, text=True, timeout=15)
            self.assertEqual(res.returncode, 0, msg=f"node --check failed: {res.stderr}")
        finally:
            os.unlink(tmp_path)

    def test_isv_terrain_advantage_benches_wadis_and_atgm_crags(self) -> None:
        out = _run_node_harness("""
const ctx = buildSyntheticContext();
const api = window.__createStep3IsvS2Edge(ctx);
const t0 = performance.now();
const adv1 = api.computeIsvTerrainAdvantage();
const coldMs = performance.now() - t0;
const t1 = performance.now();
const adv2 = api.computeIsvTerrainAdvantage();
const cachedMs = performance.now() - t1;
console.log(JSON.stringify({
  computed: adv1.computed,
  sameRef: adv1 === adv2,
  benchCellCount: adv1.benchCellCount,
  benchAreaKm2: adv1.benchAreaKm2,
  wadiCellCount: adv1.wadiCellCount,
  wadiPathCount: adv1.wadiPaths.length,
  atgmPerchCount: adv1.atgmPerches.length,
  topPerch: adv1.atgmPerches[0] || null,
  coldMs, cachedMs
}));
""")
        self.assertTrue(out["computed"])
        self.assertTrue(out["sameRef"])
        self.assertGreater(out["benchCellCount"], 50)
        self.assertGreater(out["benchAreaKm2"], 0.5)
        self.assertGreater(out["wadiCellCount"], 20)
        self.assertGreaterEqual(out["wadiPathCount"], 1)
        self.assertGreaterEqual(out["atgmPerchCount"], 1)
        self.assertGreaterEqual(out["topPerch"]["maxLosKm"], 3.5)
        self.assertLessEqual(out["topPerch"]["distMsrM"], 750)
        self.assertLess(out["cachedMs"], 1.0)

    def test_mojave_solar_glare_and_thermal_crossover(self) -> None:
        out = _run_node_harness("""
const ctx = buildSyntheticContext();
const api = window.__createStep3IsvS2Edge(ctx);
console.log(JSON.stringify({
  preBmnt: api.evaluateEnvironmentOptics(-30),
  dawnGlare: api.evaluateEnvironmentOptics(55),
  overlap: api.evaluateEnvironmentOptics(80),
  crossover: api.evaluateEnvironmentOptics(105),
  midday: api.evaluateEnvironmentOptics(240),
  dirEast: api.directionalEoMult(55, 82),
  dirWest: api.directionalEoMult(55, 265)
}));
""")
        self.assertLess(out["preBmnt"]["eoMult"], 0.5)
        self.assertGreater(out["preBmnt"]["flirMult"], 1.0)
        self.assertEqual(out["dawnGlare"]["eoMult"], 0.68)
        self.assertTrue(out["dawnGlare"]["eastGlareActive"])
        self.assertEqual(out["overlap"]["eoMult"], 0.68)
        self.assertEqual(out["overlap"]["flirMult"], 0.74)
        self.assertEqual(out["crossover"]["flirMult"], 0.74)
        self.assertTrue(out["crossover"]["thermalCrossoverActive"])
        self.assertEqual(out["midday"]["eoMult"], 1.0)
        self.assertEqual(out["dirEast"], 0.68)
        self.assertGreater(out["dirWest"], out["dirEast"])

    def test_tls_bct_df_triangulation_1team_vs_2_3team_and_collinear(self) -> None:
        out = _run_node_harness("""
const ctx = buildSyntheticContext();
const api = window.__createStep3IsvS2Edge(ctx);

// Single emitter in open central valley at (546500, 3908500)
const em = [{ id: "ORLAN_GCS_LEER3", name: "Orlan GCS", unitId: "S20", band: "UHF", x: 546500, y: 3908500, isAirborne: false, mastM: 9, rfState: "EMITTING_SUSTAINED", emitting: true, windowTag: "UPLINK" }];

// 1 team only on forward crest -> MUST be LOB_ONLY (no targetable grid)
const oneTeam = [{ id: "TLS_1", short: "TLS-1", x: 542400, y: 3904500, active: true, radioRangeM: 28000 }];
const r1 = api.evaluateTlsDfTriangulation(240, {}, { teams: oneTeam, emitters: em });

// 2 well-spaced teams on forward ridge (~8 km apart, wide cut angle) -> TARGETABLE_CROSS_FIX (CEP <= 180m)
const twoTeams = [
  { id: "TLS_1", short: "TLS-1", x: 542400, y: 3904500, active: true, radioRangeM: 28000 },
  { id: "TLS_2", short: "TLS-2", x: 542400, y: 3912500, active: true, radioRangeM: 28000 }
];
const r2 = api.evaluateTlsDfTriangulation(240, {}, { teams: twoTeams, emitters: em });

// 3 teams -> tighter or equal CEP
const threeTeams = [
  ...twoTeams,
  { id: "TLS_3", short: "TLS-3", x: 543800, y: 3908400, active: true, radioRangeM: 28000 }
];
const r3 = api.evaluateTlsDfTriangulation(240, {}, { teams: threeTeams, emitters: em });

// 2 collinear teams along same bearing (cutAngle < 22 deg) -> POOR_GEOMETRY_LOB
const collinear = [
  { id: "TLS_A", short: "TLS-A", x: 544200, y: 3908500, active: true, radioRangeM: 28000 },
  { id: "TLS_B", short: "TLS-B", x: 542400, y: 3908500, active: true, radioRangeM: 28000 }
];
const rCol = api.evaluateTlsDfTriangulation(240, {}, { teams: collinear, emitters: em });

// Test 1-click preset & EW kill suppression
const deployed = api.deployMfrcTlsPreset({ silent: true });
const dutyNominal = api.evaluateEmitterDutyCycles(250, "OPORD_ECOA1", {});
ctx.state.killEw21 = true;
const dutyEwKilled = api.evaluateEmitterDutyCycles(250, "OPORD_ECOA1", {});

console.log(JSON.stringify({
  f1: r1.fixes[0],
  f2: r2.fixes[0],
  f3: r3.fixes[0],
  fCol: rCol.fixes[0],
  deployedCount: deployed.length,
  nominalOrlanEmit: dutyNominal.find(e => e.id === "ORLAN_GCS_LEER3").emitting,
  killedOrlanEmit: dutyEwKilled.find(e => e.id === "ORLAN_GCS_LEER3").emitting
}));
""")
        self.assertEqual(out["f1"]["fixStatus"], "LOB_ONLY")
        self.assertFalse(out["f1"]["targetable"])
        self.assertIsNone(out["f1"]["cepM"])

        self.assertEqual(out["f2"]["fixStatus"], "TARGETABLE_CROSS_FIX")
        self.assertTrue(out["f2"]["targetable"])
        self.assertGreaterEqual(out["f2"]["cutAngleDeg"], 22.0)
        self.assertLessEqual(out["f2"]["cepM"], 180)
        self.assertLess(out["f2"]["fixErrorM"], 250)

        self.assertEqual(out["f3"]["fixStatus"], "TARGETABLE_CROSS_FIX")
        self.assertTrue(out["f3"]["targetable"])
        self.assertLessEqual(out["f3"]["cepM"], out["f2"]["cepM"])

        self.assertEqual(out["fCol"]["fixStatus"], "POOR_GEOMETRY_LOB")
        self.assertFalse(out["fCol"]["targetable"])

        self.assertEqual(out["deployedCount"], 3)
        self.assertTrue(out["nominalOrlanEmit"])
        self.assertFalse(out["killedOrlanEmit"])

    def test_sentinel_blink_scheduler_and_continuous_warning(self) -> None:
        out = _run_node_harness("""
const ctx = buildSyntheticContext();
const api = window.__createStep3IsvS2Edge(ctx);
const b0 = api.evaluateSentinelBlinkState(0);
const b15 = api.evaluateSentinelBlinkState(15);
const b30 = api.evaluateSentinelBlinkState(30);
const bContNom = api.evaluateSentinelBlinkState(60, { continuousMode: true, continuousOnMin: 25 });
ctx.state.killEw21 = true;
const bContEw = api.evaluateSentinelBlinkState(60, { continuousMode: true, continuousOnMin: 25 });
console.log(JSON.stringify({ b0, b15, b30, bContNom, bContEw }));
""")
        # Alternating 15-min slots: exactly 1 radiating, 0 warnings
        self.assertEqual(sum(1 for s in out["b0"]["sentinels"] if s["radiating"]), 1)
        self.assertEqual(sum(1 for s in out["b15"]["sentinels"] if s["radiating"]), 1)
        self.assertNotEqual(out["b0"]["activeIdx"], out["b15"]["activeIdx"])
        self.assertEqual(out["b0"]["activeIdx"], out["b30"]["activeIdx"])
        self.assertFalse(out["b0"]["anyWarning"])
        self.assertFalse(out["b15"]["anyWarning"])

        # Continuous >20m triggers counterfire warning; EW kill stretches BM-21 ETA 3.5 -> 11.5 min
        self.assertTrue(out["bContNom"]["anyWarning"])
        self.assertEqual(out["bContNom"]["sentinels"][0]["bm21EtaMin"], 3.5)
        self.assertEqual(out["bContEw"]["sentinels"][0]["bm21EtaMin"], 11.5)

    def test_suas_corridors_seams_and_1e_culmination(self) -> None:
        out = _run_node_harness("""
const ctx = buildSyntheticContext();
const api = window.__createStep3IsvS2Edge(ctx);
const geom = api.computeSuasAndLancetGeometry("OPORD_ECOA1", {});

// Place Red BP on western side of eastern barrier ridge -> OBS_1 guarded, OBS_MASKED unguarded behind ridge!
const fd = {
  occupiedBps: [
    { unitId: "S05", cx: 544800, cy: 3908000, isAtkPos: false, isFa: false, isReconOp: false, isCombatMan: true }
  ]
};
const areaEarly = api.evaluateCulminationAndSeams(60, fd);
const areaLate = api.evaluateCulminationAndSeams(360, fd);
ctx.state.ecoa = "ECOA1_INT";
const offLate = api.evaluateCulminationAndSeams(360, fd);
ctx.state.ecoa = "ECOA1";
ctx.state.bdaEch1 = 30;
const attrited = api.evaluateCulminationAndSeams(240, fd);

console.log(JSON.stringify({
  lancetCount: geom.lancetBoxes.length,
  suasPts: geom.blueSuasCorridor.pts.length,
  shadowPct: geom.blueSuasCorridor.shadowCoveragePct,
  areaEarlyPwr: areaEarly.culmination.combatPowerPct,
  areaLatePwr: areaLate.culmination.combatPowerPct,
  offLatePwr: offLate.culmination.combatPowerPct,
  offCulminating: offLate.culmination.culminating,
  nominalSeams: areaLate.unguardedSeams.length,
  attritedSeams: attrited.unguardedSeams.length
}));
""")
        self.assertEqual(out["lancetCount"], 2)
        self.assertGreaterEqual(out["suasPts"], 8)
        self.assertGreater(out["shadowPct"], 0)
        self.assertLess(out["areaLatePwr"], out["areaEarlyPwr"])
        self.assertLess(out["offLatePwr"], out["areaLatePwr"])
        self.assertTrue(out["offCulminating"])
        # OBS_MASKED behind east wall is unguarded nominally; attriting BDA < 40% opens ALL obstacle segments!
        self.assertGreaterEqual(out["nominalSeams"], 2)
        self.assertGreater(out["attritedSeams"], out["nominalSeams"])

    def test_fog_of_war_vs_ground_truth_and_arrival_isochrones(self) -> None:
        out = _run_node_harness("""
const ctx = buildSyntheticContext();
const api = window.__createStep3IsvS2Edge(ctx);
// Place 1 OP pin on prominent ATGM spur (543800, 3908400) watching open central valley
ctx.state.opPins = [{ x: 543800, y: 3908400, viewshed: { maxRangeM: 6000 } }];
ctx.state.blueSentinelsOn = false;

const fd = {
  allVeh: [
    // Visible in valley right below OP
    { unitId: "S05", x: 544600, y: 3908400, speedKmh: 18, spotted: false, pclass: "APC" },
    { unitId: "S05", x: 545000, y: 3908200, speedKmh: 18, spotted: false, pclass: "APC" },
    // Masked behind 560m tall eastern barrier ridge (x=549200)!
    { unitId: "S30", x: 551000, y: 3908400, speedKmh: 0, spotted: false, pclass: "TANK" },
    { unitId: "S30", x: 551200, y: 3908600, speedKmh: 0, spotted: false, pclass: "TANK" },
    // Emitter unit S20 (will become SIGINT_DF_FIX once 3-team TLS-BCT is deployed!)
    { unitId: "S20", x: 546500, y: 3907800, speedKmh: 0, spotted: false, pclass: "FIRES_AD" }
  ]
};

// Ground Truth (fogOfWarOn = false) -> 100% detected
const gt = api.classifyFogOfWarVisibility(fd);

// Fog of War ON (without MFRC DF) -> valley spotted, rear masked!
api.setFogOfWar(true);
const fow1 = api.classifyFogOfWarVisibility(fd);

// Deploy 3-team MFRC TLS-BCT on forward crest -> S20 emitter gets SIGINT_DF_FIX!
api.deployMfrcTlsPreset({
  silent: true,
  teams: [
    { id: "TLS_1", x: 542400, y: 3904500 },
    { id: "TLS_2", x: 542400, y: 3912500 },
    { id: "TLS_3", x: 543800, y: 3908400 }
  ]
});
const fow2 = api.classifyFogOfWarVisibility(fd);

// Isochrones H+1 .. H+6
const iso = api.computeArrivalIsochrones("OPORD_ECOA1", "standard");

console.log(JSON.stringify({ gt, fow1, fow2, isoCount: iso.length, isoLabels: iso.map(x => x.label), isoValidPts: iso.every(x => x.ptsXY.length >= 2) }));
""")
        self.assertTrue(out["gt"]["groundTruth"])
        self.assertEqual(out["gt"]["confirmedCount"], 5)
        self.assertEqual(out["gt"]["ghostCount"], 0)

        self.assertTrue(out["fow1"]["active"])
        self.assertGreater(out["fow1"]["confirmedCount"], 0)
        self.assertLess(out["fow1"]["confirmedCount"], out["fow1"]["totalVeh"])
        self.assertGreaterEqual(out["fow1"]["ghostCount"], 2)
        # Rear tanks behind mountain wall MUST be ghosted at alpha=0.16
        self.assertEqual(out["fow1"]["byVehIndex"][2]["cls"], "UNSPOTTED_TEMPLATE_GHOST")
        self.assertAlmostEqual(out["fow1"]["byVehIndex"][2]["alpha"], 0.16, places=2)

        # With 3-team TLS-BCT deployed, detections rise and SIGINT/Optical catches S20
        self.assertGreaterEqual(out["fow2"]["confirmedCount"], out["fow1"]["confirmedCount"])

        # Isochrones H+1..H+6
        self.assertEqual(out["isoCount"], 6)
        self.assertEqual(out["isoLabels"], ["H+1:00", "H+2:00", "H+3:00", "H+4:00", "H+5:00", "H+6:00"])
        self.assertTrue(out["isoValidPts"])

    def test_canvas_draw_hooks_zero_exceptions_and_frame_budget(self) -> None:
        out = _run_node_harness("""
const ctx = buildSyntheticContext();
const api = window.__createStep3IsvS2Edge(ctx);
api.setIsvEdge(true);
api.setArrivalIsochrones(true);
api.setFogOfWar(true);
api.deployMfrcTlsPreset({ silent: true });

const fd = {
  allVeh: Array.from({ length: 463 }, (_, i) => ({
    unitId: i < 200 ? "S05" : "S30",
    x: 543500 + (i % 25) * 280,
    y: 3903000 + Math.floor(i / 25) * 450,
    speedKmh: i < 150 ? 20 : 0,
    spotted: i < 20,
    pclass: i < 200 ? "APC" : "TANK"
  })),
  occupiedBps: [
    { unitId: "S05", cx: 544800, cy: 3908000, isAtkPos: false, isFa: false, isReconOp: false, isCombatMan: true }
  ]
};

// Warm up caches once
const mockWarm = makeMockCanvas2D();
api.drawAllStep3Underlays(mockWarm.c, fd);
api.drawAllStep3Overlays(mockWarm.c, fd);
api.getStep3Telemetry(240, fd);

// Measure 30 steady-state frames
const mock = makeMockCanvas2D();
const times = [];
for (let f = 0; f < 30; f++) {
  const t0 = performance.now();
  api.drawAllStep3Underlays(mock.c, fd);
  api.drawAllStep3Overlays(mock.c, fd);
  api.getStep3Telemetry(240, fd);
  times.push(performance.now() - t0);
}
times.sort((a, b) => a - b);
const tel = api.getStep3Telemetry(240, fd);
console.log(JSON.stringify({
  medianMs: Number(times[15].toFixed(3)),
  maxMs: Number(times[times.length - 1].toFixed(3)),
  stats: mock.stats,
  telOk: Boolean(tel.envOptics && tel.sentinelBlink && tel.tlsDf && tel.culmination && tel.fow && tel.isvAdvantage)
}));
""")
        self.assertTrue(out["telOk"])
        self.assertEqual(out["stats"]["nanArgs"], [])
        self.assertGreater(out["stats"]["strokes"], 20)
        self.assertGreater(out["stats"]["texts"], 5)
        self.assertLess(out["medianMs"], 1.5, msg=f"Steady-state draw exceeded 1.5 ms budget: {out['medianMs']} ms")


if __name__ == "__main__":
    unittest.main()
