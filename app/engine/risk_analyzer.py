"""Consistent risk prioritization and classification engine for ProofStack."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SEVERITY_PRIORITY_WEIGHTS: dict[str, int] = {
    "critical": 100,
    "high": 70,
    "medium": 40,
    "low": 15,
}

CATEGORY_PRIORITY_MODIFIERS: dict[str, int] = {
    "confirmed_syntax_error": 15,
    "static_analysis_warning": 10,
    "heuristic_risk_indicator": 0,
}

CATEGORY_LABELS: dict[str, str] = {
    "confirmed_syntax_error": "Confirmed Syntax Error",
    "static_analysis_warning": "Static-Analysis Warning",
    "heuristic_risk_indicator": "Heuristic Risk Indicator",
}

RULE_GUIDANCE: dict[str, dict[str, str]] = {
    "PS-SYN001": {
        "why": "Modules with syntax errors fail immediately at import time and break dependent workflows.",
        "remediation": "Fix the syntax error and verify compilation with 'python -m py_compile'.",
    },
    "PS-SEC001": {
        "why": "Dynamic eval()/exec() execution allows arbitrary code execution if tainted inputs reach it.",
        "remediation": "Replace with ast.literal_eval(), explicit dispatch tables, or structured parsers.",
    },
    "PS-SEC002": {
        "why": "Invoking a system shell (shell=True or os.system) introduces command-injection risk.",
        "remediation": "Pass a list of arguments to subprocess.run(..., shell=False) with an explicit timeout.",
    },
    "PS-SEC003": {
        "why": "Unsafe deserialization can instantiate arbitrary objects or run attacker-controlled payloads.",
        "remediation": "Switch to JSON or yaml.safe_load() and validate deserialized schemas.",
    },
    "PS-SEC004": {
        "why": "Hardcoded credentials committed to source code leak easily via version control and logs.",
        "remediation": "Rotate the credential and load it from environment variables or a local secret manager.",
    },
    "PS-REL001": {
        "why": "Bare except clauses trap SystemExit and KeyboardInterrupt and obscure real failures.",
        "remediation": "Catch the narrowest relevant exception class and log or handle it explicitly.",
    },
    "PS-REL002": {
        "why": "Mutable default arguments retain state across function calls, causing hard-to-reproduce bugs.",
        "remediation": "Use None as the default value and initialize a fresh list/dict/set inside the function.",
    },
    "PS-HEU001": {
        "why": "Long functions concentrate too many responsibilities, increasing regression risk during edits.",
        "remediation": "Decompose into cohesive helper functions with clear single responsibilities.",
    },
    "PS-HEU002": {
        "why": "Deeply nested conditionals obscure edge cases and complicate branch testing.",
        "remediation": "Flatten logic with early returns (guard clauses) or extracted helper routines.",
    },
    "PS-HEU003": {
        "why": "Silently ignoring broad exceptions hides production errors and corrupts downstream state.",
        "remediation": "Handle specific expected exceptions or emit structured error telemetry.",
    },
    "PS-HEU004": {
        "why": "Runtime assert statements are removed when Python executes with -O, bypassing checks.",
        "remediation": "Use explicit 'if not condition: raise ValueError(...)' checks for runtime invariants.",
    },
}


@dataclass
class PrioritizedFinding:
    """A stored finding enriched with priority score, category label, and rationale."""

    id: int
    project_id: int
    project_name: str
    rule: str
    severity: str
    category: str
    category_label: str
    title: str
    description: str
    file_path: str
    line_number: int
    priority_score: int
    why_it_matters: str
    remediation: str


@dataclass
class RiskSummary:
    """Aggregated risk posture and prioritized findings list."""

    overall_risk: str  # Critical, High, Moderate, Low
    risk_rationale: str
    total_findings: int
    severity_counts: dict[str, int] = field(default_factory=dict)
    prioritized_findings: list[PrioritizedFinding] = field(default_factory=list)


def get_rule_guidance(rule: str) -> dict[str, str]:
    """Return human-readable 'why' and 'remediation' strings for a rule code."""
    return RULE_GUIDANCE.get(
        rule,
        {
            "why": "This static indicator highlights code that may reduce reliability or security posture.",
            "remediation": "Inspect the referenced file and line, and verify behavior with unit tests.",
        },
    )


def classify_overall_risk(severity_counts: dict[str, int]) -> tuple[str, str]:
    """Documented overall risk classification based on severity counts.

    Rules:
    - Critical: >= 1 critical finding OR >= 4 high findings.
    - High: 1-3 high findings OR >= 8 medium findings.
    - Moderate: 1-7 medium findings OR >= 5 low findings.
    - Low: 0 critical/high/medium and < 5 low findings.
    """
    crit = severity_counts.get("critical", 0)
    high = severity_counts.get("high", 0)
    med = severity_counts.get("medium", 0)
    low = severity_counts.get("low", 0)

    if crit >= 1 or high >= 4:
        return (
            "Critical",
            f"Triggered by {crit} critical and {high} high-severity finding(s). Immediate triage recommended.",
        )
    if high >= 1 or med >= 8:
        return (
            "High",
            f"Triggered by {high} high and {med} medium-severity finding(s). Schedule remediation before release.",
        )
    if med >= 1 or low >= 5:
        return (
            "Moderate",
            f"Triggered by {med} medium and {low} low-severity indicator(s). Address during routine maintenance.",
        )
    return (
        "Low",
        "No critical, high, or medium static findings detected. Static checks do not guarantee full security.",
    )


def analyze_risks(findings: list[dict[str, Any]]) -> RiskSummary:
    """Prioritize findings and compute an overall risk classification."""
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    prioritized: list[PrioritizedFinding] = []

    for item in findings:
        sev = str(item.get("severity", "low")).strip().lower()
        if sev not in counts:
            sev = "low"
        counts[sev] += 1

        category = str(item.get("category", "static_analysis_warning")).strip().lower()
        rule = str(item.get("rule", "PS-GEN"))
        guidance = get_rule_guidance(rule)

        score = SEVERITY_PRIORITY_WEIGHTS.get(sev, 15) + CATEGORY_PRIORITY_MODIFIERS.get(
            category, 0
        )

        prioritized.append(
            PrioritizedFinding(
                id=int(item.get("id", 0)),
                project_id=int(item.get("project_id", 0)),
                project_name=str(item.get("project_name", "")),
                rule=rule,
                severity=sev,
                category=category,
                category_label=CATEGORY_LABELS.get(category, "Static Indicator"),
                title=str(item.get("title", "")),
                description=str(item.get("description", "")),
                file_path=str(item.get("file_path", "")),
                line_number=int(item.get("line_number", 1)),
                priority_score=score,
                why_it_matters=guidance["why"],
                remediation=guidance["remediation"],
            )
        )

    prioritized.sort(
        key=lambda f: (-f.priority_score, f.file_path, f.line_number, f.rule)
    )
    overall_risk, rationale = classify_overall_risk(counts)

    return RiskSummary(
        overall_risk=overall_risk,
        risk_rationale=rationale,
        total_findings=len(prioritized),
        severity_counts=counts,
        prioritized_findings=prioritized,
    )
