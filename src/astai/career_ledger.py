"""Build a read-only, revision-bound career ledger from admitted F1 facts."""
from __future__ import annotations

from collections import Counter
from typing import Literal

from pydantic import AwareDatetime, BaseModel

from astai import career_rules as catalogue
from astai.career_rules import Approval, Direction, Family, Rule
from astai.evidence import ChartFact, ChartSnapshot, HouseEvidence, PlacementEvidence


class Finding(BaseModel):
    rule: Rule
    approval: Approval | None
    fact_ids: list[str]
    # Measurement IDs exclude a house used only to select its lord or SAV sign.
    measurements: list[str]


class TechniqueVote(BaseModel):
    families: list[Family]
    rule_ids: list[str]
    direction: Direction


class Verdict(BaseModel):
    direction: Literal["+", "-", "mixed"]
    confidence: Literal["High", "Medium", "Low"]
    ag: int
    op: int
    mx: int
    q: float
    votes: list[TechniqueVote]
    rationale: str


def confidence(findings: list[Finding]) -> Verdict:
    # Connected components implement both independence constraints, even if a
    # later reading connects two previously independent groups.
    groups: list[list[Finding]] = []
    for item in findings:
        if item.rule.tier == "T3" or item.rule.family == "nakshatra chain":
            continue
        group = [item]
        separate = []
        for existing in groups:
            if any(other.rule.family == item.rule.family or set(other.measurements).intersection(item.measurements)
                   for other in existing):
                group.extend(existing)
            else:
                separate.append(existing)
        groups = separate + [group]

    votes = []
    for group in groups:
        directions = {"0" if item.rule.qualifier else item.rule.direction for item in group}
        votes.append(TechniqueVote(
            families=sorted({item.rule.family for item in group}),
            rule_ids=sorted(item.rule.id for item in group),
            direction=directions.pop() if len(directions) == 1 else "0",
        ))
    votes.sort(key=lambda vote: vote.rule_ids)
    counts = Counter(vote.direction for vote in votes)
    plus, minus, mx = counts["+"], counts["-"], counts["0"]
    ag, op = max(plus, minus), min(plus, minus)
    q = op + mx / 2
    direction = "mixed" if plus == minus else ("+" if plus > minus else "-")
    level = "Low"
    if direction != "mixed":
        if ag >= 4 and q <= 1:
            level = "High"
        elif (ag >= 4 and q <= 3.5) or (2 <= ag <= 3 and q <= 2.5):
            level = "Medium"
    rationale = (f"{plus} supporting, {minus} straining and {mx} mixed independent techniques. "
                 f"Q = {op} + {mx}/2 = {q:g}.")
    if not votes:
        rationale += " Insufficient countable evidence."
    elif direction == "mixed":
        rationale += " The directional counts tie."
    return Verdict(direction=direction, confidence=level, ag=ag, op=op, mx=mx, q=q,
                   votes=votes, rationale=rationale)


class RuleCoverage(BaseModel):
    rule_id: str
    revision: int
    review_status: Literal["approved", "draft"]
    state: Literal["matched", "predicate false", "draft withheld", "T3 disabled", "missing evidence"]
    fact_ids: list[str]
    missing: list[str]


class EvidencePacket(BaseModel):
    schema_version: Literal["career-evidence.v1"] = "career-evidence.v1"
    snapshot_id: str
    as_of: AwareDatetime
    locale: Literal["en"] = "en"
    theme: str = "Structural support for the natal tenth-house career indication"
    mode: Literal["released", "draft review"]
    include_experimental: bool
    rule_pack_hash: str
    facts: dict[str, ChartFact]
    findings: list[Finding]
    verdict: Verdict
    coverage: list[RuleCoverage]
    omissions: dict[str, str]
    unused_fact_ids: list[str]


def _omitted(snapshot: ChartSnapshot, key: str) -> bool:
    # F1 uses both capability omissions (D9.placements, D1.SAV) and fact IDs.
    if any(key == name or key.startswith(name + ".") for name in snapshot.omissions):
        return True
    if key in {"vimshottari.MD", "vimshottari.AD", "vimshottari.PD"}:
        return "vimshottari.MD_AD_PD" in snapshot.omissions
    chart = key.split(".")[0]
    return (f"{chart}.placements" in snapshot.omissions and
            (key.endswith((".placement", ".part_arc")) or key.startswith("D10.H")))


def _admitted(snapshot: ChartSnapshot, key: str) -> bool:
    fact = snapshot.facts.get(key)
    if fact is None or fact.status != "C" or _omitted(snapshot, key):
        return False
    chart = key.split(".")[0]
    if key == "D1.H10" or key in {"D10.H1", "D10.H6", "D10.H10"}:
        return (isinstance(fact.value, HouseEvidence) and fact.units == "house"
                and fact.framework == f"{chart}.whole_sign" and fact.method == "whole_sign+k1_single_lord")
    if key.endswith(".placement"):
        return (isinstance(fact.value, PlacementEvidence) and fact.units == "placement"
                and fact.framework == f"{chart}.whole_sign")
    return (key.startswith("D1.SAV.") and type(fact.value) is int and fact.units == "bindus"
            and fact.framework == "D1.rashi" and fact.method == "classical_raw_ashtakavarga_v1")


def _matches(rule: Rule, keys: list[str], facts: dict[str, ChartFact]) -> bool:
    house = facts[keys[0]].value
    value = facts[keys[-1]].value
    if rule.predicate == "lord_in_tenth":
        return value.house == 10 and value.sign == house.sign
    if rule.predicate in ("exaltation", "debilitation"):
        signs = catalogue.DIGNITY_SIGNS.get(house.lord)
        if signs is None:
            return False
        exalted, debilitated = signs
        return value.sign == (exalted if rule.predicate == "exaltation" else debilitated)
    if rule.predicate == "same_sign":
        return facts[keys[1]].value.sign == value.sign
    if rule.predicate == "lord_link":
        return house.lord == value.lord or house.lord in value.occupants
    if rule.predicate == "sav_band":
        lo, hi = rule.band
        return value >= lo and (hi is None or value <= hi)
    raise ValueError(f"Unsupported career rule predicate {rule.predicate}")


def build_career_packet(snapshot: ChartSnapshot, *, draft_review: bool = False,
                        include_experimental: bool = False) -> EvidencePacket:
    rules = catalogue.RULES
    digests = {r.id: catalogue.rule_digest(r) for r in rules}
    approvals = {key: approval.model_dump() for key, approval in catalogue.APPROVALS.items()
                 if approval.rule_digest == digests.get(key)}
    omissions = {key: value.reason for key, value in sorted(snapshot.omissions.items())}
    omissions.update({
        "career.chalit_distance": "The career snapshot projects the Whole Sign lord axis only.",
        "career.cancellations": "No admitted career predicate evaluates debilitation cancellation.",
        "career.timing_votes": "Running periods supply context only. There is no reviewed timing predicate.",
        "career.aspect_geometry": "The F1 career projection has no audited aspects onto H10.",
        "career.sectors": "Sector mappings and occupational outcomes lack a reviewed rule in this pack.",
    })
    facts: dict[str, ChartFact] = {}
    coverage = []
    findings = []
    house = snapshot.facts[catalogue.HOUSE].value if _admitted(snapshot, catalogue.HOUSE) else None
    for rule in rules:
        # When the selector itself is missing, only concrete fact IDs belong in
        # the packet. The rule still declares its unbound templates in the catalogue.
        keys = [key.format(lord=house.lord, sign=house.sign) if house else key
                for key in rule.required_fact_ids if house or "{" not in key]
        missing = []
        for key in keys:
            if _admitted(snapshot, key):
                facts[key] = snapshot.facts[key]
            else:
                missing.append(key)
                omissions.setdefault(key, "Dependency unavailable in the admitted snapshot or required framework.")
        approved = rule.id in approvals
        if missing:
            state = "missing evidence"
        elif not approved and not draft_review:
            state = "draft withheld"
        elif rule.tier == "T3" and not include_experimental:
            state = "T3 disabled"
        elif not _matches(rule, keys, facts):
            state = "predicate false"
        else:
            state = "matched"
            findings.append(Finding(
                rule=rule, approval=catalogue.APPROVALS[rule.id] if approved else None, fact_ids=keys,
                measurements=keys[1:],
            ))
        coverage.append(RuleCoverage(rule_id=rule.id, revision=rule.revision,
                                     review_status="approved" if approved else "draft",
                                     state=state, fact_ids=keys, missing=missing))
    used = {key for finding in findings for key in finding.fact_ids}
    return EvidencePacket(
        snapshot_id=snapshot.snapshot_id, as_of=snapshot.as_of,
        mode="draft review" if draft_review else "released", include_experimental=include_experimental,
        rule_pack_hash=catalogue.digest([digests, approvals]), facts=facts, findings=findings,
        verdict=confidence(findings), coverage=coverage, omissions=omissions,
        unused_fact_ids=sorted(key for key in snapshot.facts if key not in used and key not in omissions
                             and snapshot.facts[key].status == "C" and not _omitted(snapshot, key)),
    )
