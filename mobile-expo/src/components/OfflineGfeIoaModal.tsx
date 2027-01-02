import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import {
  TacticalBadge,
  TacticalGlassView,
  TacticalPillButton,
  triggerHaptic,
} from '@/components/TacticalGlass';
import {
  queryBrowserStorageEstimate,
  S2NTC_IDB_NAME,
  type S2StorageEstimate,
} from '@/data/s2Ioa';
import {
  exportCurrentS2NtcBytes,
  importS2NtcBytesAndPersist,
  resetS2IoaToBuiltin,
  useIoaActiveMeta,
  useIoaModalOpen,
} from '@/data/s2Store';

function detectIsHttpWeb(): boolean {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return false;
  const proto = window.location?.protocol || '';
  return proto === 'http:' || proto === 'https:';
}

function detectIsFileGfe(): boolean {
  if (Platform.OS !== 'web' || typeof window === 'undefined') return false;
  return (window.location?.protocol || '') === 'file:';
}

function resolveGfeDownloadHref(fileName: string): string {
  if (typeof window === 'undefined') return `./gfe/${fileName}`;
  const path = window.location?.pathname || '';
  if (path.startsWith('/81st-s2-march')) {
    return `/81st-s2-march/gfe/${fileName}`;
  }
  return `./gfe/${fileName}`;
}

function formatMb(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0.0 MB';
  const mb = bytes / 1e6;
  if (mb >= 1000) return `${(mb / 1000).toFixed(1)} GB`;
  return `${mb.toFixed(1)} MB`;
}

function formatShortTimestamp(iso: string | null): string {
  if (!iso) return 'Built-in Build 21';
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toISOString().replace('T', ' ').slice(0, 16) + 'Z';
  } catch {
    return iso;
  }
}

export function OfflineGfeHubBannerCard() {
  const meta = useIoaActiveMeta();
  const [, setModalOpen] = useIoaModalOpen();
  const [clientMounted, setClientMounted] = useState<boolean>(() =>
    Boolean((globalThis as any).__GFE_SINGLE_FILE_MODE__),
  );

  useEffect(() => {
    setClientMounted(true);
  }, []);

  if (Platform.OS !== 'web') return null;

  const isFileGfe = clientMounted && detectIsFileGfe();
  const isHttpWeb = clientMounted && detectIsHttpWeb();
  const isCustom = meta.source === 'indexeddb';

  const triggerDirectAnchorDownload = (fileName: string) => {
    if (typeof document === 'undefined') return;
    const a = document.createElement('a');
    a.href = resolveGfeDownloadHref(fileName);
    a.download = fileName;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  };

  return (
    <TacticalGlassView variant="regular" borderRadius={20} contentStyle={styles.bannerCard}>
      <View style={styles.rowBetween}>
        <TacticalBadge
          label={
            isFileGfe
              ? 'AIR-GAPPED GFE · FILE:// · CSP LOCKED'
              : 'OFFLINE GFE & IOA DATA (.S2NTC)'
          }
          tone={isFileGfe ? 'emerald' : 'cyan'}
        />
        <TacticalBadge
          label={isCustom ? `CUSTOM · ${meta.version}` : `BUILD 21 · ${meta.version}`}
          tone={isCustom ? 'amber' : 'neutral'}
        />
      </View>

      <Text style={styles.bannerTitle}>
        {isFileGfe
          ? 'STIG Air-Gapped GFE Edition · ODIN IOA .s2ntc Field Updater'
          : 'Download Single-File Offline GFE App (.html) & IOA Data (.s2ntc)'}
      </Text>

      <Text style={styles.bannerSub}>
        {`Active Pack: ${meta.passCount} Passes · ${meta.opCount} OPs & COPs · K1–K${meta.ktCount} Key Terrain · ${meta.naiCount} NAIs · ${meta.olvanaPhotoCount} OPAA WEG Photos`}
      </Text>

      <View style={styles.bannerBtnRow}>
        {isHttpWeb ? (
          <>
            <TacticalPillButton
              label="⬇ Offline GFE (.html)"
              ember
              onPress={() => triggerDirectAnchorDownload('81st_S2_NTC_Offline_GFE.html')}
              style={{ flex: 1.15 }}
            />
            <TacticalPillButton
              label="⬇ Data (.s2ntc)"
              onPress={() => triggerDirectAnchorDownload('81st_S2_NTC_Data_v21.s2ntc')}
              style={{ flex: 0.95 }}
            />
          </>
        ) : null}
        <TacticalPillButton
          label={isFileGfe ? 'Offline GFE / IOA Data (.s2ntc) →' : 'IOA Manager'}
          ember={isFileGfe}
          active={isCustom}
          onPress={() => setModalOpen(true)}
          style={isFileGfe ? { flex: 1 } : undefined}
        />
      </View>
    </TacticalGlassView>
  );
}

export function OfflineGfeIoaModal() {
  const [open, setOpen] = useIoaModalOpen();
  const meta = useIoaActiveMeta();
  const [storageEst, setStorageEst] = useState<S2StorageEstimate | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [busyLabel, setBusyLabel] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);
  const fileInputRef = useRef<any>(null);

  const refreshStorageMeter = useCallback(() => {
    if (Platform.OS !== 'web') return;
    queryBrowserStorageEstimate()
      .then((est) => setStorageEst(est))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (open && Platform.OS === 'web') {
      refreshStorageMeter();
    }
  }, [open, meta.version, meta.importedAt, refreshStorageMeter]);

  if (Platform.OS !== 'web') return null;

  const isHttpWeb = detectIsHttpWeb();
  const isFileGfe = detectIsFileGfe();

  const handleImportFile = async (file: File | null | undefined) => {
    if (!file) return;
    setBusyLabel(`Unpacking & validating ${file.name}…`);
    setStatusMsg(null);
    try {
      const buf = await file.arrayBuffer();
      const nextMeta = await importS2NtcBytesAndPersist(buf, file.name);
      triggerHaptic('success');
      setStatusMsg({
        kind: 'ok',
        text: `Applied ${file.name} (${nextMeta.version} · ${nextMeta.passCount} Passes, ${nextMeta.opCount} OPs, K1–K${nextMeta.ktCount}, ${nextMeta.naiCount} NAIs) & persisted to IndexedDB (${S2NTC_IDB_NAME}).`,
      });
      refreshStorageMeter();
    } catch (err: any) {
      triggerHaptic('error');
      setStatusMsg({
        kind: 'err',
        text: err?.message || 'Failed to import .s2ntc data pack.',
      });
    } finally {
      setBusyLabel(null);
      if (fileInputRef.current) {
        try {
          fileInputRef.current.value = '';
        } catch {}
      }
    }
  };

  const handleExportCurrent = async () => {
    setBusyLabel('Compressing active pack via CompressionStream("gzip")…');
    setStatusMsg(null);
    try {
      const { bytes, fileName } = await exportCurrentS2NtcBytes();
      const blob = new Blob([bytes as unknown as BlobPart], {
        type: 'application/octet-stream',
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = fileName;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(() => {
        try {
          URL.revokeObjectURL(url);
        } catch {}
      }, 2500);
      setStatusMsg({
        kind: 'ok',
        text: `Exported ${fileName} (${(bytes.byteLength / 1024).toFixed(0)} KB gzip).`,
      });
    } catch (err: any) {
      setStatusMsg({
        kind: 'err',
        text: err?.message || 'Failed to export .s2ntc pack.',
      });
    } finally {
      setBusyLabel(null);
    }
  };

  const handleResetBuiltin = async () => {
    setBusyLabel('Restoring Built-In Build 21 baseline…');
    setStatusMsg(null);
    try {
      const restored = await resetS2IoaToBuiltin();
      triggerHaptic('light');
      setStatusMsg({
        kind: 'ok',
        text: `Restored Built-In Build 21 (${restored.passCount} Passes, ${restored.opCount} OPs, K1–K${restored.ktCount}, ${restored.naiCount} NAIs) and cleared IndexedDB override.`,
      });
      refreshStorageMeter();
    } catch (err: any) {
      setStatusMsg({
        kind: 'err',
        text: err?.message || 'Failed to reset to Built-In Build 21.',
      });
    } finally {
      setBusyLabel(null);
    }
  };

  const usedPct =
    storageEst && storageEst.quotaBytes > 0
      ? Math.min(100, Math.max(1, (100 * storageEst.usageBytes) / storageEst.quotaBytes))
      : 2;

  const HtmlDiv = 'div' as any;
  const HtmlInput = 'input' as any;
  const HtmlAnchor = 'a' as any;

  return (
    <Modal
      visible={open}
      transparent
      animationType="fade"
      onRequestClose={() => setOpen(false)}>
      <View style={styles.backdrop}>
        <View style={styles.sheetWrap}>
          <TacticalGlassView variant="sheet" borderRadius={24} contentStyle={styles.sheetInner}>
            <View style={styles.headerRow}>
              <View style={{ flex: 1, gap: 3 }}>
                <View style={styles.badgeRow}>
                  <TacticalBadge
                    label={
                      isFileGfe
                        ? 'AIR-GAPPED GFE · FILE:// · CONNECT-SRC NONE'
                        : 'ODIN-STYLE INTERACTIVE OFFLINE APP (IOA)'
                    }
                    tone={isFileGfe ? 'emerald' : 'cyan'}
                  />
                  <TacticalBadge
                    label={
                      meta.source === 'indexeddb'
                        ? `INDEXEDDB · ${meta.version}`
                        : `BUILT-IN · ${meta.version}`
                    }
                    tone={meta.source === 'indexeddb' ? 'amber' : 'neutral'}
                  />
                </View>
                <Text style={styles.modalTitle}>Offline GFE / IOA Data (.s2ntc)</Text>
              </View>
              <TacticalPillButton label="✕ Close" onPress={() => setOpen(false)} />
            </View>

            <ScrollView
              style={{ maxHeight: 620 }}
              contentContainerStyle={styles.scrollContent}
              showsVerticalScrollIndicator={false}>
              {/* Section 1: 1-Click Downloads on Live HTTPS / HTTP Web */}
              {isHttpWeb ? (
                <View style={styles.sectionBox}>
                  <Text style={styles.sectionKicker}>
                    1-CLICK GFE AIR-GAP BUNDLE & DATA PACK DOWNLOADS
                  </Text>
                  <Text style={styles.sectionDesc}>
                    Save the single-file Offline GFE App onto Army 365 / DoD SAFE / SharePoint and
                    double-click directly in STIG&apos;d Microsoft Edge (file://, zero internet,
                    connect-src &apos;none&apos;).
                  </Text>
                  <View style={styles.dlButtonCol}>
                    <HtmlAnchor
                      href={resolveGfeDownloadHref('81st_S2_NTC_Offline_GFE.html')}
                      download="81st_S2_NTC_Offline_GFE.html"
                      data-testid="ioa-download-gfe-html"
                      style={{
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '3px',
                        padding: '12px 14px',
                        borderRadius: '14px',
                        backgroundColor: '#ea580c',
                        border: '1px solid rgba(253, 186, 116, 0.88)',
                        color: '#ffffff',
                        textDecoration: 'none',
                        cursor: 'pointer',
                      }}>
                      <span style={{ fontSize: '14px', fontWeight: 800 }}>
                        Download Full Offline GFE App (.html) ↓
                      </span>
                      <span style={{ fontSize: '12px', color: '#ffedd5', fontWeight: 600 }}>
                        81st_S2_NTC_Offline_GFE.html · Single-File Air-Gap App (Build 21 Pre-Embedded)
                      </span>
                    </HtmlAnchor>

                    <HtmlAnchor
                      href={resolveGfeDownloadHref('81st_S2_NTC_Data_v21.s2ntc')}
                      download="81st_S2_NTC_Data_v21.s2ntc"
                      data-testid="ioa-download-s2ntc"
                      style={{
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '3px',
                        padding: '12px 14px',
                        borderRadius: '14px',
                        backgroundColor: 'rgba(14, 116, 144, 0.42)',
                        border: '1px solid rgba(125, 211, 252, 0.72)',
                        color: '#ffffff',
                        textDecoration: 'none',
                        cursor: 'pointer',
                      }}>
                      <span style={{ fontSize: '14px', fontWeight: 800 }}>
                        Download Data-Only Pack (.s2ntc) ↓
                      </span>
                      <span style={{ fontSize: '12px', color: '#bae6fd', fontWeight: 600 }}>
                        81st_S2_NTC_Data_v21.s2ntc · ~1.0 MB Gzipped Field Intelligence Update Pack
                      </span>
                    </HtmlAnchor>
                  </View>
                </View>
              ) : null}

              {/* Section 2: Active Pack Telemetry & IndexedDB Storage Meter */}
              <View style={styles.sectionBox}>
                <View style={styles.rowBetween}>
                  <Text style={styles.sectionKicker}>
                    ACTIVE PACK & INDEXEDDB STORAGE METER ({S2NTC_IDB_NAME})
                  </Text>
                  <Text style={styles.monoMeta}>{formatShortTimestamp(meta.importedAt || meta.generatedAt)}</Text>
                </View>

                <View style={styles.metricsGrid}>
                  <View style={styles.metricCell}>
                    <Text style={styles.metricVal}>{meta.passCount}</Text>
                    <Text style={styles.metricLbl}>Passes</Text>
                  </View>
                  <View style={styles.metricCell}>
                    <Text style={styles.metricVal}>{meta.opCount}</Text>
                    <Text style={styles.metricLbl}>OPs & COPs</Text>
                  </View>
                  <View style={styles.metricCell}>
                    <Text style={styles.metricVal}>{`K1–K${meta.ktCount}`}</Text>
                    <Text style={styles.metricLbl}>Key Terrain</Text>
                  </View>
                  <View style={styles.metricCell}>
                    <Text style={styles.metricVal}>{meta.naiCount}</Text>
                    <Text style={styles.metricLbl}>Blue NAIs</Text>
                  </View>
                </View>

                <Text style={styles.packDetailTxt}>
                  {`Source: ${meta.source === 'indexeddb' ? `IndexedDB Override (${meta.fileName || 'custom.s2ntc'})` : 'Pre-Embedded Build 21 Baseline'} · Version ${meta.version} · ${meta.olvanaPhotoCount} OPAA WEG Photos`}
                </Text>

                <View style={styles.meterTrack}>
                  <View style={[styles.meterFill, { width: `${usedPct}%` }]} />
                </View>
                <Text style={styles.storageMeterTxt} testID="ioa-storage-meter">
                  {storageEst && storageEst.supported && storageEst.quotaBytes > 0
                    ? `IndexedDB Storage Used: ${formatMb(storageEst.usageBytes)} · Available Space: ${formatMb(storageEst.availableBytes)} / ${formatMb(storageEst.quotaBytes)}`
                    : `IndexedDB Store (${S2NTC_IDB_NAME}) Ready · Local Air-Gapped Persistence Active`}
                </Text>
              </View>

              {/* Section 3: ODIN-Style Drag-and-Drop / Choose .s2ntc File Importer */}
              <View style={styles.sectionBox}>
                <Text style={styles.sectionKicker}>
                  DRAG & DROP OR CHOOSE FIELD UPDATE PACK (.S2NTC)
                </Text>

                <HtmlInput
                  ref={fileInputRef}
                  id="s2ntc-file-input"
                  data-testid="s2ntc-file-input"
                  type="file"
                  accept=".s2ntc,.gz,.json"
                  style={{ display: 'none' }}
                  onChange={(ev: any) => {
                    const f = ev?.target?.files?.[0];
                    if (f) handleImportFile(f);
                  }}
                />

                <HtmlDiv
                  data-testid="s2ntc-dropzone"
                  onDragEnter={(ev: any) => {
                    ev.preventDefault();
                    ev.stopPropagation();
                    setDragActive(true);
                  }}
                  onDragOver={(ev: any) => {
                    ev.preventDefault();
                    ev.stopPropagation();
                    setDragActive(true);
                  }}
                  onDragLeave={(ev: any) => {
                    ev.preventDefault();
                    ev.stopPropagation();
                    setDragActive(false);
                  }}
                  onDrop={(ev: any) => {
                    ev.preventDefault();
                    ev.stopPropagation();
                    setDragActive(false);
                    const f = ev?.dataTransfer?.files?.[0];
                    if (f) handleImportFile(f);
                  }}
                  onClick={() => fileInputRef.current?.click?.()}
                  style={{
                    border: dragActive
                      ? '2px dashed #38bdf8'
                      : '1.5px dashed rgba(255, 255, 255, 0.36)',
                    backgroundColor: dragActive
                      ? 'rgba(14, 116, 144, 0.34)'
                      : 'rgba(15, 14, 12, 0.52)',
                    borderRadius: '16px',
                    padding: '18px 14px',
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    justifyContent: 'center',
                    gap: '8px',
                    cursor: 'pointer',
                    textAlign: 'center',
                  }}>
                  <span
                    style={{
                      color: '#7dd3fc',
                      fontSize: '13.5px',
                      fontWeight: 800,
                      letterSpacing: '0.3px',
                    }}>
                    {busyLabel || 'DROP .S2NTC DATA PACK HERE'}
                  </span>
                  <span style={{ color: '#e5dfd3', fontSize: '12.2px' }}>
                    Supports gzip-compressed (.s2ntc) or plain JSON S2 catalog bundles · Decompressed via native C++ DecompressionStream(&apos;gzip&apos;)
                  </span>
                </HtmlDiv>

                <View style={styles.actionBtnRow}>
                  <TacticalPillButton
                    label="Choose .s2ntc File"
                    ember
                    onPress={() => fileInputRef.current?.click?.()}
                    style={{ flex: 1.15 }}
                  />
                  <TacticalPillButton
                    label="Export Current .s2ntc"
                    onPress={handleExportCurrent}
                    style={{ flex: 1.15 }}
                  />
                  <TacticalPillButton
                    label="Reset to Built-In Build 21"
                    onPress={handleResetBuiltin}
                    style={{ flex: 1.3 }}
                  />
                </View>
              </View>

              {statusMsg ? (
                <View
                  style={[
                    styles.statusBanner,
                    statusMsg.kind === 'ok' ? styles.statusBannerOk : styles.statusBannerErr,
                  ]}>
                  <Text
                    testID="ioa-status-message"
                    style={[
                      styles.statusBannerTxt,
                      { color: statusMsg.kind === 'ok' ? '#bbf7d0' : '#fecaca' },
                    ]}>
                    {statusMsg.text}
                  </Text>
                </View>
              ) : null}
            </ScrollView>
          </TacticalGlassView>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  bannerCard: {
    padding: 15,
    gap: 8,
  },
  rowBetween: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    flexWrap: 'wrap',
  },
  bannerTitle: {
    color: '#ffffff',
    fontSize: 15.5,
    fontWeight: '800',
    lineHeight: 20.5,
  },
  bannerSub: {
    color: '#e5dfd3',
    fontSize: 12.5,
    lineHeight: 17.5,
  },
  bannerBtnRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 6,
    marginTop: 2,
  },
  backdrop: {
    flex: 1,
    backgroundColor: 'rgba(10, 9, 8, 0.76)',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 14,
  },
  sheetWrap: {
    width: '100%',
    maxWidth: 600,
  },
  sheetInner: {
    padding: 18,
    gap: 12,
  },
  headerRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: 10,
  },
  badgeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 6,
  },
  modalTitle: {
    color: '#ffffff',
    fontSize: 19,
    fontWeight: '800',
  },
  scrollContent: {
    gap: 12,
    paddingBottom: 4,
  },
  sectionBox: {
    padding: 13,
    borderRadius: 16,
    backgroundColor: 'rgba(18, 15, 12, 0.56)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.18)',
    gap: 9,
  },
  sectionKicker: {
    color: '#7dd3fc',
    fontSize: 11.8,
    fontWeight: '800',
    letterSpacing: 0.4,
  },
  sectionDesc: {
    color: '#e5dfd3',
    fontSize: 12.6,
    lineHeight: 18,
  },
  dlButtonCol: {
    gap: 8,
  },
  monoMeta: {
    color: '#cbd5e1',
    fontSize: 11.5,
    fontWeight: '700',
  },
  metricsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  metricCell: {
    flex: 1,
    minWidth: 100,
    paddingVertical: 8,
    paddingHorizontal: 10,
    borderRadius: 11,
    backgroundColor: 'rgba(255, 255, 255, 0.08)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.18)',
    alignItems: 'center',
    gap: 2,
  },
  metricVal: {
    color: '#ffffff',
    fontSize: 16,
    fontWeight: '800',
  },
  metricLbl: {
    color: '#d6d0c4',
    fontSize: 11.5,
    fontWeight: '700',
  },
  packDetailTxt: {
    color: '#f5f0e6',
    fontSize: 12.4,
    fontWeight: '700',
  },
  meterTrack: {
    height: 7,
    borderRadius: 99,
    backgroundColor: 'rgba(255, 255, 255, 0.12)',
    overflow: 'hidden',
  },
  meterFill: {
    height: '100%',
    borderRadius: 99,
    backgroundColor: '#38bdf8',
  },
  storageMeterTxt: {
    color: '#bae6fd',
    fontSize: 12,
    fontWeight: '700',
  },
  actionBtnRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 7,
  },
  statusBanner: {
    padding: 11,
    borderRadius: 13,
    borderWidth: 1,
  },
  statusBannerOk: {
    backgroundColor: 'rgba(20, 83, 45, 0.56)',
    borderColor: 'rgba(74, 222, 128, 0.72)',
  },
  statusBannerErr: {
    backgroundColor: 'rgba(127, 29, 29, 0.58)',
    borderColor: 'rgba(248, 113, 113, 0.76)',
  },
  statusBannerTxt: {
    fontSize: 12.5,
    fontWeight: '700',
    lineHeight: 18,
  },
});
