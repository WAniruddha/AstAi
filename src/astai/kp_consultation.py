"""Ruling planets at the consultation's own civil time and geographical position."""

from datetime import datetime, timedelta
from typing import Literal

from pydantic import Field, NaiveDatetime

from astai.engine.astronomy import disc_centre_sunrise
from astai.engine.constants import SIGNS
from astai.kp import KPRow, KPTables, kp_row, krishnamurti_tables
from astai.kp_significators import NodeLink, kp_significators
from astai.models import BirthData, ChartResponse, EphemerisPolicy, Frozen, NodeModel


DAY_LORDS = ("Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Sun")


class Consultation(Frozen):
    local_datetime: NaiveDatetime
    timezone: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    elevation_m: float = Field(default=0, ge=-500, le=9000)
    place_name: str | None = None
    timezone_fold: Literal[0, 1] | None = None
    node_model: NodeModel = "mean"
    ephemeris_policy: EphemerisPolicy = "strict_swiss"

    def chart_input(self) -> BirthData:
        return BirthData(**self.model_dump(exclude={"local_datetime"}),
                         date_of_birth=self.local_datetime.date(), time_of_birth=self.local_datetime.time())


class RulingRole(Frozen):
    role: str
    planet: str | None
    source: str
    boundary_note: str | None = None

    def columns(self) -> dict[str, str]:
        return {"Consultation role": self.role, "Ruling planet": self.planet or "Unavailable",
                "Basis": self.source, "Boundary": self.boundary_note or "—"}


class ProfileDifference(Frozen):
    point: str
    field: str
    lahiri: str
    krishnamurti: str

    def description(self) -> str:
        return f"{self.point} {self.field.lower()}: Lahiri {self.lahiri}, Krishnamurti {self.krishnamurti}."


class SunriseComparison(Frozen):
    sunrise_local: datetime
    vedic_vara: str
    day_lord: str
    daylight: bool


def _sunrise_comparison(local: datetime, sunrise: datetime) -> SunriseComparison:
    after_rise = local >= sunrise
    day = local.date() - timedelta(days=int(not after_rise))
    return SunriseComparison(sunrise_local=sunrise, vedic_vara=day.strftime("%A"),
                             day_lord=DAY_LORDS[day.weekday()], daylight=after_rise)


class RulingPlanets(Frozen):
    method: Literal["kp-ruling-planets.v1"] = "kp-ruling-planets.v1"
    positions: KPTables
    timezone: str
    elevation_m: float
    calendar_weekday: str
    vedic_vara: str | None
    sunrise_local: datetime | None
    daylight_at_sunrise_boundary: bool | None
    disc_centre: SunriseComparison | None
    profile_differences: tuple[ProfileDifference, ...]
    roles: tuple[RulingRole, ...]
    node_links: tuple[NodeLink, ...]
    omissions: tuple[str, ...]

    def sunrise_notes(self) -> list[str]:
        if self.sunrise_local is None:
            return [f"Calendar weekday {self.calendar_weekday}. Sunrise unavailable."]
        notes = [f"Calendar weekday {self.calendar_weekday}. Upper-limb sunrise "
                 f"{self.sunrise_local.isoformat(timespec='seconds')}. Vedic Vara {self.vedic_vara}."]
        if self.daylight_at_sunrise_boundary is not None:
            phase = "day" if self.daylight_at_sunrise_boundary else "night"
            notes.append(f"Within three minutes of sunrise. Upper limb gives {phase} at consultation.")
        if self.disc_centre:
            other = self.disc_centre
            phase = "day" if other.daylight else "night"
            notes.append(f"Disc-centre sunrise {other.sunrise_local.isoformat(timespec='seconds')}. "
                         f"{other.vedic_vara}, ruled by {other.day_lord}, {phase} at consultation.")
        return notes


def _angle_role(label: str, point: KPRow | None, field: str, backend: str) -> RulingRole:
    if point is None:
        return RulingRole(role=label, planet=None, source="Audited position unavailable")
    span = 30 if field == "rash" else 360 / 27
    remainder = point.longitude % span
    distance = min(remainder, span - remainder) * 3600
    limit = 5 if backend == "moshier" else 1
    boundary = "sign" if field == "rash" else "star"
    note = f"{distance:.3f} arcsec from {boundary} boundary ({backend}, {limit} arcsec flag)" if distance <= limit else None
    return RulingRole(role=label, planet=getattr(point, field), source=f"{label.split()[0]} · {point.degree} · {field.upper()}",
                      boundary_note=note)


def ruling_planets(chart: ChartResponse) -> RulingPlanets:
    positions = krishnamurti_tables(chart)
    direct = kp_significators(positions)
    local = datetime.fromisoformat(positions.local_datetime)
    sunrise = chart.panchanga.sunrise_local
    omissions = []
    daylight = alternate = None
    if sunrise is not None and sunrise.date() == local.date():
        primary = _sunrise_comparison(local, sunrise)
        day_lord, vara = primary.day_lord, primary.vedic_vara
        if abs(local - sunrise) <= timedelta(minutes=3):
            daylight = primary.daylight
            centre = disc_centre_sunrise(chart.input)
            if centre is None:
                omissions.append("The disc-centre sunrise is unavailable on this date.")
            else:
                alternate = _sunrise_comparison(local, centre)
    else:
        sunrise = day_lord = vara = None
        omissions.append("No sunrise on this local civil date. The Vedic day lord is unavailable.")
    roles = [RulingRole(role="Day lord", planet=day_lord, source="Local apparent upper-limb sunrise")]
    differences = []
    for label, rows, name in (("Lagna", positions.cusps, 1), ("Moon", positions.planets, "Moon")):
        point = next((row for row in rows if row.label == name), None)
        if point is not None:
            lahiri_point = chart.ascendant if name == 1 else next(p for p in chart.planets if p.body == "Moon")
            lahiri = kp_row(name, lahiri_point.longitude_sidereal, "")
            for field, old, new in (("Sign", lahiri_point.sign, SIGNS[int(point.longitude // 30)]),
                                    ("Star lord", lahiri.nak, point.nak), ("Sub lord", lahiri.sub, point.sub)):
                if old != new:
                    differences.append(ProfileDifference(point=label, field=field, lahiri=old, krishnamurti=new))
        roles.extend((_angle_role(f"{label} sign lord", point, "rash", positions.backend),
                      _angle_role(f"{label} star lord", point, "nak", positions.backend)))
    if direct.omission:
        omissions.append(direct.omission)
    rulers = {role.planet for role in roles}
    return RulingPlanets(positions=positions, timezone=chart.input.timezone, elevation_m=chart.input.elevation_m,
                         calendar_weekday=local.strftime("%A"), vedic_vara=vara, sunrise_local=sunrise,
                         daylight_at_sunrise_boundary=daylight, disc_centre=alternate, profile_differences=tuple(differences),
                         roles=tuple(roles), node_links=tuple(link for link in direct.node_links if link.represents in rulers),
                         omissions=tuple(omissions))
