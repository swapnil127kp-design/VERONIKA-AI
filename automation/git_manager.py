"""
VERONIKA AI - Git Manager
Safe git operations with user approval gates, no silent commits/pushes.
"""
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional, List, Dict, Tuple

from automation.terminal_manager import TerminalManager, ExecutionResult, ExecutionStatus

logger = logging.getLogger(__name__)


class GitStatus(Enum):
    """Git repository status."""
    CLEAN = "clean"
    DIRTY = "dirty"
    CONFLICTED = "conflicted"
    DETACHED_HEAD = "detached_head"
    UNKNOWN = "unknown"


@dataclass
class GitFileStatus:
    """Status of a single file in git."""
    path: str
    status: str  # M, A, D, ??, etc.
    staged: bool = False

    @property
    def status_display(self) -> str:
        """Human-readable status."""
        mapping = {
            "M": "Modified",
            "A": "Added",
            "D": "Deleted",
            "R": "Renamed",
            "C": "Copied",
            "U": "Unmerged",
            "??": "Untracked",
        }
        return mapping.get(self.status, self.status)


@dataclass
class GitRepositoryStatus:
    """Full repository status."""
    status: GitStatus
    branch: str
    upstream_branch: Optional[str] = None
    ahead: int = 0
    behind: int = 0
    files: List[GitFileStatus] = field(default_factory=list)
    conflicts: List[str] = field(default_factory=list)
    last_commit_hash: Optional[str] = None
    last_commit_message: Optional[str] = None

    @property
    def has_uncommitted_changes(self) -> bool:
        """Check if there are uncommitted changes."""
        return len(self.files) > 0

    @property
    def is_ahead_of_remote(self) -> bool:
        """Check if local is ahead of remote."""
        return self.ahead > 0

    @property
    def is_behind_remote(self) -> bool:
        """Check if local is behind remote."""
        return self.behind > 0


@dataclass
class GitOperationResult:
    """Result of a git operation."""
    success: bool
    message: str
    details: str = ""
    conflicts: List[str] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


class GitManager:
    """
    Manages git operations with safety gates and approval requirements.

    Features:
    - Status detection (dirty files, conflicts, branch state)
    - Diff display (colored, per-file)
    - Stage/unstage operations
    - Commit with approval signals
    - Pull with conflict detection
    - Push with explicit approval requirement
    - No silent commits/pushes
    """

    def __init__(self, repo_path: Optional[str] = None, terminal_manager: Optional[TerminalManager] = None):
        """
        Initialize Git Manager.

        Args:
            repo_path: Path to git repository (defaults to current directory)
            terminal_manager: Terminal manager instance (creates one if not provided)
        """
        self.repo_path = repo_path or os.getcwd()
        self.terminal = terminal_manager or TerminalManager()

        # Verify it's a git repository
        if not self._is_git_repo():
            raise ValueError(f"Not a git repository: {self.repo_path}")

    def _is_git_repo(self) -> bool:
        """Check if current directory is a git repository."""
        result = self.terminal.execute_shell(
            "git rev-parse --git-dir",
            working_directory=self.repo_path,
            timeout=5,
        )
        return result.was_successful()

    def _run_git(self, command: str, timeout: int = 30) -> ExecutionResult:
        """Execute a git command."""
        return self.terminal.execute_shell(
            f"git {command}",
            working_directory=self.repo_path,
            timeout=timeout,
        )

    def get_status(self) -> GitRepositoryStatus:
        """
        Get comprehensive repository status.

        Returns:
            GitRepositoryStatus with branch, files, and upstream info
        """
        # Get current branch
        branch_result = self._run_git("branch --show-current")
        branch = branch_result.stdout.strip() if branch_result.was_successful() else "unknown"

        # Check for detached HEAD
        if not branch:
            branch = "(detached HEAD)"
            status = GitStatus.DETACHED_HEAD
        else:
            status = GitStatus.CLEAN

        # Get upstream branch and ahead/behind counts
        upstream_branch = None
        ahead, behind = 0, 0

        upstream_result = self._run_git("rev-parse --abbrev-ref @{upstream}")
        if upstream_result.was_successful():
            upstream_branch = upstream_result.stdout.strip()

            # Get ahead/behind counts
            count_result = self._run_git("rev-list --left-right --count HEAD...@{upstream}")
            if count_result.was_successful():
                parts = count_result.stdout.strip().split()
                if len(parts) == 2:
                    ahead = int(parts[0])
                    behind = int(parts[1])

        # Get file status
        status_result = self._run_git("status --porcelain")
        files = []
        conflicts = []

        if status_result.was_successful():
            for line in status_result.stdout.strip().split('\n'):
                if not line:
                    continue

                # Parse status format: "XY path"
                if len(line) < 4:
                    continue

                index_status = line[0]
                worktree_status = line[1]
                path = line[3:].strip()

                # Determine file status
                if index_status in ['M', 'A', 'D', 'R', 'C']:
                    files.append(GitFileStatus(path=path, status=index_status, staged=True))
                    status = GitStatus.DIRTY
                elif worktree_status in ['M', 'D']:
                    files.append(GitFileStatus(path=path, status=worktree_status, staged=False))
                    status = GitStatus.DIRTY
                elif index_status == '?' and worktree_status == '?':
                    files.append(GitFileStatus(path=path, status='??', staged=False))
                    status = GitStatus.DIRTY
                elif index_status == 'U' or worktree_status == 'U':
                    files.append(GitFileStatus(path=path, status='U', staged=False))
                    conflicts.append(path)
                    status = GitStatus.CONFLICTED

        # Get last commit info
        last_commit_hash = None
        last_commit_message = None

        log_result = self._run_git('log -1 --format="%H%n%s"')
        if log_result.was_successful():
            lines = log_result.stdout.strip().split('\n')
            if len(lines) >= 2:
                last_commit_hash = lines[0]
                last_commit_message = lines[1]

        return GitRepositoryStatus(
            status=status,
            branch=branch,
            upstream_branch=upstream_branch,
            ahead=ahead,
            behind=behind,
            files=files,
            conflicts=conflicts,
            last_commit_hash=last_commit_hash,
            last_commit_message=last_commit_message,
        )

    def get_diff(self, paths: Optional[List[str]] = None, staged: bool = False) -> str:
        """
        Get diff for files.

        Args:
            paths: Specific paths to diff (None = all changes)
            staged: Show staged changes (default: unstaged)

        Returns:
            Colored diff text
        """
        cmd_parts = ["diff", "--color=always"]

        if staged:
            cmd_parts.append("--cached")

        if paths:
            cmd_parts.extend(paths)

        result = self._run_git(" ".join(cmd_parts))
        return result.stdout if result.was_successful() else ""

    def stage(self, paths: List[str]) -> GitOperationResult:
        """
        Stage files for commit.

        Args:
            paths: List of file paths to stage

        Returns:
            GitOperationResult with success status
        """
        if not paths:
            return GitOperationResult(
                success=False,
                message="No files specified to stage",
            )

        # Quote paths for shell safety
        quoted_paths = [f'"{p}"' for p in paths]
        result = self._run_git(f"add {' '.join(quoted_paths)}")

        if result.was_successful():
            return GitOperationResult(
                success=True,
                message=f"Staged {len(paths)} file(s)",
                details='\n'.join(paths),
            )
        else:
            return GitOperationResult(
                success=False,
                message="Failed to stage files",
                details=result.stderr,
            )

    def unstage(self, paths: List[str]) -> GitOperationResult:
        """
        Unstage files.

        Args:
            paths: List of file paths to unstage

        Returns:
            GitOperationResult with success status
        """
        if not paths:
            return GitOperationResult(
                success=False,
                message="No files specified to unstage",
            )

        quoted_paths = [f'"{p}"' for p in paths]
        result = self._run_git(f"reset HEAD {' '.join(quoted_paths)}")

        if result.was_successful():
            return GitOperationResult(
                success=True,
                message=f"Unstaged {len(paths)} file(s)",
                details='\n'.join(paths),
            )
        else:
            return GitOperationResult(
                success=False,
                message="Failed to unstage files",
                details=result.stderr,
            )

    def commit(
        self,
        message: str,
        author: Optional[str] = None,
        amend: bool = False,
        allow_empty: bool = False,
    ) -> GitOperationResult:
        """
        Create a commit.

        Args:
            message: Commit message
            author: Author string (defaults to git config)
            amend: Amend previous commit
            allow_empty: Allow empty commits

        Returns:
            GitOperationResult with success status

        Note:
            This does NOT push. Caller must explicitly call push() after approval.
        """
        if not message.strip():
            return GitOperationResult(
                success=False,
                message="Commit message cannot be empty",
            )

        cmd_parts = ["commit"]

        if amend:
            cmd_parts.append("--amend")

        if allow_empty:
            cmd_parts.append("--allow-empty")

        # Use -m flag with properly escaped message
        # Replace double quotes with escaped quotes
        escaped_message = message.replace('"', '\\"')
        cmd_parts.append(f'-m "{escaped_message}"')

        if author:
            cmd_parts.append(f'--author="{author}"')

        result = self._run_git(" ".join(cmd_parts))

        if result.was_successful():
            # Extract commit hash from output
            hash_match = re.search(r'\[.*?\s+([a-f0-9]+)\]', result.stdout)
            commit_hash = hash_match.group(1) if hash_match else "unknown"

            return GitOperationResult(
                success=True,
                message=f"Commit created: {commit_hash}",
                details=result.stdout,
            )
        else:
            return GitOperationResult(
                success=False,
                message="Commit failed",
                details=result.stderr,
            )

    def pull(
        self,
        remote: str = "origin",
        branch: Optional[str] = None,
        rebase: bool = False,
    ) -> GitOperationResult:
        """
        Pull changes from remote.

        Args:
            remote: Remote name (default: origin)
            branch: Branch name (default: current branch)
            rebase: Use rebase instead of merge

        Returns:
            GitOperationResult with conflict info if any
        """
        cmd_parts = ["pull"]

        if rebase:
            cmd_parts.append("--rebase")

        cmd_parts.append(remote)

        if branch:
            cmd_parts.append(branch)

        result = self._run_git(" ".join(cmd_parts), timeout=60)

        # Check for conflicts
        conflicts = []
        if "CONFLICT" in result.stdout or "CONFLICT" in result.stderr:
            # Get list of conflicted files
            status = self.get_status()
            conflicts = status.conflicts

        if result.was_successful() or result.exit_code == 0:
            if conflicts:
                return GitOperationResult(
                    success=False,
                    message="Pull succeeded but conflicts detected",
                    details=result.stdout,
                    conflicts=conflicts,
                )
            else:
                return GitOperationResult(
                    success=True,
                    message="Pull completed successfully",
                    details=result.stdout,
                )
        else:
            return GitOperationResult(
                success=False,
                message="Pull failed",
                details=result.stderr,
                conflicts=conflicts,
            )

    def push(
        self,
        remote: str = "origin",
        branch: Optional[str] = None,
        force: bool = False,
        set_upstream: bool = False,
    ) -> GitOperationResult:
        """
        Push changes to remote.

        IMPORTANT: This operation requires explicit user approval.
        Caller must confirm with user before invoking.

        Args:
            remote: Remote name (default: origin)
            branch: Branch name (default: current branch)
            force: Force push (DANGEROUS)
            set_upstream: Set upstream tracking

        Returns:
            GitOperationResult with push status
        """
        cmd_parts = ["push"]

        if force:
            cmd_parts.append("--force")
            logger.warning("Force push requested - this is a destructive operation")

        if set_upstream:
            cmd_parts.append("--set-upstream")

        cmd_parts.append(remote)

        if branch:
            cmd_parts.append(branch)

        result = self._run_git(" ".join(cmd_parts), timeout=60)

        if result.was_successful():
            return GitOperationResult(
                success=True,
                message="Push completed successfully",
                details=result.stdout,
            )
        else:
            return GitOperationResult(
                success=False,
                message="Push failed",
                details=result.stderr,
            )

    def get_remote_info(self) -> Dict[str, str]:
        """
        Get remote repository information.

        Returns:
            Dict mapping remote names to URLs
        """
        result = self._run_git("remote -v")
        remotes = {}

        if result.was_successful():
            for line in result.stdout.strip().split('\n'):
                if not line:
                    continue
                parts = line.split()
                if len(parts) >= 2:
                    remote_name = parts[0]
                    remote_url = parts[1]
                    if remote_name not in remotes:
                        remotes[remote_name] = remote_url

        return remotes

    def get_branch_list(self, remote: bool = False) -> List[str]:
        """
        Get list of branches.

        Args:
            remote: List remote branches instead of local

        Returns:
            List of branch names
        """
        cmd = "branch -r" if remote else "branch"
        result = self._run_git(cmd)

        branches = []
        if result.was_successful():
            for line in result.stdout.strip().split('\n'):
                # Remove leading * and whitespace
                branch = line.strip().lstrip('* ').strip()
                if branch and "->" not in branch:  # Skip HEAD -> main references
                    branches.append(branch)

        return branches

    def abort_merge(self) -> GitOperationResult:
        """
        Abort an in-progress merge.

        Returns:
            GitOperationResult with abort status
        """
        result = self._run_git("merge --abort")

        if result.was_successful():
            return GitOperationResult(
                success=True,
                message="Merge aborted successfully",
                details=result.stdout,
            )
        else:
            return GitOperationResult(
                success=False,
                message="Failed to abort merge",
                details=result.stderr,
            )

    def abort_rebase(self) -> GitOperationResult:
        """
        Abort an in-progress rebase.

        Returns:
            GitOperationResult with abort status
        """
        result = self._run_git("rebase --abort")

        if result.was_successful():
            return GitOperationResult(
                success=True,
                message="Rebase aborted successfully",
                details=result.stdout,
            )
        else:
            return GitOperationResult(
                success=False,
                message="Failed to abort rebase",
                details=result.stderr,
            )


# Singleton instance
_git_manager: Optional[GitManager] = None


def get_git_manager(repo_path: Optional[str] = None) -> GitManager:
    """Get or create the global Git Manager instance."""
    global _git_manager
    if _git_manager is None or (repo_path and _git_manager.repo_path != repo_path):
        _git_manager = GitManager(repo_path)
    return _git_manager


if __name__ == "__main__":
    # Simple test
    try:
        manager = GitManager()

        print("=== Repository Status ===")
        status = manager.get_status()
        print(f"Branch: {status.branch}")
        print(f"Status: {status.status.value}")
        print(f"Upstream: {status.upstream_branch}")
        print(f"Ahead/Behind: +{status.ahead}/-{status.behind}")
        print(f"\nFiles ({len(status.files)}):")
        for file in status.files:
            staged_mark = "[S]" if file.staged else "[ ]"
            print(f"  {staged_mark} {file.status_display:10} {file.path}")

        if status.conflicts:
            print(f"\nConflicts: {', '.join(status.conflicts)}")

        print("\n=== Remote Info ===")
        remotes = manager.get_remote_info()
        for name, url in remotes.items():
            print(f"{name}: {url}")

    except Exception as e:
        print(f"Error: {e}")
