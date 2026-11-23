"""
Tests for Terminal Manager
"""
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from automation.terminal_manager import (
    TerminalManager,
    ExecutionStatus,
    ExecutionResult,
    get_terminal_manager,
)


class TestTerminalManager(unittest.TestCase):
    """Test suite for TerminalManager."""

    def setUp(self):
        """Set up test fixtures."""
        self.manager = TerminalManager(default_timeout=10)
        self.output_lines = []
        self.error_lines = []

    def tearDown(self):
        """Clean up after tests."""
        self.manager.cancel()

    def on_stdout(self, line: str):
        """Callback for stdout."""
        self.output_lines.append(line)

    def on_stderr(self, line: str):
        """Callback for stderr."""
        self.error_lines.append(line)

    # ===== Basic execution tests =====

    def test_execute_simple_command(self):
        """Test executing a simple successful command."""
        result = self.manager.execute_shell("python --version")
        self.assertEqual(result.status, ExecutionStatus.COMPLETED)
        self.assertEqual(result.exit_code, 0)
        self.assertTrue(len(result.stdout) > 0 or len(result.stderr) > 0)

    def test_execute_command_with_output_callback(self):
        """Test that output callbacks are invoked."""
        result = self.manager.execute_shell(
            "python -c \"print('Hello'); print('World')\"",
            on_stdout=self.on_stdout,
        )
        self.assertEqual(result.status, ExecutionStatus.COMPLETED)
        self.assertGreater(len(self.output_lines), 0)

    def test_execute_failing_command(self):
        """Test that failing commands are reported as failed."""
        result = self.manager.execute_shell("python -c \"raise Exception('Test error')\"")
        self.assertIn(result.status, [ExecutionStatus.FAILED, ExecutionStatus.COMPLETED])
        # On Windows, non-zero exit code
        if result.status == ExecutionStatus.COMPLETED:
            self.assertNotEqual(result.exit_code, 0)

    def test_execute_command_with_error_output(self):
        """Test stderr capture."""
        result = self.manager.execute_shell(
            "python -c \"import sys; sys.stderr.write('Error message\\n')\"",
            on_stderr=self.on_stderr,
        )
        self.assertGreater(len(result.stderr), 0)

    # ===== Working directory tests =====

    def test_execute_in_different_directory(self):
        """Test execution in a different working directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            result = self.manager.execute_shell(
                "python -c \"import os; print(os.getcwd())\"",
                working_directory=tmpdir,
                on_stdout=self.on_stdout,
            )
            self.assertEqual(result.status, ExecutionStatus.COMPLETED)
            self.assertEqual(result.working_directory, tmpdir)

    # ===== Timeout tests =====

    def test_command_timeout(self):
        """Test that commands timeout correctly."""
        result = self.manager.execute_shell(
            "python -c \"import time; time.sleep(5)\"",
            timeout=1,
        )
        self.assertEqual(result.status, ExecutionStatus.TIMEOUT)
        self.assertTrue(result.timed_out)
        self.assertLess(result.duration_seconds, 5)

    def test_timeout_with_reasonable_duration(self):
        """Test that short commands complete within timeout."""
        start = time.time()
        result = self.manager.execute_shell(
            "python -c \"print('done')\"",
            timeout=10,
        )
        duration = time.time() - start
        self.assertEqual(result.status, ExecutionStatus.COMPLETED)
        self.assertLess(duration, 5)

    # ===== Python execution tests =====

    def test_execute_python_inline(self):
        """Test executing inline Python code."""
        code = "print('Hello from Python')"
        result = self.manager.execute_python(code, on_stdout=self.on_stdout)
        self.assertEqual(result.status, ExecutionStatus.COMPLETED)
        self.assertEqual(result.exit_code, 0)

    def test_execute_python_file(self):
        """Test executing a Python file."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write("print('Test from file')")
            f.flush()
            script_path = f.name

        try:
            result = self.manager.execute_python(script_path, on_stdout=self.on_stdout)
            self.assertEqual(result.status, ExecutionStatus.COMPLETED)
            self.assertEqual(result.exit_code, 0)
        finally:
            os.unlink(script_path)

    # ===== Cancellation tests =====

    def test_cancel_running_process(self):
        """Test cancelling a running process."""
        import threading

        result_holder = {}

        def run_long_command():
            result_holder['result'] = self.manager.execute_shell(
                "python -c \"import time; time.sleep(10)\"",
                timeout=15,
            )

        thread = threading.Thread(target=run_long_command)
        thread.start()

        time.sleep(0.5)  # Let process start
        cancelled = self.manager.cancel()
        self.assertTrue(cancelled)

        thread.join(timeout=5)
        if 'result' in result_holder:
            result = result_holder['result']
            # Should be timeout or cancelled
            self.assertIn(
                result.status,
                [ExecutionStatus.TIMEOUT, ExecutionStatus.CANCELLED],
            )

    def test_is_running_check(self):
        """Test is_running() status check."""
        self.assertFalse(self.manager.is_running())

    # ===== Duration tracking =====

    def test_duration_measurement(self):
        """Test that command duration is measured."""
        result = self.manager.execute_shell(
            "python -c \"import time; time.sleep(0.1)\"",
        )
        self.assertGreater(result.duration_seconds, 0.05)
        self.assertLess(result.duration_seconds, 2.0)

    # ===== Environment variables test =====

    def test_execute_with_env_vars(self):
        """Test execution with custom environment variables."""
        env = {"TEST_VAR": "test_value"}
        result = self.manager.execute_shell(
            "python -c \"import os; print(os.environ.get('TEST_VAR', 'NOT_FOUND'))\"",
            env=env,
            on_stdout=self.on_stdout,
        )
        self.assertEqual(result.status, ExecutionStatus.COMPLETED)

    # ===== Singleton test =====

    def test_get_terminal_manager_singleton(self):
        """Test that get_terminal_manager returns same instance."""
        mgr1 = get_terminal_manager()
        mgr2 = get_terminal_manager()
        self.assertIs(mgr1, mgr2)

    # ===== Error message parsing =====

    def test_last_line_of_error(self):
        """Test extraction of last error line."""
        result = ExecutionResult(
            status=ExecutionStatus.FAILED,
            stderr="Line 1\nLine 2\nLine 3",
        )
        self.assertEqual(result.last_line_of_error(), "Line 3")

    def test_was_successful(self):
        """Test success check."""
        success = ExecutionResult(
            status=ExecutionStatus.COMPLETED,
            exit_code=0,
        )
        self.assertTrue(success.was_successful())

        failed = ExecutionResult(
            status=ExecutionStatus.COMPLETED,
            exit_code=1,
        )
        self.assertFalse(failed.was_successful())


class TestTerminalManagerIntegration(unittest.TestCase):
    """Integration tests for Terminal Manager."""

    def setUp(self):
        """Set up test fixtures."""
        self.manager = TerminalManager(default_timeout=30)

    def tearDown(self):
        """Clean up after tests."""
        self.manager.cancel()

    def test_multi_line_streaming(self):
        """Test streaming multiple lines of output."""
        lines = []

        def capture_line(line):
            lines.append(line)

        result = self.manager.execute_shell(
            'python -c "for i in range(3): print(f\'Line {i}\')"',
            on_stdout=capture_line,
        )
        self.assertEqual(result.status, ExecutionStatus.COMPLETED)

    def test_mixed_stdout_stderr(self):
        """Test capturing both stdout and stderr."""
        stdout_lines = []
        stderr_lines = []

        result = self.manager.execute_shell(
            'python -c "print(\'out\'); import sys; sys.stderr.write(\'err\\n\')"',
            on_stdout=lambda x: stdout_lines.append(x),
            on_stderr=lambda x: stderr_lines.append(x),
        )
        self.assertEqual(result.status, ExecutionStatus.COMPLETED)

    def test_command_with_special_characters(self):
        """Test commands with special characters."""
        result = self.manager.execute_shell(
            'python -c "print(\'Hello & \"World\"\')"',
        )
        self.assertEqual(result.status, ExecutionStatus.COMPLETED)


if __name__ == "__main__":
    unittest.main()
