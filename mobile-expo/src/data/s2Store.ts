import { Platform } from 'react-native';
import { useEffect, useState } from 'react';

import {
  clearActivePackFromIndexedDb,
  decodeS2NtcBytesToText,
  encodeTextToS2NtcGzipBytes,
  loadActivePackFromIndexedDb,
  S2NTC_IDB_ACTIVE_KEY,
  S2NTC_IOA_BUILTIN_VERSION,
  S2NTC_IOA_FORMAT,
  savePackToIndexedDb,
  validateAndNormalizeS2NtcPack,
  type S2IoaActiveMeta,
  type S2NtcIoaPackPayload,
} from './s2Ioa';
import {
  aliasSerialForThreatActor,
  aliasTextForThreatActor,
  mapNaiDepthZoneForActor,
  OLVANA_OPAA_PACK,
  type DoctempZoneSegment,
  type DoctempZoneTone,
  type OpaaAft10DefiladePocket,
  type OpaaCabVariantId,
  type OpaaCabVariantPhysics,
  type OpaaDispersedPaaPlaybook,
  type OpaaSandboxPhysicsConfig,
  type OpaaWargameEngineConfig,
  type ThreatActorId,
} from './olvanaOpaaThreatPack';
import rawCatalog from './s2OfflineCatalog.json';

export {
  aliasSerialForThreatActor,
  aliasTextForThreatActor,
  mapNaiDepthZoneForActor,
  OLVANA_OPAA_PACK,
} from './olvanaOpaaThreatPack';
export type {
  DoctempZoneSegment,
  DoctempZoneTone,
  OpaaAft10DefiladePocket,
  OpaaCabVariantId,
  OpaaCabVariantPhysics,
  OpaaDispersedPaaPlaybook,
  OpaaSandboxPhysicsConfig,
  OpaaWargameEngineConfig,
  ThreatActorId,
} from './olvanaOpaaThreatPack';

export interface LocalXsec {
  half_m: number;
  left_crest_m: number;
  right_crest_m: number;
  pts: [number, number][];
}

export interface PassRecord {
  id: string;
  name: string;
  short_name?: string;
  sector: string;
  mgrs_8: string;
  true_saddle_xy: [number, number];
  dem_source: string;
  saddle_elev_m: number;
  flank_crest_elev_m?: [number, number];
  relief_incision_m?: number;
  corridor_azimuth_deg: number;
  throat_width_18deg_m: number;
  throat_width_25deg_m: number;
  floor_slope_p50_deg: number;
  approach_slope_p90_deg: number;
  mobility_class: string;
  should_be_active_defile_gate?: boolean;
  tactical_assessment: string;
  axes_within_500m?: string[];
  linked_kt_id?: string;
  xsec_local?: LocalXsec;
}

export interface KeyTerrainTarget {
  label: string;
  xy: [number, number];
  dist_km: number;
  bearing_deg: number;
  los_clear: boolean;
}

export interface KeyTerrainRecord {
  kt_id: string;
  name: string;
  short_name?: string;
  archetype?: string;
  mgrs: string;
  x: number;
  y: number;
  elev_m: number;
  decisive?: boolean | number;
  dem_source?: string;
  prominence_2km_m?: number;
  basin_floor_m?: number;
  overwatch_az_deg?: number;
  overwatch_label?: string;
  vis_2500m_pct?: number;
  vis_3750m_pct?: number;
  linked_pass_id?: string | null;
  shoulders_xy?: [number, number, number][] | null;
  footprint_xy?: [number, number][] | null;
  controlled_targets?: KeyTerrainTarget[];
  viewshed_36?: [number, number, number, number, number][];
  dominant_transect?: [number, number, number][];
  description: string;
  blue_81st_play?: string;
  red_opfor_use?: string;
  tier?: 'DECISIVE' | 'KEY' | 'CONDITIONAL';
  tier_label?: string;
  score_100?: number;
  crag_18_34_pct?: number;
  subscores?: {
    corridor_lock_25: number;
    lidar_obs_fires_25: number;
    isv_asymmetric_20: number;
    c2_ew_sustainment_15: number;
    multi_coa_15: number;
  };
  coa_tiers?: {
    ECOA1: 'DECISIVE' | 'KEY' | 'SUPPORTING';
    ECOA2: 'DECISIVE' | 'KEY' | 'SUPPORTING';
    ECOA3: 'DECISIVE' | 'KEY' | 'SUPPORTING';
  };
  bypass_test?: string;
  why_classification?: string;
  loss_consequence?: string;
  op_kind?: 'NAMED_OP' | 'HILL_OP' | 'COP';
  source_map?: string;
}

export interface IcScenarioPlay {
  scenario: string;
  enemy_action: string;
  ic_planner_use: string;
}

export interface IcLikelyAsset {
  system: string;
  role: string;
  signature: string;
}

export interface IcCollectorMix {
  cueing: string;
  primary: string;
  redundant: string;
  survival_rule: string;
}

export interface IcBattleTimelineStep {
  phase: string;
  window: string;
  enemy_picture: string;
  ic_task: string;
}

export interface IcPlannerDossier {
  archetype: string;
  archetype_badge: string;
  depth_zone: string;
  defense_play: IcScenarioPlay;
  offense_play: IcScenarioPlay;
  likely_assets: IcLikelyAsset[];
  collector_mix: IcCollectorMix;
  battle_timeline: IcBattleTimelineStep[];
}

export interface QuadrantNaiRecord {
  nai_id: number;
  nai_code: string;
  quadrant: string;
  quad_label: string;
  name: string;
  mgrs_full: string;
  cx: number;
  cy: number;
  xmin: number;
  ymin: number;
  xmax: number;
  ymax: number;
  elev_range: string;
  ltiov: string;
  pir_ref: string;
  short_indicator: string;
  terrain_los: string;
  call_hpt: string;
  nearest_kt_id?: string | null;
  nearest_mc_id?: string | null;
  ic_dossier?: IcPlannerDossier;
}

export interface VehicleRecord {
  id: string;
  name: string;
  short_name: string;
  faction: string;
  role_group: string;
  role_badge: string;
  traction: string;
  vismod_surrogate: string;
  primary_weapon: string;
  max_road_speed_kmh?: number;
  max_offroad_speed_kmh?: number;
  max_slope_deg?: number;
  turn_r_m?: number;
  crew_count?: number;
  dismount_count?: number;
  dwell_limber_s?: number;
  atgm_range_m?: number;
  df_eff_range_m?: number;
  if_max_range_m?: number;
  ada_range_m?: number;
  ew_range_m?: number;
  sensor_range_m?: number;
  armor_class: string;
  vulnerability: string;
  combat_power_per_btg: string;
  capability_detail?: string;
  effects_detail?: string;
  mission?: string;
  image_uri?: string | null;
  standoff: {
    threat_m: number;
    badge: string;
    tone: string;
    advice: string;
  };
  serial_refs?: { id: string; short: string }[];
}

export interface SerialRecord {
  id: string;
  name: string;
  short?: string;
  bn_id: string;
  bn_name: string;
  btg_id: string;
  btg_name: string;
  echelon: string;
  role: string;
  veh_count: number;
  dismount_squad_count?: number;
  veh_types_note: string;
  standard_len_km: number;
  dispersed_len_km: number;
  pass_time_std_min: number;
  optics_label: string;
  smoke_type: string;
  platoon_count: number;
  bound_leg_m: number;
  pir_cue: string;
}

export interface OrbatUnitRecord {
  id: string;
  parent_id?: string | null;
  name: string;
  short: string;
  faction: string;
  echelon: string;
  wff: string;
  cmd_rel: string;
  auth_pct: number;
  bda_pct: number;
  notes?: string;
  equipment?: { vehicle_id: string; short_name: string; qty_cur: number; qty_auth: number; role_note?: string }[];
}

export interface DoctempRecord {
  doctemp_id: string;
  name: string;
  category: string;
  echelon_id: string;
  source_ref: string;
  total_frontage_min_km: number;
  total_frontage_max_km: number;
  total_depth_min_km: number;
  total_depth_max_km: number;
  bn_to_obstacle_min_km?: number;
  bn_to_obstacle_max_km?: number;
  bz_to_sz_min_km?: number;
  bz_to_sz_max_km?: number;
  feba_to_btg_recon_max_km?: number;
  btg_recon_to_dtg_recon_max_km?: number;
  summary: string;
  zones?: DoctempZoneSegment[];
  spacing_rules?: Array<{
    from_element: string;
    to_element: string;
    min_km?: number;
    max_km?: number;
    citation?: string;
    notes?: string;
  }>;
}

export interface MapActivePhysicsSummary {
  actor: ThreatActorId | string;
  variant: string;
  slopeCapDeg: number;
  faRangeKm: number;
  faDwellSec: number;
  breachDelayMin: number;
  ewRadiusKm: number;
  ewActive: boolean;
  ewKillDrag: number;
}

export interface MapTelemetryPayload {
  currentT: number;
  playing: boolean;
  speed: number;
  clockText: string;
  scenarioSummary: string;
  zoomText: string;
  geodeticText: string;
  caliperText: string;
  followLabel: string;
  storyBeat: {
    beatPill: string;
    title: string;
    narrative: string;
    pointers: { idx: number; label: string }[];
  };
  activeVehCount: number;
  fps: number;
  activePhysicsSummary?: MapActivePhysicsSummary | null;
}

export interface IsvDeltaRecord {
  delta_id: string;
  aa_id: string;
  call_id: string;
  confidence: string;
  legacy_assumption: string;
  isv_mbct_reality: string;
  day1_unadapted_opportunity: string;
  enemy_vote_adaptation: string;
  weight_day1: number;
  weight_adapted: number;
}

export interface CallLessonRecord {
  call_id: string;
  title: string;
  domain: string;
  citation: string;
  doctemp_id: string;
  ntc_frequency_weight: number;
  summary: string;
}

export const S2_CATALOG = rawCatalog as unknown as {
  meta: {
    version: string;
    title: string;
    passCount: number;
    ktCount?: number;
    opCount?: number;
    msrCount?: number;
    naiCount: number;
    vehicleCount: number;
    orbatCount: number;
  };
  bookmarks: { id: string; label?: string; short_label?: string }[];
  passes: PassRecord[];
  keyTerrain: KeyTerrainRecord[];
  officialOps: KeyTerrainRecord[];
  doors: any[];
  bowls: any[];
  msrs: any[];
  quadrantNais: QuadrantNaiRecord[];
  redPaas: any[];
  redEnais: any[];
  vehicles: VehicleRecord[];
  forceProfiles: any[];
  serials: SerialRecord[];
  orbatUnits: OrbatUnitRecord[];
  doctemps: DoctempRecord[];
  callLessons: CallLessonRecord[];
  isvDeltas: IsvDeltaRecord[];
};

// Cross-Tab Map <-> Study Deep-Link Queue
export type MapCommand =
  | { type: 'SELECT_PASS'; passId: string; zoom?: number; hideSheet?: boolean }
  | { type: 'SELECT_KT'; ktId: string; zoom?: number }
  | { type: 'JUMP_VIGNETTE'; ktId: string; coa: string; minute: number; zoom?: number }
  | { type: 'DROP_FASCAM'; passId: string }
  | { type: 'DROP_OP'; x: number; y: number; label?: string; zoom?: number }
  | {
      type: 'FLY_WORLD';
      x: number;
      y: number;
      zoom?: number;
      enableNais?: boolean;
      enableDoors?: boolean;
      enableRedPaas?: boolean;
      spotrepMgrs?: string;
      enable3d?: boolean;
      camDistM?: number;
      pitchDeg?: number;
      highlightNaiCode?: string;
      highlightRouteKey?: string;
      naiQuadFilter?: string;
    }
  | {
      type: 'SET_NAI_QUAD_FILTER';
      quad: string;
      fitBounds?: boolean;
      enable3d?: boolean;
      camDistM?: number;
      pitchDeg?: number;
    }
  | { type: 'SELECT_NAI'; naiCode: string | null; zoomTarget?: boolean; zoom?: number }
  | { type: 'SELECT_SERIAL'; serialId: string }
  | { type: 'SET_CORRIDOR'; corridor: string }
  | { type: 'SET_VARIANT'; variant: string }
  | { type: 'SET_THREAT_ACTOR'; actor: ThreatActorId }
  | {
      type: 'SET_COFM_SWATH';
      origin: { x: number; y: number; mgrs?: string; label?: string } | null;
      objective: { x: number; y: number; mgrs?: string; label?: string } | null;
      frontageM?: number;
      echelonLabel?: string;
      flyTo?: boolean;
      activatePicker?: boolean;
    }
  | { type: 'CLEAR_COFM_SWATH' };

let _pendingMapCmd: MapCommand | null = null;
const _mapCmdListeners = new Set<(cmd: MapCommand) => void>();

export function dispatchMapCommand(cmd: MapCommand) {
  _pendingMapCmd = cmd;
  _mapCmdListeners.forEach((fn) => fn(cmd));
}

export function consumePendingMapCommand(): MapCommand | null {
  const c = _pendingMapCmd;
  _pendingMapCmd = null;
  return c;
}

export function subscribeMapCommands(fn: (cmd: MapCommand) => void): () => void {
  _mapCmdListeners.add(fn);
  return () => {
    _mapCmdListeners.delete(fn);
  };
}

// Reactive ODIN DATE-World Opposing Force Threat Actor Store & Gate Bus
const THREAT_ACTOR_STORAGE_KEY = 's2_threat_actor';

function readInitialThreatActor(): ThreatActorId {
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      const saved = window.localStorage.getItem(THREAT_ACTOR_STORAGE_KEY);
      if (saved === 'OLVANA' || saved === 'DONOVIA') {
        return saved;
      }
    }
  } catch {
    // Ignore storage access errors in restricted/native runtimes
  }
  return 'DONOVIA';
}

let _threatActor: ThreatActorId = readInitialThreatActor();
const _threatActorListeners = new Set<(actor: ThreatActorId) => void>();
const _threatGateListeners = new Set<() => void>();

export function getThreatActor(): ThreatActorId {
  return _threatActor;
}

export function setThreatActor(actor: ThreatActorId): void {
  const next: ThreatActorId = actor === 'OLVANA' ? 'OLVANA' : 'DONOVIA';
  _threatActor = next;
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      window.localStorage.setItem(THREAT_ACTOR_STORAGE_KEY, next);
    }
  } catch {
    // Ignore storage access errors
  }
  _threatActorListeners.forEach((fn) => fn(next));
  dispatchMapCommand({ type: 'SET_THREAT_ACTOR', actor: next });
}

export function subscribeThreatActor(fn: (actor: ThreatActorId) => void): () => void {
  _threatActorListeners.add(fn);
  return () => {
    _threatActorListeners.delete(fn);
  };
}

export function useThreatActor(): ThreatActorId {
  const [actor, setActorState] = useState<ThreatActorId>(getThreatActor);
  useEffect(() => {
    setActorState(getThreatActor());
    return subscribeThreatActor(setActorState);
  }, []);
  return actor;
}

export function openThreatActorGate(): void {
  _threatGateListeners.forEach((fn) => fn());
}

export function subscribeThreatActorGate(fn: () => void): () => void {
  _threatGateListeners.add(fn);
  return () => {
    _threatGateListeners.delete(fn);
  };
}

const DONOVIA_VARIANT_LABELS: Record<
  'MECH_APC_21' | 'MECH_IFV_111' | 'MTZD_12' | 'TANK_24',
  { title: string; sub: string; shortPill: string }
> = {
  MECH_APC_21: { title: '21st APC BTG', sub: 'BTR-82A · ≤18°', shortPill: '21st APC' },
  MECH_IFV_111: { title: '111th IFV BTG', sub: 'BMP-3M · ≤25°', shortPill: '111th IFV' },
  MTZD_12: { title: '12th MTZD BTG', sub: 'MSR ≤8° · Crag', shortPill: '12th MTZD' },
  TANK_24: { title: '24th Tank BTG', sub: 'T-90M · Armor', shortPill: '24th Tank' },
};

export interface ActiveThreatCatalog {
  actor: ThreatActorId;
  actorLabel: string;
  actorFullTitle: string;
  regionBadge: string;
  defaultVehicleId: string;
  variantLabels: Record<
    'MECH_APC_21' | 'MECH_IFV_111' | 'MTZD_12' | 'TANK_24',
    { title: string; sub: string; shortPill: string }
  >;
  vehicles: VehicleRecord[];
  forceProfiles: any[];
  serials: SerialRecord[];
  orbatUnits: OrbatUnitRecord[];
  doctemps: DoctempRecord[];
  isvDeltas: IsvDeltaRecord[];
  callLessons: CallLessonRecord[];
  wargameEngine: OpaaWargameEngineConfig | null;
}

let _cachedOlvanaSerials: SerialRecord[] | null = null;

export function getOpaaWargameEngine(
  actor: ThreatActorId = getThreatActor(),
): OpaaWargameEngineConfig | null {
  return actor === 'OLVANA' ? OLVANA_OPAA_PACK.wargameEngine : null;
}

export interface ResolvedWargamePhysicsHud {
  actor: ThreatActorId;
  variant: OpaaCabVariantId;
  shortPill: string;
  variantTitle: string;
  platformMix: string;
  slopeCapDeg: number;
  faRangeKm: number;
  faDwellSec: number;
  breachDelayMin: number;
  ewRadiusKm: number;
  ewActive: boolean;
  ewKillDrag: number;
  climbLabel: string;
  firesLabel: string;
  ewLabel: string;
  breachLabel: string;
  c2DragLabel: string;
  adaLabel: string;
  tacticalNote: string;
}

const DONOVIA_BASELINE_VARIANT_PHYSICS: Record<
  OpaaCabVariantId,
  {
    slopeCapDeg: number;
    faRangeKm: number;
    faDwellSec: number;
    ewSupported: boolean;
    platformMix: string;
    faSystemShort: string;
    tacticalNote: string;
  }
> = {
  MECH_APC_21: {
    slopeCapDeg: 18,
    faRangeKm: 24.7,
    faDwellSec: 90,
    ewSupported: true,
    platformMix: 'BTR-82A 8×8 + T-90A + 2S19M1',
    faSystemShort: '2S19M1 Scoot',
    tacticalNote: 'Wheeled BTR-82A BTG restricted to ≤18° pass floors; 24.7 km 2S19M1 (90s scoot) & 14 km Leer-3 EW.',
  },
  MECH_IFV_111: {
    slopeCapDeg: 25,
    faRangeKm: 24.7,
    faDwellSec: 90,
    ewSupported: true,
    platformMix: 'BMP-3M + T-90M (Arena/Shtora) + 2S19M1',
    faSystemShort: '2S19M1 Scoot',
    tacticalNote: 'Tracked BMP-3M + T-90M BTG climbing ≤25° benches; 24.7 km 2S19M1 (90s scoot) & 14 km Leer-3 EW.',
  },
  MTZD_12: {
    slopeCapDeg: 18,
    faRangeKm: 24.7,
    faDwellSec: 210,
    ewSupported: false,
    platformMix: 'KamAZ/Ural Trucks + Towed 2A65 152mm',
    faSystemShort: 'Towed 2A65',
    tacticalNote: 'Motorized truck BTG tethered to ≤18° MSRs with 210s towed 2A65 152mm displacement and no organic 21st EW.',
  },
  TANK_24: {
    slopeCapDeg: 22,
    faRangeKm: 24.7,
    faDwellSec: 90,
    ewSupported: true,
    platformMix: 'Heavy T-90M Wedge + BMP-3M + 2S19M1',
    faSystemShort: '2S19M1 Scoot',
    tacticalNote: '2nd-Echelon T-90M shock BTG (≤22° armor envelope) backed by 24.7 km 2S19M1 (90s scoot) & 14 km Leer-3 EW.',
  },
};

export function resolveActiveWargamePhysics(
  actor: ThreatActorId = getThreatActor(),
  variantId: string = 'MECH_APC_21',
  liveSummary?: MapActivePhysicsSummary | null,
  killEw = false,
): ResolvedWargamePhysicsHud {
  const vKey: OpaaCabVariantId =
    variantId === 'MECH_IFV_111' || variantId === 'MTZD_12' || variantId === 'TANK_24'
      ? variantId
      : 'MECH_APC_21';
  const liveMatches =
    Boolean(liveSummary) &&
    String(liveSummary?.actor || '').toUpperCase() === actor &&
    liveSummary?.variant === vKey;

  if (actor === 'OLVANA') {
    const we = OLVANA_OPAA_PACK.wargameEngine;
    const cab = we.cabVariants[vKey] || we.cabVariants.MECH_APC_21;
    const sb = we.sandboxPhysics;
    const ewBub = we.ewAdaBubbles.EW_21_LEER3;
    const vLbl = OLVANA_OPAA_PACK.variantLabels[vKey] || OLVANA_OPAA_PACK.variantLabels.MECH_APC_21;
    const slopeCapDeg = liveMatches ? liveSummary!.slopeCapDeg : cab.slope_cap_deg;
    const faRangeKm = liveMatches
      ? liveSummary!.faRangeKm
      : Number((cab.db_if_range_m / 1000).toFixed(1));
    const faDwellSec = liveMatches ? liveSummary!.faDwellSec : cab.fa_dwell_sec;
    const breachDelayMin = liveMatches ? liveSummary!.breachDelayMin : sb.breach_delay_min;
    const ewRadiusKm = liveMatches
      ? liveSummary!.ewRadiusKm
      : Number(((ewBub?.radius_m || 18000) / 1000).toFixed(1));
    const ewActive = killEw
      ? false
      : liveMatches
        ? liveSummary!.ewActive
        : Boolean(cab.ew_active);
    const ewKillDrag = liveMatches ? liveSummary!.ewKillDrag : sb.ew_kill_c2_drag_factor;
    const lagAlive = Math.round(sb.cmbs_c2_p_share.red_c2_delay_ew_alive_min);
    const lagKilled = Math.round(sb.cmbs_c2_p_share.red_c2_delay_ew_killed_min);

    return {
      actor,
      variant: vKey,
      shortPill: vLbl.shortPill,
      variantTitle: cab.short_label || vLbl.title,
      platformMix: cab.platform_mix,
      slopeCapDeg,
      faRangeKm,
      faDwellSec,
      breachDelayMin,
      ewRadiusKm,
      ewActive,
      ewKillDrag,
      climbLabel: `≤${slopeCapDeg}° ${vKey === 'MTZD_12' ? 'Crag Climb' : vKey === 'MECH_APC_21' ? '8×8 Wheeled' : 'Tracked Climb'}`,
      firesLabel: `${faRangeKm} km / ${faDwellSec}s ${vKey === 'TANK_24' ? 'PHL-16 & PLZ-05' : 'PCL-181 Scoot'}`,
      ewLabel: ewActive
        ? `${ewRadiusKm} km CSZ-181 INEW ON`
        : `CSZ-181 INEW SEVERED (0%→100% ATAK)`,
      breachLabel: `${breachDelayMin} min GSL-130 Breach`,
      c2DragLabel: `${ewKillDrag.toFixed(2)}× (${lagAlive}→${lagKilled}m) ICP/INEW Cliff`,
      adaLabel: '15 km HQ-17A / 6 km PGZ-09 / 40 km HQ-16FE',
      tacticalNote: cab.tactical_note,
    };
  }

  const base = DONOVIA_BASELINE_VARIANT_PHYSICS[vKey];
  const vLbl = DONOVIA_VARIANT_LABELS[vKey];
  const slopeCapDeg = liveMatches ? liveSummary!.slopeCapDeg : base.slopeCapDeg;
  const faRangeKm = liveMatches ? liveSummary!.faRangeKm : base.faRangeKm;
  const faDwellSec = liveMatches ? liveSummary!.faDwellSec : base.faDwellSec;
  const breachDelayMin = liveMatches ? liveSummary!.breachDelayMin : 40;
  const ewRadiusKm = liveMatches ? liveSummary!.ewRadiusKm : 14;
  const ewActive = !base.ewSupported || killEw
    ? false
    : liveMatches
      ? liveSummary!.ewActive
      : true;
  const ewKillDrag = liveMatches ? liveSummary!.ewKillDrag : 0.86;

  return {
    actor,
    variant: vKey,
    shortPill: vLbl.shortPill,
    variantTitle: vLbl.title,
    platformMix: base.platformMix,
    slopeCapDeg,
    faRangeKm,
    faDwellSec,
    breachDelayMin,
    ewRadiusKm,
    ewActive,
    ewKillDrag,
    climbLabel: `≤${slopeCapDeg}° ${vKey === 'MTZD_12' ? 'Wheeled / Towed' : 'Vehicle Climb'}`,
    firesLabel: `${faRangeKm} km / ${faDwellSec}s ${base.faSystemShort}`,
    ewLabel: !base.ewSupported
      ? 'No Organic 21st EW (OFF)'
      : ewActive
        ? `${ewRadiusKm} km Leer-3 EW ON`
        : '21st Leer-3 EW KILLED',
    breachLabel: `${breachDelayMin} min BAT-2 / IMR Breach`,
    c2DragLabel: `${ewKillDrag.toFixed(2)}× EW-Kill C2 Drag`,
    adaLabel: '15 km SA-22 / 40 km SA-17',
    tacticalNote: base.tacticalNote,
  };
}

export function getActiveThreatCatalog(
  actor: ThreatActorId = getThreatActor(),
): ActiveThreatCatalog {
  if (actor === 'OLVANA' && !_cachedOlvanaSerials) {
    _cachedOlvanaSerials = S2_CATALOG.serials.map((s) => aliasSerialForThreatActor(s, 'OLVANA'));
  }
  return {
    actor,
    actorLabel: actor === 'OLVANA' ? 'OLVANA · OPAA' : 'DONOVIA · DGF',
    actorFullTitle:
      actor === 'OLVANA' ? OLVANA_OPAA_PACK.name : 'DONOVIA — DGF BATTALION TACTICAL GROUPS',
    regionBadge: actor === 'OLVANA' ? OLVANA_OPAA_PACK.regionBadge : 'ODIN DATE · EURASIA',
    defaultVehicleId: actor === 'OLVANA' ? OLVANA_OPAA_PACK.defaultVehicleId : 'BMP_3M',
    variantLabels: actor === 'OLVANA' ? OLVANA_OPAA_PACK.variantLabels : DONOVIA_VARIANT_LABELS,
    vehicles: actor === 'OLVANA' ? OLVANA_OPAA_PACK.vehicles : S2_CATALOG.vehicles,
    forceProfiles: actor === 'OLVANA' ? OLVANA_OPAA_PACK.forceProfiles : S2_CATALOG.forceProfiles,
    serials: actor === 'OLVANA' ? _cachedOlvanaSerials! : S2_CATALOG.serials,
    orbatUnits: actor === 'OLVANA' ? OLVANA_OPAA_PACK.orbatUnits : S2_CATALOG.orbatUnits,
    doctemps: actor === 'OLVANA' ? OLVANA_OPAA_PACK.doctemps : S2_CATALOG.doctemps,
    isvDeltas: actor === 'OLVANA' ? OLVANA_OPAA_PACK.isvDeltas : S2_CATALOG.isvDeltas,
    callLessons: actor === 'OLVANA' ? OLVANA_OPAA_PACK.callLessons : S2_CATALOG.callLessons,
    wargameEngine: actor === 'OLVANA' ? OLVANA_OPAA_PACK.wargameEngine : null,
  };
}

// Shared Study Selection Focus (for Map Sheet -> Study Deep-Link)
export const studyFocusState: {
  passId: string | null;
  ktId: string | null;
  opId: string | null;
  naiCode: string | null;
  naiItemKey: string | null;
  vehicleId: string | null;
  serialId: string | null;
  quizDomain: 'terrain' | 'nais' | 'vehicles' | 'units' | null;
} = {
  passId: null,
  ktId: null,
  opId: null,
  naiCode: null,
  naiItemKey: null,
  vehicleId: null,
  serialId: null,
  quizDomain: null,
};

// Shared Mastery Quiz Score & Question Generator
let _quizCorrect = 0;
let _quizTotal = 0;
const _scoreListeners = new Set<() => void>();

export function getQuizScore() {
  return { correct: _quizCorrect, total: _quizTotal };
}

export function recordQuizAttempt(isCorrect: boolean) {
  _quizTotal += 1;
  if (isCorrect) _quizCorrect += 1;
  _scoreListeners.forEach((fn) => fn());
}

export function resetQuizScore() {
  _quizCorrect = 0;
  _quizTotal = 0;
  _scoreListeners.forEach((fn) => fn());
}

export function subscribeQuizScore(fn: () => void): () => void {
  _scoreListeners.add(fn);
  return () => {
    _scoreListeners.delete(fn);
  };
}

function pickDistractors<T>(pool: T[], correctVal: string, count: number, labelFn: (item: T) => string): string[] {
  const out: string[] = [];
  const seen = new Set([correctVal]);
  const shuffled = [...pool].sort(() => Math.random() - 0.5);
  for (let i = 0; i < shuffled.length && out.length < count; i++) {
    const v = labelFn(shuffled[i]);
    if (v && !seen.has(v)) {
      seen.add(v);
      out.push(v);
    }
  }
  return out;
}

export interface QuizQuestion {
  domain: string;
  prompt: string;
  imageUri?: string | null;
  options: string[];
  answer: string;
  explain: string;
  mapCmd?: MapCommand;
  studyLink?: {
    route: '/terrain' | '/nais' | '/intel';
    label: string;
    passId?: string;
    ktId?: string;
    naiCode?: string;
    vehicleId?: string;
  };
}

export function generateQuizQuestion(domain: 'terrain' | 'nais' | 'vehicles' | 'units' | 'mixed'): QuizQuestion {
  const dom =
    domain === 'mixed'
      ? (['terrain', 'nais', 'vehicles', 'units'] as const)[Math.floor(Math.random() * 4)]
      : domain;

  if (dom === 'terrain') {
    const p = S2_CATALOG.passes[Math.floor(Math.random() * S2_CATALOG.passes.length)];
    const w18 = Math.round(p.throat_width_18deg_m || 200);
    const correct = `${p.name} (${w18}m whl · ${Math.round(p.saddle_elev_m)}m)`;
    const opts = [
      correct,
      ...pickDistractors(S2_CATALOG.passes, correct, 3, (x) => `${x.name} (${Math.round(x.throat_width_18deg_m)}m whl · ${Math.round(x.saddle_elev_m)}m)`),
    ].sort(() => Math.random() - 0.5);
    return {
      domain: `TERRAIN & ${S2_CATALOG.passes.length}-PASS ATLAS`,
      prompt: `Which pass at ${p.mgrs_8} has a ${w18}m ≤18° wheeled throat (${p.mobility_class.replace(/_/g, ' ')}) — "${p.tactical_assessment.slice(0, 115)}..."?`,
      options: opts,
      answer: correct,
      explain: `${p.name} (${p.mgrs_8}, ${p.saddle_elev_m}m on ${p.dem_source}): ≤18° wheeled throat ${w18}m, ≤25° tracked width ${Math.round(p.throat_width_25deg_m)}m.`,
      mapCmd: { type: 'SELECT_PASS', passId: p.id, zoom: 20 },
      studyLink: { route: '/terrain', label: 'Inspect 3D Pass Dossier →', passId: p.id },
    };
  }

  const activeThreat = getActiveThreatCatalog();

  if (dom === 'nais') {
    if (activeThreat.actor === 'OLVANA') {
      const roll = Math.random();
      const paaPlaybooks = Object.values(
        OLVANA_OPAA_PACK.wargameEngine?.dispersedPaaPlaybooks || {},
      );
      if (roll < 0.28 && paaPlaybooks.length >= 4) {
        const pb = paaPlaybooks[Math.floor(Math.random() * paaPlaybooks.length)];
        const rawPaa = S2_CATALOG.redPaas.find((p: any) => p.id === pb.paaId);
        const xy = rawPaa?.center_xy || rawPaa?.xy || [548600, 3920800];
        const correct = `${pb.code} · ${pb.primarySystem} (${pb.dispersionSpacingM[0]}–${pb.dispersionSpacingM[1]}m wadis)`;
        const opts = [
          correct,
          ...pickDistractors(
            paaPlaybooks,
            correct,
            3,
            (x) => `${x.code} · ${x.primarySystem} (${x.dispersionSpacingM[0]}–${x.dispersionSpacingM[1]}m wadis)`,
          ),
        ].sort(() => Math.random() - 0.5);
        return {
          domain: 'ATP 7-100.3 REAR DEFENSE · DISPERSED PAA DRILL',
          prompt: `Which OPAA Rear Defense dispersed artillery PAA employs "${pb.systemMix}" (${pb.unit}) across 3 wadi sub-hides with a <${pb.scootDwellSec}s digital shoot-and-scoot clock?`,
          options: opts,
          answer: correct,
          explain: `${pb.name}: ${pb.scootNote} ${pb.cuasEscortNote}`,
          mapCmd: {
            type: 'FLY_WORLD',
            x: Number(xy[0]),
            y: Number(xy[1]),
            zoom: 11.5,
            enableRedPaas: true,
          },
          studyLink: { route: '/nais', label: 'Inspect Dispersed Wadi Playbook →' },
        };
      }

      const n = S2_CATALOG.quadrantNais[Math.floor(Math.random() * S2_CATALOG.quadrantNais.length)];
      const indicator = aliasTextForThreatActor(n.short_indicator, activeThreat.actor);
      const callHpt = aliasTextForThreatActor(n.call_hpt, activeThreat.actor);
      const mappedZone = mapNaiDepthZoneForActor(
        n.ic_dossier?.depth_zone || n.quad_label,
        n.quadrant,
        'OLVANA',
      );

      if (roll < 0.54) {
        const allZones = (['500s', '100s', '200s', '300s', '400s'] as const).map((q) =>
          mapNaiDepthZoneForActor(q, q, 'OLVANA'),
        );
        const opts = [
          mappedZone,
          ...pickDistractors(allZones, mappedZone, 3, (z) => z),
        ].sort(() => Math.random() - 0.5);
        return {
          domain: `ATP 7-100.3 FIVE-SPACE NAI ARCHITECTURE · ${n.nai_code}`,
          prompt: `Under ATP 7-100.3 Five-Space Multi-Zone Defense, which operational space encompasses ${n.nai_code} (${n.name}, ${n.mgrs_full}) watching for "${indicator}"?`,
          options: opts,
          answer: mappedZone,
          explain: `${n.nai_code} (${n.name}) sits inside ${mappedZone}. ${callHpt}`,
          mapCmd: {
            type: 'FLY_WORLD',
            x: n.cx,
            y: n.cy,
            zoom: 11.5,
            enableNais: true,
            highlightNaiCode: n.nai_code,
          },
          studyLink: { route: '/nais', label: 'Inspect 5-Space NAI Dossier →', naiCode: n.nai_code },
        };
      }

      const correct = `${n.nai_code} · ${n.name} (${n.mgrs_full})`;
      const opts = [
        correct,
        ...pickDistractors(
          S2_CATALOG.quadrantNais,
          correct,
          3,
          (x) => `${x.nai_code} · ${x.name} (${x.mgrs_full})`,
        ),
      ].sort(() => Math.random() - 0.5);
      return {
        domain: `STANDARD 60-NAI DECK · ${activeThreat.actorLabel}`,
        prompt: `In ${mappedZone}, which numbered NAI watches for ${activeThreat.actorLabel} "${indicator}" (${n.pir_ref}, LTIOV ${n.ltiov})?`,
        options: opts,
        answer: correct,
        explain: `${n.nai_code} (${n.name} · ${mappedZone}): ${callHpt}`,
        mapCmd: {
          type: 'FLY_WORLD',
          x: n.cx,
          y: n.cy,
          zoom: 11.5,
          enableNais: true,
          highlightNaiCode: n.nai_code,
        },
        studyLink: { route: '/nais', label: 'Inspect 3D NAI & OPs →', naiCode: n.nai_code },
      };
    }

    const n = S2_CATALOG.quadrantNais[Math.floor(Math.random() * S2_CATALOG.quadrantNais.length)];
    const indicator = aliasTextForThreatActor(n.short_indicator, activeThreat.actor);
    const callHpt = aliasTextForThreatActor(n.call_hpt, activeThreat.actor);
    const depthZone = n.ic_dossier?.depth_zone
      ? mapNaiDepthZoneForActor(n.ic_dossier.depth_zone, n.quadrant, activeThreat.actor)
      : n.quad_label;
    const correct = `${n.nai_code} · ${n.name} (${n.mgrs_full})`;
    const opts = [
      correct,
      ...pickDistractors(S2_CATALOG.quadrantNais, correct, 3, (x) => `${x.nai_code} · ${x.name} (${x.mgrs_full})`),
    ].sort(() => Math.random() - 0.5);
    return {
      domain: `STANDARD 60-NAI DECK · ${activeThreat.actorLabel} (${n.quad_label})`,
      prompt: `Which standard numbered NAI (${depthZone}) watches for ${activeThreat.actorLabel} "${indicator}" (${n.pir_ref}, LTIOV ${n.ltiov})?`,
      options: opts,
      answer: correct,
      explain: `${n.nai_code} (${n.name}, ${n.mgrs_full} · ${activeThreat.actorLabel}): ${callHpt}`,
      mapCmd: { type: 'FLY_WORLD', x: n.cx, y: n.cy, zoom: 11.5, enableNais: true, highlightNaiCode: n.nai_code },
      studyLink: { route: '/nais', label: 'Inspect 3D NAI & OPs →', naiCode: n.nai_code },
    };
  }

  if (dom === 'vehicles') {
    const opfor = activeThreat.vehicles.filter((v) => v.faction === 'OPFOR');
    const withPhotos = opfor.filter((v) => Boolean(v.image_uri));
    const pool = withPhotos.length >= 8 ? withPhotos : opfor;
    const v = pool[Math.floor(Math.random() * pool.length)];
    const correct = `${v.short_name} (NTC Vismod: ${v.vismod_surrogate})`;
    const opts = [
      correct,
      ...pickDistractors(opfor, correct, 3, (x) => `${x.short_name} (NTC Vismod: ${x.vismod_surrogate})`),
    ].sort(() => Math.random() - 0.5);
    return {
      domain: `${activeThreat.actorLabel} · VEHICLE & NTC VISMOD ID`,
      prompt: `Identify this ${activeThreat.actorLabel} platform armed with "${v.primary_weapon}" (${v.standoff.badge}):`,
      imageUri: v.image_uri,
      options: opts,
      answer: correct,
      explain: `${v.name} (${activeThreat.actorLabel}) -> NTC Surrogate: ${v.vismod_surrogate}. 81st Rule: ${v.standoff.advice}`,
      mapCmd: v.serial_refs?.[0] ? { type: 'SELECT_SERIAL', serialId: v.serial_refs[0].id } : undefined,
      studyLink: { route: '/intel', label: 'Inspect Vismod Dossier →', vehicleId: v.id },
    };
  }

  if (activeThreat.actor === 'OLVANA' && Math.random() < 0.55) {
    const opaaSystemDrills: QuizQuestion[] = [
      {
        domain: 'ATP 7-100.3 CH. 5 · FIVE-SPACE DEFENSIVE ARCHITECTURE',
        prompt:
          'What is OPAA’s forward-to-rear five-space defensive architecture under ATP 7-100.3 Ch. 5?',
        options: [
          'Deep Area → Frontal Blocking Zone → Frontier Defense Zone → Depth Defense Zone → Rear Defense Zone',
          'Forward Screen → Main Pass Belt → Reserve Basin → Rear Sustainment Area',
          'Outer Reconnaissance Belt → Primary Obstacle Belt → Secondary Artillery Belt',
          'Advance Guard Belt → Main Effort Sector → Trailing Reserve Area',
        ].sort(() => Math.random() - 0.5),
        answer:
          'Deep Area → Frontal Blocking Zone → Frontier Defense Zone → Depth Defense Zone → Rear Defense Zone',
        explain:
          'ATP 7-100.3 Ch. 5 organizes OPAA defense across 5 sequential operational spaces: (1) Deep Area (15–30 km fwd: ASN-209/301 + CSZ-181 INEW), (2) Frontal Blocking Zone (7–15 km fwd: 62nd Recon + CH-901), (3) Frontier Defense Zone (GBL-130 + ZBD-04A/ZTQ-15 ≤32°), (4) Depth Defense Zone (3–9 km: AFT-10 10 km NLOS + 62-4 CATK), and (5) Rear Defense Zone (10–25 km: <55s dispersed PCL-181/PHL-16 + HQ-16FE/17A + ICP).',
        studyLink: { route: '/intel', label: 'Inspect 5-Space DOCTEMP →' },
      },
      {
        domain: 'ATP 7-100.3 CH. 5 · DEPTH & REAR DEFENSE SYSTEMS',
        prompt:
          'How do OPAA’s Depth Defense Zone and Rear Defense Zone interlock behind the Frontier Defense obstacle belt?',
        options: [
          'Depth Defense hides AFT-10 10 km fiber-optic NLOS pockets (3–6.5 km back) + ZTZ-99A CATK, while Rear Defense disperses 3-platoon PCL-181/PHL-16 PAAs (800–1,500 m, <55s scoot)',
          'Depth Defense holds towed 152mm batteries (210s displacement) while Rear Defense holds static unescorted ammo dumps',
          'Depth Defense relies solely on ≤18° wheeled APCs while Rear Defense turns off all SHORAD radars',
          'Depth Defense places ICP command vehicles on forward topographic crests inside 2.5 km Javelin range',
        ].sort(() => Math.random() - 0.5),
        answer:
          'Depth Defense hides AFT-10 10 km fiber-optic NLOS pockets (3–6.5 km back) + ZTZ-99A CATK, while Rear Defense disperses 3-platoon PCL-181/PHL-16 PAAs (800–1,500 m, <55s scoot)',
        explain:
          'AFT-10 (HJ-10) carriers fire unjammable 10 km fiber-optic top-attack missiles from reverse-slope Depth Defense wadis 3.0–6.5 km behind Frontier passes, backed by 3-platoon dispersed Rear Defense PCL-181 (40 km) & PHL-16 (70 km) PAAs displacing in <55s under PGZ-09/HQ-17A C-UAS cover.',
        studyLink: { route: '/nais', label: 'Inspect Dispersed PAA Playbooks →' },
      },
      {
        domain: 'ATP 7-100.3 CH. 4 · OPERATIONAL SYSTEM FUNCTIONAL GROUPS',
        prompt:
          'In OPAA Systems Confrontation offense, how do the five operational-system functional groups sequence a corridor rupture?',
        options: [
          'Deep ISR & INEW Group (H-60 CSZ-181 18 km + ASN-301) → Fixing & Breaching Group (GSL-130 28 min + ZTQ-15 ≤32°) → Main Attack Group → Firepower & AD Group (<55s PCL-181/PHL-16) → ICP & 62-4 Reserve',
          'Towed Artillery Prep (210s) → Single-File Wheeled Road March (≤18° only, EW OFF) → Unassisted Infantry Breach',
          'Unsupported Tank Rush without UAS/INEW → Static Rear Mortar Halt → Manual Flag Resupply',
          'Rear Logistics Group leads forward of Recon Screen → Main Body halts 25 km north of passes',
        ].sort(() => Math.random() - 0.5),
        answer:
          'Deep ISR & INEW Group (H-60 CSZ-181 18 km + ASN-301) → Fixing & Breaching Group (GSL-130 28 min + ZTQ-15 ≤32°) → Main Attack Group → Firepower & AD Group (<55s PCL-181/PHL-16) → ICP & 62-4 Reserve',
        explain:
          'ATP 7-100.3 Ch. 4 synchronizes five operational-system functional groups to blind Blue C2/radars at H-60 before climbing 18°–32° crag seams with 62-3 Light/Mtn CAB (ZTQ-15) and breaching pass throats in 28 min with GSL-130.',
        mapCmd: { type: 'SET_VARIANT', variant: 'MTZD_12' },
        studyLink: { route: '/intel', label: 'Inspect Functional-Group DOCTEMP →' },
      },
      {
        domain: 'ATP 7-100.3 · SYSTEMS CONFRONTATION PARALYSIS CLIFF',
        prompt:
          'What happens to OPAA march tempo and C2 lag when 81st MBCT destroys the 62nd Ops Spt BN CSZ-181 INEW & ICP link (S20)?',
        options: [
          '0.74× march drag as 2-hop C2 P_share drops 0.88 → 0.31 (8 → 28 min decision lag) while Blue ATAK rebounds 0% → 100% and Excalibur unlocks (4 m CEP)',
          'Zero C2 impact because OPAA subordinate platoons never check in with the Integrated Command Post',
          '1.25× faster OPAA road speed and Blue FBCB2 drops to 0%',
          'OPAA artillery range shrinks from 40 km to 12 km',
        ].sort(() => Math.random() - 0.5),
        answer:
          '0.74× march drag as 2-hop C2 P_share drops 0.88 → 0.31 (8 → 28 min decision lag) while Blue ATAK rebounds 0% → 100% and Excalibur unlocks (4 m CEP)',
        explain:
          'Severing S20 (CSZ-181 INEW + ICP synchronization node) triggers OPAA’s centralized C2 paralysis cliff: P_share collapses 0.88 → 0.31, decision lag stretches from 8 to 28 min (+20 min, 0.74× tempo drag), and Blue precision fires regain 4 m GPS CEP.',
        mapCmd: { type: 'SELECT_SERIAL', serialId: 'S20' },
      },
    ];
    return opaaSystemDrills[Math.floor(Math.random() * opaaSystemDrills.length)];
  }

  const deltas = activeThreat.isvDeltas;
  const dl = deltas[Math.floor(Math.random() * deltas.length)];
  const correct = aliasTextForThreatActor(dl.isv_mbct_reality, activeThreat.actor);
  const opts = [
    correct,
    ...pickDistractors(deltas, correct, 3, (x) =>
      aliasTextForThreatActor(x.isv_mbct_reality, activeThreat.actor),
    ),
  ].sort(() => Math.random() - 0.5);
  const adversaryCue =
    activeThreat.actor === 'OLVANA'
      ? 'OPAA Combined Arms (OLVANA)'
      : 'DGF / 11th ACR OPFOR (DONOVIA)';
  return {
    domain: `81ST MBCT (ISV) PLAYBOOK · ${activeThreat.actorLabel}`,
    prompt: `When ${adversaryCue} expects legacy ABCT/SBCT behavior ("${aliasTextForThreatActor(dl.legacy_assumption, activeThreat.actor)}"), what is the 81st MBCT (ISV) counter-play?`,
    options: opts,
    answer: correct,
    explain: `${dl.delta_id} (${dl.call_id} · ${activeThreat.actorLabel}): ${aliasTextForThreatActor(dl.day1_unadapted_opportunity, activeThreat.actor)}`,
  };
}

// ============================================================================
// Interactive Offline App (IOA) .s2ntc Hot-Apply & IndexedDB Persistence Store
// ============================================================================

export type { S2IoaActiveMeta, S2NtcIoaPackPayload } from './s2Ioa';

function stripCatalogDupOlvana(cat: Record<string, any>): Record<string, any> {
  const copy: Record<string, any> = {};
  Object.keys(cat).forEach((k) => {
    if (k !== 'olvanaPack') {
      copy[k] = cat[k];
    }
  });
  return copy;
}

const _BUILTIN_CATALOG_JSON: string =
  Platform.OS === 'web' ? JSON.stringify(stripCatalogDupOlvana(S2_CATALOG as any)) : '';
const _BUILTIN_OLVANA_JSON: string =
  Platform.OS === 'web' ? JSON.stringify(OLVANA_OPAA_PACK) : '';
const _BUILTIN_GENERATED_AT = '2026-12-30T00:00:00Z';

function countOlvanaPhotos(): number {
  const vehs = OLVANA_OPAA_PACK?.vehicles;
  if (!Array.isArray(vehs)) return 0;
  let count = 0;
  for (let i = 0; i < vehs.length; i++) {
    if (vehs[i]?.image_uri) count += 1;
  }
  return count;
}

function buildBuiltinIoaMeta(): S2IoaActiveMeta {
  return {
    source: 'builtin',
    format: S2NTC_IOA_FORMAT,
    version: S2NTC_IOA_BUILTIN_VERSION,
    generatedAt: _BUILTIN_GENERATED_AT,
    importedAt: null,
    fileName: null,
    byteSize: null,
    passCount: S2_CATALOG.passes.length,
    opCount: (S2_CATALOG.officialOps || []).length,
    ktCount: S2_CATALOG.keyTerrain.length,
    naiCount: S2_CATALOG.quadrantNais.length,
    olvanaPhotoCount: countOlvanaPhotos(),
  };
}

function mutateRecordInPlace(target: Record<string, any>, nextObj: Record<string, any>): void {
  const cloned = JSON.parse(JSON.stringify(nextObj)) as Record<string, any>;
  Object.keys(target).forEach((k) => {
    if (!Object.prototype.hasOwnProperty.call(cloned, k)) {
      delete target[k];
    }
  });
  Object.keys(cloned).forEach((k) => {
    if (Array.isArray(target[k]) && Array.isArray(cloned[k])) {
      target[k].splice(0, target[k].length, ...cloned[k]);
    } else {
      target[k] = cloned[k];
    }
  });
}

let _ioaRevision = 0;
let _ioaMeta: S2IoaActiveMeta = buildBuiltinIoaMeta();
let _ioaModalOpen = false;
const _ioaListeners = new Set<() => void>();
const _ioaModalListeners = new Set<(open: boolean) => void>();

function notifyIoaChanged(): void {
  _ioaListeners.forEach((fn) => fn());
  _threatActorListeners.forEach((fn) => fn(_threatActor));
}

export function applyS2IoaPackInMemory(
  pack: S2NtcIoaPackPayload,
  opts?: {
    source?: 'builtin' | 'indexeddb';
    importedAt?: string | null;
    fileName?: string | null;
    byteSize?: number | null;
    silentRevision?: boolean;
  },
): S2IoaActiveMeta {
  const cleanCatalog = stripCatalogDupOlvana(pack.catalog);
  mutateRecordInPlace(S2_CATALOG as unknown as Record<string, any>, cleanCatalog);
  const nextOlvana = pack.olvanaPack || pack.catalog?.olvanaPack;
  if (nextOlvana && typeof nextOlvana === 'object') {
    mutateRecordInPlace(OLVANA_OPAA_PACK as unknown as Record<string, any>, nextOlvana);
  }
  _cachedOlvanaSerials = null;

  _ioaMeta = {
    source: opts?.source ?? 'indexeddb',
    format: S2NTC_IOA_FORMAT,
    version: pack.version || S2NTC_IOA_BUILTIN_VERSION,
    generatedAt: pack.generatedAt || _BUILTIN_GENERATED_AT,
    importedAt: opts?.importedAt ?? new Date().toISOString(),
    fileName: opts?.fileName ?? null,
    byteSize: opts?.byteSize ?? null,
    passCount: S2_CATALOG.passes.length,
    opCount: (S2_CATALOG.officialOps || []).length,
    ktCount: S2_CATALOG.keyTerrain.length,
    naiCount: S2_CATALOG.quadrantNais.length,
    olvanaPhotoCount: countOlvanaPhotos(),
  };

  if (typeof window !== 'undefined') {
    (window as any).__S2NTC_ACTIVE_META__ = _ioaMeta;
  }

  if (!opts?.silentRevision) {
    _ioaRevision += 1;
    notifyIoaChanged();
  }
  return _ioaMeta;
}

export async function importS2NtcBytesAndPersist(
  input: ArrayBuffer | Uint8Array,
  fileName = 'custom_pack.s2ntc',
): Promise<S2IoaActiveMeta> {
  const rawBytes = input instanceof Uint8Array ? input : new Uint8Array(input);
  const jsonText = await decodeS2NtcBytesToText(rawBytes);
  let parsed: unknown;
  try {
    parsed = JSON.parse(jsonText);
  } catch (err: any) {
    throw new Error(`Invalid JSON inside .s2ntc file: ${err?.message || String(err)}`);
  }
  const pack = validateAndNormalizeS2NtcPack(parsed);
  const importedAt = new Date().toISOString();

  await savePackToIndexedDb({
    key: S2NTC_IDB_ACTIVE_KEY,
    rawBytes,
    fileName,
    importedAt,
    version: pack.version,
    generatedAt: pack.generatedAt,
    passCount: pack.passCount,
    opCount: pack.opCount,
    ktCount: pack.ktCount,
    naiCount: pack.naiCount,
    byteSize: rawBytes.byteLength,
  });

  return applyS2IoaPackInMemory(pack, {
    source: 'indexeddb',
    importedAt,
    fileName,
    byteSize: rawBytes.byteLength,
  });
}

export async function exportCurrentS2NtcBytes(): Promise<{
  bytes: Uint8Array;
  fileName: string;
}> {
  const payload: S2NtcIoaPackPayload = {
    format: S2NTC_IOA_FORMAT,
    version: _ioaMeta.version || S2NTC_IOA_BUILTIN_VERSION,
    generatedAt: new Date().toISOString(),
    passCount: S2_CATALOG.passes.length,
    opCount: (S2_CATALOG.officialOps || []).length,
    ktCount: S2_CATALOG.keyTerrain.length,
    naiCount: S2_CATALOG.quadrantNais.length,
    catalog: stripCatalogDupOlvana(S2_CATALOG as unknown as Record<string, any>),
    olvanaPack: OLVANA_OPAA_PACK as unknown as Record<string, any>,
  };
  const jsonText = JSON.stringify(payload);
  const bytes = await encodeTextToS2NtcGzipBytes(jsonText);
  const safeVer = String(payload.version || 'v21').replace(/[^A-Za-z0-9._-]+/g, '_');
  return {
    bytes,
    fileName: `81st_S2_NTC_Data_${safeVer}.s2ntc`,
  };
}

export async function resetS2IoaToBuiltin(): Promise<S2IoaActiveMeta> {
  await clearActivePackFromIndexedDb().catch(() => {});
  if (_BUILTIN_CATALOG_JSON) {
    mutateRecordInPlace(
      S2_CATALOG as unknown as Record<string, any>,
      JSON.parse(_BUILTIN_CATALOG_JSON),
    );
  }
  if (_BUILTIN_OLVANA_JSON) {
    mutateRecordInPlace(
      OLVANA_OPAA_PACK as unknown as Record<string, any>,
      JSON.parse(_BUILTIN_OLVANA_JSON),
    );
  }
  _cachedOlvanaSerials = null;
  _ioaMeta = buildBuiltinIoaMeta();
  if (typeof window !== 'undefined') {
    delete (window as any).__S2NTC_BOOT_PACK__;
    delete (window as any).__S2NTC_BOOT_META__;
    (window as any).__S2NTC_ACTIVE_META__ = _ioaMeta;
  }
  _ioaRevision += 1;
  notifyIoaChanged();
  return _ioaMeta;
}

export function getIoaRevision(): number {
  return _ioaRevision;
}

export function getIoaActiveMeta(): S2IoaActiveMeta {
  return _ioaMeta;
}

export function subscribeIoaChanges(fn: () => void): () => void {
  _ioaListeners.add(fn);
  return () => {
    _ioaListeners.delete(fn);
  };
}

export function useIoaRevision(): number {
  const [rev, setRev] = useState<number>(getIoaRevision);
  useEffect(() => {
    setRev(getIoaRevision());
    return subscribeIoaChanges(() => setRev(getIoaRevision()));
  }, []);
  return rev;
}

export function useIoaActiveMeta(): S2IoaActiveMeta {
  const [meta, setMeta] = useState<S2IoaActiveMeta>(getIoaActiveMeta);
  useEffect(() => {
    setMeta(getIoaActiveMeta());
    return subscribeIoaChanges(() => setMeta(getIoaActiveMeta()));
  }, []);
  return meta;
}

export function getIoaModalOpen(): boolean {
  return _ioaModalOpen;
}

export function setIoaModalOpen(open: boolean): void {
  _ioaModalOpen = Boolean(open);
  _ioaModalListeners.forEach((fn) => fn(_ioaModalOpen));
}

export function useIoaModalOpen(): [boolean, (open: boolean) => void] {
  const [open, setOpen] = useState<boolean>(getIoaModalOpen);
  useEffect(() => {
    setOpen(getIoaModalOpen());
    const listener = (next: boolean) => setOpen(next);
    _ioaModalListeners.add(listener);
    return () => {
      _ioaModalListeners.delete(listener);
    };
  }, []);
  return [open, setIoaModalOpen];
}

// Synchronous pre-React boot hydration (populated by GFE <head> IndexedDB unpacker)
// + asynchronous IndexedDB hydration fallback on standard HTTP/HTTPS web builds!
if (Platform.OS === 'web' && typeof window !== 'undefined') {
  const win = window as any;
  if (win.__S2NTC_BOOT_PACK__) {
    try {
      const validated = validateAndNormalizeS2NtcPack(win.__S2NTC_BOOT_PACK__);
      const bootMeta = win.__S2NTC_BOOT_META__ || {};
      applyS2IoaPackInMemory(validated, {
        source: 'indexeddb',
        importedAt: bootMeta.importedAt || null,
        fileName: bootMeta.fileName || 'indexeddb_boot.s2ntc',
        byteSize: bootMeta.byteSize || null,
        silentRevision: true,
      });
    } catch {
      // Ignore corrupt pre-boot pack and fall back cleanly to Built-In Build 21
    }
  } else if (!win.__S2NTC_BOOT_CHECKED__) {
    win.__S2NTC_BOOT_CHECKED__ = true;
    loadActivePackFromIndexedDb()
      .then((res) => {
        if (res) {
          applyS2IoaPackInMemory(res.pack, {
            source: 'indexeddb',
            importedAt: res.record.importedAt,
            fileName: res.record.fileName,
            byteSize: res.record.byteSize,
          });
        }
      })
      .catch(() => {});
  }
}
