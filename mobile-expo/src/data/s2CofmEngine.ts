import { File, Paths } from 'expo-file-system';
import { useEffect, useState } from 'react';
import { Platform } from 'react-native';

import { sampleCofmOfflineDem } from './s2CofmDemGrid';
import {
  getThreatActor,
  S2_CATALOG,
  setThreatActor,
  subscribeThreatActor,
  type ThreatActorId,
} from './s2Store';

// ============================================================================
// 1. CANONICAL TYPES — 4-STEP LIDAR & ENVIRONMENT-AWARE COFM WARGAMING ENGINE
// ============================================================================

export type CofmDomainId = 'ARMOR_AT' | 'INF_MANEUVER' | 'INDIRECT_FIRES' | 'UAS_EW';
export type CofmEchelonTag = 'BATTALION' | 'COMPANY' | 'BATTERY' | 'PLATOON' | 'SECTION';
export type CofmRoleCategory =
  | 'RECON_GSR'
  | 'ARMOR_MECH'
  | 'INF_AT'
  | 'FIRES_MRL'
  | 'AVN_UAS'
  | 'EW_ADA_ENGR';
export type CofmAmmoCategory =
  | 'ATGM_MISSILE'
  | 'LOITERING_MUNITION'
  | 'MORTAR_ROUND'
  | 'ARTILLERY_ROUND'
  | 'SMALL_ARMS'
  | 'TANK_MAIN_GUN';

export interface CofmSubElementSpec {
  id: string;
  label: string;
  shortLabel: string;
  authQty: number;
  /** CAA WEI/WUV point contribution per surviving item (100 WUV = 1.00 FE Baseline Mech Bn). */
  wuvPerItem: number;
  domain: CofmDomainId;
  maxRangeKm: number;
  /** Armored hull count per item (for Red Hull vs Blue Anti-Armor Kill-Budget audit). */
  armoredHullPerItem?: number;
  /** Unarmored ISV count per item (for Mounted vs Dismounted ISV vulnerability audit). */
  isvHullPerItem?: number;
  /** Towed artillery flag (210s limber exposure to CALL NTC counterfire loop). */
  isTowedArtillery?: boolean;
  /** Max climb slope deg for terrain mobility matching (e.g., 18° 8x8, 25° MBT, 32° ZTQ-15, 45° dismount). */
  maxSlopeDeg?: number;
  /** Basic-load Class V rounds per item & single-shot Pk against armor where applicable. */
  ammoCategory?: CofmAmmoCategory;
  ublRoundsPerItem?: number;
  antiArmorPk?: number;
  /** Fixed-wing CAS sortie flag (damped by enemy SHORAD & dust/wind; immune to ground hull attrition). */
  isFixedWingCas?: boolean;
  /** Expected precision anti-armor kills per CAS aircraft sortie (Maverick / GBU-53). */
  casAntiArmorKillsPerItem?: number;
  /** Rotary-wing attack aviation flag (AH-64E / Ka-52 / WZ-10 — air asset damped by enemy SHORAD, excluded from ground maneuver mass floor). */
  isRotaryAttackAvn?: boolean;
}

export interface CofmUnitTemplate {
  id: string;
  faction: 'BLUE' | 'OLVANA' | 'DONOVIA';
  name: string;
  shortName: string;
  echelon: CofmEchelonTag;
  categoryGroup: 'BATTALIONS' | 'COMPANIES' | 'BATTERIES' | 'PLATOONS_SLICES';
  roleCategory: CofmRoleCategory;
  searchKeywords?: string;
  doctrinalFrontageM: number;
  notes: string;
  subElements: CofmSubElementSpec[];
}

export interface CofmRoleCategoryMeta {
  id: CofmRoleCategory;
  label: string;
  badgeLabel: string;
  tone: 'cyan' | 'amber' | 'crimson' | 'emerald' | 'purple' | 'neutral';
}

export const COFM_ROLE_CATEGORIES: CofmRoleCategoryMeta[] = [
  { id: 'RECON_GSR', label: 'Recon & GSR', badgeLabel: 'RECON & GSR', tone: 'cyan' },
  { id: 'ARMOR_MECH', label: 'Armor & Mech', badgeLabel: 'ARMOR & MECH', tone: 'crimson' },
  { id: 'INF_AT', label: 'Infantry & AT', badgeLabel: 'INFANTRY & AT', tone: 'emerald' },
  { id: 'FIRES_MRL', label: 'Fires & MRL', badgeLabel: 'FIRES & MRL', tone: 'amber' },
  { id: 'AVN_UAS', label: 'Aviation & UAS', badgeLabel: 'AVIATION & UAS', tone: 'purple' },
  { id: 'EW_ADA_ENGR', label: 'EW, ADA & Engr', badgeLabel: 'EW · ADA · ENGR', tone: 'neutral' },
];

export function getCofmRoleMeta(role: CofmRoleCategory): CofmRoleCategoryMeta {
  return COFM_ROLE_CATEGORIES.find((r) => r.id === role) || COFM_ROLE_CATEGORIES[0];
}

export function matchesCofmTemplateSearch(tpl: CofmUnitTemplate, rawQuery: string): boolean {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return true;
  const roleMeta = getCofmRoleMeta(tpl.roleCategory);
  const haystack = [
    tpl.id,
    tpl.name,
    tpl.shortName,
    tpl.notes,
    tpl.echelon,
    tpl.categoryGroup,
    tpl.roleCategory,
    roleMeta.label,
    roleMeta.badgeLabel,
    tpl.searchKeywords || '',
    ...tpl.subElements.map((se) => `${se.label} ${se.shortLabel}`),
  ]
    .join(' ')
    .toLowerCase();
  const tokens = q.split(/\s+/).filter(Boolean);
  return tokens.every((tok) => haystack.includes(tok));
}

export interface CofmForceRow {
  rowId: string;
  templateId: string;
  customTitle?: string;
  count: number; // 1..6
  strengthPct: number; // 10..100 independent starting strength / prior BDA slider
  subElementOverrides?: Record<string, number>; // exact surviving count for 1x row total
  expanded?: boolean;
}

export interface CofmPoint {
  x: number;
  y: number;
  mgrs: string;
  elevM: number;
  slopeDeg: number;
  label: string;
  refId?: string;
}

/** [distKm, centerElevM, centerSlopeDeg, minSwathElevM, maxSwathElevM, losClearFrac] */
export type CofmProfileStation = [number, number, number, number, number, number];

export interface CofmSwathTransect {
  origin: CofmPoint;
  objective: CofmPoint;
  frontageM: number;
  distKm: number;
  elevOriginM: number;
  elevObjM: number;
  deltaElevM: number;
  meanSlopeDeg: number;
  p90SlopeDeg: number;
  cragPct18: number;
  openBasinPct: number;
  wadiMicroDefiladePct: number;
  msrPct: number;
  losClearPct: number;
  profilePts: CofmProfileStation[];
  source: 'offline_200m_swath' | 'live_map_lidar';
}

export interface CofmTerrainAssociation {
  kind: 'PASS_CHOKEPOINT' | 'KEY_TERRAIN_BLUE' | 'KEY_TERRAIN_RED' | 'MSR_CORRIDOR' | 'URBAN_MOUT';
  id: string;
  badge: string;
  detail: string;
  tone: 'cyan' | 'amber' | 'crimson' | 'emerald' | 'purple';
  throatWidth18M?: number;
  throatWidth25M?: number;
  isMout?: boolean;
}

export type CofmIlluminationId =
  | 'DAY_CLEAR'
  | 'MIDDAY_SHIMMER'
  | 'THERMAL_CROSSOVER'
  | 'NIGHT_HIGH_ILLUM'
  | 'NIGHT_ZERO_ILLUM';

export type CofmWeatherId =
  | 'AUG_SEP_HEAT_DA'
  | 'CLEAR_MILD'
  | 'HIGH_WINDS'
  | 'BLOWING_DUST'
  | 'MONSOON_WADI_SILT';

export type CofmMissionId =
  | 'PREPARED_DEFENSE'
  | 'HASTY_DEFENSE'
  | 'DELAY'
  | 'AMBUSH_DEFILE'
  | 'MOVEMENT_TO_CONTACT'
  | 'COUNTERATTACK_FLANK'
  | 'FIX_ATTACK'
  | 'HASTY_ATTACK'
  | 'DELIBERATE_ATK_HASTY_DEF'
  | 'DELIBERATE_ATTACK'
  | 'BREACH_FORTIFIED';

export type CofmIsvPostureId = 'DISMOUNTED_CRAG_DEFILADE' | 'MOUNTED_EXPOSED_ISV';

export type CofmReconStateId =
  | 'SEEING_FIRST'
  | 'CONTESTED'
  | 'BLIND_STRIPPED'
  | 'NIGHT_UNSYNC_FRATRICIDE';

export type CofmObstacleId = 'NONE' | 'WIRE_DISRUPT' | 'FASCAM_4HR' | 'MINE_FASCAM_48HR';

export interface CofmEnvironmentConfig {
  illumination: CofmIlluminationId;
  weather: CofmWeatherId;
  mission: CofmMissionId;
  isvPosture: CofmIsvPostureId;
  reconState: CofmReconStateId;
  obstacles: CofmObstacleId;
  obstacleDirectFireOverwatch: boolean;
  obstaclePreRegIndirectTrp: boolean;
  redJammingBlue: boolean;
  blueJammingRed: boolean;
  redIcpKineticKilled: boolean;
}

export interface CofmClassVLedgerState {
  /** Remaining % of computed starting basic load carried across turns (default 100 across all 5 categories). */
  atgmPct: number;
  loiteringPct: number;
  mortarPct: number;
  artilleryPct: number;
  smallArmsPct: number;
}

export interface CofmScenarioState {
  turnNumber: number;
  assessmentTitle: string;
  threatActor: ThreatActorId;
  selectedPresetId: string | null;
  origin: CofmPoint;
  objective: CofmPoint;
  frontageOverrideM: number | null; // null = auto-inferred from force array (350m Plt / 900m Co / 2200m Bn)
  liveMapTransect: CofmSwathTransect | null;
  env: CofmEnvironmentConfig;
  blueForces: CofmForceRow[];
  redForces: CofmForceRow[];
  blueCustomLossOverridePct: number | null;
  redCustomLossOverridePct: number | null;
  classVCarryover: CofmClassVLedgerState;
}

export interface CofmVectorPreset {
  id: string;
  title: string;
  shortPill: string;
  corridorBadge: string;
  recommendedMission: CofmMissionId;
  recommendedObstacles: CofmObstacleId;
  recommendedThreatActor?: ThreatActorId;
  recommendedEnv?: Partial<CofmEnvironmentConfig>;
  buildBlueForces?: () => CofmForceRow[];
  buildRedForces?: () => CofmForceRow[];
  origin: CofmPoint;
  objective: CofmPoint;
  tacticalSummary: string;
}

export interface CofmCatalogLandmark {
  id: string;
  group: 'KEY_TERRAIN' | 'PASS' | 'OFFICIAL_OP' | 'NAI' | 'RED_PAA';
  label: string;
  point: CofmPoint;
}

// ============================================================================
// 2. MGRS HELPER & CATALOG LANDMARK / VECTOR PRESET RESOLVER
// ============================================================================

export function utm11sToMgrs8(wx: number, wy: number): string {
  const sqE = Math.floor(wx / 100000);
  const sqN = Math.floor(wy / 100000);
  const colL = sqE === 5 ? 'N' : 'M';
  const rowL = sqN === 39 ? 'V' : sqN === 38 ? 'U' : 'W';
  const e4 = Math.round((wx % 100000) / 10) % 10000;
  const n4 = Math.round((wy % 100000) / 10) % 10000;
  return `11S ${colL}${rowL} ${String(e4).padStart(4, '0')} ${String(n4).padStart(4, '0')}`;
}

export function makeCofmPointFromUtm(
  x: number,
  y: number,
  label: string,
  refId?: string,
  knownMgrs?: string,
  knownElevM?: number,
): CofmPoint {
  const smp = sampleCofmOfflineDem(x, y);
  return {
    x: Math.round(x),
    y: Math.round(y),
    mgrs: knownMgrs || utm11sToMgrs8(x, y),
    elevM: Number((knownElevM !== undefined ? knownElevM : smp.elevM).toFixed(1)),
    slopeDeg: Number(smp.slopeDeg.toFixed(1)),
    label,
    refId,
  };
}

function findKtPoint(ktId: string, fallbackX: number, fallbackY: number, fallbackLbl: string): CofmPoint {
  const hit = S2_CATALOG.keyTerrain.find((k) => k.kt_id === ktId);
  if (hit) {
    return makeCofmPointFromUtm(
      hit.x,
      hit.y,
      `${hit.kt_id} ${hit.short_name || hit.name}`,
      `KT:${hit.kt_id}`,
      hit.mgrs,
      hit.elev_m,
    );
  }
  return makeCofmPointFromUtm(fallbackX, fallbackY, fallbackLbl, `KT:${ktId}`);
}

function findPassPoint(passId: string, fallbackX: number, fallbackY: number, fallbackLbl: string): CofmPoint {
  const hit = S2_CATALOG.passes.find((p) => p.id === passId);
  if (hit) {
    return makeCofmPointFromUtm(
      hit.true_saddle_xy[0],
      hit.true_saddle_xy[1],
      hit.short_name || hit.name,
      `PASS:${hit.id}`,
      hit.mgrs_8,
      hit.saddle_elev_m,
    );
  }
  return makeCofmPointFromUtm(fallbackX, fallbackY, fallbackLbl, `PASS:${passId}`);
}

export const COFM_VECTOR_PRESETS: CofmVectorPreset[] = [
  {
    id: 'PRESET_K2_K1_RAZISH',
    title: 'K2 Brigade Hill → K1 Razish Throat',
    shortPill: 'K2 → K1 Razish',
    corridorBadge: 'CENTRAL CORRIDOR · HIGH-GROUND EA',
    recommendedMission: 'PREPARED_DEFENSE',
    recommendedObstacles: 'FASCAM_4HR',
    origin: findKtPoint('K2', 535404, 3908965, 'K2 Brigade Hill'),
    objective: makeCofmPointFromUtm(538150, 3909340, '781W / Razish West EA Approach', 'EA_RAZISH_W'),
    tacticalSummary:
      '81st MBCT occupies K2 Brigade Hill (+50m high-ground shelf) overwatching Red lead armor emerging west from K1 Razish throat.',
  },
  {
    id: 'WEST_GRANITE_450M_AMBUSH',
    title: 'W Granite 450m Flank Ambush (SE Crag → West Granite Pass)',
    shortPill: 'W Granite 450m Flank Ambush',
    corridorBadge: 'NW GRANITE · 120m DEFILE · ≤680m MAAWS KZ',
    recommendedMission: 'AMBUSH_DEFILE',
    recommendedObstacles: 'WIRE_DISRUPT',
    origin: makeCofmPointFromUtm(
      539673,
      3920499,
      'W Granite SE Crag Shoulder',
      'OP_W_GRANITE_SE',
      '11S NV 3967 2050',
      1231.0,
    ),
    objective: makeCofmPointFromUtm(
      539328,
      3920788,
      'West Granite Pass (Sawtooth Gap)',
      'PASS:PASS_BROWN_NORTH_GAP',
      '11S NV 3933 2079',
      1191.0,
    ),
    tacticalSummary:
      'Dismounted 81st Rifle/AT squads on SE crag shoulder (1,231m, +40m ΔZ, 0.45 km) execute Javelin + 84mm MAAWS/AT4 plunge volley into single-file armor canalized in 120m West Granite Pass before reverse-slope egress.',
  },
  {
    id: 'PRESET_BROWN_BULL_RUN',
    title: 'Brown Pass & Cut (OP Brown) → MSR Bull Run / Greer DZ Spoiling Ambush',
    shortPill: 'Brown Pass → Bull Run',
    corridorBadge: 'CENTRAL-WEST FLANK · NAI 308 SPOILING AMBUSH',
    recommendedMission: 'HASTY_DEFENSE',
    recommendedObstacles: 'FASCAM_4HR',
    origin: findPassPoint('PASS_BROWN_PASS', 534427, 3917671, 'Brown Pass & Brown Cut (OP Brown)'),
    objective: makeCofmPointFromUtm(
      536820,
      3913850,
      'MSR Bull Run / Greer DZ (NAI 308)',
      'NAI:NAI 308',
      '11S NV 3682 1385',
    ),
    tacticalSummary:
      'Dismounted 81st ISV Javelin, LUS & 81mm mortar teams exploit Brown Pass & Cut high ground (1,042m · 11S NV 3442 1767) into columns transiting MSR Bull Run & Greer DZ (NAI 308).',
  },
  {
    id: 'PRESET_K4_WHALE_GAP',
    title: 'K4 Whale Shoulders → Whale Gap EA',
    shortPill: 'K4 → Whale Gap EA',
    corridorBadge: 'SOUTHERN CORRIDOR · FIXING BELT',
    recommendedMission: 'PREPARED_DEFENSE',
    recommendedObstacles: 'MINE_FASCAM_48HR',
    origin: findKtPoint('K4', 547169, 3898485, 'K4 Whale Mountain Shoulders'),
    objective: makeCofmPointFromUtm(548820, 3898120, 'Whale Gap Southern Kill-Sack', 'EA_WHALE_GAP'),
    tacticalSummary:
      'Classic CALL NTC combined-arms EA: Whale crag shoulders overwatch an integrated mine/FASCAM belt fixing Red mechanized columns.',
  },
  {
    id: 'PRESET_GRANITE_PASS_SADDLE',
    title: 'K6 Granite Shoulders → Granite Pass Saddle Defense',
    shortPill: 'Granite Pass Defense',
    corridorBadge: 'NORTHERN CORRIDOR · 272m THROAT',
    recommendedMission: 'PREPARED_DEFENSE',
    recommendedObstacles: 'FASCAM_4HR',
    origin: findKtPoint('K6', 540164, 3920583, 'K6 Granite–Sawtooth Shoulders'),
    objective: findPassPoint('PASS_GRANITE_K6', 540719, 3920267, 'Granite Pass (MSR Bull Run)'),
    tacticalSummary:
      '1,303m Granite crag shoulders (+100m ΔZ, 43% >18° crag) dominate the 272m MSR Bull Run saddle throat against canalized Red armor.',
  },
  {
    id: 'PRESET_K5_DEBNAM_SIBERIA',
    title: 'K5 Debnam Pass Shoulders → Siberia / Nelson Approach',
    shortPill: 'K5 Debnam → Bowl',
    corridorBadge: 'NW CORRIDOR · REVERSE-SLOPE',
    recommendedMission: 'PREPARED_DEFENSE',
    recommendedObstacles: 'WIRE_DISRUPT',
    origin: findKtPoint('K5', 531411, 3916018, 'K5 Debnam Pass Shoulders'),
    objective: makeCofmPointFromUtm(533620, 3917240, 'Debnam NE Approach Fan', 'EA_DEBNAM_NE'),
    tacticalSummary:
      'Reverse-slope Javelin & 81mm mortar keyhole ambush from Matterhorn–Prey shoulders into the northern Debnam approach fan.',
  },
  {
    id: 'PRESET_SIBERIA_K9_IRON_TRIANGLE',
    title: 'K9 Iron Triangle Ridge → Siberia Hinge Counter-Penetration',
    shortPill: 'K9 → Siberia Ridge',
    corridorBadge: 'CENTRAL-NORTH SEAM · 48% CRAG',
    recommendedMission: 'HASTY_DEFENSE',
    recommendedObstacles: 'FASCAM_4HR',
    origin: findKtPoint('K9', 543244, 3916508, 'K9 Iron Triangle Ridge'),
    objective: makeCofmPointFromUtm(545480, 3915120, 'Iron Triangle East Bajada', 'EA_IRON_TRI_E'),
    tacticalSummary:
      'High-relief Iron Triangle crags (+48% >18° terrain) anchor an 81st MPC + Rifle Co flank defense against Red seam infiltration.',
  },
  {
    id: 'PRESET_OPEN_CENTRAL_BASIN',
    title: 'Open Central Basin Meeting Engagement (>4.2 km Standoff)',
    shortPill: 'Open Basin Meeting',
    corridorBadge: 'OPEN DESERT · <4° STANDOFF DANGER',
    recommendedMission: 'MOVEMENT_TO_CONTACT',
    recommendedObstacles: 'NONE',
    origin: findKtPoint('K15', 533450, 3904210, 'K15 Bicycle Lake Basin Edge'),
    objective: makeCofmPointFromUtm(537850, 3905120, 'Central Valley Open Playa (4.5 km)', 'OPEN_BASIN_E'),
    tacticalSummary:
      'Cautionary Foil: <4° open desert basin at 4.5 km exposes unarmored ISVs to 5–10 km ZTZ-99A / T-90M / AFT-10 standoff unless masked by <1.5 km dust!',
  },
  {
    id: 'PRESET_RED_PASS_EAST_DEFILE',
    title: 'Red Pass (11S NV 6415 0904) Eastern Defile Chokepoint',
    shortPill: 'Red Pass 6415 0904',
    corridorBadge: 'EASTERN CORRIDOR · 316m DEFILE',
    recommendedMission: 'PREPARED_DEFENSE',
    recommendedObstacles: 'FASCAM_4HR',
    origin: makeCofmPointFromUtm(563180, 3908520, 'Red Pass West Ridge Overwatch', 'OP_RED_PASS_W'),
    objective: findPassPoint('PASS_RED_NW', 564158, 3909042, 'Red Pass (11S NV 6415 0904)'),
    tacticalSummary:
      'Eastern ASR Khe San approach at Red Pass (11S NV 6415 0904, 316m ≤18° throat): canalizes wheeled/tracked columns into an overwatched defile.',
  },
  {
    id: 'PRESET_K8_CHOD_K1_MOUT',
    title: 'K8 CHOD Hill → K1 Razish Urban Complex (MOUT Assault)',
    shortPill: 'K8 CHOD → Razish MOUT',
    corridorBadge: 'CENTRAL MOUT · DELIBERATE ATTACK',
    recommendedMission: 'DELIBERATE_ATTACK',
    recommendedObstacles: 'WIRE_DISRUPT',
    origin: findKtPoint('K8', 541687, 3910061, 'K8 CHOD Hill Overwatch'),
    objective: findKtPoint('K1', 543990, 3910079, 'K1 Razish Urban Complex'),
    tacticalSummary:
      '81st MBCT deliberate attack from K8 CHOD Hill (+92m ΔZ SBF) into K1 Razish MOUT against dug-in Red urban defenders.',
  },
  {
    id: 'PRESET_K18_PEAK1075_GOLD_PASS',
    title: 'K18 Peak 1075 (Thurman’s Perch) → Gold & Alpha Pass Doors',
    shortPill: 'K18 → Gold Pass',
    corridorBadge: 'NORTHERN DOORS · +133m OVERWATCH',
    recommendedMission: 'PREPARED_DEFENSE',
    recommendedObstacles: 'FASCAM_4HR',
    origin: findKtPoint('K18', 553072, 3921360, 'K18 Peak 1075 Divide'),
    objective: findPassPoint('PASS_GOLD', 553921, 3921319, 'Gold Pass Throat'),
    tacticalSummary:
      'Commanding +133m high-ground perch on Peak 1075 splits Alpha and Gold Passes with intersecting Javelin & M777A2 TRP fires.',
  },
  {
    id: 'PRESET_K21_KBAR_MICRO_CRAG',
    title: 'K21 East Granite Massif → K-Bar Cut (28m Extreme Micro-Crag)',
    shortPill: 'K21 → K-Bar Cut (28m)',
    corridorBadge: 'EXTREME CRAG · 28m SINGLE-FILE',
    recommendedMission: 'PREPARED_DEFENSE',
    recommendedObstacles: 'WIRE_DISRUPT',
    origin: findKtPoint('K21', 550178, 3919326, 'K21 East Granite Massif'),
    objective: findPassPoint('PASS_KBAR_CUT', 551184, 3919471, 'K-Bar Cut (28m Throat)'),
    tacticalSummary:
      '28m ≤18° throat at K-Bar Cut forces single-file Red infiltration while 81st dismounts dominate from 1,161m Granite boulders.',
  },
  {
    id: 'PRESET_K20_BARASU_THROAT',
    title: 'K20 Barasu / Echol’s Spur → Barasu Basin Throat',
    shortPill: 'K20 → Barasu Basin',
    corridorBadge: 'NE STAGING BOWL · BROAD THROAT',
    recommendedMission: 'HASTY_DEFENSE',
    recommendedObstacles: 'FASCAM_4HR',
    origin: findKtPoint('K20', 559350, 3916050, 'K20 Barasu / Echol’s Spur'),
    objective: findPassPoint('PASS_BARASU_THROAT', 559734, 3916620, 'Barasu Basin Throat'),
    tacticalSummary:
      'Wide 3.5 km Barasu reconsolidation bowl requires long-range Fires, LUS loitering munitions, and MFRC EW jamming rather than terrain constriction.',
  },
  {
    id: 'PRESET_K14_TIEFORT_SCHOOL_BUS',
    title: 'K14 Tiefort Flank Bench → School Bus Wadi Corridor',
    shortPill: 'Tiefort → School Bus Wadi',
    corridorBadge: 'HIDDEN VALLEY · INCISED WADI',
    recommendedMission: 'PREPARED_DEFENSE',
    recommendedObstacles: 'FASCAM_4HR',
    origin: makeCofmPointFromUtm(551950, 3906180, 'Tiefort East Shoulder OP', 'OP_TIEFORT_E'),
    objective: findPassPoint('PASS_SCHOOL_BUS_WADI', 553468, 3905964, 'School Bus Wadi'),
    tacticalSummary:
      'Incised wadi micro-defilade & flank shoulders channelize Red Southern-flank serials into pre-registered 155mm & mortar kill zones.',
  },
  {
    id: 'PRESET_FIX_BDE_193RD_FOIL',
    title: '"Fix BDE 193rd" (193rd Excel Audit Foil — Fires-Swamping vs Armor Bde)',
    shortPill: '"Fix BDE 193rd" Foil',
    corridorBadge: '1999 CGSC EXCEL FOIL · 90% FIRES/AIR ILLUSION',
    recommendedMission: 'FIX_ATTACK',
    recommendedObstacles: 'NONE',
    recommendedThreatActor: 'DONOVIA',
    recommendedEnv: {
      illumination: 'DAY_CLEAR',
      weather: 'CLEAR_MILD',
      reconState: 'CONTESTED',
      isvPosture: 'DISMOUNTED_CRAG_DEFILADE',
      obstacles: 'NONE',
      obstacleDirectFireOverwatch: true,
      obstaclePreRegIndirectTrp: false,
      redJammingBlue: false,
      blueJammingRed: false,
      redIcpKineticKilled: false,
    },
    buildBlueForces: () => [
      createForceRow('BLUE_BN_3_161_IN', 1, 85, 'SBCT / ISV Inf Bn (193rd Foil)'),
      createForceRow('BLUE_BN_2_146_FA', 1, 85, '155(T) FA Bn (18× Guns)'),
      createForceRow('BLUE_BN_DIV_HIMARS', 1, 100, 'MLRS / HIMARS Rocket Bn'),
      createForceRow('BLUE_SLICE_1_229_AWT', 4, 100, 'Atk Helo Co (8× AH-64 · 0.33 Bn)'),
    ],
    buildRedForces: () => [
      createForceRow('DON_BN_211_BTR_MRB', 3, 80, 'BTR-80/82A Inf Bn (193rd BDE)'),
      createForceRow('DON_BN_214_TANK', 1, 80, 'T-90 Tank Bn (193rd BDE)'),
      createForceRow('DON_BN_21_FA', 1, 80, '2S19 152mm FA Bn (193rd BDE)'),
      createForceRow('DON_BTRY_2S19M1', 1, 80, '2S19 152mm Btry (0.33 Bn)'),
    ],
    origin: makeCofmPointFromUtm(
      534200,
      3904450,
      'Central Corridor SBF (Bicycle Lake N)',
      'SBF_CENTRAL_193',
    ),
    objective: makeCofmPointFromUtm(
      536400,
      3904550,
      'Central Valley EA (193rd BDE Hasty Def)',
      'EA_193RD_BDE',
    ),
    tacticalSummary:
      'Audit Foil from COA COFM Fix BDE 193rd.xlsx: 1× SBCT/ISV Bn (85%) stacked with MLRS (4.50 FE in ST 100-3) + AH-64 + 155(T) attempting to fix 3× BTR Bns + 1× T-90 Bn + 1.33× 2S19 Bn (80%). Exposes 1999 Excel 2.49:1 Fires-Swamping illusion vs TRAC & 81st COFM v2.5 Maneuver-Mass Shortfall.',
  },
];

export const COFM_PRESET_SCENARIOS = COFM_VECTOR_PRESETS;

let _cachedLandmarks: CofmCatalogLandmark[] | null = null;
let _cachedLandmarkPassCount = -1;

export function getAllCofmCatalogLandmarks(): CofmCatalogLandmark[] {
  if (_cachedLandmarks && _cachedLandmarkPassCount === S2_CATALOG.passes.length) {
    return _cachedLandmarks;
  }
  const list: CofmCatalogLandmark[] = [];
  for (const k of S2_CATALOG.keyTerrain) {
    list.push({
      id: `KT:${k.kt_id}`,
      group: 'KEY_TERRAIN',
      label: `${k.kt_id} · ${k.short_name || k.name} (${Math.round(k.elev_m)}m)`,
      point: makeCofmPointFromUtm(k.x, k.y, `${k.kt_id} ${k.short_name || k.name}`, `KT:${k.kt_id}`, k.mgrs, k.elev_m),
    });
  }
  for (const p of S2_CATALOG.passes) {
    list.push({
      id: `PASS:${p.id}`,
      group: 'PASS',
      label: `${p.name} (${Math.round(p.throat_width_18deg_m)}m whl · ${Math.round(p.saddle_elev_m)}m)`,
      point: makeCofmPointFromUtm(
        p.true_saddle_xy[0],
        p.true_saddle_xy[1],
        p.short_name || p.name,
        `PASS:${p.id}`,
        p.mgrs_8,
        p.saddle_elev_m,
      ),
    });
  }
  for (const op of S2_CATALOG.officialOps || []) {
    list.push({
      id: `OP:${op.kt_id}`,
      group: 'OFFICIAL_OP',
      label: `${op.name} (${Math.round(op.elev_m)}m)`,
      point: makeCofmPointFromUtm(op.x, op.y, op.short_name || op.name, `OP:${op.kt_id}`, op.mgrs, op.elev_m),
    });
  }
  for (const n of S2_CATALOG.quadrantNais) {
    list.push({
      id: `NAI:${n.nai_code}`,
      group: 'NAI',
      label: `${n.nai_code} · ${n.name}`,
      point: makeCofmPointFromUtm(n.cx, n.cy, `${n.nai_code} ${n.name}`, `NAI:${n.nai_code}`, n.mgrs_full),
    });
  }
  for (const paa of S2_CATALOG.redPaas || []) {
    const xy = paa.xy || paa.center_xy;
    if (Array.isArray(xy) && xy.length >= 2) {
      const code = paa.code || paa.id;
      list.push({
        id: `PAA:${paa.id}`,
        group: 'RED_PAA',
        label: `${code} · ${paa.name}`,
        point: makeCofmPointFromUtm(Number(xy[0]), Number(xy[1]), `${code} ${paa.name}`, `PAA:${paa.id}`, paa.mgrs),
      });
    }
  }
  _cachedLandmarks = list;
  _cachedLandmarkPassCount = S2_CATALOG.passes.length;
  return list;
}

// ============================================================================
// 3. MULTI-LANE 2D SWATH LIDAR SAMPLER (5 LANES x 32 STATIONS, <1ms OFFLINE)
//    + NAMED FORT IRWIN TERRAIN GEO-JOIN (PASSES, K1-K21, MSRS, URBAN MOUT)
// ============================================================================

export function computeOfflineSwathTransect(
  ptA: CofmPoint,
  ptB: CofmPoint,
  frontageM: number,
): CofmSwathTransect {
  const ax = ptA.x;
  const ay = ptA.y;
  const bx = ptB.x;
  const by = ptB.y;
  const dx = bx - ax;
  const dy = by - ay;
  const distM = Math.max(25, Math.hypot(dx, dy));
  const distKm = Number((distM / 1000).toFixed(2));
  const ux = dx / distM;
  const uy = dy / distM;
  const px = -uy;
  const py = ux;

  const wM = Math.max(150, Math.min(4500, Math.round(frontageM || 900)));
  const laneFracs = [-0.5, -0.25, 0, 0.25, 0.5];
  const nStations = 32;

  const laneElevs = laneFracs.map(() => new Float32Array(nStations + 1));
  const laneSlopes = laneFracs.map(() => new Float32Array(nStations + 1));
  const laneSurfs = laneFracs.map(() => new Uint8Array(nStations + 1));

  const allSlopes: number[] = [];
  let cragHits = 0;
  let openHits = 0;
  let wadiDefiladeHits = 0;
  let msrHits = 0;
  let totalSamples = 0;

  for (let li = 0; li < laneFracs.length; li++) {
    const latOff = laneFracs[li] * wM;
    for (let si = 0; si <= nStations; si++) {
      const f = si / nStations;
      const wx = ax + dx * f + px * latOff;
      const wy = ay + dy * f + py * latOff;
      const smp = sampleCofmOfflineDem(wx, wy);
      laneElevs[li][si] = smp.elevM;
      laneSlopes[li][si] = smp.slopeDeg;
      laneSurfs[li][si] = smp.surfIdx;
      allSlopes.push(smp.slopeDeg);
      if (smp.slopeDeg >= 18.0) cragHits += 1;
      if (smp.slopeDeg < 4.0) openHits += 1;
      if (smp.surfIdx === 6) msrHits += 1;
      totalSamples += 1;
    }
  }

  // Anchor center-lane endpoints to exact audited Pass/KT elevation when known
  if (Number.isFinite(ptA.elevM) && ptA.elevM > 50) laneElevs[2][0] = ptA.elevM;
  if (Number.isFinite(ptB.elevM) && ptB.elevM > 50) laneElevs[2][nStations] = ptB.elevM;

  let clearLanes = 0;
  const stationLosClearCount = new Uint8Array(nStations + 1);
  for (let li = 0; li < laneFracs.length; li++) {
    const zStart = laneElevs[li][0] + 2.2;
    const zEnd = laneElevs[li][nStations] + 2.3;
    let maxAngleRad = -1e9;
    let endBlocked = false;
    for (let si = 0; si <= nStations; si++) {
      if (si === 0) {
        stationLosClearCount[0] += 1;
        continue;
      }
      const dHere = (distM * si) / nStations;
      const curvDrop = 0.000000067 * dHere * dHere;
      const zTargetTop = laneElevs[li][si] - curvDrop + (si === nStations ? 2.3 : 0.4);
      const ang = (zTargetTop - zStart) / Math.max(10, dHere);
      const zGround = laneElevs[li][si] - curvDrop;
      const groundAng = (zGround - zStart) / Math.max(10, dHere);
      if (ang >= maxAngleRad - 0.0004) {
        stationLosClearCount[si] += 1;
      } else if (si === nStations) {
        endBlocked = true;
      }
      if (groundAng > maxAngleRad) {
        maxAngleRad = groundAng;
      }
      const rayZ =
        zStart + (zEnd - zStart) * (si / nStations) - 0.000000067 * dHere * (distM - dHere);
      if (laneSurfs[li][si] === 3 || laneElevs[li][si] < rayZ - 2.2) {
        wadiDefiladeHits += 1;
      }
    }
    if (!endBlocked) clearLanes += 1;
  }

  allSlopes.sort((a, b) => a - b);
  const meanSlope = allSlopes.reduce((s, v) => s + v, 0) / Math.max(1, allSlopes.length);
  const p90Slope = allSlopes[Math.min(allSlopes.length - 1, Math.floor(allSlopes.length * 0.9))] ?? meanSlope;

  const elevOriginM = Number(laneElevs[2][0].toFixed(1));
  const elevObjM = Number(laneElevs[2][nStations].toFixed(1));
  const deltaElevM = Number((elevOriginM - elevObjM).toFixed(1));

  const profilePts: CofmProfileStation[] = [];
  for (let si = 0; si <= nStations; si++) {
    let minZ = 1e9;
    let maxZ = -1e9;
    for (let li = 0; li < laneFracs.length; li++) {
      if (laneElevs[li][si] < minZ) minZ = laneElevs[li][si];
      if (laneElevs[li][si] > maxZ) maxZ = laneElevs[li][si];
    }
    profilePts.push([
      Number(((distKm * si) / nStations).toFixed(3)),
      Number(laneElevs[2][si].toFixed(1)),
      Number(laneSlopes[2][si].toFixed(1)),
      Number(minZ.toFixed(1)),
      Number(maxZ.toFixed(1)),
      Number((stationLosClearCount[si] / laneFracs.length).toFixed(2)),
    ]);
  }

  const endpointLosPct = Math.round((clearLanes / laneFracs.length) * 100);
  const swathVisPct = Math.round(
    (profilePts.reduce((s, p) => s + p[5], 0) / Math.max(1, profilePts.length)) * 100,
  );
  const losClearPct = Math.round(endpointLosPct * 0.65 + swathVisPct * 0.35);

  return {
    origin: { ...ptA, elevM: elevOriginM },
    objective: { ...ptB, elevM: elevObjM },
    frontageM: wM,
    distKm,
    elevOriginM,
    elevObjM,
    deltaElevM,
    meanSlopeDeg: Number(meanSlope.toFixed(1)),
    p90SlopeDeg: Number(p90Slope.toFixed(1)),
    cragPct18: Math.round((cragHits / Math.max(1, totalSamples)) * 100),
    openBasinPct: Math.round((openHits / Math.max(1, totalSamples)) * 100),
    wadiMicroDefiladePct: Math.min(100, Math.round((wadiDefiladeHits / Math.max(1, totalSamples)) * 100)),
    msrPct: Math.round((msrHits / Math.max(1, totalSamples)) * 100),
    losClearPct,
    profilePts,
    source: 'offline_200m_swath',
  };
}

function pointToSegmentDistM(
  px: number,
  py: number,
  ax: number,
  ay: number,
  bx: number,
  by: number,
): { distM: number; t: number } {
  const dx = bx - ax;
  const dy = by - ay;
  const lenSq = dx * dx + dy * dy;
  if (lenSq < 1) return { distM: Math.hypot(px - ax, py - ay), t: 0 };
  const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / lenSq));
  const projX = ax + t * dx;
  const projY = ay + t * dy;
  return { distM: Math.hypot(px - projX, py - projY), t };
}

const URBAN_MOUT_CENTERS = [
  { id: 'MOUT_RAZISH', name: 'K1 Razish Urban Complex (MOUT)', x: 543990, y: 3910079, radiusM: 950 },
  { id: 'MOUT_UJEN', name: 'Ujen MOUT Town (NAI 309)', x: 536900, y: 3912000, radiusM: 750 },
  { id: 'MOUT_TIEFORT_CITY', name: 'Tiefort City MOUT Complex', x: 545950, y: 3902850, radiusM: 750 },
  { id: 'MOUT_NABRAN', name: 'Nabran MOUT Village (NAI 404)', x: 554100, y: 3901700, radiusM: 650 },
  { id: 'MOUT_GUBA', name: 'Guba MOUT Town (NAI 409)', x: 535400, y: 3897300, radiusM: 650 },
  { id: 'MOUT_BARASU', name: 'K20 Barasu / Meybud Urban Complex', x: 559350, y: 3916050, radiusM: 750 },
  { id: 'MOUT_RUBA', name: 'K13 RUBA Built-Up Staging Complex', x: 530936, y: 3900596, radiusM: 850 },
  { id: 'MOUT_FOB_DENVER', name: 'K10 FOB Denver Compound', x: 531600, y: 3908121, radiusM: 600 },
  { id: 'MOUT_FOB_MIAMI', name: 'K11 FOB Miami Compound', x: 559557, y: 3905568, radiusM: 550 },
  { id: 'MOUT_FOB_SANTAFE', name: 'K12 FOB Santa Fe Compound', x: 531784, y: 3898053, radiusM: 550 },
];

export function geoJoinNamedTerrainFeatures(
  ptA: CofmPoint,
  ptB: CofmPoint,
  frontageM: number,
  captureSwathM?: number,
): CofmTerrainAssociation[] {
  const out: CofmTerrainAssociation[] = [];
  const swathCaptureM = Math.max(650, (captureSwathM ?? frontageM) * 0.62);

  // 1. Blue Origin [A] Key Terrain / Official OP Dominance
  let bestBlueKt: { rec: any; d: number } | null = null;
  for (const k of [...S2_CATALOG.keyTerrain, ...(S2_CATALOG.officialOps || [])]) {
    const d = Math.hypot(k.x - ptA.x, k.y - ptA.y);
    if (d <= 1250 && (!bestBlueKt || d < bestBlueKt.d)) {
      bestBlueKt = { rec: k, d };
    }
  }
  if (bestBlueKt) {
    const k = bestBlueKt.rec;
    const tag = k.op_kind ? k.short_name || k.name : `${k.kt_id} ${k.short_name || k.name}`;
    out.push({
      kind: 'KEY_TERRAIN_BLUE',
      id: k.kt_id,
      badge: `★ Blue High-Ground: ${tag} (${Math.round(k.elev_m)}m)`,
      detail: `${tag} anchors Blue Origin [A] (+${Math.round(k.prominence_2km_m || 35)}m local prominence).`,
      tone: 'cyan',
    });
  }

  // 2. Pass Chokepoint Intersection along [A -> B] Swath (Explicit Endpoint Ref + On-Axis Priority)
  let bestPass: { rec: any; d: number; t: number } | null = null;
  const explicitPassId = ptB.refId?.startsWith('PASS:')
    ? ptB.refId.slice(5)
    : ptA.refId?.startsWith('PASS:')
      ? ptA.refId.slice(5)
      : null;
  if (explicitPassId) {
    const exactRec = S2_CATALOG.passes.find((p) => p.id === explicitPassId);
    if (exactRec) bestPass = { rec: exactRec, d: 0, t: 1 };
  }
  if (!bestPass) {
    for (const p of S2_CATALOG.passes) {
      const { distM, t } = pointToSegmentDistM(
        p.true_saddle_xy[0],
        p.true_saddle_xy[1],
        ptA.x,
        ptA.y,
        ptB.x,
        ptB.y,
      );
      if (distM <= swathCaptureM && ((t >= 0.12 && t <= 0.88) || distM <= 450)) {
        if (!bestPass) {
          bestPass = { rec: p, d: distM, t };
        } else {
          const curOnAxis = bestPass.d <= 260;
          const candOnAxis = distM <= 260;
          if (candOnAxis && !curOnAxis) {
            bestPass = { rec: p, d: distM, t };
          } else if (
            candOnAxis === curOnAxis &&
            p.throat_width_18deg_m < bestPass.rec.throat_width_18deg_m
          ) {
            bestPass = { rec: p, d: distM, t };
          }
        }
      }
    }
  }
  if (bestPass) {
    const p = bestPass.rec;
    const w18 = Math.max(12, Math.round(p.throat_width_18deg_m || 300));
    const w25 = Math.max(w18, Math.round((p as any).throat_width_25deg_m || w18 * 1.35));
    const canalized = w18 < frontageM;
    out.push({
      kind: 'PASS_CHOKEPOINT',
      id: p.id,
      badge: `◆ ${p.short_name || p.name} (${w18}m ≤18° Throat)`,
      detail: canalized
        ? `CALL NTC Defile Compression: ${w18}m ≤18° (${w25}m ≤25°) pass throat < ${frontageM}m echelon frontage — elongates attacking column into piecemeal arrival!`
        : `${p.name} (${w18}m ≤18° throat) accommodates ${frontageM}m echelon frontage without single-file lock.`,
      tone: w18 <= 350 ? 'amber' : 'emerald',
      throatWidth18M: w18,
      throatWidth25M: w25,
    });
  }

  // 3. Urban / MOUT Proximity (All 10 Fort Irwin MOUT & Built-Up Complexes)
  for (const u of URBAN_MOUT_CENTERS) {
    const dObj = Math.hypot(u.x - ptB.x, u.y - ptB.y);
    const dOrig = Math.hypot(u.x - ptA.x, u.y - ptA.y);
    const dSeg = pointToSegmentDistM(u.x, u.y, ptA.x, ptA.y, ptB.x, ptB.y).distM;
    if (Math.min(dObj, dOrig) <= u.radiusM || dSeg <= u.radiusM * 0.75) {
      out.push({
        kind: 'URBAN_MOUT',
        id: u.id,
        badge: `▣ MOUT: ${u.name}`,
        detail:
          'Urban rubble & buildings cap direct-fire LOS (≤1.20 km street keyholes), compressing armored hulls 0.68× while boosting dismounted infantry 1.30× & portable ATGMs 1.15×.',
        tone: 'purple',
        isMout: true,
      });
      break;
    }
  }

  // 4. Red Objective [B] Key Terrain
  let bestRedKt: { rec: any; d: number } | null = null;
  for (const k of S2_CATALOG.keyTerrain) {
    if (bestBlueKt && k.kt_id === bestBlueKt.rec.kt_id) continue;
    const d = Math.hypot(k.x - ptB.x, k.y - ptB.y);
    if (d <= 1150 && (!bestRedKt || d < bestRedKt.d)) {
      bestRedKt = { rec: k, d };
    }
  }
  if (bestRedKt) {
    const k = bestRedKt.rec;
    out.push({
      kind: 'KEY_TERRAIN_RED',
      id: k.kt_id,
      badge: `⬡ Objective KT: ${k.kt_id} ${k.short_name || k.name}`,
      detail: `Red Objective [B] sits at ${k.kt_id} (${k.name}, ${Math.round(k.elev_m)}m).`,
      tone: 'crimson',
    });
  }

  // 5. MSR / Graded Corridor Geo-Join
  for (const m of S2_CATALOG.msrs || []) {
    const cxy = m.crux_xy || m.mid_xy;
    if (!Array.isArray(cxy)) continue;
    const { distM } = pointToSegmentDistM(Number(cxy[0]), Number(cxy[1]), ptA.x, ptA.y, ptB.x, ptB.y);
    if (distM <= 900) {
      out.push({
        kind: 'MSR_CORRIDOR',
        id: m.msr_id,
        badge: `═ ${m.name}`,
        detail: `${m.surface || 'Graded Route'} (${m.length_km} km, p90 ${m.slope_p90_deg}°) intersects engagement swath.`,
        tone: m.route_class === 'MOUNTAIN_TRAIL' ? 'emerald' : 'cyan',
      });
      break;
    }
  }

  return out;
}

// ============================================================================
// 4. CAA WEI/WUV & CGSC FORCE EQUIVALENT (FE) MULTI-ECHELON UNIT TEMPLATES
//    (100 WUV = 1.00 FE Baseline Mechanized Battalion; ~33 WUV = 0.33 FE Mech Co)
// ============================================================================

export const BLUE_UNIT_TEMPLATES: CofmUnitTemplate[] = [
  // --- RECONNAISSANCE & SECURITY SQUADRON ---
  {
    id: 'BLUE_SQDN_1_303_CAV',
    faction: 'BLUE',
    name: '1-303 CAV Squadron (Full BCT Recon & Security Sqdn — 3× Cav Troops + LRAS3/TOW-2B/sUAS)',
    shortName: '1-303 CAV Sqdn (Full)',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'RECON_GSR',
    searchKeywords:
      '1-303 cav cavalry squadron recon reconnaissance scout screen security lras3 tow-2b itas javelin puma suas gsr 120mm 81st',
    doctrinalFrontageM: 3500,
    notes:
      'Brigade security & counter-recon squadron: 3× Cavalry Troops (18 Scout Sections + LRAS3, 12 TOW-2B ITAS, 18 Javelin CLUs), 6× 120mm Mortars, 9× Puma/Recon sUAS orbits.',
    subElements: [
      {
        id: 'sqdn_sct',
        label: 'Cavalry Scout Sections (LRAS3 / ENVG-B Thermal)',
        shortLabel: 'Scout Sec',
        authQty: 18,
        wuvPerItem: 1.22,
        domain: 'INF_MANEUVER',
        maxRangeKm: 5.0,
        isvHullPerItem: 1,
        maxSlopeDeg: 28,
        ammoCategory: 'SMALL_ARMS',
        ublRoundsPerItem: 100,
      },
      {
        id: 'sqdn_tow',
        label: 'BGM-71F TOW-2B Aero ITAS (3.75 km Top-Attack)',
        shortLabel: 'TOW-2B ITAS',
        authQty: 12,
        wuvPerItem: 2.25,
        domain: 'ARMOR_AT',
        maxRangeKm: 3.75,
        isvHullPerItem: 1,
        maxSlopeDeg: 26,
        ammoCategory: 'ATGM_MISSILE',
        ublRoundsPerItem: 6,
        antiArmorPk: 0.74,
      },
      {
        id: 'sqdn_jav',
        label: 'FGM-148 Javelin CLUs (2.5 km Top-Attack)',
        shortLabel: 'Javelin CLU',
        authQty: 18,
        wuvPerItem: 1.45,
        domain: 'ARMOR_AT',
        maxRangeKm: 2.5,
        maxSlopeDeg: 45,
        ammoCategory: 'ATGM_MISSILE',
        ublRoundsPerItem: 3,
        antiArmorPk: 0.78,
      },
      {
        id: 'sqdn_120',
        label: '120mm M120 Squadron Mortars (7.2 km)',
        shortLabel: '120mm Mtr',
        authQty: 6,
        wuvPerItem: 1.85,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 7.2,
        ammoCategory: 'MORTAR_ROUND',
        ublRoundsPerItem: 36,
      },
      {
        id: 'sqdn_suas',
        label: 'Squadron RQ-20 Puma / Troop Recon sUAS Orbits',
        shortLabel: 'Recon sUAS',
        authQty: 9,
        wuvPerItem: 0.85,
        domain: 'UAS_EW',
        maxRangeKm: 15.0,
      },
    ],
  },

  // --- NAMED 81ST MBCT COMPANIES ---
  ...[
    ['BLUE_CO_A_3_161', 'A Co, 3-161 IN (ISV Rifle Co)', 'A/3-161 IN (ISV)', 'a co alpha 3-161 161st'],
    ['BLUE_CO_B_3_161', 'B Co, 3-161 IN (ISV Rifle Co)', 'B/3-161 IN (ISV)', 'b co bravo 3-161 161st'],
    ['BLUE_CO_C_3_161', 'C Co, 3-161 IN (ISV Rifle Co)', 'C/3-161 IN (ISV)', 'c co charlie 3-161 161st'],
    ['BLUE_CO_A_1_161', 'A Co, 1-161 IN (ISV Rifle Co)', 'A/1-161 IN (ISV)', 'a co alpha 1-161 161st'],
    ['BLUE_CO_B_1_161', 'B Co, 1-161 IN (ISV Rifle Co)', 'B/1-161 IN (ISV)', 'b co bravo 1-161 161st'],
    ['BLUE_CO_C_1_161', 'C Co, 1-161 IN (ISV Rifle Co)', 'C/1-161 IN (ISV)', 'c co charlie 1-161 161st'],
    ['BLUE_CO_A_1_204', 'A Co, 1-204 IN (ISV Rifle Co)', 'A/1-204 IN (ISV)', 'a co alpha 1-204 204th'],
    ['BLUE_CO_ISV_GENERIC', 'ISV Rifle Co (81st MBCT TiC MTOE)', 'ISV Rifle Co', 'generic rifle company tic'],
  ].map(
    ([id, name, shortName, kw]): CofmUnitTemplate => ({
      id,
      faction: 'BLUE',
      name,
      shortName,
      echelon: 'COMPANY',
      categoryGroup: 'COMPANIES',
      roleCategory: 'INF_AT',
      searchKeywords: `${kw} infantry rifle isv javelin maaws carl-g m1301 dismount 81st`,
      doctrinalFrontageM: 900,
      notes: '9 Rifle Squads, 9 unarmored ISVs, 6 FGM-148 Javelin CLUs (18 missiles), 2 M240B/Carl-G Weapons Squads, 3 Co sUAS.',
      subElements: [
        {
          id: 'rifle_sq',
          label: 'Rifle Squads (9-man + MAAWS)',
          shortLabel: 'Rifle Sq',
          authQty: 9,
          wuvPerItem: 1.15,
          domain: 'INF_MANEUVER',
          maxRangeKm: 0.6,
          maxSlopeDeg: 45,
          ammoCategory: 'SMALL_ARMS',
          ublRoundsPerItem: 100,
        },
        {
          id: 'wpn_sq',
          label: 'Weapons Squads (2× M240L + Carl-G)',
          shortLabel: 'Wpn Sq',
          authQty: 3,
          wuvPerItem: 0.95,
          domain: 'INF_MANEUVER',
          maxRangeKm: 1.1,
          maxSlopeDeg: 45,
          ammoCategory: 'SMALL_ARMS',
          ublRoundsPerItem: 100,
        },
        {
          id: 'jav_clu',
          label: 'FGM-148 Javelin CLUs (2.5 km Top-Attack)',
          shortLabel: 'Javelin CLU',
          authQty: 6,
          wuvPerItem: 1.45,
          domain: 'ARMOR_AT',
          maxRangeKm: 2.5,
          maxSlopeDeg: 45,
          ammoCategory: 'ATGM_MISSILE',
          ublRoundsPerItem: 3,
          antiArmorPk: 0.78,
        },
        {
          id: 'isv_truck',
          label: 'M1301 Infantry Squad Vehicles (ISV)',
          shortLabel: 'ISVs',
          authQty: 9,
          wuvPerItem: 0.28,
          domain: 'INF_MANEUVER',
          maxRangeKm: 0.4,
          isvHullPerItem: 1,
          maxSlopeDeg: 26,
        },
        {
          id: 'co_suas',
          label: 'Company Short-Range Recon sUAS',
          shortLabel: 'Co sUAS',
          authQty: 3,
          wuvPerItem: 0.45,
          domain: 'UAS_EW',
          maxRangeKm: 5.0,
        },
      ],
    }),
  ),

  // --- NAMED MULTI-PURPOSE COMPANIES (MPC) ---
  ...[
    ['BLUE_MPC_3_161', '3-161 Multi-Purpose Co (MPC — Full)', '3-161 MPC', '3-161 mpc 161st'],
    ['BLUE_MPC_1_161', '1-161 Multi-Purpose Co (MPC — Full)', '1-161 MPC', '1-161 mpc 161st'],
    ['BLUE_MPC_1_204', '1-204 Multi-Purpose Co (MPC — Full)', '1-204 MPC', '1-204 mpc 204th'],
  ].map(
    ([id, name, shortName, kw]): CofmUnitTemplate => ({
      id,
      faction: 'BLUE',
      name,
      shortName,
      echelon: 'COMPANY',
      categoryGroup: 'COMPANIES',
      roleCategory: 'INF_AT',
      searchKeywords: `${kw} multi-purpose weapons anti-tank atgm javelin 81mm mortar lus switchblade scout recon`,
      doctrinalFrontageM: 1100,
      notes: 'TiC Battalion Anti-Armor/Fires/LUS engine: 9 Javelin AT Teams, 4× 81mm Mortars, 6× LUS/Switchblade Strike Teams, 3 Recon Squads.',
      subElements: [
        {
          id: 'mpc_jav',
          label: 'MPC Anti-Tank Teams (FGM-148 Javelin)',
          shortLabel: 'AT Jav Tm',
          authQty: 9,
          wuvPerItem: 1.55,
          domain: 'ARMOR_AT',
          maxRangeKm: 2.5,
          maxSlopeDeg: 45,
          ammoCategory: 'ATGM_MISSILE',
          ublRoundsPerItem: 4,
          antiArmorPk: 0.80,
        },
        {
          id: 'mpc_81mm',
          label: '81mm M252A2 Mortars (5.6 km)',
          shortLabel: '81mm Mtr',
          authQty: 4,
          wuvPerItem: 1.45,
          domain: 'INDIRECT_FIRES',
          maxRangeKm: 5.6,
          ammoCategory: 'MORTAR_ROUND',
          ublRoundsPerItem: 35,
        },
        {
          id: 'mpc_lus',
          label: 'LUS / Switchblade-600 Loitering Teams',
          shortLabel: 'LUS/SB-600',
          authQty: 6,
          wuvPerItem: 1.50,
          domain: 'UAS_EW',
          maxRangeKm: 15.0,
          ammoCategory: 'LOITERING_MUNITION',
          ublRoundsPerItem: 4,
          antiArmorPk: 0.68,
        },
        {
          id: 'mpc_recon',
          label: 'Bn Scout / Recon Squads',
          shortLabel: 'Recon Sq',
          authQty: 3,
          wuvPerItem: 1.10,
          domain: 'INF_MANEUVER',
          maxRangeKm: 3.5,
          maxSlopeDeg: 45,
          ammoCategory: 'SMALL_ARMS',
          ublRoundsPerItem: 100,
        },
        {
          id: 'mpc_isv',
          label: 'MPC Prime-Mover ISVs',
          shortLabel: 'ISVs',
          authQty: 12,
          wuvPerItem: 0.25,
          domain: 'INF_MANEUVER',
          maxRangeKm: 0.4,
          isvHullPerItem: 1,
          maxSlopeDeg: 26,
        },
      ],
    }),
  ),

  {
    id: 'BLUE_CO_MFRC',
    faction: 'BLUE',
    name: '81st Brigade MFRC (Multi-Functional Recon & EW Co)',
    shortName: '81st MFRC (Full)',
    echelon: 'COMPANY',
    categoryGroup: 'COMPANIES',
    roleCategory: 'RECON_GSR',
    searchKeywords:
      'mfrc multi-functional recon reconnaissance scout sniper lras3 ew tls-bct sigint jamming cema suas isr screen brigade',
    doctrinalFrontageM: 2200,
    notes: 'Brigade deep eyes & CEMA: 6 Recon/Sniper Sections, 3 TLS-BCT EW/SIGINT Teams, 4 Medium sUAS, 4 Javelin CLUs.',
    subElements: [
      {
        id: 'mfrc_rec',
        label: 'Deep Recon & LRAS3/Sniper Sections',
        shortLabel: 'Recon Sec',
        authQty: 6,
        wuvPerItem: 1.25,
        domain: 'INF_MANEUVER',
        maxRangeKm: 6.0,
        maxSlopeDeg: 45,
        ammoCategory: 'SMALL_ARMS',
        ublRoundsPerItem: 100,
      },
      {
        id: 'mfrc_tls',
        label: 'TLS-BCT EW / SIGINT Jamming Teams',
        shortLabel: 'TLS-BCT EW',
        authQty: 3,
        wuvPerItem: 2.10,
        domain: 'UAS_EW',
        maxRangeKm: 15.0,
      },
      {
        id: 'mfrc_uas',
        label: 'Medium Recon / Target-Acq sUAS Orbits',
        shortLabel: 'Med sUAS',
        authQty: 4,
        wuvPerItem: 1.35,
        domain: 'UAS_EW',
        maxRangeKm: 20.0,
      },
      {
        id: 'mfrc_jav',
        label: 'FGM-148 Javelin Self-Protection CLUs',
        shortLabel: 'Javelin CLU',
        authQty: 4,
        wuvPerItem: 1.45,
        domain: 'ARMOR_AT',
        maxRangeKm: 2.5,
        ammoCategory: 'ATGM_MISSILE',
        ublRoundsPerItem: 3,
        antiArmorPk: 0.78,
      },
      {
        id: 'mfrc_isv',
        label: 'MFRC Mobility ISVs',
        shortLabel: 'ISVs',
        authQty: 10,
        wuvPerItem: 0.25,
        domain: 'INF_MANEUVER',
        maxRangeKm: 0.4,
        isvHullPerItem: 1,
        maxSlopeDeg: 26,
      },
    ],
  },

  {
    id: 'BLUE_TRP_LIGHT_CAV',
    faction: 'BLUE',
    name: 'Light Cavalry Troop (Scouts + TOW-2B + Javelin)',
    shortName: 'Light Cav Troop',
    echelon: 'COMPANY',
    categoryGroup: 'COMPANIES',
    roleCategory: 'RECON_GSR',
    searchKeywords: 'cavalry cav troop 1-303 recon reconnaissance scout screen tow-2b itas javelin 120mm lras3',
    doctrinalFrontageM: 1800,
    notes: 'Mounted/dismounted screen troop: 6 Scout Sections, 4 TOW-2B ITAS (3.75–4.2 km), 6 Javelin CLUs, 2× 120mm Mortars.',
    subElements: [
      {
        id: 'cav_sct',
        label: 'Cavalry Scout Sections',
        shortLabel: 'Scout Sec',
        authQty: 6,
        wuvPerItem: 1.20,
        domain: 'INF_MANEUVER',
        maxRangeKm: 4.5,
        isvHullPerItem: 1,
        ammoCategory: 'SMALL_ARMS',
        ublRoundsPerItem: 100,
      },
      {
        id: 'cav_tow',
        label: 'BGM-71F TOW-2B Aero ITAS (3.75 km Top-Attack)',
        shortLabel: 'TOW-2B ITAS',
        authQty: 4,
        wuvPerItem: 2.25,
        domain: 'ARMOR_AT',
        maxRangeKm: 3.75,
        ammoCategory: 'ATGM_MISSILE',
        ublRoundsPerItem: 6,
        antiArmorPk: 0.74,
      },
      {
        id: 'cav_jav',
        label: 'FGM-148 Javelin CLUs',
        shortLabel: 'Javelin CLU',
        authQty: 6,
        wuvPerItem: 1.45,
        domain: 'ARMOR_AT',
        maxRangeKm: 2.5,
        ammoCategory: 'ATGM_MISSILE',
        ublRoundsPerItem: 3,
        antiArmorPk: 0.78,
      },
      {
        id: 'cav_120',
        label: '120mm M120 Mortars (7.2 km)',
        shortLabel: '120mm Mtr',
        authQty: 2,
        wuvPerItem: 1.85,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 7.2,
        ammoCategory: 'MORTAR_ROUND',
        ublRoundsPerItem: 36,
      },
    ],
  },

  {
    id: 'BLUE_CO_M1A2_ATTACHED',
    faction: 'BLUE',
    name: 'Attached M1A2 SEPv3 Armor Co (14 Tanks — Div "What-If")',
    shortName: 'M1A2 SEPv3 Co (14×)',
    echelon: 'COMPANY',
    categoryGroup: 'COMPANIES',
    roleCategory: 'ARMOR_MECH',
    searchKeywords: 'armor tank m1a2 sepv3 abrams mbt heavy trophy what-if division attached',
    doctrinalFrontageM: 1200,
    notes: 'Division heavy armor attachment: 14× M1A2 SEPv3 Abrams MBTs (4.0 km M829A4 / AMP + Trophy APS).',
    subElements: [
      {
        id: 'm1a2_mbt',
        label: 'M1A2 SEPv3 Abrams MBTs (120mm + Trophy)',
        shortLabel: 'M1A2 MBT',
        authQty: 14,
        wuvPerItem: 3.65,
        domain: 'ARMOR_AT',
        maxRangeKm: 4.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 25,
        ammoCategory: 'TANK_MAIN_GUN',
        ublRoundsPerItem: 28,
        antiArmorPk: 0.72,
      },
    ],
  },

  // --- WHOLE BLUE BATTALIONS (MULTI-ECHELON SYMMETRY) ---
  ...[
    ['BLUE_BN_3_161_IN', '3-161 IN Bn (Full ISV Infantry Bn + MPC + 120mm)', '3-161 IN Bn (Full)', '3-161 in bn 161st dark rifles'],
    ['BLUE_BN_1_161_IN', '1-161 IN Bn (Full ISV Infantry Bn + MPC + 120mm)', '1-161 IN Bn (Full)', '1-161 in bn 161st'],
    ['BLUE_BN_1_204_IN', '1-204 IN Bn (Full ISV Infantry Bn + MPC + 120mm)', '1-204 IN Bn (Full)', '1-204 in bn 204th'],
  ].map(
    ([id, name, shortName, kw]): CofmUnitTemplate => ({
      id,
      faction: 'BLUE',
      name,
      shortName,
      echelon: 'BATTALION',
      categoryGroup: 'BATTALIONS',
      roleCategory: 'INF_AT',
      searchKeywords: `${kw} infantry battalion isv javelin mpc 81mm 120mm lus rifle`,
      doctrinalFrontageM: 2200,
      notes: '3× ISV Rifle Cos + 1× Multi-Purpose Co (MPC) + HHC 120mm Mortar & Scout Platoons.',
      subElements: [
        {
          id: 'bn_rifle_sq',
          label: 'Rifle & Weapons Squads (3× Rifle Cos)',
          shortLabel: 'Inf Squads',
          authQty: 36,
          wuvPerItem: 1.10,
          domain: 'INF_MANEUVER',
          maxRangeKm: 0.8,
          maxSlopeDeg: 45,
          ammoCategory: 'SMALL_ARMS',
          ublRoundsPerItem: 100,
        },
        {
          id: 'bn_jav',
          label: 'FGM-148 Javelin CLUs (Rifle Cos + MPC AT Plt)',
          shortLabel: 'Javelin CLU',
          authQty: 27,
          wuvPerItem: 1.48,
          domain: 'ARMOR_AT',
          maxRangeKm: 2.5,
          maxSlopeDeg: 45,
          ammoCategory: 'ATGM_MISSILE',
          ublRoundsPerItem: 3,
          antiArmorPk: 0.78,
        },
        {
          id: 'bn_mtrs',
          label: '81mm & 120mm Battalion Mortars',
          shortLabel: '81/120 Mtr',
          authQty: 8,
          wuvPerItem: 1.65,
          domain: 'INDIRECT_FIRES',
          maxRangeKm: 7.2,
          ammoCategory: 'MORTAR_ROUND',
          ublRoundsPerItem: 36,
        },
        {
          id: 'bn_lus',
          label: 'MPC LUS / Switchblade-600 Strike Teams',
          shortLabel: 'LUS/SB-600',
          authQty: 6,
          wuvPerItem: 1.50,
          domain: 'UAS_EW',
          maxRangeKm: 15.0,
          ammoCategory: 'LOITERING_MUNITION',
          ublRoundsPerItem: 4,
          antiArmorPk: 0.68,
        },
        {
          id: 'bn_isv',
          label: 'Battalion M1301 ISV Fleet',
          shortLabel: 'ISVs',
          authQty: 43,
          wuvPerItem: 0.24,
          domain: 'INF_MANEUVER',
          maxRangeKm: 0.4,
          isvHullPerItem: 1,
          maxSlopeDeg: 26,
        },
        {
          id: 'bn_suas',
          label: 'Bn / Co Recon sUAS Orbits',
          shortLabel: 'sUAS',
          authQty: 12,
          wuvPerItem: 0.45,
          domain: 'UAS_EW',
          maxRangeKm: 8.0,
        },
      ],
    }),
  ),

  {
    id: 'BLUE_BN_2_146_FA',
    faction: 'BLUE',
    name: '2-146 FA Bn (Full DS Artillery Bn — 18× 155mm M777A2)',
    shortName: '2-146 FA Bn (18 Guns)',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'FIRES_MRL',
    searchKeywords: '2-146 fa field artillery battalion howitzer 155mm m777a2 excalibur fascam tpq-53 radar counterfire fires',
    doctrinalFrontageM: 2200,
    notes: '3× Firing Batteries (A/B/C 2-146 FA, 18× M777A2 155mm towed howitzers + AN/TPQ-53 radar; 210s towed limber exposure).',
    subElements: [
      {
        id: 'fa_bn_m777',
        label: '155mm M777A2 Towed Howitzers (24–30 km / Excalibur)',
        shortLabel: 'M777A2 155',
        authQty: 18,
        wuvPerItem: 2.65,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 30.0,
        isTowedArtillery: true,
        ammoCategory: 'ARTILLERY_ROUND',
        ublRoundsPerItem: 45,
        antiArmorPk: 0.14,
      },
      {
        id: 'fa_bn_tpq53',
        label: 'AN/TPQ-53 Counterfire Radars',
        shortLabel: 'TPQ-53 CBR',
        authQty: 2,
        wuvPerItem: 1.80,
        domain: 'UAS_EW',
        maxRangeKm: 35.0,
      },
    ],
  },

  {
    id: 'BLUE_BN_DIV_HIMARS',
    faction: 'BLUE',
    name: 'Div HIMARS / MLRS Rocket Bn (18× M142 Launchers)',
    shortName: 'Div HIMARS Bn (18×)',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'FIRES_MRL',
    searchKeywords: 'himars mlrs m142 gmlrs rocket artillery mrl deep strike fires battalion',
    doctrinalFrontageM: 2200,
    notes: 'Division GMLRS precision deep-strike battalion (70+ km range, <45s shoot-and-scoot).',
    subElements: [
      {
        id: 'himars_bn_lnch',
        label: 'M142 HIMARS Launchers (6× GMLRS Pod)',
        shortLabel: 'HIMARS',
        authQty: 18,
        wuvPerItem: 4.20,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 70.0,
        ammoCategory: 'ARTILLERY_ROUND',
        ublRoundsPerItem: 12,
        antiArmorPk: 0.42,
      },
    ],
  },

  // --- BLUE FIRING BATTERIES ---
  {
    id: 'BLUE_BTRY_105_M119',
    faction: 'BLUE',
    name: '2-146 FA Battery (105mm M119A3 — 6 Tubes)',
    shortName: '105mm M119A3 Btry',
    echelon: 'BATTERY',
    categoryGroup: 'BATTERIES',
    roleCategory: 'FIRES_MRL',
    searchKeywords: '2-146 fa battery artillery 105mm m119a3 howitzer towed fires',
    doctrinalFrontageM: 600,
    notes: '6× towed M119A3 105mm howitzers (11.5–19.5 km high-rate responsive direct support; 150s towed limber).',
    subElements: [
      {
        id: 'm119_tube',
        label: '105mm M119A3 Towed Howitzers',
        shortLabel: 'M119A3 105',
        authQty: 6,
        wuvPerItem: 1.95,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 14.0,
        isTowedArtillery: true,
        ammoCategory: 'ARTILLERY_ROUND',
        ublRoundsPerItem: 60,
        antiArmorPk: 0.06,
      },
    ],
  },

  {
    id: 'BLUE_BTRY_155_M777',
    faction: 'BLUE',
    name: 'A/2-146 FA Battery (155mm M777A2 — 6 Tubes · Excalibur/FASCAM)',
    shortName: '155mm M777A2 Btry',
    echelon: 'BATTERY',
    categoryGroup: 'BATTERIES',
    roleCategory: 'FIRES_MRL',
    searchKeywords: 'a/2-146 2-146 fa battery artillery 155mm m777a2 howitzer excalibur fascam raams fires',
    doctrinalFrontageM: 750,
    notes: '6× towed M777A2 155mm howitzers firing HE, DPICM, RAAMS/ADAM FASCAM & Excalibur (210s towed limber exposure).',
    subElements: [
      {
        id: 'm777_tube',
        label: '155mm M777A2 Towed Howitzers',
        shortLabel: 'M777A2 155',
        authQty: 6,
        wuvPerItem: 2.65,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 30.0,
        isTowedArtillery: true,
        ammoCategory: 'ARTILLERY_ROUND',
        ublRoundsPerItem: 45,
        antiArmorPk: 0.14,
      },
    ],
  },

  // --- PARTIAL SUB-UNIT ATTACHMENTS & SLICES ---
  {
    id: 'BLUE_PLT_MPC_JAV',
    faction: 'BLUE',
    name: '+ MPC Anti-Tank Platoon (9× Javelin CLUs)',
    shortName: '+ MPC Javelin Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'INF_AT',
    searchKeywords: 'mpc anti-tank atgm javelin clu platoon armor hunter slice',
    doctrinalFrontageM: 350,
    notes: 'Dedicated battalion anti-armor attachment: 9× FGM-148 Javelin CLUs (36 missiles) + 4 mobility ISVs.',
    subElements: [
      {
        id: 'plt_jav',
        label: 'FGM-148 Javelin CLUs (2.5 km)',
        shortLabel: 'Javelin CLU',
        authQty: 9,
        wuvPerItem: 1.55,
        domain: 'ARMOR_AT',
        maxRangeKm: 2.5,
        maxSlopeDeg: 45,
        ammoCategory: 'ATGM_MISSILE',
        ublRoundsPerItem: 4,
        antiArmorPk: 0.80,
      },
      {
        id: 'plt_jav_isv',
        label: 'AT Platoon ISVs',
        shortLabel: 'ISVs',
        authQty: 4,
        wuvPerItem: 0.25,
        domain: 'INF_MANEUVER',
        maxRangeKm: 0.4,
        isvHullPerItem: 1,
      },
    ],
  },

  {
    id: 'BLUE_PLT_MPC_81MM',
    faction: 'BLUE',
    name: '+ MPC 81mm Mortar Platoon (4× M252 Tubes)',
    shortName: '+ 81mm Mortar Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'FIRES_MRL',
    searchKeywords: 'mpc 81mm m252 mortar platoon indirect fires smoke',
    doctrinalFrontageM: 350,
    notes: '4× 81mm M252A2 mortars (5.6 km responsive high-angle suppression & smoke).',
    subElements: [
      {
        id: 'plt_81mm',
        label: '81mm M252A2 Mortars (5.6 km)',
        shortLabel: '81mm Mtr',
        authQty: 4,
        wuvPerItem: 1.45,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 5.6,
        ammoCategory: 'MORTAR_ROUND',
        ublRoundsPerItem: 35,
      },
    ],
  },

  {
    id: 'BLUE_SEC_120MM_MTR',
    faction: 'BLUE',
    name: '+ HHC 120mm Mortar Section (2× M120 Tubes)',
    shortName: '+ 120mm Mortar Sec',
    echelon: 'SECTION',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'FIRES_MRL',
    searchKeywords: 'hhc 120mm m120 heavy mortar section indirect fires',
    doctrinalFrontageM: 350,
    notes: '2× 120mm M120 heavy mortars (7.2 km HE/WP/Illum).',
    subElements: [
      {
        id: 'sec_120mm',
        label: '120mm M120 Mortars (7.2 km)',
        shortLabel: '120mm Mtr',
        authQty: 2,
        wuvPerItem: 1.85,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 7.2,
        ammoCategory: 'MORTAR_ROUND',
        ublRoundsPerItem: 38,
      },
    ],
  },

  {
    id: 'BLUE_PLT_MPC_LUS',
    faction: 'BLUE',
    name: '+ MPC Lethal Uncrewed Systems (LUS / Switchblade) Plt',
    shortName: '+ MPC LUS/FPV Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'AVN_UAS',
    searchKeywords: 'mpc lus lethal uncrewed switchblade-600 fpv loitering munition drone uas strike',
    doctrinalFrontageM: 350,
    notes: '6× Switchblade-600 / FPV NLOS top-attack strike teams (15 km reach behind reverse-slope defilade).',
    subElements: [
      {
        id: 'plt_lus',
        label: 'Switchblade-600 / FPV Strike Teams',
        shortLabel: 'LUS/SB-600',
        authQty: 6,
        wuvPerItem: 1.55,
        domain: 'UAS_EW',
        maxRangeKm: 15.0,
        ammoCategory: 'LOITERING_MUNITION',
        ublRoundsPerItem: 4,
        antiArmorPk: 0.68,
      },
      {
        id: 'plt_lus_suas',
        label: 'Hunter-Spotter Recon sUAS',
        shortLabel: 'Spot sUAS',
        authQty: 3,
        wuvPerItem: 0.60,
        domain: 'UAS_EW',
        maxRangeKm: 12.0,
      },
    ],
  },

  {
    id: 'BLUE_PLT_SCOUT',
    faction: 'BLUE',
    name: '+ Battalion Scout Platoon (3× Recon Squads + Javelin)',
    shortName: '+ Bn Scout Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'RECON_GSR',
    searchKeywords: 'scout platoon recon reconnaissance sniper lras3 thermal screen javelin 161 204',
    doctrinalFrontageM: 600,
    notes: 'Forward counter-recon screen unlocking RAND Arroyo NTC "Seeing First" advantage.',
    subElements: [
      {
        id: 'sct_sq',
        label: 'Bn Scout Squads (LRAS3 / Thermal)',
        shortLabel: 'Scout Sq',
        authQty: 3,
        wuvPerItem: 1.25,
        domain: 'INF_MANEUVER',
        maxRangeKm: 4.5,
        maxSlopeDeg: 45,
        ammoCategory: 'SMALL_ARMS',
        ublRoundsPerItem: 100,
      },
      {
        id: 'sct_jav',
        label: 'Scout FGM-148 Javelin CLUs',
        shortLabel: 'Javelin CLU',
        authQty: 3,
        wuvPerItem: 1.45,
        domain: 'ARMOR_AT',
        maxRangeKm: 2.5,
        ammoCategory: 'ATGM_MISSILE',
        ublRoundsPerItem: 3,
        antiArmorPk: 0.78,
      },
    ],
  },

  {
    id: 'BLUE_SLICE_MFRC_EW',
    faction: 'BLUE',
    name: '+ MFRC EW / TLS-BCT & Puma Recon Slice',
    shortName: '+ MFRC EW/UAS Slice',
    echelon: 'SECTION',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'RECON_GSR',
    searchKeywords: 'mfrc recon reconnaissance ew tls-bct jamming sigint cema puma suas slice',
    doctrinalFrontageM: 500,
    notes: '2× TLS-BCT CEMA jamming teams + 2× Puma slant EO/IR orbits.',
    subElements: [
      {
        id: 'sl_tls',
        label: 'TLS-BCT EW / SIGINT Jamming Teams',
        shortLabel: 'TLS-BCT EW',
        authQty: 2,
        wuvPerItem: 2.10,
        domain: 'UAS_EW',
        maxRangeKm: 15.0,
      },
      {
        id: 'sl_puma',
        label: 'RQ-20 Puma Slant EO/IR Orbits',
        shortLabel: 'Puma sUAS',
        authQty: 2,
        wuvPerItem: 1.35,
        domain: 'UAS_EW',
        maxRangeKm: 20.0,
      },
    ],
  },

  {
    id: 'BLUE_PLT_898_SAPPER',
    faction: 'BLUE',
    name: '+ 898th BEB Sapper / Obstacle Platoon',
    shortName: '+ 898th BEB Sappers',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'EW_ADA_ENGR',
    searchKeywords: '898 898th beb combat engineer sapper breach obstacle wire mine miclic demo',
    doctrinalFrontageM: 400,
    notes: '3× Combat Engineer Sapper Squads (obstacle emplacement, MICLIC/breach & cratering demo).',
    subElements: [
      {
        id: 'beb_sap',
        label: '898th BEB Sapper Squads (Demo / Breach / Wire)',
        shortLabel: 'Sapper Sq',
        authQty: 3,
        wuvPerItem: 1.65,
        domain: 'INF_MANEUVER',
        maxRangeKm: 0.8,
        maxSlopeDeg: 45,
        ammoCategory: 'SMALL_ARMS',
        ublRoundsPerItem: 100,
      },
    ],
  },

  {
    id: 'BLUE_SLICE_1_229_AWT',
    faction: 'BLUE',
    name: '+ 1-229 AVN Attack Weapons Team (2× AH-64E Apache)',
    shortName: '+ 1-229 AVN AWT (2×)',
    echelon: 'SECTION',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'AVN_UAS',
    searchKeywords: '1-229 avn aviation awt ah-64e apache attack helicopter gunship rotary hellfire jagm',
    doctrinalFrontageM: 1200,
    notes: '2× AH-64E Guardian Apaches firing AGM-179 JAGM / Hellfire (8.0 km standoff; vulnerable if Red HQ-17A/SA-22 SHORAD unjammed).',
    subElements: [
      {
        id: 'ah64_awt',
        label: 'AH-64E Apache Helicopters (8× JAGM/Hellfire + 30mm)',
        shortLabel: 'AH-64E',
        authQty: 2,
        wuvPerItem: 6.20,
        domain: 'ARMOR_AT',
        maxRangeKm: 8.0,
        ammoCategory: 'ATGM_MISSILE',
        ublRoundsPerItem: 8,
        antiArmorPk: 0.82,
        isRotaryAttackAvn: true,
      },
    ],
  },

  {
    id: 'BLUE_PLT_M1A2_SLICE',
    faction: 'BLUE',
    name: '+ Attached M1A2 SEPv3 Tank Platoon (4× Abrams)',
    shortName: '+ M1A2 Tank Plt (4×)',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'ARMOR_MECH',
    searchKeywords: 'm1a2 sepv3 abrams tank platoon armor heavy mbt attached',
    doctrinalFrontageM: 500,
    notes: '4× M1A2 SEPv3 Abrams MBTs attached as mobile counterattack reserve.',
    subElements: [
      {
        id: 'plt_m1a2',
        label: 'M1A2 SEPv3 Abrams MBTs',
        shortLabel: 'M1A2 MBT',
        authQty: 4,
        wuvPerItem: 3.65,
        domain: 'ARMOR_AT',
        maxRangeKm: 4.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 25,
        ammoCategory: 'TANK_MAIN_GUN',
        ublRoundsPerItem: 28,
        antiArmorPk: 0.72,
      },
    ],
  },

  {
    id: 'BLUE_SLICE_HIMARS',
    faction: 'BLUE',
    name: '+ Div HIMARS GMLRS Slice (2× M142 Launchers)',
    shortName: '+ Div HIMARS Slice',
    echelon: 'SECTION',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'FIRES_MRL',
    searchKeywords: 'himars m142 gmlrs rocket artillery deep strike counter-battery fires slice',
    doctrinalFrontageM: 600,
    notes: '2× M142 HIMARS launchers dedicated for counter-battery / ICP/INEW high-payoff targets.',
    subElements: [
      {
        id: 'sl_himars',
        label: 'M142 HIMARS Launchers (6× GMLRS Rockets)',
        shortLabel: 'HIMARS',
        authQty: 2,
        wuvPerItem: 4.20,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 70.0,
        ammoCategory: 'ARTILLERY_ROUND',
        ublRoundsPerItem: 12,
        antiArmorPk: 0.42,
      },
    ],
  },

  {
    id: 'BLUE_SLICE_MSHORAD_CUAS',
    faction: 'BLUE',
    name: '+ Div M-SHORAD / Avenger C-UAS Plt (4× M-SHORAD + Stinger Teams)',
    shortName: '+ Div M-SHORAD / Avenger Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'EW_ADA_ENGR',
    searchKeywords:
      'm-shorad shorad avenger stinger ada air defense c-uas counter-uas sam stryker loitering lancet ch-901 helicopter cas',
    doctrinalFrontageM: 600,
    notes:
      '4× Stryker M-SHORAD / AN/TWQ-1 Avenger air-defense vehicles (FIM-92 Stinger + 30mm XM914 proximity C-UAS + MHR radar) + 2× dismounted Stinger MANPADS teams damping Red loitering munitions (0.76×), Ka-52/WZ-10 gunships, and CAS.',
    subElements: [
      {
        id: 'blue_mshorad_veh',
        label: 'M-SHORAD / Avenger Air-Defense Vehicles (Stinger + 30mm C-UAS)',
        shortLabel: 'M-SHORAD',
        authQty: 4,
        wuvPerItem: 1.85,
        domain: 'UAS_EW',
        maxRangeKm: 8.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 20,
      },
      {
        id: 'blue_stinger_tm',
        label: 'FIM-92 Stinger MANPADS C-UAS Teams (6.0 km)',
        shortLabel: 'Stinger Tm',
        authQty: 2,
        wuvPerItem: 0.90,
        domain: 'UAS_EW',
        maxRangeKm: 6.0,
        maxSlopeDeg: 45,
      },
    ],
  },

  {
    id: 'BLUE_SLICE_JOINT_CAS',
    faction: 'BLUE',
    name: '+ Joint CAS Sortie (2× A-10C / F-35A)',
    shortName: '+ Joint CAS Sortie (2×)',
    echelon: 'SECTION',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'AVN_UAS',
    searchKeywords:
      'joint cas close air support sortie fixed-wing aircraft aviation a-10 a-10c warthog f-35 f-35a gbu maverick jtac strike',
    doctrinalFrontageM: 1800,
    notes:
      'TRAC-calibrated 2-ship fixed-wing Joint CAS sortie (2× A-10C / F-35A w/ JTAC terminal control, AGM-65 Maverick & GBU-39/53 precision anti-armor strike; ~0.22 FE raw; damped by Red SHORAD & <1.5km dust/>25kt wind; excluded from ground maneuver hull attrition).',
    subElements: [
      {
        id: 'blue_cas_flight',
        label: 'A-10C / F-35A Joint CAS Aircraft (AGM-65 Maverick / GBU-53)',
        shortLabel: 'A-10C/F-35A',
        authQty: 2,
        wuvPerItem: 11.00,
        domain: 'UAS_EW',
        maxRangeKm: 35.0,
        isFixedWingCas: true,
        casAntiArmorKillsPerItem: 3.1,
      },
    ],
  },
];

// ============================================================================
// RED OLVANA · OPAA (ATP 7-100.3) MULTI-ECHELON UNIT TEMPLATES
// ============================================================================

export const OLVANA_UNIT_TEMPLATES: CofmUnitTemplate[] = [
  // --- OPAA RECONNAISSANCE BATTALIONS ---
  {
    id: 'OLV_BN_DIV_RECON',
    faction: 'OLVANA',
    name: 'Div Recon Bde — Deep Recon Bn (10–20km Deep Screen · ZBL-08/CSK-181 + JY-17A/BS-903A GSR + BZK-005)',
    shortName: 'OPAA Deep Recon Bn',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'RECON_GSR',
    searchKeywords:
      'div recon bde deep reconnaissance battalion gsr radar jy-17a bs-903a bzk-005 zbl-08 csk-181 screen scout lrs opaa',
    doctrinalFrontageM: 3200,
    notes:
      'Operational deep-reconnaissance battalion (10–20 km forward of CAB main body): ZBL-08 & CSK-181 Mast-GSR vehicles, JY-17A/BS-903A ground surveillance radars, LRS foot OPs, and BZK-005 long-endurance UAS.',
    subElements: [
      {
        id: 'olv_dr_zbl',
        label: 'ZBL-08 8×8 Armored Recon Vehicles (30mm + Mast EO/GSR · ≤18°)',
        shortLabel: 'ZBL-08 Rec',
        authQty: 12,
        wuvPerItem: 2.10,
        domain: 'ARMOR_AT',
        maxRangeKm: 3.5,
        armoredHullPerItem: 1,
        maxSlopeDeg: 18,
      },
      {
        id: 'olv_dr_csk',
        label: 'CSK-181 4×4 Recon & JY-17A / BS-903A Mast-GSR Vehicles',
        shortLabel: 'CSK/JY-17A',
        authQty: 16,
        wuvPerItem: 1.25,
        domain: 'UAS_EW',
        maxRangeKm: 18.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 30,
      },
      {
        id: 'olv_dr_lrs',
        label: 'Deep LRS / Crag OP Teams (ST-312 GSR + HJ-12)',
        shortLabel: 'LRS/ST-312',
        authQty: 12,
        wuvPerItem: 1.15,
        domain: 'INF_MANEUVER',
        maxRangeKm: 3.5,
        maxSlopeDeg: 45,
      },
      {
        id: 'olv_dr_bzk',
        label: 'BZK-005 / ASN-209 Deep ISR & Target-Cueing UAS Orbits',
        shortLabel: 'BZK-005 UAS',
        authQty: 4,
        wuvPerItem: 1.95,
        domain: 'UAS_EW',
        maxRangeKm: 40.0,
      },
    ],
  },

  {
    id: 'OLV_BN_CAB_RECON',
    faction: 'OLVANA',
    name: '62nd CAB Reconnaissance Bn (Armed Recon + JY-17A Technical Sensor + ASN-209 UAS Cos)',
    shortName: '62nd CAB Recon Bn',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'RECON_GSR',
    searchKeywords:
      '62nd cab reconnaissance recon battalion armed jy-17a st-312 gsr radar technical sensor asn-209 uas scout opaa',
    doctrinalFrontageM: 2600,
    notes:
      'ATP 7-100.3 CAB organic intelligence/recon battalion: 2× Armed Recon Cos (ZBD-04A/ZBL-08/CSK-181), 1× Technical Sensor Co (JY-17A/ST-312 GSR & SIGINT), and 1× ASN-209 Tactical UAS Co.',
    subElements: [
      {
        id: 'olv_cr_ifv',
        label: 'ZBD-04A / ZBL-08 Armed Recon Vehicles (Mast-GSR + 30mm)',
        shortLabel: 'Armed Rec IFV',
        authQty: 16,
        wuvPerItem: 2.25,
        domain: 'ARMOR_AT',
        maxRangeKm: 4.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 24,
      },
      {
        id: 'olv_cr_csk',
        label: 'CSK-181 Scout & JY-17A Mast-GSR Technical Sensor Vehicles',
        shortLabel: 'CSK/JY-17A',
        authQty: 12,
        wuvPerItem: 1.30,
        domain: 'UAS_EW',
        maxRangeKm: 18.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 30,
      },
      {
        id: 'olv_cr_sct',
        label: 'CAB Scout / ST-312 Foot-OP Squads + HJ-12',
        shortLabel: 'Scout/ST-312',
        authQty: 12,
        wuvPerItem: 1.10,
        domain: 'INF_MANEUVER',
        maxRangeKm: 3.5,
        maxSlopeDeg: 45,
      },
      {
        id: 'olv_cr_uas',
        label: 'ASN-209 / CH-901 Recon & Target-Acq UAS Orbits',
        shortLabel: 'ASN-209 UAS',
        authQty: 6,
        wuvPerItem: 1.65,
        domain: 'UAS_EW',
        maxRangeKm: 30.0,
      },
    ],
  },

  // --- OPAA BATTALIONS ---
  {
    id: 'OLV_BN_62_1_MED_CAB',
    faction: 'OLVANA',
    name: '62-1 Medium CAB (Full ZBL-08 8×8 Maneuver Bn)',
    shortName: '62-1 Med CAB (Bn)',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'ARMOR_MECH',
    searchKeywords: '62-1 medium cab zbl-08 8x8 wheeled ifv mechanized maneuver battalion pll-05 hj-12 opaa',
    doctrinalFrontageM: 2200,
    notes: '4× ZBL-08 8×8 Med Mech Cos (40× ZBL-08, ≤18° wheeled slope cap) + Firepower Co (6× PLL-05 120mm + HJ-12).',
    subElements: [
      {
        id: 'olv_m_zbl08',
        label: 'ZBL-08 8×8 Wheeled IFVs (30mm + HJ-73D · ≤18°)',
        shortLabel: 'ZBL-08 8×8',
        authQty: 40,
        wuvPerItem: 2.05,
        domain: 'ARMOR_AT',
        maxRangeKm: 3.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 18,
      },
      {
        id: 'olv_m_sq',
        label: 'OPAA Mechanized Rifle Squads',
        shortLabel: 'Mech Sq',
        authQty: 36,
        wuvPerItem: 0.90,
        domain: 'INF_MANEUVER',
        maxRangeKm: 0.6,
        maxSlopeDeg: 40,
      },
      {
        id: 'olv_m_hj12',
        label: 'HJ-12 Fire-and-Forget Top-Attack ATGMs (2.5–4 km)',
        shortLabel: 'HJ-12 ATGM',
        authQty: 18,
        wuvPerItem: 1.25,
        domain: 'ARMOR_AT',
        maxRangeKm: 3.5,
      },
      {
        id: 'olv_m_pll05',
        label: 'PLL-05 120mm Gun-Mortar Carriers (9.0 km)',
        shortLabel: 'PLL-05 120',
        authQty: 6,
        wuvPerItem: 1.95,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 9.0,
        armoredHullPerItem: 1,
      },
      {
        id: 'olv_m_uas',
        label: 'CAB Recon / CH-901 Loitering Section',
        shortLabel: 'CH-901/UAS',
        authQty: 6,
        wuvPerItem: 1.15,
        domain: 'UAS_EW',
        maxRangeKm: 15.0,
      },
    ],
  },

  {
    id: 'OLV_BN_62_2_HVY_CAB',
    faction: 'OLVANA',
    name: '62-2 Heavy CAB (Full ZTZ-99A + ZBD-04A Maneuver Bn)',
    shortName: '62-2 Hvy CAB (Bn)',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'ARMOR_MECH',
    searchKeywords: '62-2 heavy cab ztz-99a tank mbt zbd-04a tracked ifv armor mechanized battalion plz-07 opaa',
    doctrinalFrontageM: 2200,
    notes: '2× ZTZ-99A Heavy Tank Cos (20× MBTs, 5.0 km GLATGM) + 2× ZBD-04A Heavy IFV Cos (20× IFVs) + PLZ-07/PLL-05 Fires.',
    subElements: [
      {
        id: 'olv_h_ztz99a',
        label: 'ZTZ-99A Heavy MBTs (125mm + 5km GLATGM + JD-3)',
        shortLabel: 'ZTZ-99A MBT',
        authQty: 20,
        wuvPerItem: 3.55,
        domain: 'ARMOR_AT',
        maxRangeKm: 5.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 28,
      },
      {
        id: 'olv_h_zbd04a',
        label: 'ZBD-04A Heavy Tracked IFVs (100mm/30mm + ATGM)',
        shortLabel: 'ZBD-04A IFV',
        authQty: 20,
        wuvPerItem: 2.55,
        domain: 'ARMOR_AT',
        maxRangeKm: 4.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 28,
      },
      {
        id: 'olv_h_sq',
        label: 'Armored Infantry Squads + HJ-12',
        shortLabel: 'Mech Sq',
        authQty: 18,
        wuvPerItem: 1.05,
        domain: 'INF_MANEUVER',
        maxRangeKm: 2.5,
      },
      {
        id: 'olv_h_fires',
        label: 'PLZ-07 / PLL-05 120/122mm SP Battery',
        shortLabel: 'SP 120/122',
        authQty: 6,
        wuvPerItem: 2.15,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 18.0,
        armoredHullPerItem: 1,
      },
    ],
  },

  {
    id: 'OLV_BN_62_3_MTN_CAB',
    faction: 'OLVANA',
    name: '62-3 Light / Mountain CAB (ZTQ-15 ≤32° + CSK-181 Bn)',
    shortName: '62-3 Light/Mtn CAB',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'INF_AT',
    searchKeywords: '62-3 light mountain cab ztq-15 light tank crag csk-181 assault infantry hj-12 pcp-001 opaa',
    doctrinalFrontageM: 2200,
    notes: 'High-crag infiltration CAB: 20× ZTQ-15 Mountain Light Tanks (climbs ≤32° shoulders!) + 24× CSK-181 4×4 + HJ-12.',
    subElements: [
      {
        id: 'olv_l_ztq15',
        label: 'ZTQ-15 Mountain Light Tanks (105mm · ≤32° Climb!)',
        shortLabel: 'ZTQ-15 Mtn',
        authQty: 20,
        wuvPerItem: 2.85,
        domain: 'ARMOR_AT',
        maxRangeKm: 4.2,
        armoredHullPerItem: 1,
        maxSlopeDeg: 32,
      },
      {
        id: 'olv_l_csk',
        label: 'CSK-181 4×4 Assault Tactical Vehicles',
        shortLabel: 'CSK-181',
        authQty: 24,
        wuvPerItem: 0.95,
        domain: 'INF_MANEUVER',
        maxRangeKm: 1.5,
        armoredHullPerItem: 1,
        maxSlopeDeg: 30,
      },
      {
        id: 'olv_l_sq',
        label: 'Mountain Assault Rifle Squads + HJ-12',
        shortLabel: 'Mtn Squads',
        authQty: 18,
        wuvPerItem: 1.15,
        domain: 'INF_MANEUVER',
        maxRangeKm: 2.5,
        maxSlopeDeg: 45,
      },
      {
        id: 'olv_l_mtr',
        label: 'PCP-001 82mm / 120mm Rapid Mortars',
        shortLabel: '82/120 Mtr',
        authQty: 6,
        wuvPerItem: 1.65,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 8.5,
      },
    ],
  },

  {
    id: 'OLV_BN_PCL181_FA',
    faction: 'OLVANA',
    name: '62nd Arty PCL-181 155mm SP FA Bn (18 Tubes · <55s Scoot)',
    shortName: 'PCL-181 FA Bn (18×)',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'FIRES_MRL',
    searchKeywords: '62nd arty artillery pcl-181 155mm sp howitzer fa battalion scoot bl-904 counter-battery fires opaa',
    doctrinalFrontageM: 2200,
    notes: '3× dispersed 3-platoon wadi batteries (18× PCL-181 155mm truck SPH, 40 km range, <55s digital scoot + BL-904 CBR).',
    subElements: [
      {
        id: 'olv_fa_pcl181',
        label: 'PCL-181 155mm SP Howitzers (40 km · <55s Scoot)',
        shortLabel: 'PCL-181 155',
        authQty: 18,
        wuvPerItem: 2.85,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 40.0,
      },
      {
        id: 'olv_fa_bl904',
        label: 'BL-904 Phased-Array Counter-Battery Radar + ASN-209',
        shortLabel: 'BL-904 CBR',
        authQty: 3,
        wuvPerItem: 1.95,
        domain: 'UAS_EW',
        maxRangeKm: 35.0,
      },
    ],
  },

  {
    id: 'OLV_BN_PHL11_MRL',
    faction: 'OLVANA',
    name: '62nd Arty PHL-11 / PHL-16 MRL Rocket Bn (18 Launchers)',
    shortName: 'PHL-11/16 MRL Bn',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'FIRES_MRL',
    searchKeywords: '62nd arty phl-11 phl-16 mrl mlrs rocket artillery 122mm 370mm fires battalion opaa',
    doctrinalFrontageM: 2200,
    notes: 'Massed saturation & precision rocket battalion (18× PHL-11 122mm / PHL-16 370mm launchers, 40–70 km).',
    subElements: [
      {
        id: 'olv_mrl_bn',
        label: 'PHL-11 122mm / PHL-16 Modular MRL Launchers',
        shortLabel: 'PHL-11/16',
        authQty: 18,
        wuvPerItem: 3.35,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 40.0,
      },
    ],
  },

  // --- NAMED OPAA COMPANIES ---
  {
    id: 'OLV_CO_ARMED_RECON',
    faction: 'OLVANA',
    name: '62nd CAB Armed Recon Co (5–10km Screen · 8× ZBD-04A/ZBL-08 Mast-GSR + HJ-12 + Scout Drones)',
    shortName: '62nd CAB Armed Recon Co',
    echelon: 'COMPANY',
    categoryGroup: 'COMPANIES',
    roleCategory: 'RECON_GSR',
    searchKeywords:
      '62nd cab armed recon reconnaissance company screen mast-gsr gsr jy-17a zbd-04a zbl-08 hj-12 scout drones opaa',
    doctrinalFrontageM: 1400,
    notes:
      'CAB forward reconnaissance screen (5–10 km ahead of vanguard): 8× ZBD-04A/ZBL-08 Mast-GSR armored recon vehicles, 6× dismounted scout/HJ-12 teams, and 4× tactical quadcopter/sUAS.',
    subElements: [
      {
        id: 'olv_arc_veh',
        label: 'ZBD-04A / ZBL-08 Mast-GSR Armored Recon Vehicles',
        shortLabel: 'Mast-GSR IFV',
        authQty: 8,
        wuvPerItem: 2.30,
        domain: 'ARMOR_AT',
        maxRangeKm: 4.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 24,
      },
      {
        id: 'olv_arc_sct',
        label: 'Dismounted Recon Squads + HJ-12 Top-Attack ATGM',
        shortLabel: 'Recon/HJ-12',
        authQty: 6,
        wuvPerItem: 1.18,
        domain: 'INF_MANEUVER',
        maxRangeKm: 3.5,
        maxSlopeDeg: 45,
      },
      {
        id: 'olv_arc_uas',
        label: 'Scout Quadcopter / EO-IR sUAS Teams',
        shortLabel: 'Scout sUAS',
        authQty: 4,
        wuvPerItem: 0.95,
        domain: 'UAS_EW',
        maxRangeKm: 10.0,
      },
    ],
  },

  {
    id: 'OLV_CO_ZTZ99A',
    faction: 'OLVANA',
    name: '2/62-2 Heavy Tank Co (10× ZTZ-99A MBTs)',
    shortName: 'ZTZ-99A Tank Co (10×)',
    echelon: 'COMPANY',
    categoryGroup: 'COMPANIES',
    roleCategory: 'ARMOR_MECH',
    searchKeywords: '2/62-2 ztz-99a heavy tank company armor mbt glatgm jd-3 opaa',
    doctrinalFrontageM: 900,
    notes: '10× ZTZ-99A Heavy MBTs (125mm APFSDS + 5.0 km GP125 GLATGM + JD-3 laser dazzler).',
    subElements: [
      {
        id: 'ztz99a',
        label: 'ZTZ-99A Heavy MBTs (5.0 km Gun/GLATGM)',
        shortLabel: 'ZTZ-99A',
        authQty: 10,
        wuvPerItem: 3.55,
        domain: 'ARMOR_AT',
        maxRangeKm: 5.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 28,
      },
    ],
  },

  {
    id: 'OLV_CO_ZBD04A',
    faction: 'OLVANA',
    name: '1/62-2 Heavy Mech Co (10× ZBD-04A IFVs + HJ-12)',
    shortName: 'ZBD-04A Hvy Mech Co',
    echelon: 'COMPANY',
    categoryGroup: 'COMPANIES',
    roleCategory: 'ARMOR_MECH',
    searchKeywords: '1/62-2 zbd-04a heavy mechanized ifv company tracked hj-12 armor opaa',
    doctrinalFrontageM: 900,
    notes: '10× ZBD-04A tracked IFVs (100mm gun/4km ATGM + 30mm), 9 Mech Squads, 6 HJ-12 top-attack ATGMs.',
    subElements: [
      {
        id: 'zbd04a',
        label: 'ZBD-04A Tracked IFVs (100mm/30mm + 4km ATGM)',
        shortLabel: 'ZBD-04A',
        authQty: 10,
        wuvPerItem: 2.55,
        domain: 'ARMOR_AT',
        maxRangeKm: 4.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 28,
      },
      {
        id: 'zbd_sq',
        label: 'OPAA Armored Rifle Squads',
        shortLabel: 'Mech Sq',
        authQty: 9,
        wuvPerItem: 0.92,
        domain: 'INF_MANEUVER',
        maxRangeKm: 0.6,
        maxSlopeDeg: 40,
      },
      {
        id: 'zbd_hj12',
        label: 'HJ-12 Top-Attack ATGM Teams',
        shortLabel: 'HJ-12 ATGM',
        authQty: 6,
        wuvPerItem: 1.25,
        domain: 'ARMOR_AT',
        maxRangeKm: 3.5,
      },
    ],
  },

  {
    id: 'OLV_CO_ZBL08',
    faction: 'OLVANA',
    name: '1/62-1 Medium 8×8 Co (10× ZBL-08 + HJ-12)',
    shortName: '1/62-1 ZBL-08 Med Co',
    echelon: 'COMPANY',
    categoryGroup: 'COMPANIES',
    roleCategory: 'ARMOR_MECH',
    searchKeywords: '1/62-1 zbl-08 medium 8x8 wheeled ifv mechanized company hj-12 opaa',
    doctrinalFrontageM: 900,
    notes: '10× ZBL-08 8×8 wheeled IFVs (restricted to ≤18° slopes!), 9 Rifle Squads, 6 HJ-12 ATGMs.',
    subElements: [
      {
        id: 'zbl08',
        label: 'ZBL-08 8×8 Wheeled IFVs (30mm · ≤18° Slope Cap)',
        shortLabel: 'ZBL-08 8×8',
        authQty: 10,
        wuvPerItem: 2.05,
        domain: 'ARMOR_AT',
        maxRangeKm: 3.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 18,
      },
      {
        id: 'zbl_sq',
        label: 'Medium Mechanized Squads',
        shortLabel: 'Rifle Sq',
        authQty: 9,
        wuvPerItem: 0.90,
        domain: 'INF_MANEUVER',
        maxRangeKm: 0.6,
        maxSlopeDeg: 40,
      },
      {
        id: 'zbl_hj12',
        label: 'HJ-12 Top-Attack ATGMs',
        shortLabel: 'HJ-12 ATGM',
        authQty: 6,
        wuvPerItem: 1.25,
        domain: 'ARMOR_AT',
        maxRangeKm: 3.5,
      },
    ],
  },

  {
    id: 'OLV_CO_ZTQ15',
    faction: 'OLVANA',
    name: '1/62-3 Light / Mountain Tank Co (10× ZTQ-15 · ≤32°)',
    shortName: '1/62-3 ZTQ-15 Mtn Co',
    echelon: 'COMPANY',
    categoryGroup: 'COMPANIES',
    roleCategory: 'ARMOR_MECH',
    searchKeywords: '1/62-3 ztq-15 light mountain tank company 105mm crag armor opaa',
    doctrinalFrontageM: 900,
    notes: '10× ZTQ-15 33-ton hydropneumatic mountain light tanks capable of climbing 18°–32° rocky shoulders!',
    subElements: [
      {
        id: 'ztq15',
        label: 'ZTQ-15 Light/Mountain Tanks (105mm · ≤32° Climb)',
        shortLabel: 'ZTQ-15 Mtn',
        authQty: 10,
        wuvPerItem: 2.85,
        domain: 'ARMOR_AT',
        maxRangeKm: 4.2,
        armoredHullPerItem: 1,
        maxSlopeDeg: 32,
      },
    ],
  },

  {
    id: 'OLV_CO_CSK181',
    faction: 'OLVANA',
    name: '2/62-3 CSK-181 Assault Inf Co (12× CSK-181 + HJ-12)',
    shortName: 'CSK-181 Assault Co',
    echelon: 'COMPANY',
    categoryGroup: 'COMPANIES',
    roleCategory: 'INF_AT',
    searchKeywords: '2/62-3 csk-181 4x4 light assault infantry company hj-12 mountain opaa',
    doctrinalFrontageM: 900,
    notes: '12× CSK-181 4×4 light tactical vehicles, 9 Light Assault Squads, 6 HJ-12 ATGMs, 3 CH-901/sUAS.',
    subElements: [
      {
        id: 'csk181',
        label: 'CSK-181 4×4 Armored Tactical Vehicles (12.7mm/AGL)',
        shortLabel: 'CSK-181',
        authQty: 12,
        wuvPerItem: 0.95,
        domain: 'INF_MANEUVER',
        maxRangeKm: 1.5,
        armoredHullPerItem: 1,
        maxSlopeDeg: 30,
      },
      {
        id: 'csk_sq',
        label: 'Light Mountain Assault Squads',
        shortLabel: 'Assault Sq',
        authQty: 9,
        wuvPerItem: 0.95,
        domain: 'INF_MANEUVER',
        maxRangeKm: 0.6,
        maxSlopeDeg: 45,
      },
      {
        id: 'csk_hj12',
        label: 'HJ-12 Portable Top-Attack ATGMs',
        shortLabel: 'HJ-12 ATGM',
        authQty: 6,
        wuvPerItem: 1.25,
        domain: 'ARMOR_AT',
        maxRangeKm: 3.5,
      },
      {
        id: 'csk_uas',
        label: 'Company Recon / FPV sUAS',
        shortLabel: 'FPV/sUAS',
        authQty: 3,
        wuvPerItem: 0.85,
        domain: 'UAS_EW',
        maxRangeKm: 10.0,
      },
    ],
  },

  // --- OPAA BATTERIES & PLATOON ATTACHMENTS ---
  {
    id: 'OLV_BTRY_PCL181',
    faction: 'OLVANA',
    name: '+ PCL-181 155mm SP Battery (6 Tubes · <55s Scoot)',
    shortName: '+ PCL-181 155mm Btry',
    echelon: 'BATTERY',
    categoryGroup: 'BATTERIES',
    roleCategory: 'FIRES_MRL',
    searchKeywords: 'pcl-181 155mm sp howitzer artillery battery scoot fires opaa',
    doctrinalFrontageM: 900,
    notes: '3-platoon dispersed wadi battery (6× PCL-181 155mm SPH, 40 km range, <55s digital shoot-and-scoot).',
    subElements: [
      {
        id: 'pcl181',
        label: 'PCL-181 155mm Truck SPH (40 km · <55s Scoot)',
        shortLabel: 'PCL-181 155',
        authQty: 6,
        wuvPerItem: 2.85,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 40.0,
      },
    ],
  },

  {
    id: 'OLV_BTRY_PHL11',
    faction: 'OLVANA',
    name: '+ PHL-11 122mm MRL Battery (6 Launchers)',
    shortName: '+ PHL-11 MRL Btry',
    echelon: 'BATTERY',
    categoryGroup: 'BATTERIES',
    roleCategory: 'FIRES_MRL',
    searchKeywords: 'phl-11 122mm mrl mlrs rocket artillery battery fires opaa',
    doctrinalFrontageM: 900,
    notes: '6× PHL-11 122mm modular rocket launchers (40 km area saturation).',
    subElements: [
      {
        id: 'phl11',
        label: 'PHL-11 122mm Modular MRL Launchers',
        shortLabel: 'PHL-11 MRL',
        authQty: 6,
        wuvPerItem: 3.25,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 40.0,
      },
    ],
  },

  {
    id: 'OLV_PLT_CRAG_GSR_RECON',
    faction: 'OLVANA',
    name: '+ CAB Mast-GSR & Crag Recon Plt (4× CSK-181 + JY-17A Mast + ST-312 Foot-OP GSRs)',
    shortName: '+ CAB Mast-GSR Recon Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'RECON_GSR',
    searchKeywords:
      'cab mast-gsr crag recon reconnaissance platoon csk-181 jy-17a st-312 gsr radar foot-op scout sensor opaa',
    doctrinalFrontageM: 650,
    notes:
      '4× CSK-181 4×4 scout vehicles with JY-17A telescopic mast GSR (15–18 km moving vehicle/dismount detection) + 3× crag foot-OP teams packing ST-312 man-portable GSRs to cue PCL-181 fires.',
    subElements: [
      {
        id: 'olv_gsr_csk',
        label: 'CSK-181 4×4 + JY-17A Mast-Mounted GSR (18 km)',
        shortLabel: 'CSK/JY-17A',
        authQty: 4,
        wuvPerItem: 1.45,
        domain: 'UAS_EW',
        maxRangeKm: 18.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 30,
      },
      {
        id: 'olv_gsr_op',
        label: 'Crag Foot-OP Squads (ST-312 Portable GSR + Laser Designator)',
        shortLabel: 'ST-312 OP',
        authQty: 3,
        wuvPerItem: 1.20,
        domain: 'INF_MANEUVER',
        maxRangeKm: 8.0,
        maxSlopeDeg: 45,
      },
    ],
  },

  {
    id: 'OLV_PLT_AFT10',
    faction: 'OLVANA',
    name: '+ AFT-10 10km Fiber-Optic NLOS ATGM Plt (4× Carriers)',
    shortName: '+ AFT-10 10km NLOS Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'INF_AT',
    searchKeywords: 'aft-10 hj-10 10km fiber-optic nlos atgm anti-tank platoon carrier opaa',
    doctrinalFrontageM: 450,
    notes: '4× AFT-10 (ZBD-04A chassis, 8× 10 km unjammable fiber-optic NLOS missiles each) firing from reverse-slope wadis.',
    subElements: [
      {
        id: 'aft10',
        label: 'AFT-10 10km Fiber-Optic NLOS ATGM Carriers',
        shortLabel: 'AFT-10 NLOS',
        authQty: 4,
        wuvPerItem: 3.40,
        domain: 'ARMOR_AT',
        maxRangeKm: 10.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 28,
      },
    ],
  },

  {
    id: 'OLV_PLT_ZTZ99A_SLICE',
    faction: 'OLVANA',
    name: '+ ZTZ-99A Heavy Tank Platoon Slice (4× Tanks)',
    shortName: '+ ZTZ-99A Tank Plt (4×)',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'ARMOR_MECH',
    searchKeywords: 'ztz-99a heavy tank platoon slice armor mbt opaa',
    doctrinalFrontageM: 400,
    notes: '4× ZTZ-99A MBTs attached to reinforce a medium/mechanized company team.',
    subElements: [
      {
        id: 'plt_ztz99a',
        label: 'ZTZ-99A Heavy MBTs (5.0 km)',
        shortLabel: 'ZTZ-99A',
        authQty: 4,
        wuvPerItem: 3.55,
        domain: 'ARMOR_AT',
        maxRangeKm: 5.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 28,
      },
    ],
  },

  {
    id: 'OLV_PLT_LOITER_SWARM',
    faction: 'OLVANA',
    name: '+ ASN-301 / CH-901 Loitering Munition & Anti-Radar Swarm Plt',
    shortName: '+ ASN-301 / CH-901 Swarm Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'AVN_UAS',
    searchKeywords:
      'asn-301 ch-901 loitering munition swarm fpv drone uas anti-radar sead top-attack hunter-killer opaa',
    doctrinalFrontageM: 600,
    notes:
      '4× canister-launched CH-901 / FPV hunter-killer swarm sections (15 km NLOS top-attack) + 2× ASN-301 anti-radiation loitering drone trucks hunting AN/TPQ-53 & C2 emitters.',
    subElements: [
      {
        id: 'olv_swm_ch901',
        label: 'CH-901 Multi-Tube Loitering Swarm Launchers (15 km)',
        shortLabel: 'CH-901 Swarm',
        authQty: 4,
        wuvPerItem: 1.75,
        domain: 'UAS_EW',
        maxRangeKm: 15.0,
      },
      {
        id: 'olv_swm_asn301',
        label: 'ASN-301 Anti-Radiation Loitering Drone Trucks (30 km)',
        shortLabel: 'ASN-301 SEAD',
        authQty: 2,
        wuvPerItem: 1.95,
        domain: 'UAS_EW',
        maxRangeKm: 30.0,
      },
    ],
  },

  {
    id: 'OLV_SLICE_WZ10_WZ19',
    faction: 'OLVANA',
    name: '+ WZ-10 / WZ-19 Mast-Radar Attack Helo Flight (2× Gunships · 7km AKD-10)',
    shortName: '+ WZ-10 / WZ-19 Helo Flight',
    echelon: 'SECTION',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'AVN_UAS',
    searchKeywords:
      'wz-10 wz-19 z-10 z-19 attack helicopter helo gunship rotary aviation akd-10 mast-radar opaa',
    doctrinalFrontageM: 1200,
    notes:
      '1× WZ-19 millimeter-wave mast-radar scout gunship peeking behind ridge crests + 1× WZ-10 attack helicopter firing 8× AKD-10 7.0 km laser/MMW ATGMs.',
    subElements: [
      {
        id: 'olv_wz10_19',
        label: 'WZ-10 / WZ-19 Attack Helicopters (8× AKD-10 7km ATGM + 23mm)',
        shortLabel: 'WZ-10/19',
        authQty: 2,
        wuvPerItem: 5.85,
        domain: 'ARMOR_AT',
        maxRangeKm: 7.0,
        isRotaryAttackAvn: true,
      },
    ],
  },

  {
    id: 'OLV_PLT_SHORAD',
    faction: 'OLVANA',
    name: '+ PGZ-09 / HQ-17A SHORAD & C-UAS Plt (4× Vehicles)',
    shortName: '+ PGZ-09 / HQ-17A Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'EW_ADA_ENGR',
    searchKeywords: 'pgz-09 hq-17a shorad ada air defense c-uas spaag sam platoon opaa',
    doctrinalFrontageM: 600,
    notes: '2× PGZ-09 dual-35mm AHEAD SPAAG + 2× HQ-17A 15 km SAMs contesting Blue sUAS & AH-64E.',
    subElements: [
      {
        id: 'pgz_hq17',
        label: 'PGZ-09 35mm SPAAG & HQ-17A SHORAD Vehicles',
        shortLabel: 'PGZ/HQ-17A',
        authQty: 4,
        wuvPerItem: 2.15,
        domain: 'UAS_EW',
        maxRangeKm: 15.0,
        armoredHullPerItem: 1,
      },
    ],
  },

  {
    id: 'OLV_PLT_GSL130_BREACH',
    faction: 'OLVANA',
    name: '+ GSL-130 / GCZ-112 Heavy Assault Breach & Engineer Plt',
    shortName: '+ GSL-130 / GCZ-112 Breach Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'EW_ADA_ENGR',
    searchKeywords:
      'gsl-130 gcz-112 breach engineer sapper mine clearing miclic line-charge obstacle plow opaa',
    doctrinalFrontageM: 400,
    notes:
      '2× GSL-130 armored mine-clearing roller/line-charge vehicles + 2× GCZ-112 heavy combat engineer obstacle-clearing vehicles & sapper squad.',
    subElements: [
      {
        id: 'olv_gsl130',
        label: 'GSL-130 Armored Mine-Breach / Line-Charge Vehicles',
        shortLabel: 'GSL-130',
        authQty: 2,
        wuvPerItem: 2.35,
        domain: 'INF_MANEUVER',
        maxRangeKm: 1.2,
        armoredHullPerItem: 1,
        maxSlopeDeg: 26,
      },
      {
        id: 'olv_gcz112',
        label: 'GCZ-112 Armored Engineer Vehicles + Sapper Squad',
        shortLabel: 'GCZ-112',
        authQty: 2,
        wuvPerItem: 2.05,
        domain: 'INF_MANEUVER',
        maxRangeKm: 1.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 26,
      },
    ],
  },

  {
    id: 'OLV_SLICE_CSZ181_INEW',
    faction: 'OLVANA',
    name: '+ CSZ-181 6×6 INEW Jammer & BL-904 / YLC-48 Sensor Slice',
    shortName: '+ CSZ-181 INEW & Radar Slice',
    echelon: 'SECTION',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'EW_ADA_ENGR',
    searchKeywords:
      'csz-181 inew ew electronic warfare jammer jamming sigint cema bl-904 counter-battery radar ylc-48 c-uas sensor opaa',
    doctrinalFrontageM: 800,
    notes:
      'Integrated Network-Electronic Warfare (INEW) & sensor detachment: 2× CSZ-181 6×6 VHF/GPS/C-UAS jammers (18 km reach) + 1× BL-904 counter-battery radar + 1× YLC-48 low-altitude C-UAS radar.',
    subElements: [
      {
        id: 'olv_csz_jam',
        label: 'CSZ-181 6×6 INEW Comms / GPS / sUAS Jammers (18 km)',
        shortLabel: 'CSZ-181 EW',
        authQty: 2,
        wuvPerItem: 2.45,
        domain: 'UAS_EW',
        maxRangeKm: 18.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 22,
      },
      {
        id: 'olv_bl_ylc',
        label: 'BL-904 Counter-Battery & YLC-48 Low-Altitude C-UAS Radars',
        shortLabel: 'BL-904/YLC-48',
        authQty: 2,
        wuvPerItem: 2.05,
        domain: 'UAS_EW',
        maxRangeKm: 35.0,
      },
    ],
  },

  {
    id: 'OLV_SLICE_CAS_PAIR',
    faction: 'OLVANA',
    name: '+ OPAA JH-7A Fixed-Wing CAS Pair',
    shortName: '+ OPAA JH-7A CAS Pair',
    echelon: 'SECTION',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'AVN_UAS',
    searchKeywords:
      'opaa olvana olvanan jh-7 jh-7a fixed-wing cas close air support sortie strike fighter bomber lgb aviation',
    doctrinalFrontageM: 1800,
    notes:
      '2× Olvanan OPAA JH-7A fixed-wing strike aircraft delivering laser-guided munitions & rocket/cannon runs; damped by Blue M-SHORAD / Stinger & Mojave <1.5km dust/>25kt wind; immune to ground maneuver hull attrition.',
    subElements: [
      {
        id: 'olv_jh7a_cas',
        label: 'OPAA JH-7A Fixed-Wing CAS Aircraft (LGB / Precision Strike)',
        shortLabel: 'JH-7A CAS',
        authQty: 2,
        wuvPerItem: 9.80,
        domain: 'UAS_EW',
        maxRangeKm: 35.0,
        isFixedWingCas: true,
        casAntiArmorKillsPerItem: 2.6,
      },
    ],
  },
];

// ============================================================================
// RED DONOVIA · DGF (TC 7-100.2) MULTI-ECHELON UNIT TEMPLATES
// ============================================================================

export const DONOVIA_UNIT_TEMPLATES: CofmUnitTemplate[] = [
  // --- DGF RECONNAISSANCE BATTALION ---
  {
    id: 'DON_BN_DTG_RECON',
    faction: 'DONOVIA',
    name: '2nd Recon Bn (DTG Deep Recon — BRM-3K + BTR-82A + Tigr-M + Orlan-10 · 10–20km)',
    shortName: '2nd Recon Bn (DTG Deep)',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'RECON_GSR',
    searchKeywords:
      '2nd recon reconnaissance battalion dtg deep brm-3k rys btr-82a tigr-m orlan-10 credo gsr radar sobolyatnik scout lrs dgf',
    doctrinalFrontageM: 3200,
    notes:
      'TC 7-100.2 Division Tactical Group deep reconnaissance battalion operating 10–20 km ahead of main body: BRM-3K Rys Credo-1E GSR vehicles, BTR-82A & Tigr-M scout companies, SIGINT/EW company, and Orlan-10 UAS.',
    subElements: [
      {
        id: 'don_dr_brm3k',
        label: 'BRM-3K Rys Tracked Recon Vehicles (30mm + Credo-1E GSR)',
        shortLabel: 'BRM-3K Rys',
        authQty: 12,
        wuvPerItem: 2.35,
        domain: 'ARMOR_AT',
        maxRangeKm: 4.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 25,
      },
      {
        id: 'don_dr_btr',
        label: 'BTR-82A & Tigr-M Wheeled Recon Vehicles (≤18°–28°)',
        shortLabel: 'BTR/Tigr-M',
        authQty: 12,
        wuvPerItem: 1.65,
        domain: 'ARMOR_AT',
        maxRangeKm: 2.5,
        armoredHullPerItem: 1,
        maxSlopeDeg: 20,
      },
      {
        id: 'don_dr_lrs',
        label: 'Deep LRS / Sobolyatnik Foot-OP & Kornet Teams',
        shortLabel: 'LRS/GSR OP',
        authQty: 12,
        wuvPerItem: 1.15,
        domain: 'INF_MANEUVER',
        maxRangeKm: 4.5,
        maxSlopeDeg: 45,
      },
      {
        id: 'don_dr_orlan',
        label: 'Orlan-10 / Eleron-3 Deep ISR & Artillery-Spotter Orbits',
        shortLabel: 'Orlan-10',
        authQty: 4,
        wuvPerItem: 1.85,
        domain: 'UAS_EW',
        maxRangeKm: 35.0,
      },
    ],
  },

  // --- DGF BATTALIONS ---
  {
    id: 'DON_BN_211_BTR_MRB',
    faction: 'DONOVIA',
    name: '211th Motorized Rifle Bn (Full BTR-82A BTG Maneuver Core)',
    shortName: '211th BTR-82A MRB (Bn)',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'INF_AT',
    searchKeywords: '211th mrb motorized rifle battalion btr-82a 8x8 wheeled infantry kornet atgm 2s12 btg dgf',
    doctrinalFrontageM: 2200,
    notes: '3× BTR-82A Cos (31× BTR-82A 8×8, ≤18° wheeled cap) + Kornet ATGM Plt + 2S12 120mm Mortar Btry.',
    subElements: [
      {
        id: 'don_btr_bn',
        label: 'BTR-82A 8×8 Wheeled APCs (30mm 2A72 · ≤18°)',
        shortLabel: 'BTR-82A',
        authQty: 31,
        wuvPerItem: 1.90,
        domain: 'ARMOR_AT',
        maxRangeKm: 2.5,
        armoredHullPerItem: 1,
        maxSlopeDeg: 18,
      },
      {
        id: 'don_btr_sq',
        label: 'DGF Motorized Rifle Squads',
        shortLabel: 'Rifle Sq',
        authQty: 27,
        wuvPerItem: 0.88,
        domain: 'INF_MANEUVER',
        maxRangeKm: 0.6,
        maxSlopeDeg: 40,
      },
      {
        id: 'don_btr_kor',
        label: '9K135 Kornet ATGM Teams (5.5 km)',
        shortLabel: 'Kornet',
        authQty: 9,
        wuvPerItem: 1.45,
        domain: 'ARMOR_AT',
        maxRangeKm: 5.5,
      },
      {
        id: 'don_btr_2s12',
        label: '2S12 Sani 120mm Mortars (7.1 km)',
        shortLabel: '2S12 120mm',
        authQty: 6,
        wuvPerItem: 1.75,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 7.1,
      },
    ],
  },

  {
    id: 'DON_BN_111_BMP3_MRB',
    faction: 'DONOVIA',
    name: '111th Mechanized Rifle Bn (Full BMP-3M IFV + T-90M BTG Core)',
    shortName: '111th BMP-3M BTG Core',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'ARMOR_MECH',
    searchKeywords: '111th mechanized rifle battalion bmp-3m tracked ifv t-90m tank armor btg core dgf',
    doctrinalFrontageM: 2200,
    notes: '3× BMP-3M IFV Cos (31× BMP-3M) + Attached T-90M Tank Co (10× T-90M) + 2S12 120mm Mortars.',
    subElements: [
      {
        id: 'don_btg_t90',
        label: 'T-90M Proryv MBTs (125mm + 5km AT-11 Sniper)',
        shortLabel: 'T-90M MBT',
        authQty: 10,
        wuvPerItem: 3.45,
        domain: 'ARMOR_AT',
        maxRangeKm: 5.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 25,
      },
      {
        id: 'don_btg_bmp3',
        label: 'BMP-3M Tracked IFVs (100mm/30mm + 4km Bastion)',
        shortLabel: 'BMP-3M IFV',
        authQty: 31,
        wuvPerItem: 2.45,
        domain: 'ARMOR_AT',
        maxRangeKm: 4.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 25,
      },
      {
        id: 'don_btg_sq',
        label: 'DGF Mechanized Rifle Squads',
        shortLabel: 'Mech Sq',
        authQty: 27,
        wuvPerItem: 0.90,
        domain: 'INF_MANEUVER',
        maxRangeKm: 0.6,
        maxSlopeDeg: 40,
      },
      {
        id: 'don_btg_mtr',
        label: '2S12 / 2S9 120mm Mortars',
        shortLabel: '120mm Mtr',
        authQty: 6,
        wuvPerItem: 1.80,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 7.1,
      },
    ],
  },

  {
    id: 'DON_BN_214_TANK',
    faction: 'DONOVIA',
    name: '214th / 241st Tank Bn (Full — 31× T-90M MBTs)',
    shortName: '214th T-90M Tank Bn',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'ARMOR_MECH',
    searchKeywords: '214th 241st tank battalion t-90m proryv armor mbt heavy brm-3k dgf',
    doctrinalFrontageM: 2200,
    notes: '3× T-90M Tank Cos + Bn HQ tank (31× T-90M MBTs) + BRM-3K Recon Platoon.',
    subElements: [
      {
        id: 'don_tkbn_t90',
        label: 'T-90M MBTs (125mm + 5.0 km Refleks GLATGM)',
        shortLabel: 'T-90M MBT',
        authQty: 31,
        wuvPerItem: 3.45,
        domain: 'ARMOR_AT',
        maxRangeKm: 5.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 25,
      },
      {
        id: 'don_tkbn_rec',
        label: 'BRM-3K Rys Recon Vehicles (Credo GSR)',
        shortLabel: 'BRM-3K',
        authQty: 3,
        wuvPerItem: 2.10,
        domain: 'UAS_EW',
        maxRangeKm: 10.0,
        armoredHullPerItem: 1,
      },
    ],
  },

  {
    id: 'DON_BN_21_FA',
    faction: 'DONOVIA',
    name: '21st FA 2S19M1 152mm SP FA Bn (18 Tubes · 90s Scoot)',
    shortName: '2S19M1 152mm FA Bn',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'FIRES_MRL',
    searchKeywords: '21st fa artillery 2s19m1 msta-s 152mm sp howitzer battalion zoopark-1m orlan-10 fires dgf',
    doctrinalFrontageM: 2200,
    notes: '3× 2S19M1 Msta-S 152mm SP batteries (18 tubes, 24.7 km range, 90s scoot + 1L219M Zoopark-1M CBR).',
    subElements: [
      {
        id: 'don_fabn_2s19',
        label: '2S19M1 Msta-S 152mm SP Howitzers (24.7 km)',
        shortLabel: '2S19M1 152',
        authQty: 18,
        wuvPerItem: 2.65,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 24.7,
        armoredHullPerItem: 1,
      },
      {
        id: 'don_fabn_zoo',
        label: '1L219M Zoopark-1M CBR + Orlan-10 Spotters',
        shortLabel: 'Zoopark/Orlan',
        authQty: 3,
        wuvPerItem: 1.85,
        domain: 'UAS_EW',
        maxRangeKm: 28.0,
      },
    ],
  },

  {
    id: 'DON_BN_BM27_MRL',
    faction: 'DONOVIA',
    name: '251st BM-27 / BM-21 MRL Rocket Bn (18 Launchers)',
    shortName: 'BM-27/21 MRL Bn (18×)',
    echelon: 'BATTALION',
    categoryGroup: 'BATTALIONS',
    roleCategory: 'FIRES_MRL',
    searchKeywords: '251st bm-27 uragan bm-21 grad mrl mlrs rocket artillery 220mm 122mm fires battalion dgf',
    doctrinalFrontageM: 2200,
    notes: '18× BM-27 Uragan 220mm / BM-21 Grad 122mm rocket launchers (20–35 km massed area fires).',
    subElements: [
      {
        id: 'don_mrlbn',
        label: 'BM-27 Uragan / BM-21 MRL Launchers',
        shortLabel: 'BM-27/21',
        authQty: 18,
        wuvPerItem: 3.10,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 35.0,
      },
    ],
  },

  // --- NAMED DGF COMPANIES ---
  {
    id: 'DON_CO_BTG_RECON',
    faction: 'DONOVIA',
    name: 'BTG Reconnaissance Co (4× BRM-3K Rys Credo-1E + 6× BTR-82A + LRS Foot OPs)',
    shortName: 'BTG Recon Co',
    echelon: 'COMPANY',
    categoryGroup: 'COMPANIES',
    roleCategory: 'RECON_GSR',
    searchKeywords:
      'btg reconnaissance recon company brm-3k rys credo-1e gsr radar btr-82a lrs foot op sobolyatnik scout screen dgf',
    doctrinalFrontageM: 1400,
    notes:
      'BTG forward security & reconnaissance screen (5–10 km forward): 4× BRM-3K Rys with Credo-1E 15 km GSR, 6× BTR-82A scout carriers, 6× LRS / Sobolyatnik foot-OP squads, and Eleron-3 sUAS.',
    subElements: [
      {
        id: 'don_rc_brm',
        label: 'BRM-3K Rys Recon IFVs (30mm + 15km Credo-1E GSR)',
        shortLabel: 'BRM-3K Rys',
        authQty: 4,
        wuvPerItem: 2.35,
        domain: 'ARMOR_AT',
        maxRangeKm: 4.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 25,
      },
      {
        id: 'don_rc_btr',
        label: 'BTR-82A 8×8 Recon Carriers (30mm · ≤18°)',
        shortLabel: 'BTR-82A Rec',
        authQty: 6,
        wuvPerItem: 1.85,
        domain: 'ARMOR_AT',
        maxRangeKm: 2.5,
        armoredHullPerItem: 1,
        maxSlopeDeg: 18,
      },
      {
        id: 'don_rc_lrs',
        label: 'LRS / Foot-OP Scout Teams (Sobolyatnik GSR + Metis/Kornet)',
        shortLabel: 'LRS/GSR OP',
        authQty: 6,
        wuvPerItem: 1.15,
        domain: 'INF_MANEUVER',
        maxRangeKm: 4.5,
        maxSlopeDeg: 45,
      },
      {
        id: 'don_rc_uas',
        label: 'Eleron-3SV / Tachyon Short-Range Recon sUAS',
        shortLabel: 'Eleron-3',
        authQty: 3,
        wuvPerItem: 0.95,
        domain: 'UAS_EW',
        maxRangeKm: 15.0,
      },
    ],
  },

  {
    id: 'DON_CO_T90M',
    faction: 'DONOVIA',
    name: '1/214th Tank Co (10× T-90M MBTs)',
    shortName: '1/214th T-90M Co (10×)',
    echelon: 'COMPANY',
    categoryGroup: 'COMPANIES',
    roleCategory: 'ARMOR_MECH',
    searchKeywords: '1/214th t-90m proryv tank company armor mbt refleks glatgm relikt dgf',
    doctrinalFrontageM: 900,
    notes: '10× T-90M MBTs (125mm + 5.0 km 9M119M Refleks GLATGM + Relikt ERA).',
    subElements: [
      {
        id: 't90m',
        label: 'T-90M MBTs (5.0 km Gun/GLATGM)',
        shortLabel: 'T-90M MBT',
        authQty: 10,
        wuvPerItem: 3.45,
        domain: 'ARMOR_AT',
        maxRangeKm: 5.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 25,
      },
    ],
  },

  {
    id: 'DON_CO_BMP3M',
    faction: 'DONOVIA',
    name: '1st Co / 111th Mech Rifle Co (10× BMP-3M IFVs)',
    shortName: 'BMP-3M Mech Co (10×)',
    echelon: 'COMPANY',
    categoryGroup: 'COMPANIES',
    roleCategory: 'ARMOR_MECH',
    searchKeywords: '1st 111th bmp-3m tracked ifv mechanized rifle company bastion kornet metis armor dgf',
    doctrinalFrontageM: 900,
    notes: '10× BMP-3M tracked IFVs (100mm 2A70 / 4.0 km Bastion ATGM + 30mm), 9 Mech Squads, 3 ATGM teams.',
    subElements: [
      {
        id: 'bmp3m',
        label: 'BMP-3M Tracked IFVs (100mm/30mm + 4km ATGM)',
        shortLabel: 'BMP-3M',
        authQty: 10,
        wuvPerItem: 2.45,
        domain: 'ARMOR_AT',
        maxRangeKm: 4.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 25,
      },
      {
        id: 'bmp_sq',
        label: 'DGF Mechanized Rifle Squads',
        shortLabel: 'Mech Sq',
        authQty: 9,
        wuvPerItem: 0.90,
        domain: 'INF_MANEUVER',
        maxRangeKm: 0.6,
        maxSlopeDeg: 40,
      },
      {
        id: 'bmp_atgm',
        label: '9K115 Metis / Kornet ATGM Teams',
        shortLabel: 'Kornet/Metis',
        authQty: 3,
        wuvPerItem: 1.40,
        domain: 'ARMOR_AT',
        maxRangeKm: 4.5,
      },
    ],
  },

  {
    id: 'DON_CO_BTR82A',
    faction: 'DONOVIA',
    name: 'A Co / 211th MRB (10× BTR-82A 8×8 Mtzd Rifle Co)',
    shortName: 'A/211th BTR-82A Co',
    echelon: 'COMPANY',
    categoryGroup: 'COMPANIES',
    roleCategory: 'INF_AT',
    searchKeywords: 'a co 211th mrb btr-82a 8x8 wheeled motorized rifle infantry company kornet atgm dgf',
    doctrinalFrontageM: 900,
    notes: '10× BTR-82A 8×8 wheeled APCs (≤18° slope cap!), 9 Rifle Squads, 3 Kornet ATGM teams.',
    subElements: [
      {
        id: 'btr82a',
        label: 'BTR-82A 8×8 Wheeled APCs (30mm · ≤18° Slope Cap)',
        shortLabel: 'BTR-82A',
        authQty: 10,
        wuvPerItem: 1.90,
        domain: 'ARMOR_AT',
        maxRangeKm: 2.5,
        armoredHullPerItem: 1,
        maxSlopeDeg: 18,
      },
      {
        id: 'btr_sq',
        label: 'DGF Motorized Rifle Squads',
        shortLabel: 'Rifle Sq',
        authQty: 9,
        wuvPerItem: 0.88,
        domain: 'INF_MANEUVER',
        maxRangeKm: 0.6,
        maxSlopeDeg: 40,
      },
      {
        id: 'btr_kor',
        label: '9K135 Kornet ATGM Teams (5.5 km)',
        shortLabel: 'Kornet',
        authQty: 3,
        wuvPerItem: 1.45,
        domain: 'ARMOR_AT',
        maxRangeKm: 5.5,
      },
    ],
  },

  // --- DGF BATTERIES & PLATOONS ---
  {
    id: 'DON_BTRY_2S19M1',
    faction: 'DONOVIA',
    name: '+ 2S19M1 Msta-S 152mm SP Battery (6 Tubes · 90s Scoot)',
    shortName: '+ 2S19M1 152mm Btry',
    echelon: 'BATTERY',
    categoryGroup: 'BATTERIES',
    roleCategory: 'FIRES_MRL',
    searchKeywords: '2s19m1 msta-s 152mm sp howitzer artillery battery scoot fires dgf',
    doctrinalFrontageM: 800,
    notes: '6× 2S19M1 152mm tracked SP howitzers (24.7 km range, 90s shoot-and-scoot).',
    subElements: [
      {
        id: '2s19m1',
        label: '2S19M1 Msta-S 152mm SP Howitzers',
        shortLabel: '2S19M1 152',
        authQty: 6,
        wuvPerItem: 2.65,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 24.7,
        armoredHullPerItem: 1,
      },
    ],
  },

  {
    id: 'DON_BTRY_BM27',
    faction: 'DONOVIA',
    name: '+ BM-27 / BM-21 MRL Battery (6 Launchers)',
    shortName: '+ BM-27/21 MRL Btry',
    echelon: 'BATTERY',
    categoryGroup: 'BATTERIES',
    roleCategory: 'FIRES_MRL',
    searchKeywords: 'bm-27 uragan bm-21 grad mrl mlrs rocket artillery battery fires dgf',
    doctrinalFrontageM: 900,
    notes: '6× BM-27 Uragan / BM-21 Grad rocket launchers.',
    subElements: [
      {
        id: 'bm27',
        label: 'BM-27 / BM-21 MRL Launchers',
        shortLabel: 'BM-27/21',
        authQty: 6,
        wuvPerItem: 3.10,
        domain: 'INDIRECT_FIRES',
        maxRangeKm: 35.0,
      },
    ],
  },

  {
    id: 'DON_PLT_BRM3K_SCOUT',
    faction: 'DONOVIA',
    name: '+ Forward Scout & GSR Plt (2× BRM-3K + Tigr-M + Credo-M1 / Sobolyatnik)',
    shortName: '+ BRM-3K Scout & GSR Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'RECON_GSR',
    searchKeywords:
      'forward scout gsr platoon brm-3k rys tigr-m credo-m1 sobolyatnik 1l277 radar recon reconnaissance dgf',
    doctrinalFrontageM: 650,
    notes:
      '2× BRM-3K Rys + 2× Tigr-M Arbalet-DM scout vehicles with tripod 1L277 Sobolyatnik & PSRN Credo-M1 ground surveillance radars (15 km vehicle / 7 km dismount detection).',
    subElements: [
      {
        id: 'don_sp_brm',
        label: 'BRM-3K Rys Armored Recon Vehicles (Credo-1E GSR)',
        shortLabel: 'BRM-3K Rys',
        authQty: 2,
        wuvPerItem: 2.35,
        domain: 'ARMOR_AT',
        maxRangeKm: 4.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 25,
      },
      {
        id: 'don_sp_tigr',
        label: 'Tigr-M 4×4 + Credo-M1 / Sobolyatnik Foot-OP GSRs',
        shortLabel: 'Tigr-M/GSR',
        authQty: 2,
        wuvPerItem: 1.55,
        domain: 'UAS_EW',
        maxRangeKm: 15.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 28,
      },
      {
        id: 'don_sp_op',
        label: 'Dismounted Scout / Laser-Observer Squads',
        shortLabel: 'Scout OP',
        authQty: 2,
        wuvPerItem: 1.10,
        domain: 'INF_MANEUVER',
        maxRangeKm: 5.0,
        maxSlopeDeg: 45,
      },
    ],
  },

  {
    id: 'DON_SLICE_SNAR_PRP4',
    faction: 'DONOVIA',
    name: '+ Artillery Recon Slice (SNAR-10M1 "Big Fred" + PRP-4A Argus Laser/GSR)',
    shortName: '+ SNAR-10M1 / PRP-4A Slice',
    echelon: 'SECTION',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'RECON_GSR',
    searchKeywords:
      'artillery recon reconnaissance slice snar-10m1 big fred pantera prp-4a argus laser gsr radar krasnopol observer dgf',
    doctrinalFrontageM: 700,
    notes:
      'Target-acquisition radar & laser-designator slice cueing 2S19M1 / Krasnopol salvos: 1× SNAR-10M1 Pantera ("Big Fred") 35 km moving-target GSR + 2× PRP-4A Argus thermal/laser artillery recon vehicles.',
    subElements: [
      {
        id: 'don_snar10',
        label: 'SNAR-10M1 "Big Fred" Battlefield Surveillance Radar (35 km)',
        shortLabel: 'SNAR-10M1',
        authQty: 1,
        wuvPerItem: 2.60,
        domain: 'UAS_EW',
        maxRangeKm: 35.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 25,
      },
      {
        id: 'don_prp4a',
        label: 'PRP-4A Argus Thermal / Laser Artillery Recon Vehicles',
        shortLabel: 'PRP-4A',
        authQty: 2,
        wuvPerItem: 2.15,
        domain: 'UAS_EW',
        maxRangeKm: 15.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 25,
      },
    ],
  },

  {
    id: 'DON_PLT_KORNET_D',
    faction: 'DONOVIA',
    name: '+ 9P163-3 Kornet-D ATGM Platoon (4× Carriers · 5.5 km)',
    shortName: '+ Kornet-D ATGM Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'INF_AT',
    searchKeywords: '9p163-3 kornet-d kornet atgm anti-tank platoon carrier 5.5km dgf',
    doctrinalFrontageM: 450,
    notes: '4× 9P163-3 Kornet-D dual-quad ATGM carriers (5.5–8.0 km tandem HEAT standoff).',
    subElements: [
      {
        id: 'kornet_d',
        label: '9P163-3 Kornet-D ATGM Carriers (5.5 km)',
        shortLabel: 'Kornet-D',
        authQty: 4,
        wuvPerItem: 2.85,
        domain: 'ARMOR_AT',
        maxRangeKm: 5.5,
        armoredHullPerItem: 1,
      },
    ],
  },

  {
    id: 'DON_PLT_T90M_SLICE',
    faction: 'DONOVIA',
    name: '+ T-90M Tank Platoon Slice (3× Tanks)',
    shortName: '+ T-90M Tank Plt (3×)',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'ARMOR_MECH',
    searchKeywords: 't-90m proryv tank platoon slice armor mbt fse dgf',
    doctrinalFrontageM: 350,
    notes: '3× T-90M tanks reinforcing an FSE / Forward Detachment company.',
    subElements: [
      {
        id: 'plt_t90m',
        label: 'T-90M MBTs (5.0 km)',
        shortLabel: 'T-90M MBT',
        authQty: 3,
        wuvPerItem: 3.45,
        domain: 'ARMOR_AT',
        maxRangeKm: 5.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 25,
      },
    ],
  },

  {
    id: 'DON_PLT_LANCET',
    faction: 'DONOVIA',
    name: '+ ZALA T-16 / Lancet-3 Hunter-Killer Loitering Plt',
    shortName: '+ ZALA / Lancet-3 Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'AVN_UAS',
    searchKeywords:
      'zala t-16 lancet lancet-3 lancet-3m loitering munition fpv drone uas hunter-killer counter-battery dgf',
    doctrinalFrontageM: 600,
    notes:
      'Hunter-killer counter-battery & anti-armor strike team: 2× ZALA T-16 EO/IR spotter UAS orbits paired with 4× ZALA Lancet-3M loitering munition catapults (40 km reach against M777A2, radars & armor).',
    subElements: [
      {
        id: 'don_lancet',
        label: 'ZALA Lancet-3M Loitering Strike Teams (40 km)',
        shortLabel: 'Lancet-3M',
        authQty: 4,
        wuvPerItem: 1.95,
        domain: 'UAS_EW',
        maxRangeKm: 40.0,
      },
      {
        id: 'don_zala16',
        label: 'ZALA T-16 Recon / Target-Cueing UAS Orbits',
        shortLabel: 'ZALA T-16',
        authQty: 2,
        wuvPerItem: 1.45,
        domain: 'UAS_EW',
        maxRangeKm: 40.0,
      },
    ],
  },

  {
    id: 'DON_SLICE_KA52',
    faction: 'DONOVIA',
    name: '+ Ka-52 Alligator / Mi-24 Attack Helo Pair (2× Gunships · 8km Vikhr)',
    shortName: '+ Ka-52 / Mi-24 Helo Pair',
    echelon: 'SECTION',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'AVN_UAS',
    searchKeywords:
      'ka-52 alligator mi-24 mi-28 hind attack helicopter helo gunship rotary aviation vikhr ataka dgf',
    doctrinalFrontageM: 1200,
    notes:
      '2× Ka-52 Alligator / Mi-24P rotary-wing gunships firing 9K121 Vikhr / Ataka laser-beam-riding ATGMs from 8.0 km pop-up terrain masking.',
    subElements: [
      {
        id: 'don_ka52',
        label: 'Ka-52 Alligator / Mi-24 Attack Gunships (12× 8km Vikhr + 30mm)',
        shortLabel: 'Ka-52/Mi-24',
        authQty: 2,
        wuvPerItem: 6.10,
        domain: 'ARMOR_AT',
        maxRangeKm: 8.0,
        isRotaryAttackAvn: true,
      },
    ],
  },

  {
    id: 'DON_PLT_SHORAD',
    faction: 'DONOVIA',
    name: '+ SA-22 Pantsir-S1 / Tor-M2 SHORAD Plt (4× Vehicles)',
    shortName: '+ SA-22 / Tor-M2 Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'EW_ADA_ENGR',
    searchKeywords: 'sa-22 pantsir-s1 sa-15 tor-m2 shorad ada air defense c-uas sam platoon dgf',
    doctrinalFrontageM: 600,
    notes: '2× SA-22 Pantsir-S1 + 2× SA-15 Tor-M2 point air-defense vehicles + Lancet/Orlan section.',
    subElements: [
      {
        id: 'sa22_tor',
        label: 'SA-22 Pantsir-S1 / Tor-M2 SHORAD Vehicles',
        shortLabel: 'SA-22/Tor',
        authQty: 4,
        wuvPerItem: 2.15,
        domain: 'UAS_EW',
        maxRangeKm: 15.0,
        armoredHullPerItem: 1,
      },
    ],
  },

  {
    id: 'DON_PLT_IMR3_BREACH',
    faction: 'DONOVIA',
    name: '+ IMR-3M / BAT-2 / UMZ Combat Engineer Breach & Mine Plt',
    shortName: '+ IMR-3M / BAT-2 Breach Plt',
    echelon: 'PLATOON',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'EW_ADA_ENGR',
    searchKeywords:
      'imr-3m bat-2 umz ur-77 meteorit breach combat engineer sapper mine clearing minelayer obstacle dgf',
    doctrinalFrontageM: 400,
    notes:
      '2× IMR-3M / UR-77 Meteorit armored obstacle-breaching & line-charge vehicles + 1× BAT-2 route-opener + 1× UMZ scatterable minelayer.',
    subElements: [
      {
        id: 'don_imr3',
        label: 'IMR-3M / UR-77 Armored Mine-Breach Vehicles',
        shortLabel: 'IMR-3M/UR-77',
        authQty: 2,
        wuvPerItem: 2.35,
        domain: 'INF_MANEUVER',
        maxRangeKm: 1.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 25,
      },
      {
        id: 'don_bat_umz',
        label: 'BAT-2 Dozer & UMZ Scatterable Minelayer + Sapper Squad',
        shortLabel: 'BAT-2/UMZ',
        authQty: 2,
        wuvPerItem: 2.00,
        domain: 'INF_MANEUVER',
        maxRangeKm: 1.0,
        armoredHullPerItem: 1,
        maxSlopeDeg: 24,
      },
    ],
  },

  {
    id: 'DON_SLICE_ZHITEL_KRASUKHA',
    faction: 'DONOVIA',
    name: '+ R-330Zh Zhitel / Krasukha-4 / Pole-21E EW Jammer Slice',
    shortName: '+ R-330Zh / Krasukha-4 EW Slice',
    echelon: 'SECTION',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'EW_ADA_ENGR',
    searchKeywords:
      'r-330zh zhitel 1rl257 krasukha-4 pole-21e leer-3 ew electronic warfare jammer jamming gps sigint cema dgf',
    doctrinalFrontageM: 800,
    notes:
      'BTG/DTG electronic warfare detachment: 1× R-330Zh Zhitel VHF/SATCOM/GPS jammer (14–25 km), 1× 1RL257 Krasukha-4 airborne-radar/UAS jammer, and Pole-21E GPS/Excalibur spoofing nodes.',
    subElements: [
      {
        id: 'don_zhitel',
        label: 'R-330Zh Zhitel & Pole-21E VHF/GPS/SATCOM Jammers (20 km)',
        shortLabel: 'R-330Zh EW',
        authQty: 2,
        wuvPerItem: 2.35,
        domain: 'UAS_EW',
        maxRangeKm: 20.0,
      },
      {
        id: 'don_krasukha',
        label: '1RL257 Krasukha-4 Radar & UAS C2 Jamming System',
        shortLabel: 'Krasukha-4',
        authQty: 1,
        wuvPerItem: 2.85,
        domain: 'UAS_EW',
        maxRangeKm: 30.0,
      },
    ],
  },

  {
    id: 'DON_SLICE_SU25_CAS',
    faction: 'DONOVIA',
    name: '+ DGF Su-25SM Frogfoot CAS Pair',
    shortName: '+ DGF Su-25SM CAS Pair',
    echelon: 'SECTION',
    categoryGroup: 'PLATOONS_SLICES',
    roleCategory: 'AVN_UAS',
    searchKeywords:
      'dgf donovia donovian su-25 su-25sm frogfoot fixed-wing cas close air support sortie attack jet kh-25 s-13 aviation',
    doctrinalFrontageM: 1800,
    notes:
      '2× Donovian DGF Su-25SM Frogfoot armored close-air-support jets firing Kh-25ML laser-guided missiles & S-13 122mm rockets; damped by Blue M-SHORAD / Stinger & Mojave <1.5km dust/>25kt wind; immune to ground maneuver hull attrition.',
    subElements: [
      {
        id: 'don_su25_cas',
        label: 'DGF Su-25SM Frogfoot CAS Jets (Kh-25ML / S-13 Strike)',
        shortLabel: 'Su-25SM CAS',
        authQty: 2,
        wuvPerItem: 9.65,
        domain: 'UAS_EW',
        maxRangeKm: 35.0,
        isFixedWingCas: true,
        casAntiArmorKillsPerItem: 2.5,
      },
    ],
  },
];

export const ALL_COFM_TEMPLATES: Record<string, CofmUnitTemplate> = (() => {
  const m: Record<string, CofmUnitTemplate> = {};
  for (const t of [...BLUE_UNIT_TEMPLATES, ...OLVANA_UNIT_TEMPLATES, ...DONOVIA_UNIT_TEMPLATES]) {
    m[t.id] = t;
  }
  return m;
})();

export function getTemplatesForSide(
  side: 'BLUE' | 'RED',
  actor: ThreatActorId,
): CofmUnitTemplate[] {
  if (side === 'BLUE') return BLUE_UNIT_TEMPLATES;
  return actor === 'OLVANA' ? OLVANA_UNIT_TEMPLATES : DONOVIA_UNIT_TEMPLATES;
}

// ============================================================================
// 5. 1-TAP TASK-ORGANIZATION PRESETS (BLUE, OLVANA OPAA, DONOVIA DGF)
// ============================================================================

let _rowSeq = 1;
export function createForceRow(
  templateId: string,
  count = 1,
  strengthPct = 100,
  customTitle?: string,
): CofmForceRow {
  _rowSeq += 1;
  return {
    rowId: `row_${_rowSeq}_${templateId}`,
    templateId,
    customTitle,
    count,
    strengthPct,
    expanded: false,
  };
}

export interface CofmTaskOrgPreset {
  id: string;
  label: string;
  subtitle: string;
  buildRows: () => CofmForceRow[];
}

export const BLUE_TASK_ORG_PRESETS: CofmTaskOrgPreset[] = [
  {
    id: 'BLUE_PRESET_CO_PASS_DEF',
    label: 'A/3-161 Co + MPC Slices + 155mm',
    subtitle: 'Reinforced ISV Co Team (Javelin + 81mm + LUS + DS M777)',
    buildRows: () => [
      createForceRow('BLUE_CO_A_3_161', 1, 100),
      createForceRow('BLUE_PLT_MPC_JAV', 1, 100),
      createForceRow('BLUE_PLT_MPC_81MM', 1, 100),
      createForceRow('BLUE_PLT_MPC_LUS', 1, 100),
      createForceRow('BLUE_BTRY_155_M777', 1, 100),
    ],
  },
  {
    id: 'BLUE_PRESET_FULL_3_161_BN',
    label: 'Full 3-161 IN Bn + DS 2-146 Btry + MFRC',
    subtitle: 'Full TiC ISV Bn (3× Rifle Co + MPC) + MFRC EW + M777 Btry',
    buildRows: () => [
      createForceRow('BLUE_BN_3_161_IN', 1, 100),
      createForceRow('BLUE_SLICE_MFRC_EW', 1, 100),
      createForceRow('BLUE_PLT_898_SAPPER', 1, 100),
      createForceRow('BLUE_BTRY_155_M777', 1, 100),
    ],
  },
  {
    id: 'BLUE_PRESET_BDE_EA_DEF',
    label: '2× ISV Bns + 2-146 FA Bn + MFRC + HIMARS',
    subtitle: 'Brigade Pass Defense (1-161 + 3-161 IN + 18× M777 + HIMARS + AWT)',
    buildRows: () => [
      createForceRow('BLUE_BN_1_161_IN', 1, 100),
      createForceRow('BLUE_BN_3_161_IN', 1, 100),
      createForceRow('BLUE_CO_MFRC', 1, 100),
      createForceRow('BLUE_BN_2_146_FA', 1, 100),
      createForceRow('BLUE_SLICE_HIMARS', 1, 100),
      createForceRow('BLUE_SLICE_1_229_AWT', 1, 100),
    ],
  },
  {
    id: 'BLUE_PRESET_WHATIF_M1A2',
    label: '3-161 IN Bn + Attached M1A2 Armor Co',
    subtitle: 'Division Heavy Armor Attachment "What-If" Counterattack TF',
    buildRows: () => [
      createForceRow('BLUE_BN_3_161_IN', 1, 100),
      createForceRow('BLUE_CO_M1A2_ATTACHED', 1, 100),
      createForceRow('BLUE_BTRY_155_M777', 1, 100),
    ],
  },
  {
    id: 'BLUE_PRESET_1_303_CAV_SCREEN',
    label: '1-303 CAV Sqdn + MFRC Counter-Recon Screen',
    subtitle: 'Full BCT Counter-Recon Screen (1-303 CAV + MFRC + DS 155mm)',
    buildRows: () => [
      createForceRow('BLUE_SQDN_1_303_CAV', 1, 100),
      createForceRow('BLUE_CO_MFRC', 1, 100),
      createForceRow('BLUE_BTRY_155_M777', 1, 100),
    ],
  },
];

export const OLVANA_TASK_ORG_PRESETS: CofmTaskOrgPreset[] = [
  {
    id: 'OLV_PRESET_CO_TEAM',
    label: 'OPAA Forward Co Team',
    subtitle: '1/62-2 ZBD-04A Mech Co + ZTZ-99A Plt + AFT-10 + PCL-181 Btry',
    buildRows: () => [
      createForceRow('OLV_CO_ZBD04A', 1, 100),
      createForceRow('OLV_PLT_ZTZ99A_SLICE', 1, 100),
      createForceRow('OLV_PLT_AFT10', 1, 100),
      createForceRow('OLV_BTRY_PCL181', 1, 100),
    ],
  },
  {
    id: 'OLV_PRESET_62_1_MED_CAB',
    label: '62-1 Medium CAB (ZBL-08 8×8)',
    subtitle: 'Full 62-1 Med CAB + PCL-181 155mm Btry + HQ-17A SHORAD',
    buildRows: () => [
      createForceRow('OLV_BN_62_1_MED_CAB', 1, 100),
      createForceRow('OLV_BTRY_PCL181', 1, 100),
      createForceRow('OLV_PLT_SHORAD', 1, 100),
    ],
  },
  {
    id: 'OLV_PRESET_62_2_HVY_CAB',
    label: '62-2 Heavy CAB (ZTZ-99A + ZBD-04A)',
    subtitle: 'Full 62-2 Heavy CAB + AFT-10 10km NLOS + PCL-181 + PHL-11',
    buildRows: () => [
      createForceRow('OLV_BN_62_2_HVY_CAB', 1, 100),
      createForceRow('OLV_PLT_AFT10', 1, 100),
      createForceRow('OLV_BTRY_PCL181', 1, 100),
      createForceRow('OLV_BTRY_PHL11', 1, 100),
      createForceRow('OLV_PLT_SHORAD', 1, 100),
    ],
  },
  {
    id: 'OLV_PRESET_62_3_MTN_CAB',
    label: '62-3 Light/Mtn CAB (ZTQ-15 ≤32°)',
    subtitle: 'High-Crag Infiltration CAB (20× ZTQ-15 + CSK-181 + PCL-181)',
    buildRows: () => [
      createForceRow('OLV_BN_62_3_MTN_CAB', 1, 100),
      createForceRow('OLV_BTRY_PCL181', 1, 100),
      createForceRow('OLV_PLT_SHORAD', 1, 100),
    ],
  },
  {
    id: 'OLV_PRESET_RECON_GSR_SCREEN',
    label: '62nd CAB Recon & Mast-GSR Screen',
    subtitle: 'Armed Recon Co + Mast-GSR Plt + Loitering Swarm + PCL-181 Btry',
    buildRows: () => [
      createForceRow('OLV_CO_ARMED_RECON', 1, 100),
      createForceRow('OLV_PLT_CRAG_GSR_RECON', 1, 100),
      createForceRow('OLV_PLT_LOITER_SWARM', 1, 100),
      createForceRow('OLV_BTRY_PCL181', 1, 100),
    ],
  },
];

export const DONOVIA_TASK_ORG_PRESETS: CofmTaskOrgPreset[] = [
  {
    id: 'DON_PRESET_FWD_DET',
    label: 'Forward Detachment Co+',
    subtitle: 'A/211th BTR-82A Co + T-90M Plt + Kornet-D + 2S19M1 Btry',
    buildRows: () => [
      createForceRow('DON_CO_BTR82A', 1, 100),
      createForceRow('DON_PLT_T90M_SLICE', 1, 100),
      createForceRow('DON_PLT_KORNET_D', 1, 100),
      createForceRow('DON_BTRY_2S19M1', 1, 100),
    ],
  },
  {
    id: 'DON_PRESET_21_BTR_BTG',
    label: '21st BTR-82A Wheeled BTG',
    subtitle: '211th BTR-82A MRB + 1/214th T-90M Co + 2S19M1 + SA-22',
    buildRows: () => [
      createForceRow('DON_BN_211_BTR_MRB', 1, 100),
      createForceRow('DON_CO_T90M', 1, 100),
      createForceRow('DON_BTRY_2S19M1', 1, 100),
      createForceRow('DON_PLT_SHORAD', 1, 100),
    ],
  },
  {
    id: 'DON_PRESET_FULL_HVY_BTG',
    label: 'Full Heavy BMP-3M / T-90M BTG',
    subtitle: '111th BMP-3M/T-90M BTG Core + Kornet-D + 2S19M1 + BM-27 + SA-22',
    buildRows: () => [
      createForceRow('DON_BN_111_BMP3_MRB', 1, 100),
      createForceRow('DON_PLT_KORNET_D', 1, 100),
      createForceRow('DON_BTRY_2S19M1', 1, 100),
      createForceRow('DON_BTRY_BM27', 1, 100),
      createForceRow('DON_PLT_SHORAD', 1, 100),
    ],
  },
  {
    id: 'DON_PRESET_RECON_GSR_SCREEN',
    label: 'BTG Recon & Credo/SNAR GSR Screen',
    subtitle: 'BTG Recon Co + BRM-3K Scout Plt + SNAR-10M1/PRP-4A + Lancet + 2S19M1',
    buildRows: () => [
      createForceRow('DON_CO_BTG_RECON', 1, 100),
      createForceRow('DON_PLT_BRM3K_SCOUT', 1, 100),
      createForceRow('DON_SLICE_SNAR_PRP4', 1, 100),
      createForceRow('DON_PLT_LANCET', 1, 100),
      createForceRow('DON_BTRY_2S19M1', 1, 100),
    ],
  },
];

// ============================================================================
// 6. STEP 2 OPTION METADATA & DOCTRINAL MULTIPLIER TABLES
// ============================================================================

export const COFM_ILLUM_OPTIONS: {
  id: CofmIlluminationId;
  label: string;
  shortLabel: string;
  detail: string;
}[] = [
  {
    id: 'DAY_CLEAR',
    label: 'Day Clear (1.00× Baseline)',
    shortLabel: 'Day Clear',
    detail: 'Unrestricted daytime Mojave electro-optical & laser rangefinder LOS out to 10 km.',
  },
  {
    id: 'MIDDAY_SHIMMER',
    label: 'Midday Mojave Thermal Shimmer (0.91× >3 km Optics)',
    shortLabel: 'Thermal Shimmer',
    detail: '1300–1630 desert floor heat mirage degrades >3.0 km SACLOS/GLATGM tracking (0.91× Red standoff).',
  },
  {
    id: 'THERMAL_CROSSOVER',
    label: 'Thermal Crossover · BMNT ~0515 / EENT ~1945 (0.84× FLIR)',
    shortLabel: 'BMNT/EENT Crossover',
    detail: 'Rock-to-hull ΔT washout degrades long-range FLIR target acquisition (0.84× >2.5 km standoff).',
  },
  {
    id: 'NIGHT_HIGH_ILLUM',
    label: 'Night High-Illum (>50% Moon · 1.08× Blue NVG/Thermal)',
    shortLabel: 'Night >50% Moon',
    detail: 'ENVG-B + Javelin CLU thermal fusion grants 1.08× Blue target-acquisition advantage.',
  },
  {
    id: 'NIGHT_ZERO_ILLUM',
    label: 'Night Zero-Illum (<15% Moon · 1.15× Blue Dismount Ambush)',
    shortLabel: 'Night <15% Zero-Illum',
    detail: 'Buttoned-up Red armor suffers narrow-FOV situational blindness against dismounted ENVG-B/Javelin (1.15× Blue).',
  },
];

export const COFM_WEATHER_OPTIONS: {
  id: CofmWeatherId;
  label: string;
  shortLabel: string;
  visCapKm: number;
  detail: string;
}[] = [
  {
    id: 'AUG_SEP_HEAT_DA',
    label: 'Aug–Sep Heat & High DA (106°F · >6,500 ft DA) [DEFAULT]',
    shortLabel: 'Aug–Sep 106°F / >6.5k DA',
    visCapKm: 12.0,
    detail: 'Mojave late-summer rotation default: >6,500 ft density altitude cuts sUAS/LUS battery endurance ×0.72 & dismounted assault tempo ×0.88.',
  },
  {
    id: 'CLEAR_MILD',
    label: 'Clear Mild Mojave Morning (<12 kt, >10 km Vis)',
    shortLabel: 'Clear Mild (>10 km)',
    visCapKm: 12.0,
    detail: '0530–0930 nominal Mojave conditions: 1.00× air, dismount, and direct-fire performance.',
  },
  {
    id: 'HIGH_WINDS',
    label: 'High Mojave Winds (>25 kt — Grounds sUAS/FPV ×0.25)',
    shortLabel: 'High Winds (>25 kt)',
    visCapKm: 8.0,
    detail: 'Afternoon pass-venturi gusts >25 kt ground Group-1 sUAS & FPV loitering munitions (×0.25).',
  },
  {
    id: 'BLOWING_DUST',
    label: 'Blowing Dust / Brownout (<1.5 km Vis — Strips Red 5km Standoff!)',
    shortLabel: 'Blowing Dust (<1.5 km)',
    visCapKm: 1.5,
    detail: 'Caps direct-fire & NLOS optical LOS at 1.5 km — completely stripping Red 5–10 km ZTZ-99A / T-90M / AFT-10 standoff overmatch!',
  },
  {
    id: 'MONSOON_WADI_SILT',
    label: 'Monsoon Flash-Wadi Silt (Degrades Wadi Mobility ×0.78)',
    shortLabel: 'Monsoon Wadi Silt',
    visCapKm: 6.0,
    detail: 'Late-Aug Mojave flash runoff saturates incised washes & playa edges, slowing wheeled/tracked wadi maneuver ×0.78.',
  },
];

export interface CofmMissionOptionMeta {
  id: CofmMissionId;
  label: string;
  shortLabel: string;
  blueIsDefender: boolean;
  isSymmetricMeeting?: boolean;
  isPreparedDef?: boolean;
  isAmbush?: boolean;
  isDelay?: boolean;
  isFlankCounterattack?: boolean;
  /** Required Blue : Red Adjusted Combat Power Ratio per FM 6-0 Table 9-2 (orthogonal 1.00× baseline posture). */
  reqBlueToRedRatio: number;
  fm60Display: string;
  bluePostureMult: number;
  redPostureMult: number;
}

export const COFM_MISSION_OPTIONS: CofmMissionOptionMeta[] = [
  {
    id: 'PREPARED_DEFENSE',
    label: 'Prepared Defense (FM 6-0 Req 1 : 3.0)',
    shortLabel: 'Prepared Def (1:3)',
    blueIsDefender: true,
    isSymmetricMeeting: false,
    isPreparedDef: true,
    reqBlueToRedRatio: 1 / 3.0,
    fm60Display: '1 : 3.0 (≥0.33 : 1 Blue:Red)',
    bluePostureMult: 1.00,
    redPostureMult: 1.00,
  },
  {
    id: 'HASTY_DEFENSE',
    label: 'Hasty Defense / Delay (FM 6-0 Req 1 : 2.5)',
    shortLabel: 'Hasty Def / Delay (1:2.5)',
    blueIsDefender: true,
    isSymmetricMeeting: false,
    isPreparedDef: false,
    reqBlueToRedRatio: 1 / 2.5,
    fm60Display: '1 : 2.5 (≥0.40 : 1 Blue:Red)',
    bluePostureMult: 1.00,
    redPostureMult: 1.00,
  },
  {
    id: 'DELAY',
    label: 'Delay / Cav Screen (FM 6-0 Req 1 : 6.0 · Space-for-Time)',
    shortLabel: 'Delay / Cav Screen (1:6)',
    blueIsDefender: true,
    isSymmetricMeeting: false,
    isPreparedDef: false,
    isDelay: true,
    reqBlueToRedRatio: 1 / 6.0,
    fm60Display: '1 : 6.0 (≥0.17 : 1 Blue:Red · Space-for-Time)',
    bluePostureMult: 1.00,
    redPostureMult: 1.00,
  },
  {
    id: 'AMBUSH_DEFILE',
    label: 'Ambush / Flank Defile (Hit & Egress · Req 1:2.5 KZ)',
    shortLabel: 'Ambush / Flank ABF (1:2.5 KZ)',
    blueIsDefender: true,
    isSymmetricMeeting: false,
    isPreparedDef: false,
    isAmbush: true,
    reqBlueToRedRatio: 0.40,
    fm60Display: '1 : 2.5 KZ Ambush (≥0.40 : 1 Blue:Red)',
    bluePostureMult: 1.00,
    redPostureMult: 1.00,
  },
  {
    id: 'MOVEMENT_TO_CONTACT',
    label: 'Movement to Contact (FM 6-0 Req 1.0 : 1)',
    shortLabel: 'Mvt to Contact (1.0:1)',
    blueIsDefender: false,
    isSymmetricMeeting: true,
    isPreparedDef: false,
    reqBlueToRedRatio: 1.0,
    fm60Display: '1.0 : 1 Blue:Red',
    bluePostureMult: 1.00,
    redPostureMult: 1.00,
  },
  {
    id: 'COUNTERATTACK_FLANK',
    label: 'Counterattack — Assailable Flank (FM 6-0 Req 1 : 1.0)',
    shortLabel: 'Counterattack Flank (1:1)',
    blueIsDefender: false,
    isSymmetricMeeting: false,
    isPreparedDef: false,
    isFlankCounterattack: true,
    reqBlueToRedRatio: 1.0,
    fm60Display: '1.0 : 1 Blue:Red (Assailable Flank)',
    bluePostureMult: 1.00,
    redPostureMult: 1.00,
  },
  {
    id: 'FIX_ATTACK',
    label: 'Fix / Pin Enemy (FM 6-0 Req 2.0 : 1 · Maneuver Pinning Gate)',
    shortLabel: 'Fix / Pin Enemy (2.0:1)',
    blueIsDefender: false,
    isSymmetricMeeting: false,
    isPreparedDef: false,
    reqBlueToRedRatio: 2.0,
    fm60Display: '2.0 : 1 Blue:Red (+ Maneuver Pinning Gate)',
    bluePostureMult: 1.00,
    redPostureMult: 1.00,
  },
  {
    id: 'HASTY_ATTACK',
    label: 'Hasty Attack (FM 6-0 Req 2.5 : 1)',
    shortLabel: 'Hasty Atk (2.5:1)',
    blueIsDefender: false,
    isSymmetricMeeting: false,
    isPreparedDef: false,
    reqBlueToRedRatio: 2.5,
    fm60Display: '2.5 : 1 Blue:Red',
    bluePostureMult: 1.00,
    redPostureMult: 1.00,
  },
  {
    id: 'DELIBERATE_ATK_HASTY_DEF',
    label: 'Deliberate Attack vs Hasty Def (Req 2.5 : 1 · Unfortified Red)',
    shortLabel: 'Delib Atk vs Hasty Def (2.5:1)',
    blueIsDefender: false,
    isSymmetricMeeting: false,
    isPreparedDef: false,
    reqBlueToRedRatio: 2.5,
    fm60Display: '2.5 : 1 Blue:Red (vs Unfortified Red Hasty Def)',
    bluePostureMult: 1.00,
    redPostureMult: 1.00,
  },
  {
    id: 'DELIBERATE_ATTACK',
    label: 'Deliberate Attack (FM 6-0 Req 3.0 : 1)',
    shortLabel: 'Deliberate Atk (3.0:1)',
    blueIsDefender: false,
    isSymmetricMeeting: false,
    isPreparedDef: true,
    reqBlueToRedRatio: 3.0,
    fm60Display: '3.0 : 1 Blue:Red',
    bluePostureMult: 1.00,
    redPostureMult: 1.00,
  },
  {
    id: 'BREACH_FORTIFIED',
    label: 'Breach Fortified Belt (FM 6-0 Req 5.0 : 1)',
    shortLabel: 'Breach Belt (5.0:1)',
    blueIsDefender: false,
    isSymmetricMeeting: false,
    isPreparedDef: true,
    reqBlueToRedRatio: 5.0,
    fm60Display: '5.0 : 1 Blue:Red',
    bluePostureMult: 1.00,
    redPostureMult: 1.00,
  },
];

export const COFM_RECON_OPTIONS: {
  id: CofmReconStateId;
  label: string;
  shortLabel: string;
  blueMult: number;
  citation: string;
}[] = [
  {
    id: 'SEEING_FIRST',
    label: 'Screen Intact & Seeing First (+25% · RAND Arroyo NTC)',
    shortLabel: 'Seeing First (+25%)',
    blueMult: 1.25,
    citation: 'RAND Arroyo Center NTC instrumented studies: Task Forces winning counter-recon & cueing fires early achieve 1.25× combat effectiveness (~80% defensive win rate).',
  },
  {
    id: 'CONTESTED',
    label: 'Contested Counter-Recon (1.00× Baseline)',
    shortLabel: 'Contested Recon (1.0×)',
    blueMult: 1.00,
    citation: 'Mutual recon contact along security zone; neither force holds asymmetric first-look surprise.',
  },
  {
    id: 'BLIND_STRIPPED',
    label: 'Blind / Recon Stripped (0.72× · Surprised in EA)',
    shortLabel: 'Recon Stripped (0.72×)',
    blueMult: 0.72,
    citation: 'RAND Arroyo Center NTC finding: TFs losing their forward scout/sUAS screen fail to reposition AT systems in time (0.72× effectiveness).',
  },
  {
    id: 'NIGHT_UNSYNC_FRATRICIDE',
    label: 'Night Unsynchronized Maneuver / Fratricide Risk (0.78×)',
    shortLabel: 'Night Unsync (0.78×)',
    blueMult: 0.78,
    citation: 'CALL & RAND NTC Night Operations lessons: unsynchronized night convergence without clear phase lines/ENVG rehearsal degrades combat power 0.78×.',
  },
];

// ============================================================================
// 7. GLASS-BOX 4-STEP COFM CALCULATION ENGINE
// ============================================================================

export interface CofmWaterfallStage {
  stepNum: number;
  title: string;
  shortTitle: string;
  blueFe: number;
  redFe: number;
  blueMult: number;
  redMult: number;
  explanation: string;
}

export interface CofmAmmoLedgerRow {
  id: CofmAmmoCategory;
  label: string;
  unitLabel: string;
  isPercentageOnly?: boolean;
  startAvailable: number;
  burnedThisTurn: number;
  remainingAfterTurn: number;
  remainingUblPct: number;
  status: 'GREEN' | 'AMBER' | 'BLACK';
}

export interface CofmDomainBreakdownRow {
  domain: CofmDomainId;
  label: string;
  blueAdjFe: number;
  redAdjFe: number;
  blueSharePct: number;
  redSharePct: number;
}

export interface CofmLegacyModelColumn {
  modelId: 'CGSC_1999' | 'CGSOC_TRAC_2023' | 'LIDAR_COFM_V25';
  modelTitle: string;
  modelSubtitle: string;
  posturePairLabel: string;
  blueFe: number;
  redFe: number;
  feUnitLabel: string;
  rawTracBluePts?: number;
  rawTracRedPts?: number;
  ratioBlueToRed: number;
  ratioDisplay: string;
  reciprocalDisplay: string;
  requiredRatio: number;
  verdict: 'FAVORABLE' | 'MARGINAL RISK' | 'UNFAVORABLE' | 'FORMULA #N/A';
  formulaCrashError: string | null;
  blueLossPct: number | null;
  redLossPct: number | null;
  casAppliesGroundAttritionBug?: boolean;
  blindSpotsSummary: string;
}

export interface CofmExcelComparisonResult {
  cgsc1999: CofmLegacyModelColumn;
  cgsocTrac2023: CofmLegacyModelColumn;
  lidarCofmV25: CofmLegacyModelColumn;
  divergenceReasons: string[];
}

export interface CofmEvaluationResult {
  transect: CofmSwathTransect;
  inferredFrontageM: number;
  activeFrontageM: number;
  frontageEchelonLabel: string;
  terrainAssociations: CofmTerrainAssociation[];
  visCapKm: number;

  // Stage-by-stage FE
  blueRawFe: number;
  redRawFe: number;
  blueStartFe: number;
  redStartFe: number;
  blueFinalFe: number;
  redFinalFe: number;
  waterfall: CofmWaterfallStage[];
  equationText: string;

  // Ratio & FM 6-0 Verdict
  adjustedRatioBlueToRed: number;
  requiredRatioBlueToRed: number;
  ratioDisplay: string;
  reciprocalRatioDisplay: string;
  requiredDisplay: string;
  verdict: 'FAVORABLE' | 'MARGINAL RISK' | 'UNFAVORABLE';
  verdictDetail: string;

  // Fires-Swamping / Maneuver-Mass Floor Guardrail (v2.5 #711)
  blueGroundManeuverShare: number;
  groundManeuverRatio: number;
  maneuverMassShortfall: boolean;
  maneuverMassWarning: string | null;

  // 4-Domain Breakdown
  domains: CofmDomainBreakdownRow[];

  // High-Value Blind-Spot Audits (#597, #598, #601)
  redSurvivingArmoredHulls: number;
  blueSurvivingArmoredHulls: number;
  blueSurvivingIsvs: number;
  blueEffectiveAtgmLaunchers: number;
  blueMaxEffDirectRangeKm: number;
  redMaxEffDirectRangeKm: number;
  expectedAntiArmorKillsFromBasicLoad: number;
  closeRangeSquadHeatKills?: number;
  ambushTrappedHulls?: number;
  ambushSurpriseScore?: number;
  ambushEgressScore?: number;
  killBudgetStatus: 'GREEN' | 'AMBER' | 'BLACK';
  killBudgetHeadline: string;
  killBudgetDetail: string;
  isvSurvivabilityNote: string;
  obstacleTriadNote: string;
  counterfireExposureWarning: string | null;

  // Battle Duration & Lanchester Attrition & Culmination (#598 & Unified v2 1-Min ODE)
  estimatedDurationMin: number;
  durationRangeLabel: string;
  durationReinforceNote: string;
  reloadCliffMin: number | null;
  stopReason?:
    | 'ATTACKER_CULMINATED'
    | 'DEFENDER_PENETRATED'
    | 'MUTUAL_CULMINATION'
    | 'PROTRACTED_STALEMATE_180M'
    | 'AMBUSH_EGRESS_COMPLETE'
    | 'DELAY_PHASE_LINE_DISENGAGE';
  effectiveBlueJamming?: boolean;
  effectiveRedJamming?: boolean;
  blueDomainSurvival?: Record<CofmDomainId, number>;
  redDomainSurvival?: Record<CofmDomainId, number>;
  blueCasSurvival?: number;
  redCasSurvival?: number;
  blueLossPct: number;
  redLossPct: number;
  blueEndStrengthPct: number;
  redEndStrengthPct: number;
  blueCulmination: 'GREEN' | 'AMBER' | 'RED' | 'BLACK';
  redCulmination: 'GREEN' | 'AMBER' | 'RED' | 'BLACK';

  // Explicit Class V Ammo Ledger (#598)
  ammoLedger: CofmAmmoLedgerRow[];
  overallClassVStatus: 'GREEN' | 'AMBER' | 'BLACK';

  // Live 3-Model Army Excel Comparator (v2.5 #711 + #712)
  excelComparison: CofmExcelComparisonResult;

  // Formatted S3 MDMP Readout
  s3MdmpReadout: string;
}

export function getEffectiveSubElementQty(
  row: CofmForceRow,
  spec: CofmSubElementSpec,
): number {
  const totalAuth = spec.authQty * Math.max(1, row.count);
  if (row.subElementOverrides && typeof row.subElementOverrides[spec.id] === 'number') {
    return Math.max(0, Math.min(totalAuth * 2, Math.round(row.subElementOverrides[spec.id])));
  }
  return Math.max(0, Math.round((totalAuth * row.strengthPct) / 100));
}

function clampCofm(v: number, lo: number, hi: number): number {
  return v < lo ? lo : v > hi ? hi : v;
}

function inferEchelonFrontageM(blueRows: CofmForceRow[], redRows: CofmForceRow[]): {
  frontageM: number;
  label: string;
} {
  let maxSideRawWuv = 0;
  for (const rows of [blueRows, redRows]) {
    let sideWuv = 0;
    for (const r of rows) {
      const tpl = ALL_COFM_TEMPLATES[r.templateId];
      if (!tpl) continue;
      if (tpl.domainFrontageHint) {
        // noop
      }
      for (const se of tpl.subElements) {
        if (se.domain === 'INF_MANEUVER' || se.domain === 'ARMOR_AT') {
          sideWuv += se.authQty * r.count * (r.strengthPct / 100) * se.wuvPerItem;
        }
      }
    }
    if (sideWuv > maxSideRawWuv) maxSideRawWuv = sideWuv;
  }
  const fe = maxSideRawWuv / 100;
  if (fe < 0.20) return { frontageM: 350, label: 'Platoon (~350 m)' };
  if (fe < 0.78) return { frontageM: 900, label: 'Company (~900 m)' };
  return { frontageM: 2200, label: 'Battalion (~2,200 m)' };
}

function computeSideManeuverFrontageFloatM(maneuverWuv: number): number {
  const fe = Math.max(0.05, maneuverWuv / 100);
  return clampCofm(900 * Math.pow(fe / 0.35, 0.52), 350, 2400);
}

// Keep TS strict happy without unused optional property
declare module './s2CofmEngine' {
  interface CofmUnitTemplate {
    domainFrontageHint?: number;
  }
}

function classifyCulmination(endPct: number): 'GREEN' | 'AMBER' | 'RED' | 'BLACK' {
  if (endPct >= 85) return 'GREEN';
  if (endPct >= 70) return 'AMBER';
  if (endPct >= 50) return 'RED';
  return 'BLACK';
}

function classifyAmmoStatus(pct: number): 'GREEN' | 'AMBER' | 'BLACK' {
  if (pct >= 60) return 'GREEN';
  if (pct >= 30) return 'AMBER';
  return 'BLACK';
}

// ============================================================================
// 7A. UNIFIED COFM V2 CALIBRATED CONSTANTS & CLOSED-FORM PHYSICS HELPERS
//     (Shards 1 + 2 + 3 Calibrated across >6,280 Fort Irwin LiDAR Battles)
// ============================================================================

export const COFM_UNIFIED_V2_CONSTANTS = {
  EW_BLUE_JAM_RED: {
    redUasEwMult: 0.52,
    redIndirectFiresMult: 0.66,
    redManeuverOlvanaLongMult: 0.90,
    redManeuverOlvanaShortLosMult: 0.94,
    redManeuverDonoviaMult: 0.94,
  },
  EW_RED_JAM_BLUE: {
    blueUasEwMult: 0.50,
    blueLusKillDamp: 0.50,
    blueIndirectFiresMult: 0.84,
    blueManeuverMult: 0.93,
  },
  RED_ICP_KINETIC_KILLED: {
    OLVANA: { firesMult: 0.62, uasMult: 0.55, maneuverMult: 0.80 },
    DONOVIA: { firesMult: 0.76, uasMult: 0.68, maneuverMult: 0.88 },
    dualCemaResidualWeight: 0.30,
  },
  CALL_TOWED_COUNTERFIRE: {
    towedSurvivabilityMult: 0.68,
    minSpFiresRangeKm: 15.0,
    openingSalvoWindowMin: 4,
    counterBatteryShare: 0.28,
  },
  ODE: {
    maxHorizonMin: 180,
    minDecisionMin: 18,
    deadZoneThresholdKm: 2.2,
    marchSpeedMtcKmPerMin: 0.34,
    marchSpeedMechKmPerMin: 0.22,
    marchSpeedDismountKmPerMin: 0.11,
    breachPltReductionMult: 0.55,
    kSquareDirectBase: 0.0132,
    kLinearFiresBase: 0.0072,
    kHunterUasBase: 0.0086,
    atgmBurstLethalityMult: 1.55,
    maxDomainHazardPerMin: 0.031,
    residualAtMultClose: 0.14,
    residualAtMultStandoff: 0.05,
    breakpointAttackerHasty: 0.32,
    breakpointAttackerDelib: 0.38,
    breakpointDefenderPen: 0.45,
  },
  CLOSE_RANGE_SQUAD_HEAT: {
    maxRangeKm: 0.68,
    fullEffectRangeKm: 0.45,
    rangeSpanKm: 0.23,
    rangeExponent: 0.85,
    killsPerSquadWuv: 0.84,
    mountedIsvPenalty: 0.38,
  },
  AMBUSH_DEFILE: {
    baseBlueMult: 0.56,
    surpriseBlueGain: 0.72,
    redMarchShockMax: 0.18,
    redFiresUncuedMax: 0.24,
    reqRatioNarrowDefile: 0.40,
    reqRatioOpenBasinPenalty: 0.45,
    reqRatioNoSurprisePenalty: 0.25,
    kzMinLengthM: 380,
    kzMaxLengthM: 1400,
    kzVehSpacingStandardM: 68,
    kzVehSpacingBlockedM: 60,
  },
} as const;

export function computeSubElementReachFactor(
  maxRangeKm: number,
  R_eng: number,
  distKm: number,
  losClearPct: number,
  openBasinPct: number,
  isMout: boolean,
  domain: CofmDomainId,
): number {
  if (domain === 'INDIRECT_FIRES' || domain === 'UAS_EW') {
    if (distKm <= maxRangeKm) return 1.0;
    return clampCofm(Math.pow(maxRangeKm / Math.max(0.3, distKm), 1.35), 0.20, 1.0);
  }
  const losFrac = clampCofm(losClearPct / 100, 0, 1);
  const basinFrac = clampCofm(openBasinPct / 100, 0, 1);
  const E_open = clampCofm(0.25 + 0.50 * losFrac + 0.25 * basinFrac, 0.25, 1.0);
  const R_df = isMout
    ? Math.min(R_eng, 0.75)
    : Math.max(0.35, Math.max(0.25, R_eng - 0.30) * E_open);

  if (maxRangeKm >= R_df) return 1.0;
  const p = 1.35 + 0.40 * E_open;
  const fMin = 0.12 + 0.18 * (1 - E_open);
  return clampCofm(Math.pow(maxRangeKm / R_df, p), fMin, 1.0);
}

export function computeHighGroundMultipliers(
  deltaElevM: number,
  missionMeta: CofmMissionOptionMeta,
): { blueHighGroundMult: number; redHighGroundMult: number } {
  const absDz = Math.abs(deltaElevM);
  if (absDz <= 4.0) return { blueHighGroundMult: 1.0, redHighGroundMult: 1.0 };
  const s = Math.tanh((absDz - 4.0) / 95.0);
  const blueIsHigher = deltaElevM > 0;

  let highMult = 1.0;
  let lowMult = 1.0;
  if (missionMeta.isSymmetricMeeting || missionMeta.id === 'MOVEMENT_TO_CONTACT') {
    highMult = 1 + 0.22 * s;
    lowMult = 1 - 0.085 * s;
  } else {
    const highSideIsDefender =
      (blueIsHigher && missionMeta.blueIsDefender) ||
      (!blueIsHigher && !missionMeta.blueIsDefender);
    if (highSideIsDefender) {
      highMult = 1 + 0.24 * s;
      lowMult = 1 - 0.10 * s;
    } else {
      highMult = 1 + 0.20 * s;
      lowMult = 1 - 0.07 * s;
    }
  }
  return blueIsHigher
    ? { blueHighGroundMult: highMult, redHighGroundMult: lowMult }
    : { blueHighGroundMult: lowMult, redHighGroundMult: highMult };
}

export function combineRestrictiveTerrain(cragM: number, canalM: number): number {
  if (cragM >= 1.0 || canalM >= 1.0) return cragM * canalM;
  const primary = Math.min(cragM, canalM);
  const secondary = Math.max(cragM, canalM);
  return primary * (1 - 0.35 * (1 - secondary));
}

export function softCapStage5(m: number): number {
  if (m > 1.55) return 1.55 + 0.40 * Math.tanh((m - 1.55) / 0.40);
  if (m < 0.45) return 0.45 - 0.15 * Math.tanh((0.45 - m) / 0.15);
  return m;
}

function combineDualCema(primaryMult: number, secondaryMult: number): number {
  if (primaryMult >= 0.999) return secondaryMult;
  if (secondaryMult >= 0.999) return primaryMult;
  const stronger = Math.min(primaryMult, secondaryMult);
  const weaker = Math.max(primaryMult, secondaryMult);
  return (
    stronger *
    (1.0 -
      COFM_UNIFIED_V2_CONSTANTS.RED_ICP_KINETIC_KILLED.dualCemaResidualWeight * (1.0 - weaker))
  );
}

const BREACH_TEMPLATE_IDS = new Set([
  'BLUE_PLT_898_SAPPER',
  'OLV_PLT_GSL130_BREACH',
  'DON_PLT_IMR3_BREACH',
]);

const FASCAM_TEMPLATE_IDS = new Set([
  'BLUE_BTRY_155_M777',
  'BLUE_BN_2_146_FA',
  'BLUE_BN_DIV_HIMARS',
  'BLUE_SLICE_HIMARS',
  'OLV_BTRY_PCL181',
  'OLV_BN_PCL181_FA',
  'OLV_BTRY_PHL11',
  'OLV_BN_PHL11_MRL',
  'DON_BTRY_2S19M1',
  'DON_BN_21_FA',
  'DON_BTRY_BM27',
  'DON_BN_BM27_MRL',
]);

const EW_JAMMER_RE =
  /tls-bct|mfrc_tls|sl_tls|csz-181|olv_csz_jam|zhitel|krasukha|pole-21/i;
const BREACH_ENGR_RE =
  /gsl-130|gcz-112|imr-3|bat-2|ur-77|beb_sap|898_sapper|mine-breach|miclic/i;
const SHORAD_RE =
  /pgz-09|hq-17|sa-22|pantsir|tor-m2|tunguska|2s6|shorad|m-shorad|mshorad|avenger|stinger|manpads/i;
const GROUND_SENSOR_EW_RE =
  /tls-bct|tpq-53|bl-904|ylc-48|zoopark|snar-10|prp-4|csz-181|zhitel|krasukha|pgz-09|hq-17|sa-22|pantsir|tor-m2|tunguska|2s6|shorad|m-shorad|mshorad|avenger|stinger|manpads|jy-17|credo|brm-3k|tigr/i;
const LOITER_RE = /ch-901|asn-301|lancet|fpv|loiter|lus|switchblade/i;

function inferFallbackAntiArmorKills(
  se: CofmSubElementSpec,
): { kind: 'ATGM_TANK' | 'LUS' | 'ARTY' | 'NONE'; killsPerItem: number } {
  if (se.domain === 'ARMOR_AT') {
    if (se.maxRangeKm >= 6.5 && !se.armoredHullPerItem)
      return { kind: 'ATGM_TANK', killsPerItem: 8 * 0.78 };
    if (se.maxRangeKm >= 5.2 && se.armoredHullPerItem)
      return { kind: 'ATGM_TANK', killsPerItem: 8 * 0.78 };
    if (se.wuvPerItem >= 3.2 && se.armoredHullPerItem)
      return { kind: 'ATGM_TANK', killsPerItem: 26 * 0.70 };
    if (se.wuvPerItem >= 2.7 && se.armoredHullPerItem)
      return { kind: 'ATGM_TANK', killsPerItem: 22 * 0.62 };
    if (se.maxRangeKm >= 3.8 && se.armoredHullPerItem)
      return { kind: 'ATGM_TANK', killsPerItem: 4 * 0.64 };
    if (se.armoredHullPerItem)
      return { kind: 'ATGM_TANK', killsPerItem: 2 * 0.35 };
    if (se.maxRangeKm >= 3.0)
      return { kind: 'ATGM_TANK', killsPerItem: 3 * 0.74 };
  }
  if (se.domain === 'UAS_EW' && LOITER_RE.test(`${se.id} ${se.label}`)) {
    return { kind: 'LUS', killsPerItem: 4 * 0.65 };
  }
  if (se.domain === 'INDIRECT_FIRES' && se.maxRangeKm >= 20) {
    return { kind: 'ARTY', killsPerItem: 8 * 0.12 };
  }
  return { kind: 'NONE', killsPerItem: 0 };
}

interface MobilityBucketEntry {
  reachMoutWuv: number;
  fCrag: number;
  mobClass: 'W18' | 'T25' | 'M30';
  isArmoredHull: boolean;
  maxRangeKm: number;
}

export interface AggregatedSideTotalsV2 {
  dominantFaction: 'BLUE' | 'OLVANA' | 'DONOVIA';
  rawWuv: number;
  startWuv: number;
  authManeuverWuv: number;
  domainStartWuv: Record<CofmDomainId, number>;
  domainReachCragWuv: Record<CofmDomainId, number>;
  armorEntries: MobilityBucketEntry[];
  infEntries: MobilityBucketEntry[];
  armoredHulls: number;
  heavyMbtHulls: number;
  armoredHullWuv: number;
  closeHeatSquadWuv: number;
  isvHulls: number;
  wheeled18Wuv: number;
  tracked25Wuv: number;
  mtn30Wuv: number;
  towedArtyWuv: number;
  towedArtyReachWuv: number;
  engineerWuv: number;
  fascamArtyWuv: number;
  hasBreachOrSapper: boolean;
  organicEwJamWuv: number;
  hasOrganicEwJammer: boolean;
  organicReconGsrWuv: number;
  shoradWuv: number;
  airborneUasReachWuv: number;
  fixedWingCasStartWuv: number;
  fixedWingCasReachWuv: number;
  rotaryAvnStartWuv: number;
  rotaryAvnReachWuv: number;
  expectedCasKillsRaw: number;
  mortarReachWuv: number;
  artyReachWuv: number;
  lusStrikeWuv: number;
  maneuverDoctrinalFrontageM: number;
  maxDirectRangeKm: number;
  maxFiresRangeKm: number;

  // Range-bracketed WUV & launcher/tube counts for 1-Minute Lanchester ODE
  armorWuvGt38: number;
  armorWuv26to38: number;
  armorWuvLe25: number;
  infWuvLong: number;
  infWuvClose: number;
  atgmLaunchersInEffRange: number;
  atgmTankShootersTotal: number;
  lusTeamsTotal: number;
  mortarTubesTotal: number;
  artyTubesTotal: number;
  himarsLaunchersTotal: number;
  hasExplicitAtgmUbl: boolean;
  hasExplicitFiresUbl: boolean;
  hasExplicitLusUbl: boolean;
  hasExplicitSmallArmsUbl: boolean;
  expectedAtgmTankKillsRaw: number;
  expectedLusKillsRaw: number;
  expectedArtyAtKillsRaw: number;
  weightedAtgmPk: number;
  ammoUbl: Record<CofmAmmoCategory, number>;
}

function aggregateSideV2(
  rows: CofmForceRow[],
  defaultFaction: 'BLUE' | 'OLVANA' | 'DONOVIA',
  R_eng: number,
  distKm: number,
  transect: CofmSwathTransect,
  cragIntensity: number,
  isMout: boolean,
  isSymmetricMeeting: boolean,
  sideIsDefender: boolean,
  isDismountedPosture: boolean,
  carry: CofmClassVLedgerState | null,
): AggregatedSideTotalsV2 {
  const out: AggregatedSideTotalsV2 = {
    dominantFaction: defaultFaction,
    rawWuv: 0,
    startWuv: 0,
    authManeuverWuv: 0,
    domainStartWuv: { ARMOR_AT: 0, INF_MANEUVER: 0, INDIRECT_FIRES: 0, UAS_EW: 0 },
    domainReachCragWuv: { ARMOR_AT: 0, INF_MANEUVER: 0, INDIRECT_FIRES: 0, UAS_EW: 0 },
    armorEntries: [],
    infEntries: [],
    armoredHulls: 0,
    heavyMbtHulls: 0,
    armoredHullWuv: 0,
    closeHeatSquadWuv: 0,
    isvHulls: 0,
    wheeled18Wuv: 0,
    tracked25Wuv: 0,
    mtn30Wuv: 0,
    towedArtyWuv: 0,
    towedArtyReachWuv: 0,
    engineerWuv: 0,
    fascamArtyWuv: 0,
    hasBreachOrSapper: false,
    organicEwJamWuv: 0,
    hasOrganicEwJammer: false,
    organicReconGsrWuv: 0,
    shoradWuv: 0,
    airborneUasReachWuv: 0,
    fixedWingCasStartWuv: 0,
    fixedWingCasReachWuv: 0,
    rotaryAvnStartWuv: 0,
    rotaryAvnReachWuv: 0,
    expectedCasKillsRaw: 0,
    mortarReachWuv: 0,
    artyReachWuv: 0,
    lusStrikeWuv: 0,
    maneuverDoctrinalFrontageM: 0,
    maxDirectRangeKm: 0.6,
    maxFiresRangeKm: 0,
    armorWuvGt38: 0,
    armorWuv26to38: 0,
    armorWuvLe25: 0,
    infWuvLong: 0,
    infWuvClose: 0,
    atgmLaunchersInEffRange: 0,
    atgmTankShootersTotal: 0,
    lusTeamsTotal: 0,
    mortarTubesTotal: 0,
    artyTubesTotal: 0,
    himarsLaunchersTotal: 0,
    hasExplicitAtgmUbl: false,
    hasExplicitFiresUbl: false,
    hasExplicitLusUbl: false,
    hasExplicitSmallArmsUbl: false,
    expectedAtgmTankKillsRaw: 0,
    expectedLusKillsRaw: 0,
    expectedArtyAtKillsRaw: 0,
    weightedAtgmPk: 0.75,
    ammoUbl: {
      ATGM_MISSILE: 0,
      LOITERING_MUNITION: 0,
      MORTAR_ROUND: 0,
      ARTILLERY_ROUND: 0,
      SMALL_ARMS: 0,
      TANK_MAIN_GUN: 0,
    },
  };

  const factionWuv: Record<'BLUE' | 'OLVANA' | 'DONOVIA', number> = {
    BLUE: 0,
    OLVANA: 0,
    DONOVIA: 0,
  };
  let smallArmsWeightedSum = 0;
  let smallArmsWeight = 0;
  let atgmPkSum = 0;
  let atgmRoundWeight = 0;

  const wadiIntensity =
    !isMout && transect.losClearPct < 88 && transect.wadiMicroDefiladePct > 24
      ? clampCofm((transect.wadiMicroDefiladePct - 24) / 56, 0, 1)
      : 0;

  for (const r of rows) {
    const tpl = ALL_COFM_TEMPLATES[r.templateId];
    if (!tpl || r.count <= 0) continue;

    // Determine THIS template's intrinsic carrier fleet slope breakdown (100% additive & monotone across rows!)
    let tplW18 = 0;
    let tplT25 = 0;
    let tplM30 = 0;
    for (const se of tpl.subElements) {
      if (se.armoredHullPerItem && (se.domain === 'ARMOR_AT' || se.domain === 'INF_MANEUVER')) {
        const w = se.authQty * se.wuvPerItem;
        const sc = se.maxSlopeDeg ?? 25;
        if (sc <= 18.5) tplW18 += w;
        else if (sc < 29.5) tplT25 += w;
        else tplM30 += w;
      }
    }
    const tplHullTot = tplW18 + tplT25 + tplM30;
    const tplS18 = tplHullTot > 0.5 ? tplW18 / tplHullTot : 0;
    const tplS25 = tplHullTot > 0.5 ? tplT25 / tplHullTot : 0;
    const tplS30 = tplHullTot > 0.5 ? tplM30 / tplHullTot : 0;
    const tplDomMob: 'W18' | 'T25' | 'M30' =
      tplHullTot <= 0.5 ? 'M30' : tplS18 >= 0.5 ? 'W18' : tplS30 >= 0.5 ? 'M30' : 'T25';

    const strScale = 0.35 + 0.65 * clampCofm(r.strengthPct / 100, 0, 1);
    if (
      tpl.roleCategory === 'INF_AT' ||
      tpl.roleCategory === 'ARMOR_MECH' ||
      tpl.roleCategory === 'RECON_GSR'
    ) {
      out.maneuverDoctrinalFrontageM += tpl.doctrinalFrontageM * r.count * strScale;
    } else if (BREACH_TEMPLATE_IDS.has(tpl.id)) {
      out.maneuverDoctrinalFrontageM += tpl.doctrinalFrontageM * 0.5 * r.count * strScale;
    }

    const isReconTpl = tpl.roleCategory === 'RECON_GSR';
    const isBreachTpl = BREACH_TEMPLATE_IDS.has(tpl.id) || BREACH_ENGR_RE.test(`${tpl.id} ${tpl.name}`);
    const isFascamTpl = FASCAM_TEMPLATE_IDS.has(tpl.id);

    for (const se of tpl.subElements) {
      const authTotal = se.authQty * Math.max(1, r.count);
      const survQty = getEffectiveSubElementQty(r, se);
      out.rawWuv += authTotal * se.wuvPerItem;
      if (se.domain === 'ARMOR_AT' || se.domain === 'INF_MANEUVER') {
        out.authManeuverWuv += authTotal * (r.strengthPct / 100) * se.wuvPerItem;
      }

      const itemWuv = survQty * se.wuvPerItem;
      out.startWuv += itemWuv;
      out.domainStartWuv[se.domain] += itemWuv;
      factionWuv[tpl.faction] += itemWuv;

      if (survQty <= 0) continue;

      const seTag = `${se.id} ${se.label} ${se.shortLabel}`;
      const slopeCap = se.maxSlopeDeg ?? 25;

      // 1. Per-Sub-Element Range-Envelope Reach Factor f_reach
      const fReach = computeSubElementReachFactor(
        se.maxRangeKm,
        R_eng,
        distKm,
        transect.losClearPct,
        transect.openBasinPct,
        isMout,
        se.domain,
      );

      // 2. Per-Sub-Element / Template-Scoped >18° Crag Factor (>=29.5° mountain threshold captures CSK-181 30° & ZTQ-15 32°!)
      let fCrag = 1.0;
      let mobClass: 'W18' | 'T25' | 'M30' = 'M30';
      if (se.armoredHullPerItem) {
        if (slopeCap <= 18.5) {
          mobClass = 'W18';
          if (cragIntensity > 0) fCrag = 1.0 - 0.54 * cragIntensity; // 0.46x wheeled 8x8 hull
        } else if (slopeCap < 29.5) {
          mobClass = 'T25';
          if (cragIntensity > 0) fCrag = 1.0 - 0.36 * cragIntensity; // 0.64x tracked MBT/IFV hull
        } else {
          mobClass = 'M30';
          if (cragIntensity > 0) fCrag = 1.0 - 0.18 * cragIntensity; // 0.82x ZTQ-15 / CSK-181 mtn hull
        }
      } else if (se.isvHullPerItem) {
        mobClass = isDismountedPosture ? 'M30' : 'T25';
        if (cragIntensity > 0) fCrag = isDismountedPosture ? 1.0 : 1.0 - 0.28 * cragIntensity;
      } else if (se.domain === 'ARMOR_AT' || se.domain === 'INF_MANEUVER') {
        if (tplHullTot > 0.5) {
          mobClass = tplDomMob;
          if (cragIntensity > 0) {
            const target =
              se.domain === 'ARMOR_AT'
                ? tplS30 >= 0.35
                  ? 0.88
                  : 0.70
                : 0.64 * tplS18 + 0.74 * tplS25 + 0.90 * tplS30;
            fCrag = 1.0 - (1.0 - target) * cragIntensity;
          }
        } else {
          mobClass = 'M30';
          if (cragIntensity > 0) {
            fCrag = isDismountedPosture
              ? 1.0 + 0.32 * cragIntensity
              : 1.0 - 0.18 * cragIntensity;
          }
        }
      }

      // 3. Per-Sub-Element MOUT & Wadi Micro-Defilade Factor
      let fMoutWadi = 1.0;
      if (isMout) {
        if (se.domain === 'ARMOR_AT') {
          fMoutWadi = se.armoredHullPerItem ? 0.68 : se.maxRangeKm <= 4.5 ? 1.15 : 0.92;
        } else if (se.domain === 'INF_MANEUVER') {
          if (se.armoredHullPerItem) {
            fMoutWadi = 0.78;
          } else {
            fMoutWadi = isSymmetricMeeting ? 1.25 : sideIsDefender ? 1.30 : 1.20;
          }
        }
      } else if (
        wadiIntensity > 0 &&
        se.domain === 'INF_MANEUVER' &&
        !se.armoredHullPerItem &&
        !se.isvHullPerItem &&
        isDismountedPosture
      ) {
        fMoutWadi = 1.0 + 0.14 * wadiIntensity;
      }

      const reachMoutWuv = itemWuv * fReach * fMoutWadi;
      const reachCragWuv = reachMoutWuv * fCrag;
      out.domainReachCragWuv[se.domain] += reachCragWuv;

      if (se.domain === 'ARMOR_AT') {
        out.armorEntries.push({
          reachMoutWuv,
          fCrag,
          mobClass,
          isArmoredHull: Boolean(se.armoredHullPerItem),
          maxRangeKm: se.maxRangeKm,
        });
      } else if (se.domain === 'INF_MANEUVER') {
        out.infEntries.push({
          reachMoutWuv,
          fCrag,
          mobClass,
          isArmoredHull: Boolean(se.armoredHullPerItem),
          maxRangeKm: se.maxRangeKm,
        });
      }

      if (se.domain === 'INF_MANEUVER' && !se.armoredHullPerItem && se.wuvPerItem >= 0.70) {
        out.closeHeatSquadWuv += itemWuv;
      }
      if (se.armoredHullPerItem) {
        const hullCnt = survQty * se.armoredHullPerItem;
        out.armoredHulls += hullCnt;
        if (se.domain === 'ARMOR_AT' && se.wuvPerItem >= 3.20 && se.maxRangeKm <= 5.5) {
          out.heavyMbtHulls += hullCnt;
        }
        if (se.domain === 'ARMOR_AT' || se.domain === 'INF_MANEUVER') {
          out.armoredHullWuv += itemWuv;
        }
        if (slopeCap <= 18.5) out.wheeled18Wuv += itemWuv;
        else if (slopeCap < 29.5) out.tracked25Wuv += itemWuv;
        else out.mtn30Wuv += itemWuv;
      }
      if (se.isvHullPerItem) out.isvHulls += survQty * se.isvHullPerItem;
      if (se.isTowedArtillery) {
        out.towedArtyWuv += itemWuv;
        out.towedArtyReachWuv += reachCragWuv;
      }

      if (isBreachTpl || BREACH_ENGR_RE.test(seTag)) {
        out.engineerWuv += itemWuv;
      }
      if (
        se.domain === 'INDIRECT_FIRES' &&
        (isFascamTpl || /155mm|152mm|m777|pcl-181|2s19|phl-11|bm-27|himars/i.test(seTag))
      ) {
        const artyCarryOk = !carry || carry.artilleryPct >= 20;
        if (artyCarryOk) out.fascamArtyWuv += itemWuv;
      }
      if (EW_JAMMER_RE.test(seTag)) out.organicEwJamWuv += itemWuv;
      if (SHORAD_RE.test(seTag)) out.shoradWuv += itemWuv;
      if (isReconTpl) out.organicReconGsrWuv += itemWuv;

      if (se.domain === 'ARMOR_AT') {
        if (se.isRotaryAttackAvn) {
          out.rotaryAvnStartWuv += itemWuv;
          out.rotaryAvnReachWuv += reachCragWuv;
        }
        if (se.maxRangeKm > out.maxDirectRangeKm) out.maxDirectRangeKm = se.maxRangeKm;
        if (se.maxRangeKm >= 3.8) out.armorWuvGt38 += itemWuv;
        else if (se.maxRangeKm >= 2.6) out.armorWuv26to38 += itemWuv;
        else out.armorWuvLe25 += itemWuv;
      } else if (se.domain === 'INF_MANEUVER') {
        if (se.maxRangeKm > out.maxDirectRangeKm) out.maxDirectRangeKm = se.maxRangeKm;
        if (se.maxRangeKm >= 1.8) out.infWuvLong += itemWuv;
        else out.infWuvClose += itemWuv;
      } else if (se.domain === 'INDIRECT_FIRES') {
        if (se.maxRangeKm > out.maxFiresRangeKm) out.maxFiresRangeKm = se.maxRangeKm;
        if (se.ammoCategory === 'MORTAR_ROUND' || se.maxRangeKm <= 9.5) {
          out.mortarReachWuv += reachCragWuv;
          out.mortarTubesTotal += survQty;
        } else {
          out.artyReachWuv += reachCragWuv;
          if (se.maxRangeKm >= 55) out.himarsLaunchersTotal += survQty;
          else out.artyTubesTotal += survQty;
        }
      } else if (se.domain === 'UAS_EW') {
        if (se.isFixedWingCas) {
          out.fixedWingCasStartWuv += itemWuv;
          out.fixedWingCasReachWuv += reachCragWuv;
          out.expectedCasKillsRaw += survQty * (se.casAntiArmorKillsPerItem ?? 2.6) * fReach;
        } else {
          if (!GROUND_SENSOR_EW_RE.test(seTag)) {
            out.airborneUasReachWuv += reachCragWuv;
          }
          if (se.ammoCategory === 'LOITERING_MUNITION' || LOITER_RE.test(seTag)) {
            out.lusStrikeWuv += itemWuv;
            out.lusTeamsTotal += survQty;
          } else if (!EW_JAMMER_RE.test(seTag) && !SHORAD_RE.test(seTag)) {
            out.organicReconGsrWuv += itemWuv;
          }
        }
      }

      if (se.ammoCategory && se.ublRoundsPerItem) {
        if (se.ammoCategory === 'SMALL_ARMS') {
          out.hasExplicitSmallArmsUbl = true;
          smallArmsWeightedSum += survQty * 100;
          smallArmsWeight += survQty;
        } else {
          if (se.ammoCategory === 'ATGM_MISSILE' || se.ammoCategory === 'TANK_MAIN_GUN') {
            out.hasExplicitAtgmUbl = true;
          } else if (se.ammoCategory === 'LOITERING_MUNITION') {
            out.hasExplicitLusUbl = true;
          } else if (
            se.ammoCategory === 'MORTAR_ROUND' ||
            se.ammoCategory === 'ARTILLERY_ROUND'
          ) {
            out.hasExplicitFiresUbl = true;
          }
          const carryMult = carry
            ? se.ammoCategory === 'ATGM_MISSILE' || se.ammoCategory === 'TANK_MAIN_GUN'
              ? carry.atgmPct / 100
              : se.ammoCategory === 'LOITERING_MUNITION'
                ? carry.loiteringPct / 100
                : se.ammoCategory === 'MORTAR_ROUND'
                  ? carry.mortarPct / 100
                  : carry.artilleryPct / 100
            : 1.0;
          const availRounds = Math.round(survQty * se.ublRoundsPerItem * carryMult);
          out.ammoUbl[se.ammoCategory] += availRounds;

          if (se.ammoCategory === 'ATGM_MISSILE' || se.ammoCategory === 'TANK_MAIN_GUN') {
            out.atgmTankShootersTotal += survQty;
            if (fReach >= 0.60) out.atgmLaunchersInEffRange += survQty;
          }

          if (se.antiArmorPk && availRounds > 0) {
            const killReachDamp = se.domain === 'ARMOR_AT' ? 0.35 + 0.65 * fReach : fReach;
            if (se.ammoCategory === 'ATGM_MISSILE' || se.ammoCategory === 'TANK_MAIN_GUN') {
              out.expectedAtgmTankKillsRaw += availRounds * se.antiArmorPk * killReachDamp;
              atgmPkSum += availRounds * se.antiArmorPk;
              atgmRoundWeight += availRounds;
            } else if (se.ammoCategory === 'LOITERING_MUNITION') {
              out.expectedLusKillsRaw += availRounds * se.antiArmorPk * fReach;
            } else if (se.ammoCategory === 'ARTILLERY_ROUND') {
              const usableShots = Math.min(availRounds, survQty * 8);
              out.expectedArtyAtKillsRaw += usableShots * se.antiArmorPk * fReach;
            }
          }
        }
      } else {
        const fb = inferFallbackAntiArmorKills(se);
        if (fb.killsPerItem > 0) {
          const killReachDamp = se.domain === 'ARMOR_AT' ? 0.35 + 0.65 * fReach : fReach;
          if (fb.kind === 'ATGM_TANK') {
            out.expectedAtgmTankKillsRaw += survQty * fb.killsPerItem * killReachDamp;
          } else if (fb.kind === 'LUS') {
            out.expectedLusKillsRaw += survQty * fb.killsPerItem * fReach;
          } else if (fb.kind === 'ARTY') {
            out.expectedArtyAtKillsRaw += survQty * fb.killsPerItem * fReach;
          }
        }
      }
    }
  }

  // Dominant faction inference guarantees 0.000000% T-vs-T mirror symmetry across all 76 templates
  if (factionWuv.BLUE >= factionWuv.OLVANA && factionWuv.BLUE >= factionWuv.DONOVIA && factionWuv.BLUE > 0) {
    out.dominantFaction = 'BLUE';
  } else if (factionWuv.OLVANA >= factionWuv.DONOVIA && factionWuv.OLVANA > 0) {
    out.dominantFaction = 'OLVANA';
  } else if (factionWuv.DONOVIA > 0) {
    out.dominantFaction = 'DONOVIA';
  }

  out.hasBreachOrSapper = out.engineerWuv >= 1.5;
  out.hasOrganicEwJammer = out.organicEwJamWuv >= 1.5;
  if (out.maneuverDoctrinalFrontageM <= 0 && out.startWuv > 0) {
    out.maneuverDoctrinalFrontageM = 350;
  }
  if (atgmRoundWeight > 0) {
    out.weightedAtgmPk = atgmPkSum / atgmRoundWeight;
  }
  out.ammoUbl.SMALL_ARMS =
    smallArmsWeight > 0
      ? Math.round((smallArmsWeightedSum / smallArmsWeight) * ((carry?.smallArmsPct ?? 100) / 100))
      : carry?.smallArmsPct ?? 100;

  return out;
}

/**
 * Close-Range (<= 0.68 km) 84mm MAAWS / Carl-G / AT4 / PF-98 / RPG-29
 * Plunge & Flank Anti-Armor Kill & Hard-Target Lethality Calculator.
 * Evaluates to EXACT 0.0 when R_eng > 0.68 km and is 100% faction-mirror-symmetric.
 */
export function computeCloseRangeSquadHeatProfile(
  shooterAgg: AggregatedSideTotalsV2,
  enemyAgg: AggregatedSideTotalsV2,
  R_eng: number,
  shooterDeltaElevM: number,
  rawCragPct18: number,
  effCragPct18: number,
  wadiMicroDefiladePct: number,
  isMout: boolean,
  shooterIsDismounted: boolean,
): {
  fCloseRange: number;
  fPlungeFlank: number;
  closeRangeHeatKills: number;
} {
  const H = COFM_UNIFIED_V2_CONSTANTS.CLOSE_RANGE_SQUAD_HEAT;
  if (R_eng > H.maxRangeKm || shooterAgg.closeHeatSquadWuv <= 0) {
    return { fCloseRange: 0, fPlungeFlank: 0, closeRangeHeatKills: 0 };
  }
  const fCloseRange = Math.pow(
    clampCofm((H.maxRangeKm - R_eng) / H.rangeSpanKm, 0, 1.0),
    H.rangeExponent,
  );
  if (fCloseRange <= 0) {
    return { fCloseRange: 0, fPlungeFlank: 0, closeRangeHeatKills: 0 };
  }

  const sPlunge = Math.tanh(shooterDeltaElevM / 45.0);
  const cFlank = clampCofm(
    Math.max(
      isMout ? 0.90 : 0,
      (0.55 * rawCragPct18 + 0.45 * effCragPct18) / 42.0,
      wadiMicroDefiladePct / 140.0,
    ),
    0,
    1.0,
  );

  // Light/Medium 8x8 & IFV hulls (ZBL-08 / BTR-82A / BMP-3M / ZBD-04A / ZTQ-15 / CSK-181) vs Heavy ERA MBTs (ZTZ-99A / T-90M / M1A2)
  const fHeavyMbt =
    enemyAgg.armoredHulls > 0
      ? clampCofm(enemyAgg.heavyMbtHulls / enemyAgg.armoredHulls, 0, 1.0)
      : 0.25;
  const vLightIfv = clampCofm(
    0.52 + 0.34 * cFlank + 0.22 * Math.max(0, sPlunge) - 0.14 * Math.max(0, -sPlunge),
    0.24,
    1.05,
  );
  const vHeavyMbt = clampCofm(
    0.22 + 0.26 * cFlank + 0.34 * Math.max(0, sPlunge) - 0.10 * Math.max(0, -sPlunge),
    0.14,
    0.76,
  );
  const fPlungeFlank = (1.0 - fHeavyMbt) * vLightIfv + fHeavyMbt * vHeavyMbt;

  const postureMult =
    !shooterIsDismounted && shooterAgg.isvHulls > 0 ? H.mountedIsvPenalty : 1.0;
  const saCarryMult = clampCofm((shooterAgg.ammoUbl.SMALL_ARMS ?? 100) / 100, 0, 1.0);

  const closeRangeHeatKills =
    shooterAgg.closeHeatSquadWuv *
    H.killsPerSquadWuv *
    fCloseRange *
    fPlungeFlank *
    postureMult *
    saCarryMult;

  return {
    fCloseRange,
    fPlungeFlank,
    closeRangeHeatKills,
  };
}

export interface CofmAmbushPhysicsProfile {
  qAmbush: number;
  qEgress: number;
  cTerrain: number;
  fRange: number;
  fRecon: number;
  fPosture: number;
  effectiveCorridorWidthM: number;
  marchLanes: number;
  killZoneLengthM: number;
  trappedRedHulls: number;
  blueAmbushStage5Mult: number;
  redMarchShockMult: number;
  redFiresUncuedMult: number;
  ambushRequiredRatio: number;
}

/**
 * ATP 3-21.8 / FM 3-90 Flank & Defile Ambush Concealment, First-Volley Surprise,
 * Kill-Zone Vehicle Aperture (N_trapped), and Reverse-Slope Break-Contact Egress Profile.
 */
export function computeAmbushDefileProfile(
  transect: CofmSwathTransect,
  effCragPct18: number,
  passThroatWidth18M: number | undefined,
  isMout: boolean,
  R_eng: number,
  env: CofmEnvironmentConfig,
  effectiveRedJamming: boolean,
  effectiveBlueJamming: boolean,
  blueAgg: AggregatedSideTotalsV2,
  redAgg: AggregatedSideTotalsV2,
  frontageOverrideM: number | null,
): CofmAmbushPhysicsProfile {
  const A = COFM_UNIFIED_V2_CONSTANTS.AMBUSH_DEFILE;
  const openFrac = clampCofm(transect.openBasinPct / 100, 0, 1.0);

  // 1. Terrain & Obscuration Concealment (c_terrain in [0, 1])
  const cCrag = clampCofm((0.60 * transect.cragPct18 + 0.40 * effCragPct18) / 28.0, 0, 1.0);
  const cPerch =
    transect.deltaElevM > 6 ? clampCofm((transect.deltaElevM - 6) / 48.0, 0, 0.85) : 0;
  const cWadi =
    transect.wadiMicroDefiladePct > 18
      ? clampCofm(((transect.wadiMicroDefiladePct - 18) / 65.0) * (1.0 - 0.55 * openFrac), 0, 0.72)
      : 0;
  const cMout = isMout ? 0.92 : 0;
  const cObscur =
    (env.illumination === 'NIGHT_ZERO_ILLUM'
      ? 0.45
      : env.illumination === 'NIGHT_HIGH_ILLUM' || env.illumination === 'THERMAL_CROSSOVER'
        ? 0.22
        : 0) + (env.weather === 'BLOWING_DUST' ? 0.50 : 0);

  const cTerrain = clampCofm(
    Math.max(cCrag, cMout, 0.75 * cPerch + 0.35 * cCrag, cWadi) +
      cObscur -
      0.38 * Math.max(0, openFrac - 0.55) * (1.0 - cCrag),
    0,
    1.0,
  );

  // 2. Ambush Range Discipline (1.0 at <=1.2 km, smooth decay >1.8 km -> 0 at >=3.2 km)
  let fRange = 1.0;
  if (R_eng > 3.20) {
    fRange = 0.0;
  } else if (R_eng > 1.80) {
    fRange = 0.85 * Math.pow(clampCofm(1.0 - (R_eng - 1.80) / 1.40, 0, 1.0), 1.35);
  } else if (R_eng > 1.20) {
    fRange = 1.0 - 0.15 * ((R_eng - 1.20) / 0.60);
  }

  // 3. Recon / Counter-Recon Surprise State
  let fRecon =
    env.reconState === 'SEEING_FIRST'
      ? 1.0
      : env.reconState === 'CONTESTED'
        ? 0.68
        : env.reconState === 'NIGHT_UNSYNC_FRATRICIDE'
          ? 0.32
          : 0.05; // BLIND_STRIPPED = compromised ambush!
  if (effectiveRedJamming) {
    fRecon *= env.reconState === 'SEEING_FIRST' ? 0.86 : 0.70;
  }

  // 4. Signature & ISV Posture Discipline (depends strictly on Step-2 posture for 100% unit monotonicity)
  const fPosture = env.isvPosture === 'DISMOUNTED_CRAG_DEFILADE' ? 1.0 : 0.16;

  const qAmbush = clampCofm(cTerrain * fRange * fRecon * fPosture, 0, 1.0);

  // 5. Reverse-Slope Break-Contact Egress Score (q_egress in [0, 1])
  const eCrag = clampCofm((0.55 * transect.cragPct18 + 0.45 * effCragPct18) / 26.0, 0, 1.0);
  const ePerch =
    transect.deltaElevM > 5 ? clampCofm((transect.deltaElevM - 5) / 40.0, 0, 0.90) : 0;
  const eTerrain = clampCofm(
    Math.max(eCrag, cMout, 0.75 * ePerch + 0.35 * eCrag, cWadi) +
      cObscur -
      0.42 * Math.max(0, openFrac - 0.50) * (1.0 - eCrag),
    0,
    1.0,
  );
  const fEgressPosture = env.isvPosture === 'DISMOUNTED_CRAG_DEFILADE' ? 1.0 : 0.24;
  const fEgressRecon =
    env.reconState === 'SEEING_FIRST'
      ? 1.0
      : env.reconState === 'CONTESTED'
        ? 0.86
        : env.reconState === 'NIGHT_UNSYNC_FRATRICIDE'
          ? 0.62
          : 0.40;
  const hasFixOrSmoke =
    env.obstacles !== 'NONE' ||
    effectiveBlueJamming ||
    blueAgg.domainStartWuv.INDIRECT_FIRES >= 2.5;
  const qEgress = clampCofm(
    eTerrain * fEgressPosture * fEgressRecon + (hasFixOrSmoke ? 0.08 * eTerrain : 0),
    0,
    1.0,
  );

  // 6. Pure-Terrain Corridor Width & Kill-Zone Vehicle Aperture (N_trapped)
  const effectiveCorridorWidthM =
    passThroatWidth18M !== undefined
      ? passThroatWidth18M
      : isMout
        ? 220
        : Math.round(420 + 1600 * clampCofm(1.0 - effCragPct18 / 38.0, 0, 1.0) * (0.35 + 0.65 * openFrac));

  let marchLanes = 1.0;
  if (effectiveCorridorWidthM <= 180) {
    marchLanes = 1.0;
  } else if (effectiveCorridorWidthM <= 550) {
    marchLanes = 1.0 + 0.85 * ((effectiveCorridorWidthM - 180) / 370);
  } else if (effectiveCorridorWidthM < 1600) {
    marchLanes = 1.85 + 3.65 * Math.pow((effectiveCorridorWidthM - 550) / 1050, 1.15);
  } else {
    marchLanes = 8.0;
  }

  const inferredBlueKzM = clampCofm(
    900 * Math.pow(Math.max(0.04, blueAgg.authManeuverWuv / 100) / 0.25, 0.46),
    A.kzMinLengthM,
    A.kzMaxLengthM,
  );
  const killZoneLengthM = Math.round(
    frontageOverrideM !== null
      ? clampCofm(frontageOverrideM, 350, A.kzMaxLengthM)
      : inferredBlueKzM,
  );

  const isBlockedKz = env.obstacles !== 'NONE' && env.obstacleDirectFireOverwatch;
  const vehSpacingM = isBlockedKz ? A.kzVehSpacingBlockedM : A.kzVehSpacingStandardM;

  let trappedRedHulls = 0;
  if (redAgg.armoredHulls > 0) {
    if (effectiveCorridorWidthM >= 1600) {
      trappedRedHulls = redAgg.armoredHulls;
    } else {
      const physicalFit = Math.max(2, Math.round((killZoneLengthM / vehSpacingM) * marchLanes));
      const openBlend =
        effectiveCorridorWidthM <= 900
          ? 0
          : Math.pow((effectiveCorridorWidthM - 900) / 700, 1.5);
      const rawFit = Math.round(physicalFit * (1.0 - openBlend) + redAgg.armoredHulls * openBlend);
      // Compromised ambush allows Red main body to deploy out of single-file march early
      const compromiseSpread = clampCofm((0.30 - qAmbush) / 0.30, 0, 0.75);
      const effFit = Math.round(rawFit + (redAgg.armoredHulls - rawFit) * compromiseSpread);
      trappedRedHulls = Math.min(redAgg.armoredHulls, Math.max(1, effFit));
    }
  }

  const blueAmbushStage5Mult = A.baseBlueMult + A.surpriseBlueGain * qAmbush;
  const redMarchShockMult = 1.0 - A.redMarchShockMax * qAmbush;
  const redFiresUncuedMult = 1.0 - A.redFiresUncuedMax * qAmbush;

  const fOpenCorr = clampCofm((effectiveCorridorWidthM - 180) / 1420, 0, 1.0);
  const ambushRequiredRatio =
    A.reqRatioNarrowDefile +
    A.reqRatioOpenBasinPenalty * fOpenCorr +
    A.reqRatioNoSurprisePenalty * (1.0 - qAmbush);

  return {
    qAmbush,
    qEgress,
    cTerrain,
    fRange,
    fRecon,
    fPosture,
    effectiveCorridorWidthM,
    marchLanes,
    killZoneLengthM,
    trappedRedHulls,
    blueAmbushStage5Mult,
    redMarchShockMult,
    redFiresUncuedMult,
    ambushRequiredRatio,
  };
}

export function computeEnemyHardFraction(enemyAgg: AggregatedSideTotalsV2): number {
  if (enemyAgg.armoredHulls <= 0) return 0.0;
  const maneuverWuv = Math.max(
    1,
    enemyAgg.domainStartWuv.ARMOR_AT + enemyAgg.domainStartWuv.INF_MANEUVER,
  );
  const hullWuvShare = clampCofm(enemyAgg.armoredHullWuv / maneuverWuv, 0, 1);
  const mountedLift = 0.18 * clampCofm(enemyAgg.armoredHulls / 12, 0, 1) * (1 - hullWuvShare);
  return clampCofm(hullWuvShare + mountedLift, 0, 0.96);
}

export function computeAntiArmorFactors(
  enemyAgg: AggregatedSideTotalsV2,
  expectedAtKills: number,
  effCragPct18: number,
  isMout: boolean,
  R_eng: number,
  closeRangeHeatScale = 0,
  engagedHullAperture?: number,
): {
  armorAtMult: number;
  infMult: number;
  fHardEnemy: number;
  killRatio: number;
  satRatio: number;
} {
  const fHard = computeEnemyHardFraction(enemyAgg);
  if (enemyAgg.armoredHulls <= 0 || fHard <= 0.01) {
    return { armorAtMult: 1.0, infMult: 1.0, fHardEnemy: 0, killRatio: 3.0, satRatio: 1.0 };
  }
  const effHulls =
    engagedHullAperture !== undefined && engagedHullAperture > 0
      ? engagedHullAperture
      : enemyAgg.armoredHulls;
  const killRatio = expectedAtKills / Math.max(1, effHulls);
  const hullWeight = clampCofm(effHulls / 8, 0, 1) * fHard;
  const satRatio = clampCofm(killRatio / 1.15, 0.25, 1.0);

  const armorAtMult = (1 - hullWeight) + hullWeight * Math.pow(satRatio, 0.08);

  const closeCragMout = Math.max(
    isMout ? 0.85 : 0,
    clampCofm(effCragPct18 / 38, 0, 0.75),
    clampCofm((0.65 - R_eng) / 0.45, 0, 0.55),
  );
  // Capped at <= 0.98 so dfInfVsHard/dfHard <= -0.02 < 0 (strictly preserves global d(Ratio)/dI > 0!)
  const eSoftVsArmor = Math.min(0.98, 0.52 + 0.38 * closeCragMout + 0.22 * closeRangeHeatScale);
  const fInfVsHard = (1 - fHard) * 1.0 + fHard * eSoftVsArmor;
  const overrunShield = (1 - hullWeight) + hullWeight * (0.88 + 0.12 * satRatio);

  return {
    armorAtMult,
    infMult: fInfVsHard * overrunShield,
    fHardEnemy: fHard,
    killRatio,
    satRatio,
  };
}

function applyPassCanalizationAndHardArmor(
  entries: MobilityBucketEntry[],
  isCanalizedSide: boolean,
  isSymmetricMtcCanal: boolean,
  passAssoc: CofmTerrainAssociation | undefined,
  sideFrontageFloatM: number,
  aaArmorMult: number,
  aaSoftMult: number,
): { armoredWuv: number; unarmoredWuv: number; avgCanalMult: number } {
  const w18 = passAssoc?.throatWidth18M ?? 99999;
  const w25 = Math.max(w18, passAssoc?.throatWidth25M ?? Math.round(w18 * 1.35));
  const wMap = {
    W18: w18,
    T25: w18 + 0.45 * (w25 - w18),
    M30: w18 + 0.80 * (w25 - w18),
  };

  let armoredWuv = 0;
  let unarmoredWuv = 0;
  let wBaseSum = 0;
  let wCanalSum = 0;

  for (const e of entries) {
    let fCanal = 1.0;
    if ((isCanalizedSide || isSymmetricMtcCanal) && passAssoc?.throatWidth18M) {
      const wEff = wMap[e.mobClass];
      if (wEff < sideFrontageFloatM) {
        const rawCanal = clampCofm(
          0.42 + 0.58 * Math.sqrt(clampCofm(wEff / sideFrontageFloatM, 0.02, 1.0)),
          0.44,
          1.0,
        );
        fCanal = isSymmetricMtcCanal ? 0.5 + 0.5 * rawCanal : rawCanal;
      }
    }
    const fRestrict = combineRestrictiveTerrain(e.fCrag, fCanal);
    const baseCrag = e.reachMoutWuv * e.fCrag;
    const afterRestrict = e.reachMoutWuv * fRestrict;
    wBaseSum += baseCrag;
    wCanalSum += afterRestrict;

    if (e.isArmoredHull) {
      armoredWuv += afterRestrict * aaArmorMult;
    } else {
      unarmoredWuv += afterRestrict * aaSoftMult;
    }
  }

  return {
    armoredWuv,
    unarmoredWuv,
    avgCanalMult: wBaseSum > 1e-4 ? wCanalSum / wBaseSum : 1.0,
  };
}

function computeCemaJammingForTarget(
  targetFaction: 'BLUE' | 'OLVANA' | 'DONOVIA',
  R_eng: number,
  losClearPct: number,
): { uasMult: number; firesMult: number; maneuverMult: number; lusKillDamp: number } {
  if (targetFaction === 'BLUE') {
    const E = COFM_UNIFIED_V2_CONSTANTS.EW_RED_JAM_BLUE;
    return {
      uasMult: E.blueUasEwMult,
      firesMult: E.blueIndirectFiresMult,
      maneuverMult: E.blueManeuverMult,
      lusKillDamp: E.blueLusKillDamp,
    };
  }
  const E = COFM_UNIFIED_V2_CONSTANTS.EW_BLUE_JAM_RED;
  let manMult: number = E.redManeuverDonoviaMult;
  if (targetFaction === 'OLVANA') {
    const isShortOpticalLos = R_eng < 2.0 && losClearPct >= 60;
    const isLongOrMasked = R_eng >= 2.5 || losClearPct < 45;
    if (isShortOpticalLos) manMult = E.redManeuverOlvanaShortLosMult;
    else if (isLongOrMasked) manMult = E.redManeuverOlvanaLongMult;
    else {
      const tBlend = (R_eng - 2.0) / 0.5;
      manMult = 0.94 - 0.04 * tBlend;
    }
  }
  return {
    uasMult: E.redUasEwMult,
    firesMult: E.redIndirectFiresMult,
    maneuverMult: manMult,
    lusKillDamp: E.redUasEwMult,
  };
}

// ============================================================================
// 7B. COUPLED 1-MINUTE HETEROGENEOUS MIXED-LAW LANCHESTER ODE SOLVER
//     (dt = 1 min, t = 1..240, Positivity-Preserving Rational Step, <0.02 ms)
// ============================================================================

export interface CofmOdeInput {
  bDom: Record<CofmDomainId, number>;
  rDom: Record<CofmDomainId, number>;
  blueStartFe: number;
  redStartFe: number;
  blueAgg: AggregatedSideTotalsV2;
  redAgg: AggregatedSideTotalsV2;
  transect: CofmSwathTransect;
  effCragPct18: number;
  activeFrontageM: number;
  passThroatWidth18M: number | null;
  isMout: boolean;
  visCapKm: number;
  env: CofmEnvironmentConfig;
  threatActor: ThreatActorId;
  blueIsDefender: boolean;
  isSymmetricMeeting: boolean;
  appliedBluePostureMult: number;
  appliedRedPostureMult: number;
  effectiveRedJamming: boolean;
  effectiveBlueJamming: boolean;
  towedCounterfireBlue: boolean;
  towedBlueShare: number;
  towedCounterfireRed: boolean;
  towedRedShare: number;
  uasSortieEnvMultBlue: number;
  uasSortieEnvMultRed: number;
  effectiveTrp: boolean;
  ambushProfile?: CofmAmbushPhysicsProfile | null;
  blueCloseHeatScale?: number;
  redCloseHeatScale?: number;
  blueCasWuv0?: number;
  redCasWuv0?: number;
}

export interface CofmOdeOutput {
  estimatedDurationMin: number;
  durLow: number;
  durHigh: number;
  t_closureMin: number;
  t_breachMin: number;
  t_approachBreach: number;
  stopReason:
    | 'ATTACKER_CULMINATED'
    | 'DEFENDER_PENETRATED'
    | 'MUTUAL_CULMINATION'
    | 'PROTRACTED_STALEMATE_180M'
    | 'AMBUSH_EGRESS_COMPLETE'
    | 'DELAY_PHASE_LINE_DISENGAGE';
  reloadCliffMin: number | null;
  blueLossPct: number;
  redLossPct: number;
  blueLossFracExact: number;
  redLossFracExact: number;
  blueDomainSurvival: Record<CofmDomainId, number>;
  redDomainSurvival: Record<CofmDomainId, number>;
  blueCasSurvival: number;
  redCasSurvival: number;
  ammoRemaining: {
    atgm: number;
    burnedAtgm: number;
    pctAtgm: number;
    lus: number;
    burnedLus: number;
    pctLus: number;
    mortar: number;
    burnedMortar: number;
    pctMortar: number;
    arty: number;
    burnedArty: number;
    pctArty: number;
    smallArmsPct: number;
    burnedSmallArmsPct: number;
  };
}

function directArmorRangeFrac(
  rangeKm: number,
  sGt38: number,
  s26to38: number,
  sLe25: number,
  maxDirectRangeKm: number,
): number {
  let fLong = 0.0;
  if (sGt38 > 0) {
    if (rangeKm <= 4.6) fLong = 1.0;
    else if (rangeKm <= maxDirectRangeKm + 0.3) {
      fLong = Math.max(0.25, 1.0 - (rangeKm - 4.6) / Math.max(0.8, maxDirectRangeKm - 4.2));
    }
  }
  const fMid = rangeKm <= 3.75 ? 1.0 : rangeKm <= 4.15 ? 0.35 : 0.0;
  const fShort = rangeKm <= 2.50 ? 1.0 : rangeKm <= 2.85 ? 0.25 : 0.0;
  return Math.max(0.0, Math.min(1.0, sGt38 * fLong + s26to38 * fMid + sLe25 * fShort));
}

function directInfRangeFrac(rangeKm: number, sLong: number, sClose: number): number {
  const fLong = rangeKm <= 3.5 ? 1.0 : rangeKm <= 4.5 ? 0.35 : 0.0;
  const fClose = rangeKm <= 1.25 ? 1.0 : rangeKm <= 2.0 ? 0.48 : rangeKm <= 2.6 ? 0.14 : 0.03;
  return Math.max(0.0, Math.min(1.0, sLong * fLong + sClose * fClose));
}

export function solveLanchesterOde1Min(p: CofmOdeInput): CofmOdeOutput {
  const C = COFM_UNIFIED_V2_CONSTANTS.ODE;

  const Bcas0 = Math.max(0, Math.min(p.bDom.UAS_EW, p.blueCasWuv0 ?? 0));
  const Rcas0 = Math.max(0, Math.min(p.rDom.UAS_EW, p.redCasWuv0 ?? 0));

  let Ba = Math.max(0, p.bDom.ARMOR_AT);
  let Bi = Math.max(0, p.bDom.INF_MANEUVER);
  let Bf = Math.max(0, p.bDom.INDIRECT_FIRES);
  let Bu = Math.max(0, p.bDom.UAS_EW - Bcas0);
  let Bcas = Bcas0;

  let Ra = Math.max(0, p.rDom.ARMOR_AT);
  let Ri = Math.max(0, p.rDom.INF_MANEUVER);
  let Rf = Math.max(0, p.rDom.INDIRECT_FIRES);
  let Ru = Math.max(0, p.rDom.UAS_EW - Rcas0);
  let Rcas = Rcas0;

  const Ba0 = Ba,
    Bi0 = Bi,
    Bf0 = Bf,
    Bu0 = Bu;
  const Ra0 = Ra,
    Ri0 = Ri,
    Rf0 = Rf,
    Ru0 = Ru;
  const B0_ground = Ba0 + Bi0 + Bf0 + Bu0;
  const R0_ground = Ra0 + Ri0 + Rf0 + Ru0;
  const B0 = Math.max(1e-4, B0_ground + Bcas0);
  const R0 = Math.max(1e-4, R0_ground + Rcas0);

  const startAtgm = p.blueAgg.ammoUbl.ATGM_MISSILE + p.blueAgg.ammoUbl.TANK_MAIN_GUN;
  const startLus = p.blueAgg.ammoUbl.LOITERING_MUNITION;
  const startMtr = p.blueAgg.ammoUbl.MORTAR_ROUND;
  const startArty = p.blueAgg.ammoUbl.ARTILLERY_ROUND;
  const startSaPct = p.blueAgg.ammoUbl.SMALL_ARMS;

  let bAmmoAtgm = startAtgm;
  let bAmmoLus = startLus;
  let bAmmoMtr = startMtr;
  let bAmmoArty = startArty;
  let bSaPct = startSaPct;
  let bGenAmmoStock = 1.0;

  let rAmmoAtgm = p.redAgg.ammoUbl.ATGM_MISSILE + p.redAgg.ammoUbl.TANK_MAIN_GUN;
  let rAmmoLus = p.redAgg.ammoUbl.LOITERING_MUNITION;
  let rAmmoMtr = p.redAgg.ammoUbl.MORTAR_ROUND;
  let rAmmoArty = p.redAgg.ammoUbl.ARTILLERY_ROUND;
  let rSaPct = p.redAgg.ammoUbl.SMALL_ARMS;
  let rGenAmmoStock = 1.0;

  if (
    !p.isSymmetricMeeting &&
    p.blueIsDefender &&
    (p.env.obstacles === 'FASCAM_4HR' || p.env.obstacles === 'MINE_FASCAM_48HR') &&
    p.blueAgg.artyTubesTotal > 0 &&
    bAmmoArty > 0
  ) {
    const fascamShells = Math.min(Math.round(bAmmoArty * 0.16), p.blueAgg.artyTubesTotal * 3);
    bAmmoArty = Math.max(0, bAmmoArty - fascamShells);
  }

  const redHulls0 = p.redAgg.armoredHulls;
  const blueHulls0 = p.blueAgg.armoredHulls;
  let reloadCliffMin: number | null =
    p.blueAgg.hasExplicitAtgmUbl && startAtgm === 0 && redHulls0 > 0 ? 1 : null;

  const isAmbushMission = p.env.mission === 'AMBUSH_DEFILE' && Boolean(p.ambushProfile);
  const isDelayMission = p.env.mission === 'DELAY';
  const amb = p.ambushProfile ?? null;

  let targetBlueDef = 1.0;
  let targetRedDef = 1.0;
  if (p.env.mission === 'PREPARED_DEFENSE') targetBlueDef = 2.30;
  else if (p.env.mission === 'HASTY_DEFENSE') targetBlueDef = 1.65;
  else if (isDelayMission) targetBlueDef = 1.95;
  else if (isAmbushMission && amb) targetBlueDef = 0.95 + 1.05 * amb.qAmbush;
  else if (p.env.mission === 'COUNTERATTACK_FLANK') targetRedDef = 1.08;
  else if (p.env.mission === 'FIX_ATTACK') targetRedDef = 1.55;
  else if (p.env.mission === 'HASTY_ATTACK') targetRedDef = 1.60;
  else if (p.env.mission === 'DELIBERATE_ATK_HASTY_DEF') targetRedDef = 1.50;
  else if (p.env.mission === 'DELIBERATE_ATTACK') targetRedDef = 2.25;
  else if (p.env.mission === 'BREACH_FORTIFIED') targetRedDef = 2.55;

  const resBluePost = targetBlueDef / Math.max(0.5, p.appliedBluePostureMult);
  const resRedPost = targetRedDef / Math.max(0.5, p.appliedRedPostureMult);

  const bArmTot = Math.max(1e-4, p.blueAgg.domainStartWuv.ARMOR_AT);
  const bArmGt38 = p.blueAgg.armorWuvGt38 / bArmTot;
  const bArm26_38 = p.blueAgg.armorWuv26to38 / bArmTot;
  const bArmLe25 = p.blueAgg.armorWuvLe25 / bArmTot;

  const rArmTot = Math.max(1e-4, p.redAgg.domainStartWuv.ARMOR_AT);
  const rArmGt38 = p.redAgg.armorWuvGt38 / rArmTot;
  const rArm26_38 = p.redAgg.armorWuv26to38 / rArmTot;
  const rArmLe25 = p.redAgg.armorWuvLe25 / rArmTot;

  const bInfTot = Math.max(1e-4, p.blueAgg.domainStartWuv.INF_MANEUVER);
  const bInfLong = p.blueAgg.infWuvLong / bInfTot;
  const bInfClose = p.blueAgg.infWuvClose / bInfTot;

  const rInfTot = Math.max(1e-4, p.redAgg.domainStartWuv.INF_MANEUVER);
  const rInfLong = p.redAgg.infWuvLong / rInfTot;
  const rInfClose = p.redAgg.infWuvClose / rInfTot;

  const bFirTot = Math.max(1e-4, p.blueAgg.mortarReachWuv + p.blueAgg.artyReachWuv);
  const bMortarShare = p.blueAgg.mortarReachWuv / bFirTot;
  const bArtyShare = p.blueAgg.artyReachWuv / bFirTot;

  const rFirTot = Math.max(1e-4, p.redAgg.mortarReachWuv + p.redAgg.artyReachWuv);
  const rMortarShare = p.redAgg.mortarReachWuv / rFirTot;
  const rArtyShare = p.redAgg.artyReachWuv / rFirTot;

  const bUasTot = Math.max(1e-4, p.blueAgg.domainStartWuv.UAS_EW - p.blueAgg.fixedWingCasStartWuv);
  const bLusShare = clampCofm(p.blueAgg.lusStrikeWuv / bUasTot, 0, 1);

  const rUasTot = Math.max(1e-4, p.redAgg.domainStartWuv.UAS_EW - p.redAgg.fixedWingCasStartWuv);
  const rLusShare = clampCofm(p.redAgg.lusStrikeWuv / rUasTot, 0, 1);

  const bRotaryArmShare =
    p.blueAgg.domainStartWuv.ARMOR_AT > 1e-4
      ? clampCofm(p.blueAgg.rotaryAvnStartWuv / p.blueAgg.domainStartWuv.ARMOR_AT, 0, 1)
      : 0;
  const rRotaryArmShare =
    p.redAgg.domainStartWuv.ARMOR_AT > 1e-4
      ? clampCofm(p.redAgg.rotaryAvnStartWuv / p.redAgg.domainStartWuv.ARMOR_AT, 0, 1)
      : 0;

  // Phase 1: Dead-Zone Closure + Obstacle Breach Delay (reduced 45% with Breach Platoon)
  const R_eng = Math.min(p.transect.distKm, p.visCapKm);
  const deadZoneKm = Math.max(0, R_eng - C.deadZoneThresholdKm);

  let baseMarchSpeed: number = C.marchSpeedMechKmPerMin;
  if (p.isSymmetricMeeting) {
    baseMarchSpeed = C.marchSpeedMtcKmPerMin;
  } else if (
    !p.blueIsDefender &&
    p.blueAgg.armoredHulls < 4 &&
    p.env.isvPosture === 'DISMOUNTED_CRAG_DEFILADE'
  ) {
    baseMarchSpeed = C.marchSpeedDismountKmPerMin;
  }
  const cragSlow = 1.0 - 0.36 * Math.min(1.0, p.effCragPct18 / 45.0);
  const siltSlow = p.env.weather === 'MONSOON_WADI_SILT' ? 0.76 : 1.0;
  const msrBoost = p.transect.msrPct >= 25 ? 1.12 : 1.0;
  const effMarchSpeed = Math.max(0.06, baseMarchSpeed * cragSlow * siltSlow * msrBoost);

  const t_closureMin = isAmbushMission
    ? 0
    : deadZoneKm > 0.05
      ? Math.min(22, Math.ceil(deadZoneKm / effMarchSpeed))
      : 0;

  const attackerHasBreachPlt = p.blueIsDefender
    ? p.redAgg.hasBreachOrSapper
    : p.blueAgg.hasBreachOrSapper;
  let rawBreachMin = 0;
  if (!p.isSymmetricMeeting && !isAmbushMission) {
    if (p.env.obstacles === 'FASCAM_4HR') {
      rawBreachMin = p.env.obstacleDirectFireOverwatch
        ? (p.threatActor === 'OLVANA' ? 28 : 36) + (p.effectiveTrp ? 4 : 0)
        : 10;
    } else if (p.env.obstacles === 'MINE_FASCAM_48HR') {
      rawBreachMin = p.env.obstacleDirectFireOverwatch
        ? (p.threatActor === 'OLVANA' ? 32 : 38) + (p.effectiveTrp ? 4 : 0)
        : 12;
    } else if (p.env.obstacles === 'WIRE_DISRUPT') {
      rawBreachMin = p.env.obstacleDirectFireOverwatch ? (p.effectiveTrp ? 16 : 13) : 5;
    } else if (p.env.mission === 'BREACH_FORTIFIED') {
      rawBreachMin = 26;
    }
  }
  const t_breachMin = attackerHasBreachPlt
    ? Math.round(rawBreachMin * C.breachPltReductionMult)
    : rawBreachMin;
  const t_approachBreach = t_closureMin + t_breachMin;

  // Echelon Depth, Defile Aperture & Terrain Tempo
  const totalStartFe = Math.max(0.06, p.blueStartFe + p.redStartFe);
  const echelonTempo = Math.max(0.55, Math.min(1.42, 1.16 / Math.pow(0.35 + totalStartFe, 0.30)));
  const throatRatio =
    p.passThroatWidth18M && p.passThroatWidth18M < p.activeFrontageM
      ? p.passThroatWidth18M / Math.max(200, p.activeFrontageM)
      : 1.0;
  const canalTempo = throatRatio < 1.0 ? 0.20 + 0.80 * Math.pow(throatRatio, 0.58) : 1.0;

  const openFrac = p.transect.openBasinPct / 100.0;
  let terrainTempo = 1.0;
  let hazardApertureScale = 1.0;
  if (p.isMout) {
    terrainTempo = 0.72;
    hazardApertureScale = 0.62;
  } else if (p.effCragPct18 >= 18) {
    const cragDepth = Math.min(1.0, (p.effCragPct18 - 10) / 34.0);
    terrainTempo = 1.0 - 0.30 * cragDepth;
    hazardApertureScale = 1.0 - 0.38 * cragDepth;
  } else if (openFrac >= 0.48 && (p.isSymmetricMeeting || p.env.obstacles === 'NONE')) {
    terrainTempo = 1.24 + 0.58 * openFrac * (0.4 + 0.6 * (p.transect.losClearPct / 100.0));
    hazardApertureScale = 1.22;
  }

  const isFortifiedBelt =
    !p.isSymmetricMeeting &&
    (p.env.obstacles === 'FASCAM_4HR' || p.env.obstacles === 'MINE_FASCAM_48HR') &&
    p.env.obstacleDirectFireOverwatch;
  const fortifiedMethodicalScale = isFortifiedBelt ? 0.74 : 1.0;
  const dynamicHazardCap =
    C.maxDomainHazardPerMin *
    (0.18 + 0.82 * canalTempo) *
    hazardApertureScale *
    fortifiedMethodicalScale;

  const blueIsPureAtgmInf =
    p.blueAgg.hasExplicitAtgmUbl &&
    p.blueAgg.armoredHulls < 4 &&
    p.blueAgg.atgmTankShootersTotal > 0;
  const redIsPureAtgmInf =
    p.redAgg.hasExplicitAtgmUbl &&
    p.redAgg.armoredHulls < 4 &&
    p.redAgg.atgmTankShootersTotal > 0;

  const envTempo =
    (p.env.weather === 'BLOWING_DUST' || p.env.weather === 'MONSOON_WADI_SILT' ? 0.90 : 1.0) *
    (p.env.illumination === 'NIGHT_ZERO_ILLUM' ? 0.92 : 1.0);

  const kSq = C.kSquareDirectBase * echelonTempo * canalTempo * terrainTempo * envTempo;
  const kLin = C.kLinearFiresBase * echelonTempo * (0.55 + 0.45 * canalTempo) * envTempo;
  const kUas = C.kHunterUasBase * echelonTempo;
  const vanguardAperture = Math.max(0.15, Math.min(0.32, 0.16 + 0.16 * throatRatio));

  const isMineBelt =
    !p.isSymmetricMeeting &&
    (p.env.obstacles === 'FASCAM_4HR' || p.env.obstacles === 'MINE_FASCAM_48HR');
  const blueBreakFrac = p.isSymmetricMeeting
    ? C.breakpointAttackerHasty
    : isDelayMission
      ? 0.18
      : p.blueIsDefender
        ? C.breakpointDefenderPen
        : p.env.mission === 'DELIBERATE_ATTACK' ||
            p.env.mission === 'DELIBERATE_ATK_HASTY_DEF' ||
            p.env.mission === 'FIX_ATTACK' ||
            p.env.mission === 'BREACH_FORTIFIED'
          ? C.breakpointAttackerDelib
          : C.breakpointAttackerHasty;
  const redBreakFrac = p.isSymmetricMeeting
    ? C.breakpointAttackerHasty
    : !p.blueIsDefender
      ? C.breakpointDefenderPen
      : p.env.mission === 'PREPARED_DEFENSE' || isMineBelt
        ? C.breakpointAttackerDelib
        : C.breakpointAttackerHasty;

  const pkAtEffBlue = Math.max(
    0.50,
    p.blueAgg.weightedAtgmPk *
      (p.env.illumination === 'THERMAL_CROSSOVER' ? 0.88 : 1.0) *
      (p.env.reconState === 'SEEING_FIRST' ? 1.06 : 1.0),
  );
  const pkAtEffRed = Math.max(
    0.50,
    p.redAgg.weightedAtgmPk * (p.env.illumination === 'THERMAL_CROSSOVER' ? 0.88 : 1.0),
  );

  const redShoradDamp = p.redAgg.shoradWuv >= 3.0 ? 0.76 : 1.0;
  const blueShoradDamp = p.blueAgg.shoradWuv >= 3.0 ? 0.76 : 1.0;
  const baseInfCloseAtBonus = p.isMout || p.effCragPct18 >= 24 ? 0.62 : 0.36;
  const bCloseHeatBoost = 0.48 * (p.blueCloseHeatScale ?? 0);
  const rCloseHeatBoost = 0.48 * (p.redCloseHeatScale ?? 0);
  const infCloseAtBonusBlue = baseInfCloseAtBonus + bCloseHeatBoost;
  const infCloseAtBonusRed = baseInfCloseAtBonus + rCloseHeatBoost;

  // Ambush Short-Window Volley (Min 1..t_volleyEnd) & Reverse-Slope Break-Contact / Pursuit Window
  const ambushBaseVolleyMin =
    p.blueStartFe < 0.20 ? 11 : p.blueStartFe < 0.78 ? 13 : 16;
  const ambushFixBonusMin =
    isAmbushMission && p.env.obstacles !== 'NONE' && p.env.obstacleDirectFireOverwatch ? 1 : 0;
  const t_ambushVolleyEnd = ambushBaseVolleyMin + ambushFixBonusMin;
  const t_ambushPursuitMin =
    isAmbushMission && amb
      ? Math.round(1 + 18 * Math.pow(1.0 - amb.qEgress, 1.35))
      : 0;
  const t_ambushEgressEnd = t_ambushVolleyEnd + t_ambushPursuitMin;

  const blueExposedSoftMult =
    p.blueAgg.armoredHulls < 4 &&
    (p.env.isvPosture === 'MOUNTED_EXPOSED_ISV' || (openFrac >= 0.5 && R_eng > 2.8))
      ? 1.18
      : 1.0;
  const redExposedSoftMult =
    p.redAgg.armoredHulls < 4 && openFrac >= 0.5 && R_eng > 2.8 ? 1.18 : 1.0;

  const blueHasDeepCounterfire =
    p.blueAgg.himarsLaunchersTotal > 0 || p.blueAgg.organicReconGsrWuv > 3.0;
  const redHasDeepCounterfire =
    p.redAgg.himarsLaunchersTotal > 0 || p.redAgg.organicReconGsrWuv > 3.0;

  let finalMin: number = C.maxHorizonMin;
  let stopReason: CofmOdeOutput['stopReason'] = 'PROTRACTED_STALEMATE_180M';

  for (let t = 1; t <= 240; t++) {
    let rKm: number;
    if (isAmbushMission && amb) {
      if (t <= t_ambushVolleyEnd) {
        rKm = R_eng;
      } else {
        // Withdrawing: ridge masks Blue if qEgress high; open desert opens pursuit range!
        const openPursuitStep = 0.14 * (1.0 - 0.75 * amb.qEgress);
        rKm = Math.min(p.visCapKm, R_eng + openPursuitStep * (t - t_ambushVolleyEnd));
      }
    } else if (t <= t_closureMin) {
      rKm = R_eng - (R_eng - 2.1) * (t / Math.max(1, t_closureMin));
    } else if (t <= t_approachBreach) {
      rKm = Math.min(R_eng, 1.95);
    } else {
      rKm = Math.max(0.85, Math.min(R_eng, 1.95) - 0.025 * (t - t_approachBreach));
    }

    const isBreaching = !isAmbushMission && t > t_closureMin && t <= t_approachBreach;
    const gB_arm =
      Ba > 0 ? directArmorRangeFrac(rKm, bArmGt38, bArm26_38, bArmLe25, p.blueAgg.maxDirectRangeKm) : 0;
    const gR_arm =
      Ra > 0 ? directArmorRangeFrac(rKm, rArmGt38, rArm26_38, rArmLe25, p.redAgg.maxDirectRangeKm) : 0;
    const gB_inf = Bi > 0 ? directInfRangeFrac(rKm, bInfLong, bInfClose) : 0;
    const gR_inf = Ri > 0 ? directInfRangeFrac(rKm, rInfLong, rInfClose) : 0;

    let bluePhaseMult = 1.0;
    let redPhaseMult = 1.0;
    let ambushRedFiresDelayMult = 1.0;
    let ambushBlueFiresMult = 1.0;
    if (isAmbushMission && amb) {
      const hasKzBlock = p.env.obstacles !== 'NONE' && p.env.obstacleDirectFireOverwatch;
      if (t <= 4) {
        // Min 1..4: First-volley surprise spike (1.60x at q=1) & shocked uncoiled Red return fire (0.40x at q=1)
        bluePhaseMult = (1.0 + 0.60 * amb.qAmbush) * (hasKzBlock ? 1.12 : 1.0);
        redPhaseMult = 1.0 - 0.60 * amb.qAmbush;
        ambushRedFiresDelayMult = 1.0 - 0.80 * amb.qAmbush;
        ambushBlueFiresMult = 1.0 + 0.25 * amb.qAmbush;
      } else if (t <= t_ambushVolleyEnd) {
        // Min 5..t_volleyEnd: Red vanguard slews 30mm/125mm turrets & SP howitzers begin counter-battery
        const frac = (t - 4) / Math.max(1, t_ambushVolleyEnd - 4);
        bluePhaseMult = (0.96 + 0.30 * amb.qAmbush) * (hasKzBlock ? 1.10 : 1.0);
        redPhaseMult = (1.0 - 0.22 * amb.qAmbush * (1.0 - 0.65 * frac)) * 1.12;
        ambushRedFiresDelayMult = (1.0 - 0.35 * amb.qAmbush) + 0.50 * amb.qAmbush * frac;
      } else {
        // Break-Contact Egress (t > t_volleyEnd): clean behind crest if qEgress high, lethal pursuit if exposed!
        bluePhaseMult = 0.16 + 0.14 * amb.qEgress;
        ambushBlueFiresMult = 0.35 + 0.25 * amb.qEgress;
        redPhaseMult =
          amb.qEgress >= 0.72
            ? 0.42 * (1.0 - 0.55 * amb.qEgress)
            : 1.35 + 0.85 * Math.pow(1.0 - amb.qEgress, 1.20);
        ambushRedFiresDelayMult =
          amb.qEgress >= 0.72 ? 0.55 * (1.0 - 0.45 * amb.qEgress) : 1.25;
      }
    } else {
      if (t <= t_closureMin && !p.isSymmetricMeeting) {
        if (p.blueIsDefender) redPhaseMult = 0.72;
        else bluePhaseMult = 0.72;
      } else if (isBreaching) {
        if (p.blueIsDefender) {
          bluePhaseMult = vanguardAperture * (p.effectiveTrp ? 1.28 : 1.12);
          redPhaseMult = vanguardAperture * (attackerHasBreachPlt ? 0.55 : 0.34);
        } else {
          redPhaseMult = vanguardAperture * (p.effectiveTrp ? 1.28 : 1.12);
          bluePhaseMult = vanguardAperture * (attackerHasBreachPlt ? 0.55 : 0.34);
        }
      }
      if (t <= 6) {
        if (p.env.reconState === 'BLIND_STRIPPED') bluePhaseMult *= 0.55;
        else if (p.env.reconState === 'SEEING_FIRST') bluePhaseMult *= 1.15;
      }
    }

    const bGenAmmoMult = bGenAmmoStock >= 0.25 ? 1.0 : 0.40 + 0.60 * (bGenAmmoStock / 0.25);
    const rGenAmmoMult = rGenAmmoStock >= 0.25 ? 1.0 : 0.40 + 0.60 * (rGenAmmoStock / 0.25);

    let bAtgmMult = bGenAmmoMult;
    if (p.blueAgg.hasExplicitAtgmUbl) {
      if (redHulls0 > 0) {
        if (bAmmoAtgm > 0) {
          const burst = blueIsPureAtgmInf ? C.atgmBurstLethalityMult : 1.0;
          const taper = bAmmoAtgm >= 2.0 ? 1.0 : 0.40 + 0.60 * (bAmmoAtgm / 2.0);
          bAtgmMult = burst * taper;
        } else {
          if (reloadCliffMin === null) reloadCliffMin = t;
          bAtgmMult = rKm <= 1.15 ? C.residualAtMultClose : C.residualAtMultStandoff;
        }
      } else {
        bAtgmMult = bAmmoAtgm > 0 ? 1.0 : 0.55;
      }
    }

    let rAtgmMult = rGenAmmoMult;
    if (p.redAgg.hasExplicitAtgmUbl) {
      if (blueHulls0 > 0) {
        if (rAmmoAtgm > 0) {
          const burst = redIsPureAtgmInf ? C.atgmBurstLethalityMult : 1.0;
          const taper = rAmmoAtgm >= 2.0 ? 1.0 : 0.40 + 0.60 * (rAmmoAtgm / 2.0);
          rAtgmMult = burst * taper;
        } else {
          rAtgmMult = rKm <= 1.15 ? C.residualAtMultClose : C.residualAtMultStandoff;
        }
      } else {
        rAtgmMult = rAmmoAtgm > 0 ? 1.0 : 0.55;
      }
    }

    const bSaMult = p.blueAgg.hasExplicitSmallArmsUbl
      ? bSaPct >= 18.0
        ? 1.0
        : 0.35 + 0.65 * (bSaPct / 18.0)
      : bGenAmmoMult;
    const rSaMult = p.redAgg.hasExplicitSmallArmsUbl
      ? rSaPct >= 18.0
        ? 1.0
        : 0.35 + 0.65 * (rSaPct / 18.0)
      : rGenAmmoMult;

    const bFiresMult = p.blueAgg.hasExplicitFiresUbl
      ? (bAmmoMtr > 0 ? bMortarShare : 0.0) + (bAmmoArty > 0 ? bArtyShare : 0.0)
      : bGenAmmoMult;
    const rFiresMult = p.redAgg.hasExplicitFiresUbl
      ? (rAmmoMtr > 0 ? rMortarShare : 0.0) + (rAmmoArty > 0 ? rArtyShare : 0.0)
      : rGenAmmoMult;

    const bLusMult = p.blueAgg.hasExplicitLusUbl
      ? bAmmoLus > 0
        ? 1.0
        : Math.max(0.08, 0.25 * (1.0 - bLusShare))
      : bGenAmmoMult;
    const rLusMult = p.redAgg.hasExplicitLusUbl
      ? rAmmoLus > 0
        ? 1.0
        : Math.max(0.08, 0.25 * (1.0 - rLusShare))
      : rGenAmmoMult;

    const towedOpenB =
      p.towedCounterfireBlue && t <= 4 ? 1.0 + 0.47 * p.towedBlueShare : 1.0;
    const towedOpenR =
      p.towedCounterfireRed && t <= 4 ? 1.0 + 0.47 * p.towedRedShare : 1.0;

    const obsCueBlue =
      Bu + Bcas > 0.20 * (Bu0 + Bcas0 + 0.1) && !p.effectiveRedJamming ? 1.08 : 0.94;
    const obsCueRed =
      Ru + Rcas > 0.20 * (Ru0 + Rcas0 + 0.1) &&
      !p.effectiveBlueJamming &&
      !p.env.redIcpKineticKilled
        ? 1.08
        : 0.94;

    const Btot = Ba + Bi + Bf + Bu + Bcas;
    const Rtot = Ra + Ri + Rf + Ru + Rcas;

    const casSortieWindowMult = t <= 35 ? 1.0 : 0.45;
    const bRotaryShoradOdeDamp = 1.0 - (1.0 - redShoradDamp) * bRotaryArmShare;
    const rRotaryShoradOdeDamp = 1.0 - (1.0 - blueShoradDamp) * rRotaryArmShare;

    // Blue -> Red Attrition
    const breachFiresApertureB =
      isBreaching && p.blueIsDefender ? vanguardAperture * (p.effectiveTrp ? 1.45 : 1.10) : 1.0;
    const effBa = Ba * gB_arm * bAtgmMult * resBluePost * bluePhaseMult * bRotaryShoradOdeDamp;
    const effBi = Bi * gB_inf * bSaMult * resBluePost * bluePhaseMult;
    const effBf =
      Bf *
      bFiresMult *
      towedOpenB *
      obsCueBlue *
      breachFiresApertureB *
      ambushBlueFiresMult *
      (isBreaching && !p.blueIsDefender ? 0.72 : 1.0);
    const effBu =
      Bu *
      bLusMult *
      redShoradDamp *
      (isBreaching ? (p.blueIsDefender ? 0.65 : 0.75) : 1.0);
    const totCasB = Bcas > 0 ? kUas * 1.18 * Bcas * casSortieWindowMult : 0;

    const rManSum = Math.max(1e-4, Ra + Ri);
    const rArmWeight = Ra / rManSum;
    const rInfWeight = Ri / rManSum;

    const ambushVolleyBoostOnRed =
      isAmbushMission && amb && t <= t_ambushVolleyEnd
        ? (1.0 / Math.max(0.35, canalTempo)) * (0.95 + 0.75 * amb.qAmbush)
        : 1.0;
    const dfToRa =
      kSq *
      ambushVolleyBoostOnRed *
      (effBa * 1.12 + effBi * infCloseAtBonusBlue) *
      (0.35 + 0.65 * rArmWeight) *
      (Ra > 1e-5 ? 1 : 0);
    const dfToRi =
      kSq *
      ambushVolleyBoostOnRed *
      (effBa * 0.88 * redExposedSoftMult + effBi * 1.08) *
      (0.35 + 0.65 * rInfWeight) *
      (Ri > 1e-5 ? 1 : 0);

    const satR = (Ra + Ri) / Math.max(1e-4, 0.45 * R0 + 0.55 * Rtot);
    const totIfB = kLin * effBf * (0.30 + 0.70 * satR);
    const cbShareB =
      p.towedCounterfireRed && t > COFM_UNIFIED_V2_CONSTANTS.CALL_TOWED_COUNTERFIRE.openingSalvoWindowMin
        ? COFM_UNIFIED_V2_CONSTANTS.CALL_TOWED_COUNTERFIRE.counterBatteryShare
        : blueHasDeepCounterfire && Rf > 0.5
          ? 0.26
          : 0.12;
    const ifToRf = totIfB * cbShareB;
    const ifToRa = totIfB * (1.0 - cbShareB) * (0.42 * rArmWeight);
    const ifToRi = totIfB * (1.0 - cbShareB) * (1.0 - 0.42 * rArmWeight);

    const totUasB = kUas * effBu;
    const bUasArmorShare = Ra > 0.2 ? 0.42 + 0.24 * bLusShare : 0.10 + 0.05 * bLusShare;
    const bUasFiresShare = Rf > 0.2 ? 0.34 - 0.12 * bLusShare : 0.05;
    const bUasInfShare = 0.14 * (1 - bLusShare);
    const bUasUasShare = 0.10 + 0.02 * bLusShare;

    const bCasArmorShare = Ra > 0.2 ? 0.55 : 0.10;
    const bCasFiresShare = Rf > 0.2 ? 0.25 : 0.10;
    const bCasInfShare = Ri > 0.1 ? 1.0 - bCasArmorShare - bCasFiresShare : 0.0;

    const dmgRa = dfToRa + ifToRa + totUasB * bUasArmorShare + totCasB * bCasArmorShare;
    const dmgRi = dfToRi + ifToRi + totUasB * bUasInfShare + totCasB * bCasInfShare;
    const dmgRf = ifToRf + totUasB * bUasFiresShare + totCasB * bCasFiresShare;
    const dmgRu = totUasB * bUasUasShare + kSq * 0.08 * (effBa + effBi) * (Ru / Math.max(1, Rtot));

    // Red -> Blue Attrition (Exact Symmetric Form!)
    const breachFiresApertureR =
      isBreaching && !p.blueIsDefender ? vanguardAperture * (p.effectiveTrp ? 1.45 : 1.10) : 1.0;
    const effRa = Ra * gR_arm * rAtgmMult * resRedPost * redPhaseMult * rRotaryShoradOdeDamp;
    const effRi = Ri * gR_inf * rSaMult * resRedPost * redPhaseMult;
    const effRf =
      Rf *
      rFiresMult *
      towedOpenR *
      obsCueRed *
      breachFiresApertureR *
      ambushRedFiresDelayMult *
      (isBreaching && p.blueIsDefender ? 0.72 : 1.0);
    const effRu =
      Ru *
      rLusMult *
      blueShoradDamp *
      (isBreaching ? (!p.blueIsDefender ? 0.65 : 0.75) : 1.0);
    const totCasR = Rcas > 0 ? kUas * 1.18 * Rcas * casSortieWindowMult : 0;

    const bManSum = Math.max(1e-4, Ba + Bi);
    const bArmWeight = Ba / bManSum;
    const bInfWeight = Bi / bManSum;

    const ambushPursuitBoostOnBlue =
      isAmbushMission && amb
        ? t <= t_ambushVolleyEnd
          ? (t >= 5 ? (1.0 / Math.max(0.38, canalTempo)) * 1.65 : 1.18)
          : amb.qEgress < 0.55
            ? 1.05 + 0.90 * (1.0 - amb.qEgress)
            : 1.0
        : 1.0;
    const dfToBa =
      kSq *
      ambushPursuitBoostOnBlue *
      (effRa * 1.12 + effRi * infCloseAtBonusRed) *
      (0.35 + 0.65 * bArmWeight) *
      (Ba > 1e-5 ? 1 : 0);
    const dfToBi =
      kSq *
      ambushPursuitBoostOnBlue *
      (effRa * 0.88 * blueExposedSoftMult + effRi * 1.08) *
      (0.35 + 0.65 * bInfWeight) *
      (Bi > 1e-5 ? 1 : 0);

    const satB = (Ba + Bi) / Math.max(1e-4, 0.45 * B0 + 0.55 * Btot);
    const totIfR = kLin * effRf * (0.30 + 0.70 * satB);
    const cbShareR =
      p.towedCounterfireBlue && t > COFM_UNIFIED_V2_CONSTANTS.CALL_TOWED_COUNTERFIRE.openingSalvoWindowMin
        ? COFM_UNIFIED_V2_CONSTANTS.CALL_TOWED_COUNTERFIRE.counterBatteryShare
        : redHasDeepCounterfire && Bf > 0.5
          ? 0.26
          : 0.12;
    const ifToBf = totIfR * cbShareR;
    const ifToBa = totIfR * (1.0 - cbShareR) * (0.42 * bArmWeight);
    const ifToBi = totIfR * (1.0 - cbShareR) * (1.0 - 0.42 * bArmWeight);

    const totUasR = kUas * effRu;
    const rUasArmorShare = Ba > 0.2 ? 0.42 + 0.24 * rLusShare : 0.10 + 0.05 * rLusShare;
    const rUasFiresShare = Bf > 0.2 ? 0.34 - 0.12 * rLusShare : 0.05;
    const rUasInfShare = 0.14 * (1 - rLusShare);
    const rUasUasShare = 0.10 + 0.02 * rLusShare;

    const rCasArmorShare = Ba > 0.2 ? 0.55 : 0.10;
    const rCasFiresShare = Bf > 0.2 ? 0.25 : 0.10;
    const rCasInfShare = Bi > 0.1 ? 1.0 - rCasArmorShare - rCasFiresShare : 0.0;

    const dmgBa = dfToBa + ifToBa + totUasR * rUasArmorShare + totCasR * rCasArmorShare;
    const dmgBi = dfToBi + ifToBi + totUasR * rUasInfShare + totCasR * rCasInfShare;
    const dmgBf = ifToBf + totUasR * rUasFiresShare + totCasR * rCasFiresShare;
    const dmgBu = totUasR * rUasUasShare + kSq * 0.08 * (effRa + effRi) * (Bu / Math.max(1, Btot));

    // Positivity-Preserving Saturated 2nd-Order Rational Step
    const hMaxBase = isBreaching ? dynamicHazardCap * 0.32 : dynamicHazardCap;
    const hMaxRed =
      isAmbushMission && amb && t <= t_ambushVolleyEnd
        ? Math.max(hMaxBase, C.maxDomainHazardPerMin * (0.76 + 0.46 * amb.qAmbush))
        : hMaxBase;
    const hMaxBlue =
      isAmbushMission && amb
        ? t <= t_ambushVolleyEnd
          ? 0.022 * (1.15 - 0.22 * amb.qAmbush)
          : amb.qEgress >= 0.72
            ? 0.010
            : Math.max(hMaxBase, 0.0215 * (1.0 - 0.45 * amb.qEgress))
        : hMaxBase;
    const rDen = 0.14 * Rtot + 1e-4;
    const bDen = 0.14 * Btot + 1e-4;

    const rawHRa = dmgRa / (Ra + rDen);
    const rawHRi = dmgRi / (Ri + rDen);
    const rawHRf = dmgRf / (Rf + rDen);
    const rawHRu = dmgRu / (Ru + rDen);

    const rawHBa = dmgBa / (Ba + bDen);
    const rawHBi = dmgBi / (Bi + bDen);
    const rawHBf = dmgBf / (Bf + bDen);
    const rawHBu = dmgBu / (Bu + bDen);

    const hRa = (hMaxRed * rawHRa) / (hMaxRed + rawHRa);
    const hRi = (hMaxRed * rawHRi) / (hMaxRed + rawHRi);
    const hRf = (hMaxRed * rawHRf) / (hMaxRed + rawHRf);
    const hRu = (hMaxRed * rawHRu) / (hMaxRed + rawHRu);

    const hBa = (hMaxBlue * rawHBa) / (hMaxBlue + rawHBa);
    const hBi = (hMaxBlue * rawHBi) / (hMaxBlue + rawHBi);
    const hBf = (hMaxBlue * rawHBf) / (hMaxBlue + rawHBf);
    const hBu = (hMaxBlue * rawHBu) / (hMaxBlue + rawHBu);

    const prevRa = Ra;
    const prevBa = Ba;
    Ra = Ra / (1.0 + hRa + 0.5 * hRa * hRa);
    Ri = Ri / (1.0 + hRi + 0.5 * hRi * hRi);
    Rf = Rf / (1.0 + hRf + 0.5 * hRf * hRf);
    Ru = Ru / (1.0 + hRu + 0.5 * hRu * hRu);

    Ba = Ba / (1.0 + hBa + 0.5 * hBa * hBa);
    Bi = Bi / (1.0 + hBi + 0.5 * hBi * hBi);
    Bf = Bf / (1.0 + hBf + 0.5 * hBf * hBf);
    Bu = Bu / (1.0 + hBu + 0.5 * hBu * hBu);

    // Fixed-wing CAS is immune to ground direct/indirect maneuver hull attrition; ONLY active enemy SHORAD attrits air
    if (Bcas > 0 && p.redAgg.shoradWuv >= 3.0 && t <= 35) {
      const hBcas =
        (p.effectiveBlueJamming || p.env.redIcpKineticKilled ? 0.0022 : 0.0042) *
        clampCofm(p.redAgg.shoradWuv / 8.6, 0.5, 1.8);
      Bcas = Bcas / (1.0 + hBcas + 0.5 * hBcas * hBcas);
    }
    if (Rcas > 0 && p.blueAgg.shoradWuv >= 3.0 && t <= 35) {
      const hRcas =
        (p.effectiveRedJamming ? 0.0022 : 0.0042) *
        clampCofm(p.blueAgg.shoradWuv / 8.6, 0.5, 1.8);
      Rcas = Rcas / (1.0 + hRcas + 0.5 * hRcas * hRcas);
    }

    // Minute-by-Minute Class V Expenditure
    const survBaFrac = Ba0 > 1e-4 ? Ba / Ba0 : 0;
    const survBfFrac = Bf0 > 1e-4 ? Bf / Bf0 : 0;
    const survBuFrac = Bu0 > 1e-4 ? Bu / Bu0 : 0;
    const survRaFrac = Ra0 > 1e-4 ? Ra / Ra0 : 0;
    const survRfFrac = Rf0 > 1e-4 ? Rf / Rf0 : 0;
    const survRuFrac = Ru0 > 1e-4 ? Ru / Ru0 : 0;

    if (bAmmoAtgm > 0 && gB_arm > 0 && p.blueAgg.atgmTankShootersTotal > 0) {
      const activeShooters = p.blueAgg.atgmTankShootersTotal * survBaFrac * gB_arm;
      let dAtgm = 0;
      if (redHulls0 > 0 && Ra > 1e-3) {
        const dRaTotal = Math.max(0, prevRa - Ra);
        const atShareOfRaDmg =
          dmgRa > 1e-6 ? (kSq * effBa * 1.12 * (0.35 + 0.65 * rArmWeight)) / dmgRa : 0;
        const hullsKilledByAt =
          redHulls0 * ((dRaTotal * Math.min(1, atShareOfRaDmg)) / Math.max(1e-4, Ra0));
        const battlefieldPk = pkAtEffBlue * 0.85;
        const killDrivenShots = hullsKilledByAt / battlefieldPk;
        const liveRedHulls = redHulls0 * survRaFrac;
        const totalPrecisionKillsLeft = (bAmmoAtgm + bAmmoLus * 0.75) * battlefieldPk;
        const inShotDeficit = liveRedHulls * 0.45 > totalPrecisionKillsLeft;
        const deficitCadence = inShotDeficit
          ? activeShooters * (isBreaching ? 0.15 : 0.24)
          : 0;
        dAtgm = Math.max(killDrivenShots, deficitCadence);
      } else {
        dAtgm = 0.02 * activeShooters;
      }
      const maxRatePerMin = Math.max(0.35, activeShooters * 0.36);
      bAmmoAtgm = Math.max(0, bAmmoAtgm - Math.min(bAmmoAtgm, Math.min(maxRatePerMin, dAtgm)));
      if (bAmmoAtgm <= 0.05) {
        bAmmoAtgm = 0;
        if (reloadCliffMin === null && redHulls0 > 0) reloadCliffMin = t;
      }
    }

    if (rAmmoAtgm > 0 && gR_arm > 0 && p.redAgg.atgmTankShootersTotal > 0) {
      const activeShooters = p.redAgg.atgmTankShootersTotal * survRaFrac * gR_arm;
      let dAtgm = 0;
      if (blueHulls0 > 0 && Ba > 1e-3) {
        const dBaTotal = Math.max(0, prevBa - Ba);
        const atShareOfBaDmg =
          dmgBa > 1e-6 ? (kSq * effRa * 1.12 * (0.35 + 0.65 * bArmWeight)) / dmgBa : 0;
        const hullsKilledByAt =
          blueHulls0 * ((dBaTotal * Math.min(1, atShareOfBaDmg)) / Math.max(1e-4, Ba0));
        const battlefieldPk = pkAtEffRed * 0.85;
        const killDrivenShots = hullsKilledByAt / battlefieldPk;
        const liveBlueHulls = blueHulls0 * survBaFrac;
        const totalPrecisionKillsLeft = (rAmmoAtgm + rAmmoLus * 0.75) * battlefieldPk;
        const inShotDeficit = liveBlueHulls * 0.45 > totalPrecisionKillsLeft;
        const deficitCadence = inShotDeficit
          ? activeShooters * (isBreaching ? 0.15 : 0.24)
          : 0;
        dAtgm = Math.max(killDrivenShots, deficitCadence);
      } else {
        dAtgm = 0.02 * activeShooters;
      }
      const maxRatePerMin = Math.max(0.35, activeShooters * 0.36);
      rAmmoAtgm = Math.max(0, rAmmoAtgm - Math.min(rAmmoAtgm, Math.min(maxRatePerMin, dAtgm)));
      if (rAmmoAtgm <= 0.05) rAmmoAtgm = 0;
    }

    if (bAmmoLus > 0 && p.blueAgg.lusTeamsTotal > 0) {
      const activeLusTeams = p.blueAgg.lusTeamsTotal * survBuFrac;
      const lusPhase = isBreaching ? 0.80 : 1.0;
      const dLus =
        activeLusTeams * 0.052 * p.uasSortieEnvMultBlue * lusPhase * (Rtot / R0 > 0.15 ? 1.0 : 0.35);
      bAmmoLus = Math.max(0, bAmmoLus - Math.min(bAmmoLus, dLus));
    }
    if (rAmmoLus > 0 && p.redAgg.lusTeamsTotal > 0) {
      const activeLusTeams = p.redAgg.lusTeamsTotal * survRuFrac;
      const lusPhase = isBreaching ? 0.80 : 1.0;
      const dLus =
        activeLusTeams * 0.052 * p.uasSortieEnvMultRed * lusPhase * (Btot / B0 > 0.15 ? 1.0 : 0.35);
      rAmmoLus = Math.max(0, rAmmoLus - Math.min(rAmmoLus, dLus));
    }

    if (bAmmoMtr > 0 && p.blueAgg.mortarTubesTotal > 0 && rKm <= 7.2) {
      const activeMtrs = p.blueAgg.mortarTubesTotal * survBfFrac;
      const mtrTempo = isBreaching ? 0.44 : t <= t_closureMin ? 0.15 : 0.25;
      const dMtr = activeMtrs * (rKm <= 5.6 ? 1.0 : 0.55) * mtrTempo;
      bAmmoMtr = Math.max(0, bAmmoMtr - Math.min(bAmmoMtr, dMtr));
    }
    if (rAmmoMtr > 0 && p.redAgg.mortarTubesTotal > 0 && rKm <= 7.2) {
      const activeMtrs = p.redAgg.mortarTubesTotal * survRfFrac;
      const mtrTempo = isBreaching ? 0.44 : t <= t_closureMin ? 0.15 : 0.25;
      const dMtr = activeMtrs * (rKm <= 5.6 ? 1.0 : 0.55) * mtrTempo;
      rAmmoMtr = Math.max(0, rAmmoMtr - Math.min(rAmmoMtr, dMtr));
    }

    if (bAmmoArty > 0 && p.blueAgg.artyTubesTotal + p.blueAgg.himarsLaunchersTotal > 0) {
      const activeTubes = p.blueAgg.artyTubesTotal * survBfFrac;
      const activeHimars = p.blueAgg.himarsLaunchersTotal * survBfFrac;
      const artyTempo = isBreaching && p.effectiveTrp ? 0.42 : t <= t_closureMin ? 0.20 : 0.26;
      const cfRateDamp = p.towedCounterfireBlue && t > 4 ? 1.0 - 0.32 * p.towedBlueShare : 1.0;
      const dArty = activeTubes * artyTempo * cfRateDamp + activeHimars * 0.08;
      bAmmoArty = Math.max(0, bAmmoArty - Math.min(bAmmoArty, dArty));
    }
    if (rAmmoArty > 0 && p.redAgg.artyTubesTotal + p.redAgg.himarsLaunchersTotal > 0) {
      const activeTubes = p.redAgg.artyTubesTotal * survRfFrac;
      const activeHimars = p.redAgg.himarsLaunchersTotal * survRfFrac;
      const artyTempo = isBreaching && p.effectiveTrp ? 0.42 : t <= t_closureMin ? 0.20 : 0.26;
      const cfRateDamp = p.towedCounterfireRed && t > 4 ? 1.0 - 0.32 * p.towedRedShare : 1.0;
      const dArty = activeTubes * artyTempo * cfRateDamp + activeHimars * 0.08;
      rAmmoArty = Math.max(0, rAmmoArty - Math.min(rAmmoArty, dArty));
    }

    if (bSaPct > 0 && Bi0 > 1e-4 && p.blueAgg.hasExplicitSmallArmsUbl) {
      const maawsBurnBoost =
        rKm <= 0.68 && redHulls0 > 0 ? 1.0 + 1.45 * (p.blueCloseHeatScale ?? 0) : 1.0;
      const closeFactor =
        gB_inf *
        (t <= t_closureMin ? 0.08 : isBreaching ? 0.35 : 1.0) *
        (p.isMout || rKm <= 1.35 ? 1.05 : 0.62) *
        maawsBurnBoost;
      bSaPct = Math.max(0, bSaPct - Math.min(bSaPct, 0.36 * closeFactor));
    }
    if (rSaPct > 0 && Ri0 > 1e-4 && p.redAgg.hasExplicitSmallArmsUbl) {
      const maawsBurnBoostR =
        rKm <= 0.68 && blueHulls0 > 0 ? 1.0 + 1.45 * (p.redCloseHeatScale ?? 0) : 1.0;
      const closeFactor =
        gR_inf *
        (t <= t_closureMin ? 0.08 : isBreaching ? 0.35 : 1.0) *
        (p.isMout || rKm <= 1.35 ? 1.05 : 0.62) *
        maawsBurnBoostR;
      rSaPct = Math.max(0, rSaPct - Math.min(rSaPct, 0.36 * closeFactor));
    }

    const bFireLoad = gB_arm * 0.55 + gB_inf * 0.25 + (Bf > 0.5 ? 0.20 : 0);
    const rFireLoad =
      (gR_arm * 0.55 + gR_inf * 0.25 + (Rf > 0.5 ? 0.20 : 0)) *
      (p.env.redIcpKineticKilled ? 1.22 : 1.0);
    bGenAmmoStock = Math.max(0, bGenAmmoStock - 0.0082 * bFireLoad);
    rGenAmmoStock = Math.max(0, rGenAmmoStock - 0.0082 * rFireLoad);

    const Bnow_ground = Ba + Bi + Bf + Bu;
    const Rnow_ground = Ra + Ri + Rf + Ru;
    const Bnow = Bnow_ground + Bcas;
    const Rnow = Rnow_ground + Rcas;
    const blueLossFrac =
      B0_ground > 1.0
        ? Math.max(0, 1.0 - Bnow_ground / B0_ground)
        : Math.max(0, 1.0 - Bnow / B0);
    const redLossFrac =
      R0_ground > 1.0
        ? Math.max(0, 1.0 - Rnow_ground / R0_ground)
        : Math.max(0, 1.0 - Rnow / R0);

    if (isAmbushMission && amb) {
      if (blueLossFrac >= 0.43 && t >= 10) {
        finalMin = t;
        stopReason = 'DEFENDER_PENETRATED';
        break;
      }
      if (redLossFrac >= C.breakpointAttackerHasty && t >= 10) {
        finalMin = t;
        stopReason = 'ATTACKER_CULMINATED';
        break;
      }
      if (t >= t_ambushEgressEnd) {
        finalMin = t;
        stopReason =
          amb.qEgress >= 0.45 && blueLossFrac < 0.24
            ? 'AMBUSH_EGRESS_COMPLETE'
            : blueLossFrac >= 0.26
              ? 'DEFENDER_PENETRATED'
              : 'AMBUSH_EGRESS_COMPLETE';
        break;
      }
    } else if (isDelayMission && t >= Math.max(22, t_approachBreach + 16)) {
      const delayWindowComplete =
        t >= Math.max(30, t_approachBreach + 24) || blueLossFrac >= blueBreakFrac;
      if (redLossFrac >= redBreakFrac) {
        finalMin = t;
        stopReason = 'ATTACKER_CULMINATED';
        break;
      }
      if (delayWindowComplete) {
        finalMin = t;
        stopReason =
          blueLossFrac >= C.breakpointDefenderPen
            ? 'DEFENDER_PENETRATED'
            : 'DELAY_PHASE_LINE_DISENGAGE';
        break;
      }
    } else if (t >= C.minDecisionMin) {
      const blueHit = blueLossFrac >= blueBreakFrac;
      const redHit = redLossFrac >= redBreakFrac;
      if (blueHit || redHit) {
        finalMin = t;
        if (blueHit && redHit) stopReason = 'MUTUAL_CULMINATION';
        else if (blueHit) {
          stopReason = p.blueIsDefender ? 'DEFENDER_PENETRATED' : 'ATTACKER_CULMINATED';
        } else {
          stopReason =
            !p.blueIsDefender && !p.isSymmetricMeeting
              ? 'DEFENDER_PENETRATED'
              : 'ATTACKER_CULMINATED';
        }
        break;
      }
    }
    if (t >= C.maxHorizonMin) {
      finalMin = C.maxHorizonMin;
      stopReason = 'PROTRACTED_STALEMATE_180M';
      break;
    }
  }

  const Bend_ground = Ba + Bi + Bf + Bu;
  const Rend_ground = Ra + Ri + Rf + Ru;
  const Bend = Bend_ground + Bcas;
  const Rend = Rend_ground + Rcas;
  const blueLossFracExact =
    B0_ground > 1.0 ? Math.max(0, 1.0 - Bend_ground / B0_ground) : Math.max(0, 1.0 - Bend / B0);
  const redLossFracExact =
    R0_ground > 1.0 ? Math.max(0, 1.0 - Rend_ground / R0_ground) : Math.max(0, 1.0 - Rend / R0);
  const blueLossPct =
    Bcas0 > 0 && B0_ground <= 1.0 && blueLossFracExact < 0.005
      ? 0
      : Math.max(1, Math.min(92, Math.round(blueLossFracExact * 100)));
  const redLossPct =
    Rcas0 > 0 && R0_ground <= 1.0 && redLossFracExact < 0.005
      ? 0
      : Math.max(1, Math.min(92, Math.round(redLossFracExact * 100)));

  const remAtgm = Math.max(0, Math.round(bAmmoAtgm));
  const remLus = Math.max(0, Math.round(bAmmoLus));
  const remMtr = Math.max(0, Math.round(bAmmoMtr));
  const remArty = Math.max(0, Math.round(bAmmoArty));
  const remSaPct = Math.max(0, Math.round(bSaPct));

  return {
    estimatedDurationMin: finalMin,
    durLow: Math.max(isAmbushMission ? 9 : 12, Math.round(finalMin * 0.85)),
    durHigh: Math.round(finalMin * 1.15),
    t_closureMin,
    t_breachMin,
    t_approachBreach,
    stopReason,
    reloadCliffMin,
    blueLossPct,
    redLossPct,
    blueLossFracExact,
    redLossFracExact,
    blueDomainSurvival: {
      ARMOR_AT: Ba0 > 1e-4 ? Ba / Ba0 : 1.0,
      INF_MANEUVER: Bi0 > 1e-4 ? Bi / Bi0 : 1.0,
      INDIRECT_FIRES: Bf0 > 1e-4 ? Bf / Bf0 : 1.0,
      UAS_EW: Bu0 > 1e-4 ? Bu / Bu0 : Bcas0 > 1e-4 ? Bcas / Bcas0 : 1.0,
    },
    redDomainSurvival: {
      ARMOR_AT: Ra0 > 1e-4 ? Ra / Ra0 : 1.0,
      INF_MANEUVER: Ri0 > 1e-4 ? Ri / Ri0 : 1.0,
      INDIRECT_FIRES: Rf0 > 1e-4 ? Rf / Rf0 : 1.0,
      UAS_EW: Ru0 > 1e-4 ? Ru / Ru0 : Rcas0 > 1e-4 ? Rcas / Rcas0 : 1.0,
    },
    blueCasSurvival: Bcas0 > 1e-4 ? Bcas / Bcas0 : 1.0,
    redCasSurvival: Rcas0 > 1e-4 ? Rcas / Rcas0 : 1.0,
    ammoRemaining: {
      atgm: remAtgm,
      burnedAtgm: Math.max(0, startAtgm - remAtgm),
      pctAtgm: startAtgm > 0 ? Math.round((remAtgm / startAtgm) * 100) : 100,
      lus: remLus,
      burnedLus: Math.max(0, startLus - remLus),
      pctLus: startLus > 0 ? Math.round((remLus / startLus) * 100) : 100,
      mortar: remMtr,
      burnedMortar: Math.max(0, startMtr - remMtr),
      pctMortar: startMtr > 0 ? Math.round((remMtr / startMtr) * 100) : 100,
      arty: remArty,
      burnedArty: Math.max(0, startArty - remArty),
      pctArty: startArty > 0 ? Math.round((remArty / startArty) * 100) : 100,
      smallArmsPct: remSaPct,
      burnedSmallArmsPct: Math.max(0, startSaPct - remSaPct),
    },
  };
}

// ============================================================================
// 7C. UNIFIED 6-STAGE COFM V2 SCENARIO EVALUATOR
// ============================================================================

export function evaluateCofmScenario(state: CofmScenarioState): CofmEvaluationResult {
  const inferred = inferEchelonFrontageM(state.blueForces, state.redForces);
  const terrainSwathM = state.frontageOverrideM ?? 900;

  const liveMatches =
    state.liveMapTransect &&
    Math.hypot(
      state.liveMapTransect.origin.x - state.origin.x,
      state.liveMapTransect.origin.y - state.origin.y,
    ) < 40 &&
    Math.hypot(
      state.liveMapTransect.objective.x - state.objective.x,
      state.liveMapTransect.objective.y - state.objective.y,
    ) < 40 &&
    (state.frontageOverrideM === null ||
      Math.abs(state.liveMapTransect.frontageM - state.frontageOverrideM) < 60);

  const transect = liveMatches
    ? state.liveMapTransect!
    : computeOfflineSwathTransect(state.origin, state.objective, terrainSwathM);

  const weatherMeta =
    COFM_WEATHER_OPTIONS.find((w) => w.id === state.env.weather) || COFM_WEATHER_OPTIONS[0];
  const missionMeta =
    COFM_MISSION_OPTIONS.find((m) => m.id === state.env.mission) || COFM_MISSION_OPTIONS[0];
  const reconMeta =
    COFM_RECON_OPTIONS.find((r) => r.id === state.env.reconState) || COFM_RECON_OPTIONS[0];

  const isSymmetricMeeting = Boolean(
    missionMeta.isSymmetricMeeting || state.env.mission === 'MOVEMENT_TO_CONTACT',
  );
  const isAmbush = Boolean(missionMeta.isAmbush || state.env.mission === 'AMBUSH_DEFILE');
  const isPreparedDef = Boolean(
    missionMeta.isPreparedDef ||
      state.env.mission === 'PREPARED_DEFENSE' ||
      state.env.mission === 'DELIBERATE_ATTACK' ||
      state.env.mission === 'BREACH_FORTIFIED',
  );

  // Preliminary geo-join on fixed capture swath so adding units never mutates terrain features
  const prelimAssociations = geoJoinNamedTerrainFeatures(
    transect.origin,
    transect.objective,
    terrainSwathM,
    terrainSwathM,
  );
  const prelimPass = prelimAssociations.find((a) => a.kind === 'PASS_CHOKEPOINT');
  const isMout = prelimAssociations.some((a) => a.isMout);

  const visCapKm = isMout ? Math.min(weatherMeta.visCapKm, 1.2) : weatherMeta.visCapKm;
  const R_eng = Math.min(transect.distKm, visCapKm);

  const passCrossSectionCragPct =
    prelimPass && prelimPass.throatWidth18M && prelimPass.throatWidth18M < terrainSwathM
      ? Math.round((1 - prelimPass.throatWidth18M / terrainSwathM) * 58)
      : 0;
  const effCragPct18 = Math.max(transect.cragPct18, passCrossSectionCragPct);
  const cragIntensity =
    effCragPct18 > 8 ? clampCofm((effCragPct18 - 8) / 34, 0, 1.0) : 0.0;

  const blueIsDismounted = state.env.isvPosture === 'DISMOUNTED_CRAG_DEFILADE';
  const redIsDismounted = true;

  const blueAgg = aggregateSideV2(
    state.blueForces,
    'BLUE',
    R_eng,
    transect.distKm,
    transect,
    cragIntensity,
    isMout,
    isSymmetricMeeting,
    missionMeta.blueIsDefender,
    blueIsDismounted,
    state.classVCarryover,
  );
  const redAgg = aggregateSideV2(
    state.redForces,
    state.threatActor,
    R_eng,
    transect.distKm,
    transect,
    cragIntensity,
    isMout,
    isSymmetricMeeting,
    !isSymmetricMeeting && !missionMeta.blueIsDefender,
    redIsDismounted,
    null,
  );

  // Continuous echelon frontage for canalization & obstacle seal (smooth, 0 step jumps!)
  const blueReachManWuv =
    blueAgg.domainReachCragWuv.ARMOR_AT + blueAgg.domainReachCragWuv.INF_MANEUVER;
  const redReachManWuv =
    redAgg.domainReachCragWuv.ARMOR_AT + redAgg.domainReachCragWuv.INF_MANEUVER;
  const blueFrontageFloatM = computeSideManeuverFrontageFloatM(blueReachManWuv);
  const redFrontageFloatM = computeSideManeuverFrontageFloatM(redReachManWuv);
  const blueEchelonFrontageM = Math.round(computeSideManeuverFrontageFloatM(blueAgg.authManeuverWuv));
  const redEchelonFrontageM = Math.round(computeSideManeuverFrontageFloatM(redAgg.authManeuverWuv));
  const activeFrontageM =
    state.frontageOverrideM ?? Math.max(blueEchelonFrontageM, redEchelonFrontageM);
  const frontageEchelonLabel = state.frontageOverrideM
    ? `Manual (${activeFrontageM} m)`
    : inferred.label;

  const terrainAssociations = geoJoinNamedTerrainFeatures(
    transect.origin,
    transect.objective,
    activeFrontageM,
    terrainSwathM,
  );
  const passAssoc = terrainAssociations.find((a) => a.kind === 'PASS_CHOKEPOINT');

  const blueRawFe = Math.max(0.01, blueAgg.rawWuv / 100);
  const redRawFe = Math.max(0.01, redAgg.rawWuv / 100);
  const blueStartFe = Math.max(0.01, blueAgg.startWuv / 100);
  const redStartFe = Math.max(0.01, redAgg.startWuv / 100);

  // Organic + Toggle Idempotent CEMA Flags & Weather UAS Damping
  const effectiveBlueJamming = state.env.blueJammingRed || blueAgg.hasOrganicEwJammer;
  const effectiveRedJamming =
    (state.env.redJammingBlue || redAgg.hasOrganicEwJammer) && !state.env.redIcpKineticKilled;

  const uasWeatherMult =
    state.env.weather === 'HIGH_WINDS'
      ? 0.25
      : state.env.weather === 'BLOWING_DUST'
        ? 0.35
        : state.env.weather === 'AUG_SEP_HEAT_DA'
          ? 0.74
          : 1.0;

  const blueJamProfileOnBlue = computeCemaJammingForTarget(
    blueAgg.dominantFaction,
    R_eng,
    transect.losClearPct,
  );
  const redJamProfileOnRed = computeCemaJammingForTarget(
    redAgg.dominantFaction,
    R_eng,
    transect.losClearPct,
  );

  const towedBlueShare =
    blueAgg.domainReachCragWuv.INDIRECT_FIRES > 1e-4
      ? blueAgg.towedArtyReachWuv / blueAgg.domainReachCragWuv.INDIRECT_FIRES
      : 0;
  const towedRedShare =
    redAgg.domainReachCragWuv.INDIRECT_FIRES > 1e-4
      ? redAgg.towedArtyReachWuv / redAgg.domainReachCragWuv.INDIRECT_FIRES
      : 0;

  const towedCounterfireBlue =
    blueAgg.towedArtyReachWuv > 0 &&
    redAgg.domainStartWuv.INDIRECT_FIRES > 4.0 &&
    redAgg.maxFiresRangeKm >= COFM_UNIFIED_V2_CONSTANTS.CALL_TOWED_COUNTERFIRE.minSpFiresRangeKm &&
    !effectiveBlueJamming &&
    !state.env.redIcpKineticKilled;
  const towedCounterfireRed =
    redAgg.towedArtyReachWuv > 0 &&
    blueAgg.domainStartWuv.INDIRECT_FIRES > 4.0 &&
    blueAgg.maxFiresRangeKm >= COFM_UNIFIED_V2_CONSTANTS.CALL_TOWED_COUNTERFIRE.minSpFiresRangeKm &&
    !effectiveRedJamming;

  // Separated Anti-Armor Kill Budgets (Optical/IR ATGM+Tank vs RF-Jammable LUS vs Indirect Arty)
  const atgmKillDamp = state.env.illumination === 'THERMAL_CROSSOVER' ? 0.90 : 1.0;
  const blueLusKillDamp =
    uasWeatherMult * (effectiveRedJamming ? blueJamProfileOnBlue.lusKillDamp : 1.0);
  const redLusKillDamp =
    uasWeatherMult *
    (effectiveBlueJamming ? redJamProfileOnRed.lusKillDamp : 1.0) *
    (state.env.redIcpKineticKilled ? 0.65 : 1.0);

  const blueArtyKillDamp =
    (effectiveRedJamming ? blueJamProfileOnBlue.firesMult : 1.0) *
    (towedCounterfireBlue ? 1.0 - 0.32 * towedBlueShare : 1.0);
  const redArtyKillDamp =
    (effectiveBlueJamming ? redJamProfileOnRed.firesMult : 1.0) *
    (towedCounterfireRed ? 1.0 - 0.32 * towedRedShare : 1.0);

  // Close-Range (<= 0.68 km) 84mm MAAWS / Carl-G / AT4 / PF-98 / RPG-29 Plunge & Flank Kills
  // (Strictly 0.0 when R_eng > 0.68 km; exact mirror-symmetric across Blue, Olvana & Donovia)
  const redIsDismountedMirror = isSymmetricMeeting ? blueIsDismounted : true;
  const blueCloseHeat = computeCloseRangeSquadHeatProfile(
    blueAgg,
    redAgg,
    R_eng,
    transect.deltaElevM,
    transect.cragPct18,
    effCragPct18,
    transect.wadiMicroDefiladePct,
    isMout,
    blueIsDismounted,
  );
  const redCloseHeat = computeCloseRangeSquadHeatProfile(
    redAgg,
    blueAgg,
    R_eng,
    -transect.deltaElevM,
    transect.cragPct18,
    effCragPct18,
    transect.wadiMicroDefiladePct,
    isMout,
    redIsDismountedMirror,
  );

  const ambushProfile = isAmbush
    ? computeAmbushDefileProfile(
        transect,
        effCragPct18,
        passAssoc?.throatWidth18M,
        isMout,
        R_eng,
        state.env,
        effectiveRedJamming,
        effectiveBlueJamming,
        blueAgg,
        redAgg,
        state.frontageOverrideM,
      )
    : null;

  const casWeatherKillDamp =
    state.env.weather === 'BLOWING_DUST'
      ? 0.38
      : state.env.weather === 'HIGH_WINDS'
        ? 0.72
        : state.env.weather === 'AUG_SEP_HEAT_DA'
          ? 0.94
          : 1.0;
  const blueCasShoradDamp =
    redAgg.shoradWuv >= 3.0
      ? effectiveBlueJamming || state.env.redIcpKineticKilled
        ? 0.76
        : 0.62
      : 1.0;
  const redCasShoradDamp =
    blueAgg.shoradWuv >= 3.0 ? (effectiveRedJamming ? 0.76 : 0.62) : 1.0;

  const expectedAntiArmorKillsExact =
    blueAgg.expectedAtgmTankKillsRaw * atgmKillDamp +
    blueAgg.expectedLusKillsRaw * blueLusKillDamp +
    blueAgg.expectedArtyAtKillsRaw * blueArtyKillDamp +
    blueAgg.expectedCasKillsRaw * casWeatherKillDamp * blueCasShoradDamp +
    blueCloseHeat.closeRangeHeatKills;
  const expectedAntiArmorKills = Number(expectedAntiArmorKillsExact.toFixed(1));
  const closeRangeSquadHeatKills = Number(blueCloseHeat.closeRangeHeatKills.toFixed(1));

  const redExpectedAntiArmorKillsExact =
    redAgg.expectedAtgmTankKillsRaw * atgmKillDamp +
    redAgg.expectedLusKillsRaw * redLusKillDamp +
    redAgg.expectedArtyAtKillsRaw * redArtyKillDamp +
    redAgg.expectedCasKillsRaw * casWeatherKillDamp * redCasShoradDamp +
    redCloseHeat.closeRangeHeatKills;

  // --- STAGE 3: LiDAR SWATH, RANGE-REACH, CRAG/PASS/MOUT, MIRROR ΔZ & HARD-ARMOR SATURATION ---
  const lidarNotes: string[] = [];
  const openFrac = transect.openBasinPct / 100;

  const blueCloseHeatScale = blueCloseHeat.fCloseRange * blueCloseHeat.fPlungeFlank;
  const redCloseHeatScale = redCloseHeat.fCloseRange * redCloseHeat.fPlungeFlank;
  const blueAA = computeAntiArmorFactors(
    redAgg,
    expectedAntiArmorKillsExact,
    effCragPct18,
    isMout,
    R_eng,
    blueCloseHeatScale,
    ambushProfile ? ambushProfile.trappedRedHulls : undefined,
  );
  const redAA = computeAntiArmorFactors(
    blueAgg,
    redExpectedAntiArmorKillsExact,
    effCragPct18,
    isMout,
    R_eng,
    redCloseHeatScale,
  );

  const blueIsCanalized = !isSymmetricMeeting && !missionMeta.blueIsDefender;
  const redIsCanalized = !isSymmetricMeeting && missionMeta.blueIsDefender;

  const bArmorRes = applyPassCanalizationAndHardArmor(
    blueAgg.armorEntries,
    blueIsCanalized,
    isSymmetricMeeting,
    passAssoc,
    state.frontageOverrideM ?? blueFrontageFloatM,
    blueAA.armorAtMult,
    blueAA.armorAtMult,
  );
  const bInfRes = applyPassCanalizationAndHardArmor(
    blueAgg.infEntries,
    blueIsCanalized,
    isSymmetricMeeting,
    passAssoc,
    state.frontageOverrideM ?? blueFrontageFloatM,
    blueAA.armorAtMult,
    blueAA.infMult,
  );

  const rArmorRes = applyPassCanalizationAndHardArmor(
    redAgg.armorEntries,
    redIsCanalized,
    isSymmetricMeeting,
    passAssoc,
    state.frontageOverrideM ?? redFrontageFloatM,
    redAA.armorAtMult,
    redAA.armorAtMult,
  );
  const rInfRes = applyPassCanalizationAndHardArmor(
    redAgg.infEntries,
    redIsCanalized,
    isSymmetricMeeting,
    passAssoc,
    state.frontageOverrideM ?? redFrontageFloatM,
    redAA.armorAtMult,
    redAA.infMult,
  );

  const bDom: Record<CofmDomainId, number> = {
    ARMOR_AT: bArmorRes.armoredWuv + bArmorRes.unarmoredWuv,
    INF_MANEUVER: bInfRes.armoredWuv + bInfRes.unarmoredWuv,
    INDIRECT_FIRES: blueAgg.domainReachCragWuv.INDIRECT_FIRES,
    UAS_EW: blueAgg.domainReachCragWuv.UAS_EW,
  };
  const rDom: Record<CofmDomainId, number> = {
    ARMOR_AT: rArmorRes.armoredWuv + rArmorRes.unarmoredWuv,
    INF_MANEUVER: rInfRes.armoredWuv + rInfRes.unarmoredWuv,
    INDIRECT_FIRES: redAgg.domainReachCragWuv.INDIRECT_FIRES,
    UAS_EW: redAgg.domainReachCragWuv.UAS_EW,
  };

  const { blueHighGroundMult, redHighGroundMult } = computeHighGroundMultipliers(
    transect.deltaElevM,
    missionMeta,
  );

  bDom.ARMOR_AT *= blueHighGroundMult;
  bDom.INF_MANEUVER *= 1 + 0.65 * (blueHighGroundMult - 1);
  bDom.INDIRECT_FIRES *= 1 + 0.20 * (blueHighGroundMult - 1);

  rDom.ARMOR_AT *= redHighGroundMult;
  rDom.INF_MANEUVER *= 1 + 0.65 * (redHighGroundMult - 1);
  rDom.INDIRECT_FIRES *= 1 + 0.20 * (redHighGroundMult - 1);

  if (Math.abs(transect.deltaElevM) > 4) {
    if (transect.deltaElevM > 0) {
      lidarNotes.push(
        `Blue +${Math.round(transect.deltaElevM)}m ΔZ high-ground (${blueHighGroundMult.toFixed(2)}× B / ${redHighGroundMult.toFixed(2)}× R)`,
      );
    } else {
      lidarNotes.push(
        `Red +${Math.round(Math.abs(transect.deltaElevM))}m ΔZ high-ground (${redHighGroundMult.toFixed(2)}× R / ${blueHighGroundMult.toFixed(2)}× B)`,
      );
    }
  }
  if (cragIntensity > 0) {
    const rManStart = Math.max(
      0.01,
      redAgg.domainStartWuv.ARMOR_AT + redAgg.domainStartWuv.INF_MANEUVER,
    );
    const rManCrag =
      (redAgg.domainReachCragWuv.ARMOR_AT + redAgg.domainReachCragWuv.INF_MANEUVER) / rManStart;
    lidarNotes.push(
      `${effCragPct18}% >18° crags (${blueIsDismounted && blueAgg.armoredHulls === 0 ? `${(1 + 0.32 * cragIntensity).toFixed(2)}× Blue dismount defilade, ` : ''}Red mobility ${rManCrag.toFixed(2)}×)`,
    );
  }
  if (blueCloseHeat.closeRangeHeatKills >= 0.5) {
    lidarNotes.push(
      `Close-Range ≤680m MAAWS/AT4 Plunge (+${closeRangeSquadHeatKills} HEAT AT kills @ ${Math.round(R_eng * 1000)}m)`,
    );
  }
  if (isMout) {
    lidarNotes.push('MOUT urban compression (≤1.2 km LOS, Inf 1.30×, Armor hulls 0.68×, ATGM 1.15×)');
  }
  if (passAssoc?.throatWidth18M) {
    if (redIsCanalized && rArmorRes.avgCanalMult < 0.99) {
      lidarNotes.push(
        `CALL NTC Pass Compression (${passAssoc.throatWidth18M}m ≤18° throat -> Red ${rArmorRes.avgCanalMult.toFixed(2)}×)`,
      );
    } else if (blueIsCanalized && bArmorRes.avgCanalMult < 0.99) {
      lidarNotes.push(
        `Pass Chokepoint (${passAssoc.throatWidth18M}m ≤18° throat -> Blue ${bArmorRes.avgCanalMult.toFixed(2)}×)`,
      );
    }
  }
  if (blueAA.fHardEnemy >= 0.25 && blueAA.infMult < 0.90) {
    lidarNotes.push(
      `Hard-Armor Non-Penetration & AT Saturation (${redAgg.armoredHulls} Red hulls -> Blue soft Inf ${blueAA.infMult.toFixed(2)}×)`,
    );
  }
  if (R_eng > 2.6 && redAgg.maxDirectRangeKm > blueAgg.maxDirectRangeKm + 0.8) {
    lidarNotes.push(
      `Range-Envelope Standoff (${R_eng.toFixed(1)} km LOS: Blue max ${blueAgg.maxDirectRangeKm} km vs Red ${redAgg.maxDirectRangeKm} km)`,
    );
  }

  const blueAfterLidarFe =
    (bDom.ARMOR_AT + bDom.INF_MANEUVER + bDom.INDIRECT_FIRES + bDom.UAS_EW) / 100;
  const redAfterLidarFe =
    (rDom.ARMOR_AT + rDom.INF_MANEUVER + rDom.INDIRECT_FIRES + rDom.UAS_EW) / 100;

  // --- STAGE 4: MOJAVE HEAT/DA, AIRBORNE-ONLY WIND/DUST & ILLUMINATION ---
  const envNotes: string[] = [];

  if (state.env.illumination === 'MIDDAY_SHIMMER' && R_eng > 2.6) {
    if (redAgg.maxDirectRangeKm > 3.0) rDom.ARMOR_AT *= 0.91;
    if (blueAgg.maxDirectRangeKm > 3.0) bDom.ARMOR_AT *= 0.91;
    envNotes.push('Midday shimmer 0.91× >3km optics');
  } else if (state.env.illumination === 'THERMAL_CROSSOVER') {
    if (transect.distKm > 2.2) {
      if (isSymmetricMeeting && blueAgg.dominantFaction === redAgg.dominantFaction) {
        bDom.ARMOR_AT *= 0.88;
        rDom.ARMOR_AT *= 0.88;
      } else {
        rDom.ARMOR_AT *= 0.86;
        bDom.ARMOR_AT *= 0.92;
      }
    }
    envNotes.push('BMNT/EENT Thermal Crossover degrades >2.2km FLIR');
  } else if (state.env.illumination === 'NIGHT_HIGH_ILLUM') {
    if (isSymmetricMeeting && blueAgg.dominantFaction === redAgg.dominantFaction) {
      // Exact mirror parity when same-faction units meet
    } else {
      bDom.ARMOR_AT *= 1.08;
      bDom.INF_MANEUVER *= 1.08;
    }
    envNotes.push('Night >50% Moon: 1.08× Blue ENVG-B/CLU edge');
  } else if (state.env.illumination === 'NIGHT_ZERO_ILLUM') {
    if (isSymmetricMeeting && blueAgg.dominantFaction === redAgg.dominantFaction) {
      // Exact mirror parity when same-faction units meet
    } else {
      bDom.ARMOR_AT *= 1.15;
      bDom.INF_MANEUVER *= 1.15;
      rDom.ARMOR_AT *= 0.92;
    }
    envNotes.push('Night <15% Zero-Illum: 1.15× Blue dismounted thermal ambush');
  }

  const blueAirborneUasShare =
    blueAgg.domainReachCragWuv.UAS_EW > 1e-4
      ? clampCofm(blueAgg.airborneUasReachWuv / blueAgg.domainReachCragWuv.UAS_EW, 0, 1)
      : 0;
  const redAirborneUasShare =
    redAgg.domainReachCragWuv.UAS_EW > 1e-4
      ? clampCofm(redAgg.airborneUasReachWuv / redAgg.domainReachCragWuv.UAS_EW, 0, 1)
      : 0;
  const blueCasUasShare =
    blueAgg.domainReachCragWuv.UAS_EW > 1e-4
      ? clampCofm(blueAgg.fixedWingCasReachWuv / blueAgg.domainReachCragWuv.UAS_EW, 0, 1)
      : 0;
  const redCasUasShare =
    redAgg.domainReachCragWuv.UAS_EW > 1e-4
      ? clampCofm(redAgg.fixedWingCasReachWuv / redAgg.domainReachCragWuv.UAS_EW, 0, 1)
      : 0;
  const blueMortarShareStage4 =
    blueAgg.domainReachCragWuv.INDIRECT_FIRES > 1e-4
      ? clampCofm(blueAgg.mortarReachWuv / blueAgg.domainReachCragWuv.INDIRECT_FIRES, 0, 1)
      : 0;
  const redMortarShareStage4 =
    redAgg.domainReachCragWuv.INDIRECT_FIRES > 1e-4
      ? clampCofm(redAgg.mortarReachWuv / redAgg.domainReachCragWuv.INDIRECT_FIRES, 0, 1)
      : 0;

  let bCasFinalWuv = blueAgg.fixedWingCasReachWuv;
  let rCasFinalWuv = redAgg.fixedWingCasReachWuv;

  if (state.env.weather === 'AUG_SEP_HEAT_DA') {
    bDom.UAS_EW *= 1.0 - 0.26 * blueAirborneUasShare - 0.06 * blueCasUasShare;
    rDom.UAS_EW *= 1.0 - 0.26 * redAirborneUasShare - 0.06 * redCasUasShare;
    bCasFinalWuv *= 0.94;
    rCasFinalWuv *= 0.94;
    if (isSymmetricMeeting) {
      bDom.INF_MANEUVER *= 0.90;
      rDom.INF_MANEUVER *= 0.90;
    } else if (!missionMeta.blueIsDefender) {
      bDom.INF_MANEUVER *= 0.88;
      rDom.INF_MANEUVER *= 0.96;
    } else {
      bDom.INF_MANEUVER *= 0.96;
      rDom.INF_MANEUVER *= 0.88;
    }
    envNotes.push('NTC Aug–Sep 106°F / >6,500ft DA: airborne sUAS ×0.74, dismount assault ×0.88');
  } else if (state.env.weather === 'HIGH_WINDS') {
    // Airborne-only 0.25x damping (ground EW/radar vehicles preserved, CAS ×0.72!) + 0.88x crosswind mortar dispersion
    bDom.UAS_EW *= 1.0 - 0.75 * blueAirborneUasShare - 0.28 * blueCasUasShare;
    rDom.UAS_EW *= 1.0 - 0.75 * redAirborneUasShare - 0.28 * redCasUasShare;
    bCasFinalWuv *= 0.72;
    rCasFinalWuv *= 0.72;
    bDom.INDIRECT_FIRES *= 1.0 - 0.12 * blueMortarShareStage4;
    rDom.INDIRECT_FIRES *= 1.0 - 0.12 * redMortarShareStage4;
    envNotes.push(
      blueCasUasShare > 0 || redCasUasShare > 0
        ? 'High Winds >25 kt: sUAS/LUS ×0.25, Fixed-Wing CAS ×0.72, mortars ×0.88'
        : 'High Winds >25 kt: airborne sUAS/LUS ×0.25 (ground EW/CBR intact), mortars ×0.88',
    );
  } else if (state.env.weather === 'BLOWING_DUST') {
    // Airborne-only 0.35x damping (CAS ×0.38 brownout ceiling) + <1.5 km dust standoff stripping on >3.5 km armor optics
    bDom.UAS_EW *= 1.0 - 0.65 * blueAirborneUasShare - 0.62 * blueCasUasShare;
    rDom.UAS_EW *= 1.0 - 0.65 * redAirborneUasShare - 0.62 * redCasUasShare;
    bCasFinalWuv *= 0.38;
    rCasFinalWuv *= 0.38;
    if (transect.distKm > 1.6) {
      const bArmTotNow = Math.max(1e-4, bArmorRes.armoredWuv + bArmorRes.unarmoredWuv);
      const rArmTotNow = Math.max(1e-4, rArmorRes.armoredWuv + rArmorRes.unarmoredWuv);
      if (redAgg.maxDirectRangeKm >= 3.5 && rArmorRes.armoredWuv > 0) {
        const rHullFrac = clampCofm(rArmorRes.armoredWuv / rArmTotNow, 0, 1);
        rDom.ARMOR_AT *= 1.0 - 0.26 * rHullFrac;
      }
      if (blueAgg.maxDirectRangeKm >= 3.5 && bArmorRes.armoredWuv > 0) {
        const bHullFrac = clampCofm(bArmorRes.armoredWuv / bArmTotNow, 0, 1);
        bDom.ARMOR_AT *= 1.0 - 0.26 * bHullFrac;
      }
      envNotes.push(
        blueCasUasShare > 0 || redCasUasShare > 0
          ? 'Blowing Dust <1.5 km Vis: strips >3.5km armor standoff, CAS ×0.38 & sUAS ×0.35'
          : 'Blowing Dust <1.5 km Vis: strips >3.5km armor standoff & airborne sUAS ×0.35',
      );
    } else {
      envNotes.push(
        blueCasUasShare > 0 || redCasUasShare > 0
          ? 'Blowing Dust <1.5 km Vis: CAS ×0.38 & airborne sUAS ×0.35'
          : 'Blowing Dust <1.5 km Vis: airborne sUAS ×0.35',
      );
    }
  } else if (state.env.weather === 'MONSOON_WADI_SILT') {
    if (transect.wadiMicroDefiladePct >= 15 || openFrac >= 0.40) {
      const bArmTotNow = Math.max(1e-4, bArmorRes.armoredWuv + bArmorRes.unarmoredWuv);
      const rArmTotNow = Math.max(1e-4, rArmorRes.armoredWuv + rArmorRes.unarmoredWuv);
      if (rArmorRes.armoredWuv > 0) {
        rDom.ARMOR_AT *= 1.0 - 0.20 * clampCofm(rArmorRes.armoredWuv / rArmTotNow, 0, 1);
      }
      if (bArmorRes.armoredWuv > 0) {
        bDom.ARMOR_AT *= 1.0 - 0.20 * clampCofm(bArmorRes.armoredWuv / bArmTotNow, 0, 1);
      }
      if (!blueIsDismounted && blueAgg.isvHulls > 0) {
        bDom.INF_MANEUVER *= 0.80;
      }
    }
    envNotes.push('Monsoon flash-wadi silt degrades wash vehicle mobility ×0.80');
  }

  const blueAfterEnvFe =
    (bDom.ARMOR_AT + bDom.INF_MANEUVER + bDom.INDIRECT_FIRES + bDom.UAS_EW) / 100;
  const redAfterEnvFe =
    (rDom.ARMOR_AT + rDom.INF_MANEUVER + rDom.INDIRECT_FIRES + rDom.UAS_EW) / 100;

  // --- STAGE 5: FORTIFICATION M_FORT, CORRIDOR-SEALED OBSTACLE TRIAD + BREACH, IDEMPOTENT EW & COUNTERFIRE ---
  const postNotes: string[] = [];
  let bStage5ArmorMult = 1.0;
  let bStage5InfMult = 1.0;
  let rStage5ArmorMult = 1.0;
  let rStage5InfMult = 1.0;

  // 5a. Orthogonal FM 6-0 Baseline (1.00x) + Defender Fortification Quality M_fort
  let fortificationMult = 1.0;
  if (isAmbush && ambushProfile) {
    bStage5ArmorMult *= ambushProfile.blueAmbushStage5Mult;
    bStage5InfMult *= ambushProfile.blueAmbushStage5Mult;
    bDom.INDIRECT_FIRES *= 0.90 + 0.22 * ambushProfile.qAmbush;
    rStage5ArmorMult *= ambushProfile.redMarchShockMult;
    rStage5InfMult *= ambushProfile.redMarchShockMult;
    rDom.INDIRECT_FIRES *= ambushProfile.redFiresUncuedMult;
    postNotes.push(
      ambushProfile.qAmbush >= 0.55
        ? `Ambush Surprise q=${ambushProfile.qAmbush.toFixed(2)} (Blue ${ambushProfile.blueAmbushStage5Mult.toFixed(2)}× / Red March ${ambushProfile.redMarchShockMult.toFixed(2)}×)`
        : `COMPROMISED / EXPOSED AMBUSH q=${ambushProfile.qAmbush.toFixed(2)} (Blue ${ambushProfile.blueAmbushStage5Mult.toFixed(2)}× Flank Exposure!)`,
    );
  } else if (!isSymmetricMeeting) {
    const defAgg = missionMeta.blueIsDefender ? blueAgg : redAgg;
    const directWuv = Math.max(
      1,
      defAgg.domainStartWuv.ARMOR_AT + defAgg.domainStartWuv.INF_MANEUVER,
    );
    const armorShare = clampCofm(defAgg.armoredHullWuv / directWuv, 0, 1);
    const engrCredit = defAgg.hasBreachOrSapper ? 1.0 : 0.0;
    const terrainCover = clampCofm(
      Math.max(
        isMout ? 1.0 : 0.0,
        effCragPct18 / 28,
        passAssoc?.throatWidth18M && passAssoc.throatWidth18M <= 450 ? 0.30 : 0.0,
      ),
      0,
      1.0,
    );

    if (missionMeta.isFlankCounterattack || state.env.mission === 'COUNTERATTACK_FLANK') {
      fortificationMult = clampCofm(
        0.76 + 0.14 * terrainCover + 0.10 * armorShare,
        0.76,
        0.96,
      );
    } else if (isPreparedDef) {
      fortificationMult = clampCofm(
        0.78 + 0.30 * terrainCover + 0.24 * armorShare + 0.22 * engrCredit,
        0.78,
        1.15,
      );
    } else {
      fortificationMult = clampCofm(
        0.85 + 0.20 * terrainCover + 0.16 * armorShare + 0.14 * engrCredit,
        0.85,
        1.08,
      );
    }

    if (missionMeta.blueIsDefender) {
      bStage5ArmorMult *= fortificationMult;
      bStage5InfMult *= fortificationMult;
      bDom.INDIRECT_FIRES *= 1 + 0.25 * (fortificationMult - 1);
      postNotes.push(
        state.env.mission === 'DELAY'
          ? `Blue Delay Phase-Line Defilade ${fortificationMult.toFixed(2)}×`
          : `Blue Fortification M_fort ${fortificationMult.toFixed(2)}×`,
      );
    } else {
      rStage5ArmorMult *= fortificationMult;
      rStage5InfMult *= fortificationMult;
      rDom.INDIRECT_FIRES *= 1 + 0.25 * (fortificationMult - 1);
      postNotes.push(
        state.env.mission === 'COUNTERATTACK_FLANK'
          ? `Red Assailable Flank Exposure ${fortificationMult.toFixed(2)}×`
          : state.env.mission === 'DELIBERATE_ATK_HASTY_DEF'
            ? `Unfortified Red Hasty Def M_fort ${fortificationMult.toFixed(2)}×`
            : `Red Fortification M_fort ${fortificationMult.toFixed(2)}×`,
      );
    }
  }

  // 5b. RAND Arroyo Center NTC Reconnaissance ("Seeing First") State
  if (reconMeta.blueMult !== 1.0) {
    const bReconUasMult = 1 + (reconMeta.blueMult - 1) * 0.48;
    bStage5ArmorMult *= reconMeta.blueMult;
    bStage5InfMult *= reconMeta.blueMult;
    bDom.INDIRECT_FIRES *= 1 + (reconMeta.blueMult - 1) * 0.85;
    bDom.UAS_EW *= bReconUasMult;
    bCasFinalWuv *= bReconUasMult;
    postNotes.push(`RAND NTC Recon (${reconMeta.shortLabel})`);
  }

  // 5c. 81st ISV Survivability State
  let isvSurvivabilityNote =
    'Dismounted in Crag/Wadi Defilade (ISVs hidden 400m rear behind IV lines — zero direct-fire vehicle exposure).';
  if (state.env.isvPosture === 'MOUNTED_EXPOSED_ISV' && blueAgg.isvHulls > 0) {
    const isvExposureMult = isAmbush ? 0.72 : missionMeta.blueIsDefender ? 0.74 : 0.82;
    bStage5InfMult *= isvExposureMult;
    if (isAmbush) bStage5ArmorMult *= 0.84;
    postNotes.push(`Mounted Unarmored ISVs exposed (${isvExposureMult.toFixed(2)}× Inf survivability)`);
    isvSurvivabilityNote = `WARNING — Mounted / Moving on ${blueAgg.isvHulls} Unarmored ISVs: 30mm autocannon & artillery fragments inflict ${isvExposureMult.toFixed(2)}× casualty drag. Dismount 400–800m short of LOS crest!`;
  }

  // 5d. Corridor-Sealed Obstacle Triad + Breach Counter-Play & BREACH_FORTIFIED Dynamic Relief
  const defAgg = missionMeta.blueIsDefender ? blueAgg : redAgg;
  const atkAgg = missionMeta.blueIsDefender ? redAgg : blueAgg;
  const defHasIndirect = defAgg.domainStartWuv.INDIRECT_FIRES > 1.0;
  const effectiveTrp = Boolean(state.env.obstaclePreRegIndirectTrp && defHasIndirect);

  let obstacleMult = 1.0;
  let obstacleTriadNote = 'No tactical obstacle belt emplaced (1.00×).';

  if (state.env.obstacles !== 'NONE' && !isSymmetricMeeting) {
    const isMineBelt =
      state.env.obstacles === 'FASCAM_4HR' || state.env.obstacles === 'MINE_FASCAM_48HR';
    const atkFrontFloatM = missionMeta.blueIsDefender ? redFrontageFloatM : blueFrontageFloatM;
    const effectiveCorridorWidthM = passAssoc?.throatWidth18M
      ? Math.min(state.frontageOverrideM ?? atkFrontFloatM, passAssoc.throatWidth18M)
      : state.frontageOverrideM ?? Math.max(900, atkFrontFloatM);

    const fSeal = clampCofm(
      (defAgg.maneuverDoctrinalFrontageM * 1.25) / Math.max(100, effectiveCorridorWidthM),
      0.35,
      1.0,
    );

    const defHasEngineers = defAgg.hasBreachOrSapper;
    const defHas155Fascam = defAgg.fascamArtyWuv >= 3.0;
    const atkHasBreach = atkAgg.hasBreachOrSapper;
    const etaBreach = atkHasBreach ? clampCofm(atkAgg.engineerWuv / 4.2, 0.45, 1.0) : 0;
    const atkHasSmoke =
      atkAgg.fascamArtyWuv >= 10.0 || atkAgg.domainStartWuv.INDIRECT_FIRES >= 15.0;
    const rBreach = atkHasBreach ? (atkHasSmoke ? 0.55 : 0.45) * etaBreach : 0.0;

    let bCred = 1.0;
    if (!state.env.obstacleDirectFireOverwatch) {
      bCred = 1.05;
      obstacleMult = 1.0 + (bCred - 1.0) * fSeal * (1.0 - rBreach);
      obstacleTriadNote = `CALL NTC SPEED-BUMP WARNING (${obstacleMult.toFixed(2)}×): Obstacle belt lacks Direct-Fire Overwatch! Enemy sappers breach unopposed in <18 min.`;
    } else if (isMineBelt) {
      const hasOrganicMineDelivery =
        state.env.obstacles === 'FASCAM_4HR'
          ? defHas155Fascam || defHasEngineers
          : defHasEngineers || (isPreparedDef && defHas155Fascam);

      if (defHasEngineers && defHas155Fascam && effectiveTrp) {
        bCred = 1.55;
      } else if (hasOrganicMineDelivery) {
        bCred = effectiveTrp ? 1.50 : 1.36;
      } else if (isPreparedDef) {
        bCred = effectiveTrp ? 1.38 : 1.22;
      } else {
        bCred = effectiveTrp ? 1.26 : 1.18;
      }

      obstacleMult = 1.0 + (bCred - 1.0) * fSeal * (1.0 - rBreach);
      const durNote =
        state.env.obstacles === 'FASCAM_4HR'
          ? '4-Hr Short RAAMS/ADAM FASCAM preserves Blue counterattack freedom.'
          : '48-Hr Long Mine/FASCAM belt fixes echelons for 48 hrs.';
      const breachTag =
        rBreach > 0
          ? ` · Attacker Breach Counter-Play (-${Math.round(rBreach * 100)}% bonus${atkHasSmoke ? ' w/ SOSRA Smoke' : ''})`
          : '';
      obstacleTriadNote = hasOrganicMineDelivery
        ? `CALL NTC Combined-Arms Obstacle Triad (${obstacleMult.toFixed(2)}× net · B_cred ${bCred.toFixed(2)}× · Corridor Seal ${Math.round(fSeal * 100)}%${breachTag}). ${durNote}`
        : `Un-Engineered / Pre-Emplaced Obstacle Belt (${obstacleMult.toFixed(2)}× net · B_cred ${bCred.toFixed(2)}× · Corridor Seal ${Math.round(fSeal * 100)}%${breachTag} — attach 898th BEB Sappers or 155mm FASCAM + TRP for full 1.50×–1.55×!).`;
    } else {
      bCred =
        defHasEngineers || isPreparedDef
          ? effectiveTrp
            ? 1.25
            : 1.16
          : effectiveTrp
            ? 1.18
            : 1.12;
      obstacleMult = 1.0 + (bCred - 1.0) * fSeal * (1.0 - rBreach);
      obstacleTriadNote = `Tactical Wire / Disrupt Belt (${obstacleMult.toFixed(2)}× net · Corridor Seal ${Math.round(fSeal * 100)}%).`;
    }

    if (missionMeta.blueIsDefender) {
      bStage5ArmorMult *= obstacleMult;
      bStage5InfMult *= obstacleMult;
      postNotes.push(`Blue Obstacle Triad ${obstacleMult.toFixed(2)}× (seal ${Math.round(fSeal * 100)}%)`);
    } else {
      rStage5ArmorMult *= obstacleMult;
      rStage5InfMult *= obstacleMult;
      postNotes.push(`Red Obstacle Triad ${obstacleMult.toFixed(2)}× (seal ${Math.round(fSeal * 100)}%)`);
    }
  }

  // Smooth C^1 Stage-5 Combined-Arms Synergy Soft-Cap ([0.30, 1.95])
  bStage5ArmorMult = softCapStage5(bStage5ArmorMult);
  bStage5InfMult = softCapStage5(bStage5InfMult);
  rStage5ArmorMult = softCapStage5(rStage5ArmorMult);
  rStage5InfMult = softCapStage5(rStage5InfMult);

  bDom.ARMOR_AT *= bStage5ArmorMult;
  bDom.INF_MANEUVER *= bStage5InfMult;
  rDom.ARMOR_AT *= rStage5ArmorMult;
  rDom.INF_MANEUVER *= rStage5InfMult;

  // 5e. Idempotent Domain-Scoped Bi-Directional EW, ICP Systems-Paralysis, SHORAD Air Damping & Towed-Only Counterfire
  if (effectiveRedJamming) {
    const bCasShareS5 =
      bDom.UAS_EW > 1e-4 ? clampCofm(bCasFinalWuv / bDom.UAS_EW, 0, 1) : 0;
    bDom.UAS_EW *=
      (1.0 - bCasShareS5) * blueJamProfileOnBlue.uasMult + bCasShareS5 * 0.88;
    bCasFinalWuv *= 0.88;
    bDom.INDIRECT_FIRES *= blueJamProfileOnBlue.firesMult;
    bDom.ARMOR_AT *= blueJamProfileOnBlue.maneuverMult;
    bDom.INF_MANEUVER *= blueJamProfileOnBlue.maneuverMult;
    postNotes.push(
      redAgg.hasOrganicEwJammer && !state.env.redJammingBlue
        ? `Organic Red EW auto-jamming Blue (UAS ×${blueJamProfileOnBlue.uasMult.toFixed(2)}, Fires ×${blueJamProfileOnBlue.firesMult.toFixed(2)}, Man ×${blueJamProfileOnBlue.maneuverMult.toFixed(2)})`
        : `Red Jamming Blue (UAS/LUS ×${blueJamProfileOnBlue.uasMult.toFixed(2)}, Fires ×${blueJamProfileOnBlue.firesMult.toFixed(2)}, Man ×${blueJamProfileOnBlue.maneuverMult.toFixed(2)})`,
    );
  }

  let redJamUasMult = 1.0;
  let redJamFiresMult = 1.0;
  let redJamManeuverMult = 1.0;
  if (effectiveBlueJamming) {
    redJamUasMult = redJamProfileOnRed.uasMult;
    redJamFiresMult = redJamProfileOnRed.firesMult;
    redJamManeuverMult = redJamProfileOnRed.maneuverMult;
    postNotes.push(
      blueAgg.hasOrganicEwJammer && !state.env.blueJammingRed
        ? `Organic 81st MFRC TLS-BCT Jamming Red (Fires ×${redJamFiresMult.toFixed(2)}, UAS ×${redJamUasMult.toFixed(2)}, C2 ×${redJamManeuverMult.toFixed(2)})`
        : `Blue TLS-BCT Jamming Red (Fires ×${redJamFiresMult.toFixed(2)}, UAS ×${redJamUasMult.toFixed(2)}, C2 ×${redJamManeuverMult.toFixed(2)})`,
    );
  }

  let redIcpUasMult = 1.0;
  let redIcpFiresMult = 1.0;
  let redIcpManeuverMult = 1.0;
  if (state.env.redIcpKineticKilled) {
    const icpActor = redAgg.dominantFaction === 'DONOVIA' ? 'DONOVIA' : state.threatActor;
    const icpSpec = COFM_UNIFIED_V2_CONSTANTS.RED_ICP_KINETIC_KILLED[icpActor];
    redIcpFiresMult = icpSpec.firesMult;
    redIcpUasMult = icpSpec.uasMult;
    redIcpManeuverMult = icpSpec.maneuverMult;
    postNotes.push(
      icpActor === 'OLVANA'
        ? 'Red S20 ICP Destroyed (OPAA Paralysis: Fires ×0.62, UAS ×0.55, Man ×0.80)'
        : 'Red 21st EW/C2 Destroyed (DGF Lag: Fires ×0.76, UAS ×0.68, Man ×0.88)',
    );
  }

  const netRedUasCema = combineDualCema(redJamUasMult, redIcpUasMult);
  const netRedCasCema = 1.0 - 0.25 * (1.0 - netRedUasCema);
  const rCasShareS5 =
    rDom.UAS_EW > 1e-4 ? clampCofm(rCasFinalWuv / rDom.UAS_EW, 0, 1) : 0;
  rDom.UAS_EW *= (1.0 - rCasShareS5) * netRedUasCema + rCasShareS5 * netRedCasCema;
  rCasFinalWuv *= netRedCasCema;
  rDom.INDIRECT_FIRES *= combineDualCema(redJamFiresMult, redIcpFiresMult);
  const netRedManCema = combineDualCema(redJamManeuverMult, redIcpManeuverMult);
  rDom.ARMOR_AT *= netRedManCema;
  rDom.INF_MANEUVER *= netRedManCema;

  // SHORAD Air-Defense Damping on Fixed-Wing CAS & Rotary-Wing Attack Aviation (M-SHORAD / HQ-17A / SA-22 / Tor-M2)
  const blueRotaryShareRaw =
    blueAgg.domainReachCragWuv.ARMOR_AT > 1e-4
      ? clampCofm(blueAgg.rotaryAvnReachWuv / blueAgg.domainReachCragWuv.ARMOR_AT, 0, 1)
      : 0;
  const redRotaryShareRaw =
    redAgg.domainReachCragWuv.ARMOR_AT > 1e-4
      ? clampCofm(redAgg.rotaryAvnReachWuv / redAgg.domainReachCragWuv.ARMOR_AT, 0, 1)
      : 0;
  let bRotShoradStage5Mult = 1.0;
  let rRotShoradStage5Mult = 1.0;

  if (redAgg.shoradWuv >= 3.0) {
    if (bCasFinalWuv > 0) {
      bDom.UAS_EW = Math.max(0, bDom.UAS_EW - bCasFinalWuv * (1.0 - blueCasShoradDamp));
      bCasFinalWuv *= blueCasShoradDamp;
      postNotes.push(`Red SHORAD Damps Blue CAS ×${blueCasShoradDamp.toFixed(2)}`);
    }
    if (blueRotaryShareRaw > 0) {
      bRotShoradStage5Mult =
        effectiveBlueJamming || state.env.redIcpKineticKilled ? 0.86 : 0.76;
      bDom.ARMOR_AT *= 1.0 - (1.0 - bRotShoradStage5Mult) * blueRotaryShareRaw;
      postNotes.push(`Red SHORAD Damps Blue Attack Avn ×${bRotShoradStage5Mult.toFixed(2)}`);
    }
  }
  if (blueAgg.shoradWuv >= 3.0) {
    if (rCasFinalWuv > 0) {
      rDom.UAS_EW = Math.max(0, rDom.UAS_EW - rCasFinalWuv * (1.0 - redCasShoradDamp));
      rCasFinalWuv *= redCasShoradDamp;
      postNotes.push(`Blue M-SHORAD Damps Red CAS ×${redCasShoradDamp.toFixed(2)}`);
    }
    if (redRotaryShareRaw > 0) {
      rRotShoradStage5Mult = effectiveRedJamming ? 0.86 : 0.76;
      rDom.ARMOR_AT *= 1.0 - (1.0 - rRotShoradStage5Mult) * redRotaryShareRaw;
      postNotes.push(`Blue M-SHORAD Damps Red Attack Avn ×${rRotShoradStage5Mult.toFixed(2)}`);
    } else if (redAgg.lusStrikeWuv > 0) {
      postNotes.push('Blue M-SHORAD / Stinger C-UAS Active (0.76× Red Loitering ODE Lethality)');
    }
  }

  // Towed-Only 0.68x CALL NTC Counterfire Penalty (never penalizes HIMARS or mortars!)
  let counterfireExposureWarning: string | null = null;
  if (towedCounterfireBlue) {
    const blendedBlueCf =
      1.0 -
      (1.0 - COFM_UNIFIED_V2_CONSTANTS.CALL_TOWED_COUNTERFIRE.towedSurvivabilityMult) *
        towedBlueShare;
    bDom.INDIRECT_FIRES *= blendedBlueCf;
    const redCbrName =
      state.threatActor === 'OLVANA'
        ? 'BL-904 CBR → <55s PCL-181/PHL-11'
        : '1L219M Zoopark-1M → <90s 2S19M1/BM-27';
    counterfireExposureWarning = `CALL NTC COUNTERFIRE WARNING (Towed Share ${Math.round(towedBlueShare * 100)}% × 0.68 → Net Fires ×${blendedBlueCf.toFixed(2)}): 2-146 FA towed M777A2/M119A3 (210s limber) faces unjammed Red ${redCbrName}! Enable "Blue MFRC/TLS-BCT Jamming Red", attach MFRC EW, or strike Red ICP.`;
    postNotes.push(`CALL NTC Towed FA Counterfire ×${blendedBlueCf.toFixed(2)}`);
  }
  if (towedCounterfireRed) {
    const blendedRedCf =
      1.0 -
      (1.0 - COFM_UNIFIED_V2_CONSTANTS.CALL_TOWED_COUNTERFIRE.towedSurvivabilityMult) *
        towedRedShare;
    rDom.INDIRECT_FIRES *= blendedRedCf;
  }

  const blueFinalFe = Math.max(
    0.005,
    (bDom.ARMOR_AT + bDom.INF_MANEUVER + bDom.INDIRECT_FIRES + bDom.UAS_EW) / 100,
  );
  const redFinalFe = Math.max(
    0.005,
    (rDom.ARMOR_AT + rDom.INF_MANEUVER + rDom.INDIRECT_FIRES + rDom.UAS_EW) / 100,
  );

  // Dynamic BREACH_FORTIFIED FM 6-0 Required Ratio Relief (5.0 -> 3.20 w/ 898th BEB, 2.90 w/ BEB + 155mm/MRL Smoke)
  let requiredRatioBlueToRed = missionMeta.reqBlueToRedRatio;
  let requiredDisplay = missionMeta.fm60Display;
  if (isAmbush && ambushProfile) {
    requiredRatioBlueToRed = Number(ambushProfile.ambushRequiredRatio.toFixed(2));
    requiredDisplay =
      requiredRatioBlueToRed >= 1.0
        ? `${requiredRatioBlueToRed.toFixed(2)} : 1 Open-Terrain Ambush Penalty`
        : `1 : ${(1 / requiredRatioBlueToRed).toFixed(2)} (${requiredRatioBlueToRed.toFixed(2)} : 1 ATP 3-21.8 KZ Ambush)`;
  } else if (state.env.mission === 'BREACH_FORTIFIED' && blueAgg.hasBreachOrSapper) {
    const blueHas155OrMrlSmoke = blueAgg.fascamArtyWuv >= 10.0;
    if (blueHas155OrMrlSmoke) {
      requiredRatioBlueToRed = 2.90;
      requiredDisplay = '2.90 : 1 Blue:Red (SOSRA 898th BEB + 155mm/MRL Smoke Relief from 5.0:1)';
    } else {
      requiredRatioBlueToRed = 3.20;
      requiredDisplay = '3.20 : 1 Blue:Red (898th BEB Sapper/MICLIC Relief from 5.0:1)';
    }
  }

  // Build 6-Stage Glass-Box Waterfall
  const s2BlueMult = blueStartFe / Math.max(0.01, blueRawFe);
  const s2RedMult = redStartFe / Math.max(0.01, redRawFe);
  const s3BlueMult = blueAfterLidarFe / Math.max(0.01, blueStartFe);
  const s3RedMult = redAfterLidarFe / Math.max(0.01, redStartFe);
  const s4BlueMult = blueAfterEnvFe / Math.max(0.01, blueAfterLidarFe);
  const s4RedMult = redAfterEnvFe / Math.max(0.01, redAfterLidarFe);
  const s5BlueMult = blueFinalFe / Math.max(0.01, blueAfterEnvFe);
  const s5RedMult = redFinalFe / Math.max(0.01, redAfterEnvFe);

  const waterfall: CofmWaterfallStage[] = [
    {
      stepNum: 1,
      title: '1. Raw WEI/WUV Authorized FE',
      shortTitle: '1. Raw MTOE',
      blueFe: Number(blueRawFe.toFixed(2)),
      redFe: Number(redRawFe.toFixed(2)),
      blueMult: 1.0,
      redMult: 1.0,
      explanation: 'FE = Σ(Auth Qty × WEI × WUV) / 100 (1.00 FE = Baseline Mech Bn).',
    },
    {
      stepNum: 2,
      title: '2. Starting Strength & Sub-Elements',
      shortTitle: '2. Start Str',
      blueFe: Number(blueStartFe.toFixed(2)),
      redFe: Number(redStartFe.toFixed(2)),
      blueMult: Number(s2BlueMult.toFixed(2)),
      redMult: Number(s2RedMult.toFixed(2)),
      explanation: `Surviving tubes, squads & hulls entering Turn ${state.turnNumber}.`,
    },
    {
      stepNum: 3,
      title: '3. LiDAR Swath, Standoff, ΔZ & Crags',
      shortTitle: '3. LiDAR Swath',
      blueFe: Number(blueAfterLidarFe.toFixed(2)),
      redFe: Number(redAfterLidarFe.toFixed(2)),
      blueMult: Number(s3BlueMult.toFixed(2)),
      redMult: Number(s3RedMult.toFixed(2)),
      explanation:
        lidarNotes.join(' · ') ||
        `5-Lane × 32-Stn LiDAR (${transect.distKm} km, ΔZ ${transect.deltaElevM}m, ${effCragPct18}% >18° crag).`,
    },
    {
      stepNum: 4,
      title: '4. Mojave Heat/DA, Wind/Dust & Light',
      shortTitle: '4. Light & Env',
      blueFe: Number(blueAfterEnvFe.toFixed(2)),
      redFe: Number(redAfterEnvFe.toFixed(2)),
      blueMult: Number(s4BlueMult.toFixed(2)),
      redMult: Number(s4RedMult.toFixed(2)),
      explanation: envNotes.join(' · ') || 'Nominal daytime Mojave visibility & density altitude.',
    },
    {
      stepNum: 5,
      title: '5. Fortification, Sealed Triad & EW',
      shortTitle: '5. Fort & EW',
      blueFe: Number(blueFinalFe.toFixed(2)),
      redFe: Number(redFinalFe.toFixed(2)),
      blueMult: Number(s5BlueMult.toFixed(2)),
      redMult: Number(s5RedMult.toFixed(2)),
      explanation: postNotes.join(' · ') || 'Orthogonal FM 6-0 1.00× baseline & nominal C2.',
    },
    {
      stepNum: 6,
      title: '6. Final Adjusted Combat Power (FE)',
      shortTitle: '6. Final FE',
      blueFe: Number(blueFinalFe.toFixed(2)),
      redFe: Number(redFinalFe.toFixed(2)),
      blueMult: Number((blueFinalFe / Math.max(0.01, blueRawFe)).toFixed(2)),
      redMult: Number((redFinalFe / Math.max(0.01, redRawFe)).toFixed(2)),
      explanation: `Net Force Ratio compared orthogonally against FM 6-0 Table 9-2 (${requiredDisplay}).`,
    },
  ];

  const adjustedRatioBlueToRed = blueFinalFe / redFinalFe;
  const ratioDisplay =
    adjustedRatioBlueToRed >= 1.0
      ? `${adjustedRatioBlueToRed.toFixed(2)} : 1 (Blue : Red)`
      : `1 : ${(1 / adjustedRatioBlueToRed).toFixed(2)} (${adjustedRatioBlueToRed.toFixed(2)} : 1 Blue:Red)`;
  const reciprocalRatioDisplay = formatDualReciprocalRatio(adjustedRatioBlueToRed);

  const complianceFactor = adjustedRatioBlueToRed / Math.max(0.05, requiredRatioBlueToRed);
  let verdict: 'FAVORABLE' | 'MARGINAL RISK' | 'UNFAVORABLE' =
    complianceFactor >= 1.15
      ? 'FAVORABLE'
      : complianceFactor >= 0.82
        ? 'MARGINAL RISK'
        : 'UNFAVORABLE';

  // Hard Anti-Armor Reload-Cliff Verdict Gate (Shard 1 + Shard 4 Kill-Zone Aperture + Delay Vanguard Aperture)
  const redHulls = redAgg.armoredHulls;
  const isDelayTask = state.env.mission === 'DELAY';
  const delayVanguardHulls =
    isDelayTask && redHulls > 0 ? Math.max(6, Math.round(redHulls * 0.40)) : redHulls;
  const targetHullsForBudget =
    isAmbush && ambushProfile && redHulls > 0
      ? ambushProfile.trappedRedHulls
      : isDelayTask && redHulls > 6
        ? Math.min(redHulls, delayVanguardHulls)
        : redHulls;
  const killRatio =
    targetHullsForBudget > 0 ? expectedAntiArmorKillsExact / targetHullsForBudget : 3.0;
  const killBudgetStatus: 'GREEN' | 'AMBER' | 'BLACK' =
    killRatio >= 1.30 ? 'GREEN' : killRatio >= 0.88 ? 'AMBER' : 'BLACK';

  const isCragOrFiresRescued =
    effCragPct18 >= 30 ||
    (passAssoc?.throatWidth18M !== undefined && passAssoc.throatWidth18M <= 120) ||
    (bDom.INDIRECT_FIRES + bDom.UAS_EW) / 100 >= 1.35 * redFinalFe * requiredRatioBlueToRed;

  let reloadGateExplanation = '';
  if (targetHullsForBudget >= 6 && !isMout && (!isCragOrFiresRescued || (isAmbush && ambushProfile && ambushProfile.qAmbush < 0.25))) {
    if (killRatio < 0.55) {
      verdict = 'UNFAVORABLE';
      reloadGateExplanation = ` [HARD ANTI-ARMOR RELOAD-CLIFF GATE: Only ${expectedAntiArmorKills} expected AT kills vs ${targetHullsForBudget} engaged Red hulls (${killRatio.toFixed(2)} kills/hull < 0.55) — Blue exhausts precision ATGMs and is overrun!]`;
    } else if (killRatio < 0.75 && verdict === 'FAVORABLE') {
      verdict = 'MARGINAL RISK';
      reloadGateExplanation = ` [CLASS V RELOAD-CLIFF CAP: Capped at MARGINAL RISK because ${expectedAntiArmorKills} expected AT kills vs ${targetHullsForBudget} engaged Red hulls (${killRatio.toFixed(2)} kills/hull < 0.75) risks missile exhaustion!]`;
    }
  }

  // Fires-Swamping / Maneuver-Mass Floor Guardrail (#711 "Fix BDE 193rd" Pathology)
  const postShoradBlueRotShare =
    blueRotaryShareRaw > 0
      ? (blueRotaryShareRaw * bRotShoradStage5Mult) /
        Math.max(1e-4, 1.0 - blueRotaryShareRaw + blueRotaryShareRaw * bRotShoradStage5Mult)
      : 0;
  const postShoradRedRotShare =
    redRotaryShareRaw > 0
      ? (redRotaryShareRaw * rRotShoradStage5Mult) /
        Math.max(1e-4, 1.0 - redRotaryShareRaw + redRotaryShareRaw * rRotShoradStage5Mult)
      : 0;
  const blueManeuverAdj =
    (bDom.ARMOR_AT / 100) * (1.0 - postShoradBlueRotShare) + bDom.INF_MANEUVER / 100;
  const redManeuverAdj =
    (rDom.ARMOR_AT / 100) * (1.0 - postShoradRedRotShare) + rDom.INF_MANEUVER / 100;
  const blueGroundManeuverShare = clampCofm(blueManeuverAdj / Math.max(0.01, blueFinalFe), 0, 1);
  const groundManeuverRatio = blueManeuverAdj / Math.max(0.01, redManeuverAdj);

  const isOffensiveOrFixingTask =
    state.env.mission === 'HASTY_ATTACK' ||
    state.env.mission === 'DELIBERATE_ATK_HASTY_DEF' ||
    state.env.mission === 'DELIBERATE_ATTACK' ||
    state.env.mission === 'FIX_ATTACK' ||
    state.env.mission === 'BREACH_FORTIFIED';
  const maneuverMassShortfall =
    isOffensiveOrFixingTask &&
    blueGroundManeuverShare < 0.28 &&
    groundManeuverRatio < 0.55;
  let maneuverMassWarning: string | null = null;
  if (maneuverMassShortfall) {
    if (verdict === 'FAVORABLE') {
      verdict = 'MARGINAL RISK';
    }
    maneuverMassWarning = `FIRES-SWAMPING / MANEUVER-MASS SHORTFALL: Only ${Math.round(blueGroundManeuverShare * 100)}% of Blue Adj FE is Ground Maneuver (${groundManeuverRatio.toFixed(2)}:1 ground ratio vs Red ${redManeuverAdj.toFixed(2)} FE) — indirect fires & aviation cannot physically seize terrain or fix an armored formation without minimum ground maneuver pinning mass (≥28% share or ≥0.55:1 ground ratio)!`;
    reloadGateExplanation += ` [${maneuverMassWarning}]`;
  }

  // Negative-Control Ambush Foil Guarantee: Exposed open-desert (>2.4 km, <5% crag) OR Blind-Stripped OR Mounted-Exposed ISV Ambush
  if (isAmbush && ambushProfile) {
    const isOpenDesertFoil = ambushProfile.cTerrain < 0.15 && R_eng >= 2.2;
    const isBlindCompromised = state.env.reconState === 'BLIND_STRIPPED';
    const isMountedExposedFoil =
      state.env.isvPosture === 'MOUNTED_EXPOSED_ISV' && blueAgg.isvHulls > 0;
    if (isOpenDesertFoil) {
      verdict = 'UNFAVORABLE';
      reloadGateExplanation +=
        ' [EXPOSED OPEN-DESERT AMBUSH FOIL: Zero crag/reverse-slope concealment & failed open-playa egress expose Blue to 3–5 km pursuit fires!]';
    } else if (isBlindCompromised && isMountedExposedFoil) {
      verdict = 'UNFAVORABLE';
      reloadGateExplanation +=
        ' [COMPROMISED MOUNTED AMBUSH FOIL: Recon stripped + exposed ISVs collapse ambush surprise (<0.80×)!]';
    } else if ((isBlindCompromised || isMountedExposedFoil) && verdict === 'FAVORABLE') {
      verdict = complianceFactor >= 0.88 ? 'MARGINAL RISK' : 'UNFAVORABLE';
      reloadGateExplanation +=
        ' [COMPROMISED AMBUSH CAP: Early Red detection or mounted ISV signature strips first-volley surprise!]';
    }
  }

  // --- STAGE 6: 1-MINUTE HETEROGENEOUS LANCHESTER ODE SOLVER ---
  const ode = solveLanchesterOde1Min({
    bDom,
    rDom,
    blueStartFe,
    redStartFe,
    blueAgg,
    redAgg,
    transect,
    effCragPct18,
    activeFrontageM,
    passThroatWidth18M: passAssoc?.throatWidth18M ?? null,
    isMout,
    visCapKm,
    env: state.env,
    threatActor: state.threatActor,
    blueIsDefender: missionMeta.blueIsDefender,
    isSymmetricMeeting,
    appliedBluePostureMult: isAmbush && ambushProfile ? ambushProfile.blueAmbushStage5Mult : missionMeta.bluePostureMult,
    appliedRedPostureMult: isAmbush && ambushProfile ? ambushProfile.redMarchShockMult : missionMeta.redPostureMult,
    effectiveRedJamming,
    effectiveBlueJamming,
    towedCounterfireBlue,
    towedBlueShare,
    towedCounterfireRed,
    towedRedShare,
    uasSortieEnvMultBlue: blueLusKillDamp,
    uasSortieEnvMultRed: redLusKillDamp,
    effectiveTrp,
    ambushProfile,
    blueCloseHeatScale,
    redCloseHeatScale,
    blueCasWuv0: bCasFinalWuv,
    redCasWuv0: rCasFinalWuv,
  });

  const cliffTag =
    ode.reloadCliffMin !== null
      ? ` (ATGM Reload Cliff @ Min ${ode.reloadCliffMin})`
      : '';

  const verdictDetail =
    (verdict === 'FAVORABLE'
      ? `Exceeds FM 6-0 ${missionMeta.shortLabel} requirement (${requiredDisplay}) by +${Math.round((complianceFactor - 1) * 100)}%.`
      : verdict === 'MARGINAL RISK'
        ? `Within commander's risk margin (${Math.round(complianceFactor * 100)}% of FM 6-0 ${requiredDisplay} threshold)${cliffTag} — synchronize Fires, EW & Class V resupply!`
        : `Below FM 6-0 ${missionMeta.shortLabel} threshold (${Math.round(complianceFactor * 100)}% of required ${requiredDisplay})${cliffTag} — shift to >18° crag defilade, emplace engineered/155mm FASCAM, or reinforce with MPC/Fires!`) +
    reloadGateExplanation;

  const equationText =
    `Blue Adj FE = ${blueRawFe.toFixed(2)} Raw × ${s2BlueMult.toFixed(2)} Str × ${s3BlueMult.toFixed(2)} LiDAR × ${s4BlueMult.toFixed(2)} Env × ${s5BlueMult.toFixed(2)} Fort/EW = ${blueFinalFe.toFixed(2)} FE\n` +
    `Red Adj FE  = ${redRawFe.toFixed(2)} Raw × ${s2RedMult.toFixed(2)} Str × ${s3RedMult.toFixed(2)} LiDAR × ${s4RedMult.toFixed(2)} Env × ${s5RedMult.toFixed(2)} Fort/EW = ${redFinalFe.toFixed(2)} FE`;

  const domainMeta: [CofmDomainId, string][] = [
    ['ARMOR_AT', 'Armor & Anti-Armor'],
    ['INF_MANEUVER', 'Infantry & Maneuver'],
    ['INDIRECT_FIRES', 'Indirect Fires'],
    ['UAS_EW', 'UAS / Loitering / EW'],
  ];
  const domains: CofmDomainBreakdownRow[] = domainMeta.map(([dom, label]) => {
    const bFe = bDom[dom] / 100;
    const rFe = rDom[dom] / 100;
    return {
      domain: dom,
      label,
      blueAdjFe: Number(bFe.toFixed(2)),
      redAdjFe: Number(rFe.toFixed(2)),
      blueSharePct: Math.round((bFe / Math.max(0.01, blueFinalFe)) * 100),
      redSharePct: Math.round((rFe / Math.max(0.01, redFinalFe)) * 100),
    };
  });

  const blueMaxEffDirectRangeKm = Number(Math.min(visCapKm, blueAgg.maxDirectRangeKm).toFixed(2));
  const redMaxEffDirectRangeKm = Number(Math.min(visCapKm, redAgg.maxDirectRangeKm).toFixed(2));

  const standoffWarn =
    redMaxEffDirectRangeKm > blueMaxEffDirectRangeKm + 0.8 && openFrac >= 0.40
      ? `Red outranges Blue by +${(redMaxEffDirectRangeKm - blueMaxEffDirectRangeKm).toFixed(1)} km (${redMaxEffDirectRangeKm} vs ${blueMaxEffDirectRangeKm} km) across open terrain! `
      : `Effective Standoff: Blue ${blueMaxEffDirectRangeKm} km vs Red ${redMaxEffDirectRangeKm} km (Vis Cap ${visCapKm} km). `;

  const hullScopeLabel =
    isAmbush && ambushProfile && redHulls > 0
      ? `${ambushProfile.trappedRedHulls} KZ Hulls (${redHulls} Total)`
      : isDelayTask && redHulls > 6
        ? `${targetHullsForBudget} Lead Vanguard Hulls (${redHulls} Total)`
        : `${redHulls} Red Armored Hulls`;
  const heatBreakoutTag =
    closeRangeSquadHeatKills >= 0.5
      ? ` (incl. ${closeRangeSquadHeatKills} ≤680m MAAWS/AT4)`
      : '';
  const killBudgetHeadline =
    killBudgetStatus === 'GREEN'
      ? `CLASS V GREEN — ${expectedAntiArmorKills} Expected AT Kills${heatBreakoutTag} vs ${hullScopeLabel}`
      : killBudgetStatus === 'AMBER'
        ? `CLASS V AMBER (RELOAD CLIFF${ode.reloadCliffMin !== null ? ` @ MIN ${ode.reloadCliffMin}` : ''}) — ${expectedAntiArmorKills} Expected AT Kills${heatBreakoutTag} vs ${hullScopeLabel}`
        : `CLASS V BLACK (SHOT DEFICIT${ode.reloadCliffMin !== null ? ` · RELOAD CLIFF @ MIN ${ode.reloadCliffMin}` : ''}) — Only ${expectedAntiArmorKills} Expected AT Kills${heatBreakoutTag} vs ${hullScopeLabel}`;

  const killBudgetDetail =
    standoffWarn +
    (killBudgetStatus === 'GREEN'
      ? `${blueAgg.atgmLaunchersInEffRange} Blue AT launchers/tanks carry ${blueAgg.ammoUbl.ATGM_MISSILE + blueAgg.ammoUbl.TANK_MAIN_GUN} ATGM/main-gun shots + ${blueAgg.ammoUbl.LOITERING_MUNITION} LUS rounds — sufficient for Contact 1 + follow-on echelon.`
      : killBudgetStatus === 'AMBER'
        ? 'Blue can contest lead echelon but burns >70% of Javelin/LUS basic load — pre-position ISV tailgate Class V resupply before Red Main Body arrives!'
        : `Blue runs out of precision anti-armor missiles${ode.reloadCliffMin !== null ? ` at Minute ${ode.reloadCliffMin}` : ''} before defeating Red armor! Stack +MPC Javelin Plt, +MPC LUS Plt, overwatched 155mm FASCAM, or Attached M1A2 Co.`);

  const estimatedDurationMin = ode.estimatedDurationMin;
  const durationRangeLabel = `${ode.estimatedDurationMin} min (${ode.durLow}–${ode.durHigh} min)`;

  const durationReinforceNote =
    (isAmbush && ambushProfile
      ? ambushProfile.qEgress >= 0.65
        ? `Hit-and-egress ambush window (~${estimatedDurationMin} min): First-volley surprise + close-range fires cripple kill-zone vanguard (${ambushProfile.trappedRedHulls}/${redHulls} hulls) before clean reverse-slope break-contact to hide-site ISVs.`
        : `WARNING — Prolonged ~${estimatedDurationMin}-min exposed withdrawal (Egress q=${ambushProfile.qEgress.toFixed(2)}): Poor reverse-slope cover or mounted ISV signature exposes withdrawing ambush force to Red pursuit & counter-battery fires!`
      : estimatedDurationMin >= 70
        ? `Holds engagement for ~${estimatedDurationMin} min — provides S3 sufficient time window to commit BDE Reserve (45–60 min) & mass 2-146 FA fires.`
        : estimatedDurationMin >= 42
          ? `Moderate ${estimatedDurationMin}-min fight — BN Reserve can reinforce, but BDE Reserve must already be staged forward of Phase Line.`
          : `Rapid ${estimatedDurationMin}-min high-tempo decision — engagement resolves BEFORE BDE Reserve can reposition; outcome depends strictly on forces currently in sector!`) +
    (ode.reloadCliffMin !== null
      ? ` WARNING: ATGM Reload Cliff reached at Min ${ode.reloadCliffMin}!`
      : '');

  const blueLossPct =
    state.blueCustomLossOverridePct !== null ? state.blueCustomLossOverridePct : ode.blueLossPct;
  const redLossPct =
    state.redCustomLossOverridePct !== null ? state.redCustomLossOverridePct : ode.redLossPct;

  const blueAvgStartPct =
    state.blueForces.length > 0
      ? state.blueForces.reduce((s, r) => s + r.strengthPct * r.count, 0) /
        Math.max(1, state.blueForces.reduce((s, r) => s + r.count, 0))
      : 100;
  const redAvgStartPct =
    state.redForces.length > 0
      ? state.redForces.reduce((s, r) => s + r.strengthPct * r.count, 0) /
        Math.max(1, state.redForces.reduce((s, r) => s + r.count, 0))
      : 100;

  const blueEndStrengthPct = Math.max(5, Math.round(blueAvgStartPct * (1 - blueLossPct / 100)));
  const redEndStrengthPct = Math.max(5, Math.round(redAvgStartPct * (1 - redLossPct / 100)));

  const startAtgm = blueAgg.ammoUbl.ATGM_MISSILE + blueAgg.ammoUbl.TANK_MAIN_GUN;
  const startLus = blueAgg.ammoUbl.LOITERING_MUNITION;
  const startMtr = blueAgg.ammoUbl.MORTAR_ROUND;
  const startArty = blueAgg.ammoUbl.ARTILLERY_ROUND;
  const startSaPct = blueAgg.ammoUbl.SMALL_ARMS;

  const remAtgm = ode.ammoRemaining.atgm;
  const pctAtgm = ode.ammoRemaining.pctAtgm;
  const remLus = ode.ammoRemaining.lus;
  const pctLus = ode.ammoRemaining.pctLus;
  const remMtr = ode.ammoRemaining.mortar;
  const pctMtr = ode.ammoRemaining.pctMortar;
  const remArty = ode.ammoRemaining.arty;
  const pctArty = ode.ammoRemaining.pctArty;
  const remSaPct = ode.ammoRemaining.smallArmsPct;

  const ammoLedger: CofmAmmoLedgerRow[] = [
    {
      id: 'ATGM_MISSILE',
      label: 'Javelin / TOW-2B / AT Shots',
      unitLabel: 'missiles',
      startAvailable: startAtgm,
      burnedThisTurn: ode.ammoRemaining.burnedAtgm,
      remainingAfterTurn: remAtgm,
      remainingUblPct: pctAtgm,
      status: startAtgm === 0 && redHulls > 0 ? 'BLACK' : classifyAmmoStatus(pctAtgm),
    },
    {
      id: 'LOITERING_MUNITION',
      label: 'Switchblade-600 / LUS / FPV',
      unitLabel: 'munitions',
      startAvailable: startLus,
      burnedThisTurn: ode.ammoRemaining.burnedLus,
      remainingAfterTurn: remLus,
      remainingUblPct: pctLus,
      status: startLus === 0 ? 'GREEN' : classifyAmmoStatus(pctLus),
    },
    {
      id: 'MORTAR_ROUND',
      label: '81mm / 120mm Mortar HE/Smoke',
      unitLabel: 'rds',
      startAvailable: startMtr,
      burnedThisTurn: ode.ammoRemaining.burnedMortar,
      remainingAfterTurn: remMtr,
      remainingUblPct: pctMtr,
      status: startMtr === 0 ? 'GREEN' : classifyAmmoStatus(pctMtr),
    },
    {
      id: 'ARTILLERY_ROUND',
      label: '105mm / 155mm / GMLRS Fires',
      unitLabel: 'rds',
      startAvailable: startArty,
      burnedThisTurn: ode.ammoRemaining.burnedArty,
      remainingAfterTurn: remArty,
      remainingUblPct: pctArty,
      status: startArty === 0 ? 'GREEN' : classifyAmmoStatus(pctArty),
    },
    {
      id: 'SMALL_ARMS',
      label: '5.56mm / 7.62mm / .50 Cal UBL',
      unitLabel: '% UBL',
      isPercentageOnly: true,
      startAvailable: startSaPct,
      burnedThisTurn: ode.ammoRemaining.burnedSmallArmsPct,
      remainingAfterTurn: remSaPct,
      remainingUblPct: remSaPct,
      status: classifyAmmoStatus(remSaPct),
    },
  ];

  const overallClassVStatus: 'GREEN' | 'AMBER' | 'BLACK' = ammoLedger.some(
    (a) => a.status === 'BLACK' && (a.id === 'ATGM_MISSILE' || a.startAvailable > 0),
  )
    ? 'BLACK'
    : ammoLedger.some((a) => a.status === 'AMBER')
      ? 'AMBER'
      : 'GREEN';

  const blueForceSummary = state.blueForces
    .map((r) => {
      const t = ALL_COFM_TEMPLATES[r.templateId];
      return `${r.count > 1 ? `${r.count}× ` : ''}${r.customTitle || t?.shortName || r.templateId} (${r.strengthPct}%)`;
    })
    .join(' + ');
  const redForceSummary = state.redForces
    .map((r) => {
      const t = ALL_COFM_TEMPLATES[r.templateId];
      return `${r.count > 1 ? `${r.count}× ` : ''}${r.customTitle || t?.shortName || r.templateId} (${r.strengthPct}%)`;
    })
    .join(' + ');

  const excelComparison = computeLegacyExcelComparison({
    state,
    blueFinalFe: Number(blueFinalFe.toFixed(2)),
    redFinalFe: Number(redFinalFe.toFixed(2)),
    adjustedRatioBlueToRed,
    requiredRatioBlueToRed,
    verdict,
    blueLossPct,
    redLossPct,
    estimatedDurationMin,
    reloadCliffMin: ode.reloadCliffMin,
    killBudgetStatus,
    expectedAntiArmorKills,
    targetHullsForBudget,
    maneuverMassShortfall,
    blueGroundManeuverShare,
    groundManeuverRatio,
    transect,
    effCragPct18,
    passThroatWidth18M: passAssoc?.throatWidth18M,
    isMout,
    visCapKm,
    effectiveBlueJamming,
    effectiveRedJamming,
    towedCounterfireBlue,
    blueShoradActive: blueAgg.shoradWuv >= 3.0,
    redShoradActive: redAgg.shoradWuv >= 3.0,
    hasFixedWingCas: blueAgg.fixedWingCasStartWuv > 0 || redAgg.fixedWingCasStartWuv > 0,
  });

  const s3MdmpReadout = [
    `[81ST MBCT (ISV) S2/S3 MDMP STEP 4 COFM WARGAME READOUT — TURN ${state.turnNumber}]`,
    `Title: ${state.assessmentTitle || `Turn ${state.turnNumber} Engagement`}`,
    `Opposing Force: ${state.threatActor === 'OLVANA' ? 'OLVANA · OPAA (ATP 7-100.3)' : 'DONOVIA · DGF (TC 7-100.2)'}`,
    `1. LiDAR 2D Swath [A→B]: ${transect.origin.label} (${transect.origin.mgrs}, ${transect.elevOriginM}m) → ${transect.objective.label} (${transect.objective.mgrs}, ${transect.elevObjM}m)`,
    `   Range: ${transect.distKm} km | Frontage Swath: ${activeFrontageM}m | ΔZ: ${transect.deltaElevM >= 0 ? '+' : ''}${transect.deltaElevM}m | Slope (Mean/P90): ${transect.meanSlopeDeg}°/${transect.p90SlopeDeg}° | >18° Crag: ${effCragPct18}% | <4° Basin: ${transect.openBasinPct}% | LOS Clear: ${transect.losClearPct}%`,
    terrainAssociations.length
      ? `   Named Features: ${terrainAssociations.map((a) => a.badge).join(' | ')}`
      : null,
    `2. Conditions: ${missionMeta.label} | ${weatherMeta.shortLabel} | ${COFM_ILLUM_OPTIONS.find((i) => i.id === state.env.illumination)?.shortLabel} | Recon: ${reconMeta.shortLabel} | ISVs: ${blueIsDismounted ? 'Dismounted Crag Defilade' : 'Mounted Exposed'}`,
    `   Obstacles & EW: ${obstacleTriadNote} | Red Jamming Blue: ${effectiveRedJamming ? 'ON' : 'OFF'} | Blue TLS-BCT Jamming Red: ${effectiveBlueJamming ? 'ON' : 'OFF'} | Red ICP Killed: ${state.env.redIcpKineticKilled ? 'YES' : 'NO'}`,
    `3. Forces: BLUE [${blueForceSummary || 'None'}] (${blueRawFe.toFixed(2)} Raw -> ${blueFinalFe.toFixed(2)} Adj FE) vs RED [${redForceSummary || 'None'}] (${redRawFe.toFixed(2)} Raw -> ${redFinalFe.toFixed(2)} Adj FE)`,
    `4. Verdict: ${verdict} — Reciprocal Ratios [${reciprocalRatioDisplay}] vs FM 6-0 Req ${requiredDisplay}`,
    maneuverMassWarning ? `   Maneuver-Mass Alert: ${maneuverMassWarning}` : null,
    `   Est. Battle Duration: ${durationRangeLabel}${ode.reloadCliffMin !== null ? ` | Reload Cliff @ Min ${ode.reloadCliffMin}` : ''} (${durationReinforceNote})`,
    `   Turn ${state.turnNumber} Attrition: Blue -${blueLossPct}% (End ${blueEndStrengthPct}% · ${classifyCulmination(blueEndStrengthPct)}) | Red -${redLossPct}% (End ${redEndStrengthPct}% · ${classifyCulmination(redEndStrengthPct)})`,
    `   Anti-Armor & Class V (${overallClassVStatus}): ${killBudgetHeadline} | ATGM Rem: ${remAtgm}/${startAtgm} (${pctAtgm}% UBL) | LUS Rem: ${remLus}/${startLus} | Mtr Rem: ${remMtr}/${startMtr} | FA Rem: ${remArty}/${startArty} | Small Arms: ${remSaPct}% UBL`,
    `   3-Model Army Excel Check: 1999 CGSC [${excelComparison.cgsc1999.ratioDisplay} · ${excelComparison.cgsc1999.verdict}] | 2023 CGSOC/TRAC [${excelComparison.cgsocTrac2023.ratioDisplay} · ${excelComparison.cgsocTrac2023.verdict}] | 81st LiDAR v2.5 [${excelComparison.lidarCofmV25.ratioDisplay} · ${verdict}]`,
    counterfireExposureWarning ? `   Counterfire Alert: ${counterfireExposureWarning}` : null,
  ]
    .filter(Boolean)
    .join('\n');

  return {
    transect,
    inferredFrontageM: inferred.frontageM,
    activeFrontageM,
    frontageEchelonLabel,
    terrainAssociations,
    visCapKm,
    blueRawFe: Number(blueRawFe.toFixed(2)),
    redRawFe: Number(redRawFe.toFixed(2)),
    blueStartFe: Number(blueStartFe.toFixed(2)),
    redStartFe: Number(redStartFe.toFixed(2)),
    blueFinalFe: Number(blueFinalFe.toFixed(2)),
    redFinalFe: Number(redFinalFe.toFixed(2)),
    waterfall,
    equationText,
    adjustedRatioBlueToRed: Number(adjustedRatioBlueToRed.toFixed(2)),
    requiredRatioBlueToRed: Number(requiredRatioBlueToRed.toFixed(2)),
    ratioDisplay,
    reciprocalRatioDisplay,
    requiredDisplay,
    verdict,
    verdictDetail,
    blueGroundManeuverShare: Number(blueGroundManeuverShare.toFixed(3)),
    groundManeuverRatio: Number(groundManeuverRatio.toFixed(2)),
    maneuverMassShortfall,
    maneuverMassWarning,
    domains,
    redSurvivingArmoredHulls: redHulls,
    blueSurvivingArmoredHulls: blueAgg.armoredHulls,
    blueSurvivingIsvs: blueAgg.isvHulls,
    blueEffectiveAtgmLaunchers: blueAgg.atgmLaunchersInEffRange,
    blueMaxEffDirectRangeKm,
    redMaxEffDirectRangeKm,
    expectedAntiArmorKillsFromBasicLoad: expectedAntiArmorKills,
    closeRangeSquadHeatKills,
    ambushTrappedHulls: ambushProfile ? ambushProfile.trappedRedHulls : undefined,
    ambushSurpriseScore: ambushProfile ? Number(ambushProfile.qAmbush.toFixed(2)) : undefined,
    ambushEgressScore: ambushProfile ? Number(ambushProfile.qEgress.toFixed(2)) : undefined,
    killBudgetStatus,
    killBudgetHeadline,
    killBudgetDetail,
    isvSurvivabilityNote,
    obstacleTriadNote,
    counterfireExposureWarning,
    estimatedDurationMin,
    durationRangeLabel,
    durationReinforceNote,
    reloadCliffMin: ode.reloadCliffMin,
    stopReason: ode.stopReason,
    effectiveBlueJamming,
    effectiveRedJamming,
    blueDomainSurvival: ode.blueDomainSurvival,
    redDomainSurvival: ode.redDomainSurvival,
    blueCasSurvival: Number(ode.blueCasSurvival.toFixed(3)),
    redCasSurvival: Number(ode.redCasSurvival.toFixed(3)),
    blueLossPct,
    redLossPct,
    blueEndStrengthPct,
    redEndStrengthPct,
    blueCulmination: classifyCulmination(blueEndStrengthPct),
    redCulmination: classifyCulmination(redEndStrengthPct),
    ammoLedger,
    overallClassVStatus,
    excelComparison,
    s3MdmpReadout,
  };
}

// ============================================================================
// 7D. DUAL RECIPROCAL RATIO, PER-UNIT TRAFFIC-LIGHT SURVIVAL & LIVE 3-MODEL
//     LEGACY ARMY EXCEL COMPARATOR (1999 CGSC v4.0 vs 2023 CGSOC/TRAC vs v2.5)
// ============================================================================

export function formatDualReciprocalRatio(ratioBlueToRed: number): string {
  const r = Math.max(0.005, ratioBlueToRed);
  if (r >= 1.0) {
    return `Blue ${r.toFixed(2)} : 1 Red · Red 1 : ${r.toFixed(2)} Blue`;
  }
  const inv = 1 / r;
  return `Blue 1 : ${inv.toFixed(2)} Red · Red ${inv.toFixed(2)} : 1 Blue`;
}

export interface CofmRowProjectedSurvival {
  startPct: number;
  endPct: number;
  rowSurvivalFactor: number;
  isCasSortie: boolean;
  casUncontestedRtb: boolean;
  trafficLight: 'GREEN' | 'AMBER' | 'RED';
}

export function computeProjectedRowEndStrength(
  row: CofmForceRow,
  side: 'BLUE' | 'RED',
  evalRes: Pick<
    CofmEvaluationResult,
    | 'blueDomainSurvival'
    | 'redDomainSurvival'
    | 'blueCasSurvival'
    | 'redCasSurvival'
    | 'blueLossPct'
    | 'redLossPct'
  >,
  customLossOverridePct: number | null = null,
): CofmRowProjectedSurvival {
  const tpl = ALL_COFM_TEMPLATES[row.templateId];
  const isCasSortie = Boolean(
    tpl && tpl.subElements.length > 0 && tpl.subElements.every((se) => Boolean(se.isFixedWingCas)),
  );
  const fallbackLossPct =
    customLossOverridePct !== null
      ? customLossOverridePct
      : side === 'BLUE'
        ? evalRes.blueLossPct
        : evalRes.redLossPct;
  const fallbackFactor = Math.max(0.08, 1 - fallbackLossPct / 100);

  let rowFactor = fallbackFactor;
  let casUncontestedRtb = false;

  if (isCasSortie) {
    const casSurv =
      side === 'BLUE' ? (evalRes.blueCasSurvival ?? 1.0) : (evalRes.redCasSurvival ?? 1.0);
    rowFactor = clampCofm(casSurv, 0.10, 1.0);
    casUncontestedRtb = casSurv >= 0.995;
  } else {
    const domSurv = side === 'BLUE' ? evalRes.blueDomainSurvival : evalRes.redDomainSurvival;
    if (tpl && domSurv && customLossOverridePct === null) {
      let wSum = 0;
      let survSum = 0;
      for (const se of tpl.subElements) {
        const w = se.authQty * se.wuvPerItem;
        wSum += w;
        const sf = se.isFixedWingCas
          ? side === 'BLUE'
            ? (evalRes.blueCasSurvival ?? 1.0)
            : (evalRes.redCasSurvival ?? 1.0)
          : (domSurv[se.domain] ?? fallbackFactor);
        survSum += w * sf;
      }
      if (wSum > 0) rowFactor = Math.max(0.08, survSum / wSum);
    }
  }

  const endPct = casUncontestedRtb
    ? row.strengthPct
    : Math.max(5, Math.min(100, Math.round(row.strengthPct * rowFactor)));
  const trafficLight: 'GREEN' | 'AMBER' | 'RED' =
    endPct >= 75 ? 'GREEN' : endPct >= 50 ? 'AMBER' : 'RED';

  return {
    startPct: row.strengthPct,
    endPct,
    rowSurvivalFactor: rowFactor,
    isCasSortie,
    casUncontestedRtb,
    trafficLight,
  };
}

// 1999 CGSC ST 100-3 / COA COFM Fix BDE 193rd.xlsx Force Equivalents (1.00 FE = 44x M2 Bn / 40x T-80 Bn)
const ST_100_3_FE_BY_TEMPLATE: Record<string, number> = {
  // Blue
  BLUE_SQDN_1_303_CAV: 0.52,
  BLUE_CO_A_3_161: 0.10,
  BLUE_CO_B_3_161: 0.10,
  BLUE_CO_C_3_161: 0.10,
  BLUE_CO_A_1_161: 0.10,
  BLUE_CO_B_1_161: 0.10,
  BLUE_CO_C_1_161: 0.10,
  BLUE_CO_A_1_204: 0.10,
  BLUE_CO_ISV_GENERIC: 0.10,
  BLUE_MPC_3_161: 0.18,
  BLUE_MPC_1_161: 0.18,
  BLUE_MPC_1_204: 0.18,
  BLUE_CO_MFRC: 0.17,
  BLUE_TRP_LIGHT_CAV: 0.17,
  BLUE_CO_M1A2_ATTACHED: 0.43,
  BLUE_BN_3_161_IN: 0.93,
  BLUE_BN_1_161_IN: 0.93,
  BLUE_BN_1_204_IN: 0.93,
  BLUE_BN_2_146_FA: 1.05,
  BLUE_BN_DIV_HIMARS: 4.50,
  BLUE_BTRY_105_M119: 0.25,
  BLUE_BTRY_155_M777: 0.35,
  BLUE_PLT_MPC_JAV: 0.09,
  BLUE_PLT_MPC_81MM: 0.06,
  BLUE_SEC_120MM_MTR: 0.05,
  BLUE_PLT_MPC_LUS: 0.04,
  BLUE_PLT_SCOUT: 0.05,
  BLUE_SLICE_MFRC_EW: 0.00,
  BLUE_PLT_898_SAPPER: 0.06,
  BLUE_SLICE_1_229_AWT: 0.4125,
  BLUE_PLT_M1A2_SLICE: 0.12,
  BLUE_SLICE_HIMARS: 0.50,
  BLUE_SLICE_MSHORAD_CUAS: 0.05,
  BLUE_SLICE_JOINT_CAS: 0.35,
  // Olvana
  OLV_BN_DIV_RECON: 0.20,
  OLV_BN_CAB_RECON: 0.24,
  OLV_BN_62_1_MED_CAB: 0.56,
  OLV_BN_62_2_HVY_CAB: 0.86,
  OLV_BN_62_3_MTN_CAB: 0.62,
  OLV_BN_PCL181_FA: 1.35,
  OLV_BN_PHL11_MRL: 3.50,
  OLV_CO_ARMED_RECON: 0.10,
  OLV_CO_ZTZ99A: 0.265,
  OLV_CO_ZBD04A: 0.215,
  OLV_CO_ZBL08: 0.12,
  OLV_CO_ZTQ15: 0.22,
  OLV_CO_CSK181: 0.11,
  OLV_BTRY_PCL181: 0.4455,
  OLV_BTRY_PHL11: 1.155,
  OLV_PLT_CRAG_GSR_RECON: 0.05,
  OLV_PLT_AFT10: 0.12,
  OLV_PLT_ZTZ99A_SLICE: 0.106,
  OLV_PLT_LOITER_SWARM: 0.04,
  OLV_SLICE_WZ10_WZ19: 0.2915,
  OLV_PLT_SHORAD: 0.05,
  OLV_PLT_GSL130_BREACH: 0.06,
  OLV_SLICE_CSZ181_INEW: 0.00,
  OLV_SLICE_CAS_PAIR: 0.30,
  // Donovia
  DON_BN_DTG_RECON: 0.20,
  DON_BN_211_BTR_MRB: 0.36,
  DON_BN_111_BMP3_MRB: 0.91,
  DON_BN_214_TANK: 1.06,
  DON_BN_21_FA: 1.35,
  DON_BN_BM27_MRL: 3.50,
  DON_CO_BTG_RECON: 0.07,
  DON_CO_T90M: 0.265,
  DON_CO_BMP3M: 0.215,
  DON_CO_BTR82A: 0.12,
  DON_BTRY_2S19M1: 0.4455,
  DON_BTRY_BM27: 1.155,
  DON_PLT_BRM3K_SCOUT: 0.05,
  DON_SLICE_SNAR_PRP4: 0.02,
  DON_PLT_KORNET_D: 0.12,
  DON_PLT_T90M_SLICE: 0.08,
  DON_PLT_LANCET: 0.04,
  DON_SLICE_KA52: 0.2915,
  DON_PLT_SHORAD: 0.05,
  DON_PLT_IMR3_BREACH: 0.06,
  DON_SLICE_ZHITEL_KRASUKHA: 0.00,
  DON_SLICE_SU25_CAS: 0.30,
};

// 2017-2023 CGSOC / TRAC FY17 & DATE Points (Wargame_COFM_GUI.xlsm 'Data'!A3:E92; 37.24 pts = 1.00 CAB-FE)
const TRAC_CAB_ANCHOR_PTS = 37.24;
const TRAC_FY17_PTS_BY_TEMPLATE: Record<string, number> = {
  // Blue
  BLUE_SQDN_1_303_CAV: 23.40,
  BLUE_CO_A_3_161: 2.70,
  BLUE_CO_B_3_161: 2.70,
  BLUE_CO_C_3_161: 2.70,
  BLUE_CO_A_1_161: 2.70,
  BLUE_CO_B_1_161: 2.70,
  BLUE_CO_C_1_161: 2.70,
  BLUE_CO_A_1_204: 2.70,
  BLUE_CO_ISV_GENERIC: 2.70,
  BLUE_MPC_3_161: 4.38,
  BLUE_MPC_1_161: 4.38,
  BLUE_MPC_1_204: 4.38,
  BLUE_CO_MFRC: 6.20,
  BLUE_TRP_LIGHT_CAV: 5.01,
  BLUE_CO_M1A2_ATTACHED: 10.92,
  BLUE_BN_3_161_IN: 19.09,
  BLUE_BN_1_161_IN: 19.09,
  BLUE_BN_1_204_IN: 19.09,
  BLUE_BN_2_146_FA: 20.51,
  BLUE_BN_DIV_HIMARS: 10.48,
  BLUE_BTRY_105_M119: 3.31,
  BLUE_BTRY_155_M777: 4.10,
  BLUE_PLT_MPC_JAV: 2.20,
  BLUE_PLT_MPC_81MM: 1.45,
  BLUE_SEC_120MM_MTR: 1.10,
  BLUE_PLT_MPC_LUS: 1.50,
  BLUE_PLT_SCOUT: 1.65,
  BLUE_SLICE_MFRC_EW: 0.50,
  BLUE_PLT_898_SAPPER: 2.23,
  BLUE_SLICE_1_229_AWT: 1.31,
  BLUE_PLT_M1A2_SLICE: 3.12,
  BLUE_SLICE_HIMARS: 1.40,
  BLUE_SLICE_MSHORAD_CUAS: 1.50,
  BLUE_SLICE_JOINT_CAS: 16.00,
  // Olvana
  OLV_BN_DIV_RECON: 30.52,
  OLV_BN_CAB_RECON: 26.60,
  OLV_BN_62_1_MED_CAB: 46.50,
  OLV_BN_62_2_HVY_CAB: 44.68,
  OLV_BN_62_3_MTN_CAB: 34.20,
  OLV_BN_PCL181_FA: 21.42,
  OLV_BN_PHL11_MRL: 17.95,
  OLV_CO_ARMED_RECON: 8.87,
  OLV_CO_ZTZ99A: 6.34,
  OLV_CO_ZBD04A: 8.30,
  OLV_CO_ZBL08: 8.67,
  OLV_CO_ZTQ15: 5.80,
  OLV_CO_CSK181: 5.57,
  OLV_BTRY_PCL181: 4.26,
  OLV_BTRY_PHL11: 3.00,
  OLV_PLT_CRAG_GSR_RECON: 2.95,
  OLV_PLT_AFT10: 4.95,
  OLV_PLT_ZTZ99A_SLICE: 2.54,
  OLV_PLT_LOITER_SWARM: 1.80,
  OLV_SLICE_WZ10_WZ19: 1.12,
  OLV_PLT_SHORAD: 3.43,
  OLV_PLT_GSL130_BREACH: 5.10,
  OLV_SLICE_CSZ181_INEW: 0.50,
  OLV_SLICE_CAS_PAIR: 14.00,
  // Donovia
  DON_BN_DTG_RECON: 30.52,
  DON_BN_211_BTR_MRB: 42.90,
  DON_BN_111_BMP3_MRB: 47.16,
  DON_BN_214_TANK: 28.01,
  DON_BN_21_FA: 21.42,
  DON_BN_BM27_MRL: 16.92,
  DON_CO_BTG_RECON: 8.87,
  DON_CO_T90M: 6.04,
  DON_CO_BMP3M: 8.30,
  DON_CO_BTR82A: 8.67,
  DON_BTRY_2S19M1: 4.26,
  DON_BTRY_BM27: 2.70,
  DON_PLT_BRM3K_SCOUT: 2.95,
  DON_SLICE_SNAR_PRP4: 1.50,
  DON_PLT_KORNET_D: 4.29,
  DON_PLT_T90M_SLICE: 1.81,
  DON_PLT_LANCET: 1.80,
  DON_SLICE_KA52: 1.12,
  DON_PLT_SHORAD: 3.43,
  DON_PLT_IMR3_BREACH: 5.10,
  DON_SLICE_ZHITEL_KRASUKHA: 0.50,
  DON_SLICE_SU25_CAS: 14.00,
};

type LegacyPosturePairKey =
  | 'DA_VS_DD'
  | 'DA_VS_HD'
  | 'DD_VS_DA'
  | 'DD_VS_HA'
  | 'HA_VS_DD'
  | 'HA_VS_HD'
  | 'HD_VS_DA'
  | 'HD_VS_HA'
  | 'ME_VS_ME';

const CGSC_1999_BRACKETS = [0.25, 0.33, 0.50, 1.0, 2.0, 3.0, 4.0] as const;
const CGSC_1999_BCTP_TABLE: Record<LegacyPosturePairKey, readonly [number, number][]> = {
  DA_VS_DD: [[60, 10], [50, 10], [40, 15], [30, 20], [25, 25], [15, 40], [10, 50]],
  DA_VS_HD: [[50, 15], [40, 15], [40, 20], [30, 30], [25, 40], [15, 50], [10, 65]],
  DD_VS_DA: [[50, 10], [40, 15], [25, 25], [20, 30], [15, 40], [10, 50], [10, 60]],
  DD_VS_HA: [[40, 20], [25, 25], [20, 30], [15, 40], [15, 50], [10, 60], [5, 70]],
  HA_VS_DD: [[50, 20], [35, 10], [50, 10], [50, 25], [25, 30], [25, 40], [20, 50]],
  HA_VS_HD: [[60, 10], [40, 10], [30, 15], [15, 15], [15, 30], [10, 50], [10, 60]],
  HD_VS_DA: [[65, 10], [50, 15], [40, 25], [30, 30], [20, 40], [15, 40], [15, 50]],
  HD_VS_HA: [[60, 10], [40, 10], [25, 15], [15, 15], [15, 30], [10, 40], [10, 60]],
  ME_VS_ME: [[40, 10], [30, 10], [25, 15], [20, 20], [15, 25], [10, 30], [10, 40]],
};

function mapMissionToLegacyPosture(mission: CofmMissionId): {
  pairKey: LegacyPosturePairKey;
  label: string;
  excelReqRatio: number;
} {
  switch (mission) {
    case 'PREPARED_DEFENSE':
      return { pairKey: 'DD_VS_DA', label: 'Delib Def vs Delib Atk', excelReqRatio: 1 / 3.0 };
    case 'HASTY_DEFENSE':
      return { pairKey: 'HD_VS_DA', label: 'Hasty Def vs Delib Atk', excelReqRatio: 0.40 };
    case 'DELAY':
      return {
        pairKey: 'HD_VS_DA',
        label: 'Hasty Def vs Delib Atk (no Delay row)',
        excelReqRatio: 1 / 6.0,
      };
    case 'AMBUSH_DEFILE':
      return {
        pairKey: 'HD_VS_HA',
        label: 'Hasty Def vs Hasty Atk (no Ambush row)',
        excelReqRatio: 0.40,
      };
    case 'MOVEMENT_TO_CONTACT':
      return { pairKey: 'ME_VS_ME', label: 'Meeting Engagement vs ME', excelReqRatio: 1.0 };
    case 'COUNTERATTACK_FLANK':
      return {
        pairKey: 'HA_VS_HD',
        label: 'Hasty Atk vs Hasty Def (no Flank row)',
        excelReqRatio: 1.0,
      };
    case 'FIX_ATTACK':
      return {
        pairKey: 'DA_VS_HD',
        label: 'Delib Atk vs Hasty Def (no Fix row)',
        excelReqRatio: 2.5,
      };
    case 'HASTY_ATTACK':
      return { pairKey: 'HA_VS_HD', label: 'Hasty Atk vs Hasty Def', excelReqRatio: 2.5 };
    case 'DELIBERATE_ATK_HASTY_DEF':
      return { pairKey: 'DA_VS_HD', label: 'Delib Atk vs Hasty Def', excelReqRatio: 2.5 };
    case 'DELIBERATE_ATTACK':
      return { pairKey: 'DA_VS_DD', label: 'Delib Atk vs Delib Def', excelReqRatio: 3.0 };
    case 'BREACH_FORTIFIED':
      return {
        pairKey: 'DA_VS_DD',
        label: 'Delib Atk vs Delib Def (no Breach row)',
        excelReqRatio: 3.0,
      };
  }
}

function computeRowEffectiveScale(row: CofmForceRow): number {
  if (!row.subElementOverrides) {
    return Math.max(0, row.count) * clampCofm(row.strengthPct / 100, 0, 2);
  }
  const tpl = ALL_COFM_TEMPLATES[row.templateId];
  if (!tpl) return Math.max(0, row.count) * clampCofm(row.strengthPct / 100, 0, 2);
  let auth1xWuv = 0;
  let survWuv = 0;
  for (const se of tpl.subElements) {
    auth1xWuv += se.authQty * se.wuvPerItem;
    survWuv += getEffectiveSubElementQty(row, se) * se.wuvPerItem;
  }
  return auth1xWuv > 1e-4 ? survWuv / auth1xWuv : Math.max(0, row.count) * (row.strengthPct / 100);
}

function evaluateSpurlinCgsocLosses(
  pairKey: LegacyPosturePairKey,
  ratioBlueToRed: number,
): { blueLossPct: number; redLossPct: number } {
  const r = clampCofm(ratioBlueToRed, 0.20, 5.00);
  if (pairKey === 'ME_VS_ME') {
    const lBlue = clampCofm(Math.max(0.05, 0.1849 * Math.pow(r, -0.8375)), 0.05, 0.95);
    const lRed =
      r >= 4.75 ? 0.78 : clampCofm(Math.max(0.05, 0.1849 * Math.pow(r, 0.8375)), 0.05, 0.80);
    return { blueLossPct: Math.round(lBlue * 100), redLossPct: Math.round(lRed * 100) };
  }

  const blueIsAttacker =
    pairKey === 'DA_VS_DD' ||
    pairKey === 'DA_VS_HD' ||
    pairKey === 'HA_VS_DD' ||
    pairKey === 'HA_VS_HD';
  const rAtk = blueIsAttacker ? r : clampCofm(1 / r, 0.20, 5.00);
  let lAtk = 0.30;
  let lDef = 0.25;

  if (pairKey === 'DA_VS_DD' || pairKey === 'DD_VS_DA') {
    lAtk = clampCofm(0.3772 * Math.pow(rAtk, -0.5978), 0.01, 0.99);
    lDef = clampCofm(0.2111 + 0.1248 * Math.log(rAtk), 0.01, 0.99);
  } else if (pairKey === 'DA_VS_HD' || pairKey === 'HD_VS_DA') {
    lAtk = clampCofm(0.2272 * Math.pow(rAtk, -0.5960), 0.01, 0.99);
    lDef = clampCofm(0.3111 + 0.1248 * Math.log(rAtk), 0.01, 0.99);
  } else if (pairKey === 'HA_VS_DD' || pairKey === 'DD_VS_HA') {
    lAtk = clampCofm(0.5051 - 0.1829 * Math.log(rAtk), 0.01, 0.99);
    lDef = clampCofm(Math.max(0, 0.1353 + 0.0978 * Math.log(rAtk)), 0.0, 0.99);
  } else {
    lAtk = clampCofm(0.4051 - 0.1829 * Math.log(rAtk), 0.01, 0.99);
    lDef = clampCofm(0.2826 + 0.1011 * Math.log(rAtk), 0.01, 0.99);
  }

  return blueIsAttacker
    ? { blueLossPct: Math.round(lAtk * 100), redLossPct: Math.round(lDef * 100) }
    : { blueLossPct: Math.round(lDef * 100), redLossPct: Math.round(lAtk * 100) };
}

interface InternalExcelCompareContext {
  state: CofmScenarioState;
  blueFinalFe: number;
  redFinalFe: number;
  adjustedRatioBlueToRed: number;
  requiredRatioBlueToRed: number;
  verdict: 'FAVORABLE' | 'MARGINAL RISK' | 'UNFAVORABLE';
  blueLossPct: number;
  redLossPct: number;
  estimatedDurationMin: number;
  reloadCliffMin: number | null;
  killBudgetStatus: 'GREEN' | 'AMBER' | 'BLACK';
  expectedAntiArmorKills: number;
  targetHullsForBudget: number;
  maneuverMassShortfall: boolean;
  blueGroundManeuverShare: number;
  groundManeuverRatio: number;
  transect: CofmSwathTransect;
  effCragPct18: number;
  passThroatWidth18M?: number;
  isMout: boolean;
  visCapKm: number;
  effectiveBlueJamming: boolean;
  effectiveRedJamming: boolean;
  towedCounterfireBlue: boolean;
  blueShoradActive: boolean;
  redShoradActive: boolean;
  hasFixedWingCas: boolean;
}

export function computeLegacyExcelComparison(
  stateOrCtx: CofmScenarioState | InternalExcelCompareContext,
): CofmExcelComparisonResult {
  if ('turnNumber' in stateOrCtx && 'blueForces' in stateOrCtx) {
    return evaluateCofmScenario(stateOrCtx).excelComparison;
  }
  const ctx = stateOrCtx;
  const { state } = ctx;
  const posture = mapMissionToLegacyPosture(state.env.mission);

  // 1. Sum 1999 CGSC ST 100-3 & 2023 TRAC FY17 Force Equivalents across active Blue & Red rows
  let cgscBlue = 0;
  let cgscRed = 0;
  let tracBluePts = 0;
  let tracRedPts = 0;
  let hasRocketMrlInflation = false;

  for (const r of state.blueForces) {
    const tpl = ALL_COFM_TEMPLATES[r.templateId];
    if (!tpl || r.count <= 0) continue;
    const scale = computeRowEffectiveScale(r);
    const fallbackFe =
      tpl.subElements.reduce((s, e) => s + e.authQty * e.wuvPerItem, 0) / 100;
    const stBase = ST_100_3_FE_BY_TEMPLATE[r.templateId] ?? fallbackFe;
    cgscBlue += scale * stBase;
    if (r.templateId === 'BLUE_BN_DIV_HIMARS' || r.templateId === 'BLUE_SLICE_HIMARS') {
      hasRocketMrlInflation = true;
    }

    let trBase = TRAC_FY17_PTS_BY_TEMPLATE[r.templateId] ?? fallbackFe * TRAC_CAB_ANCHOR_PTS;
    if (
      (r.templateId === 'BLUE_BN_3_161_IN' ||
        r.templateId === 'BLUE_BN_1_161_IN' ||
        r.templateId === 'BLUE_BN_1_204_IN') &&
      r.customTitle &&
      /sbct|stryker/i.test(r.customTitle)
    ) {
      trBase = 33.45;
    } else if (
      r.templateId === 'BLUE_BN_DIV_HIMARS' &&
      r.customTitle &&
      /mlrs|m270/i.test(r.customTitle)
    ) {
      trBase = 13.08;
    }
    tracBluePts += scale * trBase;
  }

  for (const r of state.redForces) {
    const tpl = ALL_COFM_TEMPLATES[r.templateId];
    if (!tpl || r.count <= 0) continue;
    const scale = computeRowEffectiveScale(r);
    const fallbackFe =
      tpl.subElements.reduce((s, e) => s + e.authQty * e.wuvPerItem, 0) / 100;
    const stBase = ST_100_3_FE_BY_TEMPLATE[r.templateId] ?? fallbackFe;
    cgscRed += scale * stBase;
    if (r.templateId === 'DON_BN_BM27_MRL' || r.templateId === 'OLV_BN_PHL11_MRL') {
      hasRocketMrlInflation = true;
    }

    const trBase = TRAC_FY17_PTS_BY_TEMPLATE[r.templateId] ?? fallbackFe * TRAC_CAB_ANCHOR_PTS;
    tracRedPts += scale * trBase;
  }

  cgscBlue = Math.max(0.01, cgscBlue);
  cgscRed = Math.max(0.01, cgscRed);
  tracBluePts = Math.max(0.1, tracBluePts);
  tracRedPts = Math.max(0.1, tracRedPts);

  // Model 1: 1999 CGSC v4.0 (ST 100-3 / COA COFM Fix BDE 193rd.xlsx)
  const cgscRatio = cgscBlue / cgscRed;
  let cgscCrash: string | null = null;
  let cgscBlueLoss: number | null = null;
  let cgscRedLoss: number | null = null;
  let cgscVerdict: CofmLegacyModelColumn['verdict'];

  if (cgscRatio < 0.25) {
    cgscCrash = '#N/A (<1:4 MATCH Crash)';
    cgscVerdict = 'FORMULA #N/A';
  } else if (posture.pairKey === 'ME_VS_ME') {
    // Workbook-scoped DamageTable stops at $A$2:$O$18, omitting Row 19!
    cgscCrash = 'N/A (Row 19 Range Bug)';
    let bIdx = 0;
    for (let i = 0; i < CGSC_1999_BRACKETS.length; i++) {
      if (cgscRatio >= CGSC_1999_BRACKETS[i]) bIdx = i;
    }
    const [bl, rl] = CGSC_1999_BCTP_TABLE.ME_VS_ME[bIdx];
    cgscBlueLoss = bl;
    cgscRedLoss = rl;
    const cf = cgscRatio / Math.max(0.05, posture.excelReqRatio);
    cgscVerdict = cf >= 1.15 ? 'FAVORABLE' : cf >= 0.85 ? 'MARGINAL RISK' : 'UNFAVORABLE';
  } else {
    let bIdx = 0;
    for (let i = 0; i < CGSC_1999_BRACKETS.length; i++) {
      if (cgscRatio >= CGSC_1999_BRACKETS[i]) bIdx = i;
    }
    const [bl, rl] = CGSC_1999_BCTP_TABLE[posture.pairKey][bIdx];
    cgscBlueLoss = bl;
    cgscRedLoss = rl;
    const cf = cgscRatio / Math.max(0.05, posture.excelReqRatio);
    cgscVerdict = cf >= 1.05 ? 'FAVORABLE' : cf >= 0.85 ? 'MARGINAL RISK' : 'UNFAVORABLE';
  }

  const cgsc1999: CofmLegacyModelColumn = {
    modelId: 'CGSC_1999',
    modelTitle: '1999 CGSC v4.0 (ST 100-3)',
    modelSubtitle: 'COA COFM Fix BDE 193rd.xlsx',
    posturePairLabel: posture.label,
    blueFe: Number(cgscBlue.toFixed(2)),
    redFe: Number(cgscRed.toFixed(2)),
    feUnitLabel: 'ST 100-3 FE',
    ratioBlueToRed: Number(cgscRatio.toFixed(2)),
    ratioDisplay:
      cgscRatio >= 1.0
        ? `${cgscRatio.toFixed(2)} : 1`
        : `1 : ${(1 / cgscRatio).toFixed(2)} (${cgscRatio.toFixed(2)}:1)`,
    reciprocalDisplay: `${(1 / cgscRatio).toFixed(2)} : 1 Red:Blue`,
    requiredRatio: Number(posture.excelReqRatio.toFixed(2)),
    verdict: cgscVerdict,
    formulaCrashError: cgscCrash,
    blueLossPct: cgscBlueLoss,
    redLossPct: cgscRedLoss,
    blindSpotsSummary: '0 Terrain · 0 Dust/EW · 4.50 FE MLRS Inflation · <1:4 #N/A Crash',
  };

  // Model 2: 2023 CGSOC / TRAC (Wargame_COFM_GUI.xlsm + Dr. Spurlin 33-Bracket Equations)
  const tracRatio = tracBluePts / tracRedPts;
  const tracBlueCabFe = tracBluePts / TRAC_CAB_ANCHOR_PTS;
  const tracRedCabFe = tracRedPts / TRAC_CAB_ANCHOR_PTS;
  let tracCrash: string | null = null;
  let tracBlueLoss: number | null = null;
  let tracRedLoss: number | null = null;
  let tracVerdict: CofmLegacyModelColumn['verdict'];

  if (tracRatio < 0.20) {
    tracCrash = '#N/A (<1:5 MATCH Crash)';
    tracVerdict = 'FORMULA #N/A';
  } else {
    const sp = evaluateSpurlinCgsocLosses(posture.pairKey, tracRatio);
    tracBlueLoss = sp.blueLossPct;
    tracRedLoss = sp.redLossPct;
    const cf = tracRatio / Math.max(0.05, posture.excelReqRatio);
    tracVerdict = cf >= 1.05 ? 'FAVORABLE' : cf >= 0.85 ? 'MARGINAL RISK' : 'UNFAVORABLE';
  }

  const cgsocTrac2023: CofmLegacyModelColumn = {
    modelId: 'CGSOC_TRAC_2023',
    modelTitle: '2023 CGSOC / TRAC FY17',
    modelSubtitle: 'Wargame_COFM_GUI.xlsm',
    posturePairLabel: posture.label,
    blueFe: Number(tracBlueCabFe.toFixed(2)),
    redFe: Number(tracRedCabFe.toFixed(2)),
    feUnitLabel: 'CAB-FE',
    rawTracBluePts: Number(tracBluePts.toFixed(1)),
    rawTracRedPts: Number(tracRedPts.toFixed(1)),
    ratioBlueToRed: Number(tracRatio.toFixed(2)),
    ratioDisplay:
      tracRatio >= 1.0
        ? `${tracRatio.toFixed(2)} : 1`
        : `1 : ${(1 / tracRatio).toFixed(2)} (${tracRatio.toFixed(2)}:1)`,
    reciprocalDisplay: `${(1 / tracRatio).toFixed(2)} : 1 Red:Blue`,
    requiredRatio: Number(posture.excelReqRatio.toFixed(2)),
    verdict: tracVerdict,
    formulaCrashError: tracCrash,
    blueLossPct: tracBlueLoss,
    redLossPct: tracRedLoss,
    casAppliesGroundAttritionBug: ctx.hasFixedWingCas,
    blindSpotsSummary: '0 LiDAR Terrain · 0 Class V Cliff · Flat % Loss on CAS/FA',
  };

  // Model 3: 81st S2 Bare-Earth LiDAR COFM v2.5
  const v25Ratio = ctx.adjustedRatioBlueToRed;
  const lidarCofmV25: CofmLegacyModelColumn = {
    modelId: 'LIDAR_COFM_V25',
    modelTitle: '81st S2 LiDAR COFM v2.5',
    modelSubtitle: '5×32 Bare-Earth + 1-Min ODE',
    posturePairLabel:
      COFM_MISSION_OPTIONS.find((m) => m.id === state.env.mission)?.shortLabel || state.env.mission,
    blueFe: ctx.blueFinalFe,
    redFe: ctx.redFinalFe,
    feUnitLabel: 'LiDAR Adj FE',
    ratioBlueToRed: Number(v25Ratio.toFixed(2)),
    ratioDisplay:
      v25Ratio >= 1.0
        ? `${v25Ratio.toFixed(2)} : 1`
        : `1 : ${(1 / v25Ratio).toFixed(2)} (${v25Ratio.toFixed(2)}:1)`,
    reciprocalDisplay: `${(1 / Math.max(0.005, v25Ratio)).toFixed(2)} : 1 Red:Blue`,
    requiredRatio: Number(ctx.requiredRatioBlueToRed.toFixed(2)),
    verdict: ctx.verdict,
    formulaCrashError: null,
    blueLossPct: ctx.blueLossPct,
    redLossPct: ctx.redLossPct,
    blindSpotsSummary: `${ctx.estimatedDurationMin}m ODE · Class V ${ctx.killBudgetStatus}${ctx.maneuverMassShortfall ? ' · Maneuver Floor Cap' : ''}`,
  };

  // Dynamic Battle-Specific Divergence Takeaways (2–4 crisp reasons)
  const reasons: string[] = [];

  if (ctx.maneuverMassShortfall || hasRocketMrlInflation) {
    reasons.push(
      ctx.maneuverMassShortfall
        ? `Fires-Swamping Illusion Exposed: 1999 ST 100-3 weights Rocket/MLRS Bns at 4.50 FE & AH-64s at 1.65 FE/Co (${cgsc1999.ratioDisplay} vs TRAC ${cgsocTrac2023.ratioDisplay}); 81st COFM v2.5 flags Maneuver-Mass Shortfall (${Math.round(ctx.blueGroundManeuverShare * 100)}% Blue ground share, ${ctx.groundManeuverRatio.toFixed(2)}:1 ground ratio) so Fires/Air cannot spoof an unsupported armor fix or attack.`
        : `Fires & Aviation Re-Calibration: 1999 ST 100-3 inflates MRL/MLRS Bns to 3.50–4.50 FE (${cgsc1999.ratioDisplay}), whereas TRAC FY17 (${cgsocTrac2023.ratioDisplay}) and 81st COFM v2.5 (${lidarCofmV25.ratioDisplay}) compress indirect fires to ~0.55–0.76 FE so artillery cannot replace maneuver mass.`,
    );
  }

  if (cgscCrash || tracCrash) {
    reasons.push(
      `Excel Lookup Crash vs Continuous Physics: ${cgscCrash ? `1999 Excel crashes with ${cgscCrash}` : `2023 Excel crashes with ${tracCrash}`} at ${state.env.mission === 'DELAY' ? 'doctrinal 1:6 Delay ratios' : 'asymmetric <1:4 company/screen odds'}, whereas 81st COFM v2.5 integrates continuous 1-min Lanchester attrition (${ctx.estimatedDurationMin} min).`,
    );
  }

  if (
    Math.abs(ctx.transect.deltaElevM) >= 12 ||
    ctx.effCragPct18 >= 12 ||
    ctx.passThroatWidth18M !== undefined ||
    ctx.isMout ||
    state.env.mission === 'AMBUSH_DEFILE'
  ) {
    const dzSign = ctx.transect.deltaElevM >= 0 ? '+' : '';
    reasons.push(
      `Bare-Earth LiDAR vs Flat-Earth Excel: Both Excel sheets apply 0 terrain modifiers; 81st 5×32 LiDAR swath prices ${dzSign}${Math.round(ctx.transect.deltaElevM)}m ΔZ, ${ctx.effCragPct18}% >18° crag slope caps${ctx.passThroatWidth18M ? `, and ${ctx.passThroatWidth18M}m pass throat canalization` : ''}${ctx.isMout ? ' + ≤1.2km MOUT compression' : ''}.`,
    );
  }

  if (ctx.hasFixedWingCas || ctx.blueShoradActive || ctx.redShoradActive) {
    reasons.push(
      ctx.hasFixedWingCas
        ? `CAS Ground-Attrition Bug & SHORAD Physics: Wargame_COFM_GUI.xlsm uniformly docks CAS aircraft by ground casualty % (D8=B8*(1-D4)) with 0 air-defense interaction; 81st COFM v2.5 keeps CAS at 100% Sortie RTB against ground fire while damping air sorties under SHORAD & <1.5km dust/>25kt wind.`
        : `Active C-UAS / SHORAD Umbrella: Both Excel sheets ignore air-defense interactions; 81st COFM v2.5 applies 0.76×–0.62× SHORAD damping against enemy loitering swarms, attack helicopters, and CAS.`,
    );
  }

  if (
    reasons.length < 4 &&
    (ctx.killBudgetStatus !== 'GREEN' || ctx.reloadCliffMin !== null || ctx.targetHullsForBudget >= 10)
  ) {
    reasons.push(
      `Class V Anti-Armor Shot Budget: Legacy spreadsheets assume infinite missiles; 81st COFM v2.5 audits ${ctx.expectedAntiArmorKills} expected AT kills vs ${ctx.targetHullsForBudget} engaged Red hulls (${ctx.killBudgetStatus}${ctx.reloadCliffMin !== null ? ` · Reload Cliff @ Min ${ctx.reloadCliffMin}` : ''}).`,
    );
  }

  if (
    reasons.length < 4 &&
    (state.env.weather !== 'CLEAR_MILD' ||
      ctx.effectiveBlueJamming ||
      ctx.effectiveRedJamming ||
      ctx.towedCounterfireBlue)
  ) {
    reasons.push(
      `Mojave Weather, CEMA & Towed Counterfire: Excel sheets apply 0 spectrum or environmental physics; 81st COFM v2.5 prices ≤${ctx.visCapKm}km visibility${ctx.effectiveBlueJamming || ctx.effectiveRedJamming ? ', domain-scoped EW jamming' : ''}${ctx.towedCounterfireBlue ? ', and 210s towed FA counterfire exposure' : ''}.`,
    );
  }

  if (reasons.length < 2) {
    reasons.push(
      `Heterogeneous 1-Min Lanchester ODE vs Static Table Lookup: 81st COFM v2.5 resolves domain-specific survival across ${ctx.estimatedDurationMin} min (${ctx.transect.distKm} km range) instead of applying a flat uniform % loss across tanks, infantry, artillery, and aircraft.`,
    );
  }

  return {
    cgsc1999,
    cgsocTrac2023,
    lidarCofmV25,
    divergenceReasons: reasons.slice(0, 4),
  };
}

// ============================================================================
// 8. GLOBAL REACTIVE COFM STORE, 3-CORRIDOR WORKSPACE, TURN CARRYOVER & LOG
// ============================================================================

export type CofmCorridorSlotId = 0 | 1 | 2;

export function buildDefaultEnvironment(): CofmEnvironmentConfig {
  return {
    illumination: 'DAY_CLEAR',
    weather: 'AUG_SEP_HEAT_DA', // NTC Aug-Sep Rotation (Mojave Late Summer) DEFAULT (#597)
    mission: 'PREPARED_DEFENSE',
    isvPosture: 'DISMOUNTED_CRAG_DEFILADE',
    reconState: 'SEEING_FIRST',
    obstacles: 'FASCAM_4HR',
    obstacleDirectFireOverwatch: true,
    obstaclePreRegIndirectTrp: true,
    redJammingBlue: false,
    blueJammingRed: false,
    redIcpKineticKilled: false,
  };
}

export function buildDefaultCofmState(actor: ThreatActorId = getThreatActor()): CofmScenarioState {
  const p0 = COFM_VECTOR_PRESETS[0];
  return {
    turnNumber: 1,
    assessmentTitle: `Turn 1 · ${p0.shortPill}`,
    threatActor: actor,
    selectedPresetId: p0.id,
    origin: p0.origin,
    objective: p0.objective,
    frontageOverrideM: null,
    liveMapTransect: null,
    env: buildDefaultEnvironment(),
    blueForces: BLUE_TASK_ORG_PRESETS[0].buildRows(),
    redForces:
      actor === 'OLVANA'
        ? OLVANA_TASK_ORG_PRESETS[1].buildRows()
        : DONOVIA_TASK_ORG_PRESETS[1].buildRows(),
    blueCustomLossOverridePct: null,
    redCustomLossOverridePct: null,
    classVCarryover: {
      atgmPct: 100,
      loiteringPct: 100,
      mortarPct: 100,
      artilleryPct: 100,
      smallArmsPct: 100,
    },
  };
}

function buildInitialCorridorSlots(
  actor: ThreatActorId = getThreatActor(),
): [CofmScenarioState, CofmScenarioState, CofmScenarioState] {
  const c1 = buildDefaultCofmState(actor);
  const pGranite =
    COFM_VECTOR_PRESETS.find((p) => p.id === 'PRESET_GRANITE_PASS_SADDLE') || COFM_VECTOR_PRESETS[0];
  const c2: CofmScenarioState = {
    ...buildDefaultCofmState(actor),
    assessmentTitle: `Turn 1 · ${pGranite.shortPill}`,
    selectedPresetId: pGranite.id,
    origin: pGranite.origin,
    objective: pGranite.objective,
    env: {
      ...buildDefaultEnvironment(),
      mission: pGranite.recommendedMission,
      obstacles: pGranite.recommendedObstacles,
    },
    blueForces: BLUE_TASK_ORG_PRESETS[1].buildRows(),
    redForces:
      actor === 'OLVANA'
        ? OLVANA_TASK_ORG_PRESETS[1].buildRows()
        : DONOVIA_TASK_ORG_PRESETS[1].buildRows(),
  };
  const pAmbush =
    COFM_VECTOR_PRESETS.find((p) => p.id === 'WEST_GRANITE_450M_AMBUSH') || COFM_VECTOR_PRESETS[0];
  const c3: CofmScenarioState = {
    ...buildDefaultCofmState(actor),
    assessmentTitle: `Turn 1 · ${pAmbush.shortPill}`,
    selectedPresetId: pAmbush.id,
    origin: pAmbush.origin,
    objective: pAmbush.objective,
    env: {
      ...buildDefaultEnvironment(),
      mission: pAmbush.recommendedMission,
      obstacles: pAmbush.recommendedObstacles,
    },
    blueForces: [createForceRow('BLUE_CO_A_3_161', 1, 100)],
    redForces:
      actor === 'OLVANA'
        ? [createForceRow('OLV_BN_62_1_MED_CAB', 1, 74)]
        : [createForceRow('DON_BN_211_BTR_MRB', 1, 80)],
  };
  return [c1, c2, c3];
}

let _cofmModalOpen = false;
let _cofmActiveStep: 1 | 2 | 3 | 4 | 'LOG' = 1;
let _activeCorridorIdx: CofmCorridorSlotId = 0;
let _corridorSlots: [CofmScenarioState, CofmScenarioState, CofmScenarioState] =
  buildInitialCorridorSlots();
let _cofmState: CofmScenarioState = _corridorSlots[0];
const _cofmListeners = new Set<() => void>();

function syncActiveCorridorSlot(): void {
  _corridorSlots[_activeCorridorIdx] = _cofmState;
}

function emitCofmChange(): void {
  syncActiveCorridorSlot();
  _cofmListeners.forEach((fn) => fn());
}

// Keep threatActor & Red task-org synced cleanly when user toggles OLVANA <-> DONOVIA
subscribeThreatActor((nextActor) => {
  let changed = false;
  for (let i = 0; i < 3; i++) {
    const slot = _corridorSlots[i];
    if (slot.threatActor !== nextActor) {
      const hasWrongSide = slot.redForces.some((r) => {
        const tpl = ALL_COFM_TEMPLATES[r.templateId];
        return !tpl || tpl.faction !== nextActor;
      });
      _corridorSlots[i] = {
        ...slot,
        threatActor: nextActor,
        redForces: hasWrongSide
          ? nextActor === 'OLVANA'
            ? OLVANA_TASK_ORG_PRESETS[1].buildRows()
            : DONOVIA_TASK_ORG_PRESETS[1].buildRows()
          : slot.redForces,
      };
      changed = true;
    }
  }
  if (changed) {
    _cofmState = _corridorSlots[_activeCorridorIdx];
    _cofmListeners.forEach((fn) => fn());
  }
});

export function getActiveCofmCorridorIndex(): CofmCorridorSlotId {
  return _activeCorridorIdx;
}

export function getCofmCorridorSlots(): readonly [
  CofmScenarioState,
  CofmScenarioState,
  CofmScenarioState,
] {
  syncActiveCorridorSlot();
  return _corridorSlots;
}

export function setActiveCofmCorridor(idx: CofmCorridorSlotId): void {
  syncActiveCorridorSlot();
  _activeCorridorIdx = idx;
  _cofmState = _corridorSlots[idx];
  _cofmListeners.forEach((fn) => fn());
}

export function resetAllCofmCorridors(): void {
  _corridorSlots = buildInitialCorridorSlots(getThreatActor());
  _activeCorridorIdx = 0;
  _cofmState = _corridorSlots[0];
  _cofmListeners.forEach((fn) => fn());
}

export function exportMultiCorridorSyncMatrix(format: 'MARKDOWN' | 'CSV' = 'MARKDOWN'): string {
  syncActiveCorridorSlot();
  const slotRows = _corridorSlots.map((st, idx) => {
    const ev = evaluateCofmScenario(st);
    const missionLbl =
      COFM_MISSION_OPTIONS.find((m) => m.id === st.env.mission)?.shortLabel || st.env.mission;
    const blueUnits = st.blueForces
      .map((r) => `${r.count > 1 ? `${r.count}x ` : ''}${r.customTitle || ALL_COFM_TEMPLATES[r.templateId]?.shortName || r.templateId} (${r.strengthPct}%)`)
      .join(' + ');
    const redUnits = st.redForces
      .map((r) => `${r.count > 1 ? `${r.count}x ` : ''}${r.customTitle || ALL_COFM_TEMPLATES[r.templateId]?.shortName || r.templateId} (${r.strengthPct}%)`)
      .join(' + ');
    return {
      corridorLabel: `Corridor ${idx + 1}`,
      turn: st.turnNumber,
      title: st.assessmentTitle || `Corridor ${idx + 1}`,
      vector: `${ev.transect.origin.label} (${ev.transect.origin.mgrs}) -> ${ev.transect.objective.label} (${ev.transect.objective.mgrs})`,
      mission: missionLbl,
      blueUnits: blueUnits || 'None',
      redUnits: redUnits || 'None',
      fePair: `B ${ev.blueStartFe.toFixed(2)}->${ev.blueFinalFe.toFixed(2)} / R ${ev.redStartFe.toFixed(2)}->${ev.redFinalFe.toFixed(2)} FE`,
      reciprocal: ev.reciprocalRatioDisplay,
      verdict: ev.maneuverMassShortfall ? `${ev.verdict} (MANEUVER FLOOR CAP)` : ev.verdict,
      durationCliff: `${ev.estimatedDurationMin}m${ev.reloadCliffMin !== null ? ` (Cliff @ ${ev.reloadCliffMin}m)` : ''}`,
      endStr: `B ${ev.blueEndStrengthPct}% (-${ev.blueLossPct}%) / R ${ev.redEndStrengthPct}% (-${ev.redLossPct}%)`,
      classV: `${ev.overallClassVStatus} (${ev.expectedAntiArmorKillsFromBasicLoad}/${ev.redSurvivingArmoredHulls} AT)`,
    };
  });

  if (format === 'CSV') {
    const csvEsc = (s: string | number) => `"${String(s).replace(/"/g, '""')}"`;
    const hdr = [
      'Corridor',
      'Turn',
      'Engagement Title',
      'LiDAR Vector & MGRS',
      'Mission Posture',
      'Blue Task-Org',
      'Red Task-Org',
      'Start -> Adj FE',
      'Reciprocal Force Ratios',
      'FM 6-0 Verdict',
      'Duration & Reload Cliff',
      'Post-Turn End Strength',
      'Class V & AT Budget',
    ]
      .map(csvEsc)
      .join(',');
    const lines = slotRows.map((r) =>
      [
        r.corridorLabel,
        r.turn,
        r.title,
        r.vector,
        r.mission,
        r.blueUnits,
        r.redUnits,
        r.fePair,
        r.reciprocal,
        r.verdict,
        r.durationCliff,
        r.endStr,
        r.classV,
      ]
        .map(csvEsc)
        .join(','),
    );
    return [hdr, ...lines].join('\n');
  }

  const mdHdr = [
    '# 81st MBCT (ISV) S3 Multi-Corridor COA Synchronization Matrix (COFM v2.5)',
    '',
    '| Corridor | Turn | Vector & MGRS | Mission | Blue vs Red Forces | Adj FE & Reciprocal Ratios | Verdict | Duration / Cliff | End Str % | Class V |',
    '|---|---|---|---|---|---|---|---|---|---|',
  ];
  const mdLines = slotRows.map(
    (r) =>
      `| **${r.corridorLabel}** | T${r.turn} | ${r.vector} | ${r.mission} | **B:** ${r.blueUnits}<br>**R:** ${r.redUnits} | ${r.fePair}<br>${r.reciprocal} | **${r.verdict}** | ${r.durationCliff} | ${r.endStr} | ${r.classV} |`,
  );
  return [...mdHdr, ...mdLines].join('\n');
}

export function getCofmState(): CofmScenarioState {
  return _cofmState;
}

export function updateCofmState(
  updater: Partial<CofmScenarioState> | ((prev: CofmScenarioState) => CofmScenarioState),
): void {
  _cofmState =
    typeof updater === 'function' ? updater(_cofmState) : { ..._cofmState, ...updater };
  emitCofmChange();
}

export function updateCofmEnv(patch: Partial<CofmEnvironmentConfig>): void {
  _cofmState = {
    ..._cofmState,
    env: { ..._cofmState.env, ...patch },
  };
  emitCofmChange();
}

export function selectCofmVectorPreset(presetId: string): void {
  const hit = COFM_VECTOR_PRESETS.find((p) => p.id === presetId);
  if (!hit) return;
  const targetActor = hit.recommendedThreatActor ?? _cofmState.threatActor;
  if (hit.recommendedThreatActor && hit.recommendedThreatActor !== getThreatActor()) {
    // Update active corridor first so threatActor subscription preserves explicit preset rows
    _cofmState = {
      ..._cofmState,
      threatActor: targetActor,
      ...(hit.buildRedForces ? { redForces: hit.buildRedForces() } : {}),
    };
    syncActiveCorridorSlot();
    try {
      setThreatActor(targetActor);
    } catch {
      // Safe fallback in headless test harnesses
    }
  }
  _cofmState = {
    ..._cofmState,
    threatActor: targetActor,
    selectedPresetId: hit.id,
    origin: hit.origin,
    objective: hit.objective,
    liveMapTransect: null,
    assessmentTitle: `Turn ${_cofmState.turnNumber} · ${hit.shortPill}`,
    ...(hit.buildBlueForces ? { blueForces: hit.buildBlueForces() } : {}),
    ...(hit.buildRedForces ? { redForces: hit.buildRedForces() } : {}),
    env: {
      ..._cofmState.env,
      mission: hit.recommendedMission,
      obstacles: hit.recommendedObstacles,
      obstacleDirectFireOverwatch: true,
      ...(hit.recommendedEnv || {}),
    },
  };
  emitCofmChange();
}

export function ingestLiveMapCofmTransect(
  raw: Omit<CofmSwathTransect, 'source'>,
  openModal = false,
): void {
  const transect: CofmSwathTransect = {
    ...raw,
    source: 'live_map_lidar',
  };
  const nextTitle = `Turn ${_cofmState.turnNumber} · ${transect.origin.label} → ${transect.objective.label}`;
  _cofmState = {
    ..._cofmState,
    selectedPresetId: null,
    origin: transect.origin,
    objective: transect.objective,
    liveMapTransect: transect,
    assessmentTitle: _cofmState.selectedPresetId ? nextTitle : _cofmState.assessmentTitle || nextTitle,
  };
  if (openModal) {
    _cofmModalOpen = true;
    _cofmActiveStep = 1;
  }
  emitCofmChange();
}

export interface OpenCofmOptions {
  step?: 1 | 2 | 3 | 4 | 'LOG';
  presetId?: string;
  origin?: CofmPoint;
  objective?: CofmPoint;
  redTemplateIds?: string[];
  title?: string;
}

export function openCofmWargame(opts?: OpenCofmOptions): void {
  if (opts?.presetId) {
    selectCofmVectorPreset(opts.presetId);
  }
  if (opts?.origin || opts?.objective) {
    _cofmState = {
      ..._cofmState,
      selectedPresetId: null,
      origin: opts.origin || _cofmState.origin,
      objective: opts.objective || _cofmState.objective,
      liveMapTransect: null,
      ...(opts.title ? { assessmentTitle: opts.title } : {}),
    };
  } else if (opts?.title) {
    _cofmState = { ..._cofmState, assessmentTitle: opts.title };
  }
  if (opts?.redTemplateIds && opts.redTemplateIds.length > 0) {
    _cofmState = {
      ..._cofmState,
      redForces: opts.redTemplateIds
        .filter((id) => Boolean(ALL_COFM_TEMPLATES[id]))
        .map((id) => createForceRow(id, 1, 100)),
    };
  }
  _cofmActiveStep = opts?.step ?? 1;
  _cofmModalOpen = true;
  emitCofmChange();
}

export function closeCofmWargame(): void {
  _cofmModalOpen = false;
  emitCofmChange();
}

export function setCofmActiveStep(step: 1 | 2 | 3 | 4 | 'LOG'): void {
  _cofmActiveStep = step;
  emitCofmChange();
}

export function applyTurnAttritionAndAdvance(): void {
  const ev = evaluateCofmScenario(_cofmState);

  const scaleSideRows = (
    rows: CofmForceRow[],
    side: 'BLUE' | 'RED',
    customOverridePct: number | null,
  ): CofmForceRow[] => {
    const domSurv = side === 'BLUE' ? ev.blueDomainSurvival : ev.redDomainSurvival;
    const casSurv = side === 'BLUE' ? (ev.blueCasSurvival ?? 1.0) : (ev.redCasSurvival ?? 1.0);
    return rows.map((r) => {
      const tpl = ALL_COFM_TEMPLATES[r.templateId];
      const proj = computeProjectedRowEndStrength(r, side, ev, customOverridePct);
      const nextPct = proj.endPct;
      let nextOverrides: Record<string, number> | undefined = undefined;
      if (r.subElementOverrides) {
        nextOverrides = {};
        for (const [k, v] of Object.entries(r.subElementOverrides)) {
          const se = tpl?.subElements.find((s) => s.id === k);
          const f = se?.isFixedWingCas
            ? casSurv
            : se && domSurv && customOverridePct === null
              ? domSurv[se.domain] ?? proj.rowSurvivalFactor
              : proj.rowSurvivalFactor;
          nextOverrides[k] = Math.max(0, Math.round(v * f));
        }
      }
      return {
        ...r,
        strengthPct: nextPct,
        subElementOverrides: nextOverrides,
      };
    });
  };

  const nextBlueForces = scaleSideRows(
    _cofmState.blueForces,
    'BLUE',
    _cofmState.blueCustomLossOverridePct,
  );
  const nextRedForces = scaleSideRows(
    _cofmState.redForces,
    'RED',
    _cofmState.redCustomLossOverridePct,
  );

  // Compute exact surviving launcher full-UBL capacity so remainingAfterTurn rounds carry over 1:1 (NO phantom Math.max(5,...) free ammo!)
  let fullAtgmCap = 0;
  let fullLusCap = 0;
  let fullMtrCap = 0;
  let fullArtyCap = 0;
  for (const r of nextBlueForces) {
    const tpl = ALL_COFM_TEMPLATES[r.templateId];
    if (!tpl) continue;
    for (const se of tpl.subElements) {
      if (!se.ammoCategory || !se.ublRoundsPerItem) continue;
      const survQty = getEffectiveSubElementQty(r, se);
      const cap = survQty * se.ublRoundsPerItem;
      if (se.ammoCategory === 'ATGM_MISSILE' || se.ammoCategory === 'TANK_MAIN_GUN') {
        fullAtgmCap += cap;
      } else if (se.ammoCategory === 'LOITERING_MUNITION') {
        fullLusCap += cap;
      } else if (se.ammoCategory === 'MORTAR_ROUND') {
        fullMtrCap += cap;
      } else if (se.ammoCategory === 'ARTILLERY_ROUND') {
        fullArtyCap += cap;
      }
    }
  }

  const nextPctFor = (cat: CofmAmmoCategory, fullCap: number, curPct: number): number => {
    const row = ev.ammoLedger.find((a) => a.id === cat);
    if (!row) return curPct;
    if (row.isPercentageOnly) return Math.max(0, Math.min(100, row.remainingAfterTurn));
    if (fullCap <= 0) return row.remainingAfterTurn > 0 ? 100 : 0;
    return Math.max(0, Math.min(100, Math.round((row.remainingAfterTurn / fullCap) * 100)));
  };

  const nextTurn = _cofmState.turnNumber + 1;
  const cleanBaseTitle = (_cofmState.assessmentTitle || '')
    .replace(/^Turn\s+\d+\s*·\s*/i, '')
    .trim();

  _cofmState = {
    ..._cofmState,
    turnNumber: nextTurn,
    assessmentTitle: `Turn ${nextTurn} · ${cleanBaseTitle || `${_cofmState.origin.label} → ${_cofmState.objective.label}`}`,
    blueForces: nextBlueForces,
    redForces: nextRedForces,
    blueCustomLossOverridePct: null,
    redCustomLossOverridePct: null,
    classVCarryover: {
      atgmPct: nextPctFor('ATGM_MISSILE', fullAtgmCap, _cofmState.classVCarryover.atgmPct),
      loiteringPct: nextPctFor('LOITERING_MUNITION', fullLusCap, _cofmState.classVCarryover.loiteringPct),
      mortarPct: nextPctFor('MORTAR_ROUND', fullMtrCap, _cofmState.classVCarryover.mortarPct),
      artilleryPct: nextPctFor('ARTILLERY_ROUND', fullArtyCap, _cofmState.classVCarryover.artilleryPct),
      smallArmsPct: nextPctFor('SMALL_ARMS', 100, _cofmState.classVCarryover.smallArmsPct),
    },
  };
  emitCofmChange();
}

export function resupplyBlueClassV(restoreToPct = 100): void {
  const cap = Math.max(25, Math.min(100, restoreToPct));
  _cofmState = {
    ..._cofmState,
    classVCarryover: {
      atgmPct: Math.max(_cofmState.classVCarryover.atgmPct, cap),
      loiteringPct: Math.max(_cofmState.classVCarryover.loiteringPct, cap),
      mortarPct: Math.max(_cofmState.classVCarryover.mortarPct, cap),
      artilleryPct: Math.max(_cofmState.classVCarryover.artilleryPct, cap),
      smallArmsPct: Math.max(_cofmState.classVCarryover.smallArmsPct, cap),
    },
  };
  emitCofmChange();
}

export function resetCofmToTurnOne(): void {
  _cofmState = buildDefaultCofmState(getThreatActor());
  emitCofmChange();
}

// --- PERSISTENT SAVED WARGAME LOG (OFFLINE LOCALSTORAGE / EXPO FILE-SYSTEM) ---

export interface SavedCofmLogEntry {
  id: string;
  title: string;
  savedAtIso: string;
  turnNumber: number;
  threatActor: ThreatActorId;
  vectorSummary: string;
  forceSummary: string;
  blueFinalFe: number;
  redFinalFe: number;
  ratioDisplay: string;
  verdict: 'FAVORABLE' | 'MARGINAL RISK' | 'UNFAVORABLE';
  durationRangeLabel: string;
  blueEndStrengthPct: number;
  redEndStrengthPct: number;
  classVStatus: 'GREEN' | 'AMBER' | 'BLACK';
  mdmpReadout: string;
  snapshot: CofmScenarioState;
}

const SAVED_LOG_STORAGE_KEY = 's2_cofm_saved_log_v1';
const SAVED_LOG_NATIVE_FILENAME = 's2_cofm_saved_log_v1.json';

let _savedLog: SavedCofmLogEntry[] = [];
let _savedLogLoaded = false;

function persistSavedLogToDisk(entries: SavedCofmLogEntry[]): void {
  const json = JSON.stringify(entries);
  if (Platform.OS === 'web') {
    try {
      if (typeof window !== 'undefined' && window.localStorage) {
        window.localStorage.setItem(SAVED_LOG_STORAGE_KEY, json);
      }
    } catch {
      // Ignore restricted web storage errors
    }
    return;
  }
  try {
    const f = new File(Paths.document, SAVED_LOG_NATIVE_FILENAME) as any;
    if (typeof f.write === 'function') {
      f.write(json);
    }
  } catch {
    // Ignore native FS write errors
  }
}

function hydrateSavedLogIfNeeded(): void {
  if (_savedLogLoaded) return;
  _savedLogLoaded = true;
  if (Platform.OS === 'web') {
    try {
      if (typeof window !== 'undefined' && window.localStorage) {
        const raw = window.localStorage.getItem(SAVED_LOG_STORAGE_KEY);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed)) _savedLog = parsed;
        }
      }
    } catch {
      // Ignore parse errors
    }
    return;
  }
  try {
    const f = new File(Paths.document, SAVED_LOG_NATIVE_FILENAME) as any;
    if (f.exists && typeof f.text === 'function') {
      Promise.resolve(f.text())
        .then((txt: string) => {
          if (txt) {
            const parsed = JSON.parse(txt);
            if (Array.isArray(parsed)) {
              _savedLog = parsed;
              emitCofmChange();
            }
          }
        })
        .catch(() => {});
    }
  } catch {
    // Ignore native FS errors
  }
}

export function getSavedCofmLog(): SavedCofmLogEntry[] {
  hydrateSavedLogIfNeeded();
  return _savedLog;
}

export function saveCurrentCofmAssessment(customTitle?: string): SavedCofmLogEntry {
  hydrateSavedLogIfNeeded();
  const ev = evaluateCofmScenario(_cofmState);
  const title =
    (customTitle ?? _cofmState.assessmentTitle)?.trim() ||
    `Turn ${_cofmState.turnNumber} · ${ev.transect.origin.label} → ${ev.transect.objective.label}`;

  const blueUnits = _cofmState.blueForces
    .map((r) => `${r.count > 1 ? `${r.count}×` : ''}${r.customTitle || ALL_COFM_TEMPLATES[r.templateId]?.shortName || r.templateId}`)
    .join(' + ');
  const redUnits = _cofmState.redForces
    .map((r) => `${r.count > 1 ? `${r.count}×` : ''}${r.customTitle || ALL_COFM_TEMPLATES[r.templateId]?.shortName || r.templateId}`)
    .join(' + ');

  const entry: SavedCofmLogEntry = {
    id: `cofm_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
    title,
    savedAtIso: new Date().toISOString(),
    turnNumber: _cofmState.turnNumber,
    threatActor: _cofmState.threatActor,
    vectorSummary: `${ev.transect.origin.label} → ${ev.transect.objective.label} (${ev.transect.distKm} km · ΔZ ${ev.transect.deltaElevM >= 0 ? '+' : ''}${ev.transect.deltaElevM}m · Crag ${ev.transect.cragPct18}%)`,
    forceSummary: `BLUE [${blueUnits}] vs RED [${redUnits}]`,
    blueFinalFe: ev.blueFinalFe,
    redFinalFe: ev.redFinalFe,
    ratioDisplay: ev.ratioDisplay,
    verdict: ev.verdict,
    durationRangeLabel: ev.durationRangeLabel,
    blueEndStrengthPct: ev.blueEndStrengthPct,
    redEndStrengthPct: ev.redEndStrengthPct,
    classVStatus: ev.overallClassVStatus,
    mdmpReadout: ev.s3MdmpReadout,
    snapshot: JSON.parse(JSON.stringify(_cofmState)),
  };

  _savedLog = [entry, ..._savedLog].slice(0, 50);
  persistSavedLogToDisk(_savedLog);
  emitCofmChange();
  return entry;
}

export function loadSavedCofmEntry(entryId: string): boolean {
  hydrateSavedLogIfNeeded();
  const hit = _savedLog.find((e) => e.id === entryId);
  if (!hit) return false;
  _cofmState = JSON.parse(JSON.stringify(hit.snapshot));
  _cofmActiveStep = 4;
  emitCofmChange();
  return true;
}

export function deleteSavedCofmEntry(entryId: string): void {
  hydrateSavedLogIfNeeded();
  _savedLog = _savedLog.filter((e) => e.id !== entryId);
  persistSavedLogToDisk(_savedLog);
  emitCofmChange();
}

export function clearAllSavedCofmEntries(): void {
  _savedLogLoaded = true;
  _savedLog = [];
  persistSavedLogToDisk(_savedLog);
  emitCofmChange();
}

export function exportFullChronologicalCofmLogText(): string {
  hydrateSavedLogIfNeeded();
  if (_savedLog.length === 0) return 'No saved COFM wargame assessments in log.';
  const chronological = [..._savedLog].reverse();
  return chronological
    .map(
      (e, idx) =>
        `==================== LOG ENTRY #${idx + 1} (${e.savedAtIso.replace('T', ' ').slice(0, 19)}Z) ====================\n${e.mdmpReadout}`,
    )
    .join('\n\n');
}

interface CofmStoreSnapshot {
  modalOpen: boolean;
  activeStep: 1 | 2 | 3 | 4 | 'LOG';
  activeCorridorIndex: CofmCorridorSlotId;
  corridorSlots: readonly [CofmScenarioState, CofmScenarioState, CofmScenarioState];
  state: CofmScenarioState;
  savedLog: SavedCofmLogEntry[];
}

function buildCofmStoreSnapshot(): CofmStoreSnapshot {
  hydrateSavedLogIfNeeded();
  syncActiveCorridorSlot();
  return {
    modalOpen: _cofmModalOpen,
    activeStep: _cofmActiveStep,
    activeCorridorIndex: _activeCorridorIdx,
    corridorSlots: _corridorSlots,
    state: _cofmState,
    savedLog: _savedLog,
  };
}

export function useCofmStore(): CofmStoreSnapshot {
  const [snap, setSnap] = useState<CofmStoreSnapshot>(buildCofmStoreSnapshot);
  useEffect(() => {
    setSnap(buildCofmStoreSnapshot());
    const fn = () => setSnap(buildCofmStoreSnapshot());
    _cofmListeners.add(fn);
    return () => {
      _cofmListeners.delete(fn);
    };
  }, []);
  return snap;
}
