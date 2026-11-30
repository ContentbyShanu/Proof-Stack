"""Top header bar component for ProofStack."""

from __future__ import annotations

from typing import Callable

import flet as ft

from app.components import ui
from app.navigation import NavItem
from app.theme import ThemePalette


def build_topbar(
    nav_item: NavItem,
    projects: list[dict],
    selected_project: dict | None,
    palette: ThemePalette,
    on_select_project: Callable[[int], None],
    on_refresh: Callable[[], None],
    on_toggle_theme: Callable[[], None],
) -> ft.Container:
    """Page title, global project switcher, theme toggle and refresh."""
    actions: list[ft.Control] = []
    if projects:

        def _changed(event: ft.ControlEvent) -> None:
            if event.control.value:
                on_select_project(int(event.control.value))

        actions.append(
            ui.dropdown(
                palette,
                "Active project",
                [(str(p["id"]), p["name"]) for p in projects],
                str(selected_project["id"]) if selected_project else None,
                250,
                _changed,
            )
        )
    actions.extend(
        [
            ft.IconButton(
                icon=ft.Icons.LIGHT_MODE_ROUNDED
                if palette.name == "dark"
                else ft.Icons.DARK_MODE_ROUNDED,
                icon_size=20,
                icon_color=palette.accent,
                tooltip="Switch to light mode"
                if palette.name == "dark"
                else "Switch to dark mode",
                on_click=lambda _e: on_toggle_theme(),
            ),
            ft.IconButton(
                icon=ft.Icons.REFRESH_ROUNDED,
                icon_size=20,
                icon_color=palette.text_secondary,
                tooltip="Refresh current view",
                on_click=lambda _e: on_refresh(),
            ),
        ]
    )

    return ft.Container(
        padding=ft.padding.symmetric(horizontal=24, vertical=12),
        bgcolor=palette.bg_secondary,
        border=ft.border.only(bottom=ft.BorderSide(1, palette.border)),
        content=ft.Row(
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Column(
                    spacing=2,
                    expand=True,
                    controls=[
                        ui.text(nav_item.label, palette, 20, bold=True),
                        ui.line_text(nav_item.subtitle, palette, muted=True),
                    ],
                ),
                ft.Row(
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=actions,
                ),
            ],
        ),
    )
