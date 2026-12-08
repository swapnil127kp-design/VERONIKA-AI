"""Tests for Vision, Gesture Engine, ScreenWatcher, CameraVision, and Global STOP control."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ai.agents import AgentRequest, VisionAgent
from automation.safety_controls import GlobalStopController
from vision import CameraVision, GestureEngine, OCREngine, ScreenWatcher


def _make_hand(pinch=False, peace=False, open_palm=False):
    # 21 (x, y) landmarks in normalized [0..1]
    lm = [(0.5, 0.8)] * 21
    lm[0] = (0.5, 0.9)   # wrist
    lm[9] = (0.5, 0.6)   # middle MCP -> scale = 0.3
    lm[6] = (0.45, 0.5)
    lm[10] = (0.50, 0.5)
    lm[14] = (0.55, 0.5)
    lm[18] = (0.60, 0.5)

    if pinch:
        lm[4] = (0.45, 0.42)
        lm[8] = (0.46, 0.42)  # distance ~ 0.01 / 0.3 < 0.34
    elif peace:
        lm[4] = (0.35, 0.7)
        lm[8] = (0.45, 0.30)   # extended
        lm[12] = (0.50, 0.30)  # extended
        lm[16] = (0.55, 0.65)  # folded
        lm[20] = (0.60, 0.65)  # folded
    elif open_palm:
        lm[4] = (0.35, 0.6)
        lm[8] = (0.45, 0.30)
        lm[12] = (0.50, 0.30)
        lm[16] = (0.55, 0.30)
        lm[20] = (0.60, 0.30)
    return lm


def test_global_stop_controller_invokes_hooks_and_blocks_agents():
    ctrl = GlobalStopController()
    called = []
    ctrl.register_stop_hook(lambda r: called.append(r))

    assert GlobalStopController.is_stop_command("Veronika, stop")
    assert GlobalStopController.is_stop_command("Take control back")
    entry = ctrl.trigger_stop("Voice STOP")
    assert entry["hooks_invoked"] == 1
    assert ctrl.is_halted is True
    ctrl.reset()
    assert ctrl.is_halted is False


def test_gesture_engine_classifications_and_confidence_gate():
    ge = GestureEngine(confidence_threshold=0.70, cooldown_seconds=0.0)
    # Low confidence ignored
    assert ge.classify([_make_hand(pinch=True)], confidence=0.4) is None

    ev_pinch = ge.classify([_make_hand(pinch=True)], confidence=0.95)
    assert ev_pinch.gesture == "PINCH"
    assert ev_pinch.safe_for_critical_action is False

    ev_move = ge.classify([_make_hand(pinch=True)], confidence=0.95)
    assert ev_move.gesture == "GRAB_MOVE"

    ev_release = ge.classify([_make_hand(open_palm=True)], confidence=0.95)
    assert ev_release.gesture == "RELEASE"

    ev_peace = ge.classify([_make_hand(peace=True)], confidence=0.95)
    assert ev_peace.gesture == "PEACE_RESET"

    ev_two_zoom = ge.classify([_make_hand(pinch=True), _make_hand(pinch=True)], confidence=0.95)
    assert ev_two_zoom.gesture == "TWO_HAND_PINCH"


def test_camera_and_screen_watcher_require_explicit_permission():
    cam = CameraVision()
    assert cam.is_active is False
    assert cam.enable(False) is False
    assert cam.capture_frame_bytes() is None
    assert cam.enable(True) is True
    assert cam.is_active is True
    cam.disable()
    assert cam.is_active is False

    sw = ScreenWatcher()
    assert sw.start_watching(False) is False
    assert sw.capture_current_frame() is None

    va = VisionAgent()
    denied = va.execute(AgentRequest(goal="Inspect screen", context={"vision_permitted": False}))
    assert denied.requires_approval is True
    assert denied.success is False
