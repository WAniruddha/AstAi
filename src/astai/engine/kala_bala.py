"""Temporal strength under the V3.1 solar-ingress convention."""

from datetime import datetime, timedelta, timezone
from itertools import combinations
from typing import Literal

from astai.engine.constants import DAY_LORDS, SIGNS, VEDIC_BODIES
from astai.models import KalaBala, KalaBalaRow, KalaIngress, KalaSolarPeriod, PlanetPosition, PlanetaryWar

AYANA_OBLIQUITY = 23.45
CLASSICAL = VEDIC_BODIES[:7]
HORA_ORDER = ("Sun", "Venus", "Mercury", "Moon", "Saturn", "Jupiter", "Mars")
THIRD_LORDS = {"Day": ("Mercury", "Sun", "Saturn"), "Night": ("Moon", "Venus", "Mars")}
SolarEvent = tuple[datetime, Literal["Day", "Night"]]


def solar_period(local: datetime, events: list[SolarEvent]) -> KalaSolarPeriod:
    """Sunrise starts the new Vara and first fixed-length Hora. Compare real elapsed UT across DST."""
    instant = local.astimezone(timezone.utc)
    ordered = sorted(events, key=lambda event: event[0].astimezone(timezone.utc))
    before = [event for event in ordered if event[0].astimezone(timezone.utc) <= instant]
    after = [event for event in ordered if event[0].astimezone(timezone.utc) > instant]
    rise = next((stamp for stamp, phase in reversed(before) if phase == "Day"), None)
    vara = hora_lord = number = None
    if rise is not None:
        vara = DAY_LORDS[rise.weekday()]
        index = (instant - rise.astimezone(timezone.utc)) // timedelta(hours=1)
        number = index + 1
        hora_lord = HORA_ORDER[(HORA_ORDER.index(vara) + index) % 7]
    start = end = phase = third = third_lord = None
    if before and after and before[-1][1] != after[0][1]:
        start, phase = before[-1]
        end = after[0][0]
        elapsed = instant - start.astimezone(timezone.utc)
        duration = end.astimezone(timezone.utc) - start.astimezone(timezone.utc)
        third = 1 + (3 * elapsed) // duration
        third_lord = THIRD_LORDS[phase][third - 1]
    return KalaSolarPeriod(sunrise=rise, vara_lord=vara, hora_number=number, hora_lord=hora_lord, phase=phase,
                           interval_start=start, interval_end=end, third=third, third_lord=third_lord)


def _arc(a: float, b: float) -> float:
    difference = abs(a - b)
    return min(difference, 360 - difference)


def planetary_wars(longitudes: dict[str, float]) -> tuple[PlanetaryWar, ...]:
    pairs = []
    for a, b in combinations(("Mars", "Mercury", "Jupiter", "Venus", "Saturn"), 2):
        separation = _arc(longitudes[a], longitudes[b])
        if separation < 1:
            pairs.append(PlanetaryWar(planets=(a, b), separation_degrees=separation))
    return tuple(pairs)


def _ayana(body: str, declination: float | None) -> float | None:
    if declination is None:
        return None
    if body in ("Moon", "Saturn"):
        declination = -declination
    elif body == "Mercury":
        declination = abs(declination)
    strength = 30 * (1 + declination / AYANA_OBLIQUITY)
    return max(0.0, min(60.0, strength)) * (2 if body == "Sun" else 1)


def _award(body: str, lord: str | None, value: int) -> float | None:
    return None if lord is None else value * (body == lord)


def _ingress(stamp: datetime | None, sign: str) -> KalaIngress | None:
    return KalaIngress(sign=sign, local_time=stamp, weekday_lord=DAY_LORDS[stamp.weekday()]) if stamp else None


def calculate_kala_bala(local: datetime, longitude: float, planets: list[PlanetPosition],
                        declinations: dict[str, float], events: list[SolarEvent],
                        centre_events: list[SolarEvent] | None, month: datetime | None, year: datetime | None) -> KalaBala:
    utc = local.astimezone(timezone.utc)
    hours_ut = (utc - utc.replace(hour=0, minute=0, second=0, microsecond=0)).total_seconds() / 3600
    mean_hours = (hours_ut + longitude / 15) % 24
    day_strength = 5 * min(mean_hours, 24 - mean_hours)
    positions = {p.body: p for p in planets}
    elongation = _arc(positions["Sun"].longitude_tropical, positions["Moon"].longitude_tropical)
    month_ingress = _ingress(month, positions["Sun"].sign)
    year_ingress = _ingress(year, SIGNS[0])
    solar = solar_period(local, events)
    centre = solar_period(local, centre_events) if centre_events is not None else None
    wars = planetary_wars({body: positions[body].longitude_tropical for body in CLASSICAL})
    involved = {body for pair in wars for body in pair.planets}
    warnings = []
    if solar.sunrise is None:
        warnings.append("The preceding local sunrise is unavailable for Vara and Hora.")
    if solar.third is None:
        warnings.append("A verified sunrise–sunset interval is unavailable for Tribhaga.")
    if month is None or year is None:
        warnings.append("A sidereal solar ingress could not be verified on the chart’s backend.")
    if len(declinations) != 7:
        warnings.append("A planetary declination could not be verified on the chart’s backend.")
    if wars:
        warnings.append("V3.1 records zero Yuddha pending a verified war adjustment. Totals for the paired planets are withheld.")
    rows = []
    for body in CLASSICAL:
        natonnata = day_strength if body in ("Sun", "Jupiter", "Venus") else 60 - day_strength
        paksha = 60 - elongation / 3 if body in ("Sun", "Mars", "Saturn") else elongation / 3
        parts = dict(natonnata=60 if body == "Mercury" else natonnata,
                     paksha=paksha * (2 if body == "Moon" else 1),
                     tribhaga=60 if body == "Jupiter" else _award(body, solar.third_lord, 60),
                     vara=_award(body, solar.vara_lord, 45), hora=_award(body, solar.hora_lord, 60),
                     masa=_award(body, month_ingress.weekday_lord if month_ingress else None, 30),
                     abda=_award(body, year_ingress.weekday_lord if year_ingress else None, 15),
                     ayana=_ayana(body, declinations.get(body)))
        subtotal = sum(parts.values()) if None not in parts.values() else None
        rows.append(KalaBalaRow(planet=body, **parts, yuddha=0.0, before_yuddha_virupas=subtotal,
                                total_virupas=None if body in involved else subtotal, declination_degrees=declinations.get(body)))
    return KalaBala(local_mean_hours=mean_hours, sun_moon_separation_degrees=elongation, ayana_obliquity_degrees=AYANA_OBLIQUITY,
                    solar=solar, disc_centre=centre, month_ingress=month_ingress, year_ingress=year_ingress,
                    war_pairs=wars, warnings=tuple(warnings), rows=tuple(rows))
