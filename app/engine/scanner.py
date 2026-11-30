"""Read-only Python AST static scanner for ProofStack.

Important scope note:
Static inspection identifies confirmed syntax errors, static-analysis warnings,
and heuristic risk indicators. It never executes scanned code, never modifies
source files, and cannot prove that a project is completely secure.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import re
from typing import Any

EXCLUDED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "env",
        "ENV",
        "__pycache__",
        "node_modules",
        "build",
        "dist",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
        ".eggs",
        "site-packages",
        ".idea",
        ".vscode",
    }
)

DEFAULT_MAX_FILE_SIZE_BYTES = 1_048_576  # 1 MB per source file

SECRET_NAME_PATTERN = re.compile(
    r"(?i)(api_?key|secret_?key|password|passwd|access_?token|auth_?token|private_?key)"
)
PLACEHOLDER_VALUES = frozenset(
    {
        "",
        "changeme",
        "change_me",
        "your_api_key",
        "your_secret",
        "example",
        "placeholder",
        "test",
        "dummy",
        "none",
        "null",
        "xxx",
    }
)


@dataclass
class ScanResult:
    """Structured output of a read-only static project scan."""

    project_path: str
    files_scanned: int = 0
    files_skipped: int = 0
    skipped_reasons: list[str] = field(default_factory=list)
    findings: list[dict[str, Any]] = field(default_factory=list)


def validate_project_path(raw_path: str) -> Path:
    """Validate that raw_path points to an existing local directory."""
    if not raw_path or not raw_path.strip():
        raise ValueError("Project path cannot be empty.")

    candidate = Path(raw_path.strip()).expanduser()
    if not candidate.exists():
        raise ValueError(f"Path does not exist: {candidate}")
    if not candidate.is_dir():
        raise ValueError(f"Path must be a directory: {candidate}")

    resolved = candidate.resolve()
    if not os.access(resolved, os.R_OK):
        raise ValueError(f"Directory is not readable: {resolved}")
    return resolved


def is_excluded_dir(dir_name: str) -> bool:
    """Return True if a directory should be skipped during traversal."""
    return (
        dir_name in EXCLUDED_DIRS
        or dir_name.startswith(".venv")
        or dir_name.endswith(".egg-info")
    )


def iter_python_files(
    root: Path, max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES
) -> tuple[list[Path], list[str]]:
    """Safely discover readable Python files under root without following symlink loops."""
    discovered: list[Path] = []
    skipped: list[str] = []

    for current_root, dirs, files in os.walk(root, topdown=True, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not is_excluded_dir(d))
        for filename in sorted(files):
            if not filename.endswith(".py"):
                continue
            file_path = Path(current_root) / filename
            if file_path.is_symlink():
                skipped.append(f"{file_path.relative_to(root)} (symlink skipped)")
                continue
            try:
                size = file_path.stat().st_size
            except OSError as exc:
                skipped.append(f"{file_path.relative_to(root)} (unreadable: {exc})")
                continue
            if size > max_file_size_bytes:
                skipped.append(
                    f"{file_path.relative_to(root)} (exceeds {max_file_size_bytes // 1024} KB limit)"
                )
                continue
            discovered.append(file_path)

    return discovered, skipped


def files_signature(files: list[Path]) -> tuple[tuple[str, int, int], ...]:
    """Cheap change detector: path, modification time and size of every file."""
    signature = []
    for file_path in files:
        try:
            info = file_path.stat()
        except OSError:
            signature.append((str(file_path), -1, -1))
            continue
        signature.append((str(file_path), info.st_mtime_ns, info.st_size))
    return tuple(signature)


def _fingerprint(rule: str, rel_path: str, line_number: int) -> str:
    payload = f"{rule}|{rel_path}|{line_number}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:24]


def _make_finding(
    rule: str,
    severity: str,
    category: str,
    title: str,
    description: str,
    rel_path: str,
    line_number: int,
) -> dict[str, Any]:
    return {
        "rule": rule,
        "severity": severity,
        "category": category,
        "title": title,
        "description": description,
        "file_path": rel_path,
        "line_number": max(1, int(line_number)),
        "fingerprint": _fingerprint(rule, rel_path, max(1, int(line_number))),
    }


def _max_nesting_depth(node: ast.AST, current: int = 0) -> int:
    """Compute maximum control-flow nesting depth inside a function body."""
    branch_types = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith)
    max_depth = current
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        next_depth = current + 1 if isinstance(child, branch_types) else current
        max_depth = max(max_depth, _max_nesting_depth(child, next_depth))
    return max_depth


def _is_test_file(rel_path: str) -> bool:
    name = Path(rel_path).name
    parts = Path(rel_path).parts
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or "tests" in parts
    )


class _ASTFindingVisitor(ast.NodeVisitor):
    """AST visitor collecting static warnings and heuristic indicators."""

    def __init__(self, rel_path: str) -> None:
        self.rel_path = rel_path
        self.is_test = _is_test_file(rel_path)
        self.findings: list[dict[str, Any]] = []

    def _add(
        self,
        rule: str,
        severity: str,
        category: str,
        title: str,
        description: str,
        lineno: int,
    ) -> None:
        self.findings.append(
            _make_finding(
                rule=rule,
                severity=severity,
                category=category,
                title=title,
                description=description,
                rel_path=self.rel_path,
                line_number=lineno,
            )
        )

    def visit_Call(self, node: ast.Call) -> None:
        func_name = self._resolve_call_name(node.func)

        # PS-SEC001: Dynamic code execution via eval/exec
        if func_name in {"eval", "exec"}:
            self._add(
                rule="PS-SEC001",
                severity="critical",
                category="static_analysis_warning",
                title=f"Dynamic code execution via {func_name}()",
                description=(
                    f"Calling {func_name}() can execute arbitrary Python code if any "
                    "untrusted input reaches it. Prefer ast.literal_eval() or explicit parsing."
                ),
                lineno=node.lineno,
            )

        # PS-SEC002: Subprocess or os.system shell execution
        if func_name in {"os.system", "os.popen"}:
            self._add(
                rule="PS-SEC002",
                severity="high",
                category="static_analysis_warning",
                title=f"Shell command execution via {func_name}()",
                description=(
                    f"{func_name}() invokes the system shell directly, increasing command "
                    "injection risk. Use subprocess.run() with a list of arguments and shell=False."
                ),
                lineno=node.lineno,
            )
        elif func_name.startswith("subprocess.") or func_name in {
            "Popen",
            "run",
            "call",
            "check_call",
            "check_output",
        }:
            for kw in node.keywords:
                if (
                    kw.arg == "shell"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is True
                ):
                    self._add(
                        rule="PS-SEC002",
                        severity="critical",
                        category="static_analysis_warning",
                        title="Subprocess invoked with shell=True",
                        description=(
                            "Using shell=True passes the command through a shell interpreter, "
                            "creating command-injection risk. Pass an explicit argument list with shell=False."
                        ),
                        lineno=node.lineno,
                    )

        # PS-SEC003: Unsafe deserialization (pickle / yaml.load without SafeLoader)
        if func_name in {"pickle.load", "pickle.loads", "marshal.loads"}:
            self._add(
                rule="PS-SEC003",
                severity="high",
                category="static_analysis_warning",
                title=f"Unsafe deserialization via {func_name}()",
                description=(
                    f"{func_name}() can execute arbitrary code when loading untrusted data. "
                    "Prefer JSON or a schema-validated serialization format."
                ),
                lineno=node.lineno,
            )
        elif func_name == "yaml.load":
            has_safe_loader = any(
                kw.arg == "Loader"
                and self._resolve_call_name(kw.value).endswith("SafeLoader")
                for kw in node.keywords
            )
            if not has_safe_loader:
                self._add(
                    rule="PS-SEC003",
                    severity="high",
                    category="static_analysis_warning",
                    title="yaml.load() called without SafeLoader",
                    description=(
                        "yaml.load() without SafeLoader can construct arbitrary Python objects. "
                        "Use yaml.safe_load() instead."
                    ),
                    lineno=node.lineno,
                )

        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        # PS-SEC004: Potential hardcoded secret/credential (never logs actual value)
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            raw_val = node.value.value.strip()
            if len(raw_val) >= 8 and raw_val.lower() not in PLACEHOLDER_VALUES:
                for target in node.targets:
                    var_name = self._extract_target_name(target)
                    if var_name and SECRET_NAME_PATTERN.search(var_name):
                        self._add(
                            rule="PS-SEC004",
                            severity="high",
                            category="static_analysis_warning",
                            title=f"Potential hardcoded credential in '{var_name}'",
                            description=(
                                f"Variable '{var_name}' is assigned a non-empty string literal. "
                                "Store credentials in environment variables or a secure secret store. "
                                "(Literal value intentionally omitted from report.)"
                            ),
                            lineno=node.lineno,
                        )
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        # PS-REL001: Bare except clause
        if node.type is None:
            self._add(
                rule="PS-REL001",
                severity="medium",
                category="static_analysis_warning",
                title="Bare except clause catches system exits",
                description=(
                    "A bare 'except:' catches KeyboardInterrupt and SystemExit along with "
                    "application errors. Catch specific exception types instead."
                ),
                lineno=node.lineno,
            )
        # PS-HEU003: Silent exception swallowing
        elif (
            len(node.body) == 1
            and isinstance(node.body[0], ast.Pass)
            and self._resolve_call_name(node.type) in {"Exception", "BaseException"}
        ):
            self._add(
                rule="PS-HEU003",
                severity="medium",
                category="heuristic_risk_indicator",
                title="Broad exception silently ignored with pass",
                description=(
                    "Catching Exception and executing only 'pass' can hide runtime failures "
                    "and make reliability incidents difficult to diagnose."
                ),
                lineno=node.lineno,
            )
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._inspect_function(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._inspect_function(node)
        self.generic_visit(node)

    def _inspect_function(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        # PS-REL002: Mutable default arguments
        all_defaults = list(node.args.defaults) + [
            d for d in node.args.kw_defaults if d is not None
        ]
        for default_node in all_defaults:
            if isinstance(default_node, (ast.List, ast.Dict, ast.Set)):
                self._add(
                    rule="PS-REL002",
                    severity="medium",
                    category="static_analysis_warning",
                    title=f"Mutable default argument in '{node.name}()'",
                    description=(
                        f"Function '{node.name}' uses a mutable default literal (list/dict/set), "
                        "which is shared across calls and causes subtle state leaks. Use None instead."
                    ),
                    lineno=node.lineno,
                )
                break

        # PS-HEU001: Long function heuristic (> 80 lines)
        end_line = getattr(node, "end_lineno", node.lineno) or node.lineno
        length = end_line - node.lineno + 1
        if length > 80:
            self._add(
                rule="PS-HEU001",
                severity="low",
                category="heuristic_risk_indicator",
                title=f"Long function '{node.name}()' ({length} lines)",
                description=(
                    f"Function '{node.name}' spans {length} lines. Large functions are harder "
                    "to test and reason about during impact investigations."
                ),
                lineno=node.lineno,
            )

        # PS-HEU002: Deep control-flow nesting (>= 5 levels)
        depth = _max_nesting_depth(node)
        if depth >= 5:
            self._add(
                rule="PS-HEU002",
                severity="low",
                category="heuristic_risk_indicator",
                title=f"Deeply nested logic in '{node.name}()' (depth {depth})",
                description=(
                    f"Function '{node.name}' reaches nesting depth {depth}. Consider guard clauses "
                    "or extracting helper functions to lower cognitive and maintenance risk."
                ),
                lineno=node.lineno,
            )

    def visit_Assert(self, node: ast.Assert) -> None:
        # PS-HEU004: Assert in non-test code
        if not self.is_test:
            self._add(
                rule="PS-HEU004",
                severity="low",
                category="heuristic_risk_indicator",
                title="assert statement used in non-test module",
                description=(
                    "Python strips assert statements when run with -O optimization. "
                    "Use explicit conditional checks and raise ValueError/RuntimeError for runtime validation."
                ),
                lineno=node.lineno,
            )
        self.generic_visit(node)

    @staticmethod
    def _resolve_call_name(node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            parent = _ASTFindingVisitor._resolve_call_name(node.value)
            return f"{parent}.{node.attr}" if parent else node.attr
        return ""

    @staticmethod
    def _extract_target_name(node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            return node.attr
        return ""


class ProjectScanner:
    """Read-only static code scanner using Python's AST module."""

    def __init__(self, max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES) -> None:
        self.max_file_size_bytes = max_file_size_bytes

    def scan(self, project_path: str | Path) -> ScanResult:
        """Scan all eligible Python files in project_path without modifying or running them."""
        root = validate_project_path(str(project_path))
        py_files, skipped = iter_python_files(root, self.max_file_size_bytes)

        result = ScanResult(
            project_path=str(root),
            files_scanned=0,
            files_skipped=len(skipped),
            skipped_reasons=skipped,
            findings=[],
        )

        for file_path in py_files:
            rel_path = file_path.relative_to(root).as_posix()
            try:
                source = file_path.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                result.files_skipped += 1
                result.skipped_reasons.append(f"{rel_path} (read error: {exc})")
                continue

            result.files_scanned += 1
            try:
                tree = ast.parse(source, filename=rel_path)
            except SyntaxError as exc:
                lineno = exc.lineno or 1
                msg = exc.msg or "Invalid Python syntax"
                result.findings.append(
                    _make_finding(
                        rule="PS-SYN001",
                        severity="critical",
                        category="confirmed_syntax_error",
                        title="Confirmed Python syntax error",
                        description=(
                            f"AST parser failed at line {lineno}: {msg}. "
                            "This module cannot be imported or executed until fixed."
                        ),
                        rel_path=rel_path,
                        line_number=lineno,
                    )
                )
                continue

            visitor = _ASTFindingVisitor(rel_path)
            visitor.visit(tree)
            result.findings.extend(visitor.findings)

        return result
