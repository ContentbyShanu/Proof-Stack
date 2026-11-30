"""Main entrypoint for ProofStack — Reliability Investigator."""

from __future__ import annotations

from pathlib import Path
import sys
import threading
import traceback
from typing import Callable

# Make "from app import ..." work when this file is run directly or via `flet run`.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import flet as ft

from app import APP_NAME, APP_SUBTITLE
from app.components import ui
from app.components.sidebar import build_sidebar
from app.components.topbar import build_topbar
from app.database import DEFAULT_DB_PATH, Database
from app.navigation import AppState, get_nav_item
from app.screens import (
    build_architecture_screen,
    build_dashboard_screen,
    build_evidence_center_screen,
    build_impact_analysis_screen,
    build_projects_screen,
    build_risk_center_screen,
    build_settings_screen,
    build_testing_screen,
)
from app.theme import apply_page_theme

SCREEN_BUILDERS: dict[str, Callable[[AppState], ft.Control]] = {
    "dashboard": build_dashboard_screen,
    "projects": build_projects_screen,
    "architecture": build_architecture_screen,
    "testing": build_testing_screen,
    "impact_analysis": build_impact_analysis_screen,
    "risk_center": build_risk_center_screen,
    "evidence_center": build_evidence_center_screen,
    "settings": build_settings_screen,
}


def main(page: ft.Page) -> None:
    """Initialize SQLite storage, theme, and Flet application shell."""
    db = Database(DEFAULT_DB_PATH)
    page.title = f"{APP_NAME} — {APP_SUBTITLE}"
    page.padding = 0
    page.spacing = 0
    page.window.min_width = 1040
    page.window.min_height = 680

    state_holder: dict[str, AppState] = {}
    # The frame is created once; each render only swaps what is inside it.
    screen_content = ft.Container(expand=True, padding=ft.padding.all(20))
    main_column = ft.Column(spacing=0, expand=True)
    shell = ft.Row(spacing=0, expand=True)
    # Quick clicks arrive on separate threads, so render one at a time.
    render_lock = threading.RLock()

    def _render_shell() -> None:
        with render_lock:
            _draw()

    def _draw() -> None:
        state = state_holder["state"]
        state.ensure_selection()
        palette = apply_page_theme(page, state.theme_name)
        nav_item = get_nav_item(state.current_route)
        builder = SCREEN_BUILDERS.get(state.current_route, build_dashboard_screen)

        try:
            body = builder(state)
        except Exception as exc:  # keep navigation usable if one screen fails
            traceback.print_exc()
            body = ui.empty_state(
                palette,
                ft.Icons.ERROR_OUTLINE_ROUNDED,
                f"{nav_item.label} could not be displayed",
                f"{type(exc).__name__}: {exc}",
            )

        counts = state.db.get_finding_counts_by_severity()
        sidebar = build_sidebar(
            active_route=state.current_route,
            palette=palette,
            on_select=_on_navigate,
            badges={"risk_center": sum(counts.values())},
        )
        topbar = build_topbar(
            nav_item=nav_item,
            projects=state.db.list_projects(),
            selected_project=state.get_selected_project(),
            palette=palette,
            on_select_project=_on_select_project,
            on_refresh=_render_shell,
            on_toggle_theme=_toggle_theme,
        )
        screen_content.bgcolor = palette.bg_main
        screen_content.content = body
        main_column.controls = [topbar, screen_content]
        shell.controls = [sidebar, main_column]

        if shell in page.controls:
            page.update()
        else:
            page.add(shell)

    def _on_navigate(route: str) -> None:
        state = state_holder["state"]
        state.current_route = route if route in SCREEN_BUILDERS else "dashboard"
        _render_shell()

    def _on_select_project(project_id: int) -> None:
        state_holder["state"].select_project(project_id)
        _render_shell()

    def _on_theme_change(theme_name: str) -> None:
        state = state_holder["state"]
        state.theme_name = "light" if theme_name.lower() == "light" else "dark"
        _render_shell()

    def _toggle_theme() -> None:
        state = state_holder["state"]
        new_theme = "light" if state.theme_name == "dark" else "dark"
        state.db.set_setting("theme", new_theme)
        _on_theme_change(new_theme)

    state_holder["state"] = AppState(
        page=page,
        db=db,
        on_navigate=_on_navigate,
        on_theme_change=_on_theme_change,
        on_refresh=_render_shell,
    )
    _render_shell()


def run() -> None:
    """Launch the ProofStack Flet application."""
    ft.app(target=main)


if __name__ == "__main__":
    run()
