# VERONIKA — Testing Status

**Last Verified:** 2026-12-08 15:27 IST  
**Command:** `.\.venv\Scripts\python.exe -m pytest tests -q`

## Verified Baseline
- **Result:** `580 passed, 2 skipped` in `120.02s` (0 failures)
- **Covered Suites:**
  - `tests/test_ai.py`, `tests/test_providers.py`, `tests/test_model_scout.py`
  - `tests/test_personas.py`, `tests/test_entity.py`, `tests/test_exam.py`
  - `tests/test_auth.py`, `tests/test_security.py`, `tests/test_db_migrations.py`
  - `tests/test_sync_api.py`, `tests/test_sync_chat.py`
  - `tests/test_memory.py`, `tests/test_phase7_memory.py`
  - `tests/test_automation.py`, `tests/test_terminal_manager.py`, `tests/test_git_manager.py`, `tests/test_permission_levels.py`, `tests/test_self_corrector.py`, `tests/test_task_orchestrator.py`
  - `tests/test_voice_recording.py`, `tests/test_language_models.py`, `tests/test_barge_in.py`
  - `tests/test_mcp.py`, `tests/test_rea.py`, `tests/test_sync_rea.py`, `tests/test_swarm.py`, `tests/test_github_scout.py`, `tests/test_self_upgrade.py`, `tests/test_config.py`
  - `tests/test_sync_manager.py` (Phase 11 PC client offline queue + conflict resolution)
  - `tests/test_galaxy.py` (Neural Galaxy graph, nodes, edges, activity events, sync)
  - `tests/test_second_brain.py` (Folder indexer, content extraction, search, exclusion rules)
  - `tests/test_agents_reflex.py` (Reflex router + Multi-Agent Coordinator + Reviewer)
  - `tests/test_vision_safety.py` (Vision agent, OCR wrapper, camera gating, STOP kill switch)
  - `tests/test_rea_research.py` (REA runtime client, classifier, evidence, reconstruction, feature adoption)
  - `tests/test_integrations_focus.py` (Tool registry, Calendar/Telegram/Emergency/Telephony adapters, Focus Mode)
  - `tests/test_android_structure.py` (Android companion manifest, API contract alignment, asset verification)

## Android Build Verification (2026-12-08)
- `android/VERONIKA-Companion/scripts/build-android.ps1` exits 0 with JDK 25 (Android Studio JBR) and SDK `platforms;android-35` + `build-tools;35.0.0`.
- `apksigner verify` exit 0 (cert `CN=VERONIKA Local Dev`), `aapt2 dump badging` shows `com.veronika.companion` versionCode 1 / versionName 1.0.0, minSdk 26, target 35.
- Android companion is deferred ("Coming Soon") — on-device sync testing is not part of this PC-only release.

## PC Executable Verification (2026-12-08)
- `scripts/build-pc.ps1` / `PyInstaller VERONIKA.spec` exit 0; `dist\VERONIKA\VERONIKA.exe` (~20 MB exe, portable folder).
- Smoke test: window opens (`VERONIKA AI v1.0.0`, responsive), main window initializes, orb bridge listens on `127.0.0.1:3000` and `127.0.0.1:8766`; phone sync port `8765` is intentionally closed.
- Bundled assets verified from the frozen exe: `GET /` → 200 (orb), `GET /galaxy` → 200, `GET /galaxy/galaxy.js` → 200.
