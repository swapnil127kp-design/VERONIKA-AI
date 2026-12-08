# VERONIKA AI v1.0.0 — PC-only Release

**Windows 10 / 11 (x64) · Per-user installer · No administrator rights required**

VERONIKA is a personal, multi-agent AI desktop assistant: one consistent
identity (VERONIKA / FRIDAY / ULTRON) across multiple AI providers, with
persistent memory, voice, automation and a holographic interface.

## Highlights

- **Multi-provider AI engine** — OpenAI, Google Gemini, Groq, OpenRouter,
  OmniRoute/Ollama-compatible local gateways, Smart Model Routing and Model Scout.
- **Personas & entities** — VERONIKA, FRIDAY (tactical) and ULTRON (guardian),
  with relationship overlays.
- **Voice engine** — push-to-talk STT (offline Vosk en-US / hi-IN + cloud),
  Edge-TTS / Windows SAPI5, wake word, barge-in interruption.
- **Persistent memory** — SQLite conversation memory, notes, reminders and
  a Second Brain knowledge index.
- **PC automation & coding** — permission-gated actions (L1–L4), terminal,
  Git manager, self-correction loop, task orchestrator.
- **3D holographic UI** — local orb bridge and Neural Galaxy served on
  `127.0.0.1:3000` by the bundled app.
- **Multi-agent system** — coordinator + specialized agents, fast reflex
  router, runtime REA (reverse-engineering assistant).
- **Security** — API keys in Windows Credential Manager; dangerous paths
  blacklisted; confirmations for destructive actions.

## Android Companion — Coming Soon

The Android app is **not part of this release**. The PC build is fully
self-contained; phone pairing and cross-device sync are intentionally
disabled and will arrive in a future update.

## Install

1. Download `VERONIKA-Setup-1.0.0.exe`.
2. Run it. It installs per-user to `%LOCALAPPDATA%\Programs\VERONIKA`
   and creates Desktop + Start Menu shortcuts.
3. Open VERONIKA and add your API key in **Settings → AI**.

Uninstall via **Windows Settings → Apps → VERONIKA AI** (user data in
`%APPDATA%\Veronika AI` is preserved).

## Verification

- Test suite: **580 passed, 2 skipped**.
- Installer size: **108.1 MB**.
- SHA-256: `D7D05E4AA3C87C6980ABE244FE4423E1912066018638CAABB0FE81C01AA26C68`
- Smoke-tested: window opens, orb/Neural Galaxy served on `:3000`,
  no phone-sync port exposed.
