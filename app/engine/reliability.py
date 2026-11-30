"""Deterministic reliability scoring engine for ProofStack."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SEVERITY_PENALTIES: dict[str, float] = {
    "critical": 18.0,
    "high": 10.0,
    "medium": 4.0,
    "low": 1.5,
}

CYCLE_PENALTY = 4.0
MAX_CYCLE_PENALTY = 16.0


@dataclass
class ReliabilityReport:
    """Transparent reliability score and breakdown."""

    score: float
    grade: str
    status_label: str
    total_findings: int
    severity_counts: dict[str, int] = field(default_factory=dict)
    breakdown: dict[str, float] = field(default_factory=dict)


def _score_to_grade(score: float) -> tuple[str, str]:
    if score >= 90.0:
        return "A", "Strong"
    if score >= 75.0:
        return "B", "Moderate"
    if score >= 60.0:
        return "C", "Needs Attention"
    if score >= 40.0:
        return "D", "Elevated Risk"
    return "F", "Critical Attention"


def calculate_reliability_score(
    findings: list[dict[str, Any]],
    circular_dependency_count: int = 0,
    project_count: int = 1,
) -> ReliabilityReport:
    """Calculate a transparent 0-100 reliability score from stored findings.

    Scoring formula:
    - Starts at 100.0.
    - Each finding subtracts a documented severity penalty:
        critical = 18.0, high = 10.0, medium = 4.0, low = 1.5
    - For multi-project portfolio aggregation, penalties are averaged per project
      so adding clean projects does not distort the scale, while keeping single-
      project calculations exact (divisor = max(1, project_count)).
    - Circular dependencies subtract 4.0 each, capped at 16.0.
    - Final score is clamped to [0.0, 100.0].
    """
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for item in findings:
        sev = str(item.get("severity", "low")).strip().lower()
        if sev in counts:
            counts[sev] += 1

    divisor = max(1, int(project_count))
    critical_pen = (counts["critical"] * SEVERITY_PENALTIES["critical"]) / divisor
    high_pen = (counts["high"] * SEVERITY_PENALTIES["high"]) / divisor
    medium_pen = (counts["medium"] * SEVERITY_PENALTIES["medium"]) / divisor
    low_pen = (counts["low"] * SEVERITY_PENALTIES["low"]) / divisor
    cycle_pen = min(
        MAX_CYCLE_PENALTY, max(0, int(circular_dependency_count)) * CYCLE_PENALTY
    )

    total_penalty = critical_pen + high_pen + medium_pen + low_pen + cycle_pen
    raw_score = max(0.0, min(100.0, 100.0 - total_penalty))
    score = round(raw_score, 1)
    grade, status_label = _score_to_grade(score)

    return ReliabilityReport(
        score=score,
        grade=grade,
        status_label=status_label,
        total_findings=sum(counts.values()),
        severity_counts=counts,
        breakdown={
            "base_score": 100.0,
            "critical_penalty": round(critical_pen, 2),
            "high_penalty": round(high_pen, 2),
            "medium_penalty": round(medium_pen, 2),
            "low_penalty": round(low_pen, 2),
            "circular_dependency_penalty": round(cycle_pen, 2),
        },
    )
