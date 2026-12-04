"""Normalize only explicitly labeled natal values; preserve ambiguity for review."""

from __future__ import annotations

from datetime import date, time
import re
from unicodedata import category
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

LABELS = {
    "name": "name", "date of birth": "date_of_birth", "time of birth": "time_of_birth",
    "place of birth": "place", "latitude": "latitude", "longitude": "longitude",
    "time zone": "timezone", "timezone": "timezone", "ayan type": "ayanamsa",
    "ayanamsa name": "ayanamsa", "node model": "node_model", "house system": "houses",
}
TRADITIONAL = {**LABELS, "date": "date_of_birth", "place": "place"}
FIELDS = tuple(dict.fromkeys(LABELS.values()))


def field_key(label: str, *, traditional: bool = False) -> str | None:
    bare = re.sub(r"\s*\((?:DD/MM/YYYY|MM/DD/YYYY)\)$", "", label.strip().rstrip(":"), flags=re.I)
    return (TRADITIONAL if traditional else LABELS).get(bare.casefold())


def _birth_date(raw: str, label: str) -> str:
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return date.fromisoformat(raw).isoformat()
    parts = re.fullmatch(r"(\d{1,2})\s*([:/.-])\s*(\d{1,2})\s*\2\s*(\d{4})", raw)
    if not parts:
        raise ValueError
    day, month, year = map(int, (parts[1], parts[3], parts[4]))
    if "(MM/DD/YYYY)" in label.upper():
        day, month = month, day
    elif "(DD/MM/YYYY)" not in label.upper() and day != month and day <= 12 and month <= 12:
        raise ValueError
    return date(year, month, day).isoformat()


def _birth_time(raw: str) -> str:
    clock = raw.replace(".", ":") if re.fullmatch(r"\d{1,2}\.\d{1,2}\.\d{1,2}", raw) else raw
    parts = re.fullmatch(r"(\d{1,2})\s*:\s*(\d{1,2})(?:\s*:\s*(\d{1,2}))?\s*(AM|PM)?", clock, re.I)
    if not parts:
        raise ValueError
    hour = int(parts[1])
    if parts[4]:
        if not 1 <= hour <= 12:
            raise ValueError
        hour = hour % 12 + (12 if parts[4].upper() == "PM" else 0)
    value = time(hour, int(parts[2]), int(parts[3] or 0))
    return value.isoformat(timespec="seconds" if parts[3] else "minutes")


def _angle(raw: str, latitude: bool) -> str:
    text = raw.strip().upper()
    hemisphere = text[-1:] if text[-1:] in ("N", "S", "E", "W") else ""
    if hemisphere:
        if hemisphere not in ("NS" if latitude else "EW"):
            raise ValueError
        text = text[:-1].rstrip(" :")
    sign = -1 if text.startswith("-") else 1
    if (text.startswith("-") and hemisphere in ("N", "E")) or (text.startswith("+") and hemisphere in ("S", "W")):
        raise ValueError
    if hemisphere in ("W", "S"):
        sign = -1
    body = (text[1:] if text.startswith(("-", "+")) else text).strip()
    if re.fullmatch(r"\d+(?:\.\d+)?\s*°?", body):
        absolute = float(body.rstrip("° "))
    else:
        parts = re.fullmatch(
            r"(\d+)\s*[:°]\s*(\d+(?:\.\d+)?)\s*(?:[:'′]\s*(\d+(?:\.\d+)?)\s*[\"″]?)?['′]?", body
        )
        if not parts:
            raise ValueError
        degrees, minutes, seconds = int(parts[1]), float(parts[2]), float(parts[3] or 0)
        if minutes >= 60 or seconds >= 60 or (parts[3] and "." in parts[2]):
            raise ValueError
        absolute = degrees + minutes / 60 + seconds / 3600
    if absolute > (90 if latitude else 180):
        raise ValueError
    return format(sign * absolute, ".12g")


def _zone(raw: str) -> str:
    if raw.upper() in ("UTC", "GMT"):
        return "UTC+00:00"
    if "/" in raw:
        ZoneInfo(raw)
        return raw
    match = re.fullmatch(r"(?:UTC|GMT)?\s*([+-]?)(\d{1,2})(?::(\d{2})|(\.\d+))?", raw, re.I)
    if not match:
        raise ValueError
    minute = int(match[3]) if match[3] else float(match[4] or 0) * 60
    if minute != int(minute) or minute >= 60 or int(match[2]) * 60 + minute > 14 * 60:
        raise ValueError
    return f"UTC{'-' if match[1] == '-' else '+'}{int(match[2]):02}:{int(minute):02}"


def normalize(key: str, raw: str, label: str) -> tuple[str | None, str]:
    try:
        if key in ("name", "place") and not all(
            c.isalnum() or category(c).startswith("M") or c in " .,'’()-" for c in raw
        ):
            return None, "Verify this name or place and enter the intended value"
        if key == "date_of_birth":
            return _birth_date(raw, label), "Explicit natal date"
        if key == "time_of_birth":
            value = _birth_time(raw)
            reason = "Recorded to the minute; seconds are unspecified" if len(value) == 5 else "Includes seconds"
            return value, reason
        if key in ("latitude", "longitude"):
            return _angle(raw, key == "latitude"), "Converted to signed decimal degrees"
        if key == "timezone":
            return _zone(raw), "Source zone or offset, for comparison"
        return raw, "Labeled source cell"
    except (ValueError, OverflowError, ZoneInfoNotFoundError):
        return None, "Ambiguous or invalid source value; review the original cell"
