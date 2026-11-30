"""Helpers shared by several screens."""

from __future__ import annotations

import flet as ft

from app.components import ui
from app.engine.dependency_analyzer import DependencyReport, analyze_dependencies
from app.engine.scanner import ProjectScanner
from app.navigation import AppState
from app.theme import show_snackbar


def no_project(state: AppState, icon: str, description: str) -> ft.Control:
    p = state.palette
    return ui.page_column(
        [
            ui.empty_state(
                p,
                icon,
                "No project yet",
                description,
                ui.primary_button(
                    "Add a project",
                    p,
                    lambda _e: state.on_navigate("projects"),
                    ft.Icons.ADD_ROUNDED,
                ),
            )
        ]
    )


def load_report(
    state: AppState, project: dict, icon: str
) -> tuple[DependencyReport | None, ft.Control | None]:
    """Dependency report for a project, or an error view explaining why not."""
    try:
        return analyze_dependencies(project["path"]), None
    except Exception as exc:
        return None, ui.page_column(
            [
                ui.empty_state(
                    state.palette,
                    icon,
                    f"Could not read '{project['name']}'",
                    str(exc),
                    ui.primary_button(
                        "Open Projects",
                        state.palette,
                        lambda _e: state.on_navigate("projects"),
                    ),
                )
            ]
        )


def scan_projects(state: AppState, projects: list[dict]) -> None:
    """Run the read-only static scan, store results and refresh the screen."""
    p = state.palette
    scanner = ProjectScanner()
    done, findings, errors = 0, 0, []
    for project in projects:
        try:
            result = scanner.scan(project["path"])
            state.db.replace_project_findings(
                project["id"], result.findings, files_scanned=result.files_scanned
            )
            done += 1
            findings += len(result.findings)
        except Exception as exc:
            errors.append(f"{project['name']}: {exc}")
    if errors:
        show_snackbar(state.page, "Scan failed — " + "; ".join(errors), p, is_error=True)
    else:
        show_snackbar(
            state.page, f"Scanned {done} project(s): {findings} finding(s) saved.", p
        )
    state.on_refresh()
