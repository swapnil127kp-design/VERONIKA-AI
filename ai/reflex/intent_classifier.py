"""Fast deterministic + heuristic intent classifier for Reflex Intelligence."""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from automation.safety_controls import GlobalStopController


class IntentCategory(str, Enum):
    EMERGENCY_STOP = "emergency_stop"
    BRAIN_SWITCH = "brain_switch"
    GALAXY_NAV = "galaxy_nav"
    SECOND_BRAIN = "second_brain"
    DESTRUCTIVE_GUARD = "destructive_guard"
    CODE_TASK = "code_task"
    VISION_TASK = "vision_task"
    RESEARCH_REA = "research_rea"
    AUTOMATION_TASK = "automation_task"
    CALENDAR_TASK = "calendar_task"
    MEMORY_QUERY = "memory_query"
    GENERAL_CHAT = "general_chat"


@dataclass
class IntentClassification:
    category: IntentCategory
    addressed_to_veronika: bool
    input_complete: bool
    is_destructive: bool
    raw_confidence: float
    extracted_target: Optional[str] = None


class IntentClassifier:
    """Fast rule-based pre-classifier prior to invoking expensive LLMs."""

    _DESTRUCTIVE = re.compile(
        r"\b(rm\s+-rf|del\s+/s|format\s+[a-z]:|drop\s+table|delete\s+all|shutdown|wipe|factory\s+reset)\b",
        re.IGNORECASE,
    )
    _BRAIN_SWITCH = re.compile(
        r"(?:switch(?:\s+your)?\s+brain\s+to|use\s+model|switch\s+provider\s+to)\s+([a-z0-9_\-\.]+)",
        re.IGNORECASE,
    )
    _GALAXY = re.compile(
        r"\b(project\s+galaxy|neural\s+galaxy|zoom\s+into|show\s+(?:my\s+)?(?:coding\s+projects|active\s+automations|connections?))\b",
        re.IGNORECASE,
    )
    _SECOND_BRAIN = re.compile(
        r"\b(second\s+brain|find\s+files|search\s+files|information\s+nikalo|indexed\s+documents?)\b",
        re.IGNORECASE,
    )
    _MEMORY = re.compile(
        r"\b(remember\s+this|what\s+were\s+we\s+working|what\s+do\s+you\s+remember|summarize\s+our\s+last|forget\s+this|kis\s+project)\b",
        re.IGNORECASE,
    )
    _REA = re.compile(
        r"\b(reverse\s+engineer|investigate\s+this\s+(?:app|application|website|apk|binary)|teardown|rea\b)\b",
        re.IGNORECASE,
    )
    _CODE = re.compile(
        r"\b(code|implement|debug|fix\s+error|refactor|unit\s+test|pytest|python|typescript|traceback|syntax)\b",
        re.IGNORECASE,
    )
    _VISION = re.compile(
        r"\b(screenshot|screen\s+watch|on\s+my\s+screen|camera|what\s+do\s+you\s+see|ocr)\b",
        re.IGNORECASE,
    )
    _CALENDAR = re.compile(
        r"\b(calendar|schedule\s+meeting|meeting\s+schedule|availability|appointment)\b",
        re.IGNORECASE,
    )
    _AUTO = re.compile(
        r"\b(open\s+app|start\s+server|run\s+command|terminal|git\s+status|launch\s+)\b",
        re.IGNORECASE,
    )

    def classify(self, text: str) -> IntentClassification:
        cleaned = (text or "").strip()
        addressed = "veronika" in cleaned.lower() or "friday" in cleaned.lower() or "ultron" in cleaned.lower()
        complete = len(cleaned) >= 2 and not cleaned.endswith(("...", ","))

        if GlobalStopController.is_stop_command(cleaned):
            return IntentClassification(IntentCategory.EMERGENCY_STOP, True, True, False, 0.99)

        brain_m = self._BRAIN_SWITCH.search(cleaned)
        if brain_m:
            return IntentClassification(
                IntentCategory.BRAIN_SWITCH, addressed, complete, False, 0.95, extracted_target=brain_m.group(1)
            )

        if self._DESTRUCTIVE.search(cleaned):
            return IntentClassification(IntentCategory.DESTRUCTIVE_GUARD, addressed, complete, True, 0.93)

        for pattern, cat, conf in (
            (self._REA, IntentCategory.RESEARCH_REA, 0.88),
            (self._GALAXY, IntentCategory.GALAXY_NAV, 0.87),
            (self._SECOND_BRAIN, IntentCategory.SECOND_BRAIN, 0.85),
            (self._MEMORY, IntentCategory.MEMORY_QUERY, 0.85),
            (self._CALENDAR, IntentCategory.CALENDAR_TASK, 0.84),
            (self._VISION, IntentCategory.VISION_TASK, 0.84),
            (self._CODE, IntentCategory.CODE_TASK, 0.82),
            (self._AUTO, IntentCategory.AUTOMATION_TASK, 0.80),
        ):
            if pattern.search(cleaned):
                return IntentClassification(cat, addressed, complete, False, conf)

        return IntentClassification(IntentCategory.GENERAL_CHAT, addressed, complete, False, 0.55)
