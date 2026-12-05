from __future__ import annotations

from typing import Literal

from astai.engine.constants import DIGNITY_SIGNS, NAKSHATRAS, VIMSHOTTARI_LORDS
from astai.engine.nakshatra import nakshatra_pada, sub_lords
from astai.models import ChartResponse, Frozen, NodeModel, PlanetPosition


Marker = Literal["Ex", "Db", "R", "C"]
D1_MARKER_KEY = "D1 markers · Ex exalted · Db debilitated · R retrograde · C combust"
D1_MOTION_NOTE = (
    "R follows negative longitudinal speed. Retrograde motion is implicit for mean Rahu and Ketu."
)
SUB_LORD_METHOD = (
    "Star, sub and sub-sub lords use unrounded Lahiri sidereal longitude and Vimshottari proportions."
)
# V3.1 K5, direct and retrograde combustion limits in degrees.
_COMBUSTION_ORBS = {
    "Moon": (12, 12),
    "Mars": (17, 17),
    "Mercury": (14, 12),
    "Jupiter": (11, 11),
    "Venus": (10, 8),
    "Saturn": (15, 15),
}
_EXALTATION_END = {"Moon": 3, "Mercury": 15}


class NatalPosition(Frozen):
    body: str
    sign: str
    dms: str
    nakshatra: str
    pada: int
    star_lord: str
    sub_lord: str
    sub_sub_lord: str
    markers: tuple[Marker, ...]
    source: str
    sun_separation: float | None = None
    combustion_limit: int | None = None


def planet_label(body: str, markers: tuple[Marker, ...], *, compact: bool = False) -> str:
    name = body[:2] if compact else body
    if not markers:
        return name
    if compact:
        return f"{name}({','.join(markers)})"
    return f"{name} ({', '.join(markers)})"


def _planet_state(planet: PlanetPosition, sun: float | None, nodes: NodeModel):
    markers: list[Marker] = []
    signs = DIGNITY_SIGNS.get(planet.body)
    if signs:
        exalted, debilitated = signs
        if planet.sign == exalted and planet.sign_degree < _EXALTATION_END.get(planet.body, 30):
            markers.append("Ex")
        elif planet.sign == debilitated:
            markers.append("Db")
    retrograde = planet.speed_longitude < 0
    if retrograde and not (nodes == "mean" and planet.body in ("Rahu", "Ketu")):
        markers.append("R")
    orbs = _COMBUSTION_ORBS.get(planet.body)
    if sun is None or orbs is None:
        return tuple(markers), None, None
    distance = abs(planet.longitude_sidereal - sun)
    separation = min(distance, 360 - distance)
    limit = orbs[1] if retrograde else orbs[0]
    if separation <= limit:
        markers.append("C")
    return tuple(markers), separation, limit


def natal_positions(chart: ChartResponse) -> tuple[NatalPosition, ...]:
    """Project the unrounded natal positions once, including the ascendant."""
    sun = next((p.longitude_sidereal for p in chart.planets if p.body == "Sun"), None)
    positions = []
    for i, point in enumerate((chart.ascendant, *chart.planets)):
        star_index, pada = nakshatra_pada(point.longitude_sidereal)
        sub, sub_sub = sub_lords(point.longitude_sidereal)
        if isinstance(point, PlanetPosition):
            name, source = point.body, f"/planets/{i - 1}"
            markers, separation, limit = _planet_state(point, sun, chart.input.node_model)
        else:
            name, source = "ASC", "/ascendant"
            markers, separation, limit = (), None, None
        positions.append(
            NatalPosition(
                body=name,
                sign=point.sign,
                dms=point.dms.text,
                nakshatra=NAKSHATRAS[star_index],
                pada=pada,
                star_lord=VIMSHOTTARI_LORDS[star_index % 9],
                sub_lord=sub,
                sub_sub_lord=sub_sub,
                markers=markers,
                source=source,
                sun_separation=separation,
                combustion_limit=limit,
            )
        )
    return tuple(positions)


def combustion_note(positions: tuple[NatalPosition, ...]) -> str:
    examples = [
        f"{row.body} {row.sun_separation:.3f}° (limit {row.combustion_limit}°)"
        for row in positions
        if "C" in row.markers and row.sun_separation is not None
    ]
    return "Combust · angular distance from the Sun · " + ", ".join(examples) if examples else ""


def planetary_position_rows(chart: ChartResponse) -> list[dict[str, object]]:
    """Build the positions table with the ascendant first."""
    rows = []
    for point, detail in zip((chart.ascendant, *chart.planets), natal_positions(chart), strict=True):
        planet = isinstance(point, PlanetPosition)
        tropical = (
            point.longitude_tropical
            if planet
            else (point.longitude_sidereal + chart.metadata.ayanamsa_degrees) % 360
        )
        rows.append(
            {
                "Body": detail.body if planet else "ASC (Ascendant)",
                "Sign": detail.sign,
                "DMS": detail.dms,
                "Sidereal °": round(point.longitude_sidereal, 9),
                "Tropical °": round(tropical, 9),
                "Nakshatra": detail.nakshatra,
                "Pada": detail.pada,
                "Star Lord": detail.star_lord,
                "Sub Lord": detail.sub_lord,
                "Sub Sub Lord": detail.sub_sub_lord,
                "Speed °/day": round(point.speed_longitude, 9) if planet else None,
                "Retrograde": point.retrograde if planet else None,
                "Backend": point.ephemeris_backend if planet else "geometry",
            }
        )
    return rows


def lagna_house_rows(chart: ChartResponse) -> list[dict[str, object]]:
    """Build the Lagna/D1 table with the Moon-sign star and planetary markers."""
    moon = next((planet for planet in chart.planets if planet.body == "Moon"), None)
    labels = {p.body: planet_label(p.body, p.markers) for p in natal_positions(chart)}
    return [
        {
            "House": house.house,
            "Sign": f"{house.sign} ★" if moon and house.sign_index == moon.sign_index else house.sign,
            "Planets": ", ".join(labels.get(body, body) for body in house.planets) or "—",
        }
        for house in chart.whole_sign_houses
    ]
