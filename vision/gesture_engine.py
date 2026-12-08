"""VERONIKA AI — Python Gesture Engine (H.O.L.O Hands Server-Side Validator & Classifier)."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass
class GestureEvent:
    gesture: str
    confidence: float
    point: Optional[Tuple[float, float]] = None
    distance: Optional[float] = None
    safe_for_critical_action: bool = False


class GestureEngine:
    """Validates 21-point hand landmarks with smoothing, confidence gating, and cooldowns."""

    SUPPORTED_GESTURES = (
        "PINCH",
        "GRAB_MOVE",
        "DOUBLE_PINCH",
        "RELEASE",
        "TWO_HAND_PINCH",
        "FLICK",
        "PEACE_RESET",
        "TWO_HAND_GRID",
        "PALM_HOVER",
        "PROXIMITY",
    )

    def __init__(self, confidence_threshold: float = 0.70, cooldown_seconds: float = 0.45):
        self.confidence_threshold = confidence_threshold
        self.cooldown_seconds = cooldown_seconds
        self._last_trigger: Dict[str, float] = {}
        self._is_pinching = False
        self._last_pinch_ts = 0.0
        self._smoothed: Optional[Tuple[float, float]] = None

    def _cooldown_ok(self, gesture: str) -> bool:
        now = time.monotonic()
        prev = self._last_trigger.get(gesture, 0.0)
        if now - prev < self.cooldown_seconds:
            return False
        self._last_trigger[gesture] = now
        return True

    def smooth(self, x: float, y: float, alpha: float = 0.4) -> Tuple[float, float]:
        if self._smoothed is None:
            self._smoothed = (x, y)
        else:
            sx = self._smoothed[0] * (1 - alpha) + x * alpha
            sy = self._smoothed[1] * (1 - alpha) + y * alpha
            self._smoothed = (sx, sy)
        return self._smoothed

    def classify(
        self,
        hands: List[List[Tuple[float, float]]],
        confidence: float = 1.0,
    ) -> Optional[GestureEvent]:
        """Classify 1 or 2 hands (each 21 (x,y) landmarks). Critical actions are always blocked from gesture-only triggers."""
        if not hands or confidence < self.confidence_threshold:
            return None

        if len(hands) >= 2:
            h1, h2 = hands[0], hands[1]
            if self._is_pinch(h1) and self._is_pinch(h2):
                dist = math.hypot(h1[8][0] - h2[8][0], h1[8][1] - h2[8][1])
                return GestureEvent("TWO_HAND_PINCH", confidence, distance=round(dist, 4))
            if self._is_open_palm(h1) and self._is_open_palm(h2) and self._cooldown_ok("TWO_HAND_GRID"):
                return GestureEvent("TWO_HAND_GRID", confidence)

        lm = hands[0]
        if len(lm) < 21:
            return None

        if self._is_peace_sign(lm) and self._cooldown_ok("PEACE_RESET"):
            return GestureEvent("PEACE_RESET", confidence)

        pos = self.smooth(1.0 - lm[8][0], lm[8][1])
        pinch = self._is_pinch(lm)
        if pinch and not self._is_pinching:
            self._is_pinching = True
            now = time.monotonic()
            if now - self._last_pinch_ts < 0.42 and self._cooldown_ok("DOUBLE_PINCH"):
                self._last_pinch_ts = 0.0
                return GestureEvent("DOUBLE_PINCH", confidence, point=pos)
            self._last_pinch_ts = now
            return GestureEvent("PINCH", confidence, point=pos)

        if pinch and self._is_pinching:
            return GestureEvent("GRAB_MOVE", confidence, point=pos)

        if not pinch and self._is_pinching:
            self._is_pinching = False
            return GestureEvent("RELEASE", confidence, point=pos)

        if self._is_open_palm(lm):
            return GestureEvent("PALM_HOVER", confidence, point=pos)

        return GestureEvent("PROXIMITY", confidence, point=pos)

    @staticmethod
    def _scale(lm: List[Tuple[float, float]]) -> float:
        return max(0.05, math.hypot(lm[0][0] - lm[9][0], lm[0][1] - lm[9][1]))

    @classmethod
    def _is_pinch(cls, lm: List[Tuple[float, float]]) -> bool:
        return math.hypot(lm[4][0] - lm[8][0], lm[4][1] - lm[8][1]) / cls._scale(lm) < 0.34

    @staticmethod
    def _is_peace_sign(lm: List[Tuple[float, float]]) -> bool:
        return lm[8][1] < lm[6][1] and lm[12][1] < lm[10][1] and lm[16][1] > lm[14][1] and lm[20][1] > lm[18][1]

    @staticmethod
    def _is_open_palm(lm: List[Tuple[float, float]]) -> bool:
        return lm[8][1] < lm[6][1] and lm[12][1] < lm[10][1] and lm[16][1] < lm[14][1] and lm[20][1] < lm[18][1]
