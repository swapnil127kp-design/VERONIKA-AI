"""Unified Second Brain context retriever combining indexed files and MemoryManager."""
from __future__ import annotations

from typing import Dict, List, Optional

from memory.database import Database, db as default_db
from ai.second_brain.search import SecondBrainSearch


class SecondBrainRetriever:
    """Retrieves combined document and memory context for queries."""

    def __init__(self, database: Optional[Database] = None, memory_manager=None):
        self.db = database or default_db
        self.memory_manager = memory_manager
        self.search_engine = SecondBrainSearch(self.db)

    def retrieve(self, query: str, limit: int = 8) -> Dict[str, List[dict]]:
        documents = self.search_engine.search(query, limit=limit)
        memories: List[dict] = []
        if self.memory_manager is not None:
            try:
                memories.extend(self.memory_manager.get_relevant_context(query, limit=limit))
            except Exception:
                pass
            for tok in query.split():
                if len(tok) >= 3:
                    for m in self.memory_manager.search_memories(tok):
                        if m not in memories:
                            memories.append(m)
            memories = memories[:limit]
        return {
            "query": query,
            "documents": documents,
            "memories": memories,
        }
