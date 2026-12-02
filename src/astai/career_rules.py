"""Reviewable career catalogue for the V3.1 whole-sign pilot."""
from __future__ import annotations

from hashlib import sha256
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Direction = Literal["+", "-", "0"]
Family = Literal["dignity/state", "distance axis", "aspect geometry", "nakshatra chain",
                 "SAV/BAV", "Shadbala / Bhava Bala / Vimshopaka", "varga confirmation",
                 "Dasha/transit timing", "KP layer", "Jaimini layer", "Special Lagnas"]
Tier = Literal["T1", "T2", "T3"]
Predicate = Literal["lord_in_tenth", "exaltation", "debilitation", "same_sign",
                    "lord_link", "sav_band"]
SOURCE = "Kundali Master Prompt V3.1 (repository edition 261115)"
# E.5 / K3: sign-based only in D10. Nodes and supplementary bodies are outside K3.
DIGNITY_SIGNS = {
    "Sun": ("Aries", "Libra"), "Moon": ("Taurus", "Scorpio"),
    "Mars": ("Capricorn", "Cancer"), "Mercury": ("Virgo", "Pisces"),
    "Jupiter": ("Cancer", "Capricorn"), "Venus": ("Pisces", "Virgo"),
    "Saturn": ("Libra", "Aries"),
}
METHOD_REVISION = "career-ledger.v1"


class Rule(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    revision: int = 1
    source: str = SOURCE
    locator: str
    school: str = "Parashari · V3.1 Whole Sign"
    tier: Tier
    family: Family
    required_fact_ids: tuple[str, ...]
    predicate: Predicate
    band: tuple[int, int | None] | None = None
    direction: Direction
    qualifier: str | None = None
    finding: str
    limit: str
    counterevidence: str
    variant_status: Literal["specified convention", "alternative excluded", "source not verified", "author-defined"]
    variant: str


HOUSE = "D1.H10"
NATAL = "D1.{lord}.placement"
NAVAMSHA = "D9.{lord}.placement"
DASHAMSHA = "D10.{lord}.placement"
SAV = "D1.SAV.{sign}"

RULES = (
    Rule(id="career.natal.direct", required_fact_ids=(HOUSE, NATAL), predicate="lord_in_tenth",
         locator="§§6.3, 17.1, 17.4 · house-to-lord distance, inclusive", tier="T2",
         family="distance axis", direction="+", finding="The natal tenth lord occupies its own house.",
         limit="Direct vocational emphasis only. The support direction is a pilot reading of this axis.",
         counterevidence="A strained D10 dignity can qualify the natal indication.",
         variant_status="specified convention", variant="Whole Sign only. Chalit distance is a separate comparison."),
    Rule(id="career.d10.exalted", required_fact_ids=(HOUSE, DASHAMSHA), predicate="exaltation",
         locator="§6.3 dignity shift, E.5, K3 exaltation-sign column", tier="T2",
         family="dignity/state", direction="+", finding="The natal tenth lord occupies its D10 exaltation sign.",
         limit="A traditional supporting placement. It cannot establish advancement or a date.",
         counterevidence="The natal house and D9 can give a different reading.",
         variant_status="alternative excluded", variant="K3 seven-graha sign dignity. Node dignities are disputed and excluded."),
    Rule(id="career.d10.debilitated", required_fact_ids=(HOUSE, DASHAMSHA), predicate="debilitation",
         locator="§6.3 dignity shift, E.5, K3 debilitation-sign column", tier="T2",
         family="dignity/state", direction="-", finding="The natal tenth lord occupies its D10 debilitation sign.",
         limit="A strain in this one placement. Cancellation conditions are unevaluated.",
         counterevidence="D9 repetition or an independently verified cancellation can temper this reading.",
         variant_status="alternative excluded", variant="K3 seven-graha sign dignity. No D1 degree ranges or node dignity imported."),
    Rule(id="career.d9.repetition", required_fact_ids=(HOUSE, NATAL, NAVAMSHA), predicate="same_sign",
         locator="E.5 VG row, §§5.3(2), 6.3, 18.1 varga test", tier="T2",
         family="varga confirmation", direction="+", finding="The natal tenth lord repeats its D1 sign in D9.",
         limit="Continuity of the natal indication. Repetition alone cannot establish a favorable career.",
         counterevidence="A difficult D10 placement can coexist with sign repetition.",
         variant_status="specified convention", variant="The D9 VG flag is T1 in E.5. This narrower career application is T2. BG and TG are distinct."),
    *(Rule(id=f"career.d10.h{number}.link", required_fact_ids=(HOUSE, f"D10.H{number}"),
           predicate="lord_link", locator=f"§§6.2 (D10 H{number}), 6.3 · original pilot link predicate",
           tier="T3", family="varga confirmation", direction="+",
           finding=f"The natal tenth lord rules or occupies D10 H{number}, linking it with {theme}.",
           limit="An exploratory structural connection. It supplies neither a profession nor a confidence vote.",
           counterevidence="A linked lord can still occupy a strained sign.",
           variant_status="source not verified", variant="Pilot authorship of the directional link; independent traditional source not verified.")
      for number, theme in ((1, "self-drive"), (6, "daily work"), (10, "authority"))),
    *(Rule(id=f"career.sav.{label}", required_fact_ids=(HOUSE, SAV),
           predicate="sav_band", band=(lo, hi), locator=f"§10.2 {code} band and §17.8 house-sign SAV",
           tier="T3", family="SAV/BAV", direction=direction,
           finding=f"The natal tenth-house sign falls in the {label} raw SAV band.",
           limit="An author-defined band applied to natal raw SAV. It supplies context only.",
           counterevidence="D9 or D10 evidence may run the other way. No timing inference follows.",
           variant_status="author-defined", variant="V3.1 absolute bands are experimental. Reduced SAV and D10 house indices are excluded.")
      for label, code, lo, hi, direction in (("strong", "STR", 30, None, "+"), ("moderate", "MOD", 26, 29, "0"),
                                              ("weak", "WK", 23, 25, "-"), ("very_weak", "VWK", 0, 22, "-"))),
)


class Approval(BaseModel):
    model_config = ConfigDict(frozen=True)
    rule_digest: str
    reviewer: str = Field(min_length=1, pattern=r"\S")
    record: str = Field(min_length=1, pattern=r"\S")


# Only a domain reviewer can supply a review record for a specific rule revision.
APPROVALS: dict[str, Approval] = {}


def digest(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def rule_digest(rule: Rule) -> str:
    return digest([METHOD_REVISION, DIGNITY_SIGNS, rule.model_dump(mode="json")])
