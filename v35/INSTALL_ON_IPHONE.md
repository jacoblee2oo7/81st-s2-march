# 81st MBCT S2 — iPhone Home-Screen Web App (PWA)

This folder (`pwa/`) is a complete, zero-dependency **Progressive Web App** featuring the **81st MBCT Arrowhead Crest** Home Screen icon (`apple-touch-icon.png`, `180x180`), `manifest.webmanifest`, and an offline Service Worker (`sw.js`).

## Option A — Permanent Offline iPhone Install via Free HTTPS Host (Recommended, ~30 sec)
Drop this `pwa/` folder (or `OPFOR_Northern_Approach_March_iPhone_PWA_81MBCT.zip`) onto any static HTTPS host:
- **Cloudflare Pages (Direct Upload):** `npx wrangler pages deploy pwa --project-name=81st-s2-march` (or drag-and-drop `OPFOR_Northern_Approach_March_iPhone_PWA_81MBCT.zip` at https://dash.cloudflare.com -> Workers & Pages -> Create -> Pages -> Upload assets).
- **GitHub Pages / Vercel / Netlify / S3:** Upload the files in `pwa/` as static files.

Then on your iPhone:
1. Open the `https://...` URL once in **Safari** (or **Microsoft Edge**).
2. Tap **Share (`↑`)** -> **Add to Home Screen** -> **Add**.
3. The **81st S2** Arrowhead icon appears on your iPhone Home Screen! Because `sw.js` caches the entire `11.4 MB` terrain & 24-scenario bundle into iOS Cache Storage on first load, tapping the icon launches **100% full-screen (above the Camera Island, zero browser bars) even in Airplane Mode with zero cell reception**.

## Option B — Instant Same-Wi-Fi Home-Screen Icon Test from Your Mac
From `/Users/jacoblee/Projects/NG/SOP/IPB_COMPILER/out/wargame_reports/pwa`:
```bash
python3 -m http.server 8792 --bind 0.0.0.0
```
Open `http://<Your-Mac-Wi-Fi-IP>:8792/` in iPhone Safari -> **Share -> Add to Home Screen** to test the **81st S2** Arrowhead icon and borderless full-screen launch immediately on your local Wi-Fi.
