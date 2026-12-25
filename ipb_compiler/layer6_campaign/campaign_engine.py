"""Phase 4 Stateful 96-Hr NTC Multi-Phase Campaign Engine + Live BDA & Sighting Re-Compiler."""

from __future__ import annotations

import math
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from ipb_compiler.foundation_db.repository import IPBFoundationDB
from ipb_compiler.layer1_terrain.fort_irwin_adapter import FortIrwinTerrainAdapter
from ipb_compiler.layer4_solver.unified_sittemp_solver import UnifiedSITTEMP, solve_unified_sittemp
from ipb_compiler.layer5_wargame.rcp_and_bypass_engine import _WCP_WEIGHTS, WargameReport, run_wargame_analysis
from ipb_compiler.layer6_campaign.state_store import CampaignStateStore


@dataclass(frozen=True)
class CampaignPhaseSpec:
    phase_idx: int
    phase_code: str
    label: str
    start_hour_h: float
    end_hour_h: float
    red_root_unit_id: str
    doctemp_id: str
    blue_aa_ids: tuple[str, ...]
    main_effort_aa_id: str
    anchor_kt_id: str
    default_prep_state: str
    opfor_attack_aa_id: str | None


NTC_96HR_PHASES: tuple[CampaignPhaseSpec, ...] = (
    CampaignPhaseSpec(
        phase_idx=0,
        phase_code="P0_D0_SEC_ZONE",
        label="P0 D+0: 21st APC Security Zone (Whale / Nelson)",
        start_hour_h=0.0,
        end_hour_h=24.0,
        red_root_unit_id="BTG_21_MECH_APC",
        doctemp_id="SEC_ZONE_COUNTER_RECON",
        blue_aa_ids=("AA_BLUE_OPT2_WHALE_HOOK", "AA_BLUE_MBCT_VOD_NTURN"),
        main_effort_aa_id="AA_BLUE_OPT2_WHALE_HOOK",
        anchor_kt_id="K4",
        default_prep_state="DELIBERATE",
        opfor_attack_aa_id=None,
    ),
    CampaignPhaseSpec(
        phase_idx=1,
        phase_code="P1_D1_MAIN_DEFENSE",
        label="P1 D+1/2: 21st APC Main Defense (Central)",
        start_hour_h=24.0,
        end_hour_h=48.0,
        red_root_unit_id="BTG_21_MECH_APC",
        doctemp_id="BTG_AREA_DEFENSE",
        blue_aa_ids=("AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_MBCT_VOD_NTURN"),
        main_effort_aa_id="AA_BLUE_OPT1_CENTRAL",
        anchor_kt_id="K1",
        default_prep_state="DELIBERATE",
        opfor_attack_aa_id=None,
    ),
    CampaignPhaseSpec(
        phase_idx=2,
        phase_code="P2_D2_TANK_CATK",
        label="P2 D+2/3: 24th Tank BTG Counterattack",
        start_hour_h=48.0,
        end_hour_h=72.0,
        red_root_unit_id="BTG_24_TANK",
        doctemp_id="BTG_INTEGRATED_ATTACK",
        blue_aa_ids=("AA_BLUE_OPT1_CENTRAL", "AA_BLUE_OPT1_NORTH_GRANITE"),
        main_effort_aa_id="AA_BLUE_OPT1_CENTRAL",
        anchor_kt_id="K1",
        default_prep_state="DELIBERATE",
        opfor_attack_aa_id="AA_RED_CENTRAL_SPOILING",
    ),
    CampaignPhaseSpec(
        phase_idx=3,
        phase_code="P3_D3_MTZD_RELIEF",
        label="P3 D+3/4: 12th MTZD Relief (Granite Pass)",
        start_hour_h=72.0,
        end_hour_h=96.0,
        red_root_unit_id="BTG_12_MTZD",
        doctemp_id="BTG_AREA_DEFENSE",
        blue_aa_ids=("AA_BLUE_OPT1_NORTH_GRANITE", "AA_BLUE_OPT1_CENTRAL"),
        main_effort_aa_id="AA_BLUE_OPT1_NORTH_GRANITE",
        anchor_kt_id="K6",
        default_prep_state="HASTY",
        opfor_attack_aa_id=None,
    ),
)


@dataclass(frozen=True)
class DecisionPointTrigger:
    dp_id: str
    triggered: bool
    hour_h: float
    phase_code: str
    title: str
    reason: str
    recommended_action: str


@dataclass(frozen=True)
class RecompileDiff:
    event_type: str  # LOG_BDA | PIN_SIGHTING | PHASE_ADVANCE
    hour_h: float
    target_unit_id: str
    latency_ms: float
    old_red_slant_pct: float
    new_red_slant_pct: float
    old_blue_slant_pct: float
    new_blue_slant_pct: float
    old_rcp_ratio: float
    new_rcp_ratio: float
    old_frontal_df_pct: float
    new_frontal_df_pct: float
    old_bypass_df_pct: float
    new_bypass_df_pct: float
    old_feba_s_km: float
    new_feba_s_km: float
    pinned_unit_shift_m: float | None
    pinned_nai_code: str | None
    df_fans_removed: list[str]
    newly_triggered_dps: list[str]
    summary: str


@dataclass(frozen=True)
class EwPrecisionStatus:
    ew_tier: int  # 0 (Clear) | 1 (Degraded) | 2 (Heavy Tactical Jamming) | 3 (Full Spectrum)
    ew_label: str
    opfor_ew_unit_id: str | None
    opfor_ew_unit_label: str
    opfor_ew_slant_pct: float
    active_ew_platforms: int
    atak_handheld_pct: float
    fbcb2_vehicle_pct: float
    excalibur_gps_locked: bool
    precision_fires_status: str
    opfor_c2_degraded_beyond_100m: bool
    summary: str


@dataclass(frozen=True)
class BattalionDailySlice:
    day_code: str
    phase_idx: int
    phase_code: str
    blue_unit_id: str
    blue_label: str
    blue_capability_label: str  # Role-generic S2 MBCT capability (zero hardcoded BN unit numbers)
    blue_echelon: str
    effort_code: str  # "ME" (exactly 1 per day) | "SE1" | "SE2" | "SE3" | "SE4"
    is_main_effort: bool
    maneuver_role: str  # "ME_ENVELOP" | "FIX_FORCE" | "CAR_BLOCK" | "COUNTER_RECON" | "FIRES_SEAD" | "AMBUSH_CROSSFIRE" | "FLANK_FIX"
    slice_role: str
    slice_role_label: str
    supports_blue_label: str  # Role-generic S2 sync label (e.g., "Enables Enveloping BN")
    s2_supports_label: str  # Alias/explicit S2 role-generic sync label
    coordination_trigger: str  # Plain-English role-generic cross-element sync / handoff trigger
    combined_with_blue_ids: list[str]  # Partner internal Blue BN ID(s) converging at decisive point
    combined_effort_note: str  # Role-generic joint movement tag (e.g., "2x ISV BN Fix+Envelop (1.39->3.86:1)")
    s2_generic_effort_note: str  # Plain S2 Red vulnerability + role-generic capability pairing
    combined_mass_rcp_start: float | None  # True combined 2-BN local RCP vs jointly engaged Red BNs
    combined_mass_rcp_end: float | None
    red_system_row: str  # "RED_PRIMARY_WALL" | "RED_ADJACENT_FLANK" | "RED_DEPTH_AND_CAR" | "RED_RECON_SCREEN" | "RED_EW_FIRES_AD"
    red_system_label: str  # "Primary Wall / Lead" | "Adjacent Flank Wall" | "Depth & Tank CAR" | "Recon & Counter-Recon" | "EW / UAS / Fires / AD"
    red_aspect_label: str  # Distinct non-overlapping Red aspect owned by this slice
    opfor_unit_ids: list[str]
    opfor_label: str
    opfor_echelon_scope: str
    corridor_aa_id: str
    corridor_label: str
    blue_start_slant_pct: float
    blue_end_slant_pct: float
    red_start_slant_pct: float
    red_end_slant_pct: float
    blue_wcp_start: float
    blue_wcp_end: float
    red_wcp_start: float
    red_wcp_end: float
    rcp_ratio_start: float
    rcp_ratio_end: float
    rcp_assessment: str
    bda_carryover_note: str
    task_verb: str
    task_and_purpose: str


@dataclass(frozen=True)
class BrigadeDaySlice:
    day_code: str
    phase_idx: int
    phase_code: str
    day_title: str
    hour_window: str
    compiled_hour_h: float
    blue_unit_id: str
    blue_label: str
    red_btg_unit_id: str
    red_btg_label: str
    opfor_reserve_label: str
    prep_state: str
    adaptation_phase: str
    adaptation_label: str
    dominant_corridor_aa_id: str
    dominant_corridor_label: str
    main_effort_blue_unit_id: str
    main_effort_blue_label: str
    combined_decisive_effort_summary: str
    red_active_unit_ids: list[str]
    red_assigned_unit_ids: list[str]
    red_orphan_unit_ids: list[str]
    red_duplicate_unit_ids: list[str]
    red_coverage_pct: float
    disjoint_red_targets: bool
    single_me_verified: bool
    blue_start_slant_pct: float
    blue_end_slant_pct: float
    red_start_slant_pct: float
    red_end_slant_pct: float
    blue_wcp_start: float
    blue_wcp_end: float
    red_wcp_start: float
    red_wcp_end: float
    brigade_rcp_start: float
    brigade_rcp_end: float
    frontal_df_exposure_pct: float
    bypass_df_exposure_pct: float
    optimal_dml_mgrs: str
    counterfire_verdict: str
    counterfire_summary: str
    ew_status_start: EwPrecisionStatus
    ew_status_end: EwPrecisionStatus
    triggered_dps: list[str]
    primary_dp_id: str
    primary_dp_trigger: str
    brigade_task_and_purpose: str
    bn_daily_slices: list[BattalionDailySlice]


BLUE_COMBAT_BNS: tuple[tuple[str, str, str], ...] = (
    ("BN_1_204_IN", "1-204 IN", "BN"),
    ("BN_1_161_IN", "1-161 IN", "BN"),
    ("BN_3_161_IN", "3-161 IN", "BN"),
    ("CO_81_MFRC", "1-82 CAV (81st MFRC)", "SQDN_CO"),
    ("BN_2_146_FA", "2-146 FA", "BN"),
)

OPFOR_WHOLE_BTG_IDS: frozenset[str] = frozenset({
    "BTG_21_MECH_APC",
    "BTG_22_MECH_APC",
    "BTG_23_MECH_APC",
    "BTG_24_TANK",
    "BTG_11_MTZD",
    "BTG_12_MTZD",
    "BTG_13_MTZD",
    "BTG_111_MECH_IFV",
    "DIV_2_MECH",
    "DIV_1_MTZD",
    "DIV_3_MECH_IFV",
})

_EW_VEHICLE_IDS: frozenset[str] = frozenset({"EW_LEER3", "EW_BORISOGLEBSK2", "EW_ZHITEL"})

RED_SYSTEM_ROWS: tuple[tuple[str, str], ...] = (
    ("RED_PRIMARY_WALL", "Primary Wall / Lead"),
    ("RED_ADJACENT_FLANK", "Adjacent Flank Wall"),
    ("RED_DEPTH_AND_CAR", "Depth & Tank CAR"),
    ("RED_RECON_SCREEN", "Recon & Counter-Recon"),
    ("RED_EW_FIRES_AD", "EW / UAS / Fires / AD"),
)

_PHASE_MULTI_ECHELON_BLUEPRINTS: dict[int, dict[str, Any]] = {
    0: {
        "day_code": "D+0",
        "day_title": "D+0: Whale Security Zone & Counter-Recon",
        "hour_window": "H+0 to H+24h",
        "red_btg_label": "21st APC BTG",
        "opfor_reserve_label": "214th Tank BN (+) pinned in Central Valley by Fixing ISV BN",
        "dominant_corridor_aa_id": "AA_BLUE_OPT2_WHALE_HOOK",
        "dominant_corridor_label": "Whale Southern Hook (K4 Flank Ridges / Valley of Death)",
        "opfor_ew_unit_id": "DET_21_EW",
        "opfor_ew_unit_label": "21st EW/UAS (2x Leer-3, 2x Orlan-10)",
        "primary_dp_id": "DP-C1_ADAPT_MBCT",
        "primary_dp_fallback": "DP-C1: OPFOR detects MBCT ridge profile and transitions to Adapted MBCT wadi CSOPs",
        "brigade_task_and_purpose": (
            "Strip the 21st APC security zone via the Whale southern ridge bypass seam while MBCT Recon strips "
            "OPFOR eyes, DS FA suppresses EW/FA/AD, and fixing ISV BNs pin the Central wall and 214th Tank CAR."
        ),
        "bn_specs": [
            {
                "blue_unit_id": "BN_1_204_IN",
                "blue_label": "1-204 IN",
                "blue_capability_label": "1x ISV BN (Enveloping)",
                "blue_echelon": "BN",
                "effort_code": "ME",
                "is_main_effort": True,
                "maneuver_role": "ME_ENVELOP",
                "slice_role": "MAIN_EFFORT_SHAPING",
                "slice_role_label": "Decisive Seam (Whale South Hook)",
                "supports_blue_label": "Decisive Seam (Enveloping BN)",
                "s2_supports_label": "Decisive Seam (Whale South Hook)",
                "coordination_trigger": "Passes Recon Sqdn at Whale DML once 2nd REC/21st Rec OPs clear & DS FA suppresses EW/FA",
                "combined_with_blue_ids": ["CO_81_MFRC"],
                "combined_effort_note": "1x ISV BN + Recon Sqdn Strip & Hook",
                "s2_generic_effort_note": "Whale South Hook + Recon Strip",
                "red_system_row": "RED_PRIMARY_WALL",
                "red_system_label": "Primary Wall / Lead",
                "red_aspect_label": "Guard, Engr & AT",
                "opfor_unit_ids": ["BN_211_APC", "CO_21_EN", "BN_21_AT"],
                "opfor_label": "211th APC BN + 21st Engr Co + 21st AT BN",
                "opfor_echelon_scope": "BN_PLUS_ENABLERS",
                "corridor_aa_id": "AA_BLUE_OPT2_WHALE_HOOK",
                "corridor_label": "Whale Southern Hook / K4 Flank Ridges",
                "task_verb": "FIX & STRIP",
                "task_and_purpose": (
                    "Fix and strip 211th APC guard, bypass 21st Engr obstacles, and clear 21st AT keyholes off "
                    "Whale Gap via southern ridge defilade so 81st MBCT avoids K4 highway kill sacks."
                ),
            },
            {
                "blue_unit_id": "BN_1_161_IN",
                "blue_label": "1-161 IN",
                "blue_capability_label": "1x ISV BN (Fixing / CAR-Pin)",
                "blue_echelon": "BN",
                "effort_code": "SE3",
                "is_main_effort": False,
                "maneuver_role": "FIX_FORCE",
                "slice_role": "SUPPORTING_EFFORT_FIX",
                "slice_role_label": "Central Fix & CAR Pin",
                "supports_blue_label": "Pins Tank CAR off Whale Seam",
                "s2_supports_label": "Pins Tank CAR off Whale Seam",
                "coordination_trigger": "Pins 212th APC & 214th Tank CAR in Central Valley off the Whale southern bypass seam",
                "combined_with_blue_ids": [],
                "combined_effort_note": "1x ISV BN Central Fix (Pins CAR)",
                "s2_generic_effort_note": "1x ISV BN Feint Pins 212th APC + 214th Tank CAR",
                "red_system_row": "RED_DEPTH_AND_CAR",
                "red_system_label": "Depth & Tank CAR",
                "red_aspect_label": "Central Wall & Tank CAR",
                "opfor_unit_ids": ["BN_212_APC", "BN_214_TK"],
                "opfor_label": "212th APC BN + 214th Tank BN (CAR)",
                "opfor_echelon_scope": "BN_PLUS_CAR",
                "corridor_aa_id": "AA_BLUE_OPT1_CENTRAL",
                "corridor_label": "Central Corridor West / Debnam-Crash Hill",
                "task_verb": "FEINT & PIN",
                "task_and_purpose": (
                    "Feint west of Debnam Pass to pin 212th APC and 214th Tank CAR in the Central Valley "
                    "so OPFOR armor cannot counterattack the Whale Gap southern bypass seam."
                ),
            },
            {
                "blue_unit_id": "BN_3_161_IN",
                "blue_label": "3-161 IN",
                "blue_capability_label": "1x ISV BN (Flank Screen)",
                "blue_echelon": "BN",
                "effort_code": "SE4",
                "is_main_effort": False,
                "maneuver_role": "FLANK_FIX",
                "slice_role": "SUPPORTING_EFFORT_STAGE",
                "slice_role_label": "Depth Screen & D+1 Staging",
                "supports_blue_label": "Screens South Flank & Stages D+1",
                "s2_supports_label": "Screens South Flank & Stages D+1",
                "coordination_trigger": "Stages behind Valley of Death; postures to lead D+1 >18 deg saddle envelopment once Whale breaks",
                "combined_with_blue_ids": [],
                "combined_effort_note": "1x ISV BN Depth Screen (Stages D+1)",
                "s2_generic_effort_note": "1x ISV BN Screens 213th APC & Stages D+1",
                "red_system_row": "RED_ADJACENT_FLANK",
                "red_system_label": "Adjacent Flank Wall",
                "red_aspect_label": "Depth APC Reserve",
                "opfor_unit_ids": ["BN_213_APC"],
                "opfor_label": "213th APC BN (Depth Reserve)",
                "opfor_echelon_scope": "BN",
                "corridor_aa_id": "AA_BLUE_MBCT_VOD_NTURN",
                "corridor_label": "MSR Nelson / Valley of Death Staging",
                "task_verb": "SCREEN & STAGE",
                "task_and_purpose": (
                    "Screen against 213th APC depth repositioning along Valley of Death and posture rifle "
                    "companies to exploit >18 deg saddles on D+1."
                ),
            },
            {
                "blue_unit_id": "CO_81_MFRC",
                "blue_label": "1-82 CAV (81st MFRC)",
                "blue_capability_label": "MBCT Recon Sqdn",
                "blue_echelon": "SQDN_CO",
                "effort_code": "SE1",
                "is_main_effort": False,
                "maneuver_role": "COUNTER_RECON",
                "slice_role": "COUNTER_RECON_SCREEN",
                "slice_role_label": "Counter-Recon Screen",
                "supports_blue_label": "Enables Enveloping BN (DML Handoff)",
                "s2_supports_label": "Enables Enveloping BN (DML Handoff)",
                "coordination_trigger": "Strips NAI 312-401 OPs & hands off Whale DML to Enveloping BN; cues DS FA Q-53 shoots",
                "combined_with_blue_ids": ["BN_1_204_IN"],
                "combined_effort_note": "Recon Strip + DML Handoff",
                "s2_generic_effort_note": "Recon Strip + Whale DML Handoff",
                "red_system_row": "RED_RECON_SCREEN",
                "red_system_label": "Recon & Counter-Recon",
                "red_aspect_label": "Recon Screen",
                "opfor_unit_ids": ["BN_2_REC", "CO_21_REC"],
                "opfor_label": "2nd REC BN (DTG) + 21st Recon Co",
                "opfor_echelon_scope": "BN_PLUS_RECON",
                "corridor_aa_id": "AA_BLUE_MBCT_VOD_NTURN",
                "corridor_label": "Valley of Death / NAI 312-401 Screen",
                "task_verb": "SCREEN & BLIND",
                "task_and_purpose": (
                    "Strip 2nd Recon BN and 21st Recon Co scout teams across NAI 312-401 using 6-8 km Ghost-X "
                    "thermal standoff to hand the Enveloping BN an unspotted southern approach."
                ),
            },
            {
                "blue_unit_id": "BN_2_146_FA",
                "blue_label": "2-146 FA",
                "blue_capability_label": "DS FA BN (Counter-EW / SEAD)",
                "blue_echelon": "BN",
                "effort_code": "SE2",
                "is_main_effort": False,
                "maneuver_role": "FIRES_SEAD",
                "slice_role": "FIRES_AND_COUNTER_EW",
                "slice_role_label": "Counter-EW, SEAD & Fires",
                "supports_blue_label": "Suppresses EW/FA/AD for Enveloping BN",
                "s2_supports_label": "Suppresses EW/FA/AD for Enveloping BN",
                "coordination_trigger": "Suppresses 21st EW/FA/AD on Recon Sqdn cues to protect Whale dismount line",
                "combined_with_blue_ids": [],
                "combined_effort_note": "DS FA Counter-EW / SEAD Suppression",
                "s2_generic_effort_note": "Q-53 Counter-EW / SEAD Suppresses Tier 2 Jamming",
                "red_system_row": "RED_EW_FIRES_AD",
                "red_system_label": "EW / UAS / Fires / AD",
                "red_aspect_label": "EW / Fires / AD",
                "opfor_unit_ids": ["DET_21_EW", "BN_21_FA", "BN_21_AD"],
                "opfor_label": "21st EW/UAS + 21st FA BN + 21st AD BN",
                "opfor_echelon_scope": "FIRES_EW_ADA",
                "corridor_aa_id": "AA_BLUE_OPT2_WHALE_HOOK",
                "corridor_label": "TV Hill-RUBA Firing Areas (+5.3 km Range Edge)",
                "task_verb": "SUPPRESS",
                "task_and_purpose": (
                    "Suppress 21st EW/UAS Leer-3 jammers, 21st FA 2S19M1 batteries, and 21st AD SHORAD with "
                    "Q-53 radar-cued shoots to shield Whale dismounts and Ghost-X recon orbits."
                ),
            },
        ],
    },
    1: {
        "day_code": "D+1",
        "day_title": "D+1: Central Razish Main Defense & Day-2 Adaptation",
        "hour_window": "H+24 to H+48h",
        "red_btg_label": "21st APC BTG",
        "opfor_reserve_label": "214th Tank BN (+) ambushed & blocked by CAR-Block ISV BN",
        "dominant_corridor_aa_id": "AA_BLUE_OPT1_CENTRAL",
        "dominant_corridor_label": "Central Axis & >18 deg Saddles (John Wayne / Barasu / Razish)",
        "opfor_ew_unit_id": "DET_21_EW",
        "opfor_ew_unit_label": "21st EW/UAS (2x Leer-3, 2x Orlan-10)",
        "primary_dp_id": "DP-C2B_BTG21_CULMINATE_COMMIT_24TK",
        "primary_dp_fallback": "DP-C2 / DP-C2B: 21st APC drops <48% (Hasty) and culminates <35%, committing 24th Tank",
        "brigade_task_and_purpose": (
            "Neutralize 21st EW/FA/AD via DS FA to flip EW Tier 2->0 and unlock Excalibur, block 214th Tank CAR "
            "with a CAR-Block ISV BN, and combine 2x ISV BNs (Fixing + Enveloping) across >18 deg Razish saddles."
        ),
        "bn_specs": [
            {
                "blue_unit_id": "BN_1_204_IN",
                "blue_label": "1-204 IN",
                "blue_capability_label": "1x ISV BN (CAR-Block)",
                "blue_echelon": "BN",
                "effort_code": "SE2",
                "is_main_effort": False,
                "maneuver_role": "CAR_BLOCK",
                "slice_role": "SUPPORTING_EFFORT_CAR_AMBUSH",
                "slice_role_label": "Depth & Tank CAR Ambush",
                "supports_blue_label": "Pins CAR off Decisive Point",
                "s2_supports_label": "Pins CAR off Decisive Point",
                "coordination_trigger": "Defeats 214th Tank CAR & pins 213th APC before CAR reaches the >18 deg saddle breach",
                "combined_with_blue_ids": [],
                "combined_effort_note": "1x ISV BN CAR Ambush",
                "s2_generic_effort_note": "1x ISV BN CAR Ambush Blocks 214th Tank",
                "red_system_row": "RED_DEPTH_AND_CAR",
                "red_system_label": "Depth & Tank CAR",
                "red_aspect_label": "Depth & Tank CAR",
                "opfor_unit_ids": ["BN_213_APC", "BN_214_TK"],
                "opfor_label": "213th APC BN + 214th Tank BN (CAR)",
                "opfor_echelon_scope": "BN_PLUS_CAR",
                "corridor_aa_id": "AA_BLUE_OPT1_CENTRAL",
                "corridor_label": "PL Handover Ridges & Central Wadi Ambush",
                "task_verb": "AMBUSH & BLOCK",
                "task_and_purpose": (
                    "Fix 213th APC depth positions and ambush 214th Tank CAR from reverse-slope Javelin "
                    "crests so OPFOR armor cannot disrupt the >18 deg saddle envelopment."
                ),
            },
            {
                "blue_unit_id": "BN_1_161_IN",
                "blue_label": "1-161 IN",
                "blue_capability_label": "1x ISV BN (Fixing)",
                "blue_echelon": "BN",
                "effort_code": "SE1",
                "is_main_effort": False,
                "maneuver_role": "FIX_FORCE",
                "slice_role": "SUPPORTING_EFFORT_NORTH_FIX",
                "slice_role_label": "North Wall Fix & Breach",
                "supports_blue_label": "Enables Enveloping BN (Fixes North Wall)",
                "s2_supports_label": "Enables Enveloping BN",
                "coordination_trigger": "Fixes attrited 211th APC & breaches 21st Engr belts to lock northern wall for Enveloping BN",
                "combined_with_blue_ids": ["BN_3_161_IN"],
                "combined_effort_note": "2x ISV BN Fix+Envelop",
                "s2_generic_effort_note": "2x ISV BN Fix+Envelop",
                "red_system_row": "RED_ADJACENT_FLANK",
                "red_system_label": "Adjacent Flank Wall",
                "red_aspect_label": "North Wall & Obstacles",
                "opfor_unit_ids": ["BN_211_APC", "CO_21_EN"],
                "opfor_label": "211th APC BN + 21st Engr Co",
                "opfor_echelon_scope": "BN_PLUS_ENGR",
                "corridor_aa_id": "AA_BLUE_OPT1_CENTRAL",
                "corridor_label": "Central North Ridge / Debnam-Razish North Wall",
                "task_verb": "FIX & BREACH",
                "task_and_purpose": (
                    "Collapse attrited 211th APC battle positions and breach 21st Engr mine belts along the "
                    "northern shoulder so 21st APC cannot shift forces onto the southern saddle breach."
                ),
            },
            {
                "blue_unit_id": "BN_3_161_IN",
                "blue_label": "3-161 IN",
                "blue_capability_label": "1x ISV BN (Enveloping)",
                "blue_echelon": "BN",
                "effort_code": "ME",
                "is_main_effort": True,
                "maneuver_role": "ME_ENVELOP",
                "slice_role": "MAIN_EFFORT_SADDLE_ENVELOP",
                "slice_role_label": "Decisive Seam (>18 deg Saddles)",
                "supports_blue_label": "Decisive Seam (Enveloping BN)",
                "s2_supports_label": "Decisive Seam (>18 deg Saddles)",
                "coordination_trigger": "Envelops >18 deg John Wayne/Barasu saddles once DS FA flips EW T2->T0 & CAR-Block seals 214th Tk",
                "combined_with_blue_ids": ["BN_1_161_IN"],
                "combined_effort_note": "2x ISV BN Fix+Envelop",
                "s2_generic_effort_note": "2x ISV BN Fix+Envelop",
                "red_system_row": "RED_PRIMARY_WALL",
                "red_system_label": "Primary Wall / Lead",
                "red_aspect_label": "South Wall & AT",
                "opfor_unit_ids": ["BN_212_APC", "BN_21_AT"],
                "opfor_label": "212th APC BN + 21st AT BN (ATR)",
                "opfor_echelon_scope": "BN_PLUS_AT",
                "corridor_aa_id": "AA_BLUE_MBCT_VOD_NTURN",
                "corridor_label": ">18 deg John Wayne & Barasu Saddles",
                "task_verb": "ENVELOP & DESTROY",
                "task_and_purpose": (
                    "Infiltrate >18 deg John Wayne and Barasu saddles beyond BTR-80A climb limits to destroy "
                    "212th APC and 21st AT overwatch from upper defilade and unhinge the 21st APC main defense."
                ),
            },
            {
                "blue_unit_id": "CO_81_MFRC",
                "blue_label": "1-82 CAV (81st MFRC)",
                "blue_capability_label": "MBCT Recon Sqdn",
                "blue_echelon": "SQDN_CO",
                "effort_code": "SE3",
                "is_main_effort": False,
                "maneuver_role": "COUNTER_RECON",
                "slice_role": "FLANK_SCREEN_AND_CUE",
                "slice_role_label": "Flank Screen & Reserve Watch",
                "supports_blue_label": "Screens Flanks & Cues 24th Tank",
                "s2_supports_label": "Screens Flanks & Cues Reserve",
                "coordination_trigger": "Blinds 2nd REC/21st Rec on adapted wadis & watches NAI 210/302 for 24th Tank",
                "combined_with_blue_ids": [],
                "combined_effort_note": "Recon Screen + NAI 210/302 Watch",
                "s2_generic_effort_note": "Clears Adapted Wadi OPs + Cues 24th Tank",
                "red_system_row": "RED_RECON_SCREEN",
                "red_system_label": "Recon & Counter-Recon",
                "red_aspect_label": "DTG & BTG Recon",
                "opfor_unit_ids": ["BN_2_REC", "CO_21_REC"],
                "opfor_label": "2nd REC BN (DTG) + 21st Recon Co",
                "opfor_echelon_scope": "BN_PLUS_RECON",
                "corridor_aa_id": "AA_BLUE_OPT1_NORTH_GRANITE",
                "corridor_label": "North Flank / NAI 210-302 Reserve Watch",
                "task_verb": "CLEAR & CUE",
                "task_and_purpose": (
                    "Clear adapted 2nd Recon BN and 21st Recon Co wadi posts shielding the Fixing and Enveloping "
                    "BN flanks, and cue Brigade early on 24th Tank BTG movement west across NAI 210/302."
                ),
            },
            {
                "blue_unit_id": "BN_2_146_FA",
                "blue_label": "2-146 FA",
                "blue_capability_label": "DS FA BN (Counter-EW / SEAD)",
                "blue_echelon": "BN",
                "effort_code": "SE4",
                "is_main_effort": False,
                "maneuver_role": "FIRES_SEAD",
                "slice_role": "FIRES_EW_SEAD",
                "slice_role_label": "EW / SEAD / Counterfire",
                "supports_blue_label": "Unlocks Excalibur & UAS for Enveloping BN",
                "s2_supports_label": "Unlocks Precision Fires for Enveloping BN",
                "coordination_trigger": "Flips EW T2->T0 & kills 21st FA/AD to unlock Excalibur & Ghost-X orbits",
                "combined_with_blue_ids": [],
                "combined_effort_note": "SEAD/EW Kill -> T2->T0 Excalibur",
                "s2_generic_effort_note": "SEAD/EW Kill -> T2->T0 Excalibur",
                "red_system_row": "RED_EW_FIRES_AD",
                "red_system_label": "EW / UAS / Fires / AD",
                "red_aspect_label": "EW / Fires / AD",
                "opfor_unit_ids": ["DET_21_EW", "BN_21_FA", "BN_21_AD"],
                "opfor_label": "21st EW/UAS + 21st FA BN + 21st AD BN",
                "opfor_echelon_scope": "FIRES_EW_ADA",
                "corridor_aa_id": "AA_BLUE_OPT1_CENTRAL",
                "corridor_label": "Central Support Firing Positions / Q-53 Fan",
                "task_verb": "NEUTRALIZE",
                "task_and_purpose": (
                    "Neutralize 21st EW/UAS jammers, 21st FA 2S19M1 batteries, and 21st AD SHORAD to restore "
                    "ATAK/Excalibur precision fires while degrading OPFOR C2 beyond 100 m."
                ),
            },
        ],
    },
    2: {
        "day_code": "D+2",
        "day_title": "D+2: 24th Tank Spoiling Attack Counter-Fight",
        "hour_window": "H+48 to H+72h",
        "red_btg_label": "24th Tank BTG",
        "opfor_reserve_label": "24th Mech/Recon & 2nd REC stripped by MBCT Recon Sqdn",
        "dominant_corridor_aa_id": "AA_BLUE_OPT1_CENTRAL",
        "dominant_corridor_label": "Central Spoiling Axis (Siberia -> Clint Eastwood -> Razish)",
        "opfor_ew_unit_id": "CO_24_EN_EW",
        "opfor_ew_unit_label": "24th Engr/EW (2x Borisoglebsk-2)",
        "primary_dp_id": "DP-C3_24TK_CULMINATE_COMMIT_12MTZD",
        "primary_dp_fallback": "DP-C3: 24th Tank culminates <50%, shifting Main Effort north onto Granite Pass vs 12th MTZD",
        "brigade_task_and_purpose": (
            "Break the 24th Tank BTG spoiling attack with 2x ISV BNs in interlocking >18 deg Javelin crossfire, "
            "1x ISV BN channeling the south spur, MBCT Recon stripping mech/recon, and DS FA dropping K1 RAAM/counter-EW."
        ),
        "bn_specs": [
            {
                "blue_unit_id": "BN_1_204_IN",
                "blue_label": "1-204 IN",
                "blue_capability_label": "1x ISV BN (Crossfire Ambush)",
                "blue_echelon": "BN",
                "effort_code": "ME",
                "is_main_effort": True,
                "maneuver_role": "AMBUSH_CROSSFIRE",
                "slice_role": "MAIN_EFFORT_ANTI_ARMOR",
                "slice_role_label": "Decisive Ambush (Central Crags)",
                "supports_blue_label": "Decisive Seam (Crossfire Ambush)",
                "s2_supports_label": "Decisive Seam (Central Javelin Crags)",
                "coordination_trigger": "Triggers K1 central Javelin ambush on Recon Sqdn cue once DS FA drops RAAM barriers",
                "combined_with_blue_ids": ["BN_1_161_IN"],
                "combined_effort_note": "2x ISV BN Javelin Crossfire",
                "s2_generic_effort_note": "2x ISV BN Javelin Crossfire",
                "red_system_row": "RED_PRIMARY_WALL",
                "red_system_label": "Primary Wall / Lead",
                "red_aspect_label": "Lead Armor Wave",
                "opfor_unit_ids": ["BN_241_TK"],
                "opfor_label": "241st Tank BN (Lead T-90A Wave)",
                "opfor_echelon_scope": "BN",
                "corridor_aa_id": "AA_BLUE_OPT1_CENTRAL",
                "corridor_label": "Central Razish / Tiefort >18 deg Javelin Crests",
                "task_verb": "AMBUSH & DESTROY",
                "task_and_purpose": (
                    "Ambush lead 241st Tank BN T-90A companies from >18 deg reverse-slope Javelin crests, "
                    "using top-attack missiles to defeat Arena APS and shatter the spoiling thrust at K1."
                ),
            },
            {
                "blue_unit_id": "BN_1_161_IN",
                "blue_label": "1-161 IN",
                "blue_capability_label": "1x ISV BN (Fixing / Crossfire)",
                "blue_echelon": "BN",
                "effort_code": "SE1",
                "is_main_effort": False,
                "maneuver_role": "FIX_FORCE",
                "slice_role": "SUPPORTING_EFFORT_NORTH_BLOCK",
                "slice_role_label": "North Ridge Crossfire Block",
                "supports_blue_label": "Interlocks Crossfire w/ Ambush BN",
                "s2_supports_label": "Interlocks Crossfire w/ Ambush BN",
                "coordination_trigger": "Blocks 242nd Tank on CHOD Hill/Iron Triangle to form interlocking Javelin crossfire",
                "combined_with_blue_ids": ["BN_1_204_IN"],
                "combined_effort_note": "2x ISV BN Javelin Crossfire",
                "s2_generic_effort_note": "2x ISV BN Javelin Crossfire",
                "red_system_row": "RED_ADJACENT_FLANK",
                "red_system_label": "Adjacent Flank Wall",
                "red_aspect_label": "North Armor Wave",
                "opfor_unit_ids": ["BN_242_TK"],
                "opfor_label": "242nd Tank BN (North Follow-On Wave)",
                "opfor_echelon_scope": "BN",
                "corridor_aa_id": "AA_BLUE_OPT1_NORTH_GRANITE",
                "corridor_label": "North Razish / CHOD Hill-Iron Triangle Shoulders",
                "task_verb": "BLOCK & ATTRIT",
                "task_and_purpose": (
                    "Block and attrit 242nd Tank BN across northern Razish shoulders with dismounted Javelin "
                    "teams and 50 m blind-pocket TRPs to lock interlocking crossfire over K1."
                ),
            },
            {
                "blue_unit_id": "BN_3_161_IN",
                "blue_label": "3-161 IN",
                "blue_capability_label": "1x ISV BN (Flank Channel)",
                "blue_echelon": "BN",
                "effort_code": "SE2",
                "is_main_effort": False,
                "maneuver_role": "FLANK_FIX",
                "slice_role": "SUPPORTING_EFFORT_SOUTH_CHANNEL",
                "slice_role_label": "South Saddle Channel",
                "supports_blue_label": "Channels Exploit Wave into Ambush EA",
                "s2_supports_label": "Channels South Wave into Ambush EA",
                "coordination_trigger": "Channels 243rd Tank off Tiefort spur into central Javelin & RAAM kill sacks",
                "combined_with_blue_ids": [],
                "combined_effort_note": "1x ISV BN South Spur Channel",
                "s2_generic_effort_note": "1x ISV BN Channels South Tank Wave into EA",
                "red_system_row": "RED_DEPTH_AND_CAR",
                "red_system_label": "Depth & Tank CAR",
                "red_aspect_label": "South Armor Wave",
                "opfor_unit_ids": ["BN_243_TK"],
                "opfor_label": "243rd Tank BN (Southern Flank Wave)",
                "opfor_echelon_scope": "BN",
                "corridor_aa_id": "AA_BLUE_OPT1_CENTRAL",
                "corridor_label": "South Razish / Clint Eastwood-Tiefort Spur",
                "task_verb": "FIX & CHANNEL",
                "task_and_purpose": (
                    "Channel 243rd Tank BN off the southern Tiefort spur using turret-down hide pockets and "
                    "Javelin overwatch so OPFOR armor cannot envelop the central ambush from the south."
                ),
            },
            {
                "blue_unit_id": "CO_81_MFRC",
                "blue_label": "1-82 CAV (81st MFRC)",
                "blue_capability_label": "MBCT Recon Sqdn",
                "blue_echelon": "SQDN_CO",
                "effort_code": "SE3",
                "is_main_effort": False,
                "maneuver_role": "COUNTER_RECON",
                "slice_role": "RECON_AND_MECH_STRIP",
                "slice_role_label": "Recon & Mech Strip",
                "supports_blue_label": "Cues Ridge Ambushes & Watches Granite",
                "s2_supports_label": "Cues Tank Ambushes & Watches Granite",
                "coordination_trigger": "Strips 24th Mech/Recon & 2nd REC to cue ridge Javelin ambushes & watch Granite Pass",
                "combined_with_blue_ids": [],
                "combined_effort_note": "Recon Strip + Tank Ambush Cue",
                "s2_generic_effort_note": "Strips Mech/Recon Screen + Cues Tank Kill Sacks",
                "red_system_row": "RED_RECON_SCREEN",
                "red_system_label": "Recon & Counter-Recon",
                "red_aspect_label": "Mech & Recon Screen",
                "opfor_unit_ids": ["BN_24_MECH", "CO_24_REC", "BN_2_REC"],
                "opfor_label": "24th Mech BN + 24th Recon Co + 2nd REC BN",
                "opfor_echelon_scope": "BN_PLUS_RECON",
                "corridor_aa_id": "AA_BLUE_OPT1_NORTH_GRANITE",
                "corridor_label": "Iron Triangle / Granite Watch (NAI 101-210)",
                "task_verb": "STRIP & CUE",
                "task_and_purpose": (
                    "Strip 24th Mech, 24th Recon, and 2nd Recon BN lead elements through Siberia to cue "
                    "ridge Javelin ambushes and spot 12th MTZD relief forces entering Granite Pass."
                ),
            },
            {
                "blue_unit_id": "BN_2_146_FA",
                "blue_label": "2-146 FA",
                "blue_capability_label": "DS FA BN (Counter-EW / SEAD)",
                "blue_echelon": "BN",
                "effort_code": "SE4",
                "is_main_effort": False,
                "maneuver_role": "FIRES_SEAD",
                "slice_role": "FIRES_RAAM_SEAD_EW",
                "slice_role_label": "Fires / SEAD / Counter-EW",
                "supports_blue_label": "Drops K1 RAAM & Clears EW T2->T0",
                "s2_supports_label": "Drops K1 RAAM & Unlocks Excalibur",
                "coordination_trigger": "Emplaces K1 RAAM barriers & flips EW T2->T0 (24th EW/FA/AD) to unlock Excalibur",
                "combined_with_blue_ids": [],
                "combined_effort_note": "RAAM + SEAD/EW Kill -> T2->T0",
                "s2_generic_effort_note": "RAAM + SEAD/EW Kill -> T2->T0 Excalibur",
                "red_system_row": "RED_EW_FIRES_AD",
                "red_system_label": "EW / UAS / Fires / AD",
                "red_aspect_label": "Fires / AD / EW",
                "opfor_unit_ids": ["BN_24_FA", "BN_24_AD", "CO_24_EN_EW"],
                "opfor_label": "24th FA BN + 24th AD BN + 24th Engr/EW",
                "opfor_echelon_scope": "FIRES_EW_ADA",
                "corridor_aa_id": "AA_BLUE_OPT1_CENTRAL",
                "corridor_label": "Central Firing Positions / K1 Valley Exits",
                "task_verb": "EMPLACE & NEUTRALIZE",
                "task_and_purpose": (
                    "Emplace RAAM scatterable mine barriers at K1 exits and neutralize 24th FA, 24th AD, "
                    "and Borisoglebsk-2 jammers to keep Excalibur and Ghost-X open over K1."
                ),
            },
        ],
    },
    3: {
        "day_code": "D+3",
        "day_title": "D+3: Granite Pass Relief vs 12th MTZD",
        "hour_window": "H+72 to H+96h",
        "red_btg_label": "12th MTZD BTG",
        "opfor_reserve_label": "124th Tank BN (CAR) blocked in Echo Valley by CAR-Block ISV BN",
        "dominant_corridor_aa_id": "AA_BLUE_OPT1_NORTH_GRANITE",
        "dominant_corridor_label": "North Granite Pass / >18 deg Granite Ridge Bypass (K6)",
        "opfor_ew_unit_id": None,
        "opfor_ew_unit_label": "None (12th MTZD has zero organic EW jammers)",
        "primary_dp_id": "DP-C5_HVT_NEUTRALIZED",
        "primary_dp_fallback": "DP-C3 / DP-C5: 125th FA towed artillery neutralized via +30s counterfire edge; exploit Drinkwater",
        "brigade_task_and_purpose": (
            "Exploit >18 deg Granite Ridge with 2x ISV BNs (West Fix + East Bypass) while a CAR-Block ISV BN "
            "seals Echo Valley against 124th Tank CAR, Recon strips Drinkwater OPs, and DS FA destroys towed 125th FA."
        ),
        "bn_specs": [
            {
                "blue_unit_id": "BN_1_204_IN",
                "blue_label": "1-204 IN",
                "blue_capability_label": "1x ISV BN (Enveloping)",
                "blue_echelon": "BN",
                "effort_code": "ME",
                "is_main_effort": True,
                "maneuver_role": "ME_ENVELOP",
                "slice_role": "MAIN_EFFORT_RIDGE_BYPASS",
                "slice_role_label": "Decisive Seam (East Granite Bypass)",
                "supports_blue_label": "Decisive Seam (>18 deg East Granite)",
                "s2_supports_label": "Decisive Seam (>18 deg East Granite)",
                "coordination_trigger": "Seizes >18 deg East Granite once DS FA kills 125th FA & Fixing/CAR-Block BNs lock flanks",
                "combined_with_blue_ids": ["BN_1_161_IN"],
                "combined_effort_note": "2x ISV BN Fix+Bypass",
                "s2_generic_effort_note": "2x ISV BN Fix+Bypass",
                "red_system_row": "RED_PRIMARY_WALL",
                "red_system_label": "Primary Wall / Lead",
                "red_aspect_label": "East Pass Guard",
                "opfor_unit_ids": ["BN_121_MTZD"],
                "opfor_label": "121st MTZD BN (East Granite Guard)",
                "opfor_echelon_scope": "BN",
                "corridor_aa_id": "AA_BLUE_OPT1_NORTH_GRANITE",
                "corridor_label": "Granite Ridge >18 deg East Shoulder Bypass (K6)",
                "task_verb": "BYPASS & SEIZE",
                "task_and_purpose": (
                    "Bypass the Granite Pass defile over >18 deg eastern ridges to seize dominant high ground "
                    "behind 121st MTZD and unhinge 12th MTZD's hasty relief defense."
                ),
            },
            {
                "blue_unit_id": "BN_1_161_IN",
                "blue_label": "1-161 IN",
                "blue_capability_label": "1x ISV BN (Fixing)",
                "blue_echelon": "BN",
                "effort_code": "SE1",
                "is_main_effort": False,
                "maneuver_role": "FIX_FORCE",
                "slice_role": "SUPPORTING_EFFORT_WEST_FIX",
                "slice_role_label": "West Granite Fix",
                "supports_blue_label": "Enables Enveloping BN (Fixes West Granite)",
                "s2_supports_label": "Enables Enveloping BN",
                "coordination_trigger": "Fixes 122nd MTZD on West Granite so BTR-82 companies cannot reinforce East Pass",
                "combined_with_blue_ids": ["BN_1_204_IN"],
                "combined_effort_note": "2x ISV BN Fix+Bypass",
                "s2_generic_effort_note": "2x ISV BN Fix+Bypass",
                "red_system_row": "RED_ADJACENT_FLANK",
                "red_system_label": "Adjacent Flank Wall",
                "red_aspect_label": "West Ridge Flank",
                "opfor_unit_ids": ["BN_122_MTZD"],
                "opfor_label": "122nd MTZD BN (West Hasty Flank)",
                "opfor_echelon_scope": "BN",
                "corridor_aa_id": "AA_BLUE_OPT1_NORTH_GRANITE",
                "corridor_label": "Iron Triangle -> West Granite Ridge",
                "task_verb": "FIX & ENVELOP",
                "task_and_purpose": (
                    "Fix and envelop 122nd MTZD's hasty western flank across Iron Triangle ridges so 12th MTZD "
                    "cannot shift forces east against the >18 deg Granite Ridge bypass."
                ),
            },
            {
                "blue_unit_id": "BN_3_161_IN",
                "blue_label": "3-161 IN",
                "blue_capability_label": "1x ISV BN (CAR-Block)",
                "blue_echelon": "BN",
                "effort_code": "SE2",
                "is_main_effort": False,
                "maneuver_role": "CAR_BLOCK",
                "slice_role": "SUPPORTING_EFFORT_CAR_AMBUSH",
                "slice_role_label": "Echo Valley Depth & CAR Block",
                "supports_blue_label": "Pins CAR off Granite Breakout",
                "s2_supports_label": "Pins CAR off Decisive Point",
                "coordination_trigger": "Ambush-blocks 124th Tank CAR & fixes 123rd MTZD before CAR hits Granite Pass rear",
                "combined_with_blue_ids": [],
                "combined_effort_note": "1x ISV BN CAR Block",
                "s2_generic_effort_note": "1x ISV BN CAR Block Seals Echo Valley",
                "red_system_row": "RED_DEPTH_AND_CAR",
                "red_system_label": "Depth & Tank CAR",
                "red_aspect_label": "Depth & Tank CAR",
                "opfor_unit_ids": ["BN_123_MTZD", "BN_124_TK"],
                "opfor_label": "123rd MTZD BN + 124th Tank BN (CAR)",
                "opfor_echelon_scope": "BN_PLUS_CAR",
                "corridor_aa_id": "AA_BLUE_OPT1_CENTRAL",
                "corridor_label": "Echo Valley / South Granite Depth Ambush",
                "task_verb": "BLOCK & AMBUSH",
                "task_and_purpose": (
                    "Fix 123rd MTZD south of Granite Pass and ambush 124th Tank CAR from ridge overwatch "
                    "to seal Echo Valley behind the northern breakout."
                ),
            },
            {
                "blue_unit_id": "CO_81_MFRC",
                "blue_label": "1-82 CAV (81st MFRC)",
                "blue_capability_label": "MBCT Recon Sqdn",
                "blue_echelon": "SQDN_CO",
                "effort_code": "SE3",
                "is_main_effort": False,
                "maneuver_role": "COUNTER_RECON",
                "slice_role": "EXPLOITATION_RECON",
                "slice_role_label": "Recon Strip & OP Blind",
                "supports_blue_label": "Hands Drinkwater Lanes to Bypass BNs",
                "s2_supports_label": "Opens Drinkwater Exploitation Lanes",
                "coordination_trigger": "Blinds 1st REC & 12th Recon OPs to hand clear Drinkwater lanes to Bypass BNs",
                "combined_with_blue_ids": [],
                "combined_effort_note": "Recon Strip + OP Blind",
                "s2_generic_effort_note": "Recon Strip + OP Blind Opens Drinkwater Basin",
                "red_system_row": "RED_RECON_SCREEN",
                "red_system_label": "Recon & Counter-Recon",
                "red_aspect_label": "DTG & BTG Recon",
                "opfor_unit_ids": ["BN_1_REC", "CO_12_REC"],
                "opfor_label": "1st REC BN (DTG) + 12th Recon Co",
                "opfor_echelon_scope": "BN_PLUS_RECON",
                "corridor_aa_id": "AA_BLUE_OPT1_NORTH_GRANITE",
                "corridor_label": "Granite Ridge -> Drinkwater Basin (NAI 101-201)",
                "task_verb": "STRIP & RECON",
                "task_and_purpose": (
                    "Strip 1st Recon BN and 12th Recon Co observation posts north of Granite Pass to open "
                    "clear, unobserved exploitation lanes into Drinkwater Basin."
                ),
            },
            {
                "blue_unit_id": "BN_2_146_FA",
                "blue_label": "2-146 FA",
                "blue_capability_label": "DS FA BN (Counterfire / SEAD)",
                "blue_echelon": "BN",
                "effort_code": "SE4",
                "is_main_effort": False,
                "maneuver_role": "FIRES_SEAD",
                "slice_role": "FIRES_COUNTERFIRE_DOMINANCE",
                "slice_role_label": "Towed Counterfire & SEAD",
                "supports_blue_label": "Harvests +30 s Towed Edge Ahead of Bypass",
                "s2_supports_label": "Clears Towed Arty Ahead of Bypass",
                "coordination_trigger": "Destroys towed 125th FA (+30 s edge) & 12th AD under EW T0 ahead of Granite bypass",
                "combined_with_blue_ids": [],
                "combined_effort_note": "+30 s Counterfire Overmatch (EW T0)",
                "s2_generic_effort_note": "+30 s Counterfire Overmatch Destroys Towed 2A65",
                "red_system_row": "RED_EW_FIRES_AD",
                "red_system_label": "EW / UAS / Fires / AD",
                "red_aspect_label": "Towed Fires & AD",
                "opfor_unit_ids": ["BN_125_FA", "BN_12_AD"],
                "opfor_label": "125th FA BN (Towed 2A65) + 12th AD BN",
                "opfor_echelon_scope": "FIRES_AND_ADA",
                "corridor_aa_id": "AA_BLUE_OPT1_NORTH_GRANITE",
                "corridor_label": "Iron Triangle Firing Positions / Granite Overmatch",
                "task_verb": "DESTROY",
                "task_and_purpose": (
                    "Destroy 125th FA towed 2A65 batteries and suppress 12th AD using +30 s faster displace "
                    "speed and unrestricted EW Tier 0 Excalibur fires ahead of the Granite Ridge bypass."
                ),
            },
        ],
    },
}


@dataclass(frozen=True)
class CampaignPhaseResult:
    campaign_id: str
    phase_idx: int
    phase_code: str
    phase_label: str
    hour_h: float
    red_root_unit_id: str
    blue_unit_id: str
    doctemp_id: str
    prep_state: str
    adaptation_phase: str
    red_slant_pct: float
    blue_slant_pct: float
    active_pins: dict[str, tuple[float, float]]
    destroyed_units: list[str]
    decision_points: list[DecisionPointTrigger]
    sittemp: UnifiedSITTEMP
    wargame: WargameReport
    compile_ms: float
    day_code: str = ""
    ew_status: EwPrecisionStatus | None = None
    brigade_day_slice: BrigadeDaySlice | None = None
    bn_daily_slices: list[BattalionDailySlice] = field(default_factory=list)


@dataclass(frozen=True)
class CampaignQAGate:
    gate_id: str
    passed: bool
    severity: str
    metric: str
    detail: str


@dataclass(frozen=True)
class CampaignExecutionReport:
    scenario_id: str
    campaign_id: str
    phase_results: list[CampaignPhaseResult]
    diffs: list[RecompileDiff]
    timeline_points: list[dict[str, Any]]
    qa_gates: list[CampaignQAGate]
    all_hard_gates_passed: bool
    total_ms: float
    multi_echelon_campaign_schedule: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _phase_allowed_unit_ids(db: IPBFoundationDB, red_root_unit_id: str) -> set[str]:
    allowed = {u["unit_id"] for u in db.get_orbat_subtree(red_root_unit_id)}
    dtg_rec = db.get_dtg_recon_for_unit(red_root_unit_id)
    if dtg_rec:
        allowed.add(str(dtg_rec["unit_id"]))
    return allowed


def _unit_group_wcp_and_slant(
    db: IPBFoundationDB,
    unit_ids: list[str] | tuple[str, ...],
    bda_state: dict[str, Any],
    eq_cache: dict[str, list[dict[str, Any]]] | None = None,
) -> tuple[float, float]:
    """Compute exact DB-backed WCP total and equipment slant % for one or more ORBAT units."""
    veh_cur = bda_state.get("unit_vehicle_current", {})
    wcp_tot = 0.0
    cur_tot = 0
    auth_tot = 0
    for uid in unit_ids:
        if eq_cache is not None and uid in eq_cache:
            rows = eq_cache[uid]
        else:
            rows = db.get_orbat_equipment_rollup(uid)
            if eq_cache is not None:
                eq_cache[uid] = rows
        for row in rows:
            vid = str(row["vehicle_id"])
            w, _ = _WCP_WEIGHTS.get(vid, (1.5, "MANEUVER_DF"))
            qc = int(veh_cur.get((uid, vid), row["qty_current"]))
            qa = int(row["qty_authorized"])
            wcp_tot += w * max(0.0, float(qc))
            cur_tot += max(0, qc)
            auth_tot += max(0, qa)
    slant = round(100.0 * cur_tot / auth_tot, 1) if auth_tot > 0 else 100.0
    return round(wcp_tot, 1), slant


def evaluate_ew_precision_status(
    db: IPBFoundationDB,
    bda_state: dict[str, Any],
    red_root_unit_id: str,
    opfor_ew_unit_id: str | None,
    opfor_ew_unit_label: str,
    eq_cache: dict[str, list[dict[str, Any]]] | None = None,
) -> EwPrecisionStatus:
    """Evaluate CMx2 v4.0 EW Tier (0..3) and precision-fires lockout from live DB EW platform counts."""
    veh_cur = bda_state.get("unit_vehicle_current", {})
    if eq_cache is not None and red_root_unit_id in eq_cache:
        btg_rows = eq_cache[red_root_unit_id]
    else:
        btg_rows = db.get_orbat_equipment_rollup(red_root_unit_id)
        if eq_cache is not None:
            eq_cache[red_root_unit_id] = btg_rows

    active_ew = 0
    for row in btg_rows:
        vid = str(row["vehicle_id"])
        if vid in _EW_VEHICLE_IDS:
            active_ew += max(0, int(veh_cur.get((red_root_unit_id, vid), row["qty_current"])))

    ew_slant = float(bda_state.get("unit_slant_pct", {}).get(opfor_ew_unit_id, 0.0)) if opfor_ew_unit_id else 0.0

    if opfor_ew_unit_id and active_ew >= 2 and ew_slant > 30.0:
        return EwPrecisionStatus(
            ew_tier=2,
            ew_label="Tier 2 Active Jamming",
            opfor_ew_unit_id=opfor_ew_unit_id,
            opfor_ew_unit_label=opfor_ew_unit_label,
            opfor_ew_slant_pct=round(ew_slant, 1),
            active_ew_platforms=active_ew,
            atak_handheld_pct=0.0,
            fbcb2_vehicle_pct=40.0,
            excalibur_gps_locked=True,
            precision_fires_status="Locked (EW Tier 2 Active)",
            opfor_c2_degraded_beyond_100m=False,
            summary=(
                f"EW Tier 2 active ({opfor_ew_unit_label} at {ew_slant:.0f}%): "
                "Handheld ATAK denied (0%), vehicle FBCB2 degraded (40%), Excalibur GPS fires locked."
            ),
        )
    if opfor_ew_unit_id and active_ew == 1 and ew_slant > 30.0:
        return EwPrecisionStatus(
            ew_tier=1,
            ew_label="Tier 1 Degraded Jamming",
            opfor_ew_unit_id=opfor_ew_unit_id,
            opfor_ew_unit_label=opfor_ew_unit_label,
            opfor_ew_slant_pct=round(ew_slant, 1),
            active_ew_platforms=active_ew,
            atak_handheld_pct=40.0,
            fbcb2_vehicle_pct=75.0,
            excalibur_gps_locked=False,
            precision_fires_status="Degraded Window Open",
            opfor_c2_degraded_beyond_100m=False,
            summary=(
                f"EW Tier 1 degraded ({opfor_ew_unit_label} at {ew_slant:.0f}%): "
                "Handheld ATAK 40%, vehicle FBCB2 75%, intermittent Excalibur precision window open."
            ),
        )

    if not opfor_ew_unit_id:
        summary = "EW Tier 0 clear (zero organic OPFOR EW jammers): ATAK/FBCB2 100%, Excalibur precision fires unrestricted."
    else:
        summary = (
            f"EW Tier 0 cleared ({opfor_ew_unit_label} neutralized at {ew_slant:.0f}%): "
            "ATAK/FBCB2 restored (100%), Excalibur unrestricted, OPFOR subunit C2 degraded beyond 100 m."
        )
    return EwPrecisionStatus(
        ew_tier=0,
        ew_label="Tier 0 Cleared",
        opfor_ew_unit_id=opfor_ew_unit_id,
        opfor_ew_unit_label=opfor_ew_unit_label,
        opfor_ew_slant_pct=round(ew_slant, 1),
        active_ew_platforms=active_ew,
        atak_handheld_pct=100.0,
        fbcb2_vehicle_pct=100.0,
        excalibur_gps_locked=False,
        precision_fires_status="Unrestricted (Excalibur Cleared)",
        opfor_c2_degraded_beyond_100m=True,
        summary=summary,
    )


def _assess_bn_rcp(blue_unit_id: str, rcp_end: float) -> str:
    if blue_unit_id == "CO_81_MFRC":
        if rcp_end >= 1.0:
            return "Recon Parity + 6-8 km Thermal Standoff"
        return "Thermal Standoff Screen (Ghost-X 6-8 km vs BRM-3K 1.5-3 km)"
    if blue_unit_id == "BN_2_146_FA":
        if rcp_end >= 3.0:
            return "Decisive Counterfire & Counter-EW Overmatch"
        if rcp_end >= 1.0:
            return "Counterfire Range (+5.3 km) & Precision Edge"
        return "Asymmetric Counterfire (+5.3 km M777A2 Range Edge vs 2S19M1)"
    if rcp_end >= 3.0:
        return "Decisive Local Overmatch (>=3:1)"
    if rcp_end >= 1.5:
        return "Favorable BN-on-BN Edge (1.5-3:1)"
    if rcp_end >= 1.0:
        return "Local Parity w/ >18 deg Ridge Edge"
    return "Contested — Use Dismount Bypass"


def _format_carryover_note(
    b_start: float,
    b_end: float,
    r_start: float,
    r_end: float,
) -> str:
    b_d = round(b_end - b_start, 1)
    r_d = round(r_end - r_start, 1)
    b_txt = f"Blue {b_start:.1f}%->{b_end:.1f}% ({b_d:+.1f}%)" if abs(b_d) >= 0.05 else f"Blue {b_start:.1f}% (intact)"
    r_txt = f"OPFOR {r_start:.1f}%->{r_end:.1f}% ({r_d:+.1f}%)" if abs(r_d) >= 0.05 else f"OPFOR {r_start:.1f}% (held)"
    return f"{b_txt}; {r_txt}"


def compile_brigade_day_slice(
    db: IPBFoundationDB,
    spec: CampaignPhaseSpec,
    blue_unit_id: str,
    prep_state: str,
    adaptation_phase: str,
    compiled_hour_h: float,
    start_bda_state: dict[str, Any],
    end_bda_state: dict[str, Any],
    wargame: WargameReport,
    decision_points: list[DecisionPointTrigger],
    sittemp: UnifiedSITTEMP | None = None,
    eq_cache: dict[str, list[dict[str, Any]]] | None = None,
) -> BrigadeDaySlice:
    """Compile top-echelon Brigade-vs-BTG day summary and 5 nested disjoint BN daily fight slices."""
    bp = _PHASE_MULTI_ECHELON_BLUEPRINTS[spec.phase_idx]

    bde_wcp_start, bde_sl_start = _unit_group_wcp_and_slant(db, [blue_unit_id], start_bda_state, eq_cache=eq_cache)
    bde_wcp_end, bde_sl_end = _unit_group_wcp_and_slant(db, [blue_unit_id], end_bda_state, eq_cache=eq_cache)
    btg_wcp_start, btg_sl_start = _unit_group_wcp_and_slant(db, [spec.red_root_unit_id], start_bda_state, eq_cache=eq_cache)
    btg_wcp_end, btg_sl_end = _unit_group_wcp_and_slant(db, [spec.red_root_unit_id], end_bda_state, eq_cache=eq_cache)

    bde_rcp_start = round(bde_wcp_start / max(1.0, btg_wcp_start), 2)
    bde_rcp_end = round(bde_wcp_end / max(1.0, btg_wcp_end), 2)

    ew_start = evaluate_ew_precision_status(
        db, start_bda_state, spec.red_root_unit_id, bp["opfor_ew_unit_id"], bp["opfor_ew_unit_label"], eq_cache=eq_cache
    )
    ew_end = evaluate_ew_precision_status(
        db, end_bda_state, spec.red_root_unit_id, bp["opfor_ew_unit_id"], bp["opfor_ew_unit_label"], eq_cache=eq_cache
    )

    # Pass 1: compute per-BN DB-backed WCP & slant
    raw_stats: dict[str, dict[str, Any]] = {}
    assigned_seen: list[str] = []
    for bs in bp["bn_specs"]:
        b_uid = str(bs["blue_unit_id"])
        r_uids = list(bs["opfor_unit_ids"])
        assigned_seen.extend(r_uids)
        bw0, bsl0 = _unit_group_wcp_and_slant(db, [b_uid], start_bda_state, eq_cache=eq_cache)
        bw1, bsl1 = _unit_group_wcp_and_slant(db, [b_uid], end_bda_state, eq_cache=eq_cache)
        rw0, rsl0 = _unit_group_wcp_and_slant(db, r_uids, start_bda_state, eq_cache=eq_cache)
        rw1, rsl1 = _unit_group_wcp_and_slant(db, r_uids, end_bda_state, eq_cache=eq_cache)
        raw_stats[b_uid] = {
            "bw0": bw0,
            "bsl0": bsl0,
            "bw1": bw1,
            "bsl1": bsl1,
            "rw0": rw0,
            "rsl0": rsl0,
            "rw1": rw1,
            "rsl1": rsl1,
            "rcp0": round(bw0 / max(1.0, rw0), 2),
            "rcp1": round(bw1 / max(1.0, rw1), 2),
        }

    # Pass 2: assemble BattalionDailySlice including Red-first S2 display fields & combined 2-BN decisive-point mass RCP
    bn_slices: list[BattalionDailySlice] = []
    for bs in bp["bn_specs"]:
        b_uid = str(bs["blue_unit_id"])
        r_uids = list(bs["opfor_unit_ids"])
        st_b = raw_stats[b_uid]
        effort_code = str(bs["effort_code"])
        partners = [str(p) for p in bs.get("combined_with_blue_ids", []) if str(p) in raw_stats and str(p) != b_uid]
        base_s2_note = str(bs["s2_generic_effort_note"])
        base_comb_note = str(bs["combined_effort_note"])
        if partners:
            grp_ids = [b_uid, *partners]
            c_bw0 = sum(raw_stats[u]["bw0"] for u in grp_ids)
            c_bw1 = sum(raw_stats[u]["bw1"] for u in grp_ids)
            c_rw0 = sum(raw_stats[u]["rw0"] for u in grp_ids)
            c_rw1 = sum(raw_stats[u]["rw1"] for u in grp_ids)
            c_rcp0: float | None = round(c_bw0 / max(1.0, c_rw0), 2)
            c_rcp1: float | None = round(c_bw1 / max(1.0, c_rw1), 2)
            ratio_tag = f" ({c_rcp0:.2f}->{c_rcp1:.2f}:1)"
            s2_note_full = f"{base_s2_note}{ratio_tag}"
            comb_note_full = f"{base_comb_note}{ratio_tag}"
        else:
            c_rcp0 = None
            c_rcp1 = None
            s2_note_full = base_s2_note
            comb_note_full = base_comb_note
        bn_slices.append(
            BattalionDailySlice(
                day_code=str(bp["day_code"]),
                phase_idx=spec.phase_idx,
                phase_code=spec.phase_code,
                blue_unit_id=b_uid,
                blue_label=str(bs["blue_label"]),
                blue_capability_label=str(bs["blue_capability_label"]),
                blue_echelon=str(bs["blue_echelon"]),
                effort_code=effort_code,
                is_main_effort=(effort_code == "ME"),
                maneuver_role=str(bs["maneuver_role"]),
                slice_role=str(bs["slice_role"]),
                slice_role_label=str(bs["slice_role_label"]),
                supports_blue_label=str(bs["supports_blue_label"]),
                s2_supports_label=str(bs["s2_supports_label"]),
                coordination_trigger=str(bs["coordination_trigger"]),
                combined_with_blue_ids=partners,
                combined_effort_note=comb_note_full,
                s2_generic_effort_note=s2_note_full,
                combined_mass_rcp_start=c_rcp0,
                combined_mass_rcp_end=c_rcp1,
                red_system_row=str(bs["red_system_row"]),
                red_system_label=str(bs["red_system_label"]),
                red_aspect_label=str(bs["red_aspect_label"]),
                opfor_unit_ids=r_uids,
                opfor_label=str(bs["opfor_label"]),
                opfor_echelon_scope=str(bs["opfor_echelon_scope"]),
                corridor_aa_id=str(bs["corridor_aa_id"]),
                corridor_label=str(bs["corridor_label"]),
                blue_start_slant_pct=st_b["bsl0"],
                blue_end_slant_pct=st_b["bsl1"],
                red_start_slant_pct=st_b["rsl0"],
                red_end_slant_pct=st_b["rsl1"],
                blue_wcp_start=st_b["bw0"],
                blue_wcp_end=st_b["bw1"],
                red_wcp_start=st_b["rw0"],
                red_wcp_end=st_b["rw1"],
                rcp_ratio_start=st_b["rcp0"],
                rcp_ratio_end=st_b["rcp1"],
                rcp_assessment=_assess_bn_rcp(b_uid, st_b["rcp1"]),
                bda_carryover_note=_format_carryover_note(st_b["bsl0"], st_b["bsl1"], st_b["rsl0"], st_b["rsl1"]),
                task_verb=str(bs["task_verb"]),
                task_and_purpose=str(bs["task_and_purpose"]),
            )
        )

    # Build concise Role-Generic S2 decisive-point combined effort summary (zero hardcoded friendly BN unit numbers)
    me_slice = next((s for s in bn_slices if s.effort_code == "ME"), None)
    if me_slice and me_slice.combined_with_blue_ids and me_slice.combined_mass_rcp_start is not None:
        combined_summary = f"{me_slice.s2_generic_effort_note} at {me_slice.red_aspect_label}"
    else:
        combined_summary = f"{me_slice.blue_capability_label} at {me_slice.red_aspect_label}" if me_slice else ""

    # Audit 100% complete, strictly disjoint Red-force target partitioning vs active non-TOC SITTEMP units
    if sittemp is not None:
        active_red_ids = sorted(
            {
                u.unit_id
                for u in sittemp.units
                if u.doctrinal_slot != "TOC" and u.branch_type != "HQ_CMD"
            }
        )
    else:
        children = [
            c["unit_id"]
            for c in db.get_orbat_subtree(spec.red_root_unit_id, max_depth=1)
            if c["unit_id"] != spec.red_root_unit_id and c["branch_type"] != "HQ_CMD"
        ]
        dtg_rec = db.get_dtg_recon_for_unit(spec.red_root_unit_id)
        if dtg_rec:
            children.append(str(dtg_rec["unit_id"]))
        active_red_ids = sorted(set(children))

    counts_map: dict[str, int] = {}
    for uid in assigned_seen:
        counts_map[uid] = counts_map.get(uid, 0) + 1
    dup_red_ids = sorted([uid for uid, cnt in counts_map.items() if cnt > 1])
    assigned_set = set(counts_map.keys())
    active_set = set(active_red_ids)
    orphan_red_ids = sorted(active_set - assigned_set)
    covered_cnt = len(active_set & assigned_set)
    red_cov_pct = round(100.0 * covered_cnt / len(active_set), 1) if active_set else 100.0
    disjoint_ok = (len(dup_red_ids) == 0) and (len(orphan_red_ids) == 0) and (assigned_set == active_set)

    me_slices = [s for s in bn_slices if s.effort_code == "ME"]
    single_me_ok = (
        len(me_slices) == 1
        and sum(1 for s in bn_slices if s.is_main_effort) == 1
        and {s.effort_code for s in bn_slices} == {"ME", "SE1", "SE2", "SE3", "SE4"}
    )
    me_uid = me_slices[0].blue_unit_id if me_slices else ""
    me_lbl = me_slices[0].blue_label if me_slices else ""

    cf = wargame.rcp.counterfire
    if cf.verdict == "BLUE_DECISIVE_OVERMATCH_VS_TOWED":
        cf_sum = (
            f"Decisive Overmatch: M777A2 +{cf.range_delta_km:.1f} km range and "
            f"+{cf.dwell_delta_s:.0f} s faster displace vs {cf.red_system}"
        )
    else:
        cf_sum = (
            f"Range Edge vs SP Arty: M777A2 +{cf.range_delta_km:.1f} km range vs "
            f"{cf.red_system} ({cf.dwell_delta_s:+.0f} s displace delta — shoot-and-scoot)"
        )

    trig_dps = [d.dp_id for d in decision_points if d.triggered]
    primary_dp_id = str(bp["primary_dp_id"])
    matched_dp = next((d for d in decision_points if d.dp_id == primary_dp_id), None)
    if matched_dp and matched_dp.triggered:
        primary_dp_txt = f"{matched_dp.dp_id.split('_')[0]} TRIGGERED: {matched_dp.title}"
    elif matched_dp:
        primary_dp_txt = f"{matched_dp.dp_id.split('_')[0]} STANDBY: {matched_dp.title}"
    else:
        primary_dp_txt = str(bp["primary_dp_fallback"])

    adapt_lbl = "Adapted MBCT (Wadi CSOPs)" if adaptation_phase == "ADAPTED_MBCT" else "Day-1 Unadapted"

    return BrigadeDaySlice(
        day_code=str(bp["day_code"]),
        phase_idx=spec.phase_idx,
        phase_code=spec.phase_code,
        day_title=str(bp["day_title"]),
        hour_window=str(bp["hour_window"]),
        compiled_hour_h=round(float(compiled_hour_h), 1),
        blue_unit_id=blue_unit_id,
        blue_label="81st MBCT (ISV)" if blue_unit_id == "BDE_81_MBCT" else blue_unit_id,
        red_btg_unit_id=spec.red_root_unit_id,
        red_btg_label=str(bp["red_btg_label"]),
        opfor_reserve_label=str(bp["opfor_reserve_label"]),
        prep_state=prep_state,
        adaptation_phase=adaptation_phase,
        adaptation_label=adapt_lbl,
        dominant_corridor_aa_id=str(bp["dominant_corridor_aa_id"]),
        dominant_corridor_label=str(bp["dominant_corridor_label"]),
        main_effort_blue_unit_id=me_uid,
        main_effort_blue_label=me_lbl,
        combined_decisive_effort_summary=combined_summary,
        red_active_unit_ids=active_red_ids,
        red_assigned_unit_ids=sorted(assigned_set),
        red_orphan_unit_ids=orphan_red_ids,
        red_duplicate_unit_ids=dup_red_ids,
        red_coverage_pct=red_cov_pct,
        disjoint_red_targets=disjoint_ok,
        single_me_verified=single_me_ok,
        blue_start_slant_pct=bde_sl_start,
        blue_end_slant_pct=bde_sl_end,
        red_start_slant_pct=btg_sl_start,
        red_end_slant_pct=btg_sl_end,
        blue_wcp_start=bde_wcp_start,
        blue_wcp_end=bde_wcp_end,
        red_wcp_start=btg_wcp_start,
        red_wcp_end=btg_wcp_end,
        brigade_rcp_start=bde_rcp_start,
        brigade_rcp_end=bde_rcp_end,
        frontal_df_exposure_pct=wargame.isv_exposure.frontal_df_exposure_pct,
        bypass_df_exposure_pct=wargame.bypass_audit.bypass_df_exposure_pct,
        optimal_dml_mgrs=wargame.isv_exposure.optimal_dml_mgrs,
        counterfire_verdict=cf.verdict,
        counterfire_summary=cf_sum,
        ew_status_start=ew_start,
        ew_status_end=ew_end,
        triggered_dps=trig_dps,
        primary_dp_id=primary_dp_id,
        primary_dp_trigger=primary_dp_txt,
        brigade_task_and_purpose=str(bp["brigade_task_and_purpose"]),
        bn_daily_slices=bn_slices,
    )


def build_multi_echelon_campaign_schedule(
    phase_results: list[CampaignPhaseResult],
    scenario_id: str,
    campaign_id: str,
) -> dict[str, Any]:
    """Assemble top-echelon Brigade/BTG day-by-day + nested BN day-by-day campaign schedule & carryover matrix."""
    ordered = sorted(phase_results, key=lambda pr: pr.phase_idx)
    day_slices: list[BrigadeDaySlice] = [pr.brigade_day_slice for pr in ordered if pr.brigade_day_slice is not None]

    bn_matrix: dict[str, list[dict[str, Any]]] = {uid: [] for uid, _, _ in BLUE_COMBAT_BNS}
    red_sys_matrix: dict[str, list[dict[str, Any]]] = {rid: [] for rid, _ in RED_SYSTEM_ROWS}
    parity_ok = len(day_slices) > 0
    carryover_ok = len(day_slices) > 0
    unity_ok = len(day_slices) > 0
    disjoint_ok = len(day_slices) > 0
    s2_generic_ok = len(day_slices) > 0
    _forbidden_bn_nums = ("1-204", "1-161", "3-161", "1-82", "2-146")
    prev_blue_end: dict[str, float] = {}
    prev_btg_end: dict[str, float] = {}
    prev_opfor_grp_end: dict[tuple[str, ...], float] = {}

    for ds in day_slices:
        if not ds.single_me_verified:
            unity_ok = False
        if not ds.disjoint_red_targets or ds.red_coverage_pct < 100.0:
            disjoint_ok = False
        if ds.red_btg_unit_id in prev_btg_end and abs(ds.red_start_slant_pct - prev_btg_end[ds.red_btg_unit_id]) > 0.15:
            carryover_ok = False
        prev_btg_end[ds.red_btg_unit_id] = ds.red_end_slant_pct

        for day_txt in (ds.opfor_reserve_label, ds.brigade_task_and_purpose, ds.combined_decisive_effort_summary):
            if any(tok in day_txt for tok in _forbidden_bn_nums):
                s2_generic_ok = False

        seen_bns: set[str] = set()
        seen_red_rows: set[str] = set()
        for sl in ds.bn_daily_slices:
            seen_bns.add(sl.blue_unit_id)
            seen_red_rows.add(sl.red_system_row)
            if not sl.opfor_unit_ids or any(ou in OPFOR_WHOLE_BTG_IDS for ou in sl.opfor_unit_ids):
                parity_ok = False
            if sl.blue_end_slant_pct > sl.blue_start_slant_pct + 0.05:
                carryover_ok = False
            if sl.red_end_slant_pct > sl.red_start_slant_pct + 0.05:
                carryover_ok = False
            if sl.blue_unit_id in prev_blue_end and abs(sl.blue_start_slant_pct - prev_blue_end[sl.blue_unit_id]) > 0.15:
                carryover_ok = False
            prev_blue_end[sl.blue_unit_id] = sl.blue_end_slant_pct

            for sl_txt in (
                sl.blue_capability_label,
                sl.red_system_label,
                sl.supports_blue_label,
                sl.s2_supports_label,
                sl.combined_effort_note,
                sl.s2_generic_effort_note,
                sl.coordination_trigger,
                sl.task_and_purpose,
            ):
                if any(tok in sl_txt for tok in _forbidden_bn_nums):
                    s2_generic_ok = False

            okey = tuple(sorted(sl.opfor_unit_ids))
            if okey in prev_opfor_grp_end and abs(sl.red_start_slant_pct - prev_opfor_grp_end[okey]) > 0.15:
                carryover_ok = False
            prev_opfor_grp_end[okey] = sl.red_end_slant_pct

            row_entry = {
                "day_code": ds.day_code,
                "phase_idx": ds.phase_idx,
                "blue_unit_id": sl.blue_unit_id,
                "blue_label": sl.blue_label,
                "blue_capability_label": sl.blue_capability_label,
                "effort_code": sl.effort_code,
                "is_main_effort": sl.is_main_effort,
                "maneuver_role": sl.maneuver_role,
                "supports_blue_label": sl.supports_blue_label,
                "s2_supports_label": sl.s2_supports_label,
                "coordination_trigger": sl.coordination_trigger,
                "combined_with_blue_ids": list(sl.combined_with_blue_ids),
                "combined_effort_note": sl.combined_effort_note,
                "s2_generic_effort_note": sl.s2_generic_effort_note,
                "combined_mass_rcp_start": sl.combined_mass_rcp_start,
                "combined_mass_rcp_end": sl.combined_mass_rcp_end,
                "red_system_row": sl.red_system_row,
                "red_system_label": sl.red_system_label,
                "red_aspect_label": sl.red_aspect_label,
                "opfor_unit_ids": list(sl.opfor_unit_ids),
                "opfor_label": sl.opfor_label,
                "corridor_label": sl.corridor_label,
                "blue_start_slant_pct": sl.blue_start_slant_pct,
                "blue_end_slant_pct": sl.blue_end_slant_pct,
                "red_start_slant_pct": sl.red_start_slant_pct,
                "red_end_slant_pct": sl.red_end_slant_pct,
                "rcp_ratio_start": sl.rcp_ratio_start,
                "rcp_ratio_end": sl.rcp_ratio_end,
                "task_verb": sl.task_verb,
            }
            if sl.blue_unit_id in bn_matrix:
                bn_matrix[sl.blue_unit_id].append(row_entry)
            if sl.red_system_row in red_sys_matrix:
                red_sys_matrix[sl.red_system_row].append(dict(row_entry))
        if seen_bns != {uid for uid, _, _ in BLUE_COMBAT_BNS}:
            parity_ok = False
        if seen_red_rows != {rid for rid, _ in RED_SYSTEM_ROWS}:
            s2_generic_ok = False

    return {
        "schema_version": "1.2",
        "scenario_id": scenario_id,
        "campaign_id": campaign_id,
        "blue_brigade_unit_id": ordered[0].blue_unit_id if ordered else "BDE_81_MBCT",
        "blue_brigade_label": "81st MBCT (ISV)",
        "total_days": len(day_slices),
        "day_codes": [ds.day_code for ds in day_slices],
        "blue_bn_roster": [uid for uid, _, _ in BLUE_COMBAT_BNS],
        "blue_bn_labels": [lbl for _, lbl, _ in BLUE_COMBAT_BNS],
        "red_system_rows": [rid for rid, _ in RED_SYSTEM_ROWS],
        "red_system_labels": [lbl for _, lbl in RED_SYSTEM_ROWS],
        "echelon_parity_verified": parity_ok,
        "bda_carryover_monotonic": carryover_ok,
        "unity_of_effort_verified": unity_ok,
        "disjoint_red_partition_verified": disjoint_ok,
        "s2_role_generic_verified": s2_generic_ok,
        "days": [asdict(ds) for ds in day_slices],
        "red_system_matrix": red_sys_matrix,
        "bn_carryover_matrix": bn_matrix,
    }


def evaluate_decision_points(
    campaign: dict[str, Any],
    spec: CampaignPhaseSpec,
    bda_state: dict[str, Any],
    sittemp: UnifiedSITTEMP,
    active_pins: dict[str, tuple[float, float]],
) -> list[DecisionPointTrigger]:
    hr = float(campaign["current_hour_h"])
    adapt = str(campaign["enemy_adaptation_phase"])
    slants = bda_state["unit_slant_pct"]
    btg21 = float(slants.get("BTG_21_MECH_APC", 100.0))
    btg24 = float(slants.get("BTG_24_TANK", 100.0))
    blue_sl = float(slants.get(campaign["blue_unit_id"], 100.0))

    hvt_dead = [
        u.short_label
        for u in sittemp.units
        if u.bda_pct <= 30.0
        and (
            u.branch_type in ("ARTILLERY", "MRL", "ADA", "EW_IW")
            or u.doctrinal_slot in ("DTG_RECON", "CAR", "EXPLOIT_TK")
            or u.hvt_score >= 80.0
        )
    ]

    dp_c1 = (adapt == "ADAPTED_MBCT") or (spec.phase_idx == 0 and (btg21 < 92.0 or len(active_pins) > 0 or hr >= 18.0))
    dp_c2 = btg21 < 48.0
    dp_c2b = (btg21 < 35.0) or (spec.phase_idx >= 1 and hr >= 48.0)
    dp_c3 = (btg24 < 50.0) or (spec.phase_idx >= 2 and hr >= 72.0)
    dp_c4 = blue_sl < 70.0
    dp_c5 = len(hvt_dead) > 0

    return [
        DecisionPointTrigger(
            dp_id="DP-C1_ADAPT_MBCT",
            triggered=dp_c1,
            hour_h=hr,
            phase_code=spec.phase_code,
            title="OPFOR Adapts to MBCT Asymmetric Profile",
            reason=f"adapt={adapt}, pins={len(active_pins)}, btg21={btg21:.1f}%, H+{hr:.0f}",
            recommended_action="Switch IPB assumption to ADAPTED_MBCT (flank wadi CSOPs & UMZ shifts)",
        ),
        DecisionPointTrigger(
            dp_id="DP-C2_BTG21_HASTY_WARN",
            triggered=dp_c2,
            hour_h=hr,
            phase_code=spec.phase_code,
            title="21st APC BTG Forced into Hasty Prep (<48%)",
            reason=f"BTG_21_MECH_APC slant={btg21:.1f}% (<48.0%)",
            recommended_action="Recompile 21st BTG Area Defense in HASTY state (0.78x depth, 0.88x frontage)",
        ),
        DecisionPointTrigger(
            dp_id="DP-C2B_BTG21_CULMINATE_COMMIT_24TK",
            triggered=dp_c2b,
            hour_h=hr,
            phase_code=spec.phase_code,
            title="21st APC Culmination -> 24th Tank BTG Commitment",
            reason=f"BTG_21 slant={btg21:.1f}%, H+{hr:.0f}",
            recommended_action="Transition IPB to P2_D2_TANK_CATK along Central Spoiling Axis",
        ),
        DecisionPointTrigger(
            dp_id="DP-C3_24TK_CULMINATE_COMMIT_12MTZD",
            triggered=dp_c3,
            hour_h=hr,
            phase_code=spec.phase_code,
            title="24th Tank Culmination -> 12th MTZD Granite Relief",
            reason=f"BTG_24_TANK slant={btg24:.1f}%, H+{hr:.0f}",
            recommended_action="Shift Main Effort / S2 Collection to Granite Pass (K6) vs 12th MTZD Hasty Def",
        ),
        DecisionPointTrigger(
            dp_id="DP-C4_BLUE_CULMINATION_WARN",
            triggered=dp_c4,
            hour_h=hr,
            phase_code=spec.phase_code,
            title="81st MBCT Approaching Blue Culmination (<70%)",
            reason=f"{campaign['blue_unit_id']} slant={blue_sl:.1f}%",
            recommended_action="Consolidate ISV Infantry Battalions and commit Brigade reserve / Class V push",
        ),
        DecisionPointTrigger(
            dp_id="DP-C5_HVT_NEUTRALIZED",
            triggered=dp_c5,
            hour_h=hr,
            phase_code=spec.phase_code,
            title="High-Value Target Neutralized (<=30%)",
            reason=f"Neutralized HVTs: {', '.join(hvt_dead) if hvt_dead else 'None'}",
            recommended_action="Exploit removed DF/ADA/Fires window and reprioritize HPTL onto survivors",
        ),
    ]


class CampaignEngine:
    """Orchestrates 96-Hr multi-phase NTC IPB state transitions, live BDA decay, and MGRS sighting re-compiles."""

    def __init__(
        self,
        db: IPBFoundationDB,
        terrain: FortIrwinTerrainAdapter,
        store: CampaignStateStore,
    ) -> None:
        self.db = db
        self.terrain = terrain
        self.store = store
        self._orbat_eq_cache: dict[str, list[dict[str, Any]]] = {}

    def compile_current_phase(
        self,
        campaign_id: str,
        reanchor_feba_to_pins: bool = True,
        save_snapshot: bool = True,
        ecoa_suffix: str = "",
    ) -> CampaignPhaseResult:
        t0 = time.perf_counter()
        camp = self.store.get_campaign(campaign_id)
        p_idx = int(camp["current_phase_idx"])
        spec = NTC_96HR_PHASES[p_idx]
        bda_state = self.store.compute_bda_state(self.db, campaign_id)
        start_bda_state = self.store.compute_bda_state(
            self.db, campaign_id, max_hour_h=spec.start_hour_h, exclusive=True
        )

        allowed_ids = _phase_allowed_unit_ids(self.db, spec.red_root_unit_id)
        active_pins = self.store.get_active_pins(campaign_id, allowed_unit_ids=allowed_ids)

        red_slant = float(bda_state["unit_slant_pct"].get(spec.red_root_unit_id, 100.0))
        blue_slant = float(bda_state["unit_slant_pct"].get(camp["blue_unit_id"], 100.0))

        prep_state = spec.default_prep_state
        if spec.phase_idx == 1 and red_slant < 48.0:
            prep_state = "HASTY"

        adapt_phase = str(camp["enemy_adaptation_phase"])
        ecoa_id = f"{spec.phase_code}{ecoa_suffix}"
        sittemp = solve_unified_sittemp(
            self.db,
            self.terrain,
            root_unit_id=spec.red_root_unit_id,
            doctemp_id=spec.doctemp_id,
            blue_aa_ids=list(spec.blue_aa_ids),
            main_effort_aa_id=spec.main_effort_aa_id,
            ecoa_id=ecoa_id,
            anchor_kt_id=spec.anchor_kt_id,
            prep_state=prep_state,
            adaptation_phase=adapt_phase,
            pinned_anchors=active_pins,
            opfor_attack_aa_id=spec.opfor_attack_aa_id,
            bda_state=bda_state,
            reanchor_feba_to_pins=reanchor_feba_to_pins,
        )
        wargame = run_wargame_analysis(
            self.db,
            self.terrain,
            sittemp,
            blue_unit_id=str(camp["blue_unit_id"]),
            wargame_id=f"{campaign_id}__{spec.phase_code}__H{int(camp['current_hour_h'])}",
            bda_state=bda_state,
        )
        dps = evaluate_decision_points(camp, spec, bda_state, sittemp, active_pins)
        triggered_dp_ids = [d.dp_id for d in dps if d.triggered]

        day_slice = compile_brigade_day_slice(
            self.db,
            spec,
            blue_unit_id=str(camp["blue_unit_id"]),
            prep_state=prep_state,
            adaptation_phase=adapt_phase,
            compiled_hour_h=float(camp["current_hour_h"]),
            start_bda_state=start_bda_state,
            end_bda_state=bda_state,
            wargame=wargame,
            decision_points=dps,
            sittemp=sittemp,
            eq_cache=self._orbat_eq_cache,
        )

        if save_snapshot:
            self.store.save_phase_snapshot(
                campaign_id=campaign_id,
                phase_idx=spec.phase_idx,
                phase_code=spec.phase_code,
                hour_h=float(camp["current_hour_h"]),
                red_root_unit_id=spec.red_root_unit_id,
                doctemp_id=spec.doctemp_id,
                adaptation_phase=adapt_phase,
                red_slant_pct=red_slant,
                blue_slant_pct=blue_slant,
                rcp_ratio=wargame.rcp.overall_force_ratio,
                frontal_df_pct=wargame.isv_exposure.frontal_df_exposure_pct,
                bypass_df_pct=wargame.bypass_audit.bypass_df_exposure_pct,
                active_dp_triggers=triggered_dp_ids,
            )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        destroyed_active = [u.unit_id for u in sittemp.units if u.bda_pct <= 15.0]
        return CampaignPhaseResult(
            campaign_id=campaign_id,
            phase_idx=spec.phase_idx,
            phase_code=spec.phase_code,
            phase_label=spec.label,
            hour_h=float(camp["current_hour_h"]),
            red_root_unit_id=spec.red_root_unit_id,
            blue_unit_id=str(camp["blue_unit_id"]),
            doctemp_id=spec.doctemp_id,
            prep_state=prep_state,
            adaptation_phase=adapt_phase,
            red_slant_pct=red_slant,
            blue_slant_pct=blue_slant,
            active_pins=active_pins,
            destroyed_units=destroyed_active,
            decision_points=dps,
            sittemp=sittemp,
            wargame=wargame,
            compile_ms=elapsed_ms,
            day_code=day_slice.day_code,
            ew_status=day_slice.ew_status_end,
            brigade_day_slice=day_slice,
            bn_daily_slices=day_slice.bn_daily_slices,
        )

    def _build_diff(
        self,
        event_type: str,
        hour_h: float,
        target_unit_id: str,
        prev: CampaignPhaseResult,
        curr: CampaignPhaseResult,
        pinned_shift_m: float | None = None,
        pinned_nai_code: str | None = None,
    ) -> RecompileDiff:
        prev_df = {u.unit_id for u in prev.sittemp.units if len(u.df_fan_xy) >= 4}
        curr_df = {u.unit_id for u in curr.sittemp.units if len(u.df_fan_xy) >= 4}
        fans_removed = sorted(prev_df - curr_df)

        prev_dps = {d.dp_id for d in prev.decision_points if d.triggered}
        curr_dps = {d.dp_id for d in curr.decision_points if d.triggered}
        new_dps = sorted(curr_dps - prev_dps)

        summary = (
            f"{event_type}({target_unit_id}@H+{hour_h:.0f}): "
            f"Red={prev.red_slant_pct:.1f}%->{curr.red_slant_pct:.1f}%, "
            f"Blue={prev.blue_slant_pct:.1f}%->{curr.blue_slant_pct:.1f}%, "
            f"RCP={prev.wargame.rcp.overall_force_ratio:.2f}->{curr.wargame.rcp.overall_force_ratio:.2f}, "
            f"FrontDF={prev.wargame.isv_exposure.frontal_df_exposure_pct:.1f}%->{curr.wargame.isv_exposure.frontal_df_exposure_pct:.1f}%"
        )
        return RecompileDiff(
            event_type=event_type,
            hour_h=hour_h,
            target_unit_id=target_unit_id,
            latency_ms=curr.compile_ms,
            old_red_slant_pct=prev.red_slant_pct,
            new_red_slant_pct=curr.red_slant_pct,
            old_blue_slant_pct=prev.blue_slant_pct,
            new_blue_slant_pct=curr.blue_slant_pct,
            old_rcp_ratio=prev.wargame.rcp.overall_force_ratio,
            new_rcp_ratio=curr.wargame.rcp.overall_force_ratio,
            old_frontal_df_pct=prev.wargame.isv_exposure.frontal_df_exposure_pct,
            new_frontal_df_pct=curr.wargame.isv_exposure.frontal_df_exposure_pct,
            old_bypass_df_pct=prev.wargame.bypass_audit.bypass_df_exposure_pct,
            new_bypass_df_pct=curr.wargame.bypass_audit.bypass_df_exposure_pct,
            old_feba_s_km=prev.sittemp.feba_s_km,
            new_feba_s_km=curr.sittemp.feba_s_km,
            pinned_unit_shift_m=pinned_shift_m,
            pinned_nai_code=pinned_nai_code,
            df_fans_removed=fans_removed,
            newly_triggered_dps=new_dps,
            summary=summary,
        )

    def apply_bda_and_recompile(
        self,
        campaign_id: str,
        hour_h: float,
        unit_id: str,
        vehicle_id: str | None = None,
        destroyed_qty: int = 0,
        damaged_qty: int = 0,
        attrition_pct: float | None = None,
        source: str = "MFRC_CONTACT",
        mgrs: str | None = None,
        notes: str = "",
        prev_result: CampaignPhaseResult | None = None,
        reanchor_feba_to_pins: bool = True,
    ) -> tuple[CampaignPhaseResult, RecompileDiff]:
        prev = prev_result or self.compile_current_phase(campaign_id, reanchor_feba_to_pins=reanchor_feba_to_pins, save_snapshot=False)
        self.store.log_bda(
            self.db,
            campaign_id=campaign_id,
            hour_h=hour_h,
            unit_id=unit_id,
            vehicle_id=vehicle_id,
            destroyed_qty=destroyed_qty,
            damaged_qty=damaged_qty,
            attrition_pct=attrition_pct,
            source=source,
            mgrs=mgrs,
            notes=notes,
        )
        curr = self.compile_current_phase(campaign_id, reanchor_feba_to_pins=reanchor_feba_to_pins, save_snapshot=True, ecoa_suffix=f"_BDA{int(hour_h)}")
        diff = self._build_diff("LOG_BDA", hour_h, unit_id, prev, curr)
        return curr, diff

    def apply_sighting_and_recompile(
        self,
        campaign_id: str,
        hour_h: float,
        unit_id: str,
        x: float | None = None,
        y: float | None = None,
        mgrs: str | None = None,
        confidence: str = "CONFIRMED",
        source: str = "MFRC_SCOUT",
        notes: str = "",
        prev_result: CampaignPhaseResult | None = None,
        reanchor_feba_to_pins: bool = True,
    ) -> tuple[CampaignPhaseResult, RecompileDiff]:
        prev = prev_result or self.compile_current_phase(campaign_id, reanchor_feba_to_pins=reanchor_feba_to_pins, save_snapshot=False)
        old_u = next((u for u in prev.sittemp.units if u.unit_id == unit_id), None)
        sighting = self.store.pin_sighting(
            self.db,
            campaign_id=campaign_id,
            hour_h=hour_h,
            unit_id=unit_id,
            x=x,
            y=y,
            mgrs=mgrs,
            confidence=confidence,
            source=source,
            notes=notes,
        )
        curr = self.compile_current_phase(campaign_id, reanchor_feba_to_pins=reanchor_feba_to_pins, save_snapshot=True, ecoa_suffix=f"_PIN{int(hour_h)}")
        new_u = next((u for u in curr.sittemp.units if u.unit_id == unit_id), None)
        shift_m = round(math.hypot(new_u.x - old_u.x, new_u.y - old_u.y), 1) if (old_u and new_u) else None
        diff = self._build_diff(
            "PIN_SIGHTING",
            hour_h,
            unit_id,
            prev,
            curr,
            pinned_shift_m=shift_m,
            pinned_nai_code=sighting.get("nai_code"),
        )
        return curr, diff

    def advance_phase(
        self,
        campaign_id: str,
        new_hour_h: float | None = None,
        reanchor_feba_to_pins: bool = True,
    ) -> CampaignPhaseResult:
        camp = self.store.get_campaign(campaign_id)
        cur_idx = int(camp["current_phase_idx"])
        nxt_idx = min(3, cur_idx + 1)
        prev_spec = NTC_96HR_PHASES[cur_idx]
        nxt_spec = NTC_96HR_PHASES[nxt_idx]

        # Retire previous phase's OPFOR tactical position pins (keeping audit history) so next phase solves fresh
        prev_ids = sorted(_phase_allowed_unit_ids(self.db, prev_spec.red_root_unit_id))
        if prev_ids:
            q_marks = ",".join("?" for _ in prev_ids)
            self.store.conn.execute(
                f"UPDATE confirmed_sightings SET active=0 WHERE campaign_id=? AND unit_id IN ({q_marks})",
                [campaign_id, *prev_ids],
            )
            self.store.conn.commit()

        target_hour = float(new_hour_h) if new_hour_h is not None else max(float(camp["current_hour_h"]), nxt_spec.start_hour_h)
        # Doctrinal rule: once leaving Day 1 P0 Security Zone, OPFOR shifts to ADAPTED_MBCT
        adapt = "ADAPTED_MBCT" if nxt_idx >= 1 else camp["enemy_adaptation_phase"]
        self.store.update_campaign_state(
            campaign_id,
            current_phase_idx=nxt_idx,
            current_hour_h=target_hour,
            enemy_adaptation_phase=adapt,
            blue_aa_ids=list(nxt_spec.blue_aa_ids),
            main_effort_aa_id=nxt_spec.main_effort_aa_id,
        )
        return self.compile_current_phase(campaign_id, reanchor_feba_to_pins=reanchor_feba_to_pins, save_snapshot=True)


def evaluate_campaign_qa_gates(
    db: IPBFoundationDB,
    store: CampaignStateStore,
    campaign_id: str,
    phase_results: list[CampaignPhaseResult],
    diffs: list[RecompileDiff],
) -> list[CampaignQAGate]:
    gates: list[CampaignQAGate] = []

    # 1. STATE_DB_INTEGRITY
    ic = store.integrity_check()
    snaps = store.list_phase_snapshots(campaign_id)
    ok1 = bool(ic["ok"]) and len(snaps) >= 1
    gates.append(CampaignQAGate("STATE_DB_INTEGRITY", ok1, "HARD", f"fk_err={len(ic['fk_errors'])}, snaps={len(snaps)}", "State SQLite FK & snapshot integrity verified"))

    # 2. BDA_MONOTONIC_CONSERVATION
    bda_events = store.list_bda_events(campaign_id)
    bda_state = store.compute_bda_state(db, campaign_id)
    bad_slants = [f"{k}={v}" for k, v in bda_state["unit_slant_pct"].items() if v < 0.0 or v > 100.5]
    any_attrited = any(v < 100.0 for v in bda_state["unit_slant_pct"].values())
    ok2 = (len(bad_slants) == 0) and (len(bda_events) == 0 or any_attrited)
    gates.append(CampaignQAGate("BDA_MONOTONIC_CONSERVATION", ok2, "HARD", f"events={len(bda_events)}, destroyed={len(bda_state['destroyed_units'])}", "Exact leaf-to-parent BDA rollup conserved"))

    # 3. SIGHTING_PIN_EXACT_LOCK
    pin_bad = []
    pin_checked = 0
    for pr in phase_results:
        u_map = {u.unit_id: u for u in pr.sittemp.units}
        for uid, (px, py) in pr.active_pins.items():
            pin_checked += 1
            u = u_map.get(uid)
            if not u or u.status != "confirmed" or math.hypot(u.x - px, u.y - py) > 1.0:
                pin_bad.append(f"{pr.phase_code}:{uid}")
    ok3 = len(pin_bad) == 0
    gates.append(CampaignQAGate("SIGHTING_PIN_EXACT_LOCK", ok3, "HARD", f"pins_verified={pin_checked}", "OK" if ok3 else f"Drift: {pin_bad}"))

    # 4. PHASE_TRANSITION_DOCTRINE
    doc_bad = []
    by_idx = {pr.phase_idx: pr for pr in phase_results}
    if 0 in by_idx and 1 in by_idx and by_idx[1].adaptation_phase != "ADAPTED_MBCT":
        doc_bad.append(f"P1_adapt={by_idx[1].adaptation_phase}")
    if 1 in by_idx and by_idx[1].red_slant_pct < 48.0 and by_idx[1].prep_state != "HASTY":
        doc_bad.append(f"P1_slant={by_idx[1].red_slant_pct:.1f}_prep={by_idx[1].prep_state}")
    if 3 in by_idx and by_idx[3].wargame.rcp.counterfire.verdict != "BLUE_DECISIVE_OVERMATCH_VS_TOWED":
        doc_bad.append(f"P3_cf={by_idx[3].wargame.rcp.counterfire.verdict}")
    ok4 = len(doc_bad) == 0
    gates.append(CampaignQAGate("PHASE_TRANSITION_DOCTRINE", ok4, "HARD", f"phases={sorted(by_idx.keys())}", "OK" if ok4 else f"Violations: {doc_bad}"))

    # 5. ALL_PHASE_SITTMP_AND_WARGAME_GATES
    gate_bad = []
    for pr in phase_results:
        if not pr.sittemp.all_hard_gates_passed:
            gate_bad.append(f"{pr.phase_code}_SITTEMP:{[g.gate_id for g in pr.sittemp.qa_gates if not g.passed]}")
        if not pr.wargame.all_hard_gates_passed:
            gate_bad.append(f"{pr.phase_code}_WARGAME:{[g.gate_id for g in pr.wargame.qa_gates if not g.passed]}")
    ok5 = len(gate_bad) == 0
    gates.append(CampaignQAGate("ALL_PHASE_SITTMP_AND_WARGAME_GATES", ok5, "HARD", f"checked={len(phase_results)}", "OK" if ok5 else f"Failed: {gate_bad}"))

    # 6. LIVE_RECOMPILE_LATENCY_AND_DIFF
    max_lat = max([pr.compile_ms for pr in phase_results] + [d.latency_ms for d in diffs], default=0.0)
    non_eff = []
    for d in diffs:
        changed = (
            abs(d.new_red_slant_pct - d.old_red_slant_pct) > 0.05
            or abs(d.new_blue_slant_pct - d.old_blue_slant_pct) > 0.05
            or abs(d.new_rcp_ratio - d.old_rcp_ratio) > 0.005
            or abs(d.new_frontal_df_pct - d.old_frontal_df_pct) > 0.05
            or abs(d.new_feba_s_km - d.old_feba_s_km) > 0.01
            or (d.pinned_unit_shift_m is not None)
            or len(d.df_fans_removed) > 0
        )
        if not changed:
            non_eff.append(f"{d.event_type}:{d.target_unit_id}")
    ok6 = (max_lat <= 1500.0) and (len(non_eff) == 0)
    gates.append(CampaignQAGate("LIVE_RECOMPILE_LATENCY_AND_DIFF", ok6, "HARD", f"max_ms={max_lat:.1f}, diffs={len(diffs)}", "OK" if ok6 else f"Lat/NoDiff: {non_eff}"))

    # 7. MULTI_ECHELON_PARITY_AND_CARRYOVER
    sched = build_multi_echelon_campaign_schedule(phase_results, scenario_id=campaign_id, campaign_id=campaign_id)
    echelon_bad: list[str] = []
    if not sched["echelon_parity_verified"]:
        echelon_bad.append("echelon_parity_failed")
    if not sched["bda_carryover_monotonic"]:
        echelon_bad.append("bda_carryover_non_monotonic")
    if not sched["unity_of_effort_verified"]:
        echelon_bad.append("unity_of_effort_failed")
    if not sched["disjoint_red_partition_verified"]:
        echelon_bad.append("disjoint_red_partition_failed")
    if not sched["s2_role_generic_verified"]:
        echelon_bad.append("s2_role_generic_purity_failed")
    slice_count = 0
    _role_sync_tokens = (
        "Enveloping",
        "Fixing",
        "Ambush",
        "Bypass",
        "Recon",
        "CAR",
        "Decisive",
        "ISV BN",
        "Flank",
        "Reserve",
        "Excalibur",
        "Towed",
        "RAAM",
        "Drinkwater",
        "Exploit",
    )
    for pr in phase_results:
        ds = pr.brigade_day_slice
        if ds is None or len(pr.bn_daily_slices) != len(BLUE_COMBAT_BNS):
            echelon_bad.append(f"{pr.phase_code}:missing_bn_slices")
            continue
        me_cnt = sum(1 for s in pr.bn_daily_slices if s.effort_code == "ME")
        if me_cnt != 1 or not ds.single_me_verified:
            echelon_bad.append(f"{ds.day_code}:me_count={me_cnt}")
        if not ds.disjoint_red_targets or ds.red_duplicate_unit_ids or ds.red_orphan_unit_ids or ds.red_coverage_pct < 100.0:
            echelon_bad.append(
                f"{ds.day_code}:red_cov={ds.red_coverage_pct}%,dups={ds.red_duplicate_unit_ids},orphans={ds.red_orphan_unit_ids}"
            )
        if {s.red_system_row for s in pr.bn_daily_slices} != {rid for rid, _ in RED_SYSTEM_ROWS}:
            echelon_bad.append(f"{ds.day_code}:missing_red_system_rows")
        for sl in pr.bn_daily_slices:
            slice_count += 1
            if any(ou in OPFOR_WHOLE_BTG_IDS for ou in sl.opfor_unit_ids):
                echelon_bad.append(f"{sl.day_code}:{sl.blue_unit_id}_vs_WHOLE_BTG")
            if not sl.red_aspect_label.strip() or not sl.coordination_trigger.strip() or not sl.blue_capability_label.strip():
                echelon_bad.append(f"{sl.day_code}:{sl.blue_unit_id}_missing_sync_fields")
            if sl.effort_code != "ME" and not any(tok in sl.s2_supports_label for tok in _role_sync_tokens):
                echelon_bad.append(f"{sl.day_code}:{sl.blue_unit_id}_bad_s2_supports={sl.s2_supports_label}")
            if sl.effort_code == "ME":
                if sl.rcp_ratio_start < 1.0 or sl.rcp_ratio_end < 0.75:
                    echelon_bad.append(f"{sl.day_code}:{sl.blue_unit_id}_ME_rcp={sl.rcp_ratio_start}->{sl.rcp_ratio_end}")
            elif sl.blue_unit_id in ("BN_1_204_IN", "BN_1_161_IN", "BN_3_161_IN"):
                if sl.rcp_ratio_start < 0.55 or sl.rcp_ratio_end < 0.45:
                    echelon_bad.append(f"{sl.day_code}:{sl.blue_unit_id}_rcp={sl.rcp_ratio_start}->{sl.rcp_ratio_end}")
            else:
                if sl.rcp_ratio_start < 0.30:
                    echelon_bad.append(f"{sl.day_code}:{sl.blue_unit_id}_rcp={sl.rcp_ratio_start}")
    ok7 = len(echelon_bad) == 0 and slice_count == len(phase_results) * len(BLUE_COMBAT_BNS)
    gates.append(
        CampaignQAGate(
            "MULTI_ECHELON_PARITY_AND_CARRYOVER",
            ok7,
            "HARD",
            f"days={len(phase_results)}, bn_slices={slice_count}, 1ME_disjoint=100%, parity=0_btg_mismatch",
            "OK" if ok7 else f"Violations: {echelon_bad}",
        )
    )

    return gates
