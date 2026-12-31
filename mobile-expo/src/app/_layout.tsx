import { DarkTheme, ThemeProvider } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import React from 'react';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import AppTabs from '@/components/app-tabs';
import { CofmWargameModal } from '@/components/CofmWargameModal';
import { OfflineGfeIoaModal } from '@/components/OfflineGfeIoaModal';
import { TacticalBootSplash } from '@/components/TacticalBootSplash';
import { useIoaRevision } from '@/data/s2Store';

SplashScreen.preventAutoHideAsync().catch(() => {});

export default function RootLayout() {
  const ioaRev = useIoaRevision();
  return (
    <SafeAreaProvider>
      <ThemeProvider value={DarkTheme}>
        <StatusBar style="light" />
        <AppTabs key={ioaRev > 0 ? `ioa-${ioaRev}` : undefined} />
        <CofmWargameModal />
        <OfflineGfeIoaModal />
        <TacticalBootSplash />
      </ThemeProvider>
    </SafeAreaProvider>
  );
}
