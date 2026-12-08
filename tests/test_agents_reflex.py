"""Tests for Reflex Intelligence Router, Multi-Agent Coordinator, and Brain Switching."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ai.agents import AgentRequest, CoordinatorAgent, ReviewerAgent
from ai.galaxy.activity_events import ActivityEventBus
from ai.provider_base import AIResponse, ProviderStatus
from ai.reflex import IntentCategory, ReflexRouter
from automation.safety_controls import GlobalStopController
from memory.database import Database
from memory.memory_manager import MemoryManager


class _FakeProvider:
    def __init__(self, name="Groq", tier="free", avail=True):
        self._name = name
        self.cost_tier = tier
        self._avail = avail

    def get_name(self):
        return self._name

    def get_status(self):
        return ProviderStatus.AVAILABLE if self._avail else ProviderStatus.UNAVAILABLE


class _FakeProviderManager:
    def __init__(self):
        self.current_provider_name = "groq"
        self.providers = {
            "groq": _FakeProvider("Groq", "free", True),
            "google": _FakeProvider("Google Gemini", "free", True),
            "openai": _FakeProvider("OpenAI", "paid", True),
        }
        self.free_only = True

    def send_message(self, prompt, task=None, **kwargs):
        return AIResponse(content="def ok(): return True", model="llama-3.3-70b")

    def switch_brain(self, target):
        if target in ("gemini", "google"):
            self.current_provider_name = "google"
            return True, "VERONIKA AI brain switched to Google Gemini (memory and persona preserved)."
        return False, "Unavailable"


def test_reflex_router_classifications_and_toggle():
    router = ReflexRouter(enabled=True)

    stop_dec = router.route("Veronika, stop automation immediately")
    assert stop_dec.classification.category == IntentCategory.EMERGENCY_STOP
    assert stop_dec.recommended_route == "stop"

    brain_dec = router.route("Veronika, switch your brain to Gemini")
    assert brain_dec.classification.category == IntentCategory.BRAIN_SWITCH
    assert brain_dec.classification.extracted_target.lower() == "gemini"

    dest_dec = router.route("rm -rf C:/important")
    assert dest_dec.classification.is_destructive
    assert dest_dec.confidence.needs_clarification

    sb_dec = router.route("Veronika, mere free school community ki information nikalo")
    assert sb_dec.recommended_route == "second_brain"

    router.enabled = False
    bypass = router.route("hello")
    assert bypass.bypassed is True


def test_coordinator_coding_with_reviewer_and_activity_bus(tmp_path):
    GlobalStopController.get_instance().reset()
    db = Database(db_path=tmp_path / "coord.db")
    mem = MemoryManager(database=db)
    mem.add_project("VERONIKA", path=str(tmp_path), description="Main AI ecosystem")
    bus = ActivityEventBus(database=db)

    coord = CoordinatorAgent(
        provider_manager=_FakeProviderManager(),
        memory_manager=mem,
        activity_bus=bus,
    )

    out = coord.orchestrate("Implement unit test for python module", context={"with_memory": True})
    assert out.success is True
    assert "coder" in out.selected_agents
    assert out.review_result is not None
    assert out.review_result.success is True
    assert len(bus.recent(limit=20, task_id=out.task_id)) >= 3

    # Brain switch preserves coordinator & memory
    sw = coord.orchestrate("Veronika, switch your brain to Gemini")
    assert sw.success is True
    assert "Google Gemini" in sw.final_answer


def test_reviewer_flags_secret_leak_and_recursion_limit():
    GlobalStopController.get_instance().reset()
    rev = ReviewerAgent()
    bad = rev.execute(AgentRequest(goal="check", context={"candidate_output": "token=sk-1234567890abcdefghijklmno"}))
    assert bad.success is False
    assert bad.warnings

    deep = rev.execute(AgentRequest(goal="too deep", depth=4, max_depth=3))
    assert deep.success is False
    assert "Recursion limit" in deep.summary
