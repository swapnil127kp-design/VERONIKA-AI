"""
VERONIKA AI - Permission Levels & Approval Gates
Implements L1/L2/L3/L4 permission levels with comprehensive action classification.
Closes audit H-4: shell execution now subject to directory validation before execution.
"""
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import List, Optional, Dict, Set, Callable

logger = logging.getLogger(__name__)


class PermissionLevel(Enum):
    """Permission levels for automation actions."""
    L1_READ_ONLY = "L1_read_only"           # File read, memory search, status checks
    L2_FILE_MODIFY = "L2_file_modify"       # Write/edit/create files (non-destructive)
    L3_SHELL_GIT = "L3_shell_git"           # Execute commands, git push, apt install
    L4_DANGEROUS = "L4_dangerous"           # rm -rf, password reset, factory reset


class ActionType(Enum):
    """Classification of automation actions."""
    # L1: Read-only operations
    READ_FILE = "read_file"
    SEARCH_MEMORY = "search_memory"
    GET_STATUS = "get_status"
    GET_DIFF = "get_diff"
    LIST_BRANCHES = "list_branches"
    GET_GIT_STATUS = "get_git_status"

    # L2: File modifications
    WRITE_FILE = "write_file"
    EDIT_FILE = "edit_file"
    CREATE_FILE = "create_file"
    RENAME_FILE = "rename_file"
    GIT_STAGE = "git_stage"
    GIT_UNSTAGE = "git_unstage"
    GIT_COMMIT = "git_commit"
    GIT_PULL = "git_pull"

    # L3: Shell + Git push
    RUN_SHELL = "run_shell"
    RUN_PYTHON = "run_python"
    GIT_PUSH = "git_push"
    INSTALL_PACKAGE = "install_package"
    GIT_CHECKOUT = "git_checkout"
    GIT_MERGE = "git_merge"

    # L4: Dangerous operations
    DELETE_FILE = "delete_file"
    DELETE_DIRECTORY = "delete_directory"
    GIT_FORCE_PUSH = "git_force_push"
    GIT_RESET_HARD = "git_reset_hard"
    SYSTEM_REBOOT = "system_reboot"
    FACTORY_RESET = "factory_reset"


@dataclass
class ApprovalRequest:
    """Request for user approval of an action."""
    action: ActionType
    level: PermissionLevel
    description: str
    details: str = ""
    risk_level: str = "medium"  # low, medium, high, critical
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def approval_prompt(self) -> str:
        """Generate user-facing approval prompt."""
        risk_emoji = {
            "low": "🟢",
            "medium": "🟡",
            "high": "🔴",
            "critical": "⛔",
        }.get(self.risk_level, "❓")

        prompt = f"{risk_emoji} **{self.description}**\n"
        if self.details:
            prompt += f"\nDetails: {self.details}\n"
        prompt += f"\nPermission Level: {self.level.value}"
        prompt += f"\nRisk Level: {self.risk_level.upper()}"

        return prompt


@dataclass
class ApprovalLog:
    """Record of an approval decision."""
    action: ActionType
    level: PermissionLevel
    approved: bool
    reason: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    user_id: Optional[str] = None
    duration_seconds: float = 0.0


class PermissionLevelManager:
    """
    Manages permission levels and approval gates for all automation actions.

    Implements L1-L4 permission system:
    - L1 (Read-only): Silent operations, no approval needed
    - L2 (File-modify): File operations, approval optional (config-dependent)
    - L3 (Shell+Git): Shell execution, git push, requires explicit approval
    - L4 (Dangerous): Destructive operations, strict warnings, confirmation required

    Closes audit H-4: Shell execution now validated against allowed directories
    before execution, not just before file access.
    """

    # Action to permission level mapping
    ACTION_LEVELS: Dict[ActionType, PermissionLevel] = {
        # L1: Read-only
        ActionType.READ_FILE: PermissionLevel.L1_READ_ONLY,
        ActionType.SEARCH_MEMORY: PermissionLevel.L1_READ_ONLY,
        ActionType.GET_STATUS: PermissionLevel.L1_READ_ONLY,
        ActionType.GET_DIFF: PermissionLevel.L1_READ_ONLY,
        ActionType.LIST_BRANCHES: PermissionLevel.L1_READ_ONLY,
        ActionType.GET_GIT_STATUS: PermissionLevel.L1_READ_ONLY,

        # L2: File modify
        ActionType.WRITE_FILE: PermissionLevel.L2_FILE_MODIFY,
        ActionType.EDIT_FILE: PermissionLevel.L2_FILE_MODIFY,
        ActionType.CREATE_FILE: PermissionLevel.L2_FILE_MODIFY,
        ActionType.RENAME_FILE: PermissionLevel.L2_FILE_MODIFY,
        ActionType.GIT_STAGE: PermissionLevel.L2_FILE_MODIFY,
        ActionType.GIT_UNSTAGE: PermissionLevel.L2_FILE_MODIFY,
        ActionType.GIT_COMMIT: PermissionLevel.L2_FILE_MODIFY,
        ActionType.GIT_PULL: PermissionLevel.L2_FILE_MODIFY,

        # L3: Shell + Git push
        ActionType.RUN_SHELL: PermissionLevel.L3_SHELL_GIT,
        ActionType.RUN_PYTHON: PermissionLevel.L3_SHELL_GIT,
        ActionType.GIT_PUSH: PermissionLevel.L3_SHELL_GIT,
        ActionType.INSTALL_PACKAGE: PermissionLevel.L3_SHELL_GIT,
        ActionType.GIT_CHECKOUT: PermissionLevel.L3_SHELL_GIT,
        ActionType.GIT_MERGE: PermissionLevel.L3_SHELL_GIT,

        # L4: Dangerous
        ActionType.DELETE_FILE: PermissionLevel.L4_DANGEROUS,
        ActionType.DELETE_DIRECTORY: PermissionLevel.L4_DANGEROUS,
        ActionType.GIT_FORCE_PUSH: PermissionLevel.L4_DANGEROUS,
        ActionType.GIT_RESET_HARD: PermissionLevel.L4_DANGEROUS,
        ActionType.SYSTEM_REBOOT: PermissionLevel.L4_DANGEROUS,
        ActionType.FACTORY_RESET: PermissionLevel.L4_DANGEROUS,
    }

    # Paths that must never be accessed (forbidden patterns)
    FORBIDDEN_PATTERNS = [
        r"[/\\]\.ssh([/\\]|$)",
        r"[/\\]\.gnupg([/\\]|$)",
        r"[/\\]Credentials([/\\]|$)",
        r"[/\\]Login Data",
        r"[/\\]\.password",
        r"[/\\]\.env$",
        r"[/\\]passwords?\.",
        r"[/\\]private[_\s]?key",
        r"[/\\]AppData[/\\].*[/\\]Google[/\\]Chrome[/\\]User Data([/\\]|$)",
        r"[/\\]AppData[/\\].*[/\\]Mozilla[/\\]Firefox[/\\]Profiles([/\\]|$)",
    ]

    def __init__(
        self,
        allowed_directories: Optional[List[str]] = None,
        approval_callback: Optional[Callable[[ApprovalRequest], bool]] = None,
    ):
        """
        Initialize Permission Level Manager.

        Args:
            allowed_directories: List of dirs allowed for shell execution (default: current dir)
            approval_callback: Function to call for approval requests (returns bool)
        """
        self.allowed_directories = allowed_directories or ["."]
        self.approval_callback = approval_callback
        self._compiled_forbidden = [
            re.compile(p, re.IGNORECASE) for p in self.FORBIDDEN_PATTERNS
        ]
        self.approval_log: List[ApprovalLog] = []

    def get_permission_level(self, action: ActionType) -> PermissionLevel:
        """Get the permission level required for an action."""
        return self.ACTION_LEVELS.get(action, PermissionLevel.L4_DANGEROUS)

    def is_path_forbidden(self, path: str) -> bool:
        """Check if a path matches forbidden patterns."""
        path_str = str(Path(path).resolve())
        for pattern in self._compiled_forbidden:
            if pattern.search(path_str):
                logger.warning("Access denied to forbidden path: %s", path_str)
                return True
        return False

    def is_path_allowed_for_shell(self, working_directory: str) -> bool:
        """
        Check if a working directory is allowed for shell execution.

        Audit H-4 fix: Shell execution now validated against allowed_directories
        BEFORE execution, not just file access afterward.

        Args:
            working_directory: Directory where shell command will execute

        Returns:
            True if directory is in allowed list, False otherwise
        """
        if not working_directory:
            working_directory = "."

        resolved_cwd = Path(working_directory).resolve()

        for allowed_dir in self.allowed_directories:
            try:
                resolved_allowed = Path(allowed_dir).resolve()
                # Check if cwd is within allowed directory (or is the allowed directory)
                resolved_cwd.relative_to(resolved_allowed)
                return True
            except ValueError:
                # Not under this allowed directory
                continue

        logger.warning(
            "Shell execution blocked: working_directory %s not in allowed list: %s",
            working_directory,
            self.allowed_directories,
        )
        return False

    def validate_action(
        self,
        action: ActionType,
        path: Optional[str] = None,
        working_directory: Optional[str] = None,
    ) -> tuple[bool, Optional[str]]:
        """
        Validate if an action is allowed.

        Args:
            action: Action type to validate
            path: File path (for file operations)
            working_directory: Working directory (for shell operations)

        Returns:
            Tuple of (is_allowed, error_message)
        """
        # Check forbidden paths
        if path and self.is_path_forbidden(path):
            return False, f"Path is forbidden: {path}"

        # Check shell working directory (H-4 fix)
        if action in [ActionType.RUN_SHELL, ActionType.RUN_PYTHON]:
            if not self.is_path_allowed_for_shell(working_directory or "."):
                return False, f"Shell execution not allowed in directory: {working_directory}"

        return True, None

    def request_approval(
        self,
        action: ActionType,
        description: str,
        details: str = "",
        risk_level: str = "medium",
    ) -> ApprovalRequest:
        """
        Create an approval request for an action.

        Args:
            action: Action type
            description: Human-readable description
            details: Additional details
            risk_level: Risk assessment (low, medium, high, critical)

        Returns:
            ApprovalRequest object
        """
        level = self.get_permission_level(action)
        return ApprovalRequest(
            action=action,
            level=level,
            description=description,
            details=details,
            risk_level=risk_level,
        )

    def needs_approval(self, action: ActionType) -> bool:
        """Check if an action requires approval."""
        level = self.get_permission_level(action)
        # L1 never needs approval; L3-L4 always need approval
        return level in [
            PermissionLevel.L3_SHELL_GIT,
            PermissionLevel.L4_DANGEROUS,
        ]

    async def check_approval(
        self,
        action: ActionType,
        description: str,
        details: str = "",
        risk_level: str = "medium",
    ) -> bool:
        """
        Check approval for an action (async).

        Args:
            action: Action type
            description: Human-readable description
            details: Additional details
            risk_level: Risk assessment

        Returns:
            True if approved, False if denied
        """
        if not self.needs_approval(action):
            return True

        request = self.request_approval(action, description, details, risk_level)

        if not self.approval_callback:
            logger.warning("No approval callback configured; denying action: %s", action)
            return False

        approved = self.approval_callback(request)

        level = self.get_permission_level(action)
        log_entry = ApprovalLog(
            action=action,
            level=level,
            approved=approved,
            reason=f"User {'approved' if approved else 'denied'}: {description}",
        )
        self.approval_log.append(log_entry)

        return approved

    def log_action(
        self,
        action: ActionType,
        approved: bool,
        reason: str = "",
        duration_seconds: float = 0.0,
    ):
        """Log an action execution."""
        level = self.get_permission_level(action)
        log_entry = ApprovalLog(
            action=action,
            level=level,
            approved=approved,
            reason=reason,
            duration_seconds=duration_seconds,
        )
        self.approval_log.append(log_entry)

    def get_approval_history(
        self,
        action: Optional[ActionType] = None,
        level: Optional[PermissionLevel] = None,
        limit: int = 100,
    ) -> List[ApprovalLog]:
        """
        Get approval/action history.

        Args:
            action: Filter by action type (None = all)
            level: Filter by permission level (None = all)
            limit: Maximum entries to return

        Returns:
            List of ApprovalLog entries (most recent first)
        """
        filtered = self.approval_log

        if action:
            filtered = [log for log in filtered if log.action == action]

        if level:
            filtered = [log for log in filtered if log.level == level]

        # Return most recent first
        return sorted(
            filtered,
            key=lambda x: x.timestamp,
            reverse=True,
        )[:limit]

    def get_statistics(self) -> Dict[str, int]:
        """Get approval statistics."""
        return {
            "total_actions": len(self.approval_log),
            "approved": sum(1 for log in self.approval_log if log.approved),
            "denied": sum(1 for log in self.approval_log if not log.approved),
            "l1_actions": sum(1 for log in self.approval_log if log.level == PermissionLevel.L1_READ_ONLY),
            "l2_actions": sum(1 for log in self.approval_log if log.level == PermissionLevel.L2_FILE_MODIFY),
            "l3_actions": sum(1 for log in self.approval_log if log.level == PermissionLevel.L3_SHELL_GIT),
            "l4_actions": sum(1 for log in self.approval_log if log.level == PermissionLevel.L4_DANGEROUS),
        }


# Singleton instance
_permission_manager: Optional[PermissionLevelManager] = None


def get_permission_manager(
    allowed_directories: Optional[List[str]] = None,
    approval_callback: Optional[Callable[[ApprovalRequest], bool]] = None,
) -> PermissionLevelManager:
    """Get or create the global Permission Manager instance."""
    global _permission_manager
    if _permission_manager is None:
        _permission_manager = PermissionLevelManager(
            allowed_directories=allowed_directories,
            approval_callback=approval_callback,
        )
    return _permission_manager
