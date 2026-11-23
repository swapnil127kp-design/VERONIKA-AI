"""
VERONIKA — User Authentication Models
Password hashing, JWT tokens, user management
"""
import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional
import uuid
import jwt
import logging

logger = logging.getLogger(__name__)


class PasswordHasher:
    """Password hashing using PBKDF2 (stdlib, no external deps for Phase 9)."""

    @staticmethod
    def hash_password(password: str, salt: Optional[bytes] = None) -> tuple[str, str]:
        """
        Hash password with salt.

        Args:
            password: Plain text password
            salt: Optional salt (generated if not provided)

        Returns:
            Tuple of (hashed_password, salt) both as hex strings
        """
        if not salt:
            salt = secrets.token_bytes(32)
        else:
            salt = bytes.fromhex(salt)

        # PBKDF2 with SHA256, 100k iterations
        hashed = hashlib.pbkdf2_hmac(
            'sha256',
            password.encode('utf-8'),
            salt,
            100000,
            dklen=32
        )

        return hashed.hex(), salt.hex()

    @staticmethod
    def verify_password(password: str, stored_hash: str, stored_salt: str) -> bool:
        """
        Verify password against stored hash.

        Args:
            password: Plain text password to verify
            stored_hash: Stored hash (hex string)
            stored_salt: Stored salt (hex string)

        Returns:
            True if password matches, False otherwise
        """
        computed_hash, _ = PasswordHasher.hash_password(password, stored_salt)
        # Constant-time comparison to prevent timing attacks
        return secrets.compare_digest(computed_hash, stored_hash)


class TokenManager:
    """JWT token generation and validation."""

    def __init__(self, secret_key: str, algorithm: str = "HS256"):
        """
        Initialize token manager.

        Args:
            secret_key: Secret key for signing tokens
            algorithm: JWT algorithm (default HS256)
        """
        self.secret_key = secret_key
        self.algorithm = algorithm
        self.access_token_expiry_minutes = 30  # Short-lived access tokens
        self.refresh_token_expiry_days = 7     # Longer-lived refresh tokens

    def generate_access_token(self, user_id: int, device_id: Optional[int] = None) -> str:
        """
        Generate access token.

        Args:
            user_id: User ID
            device_id: Optional device ID

        Returns:
            JWT access token
        """
        payload = {
            'user_id': user_id,
            'device_id': device_id,
            'type': 'access',
            'iat': datetime.now(timezone.utc),
            'exp': datetime.now(timezone.utc) + timedelta(minutes=self.access_token_expiry_minutes),
            'jti': secrets.token_urlsafe(16),  # Unique token ID for revocation
        }

        try:
            token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
            return token
        except Exception as e:
            logger.error(f"Failed to generate access token: {e}")
            raise

    def generate_refresh_token(self, user_id: int, device_id: Optional[int] = None) -> str:
        """
        Generate refresh token.

        Args:
            user_id: User ID
            device_id: Optional device ID

        Returns:
            JWT refresh token
        """
        payload = {
            'user_id': user_id,
            'device_id': device_id,
            'type': 'refresh',
            'iat': datetime.now(timezone.utc),
            'exp': datetime.now(timezone.utc) + timedelta(days=self.refresh_token_expiry_days),
            'jti': secrets.token_urlsafe(16),
        }

        try:
            token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
            return token
        except Exception as e:
            logger.error(f"Failed to generate refresh token: {e}")
            raise

    def verify_token(self, token: str, token_type: str = 'access') -> dict:
        """
        Verify and decode token.

        Args:
            token: JWT token
            token_type: Expected token type ('access' or 'refresh')

        Returns:
            Decoded payload

        Raises:
            jwt.InvalidTokenError: If token is invalid or expired
        """
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])

            # Verify token type
            if payload.get('type') != token_type:
                raise jwt.InvalidTokenError(f"Invalid token type: expected {token_type}")

            return payload

        except jwt.ExpiredSignatureError:
            raise jwt.InvalidTokenError("Token has expired")
        except jwt.InvalidTokenError as e:
            raise jwt.InvalidTokenError(f"Invalid token: {e}")


@dataclass
class User:
    """User model."""
    id: Optional[int] = None
    username: str = ""
    email: str = ""
    password_hash: str = ""
    password_salt: str = ""
    is_active: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def set_password(self, password: str):
        """Set password (hashes and stores salt)."""
        self.password_hash, self.password_salt = PasswordHasher.hash_password(password)

    def verify_password(self, password: str) -> bool:
        """Verify password."""
        return PasswordHasher.verify_password(password, self.password_hash, self.password_salt)

    def to_dict(self) -> dict:
        """Convert to dictionary (excluding password hash/salt)."""
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


@dataclass
class Device:
    """Device registration model."""
    id: Optional[int] = None
    user_id: int = 0
    device_name: str = ""
    device_token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    device_type: str = "desktop"  # desktop, mobile, tablet, etc.
    last_seen: Optional[datetime] = None
    is_active: bool = True
    created_at: Optional[datetime] = None

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'device_name': self.device_name,
            'device_token': self.device_token,
            'device_type': self.device_type,
            'last_seen': self.last_seen.isoformat() if self.last_seen else None,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


@dataclass
class Session:
    """Session model for tracking user sessions across devices."""
    id: Optional[int] = None
    user_id: int = 0
    device_id: Optional[int] = None
    session_token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    refresh_token: Optional[str] = None
    expires_at: Optional[datetime] = None
    is_active: bool = True
    created_at: Optional[datetime] = None

    def is_expired(self) -> bool:
        """Check if session has expired."""
        return self.expires_at is not None and datetime.utcnow() > self.expires_at

    def to_dict(self) -> dict:
        """Convert to dictionary (excluding tokens)."""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'device_id': self.device_id,
            'expires_at': self.expires_at.isoformat() if self.expires_at else None,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


@dataclass
class AuditLog:
    """Audit log entry for security and compliance."""
    id: Optional[int] = None
    user_id: Optional[int] = None
    action: str = ""
    resource: Optional[str] = None
    details: Optional[str] = None
    result: str = "success"  # success, failure
    ip_address: Optional[str] = None
    timestamp: Optional[datetime] = None

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'action': self.action,
            'resource': self.resource,
            'details': self.details,
            'result': self.result,
            'ip_address': self.ip_address,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
        }


class UserRepository:
    """Data access layer for users."""

    def __init__(self, db_manager):
        """Initialize with database manager."""
        self.db = db_manager

    def create(self, user: User) -> User:
        """Create new user."""
        cursor = self.db.execute(
            """
            INSERT INTO users (username, email, password_hash, password_salt)
            VALUES (?, ?, ?, ?)
            """,
            (user.username, user.email, user.password_hash, user.password_salt)
        )

        user.id = cursor.lastrowid
        user.created_at = datetime.utcnow()
        user.updated_at = datetime.utcnow()
        return user

    def get_by_id(self, user_id: int) -> Optional[User]:
        """Get user by ID."""
        row = self.db.query_one(
            "SELECT * FROM users WHERE id = ?",
            (user_id,)
        )

        if not row:
            return None

        return self._row_to_user(row)

    def get_by_email(self, email: str) -> Optional[User]:
        """Get user by email."""
        row = self.db.query_one(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        )

        if not row:
            return None

        return self._row_to_user(row)

    def get_by_username(self, username: str) -> Optional[User]:
        """Get user by username."""
        row = self.db.query_one(
            "SELECT * FROM users WHERE username = ?",
            (username,)
        )

        if not row:
            return None

        return self._row_to_user(row)

    def update(self, user: User) -> User:
        """Update user."""
        user.updated_at = datetime.utcnow()

        self.db.execute(
            """
            UPDATE users
            SET username = ?, email = ?, password_hash = ?, password_salt = ?,
                is_active = ?, updated_at = ?
            WHERE id = ?
            """,
            (user.username, user.email, user.password_hash, user.password_salt,
             user.is_active, user.updated_at, user.id)
        )

        return user

    def delete(self, user_id: int) -> bool:
        """Delete user (cascades to devices, sessions)."""
        self.db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        return True

    @staticmethod
    def _row_to_user(row) -> User:
        """Convert database row to User object."""
        return User(
            id=row['id'],
            username=row['username'],
            email=row['email'],
            password_hash=row['password_hash'],
            password_salt=row['password_salt'] if row['password_salt'] else '',
            is_active=row['is_active'],
            created_at=datetime.fromisoformat(row['created_at']) if row['created_at'] else None,
            updated_at=datetime.fromisoformat(row['updated_at']) if row['updated_at'] else None,
        )


class DeviceRepository:
    """Data access layer for devices."""

    def __init__(self, db_manager):
        """Initialize with database manager."""
        self.db = db_manager

    def create(self, device: Device) -> Device:
        """Create new device."""
        cursor = self.db.execute(
            """
            INSERT INTO devices (user_id, device_name, device_token, device_type)
            VALUES (?, ?, ?, ?)
            """,
            (device.user_id, device.device_name, device.device_token, device.device_type)
        )

        device.id = cursor.lastrowid
        device.created_at = datetime.utcnow()
        device.last_seen = datetime.utcnow()
        return device

    def get_by_user(self, user_id: int) -> list[Device]:
        """Get all devices for user."""
        rows = self.db.query(
            "SELECT * FROM devices WHERE user_id = ? AND is_active = 1 ORDER BY last_seen DESC",
            (user_id,)
        )

        return [self._row_to_device(row) for row in rows]

    def get_by_token(self, token: str) -> Optional[Device]:
        """Get device by token."""
        row = self.db.query_one(
            "SELECT * FROM devices WHERE device_token = ?",
            (token,)
        )

        if not row:
            return None

        return self._row_to_device(row)

    def update_last_seen(self, device_id: int):
        """Update last_seen timestamp."""
        self.db.execute(
            "UPDATE devices SET last_seen = ? WHERE id = ?",
            (datetime.utcnow(), device_id)
        )

    def revoke(self, device_id: int) -> bool:
        """Revoke device (remote logout)."""
        self.db.execute(
            "UPDATE devices SET is_active = 0 WHERE id = ?",
            (device_id,)
        )
        return True

    def get_by_id(self, device_id: int) -> Optional[Device]:
        """Get device by ID."""
        row = self.db.query_one(
            "SELECT * FROM devices WHERE id = ?",
            (device_id,)
        )
        if not row:
            return None
        return self._row_to_device(row)

    @staticmethod
    def _row_to_device(row) -> Device:
        """Convert database row to Device object."""
        return Device(
            id=row['id'],
            user_id=row['user_id'],
            device_name=row['device_name'],
            device_token=row['device_token'],
            device_type=row['device_type'],
            last_seen=datetime.fromisoformat(row['last_seen']) if row['last_seen'] else None,
            is_active=row['is_active'],
            created_at=datetime.fromisoformat(row['created_at']) if row['created_at'] else None,
        )


class SessionRepository:
    """Data access layer for sessions."""

    def __init__(self, db_manager):
        """Initialize with database manager."""
        self.db = db_manager

    def create(self, session: Session) -> Session:
        """Create new session."""
        cursor = self.db.execute(
            """
            INSERT INTO sessions (user_id, device_id, session_token, refresh_token, expires_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session.user_id, session.device_id, session.session_token, session.refresh_token, session.expires_at)
        )
        session.id = cursor.lastrowid
        session.created_at = datetime.now(timezone.utc)
        return session

    def get_by_token(self, token: str) -> Optional[Session]:
        """Get session by token."""
        row = self.db.query_one(
            "SELECT * FROM sessions WHERE session_token = ? AND is_active = 1",
            (token,)
        )
        if not row:
            return None
        return self._row_to_session(row)

    def invalidate(self, session_id: int) -> bool:
        """Invalidate session (logout)."""
        self.db.execute(
            "UPDATE sessions SET is_active = 0 WHERE id = ?",
            (session_id,)
        )
        return True

    @staticmethod
    def _row_to_session(row) -> Session:
        """Convert database row to Session object."""
        return Session(
            id=row['id'],
            user_id=row['user_id'],
            device_id=row['device_id'],
            session_token=row['session_token'],
            refresh_token=row['refresh_token'],
            expires_at=datetime.fromisoformat(row['expires_at']) if row['expires_at'] else None,
            is_active=row['is_active'],
            created_at=datetime.fromisoformat(row['created_at']) if row['created_at'] else None,
        )


class AuditLogRepository:
    """Data access layer for audit logs."""

    def __init__(self, db_manager):
        """Initialize with database manager."""
        self.db = db_manager

    def log(self, user_id: Optional[int], action: str, resource: Optional[str],
            result: str, ip_address: Optional[str], details: Optional[str] = None):
        """Create audit log entry."""
        log = AuditLog(
            user_id=user_id,
            action=action,
            resource=resource,
            result=result,
            ip_address=ip_address,
            details=details,
            timestamp=datetime.now(timezone.utc)
        )
        self.db.execute(
            """
            INSERT INTO audit_logs (user_id, action, resource, result, ip_address, details, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (log.user_id, log.action, log.resource, log.result, log.ip_address, log.details, log.timestamp)
        )
        return log

    def get_by_user(self, user_id: int, limit: int = 50, offset: int = 0) -> list[AuditLog]:
        """Get audit logs for user."""
        rows = self.db.query(
            """
            SELECT * FROM audit_logs WHERE user_id = ?
            ORDER BY timestamp DESC LIMIT ? OFFSET ?
            """,
            (user_id, limit, offset)
        )
        return [self._row_to_audit_log(row) for row in rows]

    def get_by_action(self, action: str, limit: int = 50) -> list[AuditLog]:
        """Get audit logs by action type."""
        rows = self.db.query(
            """
            SELECT * FROM audit_logs WHERE action = ?
            ORDER BY timestamp DESC LIMIT ?
            """,
            (action, limit)
        )
        return [self._row_to_audit_log(row) for row in rows]

    @staticmethod
    def _row_to_audit_log(row) -> AuditLog:
        """Convert database row to AuditLog object."""
        return AuditLog(
            id=row['id'],
            user_id=row['user_id'],
            action=row['action'],
            resource=row['resource'],
            details=row['details'],
            result=row['result'],
            ip_address=row['ip_address'],
            timestamp=datetime.fromisoformat(row['timestamp']) if row['timestamp'] else None,
        )
