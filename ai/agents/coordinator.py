"""Coordinator Agent — task classification, minimum-useful agent selection, parallel fan-out, and review."""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from ai.agents.base import AgentRequest, AgentResponse, BaseAgent
from ai.agents.coder_agent import CoderAgent
from ai.agents.automation_agent import AutomationAgent
from ai.agents.web_scout_agent import WebScoutAgent
from ai.agents.vision_agent import VisionAgent
from ai.agents.memory_agent import MemoryAgent
from ai.agents.reviewer_agent import ReviewerAgent
from ai.galaxy.activity_events import ActivityStage
from ai.reflex.intent_classifier import IntentCategory
from ai.reflex.reflex_router import ReflexRouter


@dataclass
class CoordinatorOutcome:
    task_id: str
    success: bool
    final_answer: str
    selected_agents: List[str] = field(default_factory=list)
    agent_results: List[AgentResponse] = field(default_factory=list)
    review_result: Optional[AgentResponse] = None
    halted: bool = False


class CoordinatorAgent(BaseAgent):
    agent_name = "coordinator"
    agent_node_id = "agent:coordinator"

    def __init__(
        self,
        provider_manager=None,
        memory_manager=None,
        retriever=None,
        action_registry=None,
        reflex_router: Optional[ReflexRouter] = None,
        activity_bus=None,
        stop_controller=None,
    ):
        super().__init__(
            provider_manager=provider_manager,
            activity_bus=activity_bus,
            stop_controller=stop_controller,
        )
        self.reflex = reflex_router or ReflexRouter()
        self.agents: Dict[str, BaseAgent] = {
            "coder": CoderAgent(provider_manager=provider_manager, activity_bus=activity_bus, stop_controller=self.stop_controller),
            "automation": AutomationAgent(action_registry=action_registry, activity_bus=activity_bus, stop_controller=self.stop_controller),
            "web_scout": WebScoutAgent(provider_manager=provider_manager, activity_bus=activity_bus, stop_controller=self.stop_controller),
            "vision": VisionAgent(provider_manager=provider_manager, activity_bus=activity_bus, stop_controller=self.stop_controller),
            "memory": MemoryAgent(memory_manager=memory_manager, retriever=retriever, activity_bus=activity_bus, stop_controller=self.stop_controller),
            "reviewer": ReviewerAgent(provider_manager=provider_manager, activity_bus=activity_bus, stop_controller=self.stop_controller),
        }

    def select_agents(self, goal: str, context: Optional[dict] = None) -> List[str]:
        decision = self.reflex.route(goal)
        cat = decision.classification.category
        ctx = context or {}

        if cat == IntentCategory.CODE_TASK:
            return ["memory", "coder"] if ctx.get("with_memory") else ["coder"]
        if cat == IntentCategory.VISION_TASK:
            return ["vision"]
        if cat in (IntentCategory.SECOND_BRAIN, IntentCategory.MEMORY_QUERY):
            return ["memory"]
        if cat == IntentCategory.AUTOMATION_TASK:
            return ["automation"]
        if cat == IntentCategory.RESEARCH_REA:
            return ["web_scout"]
        if "scout" in goal.lower() or "new model" in goal.lower():
            return ["web_scout"]
        return ["memory"]

    def orchestrate(
        self,
        goal: str,
        context: Optional[dict] = None,
        parallel: bool = True,
        run_reviewer: bool = True,
    ) -> CoordinatorOutcome:
        req = AgentRequest(goal=goal, context=context or {})

        if self.stop_controller.is_halted or self.stop_controller.is_stop_command(goal):
            self.stop_controller.trigger_stop(f"Coordinator stopped: {goal}")
            return CoordinatorOutcome(
                task_id=req.task_id,
                success=False,
                final_answer="Automation and active tasks halted by STOP control.",
                halted=True,
            )

        self._emit(req.task_id, ActivityStage.UNDERSTANDING_REQUEST, f"Understanding: {goal[:80]}")

        # Brain switch command handling without resetting identity/memory
        decision = self.reflex.route(goal)
        if decision.classification.category == IntentCategory.BRAIN_SWITCH and decision.classification.extracted_target:
            target = decision.classification.extracted_target.lower()
            if self.provider_manager is not None and hasattr(self.provider_manager, "switch_brain"):
                ok, msg = self.provider_manager.switch_brain(target)
                return CoordinatorOutcome(task_id=req.task_id, success=ok, final_answer=msg)
            if self.provider_manager is not None and target in getattr(self.provider_manager, "providers", {}):
                self.provider_manager.set_provider(target)
                return CoordinatorOutcome(
                    task_id=req.task_id,
                    success=True,
                    final_answer=f"VERONIKA AI brain switched to {target} (identity and memory preserved).",
                )

        selected = self.select_agents(goal, context=req.context)
        self._emit(req.task_id, ActivityStage.SELECTING_AGENT, f"Selected agents: {', '.join(selected)}")

        results: List[AgentResponse] = []
        if parallel and len(selected) > 1:
            with ThreadPoolExecutor(max_workers=min(4, len(selected))) as pool:
                futures = [
                    pool.submit(
                        self.agents[name].execute,
                        AgentRequest(goal=goal, task_id=req.task_id, context=req.context, depth=req.depth + 1),
                    )
                    for name in selected
                    if name in self.agents
                ]
                results = [f.result() for f in futures]
        else:
            for name in selected:
                if name in self.agents:
                    sub_req = AgentRequest(goal=goal, task_id=req.task_id, context=req.context, depth=req.depth + 1)
                    results.append(self.agents[name].execute(sub_req))

        combined = "\n".join(r.summary for r in results if r.summary).strip()
        overall_ok = all(r.success for r in results) if results else False

        review_resp = None
        if run_reviewer and results and "coder" in selected:
            rev_req = AgentRequest(
                goal=goal,
                task_id=req.task_id,
                context={"candidate_output": combined, "tests_passed": overall_ok},
                depth=req.depth + 1,
            )
            review_resp = self.agents["reviewer"].execute(rev_req)
            if not review_resp.success:
                overall_ok = False

        self._emit(
            req.task_id,
            ActivityStage.COMPLETED if overall_ok else ActivityStage.FAILED,
            f"Finished with {len(results)} agent(s)",
        )
        return CoordinatorOutcome(
            task_id=req.task_id,
            success=overall_ok,
            final_answer=combined or "Completed.",
            selected_agents=selected,
            agent_results=results,
            review_result=review_resp,
        )
