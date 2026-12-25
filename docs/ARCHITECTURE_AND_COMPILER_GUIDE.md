# Architecture & Compiler Engineering Guide

## 1. Design Philosophy
Most military IPB products are static slides drawn manually over screenshots. When an S2 or S3 asks *"What changes if Red commits an IFV BTG instead of a wheeled APC BTG?"*, *"Where is the 2nd-echelon artillery battery at H+4:09?"*, or *"If a scout team spots 6 BTRs at 11S NV 512 184 at 06:15, where can they reach in 30 minutes?"*, static slides cannot answer.

This repository treats **Intelligence Preparation of the Battlespace (IPB)** as a deterministic, multi-stage **compiler**:
1. **Relational Doctrine & Equipment Truth (`db/ntc_ipb_foundation.sqlite`):** Encodes `TC 7-100.2` / `ODIN VOA` BTG tables of organization, platform dimensions, turn radii, thermal optics tiers, smoke systems, `60` Blue NAIs, `6` Red PAAs, and `30` LiDAR-audited mountain passes.
2. **Multi-Resolution Bare-Earth Terrain (`northern_march_terrain_pack.json`):** Compresses `2m` / `4m` bare-earth LiDAR patches (`Barium / Bravo / Alpha / Granite`, `Razish`, `Whale Gap`) and a theater-wide `100m` decimeter DEM + Fort Irwin GIS roads/buildings/playas into a self-contained JSON payload using a **2D Lorenzo predictor + DEFLATE** codec (decoded client-side via browser `DecompressionStream`).
3. **24-Scenario Spatio-Temporal Trajectory & Micro-IV BP Solver (`northern_march_event_template.json`):** Solves `12 COAs × 2 Origins` (`OPORD` TAA North vs `NTC` Shoulder AA) × `Standard (50m) / Dispersed (100m)` spacing, including 6-band hull-down / turret-down fighting pits, reverse-slope mortar/AT hides, shoot-and-scoot artillery bays, and 500–2,000m visual-contact dismount belts.
4. **Zero-CDN Single-File HTML / Offline PWA Compiler (`scripts/build_northern_march_slider_app.py`):** Fuses the stage packs + `layer7_workbench` physics extensions into standalone zero-dependency HTML applications (`OPFOR_Northern_Approach_March_Slider.html` for Desktop TOCs and `pwa/index.html` for iPhones/iPads).

---

## 2. Stage-by-Stage Pipeline & Rebuilding from Raw GIS Rasters

### Fast Path (Included in Repo — No External GeoTIFFs Needed)
`out/wargame_reports/` includes the pre-baked Stage 0–2 JSON packs:
- `northern_march_terrain_pack.json` (`6.8 MB`)
- `northern_march_event_template.json` (`26 MB`)
- `northern_march_intel_pack.json` (`602 KB`)
- `lidar_microterrain_200m_grids.npz` (`696 KB`)

Running `python3 scripts/build_northern_march_slider_app.py` executes **Stage 3** directly, including the **`v39` 20m bare-earth LiDAR + surveyed GIS pass-road Dijkstra spline refiner (`_refine_axes_on_fine_lidar`)**, producing:
- `out/wargame_reports/OPFOR_Northern_Approach_March_Slider.html` (`~40.4 MB` Desktop TOC edition)
- `out/wargame_reports/OPFOR_Northern_Approach_March_Mobile.html` (`~11.8 MB` Mobile Field edition)
- `out/wargame_reports/pwa/` (Offline iPhone/iPad Progressive Web App + Service Worker)
- `out/wargame_reports/iphone_simulator.html` (`393 × 852 pt` `3×` Super-Retina iPhone 16 Pro simulator)

### Full Raw-Raster Rebuild (Optional — If You Have Fort Irwin / USGS GeoTIFFs)
If you have the local GeoTIFF DEMs (`NTC_Raven_Special_4m.tif` and `NTC_Expanded_Master_DEM_50k.tif`), point `FORT_IRWIN_GIS_DIR` at your raster directory:

```bash
export FORT_IRWIN_GIS_DIR=/path/to/fort_irwin_terrain/data
python3 scripts/build_march_terrain_tilepack.py
python3 scripts/run_northern_march_event_template.py
python3 scripts/build_march_intel_wargame_pack.py
python3 scripts/build_northern_march_slider_app.py
```

---

## 3. Pass Routing, Personal Spacing Bubbles & Non-Holonomic Kinematics (`v39–v41`)

1. **Fine-LiDAR + Surveyed-Road Pass Refinement (`_refine_axes_on_fine_lidar`):**
   - Coarse `400 m` A* segments near mountain passes can clip canyon spurs (e.g., cutting `198 m` west of the Barium Pass road across an `18.4°` boulder spur).
   - At compile time, `_refine_axes_on_fine_lidar` reconstructs a `20 m` bare-earth elevation/slope/TPI grid fused with surveyed GIS `msrs` and `roads_minor`, solves minimum-cost valley/road paths across every pass window, feather-splices transitions over `360 m`, runs 14 road-locked curvature-smoothing passes onto uniform `80 m` spline vertices, and raycasts perpendicular `w_left_m` / `w_right_m` traversable half-widths.
2. **Multi-Serial Personal Spacing Bubbles, Frame-Rate-Invariant Pass Flow & Corridor-Spline Catch-Up (`deconflictCorridorAxisBubbles` + `projectXYToAxisS`):**
   - Enforces a time-invariant FIFO convoy bubble of **`22.5 m` intra-serial** and **`26.5 m` inter-serial** in `(s_km, lat_m)` coordinates across all active serials sharing an axis, while macro-chord lateral normals in wide (`>260 m`) basins prevent parallel-offset loops (`1 - kappa * lat < 0`) on wide flank formations.
   - Inside narrow (`<270 m`) passes, platoon bounding clocks smoothly converge onto disciplined single-file convoy flow (`wOpenBound`), backed by frame-rate-invariant (`60Hz` / `120Hz` ProMotion) overwatch braking (`stationarySlotHold`) and **corridor-spline waypoint catch-up (`projectXYToAxisS`)** so lagging vehicles follow valley/road splines around mountain bends rather than cutting straight chords.
3. **120Hz VSync Frame Pacing, Retina Multi-Scale Mipmap Hillshading & Smoked Sapphire Liquid Glass (`v38–v41`):**
   - Base terrain relief (`1840 × 1200` Eduard Imhof 3-azimuth Swiss-Topo hillshade with 3-level trilinear mipmaps + `5m` Alpha/Barium/Granite LiDAR), `90,000+` vector contour/road curves, and `248 × 176` anti-aliased `2m/5m` LiDAR micro-contours are cached in a `1.68×` overscanned offscreen GPU tile (`_baseMapRasterCache`), turning interactive pan/pinch frames into a single `<0.1 ms` `drawImage` blit plus live tactical symbols (`~0.8–1.3 ms` total frame time at `3×` DPR).
   - Floating HUD capsules render through a dedicated WebGL refractive lens pass (`#liquidGlassCanvas`) with Snell's-law edge refraction, RGB chromatic dispersion, specular rim highlights, and spring-physics bottom sheets.
