import { Platform } from 'react-native';

export const S2NTC_IOA_FORMAT = '81ST_S2_NTC_IOA_PACK' as const;
export const S2NTC_IOA_BUILTIN_VERSION = '1.0.0-b21';
export const S2NTC_IDB_NAME = 's2ntc_ioa_v1';
export const S2NTC_IDB_STORE = 'packs';
export const S2NTC_IDB_ACTIVE_KEY = 'active';

export interface S2NtcIoaPackPayload {
  format: typeof S2NTC_IOA_FORMAT;
  version: string;
  generatedAt: string;
  passCount: number;
  opCount: number;
  ktCount: number;
  naiCount: number;
  catalog: Record<string, any>;
  olvanaPack?: Record<string, any> | null;
}

export interface S2IoaActiveMeta {
  source: 'builtin' | 'indexeddb';
  format: typeof S2NTC_IOA_FORMAT;
  version: string;
  generatedAt: string;
  importedAt: string | null;
  fileName: string | null;
  byteSize: number | null;
  passCount: number;
  opCount: number;
  ktCount: number;
  naiCount: number;
  olvanaPhotoCount: number;
}

export interface S2StorageEstimate {
  supported: boolean;
  usageBytes: number;
  quotaBytes: number;
  availableBytes: number;
  persisted: boolean | null;
}

export interface StoredIdbPackRecord {
  key: string;
  rawBytes: Uint8Array;
  fileName: string;
  importedAt: string;
  version: string;
  generatedAt: string;
  passCount: number;
  opCount: number;
  ktCount: number;
  naiCount: number;
  byteSize: number;
}

function isWebRuntime(): boolean {
  return Platform.OS === 'web' && typeof window !== 'undefined';
}

export function hasGzipMagic(bytes: Uint8Array): boolean {
  return bytes.length >= 2 && bytes[0] === 0x1f && bytes[1] === 0x8b;
}

async function readAllBytesFromStream(stream: ReadableStream<Uint8Array>): Promise<Uint8Array> {
  const reader = stream.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    if (value && value.byteLength > 0) {
      chunks.push(value);
      total += value.byteLength;
    }
  }
  const merged = new Uint8Array(total);
  let offset = 0;
  for (let i = 0; i < chunks.length; i++) {
    merged.set(chunks[i], offset);
    offset += chunks[i].byteLength;
  }
  return merged;
}

/**
 * Decompresses `.s2ntc` bytes using native C++ DecompressionStream('gzip') when gzip magic 0x1f 0x8b
 * is present, or decodes plain UTF-8 JSON directly. Uses zero fetch() calls so strict CSP
 * `connect-src 'none'` on air-gapped STIG'd GFE Edge laptops is 100% satisfied.
 */
export async function decodeS2NtcBytesToText(input: ArrayBuffer | Uint8Array): Promise<string> {
  const bytes = input instanceof Uint8Array ? input : new Uint8Array(input);
  if (bytes.byteLength === 0) {
    throw new Error('Empty .s2ntc file (0 bytes).');
  }
  if (hasGzipMagic(bytes)) {
    const Decomp = (globalThis as any).DecompressionStream;
    if (typeof Decomp !== 'function') {
      throw new Error('Browser DecompressionStream("gzip") is unavailable in this runtime.');
    }
    const blob = new Blob([bytes as unknown as BlobPart]);
    const decompressedStream = blob
      .stream()
      .pipeThrough(new Decomp('gzip')) as ReadableStream<Uint8Array>;
    const outBytes = await readAllBytesFromStream(decompressedStream);
    return new TextDecoder('utf-8').decode(outBytes);
  }
  return new TextDecoder('utf-8').decode(bytes);
}

/**
 * Compresses UTF-8 JSON text into a `.s2ntc` gzipped binary payload via native CompressionStream('gzip')
 * without any network / fetch() call. Falls back to UTF-8 bytes if CompressionStream is unavailable.
 */
export async function encodeTextToS2NtcGzipBytes(jsonText: string): Promise<Uint8Array> {
  const rawBytes = new TextEncoder().encode(jsonText);
  const Comp = (globalThis as any).CompressionStream;
  if (typeof Comp === 'function') {
    const blob = new Blob([rawBytes as unknown as BlobPart]);
    const compressedStream = blob
      .stream()
      .pipeThrough(new Comp('gzip')) as ReadableStream<Uint8Array>;
    return readAllBytesFromStream(compressedStream);
  }
  return rawBytes;
}

/**
 * Validates a parsed `.s2ntc` JSON object and normalizes it into S2NtcIoaPackPayload.
 */
export function validateAndNormalizeS2NtcPack(parsed: unknown): S2NtcIoaPackPayload {
  if (!parsed || typeof parsed !== 'object') {
    throw new Error('Invalid .s2ntc payload: expected a JSON object.');
  }
  const obj = parsed as Record<string, any>;

  // Support standard IOA envelope `{ format: "81ST_S2_NTC_IOA_PACK", catalog, olvanaPack }`
  // as well as direct catalog objects with `{ passes, keyTerrain, quadrantNais }`.
  let catalog: Record<string, any> | null = null;
  let olvanaPack: Record<string, any> | null = null;

  if (obj.format !== undefined && obj.format !== S2NTC_IOA_FORMAT) {
    throw new Error(`Unsupported IOA format "${String(obj.format)}" (expected ${S2NTC_IOA_FORMAT}).`);
  }

  if (obj.catalog && typeof obj.catalog === 'object') {
    catalog = obj.catalog as Record<string, any>;
    olvanaPack =
      (obj.olvanaPack && typeof obj.olvanaPack === 'object' ? obj.olvanaPack : null) ||
      (catalog.olvanaPack && typeof catalog.olvanaPack === 'object' ? catalog.olvanaPack : null);
  } else if (Array.isArray(obj.passes) && Array.isArray(obj.quadrantNais)) {
    catalog = obj;
    olvanaPack =
      obj.olvanaPack && typeof obj.olvanaPack === 'object'
        ? (obj.olvanaPack as Record<string, any>)
        : null;
  }

  if (!catalog) {
    throw new Error('Invalid .s2ntc schema: missing `catalog` object.');
  }
  if (!Array.isArray(catalog.passes) || catalog.passes.length === 0) {
    throw new Error('Invalid .s2ntc schema: `catalog.passes` must be a non-empty array.');
  }
  const firstPass = catalog.passes[0];
  if (!firstPass || typeof firstPass.id !== 'string' || typeof firstPass.name !== 'string') {
    throw new Error('Invalid .s2ntc schema: `catalog.passes[0]` is missing `id` or `name`.');
  }
  if (!Array.isArray(catalog.keyTerrain) || catalog.keyTerrain.length === 0) {
    throw new Error('Invalid .s2ntc schema: `catalog.keyTerrain` must be a non-empty array.');
  }
  if (!Array.isArray(catalog.quadrantNais) || catalog.quadrantNais.length === 0) {
    throw new Error('Invalid .s2ntc schema: `catalog.quadrantNais` must be a non-empty array.');
  }
  if (!Array.isArray(catalog.vehicles) || catalog.vehicles.length === 0) {
    throw new Error('Invalid .s2ntc schema: `catalog.vehicles` must be a non-empty array.');
  }

  const version =
    typeof obj.version === 'string' && obj.version.trim().length > 0
      ? obj.version.trim()
      : typeof catalog.meta?.version === 'string'
        ? catalog.meta.version
        : S2NTC_IOA_BUILTIN_VERSION;
  const generatedAt =
    typeof obj.generatedAt === 'string' && obj.generatedAt.trim().length > 0
      ? obj.generatedAt.trim()
      : new Date().toISOString();

  return {
    format: S2NTC_IOA_FORMAT,
    version,
    generatedAt,
    passCount: catalog.passes.length,
    opCount: Array.isArray(catalog.officialOps) ? catalog.officialOps.length : 0,
    ktCount: catalog.keyTerrain.length,
    naiCount: catalog.quadrantNais.length,
    catalog,
    olvanaPack,
  };
}

function openIoaIndexedDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (!isWebRuntime() || typeof window.indexedDB === 'undefined') {
      reject(new Error('IndexedDB is unavailable in this environment.'));
      return;
    }
    try {
      const req = window.indexedDB.open(S2NTC_IDB_NAME, 1);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(S2NTC_IDB_STORE)) {
          db.createObjectStore(S2NTC_IDB_STORE, { keyPath: 'key' });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error || new Error('Failed to open IndexedDB s2ntc_ioa_v1.'));
    } catch (err) {
      reject(err);
    }
  });
}

export async function savePackToIndexedDb(record: StoredIdbPackRecord): Promise<void> {
  const db = await openIoaIndexedDb();
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(S2NTC_IDB_STORE, 'readwrite');
      const store = tx.objectStore(S2NTC_IDB_STORE);
      store.put(record);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error || new Error('IndexedDB write transaction failed.'));
      tx.onabort = () => reject(tx.error || new Error('IndexedDB write transaction aborted.'));
    });
    if (typeof navigator !== 'undefined' && navigator.storage?.persist) {
      navigator.storage.persist().catch(() => {});
    }
  } finally {
    db.close();
  }
}

export async function loadActivePackFromIndexedDb(): Promise<{
  pack: S2NtcIoaPackPayload;
  record: StoredIdbPackRecord;
} | null> {
  if (!isWebRuntime() || typeof window.indexedDB === 'undefined') return null;
  const db = await openIoaIndexedDb();
  try {
    const rec = await new Promise<StoredIdbPackRecord | undefined>((resolve, reject) => {
      const tx = db.transaction(S2NTC_IDB_STORE, 'readonly');
      const store = tx.objectStore(S2NTC_IDB_STORE);
      const req = store.get(S2NTC_IDB_ACTIVE_KEY);
      req.onsuccess = () => resolve(req.result as StoredIdbPackRecord | undefined);
      req.onerror = () => reject(req.error || new Error('IndexedDB read failed.'));
    });
    if (!rec || !rec.rawBytes) return null;
    const rawArr =
      rec.rawBytes instanceof Uint8Array
        ? rec.rawBytes
        : new Uint8Array(rec.rawBytes as unknown as ArrayBuffer);
    const jsonText = await decodeS2NtcBytesToText(rawArr);
    const parsed = JSON.parse(jsonText);
    const pack = validateAndNormalizeS2NtcPack(parsed);
    return { pack, record: { ...rec, rawBytes: rawArr } };
  } finally {
    db.close();
  }
}

export async function clearActivePackFromIndexedDb(): Promise<void> {
  if (!isWebRuntime() || typeof window.indexedDB === 'undefined') return;
  const db = await openIoaIndexedDb();
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(S2NTC_IDB_STORE, 'readwrite');
      const store = tx.objectStore(S2NTC_IDB_STORE);
      store.delete(S2NTC_IDB_ACTIVE_KEY);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error || new Error('IndexedDB delete failed.'));
    });
  } finally {
    db.close();
  }
}

export async function queryBrowserStorageEstimate(): Promise<S2StorageEstimate> {
  if (!isWebRuntime() || typeof navigator === 'undefined' || !navigator.storage?.estimate) {
    return {
      supported: false,
      usageBytes: 0,
      quotaBytes: 0,
      availableBytes: 0,
      persisted: null,
    };
  }
  try {
    const est = await navigator.storage.estimate();
    const usageBytes = Number(est.usage || 0);
    const quotaBytes = Number(est.quota || 0);
    const availableBytes = Math.max(0, quotaBytes - usageBytes);
    let persisted: boolean | null = null;
    if (typeof navigator.storage.persisted === 'function') {
      try {
        persisted = await navigator.storage.persisted();
      } catch {
        persisted = null;
      }
    }
    return {
      supported: quotaBytes > 0 || usageBytes >= 0,
      usageBytes,
      quotaBytes,
      availableBytes,
      persisted,
    };
  } catch {
    return {
      supported: false,
      usageBytes: 0,
      quotaBytes: 0,
      availableBytes: 0,
      persisted: null,
    };
  }
}
