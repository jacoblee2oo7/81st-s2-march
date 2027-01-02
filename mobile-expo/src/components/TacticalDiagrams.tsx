import { Asset } from 'expo-asset';
import { router } from 'expo-router';
import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Modal,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TouchableOpacity,
  useWindowDimensions,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, { Circle, Line, Polygon, Polyline, Rect, Text as SvgText } from 'react-native-svg';
import { WebView, type WebViewProps } from 'react-native-webview';

import {
  aliasTextForThreatActor,
  dispatchMapCommand,
  getThreatActor,
  OLVANA_OPAA_PACK,
  S2_CATALOG,
  useThreatActor,
  type DoctempRecord,
  type DoctempZoneTone,
  type KeyTerrainRecord,
  type PassRecord,
  type VehicleRecord,
} from '@/data/s2Store';

type NativeWebViewInstance = WebView<Record<string, unknown>>;
const NativeWebView = WebView as unknown as React.ComponentType<
  WebViewProps & { ref?: React.Ref<NativeWebViewInstance> }
>;

let _cachedEngineUri: string | null = null;
let _enginePromise: Promise<string> | null = null;
const _gfeBlobQueryCache = new Map<string, string>();
const MAX_GFE_BLOB_CACHE = 18;

export function getCachedHeadlessEngineUri(): string | null {
  if (
    !_cachedEngineUri &&
    Platform.OS === 'web' &&
    typeof window !== 'undefined' &&
    typeof (window as any).__GFE_ENGINE_HTML__ === 'string' &&
    (window as any).__GFE_ENGINE_HTML__.length > 0
  ) {
    _cachedEngineUri = '__GFE_INLINE_ENGINE__';
  }
  return _cachedEngineUri;
}

/**
 * Builds a `file://`- and `blob:`-safe iframe `src` for `headless_map_engine.html` on Web.
 * On air-gapped GFE single-file bundles where `window.__GFE_ENGINE_HTML__` is hydrated via
 * `DecompressionStream('gzip')`, appending `?query` to a `blob:` URL fails in Chromium/Edge
 * (`ERR_FILE_NOT_FOUND`). Instead, we inject `window.__GFE_QUERY__` into `<head>` and cache
 * a `blob:` URL per query string.
 */
export function resolveWebEngineIframeSrc(baseUri: string, queryStr: string): string {
  const cleanQuery = queryStr.replace(/^\?/, '');
  if (Platform.OS === 'web' && typeof window !== 'undefined') {
    const engineHtml = (window as any).__GFE_ENGINE_HTML__;
    if (typeof engineHtml === 'string' && engineHtml.length > 0) {
      const hit = _gfeBlobQueryCache.get(cleanQuery);
      if (hit) return hit;
      const storageGuard =
        'try{void window.localStorage;}catch(_){var _m={},_s={getItem:function(k){return Object.prototype.hasOwnProperty.call(_m,k)?_m[k]:null;},setItem:function(k,v){_m[k]=String(v);},removeItem:function(k){delete _m[k];},clear:function(){_m={};},key:function(i){return Object.keys(_m)[i]||null;},get length(){return Object.keys(_m).length;}};try{Object.defineProperty(window,"localStorage",{value:_s,configurable:true});}catch(_){}try{Object.defineProperty(window,"sessionStorage",{value:_s,configurable:true});}catch(_){}}';
      const inj = `<script>${storageGuard}window.__GFE_QUERY__=${JSON.stringify('?' + cleanQuery)};</script>`;
      const headIdx = engineHtml.indexOf('<head>');
      const patched =
        headIdx >= 0
          ? engineHtml.slice(0, headIdx + 6) + inj + engineHtml.slice(headIdx + 6)
          : inj + engineHtml;
      const blobUrl = URL.createObjectURL(new Blob([patched], { type: 'text/html' }));
      if (_gfeBlobQueryCache.size >= MAX_GFE_BLOB_CACHE) {
        for (const [oldKey, oldUrl] of _gfeBlobQueryCache.entries()) {
          if (oldKey !== 'mode=map') {
            _gfeBlobQueryCache.delete(oldKey);
            try {
              URL.revokeObjectURL(oldUrl);
            } catch {}
            break;
          }
        }
      }
      _gfeBlobQueryCache.set(cleanQuery, blobUrl);
      return blobUrl;
    }

    let resolvedBase = baseUri;
    if (
      resolvedBase.startsWith('/assets/') &&
      window.location.pathname.startsWith('/81st-s2-march/')
    ) {
      resolvedBase = `/81st-s2-march${resolvedBase}`;
    }
    return `${resolvedBase}${resolvedBase.includes('?') ? '&' : '?'}${cleanQuery}`;
  }
  return `${baseUri}${baseUri.includes('?') ? '&' : '?'}${cleanQuery}`;
}

function useSandTableStageHeight(height: number, minDesktop = 410): number {
  const { width } = useWindowDimensions();
  if (Platform.OS === 'web' && width >= 900 && height >= 220) {
    return Math.max(height, minDesktop);
  }
  return height;
}

export async function resolveHeadlessEngineUri(forceRefresh = false): Promise<string> {
  if (forceRefresh) {
    _cachedEngineUri = null;
    _enginePromise = null;
  }
  if (_cachedEngineUri) return _cachedEngineUri;
  if (_enginePromise) return _enginePromise;
  _enginePromise = (async () => {
    if (Platform.OS === 'web' && typeof window !== 'undefined') {
      const win = window as any;
      if (typeof win.__GFE_ENGINE_HTML__ === 'string' && win.__GFE_ENGINE_HTML__.length > 0) {
        _cachedEngineUri = '__GFE_INLINE_ENGINE__';
        return _cachedEngineUri;
      }
      if (win.__GFE_ENGINE_READY__ && typeof win.__GFE_ENGINE_READY__.then === 'function') {
        try {
          await win.__GFE_ENGINE_READY__;
        } catch {}
        if (typeof win.__GFE_ENGINE_HTML__ === 'string' && win.__GFE_ENGINE_HTML__.length > 0) {
          _cachedEngineUri = '__GFE_INLINE_ENGINE__';
          return _cachedEngineUri;
        }
      }
    }
    const mod = require('../../assets/engine/headless_map_engine.html');
    const asset = Asset.fromModule(mod);
    if (Platform.OS === 'web') {
      _cachedEngineUri = asset.uri;
      return asset.uri;
    }
    if (forceRefresh || !asset.downloaded || !asset.localUri) {
      asset.downloaded = false;
      await asset.downloadAsync();
    }
    _cachedEngineUri = asset.localUri || asset.uri;
    return _cachedEngineUri;
  })();
  return _enginePromise;
}

/**
 * Interactive 60-FPS 3D Isometric Cutaway Pass Sand-Table Component.
 * Shares the offline embedded 2m/4m/5m bare-earth LiDAR heightfield & GIS road tracks!
 */
export function Pass3dSandTableEmbed({
  passId,
  height = 246,
  defaultOrbitActive = false,
  inFullscreenModal = false,
  immersive = false,
  onCloseParentModal,
}: {
  passId: string;
  height?: number;
  /** True inside non-scrolling bottom sheets; false inside vertical dossiers so page scroll never gets trapped. */
  defaultOrbitActive?: boolean;
  inFullscreenModal?: boolean;
  immersive?: boolean;
  onCloseParentModal?: () => void;
}) {
  const insets = useSafeAreaInsets();
  const actor = useThreatActor();
  const [uri, setUri] = useState<string | null>(_cachedEngineUri);
  const [orbitActive, setOrbitActive] = useState<boolean>(defaultOrbitActive || inFullscreenModal);
  const [expanded, setExpanded] = useState<boolean>(false);
  const [immersiveMax, setImmersiveMax] = useState<boolean>(false);
  const [modalPassId, setModalPassId] = useState<string>(passId);
  const [showModalXsec, setShowModalXsec] = useState<boolean>(false);
  const webRef = useRef<NativeWebViewInstance>(null);
  const webIframeRef = useRef<any>(null);
  const initialPassRef = useRef<string>(passId);
  const initialActorRef = useRef(actor);

  const sendChildCmd = useCallback((cmdObj: Record<string, unknown>) => {
    const cmd = JSON.stringify({ __fromExpoNative: true, ...cmdObj });
    if (Platform.OS === 'web') {
      try {
        webIframeRef.current?.contentWindow?.postMessage(cmd, '*');
      } catch (_) {}
    } else if (webRef.current) {
      webRef.current.injectJavaScript(`window.__expoNativeCmd && window.__expoNativeCmd(${cmd}); true;`);
    }
  }, []);

  const handleEngineMsg = useCallback(
    (raw: unknown) => {
      try {
        const data = typeof raw === 'string' ? JSON.parse(raw) : raw;
        if (!data || typeof data !== 'object') return;
        if ((data as any).type === 'DEPLOY_3D_OP_TO_MAP') {
          setExpanded(false);
          if (onCloseParentModal) onCloseParentModal();
          dispatchMapCommand({
            type: 'DROP_OP',
            x: Number((data as any).x),
            y: Number((data as any).y),
            label: String((data as any).label || '81st 3D OP'),
            zoom: 11.5,
          });
          router.navigate('/map');
        } else if ((data as any).type === 'PASS3D_READY') {
          sendChildCmd({ type: 'SET_THREAT_ACTOR', actor });
          if (inFullscreenModal) {
            sendChildCmd({ type: 'SET_3D_IMMERSIVE', immersive });
          }
        }
      } catch (_) {}
    },
    [onCloseParentModal, actor, inFullscreenModal, immersive, sendChildCmd]
  );

  useEffect(() => {
    if (Platform.OS !== 'web' || typeof window === 'undefined') return;
    const onMsg = (ev: MessageEvent) => {
      if (webIframeRef.current && ev.source === webIframeRef.current.contentWindow) {
        handleEngineMsg(ev.data);
      }
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, [handleEngineMsg]);

  useEffect(() => {
    setModalPassId(passId);
  }, [passId]);

  useEffect(() => {
    let alive = true;
    resolveHeadlessEngineUri().then((u) => {
      if (alive) setUri(u);
    });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (!uri) return;
    sendChildCmd({ type: 'SET_THREAT_ACTOR', actor });
  }, [actor, uri, sendChildCmd]);

  useEffect(() => {
    if (!uri) return;
    sendChildCmd({ type: 'RENDER_PASS_3D', passId });
  }, [passId, uri, sendChildCmd]);

  useEffect(() => {
    if (!uri || !inFullscreenModal) return;
    sendChildCmd({ type: 'SET_3D_IMMERSIVE', immersive });
  }, [immersive, inFullscreenModal, uri, sendChildCmd]);

  if (!uri) {
    return (
      <View style={[styles.loaderBox, { height }]}>
        <ActivityIndicator color="#ea580c" />
        <Text style={styles.loaderTxt}>Loading 2m/4m Bare-Earth LiDAR Sand-Table…</Text>
      </View>
    );
  }

  const passQuery = `mode=pass3d&pass=${encodeURIComponent(initialPassRef.current)}&actor=${encodeURIComponent(initialActorRef.current)}`;
  const fullUrl =
    Platform.OS === 'web'
      ? resolveWebEngineIframeSrc(uri, passQuery)
      : `${uri}${uri.includes('?') ? '&' : '?'}${passQuery}`;
  const passes = S2_CATALOG.passes || [];
  const modalIdx = Math.max(0, passes.findIndex((p) => p.id === modalPassId));
  const modalPass = passes[modalIdx] || passes[0];

  const closeExpandedModal = () => {
    setImmersiveMax(false);
    setExpanded(false);
  };

  const fullscreenModal = !inFullscreenModal && modalPass ? (
    <Modal
      visible={expanded}
      animationType="slide"
      presentationStyle="fullScreen"
      supportedOrientations={['portrait', 'landscape', 'landscape-left', 'landscape-right']}
      onRequestClose={closeExpandedModal}>
      {expanded ? (
        <View
          style={[
            styles.fsRoot,
            immersiveMax && { paddingHorizontal: 0, gap: 3 },
            {
              paddingTop: immersiveMax ? Math.max(6, insets.top + 2) : Math.max(10, insets.top + 4),
              paddingBottom: immersiveMax ? Math.max(6, insets.bottom) : Math.max(12, insets.bottom + 4),
            },
          ]}>
          {immersiveMax ? (
            <View style={styles.fsMaxFloatingBar}>
              <Text style={styles.fsMaxFloatingTitle} numberOfLines={1}>
                {`${modalPass.name} · ${Math.round(modalPass.saddle_elev_m)}m (≤18° ${Math.round(modalPass.throat_width_18deg_m)}m)`}
              </Text>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                <TouchableOpacity
                  activeOpacity={0.75}
                  onPress={() => setImmersiveMax(false)}
                  style={styles.fsMaxToggleBtnOn}>
                  <Text style={styles.fsMaxToggleTxt}>⤡ HUD</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  activeOpacity={0.75}
                  onPress={closeExpandedModal}
                  hitSlop={{ top: 14, bottom: 14, left: 12, right: 14 }}
                  accessibilityRole="button"
                  accessibilityLabel="Close 3D viewer"
                  style={styles.fsCloseBtnCompact}>
                  <Text style={styles.fsCloseTxt}>✕ Done</Text>
                </TouchableOpacity>
              </View>
            </View>
          ) : (
            <>
              <View style={styles.fsHeader}>
                <View style={{ flex: 1, gap: 1 }}>
                  <Text style={styles.fsKicker}>
                    {`FULL-SCREEN 3D PASS SAND-TABLE · ${modalIdx + 1} / ${passes.length}`}
                  </Text>
                  <Text style={styles.fsTitle} numberOfLines={1}>{modalPass.name}</Text>
                  <Text style={styles.fsSub} numberOfLines={1}>
                    {`${modalPass.mgrs_8} · Saddle ${modalPass.saddle_elev_m.toFixed(1)}m · ≤18° ${Math.round(modalPass.throat_width_18deg_m)}m · ${modalPass.dem_source}`}
                  </Text>
                </View>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                  <TouchableOpacity
                    activeOpacity={0.75}
                    onPress={() => {
                      setShowModalXsec(false);
                      setImmersiveMax(true);
                    }}
                    style={styles.fsMaxToggleBtn}>
                    <Text style={styles.fsMaxToggleTxt}>⤢ Max</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    activeOpacity={0.72}
                    onPress={closeExpandedModal}
                    hitSlop={{ top: 16, bottom: 16, left: 12, right: 16 }}
                    accessibilityRole="button"
                    accessibilityLabel="Close 3D viewer"
                    style={styles.fsCloseBtn}>
                    <Text style={styles.fsCloseTxt}>✕ Done</Text>
                  </TouchableOpacity>
                </View>
              </View>

              <View style={styles.fsNavRow}>
                <Pressable
                  onPress={() => setModalPassId(passes[(modalIdx - 1 + passes.length) % passes.length].id)}
                  style={styles.fsNavBtn}>
                  <Text style={styles.fsNavTxt}>‹ Prev</Text>
                </Pressable>
                <Pressable
                  onPress={() => setShowModalXsec(false)}
                  style={[styles.fsNavBtn, !showModalXsec && styles.fsNavBtnOn]}>
                  <Text style={styles.fsNavTxt}>Full 3D</Text>
                </Pressable>
                <Pressable
                  onPress={() => setShowModalXsec((v) => !v)}
                  style={[styles.fsNavBtn, showModalXsec && styles.fsNavBtnOn]}>
                  <Text style={styles.fsNavTxt}>A–A′ Cut</Text>
                </Pressable>
                <Pressable
                  onPress={() => setModalPassId(passes[(modalIdx + 1) % passes.length].id)}
                  style={styles.fsNavBtn}>
                  <Text style={styles.fsNavTxt}>Next ›</Text>
                </Pressable>
              </View>
            </>
          )}

          <View style={styles.fsStage}>
            <Pass3dSandTableEmbed
              passId={modalPass.id}
              defaultOrbitActive
              inFullscreenModal
              immersive={immersiveMax}
              onCloseParentModal={closeExpandedModal}
            />
          </View>

          {!immersiveMax && showModalXsec ? (
            <View style={styles.fsFooterCard}>
              <NativePassCrossSectionSvg pass={modalPass} />
            </View>
          ) : null}
        </View>
      ) : (
        <View style={{ flex: 1, backgroundColor: '#12100e' }} />
      )}
    </Modal>
  ) : null;

  const inlineFooterBar = !inFullscreenModal ? (
    <View style={styles.naiInlineFooter}>
      <Pressable
        onPress={() => setOrbitActive((v) => !v)}
        style={[styles.naiInlineBtn, orbitActive && styles.orbitToggleBtnActive]}>
        <Text style={styles.orbitToggleTxt} numberOfLines={1}>
          {orbitActive ? '✓ Lock Scroll' : '↻ Orbit 360°'}
        </Text>
      </Pressable>
      <Pressable onPress={() => setExpanded(true)} style={[styles.naiInlineBtn, styles.naiExpandBtn]}>
        <Text style={styles.orbitToggleTxt} numberOfLines={1}>⤢ Expand 3D</Text>
      </Pressable>
      {fullscreenModal}
    </View>
  ) : null;

  const stageHeight = useSandTableStageHeight(height, 410);
  const wrapStyle = inFullscreenModal
    ? [styles.embedWrap, { flex: 1 }]
    : [styles.embedWrap, { height: stageHeight }];

  if (Platform.OS === 'web') {
    const IframeTag = 'iframe' as any;
    return (
      <View style={inFullscreenModal ? { flex: 1 } : { gap: 6 }}>
        <View style={wrapStyle}>
          <IframeTag
            ref={webIframeRef}
            src={fullUrl}
            style={{
              position: 'absolute',
              top: 0,
              left: 0,
              width: '100%',
              height: '100%',
              border: 'none',
              backgroundColor: '#1a1714',
            }}
            title={`3D Isometric Sand-Table ${passId}`}
          />
          {!inFullscreenModal && !orbitActive ? <View style={styles.scrollShield} /> : null}
        </View>
        {inlineFooterBar}
      </View>
    );
  }

  const allowDir = uri.startsWith('file://') ? uri.replace(/\/[^/]+$/, '/') : undefined;
  const nativeUri = uri.startsWith('file://') ? uri : fullUrl;
  const initJs = `window.__ACTIVE_THREAT_ACTOR__ = ${JSON.stringify(actor)}; window.__EXPO_INIT_MODE = "pass3d"; window.__EXPO_INIT_PASS = ${JSON.stringify(passId)}; true;`;
  const actorCmd = JSON.stringify({ __fromExpoNative: true, type: 'SET_THREAT_ACTOR', actor });
  const renderCmd = JSON.stringify({ __fromExpoNative: true, type: 'RENDER_PASS_3D', passId });
  return (
    <View style={inFullscreenModal ? { flex: 1 } : { gap: 6 }}>
      <View style={wrapStyle}>
        {!inFullscreenModal && expanded ? (
          <View style={{ flex: 1, backgroundColor: '#1a1714' }} />
        ) : (
          <NativeWebView
            ref={webRef}
            source={{ uri: nativeUri }}
            injectedJavaScriptBeforeContentLoaded={initJs}
            onLoadEnd={() => {
              webRef.current?.injectJavaScript(
                `window.__expoNativeCmd && (window.__expoNativeCmd(${actorCmd}), window.__expoNativeCmd(${renderCmd})); true;`
              );
            }}
            onContentProcessDidTerminate={() => webRef.current?.reload()}
            onRenderProcessGone={() => {
              webRef.current?.reload();
              return true;
            }}
            onMessage={(ev) => handleEngineMsg(ev.nativeEvent.data)}
            originWhitelist={['*']}
            allowingReadAccessToURL={allowDir}
            allowFileAccess
            allowFileAccessFromFileURLs
            allowUniversalAccessFromFileURLs
            javaScriptEnabled
            domStorageEnabled
            scrollEnabled={false}
            bounces={false}
            containerStyle={{ backgroundColor: '#1a1714' }}
            style={{ flex: 1, backgroundColor: '#1a1714' }}
          />
        )}
        {!inFullscreenModal && !orbitActive ? <View style={styles.scrollShield} /> : null}
      </View>
      {inlineFooterBar}
    </View>
  );
}

/**
 * 100% Native Vector Bare-Earth LiDAR Local Canyon Cross-Section (A - A')
 */
export function NativePassCrossSectionSvg({ pass }: { pass: PassRecord }) {
  const xsec = pass.xsec_local;
  const W = 312;
  const H = 94;
  const padL = 44;
  const padR = 6;
  const padT = 6;
  const padB = 6;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const halfM = xsec?.half_m || 600;
  const pts = xsec?.pts || [
    [-halfM, pass.saddle_elev_m + 55],
    [-120, pass.saddle_elev_m + 4],
    [0, pass.saddle_elev_m],
    [120, pass.saddle_elev_m + 5],
    [halfM, pass.saddle_elev_m + 70],
  ];
  let minE = Infinity;
  let maxE = -Infinity;
  pts.forEach(([, z]) => {
    if (z < minE) minE = z;
    if (z > maxE) maxE = z;
  });
  const spanE = Math.max(24, maxE - minE);
  const xOf = (off: number) => padL + ((off + halfM) / (2 * halfM)) * plotW;
  const yOf = (el: number) => padT + plotH - ((el - minE) / spanE) * plotH;

  const polyPts = pts.map(([o, z]) => `${xOf(o).toFixed(1)},${yOf(z).toFixed(1)}`).join(' ');
  const fillPts = `${padL},${padT + plotH} ${polyPts} ${padL + plotW},${padT + plotH}`;

  const w18 = Math.max(12, pass.throat_width_18deg_m || 180);
  const w25 = Math.max(w18, pass.throat_width_25deg_m || 450);
  const x18L = Math.max(padL, xOf(-w18 * 0.5));
  const x18R = Math.min(padL + plotW, xOf(w18 * 0.5));
  const x25L = Math.max(padL, xOf(-Math.min(halfM, w25 * 0.5)));
  const x25R = Math.min(padL + plotW, xOf(Math.min(halfM, w25 * 0.5)));
  const ySad = Math.min(padT + plotH - 4, Math.max(padT + 4, yOf(pass.saddle_elev_m)));
  const lCrest = Math.round(xsec?.left_crest_m || pass.flank_crest_elev_m?.[0] || maxE);
  const rCrest = Math.round(xsec?.right_crest_m || pass.flank_crest_elev_m?.[1] || maxE);
  const fmtW = (m: number) => (m >= 1000 ? `${(m / 1000).toFixed(2)}km` : `${Math.round(m)}m`);

  return (
    <View style={{ gap: 5 }}>
      <View style={styles.chartMetaRow}>
        <Text style={[styles.chartMetaBold, { color: '#7dd3fc' }]} numberOfLines={1}>
          {`A (${lCrest}m) · ≤18° ${fmtW(w18)}`}
        </Text>
        <Text style={[styles.chartMetaBold, { color: '#fcd34d' }]} numberOfLines={1}>
          {`≤25° ${fmtW(w25)} · A′ (${rCrest}m)`}
        </Text>
      </View>
      <View style={{ width: '100%', aspectRatio: W / H, maxHeight: 136 }}>
        <Svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid meet" width="100%" height="100%">
          <Rect
            x={padL}
            y={padT}
            width={plotW}
            height={plotH}
            rx={6}
            fill="rgba(255,255,255,0.06)"
            stroke="rgba(255,255,255,0.24)"
          />
          <Rect x={x25L} y={padT} width={Math.max(2, x25R - x25L)} height={plotH} fill="rgba(245,158,11,0.18)" />
          <Rect x={x18L} y={padT} width={Math.max(3, x18R - x18L)} height={plotH} fill="rgba(56,189,248,0.28)" />
          <Polygon points={fillPts} fill="rgba(180,152,112,0.46)" />
          <Polyline points={polyPts} fill="none" stroke="#f8fafc" strokeWidth={2.2} strokeLinejoin="round" />
          <Line
            x1={xOf(0)}
            y1={padT}
            x2={xOf(0)}
            y2={padT + plotH}
            stroke="#38bdf8"
            strokeDasharray="4,3"
            strokeWidth={1.5}
          />
          <Circle cx={xOf(0)} cy={ySad} r={4.5} fill="#f59e0b" stroke="#0f172a" strokeWidth={1.5} />
          <SvgText x={padL - 5} y={padT + 11} textAnchor="end" fontSize={12} fontWeight="700" fill="#e5dfd3">
            {`${Math.round(maxE)}m`}
          </SvgText>
          <SvgText x={padL - 5} y={padT + plotH - 1} textAnchor="end" fontSize={12} fontWeight="700" fill="#e5dfd3">
            {`${Math.round(minE)}m`}
          </SvgText>
        </Svg>
      </View>
      <View style={styles.chartMetaRow}>
        <Text style={styles.chartAxisTxt}>{`-${halfM}m`}</Text>
        <Text style={[styles.chartMetaBold, { color: '#ffffff' }]} numberOfLines={1}>
          {`Floor ${Math.round(pass.saddle_elev_m)}m (${pass.dem_source})`}
        </Text>
        <Text style={styles.chartAxisTxt}>{`+${halfM}m`}</Text>
      </View>
    </View>
  );
}

export interface KtVignetteItem {
  idx: number;
  shortPill: string;
  hHour: string;
  minute: number;
  coa: string;
  coaLabel: string;
  title: string;
  opRole: string;
  enemyValue: string;
  friendlyValue: string;
}

export interface KtVignetteStatePayload {
  ktId: string;
  actionsOn: boolean;
  vigIdx: number;
  opEyeH: number;
  vignettes: KtVignetteItem[];
  actors: { side: 'BLUE' | 'RED'; label: string; clear: boolean; distKm: number; deltaElevM: number }[];
}

/**
 * Interactive 60-FPS 3D Bare-Earth LiDAR Key Terrain Overwatch & Viewshed Sand-Table Component.
 * Shares the offline embedded 2m/4m/5m bare-earth LiDAR heightfield & 3D LOS raycaster!
 */
export function KeyTerrain3dSandTableEmbed({
  ktId,
  height = 250,
  defaultOrbitActive = false,
  defaultActionsOn = false,
  inFullscreenModal = false,
  immersive = false,
  hideCanvasVigStrip = false,
  externalActionsReq,
  onVignetteStateChange,
  onCloseParentModal,
}: {
  ktId: string;
  height?: number;
  defaultOrbitActive?: boolean;
  defaultActionsOn?: boolean;
  inFullscreenModal?: boolean;
  immersive?: boolean;
  hideCanvasVigStrip?: boolean;
  externalActionsReq?: { seq: number; actionsOn: boolean; vigIdx?: number } | null;
  onVignetteStateChange?: (st: KtVignetteStatePayload) => void;
  onCloseParentModal?: () => void;
}) {
  const insets = useSafeAreaInsets();
  const actor = useThreatActor();
  const [uri, setUri] = useState<string | null>(_cachedEngineUri);
  const [orbitActive, setOrbitActive] = useState<boolean>(defaultOrbitActive || inFullscreenModal);
  const [expanded, setExpanded] = useState<boolean>(false);
  const [immersiveMax, setImmersiveMax] = useState<boolean>(false);
  const [modalKtId, setModalKtId] = useState<string>(ktId);
  const [modalSubPanel, setModalSubPanel] = useState<'none' | 'actions' | 'rose' | 'rubric'>('none');
  const [modalVigState, setModalVigState] = useState<KtVignetteStatePayload | null>(null);
  const [childActReq, setChildActReq] = useState<{ seq: number; actionsOn: boolean; vigIdx?: number } | null>(null);
  const [openModalWithActions, setOpenModalWithActions] = useState<boolean>(false);
  const webRef = useRef<NativeWebViewInstance>(null);
  const webIframeRef = useRef<any>(null);
  const initialKtRef = useRef<string>(ktId);
  const initialActorRef = useRef(actor);

  const sendChildCmd = useCallback((cmdObj: Record<string, unknown>) => {
    const cmd = JSON.stringify({ __fromExpoNative: true, ...cmdObj });
    if (Platform.OS === 'web') {
      try {
        webIframeRef.current?.contentWindow?.postMessage(cmd, '*');
      } catch (_) {}
    } else if (webRef.current) {
      webRef.current.injectJavaScript(`window.__expoNativeCmd && window.__expoNativeCmd(${cmd}); true;`);
    }
  }, []);

  const handleEngineMsg = useCallback(
    (raw: unknown) => {
      try {
        const data = typeof raw === 'string' ? JSON.parse(raw) : raw;
        if (!data || typeof data !== 'object') return;
        if ((data as any).type === 'DEPLOY_3D_OP_TO_MAP') {
          setImmersiveMax(false);
          setExpanded(false);
          if (onCloseParentModal) onCloseParentModal();
          dispatchMapCommand({
            type: 'DROP_OP',
            x: Number((data as any).x),
            y: Number((data as any).y),
            label: String((data as any).label || '81st 3D OP'),
            zoom: 11.5,
          });
          router.navigate('/map');
        } else if ((data as any).type === 'KT_VIGNETTE_STATE') {
          if (onVignetteStateChange) {
            onVignetteStateChange(data as KtVignetteStatePayload);
          }
        } else if ((data as any).type === 'KT3D_READY') {
          sendChildCmd({ type: 'SET_THREAT_ACTOR', actor });
          if (inFullscreenModal) {
            sendChildCmd({ type: 'SET_3D_IMMERSIVE', immersive });
            sendChildCmd({ type: 'SET_HIDE_CANVAS_VIG_STRIP', hide: hideCanvasVigStrip });
          }
          if (externalActionsReq) {
            sendChildCmd({
              type: 'SET_KT_ACTIONS',
              actionsOn: externalActionsReq.actionsOn,
              vigIdx: externalActionsReq.vigIdx,
            });
          } else if (defaultActionsOn) {
            sendChildCmd({ type: 'SET_KT_ACTIONS', actionsOn: true, vigIdx: 0 });
          }
        }
      } catch (_) {}
    },
    [onCloseParentModal, onVignetteStateChange, actor, inFullscreenModal, immersive, hideCanvasVigStrip, externalActionsReq, defaultActionsOn, sendChildCmd]
  );

  useEffect(() => {
    if (Platform.OS !== 'web' || typeof window === 'undefined') return;
    const onMsg = (ev: MessageEvent) => {
      if (webIframeRef.current && ev.source === webIframeRef.current.contentWindow) {
        handleEngineMsg(ev.data);
      }
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, [handleEngineMsg]);

  useEffect(() => {
    setModalKtId(ktId);
  }, [ktId]);

  useEffect(() => {
    let alive = true;
    resolveHeadlessEngineUri().then((u) => {
      if (alive) setUri(u);
    });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (!uri) return;
    sendChildCmd({ type: 'SET_THREAT_ACTOR', actor });
  }, [actor, uri, sendChildCmd]);

  useEffect(() => {
    if (!uri) return;
    sendChildCmd({
      type: 'RENDER_KT_3D',
      ktId,
      defaultActions: defaultActionsOn,
      defaultVigIdx: 0,
    });
  }, [ktId, uri, defaultActionsOn, sendChildCmd]);

  useEffect(() => {
    if (!uri || !inFullscreenModal) return;
    sendChildCmd({ type: 'SET_3D_IMMERSIVE', immersive });
  }, [immersive, inFullscreenModal, uri, sendChildCmd]);

  useEffect(() => {
    if (!uri || !inFullscreenModal) return;
    sendChildCmd({ type: 'SET_HIDE_CANVAS_VIG_STRIP', hide: hideCanvasVigStrip });
  }, [hideCanvasVigStrip, inFullscreenModal, uri, sendChildCmd]);

  useEffect(() => {
    if (!uri || !externalActionsReq) return;
    sendChildCmd({
      type: 'SET_KT_ACTIONS',
      actionsOn: externalActionsReq.actionsOn,
      vigIdx: externalActionsReq.vigIdx,
    });
  }, [externalActionsReq, uri, sendChildCmd]);

  if (!uri) {
    return (
      <View style={[styles.loaderBox, { height }]}>
        <ActivityIndicator color="#a855f7" />
        <Text style={styles.loaderTxt}>Loading 3D Key Terrain Viewshed Sand-Table…</Text>
      </View>
    );
  }

  const ktQuery = `mode=kt3d&kt=${encodeURIComponent(initialKtRef.current)}${defaultActionsOn ? '&actions=1' : ''}&actor=${encodeURIComponent(initialActorRef.current)}`;
  const fullUrl =
    Platform.OS === 'web'
      ? resolveWebEngineIframeSrc(uri, ktQuery)
      : `${uri}${uri.includes('?') ? '&' : '?'}${ktQuery}`;
  const opsDeck = S2_CATALOG.officialOps || [];
  const isOpDeck = opsDeck.some((o) => o.kt_id === modalKtId);
  const kts = isOpDeck ? opsDeck : (S2_CATALOG.keyTerrain || []);
  const modalIdx = Math.max(0, kts.findIndex((k) => k.kt_id === modalKtId));
  const modalKt = kts[modalIdx] || kts[0];

  const closeExpandedModal = () => {
    setImmersiveMax(false);
    setOpenModalWithActions(false);
    setExpanded(false);
  };

  const openFull3dModal = (withActions = false) => {
    setOpenModalWithActions(withActions);
    setImmersiveMax(false);
    setModalSubPanel(withActions ? 'actions' : 'none');
    if (withActions) {
      setChildActReq((prev) => ({ seq: (prev?.seq || 0) + 1, actionsOn: true, vigIdx: 0 }));
    }
    setExpanded(true);
  };

  const activeVigs = modalVigState?.vignettes || [];
  const curVigIdx = Math.max(0, Math.min(Math.max(0, activeVigs.length - 1), modalVigState?.vigIdx || 0));
  const curVig = activeVigs[curVigIdx] || null;
  const curActors = modalVigState?.actors || [];

  const fullscreenModal = !inFullscreenModal && modalKt ? (
    <Modal
      visible={expanded}
      animationType="slide"
      presentationStyle="fullScreen"
      supportedOrientations={['portrait', 'landscape', 'landscape-left', 'landscape-right']}
      onRequestClose={closeExpandedModal}>
      {expanded ? (
        <View
          style={[
            styles.fsRoot,
            immersiveMax && { paddingHorizontal: 0, gap: 3 },
            {
              paddingTop: immersiveMax ? Math.max(6, insets.top + 2) : Math.max(10, insets.top + 4),
              paddingBottom: immersiveMax ? Math.max(6, insets.bottom) : Math.max(12, insets.bottom + 4),
            },
          ]}>
          {immersiveMax ? (
            <View style={styles.fsMaxFloatingBar}>
              <Text style={styles.fsMaxFloatingTitle} numberOfLines={1}>
                {`${modalKt.kt_id} · ${modalKt.short_name || modalKt.name} (${Math.round(modalKt.elev_m)}m)`}
              </Text>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                <TouchableOpacity
                  activeOpacity={0.75}
                  onPress={() => {
                    const nextOn = !(modalVigState?.actionsOn);
                    setChildActReq((prev) => ({ seq: (prev?.seq || 0) + 1, actionsOn: nextOn, vigIdx: curVigIdx }));
                  }}
                  style={[styles.fsMaxToggleBtn, modalVigState?.actionsOn && styles.fsActBtnOn]}>
                  <Text style={styles.fsMaxToggleTxt}>⚡ Actions</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  activeOpacity={0.75}
                  onPress={() => setImmersiveMax(false)}
                  style={styles.fsMaxToggleBtnOn}>
                  <Text style={styles.fsMaxToggleTxt}>⤡ HUD</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  activeOpacity={0.75}
                  onPress={closeExpandedModal}
                  hitSlop={{ top: 14, bottom: 14, left: 12, right: 14 }}
                  accessibilityRole="button"
                  accessibilityLabel="Close 3D viewer"
                  style={styles.fsCloseBtnCompact}>
                  <Text style={styles.fsCloseTxt}>✕ Done</Text>
                </TouchableOpacity>
              </View>
            </View>
          ) : (
            <>
              <View style={styles.fsHeader}>
                <View style={{ flex: 1, gap: 1 }}>
                  <Text style={[styles.fsKicker, { color: '#fde047' }]}>
                    {`${modalKt.tier_label || 'KEY TERRAIN'} · ${(modalKt.score_100 ?? 75).toFixed(1)}/100 (${modalIdx + 1}/${kts.length})`}
                  </Text>
                  <Text style={styles.fsTitle} numberOfLines={1}>{`${modalKt.kt_id} — ${modalKt.name}`}</Text>
                  <Text style={styles.fsSub} numberOfLines={1}>
                    {`${modalKt.mgrs} · ${modalKt.elev_m.toFixed(1)}m (+${Math.round(modalKt.prominence_2km_m || 20)}m prom) · Jav ${modalKt.vis_2500m_pct ?? 60}% / TOW ${modalKt.vis_3750m_pct ?? 55}%`}
                  </Text>
                </View>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                  <TouchableOpacity
                    activeOpacity={0.75}
                    onPress={() => {
                      setModalSubPanel('none');
                      setImmersiveMax(true);
                    }}
                    style={styles.fsMaxToggleBtn}>
                    <Text style={styles.fsMaxToggleTxt}>⤢ Max</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    activeOpacity={0.72}
                    onPress={closeExpandedModal}
                    hitSlop={{ top: 16, bottom: 16, left: 12, right: 16 }}
                    accessibilityRole="button"
                    accessibilityLabel="Close 3D viewer"
                    style={styles.fsCloseBtn}>
                    <Text style={styles.fsCloseTxt}>✕ Done</Text>
                  </TouchableOpacity>
                </View>
              </View>

              <View style={styles.fsNavRow}>
                <Pressable
                  onPress={() => setModalKtId(kts[(modalIdx - 1 + kts.length) % kts.length].kt_id)}
                  style={[styles.fsNavBtn, { flex: 0.65 }]}>
                  <Text style={styles.fsNavTxt}>‹</Text>
                </Pressable>
                <Pressable
                  onPress={() => setModalSubPanel('none')}
                  style={[styles.fsNavBtn, modalSubPanel === 'none' && styles.fsNavBtnOn]}>
                  <Text style={styles.fsNavTxt}>Full 3D</Text>
                </Pressable>
                <Pressable
                  onPress={() => {
                    if (modalSubPanel === 'actions') {
                      setModalSubPanel('none');
                    } else {
                      setModalSubPanel('actions');
                      setChildActReq((prev) => ({ seq: (prev?.seq || 0) + 1, actionsOn: true, vigIdx: curVigIdx }));
                    }
                  }}
                  style={[
                    styles.fsNavBtn,
                    { flex: 1.28 },
                    (modalSubPanel === 'actions' || modalVigState?.actionsOn) && styles.fsActBtnOn,
                  ]}>
                  <Text style={styles.fsNavTxt}>⚡ Actions</Text>
                </Pressable>
                <Pressable
                  onPress={() => setModalSubPanel((p) => (p === 'rose' ? 'none' : 'rose'))}
                  style={[styles.fsNavBtn, modalSubPanel === 'rose' && styles.fsNavBtnOn]}>
                  <Text style={styles.fsNavTxt}>Rose</Text>
                </Pressable>
                <Pressable
                  onPress={() => setModalSubPanel((p) => (p === 'rubric' ? 'none' : 'rubric'))}
                  style={[styles.fsNavBtn, modalSubPanel === 'rubric' && styles.fsNavBtnOn]}>
                  <Text style={styles.fsNavTxt}>Rubric</Text>
                </Pressable>
                <Pressable
                  onPress={() => setModalKtId(kts[(modalIdx + 1) % kts.length].kt_id)}
                  style={[styles.fsNavBtn, { flex: 0.65 }]}>
                  <Text style={styles.fsNavTxt}>›</Text>
                </Pressable>
              </View>
            </>
          )}

          <View style={styles.fsStage}>
            <KeyTerrain3dSandTableEmbed
              ktId={modalKt.kt_id}
              defaultOrbitActive
              defaultActionsOn={openModalWithActions}
              inFullscreenModal
              immersive={immersiveMax}
              hideCanvasVigStrip={!immersiveMax && modalSubPanel === 'actions'}
              externalActionsReq={childActReq}
              onVignetteStateChange={(st) => {
                setModalVigState(st);
                if (st.actionsOn && modalSubPanel !== 'rose' && modalSubPanel !== 'rubric' && !immersiveMax && openModalWithActions) {
                  setModalSubPanel('actions');
                  setOpenModalWithActions(false);
                }
              }}
              onCloseParentModal={closeExpandedModal}
            />
          </View>

          {!immersiveMax && modalSubPanel === 'actions' && curVig ? (
            <View style={styles.fsVigCard}>
              <View style={styles.fsVigPillRow}>
                {activeVigs.map((v) => {
                  const isSel = v.idx === curVigIdx;
                  return (
                    <Pressable
                      key={v.idx}
                      onPress={() =>
                        setChildActReq((prev) => ({ seq: (prev?.seq || 0) + 1, actionsOn: true, vigIdx: v.idx }))
                      }
                      style={[styles.fsVigPill, isSel && styles.fsVigPillOn]}>
                      <Text style={[styles.fsVigPillTxt, isSel && { color: '#fef9c3' }]} numberOfLines={1}>
                        {aliasTextForThreatActor(v.shortPill, actor)}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>

              <View style={styles.fsVigTitleRow}>
                <Text style={styles.fsVigTitle} numberOfLines={1}>
                  {`${aliasTextForThreatActor(curVig.coaLabel, actor)} · ${aliasTextForThreatActor(curVig.title, actor)}`}
                </Text>
              </View>

              {curActors.length > 0 ? (
                <View style={styles.fsVigChipRow}>
                  {curActors.map((a, ai) => {
                    const isBlue = a.side === 'BLUE';
                    const cleanLbl = aliasTextForThreatActor(a.label, actor).replace(/^(81st|Red|OPFOR|Blue|Friendly)\s+/i, '');
                    return (
                      <View
                        key={`${a.label}-${ai}`}
                        style={[
                          styles.fsVigActorChip,
                          {
                            backgroundColor: isBlue ? 'rgba(3, 105, 161, 0.36)' : 'rgba(153, 27, 27, 0.38)',
                            borderColor: a.clear ? (isBlue ? '#38bdf8' : '#34d399') : '#f59e0b',
                          },
                        ]}>
                        <Text style={styles.fsVigActorTxt}>
                          {`${isBlue ? '■ 81st' : '◆ Red'} ${cleanLbl}: ${a.clear ? `SEES ${a.distKm}km` : 'MASKED'}`}
                        </Text>
                      </View>
                    );
                  })}
                </View>
              ) : null}

              <Text style={styles.fsVigBody}>
                <Text style={{ color: '#fda4af', fontWeight: '800' }}>Enemy Seen / Masked: </Text>
                {aliasTextForThreatActor(curVig.enemyValue, actor)}
              </Text>
              <Text style={styles.fsVigBody}>
                <Text style={{ color: '#7dd3fc', fontWeight: '800' }}>Friendly Overwatch: </Text>
                {aliasTextForThreatActor(curVig.friendlyValue, actor)}
              </Text>

              <View style={styles.fsVigFooterRow}>
                <Text style={styles.fsVigSensorTxt}>
                  {`Perch: +${modalVigState?.opEyeH ?? 1.8}m (tap 1.8m/25m in 3D to test sUAS)`}
                </Text>
                <TouchableOpacity
                  activeOpacity={0.78}
                  onPress={() => {
                    const targetCoa = curVig.coa;
                    const targetMin = curVig.minute;
                    const targetKt = modalKt.kt_id;
                    closeExpandedModal();
                    dispatchMapCommand({
                      type: 'JUMP_VIGNETTE',
                      ktId: targetKt,
                      coa: targetCoa,
                      minute: targetMin,
                      zoom: 11.2,
                    });
                    router.navigate('/map');
                  }}
                  style={styles.fsVigJumpBtn}>
                  <Text style={styles.fsVigJumpTxt}>{`Live Map @ ${curVig.hHour} →`}</Text>
                </TouchableOpacity>
              </View>
            </View>
          ) : !immersiveMax && modalSubPanel === 'rose' ? (
            <View style={styles.fsFooterCard}>
              <NativeKeyTerrainViewshedSvg kt={modalKt} />
            </View>
          ) : !immersiveMax && modalSubPanel === 'rubric' ? (
            <View style={styles.fsFooterCard}>
              <NativeKeyTerrainRubricSvg kt={modalKt} />
            </View>
          ) : null}
        </View>
      ) : (
        <View style={{ flex: 1, backgroundColor: '#12100e' }} />
      )}
    </Modal>
  ) : null;

  const ktInlineFooterBar = !inFullscreenModal ? (
    <View style={styles.naiInlineFooter}>
      <Pressable
        onPress={() => setOrbitActive((v) => !v)}
        style={[styles.naiInlineBtn, orbitActive && styles.orbitToggleBtnActive]}>
        <Text style={styles.orbitToggleTxt} numberOfLines={1}>
          {orbitActive ? '✓ Lock Scroll' : '↻ Orbit'}
        </Text>
      </Pressable>
      <Pressable onPress={() => openFull3dModal(false)} style={[styles.naiInlineBtn, styles.naiExpandBtn]}>
        <Text style={styles.orbitToggleTxt} numberOfLines={1}>⤢ Full 3D</Text>
      </Pressable>
      <Pressable
        onPress={() => openFull3dModal(true)}
        style={[
          styles.naiInlineBtn,
          { flex: 1.25, backgroundColor: 'rgba(180, 83, 9, 0.95)', borderColor: '#fde047' },
        ]}>
        <Text style={[styles.orbitToggleTxt, { color: '#fef9c3' }]} numberOfLines={1}>⚡ 3D Actions</Text>
      </Pressable>
      {fullscreenModal}
    </View>
  ) : null;

  const stageHeight = useSandTableStageHeight(height, 410);
  const wrapStyle = inFullscreenModal
    ? [styles.embedWrap, { flex: 1 }]
    : [styles.embedWrap, { height: stageHeight }];

  if (Platform.OS === 'web') {
    const IframeTag = 'iframe' as any;
    return (
      <View style={inFullscreenModal ? { flex: 1 } : { gap: 6 }}>
        <View style={wrapStyle}>
          <IframeTag
            ref={webIframeRef}
            src={fullUrl}
            style={{
              position: 'absolute',
              top: 0,
              left: 0,
              width: '100%',
              height: '100%',
              border: 'none',
              backgroundColor: '#1a1714',
            }}
            title={`3D Key Terrain Sand-Table ${ktId}`}
          />
          {!inFullscreenModal && !orbitActive ? <View style={styles.scrollShield} /> : null}
        </View>
        {ktInlineFooterBar}
      </View>
    );
  }

  const allowDir = uri.startsWith('file://') ? uri.replace(/\/[^/]+$/, '/') : undefined;
  const nativeUri = uri.startsWith('file://') ? uri : fullUrl;
  const initJs = `window.__ACTIVE_THREAT_ACTOR__ = ${JSON.stringify(actor)}; window.__EXPO_INIT_MODE = "kt3d"; window.__EXPO_INIT_KT = ${JSON.stringify(ktId)}; window.__EXPO_INIT_ACTIONS = ${Boolean(defaultActionsOn)}; true;`;
  const actorCmd = JSON.stringify({ __fromExpoNative: true, type: 'SET_THREAT_ACTOR', actor });
  const renderCmd = JSON.stringify({
    __fromExpoNative: true,
    type: 'RENDER_KT_3D',
    ktId,
    defaultActions: defaultActionsOn,
    defaultVigIdx: 0,
  });
  return (
    <View style={inFullscreenModal ? { flex: 1 } : { gap: 6 }}>
      <View style={wrapStyle}>
        {!inFullscreenModal && expanded ? (
          <View style={{ flex: 1, backgroundColor: '#1a1714' }} />
        ) : (
          <NativeWebView
            ref={webRef}
            source={{ uri: nativeUri }}
            injectedJavaScriptBeforeContentLoaded={initJs}
            onLoadEnd={() => {
              webRef.current?.injectJavaScript(
                `window.__expoNativeCmd && (window.__expoNativeCmd(${actorCmd}), window.__expoNativeCmd(${renderCmd})); true;`
              );
            }}
            onContentProcessDidTerminate={() => webRef.current?.reload()}
            onRenderProcessGone={() => {
              webRef.current?.reload();
              return true;
            }}
            onMessage={(ev) => handleEngineMsg(ev.nativeEvent.data)}
            originWhitelist={['*']}
            allowingReadAccessToURL={allowDir}
            allowFileAccess
            allowFileAccessFromFileURLs
            allowUniversalAccessFromFileURLs
            javaScriptEnabled
            domStorageEnabled
            scrollEnabled={false}
            bounces={false}
            containerStyle={{ backgroundColor: '#1a1714' }}
            style={{ flex: 1, backgroundColor: '#1a1714' }}
          />
        )}
        {!inFullscreenModal && !orbitActive ? <View style={styles.scrollShield} /> : null}
      </View>
      {ktInlineFooterBar}
    </View>
  );
}

/**
 * 100% Native Vector Dual-Panel Key Terrain 360° LiDAR Viewshed Rose & 4.0 km Grazing-LOS Profile
 */
export function NativeKeyTerrainViewshedSvg({ kt }: { kt: KeyTerrainRecord }) {
  const W = 312;
  const H = 118;
  const cxR = 56;
  const cyR = 59;
  const maxR = 40;

  const vs = kt.viewshed_36 && kt.viewshed_36.length >= 12 ? kt.viewshed_36 : [];
  const rosePts = vs
    .map((row) => {
      const ar = (Number(row[0]) * Math.PI) / 180.0;
      const rPx = Math.min(1.0, Math.max(0.08, Number(row[2] || 2.0) / 4.0)) * maxR;
      return `${(cxR + Math.sin(ar) * rPx).toFixed(1)},${(cyR - Math.cos(ar) * rPx).toFixed(1)}`;
    })
    .join(' ');

  const rJav = (2.5 / 4.0) * maxR;
  const rTow = (3.75 / 4.0) * maxR;

  const pX = 152;
  const pY = 8;
  const pW = 154;
  const pH = 92;
  const tr =
    kt.dominant_transect && kt.dominant_transect.length >= 8
      ? kt.dominant_transect
      : ([
          [0, kt.elev_m, 1],
          [2000, kt.elev_m - 35, 1],
          [4000, kt.elev_m - 60, 1],
        ] as [number, number, number][]);

  let minE = Infinity;
  let maxE = -Infinity;
  tr.forEach(([, z]) => {
    if (z < minE) minE = z;
    if (z > maxE) maxE = z;
  });
  const spanE = Math.max(28, maxE - minE);
  const xOf = (dM: number) => pX + (Math.min(4000, Math.max(0, dM)) / 4000.0) * pW;
  const yOf = (el: number) => pY + pH - ((el - minE) / spanE) * pH;

  const polyStr = tr.map(([d, z]) => `${xOf(d).toFixed(1)},${yOf(z).toFixed(1)}`).join(' ');
  const fillStr = `${pX},${pY + pH} ${polyStr} ${pX + pW},${pY + pH}`;
  const xJav = xOf(2500);
  const xTow = xOf(3750);

  return (
    <View style={{ gap: 5 }}>
      <View style={styles.chartMetaRow}>
        <Text style={[styles.chartMetaBold, { color: '#f8fafc' }]}>360° Viewshed (4km)</Text>
        <Text style={[styles.chartMetaBold, { color: '#7dd3fc' }]}>
          {`Grazing LOS (${Math.round(kt.overwatch_az_deg ?? 90)}° Az)`}
        </Text>
      </View>

      <View style={{ width: '100%', aspectRatio: W / H, maxHeight: 168 }}>
        <Svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid meet" width="100%" height="100%">
          {/* Left Polar Rose */}
          <Circle cx={cxR} cy={cyR} r={maxR} fill="rgba(15,23,42,0.62)" stroke="rgba(255,255,255,0.30)" strokeWidth={1} />
          <Circle cx={cxR} cy={cyR} r={rTow} fill="none" stroke="rgba(56,189,248,0.68)" strokeDasharray="3,3" strokeWidth={1.2} />
          <Circle cx={cxR} cy={cyR} r={rJav} fill="none" stroke="rgba(34,197,94,0.88)" strokeDasharray="4,2" strokeWidth={1.4} />
          <Line x1={cxR - maxR} y1={cyR} x2={cxR + maxR} y2={cyR} stroke="rgba(255,255,255,0.18)" />
          <Line x1={cxR} y1={cyR - maxR} x2={cxR} y2={cyR + maxR} stroke="rgba(255,255,255,0.18)" />
          {rosePts ? <Polygon points={rosePts} fill="rgba(16,185,129,0.30)" stroke="#10b981" strokeWidth={1.8} /> : null}
          {(kt.controlled_targets || []).slice(0, 3).map((t, idx) => {
            const ar = (Number(t.bearing_deg || 90) * Math.PI) / 180.0;
            const rPx = Math.min(1.0, Number(t.dist_km || 2.5) / 4.0) * maxR;
            const tx = cxR + Math.sin(ar) * rPx;
            const ty = cyR - Math.cos(ar) * rPx;
            const col = t.los_clear ? '#38bdf8' : '#f59e0b';
            return (
              <React.Fragment key={`${t.label}-${idx}`}>
                <Line
                  x1={cxR}
                  y1={cyR}
                  x2={tx}
                  y2={ty}
                  stroke={col}
                  strokeWidth={1.7}
                  strokeDasharray={t.los_clear ? undefined : '3,2'}
                />
                <Circle cx={tx} cy={ty} r={3.0} fill={col} stroke="#0f172a" strokeWidth={1} />
              </React.Fragment>
            );
          })}
          <Circle cx={cxR} cy={cyR} r={4.0} fill="#a855f7" stroke="#fde047" strokeWidth={1.4} />
          <SvgText x={cxR} y={cyR - maxR - 4} textAnchor="middle" fontSize={11.5} fontWeight="800" fill="#e5dfd3">
            N
          </SvgText>
          <SvgText x={cxR + maxR + 7} y={cyR + 4} textAnchor="middle" fontSize={11.5} fontWeight="800" fill="#e5dfd3">
            E
          </SvgText>
          <SvgText x={cxR} y={cyR + maxR + 12} textAnchor="middle" fontSize={11.5} fontWeight="800" fill="#e5dfd3">
            S
          </SvgText>
          <SvgText x={cxR - maxR - 7} y={cyR + 4} textAnchor="middle" fontSize={11.5} fontWeight="800" fill="#e5dfd3">
            W
          </SvgText>

          {/* Right Grazing-LOS & Dead-Space Profile */}
          <Rect x={pX} y={pY} width={pW} height={pH} rx={6} fill="rgba(255,255,255,0.06)" stroke="rgba(255,255,255,0.24)" />
          <Polygon points={fillStr} fill="rgba(180,152,112,0.40)" />
          <Line
            x1={pX}
            y1={yOf(tr[0][1])}
            x2={pX + pW}
            y2={yOf(tr[tr.length - 1][1])}
            stroke="rgba(56,189,248,0.58)"
            strokeDasharray="4,3"
            strokeWidth={1.3}
          />
          {tr.slice(0, -1).map((a, i) => {
            const b = tr[i + 1];
            const clear = Boolean(a[2] && b[2]);
            return (
              <Line
                key={i}
                x1={xOf(a[0])}
                y1={yOf(a[1])}
                x2={xOf(b[0])}
                y2={yOf(b[1])}
                stroke={clear ? '#10b981' : '#ef4444'}
                strokeWidth={2.7}
              />
            );
          })}
          <Line x1={xJav} y1={pY} x2={xJav} y2={pY + pH} stroke="#22c55e" strokeDasharray="3,3" strokeWidth={1.3} />
          <Line x1={xTow} y1={pY} x2={xTow} y2={pY + pH} stroke="#38bdf8" strokeDasharray="3,3" strokeWidth={1.3} />
          <SvgText x={pX - 4} y={pY + 11} textAnchor="end" fontSize={11.5} fontWeight="700" fill="#e5dfd3">
            {`${Math.round(maxE)}m`}
          </SvgText>
          <SvgText x={pX - 4} y={pY + pH - 1} textAnchor="end" fontSize={11.5} fontWeight="700" fill="#e5dfd3">
            {`${Math.round(minE)}m`}
          </SvgText>
          <SvgText x={pX + 2} y={H - 3} fontSize={11.5} fontWeight="700" fill="#d4cdc0">
            0km
          </SvgText>
          <SvgText x={xJav - 3} y={H - 3} textAnchor="end" fontSize={11.5} fontWeight="800" fill="#86efac">
            2.5k
          </SvgText>
          <SvgText x={pX + pW} y={H - 3} textAnchor="end" fontSize={11.5} fontWeight="800" fill="#7dd3fc">
            3.8k
          </SvgText>
        </Svg>
      </View>

      <View style={styles.chartMetaRow}>
        <Text style={[styles.chartMetaBold, { color: '#86efac' }]}>
          {`Jav ${kt.vis_2500m_pct ?? 60}% · TOW ${kt.vis_3750m_pct ?? 55}%`}
        </Text>
        <Text style={styles.chartMetaBold}>
          <Text style={{ color: '#34d399' }}>■ Clear LOS</Text>
          {'  '}
          <Text style={{ color: '#f87171' }}>■ Dead Space</Text>
        </Text>
      </View>
    </View>
  );
}

/**
 * 100% Native Crisp Flex 5-Factor ATP 2-01.3 / FM 3-90 Key vs. Decisive Terrain Rubric & 3-COA Matrix
 * Zero SVG shrink, zero dead letterbox gaps, 12.5–13pt Retina typography!
 */
export function NativeKeyTerrainRubricSvg({ kt }: { kt: KeyTerrainRecord }) {
  const sb = kt.subscores || {
    corridor_lock_25: 18,
    lidar_obs_fires_25: 16,
    isv_asymmetric_20: 14,
    c2_ew_sustainment_15: 10,
    multi_coa_15: 10,
  };
  const tot = (kt.score_100 ?? 68).toFixed(1);
  const tier = kt.tier || (kt.decisive ? 'DECISIVE' : 'KEY');
  const tierCol = tier === 'DECISIVE' ? '#facc15' : tier === 'KEY' ? '#38bdf8' : '#cbd5e1';

  const rows: [string, number, number, string][] = [
    ['1. Corridor Lock & Bypass Denial', sb.corridor_lock_25, 25, '#c084fc'],
    ['2. LiDAR Prominence & ATGM LOS', sb.lidar_obs_fires_25, 25, '#10b981'],
    ['3. 81st ISV >18° Crag / Urban', sb.isv_asymmetric_20, 20, '#38bdf8'],
    ['4. C2 / EW / Aviation Leverage', sb.c2_ew_sustainment_15, 15, '#f59e0b'],
    ['5. Multi-COA Centrality', sb.multi_coa_15, 15, '#fb7185'],
  ];

  const ct = kt.coa_tiers || { ECOA1: 'KEY', ECOA2: 'SUPPORTING', ECOA3: 'KEY' };
  const coaList: [string, string][] = [
    ['COA 1 Central', ct.ECOA1],
    ['COA 2 Whale', ct.ECOA2],
    ['COA 3 Granite', ct.ECOA3],
  ];

  return (
    <View style={styles.rubricWrap}>
      <View style={styles.rubricHdrRow}>
        <Text style={styles.rubricHdrLeft} numberOfLines={1}>
          OAKOC RUBRIC
        </Text>
        <Text style={[styles.rubricHdrRight, { color: tierCol }]} numberOfLines={1}>
          {`${tier} · ${tot}/100`}
        </Text>
      </View>

      <View style={{ gap: 7 }}>
        {rows.map(([lbl, val, cap, col]) => {
          const pct = Math.max(0.03, Math.min(1, val / cap));
          return (
            <View key={lbl} style={{ gap: 3 }}>
              <View style={styles.rubricRowTop}>
                <Text style={styles.rubricRowLbl} numberOfLines={1}>
                  {lbl}
                </Text>
                <Text style={styles.rubricRowVal}>{`${val.toFixed(1)}/${cap}`}</Text>
              </View>
              <View style={styles.rubricTrack}>
                <View style={[styles.rubricFill, { width: `${Math.round(pct * 100)}%`, backgroundColor: col }]} />
              </View>
            </View>
          );
        })}
      </View>

      <View style={styles.rubricCoaRow}>
        {coaList.map(([lbl, val]) => {
          const isDec = val === 'DECISIVE';
          const isKey = val === 'KEY';
          return (
            <View
              key={lbl}
              style={[
                styles.rubricCoaPill,
                {
                  backgroundColor: isDec
                    ? 'rgba(113, 63, 18, 0.88)'
                    : isKey
                      ? 'rgba(12, 74, 110, 0.82)'
                      : 'rgba(30, 41, 59, 0.76)',
                  borderColor: isDec ? '#facc15' : isKey ? '#38bdf8' : '#64748b',
                },
              ]}>
              <Text style={styles.rubricCoaName} numberOfLines={1}>
                {lbl}
              </Text>
              <Text
                style={[
                  styles.rubricCoaTier,
                  { color: isDec ? '#fef08a' : isKey ? '#bae6fd' : '#e2e8f0' },
                ]}
                numberOfLines={1}>
                {val}
              </Text>
            </View>
          );
        })}
      </View>
    </View>
  );
}

/**
 * 100% Native Crisp Flex 81st MBCT (ISV) vs. OPFOR Weapon Standoff Matchup Bars
 */
export function NativeStandoffMatchupSvg({ vehicle }: { vehicle: VehicleRecord }) {
  const threatM = Math.max(
    Number(vehicle.atgm_range_m || 0),
    Number(vehicle.df_eff_range_m || 0),
    Number(vehicle.if_max_range_m || 0),
    Number(vehicle.ada_range_m || 0),
    Number(vehicle.ew_range_m || 0),
    Number(vehicle.sensor_range_m || 0),
    400
  );
  const isDeep = threatM > 6500;
  const maxScaleM = isDeep ? Math.max(threatM, 26000) : 6000;
  const rows = isDeep
    ? [
        { lbl: `${vehicle.short_name} (Threat)`, m: threatM, col: '#ef4444' },
        { lbl: '81st DS M777A2 155mm', m: 24700, col: '#0284c7' },
        { lbl: '81st BN M120 120mm', m: 7200, col: '#38bdf8' },
        { lbl: '81st TOW-2B / Javelin', m: 4200, col: '#22c55e' },
      ]
    : [
        {
          lbl: `${vehicle.short_name} (${vehicle.faction === 'BLUE' ? '81st' : 'Threat'})`,
          m: threatM,
          col: vehicle.faction === 'BLUE' ? '#0284c7' : '#ef4444',
        },
        { lbl: '81st BGM-71 TOW-2B', m: 4200, col: '#38bdf8' },
        { lbl: '81st FGM-148F Javelin', m: 2500, col: '#22c55e' },
        { lbl: '81st M3E1 Gustaf / HMG', m: 1500, col: '#f59e0b' },
      ];

  return (
    <View style={{ gap: 8 }}>
      {rows.map((r) => {
        const pct = Math.max(0.04, Math.min(1, r.m / maxScaleM));
        const kmTxt = r.m >= 1000 ? `${(r.m / 1000).toFixed(1)} km` : `${Math.round(r.m)} m`;
        return (
          <View key={r.lbl} style={{ gap: 3.5 }}>
            <View style={styles.rubricRowTop}>
              <Text style={styles.rubricRowLbl} numberOfLines={1}>
                {r.lbl}
              </Text>
              <Text style={[styles.rubricRowVal, { color: r.col === '#ef4444' ? '#fca5a5' : '#ffffff' }]}>
                {kmTxt}
              </Text>
            </View>
            <View style={[styles.rubricTrack, { height: 8 }]}>
              <View style={[styles.rubricFill, { width: `${Math.round(pct * 100)}%`, backgroundColor: r.col }]} />
            </View>
          </View>
        );
      })}
    </View>
  );
}

const DOCTEMP_ZONE_TONE_PALETTE: Record<
  DoctempZoneTone,
  {
    bg: string;
    border: string;
    accent: string;
    pillBg: string;
    badgeBg: string;
  }
> = {
  purple: {
    bg: 'rgba(168, 85, 247, 0.17)',
    border: '#a855f7',
    accent: '#e9d5ff',
    pillBg: 'rgba(88, 28, 135, 0.78)',
    badgeBg: '#9333ea',
  },
  amber: {
    bg: 'rgba(245, 158, 11, 0.17)',
    border: '#f59e0b',
    accent: '#fde68a',
    pillBg: 'rgba(120, 53, 15, 0.80)',
    badgeBg: '#d97706',
  },
  crimson: {
    bg: 'rgba(239, 68, 68, 0.19)',
    border: '#ef4444',
    accent: '#fecaca',
    pillBg: 'rgba(127, 29, 29, 0.82)',
    badgeBg: '#dc2626',
  },
  orange: {
    bg: 'rgba(249, 115, 22, 0.18)',
    border: '#f97316',
    accent: '#fed7aa',
    pillBg: 'rgba(124, 45, 18, 0.82)',
    badgeBg: '#ea580c',
  },
  cyan: {
    bg: 'rgba(56, 189, 248, 0.17)',
    border: '#38bdf8',
    accent: '#bae6fd',
    pillBg: 'rgba(12, 74, 110, 0.80)',
    badgeBg: '#0284c7',
  },
};

/**
 * 100% Native Crisp Flex Doctrinal Zone Schematic:
 * - DONOVIA (!doctemp.zones?.length): exact 3-box TC 7-100.2 layout (DISRUPTION / MAIN BATTLE / SUPPORT)
 * - OLVANA (doctemp.zones?.length): 5-Segment ATP 7-100.3 Five-Space / Operational-System Functional-Group Ladder
 */
export function NativeDoctempZoneSvg({ doctemp }: { doctemp: DoctempRecord }) {
  const zones = doctemp.zones;
  const front = `${doctemp.total_frontage_min_km}–${doctemp.total_frontage_max_km} km`;

  if (zones && zones.length > 0) {
    const isDef = doctemp.category === 'DEFENSE';
    const maxWeight = Math.max(1.0, ...zones.map((z) => Number(z.weight || 1)));
    return (
      <View style={{ gap: 7 }}>
        <View style={styles.dtLadderMetaRow}>
          <Text style={styles.dtLadderMetaLeft}>
            {isDef ? 'FWD CONTACT → REAR DEPTH' : 'H-60 PARALYSIS → EXPLOIT'}
          </Text>
          <Text style={styles.dtLadderMetaRight}>
            {`Front ${front}`}
          </Text>
        </View>

        <View style={{ gap: 6 }}>
          {zones.map((z, idx) => {
            const pal = DOCTEMP_ZONE_TONE_PALETTE[z.tone] || DOCTEMP_ZONE_TONE_PALETTE.cyan;
            const weightPct = Math.max(32, Math.min(100, Math.round(((z.weight || 1) / maxWeight) * 100)));
            return (
              <View
                key={`${z.id}-${idx}`}
                style={[
                  styles.dtLadderBand,
                  {
                    backgroundColor: pal.bg,
                    borderColor: pal.border,
                    borderLeftColor: pal.border,
                  },
                ]}>
                <View style={styles.dtLadderTopRow}>
                  <View style={styles.dtLadderTitleWrap}>
                    <View style={[styles.dtStepBadge, { backgroundColor: pal.badgeBg }]}>
                      <Text style={styles.dtStepBadgeTxt}>{`${idx + 1}`}</Text>
                    </View>
                    <Text style={[styles.dtLadderTitle, { color: pal.accent }]}>
                      {z.title || z.shortTitle}
                    </Text>
                  </View>
                  <View
                    style={[
                      styles.dtSpanPill,
                      { backgroundColor: pal.pillBg, borderColor: pal.border },
                    ]}>
                    <Text style={styles.dtSpanPillTxt}>
                      {z.spanLabel}
                    </Text>
                  </View>
                </View>

                <Text style={styles.dtLadderSubTxt}>
                  <Text style={styles.dtLadderGroupBold}>{z.groupLabel}</Text>
                  {` · ${z.systemsLabel}`}
                </Text>

                <View style={styles.dtWeightTrack}>
                  <View
                    style={[
                      styles.dtWeightFill,
                      { width: `${weightPct}%`, backgroundColor: pal.border },
                    ]}
                  />
                </View>
              </View>
            );
          })}
        </View>

        <Text style={styles.dtEnvelopeTxt}>
          {`← BLUE APPROACH · DEPTH: ${doctemp.total_depth_min_km}–${doctemp.total_depth_max_km} KM (${doctemp.echelon_id} · ATP 7-100.3) →`}
        </Text>
      </View>
    );
  }

  const isSec = doctemp.category === 'SECURITY';
  const isOff = doctemp.category === 'OFFENSE';
  return (
    <View style={{ gap: 7 }}>
      <View style={{ flexDirection: 'row', gap: 6 }}>
        <View
          style={[
            styles.dtZoneBox,
            { flex: 0.96, backgroundColor: 'rgba(168, 85, 247, 0.18)', borderColor: '#a855f7' },
          ]}>
          <Text style={[styles.dtZoneTitle, { color: '#e9d5ff' }]} numberOfLines={1}>
            {isOff ? 'RECON / FSE' : 'DISRUPTION'}
          </Text>
          <Text style={styles.dtZoneSub}>{`DTG +${doctemp.btg_recon_to_dtg_recon_max_km || 10}km`}</Text>
          <Text style={styles.dtZoneSub}>{`BTG +${doctemp.feba_to_btg_recon_max_km || 5}km`}</Text>
        </View>

        <View
          style={[
            styles.dtZoneBox,
            { flex: 1.34, backgroundColor: 'rgba(239, 68, 68, 0.18)', borderColor: '#ef4444' },
          ]}>
          <Text style={[styles.dtZoneTitle, { color: '#fecaca' }]} numberOfLines={1}>
            {isSec ? 'GUARD & HANDOVER' : isOff ? 'FIX / ASSAULT' : 'MAIN BATTLE'}
          </Text>
          <Text style={styles.dtZoneSub}>{`Front: ${front}`}</Text>
          <Text style={[styles.dtZoneSub, { color: '#fde047', fontWeight: '800' }]}>50m Bait + ATR</Text>
        </View>

        <View
          style={[
            styles.dtZoneBox,
            { flex: 0.96, backgroundColor: 'rgba(56, 189, 248, 0.18)', borderColor: '#38bdf8' },
          ]}>
          <Text style={[styles.dtZoneTitle, { color: '#bae6fd' }]} numberOfLines={1}>
            SUPPORT
          </Text>
          <Text style={styles.dtZoneSub}>214 CAR & PAA</Text>
          <Text style={styles.dtZoneSub}>SA-17 / Leer-3</Text>
        </View>
      </View>

      <Text style={styles.dtEnvelopeTxt}>
        {`← BLUE APPROACH · DEPTH: ${doctemp.total_depth_min_km}–${doctemp.total_depth_max_km} KM (${doctemp.echelon_id}) →`}
      </Text>
    </View>
  );
}

export interface NaiRecommendedOp {
  idx: number;
  id: string;
  role: string;
  mgrs: string;
  wx: number;
  wy: number;
  elevM: number;
  slopeDeg: number;
  distKm: number;
  azDeg: number;
  triggerClear: boolean;
  clearPct: number;
  routeDistM: number;
  maxRouteSlopeDeg: number;
  maskedPct: number;
  hideMgrs: string;
  hideElevM: number;
  hideSlopeDeg: number;
  isvHide: boolean;
}

export interface Nai3dMetricsPayload {
  naiKey: string;
  code: string;
  spanKm?: number;
  clearPct: number;
  go18Pct: number;
  cragPct: number;
  opEyeH: number;
  opMgrs: string;
  opWx?: number;
  opWy?: number;
  opElevM: number;
  distKm: number;
  triggerClear: boolean;
  showRecOps?: boolean;
  activeRecOpIdx?: number;
  recOps?: NaiRecommendedOp[];
}

interface UnifiedNaiMeta {
  key: string;
  kind: 'QNAI' | 'PAA' | 'ENAI';
  code: string;
  title: string;
  sub: string;
  cx: number;
  cy: number;
  indicator: string;
  callHpt: string;
}

function buildUnifiedNaiLookup(): UnifiedNaiMeta[] {
  const actor = getThreatActor();
  const out: UnifiedNaiMeta[] = [];
  (S2_CATALOG.quadrantNais || []).forEach((n) => {
    const wKm = ((n.xmax - n.xmin) / 1000).toFixed(1);
    const hKm = ((n.ymax - n.ymin) / 1000).toFixed(1);
    out.push({
      key: `QNAI:${n.nai_code}`,
      kind: 'QNAI',
      code: n.nai_code,
      title: `${n.nai_code} — ${n.name}`,
      sub: `${n.mgrs_full} · ${wKm}×${hKm} km · ${n.pir_ref} · LTIOV ${n.ltiov}`,
      cx: n.cx,
      cy: n.cy,
      indicator: aliasTextForThreatActor(n.short_indicator, actor),
      callHpt: aliasTextForThreatActor(n.call_hpt, actor),
    });
  });
  (S2_CATALOG.redPaas || []).forEach((p: any) => {
    const xy = p.center_xy || p.xy || [p.x || 548600, p.y || 3920800];
    const code = String(p.code || p.id);
    const pb =
      actor === 'OLVANA'
        ? OLVANA_OPAA_PACK.wargameEngine?.dispersedPaaPlaybooks?.[p.id]
        : undefined;
    out.push({
      key: `PAA:${p.id}`,
      kind: 'PAA',
      code,
      title: pb ? pb.name : String(p.name || `${code} · Red Artillery PAA`),
      sub: pb
        ? `${p.mgrs || ''} · ${pb.primarySystem} · <${pb.scootDwellSec}s Scoot`
        : `${p.mgrs || ''} · ${aliasTextForThreatActor(p.systems || '2S19 / BM-21', actor)} · ${p.scoot_sec || 90}s Scoot`,
      cx: Number(xy[0]),
      cy: Number(xy[1]),
      indicator: pb
        ? `${pb.unit} · ${pb.systemMix} (${pb.dispersionSpacingM[0]}–${pb.dispersionSpacingM[1]}m 3-Plt Wadis)`
        : aliasTextForThreatActor(
            `${p.unit || '11th ACR FA'} · ${p.systems || '2S19M1'} → ${p.target_zone || 'Counter-fire HPT'}`,
            actor,
          ),
      callHpt: pb
        ? `${pb.scootNote} ${pb.cuasEscortNote}`
        : `Counter-battery Q-53 / sUAS confirmation → 155mm / HIMARS strike inside ${p.scoot_sec || 90}s scoot window.`,
    });
  });
  (S2_CATALOG.redEnais || []).forEach((e: any) => {
    const xy = e.center_xy || e.xy || [e.x || 535600, e.y || 3908200];
    const code = String(e.code || e.id);
    out.push({
      key: `ENAI:${e.id}`,
      kind: 'ENAI',
      code,
      title: String(e.name || code),
      sub: `${e.mgrs || ''} · ${aliasTextForThreatActor(e.sensor || 'BRM-3K / Orlan-10', actor)}`,
      cx: Number(xy[0]),
      cy: Number(xy[1]),
      indicator: aliasTextForThreatActor(
        String(e.trigger || 'Enemy observation trigger on Blue maneuver.'),
        actor,
      ),
      callHpt: 'Exploit crimson dead-space masking & >18° ISV crag shoulders to bypass Red GSR/FO sightlines.',
    });
  });
  return out;
}

/**
 * Interactive 60-FPS 3D Bare-Earth LiDAR NAI Collection & Sensor-to-Shooter Sand-Table Component.
 * Supports all 60 Blue Quadrant NAIs (101–512), 6 Red Artillery PAAs, and 10 Enemy Recon E-NAIs.
 */
export function Nai3dSandTableEmbed({
  naiKey,
  deckKeys,
  height = 258,
  defaultOrbitActive = false,
  inFullscreenModal = false,
  immersive = false,
  externalEyeReq,
  externalOpReq,
  onMetricsChange,
  onSelectNaiKey,
  onCloseParentModal,
}: {
  naiKey: string;
  deckKeys?: string[];
  height?: number;
  defaultOrbitActive?: boolean;
  inFullscreenModal?: boolean;
  immersive?: boolean;
  externalEyeReq?: { seq: number; eyeH: number } | null;
  externalOpReq?: { seq: number; opIdx?: number; showRecOps?: boolean } | null;
  onMetricsChange?: (m: Nai3dMetricsPayload) => void;
  onSelectNaiKey?: (nextKey: string) => void;
  onCloseParentModal?: () => void;
}) {
  const insets = useSafeAreaInsets();
  const actor = useThreatActor();
  const [uri, setUri] = useState<string | null>(_cachedEngineUri);
  const [orbitActive, setOrbitActive] = useState<boolean>(defaultOrbitActive || inFullscreenModal);
  const [expanded, setExpanded] = useState<boolean>(false);
  const [immersiveMax, setImmersiveMax] = useState<boolean>(false);
  const [modalNaiKey, setModalNaiKey] = useState<string>(naiKey);
  const [showBriefCard, setShowBriefCard] = useState<boolean>(false);
  const [modalMetrics, setModalMetrics] = useState<Nai3dMetricsPayload | null>(null);
  const [childEyeReq, setChildEyeReq] = useState<{ seq: number; eyeH: number } | null>(null);
  const [childOpReq, setChildOpReq] = useState<{ seq: number; opIdx?: number; showRecOps?: boolean } | null>(null);
  const webRef = useRef<NativeWebViewInstance>(null);
  const webIframeRef = useRef<any>(null);
  const initialNaiRef = useRef<string>(naiKey);
  const initialActorRef = useRef(actor);

  const sendChildCmd = useCallback((cmdObj: Record<string, unknown>) => {
    const cmd = JSON.stringify({ __fromExpoNative: true, ...cmdObj });
    if (Platform.OS === 'web') {
      try {
        webIframeRef.current?.contentWindow?.postMessage(cmd, '*');
      } catch (_) {}
    } else if (webRef.current) {
      webRef.current.injectJavaScript(`window.__expoNativeCmd && window.__expoNativeCmd(${cmd}); true;`);
    }
  }, []);

  const handleEngineMsg = useCallback(
    (raw: unknown) => {
      try {
        const data = typeof raw === 'string' ? JSON.parse(raw) : raw;
        if (!data || typeof data !== 'object') return;
        if ((data as any).type === 'DEPLOY_3D_OP_TO_MAP') {
          setImmersiveMax(false);
          setExpanded(false);
          if (onCloseParentModal) onCloseParentModal();
          dispatchMapCommand({
            type: 'DROP_OP',
            x: Number((data as any).x),
            y: Number((data as any).y),
            label: String((data as any).label || '81st NAI OP'),
            zoom: 11.5,
          });
          router.navigate('/map');
        } else if ((data as any).type === 'NAI_3D_METRICS') {
          if (onMetricsChange) onMetricsChange(data as Nai3dMetricsPayload);
        } else if ((data as any).type === 'NAI3D_READY') {
          sendChildCmd({ type: 'SET_THREAT_ACTOR', actor });
          if (inFullscreenModal) {
            sendChildCmd({ type: 'SET_3D_IMMERSIVE', immersive });
          }
          if (externalEyeReq) {
            sendChildCmd({ type: 'SET_NAI_SENSOR_EYE', eyeH: externalEyeReq.eyeH });
          }
        }
      } catch (_) {}
    },
    [onCloseParentModal, onMetricsChange, actor, inFullscreenModal, immersive, externalEyeReq, sendChildCmd]
  );

  useEffect(() => {
    if (Platform.OS !== 'web' || typeof window === 'undefined') return;
    const onMsg = (ev: MessageEvent) => {
      if (webIframeRef.current && ev.source === webIframeRef.current.contentWindow) {
        handleEngineMsg(ev.data);
      }
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, [handleEngineMsg]);

  useEffect(() => {
    setModalNaiKey(naiKey);
  }, [naiKey]);

  useEffect(() => {
    let alive = true;
    resolveHeadlessEngineUri().then((u) => {
      if (alive) setUri(u);
    });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (!uri) return;
    sendChildCmd({ type: 'SET_THREAT_ACTOR', actor });
  }, [actor, uri, sendChildCmd]);

  useEffect(() => {
    if (!uri) return;
    sendChildCmd({ type: 'RENDER_NAI_3D', naiKey, compact: !inFullscreenModal });
  }, [naiKey, inFullscreenModal, uri, sendChildCmd]);

  useEffect(() => {
    if (!uri || !inFullscreenModal) return;
    sendChildCmd({ type: 'SET_3D_IMMERSIVE', immersive });
  }, [immersive, inFullscreenModal, uri, sendChildCmd]);

  useEffect(() => {
    if (!uri || !externalEyeReq) return;
    sendChildCmd({ type: 'SET_NAI_SENSOR_EYE', eyeH: externalEyeReq.eyeH });
  }, [externalEyeReq, uri, sendChildCmd]);

  useEffect(() => {
    if (!uri || !externalOpReq) return;
    if (externalOpReq.opIdx !== undefined) {
      sendChildCmd({ type: 'SELECT_NAI_REC_OP', opIdx: externalOpReq.opIdx });
    } else if (externalOpReq.showRecOps !== undefined) {
      sendChildCmd({ type: 'SET_NAI_REC_OPS_VIS', show: externalOpReq.showRecOps });
    }
  }, [externalOpReq, uri, sendChildCmd]);

  if (!uri) {
    return (
      <View style={[styles.loaderBox, { height }]}>
        <ActivityIndicator color="#38bdf8" />
        <Text style={styles.loaderTxt}>Loading 3D Bare-Earth LiDAR NAI Sand-Table…</Text>
      </View>
    );
  }

  const naiQuery = `mode=nai3d&nai=${encodeURIComponent(initialNaiRef.current)}&compact=${inFullscreenModal ? '0' : '1'}&actor=${encodeURIComponent(initialActorRef.current)}`;
  const fullUrl =
    Platform.OS === 'web'
      ? resolveWebEngineIframeSrc(uri, naiQuery)
      : `${uri}${uri.includes('?') ? '&' : '?'}${naiQuery}`;
  const allNais = buildUnifiedNaiLookup();
  const activeDeck =
    deckKeys && deckKeys.length
      ? deckKeys.map((k) => allNais.find((x) => x.key === k)).filter((x): x is UnifiedNaiMeta => Boolean(x))
      : allNais;
  const listForModal = activeDeck.length ? activeDeck : allNais;
  const modalIdx = Math.max(0, listForModal.findIndex((x) => x.key === modalNaiKey));
  const modalNai = listForModal[modalIdx] || allNais[0];

  const closeExpandedModal = () => {
    setImmersiveMax(false);
    setExpanded(false);
    if (onSelectNaiKey && modalNai && modalNai.key !== naiKey) {
      onSelectNaiKey(modalNai.key);
    }
  };

  const stepModalNai = (delta: number) => {
    const next = listForModal[(modalIdx + delta + listForModal.length) % listForModal.length];
    if (next) {
      setModalNaiKey(next.key);
      if (onSelectNaiKey) onSelectNaiKey(next.key);
    }
  };

  const curEye = modalMetrics?.opEyeH ?? 1.8;

  const fullscreenModal = !inFullscreenModal && modalNai ? (
    <Modal
      visible={expanded}
      animationType="slide"
      presentationStyle="fullScreen"
      supportedOrientations={['portrait', 'landscape', 'landscape-left', 'landscape-right']}
      onRequestClose={closeExpandedModal}>
      {expanded ? (
        <View
          style={[
            styles.fsRoot,
            immersiveMax && { paddingHorizontal: 0, gap: 3 },
            {
              paddingTop: immersiveMax ? Math.max(6, insets.top + 2) : Math.max(10, insets.top + 4),
              paddingBottom: immersiveMax ? Math.max(6, insets.bottom) : Math.max(12, insets.bottom + 4),
            },
          ]}>
          {immersiveMax ? (
            <View style={styles.fsMaxFloatingBar}>
              <Text style={[styles.fsMaxFloatingTitle, { color: '#7dd3fc' }]} numberOfLines={1}>
                {`${modalNai.code} · LOS ${modalMetrics?.clearPct ?? '--'}% (${curEye >= 20 ? '60m UAS' : `${curEye}m OP`})`}
              </Text>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                <TouchableOpacity
                  activeOpacity={0.75}
                  onPress={() => {
                    const nextH = curEye < 2.2 ? 3.2 : curEye < 15 ? 60 : 1.8;
                    setChildEyeReq((p) => ({ seq: (p?.seq || 0) + 1, eyeH: nextH }));
                  }}
                  style={styles.fsMaxToggleBtn}>
                  <Text style={styles.fsMaxToggleTxt}>{curEye >= 20 ? '60m UAS' : `${curEye}m OP`}</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  activeOpacity={0.75}
                  onPress={() => setImmersiveMax(false)}
                  style={styles.fsMaxToggleBtnOn}>
                  <Text style={styles.fsMaxToggleTxt}>⤡ HUD</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  activeOpacity={0.75}
                  onPress={closeExpandedModal}
                  hitSlop={{ top: 14, bottom: 14, left: 12, right: 14 }}
                  accessibilityRole="button"
                  accessibilityLabel="Close 3D NAI viewer"
                  style={styles.fsCloseBtnCompact}>
                  <Text style={styles.fsCloseTxt}>✕ Done</Text>
                </TouchableOpacity>
              </View>
            </View>
          ) : (
            <>
              <View style={styles.fsHeader}>
                <View style={{ flex: 1, gap: 1 }}>
                  <Text style={styles.fsKicker}>
                    {`FULL-SCREEN 3D NAI SAND-TABLE · ${modalIdx + 1} / ${listForModal.length}`}
                  </Text>
                  <Text style={styles.fsTitle} numberOfLines={1}>{modalNai.title}</Text>
                  <Text style={styles.fsSub} numberOfLines={1}>
                    {modalMetrics
                      ? `NAI Clear ${modalMetrics.clearPct}% · ≤18° GO ${modalMetrics.go18Pct}% · OP ${modalMetrics.opMgrs} (${modalMetrics.distKm}km ${modalMetrics.triggerClear ? 'SEEN' : 'MASKED'})`
                      : modalNai.sub}
                  </Text>
                </View>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                  <TouchableOpacity
                    activeOpacity={0.75}
                    onPress={() => {
                      setShowBriefCard(false);
                      setImmersiveMax(true);
                    }}
                    style={styles.fsMaxToggleBtn}>
                    <Text style={styles.fsMaxToggleTxt}>⤢ Max</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    activeOpacity={0.72}
                    onPress={closeExpandedModal}
                    hitSlop={{ top: 16, bottom: 16, left: 12, right: 16 }}
                    accessibilityRole="button"
                    accessibilityLabel="Close 3D NAI viewer"
                    style={styles.fsCloseBtn}>
                    <Text style={styles.fsCloseTxt}>✕ Done</Text>
                  </TouchableOpacity>
                </View>
              </View>

              <View style={styles.fsNavRow}>
                <Pressable onPress={() => stepModalNai(-1)} style={[styles.fsNavBtn, { flex: 0.72 }]}>
                  <Text style={styles.fsNavTxt} numberOfLines={1}>‹ Prev</Text>
                </Pressable>
                <Pressable
                  onPress={() => setShowBriefCard((v) => !v)}
                  style={[styles.fsNavBtn, showBriefCard && styles.fsActBtnOn]}>
                  <Text style={styles.fsNavTxt} numberOfLines={1}>Trigger Cue</Text>
                </Pressable>
                <Pressable
                  onPress={() => {
                    closeExpandedModal();
                    dispatchMapCommand({
                      type: 'FLY_WORLD',
                      x: modalNai.cx,
                      y: modalNai.cy,
                      zoom: 11.5,
                      enableNais: modalNai.kind === 'QNAI',
                      enableRedPaas: modalNai.kind !== 'QNAI',
                      enable3d: true,
                      camDistM: 5200,
                      pitchDeg: 38,
                      highlightNaiCode: modalNai.kind === 'QNAI' ? modalNai.code : undefined,
                    });
                    router.navigate('/map');
                  }}
                  style={[styles.fsNavBtn, { backgroundColor: 'rgba(3, 105, 161, 0.92)', borderColor: '#7dd3fc' }]}>
                  <Text style={styles.fsNavTxt} numberOfLines={1}>3D Map →</Text>
                </Pressable>
                <Pressable onPress={() => stepModalNai(1)} style={[styles.fsNavBtn, { flex: 0.72 }]}>
                  <Text style={styles.fsNavTxt} numberOfLines={1}>Next ›</Text>
                </Pressable>
              </View>
            </>
          )}

          <View style={styles.fsStage}>
            <Nai3dSandTableEmbed
              naiKey={modalNai.key}
              defaultOrbitActive
              inFullscreenModal
              immersive={immersiveMax}
              externalEyeReq={childEyeReq}
              externalOpReq={childOpReq}
              onMetricsChange={setModalMetrics}
              onCloseParentModal={closeExpandedModal}
            />
          </View>

          {!immersiveMax && Array.isArray(modalMetrics?.recOps) && modalMetrics!.recOps!.length > 0 ? (
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
              {modalMetrics!.recOps!.map((rop) => {
                const isAct = modalMetrics?.activeRecOpIdx === rop.idx;
                return (
                  <Pressable
                    key={rop.id}
                    onPress={() => setChildOpReq((p) => ({ seq: (p?.seq || 0) + 1, opIdx: rop.idx }))}
                    style={[
                      styles.fsNavBtn,
                      isAct && { backgroundColor: 'rgba(13, 148, 136, 0.92)', borderColor: '#5eead4' },
                    ]}>
                    <Text style={styles.fsNavTxt} numberOfLines={1}>
                      {`${rop.id} · ${rop.clearPct}%`}
                    </Text>
                  </Pressable>
                );
              })}
            </View>
          ) : null}

          {!immersiveMax && showBriefCard ? (
            <View style={styles.fsVigCard}>
              <Text style={[styles.fsVigTitle, { color: '#7dd3fc' }]} numberOfLines={2}>
                {`Trigger: ${modalNai.indicator}`}
              </Text>
              <Text style={styles.fsVigBody} numberOfLines={3}>
                {modalNai.callHpt}
              </Text>
              <View style={styles.fsVigFooterRow}>
                <Text style={styles.fsVigSensorTxt} numberOfLines={1}>
                  {modalNai.sub}
                </Text>
                <Pressable
                  onPress={() => {
                    closeExpandedModal();
                    dispatchMapCommand({
                      type: 'FLY_WORLD',
                      x: modalNai.cx,
                      y: modalNai.cy,
                      zoom: 11.5,
                      enableNais: modalNai.kind === 'QNAI',
                      enableRedPaas: modalNai.kind !== 'QNAI',
                      enable3d: true,
                      camDistM: 5200,
                      pitchDeg: 38,
                      highlightNaiCode: modalNai.kind === 'QNAI' ? modalNai.code : undefined,
                    });
                    router.navigate('/map');
                  }}
                  style={styles.fsVigJumpBtn}>
                  <Text style={styles.fsVigJumpTxt}>Open in 3D Live Map →</Text>
                </Pressable>
              </View>
            </View>
          ) : null}
        </View>
      ) : (
        <View style={{ flex: 1, backgroundColor: '#12100e' }} />
      )}
    </Modal>
  ) : null;

  const inlineFooterBar = !inFullscreenModal ? (
    <View style={styles.naiInlineFooter}>
      <Pressable
        onPress={() => setOrbitActive((v) => !v)}
        style={[styles.naiInlineBtn, orbitActive && styles.orbitToggleBtnActive]}>
        <Text style={styles.orbitToggleTxt} numberOfLines={1}>
          {orbitActive ? '✓ Lock Page Scroll' : '↻ Unlock 3D Orbit'}
        </Text>
      </Pressable>
      <Pressable onPress={() => setExpanded(true)} style={[styles.naiInlineBtn, styles.naiExpandBtn]}>
        <Text style={styles.orbitToggleTxt} numberOfLines={1}>⤢ Full-Screen 3D</Text>
      </Pressable>
      {fullscreenModal}
    </View>
  ) : null;

  const effectiveHeight = useSandTableStageHeight(height, 428);
  const viewportH = inFullscreenModal ? undefined : Math.max(220, effectiveHeight - 38);
  const stageStyle = inFullscreenModal ? [styles.embedWrap, { flex: 1 }] : [styles.embedWrap, { height: viewportH }];

  if (Platform.OS === 'web') {
    const IframeTag = 'iframe' as any;
    return (
      <View style={inFullscreenModal ? { flex: 1 } : { gap: 6 }}>
        <View style={stageStyle}>
          <IframeTag
            ref={webIframeRef}
            src={fullUrl}
            style={{
              position: 'absolute',
              top: 0,
              left: 0,
              width: '100%',
              height: '100%',
              border: 'none',
              backgroundColor: '#1a1714',
            }}
            title={`3D LiDAR NAI Sand-Table ${naiKey}`}
          />
          {!inFullscreenModal && !orbitActive ? <View style={styles.scrollShield} /> : null}
        </View>
        {inlineFooterBar}
      </View>
    );
  }

  const allowDir = uri.startsWith('file://') ? uri.replace(/\/[^/]+$/, '/') : undefined;
  const nativeUri = uri.startsWith('file://') ? uri : fullUrl;
  const initJs = `window.__ACTIVE_THREAT_ACTOR__ = ${JSON.stringify(actor)}; window.__EXPO_INIT_MODE = "nai3d"; window.__EXPO_INIT_NAI = ${JSON.stringify(naiKey)}; window.__EXPO_INIT_COMPACT = ${!inFullscreenModal}; true;`;
  const actorCmd = JSON.stringify({ __fromExpoNative: true, type: 'SET_THREAT_ACTOR', actor });
  const renderCmd = JSON.stringify({ __fromExpoNative: true, type: 'RENDER_NAI_3D', naiKey, compact: !inFullscreenModal });
  return (
    <View style={inFullscreenModal ? { flex: 1 } : { gap: 6 }}>
      <View style={stageStyle}>
        {!inFullscreenModal && expanded ? (
          <View style={{ flex: 1, backgroundColor: '#1a1714' }} />
        ) : (
          <NativeWebView
            ref={webRef}
            source={{ uri: nativeUri }}
            injectedJavaScriptBeforeContentLoaded={initJs}
            onLoadEnd={() => {
              webRef.current?.injectJavaScript(
                `window.__expoNativeCmd && (window.__expoNativeCmd(${actorCmd}), window.__expoNativeCmd(${renderCmd})); true;`
              );
            }}
            onContentProcessDidTerminate={() => webRef.current?.reload()}
            onRenderProcessGone={() => {
              webRef.current?.reload();
              return true;
            }}
            onMessage={(ev) => handleEngineMsg(ev.nativeEvent.data)}
            originWhitelist={['*']}
            allowingReadAccessToURL={allowDir}
            allowFileAccess
            allowFileAccessFromFileURLs
            allowUniversalAccessFromFileURLs
            javaScriptEnabled
            domStorageEnabled
            scrollEnabled={false}
            bounces={false}
            containerStyle={{ backgroundColor: '#1a1714' }}
            style={{ flex: 1, backgroundColor: '#1a1714' }}
          />
        )}
        {!inFullscreenModal && !orbitActive ? <View style={styles.scrollShield} /> : null}
      </View>
      {inlineFooterBar}
    </View>
  );
}

/**
 * 100% Native Vector Along-Route Bare-Earth Elevation & Slope Grade Profile (MSRs, ISV Trails & Northern Entry Doors)
 */
export function NativeRouteElevationProfileSvg({ route }: { route: any }) {
  const pts: [number, number, number][] = Array.isArray(route?.profile_pts) && route.profile_pts.length >= 4
    ? route.profile_pts
    : [
        [0, Number(route?.min_elev_m || 760), 4],
        [Number(route?.length_km || 4) * 0.5, Number(route?.max_elev_m || 980), Number(route?.slope_p90_deg || 14)],
        [Number(route?.length_km || 4), Number(route?.min_elev_m || 810), 6],
      ];

  const W = 312;
  const H = 94;
  const padL = 44;
  const padR = 6;
  const padT = 6;
  const padB = 6;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const maxKm = Math.max(0.2, pts[pts.length - 1][0] || Number(route?.length_km || 4));
  let minE = Infinity;
  let maxE = -Infinity;
  pts.forEach(([, z]) => {
    if (z < minE) minE = z;
    if (z > maxE) maxE = z;
  });
  const spanE = Math.max(30, maxE - minE);
  const xOf = (km: number) => padL + (Math.min(maxKm, Math.max(0, km)) / maxKm) * plotW;
  const yOf = (z: number) => padT + plotH - ((z - minE) / spanE) * plotH;

  const polyPts = pts.map(([km, z]) => `${xOf(km).toFixed(1)},${yOf(z).toFixed(1)}`).join(' ');
  const fillPts = `${padL},${padT + plotH} ${polyPts} ${padL + plotW},${padT + plotH}`;

  const isTrail = route?.route_class === 'MOUNTAIN_TRAIL';
  const isDoor = Boolean(route?.door_num !== undefined || route?.gate_xy);
  const baseCol = isDoor ? '#fb923c' : isTrail ? '#10b981' : '#38bdf8';

  const cruxKm = Number(route?.crux_km ?? maxKm * 0.5);
  const cruxE = Number(route?.crux_elev_m ?? maxE);
  const gainM = Number(route?.gain_m ?? Math.round(maxE - minE));
  const p90 = Number(route?.slope_p90_deg ?? route?.p90_slope_deg ?? 8);

  return (
    <View style={{ gap: 5 }}>
      <View style={styles.chartMetaRow}>
        <Text style={[styles.chartMetaBold, { color: '#e2e8f0' }]} numberOfLines={1}>
          {`${Math.round(pts[0][1])}→${Math.round(pts[pts.length - 1][1])}m (+${gainM}m)`}
        </Text>
        <Text style={[styles.chartMetaBold, { color: '#fde047' }]} numberOfLines={1}>
          {`Crux ${Math.round(cruxE)}m @ ${cruxKm.toFixed(1)}km`}
        </Text>
      </View>
      <View style={{ width: '100%', aspectRatio: W / H, maxHeight: 136 }}>
        <Svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid meet" width="100%" height="100%">
          <Rect
            x={padL}
            y={padT}
            width={plotW}
            height={plotH}
            rx={6}
            fill="rgba(255,255,255,0.06)"
            stroke="rgba(255,255,255,0.24)"
          />
          <Polygon points={fillPts} fill="rgba(180,152,112,0.42)" />
          {pts.slice(0, -1).map((a, idx) => {
            const b = pts[idx + 1];
            const slp = Math.max(a[2] || 0, b[2] || 0);
            const segCol = slp > 20 ? '#f43f5e' : slp > 12 ? '#fbbf24' : baseCol;
            return (
              <Line
                key={idx}
                x1={xOf(a[0])}
                y1={yOf(a[1])}
                x2={xOf(b[0])}
                y2={yOf(b[1])}
                stroke={segCol}
                strokeWidth={2.6}
                strokeLinecap="round"
              />
            );
          })}
          <Line
            x1={xOf(cruxKm)}
            y1={padT}
            x2={xOf(cruxKm)}
            y2={padT + plotH}
            stroke="#fde047"
            strokeDasharray="4,3"
            strokeWidth={1.5}
          />
          <Circle
            cx={xOf(cruxKm)}
            cy={Math.min(padT + plotH - 4, Math.max(padT + 4, yOf(cruxE)))}
            r={4.4}
            fill="#fde047"
            stroke="#0f172a"
            strokeWidth={1.5}
          />
          <SvgText x={padL - 5} y={padT + 11} textAnchor="end" fontSize={12} fontWeight="700" fill="#e5dfd3">
            {`${Math.round(maxE)}m`}
          </SvgText>
          <SvgText x={padL - 5} y={padT + plotH - 1} textAnchor="end" fontSize={12} fontWeight="700" fill="#e5dfd3">
            {`${Math.round(minE)}m`}
          </SvgText>
        </Svg>
      </View>
      <View style={styles.chartMetaRow}>
        <Text style={styles.chartAxisTxt}>0.0 km</Text>
        <Text style={[styles.chartMetaBold, { color: '#ffffff' }]} numberOfLines={1}>
          {`p90 ${p90}° · ≤12° / 12–20° / >20°`}
        </Text>
        <Text style={styles.chartAxisTxt}>{`${maxKm.toFixed(1)} km`}</Text>
      </View>
    </View>
  );
}

interface UnifiedRouteBowlMeta {
  key: string;
  kind: 'MSR' | 'DOOR' | 'BOWL';
  kicker: string;
  title: string;
  sub: string;
  cx: number;
  cy: number;
  zoom2d: number;
  camDist3d: number;
  raw: any;
}

function buildUnifiedRouteBowlLookup(): UnifiedRouteBowlMeta[] {
  const out: UnifiedRouteBowlMeta[] = [];
  (S2_CATALOG.msrs || []).forEach((m: any) => {
    const isTrail = m.route_class === 'MOUNTAIN_TRAIL';
    const cxy = m.crux_xy || m.mid_xy || [541000, 3900000];
    out.push({
      key: `MSR:${m.msr_id}`,
      kind: 'MSR',
      kicker: isTrail ? '81ST ISV / DISMOUNT TRAIL' : 'GRADED MSR / ASR',
      title: m.name,
      sub: `${m.crux_mgrs || ''} · ${m.length_km} km · ${m.min_elev_m ?? 750}–${m.max_elev_m ?? 1100}m · p90 ${m.slope_p90_deg}°`,
      cx: Number(cxy[0]),
      cy: Number(cxy[1]),
      zoom2d: isTrail ? 10.5 : 6.2,
      camDist3d: isTrail ? 4800 : 7800,
      raw: m,
    });
  });
  (S2_CATALOG.doors || []).forEach((d: any) => {
    const gxy = d.gate_xy || d.crux_xy || [545000, 3934000];
    out.push({
      key: `DOOR:${d.id}`,
      kind: 'DOOR',
      kicker: 'NORTHERN ENTRY DOOR',
      title: d.name,
      sub: `${d.gate_mgrs} · ${d.length_km} km · Max ≤${d.max_slope_deg}° (p90 ${d.p90_slope_deg}°)`,
      cx: Number(gxy[0]),
      cy: Number(gxy[1]),
      zoom2d: 5.8,
      camDist3d: 8200,
      raw: d,
    });
  });
  (S2_CATALOG.bowls || []).forEach((b: any) => {
    const xy = b.xy || b.center || [545000, 3926000];
    out.push({
      key: `BOWL:${b.id}`,
      kind: 'BOWL',
      kicker: 'RECONSOLIDATION BOWL',
      title: b.name,
      sub: `${b.mgrs} · ${b.width_label} · ${b.flat_pct}% Flat (${b.slope_med_deg}° med)`,
      cx: Math.max(519000, Math.min(576800, Number(xy[0]))),
      cy: Math.max(3892000, Math.min(3943000, Number(xy[1]))),
      zoom2d: 6.0,
      camDist3d: 7400,
      raw: b,
    });
  });
  return out;
}

/**
 * Interactive 60-FPS 3D Bare-Earth LiDAR Sand-Table for all 13 MSRs & ISV Trails,
 * 5 Northern Entry Doors, and Reconsolidation Bowls.
 */
export function RouteOrBowl3dSandTableEmbed({
  routeKey,
  deckKeys,
  height = 314,
  defaultOrbitActive = false,
  inFullscreenModal = false,
  immersive = false,
  onSelectRouteKey,
  onCloseParentModal,
}: {
  routeKey: string;
  deckKeys?: string[];
  height?: number;
  defaultOrbitActive?: boolean;
  inFullscreenModal?: boolean;
  immersive?: boolean;
  onSelectRouteKey?: (nextKey: string) => void;
  onCloseParentModal?: () => void;
}) {
  const insets = useSafeAreaInsets();
  const actor = useThreatActor();
  const [uri, setUri] = useState<string | null>(_cachedEngineUri);
  const [orbitActive, setOrbitActive] = useState<boolean>(defaultOrbitActive || inFullscreenModal);
  const [expanded, setExpanded] = useState<boolean>(false);
  const [immersiveMax, setImmersiveMax] = useState<boolean>(false);
  const [modalRouteKey, setModalRouteKey] = useState<string>(routeKey);
  const [showProfileCard, setShowProfileCard] = useState<boolean>(false);
  const webRef = useRef<NativeWebViewInstance>(null);
  const webIframeRef = useRef<any>(null);
  const initialRouteRef = useRef<string>(routeKey);
  const initialActorRef = useRef(actor);

  const sendChildCmd = useCallback((cmdObj: Record<string, unknown>) => {
    const cmd = JSON.stringify({ __fromExpoNative: true, ...cmdObj });
    if (Platform.OS === 'web') {
      try {
        webIframeRef.current?.contentWindow?.postMessage(cmd, '*');
      } catch (_) {}
    } else if (webRef.current) {
      webRef.current.injectJavaScript(`window.__expoNativeCmd && window.__expoNativeCmd(${cmd}); true;`);
    }
  }, []);

  const handleEngineMsg = useCallback(
    (raw: unknown) => {
      try {
        const data = typeof raw === 'string' ? JSON.parse(raw) : raw;
        if (!data || typeof data !== 'object') return;
        if ((data as any).type === 'DEPLOY_3D_OP_TO_MAP') {
          setImmersiveMax(false);
          setExpanded(false);
          if (onCloseParentModal) onCloseParentModal();
          dispatchMapCommand({
            type: 'DROP_OP',
            x: Number((data as any).x),
            y: Number((data as any).y),
            label: String((data as any).label || '81st Route OP'),
            zoom: 11.5,
          });
          router.navigate('/map');
        } else if ((data as any).type === 'ROUTE3D_READY') {
          sendChildCmd({ type: 'SET_THREAT_ACTOR', actor });
          if (inFullscreenModal) {
            sendChildCmd({ type: 'SET_3D_IMMERSIVE', immersive });
          }
        }
      } catch (_) {}
    },
    [onCloseParentModal, actor, inFullscreenModal, immersive, sendChildCmd]
  );

  useEffect(() => {
    if (Platform.OS !== 'web' || typeof window === 'undefined') return;
    const onMsg = (ev: MessageEvent) => {
      if (webIframeRef.current && ev.source === webIframeRef.current.contentWindow) {
        handleEngineMsg(ev.data);
      }
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, [handleEngineMsg]);

  useEffect(() => {
    setModalRouteKey(routeKey);
  }, [routeKey]);

  useEffect(() => {
    let alive = true;
    resolveHeadlessEngineUri().then((u) => {
      if (alive) setUri(u);
    });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (!uri) return;
    sendChildCmd({ type: 'SET_THREAT_ACTOR', actor });
  }, [actor, uri, sendChildCmd]);

  useEffect(() => {
    if (!uri) return;
    sendChildCmd({ type: 'RENDER_ROUTE_3D', routeKey });
  }, [routeKey, uri, sendChildCmd]);

  useEffect(() => {
    if (!uri || !inFullscreenModal) return;
    sendChildCmd({ type: 'SET_3D_IMMERSIVE', immersive });
  }, [immersive, inFullscreenModal, uri, sendChildCmd]);

  if (!uri) {
    return (
      <View style={[styles.loaderBox, { height }]}>
        <ActivityIndicator color="#10b981" />
        <Text style={styles.loaderTxt}>Loading 3D Bare-Earth LiDAR Route Sand-Table…</Text>
      </View>
    );
  }

  const routeQuery = `mode=route3d&route=${encodeURIComponent(initialRouteRef.current)}&actor=${encodeURIComponent(initialActorRef.current)}`;
  const fullUrl =
    Platform.OS === 'web'
      ? resolveWebEngineIframeSrc(uri, routeQuery)
      : `${uri}${uri.includes('?') ? '&' : '?'}${routeQuery}`;
  const allItems = buildUnifiedRouteBowlLookup();
  const activeDeck =
    deckKeys && deckKeys.length
      ? deckKeys.map((k) => allItems.find((x) => x.key === k)).filter((x): x is UnifiedRouteBowlMeta => Boolean(x))
      : allItems;
  const listForModal = activeDeck.length ? activeDeck : allItems;
  const modalIdx = Math.max(0, listForModal.findIndex((x) => x.key === modalRouteKey));
  const modalItem = listForModal[modalIdx] || allItems[0];

  const closeExpandedModal = () => {
    setImmersiveMax(false);
    setExpanded(false);
    if (onSelectRouteKey && modalItem && modalItem.key !== routeKey) {
      onSelectRouteKey(modalItem.key);
    }
  };

  const stepModalItem = (delta: number) => {
    const next = listForModal[(modalIdx + delta + listForModal.length) % listForModal.length];
    if (next) {
      setModalRouteKey(next.key);
      if (onSelectRouteKey) onSelectRouteKey(next.key);
    }
  };

  const fullscreenModal = !inFullscreenModal && modalItem ? (
    <Modal
      visible={expanded}
      animationType="slide"
      presentationStyle="fullScreen"
      supportedOrientations={['portrait', 'landscape', 'landscape-left', 'landscape-right']}
      onRequestClose={closeExpandedModal}>
      {expanded ? (
        <View
          style={[
            styles.fsRoot,
            immersiveMax && { paddingHorizontal: 0, gap: 3 },
            {
              paddingTop: immersiveMax ? Math.max(6, insets.top + 2) : Math.max(10, insets.top + 4),
              paddingBottom: immersiveMax ? Math.max(6, insets.bottom) : Math.max(12, insets.bottom + 4),
            },
          ]}>
          {immersiveMax ? (
            <View style={styles.fsMaxFloatingBar}>
              <Text style={[styles.fsMaxFloatingTitle, { color: '#6ee7b7' }]} numberOfLines={1}>
                {modalItem.title}
              </Text>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                <TouchableOpacity
                  activeOpacity={0.75}
                  onPress={() => setImmersiveMax(false)}
                  style={styles.fsMaxToggleBtnOn}>
                  <Text style={styles.fsMaxToggleTxt}>⤡ HUD</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  activeOpacity={0.75}
                  onPress={closeExpandedModal}
                  hitSlop={{ top: 14, bottom: 14, left: 12, right: 14 }}
                  accessibilityRole="button"
                  accessibilityLabel="Close 3D route viewer"
                  style={styles.fsCloseBtnCompact}>
                  <Text style={styles.fsCloseTxt}>✕ Done</Text>
                </TouchableOpacity>
              </View>
            </View>
          ) : (
            <>
              <View style={styles.fsHeader}>
                <View style={{ flex: 1, gap: 1 }}>
                  <Text style={styles.fsKicker}>
                    {`FULL-SCREEN 3D ${modalItem.kicker} · ${modalIdx + 1} / ${listForModal.length}`}
                  </Text>
                  <Text style={styles.fsTitle} numberOfLines={1}>{modalItem.title}</Text>
                  <Text style={styles.fsSub} numberOfLines={1}>{modalItem.sub}</Text>
                </View>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                  <TouchableOpacity
                    activeOpacity={0.75}
                    onPress={() => {
                      setShowProfileCard(false);
                      setImmersiveMax(true);
                    }}
                    style={styles.fsMaxToggleBtn}>
                    <Text style={styles.fsMaxToggleTxt}>⤢ Max</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    activeOpacity={0.72}
                    onPress={closeExpandedModal}
                    hitSlop={{ top: 16, bottom: 16, left: 12, right: 16 }}
                    accessibilityRole="button"
                    accessibilityLabel="Close 3D route viewer"
                    style={styles.fsCloseBtn}>
                    <Text style={styles.fsCloseTxt}>✕ Done</Text>
                  </TouchableOpacity>
                </View>
              </View>

              <View style={styles.fsNavRow}>
                <Pressable onPress={() => stepModalItem(-1)} style={[styles.fsNavBtn, { flex: 0.75 }]}>
                  <Text style={styles.fsNavTxt} numberOfLines={1}>‹ Prev</Text>
                </Pressable>
                <Pressable
                  onPress={() => setShowProfileCard(false)}
                  style={[styles.fsNavBtn, !showProfileCard && styles.fsNavBtnOn]}>
                  <Text style={styles.fsNavTxt} numberOfLines={1}>Full 3D</Text>
                </Pressable>
                {modalItem.kind !== 'BOWL' ? (
                  <Pressable
                    onPress={() => setShowProfileCard((v) => !v)}
                    style={[styles.fsNavBtn, showProfileCard && styles.fsNavBtnOn]}>
                    <Text style={styles.fsNavTxt} numberOfLines={1}>Grade</Text>
                  </Pressable>
                ) : null}
                <Pressable
                  onPress={() => {
                    closeExpandedModal();
                    dispatchMapCommand({
                      type: 'FLY_WORLD',
                      x: modalItem.cx,
                      y: modalItem.cy,
                      zoom: modalItem.zoom2d,
                      enableDoors: modalItem.kind !== 'MSR',
                      enable3d: true,
                      camDistM: modalItem.camDist3d,
                      pitchDeg: 38,
                      highlightRouteKey: modalItem.key,
                    });
                    router.navigate('/map');
                  }}
                  style={[styles.fsNavBtn, { backgroundColor: 'rgba(3, 105, 161, 0.92)', borderColor: '#7dd3fc' }]}>
                  <Text style={styles.fsNavTxt} numberOfLines={1}>3D Map →</Text>
                </Pressable>
                <Pressable onPress={() => stepModalItem(1)} style={[styles.fsNavBtn, { flex: 0.75 }]}>
                  <Text style={styles.fsNavTxt} numberOfLines={1}>Next ›</Text>
                </Pressable>
              </View>
            </>
          )}

          <View style={styles.fsStage}>
            <RouteOrBowl3dSandTableEmbed
              routeKey={modalItem.key}
              defaultOrbitActive
              inFullscreenModal
              immersive={immersiveMax}
              onCloseParentModal={closeExpandedModal}
            />
          </View>

          {!immersiveMax && showProfileCard && modalItem.kind !== 'BOWL' ? (
            <View style={styles.fsFooterCard}>
              <NativeRouteElevationProfileSvg route={modalItem.raw} />
            </View>
          ) : null}
        </View>
      ) : (
        <View style={{ flex: 1, backgroundColor: '#12100e' }} />
      )}
    </Modal>
  ) : null;

  const inlineFooterBar = !inFullscreenModal ? (
    <View style={styles.naiInlineFooter}>
      <Pressable
        onPress={() => setOrbitActive((v) => !v)}
        style={[styles.naiInlineBtn, orbitActive && styles.orbitToggleBtnActive]}>
        <Text style={styles.orbitToggleTxt} numberOfLines={1}>
          {orbitActive ? '✓ Lock Page Scroll' : '↻ Unlock 3D Orbit'}
        </Text>
      </Pressable>
      <Pressable onPress={() => setExpanded(true)} style={[styles.naiInlineBtn, styles.naiExpandBtn]}>
        <Text style={styles.orbitToggleTxt} numberOfLines={1}>⤢ Full-Screen 3D</Text>
      </Pressable>
      {fullscreenModal}
    </View>
  ) : null;

  const effectiveHeight = useSandTableStageHeight(height, 428);
  const viewportH = inFullscreenModal ? undefined : Math.max(220, effectiveHeight - 38);
  const stageStyle = inFullscreenModal ? [styles.embedWrap, { flex: 1 }] : [styles.embedWrap, { height: viewportH }];

  if (Platform.OS === 'web') {
    const IframeTag = 'iframe' as any;
    return (
      <View style={inFullscreenModal ? { flex: 1 } : { gap: 6 }}>
        <View style={stageStyle}>
          <IframeTag
            ref={webIframeRef}
            src={fullUrl}
            style={{
              position: 'absolute',
              top: 0,
              left: 0,
              width: '100%',
              height: '100%',
              border: 'none',
              backgroundColor: '#1a1714',
            }}
            title={`3D LiDAR Route Sand-Table ${routeKey}`}
          />
          {!inFullscreenModal && !orbitActive ? <View style={styles.scrollShield} /> : null}
        </View>
        {inlineFooterBar}
      </View>
    );
  }

  const allowDir = uri.startsWith('file://') ? uri.replace(/\/[^/]+$/, '/') : undefined;
  const nativeUri = uri.startsWith('file://') ? uri : fullUrl;
  const initJs = `window.__ACTIVE_THREAT_ACTOR__ = ${JSON.stringify(actor)}; window.__EXPO_INIT_MODE = "route3d"; window.__EXPO_INIT_ROUTE = ${JSON.stringify(routeKey)}; true;`;
  const actorCmd = JSON.stringify({ __fromExpoNative: true, type: 'SET_THREAT_ACTOR', actor });
  const renderCmd = JSON.stringify({ __fromExpoNative: true, type: 'RENDER_ROUTE_3D', routeKey });
  return (
    <View style={inFullscreenModal ? { flex: 1 } : { gap: 6 }}>
      <View style={stageStyle}>
        {!inFullscreenModal && expanded ? (
          <View style={{ flex: 1, backgroundColor: '#1a1714' }} />
        ) : (
          <NativeWebView
            ref={webRef}
            source={{ uri: nativeUri }}
            injectedJavaScriptBeforeContentLoaded={initJs}
            onLoadEnd={() => {
              webRef.current?.injectJavaScript(
                `window.__expoNativeCmd && (window.__expoNativeCmd(${actorCmd}), window.__expoNativeCmd(${renderCmd})); true;`
              );
            }}
            onContentProcessDidTerminate={() => webRef.current?.reload()}
            onRenderProcessGone={() => {
              webRef.current?.reload();
              return true;
            }}
            onMessage={(ev) => handleEngineMsg(ev.nativeEvent.data)}
            originWhitelist={['*']}
            allowingReadAccessToURL={allowDir}
            allowFileAccess
            allowFileAccessFromFileURLs
            allowUniversalAccessFromFileURLs
            javaScriptEnabled
            domStorageEnabled
            scrollEnabled={false}
            bounces={false}
            containerStyle={{ backgroundColor: '#1a1714' }}
            style={{ flex: 1, backgroundColor: '#1a1714' }}
          />
        )}
        {!inFullscreenModal && !orbitActive ? <View style={styles.scrollShield} /> : null}
      </View>
      {inlineFooterBar}
    </View>
  );
}

const styles = StyleSheet.create({
  embedWrap: {
    width: '100%',
    borderRadius: 12,
    overflow: 'hidden',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.24)',
    backgroundColor: '#1a1714',
    position: 'relative',
  },
  scrollShield: {
    position: 'absolute',
    top: 38,
    left: 0,
    right: 0,
    bottom: 0,
    backgroundColor: 'transparent',
  },
  orbitToggleBtn: {
    position: 'absolute',
    left: 8,
    bottom: 34,
    paddingHorizontal: 9,
    paddingVertical: 4.5,
    borderRadius: 999,
    backgroundColor: 'rgba(15, 23, 42, 0.88)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.36)',
  },
  expand3dBtn: {
    position: 'absolute',
    left: 84,
    bottom: 34,
    paddingHorizontal: 10,
    paddingVertical: 4.5,
    borderRadius: 999,
    backgroundColor: 'rgba(88, 28, 135, 0.94)',
    borderWidth: 1,
    borderColor: 'rgba(250, 204, 21, 0.85)',
  },
  actions3dBtn: {
    position: 'absolute',
    left: 168,
    bottom: 34,
    paddingHorizontal: 10,
    paddingVertical: 4.5,
    borderRadius: 999,
    backgroundColor: 'rgba(180, 83, 9, 0.95)',
    borderWidth: 1,
    borderColor: '#fde047',
  },
  orbitToggleBtnActive: {
    backgroundColor: 'rgba(234, 88, 12, 0.92)',
    borderColor: 'rgba(253, 186, 116, 0.9)',
  },
  orbitToggleTxt: {
    color: '#ffffff',
    fontSize: 12,
    fontWeight: '800',
  },
  chartMetaRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  chartMetaBold: {
    color: '#f1f5f9',
    fontSize: 12,
    fontWeight: '800',
  },
  chartAxisTxt: {
    color: '#ded8cb',
    fontSize: 11.8,
    fontWeight: '700',
  },
  rubricWrap: {
    gap: 9,
  },
  rubricHdrRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  rubricHdrLeft: {
    color: '#e2e8f0',
    fontSize: 11.8,
    fontWeight: '800',
    letterSpacing: 0.25,
    flex: 1,
  },
  rubricHdrRight: {
    fontSize: 13,
    fontWeight: '900',
  },
  rubricRowTop: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  rubricRowLbl: {
    color: '#f8fafc',
    fontSize: 12.8,
    fontWeight: '700',
    flex: 1,
  },
  rubricRowVal: {
    color: '#ffffff',
    fontSize: 12.8,
    fontWeight: '800',
    fontVariant: ['tabular-nums'],
  },
  rubricTrack: {
    width: '100%',
    height: 7.5,
    borderRadius: 4,
    backgroundColor: 'rgba(255, 255, 255, 0.11)',
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: 'rgba(255, 255, 255, 0.22)',
    overflow: 'hidden',
  },
  rubricFill: {
    height: '100%',
    borderRadius: 4,
  },
  rubricCoaRow: {
    flexDirection: 'row',
    alignItems: 'stretch',
    gap: 6,
    marginTop: 2,
  },
  rubricCoaPill: {
    flex: 1,
    paddingVertical: 6,
    paddingHorizontal: 5,
    borderRadius: 8,
    borderWidth: 1.2,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 1.5,
  },
  rubricCoaName: {
    color: '#e2e8f0',
    fontSize: 11.5,
    fontWeight: '700',
  },
  rubricCoaTier: {
    fontSize: 11.8,
    fontWeight: '900',
    letterSpacing: 0.2,
  },
  dtZoneBox: {
    paddingVertical: 8,
    paddingHorizontal: 7,
    borderRadius: 10,
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 3,
  },
  dtZoneTitle: {
    fontSize: 11.8,
    fontWeight: '900',
    letterSpacing: 0.2,
  },
  dtZoneSub: {
    color: '#f5f0e6',
    fontSize: 12,
    fontWeight: '700',
    textAlign: 'center',
  },
  dtEnvelopeTxt: {
    color: '#ffffff',
    fontSize: 12,
    fontWeight: '800',
    textAlign: 'center',
  },
  dtLadderMetaRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 6,
  },
  dtLadderMetaLeft: {
    color: '#e2e8f0',
    fontSize: 11.5,
    fontWeight: '800',
    letterSpacing: 0.15,
    flexShrink: 1,
  },
  dtLadderMetaRight: {
    color: '#fde68a',
    fontSize: 11.5,
    fontWeight: '800',
  },
  dtLadderBand: {
    paddingVertical: 7,
    paddingHorizontal: 7,
    borderRadius: 10,
    borderWidth: 1.3,
    borderLeftWidth: 4.5,
    gap: 3.5,
  },
  dtLadderTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 5,
  },
  dtLadderTitleWrap: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    minWidth: 0,
  },
  dtStepBadge: {
    width: 18,
    height: 18,
    borderRadius: 5,
    alignItems: 'center',
    justifyContent: 'center',
  },
  dtStepBadgeTxt: {
    color: '#ffffff',
    fontSize: 11.5,
    fontWeight: '900',
  },
  dtLadderTitle: {
    flex: 1,
    fontSize: 11.8,
    lineHeight: 15.5,
    fontWeight: '900',
    letterSpacing: 0.1,
  },
  dtSpanPill: {
    paddingHorizontal: 5.5,
    paddingVertical: 2,
    borderRadius: 6,
    borderWidth: 1,
    flexShrink: 0,
  },
  dtSpanPillTxt: {
    color: '#ffffff',
    fontSize: 11.2,
    fontWeight: '800',
  },
  dtLadderSubTxt: {
    color: '#f5f0e6',
    fontSize: 12,
    fontWeight: '700',
    lineHeight: 16.5,
  },
  dtLadderGroupBold: {
    color: '#ffffff',
    fontWeight: '800',
  },
  dtWeightTrack: {
    width: '100%',
    height: 4,
    borderRadius: 2,
    backgroundColor: 'rgba(255, 255, 255, 0.12)',
    overflow: 'hidden',
  },
  dtWeightFill: {
    height: '100%',
    borderRadius: 2,
  },
  fsRoot: {
    flex: 1,
    backgroundColor: '#12100e',
    paddingHorizontal: 10,
    gap: 6,
  },
  fsHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    paddingHorizontal: 11,
    paddingVertical: 8,
    borderRadius: 14,
    backgroundColor: 'rgba(26, 23, 20, 0.96)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.24)',
  },
  fsKicker: {
    color: '#7dd3fc',
    fontSize: 11.8,
    fontWeight: '800',
    letterSpacing: 0.35,
  },
  fsTitle: {
    color: '#ffffff',
    fontSize: 18,
    fontWeight: '900',
  },
  fsSub: {
    color: '#e2dcd0',
    fontSize: 12.5,
  },
  fsGrabberWrap: {
    alignItems: 'center',
    paddingVertical: 3,
  },
  fsGrabberPill: {
    width: 40,
    height: 4.5,
    borderRadius: 99,
    backgroundColor: 'rgba(255, 255, 255, 0.34)',
  },
  fsCloseBtn: {
    paddingHorizontal: 14,
    paddingVertical: 9,
    minHeight: 38,
    justifyContent: 'center',
    alignItems: 'center',
    zIndex: 40,
    borderRadius: 999,
    backgroundColor: '#ea580c',
    borderWidth: 1,
    borderColor: '#fdba74',
  },
  fsCloseTxt: {
    color: '#ffffff',
    fontSize: 12.5,
    fontWeight: '800',
  },
  fsNavRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  fsNavBtn: {
    flex: 1,
    paddingVertical: 7,
    paddingHorizontal: 6,
    borderRadius: 10,
    backgroundColor: 'rgba(30, 41, 59, 0.85)',
    borderWidth: 1,
    borderColor: 'rgba(148, 163, 184, 0.34)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  fsNavBtnOn: {
    backgroundColor: 'rgba(88, 28, 135, 0.92)',
    borderColor: '#facc15',
  },
  fsActBtnOn: {
    backgroundColor: 'rgba(180, 83, 9, 0.94)',
    borderColor: '#fde047',
  },
  fsMaxToggleBtn: {
    paddingHorizontal: 10,
    paddingVertical: 8,
    minHeight: 36,
    justifyContent: 'center',
    alignItems: 'center',
    borderRadius: 999,
    backgroundColor: 'rgba(30, 41, 59, 0.92)',
    borderWidth: 1,
    borderColor: 'rgba(148, 163, 184, 0.5)',
  },
  fsMaxToggleBtnOn: {
    paddingHorizontal: 10,
    paddingVertical: 6,
    minHeight: 31,
    justifyContent: 'center',
    alignItems: 'center',
    borderRadius: 999,
    backgroundColor: 'rgba(88, 28, 135, 0.92)',
    borderWidth: 1,
    borderColor: '#fde047',
  },
  fsMaxToggleTxt: {
    color: '#f8fafc',
    fontSize: 12.2,
    fontWeight: '800',
  },
  fsCloseBtnCompact: {
    paddingHorizontal: 11,
    paddingVertical: 6,
    minHeight: 31,
    justifyContent: 'center',
    alignItems: 'center',
    borderRadius: 999,
    backgroundColor: '#ea580c',
    borderWidth: 1,
    borderColor: '#fdba74',
  },
  fsMaxFloatingBar: {
    marginHorizontal: 8,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 12,
    backgroundColor: 'rgba(22, 20, 17, 0.94)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.26)',
  },
  fsMaxFloatingTitle: {
    flex: 1,
    color: '#fef08a',
    fontSize: 13,
    fontWeight: '900',
  },
  fsVigCard: {
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderRadius: 14,
    backgroundColor: 'rgba(20, 24, 34, 0.96)',
    borderWidth: 1,
    borderColor: 'rgba(250, 204, 21, 0.48)',
    gap: 5,
  },
  fsVigPillRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
  },
  fsVigPill: {
    flex: 1,
    paddingVertical: 5,
    paddingHorizontal: 6,
    borderRadius: 8,
    backgroundColor: 'rgba(30, 41, 59, 0.9)',
    borderWidth: 1,
    borderColor: 'rgba(148, 163, 184, 0.35)',
    alignItems: 'center',
  },
  fsVigPillOn: {
    backgroundColor: 'rgba(146, 64, 14, 0.96)',
    borderColor: '#fde047',
  },
  fsVigPillTxt: {
    color: '#e2e8f0',
    fontSize: 12,
    fontWeight: '800',
  },
  fsVigTitleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 6,
  },
  fsVigTitle: {
    color: '#fde047',
    fontSize: 13.2,
    fontWeight: '900',
    flex: 1,
  },
  fsVigChipRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 4,
  },
  fsVigActorChip: {
    paddingHorizontal: 6,
    paddingVertical: 2.5,
    borderRadius: 6,
    borderWidth: 1,
  },
  fsVigActorTxt: {
    color: '#ffffff',
    fontSize: 11.8,
    fontWeight: '800',
  },
  fsVigBody: {
    color: '#f1f5f9',
    fontSize: 12.8,
    lineHeight: 18,
  },
  fsVigFooterRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    marginTop: 1,
  },
  fsVigSensorTxt: {
    color: '#ded8cb',
    fontSize: 12,
    fontWeight: '700',
    flex: 1,
  },
  fsVigJumpBtn: {
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 999,
    backgroundColor: '#0284c7',
    borderWidth: 1,
    borderColor: '#bae6fd',
  },
  fsVigJumpTxt: {
    color: '#ffffff',
    fontSize: 12,
    fontWeight: '800',
  },
  fsNavTxt: {
    color: '#f8fafc',
    fontSize: 12.2,
    fontWeight: '800',
  },
  fsStage: {
    flex: 1,
    minHeight: 260,
  },
  fsFooterCard: {
    padding: 8,
    borderRadius: 14,
    backgroundColor: 'rgba(26, 23, 20, 0.95)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.2)',
  },
  loaderBox: {
    width: '100%',
    borderRadius: 12,
    backgroundColor: '#1a1714',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  loaderTxt: {
    color: '#e2dcd0',
    fontSize: 13,
    fontWeight: '600',
  },
  naiInlineFooter: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  naiInlineBtn: {
    flex: 1,
    paddingVertical: 7,
    paddingHorizontal: 6,
    borderRadius: 10,
    backgroundColor: 'rgba(15, 23, 42, 0.88)',
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.32)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  naiExpandBtn: {
    backgroundColor: 'rgba(88, 28, 135, 0.92)',
    borderColor: 'rgba(250, 204, 21, 0.85)',
  },
});
