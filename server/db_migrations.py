"""
VERONIKA — Database Migrations & Schema Management
Handles schema versioning, migrations, and initialization for Phase 9+
"""
import sqlite3
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Tuple

logger = logging.getLogger(__name__)


class DatabaseMigration:
    """Single database migration."""

    def __init__(self, version: int, name: str, up_sql: str, down_sql: Optional[str] = None):
        """
        Initialize migration.

        Args:
            version: Migration version number (sequential, e.g., 1, 2, 3)
            name: Descriptive name (e.g., "create_users_table")
            up_sql: SQL to apply the migration
            down_sql: SQL to revert the migration (optional)
        """
        self.version = version
        self.name = name
        self.up_sql = up_sql
        self.down_sql = down_sql or ""


class DatabaseManager:
    """Manages database schema, migrations, and initialization."""

    SCHEMA_VERSION_TABLE = """
    CREATE TABLE IF NOT EXISTS schema_version (
        id INTEGER PRIMARY KEY,
        version INTEGER UNIQUE NOT NULL,
        name TEXT NOT NULL,
        applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        description TEXT
    )
    """

    # Define all migrations in order
    MIGRATIONS = [
        # Migration 1: Create users table (Phase 9)
        DatabaseMigration(
            version=1,
            name="create_users_table",
            up_sql="""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                password_salt TEXT NOT NULL,
                is_active BOOLEAN DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX idx_users_email ON users(email);
            CREATE INDEX idx_users_username ON users(username);
            """,
            down_sql="DROP TABLE IF EXISTS users;"
        ),

        # Migration 2: Create devices table (Phase 9)
        DatabaseMigration(
            version=2,
            name="create_devices_table",
            up_sql="""
            CREATE TABLE devices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                device_name TEXT NOT NULL,
                device_token TEXT UNIQUE NOT NULL,
                device_type TEXT DEFAULT 'desktop',
                last_seen TIMESTAMP,
                is_active BOOLEAN DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE INDEX idx_devices_user_id ON devices(user_id);
            CREATE INDEX idx_devices_token ON devices(device_token);
            """,
            down_sql="DROP TABLE IF EXISTS devices;"
        ),

        # Migration 3: Create sessions table (Phase 9)
        DatabaseMigration(
            version=3,
            name="create_sessions_table",
            up_sql="""
            CREATE TABLE sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                device_id INTEGER,
                session_token TEXT UNIQUE NOT NULL,
                refresh_token TEXT UNIQUE,
                expires_at TIMESTAMP NOT NULL,
                is_active BOOLEAN DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE SET NULL
            );
            CREATE INDEX idx_sessions_user_id ON sessions(user_id);
            CREATE INDEX idx_sessions_token ON sessions(session_token);
            CREATE INDEX idx_sessions_expires_at ON sessions(expires_at);
            """,
            down_sql="DROP TABLE IF EXISTS sessions;"
        ),

        # Migration 4: Create audit_logs table (Phase 9)
        DatabaseMigration(
            version=4,
            name="create_audit_logs_table",
            up_sql="""
            CREATE TABLE audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT NOT NULL,
                resource TEXT,
                details TEXT,
                result TEXT DEFAULT 'success',
                ip_address TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            );
            CREATE INDEX idx_audit_user_id ON audit_logs(user_id);
            CREATE INDEX idx_audit_timestamp ON audit_logs(timestamp);
            CREATE INDEX idx_audit_action ON audit_logs(action);
            """,
            down_sql="DROP TABLE IF EXISTS audit_logs;"
        ),

        # Migration 5: Create tasks table (Phase 9/11 shared task sync)
        DatabaseMigration(
            version=5,
            name="create_tasks_table",
            up_sql="""
            CREATE TABLE tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                project_id INTEGER,
                title TEXT NOT NULL,
                description TEXT,
                status TEXT DEFAULT 'pending',
                priority INTEGER DEFAULT 2,
                due_at TIMESTAMP,
                completed_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE INDEX idx_tasks_user_status ON tasks(user_id, status);
            CREATE INDEX idx_tasks_due_at ON tasks(due_at);
            """,
            down_sql="DROP TABLE IF EXISTS tasks;"
        ),

        # Migration 6: Create memories table (Phase 9/11 shared memory sync)
        DatabaseMigration(
            version=6,
            name="create_memories_table",
            up_sql="""
            CREATE TABLE memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                source TEXT,
                version INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE INDEX idx_memories_user_category ON memories(user_id, category);
            CREATE INDEX idx_memories_updated_at ON memories(updated_at);
            """,
            down_sql="DROP TABLE IF EXISTS memories;"
        ),

        # Migration 7: Create conversations + messages tables (shared chat sync)
        DatabaseMigration(
            version=7,
            name="create_conversations_and_messages",
            up_sql="""
            CREATE TABLE conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                device_id INTEGER,
                title TEXT,
                is_archived BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE SET NULL
            );
            CREATE INDEX idx_conversations_user_updated ON conversations(user_id, updated_at);
            CREATE TABLE messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                device_id INTEGER,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE SET NULL
            );
            CREATE INDEX idx_messages_conversation ON messages(conversation_id, created_at);
            CREATE INDEX idx_messages_user ON messages(user_id);
            """,
            down_sql="DROP TABLE IF EXISTS messages; DROP TABLE IF EXISTS conversations;"
        ),

        # Migration 8: Sync support — optimistic versions + idempotent clients
        DatabaseMigration(
            version=8,
            name="add_sync_versioning",
            up_sql="""
            ALTER TABLE conversations ADD COLUMN version INTEGER DEFAULT 1;
            ALTER TABLE messages ADD COLUMN client_message_id TEXT;
            CREATE UNIQUE INDEX idx_messages_client_id
                ON messages(user_id, client_message_id)
                WHERE client_message_id IS NOT NULL;
            CREATE INDEX idx_messages_created_at ON messages(created_at);
            ALTER TABLE memories ADD COLUMN client_memory_id TEXT;
            CREATE UNIQUE INDEX idx_memories_client_id
                ON memories(user_id, client_memory_id)
                WHERE client_memory_id IS NOT NULL;
            """,
            down_sql=""
        ),

        # Migration 9: Task sync — optimistic versions + idempotent clients
        DatabaseMigration(
            version=9,
            name="add_task_sync_versioning",
            up_sql="""
            ALTER TABLE tasks ADD COLUMN version INTEGER DEFAULT 1;
            ALTER TABLE tasks ADD COLUMN client_task_id TEXT;
            CREATE UNIQUE INDEX idx_tasks_client_id
                ON tasks(user_id, client_task_id)
                WHERE client_task_id IS NOT NULL;
            CREATE INDEX idx_tasks_updated_at ON tasks(updated_at);
            """,
            down_sql=""
        ),
    ]

    def __init__(self, db_path: str = "veronika.db"):
        """Initialize database manager."""
        self.db_path = Path(db_path)
        self.connection: Optional[sqlite3.Connection] = None

    def connect(self):
        """Open database connection."""
        self.connection = sqlite3.connect(str(self.db_path))
        self.connection.row_factory = sqlite3.Row
        # Enable foreign keys
        self.connection.execute("PRAGMA foreign_keys = ON")
        logger.info(f"Connected to database: {self.db_path}")

    def disconnect(self):
        """Close database connection."""
        if self.connection:
            self.connection.close()
            logger.info("Disconnected from database")

    def initialize(self):
        """Initialize database and run pending migrations."""
        if not self.connection:
            self.connect()

        try:
            # Create schema version table
            self.connection.execute(self.SCHEMA_VERSION_TABLE)
            self.connection.commit()

            # Get current schema version
            cursor = self.connection.execute(
                "SELECT MAX(version) as current_version FROM schema_version"
            )
            row = cursor.fetchone()
            current_version = row[0] if row[0] is not None else 0

            logger.info(f"Current schema version: {current_version}")

            # Run pending migrations
            pending = [m for m in self.MIGRATIONS if m.version > current_version]

            if not pending:
                logger.info("Database schema is up to date")
                return

            logger.info(f"Running {len(pending)} pending migration(s)")

            for migration in pending:
                self._run_migration(migration)

            logger.info("Database initialization complete")

        except Exception as e:
            logger.error(f"Database initialization failed: {e}")
            self.connection.rollback()
            raise

    def _run_migration(self, migration: DatabaseMigration):
        """Run a single migration."""
        try:
            logger.info(f"Running migration {migration.version}: {migration.name}")

            # Execute migration SQL
            for statement in migration.up_sql.strip().split(';'):
                statement = statement.strip()
                if statement:
                    self.connection.execute(statement)

            # Record migration
            self.connection.execute(
                "INSERT INTO schema_version (version, name, description) VALUES (?, ?, ?)",
                (migration.version, migration.name, f"Migration {migration.version}")
            )

            self.connection.commit()
            logger.info(f"✓ Migration {migration.version} completed")

        except Exception as e:
            logger.error(f"Migration {migration.version} failed: {e}")
            self.connection.rollback()
            raise

    def get_schema_version(self) -> int:
        """Get current schema version."""
        if not self.connection:
            return 0

        try:
            cursor = self.connection.execute(
                "SELECT MAX(version) as current_version FROM schema_version"
            )
            row = cursor.fetchone()
            return row[0] if row[0] is not None else 0
        except sqlite3.OperationalError:
            # Table doesn't exist yet
            return 0

    def get_migration_history(self) -> List[Tuple[int, str, datetime]]:
        """Get history of applied migrations."""
        if not self.connection:
            return []

        try:
            cursor = self.connection.execute(
                "SELECT version, name, applied_at FROM schema_version ORDER BY version"
            )
            return [(row[0], row[1], row[2]) for row in cursor.fetchall()]
        except sqlite3.OperationalError:
            return []

    def execute(self, sql: str, params: tuple = ()):
        """Execute SQL statement."""
        if not self.connection:
            raise RuntimeError("Database not connected")

        cursor = self.connection.cursor()
        cursor.execute(sql, params)
        self.connection.commit()
        return cursor

    def query(self, sql: str, params: tuple = ()):
        """Execute SELECT query and return results."""
        if not self.connection:
            raise RuntimeError("Database not connected")

        cursor = self.connection.cursor()
        cursor.execute(sql, params)
        return cursor.fetchall()

    def query_one(self, sql: str, params: tuple = ()):
        """Execute SELECT query and return first result."""
        if not self.connection:
            raise RuntimeError("Database not connected")

        cursor = self.connection.cursor()
        cursor.execute(sql, params)
        return cursor.fetchone()

    def close(self):
        """Close database connection."""
        self.disconnect()


# Singleton instance
_db_manager: Optional[DatabaseManager] = None


def get_db_manager(db_path: str = "veronika.db") -> DatabaseManager:
    """Get or create the global database manager instance."""
    global _db_manager
    if _db_manager is None:
        _db_manager = DatabaseManager(db_path)
    return _db_manager
