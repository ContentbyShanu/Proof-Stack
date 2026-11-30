"""Safe pytest discovery and controlled subprocess runner for ProofStack."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from app.engine.scanner import is_excluded_dir, validate_project_path

DEFAULT_TEST_TIMEOUT_SECONDS = 60
MIN_TIMEOUT_SECONDS = 5
MAX_TIMEOUT_SECONDS = 600


@dataclass
class TestRunResult:
    """Captured output and status from a controlled pytest execution."""

    project_path: str
    command: list[str]
    status: str  # passed, failed, no_tests, timeout, error
    return_code: int | None
    duration_seconds: float
    passed_count: int
    failed_count: int
    skipped_count: int
    error_count: int
    stdout: str
    stderr: str
    message: str


def discover_tests(project_path: str | Path) -> list[str]:
    """Discover pytest-style test files without executing any project code."""
    root = validate_project_path(str(project_path))
    test_files: list[str] = []

    for current_root, dirs, files in os.walk(root, topdown=True, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not is_excluded_dir(d))
        for filename in sorted(files):
            if not filename.endswith(".py"):
                continue
            if filename.startswith("test_") or filename.endswith("_test.py"):
                full_path = Path(current_root) / filename
                if not full_path.is_symlink():
                    test_files.append(full_path.relative_to(root).as_posix())

    return sorted(test_files)


def _parse_pytest_counts(output: str) -> tuple[int, int, int, int]:
    """Extract passed/failed/skipped/error counts from pytest summary output."""
    def _extract(label: str) -> int:
        matches = re.findall(rf"(\d+)\s+{label}", output)
        return int(matches[-1]) if matches else 0

    return (
        _extract("passed"),
        _extract("failed"),
        _extract("skipped"),
        _extract("error(?:s)?"),
    )


def _validate_target_file(root: Path, target_file: str | None) -> Path | None:
    if not target_file or not target_file.strip():
        return None
    candidate = (root / target_file.strip()).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("Selected test file must reside inside the project directory.") from exc
    if not candidate.is_file():
        raise ValueError(f"Selected test file does not exist: {target_file}")
    return candidate


def run_pytest(
    project_path: str | Path,
    target_file: str | None = None,
    timeout_seconds: int = DEFAULT_TEST_TIMEOUT_SECONDS,
) -> TestRunResult:
    """Execute pytest in a controlled subprocess without shell=True.

    Must only be invoked after explicit user confirmation.
    """
    root = validate_project_path(str(project_path))
    safe_timeout = max(
        MIN_TIMEOUT_SECONDS, min(MAX_TIMEOUT_SECONDS, int(timeout_seconds))
    )
    resolved_target = _validate_target_file(root, target_file)

    cmd: list[str] = [sys.executable, "-m", "pytest", "-v", "--tb=short"]
    if resolved_target is not None:
        cmd.append(str(resolved_target.relative_to(root)))

    # Make "src layout" projects importable without installing them.
    env = os.environ.copy()
    source_dir = root / "src"
    if source_dir.is_dir():
        env["PYTHONPATH"] = os.pathsep.join(
            part for part in (str(source_dir), env.get("PYTHONPATH", "")) if part
        )

    start = time.monotonic()
    try:
        completed = subprocess.run(
            cmd,
            cwd=str(root),
            env=env,
            capture_output=True,
            text=True,
            timeout=safe_timeout,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        elapsed = round(time.monotonic() - start, 2)
        stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return TestRunResult(
            project_path=str(root),
            command=cmd,
            status="timeout",
            return_code=None,
            duration_seconds=elapsed,
            passed_count=0,
            failed_count=0,
            skipped_count=0,
            error_count=1,
            stdout=stdout,
            stderr=stderr,
            message=f"Test execution exceeded timeout of {safe_timeout}s and was terminated.",
        )
    except OSError as exc:
        elapsed = round(time.monotonic() - start, 2)
        return TestRunResult(
            project_path=str(root),
            command=cmd,
            status="error",
            return_code=None,
            duration_seconds=elapsed,
            passed_count=0,
            failed_count=0,
            skipped_count=0,
            error_count=1,
            stdout="",
            stderr=str(exc),
            message=f"Failed to launch pytest subprocess: {exc}",
        )

    elapsed = round(time.monotonic() - start, 2)
    combined = f"{completed.stdout}\n{completed.stderr}"
    passed, failed, skipped, errors = _parse_pytest_counts(combined)

    if completed.returncode == 0:
        status = "passed"
        message = f"All tests passed ({passed} passed, {skipped} skipped) in {elapsed}s."
    elif completed.returncode == 5:
        status = "no_tests"
        message = "Pytest ran successfully but collected no tests."
    elif completed.returncode == 1:
        status = "failed"
        message = f"Tests completed with failures ({passed} passed, {failed} failed, {errors} errors)."
    else:
        status = "error"
        message = f"Pytest exited with code {completed.returncode}. Check stderr output."

    return TestRunResult(
        project_path=str(root),
        command=cmd,
        status=status,
        return_code=completed.returncode,
        duration_seconds=elapsed,
        passed_count=passed,
        failed_count=failed,
        skipped_count=skipped,
        error_count=errors,
        stdout=completed.stdout,
        stderr=completed.stderr,
        message=message,
    )
