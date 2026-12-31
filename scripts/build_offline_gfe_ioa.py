#!/usr/bin/env python3
"""Deterministic Offline GFE Single-File HTML + ODIN-Style .s2ntc IOA & GitHub Pages Packer.

Outputs:
  1. out/gfe/81st_S2_NTC_Data_v21.s2ntc      — Gzipped Build 21 IOA data pack (~1.0 MB)
  2. out/gfe/81st_S2_NTC_Offline_GFE.html    — Single-file air-gapped file:// GFE app (CSP connect-src 'none')
  3. out/gh_pages/                           — Static GitHub Pages build (/81st-s2-march baseUrl, .nojekyll, 404.html, gfe/)

Hard Standing Constraints Enforced:
  - Verifies db/ntc_ipb_foundation.sqlite SHA-256 == 8ff99cc32dc4fa87c9aa05f94bab34720b32d91f1b90501525b48a613975617a
  - Never opens any GeoTIFF (.tif) or VRT (.vrt)
  - Verifies 0 forbidden real-world country/force strings in user-facing catalog & OPAA data
  - Restores mobile-expo/app.json byte-for-byte after GitHub Pages baseUrl export
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple

COMPILER_ROOT = Path(__file__).resolve().parent.parent
EXPO_ROOT = COMPILER_ROOT / "mobile-expo"
OUT_GFE_DIR = COMPILER_ROOT / "out" / "gfe"
OUT_GH_PAGES_DIR = COMPILER_ROOT / "out" / "gh_pages"

EXPECTED_DB_SHA = "8ff99cc32dc4fa87c9aa05f94bab34720b32d91f1b90501525b48a613975617a"
IOA_FORMAT = "81ST_S2_NTC_IOA_PACK"
IOA_VERSION = "1.0.0-b21"
IOA_GENERATED_AT = "2026-12-30T00:00:00Z"

STRICT_GFE_CSP = (
    "default-src 'none'; "
    "script-src 'unsafe-inline' 'unsafe-eval' blob:; "
    "worker-src blob:; "
    "style-src 'unsafe-inline'; "
    "img-src data: blob:; "
    "font-src data: blob:; "
    "frame-src blob:; "
    "connect-src 'none';"
)

FORBIDDEN_NAMING_RE = re.compile(r"\b(China|Chinese|PLA|Russia|Russian)\b", re.IGNORECASE)


def verify_db_untouched() -> None:
    db_path = COMPILER_ROOT / "db" / "ntc_ipb_foundation.sqlite"
    h = hashlib.sha256()
    with db_path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    actual = h.hexdigest()
    assert actual == EXPECTED_DB_SHA, f"Immutable SQLite DB SHA-256 mismatch: {actual}"


def deterministic_gzip(data: bytes, compresslevel: int = 9) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, compresslevel=compresslevel, mtime=0) as gz:
        gz.write(data)
    return buf.getvalue()


def chunk_base64_lines(raw_bytes: bytes, line_width: int = 120) -> str:
    b64 = base64.b64encode(raw_bytes).decode("ascii")
    return "\n".join(b64[i : i + line_width] for i in range(0, len(b64), line_width))


def guess_mime(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".png":
        return "image/png"
    if ext in (".jpg", ".jpeg"):
        return "image/jpeg"
    if ext == ".svg":
        return "image/svg+xml"
    if ext == ".ico":
        return "image/x-icon"
    if ext == ".ttf":
        return "font/ttf"
    if ext == ".otf":
        return "font/otf"
    if ext == ".woff":
        return "font/woff"
    if ext == ".woff2":
        return "font/woff2"
    if ext == ".webp":
        return "image/webp"
    mt, _ = mimetypes.guess_type(str(path))
    return mt or "application/octet-stream"


def to_data_uri(path: Path) -> str:
    mime = guess_mime(path)
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def build_s2ntc_data_pack() -> Path:
    print("[1/4] Building deterministic Build 21 IOA data pack (81st_S2_NTC_Data_v21.s2ntc) ...")
    cat_path = EXPO_ROOT / "src" / "data" / "s2OfflineCatalog.json"
    raw_cat = json.loads(cat_path.read_text(encoding="utf-8"))
    olvana_pack = raw_cat.get("olvanaPack")
    if not olvana_pack:
        olv_path = COMPILER_ROOT / "data" / "odin_date_olvana_opaa_pack.json"
        olvana_pack = json.loads(olv_path.read_text(encoding="utf-8"))

    clean_catalog = {k: v for k, v in raw_cat.items() if k != "olvanaPack"}

    passes = clean_catalog.get("passes") or []
    ops = clean_catalog.get("officialOps") or []
    kts = clean_catalog.get("keyTerrain") or []
    nais = clean_catalog.get("quadrantNais") or []
    dgf_vehs = clean_catalog.get("vehicles") or []
    dgf_photos = sum(1 for v in dgf_vehs if str(v.get("image_uri") or "").startswith("data:image/webp;base64,"))
    olv_vehs = (olvana_pack or {}).get("vehicles") or []
    olv_photos = sum(1 for v in olv_vehs if str(v.get("image_uri") or "").startswith("data:image/webp;base64,"))

    assert len(passes) == 45, f"Expected 45 passes in Build 21, got {len(passes)}"
    assert any(p.get("mgrs_8") == "11S NV 6415 0904" for p in passes), "Missing Red Pass 11S NV 6415 0904"
    assert len(ops) == 28, f"Expected 28 official OPs & COPs, got {len(ops)}"
    assert len(kts) == 21, f"Expected 21 Key Terrain K1-K21, got {len(kts)}"
    assert len(nais) == 60, f"Expected 60 NAIs, got {len(nais)}"
    assert dgf_photos == 68 and len(dgf_vehs) == 68, f"Expected 68/68 Donovia WEG photos, got {dgf_photos}/{len(dgf_vehs)}"
    assert olv_photos == 53 and len(olv_vehs) == 53, f"Expected 53/53 Olvana WEG photos, got {olv_photos}/{len(olv_vehs)}"

    payload = {
        "format": IOA_FORMAT,
        "version": IOA_VERSION,
        "generatedAt": IOA_GENERATED_AT,
        "passCount": len(passes),
        "opCount": len(ops),
        "ktCount": len(kts),
        "naiCount": len(nais),
        "catalog": clean_catalog,
        "olvanaPack": olvana_pack,
    }
    json_str = json.dumps(payload, separators=(",", ":"), sort_keys=False)
    bad_hits = FORBIDDEN_NAMING_RE.findall(json_str)
    assert not bad_hits, f"Forbidden non-ODIN naming detected in .s2ntc payload: {bad_hits[:10]}"

    gz_bytes = deterministic_gzip(json_str.encode("utf-8"), compresslevel=9)
    OUT_GFE_DIR.mkdir(parents=True, exist_ok=True)
    out_s2ntc = OUT_GFE_DIR / "81st_S2_NTC_Data_v21.s2ntc"
    out_s2ntc.write_bytes(gz_bytes)
    print(
        f"      Wrote {out_s2ntc.relative_to(COMPILER_ROOT)} "
        f"({len(gz_bytes) / 1048576:.2f} MiB | passes={len(passes)} | ops={len(ops)} | kts={len(kts)} | nais={len(nais)} | dgfPhotos={dgf_photos}/68 | opaaPhotos={olv_photos}/53)"
    )
    return out_s2ntc


def run_expo_web_export(output_dir: Path) -> None:
    if output_dir.exists():
        shutil.rmtree(output_dir)
    cmd = ["npx", "expo", "export", "--platform", "web", "--output-dir", str(output_dir)]
    res = subprocess.run(cmd, cwd=str(EXPO_ROOT), capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(
            f"Expo web export failed (exit {res.returncode}):\nSTDOUT:\n{res.stdout[-2000:]}\nSTDERR:\n{res.stderr[-2000:]}"
        )


def patch_entry_js_for_file_virtual_location(entry_js: str) -> str:
    """Routes Expo Router URL/Location reads through (window.__GFE_LOC__||window.location) on file://."""
    patched = entry_js
    replacements: List[Tuple[str, str]] = [
        (r"window\.location\?\.href", "(window.__GFE_LOC__||window.location)?.href"),
        (r"(?<!contentWindow\.)window\.location\.href", "(window.__GFE_LOC__||window.location).href"),
        (r"window\.location\.origin", "(window.__GFE_LOC__||window.location).origin"),
        (r"window\.location\.replace\(", "(window.__GFE_LOC__||window.location).replace("),
        (r"=window\.location\b(?!\.)", "=(window.__GFE_LOC__||window.location)"),
        (r",window\.location\)", ",(window.__GFE_LOC__||window.location).href)"),
        (r"(?<![.\w])location\.origin", "(window.__GFE_LOC__||location).origin"),
        (r"(?<![.\w])location\.pathname", "(window.__GFE_LOC__||location).pathname"),
        (
            r":location\.href,location\.href",
            ":(window.__GFE_LOC__||location).href,(window.__GFE_LOC__||location).href",
        ),
    ]
    total_subs = 0
    for pat, repl in replacements:
        patched, cnt = re.subn(pat, repl, patched)
        total_subs += cnt
    assert total_subs >= 15, f"Expected >= 15 virtual location patches in entry.js, only matched {total_subs}"
    return patched


def build_single_file_gfe_html() -> Path:
    print("[2/4] Exporting Expo web app & packing single-file air-gapped GFE HTML ...")
    with tempfile.TemporaryDirectory(prefix="s2_gfe_web_") as tmp_dir:
        export_dir = Path(tmp_dir) / "dist"
        run_expo_web_export(export_dir)

        index_html = (export_dir / "index.html").read_text(encoding="utf-8")
        style_blocks = re.findall(r"<style[^>]*>.*?</style>", index_html, flags=re.DOTALL)
        assert len(style_blocks) >= 2, "Expected inline Expo reset and React Native Web stylesheets in index.html"

        # Collect every exported asset and map its web URI -> data: URI (except headless_map_engine.html)
        asset_map: Dict[str, str] = {}
        font_face_css_rules: List[str] = []
        engine_html_bytes: bytes | None = None

        for asset_file in sorted((export_dir / "assets").rglob("*")):
            if not asset_file.is_file():
                continue
            rel_uri = "/" + asset_file.relative_to(export_dir).as_posix()
            if "headless_map_engine" in asset_file.name and asset_file.suffix == ".html":
                engine_html_bytes = asset_file.read_bytes()
                asset_map[rel_uri] = "__GFE_INLINE_ENGINE__"
                continue
            d_uri = to_data_uri(asset_file)
            asset_map[rel_uri] = d_uri
            if asset_file.suffix.lower() in (".ttf", ".otf", ".woff", ".woff2"):
                if "MaterialSymbols_400Regular" in asset_file.name:
                    font_face_css_rules.append(
                        f"@font-face {{ font-family: 'MaterialSymbols_400Regular'; src: url('{d_uri}') format('truetype'); font-display: block; }}"
                    )

        if engine_html_bytes is None:
            engine_html_bytes = (EXPO_ROOT / "assets" / "engine" / "headless_map_engine.html").read_bytes()

        # Also inline direct manifest / tab icon paths from mobile-expo/assets/images/
        extra_static_imgs = [
            ("/assets/images/icon.png", EXPO_ROOT / "assets" / "images" / "icon.png"),
            ("/assets/images/favicon.png", EXPO_ROOT / "assets" / "images" / "favicon.png"),
            ("/assets/images/crest-badge.png", EXPO_ROOT / "assets" / "images" / "crest-badge.png"),
            ("/assets/images/splash-icon.png", EXPO_ROOT / "assets" / "images" / "splash-icon.png"),
            ("/assets/images/gate-olvana-armor.jpg", EXPO_ROOT / "assets" / "images" / "gate-olvana-armor.jpg"),
            ("/assets/images/gate-donovia-armor.jpg", EXPO_ROOT / "assets" / "images" / "gate-donovia-armor.jpg"),
            ("/favicon.ico", export_dir / "favicon.ico"),
        ]
        tab_icons_dir = EXPO_ROOT / "assets" / "images" / "tabIcons"
        if tab_icons_dir.is_dir():
            for tp in sorted(tab_icons_dir.glob("*.png")):
                extra_static_imgs.append((f"/assets/images/tabIcons/{tp.name}", tp))

        for web_path, fs_path in extra_static_imgs:
            if fs_path.is_file():
                asset_map[web_path] = to_data_uri(fs_path)

        favicon_data_uri = asset_map.get("/assets/images/favicon.png") or asset_map.get("/favicon.ico") or ""
        crest_data_uri = asset_map.get("/assets/images/crest-badge.png") or ""

        # Order JS chunks deterministically: metro-runtime -> __common -> route chunks -> entry LAST
        js_dir = export_dir / "_expo" / "static" / "js" / "web"
        all_js_files = sorted(js_dir.glob("*.js"))
        runtime_files = [p for p in all_js_files if p.name.startswith("__expo-metro-runtime-")]
        common_files = [p for p in all_js_files if p.name.startswith("__common-")]
        entry_files = [p for p in all_js_files if p.name.startswith("entry-")]
        route_files = [
            p
            for p in all_js_files
            if p not in runtime_files and p not in common_files and p not in entry_files
        ]
        assert len(runtime_files) == 1 and len(entry_files) == 1, "Unexpected Metro web bundle layout"

        ordered_js = runtime_files + common_files + route_files + entry_files
        sorted_asset_keys = sorted(asset_map.keys(), key=len, reverse=True)

        combined_js_parts: List[str] = []
        for js_path in ordered_js:
            code = js_path.read_text(encoding="utf-8")
            for k in sorted_asset_keys:
                if k in code:
                    code = code.replace(k, asset_map[k])
            if js_path in entry_files:
                code = patch_entry_js_for_file_virtual_location(code)
            combined_js_parts.append(f"/* === GFE CHUNK: {js_path.name} === */\n{code}\n;")

        # Guarantee Metro's async chunk loader immediately resolves if ever invoked
        combined_js_parts.append(
            "globalThis.__loadBundleAsync = Object.assign(function(){ return Promise.resolve(); }, { isReady: function(){ return true; } });\n"
        )
        combined_js = "\n".join(combined_js_parts)

        # Verify zero remaining /assets/ references & valid JS syntax via `node --check`
        leftover_assets = sorted(set(re.findall(r"/assets/[A-Za-z0-9._/@+-]+", combined_js)))
        assert not leftover_assets, f"Unresolved /assets/ paths remain in GFE JS bundle: {leftover_assets}"

        check_js_file = Path(tmp_dir) / "combined_check.js"
        check_js_file.write_text(combined_js, encoding="utf-8")
        node_chk = subprocess.run(["node", "--check", str(check_js_file)], capture_output=True, text=True)
        assert node_chk.returncode == 0, f"Patched GFE JS failed node --check:\n{node_chk.stderr}"

        # Compress headless_map_engine.html & combined Expo JS via deterministic gzip
        engine_gz = deterministic_gzip(engine_html_bytes, compresslevel=9)
        app_js_gz = deterministic_gzip(combined_js.encode("utf-8"), compresslevel=9)

        engine_b64_block = chunk_base64_lines(engine_gz, 128)
        app_js_b64_block = chunk_base64_lines(app_js_gz, 128)

        inline_styles = "\n".join(style_blocks)
        font_styles = f"<style id=\"gfe-inline-fonts\">\n{chr(10).join(font_face_css_rules)}\n</style>"

        gfe_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, shrink-to-fit=no" />
  <meta http-equiv="X-UA-Compatible" content="IE=edge" />
  <meta http-equiv="Content-Security-Policy" content="{STRICT_GFE_CSP}" />
  <title>81st S2 NTC · Offline GFE Edition (Build 21 · Air-Gapped IOA)</title>
  <link rel="icon" type="image/png" href="{favicon_data_uri}" />
  {inline_styles}
  {font_styles}
  <style id="gfe-boot-splash-style">
    html, body {{ background-color: #1A1713; margin: 0; padding: 0; height: 100%; overflow: hidden; }}
    #gfe-preloader {{
      position: fixed; inset: 0; z-index: 99999;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      gap: 14px; background: #1A1713; color: #f5f0e6;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    }}
    #gfe-preloader .crest-box {{
      width: 84px; height: 84px; border-radius: 20px; background: #FFFFFF; padding: 8px;
      display: flex; align-items: center; justify-content: center;
      box-shadow: 0 12px 32px rgba(0,0,0,0.55);
    }}
    #gfe-preloader .crest-box img {{ width: 100%; height: 100%; object-fit: contain; }}
    #gfe-preloader .kicker {{
      font-size: 11.5px; font-weight: 800; letter-spacing: 0.8px; color: #38bdf8;
      text-transform: uppercase;
    }}
    #gfe-preloader .status {{ font-size: 14px; font-weight: 700; color: #e5dfd3; }}
  </style>
  <script id="gfe-virtual-file-router-shim">
  (function () {{
    "use strict";
    globalThis.__EXPO_ROUTER_HYDRATE__ = false;
    globalThis.__GFE_SINGLE_FILE_MODE__ = true;
    try {{
      void window.localStorage;
    }} catch (_) {{
      var _m = {{}};
      var _s = {{
        getItem: function (k) {{ return Object.prototype.hasOwnProperty.call(_m, k) ? _m[k] : null; }},
        setItem: function (k, v) {{ _m[k] = String(v); }},
        removeItem: function (k) {{ delete _m[k]; }},
        clear: function () {{ _m = {{}}; }},
        key: function (i) {{ return Object.keys(_m)[i] || null; }},
        get length() {{ return Object.keys(_m).length; }}
      }};
      try {{ Object.defineProperty(window, "localStorage", {{ value: _s, configurable: true }}); }} catch (_e) {{}}
      try {{ Object.defineProperty(window, "sessionStorage", {{ value: _s, configurable: true }}); }} catch (_e) {{}}
    }}
    if (window.location.protocol !== "file:") return;

    function parseHashToVirtualUrl() {{
      var rawHash = window.location.hash || "";
      var vPath = "/";
      if (rawHash.indexOf("#/") === 0) {{
        vPath = rawHash.slice(1);
      }} else if (rawHash === "#") {{
        vPath = "/";
      }}
      try {{
        return new URL(vPath, "http://gfe.local");
      }} catch (_) {{
        return new URL("/", "http://gfe.local");
      }}
    }}

    var cur = parseHashToVirtualUrl();
    var vLoc = {{
      protocol: "http:",
      host: "gfe.local",
      hostname: "gfe.local",
      port: "",
      origin: "http://gfe.local",
      pathname: cur.pathname,
      search: cur.search,
      hash: cur.hash,
      href: cur.href,
      assign: function (u) {{ vLoc.replace(u); }},
      replace: function (u) {{
        var next = normalizeTarget(u);
        syncFromParsed(next);
        try {{
          origReplace.call(window.history, window.history.state, "", toFileHash(next));
        }} catch (_) {{
          window.location.hash = toFileHash(next);
        }}
      }},
      reload: function () {{ window.location.reload(); }},
      toString: function () {{ return vLoc.href; }}
    }};

    function normalizeTarget(urlArg) {{
      if (urlArg == null || urlArg === "") {{
        return new URL(vLoc.href);
      }}
      var s = String(urlArg);
      if (s.indexOf("file:") === 0) {{
        var hIdx = s.indexOf("#/");
        s = hIdx >= 0 ? s.slice(hIdx + 1) : "/";
      }} else if (s.indexOf("#/") === 0) {{
        s = s.slice(1);
      }}
      try {{
        return new URL(s, "http://gfe.local");
      }} catch (_) {{
        return new URL("/", "http://gfe.local");
      }}
    }}

    function syncFromParsed(u) {{
      vLoc.pathname = u.pathname || "/";
      vLoc.search = u.search || "";
      vLoc.hash = u.hash || "";
      vLoc.href = u.href;
    }}

    function toFileHash(u) {{
      var vp = (u.pathname || "/") + (u.search || "") + (u.hash || "");
      if (vp.charAt(0) !== "/") vp = "/" + vp;
      return "#" + vp;
    }}

    var origPush = History.prototype.pushState;
    var origReplace = History.prototype.replaceState;

    History.prototype.pushState = function (state, title, url) {{
      if (url !== undefined && url !== null) {{
        var u = normalizeTarget(url);
        syncFromParsed(u);
        return origPush.call(this, state, title, toFileHash(u));
      }}
      return origPush.call(this, state, title);
    }};

    History.prototype.replaceState = function (state, title, url) {{
      if (url !== undefined && url !== null) {{
        var u = normalizeTarget(url);
        syncFromParsed(u);
        return origReplace.call(this, state, title, toFileHash(u));
      }}
      return origReplace.call(this, state, title);
    }};

    function onHistoryNav() {{
      syncFromParsed(parseHashToVirtualUrl());
    }}
    window.addEventListener("popstate", onHistoryNav, true);
    window.addEventListener("hashchange", onHistoryNav, true);
    window.__GFE_LOC__ = vLoc;
  }})();
  </script>
</head>
<body>
  <div id="root"></div>
  <div id="gfe-preloader">
    <div class="crest-box"><img src="{crest_data_uri}" alt="81st MBCT Crest" /></div>
    <div class="kicker">AIR-GAPPED GFE · CONNECT-SRC 'NONE' · BUILD 21</div>
    <div class="status" id="gfe-preloader-status">Hydrating 2m/4m Fort Irwin LiDAR Engine via DecompressionStream('gzip')…</div>
  </div>

  <script type="text/plain" id="__gfe_engine_gz">
{engine_b64_block}
  </script>
  <script type="text/plain" id="__gfe_app_js_gz">
{app_js_b64_block}
  </script>

  <script id="gfe-native-decompression-boot">
  (function () {{
    "use strict";

    function decodeBase64ToBytes(b64Text) {{
      var clean = b64Text.replace(/\\s+/g, "");
      var bin = atob(clean);
      var len = bin.length;
      var bytes = new Uint8Array(len);
      for (var i = 0; i < len; i++) {{
        bytes[i] = bin.charCodeAt(i);
      }}
      return bytes;
    }}

    async function readStreamAllBytes(stream) {{
      var reader = stream.getReader();
      var chunks = [];
      var total = 0;
      while (true) {{
        var step = await reader.read();
        if (step.done) break;
        if (step.value && step.value.byteLength > 0) {{
          chunks.push(step.value);
          total += step.value.byteLength;
        }}
      }}
      var out = new Uint8Array(total);
      var off = 0;
      for (var i = 0; i < chunks.length; i++) {{
        out.set(chunks[i], off);
        off += chunks[i].byteLength;
      }}
      return out;
    }}

    async function gunzipBytesToText(gzBytes) {{
      if (gzBytes.length >= 2 && gzBytes[0] === 0x1f && gzBytes[1] === 0x8b) {{
        var ds = new DecompressionStream("gzip");
        var stream = new Blob([gzBytes]).stream().pipeThrough(ds);
        var plainBytes = await readStreamAllBytes(stream);
        return new TextDecoder("utf-8").decode(plainBytes);
      }}
      return new TextDecoder("utf-8").decode(gzBytes);
    }}

    async function preloadIndexedDbIoaPack() {{
      window.__S2NTC_BOOT_CHECKED__ = true;
      if (typeof window.indexedDB === "undefined") return;
      try {{
        var db = await new Promise(function (resolve, reject) {{
          var req = window.indexedDB.open("s2ntc_ioa_v1", 1);
          req.onupgradeneeded = function () {{
            var d = req.result;
            if (!d.objectStoreNames.contains("packs")) {{
              d.createObjectStore("packs", {{ keyPath: "key" }});
            }}
          }};
          req.onsuccess = function () {{ resolve(req.result); }};
          req.onerror = function () {{ reject(req.error); }};
        }});
        var rec = await new Promise(function (resolve) {{
          try {{
            var tx = db.transaction("packs", "readonly");
            var st = tx.objectStore("packs");
            var g = st.get("active");
            g.onsuccess = function () {{ resolve(g.result || null); }};
            g.onerror = function () {{ resolve(null); }};
          }} catch (_) {{
            resolve(null);
          }}
        }});
        db.close();
        if (rec && rec.rawBytes) {{
          var arr = rec.rawBytes instanceof Uint8Array ? rec.rawBytes : new Uint8Array(rec.rawBytes);
          var txt = await gunzipBytesToText(arr);
          window.__S2NTC_BOOT_PACK__ = JSON.parse(txt);
          window.__S2NTC_BOOT_META__ = {{
            fileName: rec.fileName || "indexeddb.s2ntc",
            importedAt: rec.importedAt || null,
            byteSize: rec.byteSize || arr.byteLength
          }};
        }}
      }} catch (_) {{
        // Proceed cleanly with built-in Build 21 baseline if IndexedDB is restricted
      }}
    }}

    async function bootGfeOfflineApp() {{
      var statusEl = document.getElementById("gfe-preloader-status");
      var engNode = document.getElementById("__gfe_engine_gz");
      var appNode = document.getElementById("__gfe_app_js_gz");

      var enginePromise = (async function () {{
        var engGzBytes = decodeBase64ToBytes(engNode.textContent || "");
        engNode.textContent = "";
        var engHtml = await gunzipBytesToText(engGzBytes);
        window.__GFE_ENGINE_HTML__ = engHtml;
        return engHtml;
      }})();
      window.__GFE_ENGINE_READY__ = enginePromise;

      await Promise.all([enginePromise, preloadIndexedDbIoaPack()]);

      if (statusEl) statusEl.textContent = "Mounting 81st MBCT (ISV) S2 Tactical Suite…";
      var appGzBytes = decodeBase64ToBytes(appNode.textContent || "");
      appNode.textContent = "";
      var appJsText = await gunzipBytesToText(appGzBytes);

      var scriptEl = document.createElement("script");
      scriptEl.textContent = appJsText;
      document.body.appendChild(scriptEl);

      var pre = document.getElementById("gfe-preloader");
      if (pre && pre.parentNode) {{
        pre.parentNode.removeChild(pre);
      }}
    }}

    bootGfeOfflineApp().catch(function (err) {{
      var statusEl = document.getElementById("gfe-preloader-status");
      if (statusEl) {{
        statusEl.style.color = "#fca5a5";
        statusEl.textContent = "GFE Boot Error: " + (err && err.message ? err.message : String(err));
      }}
    }});
  }})();
  </script>
</body>
</html>
"""

        # Static air-gap sanity audit on generated HTML shell (excluding base64 blocks)
        shell_only = re.sub(
            r'<script type="text/plain" id="__gfe_(?:engine|app_js)_gz">.*?</script>',
            "",
            gfe_html,
            flags=re.DOTALL,
        )
        assert STRICT_GFE_CSP in shell_only, "Missing strict connect-src 'none' CSP meta tag!"
        ext_refs = re.findall(r'(?:src|href)=["\'](?!data:|blob:|#)[^"\']+["\']', shell_only)
        assert not ext_refs, f"External or relative src/href detected in GFE HTML: {ext_refs}"

        OUT_GFE_DIR.mkdir(parents=True, exist_ok=True)
        out_html = OUT_GFE_DIR / "81st_S2_NTC_Offline_GFE.html"
        out_html.write_text(gfe_html, encoding="utf-8")
        print(
            f"      Wrote {out_html.relative_to(COMPILER_ROOT)} "
            f"({out_html.stat().st_size / 1048576:.2f} MiB | engine_gz={len(engine_gz)/1048576:.2f} MiB | app_js_gz={len(app_js_gz)/1048576:.2f} MiB)"
        )
        return out_html


SW_CLEANUP_SNIPPET = """<script id="s2-legacy-sw-cleanup">
(function(){
  try {
    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.getRegistrations().then(function(regs){
        for (var i = 0; i < regs.length; i++) { regs[i].unregister(); }
      }).catch(function(){});
    }
    if ('caches' in window) {
      caches.keys().then(function(keys){
        for (var j = 0; j < keys.length; j++) {
          if (keys[j].indexOf('81mbct-s2-march') === 0) { caches.delete(keys[j]); }
        }
      }).catch(function(){});
    }
  } catch (_) {}
})();
</script>"""

SELF_UNREGISTERING_SW_JS = """// Build 21 Expo Router SPA migration — evict stale Dec 25 cache & unregister legacy SW
self.addEventListener("install", () => { self.skipWaiting(); });
self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    try {
      const keys = await caches.keys();
      await Promise.all(keys.map((k) => caches.delete(k)));
    } catch (_) {}
    try {
      await self.registration.unregister();
    } catch (_) {}
    const clients = await self.clients.matchAll({ type: "window" });
    for (const c of clients) {
      if (c.navigate) {
        try { await c.navigate(c.url); } catch (_) {}
      }
    }
  })());
});
"""


def build_github_pages_site(gfe_html_path: Path, s2ntc_path: Path) -> Path:
    print("[3/4] Exporting GitHub Pages static site (baseUrl=/81st-s2-march) & restoring app.json ...")
    app_json_path = EXPO_ROOT / "app.json"
    orig_app_json_bytes = app_json_path.read_bytes()
    try:
        app_cfg = json.loads(orig_app_json_bytes.decode("utf-8"))
        app_cfg.setdefault("expo", {}).setdefault("experiments", {})["baseUrl"] = "/81st-s2-march"
        app_json_path.write_text(json.dumps(app_cfg, indent=2) + "\n", encoding="utf-8")

        run_expo_web_export(OUT_GH_PAGES_DIR)
    finally:
        # ALWAYS restore app.json byte-for-byte immediately so native iOS/Android stay untouched!
        app_json_path.write_bytes(orig_app_json_bytes)
        assert app_json_path.read_bytes() == orig_app_json_bytes, "Failed to restore app.json byte-for-byte!"

    # Switch static SSR HTML shells to clean SPA client mount (prevents React #418 hydration
    # mismatches on 404.html deep-links, viewport dimensions, and IndexedDB .s2ntc overrides)
    # and inject legacy SW cache-eviction snippet.
    for html_file in sorted(OUT_GH_PAGES_DIR.glob("*.html")):
        txt = html_file.read_text(encoding="utf-8")
        txt = re.sub(
            r'<div id="root">.*?</div>(?=<script\s)',
            '<div id="root"></div>',
            txt,
            count=1,
            flags=re.DOTALL,
        )
        txt = txt.replace(
            "globalThis.__EXPO_ROUTER_HYDRATE__=true;",
            "globalThis.__EXPO_ROUTER_HYDRATE__=false;",
        )
        if "s2-legacy-sw-cleanup" not in txt:
            txt = txt.replace("</head>", f"{SW_CLEANUP_SNIPPET}</head>", 1)
        html_file.write_text(txt, encoding="utf-8")

    # Add .nojekyll, 404.html SPA fallback, self-unregistering sw.js, and gfe/ download bundle
    (OUT_GH_PAGES_DIR / ".nojekyll").write_text("", encoding="utf-8")
    shutil.copy2(OUT_GH_PAGES_DIR / "index.html", OUT_GH_PAGES_DIR / "404.html")
    (OUT_GH_PAGES_DIR / "sw.js").write_text(SELF_UNREGISTERING_SW_JS, encoding="utf-8")

    gh_gfe_dir = OUT_GH_PAGES_DIR / "gfe"
    gh_gfe_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(s2ntc_path, gh_gfe_dir / s2ntc_path.name)
    shutil.copy2(gfe_html_path, gh_gfe_dir / gfe_html_path.name)

    print(
        f"      Wrote {OUT_GH_PAGES_DIR.relative_to(COMPILER_ROOT)}/ "
        f"(index.html, 404.html, .nojekyll, sw.js, gfe/{gfe_html_path.name}, gfe/{s2ntc_path.name})"
    )
    return OUT_GH_PAGES_DIR


def main() -> None:
    verify_db_untouched()
    s2ntc_path = build_s2ntc_data_pack()
    gfe_html_path = build_single_file_gfe_html()
    build_github_pages_site(gfe_html_path, s2ntc_path)
    print("[4/4] Verifying immutable SQLite foundation DB hash & app.json hygiene ...")
    verify_db_untouched()
    print("[OK] Build 21 Offline GFE HTML, .s2ntc IOA Data Pack & GitHub Pages build complete.")


if __name__ == "__main__":
    main()
