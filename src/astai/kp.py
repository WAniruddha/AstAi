"""KP positions from the same birth instant and apparent longitudes as the audited chart."""

from datetime import date
from math import floor

from astai.chart_explorer import audited
from astai.engine.constants import BODIES, SIGN_LORDS, SIGNS, VEDIC_BODIES, VIMSHOTTARI_LORDS
from astai.engine.nakshatra import nakshatra_pada, sub_lords, zodiac_longitude
from astai.models import ChartResponse, Frozen

KP_PROFILE = "KP New (AstroSage date convention)"
KP_KEY = ("Degree is absolute longitude from 000° Aries. RASH is the sign lord, NAK the nakshatra "
          "lord, SUB the sub lord and SS the sub-sub lord.")


def kp_new_ayanamsa(day: date) -> float:
    """Date-only convention published in AstroSage's standalone KP New calculator.

    Its within-year correction uses twelve nominal 30-day months. Use the local
    civil birth date, including at UT midnight crossings. See EPHEMERIS_SOURCES.md.
    """
    years = day.year - 1900
    annual_rate = 50.2388475
    quadratic = 0.000111
    jan1_arcsec = 1335 + years * (annual_rate + quadratic * years)
    nominal_days = 30 * (day.month - 1) + day.day - 1
    within_year_arcsec = nominal_days * (annual_rate + 20 * quadratic) / 365
    return 22 + (jan1_arcsec + within_year_arcsec) / 3600


def absolute_dms(longitude: float) -> str:
    seconds = floor(zodiac_longitude(longitude) * 3600 + 0.5) % (360 * 3600)
    degree, remainder = divmod(seconds, 3600)
    minute, second = divmod(remainder, 60)
    return f"{degree:03d}°{minute:02d}′{second:02d}″"


class KPRow(Frozen):
    label: int | str
    longitude: float
    degree: str
    rash: str
    nak: str
    sub: str
    ss: str
    source: str

    def columns(self, label: str) -> dict[str, str | int]:
        return {label: self.label, "Degree": self.degree, "RASH": self.rash,
                "NAK": self.nak, "SUB": self.sub, "SS": self.ss}


def kp_row(label: int | str, longitude: float, source: str) -> KPRow:
    longitude = zodiac_longitude(longitude)
    index, _ = nakshatra_pada(longitude)
    sub, ss = sub_lords(longitude)
    return KPRow(label=label, longitude=longitude, degree=absolute_dms(longitude),
                 rash=SIGN_LORDS[SIGNS[int(longitude // 30)]], nak=VIMSHOTTARI_LORDS[index % 9],
                 sub=sub, ss=ss, source=source)


class KPTables(Frozen):
    profile: str = KP_PROFILE
    house_system: str = "Placidus"
    ayanamsa_degrees: float
    backend: str
    library_version: str
    ephemeris_files: tuple[str, ...] = ()
    node_model: str
    local_datetime: str
    utc_datetime: str
    place_name: str | None = None
    latitude: float
    longitude: float
    cusps: tuple[KPRow, ...]
    planets: tuple[KPRow, ...]

    def settings(self) -> str:
        backend = {"swiss": "Swiss files", "moshier": "Moshier", "jpl": "JPL files"}.get(self.backend, self.backend)
        return (f"{self.profile} · ayanamsa {absolute_dms(self.ayanamsa_degrees)} · {self.house_system} · "
                f"{self.node_model} nodes · Swiss Ephemeris {self.library_version} · backend {backend}")

    def birth_settings(self) -> str:
        local = self.local_datetime.replace("T", " ")
        utc = self.utc_datetime.replace("T", " ").removesuffix("+00:00")
        place = f"{self.place_name} · " if self.place_name else ""
        return (f"{place}Birth {local} · {utc} UTC · "
                f"Latitude {self.latitude:.6f}° · longitude {self.longitude:.6f}°")


def kp_tables(chart: ChartResponse) -> KPTables:
    meta = chart.metadata
    offset = kp_new_ayanamsa(chart.input.date_of_birth)
    cusps, planets = [], []
    if audited(chart, "SIDEREAL_STANDARD") and meta.ayanamsa.lower() == "lahiri" and meta.secondary_cusp_system == "placidus":
        by_house = {c.house: (i, c) for i, c in enumerate(chart.placidus_cusps)}
        if len(chart.placidus_cusps) == 12 and set(by_house) == set(range(1, 13)):
            # The stored sidereal Placidus cusps used this chart's apparent Lahiri
            # offset. Restore their tropical geometry before applying the KP offset.
            for house in range(1, 13):
                index, cusp = by_house[house]
                tropical = cusp.longitude_sidereal + meta.ayanamsa_degrees
                cusps.append(kp_row(house, tropical - offset, f"/placidus_cusps/{index}/longitude_sidereal"))
    if audited(chart, "ASTRONOMY_COMPUTED"):
        by_body = {p.body: (i, p) for i, p in enumerate(chart.planets)}
        bodies = BODIES if chart.input.include_outer_planets else VEDIC_BODIES
        if len(chart.planets) == len(bodies) and set(by_body) == set(bodies):
            for body in bodies:
                index, planet = by_body[body]
                planets.append(kp_row(body, planet.longitude_tropical - offset, f"/planets/{index}/longitude_tropical"))
    files = next((tuple(a.message.splitlines()) for a in chart.audit
                  if a.code == "EPHEMERIS_FILES" and a.status == "COMPUTED"), ())
    return KPTables(ephemeris_files=files, ayanamsa_degrees=offset, backend=meta.actual_ephemeris_backend,
                    library_version=meta.ephemeris_library_version, node_model=chart.input.node_model,
                    local_datetime=meta.local_datetime, utc_datetime=meta.utc_datetime,
                    place_name=chart.input.place_name, latitude=chart.input.latitude, longitude=chart.input.longitude,
                    cusps=tuple(cusps), planets=tuple(planets))
