import { useEffect, useState } from 'react';

import {
  aliasSerialForThreatActor,
  aliasTextForThreatActor,
  OLVANA_OPAA_PACK,
  type ThreatActorId,
} from './olvanaOpaaThreatPack';
import rawCatalog from './s2OfflineCatalog.json';

export { aliasSerialForThreatActor, aliasTextForThreatActor } from './olvanaOpaaThreatPack';
export type { ThreatActorId } from './olvanaOpaaThreatPack';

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
  spacing_rules?: { from_element: string; to_element: string; min_km?: number; max_km?: number; citation: string; notes: string }[];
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
  | { type: 'SET_THREAT_ACTOR'; actor: ThreatActorId };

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
}

let _cachedOlvanaSerials: SerialRecord[] | null = null;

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
    const n = S2_CATALOG.quadrantNais[Math.floor(Math.random() * S2_CATALOG.quadrantNais.length)];
    const indicator = aliasTextForThreatActor(n.short_indicator, activeThreat.actor);
    const callHpt = aliasTextForThreatActor(n.call_hpt, activeThreat.actor);
    const correct = `${n.nai_code} · ${n.name} (${n.mgrs_full})`;
    const opts = [
      correct,
      ...pickDistractors(S2_CATALOG.quadrantNais, correct, 3, (x) => `${x.nai_code} · ${x.name} (${x.mgrs_full})`),
    ].sort(() => Math.random() - 0.5);
    return {
      domain: `STANDARD 60-NAI DECK · ${activeThreat.actorLabel} (${n.quad_label})`,
      prompt: `Which standard numbered NAI watches for ${activeThreat.actorLabel} "${indicator}" (${n.pir_ref}, LTIOV ${n.ltiov})?`,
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

  const deltas = activeThreat.isvDeltas;
  const dl = deltas[Math.floor(Math.random() * deltas.length)];
  const correct = dl.isv_mbct_reality;
  const opts = [
    correct,
    ...pickDistractors(deltas, correct, 3, (x) => x.isv_mbct_reality),
  ].sort(() => Math.random() - 0.5);
  const adversaryCue =
    activeThreat.actor === 'OLVANA'
      ? 'OPAA Combined Arms (OLVANA)'
      : 'DGF / 11th ACR OPFOR (DONOVIA)';
  return {
    domain: `81ST MBCT (ISV) PLAYBOOK · ${activeThreat.actorLabel}`,
    prompt: `When ${adversaryCue} expects legacy ABCT/SBCT behavior ("${dl.legacy_assumption}"), what is the 81st MBCT (ISV) counter-play?`,
    options: opts,
    answer: correct,
    explain: `${dl.delta_id} (${dl.call_id} · ${activeThreat.actorLabel}): ${dl.day1_unadapted_opportunity}`,
  };
}
