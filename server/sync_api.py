"""
VERONIKA — FastAPI Sync Server
REST API for user auth, device registration, and sync coordination
Phase 9 Backend Implementation
"""
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, List
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Depends, Header, Request, WebSocket, WebSocketDisconnect, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, EmailStr
import jwt

from server.auth import (
    PasswordHasher, TokenManager, User, Device, Session, AuditLog,
    UserRepository, DeviceRepository, SessionRepository, AuditLogRepository
)
from server.db_migrations import DatabaseManager

logger = logging.getLogger(__name__)

# ============================================================================
# Request/Response Models
# ============================================================================

class RegisterRequest(BaseModel):
    """User registration request."""
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)

class LoginRequest(BaseModel):
    """User login request."""
    email: EmailStr
    password: str
    device_name: Optional[str] = None
    device_type: str = "desktop"

class LoginResponse(BaseModel):
    """Login response with tokens."""
    access_token: str
    refresh_token: str
    user_id: int
    device_id: int
    expires_in: int

class RefreshTokenRequest(BaseModel):
    """Refresh token request."""
    refresh_token: str

class DeviceRegisterRequest(BaseModel):
    """Device registration request."""
    device_name: str
    device_type: str = "desktop"

class DeviceResponse(BaseModel):
    """Device information response."""
    id: int
    device_name: str
    device_type: str
    device_token: str
    is_active: bool
    last_seen: Optional[str]

class UserResponse(BaseModel):
    """User information response."""
    id: int
    username: str
    email: str
    is_active: bool
    created_at: str

class SyncMessage(BaseModel):
    """Message for device-to-device sync."""
    message_id: str
    from_device_id: int
    to_device_id: Optional[int] = None  # None = broadcast to all devices
    message_type: str  # "chat", "task", "memory", "command"
    payload: dict
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class AuditLogResponse(BaseModel):
    """Audit log entry response."""
    id: int
    action: str
    resource: Optional[str]
    result: str
    ip_address: Optional[str]
    timestamp: str

# --- Phase 11 sync models -------------------------------------------------

class ChatMessageRequest(BaseModel):
    """One idempotent chat message from a client (offline queue safe)."""
    conversation_id: Optional[int] = None
    title: Optional[str] = Field(None, max_length=200)
    role: str = Field(..., pattern="^(user|assistant|system|tool)$")
    content: str = Field(..., min_length=1, max_length=100000)
    client_message_id: str = Field(..., min_length=1, max_length=128)

class ChatMessageResponse(BaseModel):
    id: int
    conversation_id: int
    role: str
    content: str
    client_message_id: Optional[str]
    created_at: str
    duplicate: bool = False

class ConversationUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, max_length=200)
    is_archived: Optional[bool] = None
    expected_version: int

class ChatHistoryItem(BaseModel):
    conversation_id: int
    title: Optional[str]
    version: int
    updated_at: str
    messages: List[ChatMessageResponse]

class MemoryCreateRequest(BaseModel):
    category: str = Field(..., min_length=1, max_length=50)
    content: str = Field(..., min_length=1, max_length=100000)
    source: Optional[str] = Field(None, max_length=500)
    client_memory_id: Optional[str] = Field(None, min_length=1, max_length=128)

class MemoryUpdateRequest(BaseModel):
    category: Optional[str] = Field(None, min_length=1, max_length=50)
    content: Optional[str] = Field(None, min_length=1, max_length=100000)
    expected_version: int

class MemoryResponse(BaseModel):
    id: int
    category: str
    content: str
    source: Optional[str]
    version: int
    client_memory_id: Optional[str] = None
    created_at: str
    updated_at: str
    duplicate: bool = False

class TaskCreateRequest(BaseModel):
    """One idempotent task from a client (offline queue safe)."""
    title: str = Field(..., min_length=1, max_length=500)
    description: Optional[str] = Field(None, max_length=100000)
    status: str = Field("pending", pattern="^(pending|in_progress|completed|cancelled)$")
    priority: int = Field(2, ge=1, le=4)
    due_at: Optional[str] = Field(None, max_length=64)
    client_task_id: Optional[str] = Field(None, min_length=1, max_length=128)

class TaskUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    description: Optional[str] = Field(None, max_length=100000)
    status: Optional[str] = Field(None, pattern="^(pending|in_progress|completed|cancelled)$")
    priority: Optional[int] = Field(None, ge=1, le=4)
    due_at: Optional[str] = Field(None, max_length=64)
    expected_version: int

class TaskResponse(BaseModel):
    id: int
    title: str
    description: Optional[str]
    status: str
    priority: int
    due_at: Optional[str]
    completed_at: Optional[str]
    version: int
    client_task_id: Optional[str] = None
    created_at: str
    updated_at: str
    duplicate: bool = False

# ============================================================================
# Global State & Dependencies
# ============================================================================

db_manager: Optional[DatabaseManager] = None
token_manager: Optional[TokenManager] = None
user_repo: Optional[UserRepository] = None
device_repo: Optional[DeviceRepository] = None
session_repo: Optional[SessionRepository] = None
audit_repo: Optional[AuditLogRepository] = None

# WebSocket connection manager for device sync.
# Connections are grouped by the authenticated user_id so a device can never
# receive another owner's sync traffic, even if device IDs overlap.
class ConnectionManager:
    """Manage WebSocket connections per user and device."""

    def __init__(self):
        # user_id -> list[(device_id, websocket)]
        self.active_connections: dict[int, List[tuple[int, WebSocket]]] = {}

    def _drop_locked(self, user_id: int, device_id: int, websocket: WebSocket) -> None:
        """Remove a connection. Caller must hold no lock (kept for clarity/tests)."""
        connections = self.active_connections.get(user_id)
        if not connections:
            return
        self.active_connections[user_id] = [
            (dev, ws) for (dev, ws) in connections if ws is not websocket
        ]
        if not self.active_connections[user_id]:
            del self.active_connections[user_id]

    async def connect(self, user_id: int, device_id: int, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.setdefault(user_id, []).append((device_id, websocket))
        logger.info(
            f"User {user_id} device {device_id} connected. "
            f"Active connections: {sum(len(v) for v in self.active_connections.values())}"
        )

    async def disconnect(self, user_id: int, device_id: int, websocket: WebSocket):
        self._drop_locked(user_id, device_id, websocket)
        logger.info(
            f"User {user_id} device {device_id} disconnected. "
            f"Active connections: {sum(len(v) for v in self.active_connections.values())}"
        )

    def active_device_count(self) -> int:
        return sum(len(v) for v in self.active_connections.values())

    async def broadcast_to_user(self, user_id: int, message: dict, exclude_device: Optional[int] = None):
        """Broadcast a message only to other devices owned by the same user."""
        for device_id, connection in list(self.active_connections.get(user_id, [])):
            if exclude_device is not None and device_id == exclude_device:
                continue
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"Failed to send message to user {user_id} device {device_id}: {e}")
                self._drop_locked(user_id, device_id, connection)

    async def send_to_device(self, user_id: int, device_id: int, message: dict):
        """Send a message to one device, only if it belongs to the user."""
        for dev_id, connection in list(self.active_connections.get(user_id, [])):
            if dev_id != device_id:
                continue
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"Failed to send message to user {user_id} device {device_id}: {e}")
                self._drop_locked(user_id, device_id, connection)

connection_manager = ConnectionManager()

# Phase 14 hardening: token denylist (for explicit logout) + login rate limiting
_revoked_jtis: set[str] = set()
_login_attempts: dict[str, list[float]] = {}
_RATE_WINDOW_SEC = 60.0
_MAX_LOGIN_ATTEMPTS = 25


def _check_login_rate_limit(client_ip: str) -> None:
    import time
    now = time.monotonic()
    recent = [ts for ts in _login_attempts.get(client_ip, []) if now - ts < _RATE_WINDOW_SEC]
    _login_attempts[client_ip] = recent
    if len(recent) >= _MAX_LOGIN_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Too many login attempts; try again later")


def _record_login_failure(client_ip: str) -> None:
    import time
    _login_attempts.setdefault(client_ip, []).append(time.monotonic())

# ============================================================================
# Dependency Injection
# ============================================================================

def _authenticate(authorization: Optional[str]) -> tuple[User, Optional[int]]:
    """Validate a Bearer token and return (user, device_id)."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing authorization token")

    token = authorization[7:]  # Remove "Bearer " prefix
    try:
        payload = token_manager.verify_token(token, token_type='access')
        jti = payload.get("jti")
        if jti and jti in _revoked_jtis:
            raise HTTPException(status_code=401, detail="Token has been logged out")
        user_id = payload.get('user_id')
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")

        user = user_repo.get_by_id(user_id)
        if not user or not user.is_active:
            raise HTTPException(status_code=401, detail="User not found or inactive")

        # Device revocation must take effect for already-issued access tokens.
        device_id = payload.get('device_id')
        if device_id is not None:
            device = device_repo.get_by_id(device_id)
            if not device or device.user_id != user.id or not device.is_active:
                raise HTTPException(status_code=401, detail="Device is revoked or unauthorized")

        return user, device_id
    except jwt.InvalidTokenError as e:
        raise HTTPException(status_code=401, detail=f"Invalid token: {e}")


async def get_current_user(authorization: Optional[str] = Header(None)) -> User:
    """FastAPI dependency: authenticated user."""
    user, _ = _authenticate(authorization)
    return user


async def get_current_context(authorization: Optional[str] = Header(None)) -> tuple[User, Optional[int]]:
    """FastAPI dependency: authenticated user + issuing device."""
    return _authenticate(authorization)

async def get_client_ip(request: Request) -> str:
    """Extract client IP address."""
    if request.client:
        return request.client.host
    return "unknown"

# ============================================================================
# FastAPI Lifespan & Initialization
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database and cleanup on shutdown."""
    global db_manager, token_manager, user_repo, device_repo, session_repo, audit_repo

    # Startup
    logger.info("VERONIKA Sync Server starting...")
    db_manager = DatabaseManager("veronika.db")
    db_manager.connect()
    db_manager.initialize()

    # Initialize token manager with a secret that is never a known default.
    # Without JWT_SECRET_KEY every process gets a random, ephemeral key: tokens
    # issued before a restart stop working, but nobody can forge them.
    secret_key = os.getenv("JWT_SECRET_KEY", "").strip()
    if not secret_key:
        secret_key = secrets.token_urlsafe(48)
        logger.warning(
            "JWT_SECRET_KEY is not set — generated an ephemeral signing secret. "
            "All sessions will be invalidated on restart. Set JWT_SECRET_KEY "
            "(32+ random chars) for persistent deployments."
        )
    elif len(secret_key) < 32:
        logger.warning(
            "JWT_SECRET_KEY is shorter than 32 characters; use a longer random secret."
        )
    token_manager = TokenManager(secret_key)

    # Initialize repositories
    user_repo = UserRepository(db_manager)
    device_repo = DeviceRepository(db_manager)
    session_repo = SessionRepository(db_manager)
    audit_repo = AuditLogRepository(db_manager)

    logger.info("Database initialized. Repositories ready.")

    yield

    # Shutdown
    logger.info("VERONIKA Sync Server shutting down...")
    if db_manager:
        db_manager.disconnect()

app = FastAPI(
    title="VERONIKA Sync Server",
    description="Real-time sync server for multi-device VERONIKA AI",
    version="0.9.0",
    lifespan=lifespan
)

# ============================================================================
# Health & Status
# ============================================================================

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "ok",
        "version": "0.9.0",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

@app.get("/status")
async def server_status():
    """Server status and connection info."""
    return {
        "status": "running",
        "active_devices": connection_manager.active_device_count(),
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

# ============================================================================
# Authentication Endpoints
# ============================================================================

@app.post("/api/auth/register", response_model=UserResponse)
async def register(req: RegisterRequest, client_ip: str = Depends(get_client_ip)):
    """Register new user."""
    # Check if user already exists
    if user_repo.get_by_email(req.email):
        audit_repo.log(None, "register", "user", "failure", client_ip, f"Email already registered: {req.email}")
        raise HTTPException(status_code=400, detail="Email already registered")

    if user_repo.get_by_username(req.username):
        audit_repo.log(None, "register", "user", "failure", client_ip, f"Username already taken: {req.username}")
        raise HTTPException(status_code=400, detail="Username already taken")

    # Create user
    user = User(username=req.username, email=req.email)
    user.set_password(req.password)
    user = user_repo.create(user)

    audit_repo.log(user.id, "register", "user", "success", client_ip, f"New user: {req.email}")
    logger.info(f"User registered: {user.email}")

    return UserResponse(**user.to_dict())

@app.post("/api/auth/login", response_model=LoginResponse)
async def login(req: LoginRequest, client_ip: str = Depends(get_client_ip)):
    """Authenticate user and create session."""
    _check_login_rate_limit(client_ip)
    user = user_repo.get_by_email(req.email)

    if not user or not user.verify_password(req.password):
        _record_login_failure(client_ip)
        audit_repo.log(None, "login", "user", "failure", client_ip, f"Invalid credentials: {req.email}")
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not user.is_active:
        audit_repo.log(user.id, "login", "user", "failure", client_ip, "User inactive")
        raise HTTPException(status_code=401, detail="User is inactive")

    # Register device
    device = Device(
        user_id=user.id,
        device_name=req.device_name or "Unknown Device",
        device_type=req.device_type
    )
    device = device_repo.create(device)

    # Create session
    session = Session(
        user_id=user.id,
        device_id=device.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7)
    )
    session = session_repo.create(session)

    # Generate tokens
    access_token = token_manager.generate_access_token(user.id, device.id)
    refresh_token = token_manager.generate_refresh_token(user.id, device.id)

    audit_repo.log(user.id, "login", "user", "success", client_ip, f"Device: {device.device_name}")
    logger.info(f"User login: {user.email} on {device.device_name}")

    return LoginResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user_id=user.id,
        device_id=device.id,
        expires_in=token_manager.access_token_expiry_minutes * 60
    )

@app.post("/api/auth/refresh", response_model=LoginResponse)
async def refresh_token(req: RefreshTokenRequest):
    """Refresh access token using refresh token."""
    try:
        payload = token_manager.verify_token(req.refresh_token, token_type='refresh')
        user_id = payload.get('user_id')
        device_id = payload.get('device_id')

        # Refreshing must not resurrect a revoked device or inactive user.
        user = user_repo.get_by_id(user_id)
        if not user or not user.is_active:
            raise HTTPException(status_code=401, detail="User not found or inactive")
        if device_id is not None:
            device = device_repo.get_by_id(device_id)
            if not device or device.user_id != user.id or not device.is_active:
                raise HTTPException(status_code=401, detail="Device is revoked or unauthorized")

        # Generate new tokens
        access_token = token_manager.generate_access_token(user_id, device_id)
        refresh_token = token_manager.generate_refresh_token(user_id, device_id)

        return LoginResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            user_id=user_id,
            device_id=device_id,
            expires_in=token_manager.access_token_expiry_minutes * 60
        )
    except jwt.InvalidTokenError as e:
        raise HTTPException(status_code=401, detail=f"Invalid refresh token: {e}")


@app.post("/api/auth/logout")
async def logout(
    authorization: Optional[str] = Header(None),
    user: User = Depends(get_current_user),
    client_ip: str = Depends(get_client_ip),
):
    """Revoke the current access token JTI on logout."""
    if authorization and authorization.startswith("Bearer "):
        try:
            payload = token_manager.verify_token(authorization[7:], token_type="access")
            if payload.get("jti"):
                _revoked_jtis.add(payload["jti"])
        except jwt.InvalidTokenError:
            pass
    audit_repo.log(user.id, "logout", "user", "success", client_ip, "Token revoked")
    return {"status": "logged_out"}


@app.get("/api/auth/profile", response_model=UserResponse)
async def get_auth_profile(user: User = Depends(get_current_user)):
    """Alias for /api/users/me per Master Directive §15.1."""
    return UserResponse(**user.to_dict())

# ============================================================================
# Device Management
# ============================================================================

@app.post("/api/devices/register", response_model=DeviceResponse)
async def register_device(
    req: DeviceRegisterRequest,
    user: User = Depends(get_current_user),
    client_ip: str = Depends(get_client_ip)
):
    """Register new device for authenticated user."""
    device = Device(
        user_id=user.id,
        device_name=req.device_name,
        device_type=req.device_type
    )
    device = device_repo.create(device)
    audit_repo.log(user.id, "device_register", "device", "success", client_ip, f"Device: {device.device_name}")
    return DeviceResponse(**device.to_dict())

@app.get("/api/devices", response_model=List[DeviceResponse])
async def list_devices(user: User = Depends(get_current_user)):
    """List all devices for authenticated user."""
    devices = device_repo.get_by_user(user.id)
    return [DeviceResponse(**d.to_dict()) for d in devices]

@app.post("/api/devices/{device_id}/revoke")
async def revoke_device(
    device_id: int,
    user: User = Depends(get_current_user),
    client_ip: str = Depends(get_client_ip)
):
    """Revoke access for a device."""
    device = device_repo.get_by_id(device_id)
    if not device or device.user_id != user.id:
        raise HTTPException(status_code=404, detail="Device not found")

    device_repo.revoke(device_id)
    audit_repo.log(user.id, "device_revoke", "device", "success", client_ip, f"Device ID: {device_id}")
    return {"status": "revoked"}

# ============================================================================
# User Profile
# ============================================================================

@app.get("/api/users/me", response_model=UserResponse)
async def get_me(user: User = Depends(get_current_user)):
    """Get current user profile."""
    return UserResponse(**user.to_dict())

# ============================================================================
# Chat Sync (Phase 11) — idempotent messages, per-user isolation
# ============================================================================

def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_conversation(conversation_id: int, user_id: int):
    return db_manager.query_one(
        "SELECT * FROM conversations WHERE id = ? AND user_id = ?",
        (conversation_id, user_id),
    )


def _message_response(row, duplicate: bool = False) -> ChatMessageResponse:
    return ChatMessageResponse(
        id=row["id"],
        conversation_id=row["conversation_id"],
        role=row["role"],
        content=row["content"],
        client_message_id=row["client_message_id"],
        created_at=row["created_at"],
        duplicate=duplicate,
    )


def _conversation_history(row, user_id: int) -> ChatHistoryItem:
    messages = db_manager.query(
        """
        SELECT * FROM messages
        WHERE conversation_id = ? AND user_id = ?
        ORDER BY created_at ASC, id ASC
        """,
        (row["id"], user_id),
    )
    return ChatHistoryItem(
        conversation_id=row["id"],
        title=row["title"],
        version=row["version"] if row["version"] is not None else 1,
        updated_at=row["updated_at"],
        messages=[_message_response(m) for m in messages],
    )


@app.post("/api/chat", response_model=ChatMessageResponse)
async def post_chat_message(
    req: ChatMessageRequest,
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
    client_ip: str = Depends(get_client_ip),
):
    """Append a message. Safe to retry: `client_message_id` deduplicates it."""
    user, device_id = ctx
    now = _utc_now()

    # Deduplicate before creating a conversation: a retried offline message
    # must not spawn an empty second thread. client_message_id is unique per user.
    existing = db_manager.query_one(
        "SELECT * FROM messages WHERE user_id = ? AND client_message_id = ?",
        (user.id, req.client_message_id),
    )
    if existing:
        return _message_response(existing, duplicate=True)

    if req.conversation_id is not None:
        conversation = _get_conversation(req.conversation_id, user.id)
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")
        conversation_id = conversation["id"]
    else:
        cursor = db_manager.execute(
            """
            INSERT INTO conversations (user_id, device_id, title, version, created_at, updated_at)
            VALUES (?, ?, ?, 1, ?, ?)
            """,
            (user.id, device_id, req.title or "New conversation", now, now),
        )
        conversation_id = cursor.lastrowid

    cursor = db_manager.execute(
        """
        INSERT INTO messages
            (conversation_id, user_id, device_id, role, content, client_message_id, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (conversation_id, user.id, device_id, req.role, req.content,
         req.client_message_id, now),
    )
    db_manager.execute(
        "UPDATE conversations SET updated_at = ? WHERE id = ?",
        (now, conversation_id),
    )
    audit_repo.log(user.id, "chat_message", "conversation", "success", client_ip,
                   f"Conversation {conversation_id}")

    return ChatMessageResponse(
        id=cursor.lastrowid,
        conversation_id=conversation_id,
        role=req.role,
        content=req.content,
        client_message_id=req.client_message_id,
        created_at=now,
    )


@app.get("/api/chat/history", response_model=List[ChatHistoryItem])
async def chat_history(
    since: Optional[str] = None,
    limit: int = 50,
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
):
    """Conversation history for this user, optionally changed since an ISO time."""
    user, _ = ctx
    limit = max(1, min(limit, 200))

    if since:
        rows = db_manager.query(
            """
            SELECT * FROM conversations
            WHERE user_id = ? AND updated_at >= ?
            ORDER BY updated_at DESC LIMIT ?
            """,
            (user.id, since, limit),
        )
    else:
        rows = db_manager.query(
            """
            SELECT * FROM conversations
            WHERE user_id = ? ORDER BY updated_at DESC LIMIT ?
            """,
            (user.id, limit),
        )

    return [_conversation_history(row, user.id) for row in rows]


@app.get("/api/chat/{conversation_id}", response_model=ChatHistoryItem)
async def get_conversation(
    conversation_id: int,
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
):
    """Full conversation with messages (owner only)."""
    user, _ = ctx
    row = _get_conversation(conversation_id, user.id)
    if not row:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return _conversation_history(row, user.id)


@app.put("/api/chat/{conversation_id}", response_model=ChatHistoryItem)
async def update_conversation(
    conversation_id: int,
    req: ConversationUpdateRequest,
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
):
    """Update conversation metadata with optimistic version checking."""
    user, _ = ctx
    row = _get_conversation(conversation_id, user.id)
    if not row:
        raise HTTPException(status_code=404, detail="Conversation not found")

    current_version = row["version"] if row["version"] is not None else 1
    if req.expected_version != current_version:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Conversation changed on another device",
                "current_version": current_version,
                "current_title": row["title"],
            },
        )

    now = _utc_now()
    db_manager.execute(
        """
        UPDATE conversations
        SET title = ?, is_archived = ?, version = version + 1, updated_at = ?
        WHERE id = ? AND user_id = ?
        """,
        (
            req.title if req.title is not None else row["title"],
            int(req.is_archived) if req.is_archived is not None else row["is_archived"],
            now,
            conversation_id,
            user.id,
        ),
    )
    return _conversation_history(_get_conversation(conversation_id, user.id), user.id)


# ============================================================================
# Shared Memory Sync (Phase 11)
# ============================================================================

def _memory_response(row, duplicate: bool = False) -> MemoryResponse:
    return MemoryResponse(
        id=row["id"],
        category=row["category"],
        content=row["content"],
        source=row["source"],
        version=row["version"] if row["version"] is not None else 1,
        client_memory_id=row["client_memory_id"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        duplicate=duplicate,
    )


def _get_memory(memory_id: int, user_id: int):
    return db_manager.query_one(
        "SELECT * FROM memories WHERE id = ? AND user_id = ?",
        (memory_id, user_id),
    )


@app.post("/api/memory", response_model=MemoryResponse)
async def create_memory(
    req: MemoryCreateRequest,
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
    client_ip: str = Depends(get_client_ip),
):
    """Create a shared memory. Repeat-safe when `client_memory_id` is supplied."""
    user, _ = ctx
    now = _utc_now()

    if req.client_memory_id:
        existing = db_manager.query_one(
            "SELECT * FROM memories WHERE user_id = ? AND client_memory_id = ?",
            (user.id, req.client_memory_id),
        )
        if existing:
            return _memory_response(existing, duplicate=True)

    cursor = db_manager.execute(
        """
        INSERT INTO memories
            (user_id, category, content, source, version, client_memory_id, created_at, updated_at)
        VALUES (?, ?, ?, ?, 1, ?, ?, ?)
        """,
        (user.id, req.category, req.content, req.source, req.client_memory_id, now, now),
    )
    audit_repo.log(user.id, "memory_create", "memory", "success", client_ip,
                   f"Category: {req.category}")

    row = _get_memory(cursor.lastrowid, user.id)
    return _memory_response(row)


@app.get("/api/memory", response_model=List[MemoryResponse])
async def list_memories(
    category: Optional[str] = None,
    since: Optional[str] = None,
    limit: int = 100,
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
):
    """List this user's memories, filterable by category/update time."""
    user, _ = ctx
    limit = max(1, min(limit, 500))

    sql = "SELECT * FROM memories WHERE user_id = ?"
    params: list = [user.id]
    if category:
        sql += " AND category = ?"
        params.append(category)
    if since:
        sql += " AND updated_at >= ?"
        params.append(since)
    sql += " ORDER BY updated_at DESC LIMIT ?"
    params.append(limit)

    rows = db_manager.query(sql, tuple(params))
    return [_memory_response(row) for row in rows]


@app.put("/api/memory/{memory_id}", response_model=MemoryResponse)
async def update_memory(
    memory_id: int,
    req: MemoryUpdateRequest,
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
):
    """Update a memory with optimistic version checking."""
    user, _ = ctx
    row = _get_memory(memory_id, user.id)
    if not row:
        raise HTTPException(status_code=404, detail="Memory not found")

    current_version = row["version"] if row["version"] is not None else 1
    if req.expected_version != current_version:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Memory changed on another device",
                "current_version": current_version,
                "current_content": row["content"],
            },
        )

    now = _utc_now()
    db_manager.execute(
        """
        UPDATE memories
        SET category = ?, content = ?, version = version + 1, updated_at = ?
        WHERE id = ? AND user_id = ?
        """,
        (
            req.category if req.category is not None else row["category"],
            req.content if req.content is not None else row["content"],
            now,
            memory_id,
            user.id,
        ),
    )
    return _memory_response(_get_memory(memory_id, user.id))


@app.delete("/api/memory/{memory_id}")
async def delete_memory(
    memory_id: int,
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
    client_ip: str = Depends(get_client_ip),
):
    """Permanently delete one of this user's memories."""
    user, _ = ctx
    row = _get_memory(memory_id, user.id)
    if not row:
        raise HTTPException(status_code=404, detail="Memory not found")

    db_manager.execute(
        "DELETE FROM memories WHERE id = ? AND user_id = ?",
        (memory_id, user.id),
    )
    audit_repo.log(user.id, "memory_delete", "memory", "success", client_ip,
                   f"Memory {memory_id}")
    return {"status": "deleted", "memory_id": memory_id}


# ============================================================================
# Task Sync (Phase 11)
# ============================================================================

def _task_response(row, duplicate: bool = False) -> TaskResponse:
    return TaskResponse(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        status=row["status"],
        priority=row["priority"] if row["priority"] is not None else 2,
        due_at=row["due_at"],
        completed_at=row["completed_at"],
        version=row["version"] if row["version"] is not None else 1,
        client_task_id=row["client_task_id"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        duplicate=duplicate,
    )


def _get_task(task_id: int, user_id: int):
    return db_manager.query_one(
        "SELECT * FROM tasks WHERE id = ? AND user_id = ?",
        (task_id, user_id),
    )


@app.post("/api/tasks", response_model=TaskResponse)
async def create_task(
    req: TaskCreateRequest,
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
    client_ip: str = Depends(get_client_ip),
):
    """Create a task. Repeat-safe when `client_task_id` is supplied."""
    user, _ = ctx
    now = _utc_now()

    if req.client_task_id:
        existing = db_manager.query_one(
            "SELECT * FROM tasks WHERE user_id = ? AND client_task_id = ?",
            (user.id, req.client_task_id),
        )
        if existing:
            return _task_response(existing, duplicate=True)

    completed_at = now if req.status == "completed" else None
    cursor = db_manager.execute(
        """
        INSERT INTO tasks
            (user_id, title, description, status, priority, due_at, completed_at,
             version, client_task_id, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
        """,
        (user.id, req.title, req.description, req.status, req.priority,
         req.due_at, completed_at, req.client_task_id, now, now),
    )
    audit_repo.log(user.id, "task_create", "task", "success", client_ip,
                   f"Task {cursor.lastrowid}")

    return _task_response(_get_task(cursor.lastrowid, user.id))


@app.get("/api/tasks", response_model=List[TaskResponse])
async def list_tasks(
    status: Optional[str] = None,
    since: Optional[str] = None,
    limit: int = 100,
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
):
    """List this user's tasks, filterable by status/update time."""
    user, _ = ctx
    limit = max(1, min(limit, 500))

    sql = "SELECT * FROM tasks WHERE user_id = ?"
    params: list = [user.id]
    if status:
        sql += " AND status = ?"
        params.append(status)
    if since:
        sql += " AND updated_at >= ?"
        params.append(since)
    sql += " ORDER BY updated_at DESC LIMIT ?"
    params.append(limit)

    rows = db_manager.query(sql, tuple(params))
    return [_task_response(row) for row in rows]


@app.put("/api/tasks/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: int,
    req: TaskUpdateRequest,
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
):
    """Update a task with optimistic version checking (409 on conflict)."""
    user, _ = ctx
    row = _get_task(task_id, user.id)
    if not row:
        raise HTTPException(status_code=404, detail="Task not found")

    current_version = row["version"] if row["version"] is not None else 1
    if req.expected_version != current_version:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Task changed on another device",
                "current_version": current_version,
                "current_status": row["status"],
            },
        )

    new_status = req.status if req.status is not None else row["status"]
    completed_at = row["completed_at"]
    if new_status == "completed" and row["status"] != "completed":
        completed_at = _utc_now()
    elif new_status != "completed":
        completed_at = None

    now = _utc_now()
    db_manager.execute(
        """
        UPDATE tasks
        SET title = ?, description = ?, status = ?, priority = ?, due_at = ?,
            completed_at = ?, version = version + 1, updated_at = ?
        WHERE id = ? AND user_id = ?
        """,
        (
            req.title if req.title is not None else row["title"],
            req.description if req.description is not None else row["description"],
            new_status,
            req.priority if req.priority is not None else row["priority"],
            req.due_at if req.due_at is not None else row["due_at"],
            completed_at,
            now,
            task_id,
            user.id,
        ),
    )
    return _task_response(_get_task(task_id, user.id))


@app.delete("/api/tasks/{task_id}")
async def delete_task(
    task_id: int,
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
    client_ip: str = Depends(get_client_ip),
):
    """Permanently delete one of this user's tasks."""
    user, _ = ctx
    row = _get_task(task_id, user.id)
    if not row:
        raise HTTPException(status_code=404, detail="Task not found")

    db_manager.execute(
        "DELETE FROM tasks WHERE id = ? AND user_id = ?",
        (task_id, user.id),
    )
    audit_repo.log(user.id, "task_delete", "task", "success", client_ip,
                   f"Task {task_id}")
    return {"status": "deleted", "task_id": task_id}


@app.get("/api/audit/logs", response_model=List[AuditLogResponse])
async def get_audit_logs(
    user: User = Depends(get_current_user),
    limit: int = 50,
    offset: int = 0
):
    """Get audit logs for authenticated user."""
    logs = audit_repo.get_by_user(user.id, limit, offset)
    return [AuditLogResponse(**log.to_dict()) for log in logs]


# ============================================================================
# Authenticated Neural Galaxy Endpoints (Cross-Device)
# ============================================================================

@app.get("/api/galaxy/snapshot")
async def api_galaxy_snapshot(
    cluster: Optional[str] = None,
    types: Optional[str] = None,
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
):
    from ai.galaxy.graph_manager import GraphManager
    node_types = [t for t in types.split(",") if t] if types else None
    return GraphManager().get_snapshot(node_types=node_types, cluster=cluster)


@app.get("/api/galaxy/activity")
async def api_galaxy_activity(
    limit: int = 50,
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
):
    from ai.galaxy.activity_events import ActivityEventBus
    return {"events": ActivityEventBus().recent(limit=limit)}


@app.get("/api/galaxy/query")
async def api_galaxy_query(
    q: str = "",
    ctx: tuple[User, Optional[int]] = Depends(get_current_context),
):
    from ai.galaxy.graph_query import GraphQueryEngine
    return GraphQueryEngine().query_natural_language(q)

# ============================================================================
# WebSocket Sync Endpoint
# ============================================================================

@app.websocket("/ws/sync/{device_id}/{access_token}")
async def websocket_sync_endpoint(websocket: WebSocket, device_id: int, access_token: str):
    """
    WebSocket endpoint for real-time device-to-device sync.

    Message format:
    {
        "type": "sync" | "ping" | "command",
        "payload": {...}
    }
    """
    try:
        # Validate token and device
        try:
            payload = token_manager.verify_token(access_token, token_type='access')
            token_device_id = payload.get('device_id')
            user_id = payload.get('user_id')

            if token_device_id != device_id:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Device ID mismatch")
                return

            # The device must still exist, belong to the token owner, and be
            # active. A revoked device cannot re-open a sync socket.
            device = device_repo.get_by_id(device_id)
            if not device or device.user_id != user_id or not device.is_active:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Device not authorized")
                return
        except jwt.InvalidTokenError:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid token")
            return

        await connection_manager.connect(user_id, device_id, websocket)
        logger.info(f"WebSocket connected: device_id={device_id}, user_id={user_id}")

        try:
            while True:
                data = await websocket.receive_json()
                message_type = data.get("type", "sync")

                if message_type == "ping":
                    await websocket.send_json({"type": "pong", "timestamp": datetime.now(timezone.utc).isoformat()})

                elif message_type == "sync":
                    # Route sync message to other devices
                    sync_msg = SyncMessage(**data.get("payload", {}))

                    if sync_msg.to_device_id:
                        # Send to a specific device — the manager only looks
                        # inside this user's connection pool.
                        await connection_manager.send_to_device(user_id, sync_msg.to_device_id, {
                            "type": "sync",
                            "from_device_id": device_id,
                            "payload": sync_msg.model_dump(mode="json")
                        })
                    else:
                        # Broadcast to other devices owned by the same user
                        await connection_manager.broadcast_to_user(user_id, {
                            "type": "sync",
                            "from_device_id": device_id,
                            "payload": sync_msg.model_dump(mode="json")
                        }, exclude_device=device_id)

                    logger.debug(f"Sync message routed from device {device_id}: {sync_msg.message_type}")

                elif message_type == "command":
                    # Handle commands from device
                    command = data.get("command")
                    if command == "update_last_seen":
                        device_repo.update_last_seen(device_id)

        except WebSocketDisconnect:
            await connection_manager.disconnect(user_id, device_id, websocket)
            logger.info(f"WebSocket disconnected: device_id={device_id}")
        except Exception as e:
            logger.error(f"WebSocket error (device {device_id}): {e}")
            await connection_manager.disconnect(user_id, device_id, websocket)

    except Exception as e:
        logger.error(f"WebSocket connection error: {e}")

# ============================================================================
# Error Handlers
# ============================================================================

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.detail,
            "status_code": exc.status_code,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")
