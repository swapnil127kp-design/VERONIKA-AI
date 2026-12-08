"""Incremental Second Brain folder indexer (approved folders only)."""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from memory.database import Database, db as default_db
from ai.second_brain.content import extract_document_text, is_secret_or_ignored_path
from ai.second_brain.summarizer import summarize_text

logger = logging.getLogger(__name__)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SecondBrainIndexer:
    """Indexes only owner-approved folders incrementally and cleans up deleted files."""

    def __init__(self, database: Optional[Database] = None):
        self.db = database or default_db
        self._fts_enabled = False
        self._init_schema()

    def _init_schema(self) -> None:
        with self.db.get_cursor() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS sb_approved_folders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    folder_path TEXT UNIQUE NOT NULL,
                    label TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    added_at TEXT NOT NULL
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS sb_documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    root_id INTEGER NOT NULL,
                    file_path TEXT UNIQUE NOT NULL,
                    filename TEXT NOT NULL,
                    extension TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    mtime_ns INTEGER NOT NULL DEFAULT 0,
                    sha256 TEXT NOT NULL DEFAULT '',
                    summary TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'indexed',
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (root_id) REFERENCES sb_approved_folders(id) ON DELETE CASCADE
                )
            """)
            c.execute("CREATE INDEX IF NOT EXISTS idx_sb_docs_root ON sb_documents(root_id)")
            try:
                c.execute("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS sb_documents_fts
                    USING fts5(doc_id UNINDEXED, filename, summary, content)
                """)
                self._fts_enabled = True
            except Exception:
                self._fts_enabled = False

    def add_approved_folder(self, folder_path: str | Path, label: Optional[str] = None) -> int:
        resolved = str(Path(folder_path).resolve())
        lbl = label or Path(resolved).name or resolved
        now = _utc_now()
        with self.db.get_cursor() as c:
            c.execute(
                """
                INSERT INTO sb_approved_folders (folder_path, label, enabled, added_at)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(folder_path) DO UPDATE SET label = excluded.label, enabled = 1
                """,
                (resolved, lbl, now),
            )
            c.execute("SELECT id FROM sb_approved_folders WHERE folder_path = ?", (resolved,))
            return int(c.fetchone()["id"])

    def remove_approved_folder(self, folder_path: str | Path) -> bool:
        resolved = str(Path(folder_path).resolve())
        with self.db.get_cursor() as c:
            if self._fts_enabled:
                c.execute(
                    """
                    DELETE FROM sb_documents_fts WHERE doc_id IN (
                        SELECT d.id FROM sb_documents d
                        JOIN sb_approved_folders f ON f.id = d.root_id
                        WHERE f.folder_path = ?
                    )
                    """,
                    (resolved,),
                )
            c.execute("DELETE FROM sb_approved_folders WHERE folder_path = ?", (resolved,))
            return c.rowcount > 0

    def list_approved_folders(self) -> List[dict]:
        with self.db.get_cursor() as c:
            c.execute("SELECT * FROM sb_approved_folders WHERE enabled = 1 ORDER BY id ASC")
            return [dict(r) for r in c.fetchall()]

    def index_all_approved(self, max_files_per_folder: int = 2000) -> Dict[str, int]:
        stats = {"added": 0, "updated": 0, "unchanged": 0, "removed": 0, "skipped": 0}
        for folder in self.list_approved_folders():
            sub = self.index_folder(folder["id"], Path(folder["folder_path"]), max_files=max_files_per_folder)
            for k in stats:
                stats[k] += sub[k]
        return stats

    def index_folder(self, root_id: int, root_path: Path, max_files: int = 2000) -> Dict[str, int]:
        stats = {"added": 0, "updated": 0, "unchanged": 0, "removed": 0, "skipped": 0}
        if not root_path.exists() or not root_path.is_dir():
            return stats

        with self.db.get_cursor() as c:
            c.execute(
                "SELECT id, file_path, mtime_ns, size_bytes FROM sb_documents WHERE root_id = ?",
                (root_id,),
            )
            existing = {row["file_path"]: dict(row) for row in c.fetchall()}

        seen_paths = set()
        scanned = 0
        for p in root_path.rglob("*"):
            if scanned >= max_files:
                break
            if not p.is_file():
                continue
            if is_secret_or_ignored_path(p):
                stats["skipped"] += 1
                continue

            scanned += 1
            fp = str(p.resolve())
            seen_paths.add(fp)
            st = p.stat()
            prev = existing.get(fp)
            if prev and prev["mtime_ns"] == st.st_mtime_ns and prev["size_bytes"] == st.st_size:
                stats["unchanged"] += 1
                continue

            text, extract_status = extract_document_text(p)
            if extract_status not in ("extracted", "unsupported"):
                stats["skipped"] += 1
                continue

            digest = hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest() if text else ""
            summary = summarize_text(text, p.name) if text else f"File metadata indexed ({p.suffix or 'no-ext'})"
            now = _utc_now()

            with self.db.get_cursor() as c:
                if prev:
                    c.execute(
                        """
                        UPDATE sb_documents
                        SET size_bytes = ?, mtime_ns = ?, sha256 = ?, summary = ?, content = ?, status = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (st.st_size, st.st_mtime_ns, digest, summary, text, extract_status, now, prev["id"]),
                    )
                    doc_id = prev["id"]
                    stats["updated"] += 1
                else:
                    c.execute(
                        """
                        INSERT INTO sb_documents
                            (root_id, file_path, filename, extension, size_bytes, mtime_ns, sha256, summary, content, status, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (root_id, fp, p.name, p.suffix.lower(), st.st_size, st.st_mtime_ns, digest, summary, text, extract_status, now),
                    )
                    doc_id = c.lastrowid
                    stats["added"] += 1

                if self._fts_enabled:
                    c.execute("DELETE FROM sb_documents_fts WHERE doc_id = ?", (doc_id,))
                    c.execute(
                        "INSERT INTO sb_documents_fts (doc_id, filename, summary, content) VALUES (?, ?, ?, ?)",
                        (doc_id, p.name, summary, text),
                    )

        # Clean up deleted files
        deleted_paths = set(existing.keys()) - seen_paths
        if deleted_paths:
            with self.db.get_cursor() as c:
                for dp in deleted_paths:
                    doc_id = existing[dp]["id"]
                    if self._fts_enabled:
                        c.execute("DELETE FROM sb_documents_fts WHERE doc_id = ?", (doc_id,))
                    c.execute("DELETE FROM sb_documents WHERE id = ?", (doc_id,))
                    stats["removed"] += 1

        return stats

    def list_indexed_files(self, limit: int = 500) -> List[dict]:
        with self.db.get_cursor() as c:
            c.execute(
                """
                SELECT d.id, d.root_id, f.label AS root_label, f.folder_path AS root_path,
                       d.file_path, d.filename, d.extension, d.size_bytes, d.summary, d.status, d.updated_at
                FROM sb_documents d
                JOIN sb_approved_folders f ON f.id = d.root_id
                ORDER BY d.updated_at DESC
                LIMIT ?
                """,
                (limit,),
            )
            return [dict(r) for r in c.fetchall()]
