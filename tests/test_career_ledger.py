"""Independent V3.1 §0.4 arithmetic and counterexamples from fictional F1 facts."""
from functools import lru_cache
from itertools import islice
import json
from pathlib import Path

import pytest

from astai import career_rules
from astai.api import chart_snapshot
from astai.career_ledger import Finding, build_career_packet, confidence
from astai.career_rules import Approval, rule_digest
from astai.evidence import Omission, SnapshotRequest
from synthetic.chart_inputs import chart_requests


@lru_cache
def sample(index):
    request = next(islice(chart_requests(seed=1701), index, None))
    return chart_snapshot(SnapshotRequest(**request))


# Each row is a positive and a counterexample with the independently inspected
# F1 value. Indices are zero-based in the deterministic fictional input set.
CASES = [
    ("career.natal.direct", 88, 1),       # Cancer Moon in H10 vs Virgo's Mercury in H2
    ("career.d10.exalted", 88, 0),        # Moon in Taurus vs Jupiter in Scorpio
    ("career.d10.debilitated", 66, 88),   # Saturn in Aries vs Moon in Taurus
    ("career.d9.repetition", 0, 1),       # Scorpio/Scorpio vs Capricorn/Virgo
    ("career.d10.h1.link", 2, 1),         # Mars occupies H1 vs Mercury neither rules nor occupies
    ("career.d10.h6.link", 5, 1),         # Saturn rules H6 vs Mercury neither
    ("career.d10.h10.link", 10, 1),       # Venus occupies H10 vs Mercury neither
    ("career.sav.strong", 1, 12),         # 33 vs 29
    ("career.sav.moderate", 12, 17),      # 29 vs 25
    ("career.sav.weak", 17, 18),          # 25 vs 22
    ("career.sav.very_weak", 18, 2),      # 22 vs 30
]


@pytest.mark.parametrize("rule_id,positive,negative", CASES)
def test_predicate_and_counterexample(rule_id, positive, negative):
    def result(index):
        packet = build_career_packet(sample(index), draft_review=True, include_experimental=True)
        return next(row.state for row in packet.coverage if row.rule_id == rule_id)
    assert result(positive) == "matched"
    assert result(negative) == "predicate false"


def test_catalogue_provenance_and_counterexample_inventory():
    assert sorted(r.id for r in career_rules.RULES) == sorted(case[0] for case in CASES)
    for rule in career_rules.RULES:
        assert all((rule.source, rule.locator, rule.school, rule.required_fact_ids, rule.predicate,
                    rule.finding, rule.counterevidence, rule.limit, rule.variant, rule.variant_status))
    rules = {r.id: r for r in career_rules.RULES}
    for rule_id, approval in career_rules.APPROVALS.items():
        assert approval.rule_digest == rule_digest(rules[rule_id])


@pytest.mark.parametrize("name", ["agreement", "tension", "insufficient"])
def test_worked_readings(name, monkeypatch):
    monkeypatch.setattr(career_rules, "APPROVALS", {})
    path = Path(__file__).parent / "synthetic" / "career_worked_examples.json"
    case = json.loads(path.read_text())[name]
    expected = case["expected"]
    snapshot = chart_snapshot(SnapshotRequest(**case["request"]))
    packet = build_career_packet(snapshot, draft_review=True)
    assert [f.rule.id for f in packet.findings] == expected["rules"]
    v = packet.verdict
    for key in ("direction", "ag", "op", "mx", "q", "confidence"):
        assert getattr(v, key) == expected[key]
    assert all(f.approval is None for f in packet.findings)
    expanded = build_career_packet(snapshot, draft_review=True, include_experimental=True)
    assert any(f.rule.id == "career.sav.strong" for f in expanded.findings)
    assert expanded.verdict == v


FAMILIES = ("dignity/state", "distance axis", "aspect geometry", "SAV/BAV",
            "Shadbala / Bhava Bala / Vimshopaka", "varga confirmation", "Dasha/transit timing",
            "KP layer", "Jaimini layer", "Special Lagnas")


def vote(i, direction, *, family=None, measurement=None, tier="T2", qualifier=None):
    rule = career_rules.RULES[0].model_copy(update={
        "id": f"fixture.{i}", "family": family or FAMILIES[i], "direction": direction,
        "tier": tier, "qualifier": qualifier,
    })
    return Finding(rule=rule, approval=None, measurements=[measurement or f"measurement.{i}"], fact_ids=[])


@pytest.mark.parametrize("directions,sign,level,q", [
    ("++++-", "+", "High", 1), ("++++00", "+", "High", 1),
    ("++++-0", "+", "Medium", 1.5), ("++++---0", "+", "Medium", 3.5),
    ("++++---00", "+", "Low", 4), ("+++--0", "+", "Medium", 2.5),
    ("--+000", "-", "Medium", 2.5), ("--+0000", "-", "Low", 3),
    ("++++----", "mixed", "Low", 4), ("----", "-", "High", 0), ("+", "+", "Low", 0),
    ("0", "mixed", "Low", 0.5), ("", "mixed", "Low", 0),
])
def test_confidence_table(directions, sign, level, q):
    result = confidence([vote(i, d) for i, d in enumerate(directions)])
    assert (result.direction, result.confidence, result.q) == (sign, level, q)


def test_correlation_qualifiers_and_experimental_votes():
    # Rows 0 and 1 share a measurement, rows 1 and 2 share a family.
    rows = [vote(0, "+"), vote(1, "-", measurement="measurement.0"),
            vote(2, "+", family=FAMILIES[1]), vote(3, "-", qualifier="mitigated"),
            vote(4, "+", tier="T3"), vote(5, "+", family="nakshatra chain"), vote(6, "+")]
    result = confidence(rows)
    assert (result.direction, result.confidence, result.ag, result.op, result.mx, result.q) == (
        "+", "Low", 1, 0, 2, 1)
    assert result == confidence(list(reversed(rows)))
    assert result.votes[0].rule_ids == ["fixture.0", "fixture.1", "fixture.2"]
    assert len(confidence([vote(0, "+"), vote(1, "+", family=FAMILIES[0])]).votes) == 1


@pytest.mark.parametrize("points,band", [(0, "very_weak"), (22, "very_weak"), (23, "weak"),
                                         (25, "weak"), (26, "moderate"), (29, "moderate"),
                                         (30, "strong"), (56, "strong")])
def test_sav_boundaries_are_only_experimental(points, band):
    base = sample(1)
    key = "D1.SAV.Virgo"
    facts = {**base.facts, key: base.facts[key].model_copy(update={"value": points})}
    packet = build_career_packet(base.model_copy(update={"facts": facts}), draft_review=True,
                                 include_experimental=True)
    assert [f.rule.id for f in packet.findings] == [f"career.sav.{band}"]
    assert packet.verdict.votes == []


def test_missing_gates_and_wrong_framework_never_reach_the_ledger():
    base = sample(88)
    omitted = {key: Omission(reason="Fixture gate failed.") for key in
               ("D1.placements", "D10.placements", "D9.Moon.placement", "D1.SAV")}
    packet = build_career_packet(base.model_copy(update={"omissions": omitted}),
                                 draft_review=True, include_experimental=True)
    assert not packet.findings and set(packet.facts) == {"D1.H10"}
    assert all(row.state == "missing evidence" for row in packet.coverage)
    assert set(omitted) <= packet.omissions.keys()
    assert "D10.Moon.placement" not in packet.unused_fact_ids
    key = "D1.SAV.Cancer"
    wrong = base.facts[key].model_copy(update={"method": "shodhita"})
    packet = build_career_packet(base.model_copy(update={"facts": {**base.facts, key: wrong}}),
                                 draft_review=True, include_experimental=True)
    assert key not in packet.facts and key in packet.omissions
    masked = base.model_copy(update={"omissions": {"D1.H10": Omission(reason="Withheld")}})
    assert not build_career_packet(masked, draft_review=True).findings


def test_default_release_approval_pins_the_reviewed_rule_and_table(monkeypatch):
    base = sample(88)
    monkeypatch.setattr(career_rules, "APPROVALS", {})
    before = build_career_packet(base)
    assert before.mode == "released" and not before.findings
    assert all(c.state == "draft withheld" for c in before.coverage)
    rule = career_rules.RULES[0]
    # Synthetic approval lives only in this test.
    authorization = Approval(rule_digest=rule_digest(rule), reviewer="Fixture reviewer", record="test only")
    monkeypatch.setitem(career_rules.APPROVALS, rule.id, authorization)
    approved = build_career_packet(base)
    assert [f.rule.id for f in approved.findings] == [rule.id]
    assert approved.findings[0].approval == authorization
    assert before.rule_pack_hash != approved.rule_pack_hash
    monkeypatch.setattr(career_rules, "RULES", (rule.model_copy(update={"revision": 2}),))
    assert not build_career_packet(base).findings


def test_approved_t3_is_opt_in_and_never_adds_a_vote(monkeypatch):
    rule = next(r for r in career_rules.RULES if r.id == "career.sav.strong")
    record = Approval(rule_digest=rule_digest(rule), reviewer="Test reviewer", record="fixture")
    monkeypatch.setattr(career_rules, "APPROVALS", {rule.id: record})
    default = build_career_packet(sample(1))
    assert not default.findings
    assert next(r for r in default.coverage if r.rule_id == rule.id).state == "T3 disabled"
    experimental = build_career_packet(sample(1), include_experimental=True)
    assert [f.rule.id for f in experimental.findings] == [rule.id]
    assert experimental.verdict == default.verdict


def test_birth_time_uncertainty_does_not_reduce_the_prompt_score():
    request = next(islice(chart_requests(), 88, None))
    request["birth"]["birth_time_uncertainty_seconds"] = 120.0
    revised = chart_snapshot(SnapshotRequest(**request))
    assert revised.snapshot_id != sample(88).snapshot_id
    assert build_career_packet(revised, draft_review=True).verdict == build_career_packet(
        sample(88), draft_review=True).verdict
