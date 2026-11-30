"""Navigation routes and shared application state for ProofStack."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import flet as ft

from app.database import Database
from app.theme import ThemePalette, get_palette


@dataclass(frozen=True)
class NavItem:
    """Metadata for a primary sidebar navigation destination."""

    route: str
    label: str
    subtitle: str
    icon: str


NAV_ITEMS: tuple[NavItem, ...] = (
    NavItem(
        route="dashboard",
        label="Dashboard",
        subtitle="System health pulse, trends and top risks across all projects",
        icon=ft.Icons.DASHBOARD_ROUNDED,
    ),
    NavItem(
        route="projects",
        label="Projects",
        subtitle="Project health table, code map and static scans",
        icon=ft.Icons.FOLDER_OPEN_ROUNDED,
    ),
    NavItem(
        route="architecture",
        label="Architecture",
        subtitle="Interactive dependency graph, layered flow and circular imports",
        icon=ft.Icons.HUB_ROUNDED,
    ),
    NavItem(
        route="testing",
        label="Testing",
        subtitle="Test runs, history and static test reach",
        icon=ft.Icons.SCIENCE_ROUNDED,
    ),
    NavItem(
        route="impact_analysis",
        label="Impact Analysis",
        subtitle="Blast radius: what breaks when a file changes",
        icon=ft.Icons.TRACK_CHANGES_ROUNDED,
    ),
    NavItem(
        route="risk_center",
        label="Risk Center",
        subtitle="Risk flow, hotspots and finding triage",
        icon=ft.Icons.SHIELD_ROUNDED,
    ),
    NavItem(
        route="evidence_center",
        label="Evidence Center",
        subtitle="Evidence trail from scan to PDF report",
        icon=ft.Icons.DESCRIPTION_ROUNDED,
    ),
    NavItem(
        route="settings",
        label="Settings",
        subtitle="Appearance preferences, test timeout, and local storage details",
        icon=ft.Icons.TUNE_ROUNDED,
    ),
)

NAV_BY_ROUTE: dict[str, NavItem] = {item.route: item for item in NAV_ITEMS}


class AppState:
    """Mutable application state shared across screens."""

    def __init__(
        self,
        page: ft.Page,
        db: Database,
        on_navigate: Callable[[str], None],
        on_theme_change: Callable[[str], None],
        on_refresh: Callable[[], None],
    ) -> None:
        self.page = page
        self.db = db
        self.on_navigate = on_navigate
        self.on_theme_change = on_theme_change
        self.on_refresh = on_refresh
        self.current_route: str = "dashboard"
        self.selected_project_id: int | None = None
        self.theme_name: str = db.get_setting("theme", "dark")
        # Per-session view state (filters, focused module, last test output...).
        self.ui: dict = {}

    @property
    def palette(self) -> ThemePalette:
        return get_palette(self.theme_name)

    def get_selected_project(self) -> dict | None:
        """Return the explicitly selected project, validating it still exists."""
        if self.selected_project_id is None:
            return None
        project = self.db.get_project(self.selected_project_id)
        if project is None:
            self.selected_project_id = None
        return project

    def ensure_selection(self) -> None:
        """Pick the most recently scanned project when nothing is selected."""
        if self.get_selected_project() is not None:
            return
        projects = self.db.list_projects()
        if projects:
            best = max(projects, key=lambda p: (p["last_scan_at"] or "", p["id"]))
            self.selected_project_id = best["id"]

    def select_project(self, project_id: int | None) -> None:
        """Explicitly set the active project ID chosen by the user."""
        self.selected_project_id = project_id


def get_nav_item(route: str) -> NavItem:
    """Return NavItem metadata for a given route key."""
    return NAV_BY_ROUTE.get(route, NAV_ITEMS[0])
