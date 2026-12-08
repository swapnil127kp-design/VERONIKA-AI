"""Shared Agent contracts, recursion guard, and activity reporting."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ai.galaxy.activity_events import ActivityEventBus, ActivityStage
from automation.safety_controls import GlobalStopController


@dataclass
class AgentRequest:
    goal: str
    task_id: str = field(default_factory=lambda: f"task-{uuid.uuid4().hex[:10]}")
    context: Dict[str, Any] = field(default_factory=dict)
    depth: int = 0
    max_depth: int = 3
    require_review: bool = False


@dataclass
class AgentResponse:
    agent_name: str
    success: bool
    summary: str
    data: Dict[str, Any] = field(default_factory=dict)
    model_used: Optional[str] = None
    provider_used: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    requires_approval: bool = False


class BaseAgent:
    """Base class for all specialized VERONIKA agents."""

    agent_name: str = "base"
    agent_node_id: str = "agent:base"

    def __init__(
        self,
        provider_manager=None,
        activity_bus: Optional[ActivityEventBus] = None,
        stop_controller: Optional[GlobalStopController] = None,
    ):
        self.provider_manager = provider_manager
        self.activity_bus = activity_bus
        self.stop_controller = stop_controller or GlobalStopController.get_instance()

    def _check_guards(self, request: AgentRequest) -> Optional[AgentResponse]:
        if self.stop_controller.is_halted:
            return AgentResponse(
                agent_name=self.agent_name,
                success=False,
                summary="Halted by Global STOP control.",
            )
        if request.depth > request.max_depth:
            return AgentResponse(
                agent_name=self.agent_name,
                success=False,
                summary=f"Recursion limit reached (depth={request.depth} > max_depth={request.max_depth}).",
            )
        return None

    def _emit(
        self,
        task_id: str,
        stage: ActivityStage,
        summary: str,
        target_node_id: Optional[str] = None,
        model_node_id: Optional[str] = None,
    ) -> None:
        if self.activity_bus is None:
            return
        self.activity_bus.emit(
            task_id=task_id,
            stage=stage,
            summary=summary,
            agent_node_id=self.agent_node_id,
            model_node_id=model_node_id,
            source_node_id=self.agent_node_id,
            target_node_id=target_node_id,
        )

    def execute(self, request: AgentRequest) -> AgentResponse:
        blocked = self._check_guards(request)
        if blocked:
            return blocked
        return self._run(request)

    def _run(self, request: AgentRequest) -> AgentResponse:
        raise NotImplementedError
