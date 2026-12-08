"""VERONIKA AI — Permission-Gated Camera Vision & Screen Watcher."""
from __future__ import annotations

import logging
from typing import Optional, Tuple

from vision.screenshot_capture import ScreenshotCapture

logger = logging.getLogger(__name__)


class CameraVision:
    """Explicit-permission webcam frame capture (never activates silently)."""

    def __init__(self):
        self.enabled: bool = False
        self._cap = None

    @property
    def is_active(self) -> bool:
        return self.enabled

    def enable(self, user_permitted: bool) -> bool:
        if not user_permitted:
            logger.warning("CameraVision denied: explicit user permission required.")
            return False
        self.enabled = True
        return True

    def disable(self) -> None:
        self.enabled = False
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None

    def capture_frame_bytes(self, device_index: int = 0) -> Optional[Tuple[bytes, str]]:
        if not self.enabled:
            logger.warning("CameraVision blocked capture: camera not enabled by owner.")
            return None
        try:
            import cv2  # type: ignore
        except ImportError:
            logger.info("OpenCV (cv2) not installed; camera capture unavailable.")
            return None

        cap = cv2.VideoCapture(device_index)
        try:
            ok, frame = cap.read()
            if not ok:
                return None
            ok_enc, buf = cv2.imencode(".png", frame)
            if not ok_enc:
                return None
            return buf.tobytes(), "image/png"
        finally:
            cap.release()


class ScreenWatcher:
    """Permission-gated screen watching with explicit indicator and instant stop."""

    def __init__(self, capture: Optional[ScreenshotCapture] = None):
        self.capture = capture or ScreenshotCapture()
        self.watching: bool = False
        self.permitted: bool = False

    def start_watching(self, user_permitted: bool) -> bool:
        if not user_permitted:
            return False
        self.permitted = True
        self.watching = True
        return True

    def stop_watching(self) -> None:
        self.watching = False
        self.permitted = False

    def capture_current_frame(self, monitor: int = 0) -> Optional[Tuple[bytes, str]]:
        if not (self.watching and self.permitted):
            return None
        return self.capture.capture_to_bytes(monitor=monitor)
