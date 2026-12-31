"""Unit tests for Step 2 workbench extension (ext_step2_dem_envelopes.py).

Executes the actual ES6 JS factory `window.__createStep2DemEnvelopes(ctx)` in Node.js against a
synthetic 20 km x 20 km DEM containing a 600 m mountain ridge, verifying:
  - Clean JS syntax (`node --check`) & zero CDN URLs
  - #091: All 5 Role Presets toggle expected layer subsets & blueSentinelsOn deterministically
  - #092: 4-Tier Semantic Zoom alphas transition monotonically across Theater/Brigade/Company/Hardware
  - #041/#045/#052/#056/#042/#021/#033: 600m ridge casts real radar, EW, Orlan, Zoopark & DF shadows
  - #021/#022/#023: Hover-only weapon fans (0 idle clutter) + EA >=3 crossfire & 0-LOS dead-space
  - #031/#032/#035/#057: Kill-chain latency (3.5m vs 11.5m), Krasnopol cones, BM-21 sheaves & C2 failover
  - #061/#065: Obstacle intent tags, DEM overwatch verification & UMZ scatterable reseal progress
  - Mock 2D Canvas rendering throws 0 errors, balances save/restore, and runs <1.5 ms/frame warm
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from ipb_compiler.layer7_workbench.ext_step2_dem_envelopes import get_step2_dem_envelopes_js


def _run_node_harness(test_body_js: str) -> dict:
    """Execute Step 2 JS + test harness in Node.js and return parsed JSON output."""
    step2_js = get_step2_dem_envelopes_js()
    script = (
        "const window = globalThis;\n"
        + step2_js
        + "\n"
        + test_body_js
        + "\n"
    )
    proc = subprocess.run(
        ["node", "-e", script],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"Node harness failed (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
    return json.loads(proc.stdout.strip())


_COMMON_FIXTURE_JS = r"""
function makeRidgeTG() {
  // 20 km x 20 km DEM (cellM = 100, 201x201) centered around (546000, 3910000)
  // Flat basin at 700 m with a 600 m tall N-S mountain ridge (peak 1300 m) at x in [548300, 549500]
  const nx = 201, ny = 201, cellM = 100;
  const xmin = 536000, xmax = 556000, ymin = 3900000, ymax = 3920000;
  const elev = new Float32Array(nx * ny);
  const slope = new Uint8Array(nx * ny);
  for (let iy = 0; iy < ny; iy++) {
    for (let ix = 0; ix < nx; ix++) {
      const ux = xmin + ix * cellM;
      const dxRidge = Math.abs(ux - 548900);
      let z = 700.0;
      let sl = 2;
      if (dxRidge < 900) {
        // Smooth cosine 600 m mountain ridge crest
        z = 700.0 + 600.0 * Math.cos((dxRidge / 900.0) * (Math.PI * 0.5));
        sl = dxRidge < 150 ? 12 : 24;
      }
      elev[iy * nx + ix] = z;
      slope[iy * nx + ix] = sl;
    }
  }
  return { nx, ny, cellM, xmin, xmax, ymin, ymax, elev, slope };
}

function makeMockCanvas() {
  let saveDepth = 0;
  let calls = 0;
  let texts = [];
  const noop = () => { calls++; };
  return {
    getStats: () => ({ saveDepth, calls, texts }),
    save() { saveDepth++; calls++; },
    restore() { saveDepth--; calls++; },
    beginPath: noop, closePath: noop, moveTo: noop, lineTo: noop,
    quadraticCurveTo: noop, arc: noop, ellipse: noop, rect: noop,
    fill: noop, stroke: noop, clip: noop, fillRect: noop, strokeRect: noop,
    translate: noop, rotate: noop, setLineDash: noop,
    measureText(s) { calls++; return { width: String(s || "").length * 6 }; },
    fillText(s) { calls++; texts.push(String(s || "")); },
    fillStyle: "#000", strokeStyle: "#000", lineWidth: 1, globalAlpha: 1,
    font: "10px monospace", textAlign: "left", textBaseline: "alphabetic"
  };
}

function makeTestCtx(tg) {
  const sampleTerrain = (ux, uy) => {
    const fx = ((ux - tg.xmin) / (tg.xmax - tg.xmin)) * (tg.nx - 1);
    const fy = ((tg.ymax - uy) / (tg.ymax - tg.ymin)) * (tg.ny - 1);
    if (fx < 0 || fx > tg.nx - 1 || fy < 0 || fy > tg.ny - 1) return { elevM: 700, slopeDeg: 2, valid: false };
    const ix = Math.round(fx), iy = Math.round(fy);
    return { elevM: tg.elev[iy * tg.nx + ix], slopeDeg: tg.slope[iy * tg.nx + ix], valid: true };
  };
  const state = {
    scenarioKey: "OPORD_ECOA1_MOB",
    btgVariant: "MECH_APC_21",
    currentT: 240,
    killEw21: false,
    bdaEch1: 100,
    blueSentinelsOn: false,
    selectedBpPltId: null,
    selectedBpUnitId: null,
    opPins: [],
    layers: {
      relief: true, uasOrbits: true, adaEwDomes: true, faFans: true,
      c2Radars: true, platoonBps: true, voaGraphics: true, s3Seams: true
    }
  };
  const cam = { cx: 546000, cy: 3910000, zoom: 5.0 };
  const SCENARIOS = {
    OPORD_ECOA1_MOB: {
      t_contact_est_min: 240,
      c2_sensor_network: {
        nodes: [
          { id: "SA17_BUK_S19P1", xy: [545500, 3910000], az_deg: 90 },
          { id: "SA19_SHORAD_S19P3", xy: [545500, 3910000], az_deg: 90 },
          { id: "SA18_MANPADS_S19P2", xy: [548900, 3911500], az_deg: 270 },
          { id: "ORLAN_GCS_LEER3", xy: [545500, 3910000], az_deg: 90 },
          { id: "ZOOPARK_1M_CBR", xy: [545500, 3910000], az_deg: 90 },
          { id: "BDE_FWD_CP", xy: [546200, 3910500] },
          { id: "BDE_MAIN_TOC_IFC", xy: [553000, 3910500] }
        ]
      },
      defense_graphics: {
        posture: "MOBILE",
        ea: {
          id: "EA_TEST",
          label: "EA RIDGE TEST",
          cx: 548000,
          cy: 3910000,
          polygon_xy: [[545800, 3908800], [551000, 3908800], [551000, 3911200], [545800, 3911200]]
        },
        obstacles: [
          { id: "OBS_1", kind: "MINE_BELT", label: "TM-62M BLOCKING BELT", pts_xy: [[546400, 3909400], [546400, 3910400]] },
          { id: "OBS_2", kind: "TURNING_UMZ", label: "TURNING / UMZ RESEAL", pts_xy: [[546800, 3911000], [547600, 3911000]] }
        ]
      }
    }
  };
  const INTEL = {
    btg_variants: [
      { id: "MECH_APC_21", ew_active: true, ew_tier: 2 },
      { id: "MTZD_12", ew_active: false, ew_tier: 0 }
    ],
    uas_orbits: [
      { id: "RED_ORLAN10_CENTRAL", faction: "RED", platform: "Orlan-10", center_xy: [546500, 3910000], rx_m: 1200, ry_m: 600, rot_deg: 0, period_min: 18, phase_offset: 0 },
      { id: "RED_LEER3_EW", faction: "RED", platform: "Orlan-10 (Leer-3 EW)", center_xy: [545500, 3910000], rx_m: 400, ry_m: 400, rot_deg: 0, period_min: 16, phase_offset: 0 }
    ]
  };
  const UNIT_BY_ID = {
    S05: { id: "S05", short: "1/211", platform_class: "MECH_APC", formation_role: "MANEUVER_LEAD" },
    S10: { id: "S10", short: "21 AT Res", platform_class: "ATGM", formation_role: "ENGR_AT" },
    S25: { id: "S25", short: "1/214 TK", platform_class: "ARMOR", formation_role: "CAR_WEDGE" }
  };
  const frameData = {
    serialSnap: {
      S19: { active: true, vehPts: [{ x: 545500, y: 3910000 }] },
      S20: { active: true, vehPts: [{ x: 545500, y: 3910000 }] },
      S18: { active: true, vehPts: [{ x: 545500, y: 3910000 }] },
      S43: { active: true, vehPts: [{ x: 544000, y: 3912000 }] }
    },
    occupiedBps: [
      {
        unitId: "S05", short: "1/211", isCombatMan: true, isFa: false, isReconOp: false, isHide: false, isAtkPos: false,
        cx: 545200, cy: 3910000, azDeg: 90,
        platoons: [
          { plt_id: "S05_P1", unitId: "S05", label: "1st Plt 1/211", cx: 545200, cy: 3909400, az_deg: 90 },
          { plt_id: "S05_P2", unitId: "S05", label: "2nd Plt 1/211", cx: 545200, cy: 3910000, az_deg: 90 },
          { plt_id: "S05_P3", unitId: "S05", label: "3rd Plt 1/211", cx: 545200, cy: 3910600, az_deg: 90 }
        ]
      },
      {
        unitId: "S10", short: "21 AT Res", isCombatMan: false, isFa: false, isReconOp: false, isHide: false, isAtkPos: false,
        cx: 545000, cy: 3910000, azDeg: 90,
        platoons: [
          { plt_id: "S10_P1", unitId: "S10", label: "1st Sec AT", cx: 545000, cy: 3910000, az_deg: 90 }
        ]
      },
      {
        unitId: "S25", short: "1/214 TK", isCombatMan: true, isFa: false, isReconOp: false, isHide: false, isAtkPos: false,
        cx: 545600, cy: 3909800, azDeg: 90,
        platoons: [
          { plt_id: "S25_P1", unitId: "S25", label: "1st Plt 1/214 TK", cx: 545600, cy: 3909800, az_deg: 90 }
        ]
      }
    ]
  };
  let toastCount = 0, renderAllCount = 0;
  const ctx = {
    TG: tg, INTEL, SCENARIOS, UNIT_BY_ID, UNITS: Object.values(UNIT_BY_ID), GATES: [],
    XMIN: tg.xmin, XMAX: tg.xmax, YMIN: tg.ymin, YMAX: tg.ymax,
    state, cam, sampleTerrain,
    renderAll: () => { renderAllCount++; },
    renderFrame: () => {},
    showToast: () => { toastCount++; }
  };
  return { ctx, state, cam, frameData, getCounts: () => ({ toastCount, renderAllCount }) };
}
"""


class TestStep2DemEnvelopes(unittest.TestCase):
    def test_01_js_syntax_and_zero_cdn(self) -> None:
        js = get_step2_dem_envelopes_js()
        self.assertIn("window.__createStep2DemEnvelopes", js)
        self.assertNotIn("https://", js)
        self.assertNotIn("http://", js)
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as tf:
            tf.write(js)
            tmp_path = Path(tf.name)
        try:
            proc = subprocess.run(["node", "--check", str(tmp_path)], capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, f"node --check failed: {proc.stderr}")
        finally:
            tmp_path.unlink(missing_ok=True)

    def test_02_role_presets_091(self) -> None:
        res = _run_node_harness(
            _COMMON_FIXTURE_JS
            + r"""
            const tg = makeRidgeTG();
            const { ctx, state, getCounts } = makeTestCtx(tg);
            const api = window.__createStep2DemEnvelopes(ctx);
            const out = { order: api.ROLE_PRESET_ORDER, presets: {}, invalid: api.applyRolePreset("bogus") };
            for (const id of api.ROLE_PRESET_ORDER) {
              const r = api.applyRolePreset(id);
              out.presets[id] = {
                ok: r.ok,
                active: api.getActiveRolePreset(),
                blueSentinelsOn: state.blueSentinelsOn,
                adaEwDomes: state.layers.adaEwDomes,
                faFans: state.layers.faFans,
                uasOrbits: state.layers.uasOrbits,
                c2Radars: state.layers.c2Radars,
                nais: state.layers.nais,
                s3Seams: state.layers.s3Seams,
                lidarVrm: state.layers.lidarVrm,
                platoonBps: state.layers.platoonBps
              };
            }
            const fakeEl = { innerHTML: "", addEventListener() {} };
            out.mounted = api.mountRolePresetBar(fakeEl);
            out.barHtml = fakeEl.innerHTML;
            out.counts = getCounts();
            console.log(JSON.stringify(out));
            """
        )
        self.assertEqual(res["order"], ["clean", "s2_isr", "s3_maneuver", "fso_fires", "ew_ada"])
        self.assertFalse(res["invalid"]["ok"])
        # Clean Brief: clutter off, platoonBps on
        self.assertFalse(res["presets"]["clean"]["adaEwDomes"])
        self.assertFalse(res["presets"]["clean"]["faFans"])
        self.assertFalse(res["presets"]["clean"]["blueSentinelsOn"])
        self.assertTrue(res["presets"]["clean"]["platoonBps"])
        # S2 ISR: NAIs, UAS, C2, Sentinels ON
        self.assertTrue(res["presets"]["s2_isr"]["nais"])
        self.assertTrue(res["presets"]["s2_isr"]["uasOrbits"])
        self.assertTrue(res["presets"]["s2_isr"]["c2Radars"])
        self.assertTrue(res["presets"]["s2_isr"]["blueSentinelsOn"])
        # S3 Maneuver: s3Seams, lidarVrm, platoonBps ON; ADA/FA OFF
        self.assertTrue(res["presets"]["s3_maneuver"]["s3Seams"])
        self.assertTrue(res["presets"]["s3_maneuver"]["lidarVrm"])
        self.assertFalse(res["presets"]["s3_maneuver"]["adaEwDomes"])
        # FSO Fires: faFans, c2Radars, nais, Sentinels ON
        self.assertTrue(res["presets"]["fso_fires"]["faFans"])
        self.assertTrue(res["presets"]["fso_fires"]["c2Radars"])
        self.assertTrue(res["presets"]["fso_fires"]["blueSentinelsOn"])
        # EW/ADA: adaEwDomes, c2Radars, uasOrbits, Sentinels ON; faFans OFF
        self.assertTrue(res["presets"]["ew_ada"]["adaEwDomes"])
        self.assertTrue(res["presets"]["ew_ada"]["c2Radars"])
        self.assertTrue(res["presets"]["ew_ada"]["blueSentinelsOn"])
        self.assertFalse(res["presets"]["ew_ada"]["faFans"])
        self.assertTrue(res["mounted"])
        self.assertIn('data-preset="ew_ada"', res["barHtml"])
        self.assertEqual(res["counts"]["renderAllCount"], 5)

    def test_03_semantic_zoom_monotonicity_092(self) -> None:
        res = _run_node_harness(
            _COMMON_FIXTURE_JS
            + r"""
            const tg = makeRidgeTG();
            const { ctx } = makeTestCtx(tg);
            const api = window.__createStep2DemEnvelopes(ctx);
            const zooms = [1.0, 2.0, 2.9, 3.0, 5.0, 9.9, 10.0, 18.0, 34.9, 35.0, 60.0];
            const rows = zooms.map((z) => api.getSemanticZoomAlphas(z));
            console.log(JSON.stringify({ rows }));
            """
        )
        rows = res["rows"]
        # Exact tier labels at boundaries
        tier_by_z = {r["zoom"]: r["tier"] for r in rows}
        self.assertEqual(tier_by_z[1.0], "THEATER")
        self.assertEqual(tier_by_z[2.9], "THEATER")
        self.assertEqual(tier_by_z[3.0], "BRIGADE")
        self.assertEqual(tier_by_z[9.9], "BRIGADE")
        self.assertEqual(tier_by_z[10.0], "COMPANY")
        self.assertEqual(tier_by_z[34.9], "COMPANY")
        self.assertEqual(tier_by_z[35.0], "HARDWARE")
        self.assertEqual(tier_by_z[60.0], "HARDWARE")

        # Strict monotonicity checks
        for i in range(len(rows) - 1):
            a, b = rows[i], rows[i + 1]
            self.assertGreaterEqual(a["bnMacroAlpha"], b["bnMacroAlpha"], "bnMacroAlpha must be monotonically non-increasing")
            self.assertLessEqual(a["pltPillAlpha"], b["pltPillAlpha"], "pltPillAlpha must be monotonically non-decreasing")
            self.assertLessEqual(a["microLabelAlpha"], b["microLabelAlpha"], "microLabelAlpha must be monotonically non-decreasing")
            self.assertLessEqual(a["vehDetailAlpha"], b["vehDetailAlpha"], "vehDetailAlpha must be monotonically non-decreasing")

        # Endpoints
        self.assertEqual(rows[0]["bnMacroAlpha"], 1.0)
        self.assertEqual(rows[-1]["bnMacroAlpha"], 0.0)
        self.assertEqual(rows[0]["pltPillAlpha"], 0.0)
        self.assertEqual(rows[-1]["pltPillAlpha"], 1.0)
        self.assertEqual(rows[0]["vehDetailAlpha"], 0.0)
        self.assertEqual(rows[-1]["vehDetailAlpha"], 1.0)
        # Brigade bell peak for coPillAlpha
        self.assertGreater(rows[4]["coPillAlpha"], 0.95)
        self.assertEqual(rows[-1]["coPillAlpha"], 0.0)

    def test_04_600m_ridge_radar_ew_orlan_df_shadows(self) -> None:
        res = _run_node_harness(
            _COMMON_FIXTURE_JS
            + r"""
            const tg = makeRidgeTG();
            const { ctx } = makeTestCtx(tg);
            const api = window.__createStep2DemEnvelopes(ctx);

            // Emitter at (545500, 3910000), 3.4 km WEST of the 600 m ridge crest at x=548900
            const hz50 = api.computePolarDemHorizon(545500, 3910000, 12000, 4.5, 50.0, { nSpokes: 72 });
            const hz500 = api.computePolarDemHorizon(545500, 3910000, 12000, 4.5, 500.0, { nSpokes: 72 });
            // Spoke 0 = +E (straight into 600m ridge!), Spoke 36 = -E (open desert!)
            const east50 = hz50.spokes[0];
            const west50 = hz50.spokes[36];

            // Airborne Leer-3 (1200m AGL) vs Ground R-330Zh (6m mast) over same 600m ridge
            const hzGnd = api.computePolarDemHorizon(545500, 3910000, 12000, 6.0, 2.5, { nSpokes: 72 });
            const hzAir = api.computePolarDemHorizon(545500, 3910000, 12000, 1200.0, 2.5, { nSpokes: 72 });

            // Orlan-10 slant-range footprint from 1200m AGL near ridge
            const orlanFp = api.computeOrlanFootprint(546800, 3910000, 4500, 1200.0);

            // Direct-fire platoon weapon fan (Kornet 5.5km) firing EAST (az=90) into the 600m ridge vs WEST (az=270) open
            const fanEast = api.computePlatoonWeaponFan({ plt_id: "S10_E", unitId: "S10", cx: 545500, cy: 3910000, az_deg: 90 });
            const fanWest = api.computePlatoonWeaponFan({ plt_id: "S10_W", unitId: "S10", cx: 545500, cy: 3910000, az_deg: 270 });

            // Zoopark-1M horizon looking EAST into the 600m ridge
            const zooHz = api.computeZooparkHorizon(545500, 3910000, 90, 15000);

            console.log(JSON.stringify({
              east50Reach: east50.envR,
              east50Shadows: east50.shadowSpans.length,
              west50Reach: west50.envR,
              west50Shadows: west50.shadowSpans.length,
              shorad50Shadow: hz50.shadowFraction,
              shorad500Shadow: hz500.shadowFraction,
              gndEwShadow: hzGnd.shadowFraction,
              airEwShadow: hzAir.shadowFraction,
              orlanShadow: orlanFp.shadowFraction,
              fanEastWeapon: fanEast.spec.weapon,
              fanEastShadow: fanEast.horizon.shadowFraction,
              fanEastReach: fanEast.horizon.meanReachM,
              fanWestShadow: fanWest.horizon.shadowFraction,
              fanWestReach: fanWest.horizon.meanReachM,
              zooShadow: zooHz.shadowFraction
            }));
            """
        )
        # 600m ridge at +3.4km east MUST hard-block 50m AGL radar spoke while west reaches full 12 km!
        self.assertLess(res["east50Reach"], 4500.0, f"Expected east spoke blocked near 3.4km ridge, got {res['east50Reach']}")
        self.assertGreater(res["east50Shadows"], 0)
        self.assertGreaterEqual(res["west50Reach"], 11500.0)
        self.assertEqual(res["west50Shadows"], 0)
        self.assertGreater(res["shorad50Shadow"], 0.15)
        self.assertGreater(res["shorad50Shadow"], res["shorad500Shadow"])

        # Ground R-330Zh (6m) MUST be strictly more terrain-masked than Airborne Leer-3 (1200m AGL)!
        self.assertGreater(res["gndEwShadow"], res["airEwShadow"] + 0.10)
        # Orlan-10 slant footprint sees ridge shadow behind the 600m mountain
        self.assertGreater(res["orlanShadow"], 0.02)
        # Kornet 5.5km fan clipped by ridge eastward, unobstructed westward
        self.assertEqual(res["fanEastWeapon"], "Kornet ATGM")
        self.assertGreater(res["fanEastShadow"], 0.25)
        self.assertLess(res["fanEastReach"], 4200.0)
        self.assertEqual(res["fanWestShadow"], 0.0)
        self.assertGreaterEqual(res["fanWestReach"], 5400.0)
        # Zoopark minimum-quadrant horizon shadowed behind 600m ridge
        self.assertGreater(res["zooShadow"], 0.20)

    def test_05_ea_intervisibility_killchain_obstacles_and_canvas_perf(self) -> None:
        res = _run_node_harness(
            _COMMON_FIXTURE_JS
            + r"""
            const tg = makeRidgeTG();
            const { ctx, state, frameData } = makeTestCtx(tg);
            const api = window.__createStep2DemEnvelopes(ctx);
            const mockC = makeMockCanvas();

            // 1. Hover-gated weapon fan: 0 fans when nothing hovered/selected!
            const idleDf = api.drawDirectFireAndEaIntervisibility(mockC, frameData, null);
            // Hovering 1/214 TK platoon draws exactly 1 fan (125mm APFSDS 3.0km)
            const hoverDf = api.drawDirectFireAndEaIntervisibility(mockC, frameData, frameData.occupiedBps[2].platoons[0]);

            // 2. Kill-chain & C2 failover nominal vs killEw21
            const kcNom = api.getKillChainTelemetry(frameData);
            const c2Nom = api.drawC2AndZooparkHorizon(mockC, frameData);
            const adaNom = api.drawDemAdaEwEnvelopes(mockC, frameData);
            const firesNom = api.drawFiresKillChainOverlays(mockC, frameData);
            const orlanRes = api.drawOrlanGroundFootprints(mockC, frameData);

            // Flip killEw21 ON -> 11.5m degraded latency, C2 failover active, GNSS cone off!
            state.killEw21 = true;
            const kcDeg = api.getKillChainTelemetry(frameData);
            const c2Deg = api.drawC2AndZooparkHorizon(mockC, frameData);
            const adaDeg = api.drawDemAdaEwEnvelopes(mockC, frameData);
            state.killEw21 = false;

            // 3. Obstacles & UMZ reseal progress across time (t=220 -> 0%, t=248 -> mid, t=290 -> 100%)
            state.currentT = 220;
            const obsT0 = api.drawObstacleIntentAndUmzReseal(mockC, frameData);
            state.currentT = 248;
            const obsMid = api.drawObstacleIntentAndUmzReseal(mockC, frameData);
            state.currentT = 290;
            const obsDone = api.drawObstacleIntentAndUmzReseal(mockC, frameData);

            // 4. Warm-cache performance benchmark (20 full frames -> assert < 1.5 ms/frame!)
            const t0 = performance.now();
            const N = 20;
            for (let i = 0; i < N; i++) {
              api.drawDemAdaEwEnvelopes(mockC, frameData);
              api.drawOrlanGroundFootprints(mockC, frameData);
              api.drawDirectFireAndEaIntervisibility(mockC, frameData, frameData.occupiedBps[2].platoons[0]);
              api.drawFiresKillChainOverlays(mockC, frameData);
              api.drawC2AndZooparkHorizon(mockC, frameData);
              api.drawObstacleIntentAndUmzReseal(mockC, frameData);
            }
            const avgWarmMs = (performance.now() - t0) / N;

            console.log(JSON.stringify({
              idleFans: idleDf.weaponFansDrawn,
              hoverFans: hoverDf.weaponFansDrawn,
              hoverWeapon: hoverDf.fans[0].weapon,
              eaCrossfireCells: idleDf.eaIntervis.crossfireCells.length,
              eaDeadSpaceCells: idleDf.eaIntervis.deadSpaceCells.length,
              kcNomMin: kcNom.latencyMin,
              kcDegMin: kcDeg.latencyMin,
              c2NomFailover: c2Nom.failoverActive,
              c2DegFailover: c2Deg.failoverActive,
              zooDrawn: c2Nom.zooparkDrawn,
              adaNomShorad: adaNom.shoradCount,
              adaNomManpads: adaNom.manpadsCount,
              adaNomGnss: adaNom.gnssConeDrawn,
              adaDegGnss: adaDeg.gnssConeDrawn,
              gradSheaves: firesNom.gradSheavesDrawn,
              krasnopolCones: firesNom.krasnopolConesDrawn,
              orlanDrawn: orlanRes.drawn,
              obsBlockOverwatch: obsT0.obstacles[0].overwatchVerified,
              obsBlockIntent: obsT0.obstacles[0].intent,
              umzProgT0: obsT0.obstacles[1].resealProgress,
              umzProgMid: obsMid.obstacles[1].resealProgress,
              umzProgDone: obsDone.obstacles[1].resealProgress,
              canvasStats: mockC.getStats(),
              cacheStats: api.getCacheStats(),
              avgWarmMs
            }));
            """
        )
        # Hover-only weapon fan gating
        self.assertEqual(res["idleFans"], 0)
        self.assertEqual(res["hoverFans"], 1)
        self.assertEqual(res["hoverWeapon"], "125mm APFSDS")
        # EA Crossfire (>=3 guns on west side of ridge) AND Dead-space (0 guns behind 600m ridge!)
        self.assertGreater(res["eaCrossfireCells"], 0)
        self.assertGreater(res["eaDeadSpaceCells"], 0)
        # Kill-chain & C2 failover
        self.assertEqual(res["kcNomMin"], 3.5)
        self.assertEqual(res["kcDegMin"], 11.5)
        self.assertFalse(res["c2NomFailover"])
        self.assertTrue(res["c2DegFailover"])
        self.assertTrue(res["zooDrawn"])
        # ADA/EW envelopes + GNSS cone suppression on killEw21
        self.assertGreaterEqual(res["adaNomShorad"], 2)
        self.assertGreaterEqual(res["adaNomManpads"], 1)
        self.assertTrue(res["adaNomGnss"])
        self.assertFalse(res["adaDegGnss"])
        # Fires & Orlan
        self.assertGreaterEqual(res["gradSheaves"], 1)
        self.assertEqual(res["krasnopolCones"], 1)
        self.assertGreaterEqual(res["orlanDrawn"], 1)
        # Obstacles & UMZ reseal progression
        self.assertEqual(res["obsBlockIntent"], "BLOCK")
        self.assertTrue(res["obsBlockOverwatch"])
        self.assertEqual(res["umzProgT0"], 0.0)
        self.assertGreater(res["umzProgMid"], 0.1)
        self.assertLess(res["umzProgMid"], 0.99)
        self.assertEqual(res["umzProgDone"], 1.0)
        # Canvas hygiene & <1.5 ms warm frame budget
        self.assertEqual(res["canvasStats"]["saveDepth"], 0, "Unbalanced canvas save()/restore()!")
        self.assertGreater(res["canvasStats"]["calls"], 100)
        self.assertLess(res["avgWarmMs"], 1.5, f"Warm Step-2 draw exceeded 1.5ms/frame: {res['avgWarmMs']:.3f}ms")


if __name__ == "__main__":
    unittest.main()
