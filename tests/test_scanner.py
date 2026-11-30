"""Automated tests for ProofStack static AST scanner and safety guards."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from app.engine.scanner import ProjectScanner, validate_project_path


class TestProjectScanner(unittest.TestCase):
    """Verify read-only scanning, pattern detection, and exclusion guards."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_detects_confirmed_syntax_error(self) -> None:
        broken = self.root / "broken.py"
        broken.write_text("def bad_func(:\n    return 1\n", encoding="utf-8")

        result = ProjectScanner().scan(self.root)
        self.assertEqual(result.files_scanned, 1)
        rules = [f["rule"] for f in result.findings]
        self.assertIn("PS-SYN001", rules)
        syn = next(f for f in result.findings if f["rule"] == "PS-SYN001")
        self.assertEqual(syn["category"], "confirmed_syntax_error")
        self.assertEqual(syn["severity"], "critical")

    def test_detects_static_security_and_reliability_patterns(self) -> None:
        sample = self.root / "service.py"
        original_content = (
            "import subprocess\n"
            "API_KEY = 'super_secret_token_value_12345'\n"
            "\n"
            "def run_cmd(cmd, items=[]):\n"
            "    try:\n"
            "        eval('1 + 1')\n"
            "        subprocess.run(cmd, shell=True)\n"
            "    except:\n"
            "        pass\n"
        )
        sample.write_text(original_content, encoding="utf-8")

        result = ProjectScanner().scan(self.root)
        rules = {f["rule"] for f in result.findings}
        self.assertIn("PS-SEC001", rules)
        self.assertIn("PS-SEC002", rules)
        self.assertIn("PS-SEC004", rules)
        self.assertIn("PS-REL001", rules)
        self.assertIn("PS-REL002", rules)

        # Ensure raw credential literal is never leaked in finding descriptions
        for finding in result.findings:
            self.assertNotIn("super_secret_token_value_12345", finding["description"])

        # Read-only guarantee: file content must remain completely untouched
        self.assertEqual(sample.read_text(encoding="utf-8"), original_content)

    def test_skips_excluded_directories(self) -> None:
        (self.root / "clean.py").write_text("def ok():\n    return 42\n", encoding="utf-8")
        for excluded in (".venv", ".git", "__pycache__", "node_modules", "build", "dist"):
            d = self.root / excluded
            d.mkdir(parents=True, exist_ok=True)
            (d / "bad.py").write_text("eval('should_not_be_scanned')\n", encoding="utf-8")

        result = ProjectScanner().scan(self.root)
        self.assertEqual(result.files_scanned, 1)
        self.assertEqual(len(result.findings), 0)

    def test_skips_files_exceeding_size_limit(self) -> None:
        huge = self.root / "huge.py"
        huge.write_text("x = 1\n" * 500, encoding="utf-8")

        result = ProjectScanner(max_file_size_bytes=200).scan(self.root)
        self.assertEqual(result.files_scanned, 0)
        self.assertEqual(result.files_skipped, 1)

    def test_validate_project_path_rejects_missing_directory(self) -> None:
        with self.assertRaises(ValueError):
            validate_project_path(str(self.root / "does_not_exist"))


if __name__ == "__main__":
    unittest.main()
