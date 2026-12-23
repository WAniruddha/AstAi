"""The same KP worksheet is used by the standalone download and both report annexes."""

from io import BytesIO
from pathlib import Path
import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from astai.chart_layout import ACCENT, INK, PALE
from astai.kp import KP_KEY, KPTables
from astai.kp_career import NET_RULE, SERVICE_RULE, CareerConvergence
from astai.kp_consultation import RulingPlanets
from astai.kp_significators import DIRECT_METHOD, NODE_METHOD, KPSignificators

pdfmetrics.registerFont(TTFont("Hind", str(Path(__file__).with_name("fonts") / "Hind-Regular.ttf")))


def _pdf_text(text: str) -> str:
    return escape(text.replace("′", "'").replace("″", '"'))


def kp_chart_details(tables: KPTables, small: ParagraphStyle, event: str = "Birth"):
    birth_style = small
    if re.search(r"[\u0900-\u097f]", tables.place_name or ""):
        birth_style = ParagraphStyle("kp-birth", parent=small, fontName="Hind", shaping=True)
    flow = [Paragraph(_pdf_text(tables.birth_settings(event)), birth_style), Paragraph(_pdf_text(tables.settings()), small)]
    if tables.chart_id:
        flow.append(Paragraph(_pdf_text(f"Source chart {tables.chart_id}"), small))
    return flow


def kp_appendix(tables: KPTables, heading: ParagraphStyle, small: ParagraphStyle):
    flow = [Paragraph("KP positions", heading), *kp_chart_details(tables, small), Paragraph(_pdf_text(KP_KEY), small)]
    for title, label, rows, source in (("KP cuspal positions", "Cusp", tables.cusps, tables.cusp_source),
                                       ("KP planetary positions", "Planet", tables.planets, tables.planet_source)):
        flow.append(Paragraph(title, heading))
        if not rows:
            flow.append(Paragraph("The source chart has no complete audited table for this group.", small))
            continue
        headers = (label, "Degree", "RASH", "NAK", "SUB", "SS")
        if source:
            index_key = "house" if label == "Cusp" else "body"
            note = (f"{source.audit_code} · {source.longitude_path} (match {index_key}) · "
                    + ", ".join(source.offset_sources))
            flow.append(Paragraph(_pdf_text(note), small))
        cells = [headers]
        for row in rows:
            record = row.columns(label)
            cells.append([_pdf_text(str(record[key])) for key in headers])
        flow.append(LongTable(cells, colWidths=(52, 89, 70, 70, 70, 70), repeatRows=1, hAlign="LEFT",
            style=TableStyle([
                ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9), ("FONT", (0, 1), (-1, -1), "Helvetica", 9),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), (colors.white, PALE)),
                ("TEXTCOLOR", (0, 1), (-1, -1), INK),
                ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ])))
    if tables.ephemeris_files:
        flow.append(Spacer(1, 8))
    for file in tables.ephemeris_files:
        flow.append(Paragraph(_pdf_text(file), small))
    return flow


def _significator_table(rows, widths):
    header = ParagraphStyle("kp-column", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=colors.white)
    value = ParagraphStyle("kp-cell", fontName="Helvetica", fontSize=8.5, leading=11, textColor=INK)
    records = [row.columns() for row in rows]
    cells = [[Paragraph(_pdf_text(key), header) for key in records[0]]]
    for row in records:
        cells.append([Paragraph(_pdf_text(str(item)), value) for item in row.values()])
    return LongTable(cells, colWidths=widths, repeatRows=1, hAlign="LEFT", style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT), ("ROWBACKGROUNDS", (0, 1), (-1, -1), (colors.white, PALE)),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))


def _significator_pages(sheet: KPSignificators, heading: ParagraphStyle, small: ParagraphStyle):
    details = kp_chart_details(sheet.positions, small)
    flow = [Paragraph("KP four-level significators", heading), *details]
    if sheet.omission:
        return [*flow, Paragraph(_pdf_text(sheet.omission), small)]
    flow.extend([
        Paragraph(_pdf_text(DIRECT_METHOD), small),
        Paragraph("Significators of houses", heading),
        _significator_table(sheet.houses, (37, 95, 68, 86, 54, 112)),
        Paragraph("Planet signification", heading),
        _significator_table(sheet.planets, (51, 48, 60, 53, 55, 48, 137)),
        Paragraph(_pdf_text(sheet.self_significator_note()), small),
        PageBreak(), Paragraph("Rahu and Ketu representatives", heading),
        *kp_chart_details(sheet.positions, small), Paragraph(_pdf_text(NODE_METHOD), small),
        _significator_table(sheet.node_links, (52, 104, 150, 74, 72)),
    ])
    return flow


def _worksheet_pdf(title, data, layout) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=58, rightMargin=54, topMargin=40,
                            bottomMargin=38, title=title, author="AstAI", invariant=1)
    heading = ParagraphStyle("kp-heading", fontName="Helvetica-Bold", fontSize=15, leading=18,
                             textColor=INK, spaceBefore=10, spaceAfter=6, keepWithNext=True)
    small = ParagraphStyle("kp-settings", fontName="Helvetica", fontSize=9, leading=13,
                           textColor=INK, spaceAfter=4)
    doc.build(layout(data, heading, small))
    return buf.getvalue()


def kp_pdf(tables: KPTables) -> bytes:
    return _worksheet_pdf("AstAI | KP positions", tables, kp_appendix)


def kp_significators_pdf(sheet: KPSignificators) -> bytes:
    return _worksheet_pdf("AstAI | KP four-level significators", sheet, _significator_pages)


def _ruling_pages(sheet: RulingPlanets, heading: ParagraphStyle, small: ParagraphStyle):
    flow = [Paragraph("Consultation ruling planets", heading), *kp_chart_details(sheet.positions, small, "Consultation"),
            Paragraph(_pdf_text(f"{sheet.timezone} · elevation {sheet.elevation_m:g} m"), small)]
    for note in (*sheet.sunrise_notes(), *(d.description() for d in sheet.profile_differences), *sheet.omissions):
        flow.append(Paragraph(_pdf_text(note), small))
    flow.extend([_significator_table(sheet.roles, (98, 72, 168, 115)), Paragraph("Ruling planet node links", heading)])
    if sheet.node_links:
        flow.append(_significator_table(sheet.node_links, (45, 102, 156, 75, 75)))
    else:
        flow.append(Paragraph("No representative links available for these roles.", small))
    return flow


def ruling_planets_pdf(sheet: RulingPlanets) -> bytes:
    return _worksheet_pdf("AstAI | Consultation ruling planets", sheet, _ruling_pages)


def _career_pages(sheet: CareerConvergence, heading: ParagraphStyle, small: ParagraphStyle):
    def note(value):
        return Paragraph(_pdf_text(value), small)

    flow = [Paragraph("Career convergence", heading), note(sheet.summary()), note(SERVICE_RULE),
            *kp_chart_details(sheet.natal.positions, small), note(f"{sheet.natal_timezone} · elevation {sheet.natal_elevation_m:g} m"),
            *kp_chart_details(sheet.consultation.positions, small, "Consultation"),
            note(f"{sheet.consultation.timezone} · elevation {sheet.consultation.elevation_m:g} m"),
            Paragraph("Career cusp sub-lords", heading)]
    if sheet.cusps:
        flow.append(_significator_table(sheet.cusps, (49, 53, 104, 73, 65, 109)))
    flow.extend([Paragraph("Period lords and ruling planets", heading), note(sheet.period_settings())])
    if sheet.periods:
        flow.append(_significator_table(sheet.periods, (32, 45, 56, 60, 55, 65, 114, 44)))
    flow.extend(note(message) for message in sheet.omissions)
    flow.extend([PageBreak(), Paragraph("Period dates and the T3 supplement", heading),
                 note(f"Consultation {sheet.as_of.isoformat()}"), note(sheet.period_settings())])
    for row in sheet.periods:
        period = row.period
        flow.append(note(f"{period.level} {period.lord} · {period.start.isoformat()} to {period.end.isoformat()}"))
    if sheet.coverage_end:
        flow.append(note(f"Audited timeline coverage ends {sheet.coverage_end.isoformat()}."))
    flow.append(note(NET_RULE))
    if sheet.ad_nets:
        flow.append(_significator_table(sheet.ad_nets, (62, 45, 45, 45, 62, 60, 53, 30, 68)))
        for row in sheet.ad_nets:
            flow.append(note(f"{row.which} · {row.period.start.isoformat()} to {row.period.end.isoformat()}"))
    flow.extend([Paragraph("Event timing · " + sheet.timing_status, heading), note(sheet.timing_reason), note(sheet.rule_note())])
    return flow


def career_convergence_pdf(sheet: CareerConvergence) -> bytes:
    return _worksheet_pdf("AstAI | KP career convergence", sheet, _career_pages)
