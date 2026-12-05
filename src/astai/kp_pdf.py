"""The same KP worksheet is used by the standalone download and both report annexes."""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from astai.chart_layout import ACCENT, INK, PALE
from astai.kp import KP_KEY, KPTables


def _pdf_text(text: str) -> str:
    return escape(text.replace("′", "'").replace("″", '"'))


def kp_appendix(tables: KPTables, heading: ParagraphStyle, small: ParagraphStyle):
    flow = [Paragraph("KP positions", heading), Paragraph(_pdf_text(tables.birth_settings()), small),
            Paragraph(_pdf_text(tables.settings()), small), Paragraph(_pdf_text(KP_KEY), small)]
    for title, label, rows in (("KP cuspal positions", "Cusp", tables.cusps),
                               ("KP planetary positions", "Planet", tables.planets)):
        flow.append(Paragraph(title, heading))
        if not rows:
            flow.append(Paragraph("The source chart has no complete audited table for this group.", small))
            continue
        headers = (label, "Degree", "RASH", "NAK", "SUB", "SS")
        cells = [headers, *[[_pdf_text(str(v)) for v in row.columns(label).values()] for row in rows]]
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


def kp_pdf(tables: KPTables) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=58, rightMargin=54, topMargin=40,
                            bottomMargin=38, title="AstAI | KP positions", author="AstAI", invariant=1)
    heading = ParagraphStyle("kp-heading", fontName="Helvetica-Bold", fontSize=15, leading=18,
                             textColor=INK, spaceBefore=10, spaceAfter=6, keepWithNext=True)
    small = ParagraphStyle("kp-settings", fontName="Helvetica", fontSize=9, leading=13,
                           textColor=INK, spaceAfter=4)
    doc.build(kp_appendix(tables, heading, small))
    return buf.getvalue()
