"""Read audited chart rows without recomputing planetary placements or period boundaries."""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone

from astai.engine.constants import SIGNS
from astai.engine.vargas import SPEC_BY_CODE
from astai.models import ChartResponse, DashaPeriod, Frozen
from astai.presentation import Marker, NatalPosition, natal_positions


CAREER_CHARTS = ("D1", "D9", "D10")


def audited(chart, code):
    return any(a.code == code and a.status not in {"WARNING", "NOT_COMPUTED"} for a in chart.audit)


class SignCell(Frozen):
    sign: str
    house: int
    bodies: tuple[str, ...]


class ChartDiagram(Frozen):
    code: str
    name: str
    ascendant: str
    method: str
    source: str
    cells: tuple[SignCell, ...]
    sensitivity: str | None
    planet_markers: dict[str, tuple[Marker, ...]] | None = None


def verified_natal_positions(chart: ChartResponse) -> tuple[NatalPosition, ...]:
    if audited(chart, "ASTRONOMY_COMPUTED") and audited(chart, "SIDEREAL_STANDARD"):
        return natal_positions(chart)
    return ()


def available_vargas(chart: ChartResponse, omissions=()):
    """An empty cell is meaningful only if all the chart's expected bodies were placed."""
    if not audited(chart, "SHODASHAVARGA"):
        return {}
    expected = Counter(p.body for p in chart.planets)
    codes = Counter(v.varga for v in chart.shodashavarga)
    available = {}
    for i, v in enumerate(chart.shodashavarga):
        if not expected or v.varga not in SPEC_BY_CODE or codes[v.varga] != 1:
            continue
        if v.varga in omissions or f"{v.varga}.placements" in omissions:
            continue
        if any(k.startswith(v.varga + ".") and k.endswith(".placement") for k in omissions):
            continue
        if not 0 <= v.ascendant_sign_index < 12 or SIGNS[v.ascendant_sign_index] != v.ascendant_sign:
            continue
        if Counter(p.body for p in v.placements) != expected:
            continue
        if any(
            not 0 <= p.sign_index < 12
            or p.sign != SIGNS[p.sign_index]
            or p.house != (p.sign_index - v.ascendant_sign_index) % 12 + 1
            for p in v.placements
        ):
            continue
        available[v.varga] = (i, v)
    return available


def diagrams(chart: ChartResponse, omissions=(), *, codes=None, positions=None) -> tuple[ChartDiagram, ...]:
    result = []
    for index, v in available_vargas(chart, omissions).values():
        if codes is not None and v.varga not in codes:
            continue
        cells = tuple(
            SignCell(
                sign=sign,
                house=(i - v.ascendant_sign_index) % 12 + 1,
                bodies=tuple(p.body for p in v.placements if p.sign == sign),
            )
            for i, sign in enumerate(SIGNS)
        )
        markers = None
        if v.varga == "D1":
            rows = verified_natal_positions(chart) if positions is None else positions
            if rows:
                markers = {p.body: p.markers for p in rows if p.markers}
        result.append(
            ChartDiagram(
                code=v.varga,
                name=v.name,
                ascendant=v.ascendant_sign,
                method=v.methodology,
                source=f"/shodashavarga/{index}",
                cells=cells,
                sensitivity=v.sensitivity_note,
                planet_markers=markers,
            )
        )
    return tuple(result)


@dataclass(frozen=True)
class ReportCharts:
    diagrams: tuple[ChartDiagram, ...]
    positions: tuple[NatalPosition, ...]
    source_note: str = ""


def report_charts(report, snapshot=None) -> ReportCharts:
    charts, positions = report.diagrams, report.natal_positions
    if snapshot is None or (snapshot.chart_id, snapshot.snapshot_id) != (report.chart_id, report.snapshot_id):
        return ReportCharts(charts, positions)
    if "natal_positions" not in report.model_fields_set:
        positions = verified_natal_positions(snapshot.chart)
    if "diagrams" not in report.model_fields_set:
        charts = diagrams(snapshot.chart, snapshot.omissions, codes=CAREER_CHARTS, positions=positions)
    else:
        for index, chart in enumerate(charts):
            if chart.code == "D1" and "planet_markers" not in chart.model_fields_set:
                natal = diagrams(snapshot.chart, snapshot.omissions, codes=("D1",), positions=positions)
                if natal and (chart.cells, chart.ascendant) == (natal[0].cells, natal[0].ascendant):
                    marked = chart.model_copy(update={"planet_markers": natal[0].planet_markers})
                    charts = (*charts[:index], marked, *charts[index + 1:])
                break
    note = ""
    if (charts, positions) != (report.diagrams, report.natal_positions):
        note = f"Supplemental chart details are projected from saved chart {snapshot.chart_id}."
    return ReportCharts(charts, positions, note)


class PeriodRow(Frozen):
    level: str
    lord: str
    parents: tuple[str, ...]
    start: datetime
    end: datetime
    source: str

    def contains(self, instant: datetime):
        return (
            self.start.astimezone(timezone.utc)
            <= instant.astimezone(timezone.utc)
            < self.end.astimezone(timezone.utc)
        )


def period_rows(chart: ChartResponse, level: str, parent: PeriodRow | None = None):
    if not audited(chart, "VIMSHOTTARI"):
        return ()
    field = {"MD": "mahadashas", "AD": "antardashas", "PD": "pratyantardashas"}[level]
    rows: list[DashaPeriod] = getattr(chart.vimshottari, field)
    path = (*parent.parents, parent.lord) if parent else ()
    result = []
    for i, p in enumerate(rows):
        if p.level != level or p.start >= p.end or tuple(p.parent_path) != path:
            continue
        if parent and not (parent.start <= p.start and p.end <= parent.end):
            continue
        result.append(
            PeriodRow(
                level=level,
                lord=p.lord,
                parents=path,
                start=p.start,
                end=p.end,
                source=f"/vimshottari/{field}/{i}",
            )
        )
    return tuple(result)


def period_gaps(rows, start, end):
    """Return uncovered ranges within the published part of a parent interval."""
    cursor = start
    gaps = []
    for row in sorted(rows, key=lambda r: r.start):
        if row.start >= end:
            break
        if cursor < row.start:
            gaps.append((cursor, row.start))
        cursor = max(cursor, row.end)
    if cursor < end:
        gaps.append((cursor, end))
    return gaps


def enabled_views(chart: ChartResponse, omissions=()):
    astro = audited(chart, "ASTRONOMY_COMPUTED")
    sidereal = audited(chart, "SIDEREAL_STANDARD")
    divisions = available_vargas(chart, omissions)
    sav = chart.ashtakavarga
    raw_sav = (
        audited(chart, "ASHTAKAVARGA_RAW")
        and tuple(sav.sign_order) == SIGNS
        and len(sav.sarva_points_by_sign) == 12
        and sum(sav.sarva_points_by_sign) == sav.sarva_total == 337
    )
    candidates = [
        (
            "Natal charts",
            "Planetary positions",
            astro and bool(chart.planets),
            chart.metadata.actual_ephemeris_backend,
        ),
        ("Natal charts", "Lagna (D1)", sidereal and bool(chart.whole_sign_houses), "Whole Sign"),
        (
            "Natal charts",
            "Bhava / Chalit",
            audited(chart, "SRIPATI_BHAVA_CHALIT") and bool(chart.bhava_chalit.houses),
            chart.bhava_chalit.methodology,
        ),
        (
            "Natal charts",
            "Placidus cusps",
            sidereal and bool(chart.placidus_cusps),
            "Lahiri sidereal Placidus",
        ),
        (
            "KP system", "KP positions", (astro and bool(chart.planets)) or (sidereal and bool(chart.placidus_cusps)),
            "KP New natal tables and significators · Swiss Krishnamurti consultation ruling planets",
        ),
        (
            "Divisions and strength",
            "Shodashavarga",
            bool(divisions),
            f"{len(divisions)} available divisional charts",
        ),
        ("Divisions and strength", "Ashtakavarga", raw_sav, sav.methodology),
        ("Divisions and strength", "Kala Bala", chart.kala_bala is not None and audited(chart, "KALA_BALA"),
         "V3.1 temporal strength · seven classical planets · virupas"),
        (
            "Calendar and periods",
            "Panchanga",
            astro and bool(chart.panchanga.tithi_name),
            "Vara, Tithi, Karana, Yoga and lunar position",
        ),
        (
            "Calendar and periods",
            "Vimshottari",
            bool(period_rows(chart, "MD")),
            chart.vimshottari.methodology,
        ),
        ("Audit", "Audit", True, "Calculation settings and gate results"),
    ]
    return [(group, name, method) for group, name, enabled, method in candidates if enabled]
