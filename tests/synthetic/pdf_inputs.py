"""Original fictional natal panels. Every expected value is chosen before rendering."""

from io import BytesIO

from reportlab.pdfgen.canvas import Canvas


BIRTH_ROWS = (
    ("Name", "Pilot PDF"),
    ("Date of Birth", "29 : 2 : 2000"),
    ("Time of Birth", "00 : 00 : 01"),
    ("Place of Birth", "Pune"),
    ("Latitude", "18 : 31 : 12 : N"),
    ("Longitude", "73 : 51 : 36 : E"),
    ("Time Zone", "5.5"),
)


def natal_pdf(rows=BIRTH_ROWS, *, columns=False, column_padding=0, annual=False, traditional_time=None, kp=False):
    output = BytesIO()
    pdf = Canvas(output, pagesize=(640, 790), invariant=1)
    if annual:
        pdf.drawString(45, 740, "Varshaphal (Annual Predictions) Details")
        pdf.drawString(55, 700, "Varsha (Year)")
        pdf.drawString(380, 700, "Janam (Birth)")
        pdf.drawString(55, 676, "29/02/2024")
        pdf.drawString(208, 676, "Date of Birth")
        pdf.drawString(380, 676, "29/02/2000")
        pdf.showPage()
    pdf.drawString(40, 755, "AstroSage")
    pdf.drawString(40, 718, "Basic Details")
    if columns:
        for index, (label, value) in enumerate(rows):
            x = 40 + (index % 3) * 195
            y = 680 - (index // 3) * 60
            pdf.drawString(x, y, label)
            pdf.drawString(x + column_padding, y - 18, value)
    else:
        for i, (label, value) in enumerate(rows):
            pdf.drawString(40, 680 - i * 22, label)
            pdf.drawString(222, 680 - i * 22, value)
    pdf.showPage()
    if traditional_time is not None:
        pdf.drawString(40, 755, "AstroSage")
        pdf.drawString(280, 718, "Traditional")
        for x, y, text in (
            (40, 680, "Name"), (120, 680, "Pilot PDF"), (220, 680, "Julian Day"), (305, 680, "12345"),
            (40, 660, "Time of Birth"), (120, 660, traditional_time),
            (220, 660, "Ayan Type"), (305, 660, "Raman"),
        ):
            pdf.drawString(x, y, text)
        pdf.showPage()
    if kp:
        pdf.drawString(40, 755, "AstroSage")
        pdf.drawString(40, 725, "|| KP System / Nakshatra Nadi ||")
        pdf.drawString(40, 700, "Basic Details")
        for y, label, value in ((669, "Name", "Other panel"), (645, "Date of Birth", "15/08/1993")):
            pdf.drawString(40, y, label)
            pdf.drawString(222, y, value)
        pdf.showPage()
    pdf.save()
    return output.getvalue()
