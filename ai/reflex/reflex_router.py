"""Optional Reflex Intelligence Router (toggleable pre-routing layer)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ai.reflex.confidence_manager import ConfidenceAssessment, ConfidenceManager
from ai.reflex.intent_classifier import IntentCategory, IntentClassification, IntentClassifier


@dataclass
class ReflexDecision:
    bypassed: bool
    classification: IntentClassification
    confidence: ConfidenceAssessment
    recommended_route: str  # "stop" | "brain_switch" | "galaxy" | "second_brain" | "memory" | "agents" | "fast_llm"
    preferred_tier: str     # "none" | "lightweight" | "strong"


class ReflexRouter:
    """Evaluates user requests quickly before invoking heavy multi-agent/LLM pipelines."""

    def __init__(self, enabled: bool = True, threshold: float = 0.70):
        self.enabled = enabled
        self.classifier = IntentClassifier()
        self.confidence = ConfidenceManager(threshold=threshold)

    def route(self, text: str) -> ReflexDecision:
        cls = self.classifier.classify(text)
        conf = self.confidence.assess(cls)

        if not self.enabled:
            return ReflexDecision(
                bypassed=True,
                classification=cls,
                confidence=conf,
                recommended_route="agents",
                preferred_tier="strong",
            )

        route_map = {
            IntentCategory.EMERGENCY_STOP: ("stop", "none"),
            IntentCategory.BRAIN_SWITCH: ("brain_switch", "none"),
            IntentCategory.GALAXY_NAV: ("galaxy", "lightweight"),
            IntentCategory.SECOND_BRAIN: ("second_brain", "lightweight"),
            IntentCategory.MEMORY_QUERY: ("memory", "lightweight"),
            IntentCategory.DESTRUCTIVE_GUARD: ("agents", "strong"),
            IntentCategory.CODE_TASK: ("agents", "strong"),
            IntentCategory.RESEARCH_REA: ("agents", "strong"),
            IntentCategory.VISION_TASK: ("agents", "strong"),
            IntentCategory.CALENDAR_TASK: ("agents", "lightweight"),
            IntentCategory.AUTOMATION_TASK: ("agents", "lightweight"),
            IntentCategory.GENERAL_CHAT: ("fast_llm" if conf.reliable else "agents", "lightweight" if conf.reliable else "strong"),
        }
        route_name, tier = route_map.get(cls.category, ("agents", "strong"))
        return ReflexDecision(
            bypassed=False,
            classification=cls,
            confidence=conf,
            recommended_route=route_name,
            preferred_tier=tier,
        )
