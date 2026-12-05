"""Career evidence v1, projected from a completed calculator response."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

from astai import __version__
from astai.engine.constants import SIGNS
from astai.models import BirthData, ChartResponse, DashaPeriod, VargaChart

Nonblank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ProductBirthData(BirthData):
    name: Nonblank
    place_name: Nonblank


CoordinateSource = Literal["city_reference", "manual_override", "caller_supplied"]


class SnapshotRequest(BaseModel):
    birth: ProductBirthData
    as_of: AwareDatetime


class HouseEvidence(BaseModel):
    sign: str
    lord: str
    occupants: list[str]


class PlacementEvidence(BaseModel):
    sign: str
    house: int = Field(ge=1, le=12)


class ChartFact(BaseModel):
    """The dictionary key is the stable fact ID within a snapshot."""

    value: HouseEvidence | PlacementEvidence | DashaPeriod | int | float
    units: Literal["placement", "house", "degrees", "bindus", "period"]
    framework: str
    method: str
    status: Literal["C"] = "C"
    sources: list[str]  # JSON pointers into ChartSnapshot.chart
    audit_code: str


class Omission(BaseModel):
    status: Literal["O"] = "O"
    reason: str


class ChartSnapshot(BaseModel):
    schema_version: Literal["career-chart.v1"] = "career-chart.v1"
    engine_version: str
    chart_id: str
    snapshot_id: str
    as_of: AwareDatetime
    coordinate_source: CoordinateSource
    chart: ChartResponse
    facts: dict[str, ChartFact]
    omissions: dict[str, Omission]


# Kundali Master Prompt V3.1, Appendix K1. The default is single rulership.
_SIGN_LORDS = {
    "Aries": "Mars", "Taurus": "Venus", "Gemini": "Mercury", "Cancer": "Moon",
    "Leo": "Sun", "Virgo": "Mercury", "Libra": "Venus", "Scorpio": "Mars",
    "Sagittarius": "Jupiter", "Capricorn": "Saturn", "Aquarius": "Saturn", "Pisces": "Jupiter",
}


def whole_sign_house_fact(sign: str, occupants: list[str], framework: str, sources: list[str],
               audit_code: str) -> ChartFact:
    return ChartFact(
        value=HouseEvidence(sign=sign, lord=_SIGN_LORDS[sign], occupants=occupants),
        units="house", framework=framework, method="whole_sign+k1_single_lord",
        sources=sources, audit_code=audit_code,
    )


def _varga_facts(varga: VargaChart, root: str) -> dict[str, ChartFact]:
    facts = {}
    framework = f"{varga.varga}.whole_sign"
    facts[f"{varga.varga}.ASC.placement"] = ChartFact(
        value=PlacementEvidence(sign=varga.ascendant_sign, house=1),
        units="placement", framework=framework, method=varga.methodology,
        sources=[f"{root}/ascendant_sign"], audit_code="SHODASHAVARGA",
    )
    for index, row in enumerate(varga.placements):
        key = f"{varga.varga}.{row.body}"
        path = f"{root}/placements/{index}"
        facts[f"{key}.placement"] = ChartFact(
            value=PlacementEvidence(sign=row.sign, house=row.house),
            units="placement", framework=framework, method=varga.methodology,
            sources=[path], audit_code="SHODASHAVARGA",
        )
        if varga.varga == "D10":
            # V3.1 E.5/X4. Both operands come from the unrounded amsa classification.
            facts[f"{key}.part_arc"] = _arc_fact(
                row.source_sign_degree - row.amsa_start_degree,
                [f"{path}/source_sign_degree", f"{path}/amsa_start_degree"],
            )
    if varga.varga == "D10":
        for house in (1, 6, 10):
            sign = SIGNS[(varga.ascendant_sign_index + house - 1) % 12]
            occupants = [row.body for row in varga.placements if row.house == house]
            facts[f"D10.H{house}"] = whole_sign_house_fact(
                sign, occupants, framework, [f"{root}/ascendant_sign_index", f"{root}/placements"],
                "SHODASHAVARGA",
            )
    return facts


def _arc_fact(degrees: float, sources: list[str]) -> ChartFact:
    if not 0 <= degrees < 3:
        raise ValueError("D10 within-part arc is outside [0, 3) degrees")
    return ChartFact(value=degrees, units="degrees", framework="D10.whole_sign",
                     method="v3.1.E5.within_part", sources=sources, audit_code="SHODASHAVARGA")


def _raw_sav_facts(chart: ChartResponse) -> dict[str, ChartFact]:
    facts = {}
    for index, sign in enumerate(chart.ashtakavarga.sign_order):
        facts[f"D1.SAV.{sign}"] = ChartFact(
            value=chart.ashtakavarga.sarva_points_by_sign[index], units="bindus",
            framework="D1.rashi", method=chart.ashtakavarga.methodology,
            sources=[f"/ashtakavarga/sarva_points_by_sign/{index}", f"/ashtakavarga/sign_order/{index}"],
            audit_code="ASHTAKAVARGA_RAW",
        )
    return facts


def _running_periods(chart: ChartResponse, instant: datetime) -> dict[str, ChartFact]:
    timeline = chart.vimshottari
    if timeline.coverage_end is None or instant >= timeline.coverage_end:
        return {}
    facts = {}
    parent_path: list[str] = []
    for field in ("mahadashas", "antardashas", "pratyantardashas"):
        for index, period in enumerate(getattr(timeline, field)):
            if period.parent_path == parent_path and period.start <= instant < period.end:
                facts[f"vimshottari.{period.level}"] = ChartFact(
                    value=period, units="period", framework="vimshottari",
                    method=timeline.methodology,
                    sources=[f"/vimshottari/{field}/{index}", "/vimshottari/year_days"],
                    audit_code="VIMSHOTTARI",
                )
                parent_path.append(period.lord)
                break
        else:
            return {}
    return facts


def project_snapshot(
    chart: ChartResponse, as_of: datetime, coordinate_source: CoordinateSource = "caller_supplied",
) -> ChartSnapshot:
    """Pin one analysis instant against the supplied chart, without recalculation."""
    if as_of.utcoffset() is None:
        raise ValueError("Analysis instant requires a UTC offset")
    instant = as_of.astimezone(timezone.utc)
    passed = {item.code for item in chart.audit if item.status not in ("WARNING", "NOT_COMPUTED")}
    if not {"ASTRONOMY_COMPUTED", "SIDEREAL_STANDARD"} <= passed:
        raise ValueError("Career projection requires audited natal positions and house methodology")

    facts = {}
    omissions = {
        "kp.sub_lords": Omission(reason="The planetary positions table uses Lahiri. KP planet and cusp subdivisions require the separate Krishnamurti ayanamsa."),
        "kp.significators": Omission(reason="Lahiri Placidus cusps alone do not supply KP subdivisions or significators."),
        "shadbala.total": Omission(reason="The integrated calculator has no complete strength profile."),
        "bhava_bala": Omission(reason="House strengths require verified strength components."),
        "jaimini": Omission(reason="Jaimini karakas and Arudha are unavailable in this engine."),
        "career.windows": Omission(reason="Predictive windows require verified transits and cross-system convergence."),
        "vimshottari.SD_PRANA": Omission(reason="The five-level path is calculated only at birth."),
        "D10.dikpala": Omission(reason="The K22 lookup is outside the verified career subset."),
    }
    tenth = next(((i,h) for i,h in enumerate(chart.whole_sign_houses) if h.house == 10), None)
    if tenth:
        index, house = tenth
        facts["D1.H10"] = whole_sign_house_fact(house.sign, house.planets, "D1.whole_sign",
            [f"/whole_sign_houses/{index}"], "SIDEREAL_STANDARD")
    else:
        omissions["D1.H10"] = Omission(reason="The natal tenth-house row is unavailable.")
    vargas = {varga.varga: (index, varga) for index, varga in enumerate(chart.vargas)}
    for code in ("D1", "D9", "D10"):
        if code not in vargas or "SHODASHAVARGA" not in passed:
            omissions[f"{code}.placements"] = Omission(reason=f"Audited {code} placements are unavailable.")
            continue
        index, varga = vargas[code]
        facts.update(_varga_facts(varga, f"/vargas/{index}"))
        if code == "D10":
            facts["D10.ASC.part_arc"] = _arc_fact(
                chart.ascendant.longitude_sidereal % 3.0, ["/ascendant/longitude_sidereal"],
            )

    sav = chart.ashtakavarga
    if (
        "ASHTAKAVARGA_RAW" in passed
        and tuple(sav.sign_order) == SIGNS
        and len(sav.sarva_points_by_sign) == 12
        and sum(sav.sarva_points_by_sign) == sav.sarva_total == 337
    ):
        facts.update(_raw_sav_facts(chart))
    else:
        omissions["D1.SAV"] = Omission(reason="Raw SAV requires an audited Aries–Pisces table totaling 337.")

    if chart.metadata.actual_ephemeris_backend != "moshier":
        omissions["ephemeris.file_identity"] = Omission(reason="The calculator records the backend and library version only.")
    timing = _running_periods(chart, instant) if "VIMSHOTTARI" in passed else {}
    if timing:
        facts.update(timing)
    else:
        omissions["vimshottari.MD_AD_PD"] = Omission(reason="No audited, complete MD/AD/PD path covers this instant within the published timeline.")

    # Include actual chart content so changed ephemeris results cannot alias the same revision.
    chart_id = hashlib.sha256(chart.model_dump_json().encode()).hexdigest()
    revision = f"career-chart.v1|{chart_id}|{instant.isoformat()}|{coordinate_source}"
    return ChartSnapshot(
        chart_id=chart_id, snapshot_id=hashlib.sha256(revision.encode()).hexdigest(),
        engine_version=__version__, as_of=instant, coordinate_source=coordinate_source, chart=chart, facts=facts, omissions=omissions,
    )
