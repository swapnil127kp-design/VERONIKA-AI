# VERONIKA Android Companion Setup

Location: `android/VERONIKA-Companion/`

## Architecture
- Hybrid native Android shell (`MainActivity.java`, `VeronikaKeystore.java`, `OfflineOutboxDb.java`, `VeronikaSyncClient.java`, `LiveVoiceService.java`) + hardened bundled WebView (`assets/veronika/index.html` + salvaged `orb.html`/`three.min.js`).
- Authenticates against `server/sync_api.py` using JWT access/refresh tokens stored AES-GCM encrypted in Android Keystore.
- Queues offline writes in SQLite `sync_outbox` with idempotent `client_*_id` keys.

## Build Prerequisites (Required to Compile APK)
1. **JDK 17 or JDK 21** (`javac.exe` + `keytool.exe`)
2. **Android SDK Platform 35 & Build-Tools 35.0.0**
   - Note: As verified on 2026-11-27, `%LOCALAPPDATA%\Android\Sdk` currently has `platform-tools` and `cmdline-tools`, so install `platforms;android-35` and `build-tools;35.0.0` via `sdkmanager` and install JDK 17/21 before building.

## Build Command (Windows)
```powershell
cd "C:\Users\Swapnil\OneDrive\Desktop\claude code\VERONIKA\android\VERONIKA-Companion"
pwsh -File scripts\build-android.ps1 -SdkRoot "$env:LOCALAPPDATA\Android\Sdk" -JavaRoot "C:\path\to\jdk-21"
```
Output APK: `android/VERONIKA-Companion/artifacts/VERONIKA-Companion-debug.apk`.
