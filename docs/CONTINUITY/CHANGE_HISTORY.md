# VERONIKA — Change History

| Date | Phase / Slice | Summary |
|---|---|---|
| 2026-11-04 | Phases 0–4 | Source audit, core security fixes (H-1..H-5), multi-provider real SSE streaming, FRIDAY/Companion/ULTRON personas, Model Scout |
| 2026-11-06 | Phase 5 | Voice engine: thread-safe mic recording, Vosk en-US + hi-IN offline STT, cloud privacy gate, barge-in, wake-word fixes |
| 2026-11-18 | Phases 7–8 | Categorized SQLite memory + semantic search + Memory panel; TerminalManager, GitManager, L1-L4 PermissionLevels (H-4), SelfCorrector, TaskOrchestrator |
| 2026-11-23 | Phase 9 & 11 Backend | FastAPI sync API (`server/sync_api.py`), PBKDF2+JWT auth (`server/auth.py`), migrations v1-v9 (`server/db_migrations.py`), WS isolation, chat/memory/task sync endpoints; 556 tests passing |
| 2026-11-27 | Continuity & Build Sprint | Resume audit reconciled; `.veronika/` checkpoints, `MASTER_REQUIREMENTS_INDEX.md`, and `docs/CONTINUITY/` established; starting Phase 11 PC sync client, Neural Galaxy + Second Brain + H.O.L.O Hands, Multi-Agent + Reflex, REA + Integrations, Android Companion, and Phase 14 hardening |
| 2026-12-08 | Phase 10 APK Build | Installed SDK platform-35 + build-tools 35.0.0 via new `android sdk` CLI; built, signed and verified `VERONIKA-Companion-debug.apk` with JDK 25 (Android Studio JBR); fixed manifest `package` attribute, added aapt2 version flags, and added exit-code guards to `build-android.ps1`; full suite `580 passed, 2 skipped` |
| 2026-12-08 | PC-Only Release Build | Installed all runtime deps; added `VERONIKA.spec` + `scripts/build-pc.ps1`; fixed `MainWindow` init-order crash (`chat_panel` before `_setup_ui`); compiled and smoke-tested `dist\VERONIKA\VERONIKA.exe`; Android companion marked Coming Soon with `ANDROID_COMPANION_AVAILABLE = False`; README updated |
