"""Calibrated confidence evaluation for Reflex routing."""
from __future__ import annotations

from dataclasses import dataclass

from ai.reflex.intent_classifier import IntentCategory, IntentClassification


@dataclass
class ConfidenceAssessment:
    calibrated_score: float
    reliable: bool
    needs_clarification: bool
    escalate_to_main_model: bool
    reason: str


class ConfidenceManager:
    """Applies conservative thresholds so Reflex never sacrifices accuracy or safety."""

    def __init__(self, threshold: float = 0.70):
        self.threshold = threshold

    def assess(self, classification: IntentClassification) -> ConfidenceAssessment:
        score = max(0.0, min(1.0, classification.raw_confidence))
        if not classification.input_complete:
            score *= 0.6

        if classification.is_destructive:
            return ConfidenceAssessment(
                calibrated_score=round(score, 3),
                reliable=True,
                needs_clarification=True,
                escalate_to_main_model=True,
                reason="Potentially destructive command requires explicit approval",
            )

        if classification.category == IntentCategory.EMERGENCY_STOP:
            return ConfidenceAssessment(
                calibrated_score=round(score, 3),
                reliable=True,
                needs_clarification=False,
                escalate_to_main_model=False,
                reason="Immediate safety stop recognized",
            )

        reliable = score >= self.threshold
        return ConfidenceAssessment(
            calibrated_score=round(score, 3),
            reliable=reliable,
            needs_clarification=not classification.input_complete,
            escalate_to_main_model=not reliable or classification.category in (
                IntentCategory.CODE_TASK,
                IntentCategory.RESEARCH_REA,
                IntentCategory.GENERAL_CHAT,
            ),
            reason="Confidence above threshold" if reliable else "Low confidence — escalate to main reasoning model",
        )
