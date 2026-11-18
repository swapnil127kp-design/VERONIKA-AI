# Phase 9 — Backend & Auth: Foundation & Requirements

**Status:** Foundation prep (ready for implementation next session)  
**Scope:** FastAPI hardening, user accounts, device registration, REST API, WebSocket, audit logs, extended DB schema

## Phase 9 Subsystems

### 1. Database Schema (Extended)
```sql
-- New tables for Phase 9
users (id, username, email, password_hash, created_at, updated_at)
devices (id, user_id, device_name, device_token, device_type, last_seen, created_at)
sessions (id, user_id, device_id, session_token, expires_at, created_at)
audit_logs (id, user_id, action, resource, details, timestamp, ip_address)
```

### 2. FastAPI Hardening
- Security middleware (CORS, rate limiting, request validation)
- Password hashing (bcrypt)
- JWT token generation/validation
- HTTPS enforcement (production)
- Request/response logging

### 3. User Accounts
- Registration endpoint (email validation, password requirements)
- Login endpoint (credentials → JWT + refresh token)
- Password reset (email link)
- Profile management (read/update)
- Account deletion (cascading cleanup)

### 4. Device Registration
- Device ID generation (UUID)
- Device registration endpoint
- Device listing (per user)
- Device revocation (remote logout)
- Cross-device session management

### 5. REST API Surface (Per §15.1)
- `/api/v1/auth/*` — login, register, logout, refresh
- `/api/v1/user/*` — profile, settings, preferences
- `/api/v1/devices/*` — list, register, revoke
- `/api/v1/memory/*` — retrieve, search, update
- `/api/v1/tasks/*` — list, create, status
- `/api/v1/voice/*` — STT/TTS endpoints
- `/api/v1/health` — status + uptime

### 6. WebSocket (WSS) - Networked Mode
- Explicit opt-in: `server.networked_mode` config
- Only listens on `127.0.0.1` by default; `0.0.0.0` requires explicit `VERONIKA_ALLOW_EXTERNAL=true`
- Authentication: JWT bearer token on ws:// upgrade
- Event model: client sends commands, server broadcasts state updates
- Message types: command, state_update, notification, error
- Graceful disconnect/reconnect

### 7. Audit Logging
- Every action logged: user, resource, action, timestamp, ip_address, result
- Retention: 90 days default (configurable)
- Query API: `/api/v1/audit/logs` (admin only)
- Export: CSV/JSON bulk download (admin only)

## Implementation Order (Next Session)

1. **Database migrations** (extended schema)
   - Create new tables (users, devices, sessions, audit_logs)
   - Backfill user_id for existing data
   - Add indexes for performance

2. **User auth module** (models + hashing)
   - User model with password hashing (bcrypt)
   - Session token generation (JWT)
   - Login/register logic

3. **FastAPI app setup**
   - Create `server/api.py` or `server/app.py`
   - Security middleware
   - CORS configuration
   - Error handling + logging

4. **Auth endpoints** (`/api/v1/auth/*`)
   - POST /register (email, password)
   - POST /login (email, password) → JWT
   - POST /logout
   - POST /refresh (refresh_token) → new JWT
   - GET /verify (check token validity)

5. **Device endpoints** (`/api/v1/devices/*`)
   - POST /register (device_name, device_type)
   - GET / (list user's devices)
   - DELETE /{device_id} (revoke)

6. **WebSocket implementation**
   - ws:// upgrade handler
   - Connection pool management
   - Event broadcast system
   - Disconnect cleanup

7. **Audit logging system**
   - Decorator for action logging
   - Background writer (batch inserts)
   - Cleanup job (delete old logs)

8. **REST API surface**
   - Stub all endpoints per §15.1
   - Wire to existing logic (memory, tasks, voice)
   - Versioning (/api/v1/)

9. **Testing**
   - Auth flow tests (register → login → token refresh)
   - Device management tests
   - WebSocket connection tests
   - Audit log tests
   - Rate limiting tests

10. **Documentation**
    - API reference (OpenAPI/Swagger)
    - WebSocket event schema
    - Deployment guide (HTTPS, WSS, firewall)
    - Environment variables for Phase 9

## Architecture Decision Points

**Q1: Single FastAPI instance or separate service?**
- Decision: Single instance (simplifies Phase 11 sync)
- Runs alongside PyQt6 UI (different port: 8000 for FastAPI, existing port for Qt)

**Q2: Token strategy (JWT vs session cookies)?**
- Decision: JWT (stateless, mobile-friendly, works with WebSocket)
- Refresh tokens stored in DB (revocable)

**Q3: Database: extend SQLite or separate?**
- Decision: Extend existing SQLite (simpler Phase 11 sync, no extra setup)
- Schema migration: `schema_version` table to track versions

**Q4: WebSocket security: token in URL or header?**
- Decision: Authorization header during ws:// upgrade
- URL tokens deprecated (logged in plaintext by proxies)

**Q5: Audit log retention & purging?**
- Decision: 90-day default TTL; background job at midnight UTC
- Configurable via `AUDIT_LOG_RETENTION_DAYS`

## Files to Create (Phase 9)

```
server/
  ├── auth.py              (user login, token generation, password hashing)
  ├── models.py            (User, Device, Session, AuditLog dataclasses/ORM)
  ├── db_migrations.py     (schema updates, backfill scripts)
  ├── api.py               (FastAPI app, routes, middleware)
  ├── websocket.py         (ws handler, connection pool, event broadcast)
  ├── audit.py             (audit logger, retention job)
  └── config.py            (Phase 9 env vars, hardening settings)

tests/
  ├── test_auth.py         (login, register, token refresh)
  ├── test_devices.py      (device registration, revocation)
  ├── test_api.py          (all REST endpoints)
  ├── test_websocket.py    (ws connection, events, disconnect)
  ├── test_audit.py        (logging, querying, retention)
  └── test_phase9_e2e.py   (full auth flow + device + WebSocket)

docs/
  ├── PHASE_9.md           (this plan)
  ├── API_REFERENCE.md     (OpenAPI/Swagger export)
  ├── DEPLOYMENT.md        (HTTPS setup, WSS, firewall rules)
  └── WEBSOCKET_EVENTS.md  (event schema + examples)
```

## Continuity Notes for Next Session

- Total this session: **484 tests passing** (Phase 7 + Phase 8 complete)
- All Phase 8 automation modules production-ready
- Audit H-4 closed (shell directory validation enforced)
- Standing rules intact: owner controls operations, no silent actions
- Memory engine + automation foundations ready for Phase 9 integration
- Next priority: Database schema + user auth (foundation for Phases 9-13)

---

**See also:** `DEVELOPMENT_ROADMAP.md` (line 75–76) for full Phase 9 scope from directive §15.1
