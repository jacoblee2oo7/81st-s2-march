import { Slider } from '@expo/ui/community/slider';
import { router } from 'expo-router';
import React, { useMemo, useState } from 'react';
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
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, {
  Circle,
  Defs,
  G,
  LinearGradient as SvgLinearGradient,
  Line,
  Path,
  Polygon,
  Rect,
  Stop,
  Text as SvgText,
} from 'react-native-svg';

import {
  TacticalBadge,
  TacticalGlassView,
  TacticalPillButton,
  triggerHaptic,
  type BadgeTone,
} from '@/components/TacticalGlass';
import {
  ALL_COFM_TEMPLATES,
  applyTurnAttritionAndAdvance,
  BLUE_TASK_ORG_PRESETS,
  clearAllSavedCofmEntries,
  closeCofmWargame,
  COFM_ILLUM_OPTIONS,
  COFM_MISSION_OPTIONS,
  COFM_RECON_OPTIONS,
  COFM_ROLE_CATEGORIES,
  COFM_VECTOR_PRESETS,
  COFM_WEATHER_OPTIONS,
  createForceRow,
  deleteSavedCofmEntry,
  DONOVIA_TASK_ORG_PRESETS,
  evaluateCofmScenario,
  exportFullChronologicalCofmLogText,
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
  setCofmActiveStep,
  updateCofmEnv,
  updateCofmState,
  useCofmStore,
  type CofmCatalogLandmark,
  type CofmEvaluationResult,
  type CofmForceRow,
  type CofmObstacleId,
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
// CROSS-PLATFORM STARTING STRENGTH SLIDER (10% - 100%)
// ============================================================================

function CrossPlatformPercentSlider({
  value,
  min = 10,
  max = 100,
  accentColor = '#ea580c',
  onChange,
  testId,
}: {
  value: number;
  min?: number;
  max?: number;
  accentColor?: string;
  onChange: (next: number) => void;
  testId?: string;
}) {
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
        aria-label="Unit Starting Strength Percent"
        onChange={(ev: any) => {
          const n = Math.max(min, Math.min(max, Math.round(Number(ev?.target?.value ?? value))));
          onChange(n);
        }}
        style={{
          width: '100%',
          height: '24px',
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
      onValueChange={(v) => onChange(Math.max(min, Math.min(max, Math.round(v))))}
      style={{ width: '100%', height: 28 }}
    />
  );
}

// ============================================================================
// SVG 1: INTERACTIVE LIDAR 2D SWATH CROSS-SECTION & WEAPON STANDOFF ARCS
//        (Strictly >= 11px font floor & preserveAspectRatio="xMidYMid meet")
// ============================================================================

export function CofmLidarCrossSectionSvg({
  transect,
  visCapKm,
  actor,
  availWidth = 720,
}: {
  transect: CofmSwathTransect;
  visCapKm: number;
  actor: ThreatActorId;
  availWidth?: number;
}) {
  const compact = availWidth < 520;
  const W = compact ? 356 : 720;
  const H = compact ? 264 : 286;
  const padL = compact ? 46 : 56;
  const padR = compact ? 14 : 24;
  const wpnTop = compact ? 44 : 34;
  const terrTop = compact ? 134 : 122;
  const padB = compact ? 28 : 34;
  const plotW = W - padL - padR;
  const plotH = H - terrTop - padB;
  const svgPixelH = Math.max(175, Math.round((Math.min(W, availWidth) / W) * H));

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

  // Center-lane terrain polygon & polyline
  const centerLinePts = pts.map((p) => `${xOfKm(p[0]).toFixed(1)},${yOfElev(p[1]).toFixed(1)}`);
  const fillPath =
    pts.length >= 2
      ? `M ${padL},${terrTop + plotH} L ` +
        pts.map((p) => `${xOfKm(p[0]).toFixed(1)},${yOfElev(p[1]).toFixed(1)}`).join(' L ') +
        ` L ${padL + plotW},${terrTop + plotH} Z`
      : '';

  // 5-Lane Swath Envelope [minZ..maxZ] across frontage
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
      label: actor === 'OLVANA' ? 'AFT-10 NLOS 10km' : 'Kornet-D 5.5km',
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
      yRow: wpnTop + 26,
    },
    {
      label: 'Blue TOW-2B 3.75km',
      rangeKm: 3.75,
      fromRed: false,
      color: '#38bdf8',
      yRow: wpnTop + 42,
    },
    {
      label: '81st Javelin 2.5km',
      rangeKm: 2.5,
      fromRed: false,
      color: '#22c55e',
      yRow: wpnTop + 58,
    },
    {
      label: '81mm Mtr / LUS 5.6km+',
      rangeKm: 5.6,
      fromRed: false,
      color: '#f59e0b',
      isIndirect: true,
      yRow: wpnTop + 74,
    },
  ];

  const yTicks = [yMin, Math.round((yMin + yMax) * 0.5), yMax];
  const xTicks = [0, Number((distKm * 0.5).toFixed(2)), distKm];

  return (
    <View style={styles.svgCardWrap}>
      <Svg
        viewBox={`0 0 ${W} ${H}`}
        width="100%"
        height={compact ? svgPixelH : Math.min(276, svgPixelH)}
        preserveAspectRatio="xMidYMid meet">
        <Defs>
          <SvgLinearGradient id="cofmTerrFill" x1="0" y1="0" x2="0" y2="1">
            <Stop offset="0%" stopColor="#ca8a04" stopOpacity={0.44} />
            <Stop offset="100%" stopColor="#422006" stopOpacity={0.85} />
          </SvgLinearGradient>
        </Defs>

        <Rect x={0} y={0} width={W} height={H} rx={12} fill="#10141d" stroke="rgba(148,163,184,0.28)" strokeWidth={1.2} />

        {/* Title Header inside SVG (Strictly >= 11.5px rendered on screen) */}
        {compact ? (
          <>
            <SvgText x={10} y={18} fill="#e2e8f0" fontSize={12.2} fontWeight="800">
              {`5-LANE × 32-STN LiDAR SWATH (${transect.frontageM}m) · LOS ${transect.losClearPct}%`}
            </SvgText>
            <SvgText x={10} y={33} fill="#fcd34d" fontSize={11.8} fontWeight="800">
              {`ΔZ ${transect.deltaElevM >= 0 ? '+' : ''}${transect.deltaElevM}m · Crag >18°: ${transect.cragPct18}% · Open <4°: ${transect.openBasinPct}%`}
            </SvgText>
          </>
        ) : (
          <>
            <SvgText x={14} y={21} fill="#e2e8f0" fontSize={12.5} fontWeight="800">
              {`5-LANE × 32-STN BARE-EARTH LiDAR SWATH (${transect.frontageM}m FRONTAGE) · LOS CLEAR ${transect.losClearPct}%`}
            </SvgText>
            <SvgText x={W - 14} y={21} fill="#fcd34d" fontSize={12} fontWeight="800" textAnchor="end">
              {`ΔZ ${transect.deltaElevM >= 0 ? '+' : ''}${transect.deltaElevM}m · Crag >18°: ${transect.cragPct18}%`}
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
                stroke="rgba(148, 163, 184, 0.18)"
                strokeDasharray="4,4"
                strokeWidth={1}
              />
              <SvgText
                x={padL - 5}
                y={py + 4}
                fill="#cbd5e1"
                fontSize={compact ? 11.8 : 11.5}
                fontWeight="700"
                textAnchor="end">
                {`${yt}m`}
              </SvgText>
            </G>
          );
        })}

        {/* 5-Lane Min/Max Elevation Swath Envelope */}
        {swathBandPts ? (
          <Polygon
            points={swathBandPts}
            fill="rgba(56, 189, 248, 0.16)"
            stroke="rgba(56, 189, 248, 0.36)"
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
            strokeWidth={2.4}
          />
        ) : null}

        {/* Direct-Fire LOS Ray from Blue [A] (+2.2m) to Red [B] (+2.3m) */}
        <Line
          x1={xA}
          y1={yA - 4}
          x2={xB}
          y2={yB - 4}
          stroke={transect.losClearPct >= 50 ? '#34d399' : '#f97316'}
          strokeWidth={1.8}
          strokeDasharray={transect.losClearPct >= 50 ? '7,4' : '3,4'}
        />

        {/* Weapon Effective Standoff Range Bars (Clipped dynamically by Weather Visibility!) */}
        {weaponBands.map((wb) => {
          const effReach = wb.isIndirect ? wb.rangeKm : Math.min(wb.rangeKm, visCapKm);
          const spanFrac = Math.min(1, effReach / distKm);
          const xStart = wb.fromRed ? padL + plotW * (1 - spanFrac) : padL;
          const xEnd = wb.fromRed ? padL + plotW : padL + plotW * spanFrac;
          const lblX = wb.fromRed ? Math.max(padL + 6, xEnd - 6) : Math.min(padL + plotW - 6, xStart + 6);
          return (
            <G key={wb.label}>
              <Line
                x1={xStart}
                y1={wb.yRow}
                x2={xEnd}
                y2={wb.yRow}
                stroke={wb.color}
                strokeWidth={2.6}
                strokeOpacity={0.86}
              />
              <Circle cx={wb.fromRed ? xStart : xEnd} cy={wb.yRow} r={3.2} fill={wb.color} />
              <SvgText
                x={lblX}
                y={wb.yRow - 3}
                fill={wb.color}
                fontSize={compact ? 11.8 : 11.5}
                fontWeight="800"
                textAnchor={wb.fromRed ? 'end' : 'start'}>
                {effReach < wb.rangeKm ? `${wb.label} (Cap ${visCapKm}km)` : wb.label}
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
              strokeWidth={2}
              strokeDasharray="5,3"
            />
            <Rect
              x={Math.min(W - 168, Math.max(padL + 4, xOfKm(visCapKm) - 74))}
              y={terrTop + plotH - 24}
              width={148}
              height={19}
              rx={5}
              fill="rgba(120, 53, 15, 0.94)"
              stroke="#f59e0b"
              strokeWidth={1.2}
            />
            <SvgText
              x={Math.min(W - 94, Math.max(padL + 78, xOfKm(visCapKm)))}
              y={terrTop + plotH - 10.5}
              fill="#fef3c7"
              fontSize={11.8}
              fontWeight="800"
              textAnchor="middle">
              {`VIS CAP ${visCapKm.toFixed(1)} KM`}
            </SvgText>
          </G>
        ) : null}

        {/* Blue [A] & Red [B] Endpoint Pins */}
        <Circle cx={xA} cy={yA} r={6} fill="#0284c7" stroke="#ffffff" strokeWidth={2} />
        <SvgText x={xA + 9} y={Math.max(terrTop + 13, yA - 11)} fill="#7dd3fc" fontSize={11.8} fontWeight="800">
          {`[A] ${Math.round(transect.elevOriginM)}m`}
        </SvgText>

        <Circle cx={xB} cy={yB} r={6} fill="#dc2626" stroke="#ffffff" strokeWidth={2} />
        <SvgText
          x={xB - 9}
          y={Math.max(terrTop + 13, yB - 18)}
          fill="#fca5a5"
          fontSize={11.8}
          fontWeight="800"
          textAnchor="end">
          {`[B] ${Math.round(transect.elevObjM)}m`}
        </SvgText>

        {/* Bottom Range Axis Labels (>= 11.8px) */}
        <Line
          x1={padL}
          y1={terrTop + plotH}
          x2={padL + plotW}
          y2={terrTop + plotH}
          stroke="rgba(148, 163, 184, 0.45)"
          strokeWidth={1.2}
        />
        {xTicks.map((xt, idx) => (
          <SvgText
            key={`xt_${idx}`}
            x={xOfKm(xt)}
            y={H - (compact ? 9 : 13)}
            fill="#e2e8f0"
            fontSize={11.8}
            fontWeight="800"
            textAnchor={idx === 0 ? 'start' : idx === xTicks.length - 1 ? 'end' : 'middle'}>
            {idx === 0
              ? compact
                ? '0.0km · [A]'
                : '0.0 km · BLUE [A]'
              : idx === xTicks.length - 1
                ? compact
                  ? `${xt.toFixed(2)}km · [B]`
                  : `${xt.toFixed(2)} km · RED [B]`
                : `${xt.toFixed(2)} km`}
          </SvgText>
        ))}
      </Svg>
    </View>
  );
}

// ============================================================================
// SVG 2: GLASS-BOX 6-STAGE MULTIPLIER WATERFALL DIAGRAM FOR THE S3
//        (Strictly >= 11px font floor & preserveAspectRatio="xMidYMid meet")
// ============================================================================

export function CofmWaterfallSvg({
  evalRes,
  availWidth = 720,
}: {
  evalRes: CofmEvaluationResult;
  availWidth?: number;
}) {
  const compact = availWidth < 520;
  const W = compact ? 356 : 720;
  const rowH = compact ? 44 : 42;
  const padT = compact ? 46 : 36;
  const padB = compact ? 10 : 14;
  const H = padT + evalRes.waterfall.length * rowH + padB;
  const labelW = compact ? 122 : 166;
  const barAreaW = W - labelW - (compact ? 68 : 148);
  const svgPixelH = Math.max(210, Math.round((Math.min(W, availWidth) / W) * H));

  const maxFe = Math.max(
    0.5,
    ...evalRes.waterfall.flatMap((s) => [s.blueFe, s.redFe]),
  );

  return (
    <View style={styles.svgCardWrap}>
      <Svg
        viewBox={`0 0 ${W} ${H}`}
        width="100%"
        height={compact ? svgPixelH : Math.min(H, svgPixelH)}
        preserveAspectRatio="xMidYMid meet">
        <Rect x={0} y={0} width={W} height={H} rx={12} fill="#10141d" stroke="rgba(148,163,184,0.28)" strokeWidth={1.2} />

        {compact ? (
          <>
            <SvgText x={10} y={18} fill="#7dd3fc" fontSize={12.4} fontWeight="800">
              S3 GLASS-BOX COMBAT POWER WATERFALL
            </SvgText>
            <SvgText x={10} y={34} fill="#cbd5e1" fontSize={11.8} fontWeight="800">
              1.00 FE = Mech Bn   ·   ■ Blue 81st   ·   ■ Red OPFOR
            </SvgText>
          </>
        ) : (
          <>
            <SvgText x={14} y={22} fill="#7dd3fc" fontSize={12.5} fontWeight="800">
              S3 GLASS-BOX COMBAT POWER WATERFALL (1.00 FE = MECH BN)
            </SvgText>
            <SvgText x={W - 14} y={22} fill="#cbd5e1" fontSize={11.5} fontWeight="800" textAnchor="end">
              ■ BLUE 81st   ·   ■ RED OPFOR
            </SvgText>
          </>
        )}

        {evalRes.waterfall.map((st, idx) => {
          const y0 = padT + idx * rowH;
          const bW = Math.max(4, (st.blueFe / maxFe) * barAreaW);
          const rW = Math.max(4, (st.redFe / maxFe) * barAreaW);
          const isFinal = idx === evalRes.waterfall.length - 1;
          return (
            <G key={st.stepNum}>
              {isFinal ? (
                <Rect
                  x={5}
                  y={y0 - 2}
                  width={W - 10}
                  height={rowH - 2}
                  rx={8}
                  fill="rgba(56, 189, 248, 0.09)"
                  stroke="rgba(56, 189, 248, 0.35)"
                  strokeWidth={1}
                />
              ) : null}

              <SvgText
                x={compact ? 10 : 14}
                y={y0 + 17}
                fill={isFinal ? '#ffffff' : '#e2e8f0'}
                fontSize={12.2}
                fontWeight="800">
                {st.shortTitle}
              </SvgText>
              <SvgText x={compact ? 10 : 14} y={y0 + 32} fill="#94a3b8" fontSize={11.8} fontWeight="700">
                {idx === 0
                  ? 'Baseline WEI/WUV'
                  : `B ${st.blueMult.toFixed(2)}× · R ${st.redMult.toFixed(2)}×`}
              </SvgText>

              {/* Blue Bar */}
              <Rect
                x={labelW}
                y={y0 + 5}
                width={bW}
                height={12.5}
                rx={4}
                fill="#38bdf8"
              />
              <SvgText
                x={labelW + bW + 5}
                y={y0 + 15.5}
                fill="#bae6fd"
                fontSize={11.8}
                fontWeight="800">
                {`${st.blueFe.toFixed(2)} FE`}
              </SvgText>

              {/* Red Bar */}
              <Rect
                x={labelW}
                y={y0 + 21.5}
                width={rW}
                height={12.5}
                rx={4}
                fill="#ef4444"
              />
              <SvgText
                x={labelW + rW + 5}
                y={y0 + 32}
                fill="#fecaca"
                fontSize={11.8}
                fontWeight="800">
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

export function CofmWargameModal() {
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const isWideDesktop = width >= 1040;
  const isCompactMobile = width < 700;
  const svgAvailWidth = isCompactMobile ? Math.max(280, width - 56) : 720;
  const { modalOpen, activeStep, state, savedLog } = useCofmStore();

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
  const [toastBanner, setToastBanner] = useState<string | null>(null);

  const evalRes = useMemo(() => evaluateCofmScenario(state), [state]);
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
    }, 3200);
  };

  const handleViewSwathOnLiveMap = (activatePicker = false) => {
    triggerHaptic('medium');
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

  const verdictTone: BadgeTone =
    evalRes.verdict === 'FAVORABLE'
      ? 'emerald'
      : evalRes.verdict === 'MARGINAL RISK'
        ? 'amber'
        : 'crimson';

  const hasActiveUnitFilters =
    addUnitSearch.trim().length > 0 || addUnitRoleFilter !== 'ALL' || addUnitCatFilter !== 'ALL';
  const hasActiveLandmarkFilters =
    landmarkSearch.trim().length > 0 || landmarkGroupFilter !== 'ALL';

  return (
    <Modal
      visible={modalOpen}
      transparent
      animationType="fade"
      onRequestClose={() => closeCofmWargame()}>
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
            {/* TOP COMMAND HEADER */}
            {isCompactMobile ? (
              <View style={{ gap: 6 }}>
                <View style={styles.mobileHdrTopLine}>
                  <Text style={styles.modalTitleCompact} numberOfLines={1}>
                    81st S2 · LiDAR COFM
                  </Text>
                  <View style={styles.mobileHdrPills}>
                    <TacticalPillButton
                      label="OLVANA"
                      active={state.threatActor === 'OLVANA'}
                      ember={state.threatActor === 'OLVANA'}
                      onPress={() => setThreatActor('OLVANA')}
                      style={styles.compactHdrPill}
                    />
                    <TacticalPillButton
                      label="DONOVIA"
                      active={state.threatActor === 'DONOVIA'}
                      ember={state.threatActor === 'DONOVIA'}
                      onPress={() => setThreatActor('DONOVIA')}
                      style={styles.compactHdrPill}
                    />
                    <TacticalPillButton
                      label="✕"
                      onPress={() => closeCofmWargame()}
                      style={styles.compactHdrPill}
                    />
                  </View>
                </View>
                <View style={[styles.mobileHdrTopLine, { flexWrap: 'wrap' }]}>
                  <View style={styles.badgeRowWrap}>
                    <TacticalBadge
                      label={`T${state.turnNumber} · ${evalRes.verdict} · ${evalRes.adjustedRatioBlueToRed.toFixed(2)}:1`}
                      tone={verdictTone}
                    />
                    <TacticalBadge label={`EST ${evalRes.estimatedDurationMin}M`} tone="amber" />
                    {evalRes.reloadCliffMin !== null ? (
                      <TacticalBadge
                        label={`Reload Cliff @ Min ${evalRes.reloadCliffMin}`}
                        tone="crimson"
                      />
                    ) : null}
                  </View>
                  <TacticalPillButton
                    label="Map →"
                    onPress={() => handleViewSwathOnLiveMap(false)}
                    style={styles.compactHdrPill}
                  />
                </View>
              </View>
            ) : (
              <View style={styles.topHdrRow}>
                <View style={{ flex: 1, minWidth: 200, gap: 4 }}>
                  <View style={styles.badgeRowWrap}>
                    <TacticalBadge label={`TURN ${state.turnNumber} · 4-STEP LiDAR COFM`} tone="cyan" />
                    <TacticalBadge
                      label={`${evalRes.verdict} · ${evalRes.adjustedRatioBlueToRed.toFixed(2)}:1`}
                      tone={verdictTone}
                    />
                    <TacticalBadge label={`EST ${evalRes.estimatedDurationMin} MIN`} tone="amber" />
                    {evalRes.reloadCliffMin !== null ? (
                      <TacticalBadge
                        label={`Reload Cliff @ Min ${evalRes.reloadCliffMin}`}
                        tone="crimson"
                      />
                    ) : null}
                  </View>
                  <Text style={styles.modalTitle} numberOfLines={1}>
                    81st MBCT (ISV) Correlation of Forces & Means Wargame
                  </Text>
                </View>

                <View style={styles.hdrRightCluster}>
                  <TacticalPillButton
                    label="OLVANA"
                    active={state.threatActor === 'OLVANA'}
                    ember={state.threatActor === 'OLVANA'}
                    onPress={() => setThreatActor('OLVANA')}
                  />
                  <TacticalPillButton
                    label="DONOVIA"
                    active={state.threatActor === 'DONOVIA'}
                    ember={state.threatActor === 'DONOVIA'}
                    onPress={() => setThreatActor('DONOVIA')}
                  />
                  <TacticalPillButton
                    label="Swath on Map →"
                    onPress={() => handleViewSwathOnLiveMap(false)}
                  />
                  <TacticalPillButton
                    label="✕ Close"
                    onPress={() => closeCofmWargame()}
                  />
                </View>
              </View>
            )}

            {/* 5-TAB STEPPER BAR */}
            <View style={[styles.stepperBar, isCompactMobile && { gap: 5 }]}>
              {(
                [
                  [1, '1 · LiDAR Swath [A→B]'],
                  [2, '2 · Mojave, Recon & EW'],
                  [3, '3 · Forces & Attrition'],
                  [4, '4 · Glass-Box S3'],
                  ['LOG', isCompactMobile ? `Log (${savedLog.length})` : `Saved Log (${savedLog.length})`],
                ] as const
              ).map(([stepId, lbl]) => (
                <TacticalPillButton
                  key={String(stepId)}
                  label={lbl}
                  active={activeStep === stepId}
                  ember={activeStep === stepId}
                  onPress={() => setCofmActiveStep(stepId)}
                  style={[styles.stepTabBtn, isCompactMobile && styles.stepTabBtnCompact]}
                />
              ))}
            </View>

            {toastBanner ? (
              <View style={styles.toastBar}>
                <Text style={styles.toastTxt}>{toastBanner}</Text>
              </View>
            ) : null}

            {/* MAIN WORKSPACE BODY (Responsive Two-Column on >=1040px Desktop so S3 Glass-Box Verdict Rail stays live!) */}
            <View style={[styles.bodyColumns, isWideDesktop && activeStep !== 4 && activeStep !== 'LOG' && styles.bodyColumnsSplit]}>
              <ScrollView
                style={{ flex: 1.35 }}
                contentContainerStyle={styles.scrollBody}
                showsVerticalScrollIndicator={false}
                keyboardShouldPersistTaps="handled">
                {activeStep === 1 ? (
                  <Step1LidarVectorPane
                    state={state}
                    evalRes={evalRes}
                    svgAvailWidth={svgAvailWidth}
                    onOpenLandmarkPicker={(slot) => {
                      setLandmarkSearch('');
                      setLandmarkGroupFilter('ALL');
                      setLandmarkPickerSlot(slot);
                    }}
                    onPickOnLiveMap={() => handleViewSwathOnLiveMap(true)}
                  />
                ) : activeStep === 2 ? (
                  <Step2EnvironmentPane state={state} evalRes={evalRes} />
                ) : activeStep === 3 ? (
                  <Step3ForceComposerPane
                    state={state}
                    evalRes={evalRes}
                    onOpenAddModal={(side) => {
                      setAddUnitSearch('');
                      setAddUnitRoleFilter('ALL');
                      setAddUnitCatFilter('ALL');
                      setAddUnitSide(side);
                    }}
                    onToast={showQuickToast}
                  />
                ) : activeStep === 4 ? (
                  <Step4GlassBoxPane
                    state={state}
                    evalRes={evalRes}
                    svgAvailWidth={svgAvailWidth}
                    isCompactMobile={isCompactMobile}
                    onToast={showQuickToast}
                  />
                ) : (
                  <SavedLogArchivePane
                    savedLog={savedLog}
                    onToast={showQuickToast}
                  />
                )}
              </ScrollView>

              {/* LIVE RIGHT-HAND S3 EXECUTIVE SUMMARY RAIL ON WIDE DESKTOP (Steps 1-3) */}
              {isWideDesktop && activeStep !== 4 && activeStep !== 'LOG' ? (
                <ScrollView
                  style={styles.desktopSideRail}
                  contentContainerStyle={{ gap: 10, paddingBottom: 14 }}
                  showsVerticalScrollIndicator={false}>
                  <View style={styles.cardBox}>
                    <View style={styles.rowBetween}>
                      <Text style={styles.kicker}>LIVE S3 GLASS-BOX VERDICT</Text>
                      <TacticalBadge label={evalRes.verdict} tone={verdictTone} />
                    </View>
                    <Text style={styles.bigRatioTxt}>{evalRes.ratioDisplay}</Text>
                    <Text style={styles.subDescTxt}>{`FM 6-0 Req: ${evalRes.requiredDisplay} · Est Battle: ${evalRes.durationRangeLabel}`}</Text>
                    <Text style={styles.bodyTxt}>{evalRes.verdictDetail}</Text>
                  </View>

                  <CofmWaterfallSvg evalRes={evalRes} />

                  <View style={styles.cardBox}>
                    <View style={styles.rowBetween}>
                      <Text style={styles.kicker}>ANTI-ARMOR KILL-BUDGET AUDIT</Text>
                      <View style={styles.badgeRowWrap}>
                        <TacticalBadge
                          label={`KILL-BUDGET ${evalRes.killBudgetStatus}`}
                          tone={
                            evalRes.killBudgetStatus === 'GREEN'
                              ? 'emerald'
                              : evalRes.killBudgetStatus === 'AMBER'
                                ? 'amber'
                                : 'crimson'
                          }
                        />
                        {evalRes.reloadCliffMin !== null ? (
                          <TacticalBadge
                            label={`Reload Cliff @ Min ${evalRes.reloadCliffMin}`}
                            tone="crimson"
                          />
                        ) : null}
                      </View>
                    </View>
                    <Text style={styles.boldWhiteTxt}>{evalRes.killBudgetHeadline}</Text>
                    <Text style={styles.bodyTxt}>{evalRes.killBudgetDetail}</Text>
                    <View style={styles.wrapRow}>
                      <TacticalPillButton
                        label="Open Full Step 4 S3 Breakdown →"
                        ember
                        onPress={() => setCofmActiveStep(4)}
                        style={{ flex: 1 }}
                      />
                    </View>
                  </View>
                </ScrollView>
              ) : null}
            </View>

            {/* BOTTOM QUICK NAVIGATION FOOTER */}
            <View style={styles.footerBar}>
              <Text style={styles.footerSummaryTxt} numberOfLines={1}>
                {isCompactMobile
                  ? `B ${evalRes.blueFinalFe.toFixed(2)} vs R ${evalRes.redFinalFe.toFixed(2)} FE (${evalRes.adjustedRatioBlueToRed.toFixed(2)}:1)`
                  : `Blue ${evalRes.blueFinalFe.toFixed(2)} FE vs Red ${evalRes.redFinalFe.toFixed(2)} FE · Ratio ${evalRes.adjustedRatioBlueToRed.toFixed(2)}:1 · ${evalRes.durationRangeLabel}`}
              </Text>
              <View style={{ flexDirection: 'row', gap: 5, flexShrink: 0 }}>
                {typeof activeStep === 'number' && activeStep > 1 ? (
                  <TacticalPillButton
                    label="← Prev"
                    onPress={() => setCofmActiveStep((activeStep - 1) as 1 | 2 | 3)}
                    style={isCompactMobile ? styles.compactHdrPill : undefined}
                  />
                ) : null}
                {typeof activeStep === 'number' && activeStep < 4 ? (
                  <TacticalPillButton
                    label={`Step ${activeStep + 1} →`}
                    ember
                    onPress={() => setCofmActiveStep((activeStep + 1) as 2 | 3 | 4)}
                    style={isCompactMobile ? styles.compactHdrPill : undefined}
                  />
                ) : activeStep !== 'LOG' ? (
                  <TacticalPillButton
                    label={isCompactMobile ? 'Save ★' : 'Save Assessment ★'}
                    ember
                    onPress={() => {
                      const saved = saveCurrentCofmAssessment();
                      triggerHaptic('success');
                      showQuickToast(`Saved "${saved.title}" to offline Wargame Log (${savedLog.length + 1} stored).`);
                    }}
                    style={isCompactMobile ? styles.compactHdrPill : undefined}
                  />
                ) : null}
              </View>
            </View>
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
                <Text style={styles.subModalTitle} numberOfLines={2}>
                  {landmarkPickerSlot === 'A'
                    ? 'Select Blue Origin [A] Landmark'
                    : 'Select Red Objective [B] Landmark'}
                </Text>
                <TacticalPillButton
                  label="✕"
                  onPress={() => setLandmarkPickerSlot(null)}
                  style={isCompactMobile ? styles.compactHdrPill : undefined}
                />
              </View>

              <CofmSearchField
                value={landmarkSearch}
                onChangeText={setLandmarkSearch}
                placeholder="Search Pass, K1–K21, OP/COP, NAI, PAA, or MGRS..."
                testId="cofm-landmark-search-input"
                clearTestId="cofm-landmark-search-clear"
              />

              <View style={styles.filterChipWrap}>
                {(
                  [
                    ['ALL', `All (${landmarkGroupCounts.ALL})`],
                    ['PASS', `Passes (${landmarkGroupCounts.PASS})`],
                    ['KEY_TERRAIN', `Key Terrain (${landmarkGroupCounts.KEY_TERRAIN})`],
                    ['OFFICIAL_OP', `OPs & COPs (${landmarkGroupCounts.OFFICIAL_OP})`],
                    [
                      'NAI',
                      landmarkSearch.trim()
                        ? `60-NAI (${landmarkGroupCounts.NAI})`
                        : '60-NAI',
                    ],
                    [
                      'RED_PAA',
                      landmarkSearch.trim()
                        ? `Red PAAs (${landmarkGroupCounts.RED_PAA})`
                        : 'Red PAAs',
                    ],
                  ] as const
                ).map(([gid, glbl]) => (
                  <CofmFilterChip
                    key={gid}
                    label={glbl}
                    active={landmarkGroupFilter === gid}
                    variant="role"
                    compact={isCompactMobile}
                    onPress={() => setLandmarkGroupFilter(gid)}
                  />
                ))}
              </View>

              <View style={styles.matchStatusBar}>
                <Text style={styles.matchCountTxt}>
                  {`Showing ${filteredLandmarks.length} of ${allLandmarks.length} Fort Irwin landmarks`}
                </Text>
                {hasActiveLandmarkFilters ? (
                  <Pressable
                    onPress={() => {
                      triggerHaptic('selection');
                      setLandmarkSearch('');
                      setLandmarkGroupFilter('ALL');
                    }}
                    style={styles.inlineResetBtn}>
                    <Text style={styles.inlineResetTxt}>Reset Filters</Text>
                  </Pressable>
                ) : null}
              </View>

              <ScrollView
                style={{ flexShrink: 1, maxHeight: isCompactMobile ? 460 : 420 }}
                contentContainerStyle={{ gap: 6, paddingBottom: 4 }}
                keyboardShouldPersistTaps="handled">
                {filteredLandmarks.length === 0 ? (
                  <View style={styles.emptyFilterBox}>
                    <Text style={styles.boldWhiteTxt}>No landmarks match active filters</Text>
                    <Text style={styles.subDescTxt}>
                      Clear the search query or reset the landmark category pill to view all 160 catalog locations.
                    </Text>
                    <TacticalPillButton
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
                      style={styles.pickerRow}>
                      <View style={{ flex: 1, minWidth: 0 }}>
                        <Text style={styles.boldWhiteTxt}>{lm.label}</Text>
                        <Text style={styles.subDescTxt}>{`${lm.point.mgrs} · ${lm.point.elevM}m`}</Text>
                      </View>
                      <TacticalBadge
                        label={
                          lm.group === 'OFFICIAL_OP'
                            ? 'OP / COP'
                            : lm.group === 'RED_PAA'
                              ? 'RED PAA'
                              : lm.group.replace('_', ' ')
                        }
                        tone={
                          lm.group === 'KEY_TERRAIN'
                            ? 'purple'
                            : lm.group === 'PASS'
                              ? 'amber'
                              : lm.group === 'RED_PAA'
                                ? 'crimson'
                                : lm.group === 'OFFICIAL_OP'
                                  ? 'emerald'
                                  : 'cyan'
                        }
                      />
                    </Pressable>
                  ))
                )}
              </ScrollView>
            </View>
          </View>
        ) : null}

        {/* SUB-MODAL 2: ADD MULTI-ECHELON UNIT / PARTIAL ATTACHMENT PICKER */}
        {addUnitSide ? (
          <View
            style={[
              styles.subModalOverlay,
              isCompactMobile && {
                paddingHorizontal: 8,
                paddingTop: Math.max(8, insets.top + 4),
                paddingBottom: Math.max(8, insets.bottom + 4),
              },
            ]}>
            <View
              style={[
                styles.subModalCard,
                isCompactMobile && styles.subModalCardCompact,
                addUnitSide === 'RED' && { borderColor: 'rgba(248, 113, 113, 0.62)' },
              ]}>
              <View style={styles.subModalHeaderRow}>
                <Text style={styles.subModalTitle} numberOfLines={2}>
                  {addUnitSide === 'BLUE'
                    ? '+ Add Blue 81st MBCT Unit or Attachment'
                    : `+ Add Red ${state.threatActor} Unit or Attachment`}
                </Text>
                <TacticalPillButton
                  label="✕"
                  onPress={() => setAddUnitSide(null)}
                  style={isCompactMobile ? styles.compactHdrPill : undefined}
                />
              </View>

              {/* INSTANT SEARCH BAR WITH MAGNIFYING GLASS & 1-TAP CLEAR */}
              <CofmSearchField
                value={addUnitSearch}
                onChangeText={setAddUnitSearch}
                placeholder="Search unit, recon, weapon, or callsign..."
                testId="cofm-unit-search-input"
                clearTestId="cofm-unit-search-clear"
              />

              {/* ROW 1: COMBINABLE ROLE / WARFIGHTING FUNCTION FILTER CHIPS (LIVE COUNTS) */}
              <View style={styles.filterChipWrap}>
                <CofmFilterChip
                  label={`All Roles (${unitRoleCounts.ALL ?? 0})`}
                  active={addUnitRoleFilter === 'ALL'}
                  variant="role"
                  compact={isCompactMobile}
                  testId="cofm-role-chip-ALL"
                  onPress={() => setAddUnitRoleFilter('ALL')}
                />
                {COFM_ROLE_CATEGORIES.map((rc) => (
                  <CofmFilterChip
                    key={rc.id}
                    label={`${rc.label} (${unitRoleCounts[rc.id] ?? 0})`}
                    active={addUnitRoleFilter === rc.id}
                    variant="role"
                    compact={isCompactMobile}
                    testId={`cofm-role-chip-${rc.id}`}
                    onPress={() => setAddUnitRoleFilter(rc.id)}
                  />
                ))}
              </View>

              {/* ROW 2: COMBINABLE ECHELON FILTER CHIPS (LIVE COUNTS) */}
              <View style={styles.filterChipWrap}>
                {(
                  [
                    ['ALL', `All Echelons (${unitEchelonCounts.ALL})`],
                    ['BATTALIONS', `Battalions (${unitEchelonCounts.BATTALIONS})`],
                    ['COMPANIES', `Companies (${unitEchelonCounts.COMPANIES})`],
                    ['BATTERIES', `Batteries (${unitEchelonCounts.BATTERIES})`],
                    ['PLATOONS_SLICES', `Platoons & Slices (${unitEchelonCounts.PLATOONS_SLICES})`],
                  ] as const
                ).map(([cid, clbl]) => (
                  <CofmFilterChip
                    key={cid}
                    label={clbl}
                    active={addUnitCatFilter === cid}
                    variant="echelon"
                    compact={isCompactMobile}
                    testId={`cofm-echelon-chip-${cid}`}
                    onPress={() => setAddUnitCatFilter(cid)}
                  />
                ))}
              </View>

              {/* LIVE MATCH COUNT & 1-TAP RESET */}
              <View style={styles.matchStatusBar}>
                <Text style={styles.matchCountTxt} testID="cofm-unit-match-count">
                  {`Showing ${filteredUnitTemplates.length} of ${sideTemplates.length}`}
                </Text>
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
                    <Text style={styles.inlineResetTxt}>Reset Filters</Text>
                  </Pressable>
                ) : null}
              </View>

              <ScrollView
                style={{ flexShrink: 1, maxHeight: isCompactMobile ? 515 : 460 }}
                contentContainerStyle={{ gap: isCompactMobile ? 6 : 7, paddingBottom: 6 }}
                keyboardShouldPersistTaps="handled">
                {filteredUnitTemplates.length === 0 ? (
                  <View style={styles.emptyFilterBox}>
                    <Text style={styles.boldWhiteTxt}>No units match active filters</Text>
                    <Text style={styles.subDescTxt}>
                      No unit templates matched your combined search, Role, and Echelon filters.
                    </Text>
                    <TacticalPillButton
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
                    const echTone = getEchelonBadgeTone(tpl.echelon);
                    return (
                      <Pressable
                        key={tpl.id}
                        testID={`cofm-unit-option-${tpl.id}`}
                        onPress={() => {
                          triggerHaptic('light');
                          const nextRow = createForceRow(tpl.id, 1, 100);
                          updateCofmState((prev) =>
                            addUnitSide === 'BLUE'
                              ? { ...prev, blueForces: [...prev.blueForces, nextRow] }
                              : { ...prev, redForces: [...prev.redForces, nextRow] },
                          );
                          setAddUnitSide(null);
                        }}
                        style={({ pressed }) => [
                          styles.pickerUnitCard,
                          isCompactMobile && styles.pickerUnitCardCompact,
                          pressed && { opacity: 0.86, borderColor: '#38bdf8' },
                        ]}>
                        <View style={styles.pickerUnitTopRow}>
                          <View style={styles.pickerUnitBadgeCluster}>
                            <TacticalBadge label={roleMeta.badgeLabel} tone={roleMeta.tone} />
                            <TacticalBadge label={tpl.echelon} tone={echTone} />
                          </View>
                          <Text style={styles.monoValTxt}>{`${rawFe.toFixed(2)} FE  +`}</Text>
                        </View>
                        <Text
                          style={[
                            styles.boldWhiteTxt,
                            isCompactMobile && { fontSize: 13.1, lineHeight: 17.2 },
                          ]}>
                          {tpl.name}
                        </Text>
                        <Text
                          style={[
                            styles.subDescTxt,
                            isCompactMobile && { fontSize: 11.5, lineHeight: 15.2 },
                          ]}
                          numberOfLines={isCompactMobile ? 2 : 3}>
                          {tpl.notes}
                        </Text>
                      </Pressable>
                    );
                  })
                )}
              </ScrollView>
            </View>
          </View>
        ) : null}
      </View>
    </Modal>
  );
}

// ============================================================================
// STEP 1 PANE — LIDAR ENGAGEMENT VECTOR & 5-LANE 2D SWATH
// ============================================================================

function Step1LidarVectorPane({
  state,
  evalRes,
  svgAvailWidth,
  onOpenLandmarkPicker,
  onPickOnLiveMap,
}: {
  state: CofmScenarioState;
  evalRes: CofmEvaluationResult;
  svgAvailWidth: number;
  onOpenLandmarkPicker: (slot: 'A' | 'B') => void;
  onPickOnLiveMap: () => void;
}) {
  const tr = evalRes.transect;

  return (
    <View style={{ gap: 12 }}>
      {/* 1. 13 VERIFIED FORT IRWIN TACTICAL VECTOR PRESETS */}
      <View style={styles.cardBox}>
        <View style={styles.rowBetween}>
          <Text style={styles.kicker}>
            1A. 13 VERIFIED FORT IRWIN TACTICAL ENGAGEMENT VECTOR PRESETS
          </Text>
          <TacticalPillButton
            label="Pick 2 Points [A→B] on Live Map →"
            ember
            onPress={onPickOnLiveMap}
          />
        </View>
        <View style={styles.wrapRow}>
          {COFM_VECTOR_PRESETS.map((p) => (
            <TacticalPillButton
              key={p.id}
              label={p.shortPill}
              active={state.selectedPresetId === p.id}
              ember={state.selectedPresetId === p.id}
              onPress={() => selectCofmVectorPreset(p.id)}
            />
          ))}
        </View>
        {state.selectedPresetId ? (
          <Text style={styles.bodyTxt}>
            {COFM_VECTOR_PRESETS.find((p) => p.id === state.selectedPresetId)?.tacticalSummary}
          </Text>
        ) : null}
      </View>

      {/* 2. CUSTOM LANDMARK ENDPOINTS [A] -> [B] & INFERRED FRONTAGE SWATH */}
      <View style={styles.cardBox}>
        <View style={styles.rowBetween}>
          <Text style={styles.kicker}>
            1B. ENGAGEMENT VECTOR ENDPOINTS & INFERRED ECHELON SWATH WIDTH
          </Text>
          <TacticalPillButton
            label="⇄ Swap [A ↔ B]"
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
        </View>

        <View style={styles.endpointGrid}>
          <Pressable style={styles.endpointCardBlue} onPress={() => onOpenLandmarkPicker('A')}>
            <Text style={styles.endpointTagBlue}>BLUE ORIGIN [A] (TAP TO CHANGE)</Text>
            <Text style={styles.boldWhiteTxt}>{tr.origin.label}</Text>
            <Text style={styles.subDescTxt}>{`${tr.origin.mgrs} · ${tr.elevOriginM} m`}</Text>
          </Pressable>

          <Pressable style={styles.endpointCardRed} onPress={() => onOpenLandmarkPicker('B')}>
            <Text style={styles.endpointTagRed}>RED OBJECTIVE [B] (TAP TO CHANGE)</Text>
            <Text style={styles.boldWhiteTxt}>{tr.objective.label}</Text>
            <Text style={styles.subDescTxt}>{`${tr.objective.mgrs} · ${tr.elevObjM} m`}</Text>
          </Pressable>
        </View>

        <View style={{ gap: 6 }}>
          <Text style={styles.secLabel}>
            {`2D LiDAR Swath Frontage Width: ${evalRes.frontageEchelonLabel} (5 Parallel Lanes × 32 Stations = 165 Samples)`}
          </Text>
          <View style={styles.wrapRow}>
            {(
              [
                [null, `Auto (${evalRes.inferredFrontageM}m)`],
                [350, 'Platoon (~350m)'],
                [900, 'Company (~900m)'],
                [2200, 'Battalion (~2,200m)'],
              ] as const
            ).map(([val, lbl]) => (
              <TacticalPillButton
                key={String(val)}
                label={lbl}
                active={state.frontageOverrideM === val}
                onPress={() => updateCofmState({ frontageOverrideM: val, liveMapTransect: null })}
              />
            ))}
          </View>
        </View>
      </View>

      {/* 3. INTERACTIVE SVG LIDAR CROSS-SECTION + NAMED TERRAIN GEO-JOIN PILLS */}
      <View style={styles.cardBox}>
        <Text style={styles.kicker}>
          1C. BARE-EARTH LiDAR ELEVATION PROFILE, WEAPON STANDOFF ARCS & NAMED GEO-JOIN
        </Text>
        <CofmLidarCrossSectionSvg
          transect={tr}
          visCapKm={evalRes.visCapKm}
          actor={state.threatActor}
          availWidth={svgAvailWidth}
        />

        {/* Quantitative Metrics Grid */}
        <View style={styles.metricsGrid}>
          <MetricTile label="Range [A→B]" value={`${tr.distKm} km`} />
          <MetricTile
            label="High-Ground ΔZ"
            value={`${tr.deltaElevM >= 0 ? '+' : ''}${tr.deltaElevM} m`}
            accent={tr.deltaElevM >= 60 ? '#34d399' : tr.deltaElevM <= -60 ? '#f87171' : '#ffffff'}
          />
          <MetricTile label="Mean / P90 Slope" value={`${tr.meanSlopeDeg}° / ${tr.p90SlopeDeg}°`} />
          <MetricTile
            label=">18° Crag Terrain"
            value={`${tr.cragPct18}%`}
            accent={tr.cragPct18 >= 18 ? '#34d399' : '#ffffff'}
          />
          <MetricTile
            label="<4° Open Basin"
            value={`${tr.openBasinPct}%`}
            accent={tr.openBasinPct >= 45 && tr.distKm > 2.8 ? '#fbbf24' : '#ffffff'}
          />
          <MetricTile label="Incised Wadi / IV" value={`${tr.wadiMicroDefiladePct}%`} />
          <MetricTile label="5-Lane LOS Clear" value={`${tr.losClearPct}%`} />
          <MetricTile label="Swath Frontage" value={`${evalRes.activeFrontageM} m`} />
        </View>

        {/* Automatic Spatial Geo-Join Badges */}
        {evalRes.terrainAssociations.length > 0 ? (
          <View style={{ gap: 6 }}>
            <Text style={styles.secLabel}>
              DETECTED FORT IRWIN TERRAIN ASSOCIATIONS (AUTO GEO-JOIN)
            </Text>
            <View style={styles.wrapRow}>
              {evalRes.terrainAssociations.map((assoc) => (
                <TacticalBadge key={`${assoc.kind}_${assoc.id}`} label={assoc.badge} tone={assoc.tone} />
              ))}
            </View>
            {evalRes.terrainAssociations.map((assoc) => (
              <Text key={`det_${assoc.kind}_${assoc.id}`} style={styles.subDescTxt}>
                {`• ${assoc.detail}`}
              </Text>
            ))}
          </View>
        ) : null}
      </View>
    </View>
  );
}

// ============================================================================
// STEP 2 PANE — MOJAVE ENVIRONMENT, RAND RECON, ISV STATE, CALL TRIAD & BI-DIR EW
// ============================================================================

function Step2EnvironmentPane({
  state,
  evalRes,
}: {
  state: CofmScenarioState;
  evalRes: CofmEvaluationResult;
}) {
  const { env } = state;

  return (
    <View style={{ gap: 12 }}>
      {/* QUICK MOJAVE ROTATION PRESETS */}
      <View style={styles.cardBox}>
        <Text style={styles.kicker}>2A. 1-TAP NTC FORT IRWIN ENVIRONMENTAL PRESETS</Text>
        <View style={styles.wrapRow}>
          <TacticalPillButton
            label="NTC Aug–Sep (106°F · >6,500ft DA) [Default]"
            active={env.weather === 'AUG_SEP_HEAT_DA' && env.illumination === 'DAY_CLEAR'}
            ember={env.weather === 'AUG_SEP_HEAT_DA' && env.illumination === 'DAY_CLEAR'}
            onPress={() =>
              updateCofmEnv({ illumination: 'DAY_CLEAR', weather: 'AUG_SEP_HEAT_DA' })
            }
          />
          <TacticalPillButton
            label="BMNT Dawn Thermal Crossover"
            active={env.illumination === 'THERMAL_CROSSOVER'}
            onPress={() =>
              updateCofmEnv({ illumination: 'THERMAL_CROSSOVER', weather: 'CLEAR_MILD' })
            }
          />
          <TacticalPillButton
            label="Mojave Brownout Dust (<1.5 km)"
            active={env.weather === 'BLOWING_DUST'}
            onPress={() => updateCofmEnv({ weather: 'BLOWING_DUST' })}
          />
          <TacticalPillButton
            label="Night Zero-Illum Dismount Ambush"
            active={env.illumination === 'NIGHT_ZERO_ILLUM'}
            onPress={() =>
              updateCofmEnv({
                illumination: 'NIGHT_ZERO_ILLUM',
                weather: 'CLEAR_MILD',
                isvPosture: 'DISMOUNTED_CRAG_DEFILADE',
              })
            }
          />
        </View>
      </View>

      {/* MISSION & FM 6-0 THRESHOLD */}
      <View style={styles.cardBox}>
        <Text style={styles.kicker}>2B. TACTICAL MISSION & FM 6-0 TABLE 9-2 FORCE RATIO THRESHOLD</Text>
        <View style={styles.wrapRow}>
          {COFM_MISSION_OPTIONS.map((m) => (
            <TacticalPillButton
              key={m.id}
              label={m.label.replace(/\s*:\s*/g, ':')}
              active={env.mission === m.id}
              ember={env.mission === m.id}
              onPress={() => updateCofmEnv({ mission: m.id })}
            />
          ))}
        </View>
      </View>

      {/* ILLUMINATION & MOJAVE WEATHER */}
      <View style={styles.cardBox}>
        <Text style={styles.kicker}>2C. MOJAVE ILLUMINATION & DENSITY ALTITUDE / DUST</Text>
        <Text style={styles.secLabel}>Illumination & Thermal Contrast</Text>
        <View style={styles.wrapRow}>
          {COFM_ILLUM_OPTIONS.map((il) => (
            <TacticalPillButton
              key={il.id}
              label={il.shortLabel}
              active={env.illumination === il.id}
              onPress={() => updateCofmEnv({ illumination: il.id })}
            />
          ))}
        </View>
        <Text style={styles.subDescTxt}>
          {COFM_ILLUM_OPTIONS.find((i) => i.id === env.illumination)?.detail}
        </Text>

        <Text style={styles.secLabel}>Mojave Desert Weather, Wind & Visibility</Text>
        <View style={styles.wrapRow}>
          {COFM_WEATHER_OPTIONS.map((w) => (
            <TacticalPillButton
              key={w.id}
              label={w.shortLabel}
              active={env.weather === w.id}
              ember={env.weather === w.id && w.id === 'BLOWING_DUST'}
              onPress={() => updateCofmEnv({ weather: w.id })}
            />
          ))}
        </View>
        <Text style={styles.subDescTxt}>
          {COFM_WEATHER_OPTIONS.find((w) => w.id === env.weather)?.detail}
        </Text>
      </View>

      {/* RAND ARROYO CENTER NTC RECON ("SEEING FIRST") & 81ST ISV SURVIVABILITY */}
      <View style={styles.cardBox}>
        <Text style={styles.kicker}>
          2D. RAND ARROYO CENTER NTC RECONNAISSANCE (&quot;SEEING FIRST&quot;) & 81ST ISV POSTURE
        </Text>
        <View style={styles.wrapRow}>
          {COFM_RECON_OPTIONS.map((rc) => (
            <TacticalPillButton
              key={rc.id}
              label={rc.shortLabel}
              active={env.reconState === rc.id}
              onPress={() => updateCofmEnv({ reconState: rc.id })}
            />
          ))}
        </View>
        <Text style={styles.subDescTxt}>
          {COFM_RECON_OPTIONS.find((r) => r.id === env.reconState)?.citation}
        </Text>

        <Text style={styles.secLabel}>81st MBCT Unarmored ISV Survivability Posture</Text>
        <View style={styles.wrapRow}>
          <TacticalPillButton
            label="Dismounted in Crag · ISVs Hidden 400m Rear"
            active={env.isvPosture === 'DISMOUNTED_CRAG_DEFILADE'}
            ember={env.isvPosture === 'DISMOUNTED_CRAG_DEFILADE'}
            onPress={() => updateCofmEnv({ isvPosture: 'DISMOUNTED_CRAG_DEFILADE' })}
          />
          <TacticalPillButton
            label="Mounted / Moving on ISVs (Exposed!)"
            active={env.isvPosture === 'MOUNTED_EXPOSED_ISV'}
            onPress={() => updateCofmEnv({ isvPosture: 'MOUNTED_EXPOSED_ISV' })}
          />
        </View>
        <Text style={styles.subDescTxt}>{evalRes.isvSurvivabilityNote}</Text>
      </View>

      {/* CALL NTC COMBINED-ARMS OBSTACLE SYNCHRONIZATION TRIAD */}
      <View style={styles.cardBox}>
        <Text style={styles.kicker}>
          2E. CALL NTC COMBINED-ARMS SYNCHRONIZATION TRIAD (OBSTACLES + OVERWATCH + TRP FIRES)
        </Text>
        <View style={styles.wrapRow}>
          {(
            [
              ['NONE', 'None (1.00×)'],
              ['WIRE_DISRUPT', 'Tactical Wire / Disrupt (≤1.25×)'],
              ['FASCAM_4HR', '155mm FASCAM · 4-Hr Short (≤1.55×)'],
              ['MINE_FASCAM_48HR', 'Mine / FASCAM · 48-Hr Fixing Belt (≤1.55×)'],
            ] as [CofmObstacleId, string][]
          ).map(([oid, olbl]) => (
            <TacticalPillButton
              key={oid}
              label={olbl}
              active={env.obstacles === oid}
              onPress={() => updateCofmEnv({ obstacles: oid })}
            />
          ))}
        </View>

        {env.obstacles !== 'NONE' ? (
          <View style={styles.wrapRow}>
            <TacticalPillButton
              label={
                env.obstacleDirectFireOverwatch
                  ? '✓ Direct-Fire Overwatch ON'
                  : '✕ No Direct Overwatch (1.05× Speed-Bump!)'
              }
              active={env.obstacleDirectFireOverwatch}
              onPress={() =>
                updateCofmEnv({
                  obstacleDirectFireOverwatch: !env.obstacleDirectFireOverwatch,
                })
              }
            />
            <TacticalPillButton
              label={
                env.obstaclePreRegIndirectTrp
                  ? '✓ Pre-Registered TRP Indirect Fires ON'
                  : '✕ No Pre-Reg TRP Fires (Partial Triad)'
              }
              active={env.obstaclePreRegIndirectTrp}
              onPress={() =>
                updateCofmEnv({
                  obstaclePreRegIndirectTrp: !env.obstaclePreRegIndirectTrp,
                })
              }
            />
          </View>
        ) : null}
        <Text style={styles.subDescTxt}>{evalRes.obstacleTriadNote}</Text>
      </View>

      {/* BI-DIRECTIONAL EW JAMMING & SPECTRUM */}
      <View style={styles.cardBox}>
        <Text style={styles.kicker}>
          2F. BI-DIRECTIONAL ELECTROMAGNETIC SPECTRUM & C2 JAMMING (IDEMPOTENT WITH ORGANIC EW)
        </Text>
        <View style={styles.wrapRow}>
          <TacticalPillButton
            label={
              evalRes.effectiveRedJamming
                ? `✓ Red Jamming (${state.threatActor === 'OLVANA' ? '18km CSZ-181' : '14km R-330Zh'} · UAS/LUS ×0.50)`
                : `Red Jamming Blue (${state.threatActor === 'OLVANA' ? 'CSZ-181 INEW' : 'R-330Zh EW'})`
            }
            active={Boolean(evalRes.effectiveRedJamming)}
            onPress={() => updateCofmEnv({ redJammingBlue: !env.redJammingBlue })}
          />
          <TacticalPillButton
            label={
              evalRes.effectiveBlueJamming
                ? '✓ Blue MFRC / TLS-BCT Jamming (Red Fires ×0.66 · UAS ×0.52)'
                : 'Blue MFRC / TLS-BCT Jamming Red'
            }
            active={Boolean(evalRes.effectiveBlueJamming)}
            ember={Boolean(evalRes.effectiveBlueJamming)}
            onPress={() => updateCofmEnv({ blueJammingRed: !env.blueJammingRed })}
          />
          <TacticalPillButton
            label={
              env.redIcpKineticKilled
                ? `✓ Red ICP/INEW Destroyed (${state.threatActor === 'OLVANA' ? '0.62×–0.80× OPAA' : '0.76×–0.88× DGF'})`
                : 'Kinetic Strike: Kill Red ICP / INEW Node'
            }
            active={env.redIcpKineticKilled}
            onPress={() => updateCofmEnv({ redIcpKineticKilled: !env.redIcpKineticKilled })}
          />
        </View>
        {evalRes.counterfireExposureWarning ? (
          <View style={styles.warnCallout}>
            <Text style={styles.warnCalloutTxt}>{evalRes.counterfireExposureWarning}</Text>
          </View>
        ) : null}
      </View>
    </View>
  );
}

// ============================================================================
// STEP 3 PANE — MULTI-ECHELON BOTTOM-UP WEI/WUV COMPOSER & ATTRITION CONTROLS
// ============================================================================

function Step3ForceComposerPane({
  state,
  evalRes,
  onOpenAddModal,
  onToast,
}: {
  state: CofmScenarioState;
  evalRes: CofmEvaluationResult;
  onOpenAddModal: (side: 'BLUE' | 'RED') => void;
  onToast: (msg: string) => void;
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
    triggerHaptic('light');
    updateCofmState((prev) => {
      const key = side === 'BLUE' ? 'blueForces' : 'redForces';
      return {
        ...prev,
        [key]: prev[key].filter((r) => r.rowId !== rowId),
      };
    });
  };

  return (
    <View style={{ gap: 14 }}>
      {/* BLUE 81ST MBCT (ISV) COMPOSER */}
      <View style={[styles.cardBox, { borderColor: 'rgba(56, 189, 248, 0.45)' }]}>
        <View style={styles.rowBetween}>
          <View style={{ flex: 1, gap: 2 }}>
            <Text style={styles.kicker}>
              {`3A. BLUE FORCE ARRAY — 81ST MBCT (ISV) (${evalRes.blueStartFe.toFixed(2)} Start FE → ${evalRes.blueFinalFe.toFixed(2)} Adj FE)`}
            </Text>
            <Text style={styles.subDescTxt}>
              Stack 1-303 CAV Sqdn, 1-161 / 3-161 / 1-204 IN Bns & Cos, MPCs, MFRC, 2-146 FA, Sappers, AWT & Div Slices
            </Text>
          </View>
          <TacticalPillButton
            label="+ Add Blue Unit / Slice"
            ember
            onPress={() => onOpenAddModal('BLUE')}
          />
        </View>

        {/* 1-Tap Blue Task-Org Presets */}
        <View style={styles.wrapRow}>
          {BLUE_TASK_ORG_PRESETS.map((pr) => (
            <TacticalPillButton
              key={pr.id}
              label={pr.label}
              onPress={() => {
                triggerHaptic('selection');
                updateCofmState({ blueForces: pr.buildRows() });
              }}
            />
          ))}
        </View>

        {/* Blue Unit Rows */}
        <View style={{ gap: 9 }}>
          {state.blueForces.map((row) => (
            <ForceUnitRowCard
              key={row.rowId}
              row={row}
              side="BLUE"
              onPatch={(fn) => updateRow('BLUE', row.rowId, fn)}
              onRemove={() => removeRow('BLUE', row.rowId)}
            />
          ))}
        </View>
      </View>

      {/* RED OLVANA OPAA / DONOVIA DGF COMPOSER */}
      <View style={[styles.cardBox, { borderColor: 'rgba(248, 113, 113, 0.45)' }]}>
        <View style={styles.rowBetween}>
          <View style={{ flex: 1, gap: 2 }}>
            <Text style={[styles.kicker, { color: '#fca5a5' }]}>
              {`3B. RED FORCE ARRAY — ${state.threatActor === 'OLVANA' ? 'OLVANA · OPAA (ATP 7-100.3)' : 'DONOVIA · DGF (TC 7-100.2)'} (${evalRes.redStartFe.toFixed(2)} Start FE → ${evalRes.redFinalFe.toFixed(2)} Adj FE)`}
            </Text>
            <Text style={styles.subDescTxt}>
              {state.threatActor === 'OLVANA'
                ? 'Stack Div/CAB Recon & Mast-GSR, 62-1/2/3 CABs, PCL-181 / PHL-11, WZ-10/19, Swarms, Breach & INEW'
                : 'Stack 2nd/BTG Recon & GSR, 211th/111th MRBs, 214th Tank, 2S19M1 / BM-27, Ka-52, Lancet, Breach & EW'}
            </Text>
          </View>
          <TacticalPillButton
            label={`+ Add Red ${state.threatActor} Unit`}
            ember
            onPress={() => onOpenAddModal('RED')}
          />
        </View>

        <View style={styles.wrapRow}>
          {redPresets.map((pr) => (
            <TacticalPillButton
              key={pr.id}
              label={pr.label}
              onPress={() => {
                triggerHaptic('selection');
                updateCofmState({ redForces: pr.buildRows() });
              }}
            />
          ))}
        </View>

        <View style={{ gap: 9 }}>
          {state.redForces.map((row) => (
            <ForceUnitRowCard
              key={row.rowId}
              row={row}
              side="RED"
              onPatch={(fn) => updateRow('RED', row.rowId, fn)}
              onRemove={() => removeRow('RED', row.rowId)}
            />
          ))}
        </View>
      </View>

      {/* TURN ATTRITION OVERRIDE & CLASS V LOGPAC RESUPPLY */}
      <View style={styles.cardBox}>
        <View style={styles.rowBetween}>
          <Text style={styles.kicker}>3C. TURN ATTRITION OVERRIDE & CLASS V LOGPAC RESUPPLY</Text>
          <View style={styles.wrapRow}>
            <TacticalPillButton
              label="+Tailgate Resupply (75% UBL)"
              onPress={() => {
                resupplyBlueClassV(75);
                onToast('Applied ISV tailgate Class V resupply (restored depleted stocks to ≥75% UBL).');
              }}
            />
            <TacticalPillButton
              label="+Full LOGPAC (100% UBL)"
              onPress={() => {
                resupplyBlueClassV(100);
                onToast('Restored all Blue Class V ammunition categories to 100% UBL.');
              }}
            />
          </View>
        </View>

        <View style={styles.endpointGrid}>
          <View style={styles.subControlBox}>
            <View style={styles.rowBetween}>
              <Text style={styles.secLabel}>
                {`Blue Turn Loss: ${state.blueCustomLossOverridePct !== null ? `${state.blueCustomLossOverridePct}% (Override)` : `${evalRes.blueLossPct}% (Auto Lanchester)`}`}
              </Text>
              {state.blueCustomLossOverridePct !== null ? (
                <TacticalPillButton
                  label="Auto"
                  onPress={() => updateCofmState({ blueCustomLossOverridePct: null })}
                />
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
              <Text style={styles.secLabel}>
                {`Red Turn Loss: ${state.redCustomLossOverridePct !== null ? `${state.redCustomLossOverridePct}% (Override)` : `${evalRes.redLossPct}% (Auto Lanchester)`}`}
              </Text>
              {state.redCustomLossOverridePct !== null ? (
                <TacticalPillButton
                  label="Auto"
                  onPress={() => updateCofmState({ redCustomLossOverridePct: null })}
                />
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
      </View>
    </View>
  );
}

function ForceUnitRowCard({
  row,
  side,
  onPatch,
  onRemove,
}: {
  row: CofmForceRow;
  side: 'BLUE' | 'RED';
  onPatch: (fn: (r: CofmForceRow) => CofmForceRow) => void;
  onRemove: () => void;
}) {
  const tpl = ALL_COFM_TEMPLATES[row.templateId];
  if (!tpl) return null;

  const authFe =
    (tpl.subElements.reduce((s, e) => s + e.authQty * row.count * e.wuvPerItem, 0)) / 100;
  const curFe =
    tpl.subElements.reduce((s, e) => s + getEffectiveSubElementQty(row, e) * e.wuvPerItem, 0) /
    100;

  return (
    <View
      style={[
        styles.unitRowCard,
        side === 'BLUE' ? styles.unitRowBlue : styles.unitRowRed,
      ]}>
      <View style={styles.rowBetween}>
        <View style={{ flex: 1, minWidth: 180, gap: 2 }}>
          <View style={styles.badgeRowWrap}>
            <TacticalBadge
              label={getCofmRoleMeta(tpl.roleCategory).badgeLabel}
              tone={getCofmRoleMeta(tpl.roleCategory).tone}
            />
            <TacticalBadge
              label={tpl.echelon}
              tone={getEchelonBadgeTone(tpl.echelon)}
            />
            <Text style={styles.monoValTxt}>{`${curFe.toFixed(2)} / ${authFe.toFixed(2)} FE`}</Text>
          </View>
          <Text style={styles.boldWhiteTxt}>{row.customTitle || tpl.name}</Text>
        </View>

        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 5 }}>
          <TacticalPillButton
            label="−"
            onPress={() =>
              onPatch((r) => ({ ...r, count: Math.max(1, r.count - 1), subElementOverrides: undefined }))
            }
          />
          <Text style={styles.countBadgeTxt}>{`${row.count}×`}</Text>
          <TacticalPillButton
            label="+"
            onPress={() =>
              onPatch((r) => ({ ...r, count: Math.min(6, r.count + 1), subElementOverrides: undefined }))
            }
          />
          <TacticalPillButton
            label={row.expanded ? '▴ Hide' : '▾ Weapons'}
            active={Boolean(row.expanded)}
            onPress={() => onPatch((r) => ({ ...r, expanded: !r.expanded }))}
          />
          <TacticalPillButton label="✕" onPress={onRemove} />
        </View>
      </View>

      {/* INDEPENDENT STARTING STRENGTH / ATTRITION % SLIDER */}
      <View style={{ gap: 4 }}>
        <View style={styles.rowBetween}>
          <Text style={styles.subDescTxt}>
            {`Starting Strength / BDA Slant: ${row.strengthPct}%${row.subElementOverrides ? ' (Custom Weapon Counts)' : ''}`}
          </Text>
          <View style={{ flexDirection: 'row', gap: 4 }}>
            {[100, 85, 70, 50].map((pct) => (
              <Pressable
                key={pct}
                onPress={() =>
                  onPatch((r) => ({ ...r, strengthPct: pct, subElementOverrides: undefined }))
                }
                style={[
                  styles.miniPctChip,
                  row.strengthPct === pct && !row.subElementOverrides && styles.miniPctChipActive,
                ]}>
                <Text style={styles.miniPctChipTxt}>{`${pct}%`}</Text>
              </Pressable>
            ))}
          </View>
        </View>
        <CrossPlatformPercentSlider
          value={row.strengthPct}
          min={10}
          max={100}
          accentColor={side === 'BLUE' ? '#38bdf8' : '#ef4444'}
          testId={`slider-strength-${row.rowId}`}
          onChange={(nextPct) =>
            onPatch((r) => ({ ...r, strengthPct: nextPct, subElementOverrides: undefined }))
          }
        />
      </View>

      {/* EXPANDABLE EXACT SURVIVING SUB-ELEMENTS (SQUADS, ISVs, JAVELINS, TUBES, MBTs) */}
      {row.expanded ? (
        <View style={styles.subElemGrid}>
          {tpl.subElements.map((se) => {
            const curQty = getEffectiveSubElementQty(row, se);
            const authTotal = se.authQty * row.count;
            return (
              <View key={se.id} style={styles.subElemRow}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.subElemLabel}>{se.label}</Text>
                  <Text style={styles.subDescTxt}>
                    {`Auth ${authTotal} · WUV ${se.wuvPerItem.toFixed(2)}/ea · Max ${se.maxRangeKm} km`}
                  </Text>
                </View>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                  <TacticalPillButton
                    label="−"
                    onPress={() =>
                      onPatch((r) => ({
                        ...r,
                        subElementOverrides: {
                          ...(r.subElementOverrides || {}),
                          [se.id]: Math.max(0, curQty - 1),
                        },
                      }))
                    }
                  />
                  <Text style={styles.countBadgeTxt}>{`${curQty}/${authTotal}`}</Text>
                  <TacticalPillButton
                    label="+"
                    onPress={() =>
                      onPatch((r) => ({
                        ...r,
                        subElementOverrides: {
                          ...(r.subElementOverrides || {}),
                          [se.id]: Math.min(authTotal * 2, curQty + 1),
                        },
                      }))
                    }
                  />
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
// STEP 4 PANE — "GLASS-BOX" S3 WATERFALL, BATTLE DURATION, CLASS V LEDGER & SAVE
// ============================================================================

function Step4GlassBoxPane({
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
  const verdictTone: BadgeTone =
    evalRes.verdict === 'FAVORABLE'
      ? 'emerald'
      : evalRes.verdict === 'MARGINAL RISK'
        ? 'amber'
        : 'crimson';

  return (
    <View style={{ gap: 12 }}>
      {/* 1. EXECUTIVE VERDICT, BATTLE DURATION & SAVE ASSESSMENT HEADER */}
      <View style={styles.cardBox}>
        <View style={styles.rowBetween}>
          <View style={styles.badgeRowWrap}>
            <TacticalBadge label={`VERDICT · ${evalRes.verdict}`} tone={verdictTone} />
            <TacticalBadge label={`EST DURATION · ${evalRes.durationRangeLabel}`} tone="amber" />
            <TacticalBadge
              label={`CLASS V · ${evalRes.overallClassVStatus}`}
              tone={
                evalRes.overallClassVStatus === 'GREEN'
                  ? 'emerald'
                  : evalRes.overallClassVStatus === 'AMBER'
                    ? 'amber'
                    : 'crimson'
              }
            />
            {evalRes.reloadCliffMin !== null ? (
              <TacticalBadge
                label={`Reload Cliff @ Min ${evalRes.reloadCliffMin}`}
                tone="crimson"
              />
            ) : null}
          </View>
          <TacticalPillButton
            label="Reset Turn 1"
            onPress={() => {
              resetCofmToTurnOne();
              onToast('Reset COFM Calculator to Turn 1 baseline.');
            }}
          />
        </View>

        <Text style={styles.bigRatioTxt}>{`Adjusted Ratio: ${evalRes.ratioDisplay}`}</Text>
        <Text style={styles.boldWhiteTxt}>
          {`FM 6-0 Table 9-2 Required Ratio: ${evalRes.requiredDisplay} · Blue ${evalRes.blueFinalFe.toFixed(2)} FE vs Red ${evalRes.redFinalFe.toFixed(2)} FE`}
        </Text>
        <Text style={styles.bodyTxt}>{evalRes.verdictDetail}</Text>

        {/* Estimated Battle Duration & Reserve Time-to-Reinforce Check */}
        <View style={styles.durationCallout}>
          <Text style={styles.kicker}>
            {`ESTIMATED ENGAGEMENT DURATION: ${evalRes.durationRangeLabel.toUpperCase()}`}
          </Text>
          <Text style={styles.bodyTxt}>{evalRes.durationReinforceNote}</Text>
        </View>

        {/* Save Assessment Title & Action Row */}
        <View style={styles.saveBarRow}>
          <TextInput
            value={state.assessmentTitle}
            onChangeText={(txt) => updateCofmState({ assessmentTitle: txt })}
            placeholder="Engagement / Turn Title (e.g., Turn 1 · Brown Pass)"
            placeholderTextColor="#94a3b8"
            style={[styles.textInp, { flex: 1 }]}
          />
          <TacticalPillButton
            label="Save Assessment ★"
            ember
            onPress={() => {
              const saved = saveCurrentCofmAssessment();
              triggerHaptic('success');
              onToast(`Saved "${saved.title}" to offline Saved Log.`);
            }}
          />
          <TacticalPillButton
            label="Copy S3 MDMP Readout ⎘"
            onPress={() => {
              copyTextCrossPlatform(evalRes.s3MdmpReadout);
              triggerHaptic('success');
              onToast('Copied formatted S3 MDMP Step 4 Wargame Readout to clipboard.');
            }}
          />
        </View>
      </View>

      {/* 2. GLASS-BOX 6-STAGE MULTIPLIER WATERFALL SVG + EQUATION */}
      <View style={styles.cardBox}>
        <Text style={styles.kicker}>4A. GLASS-BOX 6-STAGE MULTIPLIER WATERFALL & EXPLICIT EQUATION</Text>
        <CofmWaterfallSvg evalRes={evalRes} availWidth={svgAvailWidth} />

        {evalRes.terrainAssociations.length > 0 ? (
          <View style={styles.wrapRow}>
            {evalRes.terrainAssociations.map((a) => (
              <TacticalBadge key={`wf_${a.kind}_${a.id}`} label={a.badge} tone={a.tone} />
            ))}
          </View>
        ) : null}

        <View style={styles.equationBox}>
          <Text style={styles.equationTxt}>{evalRes.equationText}</Text>
        </View>

        {evalRes.waterfall.slice(2, 5).map((st) => (
          <Text key={`exp_${st.stepNum}`} style={styles.subDescTxt}>
            {`• ${st.title}: ${st.explanation}`}
          </Text>
        ))}
      </View>

      {/* 3. TWO HIGH-VALUE 81ST MBCT BLIND-SPOT AUDITS (STANDOFF/KILL-BUDGET & CALL TRIAD/COUNTERFIRE) */}
      <View style={styles.endpointGrid}>
        <View style={[styles.cardBox, { flex: 1, minWidth: 260 }]}>
          <View style={styles.rowBetween}>
            <Text style={styles.kicker}>4B. ANTI-ARMOR STANDOFF & KILL-BUDGET</Text>
            <View style={styles.badgeRowWrap}>
              <TacticalBadge
                label={evalRes.killBudgetStatus}
                tone={
                  evalRes.killBudgetStatus === 'GREEN'
                    ? 'emerald'
                    : evalRes.killBudgetStatus === 'AMBER'
                      ? 'amber'
                      : 'crimson'
                }
              />
              {evalRes.reloadCliffMin !== null ? (
                <TacticalBadge
                  label={`Reload Cliff @ Min ${evalRes.reloadCliffMin}`}
                  tone="crimson"
                />
              ) : null}
            </View>
          </View>
          <Text style={styles.boldWhiteTxt}>{evalRes.killBudgetHeadline}</Text>
          <Text style={styles.bodyTxt}>{evalRes.killBudgetDetail}</Text>
        </View>

        <View style={[styles.cardBox, { flex: 1, minWidth: 260 }]}>
          <Text style={styles.kicker}>4C. ISV POSTURE, CALL TRIAD & COUNTERFIRE</Text>
          <Text style={styles.bodyTxt}>{`• ISV Posture: ${evalRes.isvSurvivabilityNote}`}</Text>
          <Text style={styles.bodyTxt}>{`• Obstacle Triad: ${evalRes.obstacleTriadNote}`}</Text>
          {evalRes.counterfireExposureWarning ? (
            <View style={styles.warnCallout}>
              <Text style={styles.warnCalloutTxt}>{evalRes.counterfireExposureWarning}</Text>
            </View>
          ) : null}
        </View>
      </View>

      {/* 4. EXPLICIT CLASS V AMMUNITION EXPENDITURE LEDGER (#598) */}
      <View style={styles.cardBox}>
        <View style={styles.rowBetween}>
          <Text style={styles.kicker}>
            {`4D. CLASS V AMMUNITION EXPENDITURE LEDGER (1-MIN ODE ACROSS ${evalRes.estimatedDurationMin}-MIN FIGHT)`}
          </Text>
          <View style={styles.badgeRowWrap}>
            {evalRes.reloadCliffMin !== null ? (
              <TacticalBadge
                label={`Reload Cliff @ Min ${evalRes.reloadCliffMin}`}
                tone="crimson"
              />
            ) : null}
            <TacticalBadge
              label={`OVERALL CLASS V · ${evalRes.overallClassVStatus}`}
              tone={
                evalRes.overallClassVStatus === 'GREEN'
                  ? 'emerald'
                  : evalRes.overallClassVStatus === 'AMBER'
                    ? 'amber'
                    : 'crimson'
              }
            />
          </View>
        </View>

        <View style={{ gap: 8 }}>
          {evalRes.ammoLedger.map((am) => {
            const barColor =
              am.status === 'GREEN'
                ? '#22c55e'
                : am.status === 'AMBER'
                  ? '#f59e0b'
                  : '#ef4444';
            return (
              <View key={am.id} style={styles.ammoRow}>
                <View style={styles.rowBetween}>
                  <Text style={[styles.boldWhiteTxt, { flex: 1, minWidth: 160 }]}>{am.label}</Text>
                  <TacticalBadge
                    label={`${am.status} · ${am.remainingUblPct}% UBL`}
                    tone={
                      am.status === 'GREEN'
                        ? 'emerald'
                        : am.status === 'AMBER'
                          ? 'amber'
                          : 'crimson'
                    }
                  />
                </View>
                <Text style={styles.monoValTxt}>
                  {am.isPercentageOnly
                    ? `Start ${am.startAvailable}% → Burn -${am.burnedThisTurn}% → Rem ${am.remainingAfterTurn}% UBL`
                    : `Start ${am.startAvailable} → Burn -${am.burnedThisTurn} → Rem ${am.remainingAfterTurn} ${am.unitLabel} (${am.remainingUblPct}% UBL)`}
                </Text>
                <View style={styles.progressTrack}>
                  <View
                    style={[
                      styles.progressFill,
                      { width: `${Math.max(3, Math.min(100, am.remainingUblPct))}%`, backgroundColor: barColor },
                    ]}
                  />
                </View>
              </View>
            );
          })}
        </View>
      </View>

      {/* 5. 4-DOMAIN COMBAT POWER BREAKDOWN BARS */}
      <View style={styles.cardBox}>
        <Text style={styles.kicker}>4E. 4-DOMAIN ADJUSTED COMBAT POWER BREAKDOWN</Text>
        <View style={{ gap: 9 }}>
          {evalRes.domains.map((d) => {
            const domMax = Math.max(0.15, d.blueAdjFe, d.redAdjFe);
            return (
              <View key={d.domain} style={{ gap: 4 }}>
                <View style={styles.rowBetween}>
                  <Text style={styles.boldWhiteTxt}>{d.label}</Text>
                  <Text style={styles.monoValTxt}>
                    {`Blue ${d.blueAdjFe.toFixed(2)} FE (${d.blueSharePct}%) · Red ${d.redAdjFe.toFixed(2)} FE (${d.redSharePct}%)`}
                  </Text>
                </View>
                <View style={{ gap: 3 }}>
                  <View style={styles.progressTrack}>
                    <View
                      style={[
                        styles.progressFill,
                        { width: `${Math.min(100, (d.blueAdjFe / domMax) * 100)}%`, backgroundColor: '#38bdf8' },
                      ]}
                    />
                  </View>
                  <View style={styles.progressTrack}>
                    <View
                      style={[
                        styles.progressFill,
                        { width: `${Math.min(100, (d.redAdjFe / domMax) * 100)}%`, backgroundColor: '#ef4444' },
                      ]}
                    />
                  </View>
                </View>
              </View>
            );
          })}
        </View>
      </View>

      {/* 6. PROJECTED TURN LOSSES, CULMINATION GATE & MULTI-TURN CARRYOVER */}
      <View style={styles.cardBox}>
        <Text style={styles.kicker}>
          {`4F. DUPUY / LANCHESTER TURN ${state.turnNumber} LOSSES, CULMINATION GATE & NEXT PHASE`}
        </Text>
        <View style={styles.endpointGrid}>
          <View style={styles.endpointCardBlue}>
            <View style={styles.rowBetween}>
              <Text style={styles.endpointTagBlue}>BLUE 81ST END-OF-TURN</Text>
              <TacticalBadge
                label={`${evalRes.blueCulmination} · ${evalRes.blueEndStrengthPct}%`}
                tone={
                  evalRes.blueCulmination === 'GREEN'
                    ? 'emerald'
                    : evalRes.blueCulmination === 'AMBER'
                      ? 'amber'
                      : 'crimson'
                }
              />
            </View>
            <Text style={styles.boldWhiteTxt}>
              {`-${evalRes.blueLossPct}% Engagement Loss → ${evalRes.blueEndStrengthPct}% Surviving`}
            </Text>
          </View>

          <View style={styles.endpointCardRed}>
            <View style={styles.rowBetween}>
              <Text style={styles.endpointTagRed}>{`RED ${state.threatActor} END-OF-TURN`}</Text>
              <TacticalBadge
                label={`${evalRes.redCulmination} · ${evalRes.redEndStrengthPct}%`}
                tone={
                  evalRes.redCulmination === 'GREEN'
                    ? 'emerald'
                    : evalRes.redCulmination === 'AMBER'
                      ? 'amber'
                      : 'crimson'
                }
              />
            </View>
            <Text style={styles.boldWhiteTxt}>
              {`-${evalRes.redLossPct}% Engagement Loss → ${evalRes.redEndStrengthPct}% Surviving`}
            </Text>
          </View>
        </View>

        <View style={styles.wrapRow}>
          <TacticalPillButton
            label={
              isCompactMobile
                ? `Apply Turn ${state.turnNumber} Attrition & Burn → Turn ${state.turnNumber + 1}`
                : `Apply Turn ${state.turnNumber} Attrition & Class V Burn → Step to Turn ${state.turnNumber + 1}`
            }
            ember
            style={{ flex: 1 }}
            onPress={() => {
              const prevTurn = state.turnNumber;
              applyTurnAttritionAndAdvance();
              triggerHaptic('success');
              onToast(
                `Applied Turn ${prevTurn} losses & Class V ammo expenditure — advanced surviving forces to Turn ${prevTurn + 1}.`,
              );
            }}
          />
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
  onToast,
}: {
  savedLog: ReturnType<typeof useCofmStore>['savedLog'];
  onToast: (msg: string) => void;
}) {
  return (
    <View style={{ gap: 12 }}>
      <View style={styles.cardBox}>
        <View style={{ gap: 2 }}>
          <Text style={styles.kicker}>
            {`PERSISTENT OFFLINE MDMP WARGAME ARCHIVE (${savedLog.length} SAVED ASSESSMENTS)`}
          </Text>
          <Text style={styles.subDescTxt}>
            Saved turns persist offline in local browser / device storage across MDMP COA wargaming sessions.
          </Text>
        </View>
        <View style={styles.wrapRow}>
          <TacticalPillButton
            label="Save Current Turn ★"
            ember
            onPress={() => {
              const e = saveCurrentCofmAssessment();
              triggerHaptic('success');
              onToast(`Saved "${e.title}" to offline archive.`);
            }}
          />
          {savedLog.length > 0 ? (
            <>
              <TacticalPillButton
                label="Copy Full Log ⎘"
                onPress={() => {
                  copyTextCrossPlatform(exportFullChronologicalCofmLogText());
                  triggerHaptic('success');
                  onToast(`Copied all ${savedLog.length} chronological wargame turns to clipboard.`);
                }}
              />
              <TacticalPillButton
                label="Clear All"
                onPress={() => {
                  clearAllSavedCofmEntries();
                  onToast('Cleared saved COFM wargame archive.');
                }}
              />
            </>
          ) : null}
        </View>
      </View>

      {savedLog.length === 0 ? (
        <View style={styles.cardBox}>
          <Text style={styles.boldWhiteTxt}>No Saved Wargame Turns Yet</Text>
          <Text style={styles.bodyTxt}>
            Configure an engagement across Steps 1–3 and tap &quot;Save Assessment ★&quot; to record Turn 1, Turn 2, and alternate COAs side-by-side.
          </Text>
        </View>
      ) : (
        savedLog.map((entry) => (
          <View key={entry.id} style={styles.cardBox}>
            <View style={styles.rowBetween}>
              <View style={styles.badgeRowWrap}>
                <TacticalBadge label={`TURN ${entry.turnNumber} · ${entry.threatActor}`} tone="cyan" />
                <TacticalBadge
                  label={`${entry.verdict} · ${entry.ratioDisplay.replace(/\s*\(Blue\s*:\s*Red\)/i, '').replace(/\s+/g, '')}`}
                  tone={
                    entry.verdict === 'FAVORABLE'
                      ? 'emerald'
                      : entry.verdict === 'MARGINAL RISK'
                        ? 'amber'
                        : 'crimson'
                  }
                />
                <TacticalBadge label={entry.durationRangeLabel} tone="amber" />
                <TacticalBadge
                  label={`CLASS V ${entry.classVStatus}`}
                  tone={
                    entry.classVStatus === 'GREEN'
                      ? 'emerald'
                      : entry.classVStatus === 'AMBER'
                        ? 'amber'
                        : 'crimson'
                  }
                />
              </View>
              <Text style={styles.subDescTxt}>
                {entry.savedAtIso.replace('T', ' ').slice(0, 16) + 'Z'}
              </Text>
            </View>

            <Text style={styles.boldWhiteTxt}>{entry.title}</Text>
            <Text style={styles.bodyTxt}>{entry.vectorSummary}</Text>
            <Text style={styles.subDescTxt}>{entry.forceSummary}</Text>
            <Text style={styles.subDescTxt}>
              {`Blue ${entry.blueFinalFe.toFixed(2)} FE (End ${entry.blueEndStrengthPct}%) vs Red ${entry.redFinalFe.toFixed(2)} FE (End ${entry.redEndStrengthPct}%)`}
            </Text>

            <View style={styles.wrapRow}>
              <TacticalPillButton
                label="Load & Inspect in Calculator →"
                ember
                onPress={() => {
                  loadSavedCofmEntry(entry.id);
                  triggerHaptic('selection');
                  onToast(`Loaded "${entry.title}" into calculator.`);
                }}
              />
              <TacticalPillButton
                label="Copy Readout ⎘"
                onPress={() => {
                  copyTextCrossPlatform(entry.mdmpReadout);
                  onToast(`Copied "${entry.title}" MDMP readout.`);
                }}
              />
              <TacticalPillButton
                label="✕ Delete"
                onPress={() => deleteSavedCofmEntry(entry.id)}
              />
            </View>
          </View>
        ))
      )}
    </View>
  );
}

function getEchelonBadgeTone(echelon: CofmUnitTemplate['echelon']): BadgeTone {
  if (echelon === 'BATTALION') return 'amber';
  if (echelon === 'COMPANY') return 'purple';
  if (echelon === 'BATTERY') return 'amber';
  return 'neutral';
}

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
      <Svg width={16} height={16} viewBox="0 0 24 24" preserveAspectRatio="xMidYMid meet">
        <Circle cx={11} cy={11} r={7} stroke="#7dd3fc" strokeWidth={2.2} fill="none" />
        <Line x1={16.3} y1={16.3} x2={21} y2={21} stroke="#7dd3fc" strokeWidth={2.2} strokeLinecap="round" />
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

function CofmFilterChip({
  label,
  active,
  variant = 'role',
  compact = false,
  testId,
  onPress,
}: {
  label: string;
  active: boolean;
  variant?: 'role' | 'echelon';
  compact?: boolean;
  testId?: string;
  onPress: () => void;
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
        styles.filterChipBase,
        compact && styles.filterChipCompact,
        active
          ? variant === 'role'
            ? styles.filterChipActiveRole
            : styles.filterChipActiveEchelon
          : styles.filterChipIdle,
        pressed && { opacity: 0.85, transform: [{ scale: 0.98 }] },
      ]}>
      <Text
        style={[
          styles.filterChipTxt,
          active && styles.filterChipTxtActive,
        ]}
        numberOfLines={1}>
        {label}
      </Text>
    </Pressable>
  );
}

function MetricTile({
  label,
  value,
  accent = '#ffffff',
}: {
  label: string;
  value: string;
  accent?: string;
}) {
  return (
    <View style={styles.metricTile}>
      <Text style={styles.metricLbl}>{label}</Text>
      <Text style={[styles.metricVal, { color: accent }]}>{value}</Text>
    </View>
  );
}

// ============================================================================
// STYLES — ALL FONT SIZES STRICTLY >= 11.5pt / 11.5px (double-check-qa)
// ============================================================================

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    width: '100%',
    height: '100%',
    backgroundColor: 'rgba(10, 9, 8, 0.84)',
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 10,
  },
  modalFrame: {
    width: '100%',
    height: '94%',
    maxHeight: 860,
    maxWidth: 980,
  },
  modalFrameWide: {
    maxWidth: 1380,
  },
  modalInner: {
    flex: 1,
    padding: 14,
    gap: 10,
  },
  topHdrRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: 8,
  },
  hdrRightCluster: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    maxWidth: '100%',
    gap: 6,
  },
  mobileHdrTopLine: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 6,
  },
  mobileHdrPills: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    flexShrink: 0,
  },
  compactHdrPill: {
    paddingHorizontal: 8.5,
    paddingVertical: 6.5,
  },
  modalTitleCompact: {
    flex: 1,
    color: '#ffffff',
    fontSize: 15.2,
    fontWeight: '800',
    letterSpacing: -0.2,
  },
  badgeRowWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    maxWidth: '100%',
    gap: 6,
  },
  modalTitle: {
    color: '#ffffff',
    fontSize: 18,
    fontWeight: '800',
  },
  stepperBar: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
  },
  stepTabBtn: {
    flexGrow: 1,
  },
  stepTabBtnCompact: {
    paddingHorizontal: 8.5,
    paddingVertical: 6.5,
  },
  toastBar: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 12,
    backgroundColor: 'rgba(20, 83, 45, 0.72)',
    borderWidth: 1,
    borderColor: 'rgba(74, 222, 128, 0.75)',
  },
  toastTxt: {
    color: '#dcfce7',
    fontSize: 12.4,
    fontWeight: '800',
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
    flex: 0.95,
    maxWidth: 500,
  },
  scrollBody: {
    gap: 12,
    paddingBottom: 18,
  },
  cardBox: {
    padding: 13,
    borderRadius: 16,
    backgroundColor: 'rgba(15, 18, 24, 0.82)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.20)',
    gap: 9,
  },
  svgCardWrap: {
    width: '100%',
    borderRadius: 12,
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
  kicker: {
    color: '#7dd3fc',
    fontSize: 11.8,
    fontWeight: '800',
    letterSpacing: 0.35,
  },
  secLabel: {
    color: '#fde68a',
    fontSize: 12.4,
    fontWeight: '800',
    marginTop: 2,
  },
  boldWhiteTxt: {
    color: '#ffffff',
    fontSize: 14,
    fontWeight: '800',
  },
  bigRatioTxt: {
    color: '#ffffff',
    fontSize: 21,
    fontWeight: '800',
  },
  bodyTxt: {
    color: '#ebe5d9',
    fontSize: 12.8,
    lineHeight: 18.4,
  },
  subDescTxt: {
    color: '#cbd5e1',
    fontSize: 11.8,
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
    minWidth: 220,
    padding: 11,
    borderRadius: 13,
    backgroundColor: 'rgba(12, 74, 110, 0.34)',
    borderWidth: 1.5,
    borderColor: '#38bdf8',
    gap: 3,
  },
  endpointCardRed: {
    flex: 1,
    minWidth: 220,
    padding: 11,
    borderRadius: 13,
    backgroundColor: 'rgba(127, 29, 29, 0.34)',
    borderWidth: 1.5,
    borderColor: '#ef4444',
    gap: 3,
  },
  endpointTagBlue: {
    color: '#7dd3fc',
    fontSize: 11.5,
    fontWeight: '800',
  },
  endpointTagRed: {
    color: '#fca5a5',
    fontSize: 11.5,
    fontWeight: '800',
  },
  metricsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 7,
  },
  metricTile: {
    flexGrow: 1,
    minWidth: 116,
    paddingVertical: 8,
    paddingHorizontal: 10,
    borderRadius: 11,
    backgroundColor: 'rgba(255, 255, 255, 0.07)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.16)',
    gap: 2,
  },
  metricLbl: {
    color: '#cbd5e1',
    fontSize: 11.5,
    fontWeight: '700',
  },
  metricVal: {
    color: '#ffffff',
    fontSize: 15,
    fontWeight: '800',
  },
  warnCallout: {
    padding: 10,
    borderRadius: 11,
    backgroundColor: 'rgba(120, 53, 15, 0.52)',
    borderWidth: 1.5,
    borderColor: '#f59e0b',
  },
  warnCalloutTxt: {
    color: '#fef3c7',
    fontSize: 12.2,
    fontWeight: '700',
    lineHeight: 17.5,
  },
  durationCallout: {
    padding: 11,
    borderRadius: 12,
    backgroundColor: 'rgba(30, 41, 59, 0.78)',
    borderWidth: 1.5,
    borderColor: '#f59e0b',
    gap: 4,
  },
  unitRowCard: {
    padding: 11,
    borderRadius: 14,
    borderWidth: 1,
    gap: 8,
  },
  unitRowBlue: {
    backgroundColor: 'rgba(15, 32, 52, 0.55)',
    borderColor: 'rgba(56, 189, 248, 0.42)',
  },
  unitRowRed: {
    backgroundColor: 'rgba(56, 18, 22, 0.52)',
    borderColor: 'rgba(248, 113, 113, 0.42)',
  },
  countBadgeTxt: {
    color: '#ffffff',
    fontSize: 13,
    fontWeight: '800',
    minWidth: 34,
    textAlign: 'center',
  },
  miniPctChip: {
    paddingHorizontal: 7,
    paddingVertical: 3,
    borderRadius: 7,
    backgroundColor: 'rgba(255, 255, 255, 0.10)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.22)',
  },
  miniPctChipActive: {
    backgroundColor: 'rgba(234, 88, 12, 0.65)',
    borderColor: '#fdba74',
  },
  miniPctChipTxt: {
    color: '#ffffff',
    fontSize: 11.5,
    fontWeight: '800',
  },
  subElemGrid: {
    paddingTop: 6,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: 'rgba(255, 255, 255, 0.20)',
    gap: 6,
  },
  subElemRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  subElemLabel: {
    color: '#f1f5f9',
    fontSize: 12.4,
    fontWeight: '700',
  },
  subControlBox: {
    flex: 1,
    minWidth: 230,
    padding: 10,
    borderRadius: 12,
    backgroundColor: 'rgba(255, 255, 255, 0.05)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.16)',
    gap: 6,
  },
  equationBox: {
    padding: 10,
    borderRadius: 10,
    backgroundColor: 'rgba(2, 6, 23, 0.85)',
    borderWidth: 1,
    borderColor: 'rgba(56, 189, 248, 0.35)',
  },
  equationTxt: {
    color: '#bae6fd',
    fontSize: 12,
    fontWeight: '700',
    lineHeight: 18,
    fontFamily: Platform.OS === 'ios' ? 'Menlo' : 'monospace',
  },
  ammoRow: {
    gap: 4,
    paddingVertical: 4,
  },
  progressTrack: {
    height: 8,
    borderRadius: 99,
    backgroundColor: 'rgba(255, 255, 255, 0.13)',
    overflow: 'hidden',
  },
  progressFill: {
    height: '100%',
    borderRadius: 99,
  },
  saveBarRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 8,
    marginTop: 2,
  },
  textInp: {
    minWidth: 210,
    paddingHorizontal: 12,
    paddingVertical: 9,
    borderRadius: 11,
    backgroundColor: 'rgba(15, 23, 42, 0.88)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.28)',
    color: '#ffffff',
    fontSize: 13,
    fontWeight: '700',
  },
  footerBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    paddingTop: 8,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: 'rgba(255, 255, 255, 0.22)',
  },
  footerSummaryTxt: {
    flex: 1,
    color: '#e2e8f0',
    fontSize: 12.2,
    fontWeight: '700',
  },
  subModalOverlay: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    backgroundColor: 'rgba(6, 8, 14, 0.84)',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 16,
    zIndex: 100,
  },
  subModalCard: {
    width: '100%',
    maxWidth: 720,
    maxHeight: '96%',
    padding: 15,
    borderRadius: 20,
    backgroundColor: '#131720',
    borderWidth: 1.5,
    borderColor: 'rgba(56, 189, 248, 0.55)',
    gap: 9,
  },
  subModalCardCompact: {
    maxHeight: '98%',
    padding: 10.5,
    borderRadius: 17,
    gap: 6,
  },
  subModalHeaderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  subModalTitle: {
    flex: 1,
    color: '#ffffff',
    fontSize: 15,
    fontWeight: '800',
  },
  searchBarBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingHorizontal: 11,
    paddingVertical: Platform.OS === 'web' ? 7 : 8,
    borderRadius: 11,
    backgroundColor: 'rgba(15, 23, 42, 0.94)',
    borderWidth: 1.2,
    borderColor: 'rgba(56, 189, 248, 0.48)',
  },
  searchBarInput: {
    flex: 1,
    minWidth: 0,
    paddingVertical: 2,
    color: '#ffffff',
    fontSize: 13.2,
    fontWeight: '700',
    ...(Platform.OS === 'web' ? ({ outlineStyle: 'none' } as any) : {}),
  },
  searchClearBtn: {
    paddingHorizontal: 7,
    paddingVertical: 2.5,
    borderRadius: 7,
    backgroundColor: 'rgba(255, 255, 255, 0.14)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.28)',
  },
  searchClearTxt: {
    color: '#ffffff',
    fontSize: 11.8,
    fontWeight: '800',
  },
  filterChipWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    maxWidth: '100%',
    gap: 5,
  },
  filterChipBase: {
    paddingHorizontal: 9.5,
    paddingVertical: 5.5,
    borderRadius: 10,
    borderWidth: 1,
    maxWidth: '100%',
  },
  filterChipCompact: {
    paddingHorizontal: 7.5,
    paddingVertical: 4.5,
    borderRadius: 9,
  },
  filterChipIdle: {
    backgroundColor: 'rgba(255, 255, 255, 0.09)',
    borderColor: 'rgba(255, 255, 255, 0.22)',
  },
  filterChipActiveRole: {
    backgroundColor: '#ea580c',
    borderColor: '#fdba74',
  },
  filterChipActiveEchelon: {
    backgroundColor: 'rgba(14, 116, 144, 0.72)',
    borderColor: '#7dd3fc',
  },
  filterChipTxt: {
    color: '#e2e8f0',
    fontSize: 11.6,
    fontWeight: '700',
  },
  filterChipTxtActive: {
    color: '#ffffff',
    fontWeight: '800',
  },
  matchStatusBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  matchCountTxt: {
    color: '#93c5fd',
    fontSize: 11.8,
    fontWeight: '800',
  },
  inlineResetBtn: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 7,
    backgroundColor: 'rgba(234, 88, 12, 0.28)',
    borderWidth: 1,
    borderColor: 'rgba(251, 146, 60, 0.72)',
  },
  inlineResetTxt: {
    color: '#fed7aa',
    fontSize: 11.6,
    fontWeight: '800',
  },
  emptyFilterBox: {
    padding: 16,
    borderRadius: 13,
    backgroundColor: 'rgba(15, 23, 42, 0.78)',
    borderWidth: 1,
    borderColor: 'rgba(248, 113, 113, 0.45)',
    alignItems: 'center',
    gap: 8,
  },
  pickerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
    padding: 10,
    borderRadius: 12,
    backgroundColor: 'rgba(255, 255, 255, 0.06)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.16)',
  },
  pickerUnitCard: {
    padding: 10.5,
    borderRadius: 12,
    backgroundColor: 'rgba(255, 255, 255, 0.06)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.18)',
    gap: 4,
  },
  pickerUnitCardCompact: {
    padding: 9,
    gap: 3,
  },
  pickerUnitTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: 6,
  },
  pickerUnitBadgeCluster: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 5,
  },
});
