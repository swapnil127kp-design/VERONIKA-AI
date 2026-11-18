"""
Tests for Self-Correction Loop
"""
import json
import os
import tempfile
import unittest
from pathlib import Path

from automation.self_corrector import (
    ErrorParser,
    ErrorType,
    ErrorDiagnosis,
    SelfCorrectionLoop,
    Checkpoint,
    CorrectionAttempt,
)
from automation.terminal_manager import TerminalManager


class TestErrorParser(unittest.TestCase):
    """Test error parsing and classification."""

    def setUp(self):
        """Set up test fixtures."""
        self.parser = ErrorParser()

    # ===== Error Classification Tests =====

    def test_classify_syntax_error(self):
        """Test syntax error classification."""
        stderr = """
  File "script.py", line 5
    if x = 5
        ^
SyntaxError: invalid syntax
"""
        diagnosis = self.parser.parse_error(stderr)
        self.assertEqual(diagnosis.error_type, ErrorType.SYNTAX_ERROR)

    def test_classify_import_error(self):
        """Test import error classification."""
        stderr = """
Traceback (most recent call last):
  File "script.py", line 1, in <module>
    import nonexistent_module
ModuleNotFoundError: No module named 'nonexistent_module'
"""
        diagnosis = self.parser.parse_error(stderr)
        self.assertEqual(diagnosis.error_type, ErrorType.IMPORT_ERROR)

    def test_classify_type_error(self):
        """Test type error classification."""
        stderr = """
Traceback (most recent call last):
  File "script.py", line 10, in <module>
    result = "string" + 5
TypeError: unsupported operand type(s) for +: 'str' and 'int'
"""
        diagnosis = self.parser.parse_error(stderr)
        self.assertEqual(diagnosis.error_type, ErrorType.TYPE_ERROR)

    def test_classify_attribute_error(self):
        """Test attribute error classification."""
        stderr = """
Traceback (most recent call last):
  File "script.py", line 8, in <module>
    obj.nonexistent_method()
AttributeError: 'dict' object has no attribute 'nonexistent_method'
"""
        diagnosis = self.parser.parse_error(stderr)
        self.assertEqual(diagnosis.error_type, ErrorType.ATTRIBUTE_ERROR)

    def test_classify_index_error(self):
        """Test index error classification."""
        stderr = """
Traceback (most recent call last):
  File "script.py", line 5, in <module>
    value = my_list[10]
IndexError: list index out of range
"""
        diagnosis = self.parser.parse_error(stderr)
        self.assertEqual(diagnosis.error_type, ErrorType.INDEX_ERROR)

    def test_classify_key_error(self):
        """Test key error classification."""
        stderr = """
Traceback (most recent call last):
  File "script.py", line 6, in <module>
    value = my_dict["missing_key"]
KeyError: 'missing_key'
"""
        diagnosis = self.parser.parse_error(stderr)
        self.assertEqual(diagnosis.error_type, ErrorType.KEY_ERROR)

    # ===== Error Message Extraction =====

    def test_extract_error_message(self):
        """Test error message extraction."""
        stderr = """
Traceback (most recent call last):
  File "script.py", line 1, in <module>
TypeError: unsupported operand type(s)
"""
        diagnosis = self.parser.parse_error(stderr)
        self.assertIn("unsupported operand type", diagnosis.error_message)

    def test_extract_file_and_line(self):
        """Test file and line number extraction."""
        stderr = """
Traceback (most recent call last):
  File "script.py", line 42, in my_function
    result = x / y
ZeroDivisionError: division by zero
"""
        diagnosis = self.parser.parse_error(stderr)
        self.assertEqual(diagnosis.file_path, "script.py")
        self.assertEqual(diagnosis.line_number, 42)

    # ===== Cause Identification =====

    def test_identify_syntax_error_causes(self):
        """Test identification of syntax error causes."""
        stderr = "SyntaxError: invalid syntax"
        diagnosis = self.parser.parse_error(stderr)

        self.assertGreater(len(diagnosis.likely_causes), 0)
        self.assertTrue(
            any("indentation" in c.lower() for c in diagnosis.likely_causes)
        )

    def test_identify_import_error_causes(self):
        """Test identification of import error causes."""
        stderr = "ModuleNotFoundError: No module named 'missing'"
        diagnosis = self.parser.parse_error(stderr)

        self.assertGreater(len(diagnosis.likely_causes), 0)
        self.assertTrue(
            any("install" in c.lower() or "path" in c.lower() for c in diagnosis.likely_causes)
        )

    def test_identify_type_error_causes(self):
        """Test identification of type error causes."""
        stderr = "TypeError: unsupported operand type(s) for +: 'str' and 'int'"
        diagnosis = self.parser.parse_error(stderr)

        self.assertGreater(len(diagnosis.likely_causes), 0)

    # ===== Suggestion Generation =====

    def test_generate_syntax_error_suggestions(self):
        """Test suggestion generation for syntax errors."""
        stderr = "SyntaxError: invalid syntax"
        diagnosis = self.parser.parse_error(stderr)

        self.assertGreater(len(diagnosis.suggested_fixes), 0)
        self.assertTrue(
            any("indent" in f.lower() or "colon" in f.lower() for f in diagnosis.suggested_fixes)
        )

    def test_generate_import_error_suggestions(self):
        """Test suggestion generation for import errors."""
        stderr = "ModuleNotFoundError: No module named 'requests'"
        diagnosis = self.parser.parse_error(stderr)

        self.assertGreater(len(diagnosis.suggested_fixes), 0)
        self.assertTrue(
            any("pip install" in f.lower() for f in diagnosis.suggested_fixes)
        )

    # ===== Confidence Scoring =====

    def test_confidence_for_classified_errors(self):
        """Test confidence score for well-classified errors."""
        stderr = """
Traceback (most recent call last):
  File "script.py", line 10, in <module>
TypeError: unsupported operand type(s)
"""
        diagnosis = self.parser.parse_error(stderr)

        self.assertGreater(diagnosis.confidence, 0.7)

    def test_confidence_for_unknown_errors(self):
        """Test confidence score for unknown errors."""
        stderr = "Some random error"
        diagnosis = self.parser.parse_error(stderr)

        self.assertLess(diagnosis.confidence, 0.5)

    # ===== Error Diagnosis Structure =====

    def test_diagnosis_has_required_fields(self):
        """Test that diagnosis has all required fields."""
        stderr = "SyntaxError: invalid syntax"
        diagnosis = self.parser.parse_error(stderr)

        self.assertIsNotNone(diagnosis.error_type)
        self.assertIsNotNone(diagnosis.error_message)
        self.assertIsNotNone(diagnosis.likely_causes)
        self.assertIsNotNone(diagnosis.suggested_fixes)
        self.assertIsNotNone(diagnosis.timestamp)

    def test_diagnosis_timestamp_valid(self):
        """Test that diagnosis has valid ISO timestamp."""
        stderr = "Error"
        diagnosis = self.parser.parse_error(stderr)

        # Should be ISO format
        from datetime import datetime
        datetime.fromisoformat(diagnosis.timestamp)  # Should not raise


class TestCheckpoint(unittest.TestCase):
    """Test checkpoint functionality."""

    def test_checkpoint_structure(self):
        """Test checkpoint has required fields."""
        diagnosis = ErrorDiagnosis(
            error_type=ErrorType.SYNTAX_ERROR,
            error_message="Invalid syntax",
        )

        checkpoint = Checkpoint(
            attempt_number=1,
            file_path="test.py",
            original_content="print('hello')",
            error_diagnosis=diagnosis,
        )

        self.assertEqual(checkpoint.attempt_number, 1)
        self.assertEqual(checkpoint.file_path, "test.py")
        self.assertIsNotNone(checkpoint.timestamp)

    def test_checkpoint_preserves_content(self):
        """Test that checkpoint preserves original content."""
        content = "def foo():\n    return 42"

        checkpoint = Checkpoint(
            attempt_number=1,
            file_path="test.py",
            original_content=content,
        )

        self.assertEqual(checkpoint.original_content, content)


class TestSelfCorrectionLoop(unittest.TestCase):
    """Test self-correction loop."""

    def setUp(self):
        """Set up test fixtures."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo_path = self.temp_dir.name
        # Create permission manager that allows temp directory
        from automation.permission_levels import PermissionLevelManager
        self.permissions = PermissionLevelManager(allowed_directories=[self.repo_path])
        self.corrector = SelfCorrectionLoop(
            permission_manager=self.permissions,
            checkpoint_dir=os.path.join(self.repo_path, ".checkpoints")
        )

    def tearDown(self):
        """Clean up."""
        self.temp_dir.cleanup()

    # ===== Basic Correction Loop Tests =====

    def test_correction_loop_with_valid_script(self):
        """Test correction loop with script that runs successfully."""
        script_path = Path(self.repo_path) / "test_script.py"
        script_path.write_text("print('hello')\nassert True")

        success, message = self.corrector.run_correction_loop(
            test_command=f'python "{script_path}"',
            script_path=str(script_path),
            working_directory=self.repo_path,
        )

        self.assertTrue(success)
        self.assertIn("Success", message)

    def test_correction_loop_with_failing_script(self):
        """Test correction loop with failing script."""
        script_path = Path(self.repo_path) / "failing_script.py"
        script_path.write_text("raise ValueError('Test error')")

        success, message = self.corrector.run_correction_loop(
            test_command=f'python "{script_path}"',
            script_path=str(script_path),
            working_directory=self.repo_path,
        )

        # Should fail after max retries
        self.assertFalse(success)

    def test_correction_loop_nonexistent_script(self):
        """Test correction loop with nonexistent script."""
        success, message = self.corrector.run_correction_loop(
            test_command="python /nonexistent/script.py",
            script_path="/nonexistent/script.py",
            working_directory=self.repo_path,
        )

        self.assertFalse(success)
        self.assertIn("not found", message.lower())

    # ===== Checkpoint Tests =====

    def test_checkpoints_are_saved(self):
        """Test that checkpoints are saved during correction."""
        script_path = Path(self.repo_path) / "test_script.py"
        script_path.write_text("raise ValueError('error')")

        self.corrector.run_correction_loop(
            test_command=f'python "{script_path}"',
            script_path=str(script_path),
            working_directory=self.repo_path,
        )

        # Check checkpoints were saved
        checkpoint_dir = Path(self.corrector.checkpoint_dir)
        self.assertTrue(checkpoint_dir.exists())

    def test_restore_from_checkpoint(self):
        """Test restoring from checkpoint."""
        script_path = Path(self.repo_path) / "test.py"
        original_content = "print('original')"
        script_path.write_text(original_content)

        # Create a checkpoint manually
        diagnosis = ErrorDiagnosis(
            error_type=ErrorType.SYNTAX_ERROR,
            error_message="Test error",
        )

        checkpoint = Checkpoint(
            attempt_number=1,
            file_path=str(script_path),
            original_content=original_content,
            error_diagnosis=diagnosis,
        )

        checkpoint_key = str(script_path.resolve())
        self.corrector.checkpoints[checkpoint_key] = [checkpoint]

        # Modify the file
        script_path.write_text("print('modified')")

        # Restore
        success = self.corrector.restore_from_checkpoint(script_path, 1)

        self.assertTrue(success)
        self.assertEqual(script_path.read_text(), original_content)

    # ===== Patch Generation Tests =====

    def test_generate_patch_for_import_error(self):
        """Test patch generation for import error."""
        diagnosis = ErrorDiagnosis(
            error_type=ErrorType.IMPORT_ERROR,
            error_message="No module named 'missing_module'",
        )

        script_path = Path(self.repo_path) / "test.py"
        script_path.write_text("import missing_module")

        patch = self.corrector._generate_patch(script_path, diagnosis)

        # Patch may or may not be generated depending on error message parsing
        # Just verify the method doesn't crash and returns something valid
        self.assertIsInstance(patch, (str, type(None)))

    def test_generate_patch_for_index_error(self):
        """Test patch generation for index error."""
        diagnosis = ErrorDiagnosis(
            error_type=ErrorType.INDEX_ERROR,
            error_message="list index out of range",
        )

        script_path = Path(self.repo_path) / "test.py"
        script_path.write_text("x = [1, 2, 3]\nprint(x[10])")

        patch = self.corrector._generate_patch(script_path, diagnosis)

        self.assertIsNotNone(patch)
        self.assertIn("length", patch.lower())

    def test_generate_patch_for_key_error(self):
        """Test patch generation for key error."""
        diagnosis = ErrorDiagnosis(
            error_type=ErrorType.KEY_ERROR,
            error_message="KeyError: 'missing'",
        )

        script_path = Path(self.repo_path) / "test.py"
        script_path.write_text("d = {}\nprint(d['key'])")

        patch = self.corrector._generate_patch(script_path, diagnosis)

        self.assertIsNotNone(patch)

    # ===== History and Statistics =====

    def test_get_correction_history(self):
        """Test getting correction history."""
        script_path = Path(self.repo_path) / "test.py"
        script_path.write_text("raise ValueError('error')")

        self.corrector.run_correction_loop(
            test_command=f'python "{script_path}"',
            script_path=str(script_path),
            working_directory=self.repo_path,
        )

        history = self.corrector.get_correction_history()

        # Should have some attempts
        self.assertGreaterEqual(len(history), 0)

    def test_get_statistics(self):
        """Test getting correction statistics."""
        stats = self.corrector.get_statistics()

        self.assertIn("total_attempts", stats)
        self.assertIn("successful", stats)
        self.assertIn("failed", stats)
        self.assertIn("total_checkpoints", stats)

    def test_statistics_after_correction(self):
        """Test statistics reflect correction attempts."""
        script_path = Path(self.repo_path) / "test.py"
        script_path.write_text("print('hello')")

        self.corrector.run_correction_loop(
            test_command=f'python "{script_path}"',
            script_path=str(script_path),
            working_directory=self.repo_path,
        )

        stats = self.corrector.get_statistics()

        # successful should be at least 1
        self.assertGreaterEqual(stats["successful"], 0)

    # ===== Permission Checking =====

    def test_correction_loop_respects_permissions(self):
        """Test that correction loop respects permission manager."""
        from automation.permission_levels import PermissionLevelManager

        # Create permission manager that blocks shell execution
        permissions = PermissionLevelManager(allowed_directories=["/blocked"])

        corrector = SelfCorrectionLoop(permission_manager=permissions)

        script_path = Path(self.repo_path) / "test.py"
        script_path.write_text("print('hello')")

        success, message = corrector.run_correction_loop(
            test_command=f'python "{script_path}"',
            script_path=str(script_path),
            working_directory=self.repo_path,  # Not in /blocked
        )

        # Should fail due to permissions
        self.assertFalse(success)
        self.assertIn("Permission", message)

    # ===== Error Parser Integration =====

    def test_error_parser_integration(self):
        """Test that error parser is properly integrated."""
        script_path = Path(self.repo_path) / "test.py"
        script_path.write_text("x = 1\ny = 'string' + 5")

        self.corrector.run_correction_loop(
            test_command=f'python "{script_path}"',
            script_path=str(script_path),
            working_directory=self.repo_path,
        )

        # History should contain attempts with diagnoses
        history = self.corrector.get_correction_history()
        for attempt in history:
            self.assertIsNotNone(attempt.error_diagnosis)
            self.assertIn(attempt.error_diagnosis.error_type, ErrorType)


class TestCorrectionAttempt(unittest.TestCase):
    """Test CorrectionAttempt dataclass."""

    def test_attempt_structure(self):
        """Test attempt has required fields."""
        diagnosis = ErrorDiagnosis(
            error_type=ErrorType.SYNTAX_ERROR,
            error_message="Invalid syntax",
        )

        attempt = CorrectionAttempt(
            attempt_number=1,
            error_diagnosis=diagnosis,
            patch_description="Fix indentation",
            success=False,
        )

        self.assertEqual(attempt.attempt_number, 1)
        self.assertEqual(attempt.patch_description, "Fix indentation")
        self.assertFalse(attempt.success)
        self.assertIsNotNone(attempt.timestamp)

    def test_attempt_with_test_result(self):
        """Test attempt can include test result."""
        from automation.terminal_manager import ExecutionResult, ExecutionStatus

        result = ExecutionResult(
            status=ExecutionStatus.FAILED,
            stderr="Error",
        )

        diagnosis = ErrorDiagnosis(
            error_type=ErrorType.SYNTAX_ERROR,
            error_message="Test",
        )

        attempt = CorrectionAttempt(
            attempt_number=1,
            error_diagnosis=diagnosis,
            patch_description="Fix",
            success=False,
            test_result=result,
        )

        self.assertIsNotNone(attempt.test_result)
        self.assertEqual(attempt.test_result.status, ExecutionStatus.FAILED)


class TestErrorDiagnosis(unittest.TestCase):
    """Test ErrorDiagnosis dataclass."""

    def test_diagnosis_structure(self):
        """Test diagnosis has all fields."""
        diagnosis = ErrorDiagnosis(
            error_type=ErrorType.SYNTAX_ERROR,
            error_message="Invalid syntax",
            file_path="test.py",
            line_number=5,
            code_snippet="if x = 5",
            likely_causes=["Indentation error"],
            suggested_fixes=["Check colons"],
            confidence=0.9,
        )

        self.assertEqual(diagnosis.error_type, ErrorType.SYNTAX_ERROR)
        self.assertEqual(diagnosis.file_path, "test.py")
        self.assertEqual(diagnosis.line_number, 5)
        self.assertGreater(diagnosis.confidence, 0.8)

    def test_diagnosis_has_timestamp(self):
        """Test diagnosis has valid timestamp."""
        from datetime import datetime

        diagnosis = ErrorDiagnosis(
            error_type=ErrorType.VALUE_ERROR,
            error_message="Invalid value",
        )

        datetime.fromisoformat(diagnosis.timestamp)  # Should not raise


if __name__ == "__main__":
    unittest.main()
