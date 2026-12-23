"""Direct four-level KP significators from one audited KP New position worksheet."""

from bisect import bisect_right
from collections import Counter
from typing import Literal

from astai.engine.constants import VEDIC_BODIES
from astai.kp import KPRow, KPTables
from astai.models import Frozen


DIRECT_METHOD = (
    "The four levels use the nine grahas, their star lords and the sign lord of each "
    "Placidus cusp. A planet on a cusp enters that house. Rahu and Ketu can occupy "
    "houses and rule stars. The seven classical planets own the cusps."
)
NODE_METHOD = (
    "Each link shows the house occupied and the cusps owned by the represented planet. "
    "A conjunction includes separations up to 3°20′. Each classical planet aspects the seventh sign "
    "from itself. Mars also aspects the fourth and eighth, Jupiter the fifth and ninth, and Saturn "
    "the third and tenth. A node can also represent its star lord or sign lord. "
    "The four direct levels count physical occupants and cusp owners."
)
SELF_RULE = "A graha is a self-significator when it occupies its own star and no other graha has it as star lord."
_SPECIAL_ASPECTS = {"Mars": (4, 8), "Jupiter": (5, 9), "Saturn": (3, 10)}


def _joined(values: tuple[int, ...] | tuple[str, ...]) -> str:
    return ", ".join(map(str, values)) or "—"


class HouseSignificators(Frozen):
    house: int
    in_occupant_stars: tuple[str, ...]
    occupants: tuple[str, ...]
    in_owner_star: tuple[str, ...]
    owner: str
    planets: tuple[str, ...]

    def columns(self) -> dict[str, str | int]:
        return {"House": self.house, "1 · In occupants’ stars": _joined(self.in_occupant_stars),
                "2 · Occupants": _joined(self.occupants), "3 · In owner’s star": _joined(self.in_owner_star),
                "4 · Owner": self.owner, "All planets": _joined(self.planets)}


class PlanetSignification(Frozen):
    planet: str
    star_lord: str
    star_lord_occupies: int
    occupies: int
    star_lord_owns: tuple[int, ...]
    owns: tuple[int, ...]
    houses: tuple[int, ...]
    self_significator: bool

    def columns(self) -> dict[str, str | int]:
        return {"Planet": self.planet, "Star lord": self.star_lord,
                "1 · Star lord occupies": self.star_lord_occupies, "2 · Occupies": self.occupies,
                "3 · Star lord owns": _joined(self.star_lord_owns), "4 · Owns": _joined(self.owns),
                "All houses": _joined(self.houses)}


class NodeLink(Frozen):
    node: str
    represents: str
    reasons: tuple[str, ...]
    occupies: int
    owns: tuple[int, ...]

    def columns(self) -> dict[str, str | int]:
        return {"Node": self.node, "Represented planet": self.represents, "Link": _joined(self.reasons),
                "Occupies": self.occupies, "Owns": _joined(self.owns)}


class KPSignificators(Frozen):
    method: Literal["kp-four-level.v1"] = "kp-four-level.v1"
    positions: KPTables
    houses: tuple[HouseSignificators, ...] = ()
    planets: tuple[PlanetSignification, ...] = ()
    node_links: tuple[NodeLink, ...] = ()
    omission: str | None = None

    def self_significator_note(self) -> str:
        names = ", ".join(row.planet for row in self.planets if row.self_significator)
        return f"{SELF_RULE} {names or 'None'} in this chart."


def _node_reasons(node: KPRow, planet: KPRow) -> tuple[str, ...]:
    reasons = []
    separation = abs(node.longitude - planet.longitude)
    if min(separation, 360 - separation) <= 10 / 3:
        reasons.append("Conjunction")
    # Aspects are cast from the classical planet's KP sign to the node's KP sign.
    distance = (int(node.longitude // 30) - int(planet.longitude // 30)) % 12 + 1
    if distance == 7 or distance in _SPECIAL_ASPECTS.get(planet.label, ()):
        reasons.append(f"Aspect {distance}")
    if planet.label == node.nak:
        reasons.append("Star lord")
    if planet.label == node.rash:
        reasons.append("Sign lord")
    return tuple(reasons)


def four_levels(
    cusps: tuple[KPRow, ...], positions: tuple[KPRow, ...],
) -> tuple[tuple[HouseSignificators, ...], tuple[PlanetSignification, ...]]:
    """Project the direct levels at the supplied unrounded KP longitudes."""
    grahas = [p for p in positions if p.label in VEDIC_BODIES]
    bodies = {p.label: p for p in grahas}
    if len(cusps) != 12 or len(grahas) != 9 or set(bodies) != set(VEDIC_BODIES):
        raise ValueError("Requires 12 audited Placidus cusps and all nine grahas.")

    # Rotate the numbered cusp sequence into increasing longitude. bisect_right
    # includes the starting cusp and index -1 handles the interval across Aries.
    ordered = sorted(cusps, key=lambda c: c.longitude)
    starts = [c.longitude for c in ordered]
    labels = [c.label for c in ordered]
    if (set(labels) != set(range(1, 13)) or len(set(starts)) != 12
            or any(labels[i] != labels[i - 1] % 12 + 1 for i in range(12))):
        raise ValueError("The numbered cusps must form one complete zodiac circuit.")

    occupied = {name: labels[bisect_right(starts, p.longitude) - 1] for name, p in bodies.items()}
    numbered = sorted(cusps, key=lambda c: c.label)
    owned = {name: tuple(c.label for c in numbered if c.rash == name) for name in VEDIC_BODIES}
    star_counts = Counter(p.nak for p in bodies.values())
    planets = []
    for name in VEDIC_BODIES:
        star = bodies[name].nak
        planets.append(PlanetSignification(
            planet=name, star_lord=star, star_lord_occupies=occupied[star], occupies=occupied[name],
            star_lord_owns=owned[star], owns=owned[name],
            houses=tuple(sorted({occupied[star], occupied[name], *owned[star], *owned[name]})),
            self_significator=star == name and star_counts[name] == 1,
        ))
    houses = tuple(HouseSignificators(
        house=cusp.label, owner=cusp.rash,
        in_occupant_stars=tuple(p.planet for p in planets if p.star_lord_occupies == cusp.label),
        occupants=tuple(p.planet for p in planets if p.occupies == cusp.label),
        in_owner_star=tuple(p.planet for p in planets if p.star_lord == cusp.rash),
        planets=tuple(p.planet for p in planets if cusp.label in p.houses),
    ) for cusp in numbered)
    return houses, tuple(planets)


def kp_significators(tables: KPTables) -> KPSignificators:
    try:
        houses, planets = four_levels(tables.cusps, tables.planets)
    except ValueError as exc:
        return KPSignificators(positions=tables, omission=str(exc))

    bodies = {p.label: p for p in tables.planets}
    links = []
    for node in ("Rahu", "Ketu"):
        for planet in planets:
            if planet.planet in ("Rahu", "Ketu"):
                continue
            reasons = _node_reasons(bodies[node], bodies[planet.planet])
            if reasons:
                links.append(NodeLink(node=node, represents=planet.planet, reasons=reasons,
                                      occupies=planet.occupies, owns=planet.owns))
    return KPSignificators(positions=tables, houses=houses, planets=planets, node_links=tuple(links))
