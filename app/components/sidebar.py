"""Persistent left navigation sidebar for ProofStack."""

from __future__ import annotations

from typing import Callable

import flet as ft

from app import APP_NAME, APP_SUBTITLE, APP_VERSION
from app.components import ui
from app.components.logo import LOGO_LIGHT
from app.navigation import NAV_BY_ROUTE
from app.theme import ThemePalette

NAV_GROUPS = (
    ("OVERVIEW", ("dashboard", "projects")),
    ("ANALYZE", ("architecture", "testing", "impact_analysis")),
    ("GOVERN", ("risk_center", "evidence_center", "settings")),
)


def build_sidebar(
    active_route: str,
    palette: ThemePalette,
    on_select: Callable[[str], None],
    badges: dict[str, int] | None = None,
) -> ft.Container:
    """Grouped navigation with an active indicator and optional count badges."""
    badges = badges or {}
    brand_header = ft.Container(
        padding=ft.padding.symmetric(horizontal=16, vertical=16),
        border=ft.border.only(bottom=ft.BorderSide(1, palette.border)),
        content=ft.Row(
            spacing=11,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Image(src_base64=LOGO_LIGHT, width=40, height=40),
                ft.Column(
                    spacing=1,
                    expand=True,
                    controls=[
                        ui.text(APP_NAME, palette, 16, bold=True),
                        ui.line_text(APP_SUBTITLE, palette, size=11, muted=True),
                    ],
                ),
            ],
        ),
    )

    nav_controls: list[ft.Control] = []
    for heading, routes in NAV_GROUPS:
        nav_controls.append(
            ft.Container(
                padding=ft.padding.only(left=20, top=14, bottom=4),
                content=ui.text(heading, palette, 10, muted=True, bold=True),
            )
        )
        for route in routes:
            item = NAV_BY_ROUTE[route]
            active = route == active_route
            entry: list[ft.Control] = [
                ft.Icon(
                    item.icon,
                    size=18,
                    color=palette.accent if active else palette.text_secondary,
                ),
                ui.text(
                    item.label, palette, 13, muted=not active, bold=active, expand=True
                ),
            ]
            if badges.get(route):
                entry.append(ui.pill(str(badges[route]), palette.critical, palette))
            nav_controls.append(
                ft.Container(
                    margin=ft.margin.symmetric(horizontal=10, vertical=1),
                    padding=ft.padding.symmetric(horizontal=12, vertical=10),
                    border_radius=10,
                    bgcolor=ui.tint(palette.accent, palette, 0.2)
                    if active
                    else ft.Colors.TRANSPARENT,
                    ink=True,
                    on_click=lambda _e, r=route: on_select(r),
                    content=ft.Row(
                        spacing=11,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=entry,
                    ),
                )
            )

    footer = ft.Container(
        padding=ft.padding.symmetric(horizontal=16, vertical=14),
        border=ft.border.only(top=ft.BorderSide(1, palette.border)),
        content=ft.Column(
            spacing=4,
            controls=[
                ft.Row(
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Container(
                            width=8, height=8, border_radius=4, bgcolor=palette.success
                        ),
                        ui.text("Local-first engine", palette, 11),
                    ],
                ),
                ui.text(f"v{APP_VERSION}  •  Read-only scans", palette, 10, muted=True),
            ],
        ),
    )

    return ft.Container(
        width=228,
        bgcolor=palette.bg_secondary,
        border=ft.border.only(right=ft.BorderSide(1, palette.border)),
        content=ft.Column(
            spacing=0,
            expand=True,
            controls=[
                brand_header,
                ft.Column(
                    spacing=0,
                    expand=True,
                    scroll=ft.ScrollMode.AUTO,
                    controls=nav_controls,
                ),
                footer,
            ],
        ),
    )
