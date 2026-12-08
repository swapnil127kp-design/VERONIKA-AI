"""Reviewer Agent — independent quality, security, and requirement verification."""
from __future__ import annotations

import re
from typing import List

from ai.agents.base import AgentRequest, AgentResponse, BaseAgent
from ai.galaxy.activity_events import ActivityStage


class ReviewerAgent(BaseAgent):
    agent_name = "reviewer"
    agent_node_id = "agent:reviewer"

    _SECRET_LEAK = re.compile(r"(AIza[0-9A-Za-z\-_]{20,}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,})")

    def _run(self, request: AgentRequest) -> AgentResponse:
        self._emit(request.task_id, ActivityStage.REVIEWING_OUTPUT, "ReviewerAgent checking output quality & security")
        candidate_text = str(request.context.get("candidate_output", "") or request.goal)
        findings: List[str] = []

        if self._SECRET_LEAK.search(candidate_text):
            findings.append("Potential API key or secret token detected in output.")
        if not candidate_text.strip():
            findings.append("Empty output produced.")
        if request.context.get("tests_passed") is False:
            findings.append("Associated tests failed.")

        approved = len(findings) == 0
        return AgentResponse(
            agent_name=self.agent_name,
            success=approved,
            summary="Review passed." if approved else f"Review flagged {len(findings)} issue(s).",
            data={"approved": approved, "findings": findings},
            warnings=findings,
        )
