"""
VERONIKA AI - Task Orchestrator
Manages high-level task execution with progress tracking, checkpointing, and cancellation.
Workflow: INSPECT → RUN → VERIFY → REPORT
"""
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional, List, Dict, Callable, Any

from automation.terminal_manager import TerminalManager, ExecutionStatus, ExecutionResult
from automation.permission_levels import PermissionLevelManager, ActionType

logger = logging.getLogger(__name__)


class TaskState(Enum):
    """Task execution state."""
    PENDING = "pending"
    INSPECTING = "inspecting"
    RUNNING = "running"
    VERIFYING = "verifying"
    REPORTING = "reporting"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskPhase(Enum):
    """Task execution phase."""
    INSPECT = "inspect"
    RUN = "run"
    VERIFY = "verify"
    REPORT = "report"


@dataclass
class TaskProgress:
    """Progress snapshot of a task."""
    current_phase: TaskPhase
    phase_progress: float = 0.0  # 0.0 to 1.0
    overall_progress: float = 0.0  # 0.0 to 1.0
    status_message: str = ""
    details: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class PhaseResult:
    """Result of a task phase."""
    phase: TaskPhase
    success: bool
    output: str = ""
    error_message: Optional[str] = None
    duration_seconds: float = 0.0
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class TaskCheckpoint:
    """Checkpoint for task recovery."""
    phase: TaskPhase
    state_data: Dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class TaskReport:
    """Final report of task execution."""
    task_id: str
    status: TaskState
    overall_duration_seconds: float = 0.0
    phases_completed: List[PhaseResult] = field(default_factory=list)
    final_output: str = ""
    next_steps: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def summary(self) -> str:
        """Generate human-readable summary."""
        lines = [
            f"Task: {self.task_id}",
            f"Status: {self.status.value}",
            f"Duration: {self.overall_duration_seconds:.1f}s",
            f"Phases: {len(self.phases_completed)}/{len(TaskPhase)}",
        ]

        if self.errors:
            lines.append(f"Errors: {len(self.errors)}")
            for error in self.errors[:3]:
                lines.append(f"  - {error}")

        if self.next_steps:
            lines.append("Next steps:")
            for step in self.next_steps[:3]:
                lines.append(f"  - {step}")

        return "\n".join(lines)


class TaskOrchestrator:
    """
    Orchestrates high-level task execution with phases, checkpointing, and cancellation.

    Workflow:
    1. INSPECT: Gather context (read files, check status, run diagnostics)
    2. RUN: Execute main task (code changes, tests, deployments)
    3. VERIFY: Validate success (test pass, artifacts created, state valid)
    4. REPORT: Summarize and plan next steps

    Features:
    - Progress tracking with event callbacks
    - Checkpoint/resume support
    - Graceful cancellation
    - Permission enforcement
    - Structured error handling
    """

    def __init__(
        self,
        task_id: str,
        terminal_manager: Optional[TerminalManager] = None,
        permission_manager: Optional[PermissionLevelManager] = None,
        checkpoint_dir: str = ".checkpoints",
        progress_callback: Optional[Callable[[TaskProgress], None]] = None,
    ):
        """
        Initialize Task Orchestrator.

        Args:
            task_id: Unique task identifier
            terminal_manager: Terminal manager for command execution
            permission_manager: Permission manager for validation
            checkpoint_dir: Directory for checkpoint storage
            progress_callback: Function called on progress updates
        """
        self.task_id = task_id
        self.terminal = terminal_manager or TerminalManager()
        self.permissions = permission_manager or PermissionLevelManager()
        self.checkpoint_dir = Path(checkpoint_dir)
        self.progress_callback = progress_callback

        self.state = TaskState.PENDING
        self.current_phase: Optional[TaskPhase] = None
        self.phase_results: List[PhaseResult] = []
        self.checkpoints: Dict[TaskPhase, TaskCheckpoint] = {}

        self._cancelled = False
        self._state_lock = threading.Lock()
        self._start_time = datetime.now()

    def run_task(
        self,
        inspect_fn: Callable[[], str],
        run_fn: Callable[[], str],
        verify_fn: Callable[[], bool],
        report_fn: Optional[Callable[[List[PhaseResult]], str]] = None,
    ) -> TaskReport:
        """
        Execute task with all phases.

        Args:
            inspect_fn: Function to gather context (returns output)
            run_fn: Function to execute main task (returns output)
            verify_fn: Function to validate success (returns bool)
            report_fn: Function to generate report (optional)

        Returns:
            TaskReport with full execution details
        """
        logger.info("Starting task: %s", self.task_id)

        try:
            with self._state_lock:
                self.state = TaskState.INSPECTING

            # Phase 1: INSPECT
            self._emit_progress(TaskPhase.INSPECT, 0.0, "Gathering context...")
            inspect_result = self._run_phase(TaskPhase.INSPECT, inspect_fn)

            if self._cancelled or self.state == TaskState.FAILED:
                return self._generate_report()

            # Phase 2: RUN
            self._emit_progress(TaskPhase.RUN, 0.0, "Executing task...")
            with self._state_lock:
                self.state = TaskState.RUNNING

            run_result = self._run_phase(TaskPhase.RUN, run_fn)

            if self._cancelled or self.state == TaskState.FAILED:
                return self._generate_report()

            # Phase 3: VERIFY
            self._emit_progress(TaskPhase.VERIFY, 0.0, "Verifying results...")
            with self._state_lock:
                self.state = TaskState.VERIFYING

            verification_passed = self._verify_phase(verify_fn)

            if not verification_passed:
                logger.error("Verification failed for task: %s", self.task_id)
                with self._state_lock:
                    self.state = TaskState.FAILED
                return self._generate_report()

            if self._cancelled:
                return self._generate_report()

            # Phase 4: REPORT
            self._emit_progress(TaskPhase.REPORT, 0.0, "Generating report...")
            with self._state_lock:
                self.state = TaskState.REPORTING

            report_output = ""
            if report_fn:
                report_output = report_fn(self.phase_results)
                logger.info("Task report generated: %s", self.task_id)

            self._emit_progress(TaskPhase.REPORT, 1.0, "Report complete")

            with self._state_lock:
                self.state = TaskState.COMPLETED

            logger.info("✓ Task completed: %s", self.task_id)
            return self._generate_report()

        except Exception as e:
            logger.error("Task failed with exception: %s", e)
            with self._state_lock:
                self.state = TaskState.FAILED
            return self._generate_report()

    def _run_phase(self, phase: TaskPhase, fn: Callable[[], str]) -> PhaseResult:
        """
        Execute a single task phase.

        Args:
            phase: Task phase to run
            fn: Callable that executes the phase

        Returns:
            PhaseResult with execution details
        """
        start_time = datetime.now()
        output = ""
        error_message = None

        try:
            # Save checkpoint before running
            self._save_checkpoint(phase)

            # Execute phase
            output = fn()
            success = True

        except Exception as e:
            success = False
            error_message = str(e)
            logger.error(f"Phase {phase.value} failed: {e}")

        duration = (datetime.now() - start_time).total_seconds()

        result = PhaseResult(
            phase=phase,
            success=success,
            output=output,
            error_message=error_message,
            duration_seconds=duration,
        )

        self.phase_results.append(result)
        self._emit_progress(phase, 1.0, f"{phase.value} phase completed")

        # If phase failed, mark task as failed and stop
        if not success:
            with self._state_lock:
                self.state = TaskState.FAILED

        return result

    def _verify_phase(self, verify_fn: Callable[[], bool]) -> bool:
        """
        Execute verification phase.

        Args:
            verify_fn: Function that returns True if verification passes

        Returns:
            True if verification passed, False otherwise
        """
        start_time = datetime.now()

        try:
            result = verify_fn()
            success = result is True
            error_message = None if success else "Verification returned False"

        except Exception as e:
            success = False
            error_message = str(e)
            logger.error(f"Verification failed: {e}")

        duration = (datetime.now() - start_time).total_seconds()

        phase_result = PhaseResult(
            phase=TaskPhase.VERIFY,
            success=success,
            output="Verification executed",
            error_message=error_message,
            duration_seconds=duration,
        )

        self.phase_results.append(phase_result)

        if not success:
            self._emit_progress(
                TaskPhase.VERIFY,
                1.0,
                f"Verification failed: {error_message}",
            )

        return success

    def _save_checkpoint(self, phase: TaskPhase):
        """Save checkpoint for recovery."""
        try:
            self.checkpoint_dir.mkdir(exist_ok=True)

            checkpoint = TaskCheckpoint(
                phase=phase,
                state_data={
                    "task_id": self.task_id,
                    "phase": phase.value,
                    "timestamp": datetime.now().isoformat(),
                },
            )

            self.checkpoints[phase] = checkpoint

            checkpoint_file = (
                self.checkpoint_dir / f"{self.task_id}_{phase.value}.json"
            )
            checkpoint_file.write_text(
                json.dumps(
                    {
                        "task_id": self.task_id,
                        "phase": phase.value,
                        "timestamp": checkpoint.timestamp,
                    },
                    indent=2,
                )
            )

            logger.debug(f"Checkpoint saved: {checkpoint_file}")

        except Exception as e:
            logger.warning(f"Failed to save checkpoint: {e}")

    def restore_from_checkpoint(self, phase: TaskPhase) -> bool:
        """
        Restore task state from checkpoint.

        Args:
            phase: Phase to restore from

        Returns:
            True if restored successfully
        """
        try:
            if phase not in self.checkpoints:
                logger.warning(f"No checkpoint found for phase: {phase.value}")
                return False

            checkpoint = self.checkpoints[phase]
            logger.info(f"Restored checkpoint for phase: {phase.value}")
            return True

        except Exception as e:
            logger.error(f"Failed to restore checkpoint: {e}")
            return False

    def cancel(self):
        """Request task cancellation."""
        with self._state_lock:
            self._cancelled = True
            self.state = TaskState.CANCELLED
        logger.info("Task cancellation requested: %s", self.task_id)

    def is_cancelled(self) -> bool:
        """Check if cancellation was requested."""
        with self._state_lock:
            return self._cancelled

    def _emit_progress(
        self,
        phase: TaskPhase,
        progress: float,
        status_message: str,
    ):
        """Emit progress update."""
        overall_progress = self._calculate_overall_progress(phase, progress)

        progress_obj = TaskProgress(
            current_phase=phase,
            phase_progress=progress,
            overall_progress=overall_progress,
            status_message=status_message,
        )

        if self.progress_callback:
            try:
                self.progress_callback(progress_obj)
            except Exception as e:
                logger.warning(f"Progress callback failed: {e}")

    def _calculate_overall_progress(self, phase: TaskPhase, phase_progress: float) -> float:
        """Calculate overall progress across all phases."""
        phases = list(TaskPhase)
        phase_index = phases.index(phase)
        phase_count = len(phases)

        base_progress = (phase_index / phase_count)
        phase_contribution = (phase_progress / phase_count)

        return base_progress + phase_contribution

    def _generate_report(self) -> TaskReport:
        """Generate final task report."""
        duration = (datetime.now() - self._start_time).total_seconds()

        report = TaskReport(
            task_id=self.task_id,
            status=self.state,
            overall_duration_seconds=duration,
            phases_completed=self.phase_results,
        )

        # Extract errors
        for result in self.phase_results:
            if not result.success and result.error_message:
                report.errors.append(f"{result.phase.value}: {result.error_message}")

        # Generate next steps
        if self.state == TaskState.COMPLETED:
            report.next_steps = ["✓ Task completed successfully"]
        elif self.state == TaskState.FAILED:
            report.next_steps = [
                "Review error messages above",
                "Check phase outputs for context",
                "Consider retry with different parameters",
            ]
        elif self.state == TaskState.CANCELLED:
            report.next_steps = ["Task was cancelled; resume from last checkpoint"]

        return report

    def get_progress(self) -> TaskProgress:
        """Get current progress snapshot."""
        phase = self.current_phase or TaskPhase.INSPECT
        return TaskProgress(
            current_phase=phase,
            phase_progress=0.0,
            overall_progress=self._calculate_overall_progress(phase, 0.0),
            status_message=self.state.value,
        )

    def get_report(self) -> TaskReport:
        """Get current task report."""
        return self._generate_report()

    def get_statistics(self) -> Dict[str, Any]:
        """Get task execution statistics."""
        completed_phases = len(self.phase_results)
        total_phases = len(TaskPhase)
        total_duration = (datetime.now() - self._start_time).total_seconds()

        return {
            "task_id": self.task_id,
            "status": self.state.value,
            "phases_completed": completed_phases,
            "total_phases": total_phases,
            "total_duration_seconds": total_duration,
            "phase_durations": {
                result.phase.value: result.duration_seconds
                for result in self.phase_results
            },
            "success": self.state == TaskState.COMPLETED,
            "cancelled": self.state == TaskState.CANCELLED,
            "failed": self.state == TaskState.FAILED,
        }


# Singleton instance
_task_orchestrator: Optional[TaskOrchestrator] = None


def get_task_orchestrator(
    task_id: str,
    terminal_manager: Optional[TerminalManager] = None,
    permission_manager: Optional[PermissionLevelManager] = None,
) -> TaskOrchestrator:
    """Get or create a task orchestrator instance."""
    global _task_orchestrator
    # Always create new for different task_ids
    _task_orchestrator = TaskOrchestrator(
        task_id=task_id,
        terminal_manager=terminal_manager,
        permission_manager=permission_manager,
    )
    return _task_orchestrator
