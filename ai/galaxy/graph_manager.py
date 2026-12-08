"""
VERONIKA AI — Living Neural Galaxy Graph Engine

SQLite-backed knowledge graph representing real indexed files, projects, tasks,
automations, AI agents, AI models, authorized business workspaces, memories,
and PC/Android devices. Never generates synthetic/fake nodes.
"""
from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Iterable, List, Optional, Tuple

from memory.database import Database, db as default_db

logger = logging.getLogger(__name__)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class NodeType(str, Enum):
    FILE = "FILE"
    PROJECT = "PROJECT"
    TASK = "TASK"
    AUTOMATION = "AUTOMATION"
    AGENT = "AGENT"
    MODEL = "MODEL"
    BUSINESS = "BUSINESS"
    MEMORY = "MEMORY"
    DEVICE = "DEVICE"


class EdgeType(str, Enum):
    CONTAINS = "CONTAINS"
    REFERENCES = "REFERENCES"
    RELATED_TO = "RELATED_TO"
    DEPENDS_ON = "DEPENDS_ON"
    CREATED_BY = "CREATED_BY"
    MODIFIED_BY = "MODIFIED_BY"
    USES_MODEL = "USES_MODEL"
    EXECUTES = "EXECUTES"
    TRIGGERS = "TRIGGERS"
    GENERATES = "GENERATES"
    SYNCHRONIZES_WITH = "SYNCHRONIZES_WITH"
    BELONGS_TO = "BELONGS_TO"
    HAS_MEMORY = "HAS_MEMORY"
    CONNECTED_TO = "CONNECTED_TO"
    REQUIRES_APPROVAL = "REQUIRES_APPROVAL"
    BLOCKED_BY = "BLOCKED_BY"


@dataclass
class GalaxyNode:
    node_id: str
    node_type: NodeType
    label: str
    cluster: str = "general"
    status: str = "idle"
    summary: str = ""
    source_ref: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    x: Optional[float] = None
    y: Optional[float] = None
    z: Optional[float] = None
    updated_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> dict:
        return {
            "id": self.node_id,
            "node_id": self.node_id,
            "type": self.node_type.value,
            "label": self.label,
            "cluster": self.cluster,
            "status": self.status,
            "summary": self.summary,
            "source_ref": self.source_ref,
            "metadata": self.metadata,
            "x": self.x,
            "y": self.y,
            "z": self.z,
            "updated_at": self.updated_at,
        }


@dataclass
class GalaxyEdge:
    source_id: str
    target_id: str
    edge_type: EdgeType
    weight: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)
    updated_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> dict:
        return {
            "source": self.source_id,
            "target": self.target_id,
            "type": self.edge_type.value,
            "weight": self.weight,
            "metadata": self.metadata,
            "updated_at": self.updated_at,
        }


class GraphManager:
    """Persistent knowledge graph manager for VERONIKA Living Neural Galaxy."""

    def __init__(self, database: Optional[Database] = None):
        self.db = database or default_db
        self._init_schema()

    def _init_schema(self) -> None:
        with self.db.get_cursor() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS galaxy_nodes (
                    node_id TEXT PRIMARY KEY,
                    node_type TEXT NOT NULL,
                    label TEXT NOT NULL,
                    cluster TEXT NOT NULL DEFAULT 'general',
                    status TEXT NOT NULL DEFAULT 'idle',
                    summary TEXT DEFAULT '',
                    source_ref TEXT DEFAULT '',
                    metadata_json TEXT DEFAULT '{}',
                    x REAL,
                    y REAL,
                    z REAL,
                    updated_at TEXT NOT NULL
                )
            """)
            c.execute("CREATE INDEX IF NOT EXISTS idx_galaxy_nodes_type ON galaxy_nodes(node_type)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_galaxy_nodes_cluster ON galaxy_nodes(cluster)")
            c.execute("""
                CREATE TABLE IF NOT EXISTS galaxy_edges (
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    edge_type TEXT NOT NULL,
                    weight REAL NOT NULL DEFAULT 1.0,
                    metadata_json TEXT DEFAULT '{}',
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (source_id, target_id, edge_type),
                    FOREIGN KEY (source_id) REFERENCES galaxy_nodes(node_id) ON DELETE CASCADE,
                    FOREIGN KEY (target_id) REFERENCES galaxy_nodes(node_id) ON DELETE CASCADE
                )
            """)
            c.execute("CREATE INDEX IF NOT EXISTS idx_galaxy_edges_target ON galaxy_edges(target_id)")

    # ------------------------------------------------------------------
    # Node CRUD
    # ------------------------------------------------------------------

    def upsert_node(self, node: GalaxyNode) -> GalaxyNode:
        now = _utc_now()
        node.updated_at = now
        if node.x is None or node.y is None or node.z is None:
            x, y, z = self._deterministic_position(node.node_id, node.node_type, node.cluster)
            node.x = x if node.x is None else node.x
            node.y = y if node.y is None else node.y
            node.z = z if node.z is None else node.z

        with self.db.get_cursor() as c:
            c.execute(
                """
                INSERT INTO galaxy_nodes
                    (node_id, node_type, label, cluster, status, summary, source_ref, metadata_json, x, y, z, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(node_id) DO UPDATE SET
                    node_type = excluded.node_type,
                    label = excluded.label,
                    cluster = excluded.cluster,
                    status = excluded.status,
                    summary = excluded.summary,
                    source_ref = excluded.source_ref,
                    metadata_json = excluded.metadata_json,
                    x = COALESCE(galaxy_nodes.x, excluded.x),
                    y = COALESCE(galaxy_nodes.y, excluded.y),
                    z = COALESCE(galaxy_nodes.z, excluded.z),
                    updated_at = excluded.updated_at
                """,
                (
                    node.node_id,
                    node.node_type.value,
                    node.label,
                    node.cluster,
                    node.status,
                    node.summary,
                    node.source_ref,
                    json.dumps(node.metadata),
                    node.x,
                    node.y,
                    node.z,
                    now,
                ),
            )
        return node

    def update_node_position(self, node_id: str, x: float, y: float, z: float) -> bool:
        with self.db.get_cursor() as c:
            c.execute(
                "UPDATE galaxy_nodes SET x = ?, y = ?, z = ?, updated_at = ? WHERE node_id = ?",
                (float(x), float(y), float(z), _utc_now(), node_id),
            )
            return c.rowcount > 0

    def update_node_status(self, node_id: str, status: str) -> bool:
        with self.db.get_cursor() as c:
            c.execute(
                "UPDATE galaxy_nodes SET status = ?, updated_at = ? WHERE node_id = ?",
                (status, _utc_now(), node_id),
            )
            return c.rowcount > 0

    def get_node(self, node_id: str) -> Optional[dict]:
        with self.db.get_cursor() as c:
            c.execute("SELECT * FROM galaxy_nodes WHERE node_id = ?", (node_id,))
            row = c.fetchone()
            return self._row_to_node(row) if row else None

    def delete_node(self, node_id: str) -> bool:
        with self.db.get_cursor() as c:
            c.execute("DELETE FROM galaxy_nodes WHERE node_id = ?", (node_id,))
            return c.rowcount > 0

    def list_nodes(
        self,
        node_types: Optional[Iterable[str]] = None,
        cluster: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 500,
    ) -> List[dict]:
        sql = "SELECT * FROM galaxy_nodes WHERE 1=1"
        params: List[Any] = []
        if node_types:
            types = list(node_types)
            placeholders = ",".join("?" for _ in types)
            sql += f" AND node_type IN ({placeholders})"
            params.extend(types)
        if cluster:
            sql += " AND cluster = ?"
            params.append(cluster)
        if status:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY updated_at DESC LIMIT ?"
        params.append(max(1, min(int(limit), 5000)))

        with self.db.get_cursor() as c:
            c.execute(sql, tuple(params))
            return [self._row_to_node(r) for r in c.fetchall()]

    # ------------------------------------------------------------------
    # Edge CRUD
    # ------------------------------------------------------------------

    def upsert_edge(self, edge: GalaxyEdge) -> GalaxyEdge:
        now = _utc_now()
        edge.updated_at = now
        with self.db.get_cursor() as c:
            c.execute(
                """
                INSERT INTO galaxy_edges (source_id, target_id, edge_type, weight, metadata_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_id, target_id, edge_type) DO UPDATE SET
                    weight = excluded.weight,
                    metadata_json = excluded.metadata_json,
                    updated_at = excluded.updated_at
                """,
                (
                    edge.source_id,
                    edge.target_id,
                    edge.edge_type.value,
                    float(edge.weight),
                    json.dumps(edge.metadata),
                    now,
                ),
            )
        return edge

    def delete_edge(self, source_id: str, target_id: str, edge_type: EdgeType) -> bool:
        with self.db.get_cursor() as c:
            c.execute(
                "DELETE FROM galaxy_edges WHERE source_id = ? AND target_id = ? AND edge_type = ?",
                (source_id, target_id, edge_type.value),
            )
            return c.rowcount > 0

    def list_edges(
        self,
        node_ids: Optional[Iterable[str]] = None,
        edge_types: Optional[Iterable[str]] = None,
        limit: int = 2000,
    ) -> List[dict]:
        sql = "SELECT * FROM galaxy_edges WHERE 1=1"
        params: List[Any] = []
        if edge_types:
            et = list(edge_types)
            placeholders = ",".join("?" for _ in et)
            sql += f" AND edge_type IN ({placeholders})"
            params.extend(et)
        if node_ids is not None:
            ids = list(node_ids)
            if not ids:
                return []
            ph = ",".join("?" for _ in ids)
            sql += f" AND source_id IN ({ph}) AND target_id IN ({ph})"
            params.extend(ids)
            params.extend(ids)
        sql += " ORDER BY updated_at DESC LIMIT ?"
        params.append(max(1, min(int(limit), 10000)))

        with self.db.get_cursor() as c:
            c.execute(sql, tuple(params))
            return [self._row_to_edge(r) for r in c.fetchall()]

    # ------------------------------------------------------------------
    # Queries, LOD Clusters & Neighborhoods
    # ------------------------------------------------------------------

    def get_snapshot(
        self,
        node_types: Optional[Iterable[str]] = None,
        cluster: Optional[str] = None,
        limit: int = 500,
    ) -> dict:
        nodes = self.list_nodes(node_types=node_types, cluster=cluster, limit=limit)
        ids = [n["node_id"] for n in nodes]
        edges = self.list_edges(node_ids=ids)
        return {
            "nodes": nodes,
            "edges": edges,
            "clusters": self.get_overview_clusters(),
            "stats": self.get_stats(),
        }

    def get_neighborhood(self, node_id: str, depth: int = 1) -> dict:
        visited = {node_id}
        frontier = {node_id}
        collected_edges: List[dict] = []

        for _ in range(max(1, depth)):
            if not frontier:
                break
            ph = ",".join("?" for _ in frontier)
            params = list(frontier) + list(frontier)
            with self.db.get_cursor() as c:
                c.execute(
                    f"SELECT * FROM galaxy_edges WHERE source_id IN ({ph}) OR target_id IN ({ph})",
                    tuple(params),
                )
                rows = [self._row_to_edge(r) for r in c.fetchall()]
            next_frontier = set()
            for e in rows:
                collected_edges.append(e)
                for nid in (e["source"], e["target"]):
                    if nid not in visited:
                        visited.add(nid)
                        next_frontier.add(nid)
            frontier = next_frontier

        nodes = []
        if visited:
            ph = ",".join("?" for _ in visited)
            with self.db.get_cursor() as c:
                c.execute(f"SELECT * FROM galaxy_nodes WHERE node_id IN ({ph})", tuple(visited))
                nodes = [self._row_to_node(r) for r in c.fetchall()]
        # Deduplicate edges
        dedup = {(e["source"], e["target"], e["type"]): e for e in collected_edges}
        return {"center": node_id, "nodes": nodes, "edges": list(dedup.values())}

    def search_nodes(self, query: str, limit: int = 50) -> List[dict]:
        tokens = [t.strip().lower() for t in query.split() if t.strip()]
        if not tokens:
            return self.list_nodes(limit=limit)
        with self.db.get_cursor() as c:
            c.execute("SELECT * FROM galaxy_nodes")
            all_rows = [self._row_to_node(r) for r in c.fetchall()]

        q_lower = query.strip().lower()
        scored: List[Tuple[int, dict]] = []
        for n in all_rows:
            label_lower = n["label"].lower()
            haystack = " ".join([
                label_lower, n["cluster"].lower(), n["type"].lower(),
                n["summary"].lower(), n["source_ref"].lower(),
                json.dumps(n["metadata"]).lower(),
            ])
            hits = sum(1 for tok in tokens if tok in haystack)
            if hits > 0:
                score = hits * 10
                if label_lower == q_lower:
                    score += 100
                elif q_lower in label_lower:
                    score += 30
                scored.append((score, n))
        scored.sort(key=lambda pair: (-pair[0], pair[1]["label"]))
        return [item[1] for item in scored[:limit]]

    def get_overview_clusters(self) -> List[dict]:
        """LOD summary: aggregate nodes by cluster for zoomed-out rendering."""
        with self.db.get_cursor() as c:
            c.execute("""
                SELECT cluster, COUNT(*) AS node_count,
                       AVG(COALESCE(x, 0)) AS cx,
                       AVG(COALESCE(y, 0)) AS cy,
                       AVG(COALESCE(z, 0)) AS cz
                FROM galaxy_nodes
                GROUP BY cluster
                ORDER BY node_count DESC
            """)
            return [dict(r) for r in c.fetchall()]

    def get_stats(self) -> dict:
        with self.db.get_cursor() as c:
            c.execute("SELECT node_type, COUNT(*) AS cnt FROM galaxy_nodes GROUP BY node_type")
            by_type = {r["node_type"]: r["cnt"] for r in c.fetchall()}
            c.execute("SELECT COUNT(*) AS cnt FROM galaxy_edges")
            edge_count = c.fetchone()["cnt"]
        return {
            "total_nodes": sum(by_type.values()),
            "total_edges": edge_count,
            "by_type": by_type,
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_node(row) -> dict:
        return {
            "id": row["node_id"],
            "node_id": row["node_id"],
            "type": row["node_type"],
            "label": row["label"],
            "cluster": row["cluster"],
            "status": row["status"],
            "summary": row["summary"] or "",
            "source_ref": row["source_ref"] or "",
            "metadata": json.loads(row["metadata_json"] or "{}"),
            "x": row["x"],
            "y": row["y"],
            "z": row["z"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _row_to_edge(row) -> dict:
        return {
            "source": row["source_id"],
            "target": row["target_id"],
            "type": row["edge_type"],
            "weight": row["weight"],
            "metadata": json.loads(row["metadata_json"] or "{}"),
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _deterministic_position(
        node_id: str, node_type: NodeType, cluster: str
    ) -> Tuple[float, float, float]:
        """Compute deterministic 3D coordinates inside a spherical neural layout."""
        h = sum(ord(ch) * (i + 1) for i, ch in enumerate(node_id))
        chash = sum(ord(ch) * (i + 1) for i, ch in enumerate(cluster or "general"))
        ring_by_type = {
            NodeType.PROJECT: 8.0,
            NodeType.AGENT: 14.0,
            NodeType.MODEL: 19.0,
            NodeType.DEVICE: 22.0,
            NodeType.AUTOMATION: 26.0,
            NodeType.TASK: 30.0,
            NodeType.MEMORY: 34.0,
            NodeType.BUSINESS: 38.0,
            NodeType.FILE: 44.0,
        }
        radius = ring_by_type.get(node_type, 28.0) + (h % 7) * 0.8
        theta = ((chash % 360) * 0.7 + (h % 360) * 0.3) * math.pi / 180.0
        phi = (((h // 7) % 140) + 20) * math.pi / 180.0
        x = round(radius * math.sin(phi) * math.cos(theta), 3)
        y = round(radius * math.cos(phi), 3)
        z = round(radius * math.sin(phi) * math.sin(theta), 3)
        return x, y, z
