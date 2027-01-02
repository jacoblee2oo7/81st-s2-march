# 81st MBCT (ISV) S2 — Native iOS Liquid Glass & Android Expo Field Suite

*Secondary Native Mobile Interface (`Expo SDK 58` · `React Native 0.88` · `expo-glass-effect` `UIGlassEffect`)*

This directory contains the **secondary native iOS & Android application** for the **81st MBCT (ISV) S2 NTC Tactical Field Suite**. Your primary web/PWA workbench (`../out/wargame_reports/` & `https://jacoblee2oo7.github.io/81st-s2-march/`) remains **100% untouched**.

---

## 1. Platform Glass & Haptics Architecture

- **iOS 26+ (Genuine Apple Liquid Glass):**
  - Uses Expo's official **`expo-glass-effect`** (`<GlassView>`, `<GlassContainer>`, `isLiquidGlassAvailable()`) to render real UIKit **`UIGlassEffect`** & **`UIGlassContainerEffect`** (dynamic background refraction, morphing capsule merging, and OS finger-press illumination via `isInteractive={true}`).
  - Uses **`expo-router/native-tabs`** (`<NativeTabs>`) with un-tinted transparent scroll edge on iOS so UIKit renders Apple's authentic floating Liquid Glass Tab Bar with vector **SF Symbols**.
- **Android 12+ & Older iOS (Smoked-Crystal Hardware Fallback):**
  - Automatically falls back to **`expo-blur`** (`<BlurView blurMethod="dimezisBlurViewSdk31Plus">`) + Smoked-Titanium linear sheen + `1px` specular top rim + Android Material 3 bottom navigation and `performAndroidHapticsAsync` tactile ticks (no `VIBRATE` permission required).
- **100% Offline 120Hz LiDAR Map & 3D Pass Sand-Tables:**
  - `npm run sync-data` (`python3 ./scripts/sync_compiler_data.py`) exports the compiled 30-Pass DEM catalog, 60-NAI deck, 50 Threat/Vismod platforms (with 46 TRADOC ODIN WEG photos), 154-unit ORBAT, and chromeless 120Hz Fort Irwin LiDAR & 3D Pass Sand-Table engine directly into offline app assets without modifying any upstream web/DB files.

---

## 2. Instant Live Testing on iPhone & Android (Expo Go — Free, Zero Xcode Needed)

1. Install **Expo Go** from the **iOS App Store** or **Google Play Store** on your phone.
2. Start the Metro dev server on this Mac (same Wi-Fi, or add `--tunnel` if across networks):
   ```bash
   cd /Users/jacoblee/Projects/NG/SOP/IPB_COMPILER/mobile-expo
   npx expo start
   ```
3. Scan the terminal QR code with your **iPhone Camera** (or inside Expo Go on Android) to run the native `UIGlassEffect` app immediately.

---

## 3. Building Standalone Installable Apps (EAS Cloud Build — Zero Local Xcode Required)

### A. Direct-Installable Android `.apk` (Free Expo Account — Share Directly via Link/QR)
```bash
npx eas-cli@latest login
npx eas-cli@latest build --platform android --profile preview
```
EAS compiles a signed `.apk` in the cloud and prints an install QR/link any Android phone can install directly.

### B. Native iPhone App via TestFlight or Internal Ad-Hoc (Requires `$99/yr` Apple Developer Account)
- **TestFlight (Best for sharing with Chris, BDE XO & S3 — 1-tap install with 81st Arrowhead Home-Screen Icon):**
  ```bash
  npx eas-cli@latest build --platform ios --profile production --auto-submit
  ```
- **Ad-Hoc Internal Device Build:**
  ```bash
  npx eas-cli@latest device:create
  npx eas-cli@latest build --platform ios --profile preview
  ```

---

## 4. Refreshing Offline Data After Re-Running the IPB Compiler
Whenever you update upstream compiler scenarios or study packs, run:
```bash
npm run sync-data
```
