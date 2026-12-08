"""Coder Agent — handles code inspection, diagnosis, and test-driven edits."""
from __future__ import annotations

from ai.agents.base import AgentRequest, AgentResponse, BaseAgent
from ai.galaxy.activity_events import ActivityStage


class CoderAgent(BaseAgent):
    agent_name = "coder"
    agent_node_id = "agent:coder"

    def __init__(self, provider_manager=None, self_corrector=None, task_orchestrator=None, **kwargs):
        super().__init__(provider_manager=provider_manager, **kwargs)
        self.self_corrector = self_corrector
        self.task_orchestrator = task_orchestrator

    def _run(self, request: AgentRequest) -> AgentResponse:
        self._emit(request.task_id, ActivityStage.EDITING_FILES, f"CoderAgent handling: {request.goal[:80]}")

        model_used = None
        provider_used = None
        if self.provider_manager is not None:
            try:
                from ai.provider_manager import TaskType
                provider_used = self.provider_manager.current_provider_name
                resp = self.provider_manager.send_message(
                    request.goal,
                    task=TaskType.CODE,
                )
                if not resp.is_error:
                    model_used = resp.model
                    provider_used = getattr(resp, "provider", None) or getattr(self.provider_manager, "current_provider_name", None)
                    self._emit(request.task_id, ActivityStage.RUNNING_TESTS, "Code solution prepared", model_node_id=f"model:{provider_used}:{model_used}")
                    return AgentResponse(
                        agent_name=self.agent_name,
                        success=True,
                        summary=resp.content,
                        data={"task_type": "code", "raw_response": resp.content},
                        model_used=model_used,
                        provider_used=provider_used,
                    )
                return AgentResponse(
                    agent_name=self.agent_name,
                    success=False,
                    summary=f"Coding model error: {resp.error}",
                    provider_used=provider_used,
                )
            except Exception as exc:
                return AgentResponse(agent_name=self.agent_name, success=False, summary=str(exc))

        return AgentResponse(
            agent_name=self.agent_name,
            success=True,
            summary=f"CoderAgent planned task (no LLM attached): {request.goal}",
            data={"planned": True},
        )
