"""ProofStack application screens package."""

from app.screens.architecture import build_architecture_screen
from app.screens.dashboard import build_dashboard_screen
from app.screens.evidence_center import build_evidence_center_screen
from app.screens.impact_analysis import build_impact_analysis_screen
from app.screens.projects import build_projects_screen
from app.screens.risk_center import build_risk_center_screen
from app.screens.settings import build_settings_screen
from app.screens.testing import build_testing_screen

__all__ = [
    "build_dashboard_screen",
    "build_projects_screen",
    "build_architecture_screen",
    "build_testing_screen",
    "build_impact_analysis_screen",
    "build_risk_center_screen",
    "build_evidence_center_screen",
    "build_settings_screen",
]
