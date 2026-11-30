"""Chart-ready aggregations computed from real ProofStack data.

Nothing here invents numbers: every value comes from stored findings, scan and
test history, or read-only AST inspection of the selected project.
"""

from __future__ import annotations

import ast
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import networkx as nx

from app.engine.dependency_analyzer import DependencyReport
from app.engine.reliability import SEVERITY_PENALTIES
from app.engine.scanner import (
    files_signature,
    iter_python_files,
    validate_project_path,
)
from app.memo import memoize

SEVERITIES = ("critical", "high", "medium", "low")
DOMAINS = ("Security", "Reliability", "Maintainability")
_MAINTAINABILITY_RULES = {"PS-HEU001", "PS-HEU002"}
RULE_NAMES = {
    "PS-SEC001": "Dynamic code execution",
    "PS-SEC002": "Shell command execution",
    "PS-SEC003": "Unsafe deserialization",
    "PS-SEC004": "Hardcoded credential",
    "PS-REL001": "Bare except clause",
    "PS-REL002": "Mutable default argument",
    "PS-HEU001": "Long function",
    "PS-HEU002": "Deeply nested logic",
    "PS-HEU003": "Silenced broad exception",
    "PS-HEU004": "assert outside tests",
    "PS-SYN001": "Syntax error",
}


def rule_domain(rule: str) -> str:
    """Group a rule code into a quality domain."""
    if rule.startswith("PS-SEC"):
        return "Security"
    if rule in _MAINTAINABILITY_RULES:
        return "Maintainability"
    return "Reliability"


def rule_label(rule: str) -> str:
    """'PS-HEU001  Long function' (one label per rule, not per finding)."""
    return f"{rule}  {RULE_NAMES[rule]}" if rule in RULE_NAMES else rule


def severity_counts(findings: list[dict[str, Any]]) -> dict[str, int]:
    counts = dict.fromkeys(SEVERITIES, 0)
    for item in findings:
        sev = str(item.get("severity", "")).lower()
        if sev in counts:
            counts[sev] += 1
    return counts


def score_from_counts(counts: dict[str, int], project_count: int = 1) -> float:
    penalty = sum(counts.get(s, 0) * SEVERITY_PENALTIES[s] for s in SEVERITIES)
    return round(max(0.0, min(100.0, 100.0 - penalty / max(1, project_count))), 1)


def domain_scores(
    findings: list[dict[str, Any]], project_count: int = 1
) -> list[tuple[str, float, int]]:
    """(domain, 0-100 score, finding count) using the documented penalties."""
    grouped: dict[str, list[dict[str, Any]]] = {d: [] for d in DOMAINS}
    for item in findings:
        grouped[rule_domain(str(item.get("rule", "")))].append(item)
    return [
        (d, score_from_counts(severity_counts(grouped[d]), project_count), len(grouped[d]))
        for d in DOMAINS
    ]


def parse_day(timestamp: str) -> date | None:
    try:
        return datetime.strptime(timestamp[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def short_time(timestamp: str) -> str:
    """'2026-11-29 07:23:01 UTC' -> '29 Nov 07:23'."""
    try:
        return datetime.strptime(timestamp[:16], "%Y-%m-%d %H:%M").strftime("%d %b %H:%M")
    except (TypeError, ValueError):
        return str(timestamp)


def portfolio_timeline(
    history: list[dict[str, Any]], limit: int = 20
) -> list[dict[str, Any]]:
    """Portfolio totals after each scan (latest snapshot of every project)."""
    latest: dict[int, dict[str, Any]] = {}
    points: list[dict[str, Any]] = []
    for row in history:
        latest[row["project_id"]] = row
        counts = {s: sum(r[s] for r in latest.values()) for s in SEVERITIES}
        points.append(
            {
                "label": short_time(row["scanned_at"]),
                **counts,
                "total": sum(counts.values()),
                "critical_high": counts["critical"] + counts["high"],
                "score": score_from_counts(counts, len(latest)),
            }
        )
    return points[-limit:]


def risky_files(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Files ordered by the total severity penalty of their findings."""
    files: dict[tuple[str, str], dict[str, Any]] = {}
    for item in findings:
        key = (str(item.get("project_name", "")), str(item.get("file_path", "")))
        entry = files.setdefault(
            key,
            {"project": key[0], "file": key[1], "total": 0, "weight": 0.0,
             **dict.fromkeys(SEVERITIES, 0)},
        )
        sev = str(item.get("severity", "low")).lower()
        if sev in SEVERITY_PENALTIES:
            entry[sev] += 1
            entry["weight"] += SEVERITY_PENALTIES[sev]
        entry["total"] += 1
    return sorted(files.values(), key=lambda e: (-e["weight"], -e["total"], e["file"]))


def worst_severity(entry: dict[str, Any] | None) -> str | None:
    if not entry:
        return None
    return next((s for s in SEVERITIES if entry.get(s)), None)


def top_rules(findings: list[dict[str, Any]], limit: int = 6) -> list[tuple[str, int]]:
    counter = Counter(rule_label(str(f["rule"])) for f in findings)
    return counter.most_common(limit)


# ----------------------------------------------------------------------
# Project inventory and tests
# ----------------------------------------------------------------------
@dataclass
class FileInfo:
    path: str
    lines: int
    is_test: bool
    test_count: int


def is_test_path(rel_path: str) -> bool:
    path = Path(rel_path)
    return (
        path.name.startswith("test_")
        or path.name.endswith("_test.py")
        or path.name == "conftest.py"
        or any(part in ("tests", "test") for part in path.parts[:-1])
    )


def project_inventory(project_path: str) -> list[FileInfo]:
    """Line counts and pytest-style test function counts (read-only)."""
    root = validate_project_path(project_path)
    files, _ = iter_python_files(root)
    return list(_inventory(root, files_signature(files)))


@memoize(maxsize=8)
def _inventory(
    root: Path, signature: tuple[tuple[str, int, int], ...]
) -> tuple[FileInfo, ...]:
    result: list[FileInfo] = []
    for file_path in (Path(item[0]) for item in signature):
        rel = file_path.relative_to(root).as_posix()
        try:
            source = file_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        is_test = is_test_path(rel)
        tests = 0
        name = file_path.name
        if name.startswith("test_") or name.endswith("_test.py"):
            try:
                tree = ast.parse(source)
                tests = sum(
                    isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and n.name.startswith("test")
                    for n in ast.walk(tree)
                )
            except (SyntaxError, ValueError):
                tests = 0
        result.append(FileInfo(rel, len(source.splitlines()), is_test, tests))
    return tuple(result)


def static_test_reach(report: DependencyReport) -> dict[str, str]:
    """For each source module: 'direct', 'indirect' or 'none'.

    Based only on imports starting at test files. It is not line coverage.
    """
    graph = report.graph
    tests = {m for m, f in report.module_to_file.items() if is_test_path(f)}
    direct: set[str] = set()
    reached: set[str] = set()
    for module in tests:
        direct.update(graph.successors(module))
        reached.update(nx.descendants(graph, module))
    result: dict[str, str] = {}
    for module, file_path in report.module_to_file.items():
        if module in tests or file_path.endswith("__init__.py"):
            continue
        if module in direct:
            result[module] = "direct"
        elif module in reached:
            result[module] = "indirect"
        else:
            result[module] = "none"
    return result


# ----------------------------------------------------------------------
# Dependency graph views
# ----------------------------------------------------------------------
def package_of(module: str, file_path: str = "") -> str:
    parts = module.split(".")
    if file_path.endswith("__init__.py"):
        return module
    return ".".join(parts[:-1]) if len(parts) > 1 else "(root)"


def graph_view(
    report: DependencyReport,
    hide_tests: bool = False,
    focus: str | None = None,
    limit: int = 80,
) -> tuple[list[str], list[tuple[str, str]], int]:
    """Nodes and edges worth drawing, plus how many modules were left out.

    Empty package markers are hidden; large projects keep the most connected
    modules (and always the focused module with its neighbours).
    """
    graph = report.graph
    nodes = []
    for module in graph.nodes():
        file_path = report.module_to_file.get(module, "")
        if hide_tests and is_test_path(file_path):
            continue
        if file_path.endswith("__init__.py") and graph.degree(module) == 0:
            continue
        nodes.append(module)
    ranked = sorted(nodes, key=lambda m: (-graph.degree(m), m))
    if focus in ranked:
        near = [focus, *graph.predecessors(focus), *graph.successors(focus)]
        near = [m for m in near if m in set(ranked)]
        ranked = list(dict.fromkeys(near + ranked))
    chosen = ranked[:limit]
    keep = set(chosen)
    edges = [(a, b) for a, b in report.relationships if a in keep and b in keep]
    return sorted(chosen), edges, len(nodes) - len(chosen)


def layer_columns(
    nodes: list[str], edges: list[tuple[str, str]], max_columns: int = 5,
    max_rows: int = 18,
) -> list[list[str]]:
    """Order modules left (entry points) to right (foundations)."""
    graph = nx.DiGraph()
    graph.add_nodes_from(nodes)
    graph.add_edges_from(edges)
    connected = [n for n in nodes if graph.degree(n)]
    sub = graph.subgraph(connected)
    if not connected:
        return [sorted(nodes)[:max_rows]]
    condensed = nx.condensation(sub)
    layer: dict[int, int] = {}
    for depth, generation in enumerate(nx.topological_generations(condensed)):
        for item in generation:
            layer[item] = depth
    deepest = max(layer.values(), default=0)
    columns: list[list[str]] = [[] for _ in range(min(max_columns, deepest + 1))]
    for item, depth in layer.items():
        if deepest + 1 > max_columns:
            depth = round(depth * (max_columns - 1) / deepest)
        columns[depth].extend(sorted(condensed.nodes[item]["members"]))
    # Barycentre ordering reduces edge crossings.
    position: dict[str, float] = {}
    for index, column in enumerate(columns):
        def centre(node):
            parents = [position[p] for p in graph.predecessors(node) if p in position]
            return (sum(parents) / len(parents) if parents else 0.5, node)

        column.sort(key=centre if index else lambda n: (-graph.out_degree(n), n))
        for row, node in enumerate(column):
            position[node] = (row + 0.5) / len(column)
        if len(column) > max_rows:
            column.sort(key=lambda n: -graph.degree(n))
            del column[max_rows:]
    return columns


def impact_ranking(
    report: DependencyReport, findings: list[dict[str, Any]], limit: int = 12
) -> list[dict[str, Any]]:
    """Modules that are riskiest to change."""
    per_file = Counter(str(f.get("file_path", "")) for f in findings)
    rows = []
    for module, file_path in report.module_to_file.items():
        if module not in report.graph:
            continue
        direct = report.graph.in_degree(module)
        total = len(nx.ancestors(report.graph, module))
        count = per_file.get(file_path, 0)
        if not (direct or total or count):
            continue
        rows.append(
            {"module": module, "file": file_path, "direct": int(direct),
             "affected": total, "findings": count}
        )
    rows.sort(key=lambda r: (-r["affected"], -r["findings"], -r["direct"], r["file"]))
    return rows[:limit]


def activity_feed(
    history: list[dict[str, Any]],
    runs: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    limit: int = 8,
) -> list[dict[str, str]]:
    """Newest scans, test runs and evidence notes."""
    items: list[dict[str, str]] = []
    for row in history:
        total = sum(row[s] for s in SEVERITIES)
        items.append(
            {"kind": "scan", "time": row["scanned_at"],
             "title": f"Scan • {row['project_name']}",
             "detail": f"{total} finding(s), score {row['score']}"}
        )
    for row in runs:
        items.append(
            {"kind": "passed" if row["status"] == "passed" else "failed",
             "time": row["run_at"], "title": f"Tests {row['status']} • {row['project_name']}",
             "detail": f"{row['passed']} passed, {row['failed'] + row['errors']} failed"}
        )
    for row in evidence:
        items.append(
            {"kind": "evidence", "time": row["created_at"],
             "title": row["title"], "detail": f"{row['type']} • {row['project_name']}"}
        )
    items.sort(key=lambda i: i["time"], reverse=True)
    return items[:limit]


def activity_by_day(timestamps: list[str]) -> dict[date, int]:
    counts: dict[date, int] = defaultdict(int)
    for stamp in timestamps:
        day = parse_day(stamp)
        if day:
            counts[day] += 1
    return dict(counts)


def latest_runs_by_project(runs: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    return {r["project_id"]: r for r in runs}


def pass_rate(run: dict[str, Any] | None) -> float | None:
    """Percentage of executed (non-skipped) tests that passed."""
    if not run:
        return None
    executed = run["passed"] + run["failed"] + run["errors"]
    if executed:
        return round(100.0 * run["passed"] / executed, 1)
    return 0.0 if run["status"] in ("error", "timeout", "failed") else None
