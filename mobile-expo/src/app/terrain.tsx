import { router, useFocusEffect } from 'expo-router';
import React, { useCallback, useMemo, useState } from 'react';
import {
  BackHandler,
  FlatList,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { NativeQuizCard } from '@/components/NativeQuizCard';
import {
  KeyTerrain3dSandTableEmbed,
  NativeKeyTerrainRubricSvg,
  NativeKeyTerrainViewshedSvg,
  NativePassCrossSectionSvg,
  NativeRouteElevationProfileSvg,
  Pass3dSandTableEmbed,
  RouteOrBowl3dSandTableEmbed,
} from '@/components/TacticalDiagrams';
import {
  DesertTopoBackdrop,
  S2BrandGlassHeader,
  TacticalBadge,
  TacticalGlassView,
  TacticalPillButton,
  triggerHaptic,
  type BadgeTone,
} from '@/components/TacticalGlass';
import {
  makeCofmPointFromUtm,
  openCofmWargame,
} from '@/data/s2CofmEngine';
import {
  aliasTextForThreatActor,
  dispatchMapCommand,
  S2_CATALOG,
  studyFocusState,
  useThreatActor,
  type KeyTerrainRecord,
  type PassRecord,
  type ThreatActorId,
} from '@/data/s2Store';

type TerrainCat =
  | 'ALL_PASSES'
  | 'ACTIVE_GATES'
  | 'ISV_CRAGS'
  | 'OFFICIAL_OPS'
  | 'KEY_TERRAIN'
  | 'DOORS_BOWLS'
  | 'MSRS';

interface TerrainListItem {
  key: string;
  kind: 'PASS' | 'KT' | 'OP' | 'DOOR' | 'BOWL' | 'MSR';
  title: string;
  sub: string;
  badge: string;
  tone: BadgeTone;
  pass?: PassRecord;
  kt?: KeyTerrainRecord;
  op?: KeyTerrainRecord;
  door?: any;
  bowl?: any;
  msr?: any;
}

export default function TerrainStudyScreen() {
  const insets = useSafeAreaInsets();
  const actor = useThreatActor();
  const [cat, setCat] = useState<TerrainCat>('ALL_PASSES');
  const [ktTierFilter, setKtTierFilter] = useState<'ALL' | 'DECISIVE' | 'KEY' | 'CONDITIONAL'>('ALL');
  const [opKindFilter, setOpKindFilter] = useState<'ALL' | 'NAMED_OP' | 'HILL_OP' | 'COP'>('ALL');
  const [mode, setMode] = useState<'atlas' | 'quiz'>('atlas');
  const [query, setQuery] = useState('');
  const [selectedKey, setSelectedKey] = useState<string | null>(null);

  const passCount = S2_CATALOG.passes.length;
  const activeGateCount = useMemo(
    () => S2_CATALOG.passes.filter((p) => p.should_be_active_defile_gate).length,
    []
  );
  const ktCount = S2_CATALOG.keyTerrain.length;
  const opListAll = S2_CATALOG.officialOps || [];
  const opCount = opListAll.length;
  const doorCount = (S2_CATALOG.doors || []).length;
  const bowlCount = (S2_CATALOG.bowls || []).length;
  const msrCount = S2_CATALOG.msrs.length;

  useFocusEffect(
    useCallback(() => {
      if (studyFocusState.quizDomain === 'terrain') {
        setMode('quiz');
        studyFocusState.quizDomain = null;
      } else if (studyFocusState.opId) {
        setCat('OFFICIAL_OPS');
        setMode('atlas');
        setSelectedKey(`OP:${studyFocusState.opId}`);
        studyFocusState.opId = null;
      } else if (studyFocusState.ktId) {
        setCat('KEY_TERRAIN');
        setMode('atlas');
        setSelectedKey(`KT:${studyFocusState.ktId}`);
        studyFocusState.ktId = null;
      } else if (studyFocusState.passId) {
        setCat('ALL_PASSES');
        setMode('atlas');
        setSelectedKey(`PASS:${studyFocusState.passId}`);
        studyFocusState.passId = null;
      }
      const sub = BackHandler.addEventListener('hardwareBackPress', () => {
        if (mode === 'quiz') {
          setMode('atlas');
          return true;
        }
        if (selectedKey !== null) {
          setSelectedKey(null);
          return true;
        }
        return false;
      });
      return () => sub.remove();
    }, [mode, selectedKey])
  );

  const items: TerrainListItem[] = useMemo(() => {
    let raw: TerrainListItem[] = [];
    if (cat === 'OFFICIAL_OPS') {
      const filteredOps = opListAll.filter((o) =>
        opKindFilter === 'ALL' ? true : (o.op_kind || 'NAMED_OP') === opKindFilter
      );
      raw = filteredOps.map((o) => {
        const okind = o.op_kind || 'NAMED_OP';
        return {
          key: `OP:${o.kt_id}`,
          kind: 'OP',
          title: o.name,
          sub: `${o.mgrs} · ${Math.round(o.elev_m)}m · Jav ${(o.vis_2500m_pct ?? 50).toFixed(0)}% · ${o.source_map || 'Ghost & Raven'}`,
          badge: okind === 'COP' ? 'COP' : okind === 'HILL_OP' ? 'HILLTOP OP' : 'NAMED OP',
          tone: okind === 'COP' ? 'cyan' : okind === 'HILL_OP' ? 'amber' : 'emerald',
          op: o,
        };
      });
    } else if (cat === 'KEY_TERRAIN') {
      const sortedKt = [...S2_CATALOG.keyTerrain]
        .filter((k) => (ktTierFilter === 'ALL' ? true : (k.tier || (k.decisive ? 'DECISIVE' : 'KEY')) === ktTierFilter))
        .sort((a, b) => (b.score_100 ?? 0) - (a.score_100 ?? 0));
      raw = sortedKt.map((k) => {
        const tier = k.tier || (k.decisive ? 'DECISIVE' : 'KEY');
        const sc = k.score_100 !== undefined ? ` · ${k.score_100.toFixed(1)}` : '';
        return {
          key: `KT:${k.kt_id}`,
          kind: 'KT',
          title: `${k.kt_id} · ${k.name}`,
          sub: `${k.mgrs} · ${Math.round(k.elev_m)}m (+${Math.round(k.prominence_2km_m || 20)}m prom) · Crag ${k.crag_18_34_pct ?? 10}%`,
          badge: tier === 'DECISIVE' ? `★ DECISIVE${sc}` : tier === 'CONDITIONAL' ? `CONDITIONAL${sc}` : `KEY${sc}`,
          tone: tier === 'DECISIVE' ? 'purple' : tier === 'CONDITIONAL' ? 'neutral' : 'amber',
          kt: k,
        };
      });
    } else if (cat === 'DOORS_BOWLS') {
      const doorRows: TerrainListItem[] = (S2_CATALOG.doors || []).map((d: any) => ({
        key: `DOOR:${d.id}`,
        kind: 'DOOR',
        title: d.name,
        sub: `${d.gate_mgrs} · ${d.length_km} km · Max ≤${d.max_slope_deg}°`,
        badge: 'ENTRY DOOR',
        tone: 'amber',
        door: d,
      }));
      const bowlRows: TerrainListItem[] = (S2_CATALOG.bowls || []).map((b: any) => ({
        key: `BOWL:${b.id}`,
        kind: 'BOWL',
        title: b.name,
        sub: `${b.mgrs} · ${b.width_label} · ${b.echelon_role}`,
        badge: 'APPROACH BOWL',
        tone: 'purple',
        bowl: b,
      }));
      raw = [...doorRows, ...bowlRows];
    } else if (cat === 'MSRS') {
      raw = S2_CATALOG.msrs.map((m) => ({
        key: `MSR:${m.msr_id}`,
        kind: 'MSR',
        title: m.name,
        sub: `${m.surface} · ${m.length_km} km · p90 ${m.slope_p90_deg}°`,
        badge: m.route_class === 'MOUNTAIN_TRAIL' ? 'ISV TRAIL' : 'GRADED MSR',
        tone: m.route_class === 'MOUNTAIN_TRAIL' ? 'emerald' : 'cyan',
        msr: m,
      }));
    } else {
      let pList = S2_CATALOG.passes;
      if (cat === 'ACTIVE_GATES') pList = pList.filter((p) => p.should_be_active_defile_gate);
      if (cat === 'ISV_CRAGS') pList = pList.filter((p) => (p.throat_width_18deg_m || 999) <= 125);
      raw = pList.map((p) => {
        const w18 = Math.round(p.throat_width_18deg_m || 0);
        const isCrag = w18 <= 60;
        return {
          key: `PASS:${p.id}`,
          kind: 'PASS',
          title: p.name,
          sub: `${p.mgrs_8} · ${Math.round(p.saddle_elev_m)}m · ${w18}m whl`,
          badge: isCrag ? 'ISV CRAG' : p.should_be_active_defile_gate ? 'ACTIVE GATE' : 'PASS',
          tone: isCrag ? 'emerald' : p.should_be_active_defile_gate ? 'amber' : 'cyan',
          pass: p,
        };
      });
    }

    const q = query.trim().toLowerCase();
    if (!q) return raw;
    return raw.filter((it) => `${it.title} ${it.sub} ${it.badge}`.toLowerCase().includes(q));
  }, [cat, ktTierFilter, opKindFilter, opListAll, query]);

  const selIdx = selectedKey ? items.findIndex((x) => x.key === selectedKey) : -1;
  const selItem = selIdx >= 0 ? items[selIdx] : null;

  const topFloatY = Math.max(10, insets.top + 4);
  const scrollPadTop = topFloatY + 72;
  const scrollPadBot = Math.max(96, insets.bottom + 18);

  return (
    <DesertTopoBackdrop>
      <View style={styles.container}>
        {/* Floating Top Apple Liquid Glass Header (cards scroll edge-to-edge behind both top header & bottom UITabBar!) */}
        <View pointerEvents="box-none" style={[styles.floatingHeaderWrap, { top: topFloatY }]}>
          <S2BrandGlassHeader
            subtitle={`${passCount} LiDAR Passes · ${opCount} OPs & COPs · K1–K${ktCount}`}
            rightSlot={
              <View style={{ flexDirection: 'row', gap: 6 }}>
                <TacticalPillButton
                  label="COFM"
                  onPress={() => openCofmWargame({ step: 1 })}
                />
                <TacticalPillButton
                  label={mode === 'quiz' ? 'Atlas' : 'Pass Quiz'}
                  ember={mode === 'quiz'}
                  onPress={() => setMode((m) => (m === 'quiz' ? 'atlas' : 'quiz'))}
                />
              </View>
            }
          />
        </View>

        {mode === 'quiz' ? (
          <ScrollView
            showsVerticalScrollIndicator={false}
            contentContainerStyle={{
              paddingTop: scrollPadTop,
              paddingBottom: scrollPadBot,
              paddingHorizontal: 14,
            }}>
            <NativeQuizCard domain="terrain" onClose={() => setMode('atlas')} />
          </ScrollView>
        ) : selItem ? (
          /* FULL-BLEED EDGE-TO-EDGE SINGLE-SCROLL DOSSIER */
          <ScrollView
            showsVerticalScrollIndicator={false}
            contentContainerStyle={{
              paddingTop: scrollPadTop,
              paddingBottom: scrollPadBot,
              paddingHorizontal: 14,
              gap: 10,
            }}>
            <TacticalGlassView variant="regular" borderRadius={16} contentStyle={styles.backBar}>
              <TacticalPillButton
                label={`← All ${items.length}`}
                onPress={() => setSelectedKey(null)}
              />
              <Text style={styles.posTxt}>{`${selIdx + 1} / ${items.length}`}</Text>
              <View style={{ flexDirection: 'row', gap: 6 }}>
                <TacticalPillButton
                  label="‹ Prev"
                  onPress={() => {
                    if (selIdx > 0) setSelectedKey(items[selIdx - 1].key);
                  }}
                />
                <TacticalPillButton
                  label="Next ›"
                  onPress={() => {
                    if (selIdx < items.length - 1) setSelectedKey(items[selIdx + 1].key);
                  }}
                />
              </View>
            </TacticalGlassView>

            {selItem.kind === 'PASS' && selItem.pass ? (
              <PassDossierCard
                pass={selItem.pass}
                badge={selItem.badge}
                tone={selItem.tone}
                onJumpKt={(ktId) => {
                  setCat('KEY_TERRAIN');
                  setSelectedKey(`KT:${ktId}`);
                }}
              />
            ) : selItem.kind === 'OP' && selItem.op ? (
              <KeyTerrainDossierCard
                kt={selItem.op}
                badge={selItem.badge}
                tone={selItem.tone}
                isOfficialOp
              />
            ) : selItem.kind === 'KT' && selItem.kt ? (
              <KeyTerrainDossierCard
                kt={selItem.kt}
                badge={selItem.badge}
                tone={selItem.tone}
                onJumpPass={(passId) => {
                  setCat('ALL_PASSES');
                  setSelectedKey(`PASS:${passId}`);
                }}
              />
            ) : selItem.kind === 'DOOR' && selItem.door ? (
              <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.dossier}>
                <TacticalBadge label={`NORTHERN ENTRY DOOR · ${selItem.door.feeder_region}`} tone="amber" />
                <Text style={styles.detTitle}>{selItem.door.name}</Text>
                <Text style={styles.detSub}>
                  {`${selItem.door.gate_mgrs} · Route ${selItem.door.length_km} km · Max Slope ${selItem.door.max_slope_deg}° (p90 ${selItem.door.p90_slope_deg}°)`}
                </Text>

                <View style={styles.actionRow}>
                  <TacticalPillButton
                    label="2D Map →"
                    style={{ flex: 1 }}
                    onPress={() => {
                      const gxy = selItem.door.gate_xy || [545000, 3934000];
                      dispatchMapCommand({
                        type: 'FLY_WORLD',
                        x: gxy[0],
                        y: gxy[1],
                        zoom: 5.8,
                        enableDoors: true,
                        highlightRouteKey: selItem.key,
                      });
                      router.navigate('/map');
                    }}
                  />
                  <TacticalPillButton
                    label="3D Live Map →"
                    ember
                    style={{ flex: 1 }}
                    onPress={() => {
                      const gxy = selItem.door.gate_xy || [545000, 3934000];
                      dispatchMapCommand({
                        type: 'FLY_WORLD',
                        x: gxy[0],
                        y: gxy[1],
                        zoom: 5.8,
                        enableDoors: true,
                        enable3d: true,
                        camDistM: 8200,
                        pitchDeg: 38,
                        highlightRouteKey: selItem.key,
                      });
                      router.navigate('/map');
                    }}
                  />
                </View>

                <View style={styles.sectionBox}>
                  <Text style={styles.boxKicker}>INTERACTIVE 3D NORTHERN ENTRY DOOR SAND-TABLE</Text>
                  <RouteOrBowl3dSandTableEmbed
                    routeKey={selItem.key}
                    deckKeys={items.map((it) => it.key)}
                    height={314}
                    onSelectRouteKey={(nextK) => setSelectedKey(nextK)}
                  />
                </View>

                <View style={styles.sectionBox}>
                  <Text style={styles.boxKicker}>ALONG-ROUTE ELEVATION & SLOPE GRADE PROFILE</Text>
                  <NativeRouteElevationProfileSvg route={selItem.door} />
                </View>

                <View style={styles.sectionBox}>
                  <Text style={styles.boxKicker}>OPFOR MOBILITY & S2 COLLECTION CUE</Text>
                  <Text style={styles.bodyTxt}>{aliasTextForThreatActor(selItem.door.s2_cue, actor)}</Text>
                </View>
              </TacticalGlassView>
            ) : selItem.kind === 'BOWL' && selItem.bowl ? (
              <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.dossier}>
                <TacticalBadge label={`RECONSOLIDATION BOWL · ${aliasTextForThreatActor(selItem.bowl.echelon_role, actor)}`} tone="purple" />
                <Text style={styles.detTitle}>{selItem.bowl.name}</Text>
                <Text style={styles.detSub}>
                  {`${selItem.bowl.mgrs} · ${selItem.bowl.width_label} · ${selItem.bowl.flat_pct}% Flat (${selItem.bowl.slope_med_deg}° med)`}
                </Text>

                <View style={styles.actionRow}>
                  <TacticalPillButton
                    label="2D Map →"
                    style={{ flex: 1 }}
                    onPress={() => {
                      const xy = selItem.bowl.xy || selItem.bowl.center || [545000, 3926000];
                      dispatchMapCommand({
                        type: 'FLY_WORLD',
                        x: xy[0],
                        y: xy[1],
                        zoom: 6.0,
                        enableDoors: true,
                        highlightRouteKey: selItem.key,
                      });
                      router.navigate('/map');
                    }}
                  />
                  <TacticalPillButton
                    label="3D Live Map →"
                    ember
                    style={{ flex: 1 }}
                    onPress={() => {
                      const xy = selItem.bowl.xy || selItem.bowl.center || [545000, 3926000];
                      dispatchMapCommand({
                        type: 'FLY_WORLD',
                        x: xy[0],
                        y: xy[1],
                        zoom: 6.0,
                        enableDoors: true,
                        enable3d: true,
                        camDistM: 7400,
                        pitchDeg: 38,
                        highlightRouteKey: selItem.key,
                      });
                      router.navigate('/map');
                    }}
                  />
                </View>

                <View style={styles.sectionBox}>
                  <Text style={styles.boxKicker}>INTERACTIVE 3D RECONSOLIDATION BOWL SAND-TABLE</Text>
                  <RouteOrBowl3dSandTableEmbed
                    routeKey={selItem.key}
                    deckKeys={items.map((it) => it.key)}
                    height={314}
                    onSelectRouteKey={(nextK) => setSelectedKey(nextK)}
                  />
                </View>

                <View style={styles.sectionBox}>
                  <Text style={styles.boxKicker}>STAGING & REFUEL / PAA SIGNIFICANCE</Text>
                  <Text style={styles.bodyTxt}>{aliasTextForThreatActor(selItem.bowl.s2_note, actor)}</Text>
                </View>
              </TacticalGlassView>
            ) : selItem.kind === 'MSR' && selItem.msr ? (
              <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.dossier}>
                <TacticalBadge
                  label={`${selItem.badge} · ${String(selItem.msr.surface || 'Surveyed Route').toUpperCase()}`}
                  tone={selItem.tone}
                />
                <Text style={styles.detTitle}>{selItem.msr.name}</Text>
                <Text style={styles.detSub}>
                  {`${selItem.msr.crux_mgrs || selItem.msr.start_mgrs || ''} · ${selItem.msr.length_km} km · ${selItem.msr.min_elev_m ?? 750}–${selItem.msr.max_elev_m ?? 1120} m (+${selItem.msr.gain_m ?? 140}m) · p90 ${selItem.msr.slope_p90_deg}°`}
                </Text>

                <View style={styles.actionRow}>
                  <TacticalPillButton
                    label="2D Route →"
                    style={{ flex: 1 }}
                    onPress={() => {
                      const cxy = selItem.msr.crux_xy || selItem.msr.mid_xy || [541000, 3900000];
                      const isTrail = selItem.msr.route_class === 'MOUNTAIN_TRAIL';
                      dispatchMapCommand({
                        type: 'FLY_WORLD',
                        x: cxy[0],
                        y: cxy[1],
                        zoom: isTrail ? 10.5 : 6.2,
                        highlightRouteKey: selItem.key,
                      });
                      router.navigate('/map');
                    }}
                  />
                  <TacticalPillButton
                    label="3D Route →"
                    ember
                    style={{ flex: 1 }}
                    onPress={() => {
                      const cxy = selItem.msr.crux_xy || selItem.msr.mid_xy || [541000, 3900000];
                      const isTrail = selItem.msr.route_class === 'MOUNTAIN_TRAIL';
                      dispatchMapCommand({
                        type: 'FLY_WORLD',
                        x: cxy[0],
                        y: cxy[1],
                        zoom: isTrail ? 10.5 : 6.2,
                        enable3d: true,
                        camDistM: isTrail ? 4800 : 7800,
                        pitchDeg: 38,
                        highlightRouteKey: selItem.key,
                      });
                      router.navigate('/map');
                    }}
                  />
                </View>

                <View style={styles.sectionBox}>
                  <Text style={styles.boxKicker}>
                    {selItem.msr.route_class === 'MOUNTAIN_TRAIL'
                      ? 'INTERACTIVE 3D 81ST ISV / DISMOUNT TRAIL SAND-TABLE'
                      : 'INTERACTIVE 3D BARE-EARTH LiDAR MSR / ASR SAND-TABLE'}
                  </Text>
                  <RouteOrBowl3dSandTableEmbed
                    routeKey={selItem.key}
                    deckKeys={items.map((it) => it.key)}
                    height={314}
                    onSelectRouteKey={(nextK) => setSelectedKey(nextK)}
                  />
                </View>

                <View style={styles.sectionBox}>
                  <Text style={styles.boxKicker}>BARE-EARTH ELEVATION & SLOPE GRADE PROFILE</Text>
                  <NativeRouteElevationProfileSvg route={selItem.msr} />
                </View>

                <View style={styles.kvGrid}>
                  <View style={styles.kvCell}>
                    <Text style={styles.kvK}>Route Length</Text>
                    <Text style={styles.kvV}>{`${selItem.msr.length_km} km`}</Text>
                  </View>
                  <View style={styles.kvCell}>
                    <Text style={styles.kvK}>90th-Pct LiDAR Slope</Text>
                    <Text style={styles.kvV}>{`${selItem.msr.slope_p90_deg}°`}</Text>
                  </View>
                  <View style={styles.kvCell}>
                    <Text style={styles.kvK}>Elevation Band</Text>
                    <Text style={styles.kvV}>
                      {`${selItem.msr.min_elev_m ?? '--'}–${selItem.msr.max_elev_m ?? '--'} m`}
                    </Text>
                  </View>
                  <View style={styles.kvCell}>
                    <Text style={styles.kvK}>Cumulative Climb</Text>
                    <Text style={styles.kvV}>{`+${selItem.msr.gain_m ?? '--'} m`}</Text>
                  </View>
                </View>

                <View style={styles.sectionBox}>
                  <Text style={styles.boxKicker}>S2 TRAFFICABILITY & ENEMY MOBILITY ASSESSMENT</Text>
                  <Text style={styles.bodyTxt}>
                    {aliasTextForThreatActor(
                      selItem.msr.s2_assessment ||
                        `${selItem.msr.surface} (${selItem.msr.length_km} km, p90 ${selItem.msr.slope_p90_deg}°).`,
                      actor,
                    )}
                  </Text>
                </View>

                <View style={[styles.sectionBox, { borderColor: 'rgba(16, 185, 129, 0.45)' }]}>
                  <Text style={[styles.boxKicker, { color: '#6ee7b7' }]}>
                    81ST MBCT (ISV) TACTICAL EMPLOYMENT & COUNTER-MOBILITY PLAY
                  </Text>
                  <Text style={styles.bodyTxt}>
                    {selItem.msr.isv_play ||
                      'Exploit >18° flank crags and pass choke transitions for asymmetric ATGM & FASCAM ambush.'}
                  </Text>
                </View>
              </TacticalGlassView>
            ) : (
              <TacticalGlassView variant="regular" borderRadius={20} contentStyle={styles.dossier}>
                <TacticalBadge label={selItem.badge} tone={selItem.tone} />
                <Text style={styles.detTitle}>{selItem.title}</Text>
                <Text style={styles.detSub}>{selItem.sub}</Text>
                <TacticalPillButton label="Open Live Wargame Map →" ember onPress={() => router.navigate('/map')} />
              </TacticalGlassView>
            )}
          </ScrollView>
        ) : (
          /* FULL-BLEED FILTERABLE & SEARCHABLE NATIVE LIST (scrolls seamlessly behind top & bottom Liquid Glass!) */
          <FlatList
            data={items}
            keyExtractor={(it) => it.key}
            showsVerticalScrollIndicator={false}
            keyboardShouldPersistTaps="handled"
            contentContainerStyle={{
              paddingTop: scrollPadTop,
              paddingBottom: scrollPadBot,
              paddingHorizontal: 14,
              gap: 8,
            }}
            ListHeaderComponent={
              <TacticalGlassView variant="regular" borderRadius={18} style={{ marginBottom: 2 }} contentStyle={styles.toolbar}>
                <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
                  {(
                    [
                      ['ALL_PASSES', `All ${passCount} Passes`],
                      ['ACTIVE_GATES', `${activeGateCount} Active Gates`],
                      ['OFFICIAL_OPS', `${opCount} OPs & COPs`],
                      ['KEY_TERRAIN', `K1–K${ktCount} Key Terrain`],
                      ['ISV_CRAGS', 'ISV Crags (≤125m)'],
                      ['DOORS_BOWLS', `${doorCount} Doors & ${bowlCount} Bowls`],
                      ['MSRS', `${msrCount} MSRs & Trails`],
                    ] as const
                  ).map(([id, lbl]) => (
                    <TacticalPillButton
                      key={id}
                      label={lbl}
                      active={cat === id}
                      onPress={() => setCat(id)}
                    />
                  ))}
                </ScrollView>
                {cat === 'OFFICIAL_OPS' ? (
                  <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
                    {(
                      [
                        ['ALL', `All ${opCount} OPs & COPs`],
                        ['NAMED_OP', '7 Named OPs'],
                        ['HILL_OP', '10 Hilltop OPs'],
                        ['COP', '11 Combat Outposts'],
                      ] as const
                    ).map(([oid, olbl]) => (
                      <TacticalPillButton
                        key={oid}
                        label={olbl}
                        active={opKindFilter === oid}
                        onPress={() => setOpKindFilter(oid)}
                      />
                    ))}
                  </ScrollView>
                ) : null}
                {cat === 'KEY_TERRAIN' ? (
                  <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
                    {(
                      [
                        ['ALL', `All ${ktCount} Ranked`],
                        ['DECISIVE', '★ 4 Decisive (FM 3-90)'],
                        ['KEY', '9 Key Terrain'],
                        ['CONDITIONAL', '4 Conditional / FOBs'],
                      ] as const
                    ).map(([tid, tlbl]) => (
                      <TacticalPillButton
                        key={tid}
                        label={tlbl}
                        active={ktTierFilter === tid}
                        onPress={() => setKtTierFilter(tid)}
                      />
                    ))}
                  </ScrollView>
                ) : null}
                <TextInput
                  value={query}
                  onChangeText={setQuery}
                  placeholder={`Filter ${passCount} passes, ${opCount} OPs/COPs, MGRS, K1–K${ktCount}…`}
                  placeholderTextColor="#b4ad9f"
                  style={styles.search}
                />
              </TacticalGlassView>
            }
            renderItem={({ item }) => (
              <Pressable
                onPress={() => {
                  triggerHaptic('light');
                  setSelectedKey(item.key);
                }}>
                <TacticalGlassView variant="regular" interactive borderRadius={18} contentStyle={styles.listRow}>
                  <View style={{ flex: 1, gap: 3 }}>
                    <Text style={styles.rowTitle}>{item.title}</Text>
                    <Text style={styles.rowSub}>{item.sub}</Text>
                  </View>
                  <TacticalBadge label={item.badge} tone={item.tone} />
                </TacticalGlassView>
              </Pressable>
            )}
          />
        )}
      </View>
    </DesertTopoBackdrop>
  );
}

function PassDossierCard({
  pass,
  badge,
  tone,
  onJumpKt,
}: {
  pass: PassRecord;
  badge: string;
  tone: BadgeTone;
  onJumpKt?: (ktId: string) => void;
}) {
  const actor: ThreatActorId = useThreatActor();
  const w18 = Math.round(pass.throat_width_18deg_m || 0);
  const w25 = Math.round(pass.throat_width_25deg_m || 0);
  const flanks = pass.flank_crest_elev_m || [pass.saddle_elev_m + 60, pass.saddle_elev_m + 80];

  return (
    <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.dossier}>
      <TacticalBadge label={`${badge} · ${pass.sector.replace(/_/g, ' ')}`} tone={tone} />
      <Text style={styles.detTitle}>{pass.name}</Text>
      <Text style={styles.detSub}>
        {`${pass.mgrs_8} · Saddle ${pass.saddle_elev_m.toFixed(1)} m · ${pass.dem_source}`}
      </Text>

      <View style={styles.actionRow}>
        <TacticalPillButton
          label="Map Route →"
          ember
          style={{ flex: 1 }}
          onPress={() => {
            dispatchMapCommand({ type: 'SELECT_PASS', passId: pass.id, zoom: 22, hideSheet: true });
            router.navigate('/map');
          }}
        />
        <TacticalPillButton
          label="Drop FASCAM"
          style={{ flex: 1 }}
          onPress={() => {
            dispatchMapCommand({ type: 'DROP_FASCAM', passId: pass.id });
            router.navigate('/map');
          }}
        />
        <TacticalPillButton
          label="COFM Wargame →"
          style={{ flex: 1 }}
          onPress={() => {
            const az = ((pass.corridor_azimuth_deg || 180) * Math.PI) / 180;
            const sx = pass.true_saddle_xy[0];
            const sy = pass.true_saddle_xy[1];
            const flankOff = Math.max(450, Math.min(1100, (pass.throat_width_18deg_m || 250) * 1.4));
            openCofmWargame({
              origin: makeCofmPointFromUtm(
                sx + Math.cos(az) * flankOff,
                sy - Math.sin(az) * flankOff,
                `${pass.short_name || pass.name} Shoulder`,
              ),
              objective: makeCofmPointFromUtm(
                sx,
                sy,
                pass.short_name || pass.name,
                `PASS:${pass.id}`,
                pass.mgrs_8,
                pass.saddle_elev_m,
              ),
              title: `Turn 1 · ${pass.short_name || pass.name}`,
            });
          }}
        />
        {pass.linked_kt_id && onJumpKt ? (
          <TacticalPillButton
            label={`Shoulders (${pass.linked_kt_id}) →`}
            style={{ flex: 1 }}
            onPress={() => onJumpKt(pass.linked_kt_id!)}
          />
        ) : null}
      </View>

      {/* Interactive 360° 3D Isometric Cutaway Sand-Table */}
      <View style={styles.sectionBox}>
        <Text style={styles.boxKicker}>INTERACTIVE 3D ISOMETRIC SAND-TABLE & PASS ROUTE</Text>
        <Pass3dSandTableEmbed passId={pass.id} height={254} />
      </View>

      {/* Native Vector Local Canyon Cross-Section */}
      <View style={styles.sectionBox}>
        <Text style={styles.boxKicker}>LOCAL CANYON CROSS-SECTION (A–A′ · REAL DEM RAYCAST)</Text>
        <NativePassCrossSectionSvg pass={pass} />
      </View>

      {/* Quantitative Metrics Grid */}
      <View style={styles.kvGrid}>
        <MetricCell k="≤18° Wheeled Throat" v={`${w18} m`} />
        <MetricCell k="≤25° Tracked Width" v={w25 >= 1000 ? `${(w25 / 1000).toFixed(2)} km` : `${w25} m`} />
        <MetricCell k="Flank Walls (L / R)" v={`${Math.round(flanks[0])} / ${Math.round(flanks[1])} m`} />
        <MetricCell k="Wall Incision" v={`${Math.round(pass.relief_incision_m || 0)} m`} />
        <MetricCell k="Slope (p50 / p90)" v={`${pass.floor_slope_p50_deg}° / ${pass.approach_slope_p90_deg}°`} />
        <MetricCell k="Corridor Azimuth" v={`${Math.round(pass.corridor_azimuth_deg)}°`} />
      </View>

      <View style={styles.sectionBox}>
        <Text style={styles.boxKicker}>OPFOR VS. 81ST MBCT (ISV) TACTICAL ASSESSMENT</Text>
        <Text style={styles.bodyTxt}>{aliasTextForThreatActor(pass.tactical_assessment, actor)}</Text>
      </View>
    </TacticalGlassView>
  );
}

function KeyTerrainDossierCard({
  kt,
  badge,
  tone,
  onJumpPass,
  isOfficialOp = false,
}: {
  kt: KeyTerrainRecord;
  badge: string;
  tone: BadgeTone;
  onJumpPass?: (passId: string) => void;
  isOfficialOp?: boolean;
}) {
  const actor: ThreatActorId = useThreatActor();
  const arch = (kt.source_map || kt.archetype || 'KEY_TERRAIN').replace(/_/g, ' ');
  return (
    <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.dossier}>
      <TacticalBadge label={`${badge} · ${arch.toUpperCase()}`} tone={tone} />
      <Text style={styles.detTitle}>{isOfficialOp ? kt.name : `${kt.kt_id} — ${kt.name}`}</Text>
      <Text style={styles.detSub}>
        {`${kt.mgrs} · ${kt.elev_m.toFixed(1)} m (+${Math.round(kt.prominence_2km_m || 20)}m prom) · ${kt.dem_source || '4m Raven LiDAR'}`}
      </Text>

      <View style={styles.actionRow}>
        <TacticalPillButton
          label="Map & Viewshed →"
          ember
          style={{ flex: 1.15 }}
          onPress={() => {
            dispatchMapCommand({ type: 'SELECT_KT', ktId: kt.kt_id, zoom: isOfficialOp ? 11.5 : 10.5 });
            router.navigate('/map');
          }}
        />
        {isOfficialOp ? (
          <TacticalPillButton
            label="Deploy 3D OP →"
            style={{ flex: 1 }}
            onPress={() => {
              dispatchMapCommand({
                type: 'DROP_OP',
                x: kt.x,
                y: kt.y,
                label: kt.short_name || kt.name,
                zoom: 11.5,
              });
              dispatchMapCommand({
                type: 'FLY_WORLD',
                x: kt.x,
                y: kt.y,
                zoom: 11.5,
                enable3d: true,
                camDistM: 5400,
                pitchDeg: 40,
              });
              router.navigate('/map');
            }}
          />
        ) : null}
        {kt.linked_pass_id && onJumpPass ? (
          <TacticalPillButton
            label="Pass Floor →"
            style={{ flex: 0.95 }}
            onPress={() => onJumpPass(kt.linked_pass_id!)}
          />
        ) : null}
        <TacticalPillButton
          label="COFM Wargame →"
          style={{ flex: 1 }}
          onPress={() => {
            const azRad = ((kt.overwatch_az_deg ?? 90) * Math.PI) / 180;
            const tgt = kt.controlled_targets?.[0];
            const bx = tgt ? tgt.xy[0] : kt.x + Math.sin(azRad) * 2200;
            const by = tgt ? tgt.xy[1] : kt.y + Math.cos(azRad) * 2200;
            openCofmWargame({
              origin: makeCofmPointFromUtm(
                kt.x,
                kt.y,
                isOfficialOp ? kt.name : `${kt.kt_id} ${kt.short_name || kt.name}`,
                `KT:${kt.kt_id}`,
                kt.mgrs,
                kt.elev_m,
              ),
              objective: makeCofmPointFromUtm(bx, by, tgt?.label || `${kt.short_name || kt.kt_id} EA`),
              title: `Turn 1 · ${isOfficialOp ? kt.name : kt.kt_id} Overwatch`,
            });
          }}
        />
      </View>

      {/* ATP 2-01.3 / FM 3-90 100-Point Key vs. Decisive Terrain Rubric & 3-COA Matrix */}
      {!isOfficialOp ? (
        <View style={styles.sectionBox}>
          <Text style={[styles.boxKicker, { color: '#fde047' }]}>
            {`WHY ${kt.tier_label || 'KEY TERRAIN'} — 100-PT ATP 2-01.3 / FM 3-90 RUBRIC & COA MATRIX`}
          </Text>
          <NativeKeyTerrainRubricSvg kt={kt} />
          {kt.why_classification ? (
            <Text style={styles.bodyTxt}>{aliasTextForThreatActor(kt.why_classification, actor)}</Text>
          ) : null}
          {kt.bypass_test ? (
            <Text style={[styles.bodyTxt, { color: '#bae6fd', fontSize: 13.6 }]}>
              {`Bypass & Chokepoint Test: ${aliasTextForThreatActor(kt.bypass_test, actor)}`}
            </Text>
          ) : null}
          {kt.loss_consequence ? (
            <Text style={[styles.bodyTxt, { color: '#fecaca', fontSize: 13.6 }]}>
              {`If Ceded to ${actor === 'OLVANA' ? '11th ACR (OPAA Role)' : '11th ACR'}: ${aliasTextForThreatActor(kt.loss_consequence, actor)}`}
            </Text>
          ) : null}
        </View>
      ) : null}

      {/* Interactive 360° 3D Bare-Earth LiDAR Viewshed & Overwatch Sand-Table */}
      <View style={styles.sectionBox}>
        <Text style={styles.boxKicker}>
          INTERACTIVE 3D LIDAR SAND-TABLE (TAP ⤢ FULL 3D OR ⚡ 3D ACTIONS FOR BLUE/RED SIGHTLINES)
        </Text>
        <KeyTerrain3dSandTableEmbed ktId={kt.kt_id} height={272} />
      </View>

      {/* Native Dual-Panel 360° Viewshed Rose & 4.0 km Grazing-LOS Profile */}
      <View style={styles.sectionBox}>
        <Text style={styles.boxKicker}>
          {`360° VIEWSHED ROSE & 4.0 KM GRAZING-LOS PROFILE (${kt.overwatch_label || 'PRIMARY SECTOR'})`}
        </Text>
        <NativeKeyTerrainViewshedSvg kt={kt} />
      </View>

      <View style={styles.kvGrid}>
        <MetricCell k="LiDAR Elevation" v={`${kt.elev_m.toFixed(1)} m`} />
        <MetricCell k="2 km Prominence" v={`+${Math.round(kt.prominence_2km_m || 20)} m`} />
        <MetricCell k="Javelin 2.5 km LOS" v={`${(kt.vis_2500m_pct ?? 60).toFixed(1)}%`} />
        <MetricCell k="TOW-2B 3.75 km LOS" v={`${(kt.vis_3750m_pct ?? 55).toFixed(1)}%`} />
        <MetricCell k="Overwatch Bearing" v={`${Math.round(kt.overwatch_az_deg ?? 90)}°`} />
        <MetricCell k="Bare-Earth Source" v={kt.dem_source || '4m Raven LiDAR'} />
      </View>

      {kt.controlled_targets && kt.controlled_targets.length > 0 ? (
        <View style={styles.sectionBox}>
          <Text style={styles.boxKicker}>CONTROLLED PASSES & CORRIDOR SIGHTLINES</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
            {kt.controlled_targets.map((t, i) => (
              <TacticalBadge
                key={`${t.label}-${i}`}
                label={`${t.label} · ${t.dist_km}km (${Math.round(t.bearing_deg)}°) · ${t.los_clear ? 'CLEAR LOS' : 'MASKED'}`}
                tone={t.los_clear ? 'emerald' : 'amber'}
              />
            ))}
          </View>
        </View>
      ) : null}

      <View style={styles.sectionBox}>
        <Text style={styles.boxKicker}>TACTICAL SIGNIFICANCE</Text>
        <Text style={styles.bodyTxt}>{aliasTextForThreatActor(kt.description, actor)}</Text>
      </View>

      {kt.blue_81st_play ? (
        <View style={styles.sectionBox}>
          <Text style={styles.boxKicker}>81ST MBCT (ISV) SEIZURE / RETENTION PLAY</Text>
          <Text style={styles.bodyTxt}>{aliasTextForThreatActor(kt.blue_81st_play, actor)}</Text>
        </View>
      ) : null}

      {kt.red_opfor_use ? (
        <View style={styles.sectionBox}>
          <Text style={[styles.boxKicker, { color: '#fca5a5' }]}>
            {actor === 'OLVANA' ? '11TH ACR (OPAA ROLE) THREAT USE' : '11TH ACR OPFOR THREAT USE'}
          </Text>
          <Text style={styles.bodyTxt}>{aliasTextForThreatActor(kt.red_opfor_use, actor)}</Text>
        </View>
      ) : null}
    </TacticalGlassView>
  );
}

function MetricCell({ k, v }: { k: string; v: string }) {
  return (
    <View style={styles.kvCell}>
      <Text style={styles.kvK}>{k}</Text>
      <Text style={styles.kvV}>{v}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
  },
  floatingHeaderWrap: {
    position: 'absolute',
    left: 14,
    right: 14,
    zIndex: 30,
  },
  toolbar: {
    padding: 10,
    gap: 8,
  },
  search: {
    backgroundColor: 'rgba(15, 14, 12, 0.52)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.28)',
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 8,
    color: '#ffffff',
    fontSize: 16,
  },
  listRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 14,
    paddingVertical: 12,
    gap: 10,
  },
  rowTitle: {
    color: '#ffffff',
    fontSize: 15,
    fontWeight: '800',
  },
  rowSub: {
    color: '#e2dcd0',
    fontSize: 12.6,
  },
  backBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: 8,
    gap: 6,
  },
  posTxt: {
    color: '#e2dcd0',
    fontSize: 12.5,
    fontWeight: '800',
  },
  dossier: {
    padding: 16,
    gap: 12,
  },
  detTitle: {
    color: '#ffffff',
    fontSize: 21,
    fontWeight: '800',
  },
  detSub: {
    color: '#e5dfd3',
    fontSize: 13.2,
    lineHeight: 18.5,
  },
  actionRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  sectionBox: {
    padding: 12,
    borderRadius: 14,
    backgroundColor: 'rgba(15, 14, 12, 0.44)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.20)',
    gap: 8,
  },
  boxKicker: {
    color: '#7dd3fc',
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 0.35,
  },
  bodyTxt: {
    color: '#f5f0e6',
    fontSize: 14,
    lineHeight: 20.5,
  },
  kvGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  kvCell: {
    width: '48%',
    padding: 10,
    borderRadius: 11,
    backgroundColor: 'rgba(255, 255, 255, 0.08)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.18)',
    gap: 2,
  },
  kvK: {
    color: '#ded8cb',
    fontSize: 12,
    fontWeight: '600',
  },
  kvV: {
    color: '#ffffff',
    fontSize: 14.5,
    fontWeight: '800',
  },
});
