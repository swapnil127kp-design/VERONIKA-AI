# VERONIKA — Known Bugs and Blockers

**Last Verified:** 2026-11-27

## Active Environment / Infrastructure Blockers

1. **Android Build Toolchain Incomplete on Host**
   - **Finding:** `C:\Users\Swapnil\AppData\Local\Android\Sdk` has `cmdline-tools`, `emulator`, `licenses`, and `platform-tools` (`adb.exe`), **but `platforms/` and `build-tools/` are missing**, and **no JDK (`javac.exe`) is installed** on PATH or standard `C:\Program Files\Java` / `Eclipse Adoptium` locations.
   - **Impact:** The Android Companion project (`android/VERONIKA-Companion/`) can be authored and validated via Python/schema/manifest/contract tests, **but compiling/signing an `.apk` locally is blocked** until JDK 17/21 and Android SDK platform-35 + build-tools 35.0.0 are installed.
   - **Resolution:** Documented in `docs/ANDROID_SETUP.md`.

2. **OmniRoute Gateway Offline**
   - **Finding:** `http://127.0.0.1:20128/v1` refuses connections (`Unable to connect to the remote server` verified 2026-11-27).
   - **Impact:** Candidate models (`kr/qwen3-coder-next`, `agentrouter/deepseek-v4-flash`, `glm-5.3`) remain unverified live; `OmniRouteProvider` degrades gracefully to `UNAVAILABLE` and falls back to Groq/Gemini/Ollama.

3. **REA (`rea-agents`) External Runtime**
   - **Finding:** Global `rea` CLI is not installed on PATH.
   - **Impact:** Runtime REA wrapper (`ai/research/rea_client.py`) detects availability cleanly and provides local static/HTTP/DOM/Python fallback inspection when `rea-agents` is absent, clearly marking native binary decompilation (Ghidra/Hopper/IDA) as `NOT_AVAILABLE` until `rea-agents` + a decompiler provider are installed.

4. **Paid-Access External Services**
   - **Finding:** Telephony (`Retell AI` / `Twilio`), `ElevenLabs` TTS, `Deepgram`/`AssemblyAI` STT, and paid OpenAI/cloud APIs have no paid credentials configured.
   - **Impact:** Implemented behind modular provider adapters marked `PAID_ACCESS_REQUIRED` / `UNAVAILABLE`; free/local alternatives (`Vosk`, `edge-tts`, `SAPI5`, free-tier Gemini/Groq/OpenRouter) remain active.

5. **Owner-Assisted Hardware Verification**
   - **Finding:** Live microphone Hindi/Hinglish STT accuracy, webcam H.O.L.O Hands tracking, and real physical phone-to-PC LAN sync require physical microphone/camera/phone hardware testing by the owner.
