# VERONIKA — Next Actions (Remaining Host/Hardware Items)

**Updated:** 2026-11-27

1. **Android APK Compilation (Host Toolchain Prerequisite):**
   - Install JDK 17 or 21 and Android SDK `platforms;android-35` + `build-tools;35.0.0`.
   - Run `android/VERONIKA-Companion/scripts/build-android.ps1` and install on Android phone/emulator to run live two-device LAN sync tests against `server/sync_api.py`.
2. **Optional Local Gateway & Native REA Tooling:**
   - Start OmniRoute (`127.0.0.1:20128/v1`) to verify candidate models (`kr/qwen3-coder-next`, `agentrouter/deepseek-v4-flash`, `glm-5.3`).
   - Optionally install `npm install -g rea-agents` (+ Ghidra) if full native binary decompilation is needed.
3. **Owner-Assisted Hardware Verification:**
   - Test live microphone Hindi/Hinglish STT accuracy, webcam H.O.L.O Hands gestures in `/galaxy`, and physical Android-to-PC sync.
4. **Git Commit Decision (Owner Controlled):**
   - Review `git status` and decide when to commit/push the completed work.
