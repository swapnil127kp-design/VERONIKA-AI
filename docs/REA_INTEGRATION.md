# VERONIKA — Runtime REA Integration Guide

## Separation of Environments
- **Development-time REA** (used by external coding agents via `npx rea-agents`) stays strictly separate from VERONIKA's runtime Python modules.
- **Runtime REA** lives in `ai/research/` + `security/investigation_permissions.py` + `memory/research_memory.py`.

## Modules
- `ai/research/target_classifier.py` — classifies Website, JS/Electron, Android APK, .NET, Native Binary, Python Source, Archive.
- `ai/research/rea_client.py` — invokes `rea` CLI when installed (`npm install -g rea-agents`); reports honest `rea_available=False` when absent without fabricating output.
- `ai/research/behavior_analyzer.py` — non-executing static inspection for JS/Three.js/WebSocket/React/Next.js/MediaPipe projects, HTML snippets, and APK ZIP containers.
- `ai/research/evidence_manager.py` — stores `observed_facts`, `inferences`, `unknowns`, and `limitations` with SHA-256 provenance IDs.
- `ai/research/reconstruction_engine.py` — clean-room blueprint builder, license checker, feature mapper, and workspace verification engine.
- `ai/feature_adoption_manager.py` — enforces `test_passed=True` and `owner_approved=True` before transitioning a capability to `AVAILABLE`.
