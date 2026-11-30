"""Screen B: Projects — health table, registration, scanning and code map."""

from __future__ import annotations

import flet as ft

from app.charts import line_trend, stacked_columns, treemap
from app.components import ui
from app.engine import analytics
from app.engine.reliability import calculate_reliability_score
from app.engine.scanner import validate_project_path
from app.navigation import AppState
from app.screens.common import scan_projects
from app.theme import score_color, severity_color, show_snackbar


def build_projects_screen(state: AppState) -> ft.Control:
    """Register projects, compare their health and inspect the selected one."""
    p = state.palette
    projects = state.db.list_projects()
    selected = state.get_selected_project()
    findings = state.db.list_findings()
    history = state.db.list_scan_history()
    latest_runs = analytics.latest_runs_by_project(state.db.list_test_runs())
    by_project: dict[int, list[dict]] = {pr["id"]: [] for pr in projects}
    for item in findings:
        by_project.setdefault(item["project_id"], []).append(item)
    latest_scan = {row["project_id"]: row for row in history}
    scores = {
        pr["id"]: calculate_reliability_score(by_project[pr["id"]]).score
        for pr in projects
        if pr["last_scan_at"]
    }

    # ---------------- add form ----------------
    name_field = ui.field(p, "Project name", hint_text="e.g. sentinel", expand=1)
    path_field = ui.field(
        p, "Local folder path", hint_text="/workspaces/your-project", expand=2
    )

    def _on_add(_e: ft.ControlEvent) -> None:
        name = (name_field.value or "").strip()
        if not name:
            show_snackbar(state.page, "Please enter a project name.", p, is_error=True)
            return
        try:
            resolved = validate_project_path((path_field.value or "").strip())
            created = state.db.create_project(name, str(resolved))
        except Exception as exc:
            show_snackbar(state.page, str(exc), p, is_error=True)
            return
        state.select_project(created["id"])
        show_snackbar(
            state.page, f"Project '{created['name']}' added. Click Scan to analyze it.", p
        )
        state.on_refresh()

    add_card = ui.card(
        p,
        ft.Row(
            spacing=12,
            controls=[
                name_field,
                path_field,
                ui.primary_button("Add project", p, _on_add, ft.Icons.ADD_ROUNDED),
            ],
        ),
        "Add a Python project",
        "The folder is only read. Adding a project never runs or changes its code.",
    )

    if not projects:
        return ui.page_column(
            [
                add_card,
                ui.empty_state(
                    p,
                    ft.Icons.FOLDER_OPEN_ROUNDED,
                    "No projects yet",
                    "Enter a name and a local folder path above.",
                ),
            ]
        )

    # ---------------- KPI cards ----------------
    total_files = sum(row["files_scanned"] for row in latest_scan.values())
    average = round(sum(scores.values()) / len(scores), 1) if scores else None
    kpis = ui.row(
        ui.kpi(p, "Projects", str(len(projects)), f"{len(scores)} scanned",
               p.accent, ft.Icons.FOLDER_OPEN_ROUNDED),
        ui.kpi(p, "Files scanned", str(total_files) if total_files else "—",
               "Latest scan of each project", p.low, ft.Icons.INSERT_DRIVE_FILE_ROUNDED),
        ui.kpi(p, "Open findings", str(len(findings)), "Across all projects",
               p.info, ft.Icons.BUG_REPORT_ROUNDED),
        ui.kpi(p, "Average score", "—" if average is None else str(average),
               "Scanned projects only",
               p.accent if average is None else score_color(average, p),
               ft.Icons.SPEED_ROUNDED),
        spacing=14,
    )

    # ---------------- health table ----------------
    def _select(project_id: int) -> None:
        state.select_project(project_id)
        state.on_refresh()

    def _confirm_delete(project: dict) -> None:
        def _delete(_e: ft.ControlEvent) -> None:
            state.page.close(dialog)
            state.db.delete_project(project["id"])
            if state.selected_project_id == project["id"]:
                state.select_project(None)
            show_snackbar(state.page, f"Removed '{project['name']}'.", p)
            state.on_refresh()

        dialog = ft.AlertDialog(
            modal=True,
            bgcolor=p.bg_card,
            title=ui.text("Remove project?", p, 18, bold=True),
            content=ui.text(
                f"Remove '{project['name']}' from ProofStack? Its stored findings, history "
                "and evidence are deleted. Files on disk are not touched.",
                p, 13, muted=True,
            ),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _e: state.page.close(dialog)),
                ft.ElevatedButton(
                    "Remove", bgcolor=p.critical, color="#FFFFFF", on_click=_delete
                ),
            ],
        )
        state.page.open(dialog)

    def _head(label: str, expand: int) -> ft.Container:
        return ft.Container(expand=expand, content=ui.text(label, p, 11, muted=True, bold=True))

    header = ft.Container(
        padding=ft.padding.symmetric(horizontal=12),
        content=ft.Row(
            spacing=14,
            controls=[
                _head("PROJECT", 4),
                _head("HEALTH SCORE", 3),
                _head("SEVERITY MIX", 3),
                _head("LAST TEST RUN", 2),
                ft.Container(width=120, content=ui.text("ACTIONS", p, 11, muted=True, bold=True)),
            ],
        ),
    )
    table_rows: list[ft.Control] = [header]
    for project in projects:
        pid = project["id"]
        counts = analytics.severity_counts(by_project[pid])
        score = scores.get(pid)
        color = p.text_secondary if score is None else score_color(score, p)
        run = latest_runs.get(pid)
        if run:
            ok = run["status"] == "passed"
            test_cell: ft.Control = ft.Row(
                controls=[
                    ui.pill(
                        f"{run['passed']} pass" if ok else run["status"],
                        p.success if ok else p.critical,
                        p,
                    )
                ]
            )
        else:
            test_cell = ui.text("Not run", p, 11, muted=True)
        table_rows.append(
            ui.list_row(
                p,
                ft.Row(
                    spacing=14,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Column(
                            expand=4,
                            spacing=2,
                            controls=[
                                ui.line_text(project["name"], p, size=13, bold=True),
                                ui.line_text(project["path"], p, size=10, muted=True),
                                ui.line_text(
                                    "Scanned " + analytics.short_time(project["last_scan_at"])
                                    if project["last_scan_at"] else "Never scanned",
                                    p, size=10, muted=True,
                                ),
                            ],
                        ),
                        ft.Column(
                            expand=3,
                            spacing=6,
                            controls=[
                                ui.text("—" if score is None else f"{score:g} / 100", p, 13,
                                        bold=True, color=color),
                                ui.meter((score or 0) / 100, color, p),
                            ],
                        ),
                        ft.Column(
                            expand=3,
                            spacing=6,
                            controls=[
                                ui.severity_bar(counts, p),
                                ui.line_text(
                                    f"C {counts['critical']}  H {counts['high']}  "
                                    f"M {counts['medium']}  L {counts['low']}",
                                    p, size=11, muted=True,
                                ),
                            ],
                        ),
                        ft.Container(expand=2, content=test_cell),
                        ft.Container(
                            width=120,
                            content=ft.Row(
                                spacing=0,
                                controls=[
                                    ft.IconButton(
                                        icon=ft.Icons.PLAY_ARROW_ROUNDED,
                                        icon_color=p.accent,
                                        tooltip="Run static scan",
                                        on_click=lambda _e, pr=project: (
                                            state.select_project(pr["id"]),
                                            scan_projects(state, [pr]),
                                        ),
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.HUB_ROUNDED,
                                        icon_color=p.low,
                                        tooltip="Open dependency graph",
                                        on_click=lambda _e, i=pid: (
                                            state.select_project(i),
                                            state.on_navigate("architecture"),
                                        ),
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                                        icon_color=p.text_secondary,
                                        tooltip="Remove project",
                                        on_click=lambda _e, pr=project: _confirm_delete(pr),
                                    ),
                                ],
                            ),
                        ),
                    ],
                ),
                on_click=lambda _e, i=pid: _select(i),
                highlight=bool(selected) and selected["id"] == pid,
            )
        )
    table_card = ui.card(
        p,
        ft.Column(spacing=8, controls=table_rows),
        "Project health",
        "Click a row to make it the active project",
        trailing=ui.ghost_button(
            "Scan all", p, lambda _e: scan_projects(state, projects),
            ft.Icons.REFRESH_ROUNDED,
        ),
    )

    # ---------------- comparison charts ----------------
    shown = projects[:8]
    columns = [
        (
            s.capitalize(),
            [float(analytics.severity_counts(by_project[pr["id"]])[s]) for pr in shown],
            severity_color(s, p),
        )
        for s in ("low", "medium", "high", "critical")
    ]
    compare_card = ui.card(
        p,
        ft.Column(
            spacing=10,
            controls=[
                ui.chart(stacked_columns([pr["name"] for pr in shown], columns, p, 520, 230)),
                ui.legend([(n, c) for n, _, c in reversed(columns)], p),
            ],
        ),
        "Findings by project",
        expand=1,
    )
    if selected:
        own = [row for row in history if row["project_id"] == selected["id"]][-15:]
    else:
        own = []
    if own:
        score_body: ft.Control = ui.chart(
            line_trend(
                [analytics.short_time(r["scanned_at"]) for r in own],
                [("Score", [float(r["score"]) for r in own], p.accent)],
                p, 520, 250, top_value=100,
            )
        )
    else:
        score_body = ui.text("Scan the active project to start its score history.", p, muted=True)
    score_card = ui.card(
        p, score_body, "Score history",
        selected["name"] if selected else None, expand=1,
    )

    # ---------------- code map ----------------
    controls = [add_card, kpis, table_card, ui.row(compare_card, score_card)]
    if selected:
        controls.append(_code_map(state, selected, by_project.get(selected["id"], [])))
    return ui.page_column(controls)


def _code_map(state: AppState, project: dict, findings: list[dict]) -> ft.Control:
    """Treemap of source files: area = lines of code, color = worst severity."""
    p = state.palette
    try:
        inventory = analytics.project_inventory(project["path"])
    except Exception as exc:
        return ui.card(p, ui.text(str(exc), p, color=p.critical), "Code map")
    per_file = {e["file"]: e for e in analytics.risky_files(findings)}
    scanned = bool(project["last_scan_at"])
    items = []
    for info in inventory:
        worst = analytics.worst_severity(per_file.get(info.path))
        if worst:
            color = severity_color(worst, p)
        elif not scanned:
            color = p.text_secondary
        else:
            color = p.low if info.is_test else p.success
        count = per_file.get(info.path, {}).get("total", 0)
        detail = f"{info.lines} lines" + (f" • {count} finding(s)" if count else "")
        items.append((info.path.split("/")[-1], float(info.lines), color, detail))
    if not any(i[1] for i in items):
        body: ft.Control = ui.text("No Python files found in this folder.", p, muted=True)
    else:
        keys = [
            ("Clean source" if scanned else "Not scanned",
             p.success if scanned else p.text_secondary),
            ("Clean test file", p.low),
        ] + [(f"Worst: {s}", severity_color(s, p)) for s in ui.SEVERITIES]
        body = ft.Column(
            spacing=10,
            controls=[
                ui.chart(treemap(items, p, 1080, 330)),
                ui.legend(keys, p),
            ],
        )
    lines = sum(i.lines for i in inventory)
    return ui.card(
        p,
        body,
        f"Code map — {project['name']}",
        f"{len(inventory)} Python files • {lines:,} lines. Box size = lines of code.",
    )
