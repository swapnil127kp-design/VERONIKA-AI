# VERONIKA — Architecture Decisions

**Last Updated:** 2026-11-27

## ADR-001: Preserve Existing PySide6 + FastAPI + SQLite Core
- **Context:** `VERONIKA` already has a working PySide6 desktop shell (`ui/main_window.py`), SQLite WAL database (`memory/database.py` + `server/db_migrations.py` schema v9), and FastAPI sync server (`server/sync_api.py`).
- **Decision:** Extend these layers rather than rewriting from scratch. Keep `server/sync_api.py` as the canonical cross-device sync API and `memory/database.py` as the local desktop store.

## ADR-002: Hybrid Native Android Shell + Bundled WebView UI (Adapted from MYRAA + Part 7)
- **Context:** JARVIS Part 7 lacks Kotlin application source files (`JarvisApp.kt` references 12+ missing classes), whereas `MYRAA MOBILE/mayra android` provides a verified MIT-licensed Java + hardened WebView + Keystore + `build-android.ps1` architecture and Part 7 provides `orb.html`, `three.min.js`, HUD, and Liquid-Glass drawables/themes.
- **Decision:** Build `android/VERONIKA-Companion/` with dual build support (Gradle `build.gradle.kts` AND standalone `scripts/build-android.ps1`), using native Android Keystore security, SQLite offline sync queue, WebSocket `/ws/sync` client, and salvaged Part 7 `orb.html`/`three.min.js` + responsive Neural Galaxy view. Never copy MYRAA's Evelyn PMX model or branding.

## ADR-003: Real Data-Driven Neural Galaxy Graph Engine
- **Context:** Directive requires every visible node to represent a real indexed file, project, task, agent, model, automation, memory, device, or authorized business workspace—never fake nodes.
- **Decision:** Implement `ai/galaxy/` backed by SQLite graph tables (`galaxy_nodes`, `galaxy_edges`, `galaxy_activity_events`) plus live sync from `MemoryManager`, `ProviderManager`, `ActionRegistry`, `SecondBrainIndexer`, and `ReaManager`. Render via Three.js (`ui/assets/galaxy/`) with WebSocket live updates (`ui/ultron_bridge.py`) and a lightweight 2D Canvas fallback + reduced-motion toggle.

## ADR-004: Free-First & Explicit Paid Provider Adapters
- **Context:** Paid services (Retell AI, Twilio, ElevenLabs, Deepgram, premium LLMs) must be architecturally supported without ever silently activating paid usage.
- **Decision:** Classify every provider/integration as `free`, `local`, or `paid`. Paid adapters default to `enabled=False` / `PAID_ACCESS_REQUIRED` and require explicit credentials and owner opt-in.

## ADR-005: Separate Development-Time REA and Runtime REA
- **Context:** Coding agents may use `rea-agents` during development, while VERONIKA itself needs a runtime `ai/research/` subsystem gated by `security/investigation_permissions.py`.
- **Decision:** Keep runtime REA calls isolated in `ai/research/rea_client.py` with explicit target classification, approved directory/target checks, evidence provenance, and honest unavailable/limitation reporting.
