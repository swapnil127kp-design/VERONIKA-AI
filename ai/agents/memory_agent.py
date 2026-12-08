"""Memory Agent — Second Brain + persistent MemoryManager retrieval & updates."""
from __future__ import annotations

from ai.agents.base import AgentRequest, AgentResponse, BaseAgent
from ai.galaxy.activity_events import ActivityStage


class MemoryAgent(BaseAgent):
    agent_name = "memory"
    agent_node_id = "agent:memory"

    def __init__(self, memory_manager=None, retriever=None, **kwargs):
        super().__init__(**kwargs)
        self.memory_manager = memory_manager
        self.retriever = retriever

    def _run(self, request: AgentRequest) -> AgentResponse:
        self._emit(request.task_id, ActivityStage.SEARCHING_RESOURCES, f"Searching memory & Second Brain: {request.goal[:60]}")
        docs = []
        memories = []
        if self.retriever is not None:
            res = self.retriever.retrieve(request.goal, limit=request.context.get("limit", 8))
            docs = res.get("documents", [])
            memories = res.get("memories", [])
        elif self.memory_manager is not None:
            memories = self.memory_manager.get_relevant_context(request.goal, limit=request.context.get("limit", 8))

        lines = []
        if memories:
            lines.append(f"Found {len(memories)} memory entries.")
        if docs:
            lines.append(f"Found {len(docs)} indexed Second Brain documents.")
        summary = " ".join(lines) if lines else "No matching memories or indexed documents found."
        return AgentResponse(
            agent_name=self.agent_name,
            success=True,
            summary=summary,
            data={"memories": memories, "documents": docs},
        )
