"""Screen G: Evidence Center — evidence flow, notes timeline and PDF export."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

import flet as ft

from app.charts import calendar_heatmap, donut, pipeline
from app.components import ui
from app.engine import analytics
from app.navigation import AppState
from app.reports.pdf_export import DEFAULT_EXPORT_DIR, generate_reliability_pdf
from app.screens.common import no_project
from app.theme import show_snackbar

EVIDENCE_TYPES = (
    "Observation",
    "Verification",
    "Test Note",
    "Risk Acceptance",
    "Remediation",
)


def build_evidence_center_screen(state: AppState) -> ft.Control:
    """Record investigation notes and export them in a PDF report."""
    p = state.palette
    project = state.get_selected_project()
    if not project:
        return no_project(
            state, ft.Icons.DESCRIPTION_ROUNDED, "Add a project to record evidence."
        )
    draft = state.ui.pop("evidence_draft", None)
    if draft and draft["project_id"] != project["id"]:
        # Switch to the project the draft belongs to (top bar is built afterwards).
        state.select_project(draft["project_id"])
        project = state.get_selected_project()
        if not project:
            return no_project(state, ft.Icons.DESCRIPTION_ROUNDED,
                              "That project no longer exists.")
    draft = draft or {}

    findings = state.db.list_findings(project_id=project["id"])
    history = state.db.list_scan_history(project["id"])
    runs = state.db.list_test_runs(project["id"])
    items = state.db.list_evidence(project_id=project["id"])
    reports = _saved_reports(project["name"])
    type_colors = dict(zip(EVIDENCE_TYPES, (p.series[0], p.series[2], p.series[3],
                                            p.series[6], p.series[1])))

    flow = ui.card(
        p,
        ui.chart(
            pipeline(
                [
                    ("Scan", str(len(history)),
                     "last " + analytics.short_time(history[-1]["scanned_at"])
                     if history else "no scan yet", p.accent),
                    ("Findings", str(len(findings)), "open in latest scan", p.high),
                    ("Test runs", str(len(runs)),
                     f"last: {runs[-1]['status']}" if runs else "not run yet", p.low),
                    ("Evidence", str(len(items)), "saved notes", p.info),
                    ("PDF reports", str(len(reports)), "exported files", p.success),
                ],
                p, 1080, 132,
            )
        ),
        f"Evidence flow — {project['name']}",
        "From detection to a shareable report",
    )

    title_field = ui.field(
        p, "Evidence title", value=draft.get("title", ""),
        hint_text="e.g. Verified subprocess call uses shell=False", expand=True,
    )
    type_dropdown = ui.dropdown(
        p, "Evidence type", [(t, t) for t in EVIDENCE_TYPES],
        draft.get("type", EVIDENCE_TYPES[0]), 210,
    )
    content_field = ui.field(
        p, "Investigation notes", value=draft.get("content", ""),
        hint_text="What did you check, how, and what did you decide?",
        multiline=True, min_lines=4, max_lines=8,
    )

    def _save(_e: ft.ControlEvent) -> None:
        try:
            state.db.add_evidence(
                project_id=project["id"],
                title=title_field.value or "",
                evidence_type=type_dropdown.value or "Observation",
                content=content_field.value or "",
            )
        except Exception as exc:
            show_snackbar(state.page, str(exc), p, is_error=True)
            return
        show_snackbar(state.page, "Evidence saved.", p)
        state.on_refresh()

    def _export(_e: ft.ControlEvent) -> None:
        try:
            path = generate_reliability_pdf(
                project,
                state.db.list_findings(project_id=project["id"]),
                state.db.list_evidence(project_id=project["id"]),
            )
        except Exception as exc:
            show_snackbar(state.page, f"PDF export failed: {exc}", p, is_error=True)
            return
        state.ui["last_pdf"] = str(path)
        show_snackbar(state.page, f"PDF report saved: {path.name}", p)
        state.on_refresh()

    form_controls: list[ft.Control] = [
        ft.Row(spacing=12, controls=[type_dropdown, title_field]),
        content_field,
        ft.Row(
            spacing=10,
            wrap=True,
            controls=[
                ui.primary_button("Save evidence", p, _save, ft.Icons.SAVE_ROUNDED),
                ui.ghost_button("Generate PDF report", p, _export,
                                ft.Icons.PICTURE_AS_PDF_ROUNDED),
            ],
        ),
    ]
    if state.ui.get("last_pdf"):
        form_controls.append(
            ui.text(f"PDF saved to: {state.ui['last_pdf']}", p, 11, color=p.success,
                    selectable=True)
        )
    form_card = ui.card(
        p, ft.Column(spacing=12, controls=form_controls), "Add evidence",
        "Pre-filled from a finding — review and save" if draft
        else "Notes are timestamped and included in the PDF report", expand=2,
    )

    by_type = Counter(i["type"] for i in items)
    segments = [(t, by_type.get(t, 0), type_colors[t]) for t in EVIDENCE_TYPES]
    mix_card = ui.card(
        p,
        ft.Column(
            spacing=14,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ui.chart(donut(segments, p, str(len(items)), "notes", 170),
                         width=170, height=170),
                ui.value_legend([(n, c, str(v)) for n, v, c in segments], p),
            ],
        ),
        "Evidence mix",
        expand=1,
    )

    stamps = (
        [i["created_at"] for i in items]
        + [h["scanned_at"] for h in history]
        + [r["run_at"] for r in runs]
    )
    activity = ui.card(
        p,
        ft.Column(
            spacing=8,
            controls=[
                ui.chart(
                    calendar_heatmap(
                        analytics.activity_by_day(stamps), p, p.accent,
                        datetime.now(timezone.utc).date(), 52, 1080,
                    )
                ),
                ui.note("Scans, test runs and evidence notes per day (UTC).", p),
            ],
        ),
        "Investigation activity",
        "Last 52 weeks",
    )

    def _confirm_delete(entry: dict) -> None:
        def _delete(_e: ft.ControlEvent) -> None:
            state.page.close(dialog)
            state.db.delete_evidence(entry["id"])
            show_snackbar(state.page, "Evidence entry deleted.", p)
            state.on_refresh()

        dialog = ft.AlertDialog(
            modal=True,
            bgcolor=p.bg_card,
            title=ui.text("Delete evidence?", p, 18, bold=True),
            content=ui.text(entry["title"], p, 13, muted=True),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _e: state.page.close(dialog)),
                ft.ElevatedButton("Delete", bgcolor=p.critical, color="#FFFFFF",
                                  on_click=_delete),
            ],
        )
        state.page.open(dialog)

    timeline: list[ft.Control] = []
    for entry in items:
        color = type_colors.get(entry["type"], p.accent)
        timeline.append(
            ft.Container(
                padding=ft.padding.only(left=14, top=4, bottom=4),
                border=ft.border.only(left=ft.BorderSide(3, color)),
                content=ft.Column(
                    spacing=6,
                    controls=[
                        ft.Row(
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ui.pill(entry["type"], color, p),
                                ui.line_text(entry["title"], p, size=13, bold=True,
                                             expand=True),
                                ui.text(analytics.short_time(entry["created_at"]), p, 11,
                                        muted=True),
                                ft.IconButton(
                                    icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                                    icon_size=17,
                                    icon_color=p.text_secondary,
                                    tooltip="Delete evidence note",
                                    on_click=lambda _e, x=entry: _confirm_delete(x),
                                ),
                            ],
                        ),
                        ui.text(entry["content"], p, selectable=True),
                    ],
                ),
            )
        )
    timeline_card = ui.card(
        p,
        ft.Column(
            spacing=14,
            controls=timeline
            or [ui.text("No evidence saved for this project yet.", p, muted=True)],
        ),
        f"Evidence timeline ({len(items)})",
        "Newest first",
    )

    return ui.page_column([flow, ui.row(form_card, mix_card), timeline_card, activity])


def _saved_reports(project_name: str) -> list[str]:
    """PDF files previously exported for this project name."""
    import re

    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", project_name.strip()).strip("_")[:48] or "project"
    pattern = re.compile(rf"proofstack_{re.escape(slug)}_\d{{8}}_\d{{6}}\.pdf$")
    if not DEFAULT_EXPORT_DIR.is_dir():
        return []
    return sorted(f.name for f in DEFAULT_EXPORT_DIR.iterdir() if pattern.match(f.name))
