"""Paginated, self-contained exports of an existing career revision."""
from datetime import datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import LongTable, PageBreak, Paragraph, SimpleDocTemplate, TableStyle

from astai.chart_explorer import ReportCharts, report_charts
from astai.kp import ARCHIVED_KP_NOTE
from astai.kp_pdf import kp_appendix
from astai.chart_layout import ACCENT, BODY_KEY, INK, NAMES, ORIENTATION, PALE, SIGN_KEY, chart_row, house_rows, position_appendix
from astai.guide_writer import ReportRevision, TITLES, displayed_facts, period_convention, reading_label

FONT = Path(reportlab.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("GuideText", str(FONT / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("GuideBold", str(FONT / "VeraBd.ttf")))


def report_pdf(report: ReportRevision, *, annex_only=False, saved_at: datetime | None = None,
               charts: ReportCharts | None = None) -> bytes:
    buf = BytesIO()
    charts = charts or report_charts(report)
    stored_at = saved_at or report.chart_saved_at
    title = "Technical annex" if annex_only else "Career guide"
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=21*mm, rightMargin=21*mm,
        topMargin=24*mm, bottomMargin=21*mm, title=f"AstAI | {title}", author="AstAI", invariant=1)
    story = []
    body = ParagraphStyle("body", fontName="GuideText", fontSize=10, leading=15, textColor=INK, spaceAfter=6)
    small = ParagraphStyle("small", parent=body, fontSize=8, leading=12, textColor=ACCENT)
    head = ParagraphStyle("heading", parent=body, fontName="GuideBold", fontSize=15, leading=19,
                          textColor=INK, spaceBefore=10, spaceAfter=6, keepWithNext=True)
    hero = ParagraphStyle("title", parent=head, fontSize=27, leading=32)
    def line(text, style=body):
        story.append(Paragraph(escape(text), style))

    evidence = {item.key: item for item in report.evidence}
    fact_index = {item.key: i for i, item in enumerate(report.evidence)}
    rule_index = {item.key: i for i, item in enumerate(report.rules)}

    def links(keys, index, prefix):
        if keys:
            story.append(Paragraph(" · ".join(f'<link href="#{prefix}{index[k]}" color="#17635a"><u>{escape(k)}</u></link>'
                                               for k in keys), small))

    def footer(canvas, document):
        w, h = A4
        canvas.saveState()
        canvas.setFillColor(ACCENT)
        canvas.setFont("GuideBold", 9)
        canvas.drawString(21*mm, h-15*mm, "AstAI   /   CAREER")
        canvas.setStrokeColor(colors.HexColor("#a5c3bd"))
        canvas.line(21*mm, 16*mm, w-21*mm, 16*mm)
        canvas.setFont("GuideText", 8)
        canvas.drawString(21*mm, 11*mm, f"Revision {report.revision_id[:12]}   ·   {report.mode}")
        canvas.drawRightString(w-21*mm, 11*mm, str(document.page))
        canvas.restoreState()

    if not annex_only:
        line("Career guide", hero)
        line(f"Analysis instant {report.as_of.isoformat()}  ·  {report.mode}", small)
        line(reading_label(report))
        if charts.source_note:
            line(charts.source_note, small)
        story.append(chart_row(charts.diagrams, ("D1", "D9")))
        for section in report.draft.sections:
            if section.id == "synthesis":
                reading = [Paragraph(TITLES[section.id], head), Paragraph(escape(section.interpretation), body)]
                if report.chart_trace:
                    reading.append(Paragraph(escape(report.chart_trace), body))
                story.append(chart_row(charts.diagrams, ("D10",), alongside=reading))
            else:
                line(TITLES[section.id], head)
                line(section.interpretation)
            for fact in displayed_facts(section, evidence, report.chart_trace):
                line(f"{fact.key} · {fact.value}", small)
            line(section.limitation, small)
            if section.experiment:
                if section.id == "synthesis":
                    line("Practical next step", small)
                line(section.experiment)
            links(section.finding_ids, rule_index, "r")
            links(section.fact_ids, fact_index, "f")
            if section.id == "synthesis":
                line(ORIENTATION, small)
                line(SIGN_KEY, small)
                line(BODY_KEY, small)
        story.append(PageBreak())

    line("Technical annex", hero)
    line(f"Revision {report.revision_id}", small)
    if report.kp is None:
        line(ARCHIVED_KP_NOTE, small)
    if charts.source_note:
        line(charts.source_note, small)
    if annex_only:
        story.append(chart_row(charts.diagrams, ("D1", "D9")))
        key = [Paragraph(escape(text), small) for text in (ORIENTATION, SIGN_KEY, BODY_KEY)]
        story.append(chart_row(charts.diagrams, ("D10",), alongside=key))
    story.extend(position_appendix(charts.positions, head, small))
    if report.kp is not None:
        story.append(PageBreak())
        story.extend(kp_appendix(report.kp, head, small))
    if charts.diagrams:
        line("Chart house tables", head)
        columns = []
        for chart in charts.diagrams:
            line(f"{chart.code} · {chart.method} · {chart.source} · SHODASHAVARGA", small)
            columns.append([Paragraph(escape(f"{row['Sign']} · {row['Occupants']}"), small)
                            for row in house_rows(chart)])
        titles = [Paragraph(f"{d.code} · {escape(NAMES.get(d.code, d.name))}", small) for d in charts.diagrams]
        rows = [[Paragraph("House", small), *titles]]
        rows.extend([str(i), *cells] for i, cells in enumerate(zip(*columns, strict=True), 1))
        story.append(LongTable(rows, colWidths=[38] + [405 / len(columns)] * len(columns),
            repeatRows=1, hAlign="LEFT", style=TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, 0), PALE),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
            ])))
    for label, value in (("Chart", report.chart_id), ("Snapshot", report.snapshot_id),
        ("Analysis instant", report.as_of.isoformat()), ("Chart saved", stored_at.isoformat() if stored_at else "Session chart at generation"),
        ("Guide created", report.created_at.isoformat()),
        ("Calculation", f"{report.engine_version} · {report.backend} · {report.method_profile}"),
        ("Period method", period_convention(report)), ("Precision", report.precision), ("Rule pack", report.rule_pack_hash),
        ("Writer", f"{report.mode} · {report.requested_model} requested · {report.writer_model} used"),
        ("Schema and instruction", f"{report.schema_version} · {report.draft.schema_version} · {report.prompt}"),
        ("Instruction digest", report.prompt_hash), ("Template", report.template),
        ("Validation", f"{report.validator} · {report.elapsed_ms} ms · {report.usage.attempts} provider attempts"),
        ("Usage", f"{report.usage.input_tokens} input / {report.usage.output_tokens} output tokens · "
                  f"estimated USD {report.usage.estimated_usd:.6f} · unconfirmed up to USD {report.usage.unconfirmed_max_usd:.6f}"),
        ("Confidence", f"{report.confidence} / {report.direction} · {report.rationale}")):
        line(f"{label}  ·  {value}", small)
    for error in report.usage.errors:
        line(error, small)
    line("Matched rules and counterevidence", head)
    if not report.rules:
        line("No approved rule matched this snapshot.")
    for i, rule in enumerate(report.rules):
        story.append(Paragraph(f'<a name="r{i}"/>{escape(rule.key)} r{rule.revision}', head))
        for detail in (rule.meaning, rule.limit, rule.counterevidence, f"{rule.predicate} · {rule.variant}", f"{rule.source} · {rule.locator}",
                       f"{rule.school} · {rule.tier} · {rule.family} · {rule.direction} · {rule.review_record}"):
            line(detail)
        links(rule.fact_ids, fact_index, "f")
    line("Calculated evidence", head)
    for i, fact in enumerate(report.evidence):
        story.append(Paragraph(f'<a name="f{i}"/>{escape(fact.key)}', head))
        line(fact.value)
        line(f"{fact.framework} · {fact.method} · {fact.audit_code}", small)
        line(" · ".join(fact.sources), small)
    line("Rule coverage", head)
    for entry in report.coverage:
        line(entry, small)
    line("Omissions", head)
    for entry in report.omissions:
        line(entry)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
