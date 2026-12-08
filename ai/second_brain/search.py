"""Full-text & ranked keyword search for Second Brain."""
from __future__ import annotations

import re
from typing import List, Optional

from memory.database import Database, db as default_db


class SecondBrainSearch:
    """Searches indexed Second Brain documents with source attribution."""

    def __init__(self, database: Optional[Database] = None):
        self.db = database or default_db

    def search(self, query: str, limit: int = 15) -> List[dict]:
        tokens = [t.lower() for t in re.findall(r"[a-zA-Z0-9_\-]+", query) if len(t) >= 2]
        if not tokens:
            return []

        with self.db.get_cursor() as c:
            c.execute("""
                SELECT d.id, d.file_path, d.filename, d.extension, d.summary, d.content,
                       d.updated_at, f.label AS folder_label
                FROM sb_documents d
                JOIN sb_approved_folders f ON f.id = d.root_id
            """)
            rows = [dict(r) for r in c.fetchall()]

        scored = []
        for row in rows:
            fn = row["filename"].lower()
            sm = (row["summary"] or "").lower()
            ct = (row["content"] or "").lower()
            score = 0.0
            for tok in tokens:
                if tok in fn:
                    score += 3.0
                if tok in sm:
                    score += 2.0
                if tok in ct:
                    score += 1.0 + min(ct.count(tok) * 0.1, 1.0)
            if score > 0:
                snippet = self._extract_snippet(row["content"] or row["summary"] or "", tokens[0])
                scored.append((
                    score,
                    {
                        "doc_id": row["id"],
                        "galaxy_node_id": f"file:{row['id']}",
                        "filename": row["filename"],
                        "file_path": row["file_path"],
                        "folder": row["folder_label"],
                        "summary": row["summary"],
                        "snippet": snippet,
                        "score": round(score, 2),
                        "updated_at": row["updated_at"],
                    },
                ))
        scored.sort(key=lambda item: -item[0])
        return [item[1] for item in scored[:limit]]

    @staticmethod
    def _extract_snippet(text: str, token: str, radius: int = 120) -> str:
        idx = text.lower().find(token.lower())
        if idx < 0:
            return text[: radius * 2].replace("\n", " ")
        start = max(0, idx - radius)
        end = min(len(text), idx + radius)
        return text[start:end].replace("\n", " ").strip()
