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
  Nai3dSandTableEmbed,
  type Nai3dMetricsPayload,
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
  aliasTextForThreatActor,
  dispatchMapCommand,
  mapNaiDepthZoneForActor,
  OLVANA_OPAA_PACK,
  S2_CATALOG,
  studyFocusState,
  useThreatActor,
  type IcPlannerDossier,
  type OpaaDispersedPaaPlaybook,
  type QuadrantNaiRecord,
  type ThreatActorId,
} from '@/data/s2Store';

interface NaiListItem {
  key: string;
  kind: 'QNAI' | 'PAA' | 'ENAI';
  title: string;
  sub: string;
  badge: string;
  tone: BadgeTone;
  qnai?: QuadrantNaiRecord;
  raw?: any;
}

export default function NaiDeckScreen() {
  const insets = useSafeAreaInsets();
  const actor = useThreatActor();
  const [quad, setQuad] = useState('ALL');
  const [mode, setMode] = useState<'deck' | 'quiz'>('deck');
  const [query, setQuery] = useState('');
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [naiMetrics, setNaiMetrics] = useState<Nai3dMetricsPayload | null>(null);
  const [opReq, setOpReq] = useState<{ seq: number; opIdx?: number; showRecOps?: boolean } | null>(null);
  const [icTab, setIcTab] = useState<'PLAYBOOK' | 'TIMELINE' | 'ASSETS' | 'TERRAIN'>('PLAYBOOK');
  const [postureFilter, setPostureFilter] = useState<'DEFENSE' | 'OFFENSE'>('DEFENSE');

  useFocusEffect(
    useCallback(() => {
      if (studyFocusState.quizDomain === 'nais') {
        setMode('quiz');
        studyFocusState.quizDomain = null;
      } else if (studyFocusState.naiItemKey) {
        const k = studyFocusState.naiItemKey;
        studyFocusState.naiItemKey = null;
        if (k.startsWith('PAA:')) setQuad('RED_PAA');
        else if (k.startsWith('ENAI:')) setQuad('RED_ENAI');
        else setQuad('ALL');
        setMode('deck');
        setSelectedKey(k);
      } else if (studyFocusState.naiCode) {
        setQuad('ALL');
        setMode('deck');
        setSelectedKey(`QNAI:${studyFocusState.naiCode}`);
        studyFocusState.naiCode = null;
      }
      const sub = BackHandler.addEventListener('hardwareBackPress', () => {
        if (mode === 'quiz') {
          setMode('deck');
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

  const items: NaiListItem[] = useMemo(() => {
    let raw: NaiListItem[] = [];
    if (quad === 'RED_PAA') {
      raw = S2_CATALOG.redPaas.map((p) => {
        const prefix = String(p.code || p.id || '');
        const nm = String(p.name || '');
        const pb =
          actor === 'OLVANA'
            ? OLVANA_OPAA_PACK.wargameEngine?.dispersedPaaPlaybooks?.[p.id]
            : undefined;
        return {
          key: `PAA:${p.id}`,
          kind: 'PAA',
          title: pb ? pb.name : nm.startsWith(prefix) ? nm : `${prefix} · ${nm}`,
          sub: pb
            ? `${p.mgrs || ''} · ${pb.primarySystem} · <${pb.scootDwellSec}s Scoot`
            : `${p.mgrs || ''} · ${aliasTextForThreatActor(p.systems || '2S19 / BM-21', actor)}`,
          badge: 'RED PAA',
          tone: 'crimson',
          raw: p,
        };
      });
    } else if (quad === 'RED_ENAI') {
      raw = S2_CATALOG.redEnais.map((e) => {
        const prefix = String(e.code || e.id || '');
        const nm = String(e.name || '');
        return {
          key: `ENAI:${e.id}`,
          kind: 'ENAI',
          title: nm.startsWith(prefix) ? nm : `${prefix} · ${nm}`,
          sub: `${e.mgrs || ''} · ${aliasTextForThreatActor(e.sensor || 'Orlan-10 / BRM-3K', actor)}`,
          badge: 'ENEMY NAI',
          tone: 'amber',
          raw: e,
        };
      });
    } else {
      const src =
        quad === 'ALL'
          ? S2_CATALOG.quadrantNais
          : S2_CATALOG.quadrantNais.filter((n) => n.quadrant === quad);
      raw = src.map((n) => ({
        key: `QNAI:${n.nai_code}`,
        kind: 'QNAI',
        title: `${n.nai_code} · ${n.name}`,
        sub: `${n.mgrs_full} · LTIOV ${n.ltiov}`,
        badge: n.pir_ref,
        tone: 'cyan',
        qnai: n,
      }));
    }
    const q = query.trim().toLowerCase();
    if (!q) return raw;
    return raw.filter((it) => {
      const rawInd = it.qnai?.short_indicator || '';
      const aliasedInd = aliasTextForThreatActor(rawInd, actor);
      const mappedZone = it.qnai?.ic_dossier?.depth_zone
        ? mapNaiDepthZoneForActor(it.qnai.ic_dossier.depth_zone, it.qnai.quadrant, actor)
        : '';
      const pbMix =
        actor === 'OLVANA' && it.kind === 'PAA' && it.raw?.id
          ? OLVANA_OPAA_PACK.wargameEngine?.dispersedPaaPlaybooks?.[it.raw.id]?.systemMix || ''
          : '';
      return `${it.title} ${it.sub} ${it.badge} ${rawInd} ${aliasedInd} ${mappedZone} ${pbMix}`
        .toLowerCase()
        .includes(q);
    });
  }, [actor, quad, query]);

  const selIdx = selectedKey ? items.findIndex((x) => x.key === selectedKey) : -1;
  const selItem = selIdx >= 0 ? items[selIdx] : null;

  const topFloatY = Math.max(10, insets.top + 4);
  const scrollPadTop = topFloatY + 72;
  const scrollPadBot = Math.max(96, insets.bottom + 18);

  return (
    <DesertTopoBackdrop>
      <View style={styles.container}>
        <View pointerEvents="box-none" style={[styles.floatingHeaderWrap, { top: topFloatY }]}>
          <S2BrandGlassHeader
            subtitle="Standard 60-NAI Deck (101–512) · 6 Red PAAs · 10 Enemy NAIs"
            rightSlot={
              <TacticalPillButton
                label={mode === 'quiz' ? '60-NAI Deck' : 'NAI Drill'}
                ember={mode === 'quiz'}
                onPress={() => setMode((m) => (m === 'quiz' ? 'deck' : 'quiz'))}
              />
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
            <NativeQuizCard domain="nais" onClose={() => setMode('deck')} />
          </ScrollView>
        ) : selItem ? (
          <ScrollView
            showsVerticalScrollIndicator={false}
            contentContainerStyle={{
              paddingTop: scrollPadTop,
              paddingBottom: scrollPadBot,
              paddingHorizontal: 14,
              gap: 10,
            }}>
            <TacticalGlassView variant="regular" borderRadius={16} contentStyle={styles.backBar}>
              <TacticalPillButton label={`← All ${items.length}`} onPress={() => setSelectedKey(null)} />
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

            {selItem.kind === 'QNAI' && selItem.qnai ? (
              <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.dossier}>
                <TacticalBadge label={`${selItem.qnai.quad_label} · ${selItem.qnai.pir_ref}`} tone="cyan" />
                <Text style={styles.detTitle}>{`${selItem.qnai.nai_code} — ${selItem.qnai.name}`}</Text>
                <Text style={styles.detSub}>
                  {`Center: ${selItem.qnai.mgrs_full} · Elev: ${selItem.qnai.elev_range} · LTIOV: ${selItem.qnai.ltiov}`}
                </Text>
                {selItem.qnai.ic_dossier?.depth_zone ? (
                  <View style={styles.fiveSpaceTopBanner}>
                    <Text style={styles.fiveSpaceTopKicker}>
                      {actor === 'OLVANA'
                        ? 'ATP 7-100.3 FIVE-SPACE / OPERATIONAL-SYSTEM ZONE'
                        : 'TC 7-100.2 DOCTRINAL DEPTH SECTOR'}
                    </Text>
                    <Text style={styles.fiveSpaceTopVal}>
                      {mapNaiDepthZoneForActor(
                        selItem.qnai.ic_dossier.depth_zone,
                        selItem.qnai.quadrant,
                        actor,
                      )}
                    </Text>
                  </View>
                ) : null}

                <View style={styles.actionRow}>
                  <TacticalPillButton
                    label="2D Map →"
                    style={{ flex: 1 }}
                    onPress={() => {
                      dispatchMapCommand({
                        type: 'FLY_WORLD',
                        x: selItem.qnai!.cx,
                        y: selItem.qnai!.cy,
                        zoom: 12,
                        enableNais: true,
                        highlightNaiCode: selItem.qnai!.nai_code,
                      });
                      router.navigate('/map');
                    }}
                  />
                  <TacticalPillButton
                    label="3D Map →"
                    ember
                    style={{ flex: 1 }}
                    onPress={() => {
                      dispatchMapCommand({
                        type: 'FLY_WORLD',
                        x: selItem.qnai!.cx,
                        y: selItem.qnai!.cy,
                        zoom: 12,
                        enableNais: true,
                        enable3d: true,
                        camDistM: 5200,
                        pitchDeg: 38,
                        highlightNaiCode: selItem.qnai!.nai_code,
                      });
                      router.navigate('/map');
                    }}
                  />
                  <TacticalPillButton
                    label="SPOTREP →"
                    style={{ flex: 1 }}
                    onPress={() => {
                      dispatchMapCommand({
                        type: 'FLY_WORLD',
                        x: selItem.qnai!.cx,
                        y: selItem.qnai!.cy,
                        zoom: 8,
                        enableNais: true,
                        spotrepMgrs: selItem.qnai!.mgrs_full,
                        highlightNaiCode: selItem.qnai!.nai_code,
                      });
                      router.navigate('/map');
                    }}
                  />
                </View>

                <View style={styles.sectionBox}>
                  <Text style={styles.boxKicker}>
                    {`3D BARE-EARTH LiDAR SECTOR (${
                      naiMetrics?.naiKey === selItem.key && naiMetrics.spanKm
                        ? `${naiMetrics.spanKm}×${naiMetrics.spanKm} KM`
                        : `${((selItem.qnai.xmax - selItem.qnai.xmin) / 1000).toFixed(1)}×${((selItem.qnai.ymax - selItem.qnai.ymin) / 1000).toFixed(1)} KM`
                    })`}
                  </Text>
                  <Nai3dSandTableEmbed
                    naiKey={selItem.key}
                    deckKeys={items.map((it) => it.key)}
                    height={306}
                    externalOpReq={opReq}
                    onMetricsChange={setNaiMetrics}
                    onSelectNaiKey={(nextK) => setSelectedKey(nextK)}
                  />
                </View>

                <RecommendedOpsAndIngressPanel
                  itemKey={selItem.key}
                  codeLabel={selItem.qnai.nai_code}
                  metrics={naiMetrics?.naiKey === selItem.key ? naiMetrics : null}
                  onSelectOp={(idx) => {
                    triggerHaptic('selection');
                    setOpReq((p) => ({ seq: (p?.seq || 0) + 1, opIdx: idx }));
                  }}
                  onToggleRecOps={(nextShow) => {
                    triggerHaptic('light');
                    setOpReq((p) => ({ seq: (p?.seq || 0) + 1, showRecOps: nextShow }));
                  }}
                />

                <View style={styles.sectionBox}>
                  <Text style={styles.boxKicker}>PRIMARY COLLECTION TRIGGER</Text>
                  <Text style={styles.leadTxt}>
                    {aliasTextForThreatActor(selItem.qnai.short_indicator, actor)}
                  </Text>
                </View>

                {selItem.qnai.ic_dossier ? (
                  <IcPlannerOperationalSections
                    dossier={selItem.qnai.ic_dossier}
                    quadrant={selItem.qnai.quadrant}
                    actor={actor}
                    icTab={icTab}
                    onChangeIcTab={setIcTab}
                    postureFilter={postureFilter}
                    onChangePosture={setPostureFilter}
                    terrainLos={
                      selItem.qnai.terrain_los
                        ? aliasTextForThreatActor(selItem.qnai.terrain_los, actor)
                        : undefined
                    }
                    callHpt={
                      selItem.qnai.call_hpt
                        ? aliasTextForThreatActor(selItem.qnai.call_hpt, actor)
                        : undefined
                    }
                  />
                ) : null}
              </TacticalGlassView>
            ) : (
              (() => {
                const paaPlaybook: OpaaDispersedPaaPlaybook | undefined =
                  actor === 'OLVANA' && selItem.kind === 'PAA' && selItem.raw?.id
                    ? OLVANA_OPAA_PACK.wargameEngine?.dispersedPaaPlaybooks?.[selItem.raw.id]
                    : undefined;
                const paaDepthOverride = paaPlaybook
                  ? `REAR DEFENSE & FIREPOWER STRIKE ZONE · ${paaPlaybook.unit.toUpperCase()} (${Math.round(paaPlaybook.maxRangeM / 1000)} KM REACH · <${paaPlaybook.scootDwellSec}S SCOOT)`
                  : undefined;

                return (
                  <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.dossier}>
                    <TacticalBadge label={selItem.badge} tone={selItem.tone} />
                    <Text style={styles.detTitle}>{selItem.title}</Text>
                    <Text style={styles.detSub}>{selItem.sub}</Text>

                    <View style={styles.actionRow}>
                      <TacticalPillButton
                        label="2D Live Map →"
                        style={{ flex: 1 }}
                        onPress={() => {
                          const xy = selItem.raw?.center_xy || selItem.raw?.xy || [
                            selItem.raw?.x || 553000,
                            selItem.raw?.y || 3915000,
                          ];
                          dispatchMapCommand({
                            type: 'FLY_WORLD',
                            x: xy[0],
                            y: xy[1],
                            zoom: 11.5,
                            enableRedPaas: true,
                          });
                          router.navigate('/map');
                        }}
                      />
                      <TacticalPillButton
                        label="3D Live Map →"
                        ember
                        style={{ flex: 1 }}
                        onPress={() => {
                          const xy = selItem.raw?.center_xy || selItem.raw?.xy || [
                            selItem.raw?.x || 553000,
                            selItem.raw?.y || 3915000,
                          ];
                          dispatchMapCommand({
                            type: 'FLY_WORLD',
                            x: xy[0],
                            y: xy[1],
                            zoom: 11.5,
                            enableRedPaas: true,
                            enable3d: true,
                            camDistM: 5200,
                            pitchDeg: 38,
                          });
                          router.navigate('/map');
                        }}
                      />
                    </View>

                    {paaPlaybook ? <OpaaDispersedPaaWadiSection playbook={paaPlaybook} /> : null}

                    <View style={styles.sectionBox}>
                      <Text style={styles.boxKicker}>
                        {`3D BARE-EARTH LiDAR SECTOR${
                          naiMetrics?.naiKey === selItem.key && naiMetrics.spanKm
                            ? ` (${naiMetrics.spanKm}×${naiMetrics.spanKm} KM)`
                            : ''
                        }`}
                      </Text>
                      <Nai3dSandTableEmbed
                        naiKey={selItem.key}
                        deckKeys={items.map((it) => it.key)}
                        height={306}
                        externalOpReq={opReq}
                        onMetricsChange={setNaiMetrics}
                        onSelectNaiKey={(nextK) => setSelectedKey(nextK)}
                      />
                    </View>

                    <RecommendedOpsAndIngressPanel
                      itemKey={selItem.key}
                      codeLabel={String(selItem.raw?.code || selItem.raw?.id || 'Sector')}
                      metrics={naiMetrics?.naiKey === selItem.key ? naiMetrics : null}
                      onSelectOp={(idx) => {
                        triggerHaptic('selection');
                        setOpReq((p) => ({ seq: (p?.seq || 0) + 1, opIdx: idx }));
                      }}
                      onToggleRecOps={(nextShow) => {
                        triggerHaptic('light');
                        setOpReq((p) => ({ seq: (p?.seq || 0) + 1, showRecOps: nextShow }));
                      }}
                    />

                    <View style={styles.sectionBox}>
                      <Text style={styles.boxKicker}>PRIMARY TARGET / COUNTER-RECON CUE</Text>
                      <Text style={styles.leadTxt}>
                        {aliasTextForThreatActor(
                          selItem.raw?.target_zone ||
                            selItem.raw?.trigger ||
                            selItem.raw?.note ||
                            selItem.raw?.purpose ||
                            '11th ACR doctrinal fires/reconnaissance node.',
                          actor,
                        )}
                      </Text>
                    </View>

                    {selItem.raw?.ic_dossier ? (
                      <IcPlannerOperationalSections
                        dossier={selItem.raw.ic_dossier as IcPlannerDossier}
                        quadrant=""
                        depthZoneOverride={paaDepthOverride}
                        actor={actor}
                        icTab={icTab}
                        onChangeIcTab={setIcTab}
                        postureFilter={postureFilter}
                        onChangePosture={setPostureFilter}
                      />
                    ) : null}
                  </TacticalGlassView>
                );
              })()
            )}
          </ScrollView>
        ) : (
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
                  {[
                    ['ALL', 'All 60 Blue NAIs'],
                    ['100s', '100s NW'],
                    ['200s', '200s NE'],
                    ['300s', '300s Central'],
                    ['400s', '400s South'],
                    ['500s', '500s N-Deep'],
                    ['RED_PAA', `Red PAAs (${S2_CATALOG.redPaas.length})`],
                    ['RED_ENAI', `Enemy NAIs (${S2_CATALOG.redEnais.length})`],
                  ].map(([id, lbl]) => (
                    <TacticalPillButton
                      key={id}
                      label={lbl}
                      active={quad === id}
                      onPress={() => setQuad(id)}
                    />
                  ))}
                </ScrollView>
                <View style={{ flexDirection: 'row', gap: 8 }}>
                  <TacticalPillButton
                    label={`2D ${quad === 'ALL' ? '60-NAI' : quad === 'RED_PAA' ? 'Red PAA' : quad === 'RED_ENAI' ? 'E-NAI' : quad} Overlay →`}
                    style={{ flex: 1 }}
                    onPress={() => {
                      if (quad === 'RED_PAA' || quad === 'RED_ENAI') {
                        dispatchMapCommand({
                          type: 'FLY_WORLD',
                          x: 544500,
                          y: 3915000,
                          zoom: 1.5,
                          enableRedPaas: true,
                        });
                      } else {
                        dispatchMapCommand({
                          type: 'SET_NAI_QUAD_FILTER',
                          quad,
                          fitBounds: true,
                          enable3d: false,
                        });
                      }
                      router.navigate('/map');
                    }}
                  />
                  <TacticalPillButton
                    label={`3D ${quad === 'ALL' ? '60-NAI' : quad === 'RED_PAA' ? 'Red PAA' : quad === 'RED_ENAI' ? 'E-NAI' : quad} Overlay →`}
                    ember
                    style={{ flex: 1 }}
                    onPress={() => {
                      if (quad === 'RED_PAA' || quad === 'RED_ENAI') {
                        dispatchMapCommand({
                          type: 'FLY_WORLD',
                          x: 544500,
                          y: 3915000,
                          zoom: 1.6,
                          enableRedPaas: true,
                          enable3d: true,
                          camDistM: 28000,
                          pitchDeg: 46,
                        });
                      } else {
                        dispatchMapCommand({
                          type: 'SET_NAI_QUAD_FILTER',
                          quad,
                          fitBounds: true,
                          enable3d: true,
                          camDistM: quad === 'ALL' ? 36000 : 21000,
                          pitchDeg: 46,
                        });
                      }
                      router.navigate('/map');
                    }}
                  />
                </View>
                <TextInput
                  value={query}
                  onChangeText={setQuery}
                  placeholder="Search NAI 204, MGRS grid, PIR, HPT…"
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

function RecommendedOpsAndIngressPanel({
  itemKey,
  codeLabel,
  metrics,
  onSelectOp,
  onToggleRecOps,
}: {
  itemKey: string;
  codeLabel: string;
  metrics: Nai3dMetricsPayload | null;
  onSelectOp: (idx: number) => void;
  onToggleRecOps: (nextShow: boolean) => void;
}) {
  const recOps = metrics?.recOps || [];
  const showRec = metrics?.showRecOps !== false;
  const activeIdx = metrics?.activeRecOpIdx ?? 0;
  const activeOp = recOps.find((r) => r.idx === activeIdx) || recOps[0] || null;

  return (
    <View style={[styles.sectionBox, { borderColor: 'rgba(45, 212, 191, 0.45)', gap: 8 }]}>
      <View style={styles.recHeaderRow}>
        <Text style={[styles.boxKicker, { color: '#5eead4', flex: 1 }]}>
          RECOMMENDED OPs (INGRESS & EGRESS)
        </Text>
        <Pressable
          onPress={() => onToggleRecOps(!showRec)}
          style={[styles.recToggleBtn, showRec && styles.recToggleBtnOn]}>
          <Text style={styles.recToggleTxt}>{showRec ? 'OPs: ON' : 'OPs: OFF'}</Text>
        </Pressable>
      </View>

      {recOps.length > 0 ? (
        <>
          <View style={{ flexDirection: 'row', gap: 6 }}>
            {recOps.map((rop) => {
              const isAct = activeIdx === rop.idx;
              return (
                <Pressable
                  key={`${itemKey}:${rop.id}`}
                  onPress={() => onSelectOp(rop.idx)}
                  style={[styles.postureTab, isAct && styles.recOpChipActive]}>
                  <Text style={styles.postureTabTxt} numberOfLines={1}>
                    {`${isAct ? '★ ' : ''}${rop.id} · ${rop.clearPct}%`}
                  </Text>
                </Pressable>
              );
            })}
          </View>

          {activeOp ? (
            <View style={[styles.recOpCard, styles.recOpCardActive]}>
              <View style={styles.recOpTopRow}>
                <View style={{ flex: 1, gap: 2 }}>
                  <Text style={styles.recOpTitle}>
                    {`${activeOp.id} (${activeOp.role}) · ${activeOp.elevM}m`}
                  </Text>
                  <Text style={styles.recOpMeta}>
                    {`${activeOp.mgrs} · ${activeOp.distKm} km @ ${activeOp.azDeg}°`}
                  </Text>
                </View>
                <Text
                  style={[
                    styles.trigTagTxt,
                    { color: activeOp.triggerClear ? '#6ee7b7' : '#fda4af' },
                  ]}>
                  {activeOp.triggerClear ? 'TRIGGER SEEN' : 'MASKED'}
                </Text>
              </View>

              <View style={styles.ingressBar}>
                <Text style={styles.ingressTxt}>
                  {`In/Egress: ${activeOp.routeDistM}m (≤${activeOp.maxRouteSlopeDeg}°, ${activeOp.maskedPct}% Masked) → ${
                    activeOp.isvHide ? 'ISV Hide' : 'Foot Rally'
                  } (${activeOp.hideMgrs})`}
                </Text>
              </View>
            </View>
          ) : null}
        </>
      ) : (
        <Text style={styles.recSubHint}>
          Solving DEM-verified perches with ≤25° dismount climb & masked reverse-slope rally…
        </Text>
      )}

      {(activeOp || metrics?.opWx) ? (
        <TacticalPillButton
          label={`Deploy ${activeOp ? activeOp.id : 'OP'} to 3D Live Map →`}
          ember
          onPress={() => {
            const wx = Number(metrics?.opWx ?? activeOp?.wx ?? 542100);
            const wy = Number(metrics?.opWy ?? activeOp?.wy ?? 3920400);
            const lbl = `${activeOp ? activeOp.id : '81st OP'} (${codeLabel})`;
            dispatchMapCommand({
              type: 'DROP_OP',
              x: wx,
              y: wy,
              label: lbl,
              zoom: 11.5,
            });
            dispatchMapCommand({
              type: 'FLY_WORLD',
              x: wx,
              y: wy,
              zoom: 11.5,
              enableNais: itemKey.startsWith('QNAI:'),
              enableRedPaas: !itemKey.startsWith('QNAI:'),
              enable3d: true,
              camDistM: 5200,
              pitchDeg: 38,
              highlightNaiCode: itemKey.startsWith('QNAI:') ? codeLabel : undefined,
            });
            router.navigate('/map');
          }}
        />
      ) : null}
    </View>
  );
}

function OpaaDispersedPaaWadiSection({ playbook }: { playbook: OpaaDispersedPaaPlaybook }) {
  const reachKm = Math.round(playbook.maxRangeM / 1000);
  return (
    <View style={[styles.sectionBox, styles.opaaPaaCard]}>
      <Text style={[styles.boxKicker, { color: '#fdba74' }]}>
        ATP 7-100.3 DISPERSED 3-PLATOON WADI UTILIZATION & {'<'}55S COUNTERFIRE
      </Text>
      <Text style={styles.opaaPaaUnitTxt}>{`${playbook.unit} · ${playbook.systemMix}`}</Text>

      <View style={styles.opaaPaaMetricGrid}>
        <View style={styles.opaaPaaMetricCell}>
          <Text style={styles.opaaPaaMetricK}>Rear-Defense Reach</Text>
          <Text style={styles.opaaPaaMetricV}>{`${reachKm} km (40–70 km PCL/PHL)`}</Text>
        </View>
        <View style={styles.opaaPaaMetricCell}>
          <Text style={styles.opaaPaaMetricK}>Counterfire Scoot</Text>
          <Text style={[styles.opaaPaaMetricV, { color: '#fde047' }]}>
            {`<${playbook.scootDwellSec}s Digital Scoot`}
          </Text>
        </View>
        <View style={styles.opaaPaaMetricCell}>
          <Text style={styles.opaaPaaMetricK}>3-Plt Wadi Spacing</Text>
          <Text style={styles.opaaPaaMetricV}>
            {`${playbook.dispersionSpacingM[0]}–${playbook.dispersionSpacingM[1]} m (800–1,500m)`}
          </Text>
        </View>
        <View style={styles.opaaPaaMetricCell}>
          <Text style={styles.opaaPaaMetricK}>C-UAS / SHORAD</Text>
          <Text style={[styles.opaaPaaMetricV, { color: '#7dd3fc' }]}>PGZ-09 35mm + HQ-17A</Text>
        </View>
      </View>

      <View style={{ gap: 6 }}>
        {playbook.subHides.map(([dx, dy, label], idx) => (
          <View key={`${playbook.paaId}-hide-${idx}`} style={styles.opaaSubHideRow}>
            <View style={styles.opaaSubHideBadge}>
              <Text style={styles.opaaSubHideBadgeTxt}>{`WADI ${idx + 1}`}</Text>
            </View>
            <Text style={styles.opaaSubHideLbl}>{label}</Text>
            <Text style={styles.opaaSubHideOffset}>
              {`${dx >= 0 ? '+' : ''}${dx}m/${dy >= 0 ? '+' : ''}${dy}m`}
            </Text>
          </View>
        ))}
      </View>

      <View style={styles.opaaScootBox}>
        <Text style={styles.playBodyTxt}>
          <Text style={[styles.playBoldLbl, { color: '#fdba74' }]}>{'<55s Scoot Drill: '}</Text>
          {playbook.scootNote}
        </Text>
        <Text style={styles.playBodyTxt}>
          <Text style={[styles.playBoldLbl, { color: '#7dd3fc' }]}>C-UAS Escort: </Text>
          {playbook.cuasEscortNote}
        </Text>
      </View>
    </View>
  );
}

function IcPlannerOperationalSections({
  dossier,
  quadrant,
  depthZoneOverride,
  actor,
  icTab,
  onChangeIcTab,
  postureFilter,
  onChangePosture,
  terrainLos,
  callHpt,
}: {
  dossier: IcPlannerDossier;
  quadrant?: string;
  depthZoneOverride?: string;
  actor: ThreatActorId;
  icTab: 'PLAYBOOK' | 'TIMELINE' | 'ASSETS' | 'TERRAIN';
  onChangeIcTab: (t: 'PLAYBOOK' | 'TIMELINE' | 'ASSETS' | 'TERRAIN') => void;
  postureFilter: 'DEFENSE' | 'OFFENSE';
  onChangePosture: (p: 'DEFENSE' | 'OFFENSE') => void;
  terrainLos?: string;
  callHpt?: string;
}) {
  const tabs = (terrainLos || callHpt
    ? [
        ['PLAYBOOK', 'Playbook'],
        ['TIMELINE', 'Timeline'],
        ['ASSETS', 'Assets'],
        ['TERRAIN', 'Terrain'],
      ]
    : [
        ['PLAYBOOK', 'Playbook'],
        ['TIMELINE', 'Timeline'],
        ['ASSETS', 'Assets'],
      ]) as readonly ['PLAYBOOK' | 'TIMELINE' | 'ASSETS' | 'TERRAIN', string][];

  const activeTab = !terrainLos && !callHpt && icTab === 'TERRAIN' ? 'PLAYBOOK' : icTab;
  const activePlay = postureFilter === 'DEFENSE' ? dossier.defense_play : dossier.offense_play;
  const resolvedDepthZone =
    depthZoneOverride || mapNaiDepthZoneForActor(dossier.depth_zone, quadrant || '', actor);

  return (
    <View style={[styles.sectionBox, { borderColor: 'rgba(56, 189, 248, 0.42)', gap: 10 }]}>
      <View style={{ gap: 2 }}>
        <Text style={[styles.boxKicker, { color: '#7dd3fc' }]}>
          {aliasTextForThreatActor(dossier.archetype_badge, actor).toUpperCase()}
        </Text>
        <Text style={styles.depthZoneTxt}>{resolvedDepthZone}</Text>
      </View>

      <View style={{ flexDirection: 'row', gap: 5 }}>
        {tabs.map(([tid, lbl]) => (
          <Pressable
            key={tid}
            onPress={() => {
              triggerHaptic('selection');
              onChangeIcTab(tid);
            }}
            style={[styles.postureTab, activeTab === tid && styles.postureTabOn]}>
            <Text style={styles.postureTabTxt} numberOfLines={1}>{lbl}</Text>
          </Pressable>
        ))}
      </View>

      {activeTab === 'PLAYBOOK' ? (
        <View style={{ gap: 8 }}>
          <View style={{ flexDirection: 'row', gap: 6 }}>
            {(
              [
                ['DEFENSE', '🛡 81st Defends'],
                ['OFFENSE', '⚔ 81st Attacks'],
              ] as const
            ).map(([pid, lbl]) => (
              <Pressable
                key={pid}
                onPress={() => {
                  triggerHaptic('selection');
                  onChangePosture(pid);
                }}
                style={[
                  styles.postureTab,
                  postureFilter === pid &&
                    (pid === 'DEFENSE' ? styles.postureTabOn : styles.offenseTabOn),
                ]}>
                <Text style={styles.postureTabTxt}>{lbl}</Text>
              </Pressable>
            ))}
          </View>

          <View style={postureFilter === 'DEFENSE' ? styles.defenseCard : styles.offenseCard}>
            <Text style={postureFilter === 'DEFENSE' ? styles.defenseHdr : styles.offenseHdr}>
              {postureFilter === 'DEFENSE'
                ? `🛡 ${aliasTextForThreatActor(activePlay.scenario, actor)}`
                : `⚔ ${aliasTextForThreatActor(activePlay.scenario, actor)}`}
            </Text>
            <Text style={styles.playBodyTxt}>
              <Text style={styles.playBoldLbl}>Enemy: </Text>
              {aliasTextForThreatActor(activePlay.enemy_action, actor)}
            </Text>
            <Text
              style={[
                styles.playBodyTxt,
                { color: postureFilter === 'DEFENSE' ? '#bae6fd' : '#fed7aa' },
              ]}>
              <Text
                style={[
                  styles.playBoldLbl,
                  { color: postureFilter === 'DEFENSE' ? '#7dd3fc' : '#fdba74' },
                ]}>
                81st IC:{' '}
              </Text>
              {aliasTextForThreatActor(activePlay.ic_planner_use, actor)}
            </Text>
          </View>

          <View style={styles.assetRowCard}>
            <Text style={[styles.boxKicker, { color: '#d8b4fe' }]}>
              81ST COLLECTOR MIX (CUE · PRIMARY · BACKUP)
            </Text>
            <Text style={styles.playBodyTxt}>
              <Text style={[styles.playBoldLbl, { color: '#c084fc' }]}>Cue: </Text>
              {aliasTextForThreatActor(dossier.collector_mix.cueing, actor)}
            </Text>
            <Text style={styles.playBodyTxt}>
              <Text style={[styles.playBoldLbl, { color: '#34d399' }]}>Primary: </Text>
              {aliasTextForThreatActor(dossier.collector_mix.primary, actor)}
            </Text>
            <Text style={styles.playBodyTxt}>
              <Text style={[styles.playBoldLbl, { color: '#7dd3fc' }]}>Backup: </Text>
              {aliasTextForThreatActor(dossier.collector_mix.redundant, actor)}
            </Text>
            <View style={styles.survivalBox}>
              <Text style={styles.survivalTxt}>
                <Text style={[styles.playBoldLbl, { color: '#fde047' }]}>Survival: </Text>
                {aliasTextForThreatActor(dossier.collector_mix.survival_rule, actor)}
              </Text>
            </View>
          </View>
        </View>
      ) : null}

      {activeTab === 'TIMELINE' ? (
        <View style={{ gap: 7 }}>
          {(dossier.battle_timeline || []).map((st, idx) => (
            <View key={`${st.phase}:${idx}`} style={styles.timelineStepCard}>
              <View style={styles.timelineHdrRow}>
                <Text style={styles.timelinePhaseTxt}>
                  {aliasTextForThreatActor(st.phase, actor)}
                </Text>
                <View style={styles.timelineWinBadge}>
                  <Text style={styles.timelineWinTxt}>
                    {aliasTextForThreatActor(st.window, actor)}
                  </Text>
                </View>
              </View>
              <Text style={styles.playBodyTxt}>
                <Text style={styles.playBoldLbl}>Enemy: </Text>
                {aliasTextForThreatActor(st.enemy_picture, actor)}
              </Text>
              <Text style={[styles.playBodyTxt, { color: '#a7f3d0' }]}>
                <Text style={[styles.playBoldLbl, { color: '#34d399' }]}>IC Task: </Text>
                {aliasTextForThreatActor(st.ic_task, actor)}
              </Text>
            </View>
          ))}
        </View>
      ) : null}

      {activeTab === 'ASSETS' ? (
        <View style={{ gap: 7 }}>
          {(dossier.likely_assets || []).map((asset, idx) => (
            <View key={`${asset.system}:${idx}`} style={styles.assetRowCard}>
              <View style={styles.assetTopRow}>
                <Text style={styles.assetSysTxt}>
                  {aliasTextForThreatActor(asset.system, actor)}
                </Text>
                <Text style={styles.assetRoleTxt}>
                  {aliasTextForThreatActor(asset.role, actor)}
                </Text>
              </View>
              <Text style={styles.assetSigTxt}>
                {aliasTextForThreatActor(asset.signature, actor)}
              </Text>
            </View>
          ))}
        </View>
      ) : null}

      {activeTab === 'TERRAIN' ? (
        <View style={{ gap: 8 }}>
          {terrainLos ? (
            <View style={styles.assetRowCard}>
              <Text style={styles.boxKicker}>4M / 30M DEM MOBILITY & RADAR MASKING</Text>
              <Text style={styles.bodyTxt}>{aliasTextForThreatActor(terrainLos, actor)}</Text>
            </View>
          ) : null}
          {callHpt ? (
            <View style={[styles.assetRowCard, { borderColor: 'rgba(245, 158, 11, 0.45)' }]}>
              <Text style={[styles.boxKicker, { color: '#fcd34d' }]}>
                CALL NTC SENSOR → SHOOTER KILL CHAIN
              </Text>
              <Text style={styles.bodyTxt}>{aliasTextForThreatActor(callHpt, actor)}</Text>
            </View>
          ) : null}
        </View>
      ) : null}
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
    fontSize: 20.5,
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
    gap: 6,
  },
  boxKicker: {
    color: '#7dd3fc',
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 0.35,
  },
  leadTxt: {
    color: '#ffffff',
    fontSize: 15.2,
    fontWeight: '800',
    lineHeight: 21,
  },
  bodyTxt: {
    color: '#f5f0e6',
    fontSize: 14,
    lineHeight: 20.5,
  },
  recHeaderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  recSubHint: {
    color: '#ded8cb',
    fontSize: 12.5,
    lineHeight: 17.5,
  },
  recToggleBtn: {
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 999,
    backgroundColor: 'rgba(30, 41, 59, 0.82)',
    borderWidth: 1,
    borderColor: 'rgba(148, 163, 184, 0.45)',
  },
  recToggleBtnOn: {
    backgroundColor: 'rgba(13, 148, 136, 0.85)',
    borderColor: '#5eead4',
  },
  recToggleTxt: {
    color: '#ffffff',
    fontSize: 12,
    fontWeight: '800',
  },
  recOpCard: {
    padding: 10,
    borderRadius: 11,
    backgroundColor: 'rgba(20, 24, 31, 0.68)',
    borderWidth: 1,
    borderColor: 'rgba(148, 163, 184, 0.25)',
    gap: 6,
  },
  recOpCardActive: {
    backgroundColor: 'rgba(15, 118, 110, 0.24)',
    borderColor: '#2dd4bf',
  },
  recOpTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  recOpTitle: {
    color: '#ffffff',
    fontSize: 14,
    fontWeight: '800',
  },
  recOpMeta: {
    color: '#ded8cb',
    fontSize: 12.5,
  },
  losPill: {
    paddingHorizontal: 8,
    paddingVertical: 2.5,
    borderRadius: 999,
    borderWidth: 1,
  },
  losPillGood: {
    backgroundColor: 'rgba(16, 185, 129, 0.22)',
    borderColor: '#34d399',
  },
  losPillWarn: {
    backgroundColor: 'rgba(245, 158, 11, 0.22)',
    borderColor: '#fbbf24',
  },
  losPillTxt: {
    color: '#ffffff',
    fontSize: 12,
    fontWeight: '800',
  },
  trigTagTxt: {
    fontSize: 12,
    fontWeight: '800',
  },
  ingressBar: {
    paddingHorizontal: 8,
    paddingVertical: 5,
    borderRadius: 7,
    backgroundColor: 'rgba(15, 23, 42, 0.72)',
    borderWidth: 1,
    borderColor: 'rgba(94, 234, 212, 0.30)',
  },
  ingressTxt: {
    color: '#99f6e4',
    fontSize: 12.5,
    fontWeight: '700',
    lineHeight: 17.5,
  },
  depthZoneTxt: {
    color: '#ded8cb',
    fontSize: 12.5,
    fontWeight: '700',
  },
  postureTab: {
    flex: 1,
    paddingVertical: 6.5,
    paddingHorizontal: 6,
    borderRadius: 9,
    backgroundColor: 'rgba(30, 41, 59, 0.65)',
    borderWidth: 1,
    borderColor: 'rgba(148, 163, 184, 0.32)',
    alignItems: 'center',
  },
  postureTabOn: {
    backgroundColor: 'rgba(2, 132, 199, 0.78)',
    borderColor: '#7dd3fc',
  },
  offenseTabOn: {
    backgroundColor: 'rgba(194, 65, 12, 0.82)',
    borderColor: '#fdba74',
  },
  recOpChipActive: {
    backgroundColor: 'rgba(13, 148, 136, 0.86)',
    borderColor: '#5eead4',
  },
  postureTabTxt: {
    color: '#ffffff',
    fontSize: 12.2,
    fontWeight: '800',
  },
  defenseCard: {
    padding: 10,
    borderRadius: 11,
    backgroundColor: 'rgba(12, 74, 110, 0.26)',
    borderWidth: 1,
    borderColor: 'rgba(56, 189, 248, 0.45)',
    gap: 5,
  },
  defenseHdr: {
    color: '#7dd3fc',
    fontSize: 13.5,
    fontWeight: '800',
  },
  offenseCard: {
    padding: 10,
    borderRadius: 11,
    backgroundColor: 'rgba(154, 52, 18, 0.26)',
    borderWidth: 1,
    borderColor: 'rgba(251, 146, 60, 0.48)',
    gap: 5,
  },
  offenseHdr: {
    color: '#fdba74',
    fontSize: 13.5,
    fontWeight: '800',
  },
  playBodyTxt: {
    color: '#f5f0e6',
    fontSize: 13.6,
    lineHeight: 19.5,
  },
  playBoldLbl: {
    color: '#ffffff',
    fontWeight: '800',
  },
  assetRowCard: {
    padding: 10,
    borderRadius: 10,
    backgroundColor: 'rgba(20, 24, 31, 0.65)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.14)',
    gap: 4,
  },
  assetTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: 6,
  },
  assetSysTxt: {
    color: '#ffffff',
    fontSize: 14,
    fontWeight: '800',
  },
  assetRoleTxt: {
    color: '#fda4af',
    fontSize: 12.2,
    fontWeight: '700',
  },
  assetSigTxt: {
    color: '#e5dfd3',
    fontSize: 13.2,
    lineHeight: 18.5,
  },
  survivalBox: {
    marginTop: 2,
    padding: 9,
    borderRadius: 9,
    backgroundColor: 'rgba(180, 83, 9, 0.24)',
    borderWidth: 1,
    borderColor: 'rgba(251, 191, 36, 0.48)',
  },
  survivalTxt: {
    color: '#fef3c7',
    fontSize: 13.2,
    lineHeight: 18.8,
  },
  timelineStepCard: {
    padding: 10,
    borderRadius: 10,
    backgroundColor: 'rgba(15, 23, 42, 0.56)',
    borderWidth: 1,
    borderColor: 'rgba(148, 163, 184, 0.26)',
    gap: 4,
  },
  timelineHdrRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: 6,
  },
  timelinePhaseTxt: {
    color: '#fde047',
    fontSize: 13.5,
    fontWeight: '800',
  },
  timelineWinBadge: {
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 999,
    backgroundColor: 'rgba(2, 132, 199, 0.28)',
    borderWidth: 1,
    borderColor: 'rgba(125, 211, 252, 0.5)',
  },
  timelineWinTxt: {
    color: '#bae6fd',
    fontSize: 12,
    fontWeight: '800',
  },
  fiveSpaceTopBanner: {
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderRadius: 11,
    backgroundColor: 'rgba(12, 74, 110, 0.28)',
    borderWidth: 1,
    borderColor: 'rgba(125, 211, 252, 0.45)',
    gap: 2,
  },
  fiveSpaceTopKicker: {
    color: '#7dd3fc',
    fontSize: 11.5,
    fontWeight: '800',
    letterSpacing: 0.3,
  },
  fiveSpaceTopVal: {
    color: '#fef08a',
    fontSize: 12.6,
    fontWeight: '800',
    lineHeight: 17.5,
  },
  opaaPaaCard: {
    borderColor: 'rgba(249, 115, 22, 0.55)',
    backgroundColor: 'rgba(28, 17, 13, 0.62)',
    gap: 9,
  },
  opaaPaaUnitTxt: {
    color: '#ffffff',
    fontSize: 13.4,
    fontWeight: '800',
    lineHeight: 18.5,
  },
  opaaPaaMetricGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
  },
  opaaPaaMetricCell: {
    width: '48.5%',
    paddingHorizontal: 9,
    paddingVertical: 7,
    borderRadius: 10,
    backgroundColor: 'rgba(255, 255, 255, 0.07)',
    borderWidth: 1,
    borderColor: 'rgba(251, 146, 60, 0.30)',
    gap: 2,
  },
  opaaPaaMetricK: {
    color: '#ded8cb',
    fontSize: 11.5,
    fontWeight: '700',
  },
  opaaPaaMetricV: {
    color: '#ffffff',
    fontSize: 12.4,
    fontWeight: '800',
  },
  opaaSubHideRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 7,
    paddingHorizontal: 9,
    paddingVertical: 7,
    borderRadius: 9,
    backgroundColor: 'rgba(15, 23, 42, 0.66)',
    borderWidth: 1,
    borderColor: 'rgba(248, 113, 113, 0.38)',
  },
  opaaSubHideBadge: {
    paddingHorizontal: 7,
    paddingVertical: 2.5,
    borderRadius: 6,
    backgroundColor: 'rgba(220, 38, 38, 0.85)',
  },
  opaaSubHideBadgeTxt: {
    color: '#ffffff',
    fontSize: 11.5,
    fontWeight: '900',
  },
  opaaSubHideLbl: {
    flex: 1,
    color: '#f8fafc',
    fontSize: 12.4,
    fontWeight: '800',
  },
  opaaSubHideOffset: {
    color: '#fed7aa',
    fontSize: 11.5,
    fontWeight: '700',
    fontVariant: ['tabular-nums'],
  },
  opaaScootBox: {
    padding: 9,
    borderRadius: 10,
    backgroundColor: 'rgba(15, 14, 12, 0.56)',
    borderWidth: 1,
    borderColor: 'rgba(253, 186, 116, 0.32)',
    gap: 5,
  },
});
