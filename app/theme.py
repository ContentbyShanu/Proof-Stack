"""Theme definitions and palette helpers for ProofStack."""

from __future__ import annotations

from dataclasses import dataclass
import flet as ft


@dataclass(frozen=True)
class ThemePalette:
    """Color tokens for dark and light modes."""

    name: str
    bg_main: str
    bg_secondary: str
    bg_card: str
    bg_elevated: str
    accent: str
    accent_muted: str
    text_primary: str
    text_secondary: str
    border: str
    critical: str
    high: str
    medium: str
    low: str
    success: str
    info: str
    danger_bg: str
    success_bg: str
    grid: str
    series: tuple[str, ...]


DARK_PALETTE = ThemePalette(
    name="dark",
    bg_main="#0A0E1A",
    bg_secondary="#0D1222",
    bg_card="#121829",
    bg_elevated="#1A2238",
    accent="#4C6FFF",
    accent_muted="#1B2450",
    text_primary="#E8ECF6",
    text_secondary="#8D97B0",
    border="#222B43",
    critical="#F4476B",
    high="#FB8B3C",
    medium="#F2C14E",
    low="#2CC5E0",
    success="#2FD08C",
    info="#A585FF",
    danger_bg="#2D1424",
    success_bg="#0F2A26",
    grid="#1E263C",
    series=(
        "#338CED", "#E76624", "#00A888", "#D28E05",
        "#E24D8B", "#0AAC23", "#9887EF", "#EB6263",
    ),
)

LIGHT_PALETTE = ThemePalette(
    name="light",
    bg_main="#FFFFFF",
    bg_secondary="#FFFFFF",
    bg_card="#FFFFFF",
    bg_elevated="#FFFFFF",
    accent="#1D4ED8",
    accent_muted="#FFFFFF",
    text_primary="#111827",
    text_secondary="#4B5563",
    border="#E2E8F0",
    critical="#C62828",
    high="#E0670F",
    medium="#B7860B",
    low="#0E8FA8",
    success="#15803D",
    info="#6D28D9",
    danger_bg="#FDECEC",
    success_bg="#E9F7EE",
    grid="#EDF1F7",
    series=(
        "#257DE0", "#F47230", "#00B894", "#F2A600",
        "#EE7FAC", "#008A17", "#6A4CE2", "#EC4647",
    ),
)


def get_palette(theme_name: str) -> ThemePalette:
    """Return the active ThemePalette for 'dark' or 'light'."""
    if str(theme_name).strip().lower() == "light":
        return LIGHT_PALETTE
    return DARK_PALETTE


def apply_page_theme(page: ft.Page, theme_name: str) -> ThemePalette:
    """Apply theme mode, background color, and Flet Theme tokens to the page."""
    palette = get_palette(theme_name)
    page.theme_mode = (
        ft.ThemeMode.LIGHT if palette.name == "light" else ft.ThemeMode.DARK
    )
    page.bgcolor = palette.bg_main
    theme = ft.Theme(
        color_scheme_seed=palette.accent,
        font_family="Segoe UI, Inter, Roboto, sans-serif",
    )
    page.theme = theme
    page.dark_theme = theme
    return palette


def severity_color(severity: str, palette: ThemePalette) -> str:
    """Map severity string to its semantic palette color."""
    mapping = {
        "critical": palette.critical,
        "high": palette.high,
        "medium": palette.medium,
        "low": palette.low,
    }
    return mapping.get(severity.strip().lower(), palette.text_secondary)


def impact_color(level: str, palette: ThemePalette) -> str:
    """Map impact level string to its semantic palette color."""
    mapping = {
        "high": palette.critical,
        "medium": palette.medium,
        "low": palette.success,
    }
    return mapping.get(level.strip().lower(), palette.text_secondary)


def score_color(score: float, palette: ThemePalette) -> str:
    """Map a 0-100 score to a status color."""
    if score >= 85:
        return palette.success
    if score >= 65:
        return palette.accent
    if score >= 45:
        return palette.high
    return palette.critical


def show_snackbar(
    page: ft.Page,
    message: str,
    palette: ThemePalette,
    is_error: bool = False,
) -> None:
    """Display a consistent snackbar notification using Flet 0.25+ API."""
    snack = ft.SnackBar(
        content=ft.Text(
            message,
            color=palette.text_primary,
            size=13,
            weight=ft.FontWeight.W_500,
        ),
        bgcolor=palette.danger_bg if is_error else palette.success_bg,
        duration=4000,
    )
    page.open(snack)
