"""Emergency Intelligence, Proactive Notifications, Telegram & Telephony (Paid-Gated) Adapters."""
from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

from security.secrets_manager import SecretsManager


@dataclass
class NotificationRule:
    quiet_start_hour: int = 23
    quiet_end_hour: int = 7
    max_per_hour: int = 10
    allowed_urgencies: tuple = ("high", "critical", "normal")


class NotificationManager:
    """Rate-limited, quiet-hour-aware notification dispatcher."""

    def __init__(self, rule: Optional[NotificationRule] = None):
        self.rule = rule or NotificationRule()
        self._sent_log: List[dict] = []

    def in_quiet_hours(self, hour: int) -> bool:
        s, e = self.rule.quiet_start_hour, self.rule.quiet_end_hour
        if s > e:
            return hour >= s or hour < e
        return s <= hour < e

    def notify(self, title: str, message: str, urgency: str = "normal", current_hour: Optional[int] = None) -> dict:
        hr = datetime.now().hour if current_hour is None else current_hour
        if self.in_quiet_hours(hr) and urgency != "critical":
            return {"sent": False, "reason": "Suppressed during quiet hours", "urgency": urgency}
        if len(self._sent_log) >= self.rule.max_per_hour and urgency != "critical":
            return {"sent": False, "reason": "Notification frequency cap reached"}
        entry = {
            "title": title,
            "message": message,
            "urgency": urgency,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self._sent_log.append(entry)
        return {"sent": True, "notification": entry}

    def history(self) -> List[dict]:
        return list(self._sent_log)


class TelegramAgent:
    """Optional Telegram Bot connector (requires explicit bot token + owner authorization)."""

    def __init__(self, bot_token: Optional[str] = None, chat_id: Optional[str] = None):
        self.bot_token = bot_token or SecretsManager.get_secret("telegram")
        self.chat_id = chat_id

    def is_configured(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    def send_message(self, text: str, authorized: bool = False) -> dict:
        if not authorized:
            return {"sent": False, "requires_approval": True, "reason": "Explicit owner authorization required to send external Telegram message."}
        if not self.is_configured():
            return {"sent": False, "reason": "Telegram bot token or chat_id not configured."}

        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload = json.dumps({"chat_id": self.chat_id, "text": text}).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                return {"sent": resp.status == 200, "status_code": resp.status}
        except Exception as exc:
            return {"sent": False, "reason": str(exc)}


class TelephonyManager:
    """Future-ready Telephony adapter (Retell AI / Twilio) — PAID_ACCESS_REQUIRED by default."""

    def __init__(self, provider: str = "retell_ai", enabled: bool = False, paid_confirmed: bool = False):
        self.provider = provider
        self.enabled = enabled
        self.paid_confirmed = paid_confirmed

    def get_status(self) -> dict:
        key = SecretsManager.get_secret(self.provider)
        if not (self.enabled and self.paid_confirmed and key):
            return {
                "available": False,
                "status": "PAID_ACCESS_REQUIRED",
                "provider": self.provider,
                "reason": "Paid telephony credentials not configured or not owner-approved.",
            }
        return {"available": True, "status": "READY", "provider": self.provider}

    def place_call(self, phone_number: str, summary: str, owner_approved: bool = False) -> dict:
        st = self.get_status()
        if not st["available"]:
            return {"placed": False, **st}
        if not owner_approved:
            return {"placed": False, "requires_approval": True, "reason": "Outbound call requires explicit owner confirmation."}
        return {"placed": False, "status": "PAID_ACCESS_REQUIRED", "reason": "Live telephony provider transport not attached."}
