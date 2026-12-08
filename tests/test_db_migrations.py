"""Tests for Phase 9 database schema and migrations."""
from server.db_migrations import DatabaseManager


EXPECTED_TABLES = {
    "schema_version",
    "users",
    "devices",
    "sessions",
    "audit_logs",
    "tasks",
    "memories",
    "conversations",
    "messages",
}


def _table_names(db):
    return {
        row[0]
        for row in db.query("SELECT name FROM sqlite_master WHERE type='table'")
    }


def test_initialize_creates_full_schema(tmp_path):
    db = DatabaseManager(str(tmp_path / "veronika.db"))
    db.connect()
    try:
        db.initialize()

        assert db.get_schema_version() == 9
        assert EXPECTED_TABLES.issubset(_table_names(db))
        assert len(db.get_migration_history()) == 9
        assert db.query_one("PRAGMA foreign_keys")[0] == 1

        message_columns = {row[1] for row in db.query("PRAGMA table_info(messages)")}
        conversation_columns = {row[1] for row in db.query("PRAGMA table_info(conversations)")}
        memory_columns = {row[1] for row in db.query("PRAGMA table_info(memories)")}
        task_columns = {row[1] for row in db.query("PRAGMA table_info(tasks)")}
        assert "client_message_id" in message_columns
        assert "version" in conversation_columns
        assert "client_memory_id" in memory_columns
        assert {"version", "client_task_id"}.issubset(task_columns)
    finally:
        db.disconnect()


def test_initialize_is_idempotent(tmp_path):
    db = DatabaseManager(str(tmp_path / "veronika.db"))
    db.connect()
    try:
        db.initialize()
        db.initialize()
        assert db.get_schema_version() == 9
        assert len(db.get_migration_history()) == 9
    finally:
        db.disconnect()


def test_user_delete_cascades(tmp_path):
    db = DatabaseManager(str(tmp_path / "veronika.db"))
    db.connect()
    try:
        db.initialize()
        db.execute(
            "INSERT INTO users (username, email, password_hash, password_salt) "
            "VALUES (?, ?, ?, ?)",
            ("cascade_user", "cascade@example.com", "hash", "salt"),
        )
        user_id = db.query_one("SELECT id FROM users WHERE username = ?", ("cascade_user",))[0]
        db.execute(
            "INSERT INTO tasks (user_id, title) VALUES (?, ?)",
            (user_id, "Cascade task"),
        )
        assert db.query_one("SELECT COUNT(*) FROM tasks")[0] == 1

        db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        assert db.query_one("SELECT COUNT(*) FROM tasks")[0] == 0
    finally:
        db.disconnect()
