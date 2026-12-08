"""Investigation planner, feature mapper, license checker, reconstruction & verification for REA."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from ai.research.target_classifier import TargetClassification, TargetKind


@dataclass
class InvestigationPlan:
    target: str
    target_kind: TargetKind
    steps: List[str] = field(default_factory=list)
    requires_approval: bool = False


class InvestigationPlanner:
    def create_plan(self, classification: TargetClassification) -> InvestigationPlan:
        steps = [
            "1. Verify owner authorization & path/URL boundaries",
            f"2. Classify target as {classification.kind.value}",
            f"3. Run {classification.recommended_method} (non-executing)",
            "4. Record observed facts, unknowns, and limitations as EvidenceRecord",
            "5. Persist teardown report into ResearchMemory / Second Brain",
        ]
        return InvestigationPlan(
            target=classification.target,
            target_kind=classification.kind,
            steps=steps,
            requires_approval=classification.requires_native_decompiler,
        )


class LicenseChecker:
    """Evaluates target licensing stance before recommending reuse vs clean-room reimplementation."""

    PERMISSIVE_KEYWORDS = ("mit license", "apache license", "bsd", "isc license", "tamcl")

    def inspect_directory(self, path: Path) -> Dict[str, object]:
        for name in ("LICENSE", "LICENSE.txt", "LICENSE.md", "COPYING"):
            candidate = path / name
            if candidate.exists() and candidate.is_file():
                text = candidate.read_text(encoding="utf-8", errors="replace")[:4000]
                low = text.lower()
                permissive = any(kw in low for kw in self.PERMISSIVE_KEYWORDS)
                return {
                    "license_file": str(candidate),
                    "permissive_detected": permissive,
                    "recommendation": "reuse_or_adapt_with_attribution" if permissive else "clean_room_pattern_only",
                }
        return {
            "license_file": None,
            "permissive_detected": False,
            "recommendation": "clean_room_pattern_only",
        }


class FeatureMapper:
    """Maps discovered technologies/behaviors to VERONIKA target modules."""

    TECH_TO_MODULE = {
        "Three.js": "ui/assets/galaxy/",
        "MediaPipe": "ui/holo_hands/ + vision/gesture_engine.py",
        "WebSocket": "ui/ultron_bridge.py / server/sync_api.py",
        "React": "ui/assets/ultron/ / ui/assets/galaxy/",
        "Next.js": "ui/assets/ultron/",
    }

    def map_features(self, artifacts: Dict[str, Any]) -> List[dict]:
        mapped: List[dict] = []
        for tech in artifacts.get("detected_technologies", []):
            mapped.append({
                "capability": tech,
                "target_module": self.TECH_TO_MODULE.get(tech, "ai/integrations/"),
                "strategy": "original_compatible_implementation",
            })
        return mapped


class ReconstructionEngine:
    """Builds clean-room feature reconstruction blueprints from evidence (never copies proprietary code)."""

    def build_blueprint(
        self,
        feature_name: str,
        evidence: dict,
        mapped_modules: List[dict],
        target_dir: Optional[Path] = None,
    ) -> Dict[str, object]:
        blueprint = {
            "feature_name": feature_name,
            "evidence_id": evidence.get("evidence_id"),
            "observed_facts": evidence.get("observed_facts", []),
            "limitations": evidence.get("limitations", []),
            "target_modules": mapped_modules,
            "clean_room_notice": "Original compatible implementation derived from observed behavior only.",
            "scaffold_files": [],
        }
        if target_dir is not None:
            target_dir.mkdir(parents=True, exist_ok=True)
            bp_file = target_dir / "reconstruction_blueprint.json"
            bp_file.write_text(json.dumps(blueprint, indent=2), encoding="utf-8")
            blueprint["scaffold_files"].append(str(bp_file))
        return blueprint


class VerificationEngine:
    """Runs verification checks on reconstructed modules before promotion."""

    def verify_workspace(self, workspace: Path, test_command: Optional[List[str]] = None) -> Dict[str, object]:
        if not workspace.exists():
            return {"passed": False, "reason": "Workspace missing"}
        if test_command:
            import subprocess
            proc = subprocess.run(
                test_command,
                cwd=str(workspace),
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            return {
                "passed": proc.returncode == 0,
                "exit_code": proc.returncode,
                "stdout": proc.stdout[-2000:],
                "stderr": proc.stderr[-1000:],
            }
        # Basic structural check if no command supplied
        has_files = any(workspace.rglob("*"))
        return {"passed": has_files, "exit_code": 0 if has_files else 1, "stdout": "Structural check OK"}
