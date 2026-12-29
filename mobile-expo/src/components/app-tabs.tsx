import { NativeTabs } from 'expo-router/native-tabs';
import React from 'react';
import { Platform } from 'react-native';

/**
 * iOS 26+ Native Floating Apple Liquid Glass UITabBar & Android Material 3 Bottom Navigation.
 * Note: Leaving `backgroundColor` unset on iOS allows UIKit to render the authentic translucent,
 * morphing Liquid Glass tab capsule directly over the full-bleed Fort Irwin LiDAR map & screens!
 */
export default function AppTabs() {
  const isAndroid = Platform.OS === 'android';

  return (
    <NativeTabs
      backgroundColor={isAndroid ? '#1a1714' : undefined}
      indicatorColor={isAndroid ? 'rgba(234, 88, 12, 0.28)' : undefined}
      iconColor={{
        default: '#cfc8ba',
        selected: '#ea580c',
      }}
      labelStyle={{
        default: { color: '#cfc8ba' },
        selected: { color: '#ea580c', fontWeight: '700' },
      }}>
      <NativeTabs.Trigger name="index">
        <NativeTabs.Trigger.Label>Hub</NativeTabs.Trigger.Label>
        <NativeTabs.Trigger.Icon
          sf={{ default: 'square.grid.2x2', selected: 'square.grid.2x2.fill' }}
          src={require('@/assets/images/tabIcons/hub.png')}
          renderingMode="template"
        />
      </NativeTabs.Trigger>

      <NativeTabs.Trigger name="map">
        <NativeTabs.Trigger.Label>Live Map</NativeTabs.Trigger.Label>
        <NativeTabs.Trigger.Icon
          sf={{ default: 'map', selected: 'map.fill' }}
          src={require('@/assets/images/tabIcons/map.png')}
          renderingMode="template"
        />
      </NativeTabs.Trigger>

      <NativeTabs.Trigger name="terrain">
        <NativeTabs.Trigger.Label>Terrain</NativeTabs.Trigger.Label>
        <NativeTabs.Trigger.Icon
          sf={{ default: 'mountain.2', selected: 'mountain.2.fill' }}
          src={require('@/assets/images/tabIcons/terrain.png')}
          renderingMode="template"
        />
      </NativeTabs.Trigger>

      <NativeTabs.Trigger name="nais">
        <NativeTabs.Trigger.Label>60-NAI</NativeTabs.Trigger.Label>
        <NativeTabs.Trigger.Icon
          sf="scope"
          src={require('@/assets/images/tabIcons/nais.png')}
          renderingMode="template"
        />
      </NativeTabs.Trigger>

      <NativeTabs.Trigger name="intel">
        <NativeTabs.Trigger.Label>Threat ID</NativeTabs.Trigger.Label>
        <NativeTabs.Trigger.Icon
          sf={{ default: 'shield.lefthalf.filled', selected: 'shield.lefthalf.filled' }}
          src={require('@/assets/images/tabIcons/vehicles.png')}
          renderingMode="template"
        />
      </NativeTabs.Trigger>
    </NativeTabs>
  );
}
