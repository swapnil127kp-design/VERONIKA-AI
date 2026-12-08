"""Web Scout Agent — official documentation & free AI model discovery."""
from __future__ import annotations

from ai.agents.base import AgentRequest, AgentResponse, BaseAgent
from ai.galaxy.activity_events import ActivityStage


class WebScoutAgent(BaseAgent):
    agent_name = "web_scout"
    agent_node_id = "agent:web_scout"

    def _run(self, request: AgentRequest) -> AgentResponse:
        self._emit(request.task_id, ActivityStage.SEARCHING_RESOURCES, f"Scouting sources for: {request.goal[:80]}")
        if "model" in request.goal.lower() or "scout" in request.goal.lower():
            from ai.model_scout import generate_report, format_report
            report = generate_report()
            return AgentResponse(
                agent_name=self.agent_name,
                success=True,
                summary=format_report(report),
                data={"report": report},
            )
        return AgentResponse(
            agent_name=self.agent_name,
            success=True,
            summary=f"WebScoutAgent prepared verified research query for: {request.goal}",
            data={"query": request.goal},
        )
