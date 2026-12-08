"""Automation Agent — permission-gated PC, terminal, file, and git operations."""
from __future__ import annotations

from ai.agents.base import AgentRequest, AgentResponse, BaseAgent
from ai.galaxy.activity_events import ActivityStage
from automation.permission_levels import ActionType, PermissionLevel, get_permission_manager


class AutomationAgent(BaseAgent):
    agent_name = "automation"
    agent_node_id = "agent:automation"

    def __init__(self, action_registry=None, permission_manager=None, **kwargs):
        super().__init__(**kwargs)
        self.action_registry = action_registry
        self.permission_manager = permission_manager or get_permission_manager()

    def _run(self, request: AgentRequest) -> AgentResponse:
        action = request.context.get("action")
        args = request.context.get("args", {})
        if not action:
            return AgentResponse(
                agent_name=self.agent_name,
                success=False,
                summary="No automation action specified.",
            )

        try:
            action_enum = ActionType(action)
        except ValueError:
            action_enum = ActionType.RUN_SHELL
        level = self.permission_manager.get_permission_level(action_enum)
        if level == PermissionLevel.L4_DANGEROUS and not request.context.get("approved", False):
            self._emit(request.task_id, ActivityStage.WAITING_APPROVAL, f"Approval required for L4 action '{action}'")
            return AgentResponse(
                agent_name=self.agent_name,
                success=False,
                summary=f"Explicit approval required before executing high-impact action '{action}'.",
                requires_approval=True,
                data={"action": action, "permission_level": level.name},
            )

        if self.action_registry is None:
            return AgentResponse(
                agent_name=self.agent_name,
                success=False,
                summary="ActionRegistry is not attached.",
            )

        self._emit(request.task_id, ActivityStage.EDITING_FILES, f"Executing {action}")
        res = self.action_registry.execute(action, args)
        return AgentResponse(
            agent_name=self.agent_name,
            success=bool(res.success),
            summary=str(res.message),
            data={"action": action, "result": res.data},
        )
