# VERONIKA — FastAPI Sync & Galaxy API Reference

Base URL: `http://127.0.0.1:8000` (use TLS/HTTPS reverse proxy or VPN before binding beyond localhost).

## Authentication & Devices
- `POST /api/auth/register` — create account (`username`, `email`, `password`)
- `POST /api/auth/login` — returns `access_token`, `refresh_token`, `user_id`, `device_id` (rate-limited against brute-force)
- `POST /api/auth/refresh` — exchange valid `refresh_token` for new tokens (enforces active device)
- `POST /api/auth/logout` — revokes current access token `jti` immediately
- `GET /api/auth/profile` / `GET /api/users/me` — authenticated owner profile
- `GET /api/devices`, `POST /api/devices/register`, `POST /api/devices/{id}/revoke`

## Cross-Device Sync (Phase 11)
- `POST /api/chat` — idempotent via `client_message_id`
- `GET /api/chat/history?since=&limit=` — incremental conversation sync
- `GET /api/chat/{conversation_id}`, `PUT /api/chat/{conversation_id}` (`expected_version` -> HTTP 409 on conflict)
- `POST /api/memory`, `GET /api/memory`, `PUT /api/memory/{id}`, `DELETE /api/memory/{id}`
- `POST /api/tasks`, `GET /api/tasks`, `PUT /api/tasks/{id}`, `DELETE /api/tasks/{id}`
- `WS /ws/sync/{device_id}/{access_token}` — account-isolated real-time device sync

## Neural Galaxy (Cross-Device)
- `GET /api/galaxy/snapshot?cluster=&types=` — real graph nodes, typed edges, clusters, and stats
- `GET /api/galaxy/activity?limit=` — recent traceable backend activity events
- `GET /api/galaxy/query?q=` — natural-language graph filter/focus query

## Audit & Health
- `GET /api/audit/logs`, `GET /health`, `GET /status`
