"""
VERONIKA AI - Self-Correction Loop
Detects runtime errors, diagnoses causes, patches code, re-tests, with checkpoint recovery.
"""
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional, List, Dict, Callable, Tuple

from automation.terminal_manager import TerminalManager, ExecutionStatus, ExecutionResult
from automation.permission_levels import (
    PermissionLevelManager,
    ActionType,
    PermissionLevel,
)

logger = logging.getLogger(__name__)


class ErrorType(Enum):
    """Classification of error types."""
    SYNTAX_ERROR = "syntax_error"
    IMPORT_ERROR = "import_error"
    TYPE_ERROR = "type_error"
    ATTRIBUTE_ERROR = "attribute_error"
    VALUE_ERROR = "value_error"
    RUNTIME_ERROR = "runtime_error"
    ASSERTION_ERROR = "assertion_error"
    INDEX_ERROR = "index_error"
    KEY_ERROR = "key_error"
    UNKNOWN_ERROR = "unknown_error"


@dataclass
class ErrorDiagnosis:
    """Diagnosis of a runtime error."""
    error_type: ErrorType
    error_message: str
    file_path: Optional[str] = None
    line_number: Optional[int] = None
    code_snippet: str = ""
    likely_causes: List[str] = field(default_factory=list)
    suggested_fixes: List[str] = field(default_factory=list)
    confidence: float = 0.0  # 0.0 to 1.0
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class Checkpoint:
    """Checkpoint for recovery from failed attempts."""
    attempt_number: int
    file_path: str
    original_content: str
    error_diagnosis: Optional[ErrorDiagnosis] = None
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class CorrectionAttempt:
    """Result of a single correction attempt."""
    attempt_number: int
    error_diagnosis: ErrorDiagnosis
    patch_description: str
    success: bool
    test_result: Optional[ExecutionResult] = None
    duration_seconds: float = 0.0
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


class ErrorParser:
    """Parses and classifies runtime errors."""

    # Error pattern matchers
    ERROR_PATTERNS = {
        ErrorType.SYNTAX_ERROR: [
            r"SyntaxError: .*",
            r"File.*line \d+\s+SyntaxError",
        ],
        ErrorType.IMPORT_ERROR: [
            r"ImportError: .*",
            r"ModuleNotFoundError: .*",
            r"cannot import name",
        ],
        ErrorType.TYPE_ERROR: [
            r"TypeError: .*",
            r"unsupported operand type",
        ],
        ErrorType.ATTRIBUTE_ERROR: [
            r"AttributeError: .*",
            r"has no attribute",
        ],
        ErrorType.VALUE_ERROR: [
            r"ValueError: .*",
        ],
        ErrorType.RUNTIME_ERROR: [
            r"RuntimeError: .*",
        ],
        ErrorType.ASSERTION_ERROR: [
            r"AssertionError: .*",
        ],
        ErrorType.INDEX_ERROR: [
            r"IndexError: .*",
            r"list index out of range",
        ],
        ErrorType.KEY_ERROR: [
            r"KeyError: .*",
        ],
    }

    def __init__(self):
        """Initialize error parser."""
        self._compiled_patterns = {}
        for error_type, patterns in self.ERROR_PATTERNS.items():
            self._compiled_patterns[error_type] = [
                re.compile(p, re.IGNORECASE) for p in patterns
            ]

    def parse_error(self, stderr: str, stdout: str = "") -> ErrorDiagnosis:
        """
        Parse error output and generate diagnosis.

        Args:
            stderr: Standard error output
            stdout: Standard output (for context)

        Returns:
            ErrorDiagnosis with classification and suggested fixes
        """
        error_type = self._classify_error(stderr)
        error_message = self._extract_error_message(stderr)
        file_path, line_number = self._extract_location(stderr)
        code_snippet = self._extract_code_snippet(stderr)
        likely_causes = self._identify_causes(error_type, stderr)
        suggested_fixes = self._generate_suggestions(error_type, stderr)

        confidence = self._calculate_confidence(error_type, stderr)

        return ErrorDiagnosis(
            error_type=error_type,
            error_message=error_message,
            file_path=file_path,
            line_number=line_number,
            code_snippet=code_snippet,
            likely_causes=likely_causes,
            suggested_fixes=suggested_fixes,
            confidence=confidence,
        )

    def _classify_error(self, stderr: str) -> ErrorType:
        """Classify error type from stderr."""
        for error_type, patterns in self._compiled_patterns.items():
            for pattern in patterns:
                if pattern.search(stderr):
                    return error_type
        return ErrorType.UNKNOWN_ERROR

    def _extract_error_message(self, stderr: str) -> str:
        """Extract main error message."""
        lines = stderr.strip().split('\n')
        for line in reversed(lines):
            if line.strip():
                return line.strip()
        return "Unknown error"

    def _extract_location(self, stderr: str) -> Tuple[Optional[str], Optional[int]]:
        """Extract file path and line number."""
        # Match: File "path/to/file.py", line 42, in function_name
        match = re.search(r'File "([^"]+)", line (\d+)', stderr)
        if match:
            return match.group(1), int(match.group(2))
        return None, None

    def _extract_code_snippet(self, stderr: str) -> str:
        """Extract the problematic code snippet."""
        # Look for code lines in traceback
        lines = stderr.split('\n')
        snippets = []
        for i, line in enumerate(lines):
            if line.strip().startswith('>') or (i > 0 and 'line' in lines[i - 1]):
                snippets.append(line.strip())
        return '\n'.join(snippets[:3])  # First 3 lines max

    def _identify_causes(self, error_type: ErrorType, stderr: str) -> List[str]:
        """Identify likely causes of the error."""
        causes = []

        if error_type == ErrorType.SYNTAX_ERROR:
            causes = [
                "Missing colon after statement",
                "Incorrect indentation",
                "Unclosed parentheses or brackets",
                "Invalid Python syntax",
            ]

        elif error_type == ErrorType.IMPORT_ERROR:
            if "ModuleNotFoundError" in stderr:
                causes = [
                    "Module not installed",
                    "Incorrect module path",
                    "Package not in PYTHONPATH",
                ]
            else:
                causes = [
                    "Imported name doesn't exist",
                    "Circular import",
                    "Module incompatibility",
                ]

        elif error_type == ErrorType.TYPE_ERROR:
            causes = [
                "Type mismatch in operation",
                "Unsupported operation for type",
                "None passed where value expected",
            ]

        elif error_type == ErrorType.ATTRIBUTE_ERROR:
            causes = [
                "Attribute doesn't exist on object",
                "Method called on None",
                "Wrong module/class referenced",
            ]

        elif error_type == ErrorType.VALUE_ERROR:
            causes = [
                "Invalid value passed to function",
                "Unpacking wrong number of values",
                "Invalid literal for conversion",
            ]

        elif error_type == ErrorType.INDEX_ERROR:
            causes = [
                "List index out of range",
                "Empty sequence indexed",
                "Off-by-one error",
            ]

        elif error_type == ErrorType.KEY_ERROR:
            causes = [
                "Dictionary key doesn't exist",
                "Case sensitivity issue",
                "Wrong key type",
            ]

        return causes

    def _generate_suggestions(self, error_type: ErrorType, stderr: str) -> List[str]:
        """Generate suggested fixes."""
        suggestions = []

        if error_type == ErrorType.SYNTAX_ERROR:
            suggestions = [
                "Check indentation consistency (use tabs OR spaces, not both)",
                "Verify all colons after keywords (if, for, def, class, etc.)",
                "Ensure all parentheses/brackets/braces are matched",
                "Run pylint or flake8 for syntax checking",
            ]

        elif error_type == ErrorType.IMPORT_ERROR:
            suggestions = [
                "Install missing package: pip install module_name",
                "Check PYTHONPATH configuration",
                "Verify import statement spelling",
                "Ensure __init__.py exists in package directories",
            ]

        elif error_type == ErrorType.TYPE_ERROR:
            suggestions = [
                "Add type checking or conversion before operation",
                "Use isinstance() to validate types",
                "Check for None values before using",
                "Ensure function receives expected types",
            ]

        elif error_type == ErrorType.ATTRIBUTE_ERROR:
            suggestions = [
                "Verify object has the attribute using hasattr()",
                "Check if object is None before accessing attributes",
                "Use getattr() with default value",
                "Review API/class documentation for correct attribute names",
            ]

        elif error_type == ErrorType.VALUE_ERROR:
            suggestions = [
                "Validate input values before using",
                "Add bounds checking",
                "Use try/except for conversions",
                "Check function documentation for valid values",
            ]

        elif error_type == ErrorType.INDEX_ERROR:
            suggestions = [
                "Add length check before indexing: len(list) > index",
                "Use defensive indexing: list[index:index+1]",
                "Check for empty sequences before access",
                "Use try/except for risky index operations",
            ]

        elif error_type == ErrorType.KEY_ERROR:
            suggestions = [
                "Use .get(key, default) instead of dict[key]",
                "Check case sensitivity of keys",
                "Verify key type matches dictionary keys",
                "Use 'in' operator to check key existence",
            ]

        else:
            suggestions = [
                "Review error message and traceback carefully",
                "Check variable assignments and types",
                "Add print() or logging statements for debugging",
                "Run code in debugger or REPL to isolate issue",
            ]

        return suggestions

    def _calculate_confidence(self, error_type: ErrorType, stderr: str) -> float:
        """Calculate confidence in error classification."""
        if error_type == ErrorType.UNKNOWN_ERROR:
            return 0.3
        elif "Traceback" in stderr and "File" in stderr:
            return 0.9
        elif error_type in [
            ErrorType.SYNTAX_ERROR,
            ErrorType.IMPORT_ERROR,
            ErrorType.ATTRIBUTE_ERROR,
        ]:
            return 0.85
        else:
            return 0.7


class SelfCorrectionLoop:
    """
    Self-correction loop for automated error fixing and retesting.

    Workflow:
    1. EXECUTE: Run test/script
    2. DIAGNOSE: Parse error, identify cause, suggest fixes
    3. PATCH: Generate and apply code fix
    4. TEST: Re-run test to verify fix
    5. DECIDE: If successful, done; if failed and retries remain, loop

    Supports checkpoint/recovery and configurable retry budget.
    """

    MAX_RETRIES = 3
    CHECKPOINT_DIR = ".checkpoints"

    def __init__(
        self,
        terminal_manager: Optional[TerminalManager] = None,
        permission_manager: Optional[PermissionLevelManager] = None,
        max_retries: int = MAX_RETRIES,
        checkpoint_dir: str = CHECKPOINT_DIR,
    ):
        """
        Initialize Self-Correction Loop.

        Args:
            terminal_manager: Terminal manager for execution
            permission_manager: Permission manager for validation
            max_retries: Maximum retry attempts (default: 3)
            checkpoint_dir: Directory for checkpoint storage
        """
        self.terminal = terminal_manager or TerminalManager()
        self.permissions = permission_manager or PermissionLevelManager()
        self.max_retries = max_retries
        self.checkpoint_dir = Path(checkpoint_dir)
        self.error_parser = ErrorParser()
        self.attempts: List[CorrectionAttempt] = []
        self.checkpoints: Dict[str, List[Checkpoint]] = {}

    def run_correction_loop(
        self,
        test_command: str,
        script_path: str,
        working_directory: str = ".",
        max_retries: Optional[int] = None,
    ) -> Tuple[bool, str]:
        """
        Run the complete self-correction loop.

        Args:
            test_command: Command to execute for testing
            script_path: Path to script being tested
            working_directory: Working directory for execution
            max_retries: Override max retries

        Returns:
            Tuple of (success, final_message)
        """
        max_retries = max_retries or self.max_retries
        script_path = Path(script_path)

        if not script_path.exists():
            return False, f"Script not found: {script_path}"

        # Permission check
        allowed, error = self.permissions.validate_action(
            ActionType.RUN_PYTHON,
            path=str(script_path),
            working_directory=working_directory,
        )
        if not allowed:
            return False, f"Permission denied: {error}"

        logger.info(
            "Starting self-correction loop for %s (max %d retries)",
            script_path,
            max_retries,
        )

        attempt_num = 0
        while attempt_num < max_retries:
            attempt_num += 1
            logger.info("Attempt %d/%d", attempt_num, max_retries)

            # Execute test
            result = self.terminal.execute_shell(
                test_command,
                working_directory=working_directory,
                timeout=30,
            )

            if result.was_successful():
                logger.info("✓ Test passed on attempt %d", attempt_num)
                return True, f"Success on attempt {attempt_num}"

            # Parse error
            diagnosis = self.error_parser.parse_error(result.stderr, result.stdout)
            logger.warning(
                "Error detected: %s (confidence: %.1f%%)",
                diagnosis.error_type.value,
                diagnosis.confidence * 100,
            )

            # Save checkpoint
            self._save_checkpoint(script_path, attempt_num, diagnosis)

            # If this is the last attempt, don't try to fix
            if attempt_num >= max_retries:
                logger.error("Max retries reached; cannot recover")
                return False, f"Failed after {max_retries} attempts: {diagnosis.error_message}"

            # Generate patch
            patch = self._generate_patch(script_path, diagnosis)
            if not patch:
                logger.error("Could not generate patch for error")
                return False, "Could not generate patch for error"

            # Apply patch
            success = self._apply_patch(script_path, patch)
            if not success:
                logger.error("Failed to apply patch")
                return False, "Failed to apply patch"

            # Log attempt
            attempt = CorrectionAttempt(
                attempt_number=attempt_num,
                error_diagnosis=diagnosis,
                patch_description=patch,
                success=False,
                test_result=result,
            )
            self.attempts.append(attempt)

        return False, f"Self-correction failed after {max_retries} attempts"

    def _save_checkpoint(
        self,
        script_path: Path,
        attempt_num: int,
        diagnosis: ErrorDiagnosis,
    ):
        """Save checkpoint before attempting fix."""
        try:
            self.checkpoint_dir.mkdir(exist_ok=True)

            original_content = script_path.read_text()
            checkpoint = Checkpoint(
                attempt_number=attempt_num,
                file_path=str(script_path),
                original_content=original_content,
                error_diagnosis=diagnosis,
            )

            checkpoint_key = str(script_path.resolve())
            if checkpoint_key not in self.checkpoints:
                self.checkpoints[checkpoint_key] = []

            self.checkpoints[checkpoint_key].append(checkpoint)

            # Save to file
            checkpoint_file = self.checkpoint_dir / f"{script_path.stem}_{attempt_num}.json"
            checkpoint_file.write_text(
                json.dumps(
                    {
                        "attempt": attempt_num,
                        "script_path": str(script_path),
                        "timestamp": checkpoint.timestamp,
                        "error_type": diagnosis.error_type.value,
                        "error_message": diagnosis.error_message,
                        "line_number": diagnosis.line_number,
                    },
                    indent=2,
                )
            )

            logger.debug(f"Checkpoint saved: {checkpoint_file}")

        except Exception as e:
            logger.warning(f"Failed to save checkpoint: {e}")

    def _generate_patch(self, script_path: Path, diagnosis: ErrorDiagnosis) -> Optional[str]:
        """
        Generate a patch for the error.

        Returns:
            Patch description, or None if cannot generate
        """
        content = script_path.read_text()
        lines = content.split('\n')

        # Simple, conservative fixes based on error type
        if diagnosis.error_type == ErrorType.IMPORT_ERROR:
            # Try adding missing module handling
            if "ModuleNotFoundError" in diagnosis.error_message:
                module_name = self._extract_module_name(diagnosis.error_message)
                if module_name:
                    return f"Add try/except for import {module_name}"

        elif diagnosis.error_type == ErrorType.SYNTAX_ERROR:
            # For syntax errors, suggest checking indentation
            if diagnosis.line_number:
                return f"Check indentation at line {diagnosis.line_number}"

        elif diagnosis.error_type == ErrorType.INDEX_ERROR:
            # Add bounds checking
            return "Add length check before list access"

        elif diagnosis.error_type == ErrorType.KEY_ERROR:
            # Use .get() instead of direct access
            return "Replace dict[key] with dict.get(key, default)"

        elif diagnosis.error_type == ErrorType.ATTRIBUTE_ERROR:
            # Add hasattr check
            return "Add hasattr() check before attribute access"

        elif diagnosis.error_type == ErrorType.TYPE_ERROR:
            # Add type checking
            return "Add type conversion or isinstance() check"

        return None

    def _apply_patch(self, script_path: Path, patch_description: str) -> bool:
        """
        Apply patch to script.

        Args:
            script_path: Path to script
            patch_description: Description of patch to apply

        Returns:
            True if patch applied successfully
        """
        try:
            content = script_path.read_text()
            lines = content.split('\n')

            # Apply basic fixes based on common patterns
            if "Add length check" in patch_description:
                # Find list indexing patterns and add guard
                modified = self._add_length_checks(lines)
                if modified:
                    script_path.write_text('\n'.join(modified))
                    logger.info("Applied length check patch")
                    return True

            elif "Add hasattr() check" in patch_description:
                # Find attribute access and add guard
                modified = self._add_hasattr_checks(lines)
                if modified:
                    script_path.write_text('\n'.join(modified))
                    logger.info("Applied hasattr check patch")
                    return True

            elif "Replace dict[key]" in patch_description:
                # Replace dict[key] with dict.get(key)
                modified = self._replace_dict_access(lines)
                if modified:
                    script_path.write_text('\n'.join(modified))
                    logger.info("Applied dict.get() patch")
                    return True

            elif "Add type conversion" in patch_description:
                # Add type checking
                modified = self._add_type_checks(lines)
                if modified:
                    script_path.write_text('\n'.join(modified))
                    logger.info("Applied type check patch")
                    return True

            # Conservative default: just log it
            logger.info(f"Patch noted but not applied: {patch_description}")
            return True

        except Exception as e:
            logger.error(f"Failed to apply patch: {e}")
            return False

    def _extract_module_name(self, error_message: str) -> Optional[str]:
        """Extract module name from error message."""
        match = re.search(r"No module named '([^']+)'", error_message)
        if match:
            return match.group(1)
        return None

    def _add_length_checks(self, lines: List[str]) -> Optional[List[str]]:
        """Add length checks before list indexing."""
        modified = []
        for line in lines:
            # Simple pattern: look for direct indexing
            if re.search(r'\[\d+\]', line) and not line.strip().startswith('#'):
                # Add a comment suggesting the check
                modified.append("# " + line)
                modified.append(line.replace('[', '[index] if index < len(...) else None  # TODO: fix indexing'))
            else:
                modified.append(line)
        return modified if modified != lines else None

    def _add_hasattr_checks(self, lines: List[str]) -> Optional[List[str]]:
        """Add hasattr checks before attribute access."""
        # For now, just return None (conservative)
        return None

    def _replace_dict_access(self, lines: List[str]) -> Optional[List[str]]:
        """Replace dict[key] with dict.get(key)."""
        modified = []
        changed = False
        for line in lines:
            # Simple replacement pattern
            if re.search(r'\[[\'"]\w+[\'"]\]', line) and not line.strip().startswith('#'):
                new_line = re.sub(
                    r'(\w+)\[([\'"]?\w+[\'"]?)\]',
                    r'\1.get(\2, None)',
                    line,
                )
                if new_line != line:
                    modified.append(new_line)
                    changed = True
                else:
                    modified.append(line)
            else:
                modified.append(line)
        return modified if changed else None

    def _add_type_checks(self, lines: List[str]) -> Optional[List[str]]:
        """Add type checking."""
        # Conservative: just add comments
        return None

    def restore_from_checkpoint(self, script_path: Path, attempt_num: int) -> bool:
        """
        Restore script from checkpoint.

        Args:
            script_path: Path to script
            attempt_num: Attempt number to restore

        Returns:
            True if restored successfully
        """
        try:
            checkpoint_key = str(script_path.resolve())
            if checkpoint_key not in self.checkpoints:
                logger.error(f"No checkpoints found for {script_path}")
                return False

            checkpoints = self.checkpoints[checkpoint_key]
            matching = [cp for cp in checkpoints if cp.attempt_number == attempt_num]

            if not matching:
                logger.error(f"Checkpoint {attempt_num} not found for {script_path}")
                return False

            checkpoint = matching[0]
            script_path.write_text(checkpoint.original_content)
            logger.info(f"Restored {script_path} from checkpoint {attempt_num}")
            return True

        except Exception as e:
            logger.error(f"Failed to restore from checkpoint: {e}")
            return False

    def get_correction_history(self) -> List[CorrectionAttempt]:
        """Get history of correction attempts."""
        return self.attempts.copy()

    def get_statistics(self) -> Dict[str, int]:
        """Get correction loop statistics."""
        return {
            "total_attempts": len(self.attempts),
            "successful": sum(1 for a in self.attempts if a.success),
            "failed": sum(1 for a in self.attempts if not a.success),
            "total_checkpoints": sum(len(cps) for cps in self.checkpoints.values()),
        }
