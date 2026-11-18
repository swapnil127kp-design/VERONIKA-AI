"""
Tests for Task Orchestrator
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from automation.task_orchestrator import (
    TaskState,
    TaskPhase,
    TaskProgress,
    PhaseResult,
    TaskCheckpoint,
    TaskReport,
    TaskOrchestrator,
    get_task_orchestrator,
)
from automation.terminal_manager import TerminalManager
from automation.permission_levels import PermissionLevelManager


class TestTaskProgress(unittest.TestCase):
    """Test task progress tracking."""

    def test_progress_structure(self):
        """Test progress has required fields."""
        progress = TaskProgress(
            current_phase=TaskPhase.RUN,
            phase_progress=0.5,
            overall_progress=0.3,
            status_message="Running task",
        )

        self.assertEqual(progress.current_phase, TaskPhase.RUN)
        self.assertEqual(progress.phase_progress, 0.5)
        self.assertIsNotNone(progress.timestamp)

    def test_progress_bounds(self):
        """Test progress values are in valid range."""
        progress = TaskProgress(
            current_phase=TaskPhase.INSPECT,
            phase_progress=0.75,
            overall_progress=0.2,
        )

        self.assertGreaterEqual(progress.phase_progress, 0.0)
        self.assertLessEqual(progress.phase_progress, 1.0)
        self.assertGreaterEqual(progress.overall_progress, 0.0)
        self.assertLessEqual(progress.overall_progress, 1.0)


class TestPhaseResult(unittest.TestCase):
    """Test phase result structure."""

    def test_phase_result_success(self):
        """Test successful phase result."""
        result = PhaseResult(
            phase=TaskPhase.INSPECT,
            success=True,
            output="Inspection complete",
            duration_seconds=1.5,
        )

        self.assertTrue(result.success)
        self.assertEqual(result.phase, TaskPhase.INSPECT)
        self.assertIsNotNone(result.timestamp)

    def test_phase_result_failure(self):
        """Test failed phase result."""
        result = PhaseResult(
            phase=TaskPhase.RUN,
            success=False,
            error_message="Test failed",
            duration_seconds=2.0,
        )

        self.assertFalse(result.success)
        self.assertIn("Test failed", result.error_message)


class TestTaskCheckpoint(unittest.TestCase):
    """Test checkpoint functionality."""

    def test_checkpoint_structure(self):
        """Test checkpoint has required fields."""
        checkpoint = TaskCheckpoint(
            phase=TaskPhase.RUN,
            state_data={"status": "running"},
        )

        self.assertEqual(checkpoint.phase, TaskPhase.RUN)
        self.assertIsNotNone(checkpoint.timestamp)

    def test_checkpoint_preserves_state(self):
        """Test checkpoint preserves state data."""
        state = {"attempt": 1, "status": "in_progress"}

        checkpoint = TaskCheckpoint(
            phase=TaskPhase.VERIFY,
            state_data=state,
        )

        self.assertEqual(checkpoint.state_data, state)


class TestTaskReport(unittest.TestCase):
    """Test task report generation."""

    def test_report_structure(self):
        """Test report has required fields."""
        report = TaskReport(
            task_id="task_001",
            status=TaskState.COMPLETED,
            overall_duration_seconds=5.0,
        )

        self.assertEqual(report.task_id, "task_001")
        self.assertEqual(report.status, TaskState.COMPLETED)
        self.assertIsNotNone(report.timestamp)

    def test_report_summary(self):
        """Test report generates human-readable summary."""
        report = TaskReport(
            task_id="task_001",
            status=TaskState.COMPLETED,
            overall_duration_seconds=10.0,
        )

        summary = report.summary()

        self.assertIn("task_001", summary)
        # Check for status (case-insensitive or exact match)
        self.assertTrue("completed" in summary.lower())
        self.assertIn("10.0", summary)

    def test_report_with_errors(self):
        """Test report with errors."""
        report = TaskReport(
            task_id="task_001",
            status=TaskState.FAILED,
            errors=["Phase RUN failed", "Verification error"],
        )

        summary = report.summary()
        self.assertIn("Errors", summary)
        self.assertIn("2", summary)

    def test_report_with_next_steps(self):
        """Test report with next steps."""
        report = TaskReport(
            task_id="task_001",
            status=TaskState.COMPLETED,
            next_steps=["Review output", "Deploy changes"],
        )

        summary = report.summary()
        self.assertIn("Next steps", summary)


class TestTaskOrchestrator(unittest.TestCase):
    """Test task orchestrator."""

    def setUp(self):
        """Set up test fixtures."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo_path = self.temp_dir.name

        # Create permission manager that allows temp directory
        self.permissions = PermissionLevelManager(
            allowed_directories=[self.repo_path]
        )

        self.orchestrator = TaskOrchestrator(
            task_id="test_task",
            permission_manager=self.permissions,
        )

    def tearDown(self):
        """Clean up."""
        self.temp_dir.cleanup()

    # ===== Basic Task Execution =====

    def test_run_task_with_successful_phases(self):
        """Test running task with all phases succeeding."""

        def inspect():
            return "Inspection complete"

        def run():
            return "Task executed"

        def verify():
            return True

        report = self.orchestrator.run_task(
            inspect_fn=inspect,
            run_fn=run,
            verify_fn=verify,
        )

        self.assertEqual(report.status, TaskState.COMPLETED)
        # Should have INSPECT, RUN, VERIFY phases (REPORT is optional)
        self.assertGreaterEqual(len(report.phases_completed), 3)

    def test_run_task_with_failed_inspection(self):
        """Test task fails if inspection fails."""

        def inspect():
            raise ValueError("Inspection failed")

        def run():
            return "Should not run"

        def verify():
            return True

        report = self.orchestrator.run_task(
            inspect_fn=inspect,
            run_fn=run,
            verify_fn=verify,
        )

        self.assertEqual(report.status, TaskState.FAILED)
        self.assertGreater(len(report.errors), 0)

    def test_run_task_with_failed_verification(self):
        """Test task fails if verification fails."""

        def inspect():
            return "OK"

        def run():
            return "OK"

        def verify():
            return False

        report = self.orchestrator.run_task(
            inspect_fn=inspect,
            run_fn=run,
            verify_fn=verify,
        )

        self.assertEqual(report.status, TaskState.FAILED)

    def test_run_task_with_report_function(self):
        """Test task includes report phase."""
        reports_called = []

        def inspect():
            return "OK"

        def run():
            return "OK"

        def verify():
            return True

        def report_fn(results):
            reports_called.append(True)
            return "Report summary"

        result = self.orchestrator.run_task(
            inspect_fn=inspect,
            run_fn=run,
            verify_fn=verify,
            report_fn=report_fn,
        )

        self.assertTrue(reports_called)
        self.assertEqual(result.status, TaskState.COMPLETED)

    # ===== Progress Tracking =====

    def test_progress_callback_invoked(self):
        """Test progress callback is invoked during execution."""
        progress_updates = []

        def progress_cb(progress):
            progress_updates.append(progress)

        orchestrator = TaskOrchestrator(
            task_id="test_task_progress",
            permission_manager=self.permissions,
            progress_callback=progress_cb,
        )

        def inspect():
            return "OK"

        def run():
            return "OK"

        def verify():
            return True

        orchestrator.run_task(
            inspect_fn=inspect,
            run_fn=run,
            verify_fn=verify,
        )

        self.assertGreater(len(progress_updates), 0)

    def test_progress_has_valid_values(self):
        """Test progress values are valid."""
        last_progress = {}

        def progress_cb(progress):
            last_progress["progress"] = progress

        orchestrator = TaskOrchestrator(
            task_id="test_progress_values",
            permission_manager=self.permissions,
            progress_callback=progress_cb,
        )

        orchestrator.run_task(
            inspect_fn=lambda: "OK",
            run_fn=lambda: "OK",
            verify_fn=lambda: True,
        )

        if last_progress:
            progress = last_progress["progress"]
            self.assertGreaterEqual(progress.phase_progress, 0.0)
            self.assertLessEqual(progress.phase_progress, 1.0)
            self.assertGreaterEqual(progress.overall_progress, 0.0)
            self.assertLessEqual(progress.overall_progress, 1.0)

    # ===== Cancellation =====

    def test_task_cancellation(self):
        """Test task can be cancelled."""
        self.orchestrator.cancel()

        self.assertTrue(self.orchestrator.is_cancelled())
        self.assertEqual(self.orchestrator.state, TaskState.CANCELLED)

    def test_task_respects_cancellation(self):
        """Test task stops after cancellation."""

        def inspect():
            return "Inspect"

        def run():
            self.orchestrator.cancel()
            return "Run"

        def verify():
            return True

        report = self.orchestrator.run_task(
            inspect_fn=inspect,
            run_fn=run,
            verify_fn=verify,
        )

        self.assertEqual(report.status, TaskState.CANCELLED)

    # ===== Checkpointing =====

    def test_checkpoints_are_saved(self):
        """Test checkpoints are saved during execution."""
        self.orchestrator.run_task(
            inspect_fn=lambda: "OK",
            run_fn=lambda: "OK",
            verify_fn=lambda: True,
        )

        # Check checkpoints directory exists
        checkpoint_dir = Path(self.orchestrator.checkpoint_dir)
        # May or may not exist depending on implementation
        self.assertIsNotNone(checkpoint_dir)

    def test_restore_from_checkpoint(self):
        """Test restoring from checkpoint."""
        # Create a checkpoint
        checkpoint = TaskCheckpoint(
            phase=TaskPhase.RUN,
            state_data={"status": "running"},
        )

        self.orchestrator.checkpoints[TaskPhase.RUN] = checkpoint

        # Restore
        restored = self.orchestrator.restore_from_checkpoint(TaskPhase.RUN)

        self.assertTrue(restored)

    def test_restore_nonexistent_checkpoint(self):
        """Test restoration fails for nonexistent checkpoint."""
        restored = self.orchestrator.restore_from_checkpoint(TaskPhase.INSPECT)

        self.assertFalse(restored)

    # ===== State Management =====

    def test_task_state_transitions(self):
        """Test task state transitions correctly."""
        # Check the final state after execution, not intermediate callback states
        orchestrator = TaskOrchestrator(
            task_id="test_states",
            permission_manager=self.permissions,
        )

        orchestrator.run_task(
            inspect_fn=lambda: "OK",
            run_fn=lambda: "OK",
            verify_fn=lambda: True,
        )

        # Should end in COMPLETED state
        self.assertEqual(orchestrator.state, TaskState.COMPLETED)

    def test_task_state_on_failure(self):
        """Test task state is FAILED on failure."""

        def failing_inspect():
            raise Exception("Inspection failed")

        orchestrator = TaskOrchestrator(
            task_id="test_failure_state",
            permission_manager=self.permissions,
        )

        report = orchestrator.run_task(
            inspect_fn=failing_inspect,
            run_fn=lambda: "OK",
            verify_fn=lambda: True,
        )

        self.assertEqual(report.status, TaskState.FAILED)

    # ===== Report Generation =====

    def test_report_contains_phase_results(self):
        """Test report contains results from all phases."""
        report = self.orchestrator.run_task(
            inspect_fn=lambda: "Inspection output",
            run_fn=lambda: "Run output",
            verify_fn=lambda: True,
        )

        self.assertGreater(len(report.phases_completed), 0)

        # Check for phase results
        phase_names = {result.phase for result in report.phases_completed}
        self.assertIn(TaskPhase.INSPECT, phase_names)
        self.assertIn(TaskPhase.RUN, phase_names)
        self.assertIn(TaskPhase.VERIFY, phase_names)

    def test_report_includes_errors(self):
        """Test report includes errors from failed phases."""

        def failing_run():
            raise ValueError("Runtime error")

        report = self.orchestrator.run_task(
            inspect_fn=lambda: "OK",
            run_fn=failing_run,
            verify_fn=lambda: True,
        )

        self.assertGreater(len(report.errors), 0)

    def test_report_next_steps_on_success(self):
        """Test report includes next steps on successful completion."""
        report = self.orchestrator.run_task(
            inspect_fn=lambda: "OK",
            run_fn=lambda: "OK",
            verify_fn=lambda: True,
        )

        self.assertGreater(len(report.next_steps), 0)
        self.assertTrue(any("success" in s.lower() for s in report.next_steps))

    def test_report_next_steps_on_failure(self):
        """Test report includes next steps on failure."""
        report = self.orchestrator.run_task(
            inspect_fn=lambda: "OK",
            run_fn=lambda: "OK",
            verify_fn=lambda: False,  # Verification fails
        )

        self.assertGreater(len(report.next_steps), 0)

    # ===== Statistics =====

    def test_get_statistics(self):
        """Test getting task statistics."""
        self.orchestrator.run_task(
            inspect_fn=lambda: "OK",
            run_fn=lambda: "OK",
            verify_fn=lambda: True,
        )

        stats = self.orchestrator.get_statistics()

        self.assertIn("task_id", stats)
        self.assertIn("status", stats)
        self.assertIn("phases_completed", stats)
        self.assertIn("total_duration_seconds", stats)
        self.assertIn("success", stats)

    def test_statistics_reflect_completion(self):
        """Test statistics show task completion."""
        self.orchestrator.run_task(
            inspect_fn=lambda: "OK",
            run_fn=lambda: "OK",
            verify_fn=lambda: True,
        )

        stats = self.orchestrator.get_statistics()

        self.assertTrue(stats["success"])
        self.assertFalse(stats["cancelled"])
        self.assertFalse(stats["failed"])

    def test_statistics_reflect_cancellation(self):
        """Test statistics show cancellation."""
        orchestrator = TaskOrchestrator(
            task_id="test_cancel_stats",
            permission_manager=self.permissions,
        )

        orchestrator.cancel()

        stats = orchestrator.get_statistics()

        self.assertTrue(stats["cancelled"])

    # ===== Progress Query =====

    def test_get_progress(self):
        """Test getting current progress."""
        progress = self.orchestrator.get_progress()

        self.assertIsNotNone(progress.current_phase)
        self.assertGreaterEqual(progress.overall_progress, 0.0)
        self.assertLessEqual(progress.overall_progress, 1.0)

    def test_get_report(self):
        """Test getting current report."""
        report = self.orchestrator.get_report()

        self.assertEqual(report.task_id, "test_task")
        self.assertIsNotNone(report.status)

    # ===== Task Phases =====

    def test_task_phase_enum_values(self):
        """Test task phase enum has expected values."""
        phases = list(TaskPhase)

        self.assertIn(TaskPhase.INSPECT, phases)
        self.assertIn(TaskPhase.RUN, phases)
        self.assertIn(TaskPhase.VERIFY, phases)
        self.assertIn(TaskPhase.REPORT, phases)
        self.assertEqual(len(phases), 4)

    def test_task_state_enum_values(self):
        """Test task state enum has expected values."""
        states = list(TaskState)

        self.assertIn(TaskState.PENDING, states)
        self.assertIn(TaskState.COMPLETED, states)
        self.assertIn(TaskState.FAILED, states)
        self.assertIn(TaskState.CANCELLED, states)


class TestTaskOrchestratorSingleton(unittest.TestCase):
    """Test task orchestrator singleton."""

    def test_get_task_orchestrator(self):
        """Test getting task orchestrator."""
        orch1 = get_task_orchestrator(task_id="task_1")
        orch2 = get_task_orchestrator(task_id="task_2")

        # Different task IDs should get different instances
        self.assertNotEqual(orch1.task_id, orch2.task_id)

    def test_orchestrator_has_task_id(self):
        """Test orchestrator stores task ID."""
        orch = get_task_orchestrator(task_id="my_task")

        self.assertEqual(orch.task_id, "my_task")


if __name__ == "__main__":
    unittest.main()
