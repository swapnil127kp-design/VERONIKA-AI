"""Typed node registration helpers layered on GraphManager."""
from __future__ import annotations

from typing import Any, Dict, Optional

from ai.galaxy.graph_manager import GalaxyNode, GraphManager, NodeType


class NodeRegistry:
    """Typed registry for registering real entities in the Neural Galaxy."""

    def __init__(self, graph: Optional[GraphManager] = None):
        self.graph = graph or GraphManager()

    def register(
        self,
        node_id: str,
        node_type: NodeType,
        label: str,
        cluster: str = "general",
        status: str = "idle",
        summary: str = "",
        source_ref: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> GalaxyNode:
        node = GalaxyNode(
            node_id=node_id,
            node_type=node_type,
            label=label,
            cluster=cluster,
            status=status,
            summary=summary,
            source_ref=source_ref,
            metadata=metadata or {},
        )
        return self.graph.upsert_node(node)

    def register_project(self, name: str, path: str, summary: str = "", metadata: Optional[dict] = None) -> GalaxyNode:
        return self.register(
            node_id=f"project:{name.lower().replace(' ', '_')}",
            node_type=NodeType.PROJECT,
            label=name,
            cluster=name,
            status="active",
            summary=summary,
            source_ref=path,
            metadata=metadata,
        )

    def register_agent(self, agent_name: str, role: str, status: str = "idle") -> GalaxyNode:
        return self.register(
            node_id=f"agent:{agent_name}",
            node_type=NodeType.AGENT,
            label=agent_name,
            cluster="agents",
            status=status,
            summary=role,
            source_ref=f"ai/agents/{agent_name}",
        )

    def register_model(self, provider: str, model_id: str, available: bool, cost_tier: str) -> GalaxyNode:
        return self.register(
            node_id=f"model:{provider}:{model_id}",
            node_type=NodeType.MODEL,
            label=f"{provider}/{model_id}",
            cluster="models",
            status="available" if available else "unavailable",
            summary=f"Provider={provider}, tier={cost_tier}",
            source_ref=provider,
            metadata={"provider": provider, "model": model_id, "cost_tier": cost_tier},
        )

    def register_device(self, device_id: str, name: str, platform: str, online: bool = False) -> GalaxyNode:
        return self.register(
            node_id=f"device:{device_id}",
            node_type=NodeType.DEVICE,
            label=name,
            cluster="devices",
            status="online" if online else "offline",
            summary=f"Platform={platform}",
            source_ref=device_id,
            metadata={"platform": platform},
        )
