import { router, Tabs, usePathname } from 'expo-router';
import React, { useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';

import { TacticalGlassView } from '@/components/TacticalGlass';

const TAB_ITEMS = [
  { name: 'index', href: '/', label: 'Hub' },
  { name: 'map', href: '/map', label: 'Live Map' },
  { name: 'terrain', href: '/terrain', label: 'Terrain' },
  { name: 'nais', href: '/nais', label: '60-NAI' },
  { name: 'intel', href: '/intel', label: 'Threat ID' },
] as const;

function detectInitialExpoGoDeepLink(): string | null {
  if (typeof window === 'undefined') return null;
  const ua = window.navigator?.userAgent || '';
  const isMobileBrowser = /iPhone|iPad|iPod|Android/i.test(ua);
  const host = window.location?.host || '';
  if (isMobileBrowser && host && !host.startsWith('127.0.0.1') && !host.startsWith('localhost')) {
    return `exp://${host}`;
  }
  return null;
}

export default function AppTabsWeb() {
  const pathname = usePathname();
  const [expoGoDeepLink, setExpoGoDeepLink] = useState<string | null>(detectInitialExpoGoDeepLink);

  return (
    <View style={{ flex: 1 }}>
      <Tabs
        screenOptions={{ headerShown: false }}
        tabBar={() => (
          <View style={styles.dockOuter} pointerEvents="box-none">
            {expoGoDeepLink ? (
              <View style={styles.expoGoBannerRow}>
                <Pressable
                  style={styles.expoGoBtn}
                  onPress={() => {
                    Linking.openURL(expoGoDeepLink).catch(() => {});
                  }}>
                  <Text style={styles.expoGoTxt}>
                    Safari Web Preview · Tap to Open Native iOS Liquid Glass in Expo Go →
                  </Text>
                </Pressable>
                <Pressable
                  style={styles.expoGoClose}
                  onPress={() => setExpoGoDeepLink(null)}>
                  <Text style={styles.expoGoTxt}>✕</Text>
                </Pressable>
              </View>
            ) : null}

            <TacticalGlassView variant="regular" borderRadius={24} contentStyle={styles.dockInner}>
              {TAB_ITEMS.map((t) => {
                const isFocused =
                  t.href === '/' ? pathname === '/' || pathname === '' : pathname.startsWith(t.href);
                return (
                  <Pressable
                    key={t.name}
                    onPress={() => router.navigate(t.href)}
                    style={[styles.tabBtn, isFocused && styles.tabBtnActive]}>
                    <Text style={[styles.tabTxt, isFocused && styles.tabTxtActive]}>{t.label}</Text>
                  </Pressable>
                );
              })}
            </TacticalGlassView>
          </View>
        )}>
        <Tabs.Screen name="index" options={{ title: 'Hub' }} />
        <Tabs.Screen name="map" options={{ title: 'Live Map' }} />
        <Tabs.Screen name="terrain" options={{ title: 'Terrain' }} />
        <Tabs.Screen name="nais" options={{ title: '60-NAI' }} />
        <Tabs.Screen name="intel" options={{ title: 'Threat ID' }} />
      </Tabs>
    </View>
  );
}

const styles = StyleSheet.create({
  dockOuter: {
    position: 'absolute',
    bottom: 12,
    left: 10,
    right: 10,
    alignItems: 'center',
    gap: 6,
    zIndex: 90,
  },
  expoGoBannerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: 'rgba(234, 88, 12, 0.95)',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: 'rgba(253, 186, 116, 0.9)',
    paddingLeft: 12,
    paddingRight: 8,
    paddingVertical: 6,
  },
  expoGoBtn: {
    flexShrink: 1,
  },
  expoGoClose: {
    paddingHorizontal: 6,
    paddingVertical: 2,
  },
  expoGoTxt: {
    color: '#ffffff',
    fontSize: 11.5,
    fontWeight: '800',
  },
  dockInner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 8,
    paddingVertical: 6,
  },
  tabBtn: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 16,
  },
  tabBtnActive: {
    backgroundColor: 'rgba(234, 88, 12, 0.90)',
  },
  tabTxt: {
    color: '#e2dcd0',
    fontSize: 12.5,
    fontWeight: '700',
  },
  tabTxtActive: {
    color: '#ffffff',
    fontWeight: '800',
  },
});
