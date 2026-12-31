import { Image, type ImageProps } from 'expo-image';
import { LinearGradient } from 'expo-linear-gradient';
import * as SplashScreen from 'expo-splash-screen';
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AccessibilityInfo,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
} from 'react-native';
import Animated, {
  cancelAnimation,
  Easing,
  type SharedValue,
  useAnimatedStyle,
  useSharedValue,
  withDelay,
  withSequence,
  withSpring,
  withTiming,
} from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, {
  Circle,
  G,
  Line,
  Path,
  Polygon,
  Text as SvgText,
} from 'react-native-svg';

import { resolveHeadlessEngineUri } from '@/components/TacticalDiagrams';
import {
  TacticalGlassView,
  triggerHaptic,
} from '@/components/TacticalGlass';
import {
  setThreatActor,
  subscribeThreatActorGate,
  useThreatActor,
  type ThreatActorId,
} from '@/data/s2Store';

const SPLASH_ICON = require('../../assets/images/splash-icon.png');
const OLVANA_ARMOR_BANNER = require('../../assets/images/gate-olvana-armor.jpg');
const DONOVIA_ARMOR_BANNER = require('../../assets/images/gate-donovia-armor.jpg');

/** Tracks initial cold-boot gate completion across tab switches; can be re-opened via openThreatActorGate(). */
let _bootCompletedThisSession = false;

interface AzimuthTick {
  key: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  stroke: string;
  strokeWidth: number;
}

interface ThreatGateConfig {
  actor: ThreatActorId;
  testID: string;
  accessibilityLabel: string;
  title: string;
  subtitle: string;
  bannerSource: ImageProps['source'];
}

const OLVANA_GATE_CONFIG: ThreatGateConfig = {
  actor: 'OLVANA',
  testID: 'threat-gate-olvana',
  accessibilityLabel: 'Select Olvana OPAA Combined Arms',
  title: 'OLVANA',
  subtitle: 'OPAA Combined Arms',
  bannerSource: OLVANA_ARMOR_BANNER,
};

const DONOVIA_GATE_CONFIG: ThreatGateConfig = {
  actor: 'DONOVIA',
  testID: 'threat-gate-donovia',
  accessibilityLabel: 'Select Donovia DGF Tactical Groups',
  title: 'DONOVIA',
  subtitle: 'DGF Tactical Groups',
  bannerSource: DONOVIA_ARMOR_BANNER,
};

const AnimatedPressable = Animated.createAnimatedComponent(Pressable);

interface CardMotionValues {
  cardScale: SharedValue<number>;
  cardOpacity: SharedValue<number>;
  cardOffsetY: SharedValue<number>;
  armorScale: SharedValue<number>;
  lipOpacity: SharedValue<number>;
  orbTranslateX: SharedValue<number>;
  orbScale: SharedValue<number>;
  sheenTranslateX: SharedValue<number>;
  sheenOpacity: SharedValue<number>;
}

function useCardMotionValues(): CardMotionValues {
  const cardScale = useSharedValue(1);
  const cardOpacity = useSharedValue(1);
  const cardOffsetY = useSharedValue(0);
  const armorScale = useSharedValue(1);
  const lipOpacity = useSharedValue(0.38);
  const orbTranslateX = useSharedValue(0);
  const orbScale = useSharedValue(1);
  const sheenTranslateX = useSharedValue(-180);
  const sheenOpacity = useSharedValue(0);

  return useMemo(
    () => ({
      cardScale,
      cardOpacity,
      cardOffsetY,
      armorScale,
      lipOpacity,
      orbTranslateX,
      orbScale,
      sheenTranslateX,
      sheenOpacity,
    }),
    [
      armorScale,
      cardOffsetY,
      cardOpacity,
      cardScale,
      lipOpacity,
      orbScale,
      orbTranslateX,
      sheenOpacity,
      sheenTranslateX,
    ],
  );
}

function resetCardMotion(m: CardMotionValues) {
  cancelAnimation(m.cardScale);
  cancelAnimation(m.cardOpacity);
  cancelAnimation(m.cardOffsetY);
  cancelAnimation(m.armorScale);
  cancelAnimation(m.lipOpacity);
  cancelAnimation(m.orbTranslateX);
  cancelAnimation(m.orbScale);
  cancelAnimation(m.sheenTranslateX);
  cancelAnimation(m.sheenOpacity);

  m.cardScale.set(1);
  m.cardOpacity.set(1);
  m.cardOffsetY.set(0);
  m.armorScale.set(1);
  m.lipOpacity.set(0.38);
  m.orbTranslateX.set(0);
  m.orbScale.set(1);
  m.sheenTranslateX.set(-180);
  m.sheenOpacity.set(0);
}

function ThreatForceGateButton({
  config,
  cardHeight,
  isSelected,
  isEngaged,
  isGateEngaged,
  motion,
  isDismissing,
  isReduceMotion,
  onSelect,
}: {
  config: ThreatGateConfig;
  cardHeight: number;
  isSelected: boolean;
  isEngaged: boolean;
  isGateEngaged: boolean;
  motion: CardMotionValues;
  isDismissing: () => boolean;
  isReduceMotion: () => boolean;
  onSelect: (actor: ThreatActorId) => void;
}) {
  const isOlvana = config.actor === 'OLVANA';
  const pressedRef = useRef<boolean>(false);
  const hoveredRef = useRef<boolean>(false);

  useEffect(() => {
    if (!isGateEngaged) {
      pressedRef.current = false;
      hoveredRef.current = false;
    }
  }, [isGateEngaged]);

  const handlePressIn = useCallback(() => {
    if (isDismissing()) return;
    pressedRef.current = true;
    triggerHaptic('selection');
    if (isReduceMotion()) return;
    motion.cardScale.set(
      withSpring(0.972, {
        damping: 16,
        stiffness: 340,
      }),
    );
    motion.armorScale.set(
      withSpring(1.048, {
        damping: 17,
        stiffness: 320,
      }),
    );
    motion.lipOpacity.set(
      withTiming(0.85, {
        duration: 95,
        easing: Easing.out(Easing.quad),
      }),
    );
    motion.orbTranslateX.set(
      withSpring(3, {
        damping: 16,
        stiffness: 340,
      }),
    );
    motion.orbScale.set(
      withSpring(1.06, {
        damping: 16,
        stiffness: 340,
      }),
    );
  }, [isDismissing, isReduceMotion, motion]);

  const handlePressOut = useCallback(() => {
    pressedRef.current = false;
    if (isDismissing() || isReduceMotion()) return;
    const hovering = hoveredRef.current;
    motion.cardScale.set(
      withSpring(hovering ? 1.012 : 1, {
        damping: 16,
        stiffness: 320,
      }),
    );
    motion.armorScale.set(
      withSpring(hovering ? 1.028 : 1, {
        damping: 18,
        stiffness: 280,
      }),
    );
    motion.lipOpacity.set(
      withTiming(hovering ? 0.58 : 0.38, {
        duration: 130,
        easing: Easing.out(Easing.quad),
      }),
    );
    motion.orbTranslateX.set(
      withSpring(hovering ? 2.5 : 0, {
        damping: 16,
        stiffness: 320,
      }),
    );
    motion.orbScale.set(
      withSpring(1, {
        damping: 16,
        stiffness: 320,
      }),
    );
  }, [isDismissing, isReduceMotion, motion]);

  const handleHoverIn = useCallback(() => {
    hoveredRef.current = true;
    if (isDismissing() || pressedRef.current || isReduceMotion()) return;
    motion.cardScale.set(
      withSpring(1.012, {
        damping: 18,
        stiffness: 300,
      }),
    );
    motion.armorScale.set(
      withSpring(1.028, {
        damping: 18,
        stiffness: 280,
      }),
    );
    motion.lipOpacity.set(
      withTiming(0.58, {
        duration: 140,
        easing: Easing.out(Easing.quad),
      }),
    );
    motion.orbTranslateX.set(
      withSpring(2.5, {
        damping: 18,
        stiffness: 300,
      }),
    );
  }, [isDismissing, isReduceMotion, motion]);

  const handleHoverOut = useCallback(() => {
    hoveredRef.current = false;
    if (isDismissing() || pressedRef.current || isReduceMotion()) return;
    motion.cardScale.set(
      withSpring(1, {
        damping: 18,
        stiffness: 300,
      }),
    );
    motion.armorScale.set(
      withSpring(1, {
        damping: 18,
        stiffness: 280,
      }),
    );
    motion.lipOpacity.set(
      withTiming(0.38, {
        duration: 150,
        easing: Easing.out(Easing.quad),
      }),
    );
    motion.orbTranslateX.set(
      withSpring(0, {
        damping: 18,
        stiffness: 300,
      }),
    );
  }, [isDismissing, isReduceMotion, motion]);

  const cardPressableAnimStyle = useAnimatedStyle(() => ({
    opacity: motion.cardOpacity.get(),
    transform: [
      { translateY: motion.cardOffsetY.get() },
      { scale: motion.cardScale.get() },
    ],
  }));

  const armorAnimStyle = useAnimatedStyle(() => ({
    transform: [{ scale: motion.armorScale.get() }],
  }));

  const lipAnimStyle = useAnimatedStyle(() => ({
    opacity: motion.lipOpacity.get(),
  }));

  const cardSheenAnimStyle = useAnimatedStyle(() => ({
    opacity: motion.sheenOpacity.get(),
    transform: [
      { translateX: motion.sheenTranslateX.get() },
      { rotate: '22deg' },
    ],
  }));

  const orbAnimStyle = useAnimatedStyle(() => ({
    transform: [
      { translateX: motion.orbTranslateX.get() },
      { scale: motion.orbScale.get() },
    ],
  }));

  return (
    <AnimatedPressable
      testID={config.testID}
      accessibilityRole="button"
      accessibilityState={{ selected: isSelected }}
      accessibilityLabel={config.accessibilityLabel}
      onPressIn={handlePressIn}
      onPressOut={handlePressOut}
      onHoverIn={handleHoverIn}
      onHoverOut={handleHoverOut}
      onPress={() => onSelect(config.actor)}
      style={[styles.cardPressable, cardPressableAnimStyle]}>
      <TacticalGlassView
        variant="crystal"
        interactive
        borderRadius={26}
        style={[
          styles.threatGlassCard,
          { height: cardHeight },
          isSelected
            ? isOlvana
              ? styles.threatGlassCardActiveOlvana
              : isEngaged
                ? styles.threatGlassCardEngagedDonovia
                : styles.threatGlassCardActiveDonovia
            : styles.threatGlassCardIdle,
        ]}
        contentStyle={styles.threatGlassContent}>
        {/* Layer 1: Full-bleed 1080x450 2.4:1 retina Mojave armored key-art banner */}
        <Animated.View
          pointerEvents="none"
          style={[StyleSheet.absoluteFill, armorAnimStyle]}>
          <Image
            source={config.bannerSource}
            contentFit="cover"
            contentPosition="right center"
            transition={0}
            style={StyleSheet.absoluteFill}
          />
        </Animated.View>

        {/* Layer 2: Smooth horizontal optical scrim for razor-sharp left title contrast & vivid center-right armor */}
        <LinearGradient
          pointerEvents="none"
          colors={[
            'rgba(14, 12, 10, 0.90)',
            'rgba(14, 12, 10, 0.56)',
            'rgba(14, 12, 10, 0.10)',
            'rgba(14, 12, 10, 0.30)',
          ]}
          locations={[0, 0.42, 0.78, 1]}
          start={{ x: 0, y: 0.5 }}
          end={{ x: 1, y: 0.5 }}
          style={StyleSheet.absoluteFill}
        />

        {/* Layer 3A: Top specular Liquid Glass rim */}
        <Animated.View
          pointerEvents="none"
          style={[styles.cardTopSpecularLip, lipAnimStyle]}
        />

        {/* Layer 3B: Diagonal Liquid Glass target-lock specular sheen sweep */}
        <Animated.View
          pointerEvents="none"
          style={[styles.cardSheenStrip, cardSheenAnimStyle]}>
          <LinearGradient
            colors={
              isOlvana
                ? [
                    'rgba(255, 255, 255, 0)',
                    'rgba(254, 243, 199, 0.22)',
                    'rgba(255, 255, 255, 0.48)',
                    'rgba(253, 230, 138, 0.18)',
                    'rgba(255, 255, 255, 0)',
                  ]
                : [
                    'rgba(255, 255, 255, 0)',
                    'rgba(186, 230, 253, 0.22)',
                    'rgba(255, 255, 255, 0.48)',
                    'rgba(110, 231, 183, 0.18)',
                    'rgba(255, 255, 255, 0)',
                  ]
            }
            locations={[0, 0.32, 0.5, 0.68, 1]}
            start={{ x: 0, y: 0.5 }}
            end={{ x: 1, y: 0.5 }}
            style={StyleSheet.absoluteFill}
          />
        </Animated.View>

        {/* Foreground Row: Minimal 2-Line Left Text Lockup + Right 38x38pt Frosted Circular Glass Action Orb */}
        <View style={styles.cardForegroundRow}>
          <View style={styles.leftTextLockup}>
            <Text style={styles.heroTitleTxt} numberOfLines={1}>
              {config.title}
            </Text>
            <Text style={styles.forceSubtitleTxt} numberOfLines={1}>
              {config.subtitle}
            </Text>
          </View>

          <Animated.View
            style={[
              styles.actionOrb,
              isSelected
                ? isOlvana
                  ? styles.actionOrbActiveOlvana
                  : styles.actionOrbActiveDonovia
                : styles.actionOrbIdle,
              orbAnimStyle,
            ]}>
            {isSelected ? (
              <Svg
                width={17}
                height={17}
                viewBox="0 0 16 16"
                preserveAspectRatio="xMidYMid meet">
                <Path
                  d="M 3.3 8.4 L 6.5 11.5 L 12.8 4.7"
                  fill="none"
                  stroke={isOlvana ? '#fde68a' : '#6ee7b7'}
                  strokeWidth={2.2}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </Svg>
            ) : (
              <Svg
                width={17}
                height={17}
                viewBox="0 0 16 16"
                preserveAspectRatio="xMidYMid meet">
                <Path
                  d="M 6.1 3.7 L 10.5 8 L 6.1 12.3"
                  fill="none"
                  stroke="#f8fafc"
                  strokeWidth={2.1}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </Svg>
            )}
          </Animated.View>
        </View>
      </TacticalGlassView>
    </AnimatedPressable>
  );
}

/**
 * Symmetrical Above-and-Below-Logo ODIN DATE Opposing Force Threat Selector Gate.
 * Matches the native iOS Launch Screen (#1A1713 + dead-centered 132x132pt 81st MBCT Crest) on frame 0
 * for a zero-jump handoff, slews the 236x236pt 360°/6400-MIL azimuth bezel onto 000° Grid North while
 * pre-staging the offline 2m/4m LiDAR & 12-COA engine, and at t=480ms reveals two symmetrical
 * Smoked-Crystal / Liquid Glass adversary cards above (OLVANA · OPAA) and below (DONOVIA · DGF) the bezel.
 */
export function TacticalBootSplash() {
  const insets = useSafeAreaInsets();
  const { width: winWidth, height: winHeight } = useWindowDimensions();
  const activeActor = useThreatActor();

  const [mounted, setMounted] = useState<boolean>(() => {
    if (_bootCompletedThisSession) return false;
    return true;
  });
  const [locked, setLocked] = useState<boolean>(false);
  const [fadingOut, setFadingOut] = useState<boolean>(false);
  const [engagedActor, setEngagedActor] = useState<ThreatActorId | null>(null);

  const mountedRef = useRef<boolean>(mounted);
  const fadingOutRef = useRef<boolean>(fadingOut);
  const startedRef = useRef<boolean>(false);
  const dismissedRef = useRef<boolean>(false);
  const reduceMotionRef = useRef<boolean>(false);
  const timersRef = useRef<ReturnType<typeof setTimeout>[]>([]);

  useEffect(() => {
    mountedRef.current = mounted;
    fadingOutRef.current = fadingOut;
  }, [fadingOut, mounted]);

  // 120Hz GPU-driven Reanimated shared values
  const overlayOpacity = useSharedValue(1);
  const overlayScale = useSharedValue(1);
  const topoOpacity = useSharedValue(0);
  const topoScale = useSharedValue(0.94);
  const bezelOpacity = useSharedValue(0);
  const bezelDeg = useSharedValue(22);
  const crestScale = useSharedValue(1);
  const sheenTranslateX = useSharedValue(-170);
  const bracketOpacity = useSharedValue(0);
  const bracketScale = useSharedValue(1);
  const pulseRingScale = useSharedValue(0.86);
  const pulseRingOpacity = useSharedValue(0);
  const hudOpacity = useSharedValue(0);
  const hudTranslateY = useSharedValue(6);
  const cardsOpacity = useSharedValue(0);
  const topCardTranslateY = useSharedValue(-14);
  const bottomCardTranslateY = useSharedValue(14);

  const olvanaMotion = useCardMotionValues();
  const donoviaMotion = useCardMotionValues();

  const checkIsDismissing = useCallback(() => dismissedRef.current, []);
  const checkIsReduceMotion = useCallback(() => reduceMotionRef.current, []);

  useEffect(() => {
    let active = true;
    AccessibilityInfo.isReduceMotionEnabled()
      .then((enabled) => {
        if (active) reduceMotionRef.current = Boolean(enabled);
      })
      .catch(() => {});
    const sub = AccessibilityInfo.addEventListener(
      'reduceMotionChanged',
      (enabled) => {
        reduceMotionRef.current = Boolean(enabled);
      },
    );
    return () => {
      active = false;
      sub.remove();
    };
  }, []);

  const ticks = useMemo<AzimuthTick[]>(() => {
    const cx = 118;
    const cy = 118;
    const rOuter = 106;
    const arr: AzimuthTick[] = [];
    for (let deg = 0; deg < 360; deg += 5) {
      const isCardinal = deg % 90 === 0;
      const isMajor = deg % 30 === 0;
      const len = isCardinal ? 5 : isMajor ? 7 : 3.5;
      const rad = ((deg - 90) * Math.PI) / 180;
      const cos = Math.cos(rad);
      const sin = Math.sin(rad);
      arr.push({
        key: `t-${deg}`,
        x1: cx + cos * rOuter,
        y1: cy + sin * rOuter,
        x2: cx + cos * (rOuter - len),
        y2: cy + sin * (rOuter - len),
        stroke: isCardinal
          ? '#38bdf8'
          : isMajor
            ? 'rgba(214, 180, 128, 0.80)'
            : 'rgba(229, 223, 211, 0.28)',
        strokeWidth: isCardinal ? 2.2 : isMajor ? 1.4 : 1.0,
      });
    }
    return arr;
  }, []);

  const clearAllTimers = useCallback(() => {
    timersRef.current.forEach((t) => clearTimeout(t));
    timersRef.current = [];
  }, []);

  const handleSelectActor = useCallback(
    (actor: ThreatActorId) => {
      if (dismissedRef.current) return;
      dismissedRef.current = true;
      _bootCompletedThisSession = true;
      clearAllTimers();

      setLocked(true);
      setEngagedActor(actor);
      setThreatActor(actor);
      triggerHaptic('success');

      // Ensure outer entrance envelopes are settled if user selects immediately after reveal
      cancelAnimation(cardsOpacity);
      cancelAnimation(topCardTranslateY);
      cancelAnimation(bottomCardTranslateY);
      cancelAnimation(hudOpacity);
      cancelAnimation(hudTranslateY);
      cancelAnimation(bezelOpacity);
      cancelAnimation(bezelDeg);
      cancelAnimation(bracketOpacity);
      cardsOpacity.set(1);
      topCardTranslateY.set(0);
      bottomCardTranslateY.set(0);
      hudOpacity.set(1);
      hudTranslateY.set(0);
      bezelOpacity.set(1);
      bezelDeg.set(0);
      bracketOpacity.set(1);

      if (reduceMotionRef.current) {
        fadingOutRef.current = true;
        setFadingOut(true);
        overlayOpacity.set(
          withTiming(0, {
            duration: 160,
            easing: Easing.out(Easing.quad),
          }),
        );
        const unmountFast = setTimeout(() => {
          mountedRef.current = false;
          fadingOutRef.current = false;
          setMounted(false);
          setFadingOut(false);
          setEngagedActor(null);
        }, 180);
        timersRef.current.push(unmountFast);
        return;
      }

      const isOlvanaChosen = actor === 'OLVANA';
      const chosen = isOlvanaChosen ? olvanaMotion : donoviaMotion;
      const unchosen = isOlvanaChosen ? donoviaMotion : olvanaMotion;
      const unchosenGlideY = isOlvanaChosen ? 20 : -20;

      // Beat 1A (0 -> 200..260ms): Chosen Card Ignites + Diagonal Liquid Glass Sheen + Orb Spring Pop
      chosen.cardOpacity.set(1);
      chosen.cardOffsetY.set(0);
      chosen.cardScale.set(
        withSpring(1.024, {
          damping: 14,
          stiffness: 280,
        }),
      );
      chosen.armorScale.set(
        withTiming(1.048, {
          duration: 210,
          easing: Easing.out(Easing.cubic),
        }),
      );
      chosen.lipOpacity.set(
        withTiming(0.92, {
          duration: 140,
          easing: Easing.out(Easing.quad),
        }),
      );
      chosen.orbTranslateX.set(
        withSpring(0, {
          damping: 16,
          stiffness: 320,
        }),
      );
      chosen.orbScale.set(
        withSequence(
          withTiming(0.84, { duration: 42, easing: Easing.out(Easing.quad) }),
          withTiming(1.2, { duration: 78, easing: Easing.out(Easing.cubic) }),
          withSpring(1, { damping: 12, stiffness: 320 }),
        ),
      );
      chosen.sheenTranslateX.set(-180);
      chosen.sheenOpacity.set(
        withSequence(
          withTiming(1, { duration: 35, easing: Easing.out(Easing.quad) }),
          withDelay(
            165,
            withTiming(0, { duration: 70, easing: Easing.in(Easing.quad) }),
          ),
        ),
      );
      chosen.sheenTranslateX.set(
        withTiming(460, {
          duration: 260,
          easing: Easing.inOut(Easing.quad),
        }),
      );

      // Beat 1B (0 -> 210ms): Unchosen Card Recedes Outward Away From Crest
      unchosen.cardOpacity.set(
        withTiming(0.14, {
          duration: 210,
          easing: Easing.out(Easing.cubic),
        }),
      );
      unchosen.cardScale.set(
        withTiming(0.945, {
          duration: 210,
          easing: Easing.out(Easing.cubic),
        }),
      );
      unchosen.cardOffsetY.set(
        withTiming(unchosenGlideY, {
          duration: 210,
          easing: Easing.out(Easing.cubic),
        }),
      );
      unchosen.armorScale.set(
        withTiming(1, {
          duration: 200,
          easing: Easing.out(Easing.quad),
        }),
      );
      unchosen.lipOpacity.set(
        withTiming(0.2, {
          duration: 180,
          easing: Easing.out(Easing.quad),
        }),
      );
      unchosen.orbTranslateX.set(withTiming(0, { duration: 150 }));
      unchosen.orbScale.set(withTiming(0.94, { duration: 170 }));

      // Beat 1C (0 -> 220..280ms): Center 000° Compass Bezel & 81st Crest Target-Lock Pulse
      bracketScale.set(
        withSequence(
          withTiming(0.92, { duration: 90, easing: Easing.out(Easing.cubic) }),
          withSpring(0.96, { damping: 13, stiffness: 300 }),
        ),
      );
      crestScale.set(
        withSequence(
          withTiming(1.062, { duration: 95, easing: Easing.out(Easing.cubic) }),
          withSpring(1.035, { damping: 14, stiffness: 280 }),
        ),
      );
      pulseRingScale.set(0.86);
      pulseRingOpacity.set(0.72);
      pulseRingScale.set(
        withTiming(1.34, {
          duration: 280,
          easing: Easing.out(Easing.cubic),
        }),
      );
      pulseRingOpacity.set(
        withTiming(0, {
          duration: 280,
          easing: Easing.out(Easing.quad),
        }),
      );
      sheenTranslateX.set(-170);
      sheenTranslateX.set(
        withTiming(175, {
          duration: 220,
          easing: Easing.inOut(Easing.quad),
        }),
      );

      // Beat 2 (180 -> 470ms): Optical Push-Through Into the App
      overlayScale.set(
        withDelay(
          180,
          withTiming(1.085, {
            duration: 290,
            easing: Easing.out(Easing.cubic),
          }),
        ),
      );
      overlayOpacity.set(
        withDelay(
          180,
          withTiming(0, {
            duration: 290,
            easing: Easing.out(Easing.cubic),
          }),
        ),
      );

      const passThroughTimer = setTimeout(() => {
        fadingOutRef.current = true;
        setFadingOut(true);
      }, 180);
      const unmountTimer = setTimeout(() => {
        mountedRef.current = false;
        fadingOutRef.current = false;
        setMounted(false);
        setFadingOut(false);
        setEngagedActor(null);
      }, 495);
      timersRef.current.push(passThroughTimer, unmountTimer);
    },
    [
      bezelDeg,
      bezelOpacity,
      bottomCardTranslateY,
      bracketOpacity,
      bracketScale,
      cardsOpacity,
      clearAllTimers,
      crestScale,
      donoviaMotion,
      hudOpacity,
      hudTranslateY,
      olvanaMotion,
      overlayOpacity,
      overlayScale,
      pulseRingOpacity,
      pulseRingScale,
      sheenTranslateX,
      topCardTranslateY,
    ],
  );

  const beginChoreography = useCallback(async () => {
    if (startedRef.current || dismissedRef.current) return;
    startedRef.current = true;

    // Immediately hide static OS splash now that our identical frame-0 132pt crest is painted
    SplashScreen.hideAsync().catch(() => {});

    // Pre-warm the 18 MB offline LiDAR + 463-vehicle engine in parallel with the lock-in
    resolveHeadlessEngineUri().catch(() => null);

    let reduceMotion = false;
    try {
      reduceMotion = await AccessibilityInfo.isReduceMotionEnabled();
    } catch {
      reduceMotion = false;
    }
    reduceMotionRef.current = Boolean(reduceMotion);

    if (reduceMotion) {
      // Snap immediately to 000° Grid North locked state with both Adversary Selector Cards ready
      topoOpacity.set(1);
      topoScale.set(1);
      bezelOpacity.set(1);
      bezelDeg.set(0);
      crestScale.set(1.035);
      bracketOpacity.set(1);
      hudOpacity.set(1);
      hudTranslateY.set(0);
      cardsOpacity.set(1);
      topCardTranslateY.set(0);
      bottomCardTranslateY.set(0);
      setLocked(true);
      return;
    }

    // 1. Topographic saddle contours + MGRS fiducials draw in (0 -> 420ms)
    topoOpacity.set(
      withTiming(1, {
        duration: 420,
        easing: Easing.out(Easing.cubic),
      }),
    );
    topoScale.set(
      withTiming(1, {
        duration: 520,
        easing: Easing.out(Easing.cubic),
      }),
    );

    // 2. 360° / 6400-MIL compass bezel slews +22° -> 000° Grid North (40 -> 660ms)
    bezelOpacity.set(
      withTiming(1, {
        duration: 240,
        easing: Easing.out(Easing.quad),
      }),
    );
    bezelDeg.set(
      withTiming(0, {
        duration: 660,
        easing: Easing.out(Easing.cubic),
      }),
    );

    // 3. Crest subtle optical breathe + diagonal crystal specular sweep
    crestScale.set(
      withDelay(
        60,
        withTiming(1.035, {
          duration: 620,
          easing: Easing.out(Easing.cubic),
        }),
      ),
    );
    sheenTranslateX.set(
      withDelay(
        140,
        withTiming(175, {
          duration: 560,
          easing: Easing.inOut(Easing.quad),
        }),
      ),
    );

    // 4. Top & bottom instrument telemetry fades in
    hudOpacity.set(
      withDelay(
        80,
        withTiming(1, {
          duration: 260,
          easing: Easing.out(Easing.quad),
        }),
      ),
    );
    hudTranslateY.set(
      withDelay(
        80,
        withTiming(0, {
          duration: 260,
          easing: Easing.out(Easing.quad),
        }),
      ),
    );

    // 5. At t = 480ms: Symmetrical Above-Logo (OLVANA) & Below-Logo (DONOVIA) Smoked-Crystal Cards animate in
    cardsOpacity.set(
      withDelay(
        480,
        withTiming(1, {
          duration: 280,
          easing: Easing.out(Easing.cubic),
        }),
      ),
    );
    topCardTranslateY.set(
      withDelay(
        480,
        withTiming(0, {
          duration: 300,
          easing: Easing.out(Easing.cubic),
        }),
      ),
    );
    bottomCardTranslateY.set(
      withDelay(
        480,
        withTiming(0, {
          duration: 300,
          easing: Easing.out(Easing.cubic),
        }),
      ),
    );

    // 6. At t = 640ms: 000° Grid North lock brackets + tactile selection haptic (stays open until user selects actor)
    const lockTimer = setTimeout(() => {
      if (dismissedRef.current) return;
      setLocked(true);
      bracketOpacity.set(
        withTiming(1, {
          duration: 160,
          easing: Easing.out(Easing.quad),
        }),
      );
      triggerHaptic('selection');
    }, 640);
    timersRef.current.push(lockTimer);
  }, [
    bezelDeg,
    bezelOpacity,
    bottomCardTranslateY,
    bracketOpacity,
    cardsOpacity,
    crestScale,
    hudOpacity,
    hudTranslateY,
    sheenTranslateX,
    topCardTranslateY,
    topoOpacity,
    topoScale,
  ]);

  // Subscribe to openThreatActorGate() so Hub or Header Threat Pill can re-open the Gate anytime
  useEffect(() => {
    return subscribeThreatActorGate(() => {
      clearAllTimers();
      dismissedRef.current = false;
      startedRef.current = true;
      const wasMountedAndSteady = mountedRef.current && !fadingOutRef.current;
      fadingOutRef.current = false;
      setEngagedActor(null);
      setFadingOut(false);
      setLocked(true);

      cancelAnimation(overlayOpacity);
      cancelAnimation(overlayScale);
      cancelAnimation(crestScale);
      cancelAnimation(sheenTranslateX);
      cancelAnimation(bracketOpacity);
      cancelAnimation(bracketScale);
      cancelAnimation(pulseRingScale);
      cancelAnimation(pulseRingOpacity);

      topoOpacity.set(1);
      topoScale.set(1);
      bezelOpacity.set(1);
      bezelDeg.set(0);
      crestScale.set(1.035);
      sheenTranslateX.set(175);
      bracketOpacity.set(1);
      bracketScale.set(1);
      pulseRingScale.set(0.86);
      pulseRingOpacity.set(0);
      hudOpacity.set(1);
      hudTranslateY.set(0);
      cardsOpacity.set(1);
      topCardTranslateY.set(0);
      bottomCardTranslateY.set(0);

      resetCardMotion(olvanaMotion);
      resetCardMotion(donoviaMotion);

      if (wasMountedAndSteady) {
        overlayOpacity.set(1);
        overlayScale.set(1);
        return;
      }

      if (reduceMotionRef.current) {
        overlayOpacity.set(0);
        overlayScale.set(1);
        mountedRef.current = true;
        setMounted(true);
        overlayOpacity.set(
          withTiming(1, {
            duration: 130,
            easing: Easing.out(Easing.quad),
          }),
        );
        return;
      }

      overlayOpacity.set(0);
      overlayScale.set(1.025);
      mountedRef.current = true;
      setMounted(true);

      overlayOpacity.set(
        withTiming(1, {
          duration: 185,
          easing: Easing.out(Easing.quad),
        }),
      );
      overlayScale.set(
        withTiming(1, {
          duration: 210,
          easing: Easing.out(Easing.cubic),
        }),
      );
    });
  }, [
    bezelDeg,
    bezelOpacity,
    bottomCardTranslateY,
    bracketOpacity,
    bracketScale,
    cardsOpacity,
    clearAllTimers,
    crestScale,
    donoviaMotion,
    hudOpacity,
    hudTranslateY,
    olvanaMotion,
    overlayOpacity,
    overlayScale,
    pulseRingOpacity,
    pulseRingScale,
    sheenTranslateX,
    topCardTranslateY,
    topoOpacity,
    topoScale,
  ]);

  useEffect(() => {
    if (!mounted) {
      SplashScreen.hideAsync().catch(() => {});
      return;
    }
    if (!startedRef.current) {
      const fallbackStart = setTimeout(() => {
        beginChoreography();
      }, 55);
      timersRef.current.push(fallbackStart);
    }

    return () => {
      clearAllTimers();
    };
  }, [beginChoreography, clearAllTimers, mounted]);

  const overlayAnimStyle = useAnimatedStyle(() => ({
    opacity: overlayOpacity.get(),
    transform: [{ scale: overlayScale.get() }],
  }));

  const topoAnimStyle = useAnimatedStyle(() => ({
    opacity: topoOpacity.get(),
    transform: [{ scale: topoScale.get() }],
  }));

  const bezelAnimStyle = useAnimatedStyle(() => ({
    opacity: bezelOpacity.get(),
    transform: [{ rotate: `${bezelDeg.get()}deg` }],
  }));

  const fixedLubberStyle = useAnimatedStyle(() => ({
    opacity: bezelOpacity.get(),
  }));

  const crestAnimStyle = useAnimatedStyle(() => ({
    transform: [{ scale: crestScale.get() }],
  }));

  const sheenAnimStyle = useAnimatedStyle(() => ({
    transform: [{ translateX: sheenTranslateX.get() }, { rotate: '24deg' }],
  }));

  const bracketAnimStyle = useAnimatedStyle(() => ({
    opacity: bracketOpacity.get(),
    transform: [{ scale: bracketScale.get() }],
  }));

  const pulseRingAnimStyle = useAnimatedStyle(() => ({
    opacity: pulseRingOpacity.get(),
    transform: [{ scale: pulseRingScale.get() }],
  }));

  const hudAnimStyle = useAnimatedStyle(() => ({
    opacity: hudOpacity.get(),
    transform: [{ translateY: hudTranslateY.get() }],
  }));

  const topCardAnimStyle = useAnimatedStyle(() => ({
    opacity: cardsOpacity.get(),
    transform: [{ translateY: topCardTranslateY.get() }],
  }));

  const bottomCardAnimStyle = useAnimatedStyle(() => ({
    opacity: cardsOpacity.get(),
    transform: [{ translateY: bottomCardTranslateY.get() }],
  }));

  if (!mounted) return null;

  // Responsive Full-Viewport Band Distribution across upper & lower open bands
  const topHeaderTop = Math.max(16, insets.top + 6);
  const botPillBot = Math.max(16, insets.bottom + 6);
  const showOuterTelemetry = winHeight >= 740;
  const outerSafe = showOuterTelemetry
    ? Math.max(topHeaderTop + 44, botPillBot + 40)
    : Math.max(18, insets.top + 12);
  const halfScreen = winHeight * 0.5;
  const bezelRadius = 118;
  const bandSpan = Math.max(132, halfScreen - outerSafe - bezelRadius);
  const cardHeight = Math.round(Math.min(154, Math.max(128, bandSpan * 0.68)));
  const innerGap = Math.max(18, Math.round((bandSpan - cardHeight) * 0.56));
  const cardCenterOffset = bezelRadius + innerGap;
  const cardSideInset = winWidth >= 520 ? 24 : 16;
  const effectiveSelectedActor = engagedActor ?? activeActor;
  const isOlvanaSelected = effectiveSelectedActor === 'OLVANA';
  const isDonoviaSelected = effectiveSelectedActor === 'DONOVIA';
  const isGateEngaged = engagedActor !== null;
  const lockBracketStroke =
    engagedActor === 'OLVANA'
      ? '#fbbf24'
      : engagedActor === 'DONOVIA'
        ? '#34d399'
        : '#38bdf8';
  const pulseRingStroke = engagedActor === 'OLVANA' ? '#fbbf24' : '#38bdf8';
  const pulseRingInnerStroke =
    engagedActor === 'OLVANA'
      ? 'rgba(253, 230, 138, 0.56)'
      : 'rgba(110, 231, 183, 0.56)';
  const statusPillVariantStyle =
    engagedActor === 'OLVANA'
      ? styles.statusPillEngagedOlvana
      : engagedActor === 'DONOVIA'
        ? styles.statusPillEngagedDonovia
        : locked
          ? styles.statusPillLocked
          : styles.statusPillSlewing;
  const statusDotColor =
    engagedActor === 'OLVANA'
      ? '#fbbf24'
      : engagedActor === 'DONOVIA'
        ? '#34d399'
        : locked
          ? '#22c55e'
          : '#38bdf8';
  const statusLabel =
    engagedActor === 'OLVANA'
      ? 'OLVANA · OPAA ENGAGED'
      : engagedActor === 'DONOVIA'
        ? 'DONOVIA · DGF ENGAGED'
        : locked
          ? '000° GRID LOCK · 2M/4M LIDAR READY'
          : 'LOCKING 11S NV · 2M/4M LIDAR ENGINE';

  return (
    <Animated.View
      pointerEvents={fadingOut ? 'none' : 'auto'}
      style={[styles.overlay, overlayAnimStyle]}>
      <View style={styles.stageFill}>
        {/* Layer 1: Centered Fort Irwin Saddle Topographic Contours & 11S NV Fiducials */}
        <Animated.View pointerEvents="none" style={[styles.topoWrap, topoAnimStyle]}>
          <Svg
            width={380}
            height={380}
            viewBox="0 0 380 380"
            preserveAspectRatio="xMidYMid meet">
            <Path
              d="M 22 178 C 28 112, 74 52, 136 40 C 168 34, 184 52, 206 46 C 258 32, 326 68, 350 132 C 368 180, 352 248, 316 296 C 276 346, 222 344, 188 334 C 148 322, 92 340, 52 292 C 24 258, 18 220, 22 178 Z"
              fill="none"
              stroke="rgba(214, 180, 128, 0.11)"
              strokeWidth={1.1}
            />
            <Path
              d="M 44 180 C 50 124, 88 72, 142 62 C 170 56, 184 72, 206 66 C 250 54, 308 84, 328 140 C 344 184, 330 240, 298 280 C 264 322, 218 320, 188 312 C 154 302, 104 316, 70 274 C 46 246, 40 214, 44 180 Z"
              fill="none"
              stroke="rgba(214, 180, 128, 0.24)"
              strokeWidth={1.55}
            />
            <Path
              d="M 68 184 C 74 136, 106 94, 150 86 C 174 82, 186 94, 204 90 C 242 80, 288 106, 304 150 C 318 186, 306 232, 278 264 C 250 298, 212 296, 188 290 C 160 282, 118 292, 90 258 C 70 234, 64 210, 68 184 Z"
              fill="none"
              stroke="rgba(214, 180, 128, 0.14)"
              strokeWidth={1.1}
            />
            <Line
              x1={32}
              y1={190}
              x2={64}
              y2={190}
              stroke="rgba(125, 211, 252, 0.22)"
              strokeWidth={1}
            />
            <Line
              x1={316}
              y1={190}
              x2={348}
              y2={190}
              stroke="rgba(125, 211, 252, 0.22)"
              strokeWidth={1}
            />
            {[
              [46, 46],
              [334, 46],
              [46, 334],
              [334, 334],
            ].map(([gx, gy]) => (
              <G key={`fid-${gx}-${gy}`}>
                <Line
                  x1={gx - 6}
                  y1={gy}
                  x2={gx + 6}
                  y2={gy}
                  stroke="rgba(125, 211, 252, 0.28)"
                  strokeWidth={1.1}
                />
                <Line
                  x1={gx}
                  y1={gy - 6}
                  x2={gx}
                  y2={gy + 6}
                  stroke="rgba(125, 211, 252, 0.28)"
                  strokeWidth={1.1}
                />
              </G>
            ))}
            <SvgText
              x={98}
              y={80}
              fill="rgba(214, 180, 128, 0.62)"
              fontSize={11}
              fontWeight="700"
              textAnchor="middle">
              1300m
            </SvgText>
            <SvgText
              x={278}
              y={308}
              fill="rgba(214, 180, 128, 0.50)"
              fontSize={11}
              fontWeight="700"
              textAnchor="middle">
              1250m
            </SvgText>
          </Svg>
        </Animated.View>

        {/* Layer 2A: Fixed 000° Top-Dead-Center Lubber Triangle */}
        <Animated.View pointerEvents="none" style={[styles.bezelWrap, fixedLubberStyle]}>
          <Svg
            width={236}
            height={236}
            viewBox="0 0 236 236"
            preserveAspectRatio="xMidYMid meet">
            <Polygon
              points="118,10 113,1 123,1"
              fill={locked ? '#38bdf8' : '#f59e0b'}
            />
          </Svg>
        </Animated.View>

        {/* Layer 2B: Rotating 360° / 6400-MIL Azimuth Bezel Ring */}
        <Animated.View pointerEvents="none" style={[styles.bezelWrap, bezelAnimStyle]}>
          <Svg
            width={236}
            height={236}
            viewBox="0 0 236 236"
            preserveAspectRatio="xMidYMid meet">
            <Circle
              cx={118}
              cy={118}
              r={106}
              fill="none"
              stroke="rgba(214, 180, 128, 0.26)"
              strokeWidth={1.1}
            />
            <Circle
              cx={118}
              cy={118}
              r={77}
              fill="none"
              stroke={locked ? 'rgba(56, 189, 248, 0.44)' : 'rgba(125, 211, 252, 0.26)'}
              strokeWidth={1.1}
              strokeDasharray="6 5"
            />
            {ticks.map((t) => (
              <Line
                key={t.key}
                x1={t.x1}
                y1={t.y1}
                x2={t.x2}
                y2={t.y2}
                stroke={t.stroke}
                strokeWidth={t.strokeWidth}
              />
            ))}
            <SvgText
              x={118}
              y={32}
              fill="#38bdf8"
              fontSize={11.5}
              fontWeight="800"
              textAnchor="middle">
              N
            </SvgText>
            <SvgText
              x={208}
              y={122}
              fill="rgba(214, 180, 128, 0.88)"
              fontSize={11}
              fontWeight="700"
              textAnchor="middle">
              E
            </SvgText>
            <SvgText
              x={118}
              y={212}
              fill="rgba(214, 180, 128, 0.88)"
              fontSize={11}
              fontWeight="700"
              textAnchor="middle">
              S
            </SvgText>
            <SvgText
              x={28}
              y={122}
              fill="rgba(214, 180, 128, 0.88)"
              fontSize={11}
              fontWeight="700"
              textAnchor="middle">
              W
            </SvgText>
          </Svg>
        </Animated.View>

        {/* Layer 2C: Target-Lock Expanding Cyan/Amber Rangefinder Pulse Ring */}
        <Animated.View
          pointerEvents="none"
          style={[styles.pulseRingWrap, pulseRingAnimStyle]}>
          <Svg
            width={220}
            height={220}
            viewBox="0 0 220 220"
            preserveAspectRatio="xMidYMid meet">
            <Circle
              cx={110}
              cy={110}
              r={88}
              fill="none"
              stroke={pulseRingStroke}
              strokeWidth={2.2}
            />
            <Circle
              cx={110}
              cy={110}
              r={78}
              fill="none"
              stroke={pulseRingInnerStroke}
              strokeWidth={1.15}
              strokeDasharray="8 6"
            />
          </Svg>
        </Animated.View>

        {/* Layer 3: Exact 132x132pt Dead-Centered 81st MBCT Crest + Specular Sweep + Lock Brackets */}
        <Animated.View pointerEvents="none" style={[styles.crestCenterBox, crestAnimStyle]}>
          <Animated.View pointerEvents="none" style={[styles.lockBracketsWrap, bracketAnimStyle]}>
            <Svg
              width={148}
              height={148}
              viewBox="0 0 148 148"
              preserveAspectRatio="xMidYMid meet">
              <Path
                d="M 10 24 L 10 10 L 24 10 M 124 10 L 138 10 L 138 24 M 138 124 L 138 138 L 124 138 M 24 138 L 10 138 L 10 124"
                fill="none"
                stroke={lockBracketStroke}
                strokeWidth={2}
                strokeLinecap="round"
              />
            </Svg>
          </Animated.View>

          <View style={styles.crestClipMask}>
            <Image
              source={SPLASH_ICON}
              contentFit="contain"
              transition={0}
              onLoad={() => beginChoreography()}
              style={styles.crestImg}
            />
            <Animated.View pointerEvents="none" style={[styles.sheenStrip, sheenAnimStyle]}>
              <LinearGradient
                colors={[
                  'rgba(255, 255, 255, 0)',
                  'rgba(255, 255, 255, 0.34)',
                  'rgba(255, 255, 255, 0)',
                ]}
                start={{ x: 0, y: 0.5 }}
                end={{ x: 1, y: 0.5 }}
                style={StyleSheet.absoluteFill}
              />
            </Animated.View>
          </View>
        </Animated.View>

        {/* Layer 4A: Outer Safe-Area Top Header Telemetry (well above OLVANA card) */}
        {showOuterTelemetry ? (
          <Animated.View
            pointerEvents="none"
            style={[
              styles.topTelemetryDock,
              { top: topHeaderTop },
              hudAnimStyle,
            ]}>
            <Text style={styles.unitTitle}>81ST MBCT (ISV) · S2 NTC</Text>
            <Text style={styles.gatePromptTxt}>SELECT ODIN DATE OPPOSING THREAT FORCE</Text>
          </Animated.View>
        ) : null}

        {/* Layer 5A: ABOVE LOGO CARD — OLVANA · OPAA */}
        <Animated.View
          pointerEvents="box-none"
          style={[
            styles.cardAnchorWrap,
            {
              left: cardSideInset,
              right: cardSideInset,
              bottom: '50%',
              marginBottom: cardCenterOffset,
            },
            topCardAnimStyle,
          ]}>
          <ThreatForceGateButton
            config={OLVANA_GATE_CONFIG}
            cardHeight={cardHeight}
            isSelected={isOlvanaSelected}
            isEngaged={engagedActor === 'OLVANA'}
            isGateEngaged={isGateEngaged}
            motion={olvanaMotion}
            isDismissing={checkIsDismissing}
            isReduceMotion={checkIsReduceMotion}
            onSelect={handleSelectActor}
          />
        </Animated.View>

        {/* Layer 5B: BELOW LOGO CARD — DONOVIA · DGF */}
        <Animated.View
          pointerEvents="box-none"
          style={[
            styles.cardAnchorWrap,
            {
              left: cardSideInset,
              right: cardSideInset,
              top: '50%',
              marginTop: cardCenterOffset,
            },
            bottomCardAnimStyle,
          ]}>
          <ThreatForceGateButton
            config={DONOVIA_GATE_CONFIG}
            cardHeight={cardHeight}
            isSelected={isDonoviaSelected}
            isEngaged={engagedActor === 'DONOVIA'}
            isGateEngaged={isGateEngaged}
            motion={donoviaMotion}
            isDismissing={checkIsDismissing}
            isReduceMotion={checkIsReduceMotion}
            onSelect={handleSelectActor}
          />
        </Animated.View>

        {/* Layer 4B: Outer Safe-Area Bottom Telemetry Status Pill (well below DONOVIA card) */}
        {showOuterTelemetry ? (
          <Animated.View
            pointerEvents="none"
            style={[
              styles.bottomTelemetryDock,
              { bottom: botPillBot },
              hudAnimStyle,
            ]}>
            <View style={[styles.statusPill, statusPillVariantStyle]}>
              <View
                style={[styles.statusDot, { backgroundColor: statusDotColor }]}
              />
              <Text style={styles.statusTxt}>{statusLabel}</Text>
            </View>
          </Animated.View>
        ) : null}
      </View>
    </Animated.View>
  );
}

const MONO_FONT = Platform.select({
  ios: 'Menlo',
  android: 'monospace',
  default: 'monospace',
});

const styles = StyleSheet.create({
  overlay: {
    ...StyleSheet.absoluteFill,
    backgroundColor: '#1A1713',
    zIndex: 9999,
  },
  stageFill: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  topoWrap: {
    position: 'absolute',
    width: 380,
    height: 380,
    alignItems: 'center',
    justifyContent: 'center',
  },
  bezelWrap: {
    position: 'absolute',
    width: 236,
    height: 236,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pulseRingWrap: {
    position: 'absolute',
    width: 220,
    height: 220,
    alignItems: 'center',
    justifyContent: 'center',
  },
  crestCenterBox: {
    width: 132,
    height: 132,
    alignItems: 'center',
    justifyContent: 'center',
  },
  lockBracketsWrap: {
    position: 'absolute',
    width: 148,
    height: 148,
    alignItems: 'center',
    justifyContent: 'center',
  },
  crestClipMask: {
    width: 132,
    height: 132,
    borderRadius: 28,
    overflow: 'hidden',
    alignItems: 'center',
    justifyContent: 'center',
  },
  crestImg: {
    width: 132,
    height: 132,
  },
  sheenStrip: {
    position: 'absolute',
    top: -40,
    bottom: -40,
    width: 58,
  },
  topTelemetryDock: {
    position: 'absolute',
    left: 18,
    right: 18,
    alignItems: 'center',
    gap: 3,
  },
  bottomTelemetryDock: {
    position: 'absolute',
    left: 18,
    right: 18,
    alignItems: 'center',
  },
  unitTitle: {
    color: '#f8fafc',
    fontSize: 12.5,
    fontWeight: '800',
    letterSpacing: 1.4,
    textAlign: 'center',
  },
  gatePromptTxt: {
    color: '#7dd3fc',
    fontSize: 11,
    fontWeight: '700',
    fontFamily: MONO_FONT,
    letterSpacing: 0.6,
    textAlign: 'center',
  },
  cardAnchorWrap: {
    position: 'absolute',
    left: 16,
    right: 16,
    alignItems: 'center',
  },
  cardPressable: {
    width: '100%',
    maxWidth: 440,
  },
  threatGlassCard: {
    width: '100%',
    height: 154,
    borderRadius: 26,
    borderWidth: 1.5,
    overflow: 'hidden',
  },
  threatGlassCardIdle: {
    borderColor: 'rgba(255, 255, 255, 0.24)',
    shadowColor: '#050609',
    shadowOpacity: 0.52,
    shadowRadius: 20,
    shadowOffset: { width: 0, height: 9 },
    elevation: 8,
  },
  threatGlassCardActiveOlvana: {
    borderColor: 'rgba(251, 191, 36, 0.92)',
    shadowColor: '#fbbf24',
    shadowOpacity: 0.38,
    shadowRadius: 18,
    shadowOffset: { width: 0, height: 6 },
    elevation: 9,
  },
  threatGlassCardActiveDonovia: {
    borderColor: 'rgba(56, 189, 248, 0.90)',
    shadowColor: '#38bdf8',
    shadowOpacity: 0.34,
    shadowRadius: 18,
    shadowOffset: { width: 0, height: 6 },
    elevation: 9,
  },
  threatGlassCardEngagedDonovia: {
    borderColor: 'rgba(45, 212, 191, 0.94)',
    shadowColor: '#34d399',
    shadowOpacity: 0.4,
    shadowRadius: 19,
    shadowOffset: { width: 0, height: 6 },
    elevation: 10,
  },
  threatGlassContent: {
    flex: 1,
    width: '100%',
    height: '100%',
    position: 'relative',
    overflow: 'hidden',
    borderRadius: 24.5,
    justifyContent: 'center',
  },
  cardTopSpecularLip: {
    position: 'absolute',
    top: 0,
    left: 18,
    right: 18,
    height: 1,
    backgroundColor: '#FFFFFF',
    zIndex: 3,
  },
  cardSheenStrip: {
    position: 'absolute',
    top: -56,
    bottom: -56,
    left: 0,
    width: 128,
    zIndex: 3,
  },
  cardForegroundRow: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 20,
    gap: 14,
    zIndex: 2,
  },
  leftTextLockup: {
    flex: 1,
    minWidth: 0,
    justifyContent: 'center',
    alignItems: 'flex-start',
    gap: 4,
  },
  heroTitleTxt: {
    color: '#FFFFFF',
    fontSize: 26,
    lineHeight: 30,
    fontWeight: '800',
    letterSpacing: 0.85,
    textShadowColor: 'rgba(0, 0, 0, 0.72)',
    textShadowOffset: { width: 0, height: 1 },
    textShadowRadius: 4,
  },
  forceSubtitleTxt: {
    color: 'rgba(241, 236, 225, 0.88)',
    fontSize: 13.5,
    lineHeight: 18,
    fontWeight: '600',
    letterSpacing: 0.2,
    textShadowColor: 'rgba(0, 0, 0, 0.65)',
    textShadowOffset: { width: 0, height: 1 },
    textShadowRadius: 3,
  },
  actionOrb: {
    width: 38,
    height: 38,
    borderRadius: 19,
    borderWidth: 1.25,
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
  },
  actionOrbIdle: {
    backgroundColor: 'rgba(15, 18, 24, 0.56)',
    borderColor: 'rgba(255, 255, 255, 0.38)',
  },
  actionOrbActiveOlvana: {
    backgroundColor: 'rgba(24, 20, 12, 0.72)',
    borderColor: 'rgba(251, 191, 36, 0.92)',
  },
  actionOrbActiveDonovia: {
    backgroundColor: 'rgba(12, 24, 22, 0.72)',
    borderColor: 'rgba(52, 211, 153, 0.92)',
  },
  statusPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 999,
    backgroundColor: 'rgba(15, 23, 42, 0.92)',
    borderWidth: 1.2,
  },
  statusPillSlewing: {
    borderColor: 'rgba(56, 189, 248, 0.52)',
  },
  statusPillLocked: {
    borderColor: 'rgba(34, 197, 94, 0.68)',
  },
  statusPillEngagedOlvana: {
    borderColor: 'rgba(251, 191, 36, 0.88)',
  },
  statusPillEngagedDonovia: {
    borderColor: 'rgba(52, 211, 153, 0.88)',
  },
  statusDot: {
    width: 7,
    height: 7,
    borderRadius: 3.5,
  },
  statusTxt: {
    color: '#e2e8f0',
    fontSize: 11,
    fontWeight: '700',
    fontFamily: MONO_FONT,
    letterSpacing: 0.4,
  },
});
