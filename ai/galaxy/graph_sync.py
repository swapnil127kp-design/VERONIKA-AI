"""Synchronizes real VERONIKA subsystems into the Neural Galaxy graph."""
from __future__ import annotations

import logging
from typing import Optional

from ai.galaxy.graph_manager import EdgeType, GalaxyNode, GraphManager, NodeType
from ai.galaxy.node_registry import NodeRegistry
from ai.galaxy.relationship_manager import RelationshipManager

logger = logging.getLogger(__name__)


class GalaxySyncService:
    """Projects real VERONIKA data (projects, tasks, memories, models, agents, files, devices) into GraphManager."""

    def __init__(self, graph: Optional[GraphManager] = None):
        self.graph = graph or GraphManager()
        self.nodes = NodeRegistry(self.graph)
        self.edges = RelationshipManager(self.graph)

    def sync_from_subsystems(
        self,
        memory_manager=None,
        provider_manager=None,
        second_brain_indexer=None,
        devices: Optional[list] = None,
    ) -> dict:
        added_nodes = 0

        # 1. Core VERONIKA PC device & default specialized agents
        pc = self.nodes.register_device("pc_primary", "Swapnil Windows PC", "windows", online=True)
        added_nodes += 1

        core_agents = [
            ("coordinator", "Central task planner & orchestrator"),
            ("coder", "Code generation, debugging & test execution"),
            ("automation", "Authorized Windows PC & workflow execution"),
            ("web_scout", "Documentation & model research"),
            ("vision", "Screenshot, OCR & camera inspection"),
            ("memory", "Second Brain & cross-device memory retrieval"),
            ("reviewer", "Independent code & security verification"),
            ("rea", "Reverse engineering & evidence analysis"),
        ]
        for agent_name, role in core_agents:
            a = self.nodes.register_agent(agent_name, role, status="idle")
            self.edges.connect(a.node_id, pc.node_id, EdgeType.CONNECTED_TO)
            added_nodes += 1

        # 2. Connected / configured AI providers & verified capabilities (no fake models)
        if provider_manager is not None:
            for pname, prov in getattr(provider_manager, "providers", {}).items():
                try:
                    status = prov.get_status()
                    is_avail = getattr(status, "value", str(status)) == "available"
                    tier = getattr(prov, "cost_tier", "paid")
                    model_id = getattr(prov, "default_model", pname) or pname
                    mnode = self.nodes.register_model(pname, model_id, available=is_avail, cost_tier=tier)
                    self.edges.connect("agent:coordinator", mnode.node_id, EdgeType.USES_MODEL)
                    added_nodes += 1
                except Exception as exc:
                    logger.debug("Skipping provider %s during galaxy sync: %s", pname, exc)

        # 3. Real MemoryManager records (projects, tasks, memories)
        if memory_manager is not None:
            import json as _json

            for proj in memory_manager.projects.get_all(limit=100):
                meta = proj.get("metadata") or _json.loads(proj.get("metadata_json") or "{}")
                name = meta.get("project_name") or meta.get("name") or f"Project #{proj['id']}"
                path = meta.get("path", "")
                pnode = self.nodes.register_project(name, path=path, summary=proj.get("content", ""), metadata=meta)
                self.edges.connect(pnode.node_id, pc.node_id, EdgeType.BELONGS_TO)
                added_nodes += 1

            for t in memory_manager.tasks.get_all(limit=200):
                meta = t.get("metadata") or _json.loads(t.get("metadata_json") or "{}")
                title = meta.get("goal") or meta.get("title") or t.get("content", "")[:60]
                t_status = meta.get("status", "pending")
                tnode = self.nodes.register(
                    node_id=f"task:local:{t['id']}",
                    node_type=NodeType.TASK,
                    label=title,
                    cluster=meta.get("project_name", "tasks"),
                    status=t_status,
                    summary=t.get("content", ""),
                    source_ref=f"task:{t['id']}",
                    metadata=meta,
                )
                proj_name = meta.get("project_name")
                if proj_name:
                    pid = f"project:{proj_name.lower().replace(' ', '_')}"
                    if self.graph.get_node(pid):
                        self.edges.connect(tnode.node_id, pid, EdgeType.BELONGS_TO)
                added_nodes += 1

            for mem in memory_manager.get_all_memories():
                mnode = self.nodes.register(
                    node_id=f"memory:{mem['id']}",
                    node_type=NodeType.MEMORY,
                    label=f"{mem['category']}: {mem['key']}",
                    cluster=mem.get("category", "memory"),
                    status="stored",
                    summary=str(mem.get("value", ""))[:240],
                    source_ref=f"memories:{mem['id']}",
                )
                self.edges.connect(pc.node_id, mnode.node_id, EdgeType.HAS_MEMORY)
                added_nodes += 1

        # 4. Second Brain indexed files
        if second_brain_indexer is not None:
            for doc in second_brain_indexer.list_indexed_files(limit=1000):
                folder_id = f"project:folder:{doc['root_id']}"
                if not self.graph.get_node(folder_id):
                    self.nodes.register(
                        node_id=folder_id,
                        node_type=NodeType.PROJECT,
                        label=doc.get("root_label", "Approved Folder"),
                        cluster=doc.get("root_label", "second_brain"),
                        status="indexed",
                        source_ref=doc.get("root_path", ""),
                    )
                fnode = self.nodes.register(
                    node_id=f"file:{doc['id']}",
                    node_type=NodeType.FILE,
                    label=doc["filename"],
                    cluster=doc.get("root_label", "second_brain"),
                    status="indexed",
                    summary=doc.get("summary", "")[:240],
                    source_ref=doc["file_path"],
                    metadata={"ext": doc.get("extension", ""), "size_bytes": doc.get("size_bytes", 0)},
                )
                self.edges.connect(folder_id, fnode.node_id, EdgeType.CONTAINS)
                added_nodes += 1

        # 5. Registered sync devices
        if devices:
            for d in devices:
                did = str(d.get("id", d.get("device_name", "unknown")))
                dnode = self.nodes.register_device(
                    did,
                    d.get("device_name", f"Device {did}"),
                    d.get("device_type", "mobile"),
                    online=bool(d.get("is_active", True)),
                )
                self.edges.connect(dnode.node_id, pc.node_id, EdgeType.SYNCHRONIZES_WITH)
                added_nodes += 1

        return {"synced_items": added_nodes, "stats": self.graph.get_stats()}
