"""
Tests for Git Manager
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

from automation.git_manager import (
    GitManager,
    GitStatus,
    GitFileStatus,
    GitRepositoryStatus,
    GitOperationResult,
    get_git_manager,
)
from automation.terminal_manager import TerminalManager, ExecutionStatus


class TestGitManager(unittest.TestCase):
    """Test suite for GitManager."""

    def setUp(self):
        """Set up test fixtures with a temporary git repository."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo_path = self.temp_dir.name

        # Initialize a git repository
        subprocess.run(
            ["git", "init"],
            cwd=self.repo_path,
            capture_output=True,
            check=True,
        )

        # Configure git user (required for commits)
        subprocess.run(
            ["git", "config", "user.name", "Test User"],
            cwd=self.repo_path,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.email", "test@example.com"],
            cwd=self.repo_path,
            capture_output=True,
        )

        # Create and commit initial file
        test_file = Path(self.repo_path) / "README.md"
        test_file.write_text("# Test Repository\n")
        subprocess.run(
            ["git", "add", "README.md"],
            cwd=self.repo_path,
            capture_output=True,
            check=True,
        )
        subprocess.run(
            ["git", "commit", "-m", "Initial commit"],
            cwd=self.repo_path,
            capture_output=True,
            check=True,
        )

        self.manager = GitManager(repo_path=self.repo_path)

    def tearDown(self):
        """Clean up temporary directory."""
        self.temp_dir.cleanup()

    # ===== Basic Status Tests =====

    def test_get_status_clean_repository(self):
        """Test status of clean repository."""
        status = self.manager.get_status()

        self.assertEqual(status.status, GitStatus.CLEAN)
        self.assertIn(status.branch, ["main", "master", "HEAD"])
        self.assertEqual(len(status.files), 0)

    def test_get_status_with_modified_file(self):
        """Test status detection with modified file."""
        # Modify existing file
        test_file = Path(self.repo_path) / "README.md"
        test_file.write_text("# Test Repository\nModified content\n")

        status = self.manager.get_status()

        self.assertEqual(status.status, GitStatus.DIRTY)
        self.assertGreater(len(status.files), 0)

    def test_get_status_with_untracked_file(self):
        """Test status detection with untracked file."""
        # Create untracked file
        new_file = Path(self.repo_path) / "new_file.txt"
        new_file.write_text("New content\n")

        status = self.manager.get_status()

        self.assertEqual(status.status, GitStatus.DIRTY)
        self.assertTrue(any(f.path == "new_file.txt" for f in status.files))

    def test_get_branch_name(self):
        """Test branch name detection."""
        status = self.manager.get_status()

        # Should be a valid branch name
        self.assertNotIn(status.branch, ["", "unknown"])

    # ===== Staging Tests =====

    def test_stage_file(self):
        """Test staging a file."""
        # Create and modify file
        test_file = Path(self.repo_path) / "new_file.txt"
        test_file.write_text("Test content\n")

        # Stage the file
        result = self.manager.stage(["new_file.txt"])

        self.assertTrue(result.success)
        self.assertIn("Staged", result.message)

    def test_stage_multiple_files(self):
        """Test staging multiple files."""
        # Create multiple files
        (Path(self.repo_path) / "file1.txt").write_text("content1\n")
        (Path(self.repo_path) / "file2.txt").write_text("content2\n")

        # Stage both
        result = self.manager.stage(["file1.txt", "file2.txt"])

        self.assertTrue(result.success)

    def test_stage_empty_list(self):
        """Test staging with empty file list."""
        result = self.manager.stage([])

        self.assertFalse(result.success)
        self.assertIn("No files", result.message)

    def test_unstage_file(self):
        """Test unstaging a file."""
        # Create file
        test_file = Path(self.repo_path) / "new_file.txt"
        test_file.write_text("Test content\n")

        # Stage it
        self.manager.stage(["new_file.txt"])

        # Unstage it
        result = self.manager.unstage(["new_file.txt"])

        self.assertTrue(result.success)
        self.assertIn("Unstaged", result.message)

    # ===== Commit Tests =====

    def test_commit_with_message(self):
        """Test creating a commit."""
        # Create and stage file
        test_file = Path(self.repo_path) / "new_file.txt"
        test_file.write_text("Test content\n")
        self.manager.stage(["new_file.txt"])

        # Commit
        result = self.manager.commit("Add new file")

        self.assertTrue(result.success)
        self.assertIn("Commit created", result.message)

    def test_commit_empty_message(self):
        """Test commit with empty message."""
        test_file = Path(self.repo_path) / "new_file.txt"
        test_file.write_text("Test content\n")
        self.manager.stage(["new_file.txt"])

        result = self.manager.commit("")

        self.assertFalse(result.success)
        self.assertIn("empty", result.message.lower())

    def test_commit_with_author(self):
        """Test commit with specified author."""
        test_file = Path(self.repo_path) / "new_file.txt"
        test_file.write_text("Test content\n")
        self.manager.stage(["new_file.txt"])

        result = self.manager.commit(
            "Test commit",
            author="Author Name <author@example.com>"
        )

        self.assertTrue(result.success)

    def test_commit_no_changes(self):
        """Test commit with no staged changes."""
        result = self.manager.commit("Empty commit")

        # Git should fail (unless allow_empty=True)
        self.assertFalse(result.success)

    def test_commit_allow_empty(self):
        """Test empty commit creation."""
        result = self.manager.commit("Empty commit", allow_empty=True)

        self.assertTrue(result.success)

    # ===== Diff Tests =====

    def test_get_diff_unstaged_changes(self):
        """Test getting diff of unstaged changes."""
        # Modify file
        test_file = Path(self.repo_path) / "README.md"
        test_file.write_text("# Test Repository\nNew line\n")

        # Get diff
        diff = self.manager.get_diff()

        self.assertIn("README.md", diff)

    def test_get_diff_specific_file(self):
        """Test getting diff for specific file."""
        # Modify file
        test_file = Path(self.repo_path) / "README.md"
        test_file.write_text("# Test Repository\nNew line\n")

        # Create another file
        (Path(self.repo_path) / "other.txt").write_text("other content\n")

        # Get diff for specific file
        diff = self.manager.get_diff(paths=["README.md"])

        self.assertIn("README.md", diff)

    # ===== Remote Info Tests =====

    def test_get_remote_info(self):
        """Test getting remote information."""
        # Add a remote
        subprocess.run(
            ["git", "remote", "add", "origin", "https://github.com/test/repo.git"],
            cwd=self.repo_path,
            capture_output=True,
        )

        remotes = self.manager.get_remote_info()

        self.assertIn("origin", remotes)
        self.assertIn("github.com", remotes["origin"])

    def test_get_remote_info_no_remotes(self):
        """Test getting remotes when none exist."""
        remotes = self.manager.get_remote_info()

        # Empty dict if no remotes
        self.assertEqual(len(remotes), 0)

    # ===== Branch Tests =====

    def test_get_branch_list_local(self):
        """Test getting list of local branches."""
        branches = self.manager.get_branch_list(remote=False)

        # Should have at least one branch
        self.assertGreater(len(branches), 0)
        self.assertIn(self.manager.get_status().branch, branches)

    def test_create_and_list_branches(self):
        """Test creating a branch."""
        # Create a new branch
        subprocess.run(
            ["git", "checkout", "-b", "test-branch"],
            cwd=self.repo_path,
            capture_output=True,
            check=True,
        )

        branches = self.manager.get_branch_list(remote=False)

        self.assertIn("test-branch", branches)

    # ===== Status Enum Tests =====

    def test_git_file_status_display(self):
        """Test GitFileStatus status_display property."""
        file_status = GitFileStatus(path="test.txt", status="M")
        self.assertEqual(file_status.status_display, "Modified")

        file_status2 = GitFileStatus(path="test.txt", status="A")
        self.assertEqual(file_status2.status_display, "Added")

        file_status3 = GitFileStatus(path="test.txt", status="??")
        self.assertEqual(file_status3.status_display, "Untracked")

    def test_repository_status_properties(self):
        """Test GitRepositoryStatus properties."""
        status = GitRepositoryStatus(
            status=GitStatus.DIRTY,
            branch="main",
            ahead=2,
            behind=1,
        )

        self.assertTrue(status.is_ahead_of_remote)
        self.assertTrue(status.is_behind_remote)

    # ===== Push Tests (approval required) =====

    def test_push_operation_result(self):
        """Test push result structure."""
        # This is mainly a structure test since we can't actually push
        result = GitOperationResult(
            success=True,
            message="Push completed",
            details="Details here",
        )

        self.assertTrue(result.success)
        self.assertIn("Push", result.message)

    # ===== Error Handling Tests =====

    def test_non_git_directory(self):
        """Test initialization with non-git directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(ValueError):
                GitManager(repo_path=tmpdir)

    def test_git_manager_singleton(self):
        """Test get_git_manager singleton behavior."""
        mgr1 = get_git_manager(repo_path=self.repo_path)
        mgr2 = get_git_manager(repo_path=self.repo_path)

        self.assertIs(mgr1, mgr2)


class TestGitManagerIntegration(unittest.TestCase):
    """Integration tests for Git Manager."""

    def setUp(self):
        """Set up test fixtures."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo_path = self.temp_dir.name

        # Initialize git repo
        subprocess.run(["git", "init"], cwd=self.repo_path, capture_output=True, check=True)
        subprocess.run(
            ["git", "config", "user.name", "Test User"],
            cwd=self.repo_path,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.email", "test@example.com"],
            cwd=self.repo_path,
            capture_output=True,
        )

        # Initial commit
        (Path(self.repo_path) / "README.md").write_text("# Test\n")
        subprocess.run(
            ["git", "add", "README.md"],
            cwd=self.repo_path,
            capture_output=True,
            check=True,
        )
        subprocess.run(
            ["git", "commit", "-m", "Initial"],
            cwd=self.repo_path,
            capture_output=True,
            check=True,
        )

        self.manager = GitManager(repo_path=self.repo_path)

    def tearDown(self):
        """Clean up."""
        self.temp_dir.cleanup()

    def test_full_workflow_stage_commit(self):
        """Test complete workflow: create → stage → commit."""
        # Create file
        (Path(self.repo_path) / "feature.txt").write_text("Feature content\n")

        # Check status
        status = self.manager.get_status()
        self.assertEqual(status.status, GitStatus.DIRTY)

        # Stage file
        stage_result = self.manager.stage(["feature.txt"])
        self.assertTrue(stage_result.success)

        # Commit
        commit_result = self.manager.commit("Add feature")
        self.assertTrue(commit_result.success)

        # Check status is clean
        status = self.manager.get_status()
        self.assertEqual(status.status, GitStatus.CLEAN)

    def test_workflow_with_multiple_files(self):
        """Test workflow with multiple files."""
        # Create files
        (Path(self.repo_path) / "file1.txt").write_text("content1\n")
        (Path(self.repo_path) / "file2.txt").write_text("content2\n")

        # Stage all
        result = self.manager.stage(["file1.txt", "file2.txt"])
        self.assertTrue(result.success)

        # Commit
        result = self.manager.commit("Add multiple files")
        self.assertTrue(result.success)

    def test_abort_merge_when_no_merge(self):
        """Test abort merge operation when no merge is in progress."""
        # This should fail since there's no merge in progress
        result = self.manager.abort_merge()

        # The command may or may not succeed depending on git version
        # but the result should be properly structured
        self.assertIsInstance(result, GitOperationResult)

    def test_modify_commit_and_amend(self):
        """Test creating a commit and amending it."""
        # Create and commit file
        (Path(self.repo_path) / "file.txt").write_text("version1\n")
        self.manager.stage(["file.txt"])
        result1 = self.manager.commit("Initial version")
        self.assertTrue(result1.success)

        # Get first commit hash
        status1 = self.manager.get_status()
        first_hash = status1.last_commit_hash

        # Modify file
        (Path(self.repo_path) / "file.txt").write_text("version2\n")
        self.manager.stage(["file.txt"])

        # Amend previous commit
        result2 = self.manager.commit("Updated version", amend=True)
        self.assertTrue(result2.success)

        # Get second commit hash
        status2 = self.manager.get_status()
        second_hash = status2.last_commit_hash

        # Amend creates new hash (rewrites history)
        self.assertNotEqual(first_hash, second_hash)


class TestGitOperationResult(unittest.TestCase):
    """Tests for GitOperationResult dataclass."""

    def test_operation_result_success(self):
        """Test successful operation result."""
        result = GitOperationResult(
            success=True,
            message="Operation successful",
            details="No conflicts",
        )

        self.assertTrue(result.success)
        self.assertEqual(result.message, "Operation successful")

    def test_operation_result_with_conflicts(self):
        """Test operation result with conflicts."""
        conflicts = ["file1.txt", "file2.txt"]
        result = GitOperationResult(
            success=False,
            message="Merge failed with conflicts",
            conflicts=conflicts,
        )

        self.assertFalse(result.success)
        self.assertEqual(len(result.conflicts), 2)

    def test_operation_result_timestamp(self):
        """Test that timestamp is set."""
        result = GitOperationResult(
            success=True,
            message="Test",
        )

        self.assertIsNotNone(result.timestamp)
        self.assertIn("T", result.timestamp)  # ISO format


if __name__ == "__main__":
    unittest.main()
