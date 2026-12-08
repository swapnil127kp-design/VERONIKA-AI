"""Unified access-control wrapper bridging PermissionLevelManager and emergency controls."""
from __future__ import annotations

from typing import Tuple

from automation.permission_levels import ActionType, PermissionLevel, get_permission_manager
from automation.safety_controls import GlobalStopController


class AccessControl:
    """Checks both L1-L4 permission levels and Global STOP emergency state."""

    def __init__(self):
        self.permissions = get_permission_manager()
        self.stop_ctrl = GlobalStopController.get_instance()

    def authorize(self, action: str, target_path: str = "", approved: bool = False) -> Tuple[bool, str]:
        if self.stop_ctrl.is_halted:
            return False, "Blocked: Global STOP is active."
        try:
            action_enum = ActionType(action)
        except ValueError:
            action_enum = ActionType.RUN_SHELL
        level = self.permissions.get_permission_level(action_enum)
        if target_path:
            ok, reason = self.permissions.validate_action(action_enum, path=target_path)
            if not ok:
                return False, reason or "Forbidden target path"
        if level in (PermissionLevel.L3_SHELL_GIT, PermissionLevel.L4_DANGEROUS) and not approved:
            return False, f"Explicit approval required for {level.name} action '{action}'."
        return True, f"Authorized ({level.name})"
