import { Slider } from '@expo/ui/community/slider';
import { Image } from 'expo-image';
import { router, useFocusEffect } from 'expo-router';
import { SymbolView } from 'expo-symbols';
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  AppState,
  BackHandler,
  Platform,
  Pressable,
  ScrollView,
  Share,
  StyleSheet,
  Text,
  TextInput,
  useWindowDimensions,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import {
  WebView,
  type WebViewMessageEvent,
  type WebViewProps,
} from 'react-native-webview';

import { setCofmMapOverlayBridge } from '@/components/CofmWargameModal';
import {
  getCachedHeadlessEngineUri,
  KeyTerrain3dSandTableEmbed,
  Nai3dSandTableEmbed,
  NativeKeyTerrainRubricSvg,
  NativeKeyTerrainViewshedSvg,
  NativePassCrossSectionSvg,
  Pass3dSandTableEmbed,
  resolveHeadlessEngineUri,
  resolveWebEngineIframeSrc,
} from '@/components/TacticalDiagrams';
import {
  CRYSTAL_TEXT_SHADOW,
  HAS_NATIVE_APPLE_LIQUID_GLASS,
  TacticalBadge,
  TacticalGlassView,
  TacticalPillButton,
  TacticalSegmentedGlassBar,
  triggerHaptic,
  useAppleGlassMode,
  type AppleGlassMode,
  type TacticalHapticKind,
} from '@/components/TacticalGlass';
import {
  ingestLiveMapCofmTransect,
  makeCofmPointFromUtm,
  openCofmWargame,
  type CofmSwathTransect,
} from '@/data/s2CofmEngine';
import {
  aliasTextForThreatActor,
  consumePendingMapCommand,
  getActiveThreatCatalog,
  OLVANA_OPAA_PACK,
  resolveActiveWargamePhysics,
  S2_CATALOG,
  setThreatActor,
  studyFocusState,
  subscribeMapCommands,
  useThreatActor,
  type KeyTerrainRecord,
  type MapActivePhysicsSummary,
  type PassRecord,
  type QuadrantNaiRecord,
  type SerialRecord,
} from '@/data/s2Store';

type NativeWebViewInstance = WebView<Record<string, unknown>>;
const NativeWebView = WebView as unknown as React.ComponentType<
  WebViewProps & { ref?: React.Ref<NativeWebViewInstance> }
>;

interface StoryBeatPointer {
  idx: number;
  label: string;
}

interface StoryBeatSnapshot {
  beatPill: string;
  title: string;
  narrative: string;
  pointers: StoryBeatPointer[];
}

interface TelemetryState {
  currentT: number;
  playing: boolean;
  speed: number;
  clockText: string;
  scenarioSummary: string;
  zoomText: string;
  geodeticText: string;
  caliperText: string;
  followLabel: string;
  storyBeat: StoryBeatSnapshot;
  activeVehCount: number;
  fps: number;
  activePhysicsSummary?: MapActivePhysicsSummary | null;
}

interface SelectedUnitPayload {
  unitId: string;
  pltId?: string | null;
  header: string;
  subHeader: string;
  mgrs: string;
  elevM: number;
  slopeDeg: string;
  speedKmh: string;
  phasePill: string;
  disposition: string;
  immediateTask: string;
  missionTask: string;
  purpose: string;
  strengthText: string;
}

const PHASE_JUMPS = [
  { id: 'aa', label: 'H-1:30', flex: 1.18, min: -90 },
  { id: 'ld', label: 'H+0 LD', flex: 1.18, min: 0 },
  { id: 'fork', label: 'H+2', flex: 0.82, min: 120 },
  { id: 'paa', label: 'H+3', flex: 0.82, min: 180 },
  { id: 'hit', label: 'H+4', flex: 0.82, min: 246 },
  { id: 'ech2', label: '2E', flex: 0.72, min: 320 },
];

const SPEEDS = [20, 60, 120, 300];
const MIN_MARCH_T = -90;
const MAX_MARCH_T = 480;

function formatMarchHHour(totalMinutes: number): string {
  const sign = totalMinutes < 0 ? '-' : '+';
  const absSec = Math.round(Math.abs(totalMinutes) * 60);
  const hh = Math.floor(absSec / 3600);
  const mm = Math.floor((absSec % 3600) / 60);
  const ss = absSec % 60;
  return `H${sign}${hh}:${String(mm).padStart(2, '0')}:${String(ss).padStart(2, '0')}`;
}

const DONOVIA_BATTALION_GROUPS = [
  { id: 'BN_2_REC', label: '2nd Recon (DTG)' },
  { id: 'CO_21_REC', label: '21st Recon Co' },
  { id: 'BN_211_APC', label: '211th APC (FSE)' },
  { id: 'BN_212_APC', label: '212th APC (Main)' },
  { id: 'BN_213_APC', label: '213th APC (Depth)' },
  { id: 'BN_214_TK', label: '214th Tank (CAR)' },
  { id: 'BN_21_FA', label: '21st FA BN (+)' },
  { id: 'BN_21_AD_EW', label: '21st AD / EW' },
  { id: 'CO_21_EN_AT', label: '21st Engr / AT' },
  { id: 'BN_241_TK', label: '241st Tank (2E)' },
  { id: 'BN_242_TK', label: '242nd Tank (2E)' },
  { id: 'BN_24_MECH', label: '24th Mech (2E)' },
];

const OLVANA_BATTALION_GROUPS = [
  { id: 'BN_2_REC', label: '62nd Recon BN' },
  { id: 'CO_21_REC', label: '62nd Recon Co' },
  { id: 'BN_211_APC', label: '62-1 Med CAB (FSE)' },
  { id: 'BN_212_APC', label: '62-2 Hvy CAB (Main)' },
  { id: 'BN_213_APC', label: '62-3 Mtn CAB (Depth)' },
  { id: 'BN_214_TK', label: '62-4 Assault CAB' },
  { id: 'BN_21_FA', label: '62nd Arty BN (PCL-181)' },
  { id: 'BN_21_AD_EW', label: '62nd AD / INEW' },
  { id: 'CO_21_EN_AT', label: '62nd Engr / AFT-10' },
  { id: 'BN_241_TK', label: '63-1 Assault CAB (2E)' },
  { id: 'BN_242_TK', label: '63-2 Assault CAB (2E)' },
  { id: 'BN_24_MECH', label: '63-3 Mech CAB (2E)' },
];

const SECTOR_BOOKMARKS = [
  { id: 'THEATER', label: 'Theater (Fit)' },
  { id: 'TAA_NORTH', label: 'TAA North' },
  { id: 'ALPHA_BARASU', label: 'Barasu' },
  { id: 'GRANITE', label: 'Granite' },
  { id: 'RAZISH', label: 'Razish' },
  { id: 'SIBERIA', label: 'Siberia' },
  { id: 'WHALE', label: 'Whale Gap' },
  { id: 'SOUTH_RUBA', label: 'South / RUBA' },
  { id: 'EAST_TIEFORT', label: 'East / Soda' },
];

type DrawerKind =
  | 'scenario'
  | 'search'
  | 'forces'
  | 'layers'
  | 'wargame'
  | 'marey'
  | 'story'
  | 'telemetry'
  | null;

type ActiveMapTool = 'op' | 'fascam' | 'measure' | 'spotrep' | 'jav' | 'cp' | 'cofm' | null;

const TOOL_LABELS: Record<Exclude<ActiveMapTool, null>, string> = {
  op: '6km DEM Overwatch OP (tap terrain)',
  fascam: '4-Hr 155mm FASCAM Block (tap defile)',
  measure: 'LOS & Range Caliper (drag on map)',
  spotrep: 'Enemy SPOTREP Projection (tap sighting)',
  jav: '81st ISV High-Angle Javelin Pin (tap crag)',
  cp: 'Blue TOC / MCP Site Audit (tap site)',
  cofm: 'COFM [A→B] 2D Swath (tap Blue A, tap Red B)',
};

export default function LiveMapScreen() {
  const insets = useSafeAreaInsets();
  const { width: winWidth } = useWindowDimensions();
  const actor = useThreatActor();
  const activeThreat = useMemo(() => getActiveThreatCatalog(actor), [actor]);
  const [appleGlassMode, setAppleGlassMode] = useAppleGlassMode();
  const webRef = useRef<NativeWebViewInstance>(null);
  const iframeRef = useRef<any>(null);
  const grabStartYRef = useRef<number>(0);
  const scrubActiveUntilRef = useRef<number>(0);
  const scrubLastPushRef = useRef<number>(0);
  const scrubLastMinRef = useRef<number>(120);
  const scrubFlushTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [engineUri, setEngineUri] = useState<string | null>(getCachedHeadlessEngineUri);
  const [engineReady, setEngineReady] = useState(false);
  const engineReadyRef = useRef(false);
  engineReadyRef.current = engineReady;
  const [webReloadGen, setWebReloadGen] = useState(0);
  const needsHydrateOnReadyRef = useRef(false);
  const pongWatchdogRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const isTabFocusedRef = useRef(true);
  const preCleanLayersRef = useRef<{ coPills: boolean; gates: boolean; platoonBps: boolean }>({
    coPills: true,
    gates: true,
    platoonBps: true,
  });

  const [telemetry, setTelemetry] = useState<TelemetryState>({
    currentT: 120,
    playing: false,
    speed: 60,
    clockText: 'H+2:00',
    scenarioSummary: 'COA 1A · Central Razish · 21st APC',
    zoomText: '2.2×',
    geodeticText: 'CTR 11S NV 4450 1350 · 760m · 4° · Desert Pavement',
    caliperText: '',
    followLabel: '',
    storyBeat: {
      beatPill: 'BEAT 3/8 · H+1:00',
      title: 'Pass Penetration & Defile Accordion',
      narrative: 'Lead FSE & Recon serials enter northern defile gates toward Barasu and Granite.',
      pointers: [],
    },
    activeVehCount: 323,
    fps: 60,
    activePhysicsSummary: null,
  });

  // Scenario & Forces state
  const [activeCorridor, setActiveCorridor] = useState('ECOA1');
  const [activePosture, setActivePosture] = useState('AREA_DEFENSE');
  const [activeVariant, setActiveVariant] = useState('MECH_APC_21');
  const [activeOrigin, setActiveOrigin] = useState('NTC_BOX');
  const [spacingMode, setSpacingMode] = useState<'standard' | 'dispersed'>('standard');
  const [echelonScope, setEchelonScope] = useState<'auto' | '1e' | 'full'>('auto');
  const [ghostMode, setGhostMode] = useState<string>('off');

  // Layers & Presets state
  const [rolePreset, setRolePreset] = useState<string>('clean');
  const [mapStyle, setMapStyle] = useState<'topo' | 'dark' | 'slate'>('topo');
  const [trailMin, setTrailMin] = useState<number | 'full'>(0);
  const [map3dActive, setMap3dActive] = useState<boolean>(false);
  const [map3dYaw, setMap3dYaw] = useState<number>(0);
  const [map3dPitch, setMap3dPitch] = useState<number>(47);
  const [map3dZExag, setMap3dZExag] = useState<number>(1.45);
  const [layers, setLayers] = useState({
    coPills: true,
    gates: true,
    phaseLines: true,
    hulls: true,
    axisGuides: false,
    voaGraphics: true,
    platoonBps: true,
    realisticDetail: true,
    keyTerrain: false,
    c2Radars: false,
    nais: false,
    redPaaNais: false,
    isvEdge: false,
    fogOfWar: false,
    entryDoors: false,
    ntcBoxBounds: false,
    mgrsGrid: false,
  });

  // Wargame Sandbox & Interactive Tools state
  const [activeMapTool, setActiveMapTool] = useState<ActiveMapTool>(null);
  const [mfrcTlsOn, setMfrcTlsOn] = useState<boolean>(false);
  const [blueSentinelsOn, setBlueSentinelsOn] = useState<boolean>(false);
  const [missionFocus, setMissionFocus] = useState<'terrain' | 'force'>('terrain');
  const [bdaEch1, setBdaEch1] = useState<number>(100);
  const [bdaEch2, setBdaEch2] = useState<number>(100);
  const [killEw21, setKillEw21] = useState<boolean>(false);
  const [blueFlot, setBlueFlot] = useState<string>('off');

  // Marey / Accordion strip state
  const [mareyMode, setMareyMode] = useState<'marey' | 'accordion'>('marey');

  // UI sheets & dock state
  const [openDrawer, setOpenDrawer] = useState<DrawerKind>(null);
  const [dockTucked, setDockTucked] = useState<boolean>(false);
  const [sheetMinimized, setSheetMinimized] = useState<boolean>(false);
  const sheetGrabStartYRef = useRef<number>(0);
  const [searchText, setSearchText] = useState('');
  const [selectedPass, setSelectedPass] = useState<PassRecord | null>(null);
  const [passTab3d, setPassTab3d] = useState<'3d' | 'xsec'>('3d');
  const [selectedKt, setSelectedKt] = useState<KeyTerrainRecord | null>(null);
  const [ktTab3d, setKtTab3d] = useState<'3d' | 'rose' | 'rubric'>('3d');
  const [selectedUnit, setSelectedUnit] = useState<SelectedUnitPayload | null>(null);
  const [naiQuadFilter, setNaiQuadFilter] = useState<string>('ALL');
  const [cleanNaiOverlay, setCleanNaiOverlay] = useState<boolean>(false);
  const [selectedNai, setSelectedNai] = useState<{
    record: QuadrantNaiRecord;
    isHot: boolean;
    vehCount: number;
  } | null>(null);
  const [naiSheetTab, setNaiSheetTab] = useState<'brief' | '3d'>('brief');
  const [naiPosture, setNaiPosture] = useState<'DEFENSE' | 'OFFENSE'>('DEFENSE');
  const [selectedRedTarget, setSelectedRedTarget] = useState<{
    kind: 'red_paa' | 'red_enai';
    raw: any;
  } | null>(null);
  const [mapCofmTransect, setMapCofmTransect] = useState<Omit<CofmSwathTransect, 'source'> | null>(null);
  const [mapCofmHalfPin, setMapCofmHalfPin] = useState<string | null>(null);
  const [cofmSwathActive, setCofmSwathActive] = useState<boolean>(false);
  const isDraggingCofmRef = useRef(false);

  const isCofmPicking = activeMapTool === 'cofm';
  const hasCofmSwath = Boolean(mapCofmTransect || mapCofmHalfPin || cofmSwathActive);
  const hasActiveCofmOnMap = isCofmPicking || hasCofmSwath;

  // On iOS 26 NativeTabs, `insets.bottom` (~86pt) ALREADY reaches the top of the floating UITabBar!
  const dockBottomOffset =
    Platform.OS === 'ios'
      ? Math.max(76, insets.bottom + 8)
      : Math.max(76, insets.bottom + 62);

  const topPad = Math.max(10, insets.top + 4);

  const sendEngineCmd = useCallback((payload: Record<string, any>) => {
    const msg = JSON.stringify({ __fromExpoNative: true, ...payload });
    if (Platform.OS === 'web') {
      try {
        iframeRef.current?.contentWindow?.postMessage(msg, '*');
      } catch {}
    } else if (webRef.current) {
      webRef.current.injectJavaScript(`window.__expoNativeCmd && window.__expoNativeCmd(${msg}); true;`);
    }
  }, []);

  const clearCofmFromMap = useCallback(() => {
    isDraggingCofmRef.current = false;
    setMapCofmTransect(null);
    setMapCofmHalfPin(null);
    setCofmSwathActive(false);
    setActiveMapTool((cur) => {
      if (cur === 'cofm') {
        sendEngineCmd({ type: 'ACTIVATE_MAP_TOOL', tool: 'cofm', forceOn: false });
        return null;
      }
      return cur;
    });
    sendEngineCmd({ type: 'SET_COFM_VISIBLE', visible: false });
    sendEngineCmd({ type: 'CLEAR_COFM_SWATH' });
    if (Platform.OS === 'web') {
      try {
        const cw = iframeRef.current?.contentWindow as any;
        cw?.__clearCofmMapPoints?.(true);
      } catch {}
    } else if (webRef.current) {
      webRef.current.injectJavaScript(
        'try { window.__clearCofmMapPoints && window.__clearCofmMapPoints(true); } catch(e) {} true;',
      );
    }
    triggerHaptic('light', 40);
  }, [sendEngineCmd]);

  useEffect(() => {
    setCofmMapOverlayBridge(hasActiveCofmOnMap, clearCofmFromMap);
  }, [hasActiveCofmOnMap, clearCofmFromMap]);

  useEffect(() => {
    return () => {
      setCofmMapOverlayBridge(false, null);
    };
  }, []);

  const sessionSnapshotRef = useRef<Record<string, any>>({});
  sessionSnapshotRef.current = {
    threatActor: actor,
    corridor: activeCorridor,
    posture: activePosture,
    variant: activeVariant,
    origin: activeOrigin,
    spacing: spacingMode,
    echelonScope,
    mapStyle,
    minutes: telemetry.currentT,
    speed: telemetry.speed,
    playing: telemetry.playing,
    layers,
    naiQuadFilter,
    map3dActive,
    map3dCam: { yawDeg: map3dYaw, pitchDeg: map3dPitch, zExag: map3dZExag },
    bdaEch1,
    bdaEch2,
    killEw: killEw21,
    blueFlot,
  };

  useEffect(() => {
    if (!engineReady) return;
    sendEngineCmd({ type: 'SET_THREAT_ACTOR', actor });
  }, [actor, engineReady, sendEngineCmd]);

  const activePhysics = useMemo(
    () =>
      resolveActiveWargamePhysics(
        actor,
        activeVariant,
        telemetry.activePhysicsSummary,
        killEw21,
      ),
    [actor, activeVariant, telemetry.activePhysicsSummary, killEw21],
  );

  const displayScenarioSummary = useMemo(() => {
    const raw = telemetry.scenarioSummary || 'COA 1A · Central Razish · 21st APC';
    const vMeta =
      activeThreat.variantLabels[activeVariant as keyof typeof activeThreat.variantLabels] ||
      activeThreat.variantLabels.MECH_APC_21;
    const replaced = raw.replace(
      /\b(21st\s+APC(?:\s+BTG)?|111th\s+IFV(?:\s+BTG)?|12th\s+Mtzd(?:\s+BTG)?|24th\s+Tank(?:\s+BTG)?)\s*$/i,
      vMeta.shortPill
    );
    return actor === 'OLVANA' ? aliasTextForThreatActor(replaced, actor) : replaced;
  }, [telemetry.scenarioSummary, activeThreat.variantLabels, activeVariant, actor]);

  const clearPongWatchdog = useCallback(() => {
    if (pongWatchdogRef.current) {
      clearTimeout(pongWatchdogRef.current);
      pongWatchdogRef.current = null;
    }
  }, []);

  const triggerHotStartEngineRecovery = useCallback(() => {
    clearPongWatchdog();
    needsHydrateOnReadyRef.current = true;
    setEngineReady(false);
    resolveHeadlessEngineUri(true)
      .then((u) => {
        setEngineUri(u);
        setWebReloadGen((g) => g + 1);
      })
      .catch(() => {
        setWebReloadGen((g) => g + 1);
      });
  }, [clearPongWatchdog]);

  const verifyEngineAliveOnResume = useCallback(() => {
    sendEngineCmd({ type: 'SET_ENGINE_SUSPENDED', suspended: false });
    if (Platform.OS === 'web') return;
    if (!engineReadyRef.current) return;
    clearPongWatchdog();
    const pingTs = Date.now();
    sendEngineCmd({ type: 'PING_ALIVE', ts: pingTs });
    pongWatchdogRef.current = setTimeout(() => {
      pongWatchdogRef.current = null;
      if (isTabFocusedRef.current && AppState.currentState === 'active') {
        triggerHotStartEngineRecovery();
      }
    }, 950);
  }, [clearPongWatchdog, sendEngineCmd, triggerHotStartEngineRecovery]);

  useEffect(() => {
    if (Platform.OS === 'web') return;
    const sub = AppState.addEventListener('change', (nextState) => {
      if (nextState === 'active') {
        if (isTabFocusedRef.current) {
          verifyEngineAliveOnResume();
        }
      } else {
        clearPongWatchdog();
        sendEngineCmd({ type: 'SET_ENGINE_SUSPENDED', suspended: true });
      }
    });
    return () => {
      clearPongWatchdog();
      sub.remove();
    };
  }, [clearPongWatchdog, sendEngineCmd, verifyEngineAliveOnResume]);

  useEffect(() => {
    let alive = true;
    resolveHeadlessEngineUri().then((u) => {
      if (alive) setEngineUri(u);
    });
    return () => {
      alive = false;
    };
  }, []);

  // Keep engine HUD reserve zones & Marey strip synced so zero map pills or black scale bars draw behind glass!
  const hasSelectionSheet = Boolean(
    selectedPass || selectedKt || selectedUnit || selectedNai || selectedRedTarget
  );
  const bottomSheetOpen = Boolean(openDrawer || hasSelectionSheet);
  useEffect(() => {
    if (!engineReady) return;
    const isMarey = openDrawer === 'marey';
    const isStory = openDrawer === 'story';
    sendEngineCmd({
      type: 'SET_MAREY_OPEN',
      open: isMarey,
      mode: mareyMode,
    });
    sendEngineCmd({
      type: 'SET_STORY_OPEN',
      open: isStory,
    });
    const showNaiFilterStrip =
      layers.nais && openDrawer === null && ((!selectedNai && !selectedRedTarget) || sheetMinimized);
    const hasStatusChip = Boolean(
      activeMapTool ||
        telemetry.caliperText ||
        telemetry.followLabel ||
        mapCofmTransect ||
        mapCofmHalfPin ||
        cofmSwathActive
    );
    const topPx = Math.round(
      topPad +
        98 +
        (map3dActive && openDrawer === null ? 52 : 0) +
        (showNaiFilterStrip ? 56 : 0) +
        (hasStatusChip ? 48 : 0)
    );
    const bottomPx = Math.round(
      isMarey
        ? dockBottomOffset + 266
        : openDrawer || (hasSelectionSheet && !sheetMinimized)
          ? dockBottomOffset + 280
          : hasSelectionSheet && sheetMinimized
            ? dockBottomOffset + 62
            : dockTucked
              ? dockBottomOffset + 56
              : dockBottomOffset + 106
    );
    sendEngineCmd({
      type: 'SET_HUD_RESERVE',
      topPx,
      bottomPx,
      mareyBottomPx: Math.round(dockBottomOffset),
    });
  }, [
    engineReady,
    openDrawer,
    mareyMode,
    hasSelectionSheet,
    sheetMinimized,
    dockTucked,
    dockBottomOffset,
    topPad,
    map3dActive,
    layers.nais,
    selectedNai,
    selectedRedTarget,
    activeMapTool,
    telemetry.caliperText,
    telemetry.followLabel,
    mapCofmTransect,
    mapCofmHalfPin,
    cofmSwathActive,
    sendEngineCmd,
  ]);

  useEffect(() => {
    if (Platform.OS !== 'web' || typeof window === 'undefined') return;
    const onMsg = (ev: MessageEvent) => {
      handleRawEngineMessage(ev.data);
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  });

  const executeQueuedMapCmd = useCallback(
    (cmd: any) => {
      if (!cmd) return;
      if (
        (cmd.type === 'SET_COFM_SWATH' || cmd.type === 'APPLY_COFM_SWATH') &&
        (isDraggingCofmRef.current || (cmd.source === 'live_map_lidar' && !cmd.flyTo && !cmd.activatePicker))
      ) {
        return;
      }
      setSheetMinimized(false);
      sendEngineCmd(cmd);
      if (cmd.type === 'SELECT_PASS' || cmd.type === 'DROP_FASCAM') {
        const hit = S2_CATALOG.passes.find(
          (p) => p.id === cmd.passId || p.name === cmd.passId || p.short_name === cmd.passId
        );
        if (hit) {
          setOpenDrawer(null);
          setSelectedUnit(null);
          setSelectedKt(null);
          setSelectedNai(null);
          setSelectedRedTarget(null);
          setSelectedPass(cmd.type === 'SELECT_PASS' && cmd.hideSheet ? null : hit);
        }
      } else if (cmd.type === 'SELECT_KT') {
        const hitKt =
          S2_CATALOG.keyTerrain.find((k) => k.kt_id === cmd.ktId) ||
          (S2_CATALOG.officialOps || []).find((o) => o.kt_id === cmd.ktId);
        if (!hitKt?.op_kind) {
          setLayers((prev) => ({ ...prev, keyTerrain: true }));
        }
        if (hitKt) {
          setOpenDrawer(null);
          setSelectedUnit(null);
          setSelectedPass(null);
          setSelectedNai(null);
          setSelectedRedTarget(null);
          setSelectedKt(hitKt);
        }
      } else if (cmd.type === 'JUMP_VIGNETTE') {
        if (cmd.coa) setActiveCorridor(cmd.coa);
        setLayers((prev) => ({ ...prev, keyTerrain: true }));
        setOpenDrawer(null);
        setSelectedUnit(null);
        setSelectedPass(null);
        setSelectedKt(null);
        setSelectedNai(null);
        setSelectedRedTarget(null);
      } else if (cmd.type === 'DROP_OP') {
        setOpenDrawer(null);
        setSelectedUnit(null);
        setSelectedPass(null);
        setSelectedKt(null);
        setSelectedNai(null);
        setSelectedRedTarget(null);
      } else if (cmd.type === 'FLY_WORLD') {
        setOpenDrawer(null);
        setSelectedUnit(null);
        setSelectedPass(null);
        setSelectedKt(null);
        setSelectedRedTarget(null);
        if (cmd.naiQuadFilter) setNaiQuadFilter(cmd.naiQuadFilter);
        if (cmd.highlightNaiCode) {
          const hitNai =
            S2_CATALOG.quadrantNais.find((n) => n.nai_code === cmd.highlightNaiCode) || null;
          setSelectedNai(hitNai ? { record: hitNai, isHot: false, vehCount: 0 } : null);
        } else {
          setSelectedNai(null);
        }
        if (cmd.enableNais || cmd.enableDoors || cmd.enableRedPaas) {
          setLayers((prev) => ({
            ...prev,
            ...(cmd.enableNais ? { nais: true } : {}),
            ...(cmd.enableDoors ? { entryDoors: true } : {}),
            ...(cmd.enableRedPaas ? { redPaaNais: true } : {}),
          }));
        }
        if (cmd.enable3d) {
          setMap3dActive(true);
          if (cmd.pitchDeg) setMap3dPitch(cmd.pitchDeg);
        }
      } else if (cmd.type === 'SET_NAI_QUAD_FILTER') {
        setOpenDrawer(null);
        setSelectedUnit(null);
        setSelectedPass(null);
        setSelectedKt(null);
        setSelectedNai(null);
        setSelectedRedTarget(null);
        setNaiQuadFilter(cmd.quad || 'ALL');
        setLayers((prev) => ({ ...prev, nais: true }));
        if (cmd.enable3d !== undefined) {
          setMap3dActive(Boolean(cmd.enable3d));
          if (cmd.pitchDeg) setMap3dPitch(cmd.pitchDeg);
        }
      } else if (cmd.type === 'SELECT_NAI') {
        const hitNai = cmd.naiCode
          ? S2_CATALOG.quadrantNais.find((n) => n.nai_code === cmd.naiCode) || null
          : null;
        setOpenDrawer(null);
        setSelectedUnit(null);
        setSelectedPass(null);
        setSelectedKt(null);
        setSelectedRedTarget(null);
        setLayers((prev) => ({ ...prev, nais: true }));
        setSelectedNai(hitNai ? { record: hitNai, isHot: false, vehCount: 0 } : null);
      } else if (cmd.type === 'SET_CORRIDOR') {
        setActiveCorridor(cmd.corridor);
      } else if (cmd.type === 'SET_VARIANT') {
        setActiveVariant(cmd.variant);
      } else if (cmd.type === 'SET_COFM_SWATH') {
        setOpenDrawer(null);
        setSelectedPass(null);
        setSelectedKt(null);
        setSelectedUnit(null);
        setSelectedNai(null);
        setSelectedRedTarget(null);
        sendEngineCmd({ type: 'SET_COFM_VISIBLE', visible: true });
        if (cmd.origin && cmd.objective) {
          setCofmSwathActive(true);
        }
        if (cmd.activatePicker) {
          setActiveMapTool('cofm');
          sendEngineCmd({ type: 'ACTIVATE_MAP_TOOL', tool: 'cofm', forceOn: true });
        }
      } else if (cmd.type === 'CLEAR_COFM_SWATH') {
        clearCofmFromMap();
      }
    },
    [clearCofmFromMap, sendEngineCmd]
  );

  useEffect(() => {
    return subscribeMapCommands((cmd) => {
      if (engineReady) {
        executeQueuedMapCmd(cmd);
        consumePendingMapCommand();
      }
    });
  }, [engineReady, executeQueuedMapCmd]);

  useFocusEffect(
    useCallback(() => {
      isTabFocusedRef.current = true;
      verifyEngineAliveOnResume();
      return () => {
        isTabFocusedRef.current = false;
        clearPongWatchdog();
        sendEngineCmd({ type: 'SET_ENGINE_SUSPENDED', suspended: true });
      };
    }, [clearPongWatchdog, sendEngineCmd, verifyEngineAliveOnResume])
  );

  useFocusEffect(
    useCallback(() => {
      if (engineReady) {
        const pending = consumePendingMapCommand();
        if (pending) executeQueuedMapCmd(pending);
      }
      const backSub = BackHandler.addEventListener('hardwareBackPress', () => {
        if (openDrawer) {
          setOpenDrawer(null);
          return true;
        }
        if (selectedPass || selectedKt || selectedUnit || selectedNai || selectedRedTarget) {
          if (!sheetMinimized) {
            setSheetMinimized(true);
            return true;
          }
          setSheetMinimized(false);
          setSelectedPass(null);
          setSelectedKt(null);
          setSelectedUnit(null);
          setSelectedNai(null);
          setSelectedRedTarget(null);
          sendEngineCmd({ type: 'CLEAR_SELECTION' });
          return true;
        }
        return false;
      });
      return () => {
        backSub.remove();
      };
    }, [
      engineReady,
      executeQueuedMapCmd,
      openDrawer,
      selectedKt,
      selectedNai,
      selectedPass,
      selectedRedTarget,
      selectedUnit,
      sheetMinimized,
      sendEngineCmd,
    ])
  );

  function handleRawEngineMessage(raw: any) {
    try {
      const data = typeof raw === 'string' ? JSON.parse(raw) : raw;
      if (!data || !data.type) return;
      if (data.type === 'PONG_ALIVE') {
        clearPongWatchdog();
        return;
      }
      if (data.type === 'ENGINE_READY') {
        clearPongWatchdog();
        engineReadyRef.current = true;
        setEngineReady(true);
        sendEngineCmd({
          type: 'SET_ENGINE_SUSPENDED',
          suspended: !isTabFocusedRef.current,
        });
        sendEngineCmd({
          type: 'SET_THREAT_ACTOR',
          actor: sessionSnapshotRef.current.threatActor || actor,
        });
        if (needsHydrateOnReadyRef.current) {
          needsHydrateOnReadyRef.current = false;
          sendEngineCmd({
            type: 'HYDRATE_SESSION',
            ...sessionSnapshotRef.current,
          });
        }
        const pending = consumePendingMapCommand();
        if (pending) executeQueuedMapCmd(pending);
      } else if (data.type === 'TELEMETRY') {
        clearPongWatchdog();
        const activelyScrubbing = Date.now() < scrubActiveUntilRef.current;
        if (!activelyScrubbing && typeof data.currentT === 'number') {
          scrubLastMinRef.current = data.currentT;
        }
        setTelemetry((prev) => ({
          currentT: activelyScrubbing ? prev.currentT : (data.currentT ?? prev.currentT),
          playing: Boolean(data.playing),
          speed: data.speed || prev.speed,
          clockText: activelyScrubbing ? prev.clockText : (data.clockText || prev.clockText),
          scenarioSummary: data.scenarioSummary || prev.scenarioSummary,
          zoomText: data.zoomText || prev.zoomText,
          geodeticText: data.geodeticText || prev.geodeticText,
          caliperText: data.caliperText ?? '',
          followLabel: data.followLabel ?? '',
          storyBeat: data.storyBeat?.title ? data.storyBeat : prev.storyBeat,
          activeVehCount: data.activeVehCount ?? prev.activeVehCount,
          fps: data.fps || prev.fps,
          activePhysicsSummary: data.activePhysicsSummary ?? prev.activePhysicsSummary,
        }));
        if (data.map3d && typeof data.map3d === 'object') {
          if (typeof data.map3d.active === 'boolean') setMap3dActive(data.map3d.active);
          if (typeof data.map3d.yawDeg === 'number') setMap3dYaw(data.map3d.yawDeg);
          if (typeof data.map3d.pitchDeg === 'number') setMap3dPitch(data.map3d.pitchDeg);
          if (typeof data.map3d.zExag === 'number') setMap3dZExag(data.map3d.zExag);
        }
        if (data.layerState && typeof data.layerState === 'object') {
          setLayers((prev) => {
            const incoming = data.layerState as typeof layers;
            for (const k of Object.keys(prev) as (keyof typeof layers)[]) {
              if (typeof incoming[k] === 'boolean' && incoming[k] !== prev[k]) {
                return { ...prev, ...incoming };
              }
            }
            return prev;
          });
        }
        if (
          typeof data.mapStyle === 'string' &&
          (data.mapStyle === 'topo' || data.mapStyle === 'dark' || data.mapStyle === 'slate')
        ) {
          setMapStyle((prev) => (prev === data.mapStyle ? prev : data.mapStyle));
        }
      } else if (data.type === 'PASS_SELECTED') {
        triggerHaptic('light');
        const hit =
          S2_CATALOG.passes.find(
            (p) => p.id === data.passId || p.name === data.name || p.short_name === data.name
          ) || null;
        setSheetMinimized(false);
        setOpenDrawer(null);
        setSelectedUnit(null);
        setSelectedKt(null);
        setSelectedNai(null);
        setSelectedRedTarget(null);
        if (hit) setSelectedPass(hit);
      } else if (data.type === 'KT_SELECTED') {
        triggerHaptic('light');
        const hitKt =
          S2_CATALOG.keyTerrain.find((k) => k.kt_id === data.ktId) ||
          (S2_CATALOG.officialOps || []).find((o) => o.kt_id === data.ktId) ||
          null;
        if (!hitKt?.op_kind) {
          setLayers((prev) => ({ ...prev, keyTerrain: true }));
        }
        setSheetMinimized(false);
        setOpenDrawer(null);
        setSelectedUnit(null);
        setSelectedPass(null);
        setSelectedNai(null);
        setSelectedRedTarget(null);
        if (hitKt) setSelectedKt(hitKt);
      } else if (data.type === 'NAI_SELECTED') {
        triggerHaptic('light');
        const hitNai =
          S2_CATALOG.quadrantNais.find((n) => n.nai_code === data.naiCode) || null;
        setLayers((prev) => ({ ...prev, nais: true }));
        setSheetMinimized(false);
        setOpenDrawer(null);
        setSelectedUnit(null);
        setSelectedPass(null);
        setSelectedKt(null);
        setSelectedRedTarget(null);
        if (hitNai) {
          setNaiSheetTab('brief');
          setSelectedNai({
            record: hitNai,
            isHot: Boolean(data.isHot),
            vehCount: Number(data.vehCount || 0),
          });
        }
      } else if (data.type === 'RED_TARGET_SELECTED') {
        triggerHaptic('light');
        const kind = data.kind === 'red_paa' ? 'red_paa' : 'red_enai';
        const raw =
          kind === 'red_paa'
            ? S2_CATALOG.redPaas.find((p) => p.id === data.targetId) || null
            : S2_CATALOG.redEnais.find((e) => e.id === data.targetId) || null;
        setLayers((prev) => ({ ...prev, redPaaNais: true }));
        setSheetMinimized(false);
        setOpenDrawer(null);
        setSelectedUnit(null);
        setSelectedPass(null);
        setSelectedKt(null);
        setSelectedNai(null);
        if (raw) setSelectedRedTarget({ kind, raw });
      } else if (data.type === 'UNIT_SELECTED') {
        triggerHaptic('light');
        setSheetMinimized(false);
        setOpenDrawer(null);
        setSelectedPass(null);
        setSelectedKt(null);
        setSelectedNai(null);
        setSelectedRedTarget(null);
        setSelectedUnit(data as SelectedUnitPayload);
      } else if (data.type === 'SELECTION_CLEARED') {
        setSheetMinimized(false);
        setSelectedPass(null);
        setSelectedKt(null);
        setSelectedUnit(null);
        setSelectedNai(null);
        setSelectedRedTarget(null);
      } else if (data.type === 'HAPTIC') {
        triggerHaptic((data.kind as TacticalHapticKind) || 'selection', 40);
      } else if (data.type === 'COFM_PIN_STATUS') {
        isDraggingCofmRef.current = Boolean(data.isDragging);
        if (data.origin && !data.objective) {
          const shortMgrs = String(data.origin.mgrs || '').replace(/^11S\s+/, '');
          setMapCofmHalfPin(
            winWidth < 700
              ? `Blue [A] @ ${shortMgrs} · Tap Red [B] or drag [A]`
              : `Blue [A] @ ${data.origin.mgrs} — drag [A] or right-click / tap Red [B]`,
          );
        } else if (!data.origin && data.objective) {
          const shortMgrs = String(data.objective.mgrs || '').replace(/^11S\s+/, '');
          setMapCofmHalfPin(
            winWidth < 700
              ? `Red [B] @ ${shortMgrs} · Tap Blue [A] or drag [B]`
              : `Red [B] @ ${data.objective.mgrs} — drag [B] or right-click / tap Blue [A]`,
          );
        } else if (!data.origin && !data.objective) {
          setMapCofmHalfPin(null);
        }
      } else if (data.type === 'COFM_TRANSECT') {
        const isDragging = Boolean(data.isDragging);
        isDraggingCofmRef.current = isDragging;
        setMapCofmHalfPin(null);
        setMapCofmTransect(data);
        setCofmSwathActive(true);
        if (!isDragging) {
          setActiveMapTool((cur) => (cur === 'cofm' ? null : cur));
        }
        if (!data.fromSync) {
          if (!isDragging) {
            triggerHaptic('success');
          }
          ingestLiveMapCofmTransect(data, isDragging ? false : Boolean(data.openModal));
        }
      } else if (data.type === 'COFM_CLEARED') {
        isDraggingCofmRef.current = false;
        setMapCofmTransect(null);
        setMapCofmHalfPin(null);
        setCofmSwathActive(false);
        setActiveMapTool((cur) => (cur === 'cofm' ? null : cur));
        triggerHaptic('light', 40);
      }
    } catch {}
  }

  const clearActiveSelection = useCallback(() => {
    triggerHaptic('light');
    setSheetMinimized(false);
    setSelectedPass(null);
    setSelectedKt(null);
    setSelectedUnit(null);
    setSelectedNai(null);
    setSelectedRedTarget(null);
    sendEngineCmd({ type: 'CLEAR_SELECTION' });
  }, [sendEngineCmd]);

  const minimizeSelectionSheet = useCallback(() => {
    triggerHaptic('light');
    setSheetMinimized(true);
  }, []);

  const expandSelectionSheet = useCallback(() => {
    triggerHaptic('light');
    setSheetMinimized(false);
  }, []);

  const renderSelectionGrabber = () => (
    <View
      style={styles.sheetGrabberHit}
      accessibilityRole="button"
      accessibilityLabel="Minimize selection card to view map"
      onStartShouldSetResponder={() => true}
      onMoveShouldSetResponder={() => true}
      onResponderGrant={(e) => {
        sheetGrabStartYRef.current = e.nativeEvent.pageY;
      }}
      onResponderRelease={(e) => {
        const dy = e.nativeEvent.pageY - sheetGrabStartYRef.current;
        if (dy > 12 || Math.abs(dy) < 9) {
          minimizeSelectionSheet();
        }
      }}>
      <View style={styles.sheetGrabberBar} />
    </View>
  );

  const toggleDrawer = (d: Exclude<DrawerKind, null>) => {
    triggerHaptic('selection');
    setSheetMinimized(false);
    setSelectedPass(null);
    setSelectedKt(null);
    setSelectedUnit(null);
    setSelectedNai(null);
    setSelectedRedTarget(null);
    setOpenDrawer((cur) => (cur === d ? null : d));
  };

  const toggleLayer = (key: keyof typeof layers) => {
    const next = !layers[key];
    if (key === 'nais' && !next) {
      setSelectedNai(null);
      sendEngineCmd({ type: 'CLEAR_SELECTION' });
      if (cleanNaiOverlay) {
        const snap = preCleanLayersRef.current;
        setCleanNaiOverlay(false);
        (['coPills', 'gates', 'platoonBps'] as const).forEach((k) => {
          sendEngineCmd({ type: 'SET_LAYER', layer: k, value: snap[k] });
        });
        setLayers((prev) => ({
          ...prev,
          nais: false,
          coPills: snap.coPills,
          gates: snap.gates,
          platoonBps: snap.platoonBps,
        }));
        sendEngineCmd({ type: 'SET_LAYER', layer: 'nais', value: false });
        return;
      }
    }
    setLayers((prev) => ({ ...prev, [key]: next }));
    sendEngineCmd({ type: 'SET_LAYER', layer: key, value: next });
  };

  const activateInteractiveTool = (tool: Exclude<ActiveMapTool, null>) => {
    triggerHaptic('medium');
    if (tool === 'cofm') {
      sendEngineCmd({ type: 'SET_COFM_VISIBLE', visible: true });
    }
    setActiveMapTool(tool);
    setOpenDrawer(null);
    sendEngineCmd({ type: 'ACTIVATE_MAP_TOOL', tool, ...(tool === 'cofm' ? { forceOn: true } : {}) });
  };

  const handleNativeSliderChange = useCallback(
    (rawVal: number) => {
      const clamped = Math.max(MIN_MARCH_T, Math.min(MAX_MARCH_T, rawVal));
      const roundedHalf = Math.round(clamped * 2) / 2;
      const now = Date.now();
      scrubActiveUntilRef.current = now + 260;

      // Watch-crown H-Hour timeline detents:
      // - 'medium' (95ms) on major H+0 LD (0m) & 2E (320m) gates
      // - 'selection' (48ms) on quantized 30-min buckets & milestone gates (H-1:30, H+2, H+3, H+4)
      const prevMin = scrubLastMinRef.current;
      if (roundedHalf !== prevMin) {
        const crossedMajorGate = [0, 320].some(
          (g) => (prevMin < g && roundedHalf >= g) || (prevMin > g && roundedHalf <= g),
        );
        const crossedMinorMilestone = PHASE_JUMPS.some(
          (pj) =>
            pj.min !== 0 &&
            pj.min !== 320 &&
            ((prevMin < pj.min && roundedHalf >= pj.min) ||
              (prevMin > pj.min && roundedHalf <= pj.min)),
        );
        const prevBucket30 = Math.floor(prevMin / 30);
        const nextBucket30 = Math.floor(roundedHalf / 30);
        if (crossedMajorGate) {
          triggerHaptic('medium', 95);
        } else if (nextBucket30 !== prevBucket30 || crossedMinorMilestone) {
          triggerHaptic('selection', 48);
        }
      }
      scrubLastMinRef.current = roundedHalf;

      const liveClock = formatMarchHHour(roundedHalf);
      setTelemetry((prev) =>
        prev.currentT === roundedHalf && prev.clockText === liveClock
          ? prev
          : { ...prev, currentT: roundedHalf, clockText: liveClock }
      );

      if (now - scrubLastPushRef.current >= 24) {
        scrubLastPushRef.current = now;
        sendEngineCmd({ type: 'SET_TIME', minutes: roundedHalf });
      } else {
        if (scrubFlushTimerRef.current) clearTimeout(scrubFlushTimerRef.current);
        scrubFlushTimerRef.current = setTimeout(() => {
          scrubLastPushRef.current = Date.now();
          sendEngineCmd({ type: 'SET_TIME', minutes: scrubLastMinRef.current });
        }, 28);
      }
    },
    [sendEngineCmd]
  );

  const zoomNum = parseFloat(telemetry.zoomText || '1') || 1;
  const isZoomedIn = zoomNum >= 3.2;

  return (
    <View style={styles.root}>
      {/* Full-Bleed Chromeless 120Hz Bare-Earth LiDAR & 463-Vehicle Engine */}
      {!engineUri ? (
        <View style={styles.loadingFill}>
          <ActivityIndicator size="large" color="#ea580c" />
          <Text style={styles.loadingTxt}>Initializing Offline 2m/4m Fort Irwin LiDAR Engine…</Text>
        </View>
      ) : Platform.OS === 'web' ? (
        (() => {
          const IframeTag = 'iframe' as any;
          return (
            <IframeTag
              ref={iframeRef}
              src={resolveWebEngineIframeSrc(engineUri, 'mode=map')}
              onLoad={() => sendEngineCmd({ type: 'SET_THREAT_ACTOR', actor })}
              style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', border: 'none' }}
              title="Fort Irwin 120Hz LiDAR Map Engine"
            />
          );
        })()
      ) : (
        <NativeWebView
          key={`map-wv-${webReloadGen}`}
          ref={webRef}
          source={{
            uri: engineUri.startsWith('file://')
              ? engineUri
              : `${engineUri}${engineUri.includes('?') ? '&' : '?'}mode=map`,
          }}
          injectedJavaScriptBeforeContentLoaded={'window.__EXPO_INIT_MODE = "map"; true;'}
          originWhitelist={['*']}
          allowingReadAccessToURL={
            engineUri.startsWith('file://') ? engineUri.replace(/\/[^/]+$/, '/') : undefined
          }
          allowFileAccess
          allowFileAccessFromFileURLs
          allowUniversalAccessFromFileURLs
          javaScriptEnabled
          domStorageEnabled
          bounces={false}
          scrollEnabled={false}
          onLoadEnd={() => sendEngineCmd({ type: 'SET_THREAT_ACTOR', actor })}
          onContentProcessDidTerminate={triggerHotStartEngineRecovery}
          onRenderProcessGone={() => {
            triggerHotStartEngineRecovery();
            return true;
          }}
          onMessage={(ev: WebViewMessageEvent) => handleRawEngineMessage(ev.nativeEvent.data)}
          containerStyle={{ backgroundColor: '#1a1714' }}
          style={[StyleSheet.absoluteFill, { backgroundColor: '#1a1714' }]}
        />
      )}

      {/* TOP 2-ROW UNIFIED APPLE LIQUID GLASS WORKBENCH HUD (Exact radii <= height/2: zero SDF tearing!) */}
      <View pointerEvents="box-none" style={[styles.topOverlay, { paddingTop: topPad }]}>
        {/* Row 1: Unified COA / Scenario + Search / Zoom + NAI + 3D + COFM + Fit Capsule */}
        <View style={[styles.topRow, winWidth < 445 && { gap: 5 }]}>
          <TacticalGlassView
            variant={openDrawer === 'scenario' || openDrawer === 'search' ? 'active' : 'crystal'}
            interactive
            borderRadius={21}
            style={{ flex: 1 }}
            contentStyle={[styles.row1Inner, winWidth < 445 && { paddingHorizontal: 8, gap: 5 }]}>
            <Pressable
              style={styles.scenHit}
              onPress={() => toggleDrawer('scenario')}>
              <View style={styles.miniCrest}>
                <Image
                  source={require('@/assets/images/crest-badge.png')}
                  style={{ width: '100%', height: '100%' }}
                  contentFit="contain"
                />
              </View>
              <Text style={styles.scenTxt} numberOfLines={1}>
                {`${displayScenarioSummary} ▾`}
              </Text>
            </Pressable>

            <View style={styles.row1Divider} />

            <Pressable
              style={styles.searchHit}
              onPress={() => toggleDrawer('search')}>
              <SymbolView
                name="magnifyingglass"
                size={13}
                tintColor="#e8e1d5"
                fallback={<Text style={styles.searchTopLbl}>🔍</Text>}
              />
              <Text style={styles.zoomTxt}>{telemetry.zoomText}</Text>
            </Pressable>
          </TacticalGlassView>

          <TacticalPillButton
            label="NAI"
            active={layers.nais}
            ember={layers.nais}
            floating
            onPress={() => {
              triggerHaptic('light');
              toggleLayer('nais');
            }}
          />

          <TacticalPillButton
            label="3D"
            active={map3dActive}
            ember={map3dActive}
            floating
            onPress={() => {
              const next = !map3dActive;
              triggerHaptic('medium');
              setMap3dActive(next);
              sendEngineCmd({ type: 'SET_MAP_3D', active: next });
            }}
          />

          <TacticalPillButton
            testID="top-toolbar-cofm-btn"
            label="COFM"
            active={hasActiveCofmOnMap}
            ember={hasActiveCofmOnMap}
            floating
            onPress={() => {
              if (isCofmPicking) {
                if (!mapCofmTransect) {
                  clearCofmFromMap();
                } else {
                  sendEngineCmd({ type: 'ACTIVATE_MAP_TOOL', tool: 'cofm', forceOn: false });
                  setActiveMapTool(null);
                  triggerHaptic('light', 40);
                }
                return;
              }
              if (winWidth < 700 && !hasCofmSwath) {
                activateInteractiveTool('cofm');
              } else {
                openCofmWargame({ step: 1 });
              }
            }}
          />

          {hasActiveCofmOnMap ? (
            <Pressable
              testID="top-toolbar-hide-cofm-btn"
              accessibilityRole="button"
              accessibilityLabel={hasCofmSwath ? 'Hide COFM map overlay' : 'Cancel COFM map picking'}
              onPress={clearCofmFromMap}
              style={({ pressed }) => [
                styles.topCofmClearPill,
                pressed && { transform: [{ scale: 0.97 }], opacity: 0.9 },
              ]}>
              <Text style={styles.topCofmClearPillTxt} numberOfLines={1}>
                {hasCofmSwath ? '✕ Hide COFM' : '✕ Cancel'}
              </Text>
            </Pressable>
          ) : null}

          {isZoomedIn && !(winWidth < 430 && hasActiveCofmOnMap) ? (
            <TacticalPillButton
              label="Fit"
              floating
              onPress={() => sendEngineCmd({ type: 'FLY_BOOKMARK', bookmark: 'THEATER' })}
            />
          ) : null}
        </View>

        {/* Row 2: Full v43 Unified Segmented Workbench Bar (Forces | Layers | Wargame | Marey | Story | 323v) */}
        <TacticalSegmentedGlassBar
          items={[
            {
              id: 'forces',
              label: 'Forces',
              flex: 0.96,
              active: openDrawer === 'forces',
              onPress: () => toggleDrawer('forces'),
            },
            {
              id: 'layers',
              label: 'Layers',
              flex: 0.96,
              active: openDrawer === 'layers',
              onPress: () => toggleDrawer('layers'),
            },
            {
              id: 'wargame',
              label: 'Wargame',
              flex: 1.24,
              active: openDrawer === 'wargame' || activeMapTool !== null,
              onPress: () => toggleDrawer('wargame'),
            },
            {
              id: 'marey',
              label: 'Marey',
              flex: 0.92,
              active: openDrawer === 'marey',
              onPress: () => toggleDrawer('marey'),
            },
            {
              id: 'story',
              label: 'Story',
              flex: 0.86,
              active: openDrawer === 'story',
              onPress: () => toggleDrawer('story'),
            },
            {
              id: 'telemetry',
              label: `${telemetry.activeVehCount}v`,
              flex: 0.86,
              accentDot: telemetry.playing,
              active: openDrawer === 'telemetry',
              onPress: () => toggleDrawer('telemetry'),
            },
          ]}
        />

        {/* Contextual 3D LiDAR Flight & Relief Bar (Bearing North Reset, 45° Orbit, Pitch Tilt & Z-Relief) */}
        {map3dActive && openDrawer === null ? (
          <View style={styles.flight3dRow}>
            <TacticalPillButton
              label={`N ${String(((Math.round(map3dYaw) % 360) + 360) % 360).padStart(3, '0')}°`}
              active={Math.round(map3dYaw) % 360 === 0}
              floating
              onPress={() => {
                setMap3dYaw(0);
                sendEngineCmd({
                  type: 'SET_MAP_3D_CAM',
                  params: { resetNorth: true, animate: true },
                });
              }}
            />
            <TacticalPillButton
              label="↻ 45°"
              floating
              onPress={() => {
                const nextY = (Math.round(map3dYaw / 45) * 45 + 45) % 360;
                setMap3dYaw(nextY);
                sendEngineCmd({
                  type: 'SET_MAP_3D_CAM',
                  params: { yawDeg: nextY, animate: true },
                });
              }}
            />
            <TacticalPillButton
              label={`Tilt ${Math.round(map3dPitch)}°`}
              floating
              onPress={() => {
                const nextP = map3dPitch < 38 ? 47 : map3dPitch < 58 ? 68 : 30;
                setMap3dPitch(nextP);
                sendEngineCmd({
                  type: 'SET_MAP_3D_CAM',
                  params: { pitchDeg: nextP, animate: true },
                });
              }}
            />
            <TacticalPillButton
              label={`${map3dZExag >= 2.0 ? '2.2' : map3dZExag >= 1.3 ? '1.5' : '1.0'}×Z`}
              active={map3dZExag > 1.2}
              floating
              onPress={() => {
                const nextZ = map3dZExag < 1.25 ? 1.45 : map3dZExag < 1.85 ? 2.2 : 1.0;
                setMap3dZExag(nextZ);
                sendEngineCmd({
                  type: 'SET_MAP_3D_CAM',
                  params: { zExag: nextZ, animate: false },
                });
              }}
            />
          </View>
        ) : null}

        {/* Contextual 60-NAI Catalog Quadrant & Active Trigger Filter Bar */}
        {layers.nais && openDrawer === null && ((!selectedNai && !selectedRedTarget) || sheetMinimized) ? (
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.naiFilterRow}>
            <TacticalPillButton
              label={cleanNaiOverlay ? '✓ Clean NAI' : 'Clean NAI'}
              active={cleanNaiOverlay}
              floating
              onPress={() => {
                triggerHaptic('selection');
                const nextClean = !cleanNaiOverlay;
                if (nextClean) {
                  preCleanLayersRef.current = {
                    coPills: layers.coPills,
                    gates: layers.gates,
                    platoonBps: layers.platoonBps,
                  };
                  setCleanNaiOverlay(true);
                  (['coPills', 'gates', 'platoonBps'] as const).forEach((k) => {
                    sendEngineCmd({ type: 'SET_LAYER', layer: k, value: false });
                  });
                  setLayers((prev) => ({
                    ...prev,
                    coPills: false,
                    gates: false,
                    platoonBps: false,
                  }));
                } else {
                  const snap = preCleanLayersRef.current;
                  setCleanNaiOverlay(false);
                  (['coPills', 'gates', 'platoonBps'] as const).forEach((k) => {
                    sendEngineCmd({ type: 'SET_LAYER', layer: k, value: snap[k] });
                  });
                  setLayers((prev) => ({
                    ...prev,
                    coPills: snap.coPills,
                    gates: snap.gates,
                    platoonBps: snap.platoonBps,
                  }));
                }
              }}
            />
            {(
              [
                ['ALL', 'All 60'],
                ['100s', '100s NW'],
                ['200s', '200s NE'],
                ['300s', '300s Ctr'],
                ['400s', '400s S'],
                ['500s', '500s Deep'],
                ['HOT', 'Hot Now'],
              ] as const
            ).map(([qid, qlbl]) => (
              <TacticalPillButton
                key={qid}
                label={qlbl}
                active={naiQuadFilter === qid}
                ember={qid === 'HOT' && naiQuadFilter === 'HOT'}
                floating
                onPress={() => {
                  triggerHaptic('selection');
                  setNaiQuadFilter(qid);
                  sendEngineCmd({
                    type: 'SET_NAI_QUAD_FILTER',
                    quad: qid,
                    fitBounds: true,
                  });
                }}
              />
            ))}
            <TacticalPillButton
              label="+Red PAA"
              active={layers.redPaaNais}
              floating
              onPress={() => toggleLayer('redPaaNais')}
            />
          </ScrollView>
        ) : null}

        {/* Contextual Live Tool / LOS Caliper / COFM [A->B] / Unit Follow Chips */}
        {activeMapTool === 'cofm' && !mapCofmHalfPin && !mapCofmTransect ? (
          <View style={styles.statusChipWrap}>
            <TacticalGlassView variant="ember" borderRadius={16} contentStyle={styles.statusChipInner}>
              <Text style={styles.statusChipTxt} numberOfLines={1}>
                Pick Blue [A] &amp; Red [B] on Map
              </Text>
              <Pressable
                style={styles.cofmFloatingLinkHit}
                onPress={() => {
                  triggerHaptic('selection');
                  openCofmWargame({ step: 1 });
                }}>
                <Text style={[styles.statusChipClose, { color: '#ffffff', textDecorationLine: 'underline' }]}>
                  Calculator →
                </Text>
              </Pressable>
              <Pressable
                testID="floating-cofm-cancel-pill"
                accessibilityRole="button"
                accessibilityLabel="Cancel COFM picking on map"
                onPress={clearCofmFromMap}
                style={({ pressed }) => [
                  styles.cofmFloatingClearPill,
                  pressed && { opacity: 0.86, transform: [{ scale: 0.97 }] },
                ]}>
                <Text style={styles.cofmFloatingClearPillTxt}>Cancel ✕</Text>
              </Pressable>
            </TacticalGlassView>
          </View>
        ) : activeMapTool && activeMapTool !== 'cofm' ? (
          <View style={styles.statusChipWrap}>
            <TacticalGlassView variant="ember" borderRadius={16} contentStyle={styles.statusChipInner}>
              <Text style={styles.statusChipTxt} numberOfLines={1}>
                {`Tool: ${TOOL_LABELS[activeMapTool]}`}
              </Text>
              <Pressable
                onPress={() => {
                  sendEngineCmd({ type: 'ACTIVATE_MAP_TOOL', tool: activeMapTool });
                  sendEngineCmd({ type: 'CLEAR_MEASURE_AND_SPOT' });
                  setActiveMapTool(null);
                }}>
                <Text style={styles.statusChipClose}>Done ✕</Text>
              </Pressable>
            </TacticalGlassView>
          </View>
        ) : null}

        {telemetry.caliperText ? (
          <View style={styles.statusChipWrap}>
            <TacticalGlassView variant="regular" borderRadius={16} contentStyle={styles.statusChipInner}>
              <Text style={styles.statusChipTxt} numberOfLines={1}>
                {telemetry.caliperText}
              </Text>
              <Pressable
                onPress={() => {
                  sendEngineCmd({ type: 'CLEAR_MEASURE_AND_SPOT' });
                  setActiveMapTool(null);
                }}>
                <Text style={styles.statusChipClose}>Clear ✕</Text>
              </Pressable>
            </TacticalGlassView>
          </View>
        ) : null}

        {mapCofmHalfPin && !mapCofmTransect ? (
          <View style={styles.statusChipWrap}>
            <TacticalGlassView variant="regular" borderRadius={16} contentStyle={styles.statusChipInner}>
              <Text style={styles.statusChipTxt} numberOfLines={1}>
                {mapCofmHalfPin}
              </Text>
              <Pressable
                testID="floating-cofm-halfpin-cancel-pill"
                accessibilityRole="button"
                accessibilityLabel="Cancel COFM pin picking on map"
                onPress={clearCofmFromMap}
                style={({ pressed }) => [
                  styles.cofmFloatingClearPill,
                  pressed && { opacity: 0.86, transform: [{ scale: 0.97 }] },
                ]}>
                <Text style={styles.cofmFloatingClearPillTxt}>Cancel ✕</Text>
              </Pressable>
            </TacticalGlassView>
          </View>
        ) : null}

        {mapCofmTransect || (cofmSwathActive && !mapCofmHalfPin && activeMapTool !== 'cofm') ? (
          <View style={[styles.statusChipWrap, winWidth < 540 && { width: '100%' }]}>
            <TacticalGlassView
              variant="regular"
              borderRadius={16}
              contentStyle={[
                styles.statusChipInner,
                winWidth < 540 && { flexWrap: 'wrap', justifyContent: 'space-between', rowGap: 6 },
              ]}>
              <Text style={styles.statusChipTxt} numberOfLines={1}>
                {mapCofmTransect
                  ? `COFM [A→B]: ${mapCofmTransect.distKm}km · ΔZ ${mapCofmTransect.deltaElevM >= 0 ? '+' : ''}${Math.round(mapCofmTransect.deltaElevM)}m · Crag ${mapCofmTransect.cragPct18}%`
                  : 'COFM [A→B] Swath Active on Map'}
              </Text>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                <Pressable
                  style={styles.cofmFloatingLinkHit}
                  onPress={() => {
                    triggerHaptic('selection');
                    sendEngineCmd({ type: 'CLEAR_COFM_SWATH' });
                    setMapCofmTransect(null);
                    setMapCofmHalfPin(null);
                    setCofmSwathActive(false);
                    activateInteractiveTool('cofm');
                  }}>
                  <Text style={[styles.statusChipClose, { color: '#fdba74' }]}>
                    Re-Pick [A→B]
                  </Text>
                </Pressable>
                <Pressable
                  style={styles.cofmFloatingLinkHit}
                  onPress={() => {
                    triggerHaptic('medium');
                    if (mapCofmTransect) {
                      ingestLiveMapCofmTransect(mapCofmTransect, true);
                    } else {
                      openCofmWargame({ step: 1 });
                    }
                  }}>
                  <Text style={[styles.statusChipClose, { color: '#7dd3fc' }]}>
                    {winWidth < 430 ? 'Calculator →' : 'Open Calculator →'}
                  </Text>
                </Pressable>
                <Pressable
                  testID="floating-cofm-hide-pill"
                  accessibilityRole="button"
                  accessibilityLabel="Hide COFM overlay from map"
                  onPress={clearCofmFromMap}
                  style={({ pressed }) => [
                    styles.cofmFloatingClearPill,
                    pressed && { opacity: 0.86, transform: [{ scale: 0.97 }] },
                  ]}>
                  <Text style={styles.cofmFloatingClearPillTxt}>Hide ✕</Text>
                </Pressable>
              </View>
            </TacticalGlassView>
          </View>
        ) : null}

        {telemetry.followLabel ? (
          <View style={styles.statusChipWrap}>
            <TacticalGlassView variant="ember" interactive borderRadius={16} contentStyle={styles.statusChipInner}>
              <Text style={styles.statusChipTxt} numberOfLines={1}>
                {`◎ Tracking ${aliasTextForThreatActor(telemetry.followLabel, actor)}`}
              </Text>
              <Pressable
                onPress={() => {
                  triggerHaptic('light');
                  sendEngineCmd({ type: 'UNFOLLOW_UNIT' });
                }}>
                <Text style={styles.statusChipClose}>Release ✕</Text>
              </Pressable>
            </TacticalGlassView>
          </View>
        ) : null}
      </View>

      {/* 1. SCENARIO & 12-COA MATRIX SHEET */}
      {openDrawer === 'scenario' ? (
        <View style={[styles.sheetAnchor, { bottom: dockBottomOffset }]}>
          <TacticalGlassView variant="sheet" borderRadius={24} contentStyle={styles.sheetBody}>
            <View style={styles.sheetHeader}>
              <Text style={styles.sheetKicker}>
                {`12-COA SCENARIO MATRIX · ${activeThreat.actorLabel} · ${telemetry.activeVehCount} VEH`}
              </Text>
              <TacticalPillButton label="Done" onPress={() => setOpenDrawer(null)} />
            </View>
            <ScrollView style={{ maxHeight: 320 }} contentContainerStyle={{ gap: 10 }}>
              <Text style={styles.secLbl}>0. ODIN DATE Opposing Threat Force</Text>
              <View style={styles.wrapRow}>
                <TacticalPillButton
                  label="OLVANA · OPAA"
                  active={actor === 'OLVANA'}
                  ember={actor === 'OLVANA'}
                  onPress={() => setThreatActor('OLVANA')}
                />
                <TacticalPillButton
                  label="DONOVIA · DGF"
                  active={actor === 'DONOVIA'}
                  ember={actor === 'DONOVIA'}
                  onPress={() => setThreatActor('DONOVIA')}
                />
              </View>

              <Text style={styles.secLbl}>1. Attack Corridor</Text>
              <View style={styles.wrapRow}>
                {[
                  ['ECOA1', 'Central · Razish'],
                  ['ECOA2', 'Southern · Whale Gap'],
                  ['ECOA3', 'Northern · Granite Pass'],
                ].map(([id, lbl]) => (
                  <TacticalPillButton
                    key={id}
                    label={lbl}
                    active={activeCorridor === id}
                    onPress={() => {
                      setActiveCorridor(id);
                      sendEngineCmd({ type: 'SET_CORRIDOR', corridor: id });
                    }}
                  />
                ))}
              </View>

              <Text style={styles.secLbl}>
                {actor === 'OLVANA' ? '2. OPAA Operational Posture (ATP 7-100.3)' : '2. Doctrinal Posture (TC 7-100.2)'}
              </Text>
              <View style={styles.wrapRow}>
                {[
                  ['AREA_DEFENSE', actor === 'OLVANA' ? '5-Space Area Defense' : 'Area Defense'],
                  ['MOBILE_DEFENSE', actor === 'OLVANA' ? '5-Space Mobile Defense' : 'Mobile Defense'],
                  ['INTEGRATED_ATTACK', actor === 'OLVANA' ? 'Systems Confrontation Attack' : 'Integrated Attack'],
                  ['DISPERSED_ATTACK', actor === 'OLVANA' ? 'Multi-Seam Dispersed Attack' : 'Dispersed Attack'],
                ].map(([id, lbl]) => (
                  <TacticalPillButton
                    key={id}
                    label={lbl}
                    active={activePosture === id}
                    onPress={() => {
                      setActivePosture(id);
                      sendEngineCmd({ type: 'SET_POSTURE', posture: id });
                    }}
                  />
                ))}
              </View>

              <Text style={styles.secLbl}>
                {actor === 'OLVANA' ? '3. OPAA Combined Arms Battalion (CAB) Variant' : '3. DGF BTG Equipment Variant'}
              </Text>
              <View style={styles.wrapRow}>
                {(['MECH_APC_21', 'MECH_IFV_111', 'MTZD_12', 'TANK_24'] as const).map((id) => {
                  const meta = activeThreat.variantLabels[id];
                  const vPhys = resolveActiveWargamePhysics(actor, id, null, killEw21);
                  const lbl =
                    actor === 'OLVANA'
                      ? `${meta.title} (≤${vPhys.slopeCapDeg}° · ${vPhys.faRangeKm}km/${vPhys.faDwellSec}s)`
                      : meta
                        ? `${meta.title} (${meta.sub})`
                        : id;
                  return (
                    <TacticalPillButton
                      key={id}
                      label={lbl}
                      active={activeVariant === id}
                      onPress={() => {
                        setActiveVariant(id);
                        sendEngineCmd({ type: 'SET_VARIANT', variant: id });
                      }}
                    />
                  );
                })}
              </View>

              <View style={styles.saluteBox}>
                <Text style={styles.saluteRow}>
                  <Text style={styles.saluteK}>Active Variant: </Text>
                  {`${activePhysics.variantTitle} · ${activePhysics.climbLabel} · ${activePhysics.firesLabel}`}
                </Text>
                <Text style={styles.saluteRow}>
                  <Text style={styles.saluteK}>EW & Breach: </Text>
                  {`${activePhysics.ewLabel} · ${activePhysics.breachLabel} · ${activePhysics.c2DragLabel}`}
                </Text>
              </View>

              <Text style={styles.secLbl}>4. Assembly Origin</Text>
              <View style={styles.wrapRow}>
                {[
                  ['NTC_BOX', 'NTC Shoulder AA (323v)'],
                  ['TAA_NORTH', 'Doctrinal TAA North (463v)'],
                ].map(([id, lbl]) => (
                  <TacticalPillButton
                    key={id}
                    label={lbl}
                    active={activeOrigin === id}
                    onPress={() => {
                      setActiveOrigin(id);
                      sendEngineCmd({ type: 'SET_ORIGIN', origin: id });
                    }}
                  />
                ))}
              </View>
            </ScrollView>
          </TacticalGlassView>
        </View>
      ) : null}

      {/* 2. SEARCH, 9 SECTOR BOOKMARKS & 30 LIDAR PASSES SHEET */}
      {openDrawer === 'search' ? (
        <View style={[styles.sheetAnchor, { bottom: dockBottomOffset }]}>
          <TacticalGlassView variant="sheet" borderRadius={24} contentStyle={styles.sheetBody}>
            <View style={styles.sheetHeader}>
              <Text style={styles.sheetKicker}>{`SEARCH, 9 SECTORS, ${S2_CATALOG.passes.length} PASSES & ${(S2_CATALOG.officialOps || []).length} OPS`}</Text>
              <TacticalPillButton label="Close" onPress={() => setOpenDrawer(null)} />
            </View>
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <TextInput
                value={searchText}
                onChangeText={setSearchText}
                placeholder={`Search ${S2_CATALOG.passes.length} passes, ${(S2_CATALOG.officialOps || []).length} OPs/COPs, 43 serials, MGRS…`}
                placeholderTextColor="#b4ad9f"
                style={styles.searchInp}
                returnKeyType="search"
                onSubmitEditing={() => {
                  sendEngineCmd({ type: 'QUICK_SEARCH', query: searchText });
                  setOpenDrawer(null);
                }}
              />
              <TacticalPillButton
                label="Go →"
                ember
                onPress={() => {
                  sendEngineCmd({ type: 'QUICK_SEARCH', query: searchText });
                  setOpenDrawer(null);
                }}
              />
            </View>
            <ScrollView style={{ maxHeight: 270 }} contentContainerStyle={{ gap: 10 }}>
              <Text style={styles.secLbl}>9 Tactical Sector Bookmarks</Text>
              <View style={styles.wrapRow}>
                {SECTOR_BOOKMARKS.map((bm) => (
                  <TacticalPillButton
                    key={bm.id}
                    label={bm.label}
                    onPress={() => {
                      sendEngineCmd({ type: 'FLY_BOOKMARK', bookmark: bm.id });
                      setOpenDrawer(null);
                    }}
                  />
                ))}
              </View>

              <Text style={styles.secLbl}>{`Key Terrain (K1–K${S2_CATALOG.keyTerrain.length} · Tap for 3D Viewshed)`}</Text>
              <View style={styles.wrapRow}>
                {S2_CATALOG.keyTerrain
                  .filter((k) =>
                    !searchText.trim()
                      ? true
                      : `${k.kt_id} ${k.name} ${k.short_name || ''} ${k.mgrs}`
                          .toLowerCase()
                          .includes(searchText.trim().toLowerCase())
                  )
                  .map((k) => (
                    <TacticalPillButton
                      key={k.kt_id}
                      label={`${k.kt_id} ${k.short_name || k.name}`}
                      onPress={() => {
                        setOpenDrawer(null);
                        setLayers((prev) => ({ ...prev, keyTerrain: true }));
                        setSelectedPass(null);
                        setSelectedUnit(null);
                        setSelectedKt(k);
                        sendEngineCmd({ type: 'SET_LAYER', layer: 'keyTerrain', value: true });
                        sendEngineCmd({ type: 'SELECT_KT', ktId: k.kt_id, zoom: 10.5 });
                      }}
                    />
                  ))}
              </View>

              <Text style={styles.secLbl}>{`Official Ghost & Raven OPs & COPs (${(S2_CATALOG.officialOps || []).length} · Tap for 3D Viewshed)`}</Text>
              <View style={styles.wrapRow}>
                {(S2_CATALOG.officialOps || [])
                  .filter((o) =>
                    !searchText.trim()
                      ? o.op_kind === 'NAMED_OP' || o.op_kind === 'COP'
                      : `${o.kt_id} ${o.name} ${o.short_name || ''} ${o.mgrs} ${o.source_map || ''}`
                          .toLowerCase()
                          .includes(searchText.trim().toLowerCase())
                  )
                  .map((o) => (
                    <TacticalPillButton
                      key={o.kt_id}
                      label={o.short_name || o.name}
                      onPress={() => {
                        setOpenDrawer(null);
                        setSelectedPass(null);
                        setSelectedUnit(null);
                        setSelectedNai(null);
                        setSelectedRedTarget(null);
                        setSelectedKt(o);
                        sendEngineCmd({ type: 'SELECT_KT', ktId: o.kt_id, zoom: 11.5 });
                      }}
                    />
                  ))}
              </View>

              <Text style={styles.secLbl}>Standard 60-NAI Catalog (101–512 · Tap to Highlight)</Text>
              <View style={styles.wrapRow}>
                {S2_CATALOG.quadrantNais
                  .filter((n) =>
                    !searchText.trim()
                      ? n.quadrant === '100s' || n.quadrant === '200s'
                      : `${n.nai_code} ${n.name} ${n.mgrs_full} ${n.pir_ref} ${n.short_indicator}`
                          .toLowerCase()
                          .includes(searchText.trim().toLowerCase())
                  )
                  .slice(0, searchText.trim() ? 30 : 12)
                  .map((n) => (
                    <TacticalPillButton
                      key={n.nai_code}
                      label={`${n.nai_code} ${n.name.slice(0, 14)}`}
                      onPress={() => {
                        setOpenDrawer(null);
                        setLayers((prev) => ({ ...prev, nais: true }));
                        setSelectedPass(null);
                        setSelectedKt(null);
                        setSelectedUnit(null);
                        setSelectedRedTarget(null);
                        setNaiSheetTab('brief');
                        setSelectedNai({ record: n, isHot: false, vehCount: 0 });
                        sendEngineCmd({ type: 'SET_LAYER', layer: 'nais', value: true });
                        sendEngineCmd({
                          type: 'SELECT_NAI',
                          naiCode: n.nai_code,
                          zoomTarget: true,
                          zoom: 10.5,
                        });
                      }}
                    />
                  ))}
              </View>

              <Text style={styles.secLbl}>{`${S2_CATALOG.passes.length} Bare-Earth LiDAR Passes (Tap for Route & 3D Sand-Table)`}</Text>
              <View style={styles.wrapRow}>
                {S2_CATALOG.passes
                  .filter((p) =>
                    !searchText.trim()
                      ? true
                      : `${p.name} ${p.short_name} ${p.mgrs_8}`
                          .toLowerCase()
                          .includes(searchText.trim().toLowerCase())
                  )
                  .map((p) => (
                    <TacticalPillButton
                      key={p.id}
                      label={p.short_name || p.name}
                      onPress={() => {
                        setOpenDrawer(null);
                        setSelectedPass(p);
                        sendEngineCmd({ type: 'SELECT_PASS', passId: p.id, zoom: 22 });
                      }}
                    />
                  ))}
              </View>
            </ScrollView>
          </TacticalGlassView>
        </View>
      ) : null}

      {/* 3. FORCES, BATTALIONS, 43 SERIALS, SPACING & GHOST DELTA SHEET */}
      {openDrawer === 'forces' ? (
        <View style={[styles.sheetAnchor, { bottom: dockBottomOffset }]}>
          <TacticalGlassView variant="sheet" borderRadius={24} contentStyle={styles.sheetBody}>
            <View style={styles.sheetHeader}>
              <Text style={styles.sheetKicker}>
                {actor === 'OLVANA' ? 'OPAA FORCES, CABS & ORDER OF MARCH' : 'DGF FORCES, BATTALIONS & ORDER OF MARCH'}
              </Text>
              <TacticalPillButton label="Close" onPress={() => setOpenDrawer(null)} />
            </View>
            <ScrollView style={{ maxHeight: 320 }} contentContainerStyle={{ gap: 10 }}>
              <Text style={styles.secLbl}>
                {actor === 'OLVANA'
                  ? '0. Active OPAA CAB Variant & ATP 7-100.3 Physics'
                  : '0. Active DGF BTG Variant & March Physics'}
              </Text>
              <View style={styles.wrapRow}>
                {(['MECH_APC_21', 'MECH_IFV_111', 'MTZD_12', 'TANK_24'] as const).map((id) => {
                  const meta = activeThreat.variantLabels[id];
                  const vPhys = resolveActiveWargamePhysics(actor, id, null, killEw21);
                  return (
                    <TacticalPillButton
                      key={`forces-var-${id}`}
                      label={`${meta.shortPill} (≤${vPhys.slopeCapDeg}°)`}
                      active={activeVariant === id}
                      onPress={() => {
                        setActiveVariant(id);
                        sendEngineCmd({ type: 'SET_VARIANT', variant: id });
                      }}
                    />
                  );
                })}
              </View>
              <View style={styles.saluteBox}>
                <Text style={styles.saluteRow}>
                  <Text style={styles.saluteK}>{`${activePhysics.variantTitle}: `}</Text>
                  {activePhysics.platformMix}
                </Text>
                <Text style={styles.saluteRow}>
                  <Text style={styles.saluteK}>Mobility & Fires: </Text>
                  {`${activePhysics.climbLabel} · ${activePhysics.firesLabel}`}
                </Text>
                <Text style={styles.saluteRow}>
                  <Text style={styles.saluteK}>EW & Breach: </Text>
                  {`${activePhysics.ewLabel} · ${activePhysics.breachLabel} · ${activePhysics.c2DragLabel}`}
                </Text>
              </View>

              <Text style={styles.secLbl}>1. Echelon Scope & Vehicle Dispersion</Text>
              <View style={styles.wrapRow}>
                {(
                  [
                    ['auto', 'Auto Echelon'],
                    ['1e', actor === 'OLVANA' ? '1st Ech (62nd BDE)' : '1st Ech (21st)'],
                    ['full', 'Full Force (1E+2E)'],
                  ] as const
                ).map(([id, lbl]) => (
                  <TacticalPillButton
                    key={id}
                    label={lbl}
                    active={echelonScope === id}
                    onPress={() => {
                      setEchelonScope(id);
                      sendEngineCmd({ type: 'SET_ECHELON_SCOPE', scope: id });
                    }}
                  />
                ))}
                <TacticalPillButton
                  label="Standard (50m)"
                  active={spacingMode === 'standard'}
                  onPress={() => {
                    setSpacingMode('standard');
                    sendEngineCmd({ type: 'SET_SPACING', spacing: 'standard' });
                  }}
                />
                <TacticalPillButton
                  label="Dispersed (100m)"
                  active={spacingMode === 'dispersed'}
                  onPress={() => {
                    setSpacingMode('dispersed');
                    sendEngineCmd({ type: 'SET_SPACING', spacing: 'dispersed' });
                  }}
                />
              </View>

              <Text style={styles.secLbl}>
                {actor === 'OLVANA' ? '2. Zoom to CAB / Battalion Echelon Hull' : '2. Zoom to Battalion / Echelon Hull'}
              </Text>
              <View style={styles.wrapRow}>
                {(actor === 'OLVANA' ? OLVANA_BATTALION_GROUPS : DONOVIA_BATTALION_GROUPS).map((bn) => (
                  <TacticalPillButton
                    key={bn.id}
                    label={bn.label}
                    onPress={() => {
                      sendEngineCmd({ type: 'ZOOM_BATTALION', bnId: bn.id });
                      setOpenDrawer(null);
                    }}
                  />
                ))}
              </View>

              <Text style={styles.secLbl}>3. Simultaneous Ghost Delta Overlay</Text>
              <View style={styles.wrapRow}>
                {[
                  ['off', 'Ghost Off'],
                  ['ecoa', 'vs Alt COA'],
                  ['posture', 'vs Posture'],
                  ['variant', `vs ${activeThreat.variantLabels.MECH_APC_21.shortPill}`],
                  ['spacing', '50m vs 100m'],
                ].map(([id, lbl]) => (
                  <TacticalPillButton
                    key={id}
                    label={lbl}
                    active={ghostMode === id}
                    onPress={() => {
                      setGhostMode(id);
                      sendEngineCmd({ type: 'SET_GHOST_MODE', ghost: id });
                    }}
                  />
                ))}
              </View>

              <Text style={styles.secLbl}>{`4. Order of March Serials (S01–S${activeThreat.serials.length})`}</Text>
              <View style={styles.wrapRow}>
                {activeThreat.serials.map((s: SerialRecord) => (
                  <TacticalPillButton
                    key={s.id}
                    label={`${s.id} ${aliasTextForThreatActor(s.short || s.name.slice(0, 12), actor)}`}
                    onPress={() => {
                      setOpenDrawer(null);
                      sendEngineCmd({ type: 'SELECT_SERIAL', serialId: s.id });
                    }}
                  />
                ))}
              </View>
            </ScrollView>
          </TacticalGlassView>
        </View>
      ) : null}

      {/* 4. ROLE PRESETS, BASEMAPS, ALL 11 OVERLAYS & SPEED BREADCRUMB TRAILS SHEET */}
      {openDrawer === 'layers' ? (
        <View style={[styles.sheetAnchor, { bottom: dockBottomOffset }]}>
          <TacticalGlassView variant="sheet" borderRadius={24} contentStyle={styles.sheetBody}>
            <View style={styles.sheetHeader}>
              <Text style={styles.sheetKicker}>ROLE PRESETS, GLASS & 17 LAYERS</Text>
              <TacticalPillButton label="Close" onPress={() => setOpenDrawer(null)} />
            </View>
            <ScrollView style={{ maxHeight: 320 }} contentContainerStyle={{ gap: 10 }}>
              {/* Dedicated COFM [A->B] Swath Overlay Toggle / Clear Row */}
              <Pressable
                testID="layers-cofm-swath-row"
                accessibilityRole="button"
                accessibilityLabel={
                  hasActiveCofmOnMap
                    ? 'COFM A to B Swath Overlay Active, Tap to Hide'
                    : 'COFM A to B Swath Overlay Hidden, Tap to Pick on Map'
                }
                onPress={() => {
                  if (hasActiveCofmOnMap) {
                    clearCofmFromMap();
                  } else {
                    activateInteractiveTool('cofm');
                  }
                }}
                style={({ pressed }) => [
                  styles.layersCofmRow,
                  hasActiveCofmOnMap && styles.layersCofmRowActive,
                  pressed && { opacity: 0.9 },
                ]}>
                <View style={{ flex: 1, minWidth: 0, gap: 2 }}>
                  <Text style={styles.layersCofmTitle} numberOfLines={1}>
                    COFM [A→B] Swath Overlay
                  </Text>
                  <Text
                    style={[
                      styles.layersCofmSub,
                      hasActiveCofmOnMap && { color: '#fed7aa' },
                    ]}
                    numberOfLines={1}>
                    {hasActiveCofmOnMap
                      ? mapCofmTransect
                        ? `Active · Tap to Hide (${mapCofmTransect.distKm} km · Crag ${mapCofmTransect.cragPct18}%)`
                        : 'Active · Tap to Hide'
                      : 'Hidden on Map · Tap to Pick [A→B]'}
                  </Text>
                </View>
                <View
                  style={[
                    styles.cofmFloatingClearPill,
                    !hasActiveCofmOnMap && styles.layersCofmPickPill,
                  ]}>
                  <Text style={styles.cofmFloatingClearPillTxt}>
                    {hasActiveCofmOnMap ? 'Hide ✕' : 'Pick [A→B]'}
                  </Text>
                </View>
              </Pressable>

              <Text style={styles.secLbl}>Apple iOS 26 Liquid Glass Material</Text>
              <View style={styles.wrapRow}>
                {(
                  [
                    ['crystal', 'Crystal (Tab Match)'],
                    ['clear', 'Clear Optical Lens'],
                    ['smoked', 'Smoked Dark'],
                  ] as [AppleGlassMode, string][]
                ).map(([id, lbl]) => (
                  <TacticalPillButton
                    key={id}
                    label={lbl}
                    active={appleGlassMode === id}
                    onPress={() => setAppleGlassMode(id)}
                  />
                ))}
              </View>

              <Text style={styles.secLbl}>1. Staff Role View Presets</Text>
              <View style={styles.wrapRow}>
                {[
                  ['clean', 'Clean Brief'],
                  ['vehicles_only', 'Vehicles Only (No Labels)'],
                  ['s2_isr', 'S2 ISR'],
                  ['s3_maneuver', 'S3 Maneuver'],
                  ['fso_fires', 'FSO Fires'],
                  ['ew_ada', 'EW / ADA'],
                ].map(([id, lbl]) => (
                  <TacticalPillButton
                    key={id}
                    label={lbl}
                    active={rolePreset === id}
                    onPress={() => {
                      setRolePreset(id);
                      if (id === 'vehicles_only') {
                        sendEngineCmd({ type: 'APPLY_ROLE_PRESET', preset: 'clean' });
                        const bareOverrides: Partial<typeof layers> = {
                          coPills: false,
                          gates: false,
                          phaseLines: false,
                          hulls: false,
                          axisGuides: false,
                          voaGraphics: false,
                          platoonBps: false,
                          keyTerrain: false,
                          c2Radars: false,
                          nais: false,
                          redPaaNais: false,
                        };
                        (Object.entries(bareOverrides) as [keyof typeof layers, boolean][]).forEach(
                          ([k, v]) => sendEngineCmd({ type: 'SET_LAYER', layer: k, value: v }),
                        );
                        setLayers((prev) => ({ ...prev, ...bareOverrides }));
                      } else {
                        sendEngineCmd({ type: 'APPLY_ROLE_PRESET', preset: id });
                        setLayers((prev) => ({
                          ...prev,
                          coPills: true,
                          gates: true,
                          phaseLines: true,
                          hulls: true,
                          ...(id === 's2_isr' ? { nais: true, mgrsGrid: true } : {}),
                        }));
                      }
                    }}
                  />
                ))}
              </View>

              <Text style={styles.secLbl}>2. Basemap Palette</Text>
              <View style={styles.wrapRow}>
                {(
                  [
                    ['topo', 'Desert Topo'],
                    ['dark', 'Dark TOC'],
                    ['slate', 'Muted Slate'],
                  ] as const
                ).map(([id, lbl]) => (
                  <TacticalPillButton
                    key={id}
                    label={lbl}
                    active={mapStyle === id}
                    onPress={() => {
                      setMapStyle(id);
                      sendEngineCmd({ type: 'SET_MAP_STYLE', style: id });
                    }}
                  />
                ))}
              </View>

              <Text style={styles.secLbl}>3. Map Labels, Tactical Graphics & LiDAR Layers</Text>
              <View style={styles.wrapRow}>
                <TacticalPillButton
                  label="Unit Names"
                  active={layers.coPills}
                  onPress={() => toggleLayer('coPills')}
                />
                <TacticalPillButton
                  label="Pass Labels"
                  active={layers.gates}
                  onPress={() => toggleLayer('gates')}
                />
                <TacticalPillButton
                  label="Phase Lines"
                  active={layers.phaseLines}
                  onPress={() => toggleLayer('phaseLines')}
                />
                <TacticalPillButton
                  label="Unit Hulls"
                  active={layers.hulls}
                  onPress={() => toggleLayer('hulls')}
                />
                <TacticalPillButton
                  label="March Axes"
                  active={layers.axisGuides}
                  onPress={() => toggleLayer('axisGuides')}
                />
                <TacticalPillButton
                  label={`Key Terrain (K1–K${S2_CATALOG.keyTerrain.length})`}
                  active={layers.keyTerrain}
                  onPress={() => toggleLayer('keyTerrain')}
                />
                <TacticalPillButton
                  label="VOA Tactical Graphics"
                  active={layers.voaGraphics}
                  onPress={() => toggleLayer('voaGraphics')}
                />
                <TacticalPillButton
                  label="Platoon Micro-IV BPs"
                  active={layers.platoonBps}
                  onPress={() => toggleLayer('platoonBps')}
                />
                <TacticalPillButton
                  label="2m / 4m HD LiDAR"
                  active={layers.realisticDetail}
                  onPress={() => toggleLayer('realisticDetail')}
                />
                <TacticalPillButton
                  label={aliasTextForThreatActor('C2 & BRM-3K Radars', actor)}
                  active={layers.c2Radars}
                  onPress={() => toggleLayer('c2Radars')}
                />
                <TacticalPillButton
                  label="Standard 60-NAI"
                  active={layers.nais}
                  onPress={() => toggleLayer('nais')}
                />
                <TacticalPillButton
                  label="Red PAAs & E-NAIs"
                  active={layers.redPaaNais}
                  onPress={() => toggleLayer('redPaaNais')}
                />
                <TacticalPillButton
                  label="81st ISV >18° Crags"
                  active={layers.isvEdge}
                  onPress={() => toggleLayer('isvEdge')}
                />
                <TacticalPillButton
                  label="Fog of War"
                  active={layers.fogOfWar}
                  onPress={() => toggleLayer('fogOfWar')}
                />
                <TacticalPillButton
                  label="5 Northern Doors"
                  active={layers.entryDoors}
                  onPress={() => toggleLayer('entryDoors')}
                />
                <TacticalPillButton
                  label="NTC Box / Border"
                  active={layers.ntcBoxBounds}
                  onPress={() => toggleLayer('ntcBoxBounds')}
                />
                <TacticalPillButton
                  label="MGRS Grid"
                  active={layers.mgrsGrid}
                  onPress={() => toggleLayer('mgrsGrid')}
                />
              </View>

              <Text style={styles.secLbl}>4. Speed-Colored Breadcrumb Trails</Text>
              <View style={styles.wrapRow}>
                {(
                  [
                    [0, 'Trails Off'],
                    [15, '15 min'],
                    [60, '60 min'],
                    ['full', 'Full Route'],
                  ] as const
                ).map(([val, lbl]) => (
                  <TacticalPillButton
                    key={String(val)}
                    label={lbl}
                    active={trailMin === val}
                    onPress={() => {
                      setTrailMin(val);
                      sendEngineCmd({ type: 'SET_TRAIL_MIN', minutes: val });
                    }}
                  />
                ))}
              </View>
            </ScrollView>
          </TacticalGlassView>
        </View>
      ) : null}

      {/* 5. WARGAME SANDBOX, INTERACTIVE LOS/SPOTREP TOOLS, FASCAM, OPS, BDA & FLOT SHEET */}
      {openDrawer === 'wargame' ? (
        <View style={[styles.sheetAnchor, { bottom: dockBottomOffset }]}>
          <TacticalGlassView variant="sheet" borderRadius={24} contentStyle={styles.sheetBody}>
            <View style={styles.sheetHeader}>
              <Text style={styles.sheetKicker}>WARGAME SANDBOX, LOS, SPOTREP & FASCAM</Text>
              <TacticalPillButton label="Close" onPress={() => setOpenDrawer(null)} />
            </View>
            <ScrollView style={{ maxHeight: 330 }} contentContainerStyle={{ gap: 10 }}>
              <View style={styles.saluteBox}>
                <Text style={styles.saluteRow}>
                  <Text style={styles.saluteK}>
                    {actor === 'OLVANA' ? 'ATP 7-100.3 Engine: ' : 'TC 7-100.2 Engine: '}
                  </Text>
                  {`${activePhysics.shortPill} · ${activePhysics.climbLabel} · ${activePhysics.firesLabel}`}
                </Text>
                <Text style={styles.saluteRow}>
                  <Text style={styles.saluteK}>EW / Breach / C2: </Text>
                  {`${activePhysics.ewLabel} · ${activePhysics.breachLabel} · ${activePhysics.c2DragLabel}`}
                </Text>
              </View>

              <Text style={styles.secLbl}>1. Interactive Map-Tap & LOS Tools</Text>
              <View style={styles.wrapRow}>
                <TacticalPillButton
                  label="LOS Caliper"
                  active={activeMapTool === 'measure'}
                  onPress={() => activateInteractiveTool('measure')}
                />
                <TacticalPillButton
                  label="Tap OP (6km)"
                  active={activeMapTool === 'op'}
                  onPress={() => activateInteractiveTool('op')}
                />
                <TacticalPillButton
                  label="Tap FASCAM"
                  active={activeMapTool === 'fascam'}
                  onPress={() => activateInteractiveTool('fascam')}
                />
                <TacticalPillButton
                  label="Enemy SPOTREP"
                  active={activeMapTool === 'spotrep'}
                  onPress={() => activateInteractiveTool('spotrep')}
                />
                <TacticalPillButton
                  label="Drop ISV Javelin"
                  active={activeMapTool === 'jav'}
                  onPress={() => activateInteractiveTool('jav')}
                />
                <TacticalPillButton
                  label="Audit Blue CP"
                  active={activeMapTool === 'cp'}
                  onPress={() => activateInteractiveTool('cp')}
                />
                <TacticalPillButton
                  label="COFM [A→B] Swath"
                  active={activeMapTool === 'cofm'}
                  ember={activeMapTool === 'cofm'}
                  onPress={() => activateInteractiveTool('cofm')}
                />
                <TacticalPillButton
                  label="4-Step COFM Calculator →"
                  ember
                  onPress={() => {
                    setOpenDrawer(null);
                    openCofmWargame({ step: 1 });
                  }}
                />
              </View>

              <Text style={styles.secLbl}>2. 81st MBCT (ISV) Asymmetric Sensors</Text>
              <View style={styles.wrapRow}>
                <TacticalPillButton
                  label={mfrcTlsOn ? '✓ MFRC + TLS-BCT Active' : 'Deploy MFRC + TLS-BCT'}
                  active={mfrcTlsOn}
                  onPress={() => {
                    const next = !mfrcTlsOn;
                    setMfrcTlsOn(next);
                    sendEngineCmd({ type: 'TOGGLE_MFRC_TLS', value: next });
                  }}
                />
                <TacticalPillButton
                  label={blueSentinelsOn ? '✓ Blue Sentinels On' : 'Paired Blue Sentinels'}
                  active={blueSentinelsOn}
                  onPress={() => {
                    const next = !blueSentinelsOn;
                    setBlueSentinelsOn(next);
                    sendEngineCmd({ type: 'SET_BLUE_SENTINELS', value: next });
                  }}
                />
              </View>

              <Text style={styles.secLbl}>
                {actor === 'OLVANA'
                  ? `3. Quick 155mm FASCAM (${activePhysics.breachDelayMin}m GSL-130 Breach)`
                  : `3. Quick 155mm FASCAM (4-Hr Block · ${activePhysics.breachDelayMin}m Breach)`}
              </Text>
              <View style={styles.wrapRow}>
                {[
                  ['PASS_GRANITE_K6', 'Granite Pass'],
                  ['PASS_ALPHA', 'Alpha Pass'],
                  ['PASS_GOLD', 'Gold Pass'],
                  ['PASS_BARIUM', 'Barium Pass'],
                  ['PASS_WHALE_K4', 'Whale Gap'],
                ].map(([pid, lbl]) => (
                  <TacticalPillButton
                    key={pid}
                    label={lbl}
                    onPress={() => {
                      sendEngineCmd({ type: 'DROP_FASCAM', passId: pid });
                      setOpenDrawer(null);
                    }}
                  />
                ))}
              </View>

              <Text style={styles.secLbl}>4. Quick 81st Overwatch OP (180-Ray DEM Viewshed)</Text>
              <View style={styles.wrapRow}>
                {(
                  [
                    ['K8 CHOD Hill', 541680, 3910060],
                    ['K2 Crash Hill', 537340, 3906620],
                    ['K4 Whale Shoulders', 547160, 3898480],
                  ] as const
                ).map(([lbl, ux, uy]) => (
                  <TacticalPillButton
                    key={lbl}
                    label={lbl}
                    onPress={() => {
                      sendEngineCmd({ type: 'DROP_OP', x: ux, y: uy, label: lbl, zoom: 11.5 });
                      setOpenDrawer(null);
                    }}
                  />
                ))}
              </View>

              <Text style={styles.secLbl}>
                {actor === 'OLVANA'
                  ? `5. Live BDA & ICP/INEW Paralysis (1E ${bdaEch1}% · 2E ${bdaEch2}%)`
                  : `5. Live BDA & EW Kill-Chain (1E ${bdaEch1}% · 2E ${bdaEch2}%)`}
              </Text>
              <View style={styles.wrapRow}>
                {[100, 75, 50, 25].map((pct) => (
                  <TacticalPillButton
                    key={`e1_${pct}`}
                    label={`1E ${pct}%`}
                    active={bdaEch1 === pct}
                    onPress={() => {
                      setBdaEch1(pct);
                      sendEngineCmd({ type: 'SET_BDA', ech1: pct, ech2: bdaEch2 });
                    }}
                  />
                ))}
                {[100, 75, 50, 25].map((pct) => (
                  <TacticalPillButton
                    key={`e2_${pct}`}
                    label={`2E ${pct}%`}
                    active={bdaEch2 === pct}
                    onPress={() => {
                      setBdaEch2(pct);
                      sendEngineCmd({ type: 'SET_BDA', ech1: bdaEch1, ech2: pct });
                    }}
                  />
                ))}
                <TacticalPillButton
                  label={
                    actor === 'OLVANA'
                      ? killEw21
                        ? `✓ 62nd ICP/INEW Killed (${activePhysics.ewKillDrag.toFixed(2)}× · 8→28m)`
                        : `Kill 62nd ICP / CSZ-181 INEW (${activePhysics.ewRadiusKm}km)`
                      : killEw21
                        ? `✓ 21st EW Killed (${activePhysics.ewKillDrag.toFixed(2)}× Drag)`
                        : `Kill 21st EW Dome (${activePhysics.ewRadiusKm}km)`
                  }
                  active={killEw21}
                  onPress={() => {
                    const next = !killEw21;
                    setKillEw21(next);
                    sendEngineCmd({ type: 'SET_KILL_EW', value: next });
                  }}
                />
              </View>

              <Text style={styles.secLbl}>6. 81st Blue FLOT & Enemy Mission Focus</Text>
              <View style={styles.wrapRow}>
                {[
                  ['off', 'FLOT Off'],
                  ['FLOT_RUBA_LANGFORD', 'RUBA'],
                  ['FLOT_WHALE_SOUTH', 'Whale S'],
                  ['FLOT_HIDDEN_TIEFORT', 'Hidden Vly'],
                  ['FLOT_RAZISH_CENTRAL', 'Razish'],
                  ['FLOT_GRANITE_BARASU', 'Granite'],
                ].map(([fid, lbl]) => (
                  <TacticalPillButton
                    key={fid}
                    label={lbl}
                    active={blueFlot === fid}
                    onPress={() => {
                      setBlueFlot(fid);
                      sendEngineCmd({ type: 'SET_BLUE_FLOT', flotId: fid });
                    }}
                  />
                ))}
                <TacticalPillButton
                  label="Terrain-Focused"
                  active={missionFocus === 'terrain'}
                  onPress={() => {
                    setMissionFocus('terrain');
                    sendEngineCmd({ type: 'SET_MISSION_FOCUS', focus: 'terrain' });
                  }}
                />
                <TacticalPillButton
                  label="Force-Focused"
                  active={missionFocus === 'force'}
                  onPress={() => {
                    setMissionFocus('force');
                    sendEngineCmd({ type: 'SET_MISSION_FOCUS', focus: 'force' });
                  }}
                />
              </View>

              <TacticalPillButton
                label="Reset All Sandbox Obstacles, OPs, Tools & BDA"
                onPress={() => {
                  setBdaEch1(100);
                  setBdaEch2(100);
                  setKillEw21(false);
                  setBlueFlot('off');
                  setMfrcTlsOn(false);
                  setBlueSentinelsOn(false);
                  clearCofmFromMap();
                  setActiveMapTool(null);
                  sendEngineCmd({ type: 'CLEAR_MEASURE_AND_SPOT', clearCofm: true });
                  sendEngineCmd({ type: 'TOGGLE_MFRC_TLS', value: false });
                  sendEngineCmd({ type: 'SET_BLUE_SENTINELS', value: false });
                  sendEngineCmd({ type: 'CLEAR_SANDBOX' });
                }}
              />
            </ScrollView>
          </TacticalGlassView>
        </View>
      ) : null}

      {/* 6. MAREY TIME-SPACE DIAGRAM & DEFILE GATE ACCORDION CONTROL BAR (sits cleanly above #mareyWrap!) */}
      {openDrawer === 'marey' ? (
        <View style={[styles.sheetAnchor, { bottom: dockBottomOffset + 214 }]}>
          <TacticalGlassView variant="crystal" interactive borderRadius={20} contentStyle={styles.mareyCtrlRow}>
            <TacticalPillButton
              label="Marey Time-Space"
              active={mareyMode === 'marey'}
              onPress={() => {
                setMareyMode('marey');
                sendEngineCmd({ type: 'SET_MAREY_MODE', mode: 'marey' });
              }}
              style={{ flex: 1 }}
            />
            <TacticalPillButton
              label="Gate Accordion"
              active={mareyMode === 'accordion'}
              onPress={() => {
                setMareyMode('accordion');
                sendEngineCmd({ type: 'SET_MAREY_MODE', mode: 'accordion' });
              }}
              style={{ flex: 1 }}
            />
            <TacticalPillButton label="✕" onPress={() => setOpenDrawer(null)} />
          </TacticalGlassView>
        </View>
      ) : null}

      {/* 7. STORY 8-BEAT GUIDED S2 BRIEFING READER BOARD */}
      {openDrawer === 'story' ? (
        <View style={[styles.sheetAnchor, { bottom: dockBottomOffset }]}>
          <TacticalGlassView variant="sheet" borderRadius={24} contentStyle={styles.sheetBody}>
            <View style={styles.sheetHeader}>
              <View style={{ flex: 1, minWidth: 0, overflow: 'hidden', paddingRight: 4 }}>
                <TacticalBadge label={telemetry.storyBeat.beatPill || 'S2 BRIEFING BEAT'} tone="amber" />
              </View>
              <View style={{ flexDirection: 'row', gap: 5 }}>
                <TacticalPillButton
                  label="‹ Prev"
                  onPress={() => sendEngineCmd({ type: 'STEP_READER_BEAT', delta: -1 })}
                />
                <TacticalPillButton
                  label="Next ›"
                  ember
                  onPress={() => sendEngineCmd({ type: 'STEP_READER_BEAT', delta: 1 })}
                />
                <TacticalPillButton label="✕" onPress={() => setOpenDrawer(null)} />
              </View>
            </View>
            <Text style={styles.storyTitle}>
              {aliasTextForThreatActor(telemetry.storyBeat.title, actor)}
            </Text>
            <Text style={styles.storyNarrative} numberOfLines={4}>
              {aliasTextForThreatActor(telemetry.storyBeat.narrative, actor)}
            </Text>
            {telemetry.storyBeat.pointers?.length ? (
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
                {telemetry.storyBeat.pointers.map((pt) => (
                  <TacticalPillButton
                    key={pt.idx}
                    label={aliasTextForThreatActor(pt.label, actor)}
                    onPress={() => sendEngineCmd({ type: 'FOCUS_READER_POINTER', idx: pt.idx })}
                  />
                ))}
              </ScrollView>
            ) : null}
          </TacticalGlassView>
        </View>
      ) : null}

      {/* 8. LIVE TELEMETRY, GEODETIC MGRS & SYMBOLOGY LEGEND SHEET */}
      {openDrawer === 'telemetry' ? (
        <View style={[styles.sheetAnchor, { bottom: dockBottomOffset }]}>
          <TacticalGlassView variant="sheet" borderRadius={24} contentStyle={styles.sheetBody}>
            <View style={styles.sheetHeader}>
              <Text style={styles.sheetKicker}>{`LIVE TELEMETRY · ${activeThreat.actorLabel} · SYMBOLOGY`}</Text>
              <TacticalPillButton label="Close" onPress={() => setOpenDrawer(null)} />
            </View>
            <View style={styles.saluteBox}>
              <Text style={styles.saluteRow}>
                <Text style={styles.saluteK}>Center Grid & DEM: </Text>
                {telemetry.geodeticText}
              </Text>
              <Text style={styles.saluteRow}>
                <Text style={styles.saluteK}>Active Force & Clock: </Text>
                {`${telemetry.activeVehCount} Active Vehicles · ${telemetry.clockText} · ${telemetry.fps} FPS`}
              </Text>
              <Text style={styles.saluteRow}>
                <Text style={styles.saluteK}>Active Physics: </Text>
                {`${activePhysics.climbLabel} · ${activePhysics.firesLabel} · ${activePhysics.ewLabel} · ${activePhysics.breachLabel}`}
              </Text>
            </View>
            <Text style={styles.secLbl}>Doctrinal Force & Position Symbology</Text>
            <View style={styles.wrapRow}>
              <TacticalBadge
                label={actor === 'OLVANA' ? '● Tank (ZTZ-99A / ZTQ-15)' : '● Tank (T-90/T-80)'}
                tone="crimson"
              />
              <TacticalBadge
                label={actor === 'OLVANA' ? '● APC / IFV (ZBL-08 / ZBD-04A)' : '● APC / IFV (BTR/BMP)'}
                tone="amber"
              />
              <TacticalBadge
                label={actor === 'OLVANA' ? '● Recon / CSK-181' : '● Recon / BRM-3K'}
                tone="purple"
              />
              <TacticalBadge
                label={actor === 'OLVANA' ? '● PCL-181 / HQ-17A / EW' : '● FA / SHORAD / EW'}
                tone="cyan"
              />
              <TacticalBadge
                label={actor === 'OLVANA' ? '▲ Dismount / HJ-12 ATGM' : '▲ Dismount Inf / ATGM'}
                tone="emerald"
              />
              <TacticalBadge label="◆ Defile Pass / Gate" tone="neutral" />
              <TacticalBadge label={`⬡ Key Terrain (K1–K${S2_CATALOG.keyTerrain.length})`} tone="purple" />
            </View>
          </TacticalGlassView>
        </View>
      ) : null}

      {/* MINIMIZED APPLE LIQUID GLASS PEEK BAR (Keeps active viewshed / route / NAI highlight on map!) */}
      {hasSelectionSheet && sheetMinimized ? (
        <View style={[styles.sheetAnchor, { bottom: dockBottomOffset }]}>
          <TacticalGlassView variant="sheet" borderRadius={24} contentStyle={styles.peekBarBody}>
            <View
              style={styles.peekTextHit}
              accessibilityRole="button"
              accessibilityLabel="Expand selection card"
              onStartShouldSetResponder={() => true}
              onMoveShouldSetResponder={() => true}
              onResponderGrant={(e) => {
                sheetGrabStartYRef.current = e.nativeEvent.pageY;
              }}
              onResponderRelease={(e) => {
                const dy = e.nativeEvent.pageY - sheetGrabStartYRef.current;
                if (dy < -10 || Math.abs(dy) < 10) {
                  expandSelectionSheet();
                }
              }}>
              <Text style={styles.peekTitle} numberOfLines={1}>
                {selectedKt
                  ? selectedKt.op_kind
                    ? selectedKt.short_name || selectedKt.name
                    : `${selectedKt.kt_id} — ${selectedKt.short_name || selectedKt.name}`
                  : selectedPass
                    ? selectedPass.short_name || selectedPass.name
                    : selectedNai
                      ? `★ ${selectedNai.record.nai_code} — ${selectedNai.record.name}`
                      : selectedRedTarget
                        ? `★ ${selectedRedTarget.raw.code || selectedRedTarget.raw.id} — ${aliasTextForThreatActor(selectedRedTarget.raw.name || '', actor)}`
                        : selectedUnit
                          ? aliasTextForThreatActor(selectedUnit.header, actor)
                          : ''}
              </Text>
              <Text style={styles.peekSub} numberOfLines={1}>
                {selectedKt
                  ? `${selectedKt.mgrs.replace(/^11S\s+/, '')} · ${Math.round(selectedKt.elev_m)}m · Expand ▴`
                  : selectedPass
                    ? `${selectedPass.mgrs_8.replace(/^11S\s+/, '')} · ${Math.round(selectedPass.saddle_elev_m)}m · Expand ▴`
                    : selectedNai
                      ? `${selectedNai.record.mgrs_full.replace(/^11S\s+/, '')} · ${selectedNai.record.pir_ref} · Expand ▴`
                      : selectedRedTarget
                        ? `${(selectedRedTarget.raw.mgrs || 'Red Target').replace(/^11S\s+/, '')} · Expand ▴`
                        : selectedUnit
                          ? `${selectedUnit.mgrs.replace(/^11S\s+/, '')} · ${selectedUnit.speedKmh} km/h · Expand ▴`
                          : ''}
              </Text>
            </View>

            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
              {selectedKt ? (
                <TacticalPillButton
                  label="Drop OP"
                  onPress={() =>
                    sendEngineCmd({
                      type: 'DROP_OP',
                      x: selectedKt.x,
                      y: selectedKt.y,
                      label: selectedKt.op_kind
                        ? selectedKt.short_name || selectedKt.name
                        : `${selectedKt.kt_id} ${selectedKt.short_name || selectedKt.name}`,
                      zoom: 10.5,
                    })
                  }
                />
              ) : selectedPass ? (
                <TacticalPillButton
                  label="FASCAM"
                  onPress={() =>
                    sendEngineCmd({
                      type: 'DROP_FASCAM',
                      passId: selectedPass.id,
                      silentNative: true,
                    })
                  }
                />
              ) : selectedNai ? (
                <TacticalPillButton
                  label="Dossier"
                  onPress={() => {
                    studyFocusState.naiCode = selectedNai.record.nai_code;
                    studyFocusState.naiItemKey = null;
                    studyFocusState.quizDomain = null;
                    router.navigate('/nais');
                  }}
                />
              ) : null}

              <TacticalPillButton label="▴" ember onPress={expandSelectionSheet} />
              <TacticalPillButton label="✕" onPress={clearActiveSelection} />
            </View>
          </TacticalGlassView>
        </View>
      ) : null}

      {/* NATIVE APPLE LIQUID GLASS KEY TERRAIN (K1–K17 & 28 OPS) 3D VIEWSHED & STANDOFF SHEET */}
      {selectedKt && !sheetMinimized ? (
        <View style={[styles.sheetAnchor, { bottom: dockBottomOffset }]}>
          <TacticalGlassView variant="sheet" borderRadius={24} contentStyle={styles.sheetBody}>
            {renderSelectionGrabber()}
            <View style={styles.sheetHeader}>
              <View style={{ flex: 1, gap: 3 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                  <TacticalBadge
                    label={
                      selectedKt.op_kind
                        ? `${selectedKt.op_kind === 'COP' ? 'COMBAT OUTPOST' : 'OFFICIAL OP'} · ${(selectedKt.source_map || 'GHOST & RAVEN').toUpperCase()}`
                        : `${selectedKt.tier_label || (selectedKt.decisive ? 'DECISIVE TERRAIN' : 'KEY TERRAIN')}${selectedKt.score_100 !== undefined ? ` · ${selectedKt.score_100.toFixed(1)}/100` : ''}`
                    }
                    tone={
                      selectedKt.op_kind
                        ? selectedKt.op_kind === 'COP'
                          ? 'cyan'
                          : 'emerald'
                        : selectedKt.tier === 'DECISIVE'
                          ? 'purple'
                          : selectedKt.tier === 'CONDITIONAL'
                            ? 'neutral'
                            : 'amber'
                    }
                  />
                  <Pressable
                    onPress={() => {
                      triggerHaptic('light');
                      Share.share({ message: `${selectedKt.name} — ${selectedKt.mgrs}` }).catch(
                        () => {}
                      );
                    }}>
                    <TacticalBadge label={`${selectedKt.mgrs} · ${Math.round(selectedKt.elev_m)}m ⎘`} tone="cyan" />
                  </Pressable>
                </View>
                <Text style={styles.passTitle}>
                  {selectedKt.op_kind ? selectedKt.name : `${selectedKt.kt_id} — ${selectedKt.name}`}
                </Text>
              </View>
              <View style={styles.sheetHdrActions}>
                <TacticalPillButton label="▾" onPress={minimizeSelectionSheet} />
                <TacticalPillButton label="✕" onPress={clearActiveSelection} />
              </View>
            </View>

            <View style={{ flexDirection: 'row', gap: 6 }}>
              <TacticalPillButton
                label="3D Overwatch"
                active={ktTab3d === '3d'}
                onPress={() => setKtTab3d('3d')}
                style={{ flex: 1 }}
              />
              <TacticalPillButton
                label="360° Rose"
                active={ktTab3d === 'rose'}
                onPress={() => setKtTab3d('rose')}
                style={{ flex: 1 }}
              />
              {!selectedKt.op_kind ? (
                <TacticalPillButton
                  label="Why Key/Dec"
                  active={ktTab3d === 'rubric'}
                  onPress={() => setKtTab3d('rubric')}
                  style={{ flex: 1 }}
                />
              ) : null}
            </View>

            {ktTab3d === '3d' || (selectedKt.op_kind && ktTab3d === 'rubric') ? (
              <KeyTerrain3dSandTableEmbed ktId={selectedKt.kt_id} height={214} defaultOrbitActive />
            ) : ktTab3d === 'rose' ? (
              <NativeKeyTerrainViewshedSvg kt={selectedKt} />
            ) : (
              <View style={{ gap: 6 }}>
                <NativeKeyTerrainRubricSvg kt={selectedKt} />
                {selectedKt.why_classification ? (
                  <Text style={styles.saluteRow} numberOfLines={3}>
                    {aliasTextForThreatActor(selectedKt.why_classification, actor)}
                  </Text>
                ) : null}
              </View>
            )}

            <View style={styles.actionRow}>
              <TacticalPillButton
                label="Zoom 12×"
                style={{ flex: 0.78 }}
                onPress={() => {
                  setSheetMinimized(true);
                  sendEngineCmd({
                    type: 'SELECT_KT',
                    ktId: selectedKt.kt_id,
                    zoom: 13.0,
                    silentNative: true,
                  });
                }}
              />
              <TacticalPillButton
                label="Drop 6km OP"
                ember
                style={{ flex: 0.95 }}
                onPress={() => {
                  setSheetMinimized(true);
                  sendEngineCmd({
                    type: 'DROP_OP',
                    x: selectedKt.x,
                    y: selectedKt.y,
                    label: selectedKt.op_kind
                      ? selectedKt.short_name || selectedKt.name
                      : `${selectedKt.kt_id} ${selectedKt.short_name || selectedKt.name}`,
                    zoom: 10.5,
                  });
                }}
              />
              <TacticalPillButton
                label="COFM →"
                style={{ flex: 0.72 }}
                onPress={() => {
                  const azRad = ((selectedKt.overwatch_az_deg ?? 90) * Math.PI) / 180;
                  const tgt = selectedKt.controlled_targets?.[0];
                  const bx = tgt ? tgt.xy[0] : selectedKt.x + Math.sin(azRad) * 2200;
                  const by = tgt ? tgt.xy[1] : selectedKt.y + Math.cos(azRad) * 2200;
                  openCofmWargame({
                    origin: makeCofmPointFromUtm(
                      selectedKt.x,
                      selectedKt.y,
                      selectedKt.op_kind ? selectedKt.name : `${selectedKt.kt_id} ${selectedKt.short_name || selectedKt.name}`,
                      `KT:${selectedKt.kt_id}`,
                      selectedKt.mgrs,
                      selectedKt.elev_m,
                    ),
                    objective: makeCofmPointFromUtm(bx, by, tgt?.label || `${selectedKt.short_name || selectedKt.kt_id} EA`),
                    title: `Turn 1 · ${selectedKt.kt_id} Overwatch`,
                  });
                }}
              />
              <TacticalPillButton
                label="Dossier →"
                style={{ flex: 0.85 }}
                onPress={() => {
                  if (selectedKt.op_kind) {
                    studyFocusState.opId = selectedKt.kt_id;
                    studyFocusState.ktId = null;
                  } else {
                    studyFocusState.ktId = selectedKt.kt_id;
                    studyFocusState.opId = null;
                  }
                  studyFocusState.passId = null;
                  studyFocusState.quizDomain = null;
                  router.navigate('/terrain');
                }}
              />
            </View>
          </TacticalGlassView>
        </View>
      ) : null}

      {/* NATIVE APPLE LIQUID GLASS PASS ROUTE & 3D SAND-TABLE SHEET */}
      {selectedPass && !sheetMinimized ? (
        <View style={[styles.sheetAnchor, { bottom: dockBottomOffset }]}>
          <TacticalGlassView variant="sheet" borderRadius={24} contentStyle={styles.sheetBody}>
            {renderSelectionGrabber()}
            <View style={styles.sheetHeader}>
              <View style={{ flex: 1, gap: 3 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                  <TacticalBadge
                    label={selectedPass.mobility_class.replace(/_/g, ' ')}
                    tone="amber"
                  />
                  <Pressable
                    onPress={() => {
                      triggerHaptic('light');
                      Share.share({ message: `${selectedPass.name} — ${selectedPass.mgrs_8}` }).catch(() => {});
                    }}>
                    <TacticalBadge label={`${selectedPass.mgrs_8} ⎘`} tone="cyan" />
                  </Pressable>
                </View>
                <Text style={styles.passTitle}>{selectedPass.name}</Text>
              </View>
              <View style={styles.sheetHdrActions}>
                <TacticalPillButton label="▾" onPress={minimizeSelectionSheet} />
                <TacticalPillButton label="✕" onPress={clearActiveSelection} />
              </View>
            </View>

            <View style={{ flexDirection: 'row', gap: 6 }}>
              <TacticalPillButton
                label="3D Isometric Sand-Table"
                active={passTab3d === '3d'}
                onPress={() => setPassTab3d('3d')}
                style={{ flex: 1 }}
              />
              <TacticalPillButton
                label="Local A–A′ Profile"
                active={passTab3d === 'xsec'}
                onPress={() => setPassTab3d('xsec')}
                style={{ flex: 1 }}
              />
            </View>

            {passTab3d === '3d' ? (
              <Pass3dSandTableEmbed passId={selectedPass.id} height={214} defaultOrbitActive />
            ) : (
              <NativePassCrossSectionSvg pass={selectedPass} />
            )}

            <View style={styles.actionRow}>
              <TacticalPillButton
                label="View Route"
                style={{ flex: 0.82 }}
                onPress={() => {
                  setSheetMinimized(true);
                  sendEngineCmd({ type: 'SELECT_PASS', passId: selectedPass.id, zoom: 22, hideSheet: true });
                }}
              />
              <TacticalPillButton
                label="Drop FASCAM"
                ember
                style={{ flex: 0.95 }}
                onPress={() => {
                  setSheetMinimized(true);
                  sendEngineCmd({ type: 'DROP_FASCAM', passId: selectedPass.id, silentNative: true });
                }}
              />
              <TacticalPillButton
                label="COFM →"
                style={{ flex: 0.72 }}
                onPress={() => {
                  const az = ((selectedPass.corridor_azimuth_deg || 180) * Math.PI) / 180;
                  const sx = selectedPass.true_saddle_xy[0];
                  const sy = selectedPass.true_saddle_xy[1];
                  const flankOff = Math.max(450, Math.min(1100, (selectedPass.throat_width_18deg_m || 250) * 1.4));
                  openCofmWargame({
                    origin: makeCofmPointFromUtm(
                      sx + Math.cos(az) * flankOff,
                      sy - Math.sin(az) * flankOff,
                      `${selectedPass.short_name || selectedPass.name} Flank Crag`,
                    ),
                    objective: makeCofmPointFromUtm(
                      sx,
                      sy,
                      selectedPass.short_name || selectedPass.name,
                      `PASS:${selectedPass.id}`,
                      selectedPass.mgrs_8,
                      selectedPass.saddle_elev_m,
                    ),
                    title: `Turn 1 · ${selectedPass.short_name || selectedPass.name}`,
                  });
                }}
              />
              <TacticalPillButton
                label="Dossier →"
                style={{ flex: 0.85 }}
                onPress={() => {
                  studyFocusState.passId = selectedPass.id;
                  studyFocusState.quizDomain = null;
                  router.navigate('/terrain');
                }}
              />
            </View>
          </TacticalGlassView>
        </View>
      ) : null}

      {/* NATIVE APPLE LIQUID GLASS UNIT / VEHICLE SALUTE SHEET */}
      {selectedUnit && !sheetMinimized ? (
        <View style={[styles.sheetAnchor, { bottom: dockBottomOffset }]}>
          <TacticalGlassView variant="sheet" borderRadius={24} contentStyle={styles.sheetBody}>
            {renderSelectionGrabber()}
            <View style={styles.sheetHeader}>
              <View style={{ flex: 1, gap: 2 }}>
                <TacticalBadge
                  label={aliasTextForThreatActor(
                    selectedUnit.phasePill || `${activeThreat.actorLabel} MARCH SERIAL`,
                    actor
                  )}
                  tone="crimson"
                />
                <Text style={styles.passTitle} numberOfLines={1}>
                  {aliasTextForThreatActor(selectedUnit.header, actor)}
                </Text>
                <Text style={styles.unitMeta} numberOfLines={1}>
                  {`${selectedUnit.mgrs} · ${selectedUnit.elevM}m / ${selectedUnit.slopeDeg}° · ${selectedUnit.speedKmh} km/h`}
                </Text>
              </View>
              <View style={styles.sheetHdrActions}>
                <TacticalPillButton label="▾" onPress={minimizeSelectionSheet} />
                <TacticalPillButton label="✕" onPress={clearActiveSelection} />
              </View>
            </View>

            <View style={styles.saluteBox}>
              {selectedUnit.disposition ? (
                <Text style={styles.saluteRow}>
                  <Text style={styles.saluteK}>Disposition: </Text>
                  {aliasTextForThreatActor(selectedUnit.disposition, actor)}
                </Text>
              ) : null}
              {selectedUnit.immediateTask ? (
                <Text style={styles.saluteRow}>
                  <Text style={styles.saluteK}>Action Now: </Text>
                  {aliasTextForThreatActor(selectedUnit.immediateTask, actor)}
                </Text>
              ) : null}
              {selectedUnit.purpose ? (
                <Text style={styles.saluteRow}>
                  <Text style={styles.saluteK}>Purpose: </Text>
                  {aliasTextForThreatActor(selectedUnit.purpose, actor)}
                </Text>
              ) : null}
            </View>

            <View style={styles.actionRow}>
              <TacticalPillButton
                label="Zoom Extent"
                style={{ flex: 0.92 }}
                onPress={() => {
                  setSheetMinimized(true);
                  sendEngineCmd({
                    type: 'ZOOM_UNIT_EXTENT',
                    unitId: selectedUnit.unitId,
                    pltId: selectedUnit.pltId || null,
                  });
                }}
              />
              {(() => {
                const aliasedHeader = aliasTextForThreatActor(selectedUnit.header, actor);
                const aliasedFollow = telemetry.followLabel
                  ? aliasTextForThreatActor(telemetry.followLabel, actor)
                  : '';
                const isLockedHere = Boolean(
                  telemetry.followLabel &&
                    selectedUnit.header &&
                    (telemetry.followLabel.slice(0, 14) === selectedUnit.header.slice(0, 14) ||
                      aliasedFollow.slice(0, 14) === aliasedHeader.slice(0, 14))
                );
                return (
                  <TacticalPillButton
                    label={isLockedHere ? '✓ Tracking' : '◎ Track'}
                    active={isLockedHere}
                    style={{ flex: 0.86 }}
                    onPress={() => {
                      if (isLockedHere) {
                        triggerHaptic('light');
                        sendEngineCmd({ type: 'UNFOLLOW_UNIT' });
                      } else {
                        triggerHaptic('success');
                        sendEngineCmd({
                          type: 'FOLLOW_UNIT',
                          unitId: selectedUnit.unitId,
                          pltId: selectedUnit.pltId || null,
                          label: aliasedHeader,
                          autoPlay: !telemetry.playing,
                        });
                        setSheetMinimized(false);
                        setSelectedUnit(null);
                      }
                    }}
                  />
                );
              })()}
              <TacticalPillButton
                label="Vismods →"
                ember
                style={{ flex: 0.95 }}
                onPress={() => {
                  studyFocusState.serialId = selectedUnit.unitId;
                  studyFocusState.vehicleId = null;
                  router.navigate('/intel');
                }}
              />
            </View>
          </TacticalGlassView>
        </View>
      ) : null}

      {/* NATIVE APPLE LIQUID GLASS SELECTED 60-NAI HIGHLIGHT & IC QUICK-SHEET */}
      {selectedNai && !sheetMinimized ? (
        <View style={[styles.sheetAnchor, { bottom: dockBottomOffset }]}>
          <TacticalGlassView variant="sheet" borderRadius={24} contentStyle={styles.sheetBody}>
            {renderSelectionGrabber()}
            <View style={styles.sheetHeader}>
              <View style={{ flex: 1, gap: 3 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                  <TacticalBadge
                    label={`${selectedNai.record.quad_label} · ${selectedNai.record.pir_ref}`}
                    tone="cyan"
                  />
                  {selectedNai.isHot ? (
                    <TacticalBadge
                      label={`HOT · ${selectedNai.vehCount} VEH IN BOX`}
                      tone="amber"
                    />
                  ) : (
                    <TacticalBadge label={`LTIOV ${selectedNai.record.ltiov}`} tone="amber" />
                  )}
                  <Pressable
                    onPress={() => {
                      triggerHaptic('light');
                      Share.share({
                        message: `${selectedNai.record.nai_code} ${selectedNai.record.name} — ${selectedNai.record.mgrs_full}`,
                      }).catch(() => {});
                    }}>
                    <TacticalBadge label={`${selectedNai.record.mgrs_full} ⎘`} tone="cyan" />
                  </Pressable>
                </View>
                <Text style={styles.passTitle} numberOfLines={1}>
                  {`★ ${selectedNai.record.nai_code} — ${selectedNai.record.name}`}
                </Text>
              </View>
              <View style={styles.sheetHdrActions}>
                <TacticalPillButton label="▾" onPress={minimizeSelectionSheet} />
                <TacticalPillButton label="✕" onPress={clearActiveSelection} />
              </View>
            </View>

            <View style={{ flexDirection: 'row', gap: 6 }}>
              <TacticalPillButton
                label="🛡 Defend"
                active={naiSheetTab === 'brief' && naiPosture === 'DEFENSE'}
                onPress={() => {
                  setNaiSheetTab('brief');
                  setNaiPosture('DEFENSE');
                }}
                style={{ flex: 0.92 }}
              />
              <TacticalPillButton
                label="⚔ Attack"
                active={naiSheetTab === 'brief' && naiPosture === 'OFFENSE'}
                ember={naiSheetTab === 'brief' && naiPosture === 'OFFENSE'}
                onPress={() => {
                  setNaiSheetTab('brief');
                  setNaiPosture('OFFENSE');
                }}
                style={{ flex: 0.92 }}
              />
              <TacticalPillButton
                label="3D Sand-Table"
                active={naiSheetTab === '3d'}
                onPress={() => setNaiSheetTab('3d')}
                style={{ flex: 1.15 }}
              />
            </View>

            {naiSheetTab === '3d' ? (
              <Nai3dSandTableEmbed
                naiKey={selectedNai.record.nai_code}
                height={188}
                defaultOrbitActive
              />
            ) : (
              <View style={styles.saluteBox}>
                <Text style={styles.saluteRow} numberOfLines={2}>
                  <Text style={styles.saluteK}>Trigger: </Text>
                  {aliasTextForThreatActor(selectedNai.record.short_indicator, actor)}
                </Text>
                {selectedNai.record.ic_dossier ? (
                  <>
                    <Text style={styles.saluteRow} numberOfLines={2}>
                      <Text style={styles.saluteK}>
                        {naiPosture === 'DEFENSE' ? '81st Defends: ' : '81st Attacks: '}
                      </Text>
                      {aliasTextForThreatActor(
                        naiPosture === 'DEFENSE'
                          ? selectedNai.record.ic_dossier.defense_play.ic_planner_use
                          : selectedNai.record.ic_dossier.offense_play.ic_planner_use,
                        actor
                      )}
                    </Text>
                    <Text style={styles.saluteRow} numberOfLines={1}>
                      <Text style={styles.saluteK}>Sensor: </Text>
                      {aliasTextForThreatActor(
                        selectedNai.record.ic_dossier.collector_mix.primary,
                        actor,
                      )}
                    </Text>
                  </>
                ) : null}
              </View>
            )}

            <View style={styles.actionRow}>
              <TacticalPillButton
                label="Focus Box"
                style={{ flex: 0.8 }}
                onPress={() => {
                  setSheetMinimized(true);
                  sendEngineCmd({
                    type: 'SELECT_NAI',
                    naiCode: selectedNai.record.nai_code,
                    zoomTarget: true,
                    zoom: 10.5,
                    silentNative: true,
                  });
                }}
              />
              <TacticalPillButton
                label="Drop 6km OP"
                style={{ flex: 0.92 }}
                onPress={() => {
                  setSheetMinimized(true);
                  sendEngineCmd({
                    type: 'DROP_OP',
                    x: selectedNai.record.cx,
                    y: selectedNai.record.cy,
                    label: `${selectedNai.record.nai_code} ${selectedNai.record.name}`,
                    zoom: 10.5,
                  });
                }}
              />
              <TacticalPillButton
                label="IC Dossier →"
                ember
                style={{ flex: 0.96 }}
                onPress={() => {
                  studyFocusState.naiCode = selectedNai.record.nai_code;
                  studyFocusState.naiItemKey = null;
                  studyFocusState.quizDomain = null;
                  router.navigate('/nais');
                }}
              />
            </View>
          </TacticalGlassView>
        </View>
      ) : null}

      {/* NATIVE APPLE LIQUID GLASS SELECTED RED PAA / ENEMY NAI SHEET */}
      {selectedRedTarget && !sheetMinimized ? (
        (() => {
          const redPaaPb =
            actor === 'OLVANA' && selectedRedTarget.kind === 'red_paa'
              ? OLVANA_OPAA_PACK.wargameEngine?.dispersedPaaPlaybooks?.[selectedRedTarget.raw.id]
              : undefined;
          return (
            <View style={[styles.sheetAnchor, { bottom: dockBottomOffset }]}>
              <TacticalGlassView variant="sheet" borderRadius={24} contentStyle={styles.sheetBody}>
                {renderSelectionGrabber()}
                <View style={styles.sheetHeader}>
                  <View style={{ flex: 1, gap: 3 }}>
                    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                      <TacticalBadge
                        label={
                          selectedRedTarget.kind === 'red_paa'
                            ? redPaaPb
                              ? `OPAA DISPERSED PAA · <${redPaaPb.scootDwellSec}S SCOOT`
                              : 'RED ARTILLERY PAA'
                            : 'ENEMY RECON NAI'
                        }
                        tone={selectedRedTarget.kind === 'red_paa' ? 'crimson' : 'amber'}
                      />
                      {selectedRedTarget.raw.mgrs ? (
                        <TacticalBadge label={selectedRedTarget.raw.mgrs} tone="cyan" />
                      ) : null}
                    </View>
                    <Text style={styles.passTitle}>
                      {redPaaPb
                        ? `★ ${redPaaPb.name}`
                        : `★ ${selectedRedTarget.raw.code || selectedRedTarget.raw.id} — ${aliasTextForThreatActor(selectedRedTarget.raw.name || '', actor)}`}
                    </Text>
                  </View>
                  <View style={styles.sheetHdrActions}>
                    <TacticalPillButton label="▾" onPress={minimizeSelectionSheet} />
                    <TacticalPillButton label="✕" onPress={clearActiveSelection} />
                  </View>
                </View>

                <View style={styles.saluteBox}>
                  {redPaaPb ? (
                    <>
                      <Text style={styles.saluteRow}>
                        <Text style={styles.saluteK}>Systems & Reach: </Text>
                        {`${redPaaPb.systemMix} (${Math.round(redPaaPb.maxRangeM / 1000)} km)`}
                      </Text>
                      <Text style={styles.saluteRow}>
                        <Text style={styles.saluteK}>3-Plt Wadis: </Text>
                        {`${redPaaPb.dispersionSpacingM[0]}–${redPaaPb.dispersionSpacingM[1]}m dispersion · <${redPaaPb.scootDwellSec}s digital scoot · PGZ-09/HQ-17A`}
                      </Text>
                    </>
                  ) : selectedRedTarget.raw.systems || selectedRedTarget.raw.sensor ? (
                    <Text style={styles.saluteRow}>
                      <Text style={styles.saluteK}>Systems: </Text>
                      {aliasTextForThreatActor(
                        selectedRedTarget.raw.systems || selectedRedTarget.raw.sensor,
                        actor,
                      )}
                    </Text>
                  ) : null}
                  {selectedRedTarget.raw.ic_dossier ? (
                    <Text style={styles.saluteRow} numberOfLines={3}>
                      <Text style={styles.saluteK}>81st IC: </Text>
                      {aliasTextForThreatActor(
                        selectedRedTarget.raw.ic_dossier.defense_play.ic_planner_use,
                        actor,
                      )}
                    </Text>
                  ) : null}
                </View>

                <View style={styles.actionRow}>
                  <TacticalPillButton
                    label="Full IC Dossier & 3D →"
                    ember
                    style={{ flex: 1 }}
                    onPress={() => {
                      studyFocusState.naiItemKey =
                        selectedRedTarget.kind === 'red_paa'
                          ? `PAA:${selectedRedTarget.raw.id}`
                          : `ENAI:${selectedRedTarget.raw.id}`;
                      studyFocusState.naiCode = null;
                      studyFocusState.quizDomain = null;
                      router.navigate('/nais');
                    }}
                  />
                </View>
              </TacticalGlassView>
            </View>
          );
        })()
      ) : null}

      {/* BOTTOM NATIVE APPLE LIQUID GLASS TRANSPORT SCRUBBER (1:1 UITabBar Crystal Glass + Native SwiftUI Slider) */}
      {!bottomSheetOpen ? (
        dockTucked ? (
          <View
            pointerEvents="box-none"
            style={[styles.tuckedPillAnchor, { bottom: dockBottomOffset }]}>
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <Pressable
                onPress={() => {
                  triggerHaptic('medium');
                  sendEngineCmd({ type: 'TOGGLE_PLAY' });
                }}
                style={({ pressed }) => [
                  !HAS_NATIVE_APPLE_LIQUID_GLASS && pressed && { opacity: 0.9 },
                ]}>
                <TacticalGlassView
                  variant="ember"
                  interactive
                  borderRadius={19}
                  contentStyle={styles.tuckedPlayInner}>
                  <SymbolView
                    name={telemetry.playing ? 'pause.fill' : 'play.fill'}
                    size={15}
                    tintColor="#ffffff"
                    fallback={
                      <Text style={styles.playFallbackTxt}>
                        {telemetry.playing ? '⏸' : '▶'}
                      </Text>
                    }
                  />
                </TacticalGlassView>
              </Pressable>
              <Pressable
                onPress={() => {
                  triggerHaptic('light');
                  setDockTucked(false);
                }}
                style={({ pressed }) => [
                  !HAS_NATIVE_APPLE_LIQUID_GLASS && pressed && { opacity: 0.9 },
                ]}>
                <TacticalGlassView
                  variant="crystal"
                  interactive
                  borderRadius={19}
                  contentStyle={styles.tuckedClockInner}>
                  <Text style={styles.tuckedClockTxt}>
                    {`${telemetry.clockText || 'H+2:00'} · ${telemetry.speed}× ▴`}
                  </Text>
                </TacticalGlassView>
              </Pressable>
            </View>
          </View>
        ) : (
          <View
            pointerEvents="box-none"
            style={[styles.bottomTransport, { bottom: dockBottomOffset }]}>
            {/* Row 1: 46pt Interactive Crystal Liquid Glass Scrubber Capsule (Real iOS 26 SwiftUI Liquid Glass Droplet Slider!) */}
            <TacticalGlassView
              variant="crystal"
              interactive
              borderRadius={23}
              contentStyle={styles.scrubberCapsuleInner}>
              <View style={styles.nativeSliderWrap}>
                <Slider
                  value={telemetry.currentT}
                  minimumValue={MIN_MARCH_T}
                  maximumValue={MAX_MARCH_T}
                  minimumTrackTintColor="#ea580c"
                  maximumTrackTintColor="rgba(40, 34, 28, 0.30)"
                  thumbTintColor="#ffffff"
                  onValueChange={handleNativeSliderChange}
                  accessibilityLabel="OPFOR March H-Hour Timeline Scrubber"
                  style={styles.nativeSlider}
                />
              </View>

              <View
                style={styles.clockTuckHit}
                onStartShouldSetResponder={() => true}
                onMoveShouldSetResponder={() => true}
                onResponderGrant={(e) => {
                  grabStartYRef.current = e.nativeEvent.pageY;
                }}
                onResponderRelease={(e) => {
                  const dy = e.nativeEvent.pageY - grabStartYRef.current;
                  if (dy > 14 || Math.abs(dy) < 8) {
                    triggerHaptic('light');
                    setDockTucked(true);
                  }
                }}>
                <Text style={styles.clockTxt} numberOfLines={1}>
                  {telemetry.clockText || formatMarchHHour(telemetry.currentT)}
                </Text>
                <Text style={styles.clockChevron}>▾</Text>
              </View>
            </TacticalGlassView>

            {/* Row 2: 42pt Interactive Liquid Glass Play Orb + Unified Crystal Phase Bar + Speed Orb (Matches UITabBar 8pt below!) */}
            <View style={styles.transportClusterRow}>
              <Pressable
                onPress={() => {
                  triggerHaptic('medium');
                  sendEngineCmd({ type: 'TOGGLE_PLAY' });
                }}
                style={({ pressed }) => [
                  !HAS_NATIVE_APPLE_LIQUID_GLASS &&
                    pressed && { transform: [{ scale: 0.96 }], opacity: 0.92 },
                ]}>
                <TacticalGlassView
                  variant="ember"
                  interactive
                  borderRadius={21}
                  contentStyle={styles.playOrbInner}>
                  <SymbolView
                    name={telemetry.playing ? 'pause.fill' : 'play.fill'}
                    size={16}
                    tintColor="#ffffff"
                    fallback={
                      <Text style={styles.playFallbackTxt}>
                        {telemetry.playing ? '⏸' : '▶'}
                      </Text>
                    }
                  />
                </TacticalGlassView>
              </Pressable>

              <TacticalSegmentedGlassBar
                compact
                borderRadius={21}
                style={{ flex: 1 }}
                items={PHASE_JUMPS.map((pj) => ({
                  id: pj.id,
                  label: pj.label,
                  flex: pj.flex,
                  hapticKind: 'light',
                  active: Math.abs(telemetry.currentT - pj.min) <= 28,
                  onPress: () => {
                    triggerHaptic('light');
                    scrubActiveUntilRef.current = Date.now() + 200;
                    scrubLastMinRef.current = pj.min;
                    setTelemetry((prev) => ({
                      ...prev,
                      currentT: pj.min,
                      clockText: formatMarchHHour(pj.min),
                    }));
                    sendEngineCmd({ type: 'SET_TIME', minutes: pj.min });
                  },
                }))}
              />

              <Pressable
                onPress={() => {
                  triggerHaptic('selection');
                  const idx = SPEEDS.indexOf(telemetry.speed);
                  const nextSpd = SPEEDS[(idx + 1) % SPEEDS.length];
                  sendEngineCmd({ type: 'SET_SPEED', speed: nextSpd });
                }}
                style={({ pressed }) => [
                  !HAS_NATIVE_APPLE_LIQUID_GLASS &&
                    pressed && { transform: [{ scale: 0.96 }], opacity: 0.92 },
                ]}>
                <TacticalGlassView
                  variant="crystal"
                  interactive
                  borderRadius={21}
                  contentStyle={styles.speedOrbInner}>
                  <Text style={styles.speedOrbTxt} numberOfLines={1}>
                    {`${telemetry.speed}×`}
                  </Text>
                </TacticalGlassView>
              </Pressable>
            </View>
          </View>
        )
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: '#1a1714',
  },
  loadingFill: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#1f1c18',
    gap: 10,
  },
  loadingTxt: {
    color: '#ede8dc',
    fontSize: 13,
    fontWeight: '700',
  },
  topOverlay: {
    position: 'absolute',
    top: 0,
    left: 10,
    right: 10,
    gap: 8,
    zIndex: 20,
  },
  topRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  row1Inner: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 10,
    paddingVertical: 7.5,
    gap: 8,
  },
  scenHit: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    minWidth: 0,
  },
  row1Divider: {
    width: StyleSheet.hairlineWidth,
    height: 20,
    backgroundColor: 'rgba(255, 255, 255, 0.26)',
  },
  searchHit: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 4,
  },
  searchTopLbl: {
    color: '#ffffff',
    fontSize: 12,
    fontWeight: '700',
    ...CRYSTAL_TEXT_SHADOW,
  },
  miniCrest: {
    width: 26,
    height: 26,
    borderRadius: 6,
    backgroundColor: '#ffffff',
    padding: 1.5,
  },
  scenTxt: {
    flex: 1,
    color: '#ffffff',
    fontSize: 13,
    fontWeight: '800',
    ...CRYSTAL_TEXT_SHADOW,
  },
  zoomTxt: {
    color: '#ffd27a',
    fontSize: 12.5,
    fontWeight: '800',
    ...CRYSTAL_TEXT_SHADOW,
  },
  statusChipWrap: {
    alignSelf: 'flex-start',
    maxWidth: '100%',
  },
  statusChipInner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingHorizontal: 12,
    paddingVertical: 6.5,
  },
  statusChipTxt: {
    flexShrink: 1,
    color: '#ffffff',
    fontSize: 12.2,
    fontWeight: '700',
  },
  statusChipClose: {
    color: '#fed7aa',
    fontSize: 12.2,
    fontWeight: '800',
  },
  topCofmClearPill: {
    minHeight: 36,
    paddingHorizontal: 11,
    paddingVertical: 7,
    borderRadius: 18,
    backgroundColor: 'rgba(153, 27, 27, 0.88)',
    borderWidth: 1.2,
    borderColor: '#fca5a5',
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: '#090807',
    shadowOpacity: 0.34,
    shadowRadius: 10,
    shadowOffset: { width: 0, height: 4 },
    elevation: 5,
  },
  topCofmClearPillTxt: {
    color: '#ffffff',
    fontSize: 12.2,
    fontWeight: '800',
    ...CRYSTAL_TEXT_SHADOW,
  },
  cofmFloatingLinkHit: {
    minHeight: 30,
    paddingHorizontal: 4,
    alignItems: 'center',
    justifyContent: 'center',
  },
  cofmFloatingClearPill: {
    minHeight: 31,
    paddingHorizontal: 11,
    paddingVertical: 5.5,
    borderRadius: 9,
    backgroundColor: 'rgba(153, 27, 27, 0.82)',
    borderWidth: 1.2,
    borderColor: '#fca5a5',
    alignItems: 'center',
    justifyContent: 'center',
  },
  cofmFloatingClearPillTxt: {
    color: '#ffffff',
    fontSize: 12.2,
    fontWeight: '800',
  },
  layersCofmRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderRadius: 13,
    backgroundColor: 'rgba(18, 16, 13, 0.62)',
    borderWidth: 1.2,
    borderColor: 'rgba(255, 255, 255, 0.24)',
  },
  layersCofmRowActive: {
    backgroundColor: 'rgba(154, 52, 18, 0.38)',
    borderColor: '#fb923c',
  },
  layersCofmTitle: {
    color: '#ffffff',
    fontSize: 13.2,
    fontWeight: '800',
  },
  layersCofmSub: {
    color: '#cbd5e1',
    fontSize: 12,
    fontWeight: '700',
  },
  layersCofmPickPill: {
    backgroundColor: 'rgba(234, 88, 12, 0.84)',
    borderColor: '#fdba74',
  },
  mareyCtrlRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    padding: 8,
  },
  storyTitle: {
    color: '#ffffff',
    fontSize: 16,
    fontWeight: '800',
  },
  storyNarrative: {
    color: '#f5f0e6',
    fontSize: 13.2,
    lineHeight: 18.8,
  },
  bottomTransport: {
    position: 'absolute',
    left: 10,
    right: 10,
    gap: 7,
    zIndex: 20,
  },
  tuckedPillAnchor: {
    position: 'absolute',
    right: 12,
    zIndex: 20,
  },
  tuckedPlayInner: {
    width: 42,
    height: 38,
    alignItems: 'center',
    justifyContent: 'center',
  },
  tuckedClockInner: {
    height: 38,
    paddingHorizontal: 14,
    alignItems: 'center',
    justifyContent: 'center',
  },
  tuckedClockTxt: {
    color: '#ffffff',
    fontSize: 12.5,
    fontWeight: '800',
    fontFamily: Platform.select({ ios: 'Menlo', android: 'monospace', default: 'monospace' }),
    ...CRYSTAL_TEXT_SHADOW,
  },
  scrubberCapsuleInner: {
    height: 46,
    flexDirection: 'row',
    alignItems: 'center',
    paddingLeft: 14,
    paddingRight: 12,
    gap: 10,
  },
  nativeSliderWrap: {
    flex: 1,
    minWidth: 0,
    justifyContent: 'center',
  },
  nativeSlider: {
    width: '100%',
    minHeight: 32,
  },
  clockTuckHit: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingVertical: 6,
    paddingLeft: 4,
  },
  clockTxt: {
    color: '#ffffff',
    fontSize: 13.5,
    fontWeight: '800',
    fontFamily: Platform.select({ ios: 'Menlo', android: 'monospace', default: 'monospace' }),
    ...CRYSTAL_TEXT_SHADOW,
  },
  clockChevron: {
    color: '#ffb070',
    fontSize: 12,
    fontWeight: '800',
    ...CRYSTAL_TEXT_SHADOW,
  },
  transportClusterRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  playOrbInner: {
    width: 46,
    height: 42,
    alignItems: 'center',
    justifyContent: 'center',
  },
  playFallbackTxt: {
    color: '#ffffff',
    fontSize: 13,
    fontWeight: '800',
  },
  speedOrbInner: {
    minWidth: 50,
    height: 42,
    paddingHorizontal: 11,
    alignItems: 'center',
    justifyContent: 'center',
  },
  speedOrbTxt: {
    color: '#ffffff',
    fontSize: 12.5,
    fontWeight: '800',
    fontFamily: Platform.select({ ios: 'Menlo', android: 'monospace', default: 'monospace' }),
    ...CRYSTAL_TEXT_SHADOW,
  },
  sheetAnchor: {
    position: 'absolute',
    left: 10,
    right: 10,
    zIndex: 35,
    maxWidth: 480,
    width: '100%',
    alignSelf: 'center',
  },
  sheetBody: {
    paddingHorizontal: 14,
    paddingBottom: 14,
    paddingTop: 8,
    gap: 10,
  },
  sheetGrabberHit: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 4,
    marginBottom: -4,
  },
  sheetGrabberBar: {
    width: 40,
    height: 4.5,
    borderRadius: 99,
    backgroundColor: 'rgba(255, 255, 255, 0.40)',
  },
  sheetHdrActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    alignSelf: 'flex-start',
  },
  peekBarBody: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 14,
    paddingVertical: 9,
    gap: 10,
  },
  peekTextHit: {
    flex: 1,
    minWidth: 0,
    gap: 1.5,
  },
  peekTitle: {
    color: '#ffffff',
    fontSize: 14.2,
    fontWeight: '800',
  },
  peekSub: {
    color: '#7dd3fc',
    fontSize: 11.8,
    fontWeight: '700',
  },
  sheetHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
  },
  sheetKicker: {
    color: '#7dd3fc',
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 0.4,
  },
  secLbl: {
    color: '#ebe5d9',
    fontSize: 12,
    fontWeight: '800',
    textTransform: 'uppercase',
  },
  wrapRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
  },
  flight3dRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'flex-end',
    gap: 6,
  },
  naiFilterRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingRight: 8,
  },
  actionRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  searchInp: {
    flex: 1,
    backgroundColor: 'rgba(15, 14, 12, 0.55)',
    borderWidth: 1,
    borderColor: 'rgba(255,255,255,0.34)',
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 9,
    color: '#ffffff',
    fontSize: 16,
  },
  passTitle: {
    color: '#ffffff',
    fontSize: 18,
    fontWeight: '800',
  },
  unitMeta: {
    color: '#ebe5d9',
    fontSize: 12.2,
    fontVariant: ['tabular-nums'],
    fontWeight: '600',
  },
  saluteBox: {
    padding: 10,
    borderRadius: 12,
    backgroundColor: 'rgba(15, 14, 12, 0.46)',
    borderWidth: 1,
    borderColor: 'rgba(255,255,255,0.20)',
    gap: 5,
  },
  saluteRow: {
    color: '#f5f0e6',
    fontSize: 13.2,
    lineHeight: 18.6,
  },
  saluteK: {
    color: '#7dd3fc',
    fontWeight: '800',
  },
});
