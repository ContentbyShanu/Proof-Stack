"""NetworkX-based Python module dependency analyzer for ProofStack."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import networkx as nx

from app.engine.scanner import (
    DEFAULT_MAX_FILE_SIZE_BYTES,
    files_signature,
    iter_python_files,
    validate_project_path,
)
from app.memo import memoize

MAX_CYCLES_REPORTED = 50


@dataclass
class DependencyReport:
    """Structured architecture and dependency graph analysis result."""

    project_path: str
    graph: Any  # networkx.DiGraph
    module_to_file: dict[str, str] = field(default_factory=dict)
    file_to_module: dict[str, str] = field(default_factory=dict)
    total_modules: int = 0
    total_edges: int = 0
    relationships: list[tuple[str, str]] = field(default_factory=list)
    isolated_modules: list[str] = field(default_factory=list)
    circular_dependencies: list[list[str]] = field(default_factory=list)
    hot_modules: list[tuple[str, int]] = field(default_factory=list)
    external_imports: dict[str, list[str]] = field(default_factory=dict)
    parse_errors: list[str] = field(default_factory=list)


def path_to_module_name(rel_path: str) -> str:
    """Convert a relative POSIX Python path to a dotted module name."""
    pure = Path(rel_path)
    parts = list(pure.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) if parts else "__root__"


def _module_name_for(root: Path, rel_path: str) -> str:
    """Module name for a file, honouring the common ``src/`` layout.

    A ``src`` folder without ``__init__.py`` is not a package, so code imports
    ``pkg.mod`` rather than ``src.pkg.mod``.
    """
    parts = Path(rel_path).parts
    for index, part in enumerate(parts[:-1]):
        if part == "src" and not root.joinpath(*parts[: index + 1], "__init__.py").exists():
            return path_to_module_name(Path(*parts[index + 1 :]).as_posix())
    return path_to_module_name(rel_path)


def _resolve_relative_import(
    current_module: str,
    is_package_init: bool,
    level: int,
    target_module: str | None,
) -> str:
    """Resolve a relative Python import into a dotted module name."""
    if is_package_init:
        package_parts = current_module.split(".") if current_module != "__root__" else []
    else:
        package_parts = current_module.split(".")[:-1]

    up = max(0, level - 1)
    if up > len(package_parts):
        base_parts: list[str] = []
    elif up == 0:
        base_parts = package_parts
    else:
        base_parts = package_parts[:-up]

    if target_module:
        return ".".join(base_parts + target_module.split("."))
    return ".".join(base_parts)


def _match_internal_module(candidate: str, known_modules: set[str]) -> str | None:
    """Match an imported dotted name to the longest matching internal project module."""
    if not candidate:
        return None
    parts = candidate.split(".")
    for idx in range(len(parts), 0, -1):
        prefix = ".".join(parts[:idx])
        if prefix in known_modules:
            return prefix
    return None


def analyze_dependencies(
    project_path: str | Path,
    max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
) -> DependencyReport:
    """Build a directed NetworkX dependency graph from actual project imports.

    The report is reused until a Python file is added, removed or edited, so
    treat it as read-only.
    """
    root = validate_project_path(str(project_path))
    py_files, _ = iter_python_files(root, max_file_size_bytes)
    return _build_report(root, files_signature(py_files))


@memoize(maxsize=8)
def _build_report(
    root: Path, signature: tuple[tuple[str, int, int], ...]
) -> DependencyReport:
    py_files = [Path(item[0]) for item in signature]

    graph = nx.DiGraph()
    module_to_file: dict[str, str] = {}
    file_to_module: dict[str, str] = {}
    external_imports: dict[str, set[str]] = {}
    parse_errors: list[str] = []

    for file_path in py_files:
        rel_path = file_path.relative_to(root).as_posix()
        mod_name = _module_name_for(root, rel_path)
        if mod_name in module_to_file:  # same name under two source roots
            mod_name = path_to_module_name(rel_path)
        module_to_file[mod_name] = rel_path
        file_to_module[rel_path] = mod_name
        graph.add_node(mod_name, file_path=rel_path)
        external_imports[mod_name] = set()

    known_modules = set(module_to_file.keys())

    for file_path in py_files:
        rel_path = file_path.relative_to(root).as_posix()
        mod_name = file_to_module[rel_path]
        is_init = file_path.name == "__init__.py"

        try:
            source = file_path.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(source, filename=rel_path)
        except (OSError, SyntaxError) as exc:
            parse_errors.append(f"{rel_path}: {exc}")
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    matched = _match_internal_module(alias.name, known_modules)
                    if matched and matched != mod_name:
                        graph.add_edge(mod_name, matched)
                    elif not matched:
                        external_imports[mod_name].add(alias.name.split(".")[0])

            elif isinstance(node, ast.ImportFrom):
                if node.level and node.level > 0:
                    resolved_base = _resolve_relative_import(
                        mod_name, is_init, node.level, node.module
                    )
                else:
                    resolved_base = node.module or ""

                matched_base = _match_internal_module(resolved_base, known_modules)
                linked_any = False

                for alias in node.names:
                    if alias.name == "*":
                        continue
                    sub_candidate = (
                        f"{resolved_base}.{alias.name}"
                        if resolved_base
                        else alias.name
                    )
                    matched_sub = _match_internal_module(sub_candidate, known_modules)
                    if matched_sub and matched_sub != mod_name:
                        graph.add_edge(mod_name, matched_sub)
                        linked_any = True

                if not linked_any and matched_base and matched_base != mod_name:
                    graph.add_edge(mod_name, matched_base)
                elif not linked_any and not matched_base and resolved_base:
                    external_imports[mod_name].add(resolved_base.split(".")[0])

    relationships = sorted(graph.edges())
    isolated_modules = sorted(
        node
        for node in graph.nodes()
        if graph.in_degree(node) == 0 and graph.out_degree(node) == 0
    )

    cycles: list[list[str]] = []
    for cycle in nx.simple_cycles(graph):
        if len(cycle) >= 2:
            cycles.append(cycle)
            if len(cycles) >= MAX_CYCLES_REPORTED:
                break
    cycles.sort(key=lambda c: (len(c), c[0]))

    hot_modules = sorted(
        ((node, int(graph.in_degree(node))) for node in graph.nodes() if graph.in_degree(node) > 0),
        key=lambda item: (-item[1], item[0]),
    )

    return DependencyReport(
        project_path=str(root),
        graph=graph,
        module_to_file=module_to_file,
        file_to_module=file_to_module,
        total_modules=graph.number_of_nodes(),
        total_edges=graph.number_of_edges(),
        relationships=relationships,
        isolated_modules=isolated_modules,
        circular_dependencies=cycles,
        hot_modules=hot_modules,
        external_imports={k: sorted(v) for k, v in external_imports.items()},
        parse_errors=parse_errors,
    )
