"""Tests for External Tool Armory, CalendarAgent, Notifications, Telephony, FocusMode, and Security."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ai.focus import FocusManager
from ai.integrations import CalendarAgent, NotificationManager, NotificationRule, TelegramAgent, TelephonyManager, ToolRegistry
from automation.safety_controls import GlobalStopController
from memory.database import Database
from security import AccessControl, LocalAuditLogger, SecretsManager


def test_tool_registry_blocks_silent_paid_activation():
    reg = ToolRegistry()
    telephony = reg.get("telephony_retell")
    assert telephony is not None
    assert telephony.status == "PAID_ACCESS_REQUIRED"

    with pytest.raises(PermissionError):
        reg.set_enabled("telephony_retell", True, owner_confirmed_paid=False)

    tm = TelephonyManager()
    assert tm.get_status()["status"] == "PAID_ACCESS_REQUIRED"
    assert tm.place_call("+910000000000", "Test")["placed"] is False


def test_calendar_conflict_detection_and_approval(tmp_path):
    db = Database(db_path=tmp_path / "cal.db")
    cal = CalendarAgent(database=db)

    unapproved = cal.schedule_event("Provider Sync Review", "2026-11-30T10:00:00", 60, approved=False)
    assert unapproved["created"] is False
    assert unapproved["requires_approval"] is True

    created = cal.schedule_event("Provider Sync Review", "2026-11-30T10:00:00", 60, approved=True)
    assert created["created"] is True

    conflict = cal.schedule_event("Overlapping Meeting", "2026-11-30T10:30:00", 30, approved=True)
    assert conflict["created"] is False
    assert len(conflict["conflicts"]) == 1


def test_notifications_quiet_hours_telegram_auth_focus_and_security(tmp_path):
    nm = NotificationManager(NotificationRule(quiet_start_hour=23, quiet_end_hour=7))
    assert nm.notify("Build", "Normal msg", urgency="normal", current_hour=1)["sent"] is False
    assert nm.notify("Alert", "Critical msg", urgency="critical", current_hour=1)["sent"] is True

    tg = TelegramAgent(bot_token="fake-token", chat_id="123")
    assert tg.send_message("Hi", authorized=False)["requires_approval"] is True

    db = Database(db_path=tmp_path / "focus.db")
    fm = FocusManager(database=db)
    sess = fm.start_session("Implement Android Companion", 25)
    assert fm.update_status(sess.session_id, "completed") is True
    assert fm.list_sessions()[0]["status"] == "completed"

    GlobalStopController.get_instance().reset()
    ac = AccessControl()
    ok_l1, _ = ac.authorize("read_file")
    assert ok_l1 is True
    ok_l4, _ = ac.authorize("delete_file", approved=False)
    assert ok_l4 is False

    audit = LocalAuditLogger(database=db)
    audit.record("swapnil", "test_action", "success", details={"token": SecretsManager.redact("secret-token-1234")})
    assert audit.recent()[0]["action"] == "test_action"
