import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
} from 'react-native';
import Svg, {
  Circle,
  G,
  Line,
  Path,
  Polygon,
  Polyline,
  Rect,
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
  createForceRow,
  openCofmWargame,
  updateCofmState,
} from '@/data/s2CofmEngine';
import type { OrbatUnitRecord, ThreatActorId } from '@/data/s2Store';

export type OrbatViewMode = 'LINEAGE' | 'WIRE' | 'LIST';
export type OrbatForceSide = 'OPFOR' | 'BLUE';

export interface OrbatEquipmentEntry {
  vehicle_id: string;
  short_name: string;
  qty_cur: number;
  qty_auth: number;
  role_note?: string;
}

export interface OrbatNodeRecord extends OrbatUnitRecord {
  branch?: string;
  role?: string;
  force_id?: string | null;
  equipment?: OrbatEquipmentEntry[];
}

export interface OrbatLineageWireViewProps {
  actor: ThreatActorId;
  orbatUnits: OrbatUnitRecord[];
  searchQuery: string;
  onClearSearch: () => void;
  onSelectVehicle: (vehicleId: string) => void;
  onOpenListDossier: (orbatId: string) => void;
}

const MONO_FONT = Platform.select({
  ios: 'Menlo',
  android: 'monospace',
  default: 'monospace',
});

/**
 * Maps all 17 catalog echelon codes cleanly to FM 1-02.2 / MIL-STD-2525D echelon amplifiers.
 */
export function getNatoEchelonAmplifier(echelon?: string): string {
  const code = String(echelon || '').toUpperCase();
  if (code === 'GA' || code === 'OSC') return 'XXXX';
  if (code === 'DTG' || code === 'DIV') return 'XX';
  if (code === 'CA-BDE' || code === 'BDE' || code === 'BLUE_MBCT_BDE') return 'X';
  if (
    code === 'CAB' ||
    code === 'BTG' ||
    code === 'BN' ||
    code === 'MIBN_AGMR' ||
    code === 'DTG_RECON' ||
    code === 'BLUE_MBCT_BN'
  ) {
    return 'II';
  }
  if (code === 'CO' || code === 'BTG_RECON_CO' || code === 'BLUE_MBCT_CO') return 'I';
  if (code === 'PLT' || code === 'BLUE_MBCT_PLT') return '•••';
  return 'I';
}

export function formatEchelonHuman(echelon?: string): string {
  const code = String(echelon || '').toUpperCase();
  switch (code) {
    case 'GA':
      return 'GROUP ARMY';
    case 'OSC':
      return 'OP STRAT CMD';
    case 'DTG':
      return 'DIV TACTICAL GRP';
    case 'DIV':
      return 'DIVISION';
    case 'CA-BDE':
      return 'COMBINED ARMS BDE';
    case 'BDE':
    case 'BLUE_MBCT_BDE':
      return 'BRIGADE';
    case 'CAB':
      return 'COMBINED ARMS BN';
    case 'BTG':
      return 'BATTALION TAC GRP';
    case 'BN':
    case 'MIBN_AGMR':
    case 'BLUE_MBCT_BN':
      return 'BATTALION';
    case 'DTG_RECON':
      return 'RECON BN';
    case 'CO':
    case 'BLUE_MBCT_CO':
      return 'CO / BTRY';
    case 'BTG_RECON_CO':
      return 'RECON CO';
    case 'PLT':
    case 'BLUE_MBCT_PLT':
      return 'PLT / DET';
    default:
      return code || 'UNIT';
  }
}

export function getBdaTone(bdaPct: number): {
  tone: BadgeTone;
  barColor: string;
  textColor: string;
  bgTint: string;
} {
  if (bdaPct >= 85) {
    return {
      tone: 'emerald',
      barColor: '#22c55e',
      textColor: '#86efac',
      bgTint: 'rgba(34, 197, 94, 0.20)',
    };
  }
  if (bdaPct >= 65) {
    return {
      tone: 'amber',
      barColor: '#f59e0b',
      textColor: '#fcd34d',
      bgTint: 'rgba(245, 158, 11, 0.22)',
    };
  }
  return {
    tone: 'crimson',
    barColor: '#ef4444',
    textColor: '#fca5a5',
    bgTint: 'rgba(239, 68, 68, 0.22)',
  };
}

export function isNonOrganicRelation(cmdRel?: string): boolean {
  const r = String(cmdRel || 'ORGANIC').toUpperCase();
  return r === 'ATTACHED' || r === 'OPCON' || r === 'DS';
}

/**
 * Authentic MIL-STD-2525D / FM 1-02.2 NATO Unit Symbol Vector Component.
 * Uses 1:1 viewBox dimensions so echelon <SvgText> labels stay >= 12px without downscaling,
 * and maps all 17 branch archetypes (covering all 25 catalog branch codes).
 */
export function NatoUnitSymbolSvg({
  faction,
  echelon,
  branch,
  cmdRel,
  size = 'md',
}: {
  faction?: string;
  echelon?: string;
  branch?: string;
  cmdRel?: string;
  size?: 'sm' | 'md' | 'lg';
}) {
  const isBlue = String(faction || '').toUpperCase() === 'BLUE';
  const strokeColor = isBlue ? '#38bdf8' : '#ef4444';
  const fillTint = isBlue ? 'rgba(56, 189, 248, 0.15)' : 'rgba(239, 68, 68, 0.15)';
  const echelonAmp = getNatoEchelonAmplifier(echelon);
  const br = String(branch || 'COMBINED_ARMS').toUpperCase();
  const isAttached = String(cmdRel || '').toUpperCase() === 'ATTACHED';

  const dims =
    size === 'lg'
      ? { w: 56, h: 46, bx: 5, by: 16, bw: 46, bh: 27, font: 12.5, sw: 1.9 }
      : size === 'sm'
        ? { w: 42, h: 36, bx: 4, by: 14, bw: 34, bh: 19, font: 12, sw: 1.65 }
        : { w: 48, h: 40, bx: 4, by: 15, bw: 40, bh: 22, font: 12, sw: 1.75 };

  const { w, h, bx, by, bw, bh, font, sw } = dims;
  const cx = bx + bw / 2;
  const cy = by + bh / 2;
  const x2 = bx + bw;
  const y2 = by + bh;

  const hasCrossedRifles =
    br === 'INFANTRY_ISV' ||
    br === 'MOTORIZED' ||
    br === 'LIGHT_MOUNTAIN' ||
    br === 'MECH_IFV' ||
    br === 'ARMOR_MECH' ||
    br === 'COMBINED_ARMS' ||
    br === 'MECH_APC' ||
    br === 'MECH_WHEELED';

  const hasArmorOval =
    br === 'ARMOR' ||
    br === 'MECH_IFV' ||
    br === 'ARMOR_MECH' ||
    br === 'COMBINED_ARMS' ||
    br === 'MECH_APC' ||
    br === 'MECH_WHEELED';

  const hasWheeledDots =
    br === 'INFANTRY_ISV' ||
    br === 'MOTORIZED' ||
    br === 'MECH_APC' ||
    br === 'MECH_WHEELED';

  const hasReconSlash =
    br === 'RECON' || br === 'RECON_ISR' || br === 'CAV_RECON';

  const hasArtyDot =
    br === 'ARTILLERY' || br === 'FIRES' || br === 'MRL';

  const ovalW = bw * 0.56;
  const ovalH = bh * 0.46;
  const ovalX = cx - ovalW / 2;
  const ovalY = cy - ovalH / 2 - (hasWheeledDots && hasArmorOval ? 1.2 : 0);
  const wheelY = y2 - 2.6;
  const wheelR = size === 'sm' ? 1.45 : 1.7;
  const wheelSpan = bw * 0.23;

  return (
    <Svg
      width={w}
      height={h}
      viewBox={`0 0 ${w} ${h}`}
      preserveAspectRatio="xMidYMid meet">
      {/* Crisp >= 12px Echelon Amplifier Centered Above NATO Box */}
      <SvgText
        x={w / 2}
        y={11.5}
        fill={isBlue ? '#bae6fd' : '#fecaca'}
        fontSize={font}
        fontWeight="900"
        fontFamily={MONO_FONT}
        textAnchor="middle">
        {echelonAmp}
      </SvgText>

      {/* Dark Optical Backing + Faction Fill + Frame */}
      <Rect
        x={bx}
        y={by}
        width={bw}
        height={bh}
        rx={2}
        fill="rgba(12, 16, 24, 0.90)"
      />
      <Rect
        x={bx}
        y={by}
        width={bw}
        height={bh}
        rx={2}
        fill={fillTint}
        stroke={strokeColor}
        strokeWidth={sw}
        strokeDasharray={isAttached ? '4,2.2' : undefined}
      />

      {/* 1. Crossed Rifles (Infantry / Mech / Combined Arms / Mountain / Motorized) */}
      {hasCrossedRifles ? (
        <G>
          <Line
            x1={bx + 1.5}
            y1={by + 1.5}
            x2={x2 - 1.5}
            y2={y2 - 1.5}
            stroke={strokeColor}
            strokeWidth={sw * 0.9}
          />
          <Line
            x1={bx + 1.5}
            y1={y2 - 1.5}
            x2={x2 - 1.5}
            y2={by + 1.5}
            stroke={strokeColor}
            strokeWidth={sw * 0.9}
          />
        </G>
      ) : null}

      {/* 2. Armor / Mechanized Track Oval */}
      {hasArmorOval ? (
        <Rect
          x={ovalX}
          y={ovalY}
          width={ovalW}
          height={ovalH}
          rx={ovalH / 2}
          fill="rgba(12, 16, 24, 0.55)"
          stroke={strokeColor}
          strokeWidth={sw * 0.95}
        />
      ) : null}

      {/* 3. Wheeled Mobility Dots (ISV / Motorized / Wheeled APC & IFV) */}
      {hasWheeledDots ? (
        <G>
          <Circle cx={cx - wheelSpan} cy={wheelY} r={wheelR} fill={strokeColor} />
          <Circle cx={cx} cy={wheelY} r={wheelR} fill={strokeColor} />
          <Circle cx={cx + wheelSpan} cy={wheelY} r={wheelR} fill={strokeColor} />
        </G>
      ) : null}

      {/* 4. Mountain Peak ▲ (Light Mountain) */}
      {br === 'LIGHT_MOUNTAIN' ? (
        <Polygon
          points={`${cx - bw * 0.17},${y2 - 1} ${cx},${y2 - bh * 0.36} ${cx + bw * 0.17},${y2 - 1}`}
          fill={strokeColor}
        />
      ) : null}

      {/* 5. Cavalry / Reconnaissance Diagonal Slash / */}
      {hasReconSlash ? (
        <Line
          x1={bx + 1.5}
          y1={y2 - 1.5}
          x2={x2 - 1.5}
          y2={by + 1.5}
          stroke={strokeColor}
          strokeWidth={sw}
        />
      ) : null}

      {/* 6. Artillery / Fires Center Dot ● (+ MRL Rocket Chevrons ︿) */}
      {hasArtyDot ? (
        <G>
          <Circle
            cx={cx}
            cy={br === 'MRL' ? cy + 2.5 : cy}
            r={size === 'sm' ? 3.2 : 3.8}
            fill={strokeColor}
          />
          {br === 'MRL' ? (
            <G>
              <Polyline
                points={`${cx - 6},${cy - 1.5} ${cx},${cy - 5.5} ${cx + 6},${cy - 1.5}`}
                fill="none"
                stroke={strokeColor}
                strokeWidth={sw * 0.85}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <Polyline
                points={`${cx - 4.5},${cy + 1} ${cx},${cy - 2.3} ${cx + 4.5},${cy + 1}`}
                fill="none"
                stroke={strokeColor}
                strokeWidth={sw * 0.8}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </G>
          ) : null}
        </G>
      ) : null}

      {/* 7. Mortar (Base Circle + Upward Arrow) */}
      {br === 'MORTAR' ? (
        <G>
          <Circle
            cx={cx}
            cy={y2 - 4.8}
            r={2.5}
            fill="none"
            stroke={strokeColor}
            strokeWidth={sw * 0.9}
          />
          <Line
            x1={cx}
            y1={y2 - 7.3}
            x2={cx}
            y2={by + 3.5}
            stroke={strokeColor}
            strokeWidth={sw * 0.9}
          />
          <Polyline
            points={`${cx - 3.6},${by + 7.2} ${cx},${by + 3.2} ${cx + 3.6},${by + 7.2}`}
            fill="none"
            stroke={strokeColor}
            strokeWidth={sw * 0.9}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </G>
      ) : null}

      {/* 8. Anti-Tank / ATGM Inverted V ∧ */}
      {br === 'ATGM' ? (
        <Polyline
          points={`${bx + 4},${y2 - 1.5} ${cx},${by + 3} ${x2 - 4},${y2 - 1.5}`}
          fill="none"
          stroke={strokeColor}
          strokeWidth={sw}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      ) : null}

      {/* 9. Air Defense / ADA Lower Dome Arc ⌒ */}
      {br === 'ADA' || br === 'AIR_DEFENSE' ? (
        <Path
          d={`M ${bx + 2} ${y2 - 1.2} Q ${cx} ${by + bh * 0.16} ${x2 - 2} ${y2 - 1.2}`}
          fill="none"
          stroke={strokeColor}
          strokeWidth={sw}
          strokeLinecap="round"
        />
      ) : null}

      {/* 10. Combat Engineer Bridge ∏ with Center Pier */}
      {br === 'ENGINEER' ? (
        <G>
          <Line
            x1={bx + bw * 0.2}
            y1={by + bh * 0.34}
            x2={x2 - bw * 0.2}
            y2={by + bh * 0.34}
            stroke={strokeColor}
            strokeWidth={sw}
            strokeLinecap="round"
          />
          <Line
            x1={bx + bw * 0.22}
            y1={by + bh * 0.34}
            x2={bx + bw * 0.22}
            y2={y2 - bh * 0.22}
            stroke={strokeColor}
            strokeWidth={sw * 0.95}
          />
          <Line
            x1={cx}
            y1={by + bh * 0.34}
            x2={cx}
            y2={y2 - bh * 0.24}
            stroke={strokeColor}
            strokeWidth={sw * 0.95}
          />
          <Line
            x1={x2 - bw * 0.22}
            y1={by + bh * 0.34}
            x2={x2 - bw * 0.22}
            y2={y2 - bh * 0.22}
            stroke={strokeColor}
            strokeWidth={sw * 0.95}
          />
        </G>
      ) : null}

      {/* 11. Electronic Warfare / C4ISR Waveform Zigzag */}
      {br === 'EW_IW' || br === 'C4ISR_EW_ENGR' ? (
        <Polyline
          points={`${bx + 4},${cy + 2} ${bx + bw * 0.3},${cy - 4.5} ${cx},${cy + 3.5} ${bx + bw * 0.7},${cy - 4.5} ${x2 - 4},${cy + 2}`}
          fill="none"
          stroke={strokeColor}
          strokeWidth={sw}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      ) : null}

      {/* 12. UAS / Loitering Munition Gull-Wing Chevron */}
      {br === 'UAS' ? (
        <Path
          d={`M ${bx + 5} ${cy - 2.5} L ${cx} ${cy + 4} L ${x2 - 5} ${cy - 2.5} L ${cx} ${cy + 0.4} Z`}
          fill={strokeColor}
          stroke={strokeColor}
          strokeWidth={1}
          strokeLinejoin="round"
        />
      ) : null}

      {/* 13. CSS Lower Sustainment Bar */}
      {br === 'CSS' ? (
        <Line
          x1={bx + 1.5}
          y1={y2 - bh * 0.26}
          x2={x2 - 1.5}
          y2={y2 - bh * 0.26}
          stroke={strokeColor}
          strokeWidth={sw}
        />
      ) : null}

      {/* 14. HQ_CMD Upper Command Staff Bar */}
      {br === 'HQ_CMD' ? (
        <Line
          x1={bx + 1.5}
          y1={by + bh * 0.28}
          x2={x2 - 1.5}
          y2={by + bh * 0.28}
          stroke={strokeColor}
          strokeWidth={sw}
        />
      ) : null}
    </Svg>
  );
}

/**
 * Maps any Blue or Red ORBAT formation cleanly into the 4-Step COFM Wargame Engine at Step 3,
 * seeding the exact unit templates and starting BDA strength percentage.
 */
export function launchCofmForOrbatUnit(
  unit: OrbatNodeRecord,
  actor: ThreatActorId,
): void {
  const uid = String(unit.id || '').toUpperCase();
  const nm = `${unit.id} ${unit.short} ${unit.name}`.toUpperCase();
  const br = String(unit.branch || '').toUpperCase();
  const ech = String(unit.echelon || '').toUpperCase();
  const bda = Math.max(10, Math.min(100, Math.round(unit.bda_pct || 100)));

  if (String(unit.faction || '').toUpperCase() === 'BLUE') {
    let blueIds: string[] = ['BLUE_CO_A_3_161', 'BLUE_PLT_MPC_JAV', 'BLUE_BTRY_155_M777'];

    if (uid === 'BDE_81_MBCT' || ech === 'BLUE_MBCT_BDE') {
      blueIds = [
        'BLUE_BN_1_161_IN',
        'BLUE_BN_3_161_IN',
        'BLUE_BN_2_146_FA',
        'BLUE_CO_MFRC',
        'BLUE_SLICE_HIMARS',
      ];
    } else if (uid === 'BN_1_161_IN') {
      blueIds = ['BLUE_BN_1_161_IN', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'BN_1_204_IN') {
      blueIds = ['BLUE_BN_1_204_IN', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'BN_3_161_IN') {
      blueIds = ['BLUE_BN_3_161_IN', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'CO_A_1_161_IN') {
      blueIds = ['BLUE_CO_A_1_161', 'BLUE_PLT_MPC_JAV', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'CO_B_1_161_IN') {
      blueIds = ['BLUE_CO_B_1_161', 'BLUE_PLT_MPC_JAV', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'CO_C_1_161_IN') {
      blueIds = ['BLUE_CO_C_1_161', 'BLUE_PLT_MPC_JAV', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'CO_WPN_1_161_IN') {
      blueIds = ['BLUE_MPC_1_161', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'CO_A_1_204_IN') {
      blueIds = ['BLUE_CO_A_1_204', 'BLUE_PLT_MPC_JAV', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'CO_B_1_204_IN' || uid === 'CO_C_1_204_IN') {
      blueIds = ['BLUE_CO_ISV_GENERIC', 'BLUE_PLT_MPC_JAV', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'CO_WPN_1_204_IN') {
      blueIds = ['BLUE_MPC_1_204', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'CO_A_3_161_IN') {
      blueIds = ['BLUE_CO_A_3_161', 'BLUE_PLT_MPC_JAV', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'CO_B_3_161_IN') {
      blueIds = ['BLUE_CO_B_3_161', 'BLUE_PLT_MPC_JAV', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'CO_C_3_161_IN') {
      blueIds = ['BLUE_CO_C_3_161', 'BLUE_PLT_MPC_JAV', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'CO_WPN_3_161_IN') {
      blueIds = ['BLUE_MPC_3_161', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'CO_81_MFRC') {
      blueIds = ['BLUE_CO_MFRC', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'PLT_1_MFRC_SCT') {
      blueIds = ['BLUE_TRP_LIGHT_CAV'];
    } else if (uid === 'PLT_2_MFRC_UAS') {
      blueIds = ['BLUE_CO_MFRC', 'BLUE_SLICE_MFRC_EW'];
    } else if (uid === 'BN_2_146_FA') {
      blueIds = ['BLUE_BN_3_161_IN', 'BLUE_BN_2_146_FA'];
    } else if (uid.startsWith('BTY_') && uid.includes('2_146')) {
      blueIds = ['BLUE_CO_A_3_161', 'BLUE_BTRY_155_M777'];
    } else if (uid === 'BN_898_BEB') {
      blueIds = ['BLUE_CO_A_3_161', 'BLUE_PLT_898_SAPPER', 'BLUE_SLICE_MFRC_EW'];
    } else if (uid === 'BN_181_BSB') {
      blueIds = ['BLUE_CO_ISV_GENERIC', 'BLUE_BTRY_155_M777'];
    }

    updateCofmState({
      blueForces: blueIds.map((tid, idx) =>
        createForceRow(
          tid,
          1,
          bda,
          idx === 0 && tid === 'BLUE_CO_ISV_GENERIC' ? unit.short : undefined,
        ),
      ),
    });
    openCofmWargame({
      step: 3,
      title: `Turn 1 · ${unit.short} COFM`,
    });
    return;
  }

  // Hostile OPFOR Mapping (OLVANA vs DONOVIA)
  let redIds: string[] =
    actor === 'OLVANA'
      ? ['OLV_BN_62_1_MED_CAB', 'OLV_BTRY_PCL181']
      : ['DON_BN_211_BTR_MRB', 'DON_BTRY_2S19M1'];

  if (actor === 'OLVANA') {
    if (uid === 'GA_78_OPAA' || uid === 'BDE_62_CABDE') {
      redIds = [
        'OLV_BN_62_1_MED_CAB',
        'OLV_BN_62_2_HVY_CAB',
        'OLV_BN_PCL181_FA',
        'OLV_SLICE_CSZ181_INEW',
      ];
    } else if (uid === 'CAB_62_1_MED') {
      redIds = ['OLV_BN_62_1_MED_CAB', 'OLV_BTRY_PCL181'];
    } else if (uid === 'CAB_62_2_HVY' || uid === 'CAB_62_4_ASSLT') {
      redIds = ['OLV_BN_62_2_HVY_CAB', 'OLV_PLT_AFT10', 'OLV_BTRY_PCL181'];
    } else if (uid === 'CAB_62_3_MTN') {
      redIds = ['OLV_BN_62_3_MTN_CAB', 'OLV_PLT_LOITER_SWARM', 'OLV_BTRY_PCL181'];
    } else if (uid === 'BN_62_RECON') {
      redIds = ['OLV_BN_CAB_RECON', 'OLV_BTRY_PCL181'];
    } else if (uid === 'BN_62_ARTY') {
      redIds = ['OLV_BN_PCL181_FA', 'OLV_BN_PHL11_MRL', 'OLV_PLT_AFT10'];
    } else if (uid === 'BN_62_ADA' || br === 'AIR_DEFENSE') {
      redIds = ['OLV_CO_ZBL08', 'OLV_PLT_SHORAD', 'OLV_BTRY_PCL181'];
    } else if (uid === 'BN_62_OPS_SPT' || br === 'C4ISR_EW_ENGR') {
      redIds = ['OLV_CO_ZBL08', 'OLV_PLT_GSL130_BREACH', 'OLV_SLICE_CSZ181_INEW'];
    } else if (nm.includes('AFT-10') || nm.includes('AFT10') || br === 'ATGM') {
      redIds = ['OLV_CO_ZBD04A', 'OLV_PLT_AFT10', 'OLV_BTRY_PCL181'];
    } else if (nm.includes('PHL')) {
      redIds = ['OLV_CO_ZBL08', 'OLV_BTRY_PHL11'];
    } else if (nm.includes('ZTQ')) {
      redIds = ['OLV_CO_ZTQ15', 'OLV_BTRY_PCL181'];
    } else if (nm.includes('ZTZ') || br === 'ARMOR') {
      redIds = ['OLV_CO_ZTZ99A', 'OLV_BTRY_PCL181'];
    } else if (br === 'LIGHT_MOUNTAIN' || nm.includes('CSK') || nm.includes('MTN')) {
      redIds = ['OLV_CO_CSK181', 'OLV_PLT_LOITER_SWARM', 'OLV_BTRY_PCL181'];
    } else if (br === 'UAS') {
      redIds = ['OLV_CO_ARMED_RECON', 'OLV_PLT_LOITER_SWARM'];
    } else if (br === 'RECON_ISR' || br === 'RECON') {
      redIds = ['OLV_CO_ARMED_RECON', 'OLV_PLT_CRAG_GSR_RECON'];
    } else if (br === 'ARMOR_MECH' || nm.includes('ZBD')) {
      redIds = ['OLV_CO_ZBD04A', 'OLV_BTRY_PCL181'];
    } else {
      redIds = ['OLV_CO_ZBL08', 'OLV_BTRY_PCL181'];
    }
  } else {
    if (uid === 'OSC_SOUTH' || uid === 'DIV_2_MECH') {
      redIds = [
        'DON_BN_211_BTR_MRB',
        'DON_BN_214_TANK',
        'DON_BN_21_FA',
        'DON_SLICE_ZHITEL_KRASUKHA',
      ];
    } else if (uid === 'DIV_3_MECH_IFV' || uid === 'BTG_111_MECH_IFV') {
      redIds = ['DON_BN_111_BMP3_MRB', 'DON_BTRY_2S19M1'];
    } else if (
      uid === 'BTG_24_TANK' ||
      uid === 'BDE_210_TK' ||
      (br === 'ARMOR' && (ech === 'MIBN_AGMR' || ech === 'BN' || ech === 'BTG'))
    ) {
      redIds = ['DON_BN_214_TANK', 'DON_BTRY_2S19M1'];
    } else if (
      ech === 'BTG' ||
      ech === 'DTG' ||
      uid.startsWith('BN_21') ||
      uid.startsWith('BN_22') ||
      uid.startsWith('BN_23') ||
      uid.startsWith('BN_12')
    ) {
      if (br === 'ARTILLERY') {
        redIds = ['DON_BN_21_FA', 'DON_SLICE_SNAR_PRP4'];
      } else if (br === 'ADA') {
        redIds = ['DON_CO_BTR82A', 'DON_PLT_SHORAD'];
      } else if (br === 'ATGM') {
        redIds = ['DON_CO_BTR82A', 'DON_PLT_KORNET_D'];
      } else {
        redIds = ['DON_BN_211_BTR_MRB', 'DON_BTRY_2S19M1'];
      }
    } else if (ech === 'DTG_RECON') {
      redIds = ['DON_BN_DTG_RECON', 'DON_BTRY_2S19M1'];
    } else if (br === 'RECON') {
      redIds = ['DON_CO_BTG_RECON', 'DON_PLT_BRM3K_SCOUT'];
    } else if (br === 'MRL') {
      redIds = ['DON_BN_BM27_MRL', 'DON_SLICE_SNAR_PRP4'];
    } else if (br === 'ARTILLERY' || br === 'MORTAR') {
      redIds =
        ech === 'BDE'
          ? ['DON_BN_21_FA', 'DON_BN_BM27_MRL']
          : ['DON_CO_BTR82A', 'DON_BTRY_2S19M1'];
    } else if (br === 'EW_IW') {
      redIds = ['DON_CO_BTR82A', 'DON_SLICE_ZHITEL_KRASUKHA', 'DON_PLT_LANCET'];
    } else if (br === 'ADA') {
      redIds = ['DON_CO_BTR82A', 'DON_PLT_SHORAD'];
    } else if (br === 'ATGM') {
      redIds = ['DON_CO_BTR82A', 'DON_PLT_KORNET_D'];
    } else if (br === 'ENGINEER') {
      redIds = ['DON_CO_BTR82A', 'DON_PLT_IMR3_BREACH'];
    } else if (br === 'ARMOR') {
      redIds = ['DON_CO_T90M', 'DON_BTRY_2S19M1'];
    } else if (br === 'MECH_IFV') {
      redIds = ['DON_CO_BMP3M', 'DON_BTRY_2S19M1'];
    } else {
      redIds = ['DON_CO_BTR82A', 'DON_BTRY_2S19M1'];
    }
  }

  openCofmWargame({
    step: 3,
    redTemplateIds: redIds,
    title: `Turn 1 · vs ${unit.short} (${bda}% BDA)`,
  });
  updateCofmState((prev) => ({
    ...prev,
    redForces: prev.redForces.map((r) => ({ ...r, strengthPct: bda })),
  }));
}

const _persistedOrbatUi: {
  userOverrodeMode: boolean;
  viewMode: OrbatViewMode | null;
  forceSide: OrbatForceSide;
  lineageFocusId: string;
  wireRootId: string;
  wireSelectedId: string;
} = {
  userOverrodeMode: false,
  viewMode: null,
  forceSide: 'OPFOR',
  lineageFocusId: '',
  wireRootId: '',
  wireSelectedId: '',
};

function getDefaultRootId(
  actor: ThreatActorId,
  forceSide: OrbatForceSide,
  byId: Map<string, OrbatNodeRecord>,
  sideUnits: OrbatNodeRecord[],
): string {
  if (forceSide === 'BLUE') {
    if (byId.has('BDE_81_MBCT')) return 'BDE_81_MBCT';
  } else if (actor === 'OLVANA') {
    if (byId.has('BDE_62_CABDE')) return 'BDE_62_CABDE';
  } else {
    if (byId.has('DIV_2_MECH')) return 'DIV_2_MECH';
  }
  const topRoot = sideUnits.find((u) => !u.parent_id || !byId.has(u.parent_id));
  return topRoot?.id || sideUnits[0]?.id || '';
}

export function OrbatLineageWireView({
  actor,
  orbatUnits,
  searchQuery,
  onClearSearch,
  onSelectVehicle,
  onOpenListDossier,
}: OrbatLineageWireViewProps) {
  const { width } = useWindowDimensions();
  const isWidescreen = width >= 900;
  const isTwoRowToolbar = width < 780;
  const subGridCols = width >= 1120 ? 3 : width >= 560 ? 2 : 1;

  const userOverrodeModeRef = useRef(_persistedOrbatUi.userOverrodeMode);
  const [viewMode, setViewModeState] = useState<OrbatViewMode>(() =>
    _persistedOrbatUi.userOverrodeMode && _persistedOrbatUi.viewMode
      ? _persistedOrbatUi.viewMode
      : width >= 900
        ? 'WIRE'
        : 'LINEAGE',
  );
  const setViewMode = (m: OrbatViewMode) => {
    _persistedOrbatUi.viewMode = m;
    setViewModeState(m);
  };
  const [forceSide, setForceSideState] = useState<OrbatForceSide>(
    () => _persistedOrbatUi.forceSide,
  );
  const setForceSide = (s: OrbatForceSide) => {
    _persistedOrbatUi.forceSide = s;
    setForceSideState(s);
  };
  const [rootPickerOpen, setRootPickerOpen] = useState(false);

  // Sync automatic responsive default (<900px Lineage, >=900px Wire Chart) until user manually toggles mode
  useEffect(() => {
    if (!userOverrodeModeRef.current) {
      setViewMode(isWidescreen ? 'WIRE' : 'LINEAGE');
    }
  }, [isWidescreen]);

  const nodes = useMemo(() => orbatUnits as OrbatNodeRecord[], [orbatUnits]);

  const { byId, childrenByParent, sideUnits, allRollupByUnit } = useMemo(() => {
    const idMap = new Map<string, OrbatNodeRecord>();
    const chMap = new Map<string, OrbatNodeRecord[]>();
    for (const u of nodes) {
      idMap.set(u.id, u);
    }
    for (const u of nodes) {
      if (u.parent_id && idMap.has(u.parent_id)) {
        const arr = chMap.get(u.parent_id) || [];
        arr.push(u);
        chMap.set(u.parent_id, arr);
      }
    }

    // Compute aggregated formation equipment rollup (own + descendants) for every node
    const rollupCache = new Map<string, OrbatEquipmentEntry[]>();
    const computeRollup = (uid: string, visited = new Set<string>()): OrbatEquipmentEntry[] => {
      if (rollupCache.has(uid)) return rollupCache.get(uid)!;
      if (visited.has(uid)) return [];
      visited.add(uid);
      const u = idMap.get(uid);
      if (!u) return [];
      const acc = new Map<string, OrbatEquipmentEntry>();
      const addEntries = (entries?: OrbatEquipmentEntry[]) => {
        if (!entries) return;
        for (const e of entries) {
          const prev = acc.get(e.vehicle_id);
          if (prev) {
            prev.qty_cur += e.qty_cur || 0;
            prev.qty_auth += e.qty_auth || 0;
          } else {
            acc.set(e.vehicle_id, {
              vehicle_id: e.vehicle_id,
              short_name: e.short_name,
              qty_cur: e.qty_cur || 0,
              qty_auth: e.qty_auth || 0,
              role_note: e.role_note,
            });
          }
        }
      };
      addEntries(u.equipment);
      const kids = chMap.get(uid) || [];
      for (const k of kids) {
        addEntries(computeRollup(k.id, visited));
      }
      const list = Array.from(acc.values()).sort(
        (a, b) => b.qty_cur - a.qty_cur || b.qty_auth - a.qty_auth,
      );
      rollupCache.set(uid, list);
      return list;
    };
    for (const u of nodes) {
      computeRollup(u.id);
    }

    const filteredSide = nodes.filter((u) =>
      forceSide === 'BLUE' ? u.faction === 'BLUE' : u.faction !== 'BLUE',
    );

    return {
      byId: idMap,
      childrenByParent: chMap,
      sideUnits: filteredSide,
      allRollupByUnit: rollupCache,
    };
  }, [nodes, forceSide]);

  const defaultRootId = useMemo(
    () => getDefaultRootId(actor, forceSide, byId, sideUnits),
    [actor, forceSide, byId, sideUnits],
  );

  const [lineageFocusId, setLineageFocusIdState] = useState<string>(
    () => (_persistedOrbatUi.lineageFocusId && byId.has(_persistedOrbatUi.lineageFocusId) ? _persistedOrbatUi.lineageFocusId : defaultRootId),
  );
  const [wireRootId, setWireRootIdState] = useState<string>(
    () => (_persistedOrbatUi.wireRootId && byId.has(_persistedOrbatUi.wireRootId) ? _persistedOrbatUi.wireRootId : defaultRootId),
  );
  const [wireSelectedId, setWireSelectedIdState] = useState<string>(
    () => (_persistedOrbatUi.wireSelectedId && byId.has(_persistedOrbatUi.wireSelectedId) ? _persistedOrbatUi.wireSelectedId : defaultRootId),
  );

  const setLineageFocusId = (val: string | ((prev: string) => string)) => {
    setLineageFocusIdState((prev) => {
      const next = typeof val === 'function' ? val(prev) : val;
      _persistedOrbatUi.lineageFocusId = next;
      return next;
    });
  };
  const setWireRootId = (val: string | ((prev: string) => string)) => {
    setWireRootIdState((prev) => {
      const next = typeof val === 'function' ? val(prev) : val;
      _persistedOrbatUi.wireRootId = next;
      return next;
    });
  };
  const setWireSelectedId = (val: string | ((prev: string) => string)) => {
    setWireSelectedIdState((prev) => {
      const next = typeof val === 'function' ? val(prev) : val;
      _persistedOrbatUi.wireSelectedId = next;
      return next;
    });
  };

  // Cleanly reset focus & chart root whenever actor (OLVANA <-> DONOVIA) or Red <-> Blue changes
  useEffect(() => {
    setLineageFocusId((prev) => {
      const u = byId.get(prev);
      const matchesSide =
        u && (forceSide === 'BLUE' ? u.faction === 'BLUE' : u.faction !== 'BLUE');
      return matchesSide ? prev : defaultRootId;
    });
    setWireRootId((prev) => {
      const u = byId.get(prev);
      const matchesSide =
        u && (forceSide === 'BLUE' ? u.faction === 'BLUE' : u.faction !== 'BLUE');
      return matchesSide ? prev : defaultRootId;
    });
    setWireSelectedId((prev) => {
      const u = byId.get(prev);
      const matchesSide =
        u && (forceSide === 'BLUE' ? u.faction === 'BLUE' : u.faction !== 'BLUE');
      return matchesSide ? prev : defaultRootId;
    });
    setRootPickerOpen(false);
  }, [actor, forceSide, byId, defaultRootId]);

  const switchForceSide = (nextSide: OrbatForceSide) => {
    if (nextSide === forceSide) return;
    const nextUnits = nodes.filter((u) =>
      nextSide === 'BLUE' ? u.faction === 'BLUE' : u.faction !== 'BLUE',
    );
    const nextDefault = getDefaultRootId(actor, nextSide, byId, nextUnits);
    setForceSide(nextSide);
    setLineageFocusId(nextDefault);
    setWireRootId(nextDefault);
    setWireSelectedId(nextDefault);
    setRootPickerOpen(false);
  };

  // Cross-tree Search Integration (matches unit name, short, ID, branch, notes, and organic/rollup equipment!)
  const trimmedQuery = searchQuery.trim().toLowerCase();
  const searchMatches = useMemo(() => {
    if (!trimmedQuery) return [];
    const tokens = trimmedQuery.split(/\s+/).filter(Boolean);
    const scored: { unit: OrbatNodeRecord; score: number; matchedEquip?: string }[] = [];
    for (const u of nodes) {
      const ownEqStr = (u.equipment || [])
        .map((e) => `${e.short_name} ${e.vehicle_id.replace(/_/g, '-')}`)
        .join(' ');
      const rollupEq = allRollupByUnit.get(u.id) || [];
      const rollupEqStr = rollupEq
        .map((e) => `${e.short_name} ${e.vehicle_id.replace(/_/g, '-')}`)
        .join(' ');
      const hay = `${u.id} ${u.short} ${u.name} ${u.echelon} ${u.branch || ''} ${u.wff} ${u.notes || ''} ${ownEqStr} ${rollupEqStr}`.toLowerCase();
      if (!tokens.every((t) => hay.includes(t))) continue;

      let score = 0;
      const shLow = u.short.toLowerCase();
      const nmLow = u.name.toLowerCase();
      if (shLow === trimmedQuery) score += 100;
      else if (shLow.includes(trimmedQuery)) score += 60;
      if (nmLow.includes(trimmedQuery)) score += 35;
      if (ownEqStr.toLowerCase().includes(trimmedQuery)) score += 40;
      else if (rollupEqStr.toLowerCase().includes(trimmedQuery)) score += 15;

      const eqHit = (u.equipment?.length ? u.equipment : rollupEq).find((e) =>
        `${e.short_name} ${e.vehicle_id} ${e.vehicle_id.replace(/_/g, '-')}`
          .toLowerCase()
          .includes(tokens[0]),
      );
      scored.push({
        unit: u,
        score,
        matchedEquip: eqHit ? `${eqHit.short_name} (${eqHit.qty_cur}/${eqHit.qty_auth})` : undefined,
      });
    }
    scored.sort((a, b) => b.score - a.score);
    return scored;
  }, [nodes, allRollupByUnit, trimmedQuery]);

  const handleJumpToUnit = (target: OrbatNodeRecord, targetMode?: OrbatViewMode) => {
    triggerHaptic('selection');
    const nextSide: OrbatForceSide = target.faction === 'BLUE' ? 'BLUE' : 'OPFOR';
    if (nextSide !== forceSide) {
      setForceSide(nextSide);
    }
    if (targetMode) {
      userOverrodeModeRef.current = true;
      _persistedOrbatUi.userOverrodeMode = true;
      setViewMode(targetMode);
    }
    const activeMode = targetMode || viewMode;
    setLineageFocusId(target.id);
    setWireSelectedId(target.id);

    // Ensure Wire Chart root shows target cleanly (either rooted at target if it's a higher HQ, or at its parent/grandparent)
    const targetKids = childrenByParent.get(target.id) || [];
    if (activeMode === 'WIRE') {
      // Check if target is already visible within 2 levels below current wireRootId
      const curRoot = byId.get(wireRootId);
      const isSameSideRoot =
        curRoot &&
        (nextSide === 'BLUE' ? curRoot.faction === 'BLUE' : curRoot.faction !== 'BLUE');
      const p1 = target.parent_id ? byId.get(target.parent_id) : null;
      const p2 = p1?.parent_id ? byId.get(p1.parent_id) : null;
      const visibleUnderCur =
        isSameSideRoot &&
        (target.id === wireRootId ||
          p1?.id === wireRootId ||
          p2?.id === wireRootId);

      if (!visibleUnderCur) {
        if (targetKids.length >= 2 && (!p1 || (childrenByParent.get(p1.id) || []).length <= 2)) {
          setWireRootId(target.id);
        } else if (p2 && (childrenByParent.get(p2.id) || []).length >= 2) {
          setWireRootId(p2.id);
        } else if (p1) {
          setWireRootId(p1.id);
        } else {
          setWireRootId(target.id);
        }
      }
    }
  };

  // Resolve Lineage Focused Unit, Ancestor Pedigree Chain, Direct Subordinates, and Siblings
  const focusedUnit = byId.get(lineageFocusId) || byId.get(defaultRootId) || sideUnits[0];
  const lineageAncestors = useMemo(() => {
    const chain: OrbatNodeRecord[] = [];
    let cur = focusedUnit?.parent_id ? byId.get(focusedUnit.parent_id) : undefined;
    const guard = new Set<string>();
    while (cur && !guard.has(cur.id)) {
      guard.add(cur.id);
      chain.unshift(cur);
      cur = cur.parent_id ? byId.get(cur.parent_id) : undefined;
    }
    return chain;
  }, [focusedUnit, byId]);

  const lineageChildren = useMemo(
    () => (focusedUnit ? childrenByParent.get(focusedUnit.id) || [] : []),
    [focusedUnit, childrenByParent],
  );

  const lineageSiblings = useMemo(() => {
    if (!focusedUnit?.parent_id) return [];
    return (childrenByParent.get(focusedUnit.parent_id) || []).filter(
      (s) => s.id !== focusedUnit.id,
    );
  }, [focusedUnit, childrenByParent]);

  // Resolve Wire Chart Root Candidates & Active Wire Chart Tree
  const wireRootCandidates = useMemo(() => {
    // Major HQs that have direct children (Brigades, Divisions, Group Army/OSC, CABs, BTGs, Battalions)
    return sideUnits.filter((u) => (childrenByParent.get(u.id) || []).length > 0);
  }, [sideUnits, childrenByParent]);

  const wireRootUnit =
    byId.get(wireRootId) || byId.get(defaultRootId) || wireRootCandidates[0] || sideUnits[0];
  const wireDirectCols = useMemo(
    () => (wireRootUnit ? childrenByParent.get(wireRootUnit.id) || [] : []),
    [wireRootUnit, childrenByParent],
  );
  const wireSelectedUnit =
    byId.get(wireSelectedId) || wireRootUnit || focusedUnit;

  const redForceLabel = actor === 'OLVANA' ? 'Red: OLVANA OPAA' : 'Red: DONOVIA DGF';
  const blueForceLabel = 'Blue: 81st MBCT';

  return (
    <View style={styles.rootWrap}>
      {/* 1. CALM SINGLE-CARD ORBAT MODE & FORCE SWITCHER (ZERO PILL SOUP) */}
      <TacticalGlassView
        variant="regular"
        borderRadius={18}
        contentStyle={[
          styles.controlBar,
          !isTwoRowToolbar && styles.controlBarRowDesktop,
        ]}>
        {/* View Mode Segmented Switch: [ Lineage ] [ Wire Chart ] [ List ] */}
        <View
          style={[
            styles.segTrack,
            !isTwoRowToolbar && { flex: 1.1 },
          ]}>
          {(
            [
              ['LINEAGE', 'Lineage'],
              ['WIRE', 'Wire Chart'],
              ['LIST', 'List'],
            ] as const
          ).map(([id, lbl]) => {
            const active = viewMode === id;
            return (
              <Pressable
                key={id}
                onPress={() => {
                  triggerHaptic('selection');
                  userOverrodeModeRef.current = true;
                  _persistedOrbatUi.userOverrodeMode = true;
                  setViewMode(id);
                }}
                style={({ pressed }) => [
                  styles.segOption,
                  active && styles.segOptionActive,
                  pressed && { opacity: 0.86 },
                ]}>
                <Text
                  style={[styles.segOptionTxt, active && styles.segOptionTxtActive]}
                  numberOfLines={1}>
                  {lbl}
                </Text>
              </Pressable>
            );
          })}
        </View>

        {/* Force Tree Switch: [ Red: OLVANA OPAA / DONOVIA DGF ] <-> [ Blue: 81st MBCT ] */}
        <View
          style={[
            styles.segTrack,
            !isTwoRowToolbar && { flex: 1.15 },
          ]}>
          <Pressable
            onPress={() => {
              triggerHaptic('selection');
              switchForceSide('OPFOR');
            }}
            style={({ pressed }) => [
              styles.segOption,
              forceSide === 'OPFOR' && styles.segOptionRedActive,
              pressed && { opacity: 0.86 },
            ]}>
            <View style={[styles.factionDot, { backgroundColor: '#ef4444' }]} />
            <Text
              style={[
                styles.segOptionTxt,
                forceSide === 'OPFOR' && styles.segOptionTxtRedActive,
              ]}
              numberOfLines={1}>
              {redForceLabel}
            </Text>
          </Pressable>

          <Pressable
            onPress={() => {
              triggerHaptic('selection');
              switchForceSide('BLUE');
            }}
            style={({ pressed }) => [
              styles.segOption,
              forceSide === 'BLUE' && styles.segOptionBlueActive,
              pressed && { opacity: 0.86 },
            ]}>
            <View style={[styles.factionDot, { backgroundColor: '#38bdf8' }]} />
            <Text
              style={[
                styles.segOptionTxt,
                forceSide === 'BLUE' && styles.segOptionTxtBlueActive,
              ]}
              numberOfLines={1}>
              {blueForceLabel}
            </Text>
          </Pressable>
        </View>
      </TacticalGlassView>

      {/* INSTANT CROSS-TREE SEARCH JUMP PANEL (WHEN USER TYPES IN SEARCH BAR) */}
      {trimmedQuery.length > 0 && viewMode !== 'LIST' ? (
        <TacticalGlassView
          variant="regular"
          borderRadius={18}
          contentStyle={styles.searchJumpCard}>
          <View style={styles.searchJumpHeader}>
            <Text style={styles.boxKicker}>
              {`INSTANT ORBAT JUMP · ${searchMatches.length} MATCH${searchMatches.length === 1 ? '' : 'ES'} FOR "${searchQuery.trim()}"`}
            </Text>
            <Pressable
              onPress={() => {
                triggerHaptic('light');
                onClearSearch();
              }}
              style={styles.clearSearchBtn}>
              <Text style={styles.clearSearchTxt}>Clear ×</Text>
            </Pressable>
          </View>

          {searchMatches.length === 0 ? (
            <Text style={styles.emptySearchTxt}>
              No Red or Blue ORBAT units or organic platforms match that query.
            </Text>
          ) : (
            <View style={styles.searchHitsCol}>
              {searchMatches.slice(0, 10).map(({ unit, matchedEquip }) => {
                const isBlue = unit.faction === 'BLUE';
                const bdaMeta = getBdaTone(unit.bda_pct);
                return (
                  <Pressable
                    key={unit.id}
                    onPress={() => {
                      handleJumpToUnit(unit);
                      onClearSearch();
                    }}
                    style={({ pressed }) => [
                      styles.searchHitRow,
                      {
                        borderColor: isBlue
                          ? 'rgba(56, 189, 248, 0.44)'
                          : 'rgba(239, 68, 68, 0.44)',
                      },
                      pressed && { opacity: 0.85 },
                    ]}>
                    <NatoUnitSymbolSvg
                      faction={unit.faction}
                      echelon={unit.echelon}
                      branch={unit.branch}
                      cmdRel={unit.cmd_rel}
                      size="sm"
                    />
                    <View style={{ flex: 1, gap: 2 }}>
                      <Text style={styles.searchHitTitle}>{unit.short}</Text>
                      <Text style={styles.searchHitSub} numberOfLines={1}>
                        {matchedEquip ? `${unit.name} · ${matchedEquip}` : unit.name}
                      </Text>
                    </View>
                    <View style={{ alignItems: 'flex-end', gap: 3 }}>
                      <Text
                        style={[
                          styles.miniPillTxt,
                          { color: bdaMeta.textColor },
                        ]}>
                        {`${unit.bda_pct}%`}
                      </Text>
                      <Text style={styles.jumpCueTxt}>Jump →</Text>
                    </View>
                  </Pressable>
                );
              })}
            </View>
          )}
        </TacticalGlassView>
      ) : null}

      {/* ===================================================================== */}
      {/* MODE 1: LINEAGE (3-TIER FAMILY-LINEAGE PEDIGREE NAVIGATOR)            */}
      {/* ===================================================================== */}
      {viewMode === 'LINEAGE' && focusedUnit ? (
        <View style={styles.lineageStage}>
          {/* TIER 1: ANCESTOR HQ PEDIGREE SPINE */}
          {lineageAncestors.length > 0 ? (
            <View style={styles.ancestorSpineWrap}>
              <Text style={styles.tierLabelTxt}>
                TIER 1 · HIGHER HQ PEDIGREE (TAP TO CLIMB UP)
              </Text>
              {lineageAncestors.map((anc) => {
                const ancBlue = anc.faction === 'BLUE';
                const ancBda = getBdaTone(anc.bda_pct);
                return (
                  <View key={anc.id} style={styles.ancestorItemWrap}>
                    <Pressable
                      onPress={() => {
                        triggerHaptic('selection');
                        setLineageFocusId(anc.id);
                        setWireSelectedId(anc.id);
                      }}
                      style={({ pressed }) => [
                        styles.ancestorCard,
                        {
                          borderColor: ancBlue
                            ? 'rgba(56, 189, 248, 0.48)'
                            : 'rgba(239, 68, 68, 0.48)',
                        },
                        pressed && { opacity: 0.86, transform: [{ scale: 0.99 }] },
                      ]}>
                      <NatoUnitSymbolSvg
                        faction={anc.faction}
                        echelon={anc.echelon}
                        branch={anc.branch}
                        cmdRel={anc.cmd_rel}
                        size="sm"
                      />
                      <View style={{ flex: 1, gap: 2 }}>
                        <Text style={styles.ancestorTitle}>
                          {`↑ ${anc.short}`}
                        </Text>
                        <Text style={styles.ancestorSub} numberOfLines={1}>
                          {anc.name}
                        </Text>
                      </View>
                      <View
                        style={[
                          styles.bdaPill,
                          {
                            backgroundColor: ancBda.bgTint,
                            borderColor: ancBda.barColor,
                          },
                        ]}>
                        <Text style={[styles.bdaPillTxt, { color: ancBda.textColor }]}>
                          {`${anc.bda_pct}%`}
                        </Text>
                      </View>
                    </Pressable>
                    {/* Vertical Pedigree Command Wire connecting down to next echelon */}
                    <View
                      style={[
                        styles.centerTrunkWire,
                        {
                          backgroundColor: ancBlue ? '#38bdf8' : '#ef4444',
                        },
                      ]}
                    />
                  </View>
                );
              })}
            </View>
          ) : (
            <View style={styles.topHqBanner}>
              <Text style={styles.tierLabelTxt}>
                {`TOP THEATER / BRIGADE COMMAND · ${focusedUnit.faction === 'BLUE' ? 'FRIENDLY BLUE FORCE' : `${actor} OPFOR`}`}
              </Text>
            </View>
          )}

          {/* TIER 2: FOCUSED COMMAND HERO CARD */}
          <UnitHeroDossierCard
            unit={focusedUnit}
            actor={actor}
            rollupEquipment={allRollupByUnit.get(focusedUnit.id) || []}
            hasChildren={lineageChildren.length > 0}
            onSelectVehicle={onSelectVehicle}
            onOpenInWireChart={() => {
              triggerHaptic('selection');
              userOverrodeModeRef.current = true;
              _persistedOrbatUi.userOverrodeMode = true;
              if (lineageChildren.length > 0) {
                setWireRootId(focusedUnit.id);
              } else if (focusedUnit.parent_id) {
                setWireRootId(focusedUnit.parent_id);
              }
              setWireSelectedId(focusedUnit.id);
              setViewMode('WIRE');
            }}
          />

          {/* TIER 3: ORTHOGONAL COMMAND WIRES -> DIRECT SUBORDINATE GRID */}
          {lineageChildren.length > 0 ? (
            <View style={styles.tier3Wrap}>
              {/* Vertical Trunk + Horizontal Bus Connector from Tier 2 Hero Card */}
              <View style={styles.orthogonalFanHeader}>
                <View
                  style={[
                    styles.centerTrunkWireTall,
                    {
                      backgroundColor:
                        focusedUnit.faction === 'BLUE' ? '#38bdf8' : '#ef4444',
                    },
                  ]}
                />
                <View
                  style={[
                    styles.horizontalBusBar,
                    {
                      backgroundColor:
                        focusedUnit.faction === 'BLUE'
                          ? 'rgba(56, 189, 248, 0.72)'
                          : 'rgba(239, 68, 68, 0.72)',
                    },
                  ]}
                />
                <View style={styles.busTicksRow}>
                  <View
                    style={[
                      styles.busTickDown,
                      {
                        backgroundColor:
                          focusedUnit.faction === 'BLUE' ? '#38bdf8' : '#ef4444',
                      },
                    ]}
                  />
                  <Text style={styles.tier3HeaderTxt}>
                    {`DIRECT SUBORDINATES (${lineageChildren.length}) · TAP TO DRILL DOWN`}
                  </Text>
                  <View
                    style={[
                      styles.busTickDown,
                      {
                        backgroundColor:
                          focusedUnit.faction === 'BLUE' ? '#38bdf8' : '#ef4444',
                      },
                    ]}
                  />
                </View>
              </View>

              <View
                style={[
                  styles.subGrid,
                  subGridCols > 1 && styles.subGridMultiCol,
                ]}>
                {lineageChildren.map((child) => {
                  const childBlue = child.faction === 'BLUE';
                  const childKids = childrenByParent.get(child.id) || [];
                  const childRollup = allRollupByUnit.get(child.id) || [];
                  const childBda = getBdaTone(child.bda_pct);
                  const nonOrg = isNonOrganicRelation(child.cmd_rel);
                  const equipSummary =
                    childRollup.length > 0
                      ? childRollup
                          .slice(0, 3)
                          .map((e) => `${e.qty_cur}× ${e.short_name}`)
                          .join(' · ')
                      : child.name;

                  const colWidthStyle =
                    subGridCols === 3
                      ? ({ width: '32.2%' } as const)
                      : subGridCols === 2
                        ? ({ width: '48.8%' } as const)
                        : ({ width: '100%' } as const);

                  return (
                    <Pressable
                      key={child.id}
                      onPress={() => {
                        triggerHaptic('selection');
                        setLineageFocusId(child.id);
                        setWireSelectedId(child.id);
                      }}
                      style={({ pressed }) => [
                        styles.subCard,
                        colWidthStyle,
                        {
                          borderColor: nonOrg
                            ? '#fbbf24'
                            : childBlue
                              ? 'rgba(56, 189, 248, 0.52)'
                              : 'rgba(239, 68, 68, 0.52)',
                          borderStyle: nonOrg ? 'dashed' : 'solid',
                        },
                        pressed && { opacity: 0.86, transform: [{ scale: 0.99 }] },
                      ]}>
                      <View style={styles.subCardTopRow}>
                        <NatoUnitSymbolSvg
                          faction={child.faction}
                          echelon={child.echelon}
                          branch={child.branch}
                          cmdRel={child.cmd_rel}
                          size="md"
                        />
                        <View style={{ flex: 1, gap: 2 }}>
                          <View style={styles.subTitleRow}>
                            <Text style={styles.subCardTitle}>{child.short}</Text>
                            {nonOrg ? (
                              <View style={styles.cmdRelTag}>
                                <Text style={styles.cmdRelTagTxt}>{child.cmd_rel}</Text>
                              </View>
                            ) : null}
                          </View>
                          <Text style={styles.subCardMeta}>
                            {`${formatEchelonHuman(child.echelon)} · ${child.wff.replace(/_/g, ' ')}`}
                          </Text>
                        </View>
                        <View
                          style={[
                            styles.bdaPill,
                            {
                              backgroundColor: childBda.bgTint,
                              borderColor: childBda.barColor,
                            },
                          ]}>
                          <Text style={[styles.bdaPillTxt, { color: childBda.textColor }]}>
                            {`${child.bda_pct}%`}
                          </Text>
                        </View>
                      </View>

                      <Text style={styles.subCardEquipTxt} numberOfLines={2}>
                        {equipSummary}
                      </Text>

                      <View style={styles.subCardFooter}>
                        <Text
                          style={[
                            styles.drillIndicatorTxt,
                            { color: childBlue ? '#7dd3fc' : '#fca5a5' },
                          ]}>
                          {childKids.length > 0
                            ? `▾ ${childKids.length} Sub-Unit${childKids.length === 1 ? '' : 's'}`
                            : '▸ Focus Leaf Unit'}
                        </Text>
                      </View>
                    </Pressable>
                  );
                })}
              </View>
            </View>
          ) : lineageSiblings.length > 0 ? (
            <View style={styles.siblingStripCard}>
              <Text style={styles.tierLabelTxt}>
                {`SIBLING SUB-UNITS UNDER ${byId.get(focusedUnit.parent_id || '')?.short || 'PARENT HQ'}`}
              </Text>
              <View style={styles.equipChipsWrap}>
                {lineageSiblings.map((sib) => (
                  <TacticalPillButton
                    key={sib.id}
                    label={`${sib.short} (${sib.bda_pct}%)`}
                    onPress={() => {
                      setLineageFocusId(sib.id);
                      setWireSelectedId(sib.id);
                    }}
                  />
                ))}
              </View>
            </View>
          ) : null}
        </View>
      ) : null}

      {/* ===================================================================== */}
      {/* MODE 2: WIRE CHART (FM 1-02.2 HYBRID LINE-AND-BLOCK SCHEMATIC)        */}
      {/* ===================================================================== */}
      {viewMode === 'WIRE' && wireRootUnit ? (
        <View style={styles.wireModeWrap}>
          <TacticalGlassView
            variant="regular"
            borderRadius={20}
            contentStyle={styles.wireStageCard}>
            {/* Top Compact Schematic Control Bar: Chart Root ▾ + ↑ Parent HQ + Legend */}
            <View style={styles.wireToolbar}>
              <View style={styles.wireToolbarLeft}>
                <Pressable
                  onPress={() => {
                    triggerHaptic('selection');
                    setRootPickerOpen((o) => !o);
                  }}
                  style={styles.chartRootSelectorBtn}>
                  <Text style={styles.chartRootKicker}>Chart Root:</Text>
                  <Text style={styles.chartRootValTxt}>{wireRootUnit.short}</Text>
                  <Text style={styles.chartRootCaret}>
                    {rootPickerOpen ? '▴' : '▾'}
                  </Text>
                </Pressable>

                {wireRootUnit.parent_id && byId.has(wireRootUnit.parent_id) ? (
                  <Pressable
                    onPress={() => {
                      const pid = wireRootUnit.parent_id!;
                      triggerHaptic('selection');
                      setWireRootId(pid);
                      setWireSelectedId(pid);
                      setRootPickerOpen(false);
                    }}
                    style={styles.parentHqBtn}>
                    <Text style={styles.parentHqBtnTxt}>
                      {`↑ ${byId.get(wireRootUnit.parent_id)?.short || 'Parent HQ'}`}
                    </Text>
                  </Pressable>
                ) : null}
              </View>

              <View style={styles.wireLegendRow}>
                <Text style={styles.wireLegendTxt}>
                  FM 1-02.2 · ── Organic   - - Attached/DS
                </Text>
              </View>
            </View>

            {/* Expandable Inline Chart Root Selector Menu */}
            {rootPickerOpen ? (
              <View style={styles.rootPickerMenu}>
                <Text style={styles.boxKicker}>
                  SELECT FORMATION ROOT FOR FM 1-02.2 WIRE CHART
                </Text>
                <View style={styles.equipChipsWrap}>
                  {wireRootCandidates.map((cand) => {
                    const cnt = (childrenByParent.get(cand.id) || []).length;
                    const isCur = cand.id === wireRootUnit.id;
                    return (
                      <TacticalPillButton
                        key={cand.id}
                        label={`${cand.short} [${getNatoEchelonAmplifier(cand.echelon)} · ${cnt}]`}
                        active={isCur}
                        onPress={() => {
                          setWireRootId(cand.id);
                          setWireSelectedId(cand.id);
                          setRootPickerOpen(false);
                        }}
                      />
                    );
                  })}
                </View>
              </View>
            ) : null}

            {/* Horizontal + Vertical Schematic Stage (Fits 100% full-width on 1440x900 Desktop, scrolls cleanly on 393px phone) */}
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator
              contentContainerStyle={{
                minWidth: '100%',
                paddingBottom: 6,
              }}>
              <View
                style={[
                  styles.wireSchematicCanvas,
                  {
                    minWidth: Math.max(
                      isWidescreen ? Math.min(width - 60, 1372) : 330,
                      wireDirectCols.length * (isWidescreen ? 148 : 162),
                    ),
                  },
                ]}>
                {/* TOP CENTERED ROOT COMMAND BLOCK */}
                <View style={styles.wireRootCenterWrap}>
                  <WireRootBlock
                    unit={wireRootUnit}
                    selected={wireSelectedUnit?.id === wireRootUnit.id}
                    subCount={wireDirectCols.length}
                    onPress={() => {
                      triggerHaptic('selection');
                      setWireSelectedId(wireRootUnit.id);
                    }}
                  />
                  {wireDirectCols.length > 0 ? (
                    <View
                      style={[
                        styles.wireRootTrunkDown,
                        {
                          backgroundColor:
                            wireRootUnit.faction === 'BLUE' ? '#38bdf8' : '#ef4444',
                        },
                      ]}
                    />
                  ) : null}
                </View>

                {/* HORIZONTAL DISTRIBUTION BUS BAR + BATTALION COLUMNS + VERTICAL COMPANY SPINES */}
                {wireDirectCols.length > 0 ? (
                  <View style={styles.wireColumnsRow}>
                    {wireDirectCols.map((colUnit, colIdx) => {
                      const colBlue = colUnit.faction === 'BLUE';
                      const wireColor = colBlue ? '#38bdf8' : '#ef4444';
                      const colSelected = wireSelectedUnit?.id === colUnit.id;
                      const colNonOrg = isNonOrganicRelation(colUnit.cmd_rel);
                      const colBda = getBdaTone(colUnit.bda_pct);
                      const spineSubs = childrenByParent.get(colUnit.id) || [];
                      const colRollup = allRollupByUnit.get(colUnit.id) || [];
                      const topPlat = colRollup[0]?.short_name;
                      const totalCols = wireDirectCols.length;

                      return (
                        <View key={colUnit.id} style={styles.wireColOuter}>
                          {/* Orthogonal Bus Connector Segment (Edge-to-Edge Zero-Drift Alignment) */}
                          <View style={styles.wireColBusHeader}>
                            {totalCols > 1 && colIdx > 0 ? (
                              <View
                                style={[
                                  styles.wireBusLeftHalf,
                                  { backgroundColor: wireColor },
                                ]}
                              />
                            ) : null}
                            {totalCols > 1 && colIdx < totalCols - 1 ? (
                              <View
                                style={[
                                  styles.wireBusRightHalf,
                                  { backgroundColor: wireColor },
                                ]}
                              />
                            ) : null}
                            <View
                              style={[
                                styles.wireBusDropCenter,
                                {
                                  borderLeftColor: colNonOrg ? '#fbbf24' : wireColor,
                                  borderStyle: colNonOrg ? 'dashed' : 'solid',
                                },
                              ]}
                            />
                          </View>

                          {/* Column Battalion / Direct Subordinate Block */}
                          <Pressable
                            onPress={() => {
                              triggerHaptic('selection');
                              setWireSelectedId(colUnit.id);
                            }}
                            style={({ pressed }) => [
                              styles.wireColBnCard,
                              {
                                borderColor: colSelected
                                  ? '#ffffff'
                                  : colNonOrg
                                    ? '#fbbf24'
                                    : colBlue
                                      ? 'rgba(56, 189, 248, 0.62)'
                                      : 'rgba(239, 68, 68, 0.62)',
                                borderStyle: colNonOrg ? 'dashed' : 'solid',
                                backgroundColor: colSelected
                                  ? colBlue
                                    ? 'rgba(14, 116, 144, 0.42)'
                                    : 'rgba(153, 27, 27, 0.44)'
                                  : 'rgba(14, 18, 26, 0.94)',
                              },
                              pressed && { opacity: 0.86 },
                            ]}>
                            <View style={styles.wireBlockTopRow}>
                              <NatoUnitSymbolSvg
                                faction={colUnit.faction}
                                echelon={colUnit.echelon}
                                branch={colUnit.branch}
                                cmdRel={colUnit.cmd_rel}
                                size="sm"
                              />
                              <View style={{ alignItems: 'flex-end', gap: 2 }}>
                                <Text
                                  style={[
                                    styles.wireBdaTxt,
                                    { color: colBda.textColor },
                                  ]}>
                                  {`${colUnit.bda_pct}%`}
                                </Text>
                                {colNonOrg ? (
                                  <Text style={styles.wireNonOrgTxt}>
                                    {colUnit.cmd_rel === 'ATTACHED' ? 'ATT' : colUnit.cmd_rel}
                                  </Text>
                                ) : null}
                              </View>
                            </View>
                            <Text style={styles.wireColBnTitle}>{colUnit.short}</Text>
                            {topPlat ? (
                              <Text style={styles.wireColBnSub} numberOfLines={1}>
                                {topPlat}
                              </Text>
                            ) : null}
                          </Pressable>

                          {/* VERTICAL LEFT-SPINE COMMAND WIRE -> COMPANIES / BATTERIES / PLATOONS */}
                          {spineSubs.length > 0 ? (
                            <View style={styles.wireSpineList}>
                              {spineSubs.map((sub, subIdx) => {
                                const isLastSub = subIdx === spineSubs.length - 1;
                                const subSelected = wireSelectedUnit?.id === sub.id;
                                const subNonOrg = isNonOrganicRelation(sub.cmd_rel);
                                const subBda = getBdaTone(sub.bda_pct);
                                const deeperKids = childrenByParent.get(sub.id) || [];

                                return (
                                  <View key={sub.id} style={styles.wireSpineItemRow}>
                                    {/* Vertical Left-Spine Trunk + Horizontal 10px Tick ├── / └── */}
                                    <View style={styles.wireSpineConnectorBox}>
                                      <View
                                        style={[
                                          styles.wireSpineVertTop,
                                          { backgroundColor: wireColor },
                                        ]}
                                      />
                                      {!isLastSub ? (
                                        <View
                                          style={[
                                            styles.wireSpineVertBottom,
                                            { backgroundColor: wireColor },
                                          ]}
                                        />
                                      ) : null}
                                      <View
                                        style={[
                                          styles.wireSpineHorizTick,
                                          {
                                            borderTopColor: subNonOrg
                                              ? '#fbbf24'
                                              : wireColor,
                                            borderStyle: subNonOrg ? 'dashed' : 'solid',
                                          },
                                        ]}
                                      />
                                    </View>

                                    {/* Company / Battery / Platoon Block */}
                                    <Pressable
                                      onPress={() => {
                                        triggerHaptic('selection');
                                        setWireSelectedId(sub.id);
                                      }}
                                      style={({ pressed }) => [
                                        styles.wireSubCard,
                                        {
                                          borderColor: subSelected
                                            ? '#ffffff'
                                            : subNonOrg
                                              ? '#fbbf24'
                                              : colBlue
                                                ? 'rgba(56, 189, 248, 0.42)'
                                                : 'rgba(239, 68, 68, 0.42)',
                                          borderStyle: subNonOrg ? 'dashed' : 'solid',
                                          backgroundColor: subSelected
                                            ? colBlue
                                              ? 'rgba(14, 116, 144, 0.44)'
                                              : 'rgba(153, 27, 27, 0.46)'
                                            : 'rgba(18, 22, 31, 0.92)',
                                        },
                                        pressed && { opacity: 0.86 },
                                      ]}>
                                      <View style={styles.wireBlockTopRow}>
                                        <NatoUnitSymbolSvg
                                          faction={sub.faction}
                                          echelon={sub.echelon}
                                          branch={sub.branch}
                                          cmdRel={sub.cmd_rel}
                                          size="sm"
                                        />
                                        <View style={styles.wireSubRightBadges}>
                                          <Text
                                            style={[
                                              styles.wireBdaTxt,
                                              { color: subBda.textColor },
                                            ]}>
                                            {`${sub.bda_pct}%`}
                                          </Text>
                                          {deeperKids.length > 0 ? (
                                            <Pressable
                                              onPress={() => {
                                                triggerHaptic('selection');
                                                setWireRootId(colUnit.id);
                                                setWireSelectedId(sub.id);
                                              }}
                                              style={styles.drillPlusPill}>
                                              <Text style={styles.drillPlusTxt}>
                                                {`+${deeperKids.length} ▾`}
                                              </Text>
                                            </Pressable>
                                          ) : null}
                                        </View>
                                      </View>

                                      <Text style={styles.wireSubTitle}>
                                        {sub.short}
                                      </Text>
                                      {subNonOrg ? (
                                        <Text style={styles.wireNonOrgTxt}>
                                          {sub.cmd_rel}
                                        </Text>
                                      ) : null}
                                    </Pressable>
                                  </View>
                                );
                              })}
                            </View>
                          ) : null}
                        </View>
                      );
                    })}
                  </View>
                ) : null}
              </View>
            </ScrollView>
          </TacticalGlassView>

          {/* SELECTED UNIT DOSSIER CARD BELOW WIRE CHART */}
          {wireSelectedUnit ? (
            <UnitHeroDossierCard
              unit={wireSelectedUnit}
              actor={actor}
              rollupEquipment={allRollupByUnit.get(wireSelectedUnit.id) || []}
              hasChildren={(childrenByParent.get(wireSelectedUnit.id) || []).length > 0}
              isWireInspector
              canPromoteToWireRoot={
                wireSelectedUnit.id !== wireRootUnit.id &&
                (childrenByParent.get(wireSelectedUnit.id) || []).length > 0
              }
              onPromoteToWireRoot={() => {
                triggerHaptic('selection');
                setWireRootId(wireSelectedUnit.id);
              }}
              onFocusInLineage={() => {
                triggerHaptic('selection');
                userOverrodeModeRef.current = true;
                _persistedOrbatUi.userOverrodeMode = true;
                setLineageFocusId(wireSelectedUnit.id);
                setViewMode('LINEAGE');
              }}
              onSelectVehicle={onSelectVehicle}
            />
          ) : null}
        </View>
      ) : null}

      {/* ===================================================================== */}
      {/* MODE 3: LIST (SEARCHABLE FLAT LIST + UNIT DOSSIER FALLBACK)           */}
      {/* ===================================================================== */}
      {viewMode === 'LIST' ? (
        <View style={styles.listColWrap}>
          {(trimmedQuery
            ? searchMatches.map((m) => m.unit)
            : sideUnits
          ).map((u) => {
            const isBlue = u.faction === 'BLUE';
            const bdaMeta = getBdaTone(u.bda_pct);
            return (
              <Pressable
                key={u.id}
                onPress={() => {
                  triggerHaptic('light');
                  onOpenListDossier(u.id);
                }}>
                <TacticalGlassView
                  variant="regular"
                  interactive
                  borderRadius={18}
                  contentStyle={styles.flatListRow}>
                  <NatoUnitSymbolSvg
                    faction={u.faction}
                    echelon={u.echelon}
                    branch={u.branch}
                    cmdRel={u.cmd_rel}
                    size="md"
                  />
                  <View style={{ flex: 1, gap: 3 }}>
                    <Text style={styles.flatRowTitle}>
                      {`${u.short} (${formatEchelonHuman(u.echelon)})`}
                    </Text>
                    <Text style={styles.flatRowSub} numberOfLines={2}>
                      {`${u.name} · ${u.wff.replace(/_/g, ' ')}`}
                    </Text>
                  </View>
                  <View style={{ alignItems: 'flex-end', gap: 4 }}>
                    <TacticalBadge
                      label={`BDA ${u.bda_pct}%`}
                      tone={isBlue ? 'cyan' : bdaMeta.tone}
                    />
                  </View>
                </TacticalGlassView>
              </Pressable>
            );
          })}
        </View>
      ) : null}
    </View>
  );
}

function WireRootBlock({
  unit,
  selected,
  subCount,
  onPress,
}: {
  unit: OrbatNodeRecord;
  selected: boolean;
  subCount: number;
  onPress: () => void;
}) {
  const isBlue = unit.faction === 'BLUE';
  const bdaMeta = getBdaTone(unit.bda_pct);

  return (
    <Pressable
      onPress={onPress}
      style={({ pressed }) => [
        styles.wireRootCard,
        {
          borderColor: selected
            ? '#ffffff'
            : isBlue
              ? '#38bdf8'
              : '#ef4444',
          backgroundColor: selected
            ? isBlue
              ? 'rgba(14, 116, 144, 0.45)'
              : 'rgba(153, 27, 27, 0.45)'
            : 'rgba(14, 18, 26, 0.96)',
        },
        pressed && { opacity: 0.88 },
      ]}>
      <NatoUnitSymbolSvg
        faction={unit.faction}
        echelon={unit.echelon}
        branch={unit.branch}
        cmdRel={unit.cmd_rel}
        size="md"
      />
      <View style={{ flex: 1, gap: 2 }}>
        <Text style={styles.wireRootTitle}>{unit.short}</Text>
        <Text style={styles.wireRootSub}>
          {`${formatEchelonHuman(unit.echelon)} · ${subCount} Direct Sub-Units`}
        </Text>
      </View>
      <View
        style={[
          styles.bdaPill,
          {
            backgroundColor: bdaMeta.bgTint,
            borderColor: bdaMeta.barColor,
          },
        ]}>
        <Text style={[styles.bdaPillTxt, { color: bdaMeta.textColor }]}>
          {`${unit.bda_pct}%`}
        </Text>
      </View>
    </Pressable>
  );
}

function UnitHeroDossierCard({
  unit,
  actor,
  rollupEquipment,
  hasChildren,
  isWireInspector = false,
  canPromoteToWireRoot = false,
  onPromoteToWireRoot,
  onFocusInLineage,
  onOpenInWireChart,
  onSelectVehicle,
}: {
  unit: OrbatNodeRecord;
  actor: ThreatActorId;
  rollupEquipment: OrbatEquipmentEntry[];
  hasChildren: boolean;
  isWireInspector?: boolean;
  canPromoteToWireRoot?: boolean;
  onPromoteToWireRoot?: () => void;
  onFocusInLineage?: () => void;
  onOpenInWireChart?: () => void;
  onSelectVehicle: (vehicleId: string) => void;
}) {
  const isBlue = unit.faction === 'BLUE';
  const bdaMeta = getBdaTone(unit.bda_pct);
  const nonOrg = isNonOrganicRelation(unit.cmd_rel);
  const displayEquipment =
    !hasChildren && unit.equipment?.length ? unit.equipment : rollupEquipment;
  const equipKicker =
    !hasChildren && unit.equipment?.length
      ? 'ORGANIC EQUIPMENT (TAP PLATFORM FOR VISMOD DOSSIER)'
      : hasChildren && rollupEquipment.length > 0
        ? 'FORMATION COMBAT SLANT & EQUIPMENT (TAP FOR VISMOD DOSSIER)'
        : 'ORGANIC EQUIPMENT (TAP PLATFORM FOR VISMOD DOSSIER)';

  return (
    <View
      style={[
        styles.heroCard,
        {
          borderColor: isBlue ? '#38bdf8' : '#ef4444',
        },
      ]}>
      <View style={styles.heroHeaderRow}>
        <NatoUnitSymbolSvg
          faction={unit.faction}
          echelon={unit.echelon}
          branch={unit.branch}
          cmdRel={unit.cmd_rel}
          size="lg"
        />
        <View style={{ flex: 1, gap: 4 }}>
          <Text style={styles.heroKickerTxt}>
            {isWireInspector
              ? 'SELECTED WIRE CHART UNIT DOSSIER'
              : 'TIER 2 · FOCUSED COMMAND FORMATION'}
          </Text>
          <Text style={styles.heroTitleTxt}>{unit.name}</Text>
          <Text style={styles.heroMetaTxt}>
            {`${formatEchelonHuman(unit.echelon)} · ${unit.wff.replace(/_/g, ' ')} · ${unit.cmd_rel}`}
            {nonOrg ? ' (NON-ORGANIC)' : ''}
          </Text>
        </View>
      </View>

      {/* Visual BDA % Health Bar */}
      <View style={styles.bdaBarBox}>
        <View style={styles.bdaBarLabelRow}>
          <Text style={styles.bdaBarKicker}>CAMPAIGN BDA COMBAT STRENGTH</Text>
          <Text style={[styles.bdaBarPctTxt, { color: bdaMeta.textColor }]}>
            {`${unit.bda_pct}% (${unit.auth_pct}% AUTH)`}
          </Text>
        </View>
        <View style={styles.bdaTrack}>
          <View
            style={[
              styles.bdaFill,
              {
                width: `${Math.max(4, Math.min(100, unit.bda_pct))}%`,
                backgroundColor: bdaMeta.barColor,
              },
            ]}
          />
        </View>
      </View>

      {/* Doctrinal Notes */}
      {unit.notes ? (
        <View style={styles.notesBox}>
          <Text style={styles.notesTxt}>{unit.notes}</Text>
        </View>
      ) : null}

      {/* Clickable Organic / Formation Equipment Chips -> Vehicle Vismod Dossier */}
      {displayEquipment.length > 0 ? (
        <View style={styles.equipBox}>
          <Text style={styles.boxKicker}>{equipKicker}</Text>
          <View style={styles.equipChipsWrap}>
            {displayEquipment.map((eq) => (
              <Pressable
                key={eq.vehicle_id}
                onPress={() => {
                  triggerHaptic('selection');
                  onSelectVehicle(eq.vehicle_id);
                }}
                style={({ pressed }) => [
                  styles.equipChip,
                  {
                    borderColor: isBlue
                      ? 'rgba(56, 189, 248, 0.55)'
                      : 'rgba(248, 113, 113, 0.55)',
                  },
                  pressed && { opacity: 0.84, transform: [{ scale: 0.98 }] },
                ]}>
                <Text style={styles.equipChipTxt}>
                  {`${eq.short_name}: ${eq.qty_cur}/${eq.qty_auth} →`}
                </Text>
              </Pressable>
            ))}
          </View>
        </View>
      ) : null}

      {/* Action Buttons: Wargame in COFM + Mode Cross-Jump */}
      <View style={styles.heroActionsRow}>
        <TacticalPillButton
          label="⚔ Wargame in COFM →"
          ember
          onPress={() => launchCofmForOrbatUnit(unit, actor)}
          style={{ flex: 1 }}
        />
        {isWireInspector && onFocusInLineage ? (
          <TacticalPillButton
            label="Focus in Lineage ▾"
            onPress={onFocusInLineage}
          />
        ) : null}
        {isWireInspector && canPromoteToWireRoot && onPromoteToWireRoot ? (
          <TacticalPillButton
            label="Drill Root Here ▾"
            onPress={onPromoteToWireRoot}
          />
        ) : null}
        {!isWireInspector && onOpenInWireChart ? (
          <TacticalPillButton
            label="Wire Chart →"
            onPress={onOpenInWireChart}
          />
        ) : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  rootWrap: {
    width: '100%',
    maxWidth: '100%',
    gap: 10,
  },
  controlBar: {
    padding: 8,
    gap: 8,
  },
  controlBarRowDesktop: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  segTrack: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: 'rgba(12, 14, 18, 0.62)',
    borderRadius: 13,
    padding: 3,
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.18)',
    gap: 4,
  },
  segOption: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 7.5,
    paddingHorizontal: 8,
    borderRadius: 10,
    gap: 5,
  },
  segOptionActive: {
    backgroundColor: 'rgba(234, 88, 12, 0.36)',
    borderWidth: 1,
    borderColor: 'rgba(251, 146, 60, 0.76)',
  },
  segOptionRedActive: {
    backgroundColor: 'rgba(220, 38, 38, 0.32)',
    borderWidth: 1,
    borderColor: 'rgba(248, 113, 113, 0.78)',
  },
  segOptionBlueActive: {
    backgroundColor: 'rgba(2, 132, 199, 0.34)',
    borderWidth: 1,
    borderColor: 'rgba(56, 189, 248, 0.82)',
  },
  segOptionTxt: {
    color: '#d6d0c4',
    fontSize: 12.5,
    fontWeight: '700',
  },
  segOptionTxtActive: {
    color: '#ffffff',
    fontWeight: '800',
  },
  segOptionTxtRedActive: {
    color: '#fee2e2',
    fontWeight: '800',
  },
  segOptionTxtBlueActive: {
    color: '#e0f2fe',
    fontWeight: '800',
  },
  factionDot: {
    width: 7,
    height: 7,
    borderRadius: 3.5,
  },
  searchJumpCard: {
    padding: 12,
    gap: 8,
  },
  searchJumpHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  clearSearchBtn: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 10,
    backgroundColor: 'rgba(255, 255, 255, 0.12)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.25)',
  },
  clearSearchTxt: {
    color: '#ffffff',
    fontSize: 12,
    fontWeight: '800',
  },
  emptySearchTxt: {
    color: '#e2dcd0',
    fontSize: 13,
  },
  searchHitsCol: {
    gap: 6,
  },
  searchHitRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderRadius: 12,
    backgroundColor: 'rgba(14, 18, 26, 0.86)',
    borderWidth: 1,
    gap: 10,
  },
  searchHitTitle: {
    color: '#ffffff',
    fontSize: 13.5,
    fontWeight: '800',
  },
  searchHitSub: {
    color: '#cbd5e1',
    fontSize: 12.2,
  },
  miniPillTxt: {
    fontSize: 12,
    fontWeight: '800',
  },
  jumpCueTxt: {
    color: '#7dd3fc',
    fontSize: 12,
    fontWeight: '800',
  },
  lineageStage: {
    width: '100%',
    maxWidth: '100%',
    gap: 0,
  },
  ancestorSpineWrap: {
    width: '100%',
    alignItems: 'stretch',
  },
  topHqBanner: {
    marginBottom: 6,
  },
  tierLabelTxt: {
    color: '#93c5fd',
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 0.35,
    marginBottom: 6,
  },
  ancestorItemWrap: {
    width: '100%',
    alignItems: 'center',
  },
  ancestorCard: {
    width: '100%',
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 14,
    backgroundColor: 'rgba(15, 20, 29, 0.92)',
    borderWidth: 1.5,
    gap: 10,
  },
  ancestorTitle: {
    color: '#ffffff',
    fontSize: 13.8,
    fontWeight: '800',
  },
  ancestorSub: {
    color: '#cbd5e1',
    fontSize: 12.2,
  },
  centerTrunkWire: {
    width: 2,
    height: 12,
  },
  centerTrunkWireTall: {
    width: 2,
    height: 14,
  },
  heroCard: {
    width: '100%',
    padding: 14,
    borderRadius: 18,
    backgroundColor: 'rgba(14, 19, 28, 0.95)',
    borderWidth: 2,
    gap: 11,
  },
  heroHeaderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  heroKickerTxt: {
    color: '#7dd3fc',
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 0.35,
  },
  heroTitleTxt: {
    color: '#ffffff',
    fontSize: 17.5,
    fontWeight: '800',
    lineHeight: 22.5,
  },
  heroMetaTxt: {
    color: '#d6d0c4',
    fontSize: 12.3,
    fontWeight: '700',
  },
  bdaBarBox: {
    padding: 10,
    borderRadius: 12,
    backgroundColor: 'rgba(255, 255, 255, 0.05)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.14)',
    gap: 6,
  },
  bdaBarLabelRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  bdaBarKicker: {
    color: '#cbd5e1',
    fontSize: 12,
    fontWeight: '800',
  },
  bdaBarPctTxt: {
    fontSize: 12.5,
    fontWeight: '800',
  },
  bdaTrack: {
    width: '100%',
    height: 8,
    borderRadius: 4,
    backgroundColor: 'rgba(255, 255, 255, 0.14)',
    overflow: 'hidden',
  },
  bdaFill: {
    height: '100%',
    borderRadius: 4,
  },
  notesBox: {
    padding: 10,
    borderRadius: 12,
    backgroundColor: 'rgba(0, 0, 0, 0.28)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.14)',
  },
  notesTxt: {
    color: '#f5f0e6',
    fontSize: 13.4,
    lineHeight: 19.2,
  },
  equipBox: {
    gap: 7,
  },
  boxKicker: {
    color: '#7dd3fc',
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 0.3,
  },
  equipChipsWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
  },
  equipChip: {
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 10,
    backgroundColor: 'rgba(255, 255, 255, 0.08)',
    borderWidth: 1,
  },
  equipChipTxt: {
    color: '#ffffff',
    fontSize: 12.3,
    fontWeight: '700',
  },
  heroActionsRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 8,
  },
  tier3Wrap: {
    width: '100%',
  },
  orthogonalFanHeader: {
    width: '100%',
    alignItems: 'center',
    marginBottom: 6,
  },
  horizontalBusBar: {
    width: '82%',
    height: 2,
  },
  busTicksRow: {
    width: '82%',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 6,
  },
  busTickDown: {
    width: 2,
    height: 10,
  },
  tier3HeaderTxt: {
    flex: 1,
    textAlign: 'center',
    color: '#cbd5e1',
    fontSize: 12,
    fontWeight: '800',
    paddingTop: 4,
  },
  subGrid: {
    width: '100%',
    gap: 8,
  },
  subGridMultiCol: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
  },
  subCard: {
    padding: 11,
    borderRadius: 15,
    backgroundColor: 'rgba(15, 20, 29, 0.92)',
    borderWidth: 1.6,
    gap: 7,
  },
  subCardTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 9,
  },
  subTitleRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 6,
  },
  subCardTitle: {
    color: '#ffffff',
    fontSize: 14,
    fontWeight: '800',
  },
  cmdRelTag: {
    paddingHorizontal: 6,
    paddingVertical: 1.5,
    borderRadius: 6,
    backgroundColor: 'rgba(245, 158, 11, 0.24)',
    borderWidth: 1,
    borderColor: '#fbbf24',
  },
  cmdRelTagTxt: {
    color: '#fde68a',
    fontSize: 12,
    fontWeight: '800',
  },
  subCardMeta: {
    color: '#cbd5e1',
    fontSize: 12,
    fontWeight: '600',
  },
  subCardEquipTxt: {
    color: '#e5dfd3',
    fontSize: 12.4,
    lineHeight: 17.4,
  },
  subCardFooter: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'flex-end',
  },
  drillIndicatorTxt: {
    fontSize: 12.2,
    fontWeight: '800',
  },
  bdaPill: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 9,
    borderWidth: 1,
  },
  bdaPillTxt: {
    fontSize: 12,
    fontWeight: '800',
  },
  siblingStripCard: {
    marginTop: 10,
    padding: 12,
    borderRadius: 15,
    backgroundColor: 'rgba(15, 20, 29, 0.88)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.18)',
    gap: 6,
  },
  // --- WIRE CHART STYLES ---
  wireModeWrap: {
    width: '100%',
    maxWidth: '100%',
    gap: 10,
  },
  wireStageCard: {
    padding: 12,
    gap: 10,
  },
  wireToolbar: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  wireToolbarLeft: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 8,
  },
  chartRootSelectorBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 11,
    paddingVertical: 7,
    borderRadius: 11,
    backgroundColor: 'rgba(12, 16, 24, 0.88)',
    borderWidth: 1,
    borderColor: 'rgba(125, 211, 252, 0.55)',
    gap: 6,
  },
  chartRootKicker: {
    color: '#93c5fd',
    fontSize: 12,
    fontWeight: '700',
  },
  chartRootValTxt: {
    color: '#ffffff',
    fontSize: 12.8,
    fontWeight: '800',
  },
  chartRootCaret: {
    color: '#7dd3fc',
    fontSize: 12.5,
    fontWeight: '800',
  },
  parentHqBtn: {
    paddingHorizontal: 10,
    paddingVertical: 7,
    borderRadius: 11,
    backgroundColor: 'rgba(255, 255, 255, 0.10)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.28)',
  },
  parentHqBtnTxt: {
    color: '#ffffff',
    fontSize: 12.3,
    fontWeight: '800',
  },
  wireLegendRow: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  wireLegendTxt: {
    color: '#cbd5e1',
    fontSize: 12,
    fontWeight: '700',
  },
  rootPickerMenu: {
    padding: 10,
    borderRadius: 13,
    backgroundColor: 'rgba(10, 14, 22, 0.94)',
    borderWidth: 1,
    borderColor: 'rgba(125, 211, 252, 0.36)',
    gap: 8,
  },
  wireSchematicCanvas: {
    width: '100%',
    alignItems: 'stretch',
    paddingTop: 4,
  },
  wireRootCenterWrap: {
    alignItems: 'center',
  },
  wireRootCard: {
    flexDirection: 'row',
    alignItems: 'center',
    minWidth: 260,
    maxWidth: 480,
    paddingHorizontal: 14,
    paddingVertical: 9,
    borderRadius: 13,
    borderWidth: 2,
    gap: 10,
  },
  wireRootTitle: {
    color: '#ffffff',
    fontSize: 14.5,
    fontWeight: '800',
  },
  wireRootSub: {
    color: '#cbd5e1',
    fontSize: 12,
    fontWeight: '600',
  },
  wireRootTrunkDown: {
    width: 2,
    height: 16,
  },
  wireColumnsRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    width: '100%',
  },
  wireColOuter: {
    flex: 1,
    minWidth: 146,
    paddingHorizontal: 3,
  },
  wireColBusHeader: {
    width: '100%',
    height: 16,
    position: 'relative',
  },
  wireBusLeftHalf: {
    position: 'absolute',
    top: 0,
    left: -3,
    right: '50%',
    height: 2,
  },
  wireBusRightHalf: {
    position: 'absolute',
    top: 0,
    left: '50%',
    right: -3,
    height: 2,
  },
  wireBusDropCenter: {
    position: 'absolute',
    top: 0,
    bottom: 0,
    left: '50%',
    marginLeft: -1,
    width: 0,
    borderLeftWidth: 2,
  },
  wireColBnCard: {
    width: '100%',
    padding: 8,
    borderRadius: 11,
    borderWidth: 1.8,
    gap: 4,
  },
  wireBlockTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 4,
  },
  wireBdaTxt: {
    fontSize: 12,
    fontWeight: '800',
  },
  wireNonOrgTxt: {
    color: '#fcd34d',
    fontSize: 12,
    fontWeight: '800',
  },
  wireColBnTitle: {
    color: '#ffffff',
    fontSize: 12.6,
    fontWeight: '800',
    lineHeight: 16.5,
  },
  wireColBnSub: {
    color: '#cbd5e1',
    fontSize: 12,
  },
  wireSpineList: {
    width: '100%',
    paddingLeft: 5,
  },
  wireSpineItemRow: {
    flexDirection: 'row',
    alignItems: 'stretch',
    width: '100%',
  },
  wireSpineConnectorBox: {
    width: 12,
    position: 'relative',
  },
  wireSpineVertTop: {
    position: 'absolute',
    left: 0,
    top: 0,
    height: 24,
    width: 2,
  },
  wireSpineVertBottom: {
    position: 'absolute',
    left: 0,
    top: 24,
    bottom: 0,
    width: 2,
  },
  wireSpineHorizTick: {
    position: 'absolute',
    left: 0,
    top: 23,
    width: 12,
    height: 0,
    borderTopWidth: 2,
  },
  wireSubCard: {
    flex: 1,
    marginTop: 6,
    paddingHorizontal: 7,
    paddingVertical: 6,
    borderRadius: 9,
    borderWidth: 1.5,
    gap: 3,
  },
  wireSubRightBadges: {
    alignItems: 'flex-end',
    gap: 3,
  },
  wireSubTitle: {
    color: '#f8fafc',
    fontSize: 12.2,
    fontWeight: '800',
    lineHeight: 16,
  },
  drillPlusPill: {
    paddingHorizontal: 5,
    paddingVertical: 1.5,
    borderRadius: 6,
    backgroundColor: 'rgba(125, 211, 252, 0.20)',
    borderWidth: 1,
    borderColor: 'rgba(125, 211, 252, 0.55)',
  },
  drillPlusTxt: {
    color: '#bae6fd',
    fontSize: 12,
    fontWeight: '800',
  },
  // --- LIST FALLBACK STYLES ---
  listColWrap: {
    width: '100%',
    gap: 8,
  },
  flatListRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 12,
    paddingVertical: 10,
    gap: 10,
  },
  flatRowTitle: {
    color: '#ffffff',
    fontSize: 14.5,
    fontWeight: '800',
  },
  flatRowSub: {
    color: '#e2dcd0',
    fontSize: 12.5,
  },
});
