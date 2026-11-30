"""ReportLab PDF reliability report exporter for ProofStack."""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from pathlib import Path
import re
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app import APP_NAME, APP_SUBTITLE, APP_VERSION
from app.engine.reliability import calculate_reliability_score
from app.engine.risk_analyzer import analyze_risks

DEFAULT_EXPORT_DIR = Path("exports")


def _safe_filename(project_name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", project_name.strip()).strip("_")
    slug = slug[:48] or "project"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return f"proofstack_{slug}_{stamp}.pdf"


def _resolve_output_path(
    project_name: str, output_path: str | Path | None = None
) -> Path:
    if output_path is None:
        DEFAULT_EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        return (DEFAULT_EXPORT_DIR / _safe_filename(project_name)).resolve()

    target = Path(output_path).expanduser()
    if target.is_dir():
        target.mkdir(parents=True, exist_ok=True)
        return (target / _safe_filename(project_name)).resolve()

    if target.suffix.lower() != ".pdf":
        target = target.with_suffix(".pdf")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target.resolve()


def generate_reliability_pdf(
    project: dict[str, Any],
    findings: list[dict[str, Any]],
    evidence_items: list[dict[str, Any]],
    output_path: str | Path | None = None,
) -> Path:
    """Generate a professional reliability investigation PDF using ReportLab.

    Never dumps raw sensitive source code; includes only structured metadata,
    rule findings, reliability score, and user-recorded investigation evidence.
    """
    pdf_path = _resolve_output_path(str(project.get("name", "project")), output_path)
    reliability = calculate_reliability_score(findings, project_count=1)
    risk = analyze_risks(findings)

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"{APP_NAME} Reliability Report - {project.get('name', '')}",
        author=f"{APP_NAME} v{APP_VERSION}",
    )

    styles = getSampleStyleSheet()
    ink_dark = colors.HexColor("#14161B")
    gold = colors.HexColor("#9E7B37")
    muted = colors.HexColor("#5B606B")
    surface = colors.HexColor("#F5F4F0")
    border_col = colors.HexColor("#D6D3CB")

    title_style = ParagraphStyle(
        "PSTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=19,
        leading=23,
        textColor=ink_dark,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "PSSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        textColor=muted,
        spaceAfter=10,
    )
    h2_style = ParagraphStyle(
        "PSH2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12.5,
        leading=16,
        textColor=ink_dark,
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "PSBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=ink_dark,
    )
    cell_style = ParagraphStyle(
        "PSCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11.5,
        textColor=ink_dark,
    )
    note_style = ParagraphStyle(
        "PSNote",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=8,
        leading=11,
        textColor=muted,
        spaceBefore=12,
    )

    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    story: list[Any] = []

    story.append(Paragraph(f"{APP_NAME} — {APP_SUBTITLE}", title_style))
    story.append(
        Paragraph(
            f"Reliability Investigation Report  |  Generated: {generated_at}  |  Version {APP_VERSION}",
            subtitle_style,
        )
    )
    story.append(HRFlowable(width="100%", thickness=1.5, color=gold, spaceAfter=10))

    # Section 1: Project Summary
    story.append(Paragraph("1. Project Overview", h2_style))
    summary_rows = [
        ["Project Name", escape(str(project.get("name", "N/A")))],
        ["Local Path", escape(str(project.get("path", "N/A")))],
        ["Registered At", escape(str(project.get("created_at", "N/A")))],
        ["Last Static Scan", escape(str(project.get("last_scan_at") or "Not scanned yet"))],
        [
            "Reliability Score",
            f"{reliability.score}/100  (Grade {reliability.grade} — {reliability.status_label})",
        ],
        ["Overall Risk Level", f"{risk.overall_risk} — {escape(risk.risk_rationale)}"],
    ]
    summary_table = Table(
        [[Paragraph(f"<b>{k}</b>", cell_style), Paragraph(v, cell_style)] for k, v in summary_rows],
        colWidths=[42 * mm, 132 * mm],
    )
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), surface),
                ("GRID", (0, 0), (-1, -1), 0.5, border_col),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(summary_table)

    # Section 2: Severity Distribution
    story.append(Paragraph("2. Findings Distribution by Severity", h2_style))
    counts = reliability.severity_counts
    sev_rows = [
        ["Severity", "Count"],
        ["Critical", str(counts.get("critical", 0))],
        ["High", str(counts.get("high", 0))],
        ["Medium", str(counts.get("medium", 0))],
        ["Low", str(counts.get("low", 0))],
        ["Total Findings", str(reliability.total_findings)],
    ]
    sev_table = Table(sev_rows, colWidths=[60 * mm, 35 * mm], hAlign="LEFT")
    sev_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), ink_dark),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("BACKGROUND", (0, -1), (-1, -1), surface),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.5, border_col),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(sev_table)

    # Section 3: Prioritized Findings
    story.append(Paragraph("3. Prioritized Static Findings", h2_style))
    if not risk.prioritized_findings:
        story.append(
            Paragraph(
                "No static findings are currently stored for this project.",
                body_style,
            )
        )
    else:
        finding_rows = [
            [
                Paragraph("<b>Severity</b>", cell_style),
                Paragraph("<b>Rule</b>", cell_style),
                Paragraph("<b>Location</b>", cell_style),
                Paragraph("<b>Finding &amp; Rationale</b>", cell_style),
            ]
        ]
        for item in risk.prioritized_findings[:50]:
            location = f"{escape(item.file_path)}:{item.line_number}"
            detail = (
                f"<b>{escape(item.title)}</b> "
                f"<i>({escape(item.category_label)})</i><br/>"
                f"{escape(item.why_it_matters)}"
            )
            finding_rows.append(
                [
                    Paragraph(escape(item.severity.upper()), cell_style),
                    Paragraph(escape(item.rule), cell_style),
                    Paragraph(location, cell_style),
                    Paragraph(detail, cell_style),
                ]
            )
        f_table = Table(
            finding_rows,
            colWidths=[20 * mm, 24 * mm, 46 * mm, 84 * mm],
            repeatRows=1,
        )
        f_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), surface),
                    ("GRID", (0, 0), (-1, -1), 0.4, border_col),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(f_table)
        if len(risk.prioritized_findings) > 50:
            story.append(Spacer(1, 4))
            story.append(
                Paragraph(
                    f"Showing top 50 of {len(risk.prioritized_findings)} prioritized findings.",
                    note_style,
                )
            )

    # Section 4: Investigation Evidence
    story.append(Paragraph("4. Recorded Investigation Evidence", h2_style))
    if not evidence_items:
        story.append(
            Paragraph(
                "No investigation notes have been recorded for this project yet.",
                body_style,
            )
        )
    else:
        ev_rows = [
            [
                Paragraph("<b>Timestamp</b>", cell_style),
                Paragraph("<b>Type</b>", cell_style),
                Paragraph("<b>Title &amp; Notes</b>", cell_style),
            ]
        ]
        for ev in evidence_items:
            ev_rows.append(
                [
                    Paragraph(escape(str(ev.get("created_at", ""))), cell_style),
                    Paragraph(escape(str(ev.get("type", "Observation"))), cell_style),
                    Paragraph(
                        f"<b>{escape(str(ev.get('title', '')))}</b><br/>"
                        f"{escape(str(ev.get('content', '')))}",
                        cell_style,
                    ),
                ]
            )
        ev_table = Table(
            ev_rows, colWidths=[34 * mm, 28 * mm, 112 * mm], repeatRows=1
        )
        ev_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), surface),
                    ("GRID", (0, 0), (-1, -1), 0.4, border_col),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(ev_table)

    story.append(
        Paragraph(
            "Scope Notice: ProofStack performs read-only AST static inspection. "
            "It distinguishes confirmed syntax errors, static-analysis warnings, and "
            "heuristic risk indicators, and cannot prove that a codebase is completely secure.",
            note_style,
        )
    )

    doc.build(story)
    return pdf_path
