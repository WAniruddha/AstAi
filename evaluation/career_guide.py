"""Offline by default. Prepare blind reader sheets and a separate adjudication key."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from random import Random
from statistics import median
import sys
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
from astai import career_rules
from astai.api import chart_snapshot
from astai.career_guide import generate
from astai.evidence import SnapshotRequest, project_snapshot
from astai.guide_pdf import report_pdf
from astai.guide_provider import Provider, RATES
from astai.guide_writer import TITLES, displayed_facts, period_convention, reading_label
from synthetic.chart_inputs import chart_requests

# Frozen held-out cases, disjoint from F3 authoring seed 1701. Suppress optional
# capabilities through chart audit gates before projecting, never by inventing facts.
CASES = [(21, ()), (75, ()), (49, ()), (39, ()), (179, ()), (200, ()),
         (2, ("VIMSHOTTARI",)), (10, ("ASHTAKAVARGA_RAW",)), (18, ("VIMSHOTTARI",)),
         (3, ()), (4, ("SHODASHAVARGA",)), (5, ("SHODASHAVARGA", "VIMSHOTTARI"))]
DIRECT, EXALTED, STRAIN, REPEAT = [r.id for r in career_rules.RULES[:4]]
# Independent sign table used by the adjudicator (order Sun through Saturn).
LORDS = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn")
HIGH = dict(zip(LORDS, "Aries Taurus Capricorn Virgo Cancer Pisces Libra".split()))
LOW = dict(zip(LORDS, "Libra Scorpio Cancer Pisces Capricorn Virgo Aries".split()))
SIGN_LORD = dict(zip("Aries Taurus Gemini Cancer Leo Virgo Libra Scorpio Sagittarius Capricorn Aquarius Pisces".split(),
                     "Mars Venus Mercury Moon Sun Mercury Venus Mars Jupiter Saturn Saturn Jupiter".split()))


def held_out():
    inputs = list(chart_requests(seed=40261, count=201))
    for index, absent in CASES:
        snapshot = chart_snapshot(SnapshotRequest(**inputs[index]))
        if absent:
            chart = snapshot.chart.model_copy(deep=True)
            for audit in chart.audit:
                if audit.code in absent:
                    audit.status = "NOT_COMPUTED"
            snapshot = project_snapshot(chart, snapshot.as_of)
        yield index, snapshot


def approvals():
    return {r.id: career_rules.Approval(rule_digest=career_rules.rule_digest(r), reviewer="Synthetic fixture",
                                        record="evaluation only") for r in career_rules.RULES[:4]}


def oracle(snapshot):
    """Read raw calculation tables independently of F1 projection, F3 predicates or writer."""
    chart = snapshot.chart
    house = next(h for h in chart.whole_sign_houses if h.house == 10)
    lord = SIGN_LORD[house.sign]
    expected = set()
    votes = []
    if "D10.placements" not in snapshot.omissions:
        signs = {v.varga: next(p for p in v.placements if p.body == lord) for v in chart.vargas
                 if v.varga in {"D1", "D9", "D10"}}
        if signs["D1"].sign == house.sign:
            expected.add(DIRECT)
        if signs["D9"].sign == signs["D1"].sign:
            expected.add(REPEAT)
        if expected:
            votes.append(1)  # both consume the natal placement
        if signs["D10"].sign == HIGH[lord]:
            expected.add(EXALTED)
            votes.append(1)
        if signs["D10"].sign == LOW[lord]:
            expected.add(STRAIN)
            votes.append(-1)
    total = sum(votes)
    direction = "+" if total > 0 else "-" if total < 0 else "mixed"
    periods = {}
    if "vimshottari.MD_AD_PD" not in snapshot.omissions:
        path = []
        for rows in (chart.vimshottari.mahadashas, chart.vimshottari.antardashas, chart.vimshottari.pratyantardashas):
            p = next(row for row in rows if row.start <= snapshot.as_of < row.end and row.parent_path == path)
            periods["vimshottari." + p.level] = f"{p.lord} · {p.start.isoformat()} to {p.end.isoformat()} (end exclusive)."
            path.append(p.lord)
    facts = {"D1.H10": f"{house.sign}, lord {lord}. Occupants: {', '.join(house.planets) or 'empty'}."}
    zodiac = list(SIGN_LORD)
    for v in chart.vargas:
        if v.varga not in {"D1", "D9", "D10"} or f"{v.varga}.placements" in snapshot.omissions:
            continue
        placement = next(p for p in v.placements if p.body == lord)
        facts[f"{v.varga}.{lord}.placement"] = f"{placement.sign}, house {placement.house}."
        if v.varga == "D10":
            for number in (1, 6, 10):
                sign = zodiac[(zodiac.index(v.ascendant_sign)+number-1) % 12]
                occupants = ", ".join(p.body for p in v.placements if p.house == number) or "empty"
                facts[f"D10.H{number}"] = f"{sign}, lord {SIGN_LORD[sign]}. Occupants: {occupants}."
    if "D1.SAV" not in snapshot.omissions:
        sav = chart.ashtakavarga
        facts[f"D1.SAV.{house.sign}"] = f"{sav.sarva_points_by_sign[sav.sign_order.index(house.sign)]} bindus."
    return sorted(expected), direction, "Medium" if votes == [1, 1] else "Low", {**facts, **periods}


def mock_endpoint(variant):
    def reply(req):
        data = json.loads(req.content)
        options = json.loads(data["messages"][1]["content"])["options"]
        draft = {"schema_version": "career-draft.v1", "sections": [group[-1 if variant else 0] for group in options]}
        return httpx.Response(200, json={"model": data["model"], "choices": [{"message": {"content": json.dumps(draft)}}],
                                        "usage": {"prompt_tokens": 1200, "completion_tokens": 900}})
    return httpx.MockTransport(reply)


def blind_record(report):
    facts = {r.key: r for r in report.evidence}
    rows = [f"Analysis instant {report.as_of.isoformat()}", reading_label(report)]
    for section in report.draft.sections:
        rows += [TITLES[section.id], section.interpretation]
        if section.id == "synthesis" and report.chart_trace:
            rows.append(report.chart_trace)
        rows += [f"{f.key} · {f.value}" for f in displayed_facts(section, facts, report.chart_trace)]
        rows.append(section.limitation)
        if section.experiment:
            rows.append(section.experiment)
        rows.extend((*section.finding_ids, *section.fact_ids))
    rows += ["Technical annex", report.rationale, report.method_profile, report.backend, report.precision, period_convention(report)]
    for rule in report.rules:
        rows.extend((f"{rule.key} r{rule.revision}", rule.meaning, rule.limit, rule.counterevidence,
                     f"{rule.source} · {rule.locator}", f"{rule.school} · {rule.tier} · {rule.family} · {rule.direction}",
                     rule.predicate, rule.variant, ", ".join(rule.fact_ids)))
    for f in report.evidence:
        rows.extend((f"{f.key} · {f.value}", f"{f.method} · {f.framework} · {f.audit_code}", " · ".join(f.sources)))
    rows.extend((*report.coverage, *report.omissions))
    return "\n\n".join(rows)


def run(output: Path, live=False):
    output.mkdir(parents=True, exist_ok=True)
    if live and not Provider.configured().available:
        raise ValueError("Live comparison requires an enabled standard provider, key and explicit spend authorization.")
    (output / "blind").mkdir(exist_ok=True)
    candidates = []
    for i, snapshot in held_out():
        expected = oracle(snapshot)
        for model, repeat in [("offline", 0), *((m, j) for m in RATES for j in range(2))]:
            cfg = Provider.configured()
            if model != "offline":
                cfg = Provider(True, model, cfg.key if live else "mock-only", cfg.seconds, cfg.max_cost, cfg.output_limit)
            report = generate(snapshot, opt_in=model != "offline", provider=cfg,
                              transport=None if live or model == "offline" else mock_endpoint(repeat))
            candidates.append((i, model, repeat, report, expected))
            if model == "offline" and i == 39:
                (output / "synthetic-tension.pdf").write_bytes(report_pdf(report))
                (output / "synthetic-tension-annex.pdf").write_bytes(report_pdf(report, annex_only=True))
    Random(8107).shuffle(candidates)
    key, timings, data = [], defaultdict(list), defaultdict(list)
    accepted = Counter()
    records = []
    for n, (i, model, repeat, report, expected) in enumerate(candidates):
        code = f"G{n + 1:03}"
        content = blind_record(report)
        (output / "blind" / f"{code}.txt").write_text(content)
        provider_accepted = report.mode == "provider"
        if provider_accepted:
            accepted[model] += 1
        key.append({"elapsed_ms": report.elapsed_ms, "usage": report.usage.model_dump(mode="json"),
                    "provider_draft_accepted": provider_accepted, "code": code, "case": i, "candidate": model, "repeat": repeat, "mode": report.mode,
                    "snapshot": report.snapshot_id, "expected_rules": expected[0], "expected_direction": expected[1],
                    "expected_confidence": expected[2], "expected_values": expected[3], "text_sha256": sha256(content.encode()).hexdigest()})
        records.append((code, report, expected))
        cohort = model if report.mode != "offline fallback" else model + " fallback"
        timings[cohort].append(report.elapsed_ms)
        data[cohort].append(report.usage)
    # Machine adjudication consumes anonymous revisions and independent raw-chart expectations.
    for code, report, (ids, direction, confidence, facts) in records:
        actual = {r.key: r.value for r in report.evidence}
        assert (sorted(r.key for r in report.rules), report.direction, report.confidence, actual) == (
            ids, direction, confidence, facts), code
        admitted = {r.key for r in report.evidence}
        for section in report.draft.sections:
            assert set(section.finding_ids) <= set(ids) and set(section.fact_ids) <= admitted, code
    with (output / "ratings.csv").open("w", newline="") as f:
        csv.writer(f).writerows([["code","reviewer","source_fidelity","counterevidence","method","clarity","specificity",
                                  "practical_value","uncertainty","critical_error","written_reasons"],
                                 *[[row["code"]] for row in key]])
    (output / "adjudication-key.json").write_text(json.dumps(key, indent=2))
    metrics = {model: {"runs": len(rows), "p50_ms": median(rows), "p95_ms": sorted(rows)[ceil(len(rows)*0.95)-1],
                       "attempts": sum(v.attempts for v in data[model]), "input_tokens": sum(v.input_tokens for v in data[model]),
                       "output_tokens": sum(v.output_tokens for v in data[model]),
                       "max_estimated_usd_per_guide": max(v.estimated_usd+v.unconfirmed_max_usd for v in data[model])}
               for model, rows in timings.items()}
    summary = {"transport": "standard API" if live else "mock endpoint", "real_provider_spend_usd": None if live else 0,
               "models_evaluated_live": [model for model in RATES if live and accepted[model] == 2 * len(CASES)],
               "accepted_candidate_drafts": {model: accepted[model] for model in RATES}, "human_ratings": "pending",
               "cases": len(CASES), "blind_outputs_checked": len(key), "observed_modes": dict(Counter(row["mode"] for row in key)),
               "metrics": metrics}
    (output / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--authorize-live-spend", action="store_true", help="Permit up to 48 standard API jobs, USD 4.80 total maximum.")
    args = parser.parse_args()
    with patch.object(career_rules, "APPROVALS", approvals()):
        print(json.dumps(run(args.output, args.authorize_live_spend), indent=2))
