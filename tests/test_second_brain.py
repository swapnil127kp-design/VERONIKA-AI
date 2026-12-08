"""Tests for Second Brain folder indexing, secret exclusion, incremental updates, and search."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from memory.database import Database
from ai.second_brain import SecondBrainIndexer, SecondBrainRetriever, SecondBrainSearch


def test_second_brain_approved_folders_only_and_secret_exclusion(tmp_path):
    db = Database(db_path=tmp_path / "sb.db")
    approved = tmp_path / "workspace"
    approved.mkdir()
    unapproved = tmp_path / "private_other"
    unapproved.mkdir()

    (approved / "school_community.md").write_text(
        "# Free School Community\nWeekly study notes and math roadmap for Swapnil.\n",
        encoding="utf-8",
    )
    (approved / ".env").write_text("API_KEY=super-secret-value\n", encoding="utf-8")
    (approved / "secret.pem").write_text("PRIVATE KEY\n", encoding="utf-8")
    git_dir = approved / ".git"
    git_dir.mkdir()
    (git_dir / "config").write_text("git-internal\n", encoding="utf-8")

    (unapproved / "unindexed.txt").write_text("Should never be indexed\n", encoding="utf-8")

    indexer = SecondBrainIndexer(database=db)
    indexer.add_approved_folder(approved, label="Workspace")
    stats = indexer.index_all_approved()

    assert stats["added"] == 1
    assert stats["skipped"] >= 3
    files = indexer.list_indexed_files()
    assert len(files) == 1
    assert files[0]["filename"] == "school_community.md"

    # Incremental second run marks file unchanged
    stats2 = indexer.index_all_approved()
    assert stats2["unchanged"] == 1
    assert stats2["added"] == 0

    # Natural language search finds approved file with snippet and excludes unapproved/secrets
    search = SecondBrainSearch(database=db)
    hits = search.search("free school community math")
    assert len(hits) == 1
    assert hits[0]["filename"] == "school_community.md"
    assert search.search("super-secret-value") == []
    assert search.search("Should never be indexed") == []

    # Deletion cleanup
    (approved / "school_community.md").unlink()
    stats3 = indexer.index_all_approved()
    assert stats3["removed"] == 1
    assert indexer.list_indexed_files() == []


def test_second_brain_retriever_combines_docs_and_memory(tmp_path):
    from memory.memory_manager import MemoryManager

    db = Database(db_path=tmp_path / "sb_ret.db")
    mem = MemoryManager(database=db)
    mem.save_memory("project", "school_community", "Swapnil leads the free school community portal")

    folder = tmp_path / "notes"
    folder.mkdir()
    (folder / "curriculum.txt").write_text("Community curriculum covers Python and AI basics.", encoding="utf-8")

    indexer = SecondBrainIndexer(database=db)
    indexer.add_approved_folder(folder, label="Notes")
    indexer.index_all_approved()

    retriever = SecondBrainRetriever(database=db, memory_manager=mem)
    res = retriever.retrieve("school community Python")
    assert len(res["documents"]) == 1
    assert len(res["memories"]) >= 1
