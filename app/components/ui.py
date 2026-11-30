"""Shared Flet building blocks used by every ProofStack screen."""

from __future__ import annotations

from typing import Callable

import flet as ft

from app.charts import sparkline
from app.charts.canvas import mix
from app.theme import ThemePalette, severity_color

SEVERITIES = ("critical", "high", "medium", "low")


def tint(color: str, palette: ThemePalette, strength: float = 0.14) -> str:
    """Solid soft background made from a status color."""
    return mix(palette.bg_card, color, strength if palette.name == "dark" else strength * 0.7)


def text(
    value: str,
    palette: ThemePalette,
    size: int = 12,
    muted: bool = False,
    bold: bool = False,
    color: str | None = None,
    **kwargs,
) -> ft.Text:
    return ft.Text(
        value,
        size=size,
        color=color or (palette.text_secondary if muted else palette.text_primary),
        weight=ft.FontWeight.W_600 if bold else ft.FontWeight.W_400,
        **kwargs,
    )


def line_text(value: str, palette: ThemePalette, **kwargs) -> ft.Text:
    """Single line text that ends with an ellipsis."""
    return text(value, palette, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, **kwargs)


def chart(src: str, width: int | None = None, height: int | None = None) -> ft.Image:
    """Show a PNG chart. Without a width it scales to its container."""
    return ft.Image(src_base64=src, width=width, height=height, fit=ft.ImageFit.CONTAIN)


def card(
    palette: ThemePalette,
    content: ft.Control,
    title: str | None = None,
    subtitle: str | None = None,
    trailing: ft.Control | None = None,
    expand: int | None = None,
    padding: int = 18,
) -> ft.Container:
    controls: list[ft.Control] = []
    if title:
        heading: list[ft.Control] = [text(title, palette, 14, bold=True)]
        if subtitle:
            heading.append(text(subtitle, palette, 11, muted=True))
        header: list[ft.Control] = [ft.Column(spacing=2, expand=True, controls=heading)]
        if trailing is not None:
            header.append(trailing)
        controls.append(
            ft.Row(
                controls=header,
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        )
    controls.append(content)
    return ft.Container(
        expand=expand,
        padding=ft.padding.all(padding),
        border_radius=14,
        bgcolor=palette.bg_card,
        border=ft.border.all(1, palette.border),
        content=ft.Column(spacing=14, controls=controls),
    )


def row(*controls: ft.Control, spacing: int = 16) -> ft.Row:
    """Top-aligned row of cards."""
    return ft.Row(
        spacing=spacing,
        vertical_alignment=ft.CrossAxisAlignment.START,
        controls=list(controls),
    )


def page_column(controls: list[ft.Control]) -> ft.Column:
    return ft.Column(spacing=16, expand=True, scroll=ft.ScrollMode.AUTO, controls=controls)


def icon_tile(icon: str, color: str, palette: ThemePalette, size: int = 36) -> ft.Container:
    return ft.Container(
        width=size,
        height=size,
        border_radius=10,
        bgcolor=tint(color, palette, 0.2),
        alignment=ft.alignment.center,
        content=ft.Icon(icon, size=int(size * 0.5), color=color),
    )


def kpi(
    palette: ThemePalette,
    title: str,
    value: str,
    subtitle: str,
    color: str | None = None,
    icon: str | None = None,
    spark: list[float] | None = None,
) -> ft.Container:
    accent = color or palette.accent
    header: list[ft.Control] = [line_text(title, palette, size=12, muted=True, expand=True)]
    if icon:
        header.append(icon_tile(icon, accent, palette, 30))
    value_row: list[ft.Control] = [
        ft.Container(expand=True, content=line_text(value, palette, size=26, bold=True))
    ]
    if spark is not None and len(spark) > 1:
        value_row.append(chart(sparkline(spark, accent, 90, 34), width=90, height=34))
    return ft.Container(
        expand=1,
        padding=ft.padding.all(16),
        border_radius=14,
        bgcolor=palette.bg_card,
        border=ft.border.all(1, palette.border),
        content=ft.Column(
            spacing=6,
            controls=[
                ft.Row(controls=header, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Row(controls=value_row, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                line_text(subtitle, palette, size=11, muted=True),
            ],
        ),
    )


def pill(label: str, color: str, palette: ThemePalette) -> ft.Container:
    return ft.Container(
        padding=ft.padding.symmetric(horizontal=9, vertical=3),
        border_radius=20,
        bgcolor=tint(color, palette, 0.18),
        border=ft.border.all(1, tint(color, palette, 0.55)),
        content=ft.Text(label.upper(), size=10, weight=ft.FontWeight.W_700, color=color),
    )


def severity_pill(severity: str, palette: ThemePalette) -> ft.Container:
    return pill(severity, severity_color(severity, palette), palette)


def chip(
    label: str,
    active: bool,
    palette: ThemePalette,
    on_click: Callable[[], None],
    color: str | None = None,
) -> ft.Container:
    """Clickable filter / view toggle."""
    accent = color or palette.accent
    return ft.Container(
        padding=ft.padding.symmetric(horizontal=13, vertical=7),
        border_radius=20,
        bgcolor=tint(accent, palette, 0.24) if active else palette.bg_card,
        border=ft.border.all(1, accent if active else palette.border),
        ink=True,
        on_click=lambda _e: on_click(),
        content=text(label, palette, 12, bold=active),
    )


def primary_button(
    label: str, palette: ThemePalette, on_click, icon: str | None = None
) -> ft.ElevatedButton:
    return ft.ElevatedButton(
        label, icon=icon, bgcolor=palette.accent, color="#FFFFFF", height=42, on_click=on_click
    )


def ghost_button(
    label: str, palette: ThemePalette, on_click, icon: str | None = None
) -> ft.OutlinedButton:
    return ft.OutlinedButton(
        label,
        icon=icon,
        height=42,
        style=ft.ButtonStyle(color=palette.text_primary, side=ft.BorderSide(1, palette.border)),
        on_click=on_click,
    )


def field(palette: ThemePalette, label: str, **kwargs) -> ft.TextField:
    return ft.TextField(
        label=label,
        border_color=palette.border,
        focused_border_color=palette.accent,
        color=palette.text_primary,
        bgcolor=palette.bg_secondary,
        label_style=ft.TextStyle(color=palette.text_secondary, size=12),
        **kwargs,
    )


def dropdown(
    palette: ThemePalette,
    label: str,
    options: list[tuple[str, str]],
    value: str | None,
    width: int,
    on_change=None,
) -> ft.Dropdown:
    control = ft.Dropdown(
        label=label,
        value=value,
        options=[ft.dropdown.Option(key=k, text=t) for k, t in options],
        border_color=palette.border,
        focused_border_color=palette.accent,
        color=palette.text_primary,
        bgcolor=palette.bg_secondary,
        width=width,
    )
    if on_change is not None:
        control.on_change = on_change
    return control


def legend(items: list[tuple[str, str]], palette: ThemePalette) -> ft.Row:
    """Horizontal color key: [(label, color)]."""
    return ft.Row(
        spacing=14,
        wrap=True,
        controls=[
            ft.Row(
                spacing=6,
                tight=True,
                controls=[
                    ft.Container(width=10, height=10, border_radius=3, bgcolor=color),
                    text(label, palette, 11, muted=True),
                ],
            )
            for label, color in items
        ],
    )


def value_legend(
    items: list[tuple[str, str, str]], palette: ThemePalette
) -> ft.Column:
    """Vertical color key with values: [(label, color, value)]."""
    return ft.Column(
        spacing=9,
        controls=[
            ft.Row(
                spacing=8,
                controls=[
                    ft.Container(width=10, height=10, border_radius=3, bgcolor=color),
                    line_text(label, palette, expand=True),
                    text(value, palette, bold=True),
                ],
            )
            for label, color, value in items
        ],
    )


def severity_bar(
    counts: dict[str, int], palette: ThemePalette, height: int = 8
) -> ft.Container:
    segments: list[ft.Control] = [
        ft.Container(expand=counts[s], height=height, bgcolor=severity_color(s, palette))
        for s in SEVERITIES
        if counts.get(s, 0) > 0
    ]
    if not segments:
        segments = [ft.Container(expand=1, height=height, bgcolor=palette.border)]
    return ft.Container(
        height=height,
        border_radius=height // 2,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        content=ft.Row(spacing=2, controls=segments),
    )


def meter(value: float, color: str, palette: ThemePalette) -> ft.ProgressBar:
    return ft.ProgressBar(
        value=max(0.0, min(1.0, value)),
        bar_height=7,
        color=color,
        bgcolor=tint(color, palette, 0.14),
        border_radius=4,
    )


def bar_list(
    items: list[tuple[str, int]], palette: ThemePalette, color: str | None = None,
    empty: str = "No data yet.", on_click: Callable[[str], None] | None = None,
) -> ft.Column:
    if not items:
        return ft.Column(controls=[text(empty, palette, muted=True)])
    peak = max(v for _, v in items) or 1
    fill = color or palette.accent
    controls: list[ft.Control] = []
    for label, value in items:
        body = ft.Column(
            spacing=5,
            controls=[
                ft.Row(
                    spacing=8,
                    controls=[
                        line_text(label, palette, expand=True),
                        text(str(value), palette, bold=True),
                    ],
                ),
                meter(value / peak, fill, palette),
            ],
        )
        if on_click:
            controls.append(
                ft.Container(
                    ink=True,
                    border_radius=6,
                    on_click=lambda _e, key=label: on_click(key),
                    content=body,
                )
            )
        else:
            controls.append(body)
    return ft.Column(spacing=11, controls=controls)


def list_row(
    palette: ThemePalette, content: ft.Control, on_click=None, highlight: bool = False
) -> ft.Container:
    return ft.Container(
        padding=ft.padding.symmetric(horizontal=12, vertical=9),
        border_radius=9,
        bgcolor=tint(palette.accent, palette, 0.16) if highlight else palette.bg_secondary,
        border=ft.border.all(1, palette.accent if highlight else palette.border),
        ink=on_click is not None,
        on_click=on_click,
        content=content,
    )


def note(value: str, palette: ThemePalette) -> ft.Text:
    return text(value, palette, 11, muted=True)


def empty_state(
    palette: ThemePalette,
    icon: str,
    title: str,
    description: str,
    action: ft.Control | None = None,
) -> ft.Container:
    controls: list[ft.Control] = [
        icon_tile(icon, palette.accent, palette, 52),
        text(title, palette, 16, bold=True),
        text(description, palette, muted=True, text_align=ft.TextAlign.CENTER),
    ]
    if action is not None:
        controls.append(ft.Container(padding=ft.padding.only(top=6), content=action))
    return ft.Container(
        padding=ft.padding.symmetric(horizontal=24, vertical=40),
        border_radius=14,
        bgcolor=palette.bg_card,
        border=ft.border.all(1, palette.border),
        alignment=ft.alignment.center,
        content=ft.Column(
            spacing=10,
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=controls,
        ),
    )
