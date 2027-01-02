import { BlurView } from 'expo-blur';
import {
  GlassContainer,
  GlassView,
  isLiquidGlassAvailable,
  type GlassColorScheme,
  type GlassStyle,
} from 'expo-glass-effect';
import * as Haptics from 'expo-haptics';
import { Image } from 'expo-image';
import { LinearGradient } from 'expo-linear-gradient';
import React, { useEffect, useState } from 'react';
import {
  Platform,
  Pressable,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
  type StyleProp,
  type TextStyle,
  type ViewStyle,
} from 'react-native';
import Svg, { Line, Path, Text as SvgText } from 'react-native-svg';

import { openThreatActorGate, useThreatActor } from '@/data/s2Store';

/**
 * Runtime check: True on iOS 26+ where UIKit UIGlassEffect Liquid Glass is active.
 * Automatically falls back to Smoked-Crystal BlurView + specular rim on Android, iOS < 26, and Web.
 */
export const HAS_NATIVE_APPLE_LIQUID_GLASS: boolean =
  Platform.OS === 'ios' &&
  (() => {
    try {
      return Boolean(isLiquidGlassAvailable());
    } catch {
      return false;
    }
  })();

/**
 * Live tunable iOS 26 UIGlassEffect preset:
 * - 'crystal' (Default): Exact 1:1 match with iOS 26 `<NativeTabs>` (`UITabBar`) — `regular` style,
 *   `colorScheme="auto"`, `tintColor={undefined}`, glowing white crystal specular rim, warm pearl refraction.
 * - 'clear': Ultra-transparent optical lens (`glassEffectStyle="clear"`, `colorScheme="auto"`, untinted)
 *   where contour lines bend directly across the bevelled lens interior.
 * - 'smoked': Darker smoked charcoal glass (`colorScheme="dark"`, subtle dark tint).
 */
export type AppleGlassMode = 'crystal' | 'clear' | 'smoked';

let currentAppleGlassMode: AppleGlassMode = 'crystal';
const glassModeListeners = new Set<(mode: AppleGlassMode) => void>();

export function getAppleGlassMode(): AppleGlassMode {
  return currentAppleGlassMode;
}

export function setAppleGlassMode(mode: AppleGlassMode) {
  currentAppleGlassMode = mode;
  glassModeListeners.forEach((fn) => fn(mode));
}

export function useAppleGlassMode(): [AppleGlassMode, (m: AppleGlassMode) => void] {
  const [mode, setMode] = useState<AppleGlassMode>(currentAppleGlassMode);
  useEffect(() => {
    glassModeListeners.add(setMode);
    return () => {
      glassModeListeners.delete(setMode);
    };
  }, []);
  return [mode, setAppleGlassMode];
}

/**
 * Subtle 0.75pt optical backing shadow for white typography inside untinted Crystal/Clear Liquid Glass
 * floating over bright 940m Fort Irwin desert flats in iOS Light Mode.
 */
export const CRYSTAL_TEXT_SHADOW: TextStyle = HAS_NATIVE_APPLE_LIQUID_GLASS
  ? {
      textShadowColor: 'rgba(26, 21, 16, 0.46)',
      textShadowOffset: { width: 0, height: 0.75 },
      textShadowRadius: 2.2,
    }
  : {};

export type TacticalHapticKind =
  | 'selection'
  | 'light'
  | 'medium'
  | 'heavy'
  | 'success'
  | 'warning'
  | 'error';

const _hapticLastFiredByKind: Record<TacticalHapticKind, number> = {
  selection: 0,
  light: 0,
  medium: 0,
  heavy: 0,
  success: 0,
  warning: 0,
  error: 0,
};

export function triggerHaptic(
  kind: TacticalHapticKind = 'selection',
  minIntervalMs = 42,
): void {
  const safeKind: TacticalHapticKind =
    kind in _hapticLastFiredByKind ? kind : 'selection';
  const now = Date.now();
  const throttleMs = Math.max(0, Number.isFinite(minIntervalMs) ? minIntervalMs : 42);
  if (now - _hapticLastFiredByKind[safeKind] < throttleMs) {
    return;
  }
  _hapticLastFiredByKind[safeKind] = now;

  try {
    if (Platform.OS === 'web') {
      if (typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function') {
        navigator.vibrate(12);
      }
      return;
    }

    if (Platform.OS === 'ios' || Platform.OS === 'android') {
      let pending: Promise<void> | undefined;
      switch (safeKind) {
        case 'selection':
          pending = Haptics.selectionAsync();
          break;
        case 'light':
          pending = Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
          break;
        case 'medium':
          pending = Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);
          break;
        case 'heavy':
          pending = Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Heavy);
          break;
        case 'success':
          pending = Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
          break;
        case 'warning':
          pending = Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning);
          break;
        case 'error':
          pending = Haptics.notificationAsync(Haptics.NotificationFeedbackType.Error);
          break;
      }
      pending?.catch(() => {});
    }
  } catch {
    // Ignore on simulator/web without haptics engine
  }
}

export interface TacticalGlassClusterProps {
  spacing?: number;
  /**
   * Only enable UIGlassContainerEffect metaball merging when pills sit on a single horizontal axis
   * with gap > spacing. Stacking multi-row HUDs inside one GlassContainer causes faint metaball
   * webbing across row gaps.
   */
  merge?: boolean;
  style?: StyleProp<ViewStyle>;
  children: React.ReactNode;
}

export function TacticalGlassCluster({
  spacing = 6,
  merge = false,
  style,
  children,
}: TacticalGlassClusterProps) {
  if (HAS_NATIVE_APPLE_LIQUID_GLASS && merge) {
    return (
      <GlassContainer spacing={spacing} style={style}>
        {children}
      </GlassContainer>
    );
  }
  return <View style={style}>{children}</View>;
}

export type TacticalGlassVariant =
  | 'regular'
  | 'crystal'
  | 'clear'
  | 'ember'
  | 'active'
  | 'well'
  | 'sheet'
  | 'header';

export interface TacticalGlassViewProps {
  variant?: TacticalGlassVariant;
  interactive?: boolean;
  /**
   * CRITICAL FOR iOS 26 UIGlassEffect:
   * Never pass `999`! `expo-glass-effect` forwards `borderRadius` directly into
   * `UICornerRadius(floatLiteral: radius)`, so `999` on a 38pt pill tears UIKit's Metal SDF
   * refraction map into vertical stripes. Always keep `borderRadius <= height / 2` (e.g. 18..25).
   */
  borderRadius?: number;
  style?: StyleProp<ViewStyle>;
  contentStyle?: StyleProp<ViewStyle>;
  children: React.ReactNode;
}

export function TacticalGlassView({
  variant = 'regular',
  interactive = false,
  borderRadius = 22,
  style,
  contentStyle,
  children,
}: TacticalGlassViewProps) {
  const [glassMode] = useAppleGlassMode();
  // Clamp radius strictly to <= 26 on native iOS 26 so UICornerRadius never tears the SDF normal map
  const safeRadius = Math.min(26, Math.max(8, borderRadius));

  if (HAS_NATIVE_APPLE_LIQUID_GLASS) {
    const isReadingSheet = variant === 'sheet';
    const isCrystalChrome =
      variant === 'crystal' ||
      variant === 'clear' ||
      (variant === 'regular' && interactive);

    let gStyle: GlassStyle = 'regular';
    let scheme: GlassColorScheme = 'auto';
    let tint: string | undefined = undefined;

    if (variant === 'ember') {
      gStyle = 'regular';
      scheme = glassMode === 'smoked' ? 'dark' : 'auto';
      tint = 'rgba(234, 88, 12, 0.64)';
    } else if (variant === 'active') {
      gStyle = glassMode === 'clear' ? 'clear' : 'regular';
      scheme = glassMode === 'smoked' ? 'dark' : 'auto';
      tint = 'rgba(234, 88, 12, 0.34)';
    } else if (variant === 'header') {
      // Smoked-crystal top navigation header: preserves UIGlassEffect specular rim & refraction
      // while attenuating bright white 21pt titles scrolling underneath so subtitle text never double-exposes!
      gStyle = 'regular';
      scheme = 'dark';
      tint = 'rgba(26, 22, 18, 0.46)';
    } else if (isReadingSheet) {
      // Multi-paragraph sheets over bright daytime desert sand keep dark contrast so cyan/cream body text stays >= 7:1
      gStyle = 'regular';
      scheme = 'dark';
      tint = 'rgba(22, 19, 16, 0.28)';
    } else if (isCrystalChrome) {
      // Exact match to iOS 26 <NativeTabs> (UITabBar): untinted + colorScheme="auto" produces the luminous
      // white crystal specular rim and pure warm refraction instead of a muddy dark-rimmed frosted box!
      if (variant === 'clear' || glassMode === 'clear') {
        gStyle = 'clear';
        scheme = 'auto';
        tint = undefined;
      } else if (glassMode === 'smoked') {
        gStyle = 'regular';
        scheme = 'dark';
        tint = 'rgba(22, 19, 16, 0.22)';
      } else {
        gStyle = 'regular';
        scheme = 'auto';
        tint = undefined;
      }
    } else if (variant === 'well') {
      gStyle = 'clear';
      scheme = 'dark';
      tint = 'rgba(22, 19, 16, 0.16)';
    } else {
      // Study cards over dark DesertTopoBackdrop (#2c251d): auto/untinted gives crisp white specular crystal rim!
      gStyle = glassMode === 'clear' ? 'clear' : 'regular';
      scheme = glassMode === 'smoked' ? 'dark' : 'auto';
      tint = glassMode === 'smoked' ? 'rgba(22, 19, 16, 0.20)' : undefined;
    }

    return (
      <GlassView
        glassEffectStyle={gStyle}
        isInteractive={interactive}
        colorScheme={scheme}
        tintColor={tint}
        style={[
          {
            borderRadius: safeRadius,
            borderCurve: 'continuous',
          },
          style,
        ]}>
        <View style={contentStyle}>{children}</View>
      </GlassView>
    );
  }

  // Android / iOS < 26 / Web Smoked-Crystal Fallback
  const gradColors: readonly [string, string, string] =
    variant === 'ember'
      ? ['rgba(244, 102, 40, 0.94)', 'rgba(214, 68, 16, 0.90)', 'rgba(182, 48, 10, 0.96)']
      : variant === 'active'
        ? ['rgba(146, 64, 24, 0.84)', 'rgba(88, 40, 18, 0.80)', 'rgba(62, 30, 14, 0.88)']
        : variant === 'header'
        ? ['rgba(44, 38, 32, 0.94)', 'rgba(28, 24, 20, 0.92)', 'rgba(20, 17, 14, 0.95)']
        : variant === 'well'
          ? ['rgba(46, 41, 35, 0.80)', 'rgba(28, 25, 21, 0.76)', 'rgba(20, 18, 15, 0.84)']
          : ['rgba(52, 46, 39, 0.80)', 'rgba(30, 27, 23, 0.76)', 'rgba(20, 18, 15, 0.84)'];

  const borderCol =
    variant === 'ember' || variant === 'active'
      ? 'rgba(251, 146, 60, 0.82)'
      : variant === 'header'
        ? 'rgba(255, 255, 255, 0.46)'
        : variant === 'well'
          ? 'rgba(255, 255, 255, 0.26)'
          : 'rgba(255, 255, 255, 0.42)';

  return (
    <View
      style={[
        {
          borderRadius: safeRadius,
          overflow: 'hidden',
          borderWidth: 1,
          borderColor: borderCol,
          shadowColor: '#090807',
          shadowOpacity: 0.34,
          shadowRadius: 16,
          shadowOffset: { width: 0, height: 8 },
          elevation: 6,
        },
        style,
      ]}>
      <BlurView
        intensity={variant === 'well' ? 32 : variant === 'header' ? 72 : 58}
        tint="dark"
        blurMethod="dimezisBlurViewSdk31Plus"
        style={StyleSheet.absoluteFill}
      />
      <LinearGradient
        colors={gradColors}
        start={{ x: 0.2, y: 0 }}
        end={{ x: 0.5, y: 1 }}
        style={StyleSheet.absoluteFill}
      />
      <View
        pointerEvents="none"
        style={{
          position: 'absolute',
          top: 0,
          left: 1,
          right: 1,
          height: 1,
          backgroundColor: 'rgba(255, 255, 255, 0.46)',
        }}
      />
      <View style={[{ zIndex: 2 }, contentStyle]}>{children}</View>
    </View>
  );
}

export interface SegmentedGlassItem {
  id: string;
  label: string;
  flex?: number;
  active?: boolean;
  accentDot?: boolean;
  hapticKind?: TacticalHapticKind;
  onPress: () => void;
}

/**
 * Single Unified Segmented Apple Liquid Glass Capsule (matching iOS 26 UITabBar & v43 Workbench Bar 1:1).
 * Uses borderless recessed active pill wells (`rgba(36, 30, 24, 0.38)`) inside an untinted interactive
 * Crystal capsule — identical to `<NativeTabs>` (`UITabBar`).
 */
export function TacticalSegmentedGlassBar({
  items,
  compact = false,
  borderRadius = 20,
  style,
}: {
  items: SegmentedGlassItem[];
  compact?: boolean;
  borderRadius?: number;
  style?: StyleProp<ViewStyle>;
}) {
  return (
    <TacticalGlassView
      variant="crystal"
      interactive
      borderRadius={borderRadius}
      style={style}
      contentStyle={[styles.segBarInner, compact && styles.segBarInnerCompact]}>
      {items.map((item) => (
        <Pressable
          key={item.id}
          onPress={() => {
            triggerHaptic(item.hapticKind ?? 'selection');
            item.onPress();
          }}
          style={({ pressed }) => [
            styles.segBtn,
            compact && styles.segBtnCompact,
            item.flex !== undefined && { flex: item.flex },
            item.active && styles.segBtnActive,
            pressed && { backgroundColor: 'rgba(36, 30, 24, 0.22)' },
          ]}>
          {item.accentDot ? <View style={styles.segLiveDot} /> : null}
          <Text
            style={[
              styles.segTxt,
              compact && styles.segTxtCompact,
              item.active && styles.segTxtActive,
            ]}
            numberOfLines={1}>
            {item.label}
          </Text>
        </Pressable>
      ))}
    </TacticalGlassView>
  );
}

export type BadgeTone = 'cyan' | 'amber' | 'crimson' | 'emerald' | 'purple' | 'neutral';

const TONE_MAP: Record<BadgeTone, { bg: string; border: string; text: string }> = {
  cyan: { bg: 'rgba(56, 189, 248, 0.20)', border: 'rgba(56, 189, 248, 0.55)', text: '#7dd3fc' },
  amber: { bg: 'rgba(245, 158, 11, 0.22)', border: 'rgba(245, 158, 11, 0.58)', text: '#fcd34d' },
  crimson: { bg: 'rgba(239, 68, 68, 0.22)', border: 'rgba(248, 113, 113, 0.58)', text: '#fca5a5' },
  emerald: { bg: 'rgba(34, 197, 94, 0.22)', border: 'rgba(74, 222, 128, 0.58)', text: '#86efac' },
  purple: { bg: 'rgba(168, 85, 247, 0.22)', border: 'rgba(192, 132, 252, 0.58)', text: '#d8b4fe' },
  neutral: { bg: 'rgba(255, 255, 255, 0.14)', border: 'rgba(255, 255, 255, 0.30)', text: '#f1ece1' },
};

export function TacticalBadge({ label, tone = 'cyan' }: { label: string; tone?: BadgeTone }) {
  const t = TONE_MAP[tone] || TONE_MAP.cyan;
  return (
    <View
      style={[
        styles.badge,
        {
          backgroundColor: t.bg,
          borderColor: t.border,
        },
      ]}>
      <Text style={[styles.badgeText, { color: t.text }]} numberOfLines={1}>
        {label}
      </Text>
    </View>
  );
}

export function TacticalPillButton({
  label,
  active = false,
  ember = false,
  floating = false,
  hapticKind = 'selection',
  testID,
  onPress,
  style,
}: {
  label: string;
  active?: boolean;
  ember?: boolean;
  /** Set true ONLY when pill floats directly over the map/backdrop (avoids nested Glass-in-Glass). */
  floating?: boolean;
  hapticKind?: TacticalHapticKind;
  testID?: string;
  onPress: () => void;
  style?: StyleProp<ViewStyle>;
}) {
  if (floating) {
    return (
      <Pressable
        testID={testID}
        onPress={() => {
          triggerHaptic(hapticKind);
          onPress();
        }}
        style={({ pressed }) => [
          !HAS_NATIVE_APPLE_LIQUID_GLASS && pressed && { transform: [{ scale: 0.97 }], opacity: 0.92 },
          style,
        ]}>
        <TacticalGlassView
          variant={ember ? 'ember' : active ? 'active' : 'crystal'}
          interactive
          borderRadius={19}
          contentStyle={styles.floatingPillInner}>
          <Text style={[styles.pillText, styles.pillTextActive, CRYSTAL_TEXT_SHADOW]} numberOfLines={1}>
            {label}
          </Text>
        </TacticalGlassView>
      </Pressable>
    );
  }

  return (
    <Pressable
      testID={testID}
      onPress={() => {
        triggerHaptic(hapticKind);
        onPress();
      }}
      style={({ pressed }) => [
        styles.inlinePillBase,
        ember ? styles.inlinePillEmber : active ? styles.inlinePillActive : styles.inlinePillNeutral,
        pressed && { transform: [{ scale: 0.97 }], opacity: 0.9 },
        style,
      ]}>
      {ember ? (
        <LinearGradient
          colors={['#f97316', '#ea580c', '#c2410c']}
          start={{ x: 0.15, y: 0 }}
          end={{ x: 0.85, y: 1 }}
          style={StyleSheet.absoluteFill}
        />
      ) : null}
      <Text style={[styles.pillText, styles.pillTextActive, { zIndex: 2, textAlign: 'center' }]} numberOfLines={2}>
        {label}
      </Text>
    </Pressable>
  );
}

export function S2BrandGlassHeader({
  subtitle,
  rightSlot,
  style,
}: {
  subtitle: string;
  rightSlot?: React.ReactNode;
  style?: StyleProp<ViewStyle>;
}) {
  const threatActor = useThreatActor();
  const isOlvana = threatActor === 'OLVANA';
  const { width } = useWindowDimensions();
  const compactBrand = Boolean(rightSlot) && width < 445;

  return (
    <TacticalGlassView
      variant="header"
      interactive
      borderRadius={22}
      style={style}
      contentStyle={[styles.hdrRow, compactBrand && styles.hdrRowCompact]}>
      <View style={[styles.hdrLeft, compactBrand && styles.hdrLeftCompact]}>
        <View style={[styles.crestFrame, compactBrand && styles.crestFrameCompact]}>
          <Image
            source={require('@/assets/images/crest-badge.png')}
            style={styles.crestImg}
            contentFit="contain"
          />
        </View>
        <View style={{ flex: 1, minWidth: 0 }}>
          <View style={styles.hdrTitleRow}>
            <Text
              style={[styles.hdrTitle, compactBrand && styles.hdrTitleCompact, CRYSTAL_TEXT_SHADOW]}
              numberOfLines={1}>
              {compactBrand ? '81st MBCT S2' : '81st MBCT (ISV) S2'}
            </Text>
            <Pressable
              testID="header-threat-actor-pill"
              accessibilityRole="button"
              accessibilityLabel={`Switch opposing force, active ${threatActor}`}
              hitSlop={6}
              onPress={() => {
                triggerHaptic('selection');
                openThreatActorGate();
              }}
              style={({ pressed }) => [
                styles.threatActorPill,
                compactBrand && styles.threatActorPillCompact,
                isOlvana ? styles.threatActorPillOlvana : styles.threatActorPillDonovia,
                pressed && { transform: [{ scale: 0.96 }], opacity: 0.88 },
              ]}>
              <Text
                style={[
                  styles.threatActorPillTxt,
                  isOlvana ? styles.threatActorPillTxtOlvana : styles.threatActorPillTxtDonovia,
                ]}
                numberOfLines={1}>
                {isOlvana ? 'OLVANA ▾' : 'DONOVIA ▾'}
              </Text>
            </Pressable>
          </View>
          <Text style={[styles.hdrSub, CRYSTAL_TEXT_SHADOW]} numberOfLines={1}>
            {subtitle}
          </Text>
        </View>
      </View>
      {rightSlot}
    </TacticalGlassView>
  );
}

/**
 * Full-Bleed Fort Irwin Topographic Contour Plate behind Study Screens (Hub / Terrain / 60-NAI / Threat ID).
 */
export function DesertTopoBackdrop({ children }: { children: React.ReactNode }) {
  return (
    <View style={{ flex: 1, backgroundColor: '#2c251d' }}>
      <LinearGradient
        colors={['#4a3e30', '#332a21', '#231d17']}
        start={{ x: 0.12, y: 0 }}
        end={{ x: 0.88, y: 1 }}
        style={StyleSheet.absoluteFill}
      />
      <View pointerEvents="none" style={StyleSheet.absoluteFill}>
        <Svg
          viewBox="0 0 400 860"
          preserveAspectRatio="xMidYMid slice"
          width="100%"
          height="100%">
          <Line x1={100} y1={0} x2={100} y2={860} stroke="rgba(226, 206, 174, 0.08)" strokeWidth={0.8} />
          <Line x1={200} y1={0} x2={200} y2={860} stroke="rgba(226, 206, 174, 0.08)" strokeWidth={0.8} />
          <Line x1={300} y1={0} x2={300} y2={860} stroke="rgba(226, 206, 174, 0.08)" strokeWidth={0.8} />
          <Line x1={0} y1={180} x2={400} y2={180} stroke="rgba(226, 206, 174, 0.08)" strokeWidth={0.8} />
          <Line x1={0} y1={380} x2={400} y2={380} stroke="rgba(226, 206, 174, 0.08)" strokeWidth={0.8} />
          <Line x1={0} y1={580} x2={400} y2={580} stroke="rgba(226, 206, 174, 0.08)" strokeWidth={0.8} />
          <Line x1={0} y1={780} x2={400} y2={780} stroke="rgba(226, 206, 174, 0.08)" strokeWidth={0.8} />

          <Path d="M-20,65 C75,38 165,92 255,68 C325,48 370,74 420,58" fill="none" stroke="rgba(232, 210, 175, 0.24)" strokeWidth={1.6} />
          <Path d="M-20,98 C82,70 172,126 262,100 C332,80 374,106 420,90" fill="none" stroke="rgba(232, 210, 175, 0.14)" strokeWidth={1.0} />
          <Path d="M-20,134 C92,104 180,162 270,136 C340,114 378,138 420,124" fill="none" stroke="rgba(232, 210, 175, 0.14)" strokeWidth={1.0} />
          <Path d="M-20,210 C60,175 150,245 245,205 C320,174 368,218 420,196" fill="none" stroke="rgba(236, 214, 178, 0.26)" strokeWidth={1.7} />
          <Path d="M-20,252 C70,218 158,284 252,246 C326,216 372,256 420,236" fill="none" stroke="rgba(232, 210, 175, 0.14)" strokeWidth={1.0} />
          <Path d="M-20,340 C85,300 165,375 268,332 C338,302 375,342 420,322" fill="none" stroke="rgba(232, 210, 175, 0.15)" strokeWidth={1.1} />
          <Path d="M-20,425 C95,382 185,468 282,418 C348,384 382,426 420,408" fill="none" stroke="rgba(238, 216, 180, 0.26)" strokeWidth={1.7} />
          <Path d="M-20,470 C102,430 190,512 288,464 C352,432 384,468 420,452" fill="none" stroke="rgba(232, 210, 175, 0.14)" strokeWidth={1.0} />
          <Path d="M-20,565 C76,522 174,606 272,558 C342,524 380,568 420,548" fill="none" stroke="rgba(232, 210, 175, 0.15)" strokeWidth={1.1} />
          <Path d="M-20,668 C68,625 168,712 266,660 C338,622 378,672 420,650" fill="none" stroke="rgba(240, 218, 182, 0.28)" strokeWidth={1.8} />
          <Path d="M-20,712 C74,672 174,756 274,704 C344,668 382,714 420,694" fill="none" stroke="rgba(232, 210, 175, 0.15)" strokeWidth={1.0} />
          <Path d="M-20,762 C82,726 182,804 282,754 C348,722 384,762 420,746" fill="none" stroke="rgba(232, 210, 175, 0.16)" strokeWidth={1.1} />
          <Path d="M-20,814 C88,778 188,850 290,804 C354,774 386,812 420,798" fill="none" stroke="rgba(240, 218, 182, 0.28)" strokeWidth={1.8} />
          <Line x1={0} y1={792} x2={400} y2={776} stroke="rgba(56, 189, 248, 0.24)" strokeDasharray="8,6" strokeWidth={1.5} />
          <SvgText x={44} y={204} fontSize={11.8} fontWeight="700" fill="rgba(238, 216, 180, 0.34)">940m</SvgText>
          <SvgText x={316} y={414} fontSize={11.8} fontWeight="700" fill="rgba(238, 216, 180, 0.34)">1045m</SvgText>
          <SvgText x={78} y={810} fontSize={11.8} fontWeight="700" fill="rgba(238, 216, 180, 0.38)">1155m</SvgText>
        </Svg>
      </View>
      {children}
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
    borderWidth: 1,
    alignSelf: 'flex-start',
  },
  badgeText: {
    fontSize: 11.8,
    fontWeight: '800',
    letterSpacing: 0.25,
    textTransform: 'uppercase',
  },
  segBarInner: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 4,
    paddingVertical: 3.5,
    gap: 2,
  },
  segBarInnerCompact: {
    paddingHorizontal: 3.5,
    paddingVertical: 3.5,
    gap: 1.5,
  },
  segBtn: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
    paddingVertical: 7.5,
    paddingHorizontal: 4,
    borderRadius: 16,
  },
  segBtnCompact: {
    paddingVertical: 8,
    paddingHorizontal: 3,
    borderRadius: 17,
  },
  segBtnActive: {
    // Smooth borderless dark-pearl recessed pill well — matching iOS 26 UITabBar's selected tab pill 1:1!
    backgroundColor: 'rgba(38, 32, 26, 0.42)',
  },
  segLiveDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: '#fb923c',
  },
  segTxt: {
    color: '#ffffff',
    fontSize: 12.4,
    fontWeight: '700',
    ...CRYSTAL_TEXT_SHADOW,
  },
  segTxtCompact: {
    fontSize: 11.9,
    fontWeight: '700',
  },
  segTxtActive: {
    color: '#ffb070',
    fontWeight: '800',
  },
  floatingPillInner: {
    paddingHorizontal: 13,
    paddingVertical: 9,
    alignItems: 'center',
    justifyContent: 'center',
  },
  inlinePillBase: {
    borderRadius: 12,
    paddingHorizontal: 10.5,
    paddingVertical: 8,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
    overflow: 'hidden',
    maxWidth: '100%',
    flexShrink: 1,
  },
  inlinePillNeutral: {
    backgroundColor: 'rgba(255, 255, 255, 0.13)',
    borderColor: 'rgba(255, 255, 255, 0.28)',
  },
  inlinePillActive: {
    backgroundColor: 'rgba(234, 88, 12, 0.44)',
    borderColor: 'rgba(251, 146, 60, 0.86)',
  },
  inlinePillEmber: {
    backgroundColor: '#ea580c',
    borderColor: 'rgba(253, 186, 116, 0.82)',
  },
  pillText: {
    color: '#f5f0e6',
    fontSize: 12.4,
    fontWeight: '700',
  },
  pillTextActive: {
    color: '#ffffff',
    fontWeight: '800',
  },
  hdrRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 11,
    paddingVertical: 9.5,
    gap: 7,
  },
  hdrRowCompact: {
    paddingHorizontal: 9.5,
    gap: 6,
  },
  hdrLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    flex: 1,
    minWidth: 0,
  },
  hdrLeftCompact: {
    gap: 7,
  },
  crestFrame: {
    width: 37,
    height: 37,
    borderRadius: 10,
    backgroundColor: '#ffffff',
    padding: 2,
    alignItems: 'center',
    justifyContent: 'center',
  },
  crestFrameCompact: {
    width: 35,
    height: 35,
    borderRadius: 9.5,
  },
  crestImg: {
    width: '100%',
    height: '100%',
  },
  hdrTitleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
  },
  hdrTitle: {
    color: '#ffffff',
    fontSize: 14.2,
    fontWeight: '800',
    letterSpacing: -0.2,
    flexShrink: 1,
  },
  hdrTitleCompact: {
    fontSize: 13.5,
    letterSpacing: -0.25,
  },
  hdrSub: {
    color: '#f5f0e6',
    fontSize: 12,
    fontWeight: '600',
    marginTop: 1.5,
  },
  threatActorPill: {
    flexShrink: 0,
    paddingHorizontal: 6.5,
    paddingVertical: 2.5,
    borderRadius: 7,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  threatActorPillCompact: {
    paddingHorizontal: 5.5,
    paddingVertical: 2,
  },
  threatActorPillOlvana: {
    backgroundColor: 'rgba(220, 38, 38, 0.30)',
    borderColor: 'rgba(251, 191, 36, 0.80)',
  },
  threatActorPillDonovia: {
    backgroundColor: 'rgba(245, 158, 11, 0.24)',
    borderColor: 'rgba(56, 189, 248, 0.68)',
  },
  threatActorPillTxt: {
    fontSize: 11.8,
    fontWeight: '800',
    letterSpacing: 0.15,
  },
  threatActorPillTxtOlvana: {
    color: '#fde68a',
  },
  threatActorPillTxtDonovia: {
    color: '#fcd34d',
  },
  glassChip: {
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 6,
    backgroundColor: 'rgba(38, 32, 26, 0.52)',
  },
  glassChipTxt: {
    color: '#ffb070',
    fontSize: 11.8,
    fontWeight: '800',
  },
});
