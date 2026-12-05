"""North Indian chart drawing shared by the reader, divisional explorer and exports."""

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Paragraph, Table, TableStyle

from astai.chart_explorer import ChartDiagram
from astai.engine.constants import SIGNS

INK = colors.HexColor("#183437")
ACCENT = colors.HexColor("#17635a")
PALE = colors.HexColor("#edf4ef")
NAMES = {"D1": "Lagna", "D9": "Navamsha", "D10": "Dashamsha"}
DESCRIPTIONS = {"D1": "Birth chart", "D9": "Ninth division", "D10": "Career chart"}
ORIENTATION = ("House 1 is the top diamond. Count anticlockwise to house 4 on the left, "
               "7 at the bottom and 10 on the right. Numerals identify signs. A numeral alone means an empty house.")
SIGN_KEY = " · ".join(f"{i} {sign}" for i, sign in enumerate(SIGNS, 1))
BODIES = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu", "Uranus", "Neptune", "Pluto")
BODY_KEY = " · ".join(f"{body[:2]} {body}" for body in BODIES)

# Centre (x, y from top), safe text width and height, and abbreviations per line.
# Each rectangle fits inside its house even when a varga puts every body in one sign.
HOUSE_BOXES = (
    (.50, .25, .25, .20, 3), (.25, .075, .22, .115, 4), (.075, .25, .115, .22, 2),
    (.25, .50, .25, .20, 3), (.075, .75, .115, .22, 2), (.25, .925, .22, .115, 4),
    (.50, .75, .25, .20, 3), (.75, .925, .22, .115, 4), (.925, .75, .115, .22, 2),
    (.75, .50, .25, .20, 3), (.925, .25, .115, .22, 2), (.75, .075, .22, .115, 4),
)


def chart_drawing(chart: ChartDiagram, size=260, *, caption=True):
    name = NAMES.get(chart.code, chart.name)
    drawing = Drawing(size, size + (32 if caption else 0))
    if caption:
        drawing.add(String(0, size + 18, f"{chart.code} · {name}", fontName="Helvetica-Bold", fontSize=12, fillColor=INK))
        subtitle = f"Ascendant in {chart.ascendant}"
        if chart.code in DESCRIPTIONS:
            subtitle = f"{DESCRIPTIONS[chart.code]} · {subtitle}"
        drawing.add(String(0, size + 5, subtitle, fontSize=9, fillColor=ACCENT))
    drawing.add(Rect(0, 0, size, size, fillColor=colors.white, strokeColor=INK, strokeWidth=1))
    half = size / 2
    drawing.add(Polygon([half, size, size, half, half, 0, 0, half], fillColor=None, strokeColor=INK, strokeWidth=.8))
    drawing.add(Line(0, 0, size, size, strokeColor=INK, strokeWidth=.8))
    drawing.add(Line(0, size, size, 0, strokeColor=INK, strokeWidth=.8))
    for cell in chart.cells:
        x, y, width, height, per_line = HOUSE_BOXES[cell.house - 1]
        names = [body[:2] for body in cell.bodies]
        rows = [str(SIGNS.index(cell.sign) + 1)]
        rows.extend("  ".join(names[i:i + per_line]) for i in range(0, len(names), per_line))
        fonts = ["Helvetica-Bold", *(["Helvetica"] * (len(rows) - 1))]
        widest = max(stringWidth(text, font, 1) for text, font in zip(rows, fonts))
        point = min(12, size * .048, size * width / widest, size * height / (1.2 * len(rows)))
        centre = size * (1 - y)
        for i, (text, font) in enumerate(zip(rows, fonts)):
            baseline = centre + ((len(rows) - 1) / 2 - i) * point * 1.2 - point * .32
            drawing.add(String(size * x, baseline, text, textAnchor="middle", fontName=font,
                               fontSize=point, fillColor=ACCENT if i == 0 else INK))
    return drawing


def house_rows(chart):
    return [{"House": c.house, "Sign": c.sign, "Occupants": ", ".join(c.bodies) or "Empty"}
            for c in sorted(chart.cells, key=lambda c: c.house)]


def chart_row(charts, codes, alongside=None):
    """Fit the two introductory diagrams or a career diagram and its reading in a PDF frame."""
    by_code = {chart.code: chart for chart in charts}
    note_style = ParagraphStyle("missing chart", fontName="Helvetica", fontSize=10, leading=14, textColor=INK)
    cells = [chart_drawing(by_code[code], 210) if code in by_code else
             Paragraph(f"{code} · Complete house placements are unavailable in this revision.", note_style)
             for code in codes]
    if alongside is not None:
        cells.append(alongside)
    return Table([cells], colWidths=[224] * len(cells), hAlign="LEFT", style=TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
