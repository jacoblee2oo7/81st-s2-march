import { router } from 'expo-router';
import React, { useEffect, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { NativeQuizCard } from '@/components/NativeQuizCard';
import { OfflineGfeHubBannerCard } from '@/components/OfflineGfeIoaModal';
import {
  DesertTopoBackdrop,
  HAS_NATIVE_APPLE_LIQUID_GLASS,
  S2BrandGlassHeader,
  TacticalBadge,
  TacticalGlassCluster,
  TacticalGlassView,
  TacticalPillButton,
  triggerHaptic,
  type BadgeTone,
} from '@/components/TacticalGlass';
import {
  openCofmWargame,
  useCofmStore,
} from '@/data/s2CofmEngine';
import {
  dispatchMapCommand,
  getActiveThreatCatalog,
  getQuizScore,
  openThreatActorGate,
  S2_CATALOG,
  setThreatActor,
  studyFocusState,
  subscribeQuizScore,
  useIoaRevision,
  useThreatActor,
} from '@/data/s2Store';

export default function HubScreen() {
  const insets = useSafeAreaInsets();
  const actor = useThreatActor();
  useIoaRevision();
  const { savedLog } = useCofmStore();
  const activeThreat = getActiveThreatCatalog(actor);
  const [mixedQuizOpen, setMixedQuizOpen] = useState(false);
  const [score, setScore] = useState(getQuizScore);

  useEffect(() => subscribeQuizScore(() => setScore(getQuizScore())), []);
  const pct = score.total > 0 ? Math.round((100 * score.correct) / score.total) : 0;

  const launchCorridor = (corridor: string) => {
    dispatchMapCommand({ type: 'SET_CORRIDOR', corridor });
    router.navigate('/map');
  };

  const topFloatY = Math.max(10, insets.top + 4);

  return (
    <DesertTopoBackdrop>
      <View style={{ flex: 1 }}>
        <View
          pointerEvents="box-none"
          style={{ position: 'absolute', top: topFloatY, left: 14, right: 14, zIndex: 30 }}>
          <S2BrandGlassHeader
            subtitle="Offline 2m/4m LiDAR Wargame · 3D Pass Atlas · 60-NAI · Vismod ID"
          />
        </View>
        <ScrollView
          contentContainerStyle={[
            styles.scroll,
            { paddingTop: topFloatY + 72, paddingBottom: Math.max(96, insets.bottom + 18) },
          ]}
          showsVerticalScrollIndicator={false}>

        {mixedQuizOpen ? (
          <NativeQuizCard domain="mixed" onClose={() => setMixedQuizOpen(false)} />
        ) : (
          <>
            {/* ODIN DATE-World Opposing Force Quick-Toggle & Splash Gate Launcher */}
            <TacticalGlassView variant="regular" borderRadius={20} contentStyle={styles.opforStripCard}>
              <View style={styles.heroMetaRow}>
                <TacticalBadge
                  label={activeThreat.regionBadge}
                  tone={actor === 'OLVANA' ? 'crimson' : 'amber'}
                />
                <TacticalBadge label="ODIN DATE OPFOR" tone="neutral" />
              </View>
              <Text style={styles.opforTitle}>{activeThreat.actorFullTitle}</Text>
              <Text style={styles.opforSub}>
                {actor === 'OLVANA'
                  ? '62nd CA-BDE · Heavy / Medium / Light CABs · Systems Confrontation'
                  : '11th ACR DGF Role · 4 BTG Variants · Echeloned Recon-Fire Complex'}
              </Text>
              <View style={styles.opforToggleRow}>
                <TacticalPillButton
                  label="OLVANA · OPAA"
                  active={actor === 'OLVANA'}
                  ember={actor === 'OLVANA'}
                  onPress={() => setThreatActor('OLVANA')}
                  style={{ flex: 1 }}
                />
                <TacticalPillButton
                  label="DONOVIA · DGF"
                  active={actor === 'DONOVIA'}
                  ember={actor === 'DONOVIA'}
                  onPress={() => setThreatActor('DONOVIA')}
                  style={{ flex: 1 }}
                />
                <TacticalPillButton
                  label="Gate"
                  onPress={() => openThreatActorGate()}
                />
              </View>
            </TacticalGlassView>

            {/* Web / GFE Offline App (.html) & ODIN-Style IOA (.s2ntc) Field Data Updater */}
            <OfflineGfeHubBannerCard />

            {/* Hero Live 12-COA Wargame Launcher */}
            <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.heroCard}>
              <View style={styles.heroMetaRow}>
                <TacticalBadge
                  label={
                    HAS_NATIVE_APPLE_LIQUID_GLASS
                      ? 'NATIVE UIKIT UIGLASSEFFECT · 100% OFFLINE'
                      : 'SMOKED CRYSTAL GLASS · 100% OFFLINE'
                  }
                  tone="cyan"
                />
              </View>
              <Text style={styles.heroTitle}>
                Live 12-COA OPFOR Approach March & Tactical Wargame Map
              </Text>
              <Text style={styles.heroDesc}>
                {`Rehearse all 24 ${activeThreat.actorLabel} scenario permutations (463 non-holonomic vehicles & 81 dismount squads across Central Razish, Southern Whale Gap & Northern Granite Pass), inspect DEM pass routes & 3D Sand-Tables, and drop 155mm FASCAM blocks offline.`}
              </Text>

              <TacticalGlassCluster spacing={8} style={styles.chipRow}>
                <TacticalPillButton label="Central · K1 Razish" onPress={() => launchCorridor('ECOA1')} />
                <TacticalPillButton label="Southern · K4 Whale" onPress={() => launchCorridor('ECOA2')} />
                <TacticalPillButton label="Northern · K6 Granite" onPress={() => launchCorridor('ECOA3')} />
              </TacticalGlassCluster>

              <TacticalPillButton
                label="Open Live 120Hz Wargame Map →"
                ember
                onPress={() => router.navigate('/map')}
                style={{ marginTop: 4 }}
              />
            </TacticalGlassView>

            {/* 4-Step LiDAR & Mojave COFM Wargaming Calculator */}
            <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.heroCard}>
              <View style={styles.heroMetaRow}>
                <TacticalBadge label="4-STEP LiDAR COFM · CAA WEI/WUV & FM 6-0" tone="emerald" />
                <TacticalBadge
                  label={savedLog.length > 0 ? `${savedLog.length} SAVED TURNS` : 'RAND & CALL NTC'}
                  tone="amber"
                />
              </View>
              <Text style={styles.heroTitle}>
                4-Step LiDAR Swath & Mojave COFM Wargaming Calculator
              </Text>
              <Text style={styles.heroDesc}>
                {'Compute S3 Glass-Box force ratios across 5-lane × 32-station Bare-Earth LiDAR swaths with Mojave 106°F / >6,500ft DA physics, RAND "Seeing First" recon, CALL NTC obstacle triad, bi-directional EW jamming, battle duration (min), and Class V ammo burn.'}
              </Text>
              <TacticalGlassCluster spacing={8} style={styles.chipRow}>
                <TacticalPillButton
                  label="K2 → K1 Razish"
                  onPress={() => openCofmWargame({ presetId: 'PRESET_K2_K1_RAZISH', step: 1 })}
                />
                <TacticalPillButton
                  label="Brown Pass Ambush"
                  onPress={() => openCofmWargame({ presetId: 'PRESET_BROWN_BULL_RUN', step: 1 })}
                />
                <TacticalPillButton
                  label="K4 Whale Gap EA"
                  onPress={() => openCofmWargame({ presetId: 'PRESET_K4_WHALE_GAP', step: 1 })}
                />
                <TacticalPillButton
                  label="Glass-Box S3 →"
                  onPress={() => openCofmWargame({ step: 4 })}
                />
              </TacticalGlassCluster>
              <TacticalPillButton
                label="Open 4-Step COFM Wargame Calculator →"
                ember
                onPress={() => openCofmWargame({ step: 1 })}
                style={{ marginTop: 4 }}
              />
            </TacticalGlassView>

            {/* 4 Study & Recognition Modules */}
            <ModuleGlassCard
              badge="TERRAIN, PASSES & OPS"
              tone="amber"
              metric="2m / 4m LiDAR"
              title={`Terrain, ${S2_CATALOG.passes.length}-Pass, ${(S2_CATALOG.officialOps || []).length} OPs & K1–K${S2_CATALOG.keyTerrain.length} Atlas`}
              desc={`Inspect all ${S2_CATALOG.passes.length} Official Ghost & Raven passes, ${(S2_CATALOG.officialOps || []).length} OPs & COPs, K1–K${S2_CATALOG.keyTerrain.length} Key Terrain, and ${S2_CATALOG.msrs.length} MSRs/Trails with 360° 3D LiDAR Sand-Tables.`}
              pills={[
                `${S2_CATALOG.passes.length} Passes`,
                `${(S2_CATALOG.officialOps || []).length} OPs & COPs`,
                `K1–K${S2_CATALOG.keyTerrain.length} Key Terrain`,
                `${S2_CATALOG.msrs.length} MSRs & Trails`,
              ]}
              ctaLabel="Open Terrain Atlas →"
              quizLabel="Pass Quiz"
              onOpen={() => {
                studyFocusState.quizDomain = null;
                router.navigate('/terrain');
              }}
              onQuiz={() => {
                studyFocusState.quizDomain = 'terrain';
                router.navigate('/terrain');
              }}
            />

            <ModuleGlassCard
              badge="COLLECTION & 3D TARGETING"
              tone="cyan"
              metric="NAI 101–512"
              title="Standard 60-NAI Deck, Red PAAs & 3D LOS"
              desc="Master all 60 standard quadrant NAIs, 6 Red Artillery PAAs, and 10 Enemy E-NAIs with interactive 3D LiDAR Sand-Tables, 1.8m OP vs 60m UAS LOS, PIRs & 3D Live Map jumps."
              pills={[`${S2_CATALOG.quadrantNais.length} Blue NAIs`, '3D LOS Sand-Tables', `${S2_CATALOG.redPaas.length} Red PAAs`]}
              ctaLabel="Open 60-NAI Deck →"
              quizLabel="NAI Drill"
              onOpen={() => {
                studyFocusState.quizDomain = null;
                router.navigate('/nais');
              }}
              onQuiz={() => {
                studyFocusState.quizDomain = 'nais';
                router.navigate('/nais');
              }}
            />

            <ModuleGlassCard
              badge="THREAT & VISMOD ID"
              tone="crimson"
              metric={`${activeThreat.vehicles.length} ODIN Profiles`}
              title={
                actor === 'OLVANA'
                  ? 'OPAA Vehicles, GSR/EW & NTC Vismods'
                  : 'DGF Vehicles, GSR/EW & NTC Vismods'
              }
              desc={
                actor === 'OLVANA'
                  ? 'Official ODIN WEG OPAA profiles (ZTZ-99A, ZBD-04A, PCL-181, JY-17A / BS-903A GSR, FACS/ICP, CSZ-181 INEW, WZ-10/19, GCZ-112), 11th ACR Vismod surrogates, and 81st Javelin / TOW-2B standoff bars.'
                  : 'Official ODIN WEG DGF profiles (T-90M, BMP-3M, SNAR-10M1 / PRP-4A GSR, 1V152 Kapustnik-B, Ka-52, Krasukha-4 / Pole-21E EW, BAT-2 / BREM-1), 11th ACR Vismods, and 81st standoff bars.'
              }
              pills={[
                `${activeThreat.vehicles.length} Platforms`,
                `${activeThreat.actorLabel} Vismods`,
                'Javelin Matchup',
              ]}
              ctaLabel="Open Vehicle Study →"
              quizLabel="Vismod Quiz"
              onOpen={() => {
                studyFocusState.vehicleId = activeThreat.defaultVehicleId;
                studyFocusState.serialId = null;
                studyFocusState.quizDomain = null;
                router.navigate('/intel');
              }}
              onQuiz={() => {
                studyFocusState.quizDomain = 'vehicles';
                router.navigate('/intel');
              }}
            />

            <ModuleGlassCard
              badge="ORBAT & DOCTRINE"
              tone="emerald"
              metric={actor === 'OLVANA' ? 'OPAA & CALL' : 'TC 7-100.2 & CALL'}
              title={
                actor === 'OLVANA'
                  ? `OPAA CABs, ${activeThreat.orbatUnits.length}-ORBAT & 81st ISV Playbook`
                  : `DGF BTGs, ${activeThreat.orbatUnits.length}-ORBAT & 81st ISV Playbook`
              }
              desc={
                actor === 'OLVANA'
                  ? `Explore all 4 OPAA Combined Arms Battalion variants, ${activeThreat.serials.length} march serials (S01–S43), the ${activeThreat.orbatUnits.length}-unit 62nd CA-BDE ORBAT, ${activeThreat.doctemps.length} Systems Confrontation DOCTEMPs, and ${activeThreat.isvDeltas.length} 81st MBCT (>18°) crag counter-plays.`
                  : `Explore all 4 DGF BTG variants, ${activeThreat.serials.length} march serials (S01–S43), the ${activeThreat.orbatUnits.length}-unit OSC-South theater ORBAT, ${activeThreat.doctemps.length} scaled DOCTEMP zone diagrams, and ${activeThreat.isvDeltas.length} 81st MBCT (>18°) crag counter-plays.`
              }
              pills={[
                actor === 'OLVANA'
                  ? `4 CABs · ${activeThreat.serials.length} Serials`
                  : `4 BTGs · ${activeThreat.serials.length} Serials`,
                `${activeThreat.orbatUnits.length}-Unit ORBAT`,
                `${activeThreat.doctemps.length} DOCTEMPs · ${activeThreat.isvDeltas.length} ISV`,
              ]}
              ctaLabel="Open Units Playbook →"
              quizLabel="Doctrine Quiz"
              onOpen={() => {
                studyFocusState.serialId = 'S05';
                studyFocusState.vehicleId = null;
                studyFocusState.quizDomain = null;
                router.navigate('/intel');
              }}
              onQuiz={() => {
                studyFocusState.quizDomain = 'units';
                router.navigate('/intel');
              }}
            />

            {/* RUBA Pocket Mixed Flashcard Trainer */}
            <TacticalGlassView variant="regular" borderRadius={18} contentStyle={styles.trainerRow}>
              <View style={{ flex: 1, gap: 4 }}>
                <TacticalBadge label="RUBA POCKET TRAINER" tone="purple" />
                <Text style={styles.trainerTitle}>
                  60-Second Mixed S2 Recognition Drill ({score.correct}/{score.total} · {pct}%)
                </Text>
              </View>
              <TacticalPillButton
                label="Start Drill →"
                ember
                onPress={() => setMixedQuizOpen(true)}
              />
            </TacticalGlassView>

            {/* Unofficial Training Aid & Public Source Attribution (Apple 5.2.5 / DoD JER) */}
            <View style={styles.disclaimerBox}>
              <Text style={styles.disclaimerLead}>
                UNCLASSIFIED // PUBLIC SOURCES · 100% OFFLINE (ZERO TELEMETRY)
              </Text>
              <Text style={styles.disclaimerTxt}>
                Unofficial off-duty terrain & doctrinal study aid built from public data (USGS 3DEP
                LiDAR, FM 3-90, ATP 2-01.3, TC 7-100.2, CALL & TRADOC ODIN). Not affiliated with or
                endorsed by the U.S. Department of Defense, U.S. Army, or National Guard.
              </Text>
            </View>
          </>
        )}
        </ScrollView>
      </View>
    </DesertTopoBackdrop>
  );
}

function ModuleGlassCard({
  badge,
  tone,
  metric,
  title,
  desc,
  pills,
  ctaLabel,
  quizLabel,
  onOpen,
  onQuiz,
}: {
  badge: string;
  tone: BadgeTone;
  metric: string;
  title: string;
  desc: string;
  pills: string[];
  ctaLabel: string;
  quizLabel: string;
  onOpen: () => void;
  onQuiz: () => void;
}) {
  return (
    <Pressable
      onPress={() => {
        triggerHaptic('light');
        onOpen();
      }}>
      <TacticalGlassView variant="regular" interactive borderRadius={20} contentStyle={styles.modCard}>
        <View style={styles.modTop}>
          <TacticalBadge label={badge} tone={tone} />
          <TacticalBadge label={metric} tone="neutral" />
        </View>
        <Text style={styles.modTitle}>{title}</Text>
        <Text style={styles.modDesc}>{desc}</Text>
        <View style={styles.pillRow}>
          {pills.map((p) => (
            <View key={p} style={styles.metricChip}>
              <Text style={styles.metricChipTxt}>{p}</Text>
            </View>
          ))}
        </View>
        <View style={styles.modFooter}>
          <Text style={styles.ctaTxt}>{ctaLabel}</Text>
          <TacticalPillButton label={quizLabel} onPress={onQuiz} />
        </View>
      </TacticalGlassView>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  scroll: {
    paddingHorizontal: 14,
    gap: 12,
  },
  opforStripCard: {
    padding: 15,
    gap: 7,
  },
  opforTitle: {
    color: '#ffffff',
    fontSize: 15.5,
    fontWeight: '800',
    letterSpacing: 0.2,
  },
  opforSub: {
    color: '#e5dfd3',
    fontSize: 12.6,
    lineHeight: 17.5,
  },
  opforToggleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginTop: 2,
  },
  heroCard: {
    padding: 18,
    gap: 10,
  },
  heroMetaRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: 6,
  },
  heroTitle: {
    color: '#ffffff',
    fontSize: 20,
    fontWeight: '800',
    lineHeight: 25,
  },
  heroDesc: {
    color: '#ebe5d9',
    fontSize: 13.8,
    lineHeight: 20,
  },
  chipRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  modCard: {
    padding: 16,
    gap: 9,
  },
  modTop: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  modTitle: {
    color: '#ffffff',
    fontSize: 18,
    fontWeight: '800',
  },
  modDesc: {
    color: '#e5dfd3',
    fontSize: 13.4,
    lineHeight: 19.2,
  },
  pillRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
  },
  metricChip: {
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: 7,
    backgroundColor: 'rgba(255, 255, 255, 0.10)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.22)',
  },
  metricChipTxt: {
    color: '#f5f0e6',
    fontSize: 12,
    fontWeight: '700',
  },
  modFooter: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingTop: 8,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: 'rgba(255, 255, 255, 0.22)',
  },
  ctaTxt: {
    color: '#7dd3fc',
    fontSize: 13.5,
    fontWeight: '800',
  },
  trainerRow: {
    padding: 15,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  trainerTitle: {
    color: '#ffffff',
    fontSize: 14,
    fontWeight: '800',
    marginTop: 2,
  },
  disclaimerBox: {
    marginTop: 4,
    paddingHorizontal: 14,
    paddingVertical: 11,
    borderRadius: 14,
    backgroundColor: 'rgba(18, 15, 12, 0.56)',
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: 'rgba(255, 255, 255, 0.16)',
    gap: 4,
  },
  disclaimerLead: {
    color: '#d8e0eb',
    fontSize: 11.8,
    fontWeight: '800',
    letterSpacing: 0.4,
  },
  disclaimerTxt: {
    color: '#cfc8ba',
    fontSize: 12.2,
    lineHeight: 17.5,
  },
});
