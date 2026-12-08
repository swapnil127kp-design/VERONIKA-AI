"""Typed relationship management layered on GraphManager."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ai.galaxy.graph_manager import EdgeType, GalaxyEdge, GraphManager


class RelationshipManager:
    """Creates, updates, and queries meaningful semantic relationships."""

    def __init__(self, graph: Optional[GraphManager] = None):
        self.graph = graph or GraphManager()

    def connect(
        self,
        source_id: str,
        target_id: str,
        edge_type: EdgeType,
        weight: float = 1.0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> GalaxyEdge:
        return self.graph.upsert_edge(
            GalaxyEdge(
                source_id=source_id,
                target_id=target_id,
                edge_type=edge_type,
                weight=weight,
                metadata=metadata or {},
            )
        )

    def disconnect(self, source_id: str, target_id: str, edge_type: EdgeType) -> bool:
        return self.graph.delete_edge(source_id, target_id, edge_type)

    def connections_for(self, node_id: str) -> List[dict]:
        all_edges = self.graph.list_edges(limit=5000)
        return [e for e in all_edges if e["source"] == node_id or e["target"] == node_id]
