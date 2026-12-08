"""External Tool Armory & Integration Registry for VERONIKA AI."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class ToolConnectorInfo:
    tool_id: str
    display_name: str
    pricing_tier: str  # free | oauth_free | paid
    auth_method: str
    enabled: bool = False
    connected: bool = False
    status: str = "UNCONFIGURED"  # CONNECTED | UNCONFIGURED | PAID_ACCESS_REQUIRED | DISABLED | ERROR
    capabilities: List[str] = field(default_factory=list)
    last_error: str = ""

    def to_dict(self) -> dict:
        return {
            "tool_id": self.tool_id,
            "display_name": self.display_name,
            "pricing_tier": self.pricing_tier,
            "auth_method": self.auth_method,
            "enabled": self.enabled,
            "connected": self.connected,
            "status": self.status,
            "capabilities": self.capabilities,
            "last_error": self.last_error,
        }


class ToolRegistry:
    """Central registry for external productivity, communication, and future paid connectors."""

    def __init__(self):
        self._tools: Dict[str, ToolConnectorInfo] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        defaults = [
            ToolConnectorInfo("google_calendar", "Google Calendar", "oauth_free", "OAuth2", capabilities=["read_events", "check_conflicts", "create_event"]),
            ToolConnectorInfo("gmail", "Gmail", "oauth_free", "OAuth2", capabilities=["search_mail", "draft_mail"]),
            ToolConnectorInfo("google_drive", "Google Drive", "oauth_free", "OAuth2", capabilities=["list_files", "read_metadata"]),
            ToolConnectorInfo("google_sheets", "Google Sheets", "oauth_free", "OAuth2", capabilities=["read_sheet", "append_row"]),
            ToolConnectorInfo("github", "GitHub", "free", "PAT/OAuth", capabilities=["issues", "repos", "prs"]),
            ToolConnectorInfo("notion", "Notion", "oauth_free", "Integration Token", capabilities=["search_pages", "create_page"]),
            ToolConnectorInfo("telegram", "Telegram Bot", "free", "Bot Token", capabilities=["send_notification", "send_reminder"]),
            ToolConnectorInfo("telephony_retell", "Retell AI / Twilio Telephony", "paid", "API Key", status="PAID_ACCESS_REQUIRED", capabilities=["outbound_alert_call", "call_summary"]),
            ToolConnectorInfo("stt_deepgram", "Deepgram / AssemblyAI STT", "paid", "API Key", status="PAID_ACCESS_REQUIRED", capabilities=["cloud_transcription"]),
            ToolConnectorInfo("tts_elevenlabs", "ElevenLabs Premium TTS", "paid", "API Key", status="PAID_ACCESS_REQUIRED", capabilities=["premium_voice"]),
        ]
        for t in defaults:
            self._tools[t.tool_id] = t

    def get(self, tool_id: str) -> Optional[ToolConnectorInfo]:
        return self._tools.get(tool_id)

    def list_tools(self) -> List[dict]:
        return [t.to_dict() for t in self._tools.values()]

    def set_enabled(self, tool_id: str, enabled: bool, owner_confirmed_paid: bool = False) -> ToolConnectorInfo:
        t = self._tools[tool_id]
        if enabled and t.pricing_tier == "paid" and not owner_confirmed_paid:
            raise PermissionError(f"Tool '{tool_id}' requires paid access and explicit owner confirmation.")
        t.enabled = enabled
        if not enabled:
            t.status = "PAID_ACCESS_REQUIRED" if t.pricing_tier == "paid" else "DISABLED"
        return t
