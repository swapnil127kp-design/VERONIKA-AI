# VERONIKA — Paid and Free Services Registry

**Last Updated:** 2026-11-27  
**Policy:** Free-first. Never silently activate a paid API or service.

| Capability | Free / Local Implementation | Paid Future Adapter | Current Status |
|---|---|---|---|
| LLM Reasoning & Coding | OmniRoute (`127.0.0.1:20128/v1`), Ollama (local), Gemini Free Tier, Groq Free Tier, OpenRouter `:free` models | OpenAI (`gpt-4o`), Paid Gemini/OpenRouter/Anthropic | Free/Local active; OmniRoute offline at audit; Paid gated by `ai.free_only` |
| Speech-to-Text (STT) | Vosk local offline (`en-US`, `hi-IN`), Google Web Speech (privacy-gated) | Deepgram, AssemblyAI (`ai/integrations/` / `voice/`) | Local Vosk COMPLETE; Paid = `PAID_ACCESS_REQUIRED` |
| Text-to-Speech (TTS) | `edge-tts` (AriaNeural / NeerjaNeural / ChristopherNeural), Windows SAPI5, `pydub` ULTRON DSP | ElevenLabs (`voice/`) | Free/Local COMPLETE; Paid = `PAID_ACCESS_REQUIRED` |
| Vision & OCR | Pillow + `mss` screenshot capture, Gemini Flash Vision (free tier), local OCR wrapper | Paid Cloud Vision / GPT-4o Vision | Free/Local active; OCR binary optional |
| Hand Gestures (H.O.L.O) | Local MediaPipe Hands JS/Python + Mouse/Keyboard fallback | None needed | In queue |
| Telephony & Outbound Calls | In-app / system notifications, optional Telegram Bot (free) | Retell AI, Twilio (`ai/integrations/telephony_manager.py`) | `PAID_ACCESS_REQUIRED` (adapter planned, disabled by default) |
| Calendar / Gmail / Drive | Google OAuth APIs (user's own free Google account) | Workspace Enterprise features | Adapter planned; requires user OAuth tokens |
| Reverse Engineering (REA) | `rea-agents` CLI/MCP (MIT) + local static/DOM/Python inspector + Ghidra (free) | Hopper / IDA Pro (commercial BYO license) | Adapter planned; free/local default |
| Sync & Storage | Local SQLite + FastAPI self-hosted sync server (`server/sync_api.py`) | Managed Cloud PostgreSQL / Hosted WSS | Local/Self-hosted COMPLETE |
