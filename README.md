# 81st MBCT S2 — NTC OPFOR Approach March & 12-COA Tactical Wargame Workbench

*UNCLASSIFIED // OPEN-SOURCE TERRAIN, PUBLIC DOCTRINE & TACTICAL SIMULATION ENGINE*

An end-to-end **7-Layer Digital IPB Compiler** and **zero-CDN offline tactical wargame workbench** built for **81st Mobile Brigade Combat Team (ISV)** staff planning, threat templating, and counter-reconnaissance / engagement-area rehearsal across the **37 × 43 km Fort Irwin / National Training Center (NTC)** battlespace.

---

## 1. Live Interactive Web Apps (Zero Install Required)

| Edition | Live URL | Best For |
| :--- | :--- | :--- |
| **iPhone / iPad / Android Field Suite (Offline PWA)** | https://jacoblee2oo7.github.io/81st-s2-march/ | iPhone Safari & Android Chrome (**Add to Home Screen** — Smoked-Glass S2 Field Hub launching the **Live 12-COA Wargame Map**, **30-Pass LiDAR Terrain Atlas**, **Standard 60-NAI Deck (`101–512`)**, **50-System OPFOR/Vismod Vehicle ID**, **154-Unit ORBAT/DOCTEMP Playbook** & **Pocket Quiz Drills** 100% offline!) |
| **Full Desktop TOC Workbench & S2 Study Suite (`41 MB`)** | https://jacoblee2oo7.github.io/81st-s2-march/desktop.html | Mac / Windows Chrome, Safari, or Edge (`0.49m / 2m / 5m` multi-res LiDAR + zoom tiles, Marey & Ruck-March Accordion strips, live 60-NAI / SPOTREP / FASCAM / LOS tools + full S2 Study Suite) |
| **iPhone 16 Pro Physical Bezel Simulator** | https://jacoblee2oo7.github.io/81st-s2-march/simulator.html | Previewing the `393 × 852 pt` (`3×` `460 PPI`) Smoked Crystal vs Water-Clear Liquid Glass mobile experience on a desktop monitor |
| **11×17 Threat Catalog PDFs, Offline `.zip` & HD Video** | https://github.com/jacoblee2oo7/81st-s2-march/releases/tag/v39.0 | Downloadable `73 MB` 11×17 DB-Compiled Threat Template Catalog PDF, `11 MB` 11×17 March Event Template PDF, `16.3 MB` offline HTML bundle, and `11 MB` HD Director's Cut MP4 |

### Instant iPhone Home-Screen Install
Scan with the iPhone Camera app, open in **Safari**, and tap **Share (`↑`) → Add to Home Screen**:

<p align="left">
  <img src="assets/preview/81st_s2_iphone_pwa_qr.png" alt="81st S2 iPhone PWA QR Code" width="180" />
</p>

---

## 2. Visual Overview

| iPhone 16 Pro (`3×` Smoked Sapphire Liquid Glass) | `143×` `2m`-LiDAR Surveyed Pass Road & Personal Vehicle Bubbles |
| :---: | :---: |
| <img src="assets/preview/iphone_16_pro_barium_142x.png" alt="iPhone 16 Pro Smoked Sapphire Simulator at Barium Pass" width="380" /> | <img src="assets/preview/barium_pass_143x_lidar_bubbles.png" alt="143x Barium Pass Surveyed Road Routing and Personal Spacing Bubbles" width="320" /> |

<p align="center">
  <img src="assets/preview/s2_field_hub_v42.png" alt="81st MBCT S2 Tactical Field Hub & 4-App Study Suite" width="840" />
</p>

<p align="center">
  <img src="assets/preview/desktop_toc_razish_overview.png" alt="Desktop TOC Tactical Workbench Overview" width="840" />
</p>

---

## 3. What This Engine Models

1. **24 Complete Scenario Permutations (`12 COAs × 2 Origins × 4 OPFOR BTG Variants`):**
   - **3 Corridors:** Central (`K1 Razish / Siberia`), Southern (`K4 Whale Gap / Bitter Springs`), Northern (`K6 Granite Pass / Iron Triangle`).
   - **4 Doctrinal Postures (`TC 7-100.2` & `ODIN VOA`):** Area Defense (Terrain-Focused Choke Hold), Mobile Defense (Fixing Screen + `PL HANDOVER` + `212th/213th/214th` Strike Coils), Integrated Attack (`SBF + UR-77/IMR-3M Breach + 214th Spearhead`), and Dispersed Attack (3-Axis Feint, Seam Infiltration & Flank Bypass).
   - **2 Origin Realities:** Doctrinal `TAA North` (`11S NV 435 341`, north of `PL PENELOPE`, `463` vehicles including `24th Tank` 2nd Echelon) vs Rotation-Realistic `NTC Shoulder AA` (`Barasu / East Box`, `323` 1st-Echelon `11th ACR` vehicles).
   - **4 Live-Resited OPFOR BTG Variants:** `21st Mech APC (BTR-80A, ≤18°)`, `111th Mech IFV (BMP-3M, ≤25° + Arena/Shtora)`, `12th Motorized (BTR-82A + towed 2A65 210s scoot lag)`, and `24th Tank Regiment (T-90M heavy armor wedge)`.
2. **Multi-Resolution Bare-Earth LiDAR & Surveyed GIS Pass Routing (`v39–v41`):**
   - Fuses `2m` / `4m` / `5m` Fort Irwin bare-earth LiDAR (`alpha_barium_k6_5m`, `barium_bravo_2m`, `whale_gap_2m`, `razish_2m`) and `10m–18m` USGS 3DEP northern approach rasters (`northern_approach_16m`) via lossless/decimeter **2D Lorenzo predictor + DEFLATE** patches (`~12.6 MB` mobile bundle, `0` external tile servers), rendered with Retina `1840 × 1200` Eduard Imhof 3-azimuth Swiss-Topo hillshading and 3-level trilinear mipmaps.
   - Refines all **20 march axes** across **30 mountain passes & defile gates** onto uniform `80 m` feather-spliced splines locked to surveyed GIS pass roads (`msrs` / `roads_minor`) and incised wadi thalwegs, with perpendicular DEM slope/relief raycasting for traversable valley half-widths.
3. **Causal Non-Holonomic Vehicle Kinematics, Corridor-Spline Catch-Up & Personal Spacing Bubbles (`463` Vehicles + `81` Dismount Squads):**
   - Platform-specific Ackermann steering (`BTR-80A/82A R_min = 13.2 m`, `BRDM-2 9.8 m`, `2A65/KamAZ 15.2 m`) and tracked differential skid-steer (`T-90A/M`, `BMP-3M`, `2S19M1`), longitudinal grade/surface resistance, independent `34°/s` turret slew, and curved world-space wheel/track ruts.
   - Enforces frame-rate-invariant (`60Hz` / `120Hz` ProMotion) pass traversal, corridor-spline waypoint catch-up (`projectXYToAxisS`) preventing straight-chord mountain shortcuts after FASCAM/defile delays, and a continuous **`22.5 m` intra-serial / `26.5 m` inter-serial personal spacing bubble** (`0` vehicle-over-vehicle stacking, `0` orbiting, `0` stationary spins, `0` zig-zag heading flips across `20×–300×` playback, and `0.00 m` H+8:00 settled battle-position error).
4. **81st MBCT (ISV) S2 / S3 Tactical Rehearsal Tools:**
   - **SPOTREP Reach & Destination Predictor (`[S]`):** Sub-25ms client-side Dijkstra solver computing `15 / 30 / 45 / 60 min` terrain-warped reach isochrones and ranked objective likelihoods from any spotted MGRS grid.
   - **Live Wargame Sandbox:** Drop `155mm FASCAM / DPICM` blocks (`+40 min` breach delay & queue compression), place `4.0 m` mast `180`-ray bare-earth DEM viewshed OPs, toggle `81st ISV >18°` unguarded rocky-shoulder infiltration seams, degrade 1st/2nd-echelon BDA slant, or kill `21st Leer-3 / Zhitel EW` (`0.86×` C2 drag).
5. **Unified S2 Tactical Field Hub & 4 Offline Study/Quiz Apps (`v42`):**
   - **Terrain, 30-Pass & Key Terrain LiDAR Atlas:** Live in-browser `2m/5m` bare-earth LiDAR hillshade cutouts and perpendicular cross-throat elevation transects (`≤18°` wheeled vs `≤25°` tracked vs `>18°` 81st ISV crag perches) across all 30 passes, `K1–K16` Key Terrain, 5 Entry Doors, 4 Bowls, and 13 MSRs.
   - **Standard 60-NAI Deck (`NAI 101–512`) & Red PAAs:** All 60 quadrant NAIs (`100s–500s`), 6 Red Artillery PAAs, and 10 Enemy NAIs with 8-digit MGRS, LTIOV, PIR/DP links, live LiDAR NAI bounding boxes, and `CALL` Sensor→Shooter kill chains.
   - **Enemy Vehicles, Weapons & 11th ACR NTC Vismod ID (`50` Systems):** Official TRADOC ODIN WEG photographs (`46` WebP plates) + vector CAD silhouettes, NTC Vismod surrogates (`OSV`, `T-90 Vismod`, `Paladin/Volcano/Cicada`), and interactive **81st MBCT Javelin (`2.5 km`) / TOW-2B (`4.2 km`)** standoff matchup bars.
   - **Enemy Units, 154-Unit ORBAT, 8 `TC 7-100.2` DOCTEMPs & 18 `81st ISV` Counters + Pocket Quiz Engine:** Full `OSC-South` theater ORBAT tree, scaled doctrinal zone diagrams, asymmetric crag counter-plays, two-way Map↔Study deep-linking, and 60-second flashcard drills.
6. **120Hz VSync Frame Pacing & `3×` Super-Retina WebGL Liquid Glass:**
   - `1.68×` overscanned static base-map GPU tile cache (`~0.8–1.3 ms/frame` on mobile Metal GPU), `195 ms`-tau iOS inertial pan glide, and a custom WebGL2/WebGL1 refractive Snell's-law + RGB chromatic-dispersion **Smoked Sapphire Liquid Glass** HUD shader with spring-physics bottom sheets.

---

## 4. Compiler Architecture

```mermaid
flowchart LR
    DB["db/ntc_ipb_foundation.sqlite<br/>43 Serials · 463 Veh · 30 Passes · 60 NAIs"] --> S1["Stage 1: Event Template Solver<br/>scripts/run_northern_march_event_template.py"]
    LIDAR["2m / 4m Bare-Earth LiDAR<br/>+ 10m 3DEP + Fort Irwin GIS"] --> TP["Stage 0: Lorenzo LiDAR Tilepack<br/>scripts/build_march_terrain_tilepack.py"]
    TP --> S1
    DB --> IP["Stage 2A: Intel, Fires & EW Pack<br/>scripts/build_march_intel_wargame_pack.py"]
    DB --> SP["Stage 2B: S2 Study & Vismod Pack<br/>scripts/build_march_study_pack.py"]
    S1 --> JSON1["northern_march_event_template.json"]
    TP --> JSON2["northern_march_terrain_pack.json"]
    IP --> JSON3["northern_march_intel_pack.json"]
    SP --> JSON4["northern_march_study_pack.json"]
    JSON1 --> COMP["Stage 3: Zero-CDN Workbench & Suite Compiler<br/>scripts/build_northern_march_slider_app.py"]
    JSON2 --> COMP
    JSON3 --> COMP
    JSON4 --> COMP
    EXT["ipb_compiler/layer7_workbench/<br/>Steps 1-5 Physics, DEM, ISV, Sandbox & S2 Study Suite"] --> COMP
    COMP --> OUT1["Desktop TOC Workbench & Study Suite<br/>desktop.html / Slider.html"]
    COMP --> OUT2["Mobile Field Suite & Offline PWA<br/>index.html / simulator.html"]
```

---

## 5. Repository Layout

```text
.
├── index.html / sw.js / manifest.webmanifest   # Evergreen iPhone/iPad Offline PWA (GitHub Pages / — auto-updates saved Home-Screen apps!)
├── desktop.html                                # Full 40 MB Desktop TOC Workbench (GitHub Pages /desktop.html)
├── simulator.html                              # 3x Super-Retina iPhone 16 Pro Bezel Preview (/simulator.html)
├── assets/
│   ├── logos/                                  # 81st MBCT Arrowhead & Raven SSI vector/PNG insignia
│   └── preview/                                # README screenshots & iPhone PWA QR code
├── data/
│   └── fort_irwin_passes_lidar_audit.json      # 30-pass bare-earth LiDAR saddle, throat-width & slope audit
├── db/
│   ├── ntc_ipb_foundation.sqlite               # Immutable relational foundation DB (ORBAT, vehicles, MCs, NAIs)
│   └── exports/                                # Human-readable JSON/GeoJSON exports of DB tables
├── ipb_compiler/
│   ├── foundation_db/                          # SQLite schema & deterministic DB builders
│   ├── layer0_doctrine/                        # TC 7-100.2 DOCTEMPs, CALL 11th ACR priors, MIL-STD-2525D SVG engine
│   ├── layer1_terrain/ → layer6_campaign/      # DEM adapter, MC/AA corridors, SITTEMP DAG solver, BDA campaign state
│   ├── layer7_workbench/                       # Client physics plugins (cohort physics, DEM fans, ISV >18° edge, sandbox)
│   ├── layer8_catalog/ & layer9_rubric/        # 11x17 Threat Template Catalog builder & 100-pt automated QA rubric
│   └── tactics_engine/                         # AB2/CMBS constants, Micro-IV 6-band hull-down solver, geodesic paths
├── out/wargame_reports/                        # Pre-compiled Stage 0-2 JSON packs (rebuilds HTML/PWA in ~15s without raw GeoTIFFs!)
├── scripts/                                    # Stage 0-3 compiler CLI scripts & qualification runners
├── tests/                                      # Automated unittest suites (kinematics, cohort physics, DOM/MGRS/PWA QA)
└── docs/                                       # Deep-dive compiler architecture guide, Master UI Spec & iPhone install guide
```

---

## 6. Local Build & Verification Quickstart

Because the three compiled terrain/march/intel JSON packs are included in `out/wargame_reports/`, you can **recompile the entire Desktop TOC Workbench, Mobile Field Edition, iPhone Simulator, and Offline PWA in ~15 seconds** without needing the multi-gigabyte raw GeoTIFF LiDAR rasters:

```bash
# 1. Install lightweight Python dependencies (NumPy, SciPy, Pillow)
python3 -m pip install -r requirements.txt

# 2. Recompile Desktop Slider.html, Mobile.html, iphone_simulator.html, and pwa/
python3 scripts/build_northern_march_slider_app.py

# 3. Preview locally at http://127.0.0.1:8791/OPFOR_Northern_Approach_March_Slider.html
#    or http://127.0.0.1:8791/iphone_simulator.html
python3 -m http.server 8791 --bind 127.0.0.1 --directory out/wargame_reports
```

### Run the Automated Physics, Kinematics & Workbench QA Suites
*(Requires `node` on `PATH` for headless V8 simulation of all 463 vehicles across `20×–300×` playback; Google Chrome optional for headless GPU rendering tests.)*

```bash
python3 -m unittest tests.test_step1_cohort_physics tests.test_workbench_phase5 tests.test_vehicle_kinematics -v
```

See [`docs/ARCHITECTURE_AND_COMPILER_GUIDE.md`](docs/ARCHITECTURE_AND_COMPILER_GUIDE.md) for a full technical walkthrough of the 7-layer compiler, Lorenzo LiDAR compression, surveyed-pass spline solver, and non-holonomic vehicle kinematics.
