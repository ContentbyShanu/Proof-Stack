"""Screen D: Testing — confirmed pytest runs, history and static test reach."""

from __future__ import annotations

from datetime import datetime, timezone

import flet as ft

from app.charts import calendar_heatmap, donut, line_trend, run_history, sunburst
from app.components import ui
from app.engine import analytics
from app.engine.test_analyzer import (
    DEFAULT_TEST_TIMEOUT_SECONDS,
    discover_tests,
    run_pytest,
)
from app.navigation import AppState
from app.screens.common import load_report, no_project
from app.theme import show_snackbar

ALL = "__ALL__"


def build_testing_screen(state: AppState) -> ft.Control:
    """Test inventory, run history and a confirmed pytest runner."""
    p = state.palette
    project = state.get_selected_project()
    if not project:
        return no_project(state, ft.Icons.SCIENCE_ROUNDED, "Add a project to run its tests.")
    report, error = load_report(state, project, ft.Icons.SCIENCE_ROUNDED)
    if report is None:
        return error

    inventory = analytics.project_inventory(project["path"])
    test_files = discover_tests(project["path"])
    functions = {i.path: i.test_count for i in inventory}
    runs = state.db.list_test_runs(project["id"])
    last = runs[-1] if runs else None
    rate = analytics.pass_rate(last)
    average = round(sum(r["duration"] for r in runs) / len(runs), 2) if runs else None

    status_colors = {
        "passed": p.success, "failed": p.critical, "error": p.critical,
        "timeout": p.high, "no_tests": p.medium,
    }

    kpis = ui.row(
        ui.kpi(p, "Test files", str(len(test_files)),
               f"{sum(functions.values())} test functions found",
               p.accent, ft.Icons.CHECKLIST_ROUNDED),
        ui.kpi(p, "Last run", last["status"].replace("_", " ").title() if last else "Not run",
               analytics.short_time(last["run_at"]) if last else "Click Run tests",
               status_colors.get(last["status"], p.accent) if last else p.text_secondary,
               ft.Icons.PLAY_ARROW_ROUNDED),
        ui.kpi(p, "Pass rate", "—" if rate is None else f"{rate}%", "Of the last run",
               p.success if (rate or 0) >= 90 else p.high, ft.Icons.CHECK_CIRCLE_ROUNDED,
               [analytics.pass_rate(r) or 0.0 for r in runs[-12:]]),
        ui.kpi(p, "Avg duration", "—" if average is None else f"{average}s",
               f"{len(runs)} stored run(s)", p.low, ft.Icons.TIMER_ROUNDED,
               [r["duration"] for r in runs[-12:]]),
        spacing=14,
    )

    # ---------------- runner ----------------
    target = ui.dropdown(
        p, "Test target",
        [(ALL, f"All tests ({len(test_files)} files)")] + [(f, f) for f in test_files],
        ALL, 360,
    )
    timeout_field = ui.field(
        p, "Timeout (sec)",
        value=state.db.get_setting("test_timeout", str(DEFAULT_TEST_TIMEOUT_SECONDS)),
        width=140,
    )
    progress = ft.ProgressBar(visible=False, color=p.accent, bgcolor=p.border)
    running_note = ui.note("", p)

    def _execute(target_file: str | None, timeout_sec: int) -> None:
        progress.visible = True
        running_note.value = f"Running pytest on '{project['name']}'..."
        state.page.update()
        try:
            result = run_pytest(
                project["path"], target_file=target_file, timeout_seconds=timeout_sec
            )
            state.db.add_test_run(
                project["id"], target_file or "all tests", result.status,
                result.passed_count, result.failed_count, result.skipped_count,
                result.error_count, result.duration_seconds,
            )
            state.ui[f"test_output:{project['id']}"] = result
            show_snackbar(state.page, result.message, p, is_error=result.status != "passed")
            state.on_refresh()
        except Exception as exc:
            progress.visible = False
            running_note.value = ""
            show_snackbar(state.page, f"Test execution error: {exc}", p, is_error=True)
            state.page.update()

    def _on_run(_e: ft.ControlEvent) -> None:
        try:
            timeout_sec = int((timeout_field.value or "").strip())
        except ValueError:
            show_snackbar(state.page, "Timeout must be a whole number of seconds.", p,
                          is_error=True)
            return
        chosen = None if target.value in (None, ALL) else target.value

        def _confirm(_ev: ft.ControlEvent) -> None:
            state.page.close(dialog)
            _execute(chosen, timeout_sec)

        dialog = ft.AlertDialog(
            modal=True,
            bgcolor=p.bg_card,
            title=ui.text("Confirm test execution", p, 18, bold=True),
            content=ui.text(
                f"ProofStack will run pytest on '{project['name']}' "
                f"({chosen or 'all tests'}) with a {timeout_sec}s timeout.\n\n"
                "Running tests executes the project's Python code. "
                "Continue only if you trust this repository.",
                p, 13, muted=True,
            ),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _ev: state.page.close(dialog)),
                ui.primary_button("Confirm & run", p, _confirm),
            ],
        )
        state.page.open(dialog)

    runner = ui.card(
        p,
        ft.Column(
            spacing=10,
            controls=[
                ft.Row(
                    spacing=12,
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        target, timeout_field,
                        ui.primary_button("Run tests", p, _on_run, ft.Icons.PLAY_ARROW_ROUNDED),
                    ],
                ),
                running_note,
                progress,
            ],
        ),
        "Run tests",
        "Tests never start on their own; every run needs your confirmation.",
    )

    # ---------------- last run + history ----------------
    segments = [
        ("Passed", last["passed"] if last else 0, p.success),
        ("Failed", last["failed"] if last else 0, p.critical),
        ("Errors", last["errors"] if last else 0, p.high),
        ("Skipped", last["skipped"] if last else 0, p.medium),
    ]
    last_card = ui.card(
        p,
        ft.Column(
            spacing=14,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ui.chart(
                    donut(segments, p, "—" if rate is None else f"{rate:g}%",
                          "pass rate" if last else "no runs yet", 180),
                    width=180, height=180,
                ),
                ui.value_legend([(n, c, str(v)) for n, v, c in segments], p),
            ],
        ),
        "Last run",
        expand=1,
    )
    if runs:
        history_body: ft.Control = ft.Column(
            spacing=10,
            controls=[
                ui.chart(run_history(runs[-16:], p, 660, 250)),
                ui.legend([("Passed", p.success), ("Failed / errors", p.critical),
                           ("Skipped", p.medium)], p),
            ],
        )
    else:
        history_body = ui.text("Run history appears after your first test run.", p, muted=True)
    first_row = ui.row(
        last_card, ui.card(p, history_body, "Run history", "Last 16 runs", expand=2)
    )

    # ---------------- static test reach ----------------
    reach = analytics.static_test_reach(report)
    reach_colors = {"direct": p.success, "indirect": p.low, "none": p.critical}
    groups: dict[str, list[tuple[str, float, str]]] = {}
    lines = {i.path: max(1, i.lines) for i in inventory}
    for module, status in sorted(reach.items()):
        file_path = report.module_to_file[module]
        groups.setdefault(analytics.package_of(module, file_path), []).append(
            (module, float(lines.get(file_path, 1)), reach_colors[status])
        )
    ordered = sorted(groups.items(), key=lambda g: -sum(m[1] for m in g[1]))
    totals = {k: sum(v == k for v in reach.values()) for k in reach_colors}
    reached = totals["direct"] + totals["indirect"]
    percent = round(100 * reached / len(reach)) if reach else 0
    reach_card = ui.card(
        p,
        ft.Column(
            spacing=14,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ui.chart(
                    sunburst(ordered, p, f"{percent}%" if reach else "—",
                             "modules reached", 320),
                    width=320, height=320,
                ),
                ui.value_legend(
                    [
                        ("Imported directly by a test", p.success, str(totals["direct"])),
                        ("Reached indirectly", p.low, str(totals["indirect"])),
                        ("Not reached by any test", p.critical, str(totals["none"])),
                    ],
                    p,
                ),
                ui.note(
                    "Inner ring: packages. Outer ring: modules (size = lines). "
                    "Based on imports — this is not line coverage.", p,
                ),
            ],
        ),
        "Static test reach",
        expand=1,
    )
    untested = sorted(
        (m for m, s in reach.items() if s == "none"),
        key=lambda m: (-report.graph.in_degree(m), -lines.get(report.module_to_file[m], 0)),
    )
    need_rows: list[ft.Control] = [
        ui.list_row(
            p,
            ft.Row(
                spacing=10,
                controls=[
                    ft.Column(
                        spacing=1,
                        expand=True,
                        controls=[
                            ui.line_text(m, p, bold=True),
                            ui.line_text(report.module_to_file[m], p, size=10, muted=True),
                        ],
                    ),
                    ui.pill(f"{report.graph.in_degree(m)} importers", p.high, p),
                    ui.text(f"{lines.get(report.module_to_file[m], 0)} lines", p, 11, muted=True),
                ],
            ),
        )
        for m in untested[:8]
    ] or [ui.text("Every source module is reached by at least one test import."
                  if reach else "No source modules found.", p, muted=True)]
    file_rows: list[ft.Control] = [
        ft.Row(
            spacing=10,
            controls=[
                ft.Icon(ft.Icons.CHECKLIST_ROUNDED, size=15, color=p.accent),
                ui.line_text(f, p, expand=True),
                ui.text(f"{functions.get(f, 0)} tests", p, 11, muted=True),
            ],
        )
        for f in test_files[:20]
    ] or [ui.text("No test_*.py or *_test.py files found.", p, muted=True)]
    second_row = ui.row(
        reach_card,
        ft.Column(
            expand=1,
            spacing=16,
            controls=[
                ui.card(p, ft.Column(spacing=8, controls=need_rows), "Needs tests first",
                        "Unreached modules, most imported first"),
                ui.card(p, ft.Column(spacing=8, controls=file_rows), "Test files",
                        f"{len(test_files)} discovered without running code"),
            ],
        ),
    )

    # ---------------- activity ----------------
    today = datetime.now(timezone.utc).date()
    calendar_card = ui.card(
        p,
        ft.Column(
            spacing=8,
            controls=[
                ui.chart(
                    calendar_heatmap(
                        analytics.activity_by_day([r["run_at"] for r in runs]),
                        p, p.success, today, 26, 520,
                    )
                ),
                ui.note("Darker square = more test runs that day (UTC).", p),
            ],
        ),
        "Run activity",
        "Last 26 weeks",
        expand=1,
    )
    recent = runs[-16:]
    if recent:
        duration_body: ft.Control = ui.chart(
            line_trend(
                [f"#{i + 1}" for i in range(len(recent))],
                [("Duration", [r["duration"] for r in recent], p.low)],
                p, 520, 190, suffix="s",
            )
        )
    else:
        duration_body = ui.text("No runs yet.", p, muted=True)
    controls = [
        kpis, runner, first_row, second_row,
        ui.row(calendar_card, ui.card(p, duration_body, "Run duration", expand=1)),
    ]

    output = state.ui.get(f"test_output:{project['id']}")
    if output is not None:
        controls.insert(2, _output_card(state, output, status_colors))
    return ui.page_column(controls)


def _output_card(state: AppState, result, status_colors: dict[str, str]) -> ft.Control:
    p = state.palette

    def _block(label: str, body: str, color: str) -> list[ft.Control]:
        clipped = body.strip()
        if len(clipped) > 12000:
            clipped = "…\n" + clipped[-12000:]
        return [
            ui.text(label, p, 11, muted=True, bold=True),
            ft.Container(
                padding=ft.padding.all(12),
                border_radius=9,
                bgcolor=p.bg_main,
                border=ft.border.all(1, p.border),
                content=ft.Text(
                    clipped or "(empty)", size=11, font_family="monospace",
                    color=color, selectable=True,
                ),
            ),
        ]

    controls: list[ft.Control] = _block("OUTPUT", result.stdout, p.text_primary)
    if result.stderr.strip():
        controls += _block("ERRORS", result.stderr, p.critical)
    return ui.card(
        p,
        ft.Column(spacing=8, controls=controls),
        "Latest execution output",
        result.message,
        trailing=ui.pill(
            result.status, status_colors.get(result.status, p.medium), p
        ),
    )
