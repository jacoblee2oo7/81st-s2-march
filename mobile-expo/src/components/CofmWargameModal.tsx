import { Slider } from '@expo/ui/community/slider';
import { router } from 'expo-router';
import React, { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react';
import {
  Modal,
  Platform,
  Pressable,
  ScrollView,
  Share,
  StyleSheet,
  Text,
  TextInput,
  useWindowDimensions,
  View,
  type StyleProp,
  type ViewStyle,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, {
  Circle,
  Defs,
  G,
  Line,
  LinearGradient as SvgLinearGradient,
  Path,
  Polygon,
  Rect,
  Stop,
  Text as SvgText,
} from 'react-native-svg';

import {
  TacticalBadge,
  TacticalGlassView,
  triggerHaptic,
  type BadgeTone,
} from '@/components/TacticalGlass';
import {
  ALL_COFM_TEMPLATES,
  applyTurnAttritionAndAdvance,
  BLUE_TASK_ORG_PRESETS,
  buildDefaultEnvironment,
  clearAllSavedCofmEntries,
  closeCofmWargame,
  COFM_ILLUM_OPTIONS,
  COFM_MISSION_OPTIONS,
  COFM_RECON_OPTIONS,
  COFM_ROLE_CATEGORIES,
  COFM_VECTOR_PRESETS,
  COFM_WEATHER_OPTIONS,
  computeProjectedRowEndStrength,
  createForceRow,
  deleteSavedCofmEntry,
  DONOVIA_TASK_ORG_PRESETS,
  evaluateCofmScenario,
  exportFullChronologicalCofmLogText,
  exportMultiCorridorSyncMatrix,
  getAllCofmCatalogLandmarks,
  getCofmRoleMeta,
  getEffectiveSubElementQty,
  getTemplatesForSide,
  loadSavedCofmEntry,
  matchesCofmTemplateSearch,
  OLVANA_TASK_ORG_PRESETS,
  resetCofmToTurnOne,
  resupplyBlueClassV,
  saveCurrentCofmAssessment,
  selectCofmVectorPreset,
  setActiveCofmCorridor,
  setCofmActiveStep,
  updateCofmEnv,
  updateCofmState,
  useCofmStore,
  type CofmAmmoCategory,
  type CofmCatalogLandmark,
  type CofmClassVLedgerState,
  type CofmCorridorSlotId,
  type CofmEnvironmentConfig,
  type CofmEvaluationResult,
  type CofmForceRow,
  type CofmLegacyModelColumn,
  type CofmRoleCategory,
  type CofmScenarioState,
  type CofmSwathTransect,
  type CofmUnitTemplate,
} from '@/data/s2CofmEngine';
import {
  dispatchMapCommand,
  setThreatActor,
  type ThreatActorId,
} from '@/data/s2Store';

// ============================================================================
// CROSS-PLATFORM CLIPBOARD HELPER (ZERO NETWORK, FILE:// SAFE)
// ============================================================================

async function copyTextCrossPlatform(text: string): Promise<void> {
  if (Platform.OS === 'web' && typeof navigator !== 'undefined') {
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        await navigator.clipboard.writeText(text);
        return;
      }
    } catch {
      // Fallback to textarea copy on file:// air-gapped Edge
    }
    if (typeof document !== 'undefined') {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand('copy');
      } catch {}
      document.body.removeChild(ta);
      return;
    }
  }
  try {
    await Share.share({ message: text });
  } catch {}
}

// ============================================================================
// FORMATTING HELPERS FOR EXECUTIVE VERDICT & CALM LABELS
// ============================================================================

function formatShortRatio(evalRes: CofmEvaluationResult): string {
  const r = evalRes.adjustedRatioBlueToRed;
  if (r >= 1.0) {
    return `${r.toFixed(2)} : 1`;
  }
  return `1 : ${(1 / Math.max(0.001, r)).toFixed(2)}`;
}

function formatShortReqRatio(evalRes: CofmEvaluationResult): string {
  const req = evalRes.requiredRatioBlueToRed;
  if (req >= 1.0) {
    return `Req ${req.toFixed(1)} : 1`;
  }
  return `Req 1 : ${(1 / Math.max(0.01, req)).toFixed(1)}`;
}

function formatDurationSubRange(durationRangeLabel: string): string {
  const m = durationRangeLabel.match(/\((\d+\s*[–-]\s*\d+)\s*min\)/i);
  if (m && m[1]) {
    return `${m[1].replace(/\s+/g, '')}m range`;
  }
  return '1-min ODE';
}

function formatConciseVerdictLine(
  state: CofmScenarioState,
  evalRes: CofmEvaluationResult,
): string {
  const missionMeta =
    COFM_MISSION_OPTIONS.find((m) => m.id === state.env.mission) || COFM_MISSION_OPTIONS[0];
  const compPct = Math.round(
    (evalRes.adjustedRatioBlueToRed / Math.max(0.05, evalRes.requiredRatioBlueToRed)) * 100,
  );
  if (evalRes.verdict === 'FAVORABLE') {
    return `Meets FM 6-0 ${missionMeta.shortLabel} threshold (${compPct}% of requirement) · Blue ${evalRes.blueFinalFe.toFixed(2)} vs Red ${evalRes.redFinalFe.toFixed(2)} FE.`;
  }
  if (evalRes.verdict === 'MARGINAL RISK') {
    return `Borderline ${missionMeta.shortLabel} (${compPct}% of FM 6-0 threshold)${evalRes.reloadCliffMin !== null ? ` · ATGM cliff @ ${evalRes.reloadCliffMin}m` : ' · synchronize Fires, EW & Class V'}.`;
  }
  const engagedHulls = evalRes.ambushTrappedHulls ?? evalRes.redSurvivingArmoredHulls;
  if (
    engagedHulls >= 6 &&
    evalRes.expectedAntiArmorKillsFromBasicLoad / Math.max(1, engagedHulls) < 0.55
  ) {
    return `ATGM shot deficit (${Math.round(evalRes.expectedAntiArmorKillsFromBasicLoad)} kills vs ${engagedHulls} ${evalRes.ambushTrappedHulls !== undefined ? 'KZ' : 'Red'} hulls) — add MPC Javelin/LUS, FASCAM, or shift to >18° crag.`;
  }
  return `Below FM 6-0 ${missionMeta.shortLabel} threshold (${compPct}% of required) — exploit >18° crag defilade, overwatched FASCAM, or Fires/MPC.`;
}

function formatEchelonShort(echelon: CofmUnitTemplate['echelon']): string {
  if (echelon === 'BATTALION') return 'Bn';
  if (echelon === 'COMPANY') return 'Co';
  if (echelon === 'BATTERY') return 'Btry';
  if (echelon === 'PLATOON') return 'Plt';
  return 'Sec';
}

function formatRoleCompact(role: CofmRoleCategory): string {
  switch (role) {
    case 'RECON_GSR':
      return 'Recon';
    case 'ARMOR_MECH':
      return 'Armor';
    case 'INF_AT':
      return 'Inf/AT';
    case 'FIRES_MRL':
      return 'Fires';
    case 'AVN_UAS':
      return 'UAS/Avn';
    default:
      return 'EW/Engr';
  }
}

function getRoleDotColor(role: CofmRoleCategory): string {
  switch (role) {
    case 'RECON_GSR':
      return '#38bdf8';
    case 'ARMOR_MECH':
      return '#f87171';
    case 'INF_AT':
      return '#34d399';
    case 'FIRES_MRL':
      return '#fbbf24';
    case 'AVN_UAS':
      return '#c084fc';
    default:
      return '#94a3b8';
  }
}

type ObstaclePresetKey =
  | 'NONE'
  | 'WIRE_OVERWATCH'
  | 'FASCAM_4HR_FULL'
  | 'FASCAM_4HR_OW_ONLY'
  | 'MINE_48HR_FULL'
  | 'SPEED_BUMP_UNOVERWATCHED';

const OBSTACLE_PRESET_OPTIONS: {
  key: ObstaclePresetKey;
  label: string;
  subtitle: string;
}[] = [
  {
    key: 'NONE',
    label: 'None (1.00×)',
    subtitle: 'No tactical wire or minefield belt emplaced',
  },
  {
    key: 'WIRE_OVERWATCH',
    label: 'Wire / Disrupt + Overwatch',
    subtitle: 'Tactical wire & disrupt belt with direct-fire overwatch (≤1.25×)',
  },
  {
    key: 'FASCAM_4HR_FULL',
    label: '4-Hr FASCAM + Overwatch + TRP',
    subtitle: 'Full CALL NTC Triad: 155mm RAAMS/ADAM + direct overwatch + TRP fires (≤1.55×)',
  },
  {
    key: 'FASCAM_4HR_OW_ONLY',
    label: '4-Hr FASCAM (Overwatch Only)',
    subtitle: 'Direct-fire overwatch without pre-registered TRP indirect fires',
  },
  {
    key: 'MINE_48HR_FULL',
    label: '48-Hr Mine/FASCAM + Overwatch + TRP',
    subtitle: 'Engineered 48-hr fixing belt with direct overwatch & pre-reg TRP (≤1.55×)',
  },
  {
    key: 'SPEED_BUMP_UNOVERWATCHED',
    label: 'Un-Overwatched Speed Bump (1.05×)',
    subtitle: 'CALL NTC caution: un-overwatched belt breached unopposed in <18 min',
  },
];

function getObstaclePresetKey(env: CofmEnvironmentConfig): ObstaclePresetKey {
  if (env.obstacles === 'NONE') return 'NONE';
  if (!env.obstacleDirectFireOverwatch) return 'SPEED_BUMP_UNOVERWATCHED';
  if (env.obstacles === 'WIRE_DISRUPT') return 'WIRE_OVERWATCH';
  if (env.obstacles === 'MINE_FASCAM_48HR') return 'MINE_48HR_FULL';
  if (!env.obstaclePreRegIndirectTrp) return 'FASCAM_4HR_OW_ONLY';
  return 'FASCAM_4HR_FULL';
}

function applyObstaclePresetKey(
  key: ObstaclePresetKey,
  curEnv: CofmEnvironmentConfig,
): Partial<CofmEnvironmentConfig> {
  switch (key) {
    case 'NONE':
      return {
        obstacles: 'NONE',
        obstacleDirectFireOverwatch: true,
        obstaclePreRegIndirectTrp: true,
      };
    case 'WIRE_OVERWATCH':
      return {
        obstacles: 'WIRE_DISRUPT',
        obstacleDirectFireOverwatch: true,
        obstaclePreRegIndirectTrp: true,
      };
    case 'FASCAM_4HR_FULL':
      return {
        obstacles: 'FASCAM_4HR',
        obstacleDirectFireOverwatch: true,
        obstaclePreRegIndirectTrp: true,
      };
    case 'FASCAM_4HR_OW_ONLY':
      return {
        obstacles: 'FASCAM_4HR',
        obstacleDirectFireOverwatch: true,
        obstaclePreRegIndirectTrp: false,
      };
    case 'MINE_48HR_FULL':
      return {
        obstacles: 'MINE_FASCAM_48HR',
        obstacleDirectFireOverwatch: true,
        obstaclePreRegIndirectTrp: true,
      };
    case 'SPEED_BUMP_UNOVERWATCHED':
      return {
        obstacles: curEnv.obstacles === 'NONE' ? 'FASCAM_4HR' : curEnv.obstacles,
        obstacleDirectFireOverwatch: false,
        obstaclePreRegIndirectTrp: false,
      };
  }
}

// ============================================================================
// REUSABLE SMOKED TACTICAL OBSIDIAN DROPDOWN / SEARCHABLE COMBOBOX PORTAL
// (Never clipped by overflow:hidden parent ScrollViews on Mobile or Desktop!)
// ============================================================================

export interface TacticalDropdownOption {
  value: string;
  label: string;
  subtitle?: string;
  rightTag?: string;
  searchText?: string;
  selected?: boolean;
  dimmed?: boolean;
  disabled?: boolean;
}

interface AnchorRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

interface ActiveDropdownPayload {
  id: string;
  title: string;
  searchable?: boolean;
  searchPlaceholder?: string;
  multiSelect?: boolean;
  menuMinWidth?: number;
  anchor: AnchorRect | null;
  options: TacticalDropdownOption[];
  onSelect: (value: string) => void;
}

interface DropdownPortalContextValue {
  activeId: string | null;
  openDropdown: (payload: ActiveDropdownPayload) => void;
  closeDropdown: () => void;
}

const DropdownPortalContext = createContext<DropdownPortalContextValue>({
  activeId: null,
  openDropdown: () => {},
  closeDropdown: () => {},
});

export function TacticalDropdown({
  id,
  triggerLabel,
  fieldLabel,
  menuTitle,
  options,
  onSelect,
  searchable = false,
  searchPlaceholder = 'Search options...',
  multiSelect = false,
  menuMinWidth = 250,
  compact = false,
  accentActive = false,
  style,
  testId,
}: {
  id: string;
  triggerLabel: string;
  fieldLabel?: string;
  menuTitle: string;
  options: TacticalDropdownOption[];
  onSelect: (value: string) => void;
  searchable?: boolean;
  searchPlaceholder?: string;
  multiSelect?: boolean;
  menuMinWidth?: number;
  compact?: boolean;
  accentActive?: boolean;
  style?: StyleProp<ViewStyle>;
  testId?: string;
}) {
  const { activeId, openDropdown, closeDropdown } = useContext(DropdownPortalContext);
  const triggerRef = useRef<React.ComponentRef<typeof View>>(null);
  const isOpen = activeId === id;

  const handleOpen = () => {
    triggerHaptic('selection');
    if (isOpen) {
      closeDropdown();
      return;
    }
    const node = triggerRef.current as any;
    if (node && typeof node.measureInWindow === 'function') {
      node.measureInWindow((x: number, y: number, width: number, height: number) => {
        openDropdown({
          id,
          title: menuTitle,
          searchable,
          searchPlaceholder,
          multiSelect,
          menuMinWidth,
          anchor: width > 0 && height > 0 ? { x, y, width, height } : null,
          options,
          onSelect,
        });
      });
    } else if (node && typeof node.getBoundingClientRect === 'function') {
      const r = node.getBoundingClientRect();
      openDropdown({
        id,
        title: menuTitle,
        searchable,
        searchPlaceholder,
        multiSelect,
        menuMinWidth,
        anchor:
          r.width > 0 && r.height > 0
            ? { x: r.left, y: r.top, width: r.width, height: r.height }
            : null,
        options,
        onSelect,
      });
    } else {
      openDropdown({
        id,
        title: menuTitle,
        searchable,
        searchPlaceholder,
        multiSelect,
        menuMinWidth,
        anchor: null,
        options,
        onSelect,
      });
    }
  };

  return (
    <View style={style}>
      {fieldLabel ? <Text style={styles.fieldLabelTxt}>{fieldLabel}</Text> : null}
      <View ref={triggerRef} collapsable={false}>
        <Pressable
          testID={testId}
          accessibilityRole="button"
          accessibilityLabel={fieldLabel ? `${fieldLabel}: ${triggerLabel}` : triggerLabel}
          onPress={handleOpen}
          style={({ pressed }) => [
            styles.dropdownTrigger,
            compact && styles.dropdownTriggerCompact,
            (isOpen || accentActive) && styles.dropdownTriggerActive,
            pressed && { opacity: 0.88 },
          ]}>
          <Text
            style={[
              styles.dropdownTriggerTxt,
              compact && styles.dropdownTriggerTxtCompact,
            ]}
            numberOfLines={1}>
            {triggerLabel}
          </Text>
          <Text style={styles.dropdownChevronTxt}>{isOpen ? '▴' : '▾'}</Text>
        </Pressable>
      </View>
    </View>
  );
}

function TacticalDropdownPortalOverlay({
  payload,
  onToggleMultiLocal,
  onClose,
}: {
  payload: ActiveDropdownPayload | null;
  onToggleMultiLocal: (val: string) => void;
  onClose: () => void;
}) {
  const { width: winW, height: winH } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const [query, setQuery] = useState('');
  const [lastId, setLastId] = useState<string | null>(null);

  if (payload && payload.id !== lastId) {
    setLastId(payload.id);
    if (query !== '') setQuery('');
  }

  if (!payload) return null;

  const isMobileSheet = winW < 700 || !payload.anchor;
  const q = query.trim().toLowerCase();
  const tokens = q ? q.split(/\s+/).filter(Boolean) : [];
  const visibleOptions =
    tokens.length === 0
      ? payload.options
      : payload.options.filter((opt) => {
          const hay = `${opt.label} ${opt.subtitle || ''} ${opt.rightTag || ''} ${opt.searchText || ''}`.toLowerCase();
          return tokens.every((t) => hay.includes(t));
        });

  let desktopBoxStyle: ViewStyle | undefined;
  if (!isMobileSheet && payload.anchor) {
    const a = payload.anchor;
    const menuW = Math.min(winW - 24, Math.max(a.width, payload.menuMinWidth ?? 260, 240));
    const left = Math.max(12, Math.min(winW - menuW - 12, a.x));
    const estH = Math.min(
      390,
      44 + (payload.searchable ? 46 : 0) + Math.max(1, visibleOptions.length) * 44,
    );
    const spaceBelow = winH - (a.y + a.height + 14);
    const placeAbove = spaceBelow < Math.min(230, estH) && a.y > spaceBelow;
    const maxHeight = placeAbove
      ? Math.min(380, Math.max(170, a.y - 18))
      : Math.min(390, Math.max(170, spaceBelow));
    const top = placeAbove
      ? Math.max(12, a.y - Math.min(estH, maxHeight) - 6)
      : Math.max(12, a.y + a.height + 6);

    desktopBoxStyle = {
      position: 'absolute',
      left,
      top,
      width: menuW,
      maxHeight,
    };
  }

  return (
    <View
      style={[
        styles.dropdownPortalBackdrop,
        isMobileSheet && {
          backgroundColor: 'rgba(6, 6, 5, 0.72)',
          alignItems: 'center',
          justifyContent: 'center',
          paddingHorizontal: 14,
          paddingTop: Math.max(16, insets.top + 8),
          paddingBottom: Math.max(16, insets.bottom + 8),
        },
      ]}>
      <Pressable
        testID="cofm-dropdown-backdrop"
        accessibilityRole="button"
        accessibilityLabel="Close menu"
        style={StyleSheet.absoluteFill}
        onPress={onClose}
      />

      <View
        style={[
          styles.dropdownMenuCard,
          isMobileSheet ? styles.dropdownMenuCardMobile : desktopBoxStyle,
        ]}>
        <View style={styles.dropdownMenuHdr}>
          <Text style={styles.dropdownMenuTitle} numberOfLines={1}>
            {payload.title}
          </Text>
          <Pressable
            onPress={onClose}
            hitSlop={8}
            style={styles.dropdownCloseBtn}>
            <Text style={styles.dropdownCloseTxt}>{payload.multiSelect ? 'Done' : '✕'}</Text>
          </Pressable>
        </View>

        {payload.searchable ? (
          <View style={{ paddingHorizontal: 10, paddingBottom: 6 }}>
            <CofmSearchField
              value={query}
              onChangeText={setQuery}
              placeholder={payload.searchPlaceholder || 'Search...'}
              testId="cofm-dropdown-search-input"
            />
          </View>
        ) : null}

        <ScrollView
          style={{ flexShrink: 1 }}
          contentContainerStyle={{ paddingHorizontal: 6, paddingBottom: 6, gap: 2 }}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}>
          {visibleOptions.length === 0 ? (
            <View style={{ padding: 14, alignItems: 'center' }}>
              <Text style={styles.subDescTxt}>No matching options</Text>
            </View>
          ) : (
            visibleOptions.map((opt) => {
              const isSelected = Boolean(opt.selected);
              const isDisabled = Boolean(opt.disabled);
              return (
                <Pressable
                  key={opt.value}
                  testID={`cofm-dropdown-opt-${opt.value}`}
                  disabled={isDisabled}
                  onPress={() => {
                    triggerHaptic('selection');
                    payload.onSelect(opt.value);
                    if (payload.multiSelect) {
                      onToggleMultiLocal(opt.value);
                    } else {
                      onClose();
                    }
                  }}
                  style={({ pressed }) => [
                    styles.dropdownOptRow,
                    isSelected && styles.dropdownOptRowActive,
                    opt.dimmed && { opacity: 0.42 },
                    pressed && !isDisabled && { backgroundColor: 'rgba(255, 255, 255, 0.09)' },
                  ]}>
                  <Text
                    style={[
                      styles.dropdownCheckCol,
                      isSelected && { color: '#fb923c' },
                    ]}>
                    {payload.multiSelect ? (isSelected ? '☑' : '☐') : isSelected ? '✓' : ''}
                  </Text>
                  <View style={{ flex: 1, minWidth: 0 }}>
                    <Text
                      style={[
                        styles.dropdownOptLabel,
                        isSelected && { color: '#ffffff', fontWeight: '800' },
                      ]}
                      numberOfLines={1}>
                      {opt.label}
                    </Text>
                    {opt.subtitle ? (
                      <Text style={styles.dropdownOptSub} numberOfLines={2}>
                        {opt.subtitle}
                      </Text>
                    ) : null}
                  </View>
                  {opt.rightTag ? (
                    <Text style={styles.dropdownOptRightTag}>{opt.rightTag}</Text>
                  ) : null}
                </Pressable>
              );
            })
          )}
        </ScrollView>
      </View>
    </View>
  );
}

// ============================================================================
// COMPACT CALM ACTION BUTTON (REPLACES HEAVY STACKED PILL CLUSTERS)
// ============================================================================

function CalmActionButton({
  label,
  onPress,
  active = false,
  ember = false,
  compact = false,
  style,
  testId,
}: {
  label: string;
  onPress: () => void;
  active?: boolean;
  ember?: boolean;
  compact?: boolean;
  style?: StyleProp<ViewStyle>;
  testId?: string;
}) {
  return (
    <Pressable
      testID={testId}
      accessibilityRole="button"
      onPress={() => {
        triggerHaptic('selection');
        onPress();
      }}
      style={({ pressed }) => [
        styles.calmBtn,
        compact && styles.calmBtnCompact,
        active && styles.calmBtnActive,
        ember && styles.calmBtnEmber,
        pressed && { opacity: 0.86, transform: [{ scale: 0.98 }] },
        style,
      ]}>
      <Text
        style={[
          styles.calmBtnTxt,
          compact && styles.calmBtnTxtCompact,
          (active || ember) && { color: '#ffffff', fontWeight: '800' },
        ]}
        numberOfLines={1}>
        {label}
      </Text>
    </Pressable>
  );
}

// ============================================================================
// REACTIVE LIVE-MAP COFM OVERLAY BRIDGE (SYNCS WITH map.tsx & EXPLICIT PROPS)
// ============================================================================

export interface CofmWargameModalProps {
  hasActiveMapOverlay?: boolean;
  onClearMapOverlay?: () => void;
}

interface CofmMapOverlayBridgeState {
  active: boolean;
  clearFn: (() => void) | null;
}

let _cofmMapOverlayBridge: CofmMapOverlayBridgeState = {
  active: false,
  clearFn: null,
};
const _cofmMapOverlayListeners = new Set<() => void>();

export function setCofmMapOverlayBridge(
  active: boolean,
  clearFn?: (() => void) | null,
): void {
  const nextClear = clearFn === undefined ? _cofmMapOverlayBridge.clearFn : clearFn;
  if (
    _cofmMapOverlayBridge.active === active &&
    _cofmMapOverlayBridge.clearFn === nextClear
  ) {
    return;
  }
  _cofmMapOverlayBridge = { active, clearFn: nextClear };
  _cofmMapOverlayListeners.forEach((fn) => fn());
}

export function useCofmMapOverlayBridge(): CofmMapOverlayBridgeState {
  const [snap, setSnap] = useState<CofmMapOverlayBridgeState>(_cofmMapOverlayBridge);
  useEffect(() => {
    setSnap(_cofmMapOverlayBridge);
    const fn = () => setSnap(_cofmMapOverlayBridge);
    _cofmMapOverlayListeners.add(fn);
    return () => {
      _cofmMapOverlayListeners.delete(fn);
    };
  }, []);
  return snap;
}

function classifyReadinessThresholdBand(pct: number): 0 | 1 | 2 {
  return pct >= 75 ? 2 : pct >= 50 ? 1 : 0;
}

// ============================================================================
// CROSS-PLATFORM STARTING STRENGTH & CLASS V UBL % SLIDER
// (Fires 65ms tactile threshold detents when crossing 75% Green<->Amber or 50% Amber<->Red)
// ============================================================================

function CrossPlatformPercentSlider({
  value,
  min = 10,
  max = 100,
  accentColor = '#ea580c',
  enableThresholdDetents = false,
  ariaLabel = 'Unit Starting Strength Percent',
  onChange,
  testId,
}: {
  value: number;
  min?: number;
  max?: number;
  accentColor?: string;
  enableThresholdDetents?: boolean;
  ariaLabel?: string;
  onChange: (next: number) => void;
  testId?: string;
}) {
  const prevValRef = useRef<number>(value);
  useEffect(() => {
    prevValRef.current = value;
  }, [value]);

  const handleSliderNext = (rawNext: number) => {
    const next = Math.max(min, Math.min(max, Math.round(rawNext)));
    const prev = prevValRef.current;
    if (next !== prev) {
      if (
        enableThresholdDetents &&
        classifyReadinessThresholdBand(prev) !== classifyReadinessThresholdBand(next)
      ) {
        triggerHaptic('selection', 65);
      }
      prevValRef.current = next;
      onChange(next);
    }
  };

  if (Platform.OS === 'web') {
    const HtmlInput = 'input' as any;
    return (
      <HtmlInput
        type="range"
        min={min}
        max={max}
        step={1}
        value={value}
        data-testid={testId}
        aria-label={ariaLabel}
        onChange={(ev: any) => {
          handleSliderNext(Number(ev?.target?.value ?? value));
        }}
        style={{
          width: '100%',
          height: '22px',
          accentColor,
          cursor: 'pointer',
        }}
      />
    );
  }
  return (
    <Slider
      value={value}
      minimumValue={min}
      maximumValue={max}
      minimumTrackTintColor={accentColor}
      maximumTrackTintColor="rgba(255, 255, 255, 0.22)"
      thumbTintColor="#ffffff"
      onValueChange={handleSliderNext}
      style={{ width: '100%', height: 24 }}
    />
  );
}

// ============================================================================
// SVG 1: CALM LIDAR ELEVATION PROFILE & WEAPON STANDOFF ARCS
//        (Strictly >= 11.8px font floor & preserveAspectRatio="xMidYMid meet")
// ============================================================================

export function CofmLidarCrossSectionSvg({
  transect,
  visCapKm,
  actor,
  availWidth = 640,
}: {
  transect: CofmSwathTransect;
  visCapKm: number;
  actor: ThreatActorId;
  availWidth?: number;
}) {
  const W = Math.max(336, Math.min(720, Math.round(availWidth)));
  const compact = W < 460;
  const H = compact ? 248 : 264;
  const padL = compact ? 44 : 52;
  const padR = compact ? 14 : 20;
  const wpnTop = compact ? 42 : 32;
  const terrTop = compact ? 128 : 118;
  const padB = compact ? 26 : 30;
  const plotW = W - padL - padR;
  const plotH = H - terrTop - padB;

  const pts = transect.profilePts;
  const distKm = Math.max(0.25, transect.distKm);

  let minE = 1e9;
  let maxE = -1e9;
  for (const p of pts) {
    if (p[3] < minE) minE = p[3];
    if (p[4] > maxE) maxE = p[4];
  }
  if (!Number.isFinite(minE) || !Number.isFinite(maxE)) {
    minE = 700;
    maxE = 900;
  }
  const spanE = Math.max(40, maxE - minE);
  const yMin = Math.floor((minE - spanE * 0.15) / 10) * 10;
  const yMax = Math.ceil((maxE + spanE * 0.22) / 10) * 10;

  const xOfKm = (km: number) => padL + Math.max(0, Math.min(1, km / distKm)) * plotW;
  const yOfElev = (e: number) =>
    terrTop + plotH - Math.max(0, Math.min(1, (e - yMin) / Math.max(10, yMax - yMin))) * plotH;

  const centerLinePts = pts.map((p) => `${xOfKm(p[0]).toFixed(1)},${yOfElev(p[1]).toFixed(1)}`);
  const fillPath =
    pts.length >= 2
      ? `M ${padL},${terrTop + plotH} L ` +
        pts.map((p) => `${xOfKm(p[0]).toFixed(1)},${yOfElev(p[1]).toFixed(1)}`).join(' L ') +
        ` L ${padL + plotW},${terrTop + plotH} Z`
      : '';

  const swathBandPts =
    pts.length >= 2
      ? [
          ...pts.map((p) => `${xOfKm(p[0]).toFixed(1)},${yOfElev(p[4]).toFixed(1)}`),
          ...[...pts].reverse().map((p) => `${xOfKm(p[0]).toFixed(1)},${yOfElev(p[3]).toFixed(1)}`),
        ].join(' ')
      : '';

  const xA = xOfKm(0);
  const yA = yOfElev(transect.elevOriginM);
  const xB = xOfKm(distKm);
  const yB = yOfElev(transect.elevObjM);

  const weaponBands = [
    {
      label: actor === 'OLVANA' ? 'AFT-10 10km' : 'Kornet-D 5.5km',
      rangeKm: actor === 'OLVANA' ? 10.0 : 5.5,
      fromRed: true,
      color: '#fb7185',
      yRow: wpnTop + 10,
    },
    {
      label: actor === 'OLVANA' ? 'ZTZ-99A 5.0km' : 'T-90M 5.0km',
      rangeKm: 5.0,
      fromRed: true,
      color: '#ef4444',
      yRow: wpnTop + 25,
    },
    {
      label: 'TOW-2B 3.75km',
      rangeKm: 3.75,
      fromRed: false,
      color: '#38bdf8',
      yRow: wpnTop + 40,
    },
    {
      label: 'Javelin 2.5km',
      rangeKm: 2.5,
      fromRed: false,
      color: '#22c55e',
      yRow: wpnTop + 55,
    },
    {
      label: distKm <= 0.85 ? 'MAAWS/AT4 680m' : '81mm / LUS 5.6km+',
      rangeKm: distKm <= 0.85 ? 0.68 : 5.6,
      fromRed: false,
      color: '#f59e0b',
      isIndirect: distKm > 0.85,
      yRow: wpnTop + 70,
    },
  ];

  const yTicks = [yMin, Math.round((yMin + yMax) * 0.5), yMax];
  const xTicks = [0, Number((distKm * 0.5).toFixed(2)), distKm];

  return (
    <View style={styles.svgCardWrap}>
      <Svg
        viewBox={`0 0 ${W} ${H}`}
        width="100%"
        height={H}
        preserveAspectRatio="xMidYMid meet">
        <Defs>
          <SvgLinearGradient id="cofmTerrFill" x1="0" y1="0" x2="0" y2="1">
            <Stop offset="0%" stopColor="#ca8a04" stopOpacity={0.42} />
            <Stop offset="100%" stopColor="#3f2209" stopOpacity={0.84} />
          </SvgLinearGradient>
        </Defs>

        <Rect
          x={0}
          y={0}
          width={W}
          height={H}
          rx={11}
          fill="#12100d"
          stroke="rgba(255, 255, 255, 0.16)"
          strokeWidth={1.1}
        />

        {/* Calm, non-redundant chart caption */}
        {compact ? (
          <>
            <SvgText x={10} y={17} fill="#e2e8f0" fontSize={12.2} fontWeight="700">
              Terrain Profile &amp; Weapon Standoff
            </SvgText>
            <SvgText x={10} y={32} fill="#94a3b8" fontSize={11.8} fontWeight="600">
              {`[A] Blue → [B] Red · Vis Cap ${visCapKm.toFixed(1)} km`}
            </SvgText>
          </>
        ) : (
          <>
            <SvgText x={14} y={20} fill="#e2e8f0" fontSize={12.4} fontWeight="700">
              Terrain Elevation Profile &amp; Weapon Standoff Envelopes
            </SvgText>
            <SvgText
              x={W - 14}
              y={20}
              fill="#94a3b8"
              fontSize={11.8}
              fontWeight="600"
              textAnchor="end">
              {`[A] Blue → [B] Red · Vis Cap ${visCapKm.toFixed(1)} km`}
            </SvgText>
          </>
        )}

        {/* Horizontal Elevation Gridlines */}
        {yTicks.map((yt, idx) => {
          const py = yOfElev(yt);
          return (
            <G key={`yt_${idx}`}>
              <Line
                x1={padL}
                y1={py}
                x2={padL + plotW}
                y2={py}
                stroke="rgba(148, 163, 184, 0.16)"
                strokeDasharray="4,4"
                strokeWidth={1}
              />
              <SvgText
                x={padL - 5}
                y={py + 4}
                fill="#cbd5e1"
                fontSize={11.8}
                fontWeight="700"
                textAnchor="end">
                {`${yt}m`}
              </SvgText>
            </G>
          );
        })}

        {/* Min/Max Elevation Swath Envelope */}
        {swathBandPts ? (
          <Polygon
            points={swathBandPts}
            fill="rgba(56, 189, 248, 0.14)"
            stroke="rgba(56, 189, 248, 0.32)"
            strokeWidth={1}
          />
        ) : null}

        {/* Center-Lane Bare-Earth Profile Fill & Ridge Stroke */}
        {fillPath ? <Path d={fillPath} fill="url(#cofmTerrFill)" /> : null}
        {centerLinePts.length >= 2 ? (
          <Path
            d={`M ${centerLinePts.join(' L ')}`}
            fill="none"
            stroke="#fbbf24"
            strokeWidth={2.2}
          />
        ) : null}

        {/* Direct-Fire LOS Ray */}
        <Line
          x1={xA}
          y1={yA - 4}
          x2={xB}
          y2={yB - 4}
          stroke={transect.losClearPct >= 50 ? '#34d399' : '#f97316'}
          strokeWidth={1.7}
          strokeDasharray={transect.losClearPct >= 50 ? '7,4' : '3,4'}
        />

        {/* Weapon Effective Standoff Range Bars */}
        {weaponBands.map((wb) => {
          const effReach = wb.isIndirect ? wb.rangeKm : Math.min(wb.rangeKm, visCapKm);
          const spanFrac = Math.min(1, effReach / distKm);
          const xStart = wb.fromRed ? padL + plotW * (1 - spanFrac) : padL;
          const xEnd = wb.fromRed ? padL + plotW : padL + plotW * spanFrac;
          const lblX = wb.fromRed
            ? Math.max(padL + 6, xEnd - 6)
            : Math.min(padL + plotW - 6, xStart + 6);
          return (
            <G key={wb.label}>
              <Line
                x1={xStart}
                y1={wb.yRow}
                x2={xEnd}
                y2={wb.yRow}
                stroke={wb.color}
                strokeWidth={2.4}
                strokeOpacity={0.86}
              />
              <Circle cx={wb.fromRed ? xStart : xEnd} cy={wb.yRow} r={3} fill={wb.color} />
              <SvgText
                x={lblX}
                y={wb.yRow - 3}
                fill={wb.color}
                fontSize={11.8}
                fontWeight="700"
                textAnchor={wb.fromRed ? 'end' : 'start'}>
                {effReach < wb.rangeKm ? `${wb.label} (${visCapKm}km)` : wb.label}
              </SvgText>
            </G>
          );
        })}

        {/* Weather Dust / Brownout Visibility Wall Marker */}
        {visCapKm < distKm ? (
          <G>
            <Line
              x1={xOfKm(visCapKm)}
              y1={wpnTop}
              x2={xOfKm(visCapKm)}
              y2={terrTop + plotH}
              stroke="#f59e0b"
              strokeWidth={1.8}
              strokeDasharray="5,3"
            />
            <Rect
              x={Math.min(W - 144, Math.max(padL + 4, xOfKm(visCapKm) - 66))}
              y={terrTop + plotH - 23}
              width={132}
              height={18}
              rx={5}
              fill="rgba(120, 53, 15, 0.94)"
              stroke="#f59e0b"
              strokeWidth={1.1}
            />
            <SvgText
              x={Math.min(W - 78, Math.max(padL + 70, xOfKm(visCapKm)))}
              y={terrTop + plotH - 10}
              fill="#fef3c7"
              fontSize={11.8}
              fontWeight="700"
              textAnchor="middle">
              {`Vis Cap ${visCapKm.toFixed(1)} km`}
            </SvgText>
          </G>
        ) : null}

        {/* Blue [A] & Red [B] Endpoint Pins */}
        <Circle cx={xA} cy={yA} r={5.5} fill="#0284c7" stroke="#ffffff" strokeWidth={1.8} />
        <SvgText
          x={xA + 8}
          y={Math.max(terrTop + 13, yA - 10)}
          fill="#7dd3fc"
          fontSize={11.8}
          fontWeight="800">
          {`[A] ${Math.round(transect.elevOriginM)}m`}
        </SvgText>

        <Circle cx={xB} cy={yB} r={5.5} fill="#dc2626" stroke="#ffffff" strokeWidth={1.8} />
        <SvgText
          x={xB - 8}
          y={Math.max(terrTop + 13, yB - 16)}
          fill="#fca5a5"
          fontSize={11.8}
          fontWeight="800"
          textAnchor="end">
          {`[B] ${Math.round(transect.elevObjM)}m`}
        </SvgText>

        {/* Bottom Range Axis Labels */}
        <Line
          x1={padL}
          y1={terrTop + plotH}
          x2={padL + plotW}
          y2={terrTop + plotH}
          stroke="rgba(148, 163, 184, 0.40)"
          strokeWidth={1.1}
        />
        {xTicks.map((xt, idx) => (
          <SvgText
            key={`xt_${idx}`}
            x={xOfKm(xt)}
            y={H - (compact ? 8 : 10)}
            fill="#e2e8f0"
            fontSize={11.8}
            fontWeight="700"
            textAnchor={idx === 0 ? 'start' : idx === xTicks.length - 1 ? 'end' : 'middle'}>
            {idx === 0
              ? '0.0 km [A]'
              : idx === xTicks.length - 1
                ? `${xt.toFixed(2)} km [B]`
                : `${xt.toFixed(2)} km`}
          </SvgText>
        ))}
      </Svg>
    </View>
  );
}

// ============================================================================
// SVG 2: CLEAN 5-BAR VISUAL WATERFALL (ZERO PROSE SUBTITLES BETWEEN BARS)
//        (Strictly >= 11.8px font floor & preserveAspectRatio="xMidYMid meet")
// ============================================================================

export function CofmWaterfallSvg({
  evalRes,
  availWidth = 480,
}: {
  evalRes: CofmEvaluationResult;
  availWidth?: number;
}) {
  const W = Math.max(336, Math.min(680, Math.round(availWidth)));
  const compact = W < 415;
  const rowH = 44;
  const padT = 34;
  const padB = 10;

  // Map 6 engine stages cleanly onto the 5 calm visual waterfall bars:
  // 1. Start Strength -> 2. Terrain & Reach -> 3. Weather & Light -> 4. Fortification & EW -> 5. Net Combat Power
  const wf = evalRes.waterfall;
  const sStart = wf[1] || wf[0];
  const sTerr = wf[2] || sStart;
  const sEnv = wf[3] || sTerr;
  const sFort = wf[4] || sEnv;
  const sFinal = wf[5] || sFort;

  const netBlueMult = evalRes.blueFinalFe / Math.max(0.01, evalRes.blueStartFe);
  const netRedMult = evalRes.redFinalFe / Math.max(0.01, evalRes.redStartFe);

  const stages = [
    {
      key: 'start',
      label: '1. Start Strength',
      blueFe: sStart.blueFe,
      redFe: sStart.redFe,
      multTag:
        sStart.blueMult < 0.999 || sStart.redMult < 0.999
          ? `B ${sStart.blueMult.toFixed(2)}× · R ${sStart.redMult.toFixed(2)}×`
          : 'Turn Baseline FE',
      isFinal: false,
    },
    {
      key: 'terrain',
      label: '2. Terrain & Reach',
      blueFe: sTerr.blueFe,
      redFe: sTerr.redFe,
      multTag: `B ${sTerr.blueMult.toFixed(2)}× · R ${sTerr.redMult.toFixed(2)}×`,
      isFinal: false,
    },
    {
      key: 'weather',
      label: '3. Weather & Light',
      blueFe: sEnv.blueFe,
      redFe: sEnv.redFe,
      multTag: `B ${sEnv.blueMult.toFixed(2)}× · R ${sEnv.redMult.toFixed(2)}×`,
      isFinal: false,
    },
    {
      key: 'fort',
      label: '4. Fortification & EW',
      blueFe: sFort.blueFe,
      redFe: sFort.redFe,
      multTag: `B ${sFort.blueMult.toFixed(2)}× · R ${sFort.redMult.toFixed(2)}×`,
      isFinal: false,
    },
    {
      key: 'final',
      label: compact ? '5. Net Power' : '5. Net Combat Power',
      blueFe: sFinal.blueFe,
      redFe: sFinal.redFe,
      multTag: `Net B ${netBlueMult.toFixed(2)}× · R ${netRedMult.toFixed(2)}×`,
      isFinal: true,
    },
  ];

  const H = padT + stages.length * rowH + padB;
  const labelW = compact ? 132 : 158;
  const rightTagW = 66;
  const barAreaW = Math.max(70, W - labelW - rightTagW - 14);

  const maxFe = Math.max(0.5, ...stages.flatMap((s) => [s.blueFe, s.redFe]));

  return (
    <View style={styles.svgCardWrap}>
      <Svg
        viewBox={`0 0 ${W} ${H}`}
        width="100%"
        height={H}
        preserveAspectRatio="xMidYMid meet">
        <Rect
          x={0}
          y={0}
          width={W}
          height={H}
          rx={11}
          fill="#12100d"
          stroke="rgba(255, 255, 255, 0.16)"
          strokeWidth={1.1}
        />

        <SvgText x={12} y={21} fill="#e2e8f0" fontSize={12.4} fontWeight="800">
          {compact ? 'Combat Power Waterfall' : 'Combat Power Waterfall (1.00 FE = Mech Bn)'}
        </SvgText>
        <SvgText
          x={W - 12}
          y={21}
          fill="#cbd5e1"
          fontSize={11.8}
          fontWeight="700"
          textAnchor="end">
          Blue vs Red
        </SvgText>

        {stages.map((st, idx) => {
          const y0 = padT + idx * rowH;
          const bW = Math.max(4, (st.blueFe / maxFe) * barAreaW);
          const rW = Math.max(4, (st.redFe / maxFe) * barAreaW);
          return (
            <G key={st.key}>
              {st.isFinal ? (
                <Rect
                  x={5}
                  y={y0 - 2}
                  width={W - 10}
                  height={rowH - 2}
                  rx={8}
                  fill="rgba(56, 189, 248, 0.08)"
                  stroke="rgba(56, 189, 248, 0.34)"
                  strokeWidth={1}
                />
              ) : null}

              <SvgText
                x={12}
                y={y0 + 16}
                fill={st.isFinal ? '#ffffff' : '#e2e8f0'}
                fontSize={12.2}
                fontWeight={st.isFinal ? '800' : '700'}>
                {st.label}
              </SvgText>
              <SvgText x={12} y={y0 + 31} fill="#94a3b8" fontSize={11.8} fontWeight="600">
                {st.multTag}
              </SvgText>

              {/* Blue Bar + Right-Aligned Tabular FE */}
              <Rect x={labelW} y={y0 + 5} width={bW} height={12} rx={3.5} fill="#38bdf8" />
              <SvgText
                x={W - 12}
                y={y0 + 15.5}
                fill="#bae6fd"
                fontSize={11.9}
                fontWeight="800"
                textAnchor="end">
                {`${st.blueFe.toFixed(2)} FE`}
              </SvgText>

              {/* Red Bar + Right-Aligned Tabular FE */}
              <Rect x={labelW} y={y0 + 21} width={rW} height={12} rx={3.5} fill="#ef4444" />
              <SvgText
                x={W - 12}
                y={y0 + 31.5}
                fill="#fecaca"
                fontSize={11.9}
                fontWeight="800"
                textAnchor="end">
                {`${st.redFe.toFixed(2)} FE`}
              </SvgText>
            </G>
          );
        })}
      </Svg>
    </View>
  );
}

// ============================================================================
// MAIN MODAL COMPONENT
// ============================================================================

export function CofmWargameModal({
  hasActiveMapOverlay,
  onClearMapOverlay,
}: CofmWargameModalProps = {}) {
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const isWideDesktop = width >= 1040;
  const isCompactMobile = width < 700;
  const isTwoColStep2 = width >= 520;
  const mapOverlayBridge = useCofmMapOverlayBridge();
  const showHideMapOverlayBtn = Boolean(hasActiveMapOverlay ?? mapOverlayBridge.active);

  // Accurate SVG container widths so SVG text renders 1:1 >= 12px on every screen
  const modalPixelW = Math.min(isWideDesktop ? 1380 : 980, width - (isCompactMobile ? 12 : 20));
  const leftSvgAvailWidth = isWideDesktop
    ? Math.max(420, Math.round((modalPixelW - 40) * 0.56) - 26)
    : Math.max(336, modalPixelW - (isCompactMobile ? 44 : 54));
  const rightSvgAvailWidth = isWideDesktop
    ? Math.max(380, Math.min(500, Math.round((modalPixelW - 40) * 0.44) - 26))
    : leftSvgAvailWidth;

  const { modalOpen, activeStep, activeCorridorIndex, corridorSlots, state, savedLog } =
    useCofmStore();

  const [desktopFilter, setDesktopFilter] = useState<'ALL' | 1 | 2 | 3>('ALL');
  const [activeDropdown, setActiveDropdown] = useState<ActiveDropdownPayload | null>(null);
  const [landmarkPickerSlot, setLandmarkPickerSlot] = useState<'A' | 'B' | null>(null);
  const [landmarkSearch, setLandmarkSearch] = useState('');
  const [landmarkGroupFilter, setLandmarkGroupFilter] = useState<
    'ALL' | 'PASS' | 'KEY_TERRAIN' | 'OFFICIAL_OP' | 'NAI' | 'RED_PAA'
  >('ALL');
  const [addUnitSide, setAddUnitSide] = useState<'BLUE' | 'RED' | null>(null);
  const [addUnitSearch, setAddUnitSearch] = useState('');
  const [addUnitRoleFilter, setAddUnitRoleFilter] = useState<'ALL' | CofmRoleCategory>('ALL');
  const [addUnitCatFilter, setAddUnitCatFilter] = useState<
    'ALL' | 'BATTALIONS' | 'COMPANIES' | 'BATTERIES' | 'PLATOONS_SLICES'
  >('ALL');
  const [expandedPickerNotesId, setExpandedPickerNotesId] = useState<string | null>(null);
  const [toastBanner, setToastBanner] = useState<string | null>(null);

  const dropdownCtx = useMemo<DropdownPortalContextValue>(
    () => ({
      activeId: activeDropdown?.id ?? null,
      openDropdown: (payload) => setActiveDropdown(payload),
      closeDropdown: () => setActiveDropdown(null),
    }),
    [activeDropdown?.id],
  );

  const evalRes = useMemo(() => evaluateCofmScenario(state), [state]);

  // Fire authoritative FM 6-0 Verdict Tier flip haptics (skipping initial mount & corridor tab switches)
  const prevVerdictRef = useRef<{
    mounted: boolean;
    corridorIdx: CofmCorridorSlotId;
    verdict: CofmEvaluationResult['verdict'];
  }>({
    mounted: false,
    corridorIdx: activeCorridorIndex,
    verdict: evalRes.verdict,
  });
  const wasModalOpenRef = useRef<boolean>(modalOpen);

  useEffect(() => {
    if (!modalOpen) {
      wasModalOpenRef.current = false;
      return;
    }
    if (
      !prevVerdictRef.current.mounted ||
      !wasModalOpenRef.current ||
      prevVerdictRef.current.corridorIdx !== activeCorridorIndex
    ) {
      wasModalOpenRef.current = true;
      prevVerdictRef.current = {
        mounted: true,
        corridorIdx: activeCorridorIndex,
        verdict: evalRes.verdict,
      };
      return;
    }
    if (prevVerdictRef.current.verdict !== evalRes.verdict) {
      prevVerdictRef.current = {
        mounted: true,
        corridorIdx: activeCorridorIndex,
        verdict: evalRes.verdict,
      };
      if (evalRes.verdict === 'FAVORABLE') {
        triggerHaptic('success', 180);
      } else if (evalRes.verdict === 'UNFAVORABLE') {
        triggerHaptic('warning', 180);
      }
    }
  }, [modalOpen, activeCorridorIndex, evalRes.verdict]);
  const corridorQuickSummaries = useMemo(
    () =>
      corridorSlots.map((slotState, idx) => {
        const ev = idx === activeCorridorIndex ? evalRes : evaluateCofmScenario(slotState);
        const dotColor =
          ev.verdict === 'FAVORABLE'
            ? '#34d399'
            : ev.verdict === 'MARGINAL RISK'
              ? '#fbbf24'
              : '#f87171';
        return { idx: idx as CofmCorridorSlotId, dotColor, turn: slotState.turnNumber };
      }),
    [corridorSlots, activeCorridorIndex, evalRes],
  );
  const allLandmarks = useMemo(() => getAllCofmCatalogLandmarks(), []);

  const landmarkSearchMatched = useMemo(() => {
    if (!landmarkPickerSlot) return [];
    const q = landmarkSearch.trim().toLowerCase();
    if (!q) return allLandmarks;
    const tokens = q.split(/\s+/).filter(Boolean);
    return allLandmarks.filter((lm) => {
      const hay = `${lm.label} ${lm.point.label} ${lm.point.mgrs} ${lm.group}`.toLowerCase();
      return tokens.every((tok) => hay.includes(tok));
    });
  }, [allLandmarks, landmarkPickerSlot, landmarkSearch]);

  const landmarkGroupCounts = useMemo(
    () => ({
      ALL: landmarkSearchMatched.length,
      PASS: landmarkSearchMatched.filter((l) => l.group === 'PASS').length,
      KEY_TERRAIN: landmarkSearchMatched.filter((l) => l.group === 'KEY_TERRAIN').length,
      OFFICIAL_OP: landmarkSearchMatched.filter((l) => l.group === 'OFFICIAL_OP').length,
      NAI: landmarkSearchMatched.filter((l) => l.group === 'NAI').length,
      RED_PAA: landmarkSearchMatched.filter((l) => l.group === 'RED_PAA').length,
    }),
    [landmarkSearchMatched],
  );

  const filteredLandmarks = useMemo(
    () =>
      landmarkGroupFilter === 'ALL'
        ? landmarkSearchMatched
        : landmarkSearchMatched.filter((lm) => lm.group === landmarkGroupFilter),
    [landmarkSearchMatched, landmarkGroupFilter],
  );

  const sideTemplates = useMemo(
    () => (addUnitSide ? getTemplatesForSide(addUnitSide, state.threatActor) : []),
    [addUnitSide, state.threatActor],
  );

  const searchMatchedUnitTemplates = useMemo(
    () => sideTemplates.filter((t) => matchesCofmTemplateSearch(t, addUnitSearch)),
    [sideTemplates, addUnitSearch],
  );

  const unitRoleCounts = useMemo(() => {
    const base = searchMatchedUnitTemplates.filter((t) =>
      addUnitCatFilter === 'ALL' ? true : t.categoryGroup === addUnitCatFilter,
    );
    const counts: Record<string, number> = { ALL: base.length };
    for (const rc of COFM_ROLE_CATEGORIES) {
      counts[rc.id] = base.filter((t) => t.roleCategory === rc.id).length;
    }
    return counts;
  }, [searchMatchedUnitTemplates, addUnitCatFilter]);

  const unitEchelonCounts = useMemo(() => {
    const base = searchMatchedUnitTemplates.filter((t) =>
      addUnitRoleFilter === 'ALL' ? true : t.roleCategory === addUnitRoleFilter,
    );
    return {
      ALL: base.length,
      BATTALIONS: base.filter((t) => t.categoryGroup === 'BATTALIONS').length,
      COMPANIES: base.filter((t) => t.categoryGroup === 'COMPANIES').length,
      BATTERIES: base.filter((t) => t.categoryGroup === 'BATTERIES').length,
      PLATOONS_SLICES: base.filter((t) => t.categoryGroup === 'PLATOONS_SLICES').length,
    };
  }, [searchMatchedUnitTemplates, addUnitRoleFilter]);

  const filteredUnitTemplates = useMemo(
    () =>
      searchMatchedUnitTemplates.filter(
        (t) =>
          (addUnitRoleFilter === 'ALL' || t.roleCategory === addUnitRoleFilter) &&
          (addUnitCatFilter === 'ALL' || t.categoryGroup === addUnitCatFilter),
      ),
    [searchMatchedUnitTemplates, addUnitRoleFilter, addUnitCatFilter],
  );

  if (!modalOpen) return null;

  const showQuickToast = (msg: string) => {
    setToastBanner(msg);
    setTimeout(() => {
      setToastBanner((cur) => (cur === msg ? null : cur));
    }, 3000);
  };

  const handleViewSwathOnLiveMap = (activatePicker = false) => {
    triggerHaptic('medium');
    setActiveDropdown(null);
    dispatchMapCommand({
      type: 'SET_COFM_SWATH',
      origin: evalRes.transect.origin,
      objective: evalRes.transect.objective,
      frontageM: evalRes.activeFrontageM,
      echelonLabel: evalRes.frontageEchelonLabel,
      flyTo: true,
      activatePicker,
    } as any);
    closeCofmWargame();
    router.navigate('/map');
  };

  const handleClearMapOverlayFromModal = () => {
    triggerHaptic('light', 40);
    if (onClearMapOverlay) {
      onClearMapOverlay();
    } else if (mapOverlayBridge.clearFn) {
      mapOverlayBridge.clearFn();
    } else {
      dispatchMapCommand({ type: 'CLEAR_COFM_SWATH' });
    }
    showQuickToast('Hidden COFM [A→B] overlay on Live Map (forces & sliders preserved).');
  };

  const handleSaveAssessment = () => {
    const saved = saveCurrentCofmAssessment();
    triggerHaptic('success');
    showQuickToast(`Saved "${saved.title}" (${savedLog.length + 1} stored).`);
  };

  const handleCopyS3 = () => {
    copyTextCrossPlatform(evalRes.s3MdmpReadout);
    triggerHaptic('success');
    showQuickToast('Copied S3 MDMP Wargame Readout to clipboard.');
  };

  const hasActiveUnitFilters =
    addUnitSearch.trim().length > 0 || addUnitRoleFilter !== 'ALL' || addUnitCatFilter !== 'ALL';
  const hasActiveLandmarkFilters =
    landmarkSearch.trim().length > 0 || landmarkGroupFilter !== 'ALL';

  const roleTriggerLabel =
    addUnitRoleFilter === 'ALL'
      ? 'Role: All'
      : `Role: ${getCofmRoleMeta(addUnitRoleFilter).label.split(' ')[0]}`;

  const echTriggerLabel =
    addUnitCatFilter === 'ALL'
      ? isCompactMobile
        ? 'Ech: All'
        : 'Echelon: All'
      : addUnitCatFilter === 'BATTALIONS'
        ? 'Ech: Bn'
        : addUnitCatFilter === 'COMPANIES'
          ? 'Ech: Co'
          : addUnitCatFilter === 'BATTERIES'
            ? 'Ech: Btry'
            : 'Ech: Plt';

  const landmarkTypeLabels: Record<typeof landmarkGroupFilter, string> = {
    ALL: `Type: All (${landmarkGroupCounts.ALL})`,
    PASS: `Passes (${landmarkGroupCounts.PASS})`,
    KEY_TERRAIN: `KT (${landmarkGroupCounts.KEY_TERRAIN})`,
    OFFICIAL_OP: `OPs (${landmarkGroupCounts.OFFICIAL_OP})`,
    NAI: `NAIs (${landmarkGroupCounts.NAI})`,
    RED_PAA: `PAAs (${landmarkGroupCounts.RED_PAA})`,
  };

  const mobileStepTab: 1 | 2 | 3 | 4 | 'LOG' = activeStep;

  return (
    <Modal
      visible={modalOpen}
      transparent
      animationType="fade"
      onRequestClose={() => {
        if (activeDropdown) {
          setActiveDropdown(null);
          return;
        }
        closeCofmWargame();
      }}>
      <DropdownPortalContext.Provider value={dropdownCtx}>
        <View
          style={[
            styles.backdrop,
            isCompactMobile && { paddingHorizontal: 6 },
            {
              paddingTop: Math.max(isCompactMobile ? 6 : 10, insets.top + 4),
              paddingBottom: Math.max(isCompactMobile ? 6 : 10, insets.bottom + 4),
            },
          ]}>
          <View
            style={[
              styles.modalFrame,
              isCompactMobile && { height: '97%' },
              isWideDesktop && styles.modalFrameWide,
            ]}>
            <TacticalGlassView
              variant="sheet"
              borderRadius={isCompactMobile ? 20 : 24}
              style={{ flex: 1 }}
              contentStyle={[styles.modalInner, isCompactMobile && { padding: 10, gap: 7 }]}>
              {/* UPGRADE 5: SINGLE-ROW CALM HEADER (ZERO TELEMETRY / BADGE CLUSTERS) */}
              {isCompactMobile ? (
                <View style={{ gap: 6 }}>
                  <View style={styles.calmHdrRow}>
                    <Text style={styles.modalTitleCompact} numberOfLines={1}>
                      {`COFM Wargame · Turn ${state.turnNumber}`}
                    </Text>
                    <View style={styles.hdrActionsInline}>
                      <TacticalDropdown
                        id="hdr-threat-mobile"
                        testId="cofm-threat-dropdown"
                        compact
                        menuTitle="Opposing Threat Force"
                        menuMinWidth={240}
                        triggerLabel={`Threat: ${state.threatActor === 'OLVANA' ? 'Olvana' : 'Donovia'}`}
                        options={[
                          {
                            value: 'OLVANA',
                            label: 'Olvana · OPAA',
                            subtitle: 'ATP 7-100.3 Combined Arms Brigades (ZTZ-99A / ZBL-08 / PCL-181)',
                            selected: state.threatActor === 'OLVANA',
                          },
                          {
                            value: 'DONOVIA',
                            label: 'Donovia · DGF',
                            subtitle: 'TC 7-100.2 BTGs & MRBs (T-90M / BMP-3 / 2S19M1)',
                            selected: state.threatActor === 'DONOVIA',
                          },
                        ]}
                        onSelect={(v) => setThreatActor(v as ThreatActorId)}
                      />
                      <CalmActionButton
                        label="✕"
                        compact
                        testId="cofm-close-btn"
                        onPress={() => closeCofmWargame()}
                      />
                    </View>
                  </View>

                  <View style={styles.mobileActionToolbar}>
                    <CalmActionButton
                      label="Map A→B"
                      compact
                      style={{ flex: 1 }}
                      onPress={() => handleViewSwathOnLiveMap(false)}
                    />
                    {showHideMapOverlayBtn ? (
                      <Pressable
                        testID="cofm-header-hide-map-btn"
                        accessibilityRole="button"
                        accessibilityLabel="Hide COFM overlay from Live Map"
                        onPress={handleClearMapOverlayFromModal}
                        style={({ pressed }) => [
                          styles.hideMapOverlayBtn,
                          styles.hideMapOverlayBtnCompact,
                          pressed && { opacity: 0.86, transform: [{ scale: 0.98 }] },
                        ]}>
                        <Text style={styles.hideMapOverlayBtnTxt} numberOfLines={1}>
                          Hide Map ✕
                        </Text>
                      </Pressable>
                    ) : null}
                    <CalmActionButton
                      label="Save ★"
                      compact
                      style={{ flex: 1 }}
                      onPress={handleSaveAssessment}
                    />
                    <CalmActionButton
                      label={`Log (${savedLog.length})`}
                      compact
                      active={activeStep === 'LOG'}
                      style={{ flex: 1 }}
                      onPress={() =>
                        setCofmActiveStep(activeStep === 'LOG' ? 4 : 'LOG')
                      }
                    />
                    <CalmActionButton
                      label="Copy S3"
                      compact
                      style={{ flex: 1 }}
                      onPress={handleCopyS3}
                    />
                  </View>

                  {/* CLEAN 4-STEP MOBILE TABS */}
                  <View style={styles.mobileStepTabsRow}>
                    {(
                      [
                        [1, '1. Terrain'],
                        [2, '2. Conditions'],
                        [3, '3. Forces'],
                        [4, '4. Verdict'],
                      ] as const
                    ).map(([sid, slbl]) => {
                      const isAct = mobileStepTab === sid;
                      return (
                        <Pressable
                          key={sid}
                          testID={`cofm-step-tab-${sid}`}
                          onPress={() => {
                            triggerHaptic('selection');
                            setCofmActiveStep(sid);
                          }}
                          style={[
                            styles.mobileStepTabBtn,
                            sid === 2 && { flex: 1.24 },
                            sid !== 2 && { flex: 0.92 },
                            isAct && styles.mobileStepTabBtnActive,
                          ]}>
                          <Text
                            style={[
                              styles.mobileStepTabTxt,
                              isAct && styles.mobileStepTabTxtActive,
                            ]}
                            numberOfLines={1}>
                            {slbl}
                          </Text>
                        </Pressable>
                      );
                    })}
                  </View>
                </View>
              ) : (
                <View style={styles.calmHdrRow}>
                  <View style={styles.hdrLeftCluster}>
                    <Text style={styles.modalTitle} numberOfLines={1}>
                      {`COFM Wargame · Turn ${state.turnNumber}`}
                    </Text>
                    {isWideDesktop ? (
                      <View style={styles.desktopSegmentGroup}>
                        {(
                          [
                            ['ALL', 'All 1–3'],
                            [1, '1. Terrain'],
                            [2, '2. Conditions'],
                            [3, '3. Forces'],
                          ] as const
                        ).map(([fid, flbl]) => {
                          const isAct = activeStep !== 'LOG' && desktopFilter === fid;
                          return (
                            <Pressable
                              key={String(fid)}
                              testID={`cofm-desktop-filter-${fid}`}
                              onPress={() => {
                                triggerHaptic('selection');
                                setDesktopFilter(fid);
                                if (activeStep === 'LOG') {
                                  setCofmActiveStep(typeof fid === 'number' ? fid : 1);
                                }
                              }}
                              style={[
                                styles.desktopSegBtn,
                                isAct && styles.desktopSegBtnActive,
                              ]}>
                              <Text
                                style={[
                                  styles.desktopSegTxt,
                                  isAct && styles.desktopSegTxtActive,
                                ]}>
                                {flbl}
                              </Text>
                            </Pressable>
                          );
                        })}
                      </View>
                    ) : null}
                  </View>

                  <View style={styles.hdrRightCluster}>
                    <TacticalDropdown
                      id="hdr-threat-desktop"
                      testId="cofm-threat-dropdown"
                      menuTitle="Opposing Threat Force"
                      menuMinWidth={260}
                      triggerLabel={`Threat: ${state.threatActor === 'OLVANA' ? 'Olvana' : 'Donovia'}`}
                      options={[
                        {
                          value: 'OLVANA',
                          label: 'Olvana · OPAA',
                          subtitle: 'ATP 7-100.3 Combined Arms Brigades (ZTZ-99A / ZBL-08 / PCL-181)',
                          selected: state.threatActor === 'OLVANA',
                        },
                        {
                          value: 'DONOVIA',
                          label: 'Donovia · DGF',
                          subtitle: 'TC 7-100.2 BTGs & MRBs (T-90M / BMP-3 / 2S19M1)',
                          selected: state.threatActor === 'DONOVIA',
                        },
                      ]}
                      onSelect={(v) => setThreatActor(v as ThreatActorId)}
                    />
                    <CalmActionButton
                      label="Map A→B"
                      onPress={() => handleViewSwathOnLiveMap(false)}
                    />
                    {showHideMapOverlayBtn ? (
                      <Pressable
                        testID="cofm-header-hide-map-btn"
                        accessibilityRole="button"
                        accessibilityLabel="Hide COFM overlay from Live Map"
                        onPress={handleClearMapOverlayFromModal}
                        style={({ pressed }) => [
                          styles.hideMapOverlayBtn,
                          pressed && { opacity: 0.86, transform: [{ scale: 0.98 }] },
                        ]}>
                        <Text style={styles.hideMapOverlayBtnTxt} numberOfLines={1}>
                          Hide Map ✕
                        </Text>
                      </Pressable>
                    ) : null}
                    <CalmActionButton
                      label="Save ★"
                      onPress={handleSaveAssessment}
                    />
                    <CalmActionButton
                      label={`Log (${savedLog.length})`}
                      active={activeStep === 'LOG'}
                      onPress={() =>
                        setCofmActiveStep(activeStep === 'LOG' ? 1 : 'LOG')
                      }
                    />
                    <CalmActionButton label="Copy S3" onPress={handleCopyS3} />
                    <CalmActionButton
                      label="✕"
                      testId="cofm-close-btn"
                      onPress={() => closeCofmWargame()}
                    />
                  </View>
                </View>
              )}

              {/* Tablet (700..1039px) step tabs */}
              {!isCompactMobile && !isWideDesktop ? (
                <View style={styles.mobileStepTabsRow}>
                  {(
                    [
                      [1, '1. Terrain'],
                      [2, '2. Conditions'],
                      [3, '3. Forces'],
                      [4, '4. Verdict'],
                    ] as const
                  ).map(([sid, slbl]) => {
                    const isAct = activeStep === sid;
                    return (
                      <Pressable
                        key={sid}
                        testID={`cofm-step-tab-${sid}`}
                        onPress={() => {
                          triggerHaptic('selection');
                          setCofmActiveStep(sid);
                        }}
                        style={[
                          styles.mobileStepTabBtn,
                          isAct && styles.mobileStepTabBtnActive,
                        ]}>
                        <Text
                          style={[
                            styles.mobileStepTabTxt,
                            isAct && styles.mobileStepTabTxtActive,
                          ]}>
                          {slbl}
                        </Text>
                      </Pressable>
                    );
                  })}
                </View>
              ) : null}

              {/* CALM 1-LINE 3-CORRIDOR PARALLEL WORKSPACE SWITCHER + MULTI-CORRIDOR SYNC EXPORT */}
              {activeStep !== 'LOG' ? (
                <View style={styles.corridorSwitcherBar} testID="cofm-corridor-switcher-bar">
                  <View style={styles.corridorTabsGroup}>
                    {corridorQuickSummaries.map((c) => {
                      const isAct = activeCorridorIndex === c.idx;
                      const lbl = isTwoColStep2
                        ? `Corridor ${c.idx + 1}`
                        : `Corr ${c.idx + 1}`;
                      return (
                        <Pressable
                          key={`corr_${c.idx}`}
                          testID={`cofm-corridor-tab-${c.idx + 1}`}
                          accessibilityRole="button"
                          onPress={() => {
                            triggerHaptic('selection', 45);
                            setActiveCofmCorridor(c.idx);
                          }}
                          style={[
                            styles.corridorSegBtn,
                            isAct && styles.corridorSegBtnActive,
                          ]}>
                          <View
                            style={[
                              styles.corridorVerdictDot,
                              { backgroundColor: c.dotColor },
                            ]}
                          />
                          <Text
                            style={[
                              styles.corridorSegTxt,
                              isAct && styles.corridorSegTxtActive,
                            ]}
                            numberOfLines={1}>
                            {lbl}
                          </Text>
                        </Pressable>
                      );
                    })}
                  </View>

                  <View style={styles.corridorExportCluster}>
                    <CalmActionButton
                      label={isTwoColStep2 ? 'Sync CSV' : 'CSV'}
                      compact
                      testId="cofm-export-corridors-csv-btn"
                      onPress={() => {
                        copyTextCrossPlatform(exportMultiCorridorSyncMatrix('CSV'));
                        triggerHaptic('success');
                        showQuickToast('Copied 3-Corridor S3 COA Sync Matrix (CSV) to clipboard.');
                      }}
                    />
                    <CalmActionButton
                      label={isTwoColStep2 ? 'Sync Matrix' : 'Sync MD'}
                      compact
                      testId="cofm-export-corridors-md-btn"
                      onPress={() => {
                        copyTextCrossPlatform(exportMultiCorridorSyncMatrix('MARKDOWN'));
                        triggerHaptic('success');
                        showQuickToast('Copied 3-Corridor S3 COA Sync Matrix (Markdown) to clipboard.');
                      }}
                    />
                  </View>
                </View>
              ) : null}

              {toastBanner ? (
                <View style={styles.toastBar}>
                  <Text style={styles.toastTxt}>{toastBanner}</Text>
                </View>
              ) : null}

              {/* MAIN WORKSPACE BODY */}
              {activeStep === 'LOG' ? (
                <ScrollView
                  style={{ flex: 1 }}
                  contentContainerStyle={styles.scrollBody}
                  showsVerticalScrollIndicator={false}>
                  <SavedLogArchivePane
                    savedLog={savedLog}
                    onBack={() => setCofmActiveStep(isWideDesktop ? 1 : 4)}
                    onToast={showQuickToast}
                  />
                </ScrollView>
              ) : isWideDesktop ? (
                <View style={[styles.bodyColumns, styles.bodyColumnsSplit]}>
                  {/* LEFT COLUMN: DECLUTTERED INPUTS (STEPS 1-3) */}
                  <ScrollView
                    style={{ flex: 1.22 }}
                    contentContainerStyle={styles.scrollBody}
                    showsVerticalScrollIndicator={false}
                    keyboardShouldPersistTaps="handled">
                    {desktopFilter === 'ALL' || desktopFilter === 1 ? (
                      <Step1LidarVectorPane
                        state={state}
                        evalRes={evalRes}
                        svgAvailWidth={leftSvgAvailWidth}
                        isCompactMobile={false}
                        onOpenLandmarkPicker={(slot) => {
                          setLandmarkSearch('');
                          setLandmarkGroupFilter('ALL');
                          setLandmarkPickerSlot(slot);
                        }}
                        hasActiveMapOverlay={showHideMapOverlayBtn}
                        onClearMapOverlay={handleClearMapOverlayFromModal}
                        onPickOnLiveMap={() => handleViewSwathOnLiveMap(true)}
                      />
                    ) : null}
                    {desktopFilter === 'ALL' || desktopFilter === 2 ? (
                      <Step2EnvironmentPane
                        state={state}
                        evalRes={evalRes}
                        isTwoCol={true}
                        onToast={showQuickToast}
                      />
                    ) : null}
                    {desktopFilter === 'ALL' || desktopFilter === 3 ? (
                      <Step3ForceComposerPane
                        state={state}
                        evalRes={evalRes}
                        isCompactMobile={false}
                        onOpenAddModal={(side) => {
                          setAddUnitSearch('');
                          setAddUnitRoleFilter('ALL');
                          setAddUnitCatFilter('ALL');
                          setExpandedPickerNotesId(null);
                          setAddUnitSide(side);
                        }}
                      />
                    ) : null}
                  </ScrollView>

                  {/* RIGHT COLUMN: CALM PROGRESSIVE-DISCLOSURE S3 OUTPUT PANEL */}
                  <ScrollView
                    style={styles.desktopSideRail}
                    contentContainerStyle={styles.scrollBody}
                    showsVerticalScrollIndicator={false}
                    keyboardShouldPersistTaps="handled">
                    <CofmS3OutputPanel
                      state={state}
                      evalRes={evalRes}
                      svgAvailWidth={rightSvgAvailWidth}
                      isCompactMobile={false}
                      onToast={showQuickToast}
                    />
                  </ScrollView>
                </View>
              ) : (
                <ScrollView
                  style={{ flex: 1 }}
                  contentContainerStyle={styles.scrollBody}
                  showsVerticalScrollIndicator={false}
                  keyboardShouldPersistTaps="handled">
                  {activeStep === 1 ? (
                    <Step1LidarVectorPane
                      state={state}
                      evalRes={evalRes}
                      svgAvailWidth={leftSvgAvailWidth}
                      isCompactMobile={isCompactMobile}
                      onOpenLandmarkPicker={(slot) => {
                        setLandmarkSearch('');
                        setLandmarkGroupFilter('ALL');
                        setLandmarkPickerSlot(slot);
                      }}
                      hasActiveMapOverlay={showHideMapOverlayBtn}
                      onClearMapOverlay={handleClearMapOverlayFromModal}
                      onPickOnLiveMap={() => handleViewSwathOnLiveMap(true)}
                    />
                  ) : activeStep === 2 ? (
                    <Step2EnvironmentPane
                      state={state}
                      evalRes={evalRes}
                      isTwoCol={isTwoColStep2}
                      onToast={showQuickToast}
                    />
                  ) : activeStep === 3 ? (
                    <Step3ForceComposerPane
                      state={state}
                      evalRes={evalRes}
                      isCompactMobile={isCompactMobile}
                      onOpenAddModal={(side) => {
                        setAddUnitSearch('');
                        setAddUnitRoleFilter('ALL');
                        setAddUnitCatFilter('ALL');
                        setExpandedPickerNotesId(null);
                        setAddUnitSide(side);
                      }}
                    />
                  ) : (
                    <CofmS3OutputPanel
                      state={state}
                      evalRes={evalRes}
                      svgAvailWidth={rightSvgAvailWidth}
                      isCompactMobile={isCompactMobile}
                      onToast={showQuickToast}
                    />
                  )}
                </ScrollView>
              )}
            </TacticalGlassView>
          </View>

          {/* SUB-MODAL 1: CATALOG LANDMARK PICKER FOR BLUE [A] OR RED [B] */}
          {landmarkPickerSlot ? (
            <View
              style={[
                styles.subModalOverlay,
                isCompactMobile && {
                  paddingHorizontal: 8,
                  paddingTop: Math.max(8, insets.top + 4),
                  paddingBottom: Math.max(8, insets.bottom + 4),
                },
              ]}>
              <View style={[styles.subModalCard, isCompactMobile && styles.subModalCardCompact]}>
                <View style={styles.subModalHeaderRow}>
                  <Text style={styles.subModalTitle} numberOfLines={1}>
                    {landmarkPickerSlot === 'A'
                      ? 'Select Blue Origin [A]'
                      : 'Select Red Objective [B]'}
                  </Text>
                  <View style={styles.hdrActionsInline}>
                    {hasActiveLandmarkFilters ? (
                      <Pressable
                        testID="cofm-landmark-reset-filters"
                        onPress={() => {
                          triggerHaptic('selection');
                          setLandmarkSearch('');
                          setLandmarkGroupFilter('ALL');
                        }}
                        style={styles.inlineResetBtn}>
                        <Text style={styles.inlineResetTxt}>Reset</Text>
                      </Pressable>
                    ) : null}
                    <CalmActionButton
                      label="✕"
                      compact
                      onPress={() => setLandmarkPickerSlot(null)}
                    />
                  </View>
                </View>

                {/* SINGLE SEARCH + TYPE DROPDOWN TOOLBAR ROW (0 CATEGORY PILL GRIDS!) */}
                <View style={styles.singleFilterToolbar}>
                  <View style={{ flex: 1, minWidth: 0 }}>
                    <CofmSearchField
                      value={landmarkSearch}
                      onChangeText={setLandmarkSearch}
                      placeholder="Search pass, KT, OP, MGRS..."
                      testId="cofm-landmark-search-input"
                      clearTestId="cofm-landmark-search-clear"
                    />
                  </View>
                  <TacticalDropdown
                    id="landmark-type-filter"
                    testId="cofm-landmark-type-dropdown"
                    compact={isCompactMobile}
                    accentActive={landmarkGroupFilter !== 'ALL'}
                    menuTitle="Filter Landmark Category"
                    menuMinWidth={240}
                    triggerLabel={landmarkTypeLabels[landmarkGroupFilter]}
                    options={[
                      {
                        value: 'ALL',
                        label: `All Landmarks (${landmarkGroupCounts.ALL})`,
                        selected: landmarkGroupFilter === 'ALL',
                      },
                      {
                        value: 'PASS',
                        label: `Passes (${landmarkGroupCounts.PASS})`,
                        selected: landmarkGroupFilter === 'PASS',
                        dimmed: landmarkGroupCounts.PASS === 0,
                      },
                      {
                        value: 'KEY_TERRAIN',
                        label: `Key Terrain K1–K21 (${landmarkGroupCounts.KEY_TERRAIN})`,
                        selected: landmarkGroupFilter === 'KEY_TERRAIN',
                        dimmed: landmarkGroupCounts.KEY_TERRAIN === 0,
                      },
                      {
                        value: 'OFFICIAL_OP',
                        label: `OPs & COPs (${landmarkGroupCounts.OFFICIAL_OP})`,
                        selected: landmarkGroupFilter === 'OFFICIAL_OP',
                        dimmed: landmarkGroupCounts.OFFICIAL_OP === 0,
                      },
                      {
                        value: 'NAI',
                        label: `60-NAI Catalog (${landmarkGroupCounts.NAI})`,
                        selected: landmarkGroupFilter === 'NAI',
                        dimmed: landmarkGroupCounts.NAI === 0,
                      },
                      {
                        value: 'RED_PAA',
                        label: `Red PAAs (${landmarkGroupCounts.RED_PAA})`,
                        selected: landmarkGroupFilter === 'RED_PAA',
                        dimmed: landmarkGroupCounts.RED_PAA === 0,
                      },
                    ]}
                    onSelect={(v) => setLandmarkGroupFilter(v as typeof landmarkGroupFilter)}
                  />
                </View>

                <ScrollView
                  style={{ flexShrink: 1, maxHeight: isCompactMobile ? 560 : 480 }}
                  contentContainerStyle={{ gap: 5, paddingBottom: 4 }}
                  keyboardShouldPersistTaps="handled">
                  {filteredLandmarks.length === 0 ? (
                    <View style={styles.emptyFilterBox}>
                      <Text style={styles.boldWhiteTxt}>No landmarks match active filters</Text>
                      <CalmActionButton
                        label="Reset Filters"
                        ember
                        onPress={() => {
                          setLandmarkSearch('');
                          setLandmarkGroupFilter('ALL');
                        }}
                      />
                    </View>
                  ) : (
                    filteredLandmarks.map((lm: CofmCatalogLandmark) => (
                      <Pressable
                        key={lm.id}
                        onPress={() => {
                          triggerHaptic('selection');
                          updateCofmState((prev) => ({
                            ...prev,
                            selectedPresetId: null,
                            liveMapTransect: null,
                            ...(landmarkPickerSlot === 'A'
                              ? { origin: lm.point }
                              : { objective: lm.point }),
                          }));
                          setLandmarkPickerSlot(null);
                        }}
                        style={({ pressed }) => [
                          styles.slimPickerRow,
                          pressed && { borderColor: '#38bdf8', opacity: 0.9 },
                        ]}>
                        <View style={{ flex: 1, minWidth: 0 }}>
                          <Text style={styles.slimUnitTitle} numberOfLines={1}>
                            {lm.label}
                          </Text>
                          <Text style={styles.slimUnitMeta} numberOfLines={1}>
                            {`${lm.point.mgrs} · ${Math.round(lm.point.elevM)}m`}
                          </Text>
                        </View>
                        <Text style={styles.slimGroupTag}>
                          {lm.group === 'OFFICIAL_OP'
                            ? 'OP/COP'
                            : lm.group === 'KEY_TERRAIN'
                              ? 'KT'
                              : lm.group === 'RED_PAA'
                                ? 'PAA'
                                : lm.group}
                        </Text>
                      </Pressable>
                    ))
                  )}
                </ScrollView>
              </View>
            </View>
          ) : null}

          {/* SUB-MODAL 2: SLIM UNIT PICKER (SINGLE TOOLBAR ROW + 7-10 VISIBLE UNITS ON IPHONE) */}
          {addUnitSide ? (
            <View
              style={[
                styles.subModalOverlay,
                isCompactMobile && {
                  paddingHorizontal: 6,
                  paddingTop: Math.max(8, insets.top + 4),
                  paddingBottom: Math.max(8, insets.bottom + 4),
                },
              ]}>
              <View
                style={[
                  styles.subModalCard,
                  isCompactMobile && styles.subModalCardCompact,
                  addUnitSide === 'RED' && { borderColor: 'rgba(248, 113, 113, 0.45)' },
                ]}>
                <View style={styles.subModalHeaderRow}>
                  <View style={{ flex: 1, flexDirection: 'row', alignItems: 'center', gap: 8, minWidth: 0 }}>
                    <Text style={styles.subModalTitle} numberOfLines={1}>
                      {addUnitSide === 'BLUE'
                        ? '+ Add Blue 81st Unit'
                        : `+ Add Red ${state.threatActor === 'OLVANA' ? 'Olvana' : 'Donovia'} Unit`}
                    </Text>
                    <Text style={styles.matchCountTxt} testID="cofm-unit-match-count">
                      {`(${filteredUnitTemplates.length}/${sideTemplates.length})`}
                    </Text>
                  </View>
                  <View style={styles.hdrActionsInline}>
                    {hasActiveUnitFilters ? (
                      <Pressable
                        testID="cofm-unit-reset-filters-inline"
                        onPress={() => {
                          triggerHaptic('selection');
                          setAddUnitSearch('');
                          setAddUnitRoleFilter('ALL');
                          setAddUnitCatFilter('ALL');
                        }}
                        style={styles.inlineResetBtn}>
                        <Text style={styles.inlineResetTxt}>Reset</Text>
                      </Pressable>
                    ) : null}
                    <CalmActionButton
                      label="✕"
                      compact
                      onPress={() => setAddUnitSide(null)}
                    />
                  </View>
                </View>

                {/* UPGRADE 1: ONE SINGLE TOOLBAR ROW (SEARCH + ROLE DROPDOWN + ECHELON DROPDOWN) */}
                <View style={styles.singleFilterToolbar}>
                  <View style={{ flex: 1, minWidth: 0 }}>
                    <CofmSearchField
                      value={addUnitSearch}
                      onChangeText={setAddUnitSearch}
                      placeholder={
                        isCompactMobile
                          ? 'Search units, weapons...'
                          : 'Search units, weapons, callsigns...'
                      }
                      testId="cofm-unit-search-input"
                      clearTestId="cofm-unit-search-clear"
                    />
                  </View>

                  <TacticalDropdown
                    id="unit-role-filter"
                    testId="cofm-unit-role-dropdown"
                    compact
                    accentActive={addUnitRoleFilter !== 'ALL'}
                    menuTitle="Filter Warfighting Role"
                    menuMinWidth={240}
                    triggerLabel={roleTriggerLabel}
                    options={[
                      {
                        value: 'ALL',
                        label: `All Roles (${unitRoleCounts.ALL ?? 0})`,
                        selected: addUnitRoleFilter === 'ALL',
                      },
                      ...COFM_ROLE_CATEGORIES.map((rc) => {
                        const cnt = unitRoleCounts[rc.id] ?? 0;
                        return {
                          value: rc.id,
                          label: `${rc.label} (${cnt})`,
                          selected: addUnitRoleFilter === rc.id,
                          dimmed: cnt === 0,
                          disabled: cnt === 0 && addUnitRoleFilter !== rc.id,
                        };
                      }),
                    ]}
                    onSelect={(v) => setAddUnitRoleFilter(v as 'ALL' | CofmRoleCategory)}
                  />

                  <TacticalDropdown
                    id="unit-echelon-filter"
                    testId="cofm-unit-echelon-dropdown"
                    compact
                    accentActive={addUnitCatFilter !== 'ALL'}
                    menuTitle="Filter Unit Echelon"
                    menuMinWidth={230}
                    triggerLabel={echTriggerLabel}
                    options={[
                      {
                        value: 'ALL',
                        label: `All Echelons (${unitEchelonCounts.ALL})`,
                        selected: addUnitCatFilter === 'ALL',
                      },
                      {
                        value: 'BATTALIONS',
                        label: `Battalions (${unitEchelonCounts.BATTALIONS})`,
                        selected: addUnitCatFilter === 'BATTALIONS',
                        dimmed: unitEchelonCounts.BATTALIONS === 0,
                        disabled:
                          unitEchelonCounts.BATTALIONS === 0 && addUnitCatFilter !== 'BATTALIONS',
                      },
                      {
                        value: 'COMPANIES',
                        label: `Companies (${unitEchelonCounts.COMPANIES})`,
                        selected: addUnitCatFilter === 'COMPANIES',
                        dimmed: unitEchelonCounts.COMPANIES === 0,
                        disabled:
                          unitEchelonCounts.COMPANIES === 0 && addUnitCatFilter !== 'COMPANIES',
                      },
                      {
                        value: 'BATTERIES',
                        label: `Batteries (${unitEchelonCounts.BATTERIES})`,
                        selected: addUnitCatFilter === 'BATTERIES',
                        dimmed: unitEchelonCounts.BATTERIES === 0,
                        disabled:
                          unitEchelonCounts.BATTERIES === 0 && addUnitCatFilter !== 'BATTERIES',
                      },
                      {
                        value: 'PLATOONS_SLICES',
                        label: `Platoons & Slices (${unitEchelonCounts.PLATOONS_SLICES})`,
                        selected: addUnitCatFilter === 'PLATOONS_SLICES',
                        dimmed: unitEchelonCounts.PLATOONS_SLICES === 0,
                        disabled:
                          unitEchelonCounts.PLATOONS_SLICES === 0 &&
                          addUnitCatFilter !== 'PLATOONS_SLICES',
                      },
                    ]}
                    onSelect={(v) => setAddUnitCatFilter(v as typeof addUnitCatFilter)}
                  />
                </View>

                <ScrollView
                  style={{ flexShrink: 1, maxHeight: isCompactMobile ? 620 : 510 }}
                  contentContainerStyle={{ gap: 5, paddingBottom: 4 }}
                  keyboardShouldPersistTaps="handled">
                  {filteredUnitTemplates.length === 0 ? (
                    <View style={styles.emptyFilterBox}>
                      <Text style={styles.boldWhiteTxt}>No units match active filters</Text>
                      <CalmActionButton
                        label="Reset Filters"
                        ember
                        onPress={() => {
                          setAddUnitSearch('');
                          setAddUnitRoleFilter('ALL');
                          setAddUnitCatFilter('ALL');
                        }}
                      />
                    </View>
                  ) : (
                    filteredUnitTemplates.map((tpl: CofmUnitTemplate) => {
                      const rawFe =
                        tpl.subElements.reduce((s, e) => s + e.authQty * e.wuvPerItem, 0) / 100;
                      const roleMeta = getCofmRoleMeta(tpl.roleCategory);
                      const isInfoOpen = expandedPickerNotesId === tpl.id;
                      const handleAddThisUnit = () => {
                        triggerHaptic('selection', 45);
                        const nextRow = createForceRow(tpl.id, 1, 100);
                        updateCofmState((prev) =>
                          addUnitSide === 'BLUE'
                            ? { ...prev, blueForces: [...prev.blueForces, nextRow] }
                            : { ...prev, redForces: [...prev.redForces, nextRow] },
                        );
                        setAddUnitSide(null);
                      };

                      return (
                        <View key={tpl.id} style={styles.slimUnitCard}>
                          <View style={styles.slimUnitMainLine}>
                            <Pressable
                              testID={`cofm-unit-option-${tpl.id}`}
                              onPress={handleAddThisUnit}
                              style={styles.slimUnitTitlePress}>
                              <View
                                style={[
                                  styles.roleColorDot,
                                  { backgroundColor: getRoleDotColor(tpl.roleCategory) },
                                ]}
                              />
                              <Text style={styles.slimUnitTitle} numberOfLines={1}>
                                {tpl.shortName}
                              </Text>
                              <Text style={styles.slimUnitMeta} numberOfLines={1}>
                                {isCompactMobile
                                  ? `· ${formatRoleCompact(tpl.roleCategory)} · ${formatEchelonShort(tpl.echelon)}`
                                  : `· ${roleMeta.label} · ${formatEchelonShort(tpl.echelon)}`}
                              </Text>
                            </Pressable>

                            <View style={styles.slimUnitRightCluster}>
                              <Pressable
                                testID={`cofm-unit-info-${tpl.id}`}
                                hitSlop={6}
                                accessibilityRole="button"
                                accessibilityLabel={`Toggle MTOE details for ${tpl.shortName}`}
                                onPress={() => {
                                  triggerHaptic('selection');
                                  setExpandedPickerNotesId(isInfoOpen ? null : tpl.id);
                                }}
                                style={[
                                  styles.infoToggleBtn,
                                  isInfoOpen && styles.infoToggleBtnActive,
                                ]}>
                                <Text style={styles.infoToggleTxt}>ⓘ</Text>
                              </Pressable>
                              <Text style={styles.monoValTxt}>{`${rawFe.toFixed(2)} FE`}</Text>
                              <Pressable
                                onPress={handleAddThisUnit}
                                style={({ pressed }) => [
                                  styles.slimAddBtn,
                                  pressed && { opacity: 0.82 },
                                ]}>
                                <Text style={styles.slimAddBtnTxt}>+ Add</Text>
                              </Pressable>
                            </View>
                          </View>

                          {isInfoOpen ? (
                            <View style={styles.slimUnitExpandedNotes}>
                              <Text style={styles.slimUnitFullName}>{tpl.name}</Text>
                              <Text style={styles.subDescTxt}>{tpl.notes}</Text>
                            </View>
                          ) : null}
                        </View>
                      );
                    })
                  )}
                </ScrollView>
              </View>
            </View>
          ) : null}

          {/* ROOT-LEVEL DROPDOWN PORTAL OVERLAY (NEVER CLIPPED BY PARENT SCROLLVIEWS!) */}
          <TacticalDropdownPortalOverlay
            payload={activeDropdown}
            onToggleMultiLocal={(val) =>
              setActiveDropdown((prev) =>
                prev
                  ? {
                      ...prev,
                      options: prev.options.map((o) =>
                        o.value === val ? { ...o, selected: !o.selected } : o,
                      ),
                    }
                  : null,
              )
            }
            onClose={() => setActiveDropdown(null)}
          />
        </View>
      </DropdownPortalContext.Provider>
    </Modal>
  );
}

// ============================================================================
// STEP 1 PANE — SCENARIO COMBOBOX, ENDPOINTS [A->B] & SINGLE TELEMETRY RIBBON
// ============================================================================

function Step1LidarVectorPane({
  state,
  evalRes,
  svgAvailWidth,
  isCompactMobile,
  hasActiveMapOverlay,
  onClearMapOverlay,
  onOpenLandmarkPicker,
  onPickOnLiveMap,
}: {
  state: CofmScenarioState;
  evalRes: CofmEvaluationResult;
  svgAvailWidth: number;
  isCompactMobile: boolean;
  hasActiveMapOverlay: boolean;
  onClearMapOverlay: () => void;
  onOpenLandmarkPicker: (slot: 'A' | 'B') => void;
  onPickOnLiveMap: () => void;
}) {
  const tr = evalRes.transect;
  const activePreset = COFM_VECTOR_PRESETS.find((p) => p.id === state.selectedPresetId);
  const sign = tr.deltaElevM >= 0 ? '+' : '';

  const swathTrigger =
    state.frontageOverrideM === null
      ? 'Swath: Auto'
      : state.frontageOverrideM === 2200
        ? 'Swath: 2.2km'
        : `Swath: ${state.frontageOverrideM}m`;

  return (
    <View style={styles.cardBox}>
      {/* STEP 1 HEADER WITH SINGLE SEARCHABLE SCENARIO PRESET DROPDOWN (0 PRESET PILLS!) */}
      <View style={styles.rowBetween}>
        <Text style={styles.sectionTitleTxt}>1. Terrain Vector [A → B]</Text>
        <View style={styles.hdrActionsInline}>
          <TacticalDropdown
            id="step1-scenario-preset"
            testId="cofm-scenario-preset-dropdown"
            compact={isCompactMobile}
            searchable
            searchPlaceholder={`Search ${COFM_VECTOR_PRESETS.length} Fort Irwin vector presets...`}
            menuTitle="Fort Irwin Engagement Vector Presets"
            menuMinWidth={330}
            triggerLabel={
              activePreset
                ? `Preset: ${activePreset.shortPill}`
                : 'Scenario Preset: Custom'
            }
            options={COFM_VECTOR_PRESETS.map((p) => ({
              value: p.id,
              label: p.shortPill,
              subtitle: `${p.title} (${p.corridorBadge})`,
              searchText: `${p.title} ${p.corridorBadge} ${p.tacticalSummary}`,
              selected: state.selectedPresetId === p.id,
            }))}
            onSelect={(id) => selectCofmVectorPreset(id)}
          />
          <CalmActionButton
            label="⇄ Swap"
            compact
            onPress={() =>
              updateCofmState((prev) => ({
                ...prev,
                selectedPresetId: null,
                origin: prev.objective,
                objective: prev.origin,
                liveMapTransect: null,
              }))
            }
          />
          <CalmActionButton
            label="Pick on Map"
            compact
            onPress={onPickOnLiveMap}
          />
          {hasActiveMapOverlay ? (
            <Pressable
              testID="cofm-step1-hide-map-btn"
              accessibilityRole="button"
              accessibilityLabel="Hide COFM overlay from Live Map"
              onPress={onClearMapOverlay}
              style={({ pressed }) => [
                styles.hideMapOverlayBtn,
                styles.hideMapOverlayBtnCompact,
                pressed && { opacity: 0.86, transform: [{ scale: 0.98 }] },
              ]}>
              <Text style={styles.hideMapOverlayBtnTxt} numberOfLines={1}>
                Hide Map ✕
              </Text>
            </Pressable>
          ) : null}
        </View>
      </View>

      {/* BLUE [A] & RED [B] ENDPOINT SELECTORS */}
      <View style={styles.endpointGrid}>
        <Pressable
          testID="cofm-endpoint-a-btn"
          style={styles.endpointCardBlue}
          onPress={() => onOpenLandmarkPicker('A')}>
          <View style={styles.rowBetween}>
            <Text style={styles.endpointTagBlue}>[A] Blue Origin</Text>
            <Text style={styles.endpointChangeHint}>Change ▾</Text>
          </View>
          <Text style={styles.boldWhiteTxt} numberOfLines={1}>
            {tr.origin.label}
          </Text>
          <Text style={styles.subDescTxt} numberOfLines={1}>
            {`${tr.origin.mgrs} · ${Math.round(tr.elevOriginM)} m`}
          </Text>
        </Pressable>

        <Pressable
          testID="cofm-endpoint-b-btn"
          style={styles.endpointCardRed}
          onPress={() => onOpenLandmarkPicker('B')}>
          <View style={styles.rowBetween}>
            <Text style={styles.endpointTagRed}>[B] Red Objective</Text>
            <Text style={styles.endpointChangeHint}>Change ▾</Text>
          </View>
          <Text style={styles.boldWhiteTxt} numberOfLines={1}>
            {tr.objective.label}
          </Text>
          <Text style={styles.subDescTxt} numberOfLines={1}>
            {`${tr.objective.mgrs} · ${Math.round(tr.elevObjM)} m`}
          </Text>
        </Pressable>
      </View>

      {/* UPGRADE 4: ONE SINGLE CALM TELEMETRY RIBBON + COMPACT SWATH DROPDOWN (0 STAT BOXES!) */}
      <View style={styles.telemetryRibbon} testID="cofm-step1-telemetry-ribbon">
        <Text style={styles.telemetryRibbonTxt}>
          {`${tr.distKm} km · ΔZ ${sign}${Math.round(tr.deltaElevM)}m · Slope ${tr.meanSlopeDeg}° · Crag ${tr.cragPct18}% · LOS ${tr.losClearPct}%`}
        </Text>
        <TacticalDropdown
          id="step1-swath-width"
          testId="cofm-swath-dropdown"
          compact
          accentActive={state.frontageOverrideM !== null}
          menuTitle="Engagement Swath Frontage"
          menuMinWidth={250}
          triggerLabel={swathTrigger}
          options={[
            {
              value: 'AUTO',
              label: `Auto (${evalRes.inferredFrontageM}m)`,
              subtitle: 'Inferred automatically from maneuver echelon frontage',
              selected: state.frontageOverrideM === null,
            },
            {
              value: '350',
              label: '350m',
              subtitle: 'Platoon keyhole / narrow defile frontage',
              selected: state.frontageOverrideM === 350,
            },
            {
              value: '900',
              label: '900m',
              subtitle: 'Company doctrinal engagement frontage',
              selected: state.frontageOverrideM === 900,
            },
            {
              value: '2200',
              label: '2.2km',
              subtitle: 'Battalion corridor frontage (2,200m)',
              selected: state.frontageOverrideM === 2200,
            },
          ]}
          onSelect={(val) =>
            updateCofmState({
              frontageOverrideM: val === 'AUTO' ? null : Number(val),
              liveMapTransect: null,
            })
          }
        />
      </View>

      {/* CLEAN LIDAR CROSS-SECTION GRAPHIC */}
      <CofmLidarCrossSectionSvg
        transect={tr}
        visCapKm={evalRes.visCapKm}
        actor={state.threatActor}
        availWidth={svgAvailWidth}
      />

      {/* AT MOST 2 SUBTLE INLINE GEO-JOIN TAGS (NEVER REPEATED IN STEP 4!) */}
      {evalRes.terrainAssociations.length > 0 ? (
        <View style={styles.geoJoinInlineRow}>
          {evalRes.terrainAssociations.slice(0, 2).map((assoc) => (
            <View key={`${assoc.kind}_${assoc.id}`} style={styles.subtleGeoTag}>
              <Text style={styles.subtleGeoTagTxt} numberOfLines={1}>
                {assoc.badge}
              </Text>
            </View>
          ))}
        </View>
      ) : null}
    </View>
  );
}

// ============================================================================
// STEP 2 PANE — UNIFORM MODERN FORM DROPDOWNS (~55% HEIGHT & NOISE REDUCTION)
// ============================================================================

function Step2EnvironmentPane({
  state,
  evalRes,
  isTwoCol,
  onToast,
}: {
  state: CofmScenarioState;
  evalRes: CofmEvaluationResult;
  isTwoCol: boolean;
  onToast: (msg: string) => void;
}) {
  const { env } = state;

  const activeMission =
    COFM_MISSION_OPTIONS.find((m) => m.id === env.mission) || COFM_MISSION_OPTIONS[0];
  const activeWeather =
    COFM_WEATHER_OPTIONS.find((w) => w.id === env.weather) || COFM_WEATHER_OPTIONS[0];
  const activeIllum =
    COFM_ILLUM_OPTIONS.find((i) => i.id === env.illumination) || COFM_ILLUM_OPTIONS[0];
  const activeRecon =
    COFM_RECON_OPTIONS.find((r) => r.id === env.reconState) || COFM_RECON_OPTIONS[0];

  const activeObsKey = getObstaclePresetKey(env);
  const activeObsMeta =
    OBSTACLE_PRESET_OPTIONS.find((o) => o.key === activeObsKey) || OBSTACLE_PRESET_OPTIONS[0];

  const activeCemaLabels: string[] = [];
  if (env.redJammingBlue || evalRes.effectiveRedJamming) {
    activeCemaLabels.push('Red Jamming Blue');
  }
  if (env.blueJammingRed || evalRes.effectiveBlueJamming) {
    activeCemaLabels.push('Blue Jamming Red');
  }
  if (env.redIcpKineticKilled) {
    activeCemaLabels.push('Red ICP Destroyed');
  }
  const cemaSummaryLabel =
    activeCemaLabels.length === 0
      ? 'Nominal Spectrum'
      : activeCemaLabels.length === 1
        ? activeCemaLabels[0]
        : `${activeCemaLabels.length} Active`;

  const colStyle: ViewStyle = isTwoCol
    ? { width: '48.6%', flexGrow: 1 }
    : { width: '100%' };

  return (
    <View style={styles.cardBox}>
      <View style={styles.rowBetween}>
        <Text style={styles.sectionTitleTxt}>2. Conditions, Triad &amp; CEMA</Text>
        <Pressable
          testID="cofm-step2-reset-defaults"
          onPress={() => {
            triggerHaptic('selection');
            updateCofmState({ env: buildDefaultEnvironment() });
            onToast('Reset tactical conditions to NTC Aug–Sep rotation defaults.');
          }}
          style={styles.inlineResetBtn}>
          <Text style={styles.inlineResetTxt}>Reset Defaults</Text>
        </Pressable>
      </View>

      <View style={styles.formDropdownGrid}>
        {/* 1. Mission & Threshold */}
        <TacticalDropdown
          id="step2-mission"
          testId="cofm-dropdown-mission"
          style={colStyle}
          fieldLabel="Mission & Threshold"
          menuTitle="Tactical Mission & FM 6-0 Threshold"
          menuMinWidth={300}
          triggerLabel={activeMission.label}
          options={COFM_MISSION_OPTIONS.map((m) => ({
            value: m.id,
            label: m.label,
            subtitle: `FM 6-0 Table 9-2 Required Ratio: ${m.fm60Display}`,
            selected: env.mission === m.id,
          }))}
          onSelect={(v) => updateCofmEnv({ mission: v as CofmEnvironmentConfig['mission'] })}
        />

        {/* 2. Mojave Weather & DA */}
        <TacticalDropdown
          id="step2-weather"
          testId="cofm-dropdown-weather"
          style={colStyle}
          fieldLabel="Mojave Weather & DA"
          menuTitle="Mojave Weather, Wind & Density Altitude"
          menuMinWidth={310}
          accentActive={env.weather === 'BLOWING_DUST' || env.weather === 'HIGH_WINDS'}
          triggerLabel={activeWeather.shortLabel}
          options={COFM_WEATHER_OPTIONS.map((w) => ({
            value: w.id,
            label: w.shortLabel,
            subtitle: w.detail,
            rightTag: `≤${w.visCapKm}km`,
            selected: env.weather === w.id,
          }))}
          onSelect={(v) => updateCofmEnv({ weather: v as CofmEnvironmentConfig['weather'] })}
        />

        {/* 3. Light & Optics */}
        <TacticalDropdown
          id="step2-light"
          testId="cofm-dropdown-light"
          style={colStyle}
          fieldLabel="Light & Optics"
          menuTitle="Illumination & Thermal Contrast"
          menuMinWidth={300}
          triggerLabel={activeIllum.shortLabel}
          options={COFM_ILLUM_OPTIONS.map((il) => ({
            value: il.id,
            label: il.shortLabel,
            subtitle: il.detail,
            selected: env.illumination === il.id,
          }))}
          onSelect={(v) =>
            updateCofmEnv({ illumination: v as CofmEnvironmentConfig['illumination'] })
          }
        />

        {/* 4. Reconnaissance State */}
        <TacticalDropdown
          id="step2-recon"
          testId="cofm-dropdown-recon"
          style={colStyle}
          fieldLabel="Reconnaissance State"
          menuTitle='RAND NTC Reconnaissance ("Seeing First")'
          menuMinWidth={310}
          triggerLabel={activeRecon.shortLabel}
          options={COFM_RECON_OPTIONS.map((rc) => ({
            value: rc.id,
            label: rc.shortLabel,
            subtitle: rc.citation,
            selected: env.reconState === rc.id,
          }))}
          onSelect={(v) =>
            updateCofmEnv({ reconState: v as CofmEnvironmentConfig['reconState'] })
          }
        />

        {/* 5. 81st ISV Posture */}
        <TacticalDropdown
          id="step2-isv-posture"
          testId="cofm-dropdown-isv-posture"
          style={colStyle}
          fieldLabel="81st ISV Posture"
          menuTitle="81st MBCT Unarmored ISV Survivability"
          menuMinWidth={300}
          accentActive={env.isvPosture === 'MOUNTED_EXPOSED_ISV'}
          triggerLabel={
            env.isvPosture === 'DISMOUNTED_CRAG_DEFILADE'
              ? 'Dismounted · ISVs Hidden 400m'
              : 'Mounted · Exposed ISVs'
          }
          options={[
            {
              value: 'DISMOUNTED_CRAG_DEFILADE',
              label: 'Dismounted · ISVs Hidden 400m',
              subtitle: 'ISVs masked behind IV lines — zero direct-fire vehicle exposure',
              selected: env.isvPosture === 'DISMOUNTED_CRAG_DEFILADE',
            },
            {
              value: 'MOUNTED_EXPOSED_ISV',
              label: 'Mounted · Exposed ISVs',
              subtitle: 'Moving on unarmored ISVs under LOS incurs 0.74×–0.82× casualty drag',
              selected: env.isvPosture === 'MOUNTED_EXPOSED_ISV',
            },
          ]}
          onSelect={(v) =>
            updateCofmEnv({ isvPosture: v as CofmEnvironmentConfig['isvPosture'] })
          }
        />

        {/* 6. Obstacle Belt & Triad */}
        <TacticalDropdown
          id="step2-obstacles"
          testId="cofm-dropdown-obstacles"
          style={colStyle}
          fieldLabel="Obstacle Belt & Triad"
          menuTitle="CALL NTC Obstacle Synchronization Triad"
          menuMinWidth={320}
          accentActive={activeObsKey === 'SPEED_BUMP_UNOVERWATCHED'}
          triggerLabel={activeObsMeta.label}
          options={OBSTACLE_PRESET_OPTIONS.map((op) => ({
            value: op.key,
            label: op.label,
            subtitle: op.subtitle,
            selected: activeObsKey === op.key,
          }))}
          onSelect={(v) =>
            updateCofmEnv(applyObstaclePresetKey(v as ObstaclePresetKey, state.env))
          }
        />

        {/* 7. CEMA / EW Spectrum (Multi-Select Checkboxes) */}
        <TacticalDropdown
          id="step2-cema"
          testId="cofm-dropdown-cema"
          style={isTwoCol ? { width: '100%' } : colStyle}
          multiSelect
          fieldLabel="CEMA / EW Spectrum"
          menuTitle="Electromagnetic Spectrum & C2 Actions"
          menuMinWidth={330}
          accentActive={activeCemaLabels.length > 0}
          triggerLabel={cemaSummaryLabel}
          options={[
            {
              value: 'RED_JAM_BLUE',
              label: 'Red Jamming Blue',
              subtitle:
                evalRes.effectiveRedJamming && !env.redJammingBlue
                  ? 'Active via organic Red EW unit in force array (UAS/LUS ×0.50)'
                  : `${state.threatActor === 'OLVANA' ? 'CSZ-181 INEW' : 'R-330Zh EW'} degrades Blue UAS/LUS ×0.50 & Fires ×0.84`,
              selected: Boolean(env.redJammingBlue || evalRes.effectiveRedJamming),
            },
            {
              value: 'BLUE_JAM_RED',
              label: 'Blue TLS-BCT Jamming Red',
              subtitle:
                evalRes.effectiveBlueJamming && !env.blueJammingRed
                  ? 'Active via organic 81st MFRC TLS-BCT in force array'
                  : '81st MFRC / TLS-BCT degrades Red Fires ×0.66 & UAS ×0.52',
              selected: Boolean(env.blueJammingRed || evalRes.effectiveBlueJamming),
            },
            {
              value: 'RED_ICP_KILLED',
              label: 'Red ICP/C2 Node Destroyed',
              subtitle:
                state.threatActor === 'OLVANA'
                  ? 'Kinetic strike on S20 ICP induces OPAA fires/C2 paralysis (0.55×–0.80×)'
                  : 'Kinetic strike on 21st EW/C2 induces DGF fire-control lag (0.68×–0.88×)',
              selected: env.redIcpKineticKilled,
            },
          ]}
          onSelect={(val) => {
            if (val === 'RED_JAM_BLUE') {
              updateCofmEnv({ redJammingBlue: !state.env.redJammingBlue });
            } else if (val === 'BLUE_JAM_RED') {
              updateCofmEnv({ blueJammingRed: !state.env.blueJammingRed });
            } else if (val === 'RED_ICP_KILLED') {
              updateCofmEnv({ redIcpKineticKilled: !state.env.redIcpKineticKilled });
            }
          }}
        />
      </View>

      {evalRes.counterfireExposureWarning ? (
        <View style={styles.compactWarnBar}>
          <Text style={styles.compactWarnTxt} numberOfLines={2}>
            {`Towed FA Counterfire Alert: 2-146 FA exposed to unjammed Red CBR — enable Blue TLS-BCT Jamming or strike Red ICP.`}
          </Text>
        </View>
      ) : null}
    </View>
  );
}

// ============================================================================
// STEP 3 PANE — LOAD PRESET DROPDOWNS & CALM COMPACT UNIT ROWS
// ============================================================================

function Step3ForceComposerPane({
  state,
  evalRes,
  isCompactMobile,
  onOpenAddModal,
}: {
  state: CofmScenarioState;
  evalRes: CofmEvaluationResult;
  isCompactMobile: boolean;
  onOpenAddModal: (side: 'BLUE' | 'RED') => void;
}) {
  const redPresets =
    state.threatActor === 'OLVANA' ? OLVANA_TASK_ORG_PRESETS : DONOVIA_TASK_ORG_PRESETS;

  const updateRow = (
    side: 'BLUE' | 'RED',
    rowId: string,
    patchFn: (row: CofmForceRow) => CofmForceRow,
  ) => {
    updateCofmState((prev) => {
      const key = side === 'BLUE' ? 'blueForces' : 'redForces';
      return {
        ...prev,
        [key]: prev[key].map((r) => (r.rowId === rowId ? patchFn(r) : r)),
      };
    });
  };

  const removeRow = (side: 'BLUE' | 'RED', rowId: string) => {
    triggerHaptic('selection', 45);
    updateCofmState((prev) => {
      const key = side === 'BLUE' ? 'blueForces' : 'redForces';
      return {
        ...prev,
        [key]: prev[key].filter((r) => r.rowId !== rowId),
      };
    });
  };

  return (
    <View style={{ gap: 10 }}>
      {/* BLUE 81ST MBCT (ISV) COMPOSER */}
      <View style={[styles.cardBox, { borderColor: 'rgba(56, 189, 248, 0.36)' }]}>
        <View style={styles.rowBetween}>
          <View style={{ flex: 1, minWidth: 150 }}>
            <Text style={styles.sectionTitleBlue}>
              {`Blue · 81st MBCT (${evalRes.blueStartFe.toFixed(2)} → ${evalRes.blueFinalFe.toFixed(2)} FE)`}
            </Text>
          </View>
          <View style={styles.hdrActionsInline}>
            <TacticalDropdown
              id="step3-blue-preset"
              testId="cofm-blue-preset-dropdown"
              compact
              menuTitle="Load Blue 81st Task-Org Preset"
              menuMinWidth={270}
              triggerLabel="Load Preset"
              options={BLUE_TASK_ORG_PRESETS.map((pr) => ({
                value: pr.id,
                label: pr.label,
              }))}
              onSelect={(pid) => {
                const hit = BLUE_TASK_ORG_PRESETS.find((p) => p.id === pid);
                if (hit) {
                  updateCofmState({ blueForces: hit.buildRows() });
                }
              }}
            />
            <CalmActionButton
              label="+ Add Unit"
              ember
              compact
              testId="cofm-add-blue-unit-btn"
              onPress={() => {
                triggerHaptic('selection', 45);
                onOpenAddModal('BLUE');
              }}
            />
          </View>
        </View>

        <View style={{ gap: 7 }}>
          {state.blueForces.map((row) => (
            <ForceUnitRowCard
              key={row.rowId}
              row={row}
              side="BLUE"
              evalRes={evalRes}
              customLossOverridePct={state.blueCustomLossOverridePct}
              isCompactMobile={isCompactMobile}
              onPatch={(fn) => updateRow('BLUE', row.rowId, fn)}
              onRemove={() => removeRow('BLUE', row.rowId)}
            />
          ))}
        </View>
      </View>

      {/* RED OLVANA OPAA / DONOVIA DGF COMPOSER */}
      <View style={[styles.cardBox, { borderColor: 'rgba(248, 113, 113, 0.36)' }]}>
        <View style={styles.rowBetween}>
          <View style={{ flex: 1, minWidth: 150 }}>
            <Text style={styles.sectionTitleRed}>
              {`Red · ${state.threatActor === 'OLVANA' ? 'Olvana OPAA' : 'Donovia DGF'} (${evalRes.redStartFe.toFixed(2)} → ${evalRes.redFinalFe.toFixed(2)} FE)`}
            </Text>
          </View>
          <View style={styles.hdrActionsInline}>
            <TacticalDropdown
              id="step3-red-preset"
              testId="cofm-red-preset-dropdown"
              compact
              menuTitle={`Load Red ${state.threatActor === 'OLVANA' ? 'Olvana' : 'Donovia'} Preset`}
              menuMinWidth={270}
              triggerLabel="Load Preset"
              options={redPresets.map((pr) => ({
                value: pr.id,
                label: pr.label,
              }))}
              onSelect={(pid) => {
                const hit = redPresets.find((p) => p.id === pid);
                if (hit) {
                  updateCofmState({ redForces: hit.buildRows() });
                }
              }}
            />
            <CalmActionButton
              label="+ Add Unit"
              ember
              compact
              testId="cofm-add-red-unit-btn"
              onPress={() => {
                triggerHaptic('selection', 45);
                onOpenAddModal('RED');
              }}
            />
          </View>
        </View>

        <View style={{ gap: 7 }}>
          {state.redForces.map((row) => (
            <ForceUnitRowCard
              key={row.rowId}
              row={row}
              side="RED"
              evalRes={evalRes}
              customLossOverridePct={state.redCustomLossOverridePct}
              isCompactMobile={isCompactMobile}
              onPatch={(fn) => updateRow('RED', row.rowId, fn)}
              onRemove={() => removeRow('RED', row.rowId)}
            />
          ))}
        </View>
      </View>
    </View>
  );
}

function ForceUnitRowCard({
  row,
  side,
  evalRes,
  customLossOverridePct,
  isCompactMobile,
  onPatch,
  onRemove,
}: {
  row: CofmForceRow;
  side: 'BLUE' | 'RED';
  evalRes: CofmEvaluationResult;
  customLossOverridePct: number | null;
  isCompactMobile: boolean;
  onPatch: (fn: (r: CofmForceRow) => CofmForceRow) => void;
  onRemove: () => void;
}) {
  const tpl = ALL_COFM_TEMPLATES[row.templateId];
  if (!tpl) return null;

  const curFe =
    tpl.subElements.reduce((s, e) => s + getEffectiveSubElementQty(row, e) * e.wuvPerItem, 0) /
    100;
  const roleMeta = getCofmRoleMeta(tpl.roleCategory);
  const proj = computeProjectedRowEndStrength(row, side, evalRes, customLossOverridePct);
  const trafficStyle =
    proj.trafficLight === 'GREEN'
      ? styles.trafficChipGreen
      : proj.trafficLight === 'AMBER'
        ? styles.trafficChipAmber
        : styles.trafficChipRed;
  const trafficTxtColor =
    proj.trafficLight === 'GREEN'
      ? '#86efac'
      : proj.trafficLight === 'AMBER'
        ? '#fde68a'
        : '#fca5a5';
  const trafficChipLabel = proj.casUncontestedRtb
    ? isCompactMobile
      ? `${proj.startPct}%→${proj.endPct}% RTB`
      : `${proj.startPct}% → ${proj.endPct}% Sortie RTB`
    : proj.isCasSortie
      ? `${proj.startPct}% → ${proj.endPct}% Air`
      : `${proj.startPct}% → ${proj.endPct}%`;

  return (
    <View
      style={[
        styles.unitRowCard,
        side === 'BLUE' ? styles.unitRowBlue : styles.unitRowRed,
      ]}>
      {/* LINE 1: CONCISE SHORT NAME + [- 1x +] STEPPER + FE + [▾] + [✕] */}
      <View style={styles.calmUnitTopLine}>
        <View style={{ flex: 1, minWidth: 0, flexDirection: 'row', alignItems: 'center', gap: 6 }}>
          <View
            style={[
              styles.roleColorDot,
              { backgroundColor: getRoleDotColor(tpl.roleCategory) },
            ]}
          />
          <Text style={styles.calmUnitTitle} numberOfLines={1}>
            {row.customTitle || tpl.shortName}
          </Text>
          {!isCompactMobile ? (
            <Text style={styles.slimUnitMeta} numberOfLines={1}>
              {`${roleMeta.label} · ${formatEchelonShort(tpl.echelon)}`}
            </Text>
          ) : null}
        </View>

        <View style={styles.calmUnitControls}>
          <View style={styles.stepperCapsule}>
            <Pressable
              hitSlop={4}
              onPress={() => {
                triggerHaptic('selection');
                onPatch((r) => ({
                  ...r,
                  count: Math.max(1, r.count - 1),
                  subElementOverrides: undefined,
                }));
              }}
              style={styles.stepperMiniBtn}>
              <Text style={styles.stepperMiniBtnTxt}>−</Text>
            </Pressable>
            <Text style={styles.stepperCountTxt}>{`${row.count}×`}</Text>
            <Pressable
              hitSlop={4}
              onPress={() => {
                triggerHaptic('selection');
                onPatch((r) => ({
                  ...r,
                  count: Math.min(6, r.count + 1),
                  subElementOverrides: undefined,
                }));
              }}
              style={styles.stepperMiniBtn}>
              <Text style={styles.stepperMiniBtnTxt}>+</Text>
            </Pressable>
          </View>

          <Text style={styles.monoValTxt}>{`${curFe.toFixed(2)} FE`}</Text>

          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Toggle sub-elements"
            onPress={() => {
              triggerHaptic('selection');
              onPatch((r) => ({ ...r, expanded: !r.expanded }));
            }}
            style={[styles.iconActionBtn, row.expanded && styles.iconActionBtnActive]}>
            <Text style={styles.iconActionBtnTxt}>{row.expanded ? '▴' : '▾'}</Text>
          </Pressable>

          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Remove unit"
            onPress={onRemove}
            style={styles.iconActionBtn}>
            <Text style={styles.iconActionBtnTxt}>✕</Text>
          </Pressable>
        </View>
      </View>

      {/* LINE 2: CLEAN SINGLE-LINE STRENGTH % SLIDER + TRAFFIC-LIGHT START % -> END % CHIP */}
      <View style={styles.singleLineSliderRow}>
        <Text style={styles.sliderInlineLbl}>
          {`Str ${row.strengthPct}%${row.subElementOverrides ? '*' : ''}`}
        </Text>
        <View style={{ flex: 1 }}>
          <CrossPlatformPercentSlider
            value={row.strengthPct}
            min={10}
            max={100}
            accentColor={side === 'BLUE' ? '#38bdf8' : '#ef4444'}
            enableThresholdDetents
            ariaLabel={`Unit Starting Strength Percent for ${row.customTitle || tpl.shortName}`}
            testId={`slider-strength-${row.rowId}`}
            onChange={(nextPct) =>
              onPatch((r) => ({ ...r, strengthPct: nextPct, subElementOverrides: undefined }))
            }
          />
        </View>
        <View
          testID={`traffic-chip-${row.rowId}`}
          style={[styles.trafficChipBase, trafficStyle]}>
          <Text style={[styles.trafficChipTxt, { color: trafficTxtColor }]} numberOfLines={1}>
            {trafficChipLabel}
          </Text>
        </View>
        {row.strengthPct !== 100 || row.subElementOverrides ? (
          <Pressable
            onPress={() => {
              triggerHaptic('selection');
              onPatch((r) => ({ ...r, strengthPct: 100, subElementOverrides: undefined }));
            }}
            style={styles.miniPctReset}>
            <Text style={styles.miniPctResetTxt}>100%</Text>
          </Pressable>
        ) : null}
      </View>

      {/* ON-DEMAND EXPANDABLE SUB-ELEMENTS */}
      {row.expanded ? (
        <View style={styles.subElemGrid}>
          {tpl.subElements.map((se) => {
            const curQty = getEffectiveSubElementQty(row, se);
            const authTotal = se.authQty * row.count;
            return (
              <View key={se.id} style={styles.subElemRow}>
                <View style={{ flex: 1, minWidth: 0 }}>
                  <Text style={styles.subElemLabel} numberOfLines={1}>
                    {se.label}
                  </Text>
                  <Text style={styles.slimUnitMeta}>
                    {`WUV ${se.wuvPerItem.toFixed(2)}/ea · ${se.maxRangeKm} km`}
                  </Text>
                </View>
                <View style={styles.stepperCapsule}>
                  <Pressable
                    onPress={() => {
                      triggerHaptic('selection');
                      onPatch((r) => ({
                        ...r,
                        subElementOverrides: {
                          ...(r.subElementOverrides || {}),
                          [se.id]: Math.max(0, curQty - 1),
                        },
                      }));
                    }}
                    style={styles.stepperMiniBtn}>
                    <Text style={styles.stepperMiniBtnTxt}>−</Text>
                  </Pressable>
                  <Text style={styles.stepperCountTxt}>{`${curQty}/${authTotal}`}</Text>
                  <Pressable
                    onPress={() => {
                      triggerHaptic('selection');
                      onPatch((r) => ({
                        ...r,
                        subElementOverrides: {
                          ...(r.subElementOverrides || {}),
                          [se.id]: Math.min(authTotal * 2, curQty + 1),
                        },
                      }));
                    }}
                    style={styles.stepperMiniBtn}>
                    <Text style={styles.stepperMiniBtnTxt}>+</Text>
                  </Pressable>
                </View>
              </View>
            );
          })}
        </View>
      ) : null}
    </View>
  );
}

// ============================================================================
// UPGRADE 2: PROGRESSIVE-DISCLOSURE S3 OUTPUT PANEL
// (4-Metric Executive Verdict + Clean 5-Bar Waterfall + 3 Collapsed Accordions)
// ============================================================================

function CofmS3OutputPanel({
  state,
  evalRes,
  svgAvailWidth,
  isCompactMobile,
  onToast,
}: {
  state: CofmScenarioState;
  evalRes: CofmEvaluationResult;
  svgAvailWidth: number;
  isCompactMobile: boolean;
  onToast: (msg: string) => void;
}) {
  const [openDrawer, setOpenDrawer] = useState<
    'MODIFIERS' | 'AMMO' | 'DOMAINS' | 'EXCEL_COMPARE' | null
  >(null);

  const toggleDrawer = (id: 'MODIFIERS' | 'AMMO' | 'DOMAINS' | 'EXCEL_COMPARE') => {
    triggerHaptic('selection');
    setOpenDrawer((cur) => (cur === id ? null : id));
  };

  const verdictTone: BadgeTone =
    evalRes.verdict === 'FAVORABLE'
      ? 'emerald'
      : evalRes.verdict === 'MARGINAL RISK'
        ? 'amber'
        : 'crimson';

  const verdictAccent =
    evalRes.verdict === 'FAVORABLE'
      ? '#34d399'
      : evalRes.verdict === 'MARGINAL RISK'
        ? '#fbbf24'
        : '#f87171';

  const isAmbushKzActive =
    state.env.mission === 'AMBUSH_DEFILE' && evalRes.ambushTrappedHulls !== undefined;
  const atKillsRounded = Math.round(evalRes.expectedAntiArmorKillsFromBasicLoad);
  const durationSubTxt = isAmbushKzActive
    ? evalRes.stopReason === 'AMBUSH_EGRESS_COMPLETE'
      ? 'Hit & Egress'
      : 'Pursuit Exposed'
    : formatDurationSubRange(evalRes.durationRangeLabel);

  const atMainValTxt = isAmbushKzActive
    ? `${atKillsRounded} Kills / ${evalRes.ambushTrappedHulls} KZ`
    : `${atKillsRounded}/${evalRes.redSurvivingArmoredHulls} Hulls`;

  const atSubTxt = isAmbushKzActive
    ? isCompactMobile
      ? `${evalRes.ambushTrappedHulls} of ${evalRes.redSurvivingArmoredHulls} KZ · ${evalRes.killBudgetStatus}`
      : `${evalRes.ambushTrappedHulls} of ${evalRes.redSurvivingArmoredHulls} Hulls in KZ · ${evalRes.killBudgetStatus}`
    : evalRes.reloadCliffMin !== null
      ? `Cliff @ ${evalRes.reloadCliffMin}m`
      : `Class V ${evalRes.overallClassVStatus}`;

  const atSubColor = isAmbushKzActive
    ? evalRes.killBudgetStatus === 'BLACK'
      ? '#fca5a5'
      : evalRes.killBudgetStatus === 'AMBER'
        ? '#fde68a'
        : '#86efac'
    : evalRes.reloadCliffMin !== null || evalRes.overallClassVStatus === 'BLACK'
      ? '#fca5a5'
      : evalRes.overallClassVStatus === 'AMBER'
        ? '#fde68a'
        : '#86efac';

  const ammoDrawerBadge = isAmbushKzActive
    ? `KZ ${evalRes.killBudgetStatus} · Class V ${evalRes.overallClassVStatus}`
    : evalRes.reloadCliffMin !== null
      ? `${evalRes.overallClassVStatus} · Cliff @ ${evalRes.reloadCliffMin}m`
      : evalRes.overallClassVStatus;

  const ammoDrawerTone: BadgeTone = isAmbushKzActive
    ? evalRes.killBudgetStatus === 'GREEN'
      ? 'emerald'
      : evalRes.killBudgetStatus === 'AMBER'
        ? 'amber'
        : 'crimson'
    : evalRes.overallClassVStatus === 'GREEN' && evalRes.reloadCliffMin === null
      ? 'emerald'
      : evalRes.overallClassVStatus === 'AMBER' && evalRes.reloadCliffMin === null
        ? 'amber'
        : 'crimson';

  const netBlueMult = evalRes.blueFinalFe / Math.max(0.01, evalRes.blueStartFe);
  const netRedMult = evalRes.redFinalFe / Math.max(0.01, evalRes.redStartFe);

  return (
    <View style={{ gap: 10 }}>
      {/* 1. CALM EXECUTIVE VERDICT HERO CARD (4 KEY NUMBERS UP FRONT, MAX 1 SUMMARY LINE) */}
      <View
        style={[
          styles.cardBox,
          { borderColor: `${verdictAccent}66` },
        ]}
        testID="cofm-s3-verdict-hero">
        <View style={styles.rowBetween}>
          <View style={styles.hdrActionsInline}>
            <TacticalBadge label={evalRes.verdict} tone={verdictTone} />
            <Text style={styles.heroFeSummaryTxt}>
              {`Blue ${evalRes.blueFinalFe.toFixed(2)} vs Red ${evalRes.redFinalFe.toFixed(2)} FE`}
            </Text>
          </View>
          <Text style={styles.heroTurnTag}>{`Turn ${state.turnNumber}`}</Text>
        </View>

        {/* DUAL RECIPROCAL RATIO READOUT (Blue X : Y Red · Red Y : X Blue) */}
        <View style={styles.reciprocalRatioBar} testID="cofm-reciprocal-ratio-bar">
          <Text style={styles.reciprocalRatioTxt} numberOfLines={1}>
            {evalRes.reciprocalRatioDisplay}
          </Text>
        </View>

        {evalRes.maneuverMassShortfall ? (
          <View style={styles.compactWarnBar} testID="cofm-maneuver-shortfall-banner">
            <Text style={styles.compactWarnTxt} numberOfLines={2}>
              {`Maneuver-Mass Floor Cap: Only ${Math.round(evalRes.blueGroundManeuverShare * 100)}% Ground Maneuver (${evalRes.groundManeuverRatio.toFixed(2)}:1 vs Red) — Fires/Air cannot fix or seize without ground mass!`}
            </Text>
          </View>
        ) : null}

        {/* 4-METRIC EXECUTIVE GRID */}
        <View style={styles.execGrid4}>
          <View style={styles.execMetricBox}>
            <Text style={styles.execMetricLbl}>Net Ratio</Text>
            <Text style={[styles.execMetricVal, { color: verdictAccent }]} numberOfLines={1}>
              {formatShortRatio(evalRes)}
            </Text>
            <Text style={styles.execMetricSub} numberOfLines={1}>
              {formatShortReqRatio(evalRes)}
            </Text>
          </View>

          <View style={styles.execMetricBox}>
            <Text style={styles.execMetricLbl}>Est. Duration</Text>
            <Text style={styles.execMetricVal} numberOfLines={1}>
              {`${evalRes.estimatedDurationMin} min`}
            </Text>
            <Text style={styles.execMetricSub} numberOfLines={1}>
              {durationSubTxt}
            </Text>
          </View>

          <View style={styles.execMetricBox}>
            <Text style={styles.execMetricLbl}>Turn Losses</Text>
            <Text style={styles.execMetricVal} numberOfLines={1}>
              {`B -${evalRes.blueLossPct}% · R -${evalRes.redLossPct}%`}
            </Text>
            <Text style={styles.execMetricSub} numberOfLines={1}>
              {`End B ${evalRes.blueEndStrengthPct}% · R ${evalRes.redEndStrengthPct}%`}
            </Text>
          </View>

          <View style={styles.execMetricBox}>
            <Text style={styles.execMetricLbl}>AT / Class V</Text>
            <Text style={styles.execMetricVal} numberOfLines={1}>
              {atMainValTxt}
            </Text>
            <Text
              style={[
                styles.execMetricSub,
                { color: atSubColor },
              ]}
              numberOfLines={1}>
              {atSubTxt}
            </Text>
          </View>
        </View>

        {/* AT MOST 1 CONCISE SUMMARY LINE */}
        <Text style={styles.heroConciseTakeaway} numberOfLines={2}>
          {formatConciseVerdictLine(state, evalRes)}
        </Text>
      </View>

      {/* 2. CLEAN 5-BAR VISUAL WATERFALL (ZERO PROSE SUBTITLES OR EQUATION BOX ON DEFAULT FACE) */}
      <CofmWaterfallSvg evalRes={evalRes} availWidth={svgAvailWidth} />

      {/* 3. THREE COLLAPSIBLE PROGRESSIVE-DISCLOSURE ACCORDIONS (ALL COLLAPSED BY DEFAULT; ONE AT A TIME) */}
      <View style={{ gap: 7 }}>
        {/* ACCORDION 1: ACTIVE MODIFIERS & EQUATION */}
        <View style={styles.accordionCard}>
          <Pressable
            testID="cofm-accordion-modifiers"
            accessibilityRole="button"
            onPress={() => toggleDrawer('MODIFIERS')}
            style={styles.accordionHeader}>
            <Text style={styles.accordionTitle}>
              {`${openDrawer === 'MODIFIERS' ? '▾' : '▸'} Active Modifiers & Equation`}
            </Text>
            <Text style={styles.accordionMetaTag}>
              {`B ${netBlueMult.toFixed(2)}× · R ${netRedMult.toFixed(2)}×`}
            </Text>
          </Pressable>

          {openDrawer === 'MODIFIERS' ? (
            <View style={styles.accordionBody}>
              <View style={styles.equationBox}>
                <Text style={styles.equationTxt}>{evalRes.equationText}</Text>
              </View>
              {evalRes.waterfall.slice(2, 5).map((st) => (
                <Text key={`exp_${st.stepNum}`} style={styles.subDescTxt}>
                  {`• ${st.shortTitle.replace(/^\d+\.\s*/, '')}: ${st.explanation}`}
                </Text>
              ))}
              <Text style={styles.subDescTxt}>{`• ISV Posture: ${evalRes.isvSurvivabilityNote}`}</Text>
              <Text style={styles.subDescTxt}>{`• Obstacle Triad: ${evalRes.obstacleTriadNote}`}</Text>
              {evalRes.maneuverMassWarning ? (
                <View style={styles.compactWarnBar}>
                  <Text style={styles.compactWarnTxt}>{evalRes.maneuverMassWarning}</Text>
                </View>
              ) : null}
              {evalRes.counterfireExposureWarning ? (
                <View style={styles.compactWarnBar}>
                  <Text style={styles.compactWarnTxt}>{evalRes.counterfireExposureWarning}</Text>
                </View>
              ) : null}
            </View>
          ) : null}
        </View>

        {/* ACCORDION 2: ANTI-ARMOR & CLASS V AMMO LEDGER */}
        <View style={styles.accordionCard}>
          <Pressable
            testID="cofm-accordion-ammo"
            accessibilityRole="button"
            onPress={() => toggleDrawer('AMMO')}
            style={styles.accordionHeader}>
            <Text style={styles.accordionTitle}>
              {`${openDrawer === 'AMMO' ? '▾' : '▸'} Anti-Armor & Class V Ammo Ledger`}
            </Text>
            <TacticalBadge label={ammoDrawerBadge} tone={ammoDrawerTone} />
          </Pressable>

          {openDrawer === 'AMMO' ? (
            <View style={styles.accordionBody}>
              <Text style={styles.subDescTxt}>{evalRes.killBudgetDetail}</Text>

              <View style={{ gap: 8 }}>
                {evalRes.ammoLedger.map((am) => {
                  const carryKeyMap: Record<CofmAmmoCategory, keyof CofmClassVLedgerState> = {
                    ATGM_MISSILE: 'atgmPct',
                    TANK_MAIN_GUN: 'atgmPct',
                    LOITERING_MUNITION: 'loiteringPct',
                    MORTAR_ROUND: 'mortarPct',
                    ARTILLERY_ROUND: 'artilleryPct',
                    SMALL_ARMS: 'smallArmsPct',
                  };
                  const carryKey = carryKeyMap[am.id] || 'atgmPct';
                  const curUblPct = state.classVCarryover[carryKey];
                  const barColor =
                    am.status === 'GREEN'
                      ? '#22c55e'
                      : am.status === 'AMBER'
                        ? '#f59e0b'
                        : '#ef4444';
                  const ublSliderAccent =
                    curUblPct >= 75 ? '#22c55e' : curUblPct >= 50 ? '#f59e0b' : '#ef4444';
                  return (
                    <View key={am.id} style={styles.ammoRow}>
                      <View style={styles.rowBetween}>
                        <Text style={styles.ammoRowTitle} numberOfLines={1}>
                          {am.label}
                        </Text>
                        <Text style={styles.monoValTxt}>
                          {am.isPercentageOnly
                            ? `${am.startAvailable}% → ${am.remainingAfterTurn}% UBL`
                            : `${am.startAvailable} → ${am.remainingAfterTurn} ${am.unitLabel} (${am.remainingUblPct}%)`}
                        </Text>
                      </View>
                      <View style={styles.singleLineSliderRow}>
                        <Text style={styles.sliderInlineLbl}>{`UBL ${curUblPct}%`}</Text>
                        <View style={{ flex: 1 }}>
                          <CrossPlatformPercentSlider
                            value={curUblPct}
                            min={0}
                            max={100}
                            accentColor={ublSliderAccent}
                            enableThresholdDetents
                            ariaLabel={`${am.label} Class V UBL Percent`}
                            testId={`slider-ubl-${am.id}`}
                            onChange={(nextUbl) =>
                              updateCofmState((prev) => ({
                                ...prev,
                                classVCarryover: {
                                  ...prev.classVCarryover,
                                  [carryKey]: nextUbl,
                                },
                              }))
                            }
                          />
                        </View>
                      </View>
                      <View style={styles.progressTrack}>
                        <View
                          style={[
                            styles.progressFill,
                            {
                              width: `${Math.max(3, Math.min(100, am.remainingUblPct))}%`,
                              backgroundColor: barColor,
                            },
                          ]}
                        />
                      </View>
                    </View>
                  );
                })}
              </View>

              <View style={styles.wrapRow}>
                <CalmActionButton
                  label="+ Tailgate Resupply (75%)"
                  compact
                  onPress={() => {
                    resupplyBlueClassV(75);
                    onToast('Restored depleted Blue Class V stocks to ≥75% UBL.');
                  }}
                />
                <CalmActionButton
                  label="+ Full LOGPAC (100%)"
                  compact
                  ember
                  onPress={() => {
                    resupplyBlueClassV(100);
                    onToast('Restored all Blue Class V categories to 100% UBL.');
                  }}
                />
              </View>
            </View>
          ) : null}
        </View>

        {/* ACCORDION 3: 4-DOMAIN BREAKDOWN & NEXT-TURN CARRYOVER */}
        <View style={styles.accordionCard}>
          <Pressable
            testID="cofm-accordion-domains"
            accessibilityRole="button"
            onPress={() => toggleDrawer('DOMAINS')}
            style={styles.accordionHeader}>
            <Text style={styles.accordionTitle}>
              {`${openDrawer === 'DOMAINS' ? '▾' : '▸'} 4-Domain Breakdown & Next-Turn Carryover`}
            </Text>
            <Text style={styles.accordionMetaTag}>
              {`T${state.turnNumber} → T${state.turnNumber + 1}`}
            </Text>
          </Pressable>

          {openDrawer === 'DOMAINS' ? (
            <View style={styles.accordionBody}>
              {/* 4-Domain Bars */}
              <View style={{ gap: 7 }}>
                {evalRes.domains.map((d) => {
                  const domMax = Math.max(0.15, d.blueAdjFe, d.redAdjFe);
                  return (
                    <View key={d.domain} style={{ gap: 3 }}>
                      <View style={styles.rowBetween}>
                        <Text style={styles.ammoRowTitle}>{d.label}</Text>
                        <Text style={styles.monoValTxt}>
                          {`B ${d.blueAdjFe.toFixed(2)} (${d.blueSharePct}%) · R ${d.redAdjFe.toFixed(2)} (${d.redSharePct}%)`}
                        </Text>
                      </View>
                      <View style={styles.progressTrack}>
                        <View
                          style={[
                            styles.progressFill,
                            {
                              width: `${Math.min(100, (d.blueAdjFe / domMax) * 100)}%`,
                              backgroundColor: '#38bdf8',
                            },
                          ]}
                        />
                      </View>
                      <View style={styles.progressTrack}>
                        <View
                          style={[
                            styles.progressFill,
                            {
                              width: `${Math.min(100, (d.redAdjFe / domMax) * 100)}%`,
                              backgroundColor: '#ef4444',
                            },
                          ]}
                        />
                      </View>
                    </View>
                  );
                })}
              </View>

              {/* Optional Custom Loss Override */}
              <View style={styles.endpointGrid}>
                <View style={styles.subControlBox}>
                  <View style={styles.rowBetween}>
                    <Text style={styles.subDescTxt}>
                      {`Blue Loss: ${state.blueCustomLossOverridePct ?? evalRes.blueLossPct}%${state.blueCustomLossOverridePct !== null ? ' (Manual)' : ''}`}
                    </Text>
                    {state.blueCustomLossOverridePct !== null ? (
                      <Pressable
                        onPress={() => updateCofmState({ blueCustomLossOverridePct: null })}
                        style={styles.miniPctReset}>
                        <Text style={styles.miniPctResetTxt}>Auto</Text>
                      </Pressable>
                    ) : null}
                  </View>
                  <CrossPlatformPercentSlider
                    value={state.blueCustomLossOverridePct ?? evalRes.blueLossPct}
                    min={2}
                    max={80}
                    accentColor="#38bdf8"
                    onChange={(v) => updateCofmState({ blueCustomLossOverridePct: v })}
                  />
                </View>

                <View style={styles.subControlBox}>
                  <View style={styles.rowBetween}>
                    <Text style={styles.subDescTxt}>
                      {`Red Loss: ${state.redCustomLossOverridePct ?? evalRes.redLossPct}%${state.redCustomLossOverridePct !== null ? ' (Manual)' : ''}`}
                    </Text>
                    {state.redCustomLossOverridePct !== null ? (
                      <Pressable
                        onPress={() => updateCofmState({ redCustomLossOverridePct: null })}
                        style={styles.miniPctReset}>
                        <Text style={styles.miniPctResetTxt}>Auto</Text>
                      </Pressable>
                    ) : null}
                  </View>
                  <CrossPlatformPercentSlider
                    value={state.redCustomLossOverridePct ?? evalRes.redLossPct}
                    min={2}
                    max={85}
                    accentColor="#ef4444"
                    onChange={(v) => updateCofmState({ redCustomLossOverridePct: v })}
                  />
                </View>
              </View>

              {/* Turn Title + Carryover Actions */}
              <TextInput
                value={state.assessmentTitle}
                onChangeText={(txt) => updateCofmState({ assessmentTitle: txt })}
                placeholder={`Turn ${state.turnNumber} Assessment Title`}
                placeholderTextColor="#94a3b8"
                style={styles.textInp}
              />

              <View style={styles.wrapRow}>
                <CalmActionButton
                  label={
                    isCompactMobile
                      ? `Apply Attrition → Turn ${state.turnNumber + 1}`
                      : `Apply Attrition & Burn → Turn ${state.turnNumber + 1}`
                  }
                  ember
                  style={{ flex: 1 }}
                  onPress={() => {
                    const prevTurn = state.turnNumber;
                    applyTurnAttritionAndAdvance();
                    triggerHaptic('success');
                    onToast(`Applied Turn ${prevTurn} attrition — advanced to Turn ${prevTurn + 1}.`);
                  }}
                />
                <CalmActionButton
                  label="Reset Turn 1"
                  onPress={() => {
                    resetCofmToTurnOne();
                    onToast('Reset COFM Wargame to Turn 1 baseline.');
                  }}
                />
              </View>
            </View>
          ) : null}
        </View>

        {/* ACCORDION 4: LEGACY ARMY EXCEL COFM VS. 81ST LIDAR COMPARISON (COLLAPSED BY DEFAULT) */}
        <View style={styles.accordionCard}>
          <Pressable
            testID="cofm-accordion-excel-compare"
            accessibilityRole="button"
            onPress={() => toggleDrawer('EXCEL_COMPARE')}
            style={styles.accordionHeader}>
            <Text style={styles.accordionTitle} numberOfLines={1}>
              {`${openDrawer === 'EXCEL_COMPARE' ? '▾' : '▸'} Legacy Army Excel COFM vs. 81st LiDAR Comparison`}
            </Text>
            <TacticalBadge
              label={
                evalRes.excelComparison.cgsc1999.verdict !== evalRes.verdict ||
                evalRes.excelComparison.cgsocTrac2023.verdict !== evalRes.verdict
                  ? 'Diverges'
                  : '3 Models'
              }
              tone={
                evalRes.excelComparison.cgsc1999.verdict !== evalRes.verdict ||
                evalRes.excelComparison.cgsocTrac2023.verdict !== evalRes.verdict
                  ? 'amber'
                  : 'cyan'
              }
            />
          </Pressable>

          {openDrawer === 'EXCEL_COMPARE' ? (
            <View style={styles.accordionBody} testID="cofm-excel-compare-body">
              <View style={styles.rowBetween}>
                <Text style={[styles.subDescTxt, { flex: 1, minWidth: 160 }]}>
                  Side-by-side audit of active forces across 3 Army COFM generations:
                </Text>
                <CalmActionButton
                  label='Load "Fix BDE 193rd" Foil'
                  compact
                  ember={state.selectedPresetId !== 'PRESET_FIX_BDE_193RD_FOIL'}
                  active={state.selectedPresetId === 'PRESET_FIX_BDE_193RD_FOIL'}
                  testId="cofm-load-193rd-foil-btn"
                  onPress={() => {
                    selectCofmVectorPreset('PRESET_FIX_BDE_193RD_FOIL');
                    triggerHaptic('success');
                    onToast('Loaded "Fix BDE 193rd" Excel Audit Foil (Donovia 193rd BDE).');
                  }}
                />
              </View>

              <View style={styles.excelCompareGrid}>
                {(
                  [
                    evalRes.excelComparison.cgsc1999,
                    evalRes.excelComparison.cgsocTrac2023,
                    evalRes.excelComparison.lidarCofmV25,
                  ] as CofmLegacyModelColumn[]
                ).map((col) => {
                  const isOurModel = col.modelId === 'LIDAR_COFM_V25';
                  const colTone: BadgeTone =
                    col.verdict === 'FAVORABLE'
                      ? 'emerald'
                      : col.verdict === 'MARGINAL RISK'
                        ? 'amber'
                        : 'crimson';
                  return (
                    <View
                      key={col.modelId}
                      testID={`cofm-excel-col-${col.modelId}`}
                      style={[
                        styles.excelColCard,
                        isOurModel && styles.excelColCardHighlight,
                        isCompactMobile && { minWidth: '100%' },
                      ]}>
                      <Text style={styles.excelColTitle} numberOfLines={1}>
                        {col.modelTitle}
                      </Text>
                      <Text style={styles.excelColSub} numberOfLines={1}>
                        {col.modelSubtitle}
                      </Text>

                      <View style={{ alignSelf: 'flex-start', marginVertical: 2 }}>
                        <TacticalBadge label={col.verdict} tone={colTone} />
                      </View>

                      <Text style={styles.excelColRatio} numberOfLines={1}>
                        {col.ratioDisplay}
                      </Text>
                      <Text style={styles.excelColStat} numberOfLines={1}>
                        {`B ${col.blueFe.toFixed(2)} vs R ${col.redFe.toFixed(2)} ${col.feUnitLabel}`}
                      </Text>
                      <Text
                        style={[
                          styles.excelColStat,
                          col.formulaCrashError ? { color: '#fca5a5' } : null,
                        ]}
                        numberOfLines={2}>
                        {col.formulaCrashError && col.blueLossPct === null
                          ? col.formulaCrashError
                          : `Loss: B -${col.blueLossPct}% · R -${col.redLossPct}%${col.formulaCrashError ? ` (${col.formulaCrashError})` : ''}`}
                      </Text>
                      {col.casAppliesGroundAttritionBug && col.blueLossPct !== null ? (
                        <Text style={styles.excelCasBugTxt} numberOfLines={1}>
                          {`⚠ Docks CAS -${col.blueLossPct}% ground loss!`}
                        </Text>
                      ) : null}
                      <Text style={styles.excelColFoot} numberOfLines={2}>
                        {col.blindSpotsSummary}
                      </Text>
                    </View>
                  );
                })}
              </View>

              <View style={styles.excelDivergenceBox}>
                <Text style={styles.excelDivergenceHdr}>
                  Why 81st LiDAR COFM v2.5 Diverges on This Battle
                </Text>
                {evalRes.excelComparison.divergenceReasons.map((reason, rIdx) => (
                  <Text key={`div_r_${rIdx}`} style={styles.subDescTxt}>
                    {`• ${reason}`}
                  </Text>
                ))}
              </View>
            </View>
          ) : null}
        </View>
      </View>
    </View>
  );
}

// ============================================================================
// SAVED WARGAME LOG ARCHIVE PANE (PERSISTENT OFFLINE HISTORY)
// ============================================================================

function SavedLogArchivePane({
  savedLog,
  onBack,
  onToast,
}: {
  savedLog: ReturnType<typeof useCofmStore>['savedLog'];
  onBack: () => void;
  onToast: (msg: string) => void;
}) {
  return (
    <View style={{ gap: 10 }}>
      <View style={styles.cardBox}>
        <View style={styles.rowBetween}>
          <Text style={styles.sectionTitleTxt}>
            {`Saved Wargame Log (${savedLog.length})`}
          </Text>
          <View style={styles.wrapRow}>
            <CalmActionButton label="← Back to Wargame" compact onPress={onBack} />
            <CalmActionButton
              label="Save Current Turn ★"
              ember
              compact
              onPress={() => {
                const e = saveCurrentCofmAssessment();
                triggerHaptic('success');
                onToast(`Saved "${e.title}" to offline archive.`);
              }}
            />
            {savedLog.length > 0 ? (
              <>
                <CalmActionButton
                  label="Copy All"
                  compact
                  onPress={() => {
                    copyTextCrossPlatform(exportFullChronologicalCofmLogText());
                    triggerHaptic('success');
                    onToast(`Copied all ${savedLog.length} saved turns to clipboard.`);
                  }}
                />
                <CalmActionButton
                  label="Clear"
                  compact
                  onPress={() => {
                    clearAllSavedCofmEntries();
                    onToast('Cleared saved COFM wargame archive.');
                  }}
                />
              </>
            ) : null}
          </View>
        </View>
      </View>

      {savedLog.length === 0 ? (
        <View style={styles.cardBox}>
          <Text style={styles.boldWhiteTxt}>No Saved Wargame Turns Yet</Text>
          <Text style={styles.subDescTxt}>
            Configure an engagement and tap &quot;Save ★&quot; in the top bar to compare Turn 1, Turn 2, and alternate COAs offline.
          </Text>
        </View>
      ) : (
        savedLog.map((entry) => (
          <View key={entry.id} style={styles.cardBox}>
            <View style={styles.rowBetween}>
              <View style={styles.hdrActionsInline}>
                <TacticalBadge
                  label={`T${entry.turnNumber} · ${entry.threatActor}`}
                  tone="cyan"
                />
                <TacticalBadge
                  label={entry.verdict}
                  tone={
                    entry.verdict === 'FAVORABLE'
                      ? 'emerald'
                      : entry.verdict === 'MARGINAL RISK'
                        ? 'amber'
                        : 'crimson'
                  }
                />
                <TacticalBadge
                  label={`Class V ${entry.classVStatus}`}
                  tone={
                    entry.classVStatus === 'GREEN'
                      ? 'emerald'
                      : entry.classVStatus === 'AMBER'
                        ? 'amber'
                        : 'crimson'
                  }
                />
              </View>
              <Text style={styles.slimUnitMeta}>
                {entry.savedAtIso.replace('T', ' ').slice(0, 16) + 'Z'}
              </Text>
            </View>

            <Text style={styles.boldWhiteTxt}>{entry.title}</Text>
            <Text style={styles.subDescTxt}>{entry.vectorSummary}</Text>
            <Text style={styles.slimUnitMeta}>
              {`${entry.forceSummary} · Blue ${entry.blueFinalFe.toFixed(2)} FE vs Red ${entry.redFinalFe.toFixed(2)} FE`}
            </Text>

            <View style={styles.wrapRow}>
              <CalmActionButton
                label="Load Turn"
                ember
                compact
                onPress={() => {
                  loadSavedCofmEntry(entry.id);
                  triggerHaptic('selection');
                  onToast(`Loaded "${entry.title}".`);
                }}
              />
              <CalmActionButton
                label="Copy Readout"
                compact
                onPress={() => {
                  copyTextCrossPlatform(entry.mdmpReadout);
                  onToast(`Copied "${entry.title}" MDMP readout.`);
                }}
              />
              <CalmActionButton
                label="Delete"
                compact
                onPress={() => deleteSavedCofmEntry(entry.id)}
              />
            </View>
          </View>
        ))
      )}
    </View>
  );
}

// ============================================================================
// COMPACT SEARCH FIELD (PRESERVARATIORN: xMidYMid meet, >= 12.5px FONT)
// ============================================================================

function CofmSearchField({
  value,
  onChangeText,
  placeholder,
  testId,
  clearTestId,
}: {
  value: string;
  onChangeText: (next: string) => void;
  placeholder: string;
  testId?: string;
  clearTestId?: string;
}) {
  return (
    <View style={styles.searchBarBox}>
      <Svg width={15} height={15} viewBox="0 0 24 24" preserveAspectRatio="xMidYMid meet">
        <Circle cx={11} cy={11} r={7} stroke="#94a3b8" strokeWidth={2.2} fill="none" />
        <Line
          x1={16.3}
          y1={16.3}
          x2={21}
          y2={21}
          stroke="#94a3b8"
          strokeWidth={2.2}
          strokeLinecap="round"
        />
      </Svg>
      <TextInput
        testID={testId}
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor="#94a3b8"
        autoCorrect={false}
        autoCapitalize="none"
        spellCheck={false}
        style={styles.searchBarInput}
      />
      {value.length > 0 ? (
        <Pressable
          testID={clearTestId}
          accessibilityRole="button"
          accessibilityLabel="Clear search"
          hitSlop={8}
          onPress={() => {
            triggerHaptic('selection');
            onChangeText('');
          }}
          style={styles.searchClearBtn}>
          <Text style={styles.searchClearTxt}>✕</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

// ============================================================================
// STYLES — ALL FONT SIZES STRICTLY >= 11.8px (EXCEEDS >= 11.5px FLOOR!)
// ============================================================================

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    width: '100%',
    height: '100%',
    backgroundColor: 'rgba(10, 9, 8, 0.86)',
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 10,
  },
  modalFrame: {
    width: '100%',
    height: '94%',
    maxHeight: 870,
    maxWidth: 980,
  },
  modalFrameWide: {
    maxWidth: 1380,
  },
  modalInner: {
    flex: 1,
    padding: 14,
    gap: 9,
  },
  calmHdrRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  hdrLeftCluster: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 10,
    flex: 1,
    minWidth: 0,
  },
  hdrRightCluster: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 6,
    flexShrink: 0,
  },
  hdrActionsInline: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 6,
  },
  modalTitle: {
    color: '#ffffff',
    fontSize: 16.5,
    fontWeight: '800',
    letterSpacing: -0.2,
  },
  modalTitleCompact: {
    flex: 1,
    minWidth: 0,
    color: '#ffffff',
    fontSize: 15,
    fontWeight: '800',
    letterSpacing: -0.2,
  },
  desktopSegmentGroup: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 3,
    borderRadius: 10,
    backgroundColor: 'rgba(18, 16, 13, 0.86)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.16)',
    gap: 2,
  },
  desktopSegBtn: {
    paddingHorizontal: 9,
    paddingVertical: 5,
    borderRadius: 7,
  },
  desktopSegBtnActive: {
    backgroundColor: 'rgba(234, 88, 12, 0.84)',
  },
  desktopSegTxt: {
    color: '#cbd5e1',
    fontSize: 12,
    fontWeight: '700',
  },
  desktopSegTxtActive: {
    color: '#ffffff',
    fontWeight: '800',
  },
  mobileActionToolbar: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
  },
  mobileStepTabsRow: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 3,
    borderRadius: 11,
    backgroundColor: 'rgba(18, 16, 13, 0.88)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.16)',
    gap: 3,
  },
  mobileStepTabBtn: {
    flex: 1,
    paddingVertical: 6.5,
    paddingHorizontal: 2,
    borderRadius: 8,
    alignItems: 'center',
    justifyContent: 'center',
  },
  mobileStepTabBtnActive: {
    backgroundColor: 'rgba(234, 88, 12, 0.86)',
  },
  mobileStepTabTxt: {
    color: '#cbd5e1',
    fontSize: 12,
    fontWeight: '700',
  },
  mobileStepTabTxtActive: {
    color: '#ffffff',
    fontWeight: '800',
  },
  calmBtn: {
    paddingHorizontal: 10.5,
    paddingVertical: 7,
    borderRadius: 9,
    backgroundColor: 'rgba(18, 16, 13, 0.90)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.22)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  calmBtnCompact: {
    paddingHorizontal: 8,
    paddingVertical: 5.5,
    borderRadius: 8,
  },
  calmBtnActive: {
    backgroundColor: 'rgba(14, 116, 144, 0.65)',
    borderColor: '#7dd3fc',
  },
  calmBtnEmber: {
    backgroundColor: '#ea580c',
    borderColor: '#fdba74',
  },
  calmBtnTxt: {
    color: '#f1f5f9',
    fontSize: 12.4,
    fontWeight: '700',
  },
  calmBtnTxtCompact: {
    fontSize: 11.9,
  },
  hideMapOverlayBtn: {
    minHeight: 31,
    paddingHorizontal: 10.5,
    paddingVertical: 6.5,
    borderRadius: 9,
    backgroundColor: 'rgba(153, 27, 27, 0.72)',
    borderWidth: 1.2,
    borderColor: '#fca5a5',
    alignItems: 'center',
    justifyContent: 'center',
  },
  hideMapOverlayBtnCompact: {
    minHeight: 30,
    paddingHorizontal: 10,
    paddingVertical: 5.5,
    borderRadius: 8,
  },
  hideMapOverlayBtnTxt: {
    color: '#ffffff',
    fontSize: 12.1,
    fontWeight: '800',
  },
  fieldLabelTxt: {
    color: '#cbd5e1',
    fontSize: 11.9,
    fontWeight: '700',
    marginBottom: 4,
  },
  dropdownTrigger: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 6,
    paddingHorizontal: 10.5,
    paddingVertical: 7.5,
    borderRadius: 9,
    backgroundColor: '#12100d',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.22)',
  },
  dropdownTriggerCompact: {
    paddingHorizontal: 8,
    paddingVertical: 6,
    borderRadius: 8,
    gap: 4,
  },
  dropdownTriggerActive: {
    borderColor: 'rgba(251, 146, 60, 0.85)',
    backgroundColor: 'rgba(26, 20, 15, 0.98)',
  },
  dropdownTriggerTxt: {
    flexShrink: 1,
    color: '#f8fafc',
    fontSize: 12.5,
    fontWeight: '700',
  },
  dropdownTriggerTxtCompact: {
    fontSize: 12,
  },
  dropdownChevronTxt: {
    color: '#94a3b8',
    fontSize: 12,
    fontWeight: '800',
  },
  dropdownPortalBackdrop: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    zIndex: 9999,
  },
  dropdownMenuCard: {
    borderRadius: 13,
    backgroundColor: 'rgba(18, 16, 13, 0.98)',
    borderWidth: 1.2,
    borderColor: 'rgba(255, 255, 255, 0.26)',
    shadowColor: '#000000',
    shadowOpacity: 0.58,
    shadowRadius: 20,
    shadowOffset: { width: 0, height: 10 },
    elevation: 16,
    overflow: 'hidden',
  },
  dropdownMenuCardMobile: {
    width: '100%',
    maxWidth: 380,
    maxHeight: '82%',
  },
  dropdownMenuHdr: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    paddingHorizontal: 12,
    paddingVertical: 9,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: 'rgba(255, 255, 255, 0.14)',
  },
  dropdownMenuTitle: {
    flex: 1,
    color: '#fde68a',
    fontSize: 12.4,
    fontWeight: '800',
  },
  dropdownCloseBtn: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
    backgroundColor: 'rgba(255, 255, 255, 0.10)',
  },
  dropdownCloseTxt: {
    color: '#f8fafc',
    fontSize: 12,
    fontWeight: '800',
  },
  dropdownOptRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingHorizontal: 10,
    paddingVertical: 8.5,
    borderRadius: 8,
  },
  dropdownOptRowActive: {
    backgroundColor: 'rgba(234, 88, 12, 0.18)',
  },
  dropdownCheckCol: {
    width: 17,
    color: '#94a3b8',
    fontSize: 13,
    fontWeight: '800',
    textAlign: 'center',
  },
  dropdownOptLabel: {
    color: '#f1f5f9',
    fontSize: 12.8,
    fontWeight: '700',
  },
  dropdownOptSub: {
    color: '#94a3b8',
    fontSize: 11.8,
    lineHeight: 15.8,
    marginTop: 1,
  },
  dropdownOptRightTag: {
    color: '#fde68a',
    fontSize: 11.8,
    fontWeight: '700',
  },
  toastBar: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 10,
    backgroundColor: 'rgba(20, 83, 45, 0.78)',
    borderWidth: 1,
    borderColor: 'rgba(74, 222, 128, 0.72)',
  },
  toastTxt: {
    color: '#dcfce7',
    fontSize: 12.2,
    fontWeight: '700',
  },
  bodyColumns: {
    flex: 1,
    minHeight: 0,
  },
  bodyColumnsSplit: {
    flexDirection: 'row',
    gap: 12,
  },
  desktopSideRail: {
    flex: 0.98,
    maxWidth: 526,
  },
  scrollBody: {
    gap: 10,
    paddingBottom: 14,
  },
  cardBox: {
    padding: 12,
    borderRadius: 14,
    backgroundColor: 'rgba(18, 16, 13, 0.88)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.18)',
    gap: 9,
  },
  svgCardWrap: {
    width: '100%',
    borderRadius: 11,
    overflow: 'hidden',
  },
  rowBetween: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: 8,
  },
  wrapRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    maxWidth: '100%',
    gap: 6,
  },
  sectionTitleTxt: {
    color: '#f8fafc',
    fontSize: 14,
    fontWeight: '800',
  },
  sectionTitleBlue: {
    color: '#7dd3fc',
    fontSize: 13.5,
    fontWeight: '800',
  },
  sectionTitleRed: {
    color: '#fca5a5',
    fontSize: 13.5,
    fontWeight: '800',
  },
  boldWhiteTxt: {
    color: '#ffffff',
    fontSize: 13.5,
    fontWeight: '800',
  },
  subDescTxt: {
    color: '#cbd5e1',
    fontSize: 12,
    lineHeight: 16.8,
  },
  monoValTxt: {
    color: '#fde68a',
    fontSize: 12,
    fontWeight: '800',
  },
  endpointGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  endpointCardBlue: {
    flex: 1,
    minWidth: 210,
    paddingVertical: 8,
    paddingHorizontal: 10,
    borderRadius: 11,
    backgroundColor: 'rgba(12, 74, 110, 0.28)',
    borderWidth: 1.2,
    borderColor: 'rgba(56, 189, 248, 0.65)',
    gap: 2,
  },
  endpointCardRed: {
    flex: 1,
    minWidth: 210,
    paddingVertical: 8,
    paddingHorizontal: 10,
    borderRadius: 11,
    backgroundColor: 'rgba(127, 29, 29, 0.28)',
    borderWidth: 1.2,
    borderColor: 'rgba(239, 68, 68, 0.65)',
    gap: 2,
  },
  endpointTagBlue: {
    color: '#7dd3fc',
    fontSize: 11.8,
    fontWeight: '800',
  },
  endpointTagRed: {
    color: '#fca5a5',
    fontSize: 11.8,
    fontWeight: '800',
  },
  endpointChangeHint: {
    color: '#94a3b8',
    fontSize: 11.8,
    fontWeight: '700',
  },
  telemetryRibbon: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: 8,
    paddingHorizontal: 10,
    paddingVertical: 7,
    borderRadius: 10,
    backgroundColor: '#12100d',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.16)',
  },
  telemetryRibbonTxt: {
    flex: 1,
    minWidth: 200,
    color: '#e2e8f0',
    fontSize: 12.2,
    fontWeight: '700',
  },
  geoJoinInlineRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    maxWidth: '100%',
    gap: 6,
  },
  subtleGeoTag: {
    maxWidth: '100%',
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: 7,
    backgroundColor: 'rgba(56, 189, 248, 0.12)',
    borderWidth: 1,
    borderColor: 'rgba(56, 189, 248, 0.36)',
  },
  subtleGeoTagTxt: {
    color: '#bae6fd',
    fontSize: 11.8,
    fontWeight: '700',
  },
  formDropdownGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 9,
  },
  compactWarnBar: {
    paddingHorizontal: 10,
    paddingVertical: 7,
    borderRadius: 9,
    backgroundColor: 'rgba(120, 53, 15, 0.46)',
    borderWidth: 1,
    borderColor: '#f59e0b',
  },
  compactWarnTxt: {
    color: '#fef3c7',
    fontSize: 12,
    fontWeight: '700',
    lineHeight: 16.5,
  },
  unitRowCard: {
    paddingVertical: 8,
    paddingHorizontal: 10,
    borderRadius: 11,
    borderWidth: 1,
    gap: 5,
  },
  unitRowBlue: {
    backgroundColor: 'rgba(14, 28, 44, 0.52)',
    borderColor: 'rgba(56, 189, 248, 0.34)',
  },
  unitRowRed: {
    backgroundColor: 'rgba(48, 17, 20, 0.50)',
    borderColor: 'rgba(248, 113, 113, 0.34)',
  },
  calmUnitTopLine: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 6,
  },
  calmUnitTitle: {
    flexShrink: 1,
    color: '#ffffff',
    fontSize: 12.8,
    fontWeight: '800',
  },
  calmUnitControls: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    flexShrink: 0,
  },
  stepperCapsule: {
    flexDirection: 'row',
    alignItems: 'center',
    borderRadius: 7,
    backgroundColor: '#12100d',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.20)',
    overflow: 'hidden',
  },
  stepperMiniBtn: {
    paddingHorizontal: 5.5,
    paddingVertical: 3,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepperMiniBtnTxt: {
    color: '#f8fafc',
    fontSize: 12.5,
    fontWeight: '800',
  },
  stepperCountTxt: {
    color: '#ffffff',
    fontSize: 11.9,
    fontWeight: '800',
    minWidth: 21,
    textAlign: 'center',
  },
  iconActionBtn: {
    width: 24,
    height: 24,
    borderRadius: 7,
    backgroundColor: '#12100d',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.20)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  iconActionBtnActive: {
    borderColor: '#fb923c',
    backgroundColor: 'rgba(234, 88, 12, 0.28)',
  },
  iconActionBtnTxt: {
    color: '#e2e8f0',
    fontSize: 12,
    fontWeight: '800',
  },
  singleLineSliderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  sliderInlineLbl: {
    width: 64,
    color: '#cbd5e1',
    fontSize: 11.9,
    fontWeight: '700',
  },
  miniPctReset: {
    paddingHorizontal: 6,
    paddingVertical: 2.5,
    borderRadius: 6,
    backgroundColor: 'rgba(255, 255, 255, 0.12)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.22)',
  },
  miniPctResetTxt: {
    color: '#f8fafc',
    fontSize: 11.8,
    fontWeight: '700',
  },
  subElemGrid: {
    paddingTop: 6,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: 'rgba(255, 255, 255, 0.16)',
    gap: 5,
  },
  subElemRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  subElemLabel: {
    color: '#f1f5f9',
    fontSize: 12.2,
    fontWeight: '700',
  },
  heroFeSummaryTxt: {
    color: '#cbd5e1',
    fontSize: 12.2,
    fontWeight: '700',
  },
  heroTurnTag: {
    color: '#94a3b8',
    fontSize: 12,
    fontWeight: '800',
  },
  execGrid4: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 7,
  },
  execMetricBox: {
    width: '48.2%',
    flexGrow: 1,
    paddingVertical: 8,
    paddingHorizontal: 10,
    borderRadius: 10,
    backgroundColor: '#12100d',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.15)',
    gap: 2,
  },
  execMetricLbl: {
    color: '#94a3b8',
    fontSize: 11.8,
    fontWeight: '700',
  },
  execMetricVal: {
    color: '#ffffff',
    fontSize: 15.5,
    fontWeight: '800',
  },
  execMetricSub: {
    color: '#cbd5e1',
    fontSize: 11.8,
    fontWeight: '700',
  },
  heroConciseTakeaway: {
    color: '#e2e8f0',
    fontSize: 12.2,
    lineHeight: 16.8,
  },
  accordionCard: {
    borderRadius: 12,
    backgroundColor: 'rgba(18, 16, 13, 0.90)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.18)',
    overflow: 'hidden',
  },
  accordionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  accordionTitle: {
    flex: 1,
    color: '#f8fafc',
    fontSize: 12.8,
    fontWeight: '800',
  },
  accordionMetaTag: {
    color: '#94a3b8',
    fontSize: 11.9,
    fontWeight: '700',
  },
  accordionBody: {
    paddingHorizontal: 12,
    paddingBottom: 12,
    paddingTop: 4,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: 'rgba(255, 255, 255, 0.14)',
    gap: 8,
  },
  equationBox: {
    padding: 9,
    borderRadius: 9,
    backgroundColor: '#0c0b09',
    borderWidth: 1,
    borderColor: 'rgba(56, 189, 248, 0.30)',
  },
  equationTxt: {
    color: '#bae6fd',
    fontSize: 11.9,
    fontWeight: '700',
    lineHeight: 17.5,
    fontFamily: Platform.OS === 'ios' ? 'Menlo' : 'monospace',
  },
  ammoRow: {
    gap: 3,
  },
  ammoRowTitle: {
    flex: 1,
    minWidth: 130,
    color: '#f1f5f9',
    fontSize: 12.2,
    fontWeight: '700',
  },
  progressTrack: {
    height: 7,
    borderRadius: 99,
    backgroundColor: 'rgba(255, 255, 255, 0.13)',
    overflow: 'hidden',
  },
  progressFill: {
    height: '100%',
    borderRadius: 99,
  },
  subControlBox: {
    flex: 1,
    minWidth: 200,
    padding: 9,
    borderRadius: 10,
    backgroundColor: '#12100d',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.15)',
    gap: 4,
  },
  textInp: {
    paddingHorizontal: 11,
    paddingVertical: 8,
    borderRadius: 9,
    backgroundColor: '#12100d',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.22)',
    color: '#ffffff',
    fontSize: 12.6,
    fontWeight: '700',
  },
  subModalOverlay: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    backgroundColor: 'rgba(8, 7, 6, 0.84)',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 14,
    zIndex: 100,
  },
  subModalCard: {
    width: '100%',
    maxWidth: 680,
    maxHeight: '95%',
    padding: 13,
    borderRadius: 18,
    backgroundColor: '#12100d',
    borderWidth: 1.2,
    borderColor: 'rgba(255, 255, 255, 0.24)',
    gap: 8,
  },
  subModalCardCompact: {
    maxHeight: '97%',
    padding: 10,
    borderRadius: 16,
    gap: 6,
  },
  subModalHeaderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  subModalTitle: {
    flexShrink: 1,
    color: '#ffffff',
    fontSize: 14.5,
    fontWeight: '800',
  },
  singleFilterToolbar: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  searchBarBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 9,
    paddingVertical: Platform.OS === 'web' ? 5.5 : 6.5,
    borderRadius: 8,
    backgroundColor: 'rgba(255, 255, 255, 0.06)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.22)',
  },
  searchBarInput: {
    flex: 1,
    minWidth: 0,
    paddingVertical: 1,
    color: '#ffffff',
    fontSize: 12.5,
    fontWeight: '600',
    ...(Platform.OS === 'web' ? ({ outlineStyle: 'none' } as any) : {}),
  },
  searchClearBtn: {
    paddingHorizontal: 5.5,
    paddingVertical: 1.5,
    borderRadius: 6,
    backgroundColor: 'rgba(255, 255, 255, 0.14)',
  },
  searchClearTxt: {
    color: '#ffffff',
    fontSize: 11.8,
    fontWeight: '800',
  },
  matchCountTxt: {
    color: '#94a3b8',
    fontSize: 12,
    fontWeight: '700',
  },
  inlineResetBtn: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 7,
    backgroundColor: 'rgba(234, 88, 12, 0.24)',
    borderWidth: 1,
    borderColor: 'rgba(251, 146, 60, 0.65)',
  },
  inlineResetTxt: {
    color: '#fed7aa',
    fontSize: 11.8,
    fontWeight: '800',
  },
  emptyFilterBox: {
    padding: 16,
    borderRadius: 12,
    backgroundColor: 'rgba(255, 255, 255, 0.04)',
    borderWidth: 1,
    borderColor: 'rgba(248, 113, 113, 0.35)',
    alignItems: 'center',
    gap: 8,
  },
  slimPickerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    paddingVertical: 8,
    paddingHorizontal: 10,
    borderRadius: 10,
    backgroundColor: 'rgba(255, 255, 255, 0.05)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.14)',
  },
  slimGroupTag: {
    color: '#94a3b8',
    fontSize: 11.8,
    fontWeight: '800',
  },
  slimUnitCard: {
    paddingVertical: 7,
    paddingHorizontal: 9,
    borderRadius: 10,
    backgroundColor: 'rgba(255, 255, 255, 0.05)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.14)',
    gap: 5,
  },
  slimUnitMainLine: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 6,
  },
  slimUnitTitlePress: {
    flex: 1,
    minWidth: 0,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  roleColorDot: {
    width: 7,
    height: 7,
    borderRadius: 3.5,
    flexShrink: 0,
  },
  slimUnitTitle: {
    flexShrink: 1,
    color: '#ffffff',
    fontSize: 13,
    fontWeight: '800',
  },
  slimUnitMeta: {
    flexShrink: 2,
    color: '#94a3b8',
    fontSize: 11.8,
    fontWeight: '600',
  },
  slimUnitRightCluster: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    flexShrink: 0,
  },
  infoToggleBtn: {
    width: 23,
    height: 23,
    borderRadius: 11.5,
    backgroundColor: 'rgba(255, 255, 255, 0.08)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.18)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  infoToggleBtnActive: {
    borderColor: '#7dd3fc',
    backgroundColor: 'rgba(14, 116, 144, 0.35)',
  },
  infoToggleTxt: {
    color: '#cbd5e1',
    fontSize: 12,
    fontWeight: '800',
  },
  slimAddBtn: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 7,
    backgroundColor: 'rgba(234, 88, 12, 0.85)',
    borderWidth: 1,
    borderColor: '#fdba74',
  },
  slimAddBtnTxt: {
    color: '#ffffff',
    fontSize: 11.8,
    fontWeight: '800',
  },
  slimUnitExpandedNotes: {
    paddingTop: 5,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: 'rgba(255, 255, 255, 0.14)',
    gap: 2,
  },
  slimUnitFullName: {
    color: '#fde68a',
    fontSize: 12,
    fontWeight: '700',
  },
  corridorSwitcherBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 6,
    paddingHorizontal: 6,
    paddingVertical: 4,
    borderRadius: 11,
    backgroundColor: 'rgba(18, 16, 13, 0.90)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.16)',
  },
  corridorTabsGroup: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    flex: 1,
    minWidth: 0,
  },
  corridorSegBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 5,
    paddingHorizontal: 8,
    paddingVertical: 5,
    borderRadius: 8,
    backgroundColor: 'rgba(255, 255, 255, 0.04)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.12)',
    flexShrink: 1,
  },
  corridorSegBtnActive: {
    backgroundColor: 'rgba(14, 116, 144, 0.45)',
    borderColor: '#38bdf8',
  },
  corridorVerdictDot: {
    width: 7,
    height: 7,
    borderRadius: 3.5,
    flexShrink: 0,
  },
  corridorSegTxt: {
    color: '#cbd5e1',
    fontSize: 11.9,
    fontWeight: '700',
  },
  corridorSegTxtActive: {
    color: '#ffffff',
    fontWeight: '800',
  },
  corridorExportCluster: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    flexShrink: 0,
  },
  reciprocalRatioBar: {
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 9,
    backgroundColor: '#12100d',
    borderWidth: 1,
    borderColor: 'rgba(56, 189, 248, 0.28)',
  },
  reciprocalRatioTxt: {
    color: '#e0f2fe',
    fontSize: 12.1,
    fontWeight: '800',
    textAlign: 'center',
  },
  trafficChipBase: {
    paddingHorizontal: 7,
    paddingVertical: 2.5,
    borderRadius: 6,
    borderWidth: 1,
    flexShrink: 0,
  },
  trafficChipGreen: {
    backgroundColor: 'rgba(22, 101, 52, 0.44)',
    borderColor: 'rgba(74, 222, 128, 0.68)',
  },
  trafficChipAmber: {
    backgroundColor: 'rgba(120, 53, 15, 0.48)',
    borderColor: 'rgba(251, 191, 36, 0.70)',
  },
  trafficChipRed: {
    backgroundColor: 'rgba(127, 29, 29, 0.48)',
    borderColor: 'rgba(248, 113, 113, 0.72)',
  },
  trafficChipTxt: {
    fontSize: 11.8,
    fontWeight: '800',
  },
  excelCompareGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  excelColCard: {
    flex: 1,
    minWidth: 142,
    padding: 9,
    borderRadius: 10,
    backgroundColor: '#12100d',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.18)',
    gap: 3,
  },
  excelColCardHighlight: {
    backgroundColor: 'rgba(12, 42, 58, 0.42)',
    borderColor: 'rgba(56, 189, 248, 0.65)',
  },
  excelColTitle: {
    color: '#ffffff',
    fontSize: 12.2,
    fontWeight: '800',
  },
  excelColSub: {
    color: '#94a3b8',
    fontSize: 11.8,
    fontWeight: '700',
  },
  excelColRatio: {
    color: '#fde68a',
    fontSize: 13.4,
    fontWeight: '800',
  },
  excelColStat: {
    color: '#e2e8f0',
    fontSize: 11.9,
    fontWeight: '700',
    lineHeight: 15.8,
  },
  excelCasBugTxt: {
    color: '#fbbf24',
    fontSize: 11.8,
    fontWeight: '800',
  },
  excelColFoot: {
    color: '#94a3b8',
    fontSize: 11.8,
    lineHeight: 15.6,
    marginTop: 2,
  },
  excelDivergenceBox: {
    padding: 10,
    borderRadius: 10,
    backgroundColor: 'rgba(12, 11, 9, 0.92)',
    borderWidth: 1,
    borderColor: 'rgba(251, 191, 36, 0.34)',
    gap: 5,
  },
  excelDivergenceHdr: {
    color: '#fde68a',
    fontSize: 12.2,
    fontWeight: '800',
  },
});
