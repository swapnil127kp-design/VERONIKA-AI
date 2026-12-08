"""VERONIKA AI — Specialized Multi-Agent System."""
from ai.agents.base import AgentRequest, AgentResponse, BaseAgent
from ai.agents.coder_agent import CoderAgent
from ai.agents.automation_agent import AutomationAgent
from ai.agents.web_scout_agent import WebScoutAgent
from ai.agents.vision_agent import VisionAgent
from ai.agents.memory_agent import MemoryAgent
from ai.agents.reviewer_agent import ReviewerAgent
from ai.agents.coordinator import CoordinatorAgent

__all__ = [
    "AgentRequest",
    "AgentResponse",
    "BaseAgent",
    "CoderAgent",
    "AutomationAgent",
    "WebScoutAgent",
    "VisionAgent",
    "MemoryAgent",
    "ReviewerAgent",
    "CoordinatorAgent",
]
