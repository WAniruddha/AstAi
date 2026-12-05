"""Reproduce the supplied Saswad AstroSage comparison using the configured Swiss files."""

import argparse
from contextlib import ExitStack
from io import BytesIO
import json
import os
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
import swisseph as swe

from astai.chart_layout import ACCENT, INK, PALE
from astai.engine import calculate_chart
from astai.kp import absolute_dms, kp_row, kp_tables
from astai.kp_pdf import kp_chart_details, kp_pdf
from astai.models import BirthData

REFERENCE = Path(__file__).resolve().parents[1] / "tests/fixtures/astrosage_kp_saswad_2000.json"
CODES = {"Moon": "MON", "Sun": "SUN", "Mars": "MAR", "Mercury": "MER", "Jupiter": "JUP",
         "Venus": "VEN", "Saturn": "SAT", "Rahu": "RAH", "Ketu": "KET"}
PRIVATE_OUTPUT_SUPPORTED = (os.name == "posix" and {os.open, os.unlink} <= os.supports_dir_fd
                            and all(hasattr(os, name) for name in ("O_DIRECTORY", "O_NOFOLLOW", "geteuid")))


def sexagesimal(text, separator):
    deg, minute, sec = map(int, text.split(separator))
    return (3600 * deg + 60 * minute + sec) / 3600


def difference(actual, printed):
    return ((actual - printed + 180) % 360 - 180) * 3600


def codes(row):
    return [CODES[name] for name in (row.rash, row.nak, row.sub, row.ss)]


def dms_text(dms):
    return dms.replace("′", "'").replace("″", '"')


def comparison_pdf(ref, tables, jd):
    if tables.backend != "swiss" or tables.ephemeris_files != tuple(ref["swiss_reference_files"]):
        actual = ", ".join(tables.ephemeris_files) or "no recorded file identities"
        raise ValueError(f"The Saswad comparison requires the pinned DE441 planetary and lunar files. "
                         f"Swiss Ephemeris reported {tables.backend} with {actual}. "
                         "Check ASTAI_EPHE_PATH and SE_EPHE_PATH.")
    if not tables.chart_id:
        raise ValueError("The reference comparison requires the worksheet's source chart ID.")
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=39, rightMargin=39, topMargin=45,
                            bottomMargin=40, title="Saswad | AstroSage KP comparison", author="AstAI", invariant=1)
    heading = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=22, leading=27, textColor=INK, spaceAfter=12)
    subhead = ParagraphStyle("subhead", fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=INK,
                             spaceBefore=12, spaceAfter=8)
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=15, textColor=INK, spaceAfter=7)
    small = ParagraphStyle("details", parent=body, fontSize=8.7, leading=13)
    story = []
    checks = 0
    for group, label in (("cusps", "Cusp"), ("planets", "Planet")):
        if story:
            story.append(PageBreak())
        rows = [[label, "AstroSage", "AstAI", "Diff. (arcsec)", "Printed lords", "AstAI lords"]]
        disagreements = []
        printed_agree = 0
        for row in getattr(tables, group):
            printed_dms, *expected = ref[group][str(row.label)]
            longitude = sexagesimal(printed_dms, "-")
            actual = codes(row)
            checks += sum(a == e for a, e in zip(actual, expected, strict=True))
            printed_agree += sum(a == e for a, e in zip(codes(kp_row(row.label, longitude, "page 44")), expected, strict=True))
            rows.append([row.label, dms_text(absolute_dms(longitude)), dms_text(row.degree),
                         f"{difference(row.longitude, longitude):+.1f}", " ".join(expected), " ".join(actual)])
            if actual != expected:
                disagreements.append(len(rows) - 1)
        count = len(rows) - 1
        story.extend([Paragraph("AstroSage · KP position comparison", heading),
                      *kp_chart_details(tables, small),
                      Paragraph(f"Reference PDF {escape(ref['source_file'])} · Birth details page {ref['birth_page']} · "
                                f"KP positions page {ref['kp_page']}", small),
                      Paragraph(f"PDF SHA-256 {escape(ref['source_sha256'])}", small),
                      Paragraph(f"{'Cuspal' if group == 'cusps' else 'Planetary'} positions", subhead),
                      Paragraph(f"All four lords agree on <b>{count - len(disagreements)} of {count}</b> rows. "
                                "The difference column gives AstAI minus AstroSage in arcseconds. "
                                "Both lord columns read RASH, NAK, SUB, SS from left to right.", body)])
        styling = [
            ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.3), ("FONT", (0, 1), (-1, -1), "Helvetica", 8.4),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), (colors.white, PALE)), ("TEXTCOLOR", (0, 1), (-1, -1), INK),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("ALIGN", (3, 1), (3, -1), "RIGHT"), ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ]
        for index in disagreements:
            styling.extend([("BACKGROUND", (0, index), (-1, index), colors.HexColor("#fbe9ce")),
                            ("FONTNAME", (4, index), (-1, index), "Helvetica-Bold")])
        story.append(Table(rows, colWidths=(39, 70, 70, 60, 119, 119), style=TableStyle(styling), hAlign="LEFT"))
        story.append(Spacer(1, 9))
        story.append(Paragraph(f"Classifying AstroSage's own printed longitudes independently reproduces "
                               f"{printed_agree} of {4 * count} published lord fields on this page.", small))
        if group == "cusps":
            sid_time = sexagesimal(ref["printed_sidereal_time"], ":")
            obliquity = swe.calc_ut(jd, swe.ECL_NUT)[0][0]
            sid_cusps, _ = swe.houses_armc(sid_time * 15, tables.latitude, obliquity, b"P")
            repeated = [kp_row(n, sid_cusps[n - 1] - tables.ayanamsa_degrees, "printed sidereal time") for n in (3, 9)]
            sid_seconds = (swe.sidtime(jd) + tables.longitude / 15) % 24 * 3600
            hour, seconds = divmod(sid_seconds, 3600)
            minute, second = divmod(seconds, 60)
            story.extend([Paragraph("Why cusps 3 and 9 need review", subhead),
                          Paragraph("The Jupiter-to-Saturn SS boundary lies at 293°35'56.67\" for cusp 3 "
                                    "and 113°35'56.67\" for cusp 9. The paired cusps fall on opposite sides "
                                    "of that boundary in the two calculations.", body),
                          Paragraph(f"The printed local sidereal time is {ref['printed_sidereal_time']}. "
                                    f"Swiss Ephemeris gives {int(hour):02d}:{int(minute):02d}:{second:05.2f}. "
                                    f"As a sensitivity check, using the printed sidereal time with Placidus gives "
                                    f"{dms_text(repeated[0].degree)} and {dms_text(repeated[1].degree)}, "
                                    f"both with SS {repeated[0].ss}. The main tables use the recorded birth time.", body)])
        else:
            story.extend([Paragraph("Scope of the match", subhead),
                          Paragraph(f"Across both pages, {checks} of 96 lord fields agree. "
                                    "Uranus has the largest longitude difference. A shared lord chain can span many "
                                    "arcseconds, so it does not establish agreement in degree or event timing.", body),
                          Paragraph("Page 3 contains the traditional Lahiri chart. The PDF does not identify "
                                    "its planetary ephemeris, file version or Placidus implementation.", small)])
        story.append(Paragraph("RASH = sign lord · NAK = nakshatra lord · SUB = sub lord · SS = sub-sub lord", small))
    doc.build(story)
    return buf.getvalue()


def require_private_output() -> None:
    if not PRIVATE_OUTPUT_SUPPORTED:
        raise OSError("The private KP benchmark requires POSIX owner checks and directory-relative, exclusive file creation.")


def write_private_pdfs(directory: Path, worksheet: bytes, comparison: bytes) -> None:
    require_private_output()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory_fd = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory_fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise PermissionError("Choose an owner-private benchmark directory (mode 0700).")
        with ExitStack() as rollback:
            for name, content in (("Saswad-KP-tables.pdf", worksheet), ("Saswad-KP-comparison.pdf", comparison)):
                fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory_fd)
                rollback.callback(os.unlink, name, dir_fd=directory_fd)
                with os.fdopen(fd, "wb") as target:
                    target.write(content)
            rollback.pop_all()
    finally:
        os.close(directory_fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Directory for the two private benchmark PDFs")
    args = parser.parse_args()
    require_private_output()
    ref = json.loads(REFERENCE.read_text())
    chart = calculate_chart(BirthData(**ref["birth"], ephemeris_policy="strict_swiss"))
    tables = kp_tables(chart)
    comparison = comparison_pdf(ref, tables, chart.metadata.julian_day_ut)
    write_private_pdfs(args.output, kp_pdf(tables), comparison)


if __name__ == "__main__":
    main()
