"""Render the revision's charts and calendar as paginated vector graphics and text."""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from astai.chart_explorer import ReportCharts, report_charts
from astai.kp import ARCHIVED_KP_NOTE
from astai.kp_pdf import kp_appendix
from astai.chart_layout import BODY_KEY, NAMES, ORIENTATION, PALE, SIGN_KEY, chart_drawing, chart_row, house_rows, position_appendix
from astai.presentation import D1_MARKER_KEY
from astai.guide_pdf import ACCENT, INK
from astai.life_report import LifeRevision

def period_label(row):
    return f"{' / '.join((*row.parents, row.lord))} · {row.start.isoformat()} to {row.end.isoformat()}"


def timing_note(report):
    if not report.period_method:
        return "No audited Vimshottari calendar is available for this chart."
    horizon = report.coverage_end.isoformat() if report.coverage_end else "unrecorded"
    return (
        f"{report.period_method} · {report.year_days:g} days per year · coverage ends {horizon}. "
        "Each interval includes its start and excludes its end. A final source interval can extend beyond the lookup horizon. Calendar checkpoints are prompts for reflection. "
        "The calculation horizon describes the period table and makes no statement about lifespan."
    )


def life_pdf(report: LifeRevision, *, annex_only=False, saved_at=None, charts: ReportCharts | None = None):
    buf = BytesIO()
    charts = charts or report_charts(report)
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=60,
        rightMargin=60,
        topMargin=54,
        bottomMargin=55,
        title="AstAI | Life overview" + (" technical annex" if annex_only else ""),
        author="AstAI",
        invariant=1,
    )
    body = ParagraphStyle("body", fontName="GuideText", fontSize=10, leading=14, spaceAfter=5, textColor=INK)
    small = ParagraphStyle("small", parent=body, fontSize=8, leading=11, spaceAfter=4)
    heading = ParagraphStyle(
        "heading",
        parent=body,
        fontName="GuideBold",
        fontSize=16,
        leading=20,
        spaceBefore=9,
        spaceAfter=6,
        keepWithNext=True,
    )
    hero = ParagraphStyle("title", parent=heading, fontSize=25, leading=30)
    story = []

    def line(text, style=body):
        story.append(Paragraph(escape(text), style))

    def table(headers, rows, widths):
        all_rows = (headers, *rows)
        content = [[Paragraph(escape(str(v)), small) for v in row] for row in all_rows]
        story.append(
            LongTable(
                content,
                colWidths=widths,
                repeatRows=1,
                hAlign="LEFT",
                style=TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#c8dfd4")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), (colors.white, PALE)),
                        ("TOPPADDING", (0, 0), (-1, -1), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                    ]
                ),
            )
        )

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("GuideText", 8)
        canvas.setFillColor(ACCENT)
        canvas.drawString(60, A4[1] - 33, "AstAI   /   LIFE OVERVIEW")
        canvas.drawString(
            60, 32, f"Calculation {report.chart_id[:12]}   ·   Report {report.revision_id[:12]}"
        )
        canvas.drawRightString(A4[0] - 60, 32, str(doc.page))
        canvas.restoreState()

    def identity():
        line("Calculation " + report.chart_id, small)
        line("Snapshot " + report.snapshot_id, small)
        line("Report " + report.revision_id, small)
        line(
            f"Analysis {report.as_of.isoformat()} · written {report.created_at.isoformat()} · offline", small
        )
        line("Chart saved " + saved_at.isoformat() if saved_at else "Session chart at generation", small)

    facts = {f.key: f for f in report.evidence}
    findings = {f.key: f for f in report.findings}
    if not annex_only:
        line("Life overview", hero)
        line(f"Analysis instant {report.as_of.isoformat()} · {report.mode}", small)
        if charts.source_note:
            line(charts.source_note, small)
        story.append(chart_row(charts.diagrams, ("D1", "D9")))
        for text in (ORIENTATION, SIGN_KEY, BODY_KEY):
            line(text, small)
        for ch in report.draft.sections:
            line(ch.title, heading)
            if ch.id == "work":
                story.append(chart_row(charts.diagrams, ("D10",), alongside=[Paragraph(escape(ch.introduction), body)]))
            else:
                line(ch.introduction)
            for key in ch.fact_ids:
                line(f"{key} · {facts[key].value}", small)
            for key in ch.finding_ids:
                f = findings[key]
                line(f"{f.meaning} {f.limit} ({f.key})")
            if ch.omission:
                line("Coverage · " + ch.omission, small)
            if ch.id == "work":
                line("Practical next step", small)
            line(ch.reflection)
        line("Life-course calendar", heading)
        line(timing_note(report), small)
        for reason in report.period_omissions:
            line(reason, small)
        table(
            ("Checkpoint", "At", "Major period"),
            [
                (
                    c.title,
                    c.instant.isoformat(" "),
                    period_label(c.period) if c.period else "No published major period covers this instant",
                )
                for c in report.checkpoints
            ],
            (118, 145, 194),
        )
        for checkpoint in report.checkpoints:
            line(f"{checkpoint.title} · {checkpoint.reflection}", small)
        story.append(PageBreak())
    line("Technical annex", hero)
    identity()
    if report.kp is None:
        line(ARCHIVED_KP_NOTE, small)
    if charts.source_note:
        line(charts.source_note, small)
    if annex_only:
        story.append(chart_row(charts.diagrams, ("D1", "D9")))
        chart_key = [Paragraph(escape(text), small) for text in (ORIENTATION, SIGN_KEY, BODY_KEY)]
        story.append(chart_row(charts.diagrams, ("D10",), alongside=chart_key))
    line(f"{report.engine_version} · {report.backend} · {report.method_profile} · {report.precision}", small)
    line(f"{report.template} · {report.draft.schema_version} · validator {report.validator}", small)
    line("Rule pack " + report.rule_pack_hash, small)
    story.extend(position_appendix(charts.positions, heading, small))
    if report.kp is not None:
        story.append(PageBreak())
        story.extend(kp_appendix(report.kp, heading, small))
    line("Chapter evidence", heading)
    table(
        ("Fact", "Value", "Framework, method, audit and chart source"),
        [
            (f.key, f.value, " · ".join((f.framework, f.method, f.audit_code, *f.sources)))
            for f in report.evidence
        ],
        (100, 127, 230),
    )
    line("Review and omissions", heading)
    for f in report.findings:
        line(
            f"{f.key} · {f.meaning} · {f.limit} · {f.fact_id} · {f.predicate} · {f.locator} · {f.school} · {f.tier} · {f.technique} · {f.direction} · {f.reviewer} · {f.review_record}",
            small,
        )
    for reason in report.omissions:
        line(reason, small)
    line("Period register", heading)
    line(timing_note(report), small)
    if report.timeline:
        rows = sorted((*report.timeline, *report.subperiods), key=lambda p: (p.start, len(p.parents)))
        table(
            ("Level / lords", "Start", "Exclusive end", "Chart source"),
            [
                (
                    p.level + " · " + " / ".join((*p.parents, p.lord)),
                    p.start.isoformat(" "),
                    p.end.isoformat(" "),
                    p.source,
                )
                for p in rows
            ],
            (89, 124, 124, 120),
        )
    for d in charts.diagrams:
        story.append(PageBreak())
        line(f"{d.code} · {NAMES.get(d.code, d.name)}", hero)
        line(f"Whole Sign · {d.method} · {d.source} · SHODASHAVARGA", small)
        if d.sensitivity:
            line(d.sensitivity, small)
        line(f"Ascendant in {d.ascendant}", small)
        story.append(chart_drawing(d, caption=False))
        if d.planet_markers is not None:
            line(D1_MARKER_KEY, small)
        story.append(Spacer(1, 10))
        table(
            ("House", "Sign", "Occupants"),
            [(r["House"], r["Sign"], r["Occupants"]) for r in house_rows(d)],
            (55, 116, 286),
        )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
