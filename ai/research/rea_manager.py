"""VERONIKA AI — Runtime REA Investigation Coordinator."""
from __future__ import annotations

import urllib.request
from pathlib import Path
from typing import Dict, Optional

from ai.research.behavior_analyzer import BehaviorAnalyzer
from ai.research.evidence_manager import EvidenceManager
from ai.research.rea_client import ReaClient
from ai.research.reconstruction_engine import (
    FeatureMapper,
    InvestigationPlanner,
    LicenseChecker,
    ReconstructionEngine,
    VerificationEngine,
)
from ai.research.target_classifier import TargetClassifier, TargetKind
from memory.research_memory import ResearchMemory
from security.investigation_permissions import InvestigationPermissions


class ReaManager:
    """Orchestrates permission-checked target investigation, evidence collection, and teardown reports."""

    def __init__(
        self,
        permissions: Optional[InvestigationPermissions] = None,
        research_memory: Optional[ResearchMemory] = None,
    ):
        self.permissions = permissions or InvestigationPermissions()
        self.memory = research_memory or ResearchMemory()
        self.classifier = TargetClassifier()
        self.planner = InvestigationPlanner()
        self.rea_client = ReaClient()
        self.analyzer = BehaviorAnalyzer()
        self.evidence = EvidenceManager()
        self.mapper = FeatureMapper()
        self.licenses = LicenseChecker()
        self.reconstructor = ReconstructionEngine()
        self.verifier = VerificationEngine()

    def investigate(self, target: str, owner_authorized: bool = True) -> Dict[str, object]:
        allowed, reason = self.permissions.validate_target(target, owner_authorized=owner_authorized)
        if not allowed:
            return {"success": False, "error": reason}

        cls = self.classifier.classify(target)
        plan = self.planner.create_plan(cls)

        observed = [f"Classified target as {cls.kind.value} ({cls.recommended_method})"]
        inferences = []
        unknowns = []
        limitations = []
        artifacts: Dict[str, object] = {}

        # Optional official rea-agents CLI invocation (never fabricated)
        rea_status = self.rea_client.get_status()
        if rea_status.installed:
            rea_res = self.rea_client.analyze_target(target)
            artifacts["rea_cli"] = rea_res
            if rea_res.get("executed"):
                observed.append("rea-agents CLI analysis completed.")
        else:
            limitations.append(rea_status.notes)

        p = Path(target)
        if cls.kind == TargetKind.JAVASCRIPT_ELECTRON and p.is_dir():
            res = self.analyzer.analyze_javascript_or_web_dir(p)
            artifacts.update(res)
            observed.extend(res.get("observed_facts", []))
            artifacts["license"] = self.licenses.inspect_directory(p)
        elif cls.kind == TargetKind.ANDROID_APK and p.is_file():
            res = self.analyzer.analyze_apk(p)
            artifacts.update(res)
            observed.append(f"APK archive has {res.get('entry_count', 0)} entries, manifest={res.get('has_android_manifest')}")
            limitations.extend(res.get("limitations", []))
        elif cls.kind == TargetKind.WEBSITE:
            try:
                req = urllib.request.Request(target, headers={"User-Agent": "VERONIKA-REA/1.0"})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    html = resp.read(200_000).decode("utf-8", errors="replace")
                res = self.analyzer.analyze_html_snippet(html)
                artifacts.update(res)
                observed.append(f"Fetched {len(html)} chars of HTML; detected {res.get('detected_technologies')}")
            except Exception as exc:
                unknowns.append(f"Live HTTP fetch unavailable: {exc}")
        elif cls.kind == TargetKind.NATIVE_BINARY:
            unknowns.append("Binary internals unknown without decompiler provider (Ghidra/Hopper/IDA).")
        elif p.is_dir():
            artifacts["license"] = self.licenses.inspect_directory(p)
            files = [str(f.relative_to(p)) for f in list(p.rglob("*"))[:60] if f.is_file()]
            artifacts["sample_files"] = files
            observed.append(f"Indexed {len(files)} sample source files statically.")

        ev = self.evidence.create_record(
            target=target,
            target_kind=cls.kind.value,
            observed_facts=observed,
            inferences=inferences,
            unknowns=unknowns,
            limitations=limitations,
            artifacts=artifacts,
        )
        mapped = self.mapper.map_features(artifacts)
        report = {
            "plan": {"steps": plan.steps, "requires_approval": plan.requires_approval},
            "evidence": ev.to_dict(),
            "mapped_features": mapped,
        }
        summary = f"Teardown of {target} ({cls.kind.value}): {len(observed)} observed fact(s), {len(mapped)} mapped feature(s)."
        self.memory.save_report(ev.evidence_id, target, cls.kind.value, summary, report)
        return {"success": True, "summary": summary, **report}
