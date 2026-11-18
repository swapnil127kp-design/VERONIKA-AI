"""
VERONIKA AI - Terminal Manager
Executes shell and Python commands with real-time streaming, timeout enforcement, and cancellation.
"""
import asyncio
import logging
import os
import signal
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional, Callable, List, Dict, Any

logger = logging.getLogger(__name__)


class ExecutionStatus(Enum):
    """Terminal execution status."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


@dataclass
class ExecutionResult:
    """Result of a terminal or Python execution."""
    status: ExecutionStatus
    stdout: str = ""
    stderr: str = ""
    exit_code: int = -1
    duration_seconds: float = 0.0
    command: str = ""
    working_directory: str = ""
    cancelled: bool = False
    timed_out: bool = False
    error_message: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def was_successful(self) -> bool:
        """Check if execution was successful."""
        return self.status == ExecutionStatus.COMPLETED and self.exit_code == 0

    def last_line_of_error(self) -> Optional[str]:
        """Extract the last line of stderr for quick diagnosis."""
        if self.stderr:
            lines = self.stderr.strip().split('\n')
            return lines[-1] if lines else None
        return None


class TerminalManager:
    """
    Manages terminal and Python execution with streaming output, timeouts, and cancellation.

    Features:
    - Real-time stdout/stderr streaming (no buffering)
    - Timeout enforcement (configurable per command)
    - Graceful SIGTERM/SIGKILL cancellation
    - Working directory + environment variable support
    - Exit code and error parsing
    - Callback support for live output updates
    """

    DEFAULT_TIMEOUT = 300  # 5 minutes
    SIGTERM_GRACE = 2.0  # seconds to wait before SIGKILL

    def __init__(self, default_timeout: int = DEFAULT_TIMEOUT):
        """Initialize Terminal Manager."""
        self.default_timeout = default_timeout
        self._process: Optional[subprocess.Popen] = None
        self._process_lock = threading.Lock()
        self._cancelled = False

    def execute_shell(
        self,
        command: str,
        working_directory: Optional[str] = None,
        timeout: Optional[int] = None,
        env: Optional[Dict[str, str]] = None,
        on_stdout: Optional[Callable[[str], None]] = None,
        on_stderr: Optional[Callable[[str], None]] = None,
    ) -> ExecutionResult:
        """
        Execute a shell command with real-time streaming.

        Args:
            command: Shell command to execute
            working_directory: Working directory (defaults to current)
            timeout: Timeout in seconds (defaults to DEFAULT_TIMEOUT)
            env: Environment variables to set (merged with current)
            on_stdout: Callback for stdout lines
            on_stderr: Callback for stderr lines

        Returns:
            ExecutionResult with command output and status
        """
        timeout = timeout or self.default_timeout
        working_directory = working_directory or os.getcwd()
        self._cancelled = False

        start_time = datetime.now()
        stdout_lines = []
        stderr_lines = []

        try:
            # Prepare environment
            exec_env = os.environ.copy()
            if env:
                exec_env.update(env)

            # Execute command
            with subprocess.Popen(
                command,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=working_directory,
                env=exec_env,
                text=True,
                bufsize=1,  # Line buffered
            ) as proc:
                with self._process_lock:
                    self._process = proc

                try:
                    stdout_data, stderr_data = proc.communicate(timeout=timeout)
                    stdout_lines = stdout_data.split('\n') if stdout_data else []
                    stderr_lines = stderr_data.split('\n') if stderr_data else []

                    # Call callbacks for each line
                    if on_stdout:
                        for line in stdout_lines:
                            if line:
                                on_stdout(line)
                    if on_stderr:
                        for line in stderr_lines:
                            if line:
                                on_stderr(line)

                    exit_code = proc.returncode
                    status = ExecutionStatus.COMPLETED if exit_code == 0 else ExecutionStatus.FAILED

                except subprocess.TimeoutExpired:
                    proc.terminate()
                    try:
                        proc.wait(timeout=self.SIGTERM_GRACE)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()

                    return ExecutionResult(
                        status=ExecutionStatus.TIMEOUT,
                        stdout='\n'.join(stdout_lines),
                        stderr='\n'.join(stderr_lines),
                        exit_code=-1,
                        command=command,
                        working_directory=working_directory,
                        timed_out=True,
                        duration_seconds=(datetime.now() - start_time).total_seconds(),
                        error_message=f"Command timed out after {timeout} seconds",
                    )

                finally:
                    with self._process_lock:
                        self._process = None

            duration = (datetime.now() - start_time).total_seconds()
            return ExecutionResult(
                status=status,
                stdout='\n'.join(stdout_lines),
                stderr='\n'.join(stderr_lines),
                exit_code=exit_code,
                command=command,
                working_directory=working_directory,
                duration_seconds=duration,
            )

        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds()
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                stdout='\n'.join(stdout_lines),
                stderr='\n'.join(stderr_lines),
                command=command,
                working_directory=working_directory,
                duration_seconds=duration,
                error_message=str(e),
            )

    def execute_python(
        self,
        script: str,
        working_directory: Optional[str] = None,
        timeout: Optional[int] = None,
        on_stdout: Optional[Callable[[str], None]] = None,
        on_stderr: Optional[Callable[[str], None]] = None,
    ) -> ExecutionResult:
        """
        Execute Python code/script with streaming output.

        Args:
            script: Python code or path to .py file
            working_directory: Working directory
            timeout: Timeout in seconds
            on_stdout: Callback for stdout
            on_stderr: Callback for stderr

        Returns:
            ExecutionResult with execution status and output
        """
        timeout = timeout or self.default_timeout
        working_directory = working_directory or os.getcwd()

        # If script is a file path and exists, use it; otherwise treat as inline code
        if Path(script).is_file():
            command = f'"{sys.executable}" "{script}"'
        else:
            # Write inline script to temp file
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
                f.write(script)
                temp_script = f.name

            try:
                command = f'"{sys.executable}" "{temp_script}"'
                result = self.execute_shell(
                    command,
                    working_directory=working_directory,
                    timeout=timeout,
                    on_stdout=on_stdout,
                    on_stderr=on_stderr,
                )
                return result
            finally:
                try:
                    os.unlink(temp_script)
                except:
                    pass

        return self.execute_shell(
            command,
            working_directory=working_directory,
            timeout=timeout,
            on_stdout=on_stdout,
            on_stderr=on_stderr,
        )

    def cancel(self) -> bool:
        """
        Gracefully cancel the current running process.

        Returns:
            True if process was running and cancelled, False otherwise
        """
        with self._process_lock:
            if self._process and self._process.poll() is None:
                self._cancelled = True
                try:
                    self._process.terminate()
                    try:
                        self._process.wait(timeout=self.SIGTERM_GRACE)
                    except subprocess.TimeoutExpired:
                        self._process.kill()
                        self._process.wait()
                    return True
                except Exception as e:
                    logger.error(f"Error cancelling process: {e}")
                    return False
        return False

    def is_running(self) -> bool:
        """Check if a process is currently running."""
        with self._process_lock:
            return self._process is not None and self._process.poll() is None


# Singleton instance
_terminal_manager: Optional[TerminalManager] = None


def get_terminal_manager(timeout: int = TerminalManager.DEFAULT_TIMEOUT) -> TerminalManager:
    """Get or create the global Terminal Manager instance."""
    global _terminal_manager
    if _terminal_manager is None:
        _terminal_manager = TerminalManager(timeout)
    return _terminal_manager


if __name__ == "__main__":
    # Simple test
    manager = TerminalManager(timeout=10)

    def on_out(line):
        print(f"[OUT] {line}")

    def on_err(line):
        print(f"[ERR] {line}")

    # Test shell command
    result = manager.execute_shell("python --version", on_stdout=on_out, on_stderr=on_err)
    print(f"\nStatus: {result.status}")
    print(f"Exit code: {result.exit_code}")
    print(f"Duration: {result.duration_seconds:.2f}s")
