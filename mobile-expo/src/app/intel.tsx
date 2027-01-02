import { Image } from 'expo-image';
import { router, useFocusEffect } from 'expo-router';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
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
  launchCofmForOrbatUnit,
  NatoUnitSymbolSvg,
  OrbatLineageWireView,
  type OrbatNodeRecord,
} from '@/components/OrbatLineageWireView';
import {
  NativeDoctempZoneSvg,
  NativeStandoffMatchupSvg,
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
import { openCofmWargame } from '@/data/s2CofmEngine';
import {
  aliasTextForThreatActor,
  dispatchMapCommand,
  getActiveThreatCatalog,
  resolveActiveWargamePhysics,
  studyFocusState,
  useThreatActor,
  type CallLessonRecord,
  type DoctempRecord,
  type IsvDeltaRecord,
  type OrbatUnitRecord,
  type SerialRecord,
  type ThreatActorId,
  type VehicleRecord,
} from '@/data/s2Store';

type PrimaryTab = 'vehicles' | 'units';
type UnitCat = 'SERIALS' | 'ORBAT' | 'DOCTEMPS' | 'ISV_PLAYBOOK';

export default function ThreatIntelScreen() {
  const insets = useSafeAreaInsets();
  const actor = useThreatActor();
  const activeThreat = useMemo(() => getActiveThreatCatalog(actor), [actor]);
  const [primaryTab, setPrimaryTab] = useState<PrimaryTab>('vehicles');
  const [quizOn, setQuizOn] = useState(false);

  // Vehicles state
  const [vehCat, setVehCat] = useState('ALL');
  const [vehQuery, setVehQuery] = useState('');
  const [selectedVehId, setSelectedVehId] = useState<string | null>(null);

  // Units / Playbook state
  const [unitCat, setUnitCat] = useState<UnitCat>('SERIALS');
  const [unitQuery, setUnitQuery] = useState('');
  const [selectedUnitKey, setSelectedUnitKey] = useState<string | null>(null);

  useFocusEffect(
    useCallback(() => {
      if (studyFocusState.quizDomain === 'vehicles') {
        setPrimaryTab('vehicles');
        setQuizOn(true);
        studyFocusState.quizDomain = null;
      } else if (studyFocusState.quizDomain === 'units') {
        setPrimaryTab('units');
        setQuizOn(true);
        studyFocusState.quizDomain = null;
      } else if (studyFocusState.vehicleId) {
        setPrimaryTab('vehicles');
        setQuizOn(false);
        setVehCat('ALL');
        setSelectedVehId(studyFocusState.vehicleId);
        studyFocusState.vehicleId = null;
      } else if (studyFocusState.serialId) {
        setPrimaryTab('units');
        setQuizOn(false);
        setUnitCat('SERIALS');
        setSelectedUnitKey(`SERIAL:${studyFocusState.serialId}`);
        studyFocusState.serialId = null;
      }
      const sub = BackHandler.addEventListener('hardwareBackPress', () => {
        if (quizOn) {
          setQuizOn(false);
          return true;
        }
        if (primaryTab === 'vehicles' && selectedVehId !== null) {
          setSelectedVehId(null);
          return true;
        }
        if (primaryTab === 'units' && selectedUnitKey !== null) {
          setSelectedUnitKey(null);
          return true;
        }
        return false;
      });
      return () => sub.remove();
    }, [primaryTab, quizOn, selectedUnitKey, selectedVehId])
  );

  const roleCounts = useMemo(() => {
    const counts: Record<string, number> = { ALL: activeThreat.vehicles.length };
    for (const v of activeThreat.vehicles) {
      const rg = v.role_group || 'OTHER';
      counts[rg] = (counts[rg] || 0) + 1;
    }
    return counts;
  }, [activeThreat.vehicles]);

  const vehicles = useMemo((): VehicleRecord[] => {
    const base: VehicleRecord[] =
      vehCat === 'ALL'
        ? activeThreat.vehicles
        : activeThreat.vehicles.filter((v: VehicleRecord) => v.role_group === vehCat);
    const q = vehQuery.trim().toLowerCase();
    if (!q) return base;
    return base.filter((v: VehicleRecord) =>
      `${v.id} ${v.name} ${v.short_name} ${v.vismod_surrogate} ${v.primary_weapon} ${v.role_badge} ${v.mission}`
        .toLowerCase()
        .includes(q)
    );
  }, [activeThreat.vehicles, vehCat, vehQuery]);

  const allUnitItemsForCat = useMemo(() => {
    let out: { key: string; kind: string; title: string; sub: string; badge: string; tone: BadgeTone; raw: any }[] = [];
    const variantBadge = actor === 'OLVANA' ? 'CAB VARIANT' : 'BTG VARIANT';
    if (unitCat === 'SERIALS') {
      (activeThreat.forceProfiles || [])
        .filter((f: any) => f.faction === 'OPFOR')
        .forEach((fp: any) => {
          const dfKm = fp.organic_df_range_m ? (fp.organic_df_range_m / 1000).toFixed(1) : '4.0';
          out.push({
            key: `FP:${fp.force_id}`,
            kind: 'FP',
            title: fp.name,
            sub: `Max Slope ≤${fp.max_veh_slope_deg ?? 25}° · DF ${dfKm}km`,
            badge: variantBadge,
            tone: 'crimson',
            raw: fp,
          });
        });
      activeThreat.serials.forEach((s: SerialRecord) => {
        out.push({
          key: `SERIAL:${s.id}`,
          kind: 'SERIAL',
          title: `${s.id} · ${s.name}`,
          sub: `${s.bn_name} · ${s.veh_types_note}`,
          badge: `${s.veh_count}v ${s.echelon}`,
          tone: s.btg_id === 'BTG_24_TK' ? 'purple' : 'amber',
          raw: s,
        });
      });
    } else if (unitCat === 'ORBAT') {
      out = activeThreat.orbatUnits.map((u: OrbatUnitRecord) => ({
        key: `ORB:${u.id}`,
        kind: 'ORB',
        title: `${u.short} (${u.echelon})`,
        sub: `${u.name} · ${u.wff}`,
        badge: `BDA ${u.bda_pct}%`,
        tone: u.faction === 'BLUE' ? 'cyan' : 'crimson',
        raw: u,
      }));
    } else if (unitCat === 'DOCTEMPS') {
      out = activeThreat.doctemps.map((d: DoctempRecord) => ({
        key: `DT:${d.doctemp_id}`,
        kind: 'DT',
        title: d.name,
        sub: `${d.total_frontage_min_km}–${d.total_frontage_max_km} km front × ${d.total_depth_min_km}–${d.total_depth_max_km} km depth`,
        badge: d.category,
        tone: 'emerald',
        raw: d,
      }));
    } else {
      activeThreat.isvDeltas.forEach((dl: IsvDeltaRecord) => {
        out.push({
          key: `DELTA:${dl.delta_id}`,
          kind: 'DELTA',
          title: `${dl.delta_id} · 81st ISV Counter`,
          sub: dl.isv_mbct_reality,
          badge: dl.call_id,
          tone: 'emerald',
          raw: dl,
        });
      });
      activeThreat.callLessons.forEach((cl: CallLessonRecord) => {
        out.push({
          key: `CALL:${cl.call_id}`,
          kind: 'CALL',
          title: `${cl.call_id} · ${cl.title}`,
          sub: cl.citation,
          badge: `${Math.round(cl.ntc_frequency_weight * 100)}% NTC`,
          tone: 'amber',
          raw: cl,
        });
      });
    }
    return out;
  }, [activeThreat, actor, unitCat]);

  const unitItems = useMemo(() => {
    const q = unitQuery.trim().toLowerCase();
    if (!q) return allUnitItemsForCat;
    return allUnitItemsForCat.filter((it) => `${it.title} ${it.sub} ${it.badge}`.toLowerCase().includes(q));
  }, [allUnitItemsForCat, unitQuery]);

  // Keep detail selection cleanly valid across live OLVANA <-> DONOVIA switches
  useEffect(() => {
    if (selectedVehId && !activeThreat.vehicles.some((v: VehicleRecord) => v.id === selectedVehId)) {
      setVehCat('ALL');
      setVehQuery('');
      const fallbackId = activeThreat.vehicles.some((v: VehicleRecord) => v.id === activeThreat.defaultVehicleId)
        ? activeThreat.defaultVehicleId
        : null;
      setSelectedVehId(fallbackId);
    }
  }, [actor, activeThreat, selectedVehId]);

  useEffect(() => {
    if (selectedUnitKey && !allUnitItemsForCat.some((u) => u.key === selectedUnitKey)) {
      setUnitQuery('');
      setSelectedUnitKey(null);
    }
  }, [actor, allUnitItemsForCat, selectedUnitKey]);

  const vehIdx = selectedVehId ? vehicles.findIndex((v) => v.id === selectedVehId) : -1;
  const selVeh = vehIdx >= 0 ? vehicles[vehIdx] : null;

  const uIdx = selectedUnitKey ? unitItems.findIndex((u) => u.key === selectedUnitKey) : -1;
  const selUnit = uIdx >= 0 ? unitItems[uIdx] : null;

  const topFloatY = Math.max(10, insets.top + 4);
  const scrollPadTop = topFloatY + 114;
  const scrollPadBot = Math.max(96, insets.bottom + 18);

  return (
    <DesertTopoBackdrop>
      <View style={styles.container}>
        <View pointerEvents="box-none" style={[styles.floatingHeaderWrap, { top: topFloatY }]}>
          <S2BrandGlassHeader
            subtitle={`${actor === 'OLVANA' ? 'OPAA' : 'DGF'} · ${activeThreat.vehicles.length} Systems · ${activeThreat.orbatUnits.length} Units`}
            rightSlot={
              <View style={{ flexDirection: 'row', gap: 6 }}>
                <TacticalPillButton
                  label="COFM"
                  onPress={() => openCofmWargame({ step: 3 })}
                />
                <TacticalPillButton
                  label={quizOn ? 'Encyclopedia' : primaryTab === 'vehicles' ? 'Vismod Quiz' : 'Doctrine Quiz'}
                  ember={quizOn}
                  onPress={() => setQuizOn((q) => !q)}
                />
              </View>
            }
          />

          {/* Top Floating Native Liquid Glass Segmented Switcher */}
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <TacticalPillButton
              label={`Vehicles (${activeThreat.vehicles.length})`}
              floating
              active={primaryTab === 'vehicles'}
              onPress={() => {
                setPrimaryTab('vehicles');
                setQuizOn(false);
              }}
              style={{ flex: 1 }}
            />
            <TacticalPillButton
              label="ORBAT & Playbook"
              floating
              active={primaryTab === 'units'}
              onPress={() => {
                setPrimaryTab('units');
                setQuizOn(false);
              }}
              style={{ flex: 1 }}
            />
          </View>
        </View>

        {quizOn ? (
          <ScrollView
            showsVerticalScrollIndicator={false}
            contentContainerStyle={{
              paddingTop: scrollPadTop,
              paddingBottom: scrollPadBot,
              paddingHorizontal: 14,
            }}>
            <NativeQuizCard
              domain={primaryTab === 'vehicles' ? 'vehicles' : 'units'}
              onClose={() => setQuizOn(false)}
            />
          </ScrollView>
        ) : primaryTab === 'vehicles' ? (
          selVeh ? (
            <ScrollView
              showsVerticalScrollIndicator={false}
              contentContainerStyle={{
                paddingTop: scrollPadTop,
                paddingBottom: scrollPadBot,
                paddingHorizontal: 14,
                gap: 10,
              }}>
              <TacticalGlassView variant="regular" borderRadius={16} contentStyle={styles.backBar}>
                <TacticalPillButton label={`← All ${vehicles.length}`} onPress={() => setSelectedVehId(null)} />
                <Text style={styles.posTxt}>{`${vehIdx + 1} / ${vehicles.length}`}</Text>
                <View style={{ flexDirection: 'row', gap: 6 }}>
                  <TacticalPillButton
                    label="‹ Prev"
                    onPress={() => {
                      if (vehIdx > 0) setSelectedVehId(vehicles[vehIdx - 1].id);
                    }}
                  />
                  <TacticalPillButton
                    label="Next ›"
                    onPress={() => {
                      if (vehIdx < vehicles.length - 1) setSelectedVehId(vehicles[vehIdx + 1].id);
                    }}
                  />
                </View>
              </TacticalGlassView>
              <VehicleDossierCard vehicle={selVeh} actor={actor} />
            </ScrollView>
          ) : (
            <FlatList
              data={vehicles}
              keyExtractor={(v) => v.id}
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
                      ['ALL', `All (${roleCounts.ALL || 0})`],
                      ['ARMOR_IFV', `Armor & IFV (${roleCounts.ARMOR_IFV || 0})`],
                      ['APC_MTZD', `APC & Mtzd (${roleCounts.APC_MTZD || 0})`],
                      ['RECON_UAS', `Recon, Avn & UAS (${roleCounts.RECON_UAS || 0})`],
                      ['FIRES_MRL', `Artillery & MRL (${roleCounts.FIRES_MRL || 0})`],
                      ['ADA_SHORAD', `Air Defense (${roleCounts.ADA_SHORAD || 0})`],
                      ['C2_EW_RADAR', `GSR, C2 & EW (${roleCounts.C2_EW_RADAR || 0})`],
                      ['ENGINEER', `Engr, ARV & CSS (${roleCounts.ENGINEER || 0})`],
                      ['BLUE_81_MBCT', `81st MBCT (${roleCounts.BLUE_81_MBCT || 0})`],
                    ].map(([id, lbl]) => (
                      <TacticalPillButton
                        key={id}
                        label={lbl}
                        active={vehCat === id}
                        onPress={() => setVehCat(id)}
                      />
                    ))}
                  </ScrollView>
                  <TextInput
                    value={vehQuery}
                    onChangeText={setVehQuery}
                    placeholder={
                      actor === 'OLVANA'
                        ? 'Search ZTZ-99A, JY-17A GSR, FACS/ICP, WZ-19, CSZ-181, GCZ-112…'
                        : 'Search SNAR-10M1 GSR, Ka-52, 1V152, Krasukha-4, T-90M, BAT-2…'
                    }
                    placeholderTextColor="#b4ad9f"
                    style={styles.search}
                  />
                </TacticalGlassView>
              }
              renderItem={({ item }) => (
                <Pressable
                  onPress={() => {
                    triggerHaptic('light');
                    setSelectedVehId(item.id);
                  }}>
                  <TacticalGlassView variant="regular" interactive borderRadius={18} contentStyle={styles.listRow}>
                    {item.image_uri ? (
                      <View style={styles.thumbFrame}>
                        <Image source={{ uri: item.image_uri }} style={styles.thumbImg} contentFit="contain" />
                      </View>
                    ) : null}
                    <View style={{ flex: 1, gap: 3 }}>
                      <Text style={styles.rowTitle}>{item.short_name}</Text>
                      <Text style={styles.rowSub}>{`Vismod: ${item.vismod_surrogate}`}</Text>
                    </View>
                    <TacticalBadge
                      label={item.traction}
                      tone={item.faction === 'BLUE' ? 'cyan' : 'crimson'}
                    />
                  </TacticalGlassView>
                </Pressable>
              )}
            />
          )
        ) : selUnit ? (
          <ScrollView
            showsVerticalScrollIndicator={false}
            contentContainerStyle={{
              paddingTop: scrollPadTop,
              paddingBottom: scrollPadBot,
              paddingHorizontal: 14,
              gap: 10,
            }}>
            <TacticalGlassView variant="regular" borderRadius={16} contentStyle={styles.backBar}>
              <TacticalPillButton label={`← All ${unitItems.length}`} onPress={() => setSelectedUnitKey(null)} />
              <Text style={styles.posTxt}>{`${uIdx + 1} / ${unitItems.length}`}</Text>
              <View style={{ flexDirection: 'row', gap: 6 }}>
                <TacticalPillButton
                  label="‹ Prev"
                  onPress={() => {
                    if (uIdx > 0) setSelectedUnitKey(unitItems[uIdx - 1].key);
                  }}
                />
                <TacticalPillButton
                  label="Next ›"
                  onPress={() => {
                    if (uIdx < unitItems.length - 1) setSelectedUnitKey(unitItems[uIdx + 1].key);
                  }}
                />
              </View>
            </TacticalGlassView>

            <UnitDossierCard
              item={selUnit}
              actor={actor}
              orbatUnits={activeThreat.orbatUnits}
              onSelectOrbat={(orbId) => {
                setUnitCat('ORBAT');
                setSelectedUnitKey(`ORB:${orbId}`);
              }}
              onFocusInOrbatTree={() => {
                setSelectedUnitKey(null);
                setUnitCat('ORBAT');
              }}
              onSelectVehicle={(vehId) => {
                setPrimaryTab('vehicles');
                setVehCat('ALL');
                setSelectedVehId(vehId);
              }}
            />
          </ScrollView>
        ) : unitCat === 'ORBAT' ? (
          <ScrollView
            showsVerticalScrollIndicator={false}
            keyboardShouldPersistTaps="handled"
            contentContainerStyle={{
              paddingTop: scrollPadTop,
              paddingBottom: scrollPadBot,
              paddingHorizontal: 14,
              gap: 10,
            }}>
            <TacticalGlassView variant="regular" borderRadius={18} style={{ marginBottom: 2 }} contentStyle={styles.toolbar}>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
                {(
                  [
                    [
                      'SERIALS',
                      actor === 'OLVANA'
                        ? `4 CABs & ${activeThreat.serials.length} Serials`
                        : `4 BTGs & ${activeThreat.serials.length} Serials`,
                    ],
                    ['ORBAT', `${activeThreat.orbatUnits.length}-Unit ORBAT`],
                    [
                      'DOCTEMPS',
                      actor === 'OLVANA'
                        ? `${activeThreat.doctemps.length} OPAA DOCTEMPs`
                        : `${activeThreat.doctemps.length} TC 7-100.2 DOCTEMPs`,
                    ],
                    ['ISV_PLAYBOOK', `${activeThreat.isvDeltas.length} ISV Counters & CALL`],
                  ] as const
                ).map(([id, lbl]) => (
                  <TacticalPillButton
                    key={id}
                    label={lbl}
                    active={unitCat === id}
                    onPress={() => setUnitCat(id)}
                  />
                ))}
              </ScrollView>
              <TextInput
                value={unitQuery}
                onChangeText={setUnitQuery}
                placeholder={
                  actor === 'OLVANA'
                    ? 'Search 62nd CA-BDE, Recon, ZTQ-15, 3-161, MFRC…'
                    : 'Search 211th, Recon, T-90M, 3-161, MFRC…'
                }
                placeholderTextColor="#b4ad9f"
                style={styles.search}
              />
            </TacticalGlassView>

            <OrbatLineageWireView
              actor={actor}
              orbatUnits={activeThreat.orbatUnits}
              searchQuery={unitQuery}
              onClearSearch={() => setUnitQuery('')}
              onSelectVehicle={(vehId) => {
                setPrimaryTab('vehicles');
                setVehCat('ALL');
                setSelectedVehId(vehId);
              }}
              onOpenListDossier={(orbId) => {
                setSelectedUnitKey(`ORB:${orbId}`);
              }}
            />
          </ScrollView>
        ) : (
          <FlatList
            data={unitItems}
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
                      [
                        'SERIALS',
                        actor === 'OLVANA'
                          ? `4 CABs & ${activeThreat.serials.length} Serials`
                          : `4 BTGs & ${activeThreat.serials.length} Serials`,
                      ],
                      ['ORBAT', `${activeThreat.orbatUnits.length}-Unit ORBAT`],
                      [
                        'DOCTEMPS',
                        actor === 'OLVANA'
                          ? `${activeThreat.doctemps.length} OPAA DOCTEMPs`
                          : `${activeThreat.doctemps.length} TC 7-100.2 DOCTEMPs`,
                      ],
                      ['ISV_PLAYBOOK', `${activeThreat.isvDeltas.length} ISV Counters & CALL`],
                    ] as const
                  ).map(([id, lbl]) => (
                    <TacticalPillButton
                      key={id}
                      label={lbl}
                      active={unitCat === id}
                      onPress={() => setUnitCat(id)}
                    />
                  ))}
                </ScrollView>
                <TextInput
                  value={unitQuery}
                  onChangeText={setUnitQuery}
                  placeholder={
                    actor === 'OLVANA'
                      ? 'Search 62-1 CAB, ZTQ-15, S05, Javelin Crags…'
                      : 'Search 211th, 24th Tank, S05, Javelin Crags…'
                  }
                  placeholderTextColor="#b4ad9f"
                  style={styles.search}
                />
              </TacticalGlassView>
            }
            renderItem={({ item }) => (
              <Pressable
                onPress={() => {
                  triggerHaptic('light');
                  setSelectedUnitKey(item.key);
                }}>
                <TacticalGlassView variant="regular" interactive borderRadius={18} contentStyle={styles.listRow}>
                  <View style={{ flex: 1, gap: 3 }}>
                    <Text style={styles.rowTitle}>{item.title}</Text>
                    <Text style={styles.rowSub} numberOfLines={2}>
                      {item.sub}
                    </Text>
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

function VehicleDossierCard({ vehicle, actor }: { vehicle: VehicleRecord; actor: ThreatActorId }) {
  const toneMap: Record<string, BadgeTone> = {
    crimson: 'crimson',
    amber: 'amber',
    emerald: 'emerald',
    purple: 'purple',
    blue: 'cyan',
  };

  return (
    <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.dossier}>
      <TacticalBadge label={vehicle.standoff.badge} tone={toneMap[vehicle.standoff.tone] || 'cyan'} />
      <Text style={styles.detTitle}>{vehicle.name}</Text>
      <Text style={styles.detSub}>
        {`11th ACR NTC Surrogate: ${vehicle.vismod_surrogate} · Density: ${vehicle.combat_power_per_btg}`}
      </Text>

      {vehicle.serial_refs?.length ? (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
          <TacticalPillButton
            label={`Locate ${aliasTextForThreatActor(vehicle.serial_refs[0].short, actor)} (${vehicle.serial_refs[0].id}) on Map →`}
            ember
            style={{ flex: 1 }}
            onPress={() => {
              dispatchMapCommand({ type: 'SELECT_SERIAL', serialId: vehicle.serial_refs![0].id });
              router.navigate('/map');
            }}
          />
          <TacticalPillButton
            label="Wargame Threat in COFM →"
            onPress={() => {
              const nm = `${vehicle.id} ${vehicle.short_name}`.toUpperCase();
              const redIds =
                actor === 'OLVANA'
                  ? nm.includes('ZTZ')
                    ? ['OLV_CO_ZTZ99A', 'OLV_BTRY_PCL181']
                    : nm.includes('ZTQ')
                      ? ['OLV_CO_ZTQ15', 'OLV_BTRY_PCL181']
                      : nm.includes('ZBD')
                        ? ['OLV_CO_ZBD04A', 'OLV_BTRY_PCL181']
                        : nm.includes('AFT')
                          ? ['OLV_CO_ZBD04A', 'OLV_PLT_AFT10']
                          : nm.includes('PCL')
                            ? ['OLV_CO_ZBL08', 'OLV_BTRY_PCL181']
                            : nm.includes('PHL')
                              ? ['OLV_CO_ZBL08', 'OLV_BTRY_PHL11']
                              : ['OLV_CO_ZBL08', 'OLV_BTRY_PCL181']
                  : nm.includes('T_90') || nm.includes('T-90')
                    ? ['DON_CO_T90M', 'DON_BTRY_2S19M1']
                    : nm.includes('BMP')
                      ? ['DON_CO_BMP3M', 'DON_BTRY_2S19M1']
                      : nm.includes('KORNET')
                        ? ['DON_CO_BTR82A', 'DON_PLT_KORNET_D']
                        : nm.includes('2S19')
                          ? ['DON_CO_BTR82A', 'DON_BTRY_2S19M1']
                          : ['DON_CO_BTR82A', 'DON_BTRY_2S19M1'];
              openCofmWargame({
                step: 3,
                redTemplateIds: redIds,
                title: `Turn 1 · vs ${vehicle.short_name}`,
              });
            }}
          />
        </View>
      ) : (
        <TacticalPillButton
          label="Open 4-Step COFM Calculator →"
          onPress={() => openCofmWargame({ step: 3 })}
        />
      )}

      {vehicle.image_uri ? (
        <View style={styles.sectionBox}>
          <Text style={styles.boxKicker}>{`OFFICIAL ODIN WEG RECOGNITION PROFILE · ${vehicle.traction}`}</Text>
          <View style={styles.photoFrame}>
            <View style={styles.photoCanvas}>
              <Image source={{ uri: vehicle.image_uri }} style={styles.photoImg} contentFit="contain" />
            </View>
          </View>
        </View>
      ) : null}

      <View style={styles.sectionBox}>
        <Text style={styles.boxKicker}>81ST MBCT (ISV) WEAPON STANDOFF MATCHUP</Text>
        <NativeStandoffMatchupSvg vehicle={vehicle} />
        <Text style={styles.bodyTxt}>{`81st Engagement Rule: ${vehicle.standoff.advice}`}</Text>
      </View>

      <View style={styles.kvGrid}>
        <View style={styles.kvCell}>
          <Text style={styles.kvK}>Primary Armament</Text>
          <Text style={styles.kvV}>{vehicle.primary_weapon}</Text>
        </View>
        <View style={styles.kvCell}>
          <Text style={styles.kvK}>Speed (Rd / Off-Rd)</Text>
          <Text style={styles.kvV}>{`${vehicle.max_road_speed_kmh || '—'} / ${vehicle.max_offroad_speed_kmh || '—'} km/h`}</Text>
        </View>
        <View style={styles.kvCell}>
          <Text style={styles.kvK}>Max Climb Slope</Text>
          <Text style={styles.kvV}>{vehicle.max_slope_deg ? `≤${vehicle.max_slope_deg}°` : 'Air / Foot'}</Text>
        </View>
        <View style={styles.kvCell}>
          <Text style={styles.kvK}>Min Turn Radius</Text>
          <Text style={styles.kvV}>{vehicle.turn_r_m ? `${vehicle.turn_r_m} m` : '0 m (Pivot)'}</Text>
        </View>
      </View>

      <View style={styles.sectionBox}>
        <Text style={styles.boxKicker}>PROTECTION & KILL VULNERABILITIES</Text>
        <Text style={styles.bodyTxt}>{`Armor: ${vehicle.armor_class}`}</Text>
        <Text style={styles.bodyTxt}>{`Kill Mechanisms: ${vehicle.vulnerability}`}</Text>
      </View>
    </TacticalGlassView>
  );
}

function UnitDossierCard({
  item,
  actor,
  orbatUnits,
  onSelectOrbat,
  onFocusInOrbatTree,
  onSelectVehicle,
}: {
  item: { kind: string; title: string; sub: string; badge: string; tone: BadgeTone; raw: any };
  actor: ThreatActorId;
  orbatUnits: OrbatUnitRecord[];
  onSelectOrbat: (id: string) => void;
  onFocusInOrbatTree?: () => void;
  onSelectVehicle: (id: string) => void;
}) {
  const r = item.raw;

  if (item.kind === 'SERIAL') {
    return (
      <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.dossier}>
        <TacticalBadge label={`${r.bn_name} · ${r.btg_name}`} tone={item.tone} />
        <Text style={styles.detTitle}>{`${r.id} — ${r.name}`}</Text>
        <Text style={styles.detSub}>{`Role: ${r.role} · ${r.veh_count} Vehicles · ${r.dismount_squad_count || 0} Dismount Squads`}</Text>
        <TacticalPillButton
          label={`Zoom & Track ${r.id} on Live Map →`}
          ember
          onPress={() => {
            dispatchMapCommand({ type: 'SELECT_SERIAL', serialId: r.id });
            router.navigate('/map');
          }}
        />
        <View style={styles.sectionBox}>
          <Text style={styles.boxKicker}>EQUIPMENT & MARCH METRICS</Text>
          <Text style={styles.bodyTxt}>{`Mix: ${r.veh_types_note}`}</Text>
          <Text style={styles.bodyTxt}>{`Column Length (50m / 100m): ${r.standard_len_km} / ${r.dispersed_len_km} km · Pass Time: ${r.pass_time_std_min} min`}</Text>
          <Text style={styles.bodyTxt}>{`Optics: ${aliasTextForThreatActor(r.optics_label || '', actor)} · Smoke/APS: ${aliasTextForThreatActor(r.smoke_type || '', actor)}`}</Text>
        </View>
        <View style={styles.sectionBox}>
          <Text style={styles.boxKicker}>S2 PIR & RECOGNITION CUE</Text>
          <Text style={styles.bodyTxt}>{aliasTextForThreatActor(r.pir_cue || '', actor)}</Text>
        </View>
      </TacticalGlassView>
    );
  }

  if (item.kind === 'DELTA') {
    return (
      <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.dossier}>
        <TacticalBadge label={`81ST MBCT (ISV) ASYMMETRIC EDGE · ${r.confidence}`} tone="emerald" />
        <Text style={styles.detTitle}>{`${r.delta_id} — ${r.aa_id.replace(/_/g, ' ')}`}</Text>
        <View style={[styles.sectionBox, { borderColor: 'rgba(239, 68, 68, 0.48)' }]}>
          <Text style={[styles.boxKicker, { color: '#fca5a5' }]}>
            {actor === 'OLVANA'
              ? 'OPAA SYSTEMS CONFRONTATION ASSUMPTION'
              : 'DGF 11TH ACR LEGACY ABCT/SBCT ASSUMPTION'}
          </Text>
          <Text style={styles.bodyTxt}>{r.legacy_assumption}</Text>
        </View>
        <View style={[styles.sectionBox, { borderColor: 'rgba(34, 197, 94, 0.52)' }]}>
          <Text style={[styles.boxKicker, { color: '#86efac' }]}>81ST MBCT (ISV) CRAG COUNTER-PLAY</Text>
          <Text style={styles.bodyTxt}>{r.isv_mbct_reality}</Text>
        </View>
        <View style={styles.sectionBox}>
          <Text style={styles.boxKicker}>{`DAY-1 EXPLOIT WINDOW (${Math.round(r.weight_day1 * 100)}%)`}</Text>
          <Text style={styles.bodyTxt}>{r.day1_unadapted_opportunity}</Text>
        </View>
      </TacticalGlassView>
    );
  }

  if (item.kind === 'DT') {
    const dtKicker =
      actor === 'OLVANA'
        ? r.category === 'DEFENSE'
          ? 'ATP 7-100.3 FIVE-SPACE DEFENSIVE ARCHITECTURE'
          : 'ATP 7-100.3 OPERATIONAL SYSTEM FUNCTIONAL GROUPS'
        : 'TC 7-100.2 THREE-ZONE DOCTRINAL GEOMETRY';
    return (
      <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.dossier}>
        <TacticalBadge label={`${r.category} · ${r.echelon_id}`} tone="emerald" />
        <Text style={styles.detTitle}>{r.name}</Text>
        <Text style={styles.detSub}>{`Citation: ${r.source_ref}`}</Text>
        <View style={styles.sectionBox}>
          <Text style={styles.boxKicker}>{dtKicker}</Text>
          <NativeDoctempZoneSvg doctemp={r} />
        </View>
        <View style={styles.sectionBox}>
          <Text style={styles.boxKicker}>DOCTRINAL SUMMARY</Text>
          <Text style={styles.bodyTxt}>{r.summary}</Text>
        </View>
        {Array.isArray(r.spacing_rules) && r.spacing_rules.length > 0 ? (
          <View style={styles.sectionBox}>
            <Text style={styles.boxKicker}>OPERATIONAL ELEMENT & ZONE SPACING RULES</Text>
            <View style={{ gap: 8 }}>
              {r.spacing_rules.map(
                (
                  sr: NonNullable<DoctempRecord['spacing_rules']>[number],
                  idx: number,
                ) => {
                  const fromLbl = String(sr.from_element || '').replace(/_/g, ' ');
                  const toLbl = String(sr.to_element || '').replace(/_/g, ' ');
                  const hasMin = typeof sr.min_km === 'number';
                  const hasMax = typeof sr.max_km === 'number';
                  const kmLabel =
                    hasMin && hasMax
                      ? sr.min_km === sr.max_km
                        ? `${sr.min_km} km`
                        : `${sr.min_km}–${sr.max_km} km`
                      : hasMax
                        ? `≤${sr.max_km} km`
                        : hasMin
                          ? `≥${sr.min_km} km`
                          : 'DOCTRINAL';
                  return (
                    <View
                      key={`${sr.from_element}-${sr.to_element}-${idx}`}
                      style={styles.spacingRuleCard}>
                      <View style={styles.spacingRuleTopRow}>
                        <Text style={styles.spacingRulePairTxt}>
                          {`${fromLbl} → ${toLbl}`}
                        </Text>
                        <View style={styles.spacingRuleKmBadge}>
                          <Text style={styles.spacingRuleKmTxt}>{kmLabel}</Text>
                        </View>
                      </View>
                      {sr.notes ? (
                        <Text style={styles.spacingRuleNotesTxt}>{sr.notes}</Text>
                      ) : null}
                      {sr.citation ? (
                        <Text style={styles.spacingRuleCiteTxt}>{`Ref: ${sr.citation}`}</Text>
                      ) : null}
                    </View>
                  );
                },
              )}
            </View>
          </View>
        ) : null}
      </TacticalGlassView>
    );
  }

  if (item.kind === 'ORB') {
    const children = orbatUnits.filter((c) => c.parent_id === r.id);
    const parent = orbatUnits.find((p) => p.id === r.parent_id);
    return (
      <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.dossier}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
          <NatoUnitSymbolSvg
            faction={r.faction}
            echelon={r.echelon}
            branch={(r as OrbatNodeRecord).branch}
            cmdRel={r.cmd_rel}
            size="lg"
          />
          <View style={{ flex: 1, gap: 4 }}>
            <TacticalBadge label={`${r.echelon} · ${r.wff} · ${r.cmd_rel}`} tone={item.tone} />
            <Text style={styles.detTitle}>{r.name}</Text>
            <Text style={styles.detSub}>{`Authorized: ${r.auth_pct}% · Campaign BDA Slant: ${r.bda_pct}%`}</Text>
          </View>
        </View>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          <TacticalPillButton
            label="⚔ Wargame in COFM →"
            ember
            onPress={() => launchCofmForOrbatUnit(r as OrbatNodeRecord, actor)}
          />
          {onFocusInOrbatTree ? (
            <TacticalPillButton
              label="Open Lineage / Wire Chart →"
              onPress={onFocusInOrbatTree}
            />
          ) : null}
          {parent ? (
            <TacticalPillButton label={`↑ Parent: ${parent.short}`} onPress={() => onSelectOrbat(parent.id)} />
          ) : null}
        </View>
        {r.equipment?.length ? (
          <View style={styles.sectionBox}>
            <Text style={styles.boxKicker}>ORGANIC EQUIPMENT (TAP PLATFORM TO INSPECT)</Text>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
              {r.equipment.map((eq: any) => (
                <TacticalPillButton
                  key={eq.vehicle_id}
                  label={`${eq.short_name}: ${eq.qty_cur}/${eq.qty_auth}`}
                  onPress={() => onSelectVehicle(eq.vehicle_id)}
                />
              ))}
            </View>
          </View>
        ) : null}
        {children.length ? (
          <View style={styles.sectionBox}>
            <Text style={styles.boxKicker}>{`SUBORDINATE ELEMENTS (${children.length})`}</Text>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
              {children.map((ch) => (
                <TacticalPillButton
                  key={ch.id}
                  label={`${ch.short} (${ch.bda_pct}%)`}
                  onPress={() => onSelectOrbat(ch.id)}
                />
              ))}
            </View>
          </View>
        ) : null}
      </TacticalGlassView>
    );
  }

  const fpPhys =
    item.kind === 'FP' && r.force_id ? resolveActiveWargamePhysics(actor, r.force_id) : null;

  return (
    <TacticalGlassView variant="regular" borderRadius={22} contentStyle={styles.dossier}>
      <TacticalBadge label={item.badge} tone={item.tone} />
      <Text style={styles.detTitle}>{item.title}</Text>
      <Text style={styles.detSub}>{item.sub}</Text>
      {fpPhys ? (
        <View style={styles.kvGrid}>
          <View style={styles.kvCell}>
            <Text style={styles.kvK}>Slope Ceiling</Text>
            <Text style={styles.kvV}>{fpPhys.climbLabel}</Text>
          </View>
          <View style={styles.kvCell}>
            <Text style={styles.kvK}>Fires & Scoot</Text>
            <Text style={styles.kvV}>{fpPhys.firesLabel}</Text>
          </View>
          <View style={styles.kvCell}>
            <Text style={styles.kvK}>EW / INEW Dome</Text>
            <Text style={styles.kvV}>{fpPhys.ewLabel}</Text>
          </View>
          <View style={styles.kvCell}>
            <Text style={styles.kvK}>Breach / C2 Cliff</Text>
            <Text style={styles.kvV}>{`${fpPhys.breachDelayMin}m · ${fpPhys.ewKillDrag.toFixed(2)}×`}</Text>
          </View>
        </View>
      ) : null}
      <View style={styles.sectionBox}>
        <Text style={styles.bodyTxt}>{r.notes || r.summary || ''}</Text>
      </View>
      {r.force_id ? (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
          <TacticalPillButton
            label={`Load ${fpPhys ? fpPhys.shortPill : r.force_id} on Live Map →`}
            ember
            style={{ flex: 1 }}
            onPress={() => {
              dispatchMapCommand({ type: 'SET_VARIANT', variant: r.force_id });
              router.navigate('/map');
            }}
          />
          <TacticalPillButton
            label="Load in COFM Calculator →"
            onPress={() => {
              const fid = String(r.force_id || '');
              const redIds =
                actor === 'OLVANA'
                  ? fid === 'MTZD_12'
                    ? ['OLV_BN_62_3_MTN_CAB', 'OLV_BTRY_PCL181']
                    : fid === 'MECH_IFV_111' || fid === 'TANK_24'
                      ? ['OLV_BN_62_2_HVY_CAB', 'OLV_PLT_AFT10', 'OLV_BTRY_PCL181']
                      : ['OLV_BN_62_1_MED_CAB', 'OLV_BTRY_PCL181']
                  : fid === 'MECH_IFV_111'
                    ? ['DON_BN_111_BMP3_MRB', 'DON_BTRY_2S19M1']
                    : fid === 'TANK_24'
                      ? ['DON_BN_214_TANK', 'DON_BTRY_2S19M1']
                      : ['DON_BN_211_BTR_MRB', 'DON_BTRY_2S19M1'];
              openCofmWargame({
                step: 3,
                redTemplateIds: redIds,
                title: `Turn 1 · vs ${fpPhys ? fpPhys.shortPill : r.name}`,
              });
            }}
          />
        </View>
      ) : null}
    </TacticalGlassView>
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
    gap: 8,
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
    paddingHorizontal: 12,
    paddingVertical: 10,
    gap: 10,
  },
  thumbFrame: {
    width: 64,
    height: 40,
    borderRadius: 8,
    borderCurve: 'continuous',
    backgroundColor: '#ffffff',
    padding: 2,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  thumbImg: {
    width: '100%',
    height: '100%',
    borderRadius: 6,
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
  photoFrame: {
    width: '100%',
    borderRadius: 12,
    borderCurve: 'continuous',
    backgroundColor: '#ffffff',
    padding: 4,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  photoCanvas: {
    width: '100%',
    aspectRatio: 380 / 228,
    maxHeight: 228,
    borderRadius: 8,
    backgroundColor: '#ffffff',
    overflow: 'hidden',
  },
  photoImg: {
    width: '100%',
    height: '100%',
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
    fontSize: 13.8,
    fontWeight: '800',
  },
  spacingRuleCard: {
    padding: 10,
    borderRadius: 11,
    backgroundColor: 'rgba(255, 255, 255, 0.06)',
    borderWidth: 1,
    borderColor: 'rgba(125, 211, 252, 0.25)',
    gap: 5,
  },
  spacingRuleTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  spacingRulePairTxt: {
    flex: 1,
    color: '#ffffff',
    fontSize: 12.6,
    fontWeight: '800',
  },
  spacingRuleKmBadge: {
    paddingHorizontal: 8,
    paddingVertical: 2.5,
    borderRadius: 999,
    backgroundColor: 'rgba(234, 88, 12, 0.26)',
    borderWidth: 1,
    borderColor: '#fdba74',
  },
  spacingRuleKmTxt: {
    color: '#fef3c7',
    fontSize: 11.8,
    fontWeight: '800',
  },
  spacingRuleNotesTxt: {
    color: '#f5f0e6',
    fontSize: 13.2,
    lineHeight: 18.8,
  },
  spacingRuleCiteTxt: {
    color: '#93c5fd',
    fontSize: 12,
    fontWeight: '700',
  },
});
