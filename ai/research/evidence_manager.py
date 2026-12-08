"""Evidence management separating observed facts, inferences, unknowns, and limitations."""
from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List


@dataclass
class EvidenceRecord:
    evidence_id: str
    target: str
    target_kind: str
    observed_facts: List[str] = field(default_factory=list)
    inferences: List[str] = field(default_factory=list)
    unknowns: List[str] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)
    artifacts: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict:
        return {
            "evidence_id": self.evidence_id,
            "target": self.target,
            "target_kind": self.target_kind,
            "observed_facts": self.observed_facts,
            "inferences": self.inferences,
            "unknowns": self.unknowns,
            "limitations": self.limitations,
            "artifacts": self.artifacts,
            "created_at": self.created_at,
        }


class EvidenceManager:
    """Creates canonical provenance-tagged evidence records (never fabricates source recovery)."""

    def create_record(
        self,
        target: str,
        target_kind: str,
        observed_facts: List[str],
        inferences: List[str] | None = None,
        unknowns: List[str] | None = None,
        limitations: List[str] | None = None,
        artifacts: Dict[str, Any] | None = None,
    ) -> EvidenceRecord:
        digest = hashlib.sha256(f"{target}:{uuid.uuid4().hex}".encode("utf-8")).hexdigest()[:16]
        return EvidenceRecord(
            evidence_id=f"ev-{digest}",
            target=target,
            target_kind=target_kind,
            observed_facts=list(observed_facts),
            inferences=list(inferences or []),
            unknowns=list(unknowns or []),
            limitations=list(limitations or []),
            artifacts=dict(artifacts or {}),
        )
