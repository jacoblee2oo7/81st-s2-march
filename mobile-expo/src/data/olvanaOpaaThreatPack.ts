import rawCatalog from './s2OfflineCatalog.json';
import type {
  CallLessonRecord,
  DoctempRecord,
  IsvDeltaRecord,
  OrbatUnitRecord,
  SerialRecord,
  VehicleRecord,
} from './s2Store';

export type ThreatActorId = 'DONOVIA' | 'OLVANA';

export interface OlvanaSerialAlias {
  name: string;
  short?: string;
  bn_name: string;
  btg_name: string;
  veh_types_note: string;
}

export interface OlvanaOpaaPack {
  actorId: 'OLVANA';
  code: 'OPAA';
  name: string;        // 'OLVANA — OPAA COMBINED ARMS'
  shortLabel: string;  // 'OLVANA · OPAA'
  regionBadge: string; // 'ODIN DATE · INDO-PACIFIC'
  subtitle: string;    // 'Heavy / Medium / Light CABs · Systems Confrontation'
  hardwareCue: string; // 'ZTZ-99A · ZTQ-15 · ZBD-04A · ZBL-08 · PCL-181 · HQ-17A'
  defaultVehicleId: string; // 'ZBD_04A'
  variantLabels: Record<'MECH_APC_21' | 'MECH_IFV_111' | 'MTZD_12' | 'TANK_24', { title: string; sub: string; shortPill: string }>;
  vehicles: VehicleRecord[];
  forceProfiles: any[];
  doctemps: DoctempRecord[];
  orbatUnits: OrbatUnitRecord[];
  isvDeltas: IsvDeltaRecord[];
  callLessons: CallLessonRecord[];
  serialAliases: Record<string, OlvanaSerialAlias>;
}

const FALLBACK_OLVANA_PACK_CORE = ({
  "actorId": "OLVANA",
  "code": "OPAA",
  "name": "OLVANA — OPAA COMBINED ARMS",
  "shortLabel": "OLVANA · OPAA",
  "regionBadge": "ODIN DATE · INDO-PACIFIC",
  "subtitle": "Heavy / Medium / Light CABs · Systems Confrontation",
  "hardwareCue": "ZTZ-99A · ZTQ-15 · ZBD-04A · ZBL-08 · PCL-181 · HQ-17A",
  "defaultVehicleId": "ZBD_04A",
  "variantLabels": {
    "MECH_APC_21": {
      "title": "62-1 Medium CAB",
      "sub": "ZBL-08 8×8 · ≤18°",
      "shortPill": "62-1 Med CAB"
    },
    "MECH_IFV_111": {
      "title": "62-2 Heavy CAB",
      "sub": "ZBD-04A IFV · ≤28°",
      "shortPill": "62-2 Hvy CAB"
    },
    "MTZD_12": {
      "title": "62-3 Light/Mtn CAB",
      "sub": "ZTQ-15 / CSK-181 · Crag",
      "shortPill": "62-3 Mtn CAB"
    },
    "TANK_24": {
      "title": "62-4 Assault CAB",
      "sub": "ZTZ-99A Armor · Shock",
      "shortPill": "62-4 Asslt CAB"
    }
  },
  "forceProfiles": [
    {
      "force_id": "MECH_APC_21",
      "name": "62-1st Medium CAB (ZBL-08 8×8 + ZSL-10 + PLL-05)",
      "faction": "OPFOR",
      "echelon_id": "CAB",
      "limiting_vehicle_id": "ZBL_08",
      "max_veh_slope_deg": 18.0,
      "dismount_slope_deg": 32.0,
      "road_tether_m": 1200.0,
      "march_road_kmh": 90.0,
      "march_offroad_kmh": 36.0,
      "dismount_standoff_m": 1000.0,
      "organic_df_range_m": 3000.0,
      "organic_if_range_m": 40000.0,
      "organic_ada_radius_m": 15000.0,
      "notes": "High-tempo 8×8 ZBL-08 Medium CAB; sprints 90 km/h on MSRs but restricted to <=18 deg throats, backed by PLL-05 120mm gun-mortars & PCL-181 155mm."
    },
    {
      "force_id": "MECH_IFV_111",
      "name": "62-2nd Heavy CAB (ZBD-04A IFV + ZTZ-99A/96B)",
      "faction": "OPFOR",
      "echelon_id": "CAB",
      "limiting_vehicle_id": "ZBD_04A",
      "max_veh_slope_deg": 28.0,
      "dismount_slope_deg": 32.0,
      "road_tether_m": null,
      "march_road_kmh": 72.0,
      "march_offroad_kmh": 45.0,
      "dismount_standoff_m": 800.0,
      "organic_df_range_m": 5000.0,
      "organic_if_range_m": 39000.0,
      "organic_ada_radius_m": 15000.0,
      "notes": "Tracked ZBD-04A (4.5 km GP100 ATGM + 30mm) paired 2:2 with ZTZ-99A/96B tank companies & organic PLZ-07 122mm battery across <=28 deg wadis."
    },
    {
      "force_id": "MTZD_12",
      "name": "62-3rd Light / Mountain CAB (ZTQ-15 + CSK-181 + CH-901)",
      "faction": "OPFOR",
      "echelon_id": "CAB",
      "limiting_vehicle_id": "CSK_181",
      "max_veh_slope_deg": 32.0,
      "dismount_slope_deg": 36.0,
      "road_tether_m": 1500.0,
      "march_road_kmh": 105.0,
      "march_offroad_kmh": 46.0,
      "dismount_standoff_m": 600.0,
      "organic_df_range_m": 5000.0,
      "organic_if_range_m": 40000.0,
      "organic_ada_radius_m": 6000.0,
      "notes": "Asymmetric crag threat to 81st MBCT: ZTQ-15 light tanks climb <=32 deg mountain shoulders alongside CSK-181 4×4 HJ-12 squads and CH-901 loitering pods."
    },
    {
      "force_id": "TANK_24",
      "name": "62-4th Assault Armor CAB (ZTZ-99A Shock Exploitation)",
      "faction": "OPFOR",
      "echelon_id": "CAB",
      "limiting_vehicle_id": "ZTZ_99A",
      "max_veh_slope_deg": 26.0,
      "dismount_slope_deg": 30.0,
      "road_tether_m": null,
      "march_road_kmh": 75.0,
      "march_offroad_kmh": 48.0,
      "dismount_standoff_m": 500.0,
      "organic_df_range_m": 5000.0,
      "organic_if_range_m": 39000.0,
      "organic_ada_radius_m": 15000.0,
      "notes": "3-Tank-Co + 1-ZBD-04A-Co Heavy Shock CAB (ZTZ-99A w/ JD-3 laser dazzler + GSL-130 breachers) committing through 1.5 km valley corridors once passes rupture."
    },
    {
      "force_id": "BLUE_81_MBCT_ISV",
      "name": "81st MBCT (ISV — First Mobile BCT at NTC)",
      "faction": "BLUE",
      "echelon_id": "BLUE_MBCT_BDE",
      "limiting_vehicle_id": "M1301_ISV",
      "max_veh_slope_deg": 18.0,
      "dismount_slope_deg": 35.0,
      "road_tether_m": null,
      "march_road_kmh": 95.0,
      "march_offroad_kmh": 52.0,
      "dismount_standoff_m": 2500.0,
      "organic_df_range_m": 4000.0,
      "organic_if_range_m": 30000.0,
      "organic_ada_radius_m": 5000.0,
      "notes": "Unarmored ISVs dash 52 km/h in washes & dismount 2.5km short to climb <=35 deg ridges w/ Javelin"
    },
    {
      "force_id": "REF_LEGACY_ABCT",
      "name": "Legacy NTC ABCT Comparison Reference",
      "faction": "BLUE",
      "echelon_id": "BLUE_MBCT_BDE",
      "limiting_vehicle_id": "M1A2_ABRAMS_REF",
      "max_veh_slope_deg": 16.0,
      "dismount_slope_deg": 28.0,
      "road_tether_m": null,
      "march_road_kmh": 60.0,
      "march_offroad_kmh": 38.0,
      "dismount_standoff_m": 400.0,
      "organic_df_range_m": 4000.0,
      "organic_if_range_m": 30000.0,
      "organic_ada_radius_m": 6000.0,
      "notes": "Historical CALL ABCT baseline restricted to valley floors & slow breach corridors"
    }
  ],
  "doctemps": [
    {
      "doctemp_id": "OPAA_SYSTEMS_PARALYSIS_ATTACK",
      "name": "CA-BDE Systems Confrontation Paralysis & Multi-Axis Attack",
      "category": "OFFENSE",
      "echelon_id": "CA-BDE",
      "source_ref": "TRADOC G-2 ODIN OPAA WEG / ATP 7-100.3 Systems Confrontation",
      "total_frontage_min_km": 12.0,
      "total_frontage_max_km": 20.0,
      "total_depth_min_km": 25.0,
      "total_depth_max_km": 40.0,
      "bn_to_obstacle_min_km": 1.2,
      "bn_to_obstacle_max_km": 2.0,
      "bz_to_sz_min_km": 6.0,
      "bz_to_sz_max_km": 12.0,
      "feba_to_btg_recon_max_km": 8.0,
      "btg_recon_to_dtg_recon_max_km": 18.0,
      "summary": "OPAA doctrinally attacks the Blue operational system before closing with armor: INEW jammers + ASN-301 anti-radiation swarms blind Blue TOCs and TPQ-53 radars at H-60, PCL-181/PHL-16 fires isolate passes, Light CAB infiltrates crag seams, and Heavy/Assault CABs rupture the paralyzed center.",
      "spacing_rules": [
        {
          "from_element": "ASN_209_RECON_SCREEN",
          "to_element": "LEAD_FIXING_CAB",
          "min_km": 12.0,
          "max_km": 22.0,
          "citation": "ODIN OPAA WEG / ATP 7-100.3",
          "notes": "Brigade Recon BN & ASN-209 UAS push 12-22 km ahead of lead CABs to fix Blue CPs and radars."
        },
        {
          "from_element": "INEW_JAMMER_LINE",
          "to_element": "FLOT_PASS_LINE",
          "min_km": 6.0,
          "max_km": 12.0,
          "citation": "ATP 7-100.3 Ch.3",
          "notes": "62nd Ops Spt BN INEW shelters deploy on elevated rear benches 6-12 km behind FLOT with clear RF LOS."
        },
        {
          "from_element": "PCL_181_DISPERSED_PAA",
          "to_element": "LEAD_CAB_BREACH",
          "min_km": 10.0,
          "max_km": 24.0,
          "citation": "ATP 7-100.3 Fires",
          "notes": "PCL-181/PLZ-05 155mm platoons disperse 10-24 km behind breach line, delivering 40 km ERFB-BB & GP155 precision strikes."
        },
        {
          "from_element": "1ST_ECHELON_CAB",
          "to_element": "62_4_ASSAULT_CAB",
          "min_km": 10.0,
          "max_km": 16.0,
          "citation": "ATP 7-100.3 Maneuver",
          "notes": "62-4 Assault Armor CAB trails 10-16 km (~25-35 min) behind fixing CABs to exploit the cleanest ruptured pass."
        }
      ]
    },
    {
      "doctemp_id": "OPAA_HEAVY_CAB_DEFILE_BREACH",
      "name": "Heavy CAB Armor-IFV Defile Breach & Shock Exploitation (62-2 / 62-4)",
      "category": "OFFENSE",
      "echelon_id": "CAB",
      "source_ref": "TRADOC G-2 ODIN OPAA Heavy CAB Organization & Tactics",
      "total_frontage_min_km": 3.0,
      "total_frontage_max_km": 6.0,
      "total_depth_min_km": 10.0,
      "total_depth_max_km": 15.0,
      "bn_to_obstacle_min_km": 1.0,
      "bn_to_obstacle_max_km": 1.8,
      "bz_to_sz_min_km": 3.5,
      "bz_to_sz_max_km": 6.0,
      "feba_to_btg_recon_max_km": 4.5,
      "btg_recon_to_dtg_recon_max_km": 12.0,
      "summary": "Balanced 2x Tank Co (ZTZ-99A/96B) + 2x Mech Co (ZBD-04A) Heavy CAB breaches pass FASCAM in-stride: PLZ-07 122mm smokes ridge OPs, ZTZ-99A JD-3 laser dazzlers & 5 km GP125 ATGMs suppress rims, GSL-130 fires dual 120m line charges, and ZBD-04As surge through.",
      "spacing_rules": [
        {
          "from_element": "ZTZ_99A_SUPPORT_BY_FIRE",
          "to_element": "OBSTACLE_THROAT",
          "min_km": 1.8,
          "max_km": 3.5,
          "citation": "ODIN Heavy CAB Breach",
          "notes": "ZTZ-99A + AFT-10 overwatch stands 1.8-3.5 km outside Javelin range (2.5 km) while firing 4.5-10 km ATGMs."
        },
        {
          "from_element": "GSL_130_BREACH_PAIR",
          "to_element": "ASSAULT_ZBD_04A_CO",
          "min_km": 0.3,
          "max_km": 0.8,
          "citation": "ODIN Heavy CAB Breach",
          "notes": "2x GSL-130 breachers lead assault ZBD-04A company by 300-800 m into defile throat."
        },
        {
          "from_element": "ASSAULT_ZBD_04A_CO",
          "to_element": "ORGANIC_PLZ_07_122MM",
          "min_km": 4.0,
          "max_km": 8.0,
          "citation": "ODIN Heavy CAB Fires",
          "notes": "CAB-organic PLZ-07 122mm battery trails 4-8 km behind lead companies for <2 min call-for-fire response."
        }
      ]
    },
    {
      "doctemp_id": "OPAA_LIGHT_MTN_CAB_SEAM_INFIL",
      "name": "Light / Mountain CAB Multi-Seam Crag Infiltration (62-3 CAB)",
      "category": "OFFENSE",
      "echelon_id": "CAB",
      "source_ref": "TRADOC G-2 ODIN OPAA Light/Mountain CAB & High-Relief Operations",
      "total_frontage_min_km": 6.0,
      "total_frontage_max_km": 12.0,
      "total_depth_min_km": 14.0,
      "total_depth_max_km": 22.0,
      "bn_to_obstacle_min_km": 0.5,
      "bn_to_obstacle_max_km": 1.5,
      "bz_to_sz_min_km": 4.0,
      "bz_to_sz_max_km": 7.0,
      "feba_to_btg_recon_max_km": 6.0,
      "btg_recon_to_dtg_recon_max_km": 14.0,
      "summary": "Most dangerous asymmetric OPAA play against 81st MBCT: CSK-181 4×4 columns (<=24°) and attached ZTQ-15 mountain tanks (<=32°) bypass mined main highways via K-Bar Cut, Patton Pass, and Tiefort crag shoulders while launching CH-901 loitering drone swarms onto Blue ISV hides.",
      "spacing_rules": [
        {
          "from_element": "CSK_181_INFIL_SCOUTS",
          "to_element": "ZTQ_15_MTN_ARMOR_CO",
          "min_km": 1.5,
          "max_km": 3.5,
          "citation": "ODIN Light CAB Tactics",
          "notes": "CSK-181 HJ-12 squads secure crag shoulders 1.5-3.5 km ahead of climbing ZTQ-15 light tank platoons."
        },
        {
          "from_element": "CH_901_LOITER_LAUNCH_POD",
          "to_element": "TARGET_PASS_SADDLE",
          "min_km": 5.0,
          "max_km": 12.0,
          "citation": "ODIN OPAA Loitering Fires",
          "notes": "CSK-181 multi-tube CH-901 pods launch 5-12 km short of pass crests to hunt Blue Javelin OPs and parked ISVs."
        },
        {
          "from_element": "SEAM_INFIL_AXIS_A",
          "to_element": "SEAM_INFIL_AXIS_B",
          "min_km": 2.0,
          "max_km": 4.5,
          "citation": "ATP 7-100.3 Infiltration",
          "notes": "Companies infiltrate across 2-3 parallel narrow crag seams simultaneously to saturate Blue defensive observation."
        }
      ]
    },
    {
      "doctemp_id": "OPAA_MEDIUM_CAB_RAPID_CORRIDOR",
      "name": "Medium CAB 8×8 High-Tempo Corridor Dash & Meeting Battle (62-1 CAB)",
      "category": "OFFENSE",
      "echelon_id": "CAB",
      "source_ref": "TRADOC G-2 ODIN OPAA Medium Wheeled CAB Doctrine",
      "total_frontage_min_km": 4.0,
      "total_frontage_max_km": 8.0,
      "total_depth_min_km": 16.0,
      "total_depth_max_km": 26.0,
      "bn_to_obstacle_min_km": 1.5,
      "bn_to_obstacle_max_km": 2.5,
      "bz_to_sz_min_km": 4.0,
      "bz_to_sz_max_km": 8.0,
      "feba_to_btg_recon_max_km": 7.0,
      "btg_recon_to_dtg_recon_max_km": 16.0,
      "summary": "ZBL-08 and ZSL-10 8×8 companies sprint 70–90 km/h down graded desert corridors under a moving HQ-17A SHORAD 15 km umbrella to preempt Blue defensive prep at Razish or Whale Gap, supported within 60s by organic PLL-05 120mm 6×6 gun-mortars.",
      "spacing_rules": [
        {
          "from_element": "ADVANCE_GUARD_ZBL_08_CO",
          "to_element": "CAB_MAIN_BODY",
          "min_km": 4.0,
          "max_km": 7.0,
          "citation": "ODIN Medium CAB March",
          "notes": "Lead ZBL-08 company + PLL-05 platoon precedes CAB main body by 4-7 km (5-8 min @ 60 km/h)."
        },
        {
          "from_element": "HQ_17A_MOVING_SHORAD",
          "to_element": "CAB_LEAD_ELEMENT",
          "min_km": 1.5,
          "max_km": 4.0,
          "citation": "ODIN OPAA AD Integration",
          "notes": "Attached HQ-17A TELAR moves 1.5-4.0 km behind lead company projecting a 11-13 km forward air-denial arc."
        },
        {
          "from_element": "PLL_05_120MM_GUN_MORTAR",
          "to_element": "CONTACT_LINE",
          "min_km": 2.5,
          "max_km": 6.5,
          "citation": "ODIN Medium CAB Fires",
          "notes": "PLL-05 6×6 gun-mortars halt in wadis 2.5-6.5 km back to drop 9.5 km high-angle 120mm onto reverse slopes."
        }
      ]
    },
    {
      "doctemp_id": "OPAA_THREE_ZONE_ELASTIC_DEFENSE",
      "name": "CA-BDE Three-Zone Systems Defense (Frontier / Main Resistance / Depth)",
      "category": "DEFENSE",
      "echelon_id": "CA-BDE",
      "source_ref": "ATP 7-100.3 Ch.5 OPAA Defensive Operations & ODIN WEG",
      "total_frontage_min_km": 14.0,
      "total_frontage_max_km": 22.0,
      "total_depth_min_km": 24.0,
      "total_depth_max_km": 35.0,
      "bn_to_obstacle_min_km": 1.5,
      "bn_to_obstacle_max_km": 2.5,
      "bz_to_sz_min_km": 5.0,
      "bz_to_sz_max_km": 9.0,
      "feba_to_btg_recon_max_km": 7.0,
      "btg_recon_to_dtg_recon_max_km": 15.0,
      "summary": "Frontier Security Zone (7–15 km forward) uses ASN-209, CSK-181 FOs, and CH-901 swarms to strip Blue MFRC scouts; Main Resistance Zone anchors GBL-130 mine belts with interlocking 4–10 km HJ-12, ZBD-04A, and defilade AFT-10 fires; Depth Reserve (ZTZ-99A Assault CAB) counterattacks into shattered flanks.",
      "spacing_rules": [
        {
          "from_element": "FRONTIER_SECURITY_OPS",
          "to_element": "MAIN_OBSTACLE_BELT",
          "min_km": 7.0,
          "max_km": 15.0,
          "citation": "ATP 7-100.3 Ch.5",
          "notes": "Recon BN & Light CAB outposts screen 7-15 km forward, calling 40 km PCL-181 fires on Blue march columns."
        },
        {
          "from_element": "MAIN_OBSTACLE_BELT",
          "to_element": "CAB_KEYHOLE_BPS",
          "min_km": 1.5,
          "max_km": 2.5,
          "citation": "ATP 7-100.3 Ch.5",
          "notes": "GBL-130 / AT ditch belts sit 1.5-2.5 km forward of reverse-slope ZBD-04A & HJ-12 battle positions."
        },
        {
          "from_element": "CAB_KEYHOLE_BPS",
          "to_element": "AFT_10_NLOS_DEFILADE",
          "min_km": 3.0,
          "max_km": 6.5,
          "citation": "ODIN AFT-10 Employment",
          "notes": "AFT-10 fiber-optic carriers hide 3.0-6.5 km behind main ridges firing 10 km NLOS top-attack into the EA."
        },
        {
          "from_element": "MAIN_RESISTANCE_REAR",
          "to_element": "ZTZ_99A_COUNTER_RESERVE",
          "min_km": 6.0,
          "max_km": 12.0,
          "citation": "ATP 7-100.3 Ch.5",
          "notes": "Armor counterattack CAB hides 6-12 km in depth under PGZ-09 & HQ-17A SHORAD cover."
        }
      ]
    },
    {
      "doctemp_id": "OPAA_CAB_REVERSE_SLOPE_KILL_SACK",
      "name": "CAB Reverse-Slope ATGM, Gun-Mortar & Loitering Kill-Sack",
      "category": "DEFENSE",
      "echelon_id": "CAB",
      "source_ref": "ATP 7-100.3 Mountain/Desert Defense & ODIN OPAA WEG",
      "total_frontage_min_km": 5.0,
      "total_frontage_max_km": 9.0,
      "total_depth_min_km": 8.0,
      "total_depth_max_km": 14.0,
      "bn_to_obstacle_min_km": 1.2,
      "bn_to_obstacle_max_km": 2.0,
      "bz_to_sz_min_km": 2.5,
      "bz_to_sz_max_km": 4.5,
      "feba_to_btg_recon_max_km": 4.0,
      "btg_recon_to_dtg_recon_max_km": 9.0,
      "summary": "Designed to defeat infiltrating light/mobile infantry: forward crests hold only 2-man passive thermal FOs & FN-6 MANPADS, while GBL-130 mines seal valley washes and HJ-12 teams, PLL-05 120mm mortars, and CH-901 loitering pods strike Blue forces the instant they crest or dismount.",
      "spacing_rules": [
        {
          "from_element": "CREST_FO_FN6_PERCH",
          "to_element": "REVERSE_SLOPE_HJ12_ZBD",
          "min_km": 0.8,
          "max_km": 2.2,
          "citation": "ATP 7-100.3 Reverse Slope",
          "notes": "Main IFV/ATGM line sits 0.8-2.2 km behind topographic crest, shielded from Blue long-range observation."
        },
        {
          "from_element": "REVERSE_SLOPE_BPS",
          "to_element": "CH_901_MORTAR_WADI",
          "min_km": 2.5,
          "max_km": 5.0,
          "citation": "ODIN CAB Defense",
          "notes": "PLL-05 120mm mortars & CSK-181 CH-901 loitering pods hide 2.5-5.0 km in rear washes to hunt Blue ISV DMLs."
        }
      ]
    },
    {
      "doctemp_id": "OPAA_INEW_RECON_STRIKE_SCREEN",
      "name": "Integrated Network-Electronic Warfare (INEW) & Recon-Strike Screen",
      "category": "SECURITY",
      "echelon_id": "CA-BDE",
      "source_ref": "TRADOC G-2 ODIN OPAA Systems Confrontation / INEW Architecture",
      "total_frontage_min_km": 15.0,
      "total_frontage_max_km": 25.0,
      "total_depth_min_km": 15.0,
      "total_depth_max_km": 30.0,
      "bn_to_obstacle_min_km": 2.0,
      "bn_to_obstacle_max_km": 4.0,
      "bz_to_sz_min_km": 5.0,
      "bz_to_sz_max_km": 10.0,
      "feba_to_btg_recon_max_km": 10.0,
      "btg_recon_to_dtg_recon_max_km": 20.0,
      "summary": "Fuses 62nd Recon BN (ASN-209 UAS, CSK-181 scouts) with 62nd Ops Support BN (INEW VHF/GNSS jammers, BL-904 counter-battery radar, ASN-301 anti-radar drones) to win the counter-reconnaissance fight and blind Blue sensors 15–25 km ahead of main CABs.",
      "spacing_rules": [
        {
          "from_element": "CSK_181_LRS_SCREEN",
          "to_element": "MAIN_CAB_FLOT",
          "min_km": 10.0,
          "max_km": 20.0,
          "citation": "ATP 7-100.3 Recon",
          "notes": "CSK-181 scouts & stay-behind LRS teams occupy K1-K21 high points 10-20 km forward."
        },
        {
          "from_element": "ASN_301_LOITER_ORBIT",
          "to_element": "BLUE_RADAR_SECTOR",
          "min_km": 0.0,
          "max_km": 25.0,
          "citation": "ODIN ASN-301 WEG",
          "notes": "ASN-301 anti-radiation drones loiter up to 28 km deep listening for AN/TPQ-53 & high-power C2 bursts."
        },
        {
          "from_element": "BL_904_CB_RADAR",
          "to_element": "FLOT_LINE",
          "min_km": 6.0,
          "max_km": 12.0,
          "citation": "ODIN BL-904 WEG",
          "notes": "BL-904 phased-array counter-battery radar sits 6-12 km behind FLOT tracking Blue tubes out to 35 km."
        }
      ]
    },
    {
      "doctemp_id": "OPAA_DISPERSED_SHOOT_SCOOT_PAA",
      "name": "Artillery BN Dispersed Platoon PCL-181 / PHL-11 Shoot-and-Scoot PAA",
      "category": "OFFENSE",
      "echelon_id": "CA-BDE",
      "source_ref": "TRADOC G-2 ODIN OPAA Fires Modernization (PCL-181 / PHL-11 / HQ-17A)",
      "total_frontage_min_km": 8.0,
      "total_frontage_max_km": 14.0,
      "total_depth_min_km": 18.0,
      "total_depth_max_km": 35.0,
      "bn_to_obstacle_min_km": 1.5,
      "bn_to_obstacle_max_km": 2.5,
      "bz_to_sz_min_km": 6.0,
      "bz_to_sz_max_km": 12.0,
      "feba_to_btg_recon_max_km": 6.0,
      "btg_recon_to_dtg_recon_max_km": 15.0,
      "summary": "Rather than massing 18 guns wheel-to-wheel, 62nd Artillery BN disperses 2–3 gun PCL-181 155mm & PHL-11 122mm sections 800–1,500 m apart across desert washes under PGZ-09/HQ-17A C-UAS cover, firing synchronized digital MRSI salvos to 30–40 km and scooting inside 55 seconds.",
      "spacing_rules": [
        {
          "from_element": "PCL_181_PLATOON_HIDE_A",
          "to_element": "PCL_181_PLATOON_HIDE_B",
          "min_km": 0.8,
          "max_km": 1.8,
          "citation": "ODIN PCL-181 Tactics",
          "notes": "3-gun firing platoons separate 0.8-1.8 km laterally across adjacent wadi folds to defeat single-salvo counterfire."
        },
        {
          "from_element": "FIRING_POINT",
          "to_element": "POST_SALVO_SCOOT_HIDE",
          "min_km": 0.9,
          "max_km": 1.6,
          "citation": "ODIN PCL-181 Tactics",
          "notes": "Each PCL-181 / PHL-11 section bounds 900-1,600 m within 55-60s of firing 4-6 rounds."
        },
        {
          "from_element": "PGZ_09_HQ_17A_COVER",
          "to_element": "ACTIVE_PAA_CENTROID",
          "min_km": 0.5,
          "max_km": 3.0,
          "citation": "ODIN OPAA PAA Defense",
          "notes": "Dedicated PGZ-09 35mm SPAAG & HQ-17A guard every active PAA against Blue loitering munitions & sUAS."
        }
      ]
    }
  ],
  "orbatUnits": [
    {
      "id": "GA_78_OPAA",
      "parent_id": null,
      "name": "78th OPAA Group Army (Olvana Theater Operational Command)",
      "short": "78th Group Army",
      "faction": "OPFOR",
      "echelon": "GA",
      "force_id": null,
      "branch": "HQ_CMD",
      "role": "C2",
      "wff": "COMMAND_CONTROL",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 96,
      "notes": "Higher OPAA Group Army directing 62nd Combined Arms Brigade, attaching PHL-16 370mm precision MRL & HQ-16FE medium SAM batteries for Systems Confrontation.",
      "equipment": []
    },
    {
      "id": "BDE_62_CABDE",
      "parent_id": "GA_78_OPAA",
      "name": "62nd OPAA Combined Arms Brigade (11th ACR OPAA Role)",
      "short": "62nd CA-BDE",
      "faction": "OPFOR",
      "echelon": "CA-BDE",
      "force_id": null,
      "branch": "COMBINED_ARMS",
      "role": "C2",
      "wff": "COMMAND_CONTROL",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 92,
      "notes": "Modular OPAA Combined Arms Brigade: 4x CABs (62-1 Medium, 62-2 Heavy, 62-3 Light/Mtn, 62-4 Assault Armor), 62nd Recon BN, 62nd Arty BN (+), 62nd AD BN, 62nd Ops Spt/INEW BN.",
      "equipment": [
        {
          "vehicle_id": "ZSL_10",
          "short_name": "ZSL-10 8×8 APC",
          "qty_cur": 6,
          "qty_auth": 6,
          "role_note": "CA-BDE Main & Tac Command Vehicles"
        }
      ]
    },
    {
      "id": "CAB_62_1_MED",
      "parent_id": "BDE_62_CABDE",
      "name": "62-1st Medium Combined Arms Battalion (8×8 ZBL-08)",
      "short": "62-1 Medium CAB",
      "faction": "OPFOR",
      "echelon": "CAB",
      "force_id": "MECH_APC_21",
      "branch": "MECH_WHEELED",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 90,
      "notes": "High-speed 8×8 wheeled CAB leading rapid corridor marches through Alpha/Bravo/Granite passes (<=18° slope limit).",
      "equipment": [
        {
          "vehicle_id": "ZSL_10",
          "short_name": "ZSL-10 8×8 APC",
          "qty_cur": 4,
          "qty_auth": 4,
          "role_note": "CAB Tac C2"
        }
      ]
    },
    {
      "id": "CO_62_1_1_IFV",
      "parent_id": "CAB_62_1_MED",
      "name": "1/62-1 Medium Mechanized Infantry Co (ZBL-08)",
      "short": "1/62-1 Med Co",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "MECH_WHEELED",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 88,
      "notes": "Advance guard 8×8 IFV company.",
      "equipment": [
        {
          "vehicle_id": "ZBL_08",
          "short_name": "ZBL-08 8×8 IFV",
          "qty_cur": 14,
          "qty_auth": 14,
          "role_note": "30mm + HJ-73D 8×8 IFVs"
        },
        {
          "vehicle_id": "HJ_12_TEAM",
          "short_name": "HJ-12 ATGM Team",
          "qty_cur": 4,
          "qty_auth": 4,
          "role_note": "Dismount Top-Attack ATGM"
        }
      ]
    },
    {
      "id": "CO_62_1_2_IFV",
      "parent_id": "CAB_62_1_MED",
      "name": "2/62-1 Medium Mechanized Infantry Co (ZBL-08)",
      "short": "2/62-1 Med Co",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "MECH_WHEELED",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 91,
      "notes": "Center corridor fixing/assault 8×8 IFV company.",
      "equipment": [
        {
          "vehicle_id": "ZBL_08",
          "short_name": "ZBL-08 8×8 IFV",
          "qty_cur": 14,
          "qty_auth": 14,
          "role_note": "30mm + HJ-73D 8×8 IFVs"
        },
        {
          "vehicle_id": "HJ_12_TEAM",
          "short_name": "HJ-12 ATGM Team",
          "qty_cur": 4,
          "qty_auth": 4,
          "role_note": "Dismount Top-Attack ATGM"
        }
      ]
    },
    {
      "id": "CO_62_1_3_IFV",
      "parent_id": "CAB_62_1_MED",
      "name": "3/62-1 Medium Mechanized Co (ZBL-08 / ZSL-10)",
      "short": "3/62-1 Med Co",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "MECH_WHEELED",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 92,
      "notes": "Depth / flank exploitation 8×8 company.",
      "equipment": [
        {
          "vehicle_id": "ZBL_08",
          "short_name": "ZBL-08 8×8 IFV",
          "qty_cur": 10,
          "qty_auth": 10,
          "role_note": "8×8 IFVs"
        },
        {
          "vehicle_id": "ZSL_10",
          "short_name": "ZSL-10 8×8 APC",
          "qty_cur": 6,
          "qty_auth": 6,
          "role_note": "10-Pax Assault Squad Carriers"
        }
      ]
    },
    {
      "id": "CO_62_1_ARM",
      "parent_id": "CAB_62_1_MED",
      "name": "4/62-1 Medium CAB Direct-Fire Armor Co",
      "short": "4/62-1 Armor Co",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARMOR",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 90,
      "notes": "105mm/125mm mobile direct-fire support for 8×8 companies.",
      "equipment": [
        {
          "vehicle_id": "ZTQ_15",
          "short_name": "ZTQ-15 Light Tank",
          "qty_cur": 10,
          "qty_auth": 10,
          "role_note": "105mm Direct Fire & GP105 ATGM"
        }
      ]
    },
    {
      "id": "BTY_62_1_FIRES",
      "parent_id": "CAB_62_1_MED",
      "name": "62-1st CAB Gun-Mortar & Weapons Co (PLL-05 / HJ-12)",
      "short": "62-1 Fires/AT Co",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARTILLERY",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 94,
      "notes": "Organic 9.5 km 120mm gun-mortars, MANPADS, and heavy ATGM platoon.",
      "equipment": [
        {
          "vehicle_id": "PLL_05",
          "short_name": "PLL-05 120mm",
          "qty_cur": 6,
          "qty_auth": 6,
          "role_note": "120mm 6×6 SP Gun-Mortars"
        },
        {
          "vehicle_id": "HJ_12_TEAM",
          "short_name": "HJ-12 ATGM Team",
          "qty_cur": 6,
          "qty_auth": 6,
          "role_note": "CAB ATGM Platoon"
        },
        {
          "vehicle_id": "FN_6_TEAM",
          "short_name": "FN-6 MANPADS",
          "qty_cur": 6,
          "qty_auth": 6,
          "role_note": "CAB Air Defense Squads"
        }
      ]
    },
    {
      "id": "CAB_62_2_HVY",
      "parent_id": "BDE_62_CABDE",
      "name": "62-2nd Heavy Combined Arms Battalion (ZBD-04A + ZTZ-99A/96B)",
      "short": "62-2 Heavy CAB",
      "faction": "OPFOR",
      "echelon": "CAB",
      "force_id": "MECH_IFV_111",
      "branch": "ARMOR_MECH",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 89,
      "notes": "Balanced 2x Tank Co + 2x ZBD-04A Tracked IFV Co + PLZ-07 122mm battery capable of <=28° off-road maneuver.",
      "equipment": [
        {
          "vehicle_id": "ZBD_04A",
          "short_name": "ZBD-04A IFV",
          "qty_cur": 3,
          "qty_auth": 3,
          "role_note": "Heavy CAB Command IFVs"
        }
      ]
    },
    {
      "id": "CO_62_2_1_TK",
      "parent_id": "CAB_62_2_HVY",
      "name": "1/62-2 Heavy Tank Co (ZTZ-99A)",
      "short": "1/62-2 Tank Co",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARMOR",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 86,
      "notes": "Lead heavy armor breach overwatch.",
      "equipment": [
        {
          "vehicle_id": "ZTZ_99A",
          "short_name": "ZTZ-99A",
          "qty_cur": 10,
          "qty_auth": 10,
          "role_note": "125mm MBT + JD-3 Laser Dazzler"
        }
      ]
    },
    {
      "id": "CO_62_2_2_TK",
      "parent_id": "CAB_62_2_HVY",
      "name": "2/62-2 Heavy Tank Co (ZTZ-96B)",
      "short": "2/62-2 Tank Co",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARMOR",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 90,
      "notes": "Second armor company fixing valley flanks.",
      "equipment": [
        {
          "vehicle_id": "ZTZ_96B",
          "short_name": "ZTZ-96B",
          "qty_cur": 10,
          "qty_auth": 10,
          "role_note": "125mm Modernized MBT"
        }
      ]
    },
    {
      "id": "CO_62_2_3_IFV",
      "parent_id": "CAB_62_2_HVY",
      "name": "3/62-2 Heavy Mechanized Infantry Co (ZBD-04A)",
      "short": "3/62-2 Hvy IFV",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARMOR_MECH",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 88,
      "notes": "Tracked IFV assault company with 4.5 km GP100 ATGMs.",
      "equipment": [
        {
          "vehicle_id": "ZBD_04A",
          "short_name": "ZBD-04A IFV",
          "qty_cur": 14,
          "qty_auth": 14,
          "role_note": "100mm + 30mm Tracked IFVs"
        },
        {
          "vehicle_id": "HJ_12_TEAM",
          "short_name": "HJ-12 ATGM Team",
          "qty_cur": 4,
          "qty_auth": 4,
          "role_note": "Dismount ATGM"
        }
      ]
    },
    {
      "id": "CO_62_2_4_IFV",
      "parent_id": "CAB_62_2_HVY",
      "name": "4/62-2 Heavy Mechanized Infantry Co (ZBD-04A)",
      "short": "4/62-2 Hvy IFV",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARMOR_MECH",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 91,
      "notes": "Tracked IFV exploitation company.",
      "equipment": [
        {
          "vehicle_id": "ZBD_04A",
          "short_name": "ZBD-04A IFV",
          "qty_cur": 14,
          "qty_auth": 14,
          "role_note": "100mm + 30mm Tracked IFVs"
        },
        {
          "vehicle_id": "HJ_12_TEAM",
          "short_name": "HJ-12 ATGM Team",
          "qty_cur": 4,
          "qty_auth": 4,
          "role_note": "Dismount ATGM"
        }
      ]
    },
    {
      "id": "BTY_62_2_FIRES",
      "parent_id": "CAB_62_2_HVY",
      "name": "62-2nd CAB Organic 122mm SPH & AT Co (PLZ-07)",
      "short": "62-2 PLZ-07 Bty",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARTILLERY",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 93,
      "notes": "Organic 9-gun PLZ-07 122mm tracked battery + FN-6 MANPADS.",
      "equipment": [
        {
          "vehicle_id": "PLZ_07",
          "short_name": "PLZ-07 122mm SPH",
          "qty_cur": 9,
          "qty_auth": 9,
          "role_note": "CAB Organic 122mm SPH (22 km)"
        },
        {
          "vehicle_id": "FN_6_TEAM",
          "short_name": "FN-6 MANPADS",
          "qty_cur": 6,
          "qty_auth": 6,
          "role_note": "SHORAD Teams"
        }
      ]
    },
    {
      "id": "CAB_62_3_MTN",
      "parent_id": "BDE_62_CABDE",
      "name": "62-3rd Light / Mountain Combined Arms Battalion (ZTQ-15 + CSK-181)",
      "short": "62-3 Mtn CAB",
      "faction": "OPFOR",
      "echelon": "CAB",
      "force_id": "MTZD_12",
      "branch": "LIGHT_MOUNTAIN",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 94,
      "notes": "High-relief crag infiltration CAB contesting >24–32° granite ridges (K-Bar, Patton, Granite shoulders) directly against 81st MBCT dismounts.",
      "equipment": [
        {
          "vehicle_id": "CSK_181",
          "short_name": "CSK-181 4×4",
          "qty_cur": 4,
          "qty_auth": 4,
          "role_note": "Mountain CAB Tac C2"
        }
      ]
    },
    {
      "id": "CO_62_3_1_MTN",
      "parent_id": "CAB_62_3_MTN",
      "name": "1/62-3 High-Mobility Mountain Rifle Co (CSK-181)",
      "short": "1/62-3 Mtn Co",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "LIGHT_MOUNTAIN",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 92,
      "notes": "Northern crag-seam infiltration company.",
      "equipment": [
        {
          "vehicle_id": "CSK_181",
          "short_name": "CSK-181 4×4",
          "qty_cur": 16,
          "qty_auth": 16,
          "role_note": "4×4 Assault Trucks (<=24°)"
        },
        {
          "vehicle_id": "HJ_12_TEAM",
          "short_name": "HJ-12 ATGM Team",
          "qty_cur": 6,
          "qty_auth": 6,
          "role_note": "Crag Overwatch CLUs"
        }
      ]
    },
    {
      "id": "CO_62_3_2_MTN",
      "parent_id": "CAB_62_3_MTN",
      "name": "2/62-3 High-Mobility Mountain Rifle Co (CSK-181)",
      "short": "2/62-3 Mtn Co",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "LIGHT_MOUNTAIN",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 95,
      "notes": "Central ridge infiltration & pass-rim clearing company.",
      "equipment": [
        {
          "vehicle_id": "CSK_181",
          "short_name": "CSK-181 4×4",
          "qty_cur": 16,
          "qty_auth": 16,
          "role_note": "4×4 Assault Trucks (<=24°)"
        },
        {
          "vehicle_id": "HJ_12_TEAM",
          "short_name": "HJ-12 ATGM Team",
          "qty_cur": 6,
          "qty_auth": 6,
          "role_note": "Crag Overwatch CLUs"
        }
      ]
    },
    {
      "id": "CO_62_3_3_MTN",
      "parent_id": "CAB_62_3_MTN",
      "name": "3/62-3 Crag Infiltration & Loitering Co (CSK-181 / CH-901)",
      "short": "3/62-3 Infil Co",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "LIGHT_MOUNTAIN",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 95,
      "notes": "Flank seam infiltration with multi-tube CH-901 loitering strike canisters.",
      "equipment": [
        {
          "vehicle_id": "CSK_181",
          "short_name": "CSK-181 4×4",
          "qty_cur": 14,
          "qty_auth": 14,
          "role_note": "4×4 Tactical Vehicles"
        },
        {
          "vehicle_id": "CH_901",
          "short_name": "CH-901 Loiter Drone",
          "qty_cur": 18,
          "qty_auth": 18,
          "role_note": "Tube-Launched Loitering Strike"
        }
      ]
    },
    {
      "id": "CO_62_3_ZTQ",
      "parent_id": "CAB_62_3_MTN",
      "name": "4/62-3 Mountain Light Tank Co (ZTQ-15 · <=32°)",
      "short": "4/62-3 ZTQ-15 Co",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARMOR",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ATTACHED",
      "auth_pct": 100,
      "bda_pct": 93,
      "notes": "Hydropneumatic ZTQ-15 light tanks climbing <=32° mountain benches with 105mm & GP105 ATGM.",
      "equipment": [
        {
          "vehicle_id": "ZTQ_15",
          "short_name": "ZTQ-15 Light Tank",
          "qty_cur": 14,
          "qty_auth": 14,
          "role_note": "105mm Mountain Light Tanks (<=32°)"
        }
      ]
    },
    {
      "id": "BTY_62_3_WPN",
      "parent_id": "CAB_62_3_MTN",
      "name": "62-3rd CAB Loitering Strike, ATGM & Air Defense Co",
      "short": "62-3 Wpn/Drone Co",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "FIRES",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 96,
      "notes": "CSK-181 podded CH-901 loitering swarms, HJ-12 teams, and summit FN-6 MANPADS.",
      "equipment": [
        {
          "vehicle_id": "CH_901",
          "short_name": "CH-901 Loiter Drone",
          "qty_cur": 24,
          "qty_auth": 24,
          "role_note": "CSK-181 Multi-Tube Pods"
        },
        {
          "vehicle_id": "HJ_12_TEAM",
          "short_name": "HJ-12 ATGM Team",
          "qty_cur": 6,
          "qty_auth": 6,
          "role_note": "Heavy Ridge ATGM"
        },
        {
          "vehicle_id": "FN_6_TEAM",
          "short_name": "FN-6 MANPADS",
          "qty_cur": 8,
          "qty_auth": 8,
          "role_note": "Summit Air Ambush"
        }
      ]
    },
    {
      "id": "CAB_62_4_ASSLT",
      "parent_id": "BDE_62_CABDE",
      "name": "62-4th Assault Armor Combined Arms Battalion (ZTZ-99A Shock)",
      "short": "62-4 Assault CAB",
      "faction": "OPFOR",
      "echelon": "CAB",
      "force_id": "TANK_24",
      "branch": "ARMOR",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 96,
      "notes": "2nd-echelon exploitation & counterattack shock CAB (3x ZTZ-99A Tank Cos + 1x ZBD-04A IFV Co) committing once pass defenses rupture.",
      "equipment": [
        {
          "vehicle_id": "ZTZ_99A",
          "short_name": "ZTZ-99A",
          "qty_cur": 2,
          "qty_auth": 2,
          "role_note": "CAB Command MBTs"
        }
      ]
    },
    {
      "id": "CO_62_4_1_TK",
      "parent_id": "CAB_62_4_ASSLT",
      "name": "1/62-4 Assault Heavy Tank Co (ZTZ-99A)",
      "short": "1/62-4 ZTZ-99A",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARMOR",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 95,
      "notes": "Lead shock wedge ZTZ-99A company.",
      "equipment": [
        {
          "vehicle_id": "ZTZ_99A",
          "short_name": "ZTZ-99A",
          "qty_cur": 10,
          "qty_auth": 10,
          "role_note": "125mm MBT + JD-3 Dazzler"
        }
      ]
    },
    {
      "id": "CO_62_4_2_TK",
      "parent_id": "CAB_62_4_ASSLT",
      "name": "2/62-4 Assault Heavy Tank Co (ZTZ-99A)",
      "short": "2/62-4 ZTZ-99A",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARMOR",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 96,
      "notes": "Right-wing shock armor company.",
      "equipment": [
        {
          "vehicle_id": "ZTZ_99A",
          "short_name": "ZTZ-99A",
          "qty_cur": 10,
          "qty_auth": 10,
          "role_note": "125mm MBT + JD-3 Dazzler"
        }
      ]
    },
    {
      "id": "CO_62_4_3_TK",
      "parent_id": "CAB_62_4_ASSLT",
      "name": "3/62-4 Assault Tank Co (ZTZ-96B)",
      "short": "3/62-4 ZTZ-96B",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARMOR",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 97,
      "notes": "Follow-on armor exploitation company.",
      "equipment": [
        {
          "vehicle_id": "ZTZ_96B",
          "short_name": "ZTZ-96B",
          "qty_cur": 10,
          "qty_auth": 10,
          "role_note": "125mm Modernized MBT"
        }
      ]
    },
    {
      "id": "CO_62_4_4_IFV",
      "parent_id": "CAB_62_4_ASSLT",
      "name": "4/62-4 Armored Assault IFV Co (ZBD-04A)",
      "short": "4/62-4 ZBD-04A",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARMOR_MECH",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 94,
      "notes": "Intimate IFV flank protection & defile clearance for ZTZ-99A tanks.",
      "equipment": [
        {
          "vehicle_id": "ZBD_04A",
          "short_name": "ZBD-04A IFV",
          "qty_cur": 14,
          "qty_auth": 14,
          "role_note": "100mm + 30mm Tracked IFVs"
        }
      ]
    },
    {
      "id": "BN_62_RECON",
      "parent_id": "BDE_62_CABDE",
      "name": "62nd Reconnaissance & Battlefield ISR Battalion",
      "short": "62nd Recon BN",
      "faction": "OPFOR",
      "echelon": "BN",
      "force_id": null,
      "branch": "RECON_ISR",
      "role": "ENABLING",
      "wff": "INTELLIGENCE",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 88,
      "notes": "Operates 12–25 km ahead of CA-BDE main body fusing ASN-209 UAS, CSK-181 armored scouts, and stay-behind mountain laser FOs.",
      "equipment": []
    },
    {
      "id": "CO_62_REC_VEH",
      "parent_id": "BN_62_RECON",
      "name": "1/62 Armored & High-Mobility Scout Co (ZBL-08 / CSK-181)",
      "short": "1/62 Scout Co",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "RECON_ISR",
      "role": "ENABLING",
      "wff": "INTELLIGENCE",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 85,
      "notes": "3-axis mounted reconnaissance screen stripping Blue MFRC pickets.",
      "equipment": [
        {
          "vehicle_id": "CSK_181",
          "short_name": "CSK-181 4×4",
          "qty_cur": 12,
          "qty_auth": 12,
          "role_note": "EO/GSR Mast Recon 4×4s"
        },
        {
          "vehicle_id": "ZBL_08",
          "short_name": "ZBL-08 8×8 IFV",
          "qty_cur": 6,
          "qty_auth": 6,
          "role_note": "Heavy Recon Escort"
        }
      ]
    },
    {
      "id": "CO_62_REC_UAS",
      "parent_id": "BN_62_RECON",
      "name": "2/62 Tactical UAS & Loitering Strike Co (ASN-209 / CH-901)",
      "short": "2/62 UAS/Strike",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "UAS",
      "role": "ENABLING",
      "wff": "INTELLIGENCE",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 92,
      "notes": "Persistent 10-hour ASN-209 orbits cueing GP155 precision fires & CH-901 hunter-killer swarms.",
      "equipment": [
        {
          "vehicle_id": "ASN_209",
          "short_name": "ASN-209 ISR UAS",
          "qty_cur": 6,
          "qty_auth": 6,
          "role_note": "Brigade 50 km ISR & Laser UAS"
        },
        {
          "vehicle_id": "CH_901",
          "short_name": "CH-901 Loiter Drone",
          "qty_cur": 24,
          "qty_auth": 24,
          "role_note": "Hunter-Killer Loitering Canisters"
        }
      ]
    },
    {
      "id": "CO_62_REC_LRS",
      "parent_id": "BN_62_RECON",
      "name": "3/62 Deep Crag Special Recon & Laser FO Co",
      "short": "3/62 Deep LRS",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "RECON_ISR",
      "role": "ENABLING",
      "wff": "INTELLIGENCE",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 90,
      "notes": "Inserts stay-behind 3-man laser designator & FN-6 teams onto Crash Hill, Granite Peak, and Tiefort.",
      "equipment": [
        {
          "vehicle_id": "CSK_181",
          "short_name": "CSK-181 4×4",
          "qty_cur": 8,
          "qty_auth": 8,
          "role_note": "Night Infiltration 4×4s"
        },
        {
          "vehicle_id": "HJ_12_TEAM",
          "short_name": "HJ-12 ATGM Team",
          "qty_cur": 4,
          "qty_auth": 4,
          "role_note": "CSOP Overwatch"
        },
        {
          "vehicle_id": "FN_6_TEAM",
          "short_name": "FN-6 MANPADS",
          "qty_cur": 4,
          "qty_auth": 4,
          "role_note": "Summit Air Ambush"
        }
      ]
    },
    {
      "id": "BN_62_ARTY",
      "parent_id": "BDE_62_CABDE",
      "name": "62nd Artillery Battalion (+) (PCL-181 / PLZ-05 / PHL-11 / AFT-10)",
      "short": "62nd Arty BN (+)",
      "faction": "OPFOR",
      "echelon": "BN",
      "force_id": null,
      "branch": "ARTILLERY",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 94,
      "notes": "Brigade Reconnaissance-Strike fires hub reinforced by 78th Group Army PHL-16 precision MRL detachment.",
      "equipment": [
        {
          "vehicle_id": "BL_904_RADAR",
          "short_name": "BL-904 CB Radar",
          "qty_cur": 2,
          "qty_auth": 2,
          "role_note": "35 km Counter-Battery Acquisition"
        }
      ]
    },
    {
      "id": "BTY_62_PCL181",
      "parent_id": "BN_62_ARTY",
      "name": "1/62 & 2/62 155mm Truck Howitzer Batteries (PCL-181)",
      "short": "1-2/62 PCL-181",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARTILLERY",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 94,
      "notes": "Dispersed 52-caliber 155mm 6×6 batteries (<55s shoot-and-scoot, 40 km ERFB-BB).",
      "equipment": [
        {
          "vehicle_id": "PCL_181",
          "short_name": "PCL-181 155mm",
          "qty_cur": 18,
          "qty_auth": 18,
          "role_note": "155mm/52-Cal 6×6 Truck SPH"
        }
      ]
    },
    {
      "id": "BTY_62_PLZ05",
      "parent_id": "BN_62_ARTY",
      "name": "3/62 Heavy Tracked 155mm SPH Battery [DS] (PLZ-05)",
      "short": "3/62 PLZ-05 Bty",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARTILLERY",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ATTACHED",
      "auth_pct": 100,
      "bda_pct": 95,
      "notes": "Tracked 155mm/52-caliber battery supporting Heavy & Assault CAB axes.",
      "equipment": [
        {
          "vehicle_id": "PLZ_05",
          "short_name": "PLZ-05 155mm SPH",
          "qty_cur": 9,
          "qty_auth": 9,
          "role_note": "Tracked 155mm/52-Cal SPH (39 km)"
        }
      ]
    },
    {
      "id": "BTY_62_PHL11_16",
      "parent_id": "BN_62_ARTY",
      "name": "4/62 Modular MRL & 78th GA Precision Rocket Det (PHL-11 / PHL-16)",
      "short": "4/62 MRL & PHL-16",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ARTILLERY",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 96,
      "notes": "Massed 122mm area saturation (30 km) + 370mm/300mm deep precision strikes (70 km).",
      "equipment": [
        {
          "vehicle_id": "PHL_11",
          "short_name": "PHL-11 122mm MRL",
          "qty_cur": 9,
          "qty_auth": 9,
          "role_note": "40-Tube 122mm Modular MRL"
        },
        {
          "vehicle_id": "PHL_16",
          "short_name": "PHL-16 Guided MRL",
          "qty_cur": 4,
          "qty_auth": 4,
          "role_note": "78th GA 370mm/300mm Precision MRL [DS]"
        }
      ]
    },
    {
      "id": "CO_62_AFT10",
      "parent_id": "BN_62_ARTY",
      "name": "62nd CA-BDE Heavy NLOS Anti-Tank Missile Co (AFT-10)",
      "short": "62nd AFT-10 Co",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "ATGM",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 93,
      "notes": "Brigade anti-armor reserve firing 10 km fiber-optic HJ-10 missiles from full ridge defilade.",
      "equipment": [
        {
          "vehicle_id": "AFT_10",
          "short_name": "AFT-10 NLOS ATGM",
          "qty_cur": 9,
          "qty_auth": 9,
          "role_note": "8-Cell 10 km Fiber-Optic ATGM Carriers"
        }
      ]
    },
    {
      "id": "BN_62_ADA",
      "parent_id": "BDE_62_CABDE",
      "name": "62nd Air Defense Battalion (HQ-17A / PGZ-09 / HQ-16FE)",
      "short": "62nd AD BN",
      "faction": "OPFOR",
      "echelon": "BN",
      "force_id": null,
      "branch": "AIR_DEFENSE",
      "role": "ENABLING",
      "wff": "PROTECTION",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 93,
      "notes": "Layered mobile C-UAS & SHORAD shield tied into 78th Group Army HQ-16FE medium-range IADS.",
      "equipment": []
    },
    {
      "id": "BTY_62_HQ17A",
      "parent_id": "BN_62_ADA",
      "name": "1/62 Mobile SHORAD SAM Battery (HQ-17A)",
      "short": "1/62 HQ-17A Bty",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "AIR_DEFENSE",
      "role": "ENABLING",
      "wff": "PROTECTION",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 92,
      "notes": "Fire-on-the-move 15 km SHORAD escorting lead CABs & artillery PAAs.",
      "equipment": [
        {
          "vehicle_id": "HQ_17A",
          "short_name": "HQ-17A SHORAD",
          "qty_cur": 8,
          "qty_auth": 8,
          "role_note": "15 km Fire-on-Move SHORAD TELARs"
        },
        {
          "vehicle_id": "HQ_16FE",
          "short_name": "HQ-16FE Med SAM",
          "qty_cur": 4,
          "qty_auth": 4,
          "role_note": "78th GA 40 km VLS SAM Umbrella [GS]"
        }
      ]
    },
    {
      "id": "BTY_62_PGZ09",
      "parent_id": "BN_62_ADA",
      "name": "2/62 Twin-35mm C-UAS SPAAG & MANPADS Battery (PGZ-09)",
      "short": "2/62 PGZ-09 Bty",
      "faction": "OPFOR",
      "echelon": "CO",
      "force_id": null,
      "branch": "AIR_DEFENSE",
      "role": "ENABLING",
      "wff": "PROTECTION",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 94,
      "notes": "35mm AHEAD programmable airburst C-UAS shredders protecting breach throats & PAAs.",
      "equipment": [
        {
          "vehicle_id": "PGZ_09",
          "short_name": "PGZ-09 35mm SPAAG",
          "qty_cur": 8,
          "qty_auth": 8,
          "role_note": "Twin-35mm AHEAD C-UAS SPAAGs"
        },
        {
          "vehicle_id": "FN_6_TEAM",
          "short_name": "FN-6 MANPADS",
          "qty_cur": 12,
          "qty_auth": 12,
          "role_note": "Pass-Crest Air Ambush Teams"
        }
      ]
    },
    {
      "id": "BN_62_OPS_SPT",
      "parent_id": "BDE_62_CABDE",
      "name": "62nd Operational Support, INEW & Combat Engineer Battalion",
      "short": "62nd Ops Spt BN",
      "faction": "OPFOR",
      "echelon": "BN",
      "force_id": null,
      "branch": "C4ISR_EW_ENGR",
      "role": "ENABLING",
      "wff": "COMMAND_CONTROL",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 91,
      "notes": "Executes Systems Confrontation electromagnetic/radar paralysis and armored obstacle breaching/minelaying.",
      "equipment": [
        {
          "vehicle_id": "OPAA_EW_C4",
          "short_name": "OPAA INEW Jammer",
          "qty_cur": 6,
          "qty_auth": 6,
          "role_note": "30 km VHF/UHF/GNSS Jammer & DF"
        },
        {
          "vehicle_id": "ASN_301",
          "short_name": "ASN-301 Anti-Radar",
          "qty_cur": 6,
          "qty_auth": 6,
          "role_note": "Anti-Radiation Loitering Swarm Cells"
        },
        {
          "vehicle_id": "GSL_130",
          "short_name": "GSL-130 Breacher",
          "qty_cur": 6,
          "qty_auth": 6,
          "role_note": "Assault Mine-Plow & Line-Charge Breachers"
        },
        {
          "vehicle_id": "GBL_130_MINELAYER",
          "short_name": "GBL-130 Minelayer",
          "qty_cur": 4,
          "qty_auth": 4,
          "role_note": "Tracked Rapid Scatterable Minelayers"
        }
      ]
    },
    {
      "id": "BDE_81_MBCT",
      "parent_id": null,
      "name": "81st Mobile Brigade Combat Team (ISV — NTC Main Effort)",
      "short": "81st MBCT (ISV)",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_BDE",
      "force_id": "BLUE_81_MBCT_ISV",
      "branch": "INFANTRY_ISV",
      "role": "C2",
      "wff": "COMMAND_CONTROL",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "3x ISV Infantry BNs, MFRC (1-82 CAV), 2-146 FA (155mm), 898 BEB, 181 BSB.",
      "equipment": []
    },
    {
      "id": "BN_1_161_IN",
      "parent_id": "BDE_81_MBCT",
      "name": "1-161 Infantry Battalion (ISV — West/North)",
      "short": "1-161 IN (ISV)",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_BN",
      "force_id": null,
      "branch": "INFANTRY_ISV",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "West / Granite Corridor",
      "equipment": []
    },
    {
      "id": "CO_A_1_161_IN",
      "parent_id": "BN_1_161_IN",
      "name": "A/1-161 Rifle Co (ISV)",
      "short": "A/1-161 Co",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "INFANTRY_ISV",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 16,
          "qty_cur": 16,
          "role_note": "Mounted ISV Rifle Co (2.5km DML)"
        },
        {
          "vehicle_id": "MBCT_DISMOUNT_INF",
          "short_name": "MBCT Dismount",
          "qty_auth": 12,
          "qty_cur": 12,
          "role_note": "9-Pax Dismounted Rifle/Javelin Squads"
        },
        {
          "vehicle_id": "ATGM_JAVELIN",
          "short_name": "FGM-148 Javelin",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "Company Anti-Armor CLUs"
        },
        {
          "vehicle_id": "BLUE_UAS_GHOSTX",
          "short_name": "MBCT sUAS",
          "qty_auth": 2,
          "qty_cur": 2,
          "role_note": "Co Organic sUAS ISR"
        }
      ]
    },
    {
      "id": "CO_B_1_161_IN",
      "parent_id": "BN_1_161_IN",
      "name": "B/1-161 Rifle Co (ISV)",
      "short": "B/1-161 Co",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "INFANTRY_ISV",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 16,
          "qty_cur": 16,
          "role_note": "Mounted ISV Rifle Co (2.5km DML)"
        },
        {
          "vehicle_id": "MBCT_DISMOUNT_INF",
          "short_name": "MBCT Dismount",
          "qty_auth": 12,
          "qty_cur": 12,
          "role_note": "9-Pax Dismounted Rifle/Javelin Squads"
        },
        {
          "vehicle_id": "ATGM_JAVELIN",
          "short_name": "FGM-148 Javelin",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "Company Anti-Armor CLUs"
        },
        {
          "vehicle_id": "BLUE_UAS_GHOSTX",
          "short_name": "MBCT sUAS",
          "qty_auth": 2,
          "qty_cur": 2,
          "role_note": "Co Organic sUAS ISR"
        }
      ]
    },
    {
      "id": "CO_C_1_161_IN",
      "parent_id": "BN_1_161_IN",
      "name": "C/1-161 Rifle Co (ISV)",
      "short": "C/1-161 Co",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "INFANTRY_ISV",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 16,
          "qty_cur": 16,
          "role_note": "Mounted ISV Rifle Co (2.5km DML)"
        },
        {
          "vehicle_id": "MBCT_DISMOUNT_INF",
          "short_name": "MBCT Dismount",
          "qty_auth": 12,
          "qty_cur": 12,
          "role_note": "9-Pax Dismounted Rifle/Javelin Squads"
        },
        {
          "vehicle_id": "ATGM_JAVELIN",
          "short_name": "FGM-148 Javelin",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "Company Anti-Armor CLUs"
        },
        {
          "vehicle_id": "BLUE_UAS_GHOSTX",
          "short_name": "MBCT sUAS",
          "qty_auth": 2,
          "qty_cur": 2,
          "role_note": "Co Organic sUAS ISR"
        }
      ]
    },
    {
      "id": "CO_WPN_1_161_IN",
      "parent_id": "BN_1_161_IN",
      "name": "WPN/1-161 Weapons Co (Mortar/AT)",
      "short": "WPN/1-161 Co",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "ATGM",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 6,
          "qty_cur": 6,
          "role_note": "Weapons Co Mobility"
        },
        {
          "vehicle_id": "ATGM_JAVELIN",
          "short_name": "FGM-148 Javelin",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "Long-Range Javelin Overwatch"
        },
        {
          "vehicle_id": "MTR_M120",
          "short_name": "M120 120mm",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "BN 120mm Organic Indirect"
        }
      ]
    },
    {
      "id": "BN_1_204_IN",
      "parent_id": "BDE_81_MBCT",
      "name": "1-204 Infantry Battalion (ISV — Center ME)",
      "short": "1-204 IN (ISV)",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_BN",
      "force_id": null,
      "branch": "INFANTRY_ISV",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "Center Main Effort / Whale Hook",
      "equipment": []
    },
    {
      "id": "CO_A_1_204_IN",
      "parent_id": "BN_1_204_IN",
      "name": "A/1-204 Rifle Co (ISV)",
      "short": "A/1-204 Co",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "INFANTRY_ISV",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 16,
          "qty_cur": 16,
          "role_note": "Mounted ISV Rifle Co (2.5km DML)"
        },
        {
          "vehicle_id": "MBCT_DISMOUNT_INF",
          "short_name": "MBCT Dismount",
          "qty_auth": 12,
          "qty_cur": 12,
          "role_note": "9-Pax Dismounted Rifle/Javelin Squads"
        },
        {
          "vehicle_id": "ATGM_JAVELIN",
          "short_name": "FGM-148 Javelin",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "Company Anti-Armor CLUs"
        },
        {
          "vehicle_id": "BLUE_UAS_GHOSTX",
          "short_name": "MBCT sUAS",
          "qty_auth": 2,
          "qty_cur": 2,
          "role_note": "Co Organic sUAS ISR"
        }
      ]
    },
    {
      "id": "CO_B_1_204_IN",
      "parent_id": "BN_1_204_IN",
      "name": "B/1-204 Rifle Co (ISV)",
      "short": "B/1-204 Co",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "INFANTRY_ISV",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 16,
          "qty_cur": 16,
          "role_note": "Mounted ISV Rifle Co (2.5km DML)"
        },
        {
          "vehicle_id": "MBCT_DISMOUNT_INF",
          "short_name": "MBCT Dismount",
          "qty_auth": 12,
          "qty_cur": 12,
          "role_note": "9-Pax Dismounted Rifle/Javelin Squads"
        },
        {
          "vehicle_id": "ATGM_JAVELIN",
          "short_name": "FGM-148 Javelin",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "Company Anti-Armor CLUs"
        },
        {
          "vehicle_id": "BLUE_UAS_GHOSTX",
          "short_name": "MBCT sUAS",
          "qty_auth": 2,
          "qty_cur": 2,
          "role_note": "Co Organic sUAS ISR"
        }
      ]
    },
    {
      "id": "CO_C_1_204_IN",
      "parent_id": "BN_1_204_IN",
      "name": "C/1-204 Rifle Co (ISV)",
      "short": "C/1-204 Co",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "INFANTRY_ISV",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 16,
          "qty_cur": 16,
          "role_note": "Mounted ISV Rifle Co (2.5km DML)"
        },
        {
          "vehicle_id": "MBCT_DISMOUNT_INF",
          "short_name": "MBCT Dismount",
          "qty_auth": 12,
          "qty_cur": 12,
          "role_note": "9-Pax Dismounted Rifle/Javelin Squads"
        },
        {
          "vehicle_id": "ATGM_JAVELIN",
          "short_name": "FGM-148 Javelin",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "Company Anti-Armor CLUs"
        },
        {
          "vehicle_id": "BLUE_UAS_GHOSTX",
          "short_name": "MBCT sUAS",
          "qty_auth": 2,
          "qty_cur": 2,
          "role_note": "Co Organic sUAS ISR"
        }
      ]
    },
    {
      "id": "CO_WPN_1_204_IN",
      "parent_id": "BN_1_204_IN",
      "name": "WPN/1-204 Weapons Co (Mortar/AT)",
      "short": "WPN/1-204 Co",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "ATGM",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 6,
          "qty_cur": 6,
          "role_note": "Weapons Co Mobility"
        },
        {
          "vehicle_id": "ATGM_JAVELIN",
          "short_name": "FGM-148 Javelin",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "Long-Range Javelin Overwatch"
        },
        {
          "vehicle_id": "MTR_M120",
          "short_name": "M120 120mm",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "BN 120mm Organic Indirect"
        }
      ]
    },
    {
      "id": "BN_3_161_IN",
      "parent_id": "BDE_81_MBCT",
      "name": "3-161 Infantry Battalion (ISV — East/South)",
      "short": "3-161 IN (ISV)",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_BN",
      "force_id": null,
      "branch": "INFANTRY_ISV",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "South / Alvord & Ties",
      "equipment": []
    },
    {
      "id": "CO_A_3_161_IN",
      "parent_id": "BN_3_161_IN",
      "name": "A/3-161 Rifle Co (ISV)",
      "short": "A/3-161 Co",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "INFANTRY_ISV",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 16,
          "qty_cur": 16,
          "role_note": "Mounted ISV Rifle Co (2.5km DML)"
        },
        {
          "vehicle_id": "MBCT_DISMOUNT_INF",
          "short_name": "MBCT Dismount",
          "qty_auth": 12,
          "qty_cur": 12,
          "role_note": "9-Pax Dismounted Rifle/Javelin Squads"
        },
        {
          "vehicle_id": "ATGM_JAVELIN",
          "short_name": "FGM-148 Javelin",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "Company Anti-Armor CLUs"
        },
        {
          "vehicle_id": "BLUE_UAS_GHOSTX",
          "short_name": "MBCT sUAS",
          "qty_auth": 2,
          "qty_cur": 2,
          "role_note": "Co Organic sUAS ISR"
        }
      ]
    },
    {
      "id": "CO_B_3_161_IN",
      "parent_id": "BN_3_161_IN",
      "name": "B/3-161 Rifle Co (ISV)",
      "short": "B/3-161 Co",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "INFANTRY_ISV",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 16,
          "qty_cur": 16,
          "role_note": "Mounted ISV Rifle Co (2.5km DML)"
        },
        {
          "vehicle_id": "MBCT_DISMOUNT_INF",
          "short_name": "MBCT Dismount",
          "qty_auth": 12,
          "qty_cur": 12,
          "role_note": "9-Pax Dismounted Rifle/Javelin Squads"
        },
        {
          "vehicle_id": "ATGM_JAVELIN",
          "short_name": "FGM-148 Javelin",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "Company Anti-Armor CLUs"
        },
        {
          "vehicle_id": "BLUE_UAS_GHOSTX",
          "short_name": "MBCT sUAS",
          "qty_auth": 2,
          "qty_cur": 2,
          "role_note": "Co Organic sUAS ISR"
        }
      ]
    },
    {
      "id": "CO_C_3_161_IN",
      "parent_id": "BN_3_161_IN",
      "name": "C/3-161 Rifle Co (ISV)",
      "short": "C/3-161 Co",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "INFANTRY_ISV",
      "role": "ACTION",
      "wff": "MOVEMENT_MANEUVER",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 16,
          "qty_cur": 16,
          "role_note": "Mounted ISV Rifle Co (2.5km DML)"
        },
        {
          "vehicle_id": "MBCT_DISMOUNT_INF",
          "short_name": "MBCT Dismount",
          "qty_auth": 12,
          "qty_cur": 12,
          "role_note": "9-Pax Dismounted Rifle/Javelin Squads"
        },
        {
          "vehicle_id": "ATGM_JAVELIN",
          "short_name": "FGM-148 Javelin",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "Company Anti-Armor CLUs"
        },
        {
          "vehicle_id": "BLUE_UAS_GHOSTX",
          "short_name": "MBCT sUAS",
          "qty_auth": 2,
          "qty_cur": 2,
          "role_note": "Co Organic sUAS ISR"
        }
      ]
    },
    {
      "id": "CO_WPN_3_161_IN",
      "parent_id": "BN_3_161_IN",
      "name": "WPN/3-161 Weapons Co (Mortar/AT)",
      "short": "WPN/3-161 Co",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "ATGM",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 6,
          "qty_cur": 6,
          "role_note": "Weapons Co Mobility"
        },
        {
          "vehicle_id": "ATGM_JAVELIN",
          "short_name": "FGM-148 Javelin",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "Long-Range Javelin Overwatch"
        },
        {
          "vehicle_id": "MTR_M120",
          "short_name": "M120 120mm",
          "qty_auth": 4,
          "qty_cur": 4,
          "role_note": "BN 120mm Organic Indirect"
        }
      ]
    },
    {
      "id": "CO_81_MFRC",
      "parent_id": "BDE_81_MBCT",
      "name": "81st Multi-Functional Recon Co (MFRC / 1-82 CAV)",
      "short": "81st MFRC",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "CAV_RECON",
      "role": "ENABLING",
      "wff": "INTELLIGENCE",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": []
    },
    {
      "id": "PLT_1_MFRC_SCT",
      "parent_id": "CO_81_MFRC",
      "name": "MFRC Forward Scout / TOW Platoon",
      "short": "MFRC Scout/TOW",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_PLT",
      "force_id": null,
      "branch": "CAV_RECON",
      "role": "ENABLING",
      "wff": "INTELLIGENCE",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 12,
          "qty_cur": 12,
          "role_note": "High-Speed Forward Screen"
        },
        {
          "vehicle_id": "MBCT_DISMOUNT_INF",
          "short_name": "MBCT Dismount",
          "qty_auth": 6,
          "qty_cur": 6,
          "role_note": "Saddle / Ridge Stay-Behind OPs"
        },
        {
          "vehicle_id": "ATGM_TOW",
          "short_name": "BGM-71 TOW",
          "qty_auth": 6,
          "qty_cur": 6,
          "role_note": "Mounted Screen Anti-Armor"
        }
      ]
    },
    {
      "id": "PLT_2_MFRC_UAS",
      "parent_id": "CO_81_MFRC",
      "name": "MFRC sUAS / Sensor Platoon",
      "short": "MFRC sUAS Plt",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_PLT",
      "force_id": null,
      "branch": "UAS",
      "role": "ENABLING",
      "wff": "INTELLIGENCE",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 12,
          "qty_cur": 12,
          "role_note": "Mobile C2 / Launchers"
        },
        {
          "vehicle_id": "MBCT_DISMOUNT_INF",
          "short_name": "MBCT Dismount",
          "qty_auth": 6,
          "qty_cur": 6,
          "role_note": "Foot Sensor Teams"
        },
        {
          "vehicle_id": "BLUE_UAS_GHOSTX",
          "short_name": "MBCT sUAS",
          "qty_auth": 6,
          "qty_cur": 6,
          "role_note": "Brigade Deep sUAS Reconnaissance"
        }
      ]
    },
    {
      "id": "BN_2_146_FA",
      "parent_id": "BDE_81_MBCT",
      "name": "2-146 Field Artillery Battalion (DS M777A2 155mm)",
      "short": "2-146 FA BN",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_BN",
      "force_id": null,
      "branch": "ARTILLERY",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": []
    },
    {
      "id": "BTY_A_2_146",
      "parent_id": "BN_2_146_FA",
      "name": "A/2-146 M777A2 Battery (6 Guns)",
      "short": "A/2-146 155mm",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "ARTILLERY",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "HOW_M777A2",
          "short_name": "M777A2 155mm",
          "qty_auth": 6,
          "qty_cur": 6,
          "role_note": "DS 155mm (30km / 180s Dwell)"
        }
      ]
    },
    {
      "id": "BTY_B_2_146",
      "parent_id": "BN_2_146_FA",
      "name": "B/2-146 M777A2 Battery (6 Guns)",
      "short": "B/2-146 155mm",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "ARTILLERY",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "HOW_M777A2",
          "short_name": "M777A2 155mm",
          "qty_auth": 6,
          "qty_cur": 6,
          "role_note": "DS 155mm (30km / 180s Dwell)"
        }
      ]
    },
    {
      "id": "BTY_C_2_146",
      "parent_id": "BN_2_146_FA",
      "name": "C/2-146 M777A2 Battery (6 Guns)",
      "short": "C/2-146 155mm",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_CO",
      "force_id": null,
      "branch": "ARTILLERY",
      "role": "ENABLING",
      "wff": "FIRES",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "HOW_M777A2",
          "short_name": "M777A2 155mm",
          "qty_auth": 6,
          "qty_cur": 6,
          "role_note": "DS 155mm (30km / 180s Dwell)"
        }
      ]
    },
    {
      "id": "BN_898_BEB",
      "parent_id": "BDE_81_MBCT",
      "name": "898th Brigade Engineer BN (MI / Sapper / EW)",
      "short": "898th BEB",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_BN",
      "force_id": null,
      "branch": "ENGINEER",
      "role": "ENABLING",
      "wff": "PROTECTION",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 12,
          "qty_cur": 12,
          "role_note": "Combat Engineers / BICO / Signal"
        }
      ]
    },
    {
      "id": "BN_181_BSB",
      "parent_id": "BDE_81_MBCT",
      "name": "181st Brigade Support Battalion (Sustainment)",
      "short": "181st BSB",
      "faction": "BLUE",
      "echelon": "BLUE_MBCT_BN",
      "force_id": null,
      "branch": "CSS",
      "role": "ENABLING",
      "wff": "SUSTAINMENT",
      "cmd_rel": "ORGANIC",
      "auth_pct": 100,
      "bda_pct": 100,
      "notes": "",
      "equipment": [
        {
          "vehicle_id": "M1301_ISV",
          "short_name": "M1301 ISV",
          "qty_auth": 12,
          "qty_cur": 12,
          "role_note": "Mobile Resupply / MEDEVAC ISVs"
        }
      ]
    }
  ],
  "isvDeltas": [
    {
      "delta_id": "OPAA_D01",
      "aa_id": "AA_SYSTEMS_CONFRONTATION_INEW_PARALYSIS",
      "call_id": "OPAA_CALL_01",
      "confidence": "HIGH",
      "legacy_assumption": "OPAA 62nd CA-BDE assumes INEW 30 km VHF/GNSS jamming + PHL-16 strikes on large ABCT/SBCT TOCs freeze Blue subordinate maneuver for 30–45 min.",
      "isv_mbct_reality": "81st MBCT decentralizes execution onto pre-surveyed passive LiDAR MGRS phase lines & terrain-masked <3s directional bursts, using 300–1,000m fiber-remoted TOC antennas and M1301 ISV couriers.",
      "day1_unadapted_opportunity": "Day 1: OPAA over-commits INEW jammers on high benches expecting Blue C2 paralysis, exposing kilowatt emitters to MICO TLS-BCT DF -> 2-146 FA 155mm kills.",
      "enemy_vote_adaptation": "Adapted: OPAA cycles INEW jammers in short 90s bursts tied to ASN-209 optical confirmation and shifts PHL-11 fire onto suspected ISV courier intersections.",
      "weight_day1": 0.94,
      "weight_adapted": 0.52
    },
    {
      "delta_id": "OPAA_D02",
      "aa_id": "AA_LIGHT_CAB_ZTQ15_CRAG_CONTEST",
      "call_id": "OPAA_CALL_02",
      "confidence": "HIGH",
      "legacy_assumption": "Legacy BCTs leave >20° granite shoulders unmanned, letting 62-3 Light/Mtn CAB climb <=32° benches with ZTQ-15 light tanks & CSK-181 squads unopposed.",
      "isv_mbct_reality": "81st MBCT dismounts 2.5 km early and occupies >32–35° jagged boulder rims (K-Bar Cut, Patton Pass, Granite Peak) BEFORE 62-3 arrives, top-attacking ZTQ-15s with Javelin CLUs.",
      "day1_unadapted_opportunity": "Day 1: ZTQ-15 platoons crest <=30° saddles expecting empty ridges and walk straight into 1,500–2,200m 81st Javelin crossfires.",
      "enemy_vote_adaptation": "Adapted: 62-3 precedes ZTQ-15 climbs with CH-901 loitering drone sweeps and PLL-05 120mm high-angle ridge prep.",
      "weight_day1": 0.92,
      "weight_adapted": 0.48
    },
    {
      "delta_id": "OPAA_D03",
      "aa_id": "AA_CH901_LOITERING_SWARM_VS_ISV",
      "call_id": "OPAA_CALL_03",
      "confidence": "HIGH",
      "legacy_assumption": "OPAA CH-901 multi-tube swarms hunt armored vehicles coiled within 400m of their firing line along valley floors.",
      "isv_mbct_reality": "81st enforces a strict 2.5 km Dismount Line (DML), tucking empty open-frame M1301 ISVs under crimson LiDAR cliff overhangs + multi-spectral thermal nets completely decoupled from ridge Javelin teams.",
      "day1_unadapted_opportunity": "Day 1: CH-901 swarms waste 60-min battery endurance searching empty valley approaches within 1 km of 81st Javelin flashes while hidden ISVs remain untouched 2.5 km back.",
      "enemy_vote_adaptation": "Adapted: OPAA pairs ASN-209 wide-area search deeper (3–5 km behind Blue FLOT) to hunt ISV hide washes during dusk resupply shuttles.",
      "weight_day1": 0.91,
      "weight_adapted": 0.46
    },
    {
      "delta_id": "OPAA_D04",
      "aa_id": "AA_ASN301_ANTI_RADAR_VS_TPQ53",
      "call_id": "OPAA_CALL_04",
      "confidence": "HIGH",
      "legacy_assumption": "OPAA ASN-301 anti-radiation loiterers home onto continuously radiating BCT AN/TPQ-53 counterfire radars within 8 minutes of first emission.",
      "isv_mbct_reality": "81st 2-146 FA executes strict <=30s radar radiate-and-displace windows cued by MICO passive acoustic/TLS tippers, backed by sacrificial decoy RF emitters 800m off-axis.",
      "day1_unadapted_opportunity": "Day 1: ASN-301 cells dive onto cheap off-axis RF decoys while AN/TPQ-53 stays alive to fix PHL-11 and BL-904.",
      "enemy_vote_adaptation": "Adapted: OPAA cross-cues ASN-301 RF bearings with ASN-209 EO confirmation before committing terminal dives.",
      "weight_day1": 0.88,
      "weight_adapted": 0.5
    },
    {
      "delta_id": "OPAA_D05",
      "aa_id": "AA_PCL181_55SEC_SHOOT_AND_SCOOT",
      "call_id": "OPAA_CALL_05",
      "confidence": "HIGH",
      "legacy_assumption": "PCL-181 6×6 155mm platoons scoot in <55s onto alternate wash spurs, defeating traditional 3-minute radar-to-155mm counter-battery loops.",
      "isv_mbct_reality": "81st infiltrates MFRC slant-OPs + TLS DF to fix PCL-181 pre-fire digital FDC check-ins and targets the <=18° wash choke exits & 15-min SX2190 ammo-transload trucks rather than the vacated firing stake.",
      "day1_unadapted_opportunity": "Day 1: Soft-skinned PCL-181 crews & unarmored ammo trucks get caught bottlenecked at predictable wash intersections during post-salvo scoots.",
      "enemy_vote_adaptation": "Adapted: 62nd Arty BN assigns dedicated PGZ-09 35mm + CSK-181 security pickets around wash exits and conducts nocturnal single-gun reloads.",
      "weight_day1": 0.86,
      "weight_adapted": 0.45
    },
    {
      "delta_id": "OPAA_D06",
      "aa_id": "AA_AFT10_10KM_NLOS_FIBER_ATGM",
      "call_id": "OPAA_CALL_06",
      "confidence": "HIGH",
      "legacy_assumption": "AFT-10 (HJ-10) carriers sit 5–9 km behind Barasu/Brown ridges picking off heavy tanks & Bradleys standing on military crests.",
      "isv_mbct_reality": "81st fights with zero vehicle silhouettes on crests—2-man dismount Javelin teams use micro-boulder keyholes and pop 120mm WP/HC smoke to blind HJ-10 TV/IIR video seekers while deep Cav OPs call 155mm on the AFT-10 reload site.",
      "day1_unadapted_opportunity": "Day 1: AFT-10 gunners find zero lucrative vehicle hulls in the EA and expend $150k fiber-optic missiles into boulder dummies.",
      "enemy_vote_adaptation": "Adapted: OPAA redirects AFT-10s to hunt 81st Weapons Co TOW-2B ISVs and M777A2 prime movers deep in rear valleys.",
      "weight_day1": 0.89,
      "weight_adapted": 0.49
    },
    {
      "delta_id": "OPAA_D07",
      "aa_id": "AA_ZTZ99A_JD3_LASER_DAZZLER_FOIL",
      "call_id": "OPAA_CALL_07",
      "confidence": "HIGH",
      "legacy_assumption": "ZTZ-99A JD-3 active laser dazzler detects Blue tank/Bradley laser rangefinders along the pass axis and blinds direct-fire gunners while returning 5.0 km GP125 ATGM fire.",
      "isv_mbct_reality": "81st FGM-148F Javelin CLU locks passively via imaging infrared (ZERO laser emission!) from >20° oblique flank crags outside the ZTZ-99A turret's frontal JD-3 arc.",
      "day1_unadapted_opportunity": "Day 1: ZTZ-99A crews orient turrets down-road waiting for LRF triggers and suffer simultaneous flank/top-attack Javelin kills with zero JD-3 warning.",
      "enemy_vote_adaptation": "Adapted: Heavy CAB staggers ZBD-04A 30mm turrets outward at 45–90° to hose flanking talus slopes preemptively with 100mm/30mm HE.",
      "weight_day1": 0.93,
      "weight_adapted": 0.47
    },
    {
      "delta_id": "OPAA_D08",
      "aa_id": "AA_PGZ09_HQ17A_CUAS_SHIELD_BYPASS",
      "call_id": "OPAA_CALL_08",
      "confidence": "HIGH",
      "legacy_assumption": "PGZ-09 twin-35mm AHEAD + HQ-17A 15 km SHORAD strip all Blue sUAS crossing the FLOT, blinding legacy BCT targeting.",
      "isv_mbct_reality": "81st keeps MBCT sUAS at +35–50m slant altitude BEHIND friendly Granite/Tiefort ridge masks (peeking obliquely over the saddle without crossing) while dismounted summit OPs provide unjammable eyes-on.",
      "day1_unadapted_opportunity": "Day 1: HQ-17A radiates continuously trying to acquire masked slant-drones, giving away its exact grid for 2-146 FA 155mm SEAD.",
      "enemy_vote_adaptation": "Adapted: PGZ-09 operates in passive EO/IR-only ambush mode closer to pass mouths to catch peeking sUAS without radar warning.",
      "weight_day1": 0.87,
      "weight_adapted": 0.44
    },
    {
      "delta_id": "OPAA_D09",
      "aa_id": "AA_ZBL08_MEDIUM_CAB_18DEG_CHOKE_TRAP",
      "call_id": "OPAA_CALL_09",
      "confidence": "HIGH",
      "legacy_assumption": "62-1 Medium CAB (ZBL-08 8×8) sprints 90 km/h down MSR Bull Run / Alpha-Bravo to outpace heavy Blue armor repositioning.",
      "isv_mbct_reality": "M1301 ISVs match 95 km/h road / 52 km/h off-road wash speed to beat 62-1 to Bravo (144m) & Barium (204m) <=18° throats, dropping RAAM/FASCAM + TOW-2B/Javelin traps where 8×8 ZBL-08s cannot climb >18° walls.",
      "day1_unadapted_opportunity": "Day 1: High-speed ZBL-08 columns accordion inside narrow <=18° canyons under 4.2 km TOW-2B and 120mm mortar fire.",
      "enemy_vote_adaptation": "Adapted: 62nd CA-BDE leads narrow canyons with 62-3 Light CAB CSK-181/ZTQ-15 flankers before committing 8×8 ZBL-08 main bodies.",
      "weight_day1": 0.9,
      "weight_adapted": 0.43
    },
    {
      "delta_id": "OPAA_D10",
      "aa_id": "AA_GSL130_BREACHER_SNIPER_KILL",
      "call_id": "OPAA_CALL_10",
      "confidence": "HIGH",
      "legacy_assumption": "GSL-130 assault breachers survive long-range frontal tank fire behind MBT glacis armor long enough to fire dual 120m line charges.",
      "isv_mbct_reality": "81st positions hidden 2-man Javelin sniper pairs 1,800m up-canyon on lateral granite shelves tasked exclusively to top-attack GSL-130 line-charge decks the instant they nose up to the FASCAM edge.",
      "day1_unadapted_opportunity": "Day 1: Catastrophic detonation of both lead GSL-130 breachers physically blocks the 144–272m pass throat for 45+ minutes.",
      "enemy_vote_adaptation": "Adapted: OPAA blinds lateral shelves with dense PLZ-07/PLL-05 WP smoke before pushing GSL-130s forward.",
      "weight_day1": 0.91,
      "weight_adapted": 0.48
    },
    {
      "delta_id": "OPAA_D11",
      "aa_id": "AA_GBL130_VALLEY_MINES_CRAG_BYPASS",
      "call_id": "OPAA_CALL_09",
      "confidence": "MEDIUM",
      "legacy_assumption": "In defense, GBL-130 rapid scatterable mine belts across 300–800m valley throats canalize attacking Blue vehicles into 50m AFT-10/ZTZ-99A bait gaps.",
      "isv_mbct_reality": "81st never enters the 50m valley bait gap mounted: rifle companies dismount 2.5 km out, traverse >22° rocky benches above the GBL-130 mine strip, and collapse the reverse-slope ZBD-04A/PLL-05 hides from the rear.",
      "day1_unadapted_opportunity": "Day 1: OPAA defensive kill-sack points outward into empty mined desert while 81st infantry roll up the reverse-slope ATGM line laterally.",
      "enemy_vote_adaptation": "Adapted: OPAA mixes anti-personnel trip/bounding mines and FN-6/HJ-12 security teams higher onto flanking talus benches.",
      "weight_day1": 0.85,
      "weight_adapted": 0.46
    },
    {
      "delta_id": "OPAA_D12",
      "aa_id": "AA_LATERAL_ISV_RESERVE_VS_62_4_ASSAULT_CAB",
      "call_id": "OPAA_CALL_10",
      "confidence": "HIGH",
      "legacy_assumption": "Once 62-1/62-2 fix Blue defenders forward, 62-4 Assault CAB (30x ZTZ-99A/96B) commits down whichever pass ruptures faster than legacy infantry reserves can reposition.",
      "isv_mbct_reality": "81st holds a mounted Weapons Co + Rifle Co reserve on M1301 ISVs along interior Siberia/Whale masked trails able to shift 10 km laterally in <12 min to re-seed RAAM and establish a fresh 12-CLU Javelin + 6-TOW kill box.",
      "day1_unadapted_opportunity": "Day 1: 62-4 Assault CAB pours into a 'ruptured' pass expecting an open dash to Razish/RUBA and hits an intact mobile TOW-2B/Javelin wall.",
      "enemy_vote_adaptation": "Adapted: 62nd CA-BDE tasks PHL-16 / PHL-11 interdiction strikes onto interior Blue lateral trail junctions at H+45.",
      "weight_day1": 0.89,
      "weight_adapted": 0.51
    }
  ],
  "callLessons": [
    {
      "call_id": "OPAA_CALL_01",
      "title": "Systems Confrontation First Strike: Survive H-60 INEW & PHL-16 C2 Paralysis",
      "domain": "C2_EW",
      "citation": "TRADOC G-2 ODIN OPAA WEG / ATP 7-100.3 Ch.2-3",
      "doctemp_id": "OPAA_SYSTEMS_PARALYSIS_ATTACK",
      "ntc_frequency_weight": 0.96,
      "summary": "OPAA prioritizes blinding Blue C2, GPS, and counterfire radars before armor contact; units without 300–1,000m fiber-remoted TOCs and passive MGRS phase-line triggers lose cohesion prior to H-Hour."
    },
    {
      "call_id": "OPAA_CALL_02",
      "title": "Contest High Crags Early Against 62-3 Light CAB ZTQ-15 (<=32°) & CSK-181",
      "domain": "MANEUVER",
      "citation": "ODIN OPAA Light/Mountain CAB Tactics / ATP 7-100.3",
      "doctemp_id": "OPAA_LIGHT_MTN_CAB_SEAM_INFIL",
      "ntc_frequency_weight": 0.94,
      "summary": "Unlike legacy road-bound mechanized OPFOR, OPAA Light CABs pair <=32° ZTQ-15 mountain light tanks with CSK-181 4×4 HJ-12 squads to fight 81st MBCT directly for K1–K21 high shoulders."
    },
    {
      "call_id": "OPAA_CALL_03",
      "title": "Enforce 2.5 km ISV Dismount Line & Overhead Camo Against CH-901 Swarms",
      "domain": "PROTECTION",
      "citation": "ODIN OPAA Loitering Munitions Study & NTC MBCT Lessons",
      "doctemp_id": "OPAA_LIGHT_MTN_CAB_SEAM_INFIL",
      "ntc_frequency_weight": 0.95,
      "summary": "Open-top M1301 ISVs left parked in open washes within 5–10 km of contact suffer rapid attrition from pod-launched CH-901 EO/IR loitering drones unless tucked under crimson cliff masks and thermal nets."
    },
    {
      "call_id": "OPAA_CALL_04",
      "title": "Defeat ASN-301 Anti-Radiation Loiterers via <=30s Radar Radiate-and-Scoot",
      "domain": "FIRES",
      "citation": "TRADOC G-2 ODIN ASN-301 Profile / ATP 7-100.3",
      "doctemp_id": "OPAA_INEW_RECON_STRIKE_SCREEN",
      "ntc_frequency_weight": 0.91,
      "summary": "ASN-301 loiters 4 hours waiting for AN/TPQ-53 or Q-50 radars to stay active >60s; strict short-burst emission control + RF decoys preserve Blue counterfire sensors."
    },
    {
      "call_id": "OPAA_CALL_05",
      "title": "Counter PCL-181 <55s Shoot-and-Scoot by Targeting Wash Exits & Ammo Transloads",
      "domain": "FIRES",
      "citation": "ODIN PCL-181 155mm Truck SPH Tactics / ATP 7-100.3",
      "doctemp_id": "OPAA_DISPERSED_SHOOT_SCOOT_PAA",
      "ntc_frequency_weight": 0.9,
      "summary": "PCL-181 40 km 155mm gun-trucks vacate firing points before slow counter-battery arrives; pair MICO TLS pre-fire FDC DF with slant sUAS to strike wash bottlenecks and 15-min reload points."
    },
    {
      "call_id": "OPAA_CALL_06",
      "title": "Break AFT-10 (HJ-10) 10 km NLOS Fiber-Optic Lock with Micro-Terrain & Smoke",
      "domain": "PROTECTION",
      "citation": "TRADOC G-2 ODIN AFT-10 Heavy ATGM WEG",
      "doctemp_id": "OPAA_THREE_ZONE_ELASTIC_DEFENSE",
      "ntc_frequency_weight": 0.88,
      "summary": "Because HJ-10 uses an unjammable fiber-optic video tether from 10 km defilade, defeat relies on zero crest skylining, 120mm WP/HC obscuration, and hunting the carrier during reload."
    },
    {
      "call_id": "OPAA_CALL_07",
      "title": "Foil ZTZ-99A JD-3 Laser Dazzlers with Passive Oblique IIR Javelin Ambush",
      "domain": "MANEUVER",
      "citation": "TRADOC G-2 ODIN ZTZ-99A WEG / Active Countermeasures",
      "doctemp_id": "OPAA_HEAVY_CAB_DEFILE_BREACH",
      "ntc_frequency_weight": 0.92,
      "summary": "Never lase ZTZ-99A frontally with eye-unsafe/LRF optics; engage passively with FGM-148F IIR top-attack from >20° flanking crags outside the turret's laser-warning/dazzler cone."
    },
    {
      "call_id": "OPAA_CALL_08",
      "title": "Fly Slant-Masked Behind Friendly Peaks Until HQ-17A / PGZ-09 SEAD Completes",
      "domain": "INTELLIGENCE",
      "citation": "ODIN OPAA Integrated Air Defense (HQ-17A & PGZ-09)",
      "doctemp_id": "OPAA_MEDIUM_CAB_RAPID_CORRIDOR",
      "ntc_frequency_weight": 0.93,
      "summary": "HQ-17A fires on the move to 15 km and PGZ-09 35mm AHEAD shreds small drones to 4.5 km; fly Blue sUAS behind friendly granite crests using oblique zoom until 155mm SEAD suppresses both."
    },
    {
      "call_id": "OPAA_CALL_09",
      "title": "Trap 8×8 ZBL-08 Medium CABs Inside <=18° Defile Throats & Bypass GBL-130 Mines High",
      "domain": "MANEUVER",
      "citation": "ODIN ZBL-08 / GBL-130 Mobility & NTC Terrain Audit",
      "doctemp_id": "OPAA_MEDIUM_CAB_RAPID_CORRIDOR",
      "ntc_frequency_weight": 0.89,
      "summary": "ZBL-08 8×8 columns stall hard inside FASCAM-seeded <=18° throats (Bravo 144m, Barium 204m, W Granite 120m), while 81st dismounts bypass GBL-130 valley mines along >22° talus benches."
    },
    {
      "call_id": "OPAA_CALL_10",
      "title": "Snipe Lead GSL-130 Breachers & Hold Mobile TOW/Javelin ISV Reserve for 62-4 CAB",
      "domain": "MANEUVER",
      "citation": "ATP 7-100.3 Breach/Exploitation & 81st MBCT TACSOP",
      "doctemp_id": "OPAA_HEAVY_CAB_DEFILE_BREACH",
      "ntc_frequency_weight": 0.94,
      "summary": "Killing the 2 lead GSL-130 mine-plow breachers corks the defile for 45 min; keep a mounted Weapons Co ISV reserve ready to sprint 10 km laterally when 62-4 Assault CAB commits."
    }
  ],
  "serialAliases": {
    "S01": {
      "name": "62nd REC Forward Screen (West)",
      "short": "62 REC West",
      "bn_name": "62nd Recon BN (CA-BDE)",
      "btg_name": "62nd CA-BDE Recon Screen",
      "veh_types_note": "11x CSK-181 4×4, 7x ZBD-04A IFV"
    },
    "S02": {
      "name": "62nd REC Deep & ASN-209 UAS Det",
      "short": "62 REC Ctr",
      "bn_name": "62nd Recon BN (CA-BDE)",
      "btg_name": "62nd CA-BDE Recon Screen",
      "veh_types_note": "6x CSK-181 Recon, 6x ASN-209 UAS, 3x CH-901 Pod, 1x ZBD-04A"
    },
    "S03": {
      "name": "62-1 CAB Recon Plt",
      "short": "62-1 REC S",
      "bn_name": "62-1 CAB Recon Plt",
      "btg_name": "62-1 Medium CAB",
      "veh_types_note": "7x ZBL-08, 6x CSK-181 Recon"
    },
    "S04": {
      "name": "62-1 CSOP & Loiter Det",
      "short": "62-1 CSOP",
      "bn_name": "62-1 CAB Recon Plt",
      "btg_name": "62-1 Medium CAB",
      "veh_types_note": "4x HJ-12 ATGM Team, 2x CH-901 Pod"
    },
    "S05": {
      "name": "1/62-1 Medium IFV Co (FSE)",
      "short": "1/62-1 ZBL",
      "bn_name": "62-1st Medium CAB (FSE)",
      "btg_name": "62-1 Medium CAB",
      "veh_types_note": "13x ZBL-08 8×8 IFV"
    },
    "S06": {
      "name": "2/62-1 Medium IFV Co (FSE)",
      "short": "2/62-1 ZBL",
      "bn_name": "62-1st Medium CAB (FSE)",
      "btg_name": "62-1 Medium CAB",
      "veh_types_note": "13x ZBL-08 8×8 IFV"
    },
    "S07": {
      "name": "3/62-1 Medium APC Co (FSE)",
      "short": "3/62-1 ZSL",
      "bn_name": "62-1st Medium CAB (FSE)",
      "btg_name": "62-1 Medium CAB",
      "veh_types_note": "12x ZSL-10 8×8 APC"
    },
    "S08": {
      "name": "62-1 PLL-05 Gun-Mortar & HJ-12",
      "short": "62-1 PLL/AT",
      "bn_name": "62-1st Medium CAB (FSE)",
      "btg_name": "62-1 Medium CAB",
      "veh_types_note": "6x PLL-05 120mm, 4x HJ-12 ATGM, 1x GSL-130 Breacher"
    },
    "S09": {
      "name": "62nd Breacher & Minelayer Co",
      "short": "62 Engr",
      "bn_name": "62nd Engr & AFT-10 Reserve",
      "btg_name": "62-1 Medium CAB",
      "veh_types_note": "4x GSL-130 Breacher, 4x GBL-130 Minelayer"
    },
    "S10": {
      "name": "62nd CA-BDE AFT-10 NLOS AT Co",
      "short": "62 AFT-10",
      "bn_name": "62nd Engr & AFT-10 Reserve",
      "btg_name": "62-1 Medium CAB",
      "veh_types_note": "8x AFT-10 NLOS ATGM, 4x CSK-181"
    },
    "S11": {
      "name": "1/62-2 Heavy Mech Co",
      "short": "1/62-2 ZBD",
      "bn_name": "62-2nd Heavy CAB (Main)",
      "btg_name": "62-2 Heavy CAB",
      "veh_types_note": "14x ZBD-04A IFV"
    },
    "S12": {
      "name": "2/62-2 Heavy Mech Co",
      "short": "2/62-2 ZBD",
      "bn_name": "62-2nd Heavy CAB (Main)",
      "btg_name": "62-2 Heavy CAB",
      "veh_types_note": "14x ZBD-04A IFV"
    },
    "S13": {
      "name": "3/62-2 Medium Mech Co",
      "short": "3/62-2 ZBL",
      "bn_name": "62-2nd Heavy CAB (Main)",
      "btg_name": "62-2 Heavy CAB",
      "veh_types_note": "14x ZBL-08 8×8 IFV"
    },
    "S14": {
      "name": "62-2 PLZ-07 122mm & HJ-12",
      "short": "62-2 PLZ/AT",
      "bn_name": "62-2nd Heavy CAB (Main)",
      "btg_name": "62-2 Heavy CAB",
      "veh_types_note": "6x PLZ-07 122mm SPH, 4x HJ-12 ATGM"
    },
    "S15": {
      "name": "1/62 & 2/62 PCL-181 155mm Btys",
      "short": "1-2/62 PCL",
      "bn_name": "62nd Arty BN (+)",
      "btg_name": "62nd CA-BDE Fires",
      "veh_types_note": "8x PCL-181 155mm Truck SPH"
    },
    "S16": {
      "name": "3/62 PCL-181 + PHL-11 MRL Bty",
      "short": "3/62 PCL/MRL",
      "bn_name": "62nd Arty BN (+)",
      "btg_name": "62nd CA-BDE Fires",
      "veh_types_note": "4x PCL-181 155mm, 3x PHL-11 122mm MRL"
    },
    "S17": {
      "name": "78th GA PLZ-05 155mm BN [Att]",
      "short": "78 PLZ-05",
      "bn_name": "62nd Arty BN (+)",
      "btg_name": "62nd CA-BDE Fires",
      "veh_types_note": "16x PLZ-05 155mm Tracked SPH"
    },
    "S18": {
      "name": "78th PHL-16 & BL-904 Radar",
      "short": "78 PHL-16",
      "bn_name": "62nd Arty BN (+)",
      "btg_name": "62nd CA-BDE Fires",
      "veh_types_note": "4x PHL-16 370mm MRL, 2x BL-904 CB Radar"
    },
    "S19": {
      "name": "62nd HQ-17A, PGZ-09 & HQ-16 Btys",
      "short": "62 AD IADS",
      "bn_name": "62nd AD / INEW Umbrella",
      "btg_name": "62nd CA-BDE Shield",
      "veh_types_note": "12x FN-6 MANPADS, 4x PGZ-09 35mm, 3x HQ-16FE, 2x HQ-17A"
    },
    "S20": {
      "name": "62nd INEW & ASN-301 Swarm Det",
      "short": "62 INEW/UAS",
      "bn_name": "62nd AD / INEW Umbrella",
      "btg_name": "62nd CA-BDE Shield",
      "veh_types_note": "2x ASN-209 UAS, 2x OPAA INEW Jammer, 2x ASN-301 Swarm"
    },
    "S21": {
      "name": "1/62-3 Mtn High-Mob Co",
      "short": "1/62-3 CSK",
      "bn_name": "62-3rd Light/Mtn CAB (Depth)",
      "btg_name": "62-3 Light/Mtn CAB",
      "veh_types_note": "15x CSK-181 4×4 (HJ-12 / RWS)"
    },
    "S22": {
      "name": "2/62-3 Mtn High-Mob Co",
      "short": "2/62-3 CSK",
      "bn_name": "62-3rd Light/Mtn CAB (Depth)",
      "btg_name": "62-3 Light/Mtn CAB",
      "veh_types_note": "15x CSK-181 4×4 (HJ-12 / RWS)"
    },
    "S23": {
      "name": "3/62-3 Mtn Infil & CH-901 Co",
      "short": "3/62-3 Infil",
      "bn_name": "62-3rd Light/Mtn CAB (Depth)",
      "btg_name": "62-3 Light/Mtn CAB",
      "veh_types_note": "14x CSK-181 4×4 + CH-901 Pods"
    },
    "S24": {
      "name": "62-3 Mtn Gun-Mortar & HJ-12",
      "short": "62-3 Wpn/AT",
      "bn_name": "62-3rd Light/Mtn CAB (Depth)",
      "btg_name": "62-3 Light/Mtn CAB",
      "veh_types_note": "6x PLL-05 120mm, 4x HJ-12 ATGM"
    },
    "S25": {
      "name": "1/62-2 Heavy Tank Co [DS]",
      "short": "1/62-2 ZTZ",
      "bn_name": "62nd Heavy Armor Reserve",
      "btg_name": "62-2 Heavy CAB",
      "veh_types_note": "9x ZTZ-99A MBT"
    },
    "S26": {
      "name": "2/62-2 Heavy Tank Co [DS]",
      "short": "2/62-2 ZTZ",
      "bn_name": "62nd Heavy Armor Reserve",
      "btg_name": "62-2 Heavy CAB",
      "veh_types_note": "8x ZTZ-96B MBT"
    },
    "S27": {
      "name": "3/62-2 Heavy Tank Co [DS]",
      "short": "3/62-2 ZTZ",
      "bn_name": "62nd Heavy Armor Reserve",
      "btg_name": "62-2 Heavy CAB",
      "veh_types_note": "8x ZTZ-96B MBT"
    },
    "S28": {
      "name": "62-3 ZTQ-15 Mtn Light Tank Co",
      "short": "62-3 ZTQ-15",
      "bn_name": "62nd Heavy Armor Reserve",
      "btg_name": "62-3 Light/Mtn CAB",
      "veh_types_note": "8x ZTQ-15 Mountain Light Tank (<=32°)"
    },
    "S29": {
      "name": "62-4 Assault CAB Recon Plt",
      "short": "62-4 REC",
      "bn_name": "62-4th Assault Armor Group (1)",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "4x CSK-181 Recon / JRVG-1"
    },
    "S30": {
      "name": "1/62-4 Assault Tank Co",
      "short": "1/62-4 ZTZ",
      "bn_name": "62-4th Assault Armor Group (1)",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "7x ZTZ-99A MBT"
    },
    "S31": {
      "name": "2/62-4 Assault Tank Co",
      "short": "2/62-4 ZTZ",
      "bn_name": "62-4th Assault Armor Group (1)",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "7x ZTZ-99A MBT"
    },
    "S32": {
      "name": "3/62-4 Assault Tank Co",
      "short": "3/62-4 ZTZ",
      "bn_name": "62-4th Assault Armor Group (1)",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "7x ZTZ-99A MBT"
    },
    "S33": {
      "name": "4/62-4 Shock Tank Co",
      "short": "4/62-4 ZTZ",
      "bn_name": "62-4th Assault Armor Group (2)",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "8x ZTZ-99A MBT"
    },
    "S34": {
      "name": "5/62-4 Shock Tank Co",
      "short": "5/62-4 ZTZ",
      "bn_name": "62-4th Assault Armor Group (2)",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "8x ZTZ-96B MBT"
    },
    "S35": {
      "name": "6/62-4 Shock Tank Co",
      "short": "6/62-4 ZTZ",
      "bn_name": "62-4th Assault Armor Group (2)",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "7x ZTZ-96B MBT"
    },
    "S36": {
      "name": "1/62-4 Mtn Flank ZTQ-15 Co",
      "short": "1/62-4 ZTQ",
      "bn_name": "62-4th Flank Light Armor",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "6x ZTQ-15 Mountain Light Tank"
    },
    "S37": {
      "name": "2/62-4 Mtn Flank ZTQ-15 Co",
      "short": "2/62-4 ZTQ",
      "bn_name": "62-4th Flank Light Armor",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "7x ZTQ-15 Mountain Light Tank"
    },
    "S38": {
      "name": "3/62-4 Mtn Flank ZTQ-15 Co",
      "short": "3/62-4 ZTQ",
      "bn_name": "62-4th Flank Light Armor",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "6x ZTQ-15 Mountain Light Tank"
    },
    "S39": {
      "name": "1/62-4 Assault Mech Co",
      "short": "1/62-4 Mech",
      "bn_name": "62-4th Assault Mech Group",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "15x ZBL-08 8×8 IFV"
    },
    "S40": {
      "name": "2/62-4 Assault Mech Co",
      "short": "2/62-4 Mech",
      "bn_name": "62-4th Assault Mech Group",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "15x ZBL-08 8×8 IFV"
    },
    "S41": {
      "name": "3/62-4 Heavy IFV Co",
      "short": "3/62-4 ZBD",
      "bn_name": "62-4th Assault Mech Group",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "10x ZBD-04A IFV, 4x ZBL-08 8×8"
    },
    "S42": {
      "name": "62-4 Attached PLZ-05 & PHL-11",
      "short": "62-4 Fires",
      "bn_name": "62-4th Fires / AD / Engr Group",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "12x PLZ-05 155mm SPH, 4x PHL-11 122mm MRL"
    },
    "S43": {
      "name": "62-4 HQ-17A, PGZ-09 & GSL-130",
      "short": "62-4 AD/EN",
      "bn_name": "62-4th Fires / AD / Engr Group",
      "btg_name": "62-4 Assault CAB (2nd Ech)",
      "veh_types_note": "4x PGZ-09 35mm, 3x HQ-17A, 2x OPAA INEW, 2x GSL-130 Breacher, 2x GBL-130 Minelayer"
    }
  },
  "opforVehicles": [
    {
      "id": "ZTZ_99A",
      "name": "ZTZ-99A Third-Generation Heavy Main Battle Tank (OPAA)",
      "short_name": "ZTZ-99A",
      "faction": "OPFOR",
      "role_group": "ARMOR_IFV",
      "role_badge": "OPAA Heavy MBT · 125mm + JD-3 Laser Dazzler",
      "mobility_class": "TRACKED_HEAVY_ARMOR",
      "traction": "Tracked",
      "vismod_surrogate": "M1A1 / Heavy Tank Vismod (11th ACR OPAA)",
      "crew_count": 3,
      "dismount_count": 0,
      "combat_weight_t": 55.0,
      "max_road_speed_kmh": 80.0,
      "max_offroad_speed_kmh": 48.0,
      "max_slope_deg": 28.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 0.0,
      "thermal_signature": "HIGH_TURBINE_DIESEL",
      "armor_class": "Composite + FY-4 Heavy ERA + JD-3 Active Laser Dazzler",
      "primary_weapon": "125mm ZPT-98 Smoothbore + GP125 Laser ATGM (5.0 km) + JD-3 Dazzler",
      "df_eff_range_m": 4000.0,
      "atgm_range_m": 5000.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 4500.0,
      "ew_range_m": 4000.0,
      "combat_power_per_btg": "14–28 per Heavy/Assault CAB",
      "mission": "Armored Shock Breakthrough & Long-Range Defile Overwatch",
      "capability_detail": "1,500 hp diesel gives superior power-to-weight dash across wide Mojave valley floors; turret-roof JD-3 laser countermeasure detects Blue LRF optics and responds with blinding laser pulses while firing 5.0 km GP125 gun-launched ATGMs.",
      "effects_detail": "8 rds/min autoloader; APFSDS defeats heavy armor at 3.5 km; GP125 outranges 81st Javelin by +2.5 km.",
      "vulnerability": "Top-attack passive IIR FGM-148F Javelin from >20 deg flanking crags outside JD-3 turret laser cone; FASCAM belly/track hits.",
      "standoff": {
        "threat_m": 5000.0,
        "max_threat_m": 5000.0,
        "badge": "OUTRANGES JAVELIN · 5.0 KM",
        "tone": "crimson",
        "advice": "Never duel frontally on valley floors: let ZTZ-99A enter narrow pass throats, avoid lasing directly into JD-3 dazzler, and engage top-deck from >20 deg crags with passive IIR Javelin (2.5 km)."
      },
      "serial_refs": [
        {
          "id": "S25",
          "short": "1/62-4 ZTZ"
        },
        {
          "id": "S30",
          "short": "1/62-4 Asslt"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "ZTQ_15",
      "name": "ZTQ-15 (Type 15) High-Altitude Mountain Light Tank (OPAA)",
      "short_name": "ZTQ-15 Light Tank",
      "faction": "OPFOR",
      "role_group": "ARMOR_IFV",
      "role_badge": "OPAA Mountain Light Tank · 105mm + <=32° Climb",
      "mobility_class": "TRACKED_LIGHT_MTN",
      "traction": "Tracked",
      "vismod_surrogate": "OSV-T / M113 Light Tank Vismod (11th ACR)",
      "crew_count": 3,
      "dismount_count": 0,
      "combat_weight_t": 33.0,
      "max_road_speed_kmh": 70.0,
      "max_offroad_speed_kmh": 46.0,
      "max_slope_deg": 32.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 0.0,
      "thermal_signature": "MODERATE_TRACKED",
      "armor_class": "Modular Light Composite + FY-2 ERA (30mm/RPG Frontal Immunity)",
      "primary_weapon": "105mm High-Pressure Rifled Gun + GP105 Laser/MMW ATGM (5.0 km) + 35mm AGL RWS",
      "df_eff_range_m": 3200.0,
      "atgm_range_m": 5000.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 4200.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "14 per Light/Mtn CAB",
      "mission": "High-Angle Mountain Shoulder Climb & Light CAB Direct Fire Support",
      "capability_detail": "Hydropneumatic suspension climbs <=32 deg talus benches (K-Bar Cut, Granite shoulders, Tiefort aprons) inaccessible to heavy MBTs, bringing 105mm HE/APFSDS and 5.0 km GP105 ATGMs directly against 81st MBCT dismount ridges.",
      "effects_detail": "35mm AGL RWS suppresses ridge-crest infantry OPs while 105mm bunker-buster and GP105 destroy TOW ISVs at 5.0 km.",
      "vulnerability": "Thinner hull/roof armor defeated cleanly by single Javelin, TOW-2B, or close-in M3E1 MAAWS 84mm tandem HEAT from boulder defilade.",
      "standoff": {
        "threat_m": 5000.0,
        "max_threat_m": 5000.0,
        "badge": "CRAG CLIMBER · <=32° · 5.0 KM",
        "tone": "crimson",
        "advice": "Do NOT assume >22 deg slopes protect 81st dismounts when facing 62-3 Light/Mtn CAB: site Javelin ambushes on >32 deg jagged boulder rims and kill ZTQ-15s first."
      },
      "serial_refs": [
        {
          "id": "S28",
          "short": "62-3 ZTQ Co"
        },
        {
          "id": "S36",
          "short": "1/62-3 ZTQ"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "ZTZ_96B",
      "name": "ZTZ-96B Modernized Second-Generation Main Battle Tank (OPAA)",
      "short_name": "ZTZ-96B",
      "faction": "OPFOR",
      "role_group": "ARMOR_IFV",
      "role_badge": "OPAA Medium-Weight Main Battle Tank · 125mm",
      "mobility_class": "TRACKED_HEAVY_ARMOR",
      "traction": "Tracked",
      "vismod_surrogate": "OSV-T / T-72 Surrogate (11th ACR OPAA)",
      "crew_count": 3,
      "dismount_count": 0,
      "combat_weight_t": 42.8,
      "max_road_speed_kmh": 72.0,
      "max_offroad_speed_kmh": 44.0,
      "max_slope_deg": 26.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 0.0,
      "thermal_signature": "HIGH_TRACKED",
      "armor_class": "Welded Modular Turret + FY-4 ERA Blocks",
      "primary_weapon": "125mm Smoothbore + GP125 Gun-Launched ATGM (5.0 km) + 12.7mm AA HMG",
      "df_eff_range_m": 3500.0,
      "atgm_range_m": 5000.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 3800.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "14 per Heavy CAB",
      "mission": "Heavy CAB 2nd-Wave Armor & Flank Fixation",
      "capability_detail": "1,000 hp upgraded powertrain and digital hunter-killer thermal FCS provide reliable 125mm fire support across Heavy CAB main-effort corridors without the 55-ton bridge/pass penalties of ZTZ-99A.",
      "effects_detail": "Carousel autoloader fires HE-Frag airburst and GP125 ATGM to 5.0 km.",
      "vulnerability": "Carousel ammo stowage vulnerable to catastrophic cook-off from Javelin / TOW-2B top-attack.",
      "standoff": {
        "threat_m": 5000.0,
        "max_threat_m": 5000.0,
        "badge": "125MM + ATGM · 5.0 KM",
        "tone": "crimson",
        "advice": "Engage from elevated reverse-slope keyholes with Javelin (2,500m) or TOW-2B (3,750–4,200m) once lead breach elements fix inside FASCAM."
      },
      "serial_refs": [
        {
          "id": "S26",
          "short": "2/62-2 ZTZ"
        },
        {
          "id": "S33",
          "short": "2/62-4 ZTZ"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "ZBD_04A",
      "name": "ZBD-04A Tracked Infantry Fighting Vehicle (OPAA Heavy CAB)",
      "short_name": "ZBD-04A IFV",
      "faction": "OPFOR",
      "role_group": "ARMOR_IFV",
      "role_badge": "OPAA Heavy CAB Tracked IFV · 100mm + 30mm",
      "mobility_class": "TRACKED_IFV",
      "traction": "Tracked",
      "vismod_surrogate": "OSV (M113 BMP-3 Surrogate · 11th ACR)",
      "crew_count": 3,
      "dismount_count": 7,
      "combat_weight_t": 24.5,
      "max_road_speed_kmh": 75.0,
      "max_offroad_speed_kmh": 45.0,
      "max_slope_deg": 28.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 0.0,
      "thermal_signature": "HIGH_TRACKED",
      "armor_class": "Applique Ceramic/Steel (30mm AP Frontal, 14.5mm Side)",
      "primary_weapon": "100mm Rifled Gun/Launcher (GP100 ATGM 4.5 km) + Coax 30mm Autocannon (2.5 km)",
      "df_eff_range_m": 2500.0,
      "atgm_range_m": 4500.0,
      "if_max_range_m": 4000.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 3800.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "28–42 per Heavy CAB",
      "mission": "Heavy CAB Armored Infantry Assault & 4.5 km Standoff Suppression",
      "capability_detail": "Backbone of OPAA Heavy CABs: combines 100mm HE-Frag indirect/direct shelling (4.0 km) and GP100 laser beam-riding ATGMs (4.5 km) with a high-rate 30mm cannon and 7-soldier rifle/HJ-12 squad.",
      "effects_detail": "100mm airburst HE lethal against unarmored M1301 ISVs and exposed ridge OPs out to 4.5 km.",
      "vulnerability": "High profile and internal 100mm HE carousel highly vulnerable to Javelin, TOW-2B, and 155mm VT/DPICM.",
      "standoff": {
        "threat_m": 4500.0,
        "max_threat_m": 4500.0,
        "badge": "GP100 ATGM · 4.5 KM",
        "tone": "crimson",
        "advice": "Outranges Javelin (2.5 km) by 2.0 km in open basins: keep M1301 ISVs behind 2.5 km DML terrain masks and ambush ZBD-04A flanks from >28 deg crags."
      },
      "serial_refs": [
        {
          "id": "S01",
          "short": "62 REC Screen"
        },
        {
          "id": "S41",
          "short": "4/62-4 ZBD"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "ZBL_08",
      "name": "ZBL-08 (Type 08) 8×8 Wheeled Infantry Fighting Vehicle (OPAA)",
      "short_name": "ZBL-08 8×8 IFV",
      "faction": "OPFOR",
      "role_group": "APC_MTZD",
      "role_badge": "OPAA Medium CAB 8×8 Wheeled IFV · 30mm + HJ-73D",
      "mobility_class": "WHEELED_APC",
      "traction": "Wheeled 8×8",
      "vismod_surrogate": "Stryker / BTR-82A 8×8 Vismod (11th ACR)",
      "crew_count": 3,
      "dismount_count": 7,
      "combat_weight_t": 21.0,
      "max_road_speed_kmh": 100.0,
      "max_offroad_speed_kmh": 36.0,
      "max_slope_deg": 18.0,
      "turn_r_m": 11.5,
      "dwell_limber_s": 0.0,
      "thermal_signature": "MODERATE_WHEELED",
      "armor_class": "Modular Ceramic Applique (12.7mm/23mm Frontal, 7.62mm AP All-Around)",
      "primary_weapon": "30mm ZPT-99 Autocannon (2.5 km) + Twin HJ-73D Rail ATGMs (3.0 km)",
      "df_eff_range_m": 2500.0,
      "atgm_range_m": 3000.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 3000.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "42 per Medium CAB",
      "mission": "High-Speed Corridor Exploitation & Medium CAB Mechanized Maneuver",
      "capability_detail": "Primary maneuver platform of 62-1 Medium CAB: sprints 90–100 km/h on graded desert MSRs (Bull Run, Santa Fe) to seize passes early, but 8×8 tires and 11.5 m turn radius restrict off-road climbs strictly to <=18 deg.",
      "effects_detail": "30mm APDS/HE shreds unarmored ISVs in open washes; carries 7 dismounts with QLZ-87 AGL or HJ-12.",
      "vulnerability": "Restricted to <=18 deg throats; vulnerable to TOW-2B (4.2 km), Javelin (2.5 km), .50 cal SLAP flank fire, and FASCAM tire/axle kills.",
      "standoff": {
        "threat_m": 3000.0,
        "max_threat_m": 3000.0,
        "badge": "WHEELED <=18° · 3.0 KM",
        "tone": "amber",
        "advice": "81st TOW-2B (4.2 km) outranges ZBL-08 by +1.2 km, and >18 deg boulder slopes block it completely—trap columns in Alpha/Bravo/Barium throats with FASCAM + Javelin."
      },
      "serial_refs": [
        {
          "id": "S05",
          "short": "1/62-1 ZBL"
        },
        {
          "id": "S11",
          "short": "1/62-1 Main"
        }
      ],
      "image_uri": "data:image/webp;base64,UklGRi4bAABXRUJQVlA4ICIbAACwkQCdASp8AcsAPp1EnUmlo6KhKrNr2LATiWVuvUCs+o8cx7LG8I8VdvQfE/EtZ6cY/TWSg56hP7mTdvMXwE8T9OE1cbDcFpstA06Zw83Gm/loGZZdeHbLiUhRlXb2Z3bjui6OQ4ddDSZK9lQPnIkvtjmeQyv9LDopzG6lBalE2O95geDJzogej0ObU/pfq0zl/TuEvxa+2DNj43hBSTc7pwzxJqKgrlJjFYWURo7qGQo9WI3Nyhf1h/MOT/bAnrepgY/XwIytnSU4t1zunEAMAUxJ8p0Pq3DzMsyaogkB3MZltd+P+LHI3jQXl5bvjbCoQEOxgzKUfGr5RYMI0xgHAmR/uK8a51Cd73qVWJbXHJVnEePxV8MCiZ4tEeyzXush+D+H4JlzScb6magXf+79kjftHgp6YWgiUOGupEc4xTng7e2FA60Vxkt8yl/HVTODkL2CFPtox/cwaFNaMrFRdp6WaZouVuNISN1XkP8oCnjgjA/8Y9srtaRqh4Aaf5Y9qcP1DYl2UpqV3nDBs+FlJURFlYPRGsz4J0BIyAynozAfmJRIdN/1+4bzr5kFOwC+p7QOs69+ff9emuf/71jTYZ/2fX6iAc7zQ/zIcDaehHIZ00/nM7hslHtuSUSul1IwnJ2jjPrTN/tM+LfckdrmRlkHNqPbdsmtvL2Rwvymw6y6Yw+MoDPGcFse7IBBO5iXtDW9nA4+GErDhgVNfgFmCacyklLAjHJGhTHn5a9ej0uzWnC106I1iEl9japef5qmn+RkVPemVPj1eKOQwVn+bHyj6zPZSYcg//CXPVVj795JaW/a7cQ/fe9Rifpte0L4H7R/d971Swz2NaO7RR5NKgqTymm28moP0YQ0E8jUQInYYn27X76wykpVYWd3qi58jUGRHAtzS+wWB5DBoYXLGGhxMpfy7sts+hwt5eR8nUwy779WXPBKYySJMTeATpVJgrmBpUbt6CWelHWu5fJqNMF9Bs1BkacIBsHH5M3y3J6Q+iGrjjIcmle2j+9rqv9iZJyP6njpv0G2vVxa5ebqEZD/ZV5V/pK8fpowuuG1ZwSGQowd7ZR0DKHXO5fFkaP/3svWSbqnVVekTUFDlXXYc9G1P+8kYPIo1BvjsvUljrFRE8shYdm5We7zaKpZtPQBaLOjrR8CBgq7WmDg0jBrqpBg2kSxWs/UVMLodMx2nNGLWSQ8/IxNut/A8WzNE6EH4fjNSzZyezyctgYMjzG7zJm5tHg5tlbZXM5HU1CN30EcZZTND50mIRBFp/xROeSyKGAdqK0AsVh6wJLA40DGsIre34/WuHoSeOlaoJuG5J0ogMrtDZ1x8LitGT52HmA1/JGT0X7FdqslSC/IPG4cYi8zKOF4tJChrC67ebwkP61PmMQmLjwxFOZMpul7afbOuDfhItJp/V04hCkhMRZ1qPmLJ97OVr3od6DQTGQ7cNatH1cyIor2m3/U+39+HsowEFlzpoPXhvw0hf/zieQaVDEbVsNaj+Jv1XglyzaCNuayV3jAsm/HM++M2JT0pPGrEukUek7l9UTyLb3VBiHhUSyLNcAAAP7xuBDOrjP1d0StHTxlcNY0ADOUJ83jpzBEq2ofh1xU6BtfQq0cgacBPrQgYOjMHQZO3NMct0jTpm2gMxWN/B9fRuy60uyYj0yShFbRp5W9Mm2zAUEIPAYdrJETzC+++4hGHV/qTt+gP7hES19ZtJC2osU3/LN3lyI4rk7ZdVY//PrpaHOKEmMy+HHqL45Z82nz71pd6wi4Dt4CQGJQdPcTx3P6gga0PV9CJV9NxLPJ5ea61/CAoLeagIBNZxhd5NFRlslMsYAAvlp0FZzaEZ+8Z3zDljg6xZ9of5jXyddcdrTtsL15eIW9/5+T1m/4uA8vLucIAce5FYxVazY6MkLZRmxNn5SsUHobboLpLoGMMwAsJn8Eg9YtQmVqdGRykYd73SdTHvPHrsrD01OcyTLg7pq3sqtxCE4vwn0VvmZPSTxFEjQiG2zedyT1ubv/9K0pOBWTPZBRUvcdrq4erSxLeyei6H03EHUJ++z69Oz1wQwSz37weWfoZWM/IEoj2ORE8JNTYIQSKuI4ESUKtJz4k/BSSHDYTk8h41RLpKWwOrpl8E9S8UKbdAGCt/OeZtIJS/3ahulTgyuEu5L7tlS+rk5nyQZhK4HuAu65rXtJk9RG+sH9ukUWBcX4WuH2J6cOv/JT89WDqHIj10EjupbZxKOIdWZDBoC0hgwEfpUAb1uudI3b678yLXk+sxMu7mHxafJw0zVZOXcLGeZnzzpALVAnQukr9Kqn4O9c1Eb6rmBeMqdkAYCEG8RkfIKMVxIthv3r3QO6O06owzZdFqD1KBW8VLzsL5LH2fGAqx/UyCf1rVZvdUal39dT5g0Oml4lKrDTq3n5XA8obsjMawHbnfrVp6zIsq7oHlIqBHb+/qSEQ6MsZccS44GLxt/kpINgo5o7i012wO6AxC40hyVTpVxAaqaEKqo8ga/I2voWcoeKhik+qw7VXILbjDFQvu38dhy3iBipy4xiPLh+PbK07C5U2h/zdvM/MoG1QyJkicj2GSkwTSvGlAzNz2gtitLc5fSjfuDamTZG3HTMR5VDvcNzwn3HpLV6sCfypfP6ByeYVwRtaqrFN/abANFM5jsAFQamYVwHuy5dCaoNLVKL8ebgA5OxIMtUz2M8nea3p1MU3vRxGvHi2/D74GdfAHesmaq6zyZ3t9kNIe7XPM7wBeXP7MWCi8DokwO1AnbRq/qgjaAY5UVUSHObtoElrscqRonmlqncp/YyDIkIhYDMdbz3jXm/AWFnrh/53OywyI9mq0hrCqP1lBdF+8zrw4zj0vw+45u15JTUgKybAt/0OA8SxofWOtzfD24UZRpOdYk7MJ+iNKp/WzTvKDGxL/gO/bU42xICwXOY1Vo3xaM17P5Two/BRPiWpGbVdDlwEZEH+nQhnZ7P86MqzLNgikdIpnUu589gE32mTetkADXPjn+AuK+w+VOXxUqYcqL5bBwP/FBhRlJhSqpegO/wLZnMcORQOQdwVjdLJMoVhfXd51nixijDIIMBSbXG2Tn/VUaRXLs/kus2la5J7NU59GykO6m3+UTdOJbP4YDuDWrzlriyw2WXapZC9unvfSJ2/GAzWqOUtMVbcGL02xaEpKAXcJz8w3J2NkXVNgq3ppufdT/Nu2HxbXf4hkiYc8zbCT8y50mH6rOQmOAk9F5kcmSQamzbNeaJUOKV3oZ8a2F2FrQoc5m0/m5gt7jgQ61cmFbmA76Y3F89nJgt8Zd7aiCTNhAeMuGMNZrm4H4V7zNPwKfHuds8ugLD/gTB5Jt9Hl3PNfpXNRqN9lopSQB7U8iMbLtc+YriZe5OlAYHv/guFQ66U8E3vbNn8HZMEpHCDCBDmCSPooUokwSAkM+mIV6gAMj1VNUXZNQkQDXn3qujGlfASZsWgBvp8u82mhkEyeK3rzvoYJ8wBzQE7p1yOjPEhQ5zLCu/MkrzqKWvEczPSH2x7ZxPTELQioEYvgX0Uu7jwbwHIqOBlOiG/yYWP/WJSAteDLMwHrHJGCECWq4RJcnhvUmwTrGEZPoSy9HF3jR1jTgNb3mrnp4wlUa2Q84DI5tpljo/bXTA55L2SoYYftzpuem3jEgLIubQYjegMLS3XaUkyZSXuJK2Hlwl3wghkD1Jjxliwx9rL4b759aOFgL0YRwjgjr/+ihyhqV7pDY0+jwCRz2i0qvT4LXsKU7HqOuCYsvYnfmJ31iuJ0cc+wbgn4dfiHqdxphi9aktEFuewf83kOGQDwKR5pfxJy5OGQs7EkfFH0gjmw218E/p+9mU3PbRjK4GWLpcvQ7gG+RazjWatuvMGgWbHJx9pDwm9vBX7GH4WKpF3efMpE7tLz+zvykFB+cYLPp8hk2zsdcEx6LGqtQJk6Gx4jCKIXNVDwxhB8U4FoLATe7yW9A2TI3lT8rNqzAQlQmsxOe6nvkOdpo10E+ShvbWBfHfwW5auk86EWm8hgxE655xJJ41Zg5eXYMAzzCFucxKILMmieDnX1Tr1zKrQekwMcmXD81BPLu05VdGbXGBRBgFlsUlKh9G3m8rW6worxqRNHEQWzX1iTibcGOD03cHDxGeCAHBZQuNfyCaxIDZp967NjK04/Tks9l7xNfKm7GKyTTT60T62F2lkZdXWPcVWtHEMm8IR3wbwTZfQc99Lm36ADborqrVr7NLkx4lzxZZijuLYcNmVp59V7sOeF2DMXvh755mAO1e39JgMWMPSouJuW/kNR22BTZnP3OObtczbyXRcmQ38VdDOTzrAtDXIKShfLoXBhm2/BjLGfzJng/A+Em1z7OiuHCxv3iRR+hS85ZF1V3VIPNG7MiMtWjSDQznjJcw7yAmZlX81uluQnu6ugGUzyAmeije1YD4F6Oc1w6/EATEXuswl7Fba7PgqCW9d86rJpdZiawY5RNBB95PKP7g252SrWSn1gw43aTNq4OohJgeITL0DlhhrwWa39cTOY57bU3xDVfR8SXkbKmDu78Vim3O+R+CPIBuLRHLLCkQ+uXHfndmKw585tQ42IQr2xBy19CtfSPa88QeAjK3tCs1q1IxtvCwnCOKLfjizbZkAYi3OJjozkEkJRZM/wJsLeFl6KN2+Kcbqcg2JCyC70DQYVoA/q45p7sroCxK1PcNKL3pP30yD0AWzrgQ8siB5OGoIORoNC4n8tweLTktWp2BTyMMnkBchD9E+M4A+keyaMul6TnSL7hpVBvM6GVPWWwoPU3amW92YwiPCylR9lYCdTIxmA70P7m6iVyDP+9UnkmRG1zFbFcuW7wF7xUVdWWB0bSRkH01dqncOFBUUkgLWz2hYooEFbrWo95c/UFtW1YXmIZrQZfMYWIxTh6WAwWDpFWnA9xbqbzUpfI16KN152YGmaHppoImBg0GA6LJdlf0H+Jj8cyKXqUQTyxBWoS6eeOHTHJ3xv+73LQYtwTbdsoe0dimZOwAB89qlHsQfOA7R5W2kCHj5kFHQ0Q/ISAvS2ldEMLivuHEpLyS/0kpCk+WV2WkmKJgep1mkCGmYPWrory/IC23/WPHXe/at102V+OF2UH5lyXstYRz1snru8CmaglMf4cGIwv2F1Dcbe1gAWpBHwCtJhwyFphDzzXUKWdBT50JmVNewAhslhkql3vvfAkJMzTjnC1+Di53jxGkcx+G1t0t9M6uaDeP3xiPZQgb1mipIutRpW/fbryqEAl7x0fK2HLMgzMftS0ONCi7oMZONhHLLDA67ajyDCCe1f3oEVXNDjcPEy2Eh2FPJeSDkz2IoeS1Nvq3Fy4pTAx0avlrmiou24vC4tf5G78jc9wlYHwcaLhn6EIINK/ihlADWw1+KAUbv3ImK3SvFLdxoUbgBRKa7BJ4McB+2QTAHyKvrQg5ItZ+jFegF5b6w6EbIFPs+ZMbcwBj58h3DRY9NSyjDI6xXbn3jRPlFmXBqjQPNYqAaWO4KiCAC6jDoULuEnUfK4P815kmDmXuBrRlHxAQTWLBfZV1E2WysUCNtlwGuROyR+I88y5Kw7MRnu/qqoVveyDQ0Gefg1O0nj+I0ZMIORsRxeGY4Mpde/G3TfdByjh2NLurAfjNc7l2mNM69HQpwJkGrgpBaQTPeKyC1OX1fz+epyzqCbXdEhiQ3HT8dgSx6GpPAxe72gPV40CiwV6LOwR4ENm5hE3mI3T+L2hLOvCEEPjqm3w25X+E+GFawkezmB2v6q5/FCxTQ+PmoOxnHZJTdk+KwYj4K5Qe97kFV+GOcYITh3NRkeZ/GDnYYL169LVdZ2KepGFhz0Nmk4Ed8s5Y4pmjtQGgE9NUVSs0bmPAwSz1IGYlZdu3WoL6y23gVQ0jYEMzT0PIamttYfQVuU6Wa83s0LsB4zyNcwe+iIyBySBFnXIe/7jKEGv4RglDBeCeShPBJXtGAjBBdODgknZ24gw5GKtJACyKm9YlmKMF8FHeFluoBBKlCfQsEgOCN77jYrtKSEllnMzQGex8ijmy6p+8OUiUsra1LaPHVgs7UT7qV7jjC7loGcp/vBxJK1rKqj9VPYLbU25kZRTAJoJ/K3f8GibCs2COkw0FrlqIgVcKqsCBBSxiPy8a9ZT3g5des25U3QFORdeVfdlZt1M04pdJa07YgnklscXfDpmRjbjbGUQLloOChd1+j0jyAEg44PoOEqVTVWy8zYOK8r2HQyYRrKx472kR2cVg5DYhdpa6t6LIII9skNJ3EkEvi+MkcyrLrhRapKkdsf8iuSSowJFAwoyQQUXznhd5MxhfmF57gQynDDmICo82LIiIpLl8ln4uP62Drm+O+rGiHz+XIZjN5Zbb0F4fiV52BHgOHida2ve4gteHjZL3pKfSIAB1b9pJYBH7qn6pJVtQOeT3NZA3Pkp/h4wjJ1AR+F9NRTxzNgSc/CoLibHR1vtUMswbRYriP+9qq6sKUG9E26Pnuca0TUZJGdW4LB/FgzqeipKSnP8xLsfiNTVv4paZvjY0bgaF4qgdEppv0TG2Sk2eukIUtxdeev0ikp1voZEFfQBF4J3RZE6XYyNdlF129Vog3oFZiOr7fTY3eqtydpAPDc9ON5lrHbrQvKomm7bJNDC3OViVmlLcV3ebQUHxrByHMKvktyLZen9pTlJrUqz//hy041/E5eZGgzh//QwFDFPtuslBddNFLAJBJtSyvrNkyn4w+1jIbIO5cnTV4pOdJPjN9fI4yryZjj5tdauzemgRJ5ke58ghIQLDXYCeb1rOw8/uQ1prmfmvVeYP818h+8AZjIZJPnRR/6q2Pturln5LBG4Ht2bacr4W9aWiX9Xc0Q8KsnlXSIBm3U61i/lELo2IEpRDeLhlmCGbws2MJVKyM/QTf85fEuaMKGHKdmUdT7LTMZUpYji+h+g530b8Nvj03rrm3ivLz4Uz+lWvlK1of9UJBNbKE1+Gs+6vHcc3Iq42j/oCtuImRTys6Efi6Nx5NyKIP7G05ewSFN+Y5b7vlPvAHJfF1dkNugTGW0zZc6NOepGIZ9LEIiKoddfY3QjuagZnh09oXoAjkOZDuHb0chZlZ2ogyO3oCNBIr1JBfDotcbc+7S6GXDkdPo/Lx4p6lp76Rk1P0RMBUuCk/IjGITjSYG/w6yFQ0YifPQQPHxI1fEPZ0twnNzDDLlvsMeGtRdwRgKHdLQJP895NAGGH3tvDgMowcB+rLa/K9F80vN44+PfYqsOlvHlkkqHOcwGY9/2nPomjbMo5/HfqO2DwlRU3Jc/4I8aRGz9k84qlsK8ScwoUpYlm0igbpEU+HSDrfv76AJn1UxFY+iLFZfgYVW+taurIyAaCXbvvyz5YfizR2TRbPfYHi+YnWyzf3605IBDWVNB1GzbNkEHQq2lSgXT82pICs3MndD7SXJloTMZWbg6dEglBvZcYkgELa1h7VS/R4ZbXnTAwJYD7fj5uuyWXUZetdzAcA0s9urwqIV5i4wI7txp64REhKDK/m+pxp/zZ3pJr+JWVomc4fLHEjCZ2L3D15zqI51c1BONCUrQuACMP1JBBo7HBkDQoQliG1RR038xlFW4KQzXK1lCm2KSdw81uzoU3eARC3ds3B+bUt4cxmVZlnaRp0GmuqeiUXknuoPT4yuo9+RT1mM8qNXzk0aa3kXwVr4plK2vlTKAM1av0L9XtQEvnOrfwQmR32F6nqPGHrDNV6L7MdxkybEUebBIBSOOwhsjvPvizFl8PsibnrhwAUr7Opo8WAduSF+nQF+0jk+HC5uwTtC2JX//eYVkYw2uJo+DwA+HwmgWK9mhzO+YuXQXhCuQdYapb3pap8E5ayS9TbYrtyg9zn/YD6Ab/T9OVgtIRxAKqox/fkyf40FLs8dzZ+gC74GnrqG1/qnV0Ateu4Hc4nJv9SyfBPDOPv2m2nKG9cb850sLKElsiZJzIBsRrVrT8JnfzoiQaQpfQagYZenQWD6RPBRZ4oHGkPz6echrJ0lyiKfq4zBeOOGBo7C4JogE0W/4IECZ1LqDiC/12qy5fHTRDF/cdttBQKf1VCbdC60eVdEg27v+RToCIajyQvtKdxDft0zDt2r91MLktNgAhI47Y+Aa3ljPcZ99/xkP0x0ZtQaFoiwWUK7Ncu4TDBxOmq5TI07M3N1URWCEhlMMQgS0fGccypvdX/r8us4Z9ibIgOyksEsF7MUOU0S3Q2VXPL3YxIfROhl9eFlYqbMmFnN5AKMxJ+FCNagHyekKECJ7xXxNuLburB05hlGIk1DJx9A/ODQYwDnaJR1DFPQ1DJKfWfp9qVjfC/FIwNKYaKzV1oX0WwaHhVkMnD2bnrJVCV14vUDMzZmlHTAzIgOK0uoG57hAcQaPTNN6bYY0Se0/XFhKfcWc8a6/jUSGMgZAgUBly23D/6GGip40TykaMk1LBVeyNuoPsUcQrCuHRKz1D7nhtviV7X2IyUtKR9PioBtnGzuUl6ZLPTI+EX5iHMBNSWtP+5o9PztVQQ/MNe7ep4+x1gJkLSbWkImFo9kf3lwy8cAWovtBO7W2etyte1CtFV+NcAt/SqoX3jda/kBO7YLEfi95pZ4zxNp9pkee5gzazSmI8kdTXF8UHYd+bcZP0ky9BXV8N6OcRHbhOlV/hINMN17nUDZOs73YVNMeMkJ5kwPt/Yi2LxSivv/fMIhxiEHwkFmtQMeHjDS6o/S5HW38VfDIyHq9uEerCPU41CYfi8G/QvqC+UMTV2hl3Etux4rRDFSIlr5Q8HkX+vvpw9QsO08rkuY01LOyhAnYLR+28f3UBZdt7sa1OzVO8L5zb9INwnlRheFEc1wwxNmQYyg2rMjeuW3iLrN3ejVHMGalKowIaOAWwnYWEBcRzxpLu6JEk53VBuyFZ2r7hFbO2cxDigDWxYoL/Gu9h9WldVl1hgChBYg9u015gTdSgPA8Gkr57W9SFRt/+7NbqYHrl3x7GrgLmCqQYF0MrAygx0Wm+F7m2wvDjb+WIqRgLp7VkC3iKNgWkbJcFkvqSf2iFh1g2NyQ/siFpdJga97lDNRLZDT4ReJQS5OzaBxSLaMenyI3KYtlwfxa2XgC9z/Fc6y6yWDu/hTrwd/ag1Bk9JQcug7ZHG+TyQCBC9sMbvQYFRLuD/9sElZlU4jqaqclmKximiLbNwQvpHBIC1zcDwanPAYhNAazRYJGu7ui7OGG2GoLL145l0l3no5Ot5yg2kasQRfgONYdrQLKUEH/Wuss4PvcM5aeEB+LQD+Hm9vEeklmTGhHOLZj+6714xeAA"
    },
    {
      "id": "ZSL_10",
      "name": "ZSL-10 8×8 Wheeled Armored Personnel Carrier (OPAA)",
      "short_name": "ZSL-10 8×8 APC",
      "faction": "OPFOR",
      "role_group": "APC_MTZD",
      "role_badge": "OPAA Medium CAB 8×8 Troop Transport · 12.7mm",
      "mobility_class": "WHEELED_APC",
      "traction": "Wheeled 8×8",
      "vismod_surrogate": "M1126 Stryker / BTR-80 APC Vismod (11th ACR)",
      "crew_count": 2,
      "dismount_count": 10,
      "combat_weight_t": 18.5,
      "max_road_speed_kmh": 100.0,
      "max_offroad_speed_kmh": 38.0,
      "max_slope_deg": 18.0,
      "turn_r_m": 11.0,
      "dwell_limber_s": 0.0,
      "thermal_signature": "MODERATE_WHEELED",
      "armor_class": "Light High-Hardness Steel (12.7mm Frontal, 7.62mm Side)",
      "primary_weapon": "Protected 12.7mm QJZ-89 Heavy Machine Gun Cupola (1.5 km) + Dismount Squad",
      "df_eff_range_m": 1500.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 2000.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "14–28 per Medium CAB",
      "mission": "Rapid Infantry Squad Delivery, Command Post & Combat Support Carrier",
      "capability_detail": "Raised-roof Type 08 8×8 variant delivering 10-soldier assault or sapper squads at 100 km/h along graded trails while remaining tethered to <=18 deg terrain.",
      "effects_detail": "12.7mm HMG local suppression (1.5 km); rapidly deploys dismount HJ-12/FN-6 teams at pass mouths.",
      "vulnerability": "Outranged by both 81st Javelin (2.5 km) and TOW-2B (4.2 km); defeated by .50 cal AP, 40mm HEDP, and 120mm mortars.",
      "standoff": {
        "threat_m": 1500.0,
        "max_threat_m": 1500.0,
        "badge": "81ST JAVELIN OUTRANGES · 1.5 KM",
        "tone": "amber",
        "advice": "Kill loaded ZSL-10s at 2.0–2.5 km with Javelin or TOW-2B BEFORE their 10-soldier HJ-12 dismount squads deploy onto pass shoulders."
      },
      "serial_refs": [
        {
          "id": "S21",
          "short": "1/62-1 ZSL"
        },
        {
          "id": "S39",
          "short": "3/62-1 ZSL"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "CSK_181",
      "name": "CSK-181 Mengshi Gen-3 4×4 Armored Tactical Vehicle (OPAA)",
      "short_name": "CSK-181 4×4",
      "faction": "OPFOR",
      "role_group": "APC_MTZD",
      "role_badge": "OPAA Light/Mtn CAB 4×4 Scout & Assault · <=24°",
      "mobility_class": "WHEELED_LTV",
      "traction": "Wheeled 4×4",
      "vismod_surrogate": "Up-Armored HMMWV / JLTV Scout Vismod (11th ACR)",
      "crew_count": 2,
      "dismount_count": 8,
      "combat_weight_t": 6.2,
      "max_road_speed_kmh": 120.0,
      "max_offroad_speed_kmh": 55.0,
      "max_slope_deg": 24.0,
      "turn_r_m": 7.5,
      "dwell_limber_s": 0.0,
      "thermal_signature": "LOW_COMPACT",
      "armor_class": "Light Stanag L1/L2 Armored Crew Capsule (7.62mm Ball/Splinter)",
      "primary_weapon": "Remote Weapon Station 12.7mm HMG / QLZ-04 35mm AGL (1.8 km) + Squad HJ-12",
      "df_eff_range_m": 1800.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 2800.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "48+ per Light/Mtn CAB & Recon BN",
      "mission": "High-Tempo Recon Screen, Crag-Seam Infiltration & Loitering Pod Carrier",
      "capability_detail": "Closest OPAA counterpart to 81st M1301 ISV: 120 km/h road / 55 km/h wash dash, tight 7.5 m turn radius, and <=24 deg climb lets 62-3 Light CAB race for narrow washes (K-Bar, Wormhole, Patton approaches) and launch CH-901 loitering swarms.",
      "effects_detail": "RWS 35mm AGL + 12.7mm HMG saturates defile mouths to 1.8 km while inserting dismount HJ-12 & laser FO teams.",
      "vulnerability": "Lightly armored against .50 cal M2, M240B AP, 40mm Mk19, 120mm HE-VT mortars, and any ATGM.",
      "standoff": {
        "threat_m": 1800.0,
        "max_threat_m": 1800.0,
        "badge": "FAST SEAM RUNNER · <=24°",
        "tone": "emerald",
        "advice": "Beat CSK-181 scouts to K1–K21 saddles by 15+ min using MFRC sUAS + M1301 ISVs, then sweep them with .50 cal / TOW-2B / 120mm VT."
      },
      "serial_refs": [
        {
          "id": "S03",
          "short": "62 REC South"
        },
        {
          "id": "S29",
          "short": "62-4 REC"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "AFT_10",
      "name": "AFT-10 (HJ-10) NLOS Fiber-Optic Heavy ATGM Carrier (OPAA)",
      "short_name": "AFT-10 NLOS ATGM",
      "faction": "OPFOR",
      "role_group": "ARMOR_IFV",
      "role_badge": "OPAA CA-BDE 10 km NLOS Fiber-Optic Top-Attack ATGM",
      "mobility_class": "TRACKED_IFV",
      "traction": "Tracked",
      "vismod_surrogate": "OSV ATGM / 9P163 Kornet Carrier Vismod (11th ACR)",
      "crew_count": 3,
      "dismount_count": 0,
      "combat_weight_t": 24.0,
      "max_road_speed_kmh": 70.0,
      "max_offroad_speed_kmh": 42.0,
      "max_slope_deg": 28.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 25.0,
      "thermal_signature": "MODERATE_TRACKED",
      "armor_class": "Tracked Light Armor Chassis (14.5mm Frontal, 7.62mm Side)",
      "primary_weapon": "8 × HJ-10 Fiber-Optic Man-in-the-Loop TV/IIR NLOS Missiles (10.0 km)",
      "df_eff_range_m": 10000.0,
      "atgm_range_m": 10000.0,
      "if_max_range_m": 10000.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 10000.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "9 per CA-BDE Anti-Tank Co",
      "mission": "Defilade Non-Line-of-Sight Precision Strike on High-Value Vehicles & CPs",
      "capability_detail": "Fires HJ-10 from complete reverse-slope hide 3–10 km behind ridges; real-time fiber-optic video link makes it immune to RF jamming and allows the gunner to lock onto hidden ISVs, TOW trucks, or radars mid-flight.",
      "effects_detail": "10.0 km NLOS top-attack tandem warhead lethal against armor, radars, and soft-skinned C2 nodes alike.",
      "vulnerability": "20-minute exposed crane reload cycle; fiber-optic seeker defeated by dense WP/HC obscuration smoke and deep overhead rock/camo netting.",
      "standoff": {
        "threat_m": 10000.0,
        "max_threat_m": 10000.0,
        "badge": "NLOS DEFILADE · 10.0 KM",
        "tone": "crimson",
        "advice": "Never park M1301 ISVs or TOC vehicles in open reverse-slope bowls visible from above: disperse under camo nets in narrow wadi cuts and hunt AFT-10 hides with slant sUAS -> 155mm."
      },
      "serial_refs": [
        {
          "id": "S10",
          "short": "62 AT Res"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "HJ_12_TEAM",
      "name": "HJ-12E Fire-and-Forget Top-Attack Dismount ATGM Team (OPAA)",
      "short_name": "HJ-12 ATGM Team",
      "faction": "OPFOR",
      "role_group": "ARMOR_IFV",
      "role_badge": "OPAA CAB Dismount Fire-and-Forget IIR/TV ATGM",
      "mobility_class": "DISMOUNT_FOOT",
      "traction": "Dismount / Crew",
      "vismod_surrogate": "11th ACR Dismount ATGM Team (Javelin/AT-14 Sim)",
      "crew_count": 2,
      "dismount_count": 0,
      "combat_weight_t": 0.05,
      "max_road_speed_kmh": 5.0,
      "max_offroad_speed_kmh": 4.0,
      "max_slope_deg": 35.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 0.0,
      "thermal_signature": "VERY_LOW",
      "armor_class": "Dismounted Infantry in Boulder Defilade",
      "primary_weapon": "HJ-12 Fire-and-Forget Top-Attack IIR (2.5 km Night) / Day TV (4.0 km) Missile",
      "df_eff_range_m": 2500.0,
      "atgm_range_m": 4000.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 3500.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "12–18 CLUs per CAB",
      "mission": "High-Crag Overwatch Ambush & Defile Denial",
      "capability_detail": "OPAA's direct equivalent to FGM-148 Javelin: soft-launch fire-and-forget tandem HEAT missile carried onto <=35 deg granite spurs by CSK-181 / ZBD-04A rifle squads.",
      "effects_detail": "4.0 km day EO / 2.5 km uncooled IIR night fire-and-forget top-attack.",
      "vulnerability": "Thermal sUAS detection on cold desert mornings; 120mm HE-VT airburst mortars and 81st sniper/Carl Gustaf counter-ridge sweeps.",
      "standoff": {
        "threat_m": 4000.0,
        "max_threat_m": 4000.0,
        "badge": "FIRE & FORGET · 4.0 KM",
        "tone": "crimson",
        "advice": "Never drive mounted M1301 ISVs inside 4.0 km of un-cleared crag spurs—clear commanding benches with dismounted scouts & 120mm HE-VT first."
      },
      "serial_refs": [
        {
          "id": "S04",
          "short": "62 CSOP"
        },
        {
          "id": "S08",
          "short": "62-1 Wpn/AT"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "PLZ_05",
      "name": "PLZ-05 155mm/52-Caliber Tracked Self-Propelled Howitzer (OPAA)",
      "short_name": "PLZ-05 155mm SPH",
      "faction": "OPFOR",
      "role_group": "FIRES_MRL",
      "role_badge": "OPAA Heavy CA-BDE 155mm/52-Cal Tracked SPH · 39 km",
      "mobility_class": "TRACKED_IFV",
      "traction": "Tracked",
      "vismod_surrogate": "M109A6 / 2S19 Tracked SPH Vismod (11th ACR)",
      "crew_count": 5,
      "dismount_count": 0,
      "combat_weight_t": 43.0,
      "max_road_speed_kmh": 65.0,
      "max_offroad_speed_kmh": 38.0,
      "max_slope_deg": 25.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 60.0,
      "thermal_signature": "HIGH_TRACKED",
      "armor_class": "Welded Steel Splinter/14.5mm Armor + NBC Overpressure",
      "primary_weapon": "155mm/52-Caliber Autoloaded Howitzer (39 km ERFB-BB / 50 km Rocket-Assist / GP155 Laser)",
      "df_eff_range_m": 2000.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 39000.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 0.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "18–27 per Heavy CA-BDE Artillery BN",
      "mission": "Brigade Deep Counter-Battery, Defile Isolation & GP155 Precision Fires",
      "capability_detail": "52-caliber 155mm tube outranges 81st DS M777A2 standard rounds (24.7 km) by +14 km using ERFB-BB, firing 4-round MRSI bursts and displacing from PAA washes inside 60 seconds.",
      "effects_detail": "8–10 rds/min burst; GP155 laser-guided rounds (20 km) cued by ASN-209 UAS or CSK-181 forward observers.",
      "vulnerability": "Out-scooted only by rapid AN/TPQ-53 -> digital counter-fire (<60s) or catching its stationary ammunition resupply vehicles during 15-min reload.",
      "standoff": {
        "threat_m": 39000.0,
        "max_threat_m": 39000.0,
        "badge": "52-CAL 155MM · 39.0 KM",
        "tone": "crimson",
        "advice": "PLZ-05 outranges towed M777A2 (24.7–30 km): enforce <120s 2-146 FA displacement drills and hunt PLZ-05 ammo transload trucks in Barasu/Panther PAAs."
      },
      "serial_refs": [
        {
          "id": "S17",
          "short": "78 GA PLZ-05"
        },
        {
          "id": "S42",
          "short": "62-4 PLZ-05"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "PCL_181",
      "name": "PCL-181 155mm/52-Caliber 6×6 Truck-Mounted Howitzer (OPAA)",
      "short_name": "PCL-181 155mm",
      "faction": "OPFOR",
      "role_group": "FIRES_MRL",
      "role_badge": "OPAA Medium/Light CA-BDE 6×6 Digital 155mm SPH · 40 km",
      "mobility_class": "WHEELED_APC",
      "traction": "Wheeled 6×6",
      "vismod_surrogate": "FMTV / Wheeled 155mm Gun-Truck Vismod (11th ACR)",
      "crew_count": 6,
      "dismount_count": 0,
      "combat_weight_t": 25.0,
      "max_road_speed_kmh": 90.0,
      "max_offroad_speed_kmh": 35.0,
      "max_slope_deg": 18.0,
      "turn_r_m": 10.5,
      "dwell_limber_s": 55.0,
      "thermal_signature": "MODERATE_WHEELED",
      "armor_class": "Armored 6×6 Crew Cab (7.62mm/Artillery Splinter) — Exposed Rear Breech",
      "primary_weapon": "155mm/52-Caliber Truck SPH (40 km ERFB-BB / GP155 Laser-Guided)",
      "df_eff_range_m": 1800.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 40000.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 0.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "18–27 per Med/Light CA-BDE Artillery BN",
      "mission": "High-Mobility Shoot-and-Scoot 155mm Fires Across Theater Corridors",
      "capability_detail": "Signature modern OPAA artillery system: automated hydraulic spade & digital inertial laying let PCL-181 halt on any <=18 deg desert wash, fire 4–6 155mm rounds to 40 km, and scoot at 90 km/h inside 55 seconds.",
      "effects_detail": "6 rds/min semi-auto loader; rapid lateral repositioning shifts massed fires from Granite to Whale Gap in minutes.",
      "vulnerability": "Unarmored rear gun crew & propellant racks during firing; soft tires vulnerable to 155mm HE-VT airburst, loitering munitions, and deep Cav/ISV raids.",
      "standoff": {
        "threat_m": 40000.0,
        "max_threat_m": 40000.0,
        "badge": "40.0 KM · <55S SCOOT",
        "tone": "crimson",
        "advice": "Standard counter-battery arrives after PCL-181 scoots: use MICO TLS DF on its digital FDC burst BEFORE first round and interdict predictable <=18 deg wash exits."
      },
      "serial_refs": [
        {
          "id": "S15",
          "short": "1-2/62 PCL-181"
        },
        {
          "id": "S16",
          "short": "3/62 PCL/PHL"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "PLZ_07",
      "name": "PLZ-07 122mm Tracked Self-Propelled Howitzer (OPAA CAB)",
      "short_name": "PLZ-07 122mm SPH",
      "faction": "OPFOR",
      "role_group": "FIRES_MRL",
      "role_badge": "OPAA Heavy CAB Organic 122mm Tracked SPH · 22 km",
      "mobility_class": "TRACKED_IFV",
      "traction": "Tracked",
      "vismod_surrogate": "OSV / 2S1 122mm SPH Vismod (11th ACR)",
      "crew_count": 5,
      "dismount_count": 0,
      "combat_weight_t": 24.5,
      "max_road_speed_kmh": 65.0,
      "max_offroad_speed_kmh": 40.0,
      "max_slope_deg": 27.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 60.0,
      "thermal_signature": "HIGH_TRACKED",
      "armor_class": "Light Tracked Armor Turret (12.7mm/Splinter)",
      "primary_weapon": "122mm PL-96 Howitzer (18 km HE / 22 km Base-Bleed)",
      "df_eff_range_m": 1500.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 22000.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 0.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "9 per Heavy CAB Organic Artillery Bty",
      "mission": "Responsive Battalion-Level Direct Support Suppression & Smoke",
      "capability_detail": "Organic to each OPAA Heavy CAB (eliminating brigade call-for-fire lag!): trails 4–8 km behind lead ZBD-04A companies to deliver 2-minute responsive 122mm HE and smoke on Blue Javelin ridges.",
      "effects_detail": "6–8 rds/min; immediate CAB-owned counter-ATGM ridge suppression.",
      "vulnerability": "22 km range is outranged by 81st DS 2-146 FA M777A2 (24.7–30 km) — prime AN/TPQ-53 counterfire kill.",
      "standoff": {
        "threat_m": 22000.0,
        "max_threat_m": 22000.0,
        "badge": "ORGANIC CAB 122MM · 22 KM",
        "tone": "crimson",
        "advice": "81st M777A2 (24.7–30 km) outranges PLZ-07: displace Javelin teams laterally 150m after every 2 shots because CAB-organic PLZ-07 responds in <2 min."
      },
      "serial_refs": [
        {
          "id": "S15",
          "short": "62 CAB Fires"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "PHL_16",
      "name": "PHL-16 (PCH-191) 370mm / 300mm Modular Guided MRL (OPAA)",
      "short_name": "PHL-16 Guided MRL",
      "faction": "OPFOR",
      "role_group": "FIRES_MRL",
      "role_badge": "OPAA Group Army 370mm/300mm Precision MRL · 70+ km",
      "mobility_class": "WHEELED_APC",
      "traction": "Wheeled 8×8",
      "vismod_surrogate": "HEMTT / M270 Heavy MRL Surrogate (11th ACR)",
      "crew_count": 4,
      "dismount_count": 0,
      "combat_weight_t": 42.0,
      "max_road_speed_kmh": 80.0,
      "max_offroad_speed_kmh": 30.0,
      "max_slope_deg": 16.0,
      "turn_r_m": 13.5,
      "dwell_limber_s": 90.0,
      "thermal_signature": "HIGH_LAUNCH_PLUME",
      "armor_class": "Armored 8×8 Tactical Cab (Splinter/7.62mm)",
      "primary_weapon": "Dual Modular Pods: 8 × 370mm BRE6 or 10 × 300mm BRC4 GNSS/INS Rockets (70+ km)",
      "df_eff_range_m": 0.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 70000.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 0.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "4–6 Attached [DS] from 78th Group Army",
      "mission": "Theater-Depth Precision Strike on Blue TOCs, BSAs, Radars & FARPs",
      "capability_detail": "Systems Confrontation operational hammer: fires 300mm/370mm satellite-guided unitary, cluster, and sensor-fuzed anti-armor submunitions across the entire 66×66 km NTC box from deep rear sanctuaries.",
      "effects_detail": "CEP <10 m precision strikes against stationary brigade TOCs, 181st BSB sustainment nodes, and 2-146 FA PAAs.",
      "vulnerability": "Massive vertical smoke/IR launch plume visible 20+ km; requires flat <=16 deg launch pads and 15-min crane pod swap—cue EAB HIMARS / Gray Eagle immediately.",
      "standoff": {
        "threat_m": 70000.0,
        "max_threat_m": 70000.0,
        "badge": "THEATER PRECISION · 70 KM",
        "tone": "crimson",
        "advice": "Never keep 81st Main CP / BSB static or unremoted: remote TOC antennas 300–1,000m on SM fiber and jump CPs inside 45 min of any ASN-209 overflight."
      },
      "serial_refs": [
        {
          "id": "S18",
          "short": "78 GA PHL-16"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "PHL_11",
      "name": "PHL-11 122mm 40-Tube Modular Multiple Rocket Launcher (OPAA)",
      "short_name": "PHL-11 122mm MRL",
      "faction": "OPFOR",
      "role_group": "FIRES_MRL",
      "role_badge": "OPAA CA-BDE 122mm 40-Tube Modular MRL · 30 km",
      "mobility_class": "WHEELED_APC",
      "traction": "Wheeled 6×6",
      "vismod_surrogate": "FMTV / BM-21 Grad MRL Vismod (11th ACR)",
      "crew_count": 3,
      "dismount_count": 0,
      "combat_weight_t": 21.0,
      "max_road_speed_kmh": 85.0,
      "max_offroad_speed_kmh": 34.0,
      "max_slope_deg": 18.0,
      "turn_r_m": 11.0,
      "dwell_limber_s": 60.0,
      "thermal_signature": "HIGH_SALVO_FLASH",
      "armor_class": "Armored 6×6 Crew Cab (7.62mm/Splinter)",
      "primary_weapon": "2 × 20-Tube Modular 122mm Rocket Pods (30 km Extended-Range HE/FASCAM)",
      "df_eff_range_m": 0.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 30000.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 0.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "9 per CA-BDE Rocket Artillery Bty",
      "mission": "Area Grid Saturation, Defile Prep & Remote Scatterable Mine Delivery",
      "capability_detail": "Replaces legacy single-tube reload MRLs with twin 20-round factory-sealed pods (10-min crane reload vs 30+ min manual); ripples 40 × 122mm rockets in 20 seconds onto 400×400 m grid squares.",
      "effects_detail": "Devastating area HE-Frag/thermobaric saturation against unarmored M1301 ISV assembly areas and exposed mountain saddles.",
      "vulnerability": "Bright dust/flash signature instantly acquired by AN/TPQ-53; vulnerable during pod-crane transload in reverse-slope washes.",
      "standoff": {
        "threat_m": 30000.0,
        "max_threat_m": 30000.0,
        "badge": "40-RD SALVO · 30.0 KM",
        "tone": "crimson",
        "advice": "Never coil more than 4 M1301 ISVs in a single wadi (>75m dispersion mandatory); trigger immediate AN/TPQ-53 counterfire on salvo origin."
      },
      "serial_refs": [
        {
          "id": "S16",
          "short": "3/62 PHL-11"
        },
        {
          "id": "S42",
          "short": "62-4 Fires"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "PLL_05",
      "name": "PLL-05 120mm 6×6 Self-Propelled Gun-Mortar (OPAA Medium CAB)",
      "short_name": "PLL-05 120mm",
      "faction": "OPFOR",
      "role_group": "FIRES_MRL",
      "role_badge": "OPAA Medium CAB 6×6 120mm SP Gun-Mortar · 9.5 km",
      "mobility_class": "WHEELED_APC",
      "traction": "Wheeled 6×6",
      "vismod_surrogate": "BTR / 2S23 Nona-SVK Gun-Mortar Vismod (11th ACR)",
      "crew_count": 4,
      "dismount_count": 0,
      "combat_weight_t": 16.5,
      "max_road_speed_kmh": 85.0,
      "max_offroad_speed_kmh": 35.0,
      "max_slope_deg": 18.0,
      "turn_r_m": 9.8,
      "dwell_limber_s": 30.0,
      "thermal_signature": "MODERATE_WHEELED",
      "armor_class": "Light 6×6 Armored Hull & Turret (12.7mm Frontal, 7.62mm Side)",
      "primary_weapon": "120mm Turreted Breech Gun-Mortar (9.5 km Indirect HE / 1.5 km Direct HEAT)",
      "df_eff_range_m": 1500.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 9500.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 0.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "6–9 per Medium CAB Fires Co",
      "mission": "Close-In High-Angle Ridge Defilade Suppression & Direct Bunker Busting",
      "capability_detail": "Organic to 62-1 Medium CAB: high-angle 120mm mortar trajectories drop rounds directly behind steep Granite/Razorback reverse-slope crests within 60 seconds of contact, outranging 81st M120 mortars (7.2 km) by +2.3 km.",
      "effects_detail": "8–10 rds/min indirect mortar fire (9.5 km) or 6 rds/min direct-fire HEAT (1.5 km).",
      "vulnerability": "Light wheeled armor (<=18 deg slope limit) easily destroyed by 81st M120/M777 counter-mortar radar fire or infiltrating Javelin teams.",
      "standoff": {
        "threat_m": 9500.0,
        "max_threat_m": 9500.0,
        "badge": "CAB GUN-MORTAR · 9.5 KM",
        "tone": "amber",
        "advice": "PLL-05 drops high-angle 120mm behind reverse slopes out to 9.5 km: dig overhead-cover scrapes on OPs and task Q-50/TPQ-53 counter-mortar fire immediately."
      },
      "serial_refs": [
        {
          "id": "S08",
          "short": "62-1 PLL-05"
        },
        {
          "id": "S14",
          "short": "62-1 Mtr/AT"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "HQ_17A",
      "name": "HQ-17A All-in-One Mobile SHORAD SAM TELAR (OPAA)",
      "short_name": "HQ-17A SHORAD",
      "faction": "OPFOR",
      "role_group": "ADA_SHORAD",
      "role_badge": "OPAA CA-BDE Mobile Fire-on-Move SHORAD SAM · 15 km",
      "mobility_class": "WHEELED_APC",
      "traction": "Wheeled 6×6 / Tracked",
      "vismod_surrogate": "SA-15 Tor / SA-22 SHORAD Vismod (11th ACR)",
      "crew_count": 3,
      "dismount_count": 0,
      "combat_weight_t": 21.5,
      "max_road_speed_kmh": 80.0,
      "max_offroad_speed_kmh": 38.0,
      "max_slope_deg": 20.0,
      "turn_r_m": 10.5,
      "dwell_limber_s": 0.0,
      "thermal_signature": "HIGH_RADAR_ACTIVE",
      "armor_class": "Light Armored TELAR Chassis (Splinter/7.62mm)",
      "primary_weapon": "8–16 × Vertically Launched Command/Active SHORAD SAMs (15.0 km)",
      "df_eff_range_m": 0.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 15000.0,
      "sensor_range_m": 25000.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "8–12 per CA-BDE Air Defense BN",
      "mission": "On-the-Move Maneuver Column Air Defense, C-UAS & Precision-Munition Intercept",
      "capability_detail": "Integrated AESA search + phased-array fire-control radar on a single 6×6 chassis fires vertically while moving at 25 km/h, wrapping advancing Medium/Heavy CAB columns in a continuous 15 km air-denial bubble.",
      "effects_detail": "<6s radar-to-launch reaction; engages Group 2–3 UAS, AH-64 Apache, and incoming PGMs simultaneously (up to 4 targets).",
      "vulnerability": "Active X/Ku-band search radar beacons its exact MGRS to MICO/EAB ELINT -> priority 155mm/GMLRS SEAD target before committing friendly UAS or aviation.",
      "standoff": {
        "threat_m": 15000.0,
        "max_threat_m": 15000.0,
        "badge": "MOVING SHORAD · 15.0 KM",
        "tone": "crimson",
        "advice": "Keep 81st MBCT sUAS below ridge crests (+35–50m slant behind friendly granite peaks) until HQ-17A radar emitters are fixed by ELINT and suppressed by 2-146 FA 155mm."
      },
      "serial_refs": [
        {
          "id": "S19",
          "short": "62 AD HQ-17A"
        },
        {
          "id": "S43",
          "short": "62-4 AD/EW"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "PGZ_09",
      "name": "PGZ-09 Dual-35mm Radar-Guided C-UAS SPAAG (OPAA)",
      "short_name": "PGZ-09 35mm SPAAG",
      "faction": "OPFOR",
      "role_group": "ADA_SHORAD",
      "role_badge": "OPAA Twin-35mm Programmable Airburst C-UAS SPAAG · 4.5 km",
      "mobility_class": "TRACKED_IFV",
      "traction": "Tracked",
      "vismod_surrogate": "2S6M Tunguska / ZSU-23-4 Vismod (11th ACR)",
      "crew_count": 3,
      "dismount_count": 0,
      "combat_weight_t": 35.0,
      "max_road_speed_kmh": 65.0,
      "max_offroad_speed_kmh": 40.0,
      "max_slope_deg": 26.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 0.0,
      "thermal_signature": "HIGH_TRACKED",
      "armor_class": "Tracked Armored Hull & Turret (14.5mm Frontal, 7.62mm Side)",
      "primary_weapon": "Twin 35mm AHEAD Programmable Airburst Autocannons (4.5 km ADA / 4.0 km Ground) + 4 Optional FN-6",
      "df_eff_range_m": 4000.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 4500.0,
      "sensor_range_m": 20000.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "6–12 per CA-BDE Air Defense BN",
      "mission": "Counter-sUAS Airburst Shield & Devastating Ground Ridge Suppression",
      "capability_detail": "Muzzle-velocity coils program tungsten-subprojectile airburst time fuzes on every 35mm round (1,100 rpm combined), creating an impenetrable tungsten cloud against Group 1–2 quadcopters/Pumas—and devastating ground ridge OPs at 4.0 km!",
      "effects_detail": "20 km search radar + EO/IR tracker (passive zero-RF tracking mode) shreds small drones at 4.5 km and unarmored ISVs at 4.0 km.",
      "vulnerability": "Exposed external radar dishes crippled by 155mm HE-VT fragmentation; hull vulnerable to TOW-2B / Javelin from masked ridge keyholes.",
      "standoff": {
        "threat_m": 4500.0,
        "max_threat_m": 4500.0,
        "badge": "35MM C-UAS CLOUD · 4.5 KM",
        "tone": "crimson",
        "advice": "Never fly quadcopters inside 4.5 km LOS of PGZ-09—and respect its 4.0 km direct-fire 35mm airburst against skyline infantry OPs!"
      },
      "serial_refs": [
        {
          "id": "S19",
          "short": "62 AD PGZ-09"
        },
        {
          "id": "S43",
          "short": "62-4 PGZ-09"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "HQ_16FE",
      "name": "HQ-16B/FE Medium-Range Vertical-Launch SAM Battery (OPAA)",
      "short_name": "HQ-16FE Med SAM",
      "faction": "OPFOR",
      "role_group": "ADA_SHORAD",
      "role_badge": "OPAA Operational Medium-Range VLS IADS Umbrella · 40+ km",
      "mobility_class": "WHEELED_APC",
      "traction": "Wheeled 6×6",
      "vismod_surrogate": "SA-17 Buk Medium SAM Surrogate (11th ACR)",
      "crew_count": 4,
      "dismount_count": 0,
      "combat_weight_t": 30.0,
      "max_road_speed_kmh": 75.0,
      "max_offroad_speed_kmh": 28.0,
      "max_slope_deg": 16.0,
      "turn_r_m": 12.8,
      "dwell_limber_s": 180.0,
      "thermal_signature": "HIGH_RADAR_VLS",
      "armor_class": "Soft-Skinned / Light Splinter 6×6 TEL & Radar Trucks",
      "primary_weapon": "6 × Cold/Hot-Launch Vertical Active/Semi-Active Radar SAMs (40.0 km)",
      "df_eff_range_m": 0.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 40000.0,
      "sensor_range_m": 85000.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "1 Battery [DS] from 78th Group Army AD BDE",
      "mission": "Theater Medium-Altitude Air Denial (Gray Eagle, CAS, Rotary-Wing)",
      "capability_detail": "360-degree vertical cold-launch canisters emplaced in rear Support Zone bowls (Leach/Barasu East) deny medium-altitude Blue ISR and Joint CAS across the entire NTC maneuver box, forcing Blue onto terrain-masked ground OPs.",
      "effects_detail": "40+ km engagement envelope down to 15 m AGL where radar LOS is unobstructed by mountain ridges.",
      "vulnerability": "Requires stationary outriggers & 3-min teardown (<=16 deg flat ground); high-power S/L-band acquisition radar is top EAB HIMARS/SEAD HPT.",
      "standoff": {
        "threat_m": 40000.0,
        "max_threat_m": 40000.0,
        "badge": "THEATER IADS · 40.0 KM",
        "tone": "crimson",
        "advice": "Exploit Fort Irwin's 400–700m granite ridge radar shadows for low-level rotary/sUAS routing while queuing EAB HIMARS SEAD onto the HQ-16 battery radar."
      },
      "serial_refs": [
        {
          "id": "S19",
          "short": "62 IADS HQ-16"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "FN_6_TEAM",
      "name": "FN-6 / QW-12 Dual-Band UV/IR MANPADS Air Defense Team (OPAA)",
      "short_name": "FN-6 MANPADS",
      "faction": "OPFOR",
      "role_group": "ADA_SHORAD",
      "role_badge": "OPAA CAB Dismount Flare-Resistant MANPADS · 6.0 km",
      "mobility_class": "DISMOUNT_FOOT",
      "traction": "Dismount / Crew",
      "vismod_surrogate": "11th ACR Dismount MANPADS Team (SA-18/24 Role)",
      "crew_count": 2,
      "dismount_count": 0,
      "combat_weight_t": 0.02,
      "max_road_speed_kmh": 5.0,
      "max_offroad_speed_kmh": 4.0,
      "max_slope_deg": 35.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 0.0,
      "thermal_signature": "VERY_LOW",
      "armor_class": "Dismounted Infantry on High Crag Perches",
      "primary_weapon": "FN-6 / QW-12 Passive Dual-Band Rosette IR/UV SAM (6.0 km, 3.8 km Ceiling)",
      "df_eff_range_m": 0.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 6000.0,
      "sensor_range_m": 7500.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "18–24 Launchers per CAB",
      "mission": "Zero-Emission Pass-Crest Air Ambush Against Rotary-Wing & Group 2–3 UAS",
      "capability_detail": "Zero RF emission warning! Inserted by CSK-181 or foot onto commanding peaks (Granite Mtn, Tiefort, Hill 970) to ambush MEDEVAC/air-assault helicopters and low-flying ISR drones slipping below HQ-16 radar horizons.",
      "effects_detail": "Digital 4-element pyramidal seeker discriminates aircraft exhaust/airframe contrast from standard decoy flares out to 6.0 km.",
      "vulnerability": "Dismounted thermal scan on mountain summits; suppress suspected MANPADS peaks with 120mm/155mm before air-assault or MEDEVAC ingress.",
      "standoff": {
        "threat_m": 6000.0,
        "max_threat_m": 6000.0,
        "badge": "PASSIVE AIR AMBUSH · 6.0 KM",
        "tone": "crimson",
        "advice": "Treat every OPAA-held summit within 6 km of an HLZ/FARP as a silent FN-6 trap: clear or smoke surrounding peaks prior to rotary-wing approach."
      },
      "serial_refs": [
        {
          "id": "S19",
          "short": "62 FN-6 Det"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "ASN_301",
      "name": "ASN-301 Anti-Radiation Loitering Munition Swarm (OPAA)",
      "short_name": "ASN-301 Anti-Radar",
      "faction": "OPFOR",
      "role_group": "RECON_UAS",
      "role_badge": "OPAA Anti-Radiation RF-Homing Loitering Swarm · 4h Loiter",
      "mobility_class": "AIR_UAS",
      "traction": "Air / 6-Cell Truck",
      "vismod_surrogate": "11th ACR Anti-Radar Loitering Strike Adjudication",
      "crew_count": 0,
      "dismount_count": 0,
      "combat_weight_t": 0.135,
      "max_road_speed_kmh": 220.0,
      "max_offroad_speed_kmh": 180.0,
      "max_slope_deg": 0.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 0.0,
      "thermal_signature": "LOW_PISTON_DRONE",
      "armor_class": "Composite Delta Airframe (Unarmored)",
      "primary_weapon": "Passive Broadband RF Homing Seeker (2–16 GHz) + 7,000-Pellet Laser-Prox Warhead",
      "df_eff_range_m": 0.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 28000.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 25000.0,
      "ew_range_m": 25000.0,
      "combat_power_per_btg": "6-Drone Canister Truck per CA-BDE Ops Spt BN",
      "mission": "Autonomous Destruction of Blue Counter-Battery Radars (AN/TPQ-53) & High-Power C2 Nodes",
      "capability_detail": "Core OPAA Systems Confrontation paralyzer: orbits 4 hours over the battle zone waiting for 81st AN/TPQ-53 / Q-50 counterfire radars or unremoted high-power TOC emitters to radiate, then dives autonomously onto the antenna at 220 km/h.",
      "effects_detail": "25 km passive RF acquisition radius around loiter track; shreds phased-array radar panels and unarmored generator/TOC compounds.",
      "vulnerability": "Strict radar radiate-and-scoot (<30s emission windows), 300–1,000m fiber-optic antenna remoting, RF decoys, and short-range C-UAS / HMG air guards.",
      "standoff": {
        "threat_m": 28000.0,
        "max_threat_m": 28000.0,
        "badge": "HUNTS TPQ-53 & TOC RF · 28 KM",
        "tone": "purple",
        "advice": "NEVER radiate AN/TPQ-53 continuously or co-locate antennas with TOC tents: enforce <=30s radar radiate-and-move drills and 300–1,000m SM fiber antenna standoff!"
      },
      "serial_refs": [
        {
          "id": "S20",
          "short": "62 INEW/Swarm"
        }
      ],
      "image_uri": "data:image/webp;base64,UklGRhofAABXRUJQVlA4IA4fAAAQsgCdASpWAeQAPp1EnUulo6KlJZH8sLATiWdtPMiuJRfsZUo/uA/iHtDV3GKv5ncQ9xv5n4h2FHQQSm787Rt5wp2Xwh6iJVj4tcvGrqkCjN9gUFi8UeeqXQRlC9oy4ZbC7P8/LcxKIYNvR2zo7Z5q5Al+ATGVKJjTaEOUMH/Lhxncm5Cil8mjMpnqDOvBz4LWVG5v+IFnQXLmcphoMnWiM2WGKjsd7LMZd/Sq/7Z9a4sdTn38CxtecWcskk/S4sa8IS+NuxXR7eUPjsYHwVyiFSFUJqZ01pfegf/UP+0efCc2I10ly+CwMpGZ459ZhGUxXk0p5spO+Ciy2bn14nwy00wMmMpNT7Muce34tFrMl+nl5LVd+kFyowBQXtkJwvdntk+WarjbrBESPcigZNvTA5T9Aq5wasU8d85sPsuohuECu1vc/oZPHFyvqn1buDx7o4ySCW+eLGpYrIYf9/m87sTyF7PRMTTTy37nuz/3sunIUi5wr2fbDsAuPtqYbB+Ux7Jax7pcjHi2xyiUkdjSoznWtMW0o9My+PbygrfWJM+z5sX/3lD0jxsFtyyNOl2PCOUsPiQgLZYO3qRom0gfimeEWMzuzPfE7R6fUy2jcT02OcWhNO5qMfC0t2GqXEvLbyt6LZczJ15eKGuSrgU1MDpT2YQmJTyJEeX8hpuCR8dvtwPcju1nEE+dH+gq8v3/7Z7OpjppRg12jCyHynzGWM7oUd2uEj9Of5l74IdOL6DuX6luarouFvv8BH0B7q8hXCxtTFVzlfO2qrL4d9j5jhMB1W5fMBNgh6Bfa5S9ku/Ft/9Rkj//f55+y+dWX+E5AhQCMMtTh3ETtq6Pq5ptJ6HrbWeOnt9l6Lg0Uu0xP9UPxG9F9ke2aqBt1f2GQ9CU2Fr2pXD2tR7/3bTv//vBJn/pcSgg7GxGrZmhLVDQcspFjMKGoxcQarq83KTky1WN6E07O8nAcRB7PA+ShqiyCf4cA/O2te0H7eS97HiSz7MChdIPc+1rf4dkUXKjF8/wlR51SH/M5lchA5AXWrosaEx0EzSMMQUccH7mmqcAKvkPwjIt+SUTwF+QmLiYa1jnVgN8sIpVJYLz/J7gWQdokLIO5i9FGEGztLrZLUEMBcDkeGz6QF2qUugz6DC9qyYJNoyxlygbc+xM9CLxp4z8k3vmdnsi654gKg1+j4FY8NeIl6M2dJwCbgF3DATC0+epqJiq15G+FIN5eROYfDLhf+9HH7+f6k4pGqpcxyiyRb4DjQV4wlagxaQikmZTXo7yVWMMNm2Q3cRLdGQF9IDo6q3SHV0BL6IJmph28pKfrHq4D793xCRZpng6fbKBl0cAXfjBLJNP89jqxVxD9PwF8AFze6CHA33zWq4EOMTM02fBvG0m/Su2f3bPwWQ6gImbyCf1k2BAfXAkbVap3Iiac3xs9pOD0+7k2fJ5FwQb5pSwp9EgTUCMeFKPDrIafz4ddCX/08W+wMCXk02Epea1bCbSfFXYSugyf5ISJQcavP1RO61N+szfMijQRzAoPMuy/idll7ztr8XsuXmfPhivcoCAWeMagjhIbkPaplES0vNqAGshRf1Ub2HbwrlUBPUfOMgeO3+/QbtAfZaMfe3H2pHgo6IHsEsNi04zriOjl/EAzbCOjhIw95XUBKK7xOz3vnZO6T0DrWA38/Et126p5tIXmGtTrH6/BAm2d0J7oLKnGGJsNxAkEbAxpc7yT6cuK57OLT1zgIYOlBjjuG3mLDFsc0I4q4vhdfRDazne1OGrHxCg1IPWootQN1+KkdlXYHjHGd0oJU3XVd15WNZxDKg5Rf2dxn7FF2vV3t+0Plx7dxSjRruf/CfSZr8xwN3vAFW7XlGrqaHr+McSPJQ1sZAlHTnFJnavNH6+IU2qPgkUU1q8R5rNFAD+3uu2aTzyfYCkV0YYbnR1KR3wXq0b8sWwOS+BGoVuutpEGX3dkVu8GCHnunRyuZ9mvnVAlTb/3CELrJOPBrcuhoeH+siSg4ExRvllSGJ1epUOs9/Yps+pDQUbWB24O/JDjUhHGPQzG5SD2z9RceMz61yX0bM0wES/q4ecqO7HpKIlDnegN4roSvTxAUvhkaX4fNC0MrWSO8quCnlBFAHn2GNgU8jZaXEqSCd4WJ72Wg5XGpX2/2SOZPZ1JRC9r07QVlHz1y5dEpLKiZohO/D1cFFE9xjtSPDVYLBzJF4CxKZ2QZT1CdrnANEDHmBrk99AuqYVggSbiCD68jsYRjYNx99McJjS+QWJHUgIN6PWPz5lFJT3ByEIP9g6eSHh9S4yK6+FhWl2sDqu04XDc+2nRCLte/79g1A35wO5WSOskY16KDM+IqT5TGUdo13u9bPDGOjXrosf5HfGA6slyNYYS7We6SVXObG7VPH6jnssMgypZn37sp/slQSqR0AKVBS7E3q5X8xSSjQUeAIpsn3/vHkZWKTAhr5oQ2qxR/2zHH0OiT6OobSiRagJM3UjStscE43d0+LopR4VBdnGpnsN2Jp0dHirfXqa07H7Pn+m/iAzNPrOIcXMzQh6HyXPR7mG8YD/pFGJBHXdDeQrgdPHi99jXjHrdBlKRUUNrDipn8+Xs7WFdvo9zikvh53ouLyY/TfKfGeJBBY6jj+BvmpT8Zz4hxeS+nRR24mQg8pKIChGiehPnEF5oOdVVAtU6h8PaqYxl1PidhUFAqBbTWUGho8mJWCKL9ePRykd7NojwuiZ09EGV7xHMgeOX8r4CWpSzy2kbbcVwZ29jZWq3UFUQ0xlgUtklCxyQBXE2guf5PnlFZhswPna3zIe5D45BCzUaVeQgnWa56vFkmEeeLGoQ2ICFd1+GpSaS+dx+2HzWZBt5uiVnAjlrmt0fiAIjuU8bdWjtklUNUMOK2wpPWXqKsHSRJ6hqlZFx08zGspxqind09LTEoeSUpwbvC1WmFS9el5tQUAU1kECZ7HuSwy50ABw898NgGq/DWBEIK3IVwHTL+OETtQUOS1zPU1q+jp0AB7GRkEhz9e6LX6UXns6SIwelMuvoyk4l0vLXGQHJ5vexyeboHufMWidP8hCqrOqDoRSKoN6XLRRZraOHSQ+wECndcktoMgC9j7J0TbTp2MFS9FworZza2wHg3/t6UUnXiXpOds0F/kGfFWY8KUEADozm5eN20CPvKY9w+Zoitvfou/PI5m4WTxtqSV3ghZDroR5qc11WOsawbF7VWsgoMCU+qa/7//1LUdMVb1utJw0Hgnw93UI7SYQreGrV61PnE2nrPhzbCPIu6nKDTyNNqcS0AZVUiuxxcvEkgi/YOWGZwSyQ19uCuDbOEmntV98ivubQngidjHVK1OarZk3q5NJ+GVwo0lVekcXhtFN+zn5NJn4sk0DL7aS+lWl72IaHghN2oWQhN4MjQtpZuUDaFsPzuwoFaIIO5c4znvxXyVbX5f4R/8xHbjlRB4pyYz98VbMDD0Al9FWUNjV5UoV9KG0BUr1+k7WLpSc5sCRd9so3NG2m4WHR3MbVJUcejMK7uJlZU4e5kAXjcn1XqmbboO5JAU15oaJ3jhQ91n+L/KJk4+H131Lu8QP6tlhmo34OAg9Rsvl/IAis4cQyvx4UroFHOSblYifQbshi1kTQSOXJ4NIet+5iwE3AO1zZCJ4JPuV3EY6IilmP16+oVzZtQjrbuMxr/ZX46E86WsAkm/uXHYMaq7WhPcYzDTbEIGQaCKb+7k/qkJ6bu3P3WtW/I2pEbCtthzR8sp/s6fe5IE5+wg3pnEvFF5M6JdzOal/XJITP3dyGFNO3NQorx+EGGsZJpB6n2ClH5ItRrMO1MJ9PWeD2MTX1ci7UVPUVwVsmgFqQHxnNKOyYBxDajYiagN4/UFpvdrortC94sLSR53T5inIYq5bNpMebqNJlQl1GtX4HwTOVqHPhLfhSKWA5V3+PrOpQcoUj28JSDIMQ+R43J3GjA/TzL3m0ti3/UWLQMPupxAvm+tiC+zwBTT1jhUGa1wC7Azgy4tG0aCZirMObXtTWivTS8uLo5MMeCzKEekSMwK7RzD5dOdKdxsQaWxzu23Hly6CNeQ/7HnaV2Va/nyOm7IxUMa12CCpqZGdrNN4pan7pFUyiMvsaX1PN86mTMRWkWyIeaZ8jLk/NnXpkbyMVrtJLWVbPLiHg4a3WnF12CD9Px2AKLM89FP5FqqFt/KBH6NNVPNvpOIr11zrVQ531c4gXt22WOVZsaIZH+b69YV31nSFfixvD//X8Rb4A+4ZDbRVb4KBbVG1xrIkErkM5rImNCag2ZYfLtDOHd8aUbmhdFCkItGNvuU6p9EQoVq1ZxkdnfjXqTw58zF+/jtsnESEl6gmpZCvh/ocmzlLUJBDeeAGzjrhZUkPQON0JaEVSKvI9kiTRJU9e60PEVJc8zNdNBf1mv8lRq1vccglf3iA9VJWsMh3OhbM6xdqCD1XIYzyoud9lgZu6jhm44bycM8Gm9Tb9qpaB/PInd9k3Ik58EtHhsrV9ng+XZ8BqF4XxAUTk4xL72nKOutcGKmt0mEBRDKzJRlTTON+gwIBXLyYTZwIHTab7USjvm2dy5KGOnOABHVSJ395kjc4rBqyaP7pIAAfSKaSdNx1TVeQi0OGLPBp7v8iU3tXfQEh0OHFmNIe2KrF9oBbBjXZ1JO9Mc6MZt1KxOv+11HsxeLMKn7Y0yPsvCiNp0cKX1xu9Z2lqyCn8rPYNsk5ojmv9htXR9owK2jIkUsvqA1ofC+0FXeo3PcUXc8vc6Ep5qGyOiyAbz3wMduE8vUGXzzJvlSA/+4tP6GxmCP9YmWrseyaEzzVES/nOTqVqVbeYp8DTER8IlNeNAUVGxfICfp7uarJQDBhk+bdYPJ8xtUsnFz2ANtNL5sqFMe9rnxhF0fvnud7aOkmpmeMItjivTMjygrWnJse1zIPDvb+hdzF5BIPaR3WNFrj0FMS14W7FtfGL7huTt/QS6UhIfN2yL5PzbIAQRaMwmIBwMQ7mGebRCR161KB/gD8LEnKbxYFOOTPDr0URMoZ6gIICPcJl4csyGkSAaca2B+PNc6Hi1IMGO+JRuLqeJ9Vd3WlAAYxbMccxejE5KhbX+6praU6HFyrSgaGJlrZH69zEdWavreJj87iUvZA4DUZ3x5EAr8qeVruKusXIP0lWylj0e5a9esmlvfohYGeZoWaCtDQ3TNYHqB70YmV3Xwp47vSqdDCuazDJJ7oomwHmxaACKSyHRadQR8GqgBJEOxdtY4MA03ZGVJL8/935MLKZIYZEbVrD0KPjHYEFVT8kZIQV3wXYACT7VJpW0B1RPF/35lRWJFUCBxsLqsuYfjL9al2cFzENFnFObhKz8tZGXktTlHbci6S64f/+mQETGy3MWQoD0e5/crQftCPpUh+3T3eROI7FTAyhHeu73BHtnc18d+hMhMBJkA1mOli7Ug3jeUlaiCQrLDobDzK9hXoL/Pkt8tUxcz+iL5j8rr7A+1X4/+36bJdmEDtmrPfxQVAskTikXGoahTkzq1LwvLsM43W4wXGZ8bb7ZnOjVI//VWbfwIFQeIdW6xs2YApOkfofegm7KjKIDxehZhN/hd+zXdNrmqcdABs0w05HQ5ESCyahJTKfXbE4xaUgmJEjxeIF4lubDINl2meMmBV/7KtVZQY/asKYBxh/efUherBh8YGtHGUoDZSrpzPdCgkpcuanHfnXiCvALTHpPNeKDxO41OiQz60ksT2qyaVhzfHbCtl5ptOILAKQguAwv+7kRT93dRfboXSb/Cz1/zK8BkEXKtHsXr4HPkQbqjxIxtw9c58+mSyse03GePc7f8CBy3Bxcf+rv6NTcb+/YFql6yd8CxFGZgwUFM8bNP5zAx9+wIIYsp55+QRz868WxgOYJiybrx91MHqD3UcYh0Hh9TZHLFeZSXFiej/lhMihBk3MUQO2NKCUzBaJnSpc4ce9V515Q3XEW0xBARXCdHYa6YzhoeY0XhECzb05wrdkMRbUxzvWyyh9KDRiprMXRbxcOm6LoCWlVr3aV/e5QPEUdvPtjXdpi2Pn8d/7xiHbvV63nL/W+M1b54L+JsDV3OIhau8rOxfYSMPLAf7Shvt3ynq4AnSHI2EqOjp3/XEVZ3pmGiydktK33C7N5UJIB3metVuKu+Ynncu2DcGew3ci8ZcMqRIERScWWcaZ2LBFd9aBT6tNxJVg6uFTSMuYTK4qd7Fhi7Y9xIPBQxTObGCNS3u5lpVzQcJUal0wTJoK/EGLmIdv6JiF5wG9OtUeOi5WuZUrF8n28NA9dJuCngEiiKghsGLZFLDQYywHFpRSzNt5Z2hUe/IiFl5AKvivbnHEZg810yKPPFVr98NzsAKJLTpRW3cLWHcMk71bV0EgBnbNTELzaOQ+PCzu6zkaK9IW+ybTLAA1en9iM2p1fGUAXOgFzgoc3bygDwXKuMe84Q3VWT2CwKe5enZh1Ciu6MdNsukVH1/xGlMivX8tZqp9vNouIdFGGeBdC7f1ZZrSBkviWZO+JjG6jDVLT8z7NQA/bqx2bl/mOFas3ntyOnHFHg5BAPDZNIaashheaNx62UAVEyAEjax5X4GTKmN+vbdpPoTgyHaMKewZ8FJa2+OSsdErLIZxM/HsnJ813x+tjA+eJtUOFq4Ra8pp5MjnRafpGFqKZ+h1UqNaFghbAOvVQJDQpP0kBFHyvWgNjedtgmh31ui/dODc4MSZ2o1GCjvhP+8DtdptbF3+WR3+cx/ba6rQQ5tuIzlwGFbk2MYZuUvHXvBVMRIYmr9pdKG7e+rAwX63z7ntkP6DbZsFdCYtru48VvdZdixwAPz0X2OvkD3XBJ3QkmE+ZdHVlKLfKQztg48McYVVHUAzgH1BIPgKM/Hi+S6Ml7Jztj0lr/ZpE2CHMrTKZ3AxKjMuO09drCyji9rSkmDhRZqLI9IaMcLusYCwg5uLzC9SEua1+UCsQON3Ey20lnjpno+7GOU1H4RLjR/d+eGLvUvh1wXcphJ5pmRg5iI2kITAIPso8q4EwNnbUjYt958hvL5Yr4Nl0Rhk95Xxv+iO73g3VD26UU7t0LGf5PFqwMmox1dZGaC5xSrXVvSWhK7y60MgIdLk8ebT3we4TrSk6KNUzmezVhN8V5/19EQ/t8akOPHjgcd74wGPWBtiLMuTeln+eqHf4Y7TFgYnN/tQow4hnO/3vshewCZ0FPpEnkUM5Snac9Rgl1Mw+mVcUth7817P8UNdY6qSbbSCcJJ8iydT9kSOO6l3EX7j8PCXskvf2dAmcqtIMe/XVDsZlk1ePmUQXjm/wDQT8jzUHEFC+Km6vpKpW70S4aDXwMVj0/R+L3Gcvq+u55VftZplSdiusnq9tYkwbfWgNwOkT/wp/Sdko8mO5/YIMt5HLpNJ+h9NrrznyYMXX5bIE+2XgSDfwrkiNJ2gtnLl1UYGi/jL1JVw5aIIKf/raJrFrFRU4vxVNHU5nRmisz0ptEPf9JI7czY4WVZxEUoP0DoLRigjpgeRO8A+ns4+W9ZUQ4bxslsrNkcjgW+MFd7b8pFBPEmrRRJgLWOG/XPIq7Dr8YfsTLeJJFJjHDFsobRx6Y5OCNtY+YADKZX85UH3wkXE6s0fkvPHjaS05Y5PdYaP7GUcEMVTc01d/8c5STsKoZ7tGViU3/rTSoQaxhWaVyrkC2XMZzWyc5D4i7SgyjMBsYFLNih1Q8G1X19x/O3+hE2UlyGadgzeKSwiBBvG+7VuffmGAN+3fSACcibB3Zki+WgmkMmyqTyUr7EJZCyWkcNTyqjzDf50XnisaNQpdqjEajaoOO3m+nL2ZE4oBPAde++mEZloWsTqVWqQUQtNBUE8RXOoj5QDoJNs6h6aQWtYsrBCUF+tyD3rnGHDWvXP9na7DTV/LOFIC2NQIkvSVBSZWlZ0rTGeEwbA2di9D013H38XZh+uXmCe2Hd5wXEN///xOg97zZLjfTzp0GevdkuoyGDYg5N7bclvh9aYRnqV9PaZ51t89Suq3QzSdNyH2LjmFVeAg6JR3vTbu8Ia73DM8SR17+y30StzIyhdhXRyXW7H+wcRHuYiukFCiBF8kQ0FiV9BjuFT8yuzPgp4plaAOxB13jtDyq0ex+bxsWwxr4UzTOQLuSd6KR1i9Z6ke5fKSmcU2fPEMlA6AelHZlkPQaRwEuitFXKR9Bh8TL6ga2A8qZXz1loFRInupIO6FPzX1JchfqhOsQXqiLnIcIiqRhTT2OwrKZL2aCvYXRhEscpKWSK4GmPcQ7JhpdLGNej3doOWhl7b7DR0CTNOvUCLpSM/ffZYou2oKWWnEo+caaMTWBigsd4hneB4pUOJxtcbsG9gQSGD449eR8ihbG6JAytA1Nj7pKJChVAwkiGfCSq20q7ixAxY4WdUdxHoEjweCie6JbU6nv+qRzDyy/sMzXsq2gTpqXpzZ/SdNdEs7MW3BKqseY/Q9TAyW/TpWvL+tzW7pspZ09bwSLHHX4Bs/X4z2iSn1qRi14aQFDY3NYfogokVVbVGKgKeZEJYhmerdUzHaYV2ZEGi9YOppwQb86MLe/5qW/A1gDg5eXXtM2kCe3DuFceyjRyx+mrOYjyQP4uFvEzj5eUzLbQKFnSp7JmLSk85+QvZ/gt5g8PK9lB7KqAHN5DVyot/2eVQ38cAXVMt9n7MqY2S/SowhQP/EAf6lUV6FIAHvZ9ql05LgBGYQ0FoEjoPCrF0DWxWtMcVgoIQRY7aYUMweHALbqSC4qc5w+OzjU8/8oDzV4qCxieikxtpsjaY0y+Pv/ccAe3OgrnM3r+NFnUoFbvPuZWLBF8FRrNx80eUmVp9dgvoSeysnPMZMN8ePzwFUf1HmD+q8wYf1iA3RnonX2mCKGAIDd7PL0cnTGZQZ5kagQLyrreRB56A0rNMojXlxOeGTP4lKl5MSkG6jIlXnoY0ov6shpDVG/3AOXxm5M0gbazYyFTsBk3AwqwpeA0tZgIM0OKDokythdqtyqMCYty5V5nYWwCPFSrqQQyRT2QY7fYLv3WolW6lhm5uc1JG9xJlxZ6+/LeIrVBSe/GR2Bu5gPqqWEJbd1kTKp9llfL+U8aX55GEd11dYb4jkJO058niRTmY0cU7jL8WwsU96NeISR6G7QPeft1ncHA2XO6o9OtIH4luiVxL8wf8AMk+8Dsn1r6NwiKA++VXT/w6Bebzxw4vEuucRnPCzQ8GyOhyvAKIr0OEcunJr/ZEKQ6UvJfLlJSpZC8DLngkcCFiwLaXLUdzbbs9hgxRfOXNRB4kxJMC2NKmBobhg4yL1V/vjDDP6MaNr+0ldi5e+7QuixeXz4vvIKnE3jxfv70D43tY2vrakuzp+c52SP8LBp3d52dTcfyiJyWFWypWVxKteK4x+zgzcMhy4pwUSKQYl+vY4hNJwcma6RxwpC1N+2F54skqT64tAqzdM4LF6dO4vmEP9LOYd8fXq0Hw1EFTfY1wb14xbb0ndkt8oWzq0x4XRRaHH7bffRp3c/Tg7JmqVUilPlBqzeQ/92vG6k1tUuOnIu4GKWFPjEz+NcDYLDsEQ3WBEx6IjN8SFE85AEHKhvbTftXpaEi6Ta8+CPxERbjDB1Ty+qoTfNjLZsI084HISfdGrWLuaghC++8R0xz2VR9yTpp29eDrD30jV+v4EFnJT5P0KyylevCNuI/Z992jcbHXY3qgym3nSXPgxDyR7BHcxPqhlrNU0qAEA0N1hOtvzeQb+HZXfAIO4R0thXoWOmG5XHGMLCpV1VTDMKBeNu4cWY4gr//jFZP1EP9Vsj5wqygFLapRd8J5SpzbHbU45knEsb6ReHWGBubCxPEbDurxlCm0BwM/oj9J0rrPXhaJz/ve3wN3agOIiultnKbXpf1Vkzunj2H7HS5GdlrdO3lcuwqudhx1oUstvaEKeX+qok5/VbH8UF6xdxs4ktdIiR8J+M4rexYvjn9QypOyNhqGsSJoRXFcPvn0G9lTnkjugKfGqrrM2Ww1y2Vm9HAT/o1L9WeCMgOzgIPhrmB/LLpHyGBYM2LuVxEipTiG/tb9IFecKjDhpVP0ApeXDUOPqXT0uLaGSaGbbWqHLrG0CFOYpVd2Jm9tCKmWdlLlkhOZ8ce7YwxtM95SrWkmFIo5bO87MTcxuY1EzY4vM5eksuRg+DOlVfh8+c2wcnxIKuL9yHp4Hf4X+Rw0bWSYKw1kSPE+EdXOSazeAbO7ATdDLHId3CExn+7GwKFv4yiE1SBThqjnjH7nBB9/nq6sLQIiK1AKy4X593ubsjQgWqzNHCAfIDHlpN+0mfVZkXBl+duVKchADEy+xQyoIfqhkDpCVvrFbLQP1G3ZhDTZFvBs/Gm2uwYZIPWh8DD4ETjMKmLWtvyHIrXDUPAKpz6e0J+4pz7nkBJzWqCVDjZsaEWUee9DMl5umzTS1crAmHz5IijCq49Prdo7AQAa4GTwagGXfn4l59gapcm1K+aE+3Ql4LsLN2AsNLVvvxSTuQFQGNJ64ZHl/AJD0fIahqXfovnc3cAAB2yHYfQzo0OnlYWCSaAAyEqpsSc629vU1I0GFXE2oCzf+PKKT2bjKHgSr67T6BXD2N6mKWDbM1za1MviXUyWu4pNl2qfB8xKAZnNifM35ABuEd5iLAgAAA="
    },
    {
      "id": "CH_901",
      "name": "CH-901 / FH-901 Tube-Launched Tactical Loitering Munition (OPAA)",
      "short_name": "CH-901 Loiter Drone",
      "faction": "OPFOR",
      "role_group": "RECON_UAS",
      "role_badge": "OPAA CAB Multi-Tube EO/IR Top-Attack Loitering Swarm · 15 km",
      "mobility_class": "AIR_UAS",
      "traction": "Air / CSK-181 Pod",
      "vismod_surrogate": "11th ACR Lancet / FPV Loitering Strike Surrogate",
      "crew_count": 0,
      "dismount_count": 0,
      "combat_weight_t": 0.009,
      "max_road_speed_kmh": 150.0,
      "max_offroad_speed_kmh": 120.0,
      "max_slope_deg": 0.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 0.0,
      "thermal_signature": "VERY_LOW_ELECTRIC",
      "armor_class": "Man-Portable / Vehicle-Pod Composite Tube Drone",
      "primary_weapon": "3.5 kg Shaped-Charge HEAT / Fragmentation Warhead + EO/IR Gimbal (15 km)",
      "df_eff_range_m": 15000.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 15000.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 15000.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "24–48 Canisters per CAB (CSK-181 12/48-Cell Pods & Backpack)",
      "mission": "Precision Hunting of Open-Top M1301 ISVs, Mortar Pits, TOWs & Ridge OPs",
      "capability_detail": "Mounted in 12-to-48-cell ripple launchers on CSK-181 4×4 trucks or carried in infantry tubes: electric CH-901s loiter quietly for 60–120 min up to 15 km forward, diving onto unarmored 81st M1301 ISVs, M120 mortars, and exposed Javelin teams.",
      "effects_detail": "Near-silent electric terminal dive at 150 km/h; fragmentation mode is catastrophic against open-frame M1301 ISVs parked without overhead nets.",
      "vulnerability": "C-UAS RF datalink jamming, overhead multi-spectral camo nets stretched across narrow wadi rocks, and disciplined 2.5 km ISV dismount separation.",
      "standoff": {
        "threat_m": 15000.0,
        "max_threat_m": 15000.0,
        "badge": "ISV TOP-THREAT · 15.0 KM",
        "tone": "purple",
        "advice": "Top Day-1 killer of unadapted M1301 ISV units: NEVER leave parked ISVs uncovered in open washes—tuck empty ISVs under steep rock shadows + thermal nets 2.5 km behind dismounts."
      },
      "serial_refs": [
        {
          "id": "S02",
          "short": "62 REC UAS"
        },
        {
          "id": "S04",
          "short": "62 CSOP"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "ASN_209",
      "name": "ASN-209 Medium-Endurance Brigade ISR & Target-Cueing UAS (OPAA)",
      "short_name": "ASN-209 ISR UAS",
      "faction": "OPFOR",
      "role_group": "RECON_UAS",
      "role_badge": "OPAA CA-BDE 10-Hour EO/IR, Laser & Comms-Relay UAS · 50 km",
      "mobility_class": "AIR_UAS",
      "traction": "Air / Catapult Truck",
      "vismod_surrogate": "Orlan-10 / Group-3 ISR Drone (11th ACR)",
      "crew_count": 0,
      "dismount_count": 0,
      "combat_weight_t": 0.32,
      "max_road_speed_kmh": 180.0,
      "max_offroad_speed_kmh": 140.0,
      "max_slope_deg": 0.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 0.0,
      "thermal_signature": "LOW_PISTON_DRONE",
      "armor_class": "Twin-Boom Composite Pusher Airframe",
      "primary_weapon": "Day/Thermal EO/IR Turret + GP155 Laser Designator + Airborne VHF/SIGINT Payload",
      "df_eff_range_m": 0.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 50000.0,
      "ew_range_m": 25000.0,
      "combat_power_per_btg": "4–6 Airframes per CA-BDE Recon BN",
      "mission": "Persistent Deep Reconnaissance, GP155/PHL-16 Cueing & Beyond-Ridge Comms Relay",
      "capability_detail": "Sensor backbone of the OPAA Reconnaissance-Strike Complex: orbits 1,500–3,000 m AGL for 10 hours spotting ISV dust plumes, relaying VHF DF to INEW jammers, and lasing targets for PCL-181 GP155 precision 155mm rounds (<3 min sensor-to-shooter).",
      "effects_detail": "Spotting an ASN-209 overhead means PCL-181 / PHL-11 / CH-901 fires arrive within 120–180 seconds!",
      "vulnerability": "Audible 2-stroke piston engine + continuous C-band video downlink DF'd by MICO SIGINT to locate & strike its ground control truck.",
      "standoff": {
        "threat_m": 50000.0,
        "max_threat_m": 50000.0,
        "badge": "CUES 155MM IN <3 MIN · 50 KM",
        "tone": "purple",
        "advice": "If ASN-209 orbits overhead, assume you are observed and targeted for PCL-181/PHL-11 within 3 min: freeze under thermal mask or displace immediately, and DF its GCS downlink."
      },
      "serial_refs": [
        {
          "id": "S02",
          "short": "62 REC Ctr"
        },
        {
          "id": "S20",
          "short": "62 INEW/UAS"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "OPAA_EW_C4",
      "name": "OPAA Integrated Network-Electronic Warfare (INEW) Jammer Complex",
      "short_name": "OPAA INEW Jammer",
      "faction": "OPFOR",
      "role_group": "C2_EW_RADAR",
      "role_badge": "OPAA CA-BDE VHF/UHF/SATCOM/GNSS Jammer & SIGINT DF · 30 km",
      "mobility_class": "WHEELED_APC",
      "traction": "Wheeled 6×6 / 8×8",
      "vismod_surrogate": "R-330Zh Zhitel / Borisoglebsk-2 / Leer-3 Surrogate (11th ACR)",
      "crew_count": 4,
      "dismount_count": 0,
      "combat_weight_t": 19.5,
      "max_road_speed_kmh": 85.0,
      "max_offroad_speed_kmh": 32.0,
      "max_slope_deg": 18.0,
      "turn_r_m": 11.5,
      "dwell_limber_s": 120.0,
      "thermal_signature": "HIGH_GENERATOR_RF",
      "armor_class": "Light Armored 6×6 / 8×8 C4ISR Shelter (7.62mm/Splinter)",
      "primary_weapon": "Automated VHF/UHF Frequency-Hopping Jammer + GNSS/UAS Spoofer + Precision DF (30 km)",
      "df_eff_range_m": 0.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 35000.0,
      "ew_range_m": 30000.0,
      "combat_power_per_btg": "1 INEW Co (6–8 Shelters) per CA-BDE Ops Spt BN",
      "mission": "Information Dominance: C2 Paralysis, sUAS Link Denial & SIGINT Fire-Cueing",
      "capability_detail": "Doctrinal spearhead of OPAA Systems Confrontation ('seize electromagnetic dominance first'): triangulates 81st FM/VHF voice bursts >3s to cue PHL-11/PCL-181 strikes while jamming GPS and Group 1–2 sUAS control links across 25–30 km.",
      "effects_detail": "Degrades unmasked FM voice, commercial GNSS navigation, and unhardened sUAS video links down-corridor when sited on elevated benches.",
      "vulnerability": "Requires clear RF line-of-sight and radiates massive kilowatt jamming energy—easy MICO TLS-BCT / ARL-E bearing fix for 2-146 FA 155mm destruction!",
      "standoff": {
        "threat_m": 30000.0,
        "max_threat_m": 30000.0,
        "badge": "INEW JAM / DF · 30.0 KM",
        "tone": "purple",
        "advice": "Keep FM transmissions <3s on low power with terrain ridge backing toward Red, navigate by MGRS terrain association when GNSS spoofs, and prioritize killing INEW shelters early."
      },
      "serial_refs": [
        {
          "id": "S20",
          "short": "62 INEW Det"
        },
        {
          "id": "S43",
          "short": "62-4 EW/AD"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "BL_904_RADAR",
      "name": "BL-904 / SLC-2 Phased-Array Counter-Battery Radar (OPAA)",
      "short_name": "BL-904 CB Radar",
      "faction": "OPFOR",
      "role_group": "C2_EW_RADAR",
      "role_badge": "OPAA CA-BDE Phased-Array Artillery Locating Radar · 35 km",
      "mobility_class": "WHEELED_APC",
      "traction": "Wheeled 6×6",
      "vismod_surrogate": "1L219M Zoopark-1M Counter-Battery Radar Vismod (11th ACR)",
      "crew_count": 4,
      "dismount_count": 0,
      "combat_weight_t": 20.0,
      "max_road_speed_kmh": 85.0,
      "max_offroad_speed_kmh": 30.0,
      "max_slope_deg": 16.0,
      "turn_r_m": 11.8,
      "dwell_limber_s": 90.0,
      "thermal_signature": "HIGH_RADAR_ACTIVE",
      "armor_class": "Armored 6×6 Cab + Exposed Planar Phased-Array Panel",
      "primary_weapon": "S/C-Band Solid-State Planar Phased-Array Weapon-Locating Radar (35 km)",
      "df_eff_range_m": 0.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 35000.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "2 Radars per CA-BDE Artillery / Ops Spt BN",
      "mission": "Rapid Point-of-Origin Acquisition Against 81st M120 Mortars & 2-146 FA M777A2",
      "capability_detail": "Backtracks 81st 120mm mortar bombs out to 18–22 km and 155mm M777A2 projectiles out to 35 km while still ascending, transmitting digital grid coordinates directly to PCL-181 / PHL-11 fire-control computers in <15 seconds.",
      "effects_detail": "Enables OPAA counter-battery salvos to land on static Blue mortar/howitzer firing points inside 90–120 seconds.",
      "vulnerability": "Distinctive S/C-band pulsed emitter immediately flagged by ELINT; unarmored planar array disabled by a single 155mm HE-VT airburst.",
      "standoff": {
        "threat_m": 35000.0,
        "max_threat_m": 35000.0,
        "badge": "COUNTERFIRE RADAR · 35 KM",
        "tone": "purple",
        "advice": "Enforce strict shoot-and-scoot on all 81st M120 Weapons Co mortars (<75s) and 2-146 FA M777A2s; hunt BL-904 first before sustained breach prep fires."
      },
      "serial_refs": [
        {
          "id": "S18",
          "short": "62 BL-904 CBR"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    },
    {
      "id": "GSL_130",
      "name": "GSL-130 Heavy Armored Mine-Clearing Assault Breacher (OPAA)",
      "short_name": "GSL-130 Breacher",
      "faction": "OPFOR",
      "role_group": "ENGINEER",
      "role_badge": "OPAA Heavy Tracked Mine-Plow & Rocket Line-Charge Breacher",
      "mobility_class": "TRACKED_HEAVY_ARMOR",
      "traction": "Tracked",
      "vismod_surrogate": "IMR-3M / M1150 ABV Assault Breacher Vismod (11th ACR)",
      "crew_count": 2,
      "dismount_count": 0,
      "combat_weight_t": 44.0,
      "max_road_speed_kmh": 65.0,
      "max_offroad_speed_kmh": 38.0,
      "max_slope_deg": 25.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 0.0,
      "thermal_signature": "HIGH_TRACKED",
      "armor_class": "Type 96 MBT Hull Armor + ERA + Full-Width Track-Width Mine Plow",
      "primary_weapon": "Dual Rocket-Propelled Explosive Line Charges (120m × 6m Lane) + Full-Width Plow + 12.7mm RWS",
      "df_eff_range_m": 1500.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 2000.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "6 per CA-BDE Combat Engineer Co",
      "mission": "In-Stride Mechanical & Explosive Breaching of FASCAM / AT Belts in Defile Throats",
      "capability_detail": "Spearheads Heavy/Assault CAB breaches through Alpha, Bravo, Barium, and Granite pass FASCAM belts: fires dual rocket-propelled line charges to clear a 100–120m lane in <3 minutes, then proofs with its full-width V-plow.",
      "effects_detail": "Unlocks stalled 40-vehicle CAB columns unless killed BEFORE firing its line charges at the obstacle edge.",
      "vulnerability": "Top-priority 81st MBCT HPT #1 at every pass Engagement Area: exposed deck line-charge tubs detonate catastrophically under Javelin top-attack or 155mm precision fire.",
      "standoff": {
        "threat_m": 1500.0,
        "max_threat_m": 1500.0,
        "badge": "#1 BREACH HPT · 1.5 KM",
        "tone": "amber",
        "advice": "Designate GSL-130 as Priority #1 Javelin/TOW-2B target at every pass obstacle belt: killing the 2 lead breachers traps the entire OPAA CAB inside 2-146 FA 155mm kill sacks!"
      },
      "serial_refs": [
        {
          "id": "S09",
          "short": "62 Engr/Breach"
        },
        {
          "id": "S43",
          "short": "62-4 Engr"
        }
      ],
      "image_uri": "data:image/webp;base64,UklGRtQfAABXRUJQVlA4IMgfAAAQowCdASoVAeQAPp1Cm0klpCYiK3OtIMATiWVtUHRVu1MDcOjskPDe29+n7kneGYlGcDtkNhhu15r4Z5BeCfz31IMTP+F4QW0+ZTar67S1adm8LkxADkUu/af8pgZYrMXMEKkGNrNtHP6wTW/PXgl5ls+Wqm4WhcrgFvN83qoStgYNfC0MODbyqDIw/e/B1he2Oaght/so0g0wY+QAXDh7RCWBNWxLv7+WfBAisJO4hSJjEq5VZnfehNVdAu0FW4s+NKNmkN6CYIrQEp3dWi0ObZv1tDYMsduIXJrFf1qQAOyA53afhXyglCqRR4n0xTr5JK8tc5/Qbbh9cAAjKMoQdxcZYamPBe18FUzC7t3hKEc+mAzeGeppSlHzTA/2MQFBUftH5T96U7eUs3Sf0SbXyHumw1LBm5R9jtPU0pN+ZoFUf3XNSHFa99f7FOp5LOBL65e3TNIv47uuZlcxGEVZHHi+vG6xZ1vzvj4POf/7uYOWOWcrIydLpgdCuof+OGlNsiJbJ8A5bBpRjKZbyTsk77xUXbgJiK9aNiBCBWvF6PsQCd/mJ+KSB6xnTQByQFVvtOIJHslpWmrfSv9LLCJuASXhaKC9I7zQc8Vzst8DUy+wCpc9TSmWl6R+4JjIWkuXha1DnjgQcY49rebXj42bvBjJmIaFyUONj/HWgNzHGk1rPQplTs8FF1nOWIxFPEpkOsYhMGSBoS7LcXB4+vzsNvBenA0D5EwrNdYxVx7xgVvozBUba2/pnLbbB7z8lJ2QeFo9OZ/ciAZxyYD1EEI/R6PLImVgjLx6OLtiZDgf0/l5HmVgBwKPYo4vtMIuEogaAiwfi/CFDnzGdliT5l/9JfuiHpdVjR3OOcQFr47qTXYGlQDB5YuemDMaMUIDJLWjjiF96gVzP4iDwtVRuCwbhjE0nKcGPKY4PO54nvsO/SLDDzlMEnpD6OBPSrXxwOjyXxh7TNeybHIBi1sa0b1Lwzmyic7jHftruq6b9r37MiHxSUhzbsWGsytBK0feE+KUSrwoFW54LfFIe+e+5x2vBwW8b/bm/pAJ4nnaAGPq5O+Sfx3YTv/vqjE889NIJXFO7cl0MQF7CaAmPrGLDHy5jwo7rFbs8Zsiq3OGjPWGzEUu9gSNq7cnzlvK5MtBg04ZWPdw9prl2VQNSI+/QXZqcsN6g7QtXIqTSc/RZsPIl6k0Z6nmMV0WFMLK1TxYuy5/l7xSuoTNdmz+D5ArBzK2fys2Wj0xohw+uAD3jQL+Od9J8ZXIE8qgrNdR5TYoz89f1IrKsaJ5QFvGHrr4mUxnnuNgQKYVkYWBLjLxCnta/kkI4bEZuD83MVOmPtHv3mvlcypM93VrV9huHwSEZRGo9JooM4LMegpUfTK0/eJJWO83e0xFLMREiWMf+GLZt4a3l79Yro6qQVnyj6HWNdReNqo3aEvT9hMFlJKHHdVNPTCh+Lb808fruh9DIe+cLx0tCS1OoLFS/lU01W+SVXqIZ9NhEx7psPTumIVktUNUvTonIKyBuQxJxq04ubrQi8ZQKW4FZu2MoXm6PDdUDXlTdA7X+vgOKgkVNRzTnlykL7nS6MWWDb30mw6xmtxLbekCCgMpmN5jg9mRst++xQL02pDAcv2WsjG4xTGIQO55XY8K/AovYAdP/1W7H/GjG1UgfShOafjIMCJZa2/noIayWmvcUUwKY792XYdp5spvHIrxkQnGfWYhr6WI6YVqOy13OVIk2P4h8z3FnhXmlR0g8AD+/SpCOeJF0dX8uIiw2cpG1zJw7S9U0k8Llfds5W4/UucHXkuPN6urQeG/sb5h5W4B9j+jbluN4qNqZHVj+FOaFVi6QdSTaMVqu0tAQMWUcL6L4vwSljU5+tOlQkbgpUPUntU7EuKuAqogtwl4T5IPsAFAvFNZipTOslyDzBPKHY+aTPhy5VhGf0w9cgJlAYSXFa4mP973I3hK+J0DhDRiFTTQg7fMldIppRKF42u3MRbxT0FjhRm6FVZGo58djkccvi9E2fmtBVIEx+bVgQAl83bkQSgLIDN2jmE1o1FbNiDCBL3L4K2km+gB7JdzhdSTKnDzoeQNz9wJgxR4ip7TXaJKrb2qqrcwxtduZqUOr9VMbzIMMKxl7lKLM0sgePD3wAOrr0h8fdEDdCV+7hTrSeg8fWTkwz8OrNrWhRNPA7V/c7Zpyy2+N6ev8BSlAQlXokkflib4VkWajXo20+HpF0hwPK1zTS9ewXr8QegSzCWWKzslh0qOdM96G/bd+FNTlLQUCB6653i2EgldXeAyGu20YMxvn52cUvtjakM7O83cRUDe8+3NAS1j/I8Mf4xrEiCokdT6v9LOYl3XpUq5onl6dsT6wt4Gb2uydxFFxY0wuxSYE4LJVeZQziTlcRkbmgOhCVI6qQenVESCVllWvDJx4RvxRSSrDKJDc9Kl+giUbeojs8HNJYzqNBudFY55NQG6+Ldut4QKSui5QchVocceFyj98EoIYSMQ40AADCHAJfN2Q0seBJmMdPEPhAfH81O9BcoVIw/afXQtw+8M9m/qF+HSkRPKgHmiJfM6I+h9LE10KsiKxF5CCWtEUp8eqBzPM9Dq05IrGzWbhSxPP3NzCXZKntOyYjnMA6iCMj5Dtc6RPk68qou4EZxAJUee8hLcTMTr5VbwWRje2ufQEUkcCSDGPJoUKMTEVcxANby2E4hn0+vspdUQyUQ7E25HRdEyUDPZkNX4PmplZ9/zsoj/cvgwUKAfSR/YIwDyyis0REc7W6kJiryqVJmzHF2wCzbHAwTfKhkO+fCUe+cb0W7n0f8mQGdekHP7Te1HqcvL8Qkvak6J1sZrjly/lauQSCbQ1QQvL8Xc5gCtcYfx4GS3j8uToQ1hbfBd04oOv7qM5RfCNjBvnCGyffnB/7ZRa0lfiwy4DHtM9vApuyPsQtsiHSzfVqck54TX34n3CTrum35yd0blVyvj9aiwCW0L7VdQM36vWA7SlJDnY8I/4zV8mp49r/gP57JLTs+62pvDlfVFBlTezBZDFdOlnyf3oPum60+ZNOKOh5PE0Dc5/ClkhI6hN6cBXC/pN4JaLC6Th0nmkDKcL4y24WJHneXJum0ZIWJ5KIimgO0gJFTwyW+Z4tcwHMkfZbmVIZYCbuGS/wusBijZUX8/iMA8WMa4bxcHMAsP4SVfieNS1A1NqqEhO0qFgnpMV576mPNHFklQri+C1JA+dKIk2D8NArvOZwNoqN1OiANCUPEVeDsEox0P9wa+UXVeMNvhPcJxQxyUxv02Ebbzv22eaLVWJZiVydb4ZkXYyNVaP+Gdwy0g6RcyAIQm4HPHTkVAB5scd+Bj5yPXoohFyEyIk+jeAWSGSgPpuiuNiqlW4TYNacA6E2S7tZM5prpNAwLcD84AvHXXooEWafBARjuxFDaS54uw8+PTuPdgMJ9tRWr44ls+8k/QikLISfuJpOMM2wHeTDLTXciskuWJaYs4en69LCIXYtx0dVBJGKih05T7SVvbNFnevLjsio5vYkj+VKiCjImfA3zHPa9VnXhFDKF1IYoINsNbquwXFrb8kDgcTtv2FTA5UsNSxlxsK7QfiEXJ6pdbM8KtUHhSCqZVz+OG/ZW6kzXq3cFLmImnkWhroh68sE1eqX025HAqrBIDRk1n3W+T3/g7o2M7Osir4MV+RwaAsHvSWdQ49kGtovIfM+3WZkYcHT3AWqaq3686DyGS4lk/4G8gxqvLTM7woDyHkU1xocWcl7VLUn1HNZWWDzTSaxCm4IpVy1mu6gc7HXQH2tbXkauSBYHO3XfNUjq0mBVQkgWyGon1K5HdJ7rKqkxJox2P7P33JMrSICYFQDJXOySGuwr/Y0MXmWshlIOx/5O3Jwjkk22hvB4tqfu1gPLWksrVa2BlfnL4tsYuZlEMF68b8Q5e34Qvx/U4XkxjDhZtdxDa0VMtUhcLGGIqKmRbemjVtMjYY8y1uMlPH8x8hS3SjS3i0bGBYHIPJ33/7xJ4Ea9Y3s6hKcdc5t2RWOiLmzYBq42yazx03WUdn4zn07+hwtlMNheaaWKXgoJ/6Snr7t8Q7q8WeHkB80NJhEF35y7wki5k6l/Rwtd5//pUhEf2/K6GpkpL7+Mgzb3m49LdHpmPUXf5ahOmBXhrJDqlP5pwla42HnfwdwORbWvofhZZ53A+J55WibqMV+4dwPMswb8KppFeRgy8xyuErtzfjI27QmyDSbfHmkCgZaPHE+SXSVprl6HWt3bT30OYtt985KHoubzybwp3v5n6PJopTsZSZfAC3s8jimZnMtAIiP5BGgIWGt2ECq+VY47gBOOK4a6ol0XvcrOD4DndJN6RlASN4ddbwP/pPg4yLFUEbagiP7yue2bsZv5/HN3Mm7TT1/g+TyjVXeiqtuJd+pqt8MctY5//P6rkaeVSm9D0LWwlnliP6GyRbdpJTrge+54tXfl6EhvEH8UB9d+FaN93oEDxxSW1J7c1/zGkse9jRLCyS7NnXUkQJMSOrFZi/0k1b2c+7Fm0bI6VyEWlY2zbimQnY81uNryoJ7Xv6u2q/3++1vnnhE/ib5kKKGnM8FkLwkni0u9eimFQ6YF1URtAO10Ge+SCfPHamfdRD8T20qvBAAhDcLqR5AQphogUdiVWIe0lJ6HUWn0gYLuoCqhqC7+BU3M5opJrq+dnmxf/GI2ZYznjpvY/FCMZRlG5pV6RYPD1bhNYfNED5NUD37d3dRvw9c7neDbFbnLlXHPo0DCRq0GfMRBV/NXrLhwOUhxUaaTlYkekPNrvVPDkjkqLxdqLNY3ir25gNjX5wHBeMQLAkUAQupoVPjSzBcz+eq4AgkZQRoBAZCJSW5RdJxEiI1Xrbw+E9SMNk/4oBCD1jhl5S3g1XBSNjalPKsHeMUbV/BEkEEEX9PMHmUD+oVvhJGYOvIpI09Udv9D4+LPSpVa5HKOteGk7xUsQiD2G5PJ8DwMd7t2nBLNXIQ3NO/x0Uvka6nX1zgE3wwIj9/B3DAqk9/azpkmYKInRP3e4QqL9/5liAGx4AuDmHc3Hdy3Wm2hh4p2fwI+ox2dmeXjx9e1VAGaEaFpfXNwbKSacojo3treMJHqR5odkudA9pQdZsey1FJ+tWqDEuCutB41vvsHPlcLCVbBwfWxUqn/m/ePC1lIGbRCpQGikJLt7RRZP0We2vXrSFsD9AoqMt6oA+XXfgdsotgGD9pQ3cQsVJ3CiEsFsa+iPFQ+7KdnSa5j3ssuWHd9WLqWgVs6WAslb1SAzZAyKSS+JuPLzn6+kkFMo45nSKNKUMkOkGR23oP8DLA592cWGuorN8KJB34J6g9wuejtyCuDJPtz3hkjBMc7aXr+felQooo2DVpxvAdu4uEHfFJM3W9hhWlhQg2SagTF47fpJehe96nB3gMYc81C5EuI6bhX9/rJXRPDV/hBaXLp/l3PPuw1giGRcQSMUKP9LACQCYYgEZwrursOcRIdD4sw73J7PrThURNS66JribJ6pNlgQqEnL8By01+W8BjknY6NTbKsh4df7h7vuMxfDdFhXBpaZeynTr9V2cPcfcxb0M646xn8THOt3FQF1MXgCxdn5ha9gx4tSTgGWUx5mnYQn871m/fsXVKPVqc6tnAff8vhp143clroN3P2sc1nYMrq7NoTUiTdUk4WQ2Ulu3uGlkFKbEpYCXnbeRRcfURScPQ0FbEwolT4pFHOAEwIg6pC7kcQbwPKGcBQ7eIE46ZYIS6L3VgKriSn50tQkcPnHgAva1aa+NCNXlgKhwDWDwdIDt0x4epoisVVF8QZErak50evCwm/27knVPFT4FwmLEw1hrQo8Sg0ByDvweSZZYop41fxFAT+5MAShwRr6aDlRKi1yFnb+LFDTV17Hb2VFvP/OoheQe1c+psHIQnNEJbY4gESzFcPOUHSAqG37UGGXgSnE7E1jJs50tsmEvlg32NcoaTJUMSx9fznkXb/YUZKd2o8cYbOrEZXrOHCFxPv3eqn7MqLR5chG2ze/zB3FHpmzXQF3LlV2HEMVOOcKNRUK1W9RDhw+W/HsZQvXeugWKSGaRuOjhYWOhHf4yt0r7Pk1wKdgEYRNOZQ2f3ylEyw6ICvGz+gpRF309atOEJp2BiaY7kWwx/9VB0QVvAqq1q21n/eKfWfCKy1NoSRg9K/p6aQ0qKcZQqLfcm6KpPYCo4hz2Evv9xv4HQSnZxJZ0D1nf8G/xcTWABXnMGHW1elXXJM9n7dx//rP3L2waHgKf8YYMOoKHdPtFEABia8bCLupzlUa+sHWp6A58Pbtf4VpQbE7zD+VoOp0zJ2Bqr35lnMTs/TEdR2x2BtpaencwS203PMt9g+fXh7xbcecALsCo7cHXAAmSb0/mgxjNoH1oX7vLv2yEEhKARKpMebFL9QvNSDYZyhDtQkicTwfOgDSoj2zgcywhn8BDlq9TBlQ3pF0++ontJoKiHi1wiv8h2LIFyW3c6h3R4uKBqw8oQRU/1TYt934typ3E/+94X+MXu3elAWyP32sVOCh5hGaBzBXo+O3MtZKLwqHE4Lai71zZTfr+dx9FUWfDs3Ge734BXjk+MvdpgXxbHS0x7889rl8H6fzDF9OMiTsCf6Kn/4jbleTZbC/QDJmrKf2SES9dgw1YyO1AZwwUxgzfqnEtVAU1coIGdoyrEZuSjMZALvQ0L0pDqUlZd5nt6P0zr630k3y2Yf0JtyjRPu9AQSWhcIWrW+w2H57JBLHxWwMjZKZr6aiT5eBsxrVrswgK8BtBa9xA/CKW2iV4WGM9SoNbLfhinxODqmYPVwk6c2wxKsaRHsqaqY3pvyzJg1jf8LlBCdCdgCq3c85O4JQ68Syrzf6gScuL516qWEw0CA6/OVYFTUQO3WrL1ecfk/Ebx0uLWco/zuZNQ2rxUbayCkufx4Qyc0J8PRxlwUTBB+Gxq46DzO242N7cfLLrJ6/aO0n4Ea1WQ0EHUejAAKCV88Kwe9QzqEV596vTUdKrpkgap3JSdPgaNYmLzxyYfvVaGcQNFQdzLEwyO+YjYYUMXafwnQWhWtRcYiBzL4pwUaCs2NfngHljKhB/e7/DoiwERnfFLZ8qizLzIxf7JN+B/b9fXmXJRwpYxKbMbTkI7oKsGWKWDA4wrUiaUni07x7BNLEw1N1B5QNRN8Yt7pveUg37QFQ0QQSu/A52vQhgJQ8PZI3qTi3f5tkDT8Z1CCwnkQj/GmoovAx25pp6XgoHEzL/xnnAt9R8f8a2aMvkXT8vLm9D/0y1oBrT6K9xb3gPwQuPbiztQokdoQjvMYBqJdXyQeqN34rT6uTytZaCfYr8WxcTIFMNoTNTlwj8UzDVnTkjcQiC0WHaZZx0/FJ2spo/psQ0MluNWuycGKz00l0BtYqBNrYrZBiQIXHjPqc60aUHdSjGQbVHxk2ZZYCZ0YaawXCevcZUJ6cTYf627LcuHsaJFfoCY7UqtURSiO3kKxS5VdsM/Vr5VZD/cP+FAWeitINZ/ef79dQdXG5MTB/x7ARoIf7nG6tAZvb3SO61YMHJu2HIg0BuHgNiM2NsgZ2mkFgUEKRvd8j1Hifjs6snWqoZYKuNVV86YGjh1+CY/yfmzsbSxfKzY8E9q8aeBOje9qLaLu+OiLQQEoOeYQG+Lu30BB/RWrBDQncsFNi8Zv9hQgu5XD7YgU8v3vUHWW2jF1r7L/IZCCkX8g4cMcreBgg0mKv3BjTqrTSzWCiRyckdFcgDgVcghLFye0o1PKF+qUPkOAsrRASDG0r027nm31v6iVPDfMQFTo/Jx27MDhq6MB49eLlrEWkzxAFEuvqt4tDG4+leivg7vvZ/dFrlNUkKpyOdJ4Ms+YkNeggX/rdiGXHvosVBffMXj+Wl5ose3Nl88wXBGWGhfX+SBVWZ4mvo6kmEuXCma9NmJRPvrk/5QeP6lz573jYi8eSGw0WPU3Fs15bOPcUCdR+JdDHKgUS6mRySKjGoBwPBySeOi1O3T6H1nTwGLDvYxSMFyh6h2isABKH2g3ELwvI/EcfHhDYblpQ2PpFgNv76ipZU3f6jBz1Wnwjm5/3NAPEB7CmyUdovnFJhVL+kE/4sYgeiYubJY41Z2QOJJGaQ1daIX/xj4IRx2MUfr02bqXCnlbY5SOxoiwZTZrV+xr8wYbBBWcRJOE+wf1SEuvefM65xGACRmCf0+b3/EvmNy9+ywi8WRxCz14ZWr6nJ4HLjWqVbG+ha8y1qpHb+zCg06+muwltDyPlutc4/Jgka9z8A2WJCaAFUsTmXoB+PfAY+S27iJGbn4+s3D/II1+TIHO6SD3fWcU9BZ3vBz3W7Jfyd6ZI80pyE/1FODSwThwbO0S2X8YIknJJl3jqHcOlcpYEeWhm18cn5O8l3MNBwCj1GaIGN6owc1o0UpMLAtnHe1OWS+l8dKSjhhXEWFgWpT/aIshQtBLb7acIKWzHlrRBdzyD4LHVoDtennIMqBCyKRlOVvgctKhcmS75Ttu5p0g84BZhY3i52KcuoEELAiqAveRlbl4zr9ywV4hHSyMD3bghMd6wfg+ciDkhy5b0iW5ay8GzvSCmUS4WqSTWAeV2uPaaRqr+VCZN1fjRX/t/Nc/TnjALckLZyNCNNo1ijA53Rzy1YzsDw6yf76tYgecbV90q1LuokUEkgRoIIQ3omeaZ36XVfS3Q7qsb4tu5kDXasXCDf87m4ruGW2oFqy8ypaRa/tC4DOALtGqnkPLyr/YTpu6PpCPA/5Zb/fraUxqjwJbenI4uLgFSHvHypEVO37HAMxDHgkNPt//Y67JqWtC1xb3Fd+kJMt/0M5+cbCXtlbD2ZmffUuJRBYPhe4t/KDJH0O0E1+mOcXdCqqG3WK5tpFvbAPGPNljnqEpQFpwY1HaSo+cbQTWdQhcuY7RvzG4VEGRLcTTaGyVVPOBCmGgysSusJOOEHh9O4X1mJVCVXzrBtQ2HDA0zIs0hBcDB0s1tKRbJuSuHH6hMsjSjCAfPmCmHCo2p9154nLUPVGBF8YDWORV8aqVYbaPq2IT1R73xTPZ6BL6oUakdmfNBmdn/uxKphsrNeCsdp9BU95oGZSNiOttNE13i6yz22wp+ArGXxuoq+JwaK556FcrtVSfawXVQHVG433xIb9BKpCf6qL1BOiuL0vz2w8edXZfBTSa6cYiISvylNx9euZIENC63p2m1ieBSqsIRVRCOjlldLsEC/0PsKiekQDhNMLoUWdw4pRm4W9YpRhXczfWow2XqJ4A6uA4fiPY/S08fEI6whs1Gv2+EVPuacJ9DLCdvDIBUiyIcF0KVws3jZSVrx0CLkSt6MbMv9yC9aPT1fStFZiTHBzO0fRzVgp551HZi50mMqY28CpJiti/s0z8e/+/l+eLs/n0QFetR5ne3JTFIp9bXh3/lMQXSDK/nKkkVNkgV7bwjIUUH8PTP/6lMFIofZjUmZgra7MPSCJTyEx7C7P2I54lPCa0bQdC2jovlg1p9MjJum3wGYKdbrlUA394ojgby+xa7pJaDwLgO71XVlDFn6jLdOZ7VzJd63BBM3fZ9rcErwo9yFCI6LviBoXN2qs0F0/kUoYDrS2aZWPXsNC4qagLlv9l3hyhQWBqPsflk45x/TQ0lPnlx+biLkXBdC999AUWGJy6z/otQ7FwoGkshWoDl9zahR3RdMYL4S4wUkMZTDEobBaZo1UzshhOcMmeij8H8/7z7No/lE8vNSQ6UJKhvYToPjfVy7N/AsRt8ZU1yXNRtoP2YkCOZx8+ZjKywmBl8AMQLqhWCHI60xveuA8e5QlO5iGJYQSSzCrHpaZ4KqpjRiB3xWriB9WEpZfQ1k8+icRCWlFaxO0uSuQIt6HqDelUX7vSyBY3C/h+vRUqRk4Cg5FkXIjZm+yaDB4AVsSUfT9fdA1P4fynfe8SpoItytsAz9h7JJJSqPpwHdDJjAsCxV/7BoQc+jxywShPRhvhfBUxbdMbx5GLJmaZjS1IBelpk6W4k/DCKwRIiGPgpTtoF48waxKPp13f8v/GubTw41bls/7krFAErQd5N0Ygn8ry9LzaczFZJ9SON+AkwzpUwQsfQNY4kiadzeeMjgWnRnjGe46PIPcsdMtbDYPbAiaIhCn78Sn+KdH3F3N5FbtEmS+I6gVKF5v3mBMXYT767PnhY8TGltT72PIFdpJEsfnxfYXdicLbeKjRVIqiEVRmlTvWAgvFc0HMhdB8t00X/bvyE8a2LQ7adt1ElbwSL6YAqu8koD/uQcGT8hC5KMtJ+G2+PXXTeSDnuteAzMdZwXV/IMnBU+WsKYUwJGvILPg4/7BIb7UJOoFlk8tR+FSdRY/XTIdtzuw7ta3ZRJWXdYlTmaPmXiet1eM4KnClAmudJkDerYAKSVPFEuMGLzq1De5XAwrdOtVd1m1TkHmkr/qpGTWx8qm8u8V3E9pxN5vZCKn+Gvgqe21sMoQJqRe4jjfX9Edq+G5nG5AlevyKYGxxpQejGGVmCAUUgs3U8ZbPEtC/4AGRKoVAngoHKbOHupZ68XaghftdLDZqtEAg5h1E5bomAzccPQBRiwxpNoVEAciw6mq7zcnh+rTIfvYNRJCbFEe5xxv12ts6Dg7gABLVTm96ObONq//o6WeEKGFjO1M98ZN3EjHFuVU6otK6nJYt/J+2R4kRUegvYKrfrppFvBexvCRvg111pQL/dZ43qVF6ENtsImmNRf44APAPSwqrJ+sgalwZqWABVMPopH5+XTm+I9PdmS+w8IQ7e0m9GPKjoT+UhEGO0ThUvTFq9IrAKTfcQEIX146Bcbl/dvEtMYvUSAgNXBpCF5ePmAr7aMOAhnV33iLOQZdxwJfPClRM37lcdtwYcyaLK8/GFTMHNrGURLhyobQAAAAA="
    },
    {
      "id": "GBL_130_MINELAYER",
      "name": "GBL-130 Tracked Rapid Scatterable Mine-Laying System (OPAA)",
      "short_name": "GBL-130 Minelayer",
      "faction": "OPFOR",
      "role_group": "ENGINEER",
      "role_badge": "OPAA Mechanized Scatterable AT/AP Mine Dispenser",
      "mobility_class": "TRACKED_IFV",
      "traction": "Tracked",
      "vismod_surrogate": "UMZ / GMZ-3 Mechanized Minelayer Vismod (11th ACR)",
      "crew_count": 3,
      "dismount_count": 0,
      "combat_weight_t": 26.0,
      "max_road_speed_kmh": 65.0,
      "max_offroad_speed_kmh": 38.0,
      "max_slope_deg": 26.0,
      "turn_r_m": 0.0,
      "dwell_limber_s": 0.0,
      "thermal_signature": "HIGH_TRACKED",
      "armor_class": "Light Tracked Armored Carrier (12.7mm/Splinter)",
      "primary_weapon": "4 × Modular Multi-Canister Scatterable AT/AP Mine Dispensers + 12.7mm HMG (1.5 km)",
      "df_eff_range_m": 1500.0,
      "atgm_range_m": 0.0,
      "if_max_range_m": 0.0,
      "ada_range_m": 0.0,
      "sensor_range_m": 1800.0,
      "ew_range_m": 0.0,
      "combat_power_per_btg": "4 per CA-BDE Combat Engineer Co",
      "mission": "Rapid Flank-Sealing Obstacle Belts & Defensive 50m Bait-Gap Kill-Sacks",
      "capability_detail": "Sows a 1,000 × 100 m mixed magnetic/seismic anti-tank and anti-personnel minefield in <8 minutes on the move to seal exposed CAB flanks or funnel attacking forces into pre-registered AFT-10 / ZTZ-99A kill sacks.",
      "effects_detail": "Instantly closes low-land wash bypasses to unarmored M1301 ISVs.",
      "vulnerability": "Exposed rear mine canisters detonate under .50 cal API, 40mm HEDP, Javelin, or 120mm/155mm HE; 81st dismount squads bypass valley mines cleanly via >20 deg rock shoulders.",
      "standoff": {
        "threat_m": 1500.0,
        "max_threat_m": 1500.0,
        "badge": "RAPID MINE BELT · <=26°",
        "tone": "amber",
        "advice": "Never push mounted M1301 ISVs through fresh GBL-130 valley dust strips: dismount 2.5 km early, bypass along >20 deg boulder benches, and destroy the overwatching ATGM teams from behind."
      },
      "serial_refs": [
        {
          "id": "S09",
          "short": "62 Minelayer"
        }
      ],
      "image_uri": "data:image/webp;base64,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"
    }
  ]
}) as unknown as Omit<
  OlvanaOpaaPack,
  'vehicles'
> & { opforVehicles: VehicleRecord[] };

function buildResolvedOlvanaPack(): OlvanaOpaaPack {
  const fromCatalog = (rawCatalog as unknown as { olvanaPack?: OlvanaOpaaPack })?.olvanaPack;
  if (fromCatalog && Array.isArray(fromCatalog.vehicles) && fromCatalog.vehicles.length > 0) {
    return fromCatalog;
  }
  const blueVehicles: VehicleRecord[] = (
    ((rawCatalog as unknown as { vehicles?: VehicleRecord[] })?.vehicles || []).filter(
      (v) => v.faction === 'BLUE'
    )
  ).map((v) => ({
    ...v,
    standoff: {
      ...v.standoff,
      advice: (v.standoff?.advice || '').replace(
        /BTR-80As?/g,
        'ZBL-08 8×8 IFVs (<=18°); watch for ZTQ-15 light tanks on <=32° spurs'
      ),
    },
  }));
  const { opforVehicles, ...rest } = FALLBACK_OLVANA_PACK_CORE;
  return {
    ...rest,
    vehicles: [...opforVehicles, ...blueVehicles],
  };
}

export const OLVANA_OPAA_PACK: OlvanaOpaaPack = buildResolvedOlvanaPack();

const OLVANA_TEXT_ALIAS_RULES: readonly [RegExp, string][] = [
  // Compound DGF -> OPAA WEG phrases first (prevents duplicate tokens)
  [/SA-22\s+Pantsir(?:-S1)?\s*\/\s*SA-15(?:\s+Tor)?/gi, 'HQ-17A / PGZ-09'],
  [/SA-22\s+Pantsir(?:-S1)?/gi, 'HQ-17A'],
  [/Pantsir(?:-S1)?/gi, 'HQ-17A'],
  [/SA-15\s*\/\s*SA-17/gi, 'HQ-17A / HQ-16'],
  [/SA-15\s*\/\s*22/gi, 'HQ-17A / PGZ-09'],
  [/SA-15(?:\s+Tor(?:-M2)?)?/gi, 'HQ-17A'],
  [/SA-17(?:\s+Buk(?:-M2)?)?/gi, 'HQ-16FE'],
  [/SA-22/gi, 'HQ-17A'],
  [/2S6M1?\s+Tunguska(?:-M)?|2S6M/gi, 'PGZ-09 35mm SPAAG'],
  [/ZSU-23-4(?:M4)?(?:\s+Shilka)?/gi, 'PGZ-09 35mm SPAAG'],
  [/SA-18(?:\s+Igla)?|SA-24(?:\s+Verba)?|Verba\s+MANPADS/gi, 'FN-6 MANPADS'],
  [/9S18M1|9S80(?:\s+Dog\s+Ear)?/gi, 'HQ-17A / HQ-16 Acquisition Radar'],
  [/2S19M1\s+Msta-S\s*\(152mm\s+SP\)/gi, 'PCL-181 / PLZ-05 (155mm SP)'],
  [/2S19(?:M1)?\s*\/\s*BM-21(?:\s+Grad)?/gi, 'PCL-181 / PHL-11'],
  [/2S19M1|2S19s?/gi, 'PCL-181 / PLZ-05'],
  [/2A65(?:\s+Msta-B)?/gi, 'PCL-181 155mm'],
  [/2B11(?:\s+120mm)?|2S12\s+Sani|2B16\s+Nona-K/gi, 'PLL-05 120mm'],
  [/152mm/gi, '155mm'],
  [/BM-21\s+Grad\s*\/\s*9A52(?:-4)?\s+Tornado-S/gi, 'PHL-11 / PHL-16'],
  [/BM-21(?:\s+Grad)?/gi, 'PHL-11 / PHL-16'],
  [/9A52(?:-4)?(?:\s+Tornado-S)?/gi, 'PHL-16'],
  [/9A51(?:\s+Prima)?/gi, 'PHL-11 / PHL-16'],
  [/\bGrad\b/g, 'PHL-11'],
  [/9M133\s+AT-14\s+Kornet|AT-14\s+Kornet/gi, 'AFT-10 / HJ-12'],
  [/AT-14s?/gi, 'AFT-10 / HJ-12'],
  [/\bKornets?\b/gi, 'AFT-10 / HJ-12'],
  [/BRM-3K(?:\s+Rys)?\s*\/\s*PRP-4M/gi, 'CSK-181 Recon / JRVG-1'],
  [/BRM-3K(?:\s+Rys)?|PRP-4M/gi, 'CSK-181 Recon / JRVG-1'],
  [/1RL133(?:-1)?\s+(?:Credo|Kredo)(?:-1E|-M1)?|PSNR-8/gi, 'OPAA GSR'],
  [/\bCredo(?:-1E|-M1)?\b/gi, 'OPAA GSR'],
  [/BRDM-2|Tigr-M/gi, 'CSK-181'],
  [/Orlan-10\s*\/\s*Leer-3/gi, 'ASN-209 / OPAA INEW'],
  [/Orlan-10|Forpost(?:-R)?/gi, 'ASN-209 / CH-901'],
  [/ZALA\s+T-16|Lancet/gi, 'CH-901'],
  [/R-330Zh\s+Zhitel|RB-341V\s+Leer-3|Borisoglebsk-2|RP-377L\s+Lorandit/gi, 'OPAA C4ISR/EW Jammer'],
  [/R-330Zh|Leer-3|Zhitel/gi, 'OPAA C4ISR/EW Jammer'],
  [/1L219M?\s+Zoopark-1M?|Zoopark(?:-1M?)?/gi, 'BL-904 Counter-Battery Radar'],
  [/BAT-2\s*\/\s*(?:GMZ-3|MDK-3)|GMZ-3\s*\/\s*(?:UMZ|TM-62M)/gi, 'GSL-130 Breacher / GBL-130 Minelayer'],
  [/BAT-2|IMR-3M|MDK-3|BTM-4M/gi, 'GSL-130 Breacher'],
  [/GMZ-3|UMZ|TM-62M|PTM-3/gi, 'GBL-130 Minelayer'],
  [/Mi-8(?:AMTSh)?\s*\/\s*Ka-52/gi, 'Z-20 / Z-10'],
  [/\bMi-8(?:AMTSh)?\b/gi, 'Z-20'],
  [/\b(?:Ka-52|Mi-24P?|Mi-35M)\b/gi, 'Z-10'],
  [/KamAZ(?:-5350)?/gi, 'SX2190'],
  [/1V13\s*\/\s*1V14|1V14|1V12M/gi, 'OPAA Digital FDC'],
  [/BTR-80As?|BTR-82As?|BTR-90/gi, 'ZBL-08'],
  [/BMP-3M|BMP-3|BMP-2/gi, 'ZBD-04A'],
  [/T-90M|T-90A|T-72B3|T-80B/gi, 'ZTZ-99A / ZTQ-15'],
  [/SHTORA_IR_AEROSOL|Shtora/gi, 'JD-3_LASER_IR_AEROSOL'],
  [/11th\s+ACR(?!\s*\(OPAA\s+Role\))/gi, '11th ACR (OPAA Role)'],
  [/\bBTGs\b/g, 'CABs'],
  [/\bBTG\b/g, 'CAB'],
  [/\bDTG\b/g, 'CA-BDE'],
  [/\b(?:21st|24th|111th|12th)\s+(?:MECH\s+APC\s+|MECH\s+IFV\s+|MTZD\s+|Tank\s+|TANK\s+)?CAB/gi, '62nd CA-BDE CAB'],
  [/\b(?:21st|24th)\b/g, '62nd CA-BDE'],
];

export function aliasTextForThreatActor(text: string, actor: ThreatActorId): string {
  if (!text || actor === 'DONOVIA') return text;
  let out = String(text);
  for (let i = 0; i < OLVANA_TEXT_ALIAS_RULES.length; i++) {
    const [rx, repl] = OLVANA_TEXT_ALIAS_RULES[i];
    out = out.replace(rx, repl);
  }
  return out;
}

export function aliasSerialForThreatActor(serial: SerialRecord, actor: ThreatActorId): SerialRecord {
  if (!serial || actor === 'DONOVIA') return serial;
  const ov = OLVANA_OPAA_PACK.serialAliases[serial.id];
  return {
    ...serial,
    name: ov?.name ?? aliasTextForThreatActor(serial.name, 'OLVANA'),
    short: ov?.short ?? (serial.short ? aliasTextForThreatActor(serial.short, 'OLVANA') : serial.short),
    bn_name: ov?.bn_name ?? aliasTextForThreatActor(serial.bn_name, 'OLVANA'),
    btg_name: ov?.btg_name ?? aliasTextForThreatActor(serial.btg_name, 'OLVANA'),
    veh_types_note: ov?.veh_types_note ?? aliasTextForThreatActor(serial.veh_types_note, 'OLVANA'),
    optics_label: aliasTextForThreatActor(serial.optics_label, 'OLVANA'),
    smoke_type: aliasTextForThreatActor(serial.smoke_type, 'OLVANA'),
    pir_cue: aliasTextForThreatActor(serial.pir_cue, 'OLVANA'),
  };
}
