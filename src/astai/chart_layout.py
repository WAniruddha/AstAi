"""North Indian chart drawing shared by the reader, divisional explorer and exports."""

from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import KeepTogether, LongTable, Paragraph, Table, TableStyle

from astai.chart_explorer import ChartDiagram
from astai.engine.constants import SIGNS
from astai.presentation import D1_MARKER_KEY, D1_MOTION_NOTE, SUB_LORD_METHOD, combustion_note, planet_label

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
    markers = chart.planet_markers or {}
    for cell in chart.cells:
        x, y, width, height, per_line = HOUSE_BOXES[cell.house - 1]
        names = [planet_label(body, markers.get(body, ()), compact=True) for body in cell.bodies]
        sign = str(SIGNS.index(cell.sign) + 1)
        # Choose the most legible wrap for the actual labels in this house.
        choices = []
        counts = range(1, min(per_line, len(names)) + 1) if any(b in markers for b in cell.bodies) else (per_line,)
        for count in counts:
            lines = [sign, *("  ".join(names[i:i + count]) for i in range(0, len(names), count))]
            widest = max(stringWidth(s, "Helvetica" if i else "Helvetica-Bold", 1) for i, s in enumerate(lines))
            point = min(12, size * .048, size * width / widest, size * height / (1.2 * len(lines)))
            choices.append((point, -len(lines), lines))
        point, _, rows = max(choices, key=lambda choice: choice[:2])
        centre = size * (1 - y)
        for i, text in enumerate(rows):
            font = "Helvetica" if i else "Helvetica-Bold"
            baseline = centre + ((len(rows) - 1) / 2 - i) * point * 1.2 - point * .32
            drawing.add(String(size * x, baseline, text, textAnchor="middle", fontName=font,
                               fontSize=point, fillColor=ACCENT if i == 0 else INK))
    return drawing


def house_rows(chart):
    labels = {body: planet_label(body, marks) for body, marks in (chart.planet_markers or {}).items()}
    return [{"House": c.house, "Sign": c.sign, "Occupants": ", ".join(labels.get(b, b) for b in c.bodies) or "Empty"}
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
    rows = [cells]
    spans = []
    if "D1" in codes and "D1" in by_code:
        legend = D1_MARKER_KEY if by_code["D1"].planet_markers is not None else "D1 planetary markers unavailable."
        key_style = ParagraphStyle("D1 key", fontName="Helvetica", fontSize=8, leading=10, textColor=ACCENT)
        rows.append([Paragraph(legend, key_style)] + [""] * (len(cells) - 1))
        spans.append(("SPAN", (0, 1), (-1, 1)))
    return Table(rows, colWidths=[224] * len(cells), hAlign="LEFT", style=TableStyle([
        *spans,
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))


def position_appendix(rows, heading, small):
    if not rows:
        return []
    values = [("Body", "Lahiri position", "Star Lord", "Sub Lord", "Sub Sub Lord")]
    for p in rows:
        # The bundled Vera print font has ASCII minute/second marks.
        dms = p.dms.replace("′", "'").replace("″", '"')
        values.append((planet_label(p.body, p.markers), f"{p.sign} {dms}", p.star_lord, p.sub_lord, p.sub_sub_lord))
    table = LongTable([[Paragraph(escape(v), small) for v in row] for row in values],
                      colWidths=[86, 132, 73, 73, 84], hAlign="LEFT", repeatRows=1, style=TableStyle([
                          ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, 0), PALE),
                          ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                      ]))
    flow = [Paragraph("Planetary positions", heading), Paragraph(SUB_LORD_METHOD, small), table]
    flow.append(Paragraph(D1_MOTION_NOTE, small))
    note = combustion_note(rows)
    if note:
        flow.append(Paragraph(escape(note), small))
    flow.append(Paragraph("Natal sources · /ascendant and /planets · ASTRONOMY_COMPUTED · SIDEREAL_STANDARD", small))
    return [KeepTogether(flow)]
