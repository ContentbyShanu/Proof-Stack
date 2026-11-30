"""Reverse-dependency change impact analyzer for ProofStack."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import networkx as nx

from app.engine.dependency_analyzer import DependencyReport, path_to_module_name


@dataclass
class AffectedModule:
    """A module impacted by changing the target file."""

    module_name: str
    file_path: str
    hop_distance: int  # 1 = direct importer, >=2 = transitive dependent


@dataclass
class ImpactResult:
    """Transparent blast-radius calculation for a changed Python file."""

    target_module: str
    target_file: str
    total_modules: int
    total_affected: int
    direct_count: int
    transitive_count: int
    blast_ratio: float
    impact_level: str  # Low, Medium, High
    in_circular_dependency: bool
    affected_modules: list[AffectedModule] = field(default_factory=list)
    explanation: str = ""


def resolve_target_module(
    report: DependencyReport, user_input: str
) -> tuple[str, str]:
    """Resolve either a relative file path or dotted module name to (module, file_path)."""
    cleaned = user_input.strip().replace("\\", "/")
    if not cleaned:
        raise ValueError("Please select or enter a Python file to analyze.")

    # Direct file path match
    if cleaned in report.file_to_module:
        mod = report.file_to_module[cleaned]
        return mod, cleaned

    # Direct module name match
    if cleaned in report.module_to_file:
        return cleaned, report.module_to_file[cleaned]

    # Strip leading ./ or project root prefix if pasted as full path
    normalized = cleaned.lstrip("./")
    if normalized in report.file_to_module:
        mod = report.file_to_module[normalized]
        return mod, normalized

    try:
        rel = Path(cleaned).resolve().relative_to(Path(report.project_path).resolve()).as_posix()
        if rel in report.file_to_module:
            return report.file_to_module[rel], rel
    except (ValueError, OSError):
        pass

    # Try converting filename to module name
    derived = path_to_module_name(normalized)
    if derived in report.module_to_file:
        return derived, report.module_to_file[derived]

    raise ValueError(
        f"'{user_input}' was not found among the {report.total_modules} analyzed Python modules."
    )


def analyze_file_impact(
    report: DependencyReport, changed_file_or_module: str
) -> ImpactResult:
    """Compute reverse-dependency blast radius from the real NetworkX graph.

    Classification rules (transparent and deterministic):
    - Low: 0 affected modules, OR <= 2 affected modules AND < 15% of project modules.
    - High: >= 7 affected modules, OR > 35% of project modules,
            OR part of a circular dependency with >= 3 affected modules.
    - Medium: All intermediate cases.
    """
    target_module, target_file = resolve_target_module(report, changed_file_or_module)
    graph = report.graph

    # Edge A -> B means A imports B. Therefore ancestors(graph, B) are all modules
    # that directly or transitively depend on B.
    reverse_dependents = nx.ancestors(graph, target_module)

    # Shortest hop distance in reversed graph gives 1 for direct importers, 2+ for transitive
    reversed_graph = graph.reverse(copy=False)
    distances = nx.single_source_shortest_path_length(reversed_graph, target_module)

    affected: list[AffectedModule] = []
    for mod in reverse_dependents:
        hop = int(distances.get(mod, 1))
        affected.append(
            AffectedModule(
                module_name=mod,
                file_path=report.module_to_file.get(mod, mod),
                hop_distance=hop,
            )
        )
    affected.sort(key=lambda item: (item.hop_distance, item.module_name))

    total_modules = max(1, report.total_modules)
    total_affected = len(affected)
    direct_count = sum(1 for a in affected if a.hop_distance == 1)
    transitive_count = total_affected - direct_count
    other_modules = max(1, total_modules - 1)
    blast_ratio = round(total_affected / other_modules, 4) if total_modules > 1 else 0.0

    in_cycle = any(target_module in cycle for cycle in report.circular_dependencies)

    if total_affected == 0 or (total_affected <= 2 and blast_ratio < 0.15):
        level = "Low"
        reason = (
            f"Only {total_affected} module(s) ({blast_ratio * 100:.1f}% of peers) depend on "
            f"'{target_module}'."
        )
    elif (
        total_affected >= 7
        or blast_ratio > 0.35
        or (in_cycle and total_affected >= 3)
    ):
        level = "High"
        cycle_note = " It also participates in a circular dependency." if in_cycle else ""
        reason = (
            f"{total_affected} module(s) ({blast_ratio * 100:.1f}% of peers; "
            f"{direct_count} direct, {transitive_count} transitive) depend on "
            f"'{target_module}'.{cycle_note}"
        )
    else:
        level = "Medium"
        reason = (
            f"{total_affected} module(s) ({blast_ratio * 100:.1f}% of peers; "
            f"{direct_count} direct, {transitive_count} transitive) depend on "
            f"'{target_module}'."
        )

    return ImpactResult(
        target_module=target_module,
        target_file=target_file,
        total_modules=report.total_modules,
        total_affected=total_affected,
        direct_count=direct_count,
        transitive_count=transitive_count,
        blast_ratio=blast_ratio,
        impact_level=level,
        in_circular_dependency=in_cycle,
        affected_modules=affected,
        explanation=reason,
    )
