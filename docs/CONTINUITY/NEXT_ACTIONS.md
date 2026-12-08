# VERONIKA — Next Actions (Remaining Host/Hardware Items)

**Updated:** 2026-12-08

1. **Android Companion — Coming Soon (deferred by owner):**
   - Not part of the current PC-only release. Settings/About show "Coming Soon"; phone sync server is hard-disabled via `ANDROID_COMPANION_AVAILABLE = False`.
   - APK source remains at `android/VERONIKA-Companion/` with a verified build at `artifacts/VERONIKA-Companion-debug.apk` for a future release.
2. **OpenRouter Auth Fallback:**
   - OpenRouter chat uses the bearer key only. Optional browser-cookie/JWT "free tier" fallback is documented in `docs/REA_CAPABILITIES_AUDIT.md`; implement only if the owner wants keyless OpenRouter access.
3. **Optional Local Gateway & Native REA Tooling:**
   - Start OmniRoute (`127.0.0.1:20128/v1`) to verify candidate models (`kr/qwen3-coder-next`, `agentrouter/deepseek-v4-flash`, `glm-5.3`).
   - Optionally install `npm install -g rea-agents` (+ Ghidra) if full native binary decompilation is needed.
4. **Owner-Assisted Hardware Verification:**
   - Test live microphone Hindi/Hinglish STT accuracy, webcam H.O.L.O Hands gestures in `/galaxy`, and verify the compiled `dist\VERONIKA\VERONIKA.exe` on the owner's daily desktop.
5. **Git Commit Decision (Owner Controlled):**
   - Review `git status` and decide when to commit/push the completed work.
