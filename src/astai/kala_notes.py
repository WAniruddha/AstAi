"""Astrologer’s reading notes for the Kala Bala worksheet and its exports."""

from datetime import timedelta, timezone
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import PageBreak, Paragraph, Table, TableStyle

from astai.chart_layout import ACCENT, PALE
from astai.models import KalaSolarPeriod
from astai.worksheet_pdf import worksheet_pdf


COMPARE = "Compare with another worksheet"
EXAMPLE = "Worked example · Saswad and AstroSage"


def reading_notes(solar: KalaSolarPeriod, timezone_name: str) -> dict:
    if solar.sunrise is None or solar.hora_number is None or solar.hora_lord is None:
        hora = ("A sunrise-based Hora is unavailable for this calculation. Check the recorded time, "
                "location and preceding sunrise before assigning the hour award.")
    else:
        rise = solar.sunrise.isoformat(sep=" ", timespec="seconds")
        start_utc = solar.sunrise.astimezone(timezone.utc) + timedelta(hours=solar.hora_number - 1)
        start = start_utc.astimezone(ZoneInfo(timezone_name)).isoformat(sep=" ", timespec="seconds")
        hora = (f"{solar.hora_lord} receives 60 virupas for Hora {solar.hora_number}. "
                f"This hour began at {start}. AstAi counts 60-minute intervals from the preceding local sunrise at {rise}.")
    return {
        "how_to_read": (
            "Use the total row to compare the planets’ temporal strength under AstAi V3.1. "
            "An overall Shadbala grade needs all six strength components. The current career and life readings use other evidence."
        ),
        "chart_hora": hora,
        "comparison_steps": {
            "Match the inputs": (
                "Check the recorded birth time, UTC offset, coordinates, ayanamsa and sunrise convention in both worksheets."
            ),
            "Trace the awards": (
                "Start with Hora, worth one full rupa. Compare the preceding sunrise, the start and end of the birth hour, "
                "and its ruling planet. Then compare the weekday (45 virupas), month (30) and year (15) awards."
            ),
            "Check the conventions": (
                "For Natonnata, check whether the clock uses mean or apparent solar time. For Paksha, check Mercury’s group. "
                "Identify the calendar for the month and year lords, and whether Ayana uses measured declination or a longitude table."
            ),
            "Record what is unresolved": (
                "If the hour rulers differ, record both results and request the other program’s hour boundaries, time basis "
                "and lord sequence. Check a second chart at an hour transition before claiming the methods agree. "
                "Use one named method throughout a reading. Flag close rankings that depend on that choice. "
                "Leave a planet with an unavailable total unranked."
            ),
        },
        "saswad_reference": {
            "What agreed": (
                "In this reference chart, 43 of 70 cells agreed within 0.01 virupa. Of 63 individual contributions, "
                "43 matched, including 33 shared zeros. All seven derived totals differed. A separate fictional Pune case "
                "matched all 70 independently worked V3.1 values using the same astronomy library."
            ),
            "Clock and lunar phase": (
                "Using apparent solar time in place of local mean time reproduced six Natonnata differences of 0.12 virupa. "
                "Giving Mercury the complementary Paksha score reproduced AstroSage’s 50.36. AstAi’s rule gives Mercury 9.64."
            ),
            "Calendar and declination": (
                "AstAi’s solar ingresses give the year award to Jupiter and the month to Mercury. "
                "Raman’s 360-day year and 30-day month reproduced the printed recipients, Mercury and Mars. "
                "His longitude table reproduced all seven printed Ayana scores. AstAi uses measured declinations. "
                "Together these alternatives reproduced 18 of the 20 differing contributions. The vendor’s settings remain unconfirmed."
            ),
            "The unresolved hour": (
                "At 13:37 local time, 7 h 18 m 38 s had elapsed since the printed Sunday sunrise at 06:18:22. "
                "AstAi’s eighth hour gives 60 virupas to the Sun. AstroSage prints Jupiter. Dividing daylight into twelve "
                "equal hours gives Mars. The two unexplained cells are the Sun and Jupiter entries for this one award."
            ),
            "What changed in the reading": (
                "The seven planets kept their Kala Bala order. The Sun’s lead over Jupiter increased from 53.10 to "
                "159.23 virupas. Holding the other five strengths at AstroSage’s values, all seven stayed on the same side "
                "of their printed minimum, but Mars’s margin fell from 33.36 to 4.98 virupas. This is a sensitivity check "
                "for the Saswad example."
            ),
        },
        "reference_sources": (
            "AstroSage Saswad reference, pp. 2, 3 and 50. Kundali Master Prompt V3.1, §9.1(iii). "
            "B. V. Raman, Graha and Bhava Balas, chapter V. Swiss Ephemeris, equation of time."
        ),
    }


def kala_worksheet_pdf(worksheet: dict, records: list[dict]) -> bytes:
    def pages(data, heading, small):
        body = ParagraphStyle("kala-reading", parent=small, fontSize=10.5, leading=15, spaceAfter=6)
        notes = data["reading_notes"]
        sheet = data["kala_bala"]
        flow = [
            Paragraph("Kala Bala · Selected chart", heading),
            Paragraph(escape(f"{data['local_datetime']} · {data['timezone']} · "
                             f"{data['latitude']:.6f}°, {data['longitude']:.6f}°"), body),
            Paragraph(escape(f"{sheet['method']} · {data['backend']} backend · 60 virupas = 1 rupa"), body),
            Paragraph(escape(f"Source chart {data['chart_id']}"), body),
            Paragraph(escape(notes["how_to_read"]), body),
            Paragraph(escape(notes["chart_hora"]), body),
        ]
        for warning in sheet["warnings"]:
            flow.append(Paragraph(escape(warning), body))
        for pair in sheet["war_pairs"]:
            flow.append(Paragraph(escape(f"{' and '.join(pair['planets'])} · {pair['separation_degrees']:.6f}° apart"), body))
        planets = [row["planet"] for row in sheet["rows"]]
        cells = [["Term (virupas)", *planets]]
        for record in records:
            cells.append([record["Kala Bala (virupas)"], *[
                f"{record[p]:.2f}" if record[p] is not None else "n/a" for p in planets
            ]])
        flow.append(Table(cells, colWidths=[100] + [52] * len(planets), repeatRows=1, hAlign="LEFT",
                          spaceBefore=6, spaceAfter=6, style=TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), ACCENT), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), (colors.white, PALE)),
            ("FONT", (0, 0), (-1, -1), "Helvetica", 10), ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ])))
        for title, paragraphs in ((COMPARE, notes["comparison_steps"]), (EXAMPLE, notes["saswad_reference"])):
            if title == EXAMPLE:
                flow.append(PageBreak())
            flow.append(Paragraph(escape(title), heading))
            for label, text in paragraphs.items():
                flow.append(Paragraph(f"<b>{escape(label)}</b><br/>{escape(text)}", body))
        flow.append(Paragraph(escape(notes["reference_sources"]), body))
        return flow

    return worksheet_pdf("AstAi | Kala Bala worksheet and reading notes", worksheet, pages)
