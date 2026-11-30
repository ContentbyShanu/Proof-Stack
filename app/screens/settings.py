"""Screen H: Settings — Live Dark/Light theme switching, timeout, and privacy info."""

from __future__ import annotations

import flet as ft

from app import APP_NAME, APP_SUBTITLE, APP_TAGLINE, APP_VERSION
from app.charts import theme_preview
from app.components import ui
from app.engine.test_analyzer import (
    DEFAULT_TEST_TIMEOUT_SECONDS,
    MAX_TIMEOUT_SECONDS,
    MIN_TIMEOUT_SECONDS,
)
from app.navigation import AppState
from app.theme import get_palette, show_snackbar


def build_settings_screen(state: AppState) -> ft.Control:
    """Build the Settings screen with working theme persistence and storage transparency."""
    p = state.palette
    current_theme = state.theme_name
    current_timeout = state.db.get_setting(
        "test_timeout", str(DEFAULT_TEST_TIMEOUT_SECONDS)
    )

    def _select_theme(theme_name: str) -> None:
        state.db.set_setting("theme", theme_name)
        state.on_theme_change(theme_name)
        show_snackbar(
            state.page,
            f"Switched to {theme_name.capitalize()} theme and saved preference.",
            state.palette,
        )

    timeout_field = ft.TextField(
        label="Default Pytest Timeout (seconds)",
        value=current_timeout,
        width=240,
        border_color=p.border,
        focused_border_color=p.accent,
        color=p.text_primary,
        bgcolor=p.bg_secondary,
    )

    def _save_timeout(_e: ft.ControlEvent) -> None:
        raw = (timeout_field.value or "").strip()
        try:
            val = int(raw)
        except ValueError:
            show_snackbar(state.page, "Timeout must be an integer.", p, is_error=True)
            return
        if not (MIN_TIMEOUT_SECONDS <= val <= MAX_TIMEOUT_SECONDS):
            show_snackbar(
                state.page,
                f"Timeout must be between {MIN_TIMEOUT_SECONDS} and {MAX_TIMEOUT_SECONDS} seconds.",
                p,
                is_error=True,
            )
            return
        state.db.set_setting("test_timeout", str(val))
        show_snackbar(state.page, f"Default test timeout saved ({val}s).", p)

    def _theme_choice(name: str) -> ft.Container:
        active = current_theme == name
        return ft.Container(
            expand=1,
            padding=ft.padding.all(14),
            border_radius=14,
            bgcolor=p.bg_card,
            border=ft.border.all(2 if active else 1, p.accent if active else p.border),
            ink=True,
            on_click=lambda _e: _select_theme(name),
            content=ft.Column(
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ui.chart(theme_preview(get_palette(name)), width=330, height=190),
                    ft.Row(
                        spacing=8,
                        alignment=ft.MainAxisAlignment.CENTER,
                        controls=[
                            ui.text(f"{name.capitalize()} theme", p, 13, bold=True),
                            ui.pill("Active", p.success, p) if active else ft.Container(),
                        ],
                    ),
                ],
            ),
        )

    appearance_card = ui.card(
        p,
        ui.row(_theme_choice("dark"), _theme_choice("light")),
        "Appearance",
        "Click a preview. Your choice is saved.",
    )

    totals = state.db.table_counts()
    size_kb = state.db.db_path.stat().st_size / 1024 if state.db.db_path.exists() else 0
    storage_kpis = ui.row(
        ui.kpi(p, "Projects", str(totals["projects"]), "Registered", p.accent,
               ft.Icons.FOLDER_OPEN_ROUNDED),
        ui.kpi(p, "Findings", str(totals["findings"]), "Currently open", p.high,
               ft.Icons.BUG_REPORT_ROUNDED),
        ui.kpi(p, "Evidence", str(totals["evidence"]), "Saved notes", p.info,
               ft.Icons.DESCRIPTION_ROUNDED),
        ui.kpi(p, "History", str(totals["scan_history"] + totals["test_runs"]),
               f"{totals['scan_history']} scans, {totals['test_runs']} test runs", p.low,
               ft.Icons.HISTORY_ROUNDED),
        ui.kpi(p, "Database", f"{size_kb:.0f} KB", "Local SQLite file", p.success,
               ft.Icons.STORAGE_ROUNDED),
        spacing=14,
    )

    def _confirm_clear(_e: ft.ControlEvent) -> None:
        def _clear(_ev: ft.ControlEvent) -> None:
            state.page.close(dialog)
            state.db.clear_history()
            show_snackbar(state.page, "Trend history cleared.", p)
            state.on_refresh()

        dialog = ft.AlertDialog(
            modal=True,
            bgcolor=p.bg_card,
            title=ui.text("Clear history?", p, 18, bold=True),
            content=ui.text(
                "Scan and test-run history is deleted permanently, so trend graphs start "
                "again. Projects, findings and evidence are kept.", p, 13, muted=True,
            ),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _ev: state.page.close(dialog)),
                ft.ElevatedButton("Clear history", bgcolor=p.critical, color="#FFFFFF",
                                  on_click=_clear),
            ],
        )
        state.page.open(dialog)

    maintenance_card = ui.card(
        p,
        ft.Row(
            controls=[
                ui.ghost_button("Clear trend history", p, _confirm_clear,
                                ft.Icons.DELETE_OUTLINE_ROUNDED)
            ]
        ),
        "Maintenance",
        "Resets the graphs that show change over time.",
    )

    execution_card = ui.card(
        p,
        title="Test Execution Safety",
        subtitle="Controls the default timeout enforced on user-confirmed pytest subprocess runs.",
        content=ft.Row(
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                timeout_field,
                ft.ElevatedButton(
                    "Save Timeout",
                    icon=ft.Icons.SAVE_ROUNDED,
                    bgcolor=p.accent,
                    color="#FFFFFF",
                    height=46,
                    on_click=_save_timeout,
                ),
            ],
        ),
    )

    db_abs_path = str(state.db.db_path.resolve())
    info_rows = [
        ("Application", f"{APP_NAME} — {APP_SUBTITLE}"),
        ("Tagline", APP_TAGLINE),
        ("Version", f"v{APP_VERSION}"),
        ("SQLite Database Path", db_abs_path),
    ]
    info_card = ui.card(
        p,
        title="System & Storage Details",
        subtitle="Local SQLite persistence and application version metadata",
        content=ft.Column(
            spacing=8,
            controls=[
                ft.Row(
                    spacing=12,
                    controls=[
                        ft.Container(
                            width=170,
                            content=ft.Text(
                                label,
                                size=12,
                                weight=ft.FontWeight.W_600,
                                color=p.text_secondary,
                            ),
                        ),
                        ft.Text(
                            val,
                            size=12,
                            color=p.text_primary,
                            selectable=True,
                            expand=True,
                        ),
                    ],
                )
                for label, val in info_rows
            ],
        ),
    )

    privacy_card = ui.card(
        p,
        title="Local Data Storage & Privacy",
        subtitle="How ProofStack handles your source code and investigation records",
        content=ft.Column(
            spacing=8,
            controls=[
                ft.Text(
                    "• 100% Local-First: All project metadata, static findings, evidence notes, "
                    "and preferences stay on this machine in the SQLite file shown above.",
                    size=12,
                    color=p.text_primary,
                ),
                ft.Text(
                    "• Zero External APIs: ProofStack makes no network requests, requires no "
                    "API keys, and never uploads source code to external services.",
                    size=12,
                    color=p.text_primary,
                ),
                ft.Text(
                    "• Read-Only Static Analysis: AST scanning never modifies scanned repositories "
                    "and never executes target code. Pytest execution always requires explicit confirmation.",
                    size=12,
                    color=p.text_primary,
                ),
                ft.Text(
                    "• Honest Scope: Static checks identify confirmed syntax errors, static warnings, "
                    "and heuristic indicators; they cannot prove a codebase is completely secure.",
                    size=12,
                    color=p.text_secondary,
                ),
            ],
        ),
    )

    return ui.page_column(
        [appearance_card, storage_kpis, execution_card, maintenance_card, info_card,
         privacy_card]
    )
