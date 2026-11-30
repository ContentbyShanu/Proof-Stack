"""Screen F: Risk Center — risk flow, hotspots and finding triage."""

from __future__ import annotations

import csv
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import flet as ft

from app.charts import donut, heatmap, sankey
from app.components import ui
from app.engine import analytics
from app.engine.risk_analyzer import analyze_risks
from app.navigation import AppState
from app.screens.common import no_project
from app.theme import severity_color, show_snackbar

PAGE_SIZE = 25
EXPORT_DIR = Path("exports")


def build_risk_center_screen(state: AppState) -> ft.Control:
    """Prioritized static findings with filters and drill-down."""
    p = state.palette
    projects = state.db.list_projects()
    if not projects:
        return no_project(state, ft.Icons.SHIELD_ROUNDED, "Add a project to triage its risks.")
    selected = state.get_selected_project()
    view = state.ui.setdefault(
        "risk", {"scope": "all", "severity": "all", "search": "", "limit": PAGE_SIZE,
                 "open": None}
    )
    scoped = view["scope"] == "project" and selected
    findings = state.db.list_findings(project_id=selected["id"] if scoped else None)
    summary = analyze_risks(findings)
    counts = summary.severity_counts
    level_color = {
        "critical": p.critical, "high": p.high, "moderate": p.medium, "low": p.success,
    }.get(summary.overall_risk.lower(), p.text_secondary)
    domain_color = {
        "Security": p.series[6], "Reliability": p.series[0], "Maintainability": p.series[2],
    }

    def _set(**changes) -> None:
        view.update(changes)
        state.on_refresh()

    scope_row = ft.Row(
        spacing=10,
        wrap=True,
        controls=[
            ui.chip("All projects", not scoped, p, lambda: _set(scope="all")),
            ui.chip(
                f"Only {selected['name']}" if selected else "Active project",
                bool(scoped), p, lambda: _set(scope="project"),
            ),
        ],
    )

    banner = ft.Container(
        padding=ft.padding.all(18),
        border_radius=16,
        border=ft.border.all(1, ui.tint(level_color, p, 0.55)),
        gradient=ft.LinearGradient(
            begin=ft.alignment.center_left,
            end=ft.alignment.center_right,
            colors=[ui.tint(level_color, p, 0.16), p.bg_card],
        ),
        content=ft.Row(
            spacing=16,
            controls=[
                ui.icon_tile(ft.Icons.SHIELD_ROUNDED, level_color, p, 52),
                ft.Column(
                    expand=True,
                    spacing=4,
                    controls=[
                        ui.text(f"Overall risk: {summary.overall_risk}", p, 20, bold=True),
                        ui.text(summary.risk_rationale, p, 12, muted=True),
                    ],
                ),
                ui.pill(f"{summary.total_findings} findings", level_color, p),
            ],
        ),
    )

    severity_cards: list[ft.Control] = []
    captions = {
        "critical": "Immediate triage", "high": "Fix before release",
        "medium": "Plan remediation", "low": "Maintainability",
    }
    for sev in ui.SEVERITIES:
        color = severity_color(sev, p)
        active = view["severity"] == sev
        severity_cards.append(
            ft.Container(
                expand=1,
                padding=ft.padding.all(16),
                border_radius=14,
                bgcolor=ui.tint(color, p, 0.2) if active else p.bg_card,
                border=ft.border.all(2 if active else 1, color if active else p.border),
                ink=True,
                on_click=lambda _e, s=sev, on=active: _set(
                    severity="all" if on else s, limit=PAGE_SIZE
                ),
                content=ft.Column(
                    spacing=4,
                    controls=[
                        ft.Row(
                            spacing=8,
                            controls=[
                                ft.Container(width=10, height=10, border_radius=3,
                                             bgcolor=color),
                                ui.text(sev.capitalize(), p, muted=True),
                            ],
                        ),
                        ui.text(str(counts[sev]), p, 28, bold=True),
                        ui.line_text(
                            "Filtering — click to clear" if active else captions[sev],
                            p, size=11, muted=True,
                        ),
                    ],
                ),
            )
        )

    controls: list[ft.Control] = [scope_row, banner, ui.row(*severity_cards, spacing=14)]
    if not findings:
        controls.append(
            ui.empty_state(
                p, ft.Icons.VERIFIED_USER_ROUNDED, "No findings",
                "Nothing stored for this scope. Run a scan from the Projects screen. "
                "A clean static scan does not prove the code is secure.",
            )
        )
        return ui.page_column(controls)

    controls.append(_flow_card(state, findings, domain_color))
    controls.append(_hotspot_row(state, findings, domain_color))
    controls.append(_triage_card(state, view, summary.prioritized_findings, _set))
    return ui.page_column(controls)


def _flow_card(state: AppState, findings: list[dict], domain_color) -> ft.Control:
    """Sankey: severity -> quality domain -> rule."""
    p = state.palette
    rule_counts = Counter(f["rule"] for f in findings)
    kept = {r for r, _ in rule_counts.most_common(8)}

    first: Counter = Counter()
    second: Counter = Counter()
    for item in findings:
        severity = str(item["severity"]).capitalize()
        domain = analytics.rule_domain(item["rule"])
        rule = analytics.rule_label(item["rule"]) if item["rule"] in kept else "Other rules"
        first[(severity, domain)] += 1
        second[(domain, rule)] += 1
    severities = [
        (s.capitalize(), severity_color(s, p))
        for s in ui.SEVERITIES
        if any(a == s.capitalize() for a, _ in first)
    ]
    domains = [(d, domain_color[d]) for d in analytics.DOMAINS if any(b == d for _, b in first)]
    domain_rank = {d: i for i, (d, _) in enumerate(domains)}
    rule_nodes: list[tuple[str, str]] = []
    for domain, rule in sorted(second, key=lambda k: (domain_rank[k[0]], -second[k], k[1])):
        if all(rule != name for name, _ in rule_nodes):
            rule_nodes.append((rule, domain_color[domain]))
    links = [(0, a, b, v) for (a, b), v in first.items()]
    links += [(1, a, b, v) for (a, b), v in second.items()]
    height = max(280, 40 * len(rule_nodes) + 40)
    image = sankey(
        [severities, domains, rule_nodes], links, p,
        ["SEVERITY", "DOMAIN", "RULE"], 1080, height,
    )
    return ui.card(
        p, ui.chart(image), "Risk flow",
        "How findings split from severity to domain to rule",
    )


def _hotspot_row(state: AppState, findings: list[dict], domain_color) -> ft.Control:
    p = state.palette
    files = analytics.risky_files(findings)[:10]
    multi = len({f["project"] for f in files}) > 1
    labels = [f"{f['project']}/{f['file']}" if multi else f["file"] for f in files]
    heat = ui.card(
        p,
        ui.chart(
            heatmap(
                labels,
                [s.capitalize() for s in ui.SEVERITIES],
                [[f[s] for s in ui.SEVERITIES] for f in files],
                [severity_color(s, p) for s in ui.SEVERITIES],
                p, width=660, label_width=270,
            )
        ),
        "Hotspot heatmap",
        "Files with the heaviest findings",
        expand=2,
    )
    domain_counts = Counter(analytics.rule_domain(f["rule"]) for f in findings)
    segments = [(d, domain_counts.get(d, 0), domain_color[d]) for d in analytics.DOMAINS]
    domains = ui.card(
        p,
        ft.Column(
            spacing=14,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ui.chart(donut(segments, p, str(len(findings)), "findings", 180),
                         width=180, height=180),
                ui.value_legend([(n, c, str(v)) for n, v, c in segments], p),
            ],
        ),
        "By domain",
        expand=1,
    )
    return ui.row(heat, domains)


def _triage_card(state: AppState, view: dict, items, apply_filters) -> ft.Control:
    """Searchable list. Click a finding to see why it matters and what to do."""
    p = state.palette
    holder = ft.Column(spacing=8)

    def _matches() -> list:
        query = view["search"].strip().lower()
        return [
            f for f in items
            if (view["severity"] == "all" or f.severity == view["severity"])
            and (
                not query
                or query in f"{f.rule} {f.title} {f.file_path} {f.project_name}".lower()
            )
        ]

    def _toggle(finding_id: int) -> None:
        view["open"] = None if view["open"] == finding_id else finding_id
        _fill()
        state.page.update()

    def _to_evidence(f) -> None:
        state.select_project(f.project_id)
        state.ui["evidence_draft"] = {
            "project_id": f.project_id,
            "title": f"{f.rule}: {f.title}"[:120],
            "type": "Observation",
            "content": f"{f.file_path}:{f.line_number}\n{f.description}\n"
                       f"Guidance: {f.remediation}",
        }
        state.on_navigate("evidence_center")

    def _impact(f) -> None:
        state.select_project(f.project_id)
        state.ui[f"impact:{f.project_id}"] = f.file_path
        state.on_navigate("impact_analysis")

    def _more() -> None:
        view["limit"] += PAGE_SIZE
        _fill()
        state.page.update()

    def _fill() -> None:
        matches = _matches()
        rows: list[ft.Control] = []
        for f in matches[: view["limit"]]:
            opened = view["open"] == f.id
            body: list[ft.Control] = [
                ft.Row(
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Container(
                            width=90,
                            content=ft.Row(controls=[ui.severity_pill(f.severity, p)]),
                        ),
                        ft.Column(
                            expand=True,
                            spacing=2,
                            controls=[
                                ui.line_text(f.title, p, size=13, bold=True),
                                ui.line_text(
                                    f"{f.project_name}  •  {f.file_path}:{f.line_number}",
                                    p, size=11, muted=True,
                                ),
                            ],
                        ),
                        ui.text(f.rule, p, 11, muted=True),
                        ui.pill(f"P{f.priority_score}", p.info, p),
                    ],
                )
            ]
            if opened:
                body += [
                    ft.Divider(height=1, color=p.border),
                    ui.text(f.category_label, p, 11, muted=True, bold=True),
                    ui.text(f.description, p, selectable=True),
                    ui.text(f"Why it matters: {f.why_it_matters}", p),
                    ui.text(f"What to do: {f.remediation}", p, color=p.success),
                    ft.Row(
                        spacing=10,
                        controls=[
                            ui.primary_button(
                                "Add to evidence", p,
                                lambda _e, x=f: _to_evidence(x), ft.Icons.NOTE_ADD_ROUNDED,
                            ),
                            ui.ghost_button(
                                "Blast radius of this file", p,
                                lambda _e, x=f: _impact(x), ft.Icons.TRACK_CHANGES_ROUNDED,
                            ),
                        ],
                    ),
                ]
            rows.append(
                ui.list_row(
                    p, ft.Column(spacing=8, controls=body),
                    on_click=lambda _e, i=f.id: _toggle(i), highlight=opened,
                )
            )
        if not rows:
            rows.append(ui.text("No findings match these filters.", p, muted=True))
        elif len(matches) > view["limit"]:
            rows.append(
                ui.ghost_button(
                    f"Show more ({len(matches) - view['limit']} left)", p,
                    lambda _e: _more(),
                )
            )
        holder.controls = rows

    def _on_search(event: ft.ControlEvent) -> None:
        view["search"] = event.control.value or ""
        view["limit"] = PAGE_SIZE
        _fill()
        state.page.update()

    def _export(_e: ft.ControlEvent) -> None:
        try:
            EXPORT_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            path = (EXPORT_DIR / f"findings_{stamp}.csv").resolve()
            with path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["project", "severity", "rule", "title", "file", "line",
                                 "priority", "remediation"])
                for f in _matches():
                    writer.writerow([_cell(v) for v in (
                        f.project_name, f.severity, f.rule, f.title, f.file_path,
                        f.line_number, f.priority_score, f.remediation)])
            show_snackbar(state.page, f"CSV saved to {path}", p)
        except OSError as exc:
            show_snackbar(state.page, f"CSV export failed: {exc}", p, is_error=True)

    search = ui.field(
        p, "Search rule, title, file or project", value=view["search"], expand=True,
        on_change=_on_search,
    )
    chips = [
        ui.chip(
            label.capitalize(), view["severity"] == label, p,
            lambda s=label: apply_filters(severity=s, limit=PAGE_SIZE),
        )
        for label in ("all", *ui.SEVERITIES)
    ]
    _fill()
    return ui.card(
        p,
        ft.Column(
            spacing=12,
            controls=[
                ft.Row(
                    spacing=10,
                    controls=[search, ui.ghost_button(
                        "Export CSV", p, _export, ft.Icons.DOWNLOAD_ROUNDED)],
                ),
                ft.Row(spacing=8, wrap=True, controls=chips),
                holder,
            ],
        ),
        "Triage queue",
        "Sorted by priority. Click a finding to open it.",
    )


def _cell(value) -> str:
    """Stop spreadsheet apps from treating exported text as a formula."""
    text = str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@")) else text
