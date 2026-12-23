"""Career/service evidence from one natal chart and one separately timed consultation."""

from datetime import datetime
from typing import Literal

from astai.career_ledger import build_career_packet
from astai.evidence import ChartSnapshot, CoordinateSource, project_snapshot
from astai.kp import krishnamurti_tables
from astai.kp_consultation import Consultation, RulingPlanets
from astai.kp_significators import KPSignificators, PlanetSignification, kp_significators
from astai.models import BirthData, ChartResponse, DashaPeriod, Frozen


FAVOURABLE = (2, 6, 10, 11)
NEGATING = (1, 5, 9)
SERVICE_RULE = "Career/service uses favourable houses 2, 6, 10 and 11 and negating houses 1, 5 and 9 (V3.1 K12)."
NET_RULE = ("T3 supplement (§15.8). Combine the houses occupied or owned by the AD lord’s star and sub lords. "
            "Count distinct favourable houses and subtract the count of negating houses. "
            "A conflict identifies a cusp with exclusively opposite house evidence.")
TIMING_GATE = ("A career event window needs three independent layers agreeing on the same interval and direction "
               "(V3.1 §18.3). A reviewed transit/Ashtakavarga timing layer is unavailable. Repeated ruling roles "
               "and the T3 calculation belong to the same KP layer.")


def _list(values) -> str:
    return ", ".join(map(str, values)) or "—"


class CareerComparisonRequest(Frozen):
    birth: BirthData
    consultation: Consultation
    natal_coordinate_source: CoordinateSource = "caller_supplied"


class CareerHouses(Frozen):
    houses: tuple[int, ...]
    favourable: tuple[int, ...]
    negating: tuple[int, ...]
    balance: Literal["Favourable only", "Negating only", "Mixed", "Neither"]


def _career_houses(houses: tuple[int, ...]) -> CareerHouses:
    favourable = tuple(house for house in houses if house in FAVOURABLE)
    negating = tuple(house for house in houses if house in NEGATING)
    if favourable and negating:
        balance = "Mixed"
    elif favourable:
        balance = "Favourable only"
    elif negating:
        balance = "Negating only"
    else:
        balance = "Neither"
    return CareerHouses(houses=houses, favourable=favourable, negating=negating, balance=balance)


class CareerCusp(CareerHouses):
    cusp: int
    sub_lord: str
    source: str

    def columns(self):
        return {"Natal cusp": self.cusp, "Sub lord": self.sub_lord, "Houses signified": _list(self.houses),
                "Favourable": _list(self.favourable), "Negating": _list(self.negating), "House evidence": self.balance}


class RoleMatch(Frozen):
    role: str
    planet: str
    kind: Literal["Direct", "Node representative"]
    reasons: tuple[str, ...] = ()

    def description(self):
        reason = f" via {_list(self.reasons).lower()}" if self.reasons else ""
        return f"{self.role} ({self.planet}{reason})"


def _role_matches(lord: str, consultation: RulingPlanets) -> tuple[RoleMatch, ...]:
    represented = {link.represents: link for link in consultation.node_links if link.node == lord}
    matches = []
    for role in consultation.roles:
        if role.planet == lord:
            matches.append(RoleMatch(role=role.role, planet=lord, kind="Direct"))
        elif role.planet in represented:
            link = represented[role.planet]
            matches.append(RoleMatch(role=role.role, planet=link.represents, kind="Node representative",
                                     reasons=link.reasons))
    return tuple(matches)


class CareerPeriod(CareerHouses):
    period: DashaPeriod
    period_sources: tuple[str, ...]
    matches: tuple[RoleMatch, ...]
    match_weight: Literal["Low"] | None

    def columns(self):
        return {"Level": self.period.level, "Lord": self.period.lord, "Natal houses": _list(self.houses),
                "Favourable": _list(self.favourable), "Negating": _list(self.negating), "House evidence": self.balance,
                "Consultation matches": " · ".join(m.description() for m in self.matches) or "None",
                "Match weight": self.match_weight or "—"}


class AntardashaNet(CareerHouses):
    which: Literal["Running AD", "Following AD"]
    period: DashaPeriod
    source: str
    star_lord: str
    sub_lord: str
    net: int
    conflicting_cusps: tuple[int, ...]

    def columns(self):
        return {"Antardasha": self.which, "Lord": self.period.lord, "Star lord": self.star_lord,
                "Sub lord": self.sub_lord, "Houses": _list(self.houses), "Favourable": _list(self.favourable),
                "Negating": _list(self.negating), "Net": self.net, "Conflicting cusps": _list(self.conflicting_cusps)}


def _antardasha_nets(birth: ChartResponse, natal: KPSignificators, significations: dict[str, PlanetSignification],
                     active: DashaPeriod, cusps: list[CareerCusp]) -> tuple[AntardashaNet, ...]:
    positions = {row.label: row for row in natal.positions.planets}
    rows = []
    for index, period in enumerate(birth.vimshottari.antardashas):
        if period == active:
            which = "Running AD"
        elif period.start == active.end and period.start < birth.vimshottari.coverage_end:
            which = "Following AD"
        else:
            continue
        position = positions.get(period.lord)
        if position is None:
            continue
        represented = (significations[position.nak], significations[position.sub])
        union = {house for planet in represented for house in (planet.occupies, *planet.owns)}
        houses = _career_houses(tuple(sorted(union)))
        net = len(houses.favourable) - len(houses.negating)
        conflicts = tuple(c.cusp for c in cusps if (net < 0 and c.balance == "Favourable only")
                          or (net > 0 and c.balance == "Negating only"))
        rows.append(AntardashaNet(**houses.model_dump(), which=which, period=period,
                                  source=f"/vimshottari/antardashas/{index}", star_lord=position.nak,
                                  sub_lord=position.sub, net=net, conflicting_cusps=conflicts))
    return tuple(rows)


class CareerConvergence(Frozen):
    method: Literal["kp-career-convergence.v1"] = "kp-career-convergence.v1"
    natal: KPSignificators
    natal_timezone: str
    natal_coordinate_source: CoordinateSource
    natal_elevation_m: float
    natal_snapshot_id: str | None
    reviewed_natal_rule_ids: tuple[str, ...]
    rule_pack_hash: str | None
    consultation: RulingPlanets
    period_method: str
    period_year_days: float
    coverage_end: datetime | None
    as_of: datetime
    cusps: tuple[CareerCusp, ...]
    periods: tuple[CareerPeriod, ...]
    ad_nets: tuple[AntardashaNet, ...]
    omissions: tuple[str, ...]
    timing_status: Literal["Withheld"] = "Withheld"
    timing_reason: str = TIMING_GATE

    def summary(self) -> str:
        if not self.periods:
            return "A running-period comparison is unavailable for this consultation."
        mixed = [f"{row.period.level} {row.period.lord}" for row in self.periods if row.balance == "Mixed"]
        matched = sum(bool(row.matches) for row in self.periods)
        message = f"The consultation matches {matched} of the 3 running lords directly or through a node."
        if mixed:
            message += f" Both favourable and negating houses appear for {', '.join(mixed)}."
        return message

    def period_settings(self) -> str:
        return (f"Lahiri Vimshottari · {self.period_method} · {self.period_year_days:g} days/year. "
                "MD = major period, AD = subperiod, PD = sub-subperiod. Each period includes its start "
                "and excludes its end.")

    def rule_note(self) -> str:
        if self.natal_snapshot_id is None:
            return "Natal career rule evidence is unavailable."
        if self.reviewed_natal_rule_ids:
            return "Reviewed natal rules matching this chart: " + _list(self.reviewed_natal_rule_ids) + "."
        return "No reviewed natal career rule matched this chart."


def _running_comparisons(snapshot: ChartSnapshot, significations: dict[str, PlanetSignification],
                         consultation: RulingPlanets) -> tuple[tuple[CareerPeriod, ...], str | None]:
    if "vimshottari.MD_AD_PD" in snapshot.omissions:
        return (), snapshot.omissions["vimshottari.MD_AD_PD"].reason
    rows = []
    for level in ("MD", "AD", "PD"):
        fact = snapshot.facts[f"vimshottari.{level}"]
        period = fact.value
        if not isinstance(period, DashaPeriod) or period.lord not in significations:
            return (), "A running period is missing a lord among the nine grahas."
        houses = _career_houses(significations[period.lord].houses)
        matches = _role_matches(period.lord, consultation)
        rows.append(CareerPeriod(**houses.model_dump(), period=period, period_sources=tuple(fact.sources),
                                 matches=matches, match_weight="Low" if matches else None))
    return tuple(rows), None


def career_convergence(birth: ChartResponse, consultation: RulingPlanets,
                       natal_coordinate_source: CoordinateSource = "caller_supplied") -> CareerConvergence:
    natal = kp_significators(krishnamurti_tables(birth))
    instant = datetime.fromisoformat(consultation.positions.utc_datetime)
    omissions = list(consultation.omissions)
    cusps = []
    periods = nets = reviewed_rules = ()
    snapshot_id = rule_pack_hash = None
    if natal.omission:
        omissions.append(natal.omission)
    else:
        significations = {row.planet: row for row in natal.planets}
        for index, cusp in enumerate(natal.positions.cusps):
            if cusp.label in FAVOURABLE:
                houses = _career_houses(significations[cusp.sub].houses)
                cusps.append(CareerCusp(**houses.model_dump(), cusp=cusp.label, sub_lord=cusp.sub,
                                        source=f"/natal/positions/cusps/{index}/sub"))

        snapshot = project_snapshot(birth, instant, natal_coordinate_source)
        snapshot_id = snapshot.snapshot_id
        packet = build_career_packet(snapshot)
        rule_pack_hash = packet.rule_pack_hash
        reviewed_rules = tuple(f.rule.id for f in packet.findings if f.approval is not None)
        periods, omission = _running_comparisons(snapshot, significations, consultation)
        if omission:
            omissions.append(omission)
        else:
            active = snapshot.facts["vimshottari.AD"].value
            nets = _antardasha_nets(birth, natal, significations, active, cusps)
            if active.end < birth.vimshottari.coverage_end and len(nets) < 2:
                omissions.append("No verified following Antardasha starts at the end of the running Antardasha.")
    return CareerConvergence(natal=natal, consultation=consultation, as_of=instant, cusps=tuple(cusps),
                             natal_timezone=birth.input.timezone, natal_elevation_m=birth.input.elevation_m,
                             natal_coordinate_source=natal_coordinate_source,
                             natal_snapshot_id=snapshot_id, reviewed_natal_rule_ids=reviewed_rules, rule_pack_hash=rule_pack_hash,
                             coverage_end=birth.vimshottari.coverage_end,
                             periods=periods, ad_nets=nets, period_method=birth.vimshottari.methodology,
                             period_year_days=birth.vimshottari.year_days, omissions=tuple(omissions))
