"""Natural-language & structured query engine for the Living Neural Galaxy."""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from ai.galaxy.graph_manager import GraphManager, NodeType


class GraphQueryEngine:
    """Translates voice/text queries and UI filters into structured graph views."""

    def __init__(self, graph: Optional[GraphManager] = None):
        self.graph = graph or GraphManager()

    def query_natural_language(self, text: str) -> Dict[str, object]:
        lowered = text.lower()
        requested_types: List[str] = []

        type_hints = {
            NodeType.PROJECT.value: ("project", "projects", "coding project"),
            NodeType.TASK.value: ("task", "tasks", "pending", "todo"),
            NodeType.AUTOMATION.value: ("automation", "automations", "workflow"),
            NodeType.AGENT.value: ("agent", "agents"),
            NodeType.MODEL.value: ("model", "models", "gemini", "groq", "omniroute"),
            NodeType.FILE.value: ("file", "files", "document", "documents", "code"),
            NodeType.MEMORY.value: ("memory", "memories", "remember"),
            NodeType.DEVICE.value: ("device", "devices", "android", "phone", "pc"),
            NodeType.BUSINESS.value: ("business", "workspace", "invoice"),
        }
        for ntype, words in type_hints.items():
            if any(w in lowered for w in words):
                requested_types.append(ntype)

        status_filter: Optional[str] = None
        if "pending" in lowered:
            status_filter = "pending"
        elif "active" in lowered or "running" in lowered:
            status_filter = "active"
        elif "completed" in lowered or "done" in lowered:
            status_filter = "completed"
        elif "failed" in lowered or "error" in lowered:
            status_filter = "failed"

        # Check zoom/focus intent
        zoom_match = re.search(r"(?:zoom into|focus on|open)\s+([a-z0-9_\- ]+)", lowered)
        if zoom_match:
            target = zoom_match.group(1).strip()
            hits = self.graph.search_nodes(target, limit=5)
            if hits:
                return {
                    "action": "focus_node",
                    "target_node": hits[0],
                    **self.graph.get_neighborhood(hits[0]["node_id"], depth=1),
                }

        nodes = self.graph.list_nodes(
            node_types=requested_types or None,
            status=status_filter,
            limit=300,
        )
        # Narrow further by meaningful keywords if specific terms exist
        stop = {"show", "my", "all", "the", "veronika", "in", "on", "of", "for", "related", "to", "find"}
        keywords = [w for w in re.findall(r"[a-z0-9_\-]+", lowered) if w not in stop and len(w) > 2]
        if keywords and not requested_types:
            nodes = self.graph.search_nodes(" ".join(keywords), limit=100)

        ids = [n["node_id"] for n in nodes]
        edges = self.graph.list_edges(node_ids=ids)
        return {
            "action": "filter",
            "filters": {"types": requested_types, "status": status_filter},
            "nodes": nodes,
            "edges": edges,
        }
