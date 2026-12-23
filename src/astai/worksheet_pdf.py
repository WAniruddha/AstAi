"""Shared page and type settings for standalone calculation worksheets."""

from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate

from astai.chart_layout import INK


def worksheet_pdf(title, data, layout) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=58, rightMargin=54, topMargin=40,
                            bottomMargin=38, title=title, author="AstAI", invariant=1)
    heading = ParagraphStyle("worksheet-heading", fontName="Helvetica-Bold", fontSize=15, leading=18,
                             textColor=INK, spaceBefore=10, spaceAfter=6, keepWithNext=True)
    small = ParagraphStyle("worksheet-settings", fontName="Helvetica", fontSize=9, leading=13,
                           textColor=INK, spaceAfter=4)
    doc.build(layout(data, heading, small))
    return buf.getvalue()
