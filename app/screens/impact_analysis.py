"""Screen E: Impact Analysis — blast radius of changing a Python file."""

from __future__ import annotations

import flet as ft

from app.charts import blast_radius, gauge_ring, heatmap
from app.components import ui
from app.engine import analytics
from app.engine.impact_analyzer import analyze_file_impact
from app.navigation import AppState
from app.screens.common import load_report, no_project
from app.theme import impact_color, show_snackbar


def build_impact_analysis_screen(state: AppState) -> ft.Control:
    """Reverse-dependency analysis on the real import graph."""
    p = state.palette
    project = state.get_selected_project()
    if not project:
        return no_project(
            state, ft.Icons.TRACK_CHANGES_ROUNDED, "Add a project to check change impact."
        )
    report, error = load_report(state, project, ft.Icons.TRACK_CHANGES_ROUNDED)
    if report is None:
        return error
    files = sorted(report.file_to_module)
    if not files:
        return ui.page_column(
            [ui.empty_state(p, ft.Icons.TRACK_CHANGES_ROUNDED, "No Python files",
                            "There is nothing to analyze in this folder.")]
        )

    findings = state.db.list_findings(project_id=project["id"])
    ranking = analytics.impact_ranking(report, findings)
    key = f"impact:{project['id']}"
    chosen = state.ui.get(key)
    if chosen not in report.file_to_module:
        chosen = ranking[0]["file"] if ranking else files[0]

    result_holder = ft.Column(spacing=16)
    file_dropdown = ui.dropdown(
        p, "Changed file", [(f, f) for f in files], chosen, 380
    )
    manual = ui.field(
        p, "Or type a file / module", hint_text="package/module.py or package.module",
        expand=True,
    )

    def _analyze(target: str) -> bool:
        try:
            impact = analyze_file_impact(report, target)
        except Exception as exc:
            show_snackbar(state.page, str(exc), p, is_error=True)
            return False
        state.ui[key] = impact.target_file
        file_dropdown.value = impact.target_file
        result_holder.controls = _result(state, project, report, impact)
        return True

    def _show(target: str) -> None:
        if _analyze(target):
            state.page.update()

    def _on_file(event: ft.ControlEvent) -> None:
        if event.control.value:
            manual.value = ""
            _show(event.control.value)

    file_dropdown.on_change = _on_file
    manual.on_submit = lambda _e: _show(manual.value or "")

    selector = ui.card(
        p,
        ft.Row(
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                file_dropdown,
                manual,
                ui.primary_button(
                    "Analyze impact", p,
                    lambda _e: _show((manual.value or "").strip() or file_dropdown.value or ""),
                    ft.Icons.TRACK_CHANGES_ROUNDED,
                ),
            ],
        ),
        "Choose the file you plan to change",
        "The most depended-on file is selected for you.",
    )
    _analyze(chosen)

    ranking_card = None if not ranking else ui.card(
        p,
        ft.Column(
            spacing=10,
            controls=[
                ui.chart(
                    heatmap(
                        [r["file"] for r in ranking],
                        ["Direct importers", "Total affected", "Findings"],
                        [[r["direct"], r["affected"], r["findings"]] for r in ranking],
                        [p.high, p.critical, p.info],
                        p, width=1080, label_width=320,
                    )
                ),
                ft.Row(
                    spacing=8,
                    wrap=True,
                    controls=[
                        ui.chip(
                            r["file"].split("/")[-1], False, p,
                            lambda f=r["file"]: _show(f),
                        )
                        for r in ranking[:8]
                    ],
                ),
            ],
        ),
        "Change-risk heatmap",
        "Riskiest files to change. Click a file name below to analyze it.",
    )

    cards = [selector, result_holder, ranking_card]
    return ui.page_column([c for c in cards if c is not None])


def _result(state: AppState, project: dict, report, impact) -> list[ft.Control]:
    p = state.palette
    color = impact_color(impact.impact_level, p)
    share = round(impact.blast_ratio * 100, 1)

    def _save(_e: ft.ControlEvent) -> None:
        affected = ", ".join(m.module_name for m in impact.affected_modules[:25]) or "none"
        state.ui["evidence_draft"] = {
            "project_id": project["id"],
            "title": f"Impact check: {impact.target_file} ({impact.impact_level})",
            "type": "Observation",
            "content": f"{impact.explanation}\nAffected modules: {affected}",
        }
        state.on_navigate("evidence_center")

    banner = ft.Container(
        padding=ft.padding.all(18),
        border_radius=16,
        border=ft.border.all(1, ui.tint(color, p, 0.55)),
        gradient=ft.LinearGradient(
            begin=ft.alignment.center_left,
            end=ft.alignment.center_right,
            colors=[ui.tint(color, p, 0.16), p.bg_card],
        ),
        content=ft.Row(
            spacing=18,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ui.chart(
                    gauge_ring(share, color, p, "% AFFECTED", 120), width=120, height=120
                ),
                ft.Column(
                    expand=True,
                    spacing=8,
                    controls=[
                        ft.Row(controls=[ui.pill(f"{impact.impact_level} impact", color, p)]),
                        ui.text(impact.target_module, p, 20, bold=True),
                        ui.text(impact.explanation, p, 12, muted=True),
                    ],
                ),
                ui.ghost_button("Save as evidence", p, _save, ft.Icons.SAVE_ROUNDED),
            ],
        ),
    )

    kpis = ui.row(
        ui.kpi(p, "Affected modules", str(impact.total_affected),
               f"Out of {impact.total_modules} modules", color,
               ft.Icons.TRACK_CHANGES_ROUNDED),
        ui.kpi(p, "Direct importers", str(impact.direct_count), "1 step away",
               p.high, ft.Icons.CALL_RECEIVED_ROUNDED),
        ui.kpi(p, "Transitive", str(impact.transitive_count), "2 or more steps away",
               p.medium, ft.Icons.HUB_ROUNDED),
        ui.kpi(p, "In a cycle", "Yes" if impact.in_circular_dependency else "No",
               "Circular dependency membership",
               p.critical if impact.in_circular_dependency else p.success,
               ft.Icons.LOOP_ROUNDED),
        spacing=14,
    )

    rings: dict[int, list[str]] = {}
    for module in impact.affected_modules:
        rings.setdefault(module.hop_distance, []).append(module.module_name)
    involved = {impact.target_module} | {m.module_name for m in impact.affected_modules}
    edges = [(a, b) for a, b in report.relationships if a in involved and b in involved]
    graph_controls: list[ft.Control] = [
        ui.chart(blast_radius(impact.target_module, rings, edges, p, 680, 460))
    ]
    if rings:
        palette_by_ring = [p.critical, p.high, p.medium, p.low]
        graph_controls.append(
            ui.legend(
                [("Changed module", p.accent)]
                + [(f"Hop {h}", palette_by_ring[i % 4]) for i, h in enumerate(sorted(rings)[:4])],
                p,
            )
        )
    else:
        graph_controls.append(
            ui.note("No other module imports this one, so a change stays local.", p)
        )

    tests = [m for m in impact.affected_modules if analytics.is_test_path(m.file_path)]
    test_rows: list[ft.Control] = [
        ft.Row(
            spacing=8,
            controls=[
                ft.Icon(ft.Icons.SCIENCE_ROUNDED, size=15, color=p.success),
                ui.line_text(m.file_path, p, expand=True),
                ui.text(f"hop {m.hop_distance}", p, 10, muted=True),
            ],
        )
        for m in tests[:10]
    ] or [ui.text("No test file imports this code, directly or indirectly.", p,
                  color=p.high)]

    side = ft.Column(
        expand=2,
        spacing=16,
        controls=[
            ui.card(
                p,
                ui.bar_list(
                    [(f"Hop {h}", len(rings[h])) for h in sorted(rings)], p, color,
                    "Nothing else is affected.",
                ),
                "Impact by distance",
            ),
            ui.card(
                p,
                ft.Column(
                    spacing=10,
                    controls=[
                        *test_rows,
                        ui.ghost_button(
                            "Open Testing", p, lambda _e: state.on_navigate("testing"),
                            ft.Icons.PLAY_ARROW_ROUNDED,
                        ),
                    ],
                ),
                "Tests to run",
                "Test files inside the blast radius",
            ),
        ],
    )
    graph_row = ui.row(
        ui.card(p, ft.Column(spacing=10, controls=graph_controls), "Blast radius map",
                "Impact spreads outward from the changed module", expand=3),
        side,
    )

    rows: list[ft.Control] = [
        ft.Row(
            spacing=12,
            controls=[
                ui.line_text(m.module_name, p, bold=True, expand=3),
                ui.line_text(m.file_path, p, muted=True, expand=3),
                ft.Container(
                    width=150,
                    content=ft.Row(
                        controls=[
                            ui.pill(
                                "Direct" if m.hop_distance == 1 else f"{m.hop_distance} hops",
                                p.high if m.hop_distance == 1 else p.medium, p,
                            )
                        ]
                    ),
                ),
            ],
        )
        for m in impact.affected_modules[:60]
    ] or [ui.text("No affected modules.", p, muted=True)]
    if impact.total_affected > 60:
        rows.append(ui.note(f"Showing 60 of {impact.total_affected}.", p))

    table = ui.card(
        p,
        ft.Column(
            spacing=9,
            controls=[
                *rows,
                ui.note(
                    "Low: 0 affected, or up to 2 and under 15% of peers. High: 7 or more, "
                    "over 35% of peers, or in a cycle with 3 or more. Otherwise Medium.", p,
                ),
            ],
        ),
        f"Affected modules ({impact.total_affected})",
    )
    return [banner, kpis, graph_row, table]
