"""Reproduce the supplied Saswad AstroSage comparison using the configured Swiss files."""

import argparse
from contextlib import ExitStack
from dataclasses import dataclass
from io import BytesIO
import json
import math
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
CUSP_CONTROLS = REFERENCE.with_name("astrosage_kp_cusp_controls.json")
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


def cusps_at_printed_time(ref, tables, obliquity):
    armc = 15 * sexagesimal(ref["printed_sidereal_time"], ":")
    cusps, _ = swe.houses_armc(armc, tables.latitude, obliquity, b"P")
    return tuple(kp_row(n, cusp - tables.ayanamsa_degrees, "printed sidereal time")
                 for n, cusp in enumerate(cusps, 1))


def implied_meridian(house, tropical_longitude, latitude, obliquity):
    """Recover local sidereal angle from one Placidus cusp in these nonpolar reference charts."""
    # Use the opposite cusp for houses below the horizon. Above the horizon,
    # the hour angle is a signed fraction of the semidiurnal arc.
    if 2 <= house <= 6:
        house += 6
        tropical_longitude += 180
    hour_fraction = {7: 1, 8: 2 / 3, 9: 1 / 3, 10: 0, 11: -1 / 3, 12: -2 / 3, 1: -1}[house]
    longitude = math.radians(tropical_longitude)
    tilt = math.radians(obliquity)
    ascension = math.atan2(math.sin(longitude) * math.cos(tilt), math.cos(longitude))
    declination = math.asin(math.sin(longitude) * math.sin(tilt))
    semiarc = math.acos(-math.tan(math.radians(latitude)) * math.tan(declination))
    return math.degrees(ascension + hour_fraction * semiarc) % 360


@dataclass(frozen=True)
class CuspCheck:
    # Each difference records the cusp, field, published lord and calculated lord.
    at_printed_degrees: tuple[tuple[int, str, str, str], ...]
    at_birth: tuple[tuple[int, str, str, str], ...]
    at_printed_time: tuple[tuple[int, str, str, str], ...]
    printed_clock_spread: float  # seconds of local sidereal time
    birth_clock_error: float     # largest absolute error in seconds of local sidereal time


def cusp_differences(rows, published):
    if len(rows) != 12 or {row.label for row in rows} != set(range(1, 13)):
        raise ValueError("The cusp comparison requires all 12 numbered houses.")
    result = []
    for row in rows:
        fields = zip(("RASH", "NAK", "SUB", "SS"), published[str(row.label)][1:], codes(row), strict=True)
        for field, expected, actual in fields:
            if expected != actual:
                result.append((row.label, field, expected, actual))
    return tuple(result)


def check_cusps(ref, tables, jd):
    published = ref["cusps"]
    printed = [kp_row(int(n), sexagesimal(values[0], "-"), "printed degree") for n, values in published.items()]
    tilt = swe.calc_ut(jd, swe.ECL_NUT)[0][0]
    printed_time = cusps_at_printed_time(ref, tables, tilt)
    printed_tilt = sexagesimal(ref["printed_obliquity_dms"], "-")
    printed_offset = sexagesimal(ref["printed_ayanamsa_dms"], "-")
    printed_sid = 15 * sexagesimal(ref["printed_sidereal_time"], ":")
    birth_sid = 15 * swe.sidtime(jd) + tables.longitude

    def clock_errors(rows, offset, obliquity, sidereal_angle):
        errors = []
        for row in rows:
            meridian = implied_meridian(row.label, row.longitude + offset, tables.latitude, obliquity)
            errors.append(difference(meridian, sidereal_angle) / 15)
        return errors

    source_errors = clock_errors(printed, printed_offset, printed_tilt, printed_sid)
    birth_errors = clock_errors(tables.cusps, tables.ayanamsa_degrees, tilt, birth_sid)
    return CuspCheck(at_printed_degrees=cusp_differences(printed, published),
                     at_birth=cusp_differences(tables.cusps, published),
                     at_printed_time=cusp_differences(printed_time, published),
                     printed_clock_spread=max(source_errors) - min(source_errors),
                     birth_clock_error=max(map(abs, birth_errors)))


def require_reference_files(tables, files):
    if tables.backend != "swiss" or tables.ephemeris_files != tuple(files):
        actual = ", ".join(tables.ephemeris_files) or "no recorded file identities"
        raise ValueError(f"The Saswad comparison requires the pinned DE441 planetary and lunar files. "
                         f"Swiss Ephemeris reported {tables.backend} with {actual}. "
                         "Check ASTAI_EPHE_PATH and SE_EPHE_PATH.")


def reference_calculation(birth, files):
    chart = calculate_chart(BirthData(**birth, ephemeris_policy="strict_swiss"))
    tables = kp_tables(chart)
    require_reference_files(tables, files)
    return tables, chart.metadata.julian_day_ut


def reference_details(ref, tables, style):
    return [*kp_chart_details(tables, style),
            Paragraph(f"Reference PDF {escape(ref['source_file'])} · Birth details page {ref['birth_page']} · "
                      f"KP positions page {ref['kp_page']}", style),
            Paragraph(f"PDF SHA-256 {escape(ref['source_sha256'])}", style)]


def comparison_table(rows, widths, extra_styles=()):
    style = [
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.3), ("FONT", (0, 1), (-1, -1), "Helvetica", 8.4),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), (colors.white, PALE)), ("TEXTCOLOR", (0, 1), (-1, -1), INK),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), *extra_styles,
    ]
    return Table(rows, colWidths=widths, style=TableStyle(style), hAlign="LEFT")


def cusp_review(ref, tables, jd, subhead, body, small):
    files = ref["swiss_reference_files"]
    sensitivity = [["Time (IST) or source", "Cusp 3", "SS", "Cusp 9", "SS"]]
    names = {code: name for name, code in CODES.items()}
    published = [f"AstroSage p. {ref['kp_page']}"]
    for house in ("3", "9"):
        degree, _, _, _, ss = ref["cusps"][house]
        published.extend([dms_text(absolute_dms(sexagesimal(degree, "-"))), names[ss]])
    sensitivity.append(published)
    for clock in (ref["birth"]["time_of_birth"], "13:36:59.52", "13:36:59.53"):
        replay = tables
        if clock != ref["birth"]["time_of_birth"]:
            replay, _ = reference_calculation({**ref["birth"], "time_of_birth": clock}, files)
        third, ninth = replay.cusps[2], replay.cusps[8]
        sensitivity.append([clock, dms_text(third.degree), third.ss, dms_text(ninth.degree), ninth.ss])

    cases = [(tables.place_name, check_cusps(ref, tables, jd))]
    sources = []
    control_notes = []
    for control in json.loads(CUSP_CONTROLS.read_text()):
        control_tables, control_jd = reference_calculation(control["birth"], files)
        check = check_cusps(control, control_tables, control_jd)
        cases.append((control_tables.place_name, check))
        url = f"{control['source_url']}#page={control['kp_page']}"
        sources.append(f'<a href="{escape(url)}" color="#255965"><u>{escape(control_tables.place_name)}, '
                       f'page {control["kp_page"]}</u></a>')
        if check.at_birth:
            control_notes.append(Paragraph(escape(control_tables.birth_settings()), small))
        for house, field, expected, actual in check.at_birth:
            printed_degree = sexagesimal(control["cusps"][str(house)][0], "-")
            actual_degree = control_tables.cusps[house - 1].degree
            control_notes.append(Paragraph(
                f"Cusp {house} · PDF {dms_text(absolute_dms(printed_degree))}, {field} {names[expected]} · "
                f"AstAI {dms_text(actual_degree)}, {field} {names[actual]}", small))
    summary = [["Chart", "Printed degree", "Birth time", "Printed SID", "Clock spread (s)"]]
    for name, check in cases:
        matches = [f"{48 - len(errors)}/48" for errors in (check.at_printed_degrees, check.at_birth, check.at_printed_time)]
        summary.append([name, *matches, f"{check.printed_clock_spread:.2f}"])
    max_error = max(check.birth_clock_error for _, check in cases)
    precision = "under 0.001 s" if max_error < 0.001 else f"{max_error:.3f} s"
    return [
        Paragraph("Which side of the boundary?", subhead),
        Paragraph("Saswad's recorded birth time is 13:37:00 IST. The two earlier test instants straddle the "
                  "Jupiter-to-Saturn boundary. Both display the same whole arcsecond. AstAI assigns the "
                  "sub-sub lord (SS) using the full longitude.", body),
        comparison_table(sensitivity, (98, 100, 68, 100, 68)),
        Paragraph("Does the printed sidereal time explain the other charts?", subhead),
        Paragraph("Each chart has 48 cusp lord fields. The three counts show agreement using the PDF's own degrees, "
                  "AstAI's birth calculation, and Placidus with only the local sidereal time (SID) set to the printed value.", body),
        comparison_table(summary, (67, 98, 87, 91, 108)),
        Spacer(1, 6),
        Paragraph("Clock spread is the range of sidereal times implied by the 12 printed cusps at the published "
                  "latitude, obliquity and KP offset. Each PDF implies several times, so matching all its degrees "
                  "requires another explanation. With AstAI's own inputs, each cusp recovers its chart's "
                  f"sidereal time with an error of {precision}.", small),
        Paragraph("Published comparison charts · " + " · ".join(sources), small),
        Paragraph("For the astrologer", subhead),
        Paragraph("Recalculate Saswad cusps 3 and 9 at the recorded time, then Delhi cusp 6. Record the software "
                  "version, house system, ayanamsa, sidereal time, cusp degrees and SS. Which result would you "
                  "use for timing, and why?", body),
        *control_notes,
    ]


def comparison_pdf(ref, tables, jd):
    require_reference_files(tables, ref["swiss_reference_files"])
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
                      *reference_details(ref, tables, small),
                      Paragraph(f"{'Cuspal' if group == 'cusps' else 'Planetary'} positions", subhead),
                      Paragraph(f"All four lords agree on <b>{count - len(disagreements)} of {count}</b> rows. "
                                "The difference column gives AstAI minus AstroSage in arcseconds. "
                                "Both lord columns read RASH, NAK, SUB, SS from left to right.", body)])
        styling = [("ALIGN", (3, 1), (3, -1), "RIGHT")]
        for index in disagreements:
            styling.extend([("BACKGROUND", (0, index), (-1, index), colors.HexColor("#fbe9ce")),
                            ("FONTNAME", (4, index), (-1, index), "Helvetica-Bold")])
        story.append(comparison_table(rows, (39, 70, 70, 60, 119, 119), styling))
        story.append(Spacer(1, 9))
        story.append(Paragraph(f"Classifying AstroSage's own printed longitudes independently reproduces "
                               f"{printed_agree} of {4 * count} published lord fields on this page.", small))
        if group == "cusps":
            obliquity = swe.calc_ut(jd, swe.ECL_NUT)[0][0]
            sid_cusps = cusps_at_printed_time(ref, tables, obliquity)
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
                                    f"{dms_text(sid_cusps[2].degree)} and {dms_text(sid_cusps[8].degree)}, "
                                    f"both with SS {sid_cusps[2].ss}. The main tables use the recorded birth time.", body)])
        else:
            story.extend([Paragraph("Scope of the match", subhead),
                          Paragraph(f"Across both pages, {checks} of 96 lord fields agree. "
                                    "Uranus has the largest longitude difference. A shared lord chain can span many "
                                    "arcseconds, so it does not establish agreement in degree or event timing.", body),
                          Paragraph("AstroSage's page 3 contains the traditional Lahiri chart. The PDF does not identify "
                                    "its planetary ephemeris, file version or Placidus implementation.", small)])
        story.append(Paragraph("RASH = sign lord · NAK = nakshatra lord · SUB = sub lord · SS = sub-sub lord", small))
    story.extend([PageBreak(), Paragraph("KP cusps for astrologer review", heading),
                  *reference_details(ref, tables, small), *cusp_review(ref, tables, jd, subhead, body, small)])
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
