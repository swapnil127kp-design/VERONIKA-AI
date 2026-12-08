"""Tests for Living Neural Galaxy graph model, activity events, and real subsystem sync."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from memory.database import Database
from memory.memory_manager import MemoryManager
from ai.galaxy import (
    ActivityEventBus,
    ActivityStage,
    EdgeType,
    GalaxyEdge,
    GalaxyNode,
    GalaxySyncService,
    GraphManager,
    GraphQueryEngine,
    NodeRegistry,
    NodeType,
    RelationshipManager,
)
from ai.second_brain import SecondBrainIndexer


def test_graph_crud_all_node_and_edge_types(tmp_path):
    db = Database(db_path=tmp_path / "galaxy.db")
    graph = GraphManager(database=db)
    registry = NodeRegistry(graph)
    rels = RelationshipManager(graph)

    # Register one node of every required category
    for nt in NodeType:
        registry.register(
            node_id=f"n:{nt.value.lower()}",
            node_type=nt,
            label=f"Real {nt.value}",
            cluster="core",
            status="active",
        )

    assert graph.get_stats()["total_nodes"] == len(NodeType)

    # Connect using all 16 relationship types
    ids = [f"n:{nt.value.lower()}" for nt in NodeType]
    for idx, et in enumerate(EdgeType):
        src = ids[idx % len(ids)]
        dst = ids[(idx + 1) % len(ids)]
        rels.connect(src, dst, et, weight=1.0)

    assert graph.get_stats()["total_edges"] == len(EdgeType)

    # Position update & neighborhood traversal
    assert graph.update_node_position("n:project", 1.5, 2.5, 3.5)
    node = graph.get_node("n:project")
    assert (node["x"], node["y"], node["z"]) == (1.5, 2.5, 3.5)

    hood = graph.get_neighborhood("n:project", depth=1)
    assert len(hood["nodes"]) >= 2
    assert len(hood["edges"]) >= 1

    # Cluster overview (LOD)
    clusters = graph.get_overview_clusters()
    assert clusters[0]["cluster"] == "core"
    assert clusters[0]["node_count"] == len(NodeType)


def test_galaxy_sync_from_real_subsystems_and_nl_query(tmp_path):
    db = Database(db_path=tmp_path / "galaxy_sync.db")
    mem = MemoryManager(database=db)
    mem.projects.add(
        content="VERONIKA AI Ecosystem",
        metadata={"project_name": "VERONIKA", "path": str(tmp_path)},
    )
    mem.tasks.add(
        content="Implement Neural Galaxy",
        metadata={"goal": "Implement Neural Galaxy", "status": "pending", "project_name": "VERONIKA"},
    )
    mem.save_memory("profile", "owner", "Swapnil Kumar")

    docs_dir = tmp_path / "approved_docs"
    docs_dir.mkdir()
    (docs_dir / "provider_notes.md").write_text("# Provider Manager\nSupports Gemini and Groq.\n", encoding="utf-8")

    indexer = SecondBrainIndexer(database=db)
    indexer.add_approved_folder(docs_dir, label="Docs")
    indexer.index_all_approved()

    sync = GalaxySyncService(graph=GraphManager(database=db))
    result = sync.sync_from_subsystems(
        memory_manager=mem,
        second_brain_indexer=indexer,
        devices=[{"id": 2, "device_name": "Swapnil Phone", "device_type": "android", "is_active": True}],
    )
    assert result["stats"]["total_nodes"] >= 12
    assert result["stats"]["by_type"][NodeType.FILE.value] == 1
    assert result["stats"]["by_type"][NodeType.DEVICE.value] == 2

    q = GraphQueryEngine(GraphManager(database=db))
    pending = q.query_natural_language("Show my pending tasks")
    assert any(n["type"] == "TASK" and n["status"] == "pending" for n in pending["nodes"])

    zoomed = q.query_natural_language("Zoom into VERONIKA")
    assert zoomed["action"] == "focus_node"
    assert zoomed["target_node"]["label"] == "VERONIKA"


def test_activity_event_bus_persists_and_notifies(tmp_path):
    db = Database(db_path=tmp_path / "activity.db")
    bus = ActivityEventBus(database=db)
    received = []
    bus.subscribe(received.append)

    ev = bus.emit(
        task_id="task-42",
        stage=ActivityStage.SELECTING_MODEL,
        summary="Selected Groq Llama 3.3 70B for fast reply",
        agent_node_id="agent:coordinator",
        model_node_id="model:groq:llama-3.3-70b-versatile",
        source_node_id="agent:coordinator",
        target_node_id="model:groq:llama-3.3-70b-versatile",
    )
    assert len(received) == 1
    assert received[0]["event_id"] == ev.event_id
    assert bus.recent(limit=5, task_id="task-42")[0]["stage"] == "selecting_model"
