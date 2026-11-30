"""Screen A: Dashboard — health pulse, trends and top risks (real SQLite data)."""

from __future__ import annotations

import flet as ft

from app.charts import donut, gauge_ring, stacked_area
from app.components import ui
from app.engine import analytics
from app.engine.reliability import calculate_reliability_score
from app.navigation import AppState
from app.screens.common import no_project, scan_projects
from app.theme import score_color, severity_color

ACTIVITY_ICONS = {
    "scan": (ft.Icons.SEARCH_ROUNDED, "accent"),
    "passed": (ft.Icons.CHECK_CIRCLE_ROUNDED, "success"),
    "failed": (ft.Icons.ERROR_OUTLINE_ROUNDED, "critical"),
    "evidence": (ft.Icons.DESCRIPTION_ROUNDED, "info"),
}


def build_dashboard_screen(state: AppState) -> ft.Control:
    """Portfolio overview backed exclusively by stored records."""
    p = state.palette
    projects = state.db.list_projects()
    if not projects:
        return no_project(
            state,
            ft.Icons.DASHBOARD_ROUNDED,
            "Add a Python project and run a scan to fill this dashboard with live graphs.",
        )

    findings = state.db.list_findings()
    history = state.db.list_scan_history()
    runs = state.db.list_test_runs()
    evidence = state.db.list_evidence()
    counts = analytics.severity_counts(findings)
    scanned = [pr for pr in projects if pr["last_scan_at"]]
    report = calculate_reliability_score(findings, project_count=max(1, len(scanned)))
    timeline = analytics.portfolio_timeline(history)
    latest_runs = analytics.latest_runs_by_project(runs)
    rates = [r for r in (analytics.pass_rate(x) for x in latest_runs.values()) if r is not None]
    test_rate = round(sum(rates) / len(rates), 1) if rates else None
    critical_high = counts["critical"] + counts["high"]

    # ---------------- health pulse banner ----------------
    if not scanned:
        status, status_color = "Not scanned", p.text_secondary
        summary = "No scan results yet. Run a scan to compute the health of your projects."
    else:
        status, status_color = report.status_label, score_color(report.score, p)
        summary = (
            f"{len(findings)} open finding(s) across {len(scanned)} scanned project(s) — "
            f"{counts['critical']} critical, {counts['high']} high, "
            f"{counts['medium']} medium, {counts['low']} low."
        )
    banner = ft.Container(
        padding=ft.padding.all(22),
        border_radius=16,
        border=ft.border.all(1, ui.tint(status_color, p, 0.5)),
        gradient=ft.LinearGradient(
            begin=ft.alignment.center_left,
            end=ft.alignment.center_right,
            colors=[p.bg_card, ui.tint(status_color, p, 0.12)],
        ),
        content=ft.Row(
            spacing=20,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Column(
                    expand=True,
                    spacing=10,
                    controls=[
                        ft.Row(
                            spacing=8,
                            controls=[
                                ui.pill(status, status_color, p),
                                ui.text(
                                    f"{len(projects)} project(s) registered", p, 11, muted=True
                                ),
                            ],
                        ),
                        ui.text("System Health Pulse", p, 24, bold=True),
                        ui.text(summary, p, 13, muted=True),
                        ft.Row(
                            spacing=10,
                            wrap=True,
                            controls=[
                                ui.primary_button(
                                    "Scan all projects",
                                    p,
                                    lambda _e: scan_projects(state, projects),
                                    ft.Icons.PLAY_ARROW_ROUNDED,
                                ),
                                ui.ghost_button(
                                    "Open Risk Center",
                                    p,
                                    lambda _e: state.on_navigate("risk_center"),
                                    ft.Icons.SHIELD_ROUNDED,
                                ),
                                ui.ghost_button(
                                    "Dependency graph",
                                    p,
                                    lambda _e: state.on_navigate("architecture"),
                                    ft.Icons.HUB_ROUNDED,
                                ),
                            ],
                        ),
                    ],
                ),
                ui.chart(
                    gauge_ring(
                        report.score if scanned else None,
                        status_color,
                        p,
                        f"GRADE {report.grade}" if scanned else "NO DATA",
                        170,
                    ),
                    width=170,
                    height=170,
                ),
            ],
        ),
    )

    # ---------------- KPI cards ----------------
    kpis = ui.row(
        ui.kpi(
            p, "Reliability score", f"{report.score}" if scanned else "—",
            "Average penalty per scanned project",
            score_color(report.score, p), ft.Icons.SPEED_ROUNDED,
            [t["score"] for t in timeline],
        ),
        ui.kpi(
            p, "Open findings", str(len(findings)), "From the latest scan of each project",
            p.info, ft.Icons.BUG_REPORT_ROUNDED, [t["total"] for t in timeline],
        ),
        ui.kpi(
            p, "Critical + High", str(critical_high), "Fix these first",
            p.critical if critical_high else p.success, ft.Icons.WARNING_AMBER_ROUNDED,
            [t["critical_high"] for t in timeline],
        ),
        ui.kpi(
            p, "Test pass rate", "—" if test_rate is None else f"{test_rate}%",
            "Latest run per project" if rates else "Run tests on the Testing screen",
            p.success if (test_rate or 0) >= 90 else p.high, ft.Icons.SCIENCE_ROUNDED,
            [analytics.pass_rate(r) or 0.0 for r in runs[-12:]],
        ),
        spacing=14,
    )

    # ---------------- trend + severity donut ----------------
    series = [
        (s.capitalize(), [float(t[s]) for t in timeline], severity_color(s, p))
        for s in ("low", "medium", "high", "critical")
    ]
    if timeline:
        trend_body: ft.Control = ft.Column(
            spacing=10,
            controls=[
                ui.chart(stacked_area([t["label"] for t in timeline], series, p, 660, 250)),
                ui.legend([(n, c) for n, _, c in reversed(series)], p),
                ui.note(
                    "Each point is one scan (UTC). Scan again after code changes to see the trend.",
                    p,
                ),
            ],
        )
    else:
        trend_body = ui.text("Run a scan to start the trend.", p, muted=True)

    severity_items = [
        (s.capitalize(), counts[s], severity_color(s, p)) for s in ui.SEVERITIES
    ]
    donut_card = ui.card(
        p,
        ft.Column(
            spacing=14,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ui.chart(
                    donut(severity_items, p, str(len(findings)), "findings", 180),
                    width=180,
                    height=180,
                ),
                ui.value_legend([(n, c, str(v)) for n, v, c in severity_items], p),
            ],
        ),
        "Severity mix",
        "All stored findings",
        expand=1,
    )
    trend_row = ui.row(
        ui.card(p, trend_body, "Findings trend", "Stacked by severity", expand=2),
        donut_card,
    )

    # ---------------- domain health ----------------
    domain_cards: list[ft.Control] = []
    icons = {
        "Security": ft.Icons.SHIELD_ROUNDED,
        "Reliability": ft.Icons.BOLT_ROUNDED,
        "Maintainability": ft.Icons.TUNE_ROUNDED,
    }
    domains: list[tuple[str, float | None, str]] = [
        (name, score if scanned else None, f"{count} finding(s)")
        for name, score, count in analytics.domain_scores(findings, max(1, len(scanned)))
    ]
    domains.append(
        ("Testing", test_rate, "Pass rate of latest runs" if rates else "Not run yet")
    )
    for name, score, caption in domains:
        color = p.text_secondary if score is None else score_color(score, p)
        domain_cards.append(
            ft.Container(
                expand=1,
                padding=ft.padding.all(16),
                border_radius=14,
                bgcolor=p.bg_card,
                border=ft.border.all(1, p.border),
                content=ft.Column(
                    spacing=9,
                    controls=[
                        ft.Row(
                            spacing=10,
                            controls=[
                                ui.icon_tile(
                                    icons.get(name, ft.Icons.SCIENCE_ROUNDED), color, p, 30
                                ),
                                ui.line_text(name, p, bold=True, expand=True),
                                ui.text(
                                    "—" if score is None else f"{score:g}",
                                    p, 18, bold=True, color=color,
                                ),
                            ],
                        ),
                        ui.meter((score or 0) / 100, color, p),
                        ui.line_text(caption, p, size=11, muted=True),
                    ],
                ),
            )
        )

    # ---------------- bottom row ----------------
    files = analytics.risky_files(findings)[:5]
    file_rows: list[ft.Control] = [
        ui.list_row(
            p,
            ft.Column(
                spacing=6,
                controls=[
                    ft.Row(
                        spacing=8,
                        controls=[
                            ui.line_text(item["file"], p, bold=True, expand=True),
                            ui.text(str(item["total"]), p, bold=True),
                        ],
                    ),
                    ui.severity_bar(item, p, 6),
                    ui.line_text(item["project"], p, size=10, muted=True),
                ],
            ),
        )
        for item in files
    ] or [ui.text("No risky files found.", p, muted=True)]

    feed: list[ft.Control] = []
    for item in analytics.activity_feed(history, runs, evidence, 6):
        icon, color_name = ACTIVITY_ICONS[item["kind"]]
        feed.append(
            ft.Row(
                spacing=10,
                controls=[
                    ui.icon_tile(icon, getattr(p, color_name), p, 30),
                    ft.Column(
                        spacing=1,
                        expand=True,
                        controls=[
                            ui.line_text(item["title"], p, bold=True),
                            ui.line_text(item["detail"], p, size=11, muted=True),
                            ui.text(analytics.short_time(item["time"]), p, 10, muted=True),
                        ],
                    ),
                ],
            )
        )

    bottom = ui.row(
        ui.card(
            p,
            ui.bar_list(
                analytics.top_rules(findings), p, p.accent, "No findings yet.",
                lambda _label: state.on_navigate("risk_center"),
            ),
            "Top rules",
            "Most frequent finding types",
            expand=1,
        ),
        ui.card(
            p, ft.Column(spacing=8, controls=file_rows), "Riskiest files",
            "Weighted by severity", expand=1,
        ),
        ui.card(
            p,
            ft.Column(
                spacing=12,
                controls=feed or [ui.text("No activity yet.", p, muted=True)],
            ),
            "Recent activity",
            "Scans, test runs and evidence",
            expand=1,
        ),
    )

    return ui.page_column(
        [banner, kpis, trend_row, ui.row(*domain_cards, spacing=14), bottom]
    )
