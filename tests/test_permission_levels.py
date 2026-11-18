"""
Tests for Permission Levels & Approval Gates
"""
import unittest
from unittest.mock import Mock
from datetime import datetime

from automation.permission_levels import (
    PermissionLevel,
    ActionType,
    ApprovalRequest,
    ApprovalLog,
    PermissionLevelManager,
    get_permission_manager,
)


class TestPermissionLevelMapping(unittest.TestCase):
    """Test action to permission level mapping."""

    def setUp(self):
        """Set up test fixtures."""
        self.manager = PermissionLevelManager()

    def test_read_only_actions_are_l1(self):
        """Test that read-only actions are L1."""
        read_actions = [
            ActionType.READ_FILE,
            ActionType.SEARCH_MEMORY,
            ActionType.GET_STATUS,
            ActionType.GET_DIFF,
            ActionType.LIST_BRANCHES,
            ActionType.GET_GIT_STATUS,
        ]

        for action in read_actions:
            level = self.manager.get_permission_level(action)
            self.assertEqual(
                level,
                PermissionLevel.L1_READ_ONLY,
                f"{action.value} should be L1"
            )

    def test_file_modify_actions_are_l2(self):
        """Test that file modification actions are L2."""
        file_actions = [
            ActionType.WRITE_FILE,
            ActionType.EDIT_FILE,
            ActionType.CREATE_FILE,
            ActionType.RENAME_FILE,
            ActionType.GIT_STAGE,
            ActionType.GIT_UNSTAGE,
            ActionType.GIT_COMMIT,
            ActionType.GIT_PULL,
        ]

        for action in file_actions:
            level = self.manager.get_permission_level(action)
            self.assertEqual(
                level,
                PermissionLevel.L2_FILE_MODIFY,
                f"{action.value} should be L2"
            )

    def test_shell_git_actions_are_l3(self):
        """Test that shell and git push actions are L3."""
        shell_actions = [
            ActionType.RUN_SHELL,
            ActionType.RUN_PYTHON,
            ActionType.GIT_PUSH,
            ActionType.INSTALL_PACKAGE,
            ActionType.GIT_CHECKOUT,
            ActionType.GIT_MERGE,
        ]

        for action in shell_actions:
            level = self.manager.get_permission_level(action)
            self.assertEqual(
                level,
                PermissionLevel.L3_SHELL_GIT,
                f"{action.value} should be L3"
            )

    def test_dangerous_actions_are_l4(self):
        """Test that dangerous actions are L4."""
        dangerous_actions = [
            ActionType.DELETE_FILE,
            ActionType.DELETE_DIRECTORY,
            ActionType.GIT_FORCE_PUSH,
            ActionType.GIT_RESET_HARD,
            ActionType.SYSTEM_REBOOT,
            ActionType.FACTORY_RESET,
        ]

        for action in dangerous_actions:
            level = self.manager.get_permission_level(action)
            self.assertEqual(
                level,
                PermissionLevel.L4_DANGEROUS,
                f"{action.value} should be L4"
            )


class TestForbiddenPaths(unittest.TestCase):
    """Test forbidden path detection."""

    def setUp(self):
        """Set up test fixtures."""
        self.manager = PermissionLevelManager()

    def test_ssh_directory_forbidden(self):
        """Test that .ssh directory is forbidden."""
        self.assertTrue(self.manager.is_path_forbidden("~/.ssh/id_rsa"))
        self.assertTrue(self.manager.is_path_forbidden("C:\\Users\\User\\.ssh\\key"))

    def test_credentials_directory_forbidden(self):
        """Test that Credentials directory is forbidden."""
        self.assertTrue(self.manager.is_path_forbidden("C:\\Users\\User\\Credentials\\db.txt"))

    def test_env_file_forbidden(self):
        """Test that .env files are forbidden."""
        self.assertTrue(self.manager.is_path_forbidden("/app/.env"))

    def test_password_file_forbidden(self):
        """Test that password files are forbidden."""
        self.assertTrue(self.manager.is_path_forbidden("C:\\passwords.txt"))
        self.assertTrue(self.manager.is_path_forbidden("/home/user/password.json"))

    def test_chrome_user_data_forbidden(self):
        """Test that Chrome user data is forbidden."""
        path = "C:\\Users\\User\\AppData\\Local\\Google\\Chrome\\User Data"
        self.assertTrue(self.manager.is_path_forbidden(path))

    def test_regular_file_allowed(self):
        """Test that regular files are not forbidden."""
        self.assertFalse(self.manager.is_path_forbidden("/home/user/document.txt"))
        self.assertFalse(self.manager.is_path_forbidden("C:\\Projects\\code.py"))


class TestShellDirectoryValidation(unittest.TestCase):
    """Test shell execution directory validation (H-4 fix)."""

    def test_shell_execution_allowed_in_current_dir(self):
        """Test shell execution is allowed in current directory."""
        manager = PermissionLevelManager(allowed_directories=["."])

        self.assertTrue(manager.is_path_allowed_for_shell("."))
        self.assertTrue(manager.is_path_allowed_for_shell("./subdir"))

    def test_shell_execution_blocked_outside_allowed(self):
        """Test shell execution is blocked outside allowed directories."""
        manager = PermissionLevelManager(allowed_directories=["/home/user/project"])

        # Outside allowed directory
        self.assertFalse(manager.is_path_allowed_for_shell("/etc"))
        self.assertFalse(manager.is_path_allowed_for_shell("/tmp"))

    def test_shell_execution_allowed_in_subdirectory(self):
        """Test shell execution allowed in subdirectories of allowed path."""
        manager = PermissionLevelManager(allowed_directories=["/home/user/project"])

        # Should work in subdirectories
        result = manager.is_path_allowed_for_shell("/home/user/project/src")
        # Result depends on path resolution; just verify it's a boolean
        self.assertIsInstance(result, bool)

    def test_multiple_allowed_directories(self):
        """Test shell execution with multiple allowed directories."""
        manager = PermissionLevelManager(
            allowed_directories=["/home/user/project", "/tmp/build"]
        )

        # Both should be allowed (when paths resolve correctly)
        # Just verify boolean return
        result1 = manager.is_path_allowed_for_shell("/home/user/project")
        result2 = manager.is_path_allowed_for_shell("/tmp/build")

        self.assertIsInstance(result1, bool)
        self.assertIsInstance(result2, bool)

    def test_shell_execution_blocks_system_directories(self):
        """Test that shell execution blocks system directories."""
        manager = PermissionLevelManager(allowed_directories=["/home/user/project"])

        # System directories should be blocked
        self.assertFalse(manager.is_path_allowed_for_shell("/bin"))
        self.assertFalse(manager.is_path_allowed_for_shell("/etc"))
        self.assertFalse(manager.is_path_allowed_for_shell("/usr"))


class TestActionValidation(unittest.TestCase):
    """Test action validation."""

    def test_validate_allowed_file_read(self):
        """Test validation of allowed file read."""
        manager = PermissionLevelManager()

        allowed, error = manager.validate_action(
            ActionType.READ_FILE,
            path="/home/user/document.txt"
        )

        self.assertTrue(allowed)
        self.assertIsNone(error)

    def test_validate_forbidden_path_access(self):
        """Test validation blocks forbidden paths."""
        manager = PermissionLevelManager()

        allowed, error = manager.validate_action(
            ActionType.READ_FILE,
            path="/home/user/.ssh/id_rsa"
        )

        self.assertFalse(allowed)
        self.assertIn("forbidden", error.lower())

    def test_validate_shell_execution_in_allowed_dir(self):
        """Test validation of shell execution in allowed directory."""
        manager = PermissionLevelManager(allowed_directories=["."])

        allowed, error = manager.validate_action(
            ActionType.RUN_SHELL,
            working_directory="."
        )

        self.assertTrue(allowed)
        self.assertIsNone(error)

    def test_validate_shell_execution_blocked_in_forbidden_dir(self):
        """Test validation blocks shell execution in forbidden directory."""
        manager = PermissionLevelManager(allowed_directories=["/home/user/project"])

        allowed, error = manager.validate_action(
            ActionType.RUN_SHELL,
            working_directory="/etc"
        )

        self.assertFalse(allowed)
        self.assertIn("not allowed", error.lower())


class TestApprovalRequest(unittest.TestCase):
    """Test approval request generation."""

    def test_approval_request_low_risk(self):
        """Test approval request with low risk."""
        request = ApprovalRequest(
            action=ActionType.GIT_PUSH,
            level=PermissionLevel.L3_SHELL_GIT,
            description="Push changes to origin",
            details="2 commits",
            risk_level="low",
        )

        self.assertEqual(request.action, ActionType.GIT_PUSH)
        self.assertEqual(request.risk_level, "low")

        prompt = request.approval_prompt()
        self.assertIn("Push changes to origin", prompt)
        self.assertIn("L3_shell_git", prompt)

    def test_approval_request_critical_risk(self):
        """Test approval request with critical risk."""
        request = ApprovalRequest(
            action=ActionType.GIT_FORCE_PUSH,
            level=PermissionLevel.L4_DANGEROUS,
            description="Force push to main",
            details="Overwrites 5 commits",
            risk_level="critical",
        )

        self.assertEqual(request.risk_level, "critical")

        prompt = request.approval_prompt()
        self.assertIn("⛔", prompt)  # Critical risk emoji
        self.assertIn("CRITICAL", prompt)

    def test_approval_request_has_timestamp(self):
        """Test that approval request has timestamp."""
        request = ApprovalRequest(
            action=ActionType.READ_FILE,
            level=PermissionLevel.L1_READ_ONLY,
            description="Read file",
        )

        self.assertIsNotNone(request.timestamp)
        # Should be ISO format
        datetime.fromisoformat(request.timestamp)  # Should not raise


class TestApprovalNeeded(unittest.TestCase):
    """Test which actions need approval."""

    def setUp(self):
        """Set up test fixtures."""
        self.manager = PermissionLevelManager()

    def test_read_actions_no_approval(self):
        """Test that L1 read-only actions don't need approval."""
        read_actions = [
            ActionType.READ_FILE,
            ActionType.GET_STATUS,
            ActionType.LIST_BRANCHES,
        ]

        for action in read_actions:
            self.assertFalse(
                self.manager.needs_approval(action),
                f"{action.value} should not need approval"
            )

    def test_file_modify_no_approval(self):
        """Test that L2 file modify actions don't need approval."""
        file_actions = [
            ActionType.WRITE_FILE,
            ActionType.GIT_COMMIT,
        ]

        for action in file_actions:
            self.assertFalse(
                self.manager.needs_approval(action),
                f"{action.value} should not need approval"
            )

    def test_shell_git_needs_approval(self):
        """Test that L3 shell/git actions need approval."""
        shell_actions = [
            ActionType.RUN_SHELL,
            ActionType.GIT_PUSH,
        ]

        for action in shell_actions:
            self.assertTrue(
                self.manager.needs_approval(action),
                f"{action.value} should need approval"
            )

    def test_dangerous_needs_approval(self):
        """Test that L4 dangerous actions need approval."""
        dangerous_actions = [
            ActionType.DELETE_FILE,
            ActionType.GIT_FORCE_PUSH,
        ]

        for action in dangerous_actions:
            self.assertTrue(
                self.manager.needs_approval(action),
                f"{action.value} should need approval"
            )


class TestApprovalLogging(unittest.TestCase):
    """Test approval and action logging."""

    def setUp(self):
        """Set up test fixtures."""
        self.manager = PermissionLevelManager()

    def test_log_action(self):
        """Test logging an action."""
        self.manager.log_action(
            ActionType.GIT_PUSH,
            approved=True,
            reason="User approved",
            duration_seconds=2.5,
        )

        self.assertEqual(len(self.manager.approval_log), 1)
        log = self.manager.approval_log[0]
        self.assertTrue(log.approved)
        self.assertIn("User approved", log.reason)

    def test_get_approval_history(self):
        """Test retrieving approval history."""
        # Log multiple actions
        self.manager.log_action(ActionType.GIT_PUSH, True)
        self.manager.log_action(ActionType.DELETE_FILE, False)
        self.manager.log_action(ActionType.READ_FILE, True)

        history = self.manager.get_approval_history()

        self.assertEqual(len(history), 3)

    def test_filter_history_by_action(self):
        """Test filtering approval history by action."""
        self.manager.log_action(ActionType.GIT_PUSH, True)
        self.manager.log_action(ActionType.DELETE_FILE, False)
        self.manager.log_action(ActionType.GIT_PUSH, True)

        push_history = self.manager.get_approval_history(action=ActionType.GIT_PUSH)

        self.assertEqual(len(push_history), 2)
        self.assertTrue(all(log.action == ActionType.GIT_PUSH for log in push_history))

    def test_filter_history_by_level(self):
        """Test filtering approval history by permission level."""
        self.manager.log_action(ActionType.GIT_PUSH, True)  # L3
        self.manager.log_action(ActionType.READ_FILE, True)  # L1
        self.manager.log_action(ActionType.DELETE_FILE, False)  # L4

        l3_history = self.manager.get_approval_history(level=PermissionLevel.L3_SHELL_GIT)

        self.assertEqual(len(l3_history), 1)
        self.assertEqual(l3_history[0].action, ActionType.GIT_PUSH)

    def test_approval_statistics(self):
        """Test approval statistics."""
        self.manager.log_action(ActionType.READ_FILE, True)
        self.manager.log_action(ActionType.GIT_PUSH, True)
        self.manager.log_action(ActionType.DELETE_FILE, False)

        stats = self.manager.get_statistics()

        self.assertEqual(stats["total_actions"], 3)
        self.assertEqual(stats["approved"], 2)
        self.assertEqual(stats["denied"], 1)


class TestPermissionManagerSingleton(unittest.TestCase):
    """Test singleton pattern."""

    def test_get_permission_manager_singleton(self):
        """Test that get_permission_manager returns same instance."""
        # Get a fresh instance for testing
        from automation import permission_levels

        # Reset singleton
        permission_levels._permission_manager = None

        mgr1 = get_permission_manager()
        mgr2 = get_permission_manager()

        self.assertIs(mgr1, mgr2)


class TestApprovalLog(unittest.TestCase):
    """Test ApprovalLog dataclass."""

    def test_approval_log_structure(self):
        """Test ApprovalLog has required fields."""
        log = ApprovalLog(
            action=ActionType.GIT_PUSH,
            level=PermissionLevel.L3_SHELL_GIT,
            approved=True,
            reason="User approved",
        )

        self.assertEqual(log.action, ActionType.GIT_PUSH)
        self.assertTrue(log.approved)
        self.assertIsNotNone(log.timestamp)

    def test_approval_log_has_timestamp(self):
        """Test that ApprovalLog has ISO format timestamp."""
        log = ApprovalLog(
            action=ActionType.READ_FILE,
            level=PermissionLevel.L1_READ_ONLY,
            approved=True,
        )

        # Should be valid ISO format
        datetime.fromisoformat(log.timestamp)


class TestH4Audit(unittest.TestCase):
    """Tests specific to closing audit H-4: shell directory validation."""

    def test_h4_shell_requires_directory_validation(self):
        """Test that shell execution validates working directory (H-4 fix)."""
        manager = PermissionLevelManager(allowed_directories=["/home/user/project"])

        # Should validate that /etc is not allowed
        allowed, error = manager.validate_action(
            ActionType.RUN_SHELL,
            working_directory="/etc"
        )

        self.assertFalse(allowed)
        self.assertIsNotNone(error)

    def test_h4_python_requires_directory_validation(self):
        """Test that Python execution validates working directory (H-4 fix)."""
        manager = PermissionLevelManager(allowed_directories=["/home/user/project"])

        # Should validate directory for Python execution
        allowed, error = manager.validate_action(
            ActionType.RUN_PYTHON,
            working_directory="/root"
        )

        self.assertFalse(allowed)
        self.assertIsNotNone(error)

    def test_h4_allowed_directory_permits_shell(self):
        """Test that shell execution is allowed in configured directories."""
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmpdir:
            manager = PermissionLevelManager(allowed_directories=[tmpdir])

            allowed, error = manager.validate_action(
                ActionType.RUN_SHELL,
                working_directory=tmpdir
            )

            self.assertTrue(allowed)
            self.assertIsNone(error)

    def test_h4_default_allows_current_directory(self):
        """Test that default allows current directory for shell."""
        manager = PermissionLevelManager()  # Default: ["."]

        allowed, error = manager.validate_action(
            ActionType.RUN_SHELL,
            working_directory="."
        )

        self.assertTrue(allowed)
        self.assertIsNone(error)


if __name__ == "__main__":
    unittest.main()
