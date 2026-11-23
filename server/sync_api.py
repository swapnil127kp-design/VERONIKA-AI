"""
VERONIKA — FastAPI Sync Server
REST API for user auth, device registration, and sync coordination
Phase 9 Backend Implementation
"""
import logging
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

# ============================================================================
# Global State & Dependencies
# ============================================================================

db_manager: Optional[DatabaseManager] = None
token_manager: Optional[TokenManager] = None
user_repo: Optional[UserRepository] = None
device_repo: Optional[DeviceRepository] = None
session_repo: Optional[SessionRepository] = None
audit_repo: Optional[AuditLogRepository] = None

# WebSocket connection manager for device sync
class ConnectionManager:
    """Manage WebSocket connections per device."""
    def __init__(self):
        self.active_connections: dict[int, List[WebSocket]] = {}

    async def connect(self, device_id: int, websocket: WebSocket):
        await websocket.accept()
        if device_id not in self.active_connections:
            self.active_connections[device_id] = []
        self.active_connections[device_id].append(websocket)
        logger.info(f"Device {device_id} connected. Active devices: {len(self.active_connections)}")

    async def disconnect(self, device_id: int, websocket: WebSocket):
        if device_id in self.active_connections:
            self.active_connections[device_id].remove(websocket)
            if not self.active_connections[device_id]:
                del self.active_connections[device_id]
        logger.info(f"Device {device_id} disconnected. Active devices: {len(self.active_connections)}")

    async def broadcast(self, message: dict, exclude_device: Optional[int] = None):
        """Broadcast message to all connected devices."""
        for device_id, connections in self.active_connections.items():
            if exclude_device and device_id == exclude_device:
                continue
            for connection in connections[:]:  # Copy list to avoid modification during iteration
                try:
                    await connection.send_json(message)
                except Exception as e:
                    logger.error(f"Failed to send message to device {device_id}: {e}")
                    self.active_connections[device_id].remove(connection)

    async def send_to_device(self, device_id: int, message: dict):
        """Send message to specific device."""
        if device_id in self.active_connections:
            for connection in self.active_connections[device_id][:]:
                try:
                    await connection.send_json(message)
                except Exception as e:
                    logger.error(f"Failed to send message to device {device_id}: {e}")
                    self.active_connections[device_id].remove(connection)

connection_manager = ConnectionManager()

# ============================================================================
# Dependency Injection
# ============================================================================

async def get_current_user(authorization: Optional[str] = Header(None)) -> User:
    """Extract and validate user from Bearer token."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing authorization token")

    token = authorization[7:]  # Remove "Bearer " prefix
    try:
        payload = token_manager.verify_token(token, token_type='access')
        user_id = payload.get('user_id')
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")

        user = user_repo.get_by_id(user_id)
        if not user or not user.is_active:
            raise HTTPException(status_code=401, detail="User not found or inactive")
        return user
    except jwt.InvalidTokenError as e:
        raise HTTPException(status_code=401, detail=f"Invalid token: {e}")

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

    # Initialize token manager with secret key from environment
    import os
    secret_key = os.getenv("JWT_SECRET_KEY", "dev-secret-key-change-in-production")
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
        "active_devices": len(connection_manager.active_connections),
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
    user = user_repo.get_by_email(req.email)

    if not user or not user.verify_password(req.password):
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
        except jwt.InvalidTokenError:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid token")
            return

        await connection_manager.connect(device_id, websocket)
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
                        # Send to specific device
                        await connection_manager.send_to_device(sync_msg.to_device_id, {
                            "type": "sync",
                            "from_device_id": device_id,
                            "payload": sync_msg.dict()
                        })
                    else:
                        # Broadcast to all devices of this user
                        await connection_manager.broadcast({
                            "type": "sync",
                            "from_device_id": device_id,
                            "payload": sync_msg.dict()
                        }, exclude_device=device_id)

                    logger.debug(f"Sync message routed from device {device_id}: {sync_msg.message_type}")

                elif message_type == "command":
                    # Handle commands from device
                    command = data.get("command")
                    if command == "update_last_seen":
                        device_repo.update_last_seen(device_id)

        except WebSocketDisconnect:
            await connection_manager.disconnect(device_id, websocket)
            logger.info(f"WebSocket disconnected: device_id={device_id}")
        except Exception as e:
            logger.error(f"WebSocket error (device {device_id}): {e}")
            await connection_manager.disconnect(device_id, websocket)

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
