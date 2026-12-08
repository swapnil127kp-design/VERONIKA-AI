# VERONIKA MASTER REQUIREMENTS INDEX

**Owner:** Swapnil Kumar  
**Sources Consolidated:**
1. Original Master Directive (`PROJECT VERONIKA AI` §0–§28)
2. Additional Master Directive (`VERONIKA AUTONOMOUS RESEARCH, REVERSE ENGINEERING & SELF-EVOLUTION SYSTEM` §1–§16)
3. Additional Master Directive (`VERONIKA LIVING NEURAL GALAXY & H.O.L.O HANDS` §0–§18)
4. Ultimate Master Directive (`VERONIKA CONTINUITY ENGINE` §1–§15)
5. Ultimate Master Execution Directive (`BUILD VERONIKA AI USING ALL MASTER PROMPTS` §1–§13)
6. Reference Projects: `VERONIKA` (existing), `jarvis/Part 7`, `ultron`, `MYRAA MOBILE/mayra android`, `morluto/rea`
7. Video References: `84CkBM_jF4g` (REA), `zdnijkAbknA` (Advanced Jarvis), `wJ3CFmzMbtA` (H.O.L.O Hands)

---

## 1. Core Identity & Owner Profile
- **REQ-CORE-001**: Owner recognition (`Swapnil Kumar`, preferred address `Swapnil` / `Swapnil sir` / `Boss`, languages `Hindi`, `Hinglish`, `English`) stored in user profile & shared memory (`memory/`, `server/auth.py`).
- **REQ-CORE-002**: Single persistent female AI identity (`VERONIKA`) across Windows PC, Android, and all AI providers (`ai/persona_manager.py`, `ai/entity_manager.py`).
- **REQ-CORE-003**: Centralized configuration & secrets hygiene (`app/config.py`, `security/secrets_manager.py`).

## 2. Multi-Provider AI & Model Scout
- **REQ-AI-001**: Unified provider abstraction (`ai/provider_base.py`, `ai/provider_manager.py`) supporting OmniRoute (`127.0.0.1:20128/v1`), Gemini, Groq, OpenRouter, Hugging Face, Ollama, OpenAI, and extensible adapters.
- **REQ-AI-002**: Real token streaming, capability-aware routing, automatic failover, usage tracking, cancellation, timeouts, health checks.
- **REQ-AI-003**: Free-first policy (`free` / `local` / `paid` classification; never silently activate paid APIs).
- **REQ-AI-004**: Dynamic AI brain switching via voice/text (`"switch your brain to Gemini"`) preserving identity, memory, and conversation.
- **REQ-AI-005**: Model Scout (`ai/model_scout.py`) verifying official catalogues, free-tier eligibility, and proposing upgrades for manual approval.

## 3. Personality & Mode Engine
- **REQ-PERS-001**: FRIDAY (default, cyan `#00D2FF`), Supportive Companion (non-romantic, pink `#FF007F`), ULTRON (crimson `#FF1A1A`, sarcastic guardian, original robotic DSP voice).
- **REQ-PERS-002**: Personality isolation (switches voice/prompt/theme/greeting only; never alters identity, memory, security, or permissions).
- **REQ-PERS-003**: Configurable startup greeting toggle (no silent mic activation).

## 4. Multi-Agent & Reflex Intelligence
- **REQ-AGT-001**: Reflex Intelligence pre-router (`ai/reflex/`) for fast intent classification, safety pre-checks, calibrated confidence, and toggleable bypass.
- **REQ-AGT-002**: Specialized Multi-Agent Orchestration (`ai/agents/`): `CoordinatorAgent`, `CoderAgent`, `AutomationAgent`, `WebScoutAgent`, `VisionAgent`, `MemoryAgent`, `ReviewerAgent`, plus `SwarmCoordinator` with recursion caps and explicit I/O schemas.

## 5. Living Neural Galaxy & Second Brain
- **REQ-GAL-001**: Real data-driven graph model (`ai/galaxy/`): 9 node categories (`FILE`, `PROJECT`, `TASK`, `AUTOMATION`, `AGENT`, `MODEL`, `BUSINESS`, `MEMORY`, `DEVICE`) and 16 typed relationships (`CONTAINS`..`BLOCKED_BY`).
- **REQ-GAL-002**: Live activity visualization & particle data flow driven by real backend events (`ai/galaxy/activity_events.py`, `ui/ultron_bridge.py`).
- **REQ-GAL-003**: Second Brain (`ai/second_brain/`): owner-approved folder indexing (incremental, deleted-file cleanup, `.env`/secret exclusion), content extraction, summarization, natural-language & FTS5 search.
- **REQ-GAL-004**: Three.js Living Neural Galaxy UI (`ui/galaxy/`, `ui/assets/galaxy/`, `ui/assets/ultron/`) with interactive mouse/keyboard/voice controls, LOD/clustering, 2D fallback, reduced-motion mode, and personality/model themes.

## 6. H.O.L.O Hands Gesture System
- **REQ-HOLO-001**: MediaPipe webcam hand tracking (`ui/holo_hands/`, `vision/gesture_engine.py`) with explicit camera enable, visible active indicator, smoothing, confidence thresholds, and cooldowns.
- **REQ-HOLO-002**: 10 gestures: Pinch, Grab & Move, Double Pinch, Release, Two-Hand Pinch Zoom, Flick with inertia/bounce, Peace-Sign Reset, Two-Hand Grid Arrange, Palm Hover, Proximity Effect + Control Panel (ON/OFF, brightness, debug, reset, effects, retry) + mouse fallback.

## 7. Voice & Speech System
- **REQ-VOX-001**: Local offline STT (`voice/stt_vosk.py` en-US + hi-IN), privacy-gated cloud STT (`voice/speech_recognition.py`), RMS level metering (`voice/microphone.py`).
- **REQ-VOX-002**: TTS with per-persona voice profiles + ULTRON DSP chain (`voice/text_to_speech.py`), barge-in interruption (`voice/barge_in.py`), optional wake word (`voice/wake_word.py`).

## 8. Advanced PC Automation & Coding Engine
- **REQ-AUTO-001**: Permission-gated file operations (`automation/file_actions.py`), streaming terminal & Python execution (`automation/terminal_manager.py`), Git Manager with push approval (`automation/git_manager.py`).
- **REQ-AUTO-002**: Self-correction loop (`automation/self_corrector.py`), Task Orchestrator (`automation/task_orchestrator.py`), L1–L4 Permission Levels (`automation/permission_levels.py`).
- **REQ-AUTO-003**: Global STOP / Kill Switch (`automation/safety_controls.py` — `"Veronika, stop"`, `"Take control back"`).

## 9. Vision, Screen Watching & Computer Use
- **REQ-VIS-001**: Permission-gated screenshot capture (`vision/screenshot_capture.py`), screen watching (`ai/integrations/screen_agent.py`), on-demand local OCR (`vision/ocr_engine.py`), live camera vision (`vision/camera_vision.py`), and bounded computer use (`ai/integrations/computer_agent.py`) with visible indicator and instant stop.

## 10. REA Reverse Engineering & Controlled Self-Evolution
- **REQ-REA-001**: Development-time REA separation + Runtime REA subsystem (`ai/research/`): `rea_client.py`, `target_classifier.py`, `investigation_planner.py`, `evidence_manager.py`, `behavior_analyzer.py`, `feature_mapper.py`, `reconstruction_engine.py`, `verification_engine.py`, `license_checker.py`, `security/investigation_permissions.py`, `memory/research_memory.py`.
- **REQ-REA-002**: Feature Adoption Manager (`ai/feature_adoption_manager.py`) tracking `DISCOVERED -> ... -> AVAILABLE` (only marked `AVAILABLE` after passing tests).

## 11. Productivity, Integrations, Focus Mode & Future Paid Providers
- **REQ-INT-001**: External Tool Armory (`ai/integrations/tool_registry.py`): Calendar, Gmail, Telegram, GitHub, Notion, Drive/Sheets, Emergency Intelligence, Notifications, Telephony (Retell AI / Twilio marked `PAID_ACCESS_REQUIRED` behind clean provider adapters).
- **REQ-INT-002**: Focus Mode (`ai/focus/focus_manager.py`, `session_tracker.py`).

## 12. Cross-Device Backend, Sync & Android Companion
- **REQ-SYNC-001**: FastAPI backend (`server/sync_api.py`, `server/auth.py`, `server/db_migrations.py`): PBKDF2 + JWT auth, device registration/revocation, account-isolated WebSocket `/ws/sync`, REST `/api/chat`, `/api/memory`, `/api/tasks`, `/api/galaxy`, audit logs.
- **REQ-SYNC-002**: PC sync client (`memory/sync_manager.py`) with offline queue, idempotent retries, and 409 conflict resolution.
- **REQ-MOB-001**: Android Companion (`android/VERONIKA-Companion/`): Login, device auth, shared memory/chat/tasks/notifications, offline queue, personality switching, voice/TTS, remote PC task requests (risk-gated), responsive Neural Galaxy view.

## 13. Security, Continuity & Hardening
- **REQ-SEC-001**: L1–L4 permissions, secrets manager (`security/secrets_manager.py`), access control (`security/access_control.py`), audit logging (`security/audit_logger.py`), rate limiting & token denylist, HTTPS/WSS guidance.
- **REQ-CONT-001**: Persistent `.veronika/` checkpoints, `docs/CONTINUITY/` suite, `docs/FEATURE_COVERAGE_MATRIX.md`, zero-feature-loss tracking.
