# Master UI / UX Specification (v28): Minimalist Full-Bleed Field Instrument

> [!IMPORTANT]
> This blueprint locks every decision from our **Levels 1 → 6** design walkthrough for [OPFOR_Northern_Approach_March_Slider.html](file://out/wargame_reports/OPFOR_Northern_Approach_March_Slider.html). Open the companion **1:1 Interactive Prototype** ([ntc_workbench_v28_blueprint_preview.html](file://out/qa_artifacts/ntc_workbench_v28_blueprint_preview.html)) to click through the exact capsules, 2-line-card Scenario popover, `/` spatial search, `560px` bottom transport pill, floating Right-Edge Inspector, and `Titanium ◐ Vellum` Day/Night switch before we execute the production build.

---

## 1. Locked Design Decisions (Levels 1 → 6)

| Level | Subsystem | Locked Architecture |
| :--- | :--- | :--- |
| **L1–L2** | **Viewport & Chrome Budget** | **`100vw × 100vh` Full-Bleed Map Canvas** touching all 4 window edges (`~93%` unobstructed terrain on load). **Zero** permanent left/right sidebars; **zero** full-width header or footer bars. |
| **L4A** | **Top-Left Capsule** | Floating `12px` from top-left: **(1) Active Scenario / COA Trigger** (`TAA North · COA 1A: Central Razish · 21st APC ▾`) opening a light-dismiss popover, paired with **(2) Unified `Jump / Search [/]` Trigger** (`9` 1-click Corridor Bookmark tiles + live instant filter across `30 Passes`, `43 Serials`, and `11S MGRS`). |
| **L4A** | **Top-Right Capsule** | Floating `12px` from top-right: **`Forces ▾`** (`TC 7-100.2` OoM, Defile Gates, SALUTE), **`Layers ▾`** (`5` Staff Role Presets, `81st ISV >18° Edge`, Basemap/Imagery, Overlays), **`Wargame ▾`** (`BDA`, `FLOT`, `Sentinels`, `Kill EW`, `SPOTREP`, `DSM Export`, spatial tool triggers), **`Marey [3]`** & **`Story [4]`** floating-sheet toggles, **Collapsible Telemetry (`463v · 28.4km · HIT−1:52 ▾`)**, and **`Titanium ◐ Vellum`** theme toggle. |
| **L3–L4B** | **Bottom-Center Transport Pill** | **`~560px` Ultra-Minimal Floating Pill** (`14px` off bottom-center, leaving bottom map corners bare): `Play/Pause` primary switch, speed selector (`1×..300×`), horizon scrubber with milestone ticks (`Rec`, `LD`, `Fork`, `PAAs`, `Hit`, `2E`) & defile-heat hairline, and tabular `H-Clock`. |
| **L3–L4B** | **Marey & 8-Beat Story Sheets** | Closed by default; toggling `Marey [3]` opens a sleek floating **Marey / Gate Accordion Sheet** anchored cleanly above the transport pill (`1:1` time-cursor synced); toggling `Story [4]` opens a compact floating **Briefing Beat Card** (`Prev / Next / Pointers`). |
| **L3A** | **Direct-On-Map Manipulation** | **Click Pass/Unit:** inline Inspector actions (`Drop 40m FASCAM`, `Jump to Lead Arrival`, `Follow Unit`, `Place Javelin`). **Right-Click Terrain:** clean tactical context menu (`Measure LOS`, `Drop Blue OP Viewshed`, `Log Enemy SPOTREP`, `Javelin / TLS-BCT Pin`, `Audit Blue CP DF`). |
| **L3B** | **Hover vs. Click Inspection** | **Glance-on-Hover:** compact 2-column **Swiss Spec-Slip** next to cursor (`Disposition`, `Task`, `Purpose`) + sibling platoon rings & destination vector. **Click:** floating **Right-Edge Inspector Sheet** (`~316px` wide, tucked below Top-Right Capsule) with interactive controls + **SVG bare-earth LiDAR cross-sections** on Passes (suppressing duplicate hover on the inspected entity). |
| **L5A** | **On-Map Cartography & Zoom** | **Quiet `1px` Architectural Callout Flags** (neutral surface + `3.5px` force-allegiance edge pip + NATO APP-6 symbol) for units; **clean haloed typography** (`paint-order: stroke`) for terrain passes; **Automatic Semantic Zoom** (`BNs` at theater → `Companies` mid-zoom → `Platoons, hulls, ruts & ]---[ LiDAR brackets` at tactical zoom). |
| **L5B** | **Popover Internal Controls** | **Descriptive 2-Line Button Cards** inside the Scenario/COA popover (separate readable `Origin`, `Corridor`, `Doctrine`, and `4-BTG Variant` 2-line button rows with crisp subtitles—restyled cleanly in monochrome `1px` hairlines without multi-paragraph prose walls or rainbow fills). |
| **L6** | **Paired Day/Night Materiality** | **Default `Anodized Titanium`:** `#161615` warm carbon-graphite (zero blue-slate), `1px` `#33332F` hairlines, `2–3px` corners, `#ECEAE3` tabular numerals, single `#E04F16` Signal Vermilion focal accent. **1-Click `Swisstopo Warm Vellum`:** `#F3EFE6` archival map paper, `#161614` carbon ink, `#C8C0B0` survey rules, Swiss Carmine `#B83227` & Prussian Blue `#1F4E70` (auto-syncing map style with manual override preserved). |

---

## 2. Viewport Spatial Map

```mermaid
flowchart TB
    subgraph CANVAS["100vw x 100vh Full-Bleed Fort Irwin Canvas (~93% Unobstructed Terrain)"]
        direction TB
        subgraph TOP["Floating Corner Capsules (12px Inset — Zero Full-Width Header)"]
            TL["Top-Left Capsule<br/>[Scenario / 12-COA 2-Line Popover ▾] + [Jump / Search /]"]
            TR["Top-Right Capsule<br/>[Forces ▾] [Layers ▾] [Wargame ▾] | [Marey] [Story] | [463v · HIT-1:52 ▾] [◐]"]
        end

        MID["Map Stage: Quiet 1px Unit Flags (3.5px Pip + NATO Icon) · Haloed Pass Labels<br/>Glance-on-Hover Swiss Spec-Slip · Right-Click Spatial Menu"]
        INSP["On-Click Floating Right-Edge Inspector (~316px)<br/>Pass LiDAR SVG Cross-Section · Inline FASCAM / Follow / Platoon Chips"]

        subgraph BOT["Bottom Floating Controls (Bare Map Corners — Subtle Scale/MGRS Line Only)"]
            SHEETS["Optional Floating Marey Sheet [3] / Briefing Beat Card [4] (Hidden Until Toggled)"]
            PILL["~560px Bottom-Center Transport Pill<br/>[▶ Play] [30x] [────●────────── Milestones + Defile Heat] [H+02:14]"]
        end
    end

    TL -.-> MID
    TR -.-> INSP
    MID -.-> SHEETS --> PILL
```

---

## 3. Zero-Regression Feature & Test Contract (`111 / 111` Unit Tests)

> [!NOTE]
> Every single existing capability, keyboard shortcut (`Space`, `1–4`, `F`, `B`, `G`, `H`, `V`, `W`, `/`), Step 1–4 physics/rehearsal extension (`ext_step1..ext_step4`), DOM element ID bound by automated tests, and `window.*` programmatic QA hook (`setOriginMode`, `setEcoa`, `setBtgVariant`, `setMarchMinute`, `inspectRolloverAtWorld`, `selectPassOrGate`, `applyRolePreset`, `setSpotrep`, etc.) remains **100% intact** while reorganizing the visual shell, CSS token system, canvas pill renderer, and popover layout.

### Proposed Execution Plan (Once You Approve)
1. **Wave 1 — CSS Design System, Floating Capsule Shell & Popover/Sheet Architecture (`scripts/build_northern_march_slider_app.py`):**
   - Implement scoped `data-ui-theme="titanium" | "vellum"` tokens, `100vw × 100vh` full-bleed `#mapCanvas`, floating Top-Left & Top-Right capsules, light-dismiss popovers (`Scenario/COA` with 2-line descriptive cards, `/` Unified Bookmark+Pass+Unit+MGRS Search, `Forces`, `Layers`, `Wargame`, `Telemetry`), `~560px` bottom-center transport pill, floating `Marey [3]` & `Story [4]` sheets, and floating Right-Edge Click Inspector with **Pass Bare-Earth LiDAR SVG Cross-Sections**.
2. **Wave 2 — Canvas Cartography Upgrade & Swiss Spec-Slip Rollover (`scripts/build_northern_march_slider_app.py` + `ext_step2_dem_envelopes.py`):**
   - Upgrade canvas unit badges from multi-colored rounded pills to **quiet `1px` architectural flags (`3.5px` force pip + crisp NATO symbol)** and terrain passes to **clean haloed typography**, wire automatic semantic zoom (`BN → Co → Plt/Hull`), restyle `#unitRolloverHud` into the 2-column Swiss Spec-Slip, and suppress duplicate hover when an entity is locked in the Right-Edge Inspector.
3. **Wave 3 — Live `.mp4` Screen-Recording QAQC (`Titanium` & `Vellum`), `111+` Unit Tests & Automatic Outlook `.zip` Draft Refresh:**
   - Record and directly watch live `1080p` `.mp4` clips testing popover interactions, `/` search, `Titanium ↔ Vellum` switch, rollover vs. click Inspector, and full `300×` playback (`0` overlaps, `0` clipping, `111+/111+` tests PASS), then rebuild `OPFOR_Northern_Approach_March_Workbench_81MBCT.zip` and refresh your open Outlook draft.
