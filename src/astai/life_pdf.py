"""Render the revision's charts and calendar as paginated vector graphics and text."""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import simpleSplit
from reportlab.platypus import LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from astai.guide_pdf import ACCENT, INK
from astai.life_report import LifeRevision

# Fixed-sign South Indian layout, clockwise from Aries. Each cell also names its house.
SLOTS = ((1, 0), (2, 0), (3, 0), (3, 1), (3, 2), (3, 3), (2, 3), (1, 3), (0, 3), (0, 2), (0, 1), (0, 0))
PALE = colors.HexColor("#edf4ef")


def chart_drawing(chart):
    width = 111
    lines = [simpleSplit(", ".join(c.bodies) or "Empty", "Helvetica", 9, width - 12) for c in chart.cells]
    height = max(48, 24 + max(len(words) for words in lines) * 11)
    drawing = Drawing(4 * width, 4 * height)
    for (col, row), cell, words in zip(SLOTS, chart.cells, lines, strict=True):
        x, y = col * width, (3 - row) * height
        drawing.add(
            Rect(
                x,
                y,
                width,
                height,
                fillColor=PALE if cell.house == 1 else colors.white,
                strokeColor=colors.HexColor("#729187"),
                strokeWidth=0.65,
            )
        )
        drawing.add(
            String(
                x + 6,
                y + height - 13,
                f"{cell.sign}  H{cell.house}",
                fontName="Helvetica-Bold",
                fontSize=10,
                fillColor=INK,
            )
        )
        for i, word in enumerate(words):
            drawing.add(
                String(x + 6, y + height - 27 - i * 11, word, fontName="Helvetica", fontSize=9, fillColor=INK)
            )
    drawing.add(
        String(
            2 * width,
            2 * height + 4,
            chart.code + "   " + chart.name,
            textAnchor="middle",
            fontName="Helvetica-Bold",
            fontSize=13,
            fillColor=INK,
        )
    )
    drawing.add(
        String(
            2 * width,
            2 * height - 13,
            "Ascendant in " + chart.ascendant,
            textAnchor="middle",
            fontName="Helvetica",
            fontSize=10,
            fillColor=ACCENT,
        )
    )
    return drawing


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


def life_pdf(report: LifeRevision, *, annex_only=False, saved_at=None):
    buf = BytesIO()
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
        identity()
        for ch in report.draft.sections:
            line(ch.title, heading)
            line(ch.introduction)
            for key in ch.fact_ids:
                line(f"{key} · {facts[key].value}", small)
            for key in ch.finding_ids:
                f = findings[key]
                line(f"{f.meaning} {f.limit} ({f.key})")
            if ch.omission:
                line("Coverage · " + ch.omission, small)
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
    line(f"{report.engine_version} · {report.backend} · {report.method_profile} · {report.precision}", small)
    line(f"{report.template} · {report.draft.schema_version} · validator {report.validator}", small)
    line("Rule pack " + report.rule_pack_hash, small)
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
    for d in report.diagrams:
        story.append(PageBreak())
        line(f"{d.code} · {d.name}", hero)
        line(f"Whole Sign · {d.method} · {d.source} · SHODASHAVARGA", small)
        if d.sensitivity:
            line(d.sensitivity, small)
        story.append(chart_drawing(d))
        story.append(Spacer(1, 10))
        table(
            ("House", "Sign", "Occupants"),
            [
                (c.house, c.sign, ", ".join(c.bodies) or "Empty")
                for c in sorted(d.cells, key=lambda c: c.house)
            ],
            (55, 116, 286),
        )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
