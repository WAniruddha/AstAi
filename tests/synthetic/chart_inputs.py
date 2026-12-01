"""Replayable fictional snapshot requests. Run as a script to emit JSON Lines."""

import json
from datetime import date, timedelta
from random import Random

from astai.india_places import INDIA_PLACES


def chart_requests(seed: int = 1701, count: int = 100):
    rng = Random(seed)
    places = sorted(INDIA_PLACES, key=lambda place: (place.state, place.name))
    for index in range(count):
        place = rng.choice(places)
        dob = date(1950, 1, 1) + timedelta(days=rng.randrange(25000))
        seconds = rng.randrange(86400)
        birth = {
            "name": f"Fictional {index + 1:03}", "place_name": place.label,
            "date_of_birth": dob.isoformat(),
            "time_of_birth": f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}",
            "latitude": place.latitude, "longitude": place.longitude,
            "timezone": place.timezone, "ephemeris_policy": "allow_moshier",
        }
        yield {"birth": birth, "as_of": "2026-12-01T00:00:00Z"}


if __name__ == "__main__":
    for request in chart_requests():
        print(json.dumps(request))
