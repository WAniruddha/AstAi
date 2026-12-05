"""Angular Vimshottari subdivisions of a sidereal longitude (V3.1 §§3.1, 15.1)."""

from bisect import bisect_right
from math import nextafter

from astai.engine.constants import VIMSHOTTARI_LORDS, VIMSHOTTARI_YEARS


# 108 equal padas. Form each boundary from its exact rational value once.
_PADA_ENDS = tuple(i * 10 / 3 for i in range(1, 108))
_LAST_LONGITUDE = nextafter(360.0, 0.0)


def zodiac_longitude(longitude: float) -> float:
    # For a tiny negative longitude, float modulo can round up to exactly 360.
    return min(longitude % 360, _LAST_LONGITUDE)


def nakshatra_pada(longitude: float) -> tuple[int, int]:
    """Return the zero-based nakshatra index and one-based pada."""
    index, pada = divmod(bisect_right(_PADA_ENDS, zodiac_longitude(longitude)), 4)
    return index, pada + 1


def _locate_lord(longitude: float, start: int, unit: int, first: int) -> tuple[int, int]:
    # One tick is 1/1080 degree. All 2,187 sub-sub spans have integer endpoints.
    # Compare the input with each absolute boundary, without rounding the input.
    for offset in range(9):
        index = (first + offset) % 9
        end = start + unit * VIMSHOTTARI_YEARS[VIMSHOTTARI_LORDS[index]]
        if longitude < end / 1080:
            return index, start
        start = end
    raise ValueError("Longitude outside its parent subdivision")


def sub_lords(longitude: float) -> tuple[str, str]:
    """Find both lords in the full nakshatra, including subs crossing a sign boundary."""
    longitude = zodiac_longitude(longitude)
    nakshatra, _ = nakshatra_pada(longitude)
    sub, start = _locate_lord(longitude, nakshatra * 120 * 120, 120, nakshatra % 9)
    lord = VIMSHOTTARI_LORDS[sub]
    sub_sub, _ = _locate_lord(longitude, start, VIMSHOTTARI_YEARS[lord], sub)
    return lord, VIMSHOTTARI_LORDS[sub_sub]
