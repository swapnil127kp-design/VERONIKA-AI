"""
VERONIKA AI — Global Safety Controls & STOP Kill Switch

Provides an immediate global cancellation bus for voice ("Veronika, stop",
"Take control back"), UI, and remote requests to halt active automation,
desktop computer-use, and speech playback safely.
"""
from __future__ import annotations

import logging
import re
import threading
from datetime import datetime, timezone
from typing import Callable, List

logger = logging.getLogger(__name__)

_STOP_PHRASES = re.compile(
    r"\b(veronika[, ]+stop|stop automation|take (the )?control back|emergency stop|halt everything|cancel all tasks)\b",
    re.IGNORECASE,
)


class GlobalStopController:
    """Thread-safe global emergency stop & automation pause controller."""

    _instance: "GlobalStopController | None" = None
    _inst_lock = threading.Lock()

    def __init__(self):
        self._lock = threading.Lock()
        self._halted = threading.Event()
        self._callbacks: List[Callable[[str], None]] = []
        self._history: List[dict] = []

    @classmethod
    def get_instance(cls) -> "GlobalStopController":
        with cls._inst_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    @property
    def is_halted(self) -> bool:
        return self._halted.is_set()

    @staticmethod
    def is_stop_command(text: str) -> bool:
        return bool(_STOP_PHRASES.search(text or ""))

    def register_stop_hook(self, callback: Callable[[str], None]) -> None:
        with self._lock:
            if callback not in self._callbacks:
                self._callbacks.append(callback)

    def trigger_stop(self, reason: str = "User requested STOP") -> dict:
        self._halted.set()
        entry = {
            "reason": reason,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "hooks_invoked": 0,
        }
        with self._lock:
            hooks = list(self._callbacks)
        for cb in hooks:
            try:
                cb(reason)
                entry["hooks_invoked"] += 1
            except Exception as exc:
                logger.warning("Stop hook error: %s", exc)
        with self._lock:
            self._history.append(entry)
        logger.warning("GLOBAL STOP triggered: %s", reason)
        return entry

    def reset(self) -> None:
        self._halted.clear()

    def get_history(self) -> List[dict]:
        with self._lock:
            return list(self._history)
