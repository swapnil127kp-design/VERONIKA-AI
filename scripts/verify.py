"""VERONIKA AI — System Verification Script (Phase 14)."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    modules = [
        "app.config",
        "ai.provider_manager",
        "ai.persona_manager",
        "ai.model_scout",
        "ai.galaxy",
        "ai.second_brain",
        "ai.reflex",
        "ai.agents",
        "ai.research",
        "ai.integrations",
        "ai.focus",
        "ai.feature_adoption_manager",
        "automation.safety_controls",
        "memory.sync_manager",
        "memory.research_memory",
        "security",
        "vision",
        "server.sync_api",
        "ui.ultron_bridge",
    ]
    for mod in modules:
        importlib.import_module(mod)
        print(f"[OK] import {mod}")

    required_docs = [
        "docs/MASTER_REQUIREMENTS_INDEX.md",
        "docs/RESOURCE_INTEGRATION_MAP.md",
        "docs/SETUP.md",
        "docs/API_REFERENCE.md",
        "docs/ANDROID_SETUP.md",
        "docs/REA_INTEGRATION.md",
        "docs/CONTINUITY/COMPLETE_FEATURE_COVERAGE.md",
        "docs/CONTINUITY/CURRENT_DEVELOPMENT_STATUS.md",
        "docs/CONTINUITY/KNOWN_BUGS_AND_BLOCKERS.md",
        ".veronika/last_checkpoint.json",
    ]
    for rel in required_docs:
        p = ROOT / rel
        if not p.exists():
            print(f"[MISSING] {rel}")
            return 1
        print(f"[OK] doc {rel}")

    print("VERONIKA verification checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
