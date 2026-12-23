from __future__ import annotations

import hashlib
import os
from pathlib import Path
from datetime import datetime, time, timedelta, timezone
from threading import RLock
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import swisseph as swe

from astai.engine.constants import (
    NAKSHATRAS,
    SIGNS,
    VIMSHOTTARI_LORDS,
)
from astai.engine.kala_bala import SolarEvent, calculate_kala_bala
from astai.engine.nakshatra import nakshatra_pada, zodiac_longitude
from astai.models import (
    AngularPoint,
    BirthData,
    DMS,
    HouseCusp,
    KalaBala,
    PlanetPosition,
    WholeSignHouse,
    ZodiacPoint,
)

_SWE_LOCK = RLock()

CLASSICAL_PLANETS = (
    ("Sun", swe.SUN),
    ("Moon", swe.MOON),
    ("Mars", swe.MARS),
    ("Mercury", swe.MERCURY),
    ("Jupiter", swe.JUPITER),
    ("Venus", swe.VENUS),
    ("Saturn", swe.SATURN),
)

OUTER_PLANETS = (
    ("Uranus", swe.URANUS),
    ("Neptune", swe.NEPTUNE),
    ("Pluto", swe.PLUTO),
)


class EphemerisUnavailableError(RuntimeError):
    """Raised when strict mode cannot use a Swiss/JPL ephemeris backend."""


def _dms(degrees_within_sign: float) -> DMS:
    """Convert a within-sign angle to display-safe DMS."""

    value = degrees_within_sign % 30.0
    centiseconds = int(round(value * 3600.0 * 100.0))
    centiseconds = min(centiseconds, 30 * 3600 * 100 - 1)

    degrees, remainder = divmod(centiseconds, 3600 * 100)
    minutes, remainder = divmod(remainder, 60 * 100)
    seconds = remainder / 100.0

    return DMS(
        degrees=degrees,
        minutes=minutes,
        seconds=seconds,
        text=f"{degrees:02d}°{minutes:02d}′{seconds:05.2f}″",
    )


def zodiac_point(longitude: float) -> ZodiacPoint:
    """Map a sidereal longitude to sign, Nakshatra, Pada and star lord."""

    longitude = zodiac_longitude(longitude)
    sign_index = min(int(longitude // 30.0), 11)
    nakshatra_index, pada = nakshatra_pada(longitude)

    return ZodiacPoint(
        longitude_sidereal=longitude,
        sign_index=sign_index,
        sign=SIGNS[sign_index],
        sign_degree=longitude % 30.0,
        dms=_dms(longitude % 30.0),
        nakshatra_index=nakshatra_index,
        nakshatra=NAKSHATRAS[nakshatra_index],
        pada=pada,
        nakshatra_lord=VIMSHOTTARI_LORDS[nakshatra_index % 9],
    )


def _resolve_local_datetime(data: BirthData) -> datetime:
    """Resolve historical local civil time without guessing DST ambiguity."""

    try:
        tz = ZoneInfo(data.timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown IANA timezone: {data.timezone}") from exc

    naive = datetime.combine(data.date_of_birth, data.time_of_birth)
    candidates: list[datetime] = []

    for fold in (0, 1):
        local = naive.replace(tzinfo=tz, fold=fold)
        round_trip = local.astimezone(timezone.utc).astimezone(tz)
        if round_trip.replace(tzinfo=None) == naive and round_trip.fold == fold:
            candidates.append(local)

    unique_utc = {candidate.astimezone(timezone.utc) for candidate in candidates}

    if not unique_utc:
        raise ValueError(
            "The supplied local civil time does not exist in the IANA timezone "
            "(DST gap). Provide a valid historical civil time."
        )

    if len(unique_utc) > 1:
        if data.timezone_fold is None:
            raise ValueError(
                "The supplied local civil time is DST-ambiguous. "
                "Set timezone_fold to 0 or 1 explicitly."
            )
        return naive.replace(tzinfo=tz, fold=data.timezone_fold)

    return candidates[0]


def _julian_day_ut(utc_dt: datetime) -> float:
    hour = (
        utc_dt.hour
        + utc_dt.minute / 60.0
        + utc_dt.second / 3600.0
        + utc_dt.microsecond / 3_600_000_000.0
    )
    return swe.julday(
        utc_dt.year,
        utc_dt.month,
        utc_dt.day,
        hour,
        swe.GREG_CAL,
    )


def _backend_from_flags(retflags: int) -> str:
    if retflags & swe.FLG_JPLEPH:
        return "jpl"
    if retflags & swe.FLG_SWIEPH:
        return "swiss"
    if retflags & swe.FLG_MOSEPH:
        return "moshier"
    raise RuntimeError(f"Unknown Swiss Ephemeris backend flags: {retflags}")


def _configure_ephemeris() -> None:
    # Reset the library search path on each request, including after a file-backed run.
    swe.set_ephe_path(os.getenv("ASTAI_EPHE_PATH") or "")
    swe.set_sid_mode(swe.SIDM_LAHIRI, 0.0, 0.0)


def krishnamurti_ayanamsa(jd_ut: float, backend: str) -> float:
    flags = {"swiss": swe.FLG_SWIEPH, "moshier": swe.FLG_MOSEPH, "jpl": swe.FLG_JPLEPH}
    with _SWE_LOCK:
        _configure_ephemeris()
        try:
            swe.set_sid_mode(swe.SIDM_KRISHNAMURTI)
            returned, offset = swe.get_ayanamsa_ex_ut(jd_ut, flags[backend])
            if _backend_from_flags(returned) != backend:
                raise EphemerisUnavailableError("The recorded ephemeris backend is unavailable for the KP offset.")
            return offset
        finally:
            swe.set_sid_mode(swe.SIDM_LAHIRI)


def _swiss_file_identities() -> tuple[str, ...]:
    """Record the planetary and lunar files the library actually opened, without local paths."""
    result = []
    for file_number in (0, 1):
        filename, _, _, de_number = swe.get_current_file_data(file_number)
        if not filename:
            return ()
        path = Path(filename)
        try:
            with path.open("rb") as source:
                digest = hashlib.file_digest(source, "sha256").hexdigest()
        except OSError:
            return ()
        result.append(f"{path.name} · DE{de_number} · SHA-256 {digest}")
    return tuple(result)


def _calc_body(
    jd_ut: float,
    name: str,
    body_id: int,
    policy: str,
    classical: bool,
    analytic: bool = False,
) -> PlanetPosition:
    """Calculate tropical and Lahiri-sidereal apparent geocentric positions."""

    base_flags = swe.FLG_SWIEPH | swe.FLG_SPEED
    tropical, tropical_retflags = swe.calc_ut(jd_ut, body_id, base_flags)
    sidereal, sidereal_retflags = swe.calc_ut(
        jd_ut,
        body_id,
        base_flags | swe.FLG_SIDEREAL,
    )

    backend_tropical = _backend_from_flags(tropical_retflags)
    backend_sidereal = _backend_from_flags(sidereal_retflags)
    if backend_tropical != backend_sidereal:
        raise RuntimeError(
            "Tropical and sidereal calculations used different ephemeris backends"
        )

    backend = "analytic" if analytic else backend_sidereal
    if (
        policy == "strict_swiss"
        and not analytic
        and backend not in {"swiss", "jpl"}
    ):
        raise EphemerisUnavailableError(
            "Strict ephemeris policy requires Swiss/JPL ephemeris files, but "
            "the runtime fell back to Moshier. Set ASTAI_EPHE_PATH to a "
            "verified Swiss Ephemeris data directory."
        )

    point = zodiac_point(sidereal[0])
    return PlanetPosition(
        **point.model_dump(),
        body=name,
        body_id=body_id,
        longitude_tropical=tropical[0] % 360.0,
        latitude_ecliptic=sidereal[1],
        distance_au=sidereal[2],
        speed_longitude=sidereal[3],
        retrograde=sidereal[3] < 0.0,
        classical=classical,
        ephemeris_backend=backend,
    )


def _jd_to_utc_datetime(jd_ut: float) -> datetime:
    year, month, day, hour_float = swe.revjul(jd_ut, swe.GREG_CAL)
    total_microseconds = int(round(hour_float * 3_600_000_000.0))
    day_microseconds = 24 * 3_600_000_000

    if total_microseconds >= day_microseconds:
        base = datetime(year, month, day, tzinfo=timezone.utc) + timedelta(days=1)
        total_microseconds -= day_microseconds
    else:
        base = datetime(year, month, day, tzinfo=timezone.utc)

    return base + timedelta(microseconds=total_microseconds)


def _solar_event_for_local_date(
    local_dt: datetime,
    data: BirthData,
    event_flag: int,
    flags: int = swe.FLG_SWIEPH,
) -> datetime | None:
    """Calculate apparent sunrise/sunset for the local civil date."""

    tz = local_dt.tzinfo
    if tz is None:
        raise ValueError("Local datetime must be timezone-aware")

    local_midnight = datetime.combine(local_dt.date(), time.min, tzinfo=tz)
    jd_start = _julian_day_ut(local_midnight.astimezone(timezone.utc))

    result, event_times = swe.rise_trans(
        jd_start,
        swe.SUN,
        event_flag,
        (data.longitude, data.latitude, data.elevation_m),
        0.0,
        15.0,
        flags,
    )

    if result == -2:
        return None

    return _jd_to_utc_datetime(event_times[0]).astimezone(tz)


def disc_centre_sunrise(data: BirthData) -> datetime | None:
    with _SWE_LOCK:
        _configure_ephemeris()
        local = _resolve_local_datetime(data)
        rise = _solar_event_for_local_date(local, data, swe.CALC_RISE | swe.BIT_DISC_CENTER)
        return rise if rise is not None and rise.date() == local.date() else None


def _kala_solar_events(local: datetime, data: BirthData, flags: int, *, centre: bool,
                       today: tuple[datetime | None, datetime | None] = (None, None)) -> list[SolarEvent]:
    events = []
    for offset in (-1, 0, 1):
        try:
            day = local + timedelta(days=offset)
        except OverflowError:
            continue
        for i, (phase, event) in enumerate((("Day", swe.CALC_RISE), ("Night", swe.CALC_SET))):
            if offset == 0 and not centre:
                stamp = today[i]
            else:
                try:
                    stamp = _solar_event_for_local_date(day, data, event | (swe.BIT_DISC_CENTER if centre else 0), flags)
                except (swe.Error, ValueError, OverflowError):
                    stamp = None
            if stamp is not None and stamp.date() == day.date():
                events.append((stamp, phase))
    return events


def _kala_ingress(angle: int, jd: float, lookback: int, flags: int, backend: str, local: datetime) -> datetime | None:
    try:
        sidereal = flags | swe.FLG_SIDEREAL
        crossing = swe.solcross_ut(angle, jd - lookback, sidereal)
        position, used = swe.calc_ut(crossing, swe.SUN, sidereal)
        residual = abs(swe.difdeg2n(position[0], angle))
        if _backend_from_flags(used) == backend and jd - lookback <= crossing <= jd and residual <= 1 / 3_600_000:
            return _jd_to_utc_datetime(crossing).astimezone(local.tzinfo)
    except (swe.Error, ValueError, OverflowError):
        pass
    return None


def _kala_at_birth(data: BirthData, local: datetime, jd: float, planets: list[PlanetPosition], backend: str,
                   rise: datetime | None, setting: datetime | None) -> KalaBala:
    # Called under the chart's Swiss lock after selecting Lahiri and identifying the birth files.
    flags = {"swiss": swe.FLG_SWIEPH, "moshier": swe.FLG_MOSEPH, "jpl": swe.FLG_JPLEPH}[backend]
    declinations = {}
    for name, body in CLASSICAL_PLANETS:
        try:
            equatorial, used = swe.calc_ut(jd, body, flags | swe.FLG_EQUATORIAL)
        except swe.Error:
            continue
        if _backend_from_flags(used) == backend:
            declinations[name] = equatorial[1]
    sun = next(p for p in planets if p.body == "Sun")
    month = _kala_ingress(30 * sun.sign_index, jd, 35, flags, backend, local)
    # Outside Aries the last Aries ingress is at least a solar month ago. Starting
    # 370 days back then selects this year's crossing even immediately before the next.
    year = month if sun.sign_index == 0 else _kala_ingress(0, jd, 370, flags, backend, local)
    events = _kala_solar_events(local, data, flags, centre=False, today=(rise, setting))
    now = local.astimezone(timezone.utc)
    near_rise = any(phase == "Day" and abs(stamp.astimezone(timezone.utc) - now) <= timedelta(minutes=3)
                    for stamp, phase in events)
    centre = _kala_solar_events(local, data, flags, centre=True) if near_rise else None
    return calculate_kala_bala(local, data.longitude, planets, declinations, events, centre, month, year)


def _build_house_cusps(
    jd_ut: float,
    latitude: float,
    longitude: float,
    house_system: bytes,
) -> list[HouseCusp]:
    try:
        raw_cusps, *_ = swe.houses_ex2(jd_ut, latitude, longitude, house_system, swe.FLG_SIDEREAL)
    except swe.Error as exc:
        if house_system == b"P" and str(exc).endswith((
            "within polar circle, switched to Porphyry",
            "very close to polar circle, switched to Porphyry",
        )):
            raise ValueError("Swiss Ephemeris cannot calculate Placidus house cusps at this latitude.") from exc
        raise

    cusps: list[HouseCusp] = []
    for house_number, cusp_longitude in enumerate(raw_cusps, start=1):
        point = zodiac_point(cusp_longitude)
        cusps.append(
            HouseCusp(
                house=house_number,
                longitude_sidereal=point.longitude_sidereal,
                sign_index=point.sign_index,
                sign=point.sign,
                sign_degree=point.sign_degree,
                dms=point.dms,
            )
        )
    return cusps


def _build_whole_sign_houses(
    ascendant: AngularPoint,
    planets: list[PlanetPosition],
) -> list[WholeSignHouse]:
    houses: list[WholeSignHouse] = []
    for house_number in range(1, 13):
        sign_index = (ascendant.sign_index + house_number - 1) % 12
        occupants = [
            planet.body for planet in planets if planet.sign_index == sign_index
        ]
        houses.append(
            WholeSignHouse(
                house=house_number,
                sign_index=sign_index,
                sign=SIGNS[sign_index],
                planets=occupants,
            )
        )
    return houses


def calculate_astronomy(data: BirthData) -> dict:
    """Calculate the canonical astronomical basis under one Swiss Ephemeris lock."""

    with _SWE_LOCK:
        _configure_ephemeris()

        local_dt = _resolve_local_datetime(data)
        utc_dt = local_dt.astimezone(timezone.utc)
        jd_ut = _julian_day_ut(utc_dt)

        planets = [
            _calc_body(
                jd_ut,
                name,
                body_id,
                data.ephemeris_policy,
                classical=True,
            )
            for name, body_id in CLASSICAL_PLANETS
        ]

        if data.include_outer_planets:
            planets.extend(
                _calc_body(
                    jd_ut,
                    name,
                    body_id,
                    data.ephemeris_policy,
                    classical=False,
                )
                for name, body_id in OUTER_PLANETS
            )

        node_id = swe.MEAN_NODE if data.node_model == "mean" else swe.TRUE_NODE
        rahu = _calc_body(
            jd_ut,
            "Rahu",
            node_id,
            data.ephemeris_policy,
            classical=True,
            analytic=data.node_model == "mean",
        )
        planets.append(rahu)

        ketu_point = zodiac_point((rahu.longitude_sidereal + 180.0) % 360.0)
        planets.append(
            PlanetPosition(
                **ketu_point.model_dump(),
                body="Ketu",
                body_id=node_id,
                longitude_tropical=(rahu.longitude_tropical + 180.0) % 360.0,
                latitude_ecliptic=-rahu.latitude_ecliptic,
                distance_au=rahu.distance_au,
                speed_longitude=rahu.speed_longitude,
                retrograde=rahu.retrograde,
                classical=True,
                ephemeris_backend=(
                    "analytic" if data.node_model == "mean" else rahu.ephemeris_backend
                ),
            )
        )

        _, ascmc = swe.houses_ex(
            jd_ut,
            data.latitude,
            data.longitude,
            b"W",
            swe.FLG_SIDEREAL,
        )
        ascendant = AngularPoint(
            **zodiac_point(ascmc[0]).model_dump(),
            label="Ascendant",
        )
        midheaven = AngularPoint(
            **zodiac_point(ascmc[1]).model_dump(),
            label="Midheaven",
        )

        placidus_cusps = _build_house_cusps(
            jd_ut, data.latitude, data.longitude, b"P"
        )
        porphyry_madhyas = _build_house_cusps(
            jd_ut, data.latitude, data.longitude, b"O"
        )
        sripati_boundaries = _build_house_cusps(
            jd_ut, data.latitude, data.longitude, b"S"
        )
        whole_sign_houses = _build_whole_sign_houses(ascendant, planets)

        sunrise_local = _solar_event_for_local_date(local_dt, data, swe.CALC_RISE)
        sunset_local = _solar_event_for_local_date(local_dt, data, swe.CALC_SET)

        _, ayanamsa_value = swe.get_ayanamsa_ex_ut(jd_ut, swe.FLG_SWIEPH)

        physical_backends = {
            planet.ephemeris_backend
            for planet in planets
            if planet.ephemeris_backend != "analytic"
        }
        if len(physical_backends) != 1:
            raise RuntimeError(
                "Mixed physical ephemeris backends detected: "
                f"{sorted(physical_backends)}"
            )

        backend = next(iter(physical_backends))
        files = _swiss_file_identities() if backend == "swiss" else ()
        kala = _kala_at_birth(data, local_dt, jd_ut, planets, backend, sunrise_local, sunset_local)
        return {
            "local_dt": local_dt,
            "utc_dt": utc_dt,
            "jd_ut": jd_ut,
            "ayanamsa_degrees": ayanamsa_value,
            "actual_backend": backend,
            "ephemeris_files": files,
            "kala_bala": kala,
            "ascendant": ascendant,
            "midheaven": midheaven,
            "planets": planets,
            "whole_sign_houses": whole_sign_houses,
            "placidus_cusps": placidus_cusps,
            "porphyry_madhyas": porphyry_madhyas,
            "sripati_boundaries": sripati_boundaries,
            "sunrise_local": sunrise_local,
            "sunset_local": sunset_local,
        }
