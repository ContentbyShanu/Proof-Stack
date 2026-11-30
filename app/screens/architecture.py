"""Screen C: Architecture — interactive dependency graph and layered flow."""

from __future__ import annotations

import flet as ft

from app.charts import force_layout, layered_flow, network_graph
from app.components import ui
from app.engine import analytics
from app.navigation import AppState
from app.screens.common import load_report, no_project
from app.theme import severity_color

NONE_KEY = "__none__"


def build_architecture_screen(state: AppState) -> ft.Control:
    """Dependency graph built live from the project's real import statements."""
    p = state.palette
    project = state.get_selected_project()
    if not project:
        return no_project(
            state, ft.Icons.HUB_ROUNDED, "Add a project to see its dependency graph."
        )
    report, error = load_report(state, project, ft.Icons.HUB_ROUNDED)
    if report is None:
        return error
    if not report.total_modules:
        return ui.page_column(
            [ui.empty_state(p, ft.Icons.HUB_ROUNDED, "No Python modules",
                            "This folder has no Python files to graph.")]
        )

    findings = state.db.list_findings(project_id=project["id"])
    findings_by_file: dict[str, list[dict]] = {}
    for item in findings:
        findings_by_file.setdefault(item["file_path"], []).append(item)

    key = f"arch:{project['id']}"
    view = state.ui.setdefault(key, {"mode": "network", "focus": None, "tests": True})
    if view["focus"] not in report.module_to_file:
        view["focus"] = None

    packages = {
        m: analytics.package_of(m, f) for m, f in report.module_to_file.items()
    }
    sizes: dict[str, int] = {}
    for module, package in packages.items():
        if not report.module_to_file[module].endswith("__init__.py"):
            sizes[package] = sizes.get(package, 0) + 1
    ordered_packages = sorted(sizes, key=lambda n: (-sizes[n], n))
    package_color = {
        name: p.series[i] if i < len(p.series) else p.text_secondary
        for i, name in enumerate(ordered_packages)
    }
    colors = {m: package_color.get(pk, p.text_secondary) for m, pk in packages.items()}
    cycle_edges = {
        (cycle[i], cycle[(i + 1) % len(cycle)])
        for cycle in report.circular_dependencies
        for i in range(len(cycle))
    }

    graph_holder = ft.Column(spacing=10)
    panel_holder = ft.Column(spacing=12)

    def _render_graph() -> None:
        nodes, edges, hidden = analytics.graph_view(
            report, hide_tests=not view["tests"], focus=view["focus"]
        )
        focus = view["focus"] if view["focus"] in nodes else None
        if view["mode"] == "network":
            image = network_graph(
                force_layout(nodes, edges), edges, colors, p, selected=focus,
                cycle_edges=cycle_edges, width=760, height=520,
            )
            hint = "Arrows point from a module to what it imports. Bigger circle = imported more."
        else:
            columns = analytics.layer_columns(nodes, edges)
            titles = ["Entry points"] + [f"Layer {i + 1}" for i in range(1, len(columns))]
            if len(columns) > 1:
                titles[-1] = "Foundations"
            image = layered_flow(
                columns, edges, colors, p, selected=focus, width=760, height=520,
                column_titles=titles,
            )
            hint = "Reads left to right: modules on the left import modules on the right."
        keys = [(name, package_color[name]) for name in ordered_packages[:8]]
        if focus:
            keys += [("imports the focus", p.high), ("imported by the focus", p.low)]
        elif cycle_edges and view["mode"] == "network":
            keys.append(("circular import", p.critical))
        controls: list[ft.Control] = [
            ui.chart(image),
            ui.legend(keys, p),
            ui.note(
                hint + (f"  {hidden} less-connected module(s) hidden." if hidden else ""), p
            ),
        ]
        if not report.relationships:
            controls.append(
                ui.note("No internal imports were found, so there are no lines to draw.", p)
            )
        graph_holder.controls = controls

    def _module_row(module: str) -> ft.Control:
        return ui.list_row(
            p,
            ft.Row(
                spacing=8,
                controls=[
                    ft.Container(width=9, height=9, border_radius=5, bgcolor=colors[module]),
                    ui.line_text(module, p, expand=True),
                    ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, size=16, color=p.text_secondary),
                ],
            ),
            on_click=lambda _e, m=module: _focus(m),
        )

    def _module_list(title: str, modules: list[str]) -> list[ft.Control]:
        result: list[ft.Control] = [ui.text(f"{title} ({len(modules)})", p, 11, muted=True, bold=True)]
        result += [_module_row(m) for m in modules[:7]] or [ui.note("None", p)]
        if len(modules) > 7:
            result.append(ui.note(f"+{len(modules) - 7} more", p))
        return result

    def _blast(module: str) -> None:
        state.ui[f"impact:{project['id']}"] = report.module_to_file[module]
        state.on_navigate("impact_analysis")

    def _render_panel() -> None:
        module = view["focus"]
        if not module:
            controls: list[ft.Control] = [
                ui.text("Inspector", p, 14, bold=True),
                ui.note("Pick a module here or in the Focus list to highlight its links.", p),
                ui.text("Most imported modules", p, 11, muted=True, bold=True),
            ]
            controls += [_module_row(m) for m, _ in report.hot_modules[:9]] or [
                ui.note("No module is imported by another one.", p)
            ]
        else:
            file_path = report.module_to_file[module]
            importers = sorted(report.graph.predecessors(module))
            imports = sorted(report.graph.successors(module))
            own = findings_by_file.get(file_path, [])
            controls = [
                ui.text(module, p, 15, bold=True),
                ui.note(file_path, p),
                ft.Row(
                    spacing=6,
                    wrap=True,
                    controls=[
                        ui.pill(f"{len(importers)} importers", p.high, p),
                        ui.pill(f"{len(imports)} imports", p.low, p),
                        ui.pill(f"{len(own)} findings", p.critical if own else p.success, p),
                    ],
                ),
                ui.primary_button(
                    "Check blast radius", p, lambda _e: _blast(module),
                    ft.Icons.TRACK_CHANGES_ROUNDED,
                ),
                *_module_list("Imported by", importers),
                *_module_list("Imports", imports),
            ]
            if own:
                controls.append(ui.text("Findings in this file", p, 11, muted=True, bold=True))
                controls += [
                    ft.Row(
                        spacing=8,
                        controls=[
                            ft.Container(width=9, height=9, border_radius=3,
                                         bgcolor=severity_color(f["severity"], p)),
                            ui.line_text(f"L{f['line_number']}  {f['title']}", p, expand=True),
                        ],
                    )
                    for f in own[:5]
                ]
            controls.append(
                ui.ghost_button("Clear focus", p, lambda _e: _focus(None))
            )
        panel_holder.controls = controls

    focus_dropdown = ui.dropdown(
        p,
        "Focus module",
        [(NONE_KEY, "— show everything —")]
        + [(m, m) for m in sorted(report.module_to_file)],
        view["focus"] or NONE_KEY,
        290,
    )

    def _focus(module: str | None) -> None:
        view["focus"] = module
        focus_dropdown.value = module or NONE_KEY
        _render_graph()
        _render_panel()
        state.page.update()

    focus_dropdown.on_change = lambda e: _focus(
        None if e.control.value in (None, NONE_KEY) else e.control.value
    )

    def _set(name: str, value) -> None:
        view[name] = value
        state.on_refresh()

    toolbar = ft.Row(
        spacing=10,
        wrap=True,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ui.chip("Network graph", view["mode"] == "network", p,
                    lambda: _set("mode", "network")),
            ui.chip("Layered flow", view["mode"] == "flow", p, lambda: _set("mode", "flow")),
            ui.chip("Show test modules", view["tests"], p,
                    lambda: _set("tests", not view["tests"]), p.low),
            focus_dropdown,
        ],
    )

    _render_graph()
    _render_panel()

    cycles = report.circular_dependencies
    kpis = ui.row(
        ui.kpi(p, "Modules", str(report.total_modules), "Python modules parsed",
               p.accent, ft.Icons.CODE_ROUNDED),
        ui.kpi(p, "Dependencies", str(report.total_edges), "Internal import links",
               p.info, ft.Icons.ACCOUNT_TREE_ROUNDED),
        ui.kpi(p, "Circular imports", str(len(cycles)),
               "Needs refactoring" if cycles else "None detected",
               p.critical if cycles else p.success, ft.Icons.LOOP_ROUNDED),
        ui.kpi(p, "Isolated modules", str(len(report.isolated_modules)),
               "No internal imports either way", p.medium,
               ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED),
        spacing=14,
    )

    graph_row = ui.row(
        ui.card(p, graph_holder, expand=3, padding=14),
        ui.card(p, panel_holder, expand=1, padding=14),
    )

    # ---------------- hot modules, cycles, relationships ----------------
    cycle_controls: list[ft.Control] = [
        ft.Container(
            padding=ft.padding.all(10),
            border_radius=9,
            bgcolor=p.danger_bg,
            border=ft.border.all(1, p.critical),
            content=ui.text("  →  ".join(c + [c[0]]), p, selectable=True),
        )
        for c in cycles[:10]
    ] or [
        ft.Row(
            spacing=8,
            controls=[
                ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, size=18, color=p.success),
                ui.text("No circular internal dependencies.", p, muted=True),
            ],
        )
    ]

    relation_list = ft.Column(spacing=6)

    def _fill_relations(query: str) -> None:
        matches = [
            (a, b) for a, b in report.relationships
            if not query or query in a.lower() or query in b.lower()
        ]
        relation_list.controls = [
            ft.Row(
                spacing=10,
                controls=[
                    ui.line_text(a, p, expand=1),
                    ft.Icon(ft.Icons.ARROW_FORWARD_ROUNDED, size=14, color=p.accent),
                    ui.line_text(b, p, expand=1),
                ],
            )
            for a, b in matches[:30]
        ] or [ui.note("No matching relationships.", p)]
        if len(matches) > 30:
            relation_list.controls.append(ui.note(f"Showing 30 of {len(matches)}.", p))

    def _on_filter(event: ft.ControlEvent) -> None:
        _fill_relations((event.control.value or "").strip().lower())
        state.page.update()

    _fill_relations("")
    filter_field = ui.field(p, "Filter by module", width=240, on_change=_on_filter)

    details = ui.row(
        ft.Column(
            expand=1,
            spacing=16,
            controls=[
                ui.card(p, ui.bar_list(report.hot_modules[:8], p,
                                       empty="No incoming dependencies.", on_click=_focus),
                        "Load-bearing modules", "Imported by the most modules"),
                ui.card(p, ft.Column(spacing=8, controls=cycle_controls),
                        "Circular dependencies", "Cycles make changes riskier"),
            ],
        ),
        ft.Column(
            expand=1,
            controls=[
                ui.card(p, relation_list, "Import relationships",
                        "Parsed from the Python AST", trailing=filter_field)
            ],
        ),
    )

    return ui.page_column([kpis, toolbar, graph_row, details])
