# VERONIKA AI — Setup Guide

## Prerequisites
- Windows 10/11 (primary platform)
- Python 3.11+ (verified on Python 3.13.14 in `.venv`)
- Optional: Node.js 22+/26+ (for UI & `rea-agents`), JDK 17/21 + Android SDK platform-35 (for Android APK builds)

## Quick Start (Desktop + Sync Server)
```powershell
cd "C:\Users\Swapnil\OneDrive\Desktop\claude code\VERONIKA"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Run desktop GUI
.\.venv\Scripts\python.exe main.py

# Or interactive CLI
.\.venv\Scripts\python.exe main.py --cli

# Start FastAPI cross-device sync server
$env:JWT_SECRET_KEY = "<32+ random characters>"
.\.venv\Scripts\python.exe -m uvicorn server.sync_api:app --host 127.0.0.1 --port 8000
```

## 3D UI & Living Neural Galaxy
- Desktop launches `UltronBridge` on `http://127.0.0.1:3000` (ULTRON Orb) and `http://127.0.0.1:3000/galaxy` (Living Neural Galaxy + H.O.L.O Hands + 2D Fallback).
- Press `Ctrl+G` in the desktop window to open the Living Neural Galaxy in your browser.

## Verification
```powershell
.\.venv\Scripts\python.exe scripts\verify.py
.\.venv\Scripts\python.exe -m pytest tests -q
```
